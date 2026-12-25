"""the page on this computer, with a make-believe box behind it: python tests/demo.py [port]. Lets everybody in; answers
this computer only
--tv: the TV is connected; --closed: this phone is new; --recent: something was started before; --again: something was
played and stopped half way; --state <folder>: the same box as last time
--forest: batocera-forest and the Forest theme of Kodi are there, for the settings; --phones: others were let in;
--games: a box without films; --no-tv: a home without an Android TV; --no-card: the TV cannot show a code. Covers are
drawn here, in the shapes real ones have"""
import json, os, struct, sys, tempfile, threading, time, types, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), "remote"))
import accent, box, jobs, known, library, phones, remote

FILMS = [
    {
        "id": 438631,
        "title": "Dune",
        "release_date": "2021-09-15",
        "vote_count": 14000,
        "poster_path": "/d5NXSklXo0qyIYkgV94XAgMIckC.jpg",
    },
    {
        "id": 693134,
        "title": "Dune: Part Two",
        "release_date": "2024-02-27",
        "vote_count": 7000,
        "poster_path": "/demo-part-two.png",
    },
    {"id": 841, "title": "Dune", "release_date": "1984-12-14", "vote_count": 3000, "poster_path": "/demo-1984.png"},
]
SHOWS = [
    {
        "id": 90228,
        "name": "Dune: Prophecy",
        "first_air_date": "2024-11-17",
        "vote_count": 500,
        "poster_path": "/demo-prophecy.png",
    }
]
world = {"place": box.Place("menu"), "film": None}


def tmdb(path, **more):
    time.sleep(.3)
    if path.startswith("tv/"):
        return {
            "name": "Show",
            "last_episode_to_air": {"season_number": 2, "episode_number": 4},
            "seasons": [{"season_number": 1, "episode_count": 6}, {"season_number": 2, "episode_count": 8}],
        }
    if path.startswith("movie/"): return {"runtime": 90 if int(path[6:]) % 2 else 155}
    if path.startswith("discover/"): return {"results": FILMS if "movie" in path else SHOWS}
    return {
        "results": [
            t
            for t in (FILMS if "movie" in path else SHOWS)
            if set(more["query"].lower().split())
            & set(json.dumps(t).lower().replace('"', " ").replace(":", " ").split())
        ]
    }


class Pretend:
    def __init__(self, over, say, may_stop): self.over, self.say = over, say
    def go(self, *steps):
        for s in steps:
            self.say(s)
            for _ in range(15):
                time.sleep(.1)
                if self.over(): raise box.Over()

    def start_game(self, path, name, system=""):
        self.go("Closing Kodi", "Starting " + name)
        world.update(place=box.Place("game", path, 5), film=None)

    def start_film(self, address, name, tmdb, resume=False):
        self.go("Opening Kodi", "Finding " + name)
        world.update(place=box.Place("kodi"), film={"name": name, "paused": False})

    def stop(self): self.go("Closing the game"); world.update(place=box.Place("menu"), film=None)


COVERS = tempfile.mkdtemp()
# the others stand upright, as a film's poster does
SHAPES = {
    "snes": (300, 212),
    "n64": (300, 212),
    "gb": (240, 240),
    "gbc": (240, 240),
    "gba": (240, 240),
    "psx": (240, 240),
    "nds": (260, 236),
    "3ds": (260, 236),
}


def cover(name, shape=(200, 292)):
    """a stand-in for a box: a ground, a large shape and a band, in colours that come from the name"""
    file = os.path.join(COVERS, "%08x-%d.png" % (zlib.crc32(name.encode()), shape[1]))
    if os.path.exists(file): return file
    n, (w, h) = zlib.crc32(name.encode()), shape
    ground, shaped, band = [
        ((70, 92, 120), (196, 164, 98), (30, 38, 52)),
        ((142, 62, 48), (228, 196, 150), (52, 24, 22)),
        ((52, 98, 82), (214, 206, 172), (22, 40, 36)),
        ((214, 200, 170), (128, 60, 52), (48, 44, 40)),
        ((40, 44, 66), (182, 92, 70), (222, 214, 196)),
        ((150, 122, 64), (44, 50, 58), (232, 224, 204)),
        ((104, 74, 104), (222, 178, 132), (38, 28, 42)),
        ((60, 60, 58), (150, 166, 150), (24, 24, 24)),
    ][n % 8]
    x0, y0, r = w * (.3 + n / 8 % 5 / 10), h * (.35 + n / 40 % 3 / 10), min(w, h) * (.28 + n / 120 % 3 / 12)
    inside = [
        lambda x, y: (x - x0) ** 2 + (y - y0) ** 2 < r * r,
        lambda x, y: abs(x - x0) + abs(y - y0) < r * 1.2,
        lambda x, y: y > y0 and abs(x - x0) < (y - y0) * 0.8,
    ][n // 8 % 3]
    rows = b"".join(
        b"\0" + b"".join(bytes(band if y > h * 0.8 else shaped if inside(x, y) else ground) for x in range(w))
        for y in range(h)
    )
    part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    with open(file, "wb") as f:
        f.write(
            b"\x89PNG\r\n\x1a\n"
            + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + part(b"IDAT", zlib.compress(rows))
            + part(b"IEND", b"")
        )
    return file


library.ask_tmdb = tmdb
library.find_films.__defaults__ = (tmdb,)
library.Show.__init__.__defaults__ = (tmdb, lambda i: (None, [(1, 2)]))
loud = {"level": 60}
box.level = lambda kind: loud["level"]
box.volume = lambda by, kind: loud.update(level=max(0, min(100, loud["level"] + by))) or loud["level"]
box.art = lambda: (next(
    (
        "https://image.tmdb.org/t/p/w780" + t["poster_path"]
        for t in FILMS
        if world["film"] and t["title"] == world["film"]["name"]
    ),
    "",
), "")


class Reel:
    """how far the make-believe film is"""
    def __init__(self, length=9320, at=0): self.length, self.at_, self.since, self.film, self.waits = length, at, time.time(), None, False
    def at(self):
        """begins anew with another film"""
        if self.film is not world["film"]: self.film, self.at_, self.since = world["film"], self.at_, time.time()
        run = 0 if world["film"]["paused"] or self.waits else time.time() - self.since
        return min(self.at_ + run, self.length or 1e9)
    def set(self, at): self.at(); self.at_, self.since = at, time.time()


reel = Reel()


def film():
    if not world["film"]: return None
    name, _, number = world["film"]["name"].partition("  "); at = reel.at()
    title, under = (reel.title or name, name + " \u00b7 " + number) if number else (name, "")
    return {"title": title, "under": under, "at": round(at, 1) if reel.length else 0, "length": reel.length,
            "seek": bool(reel.length), "waits": reel.waits}


def kodi(method, params=None):
    if method == "Player.Seek": t = params["value"]["time"]; reel.set(box.seconds(t))


def pause():
    if world["film"]: at = reel.at(); world["film"].update(paused=not world["film"]["paused"]); reel.set(at)


reel.title = "Pasta"
box.film, box.player, box.rpc, box.pause = film, lambda: 1 if world["film"] else None, kodi, pause
state = sys.argv[sys.argv.index("--state") + 1] if "--state" in sys.argv else tempfile.mkdtemp()
os.makedirs(state, exist_ok=True)
accent.FILE, accent.COMMAND = os.path.join(state, "forest.json"), ""
games = library.GameList(state, lambda p: "[]", set)
real = os.path.join(HERE, "real", "games.json")
games.games = library.match.Games(
    library.read(
        real, [{"id": "a", "name": "Tetris", "system": "gb", "path": "/r/Tetris.gb", "favorite": False, "plays": 0}]
    )
)
for n, (g, _) in enumerate(games.games.games):
    g.setdefault("rating", zlib.crc32(g["name"].encode()) % 20 / 20)
    g.setdefault("players", zlib.crc32(g["name"].encode()[::-1]) % 5)
def played(title, at, **more):
    for g, _ in games.games.games:
        if g["name"].startswith(title):
            g.update(
                plays=3, seconds=4000, last=time.strftime("%Y%m%dT200000", time.localtime(time.time() - at * 86400))
            )
            break
if "--again" in sys.argv:
    for n, title in enumerate(
        ("Super Mario Sunshine", "Tetris", "GoldenEye 007", "Super Mario World", "Mario Kart 64")
    ):
        played(title, 1 + n)
    known.half_way = lambda most: [
        {
            "kind": "movie",
            "id": 438631,
            "name": "Dune",
            "under": "2021",
            "picture": "https://image.tmdb.org/t/p/w780" + FILMS[0]["poster_path"],
            "at": 46,
            "when": time.time() - 7200,
        },
        {
            "kind": "show",
            "id": 136315,
            "name": "The Bear",
            "under": "2022",
            "picture": "/demo-bear.png",
            "at": 21,
            "when": time.time() - 90000,
            "season": 2,
            "episode": 3,
        },
        {
            "kind": "movie",
            "id": 914,
            "name": "The Great Dictator",
            "under": "1940",
            "picture": "/demo-dictator.png",
            "at": 80,
            "when": time.time() - 200000,
        },
    ][:most]
else: known.half_way = lambda most: []
known.next_ones = lambda: []
known.about = lambda kind, ids: {i: {"fanart": "still %s" % i} for i in ids}
library.kept_picture = lambda url: url and cover(url, (320, 180))
known.seen = lambda: {"movie": {841}, "show": set()}; known.facts = lambda kind, ids: {}; known.there = lambda: True
# one in nine has no picture
games.picture = lambda g: (
    None
    if zlib.crc32(g["name"].encode()) % 9 == 0 and g["system"]
    else cover(g["name"], SHAPES.get(g["system"], (200, 292)))
)
at_tmdb, by_id = remote.poster, games.by_id
remote.poster = lambda path: (
    "api/picture?id=" + path[path.index("demo-") :] if "demo-" in (path or "") else at_tmdb(path)
)
games.by_id = lambda i: {"name": i, "system": ""} if i.startswith("demo-") else by_id(i)
box.look, box.playing = lambda: world["place"], lambda: world["film"]
pretend = types.SimpleNamespace(
    now=box.now,
    Box=Pretend,
    Over=box.Over,
    Trouble=box.Trouble,
    someone_there=lambda over: [time.sleep(0.1) for _ in range(80) if not over()] and not over(),
)
class PretendTv:
    on = False
    volume = 23
    paired = "--tv" in sys.argv
    port = 1 if "--tv" in sys.argv else None
    plug = staticmethod(lambda: 2)

    def state(self):
        return {
            "paired": self.paired,
            "near": "--no-tv" not in sys.argv,
            "there": self.paired,
            "on": self.on,
            "app": "",
            "volume": self.volume,
            "most": 100,
            "muted": False,
            "input": self.port,
        }

    def look(self, opened=False): pass
    def input(self): return self.port, "key"
    def try_input(self, n, way): time.sleep(1); print("tv input", n, "way", way, flush=True); self.tried = n; return 3
    def keep_input(self, works): self.port = self.tried if works else 0
    def switch(self, on, seconds=9): time.sleep(.6); self.on = on; return True
    def press(self, key): print("tv", key, flush=True); self.volume += {"louder": 1, "quieter": -1}.get(key, 0)
    def type(self, words): print("tv types", words, flush=True)
    def ask_in(self): time.sleep(.5)
    def let_in(self, code):
        if code != "A1B2C3": raise remote.tv.NoTv("Wrong code")
        self.paired = True
    def show_box(self, over=None): return self.switch(True)


box.press = lambda key: print("box", key, flush=True)
letin = phones.Phones(state, os.path.join(state, "code"))
r = remote.Remote(
    state,
    games,
    jobs.Jobs(lambda rom: (games.by_path(rom) or {}).get("name"), pretend),
    letin,
    lambda code, title: print(title, code, flush=True) or "--no-card" not in sys.argv,
    PretendTv(),
    lambda: "--games" not in sys.argv,
)
if "--closed" not in sys.argv: letin.known = lambda token: "demo"
if "--phones" in sys.argv:
    at = lambda days: time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() - days * 86400))
    phones.BUILT = 0
    four = {
        phones.mark(""): ("Pixel 7", 40, 0),
        phones.mark("b"): ("Android Chrome", 3, 1),
        phones.mark("c"): ("Kitchen tablet", 90, 12),
        phones.mark("d"): ("TV home screen", 5, 0),
    }
    phones.library.write(letin.path, json.dumps({m: {"name": n, "since": at(d)} for m, (n, d, _) in four.items()}))
    phones.library.write(letin.used_file, json.dumps({m: time.time() - u * 86400 for m, (_, _, u) in four.items()}))
    phones.library.write(
        letin.news_file, json.dumps({phones.mark(""): [{"id": phones.mark("b")[:16], "name": "Android Chrome"}]})
    )
if "--recent" in sys.argv:
    for title, system in (
        ("Super Mario Sunshine", "gamecube"),
        ("Tetris", "gb"),
        ("Super Mario World", "snes"),
        ("GoldenEye 007", "n64"),
    ):
        for g in [g for g, _ in games.games.games if g["name"].startswith(title) and g["system"] == system][:1]:
            r.remember(r.game(g))
    r.remember(
        {"kind": "show", "id": 136315, "name": "The Bear", "under": "2022", "picture": "api/picture?id=demo-bear.png"}
    )
    r.remember(
        {
            "kind": "movie",
            "id": 438631,
            "name": "Dune",
            "under": "2021",
            "picture": "https://image.tmdb.org/t/p/w342" + FILMS[0]["poster_path"],
        }
    )
if "--forest" in sys.argv:
    remote.sheet.knows = lambda program: dict.fromkeys(
        ("accent", "text", "motion", "sounds", "clock", "date", "temperature", "language")
        + (("letters", "season_letters") if program == remote.sheet.FOREST else ()),
        "",
    )
port = int(next((a for a in sys.argv[1:] if a.isdigit()), "8096")); r.home.port = port; prove = letin.prove
# what this computer is called by a virtual phone
letin.prove = lambda who, sign, place: prove(who, sign, place.replace("127.0.0.1", "10.0.2.2"))
threading.Thread(target=r.home.listen, args=("127.0.0.1", port), daemon=True).start()
remote.Server(("127.0.0.1", port), remote.handler(r)).serve_forever()
