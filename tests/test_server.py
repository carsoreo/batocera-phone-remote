import http.client, json, os, socket, threading, time
import pytest
import box, jobs, library, phones, remote, tv


class Games:

    def __init__(self):
        self.g = {"id": "a", "name": "Tetris", "system": "gb", "path": "/r/Tetris.gb", "favorite": False, "plays": 0}

    def fresh(self): return library.match.Games([self.g])
    def by_id(self, i): return self.g if i == "a" else None
    def by_path(self, p): return None
    def picture(self, g): return None
    def example(self, secret=False): return None
    def last(self, most): return []


class Jobs:
    def __init__(self): self.did, self.busy = [], None
    def state(self): return {"now": {"place": "menu", "name": "", "key": "", "paused": False}, "job": None}
    def start(self, name, work, ready=False, stop="", beside=None):
        if self.busy: raise self.busy
        self.did.append((name, ready, stop))
        class B:
            start_film = lambda s, address, name, tmdb: self.did.append(address)
            start_game = lambda s, path, name, system: self.did.append((path, system))
            to_kodi = lambda s: self.did.append("to kodi")
            to_menu = lambda s: self.did.append("to menu")
        work(B())
    def cancel(self): self.did.append("cancel")


class Tv:
    def __init__(self): self.did, self.on = [], False
    def state(self): return {"paired": True, "there": True, "on": self.on}
    def switch(self, on): self.on = on; return True
    def press(self, key):
        if key == "mute": raise tv.NoTv("The TV does not answer")
        self.did.append(key)
    def type(self, words): self.did.append(("text", words))
    def ask_in(self): self.did.append("ask")
    def let_in(self, code): self.did.append(code)
    def show_box(self): return True
    def look(self, opened=False): pass
    def input(self): return 1, "x"
    def plug(self): return 2
    def try_input(self, n, way):
        if way > 3: raise ValueError()
        self.did.append((n, way)); return 4
    def keep_input(self, works): self.did.append(works)


@pytest.fixture
def it(tmp_path):
    codes, titles = [], []
    r = remote.Remote(
        str(tmp_path / "state"),
        Games(),
        Jobs(),
        phones.Phones(str(tmp_path), str(tmp_path / "code")),
        lambda c, title: codes.append(c) or titles.append(title) or True,
        Tv(),
        lambda: ask.films,
    )
    s = remote.Server(("127.0.0.1", 0), remote.handler(r))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    def ask(path, body=None, cookie=None, host="192.168.1.20:8096", **more):
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=5)
        head = {"Host": host, **{k.replace("_", "-"): v for k, v in more.items()}}
        if cookie: head["Cookie"] = "other=1; batocera_phone=" + cookie
        if body is not None: head.setdefault("Content-Type", "application/json")
        c.request(
            "GET" if body is None else "POST",
            path,
            None if body is None else body if isinstance(body, str) else json.dumps(body),
            head,
        )
        a = c.getresponse()
        a.text = a.read()
        c.close()
        return a
    def pair():
        ask("/api/pair", {})
        a = ask("/api/code", {"code": codes[-1]})
        assert a.status == 200
        return a.getheader("Set-Cookie").split(";")[0].split("=", 1)[1]
    ask.films = True
    ask.pair = pair
    ask.codes = codes
    ask.titles = titles
    ask.remote = r
    ask.server = s
    ask.port = s.server_address[1]
    yield ask
    s.shutdown(); s.server_close()


def test_page_for_everybody_the_rest_for_nobody(it):
    for path in remote.FILES: assert it(path).status == 200, path
    assert "default-src 'none'" in it("/").getheader("Content-Security-Policy")
    for path in remote.Remote.GET: assert it(path).status == 401, path
    for path in remote.Remote.POST:
        assert it(path, {}).status == 401 and it(path, {}, cookie="wrong").status == 401, path
    for path in ("/../remote.py", "/state/phones.json", "/remote.py", "/api/none"): assert it(path).status == 404, path


def test_let_in(it):
    assert it("/api/code", {"code": "000000"}).status == 403
    it("/api/pair", {})
    a = it("/api/code", {"code": it.codes[-1]})
    said = a.getheader("Set-Cookie")
    assert "HttpOnly" in said and "SameSite=Strict" in said
    token = said.split(";")[0].split("=", 1)[1]
    assert it("/api/state", cookie=token).status == 200 and it("/api/recent", cookie=token).getheader("Set-Cookie")


def test_other_sites(it):
    t = it.pair(); wish = {"kind": "game", "id": "a"}
    assert (
        it("/", host="evil.example").status == 403
        and it("/api/state", cookie=t, host="evil.example:8096").status == 403
        and it("/", host="8.8.8.8").status == 403
    )
    assert (
        it("/api/start", wish, cookie=t, Origin="http://evil.example").status == 403
        and it("/api/start", json.dumps(wish), cookie=t, Content_Type="text/plain").status == 403
    )
    assert not it.remote.jobs.did and it("/api/start", wish, cookie=t, Origin="http://192.168.1.20:8096").status == 200
    assert it("/", host="batocera.local:8096").status == 200


def test_start(it):
    t = it.pair(); did = it.remote.jobs.did
    it("/api/start", {"kind": "game", "id": "a", "ready": True}, cookie=t)
    assert did == [("Tetris", True, ""), ("/r/Tetris.gb", "gb")]
    did.clear()
    it("/api/start", {"kind": "movie", "id": 438631, "name": "Dune", "stop": "game:/x"}, cookie=t)
    assert did == [("Dune", False, "game:/x"), box.film_address(movie=438631)]
    did.clear()
    it(
        "/api/start",
        {
            "kind": "show",
            "id": 5,
            "name": "The Bear",
            "season": 2,
            "episode": 3,
            "picture": "https://image.tmdb.org/t/p/w342/p.jpg",
        },
        cookie=t,
    )
    assert did == [("The Bear  S2 E3", False, ""), box.film_address(show=5, season=2, episode=3)]
    recent = json.loads(it("/api/recent", cookie=t).text)["recent"]
    assert [r["name"] for r in recent] == ["The Bear", "Dune", "Tetris"] and recent[0]["picture"].endswith(
        "/w342/p.jpg"
    )


@pytest.mark.parametrize(
    "wish",
    [
        {"kind": "movie", "id": "1&mode=clear_cache"},
        {"kind": "movie", "id": "1)"},
        {"kind": "movie", "id": True},
        {"kind": "movie", "id": None},
        {"kind": "movie", "id": "\u0661"},
        {"kind": "show", "id": 1, "season": "1", "episode": "x"},
        {"kind": "game", "id": "../x"},
        {"kind": "x"},
        {},
    ],
)
def test_bad_wishes(it, wish):
    t = it.pair()
    assert it("/api/start", wish, cookie=t).status in (400, 404) and not it.remote.jobs.did


def test_bad_bodies(it):
    t = it.pair()
    for body in ("[]", "{", "1", '"x"'): assert it("/api/start", body, cookie=t).status == 400, body
    assert it("/api/start", "x" * 5000, cookie=t).status == 413


def test_something_is_on(it):
    t = it.pair()
    it.remote.jobs.busy = jobs.Running({"name": "Tetris", "key": "game:/t"})
    a = it("/api/start", {"kind": "game", "id": "a"}, cookie=t)
    assert a.status == 409 and json.loads(a.text)["now"]["name"] == "Tetris"
    it.remote.jobs.busy = jobs.Busy(); assert it("/api/start", {"kind": "game", "id": "a"}, cookie=t).status == 423


def test_search(it, monkeypatch):
    t = it.pair()
    a = json.loads(it("/api/search?in=games&q=open%20tetris", cookie=t).text)
    assert a["groups"][0]["rows"][0] == {
        "kind": "game",
        "id": "a",
        "name": "Tetris",
        "under": "Game Boy",
        "picture": "api/picture?id=a",
    }
    monkeypatch.setattr(
        library,
        "find_films",
        lambda w, **_: {
            "movie": [],
            "show": [
                (
                    90,
                    {
                        "kind": "show",
                        "id": 5,
                        "name": "The Bear",
                        "year": 2022,
                        "votes": 1,
                        "place": 0,
                        "picture": "/p.jpg",
                    },
                )
            ],
        },
    )
    row = json.loads(it("/api/search?in=films&q=the%20bear%20season%202%20episode%203", cookie=t).text)["groups"][0][
        "rows"
    ][0]
    assert (row["season"], row["episode"], row["picture"]) == (2, 3, "https://image.tmdb.org/t/p/w342/p.jpg")
    def no(w, **_): raise library.NoFilms()
    monkeypatch.setattr(library, "find_films", no); assert it("/api/search?in=films&q=x", cookie=t).status == 502


def test_what_is_on_for_the_app(it, monkeypatch):
    """everything the lock screen needs, in one answer"""
    t = it.pair()
    now = {"place": "menu", "name": "", "key": "", "paused": False}
    monkeypatch.setattr(it.remote.jobs, "state", lambda: {"now": now, "job": None})
    monkeypatch.setattr(box, "level", lambda kind: 40)
    monkeypatch.setattr(it.remote.tv, "state", lambda: pytest.fail("the TV is not asked while nothing is on"))
    on = lambda: json.loads(it("/api/on", cookie=t).text); said = on()
    assert (said["now"], said["job"], said["picture"], said["loud"], said["level"]) == (now, None, "", "box", None)
    tv_ = {"paired": True, "there": True, "on": True, "volume": 12, "most": 60}
    monkeypatch.setattr(it.remote.tv, "state", lambda: tv_)
    monkeypatch.setattr(it.remote.games, "by_path", lambda p: it.remote.games.g if p == "/r/Tetris.gb" else None)
    covers = []
    monkeypatch.setattr(it.remote.games, "picture", lambda g: covers.append(g["id"]) or "/c.png")
    now = {"place": "game", "name": "Tetris", "key": "game:/r/Tetris.gb", "paused": False}; said = on(); on()
    # looked for once
    assert (said["picture"], said["loud"], said["level"], said["most"]) == (
        "api/picture?id=a",
        "tv",
        12,
        60,
    ) and covers == ["a"]
    # the TV says that it is off: as on the page
    tv_["on"] = False; assert (on()["loud"], on()["level"], on()["most"]) == ("box", 40, 100)
    # a line that is gone for a second says nothing
    tv_["there"] = False; assert on()["loud"] == "tv"
    art = iter(["", "https://image.tmdb.org/t/p/w780/p.jpg"]); monkeypatch.setattr(box, "art", lambda: (next(art), ""))
    now = {"place": "kodi", "name": "Dune", "key": "film:Dune", "paused": True}
    assert [on()["picture"] for _ in range(3)] == [
        "",
        "https://image.tmdb.org/t/p/w342/p.jpg",
        "https://image.tmdb.org/t/p/w342/p.jpg",
    ]
    monkeypatch.setattr(box, "art", lambda: ("http://elsewhere.example/p.jpg", ""))
    now = {**now, "key": "film:Other"}
    assert on()["picture"] == ""


def test_how_far_and_winding(it, monkeypatch):
    t = it.pair(); now = {"place": "kodi", "name": "Dune", "key": "film:Dune", "paused": False}
    monkeypatch.setattr(it.remote.jobs, "state", lambda: {"now": now, "job": None})
    monkeypatch.setattr(it.remote.jobs, "now", lambda: now, raising=False)
    monkeypatch.setattr(box, "level", lambda kind: 40)
    base = "https://image.tmdb.org/t/p/"
    def silent(): raise box.Silent()
    monkeypatch.setattr(box, "film", silent); monkeypatch.setattr(box, "art", silent)
    said = json.loads(it("/api/on", cookie=t).text); assert (said["film"], said["picture"], said["wide"]) == (None, "", "")
    monkeypatch.setattr(box, "art", lambda: (base + "w780/p.jpg", base + "w1280/f.jpg"))
    film = {"title": "Dune", "under": "", "at": 5, "length": 9000, "seek": True}
    monkeypatch.setattr(box, "film", lambda: film); said = json.loads(it("/api/on", cookie=t).text)
    assert said["film"] == film and (said["picture"], said["wide"]) == (
        "https://image.tmdb.org/t/p/w342/p.jpg", "https://image.tmdb.org/t/p/w780/f.jpg")
    did = []; monkeypatch.setattr(box, "seek", lambda to=None, by=None: did.append((to, by)) or 7)
    wind = lambda **ask: it("/api/control", {"what": "seek", **ask}, cookie=t)
    assert json.loads(wind(to=90.5, on="film:Dune").text) == {"at": 7} and wind(by=-10).status == 200
    assert did == [(90.5, None), (None, -10)]
    # the next film has begun meanwhile
    a = wind(by=30, on="film:Before"); assert a.status == 409 and json.loads(a.text)["now"]["name"] == "Dune"
    for bad in ({}, {"to": 1, "by": 1}, {"to": -1}, {"to": "5"}, {"by": True}, {"to": 1e9}, {"by": None}):
        assert wind(**bad).status == 400, bad
    assert it("/api/control", '{"what": "seek", "to": NaN}', cookie=t).status == 400 and len(did) == 2
    def nothing(to=None, by=None): raise box.Unseekable()
    monkeypatch.setattr(box, "seek", nothing); a = wind(by=30)
    assert a.status == 422 and json.loads(a.text)["error"] == "No seeking here"
    now = {"place": "game", "name": "Tetris", "key": "game:/r/Tetris.gb", "paused": False}
    monkeypatch.setattr(it.remote.games, "by_path", lambda p: it.remote.games.g)
    assert json.loads(it("/api/on", cookie=t).text)["under"] == "Game Boy"


def test_what_is_on_is_no_use_of_the_phone(it, monkeypatch):
    """the lock screen asks by itself: that alone does not let the phone in for ever"""
    t = it.pair()
    did = []
    monkeypatch.setattr(it.remote.phones, "used", lambda token: did.append(1))
    assert it("/api/on", cookie=t).getheader("Set-Cookie") is None and not did
    it("/api/state", cookie=t); assert did


def test_homes():
    for a in ("192.168.1.7", "10.0.0.1", "127.0.0.1", "::ffff:192.168.1.7", "fe80::1"): assert remote.at_home(a), a
    for a in ("8.8.8.8", "::ffff:8.8.8.8", "2607::1", "x", ""): assert not remote.at_home(a), a


def test_phone_names():
    assert (
        remote.phone_name(
            "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/27.0 "
            "Chrome/125.0 Mobile Safari/537.36"
        )
        == "Android Samsung Internet"
        and remote.phone_name(None) == "Phone"
    )


def test_keys(it, monkeypatch):
    t = it.pair()
    did = it.remote.tv.did
    pressed = []
    monkeypatch.setattr(box, "press", pressed.append)
    monkeypatch.setattr(box, "write", lambda w: pressed.append(("text", w)))
    for wish in (
        {"to": "tv", "key": "up"},
        {"to": "tv", "key": "text", "text": "cats"},
        {"to": "box", "key": "home"},
        {"to": "box", "key": "ok"},
        {"to": "box", "key": "text", "text": "dune"},
    ):
        assert it("/api/key", wish, cookie=t).status == 200, wish
    assert did == ["up", ("text", "cats")] and pressed == ["home", "ok", ("text", "dune")]
    assert (
        json.loads(it("/api/key", {"to": "tv", "key": "power", "on": True}, cookie=t).text)["tv"]["on"] is True
        and it("/api/key", {"to": "tv", "key": "power"}, cookie=t).status == 400
    )
    a = it("/api/key", {"to": "tv", "key": "mute"}, cookie=t)
    assert a.status == 502 and json.loads(a.text)["error"] == "The TV does not answer"
    for wish in (
        {"to": "tv", "key": "KEYCODE_POWER"},
        {"to": "tv", "key": "text"},
        {"to": "box", "key": "power"},
        {"to": "tv"},
        {},
    ):
        assert it("/api/key", wish, cookie=t).status == 400, wish
    it("/api/key", {"to": "box", "key": "kodi"}, cookie=t)
    it("/api/key", {"to": "box", "key": "menu_open"}, cookie=t)
    assert it.remote.jobs.did == [("Kodi", False, ""), "to kodi", ("Games menu", False, ""), "to menu"]


def test_tv_in(it):
    t = it.pair()
    it("/api/tv", {}, cookie=t)
    it("/api/tv", {"code": "A1B2C3"}, cookie=t)
    assert it.remote.tv.did == ["ask", "A1B2C3"]


# ---- who holds the service up, or asks in a strange way

def raw(it, *parts, pause=0.0):
    """what comes back to these bytes"""
    with socket.create_connection(("127.0.0.1", it.port), 5) as c:
        out = b""
        try:
            for part in parts: c.sendall(part); time.sleep(pause)
            while data := c.recv(65536): out += data
        except OSError: pass
        return out


def test_a_question_that_never_ends(it, monkeypatch):
    monkeypatch.setattr(remote, "ARRIVES", 0.5)
    began = time.monotonic()
    raw(it, b"GET / HTTP/1.0\r\n", *[b"X-a: b\r\n"] * 12, pause=0.25)
    assert time.monotonic() - began < 4.5
    t = it.pair()
    head = (
        "POST /api/cancel HTTP/1.0\r\nHost: 192.168.1.20\r\nContent-Type: application/json\r\n"
        "Cookie: batocera_phone=%s\r\nContent-Length: 40\r\n\r\n"
        % t
    )
    raw(it, head.encode(), *[b" "] * 8, pause=.25); assert not it.remote.jobs.did
    end = time.monotonic() + 3
    while it.server.open and time.monotonic() < end: time.sleep(.05)
    assert not it.server.open


def test_an_answer_may_take_its_time(it, monkeypatch):
    monkeypatch.setattr(remote, "ARRIVES", 0.3)
    t = it.pair()
    monkeypatch.setattr(it.remote.tv, "ask_in", lambda: time.sleep(1.5))
    assert it("/api/tv", {}, cookie=t).status == 200


def test_one_device_does_not_take_all(it, monkeypatch):
    monkeypatch.setattr(remote, "EACH", 5)
    before = threading.active_count()
    lines = [socket.create_connection(("127.0.0.1", it.port), 5) for _ in range(40)]
    time.sleep(0.5)
    assert (
        len(it.server.open) == 5
        and threading.active_count() <= before + 5
        and it.server.verify_request(lines[0], ("192.168.1.9", 1))
    )
    for line in lines: line.close()
    time.sleep(.5); assert it("/").status == 200


def test_nobody_from_outside_gets_a_thread(it):
    assert not it.server.verify_request(object(), ("8.8.8.8", 1)) and not it.server.verify_request(
        object(), ("2607::1", 1)
    )


def test_strange_questions_get_an_answer_and_do_nothing(it, monkeypatch, capsys):
    t = it.pair()
    monkeypatch.setattr(library, "find_films", lambda w, **_: {})
    head = b"Host: 192.168.1.20\r\nContent-Type: application/json\r\nCookie: batocera_phone=" + t.encode() + b"\r\n"
    for length in (b"\xb2", b"1" * 5000, b"-1", b"+5", b"0x9", b""):
        assert (
            b" 413 "
            in raw(it, b"POST /api/cancel HTTP/1.0\r\n" + head + b"Content-Length: " + length + b"\r\n\r\n")[:20]
        ), length
    for body in ("[" * 4000, '{"a":' * 700, "\xff", "nul"):
        assert (
            it("/api/start", body.encode("latin-1").decode("latin-1") if body.isascii() else body, cookie=t).status
            == 400
        ), body[:9]
    for key in ([], {}, None, 5, "up\n"):
        assert (
            it("/api/key", {"to": "tv", "key": key}, cookie=t).status
            == it("/api/key", {"to": "box", "key": key}, cookie=t).status
            == 400
        ), key
    for wish in (
        {"kind": []},
        {"kind": "game", "id": ["a"]},
        {"kind": "movie", "id": 1.0},
        {"kind": "movie", "id": [1]},
        {"kind": "movie", "id": "1\n"},
        {"kind": "movie", "id": -1},
    ):
        assert it("/api/start", wish, cookie=t).status in (400, 404), wish
    assert it("/api/search?in=films&q=x%20season%20%C2%B2%20episode%20%C2%B2", cookie=t).status == 200
    assert (
        b" 400 " in raw(it, b"GET http://[ HTTP/1.0\r\n" + head + b"\r\n")[:20]
        and not it.remote.jobs.did
        and not it.remote.tv.did
        and capsys.readouterr() == ("", "")
    )


def test_hosts_in_strange_clothes(it):
    for host in (
        "",
        "Host: evil.example\r\nHost: 192.168.1.20\r\n",
        "Host: evil.example\r\n 192.168.1.20\r\n",
        "Host: 192.168.1.20.evil.example\r\n",
        "Host: 192.168.1.20@evil.example\r\n",
        "Host: 3232235796\r\n",
        "Host: [2607::1]\r\n",
    ):
        assert b" 403 " in raw(it, ("GET / HTTP/1.0\r\n%s\r\n" % host).encode())[:20], host


def test_what_the_server_itself_refuses(it):
    for asked in (
        b"OPTIONS /api/start HTTP/1.0\r\nHost: 192.168.1.20\r\n\r\n",
        b"<b> / HTTP/1.0\r\n\r\n",
        b"GET / HTTP/9\r\n\r\n",
        b"GET /" + b"a" * 70000 + b" HTTP/1.0\r\n\r\n",
    ):
        # without a version that is known there are no headers
        said = raw(it, asked)
        assert (
            b"<" not in said and b"Access-Control" not in said and (b"default-src 'none'" in said or said == b"{}")
        ), asked[:20]


def test_cookies_of_other_pages(it):
    t = it.pair()
    for cookies in ('a={"b": 1}; batocera_phone=' + t, "batocera_phone=%s;x=[1]" % t, "a;b=;; batocera_phone=" + t):
        assert it("/api/state", Cookie=cookies).status == 200, cookies
    for cookies in (
        "xbatocera_phone=" + t,
        'batocera_phone="%s"' % t,
        "a=batocera_phone=" + t,
        "batocera_phone=" + t + "é",
    ):
        assert it("/api/state", Cookie=cookies.encode()).status == 401, cookies


def test_the_phone_hears_of_a_full_disk(it, monkeypatch):
    it("/api/pair", {}); real = library.write
    def full(path, text):
        if "phones" in path: raise OSError(28, "No space left on device")
        real(path, text)
    monkeypatch.setattr(library, "write", full)
    a = it("/api/code", {"code": it.codes[-1]})
    assert a.status == 500 and not a.getheader("Set-Cookie")


NASTY = """$(touch x) `id` "'\\"; rm -rf ~ <img src=x onerror=alert(1)>\n%0d%0a\r\nSet-Cookie: a=b é\u202e"""


def test_a_name_is_only_ever_a_name(it):
    """to the page as JSON, never as HTML or a header; to the menu as the body of a question (test_box); to Kodi not at
    all"""
    t = it.pair()
    it.remote.games.g["name"] = NASTY
    a = it("/api/start", {"kind": "game", "id": "a", "name": "other"}, cookie=t)
    assert a.status == 200 and it.remote.jobs.did == [(NASTY, False, ""), ("/r/Tetris.gb", "gb")]
    a = it("/api/recent", cookie=t)
    assert (
        json.loads(a.text)["recent"][0]["name"] == NASTY
        and a.getheader("Content-Type") == "application/json"
        and "a=b" not in a.getheader("Set-Cookie")
    )
    it.remote.jobs.did.clear()
    it("/api/start", {"kind": "movie", "id": "5", "name": NASTY, "picture": "javascript:/x.png"}, cookie=t)
    assert it.remote.jobs.did[1] == box.film_address(movie=5)
    assert (
        json.loads(it("/api/recent", cookie=t).text)["recent"][0]["picture"] == "https://image.tmdb.org/t/p/w342/x.png"
    )


def test_a_code_the_tv_could_not_show(it, monkeypatch):
    monkeypatch.setattr(it.remote, "show_code", lambda c, title: it.codes.append(c))
    a = it("/api/pair", {})
    assert (
        a.status == 502
        and json.loads(a.text)["by_hand"].endswith("phone_remote code")
        and it("/api/code", {"code": it.codes[-1]}).status == 403
    )


def test_too_many_wrong_codes(it):
    for n in range(2):
        it("/api/pair", {})
        for _ in range(phones.TRIES): assert it("/api/code", {"code": "nope"}).status == 403
    a = it("/api/pair", {}); assert a.status == 429 and b"tomorrow" in a.text


def test_a_forgotten_phone_is_out_at_once(it):
    # another program, as over ssh
    t = it.pair()
    assert it("/api/recent", cookie=t).status == 200
    assert phones.Phones(os.path.dirname(it.remote.phones.path)).forget("all") == 1
    for path in remote.Remote.GET:
        assert it(path, cookie=t).status == 401 and not it(path, cookie=t).getheader("Set-Cookie"), path
    for path in remote.Remote.POST: assert it(path, {}, cookie=t).status == 401, path


@pytest.mark.parametrize("said", ["[1]", '{"a": 1}', '[{"kind": "game"}]', "["])
def test_damaged_recent(it, said):
    t = it.pair()
    with open(it.remote.recent_file, "w") as f: f.write(said)
    assert (
        json.loads(it("/api/recent", cookie=t).text) == {"recent": [], "game": None, "again": []}
        and it("/api/start", {"kind": "game", "id": "a"}, cookie=t).status == 200
        and len(json.loads(it("/api/recent", cookie=t).text)["recent"]) == 1
    )


def test_silent_ones_from_several_addresses_make_room(it, monkeypatch):
    monkeypatch.setattr(remote, "MOST", 6)
    lines = [socket.create_connection(("127.0.0.1", it.port), 5) for _ in range(6)]
    time.sleep(0.4)
    assert len(it.server.open) == 6
    for _ in range(5): assert it("/").status == 200
    for line in lines: line.close()


def test_the_input_of_the_box(it):
    t = it.pair()
    did = it.remote.tv.did
    assert json.loads(it("/api/input", cookie=t).text) == {"input": 1, "found": 2} and json.loads(
        it("/api/input", {"input": 2, "way": 1}, cookie=t).text
    ) == {"ways": 4}
    it("/api/input", {"works": True}, cookie=t)
    it("/api/input", {"works": False}, cookie=t)
    it("/api/key", {"to": "tv", "key": "input"}, cookie=t)
    it("/api/key", {"to": "tv", "key": "hdmi1"}, cookie=t)
    assert did == [(2, 1), True, False, "input", "input"]
    for wish in (
        {},
        {"input": 5},
        {"input": True},
        {"input": "2"},
        {"input": 2, "way": "0"},
        {"input": 2, "way": 9},
        {"works": 1},
        {"input": [2]},
    ):
        assert it("/api/input", wish, cookie=t).status == 400, wish


def test_a_box_without_films(it, monkeypatch):
    t = it.pair()
    it("/api/start", {"kind": "movie", "id": 5, "name": "Dune"}, cookie=t)
    it("/api/start", {"kind": "game", "id": "a"}, cookie=t)
    names = lambda: [r["name"] for r in json.loads(it("/api/recent", cookie=t).text)["recent"]]
    assert names() == ["Tetris", "Dune"] and json.loads(it("/api/state", cookie=t).text)["films"] is True
    it.films = False
    it.remote.jobs.did.clear()
    def asked(w, **_): raise AssertionError("nobody asks TMDb")
    monkeypatch.setattr(library, "find_films", asked)
    assert (
        names() == ["Tetris"]
        and json.loads(it("/api/state", cookie=t).text)["films"] is False
        and json.loads(it("/api/search?in=films&q=dune", cookie=t).text)["groups"] == []
    )
    assert (
        it("/api/start", {"kind": "movie", "id": 5, "name": "Dune"}, cookie=t).status == 400
        and it("/api/key", {"to": "box", "key": "kodi"}, cookie=t).status == 400
        and not it.remote.jobs.did
    )
    it.films = True
    assert names() == ["Tetris", "Dune"]


def test_a_code_without_the_card(monkeypatch):
    did = []
    monkeypatch.setattr(remote, "code_card", lambda c, title: False)
    monkeypatch.setattr(box, "rpc", lambda m, p: did.append((m, p["title"], p["message"], p["displaytime"])) or "OK")
    monkeypatch.setattr(box, "ask_menu", lambda path, body, timeout: did.append((path, body)))
    for place, ok in (("kodi", True), ("menu", True), ("game", False), ("", False)):
        monkeypatch.setattr(box, "look", lambda: box.Place(place))
        assert remote.code_on_tv("123456", "Phone remote") is ok
    assert did == [
        ("GUI.ShowNotification", "Phone remote", "123 456", 180000),
        ("/messagebox", "Phone remote\n\n123 456"),
    ]
    def no(*_): raise OSError()
    monkeypatch.setattr(box, "look", lambda: box.Place("menu"))
    monkeypatch.setattr(box, "ask_menu", no)
    assert not remote.code_on_tv("123456", "x")


def test_the_card_may_use_the_screen(monkeypatch, tmp_path):
    """Batocera 44 lets nobody draw without its key; 42 has none"""
    import plain
    key = tmp_path / "key"; monkeypatch.setattr(plain, "SCREEN_KEY", str(key)); monkeypatch.setattr(os, "environ", {})
    plain.qt.screen(); assert "XAUTHORITY" not in os.environ and os.environ["DISPLAY"] == ":0"
    key.write_text("x"); plain.qt.screen(); assert os.environ["XAUTHORITY"] == str(key)
