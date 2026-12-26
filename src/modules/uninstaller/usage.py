"""
When was a program last opened? Windows has no complete answer: Explorer keeps a
date for what is opened from the Start menu, the desktop or the taskbar
(UserAssist), and Steam keeps its own for each game. So a date is a clue, and no
date means "not known", never "not used".
"""
import codecs
import ntpath
import os
import re
import struct

import psutil

from modules.uninstaller.names import normalize

_USER_ASSIST = r"Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist"
_EPOCH_DIFFERENCE = 11644473600     # seconds from 1601 (FILETIME) to 1970

# Explorer writes some folders as their KNOWNFOLDERID
_KNOWN_FOLDERS = {
    "{6D809377-6AF0-444B-8957-A3773F02200E}": "ProgramW6432",
    "{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}": "ProgramFiles(x86)",
    "{F38BF404-1D43-42F2-9305-67DE0B28FC23}": "SystemRoot",
}


def filetime_to_unix(filetime):
    return filetime / 10_000_000 - _EPOCH_DIFFERENCE


def parse_user_assist(name, data):
    """
    One UserAssist value -> (what was opened, unix time), or None if it has no date.
    The name is written in ROT13; the date is a FILETIME at byte 60.
    """
    if len(data) < 68:
        return None
    filetime = struct.unpack_from("<Q", data, 60)[0]
    if not filetime:
        return None
    target = codecs.decode(name, "rot13")
    guid, separator, rest = target.partition("\\")
    variable = _KNOWN_FOLDERS.get(guid.upper())
    if separator and variable and os.environ.get(variable):
        target = os.environ[variable] + "\\" + rest
    return target, filetime_to_unix(filetime)


def read_user_assist():
    """[(what was opened, unix time)] for the current user."""
    import winreg
    opened = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _USER_ASSIST) as root:
            groups = [winreg.EnumKey(root, i) for i in range(winreg.QueryInfoKey(root)[0])]
    except FileNotFoundError:
        return opened
    for group in groups:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{_USER_ASSIST}\{group}\Count") as key:
                for i in range(winreg.QueryInfoKey(key)[1]):
                    name, data, kind = winreg.EnumValue(key, i)
                    if kind == winreg.REG_BINARY and data:
                        found = parse_user_assist(name, data)
                        if found:
                            opened.append(found)
        except FileNotFoundError:
            continue
    return opened


def running_programs():
    """Paths of the programs open right now, as far as they can be read."""
    return {p.info["exe"] for p in psutil.process_iter(["exe"]) if p.info["exe"]}


def is_inside(path, folder):
    path, folder = ntpath.normcase(path), ntpath.normcase(folder).rstrip("\\")
    return path == folder or path.startswith(folder + "\\")


def last_opened(program, opened):
    """
    Latest date for a program, or None if it cannot be told.

    What surely is the program (an .exe in its folder, a shortcut with its name)
    is needed to give a date. What only might be it (an app id that resembles its
    name) can make that date more recent, but is never enough alone: a mistake
    must not make a program look abandoned.
    """
    name = normalize(program["name"])
    sure, maybe = [], []
    for target, when in opened:
        base = ntpath.basename(target)
        stem, extension = ntpath.splitext(base)
        if program["folder"] and ntpath.isabs(target) and is_inside(target, program["folder"]):
            sure.append(when)
        elif extension.lower() == ".lnk" and normalize(stem) == name:
            sure.append(when)
        else:
            for part in {normalize(stem), normalize(base.split(".")[-1])}:
                if len(part) >= 3 and (part in name or name in part):
                    maybe.append(when)
    return max(sure + maybe) if sure else None


def steam_game(folder, app_id):
    """
    What Steam knows about an installed game.

    Returns:
        dict: {"last_used": unix time or None, "size": bytes or None}
    """
    manifest = os.path.join(folder, "..", "..", f"appmanifest_{app_id}.acf")
    try:
        with open(manifest, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return {"last_used": None, "size": None}

    def number(key):
        match = re.search(rf'"{key}"\s+"(\d+)"', text)
        return int(match.group(1)) or None if match else None
    return {"last_used": number("LastPlayed"), "size": number("SizeOnDisk")}
