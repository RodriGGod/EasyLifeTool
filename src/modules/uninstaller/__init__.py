"""
Uninstaller: lists what is installed, says what each thing is and what to
consider removing, starts the program's own uninstaller when the user confirms,
and then shows what it left behind.

One program at a time: uninstallers show their own windows and questions.
"""
import time

import psutil

from core.logger import get_logger
from modules.uninstaller import leftovers, programs, rules
from utils.elevation import ElevationCancelled, launch

_log = get_logger('uninstaller')

# The program being uninstalled, or the last one: {"program", "pids", "started"}
_current = None


def scan():
    """Installed programs with their explanation, biggest first."""
    found = [rules.present(p) for p in programs.scan()]
    return sorted(found, key=lambda p: (-(p["size"] or 0), p["name"].lower()))


def start(program_id):
    """
    Start the uninstaller of a program that the user has confirmed.

    Returns:
        dict: {"ok", "error"}
    """
    global _current
    program = next((p for p in programs.list_programs() if p["id"] == program_id), None)
    if program is None:
        return {"ok": False, "error": "It is no longer installed"}
    if not rules.present(program)["removable"]:
        return {"ok": False, "error": "It has no uninstaller that EZLife can start"}
    try:
        pid = launch(*program["command"])
    except (ElevationCancelled, OSError) as e:
        _log.warning(f"No se pudo desinstalar {program['name']}: {e}")
        return {"ok": False, "error": str(e)}
    _log.info(f"Desinstalador abierto: {program['name']} {program['version']} {program['command']}")
    _current = {"program": program, "pids": {pid} if pid else set(), "started": time.time()}
    return {"ok": True, "error": ""}


def _is_running(current):
    """
    Many uninstallers copy themselves elsewhere, start the copy and exit, so the
    processes they started count too. Their parent's id outlives the parent.
    """
    pids = current["pids"]
    alive = set()
    for proc in psutil.process_iter(["ppid", "create_time"]):
        created = proc.info["create_time"]
        if proc.pid in pids:
            alive.add(proc.pid)
        elif proc.info["ppid"] in pids and (created is None or created >= current["started"] - 60):
            pids.add(proc.pid)
            alive.add(proc.pid)
    return bool(alive)


def status():
    """
    Returns:
        dict: {"running": its uninstaller is open, "installed": still in Windows' list}
    """
    return {"running": _is_running(_current), "installed": programs.is_installed(_current["program"]["id"])}


def list_leftovers():
    """What the last uninstalled program left. Empty while it is still installed."""
    program = _current["program"]
    # Drivers and shared libraries: what stays is probably in use by something else
    if programs.is_installed(program["id"]) or rules.describe(program)["kind"] == "system":
        return []
    return leftovers.collect(program)


def remove_leftovers(ids):
    """
    Returns:
        dict: {"failed": [{"label", "reason"}], "items": what is left}
    """
    if not list_leftovers():
        return {"failed": [], "items": []}
    return {"failed": leftovers.remove(_current["program"], ids), "items": list_leftovers()}
