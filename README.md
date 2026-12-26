# EZLife Tool

EZLife Tool is a context switching utility designed to make managing multiple browser instances and workflows easier. It allows you to define custom keyboard shortcuts to cycle through different browsers or browser profiles, helping you separate your work, personal life, and other contexts efficiently.

## Features

- **Context Switching**: Quickly toggle between different browsers (e.g., Brave, Opera GX, Chrome) with a global hotkey.
- **More than browsers**: The same switch for code editors, video players, image viewers, PDF readers and music players. Each category has its own list of apps and its own hotkey.
- **Custom Shortcuts**: Define your preferred key combination per category (default for browsers: `Alt Gr + B`).
- **PC health scan**: The HEALTH section checks antivirus, firewall, pending updates, startup programs, disk space and temporary files. It explains what it finds, and lets you turn startup programs off (or back on) and send old temporary files to the Recycle Bin, grouped by what they are and how safe they are to remove. Nothing changes unless you choose it.
- **Uninstaller**: The UNINSTALLER section lists what is installed, explains what each thing is and what happens without it, and suggests what to consider removing, always with the reason. It opens the program's own uninstaller after you confirm, and then shows the folders and shortcuts left behind so you can choose which go to the Recycle Bin.
- **Drivers**: The DRIVERS section lists the drivers of your PC, asks Windows Update which ones it can update and installs the ones you tick and confirm. For graphics and motherboard drivers it opens the official page of the maker, with your installed version and date to compare. Drivers come only from Windows Update or the maker.
- **Boosters**: The BOOSTERS section has two one-button helpers. *Game* shows the apps that are open and not needed to play, with the memory and processor each one uses, and closes the ones you tick and confirm; Windows, antivirus and drivers are never touched, and an app that asks whether to save stays open. *Streaming* remembers the programs and web pages you open to stream (OBS, your chat, your channel page) and opens them all together.
- **Tray Application**: Runs silently in the system tray (`controlador.exe`).
- **Configuration GUI**: Easy-to-use interface (`EZLife_Config.exe`) to manage your apps and settings.
- **Auto-Start**: Option to launch automatically with Windows.
- **Low Resource Usage**: Minimized footprint when running in the background.

### How switching works

Windows does not let a program change your default apps for you. EZLife works
around that the supported way: you make **EZLife** the default once, and EZLife
forwards every link or file to whichever app is currently selected.

1. Open **EZLife Tool**, go to DEFAULT APPS, pick a category on the left, tick the apps you want to rotate between and press **INITIALIZE CONFIG**.
2. Press **OPEN DEFAULT APPS**. Windows Settings opens on the EZLife entry for that category (e.g. *EZLife Video*). Set it as default for the file types you want. This is a one-time step per file type.
3. From then on, the category's hotkey rotates the app. A small tooltip shows which one is now active.

Limits to know about:

- Only classic desktop apps (`.exe`) can be targets. Microsoft Store apps such as Photos or the new Media Player cannot be selected yet.
- Files handled by EZLife show the EZLife icon in Explorer.
- The Settings deep link needs Windows 11 (23H2, or 21H2/22H2 with the April 2023 update). On older systems the general Default apps page opens instead.

## Installation

### For Users

1.  Download the latest installer (`EZLifeInstaller.exe`) from the [Releases](https://github.com/RodriGGod/EZ-life/releases) page.
2.  Run the installer and follow the on-screen instructions.
3.  Once installed, the EZLife Controller will start automatically. You can access the settings by opening "EZLife Tool".

> **⚠️ "Windows protected your PC" / SmartScreen warning**
>
> EZLife Tool is **not code-signed** (a code-signing certificate is a paid,
> company-only product for EV — overkill for a personal tool). The first time
> you run the installer, Windows SmartScreen may show a blue *"Windows
> protected your PC"* screen. This is expected for any unsigned app, **not** a
> sign of malware. To proceed:
>
> 1. Click **More info**.
> 2. Click **Run anyway**.
>
> This is a one-time prompt per machine.
>
> **Antivirus false positive?** Because the app registers a global hotkey and
> ships as a PyInstaller binary, some antivirus engines may flag it
> heuristically. The build is hardened against this (no UPX, embedded version
> info and icon, `onedir` instead of `onefile`). If Microsoft Defender still
> flags it, you can submit the binary for analysis at
> [microsoft.com/wdsi/filesubmission](https://www.microsoft.com/wdsi/filesubmission)
> and it will be whitelisted after review.

### For Developers

If you want to contribute to the project or build it from source:

1.  **Clone the repository**:
    ```bash
    git clone https://github.com/RodriGGod/EZ-life.git
    cd EZ-life
    ```

2.  **Create a virtual environment** (recommended):
    ```bash
    python -m venv .venv
    # On Windows:
    .\.venv\Scripts\activate
    # On macOS/Linux:
    source .venv/bin/activate
    ```

3.  **Install dependencies**:
    ```bash
    pip install -r requirements.txt
    ```

4.  **Set up configuration**:
    Duplicate the example configuration file to create your local config.
    ```bash
    copy config_example.json %APPDATA%\EZLifeTool\config.json
    ```
    Open it and update the paths to point to the executables on your machine (or just use the Configuration UI, which writes this file for you).

## Usage

### Running from Source

You can run the components individually:

- **Controller** (Background Listener):
    ```bash
    python src/controlador.py
    ```

- **Configuration UI**:
    ```bash
    python src/main.py
    ```

- **Tests**:
    ```bash
    pip install pytest
    python -m pytest tests
    ```

### Building the Executables

This project uses `PyInstaller` to build the executables and `Inno Setup` to create the installer.

1.  **Build Executables**:
    A single combined spec builds all four executables into one shared
    `onedir` folder (`src/dist/EZLife`). `onedir` is used on purpose: unlike
    `onefile`, it does not self-extract to `%TEMP%` on every launch — which is
    the main antivirus false-positive trigger for PyInstaller apps — and it
    starts faster.
    ```bash
    cd src
    pyinstaller --clean --noconfirm ezlife.spec
    ```

2.  **Build Installer**:
    You need [Inno Setup 6](https://jrsoftware.org/isdl.php) installed.
    Run the PowerShell build script:
    ```powershell
    .\build_installer.ps1
    ```

## Contributing

Contributions are welcome! If you'd like to help improve EZLife Tool, please follow these steps:

1.  **Fork the repository** on GitHub.
2.  Create a new branch for your feature or bug fix:
    ```bash
    git checkout -b feature/amazing-feature
    ```
3.  Make your changes and verify they work.
4.  **Update `.gitignore`**: Ensure no temporary or local configuration files are tracked. `config.json` is ignored by default.
5.  Commit your changes:
    ```bash
    git commit -m "Add some amazing feature"
    ```
6.  Push to your branch:
    ```bash
    git push origin feature/amazing-feature
    ```
7.  Open a **Pull Request** on the original repository.

## License

[MIT License](LICENSE)