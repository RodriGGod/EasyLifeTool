"""
PyWebview API for EZLife Tool configuration interface.
Bridges JavaScript frontend with Python backend.
"""
import keyboard
import tkinter as tk
from tkinter import filedialog
import os

from core.config import get_config
from core.logger import get_logger
from core.registry import RegistryManager
from core import file_assoc
from core.paths import get_executable_path
from modules.categories import CATEGORIES, get_category
from modules.detector import detect_targets
from modules import drivers, health, uninstaller
from modules.boosters import game, streaming
from ui.validation import build_updates
from utils.process import restart_process

_log = get_logger('config')


class ConfigAPI:
    """API class for PyWebview configuration interface."""
    
    def __init__(self):
        self.config = get_config()
        self._window = None
        self._maximized = False

    def set_window(self, window):
        """Guarda la referencia a la ventana de pywebview para los controles."""
        self._window = window

    def minimizar_app(self):
        """Minimiza la ventana."""
        if self._window:
            self._window.minimize()

    def maximizar_app(self):
        """Alterna entre maximizar y restaurar la ventana."""
        if not self._window:
            return
        try:
            if self._maximized:
                self._window.restore()
            else:
                self._window.maximize()
            self._maximized = not self._maximized
        except Exception as e:
            # Algunas versiones de pywebview no soportan maximize/restore
            _log.warning(f"maximizar/restaurar no soportado: {e}")

    def get_data_inicial(self):
        """
        Get initial data for the UI.

        Returns:
            dict: One entry per category (settings + detected apps), browser
                  proxy path, and autostart status
        """
        self.config.load()

        # Get browser proxy path
        browser_path = get_executable_path("proxy")
        if not os.path.exists(browser_path):
            browser_path = "EZLife_Browser.exe not found (Build it first!)"

        # Check autostart status
        autostart_status = RegistryManager.check_autostart_status()

        categorias = []
        for cat in CATEGORIES:
            ajustes = self.config.get_category(cat["id"])
            try:
                detectados = detect_targets(cat["id"])
            except Exception:
                _log.exception(f"Error detectando apps de {cat['id']}")
                detectados = []
            categorias.append({
                "id": cat["id"],
                "nombre": cat["nombre"],
                "descripcion": cat["descripcion"],
                "kind": cat["kind"],
                "extensiones": cat["extensiones"],
                "atajo": ajustes["atajo"],
                "activos": ajustes["activos"],
                "sistema": detectados,
            })

        return {
            "categorias": categorias,
            "browserPath": browser_path,
            "autostartEnabled": autostart_status.get("enabled", False)
        }

    def grabar_atajo(self):
        """
        Record a keyboard shortcut.
        Blocks until user presses keys.
        
        Returns:
            str: Recorded hotkey string
        """
        return keyboard.read_hotkey(suppress=False)
    
    def examinar_exe(self):
        """
        Open file dialog to select an executable.
        
        Returns:
            dict or None: {"nombre": str, "ruta": str} or None if cancelled
        """
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        ruta = filedialog.askopenfilename(filetypes=[("Ejecutables", "*.exe")])
        root.destroy()
        
        if ruta:
            nombre = os.path.basename(ruta).replace(".exe", "").capitalize()
            return {"nombre": nombre, "ruta": ruta}
        return None
    
    def guardar_configuracion(self, categorias):
        """
        Save every category and restart the daemon.

        Args:
            categorias: {cat_id: {"atajo": str, "activos": [{"nombre", "ruta"}]}}

        Returns:
            dict: {"ok": bool, "error": str (only when not ok)}
        """
        try:
            updates, error = build_updates(categorias)
            if error:
                return {"ok": False, "error": error}

            self.config.load()
            if not self.config.update_categories(updates):
                return {"ok": False, "error": "COULD NOT WRITE CONFIG FILE"}

            # Make the file categories in use selectable in Windows "Default apps".
            for cat_id, ajustes in updates.items():
                cat = get_category(cat_id)
                if cat["kind"] == "file" and ajustes["activos"]:
                    try:
                        file_assoc.register_category(cat)
                    except Exception:
                        _log.exception(f"Error registrando {cat_id} en Windows")

            restart_process("controlador")
            return {"ok": True}
        except Exception as e:
            _log.exception(f"Error guardando configuración: {e}")
            return {"ok": False, "error": str(e)}

    def cerrar_app(self):
        """Close the application."""
        os._exit(0)
    
    def open_default_apps(self, cat_id=None):
        """
        Open Windows default apps settings.
        For a file category, registers it first and opens its own page.
        """
        uri = 'ms-settings:defaultapps'
        cat = get_category(cat_id) if cat_id else None
        if cat and cat["kind"] == "file":
            try:
                file_assoc.register_category(cat)
                uri = file_assoc.default_apps_uri(cat)
            except Exception:
                _log.exception(f"Error registrando {cat_id} en Windows")
        os.startfile(uri)

    def get_salud_checks(self):
        """List the health checks, without running them."""
        return health.list_checks()

    def ejecutar_salud_check(self, check_id):
        """Run one health check. Read only; can take minutes (Windows Update)."""
        return health.run_check(check_id)

    def aplicar_salud(self, check_id, action_id, ids):
        """Apply a change to the items the user selected and confirmed."""
        return health.run_action(check_id, action_id, ids)

    def abrir_ajuste_salud(self, check_id):
        """Open the Windows Settings page related to a health check."""
        os.startfile(health.settings_uri(check_id))

    def listar_programas(self):
        """Installed programs with their explanation. Read only; can take a while."""
        return uninstaller.scan()

    def desinstalar_programa(self, program_id):
        """Open the uninstaller of a program that the user confirmed."""
        return uninstaller.start(program_id)

    def estado_desinstalacion(self):
        """Is the uninstaller still open, and the program still installed?"""
        return uninstaller.status()

    def listar_restos(self):
        """What the program just uninstalled left behind."""
        return uninstaller.list_leftovers()

    def borrar_restos(self, ids):
        """Send the chosen leftovers to the Recycle Bin."""
        return uninstaller.remove_leftovers(ids)

    def abrir_apps_instaladas(self):
        """Open the Windows list of installed apps."""
        os.startfile('ms-settings:appsfeatures')

    def escanear_drivers(self):
        """Installed drivers. Read only."""
        return drivers.scan()

    def buscar_drivers(self):
        """Driver updates that Windows Update offers. Read only; can take minutes."""
        return drivers.search_updates()

    def instalar_drivers(self, ids):
        """Let Windows Update install the driver updates the user confirmed."""
        return drivers.install(ids)

    def abrir_web_driver(self, link_id):
        """Open the official download page of a maker."""
        drivers.open_link(link_id)

    def abrir_ajuste_drivers(self, page):
        """Open Windows Update's optional updates, or Device Manager."""
        os.startfile({
            "optional": "ms-settings:windowsupdate-optionalupdates",
            "devices": "devmgmt.msc",
        }[page])

    def escanear_juego(self):
        """Apps open now that could be closed to play. Read only."""
        return game.scan()

    def cerrar_para_jugar(self, ids):
        """Close the apps that the user selected and confirmed."""
        return game.close(ids)

    def get_streaming(self):
        """The streaming set-up and the streaming apps found on this PC."""
        return streaming.get()

    def anadir_streaming(self, ruta, nombre="", args=""):
        """Add a program, shortcut or web page to the streaming set-up."""
        return streaming.add(ruta, nombre, args)

    def quitar_streaming(self, app_id):
        """Take an entry out of the streaming set-up."""
        return streaming.remove(app_id)

    def activar_streaming(self, app_id, active):
        """Switch an entry of the streaming set-up on or off."""
        return streaming.set_active(app_id, active)

    def iniciar_streaming(self):
        """Open everything that is switched on in the streaming set-up."""
        return streaming.start()

    def toggle_autostart(self, enable):
        """
        Toggle autostart on or off.
        
        Args:
            enable: True to enable, False to disable
        
        Returns:
            dict: {"success": bool, "message": str}
        """
        return RegistryManager.toggle_autostart(enable)
    
    def check_autostart_status(self):
        """
        Check autostart status.
        
        Returns:
            dict: {"enabled": bool, "path": str (optional)}
        """
        return RegistryManager.check_autostart_status()
