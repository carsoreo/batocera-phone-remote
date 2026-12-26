#!/usr/bin/env python3
"""The phone remote of a Batocera box and the TV: a page for phones at home that finds a game, a film or a show by name
and starts it, and has the keys of the TV's remote.

  remote.py serve            the service
  remote.py address          where the page is
  remote.py phones           the phones that may use it
  remote.py forget <name>    not that one any more; "all" for all of them
  remote.py code             a code for a new phone, for when the TV cannot show one
  remote.py find <words>     what the page would find
  remote.py tv               is the TV on? "on", "off" or "unknown"; for other programs
  remote.py forget-tv        our pass for the TV, so that it can be connected anew
  remote.py settings         what can be chosen, and what is
  remote.py set <key> <value>  choose; "default" as the value takes it back.
                             "set all default": all that is this remote's own

Only devices in the home network get an answer, and only phones that were let in get more than the page itself."""
import html
import http.server
import json
import os
import re
import select
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import accent  # noqa: E402
import box  # noqa: E402
import home  # noqa: E402
import jobs  # noqa: E402
import known  # noqa: E402
import library  # noqa: E402
import match  # noqa: E402
import phones  # noqa: E402
import say  # noqa: E402
import settings  # noqa: E402
import sheet  # noqa: E402
import tv  # noqa: E402
from home import at_home, our_name  # noqa: E402
from say import Say  # noqa: E402

STATE = os.path.join(HERE, "state")
COOKIE = "batocera_phone"
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/page.js": ("page.js", "text/javascript; charset=utf-8"),
    "/page.css": ("page.css", "text/css; charset=utf-8"),
    "/icon.png": ("icon.png", "image/png"),
    "/tmdb.svg": ("tmdb.svg", "image/svg+xml"),
    "/manifest.json": ("manifest.json", "application/manifest+json"),
    "/regular.ttf": ("regular.ttf", "font/ttf"),
    "/bold.ttf": ("bold.ttf", "font/ttf"),
}
RULES = (
    "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; connect-src 'self'; manifest-src "
    "'self'; "
    "img-src 'self' https://image.tmdb.org; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
KINDS = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}
BY_HAND = "/userdata/system/services/phone_remote code"         # gives a code on a box that cannot show one
OLD = 30 * 86400         # seconds: nobody goes on with what is older than that, on a TV's home screen
# what a browser says of itself, and what it is called in the list of the phones. The first one that is there counts
KINDS_OF_PHONE = ("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("(", "Computer")
BROWSERS = (
    ("SamsungBrowser", "Samsung Internet"),
    ("Edg", "Edge"),
    ("Firefox", "Firefox"),
    ("Chrome", "Chrome"),
    ("Safari", "Safari"),
)
# questions at once, from one address, and the seconds one may take to arrive. A browser asks six at once
MOST, EACH, ARRIVES = 96, 32, 15


def phone_name(agent):
    """What to call a phone in the list: its model where it says one, as the app does and some browsers; Chrome says "K"
    for every phone. No regular expression goes over all of it: anybody at home may send it, and while Python looks
    through one no other thread of the service gets a turn"""
    agent = (agent or "")[:300]
    if re.fullmatch(r"TV home screen/[0-9.]+", agent): return "TV home screen"
    said = [
        part.strip()
        for part in agent.partition("(")[2]
        .partition(") AppleWebKit" if ") AppleWebKit" in agent else ")")[0]
        .split(";")
    ]
    app = "wv" in said
    first = lambda signs, otherwise: next((name for sign, name in signs if sign in agent), otherwise)
    kind = first(KINDS_OF_PHONE, "Phone"); browser = "" if app else first(BROWSERS, "")
    if kind == "Android":
        about = [
            part.partition(" Build/")[0].strip()
            for part in said
            if part not in ("wv", "U", "K", "Mobile", "Tablet")
            and not part.startswith(("Linux", "Android", "rv:"))
            and not re.fullmatch("[a-z]{2}[-_][A-Za-z]{2}", part)
        ]
        if about and (model := settings.clean(about[-1])[:30]) and model != "K": kind = model
        elif app: browser = "app"
    return (kind + " " + browser).strip()


class No(Exception):
    """an answer that is not what was asked for"""
    def __init__(self, status, **said): self.status, self.said = status, said


class Remote:
    """what the page can ask for"""
    def __init__(self, state=STATE, games=None, jobs_=None, phones_=None, show_code=None, tv_=None, films=None):
        os.makedirs(state, mode=0o700, exist_ok=True)
        self.games = games or library.GameList(state)
        self.phones = phones_ or phones.Phones(state)
        self.jobs = jobs_ or jobs.Jobs(lambda rom: (self.games.by_path(rom) or {}).get("name"))
        self.tv, self.films = tv_ or tv.Tv(state), films or library.Films()
        self.home, self.pictured = home.Home(state), ("", ("", ""))
        self.recent_file = os.path.join(state, "recent.json")
        self.show_code = show_code or code_on_tv
        self.recent_lock = threading.Lock()

    # ---- asking

    def state(self, _=None):
        self.look_for_tv()
        return {
            **self.jobs.state(),
            "tv": self.tv.state() if settings.get("tv") != "none" else {"paired": False, "near": False},
            "films": self.films(),
            "kodi": self.kodi(),
        }

    def on(self, _=None):
        """What is on, all in one small answer: for the app's controls on the lock screen, while its page is closed.
        With its picture, with whose volume the buttons move, and how loud that is. The TV is not asked while nothing is
        on: that would keep a line to it open. This does not count as a use of the phone"""
        said = self.jobs.state(); now, loud, level, most = said["now"], "box", None, 100
        if now["key"]:
            tv_ = self.tv.state() if settings.get("tv") != "none" and settings.get("volume") != "box" else {}
            # as on the page: the box's only when the TV has said that it is off
            if tv_.get("paired") and (tv_.get("on") or not tv_.get("there")):
                loud, level, most = "tv", tv_.get("volume"), tv_.get("most") or 100
            else: level = box.level(now["place"])
        picture, wide = self.shown(now)
        return {**said, "picture": picture, "wide": wide, "loud": loud, "level": level, "most": most, **self.far(now)}

    def far(self, now):
        """{"film": how far it is} or, for a game, {"under": its console}. An app from before 1.5 does not look at it"""
        if now["place"] == "game":
            game = self.games.by_path(now["key"][5:]); return {"under": self.game(game)["under"] if game else ""}
        # not asked twice: the app waits five seconds for all of it, and keeps its bar when this is missing once
        try: return {"film": box.film() if now["key"] else None}
        except box.Silent: return {"film": None}

    def shown(self, now):
        """the addresses of the picture of what is on, as search() has them, and of a wide one. Looked for until there
        is one, then kept until something else is on"""
        key = now["key"]
        if key and self.pictured[0] != key:
            if now["place"] == "game":
                game = self.games.by_path(key[5:])
                found = self.game(game)["picture"] if game and self.games.picture(game) else "", ""
            else:
                try: found = [poster(p) if p.startswith("https://image.tmdb.org/") else "" for p in box.art()]
                except box.Silent: return "", ""
                found[1] = found[1].replace("/w342/", "/w780/")          # it fills the player
            if not any(found): return "", ""
            self.pictured = key, found
        return self.pictured[1] if key else ("", "")

    def kodi(self): return self.films() or box.kodi_here()          # its keys are good for a Kodi without films too

    def look_for_tv(self, opened=False): settings.get("tv") == "none" or self.tv.look(opened)

    def beside(self): return self.tv.show_box if settings.get("tv") == "play" else None

    def recent(self, ask=None):
        """what was started last, by anybody or by this phone, and a game to try when that is nothing"""
        self.look_for_tv(True)
        rows, had, own, phone = [], set(), settings.get("recent_own"), (ask or {}).get("phone", "")
        for r in self._recent():
            if (r["kind"], r["id"]) in had or own and r.get("by") != phone or r["kind"] != "game" and not self.films():
                continue
            had.add((r["kind"], r["id"])); rows.append({k: v for k, v in r.items() if k not in ("by", "when")})
        most = settings.get("recent"); rows = rows[:most]
        if not most: self.forget_recent()
        # only when the page is opened: nothing is put above a list that somebody looks at
        news = {"new": self.phones.news(phone)} if (ask or {}).get("new") == "1" else {}
        return {
            **news,
            "recent": rows,
            "game": None if rows else self.games.example(own or not most),
            "again": self.again(most, phone if own else None) if most and settings.get("continue") else [],
        }

    def again(self, most, phone=None):
        """where somebody left off: films and episodes that were stopped half way, and the games played last, whoever
        started them. phone: only what this one started"""
        its, all_ = self.its(phone), most if phone is None else 1000
        films = (
            [
                {k: v for k, v in {**r, "picture": poster(r["picture"])}.items() if k != "when"}
                for r in known.half_way(all_)
                if its(r["kind"], r["id"], r["when"])
            ]
            if self.films()
            else []
        )
        games = [self.game(g) for g in self.games.last(all_) if its("game", g["id"], library.ended(g))]
        return [
            {"label": label, "rows": rows[:most]}
            for label, rows in ((Say("go_on_watching"), films), (Say("go_on_playing"), games))
            if rows
        ]

    def its(self, phone):
        """was a thing started by this phone? Stopped within a day of its start here: later it was somebody else. phone
        None: everything is everybody's"""
        mine = {
            (r["kind"], r["id"]): r["when"]
            for r in self._recent()
            if r.get("by") == phone and isinstance(r.get("when"), (int, float))
        }
        return lambda kind, id_, when: phone is None or -600 < when - mine.get((kind, id_), when + 1e9) < 86400

    def last(self, ask):
        """for a TV's home screen, which asks when it is seen: what is on, or else the one film or episode and the one
        game to go on with. ago: seconds, by our clock and not the TV's; None when ours makes no sense. The pictures lie
        on this box"""
        state = self.jobs.state(); on, job = state["now"], state["job"]; busy = bool(job) and job["state"] == "working"
        said = {"on": None, "rows": [], "job": job and {k: job[k] for k in ("name", "state", "text", "age")}}
        if on["key"]:
            game = self.games.by_path(on["key"][5:]) if on["place"] == "game" else None
            return {
                **said,
                "on": {
                    "kind": "game" if on["place"] == "game" else "film",
                    "name": on["name"],
                    "paused": on["paused"],
                    "starting": False,
                    "picture": self.game(game)["picture"] if game else "",
                },
            }
        if busy: return {**said, "on": {"kind": "", "name": job["name"], "paused": False, "starting": True}}
        if not settings.get("recent") or not settings.get("continue"): return said
        phone = ask.get("phone", "") if settings.get("recent_own") else None
        its, all_, now = self.its(phone), 1 if phone is None else 1000, time.time()
        films = (
            [r for r in known.half_way(all_) + known.next_ones() if its(r["kind"], r["id"], r["when"])]
            if self.films()
            else []
        )
        rows = [
            {
                **{k: r[k] for k in ("kind", "id", "name", "season", "episode", "at", "when") if k in r},
                "under": "",
                "picture": "api/still?kind=%s&id=%d" % (r["kind"], r["id"]),
            }
            for r in sorted(films, key=lambda r: r["when"], reverse=True)[:1]
        ]
        rows += [
            {**self.game(g), "when": library.ended(g)}
            for g in self.games.last(all_)
            if its("game", g["id"], library.ended(g))
        ][:1]
        for r in rows: ago = int(now - r.pop("when")); r["ago"] = ago if ago >= 0 and now > phones.BUILT else None
        return {**said, "rows": [r for r in rows if r["ago"] is None or r["ago"] < OLD]}

    def forget_recent(self):
        with self.recent_lock:
            try: os.remove(self.recent_file)
            except OSError: pass

    def _recent(self):
        return [
            r
            for r in library.read(self.recent_file, [])
            if isinstance(r, dict)
            and {"kind", "id", "name", "under", "picture"} <= r.keys()
            and isinstance(r["kind"], str)
            and isinstance(r["id"], (str, int))
        ]

    def search(self, ask):
        """in=games answers at once, in=films asks TMDb. filter=1: only what the filter lets through, and something
        typed is not needed"""
        wish = match.Wish(ask.get("q", ""))
        if ask.get("filter") == "1": return self.sift(wish, ask)
        said = {"want": wish.want, "groups": []}
        best = lambda kind, score: score + (5 if wish.hint == kind else 0)
        if not wish.ways: return said
        if ask.get("in") == "films":
            if wish.system or not self.films(): return said
            try: found = library.find_films(wish, language=say.at_tmdb(ask["language"]))
            except library.NoFilms: raise No(502, error=Say("no_tmdb")) from None
            for kind, label in (("movie", Say("movies")), ("show", Say("shows"))):
                rows = [self.film(t, wish) for _, t in found.get(kind, [])]
                if rows:
                    said["groups"].append(
                        {"label": label, "kind": kind, "best": best(kind, found[kind][0][0]), "rows": rows}
                    )
        elif not wish.only_shows:
            found = self.games.fresh().find(wish)
            if found:
                said["groups"].append(
                    {
                        "label": Say("games"),
                        "kind": "game",
                        "best": best("game", found[0][0]),
                        "rows": [self.game(g) for _, g in found],
                    }
                )
        return said

    def sift(self, wish, ask):
        """games by players, system and never=1; films by kind, decade, short=1 and never=1"""
        never = ask.get("never") == "1" and self.open()
        group = lambda label, kind, rows: {
            "want": wish.want,
            "groups": [{"label": label, "kind": kind, "best": 0, "rows": rows}] if rows else [],
        }
        # signs that nothing here is called by
        if ask.get("q", "").strip() and not wish.ways: return group("", "", [])
        if ask.get("in") == "games":
            players, system = number(ask.get("players"), range(100)) or 0, ask.get("system")
            keep = (
                lambda g: g.get("players", 0) >= players
                and (not system or g["system"] == system)
                and not (never and library.played(g))
            )
            games = self.games.fresh()
            return group(
                Say("games"),
                "game",
                [self.game(g) for g in ([g for _, g in games.find(wish, 24, keep)] if wish.ways else games.look(keep))],
            )
        kind = "show" if ask.get("kind") == "show" else "movie"
        decade = number(ask.get("decade"), range(1900, 2100, 10))
        short = ask.get("short") == "1" and ask.get("kind") != "show"
        if not self.films(): return group("", kind, [])
        try: seen = known.seen()[kind] if never else ()
        except sqlite3.Error: raise No(502, error=Say("failed")) from None
        begin, end = library.years(decade) if decade else (0, 9999)
        keep = lambda t: t["id"] not in seen and (not decade or begin <= (t["year"] or 0) <= end)
        language = say.at_tmdb(ask["language"])
        try:
            if wish.ways:
                rows = library.find_films(wish, language=language, kinds=(kind,), keep=keep, most=20).get(kind, [])
                if short: rows = library.short_ones(rows, known.facts("movie", [t["id"] for _, t in rows]))
                rows = [t for _, t in rows]
            else:
                rows = library.browse(kind, language=language, decade=decade, short=short, keep=keep if never else None)
        except library.NoFilms: raise No(502, error=Say("no_tmdb")) from None
        return group(Say("movies" if kind == "movie" else "shows"), kind, [self.film(t, wish) for t in rows])

    @staticmethod
    def open():
        """may a phone be told what was played and seen? "Never played" would tell it, too"""
        return bool(settings.get("recent")) and not settings.get("recent_own")

    def filters(self, _=None):
        """what there is to choose from here, and which of the filters can say something"""
        games = [g for g, _ in self.games.fresh().games]; names = {g["system"]: self.game(g)["under"] for g in games}
        return {
            "consoles": sorted(names.items(), key=lambda n: n[1].lower()),
            "players": any(g.get("players") for g in games),
            "played": self.open(),
            "watched": self.open() and self.films() and known.there(),
        }

    @staticmethod
    def game(g):
        return {
            "kind": "game",
            "id": g["id"],
            "name": g["name"],
            "under": match.SYSTEMS.get(g["system"], (g["system"],))[0],
            "picture": "api/picture?id=" + g["id"],
        }

    @staticmethod
    def film(t, wish=None):
        row = {
            "kind": t["kind"],
            "id": t["id"],
            "name": t["name"],
            "under": str(t["year"] or ""),
            "picture": poster(t["picture"]),
        }
        if t["kind"] == "show" and wish and wish.season is not None:
            row.update(season=wish.season, episode=wish.episode)
        return row

    def show(self, ask):
        try: show = library.Show(whole(ask.get("id")))
        except library.NoFilms: raise No(502, error=Say("no_tmdb")) from None
        return {"seasons": [[n, count] for n, count in sorted(show.seasons.items())], "next": show.next}

    def picture(self, ask):
        game = self.games.by_id(ask.get("id", ""))
        path = game and self.games.picture(game)
        if not path: raise No(404)
        return path

    def still(self, ask):
        """a wide picture of a film or a show, out of what Kodi has shown already: nobody outside is asked"""
        kind, id_ = "movie" if ask.get("kind") == "movie" else "show", whole(ask.get("id"))
        said = known.about(kind, [id_]).get(id_, {})
        path = next(
            (p for p in (library.kept_picture(said.get(n)) for n in ("landscape", "fanart", "poster")) if p), None
        )
        if not path: raise No(404)
        return path

    # ---- doing

    def start(self, ask):
        kind, ready = ask.get("kind"), ask.get("ready") is True
        if kind == "game":
            game = self.games.by_id(str(ask.get("id")))
            if not game: raise No(404, error=Say("no_game"))
            row, work = self.game(game), lambda b: b.start_game(game["path"], game["name"], game["system"])
        elif kind in ("movie", "show") and self.films():
            # a TV's home screen sends no picture: the phones show one all the same
            id_ = whole(ask.get("id")); facts = {} if ask.get("picture") else known.facts(kind, [id_]).get(id_, {})
            row = {
                "kind": kind,
                "id": id_,
                "name": str(ask.get("name") or "Movie")[:200],
                "under": str(ask.get("under") or facts.get("year") or "")[:40],
                "picture": poster(ask.get("picture") or facts.get("picture")),
            }
            if kind == "movie": address, name = box.film_address(movie=id_), row["name"]
            else:
                season, episode = whole(ask.get("season")), whole(ask.get("episode"))
                address = box.film_address(show=id_, season=season, episode=episode)
                name = "%s  S%d E%d" % (row["name"], season, episode)
            go_on = {"resume": True} if ask.get("resume") is True else {}
            work = lambda b: b.start_film(address, name, id_, **go_on)
        else: raise No(400, error=Say("unknown"))
        self.jobs.start(
            row["name"] if kind != "show" else name, work, ready, str(ask.get("stop") or ""), beside=self.beside()
        )
        self.remember(row, ask.get("phone", ""))
        return self.state()

    def remember(self, row, phone=""):
        """by: the phone, for homes where each sees only its own"""
        most, own, counts, keep = settings.get("recent"), settings.get("recent_own"), {}, []
        if not most: return self.forget_recent()
        with self.recent_lock:
            old = [
                r
                for r in self._recent()
                if (r["kind"], r["id"]) != (row["kind"], row["id"]) or own and r.get("by") != phone
            ]
            for r in [{**row, "by": phone, "when": int(time.time())}] + old:
                who = str(r.get("by")) if own else ""; counts[who] = counts.get(who, 0) + 1
                if counts[who] <= most: keep.append(r)
            try: library.write(self.recent_file, json.dumps(keep[:400]))
            except OSError: pass

    def cancel(self, _): self.jobs.cancel(); return {}

    def control(self, ask):
        what = ask.get("what")
        if what == "stop": self.jobs.stop(str(ask.get("stop") or "")); return self.state()
        if what == "pause": box.pause(); return self.state()
        if what in ("louder", "quieter"):
            return {
                "volume": box.volume(settings.get("volume_step") * (1 if what == "louder" else -1), box.look().kind)
            }
        if what == "seek": return self.seek(ask)
        raise No(400, error=Say("unknown"))

    def seek(self, ask):
        """{"to": second} or {"by": seconds}. on: the key of what the phone showed, so that nobody winds the next film"""
        to, by, on = ask.get("to"), ask.get("by"), ask.get("on")
        whole_ = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e6
        if (to is None) == (by is None) or not whole_(by if to is None else to) or to is not None and to < 0:
            raise No(400, error=Say("unknown"))
        if on is not None and (now := self.jobs.now())["key"] != on: raise jobs.Running(now)
        try: return {"at": box.seek(to, by)}
        except (box.Unseekable, box.Silent): raise No(422, error=Say("seek_not")) from None

    def key(self, ask):
        """a key of the remote, for the TV or for the box"""
        key, words = str(ask.get("key")), str(ask.get("text") or "")[:200]
        if ask.get("to") == "tv":
            if key == "power":                  # the phone says which of the two it wants: what it showed may be old
                if not isinstance(ask.get("on"), bool): raise No(400, error=Say("unknown"))
                if not self.tv.switch(ask["on"]): raise tv.NoTv(Say("tv_silent"))
                return self.state()
            if key == "text" and words: self.tv.type(words)
            # hdmi1: what a page from before version 1.0 says, when it is still open
            elif key in tv.CODES or key in ("input", "hdmi1"): self.tv.press("input" if key == "hdmi1" else key)
            else: raise No(400, error=Say("unknown"))
        elif key == "text" and words: box.write(words)
        elif key in box.KODI_KEYS or key == "home": box.press(key)
        elif key == "menu_open" or key == "kodi" and self.kodi():
            self.go(key == "kodi", str(ask.get("stop") or ""))
            return self.state()
        else: raise No(400, error=Say("unknown"))
        return {}

    def go(self, kodi, stop):
        self.jobs.start(
            Say("kodi" if kodi else "games_menu"),
            (lambda b: b.to_kodi()) if kodi else (lambda b: b.to_menu()),
            stop=stop,
            beside=self.beside(),
        )

    def tv_in(self, ask):
        """let in by the TV: without a code it shows one"""
        if ask.get("code"): self.tv.let_in(str(ask["code"])[:12])
        else: self.tv.ask_in()
        return self.state()

    def inputs(self, _): return {"input": self.tv.input()[0], "found": self.tv.plug()}

    def input(self, ask):
        """the TV's input that the box is on. {"input": 2, "way": 0} tries one, {"works": true} keeps it, {"works":
        false} gives up"""
        if isinstance(ask.get("works"), bool): self.tv.keep_input(ask["works"]); return self.state()
        n, way = ask.get("input"), ask.get("way", 0)
        if type(n) is not int or n not in tv.INPUTS or type(way) is not int: raise No(400, error=Say("unknown"))
        try: return {"ways": self.tv.try_input(n, way)}
        except ValueError: raise No(400, error=Say("unknown")) from None

    def look(self, _): return accent.state()

    def choose_look(self, ask):
        try: return accent.choose(ask.get("accent"))
        except ValueError: raise No(400, error=Say("no_color")) from None
        except accent.No as e: print("colour: %s" % e, flush=True); raise No(502, error=Say("not_saved")) from None

    def sheet(self, ask): return sheet.said(self, ask["wants"])

    def change(self, ask):
        """one line of the sheet. sure: also when phones need a new code for it"""
        try: sheet.change(self, str(ask.get("name")), ask.get("value"), ask.get("sure") is True)
        except ValueError: raise No(400, error=Say("unknown")) from None
        except sheet.Loses as e: raise No(409, lose=e.args[0]) from None
        except (OSError, accent.No) as e:
            print("setting: %s" % e, flush=True)
            raise No(502, error=Say("not_saved")) from None
        return self.sheet(ask)

    def who(self, ask): return {"phones": self.phones.list(ask["phone"])}

    def change_who(self, ask):
        """{id, name} calls a phone something else; {id, forget} puts it out, the one that asks only with here: true;
        {seen: [id]}: this one has heard of these new ones"""
        if isinstance(ask.get("seen"), list): self.phones.heard(ask["phone"], ask["seen"]); return {}
        id_, name = ask.get("id"), ask.get("name")
        if ask.get("forget") is True:
            if id_ == ask["phone"] and ask.get("here") is not True: raise No(409, here=True)
            done = self.phones.drop(id_)
        elif isinstance(name, str) and settings.clean(name):
            try: done = self.phones.rename(id_, settings.clean(name))
            except ValueError: raise No(400, error=Say("name_taken")) from None
        else: raise No(400, error=Say("unknown"))
        if not done: raise No(404, error=Say("no_phone"))
        return self.who(ask)

    GET = {
        "/api/state": state,
        "/api/on": on,
        "/api/recent": recent,
        "/api/search": search,
        "/api/show": show,
        "/api/picture": picture,
        "/api/look": look,
        "/api/input": inputs,
        "/api/filters": filters,
        "/api/settings": sheet,
        "/api/phones": who,
        "/api/last": last,
        "/api/still": still,
    }
    POST = {
        "/api/start": start,
        "/api/cancel": cancel,
        "/api/control": control,
        "/api/key": key,
        "/api/tv": tv_in,
        "/api/input": input,
        "/api/look": choose_look,
        "/api/settings": change,
        "/api/phones": change_who,
    }


def whole(text):
    """a number from the phone, for an address of Fen Light's"""
    if isinstance(text, bool) or not re.fullmatch(r"[0-9]{1,9}", str(text)): raise No(400, error=Say("unknown"))
    return int(text)


def number(text, of):
    """a number of a filter, or None"""
    return int(text) if re.fullmatch("[0-9]{1,4}", str(text)) and int(text) in of else None


def poster(path):
    """the address of a TMDb picture from its name, or from the address itself"""
    hit = re.search(r"/([A-Za-z0-9_-]+\.(?:jpg|png|webp))$", path or "")
    return "https://image.tmdb.org/t/p/w342/" + hit[1] if hit else ""


def code_on_tv(code, title): return code_card(code, title) or code_message(code, title)


def code_message(code, title):
    """without the card (it needs X and Qt, which not every Batocera has): as a message of Kodi's or of the games menu's
    own. Not over a game"""
    place, words = box.look().kind, code[:len(code) // 2] + " " + code[len(code) // 2:]
    try:
        if place == "kodi":
            return (
                box.rpc("GUI.ShowNotification", {"title": title, "message": words, "displaytime": phones.LASTS * 1000})
                == "OK"
            )
        if place == "menu": box.ask_menu("/messagebox", title + "\n\n" + words, 4); return True
    except (OSError, box.Silent): pass
    return False


def code_card(code, title):
    """a card with the code, over whatever is on the TV. A program of its own: it goes by itself"""
    try:
        card = subprocess.Popen(
            [sys.executable, "-I", os.path.join(HERE, "code_card.py"), str(phones.LASTS)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError: return False
    try:
        card.stdin.write(("%s\n%s\n" % (code, title)).encode()); card.stdin.close()
        # it says so once it is drawn
        return bool(select.select([card.stdout], [], [], 8)[0]) and card.stdout.readline().strip() == b"up"
    except OSError: return False
    finally:
        card.stdout.close(); threading.Thread(target=card.wait, daemon=True).start()


def handler(remote):
    class Handler(http.server.BaseHTTPRequestHandler):
        timeout, server_version, sys_version = 20, "remote", ""

        def do_GET(self): self.answer(self.get)
        def do_POST(self): self.answer(self.post)

        def answer(self, how):
            self.token = None
            try:
                if not at_home(self.client_address[0]) or not our_name(self.headers.get("Host")): raise No(403)
                try: where = urllib.parse.urlsplit(self.path)
                except ValueError: raise No(400) from None
                how(where)
            except No as e: self.tell(e.said, e.status)
            except tv.NoTv as e: self.tell({"error": e.args[0]}, 502)
            except jobs.Busy: self.tell({"error": Say("still_starting")}, 423)
            except jobs.Running as e: self.tell({"now": e.now}, 409)
            except (ConnectionError, TimeoutError): self.close_connection = True                # the phone is gone
            except Exception as e:                                      # a full disk too: the phone has to hear of it
                print("%r: %.300r" % (self.path.split("?")[0][:80], e), flush=True)
                self.tell({"error": Say("failed")}, 500)

        def wants(self): return say.language(self.headers.get("Accept-Language"))
        def language(self): return settings.speaks() or self.wants()

        def tell(self, said, status=200):
            self.give(json.dumps(say.tell(said, self.language())).encode(), "application/json", status)

        def address(self): return self.client_address[0]

        def let_in(self):
            """read by hand: Python's own reader gives up at the first cookie it does not like, and a browser sends
            those of every other page of the box too"""
            said = re.search(r"(?:^|;) *%s=([A-Za-z0-9_-]{1,100}) *(?:;|$)" % COOKIE, self.headers.get("Cookie", ""))
            said = said[1] if said else ""
            if not remote.phones.known(said): raise No(401)
            return said

        def file(self, name):
            """of the page. Where its name stands in it, the one that somebody has chosen goes; on the narrow button for
            the box the first word of ours is enough"""
            with open(os.path.join(HERE, "page", name), "rb") as f: data = f.read()
            if not name.endswith((".html", ".json")): return data
            called = settings.name(home.host())
            chosen = (html.escape(called) if name.endswith(".html") else json.dumps(called)[1:-1]).encode()
            ours = settings.NAME.encode()
            return (
                data
                if called == settings.NAME
                else re.sub(b"(>)Batocera(?=<)|" + ours, lambda hit: (hit[1] or b"") + chosen, data)
            )

        def get(self, where):
            self.server.arrived(self.connection)
            if where.path in FILES:
                name, kind = FILES[where.path]
                return self.give(self.file(name), kind, keep=604800 if name.endswith(".ttf") else 0)
            if where.path == "/words.js":
                return self.give(
                    (say.for_page(self.language()) + settings.for_page(home.host())).encode(),
                    "text/javascript; charset=utf-8",
                )
            # no secret: a new phone sees it too
            if where.path == "/theme.css":
                return self.give((accent.css() + settings.css()).encode(), "text/css; charset=utf-8")
            # the app asks every address that may be ours
            if where.path == "/api/box": return self.tell(remote.home.said())
            if where.path not in remote.GET: raise No(404)
            token = self.let_in()
            said = remote.GET[where.path](
                remote,
                {
                    **dict(urllib.parse.parse_qsl(where.query)),
                    "language": self.language(),
                    "wants": self.wants(),
                    "phone": phones.mark(token)[:16],
                },
            )
            if where.path in ("/api/picture", "/api/still"):
                with open(said, "rb") as f:
                    return self.give(f.read(), KINDS[said.rsplit(".", 1)[1].lower()], keep=86400)
            # each opening of the page, and once in a while when it stays open: all of its time from now on
            if where.path in ("/api/recent", "/api/state", "/api/last") and (
                remote.phones.used(token) or where.path == "/api/recent"
            ):
                self.token = token
            self.tell(said)

        def post(self, where):
            origin = self.headers.get("Origin")
            # another site's page
            if (
                origin
                and origin != "http://" + self.headers["Host"]
                or self.headers.get_content_type() != "application/json"
            ):
                raise No(403)
            size = self.headers.get("Content-Length", "")
            if not re.fullmatch(r"[0-9]{1,4}", size) or int(size) > 4096: raise No(413)
            body = self.rfile.read(int(size)); self.server.arrived(self.connection)
            try: ask = json.loads(body or b"{}")
            except (ValueError, RecursionError): raise No(400) from None
            if not isinstance(ask, dict): raise No(400)
            if where.path == "/api/pair":
                code = remote.phones.new_code(self.address())
                if not code:
                    raise No(
                        429,
                        error=Say("code_day" if remote.phones.worn_out(self.address()) else "code_ten"),
                        by_hand=BY_HAND,
                    )
                # whose code it is, when two are let in at once
                who = re.sub(r"[^\w .()+-]", "", phone_name(self.headers.get("User-Agent")))[:18].strip()
                if not remote.show_code(
                    code,
                    Say("phone_remote").told(self.language()) + (" \u00b7 " + who if who not in ("", "Phone") else ""),
                ):
                    remote.phones.take_back(code)
                    raise No(502, error=Say("code_not"), by_hand=BY_HAND)
                return self.give(b"{}", "application/json")
            if where.path == "/api/code":
                self.token = remote.phones.let_in(
                    ask.get("code"), phone_name(self.headers.get("User-Agent")), self.address()
                )
                if not self.token:
                    waits = remote.phones.waits(self.address())
                    raise No(
                        403,
                        error=(
                            Say("code_day")
                            if not waits and remote.phones.worn_out(self.address())
                            else Say("code_wrong" if waits else "code_old")
                        ),
                    )
                return self.give(b"{}", "application/json")
            if where.path == "/api/known":
                proof = remote.phones.prove(
                    str(ask.get("who")), str(ask.get("sign"))[:64], "%s:%d" % self.connection.getsockname()[:2]
                )
                if not proof: raise No(404)
                return self.tell({"proof": proof})
            if where.path not in remote.POST: raise No(404)
            token = self.let_in()
            self.tell(remote.POST[where.path](remote, {**ask, "wants": self.wants(), "phone": phones.mark(token)[:16]}))

        def give(self, data, kind, status=200, keep=0):
            self.send_response(status)
            for name, value in (
                ("Content-Type", kind),
                ("Content-Length", str(len(data))),
                ("Content-Security-Policy", RULES),
                ("X-Content-Type-Options", "nosniff"),
                ("Referrer-Policy", "no-referrer"),
                ("Cross-Origin-Resource-Policy", "same-origin"),
                (
                    "Cache-Control",
                    "private, max-age=%d" % keep if keep else "no-store" if kind == "application/json" else "no-cache",
                ),
            ):
                self.send_header(name, value)
            if self.token and status == 200:
                self.send_header(
                    "Set-Cookie",
                    "%s=%s; Max-Age=%d; Path=/; HttpOnly; SameSite=Strict"
                    % (COOKIE, self.token, remote.phones.lasts()),
                )
            try: self.end_headers(); self.wfile.write(data)
            except OSError: self.close_connection = True

        # Python's own page repeats what was asked, without our rules
        def send_error(self, status, *_):
            self.token, self.close_connection = None, True
            self.give(b"{}", "application/json", status)

        def log_message(self, *_): pass
    return Handler


class Server(http.server.ThreadingHTTPServer):
    """Every question is a thread. One that comes a letter at a time would hold its thread for good, and enough of them
    the whole service: so a question has to be there in time, and nobody has more than a share of them. Who is not at
    home does not even get a thread"""
    daemon_threads, request_queue_size = True, 32

    def __init__(self, *said): self.open, self.counting = {}, threading.Lock(); super().__init__(*said)

    def verify_request(self, line, address):
        with self.counting:
            if not at_home(address[0]) or sum(who == address[0] for who, _ in self.open.values()) >= EACH: return False
            # the one that has been silent longest makes room: a real question is there at once
            if len(self.open) >= MOST:
                silent = next((c for c, (_, end) in self.open.items() if end), None)
                if not silent: return False
                self.open.pop(silent); self.wake(silent)
            self.open[line] = address[0], time.monotonic() + ARRIVES; return True

    def arrived(self, line):
        """the whole question is there: the answer may take its time"""
        with self.counting:
            if line in self.open: self.open[line] = self.open[line][0], None

    def service_actions(self):
        with self.counting: late = [line for line, (_, end) in self.open.items() if end and time.monotonic() > end]
        for line in late: self.wake(line)

    @staticmethod
    def wake(line):
        """ends it for the thread that listens on it"""
        try: line.shutdown(socket.SHUT_RDWR)
        except OSError: pass

    # a line that broke, or nonsense on it: the log is for what we do wrong
    def handle_error(self, *_): pass

    def shutdown_request(self, line):
        with self.counting: self.open.pop(line, None)
        super().shutdown_request(line)


def address():
    """of the page"""
    try: here = tv.our_address()
    except OSError: here = home.host() + ".local"           # no network just now
    return "http://%s:%d" % (here, settings.get("port"))


def main(argv):
    if argv == ["serve"]:
        remote = Remote()
        try: server = Server(("0.0.0.0", remote.home.port), handler(remote))
        except OSError as e:
            print("port %d: %s. Another one: remote.py set port 8097" % (remote.home.port, e), flush=True)
            return 1
        remote.home.announce(); threading.Thread(target=remote.home.listen, daemon=True).start()
        threading.Thread(target=remote.games.fresh, daemon=True).start()
        server.serve_forever()
    elif argv == ["address"]: print(address())
    elif argv == ["settings"] or argv[:1] == ["set"] and len(argv) > 2:
        if os.path.isdir(STATE): home.Home(STATE)               # what stood elsewhere before is moved first
        if argv[0] == "set": return settings.change(argv[1], " ".join(argv[2:]))
        settings.show()
    elif argv == ["phones"]:
        for m, p in phones.Phones(STATE).all().items(): print("%s  %s  since %s" % (m[:8], p["name"], p["since"]))
    elif argv[:1] == ["forget"] and len(argv) == 2: print("%d forgotten" % phones.Phones(STATE).forget(argv[1]))
    elif argv == ["tv"]:
        there = None if settings.get("tv") == "none" else tv.Tv(STATE).power()
        print({True: "on", False: "off"}.get(there, "unknown"))
    elif argv == ["forget-tv"]:
        tv.Tv(STATE).forget()
        print("Forgotten. Restart the service: batocera-services restart phone_remote")
    elif argv == ["code"]: print("%s  (good for %d minutes)" % (phones.Phones(STATE).box_code(), phones.LASTS // 60))
    elif argv[:1] == ["find"] and len(argv) > 1:
        wish = match.Wish(" ".join(argv[1:]))
        print(
            "ways",
            wish.ways,
            "want",
            wish.want,
            wish.hint or "",
            "episode",
            (wish.season, wish.episode),
            "system",
            wish.system,
        )
        began = time.monotonic(); games = library.GameList(STATE); list_ = games.fresh(); read = time.monotonic()
        for score, g in list_.find(wish, 6): print("%5.1f  %s (%s)" % (score, g["name"], g["system"]))
        print("list %.2f s, search %.2f s" % (read - began, time.monotonic() - read)); began = time.monotonic()
        try:
            for kind, rows in library.find_films(wish).items():
                for score, t in rows[:4]: print("%5.1f  %s %s %s" % (score, kind, t["name"], t["year"]))
        except library.NoFilms: print("no answer from TMDb")
        print("films %.2f s" % (time.monotonic() - began))
    else: print(__doc__); return 2
    return 0


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
