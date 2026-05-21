"""
Browser proxy module for EZLife Tool.
Handles opening URLs in the currently selected browser.
"""
import subprocess
import os
import webbrowser
from core.config import get_config
from core.logger import get_logger

_log = get_logger('browser')


def _is_safe_url(url):
    return isinstance(url, str) and url.startswith(('http://', 'https://'))


def _is_safe_exe(path):
    return (
        isinstance(path, str)
        and path.lower().endswith('.exe')
        and os.path.isfile(path)
    )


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

    browsers = config.get('navegadores_activos', [])
    if not browsers:
        webbrowser.open(url)
        return

    idx = config.get('indice_actual', 0)
    if idx >= len(browsers):
        idx = 0

    ruta_exe = browsers[idx].get('ruta', '')

    if _is_safe_exe(ruta_exe):
        try:
            subprocess.Popen([ruta_exe, url])
            _log.info(f"URL abierta en: {ruta_exe}")
            return
        except Exception as e:
            _log.exception(f"Error abriendo navegador: {e}")

    _log.warning(f"Fallback a webbrowser para: {url}")
    webbrowser.open(url)
