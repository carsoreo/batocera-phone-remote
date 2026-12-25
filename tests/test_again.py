"""where somebody left off, and the filters: what the menu, Fen Light's files and TMDb say, and what is made of it"""
import contextlib, json, sqlite3, time
import pytest
import box, known, library, remote
from test_server import it  # noqa: F401
from test_box import World

META = {
    "movie": {
        5: {"duration": 6000, "year": "1999", "poster": "https://image.tmdb.org/t/p/w780/five.jpg"},
        6: {"duration": 480, "year": "2008", "poster": ""},
        7: {"duration": 9000, "year": 2001, "poster": None},
    },
    "tvshow": {50: {"duration": 1440, "year": "2012", "poster": "/s.jpg"}, 51: {"duration": 0}},
}


@pytest.fixture
def fen(tmp_path, monkeypatch):
    """Fen Light's files. fen(progress, watched) fills them; the rows are (type, number, season, episode, percent, when,
    title) and (type, number, season, episode, when)"""
    monkeypatch.setattr(library, "FEN", str(tmp_path) + "/")
    def fill(progress=(), watched=(), trakt="1"):
        for name in ("settings.db", "metacache.db", "watched.db", "traktcache.db"):
            (tmp_path / name).unlink(missing_ok=True)
        with contextlib.closing(sqlite3.connect(tmp_path / "settings.db")) as b:
            b.execute("CREATE TABLE settings (setting_id, setting_value)")
            b.execute("INSERT INTO settings VALUES ('watched_indicators', ?)", (trakt,))
            b.commit()
        with contextlib.closing(sqlite3.connect(tmp_path / "metacache.db")) as b:
            b.execute("CREATE TABLE metadata (db_type, tmdb_id, meta)")
            b.executemany(
                "INSERT INTO metadata VALUES (?, ?, ?)",
                [(kind, str(i), repr(m)) for kind, all_ in META.items() for i, m in all_.items()]
                + [("movie", "8", "{'title': "), ("movie", "9", "[1]")],
            )
            b.commit()
        with contextlib.closing(sqlite3.connect(tmp_path / ("traktcache.db" if trakt == "1" else "watched.db"))) as b:
            b.execute(
                "CREATE TABLE progress (db_type, media_id, season, episode, resume_point, curr_time, last_played, "
                "resume_id, title)"
            )
            b.execute("CREATE TABLE watched (db_type, media_id, season, episode, last_played, title)")
            b.executemany("INSERT INTO progress VALUES (?, ?, ?, ?, ?, '0', ?, 1, ?)", progress)
            b.executemany("INSERT INTO watched VALUES (?, ?, ?, ?, ?, '')", watched)
            b.commit()
    fill(); return fill


def day(n): return "2026-12-%02dT10:00:00.000Z" % n


# ---- films

def test_what_was_stopped_half_way(fen):
    for trakt in "10":
        fen(
            [
                ("movie", "5", "", "", "45.7", day(3), "Five"),
                ("episode", "50", 5, 14, "30", day(1), "Jo"),
                ("episode", "50", 5, 15, "20.4", day(9), "Jo"),
                ("episode", "51", 1, 2, "28.8", day(2), "Fam"),
            ],
            trakt=trakt,
        )
        rows = known.half_way(8)
        assert [r.pop("when") for r in rows] == [known.moment(day(n)) for n in (9, 3, 2)] and rows == [
            {
                "kind": "show",
                "id": 50,
                "name": "Jo",
                "under": "2012",
                "picture": "/s.jpg",
                "at": 20,
                "season": 5,
                "episode": 15,
            },
            {
                "kind": "movie",
                "id": 5,
                "name": "Five",
                "under": "1999",
                "picture": "https://image.tmdb.org/t/p/w780/five.jpg",
                "at": 46,
            },
            {"kind": "show", "id": 51, "name": "Fam", "under": "", "picture": "", "at": 29, "season": 1, "episode": 2},
        ]
        assert len(known.half_way(1)) == 1


def test_a_look_or_a_test_is_none(fen):
    """eight minutes of film, 13 percent of it: a minute"""
    fen(
        [
            ("movie", "6", "", "", "13.4", day(9), "Clip"),
            ("movie", "5", "", "", "1.9", day(8), "Five"),
            ("movie", "7", "", "", "97", day(7), "Seven"),
            ("episode", "50", 5, 15, "7", day(6), "Jo"),
            ("episode", "51", 1, 2, "7", day(6), "no length known"),
            ("movie", "x", "", "", "50", day(4), "X"),
            ("movie", "8", "", "", "?", day(3), "Eight"),
            ("movie", "11", "", "", "50", day(3), None),
        ]
    )
    assert known.half_way(8) == []


def test_a_look_does_not_hide_what_was_half_way(fen):
    for look in ("2", "7"):
        fen([("episode", "50", 1, 1, look, day(9), "Jo"), ("episode", "50", 5, 14, "60", day(5), "Jo")])
        assert [r["episode"] for r in known.half_way(8)] == [14]
    # to the end of a later one
    fen([("episode", "50", 5, 15, "97", day(9), "Jo"), ("episode", "50", 5, 14, "60", day(5), "Jo")])
    assert known.half_way(8) == []


def test_a_file_that_somebody_writes_to_holds_nobody_up(fen, tmp_path):
    fen([("movie", "5", "", "", "40", day(3), "Five")])
    for name, want in (("settings.db", 0), ("traktcache.db", 0), ("metacache.db", 1)):
        with contextlib.closing(sqlite3.connect(tmp_path / name, isolation_level=None)) as b:
            b.execute("BEGIN EXCLUSIVE")
            began = time.monotonic()
            assert len(known.half_way(8)) == want and time.monotonic() - began < 1.2, name


def test_moments():
    assert (
        known.moment("1970-01-02T00:00:00.000Z") == 86400
        and known.moment(time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(1.7e9))) == 1.7e9
        and [known.moment(t) for t in (None, "", "x", "2026-13-01 00:00:00")] == [0] * 4
    )


def test_what_was_seen_since_is_over(fen):
    rows = [("movie", "5", "", "", "40", day(3), "Five"), ("episode", "50", 5, 15, "40", day(3), "Jo")]
    fen(rows, [("movie", "5", "", "", day(4)), ("episode", "50", 5, 16, day(4))])
    assert known.half_way(8) == []
    # an old one that is watched again
    fen(rows, [("movie", "5", "", "", day(1)), ("episode", "50", 5, 14, day(1))])
    assert [r["name"] for r in known.half_way(8)] == ["Five", "Jo"]


def test_files_that_are_not_there_or_damaged(fen, tmp_path, monkeypatch):
    monkeypatch.setattr(library, "FEN", str(tmp_path) + "/none/")
    assert known.half_way(8) == [] and known.facts("movie", [5]) == {} and not known.there()
    with pytest.raises(sqlite3.Error): known.seen()
    monkeypatch.setattr(library, "FEN", str(tmp_path) + "/")
    fen()
    (tmp_path / "traktcache.db").write_bytes(b"x" * 5000)
    assert known.half_way(8) == []
    fen([("movie", "5", "", "", "40", day(3), "Five")])
    (tmp_path / "metacache.db").write_bytes(b"x" * 5000)
    assert known.half_way(8)[0]["picture"] == ""
    fen()
    assert (
        set(known.facts("movie", [5, 6, 7, 8, 9, 10])) == {5, 6, 7}
        and known.facts("movie", [7])[7] == {"seconds": 9000, "year": "2001", "picture": ""}
        and known.there()
    )


def test_what_was_seen(fen):
    fen(
        [("episode", "52", 1, 1, "9", day(1), "x")],
        [("movie", "5", "", "", day(1)), ("episode", "50", 1, 1, day(1)), ("movie", None, "", "", day(1))],
    )
    assert known.seen() == {"movie": {5}, "show": {50, 52}}


# ---- games


def said(name, plays="0", seconds="0", last="0", **more):
    return {
        "id": name,
        "name": name,
        "systemName": "snes",
        "path": "/" + name,
        "playcount": plays,
        "gametime": seconds,
        "lastplayed": last,
        "favorite": "false",
        "hidden": "false",
        **more,
    }


def games(tmp_path, *rows):
    return library.GameList(str(tmp_path), lambda path: json.dumps(rows), set, lambda path: True)


def test_the_games_played_last(tmp_path):
    g = games(
        tmp_path,
        said("Old", "4", "4000", "20260101T200000"),
        said("New", "1", "600", "20261224T200000"),
        said("Put back", "0", "4000", "20261225T200000"),
        said("Test", "1", "28", "20261225T200000"),
        said("Tests", "6", "303", "20261225T200000"),
        said("Never"),
        said("No date", "3", "900", ""),
        said("Odd", "x", "-5", None),
    )
    assert [r["name"] for r in g.last(8)] == ["New", "Old"] and len(g.last(1)) == 1


def test_a_menu_that_says_nothing_holds_nobody_up(tmp_path):
    g = games(tmp_path, said("A", "2", "600", "20261224T200000"))
    assert g.last(8)
    g.asked = None
    g.ask = lambda path: time.sleep(4) or "[]"
    began = time.monotonic()
    assert [r["name"] for r in g.last(8)] == ["A"] and time.monotonic() - began < 2.2
    began = time.monotonic()
    before = library.threading.active_count()
    # pictures and starts do not wait for the menu, and nobody asks it again meanwhile
    for _ in range(5): assert g.by_id("A") and g.last(8)
    assert time.monotonic() - began < .5 and library.threading.active_count() <= before


def test_a_list_from_before_the_update_does(tmp_path):
    (tmp_path / "games.json").write_text(
        json.dumps([{"id": "a", "name": "A", "system": "gb", "path": "/a", "favorite": False, "plays": 3}])
    )
    g = library.GameList(str(tmp_path), lambda path: 1 / 0 if False else "", set, lambda path: True)
    assert g.last(8) == [] and g.games.look(lambda _: True)[0]["name"] == "A" and library.played(g.games.games[0][0])


def test_what_the_menu_says_of_players():
    of = lambda text: library.GameList.take([said("A", players=text)], set())[0]["players"]
    assert [of(t) for t in ("1", "1-4", "2", "8+", "2-24", None, "", "many", "1 - 6")] == [1, 4, 2, 8, 24, 0, 0, 0, 6]
    assert [
        library.GameList.take([said("A", rating=t)], set())[0]["rating"] for t in ("0.85", "1", "", None, "7", "nan")
    ] == [0.85, 1, 0, 0, 0, 0]


# ---- the page's questions

@pytest.fixture
def home_(it, tmp_path, monkeypatch):
    """a box with games, and Fen Light with something half way; TMDb is a list"""
    g = [
        {
            "id": n.lower(),
            "name": n,
            "system": s,
            "path": "/r/" + n,
            "favorite": f,
            "plays": p,
            "seconds": sec,
            "last": last,
            "players": many,
            "rating": r,
        }
        for n, s, f, p, sec, last, many, r in (
            ("Mario Kart", "n64", False, 5, 5000, "20261224T1", 4, 0.9),
            ("Mario Paint", "snes", False, 0, 0, "", 1, 0.7),
            ("Mario Party", "n64", False, 1, 20, "20261225T1", 4, 0.8),
            ("Bomberman", "snes", True, 0, 0, "", 5, 0.5),
            ("Chess", "snes", False, 0, 0, "", 0, 0),
        )
    ]
    library.write(str(tmp_path / "games.json"), json.dumps(g))
    it.remote.games = library.GameList(str(tmp_path), lambda path: "", set, lambda path: True)
    monkeypatch.setattr(
        known,
        "half_way",
        lambda most: [
            {
                "kind": "movie",
                "id": 5,
                "name": "Five",
                "under": "1999",
                "picture": "https://image.tmdb.org/t/p/w780/five.jpg",
                "at": 46,
                "when": 1000,
            },
            {
                "kind": "show",
                "id": 50,
                "name": "Jo",
                "under": "",
                "picture": "",
                "at": 20,
                "when": it.when,
                "season": 5,
                "episode": 15,
            },
        ][:most],
    )
    monkeypatch.setattr(known, "seen", lambda: {"movie": {11}, "show": {50}})
    monkeypatch.setattr(known, "facts", lambda kind, ids: {10: {"seconds": 5400}} if kind == "movie" else {})
    it.asked, it.when = [], time.time() + 3600
    def tmdb(path, **more):
        it.asked.append((path, more))
        if path.startswith("movie/"): return {"runtime": {11: 95, 12: 150}.get(int(path[6:]), 0)}
        key, date = ("title", "release_date") if "movie" in path else ("name", "first_air_date")
        n = 10 if key == "title" else 50
        return {
            "results": [
                {"id": n, key: "Dune", date: "1984-01-01"},
                {"id": n + 1, key: "Dune", date: "1985-01-01"},
                {"id": n + 2, key: "Dune", date: "2021-01-01"},
                {"id": n + 3, key: "Dune", date: ""},
            ]
        }
    monkeypatch.setattr(library, "ask_tmdb", tmdb)
    monkeypatch.setattr(library.find_films, "__defaults__", (tmdb,))
    it.t = it.pair()
    it.ask = lambda path, **more: json.loads(
        it("/api/%s?%s" % (path, remote.urllib.parse.urlencode(more)), cookie=it.t).text
    )
    it.found = lambda **more: [r["id"] for g in it.ask("search", filter=1, **more)["groups"] for r in g["rows"]]
    return it


def test_the_first_page(home_, forest):
    again = home_.ask("recent")["again"]
    assert (
        [g["label"] for g in again] == ["Continue watching", "Continue playing"]
        and again[0]["rows"][0]
        == {
            "kind": "movie",
            "id": 5,
            "name": "Five",
            "under": "1999",
            "picture": "https://image.tmdb.org/t/p/w342/five.jpg",
            "at": 46,
        }
        and [r["name"] for r in again[1]["rows"]] == ["Mario Kart"]
    )
    assert (
        json.loads(home_("/api/recent", cookie=home_.t, Accept_Language="de").text)["again"][0]["label"]
        == "Weiterschauen"
    )
    for off in ({"continue": False}, {"recent": 0}):
        forest.write_text(json.dumps({"remote": off}))
        assert home_.ask("recent")["again"] == []
    forest.write_text('{"remote": {"recent": 1}}')
    assert [len(g["rows"]) for g in home_.ask("recent")["again"]] == [1, 1]
    forest.unlink()
    home_.films = False
    assert [g["label"] for g in home_.ask("recent")["again"]] == ["Continue playing"]


def test_each_phone_its_own(home_, forest):
    """what was watched at the TV, or started by somebody else, is shown to nobody then"""
    forest.write_text('{"remote": {"recent_own": true}}')
    assert home_.ask("recent")["again"] == []
    home_("/api/start", {"kind": "show", "id": 50, "season": 5, "episode": 14, "name": "Jo"}, cookie=home_.t)
    home_("/api/start", {"kind": "game", "id": "mario party"}, cookie=home_.t)
    # started here an hour ago, and by itself at the next episode
    assert [[r["name"] for r in g["rows"]] for g in home_.ask("recent")["again"]] == [["Jo"]]
    # days later somebody else went on with it
    home_.when += 2 * 86400; assert home_.ask("recent")["again"] == []; home_.when -= 2 * 86400
    home_.remote.games.games.by_id["mario party"].update(seconds=900, last=time.strftime("%Y%m%dT%H%M%S"))
    assert home_.ask("recent")["again"][1]["rows"][0]["name"] == "Mario Party"
    home_.remote.games.games.by_id["mario party"].update(last="20200101T100000")
    assert len(home_.ask("recent")["again"]) == 1
    assert home_.ask("filters")["played"] is home_.ask("filters")["watched"] is False and home_.found(
        **{"in": "games", "never": 1}
    ) == home_.found(**{"in": "games"})
    home_.t = home_.pair()
    assert home_.ask("recent")["again"] == []


def test_going_on_where_it_was(home_, monkeypatch):
    did = []
    monkeypatch.setattr(
        home_.remote.jobs,
        "start",
        lambda name, work, *a, **k: work(type("B", (), {"start_film": lambda s, *a, **k: did.append((a, k))})()),
    )
    wish = {"kind": "movie", "id": 5, "name": "Five", "at": 46}
    for more, want in (({"resume": True}, {"resume": True}), ({}, {}), ({"resume": "yes"}, {})):
        did.clear()
        home_("/api/start", {**wish, **more}, cookie=home_.t)
        assert did == [((box.film_address(movie=5), "Five", 5), want)]
    assert set(home_.ask("recent")["recent"][0]) == {"kind", "id", "name", "under", "picture"}


def test_filters_for_games(home_):
    f = lambda **more: home_.found(**{"in": "games", **more})
    assert (
        f() == ["bomberman", "mario kart", "mario party", "mario paint", "chess"]
        and f(players=4) == ["bomberman", "mario kart", "mario party"]
        and f(players=5) == ["bomberman"]
        and f(system="snes", never=1) == ["bomberman", "mario paint", "chess"]
    )
    assert (
        f(never=1) == ["bomberman", "mario party", "mario paint", "chess"]
        and f(q="mario", players=2) == ["mario kart", "mario party"]
        and f(q="mario kart", never=1) == ["mario party", "mario paint"][: len(f(q="mario kart", never=1))]
        and f(system="../x") == []
        and f(players="x") == f()
        and f(q="the bear season 1 episode 2") == []
        and f(q="ポケモン") == []
    )


def test_filters_for_films(home_):
    f = lambda **more: home_.found(**{"in": "films", **more})
    assert (
        f(q="dune", kind="movie", decade=1980) == [10, 11]
        and f(q="dune", kind="movie", decade=1980, never=1) == [10]
        and f(q="dune", kind="movie", short=1) == [10, 11]
        and f(q="dune", kind="show", never=1, short=1)[0] == 51
        and 50 not in f(q="dune", kind="show", never=1)
    )
    # Fen Light knew the first one
    assert (
        {m.get("page") for p, m in home_.asked if p == "search/movie"} == {1, 2, 3}
        and ("movie/10", {}) not in home_.asked
        and ("movie/12", {}) in home_.asked
    )
    home_.asked.clear()
    assert f(kind="movie", decade=1980, short=1, never=1) == [10]
    path, more = home_.asked[0]
    assert (
        path == "discover/movie"
        and more["with_runtime.lte"] == 99
        and more["primary_release_date.gte"] == "1980-01-01"
        and more["primary_release_date.lte"] == "1989-12-31"
        and more["include_adult"] == "false"
        and {m["page"] for _, m in home_.asked} == {1, 2, 3, 4, 5}
    )
    home_.asked.clear()
    f(kind="show")
    path, more = home_.asked[0]
    assert (
        path == "discover/tv"
        and more["first_air_date.lte"] == time.strftime("%Y-%m-%d")
        and "with_runtime.lte" not in more
    )
    home_.asked.clear()
    f(kind="movie", decade=1940)
    assert (
        home_.asked[0][1]["primary_release_date.gte"] == "1900-01-01"
        and home_.asked[0][1]["primary_release_date.lte"] == "1949-12-31"
    )
    home_.films = False; assert f(kind="movie") == []


def test_a_filter_that_cannot_answer_says_so(home_, monkeypatch):
    def no(*_, **__): raise library.NoFilms()
    def locked(): raise sqlite3.OperationalError("locked")
    ask = lambda path: home_("/api/search?in=films&filter=1&kind=movie" + path, cookie=home_.t).status
    monkeypatch.setattr(known, "seen", locked)
    assert ask("&never=1") == 502 and ask("") == 200
    monkeypatch.setattr(library, "ask_tmdb", no)
    assert ask("") == 502 and ask("&decade=1980&short=1") == 502


def test_what_there_is_to_choose_from(home_, monkeypatch):
    monkeypatch.setattr(known, "there", lambda: True)
    assert home_.ask("filters") == {
        "consoles": [["n64", "Nintendo 64"], ["snes", "Super Nintendo"]],
        "players": True,
        "played": True,
        "watched": True,
    }
    home_.films = False
    assert home_.ask("filters")["watched"] is False


def test_a_question_on_the_tv_is_answered(monkeypatch):
    """Fen Light asks whether to go on, and does so by itself after ten seconds. The phone has said so already; when it
    has not, that is for somebody at the TV"""
    for resume in (True, False):
        w = World(monkeypatch, kind="kodi"); w.film = None; mode, real = ["scraper"], w.rpc
        def plays(): mode[0] = "resolver"; w.search = False; w.film = "x"
        def rpc(method, params=None):
            if method == "XBMC.GetInfoLabels":
                assert params["labels"] == ["Window.Property(window_mode)"]
                return {params["labels"][0]: mode[0]}
            if method == "Input.Select": assert mode[0] == "resume"; plays()
            return real(method, params)

        def builtin(text):
            w.search = True
            w.later += [(w.clock + 5, lambda: mode.__setitem__(0, "resume")), (w.clock + 15, plays)]

        monkeypatch.setattr(box, "rpc", rpc)
        monkeypatch.setattr(box, "builtin", builtin)
        w.box.start_film("plugin://x", "Five", 7, resume=resume)
        assert w.film == "x" and w.did.count("Input.Select") == (1 if resume else 0)
