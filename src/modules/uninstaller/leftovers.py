"""
What a program leaves behind after its uninstaller has finished.

Only folders and shortcuts that carry exactly the program's name, in the places
where Windows programs keep their things. The registry is not touched. Nothing is
ticked for the user, and everything goes to the Recycle Bin.
"""
import os
import stat

from core.logger import get_logger
from modules.uninstaller import programs
from modules.uninstaller.names import aliases, company, normalize
from modules.uninstaller.usage import is_inside
from utils.elevation import ElevationCancelled, run_self_elevated
from utils.recycle import is_in_use, recycle

_log = get_logger('uninstaller')

# main.py runs recycle_machine() when it gets this argument
ELEVATED_ARG = "--recycle-leftovers"

_START_MENU = r"Microsoft\Windows\Start Menu\Programs"


def _places():
    """[(folder, needs administrator, what is kept there)]"""
    env = os.environ.get
    settings = "Its settings and data. Games may keep saves here: leave it if you may come back to it."
    files = "Files its uninstaller left behind."
    shortcut = "Shortcut to a program that is no longer there."
    places = [
        (env("APPDATA"), False, settings),
        (env("LOCALAPPDATA"), False, settings),
        (env("LOCALAPPDATA") and env("LOCALAPPDATA") + "Low", False, settings),
        (env("LOCALAPPDATA") and os.path.join(env("LOCALAPPDATA"), "Programs"), False, files),
        (env("ProgramData"), True, settings),
        (env("ProgramFiles"), True, files),
        (env("ProgramFiles(x86)"), True, files),
        (env("APPDATA") and os.path.join(env("APPDATA"), _START_MENU), False, shortcut),
        (env("ProgramData") and os.path.join(env("ProgramData"), _START_MENU), True, shortcut),
        (env("USERPROFILE") and os.path.join(env("USERPROFILE"), "Desktop"), False, shortcut),
        (env("PUBLIC") and os.path.join(env("PUBLIC"), "Desktop"), True, shortcut),
    ]
    return [p for p in places if p[0]]


def _children(folder):
    """Entries of a folder, without links."""
    try:
        with os.scandir(folder) as entries:
            found = []
            for entry in entries:
                try:
                    info = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                reparse = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                if not stat.S_ISLNK(info.st_mode) and not reparse:
                    found.append((entry.name, entry.path, stat.S_ISDIR(info.st_mode)))
            return found
    except OSError:
        return []


def find(name, publisher):
    """
    Returns:
        list: {"path", "admin", "what", "is_dir"}
    """
    anywhere, inside_company = aliases(name, publisher)
    maker = normalize(company(publisher))
    found = []
    for place, admin, what in _places():
        is_shortcuts = what.startswith("Shortcut")
        for child, path, is_dir in _children(place):
            if is_dir and normalize(child) in anywhere:
                found.append({"path": path, "admin": admin, "what": what, "is_dir": True})
            elif is_dir and maker and normalize(company(child)) == maker and not is_shortcuts:
                # Company\Program. The company's folder itself may hold other programs
                found += [{"path": p, "admin": admin, "what": what, "is_dir": True}
                          for c, p, d in _children(path) if d and normalize(c) in inside_company]
            elif not is_dir and is_shortcuts:
                stem, extension = os.path.splitext(child)
                if extension.lower() == ".lnk" and normalize(stem) in anywhere:
                    found.append({"path": path, "admin": admin, "what": what, "is_dir": False})
    return found


def _shared(path, program, others):
    """Does something that is still installed use this folder, or go by the same name?"""
    names = aliases(program["name"], program["publisher"])[1]
    for other in others:
        if other["folder"] and (is_inside(other["folder"], path) or is_inside(path, other["folder"])):
            return True
        if names & aliases(other["name"], other["publisher"])[1]:
            return True
    return False


def collect(program):
    """
    Leftovers of a program that is no longer installed. The folder where it was,
    when its name does not say that it is only this program's, comes with
    "removable" off: it is shown, not offered.

    Returns:
        list: {"id", "path", "what", "size", "removable", "admin"}
    """
    others = [p for p in programs.list_programs() if p["id"] != program["id"]]
    found = [{**item, "removable": True} for item in find(program["name"], program["publisher"])]
    folder = program["folder"]
    if folder and os.path.isdir(folder) and os.listdir(folder) and not any(
            is_inside(folder, f["path"]) for f in found):
        exact = normalize(os.path.basename(folder)) in aliases(program["name"], program["publisher"])[0]
        found.append({
            "path": folder, "admin": False, "is_dir": True, "removable": exact,
            "what": "Files its uninstaller left behind." if exact else
                    "It was installed here, but the folder may hold other things. Look at it yourself.",
        })
    return [
        {"id": f["path"], "path": f["path"], "what": f["what"], "removable": f["removable"], "admin": f["admin"],
         "size": programs.folder_size(f["path"]) if f["is_dir"] else os.path.getsize(f["path"])}
        for f in found if not _shared(f["path"], program, others)
    ]


def _recycle(paths):
    ready = [p for p in paths if not os.path.isdir(p) or not is_in_use(p)]
    if ready:
        code = recycle(ready)
        if code:
            _log.warning(f"SHFileOperation devolvió {code:#x}")


def recycle_machine(args):
    """
    Entry point of the elevated copy: [name, publisher, path, path...]. It looks
    for the leftovers again and only accepts paths that are among them.
    """
    name, publisher, *paths = args
    known = {f["path"] for f in find(name, publisher) if f["admin"]}
    _recycle([p for p in paths if p in known])


def remove(program, ids):
    """
    Send the chosen leftovers to the Recycle Bin. One Windows prompt covers those
    that need administrator.

    Returns:
        list: [{"label", "reason"}] of what is still there
    """
    chosen = [f for f in collect(program) if f["removable"] and f["id"] in set(ids)]
    reason = "In use or protected, left as it was"
    _recycle([f["path"] for f in chosen if not f["admin"]])
    machine = [f["path"] for f in chosen if f["admin"]]
    if machine:
        try:
            run_self_elevated([ELEVATED_ARG, program["name"], program["publisher"], *machine])
        except (ElevationCancelled, OSError) as e:
            reason = str(e)
    failed = []
    for item in chosen:
        if os.path.lexists(item["path"]):
            _log.warning(f"Resto sin mover: {item['path']}")
            failed.append({"label": item["path"], "reason": reason})
        else:
            _log.info(f"Resto a la papelera: {item['path']} ({item['size']} bytes)")
    return failed
