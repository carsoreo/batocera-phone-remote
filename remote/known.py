"""What Fen Light has written down on this box: what was stopped half way, what was seen, and what it knows of a film.
Its files are only read, and Trakt is never asked: they are what Fen Light had from it last."""
import ast
import calendar
import os
import sqlite3
import time

import library

LEAST = 120                     # seconds that count as watching: less was a look, or a test
FROM, TO = 5, 95                # percent. Before that Fen Light starts anew, after it the film is over
USUAL = {"movie": 5400, "show": 1500}           # seconds, for one whose length Fen Light does not know
# seconds for a file that Fen Light writes to just now: the first page does not wait long for it
WAIT = .3


def moment(text):
    """seconds since 1970. Trakt says "2026-12-25T01:00:32.000Z", Fen Light by itself the time of the box; 0 for
    anything else"""
    try:
        at = time.strptime(str(text)[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
        return calendar.timegm(at) if str(text).endswith("Z") else time.mktime(at)
    except (ValueError, OverflowError): return 0


def there():
    try: return os.path.exists(library.FEN + library.fen_watched(WAIT))
    except sqlite3.Error: return False


def seen():
    """the numbers of the films that were seen, and of the shows that somebody has begun. sqlite3.Error when nobody can
    say"""
    with library.fen(library.fen_watched(1), 1) as b:
        films = {i for i, in b.execute("SELECT media_id FROM watched WHERE db_type = 'movie'")}
        shows = {
            i
            for i, in b.execute(
                "SELECT DISTINCT media_id FROM watched WHERE db_type = 'episode' UNION SELECT DISTINCT media_id FROM "
                "progress WHERE db_type = 'episode'"
            )
        }
    return {
        "movie": {int(i) for i in films if str(i).isdecimal()},
        "show": {int(i) for i in shows if str(i).isdecimal()},
    }


def about(kind, ids):
    """{number: all that Fen Light keeps} of those that it has looked at before"""
    out, ids = {}, [str(i) for i in ids][:100]
    try:
        with library.fen("metacache.db", WAIT) as b:
            rows = b.execute(
                "SELECT tmdb_id, meta FROM metadata WHERE db_type = ? AND tmdb_id IN (%s)" % ",".join("?" * len(ids)),
                ("movie" if kind == "movie" else "tvshow", *ids),
            ).fetchall()
    except sqlite3.Error: return out
    for id_, text in rows:
        try: said = ast.literal_eval(text)
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError): continue
        if isinstance(said, dict): out[int(id_)] = said
    return out


def facts(kind, ids):
    """{number: {"seconds", "year", "picture"}} of those; what Fen Light does not know is left out or None"""
    out = {}
    for id_, said in about(kind, ids).items():
        long, year = said.get("duration"), str(said.get("year") or "")
        out[id_] = {
            "seconds": long if type(long) is int and long > 0 else None,
            "year": year if year.isdecimal() else "",
            "picture": said.get("poster") if isinstance(said.get("poster"), str) else "",
        }
    return out


def half_way(most):
    """films and episodes that were stopped half way, the last one first. Of a show the newest one only; none that was
    seen, or gone on with, since. when: the time of it, which is not for the page"""
    try:
        with library.fen(library.fen_watched(WAIT), WAIT) as b:
            rows = b.execute(
                "SELECT db_type, media_id, season, episode, resume_point, last_played, title FROM progress ORDER BY "
                "last_played DESC LIMIT 100"
            ).fetchall()
            ids = sorted({str(r[1]) for r in rows})
            since = {
                (kind, str(i)): at or ""
                for kind, i, at in b.execute(
                    "SELECT db_type, media_id, MAX(last_played) FROM watched WHERE media_id IN (%s) GROUP BY db_type, "
                    "media_id"
                    % ",".join("?" * len(ids)),
                    ids,
                )
            }
    except sqlite3.Error: return []
    about = {
        kind: facts(kind, {str(r[1]) for r in rows if (r[0] == "movie") == (kind == "movie")})
        for kind in ("movie", "show")
    }
    out, had = [], set()
    for db_type, id_, season, episode, point, at, title in rows:
        kind = "movie" if db_type == "movie" else "show"
        try:
            id_ = int(id_)
            point = float(point)
            row = {} if kind == "movie" else {"season": int(season), "episode": int(episode)}
        except (TypeError, ValueError): continue
        if (kind, id_) in had: continue
        known = about[kind].get(id_, {})
        # only looked at: an older one may still be the one
        if point < FROM or (known.get("seconds") or USUAL[kind]) * point / 100 < LEAST: continue
        had.add((kind, id_))
        if not title or point > TO or since.get((db_type, str(id_)), "") >= (at or ""): continue
        out.append(
            {
                "kind": kind,
                "id": id_,
                "name": str(title),
                "under": known.get("year", ""),
                "picture": known.get("picture", ""),
                "at": round(point),
                "when": moment(at),
                **row,
            }
        )
    return out[:most]


# ---- one thing to go on with, for a TV's home screen

SHOWS = 8                       # so many shows are looked at for a next episode


def after(said, season, episode, today=None):
    """the episode after that one, when it has been on: (season, episode) or None. said: what Fen Light keeps of the
    show. It asks TMDb anew after days or weeks, so an episode of this week may be missing here; one that has not been
    on is never named"""
    more = said.get("extra_info") if isinstance(said.get("extra_info"), dict) else {}
    place = lambda e: (
        (e["season_number"], e["episode_number"], str(e.get("air_date") or ""))
        if isinstance(e, dict) and type(e.get("season_number")) is int and type(e.get("episode_number")) is int
        else None
    )
    counts = {
        s["season_number"]: s["episode_count"]
        for s in said.get("season_data") or ()
        if isinstance(s, dict)
        and type(s.get("season_number")) is int
        and type(s.get("episode_count")) is int
        and s["season_number"] > 0
        and s["episode_count"] > 0
    }
    last, coming = place(more.get("last_episode_to_air")), place(more.get("next_episode_to_air"))
    if coming and coming[2] and coming[2] < (today or time.strftime("%Y-%m-%d")): last = coming
    if episode < counts.get(season, 0): found = season, episode + 1
    else: found = next(((n, 1) for n in sorted(counts) if n > season), None)
    return found if found and last and found <= last[:2] else None


def next_ones():
    """the shows whose last episode was seen to its end, the last one first, each with the episode after it"""
    try:
        with library.fen(library.fen_watched(WAIT), WAIT) as b:
            shows = b.execute(
                "SELECT media_id, MAX(last_played) FROM watched WHERE db_type = 'episode' AND season > 0 GROUP BY "
                "media_id ORDER BY 2 DESC LIMIT ?",
                (SHOWS,),
            ).fetchall()
            rows = [
                (
                    i,
                    at,
                    b.execute(
                        "SELECT season, episode, title FROM watched WHERE db_type = 'episode' AND media_id = ? AND "
                        "last_played = ? ORDER BY season DESC, episode DESC LIMIT 1",
                        (i, at),
                    ).fetchone(),
                )
                for i, at in shows
                if at
            ]
    except sqlite3.Error: return []
    said, out = about("show", [i for i, _, _ in rows]), []
    for id_, at, row in rows:
        try: id_, seen = int(id_), (int(row[0]), int(row[1]))
        except (TypeError, ValueError): continue
        episode = after(said.get(id_, {}), *seen)
        if episode and row[2]:
            out.append(
                {
                    "kind": "show",
                    "id": id_,
                    "name": str(row[2]),
                    "when": moment(at),
                    "season": episode[0],
                    "episode": episode[1],
                }
            )
    return out
