"""
PC health scan. READ ONLY: every check looks at the PC and explains what it
found; nothing in this package changes, deletes or installs anything.

collectors.py reads Windows, rules.py turns that data into a recommendation.
"""
from core.logger import get_logger
from modules.health import collectors, rules

_log = get_logger('health')

# Order shown in the UI. `settings_uri` is the Windows page where the user can
# act on the recommendation.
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
        "collect": collectors.startup, "evaluate": rules.startup,
        "settings_uri": "ms-settings:startupapps", "settings_label": "Startup apps",
    },
    {
        "id": "disk", "group": "Optimization", "name": "Disk space",
        "collect": collectors.disk, "evaluate": rules.disk,
        "settings_uri": "ms-settings:storagesense", "settings_label": "Storage",
    },
    {
        "id": "temp", "group": "Optimization", "name": "Temporary files",
        "collect": collectors.temp, "evaluate": rules.temp,
        "settings_uri": "ms-settings:storagesense", "settings_label": "Storage",
    },
]


def list_checks():
    """What the UI needs to draw the list before scanning."""
    return [
        {key: check[key] for key in ("id", "group", "name", "settings_label")}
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


def settings_uri(check_id):
    """Windows Settings page for a check."""
    return _get_check(check_id)["settings_uri"]
