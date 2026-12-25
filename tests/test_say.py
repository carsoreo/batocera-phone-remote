import json, os, re, string
import pytest
import say
from test_server import it  # noqa: F401

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fields = lambda text: sorted(f for _, f, _, _ in string.Formatter().parse(text) if f is not None)


def source(*names): return "".join(open(os.path.join(HERE, "remote", n), encoding="utf-8").read() for n in names)


@pytest.mark.parametrize("language", sorted(say.WORDS))
def test_every_language_has_every_word(language):
    for part in ("page", "box"):
        assert list(say.WORDS[language][part]) == list(say.EN[part]), part
        for key, text in say.WORDS[language][part].items():
            assert (
                text.strip() == text
                and text
                and fields(text) == fields(say.EN[part][key])
                and not set(text) & set("<>&\\")
            ), (part, key)


def test_every_word_is_used_and_every_used_one_is_there():
    code = source("box.py", "jobs.py", "tv.py", "remote.py")
    used = set(re.findall(r'Say\("(\w+)"', code)) | {
        k for a, b in re.findall(r'Say\("(\w+)" if [^\n]*? else "(\w+)"', code) for k in (a, b)
    }
    assert used == set(say.EN["box"])
    page = source("page/index.html", "page/page.js")
    used = (
        set(re.findall(r'data-w(?:-\w+)?="(\w+)"', page))
        | set(re.findall(r"WORDS\.(\w+)", page))
        | set(re.findall(r"\bsay\('(\w+)'", page))
        | {"color_" + n for n in __import__("accent").PRESETS}
    )
    # what the sheet of settings puts together
    lines, all_ = __import__("sheet"), __import__("settings").ALL
    used |= (
        {heading for heading, _ in lines.GROUPS}
        | {"line_" + n for n in lines.NAMES if n != "accent"}
        | {
            v.replace(" ", "_")
            for n in lines.NAMES
            if n in all_
            for v in all_[n].of
            if isinstance(v, str) and len(v) > 2
        }
    )
    assert used - {"lang"} == set(say.EN["page"])


def test_no_sentence_stands_in_the_code():
    for name in ("box.py", "jobs.py", "tv.py", "remote.py"):
        assert not re.findall(r'(?:NoTv|Trouble|error=|label": |self\.say)\(?"[^"]*"', source(name)), name
    page = re.sub(r"<svg.*?</svg>|<!--.*?-->", "", source("page/index.html").split("<body>")[1], flags=re.S)
    assert set(t.strip() for t in re.findall(r">([^<>]+)<", page) if not re.fullmatch(r"\s*[0-9]?\+?\s*", t)) <= {
        "This product uses the TMDB API but is not endorsed or certified by TMDB.",
        "Batocera remote",
        "Batocera",
        "Kodi",
        "HDMI 1",
        "HDMI 2",
        "HDMI 3",
        "HDMI 4",
    }


def test_the_phones_language():
    for header, language in (
        (None, "en"),
        ("", "en"),
        ("de-AT,de;q=0.9,en;q=0.5", "de"),
        ("it-IT,it;q=0.9,fr;q=0.4,en;q=0.3", "fr"),
        ("pt", "en"),
        ("en-US,en;q=0.9,de;q=0.8", "en"),
        ("es-MX", "es"),
        ("de;q=x,fr;q=0", "en"),
        ("../../de", "en"),
        ("de;q=9", "en"),
        ("de;q=nan", "en"),
    ):
        assert say.language(header) == language, header


def test_an_answer_in_that_language():
    it = say.Say("starting_it", name="{0} {name}")
    assert (
        it == "Starting {0} {name}"
        and json.dumps(it) == '"Starting {0} {name}"'
        and say.tell({"job": {"text": it}, "n": [1, None, say.Say("kodi")]}, "de")
        == {"job": {"text": "Startet {0} {name}"}, "n": [1, None, "Kodi"]}
    )


def test_over_the_network(it):  # noqa: F811
    # there was none yet
    assert json.loads(it("/api/code", {"code": "x"}, Accept_Language="de").text)["error"] == "Code abgelaufen"
    it("/api/pair", {})
    assert (
        json.loads(it("/api/code", {"code": "x"}, Accept_Language="de").text)["error"] == "Falscher Code"
        and json.loads(it("/api/code", {"code": "x"}).text)["error"] == "Wrong code"
    )
    a = it("/words.js", Accept_Language="fr-CA")
    assert (
        a.status == 200
        and a.getheader("Content-Type").startswith("text/javascript")
        and json.loads(a.text.split(b"\n")[0][len("const WORDS = ") : -1])["search"] == "Recherche"
    )
    t = it.pair()
    assert (
        json.loads(it("/api/search?in=games&q=tetris&language=xx", cookie=t, Accept_Language="es").text)["groups"][0][
            "label"
        ]
        == "Juegos"
    )
