import os
import sys

import pytest

from core import file_assoc
from modules.categories import get_category


class FakeKey:
    def __init__(self, path):
        self.path = path

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeRegistry:
    """Just enough of `winreg` (HKCU only) to check what gets written and removed."""
    HKEY_CURRENT_USER = "HKCU"
    REG_SZ = 1
    KEY_READ = 1
    KEY_SET_VALUE = 2

    def __init__(self):
        self.keys = {}  # lowercased path -> {value name: data}

    def _norm(self, path):
        return path.lower()

    def CreateKey(self, root, path):
        parts = path.split("\\")
        for i in range(1, len(parts) + 1):
            self.keys.setdefault(self._norm("\\".join(parts[:i])), {})
        return FakeKey(self._norm(path))

    def OpenKey(self, root, path, reserved=0, access=1):
        if self._norm(path) not in self.keys:
            raise FileNotFoundError(path)
        return FakeKey(self._norm(path))

    def SetValueEx(self, key, name, reserved, kind, value):
        self.keys[key.path][name] = value

    def DeleteValue(self, key, name):
        if name not in self.keys[key.path]:
            raise FileNotFoundError(name)
        del self.keys[key.path][name]

    def EnumKey(self, key, index):
        prefix = key.path + "\\"
        children = sorted({k[len(prefix):].split("\\")[0] for k in self.keys if k.startswith(prefix)})
        if index >= len(children):
            raise OSError("no more")
        return children[index]

    def DeleteKey(self, root, path):
        path = self._norm(path)
        if any(k.startswith(path + "\\") for k in self.keys):
            raise PermissionError("has subkeys")
        del self.keys[path]

    def value(self, path, name=""):
        return self.keys[self._norm(path)][name]


COMMAND = r'"C:\EZLife\EZLife_Open.exe" "%1"'


def register(reg, cat_id):
    file_assoc.register_category(get_category(cat_id), reg=reg, command=COMMAND, icon=r"C:\EZLife\logo.ico")


def test_register_writes_everything_windows_needs():
    reg = FakeRegistry()
    register(reg, "video")

    assert reg.value(r"Software\Classes\EZLifeTool.video\shell\open\command") == COMMAND
    caps = r"Software\EZLifeTool\Capabilities\video"
    assert reg.value(caps, "ApplicationName") == "EZLife Video"
    assert reg.value(caps, "ApplicationDescription")  # required, or Windows hides the app
    assert reg.value(caps + r"\FileAssociations", ".mp4") == "EZLifeTool.video"
    assert reg.value(r"Software\RegisteredApplications", "EZLife Video") == caps
    assert "EZLifeTool.video" in reg.keys[r"software\classes\.mkv\openwithprogids"]


def test_register_never_touches_the_users_choice():
    """Windows protects UserChoice; EZLife must not even try to write it."""
    reg = FakeRegistry()
    for cat in file_assoc.file_categories():
        register(reg, cat["id"])
    assert not any("userchoice" in key for key in reg.keys)
    assert not any("explorer\\fileexts" in key for key in reg.keys)


def test_unregister_removes_only_what_ezlife_wrote():
    reg = FakeRegistry()
    # Things that belong to other programs:
    with reg.CreateKey("HKCU", r"Software\Classes\.mp4\OpenWithProgids") as key:
        reg.SetValueEx(key, "VLC.mp4", 0, 1, "")
    with reg.CreateKey("HKCU", r"Software\RegisteredApplications") as key:
        reg.SetValueEx(key, "Firefox", 0, 1, "x")
    with reg.CreateKey("HKCU", r"Software\Classes\VLC.mp4") as key:
        reg.SetValueEx(key, "", 0, 1, "VLC")
    before = {k: dict(v) for k, v in reg.keys.items()}

    for cat in file_assoc.file_categories():
        register(reg, cat["id"])
    file_assoc.unregister_all(reg=reg)

    after = {k: v for k, v in reg.keys.items() if v or k in before}
    assert {k: after.get(k) for k in before} == before
    assert not any("ezlife" in k for k in reg.keys)
    assert not any("ezlife" in name.lower() for values in reg.keys.values() for name in values)


def test_unregister_when_nothing_is_registered():
    file_assoc.unregister_all(reg=FakeRegistry())


def test_default_apps_uri_is_escaped():
    uri = file_assoc.default_apps_uri(get_category("editor"))
    assert uri == "ms-settings:defaultapps?registeredAppUser=EZLife%20Code%20Editors"


@pytest.mark.skipif(
    sys.platform != "win32" or not os.environ.get("CI"),
    reason="writes to the real registry: only on a throwaway Windows CI machine",
)
def test_real_registry_round_trip():
    import winreg

    cat = get_category("pdf")
    file_assoc.register_category(cat, command=COMMAND, icon=r"C:\EZLife\logo.ico")
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\EZLifeTool.pdf\shell\open\command") as key:
        assert winreg.QueryValueEx(key, "")[0] == COMMAND
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\RegisteredApplications") as key:
        assert winreg.QueryValueEx(key, "EZLife PDF")[0] == r"Software\EZLifeTool\Capabilities\pdf"

    file_assoc.unregister_all()
    for path in (r"Software\Classes\EZLifeTool.pdf", r"Software\EZLifeTool"):
        with pytest.raises(FileNotFoundError):
            winreg.OpenKey(winreg.HKEY_CURRENT_USER, path)
