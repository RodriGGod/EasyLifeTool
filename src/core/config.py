"""
Configuration management for EZLife Tool.
Handles reading, writing, migrating and validating the configuration file.

Schema (config.json):

    {
        "categorias": {
            "browser": {"atajo": "alt gr+b", "activos": [{"nombre": ..., "ruta": ...}], "indice": 0},
            "editor":  {...},
            ...
        },
        "boosters": {"streaming": {"apps": [...]}}
    }

Files written by EZLife 1.0 (keys "atajo", "navegadores_activos",
"indice_actual") are migrated when loaded.
"""
import json
import os
from core.paths import get_config_file
from core.logger import get_logger
from modules.categories import get_category

_log = get_logger('config')


def _valid_target(t):
    return (
        isinstance(t, dict)
        and isinstance(t.get('nombre', ''), str)
        and isinstance(t.get('ruta'), str)
        and t['ruta'].lower().endswith('.exe')
    )


def _valid_category(cat):
    if not isinstance(cat, dict):
        return False
    if not isinstance(cat.get('atajo', ''), str):
        return False
    activos = cat.get('activos', [])
    if not isinstance(activos, list) or not all(_valid_target(t) for t in activos):
        return False
    idx = cat.get('indice', 0)
    return isinstance(idx, int) and not isinstance(idx, bool) and idx >= 0


def migrate(data):
    """Convert an EZLife 1.0 config (browser-only, flat keys) to the category schema."""
    if not isinstance(data, dict) or 'categorias' in data:
        return data

    categorias = {}
    if 'navegadores_activos' in data or 'atajo' in data:
        categorias['browser'] = {
            'atajo': data.get('atajo', get_category('browser')['atajo']),
            'activos': data.get('navegadores_activos', []),
            'indice': data.get('indice_actual', 0),
        }
    if data.get('editores_activos'):
        categorias['editor'] = {
            # The old default ("alt gr+e") types a euro sign; use the new default.
            'atajo': get_category('editor')['atajo'],
            'activos': data['editores_activos'],
            'indice': data.get('indice_editor_actual', 0),
        }
    return {'categorias': categorias}


class Config:
    """Configuration manager for EZLife Tool."""

    def __init__(self, config_file=None):
        self.config_file = config_file or get_config_file()
        self._data = None

    def _validate(self, data):
        if not isinstance(data, dict):
            return False
        categorias = data.get('categorias', {})
        if not isinstance(categorias, dict):
            return False
        return all(_valid_category(c) for c in categorias.values())

    def load(self):
        """
        Load configuration from file.

        Returns:
            dict: Configuration data, or an empty config if the file doesn't exist or is invalid
        """
        self._data = {'categorias': {}}
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    data = migrate(json.load(f))
                if self._validate(data):
                    data.setdefault('categorias', {})
                    self._data = data
                else:
                    _log.warning("Config file failed validation — using empty config")
            except Exception as e:
                _log.exception(f"Error loading config: {e}")
        return self._data

    def save(self, data):
        """
        Save configuration to file.

        Written to a temporary file and swapped in, so another EZLife process
        reading at the same moment never sees a half-written file.

        Returns:
            bool: True if successful, False otherwise
        """
        tmp_file = self.config_file + '.tmp'
        try:
            with open(tmp_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4)
            os.replace(tmp_file, self.config_file)
            self._data = data
            return True
        except Exception as e:
            _log.exception(f"Error saving config: {e}")
            return False

    @property
    def data(self):
        """Get the full configuration data."""
        if self._data is None:
            self.load()
        return self._data

    def get_category(self, cat_id):
        """
        Get one category's settings with defaults filled in.

        Returns:
            dict: {"atajo": str, "activos": list, "indice": int} (index always in range)
        """
        definition = get_category(cat_id) or {}
        stored = self.data['categorias'].get(cat_id, {})
        activos = list(stored.get('activos', []))
        indice = stored.get('indice', 0)
        if indice >= len(activos):
            indice = 0
        return {
            'atajo': stored.get('atajo') or definition.get('atajo', ''),
            'activos': activos,
            'indice': indice,
        }

    def current_target(self, cat_id):
        """Get the app currently selected for a category, or None."""
        cat = self.get_category(cat_id)
        return cat['activos'][cat['indice']] if cat['activos'] else None

    def update_category(self, cat_id, **fields):
        """
        Change some settings of ONE category and save.
        Every other category is left untouched.

        Returns:
            bool: True if successful
        """
        return self.update_categories({cat_id: fields})

    def update_categories(self, updates):
        """
        Change settings of several categories in one save.

        Args:
            updates: {cat_id: {"atajo"?: str, "activos"?: list, "indice"?: int}}

        Returns:
            bool: True if successful
        """
        data = self.data
        for cat_id, fields in updates.items():
            current = self.get_category(cat_id)
            current.update(fields)
            data['categorias'][cat_id] = current
        return self.save(data)

    def get_booster(self, name):
        """Settings of one booster (see modules/boosters), or {} if it has none."""
        boosters = self.data.get('boosters')
        settings = boosters.get(name) if isinstance(boosters, dict) else None
        return dict(settings) if isinstance(settings, dict) else {}

    def update_booster(self, name, settings):
        """Replace the settings of ONE booster and save. Categories are left untouched."""
        data = self.data
        if not isinstance(data.get('boosters'), dict):
            data['boosters'] = {}
        data['boosters'][name] = settings
        return self.save(data)


# Singleton instance
_config_instance = None


def get_config():
    """Get the global configuration instance."""
    global _config_instance
    if _config_instance is None:
        _config_instance = Config()
    return _config_instance
