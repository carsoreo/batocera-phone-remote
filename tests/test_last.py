"""what a TV's home screen shows: one thing that is on, or one film and one game to go on with"""
import contextlib, json, sqlite3, time
import pytest
import jobs, known, library, phones, remote
from test_again import day, fen, home_  # noqa: F401
from test_server import it  # noqa: F401


def show(*counts, last=None, coming=None):
    place = lambda e: e and {
        "season_number": e[0],
        "episode_number": e[1],
        "air_date": e[2] if len(e) > 2 else "2020-01-01",
    }
    return {
        "season_data": [{"season_number": n, "episode_count": c} for n, c in enumerate(counts)],
        "extra_info": {
            "last_episode_to_air": place(last or (len(counts) - 1, counts[-1])),
            "next_episode_to_air": place(coming),
        },
    }


def test_the_episode_after_one():
    # two seasons and a few specials, the second one still on
    said = show(9, 6, 8, last=(2, 4), coming=(2, 5, "2026-12-20"))
    assert (
        known.after(said, 1, 2, "2026-12-01") == (1, 3)
        and known.after(said, 1, 6, "2026-12-01") == (2, 1)
        and known.after(said, 2, 3, "2026-12-01") == (2, 4)
    )
    assert (
        known.after(said, 2, 4, "2026-12-01") is None
        and known.after(said, 2, 4, "2026-12-20") is None
        and known.after(said, 2, 4, "2026-12-21") == (2, 5)
        and known.after(said, 2, 5, "2026-12-21") is None
    )
    assert known.after(show(0, 6), 1, 6) is None and known.after(show(0, 0, 3), 1, 6) == (2, 1)
    for odd in (
        {},
        {"season_data": None, "extra_info": None},
        {"season_data": [None, {"season_number": "1"}], "extra_info": {"last_episode_to_air": {"season_number": None}}},
        {"season_data": [{"season_number": 1, "episode_count": 9}]},
    ):
        assert known.after(odd, 1, 2) is None, odd


@pytest.fixture
def seen(fen, monkeypatch):  # noqa: F811
    """fen, with shows that Fen Light knows the seasons of"""
    shows = {50: show(0, 6, 6), 51: show(0, 3), 52: show(0, 9)}; real = known.about
    monkeypatch.setattr(
        known,
        "about",
        lambda kind, ids: (
            {i: s for i, s in shows.items() if str(i) in [str(x) for x in ids]} if kind == "show" else real(kind, ids)
        ),
    )
    def fill(progress=(), watched=()):
        fen(progress, [w[:5] for w in watched])
        with contextlib.closing(sqlite3.connect(library.FEN + "traktcache.db")) as b:
            b.execute("UPDATE watched SET title = 'Show ' || media_id")
            b.commit()
    return fill


def test_what_comes_after_what_was_seen(seen):
    seen(
        watched=[
            ("episode", "50", 1, 5, day(3)),
            ("episode", "50", 1, 6, day(4)),
            ("episode", "51", 1, 3, day(9)),
            ("episode", "52", 1, 1, day(8)),
            ("episode", "52", 1, 2, day(8)),
            ("episode", "53", 1, 1, day(9)),
            ("episode", "52", 0, 4, day(9)),
            ("movie", "5", "", "", day(9)),
        ]
    )
    # 51 is at its end, nobody knows 53
    rows = known.next_ones()
    assert [(r["id"], r["season"], r["episode"], r["name"]) for r in rows] == [
        (52, 1, 3, "Show 52"),
        (50, 2, 1, "Show 50"),
    ] and rows[0]["when"] == known.moment(day(8))


def test_no_files_nothing_next(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "FEN", str(tmp_path) + "/none/")
    assert known.next_ones() == []


def test_a_picture_that_kodi_has(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "KEPT", str(tmp_path) + "/"); assert library.kept_picture("http://x/a.jpg") is None
    (tmp_path / "Database").mkdir()
    (tmp_path / "Thumbnails" / "a").mkdir(parents=True)
    (tmp_path / "Thumbnails" / "a" / "a1.jpg").write_bytes(b"x")
    (tmp_path / "secret.jpg").write_bytes(b"x")
    (tmp_path / "Database" / "Textures9.db").write_bytes(b"old")
    with contextlib.closing(sqlite3.connect(tmp_path / "Database" / "Textures13.db")) as b:
        b.execute("CREATE TABLE texture (url, cachedurl)")
        b.executemany(
            "INSERT INTO texture VALUES (?, ?)",
            [("one", "a/a1.jpg"), ("out", "../secret.jpg"), ("gone", "a/a2.jpg"), ("db", "../Database/Textures13.db")],
        )
        b.commit()
    assert (
        library.kept_picture("one") == str((tmp_path / "Thumbnails" / "a" / "a1.jpg").resolve())
        and [library.kept_picture(u) for u in ("out", "gone", "db", "none", "", None)] == [None] * 6
    )


# ---- the question

class On:
    """a box that is doing something"""
    def __init__(self, on=(), job=None):
        self.said = {"now": {"place": "menu", "name": "", "key": "", "paused": False, **dict(on)}, "job": job}

    def state(self): return self.said


@pytest.fixture
def tv(home_, monkeypatch):  # noqa: F811
    monkeypatch.setattr(known, "next_ones", lambda: [])
    half = known.half_way
    monkeypatch.setattr(known, "half_way", lambda most: sorted(half(8), key=lambda r: r["when"], reverse=True)[:most])
    home_.when = time.time() - 7200
    monkeypatch.setattr(phones, "BUILT", 0)
    for g, _ in home_.remote.games.games.games:
        g["last"] = (
            time.strftime("%Y%m%dT%H%M%S", time.localtime(time.time() - 3600))
            if g["name"] == "Mario Kart"
            else g["last"] and "20200101T100000"
        )
    return home_


def test_one_film_and_one_game(tv, monkeypatch):
    said = tv.ask("last")
    film, game = said["rows"]
    assert said["on"] is None and 7190 < film.pop("ago") < 7300 and 3590 < game.pop("ago") < 3700
    assert film == {
        "kind": "show",
        "id": 50,
        "name": "Jo",
        "season": 5,
        "episode": 15,
        "at": 20,
        "under": "",
        "picture": "api/still?kind=show&id=50",
    } and game == {
        "kind": "game",
        "id": "mario kart",
        "name": "Mario Kart",
        "under": "Nintendo 64",
        "picture": "api/picture?id=mario kart",
    }
    monkeypatch.setattr(
        known,
        "next_ones",
        lambda: [{"kind": "show", "id": 52, "name": "Last", "when": time.time() - 60, "season": 1, "episode": 2}],
    )
    assert [r["name"] for r in tv.ask("last")["rows"]] == ["Last", "Mario Kart"] and "at" not in tv.ask("last")["rows"][
        0
    ]
    tv.films = False; assert [r["kind"] for r in tv.ask("last")["rows"]] == ["game"]


def test_a_game_that_is_on_has_its_picture(tv):
    """also one that is not among the rows"""
    game = tv.remote.games.fresh().games[0][0]
    tv.remote.jobs = On({"place": "game", "name": game["name"], "key": "game:" + game["path"]})
    assert tv.ask("last")["on"]["picture"] == "api/picture?id=" + game["id"]


def test_too_old_or_no_clock(tv, monkeypatch):
    tv.when = time.time() - 31 * 86400; assert [r["kind"] for r in tv.ask("last")["rows"]] == ["game"]
    tv.when = time.time() + 5000
    assert tv.ask("last")["rows"][0]["ago"] is None
    monkeypatch.setattr(phones, "BUILT", time.time() + 1e6)
    assert tv.ask("last")["rows"][0]["ago"] is None


def test_what_is_on_is_the_only_thing(tv):
    # no path in it
    tv.remote.jobs = On({"place": "game", "name": "Tetris", "key": "game:/x"})
    assert tv.ask("last") == {
        "on": {"kind": "game", "name": "Tetris", "paused": False, "starting": False, "picture": ""},
        "rows": [],
        "job": None,
    }
    tv.remote.jobs = On({"place": "kodi", "name": "Dune", "key": "film:Dune", "paused": True})
    assert tv.ask("last")["on"] == {"kind": "film", "name": "Dune", "paused": True, "starting": False, "picture": ""}
    job = {"name": "Dune", "state": "working", "text": "Opening Kodi", "age": 3}
    tv.remote.jobs = On(job=job)
    said = tv.ask("last")
    assert (
        said["on"] == {"kind": "", "name": "Dune", "paused": False, "starting": True}
        and said["rows"] == []
        and said["job"] == job
    )
    for state in ("done", "failed", "over", "waiting"):
        tv.remote.jobs = On(job={**job, "state": state})
        assert tv.ask("last")["on"] is None and len(tv.ask("last")["rows"]) == 2, state


def test_what_the_settings_say(tv, forest):
    for off in ({"continue": False}, {"recent": 0}):
        forest.write_text(json.dumps({"remote": off}))
        assert tv.ask("last")["rows"] == []
    forest.write_text('{"remote": {"recent_own": true}}')
    assert tv.ask("last")["rows"] == []
    tv.when = time.time() + 600
    tv("/api/start", {"kind": "show", "id": 50, "season": 5, "episode": 15, "name": "Jo"}, cookie=tv.t)
    assert [r["name"] for r in tv.ask("last")["rows"]] == ["Jo"]


def test_only_with_a_pass_which_it_keeps(tv):
    assert tv("/api/last").status == tv("/api/still?kind=movie&id=5").status == 401
    r = tv.remote.phones
    m = phones.mark(tv.t)
    phones.library.write(r.used_file, json.dumps({m: int(time.time()) - 5 * 86400}))
    assert tv("/api/last", cookie=tv.t).getheader("Set-Cookie") and time.time() - r.last(m, r.all()[m]) < 60


def test_the_picture(tv, tmp_path, monkeypatch):
    file = tmp_path / "p.jpg"
    file.write_bytes(b"picture")
    monkeypatch.setattr(
        known, "about", lambda kind, ids: {5: {"fanart": "wide", "poster": "high"}} if kind == "movie" else {}
    )
    monkeypatch.setattr(library, "kept_picture", lambda url: str(file) if url == "wide" else None)
    a = tv("/api/still?kind=movie&id=5", cookie=tv.t)
    assert a.status == 200 and a.text == b"picture" and a.getheader("Content-Type") == "image/jpeg"
    assert [
        tv("/api/still" + q, cookie=tv.t).status
        for q in ("?kind=movie&id=6", "?kind=show&id=5", "?kind=movie&id=../x", "")
    ] == [404, 404, 400, 400]


def test_what_the_tv_starts_keeps_its_picture_on_the_phones(tv, monkeypatch):
    """the TV sends neither picture nor year, as it is told neither"""
    monkeypatch.setattr(
        known,
        "facts",
        lambda kind, ids: (
            {5: {"seconds": 6000, "year": "1999", "picture": "https://image.tmdb.org/t/p/w780/five.jpg"}}
            if kind == "movie"
            else {}
        ),
    )
    tv("/api/start", {"kind": "movie", "id": "5", "name": "Five"}, cookie=tv.t)
    assert tv.ask("recent")["recent"][0] == {
        "kind": "movie",
        "id": 5,
        "name": "Five",
        "under": "1999",
        "picture": "https://image.tmdb.org/t/p/w342/five.jpg",
    }
    tv("/api/start", {"kind": "movie", "id": "5", "name": "Five", "under": "2000", "picture": "/own.jpg"}, cookie=tv.t)
    assert tv.ask("recent")["recent"][0]["under"] == "2000" and tv.ask("recent")["recent"][0]["picture"].endswith(
        "/own.jpg"
    )
    tv("/api/start", {"kind": "show", "id": 77, "season": 1, "episode": 2, "name": "New"}, cookie=tv.t)
    assert tv.ask("recent")["recent"][0]["picture"] == ""


def test_its_name():
    assert (
        remote.phone_name("TV home screen/2.9") == "TV home screen"
        and remote.phone_name("TV home screen/2.9 (Android)") != "TV home screen"
    )


def test_no_title_in_the_log(capsys):
    j = jobs.Jobs(
        box_=type(
            "B",
            (),
            {
                "now": staticmethod(lambda names: {"key": "", "name": ""}),
                "Box": lambda *a: None,
                "Over": remote.box.Over,
                "Trouble": remote.box.Trouble,
            },
        )
    )
    j.start("Dune", lambda b: 1 / 0)
    end = time.monotonic() + 3
    while j.job["state"] == "working" and time.monotonic() < end: time.sleep(.01)
    time.sleep(.05); assert "Dune" not in capsys.readouterr().out
