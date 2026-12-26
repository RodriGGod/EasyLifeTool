"""
PC health scan. Scanning is read only: every check looks at the PC and explains
what it found. Changes happen only through run_action(), with the items the user
chose in the UI.

collectors.py, startup.py and temp_files.py read Windows; rules.py turns that
data into a recommendation.
"""
from core.logger import get_logger
from modules.health import collectors, rules, startup, temp_files

_log = get_logger('health')

_TEMP_CONFIRM = ("You can restore them from the Recycle Bin if something is missing. "
                 "The space is freed when you empty it.")

# Order shown in the UI. `settings_uri` is the Windows page where the user can
# act on the recommendation. `actions` are the changes EZLife can make itself: each
# item of the result that carries that action's id can be selected for it, and the
# UI asks for confirmation. With `switch`, each item gets an on/off switch instead.
CHECKS = [
    {
        "id": "antivirus", "group": "Security", "name": "Antivirus",
        "collect": collectors.antivirus, "evaluate": rules.antivirus,
        "settings_uri": "ms-settings:windowsdefender", "settings_label": "Windows Security",
    },
    {
        "id": "firewall", "group": "Security", "name": "Firewall",
        "collect": collectors.firewall, "evaluate": rules.firewall,
        "settings_uri": "ms-settings:windowsdefender", "settings_label": "Windows Security",
    },
    {
        "id": "updates", "group": "Security", "name": "Windows updates",
        "collect": collectors.updates, "evaluate": rules.updates,
        "settings_uri": "ms-settings:windowsupdate", "settings_label": "Windows Update",
    },
    {
        "id": "startup", "group": "Optimization", "name": "Startup programs",
        "collect": startup.list_programs, "evaluate": rules.startup,
        "settings_uri": "ms-settings:startupapps", "settings_label": "Startup apps",
        "actions": [
            # One switch per program, without confirmation: it can be undone right there
            {"id": "off", "switch": True, "run": lambda ids: startup.set_enabled(ids, False)},
            {"id": "on", "switch": True, "run": lambda ids: startup.set_enabled(ids, True)},
        ],
    },
    {
        "id": "disk", "group": "Optimization", "name": "Disk space",
        "collect": collectors.disk, "evaluate": rules.disk,
        "settings_uri": "ms-settings:storagesense", "settings_label": "Storage",
    },
    {
        "id": "temp", "group": "Optimization", "name": "Temporary files",
        "collect": temp_files.collect, "evaluate": rules.temp,
        "settings_uri": "ms-settings:storagesense", "settings_label": "Storage",
        "actions": [
            {
                "id": "safe", "title": "Safe to remove", "label": "Move to Recycle Bin",
                "note": "Known leftovers. Your programs and your files do not depend on them.",
                "confirm": _TEMP_CONFIRM, "select_all": True, "run": temp_files.remove,
            },
            {
                "id": "review", "title": "Look first", "label": "Move to Recycle Bin",
                "note": "EZLife knows what it is, but only you know if you still want it.",
                "confirm": _TEMP_CONFIRM, "run": temp_files.remove,
            },
            {
                "id": "unknown", "title": "Not identified", "label": "Move to Recycle Bin",
                "note": "Not recommended: EZLife cannot tell what this is. If in doubt, leave it.",
                "confirm": _TEMP_CONFIRM, "run": temp_files.remove,
            },
        ],
    },
]


def list_checks():
    """What the UI needs to draw the list before scanning."""
    return [
        {
            **{key: check[key] for key in ("id", "group", "name", "settings_label")},
            "actions": [
                {key: value for key, value in action.items() if key != "run"}
                for action in check.get("actions", [])
            ],
        }
        for check in CHECKS
    ]


def _get_check(check_id):
    for check in CHECKS:
        if check["id"] == check_id:
            return check
    raise ValueError(f"Unknown health check: {check_id}")


def run_check(check_id):
    """
    Run one check. A check that cannot read its data reports "unknown": it
    never passes as OK and never stops the others.

    Returns:
        dict: {"id", "status", "summary", "items", "why", "advice"}
    """
    check = _get_check(check_id)
    try:
        result = check["evaluate"](check["collect"]())
    except Exception as e:
        _log.exception(f"Error en la comprobación {check_id}")
        result = rules.unknown(str(e) or type(e).__name__)
    return {"id": check_id, **result}


def run_action(check_id, action_id, ids):
    """
    Apply a change to the items the user selected and confirmed, then check again.

    Returns:
        dict: {"failed": [{"label", "reason"}], "result": the new check result}
    """
    for action in _get_check(check_id).get("actions", []):
        if action["id"] == action_id:
            break
    else:
        raise ValueError(f"Unknown action: {check_id}/{action_id}")
    try:
        failed = action["run"](ids)
    except Exception as e:
        _log.exception(f"Error en la acción {check_id}/{action_id}")
        failed = [{"label": check_id, "reason": str(e) or type(e).__name__}]
    return {"failed": failed, "result": run_check(check_id)}


def settings_uri(check_id):
    """Windows Settings page for a check."""
    return _get_check(check_id)["settings_uri"]
