from ui.validation import build_updates

VLC = {"nombre": "VLC", "ruta": r"C:\VLC\vlc.exe"}
CODE = {"nombre": "Code", "ruta": r"C:\Code\Code.exe"}


def test_builds_updates_and_resets_rotation():
    updates, error = build_updates({"video": {"atajo": "Alt Gr+V", "activos": [VLC]}})
    assert error is None
    assert updates == {"video": {"atajo": "alt gr+v", "activos": [VLC], "indice": 0}}


def test_same_shortcut_on_two_used_categories_is_rejected():
    updates, error = build_updates({
        "video": {"atajo": "alt gr+v", "activos": [VLC]},
        "editor": {"atajo": "alt gr+v", "activos": [CODE]},
    })
    assert updates is None
    assert "SAME SHORTCUT" in error


def test_same_shortcut_is_fine_if_one_category_is_unused():
    updates, error = build_updates({
        "video": {"atajo": "alt gr+v", "activos": [VLC]},
        "editor": {"atajo": "alt gr+v", "activos": []},
    })
    assert error is None and set(updates) == {"video", "editor"}


def test_non_exe_and_own_exe_are_rejected():
    for ruta in (r"C:\x\run.bat", r"C:\EZLife\EZLife_Open.exe"):
        updates, error = build_updates({"video": {"atajo": "alt gr+v", "activos": [{"nombre": "x", "ruta": ruta}]}})
        assert updates is None and "INVALID APP" in error


def test_unknown_categories_are_ignored():
    updates, error = build_updates({"nope": {"atajo": "a", "activos": []}})
    assert updates == {} and error is None
