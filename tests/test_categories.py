from modules.categories import CATEGORIES, category_for_path, is_valid_target_path


def test_every_extension_belongs_to_one_category():
    seen = {}
    for cat in CATEGORIES:
        for ext in cat["extensiones"]:
            assert ext.startswith(".") and ext == ext.lower()
            assert ext not in seen, f"{ext} is in {seen.get(ext)} and {cat['id']}"
            seen[ext] = cat["id"]


def test_default_hotkeys_are_unique():
    atajos = [c["atajo"] for c in CATEGORIES]
    assert len(atajos) == len(set(atajos))
    # AltGr+E types the euro sign on Spanish keyboards.
    assert "alt gr+e" not in atajos


def test_extensions_that_would_break_windows_are_not_claimed():
    # Opening these with an editor would stop scripts/programs from running,
    # and .html belongs to the browser.
    for ext in (".exe", ".bat", ".cmd", ".lnk", ".html", ".htm"):
        assert category_for_path("file" + ext) is None


def test_category_for_path():
    assert category_for_path(r"C:\Users\me\Vídeos\film.MKV")["id"] == "video"
    assert category_for_path("notes.md")["id"] == "editor"
    assert category_for_path("doc.pdf")["id"] == "pdf"
    assert category_for_path("unknown.xyz") is None
    assert category_for_path("no_extension") is None


def test_own_executables_are_never_valid_targets(exe):
    assert is_valid_target_path(exe("vlc.exe"))
    assert not is_valid_target_path(exe("EZLife_Open.exe"))
    assert not is_valid_target_path(exe("ezlife_browser.exe"))
    assert not is_valid_target_path(r"C:\Program Files\EZLife Tool\EZLife_Browser.exe", check_exists=False)


def test_invalid_target_paths(exe, tmp_path):
    assert not is_valid_target_path(str(tmp_path / "missing.exe"))
    assert not is_valid_target_path(exe("script.bat"))
    assert not is_valid_target_path(None)
