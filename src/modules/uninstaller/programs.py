"""
Installed programs, as registered in Windows (the same list as "Installed apps",
without the Microsoft Store ones). Read only.
"""
import ntpath
import os
import re
import stat
import time
from datetime import datetime

from modules.health.startup import command_exe
from modules.uninstaller import usage
from modules.uninstaller.names import normalize

_UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
_UNINSTALL_32 = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
_PLACES = {"user": _UNINSTALL, "machine": _UNINSTALL, "machine32": _UNINSTALL_32}

# AppId of EZLife's own installer (setup_script.iss)
_OWN_KEY = "{A1B2C3D4-E5F6-7890-ABCD-EF1234567890}_is1"
_MSI_CODE = re.compile(r"\{[0-9A-F]{8}(-[0-9A-F]{4}){3}-[0-9A-F]{12}\}$", re.IGNORECASE)


def _open(place, key_name=""):
    import winreg
    root = winreg.HKEY_CURRENT_USER if place == "user" else winreg.HKEY_LOCAL_MACHINE
    path = _PLACES[place] + ("\\" + key_name if key_name else "")
    return winreg.OpenKey(root, path)


def _read_entries():
    """Yields (place, key name, {value name: value}, unix time of the last change)."""
    import winreg
    for place in _PLACES:
        try:
            with _open(place) as root:
                names = [winreg.EnumKey(root, i) for i in range(winreg.QueryInfoKey(root)[0])]
        except FileNotFoundError:
            continue
        for name in names:
            try:
                with _open(place, name) as key:
                    _, count, changed = winreg.QueryInfoKey(key)
                    values = dict(winreg.EnumValue(key, i)[:2] for i in range(count))
            except OSError:
                continue    # removed meanwhile, or not readable
            yield place, name, values, usage.filetime_to_unix(changed)


def _text(values, name):
    value = values.get(name)
    return os.path.expandvars(value).strip() if isinstance(value, str) else ""


def is_listed(values):
    """The same filter as Windows: no hidden components and no updates."""
    return bool(
        _text(values, "DisplayName")
        and values.get("SystemComponent") != 1
        and not values.get("ParentKeyName")
        and _text(values, "ReleaseType") not in ("Update", "Hotfix", "Security Update", "Service Pack")
        and (_text(values, "UninstallString") or values.get("WindowsInstaller") == 1 or values.get("NoRemove") == 1)
    )


def uninstall_command(key_name, values):
    """
    (program, parameters) that starts the program's own uninstaller, with its
    window, or None. Nothing is added to make it silent.
    """
    command = _text(values, "UninstallString")
    is_msi = values.get("WindowsInstaller") == 1 or re.match(r'"?([a-z]:\\.*\\)?msiexec', command, re.IGNORECASE)
    if is_msi and _MSI_CODE.match(key_name):
        # Many register /I, which opens "repair or change" instead of uninstalling
        return "msiexec.exe", "/X" + key_name
    if not command:
        return None
    exe = command_exe(command)
    if not exe:
        exe, _, params = command.partition(" ")
        return exe, params.strip()
    end = len(exe) + (2 if command.startswith('"') else 0)
    return exe, command[end:].strip()


def _known_folders():
    """Folders that belong to everybody: never the folder of one program."""
    names = ("SystemDrive", "SystemRoot", "ProgramFiles", "ProgramW6432", "ProgramFiles(x86)", "ProgramData",
             "CommonProgramFiles", "CommonProgramW6432", "CommonProgramFiles(x86)", "PUBLIC", "USERPROFILE",
             "APPDATA", "LOCALAPPDATA")
    folders = [os.environ[n] for n in names if os.environ.get(n)]
    if os.environ.get("LOCALAPPDATA"):
        folders.append(ntpath.join(os.environ["LOCALAPPDATA"], "Programs"))
    if os.environ.get("USERPROFILE"):
        folders += [ntpath.join(os.environ["USERPROFILE"], n) for n in ("Desktop", "Documents", "Downloads")]
    return folders


def is_own_folder(folder):
    """False for drive roots, Windows, and any folder shared by several programs."""
    folder = ntpath.normpath(folder)
    drive, rest = ntpath.splitdrive(folder)
    if not re.match(r"[a-z]:$", drive, re.IGNORECASE) or rest in ("", "\\", "/"):
        return False
    if any(usage.is_inside(known, folder) for known in _known_folders()):
        return False
    shared = [os.environ.get("SystemRoot"), ntpath.join(os.environ.get("ProgramData") or "C:\\ProgramData", "Package Cache")]
    return not any(usage.is_inside(folder, s) for s in shared if s)


def program_folder(values, command):
    """Where the program is: what it declares, or where its icon or uninstaller are."""
    candidates = [_text(values, "InstallLocation").strip('"')]
    icon = command_exe(_text(values, "DisplayIcon")) or re.sub(r",-?\d+$", "", _text(values, "DisplayIcon")).strip('"')
    candidates += [ntpath.dirname(p) for p in (icon, command[0] if command else "") if p]
    for folder in candidates:
        if ntpath.isabs(folder) and is_own_folder(folder):
            return ntpath.normpath(folder)
    return None


def installed_on(values, changed):
    """Unix time. The date the installer wrote, or when its entry last changed."""
    try:
        return datetime.strptime(_text(values, "InstallDate"), "%Y%m%d").timestamp()
    except (ValueError, OSError):
        return changed


def folder_size(folder, skip=()):
    """Size in bytes. Links and the folders in `skip` are not followed."""
    skip = {os.path.normcase(s) for s in skip}
    size, pending = 0, [folder]
    while pending:
        try:
            with os.scandir(pending.pop()) as entries:
                for entry in entries:
                    info = entry.stat(follow_symlinks=False)
                    if stat.S_ISLNK(info.st_mode) or (
                            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                        continue
                    if not stat.S_ISDIR(info.st_mode):
                        size += info.st_size
                    elif os.path.normcase(entry.path) not in skip:
                        pending.append(entry.path)
        except OSError:
            continue
    return size


def _program(place, key_name, values, changed):
    command = None if values.get("NoRemove") == 1 else uninstall_command(key_name, values)
    folder = program_folder(values, command)
    size = values.get("EstimatedSize")      # KB
    steam = re.match(r"Steam App (\d+)$", key_name)
    return {
        "id": f"{place}|{key_name}",
        "name": _text(values, "DisplayName"),
        "publisher": _text(values, "Publisher"),
        "version": _text(values, "DisplayVersion"),
        "installed": installed_on(values, changed),
        "folder": folder,
        "folder_missing": bool(folder) and not os.path.exists(folder),
        "size": size * 1024 if isinstance(size, int) and size > 0 else None,
        "command": command,
        "uninstaller_missing": bool(command) and ntpath.isabs(command[0]) and not os.path.exists(command[0]),
        "steam_id": steam.group(1) if steam else None,
        "own": key_name == _OWN_KEY,
        "last_used": None,
        "running": False,
    }


def list_programs():
    """Installed programs, without size measuring or usage: fast."""
    programs, seen = [], set()
    for place, key_name, values, changed in _read_entries():
        if not is_listed(values):
            continue
        program = _program(place, key_name, values, changed)
        # Some installers register themselves in two places
        same = (normalize(program["name"]), program["version"], program["command"])
        if same not in seen:
            seen.add(same)
            programs.append(program)
    return programs


def is_installed(program_id):
    place, _, key_name = program_id.partition("|")
    try:
        with _open(place, key_name):
            return True
    except FileNotFoundError:
        return False


def scan():
    """list_programs() with sizes and last use. Can take a while on big folders."""
    programs = list_programs()
    opened, running = usage.read_user_assist(), usage.running_programs()
    folders = [p["folder"] for p in programs if p["folder"]]
    for program in programs:
        folder = program["folder"]
        if program["steam_id"] and folder:
            game = usage.steam_game(folder, program["steam_id"])
            program["last_used"] = game["last_used"]
            program["size"] = game["size"] or program["size"]
        opened_on = usage.last_opened(program, opened)
        program["last_used"] = max(filter(None, (program["last_used"], opened_on)), default=None)
        if folder and any(usage.is_inside(exe, folder) for exe in running):
            program["running"], program["last_used"] = True, time.time()
        if program["size"] is None and folder and not program["folder_missing"]:
            inner = [f for f in folders if f != folder and usage.is_inside(f, folder)]
            program["size"] = folder_size(folder, inner) or None
    return programs
