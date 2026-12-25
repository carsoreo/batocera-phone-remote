"""the colour of the box: the same rule as in batocera-forest, a wrong setting, and saving it with and without that"""
import json, os, random, time
import pytest
import accent
from test_server import it  # noqa: F401

# batocera-forest has the same file
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "accents.json"), encoding="utf-8") as f:
    TABLE = json.load(f)


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(accent, "FILE", str(tmp_path / "forest.json"))
    monkeypatch.setattr(accent, "COMMAND", str(tmp_path / "accent.py"))
    monkeypatch.setattr(accent, "MENU", (str(tmp_path / "menu"),))
    return tmp_path


def said(home, text):
    (home / "forest.json").write_bytes(text if isinstance(text, bytes) else text.encode())
    return accent.now()


def program(home, text): (home / "accent.py").write_text("import sys, time\n" + text)


def test_the_table():
    assert {n: accent.palette(n) for n in accent.PRESETS} == {
        n: {r: p[r] for r in accent.ROLES} for n, p in TABLE.items()
    }


def test_any_colour_can_be_read():
    def contrast(a, b): a, b = sorted((accent.luminance(a), accent.luminance(b))); return (b + .05) / (a + .05)
    r = random.Random(4)
    for c in ["#%06X" % r.randrange(1 << 24) for _ in range(120)] + ["#000000", "#FFFFFF", "#FFFF00", "#0000FF"]:
        p = accent.palette(c)
        assert (
            min(
                contrast(accent.CREAM, p["area"]),
                contrast(accent.CREAM, p["pressed"]),
                contrast(p["ring"], accent.CARD),
            )
            >= 4.5
            and contrast(p["area"], accent.CARD) >= 3
        ), (c, p)


def test_what_is_set(home):
    assert (
        accent.now() == "#187542"
        and said(home, '{"accent": "Blue"}') == "#2C66B8"
        and said(home, '{"accent": "#25a"}') == "#2255AA"
    )
    for text in ("", "{", "[]", b"\xff", '{"accent": 7}', '{"accent": "red;}body{"}', '{"accent": null}', "[" * 5000):
        assert said(home, text) == "#187542", text[:20]
    said(home, '{"accent": "red;} body { background: url(//x)"}')
    assert accent.css() == ":root { --green: #187542; --ring: #2FA866; --pressed: #125A33; }\n"


def test_theme_for_everybody(it, home):
    a = it("/theme.css")
    assert a.status == 200 and a.getheader("Content-Type").startswith("text/css") and b"--green: #187542;" in a.text
    said(home, '{"accent": "blue"}')
    assert b"--green: #2C66B8; --ring: #4894FF;" in it("/theme.css").text
    assert it("/theme.css", host="evil.example").status == 403


def test_look(it, home):
    t = it.pair()
    look = lambda: json.loads(it("/api/look", cookie=t).text)
    assert (
        look()["accent"] == "forest"
        and list(look()["colours"]) == list(TABLE)
        and look()["colours"]["blue"] == ["#2C66B8", "#4894FF", "#214E8D"]
        and look()["menu"] is False
    )
    said(home, '{"more": 1}')
    assert json.loads(it("/api/look", {"accent": "blue"}, cookie=t).text)["accent"] == "blue"
    assert (
        json.loads((home / "forest.json").read_text()) == {"more": 1, "accent": "blue"}
        and not (home / "forest.json.new").exists()
    )
    # a little lighter: it has to be seen on a card
    a = json.loads(it("/api/look", {"accent": "#2a5fb0"}, cookie=t).text)
    assert a["accent"] == "#2A5FB0" and a["now"][0] == "#2F65B6"
    for wrong in ("grene", "", None, 7, ["blue"], "--help", "again", "blue; reboot", "x" * 3000):
        a = it("/api/look", {"accent": wrong}, cookie=t)
        assert a.status == 400 and json.loads(a.text)["error"] == "No such color", wrong
    assert (
        it("/api/look", {"accent": "red"}).status == 401
        and it("/api/look", {"accent": "red"}, cookie=t, Origin="http://evil.example").status == 403
        and look()["accent"] == "#2A5FB0"
    )


def test_the_box_says_no(it, home, monkeypatch):
    t = it.pair()
    monkeypatch.setattr(accent, "FILE", str(home / "nowhere" / "forest.json"))
    a = it("/api/look", {"accent": "blue"}, cookie=t)
    assert a.status == 502 and json.loads(a.text)["error"] == "The box did not save it"


def test_the_command(it, home):
    """it is asked with one checked word, and nobody waits for what it does after it has saved"""
    t = it.pair(); (home / "menu").write_text(""); mark = home / "done"
    program(
        home,
        "open(%r, 'w').write('{\"accent\": \"%%s\"}' %% sys.argv[1]); print('saved', flush=True); time.sleep(1.5); "
        "print('the menu is done'); open(%r, 'w').write(' '.join(sys.argv[1:]))"
        % (str(home / "forest.json"), str(mark)),
    )
    began = time.monotonic()
    a = json.loads(it("/api/look", {"accent": "#2C66B8"}, cookie=t).text)
    assert a["accent"] == "blue" and a["menu"] is True and time.monotonic() - began < 1.4 and not mark.exists()
    while not (mark.exists() and mark.read_text()): assert time.monotonic() - began < 8; time.sleep(.05)
    assert mark.read_text() == "blue"


def test_the_command_fails(it, home, monkeypatch):
    t = it.pair()
    for text in ("sys.exit('not saved: full')", "print('no colour')", "x = "):
        program(home, text)
        assert it("/api/look", {"accent": "blue"}, cookie=t).status == 502, text
    # it does not save it later
    monkeypatch.setattr(accent, "PATIENCE", 0.3)
    program(home, "time.sleep(1); open(%r, 'w').write('{\"accent\": \"blue\"}')" % str(home / "forest.json"))
    assert it("/api/look", {"accent": "blue"}, cookie=t).status == 502
    time.sleep(1.5)
    assert accent.now() == accent.DEFAULT
