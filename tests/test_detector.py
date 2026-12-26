from modules import detector
from modules.detector import KNOWN_APPS, find_app
from modules.categories import CATEGORIES


def test_every_file_category_has_known_apps():
    for cat in CATEGORIES:
        if cat["kind"] == "file":
            assert KNOWN_APPS.get(cat["id"]), cat["id"]


def test_app_paths_registry_wins(tmp_path):
    path = tmp_path / "vlc.exe"
    path.write_bytes(b"")
    assert find_app(["vlc.exe"], [], lookup=lambda exe: str(path)) == str(path)


def test_versioned_folders_pick_the_newest(tmp_path, monkeypatch):
    for version in ("vim90", "vim91"):
        (tmp_path / "Vim" / version).mkdir(parents=True)
        (tmp_path / "Vim" / version / "gvim.exe").write_bytes(b"")
    monkeypatch.setenv("EZTEST_PF", str(tmp_path))

    found = find_app([], ["%EZTEST_PF%/Vim/vim*/gvim.exe"], lookup=lambda exe: None)
    assert found.replace("\\", "/").endswith("Vim/vim91/gvim.exe")


def test_missing_app_and_missing_env_var(monkeypatch):
    monkeypatch.delenv("EZTEST_NOPE", raising=False)
    assert find_app(["nope.exe"], ["%EZTEST_NOPE%/nope.exe", "/nowhere/nope.exe"], lookup=lambda exe: None) is None


def test_detect_targets_dedupes_and_adds_browsers_to_pdf(tmp_path, monkeypatch):
    sumatra = tmp_path / "SumatraPDF.exe"
    sumatra.write_bytes(b"")
    monkeypatch.setitem(KNOWN_APPS, "pdf", [
        ("SumatraPDF", [], [str(sumatra)]),
        ("SumatraPDF again", [], [str(sumatra)]),
    ])
    monkeypatch.setattr(detector, "detect_browsers", lambda: [{"nombre": "Brave", "ruta": "C:/brave.exe"}])

    assert detector.detect_targets("pdf") == [
        {"nombre": "SumatraPDF", "ruta": str(sumatra)},
        {"nombre": "Brave", "ruta": "C:/brave.exe"},
    ]
