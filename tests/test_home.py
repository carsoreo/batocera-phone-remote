import hashlib, hmac, json, os, socket, threading, xml.etree.ElementTree as ET
import home, phones
from test_server import it  # noqa: F401

ASK = home.QUESTION + b"0123456789abcdef" + bytes(170)


def test_who_we_are(tmp_path, monkeypatch, forest):
    monkeypatch.setattr(home.socket, "gethostname", lambda: "BATOCERA")
    h = home.Home(str(tmp_path))
    assert (h.name, h.port) == ("Batocera remote", 8096) and home.Home(str(tmp_path)).id == h.id
    for said, name, port in (
        ({"name": " Living\n room ", "port": 8097}, "Living room", 8097),
        ({"name": "x" * 99, "port": "8097"}, "x" * 40, 8096),
        ({"name": None, "port": 80}, "Batocera remote", 8096),
        ({"port": True}, "Batocera remote", 8096),
        ([], "Batocera remote", 8096),
    ):
        forest.write_text(json.dumps({"remote": said}))
        h = home.Home(str(tmp_path))
        assert (h.name, h.port) == (name, port), said
    (tmp_path / "box.json").write_text('{"id": "../x"}'); assert len(home.Home(str(tmp_path)).id) == 16


def test_avahis_file(tmp_path, capsys, monkeypatch):
    """the box's name in the network, whatever the phones call it"""
    monkeypatch.setattr(home, "host", lambda: 'A <b> & "c"')
    h = home.Home(str(tmp_path))
    h.announce(str(tmp_path))
    file = tmp_path / "batocera-phone.service"
    e = ET.fromstring(file.read_text(encoding="utf-8").split("\n", 2)[2])
    assert (
        e.findtext("name") == 'A <b> & "c"'
        and e.findtext("service/type") == "_batocera-phone._tcp"
        and e.findtext("service/port") == "8096"
        and e.findtext("service/txt-record") == "id=" + h.id
        and sorted(os.listdir(tmp_path)) == ["batocera-phone.service", "box.json"]
    )
    monkeypatch.setattr(home, "host", lambda: "ü" * 40)
    home.Home(str(tmp_path)).announce(str(tmp_path))
    name = ET.fromstring(file.read_text(encoding="utf-8").split("\n", 2)[2]).findtext("name")
    assert name == "ü" * 31
    # a box without Avahi: the service goes on
    h.announce(str(tmp_path / "none")); assert "not announced" in capsys.readouterr().out


def test_the_small_question(tmp_path):
    h = home.Home(str(tmp_path))
    said = h.answer(ASK)
    assert json.loads(said) == {"remote": "0123456789abcdef", "id": h.id, "port": 8096} and len(said) < home.LONG
    for other in (
        b"",
        ASK[:100],
        ASK + bytes(600),
        b"x" + ASK,
        home.QUESTION + b'"}, {"x": "aaaaa' + bytes(170),
        home.QUESTION + bytes(190),
    ):
        assert h.answer(other) is None, other[:30]


def test_it_answers_over_the_network_and_not_without_end(tmp_path):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    threading.Thread(target=home.Home(str(tmp_path)).listen, args=("127.0.0.1", port), daemon=True).start(); got = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(.5)
        for _ in range(20):
            s.sendto(ASK, ("127.0.0.1", port))
            try: assert b"0123456789abcdef" in s.recv(500); break
            except OSError: pass
        else: raise AssertionError("no answer")
        for _ in range(300): s.sendto(ASK, ("127.0.0.1", port))
        try:
            while s.recv(500): got += 1
        except OSError: pass
    assert got <= 3 * home.EACH


def test_a_name_of_its_own():
    for said in ("livingroom:8096", "LivingRoom.local", "batocera", "192.168.1.7:8096"):
        assert home.our_name(said, lambda: "LivingRoom"), said
    for said in ("other", "livingroom.evil.example", "evil.local", "", None):
        assert not home.our_name(said, lambda: "LivingRoom") and not home.our_name(said, lambda: ""), said


def test_everybody_at_home_may_know_who_we_are(it):  # noqa: F811
    a = it("/api/box")
    assert (
        a.status == 200
        and json.loads(a.text) == {"remote": "batoceraphone", "id": it.remote.home.id, "name": it.remote.home.name}
        and it("/api/box", host="evil.example").status == 403
        and not a.getheader("Access-Control-Allow-Origin")
    )


def test_the_box_shows_that_it_knows_a_phone(it):  # noqa: F811
    token = it.pair()
    mark = hashlib.sha256(token.encode()).hexdigest()
    who = hashlib.sha256(("who " + mark).encode()).hexdigest()
    sign = "a" * 32
    a = it("/api/known", {"who": who, "sign": sign})
    assert (
        json.loads(a.text)
        == {"proof": hmac.new(mark.encode(), ("%s 127.0.0.1:%d" % (sign, it.port)).encode(), "sha256").hexdigest()}
        and token not in str(a.getheaders())
        and mark.encode() not in a.text
    )
    for ask in (
        {"who": "0" * 64, "sign": sign},
        {"who": who, "sign": "short"},
        {"who": "é", "sign": sign},
        {"who": mark, "sign": sign},
        {},
        {"who": ["x"], "sign": {}},
    ):
        assert it("/api/known", ask).status == 404, ask
    phones.Phones(os.path.dirname(it.remote.phones.path)).forget("all")
    assert it("/api/known", {"who": who, "sign": sign}).status == 404
