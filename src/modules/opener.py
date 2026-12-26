"""
File opener for EZLife Tool.
Opens a file with the app currently selected for its category.
"""
import subprocess

from core.config import get_config
from core.logger import get_logger
from modules.categories import category_for_path, is_valid_target_path

_log = get_logger('opener')


def resolve_target(path, config):
    """Return the exe that should open `path`, or None if EZLife has none."""
    cat = category_for_path(path)
    if cat is None:
        return None
    target = config.current_target(cat["id"])
    if target and is_valid_target_path(target.get("ruta")):
        return target["ruta"]
    return None


def open_file(path):
    """Open a file in the app currently selected for its category."""
    config = get_config()
    config.load()

    ruta_exe = resolve_target(path, config)
    if ruta_exe:
        try:
            subprocess.Popen([ruta_exe, path])
            _log.info(f"Abierto {path!r} con {ruta_exe}")
            return
        except Exception as e:
            _log.exception(f"Error abriendo {path!r}: {e}")

    # No usable app. Never fall back to "open with the default app": EZLife IS
    # the default app here, so that would loop. Let the user pick one instead.
    _log.warning(f"Sin app configurada para {path!r}; mostrando 'Abrir con'")
    subprocess.Popen(['rundll32.exe', 'shell32.dll,OpenAs_RunDLL', path])
