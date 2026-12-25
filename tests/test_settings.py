"""forest.json: what counts, what is written down, what nobody may lose, and a box that had the remote before"""
import json, os, subprocess, sys, time
import pytest
import accent, box, home, jobs, library, match, phones, remote, settings as s, tv
from test_server import it  # noqa: F401

# every project of Forest has the same file
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json"), encoding="utf-8") as f:
    SHARED = json.load(f)


def put(file, text): file.unlink(missing_ok=True) if text is None else file.write_text(text, encoding="utf-8")
def said(file): return json.loads(file.read_text(encoding="utf-8"))
def chosen(file, **more): file.write_text(json.dumps({"remote": more}))


# ---- the file

def test_as_every_project_reads_and_writes_it(forest):
    for case in SHARED["read"]:
        put(forest, case["file"])
        assert {n: s.get(n) for n in case["want"]} == case["want"], case["file"]
    for case in SHARED["write"]:
        put(forest, case["file"])
        s.put(*case["set"])
        assert said(forest) == case["want"], case["file"]
    assert sorted(set(os.listdir(forest.parent)) - {"forest.json.lock"}) == ["forest.json", "forest.json.damaged"]


OTHER = "import sys; sys.path.insert(0, sys.argv[1]); import accent, settings; accent.FILE = sys.argv[2]\n"
def other(forest, code):
    return subprocess.Popen(
        [sys.executable, "-c", OTHER + code, os.path.dirname(accent.__file__), str(forest)], stdout=subprocess.PIPE
    )


@pytest.mark.skipif(not accent.fcntl, reason="Windows has no such lock")
def test_programs_that_write_at_the_same_moment(forest):
    s.put("ready", 9)
    place = os.stat(str(forest) + ".lock").st_ino
    them = [
        other(forest, "for n in range(1, 81): settings.put(%r, n); assert settings.get(%r) == n" % (name, name))
        for name in ("ready", "phone_days")
    ]
    for n in range(1025, 1105): s.put("port", n); assert s.get("port") == n
    assert (
        [p.wait(30) for p in them] == [0, 0]
        and said(forest) == {"remote": {"ready": 80, "phone_days": 80, "port": 1104}}
        and os.stat(str(forest) + ".lock").st_ino == place
    )


@pytest.mark.skipif(not accent.fcntl, reason="Windows has no such lock")
def test_one_that_never_lets_go(forest, monkeypatch):
    monkeypatch.setattr(accent, "TURN", 0.5)
    p = other(forest, "import time\nwith accent.alone(): print(flush=True); time.sleep(30)")
    p.stdout.readline()
    try: began = time.monotonic(); s.put("ready", 9); assert .4 < time.monotonic() - began < 3 and s.get("ready") == 9
    finally: p.kill(); p.wait()
    began = time.monotonic(); s.put("ready", 8); assert time.monotonic() - began < .4          # whoever ends lets go


def test_a_comma_too_many_loses_nothing(forest):
    bad = '{"accent": "blue", "kodi": {"a": 1},}'
    forest.write_text(bad)
    s.put("ready", 9)
    assert said(forest) == {"remote": {"ready": 9}} and (forest.parent / "forest.json.damaged").read_text() == bad
    # a good file is not copied over it
    s.put("ready", 8); assert (forest.parent / "forest.json.damaged").read_text() == bad


def test_every_setting(forest):
    for name, one in s.ALL.items():
        # what is shown can be typed
        assert s.sense(name, one.default) == one.default == s.meant(name, s.shown(one.default)) and one.about, name
        if one.shared: continue
        if one.part == s.GAMES:
            forest.write_text('{"games": {"night": "22-6"}}')
            s.put(name, one.of[-1] if one.of else not one.default)
            assert list(said(forest)) == ["games"] and s.get(name) != one.default
            s.put(name, one.default)
            assert said(forest) == {"games": {"night": "22-6"}}
            continue
        other = (
            not one.default
            if isinstance(one.default, bool)
            else one.default + 1 if isinstance(one.default, int) else one.of[-1] if one.of else "x"
        )
        forest.write_text('{"accent": "blue", "kodi": {"a": 1}, "remote": {"later": 5}}')
        s.put(name, other)
        assert s.get(name) == other and said(forest) == {
            "accent": "blue",
            "kodi": {"a": 1},
            "remote": {"later": 5, name: other},
        }, name
        s.put(name, one.default)
        assert s.get(name) == one.default and said(forest) == {
            "accent": "blue",
            "kodi": {"a": 1},
            "remote": {"later": 5},
        }
        for bad in (None, {}, [1], "", 1e9, 1e999, -1, 10 ** 30, "\n"):
            if name == "name" and bad in (-1, 10 ** 30): continue          # a box may be called that
            chosen(forest, **{name: bad}); assert s.get(name) == one.default, (name, bad)
    for wrong in ('{"remote": 3}', '{"remote": null}', "[" * 9000, "\x00"):
        forest.write_text(wrong)
        assert s.get("port") == 8096


def test_the_command(forest, capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(remote, "STATE", str(tmp_path / "none"))
    run = lambda *a: (remote.main(list(a)), "".join(capsys.readouterr()))
    out = run("settings")[1]; assert all(n in out for n in s.ALL) and "accent" in out and "*" not in out
    assert (
        run("set", "name", "Living", "room")[0] == 0
        and run("set", "recent_own", "yes")[0] == 0
        and run("set", "tv", "None")[0] == 0
        and said(forest) == {"remote": {"name": "Living room", "recent_own": True, "tv": "none"}}
    )
    assert "Living room *" in run("settings")[1] and "restart phone_remote" in run("set", "port", "8097")[1]
    run("set", "port", "default")
    run("set", "clock", "24")
    run("set", "accent", "blue")
    assert said(forest) == {
        "clock": "24",
        "accent": "blue",
        "remote": {"name": "Living room", "recent_own": True, "tv": "none"},
    }
    for wrong in (
        ("port", "80"),
        ("port", "²"),
        ("port", "--5"),
        ("tv", "yes"),
        ("nothing", "x"),
        ("accent", "grene"),
        ("films", "2"),
        ("name", " "),
    ):
        code, out = run("set", *wrong)
        assert code == 1 and out, wrong
    assert run("set", "port")[0] == 2
    run("set", "all", "default")
    assert said(forest) == {"clock": "24", "accent": "blue"}
    monkeypatch.setattr(accent, "FILE", str(tmp_path / "no" / "x")); assert run("set", "tv", "none")[0] == 1


# ---- a box that had the remote before

@pytest.fixture
def before(tmp_path, monkeypatch):
    """the state of an installation from before, whose phone is let in"""
    (tmp_path / "box.json").write_text('{"id": "0123456789abcdef"}')
    monkeypatch.setattr(home, "host", lambda: "BATOCERA")
    return tmp_path


def page(folder):
    r = remote.Remote(
        str(folder), games=object(), phones_=object(), show_code=lambda *_: True, tv_=object(), films=lambda: True
    )
    return r.home.said(), r.home.port, s.for_page(home.host()), s.css()


def test_the_box_there_is_goes_on_as_it_was(before, forest):
    forest.write_text('{"accent": "teal"}'); now = page(before)
    assert (
        now
        == (
            {"remote": "batoceraphone", "id": "0123456789abcdef", "name": "Batocera remote"},
            8096,
            'const BOX = {"name": "Batocera remote", "volume": "tv", "vibrate": true, "motion": "full"};\n',
            "",
        )
        and said(forest) == {"accent": "teal", "remote": {"name": "Batocera remote"}}
        and page(before) == now
    )


def test_once_and_never_again(before, forest, monkeypatch):
    monkeypatch.setattr(home, "host", lambda: "DEN"); page(before); assert s.name("DEN") == "Batocera remote"
    s.put("name", "auto"); page(before); assert s.name("DEN") == "DEN" and not said(forest)


def test_one_from_before_the_box_had_a_number(tmp_path, forest):
    (tmp_path / "phones.json").write_text("{}")
    assert page(tmp_path)[0]["name"] == "Batocera remote"


def test_a_new_box_whose_number_was_lost(tmp_path, forest):
    (tmp_path / "phones.json").write_text("{}")
    (tmp_path / "box.json").write_text("{")
    assert page(tmp_path)[0]["name"] == "Batocera remote" == page(tmp_path)[0]["name"]


def test_a_new_box(tmp_path, forest, monkeypatch):
    for _ in range(2): assert page(tmp_path)[0]["name"] == "Batocera remote" and not forest.exists()
    # somebody has given it a name
    monkeypatch.setattr(home, "host", lambda: "DEN"); assert page(tmp_path)[0]["name"] == "DEN"


def test_name_and_port_move_over(before, forest):
    old = before / "settings.json"
    old.write_text('{"name": "Living room", "port": 8097}')
    now = page(before)
    assert (
        now[0]["name"] == "Living room"
        and now[1] == 8097
        and said(forest) == {"remote": {"name": "Living room", "port": 8097}}
        and not old.exists()
        and page(before) == now
    )


def test_what_is_in_the_new_file_already_counts(before, forest):
    (before / "settings.json").write_text('{"port": 8097, "name": 7}')
    chosen(forest, port=9000)
    assert page(before)[1] == 9000 and said(forest) == {"remote": {"port": 9000, "name": "7"}}


def test_a_full_disk_keeps_the_old_port(before, forest, monkeypatch):
    old = before / "settings.json"
    old.write_text('{"port": 8097}')
    monkeypatch.setattr(s, "BEFORE", str(old))
    real = accent.write
    def full(_): raise OSError(28, "No space left on device")
    monkeypatch.setattr(accent, "write", full)
    assert (
        page(before)[:2] == ({"remote": "batoceraphone", "id": "0123456789abcdef", "name": "Batocera remote"}, 8097)
        and old.exists()
    )
    monkeypatch.setattr(accent, "write", real)
    assert (
        page(before)[1] == 8097 and not old.exists() and said(forest) == {"remote": {"name": "Batocera remote", "port": 8097}}
    )


def test_the_phone_there_is_needs_no_new_code(it, forest):
    t = it.pair()
    a = it("/api/recent", cookie=t)
    assert a.status == 200 and "Max-Age=31536000;" in a.getheader("Set-Cookie")


# ---- what each one does

def test_the_name_on_the_page(it, forest):
    a = it("/").text
    assert (
        a.count(b"Batocera remote") == 3
        and b">Batocera</button>" in a
        and json.loads(it("/manifest.json").text)["name"] == "Batocera remote"
    )
    # the page as it was before there was a choice
    chosen(forest, name="Living room")
    a = it("/").text
    assert a.count(b"Living room") == 4 and b"Batocera" not in a and b"Batocera" not in it("/manifest.json").text
    chosen(forest, name='<b> & "DEN"')
    a = it("/").text
    assert b"Batocera" not in a and a.count(b"&lt;b&gt; &amp; &quot;DEN&quot;") == 4
    assert (
        json.loads(it("/manifest.json").text)["short_name"] == '<b> & "DEN"'
        and b'"<b> & \\"DEN\\""' in it("/words.js").text
    )
    chosen(forest, name="My Batocera remote \\1")
    a = it("/").text
    assert a.count(b"My Batocera remote \\1") == 4 and b"My My" not in a


def test_a_name_that_a_certificate_has_no_room_for(forest, tmp_path):
    x509 = pytest.importorskip("cryptography.x509")
    chosen(forest, name="テ" * 40)
    tv.make_pass(str(tmp_path / "tv.pem"))
    got = x509.load_pem_x509_certificate((tmp_path / "tv.pem").read_bytes()).subject.rfc4514_string()
    assert got == "CN=" + "テ" * 21


def test_the_language(it, forest):
    lang = lambda **more: json.loads(it("/words.js", **more).text.split(b"\n")[0][len(b"const WORDS = "):-1])["lang"]
    assert lang(Accept_Language="fr") == "fr" and lang() == "en"
    forest.write_text('{"language": "de_AT"}')
    assert lang(Accept_Language="fr") == "de"
    it("/api/pair", {})
    assert it.titles == ["Handy-Fernbedienung"]
    for other in ("auto", "pt", "../en", "deutsch"):
        forest.write_text(json.dumps({"language": other}))
        assert lang(Accept_Language="fr") == "fr", other


def test_the_size_of_the_letters(it, forest):
    assert b"--letters" not in it("/theme.css").text
    chosen(forest, text_size=125)
    assert b"--letters: 1.25;" in it("/theme.css").text


def test_what_play_does_with_the_tv(it, forest, monkeypatch):
    t = it.pair()
    did = []
    monkeypatch.setattr(it.remote.jobs, "start", lambda *a, beside=None, **k: did.append(beside is not None))
    state = lambda: json.loads(it("/api/state", cookie=t).text)["tv"]
    play = lambda: (
        it("/api/start", {"kind": "game", "id": "a"}, cookie=t),
        it("/api/key", {"to": "box", "key": "menu_open"}, cookie=t),
    )
    play()
    assert did == [True, True] and state()["paired"]
    did.clear()
    chosen(forest, tv="remote")
    play()
    assert did == [False, False] and state()["paired"]
    did.clear()
    chosen(forest, tv="none")
    monkeypatch.setattr(it.remote.tv, "look", lambda *_: 1 / 0)
    play()
    assert (
        did == [False, False]
        and state() == {"paired": False, "near": False}
        and it("/api/recent", cookie=t).status == 200
    )


def test_the_steps_of_the_volume(it, forest, monkeypatch):
    t = it.pair()
    did = []
    monkeypatch.setattr(box, "volume", lambda by, kind: did.append(by))
    monkeypatch.setattr(box, "look", lambda: box.Place("menu"))
    for what in ("louder", "quieter"): it("/api/control", {"what": what}, cookie=t)
    chosen(forest, volume_step=2); it("/api/control", {"what": "quieter"}, cookie=t); assert did == [5, -5, -2]


def names(it, t): return [r["name"] for r in json.loads(it("/api/recent", cookie=t).text)["recent"]]


def test_recent_for_all_or_for_each(it, forest):
    a, b = it.pair(), it.pair()
    film = lambda n, t: it("/api/start", {"kind": "movie", "id": n, "name": str(n), "phone": "x"}, cookie=t)
    for n in range(10): film(n, a)
    film(3, b)
    assert names(it, a) == names(it, b) == list("39876542")
    rows = json.loads(it("/api/recent", cookie=a).text)["recent"]
    assert set(rows[0]) == {"kind", "id", "name", "under", "picture"}
    chosen(forest, recent_own=True)
    assert names(it, b) == ["3"] and names(it, a) == list("9876542")
    film(9, b)
    film(1, a)
    assert names(it, b) == ["9", "3"] and names(it, a) == list("19876542")
    chosen(forest)
    assert names(it, a) == names(it, b) == list("19387654")
    chosen(forest, recent=2)
    assert names(it, a) == list("19")
    chosen(forest, recent=0)
    assert names(it, a) == [] and not os.path.exists(it.remote.recent_file)
    film(5, a)
    assert not os.path.exists(it.remote.recent_file) and names(it, a) == []


def test_the_list_from_before_stays(it, forest):
    t = it.pair()
    old = [
        {"kind": "game", "id": "a", "name": "Tetris", "under": "Game Boy", "picture": ""},
        {"kind": "movie", "id": 5, "name": "Dune", "under": "", "picture": ""},
        {"kind": "movie", "id": [5], "name": "x", "under": "", "picture": ""},
    ]
    library.write(it.remote.recent_file, json.dumps(old))
    assert json.loads(it("/api/recent", cookie=t).text)["recent"] == old[:2]


def test_a_game_to_try():
    g = lambda name, system="snes", **more: {"id": name, "name": name, "system": system, "path": "/" + name, **more}
    it = library.GameList.__new__(library.GameList)
    for games, want in (
        ([], None),
        ([g("Tetris", "gb"), g("Zelda", favorite=True)], None),
        ([g("Super Metroid"), g("F-Zero"), g("ゼルダ")], "F-Zero"),
        ([g("A"), g("Zelda", plays=3)], "Zelda"),
        ([g("A", plays=9), g("Chrono Trigger", favorite=True)], "Chrono Trigger"),
    ):
        it.games = match.Games(games)
        assert it.example() == want
    it.games = match.Games([g("Secret", plays=9, favorite=True), g("Zoop")])
    assert it.example() == "Secret" and it.example(secret=True) == "Zoop"


def test_how_long_ready_waits(forest, monkeypatch):
    j = jobs.Jobs()
    chosen(forest, ready=7)
    waited = []
    monkeypatch.setattr(jobs.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(j, "now", lambda: {"key": ""})

    class Over(Exception): pass
    def there(over):
        waited.append((over(), monkeypatch.setattr(jobs.time, "monotonic", lambda: 100.0 + 7 * 60 + 1), over()))
        return False

    j.box = type("B", (), {"someone_there": staticmethod(there), "Over": Over})
    with pytest.raises(Over): j._wait({}, jobs.threading.Event())
    assert waited == [(False, None, True)]


def test_how_long_a_phone_stays(tmp_path, forest, monkeypatch):
    p = phones.Phones(str(tmp_path), str(tmp_path / "code"))
    real, on = phones.time.time, [0]
    monkeypatch.setattr(phones.time, "time", lambda: real() + on[0])
    chosen(forest, phone_days=1)
    token = p.let_in(p.new_code("a"), "a", "a")
    p.used(token)
    # whoever uses it every day stays
    for _ in range(6): on[0] += 20 * 3600; assert p.known(token); p.used(token)
    on[0] += 25 * 3600; assert not p.known(token); chosen(forest); assert p.known(token)


def test_a_page_that_stays_open_is_used_too(it, forest, monkeypatch):
    t = it.pair()
    real, on = phones.time.time, [0]
    monkeypatch.setattr(phones.time, "time", lambda: real() + on[0])
    chosen(forest, phone_days=2)
    for _ in range(9):
        on[0] += 12 * 3600
        a = it("/api/state", cookie=t)
        assert a.status == 200 and a.getheader("Set-Cookie") and not it("/api/state", cookie=t).getheader("Set-Cookie")


def test_without_films_kodi_still_opens(it, forest, monkeypatch):
    t = it.pair()
    it.films = False
    monkeypatch.setattr(box, "kodi_here", lambda: True)
    assert (
        json.loads(it("/api/state", cookie=t).text)["kodi"] is True
        and it("/api/key", {"to": "box", "key": "kodi"}, cookie=t).status == 200
        and "to kodi" in it.remote.jobs.did
    )
    films = library.Films(lambda: True, lambda: "key")
    assert films()
    chosen(forest, films=False)
    assert not films()
    chosen(forest)
    assert films()
    monkeypatch.setattr(box, "rpc", lambda method, params=None: "pong" if method == "JSONRPC.Ping" else {})
    monkeypatch.setattr(box, "has", lambda name: False)
    assert box.kodi_ready()
    monkeypatch.setattr(box, "has", lambda name: True)
    assert not box.kodi_ready()
