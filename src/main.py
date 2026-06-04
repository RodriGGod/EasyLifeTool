"""
EZLife Tool - Configuration GUI Entry Point
Launches the PyWebview configuration interface.
"""
import webview
import os
from core.paths import get_web_dir
from core.logger import get_logger
from ui.api import ConfigAPI

log = get_logger('config')


def main():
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
        height=600,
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
