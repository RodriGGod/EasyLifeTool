import json

from core.config import Config


def write(config, data):
    with open(config.config_file, "w", encoding="utf-8") as f:
        json.dump(data, f)


BRAVE = {"nombre": "Brave", "ruta": "C:/x/brave.exe"}
CHROME = {"nombre": "Chrome", "ruta": "C:/x/chrome.exe"}
VSCODE = {"nombre": "VS Code", "ruta": "C:/x/Code.exe"}


def test_missing_file_gives_defaults(config):
    cat = config.get_category("browser")
    assert cat == {"atajo": "alt gr+b", "activos": [], "indice": 0}
    assert config.current_target("browser") is None


def test_v1_config_is_migrated(config):
    write(config, {"atajo": "ctrl+shift+b", "navegadores_activos": [BRAVE, CHROME], "indice_actual": 1})
    assert config.get_category("browser") == {
        "atajo": "ctrl+shift+b", "activos": [BRAVE, CHROME], "indice": 1,
    }
    assert config.current_target("browser") == CHROME


def test_saving_one_category_keeps_the_others(config):
    """The 1.0 bug: saving browsers rewrote the whole file and dropped the rest."""
    config.update_category("editor", activos=[VSCODE])
    config.update_category("browser", activos=[BRAVE, CHROME], atajo="alt gr+b")

    fresh = Config(config.config_file)
    assert fresh.get_category("editor")["activos"] == [VSCODE]
    assert fresh.get_category("browser")["activos"] == [BRAVE, CHROME]


def test_index_out_of_range_falls_back_to_first(config):
    write(config, {"categorias": {"browser": {"atajo": "alt gr+b", "activos": [BRAVE], "indice": 5}}})
    assert config.current_target("browser") == BRAVE


def test_invalid_file_is_ignored(config):
    write(config, {"categorias": {"browser": {"activos": [{"nombre": "x", "ruta": "evil.bat"}]}}})
    assert config.get_category("browser")["activos"] == []


def test_corrupt_file_is_ignored(config):
    with open(config.config_file, "w") as f:
        f.write("{not json")
    assert config.get_category("browser")["activos"] == []


def test_save_leaves_no_temp_file(config, tmp_path):
    config.update_category("browser", activos=[BRAVE])
    assert [p.name for p in tmp_path.iterdir()] == ["config.json"]
