"""
Driver data -> what the UI shows. Pure functions.

Only two things count as "there is an update": Windows Update offers one for
this PC, or the user looks on the maker's own page (EZLife links to it and shows
the installed version and date to compare). An old date alone is not a problem:
many drivers are finished and never change.
"""
import re

# Device Manager class -> group shown. What is not here goes to "Other".
GROUPS = {
    "DISPLAY": "Graphics", "NET": "Network", "MEDIA": "Sound", "AUDIOENDPOINT": "Sound",
    "BLUETOOTH": "Bluetooth", "USB": "USB", "SYSTEM": "Motherboard and chipset",
    "PROCESSOR": "Motherboard and chipset", "SCSIADAPTER": "Storage", "HDC": "Storage",
    "DISKDRIVE": "Storage", "HIDCLASS": "Keyboard, mouse and controllers",
    "KEYBOARD": "Keyboard, mouse and controllers", "MOUSE": "Keyboard, mouse and controllers",
    "MONITOR": "Monitors", "CAMERA": "Cameras", "IMAGE": "Cameras", "PRINTER": "Printers",
    "PRINTQUEUE": "Printers", "FIRMWARE": "Firmware",
    "SOFTWARECOMPONENT": "Maker add-ons", "EXTENSION": "Maker add-ons",
}
GROUP_ORDER = [
    "Graphics", "Network", "Sound", "Bluetooth", "Motherboard and chipset", "Storage", "USB",
    "Keyboard, mouse and controllers", "Monitors", "Cameras", "Printers", "Firmware",
    "Maker add-ons", "Other",
]

# Official download pages. Opened only by id, never from text read on the PC.
LINKS = {
    "nvidia": {"name": "NVIDIA", "url": "https://www.nvidia.com/Download/index.aspx"},
    "amd": {"name": "AMD", "url": "https://www.amd.com/en/support/download/drivers.html"},
    "intel": {"name": "Intel", "url": "https://www.intel.com/content/www/us/en/support/detect.html"},
    "asus": {"name": "ASUS", "url": "https://www.asus.com/support/download-center/"},
    "msi": {"name": "MSI", "url": "https://www.msi.com/support/download"},
    "gigabyte": {"name": "GIGABYTE", "url": "https://www.gigabyte.com/Support"},
    "asrock": {"name": "ASRock", "url": "https://www.asrock.com/support/index.asp"},
    "dell": {"name": "Dell", "url": "https://www.dell.com/support/home"},
    "hp": {"name": "HP", "url": "https://support.hp.com/drivers"},
    "lenovo": {"name": "Lenovo", "url": "https://pcsupport.lenovo.com/"},
    "acer": {"name": "Acer", "url": "https://www.acer.com/support"},
}

# Words in the maker's name -> link id. Chip makers first: they publish their own drivers.
_CHIP_MAKERS = [
    (("nvidia",), "nvidia"),
    (("advanced micro devices", "amd", "ati technologies"), "amd"),
    (("intel",), "intel"),
]
_PC_MAKERS = [
    (("asustek", "asus"), "asus"), (("micro-star", "msi"), "msi"), (("gigabyte", "giga-byte"), "gigabyte"),
    (("asrock",), "asrock"), (("dell", "alienware"), "dell"), (("hewlett", "hp"), "hp"),
    (("lenovo",), "lenovo"), (("acer",), "acer"),
]

# Parts that come with the motherboard or the laptop: their maker publishes these drivers.
_BOARD_GROUPS = {"Network", "Sound", "Bluetooth", "Motherboard and chipset", "Storage", "USB", "Firmware"}

_GRAPHICS_NOTE = ("Windows Update usually carries an older graphics driver than the maker's page. "
                  "For games, compare this version with the one on the maker's page.")
_FIRMWARE_NOTE = ("This updates the firmware of the device, not just a file in Windows. "
                  "Do not turn the PC off while it installs, and on a laptop plug it in first.")


def _match(text, table):
    text = (text or "").lower()
    for keys, link_id in table:
        if any(re.search(r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])", text) for key in keys):
            return link_id
    return None


def pc_link(pc):
    """Support page of whoever built the PC, or of its motherboard."""
    pc = pc or {}
    return _match(pc.get("manufacturer"), _PC_MAKERS) or _match(pc.get("board_manufacturer"), _PC_MAKERS)


def is_builtin(device):
    """Written by Microsoft and delivered with Windows: updated with Windows itself."""
    return (device.get("provider") or "").strip().lower() == "microsoft"


def group_of(device_class):
    return GROUPS.get((device_class or "").upper(), "Other")


def _same_hardware(update, device):
    wanted = (update.get("hardware_id") or "").lower()
    if wanted and wanted == (device.get("hardware_id") or "").lower():
        return True
    model = (update.get("model") or "").strip().lower()
    return bool(model) and model == (device.get("name") or "").strip().lower()


def present_devices(data):
    """
    One row per driver (the same driver on several devices counts once).

    Returns:
        list: [{"id", "name", "group", "maker", "version", "date", "builtin",
                "count", "link", "note", "hardware_id"}]
    """
    board = pc_link(data.get("pc"))
    rows = {}
    for device in data.get("devices") or []:
        name = (device.get("name") or "").strip()
        version = (device.get("version") or "").strip()
        if not name or not version:
            continue
        key = (name.lower(), version)
        if key in rows:
            rows[key]["count"] += 1
            continue
        group = group_of(device.get("device_class"))
        builtin = is_builtin(device)
        maker = (device.get("provider") or device.get("manufacturer") or "").strip()
        link = None
        if not builtin:
            link = _match(maker, _CHIP_MAKERS) or _match(device.get("manufacturer"), _CHIP_MAKERS)
            if not link and group in _BOARD_GROUPS:
                link = board
        rows[key] = {
            "id": name + "|" + version, "name": name, "group": group, "maker": maker,
            "version": version, "date": device.get("date"), "builtin": builtin, "count": 1,
            "link": link, "hardware_id": device.get("hardware_id"),
            "note": _GRAPHICS_NOTE if group == "Graphics" and link else "",
        }
    order = {name: index for index, name in enumerate(GROUP_ORDER)}
    return sorted(rows.values(), key=lambda r: (order[r["group"]], r["name"].lower()))


def present_updates(pending, devices):
    """
    What Windows Update offers, next to what is installed now.

    Returns:
        list: [{"id", "title", "group", "maker", "date", "size", "optional",
                "device", "installed_version", "installed_date", "notes"}]
    """
    rows = []
    for update in pending.get("updates") or []:
        if not update.get("id") or not update.get("title"):
            continue
        device = next((d for d in devices if _same_hardware(update, d)), None)
        group = group_of(update.get("device_class"))
        if group == "Other" and device:
            group = device["group"]
        notes = []
        if group == "Firmware":
            notes.append(_FIRMWARE_NOTE)
        if group == "Graphics":
            notes.append("The screen may go black for a few seconds while it installs.")
        if group in ("Network", "Bluetooth"):
            notes.append("The connection may drop for a moment while it installs.")
        date = update.get("date")
        if device and date and device["date"] and date <= device["date"]:
            notes.append("By its date it is not newer than the one installed. Windows offers it "
                         "because it rates it as a better match for this device.")
        rows.append({
            "id": update["id"], "title": update["title"], "group": group,
            "maker": (update.get("provider") or update.get("manufacturer") or "").strip(),
            "date": date, "size": int(update.get("size") or 0), "optional": bool(update.get("optional")),
            "device": device["name"] if device else (update.get("model") or ""),
            "installed_version": device["version"] if device else "",
            "installed_date": device["date"] if device else None,
            "notes": notes,
        })
    order = {name: index for index, name in enumerate(GROUP_ORDER)}
    return sorted(rows, key=lambda r: (order[r["group"]], r["title"].lower()))


def present(data, pending):
    """
    Everything the Drivers section shows.

    Args:
        data: collectors.installed(), or None before the first scan
        pending: collectors.pending(), or None while Windows Update has not answered

    Returns:
        dict: {"devices", "updates" (None = not known yet), "pc", "links"}
    """
    devices = present_devices(data or {})
    pc = (data or {}).get("pc") or {}
    link = pc_link(pc)
    return {
        "devices": devices,
        "updates": None if pending is None else present_updates(pending, devices),
        "pc": {
            "name": " ".join(filter(None, [(pc.get("manufacturer") or "").strip(), (pc.get("model") or "").strip()])),
            "board": " ".join(filter(None, [(pc.get("board_manufacturer") or "").strip(),
                                            (pc.get("board_model") or "").strip()])),
            "link": link,
        },
        "links": {link_id: info["name"] for link_id, info in LINKS.items()},
    }
