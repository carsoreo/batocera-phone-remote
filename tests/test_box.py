import json, os, socket, threading
import pytest
import box


def proc(folder, *programs):
    for pid, parent, said in programs:
        d = folder / str(pid); d.mkdir()
        (d / "cmdline").write_bytes(b"\0".join(w.encode() for w in said) + b"\0")
        (d / "stat").write_text("%d (a) b) S %d 0" % (pid, parent))
    return str(folder)


ES = (10, 1, ["emulationstation", "--windowed"])
GAME = (
    20,
    10,
    [
        "python3",
        "/usr/bin/emulatorlauncher",
        "-p1index",
        "0",
        "-system",
        "gamecube",
        "-rom",
        "/userdata/roms/gamecube/Wind, The - Waker (USA).rvz",
    ],
)
KODI = (30, 10, ["python3", "/usr/bin/emulatorlauncher", "-system", "kodi", "-rom", ""])


def test_places(tmp_path):
    for name, programs, kind in (
        ("a", [ES], "menu"),
        ("b", [ES, GAME], "game"),
        ("c", [ES, KODI], "kodi"),
        ("d", [(5, 1, ["/usr/lib/kodi/kodi.bin", "--standalone"])], "kodi"),
        ("e", [(5, 1, ["/bin/bash", "/usr/bin/emulationstation-standalone"])], ""),
    ):
        (tmp_path / name).mkdir(); assert box.look(proc(tmp_path / name, *programs)).kind == kind, name
    place = box.look(str(tmp_path / "b"))
    assert place.rom.endswith("(USA).rvz") and place.pid == 20 and box.title(place.rom) == "The Wind: Waker"


def test_family(tmp_path):
    p = proc(
        tmp_path,
        GAME,
        (21, 20, ["dolphin"]),
        (22, 21, ["dolphin-child"]),
        (23, 20, ["python", "/usr/bin/evmapy"]),
        (24, 10, ["other"]),
    )
    assert sorted(box.family(20, p)) == [21, 22]


def test_event_number(): assert [box.event_number(n) for n in (64, 95, 256, 257)] == [0, 31, 256, 257]


def test_controllers(tmp_path):
    (tmp_path / "c13_70").write_text("E:ID_INPUT_JOYSTICK=1\n")
    (tmp_path / "c13_1").write_text("E:ID_INPUT_JOYSTICK=1\n")
    (tmp_path / "c13_71").write_text("E:ID_INPUT_KEY=1\n")
    assert box.controllers(str(tmp_path / "c13_*")) == {"/dev/input/event6"}


def test_wakes(tmp_path):
    udev = str(tmp_path / "c13_*")
    threading.Timer(0.3, lambda: (tmp_path / "c13_70").write_text("E:ID_INPUT_JOYSTICK=1\n")).start()
    assert box.someone_there(lambda: False, udev) is True
    assert box.someone_there(lambda: True, udev) is False


def kodi(answers):
    """a Kodi that answers in pieces, with a notice in front"""
    s = socket.create_server(("127.0.0.1", 0))
    def serve():
        while True:
            try: c, _ = s.accept()
            except OSError: return
            with c:
                ask = json.loads(c.recv(4096))
                text = json.dumps({"jsonrpc": "2.0", "method": "Player.OnPlay", "params": {}}) + json.dumps(
                    {"id": 1, "result": answers.get(ask["method"])}
                )
                c.sendall(text[:30].encode()); c.sendall(text[30:].encode())
    threading.Thread(target=serve, daemon=True).start(); return s


def test_rpc():
    s = kodi({"JSONRPC.Ping": "pong"}); assert box.rpc("JSONRPC.Ping", port=s.getsockname()[1]) == "pong"; s.close()
    if os.name != "nt": assert box.rpc("JSONRPC.Ping", port=1) is None        # Windows takes two seconds to refuse


@pytest.mark.parametrize(
    "art, found, wide",
    [
        (
            {"poster": "image://https%3a%2f%2fimage.tmdb.org%2ft%2fp%2fw780%2fp.jpg/"},
            "https://image.tmdb.org/t/p/w780/p.jpg", "",
        ),
        (
            {"thumb": "x", "tvshow.poster": "https://image.tmdb.org/t/p/w780/s.jpg", "poster": "y"},
            "https://image.tmdb.org/t/p/w780/s.jpg", "",
        ),
        ({"fanart": "x"}, "", "x"),
        ({"landscape": "l", "tvshow.fanart": "image://f%2fg/"}, "", "f/g"),
        (None, "", ""),
    ],
)
def test_art(monkeypatch, art, found, wide):
    monkeypatch.setattr(
        box,
        "rpc",
        lambda what, params=None: [{"playerid": 1}] if what == "Player.GetActivePlayers" else {"item": {"art": art}},
    )
    assert box.art() == (found, wide)


class Reel:
    """a Kodi that plays one film"""
    def __init__(self, monkeypatch, at, length, item=None, **more):
        clock = lambda s: {"hours": s // 3600, "minutes": s // 60 % 60, "seconds": s % 60, "milliseconds": 500}
        self.asked, self.plays, self.waits = [], True, False
        self.how = {"time": clock(at), "totaltime": clock(length) if length else dict.fromkeys(clock(0), 0),
                    "canseek": True, "live": False, **more}
        self.item = item or {"title": "Dune", "label": "Dune"}; monkeypatch.setattr(box, "rpc", self.rpc)
    def rpc(self, what, params=None):
        self.asked.append((what, params))
        return {"Player.GetActivePlayers": [{"playerid": 1}] if self.plays else [],
                "Player.GetItem": {"item": self.item}, "Player.GetProperties": self.how,
                "XBMC.GetInfoBooleans": {box.CACHING: self.waits}}.get(what)
    def went(self): return box.seconds(self.asked[-1][1]["value"]["time"])


def test_how_far_a_film_is(monkeypatch):
    Reel(monkeypatch, 3725, 9320)
    assert box.film() == {"title": "Dune", "under": "", "at": 3725.5, "length": 9320.5, "seek": True, "waits": False}
    bear = {"title": "Pasta", "showtitle": "The Bear", "season": 2, "episode": 3}
    Reel(monkeypatch, 5, 1800, bear); said = box.film(); assert (said["title"], said["under"]) == (
        "Pasta", "The Bear \u00b7 S2 E3")
    Reel(monkeypatch, 5, 1800, {**bear, "title": ""}); said = box.film()
    assert (said["title"], said["under"]) == ("The Bear", "S2 E3")
    # a stream without an end, one that cannot be wound, and one that says that it is live
    for more in ({"length": 0}, {"length": 900, "canseek": False}, {"length": 900, "live": True}):
        Reel(monkeypatch, 60, **more); said = box.film()
        assert (said["at"], said["length"], said["seek"]) == (0, None, False)
    it = Reel(monkeypatch, 5, 1800); it.waits = True; assert box.film()["waits"] is True
    it.plays = False; assert box.film() is None


@pytest.mark.parametrize("wish, goes", [
    ({"to": 100}, 100), ({"to": 0}, 0), ({"to": 99999}, 9290.5), ({"by": -10}, 3715.5), ({"by": 30}, 3755.5),
    ({"by": -99999}, 0), ({"by": 99999}, 9290.5),
])
def test_winding(monkeypatch, wish, goes):
    it = Reel(monkeypatch, 3725, 9320); assert box.seek(**wish) == goes == it.went()


def test_winding_at_the_end(monkeypatch):
    """forward does not go back, only because the end is near"""
    it = Reel(monkeypatch, 9318, 9320); assert box.seek(by=30) == 9318.5 == it.went()
    # a clip of a minute keeps its last six seconds
    it = Reel(monkeypatch, 5, 60); box.seek(to=60); assert abs(it.went() - 54.45) < .01


def test_nothing_to_wind(monkeypatch):
    for more in ({"length": 0}, {"length": 900, "canseek": False}):
        it = Reel(monkeypatch, 60, **more)
        with pytest.raises(box.Unseekable): box.seek(by=30)
        assert "Player.Seek" not in [what for what, _ in it.asked]
    it = Reel(monkeypatch, 5, 1800); it.plays = False
    with pytest.raises(box.Unseekable): box.seek(to=5)


def test_level(monkeypatch):
    def silent(*_): raise box.Silent()
    monkeypatch.setattr(box, "rpc", lambda what, params=None: {"volume": 35}); assert box.level("kodi") == 35
    monkeypatch.setattr(box, "rpc", silent)
    assert box.level("kodi") is None and box.volume(5, "kodi") is None
    said = []
    monkeypatch.setattr(box, "run", lambda *a, **_: said.append(a[1:]) or "98\n")
    assert box.level("game") == 98 and box.volume(5, "game") == 100 and said[-1] == ("audio.volume", "100")
    monkeypatch.setattr(box, "run", lambda *a, **_: "")
    assert box.level("menu") is None and box.volume(5, "menu") is None


def test_builtin():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("127.0.0.1", 0)); s.settimeout(3)
    box.builtin("RunPlugin(x)", s.getsockname()[1]); data = s.recv(500); s.close()
    assert data.startswith(b"XBMC\2\0\0\x0a") and data[32:] == b"\x01RunPlugin(x)\0"


def test_film_address():
    assert box.film_address(movie=438631).endswith("mode=playback.media&media_type=movie&tmdb_id=438631")
    assert box.film_address(show=1, season=2, episode=3).endswith("media_type=episode&tmdb_id=1&season=2&episode=3")


# ---- from place to place, on a make-believe box

class World:
    """what the real one does, in no time"""
    def __init__(self, monkeypatch, kind="menu", rom="", film=None, fails=()):
        self.kind = kind
        self.rom = rom
        self.film = film
        self.fails = set(fails)
        self.did = []
        self.clock = 0.0
        self.pid = 1
        for name, f in dict(
            look=lambda: box.Place(self.kind, self.rom, self.pid),
            menu_free=lambda: self.kind == "menu",
            ask_menu=self.ask,
            rpc=self.rpc,
            builtin=self.builtin,
            run=self.run,
            player=self.player,
            playing=lambda: {"name": self.film, "paused": False} if self.film else None,
            kodi_ready=lambda: self.kind == "kodi" and "ready" not in self.fails,
            right_skin=lambda: "skin" not in self.fails,
            searching=lambda on_top=False: self.search,
            playing_number=lambda: self.number,
            family=lambda pid: [7],
            tell=self.tell,
        ).items():
            monkeypatch.setattr(box, name, f)
        monkeypatch.setattr(box.os.path, "exists", lambda p: "entry" not in self.fails)
        monkeypatch.setattr(box.keyboard, "tap", self.tap)
        monkeypatch.setattr(box.time, "sleep", self.sleep)
        monkeypatch.setattr(box.time, "monotonic", lambda: self.clock)
        self.search, self.number, self.silent, self.later, self.said = False, "7", 0, [], []
        self.box = box.Box(
            say=self.said.append, may_stop="game:" + rom if kind == "game" else "film:" + film if film else ""
        )
    def player(self):
        if self.silent > 0: self.silent -= 1; raise box.Silent()
        return 1 if self.film else None
    def sleep(self, s):
        self.clock += s
        for at, f in list(self.later):
            if self.clock >= at: self.later.remove((at, f)); f()
    def ask(self, path, body):
        self.did.append(("launch", body))
        if "menu open" in self.fails: self.waits = body; return b""
        if "launch" not in self.fails: self.kind, self.rom = ("kodi", "") if body == box.KODI_ENTRY else ("game", body)
        if "crash" in self.fails: self.kind = "menu"
        return b""
    def rpc(self, method, params=None):
        self.did.append(method)
        if method == "Player.Stop": self.film = None
        if method == "Input.Back" and self.search: self.search = False; self.film = None
        if method == "Application.Quit": self.kind = "menu"
        return "pong"
    def builtin(self, text):
        """Fen Light: searches for 5 seconds, then a copy comes up, and the search window goes 2 seconds later. A copy
        that is stopped before that counts as a bad one: the next comes 20 seconds on. Only Back ends it"""
        self.did.append(text)
        if "film" in self.fails:
            self.search = True
            self.later.append((self.clock + 5, lambda: setattr(self, "search", False)))
            return
        self.search = True
        def copy():
            if not self.search: return
            self.film = text; self.later += [(self.clock + 2, plays), (self.clock + 20, copy)]
        def plays():
            if self.film: self.search = False
        self.later.append((self.clock + 5, copy))
    def tell(self, pids, how):
        self.did.append(("tell", int(how)))
        if int(how) in self.hears: self.kind = "menu"
    hears = ()
    def tap(self, key):
        self.did.append(key)
        if "menu open" in self.fails: self.fails.remove("menu open"); self.kind, self.rom = "game", self.waits
    def run(self, *said, wait=3):
        self.did.append(said)
        if said[-1] == "exit" and "exit" not in self.fails: self.kind = "menu"


def test_game_from_everywhere(monkeypatch):
    for start in (dict(kind="menu"), dict(kind="game", rom="/old"), dict(kind="kodi"), dict(kind="kodi", film="x")):
        w = World(monkeypatch, **start)
        w.box.start_game("/new", "New")
        assert w.kind == "game" and w.rom == "/new" and w.film is None and w.did.count(("launch", "/new")) == 1


def test_film_from_everywhere(monkeypatch):
    for start in (dict(kind="menu"), dict(kind="game", rom="/old"), dict(kind="kodi"), dict(kind="kodi", film="x")):
        w = World(monkeypatch, **start)
        w.box.start_film("plugin://film", "Film", 7)
        assert w.kind == "kodi" and w.film == "RunPlugin(plugin://film)"


def test_a_late_start_is_not_asked_for_twice(monkeypatch):
    """the menu keeps what it is asked while it is busy: a second time would start the game again after it was quit"""
    w = World(monkeypatch, fails=["launch"])
    w.later = [(25, lambda: (setattr(w, "kind", "game"), setattr(w, "rom", "/new")))]
    w.box.start_game("/new", "New")
    assert w.did.count(("launch", "/new")) == 1 and w.rom == "/new"


@pytest.mark.parametrize(
    "fails, start, what",
    [
        ("launch", "menu", "game"),
        ("crash", "menu", "game"),
        ("entry", "menu", "film"),
        ("ready", "menu", "film"),
        ("skin", "menu", "film"),
        ("film", "kodi", "film"),
        ("exit", "game", "game"),
    ],
)
def test_troubles(monkeypatch, fails, start, what):
    w = World(monkeypatch, kind=start, rom="/old", fails=[fails])
    with pytest.raises(box.Trouble):
        w.box.start_game("/new", "New") if what == "game" else w.box.start_film("plugin://film", "Film", 7)
    # nothing more in a Kodi that lost its look
    if fails == "skin": assert not [d for d in w.did if str(d).startswith("RunPlugin")]


def test_cancel(monkeypatch):
    w = World(monkeypatch, kind="", ); w.box.over = lambda: True
    with pytest.raises(box.Over): w.box.start_game("/new", "New")


@pytest.mark.parametrize("at", [0.5, 3, 5.5, 6.5])
def test_a_cancelled_film_does_not_come_after_all(monkeypatch, at):
    w = World(monkeypatch, kind="kodi"); w.box.over = lambda: w.clock > at
    with pytest.raises(box.Over): w.box.start_film("plugin://film", "Film", 7)
    w.sleep(60); w.sleep(1); assert w.film is None and not w.search and w.said[-1] == "Cancelling"


def test_another_film_is_not_ours(monkeypatch):
    w = World(monkeypatch, kind="kodi"); w.number = "8"
    with pytest.raises(box.Trouble): w.box.start_film("plugin://film", "Film", 7)


def test_somebody_is_searching(monkeypatch):
    """at the TV: nothing plays yet, and all the same nobody asked for it to be ended"""
    for what in (lambda w: w.box.start_film("plugin://film", "Film", 7), lambda w: w.box.start_game("/new", "New")):
        w = World(monkeypatch, kind="kodi"); w.search = True
        with pytest.raises(box.Trouble): what(w)
        assert w.search and w.kind == "kodi" and not [d for d in w.did if "RunPlugin" in str(d) or d == "Input.Back"]


def test_a_search_that_may_be_ended(monkeypatch):
    w = World(monkeypatch, kind="kodi")
    assert not box.now()["key"]
    w.search = True
    assert box.now()["key"] == "film:A video"
    w.box.may_stop = "film:A video"; w.box.start_game("/new", "New"); assert w.rom == "/new" and "Input.Back" in w.did


def test_a_video_that_loads_for_long_is_not_stopped_but_cancelled(monkeypatch):
    w = World(monkeypatch, kind="kodi", film="Slow")
    w.search = True
    w.box.stop()
    assert w.film is None and "Player.Stop" not in w.did


def test_what_cannot_be_cancelled_is_said(monkeypatch):
    # something lies over the window
    w = World(monkeypatch, kind="kodi")
    w.box.over = lambda: w.clock > 3
    monkeypatch.setattr(box, "searching", lambda on_top=False: any("RunPlugin" in str(d) for d in w.did) and not on_top)
    with pytest.raises(box.Trouble): w.box.start_film("plugin://film", "Film", 7)


def test_a_cancelled_game_does_not_come_after_all(monkeypatch):
    w = World(monkeypatch, fails=["launch"])
    w.later = [(5, lambda: (setattr(w, "kind", "game"), setattr(w, "rom", "/new")))]
    w.box.over = lambda: w.clock > 2
    with pytest.raises(box.Over): w.box.start_game("/new", "New")
    assert w.kind == "menu" and ("hotkeygen", "--send", "exit") in w.did


def test_what_began_since_is_not_stopped(monkeypatch):
    w = World(monkeypatch, kind="")
    w.later = [(5, lambda: (setattr(w, "kind", "game"), setattr(w, "rom", "/somebody")))]
    with pytest.raises(box.Trouble): w.box.start_game("/new", "New")
    assert w.rom == "/somebody" and not w.did
    w = World(monkeypatch, kind="kodi", film="Theirs"); w.box.may_stop = "film:Ours"
    with pytest.raises(box.Trouble): w.box.start_film("plugin://film", "Film", 7)
    assert w.film == "Theirs"


def test_silent_kodi(monkeypatch):
    w = World(monkeypatch, kind="kodi", film="Theirs"); w.box.may_stop = ""; w.silent = 3           # slow, not idle
    with pytest.raises(box.Trouble): w.box.start_film("plugin://film", "Film", 7)
    assert w.film == "Theirs"


def test_silent_kodi_is_not_idle(monkeypatch):
    monkeypatch.setattr(box, "look", lambda: box.Place("kodi"))
    def slow(*_, **__): raise box.Silent()
    monkeypatch.setattr(box, "rpc", slow); assert box.now()["key"] == "film:Kodi"


def test_rpc_tells_slow_from_gone():
    s = socket.create_server(("127.0.0.1", 0))
    with pytest.raises(box.Silent): box.rpc("JSONRPC.Ping", port=s.getsockname()[1])
    s.close()


def test_press(monkeypatch):
    did = []
    monkeypatch.setattr(box, "rpc", lambda m, p=None: did.append((m, p)))
    monkeypatch.setattr(box.keyboard, "tap", did.append)
    for kind, key, what in (
        ("kodi", "ok", ("Input.ButtonEvent", {"button": "enter", "keymap": "KB"})),
        ("kodi", "home", ("Input.Home", None)),
        ("menu", "back", "KEY_ESC"),
        ("menu", "home", None),
        ("game", "ok", None),
    ):
        monkeypatch.setattr(box, "look", lambda: box.Place(kind))
        did.clear()
        box.press(key)
        assert did == ([what] if what else []), (kind, key)


@pytest.mark.parametrize("hears, ends", [((15,), True), ((9,), True), ((), False)])
def test_a_game_that_is_hard_to_quit(monkeypatch, hears, ends):
    w = World(monkeypatch, kind="game", rom="/old", fails=["exit"]); w.hears = hears
    if ends: w.box.stop(); assert w.kind == "menu" and w.did[-1] == ("tell", hears[0])
    else:
        with pytest.raises(box.Trouble): w.box.stop()


def test_steam_is_asked_to_end_itself(monkeypatch):
    w = World(monkeypatch, kind="game", rom="/userdata/roms/steam/Steam.steam", fails=["exit"]); asked = []
    monkeypatch.setattr(box, "steam_game", lambda: w.clock < 3)
    monkeypatch.setattr(
        box.subprocess,
        "Popen",
        lambda what, **k: asked.append((what, w.clock))
        or w.later.append((w.clock + 40, lambda: setattr(w, "kind", "menu"))),
    )
    # forty seconds for the cloud: nobody pushes
    w.box.stop()
    assert (
        len(asked) == 1
        and "-shutdown" in asked[0][0]
        and asked[0][1] < 5
        and w.kind == "menu"
        and ("tell", 15) not in w.did
    )


def test_the_menus_own_main_menu_is_closed_for_a_start(monkeypatch):
    w = World(monkeypatch, fails=["menu open"])
    w.box.start_game("/new", "New")
    assert w.rom == "/new" and w.did.count(("launch", "/new")) == 1 and "KEY_ESC" in w.did
    w = World(monkeypatch); w.box.start_game("/new", "New"); assert "KEY_ESC" not in w.did


def test_what_batoceras_steam_leaves_behind(monkeypatch, tmp_path):

    def program(pid, *words):
        (tmp_path / str(pid)).mkdir()
        (tmp_path / str(pid) / "cmdline").write_bytes("\0".join(words).encode() + b"\0")

    program(5, "tail", "-f", "-n", "0", "/x/Steam/logs/console_log.txt")
    program(6, "tail", "-f", "/other")
    assert box.leftover(str(tmp_path)) == 5
    program(7, "/bin/bash", "/usr/bin/batocera-steam", "steam://rungameid/1")
    assert box.leftover(str(tmp_path)) is None
    w = World(monkeypatch, kind="game", rom="/userdata/roms/steam/G.steam", fails=["exit"]); told = []
    monkeypatch.setattr(box, "steam_game", lambda: False)
    monkeypatch.setattr(box.subprocess, "Popen", lambda *_, **__: None)
    monkeypatch.setattr(box, "leftover", lambda: 5 if w.clock > 4 and not told else None)
    monkeypatch.setattr(
        box, "tell", lambda pids, what: (told.append(pids), setattr(w, "kind", "menu")) if pids == [5] else None
    )
    w.box.quit_game(box.look())
    assert told == [[5]] and w.clock < 8


def test_a_path_goes_to_the_menu_as_it_is(monkeypatch):
    """as the body of a question, byte for byte: no shell, no address and no header has it in it"""
    import http.server
    got = []
    class Menu(http.server.BaseHTTPRequestHandler):

        def do_POST(self):
            got.append((self.path, self.headers["X-a"], self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_): pass
    menu = http.server.HTTPServer(("127.0.0.1", 0), Menu)
    threading.Thread(target=menu.handle_request, daemon=True).start()
    monkeypatch.setattr(box, "MENU", "http://127.0.0.1:%d" % menu.server_address[1])
    path = """/userdata/roms/gb/$(touch x) `id` "'\\;& é\r\nX-a: b\n.gb"""
    box.ask_menu("/launch", path)
    menu.server_close()
    assert got == [("/launch", None, path.encode())]


def test_kodi_is_left_without_anybodys_add_on(monkeypatch):
    w = World(monkeypatch, kind="kodi")
    w.box.start_game("/new", "New")
    assert w.did.count("Application.Quit") == 1 and "Addons.ExecuteAddon" not in w.did


def test_a_kodi_with_an_own_theme_is_left_under_its_cover(monkeypatch):
    for works in (True, False):
        w = World(monkeypatch, kind="kodi")
        monkeypatch.setattr(box, "has", lambda name: name == box.THEME)
        real = box.rpc
        monkeypatch.setattr(
            box,
            "rpc",
            lambda method, params=None: (
                (works and setattr(w, "kind", "menu"), w.did.append(method)) and "pong"
                if method == "Addons.ExecuteAddon"
                else real(method, params)
            ),
        )
        w.box.start_game("/new", "New")
        assert (
            w.rom == "/new"
            and w.did.count("Addons.ExecuteAddon") == 1
            and w.did.count("Application.Quit") == (0 if works else 1)
        )


def test_the_launcher_has_another_name_from_44_on(tmp_path):
    p = proc(tmp_path, ES, (20, 10, ["python3", "/usr/bin/batocera-launch", "-system", "snes", "-rom", "/r/x.sfc"]))
    assert (box.look(p).kind, box.look(p).rom) == ("game", "/r/x.sfc")


def test_the_look_of_kodi_is_only_asked_for_where_there_is_one(monkeypatch, tmp_path):
    monkeypatch.setattr(box, "ADDONS", str(tmp_path) + os.sep)
    skin = ["skin.estuary"]
    monkeypatch.setattr(box, "rpc", lambda *_: skin[0] and {"value": skin[0]})
    assert box.right_skin(); (tmp_path / box.THEME).mkdir(); assert not box.right_skin()
    for skin[0] in ("skin.arctic.fuse.2", "skin.another"): assert box.right_skin()          # whichever the theme is for
    skin[0] = None; assert not box.right_skin()
