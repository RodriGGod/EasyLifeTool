"""
App detection for EZLife Tool categories.

Finds installed apps for each file category from well-known install paths and
from the Windows "App Paths" registry. Detection is best effort: anything it
misses can still be added by hand from the UI.
"""
import glob
import os
import re


def detect_browsers():
    """Installed browsers (imported late: the browser detector needs Windows)."""
    from modules.browser.detector import detect_browsers as _detect
    return _detect()


# Per category: (display name, [exe names to look up in App Paths], [path patterns]).
# Patterns accept %ENVVARS% and glob wildcards (for versioned folders).
_PF = "%PROGRAMFILES%"
_PF86 = "%PROGRAMFILES(X86)%"
_LOCAL = "%LOCALAPPDATA%"

KNOWN_APPS = {
    "editor": [
        ("Visual Studio Code", ["Code.exe"], [
            _LOCAL + r"\Programs\Microsoft VS Code\Code.exe",
            _PF + r"\Microsoft VS Code\Code.exe",
        ]),
        ("VS Code Insiders", [], [
            _LOCAL + r"\Programs\Microsoft VS Code Insiders\Code - Insiders.exe",
        ]),
        ("Cursor", ["Cursor.exe"], [
            _LOCAL + r"\Programs\cursor\Cursor.exe",
            _PF + r"\cursor\Cursor.exe",
        ]),
        ("Windsurf", [], [_LOCAL + r"\Programs\Windsurf\Windsurf.exe"]),
        ("Zed", [], [_LOCAL + r"\Programs\Zed\Zed.exe"]),
        ("Sublime Text", ["sublime_text.exe"], [_PF + r"\Sublime Text*\sublime_text.exe"]),
        ("Notepad++", ["notepad++.exe"], [
            _PF + r"\Notepad++\notepad++.exe",
            _PF86 + r"\Notepad++\notepad++.exe",
        ]),
        ("IntelliJ IDEA", [], [
            _PF + r"\JetBrains\IntelliJ IDEA*\bin\idea64.exe",
            _LOCAL + r"\Programs\IntelliJ IDEA*\bin\idea64.exe",
        ]),
        ("PyCharm", [], [
            _PF + r"\JetBrains\PyCharm*\bin\pycharm64.exe",
            _LOCAL + r"\Programs\PyCharm*\bin\pycharm64.exe",
        ]),
        ("WebStorm", [], [
            _PF + r"\JetBrains\WebStorm*\bin\webstorm64.exe",
            _LOCAL + r"\Programs\WebStorm*\bin\webstorm64.exe",
        ]),
        ("Visual Studio", ["devenv.exe"], [
            _PF + r"\Microsoft Visual Studio\*\*\Common7\IDE\devenv.exe",
        ]),
        ("Vim", [], [_PF + r"\Vim\vim*\gvim.exe", _PF86 + r"\Vim\vim*\gvim.exe"]),
        ("Notepad", [], [r"%WINDIR%\System32\notepad.exe"]),
    ],
    "video": [
        ("VLC", ["vlc.exe"], [_PF + r"\VideoLAN\VLC\vlc.exe", _PF86 + r"\VideoLAN\VLC\vlc.exe"]),
        ("MPC-HC", ["mpc-hc64.exe"], [_PF + r"\MPC-HC\mpc-hc64.exe"]),
        ("MPC-BE", ["mpc-be64.exe"], [_PF + r"\MPC-BE*\mpc-be64.exe"]),
        ("mpv", ["mpv.exe"], [_PF + r"\mpv\mpv.exe"]),
        ("PotPlayer", ["PotPlayerMini64.exe"], [_PF + r"\DAUM\PotPlayer\PotPlayerMini64.exe"]),
        ("Windows Media Player", ["wmplayer.exe"], [
            _PF + r"\Windows Media Player\wmplayer.exe",
        ]),
    ],
    "image": [
        ("IrfanView", ["i_view64.exe"], [_PF + r"\IrfanView\i_view64.exe"]),
        ("XnView MP", ["xnviewmp.exe"], [_PF + r"\XnViewMP\xnviewmp.exe"]),
        ("ImageGlass", ["ImageGlass.exe"], [_PF + r"\ImageGlass\ImageGlass.exe"]),
        ("FastStone Image Viewer", ["FSViewer.exe"], [
            _PF86 + r"\FastStone Image Viewer\FSViewer.exe",
        ]),
        ("paint.net", ["paintdotnet.exe"], [_PF + r"\paint.net\paintdotnet.exe"]),
        ("GIMP", [], [_PF + r"\GIMP *\bin\gimp-[0-9]*.exe"]),
        ("Krita", ["krita.exe"], [_PF + r"\Krita (x64)\bin\krita.exe"]),
        ("Photoshop", ["Photoshop.exe"], [_PF + r"\Adobe\Adobe Photoshop*\Photoshop.exe"]),
    ],
    "pdf": [
        ("Adobe Acrobat", ["Acrobat.exe"], [
            _PF + r"\Adobe\Acrobat DC\Acrobat\Acrobat.exe",
            _PF86 + r"\Adobe\Acrobat DC\Acrobat\Acrobat.exe",
        ]),
        ("Adobe Reader", ["AcroRd32.exe"], [
            _PF86 + r"\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe",
        ]),
        ("SumatraPDF", ["SumatraPDF.exe"], [
            _LOCAL + r"\SumatraPDF\SumatraPDF.exe",
            _PF + r"\SumatraPDF\SumatraPDF.exe",
        ]),
        ("Foxit PDF Reader", ["FoxitPDFReader.exe"], [
            _PF86 + r"\Foxit Software\Foxit PDF Reader\FoxitPDFReader.exe",
            _PF + r"\Foxit Software\Foxit PDF Reader\FoxitPDFReader.exe",
        ]),
        ("PDF-XChange Editor", ["PDFXEdit.exe"], [
            _PF + r"\Tracker Software\PDF Editor\PDFXEdit.exe",
        ]),
    ],
    "music": [
        ("VLC", ["vlc.exe"], [_PF + r"\VideoLAN\VLC\vlc.exe", _PF86 + r"\VideoLAN\VLC\vlc.exe"]),
        ("foobar2000", ["foobar2000.exe"], [
            _PF + r"\foobar2000\foobar2000.exe",
            _PF86 + r"\foobar2000\foobar2000.exe",
        ]),
        ("AIMP", ["AIMP.exe"], [_PF + r"\AIMP\AIMP.exe", _PF86 + r"\AIMP\AIMP.exe"]),
        ("MusicBee", ["MusicBee.exe"], [_PF86 + r"\MusicBee\MusicBee.exe"]),
        ("Winamp", ["winamp.exe"], [_PF86 + r"\Winamp\winamp.exe"]),
        ("iTunes", ["iTunes.exe"], [_PF + r"\iTunes\iTunes.exe"]),
        ("Windows Media Player", ["wmplayer.exe"], [
            _PF + r"\Windows Media Player\wmplayer.exe",
        ]),
    ],
}

_APP_PATHS_KEY = r"Software\Microsoft\Windows\CurrentVersion\App Paths"


def _app_paths_lookup(exe_name):
    """Return the path registered for an exe in "App Paths", or None."""
    try:
        import winreg
    except ImportError:
        return None
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, _APP_PATHS_KEY + "\\" + exe_name) as key:
                value, _ = winreg.QueryValueEx(key, "")
            path = os.path.expandvars(str(value).strip().strip('"'))
            if path:
                return path
        except OSError:
            continue
    return None


def _expand(pattern):
    """Expand env vars and wildcards; return matching paths, newest version last."""
    expanded = re.sub(r"%([^%]+)%", lambda m: os.environ.get(m.group(1), m.group(0)), pattern)
    if "%" in expanded:  # an env var that does not exist on this machine
        return []
    if any(ch in expanded for ch in "*?["):
        return sorted(glob.glob(expanded))
    return [expanded]


def find_app(exe_names, patterns, lookup=_app_paths_lookup, exists=os.path.isfile):
    """Return the first existing path for an app, or None."""
    for exe in exe_names:
        path = lookup(exe)
        if path and exists(path):
            return path
    for pattern in patterns:
        matches = [p for p in _expand(pattern) if exists(p)]
        if matches:
            return matches[-1]
    return None


def detect_targets(cat_id):
    """
    Detect installed apps for a category.

    Returns:
        list: dictionaries with 'nombre' and 'ruta' keys
    """
    if cat_id == "browser":
        return detect_browsers()

    encontrados = []
    vistas = set()

    def add(nombre, ruta):
        clave = os.path.normcase(ruta)
        if clave not in vistas:
            vistas.add(clave)
            encontrados.append({"nombre": nombre, "ruta": ruta})

    for nombre, exes, patterns in KNOWN_APPS.get(cat_id, []):
        ruta = find_app(exes, patterns)
        if ruta:
            add(nombre, ruta)

    if cat_id == "pdf":
        # Browsers are perfectly good PDF readers.
        for nav in detect_browsers():
            add(nav["nombre"], nav["ruta"])

    return encontrados
