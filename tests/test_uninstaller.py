import codecs
import os
import struct
import subprocess
import sys
import time
import uuid

import pytest

from modules import uninstaller
from modules.uninstaller import leftovers, names, programs, rules, usage

DAY = rules.DAY
NOW = 1_800_000_000
WINDOWS_ENV = {
    "SystemDrive": "C:", "SystemRoot": r"C:\Windows", "ProgramFiles": r"C:\Program Files",
    "ProgramW6432": r"C:\Program Files", "ProgramFiles(x86)": r"C:\Program Files (x86)",
    "ProgramData": r"C:\ProgramData", "USERPROFILE": r"C:\Users\me",
    "LOCALAPPDATA": r"C:\Users\me\AppData\Local",
}


@pytest.fixture
def windows_env(monkeypatch):
    for name, value in WINDOWS_ENV.items():
        monkeypatch.setenv(name, value)


def _program(name="App", **changes):
    return {
        "id": "user|" + name, "name": name, "publisher": "", "version": "1.0", "installed": NOW - 400 * DAY,
        "folder": None, "folder_missing": False, "size": None, "command": (r"C:\x\unins.exe", ""),
        "uninstaller_missing": False, "steam_id": None, "own": False, "last_used": None, "running": False, **changes,
    }


# --- Names ---

@pytest.mark.parametrize("name, expected", [
    ("7-Zip 24.08 (x64)", "7zip"), ("Python 3.12.1 (64-bit)", "python"), ("Hades II", "hadesii"),
    ("Civilization 6", "civilization6"), ("Mozilla Firefox (x64 es-ES)", "mozillafirefox"), ("", ""),
])
def test_normalize(name, expected):
    assert names.normalize(name) == expected


def test_aliases():
    anywhere, inside = names.aliases("Google Chrome", "Google LLC")
    assert anywhere == {"googlechrome"}
    assert inside == {"googlechrome", "chrome"}
    assert names.aliases("Games", "Someone") == (set(), set())          # generic
    assert names.aliases("NVIDIA", "NVIDIA Corporation") == (set(), set())
    assert names.company("Riot Games, Inc") == "Riot Games"


# --- Reading the registry data ---

@pytest.mark.parametrize("changes, listed", [
    ({}, True), ({"SystemComponent": 1}, False), ({"ParentKeyName": "Office"}, False), ({"DisplayName": ""}, False),
    ({"ReleaseType": "Security Update"}, False), ({"UninstallString": ""}, False),
    ({"UninstallString": "", "WindowsInstaller": 1}, True),
])
def test_is_listed(changes, listed):
    assert programs.is_listed({"DisplayName": "App", "UninstallString": "x.exe", **changes}) is listed


MSI = "{12345678-1234-1234-1234-123456789ABC}"


@pytest.mark.parametrize("key, values, command", [
    ("App", {"UninstallString": r'"C:\Program Files\App\unins000.exe" /LOG'}, (r"C:\Program Files\App\unins000.exe", "/LOG")),
    ("App", {"UninstallString": r"C:\Program Files\App\uninstall.exe"}, (r"C:\Program Files\App\uninstall.exe", "")),
    ("App", {"UninstallString": r"rundll32.exe dfshim.dll,ShArpMaintain a"}, ("rundll32.exe", "dfshim.dll,ShArpMaintain a")),
    ("App", {"UninstallString": r"RunDll32 C:\a.dll,Setup"}, ("RunDll32", r"C:\a.dll,Setup")),
    (MSI, {"UninstallString": "MsiExec.exe /I" + MSI}, ("msiexec.exe", "/X" + MSI)),
    (MSI, {"WindowsInstaller": 1}, ("msiexec.exe", "/X" + MSI)),
    ("App", {}, None),
])
def test_uninstall_command(key, values, command):
    assert programs.uninstall_command(key, values) == command


@pytest.mark.parametrize("folder, own", [
    (r"C:\Program Files\App", True), (r"D:\Games\Hades", True), (r"C:\Users\me\AppData\Local\Programs\App", True),
    ("C:\\", False), (r"D:\\", False), (r"C:\Program Files", False), (r"C:\Users", False), (r"C:\Users\me", False),
    (r"C:\Windows\System32", False), (r"C:\ProgramData\Package Cache\{1}", False), (r"C:\Users\me\Documents", False),
    ("relative", False), (r"C:\Program Files\App\..", False),
])
def test_is_own_folder(windows_env, folder, own):
    assert programs.is_own_folder(folder) is own


def test_program_folder_falls_back_to_icon(windows_env):
    assert programs.program_folder({"InstallLocation": r"C:\Program Files", "DisplayIcon": r"D:\App\app.exe,0"}, None) == r"D:\App"
    assert programs.program_folder({}, ("msiexec.exe", "/X")) is None


def test_folder_size_skips_inner_programs(tmp_path):
    (tmp_path / "game").mkdir()
    (tmp_path / "game" / "big").write_bytes(b"x" * 100)
    (tmp_path / "own").write_bytes(b"x" * 10)
    assert programs.folder_size(str(tmp_path)) == 110
    assert programs.folder_size(str(tmp_path), [str(tmp_path / "game")]) == 10


# --- Last use ---

def _assist(target, unix):
    filetime = int((unix + 11644473600) * 10_000_000) if unix else 0
    return codecs.encode(target, "rot13"), bytes(60) + struct.pack("<Q", filetime) + bytes(4)


def test_parse_user_assist(windows_env):
    name, data = _assist(r"{6D809377-6AF0-444B-8957-A3773F02200E}\App\app.exe", NOW)
    assert usage.parse_user_assist(name, data) == (r"C:\Program Files\App\app.exe", NOW)
    assert usage.parse_user_assist(*_assist("x", 0)) is None
    assert usage.parse_user_assist("x", b"short") is None


def test_last_opened():
    chrome = _program("Google Chrome", folder=r"C:\Program Files\Google\Chrome\Application")
    exe = (r"C:\Program Files\Google\Chrome\Application\chrome.exe", 100)
    assert usage.last_opened(chrome, [exe]) == 100
    assert usage.last_opened(chrome, [exe, ("Chrome", 900)]) == 900         # an app id makes it more recent
    assert usage.last_opened(chrome, [("Chrome", 100)]) is None             # but is not enough alone
    assert usage.last_opened(chrome, [(r"{X}\Google Chrome.lnk", 50)]) == 50
    assert usage.last_opened(_program("App", folder=r"C:\App"), [(r"C:\App2\app2.exe", 100)]) is None


def test_steam_game(tmp_path):
    game = tmp_path / "steamapps" / "common" / "Hades"
    game.mkdir(parents=True)
    (tmp_path / "steamapps" / "appmanifest_1.acf").write_text('"AppState"\n{\n"LastPlayed"\t\t"123"\n"SizeOnDisk"\t"456"\n}')
    assert usage.steam_game(str(game), "1") == {"last_used": 123, "size": 456}
    assert usage.steam_game(str(game), "2") == {"last_used": None, "size": None}


# --- Rules ---

def _advice(name="App", **changes):
    program = _program(name, **changes)
    return rules.recommend(program, rules.describe(program)["kind"], NOW)["advice"]


@pytest.mark.parametrize("name, advice", [
    ("Adobe Flash Player 32 NPAPI", "retired"), ("Java 7 Update 80", "retired"), ("Java 8 Update 401", None),
    ("Python 2.7.18", "retired"), ("Python 3.12.1", None), ("McAfee Security Scan Plus", "extra"),
    ("Skype for Business", None), ("Skype version 8.1", "retired"),
    ("Microsoft Visual C++ 2015-2022 Redistributable (x64)", "keep"), ("NVIDIA Controlador de gráficos 560.1", "keep"),
    ("Driver Booster 12", None), ("Epic Games Launcher", None),
])
def test_advice_by_name(name, advice):
    assert _advice(name) == advice


def test_unused_needs_a_date_and_an_old_installation():
    old = NOW - 200 * DAY
    assert _advice(last_used=old) == "unused"
    assert _advice(last_used=None) is None
    assert _advice(last_used=NOW - 10 * DAY) is None
    assert _advice(last_used=old, installed=NOW - 5 * DAY) is None
    assert _advice("Microsoft .NET Runtime - 8.0.1 (x64)", last_used=old) == "keep"


def test_broken_and_own():
    assert _advice(folder="C:\\App", folder_missing=True, uninstaller_missing=True) == "broken"
    assert _advice(folder="C:\\App", folder_missing=True) is None
    own = rules.present(_program("EZLife Tool", own=True, last_used=NOW - 900 * DAY), NOW)
    assert not own["removable"] and own["advice"] is None


@pytest.mark.parametrize("changes, kind", [
    ({"name": "Driver San Francisco", "steam_id": "1"}, "game"),
    ({"name": "VALORANT", "command": (r"C:\Riot Games\Riot Client\RiotClientServices.exe", "--uninstall")}, "game"),
    ({"name": "Riot Client", "command": (r"C:\Riot Games\Riot Client\RiotClientServices.exe", "")}, "app"),
    ({"name": "Steam"}, "app"), ({"name": "Realtek Audio Driver"}, "system"),
])
def test_kind(changes, kind):
    assert rules.describe(_program(**changes))["kind"] == kind


# --- Leftovers ---

@pytest.fixture
def pc(tmp_path, monkeypatch):
    """Fake user and machine folders, and a stand-in for the Recycle Bin."""
    for variable, folder in (("APPDATA", "Roaming"), ("LOCALAPPDATA", "Local"), ("ProgramData", "ProgramData"),
                             ("ProgramFiles", "PF"), ("ProgramFiles(x86)", "PF86"), ("USERPROFILE", "me"),
                             ("PUBLIC", "Public")):
        (tmp_path / folder).mkdir()
        monkeypatch.setenv(variable, str(tmp_path / folder))
    for folder in ("Roaming/Hades", "Roaming/Hades II", "Local/Supergiant Games/Hades", "Local/Supergiant Games/Other",
                   "ProgramData/Hades", "me/Desktop"):
        (tmp_path / folder).mkdir(parents=True)
    for shortcut in ("Hades.lnk", "Hades II.lnk", "Hades.txt"):
        (tmp_path / "me" / "Desktop" / shortcut).write_bytes(b"x")
    monkeypatch.setattr(programs, "list_programs", lambda: [])

    def recycle(paths):
        for path in paths:
            os.rmdir(path) if os.path.isdir(path) else os.remove(path)
        return 0
    monkeypatch.setattr(leftovers, "recycle", recycle)
    monkeypatch.setattr(leftovers, "run_self_elevated", lambda args: leftovers.recycle_machine(args[1:]))
    return tmp_path


HADES = _program("Hades", publisher="Supergiant Games, LLC")


def _found(pc, program=HADES):
    return {os.path.relpath(f["path"], pc).replace("\\", "/") for f in leftovers.collect(program)}


def test_leftovers_only_exact_names(pc):
    assert _found(pc) == {"Roaming/Hades", "Local/Supergiant Games/Hades", "ProgramData/Hades", "me/Desktop/Hades.lnk"}


def test_leftovers_in_use_by_another_program(pc, monkeypatch):
    other = _program("Mods", id="user|mods", folder=str(pc / "Roaming" / "Hades" / "Mods"))
    monkeypatch.setattr(programs, "list_programs", lambda: [other])
    assert "Roaming/Hades" not in _found(pc)
    monkeypatch.setattr(programs, "list_programs", lambda: [_program("Hades 1.2", id="user|h2")])
    assert _found(pc) == set()


def test_install_folder_with_another_name_is_shown_not_offered(pc):
    shared = pc / "D" / "Stuff"
    shared.mkdir(parents=True)
    (shared / "file").write_bytes(b"x")
    program = {**HADES, "folder": str(shared)}
    item = next(f for f in leftovers.collect(program) if f["path"] == str(shared))
    assert not item["removable"]
    assert leftovers.remove(program, [str(shared)]) == []
    assert (shared / "file").exists()


def test_remove_only_chosen_and_known(pc):
    assert leftovers.remove(HADES, [str(pc / "Roaming" / "Hades"), str(pc / "ProgramData" / "Hades"),
                                    str(pc / "Roaming" / "Hades II")]) == []
    assert _found(pc) == {"Local/Supergiant Games/Hades", "me/Desktop/Hades.lnk"}
    assert (pc / "Roaming" / "Hades II").exists()


def test_elevated_copy_rejects_other_paths(pc):
    leftovers.recycle_machine(["Hades", "", str(pc / "Roaming" / "Hades II"), str(pc / "Roaming" / "Hades"), str(pc)])
    assert (pc / "Roaming" / "Hades II").exists()
    assert (pc / "Roaming" / "Hades").exists()      # not machine-wide: not its job


# --- Flow ---

def test_start_rejects_unknown_ids(monkeypatch):
    monkeypatch.setattr(programs, "list_programs", lambda: [_program("App", command=None)])
    monkeypatch.setattr(uninstaller, "launch", lambda *a: pytest.fail("must not start anything"))
    assert not uninstaller.start("user|Other")["ok"]
    assert not uninstaller.start("user|App")["ok"]


# --- The real thing ---

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="uses the real Windows")


@windows_only
def test_real_scan():
    found = uninstaller.scan()
    for p in found:
        print(p["kind"], p["advice"], p["size"], p["last_used_days"], p["name"], "|", p["folder"])
    assert len(found) > 5
    assert any(p["kind"] == "system" for p in found)
    assert any(p["size"] for p in found)


@windows_only
def test_real_uninstall_and_leftovers():
    """A throwaway entry whose uninstaller deletes the entry through a child process."""
    import winreg
    if not os.environ.get("CI"):
        pytest.skip("would leave test files in your Recycle Bin and ask for administrator")
    name = "EZLife Test " + uuid.uuid4().hex[:8]
    path = programs._UNINSTALL + "\\" + name
    system32 = os.path.join(os.environ["SystemRoot"], "System32")
    folders = [os.path.join(os.environ[v], name) for v in ("LOCALAPPDATA", "ProgramData")]
    for folder in folders:
        os.mkdir(folder)
        with open(os.path.join(folder, "data"), "wb") as f:
            f.write(b"x" * 10)
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, name)
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ,
                          f'"{system32}\\cmd.exe" /c start "" /b "{system32}\\reg.exe" delete "HKCU\\{path}" /f')
    try:
        assert uninstaller.start("user|" + name) == {"ok": True, "error": ""}
        deadline = time.time() + 30
        while uninstaller.status() != {"running": False, "installed": False}:
            assert time.time() < deadline, uninstaller.status()
            time.sleep(0.2)
        assert {f["path"] for f in uninstaller.list_leftovers()} == set(folders)
        assert uninstaller.remove_leftovers(folders) == {"failed": [], "items": []}
        assert not any(os.path.exists(f) for f in folders)
    finally:
        subprocess.run([f"{system32}\\reg.exe", "delete", f"HKCU\\{path}", "/f"], capture_output=True)


@windows_only
def test_real_uninstaller_process_tree():
    """The copy that an uninstaller leaves running still counts."""
    from utils.elevation import launch
    child = "import time; time.sleep(4)"
    parent = f"import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', '{child}']); time.sleep(1)"
    pid = launch(sys.executable, subprocess.list2cmdline(["-c", parent]))
    current = {"pids": {pid}, "started": time.time()}
    states = []
    for _ in range(16):
        states.append(uninstaller._is_running(current))
        time.sleep(0.5)
    assert all(states[:6]) and not states[-1], states
