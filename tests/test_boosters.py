import pytest

from modules.boosters import game, rules, streaming

ME = r"PC\me"
WINDOWS = r"C:\Windows"


# --- Game booster: what is never listed ---

@pytest.mark.parametrize("exe, user, company, protected", [
    (r"C:\Windows\explorer.exe", ME, "Microsoft Corporation", True),
    (r"C:\WINDOWS\System32\svchost.exe", ME, "Microsoft Corporation", True),
    (r"C:\Program Files\Thing\service.exe", r"NT AUTHORITY\SYSTEM", "Thing", True),
    (None, ME, None, True),                                    # Windows did not let us look
    (r"C:\Program Files\Thing\thing.exe", None, "Thing", True),
    (r"C:\Program Files\Avast Software\Avast\AvastUI.exe", ME, "AVAST Software", True),
    (r"C:\Program Files\NVIDIA Corporation\NVIDIA app\CEF\NVIDIA Overlay.exe", ME, "NVIDIA Corporation", True),
    (r"C:\Program Files\Realtek\Audio\RtkAudUService64.exe", ME, "Realtek Semiconductor", True),
    (r"C:\Program Files\EZLife\controlador.exe", ME, None, True),
    (r"C:\Program Files\Google\Chrome\Application\chrome.exe", ME, "Google LLC", False),
    (r"C:\WindowsApps2\app.exe", ME, None, False),            # only looks like the Windows folder
    (r"C:\Apps\Intelligent Notes\notes.exe", ME, "Intelligent Notes Ltd", False),
])
def test_is_protected(exe, user, company, protected):
    assert rules.is_protected(exe, user, lambda _: company, ME, WINDOWS) is protected


def test_company_is_not_read_for_windows_programs():
    def fail(_):
        raise AssertionError("not needed")
    assert rules.is_protected(r"C:\Windows\System32\cmd.exe", ME, fail, ME, WINDOWS)


@pytest.mark.parametrize("name, kind", [
    ("chrome.exe", "close"), ("OneDrive.exe", "close"), ("steam.exe", "keep"),
    ("Discord.exe", "keep"), ("obs64.exe", "keep"), ("unknown.exe", "other"),
])
def test_classify(name, kind):
    found, why = rules.classify(name, "Maker Inc")
    assert found == kind and why


def test_unknown_program_names_its_maker():
    assert "Maker Inc" in rules.classify("unknown.exe", "Maker Inc")[1]
    assert "not stated" in rules.classify("unknown.exe", None)[1]


# --- Game booster: grouping ---

def _proc(pid, ppid, exe, created=None):
    return {"pid": pid, "ppid": ppid, "exe": exe, "created": created if created is not None else pid,
            "name": exe.rpartition("\\")[2] if exe else ""}


def test_group_puts_helpers_with_their_app_and_leaves_started_programs_apart():
    steam = r"C:\Program Files (x86)\Steam"
    processes = [
        _proc(1, 0, r"C:\Windows\explorer.exe"),
        _proc(10, 1, steam + r"\steam.exe"),
        _proc(11, 10, steam + r"\bin\cef\steamwebhelper.exe"),
        _proc(12, 11, steam + r"\bin\cef\steamwebhelper.exe"),
        _proc(20, 1, r"C:\Apps\Code\Code.exe"),
        _proc(21, 20, r"C:\Windows\System32\cmd.exe"),
        _proc(22, 21, r"C:\Apps\Code\resources\node.exe"),      # through a Windows program
        _proc(23, 20, r"C:\Program Files\Git\bin\git.exe"),     # started by Code, not part of it
        _proc(30, 1, r"C:\Apps\Code\Code.exe"),                 # a second window of the same app
    ]
    listable = {10, 11, 12, 20, 22, 23, 30}
    groups = game.group(processes, listable)
    assert {key: [p["pid"] for p in members] for key, members in groups.items()} == {
        steam.lower() + r"\steam.exe": [10, 11, 12],
        r"c:\apps\code\code.exe": [20, 30, 22],      # the app's own processes first
        r"c:\program files\git\bin\git.exe": [23],
    }


def test_group_ignores_a_parent_number_reused_by_a_newer_process():
    processes = [
        _proc(50, 0, r"C:\Apps\New\new.exe", created=900),
        _proc(60, 50, r"C:\Apps\New\helper.exe", created=100),   # its real parent is gone
    ]
    assert set(game.group(processes, {50, 60})) == {r"c:\apps\new\new.exe", r"c:\apps\new\helper.exe"}


# --- Game booster: closing ---

class FakeProc:
    def __init__(self, pid, on_ask="exit", deny=False):
        self.pid, self.on_ask, self.deny, self.alive, self.terminated = pid, on_ask, deny, True, False

    def is_running(self):
        return self.alive

    def terminate(self):
        if self.deny:
            raise game.psutil.AccessDenied(self.pid)
        self.terminated = True
        self.alive = False


@pytest.fixture
def desktop(monkeypatch):
    """Fake apps: {id: (item, [FakeProc])} with their windows {pid: [handle]}."""
    state = {"apps": {}, "windows": {}}

    def add(app_id, *procs, window=True):
        item = {"id": app_id, "name": app_id.title(), "memory": 100, "kind": "other"}
        state["apps"][app_id] = (item, list(procs))
        if window:
            state["windows"][procs[0].pid] = [procs[0].pid * 10]
        return procs

    def ask(handles):
        for handle in handles:
            pid = handle // 10
            proc = next(p for _, procs in state["apps"].values() for p in procs if p.pid == pid)
            if proc.on_ask == "exit":
                proc.alive = False
                del state["windows"][pid]
            elif proc.on_ask == "tray":
                del state["windows"][pid]
            # "prompt": it asks whether to save, and its window stays

    monkeypatch.setattr(game, "_collect", lambda sample=0: [
        (item, procs) for item, procs in state["apps"].values() if any(p.alive for p in procs)])
    monkeypatch.setattr(game.windows, "visible_windows", lambda: dict(state["windows"]))
    monkeypatch.setattr(game.windows, "ask_to_close", ask)
    monkeypatch.setattr(game, "scan", lambda: {"memory": {}, "items": []})
    monkeypatch.setattr(game, "ASK_WAIT", 0)
    monkeypatch.setattr(game, "END_WAIT", 0)
    return add


def test_close_asks_windows_and_ends_what_is_left_without_one(desktop):
    editor, = desktop("editor", FakeProc(1))
    tray, tray_helper = desktop("chat", FakeProc(2, on_ask="tray"), FakeProc(3))
    background, = desktop("sync", FakeProc(4), window=False)
    untouched, = desktop("game", FakeProc(5))

    answer = game.close(["editor", "chat", "sync", "not-listed"])

    assert answer["closed"] == ["Editor", "Chat", "Sync"] and answer["freed"] == 300 and not answer["failed"]
    assert not editor.terminated            # it closed by itself when asked
    assert tray.terminated and tray_helper.terminated and background.terminated
    assert untouched.alive


def test_close_leaves_an_app_that_asks_something(desktop):
    doc, = desktop("document", FakeProc(1, on_ask="prompt"))
    answer = game.close(["document"])
    assert doc.alive and not doc.terminated
    assert answer["closed"] == [] and answer["failed"][0]["label"] == "Document"


def test_close_reports_what_windows_does_not_allow(desktop):
    desktop("admin", FakeProc(1, deny=True), window=False)
    answer = game.close(["admin"])
    assert answer["closed"] == [] and "administrator" in answer["failed"][0]["reason"]


# --- Streaming booster ---

@pytest.fixture
def setup(config, exe, monkeypatch):
    """A config file, no known apps installed, and a record of what gets opened."""
    opened = []
    monkeypatch.setattr(streaming, "find_app", lambda exes, patterns: None)
    monkeypatch.setattr(streaming, "launch", lambda *args: opened.append(args))
    monkeypatch.setattr(streaming.os, "startfile", lambda url: opened.append((url,)), raising=False)
    monkeypatch.setattr(streaming, "running_programs", lambda: set())
    return config, exe, opened


def test_add_program_and_page_then_start_in_order(setup):
    config, exe, opened = setup
    obs = exe("obs64.exe")
    assert streaming.add(obs, "OBS", config=config)["ok"]
    state = streaming.add("https://dashboard.twitch.tv/", config=config)
    assert [a["nombre"] for a in state["apps"]] == ["OBS", "dashboard.twitch.tv"]

    results = streaming.start(config=config)["results"]
    assert [r["status"] for r in results] == ["opened", "opened"]
    # A program starts from its own folder; a page goes to the default browser
    assert opened == [(obs, None, streaming.os.path.dirname(obs)), ("https://dashboard.twitch.tv/",)]


def test_set_up_survives_saving_categories(setup):
    config, exe, _ = setup
    streaming.add(exe("obs64.exe"), config=config)
    config.load()
    config.update_category("video", atajo="alt gr+v")
    assert len(streaming.get(config=config)["apps"]) == 1
    assert config.get_category("video")["atajo"] == "alt gr+v"


@pytest.mark.parametrize("ruta", ["", "obs64.exe", "javascript:alert(1)", "file:///C:/x.exe",
                                  "ftp://example.com", "https://exa mple.com"])
def test_add_refuses_what_is_not_a_page_or_a_program(setup, ruta):
    config, _, _ = setup
    state = streaming.add(ruta, config=config)
    assert not state["ok"] and state["error"] and state["apps"] == []


def test_add_refuses_other_files_missing_files_and_repeats(setup, tmp_path):
    config, exe, _ = setup
    notes = tmp_path / "notes.txt"
    notes.write_text("x")
    assert not streaming.add(str(notes), config=config)["ok"]
    assert "does not exist" in streaming.add(str(tmp_path / "gone.exe"), config=config)["error"]
    obs = exe("obs64.exe")
    assert streaming.add(obs, config=config)["ok"]
    assert "already" in streaming.add(obs.upper() if obs[1:2] == ":" else obs, config=config)["error"]


def test_switch_off_remove_and_already_open(setup, monkeypatch):
    config, exe, opened = setup
    obs, chat, music = exe("obs64.exe"), exe("chat.exe"), exe("music.exe")
    for path in (obs, chat, music):
        streaming.add(path, config=config)
    state = streaming.set_active(chat.lower(), False, config=config)
    assert [a["activo"] for a in state["apps"]] == [True, False, True]
    state = streaming.remove(music.lower(), config=config)
    assert [a["nombre"] for a in state["apps"]] == ["obs64", "chat"]

    monkeypatch.setattr(streaming, "running_programs", lambda: {obs.lower()})
    results = streaming.start(config=config)["results"]
    assert results == [{"nombre": "obs64", "status": "already", "reason": ""}] and opened == []


def test_start_reports_a_file_that_is_gone_and_one_that_fails(setup, monkeypatch):
    config, exe, _ = setup
    gone, broken = exe("gone.exe"), exe("broken.exe")
    streaming.add(gone, config=config)
    streaming.add(broken, config=config)
    streaming.os.remove(gone)

    def fail(*args):
        raise OSError("Access is denied")
    monkeypatch.setattr(streaming, "launch", fail)
    results = streaming.start(config=config)["results"]
    assert [(r["status"], r["reason"]) for r in results] == [
        ("failed", "The file is no longer there"), ("failed", "Access is denied")]


def test_known_app_with_arguments_is_suggested_and_started_with_them(setup, monkeypatch):
    config, exe, opened = setup
    updater = exe("Update.exe")
    monkeypatch.setattr(streaming, "KNOWN_APPS", [("Discord", [], ["x"], "--processStart Discord.exe")])
    monkeypatch.setattr(streaming, "find_app", lambda exes, patterns: updater)
    suggestion = streaming.get(config=config)["suggested"][0]
    state = streaming.add(suggestion["ruta"], suggestion["nombre"], suggestion["args"], config=config)
    assert state["suggested"] == []          # once added, no longer suggested
    streaming.start(config=config)
    assert opened == [(updater, "--processStart Discord.exe", streaming.os.path.dirname(updater))]


def test_broken_stored_entries_are_dropped(setup):
    config, exe, _ = setup
    obs = exe("obs64.exe")
    config.update_booster("streaming", {"apps": [
        {"ruta": obs}, "nonsense", {"ruta": 5}, {"ruta": "cmd /c del"}, {"nombre": "x"}, {"ruta": obs},
    ]})
    apps = streaming.get(config=config)["apps"]
    assert [(a["nombre"], a["activo"], a["args"]) for a in apps] == [("obs64", True, "")]
