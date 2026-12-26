"""
EZLife Tool - Background Daemon Entry Point
Listens for one hotkey per category and rotates that category's app.
"""
import keyboard
import time
from core.config import get_config
from core.logger import get_logger
from modules.categories import CATEGORIES
from modules.switcher import CategoryModule

log = get_logger('daemon')


def active_modules(config):
    """Categories that have at least one app selected and a hotkey."""
    modules = [CategoryModule(config, cat["id"]) for cat in CATEGORIES]
    return [m for m in modules if m.get_active_targets() and m.get_hotkey()]


def main():
    log.info("Iniciando EZLife Daemon")

    config = get_config()
    config.load()

    modules = active_modules(config)
    if not modules:
        log.error("No hay configuración válida — ejecuta la App primero")
        time.sleep(5)
        return

    try:
        for module in modules:
            hotkey = module.get_hotkey()
            try:
                keyboard.add_hotkey(hotkey, module.switch_to_next)
                log.info(f"[{module.cat_id}] Escuchando atajo: {hotkey}")
            except Exception as e:
                # One bad hotkey must not take the other categories down.
                log.exception(f"[{module.cat_id}] Atajo no válido {hotkey!r}: {e}")
        keyboard.wait()
    except Exception as e:
        log.exception(f"Error en el daemon: {e}")
        time.sleep(5)


if __name__ == "__main__":
    main()
