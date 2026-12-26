"""
Temporary files: measure them, group them by what they are (temp_identify.py)
and send to the Recycle Bin the groups the user chooses.

Only what has not changed for TEMP_MIN_AGE_DAYS can be removed, and it is
checked again at the moment of removing. Ids coming from the UI are matched
against a fresh listing; they are never used as paths.
"""
import ctypes
import os
import stat
import time

from core.logger import get_logger
from modules.health import temp_identify

_log = get_logger('health')

# Anything newer may still be in use by a program or an installer.
TEMP_MIN_AGE_DAYS = 7
DETAILS_LIMIT = 100         # names shown per group


def _is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _last_change(info):
    # On Windows st_ctime is the creation time: files unpacked today keep the
    # old modification date of the original, but were created today.
    return max(info.st_mtime, info.st_ctime)


def _measure(folder):
    """
    Walk a folder with its subfolders. Links are not followed. Unreadable content
    counts as changed just now.

    Returns:
        dict: {"size", "newest", "files", "extensions", "programs"}
    """
    size, newest, files = 0, 0, 0
    extensions, programs = set(), []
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
                        files += 1
                        extension = os.path.splitext(entry.name)[1].lower()
                        extensions.add(extension)
                        if extension in (".exe", ".dll"):
                            programs.append((info.st_size, entry.path))
        except OSError:
            newest = float("inf")
    return {"size": size, "newest": newest, "files": files, "extensions": extensions,
            "programs": temp_identify.rank_programs(programs)}


def list_entries(root):
    """
    Top level of a temporary folder.

    Returns:
        list or None: {"path", "name", "is_dir", "size", "days", "old", "files",
                      "extensions", "programs"}; None if the folder cannot be read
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
        content = _measure(entry.path) if is_dir else {
            "size": info.st_size, "newest": 0, "files": 1, "programs": [],
            "extensions": {os.path.splitext(entry.name)[1].lower()},
        }
        age = now - max(content.pop("newest"), _last_change(info))
        entries.append({
            "path": entry.path, "name": entry.name, "is_dir": is_dir, **content,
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
    """
    What the user can choose: old entries, together when they are the same thing.

    Returns:
        list: {"id", "level", "label", "effect", "size", "days", "entries"}
    """
    groups = {}
    for entry in entries:
        if not entry["old"]:
            continue
        what = temp_identify.identify(entry)
        group_id = f"{place}|{what['level']}|{what['label']}"
        group = groups.setdefault(group_id, {"id": group_id, **what, "size": 0, "days": entry["days"], "entries": []})
        group["size"] += entry["size"]
        group["days"] = min(group["days"], entry["days"])
        group["entries"].append(entry)
    return list(groups.values())


def _public(group):
    """A group without the paths, for the UI."""
    entries = sorted(group["entries"], key=lambda e: -e["size"])
    return {**group, "count": len(entries),
            "entries": [{"name": e["name"], "size": e["size"]} for e in entries[:DETAILS_LIMIT]]}


def collect():
    places = []
    for key, name, root in _places():
        entries = list_entries(root)
        places.append({
            "name": name,
            "groups": None if entries is None else [_public(g) for g in group_entries(key, entries)],
            "recent_size": sum(e["size"] for e in entries or [] if not e["old"]),
        })
    return {"places": places, "recycle_bin": _recycle_bin_size()}


def _in_use(entry):
    """
    Windows refuses to rename a folder while a program has something open inside,
    so renaming it there and back tells, without touching the content.
    """
    probe = entry["path"] + ".ezlife-check"
    try:
        os.rename(entry["path"], probe)
        os.rename(probe, entry["path"])
        return False
    except OSError:
        return True


def _recycle(paths):
    """
    Send to the Recycle Bin. If something does not fit there, Windows asks the
    user before deleting it for good (FOF_WANTNUKEWARNING).
    """
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        if ctypes.sizeof(ctypes.c_void_p) == 4:
            _pack_ = 1   # shellapi.h packs its structures only on 32-bit
        _fields_ = [
            ("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
            ("pFrom", ctypes.c_void_p), ("pTo", ctypes.c_void_p),
            ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    fo_delete = 3
    silent, no_confirmation, allow_undo, no_error_ui, want_nuke_warning = 0x4, 0x10, 0x40, 0x400, 0x4000
    # List of full paths separated by NUL; create_unicode_buffer adds the final one
    names = ctypes.create_unicode_buffer("\0".join(os.path.abspath(p) for p in paths) + "\0")
    operation = SHFILEOPSTRUCTW()
    operation.wFunc = fo_delete
    operation.pFrom = ctypes.addressof(names)
    operation.fFlags = silent | no_confirmation | allow_undo | no_error_ui | want_nuke_warning

    ole32 = ctypes.windll.ole32
    initialized = ole32.CoInitializeEx(None, 2) >= 0   # apartment threaded, as the shell asks
    try:
        return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    finally:
        if initialized:
            ole32.CoUninitialize()


def remove(ids):
    """
    Send the chosen groups to the Recycle Bin. A folder in use is left whole.

    Returns:
        list: [{"label", "reason"}] of what is still there
    """
    wanted, chosen = set(ids), []
    for key, _, root in _places():
        if any(i.startswith(key + "|") for i in wanted):
            for group in group_entries(key, list_entries(root) or []):
                if group["id"] in wanted:
                    chosen += group["entries"]

    ready = [e for e in chosen if not e["is_dir"] or not _in_use(e)]
    if ready:
        code = _recycle([e["path"] for e in ready])
        if code:
            _log.warning(f"SHFileOperation devolvió {code:#x}")

    # What counts is what is left on disk, not what Windows answered
    left = [e for e in chosen if os.path.lexists(e["path"])]
    for entry in chosen:
        if entry in left:
            _log.warning(f"Temporal sin mover: {entry['path']}")
        else:
            _log.info(f"Temporal a la papelera: {entry['path']} ({entry['size']} bytes)")
    if len(left) > 5:
        return [{"label": f"{len(left)} of {len(chosen)} items", "reason": "In use or protected, left as they were"}]
    return [{"label": e["name"], "reason": "In use or protected, left as it was"} for e in left]
