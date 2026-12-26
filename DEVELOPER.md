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
│   ├── health/                # PC health scan
│   │   ├── collectors.py      # Reads Windows, returns plain data
│   │   ├── startup.py         # Startup programs: list, turn on/off
│   │   ├── temp_files.py      # Temporary files: measure, group, recycle
│   │   ├── temp_identify.py   # What a temporary folder is, and how safe to remove
│   │   └── rules.py           # Data -> status + recommendation (pure functions)
│   ├── uninstaller/           # Installed programs
│   │   ├── programs.py        # Reads the registry list, folders and sizes
│   │   ├── usage.py           # When a program was last opened
│   │   ├── names.py           # Compares program names with folder names
│   │   ├── rules.py           # What it is, what happens without it, recommendation
│   │   └── leftovers.py       # What stays after uninstalling
│   ├── drivers/               # Drivers
│   │   ├── collectors.py      # Installed drivers; what Windows Update offers
│   │   ├── rules.py           # Groups, makers' official pages, update next to installed
│   │   └── installer.py       # Windows Update installs what the user confirmed
│   ├── boosters/              # One-button helpers
│   │   ├── game.py            # What is open and not needed to play; closes it
│   │   ├── rules.py           # Never listed / suggested / better left open (pure)
│   │   └── streaming.py       # The streaming set-up: saved once, opened together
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
│   ├── elevation.py           # Starts programs, or EZLife itself as administrator
│   ├── recycle.py             # Recycle Bin
│   ├── windows.py             # Visible windows; asking them to close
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

## PC health scan

Scanning is read only. Changes go through `run_action()`, with the ids of the
items the user chose. Startup programs have a switch each, applied at once because
it can be undone there; the rest is ticked and confirmed in a dialog:

- **Startup programs** are turned off like Task Manager does it, with a mark in
  `StartupApproved`. The entry is never deleted, so it can be turned back on.
  Machine-wide entries need administrator: `utils/elevation.py` starts a hidden
  copy of `EZLife_Config` as administrator (`--set-startup`) that does only that,
  with one Windows prompt. The result is read back from
  the registry, not assumed.
- **Temporary files** go to the Recycle Bin. Only what has not changed or been
  created in the last 7 days is offered, and that is checked again when removing.
  A folder with something open is left whole. Ids are matched against a fresh
  listing and never used as paths.

`temp_identify.py` decides what each temporary folder is: by name patterns known
for certain, then by its content (personal file types, company in the version data
of its programs). Add a pattern to `KNOWN_FOLDERS` as "safe" only when the
program is known to recreate or no longer need it. Whatever is not recognised is
shown as "Not identified" and never recommended.

Every change is written to `health.log`.

| Check | Source |
|---|---|
| Antivirus, firewall | `WscGetSecurityProviderHealth` (covers third-party products); Defender dates from `MSFT_MpComputerStatus` |
| Updates | Windows Update Agent search, drivers excluded |
| Startup programs | `Run` keys and Startup folders, with the on/off state Task Manager stores in `StartupApproved`. Store apps and scheduled tasks are not listed |
| Disk space | Fixed drives |
| Temporary files | Top-level folders of the user and Windows temp folders, plus the size of the Recycle Bin |

To add a check: a collector that returns data or raises, a rule that returns
`status` / `summary` / `why` / `advice` / `items`, and an entry in `CHECKS`
(`modules/health/__init__.py`). The UI follows from that entry. A collector that
raises is shown as "could not be checked", never as OK.

Keep messages factual: a measured value and its reason. No scores and no
inflated counts (Microsoft classifies tools that exaggerate PC problems as
unwanted software).

## Uninstaller

`uninstaller.scan()` reads the same registry list as Windows' "Installed apps",
without the Microsoft Store ones. To teach it about a program, add a row to a table
in `rules.py`: `KNOWN` (what it is and what happens without it), `SYSTEM` (others
need it, never recommended), `RETIRED` (with the maker's end of support) or `EXTRAS`.

Rules that keep it honest and safe:

- **A recommendation has a reason.** Size alone is not one. "Not opened" needs a
  date from Windows (`UserAssist`) or Steam; no date is shown as "not known".
- **The program's own uninstaller does the job**, with its window. EZLife adds no
  silent options. `status()` follows the processes it starts and whether the program
  is still in the Windows list, because many uninstallers exit and leave a copy working.
- **Leftovers** are folders and shortcuts with exactly the program's name
  (`names.py`), in fixed places, and not used by another installed program. Nothing
  is ticked beforehand and everything goes to the Recycle Bin. The registry is not cleaned.
- The administrator copy (`--recycle-leftovers`) looks for the leftovers again and
  ignores any other path it is given.

Everything is written to `uninstaller.log`.

## Drivers

`drivers.scan()` reads the installed drivers (`Win32_PnPSignedDriver`) and
`drivers.search_updates()` asks Windows Update for driver updates. Both only read.

- **Two sources only.** Updates come from Windows Update, which Microsoft checks
  for the exact device. For the rest (graphics above all) EZLife opens the maker's
  official page from `LINKS` in `rules.py`; pages are opened by id, never from
  text read on the PC. No third-party driver catalogue.
- **An old date is not a problem.** A driver is listed as updatable only when
  Windows Update offers one. EZLife cannot see the newest version on a maker's
  page and says so.
- **Windows Update does the installing.** The administrator copy
  (`--install-drivers`) searches again, takes only the ids that are still offered,
  and leaves what Windows Update reported for each one in
  `%ProgramData%\EZLifeTool\drivers-install.json`, with a one-time token so an old
  report is never read as the new one. Nothing is ticked beforehand.

To add a maker: a row in `LINKS` and its name in `_CHIP_MAKERS` (publishes its own
drivers) or `_PC_MAKERS` (PC and motherboard makers).

Everything is written to `drivers.log`.

## Boosters

**Game** (`boosters/game.py`). `scan()` only reads: the apps open now, with the
memory and processor each one uses. `close(ids)` closes what the user confirmed.

- **Never listed** (`rules.is_protected`): anything in the Windows folder, services
  and other users' programs, security products and driver software (by the company
  in the program's version data), and EZLife itself with what it started.
- **An app** is a program plus the processes it started from its own folder. A
  program it merely started (git from an editor) is listed apart, so closing one
  thing never ends another whose name was not shown. The exception is a game
  inside its launcher's folder, which is why launchers are "better left open".
- **Suggested** (`rules.KNOWN`, by exe name) are the only ones ticked beforehand.
  To teach it a program, add its exe name there with a reason. Unknown programs
  are listed unticked.
- **Closing** asks the windows to close like the X button does and waits. An app
  that still shows a window (it is asking whether to save) is left open and
  reported. One with no window left (it hid in the tray, or never had one) is
  ended. Ids are matched against a fresh listing.

**Streaming** (`boosters/streaming.py`). The set-up is a list of programs (.exe),
shortcuts (.lnk) and web addresses (http/https only), saved in `config.json`
under `boosters.streaming` on every change. `start()` opens what is switched on,
in order; a program already open is left alone. Programs start from their own
folder (OBS needs it). `KNOWN_APPS` is what gets suggested when found installed.

Everything is written to `boosters.log`.

## UI navigation

The top bar lists the sections (`SECCIONES` in `ui/web/index.html`); the left
column shows the sub-tabs of the active one. A section without `subtabs` is
drawn disabled, marked "Soon". To add one: give it `subtabs()`, draw its panel
in `renderizar()`, and show it from CSS with `body[data-section="<id>"]`.
`common.js` has what sections share: `el()`, `humanSize()` and `confirmBox()`.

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
    },
    "boosters": {
        "streaming": {"apps": [{"nombre": "OBS Studio", "ruta": "C:\\...\\obs64.exe", "args": "", "activo": true}]}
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
`browser.log`, `config.log`, `registry.log`, `health.log`, `uninstaller.log`, `drivers.log`, `boosters.log`).
