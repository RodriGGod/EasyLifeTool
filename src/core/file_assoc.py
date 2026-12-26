"""
Windows file-type registration for EZLife Tool.

Makes each file category show up in Windows "Default apps" as its own app
("EZLife Video", "EZLife PDF"...), all pointing to EZLife_Open.exe.

Windows does not let a program make itself the default: the user picks EZLife
once per file type in Settings. This module only makes EZLife *available* to be
picked, and opens the right Settings page.

Everything is written under HKEY_CURRENT_USER, so no administrator rights are
needed, and `unregister_all` removes all of it.
"""
import os
import sys
from urllib.parse import quote

from core.logger import get_logger
from core.paths import get_base_dir, get_executable_path, get_install_dir
from modules.categories import CATEGORIES

_log = get_logger('registry')

_CLASSES = r"Software\Classes"
_APP_ROOT = r"Software\EZLifeTool"
_CAPABILITIES = _APP_ROOT + r"\Capabilities"
_REGISTERED_APPS = r"Software\RegisteredApplications"


def _winreg():
    import winreg
    return winreg


def file_categories():
    return [c for c in CATEGORIES if c["kind"] == "file"]


def prog_id(cat):
    return f"EZLifeTool.{cat['id']}"


def registered_name(cat):
    """Name shown in Windows "Default apps"."""
    return f"EZLife {cat['nombre']}"


def opener_command():
    """Command line Windows runs to open a file through EZLife."""
    opener = get_executable_path('open_file')
    if opener.endswith('.py'):
        return f'"{sys.executable}" "{opener}" "%1"'
    return f'"{opener}" "%1"'


def icon_path():
    if getattr(sys, 'frozen', False):
        return os.path.join(get_install_dir(), 'EZlifeLogo.ico')
    return os.path.join(get_base_dir(), 'resources', 'EZlifeLogo.ico')


def default_apps_uri(cat):
    """Settings deep link to this category's page in "Default apps" (Windows 11)."""
    return "ms-settings:defaultapps?registeredAppUser=" + quote(registered_name(cat), safe="")


def _set(reg, subkey, name, value):
    with reg.CreateKey(reg.HKEY_CURRENT_USER, subkey) as key:
        reg.SetValueEx(key, name, 0, reg.REG_SZ, value)


def _delete_value(reg, subkey, name):
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, subkey, 0, reg.KEY_SET_VALUE) as key:
            reg.DeleteValue(key, name)
    except OSError:
        pass


def _delete_tree(reg, subkey):
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, subkey, 0, reg.KEY_READ) as key:
            children = []
            while True:
                try:
                    children.append(reg.EnumKey(key, len(children)))
                except OSError:
                    break
        for child in children:
            _delete_tree(reg, subkey + "\\" + child)
        reg.DeleteKey(reg.HKEY_CURRENT_USER, subkey)
    except OSError:
        pass


def _notify_shell():
    """Tell Explorer that file associations changed."""
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # SHCNE_ASSOCCHANGED
    except Exception:
        pass


def register_category(cat, reg=None, command=None, icon=None):
    """Register one file category as an app Windows can choose as default."""
    reg = reg or _winreg()
    command = command or opener_command()
    icon = icon or icon_path()
    pid = prog_id(cat)
    name = registered_name(cat)

    # 1. The ProgID: how to open a file of this category.
    _set(reg, f"{_CLASSES}\\{pid}", "", f"{name} File")
    _set(reg, f"{_CLASSES}\\{pid}\\DefaultIcon", "", icon)
    _set(reg, f"{_CLASSES}\\{pid}\\shell\\open\\command", "", command)

    # 2. The app and the file types it can handle.
    caps = f"{_CAPABILITIES}\\{cat['id']}"
    _set(reg, caps, "ApplicationName", name)
    _set(reg, caps, "ApplicationDescription", f"EZLife Tool - {cat['descripcion']} switching")
    for ext in cat["extensiones"]:
        _set(reg, caps + r"\FileAssociations", ext, pid)
        _set(reg, f"{_CLASSES}\\{ext}\\OpenWithProgids", pid, "")

    # 3. Make Windows list it in "Default apps".
    _set(reg, _REGISTERED_APPS, name, caps)

    _notify_shell()
    _log.info(f"Categoría registrada en Windows: {name}")


def unregister_all(reg=None):
    """Remove everything `register_category` wrote, for every category."""
    reg = reg or _winreg()
    for cat in file_categories():
        pid = prog_id(cat)
        _delete_value(reg, _REGISTERED_APPS, registered_name(cat))
        for ext in cat["extensiones"]:
            _delete_value(reg, f"{_CLASSES}\\{ext}\\OpenWithProgids", pid)
        _delete_tree(reg, f"{_CLASSES}\\{pid}")
    _delete_tree(reg, _APP_ROOT)
    _notify_shell()
