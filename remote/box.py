"""What the box does and how it is told: the games menu (EmulationStation), a game, Kodi. No web in here."""
import codecs
import glob
import json
import os
import re
import select
import signal
import socket
import struct
import subprocess
import threading
import time
import urllib.parse
import urllib.request

from say import Say

MENU = "http://127.0.0.1:1234"
MENU_SETTINGS = "/userdata/system/configs/emulationstation/es_settings.cfg"
KODI_ENTRY = "/userdata/roms/kodi/Kodi.kodi"            # the hidden entry of the games menu that opens Kodi
ADDONS = "/userdata/system/.kodi/addons/"
FILMS = "plugin.video.fenlight"                         # the add-on that finds and plays a film
# a Kodi with an own theme: this add-on lays a cover over the seconds that Kodi takes to close. When the theme fails,
# Kodi comes up in its stock look
THEME, STOCK = "script.forest.games", "skin.estuary"
LAUNCHERS = "emulatorlauncher", "batocera-launch"       # what starts a game: up to Batocera 43, and from 44 on
UDEV = "/run/udev/data/c13:*"
EVENT = struct.Struct("llHHi")


# ---- what runs

def command(pid, proc="/proc"):
    try:
        with open("%s/%s/cmdline" % (proc, pid), "rb") as f:
            return [w.decode("utf-8", "replace") for w in f.read().split(b"\0")]
    except OSError: return []


def programs(proc="/proc"):
    for pid in filter(str.isdigit, os.listdir(proc)):
        said = command(pid, proc)
        if said and said[0]: yield int(pid), said


def title(rom):
    """a file's name as a person writes it"""
    name = os.path.splitext(os.path.basename(rom.rstrip("/")))[0]
    name = re.sub(r"\s*[(\[][^)\]]*[)\]]", "", name).replace("_", " ").strip()
    name = re.sub(r"^(.+?), (The|A|An)\b", r"\2 \1", name)
    return name.replace(" - ", ": ", 1) or "Game"


class Place:
    """where the box is: "game" (with its file), "kodi", "menu", or "" while it starts"""
    def __init__(self, kind, rom="", pid=0): self.kind, self.rom, self.pid = kind, rom, pid


def look(proc="/proc"):
    menu, kodi = False, False
    for pid, said in programs(proc):
        first = [os.path.basename(w) for w in said[:3]]
        if any(n in first for n in LAUNCHERS):
            after = dict(zip(said, said[1:]))
            if after.get("-system") == "kodi": kodi = True
            else: return Place("game", after.get("-rom", ""), pid)
        elif "kodi.bin" in first or "batocera-kodi" in first: kodi = True
        elif first[0] == "emulationstation": menu = True
    return Place("kodi") if kodi else Place("menu") if menu else Place("")


def family(top, proc="/proc"):
    """the programs under a game's launcher"""
    under = {}
    for pid in filter(str.isdigit, os.listdir(proc)):
        try:
            with open("%s/%s/stat" % (proc, pid)) as f:
                under.setdefault(int(f.read().rsplit(")", 1)[1].split()[1]), []).append(int(pid))
        except (OSError, IndexError, ValueError): pass
    found, left = [], [top]
    while left:
        for pid in under.get(left.pop(), []):
            if not any(
                os.path.basename(w) in ("evmapy", "hotkeygen", "batocera-evmapy") for w in command(pid, proc)[:3]
            ):
                found.append(pid)
                left.append(pid)
    return found


def tell(pids, what):
    for pid in pids:
        try: os.kill(pid, what)
        except OSError: pass


FORCE = getattr(signal, "SIGKILL", 9)
ENDS = (("key", 10), (signal.SIGTERM, 10), (FORCE, 10))
# the key ends the game, not Steam behind it. Steam is asked to end itself: it sends the saves to the cloud before it
# goes
STEAM_ENDS = (("key", 20), ("steam", 60), (signal.SIGTERM, 30), (FORCE, 10))


def leftover(proc="/proc"):
    """Batocera's batocera-steam waits for the end of a game with "tail -f" on Steam's log. When Steam ends without one,
    that stays and holds the launcher for ever. Its number when batocera-steam itself is gone, else None"""
    said = list(programs(proc))
    if any(w.endswith("/batocera-steam") for _, words in said for w in words[:2]): return None
    return next(
        (
            pid
            for pid, words in said
            if words[:2] == ["tail", "-f"] and any("Steam/logs/console_log" in w for w in words)
        ),
        None,
    )


def steam_game(proc="/proc"):
    """does a game run in Steam?"""
    return any("SteamLaunch" in said[:3] for _, said in programs(proc))


def run(*said, wait=3):
    """what a program prints, "" when it fails or takes too long"""
    try:
        return subprocess.run(
            said, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=wait
        ).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError): return ""


# ---- the games menu

def ask_menu(path, body=None, timeout=8):
    """its answer. OSError when it does not answer, which it does not while Kodi is open from the start of the box.
    Never /restart: that restarts the whole box"""
    question = urllib.request.Request(
        MENU + path, None if body is None else os.fsencode(body), {"Content-Type": "text/plain"}
    )
    with urllib.request.urlopen(question, timeout=timeout) as answer: return answer.read()


def menu_free():
    """is the games menu there, with nothing running?"""
    try: return look().kind == "menu" and b"NO GAME" in ask_menu("/runningGame", timeout=3)
    except OSError: return False


def asks_for_bios(system, settings=MENU_SETTINGS):
    """will the menu ask "missing BIOS file(s), launch it anyway?" before a game of this system? It asks this program
    too, and only a file that is not there counts for it, not one that it does not know. False when nobody can tell"""
    try:
        with open(settings, encoding="utf-8", errors="replace") as f:
            if re.search(r'name="CheckBiosesAtLaunch"\s+value="false"', f.read()): return False
    except OSError: pass                                # it is on until somebody switches it off
    ours = False                                        # the word is looked for in all names: "pcengine" has more than one
    for line in run("batocera-systems", "--filter", system, wait=4).splitlines():
        if line.startswith(">"): ours = line[1:].strip() == system
        elif ours and line.startswith("MISSING"): return True
    return False


# ---- Kodi

class Silent(Exception):
    """Kodi is there and does not answer: nobody knows what it plays"""


class Talk:
    """a line to Kodi that stays open. Kodi 21 does not guard its list of lines: when one comes or goes at the very moment
    Kodi tells all of them that something has begun or ended, Kodi is gone (TCPServer.cpp, mended in 22). So no line for
    each question"""

    def __init__(self, port):
        self.s, self.text, self.count = socket.create_connection(("127.0.0.1", port), 2), "", 0
        self.letters = codecs.getincrementaldecoder("utf-8")("ignore")
        self.owed, self.late = None, 0                  # the question that has no answer yet; how often in a row it took too long
        # none of its notices: nobody would read them while nobody asks
        try: self.write("JSONRPC.SetConfiguration", {"notifications": dict.fromkeys(NOTICES, False)})
        except OSError: self.s.close(); raise

    def write(self, method, params):
        self.count += 1
        self.s.sendall(json.dumps({"jsonrpc": "2.0", "id": self.count, "method": method, "params": params}).encode())
        return self.count

    def gone(self):
        """has Kodi hung up since? It does that only when it ends. An answer that came too late may stand before that"""
        try:
            while select.select([self.s], [], [], 0)[0]:
                if not self.hear(): return True
            return False
        except (OSError, ValueError): return True

    def hear(self):
        data = self.s.recv(65536); self.text = (self.text + self.letters.decode(data)).lstrip(); return bool(data)

    def ask(self, method, params):
        """a Kodi that hangs is told nothing more until it has answered: else it does all of it at once when it wakes"""
        if self.owed: self.answer(self.owed)
        self.owed = self.write(method, params); return self.answer(self.owed)

    def answer(self, number):
        """an answer that came too late for the question before has that one's number"""
        while True:
            while self.text:
                try: said, used = json.JSONDecoder().raw_decode(self.text)
                except ValueError: break
                self.text = self.text[used:].lstrip()
                if isinstance(said, dict) and said.get("id") == number: self.owed, self.late = None, 0; return said.get("result")
            try:
                if not self.hear(): raise ConnectionError("Kodi has ended")
            except TimeoutError: self.late += 1; raise


# as Kodi writes them: it says nothing about a name that it does not know, and leaves that one on. The second row is Kodi 22's
NOTICES = (
    "Player", "Playlist", "GUI", "System", "VideoLibrary", "AudioLibrary", "Application", "Input", "PVR", "Other",
    "Info", "Sources", "Files", "Settings",
)
TIRED = 30                                          # questions in a row that a line does not answer, until it is closed
_talks, _talking = {}, threading.Lock()             # {port: the lines that nobody uses just now}


def rpc(method, params=None, port=9090):
    """Kodi's answer, None when it is not there or has nothing to say. Silent when it takes too long"""
    with _talking:
        free = _talks.setdefault(port, [])
        for old in [t for t in free if t.gone()]: free.remove(old); old.s.close()
        free.sort(key=lambda t: t.owed is None); talk = free.pop() if free else None
    try:
        talk = talk or Talk(port)
        said = talk.ask(method, params or {})
    except TimeoutError:                                            # it hangs; one that is not there refuses at once
        # for a minute: this line may be out of step, and a new one is not. Not sooner: a Kodi that hangs is no reason, and
        # when it wakes it would take in and drop all the lines of that time at once
        if talk: _keep(port, talk) if talk.late < TIRED else talk.s.close()
        raise Silent() from None
    except (OSError, ValueError):
        if talk: talk.s.close()
        return None
    _keep(port, talk); return said


def _keep(port, talk):
    with _talking: _talks.setdefault(port, []).append(talk)


def builtin(text, port=9777):
    """a command of Kodi's own. A film is started this way and no other: Player.Open and Addons.ExecuteAddon play it
    again after every stop"""
    body = b"\x01" + text.encode() + b"\0"
    head = b"XBMC\2\0" + struct.pack(">HLLHL", 0x0A, 1, 1, len(body), 8096) + bytes(10)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s: s.sendto(head + body, ("127.0.0.1", port))


def player():
    """the number of Kodi's player, None when nothing plays"""
    found = rpc("Player.GetActivePlayers")
    return found[0]["playerid"] if found else None


def now(name_of=lambda rom: None):
    """what is on: {"place", "name", "paused", "key"}. key is "" when nothing would be lost by starting something
    else"""
    place = look()
    said = {"place": place.kind, "name": "", "paused": False, "key": ""}
    if place.kind == "game": said.update(name=name_of(place.rom) or title(place.rom), key="game:" + place.rom)
    elif place.kind == "kodi":
        for _ in range(2):
            # somebody just picked one at the TV
            try: film = playing() or searching() and {"name": Say("a_video"), "paused": False}; break
            # it may be playing: better to ask than to stop it
            except Silent: film = {"name": Say("kodi"), "paused": False}
        if film: said.update(film); said["key"] = "film:" + film["name"]
    return said


def item(n, *what):
    """what Kodi's player number n says of the thing it plays"""
    return (rpc("Player.GetItem", {"playerid": n, "properties": list(what)}) or {}).get("item", {})


def playing():
    """{"name", "paused"} of what Kodi plays, or None"""
    n = player()
    if n is None: return None
    film = item(n, "title", "showtitle", "season", "episode")
    speed = (rpc("Player.GetProperties", {"playerid": n, "properties": ["speed"]}) or {}).get("speed", 1)
    name = film.get("title") or film.get("label") or Say("video")
    if film.get("showtitle"):
        name = film["showtitle"]
        if film.get("season", -1) >= 0 and film.get("episode", -1) >= 0:
            name += "  S%d E%d" % (film["season"], film["episode"])
    return {"name": name, "paused": speed == 0}


POSTERS, WIDE = ("tvshow.poster", "season.poster", "poster"), ("fanart", "tvshow.fanart", "landscape")


def art():
    """the addresses of a poster and of a wide picture of what Kodi plays, as its add-on gave them, "" for one that is
    not there"""
    n = player(); found = item(n, "art").get("art") or {} if n is not None else {}
    def first(kinds):
        said = next((found[k] for k in kinds if isinstance(found.get(k), str) and found[k]), "")
        # Kodi wraps it: image://https%3a%2f%2f.../
        return urllib.parse.unquote(said[8:].rstrip("/")) if said.startswith("image://") else said
    return first(POSTERS), first(WIDE)


def seconds(time_):
    """of Kodi's {"hours", "minutes", "seconds", "milliseconds"}"""
    said = [time_.get(k, 0) for k in ("hours", "minutes", "seconds", "milliseconds")] if isinstance(time_, dict) else []
    if len(said) != 4 or not all(isinstance(v, int) and v >= 0 for v in said): return 0.0
    return said[0] * 3600 + said[1] * 60 + said[2] + said[3] / 1000


CACHING = "Player.Caching"


def film():
    """How far Kodi's film is, for who shows a bar: {"title", "under", "at", "length", "seek", "waits"}, None when nothing plays.
    length is None for a stream without an end, and then nothing can be wound. An episode has its own name as the title,
    its show and number under it. waits: the picture stands, until enough of it has come"""
    n = player()
    if n is None: return None
    it, how = item(n, "title", "showtitle", "season", "episode"), rpc(
        "Player.GetProperties", {"playerid": n, "properties": ["time", "totaltime", "canseek", "live"]}
    ) or {}
    title, show, under = it.get("title") or it.get("label") or "", it.get("showtitle") or "", ""
    if show:
        numbered = it.get("season", -1) >= 0 and it.get("episode", -1) >= 0
        number = "S%d E%d" % (it["season"], it["episode"]) if numbered else ""
        if title and title != show: under = " \u00b7 ".join(w for w in (show, number) if w)
        else: title, under = show, number
    length = seconds(how.get("totaltime"))
    wound = length > 0 and how.get("canseek") is True and how.get("live") is not True
    return {
        "title": title,
        "under": under,
        "at": round(min(seconds(how.get("time")), length) if wound else 0, 1),
        "length": round(length, 1) if wound else None,
        "seek": wound,
        "waits": bool((rpc("XBMC.GetInfoBooleans", {"booleans": [CACHING]}) or {}).get(CACHING)),
    }


class Unseekable(Exception):
    """nothing plays, or it has no length"""


def last(length):
    """Winding stops so many seconds before the end. The end itself would end the film, and a thumb that slipped there
    needs the time to go back. The app has the same rule (Reel.java)"""
    return min(30, length / 10)


def seek(to=None, by=None):
    """Winds Kodi's film to a second, or by some. Never out of it: forward ends shortly before the end, and never goes
    back for that. Where it is then"""
    now_ = film(); n = player()
    if not now_ or n is None or not now_["seek"]: raise Unseekable()
    at, end = now_["at"], now_["length"] - last(now_["length"])
    want = to if by is None else at + by
    want = max(0, min(want, max(end, at) if by is not None and by > 0 else end))
    ms = int(want * 1000)
    rpc("Player.Seek", {"playerid": n, "value": {"time": {
        "hours": ms // 3600000, "minutes": ms // 60000 % 60, "seconds": ms // 1000 % 60, "milliseconds": ms % 1000
    }}})
    return round(want, 1)


FEN = ("Window(Home).Property(fenlight.starting)", "Window(Home).Property(fenlight.auto_play_movie)")


def kodi_ready():
    """is Kodi up, and Fen Light with it? It reads its settings at the start and holds a curtain over Home until its
    lists are quick"""
    if not has(FILMS): return rpc("JSONRPC.Ping") == "pong"
    said = rpc("XBMC.GetInfoLabels", {"labels": list(FEN)})
    return bool(said) and not said.get(FEN[0]) and bool(said.get(FEN[1]))


def searching(on_top=False):
    """is Fen Light's search window there? It stays until the video really plays"""
    window = "Window.%s(sources_playback.xml)" % ("IsTopMost" if on_top else "IsActive")
    return bool((rpc("XBMC.GetInfoBooleans", {"booleans": [window]}) or {}).get(window))


def asks_to_resume():
    """does Fen Light ask on the TV whether to go on where the film was stopped? By itself it does so after ten
    seconds"""
    label = "Window.Property(window_mode)"
    return searching(on_top=True) and (rpc("XBMC.GetInfoLabels", {"labels": [label]}) or {}).get(label) == "resume"


def playing_number():
    """the TMDb number of the film or show that plays, "" when it does not say"""
    n = player()
    return str((item(n, "uniqueid").get("uniqueid") or {}).get("tmdb", "")) if n is not None else ""


def right_skin():
    """False when the Kodi with the own theme came up without it. Everybody else's Kodi may look as it likes, and which
    skin the theme is for is not our matter"""
    return not has(THEME) or (rpc("Settings.GetSettingValue", {"setting": "lookandfeel.skin"}) or {}).get(
        "value"
    ) not in (None, STOCK)


def has(add_on): return os.path.isdir(ADDONS + add_on)


def kodi_here(): return os.path.exists(KODI_ENTRY)


def films_here(): return kodi_here() and has(FILMS)


def film_address(movie=None, show=None, season=None, episode=None):
    base = "plugin://%s/?mode=playback.media&" % FILMS
    if movie: return base + "media_type=movie&tmdb_id=%d" % movie
    return base + "media_type=episode&tmdb_id=%d&season=%d&episode=%d" % (show, season, episode)


# ---- controllers

def controllers(udev=UDEV):
    """the input devices of the controllers that are awake"""
    found = set()
    for path in glob.glob(udev):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                if "ID_INPUT_JOYSTICK=1" not in f.read(): continue
            minor = int(re.search(r"\d+$", path)[0])
            if minor >= 64: found.add("/dev/input/event%d" % event_number(minor))
        except (OSError, TypeError): pass
    return found


def event_number(minor):
    """/dev/input/event0 is 13:64, up to event31; the next one is event256, which is 13:256"""
    return minor - 64 if minor < 96 else minor


def someone_there(over, udev=UDEV, only=None):
    """wait until a controller wakes or a button of one that is awake is pressed. over(): stop waiting. True when
    somebody is there. only: the buttons that count. Reads beside the programs that have the controllers; takes
    nothing away from them"""
    known, files, looked = controllers(udev), {}, 0.0
    try:
        for path in known: _open(files, path)
        while not over():
            # a stick that is held sends hundreds of lines a second
            if time.monotonic() - looked >= 0.5:
                looked, awake = time.monotonic(), controllers(udev)
                if awake - known: return True
                for gone in known - awake: _close(files, gone)
                known = awake
            ready = select.select(list(files.values()), [], [], 0.5)[0] if files else time.sleep(0.5) or []
            for fd in ready:
                try: data = os.read(fd, EVENT.size * 64)
                except OSError: data = b""
                for *_, kind, code, value in EVENT.iter_unpack(data[:len(data) // EVENT.size * EVENT.size]):
                    if kind == 1 and value == 1 and (only is None or code in only): return True
        return False
    finally:
        for path in list(files): _close(files, path)


def _open(files, path):
    try: files[path] = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    except OSError: pass


def _close(files, path):
    fd = files.pop(path, None)
    if fd is not None: os.close(fd)


class Answer:
    """hears when somebody answers a question of the games menu, on a controller or on the phone's pad. at: when that
    was, None before. A press to one side is none, nor is a controller that wakes"""
    BUTTONS = range(0x120, 0x133)                   # where controllers have OK and Back
    phone = None                                    # the last OK or Back from a phone
    def __init__(self):
        self.began, self.heard, self.over = time.monotonic(), None, threading.Event()
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self):
        while not self.over.is_set():
            awake = controllers()
            if someone_there(self.over.is_set, only=self.BUTTONS) and controllers() <= awake:
                self.heard = time.monotonic()

    @property
    def at(self):
        phone = Answer.phone if Answer.phone and Answer.phone >= self.began else None
        return max((t for t in (self.heard, phone) if t is not None), default=None)

    def close(self): self.over.set()


# ---- volume: the box's own in the menu and in games, Kodi's own in Kodi, as in the quick panel

def level(kind):
    """how loud it is, of 100. None when nobody says"""
    if kind == "kodi":
        try: said = (rpc("Application.GetProperties", {"properties": ["volume"]}) or {}).get("volume")
        except Silent: return None
        return said if isinstance(said, int) else None
    said = run("batocera-audio", "getSystemVolume").strip()
    return int(said) if said.isdigit() else None


def volume(by, kind):
    now_ = level(kind)
    if now_ is None: return None
    to = max(0, min(100, now_ + by))
    if kind == "kodi":
        try: rpc("Application.SetVolume", {"volume": to}); return to
        except Silent: return None
    run("batocera-audio", "setSystemVolume", str(to)); run("batocera-settings-set", "audio.volume", str(to))
    return to


# ---- keys for Kodi and the games menu. A game has its controller

KODI_KEYS = {
    "up": "up",
    "down": "down",
    "left": "left",
    "right": "right",
    "ok": "enter",
    "back": "backspace",
    "menu": "c",
    "play": "space",
}
MENU_KEYS = {
    "up": "KEY_UP",
    "down": "KEY_DOWN",
    "left": "KEY_LEFT",
    "right": "KEY_RIGHT",
    "ok": "KEY_ENTER",
    "back": "KEY_ESC",
    "menu": "KEY_SPACE",
}


class Keyboard:
    """a keyboard that is not there, for the games menu: its web API knows no keys. Goes when it was not used for a
    while"""
    KEEP = 300
    def __init__(self): self.lock, self.ui, self.timer = threading.Lock(), None, None

    def tap(self, name=None):
        """without a name it is only made ready: for a key that must not come late"""
        import evdev                                # only the box has it
        with self.lock:
            if not self.ui:
                self.ui = evdev.UInput(
                    {evdev.ecodes.EV_KEY: [evdev.ecodes.ecodes[n] for n in MENU_KEYS.values()]}, name="phone remote"
                )
                time.sleep(1.5)                     # the menu has to find it first
            for down in (1, 0) if name else ():
                self.ui.write(evdev.ecodes.EV_KEY, evdev.ecodes.ecodes[name], down)
                self.ui.syn()
                time.sleep(0.04)
            if self.timer: self.timer.cancel()
            self.timer = threading.Timer(self.KEEP, self.close); self.timer.daemon = True; self.timer.start()

    def close(self):
        with self.lock:
            if self.ui: self.ui.close(); self.ui = None


keyboard = Keyboard()


def press(key):
    """a key for whatever is on. In Kodi it goes through Kodi's own key map, so it does what a keyboard's key does
    there"""
    kind = look().kind
    try:
        if kind == "kodi":
            (
                rpc("Input.Home")
                if key == "home"
                else rpc("Input.ButtonEvent", {"button": KODI_KEYS[key], "keymap": "KB"}) if key in KODI_KEYS else None
            )
        elif kind == "menu" and key in MENU_KEYS:
            if key in ("ok", "back"): Answer.phone = time.monotonic()       # the first tap takes a moment
            keyboard.tap(MENU_KEYS[key])
    except Silent: pass


def write(words):
    """into the field that is open in Kodi"""
    try: rpc("Input.SendText", {"text": words, "done": True})
    except Silent: pass


# ---- from one place to another

class Trouble(Exception):
    """it did not work; the text is for the phone"""


class Over(Exception):
    """cancelled from the phone"""


class Closed(Over):
    """cancelled, and what was asked for cannot come any more"""


class Box:
    """starts things. One at a time: whoever calls holds the only turn (jobs.py). may_stop: the key of what was on and
    may be stopped, as somebody confirmed it; None for our own start, which may be ended again. Minutes can pass from
    there to the stopping, so it is looked at again right before"""
    def __init__(self, over=lambda: False, say=lambda text: None, may_stop=""):
        self.over, self.say, self.may_stop = over, say, may_stop

    def still_allowed(self):
        key = now()["key"]
        if key and self.may_stop is not None and key != self.may_stop: raise Trouble(Say("other_runs"))

    def cancelled_after(self, there, stop, seconds):
        """what was asked for cannot be called back: wait for it, end it, and only then is the start cancelled"""
        self.over = lambda: False; self.may_stop = None; self.say(Say("cancelling"))
        if self.until(there, seconds): stop()
        raise Over()

    def until(self, true, seconds, step=0.4):
        """wait for something; False when it did not come in time"""
        end = time.monotonic() + seconds
        while True:
            if true(): return True
            if self.over(): raise Over()
            if time.monotonic() >= end: return False
            time.sleep(step)

    def settle(self, seconds): self.until(lambda: False, seconds, min(seconds, 0.4))

    def quit_game(self, place):
        """as the quick panel and the sleep timer do it: the quit key, which lets the game save, and after ten seconds a
        plain request to end. What does not hear that either is ended by force, but never the launcher: it puts the box
        back in order"""
        self.still_allowed(); self.say(Say("closing_game"))
        gone = lambda: (at := look()).kind != "game" or at.pid != place.pid
        self.over = lambda: False                       # a game that was told to end is not left half way
        # one that the quick panel holds still would hear nothing
        tell(family(place.pid), getattr(signal, "SIGCONT", 18))
        for how, seconds in STEAM_ENDS if "/roms/steam/" in place.rom.replace(os.sep, "/") else ENDS:
            if how == "key": run("hotkeygen", "--send", "exit")
            elif how == "steam":
                subprocess.Popen(
                    "DISPLAY=:0 exec flatpak run com.valvesoftware.Steam -shutdown",
                    shell=True,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            else: tell(family(place.pid), how)
            def over():
                if how != "key" and (pid := leftover()): tell([pid], signal.SIGTERM)
                return gone()
            if self.until(lambda: over() or how == "key" and seconds == 20 and not steam_game(), seconds) and (
                gone() or how != "key"
            ):
                return
        raise Trouble(Say("game_stays"))

    def stop_film(self):
        """what plays, or is about to"""
        known = lambda: self._player() != "?" and self._searching() != "?"
        if not self.until(known, 15): raise Trouble(Say("kodi_silent"))
        if self._player() is None and self._searching() is False: return
        self.still_allowed()
        if not self.end_video(1): raise Trouble(Say("video_stays"))

    def end_video(self, patience):
        """until nothing plays and Fen Light searches for nothing; False when it does not come to that. As long as its
        search window is there, only Back in it helps, as somebody at the TV would do it: a video that is stopped before
        Fen Light counts it as playing makes it start once more, 20 seconds later and in the middle of whatever is
        started then. patience: seconds to wait for a search that may only be beginning"""
        now_ = time.monotonic; end, quiet, stopped = now_() + 60, now_(), -9.0
        while now_() < end:
            looking, n = self._searching(), self._player()
            if looking is False and n is None:
                if now_() - quiet >= patience: return True
            else:
                quiet = now_()
                if looking is True:
                    patience = 3
                    if self._answers(lambda: searching(on_top=True)): self._answers(lambda: rpc("Input.Back"))
                elif looking is False and n != "?" and now_() - stopped > 4:
                    stopped = now_()
                    self._answers(lambda: rpc("Player.Stop", {"playerid": n}))
            time.sleep(0.5)
        return False

    @staticmethod
    def _searching():
        """True, False, or "?" when Kodi does not say"""
        try: return searching()
        except Silent: return "?"

    @staticmethod
    def _player():
        """the number of Kodi's player, None when nothing plays, "?" when it does not say"""
        try: return player()
        except Silent: return "?"

    @staticmethod
    def _answers(question):
        try: return question()
        except Silent: return False

    def wake_up(self):
        """the box is starting, or on its way from one place to the other"""
        if not self.until(lambda: look().kind != "", 90): raise Trouble(Say("box_silent"))
        return look()

    def to_menu(self):
        """the games menu, with nothing running"""
        place = self.wake_up()
        if place.kind == "game": self.quit_game(place)
        elif place.kind == "kodi":
            if not self.until(lambda: self._answers(lambda: rpc("JSONRPC.Ping") == "pong"), 60):
                raise Trouble(Say("kodi_silent"))
            self.stop_film(); self.say(Say("closing_kodi"))
            gone = lambda: look().kind != "kodi"
            if has(THEME): self._answers(lambda: rpc("Addons.ExecuteAddon", {"addonid": THEME}))
            # Kodi's own. The games menu is behind it
            close = lambda: self._answers(lambda: rpc("Application.Quit"))
            if not has(THEME) or not self.until(gone, 25): close()
            if not self.until(gone, 15): close()            # one that hung for a moment has not heard it
            if not self.until(gone, 25): raise Trouble(Say("kodi_stays"))
        cold = not menu_free()
        if cold:
            self.say(Say("opening_menu"))
            if not self.until(menu_free, 60): raise Trouble(Say("menu_silent"))
        self.settle(2 if cold else 0.3)                 # its window comes a moment after its answers

    def launch(self, path, there, asks=False):
        """have the menu start a file. Asked once and never again: a menu that is busy keeps what it was asked, and
        would start the game a second time when it has been quit. It also keeps it while its own main menu is open:
        Back closes that. asks: before this one it has a question of its own"""
        if asks:
            keyboard.tap()                              # an answer may come within its first moment
            if self.over(): raise Closed()
        try: ask_menu("/launch", path)
        except OSError: raise Trouble(Say("menu_silent")) from None
        if asks: return self.asked(there)
        if self.until(there, 7): return True
        if menu_free(): keyboard.tap(MENU_KEYS["back"])
        return self.until(there, 38)

    def asked(self, there):
        """the menu asks on the TV whether to start a game without its BIOS files. That is for somebody in the room to
        say, there or with the phone's pad: here it only gets a No, which is Back, when nobody does. Nothing tells that
        the question is there or gone. Start closes the main menu, behind which it waits, and does nothing to the
        question itself: from then on it is on top, and OK or Back answers it"""
        self.say(Say("tv_asks"))
        answer, on_top = Answer(), None                 # since when it is
        def tap(key):
            if menu_free() and not there(): keyboard.tap(MENU_KEYS[key])
        def close():
            """Back where nothing is open pulls up a list. Start opens the main menu there, and Back closes that"""
            if on_top and answer.at: return
            if not on_top: tap("menu")
            time.sleep(max(0, 1.5 - (time.monotonic() - on_top if on_top else 0)))
            tap("back")
        # one of the first seconds may have closed the main menu, and somebody reads the question only now
        said_no = lambda: answer.at is not None and time.monotonic() - answer.at > (6 if on_top else 15)
        try:
            self.until(lambda: there() or answer.at is not None, 3)
            if answer.at is None: tap("menu"); on_top = time.monotonic()
            self.until(lambda: there() or said_no(), 42)
            if answer.at is not None: self.until(lambda: there() or said_no(), 7)      # one of the last moment
            if there(): return True
            close()
        except Over:
            self.over = lambda: False; self.say(Say("cancelling"))
            if answer.at is not None and self.until(there, 6): raise            # it was a Yes: to be quit
            close()
            raise Closed() from None
        finally: answer.close()
        raise Trouble(Say("no_bios"))

    def start_game(self, path, name, system=""):
        if not os.path.exists(path): raise Trouble(Say("game_gone"))
        self.to_menu(); self.say(starting := Say("starting_it", name=name))
        there = lambda: (at := look()).kind == "game" and os.path.normpath(at.rom) == os.path.normpath(path)
        try: up = self.launch(path, there, bool(system) and asks_for_bios(system))
        except Closed: raise
        except Over: self.cancelled_after(there, lambda: self.quit_game(look()), 25)
        if not up: raise Trouble(Say("game_not"))
        self.say(starting)
        self.over = lambda: False                       # it is on: from here Stop ends it
        self.settle(6)                                  # a game that cannot start is back in the menu by now
        if not there() and not self.until(there, 4): raise Trouble(Say("game_back"))

    def to_kodi(self):
        place = self.wake_up()
        if place.kind != "kodi":
            if not os.path.exists(KODI_ENTRY): raise Trouble(Say("kodi_no_entry"))
            self.to_menu(); self.say(Say("opening_kodi"))
            there = lambda: look().kind == "kodi"
            try: up = self.launch(KODI_ENTRY, there)
            except Over: self.cancelled_after(there, lambda: None, 15)       # Kodi may stay open
            if not up: raise Trouble(Say("kodi_not"))
        else: self.say(Say("opening_kodi"))
        if not self.until(lambda: self._answers(kodi_ready), 75): raise Trouble(Say("kodi_not_ready"))
        if not self.until(lambda: self._answers(right_skin), 6): raise Trouble(Say("kodi_stock"))
        self.settle(1 if place.kind != "kodi" else 0.2)

    def start_film(self, address, name, tmdb, resume=False):
        """tmdb: the number of the film or show, to see that it is this one that plays. resume: go on where it was
        stopped. Fen Light does that by itself, or asks first, as it is set there: then the phone has answered already,
        and its first button is that answer"""
        self.to_kodi(); self.stop_film()
        # only wakes Kodi from its screensaver
        self._answers(lambda: rpc("Input.ExecuteAction", {"action": "noop"}))
        self.say(Say("finding_it", name=name))
        seen = [None]                                       # when its search window was there last
        def settled():
            if resume and self._answers(asks_to_resume): self._answers(lambda: rpc("Input.Select"))
            if self._searching(): seen[0] = time.monotonic(); return False
            return self._player() not in (None, "?") or seen[0] is not None and time.monotonic() - seen[0] > 10
        builtin("RunPlugin(%s)" % address)
        try: up = self.until(settled, 150, 0.5)
        except Over:
            self.over = lambda: False; self.say(Say("cancelling"))
            if not self.end_video(8): raise Trouble(Say("cancel_not")) from None
            raise
        if not up: raise Trouble(Say("play_not"))
        if self._player() is None: raise Trouble(Say("play_nothing"))
        what = self._answers(playing_number)
        if what and what != str(tmdb): raise Trouble(Say("play_other"))

    def stop(self):
        """what the Stop button does"""
        place = look()
        if place.kind == "game": self.quit_game(place)
        elif place.kind == "kodi": self.stop_film()


def pause():
    try:
        n = player()
        if n is not None: rpc("Player.PlayPause", {"playerid": n})
    except Silent: pass
