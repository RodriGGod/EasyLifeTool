"""
Read-only collectors for the health scan. Each one returns plain data and
raises when it cannot read it; the judgement lives in rules.py.

Windows-only modules are imported inside the functions so the package can be
imported (and rules.py tested) on any OS.
"""
import ctypes
import json
import os
import re
import stat
import subprocess
import time

import psutil

from core.logger import get_logger

_log = get_logger('health')

# --- Windows Security Center (wscapi.h) ---
_WSC_FIREWALL = 0x1
_WSC_ANTIVIRUS = 0x4
_WSC_HEALTH = {0: "good", 1: "not_monitored", 2: "poor", 3: "snooze"}

_STARTUP_APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_32 = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"

# Files newer than this may still be in use by a program or an installer.
TEMP_MIN_AGE_DAYS = 7


def _powershell(script, timeout):
    """
    Run a read-only PowerShell script that prints JSON, and parse it.
    The script must not contain double quotes (it travels as one argument).
    """
    exe = os.path.join(
        os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe"
    )
    script = "[Console]::OutputEncoding = [Text.Encoding]::UTF8; $ProgressPreference = 'SilentlyContinue'; " + script
    try:
        proc = subprocess.run(
            [exe, "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Windows did not answer within {timeout} seconds") from None
    output = proc.stdout.decode("utf-8", errors="replace").lstrip("\ufeff").strip()
    if proc.returncode != 0 or not output:
        error = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(error.splitlines()[0] if error else "PowerShell returned no data")
    return json.loads(output)


def _security_center(provider):
    """Health of a protection category, whichever product provides it."""
    health = ctypes.c_int(-1)
    try:
        result = ctypes.windll.wscapi.WscGetSecurityProviderHealth(provider, ctypes.byref(health))
    except (OSError, AttributeError):
        result = -1   # Windows Server does not include it
    if result != 0:
        # S_FALSE: the service is stopped and Windows answers "poor" by default
        raise RuntimeError("Windows Security Center is not available")
    return _WSC_HEALTH.get(health.value, "unknown")


def antivirus_details():
    """Names of the installed antivirus products and Defender's own dates."""
    return _powershell(
        "$p = @(); $d = $null; "
        "try { $p = @(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct "
        "-ErrorAction Stop | ForEach-Object { $_.displayName }) } catch { }; "
        "try { $s = Get-CimInstance -Namespace root/Microsoft/Windows/Defender "
        "-ClassName MSFT_MpComputerStatus -ErrorAction Stop; "
        "$d = @{ realtime = $s.RealTimeProtectionEnabled; signature_age = $s.AntivirusSignatureAge; "
        "quick_scan_age = $s.QuickScanAge; full_scan_age = $s.FullScanAge } } catch { }; "
        "@{ products = $p; defender = $d } | ConvertTo-Json -Compress -Depth 4",
        timeout=60,
    )


def antivirus():
    health = _security_center(_WSC_ANTIVIRUS)
    try:
        details = antivirus_details()
    except Exception:
        # The names and dates are extra; the health above is the answer.
        _log.exception("No se pudieron leer los detalles del antivirus")
        details = {"products": [], "defender": None}
    return {"health": health, **details}


def firewall():
    return {"health": _security_center(_WSC_FIREWALL)}


def updates():
    """Ask Windows Update what is pending (drivers excluded). Can take minutes."""
    return _powershell(
        "$ErrorActionPreference = 'Stop'; try { "
        "$session = New-Object -ComObject Microsoft.Update.Session; "
        "$found = $session.CreateUpdateSearcher().Search("
        "'IsInstalled=0 and IsHidden=0 and Type=''Software'''); "
        "$list = @($found.Updates | ForEach-Object { @{ title = $_.Title; optional = $_.BrowseOnly; "
        # Category "Definition Updates": antivirus signatures, installed on their own
        "definitions = @($_.Categories | Where-Object "
        "{ $_.CategoryID -eq 'e0789628-ce08-4437-be74-2495b842f43b' }).Count -gt 0 } }); "
        "$reboot = Test-Path 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\WindowsUpdate\\Auto Update\\RebootRequired'; "
        "@{ updates = $list; reboot = $reboot } | ConvertTo-Json -Compress -Depth 4 "
        "} catch { [Console]::Error.WriteLine($_.Exception.Message); exit 1 }",
        timeout=300,
    )


# --- Startup programs ---

def command_exe(command):
    """Path of the .exe in a Run command, or None if it cannot be told."""
    command = os.path.expandvars(command).strip()
    if command.startswith('"'):
        return command[1:].split('"', 1)[0] or None
    match = re.match(r"(.+?\.exe)(\s|$)", command, re.IGNORECASE)
    return match.group(1) if match else None


def is_startup_enabled(value):
    """
    Read a StartupApproved value (what Task Manager writes). An odd first byte
    means disabled; no value means the user never touched it, so enabled.
    """
    return not value or not value[0] & 1


def _registry_values(root, path):
    import winreg
    values = {}
    try:
        with winreg.OpenKey(root, path) as key:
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


def startup():
    import winreg
    hkcu, hklm = winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE
    memory = _memory_by_exe()
    programs = []

    # On 64-bit Windows, 32-bit programs register in their own machine-wide key
    for root, run_key, approved_key in ((hkcu, _RUN, "Run"), (hklm, _RUN, "Run"), (hklm, _RUN_32, "Run32")):
        approved = _registry_values(root, rf"{_STARTUP_APPROVED}\{approved_key}")
        for name, command in _registry_values(root, run_key).items():
            if not isinstance(command, str) or not command.strip():
                continue
            exe = command_exe(command)
            programs.append({
                "name": name or command,
                "enabled": is_startup_enabled(approved.get(name)),
                "missing": _is_missing(exe),
                "memory_mb": memory.get(os.path.normcase(exe)) if exe else None,
            })

    for root, base in ((hkcu, os.environ["APPDATA"]), (hklm, os.environ["ProgramData"])):
        folder = os.path.join(base, r"Microsoft\Windows\Start Menu\Programs\Startup")
        approved = _registry_values(root, rf"{_STARTUP_APPROVED}\StartupFolder")
        if not os.path.isdir(folder):
            continue
        for filename in os.listdir(folder):
            if filename.lower() == "desktop.ini":
                continue
            programs.append({
                "name": os.path.splitext(filename)[0],
                "enabled": is_startup_enabled(approved.get(filename)),
                "missing": False,
                "memory_mb": None,
            })
    return {"programs": programs}


# --- Disk ---

def disk():
    system = os.environ["SystemDrive"].upper()
    drives = []
    for part in psutil.disk_partitions(all=False):
        if "fixed" not in part.opts:
            continue
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except OSError:
            continue   # e.g. a BitLocker drive that is still locked
        letter = part.mountpoint.rstrip("\\").upper()
        drives.append({
            "name": letter, "system": letter == system,
            "total": usage.total, "free": usage.free,
        })
    if not drives:
        raise RuntimeError("No fixed drives could be read")
    return {"drives": drives}


def old_files_size(folder, min_age_days=TEMP_MIN_AGE_DAYS, now=None):
    """
    Bytes in files not modified for `min_age_days`. Links and junctions are not
    followed: what they point to is not a temporary file.

    Returns:
        int or None: None if the folder itself cannot be read
    """
    limit = (now or time.time()) - min_age_days * 86400
    total = 0
    pending = [folder]
    while pending:
        current = pending.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            if current == folder:
                return None
            continue
        for entry in entries:
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if entry.is_symlink() or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                continue
            if stat.S_ISDIR(info.st_mode):
                pending.append(entry.path)
            elif info.st_mtime < limit:
                total += info.st_size
    return total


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


def temp():
    return {"places": [
        {"name": "Your temporary files", "size": old_files_size(os.environ["TEMP"])},
        {"name": "Windows temporary files",
         "size": old_files_size(os.path.join(os.environ["SystemRoot"], "Temp"))},
        {"name": "Recycle Bin", "size": _recycle_bin_size()},
    ]}
