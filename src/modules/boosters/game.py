"""
Game booster: what is open and not needed to play, with what it uses, and
closing what the user confirmed.

Scanning only reads. Windows, services, security products, driver software and
EZLife are never listed (`rules.is_protected`). A program is closed the way its
X button does it; it is only ended by force once it shows no window, so one that
asks whether to save stays open.
"""
import os
import time

import psutil

from core.logger import get_logger
from modules.boosters import rules
from utils import windows

_log = get_logger('boosters')

CPU_SAMPLE = 0.5    # seconds between the two processor readings
ASK_WAIT = 4.0      # for a program to answer the request to close
END_WAIT = 3.0
_ORDER = {"close": 0, "other": 1, "keep": 2}


def read_processes():
    """Every running process: {"proc", "pid", "ppid", "name", "exe", "user", "created"}."""
    found = []
    for proc in psutil.process_iter(["pid", "ppid", "name", "exe", "username", "create_time"]):
        info = proc.info
        found.append({
            "proc": proc, "pid": info["pid"], "ppid": info["ppid"], "name": info["name"] or "",
            "exe": info["exe"], "user": info["username"], "created": info["create_time"] or 0,
        })
    return found


def describe(exe):
    """(company, description) from the version data of a program."""
    from modules.health.temp_identify import file_company
    try:
        return file_company(exe), file_company(exe, "FileDescription")
    except OSError:
        return None, None


def _own_pids():
    """EZLife's window, what it started (its browser engine) and what started it."""
    me = psutil.Process()
    return {me.pid} | {p.pid for p in me.children(recursive=True)} | {p.pid for p in me.parents()}


def _memory(proc):
    """Memory only this process uses, like Task Manager shows; 0 if it is gone."""
    try:
        try:
            return proc.memory_full_info().uss
        except psutil.AccessDenied:
            return proc.memory_info().rss
    except psutil.Error:
        return 0


def group(processes, listable):
    """
    Put each listable process with the app it belongs to: its topmost listable
    ancestor whose folder contains it. A program that an app merely started
    (a game from its launcher's library aside) stays an app of its own.

    Returns:
        dict: {app exe, lower case: [processes], root first}
    """
    by_pid = {p["pid"]: p for p in processes}

    def root_of(process):
        root, current, seen = process, process, {process["pid"]}
        while True:
            parent = by_pid.get(current["ppid"])
            # A parent created later is another process that got its number
            if parent is None or parent["pid"] in seen or parent["created"] > current["created"]:
                return root
            seen.add(parent["pid"])
            current = parent
            folder = current["exe"] and current["exe"].replace("/", "\\").rpartition("\\")[0]
            if current["pid"] in listable and rules.is_inside(process["exe"], folder):
                root = current

    roots, helpers = {}, {}
    for process in processes:
        if process["pid"] not in listable:
            continue
        root = root_of(process)
        (roots if process is root else helpers).setdefault(root["exe"].lower(), []).append(process)
    return {key: members + helpers.get(key, []) for key, members in roots.items()}


def _collect(sample=CPU_SAMPLE):
    """[(item for the UI, [psutil processes])], suggested first, then by memory."""
    processes = read_processes()
    own = _own_pids()
    me = psutil.Process().username()
    windows_dir = os.environ.get("SystemRoot", r"C:\Windows")
    described = {}

    def about(exe):
        if exe not in described:
            described[exe] = describe(exe)
        return described[exe]

    listable = {
        p["pid"] for p in processes
        if p["pid"] not in own and p["exe"]
        and not rules.is_protected(p["exe"], p["user"], lambda exe: about(exe)[0], me, windows_dir)
    }
    groups = group(processes, listable)

    if sample:
        members = [p["proc"] for group_ in groups.values() for p in group_]
        for proc in members:
            _cpu(proc)
        time.sleep(sample)
    shown = windows.visible_windows()
    cores = psutil.cpu_count() or 1

    found = []
    for exe_id, members in groups.items():
        root = members[0]
        company, description = about(root["exe"])
        kind, why = rules.classify(root["name"], company)
        procs = [p["proc"] for p in members]
        found.append(({
            "id": exe_id,
            "name": description or os.path.splitext(root["name"])[0],
            "exe": root["exe"],
            "kind": kind,
            "why": why,
            "memory": sum(_memory(proc) for proc in procs),
            "cpu": round(sum(_cpu(proc) for proc in procs) / cores) if sample else 0,
            "processes": len(procs),
            "window": any(p["pid"] in shown for p in members),
        }, procs))
    return sorted(found, key=lambda f: (_ORDER[f[0]["kind"]], -f[0]["memory"], f[0]["name"].lower()))


def _cpu(proc):
    try:
        return proc.cpu_percent(None)
    except psutil.Error:
        return 0


def scan():
    """
    Returns:
        dict: {"memory": {"total", "used"} of the PC, "items": what could be closed}
    """
    ram = psutil.virtual_memory()
    return {
        "memory": {"total": ram.total, "used": ram.total - ram.available},
        "items": [item for item, _ in _collect()],
    }


def _alive(procs):
    return [p for p in procs if p.is_running()]


def _wait(done, timeout):
    """Wait until done() is true, at most `timeout` seconds."""
    deadline = time.time() + timeout
    while not done() and time.time() < deadline:
        time.sleep(0.25)


def _has_window(procs):
    shown = windows.visible_windows()
    return any(p.pid in shown for p in _alive(procs))


def close(ids):
    """
    Close the apps that the user chose and confirmed. Ids are matched against a
    fresh listing, so nothing protected can be named.

    Returns:
        dict: {"closed": [names], "freed": bytes, "failed": [{"label", "reason"}],
               "memory", "items": as scan()}
    """
    wanted = set(ids)
    targets = [(item, procs) for item, procs in _collect(sample=0) if item["id"] in wanted]

    shown = windows.visible_windows()
    asked = []
    for _, procs in targets:
        handles = [handle for p in procs for handle in shown.get(p.pid, [])]
        if handles:
            windows.ask_to_close(handles)
            asked.append(procs)
    _wait(lambda: not any(_has_window(procs) for procs in asked), ASK_WAIT)

    closed, failed, freed = [], [], 0
    for item, procs in targets:
        if _has_window(procs):
            failed.append({"label": item["name"],
                           "reason": "It is still open: it may be asking whether to save. Close it yourself"})
            continue
        for proc in _alive(procs):
            try:
                proc.terminate()
            except psutil.Error:
                pass    # gone already, or not allowed: seen below
        _wait(lambda: not _alive(procs), END_WAIT)
        if _alive(procs):
            failed.append({"label": item["name"],
                           "reason": "Windows did not allow closing it. It may run as administrator"})
        else:
            closed.append(item["name"])
            freed += item["memory"]

    _log.info(f"Game booster: cerrados {closed}; no cerrados {[f['label'] for f in failed]}")
    return {"closed": closed, "freed": freed, "failed": failed, **scan()}
