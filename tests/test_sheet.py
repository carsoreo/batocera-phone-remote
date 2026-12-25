"""the sheet of settings on the phone: which lines a box has, who is asked for them, and what comes after a change"""

import json
import os
import time

import accent
import phones as phones_
import pytest
import settings
import sheet
from test_server import it  # noqa: F401
from test_settings import said

FOREST = """accent       forest               the one colour
clock        24 *                 12 or 24 hours (auto, 12, 24); default: auto
motion       full                 less: nothing slides (full, less)
text         normal               large: letters a fifth larger (normal, large)
letters      random               how they are written (random, neon, hop, reels, snake, fill)
season_letters on                 snow on some days (on, off)
"""
KODI = """  accent            forest
                     The accent colour (forest, teal)
* sounds            mist
                     Sounds of the menus. letters none (off, mist, wood). Default: off
  date              auto
                     December 24 (auto, month first, day first)
"""


@pytest.fixture
def box(it, tmp_path, monkeypatch):  # noqa: F811
    """a box where the two others can be put, and what it says to a phone"""

    def program(name, text):
        file = tmp_path / name
        file.write_text(
            "import sys\nopen(%r, 'a').write('x')\nsys.stdout.write(%r)\n" % (str(tmp_path / (name + ".asked")), text)
        )
        return file

    monkeypatch.setattr(sheet, "FOREST", str(tmp_path / "forest.py"))
    monkeypatch.setattr(sheet, "KODI", str(tmp_path / "kodi.py"))
    monkeypatch.setattr(sheet, "ROOT", str(tmp_path))
    it.feature = lambda *names: [(tmp_path / n).mkdir() for n in names]
    it.program, it.t = program, it.pair()
    it.asked = lambda name: len((tmp_path / (name + ".asked")).read_text())
    it.sheet = lambda **more: json.loads(it("/api/settings", cookie=it.t, **more).text)
    it.lines = lambda: {line["name"]: line for g in it.sheet()["groups"] for line in g["lines"]}
    it.set = lambda name, value, **more: it("/api/settings", {"name": name, "value": value, **more}, cookie=it.t)
    return it


def test_a_box_with_nothing_else_of_forest(box):
    lines = box.lines()
    assert set(lines) == set(sheet.OURS) | set(sheet.GROUPS[3][1]) and not any(
        "later" in line for line in lines.values()
    )
    assert [g["name"] for g in box.sheet()["groups"]] == ["look", "time_and_place", "phone"]
    assert lines["language"]["of"] == ["auto", "de", "en", "es", "fr"] and "port" not in lines
    for name in ("letters", "season_letters", "sounds", "clock", "date", "temperature", "port", "tv", "nonsense", None):
        assert box.set(name, "auto").status == 400, name


def test_the_others_are_asked_and_not_guessed(box):
    box.program("forest.py", FOREST)
    assert not {"letters", "season_letters", "clock"} & set(box.lines())  # nothing is installed that goes by them
    box.feature("game-saver")
    assert "later" not in box.lines()["text"]
    box.feature("menu-theme")
    lines = box.lines()
    assert {"letters", "season_letters", "clock"} < set(lines) and not {"sounds", "date", "temperature"} & set(lines)
    assert [n for n, line in lines.items() if line.get("later")] == ["text", "motion"]
    box.program("kodi.py", KODI)
    lines = box.lines()
    assert (
        lines["sounds"]["of"] == ["off", "mist", "wood"]
        and all(lines[n]["later"] for n in ("accent", "sounds", "date"))
        and "later" not in lines["clock"]
    )
    order = [n for _, group in sheet.GROUPS for n in group]
    assert list(lines) == [n for n in order if n in lines]
    box.lines()
    assert box.asked("forest.py") == box.asked("kodi.py") == 1  # once, until there is another version
    box.program("forest.py", FOREST.replace("season_letters", "winter"))
    assert "season_letters" not in box.lines()


def test_a_program_that_says_nothing_good(box):
    for text in ("", "\x00\xff", "Traceback (most recent call last):\n  File"):
        box.program("forest.py", text)
        assert "letters" not in box.lines()


def test_an_older_one_that_means_something_else_by_letters(box, forest):
    box.program("forest.py", FOREST.replace("(random, neon, hop, reels, snake, fill)", "(auto, xbox, nintendo)"))
    box.feature("game-close")
    forest.write_text('{"games": {"letters": "xbox"}}')
    assert "letters" not in box.lines() and "season_letters" in box.lines()
    assert box.set("letters", "hop").status == 400 and said(forest) == {"games": {"letters": "xbox"}}


def test_one_that_hangs_or_fails_once(box, tmp_path, monkeypatch):
    monkeypatch.setattr(sheet, "WAIT", 1)
    box.feature("quick-panel")
    (tmp_path / "forest.py").write_text("import time; time.sleep(20)")
    began = time.monotonic()
    # waited for once
    assert "clock" not in box.lines() and box.set("ready", 30).status == 200 and time.monotonic() - began < 3
    again = tmp_path / "again"
    (tmp_path / "forest.py").write_text(
        "import os, sys\nif not os.path.exists(%r): open(%r, 'w').close(); sys.exit('half an update')\nprint(%r)"
        % (str(again), str(again), FOREST)
    )
    assert "clock" not in box.lines()
    monkeypatch.setattr(sheet, "_asked", {k: (m, f, 0) for k, (m, f, _) in sheet._asked.items()})  # a minute later
    assert "clock" in box.lines()


def test_a_change_goes_into_the_one_file(box, forest):
    box.program("forest.py", FOREST)
    box.feature("game-saver")
    forest.write_text('{"accent": "blue", "games": {"night": "22-6"}, "kodi": {"a": 1}}')
    for name, value in (
        ("letters", "hop"),
        ("season_letters", False),
        ("clock", "12"),
        ("text", "large"),
        ("ready", 30),
        ("text_size", 100),
    ):
        a = box.set(name, value)
        assert (
            a.status == 200
            and {l["name"]: l["value"] for g in json.loads(a.text)["groups"] for l in g["lines"]}[name] == value
        )
    assert said(forest) == {
        "accent": "blue", "games": {"night": "22-6", "letters": "hop", "season_letters": False}, "kodi": {"a": 1},
        "clock": "12", "text": "large", "remote": {"ready": 30, "text_size": 100},
    }  # fmt: skip
    assert box.set("letters", "random").status == 200 and "letters" not in said(forest)["games"]
    for name, value in (
        ("ready", 0),
        ("ready", "30"),
        ("ready", True),
        ("text", "huge"),
        ("vibrate", "on"),
        ("accent", "grene"),
        ("name", " \n"),
        ("letters", {}),
        ("ready", 31),
        ("language", "xx nonsense <b>"),
        ("language", "it"),
    ):
        assert box.set(name, value).status == 400, (name, value)


def test_nobody_without_a_pass(box):
    assert box("/api/settings").status == 401 and box("/api/settings", {"name": "text", "value": "large"}).status == 401


def test_a_full_disk(box, monkeypatch):
    def full(_):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(accent, "write", full)
    a = box.set("text", "large")
    assert a.status == 502 and json.loads(a.text)["error"] == "The box did not save it"


def test_fewer_days_ask_first_when_a_phone_would_be_shut_out(box, forest, monkeypatch):
    monkeypatch.setattr(phones_, "BUILT", 0)
    other = box.pair()
    phones, day = box.remote.phones, 86400
    old = {m: int(time.time() - 100 * day) for m in phones.all()}
    old[next(m for m in old if m == phones_.mark(box.t))] = int(time.time())
    with open(phones.used_file, "w") as f:
        json.dump(old, f)
    assert box.set("phone_days", 180).status == 200
    a = box.set("phone_days", 30)
    assert a.status == 409 and json.loads(a.text) == {"lose": 1} and said(forest)["remote"]["phone_days"] == 180
    assert (
        phones.known(other)
        and box.set("phone_days", 30, sure=True).status == 200
        and not phones.known(other)
        and phones.known(box.t)
    )


def test_the_page_goes_by_text_and_motion(box, forest):
    css, words = lambda: box("/theme.css").text, lambda: box("/words.js").text
    assert b"--letters" not in css() and b'"motion": "full"' in words()
    box.set("text", "large"), box.set("motion", "less")
    assert b"--letters: 1.20;" in css() and b'"motion": "less"' in words() and box.sheet()["letters"] == 1.2
    box.set("text_size", 100)  # its own size wins
    assert b"--letters" not in css() and box.sheet()["letters"] == 1
    box.set("text_size", 140)
    assert b"--letters: 1.40;" in css()


def test_the_language_and_the_name_count_at_once(box):
    assert box.sheet(Accept_Language="fr")["language"] == "fr"
    assert (
        json.loads(box.set("language", "de").text)["language"] == "de"
        and box.sheet(Accept_Language="fr")["language"] == "de"
    )
    a = json.loads(box.set("language", "auto").text)
    assert a["language"] == "en"
    assert (
        json.loads(box.set("name", "  Den  ").text)["box"]["name"] == "Den" and box.remote.home.said()["name"] == "Den"
    )
    assert json.loads(box.set("name", "").text)["box"]["name"] == "Batocera remote"


def test_lines_that_need_something(box, monkeypatch):
    assert {"volume", "films"} <= set(box.lines())
    monkeypatch.setattr(box.remote.tv, "state", lambda: {"paired": False, "near": True})
    monkeypatch.setattr(box.remote, "films", lambda: False)
    assert not {"volume", "films"} & set(box.lines())


@pytest.mark.parametrize("name, runs", [("text", True), ("motion", True), ("ready", False), ("language", False)])
def test_the_theme_of_the_games_menu_follows(box, tmp_path, monkeypatch, name, runs):
    mark = tmp_path / "ran"
    program = tmp_path / "accent.py"
    program.write_text("import sys; open(%r, 'w').write(' '.join(sys.argv[1:]))" % str(mark))
    monkeypatch.setattr(accent, "COMMAND", str(program))
    assert box.set(name, {"text": "large", "motion": "less", "ready": 30, "language": "de"}[name]).status == 200
    for _ in range(50 if runs else 8):
        if mark.exists() and mark.read_text():
            break
        time.sleep(0.1)
    assert mark.exists() == runs and (not runs or mark.read_text() == "again")


def test_a_number_that_was_typed_has_its_place(box):
    settings.put("volume_step", 7), settings.put("text_size", 125)
    lines = box.lines()
    assert lines["volume_step"]["of"] == [1, 2, 5, 7, 10, 20] and lines["text_size"]["of"] == [
        "auto",
        100,
        110,
        120,
        125,
        130,
        140,
    ]


def test_real_ones_when_they_are_here(box, monkeypatch):
    """the two programs themselves, where their repositories lie beside this one"""
    folder = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    forest = folder + "/batocera-forest/forest/settings.py"
    kodi = folder + "/kodi-forest-theme/tools/forest_settings.py"
    if not (os.path.exists(forest) and os.path.exists(kodi)):
        pytest.skip("not here")
    monkeypatch.setattr(sheet, "FOREST", forest), monkeypatch.setattr(sheet, "KODI", kodi)
    box.feature("game-saver", "menu-theme")
    assert list(box.lines()) == sheet.NAMES and all(
        line.get("later") for n, line in box.lines().items() if n in ("text", "motion", "sounds")
    )
