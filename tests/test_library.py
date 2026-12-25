import json, os, threading
import pytest
import library, match, phones

SAID = [
    {"id": "g", "name": "Gone", "systemName": "gb", "path": "/r/gone.gb"},
    {
        "id": "a",
        "name": "Tetris",
        "systemName": "gb",
        "path": "/r/Tetris.gb",
        "hidden": "false",
        "favorite": "true",
        "playcount": "3",
    },
    {"id": "b", "name": "Hidden", "systemName": "gb", "path": "/r/b", "hidden": "true"},
    {"id": "c", "name": "Pong", "systemName": "atari2600", "path": "/r/c"},
    {"id": "d", "name": "Kodi", "systemName": "kodi", "path": "/r/k"},
]


def test_games(tmp_path):
    answers = [json.dumps(SAID)]
    def ask(path):
        if not answers: raise OSError()
        return answers.pop()
    g = library.GameList(str(tmp_path), ask, lambda: {"atari2600"}, lambda p: p != "/r/gone.gb")
    assert (
        [x["name"] for x, _ in g.fresh().games] == ["Tetris"]
        and g.by_path("/r/./Tetris.gb")["id"] == "a"
        and g.by_id("a")["plays"] == 3
    )
    # Kodi is open: the list on the disk
    again = library.GameList(str(tmp_path), ask, lambda: set())
    assert [x["name"] for x, _ in again.fresh().games] == ["Tetris"]


def test_picture(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "ROMS", str(tmp_path) + os.sep)
    gb = tmp_path / "gb"
    (gb / "images").mkdir(parents=True)
    (gb / "images" / "t.png").write_bytes(b"x")
    (tmp_path.parent / "secret.png").write_bytes(b"x")
    (gb / "gamelist.xml").write_text(
        "<gameList><game><path>./Tetris.gb</path><image>./images/t.png</image></game><game><path>./Bad.gb</path><image>../../secret.png</image></game><game><path>./No.gb</path><image>./gamelist.xml</image></game></gameList>"
    )
    g = library.GameList(str(tmp_path), lambda p: "[]", set)
    at = lambda n: g.picture({"system": "gb", "path": str(gb / n)})
    assert (
        at("Tetris.gb") == os.path.realpath(gb / "images" / "t.png")
        and at("Bad.gb") is None
        and at("No.gb") is None
        and at("None.gb") is None
        and g.picture({"system": "nes", "path": "/x"}) is None
    )


def test_hidden(tmp_path):
    p = tmp_path / "s.cfg"
    p.write_text('<?xml version="1.0"?><config><string name="HiddenSystems" value="lynx;jaguar" /></config>')
    assert library.hidden_systems(str(p)) == {"lynx", "jaguar"} and library.hidden_systems("/none") == set()


SHOW = {
    "name": "The Bear",
    "poster_path": "/p.jpg",
    "last_episode_to_air": {"season_number": 3, "episode_number": 4},
    "seasons": [
        {"season_number": 0, "episode_count": 5},
        {"season_number": 1, "episode_count": 8},
        {"season_number": 2, "episode_count": 10},
        {"season_number": 3, "episode_count": 10},
        {"season_number": 4, "episode_count": 10},
    ],
}


@pytest.mark.parametrize(
    "half, seen, next_",
    [
        (None, [], (1, 1)),
        (None, [(1, 1), (1, 2)], (1, 3)),
        (None, [(1, 8)], (2, 1)),
        ((2, 5), [(2, 4)], (2, 5)),
        (None, [(3, 4)], (1, 1)),
        (None, [(0, 3)], (1, 1)),
        ((9, 9), [(1, 1)], (1, 2)),
    ],
)
def test_next(half, seen, next_):
    s = library.Show(1, lambda p: SHOW, lambda i: (half, seen))
    assert s.next == next_ and s.seasons == {1: 8, 2: 10, 3: 4}


def test_show_not_on_yet():
    s = library.Show(1, lambda p: {"seasons": [{"season_number": 1, "episode_count": 8}]}, lambda i: (None, []))
    assert s.next is None and not s.seasons


def test_films():
    asked = []
    def ask(path, **more):
        asked.append((path, more["query"]))
        return {
            "results": (
                [
                    {"id": 1, "title": "Dune", "release_date": "2021-09-15", "vote_count": 9, "poster_path": "/d.jpg"},
                    {"id": 2, "title": "X", "release_date": ""},
                    {"title": "no number"},
                ]
                if "movie" in path
                else []
            )
        }

    found = library.find_films(match.Wish("open dune"), ask)
    assert (
        found["movie"][0][1]["id"] == 1
        and found["show"] == []
        and ("search/movie", "open dune") in asked
        and ("search/movie", "dune") in asked
    )
    assert list(library.find_films(match.Wish("dune season 1 episode 2"), ask)) == ["show"] and list(
        library.find_films(match.Wish("the truman show"), ask)
    ) == ["movie", "show"]
    def no(path, **more): raise library.NoFilms()
    with pytest.raises(library.NoFilms): library.find_films(match.Wish("dune"), no)


# ---- phones

ME = "192.168.1.20"

@pytest.fixture
def p(tmp_path): return phones.Phones(str(tmp_path), str(tmp_path / "code"))


def test_let_in(p):
    code = p.new_code(ME)
    token = p.let_in(code, "Android Chrome", ME)
    assert token and p.known(token) == "Android Chrome" and p.let_in(code, "again", ME) is None
    with open(p.path) as f: assert token not in f.read()
    assert p.known("x") is None and p.known("") is None and p.known(token + "x") is None
    assert p.forget("Android Chrome") == 1 and p.known(token) is None


def test_five_tries(p):
    code = p.new_code(ME); wrong = "%06d" % ((int(code) + 1) % 10 ** 6)
    for _ in range(4): assert p.let_in(wrong, "x", ME) is None and p.waits(ME)
    assert p.let_in(wrong, "x", ME) is None and not p.waits(ME)
    assert p.let_in(code, "x", ME) is None


def test_code_ends(p, monkeypatch):
    assert not p.waits(ME)
    code = p.new_code(ME)
    real = phones.time.time
    monkeypatch.setattr(phones.time, "time", lambda: real() + phones.LASTS + 1)
    assert p.let_in(code, "x", ME) is None and not p.waits(ME)


def test_not_too_often(p):
    assert (
        all(p.new_code(ME) for _ in range(phones.OFTEN))
        and p.new_code(ME) is None
        and p.box_code()
        and p.new_code("192.168.1.9")
    )


def wrong_one(code): return "%06d" % ((int(code) + 1) % 10 ** 6)


def test_guesses_at_the_same_time_are_counted_too(p, monkeypatch):
    code, looked, real = p.new_code(ME), [], phones.hmac.compare_digest
    monkeypatch.setattr(phones.hmac, "compare_digest", lambda a, b: looked.append(1) or real(a, b))
    many = [threading.Thread(target=p.let_in, args=(wrong_one(code), "x", ME)) for _ in range(40)]
    for one in many: one.start()
    for one in many: one.join()
    assert len(looked) == phones.TRIES and p.let_in(code, "x", ME) is None


def test_the_clock_of_the_box_does_not_give_more_codes(p, monkeypatch):
    real = phones.time.time
    for n in range(phones.OFTEN):
        monkeypatch.setattr(phones.time, "time", lambda: real() + n * 9999)
        assert p.new_code(ME)
    assert p.new_code(ME) is None


def test_a_wrong_code_that_cannot_be_written_down_ends_it(p, monkeypatch):
    code = p.new_code(ME); real = library.write
    def full(path, text): raise OSError(28, "No space left on device")
    monkeypatch.setattr(library, "write", full); assert p.let_in(wrong_one(code), "x", ME) is None
    monkeypatch.setattr(library, "write", real); assert p.let_in(code, "x", ME) is None


def test_a_code_that_nobody_saw(p):
    code = p.new_code(ME)
    p.take_back("other")
    assert os.path.exists(p.code_file)
    p.take_back(code)
    assert p.let_in(code, "x", ME) is None


def test_a_year_from_the_last_use(p, monkeypatch):
    real, on = phones.time.time, [0]
    monkeypatch.setattr(phones.time, "time", lambda: real() + on[0])
    token, other = p.let_in(p.new_code(ME), "a", ME), p.let_in(p.new_code(ME), "b", ME)
    # a copy of a pass that nobody uses
    on[0] = 300 * phones.DAY
    p.used(token)
    on[0] = 600 * phones.DAY
    assert p.known(token) == "a" and p.known(other) is None
    on[0] = 700 * phones.DAY; assert p.known(token) is None
    # the clock was wrong: nothing was lost
    on[0] = 10 * phones.DAY; assert p.known(token) == "a"
    assert p.forget("a") == 1; p.used(token); assert p.known(token) is None and list(p.all().values())[0]["name"] == "b"


@pytest.mark.parametrize("said", ["", "[]", "1", "null", '{"a', "[" * 5000, '[{"id": 1}]', "[1]", "\x00\xff"])
def test_damaged_files(tmp_path, said):
    for name in ("phones.json", "used.json", "games.json", "code"):
        (tmp_path / name).write_text(said, encoding="latin-1")
    p = phones.Phones(str(tmp_path), str(tmp_path / "code"))
    assert (
        p.known("x") is None
        and p.let_in("123456", "x", ME) is None
        and p.known(p.let_in(p.new_code(ME), "x", ME)) == "x"
    )
    g = library.GameList(str(tmp_path), lambda path: json.dumps(SAID), set, lambda path: True)
    assert not g.games.games and g.fresh().games


@pytest.mark.parametrize("wrong", [0, 1577836800])
def test_a_box_that_starts_with_the_wrong_clock_locks_nobody_out(p, monkeypatch, wrong):
    """an empty battery: 1970 or 2020 until the network is there"""
    now = [phones.BUILT + 500 * phones.DAY]
    monkeypatch.setattr(phones.time, "time", lambda: now[0])
    monkeypatch.setattr(
        phones.time, "strftime", lambda how: "1970-01-01 00:05" if now[0] < phones.BUILT else "2028-05-01 12:00"
    )
    old = p.let_in(p.new_code(ME), "old", ME)
    p.used(old)
    right = now[0]
    now[0] = wrong + 300
    assert p.known(old)
    p.used(old)
    new = p.let_in(p.new_code(ME), "new", ME)
    p.used(new)
    assert p.known(new)
    now[0] = right + 60
    assert p.known(old) == "old" and p.known(new) == "new"
    p.used(new)
    now[0] += 366 * phones.DAY
    assert p.known(old) is None and p.known(new) is None


def test_are_there_films(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(library, "FEN", str(tmp_path) + os.sep); assert library.tmdb_key() == ""
    def base(*rows):
        import contextlib, sqlite3

        with contextlib.closing(sqlite3.connect(tmp_path / "settings.db")) as b:
            b.execute("DROP TABLE IF EXISTS settings")
            b.execute("CREATE TABLE settings (setting_id, setting_value)")
            b.executemany("INSERT INTO settings VALUES (?, ?)", rows)
            b.commit()
    base()
    assert library.tmdb_key() == ""
    base(("tmdb_api", ""))
    assert library.tmdb_key() == ""
    base(("tmdb_api", "empty_setting"))
    assert library.tmdb_key() == ""
    # one line, however often it is asked
    here = [False]
    films = library.Films(lambda: here[0])
    assert films() is False and films() is False
    assert capsys.readouterr().out.count("films: off") == 1
    here[0] = True
    films.at = -99
    assert films() is False
    base(("tmdb_api", "k"))
    films.at = -99
    assert films() is True and capsys.readouterr().out == "films: on\n"
    # cannot be read just now: nothing changes
    (tmp_path / "settings.db").write_bytes(b"x" * 4096); films.at = -99; assert films() is True
    assert library.Films(lambda: True)() is True and not capsys.readouterr().out
