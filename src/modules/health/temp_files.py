"""
Temporary files by folder: measure them and delete the ones the user chooses.

Only what has not changed for TEMP_MIN_AGE_DAYS can be deleted, and it is
checked again at the moment of deleting. Ids coming from the UI are matched
against a fresh listing; they are never used as paths.
"""
import ctypes
import os
import shutil
import stat
import sys
import time

from core.logger import get_logger

_log = get_logger('health')

# Anything newer may still be in use by a program or an installer.
TEMP_MIN_AGE_DAYS = 7
SMALL_FOLDER = 1024 ** 2    # smaller folders are listed together

_LOOSE = "*loose"           # "*" cannot be part of a Windows file name
_SMALL = "*small"


def _is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _last_change(info):
    # On Windows st_ctime is the creation time: files unpacked today keep the
    # old modification date of the original, but were created today.
    return max(info.st_mtime, info.st_ctime)


def _measure(folder):
    """
    Size of a folder and its most recent change, including subfolders. Links
    are not followed. Unreadable content counts as changed just now.
    """
    size, newest = 0, 0
    pending = [folder]
    while pending:
        try:
            with os.scandir(pending.pop()) as entries:
                for entry in entries:
                    info = entry.stat(follow_symlinks=False)
                    newest = max(newest, _last_change(info))
                    if _is_link(info):
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        pending.append(entry.path)
                    else:
                        size += info.st_size
        except OSError:
            newest = float("inf")
    return size, newest


def list_entries(root):
    """
    Top level of a temporary folder.

    Returns:
        list or None: {"path", "name", "is_dir", "size", "days", "old"};
                      None if the folder cannot be read
    """
    now = time.time()
    try:
        found = list(os.scandir(root))
    except OSError:
        return None
    entries = []
    for entry in found:
        try:
            info = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        if _is_link(info):
            continue
        is_dir = stat.S_ISDIR(info.st_mode)
        size, newest = _measure(entry.path) if is_dir else (info.st_size, 0)
        age = now - max(newest, _last_change(info))
        entries.append({
            "path": entry.path, "name": entry.name, "is_dir": is_dir, "size": size,
            "days": max(0, int(age // 86400)) if age > float("-inf") else 0,
            "old": age >= TEMP_MIN_AGE_DAYS * 86400,
        })
    return entries


def _places():
    places = [
        ("user", "Your temporary files", os.environ["TEMP"]),
        ("windows", "Windows temporary files", os.path.join(os.environ["SystemRoot"], "Temp")),
    ]
    # TEMP can be set to anything. Unless it looks like a temporary folder, stay out.
    return [p for p in places if os.path.basename(os.path.normpath(p[2])).lower() in ("temp", "tmp")]


def _group_id(place, entry):
    if not entry["is_dir"]:
        return f"{place}|{_LOOSE}"
    if entry["size"] < SMALL_FOLDER:
        return f"{place}|{_SMALL}"
    return f"{place}|{entry['name']}"


def _recycle_bin_size():
    class SHQUERYRBINFO(ctypes.Structure):
        if ctypes.sizeof(ctypes.c_void_p) == 4:
            _pack_ = 1   # shellapi.h packs its structures only on 32-bit
        _fields_ = [
            ("cbSize", ctypes.c_uint32),
            ("i64Size", ctypes.c_int64),
            ("i64NumItems", ctypes.c_int64),
        ]

    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(info)
    result = ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info))
    return info.i64Size if result == 0 else None


def group_entries(place, entries):
    """What the user can choose: one group per folder, plus small folders and loose files."""
    groups = {}
    for entry in entries:
        if not entry["old"]:
            continue
        group_id = _group_id(place, entry)
        group = groups.setdefault(group_id, {
            "id": group_id, "name": entry["name"], "size": 0, "count": 0, "days": entry["days"],
            "kind": {f"{place}|{_LOOSE}": "loose", f"{place}|{_SMALL}": "small"}.get(group_id, "folder"),
        })
        group["size"] += entry["size"]
        group["count"] += 1
        group["days"] = min(group["days"], entry["days"])
    return list(groups.values())


def collect():
    places = []
    for key, name, root in _places():
        entries = list_entries(root)
        places.append({
            "name": name,
            "groups": None if entries is None else group_entries(key, entries),
            "recent_size": sum(e["size"] for e in entries or [] if not e["old"]),
        })
    return {"places": places, "recycle_bin": _recycle_bin_size()}


def _make_writable_and_retry(function, path, _error):
    os.chmod(path, stat.S_IWRITE)
    function(path)


def delete_entry(entry):
    """
    Delete for good. A folder is renamed first: Windows refuses that while any
    program has something open inside, so a folder in use is left whole instead
    of half deleted.
    """
    path = entry["path"]
    if not entry["is_dir"]:
        os.remove(path)
        return
    doomed = path + ".ezlife-delete"
    os.rename(path, doomed)
    handler = "onexc" if sys.version_info >= (3, 12) else "onerror"
    try:
        shutil.rmtree(doomed, **{handler: _make_writable_and_retry})
    except OSError:
        if os.path.isdir(doomed):
            os.rename(doomed, path)
        raise


def delete(ids):
    """
    Delete the chosen groups.

    Returns:
        list: [{"label", "reason"}] of what could not be deleted
    """
    wanted, failed, freed = set(ids), [], 0
    for key, _, root in _places():
        if not any(i.startswith(key + "|") for i in wanted):
            continue
        for entry in list_entries(root) or []:
            if not entry["old"] or _group_id(key, entry) not in wanted:
                continue
            try:
                delete_entry(entry)
                freed += entry["size"]
                _log.info(f"Temporal borrado: {entry['path']} ({entry['size']} bytes)")
            except OSError as e:
                _log.warning(f"No se pudo borrar {entry['path']}: {e}")
                failed.append({"label": entry["name"], "reason": "In use or protected, left as it was"})
    _log.info(f"Temporales: {freed} bytes liberados, {len(failed)} sin borrar")
    return failed
