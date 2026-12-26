"""
Streaming booster: the apps and web pages the user opens to stream, chosen once
and opened together.

Stored in config.json under "boosters" > "streaming":
    {"apps": [{"nombre", "ruta", "args", "activo"}]}
`ruta` is a program (.exe), a shortcut (.lnk) or a web address.
"""
import os
import re

import psutil

from core.config import get_config
from core.logger import get_logger
from modules.detector import find_app
from utils.elevation import ElevationCancelled, launch

_log = get_logger('boosters')

_PF = "%PROGRAMFILES%"
_PF86 = "%PROGRAMFILES(X86)%"
# (name, [exe names in "App Paths"], [path patterns], arguments). Best effort:
# anything else is added by hand.
KNOWN_APPS = [
    ("OBS Studio", ["obs64.exe"], [_PF + r"\obs-studio\bin\64bit\obs64.exe"], ""),
    ("Streamlabs Desktop", [], [_PF + r"\Streamlabs OBS\Streamlabs OBS.exe"], ""),
    ("Elgato Stream Deck", ["StreamDeck.exe"], [_PF + r"\Elgato\StreamDeck\StreamDeck.exe"], ""),
    ("Elgato Wave Link", [], [_PF + r"\Elgato\WaveLink\WaveLink.exe"], ""),
    ("Voicemeeter", [], [
        _PF86 + r"\VB\Voicemeeter\voicemeeter8x64.exe",
        _PF86 + r"\VB\Voicemeeter\voicemeeterpro.exe",
        _PF86 + r"\VB\Voicemeeter\voicemeeter.exe",
    ], ""),
    # Discord's program folder changes with each update; its updater starts the current one
    ("Discord", [], [r"%LOCALAPPDATA%\Discord\Update.exe"], "--processStart Discord.exe"),
    ("Spotify", ["Spotify.exe"], [r"%APPDATA%\Spotify\Spotify.exe"], ""),
]

_URL = re.compile(r"^https?://\S+$", re.IGNORECASE)


def is_url(ruta):
    return bool(_URL.match(ruta))


def _id(ruta):
    return ruta.lower()


def clean(app):
    """A stored or new entry made safe to use, or None if it is not valid."""
    if not isinstance(app, dict) or not isinstance(app.get("ruta"), str):
        return None
    ruta = app["ruta"].strip().strip('"')
    if not is_url(ruta) and not (os.path.isabs(ruta) and ruta.lower().endswith((".exe", ".lnk"))):
        return None
    nombre = app.get("nombre")
    if not isinstance(nombre, str) or not nombre.strip():
        nombre = re.sub(r"^https?://(www\.)?", "", ruta).rstrip("/") if is_url(ruta) \
            else os.path.splitext(os.path.basename(ruta.replace("\\", "/")))[0]
    args = app.get("args")
    return {
        "nombre": nombre.strip()[:80],
        "ruta": ruta,
        "args": args if isinstance(args, str) and not is_url(ruta) else "",
        "activo": app.get("activo") is not False,
    }


def _load(config):
    config.load()   # another EZLife process may have saved since
    stored = config.get_booster("streaming").get("apps", [])
    apps, seen = [], set()
    for app in stored if isinstance(stored, list) else []:
        app = clean(app)
        if app and _id(app["ruta"]) not in seen:
            seen.add(_id(app["ruta"]))
            apps.append(app)
    return apps


def _save(config, apps):
    return config.update_booster("streaming", {"apps": apps})


def _state(config, error=""):
    apps = _load(config)
    chosen = {_id(a["ruta"]) for a in apps}
    suggested = []
    for nombre, exes, patterns, args in KNOWN_APPS:
        ruta = find_app(exes, patterns)
        if ruta and _id(ruta) not in chosen:
            suggested.append({"nombre": nombre, "ruta": ruta, "args": args})
    return {
        "ok": not error,
        "error": error,
        "apps": [{**a, "id": _id(a["ruta"]), "url": is_url(a["ruta"]),
                  "missing": not is_url(a["ruta"]) and not os.path.isfile(a["ruta"])} for a in apps],
        "suggested": suggested,
    }


def get(config=None):
    """
    Returns:
        dict: {"ok", "error", "apps": the set-up in opening order,
               "suggested": streaming apps found on this PC and not in it}
    """
    return _state(config or get_config())


def add(ruta, nombre="", args="", config=None):
    """Add a program, shortcut or web page to the set-up."""
    config = config or get_config()
    app = clean({"ruta": ruta, "nombre": nombre, "args": args})
    if app is None:
        return _state(config, "Write a web address (https://...) or the full path of an .exe or .lnk file")
    if not is_url(app["ruta"]) and not os.path.isfile(app["ruta"]):
        return _state(config, "That file does not exist")
    apps = _load(config)
    if any(_id(a["ruta"]) == _id(app["ruta"]) for a in apps):
        return _state(config, "It is already in your set-up")
    if not _save(config, apps + [app]):
        return _state(config, "Could not write the config file")
    return _state(config)


def remove(app_id, config=None):
    """Take an entry out of the set-up. Nothing is uninstalled or closed."""
    config = config or get_config()
    apps = _load(config)
    left = [a for a in apps if _id(a["ruta"]) != app_id]
    if len(left) != len(apps) and not _save(config, left):
        return _state(config, "Could not write the config file")
    return _state(config)


def set_active(app_id, active, config=None):
    """Switch an entry on or off without taking it out."""
    config = config or get_config()
    apps = _load(config)
    for app in apps:
        if _id(app["ruta"]) == app_id:
            app["activo"] = bool(active)
    if not _save(config, apps):
        return _state(config, "Could not write the config file")
    return _state(config)


def running_programs():
    """Paths of the programs open now, lower case."""
    found = set()
    for proc in psutil.process_iter(["exe"]):
        if proc.info["exe"]:
            found.add(proc.info["exe"].lower())
    return found


def _open(app):
    if is_url(app["ruta"]):
        os.startfile(app["ruta"])   # the default browser
    elif app["ruta"].lower().endswith(".lnk"):
        launch(app["ruta"], None)   # the shortcut brings its own arguments and folder
    else:
        # From its own folder: OBS and others do not find their files otherwise
        launch(app["ruta"], app["args"] or None, os.path.dirname(app["ruta"]))


def start(config=None):
    """
    Open every entry that is switched on, in order. A program that is already
    open is left as it is.

    Returns:
        dict: {"results": [{"nombre", "status": "opened" | "already" | "failed", "reason"}]}
    """
    config = config or get_config()
    running = running_programs()
    results = []
    for app in _load(config):
        if not app["activo"]:
            continue
        result = {"nombre": app["nombre"], "status": "opened", "reason": ""}
        # With arguments, the program that stays open is another one (Discord's updater)
        if not app["args"] and _id(app["ruta"]) in running:
            result["status"] = "already"
        elif not is_url(app["ruta"]) and not os.path.isfile(app["ruta"]):
            result.update(status="failed", reason="The file is no longer there")
        else:
            try:
                _open(app)
            except (ElevationCancelled, OSError) as e:
                result.update(status="failed", reason=str(e))
        results.append(result)
    _log.info(f"Streaming booster: {[(r['nombre'], r['status']) for r in results]}")
    return {"results": results}
