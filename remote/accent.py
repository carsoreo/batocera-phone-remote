"""The one colour of the box (/userdata/system/forest.json, {"accent": "blue"} or "#2A5FB0") for the page. The same rule
as forest/accent.py of batocera-forest, which may not be there: hue and strength are the owner's, how light it is is
not, or words on it could not be read. tests/accents.json is the same file in both."""
import contextlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time

try: import fcntl
except ImportError: fcntl = None            # Windows, where only the tests run

SYS = "/userdata/system"
FILE, COMMAND = SYS + "/forest.json", SYS + "/forest/accent.py"
# what of the games menu has the colour too
MENU = SYS + "/menu-theme/forest_es.py", SYS + "/collections/paint.py"
CARD, CREAM = "#171918", "#F3F1EA"
# buttons; focus and thin lines; a button under the finger
ROLES = {"area": "#187542", "ring": "#2FA866", "pressed": "#125A33"}
DEFAULT = ROLES["area"]
PRESETS = {
    "forest": DEFAULT,
    "teal": "#0E7274",
    "blue": "#2C66B8",
    "violet": "#7653B7",
    "rose": "#A8436F",
    "red": "#B43F39",
    "amber": "#8F5E10",
    "slate": "#5C6B78",
}
PATIENCE = 8                        # seconds until the command has saved it
SAVING = threading.Lock()
TURN = 2                            # seconds to wait for another program that writes the file


class No(Exception):
    """it was not saved"""


# ---- colours: sRGB, light as it adds up, and OKLCH (how light, how strong, which hue)

def channels(text): return tuple(int(text[i:i + 2], 16) / 255 for i in (1, 3, 5))
def hexa(rgb): return "#%02X%02X%02X" % tuple(round(255 * min(max(v, 0), 1)) for v in rgb)
def linear(v): return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
def gamma(v): return v * 12.92 if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055
def luminance(text): return sum(k * linear(v) for k, v in zip((.2126, .7152, .0722), channels(text)))


def oklch(rgb):
    r, g, b = map(linear, rgb)
    l, m, s = (
        math.copysign(abs(v) ** (1 / 3), v)
        for v in (
            0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
            0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
            0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b,
        )
    )
    light = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s
    a = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s
    b = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s
    return light, math.hypot(a, b), math.atan2(b, a)


def straight(light, strong, hue):
    a, b = strong * math.cos(hue), strong * math.sin(hue)
    l, m, s = (
        v**3
        for v in (
            light + 0.3963377774 * a + 0.2158037573 * b,
            light - 0.1055613458 * a - 0.0638541728 * b,
            light - 0.0894841775 * a - 1.291485548 * b,
        )
    )
    return (
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    )


def rgb(light, strong, hue):
    """as strong as asked, or as strong as a screen can show it"""
    light = min(max(light, 0), 1); fits = lambda c: all(-1e-4 <= v <= 1.0001 for v in straight(light, c, hue))
    if not fits(strong):
        low, high = 0.0, strong
        for _ in range(14): middle = (low + high) / 2; low, high = (middle, high) if fits(middle) else (low, middle)
        strong = low
    return tuple(gamma(min(max(v, 0), 1)) for v in straight(light, strong, hue))


def as_light_as(target, strong, hue):
    low, high = 0.0, 1.0
    for _ in range(16):
        middle = (low + high) / 2
        if luminance(hexa(rgb(middle, strong, hue))) < target: low = middle
        else: high = middle
    return hexa(rgb(high, strong, hue))


# seen on a card, and light words on it can be read
LOWEST, HIGHEST = 3.05 * (luminance(CARD) + .05) - .05, (luminance(CREAM) + .05) / 4.6 - .05
MOST = 1.3


def colour(value):
    """"blue", "#2456A8", "2456a8" or "#25a" -> "#2456A8"; None when it is no colour"""
    if not isinstance(value, str) or len(value) > 40: return None
    value = value.strip().lower()
    if value in PRESETS: return PRESETS[value]
    hit = re.fullmatch(r"#?([0-9a-f]{6}|[0-9a-f]{3})", value)
    return "#" + (hit[1] if len(hit[1]) == 6 else "".join(c * 2 for c in hit[1])).upper() if hit else None


def palette(accent):
    """{"area": "#RRGGBB", "ring": ..., "pressed": ...}"""
    accent = colour(accent) or DEFAULT
    if accent == DEFAULT: return dict(ROLES)
    _, strong, hue = oklch(channels(accent)); known = oklch(channels(DEFAULT))[1]; light = luminance(accent)
    if strong < .012: strong, hue = 0.0, 0.0           # a grey: its hue is an accident of rounding
    out = {"area": accent if LOWEST <= light <= HIGHEST else as_light_as(min(max(light, LOWEST), HIGHEST), strong, hue)}
    for role in ("ring", "pressed"):
        out[role] = as_light_as(
            luminance(ROLES[role]), min(strong / known, MOST) * oklch(channels(ROLES[role]))[1], hue
        )
    return out


# ---- the setting

def load():
    try:
        with open(FILE, encoding="utf-8") as f: said = json.loads(f.read(65536))
    except (OSError, ValueError, RecursionError): return {}
    return said if isinstance(said, dict) else {}


def damaged():
    try:
        with open(FILE, encoding="utf-8") as f: text = f.read()
        return bool(text.strip()) and not isinstance(json.loads(text), dict)
    except FileNotFoundError: return False
    except (OSError, ValueError, RecursionError): return True


def hold(file, seconds):
    """the lock of an open file, which stays ours until the file is closed. False when another program kept it all that
    time"""
    end = time.monotonic() + seconds
    while True:
        try: fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB); return True
        except BlockingIOError:
            if time.monotonic() >= end: return False
            time.sleep(.02)


@contextlib.contextmanager
def alone():
    """from reading the file to writing it: no other program of Forest writes meanwhile, or its change would be lost.
    All of them hold forest.json.lock for that, a file that stays for good. Who does not get it in time goes on
    without"""
    with SAVING:
        file = None
        try:
            if fcntl: file = open(FILE + ".lock", "a"); hold(file, TURN)
        except OSError: pass                    # a full disk, or a file system without locks
        try: yield
        finally:
            if file: file.close()               # and the lock is gone


def write(said):
    """in alone(). Whole, then moved over the old one. The command on the box is another program: two at the same moment
    do not share the new file"""
    new = "%s.%d.new" % (FILE, os.getpid())
    # a comma too many: what was in it, also of the other projects, can still be looked up
    if damaged(): shutil.copyfile(FILE, FILE + ".damaged")
    try:
        with open(new, "w", encoding="utf-8") as f: f.write(json.dumps(said) + "\n"); f.flush(); os.fsync(f.fileno())
        os.replace(new, FILE)
    except OSError:
        try: os.remove(new)
        except OSError: pass
        raise


def now(): return colour(load().get("accent")) or DEFAULT


def css():
    """/theme.css. Nothing of what the file says gets into it but a colour"""
    return ":root { --green: %(area)s; --ring: %(ring)s; --pressed: %(pressed)s; }\n" % palette(now())


def state():
    """what the page shows: the one that is set, by its name if it has one, and those to choose from"""
    found = now()
    return {
        "now": list(palette(found).values()),
        "accent": next((n for n, c in PRESETS.items() if c == found), found),
        "colours": {n: list(palette(n).values()) for n in PRESETS},
        "menu": any(map(os.path.exists, MENU)),
    }


def choose(value):
    found = colour(value)
    if not found: raise ValueError("no colour")
    word = next((n for n, c in PRESETS.items() if c == found), found)
    if os.path.exists(COMMAND): command(word)
    else:
        try:
            with alone(): write({**load(), "accent": word})
        except OSError as e: raise No(str(e)) from None
    return state()


def command(word):
    """batocera-forest's own: it saves the colour, says so, and then takes some seconds for the menu's theme and
    pictures, for which nobody waits"""
    try:
        it = subprocess.Popen(
            [sys.executable, "-I", COMMAND, word],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as e: raise No(str(e)) from None
    first, came = [], threading.Event()

    def listen():
        with it.stdout: first.append(it.stdout.readline()); came.set(); it.stdout.read()
        it.wait()
    threading.Thread(target=listen, daemon=True).start()
    if not came.wait(PATIENCE): it.kill(); it.wait()            # or it would save it after the page has gone back
    elif first[0].startswith(b"saved"): return
    if now() != colour(word): raise No("the command did not save it")
