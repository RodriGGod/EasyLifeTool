"""
Category switching for EZLife Tool.
One CategoryModule per category handles its rotation, hotkey and feedback.
"""
from core.logger import get_logger
from modules.categories import get_category
from modules.detector import detect_targets

_log = get_logger('daemon')


class CategoryModule:
    """Rotation logic for one category (browser, editor, video...)."""

    def __init__(self, config, cat_id):
        self.config = config
        self.cat_id = cat_id
        self.definition = get_category(cat_id)
        if self.definition is None:
            raise ValueError(f"Unknown category: {cat_id}")

    def detect_targets(self):
        """Detect installed apps for this category."""
        return detect_targets(self.cat_id)

    def get_active_targets(self):
        """Apps the user selected for this category."""
        return self.config.get_category(self.cat_id)["activos"]

    def get_current_target(self):
        """App that currently opens this category, or None."""
        return self.config.current_target(self.cat_id)

    def get_hotkey(self):
        """Hotkey that rotates this category."""
        return self.config.get_category(self.cat_id)["atajo"]

    def switch_to_next(self):
        """Rotate to the next app. Returns the new current app, or None."""
        try:
            # Another EZLife process may have saved since we last read.
            self.config.load()
            cat = self.config.get_category(self.cat_id)
            activos = cat["activos"]
            if not activos:
                return None

            next_idx = (cat["indice"] + 1) % len(activos)
            self.config.update_category(self.cat_id, indice=next_idx)

            nuevo = activos[next_idx]
            _log.info(f"[{self.cat_id}] Cambiado a: {nuevo.get('nombre', '?')} (índice {next_idx})")

            try:
                from utils.tooltip import show_tooltip
                show_tooltip(f"{self.definition['icono']} Cambiado a: {nuevo['nombre']}")
            except Exception:
                pass

            return nuevo
        except Exception as e:
            _log.exception(f"Error al cambiar {self.cat_id}: {e}")
            return None
