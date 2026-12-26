"""
EZLife Tool - Configuration GUI Entry Point
Launches the PyWebview configuration interface.
"""
import os
import sys
from core.paths import get_web_dir
from core.logger import get_logger
from modules.drivers import installer as driver_install
from modules.health import startup
from modules.uninstaller import leftovers
from ui.api import ConfigAPI

log = get_logger('config')


def main():
    # Copia elevada y sin ventana: solo cambia programas de inicio y termina
    if len(sys.argv) > 2 and sys.argv[1] == startup.ELEVATED_ARG:
        startup.set_machine_enabled(sys.argv[2:])
        return

    # Igual, para mandar a la papelera los restos de un programa desinstalado
    if len(sys.argv) > 4 and sys.argv[1] == leftovers.ELEVATED_ARG:
        leftovers.recycle_machine(sys.argv[2:])
        return

    # Igual, para que Windows Update instale los drivers elegidos
    if len(sys.argv) > 3 and sys.argv[1] == driver_install.ELEVATED_ARG:
        driver_install.install_machine(sys.argv[2:])
        return

    import webview
    api = ConfigAPI()

    html_file = os.path.join(get_web_dir(), 'index.html')

    if not os.path.exists(html_file):
        log.error(f"No se encuentra el archivo de UI: {html_file}")
        return

    log.info("Lanzando interfaz de configuración")

    window = webview.create_window(
        'EZLife Tool',
        url=html_file,
        js_api=api,
        width=800,
        height=700,
        min_size=(600, 400),
        frameless=True,
        transparent=True,
        easy_drag=True,
        resizable=True,
    )

    # Conectar la ventana a la API para los controles min/max/close
    api.set_window(window)

    webview.start(debug=False)


if __name__ == '__main__':
    main()
