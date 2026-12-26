"""
Read-only collectors for the health scan. Each one returns plain data and
raises when it cannot read it; the judgement lives in rules.py.

Startup programs and temporary files have their own modules, because the user can
also act on them.
"""
import ctypes
import json
import os
import subprocess

import psutil

from core.logger import get_logger

_log = get_logger('health')

# --- Windows Security Center (wscapi.h) ---
_WSC_FIREWALL = 0x1
_WSC_ANTIVIRUS = 0x4
_WSC_HEALTH = {0: "good", 1: "not_monitored", 2: "poor", 3: "snooze"}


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
