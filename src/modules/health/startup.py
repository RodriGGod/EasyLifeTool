"""
Programs that start with Windows: list them and turn them on or off.

Turning one off is what Task Manager does: a mark in StartupApproved. The entry
itself is never deleted, so it can always be turned on again.
"""
import os
import re
import struct
import time

import psutil

from core.logger import get_logger
from utils.elevation import ElevationCancelled, run_self_elevated

_log = get_logger('health')

_APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_32 = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
_FOLDER = r"Microsoft\Windows\Start Menu\Programs\Startup"

# main.py runs set_machine_enabled() when it gets this argument
ELEVATED_ARG = "--set-startup"


def _root(scope):
    import winreg
    return {"user": winreg.HKEY_CURRENT_USER, "machine": winreg.HKEY_LOCAL_MACHINE}[scope]


def command_exe(command):
    """Path of the .exe in a Run command, or None if it cannot be told."""
    command = os.path.expandvars(command).strip()
    if command.startswith('"'):
        return command[1:].split('"', 1)[0] or None
    match = re.match(r"(.+?\.exe)(\s|$)", command, re.IGNORECASE)
    return match.group(1) if match else None


def is_enabled(value):
    """
    Read a StartupApproved value. An odd first byte means disabled; no value
    means the user never touched it, so enabled.
    """
    return not value or not value[0] & 1


def approved_value(enabled, now=None):
    """The value Task Manager writes: state, and when it was turned off (FILETIME)."""
    if enabled:
        return struct.pack("<IQ", 2, 0)
    now = time.time() if now is None else now
    return struct.pack("<IQ", 3, int((now + 11644473600) * 10_000_000))


def _registry_values(scope, path):
    import winreg
    values = {}
    try:
        with winreg.OpenKey(_root(scope), path) as key:
            for index in range(winreg.QueryInfoKey(key)[1]):
                name, value, _ = winreg.EnumValue(key, index)
                values[name] = value
    except FileNotFoundError:
        pass
    return values


def _memory_by_exe():
    """{exe path in lowercase: MB in use now}, adding up all its processes."""
    memory = {}
    for proc in psutil.process_iter(["exe", "memory_info"]):
        exe, info = proc.info["exe"], proc.info["memory_info"]
        if exe and info:
            key = os.path.normcase(exe)
            memory[key] = memory.get(key, 0) + info.rss / 1024 ** 2
    return memory


def _is_missing(exe):
    # WindowsApps is not readable by the user, so "not found" proves nothing there
    return bool(exe) and os.path.isabs(exe) and "\\windowsapps\\" not in exe.lower() and not os.path.exists(exe)


def list_programs():
    """
    Returns:
        list: {"id", "name", "enabled", "missing", "memory_mb", "own"}. The id is
              "scope|StartupApproved subkey|value name"; `own` marks EZLife itself.
    """
    from core.registry import RegistryManager   # needs winreg
    memory = _memory_by_exe()
    programs = []

    def add(scope, subkey, value_name, name, exe, approved):
        programs.append({
            "id": f"{scope}|{subkey}|{value_name}",
            "name": name,
            "enabled": is_enabled(approved.get(value_name)),
            "missing": _is_missing(exe),
            "memory_mb": memory.get(os.path.normcase(exe)) if exe else None,
            "own": value_name == RegistryManager.APP_NAME,
        })

    # On 64-bit Windows, 32-bit programs register in their own machine-wide key
    for scope, run_key, subkey in (("user", _RUN, "Run"), ("machine", _RUN, "Run"), ("machine", _RUN_32, "Run32")):
        approved = _registry_values(scope, rf"{_APPROVED}\{subkey}")
        for value_name, command in _registry_values(scope, run_key).items():
            if isinstance(command, str) and command.strip():
                add(scope, subkey, value_name, value_name or command, command_exe(command), approved)

    for scope, base in (("user", os.environ["APPDATA"]), ("machine", os.environ["ProgramData"])):
        folder = os.path.join(base, _FOLDER)
        if not os.path.isdir(folder):
            continue
        approved = _registry_values(scope, rf"{_APPROVED}\StartupFolder")
        for filename in os.listdir(folder):
            if filename.lower() != "desktop.ini":
                add(scope, "StartupFolder", filename, os.path.splitext(filename)[0], None, approved)
    return programs


def _write(program_id, enabled):
    import winreg
    scope, subkey, value_name = program_id.split("|", 2)
    with winreg.CreateKeyEx(_root(scope), rf"{_APPROVED}\{subkey}", 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, value_name, 0, winreg.REG_BINARY, approved_value(enabled))


def set_machine_enabled(args):
    """
    Entry point of the elevated copy: ["on" | "off", id, id...]. It only accepts
    machine-wide programs that really are in the startup list.
    """
    enabled = {"on": True, "off": False}[args[0]]
    known = {p["id"] for p in list_programs()}
    for program_id in args[1:]:
        if program_id in known and program_id.startswith("machine|"):
            _write(program_id, enabled)


def set_enabled(ids, enabled):
    """
    Turn programs on or off. Those installed for all users need administrator
    permission: one Windows prompt covers them all.

    Returns:
        list: [{"label", "reason"}] of the ones that did not change
    """
    programs = {p["id"]: p for p in list_programs() if not p["own"]}
    wanted = [i for i in ids if i in programs]
    failed_reason = {i: "It is no longer in the list" for i in ids if i not in programs}

    machine = []
    for program_id in wanted:
        if program_id.startswith("machine|"):
            machine.append(program_id)
            continue
        try:
            _write(program_id, enabled)
        except OSError as e:
            failed_reason[program_id] = str(e)
    if machine:
        try:
            run_self_elevated([ELEVATED_ARG, "on" if enabled else "off", *machine])
        except (ElevationCancelled, OSError) as e:
            failed_reason.update({i: str(e) for i in machine})

    # What counts is what Windows has now, not what we asked for
    now = {p["id"]: p["enabled"] for p in list_programs()}
    failed = []
    for program_id in ids:
        if now.get(program_id) == enabled and program_id not in failed_reason:
            _log.info(f"Inicio con Windows {'activado' if enabled else 'desactivado'}: {program_id}")
        else:
            name = programs[program_id]["name"] if program_id in programs else program_id
            failed.append({"label": name, "reason": failed_reason.get(program_id, "Windows did not save the change")})
    return failed
