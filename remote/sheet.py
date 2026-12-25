"""The sheet "Settings" of the page: which lines it has on this box, what they can be, and what comes after a change.
Names and order are those of batocera-forest in the games menu and of the Forest theme's page in Kodi. The settings
themselves are in settings.py, and in one file for all of them.

A line is there when something on this box goes by it. What is not only ours is not guessed: the other two are asked for
the settings they know. Not here: the port. Bookmarks and signs on a phone's home screen would lead nowhere after it,
and a port that is taken would stop the service, with nobody on a phone who could take it back: `phone_remote set
port`."""
import os
import re
import subprocess
import sys
import time

import accent
import settings
from say import WORDS

ROOT = accent.SYS
FOREST, KODI = ROOT + "/forest/settings.py", ROOT + "/kodi-theme/forest_settings.py"
OURS = ("accent", "text", "motion", "language")               # the page goes by these itself
GROUPS = (
    ("look", ("accent", "text", "motion", "letters", "season_letters")),
    ("sound", ("sounds",)),
    ("time_and_place", ("clock", "date", "temperature", "language")),
    (
        "phone",
        ("name", "text_size", "vibrate", "volume", "volume_step", "films", "continue", "recent", "ready", "phone_days"),
    ),
)
STEPS = {
    "volume_step": (1, 2, 5, 10, 20),
    "recent": (0, 4, 8, 12, 24),
    "ready": (15, 30, 60, 120, 240),
    "phone_days": (30, 90, 180, 365),
    "text_size": (100, 110, 120, 130, 140),
}
# batocera-forest lists all of its settings, also of features that are not installed. These are the ones that go by
# them, as in its menu-theme/choices.py
NEEDS = {
    "letters": ("game-close", "steam-games", "game-saver"),
    "season_letters": ("game-close", "steam-games", "game-saver"),
    "sounds": ("menu-theme",),
    "clock": ("quick-panel", "game-saver"),
    "date": ("game-saver",),
    "temperature": ("game-saver",),
}
# seconds until a program that says nothing is left alone, and until it is asked again
WAIT, AGAIN = 4, 60
LINE = re.compile(r"(?:[ *] )?([a-z_]+) +\S")
NAMES = [n for _, group in GROUPS for n in group]
_asked = {}


def knows(program):
    """{setting: what it says of it} from a program of Forest's that lists its settings, or {} without one. Asked again
    when its file is another one, and after a while when it gave no answer: an update may have been half way"""
    try: at = os.stat(program); mark = (at.st_mtime_ns, at.st_size)
    except OSError: return {}
    before = _asked.get(program)
    if before and before[0] == mark and (before[1] or time.monotonic() < before[2]): return before[1]
    found, last = {}, None
    try:
        done = subprocess.run(
            [sys.executable, "-I", "-B", program],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=WAIT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        for line in done.stdout.decode("utf-8", "replace").splitlines() if done.returncode == 0 else ():
            if (hit := LINE.match(line)): last = hit[1]
            if last: found[last] = found.get(last, "") + " " + line
    except (OSError, subprocess.SubprocessError) as e: print("settings: %s" % e, flush=True)
    _asked[program] = mark, found, time.monotonic() + AGAIN
    return found


def installed(name): return name not in NEEDS or any(os.path.isdir(os.path.join(ROOT, n)) for n in NEEDS[name])


def lines(remote):
    """[(heading, [{name, value, of, later}])]. of: what can be chosen; none: on and off, or a word. later: not to be
    seen before the next start of the games menu or of Kodi"""
    menu, kodi, out = {n: said for n, said in knows(FOREST).items() if installed(n)}, knows(KODI), []
    theme = os.path.isdir(os.path.join(ROOT, "menu-theme"))         # what changes how the games menu looks and sounds

    def here(name):
        if name in OURS: return True
        # without a TV there is only the box's
        if name == "volume": return settings.get("tv") != "none" and bool(remote.tv.state().get("paired"))
        if name == "films": return bool(getattr(remote.films, "there", remote.films)())
        one = settings.ALL[name]
        return name in menu if one.part == settings.GAMES else name in menu or name in kodi if one.shared else True

    for heading, group in GROUPS:
        found = []
        for name in filter(here, group):
            line = {"name": name, "value": value(name, remote), "of": choices(name, menu, kodi)}
            if line["of"] is None: continue
            if (
                name == "accent"
                and accent.state()["menu"]
                or theme
                and name in menu
                and name in ("text", "motion", "sounds")
                or name in kodi
                and name != "language"
                and (name == "accent" or settings.ALL[name].shared)
            ):
                line["later"] = True
            found.append(line)
        if found: out.append({"name": heading, "lines": found})
    return out


def value(name, remote):
    if name == "accent": return accent.state()["accent"]
    return remote.home.name if name == "name" else settings.get(name)


def choices(name, menu, kodi):
    """None: what the program there means by this name is something else, as an older batocera-forest does by letters"""
    if name == "accent": return list(accent.PRESETS)
    one = settings.ALL[name]
    if name == "language":
        now = settings.get(name)
        return ["auto", *sorted(WORDS), *([now] if now != "auto" and now not in WORDS else [])]
    if name in STEPS:
        now = settings.get(name)
        # one that was typed on the box has its place too
        steps = [*STEPS[name], *([now] if now not in STEPS[name] and now != one.default else [])]
        return [*([one.default] if isinstance(one.default, str) else []), *sorted(steps)]
    if name in ("letters", "sounds"):
        said = menu.get(name, "") + kodi.get(name, "")
        found = [c for c in one.of if re.search(r"\b%s\b" % c, said)]
        return found if len(found) > 1 else None
    return list(one.of)


def said(remote, language):
    """for the page: the lines, and what it goes by itself"""
    return {
        "groups": lines(remote),
        "phones": len(remote.phones.list()),
        "box": settings.box(remote.home.name),
        "letters": settings.letters(),
        "language": settings.speaks() or language,
    }


class Loses(Exception):
    """so many phones would need a new code"""


def change(remote, name, new, sure=False):
    """ValueError when it makes no sense or has no line here; OSError and accent.No when it was not saved"""
    line = next((l for g in lines(remote) for l in g["lines"] if l["name"] == name), None)
    if not line: raise ValueError(name)
    if name == "accent": accent.choose(new); return
    meant = settings.ALL[name].default if new == "" and name == "name" else settings.sense(name, new)
    if meant is None or line["of"] and meant not in line["of"]: raise ValueError(name)
    if name == "phone_days" and not sure and (lost := remote.phones.losing(meant)): raise Loses(lost)
    settings.put(name, meant); settings.follow(name)
