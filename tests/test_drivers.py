import json
import sys

import pytest

from modules import drivers
from modules.drivers import collectors, installer as install, rules

ID_A = "11111111-2222-3333-4444-555555555555"
ID_B = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def _device(name="GeForce RTX 4070", **changes):
    return {
        "name": name, "device_class": "DISPLAY", "manufacturer": "NVIDIA", "provider": "NVIDIA",
        "version": "32.0.15.6094", "date": "2026-08-14", "hardware_id": r"PCI\VEN_10DE&DEV_2786", **changes,
    }


def _update(update_id=ID_A, **changes):
    return {
        "id": update_id, "title": "NVIDIA - Display - 32.0.15.7000", "model": "GeForce RTX 4070",
        "manufacturer": "NVIDIA", "provider": "NVIDIA", "device_class": "Display", "date": "2026-11-02",
        "hardware_id": r"pci\ven_10de&dev_2786", "size": 800_000_000.0, "optional": True, **changes,
    }


PC = {"manufacturer": "Micro-Star International Co., Ltd.", "model": "MS-7D75",
      "board_manufacturer": "Micro-Star International Co., Ltd.", "board_model": "MAG B650 TOMAHAWK"}


# --- Makers and groups ---

@pytest.mark.parametrize("maker, link", [
    ("NVIDIA", "nvidia"), ("Advanced Micro Devices, Inc.", "amd"), ("AMD", "amd"),
    ("Intel Corporation", "intel"), ("Intel(R) Corporation", "intel"),
    ("Realtek Semiconductor Corp.", None), ("Logitech", None), ("Damdam Inc", None),
])
def test_chip_maker_links(maker, link):
    device = rules.present_devices({"devices": [_device(manufacturer=maker, provider=maker, device_class="MONITOR")]})[0]
    assert device["link"] == link


@pytest.mark.parametrize("maker, link", [
    ("ASUSTeK COMPUTER INC.", "asus"), ("Micro-Star International Co., Ltd.", "msi"),
    ("Gigabyte Technology Co., Ltd.", "gigabyte"), ("Hewlett-Packard", "hp"), ("HP", "hp"),
    ("Dell Inc.", "dell"), ("LENOVO", "lenovo"), ("System manufacturer", None),
])
def test_pc_maker_links(maker, link):
    assert rules.pc_link({"manufacturer": maker}) == link


def test_board_maker_is_used_when_the_pc_has_no_brand():
    assert rules.pc_link({"manufacturer": "System manufacturer", "board_manufacturer": "ASRock"}) == "asrock"


def test_every_link_is_https():
    assert all(info["url"].startswith("https://") for info in rules.LINKS.values())


def test_board_parts_point_to_the_pc_maker_but_accessories_do_not():
    sound = _device("Realtek Audio", device_class="MEDIA", manufacturer="Realtek", provider="Realtek")
    mouse = _device("Logitech G502", device_class="HIDCLASS", manufacturer="Logitech", provider="Logitech")
    rows = {r["name"]: r for r in rules.present_devices({"devices": [sound, mouse], "pc": PC})}
    assert rows["Realtek Audio"]["link"] == "msi"
    assert rows["Logitech G502"]["link"] is None


def test_windows_own_drivers_are_apart_and_have_no_link():
    row = rules.present_devices({"devices": [_device("USB Root Hub", provider="Microsoft", device_class="USB")], "pc": PC})[0]
    assert row["builtin"] and row["link"] is None and row["group"] == "USB"


def test_same_driver_on_several_devices_counts_once():
    rows = rules.present_devices({"devices": [_device(), _device(), _device(version="1.0")]})
    assert sorted(r["count"] for r in rows) == [1, 2]


def test_devices_without_name_or_version_are_left_out():
    assert rules.present_devices({"devices": [_device(name=None), _device(version="")]}) == []


def test_unknown_class_goes_to_other_and_graphics_come_first():
    rows = rules.present_devices({"devices": [_device("Thing", device_class="WEIRD"), _device()]})
    assert [r["group"] for r in rows] == ["Graphics", "Other"]


# --- Updates ---

def test_update_is_shown_next_to_the_installed_driver():
    view = rules.present({"devices": [_device()], "pc": PC}, {"updates": [_update()]})
    update = view["updates"][0]
    assert update["device"] == "GeForce RTX 4070"
    assert update["installed_version"] == "32.0.15.6094" and update["installed_date"] == "2026-08-14"
    assert update["group"] == "Graphics" and update["size"] == 800_000_000 and update["optional"]
    assert view["pc"]["link"] == "msi" and view["links"]["msi"] == "MSI"


def test_update_matches_by_model_when_hardware_id_differs():
    update = rules.present_updates({"updates": [_update(hardware_id="other")]}, rules.present_devices({"devices": [_device()]}))[0]
    assert update["installed_version"]


def test_update_for_unknown_device_is_still_listed():
    update = rules.present_updates({"updates": [_update(hardware_id="x", model="Mystery")]}, [])[0]
    assert update["device"] == "Mystery" and update["installed_version"] == ""


def test_update_not_newer_by_date_says_so():
    devices = rules.present_devices({"devices": [_device()]})
    older = rules.present_updates({"updates": [_update(date="2026-01-01")]}, devices)[0]
    newer = rules.present_updates({"updates": [_update()]}, devices)[0]
    assert any("not newer" in note for note in older["notes"])
    assert not any("not newer" in note for note in newer["notes"])


def test_firmware_update_carries_its_warning():
    update = rules.present_updates({"updates": [_update(device_class="Firmware", hardware_id="x", model="")]}, [])[0]
    assert update["group"] == "Firmware" and any("firmware" in note for note in update["notes"])


def test_updates_are_unknown_until_windows_update_answers():
    assert rules.present({"devices": [_device()]}, None)["updates"] is None
    assert rules.present({"devices": [_device()]}, {"updates": []})["updates"] == []
    assert rules.present(None, None)["devices"] == []


# --- Installing ---

def test_only_real_update_ids_pass():
    assert install.valid_ids([ID_A, ID_A.upper(), "'; Remove-Item C:\\ -Recurse; '", "", ID_B, 7]) == [ID_A, ID_B]


def test_script_has_no_double_quotes_and_only_the_ids():
    script = install._script([ID_A, ID_B])
    assert '"' not in script
    assert f"@('{ID_A}', '{ID_B}')" in script


@pytest.fixture
def elevated(monkeypatch, tmp_path):
    """Stand-in for the administrator copy: runs install_machine() in this process."""
    monkeypatch.setenv("ProgramData", str(tmp_path))
    calls = {"args": [], "report": {"results": [], "reboot": False}}

    def run(args):
        calls["args"].append(args)
        assert args[0] == install.ELEVATED_ARG
        install.install_machine(args[1:])

    def powershell(script, timeout):
        if isinstance(calls["report"], Exception):
            raise calls["report"]
        return calls["report"]

    monkeypatch.setattr(install, "run_self_elevated", run)
    monkeypatch.setattr(install, "_powershell", powershell)
    return calls


def test_install_reports_each_update(elevated):
    elevated["report"] = {"results": [{"id": ID_A.upper(), "code": 2}, {"id": ID_B, "code": 4}], "reboot": True}
    result = install.install([{"id": ID_A, "title": "A"}, {"id": ID_B, "title": "B"}])
    assert result["installed"] == [ID_A] and result["reboot"]
    assert result["failed"] == [{"label": "B", "reason": "Windows Update could not install it"}]


def test_install_download_failure_and_update_no_longer_offered(elevated):
    elevated["report"] = {"results": [{"id": ID_A, "code": -1}], "reboot": False}
    result = install.install([{"id": ID_A, "title": "A"}, {"id": ID_B, "title": "B"}])
    assert result["installed"] == []
    assert [f["reason"] for f in result["failed"]] == ["Windows Update could not download it", "Windows Update no longer offers it"]


def test_install_error_fails_everything(elevated):
    elevated["report"] = RuntimeError("Access is denied")
    result = install.install([{"id": ID_A, "title": "A"}])
    assert result == {"installed": [], "failed": [{"label": "A", "reason": "Access is denied"}], "reboot": False}


def test_install_cancelled_at_the_windows_prompt(monkeypatch, tmp_path):
    monkeypatch.setenv("ProgramData", str(tmp_path))

    def cancelled(args):
        raise install.ElevationCancelled("Administrator permission was not given")

    monkeypatch.setattr(install, "run_self_elevated", cancelled)
    result = install.install([{"id": ID_A, "title": "A"}])
    assert result["failed"] == [{"label": "A", "reason": "Administrator permission was not given"}]


def test_an_old_report_is_not_taken_as_this_one(monkeypatch, tmp_path):
    monkeypatch.setenv("ProgramData", str(tmp_path))
    path = install.report_path()
    (tmp_path / "EZLifeTool").mkdir()
    with open(path, "w") as f:
        json.dump({"token": "0" * 32, "results": [{"id": ID_A, "code": 2}], "reboot": False, "error": ""}, f)
    monkeypatch.setattr(install, "run_self_elevated", lambda args: None)
    result = install.install([{"id": ID_A, "title": "A"}])
    assert result["installed"] == [] and result["failed"][0]["reason"] == "The installation did not report its result"


def test_elevated_copy_ignores_bad_arguments(elevated, tmp_path):
    install.install_machine(["not-a-token", ID_A])
    install.install_machine(["0" * 32, "not-an-id"])
    assert not (tmp_path / "EZLifeTool").exists()


def test_nothing_runs_without_valid_ids(elevated):
    assert install.install([{"id": "nope", "title": "x"}]) == {"installed": [], "failed": [], "reboot": False}
    assert elevated["args"] == []


# --- The section as a whole ---

def test_install_takes_only_what_the_last_search_offered(monkeypatch, elevated):
    monkeypatch.setattr(collectors, "installed", lambda: {"devices": [_device()], "pc": PC})
    monkeypatch.setattr(collectors, "pending", lambda: {"updates": [_update()]})
    assert drivers.scan()["updates"] is None
    assert len(drivers.search_updates()["updates"]) == 1

    elevated["report"] = {"results": [{"id": ID_A, "code": 2}], "reboot": False}
    answer = drivers.install([ID_A, ID_B])
    assert [args[2:] for args in elevated["args"]] == [[ID_A]]      # ID_B was never offered
    assert answer["installed"] == ["NVIDIA - Display - 32.0.15.7000"] and answer["failed"] == []
    assert answer["view"]["updates"] == []


def test_open_link_rejects_unknown_ids():
    with pytest.raises(KeyError):
        drivers.open_link("https://example.com")


# --- The real Windows ---

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="reads a real Windows")


@windows_only
def test_real_installed_drivers():
    data = collectors.installed()
    view = rules.present(data, None)
    print(json.dumps({"pc": view["pc"], "devices": view["devices"][:15]}, indent=1))
    assert view["devices"] and all(d["version"] for d in view["devices"])


@windows_only
def test_real_windows_update_search():
    try:
        pending = collectors.pending()
    except RuntimeError as e:
        # A build machine may have Windows Update turned off; a broken script must still fail
        print("Windows Update:", e)
        assert "0x" in str(e) or "within" in str(e), e
        return
    print(json.dumps(pending, indent=1))
    assert isinstance(rules.present_updates(pending, []), list)
