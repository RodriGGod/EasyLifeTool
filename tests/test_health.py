import os
import sys
import time

import pytest

from modules import health
from modules.health import collectors, rules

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


def _program(name, enabled=True, missing=False, memory_mb=None):
    return {"name": name, "enabled": enabled, "missing": missing, "memory_mb": memory_mb}


def test_startup_counts_only_enabled_and_sorts_by_memory():
    result = rules.startup({"programs": [
        _program("off", enabled=False), _program("small", memory_mb=10), _program("big", memory_mb=300),
    ]})
    assert result["status"] == "ok"
    assert result["summary"] == "2 programs start with Windows"
    assert [i["label"] for i in result["items"]] == ["big", "small"]


def test_startup_tips():
    assert rules.startup({"programs": [_program(str(n)) for n in range(6)]})["status"] == "tip"
    broken = rules.startup({"programs": [_program("ok"), _program("gone", missing=True)]})
    assert broken["status"] == "tip"
    assert broken["items"][0] == {"label": "gone", "value": "file not found", "flag": True}


def test_disk():
    def status(free, total, system):
        return rules.disk({"drives": [{"name": "X:", "system": system, "free": free, "total": total}]})["status"]

    assert status(5 * GB, 500 * GB, True) == "warn"
    assert status(5 * GB, 500 * GB, False) == "tip"
    assert status(30 * GB, 500 * GB, True) == "tip"
    assert status(150 * GB, 2000 * GB, False) == "ok"    # 7%, but plenty


def test_temp():
    def run(*sizes):
        return rules.temp({"places": [{"name": "p", "size": s} for s in sizes]})

    assert run(100, None)["status"] == "ok"
    assert run(GB, GB)["status"] == "tip"
    assert run(None, None)["status"] == "unknown"


# --- Collectors that run on any OS ---

@pytest.mark.parametrize("command, exe", [
    (r'"C:\Program Files\App\app.exe" --min', r"C:\Program Files\App\app.exe"),
    (r"C:\Program Files\App\app.exe /background", r"C:\Program Files\App\app.exe"),
    (r"C:\App\APP.EXE", r"C:\App\APP.EXE"),
    ("something else", None),
])
def test_command_exe(command, exe):
    assert collectors.command_exe(command) == exe


def test_startup_approved_values():
    assert collectors.is_startup_enabled(None)
    assert collectors.is_startup_enabled(bytes([2] + [0] * 11))
    assert collectors.is_startup_enabled(bytes([6] + [0] * 11))
    assert not collectors.is_startup_enabled(bytes([3] + [0] * 11))
    assert not collectors.is_startup_enabled(bytes([7] + [0] * 11))


def test_old_files_size_skips_recent_files_and_links(tmp_path):
    temp = tmp_path / "temp"
    (temp / "sub").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    old = time.time() - 30 * 86400
    for path, size in ((temp / "a", 10), (temp / "sub" / "b", 5), (outside / "mine", 1000)):
        path.write_bytes(b"x" * size)
        os.utime(path, (old, old))
    (temp / "recent").write_bytes(b"x" * 100)
    try:
        (temp / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pass   # Windows without permission to create links

    assert collectors.old_files_size(str(temp)) == 15
    assert collectors.old_files_size(str(tmp_path / "missing")) is None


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
