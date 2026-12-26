from modules.browser.proxy import resolve_browser
from modules.opener import resolve_target
from modules.switcher import CategoryModule


def target(nombre, ruta):
    return {"nombre": nombre, "ruta": ruta}


def test_hotkey_rotates_and_wraps(config, exe):
    vlc, mpv = target("VLC", exe("vlc.exe")), target("mpv", exe("mpv.exe"))
    config.update_category("video", activos=[vlc, mpv])
    module = CategoryModule(config, "video")

    assert module.get_current_target() == vlc
    assert module.switch_to_next() == mpv
    assert module.get_current_target() == mpv
    assert module.switch_to_next() == vlc


def test_rotating_one_category_does_not_move_another(config, exe):
    config.update_category("video", activos=[target("VLC", exe("vlc.exe")), target("mpv", exe("mpv.exe"))])
    config.update_category("music", activos=[target("AIMP", exe("AIMP.exe")), target("foobar", exe("foobar2000.exe"))])

    CategoryModule(config, "video").switch_to_next()

    assert config.current_target("video")["nombre"] == "mpv"
    assert config.current_target("music")["nombre"] == "AIMP"


def test_switch_with_no_apps_does_nothing(config):
    assert CategoryModule(config, "pdf").switch_to_next() is None


def test_file_opens_with_the_current_app_of_its_category(config, exe):
    vlc, mpv = exe("vlc.exe"), exe("mpv.exe")
    config.update_category("video", activos=[target("VLC", vlc), target("mpv", mpv)])
    config.update_category("editor", activos=[target("Code", exe("Code.exe"))])

    assert resolve_target(r"C:\film.mp4", config) == vlc
    CategoryModule(config, "video").switch_to_next()
    assert resolve_target(r"C:\film.mp4", config) == mpv
    assert resolve_target(r"C:\notes.txt", config).endswith("Code.exe")


def test_file_without_app_resolves_to_none(config, tmp_path):
    assert resolve_target("film.mp4", config) is None          # nothing selected
    assert resolve_target("weird.xyz", config) is None         # unknown type
    config.update_category("video", activos=[target("Gone", str(tmp_path / "gone.exe"))])
    assert resolve_target("film.mp4", config) is None          # app was uninstalled


def test_browser_uses_selected_then_first_installed(config, exe):
    brave, chrome = exe("brave.exe"), exe("chrome.exe")
    installed = lambda: [target("Chrome", chrome)]

    config.update_category("browser", activos=[target("Brave", brave)])
    assert resolve_browser(config, installed) == brave

    config.update_category("browser", activos=[])
    assert resolve_browser(config, installed) == chrome


def test_browser_never_resolves_to_ezlife_itself(config, exe):
    """EZLife is the Windows default browser; opening itself would loop forever."""
    own = exe("EZLife_Browser.exe")
    config.update_category("browser", activos=[target("EZLife", own)])
    assert resolve_browser(config, lambda: [target("EZLife", own)]) is None
