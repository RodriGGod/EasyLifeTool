"""
Drivers: shows which drivers the PC has, asks Windows Update which ones it can
update, and installs the ones the user confirms. For what Windows Update does
not carry (graphics above all), it opens the maker's official page.

Scanning is read only. Nothing is ticked for the user.
"""
import os

from core.logger import get_logger
from modules.drivers import collectors, installer, rules

_log = get_logger('drivers')

_data = None       # collectors.installed() of the last scan
_pending = None    # collectors.pending() of the last search; None = not asked yet


def scan():
    """Read the installed drivers. Forgets the last Windows Update answer."""
    global _data, _pending
    _data = collectors.installed()
    _pending = None
    return rules.present(_data, None)


def search_updates():
    """Ask Windows Update. Can take minutes."""
    global _pending
    _pending = collectors.pending()
    return rules.present(_data, _pending)


def install(ids):
    """
    Install updates from the last search that the user ticked and confirmed.

    Returns:
        dict: {"failed": [{"label", "reason"}], "installed": [title],
               "reboot": bool, "view": what the section shows now}
    """
    global _data, _pending
    offered = {u["id"].lower(): u for u in (_pending or {}).get("updates") or [] if u.get("id")}
    chosen = [offered[i] for i in installer.valid_ids(ids) if i in offered]
    result = installer.install([{"id": u["id"].lower(), "title": u["title"]} for u in chosen])
    done = set(result["installed"])
    titles = [u["title"] for u in chosen if u["id"].lower() in done]
    if done:
        _pending = {"updates": [u for u in _pending["updates"] if (u.get("id") or "").lower() not in done]}
        try:
            # Their new versions and dates
            _data = collectors.installed()
        except Exception:
            _log.exception("No se pudieron volver a leer los drivers")
    return {"failed": result["failed"], "installed": titles, "reboot": result["reboot"],
            "view": rules.present(_data, _pending)}


def open_link(link_id):
    """Open an official download page, by its id in rules.LINKS."""
    url = rules.LINKS[link_id]["url"]
    os.startfile(url)
