"""letting phones in while somebody else at home does not want that, the list of them, and that no request keeps the
others waiting"""

import json
import os
import random
import subprocess
import sys
import threading
import time

import accent
import box
import code_card
import home
import match
import phones
import pytest
import remote
from test_library import p, wrong_one  # noqa: F401
from test_server import it  # noqa: F401

APP = "Mozilla/5.0 (Linux; Android 14; %s; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/113.0.0.0 Mobile Safari/537.36"
WEB = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36"
ME, HE = "192.168.1.20", "192.168.1.66"


@pytest.fixture
def clock(monkeypatch):
    """[seconds]: the clock that nobody sets, and the box's own with it"""
    now, wall = [1000.0], phones.BUILT + 1000
    monkeypatch.setattr(phones.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(phones.time, "time", lambda: wall + now[0])
    return now


# ---- the code


def test_nobody_ends_the_code_that_somebody_else_types(p):  # noqa: F811
    code = p.new_code(ME)
    his = p.new_code(HE)
    while p.waits(HE) or p.new_code(HE):
        p.let_in(wrong_one(code), "x", HE)
    assert p.new_code(HE) is None and p.let_in(his, "x", HE) is None
    assert p.let_in(code, "mine", HE) is None  # and it is good for the one who asked for it
    assert p.waits(ME) and p.let_in(code, "mine", ME)


def test_one_who_guesses_all_day_keeps_nobody_out(p, clock):  # noqa: F811
    for _ in range(144):
        clock[0] += 600
        while code := p.new_code(HE):
            for _ in range(phones.TRIES):
                p.let_in(wrong_one(code), "x", HE)
    assert p.worn_out(HE) and not p.worn_out(ME) and len(p.new_code(ME)) == 6
    clock[0] += phones.DAY
    assert p.new_code(HE)


def test_how_many_guesses_there_are_in_a_day(p, clock):  # noqa: F811
    """from as many addresses as there are, each with codes of its own: the numbers in phones.py"""
    six, eight = 0, 0
    for n in range(1, 255):
        who = "192.168.7.%d" % n
        clock[0] += 60
        while code := p.new_code(who):
            for _ in range(phones.TRIES):
                before = p._many(p.wrong, phones.DAY)
                if (
                    p.let_in(str(int(code[0]) ^ 1) + code[1:], "x", who) is None
                    and p._many(p.wrong, phones.DAY) > before
                ):
                    six, eight = six + (len(code) == 6 and before < phones.SIX), eight + (len(code) == 8)
    assert phones.LONG <= six <= phones.SIX and six + eight <= phones.MOST
    assert six / 10**6 + eight / 10**8 <= 1 / 20000
    # the way in that is left
    assert p.new_code(ME) is None and p.let_in(p.box_code(), "x", ME) and p.let_in(p.box_code(), "x", "192.168.7.1")
    clock[0] += phones.DAY
    assert p.let_in(p.new_code(ME), "x", ME)


def test_a_longer_code_is_typed_as_well(p):  # noqa: F811
    p.wrong = {HE: [time.monotonic()] * phones.WRONG, "192.168.1.67": [time.monotonic()] * phones.WRONG}
    code = p.new_code(ME)
    assert len(code) == 8 and p.let_in(code[:6], "x", ME) is None and p.let_in(code, "x", ME)


def test_six_digits_that_are_open_while_others_guess(p):  # noqa: F811
    code = p.new_code(ME)
    p.wrong = {HE: [time.monotonic()] * phones.LONG}
    assert p.let_in(code, "x", ME)
    p.wrong = {}
    code = p.new_code(ME)
    p.wrong = {HE: [time.monotonic()] * phones.SIX}
    # and it is not held against him
    assert p.let_in(code, "x", ME) is None and not p.waits(HE) and not p._many(p.wrong, 60, ME)
    assert len(p.new_code(ME)) == 8


def test_a_restart_forgets_no_guess(p, monkeypatch):  # noqa: F811
    for _ in range(2):
        code = p.new_code(HE)
        for _ in range(phones.TRIES):
            p.let_in(wrong_one(code), "x", HE)
    folder = os.path.dirname(p.path)
    again = phones.Phones(folder, p.code_file)
    assert again.worn_out(HE) and again.new_code(HE) is None and not again.worn_out(ME)
    real = time.time
    monkeypatch.setattr(phones.time, "time", lambda: 1577836800.0)  # an empty battery: it is as if it had just been
    assert phones.Phones(folder, p.code_file).worn_out(HE)
    monkeypatch.setattr(phones.time, "time", lambda: real() + phones.DAY + 9)
    assert not phones.Phones(folder, p.code_file).worn_out(HE)


@pytest.mark.parametrize("said", ["[]", '{"wrong": 3}', '{"wrong": {"a": 5, "b": ["x", null]}, "asked": []}', "{"])
def test_a_damaged_count(tmp_path, said):
    (tmp_path / "tries.json").write_text(said)
    assert phones.Phones(str(tmp_path), str(tmp_path / "code")).new_code(ME)


@pytest.mark.parametrize(
    "bad",
    ["\ud800", "\u0661\u0662\u0663\u0664\u0665\u0666", "12345", "1234567", "123456\n", "", None, 123456, [1], {"a": 1}],
)
def test_what_is_no_code_is_a_wrong_one(it, bad):  # noqa: F811
    it("/api/pair", {})
    a = it("/api/code", {"code": bad})
    assert a.status == 403 and json.loads(a.text)["error"] == "Wrong code"
    assert it.remote.phones._many(it.remote.phones.wrong, 60, "127.0.0.1") == 1


# ---- the list


def test_what_a_phone_is_called():
    names = {
        APP % "Pixel 7 Build/UQ1A.231205.015": "Pixel 7",
        APP % "SM-S911B": "SM-S911B",
        APP % "K": "Android app",
        WEB: "Android Chrome",
        WEB.replace("; K)", "; moto g(7) power)"): "moto g(7) power Chrome",
        "Mozilla/5.0 (Android 14; Mobile; rv:130.0) Gecko/130.0 Firefox/130.0": "Android Firefox",
        "Mozilla/5.0 (Linux; U; Android 9; de-de; Redmi Note 8 Build/PKQ1) Chrome/90 Safari/1": "Redmi Note 8 Chrome",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Version/17.0 Safari/604.1": "iPhone Safari",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0 Safari/537.36 Edg/130.0": "Computer Edge",
        "TV home screen/1.0": "TV home screen",
        "": "Phone",
        None: "Phone",
    }
    assert {agent: remote.phone_name(agent) for agent in names} == names


def test_the_list_and_what_can_be_done_there(it):  # noqa: F811
    one, two = it.pair(), it.pair()
    list_ = lambda t: json.loads(it("/api/phones", cookie=t).text)["phones"]  # noqa: E731
    do = lambda t, **more: it("/api/phones", more, cookie=t)  # noqa: E731
    mine, his = list_(one)
    assert [mine["here"], his["here"]] == [True, False] and [mine["name"], his["name"]] == ["Phone", "Phone 2"]
    assert abs(mine["used"] - time.time()) < 90 and set(mine) == {"id", "name", "since", "used", "here"}
    assert (
        one not in it("/api/phones", cookie=one).text.decode()
        and phones.mark(one) not in it("/api/phones", cookie=one).text.decode()
    )
    a = do(one, id=his["id"], name="  Kitchen \n tablet ")
    assert [p["name"] for p in json.loads(a.text)["phones"]] == ["Phone", "Kitchen tablet"]
    for wrong in (
        {"id": his["id"]},
        {"id": his["id"], "name": " "},
        {"id": his["id"], "name": 5},
        {"id": his["id"], "forget": "yes"},
        {},
    ):
        assert do(one, **wrong).status == 400, wrong
    for nobody in ("", None, 5, his["id"][:8], phones.mark(two), "f" * 16):
        assert do(one, id=nobody, forget=True).status == 404 and do(one, id=nobody, name="y").status == 404, nobody
    for taken in ("phone", "PHONE", "all", " All "):
        assert do(one, id=his["id"], name=taken).status == 400, taken
    assert do(one, id=his["id"], name="Kitchen Tablet").status == 200
    assert (
        do(one, id=his["id"], forget=True).status == 200
        and it("/api/state", cookie=two).status == 401
        and it("/api/state", cookie=one).status == 200
    )
    a = do(one, id=mine["id"], forget=True)
    assert a.status == 409 and it("/api/state", cookie=one).status == 200
    assert do(one, id=mine["id"], forget=True, here=True).status == 200 and it("/api/state", cookie=one).status == 401


def test_nobody_without_a_pass(it):  # noqa: F811
    t = it.pair()
    id_ = phones.mark(t)[:16]
    for body in (None, {"id": id_, "forget": True, "here": True}, {"id": id_, "name": "x"}, {"seen": [id_]}):
        assert it("/api/phones", body).status == 401 and it("/api/phones", body, cookie="x").status == 401
    assert [p["name"] for p in it.remote.phones.list()] == ["Phone"]


def test_the_others_hear_of_a_new_one_once(it):  # noqa: F811
    one = it.pair()
    first = lambda t: json.loads(it("/api/recent?new=1", cookie=t).text)["new"]  # noqa: E731
    assert first(one) == []
    two, three = it.pair(), it.pair()
    names = [p["name"] for p in first(one)]
    assert (
        sorted(names) == ["Phone 2", "Phone 3"]
        and [p["name"] for p in first(two)] == ["Phone 3"]
        and first(three) == []
    )
    assert "new" not in json.loads(it("/api/recent", cookie=one).text)  # not above a list that somebody looks at
    it("/api/phones", {"id": phones.mark(three)[:16], "forget": True}, cookie=two)
    assert [p["name"] for p in first(one)] == ["Phone 2"]
    it("/api/phones", {"id": phones.mark(two)[:16], "name": "TV home screen"}, cookie=two)
    said = json.loads(it("/api/recent?new=1", cookie=one).text)["new"]
    assert [n["name"] for n in said] == ["Phone 2"]  # as it came, whatever it calls itself since
    it.remote.phones.asked.clear()
    late = it.pair()
    assert it("/api/phones", {"seen": [n["id"] for n in said]}, cookie=one).status == 200
    # who came between is not lost
    assert [n["id"] for n in json.loads(it("/api/recent?new=1", cookie=one).text)["new"]] == [phones.mark(late)[:16]]


OTHER = "import sys; sys.path.insert(0, sys.argv[1]); import phones; p = phones.Phones(sys.argv[2], sys.argv[3])\n"


@pytest.mark.skipif(not accent.fcntl, reason="Windows has no such lock")
def test_the_command_on_the_box_and_a_new_name_at_the_same_moment(p):  # noqa: F811
    """a phone that `remote.py forget` puts out never comes back, whatever is written beside it"""
    tokens = {n: p.let_in(p.box_code(), "phone-%d" % n, ME) for n in range(40)}
    keep = phones.mark(p.let_in(p.box_code(), "keep", ME))[:16]
    code = "for n in range(40): assert p.forget('phone-%d' % n) == 1"
    it_ = subprocess.Popen(
        [sys.executable, "-c", OTHER + code, os.path.dirname(phones.__file__), os.path.dirname(p.path), p.code_file]
    )
    n = 0
    while it_.poll() is None:
        n += 1
        assert p.rename(keep, "name %d" % n)
    assert (
        it_.returncode == 0
        and n > 5
        and not any(map(p.known, tokens.values()))
        and [q["name"] for q in p.list()] == ["name %d" % n]
    )


@pytest.mark.skipif(not accent.fcntl, reason="Windows has no such lock")
def test_a_turn_that_does_not_come(p, monkeypatch):  # noqa: F811
    monkeypatch.setattr(phones, "TURN", 0.2)
    token = p.let_in(p.box_code(), "a", ME)
    with open(p.turn_file, "a") as f:
        accent.fcntl.flock(f, accent.fcntl.LOCK_EX)
        with pytest.raises(OSError):
            p.drop(phones.mark(token)[:16])
    assert p.known(token) and p.drop(phones.mark(token)[:16]) and not p.known(token)


# ---- from the box itself, and the cards


def test_a_code_from_the_box_when_nothing_else_is_left(p):  # noqa: F811
    p.wrong = {ME: [time.monotonic()] * phones.WRONG, HE: [time.monotonic()] * phones.MOST}
    code = p.box_code()
    assert len(code) == 8 and p.new_code(ME) is None and p.worn_out(ME)
    for _ in range(phones.BOX + 5):
        assert p.let_in(wrong_one(code), "x", HE) is None
    # who guesses loses his own tries
    assert p.let_in(code, "x", HE) is None and p.waits(ME) and p.let_in(code, "x", ME)


def test_a_code_from_the_box_ends_after_a_thousand(p):  # noqa: F811
    code = p.box_code()
    for n in range(phones.BOX_ALL // phones.BOX):
        for _ in range(phones.BOX):
            p.let_in(wrong_one(code), "x", "10.0.0.%d" % n)
    assert p.let_in(code, "x", ME) is None


def test_the_cards_on_the_tv(p, monkeypatch):  # noqa: F811
    monkeypatch.setattr(code_card, "CODE_FILE", p.code_file)
    real, on = phones.time.time, [0]
    monkeypatch.setattr(phones.time, "time", lambda: real() + on[0])
    codes = []
    for n in range(5):
        on[0] += 1
        codes.append(p.new_code("192.168.1.%d" % n))
        assert len({code_card.place(c) for c in codes} - {None}) == min(n + 1, phones.CARDS)  # none lies on another
    assert [code_card.place(c) for c in codes] == [None, None, 2, 0, 1]
    assert p.let_in(codes[0], "x", "192.168.1.0")  # its card is gone, it is not
    p.box_code()
    assert (
        code_card.place(codes[4]) == 1 and p.let_in(codes[4], "x", "192.168.1.4") and code_card.place(codes[4]) is None
    )


def test_files_from_before(tmp_path):
    """an update: who was let in stays so, and a code of the old form is just none"""
    (tmp_path / "phones.json").write_text(
        json.dumps({phones.mark("t" * 43): {"name": "all", "since": "2026-12-24 10:00"}})
    )
    (tmp_path / "used.json").write_text("{}")
    (tmp_path / "code").write_text('{"code": "123456", "until": %d, "wrong": 0}' % (time.time() + 99))
    p_ = phones.Phones(str(tmp_path), str(tmp_path / "code"))
    assert (
        p_.known("t" * 43) == "all"
        and p_.let_in("123456", "x", ME) is None
        and p_.news(phones.mark("t" * 43)[:16]) == []
    )
    assert (
        [q["name"] for q in p_.list()] == ["all"]
        and p_.let_in(p_.new_code(ME), "ALL", ME)
        and [q["name"] for q in p_.list()] == ["Phone", "all"]
    )


# ---- nobody keeps the others waiting


def test_one_request_does_not_stop_the_service(it):  # noqa: F811
    """Python looks through a text with a regular expression in one go, and no other thread gets a turn meanwhile: it is
    no lock of ours, and there is none for all requests"""
    it("/api/pair", {})
    slow = []

    def ask():
        while len(slow) < 200 and not done:
            began = time.monotonic()
            it("/api/box")
            slow.append(time.monotonic() - began)

    done = []
    beside = threading.Thread(target=ask)
    beside.start()
    for sign in "(", "((; ", "(;", ":", "=;", " ;":
        big = (sign * 60000)[:60000]
        began = time.monotonic()
        it("/api/code", {"code": "1"}, User_Agent=big)
        it("/api/state", Cookie="batocera_phone" + big)
        it("/api/box", Accept_Language=big)
        it("/api/box", host="a" + big.replace(" ", ""))
        assert time.monotonic() - began < 2, sign
    done.append(1)
    beside.join()
    assert max(slow) < 1


HARD = [
    "can you please ",
    "please ",
    "so just now ",
    "a",
    "a ",
    " on the ",
    "put ",
    "the ",
    "season 1 ",
    "s1 ",
    "1x1 ",
    "(",
    "[",
    "((",
    "'",
    ", ",
    "i would like to ",
    "movie ",
    "\u00e9",
    "-",
    "9",
    " for ",
]


def test_what_somebody_types_is_soon_understood():
    dice, worst = random.Random(5), 0
    texts = [w * 9000 for w in HARD] + ["".join(dice.choice(HARD) for _ in range(60)) for _ in range(400)]
    for text in texts:
        began = time.perf_counter()
        match.Wish(text)
        worst = max(worst, time.perf_counter() - began)
    assert worst < 0.5


def test_other_texts_from_outside(tmp_path):
    for sign in "(", ")(", " ", ",", "/", "/a", "a.", ":", ":1", "[":
        text = sign * 20000
        for what in (
            remote.phone_name,
            remote.poster,
            home.our_name,
            box.title,
            lambda t: remote.number(t, range(9)),
            lambda t: phones.Phones(str(tmp_path), str(tmp_path / "c")).let_in(t, "x", ME),
        ):
            began = time.perf_counter()
            what(text[:4096] if what in (box.title,) else text)
            assert time.perf_counter() - began < 0.5, (sign, what)
