"""
Rules of the health scan: collected data in, recommendation out. Pure functions.

Tone matters: each message states a measured fact and why it matters. No
scores, no alarms, no inflated problem counts.

status: "ok"       nothing to do
        "tip"      could be better, not a problem
        "warn"     worth fixing
        "unknown"  could not be read
"""
GB = 1024 ** 3
MB = 1024 ** 2

# Free space
SYSTEM_DRIVE_WARN = 15 * GB     # Windows needs room to install its updates
DRIVE_TIP = 50 * GB             # ...only when it is also under DRIVE_TIP_RATIO
DRIVE_TIP_RATIO = 0.10

TEMP_TIP = 1 * GB
STARTUP_TIP = 6                 # programs enabled at startup
SIGNATURES_TIP_DAYS = 7
SCAN_TIP_DAYS = 30
_NEVER = 0xFFFFFFFF             # Defender reports "never scanned" like this


def _result(status, summary, why="", advice="", items=()):
    return {"status": status, "summary": summary, "why": why, "advice": advice, "items": list(items)}


def _item(label, value="", flag=False):
    return {"label": label, "value": value, "flag": flag}


def unknown(reason):
    return _result("unknown", "Could not be checked", why=reason,
                   advice="This does not mean there is a problem. Check it in Windows Settings.")


def human_size(size):
    if size >= GB:
        return f"{size / GB:.1f} GB"
    return f"{size / MB:.0f} MB"


def _plural(count, noun):
    return f"{count} {noun}" + ("" if count == 1 else "s")


def _protection(health, name, why):
    """Shared answer for the two Security Center categories. None when good."""
    if health == "good":
        return None
    if health == "poor":
        return _result("warn", f"{name} is off or out of date", why,
                       "Open Windows Security and follow what it asks for.")
    if health == "snooze":
        return _result("warn", f"{name} is paused", why,
                       "Turn it back on in Windows Security if you no longer need it paused.")
    return unknown(f"Windows is not monitoring the {name.lower()}.")


def antivirus(data):
    problem = _protection(data["health"], "Antivirus",
                          "Without an active antivirus, a malicious file can run unnoticed.")
    items = [_item(name, "installed") for name in data.get("products") or []]
    if problem:
        return {**problem, "items": items}

    # Defender's dates only count while Defender is the one protecting the PC
    defender = data.get("defender")
    if defender and defender.get("realtime"):
        signatures = defender.get("signature_age")
        if signatures is not None:
            old = signatures > SIGNATURES_TIP_DAYS
            items.append(_item("Virus definitions", _days_ago(signatures), old))
        ages = [a for a in (defender.get("quick_scan_age"), defender.get("full_scan_age")) if a is not None]
        if ages:
            items.append(_item("Last scan", _days_ago(min(ages)), min(ages) > SCAN_TIP_DAYS))
        if any(item["flag"] for item in items):
            return _result("tip", "Antivirus is on, with something to refresh",
                           "Recent definitions and a periodic scan catch what real-time protection may miss.",
                           "In Windows Security, open Virus & threat protection to update it or run a quick scan.",
                           items)
    return _result("ok", "Antivirus is on and up to date", items=items)


def _days_ago(days):
    if days >= _NEVER:
        return "never"
    if days == 0:
        return "today"
    return _plural(days, "day") + " ago"


def firewall(data):
    problem = _protection(data["health"], "Firewall",
                          "The firewall blocks connections to your PC that you did not ask for.")
    return problem or _result("ok", "Firewall is on")


def updates(data):
    pending = data["updates"]
    needed = [u for u in pending if not u["optional"] and not u["definitions"]]
    items = [_item(u["title"], flag=True) for u in needed]
    items += [_item(u["title"], "automatic") for u in pending if u["definitions"]]
    items += [_item(u["title"], "optional") for u in pending if u["optional"] and not u["definitions"]]

    if data["reboot"]:
        return _result("warn", "Restart needed to finish updating",
                       "Updates already installed do not protect the PC until it restarts.",
                       "Save your work and restart when it suits you.", items)
    if needed:
        return _result("warn", _plural(len(needed), "update") + " pending",
                       "Updates close security holes that are already public.",
                       "Install them from Windows Update.", items)
    if any(u["optional"] for u in pending):
        return _result("ok", "Up to date; optional updates available", items=items)
    return _result("ok", "Windows is up to date", items=items)


def startup(data):
    programs = data["programs"]
    enabled = [p for p in programs if p["enabled"]]
    missing = [p for p in enabled if p["missing"]]
    # Broken entries first, then the ones using most memory
    enabled.sort(key=lambda p: (not p["missing"], -(p["memory_mb"] or 0), p["name"].lower()))

    def value(program):
        if program["missing"]:
            return "file not found"
        if program["memory_mb"]:
            return f"{program['memory_mb']:.0f} MB in use"
        return ""

    items = [_item(p["name"], value(p), p["missing"]) for p in enabled]
    summary = _plural(len(enabled), "program") + (" starts" if len(enabled) == 1 else " start") + " with Windows"
    if len(enabled) >= STARTUP_TIP:
        return _result("tip", summary,
                       "Each one makes sign-in slower and may keep using memory in the background.",
                       "Turn off in Startup apps those you do not need right after signing in. "
                       "You can still open them by hand. Leave antivirus, audio and touchpad entries on.",
                       items)
    if missing:
        return _result("tip", summary + f", {len(missing)} no longer installed",
                       "The entry stayed behind after the program was removed. It is harmless.",
                       "You can turn it off in Startup apps.", items)
    return _result("ok", summary, items=items)


def disk(data):
    items, low, tight = [], [], []
    for drive in data["drives"]:
        name, free, total = drive["name"], drive["free"], drive["total"]
        if drive["system"] and free < SYSTEM_DRIVE_WARN:
            low.append(name)
        elif free < DRIVE_TIP and free < total * DRIVE_TIP_RATIO:
            tight.append(name)
        items.append(_item(name + (" (Windows)" if drive["system"] else ""),
                           f"{human_size(free)} free of {human_size(total)}",
                           name in low or name in tight))
    if low:
        return _result("warn", f"Little space left on {low[0]}",
                       "Windows needs free space to update and for its temporary files.",
                       "Start with the temporary files below, then move or remove what you no longer use.", items)
    if tight:
        return _result("tip", "Getting full: " + ", ".join(tight),
                       "Less than 10% of the drive is free.",
                       "Move large files to another drive or remove what you no longer use.", items)
    return _result("ok", "Enough free space", items=items)


def temp(data):
    places = data["places"]
    readable = [p for p in places if p["size"] is not None]
    if not readable:
        return unknown("The temporary folders could not be read.")
    total = sum(p["size"] for p in readable)
    items = [_item(p["name"], "could not be read" if p["size"] is None else human_size(p["size"]))
             for p in places]
    if total >= TEMP_TIP:
        return _result("tip", f"About {human_size(total)} could be freed",
                       "Temporary files unchanged for a week are rarely needed again.",
                       "Look inside the Recycle Bin first. Then use Temporary files in Storage to clean up.", items)
    return _result("ok", "Little to clean" + (f" ({human_size(total)})" if total >= MB else ""), items=items)
