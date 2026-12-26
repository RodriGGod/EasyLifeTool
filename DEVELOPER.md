# EZLife Tool - Developer Documentation

## Project Structure

```
src/
├── main.py                    # Entry point: Configuration GUI        -> EZLife_Config.exe
├── controlador.py             # Entry point: Background hotkey daemon -> controlador.exe
├── proxy.py                   # Entry point: Browser proxy (URLs)     -> EZLife_Browser.exe
├── open_file.py               # Entry point: File opener (files)      -> EZLife_Open.exe
│
├── core/                      # Core shared functionality
│   ├── config.py              # Configuration: schema, migration, atomic save
│   ├── paths.py               # Path resolution utilities
│   ├── registry.py            # Autostart (Run key)
│   ├── file_assoc.py          # Registers file categories in Windows "Default apps"
│   └── logger.py
│
├── modules/                   # Feature logic
│   ├── categories.py          # THE list of categories (single source of truth)
│   ├── detector.py            # Finds installed apps per category
│   ├── switcher.py            # CategoryModule: rotation + hotkey + tooltip
│   ├── opener.py              # Opens a file with the category's current app
│   └── browser/
│       ├── detector.py        # Browser detection (registry)
│       └── proxy.py           # Opens a URL with the current browser
│
├── ui/
│   ├── api.py                 # PyWebview API bridge
│   ├── validation.py          # Validates what the UI sends
│   └── web/                   # HTML/CSS/JS files
│
├── utils/
│   ├── process.py             # Process management
│   └── tooltip.py             # Visual feedback
│
├── ezlife.spec                # Combined onedir build spec (4 exes, shared _internal)
└── dist/EZLife/               # Compiled onedir output (gitignored)

tests/                         # pytest suite (runs on any OS; CI runs it on Windows)
```

## How it works

Windows protects the "default app" setting: a program cannot change it for the
user (the `UserChoice` registry keys are guarded). EZLife never tries to.
Instead EZLife itself is the default app, and forwards to the real one:

```
link clicked  -> Windows -> EZLife_Browser.exe <url>  -> current browser
file opened   -> Windows -> EZLife_Open.exe <file>    -> current app of the file's category
hotkey        -> controlador.exe -> moves that category's index in config.json
```

- **URLs** are registered by the installer (HKLM, `StartMenuInternet` client).
- **File categories** are registered per user at runtime (HKCU, no admin) by
  `core/file_assoc.py`, when the user saves or presses *OPEN DEFAULT APPS*.
  Each category appears in Windows as its own app: "EZLife Video", "EZLife PDF"...
  The user then picks it once per file type in Settings.
- `EZLife_Open.exe --unregister` removes that registration (the uninstaller calls it).

Two rules keep this safe:

- EZLife's own executables are never valid targets (`is_valid_target_path`), and
  neither proxy falls back to "the Windows default app". Both would make EZLife
  call itself in a loop.
- Extensions that Windows needs to run things (`.exe`, `.bat`, `.cmd`, `.lnk`)
  are not claimed by any category.

## Adding a category

Add one entry to `CATEGORIES` in `modules/categories.py`:

```python
{
    "id": "ebook",                 # key in config.json and in the registry
    "nombre": "E-books",           # shown in the UI and in Windows ("EZLife E-books")
    "descripcion": "E-book Readers",
    "icono": "📚",                 # tooltip icon
    "kind": "file",
    "atajo": "alt gr+k",           # default hotkey (must be unique)
    "extensiones": [".epub", ".mobi"],   # must not belong to another category
},
```

and, optionally, its well-known apps to `KNOWN_APPS` in `modules/detector.py`.
The UI tab, the hotkey, the opener and the Windows registration all follow from
that entry. `tests/test_categories.py` checks the uniqueness rules.

## Building

### Development Mode

```bash
python src/main.py              # Configuration GUI
python src/controlador.py       # Background daemon
python src/proxy.py <url>       # Browser proxy
python src/open_file.py <file>  # File opener
python -m pytest tests          # Tests
```

### Production Build

```bash
cd src
pyinstaller --clean --noconfirm ezlife.spec
# Output: dist/EZLife/ with EZLife_Config.exe, controlador.exe,
# EZLife_Browser.exe, EZLife_Open.exe and a shared _internal/ folder.
```

## Configuration

Stored in `%APPDATA%\EZLifeTool\config.json`:

```json
{
    "categorias": {
        "browser": {
            "atajo": "alt gr+b",
            "activos": [
                {"nombre": "Brave Browser", "ruta": "C:\\...\\brave.exe"},
                {"nombre": "Chrome", "ruta": "C:\\...\\chrome.exe"}
            ],
            "indice": 0
        },
        "video": {"atajo": "alt gr+v", "activos": [], "indice": 0}
    }
}
```

`activos` is the rotation order; `indice` is the app currently in use.
Files written by EZLife 1.0 (`atajo`, `navegadores_activos`, `indice_actual`)
are migrated when loaded.

```python
from core.config import get_config

config = get_config()
config.get_category('video')            # {"atajo", "activos", "indice"} with defaults
config.current_target('video')          # {"nombre", "ruta"} or None
config.update_category('video', indice=1)   # changes ONLY that category
```

Several processes share this file (GUI, daemon, proxies), so `save` writes to a
temporary file and swaps it in, and writers go through `update_category` /
`update_categories` instead of rewriting the whole file.

## Logs

`%APPDATA%\EZLifeTool\logs\` — one file per process (`daemon.log`, `opener.log`,
`browser.log`, `config.log`, `registry.log`).
