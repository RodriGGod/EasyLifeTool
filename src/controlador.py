"""
EZLife Tool - Background Daemon Entry Point
Listens for hotkeys and manages module switching.
"""
import keyboard
import time
from core.config import get_config
from core.logger import get_logger
from modules.browser.switcher import BrowserModule

log = get_logger('daemon')


def main():
    log.info("Iniciando EZLife Daemon")

    config = get_config()
    config.load()

    browser_module = BrowserModule(config)
    hotkey = browser_module.get_hotkey()

    if not hotkey:
        log.error("No hay configuración válida — ejecuta la App primero")
        time.sleep(5)
        return

    log.info(f"Escuchando atajo: {hotkey}")

    try:
        keyboard.add_hotkey(hotkey, browser_module.switch_to_next)
        keyboard.wait()
    except Exception as e:
        log.exception(f"Error en el daemon: {e}")
        time.sleep(5)


if __name__ == "__main__":
    main()
