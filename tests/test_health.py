import os
import shutil
import sys
import time

import pytest

from modules import health
from modules.health import collectors, rules, startup, temp_files, temp_identify

GB = rules.GB
VALID_STATUS = {"ok", "tip", "warn", "unknown"}


# --- Runner ---

def test_failed_check_is_unknown_never_ok(monkeypatch):
    def broken():
        raise RuntimeError("no access")
    monkeypatch.setitem(health.CHECKS[0], "collect", broken)

    result = health.run_check(health.CHECKS[0]["id"])
    assert result["status"] == "unknown"
    assert result["why"] == "no access"


def test_unknown_check_id_is_rejected():
    with pytest.raises(ValueError):
        health.settings_uri("calc.exe")


# --- Rules ---

@pytest.mark.parametrize("health_value, status", [
    ("good", "ok"), ("poor", "warn"), ("snooze", "warn"), ("not_monitored", "unknown"), ("unknown", "unknown"),
])
def test_protection_status(health_value, status):
    assert rules.firewall({"health": health_value})["status"] == status
    assert rules.antivirus({"health": health_value, "products": ["X"], "defender": None})["status"] == status


def _defender(**changes):
    defender = {"realtime": True, "signature_age": 0, "quick_scan_age": 2, "full_scan_age": 0xFFFFFFFF}
    return {"health": "good", "products": ["Defender"], "defender": {**defender, **changes}}


def test_defender_dates():
    assert rules.antivirus(_defender())["status"] == "ok"
    assert rules.antivirus(_defender(signature_age=8))["status"] == "tip"
    never = rules.antivirus(_defender(quick_scan_age=0xFFFFFFFF))
    assert never["status"] == "tip"
    assert never["items"][-1]["value"] == "never"


def test_defender_dates_ignored_when_another_antivirus_protects():
    assert rules.antivirus(_defender(realtime=False, signature_age=400))["status"] == "ok"


def _update(title="KB1", optional=False, definitions=False):
    return {"title": title, "optional": optional, "definitions": definitions}


def test_updates():
    def status(updates, reboot=False):
        return rules.updates({"updates": updates, "reboot": reboot})["status"]

    assert status([]) == "ok"
    assert status([_update()]) == "warn"
    assert status([], reboot=True) == "warn"
    # Neither of these is something the user has to act on
    assert status([_update(optional=True), _update(definitions=True)]) == "ok"


def _program(name, enabled=True, missing=False, memory_mb=None, own=False):
    return {"id": "user|Run|" + name, "name": name, "enabled": enabled, "missing": missing,
            "memory_mb": memory_mb, "own": own}


def test_startup_counts_only_enabled_and_offers_the_right_action():
    result = rules.startup([_program("off", enabled=False), _program("small", memory_mb=10), _program("big", memory_mb=300)])
    assert result["status"] == "ok"
    assert result["summary"] == "2 programs start with Windows"
    assert [(i["label"], i["action"]) for i in result["items"]] == [("big", "off"), ("small", "off"), ("off", "on")]


def test_startup_tips():
    assert rules.startup([_program(str(n)) for n in range(6)])["status"] == "tip"
    broken = rules.startup([_program("ok"), _program("gone", missing=True)])
    assert broken["status"] == "tip"
    assert broken["items"][0]["label"] == "gone"
    assert broken["items"][0]["flag"]


def test_startup_hints_and_ezlife_itself_is_not_selectable():
    items = rules.startup([_program("SecurityHealth"), _program("Steam"), _program("EZ", own=True)])["items"]
    hints = {i["label"]: i for i in items}
    assert hints["SecurityHealth"]["hint"].startswith("Keep")
    assert hints["Steam"]["hint"].startswith("Not needed")
    assert "id" not in hints["EZ"]


def test_disk():
    def status(free, total, system):
        return rules.disk({"drives": [{"name": "X:", "system": system, "free": free, "total": total}]})["status"]

    assert status(5 * GB, 500 * GB, True) == "warn"
    assert status(5 * GB, 500 * GB, False) == "tip"
    assert status(30 * GB, 500 * GB, True) == "tip"
    assert status(150 * GB, 2000 * GB, False) == "ok"    # 7%, but plenty


def _group(label, size, level="safe"):
    return {"id": f"user|{level}|{label}", "level": level, "label": label, "effect": "e.", "size": size,
            "days": 9, "count": 3, "entries": [{"name": "x", "size": size}]}


def test_temp():
    def run(groups, recent=0, trash=0):
        return rules.temp({"places": [{"name": "p", "groups": groups, "recent_size": recent}], "recycle_bin": trash})

    assert run([_group("a", 100)])["status"] == "ok"
    assert run(None)["status"] == "unknown"
    assert run([_group("a", 9 * GB, "unknown"), _group("b", 9 * GB, "review")])["status"] == "ok"  # never pushed
    result = run([_group("a", GB // 2), _group("b", GB), _group("c", GB, "unknown")], recent=5 * GB, trash=9 * GB)
    assert result["status"] == "tip"
    assert result["summary"].startswith("1.5 GB")
    assert [i.get("action") for i in result["items"]] == ["safe", "unknown", "safe", None, None]
    assert result["items"][0]["details"][-1] == "...and 2 more"


def _identify(name, extensions=(".dat",), is_dir=True, files=1, companies=()):
    entry = {"name": name, "is_dir": is_dir, "files": files, "size": 1, "extensions": set(extensions),
             "programs": list(companies)}
    return temp_identify.identify(entry, company_of=lambda path: path)


@pytest.mark.parametrize("args, level", [
    (dict(name="_MEI161082"), "safe"),
    (dict(name="nsk4F2A.tmp"), "safe"),
    (dict(name="is-A1B2C.tmp"), "safe"),
    (dict(name="{00217BE3-0CD2-4325-8BA1-6CBC0F50388A}", files=0, extensions=()), "safe"),
    (dict(name="x.log", is_dir=False, extensions=(".log",)), "safe"),
    (dict(name="7zO4A1B"), "review"),
    (dict(name="_MEI161082", extensions=(".docx", ".dll")), "review"),    # personal files win over the name
    (dict(name="setup.exe", is_dir=False, extensions=(".exe",)), "review"),
    (dict(name="{00217BE3-0CD2-4325-8BA1-6CBC0F50388A}"), "unknown"),
    (dict(name="MyThing"), "unknown"),
    (dict(name="data", is_dir=False, extensions=("",)), "unknown"),
])
def test_identify_level(args, level):
    assert _identify(**args)["level"] == level


def test_identify_by_company():
    found = _identify("{00217BE3-0CD2-4325-8BA1-6CBC0F50388A}", (".exe", ".dll"),
                      companies=["Microsoft Corporation", "NVIDIA Corporation"])
    assert found["level"] == "review"
    assert "NVIDIA" in found["label"]


# --- Collectors that run on any OS ---

@pytest.mark.parametrize("command, exe", [
    (r'"C:\Program Files\App\app.exe" --min', r"C:\Program Files\App\app.exe"),
    (r"C:\Program Files\App\app.exe /background", r"C:\Program Files\App\app.exe"),
    (r"C:\App\APP.EXE", r"C:\App\APP.EXE"),
    ("something else", None),
])
def test_command_exe(command, exe):
    assert startup.command_exe(command) == exe


def test_startup_approved_values():
    assert startup.is_enabled(None)
    assert startup.is_enabled(bytes([2] + [0] * 11))
    assert startup.is_enabled(bytes([6] + [0] * 11))
    assert not startup.is_enabled(bytes([3] + [0] * 11))
    assert not startup.is_enabled(bytes([7] + [0] * 11))


def test_approved_value_round_trip():
    assert startup.is_enabled(startup.approved_value(True))
    off = startup.approved_value(False, now=0)
    assert not startup.is_enabled(off)
    assert len(off) == 12
    assert int.from_bytes(off[4:], "little") == 116444736000000000   # 1970 as FILETIME


@pytest.fixture
def temp_root(tmp_path, monkeypatch):
    """A fake TEMP with old and recent things, seen from a month in the future."""
    root = tmp_path / "Temp"
    outside = tmp_path / "outside"
    for folder in (root / "old" / "sub", root / "mixed", root / "tiny", outside):
        folder.mkdir(parents=True)
    (root / "old" / "sub" / "big").write_bytes(b"x" * 2 * 1024 ** 2)
    (root / "mixed" / "a").write_bytes(b"x" * 2 * 1024 ** 2)
    (root / "mixed" / "new").write_bytes(b"x")
    (root / "tiny" / "t").write_bytes(b"x")
    (root / "loose.tmp").write_bytes(b"x")
    (root / "new.tmp").write_bytes(b"x")
    (outside / "mine").write_bytes(b"x")
    try:
        (root / "old" / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pass   # Windows without permission to create links

    future = time.time() + 30 * 86400
    for path in (root / "mixed" / "new", root / "new.tmp"):
        os.utime(path, (future, future))
    monkeypatch.setattr(temp_files.time, "time", lambda: future)
    monkeypatch.setattr(temp_files, "_places", lambda: [("user", "Temp", str(root))])
    return root


def _ids(temp_root):
    groups = temp_files.group_entries("user", temp_files.list_entries(str(temp_root)))
    return {g["id"]: sorted(e["name"] for e in g["entries"]) for g in groups}


def test_temp_groups_offer_only_what_is_old(temp_root):
    assert _ids(temp_root) == {
        "user|unknown|old": ["old"], "user|unknown|tiny": ["tiny"],
        "user|safe|Loose logs and .tmp files": ["loose.tmp"],
    }
    assert temp_files.list_entries(str(temp_root / "missing")) is None


@pytest.fixture
def recycled(monkeypatch):
    """Stand-in for the Recycle Bin: remember the paths, remove them from disk."""
    paths = []

    def recycle(chosen):
        for path in chosen:
            paths.append(os.path.basename(path))
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
        return 0
    monkeypatch.setattr(temp_files, "_recycle", recycle)
    return paths


def test_remove_only_what_was_chosen(temp_root, recycled):
    assert temp_files.remove(["user|unknown|old", "user|safe|Loose logs and .tmp files"]) == []
    assert sorted(recycled) == ["loose.tmp", "old"]
    assert sorted(p.name for p in temp_root.iterdir()) == ["mixed", "new.tmp", "tiny"]
    assert (temp_root.parent / "outside" / "mine").exists()    # links are not followed


def test_remove_ignores_recent_and_foreign_ids(temp_root, recycled):
    temp_files.remove(["user|unknown|mixed", "user|safe|old", "user|unknown|../outside", "windows|unknown|old",
                       str(temp_root)])
    assert recycled == []


def test_only_real_temp_folders_are_used(monkeypatch):
    monkeypatch.setenv("SystemRoot", "/win")
    monkeypatch.setenv("TEMP", "/home/me/Documents")
    assert [p[0] for p in temp_files._places()] == ["windows"]


def test_run_action_reports_and_rescans(monkeypatch):
    check = next(c for c in health.CHECKS if c["id"] == "startup")
    monkeypatch.setitem(check, "collect", lambda: [])
    monkeypatch.setitem(check["actions"][0], "run", lambda ids: [{"label": i, "reason": "no"} for i in ids])
    answer = health.run_action("startup", "off", ["x"])
    assert answer["failed"] == [{"label": "x", "reason": "no"}]
    assert answer["result"]["status"] == "ok"
    with pytest.raises(ValueError):
        health.run_action("disk", "delete", [])


# --- The real thing ---

@pytest.mark.skipif(sys.platform != "win32", reason="reads a real Windows")
@pytest.mark.parametrize("check_id", [c["id"] for c in health.CHECKS])
def test_real_scan(check_id):
    result = health.run_check(check_id)
    print(result)
    assert result["status"] in VALID_STATUS
    # Always readable, also on the Windows Server used by CI (which has no
    # Security Center, and whose Windows Update may be disabled)
    if check_id in ("startup", "disk", "temp"):
        assert result["status"] != "unknown", result["why"]


@pytest.mark.skipif(sys.platform != "win32", reason="reads a real Windows")
def test_real_antivirus_details():
    """Windows Server has no Security Center, but it does have Defender."""
    details = collectors.antivirus_details()
    print(details)
    assert isinstance(details["products"], list)
    assert rules.antivirus({"health": "good", **details})["status"] in ("ok", "tip")


@pytest.mark.skipif(sys.platform != "win32", reason="uses the real Windows registry")
@pytest.mark.parametrize("scope", ["user", "machine"])
def test_real_startup_off_and_on(scope):
    """Turns a throwaway entry off and on. The machine one goes through elevation."""
    import winreg
    if scope == "machine" and not os.environ.get("CI"):
        pytest.skip("would show an administrator prompt")
    root, name = startup._root(scope), 'EZLife test "entry" & 100%'
    program_id = f"{scope}|Run|{name}"

    def enabled():
        return {p["id"]: p["enabled"] for p in startup.list_programs()}[program_id]

    with winreg.CreateKeyEx(root, startup._RUN, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, "cmd.exe /c exit")
    try:
        assert enabled()
        assert startup.set_enabled([program_id], False) == []
        assert not enabled()
        assert startup.set_enabled([program_id], True) == []
        assert enabled()
    finally:
        for path in (startup._RUN, startup._APPROVED + "\\Run"):
            try:
                with winreg.OpenKey(root, path, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass


@pytest.mark.skipif(sys.platform != "win32", reason="Windows file locking")
def test_real_folder_in_use_is_left_whole(temp_root):
    with open(temp_root / "old" / "sub" / "big", "rb"):
        failed = temp_files.remove(["user|unknown|old"])
    assert [f["label"] for f in failed] == ["old"]
    assert (temp_root / "old" / "sub" / "big").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="uses the real Recycle Bin")
def test_real_recycle_bin(temp_root):
    if not os.environ.get("CI"):
        pytest.skip("would leave test files in your Recycle Bin")
    before = temp_files._recycle_bin_size() or 0
    assert temp_files.remove(["user|unknown|old", "user|unknown|tiny"]) == []
    assert not (temp_root / "old").exists() and not (temp_root / "tiny").exists()
    assert temp_files._recycle_bin_size() - before >= 2 * 1024 ** 2    # recycled, not destroyed


@pytest.mark.skipif(sys.platform != "win32", reason="reads version data of a real program")
def test_real_file_company():
    assert "Microsoft" in temp_identify.file_company(os.path.join(os.environ["SystemRoot"], "explorer.exe"))
    assert temp_identify.file_company(__file__) is None
