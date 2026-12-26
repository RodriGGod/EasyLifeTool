"""
Browser proxy module for EZLife Tool.
Handles opening URLs in the currently selected browser.
"""
import subprocess
from core.config import get_config
from core.logger import get_logger
from modules.categories import is_valid_target_path

_log = get_logger('browser')


def _is_safe_url(url):
    return isinstance(url, str) and url.startswith(('http://', 'https://'))


def resolve_browser(config, detect):
    """
    Return the exe that should open a URL, or None.

    Uses the selected browser; if there is none (or it was uninstalled), the
    first installed browser. It never falls back to "the Windows default
    browser": that is EZLife itself, and it would call itself forever.
    """
    target = config.current_target('browser')
    if target and is_valid_target_path(target.get('ruta')):
        return target['ruta']
    for nav in detect():
        if is_valid_target_path(nav.get('ruta')):
            return nav['ruta']
    return None


def open_url(url):
    """
    Open a URL in the currently selected browser.

    Args:
        url: URL to open
    """
    if not _is_safe_url(url):
        _log.warning(f"URL rechazada por no ser http/https: {url!r}")
        return

    config = get_config()
    config.load()

    from modules.browser.detector import detect_browsers
    ruta_exe = resolve_browser(config, detect_browsers)
    if not ruta_exe:
        _log.error(f"No hay ningún navegador disponible para abrir: {url}")
        return

    try:
        subprocess.Popen([ruta_exe, url])
        _log.info(f"URL abierta en: {ruta_exe}")
    except Exception as e:
        _log.exception(f"Error abriendo navegador: {e}")
