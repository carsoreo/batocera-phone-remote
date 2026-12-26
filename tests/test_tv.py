import json, os, socket, threading, time
import pytest
import remote
import tv
from tv_stand_in import StandIn, polo, remote_pb


def wait(true, seconds=4):
    end = time.monotonic() + seconds
    while not true(): assert time.monotonic() < end; time.sleep(.03)


@pytest.fixture
def it(tmp_path):
    set_ = StandIn(tmp_path)
    ours = tmp_path / "ours"
    ours.mkdir()
    t = tv.Tv(str(ours), lambda port: ["127.0.0.1"], set_.ports, lambda: None)
    tv.make_pass(t.pem); set_.trust(t.pem); yield set_, t; t.close(); set_.close()


def pair(set_, t): t.ask_in(); wait(lambda: set_.code); t.let_in(set_.code)


def before(t):
    """a TV that was connected before there was a choice of inputs"""
    wait(lambda: "print" in tv.library.read(t.file, {}))
    said = tv.library.read(t.file, {})
    said.pop("input", None)
    said.pop("way", None)
    # whole at once, as the program does it: its thread may be reading
    tv.library.write(t.file, json.dumps(said))


def test_numbers():
    for n in (0, 1, 127, 128, 300, 2 ** 31, 2 ** 40): assert tv.take(tv.number(n), 0) == (n, len(tv.number(n)))
    said = tv.unpack(tv.pack((1, 2), (10, ((1, "ab"), (2, b"\x00"))), (3, True)))
    assert said[1] == 2 and tv.unpack(said[10]) == {1: b"ab", 2: b"\x00"} and said[3] == 1
    for bad in (b"\x0a\x05ab", b"\x80", b"\x0f", b"\xff" * 12):
        with pytest.raises(ValueError): tv.unpack(bad)


@pytest.mark.skipif(not polo, reason="without androidtvremote2")
def test_the_words_are_the_right_ones():
    m = polo.OuterMessage(); m.ParseFromString(tv.pack((1, 2), (2, 200), (20, ((1, ((1, 3), (2, 6))), (3, 1)))))
    assert (
        m.protocol_version == 2
        and m.status == polo.OuterMessage.Status.STATUS_OK
        and m.options.preferred_role == polo.Options.RoleType.ROLE_TYPE_INPUT
        and m.options.input_encodings[0].type == polo.Options.Encoding.ENCODING_TYPE_HEXADECIMAL
        and m.options.input_encodings[0].symbol_length == 6
    )
    m = polo.OuterMessage()
    m.ParseFromString(tv.pack((1, 2), (2, 200), (30, ((1, ((1, 3), (2, 6))), (2, 1)))))
    assert (
        m.configuration.client_role == polo.Options.RoleType.ROLE_TYPE_INPUT
        and m.configuration.encoding.symbol_length == 6
    )
    m = polo.OuterMessage()
    m.ParseFromString(tv.pack((1, 2), (2, 200), (10, ((1, "atvremote"), (2, "Living room")))))
    assert m.pairing_request.client_name == "Living room" and m.pairing_request.service_name == "atvremote"
    m = polo.OuterMessage(); m.ParseFromString(tv.pack((40, ((1, b"xy"),)))); assert m.secret.secret == b"xy"
    names = {
        "up": "DPAD_UP",
        "down": "DPAD_DOWN",
        "left": "DPAD_LEFT",
        "right": "DPAD_RIGHT",
        "ok": "DPAD_CENTER",
        "back": "BACK",
        "home": "HOME",
        "louder": "VOLUME_UP",
        "quieter": "VOLUME_DOWN",
        "mute": "VOLUME_MUTE",
        "power": "POWER",
        "play": "MEDIA_PLAY_PAUSE",
        "menu": "MENU",
        "delete": "DEL",
        "enter": "ENTER",
    }
    assert {k: remote_pb.RemoteKeyCode.Value("KEYCODE_" + n) for k, n in names.items()} == tv.CODES
    m = remote_pb.RemoteMessage()
    m.ParseFromString(tv.pack((10, ((1, 26), (2, 3)))))
    assert m.remote_key_inject.key_code == 26 and m.remote_key_inject.direction == remote_pb.RemoteDirection.SHORT
    m = remote_pb.RemoteMessage()
    m.ParseFromString(tv.pack((21, ((1, 7), (2, 9), (3, ((1, 1), (2, ((1, 2), (2, 2), (3, "hé")))))))))
    e = m.remote_ime_batch_edit
    assert (e.ime_counter, e.field_counter, e.edit_info[0].insert, e.edit_info[0].text_field_status.value) == (
        7,
        9,
        1,
        "hé",
    )
    m = remote_pb.RemoteMessage()
    m.ParseFromString(tv.pack((90, ((1, "content://x"),))))
    assert m.remote_app_link_launch_request.app_link == "content://x"
    m = remote_pb.RemoteMessage(); m.ParseFromString(tv.pack((9, ((1, 5),)))); assert m.remote_ping_response.val1 == 5


def test_let_in_and_keys(it):
    set_, t = it
    assert t.state() == {"paired": False, "near": False}
    t.ask_in()
    wait(lambda: set_.code)
    wrong = "%02X" % (int(set_.code[:2], 16) ^ 1) + set_.code[2:]
    for bad in (wrong, "12", "GGGGGG", ""):
        with pytest.raises(tv.NoTv): t.let_in(bad)
    t.let_in(" " + set_.code[:3].lower() + " " + set_.code[3:])
    wait(lambda: t.state().get("app"))
    said = t.state()
    assert (said["on"], said["volume"], said["most"], said["muted"]) == (False, 23, 100, False)
    wait(lambda: t.state().get("app"))
    before(t)
    for key in ("up", "back", "input"):
        with pytest.raises(tv.NoTv): t.press(key)                          # some keys wake a TV that is off
    with pytest.raises(tv.NoTv): t.type("x")
    assert not set_.got and t.switch(True) and set_.got == [26]
    set_.got.clear()
    t.press("louder")
    t.press("up")
    wait(lambda: set_.got == [24, 19])
    assert set_.features == tv.PING | tv.KEY | tv.IME | tv.POWER | tv.VOLUME | tv.LINK & 639
    # another field since: the TV says so only on a new line
    set_.field = 12; t.type("hello"); wait(lambda: set_.typed); assert (set_.typed[0][1], set_.typed[0][2]) == (7, 12)
    set_.field = 0
    with pytest.raises(tv.NoTv): t.type("x")
    set_.ping(); wait(lambda: "pong" in set_.got)
    if os.name != "nt": assert os.stat(t.pem).st_mode & 0o077 == 0


def test_power_is_pressed_once_and_only_when_it_must(it):
    set_, t = it
    pair(set_, t)
    assert t.switch(True) and set_.got == [26]
    assert t.switch(True) and set_.got == [26]
    assert t.switch(False) and set_.got == [26, 26] and not set_.on


def test_a_tv_that_takes_its_time_is_not_switched_twice(it):
    # it was on: we only had not heard yet
    set_, t = it; set_.on, set_.lazy = True, 1; pair(set_, t); assert t.switch(True) and set_.got == []


def test_show_box(it, monkeypatch):
    monkeypatch.setattr(tv, "SETTLED", 0.1)
    set_, t = it
    assert t.show_box() and not set_.got
    pair(set_, t)
    before(t)
    link = "content://android.media.tv/passthrough/com.tcl.tvinput%2F.TvPassThroughService%2FHW15"
    assert t.show_box() and set_.on
    wait(lambda: set_.got == [26, link])
    assert t.show_box()
    wait(lambda: set_.got == [26, link, link])


def test_two_who_want_the_same(it):
    for on in (True, False):
        set_, t = it; set_.slow, set_.got[:] = .6, []; set_.known or pair(set_, t); said = []
        both = [threading.Thread(target=lambda: said.append(t.switch(on))) for _ in range(2)]
        for one in both: one.start(); time.sleep(.2)
        for one in both: one.join()
        assert said == [True, True] and set_.on is on and set_.got == [26]


def test_a_slow_tv_gets_one_press(it):
    set_, t = it
    set_.slow = 3
    pair(set_, t)
    assert t.switch(True, 1) is False and set_.got == [26]
    wait(lambda: t.on)
    assert t.switch(True) and set_.got == [26]


def test_a_state_that_is_old_is_not_believed(it, monkeypatch):
    # somebody used the real remote
    set_, t = it
    pair(set_, t)
    wait(lambda: t.state().get("there"))
    first = t.line
    set_.on = True
    t.heard = -99
    assert t.switch(True) and set_.got == [] and t.line is not first


def test_an_old_on_is_not_believed(it):
    set_, t = it
    set_.on = True
    pair(set_, t)
    wait(lambda: t.state().get("on"))
    set_.on = False
    t.heard = -99
    assert t.switch(True) and set_.on and set_.got == [26]


def test_a_key_is_not_given_to_a_line_that_says_nothing(it):
    """the TV's Wi-Fi is gone and nobody was told: what is sent then comes all at once when it is back"""
    set_, t = it; set_.on = True; pair(set_, t); wait(lambda: t.state().get("there"))
    # late, but there: the line stays
    t.heard = time.monotonic() - 10.5; first = t.line; t.press("up"); wait(lambda: set_.got); assert set_.got == [19] and t.line is first; set_.got.clear()
    doors, t.heard, t.ports = t.ports, -99, (1, 1)
    with pytest.raises(tv.NoTv): t.press("louder")
    t.ports = doors; time.sleep(.3); assert set_.got == []
    # it is back, or it only was late: a new line, and one press is one
    wait(lambda: t.state().get("there")); t.heard = -99; second = t.line
    t.press("louder"); wait(lambda: set_.got); time.sleep(.2); assert set_.got == [24] and t.line not in (first, second)


def test_cancelled_before_it_came_on(it):
    set_, t = it
    pair(set_, t)
    assert t.show_box(lambda: True) is False
    time.sleep(0.3)
    assert not set_.on and not set_.got


def test_it_is_on_and_no_line_yet(it):
    set_, t = it
    set_.on = True
    pair(set_, t)
    before(t)
    wait(lambda: t.line)
    t.close()
    wait(lambda: not t.running)
    assert t.show_box()
    wait(lambda: set_.got == [tv.ways("TCL", 1)[0]])


def test_no_search_while_nobody_presses_anything(tmp_path):
    looked = []
    t = tv.Tv(str(tmp_path), lambda port: looked.append(port) or [], (1, 1))
    (tmp_path / "tv.json").write_text('{"host": "127.0.0.1"}')
    (tmp_path / "tv.pem").write_text("")
    for _ in range(6): t.tried = -99; t.keep(); wait(lambda: not t.running, 6)
    assert not looked; t.wanted = True
    for _ in range(4): t.tried = -99; t.keep(); wait(lambda: not t.running, 6)
    assert len(looked) == 1


def test_closing_wakes_who_listens(it):
    set_, t = it
    pair(set_, t)
    wait(lambda: t.line)
    t.close()
    wait(lambda: not t.running, 1)


def test_comes_back_after_the_line_broke(it):
    set_, t = it
    set_.on = True
    pair(set_, t)
    wait(lambda: t.state().get("there"))
    set_.hang_up()
    wait(lambda: not t.state().get("there"))
    t.press("home")
    wait(lambda: set_.got == [3])


def test_the_line_goes_when_nobody_looks(it, monkeypatch):
    set_, t = it
    monkeypatch.setattr(tv, "IDLE", 0.2)
    pair(set_, t)
    wait(lambda: t.line)
    time.sleep(0.4)
    set_.ping()
    wait(lambda: t.line is None)


def test_another_program_asks_if_it_is_on(it, monkeypatch, tmp_path, capsys):
    """a screensaver, say: a word, and no key and no search in the network"""
    set_, t = it
    pair(set_, t)
    wait(lambda: t.line)
    t.find = lambda port: pytest.fail("looked for the TV")
    for on in (False, True):
        set_.on = on; t.close(); wait(lambda: not t.running); t.tried = -99
        assert t.power() is on and t.line is None
    set_.hang_up(); assert not set_.got
    alone = tv.Tv(str(tmp_path / "none"), lambda port: [], (1, 1)); assert alone.power() is None
    monkeypatch.setattr(remote.tv, "Tv", lambda folder: t)
    for said, word in ((True, "on"), (False, "off"), (None, "unknown")):
        monkeypatch.setattr(t, "power", lambda: said)
        assert remote.main(["tv"]) == 0 and capsys.readouterr().out == word + "\n"
    monkeypatch.setattr(remote.settings, "get", lambda key: "none"); monkeypatch.setattr(t, "power", lambda: pytest.fail("asked"))
    assert remote.main(["tv"]) == 0 and capsys.readouterr().out == "unknown\n"


def test_no_tv(tmp_path):
    t = tv.Tv(str(tmp_path), lambda port: [], (1, 1))
    with pytest.raises(tv.NoTv): t.ask_in()
    with pytest.raises(tv.NoTv): t.let_in("A1B2C3")
    (tmp_path / "tv.json").write_text('{"host": "127.0.0.1"}')
    assert t.state()["paired"] and not t.state()["there"] and t.switch(True, 1) is False


# ---- others at home who say they are the TV

class Anybody(set):
    def __contains__(self, _): return True


@pytest.fixture
def liar(it, tmp_path):
    """takes every pass, and is on"""
    (tmp_path / "liar").mkdir()
    one = StandIn(tmp_path / "liar", True, slow=0)
    one.known = Anybody()
    one.trust(it[1].pem)
    yield one
    one.close()


def test_another_one_at_the_address_of_the_tv(it, liar):
    set_, t = it
    set_.on = True
    pair(set_, t)
    wait(lambda: t.state().get("there"))
    wait(lambda: len(tv.library.read(t.file, {}).get("print", "")) == 64)
    t.close(); wait(lambda: not t.running); t.ports = liar.ports[0], set_.ports[1]; t.tried = -99
    with pytest.raises(tv.NoTv): t.type("my password")
    # the page offers to connect it again
    assert not liar.typed and not liar.got and t.line is None and t.state() == {"paired": False, "near": True}
    # it was only away
    t.ports = set_.ports
    t.tried = -99
    wait(lambda: t.state().get("there"))
    t.press("home")
    wait(lambda: 3 in set_.got)


def test_a_tv_that_has_moved_is_known_by_its_certificate(it, liar, monkeypatch):
    set_, t = it
    set_.on = True
    pair(set_, t)
    wait(lambda: t.state().get("there"))
    wait(lambda: "print" in tv.library.read(t.file, {}))
    t.close()
    wait(lambda: not t.running)
    said = tv.library.read(t.file, {})
    tv.library.write(t.file, json.dumps({**said, "host": "gone"}))
    real, asked = tv.Line.__init__, []
    def line(self, host, port, *more):
        asked.append(host)
        if host == "gone": raise ConnectionRefusedError()
        return real(self, "127.0.0.1", {"liar": liar}.get(host, set_).ports[0], *more)
    monkeypatch.setattr(tv.Line, "__init__", line)
    t.find, t.failed, t.wanted, t.tried = lambda port: ["liar", "tv"], 5, True, -99
    wait(lambda: t.state().get("there") and tv.library.read(t.file, {}).get("host") == "tv")
    assert asked[-2:] == ["liar", "tv"] and tv.library.read(t.file, {}) == {**said, "host": "tv"} and not liar.got


def test_who_was_let_in_before_there_were_prints(it, liar):
    """a file from before: the TV at its address is taken as it is, another address is not"""
    set_, t = it
    set_.on = True
    pair(set_, t)
    wait(lambda: t.state().get("there"))
    t.close()
    wait(lambda: not t.running)
    wait(lambda: "print" in tv.library.read(t.file, {}))
    tv.library.write(t.file, '{"host": "127.0.0.9"}')
    t.ports = liar.ports[0], set_.ports[1]
    t.failed, t.wanted, t.tried = 5, True, -99
    t.keep()
    wait(lambda: not t.running, 8)
    assert not liar.lines and tv.library.read(t.file, {}) == {"host": "127.0.0.9"} and t.gone
    tv.library.write(t.file, '{"host": "127.0.0.1"}')
    t.ports = set_.ports
    t.tried = -99
    wait(lambda: t.state().get("there"))
    wait(lambda: "print" in tv.library.read(t.file, {}))


def test_one_that_only_talks(it, monkeypatch):
    set_, t = it; monkeypatch.setattr(tv, "ASKING", 2)
    def talk(line):
        line.hear()
        while True: line.send((1, 2), (2, 200), (99, "x")); time.sleep(.05)
    set_._let_in = talk
    set_.doors[1].close()
    set_.doors[1] = set_._door(talk)
    t.ports = set_.ports[0], set_.doors[1].getsockname()[1]
    tv.library.write(t.file, '{"host": "127.0.0.1"}')
    said = []
    began = time.monotonic()
    asking = threading.Thread(target=lambda: pytest.raises(tv.NoTv, t.ask_in) and said.append(time.monotonic() - began))
    asking.start()
    time.sleep(0.4)
    # the page goes on meanwhile, and it ends
    began_ = time.monotonic()
    t.state()
    assert time.monotonic() - began_ < 0.5
    asking.join(6)
    assert said and said[0] < 4


def test_a_line_that_comes_a_letter_at_a_time(tmp_path):
    door = socket.create_server(("127.0.0.1", 0)); tv.make_pass(str(tmp_path / "pem"))
    def drip():
        c, _ = door.accept(); c.recv(4096)
        try:
            for b in b"\x16\x03\x03\x40\x00" + b"\x02" * 99: c.sendall(bytes([b])); time.sleep(.15)
        except OSError: pass
    threading.Thread(target=drip, daemon=True).start(); began = time.monotonic()
    with pytest.raises(OSError): tv.Line("127.0.0.1", door.getsockname()[1], str(tmp_path / "pem"), .4)
    assert time.monotonic() - began < 2; door.close()


def test_words_of_the_wrong_kind(it):
    set_, t = it
    set_.on = True
    pair(set_, t)
    wait(lambda: t.state().get("there"))
    wait(lambda: t.state().get("app"))
    for strange in ((50, ((6, "loud"), (7, "loud"))), (22, ((2, ((1, "x"),)),)), (8, ((1, "x"),))):
        set_.lines[-1].send(strange)
    wait(lambda: t.level == 0)
    json.dumps(t.state())
    set_.lines[-1].send((50, 5))
    wait(lambda: t.line is None)
    wait(lambda: t.state().get("there"))


@pytest.mark.parametrize("said", ["[]", "null", '{"host": ', "\x00"])
def test_a_damaged_file(tmp_path, said):
    (tmp_path / "tv.json").write_text(said)
    assert tv.Tv(str(tmp_path), lambda port: []).state() == {"paired": False, "near": False}


# ---- the input of the box

def test_the_ways_to_an_input():
    first = lambda maker, n: tv.ways(maker, n)[0].rsplit("passthrough/", 1)[-1]
    assert (
        first("TCL X100", 1) == "com.tcl.tvinput%2F.TvPassThroughService%2FHW15"
        and first("tcl", 4).endswith("HW18")
        and first("Sony BRAVIA 4K", 3) == "com.sony.dtv.tvinput.external%2F.ExternalTvInputService%2FHW4"
    )
    assert (
        first("Philips 55OLED", 1) == "com.mediatek.tvinput%2F.hdmi.HDMIInputService%2FHW5"
        and first("Xiaomi MiTV-MSSP1", 2).endswith("HW5")
        and first("Hisense", 1).endswith("HW2")
        and first("Skyworth", 2) == "key"
        and first("", 1) == "key"
    )
    assert tv.ways("tcl", 2)[1].endswith("HW1413744384") and tv.ways("Xiaomi", 3)[1].endswith(
        ".services.Hdmi3InputService%2FHW7"
    )
    for maker in ("TCL", "Sony", "", "LG"):
        for n in tv.INPUTS:
            all_ = tv.ways(maker, n)
            assert len(all_) == len(set(all_)) == len(tv.LINKS) + 1 and all(
                w == "key" or w.startswith(tv.ADDRESS) and "{" not in w for w in all_
            )


@pytest.mark.skipif(not polo, reason="without androidtvremote2")
def test_the_keys_of_the_inputs():
    assert [remote_pb.RemoteKeyCode.Value("KEYCODE_TV_INPUT_HDMI_%d" % n) for n in tv.INPUTS] == [
        tv.KEYS_HDMI + n for n in tv.INPUTS
    ]


def test_an_input_is_tried_and_kept(it, monkeypatch):
    monkeypatch.setattr(tv, "LEAVE", 0.05)
    monkeypatch.setattr(tv, "SETTLED", 0.05)
    set_, t = it
    set_.on = True
    pair(set_, t)
    wait(lambda: t.state().get("on"))
    assert t.state()["input"] is None and t.maker == "TCL X100"
    # nobody has said where the box is: only on
    assert t.show_box() and not set_.got
    with pytest.raises(tv.NoTv): t.press("input")
    with pytest.raises(tv.NoTv): t.keep_input(True)
    many = t.try_input(2, 0)
    wait(lambda: set_.got == [3, tv.ways("TCL", 2)[0]])
    assert many == len(tv.LINKS) + 1 and t.state()["input"] is None
    set_.got.clear()
    t.try_input(2, 2)
    wait(lambda: set_.got == [3, 244])
    t.keep_input(True)
    set_.got.clear()
    assert t.state()["input"] == 2 and "print" in tv.library.read(t.file, {})
    t.press("input")
    wait(lambda: set_.got == [244])
    t.close()
    wait(lambda: not t.running)
    again = tv.Tv(os.path.dirname(t.file), None, set_.ports)
    assert again.input() == (2, "key")
    again.close()
    with pytest.raises(ValueError): t.try_input(2, 99)
    t.keep_input(False); set_.got.clear(); assert t.input() == (0, "") and t.show_box() and not set_.got


def test_connected_again_keeps_the_input(it, monkeypatch):
    monkeypatch.setattr(tv, "LEAVE", 0)
    set_, t = it
    set_.on = True
    pair(set_, t)
    t.try_input(3, 0)
    t.keep_input(True)
    t.close()
    wait(lambda: not t.running)
    set_.code = None
    pair(set_, t)
    assert t.input() == (3, tv.ways("TCL", 3)[0])


@pytest.mark.parametrize(
    "said",
    [
        '{"host": "a", "input": 9, "way": "key"}',
        '{"host": "a", "input": 2}',
        '{"host": "a", "input": "2", "way": "key"}',
        '{"host": "a", "input": [], "way": "key"}',
    ],
)
def test_a_damaged_input_is_none(tmp_path, said):
    (tmp_path / "tv.json").write_text(said)
    assert tv.Tv(str(tmp_path)).input() == (None, "")


def edid(*blocks):
    return bytes(128) + b"".join((b"\x02\x03" + bytes([4 + len(b), 0]) + b).ljust(128, b"\0") for b in blocks)


def test_the_input_that_the_cable_is_in(tmp_path):
    hdmi = lambda a, b=0: b"\x43\x01\x02\x03" + b"\x66\x03\x0c\x00" + bytes([a << 4 | b, 0, 0x80])
    see = lambda: tv.our_input(str(tmp_path / "*" / "edid"))
    assert see() is None
    for name, data, port in (
        ("card1-HDMI-A-1", edid(hdmi(2)), 2),
        ("card1-DP-1", b"", 2),
        ("card1-DP-2", edid(b"\x43\x01"), 2),
        ("card1-HDMI-A-1", edid(b"\x43\x01\x02\x03", hdmi(3, 1)), 3),
        ("card1-HDMI-A-1", edid(b"\x7f\x03\x0c"), None),
        ("card1-HDMI-A-1", edid(hdmi(0)), None),
        ("card1-HDMI-A-1", edid(hdmi(9)), None),
        ("card1-HDMI-A-1", os.urandom(384), None),
        ("card1-HDMI-A-1", edid(hdmi(1)), 1),
        ("card1-HDMI-A-2", edid(hdmi(2)), None),
    ):
        (tmp_path / name).mkdir(exist_ok=True)
        (tmp_path / name / "edid").write_bytes(data)
        found = see()
        assert found == port, (name, port)


def test_a_tv_that_could_be_connected(tmp_path, monkeypatch):
    here = []
    t = tv.Tv(str(tmp_path), lambda port: list(here))
    t.look()
    time.sleep(0.1)
    assert t.state() == {"paired": False, "near": False}
    here.append("a")
    t.look()
    time.sleep(0.1)
    assert not t.state()["near"]
    t.looked = -99; t.look(); wait(lambda: t.state().get("near"))


def test_a_home_without_a_tv_is_not_asked_all_the_time(tmp_path, monkeypatch):
    now, looks = [0.0], []
    t = tv.Tv(str(tmp_path), lambda port: looks.append(now[0]) or [])
    monkeypatch.setattr(tv.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(tv.threading.Thread, "start", lambda self: self.run())
    for _ in range(1800): now[0] += 2; t.look()
    # somebody opens the page: at once
    assert len(looks) <= 10; n = len(looks); now[0] += tv.LOOK; t.look(True); assert len(looks) == n + 1


def test_the_same_tv_at_another_address_keeps_its_input(it):
    set_, t = it
    pair(set_, t)
    wait(lambda: t.line)
    before(t)
    t.close()
    wait(lambda: not t.running)
    said = tv.library.read(t.file, {})
    tv.library.write(t.file, json.dumps({**said, "host": "127.0.0.9"}))
    set_.code = None
    pair(set_, t)
    assert t.input()[0] == 1 and tv.library.read(t.file, {})["host"] == "127.0.0.1"


def test_with_two_tvs_the_next_code_comes_on_the_other_one(it, monkeypatch):
    set_, t = it
    asked, real = [], tv.Line.__init__
    monkeypatch.setattr(
        tv.Line, "__init__", lambda self, host, *more: asked.append(host) or real(self, "127.0.0.1", *more)
    )
    t.find = lambda port: ["bedroom", "living room"]
    for _ in range(3): t.ask_in()
    assert asked == ["bedroom", "living room", "bedroom"]


def test_the_certificate_of_the_code_is_the_one_that_is_kept(it, liar):
    """somebody who takes the TV's address in the second after its code: he has another certificate, and hears
    nothing"""
    set_, t = it; set_.on = True; real = t.ports; t.ask_in(); shown = t.asking[0].print; wait(lambda: set_.code)
    t.ports = liar.ports[0], real[1]
    with pytest.raises(tv.NoTv) as no: t.let_in(set_.code)
    # seen at once
    assert no.value.args[0] == "Another device answers for the TV" and not tv.library.read(t.file, {})
    # and in the second after it
    t.ports = real
    t.ask_in()
    wait(lambda: len(t.asking or ()) == 2)
    keep, t.keep = t.keep, lambda: None
    t.let_in(set_.code)
    t.keep = keep
    t.ports = liar.ports[0], real[1]
    assert tv.library.read(t.file, {})["print"] == shown
    with pytest.raises(tv.NoTv): t.type("my password")
    # the TV is there again: no new code
    wait(lambda: t.gone)
    assert t.state() == {"paired": False, "near": True} and not liar.typed and not liar.got
    t.ports = real
    t.tried = -99
    wait(lambda: t.state().get("there"))
    t.type("my password")
    wait(lambda: set_.typed)
    assert not liar.typed


def test_a_tv_connected_before_goes_on_without_a_code(it):
    """as version 1.0 wrote it down: with the certificate of the door for the keys, or, older, with none"""
    set_, t = it
    set_.on = True
    pair(set_, t)
    wait(lambda: t.state().get("there"))
    said = tv.library.read(t.file, {})
    assert {"host", "print"} <= said.keys()
    for old in ({k: said[k] for k in ("host", "print")}, {"host": said["host"]}):
        t.close()
        wait(lambda: not t.running)
        tv.library.write(t.file, json.dumps(old))
        t.tried = -99
        wait(lambda: t.state().get("there"))
        wait(lambda: tv.library.read(t.file, {}).get("print") == said["print"])
