"""What the owner of the box has chosen: /userdata/system/forest.json, one file for all projects of Forest on this box,
where the colour is too (accent.py). The same rules as forest/settings.py of batocera-forest, which need not be there;
tests/settings.json is the same file in both.

  {"accent": "blue", "language": "de", "remote": {"name": "Living room", "tv": "remote"}}

The keys at the top are shared, what is under "remote" is ours, and the others have a part of their own. Only what
differs from the default is in the file. A value that is missing or makes no sense counts as the default and is never an
error; a key that nobody here knows stays."""
import json
import os
import re
import subprocess
import sys
import threading
from typing import NamedTuple

import accent
import say

OURS, GAMES = "remote", "games"
NAME = "Batocera remote"               # what this is called where nobody has chosen another name
# where name and port were before version 1.0; move() brings them over
BEFORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state", "settings.json")


class Setting(NamedTuple):
    default: object
    about: str
    of: tuple = ()          # the values there are, or the lowest and the highest number; none: any word, or on and off
    shared: bool = False    # at the top of the file, for all projects
    later: bool = False     # counts when the service starts again
    part: str = OURS        # where it stands when it is not shared: ours, or batocera-forest's own


ALL = {
    "language": Setting(
        "auto", "of the page and of the code on the TV, such as de. auto: as each phone has it", (), True
    ),
    "text": Setting(
        "normal", "large: letters a fifth larger here, in the games menu and in Kodi", ("normal", "large"), True
    ),
    "motion": Setting(
        "full", "less: nothing slides, turns or tilts, here, in the games menu and in Kodi", ("full", "less"), True
    ),
    "sounds": Setting(
        "off",
        "of the games menu and of Kodi, with batocera-forest and the Forest theme. This remote has none",
        ("off", "mist", "wood", "dew", "felt", "reed", "chip"),
        True,
    ),
    "clock": Setting("auto", "12 or 24 hours. This remote shows no time, others do", ("auto", "12", "24"), True),
    "date": Setting(
        "auto",
        "December 24 or 24 December. This remote shows none, others do",
        ("auto", "month first", "day first"),
        True,
    ),
    "temperature": Setting("auto", "F or C. This remote shows none, others do", ("auto", "F", "C"), True),
    "name": Setting(
        "auto", "what the phones call this box. auto: its name in the network if somebody gave it one, else %s" % NAME
    ),
    "port": Setting(8096, "of the page", (1024, 65535), later=True),
    "tv": Setting(
        "play",
        "play: Play turns the TV on and shows the box's input. remote: only the buttons for the TV do. none: nothing "
        "about a TV",
        ("play", "remote", "none"),
    ),
    "volume": Setting(
        "tv",
        "what the volume buttons move. tv: the TV's, and the box's when the TV is off or none is connected. "
        "box: always the box's",
        ("tv", "box"),
    ),
    "volume_step": Setting(5, "one press, of 100, for the box and Kodi. A TV has its own steps", (1, 25)),
    "films": Setting(True, "movies and shows, where Kodi and Fen Light are there"),
    "continue": Setting(
        True,
        "the first page goes on where somebody left off: films stopped half way, and the last games. off: Recent, "
        "which is what the phones started",
    ),
    "recent": Setting(8, "how many stand in a row there. 0: nothing is shown and nothing is kept", (0, 24)),
    "recent_own": Setting(False, "there each phone sees only what it started itself"),
    "ready": Setting(120, "minutes that Ready waits for a controller", (1, 1440)),
    # a browser keeps nothing longer than 400
    "phone_days": Setting(365, "days until a phone that was not used needs a new code", (1, 400)),
    "text_size": Setting("auto", "of the page, in percent. auto: 100, or 120 where text is large", (100, 140)),
    "vibrate": Setting(True, "the phone answers a button with a short buzz, where it can"),
    "letters": Setting(
        "random",
        "how Starting and Closing are written in batocera-forest. random: another one each time",
        ("random", "neon", "hop", "reels", "snake", "fill"),
        part=GAMES,
    ),
    "season_letters": Setting(
        True, "snow, fireworks or a pumpkin among the random letters on some days of the year", part=GAMES
    ),
}


# ---- the file

def clean(text): return " ".join("".join(c if c.isprintable() else " " for c in text).split())[:40].strip()


def number(s): return bool(s.of) and isinstance(s.of[0], int)


def sense(name, value):
    """the value as it is meant, or None when it makes none"""
    s = ALL[name]
    if isinstance(s.default, bool): return value if isinstance(value, bool) else None
    if number(s):
        return (
            value
            if isinstance(value, int)
            and not isinstance(value, bool)
            and s.of[0] <= value <= s.of[1]
            or isinstance(s.default, str)
            and value == s.default
            else None
        )
    if isinstance(value, int) and not isinstance(value, bool): value = str(value)           # 24 is meant as "24"
    if not isinstance(value, str) or not clean(value): return None
    return next((o for o in s.of if o.lower() == value.strip().lower()), None) if s.of else clean(value)


def told(said, name):
    """what a file says of a setting, or None. said: the file, read"""
    part = said if ALL[name].shared else said.get(ALL[name].part)
    return sense(name, part[name]) if isinstance(part, dict) and name in part else None


def before(path):
    """{name, port} out of the file from before version 1.0, as far as they are any good"""
    try:
        with open(path, encoding="utf-8") as f: said = json.loads(f.read(65536))
    except (OSError, ValueError, RecursionError): return {}
    return {n: v for n in ("name", "port") if isinstance(said, dict) and (v := sense(n, said.get(n))) is not None}


def get(name):
    """what counts"""
    found = told(accent.load(), name)
    # until move() has been there, or when the disk was full then
    if found is None and name in ("name", "port"): found = before(BEFORE).get(name)
    return ALL[name].default if found is None else found


def meant(name, text):
    """a value from the command line, or None"""
    s = ALL[name]; low = text.strip().lower()
    if isinstance(s.default, bool): return {"on": True, "yes": True, "off": False, "no": False}.get(low)
    if number(s): return sense(name, int(low) if re.fullmatch("-?[0-9]{1,9}", low) else low)
    return sense(name, text)


def put(name, value):
    """write one down, and leave all others as they are. The default is not written: a better one of a later version
    then counts"""
    with accent.alone():
        said = accent.load()
        s = ALL[name]
        part = said if s.shared else said.get(s.part) if isinstance(said.get(s.part), dict) else {}
        if value == s.default: part.pop(name, None)
        else: part[name] = value
        if not s.shared:
            if part: said[s.part] = part
            else: said.pop(s.part, None)
        accent.write(said)


def clear():
    """our part goes, the others stay"""
    with accent.alone():
        said = accent.load()
        if OURS in said: del said[OURS]; accent.write(said)


def move(path):
    """Once, on a box that had this remote before version 1.0: it keeps its port and its name, which was the same for all
    of them. OSError when it cannot be written down: then it is tried again at the next start"""
    for name, value in {"name": "Batocera remote", **before(path)}.items():
        if told(accent.load(), name) is None: put(name, value)
    if os.path.exists(path): os.remove(path)


# ---- what they mean

def own(host): return "" if host.lower() in ("", "batocera", "localhost") else host


def name(host):
    """what the phones call the box"""
    said = get("name"); return said if said != "auto" else own(host) or NAME


def box(called): return {"name": called, "volume": get("volume"), "vibrate": get("vibrate"), "motion": get("motion")}
def for_page(host): return "const BOX = %s;\n" % json.dumps(box(name(host)))


def letters():
    """how large they are on the page: its own size when it has one, else as everywhere"""
    own_ = get("text_size"); return own_ / 100 if own_ != "auto" else 1.2 if get("text") == "large" else 1


def css(): return "" if letters() == 1 else ":root { --letters: %.2f; }\n" % letters()


def speaks():
    """the language that somebody has chosen for all phones, when it is one of ours; else None"""
    return say.ours(get("language"))


def follow(name):
    """The games menu's theme has the size of its letters and what moves written into its files. batocera-forest does
    that, one after the other, and takes some seconds; nobody waits"""
    if name not in ("text", "motion") or not os.path.exists(accent.COMMAND): return
    try:
        it = subprocess.Popen(
            [sys.executable, "-I", accent.COMMAND, "again"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as e: print("the menu's theme stays: %s" % e, flush=True); return
    threading.Thread(target=it.wait, daemon=True).start()


# ---- the command


def shown(value): return {True: "on", False: "off"}[value] if isinstance(value, bool) else str(value)
def choices(s):
    return (
        "on, off"
        if isinstance(s.default, bool)
        else "%d to %d" % s.of + ", auto" * isinstance(s.default, str) if number(s) else ", ".join(s.of)
    )


def show():
    print(
        "%-12s %-12s %s"
        % (
            "accent",
            (now := accent.state()["accent"]) + ("" if now == "forest" else " *"),
            "the colour: %s, or one like #2A5FB0" % ", ".join(accent.PRESETS),
        )
    )
    for n, s in ALL.items():
        now = get(n)
        print(
            "%-12s %-12s %s%s%s"
            % (
                n,
                shown(now) + ("" if now == s.default else " *"),
                s.about,
                " (%s)" % choices(s) if choices(s) else "",
                "" if now == s.default else "; default: " + shown(s.default),
            )
        )


def change(name, text):
    """remote.py set. 0 when it is saved"""
    text = text.strip()
    try:
        if (name, text) == ("all", "default"):
            clear()
            print("All settings of this remote are the usual ones. The colour and the shared ones stay")
            return 0
        if name == "accent":
            print("accent: %s" % accent.choose("forest" if text == "default" else text)["accent"])
            return 0
        if name not in ALL:
            print("no setting %r. There are: accent, %s" % (name, ", ".join(ALL)), file=sys.stderr)
            return 1
        value = ALL[name].default if text == "default" else meant(name, text)
        if value is None:
            print(
                "%s cannot be %r%s" % (name, text, ": " + choices(ALL[name]) if choices(ALL[name]) else ""),
                file=sys.stderr,
            )
            return 1
        put(name, value); follow(name)
    except ValueError:
        print("accent cannot be %r: %s, or one like #2A5FB0" % (text, ", ".join(accent.PRESETS)), file=sys.stderr)
        return 1
    except (OSError, accent.No) as e: print("not saved: %s" % e, file=sys.stderr); return 1
    if name == "language" and value != "auto" and not say.ours(value):
        print("This remote speaks %s: its page stays as each phone has it" % ", ".join(say.WORDS))
    print(
        "%s: %s%s"
        % (name, shown(value), ". It counts after: batocera-services restart phone_remote" if ALL[name].later else "")
    )
    return 0
