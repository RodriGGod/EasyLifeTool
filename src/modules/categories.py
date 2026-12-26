"""
Category definitions for EZLife Tool.

A category is a kind of thing Windows opens with a default app (web links,
code files, videos...). Each one has its own list of apps and its own hotkey,
which rotates between those apps.

This file is the single source of truth: the UI, the daemon, the file opener
and the Windows registration are all driven from CATEGORIES.
"""
import os

# kind 'url'  -> handled by EZLife_Browser.exe (registered by the installer)
# kind 'file' -> handled by EZLife_Open.exe (registered per user at runtime)
CATEGORIES = [
    {
        "id": "browser",
        "nombre": "Browsers",
        "descripcion": "Web Executable Management",
        "icono": "🌍",
        "kind": "url",
        "atajo": "alt gr+b",
        "extensiones": [],
    },
    {
        "id": "editor",
        "nombre": "Code Editors",
        "descripcion": "Source & Text Files",
        "icono": "💻",
        "kind": "file",
        # "alt gr+e" types the euro sign on Spanish keyboards, so it is avoided.
        "atajo": "alt gr+c",
        "extensiones": [
            ".txt", ".md", ".log", ".csv", ".json", ".xml", ".yml", ".yaml",
            ".toml", ".ini", ".cfg", ".conf", ".py", ".js", ".ts", ".jsx",
            ".tsx", ".css", ".scss", ".vue", ".svelte", ".c", ".h", ".cpp",
            ".hpp", ".cs", ".java", ".kt", ".go", ".rs", ".php", ".rb",
            ".lua", ".sql", ".sh", ".ps1",
        ],
    },
    {
        "id": "video",
        "nombre": "Video",
        "descripcion": "Video Players",
        "icono": "🎬",
        "kind": "file",
        "atajo": "alt gr+v",
        "extensiones": [
            ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm", ".flv", ".m4v",
            ".mpg", ".mpeg", ".3gp",
        ],
    },
    {
        "id": "image",
        "nombre": "Images",
        "descripcion": "Image Viewers & Editors",
        "icono": "🖼️",
        "kind": "file",
        "atajo": "alt gr+i",
        "extensiones": [
            ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff",
            ".heic", ".avif",
        ],
    },
    {
        "id": "pdf",
        "nombre": "PDF",
        "descripcion": "PDF Readers",
        "icono": "📄",
        "kind": "file",
        "atajo": "alt gr+p",
        "extensiones": [".pdf"],
    },
    {
        "id": "music",
        "nombre": "Music",
        "descripcion": "Audio Players",
        "icono": "🎵",
        "kind": "file",
        "atajo": "alt gr+m",
        "extensiones": [
            ".mp3", ".flac", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".wma",
        ],
    },
]

_BY_ID = {c["id"]: c for c in CATEGORIES}
_BY_EXT = {ext: c for c in CATEGORIES for ext in c["extensiones"]}

# EZLife's own executables must never be used as a target: Windows would hand
# the link or file straight back to EZLife and loop forever.
OWN_EXECUTABLES = {"ezlife_browser.exe", "ezlife_open.exe", "ezlife_config.exe", "controlador.exe"}


def get_category(cat_id):
    """Return the category definition for an id, or None."""
    return _BY_ID.get(cat_id)


def category_for_path(path):
    """Return the category that handles a file path (by extension), or None."""
    ext = os.path.splitext(path)[1].lower()
    return _BY_EXT.get(ext)


def is_valid_target_path(ruta, check_exists=True):
    """True if `ruta` is an .exe EZLife may launch as a target."""
    if not isinstance(ruta, str) or not ruta.lower().endswith(".exe"):
        return False
    # Windows paths, also when checked from another OS (tests).
    name = ruta.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if name in OWN_EXECUTABLES:
        return False
    return os.path.isfile(ruta) if check_exists else True
