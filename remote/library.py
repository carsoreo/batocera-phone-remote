"""What there is to play: the games of the box, films and shows from TMDb, and where somebody is in a show."""
import concurrent.futures
import contextlib
import glob
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import box
import match
import settings

ROMS = "/userdata/roms/"
ES_SETTINGS = "/userdata/system/configs/emulationstation/es_settings.cfg"
FEN = "/userdata/system/.kodi/userdata/addon_data/plugin.video.fenlight/databases/"
# Database/Textures<n>.db says which file under Thumbnails/ is a picture that Kodi has shown
KEPT = "/userdata/system/.kodi/userdata/"
FRESH = 300                     # seconds until the games are asked for again
PATIENCE = 1.2                  # and for the menu to answer: it takes 0.3
PICTURES = (".png", ".jpg", ".jpeg", ".webp")


def write(path, text):
    """whole or not at all, for this program only"""
    with os.fdopen(os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".new", path)


def read(path, otherwise):
    """what a file of ours says; `otherwise` when it is not there, damaged, or of another kind than that"""
    try:
        with open(path, encoding="utf-8") as f: said = json.load(f)
    except (OSError, ValueError, RecursionError): return otherwise
    return said if isinstance(said, type(otherwise)) else otherwise


def hidden_systems(path=ES_SETTINGS):
    """the systems that are switched off in the menu"""
    try:
        for e in ET.parse(path).getroot().iter("string"):
            if e.get("name") == "HiddenSystems": return set(filter(None, e.get("value", "").split(";")))
    except (OSError, ET.ParseError): pass
    return set()


def played(game):
    """was it, or only looked at? A test, or a start that was a mistake, is over within a minute"""
    # None: a list that was kept by an older version, which did not ask for it
    plays, seconds = game.get("plays", 0), game.get("seconds")
    return plays > 0 and (seconds is None or seconds >= 120 and seconds >= 60 * plays)


def ended(game):
    """when it was played last, in seconds since 1970: the menu writes the box's time, "20261224T200000". 0 when it says
    nothing"""
    try: return time.mktime(time.strptime(game["last"][:15].ljust(15, "0"), "%Y%m%dT%H%M%S"))
    except (ValueError, OverflowError): return 0


class GameList:
    """The menu's own list. It does not answer while Kodi is open from the start of the box, so the last answer is kept
    on the disk"""
    def __init__(self, folder, ask=box.ask_menu, hidden=hidden_systems, there=os.path.exists):
        self.there = there
        self.path, self.ask, self.hidden = os.path.join(folder, "games.json"), ask, hidden
        self.lock, self.asked, self.pictures, self.asking = threading.Lock(), None, {}, None
        try: self.games = match.Games(read(self.path, []))
        # damaged: the menu is asked again anyway
        except (KeyError, TypeError, AttributeError): self.games = match.Games([])

    def fresh(self, age=FRESH):
        """the games, asked for again when that is due. A menu that is silent holds nobody up: the list there is goes on
        meanwhile. Only without any list is it waited for"""
        with self.lock:
            due = self.asked is None or time.monotonic() - self.asked > age
            if due and not (self.asking and self.asking.is_alive()):
                self.asked = time.monotonic()
                self.asking = threading.Thread(target=self._ask, daemon=True)
                self.asking.start()
            else: due = False
            asking = self.asking
        if asking and (due or not self.games.games): asking.join(PATIENCE if self.games.games else 10)
        return self.games

    def _ask(self):
        # the menu names a deleted file until its next start
        try:
            found = [
                g for g in self.take(json.loads(self.ask("/systems/all/games")), self.hidden()) if self.there(g["path"])
            ]
        except (OSError, ValueError, KeyError, TypeError): return
        if found and found != [g for g, _ in self.games.games]:
            self.games = match.Games(found)          # 0.1 s for 8000
            try: write(self.path, json.dumps(found))
            except OSError: pass

    @staticmethod
    def take(said, hidden):
        """what is needed of the menu's answer, without what is hidden there. players: the most that can, 0 when it is
        not said ("1-4", "8+", "2")"""
        whole = lambda text: int(text) if re.fullmatch("[0-9]{1,9}", str(text)) else 0
        many = lambda text: max((int(n) for n in re.findall("[0-9]{1,3}", str(text or ""))), default=0)
        rated = lambda text: float(text) if re.fullmatch(r"[01](\.[0-9]{1,9})?", str(text)) else 0.0
        when = lambda text: str(text) if re.match("[12][0-9]{7}", str(text)) else ""
        return [
            {
                "id": g["id"],
                "name": g["name"],
                "system": g["systemName"],
                "path": g["path"],
                "favorite": g.get("favorite") == "true",
                "plays": whole(g.get("playcount")),
                "seconds": whole(g.get("gametime")),
                "last": when(g.get("lastplayed")),
                "players": many(g.get("players")),
                "rating": rated(g.get("rating")),
            }
            for g in said
            if g.get("hidden") != "true"
            and g["systemName"] not in hidden
            and g["systemName"] != "kodi"
            and g.get("name")
        ]

    def by_id(self, id_): return self.fresh().by_id.get(id_)

    def by_path(self, path):
        return (
            next((g for g, _ in self.games.games if os.path.normpath(g["path"]) == os.path.normpath(path)), None)
            if path
            else None
        )

    def last(self, most):
        """the games that were really played, the last one first"""
        return sorted(
            (g for g, _ in self.fresh(60).games if g.get("last") and played(g)), key=lambda g: g["last"], reverse=True
        )[:most]

    def example(self, secret=False):
        """the name of a game to try, for a box that does not have the one the page speaks of, Tetris on the Game Boy: a
        favourite, or what is played most. secret: what somebody plays is nobody else's matter, so any short name"""
        games = [g for g, _ in self.games.games if match.plain(g["name"])]
        if not games or any(g["system"] == "gb" and match.plain(g["name"]) == "tetris" for g in games): return None
        return max(
            games,
            key=lambda g: (not secret and bool(g.get("favorite")), 0 if secret else g.get("plays", 0), -len(g["name"])),
        )["name"]

    def picture(self, game):
        """the file of a game's picture, or None. From the system's gamelist.xml: the menu gives pictures only while it
        is there"""
        folder = ROMS + game["system"]; listed = folder + "/gamelist.xml"
        try: at = os.path.getmtime(listed)
        except OSError: return None
        if self.pictures.get(game["system"], (0,))[0] != at:
            found = {}
            try:
                for e in ET.parse(listed).getroot().iter("game"):
                    path, image = e.findtext("path"), e.findtext("image") or e.findtext("thumbnail")
                    if path and image:
                        found[os.path.normpath(os.path.join(folder, path))] = os.path.normpath(
                            os.path.join(folder, image)
                        )
            except (OSError, ET.ParseError): pass
            self.pictures[game["system"]] = (at, found)
        image = self.pictures[game["system"]][1].get(os.path.normpath(game["path"]))
        if not image or not image.lower().endswith(PICTURES): return None
        real = os.path.realpath(image)
        return real if real.startswith(os.path.realpath(ROMS) + os.sep) and os.path.isfile(real) else None


def kept_picture(address):
    """the file of a picture that Kodi has shown before, by its address in the internet, or None. Nobody is asked for
    it"""
    bases = glob.glob(KEPT + "Database/Textures*.db")
    if not address or not bases: return None
    try:
        with contextlib.closing(
            sqlite3.connect("file:%s?mode=ro" % max(bases, key=lambda n: (len(n), n)), uri=True, timeout=0.5)
        ) as b:
            row = b.execute("SELECT cachedurl FROM texture WHERE url = ?", (address,)).fetchone()
    except sqlite3.Error: return None
    if not row or not str(row[0]).lower().endswith(PICTURES): return None
    folder = os.path.realpath(KEPT + "Thumbnails"); real = os.path.realpath(os.path.join(folder, row[0]))
    return real if real.startswith(folder + os.sep) and os.path.isfile(real) else None


# ---- films and shows

class NoFilms(Exception):
    """TMDb does not answer, or Fen Light has no key for it"""


def fen(name, wait=3):
    """one of Fen Light's files, for reading only. wait: seconds, when Fen Light writes to it just now"""
    return contextlib.closing(sqlite3.connect("file:%s%s?mode=ro" % (FEN, name), uri=True, timeout=wait))


def fen_setting(name, wait=3):
    with fen("settings.db", wait) as base:
        row = base.execute("SELECT setting_value FROM settings WHERE setting_id = ?", (name,)).fetchone()
    return row[0] if row else None


def fen_watched(wait=3):
    """the name of the file with what was seen: Trakt's when Fen Light is signed in there"""
    return "traktcache.db" if fen_setting("watched_indicators", wait) == "1" else "watched.db"


def tmdb_key():
    """the one that Fen Light has, "" when it has none. sqlite3.Error when it cannot be read"""
    key = fen_setting("tmdb_api") if os.path.exists(FEN + "settings.db") else None
    # what Fen Light writes when somebody has cleared it
    return str(key) if key and key != "empty_setting" else ""


class Films:
    """Are there films here? That takes Kodi, its entry in the games menu, the add-on Fen Light and a key for TMDb in
    it. Without one of them this is a remote for games, and nobody is told what is missing; the log says it once"""
    AGAIN = 60
    def __init__(self, here=box.films_here, key=tmdb_key): self.here, self.key, self.on, self.at = here, key, None, 0.0

    def __call__(self): return settings.get("films") and self.there()          # off: somebody wants games only

    def there(self):
        if self.on is None or time.monotonic() - self.at > self.AGAIN:
            self.at = time.monotonic()
            try: on = self.here() and bool(self.key())
            except sqlite3.Error: on = self.on is not False         # there, and somebody writes to it just now
            if on != self.on and (self.on is not None or not on):
                print("films: %s" % ("on" if on else "off, there is no Kodi with Fen Light and a TMDb key"), flush=True)
            self.on = on
        return self.on


def ask_tmdb(path, **more):
    """TMDb's answer. The key stays on the box"""
    try:
        key = tmdb_key()
        if not key: raise NoFilms()
        with urllib.request.urlopen(
            "https://api.themoviedb.org/3/%s?%s"
            % (path, urllib.parse.urlencode({"api_key": key, "language": "en-US", **more})),
            timeout=6,
        ) as answer:
            return json.load(answer)
    # nothing of it goes on: the address has the key in it
    except (OSError, ValueError, sqlite3.Error): raise NoFilms() from None


def picture_name(path): return path if isinstance(path, str) and path.startswith("/") else ""


def titles(said, kind):
    out = []
    for place, t in enumerate(said.get("results", [])):
        name, date = (
            (t.get("title"), t.get("release_date")) if kind == "movie" else (t.get("name"), t.get("first_air_date"))
        )
        if not name or not isinstance(t.get("id"), int): continue
        out.append(
            {
                "kind": kind,
                "id": t["id"],
                "name": name,
                "original": t.get("original_title") or t.get("original_name") or name,
                "year": int(date[:4]) if date and date[:4].isdigit() else None,
                "votes": t.get("vote_count") or 0,
                "place": place,
                "picture": picture_name(t.get("poster_path")),
            }
        )
    return out


def find_films(wish, ask=ask_tmdb, *, language="en-US", kinds=("movie", "show"), keep=None, most=8):
    """[(score, title)] for films and for shows, with every reading of what was said. keep(title): those that a filter
    lets through; TMDb is asked for more then"""
    kinds = [k for k in kinds if k == "show" or not wish.only_shows]
    if not kinds: return {}
    ways = wish.ways[:1] + wish.ways[1:][-4:]                  # as it was said, and the four shortest readings
    found = {k: {} for k in kinds}
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        asked = {
            pool.submit(
                ask,
                "search/" + ("movie" if k == "movie" else "tv"),
                query=way,
                include_adult="false",
                language=language,
                **more,
            ): k
            for k in kinds
            for way in ways
            for more in ([{"page": n} for n in (1, 2, 3)] if keep else [{}])
        }
        failed = 0
        for one in concurrent.futures.as_completed(asked):
            try:
                for t in titles(one.result(), asked[one]):
                    known = found[asked[one]].setdefault(t["id"], t); known["place"] = min(known["place"], t["place"])
            except NoFilms: failed += 1
        if failed == len(asked): raise NoFilms()
    return {k: match.rank_titles(wish, [t for t in found[k].values() if not keep or keep(t)], most) for k in kinds}


SHORT = 100                     # minutes: a film is short below this
LISTED = 40                     # titles when nothing was typed


def years(decade): return (1900, 1949) if decade < 1950 else (decade, decade + 9)


def browse(kind, ask=None, *, language="en-US", decade=None, short=False, keep=None):
    """the best known titles of today that a filter lets through, for when nothing was typed: TMDb's own list, which
    knows the length. Not what is still to come"""
    ask = ask or ask_tmdb
    date, today = "primary_release_date" if kind == "movie" else "first_air_date", time.strftime("%Y-%m-%d")
    begin, end = years(decade) if decade else (1900, 2100)
    more = {
        "language": language,
        "include_adult": "false",
        "sort_by": "popularity.desc",
        "vote_count.gte": 200 if kind == "movie" else 100,
        date + ".gte": "%d-01-01" % begin,
        date + ".lte": min("%d-12-31" % end, today),
    }
    if short: more.update({"with_runtime.gte": 40, "with_runtime.lte": SHORT - 1})
    # news, contests and talk: on every day, and in front of everything else
    if kind == "show": more["without_genres"] = "10763,10764,10767"
    found, failed = {}, 0; pages = range(1, 6 if keep else 3)
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        for one in [
            pool.submit(ask, "discover/" + ("movie" if kind == "movie" else "tv"), page=n, **more) for n in pages
        ]:
            try:
                found.update(
                    (t["id"], t) for t in titles(one.result(), kind) if t["id"] not in found and (not keep or keep(t))
                )
            except NoFilms: failed += 1
    if failed == len(pages): raise NoFilms()
    return list(found.values())[:LISTED]


def short_ones(rows, known, ask=None):
    """of [(score, film)] the short ones. TMDb's search does not say how long a film is: Fen Light may know it, else
    each is asked for. Without a length it is left out"""
    ask = ask or ask_tmdb
    def long(film):
        if (seconds := (known.get(film["id"]) or {}).get("seconds")): return seconds / 60
        try: return ask("movie/%d" % film["id"]).get("runtime") or 0
        except NoFilms: return None
    with concurrent.futures.ThreadPoolExecutor(8) as pool: took = list(pool.map(long, [film for _, film in rows]))
    if rows and all(m is None for m in took): raise NoFilms()
    return [row for row, m in zip(rows, took) if m and m < SHORT]


class Show:
    """the seasons of a show that have been on, and the episode that is next"""
    def __init__(self, id_, ask=ask_tmdb, seen=None):
        said = ask("tv/%d" % id_)
        last = said.get("last_episode_to_air") or {}
        self.last = (last.get("season_number") or 0, last.get("episode_number") or 0)
        self.seasons = {}
        for s in said.get("seasons", []):
            n, count = s.get("season_number") or 0, s.get("episode_count") or 0
            if n < 1 or n > self.last[0] or not count: continue
            self.seasons[n] = min(count, self.last[1]) if n == self.last[0] else count
        self.next = self._next(*(seen or watched)(id_))

    def has(self, season, episode): return 1 <= episode <= self.seasons.get(season, 0)

    def _next(self, under_way, seen):
        """the episode somebody is in the middle of, else the one after the last they have seen, else the first"""
        first = (min(self.seasons), 1) if self.seasons else None
        if under_way and self.has(*under_way): return under_way
        seen = [e for e in seen if e[0] > 0]
        if not seen: return first
        season, episode = max(seen)
        if self.has(season, episode + 1): return season, episode + 1
        later = [n for n in sorted(self.seasons) if n > season]
        return (later[0], 1) if later else first


def watched(id_):
    """(the episode that was stopped half way, all that were seen) from what Fen Light keeps, which is Trakt's when it
    is signed in there"""
    try:
        with fen(fen_watched()) as base:
            half = base.execute(
                "SELECT season, episode FROM progress WHERE db_type = 'episode' AND media_id = ? ORDER BY last_played "
                "DESC LIMIT 1",
                (str(id_),),
            ).fetchone()
            seen = base.execute(
                "SELECT season, episode FROM watched WHERE db_type = 'episode' AND media_id = ?", (str(id_),)
            ).fetchall()
        return (int(half[0]), int(half[1])) if half else None, [(int(s), int(e)) for s, e in seen]
    except (sqlite3.Error, TypeError, ValueError): return None, []
