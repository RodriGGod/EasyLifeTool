"""
Install driver updates that Windows Update offers and the user confirmed.

Windows Update itself downloads and installs them, from Microsoft's servers:
EZLife takes no driver from anywhere else. It needs administrator, so a hidden
copy of EZLife_Config does only this (one Windows prompt) and leaves a report.
"""
import json
import os
import re
import secrets

from core.logger import get_logger
from modules.health.collectors import _powershell
from utils.elevation import ElevationCancelled, run_self_elevated

_log = get_logger('drivers')

# main.py runs install_machine() when it gets this argument
ELEVATED_ARG = "--install-drivers"

_ID = re.compile(r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
_TOKEN = re.compile(r"^[0-9a-f]{32}$")
_TIMEOUT = 45 * 60

# OperationResultCode (wuapi.h)
_SUCCEEDED = (2, 3)
_REASONS = {
    1: "Windows Update did not finish it", 4: "Windows Update could not install it",
    5: "The installation was cancelled",
}


def valid_ids(ids):
    """Only real Windows Update ids, lower case, without repeats."""
    seen = []
    for update_id in ids:
        update_id = str(update_id).strip().lower()
        if _ID.match(update_id) and update_id not in seen:
            seen.append(update_id)
    return seen


def report_path():
    """Where the administrator copy leaves its report. Any user can read it."""
    return os.path.join(os.environ["ProgramData"], "EZLifeTool", "drivers-install.json")


def _script(ids):
    """ids must come from valid_ids(): they are written into the script."""
    wanted = ", ".join(f"'{update_id}'" for update_id in ids)
    return (
        "$ErrorActionPreference = 'Stop'; try { "
        f"$ids = @({wanted}); "
        "$session = New-Object -ComObject Microsoft.Update.Session; "
        "$found = $session.CreateUpdateSearcher().Search('IsInstalled=0 and IsHidden=0 and Type=''Driver'''); "
        "$chosen = New-Object -ComObject Microsoft.Update.UpdateColl; "
        "foreach ($u in $found.Updates) { if ($ids -contains $u.Identity.UpdateID) { "
        "if (-not $u.EulaAccepted) { $u.AcceptEula() }; [void]$chosen.Add($u) } }; "
        "$results = @(); $reboot = $false; "
        "if ($chosen.Count -gt 0) { "
        "$downloader = $session.CreateUpdateDownloader(); $downloader.Updates = $chosen; "
        "try { [void]$downloader.Download() } catch { }; "
        "$ready = New-Object -ComObject Microsoft.Update.UpdateColl; "
        "foreach ($u in $chosen) { if ($u.IsDownloaded) { [void]$ready.Add($u) } "
        "else { $results += @{ id = $u.Identity.UpdateID; code = -1 } } }; "
        "if ($ready.Count -gt 0) { "
        "$installer = $session.CreateUpdateInstaller(); $installer.Updates = $ready; "
        "$done = $installer.Install(); $reboot = [bool]$done.RebootRequired; "
        "for ($n = 0; $n -lt $ready.Count; $n++) { "
        "$results += @{ id = $ready.Item($n).Identity.UpdateID; code = [int]$done.GetUpdateResult($n).ResultCode } } } }; "
        "@{ results = @($results); reboot = $reboot } | ConvertTo-Json -Compress -Depth 4 "
        "} catch { [Console]::Error.WriteLine($_.Exception.Message); exit 1 }"
    )


def install_machine(args):
    """
    Entry point of the administrator copy: [token, id, id...]. It installs only
    updates that Windows Update offers for this PC right now, and writes what
    happened to report_path().
    """
    token, ids = args[0], valid_ids(args[1:])
    if not _TOKEN.match(token) or not ids:
        return
    try:
        report = _powershell(_script(ids), timeout=_TIMEOUT)
        report = {"results": report.get("results") or [], "reboot": bool(report.get("reboot")), "error": ""}
    except Exception as e:
        _log.exception("Error instalando drivers")
        report = {"results": [], "reboot": False, "error": str(e) or type(e).__name__}
    report["token"] = token
    path = report_path()
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    # This copy is administrator: it must not follow a link someone left there
    if os.path.islink(folder) or os.path.islink(path):
        return
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f)


def _read_report(token):
    try:
        with open(report_path(), encoding="utf-8") as f:
            report = json.load(f)
    except (OSError, ValueError):
        return None
    return report if isinstance(report, dict) and report.get("token") == token else None


def install(updates):
    """
    Install the given updates ([{"id", "title"}], already confirmed by the user).

    Returns:
        dict: {"installed": [id], "failed": [{"label", "reason"}], "reboot": bool}
    """
    titles = {u["id"]: u["title"] for u in updates}
    ids = valid_ids(titles)
    if not ids:
        return {"installed": [], "failed": [], "reboot": False}

    token = secrets.token_hex(16)
    error = ""
    try:
        run_self_elevated([ELEVATED_ARG, token, *ids])
    except (ElevationCancelled, OSError) as e:
        error = str(e)
    # What counts is what Windows Update reported, not that the copy ran
    report = None if error else _read_report(token)
    if report is None:
        error = error or "The installation did not report its result"
    elif report.get("error"):
        error = report["error"]
    if error:
        _log.warning(f"Drivers sin instalar ({error}): {ids}")
        return {"installed": [], "failed": [{"label": titles[i], "reason": error} for i in ids], "reboot": False}

    codes = {}
    for r in report["results"]:
        if isinstance(r, dict):
            codes[str(r.get("id")).lower()] = r.get("code")
    installed, failed = [], []
    for update_id in ids:
        code = codes.get(update_id)
        if code in _SUCCEEDED:
            installed.append(update_id)
            _log.info(f"Driver instalado por Windows Update: {titles[update_id]} ({update_id})")
        else:
            if update_id not in codes:
                reason = "Windows Update no longer offers it"
            elif code == -1:
                reason = "Windows Update could not download it"
            else:
                reason = _REASONS.get(code, "Windows Update could not install it")
            failed.append({"label": titles[update_id], "reason": reason})
            _log.warning(f"Driver sin instalar: {titles[update_id]} ({update_id}): {reason}")
    return {"installed": installed, "failed": failed, "reboot": bool(report["reboot"])}
