import threading, time, types
import pytest
import box, jobs


class Fake:
    Over, Trouble = box.Over, box.Trouble
    def __init__(self): self.place, self.film, self.here = box.Place("menu"), None, threading.Event()
    def now(self, names):
        if self.place.kind == "game":
            return {
                "place": "game",
                "name": names(self.place.rom) or box.title(self.place.rom),
                "paused": False,
                "key": "game:" + self.place.rom,
            }
        return {
            "place": self.place.kind,
            "name": "",
            "paused": False,
            "key": "",
            **({**self.film, "key": "film:" + self.film["name"]} if self.film else {}),
        }
    def someone_there(self, over):
        while not self.here.is_set():
            if over(): return False
            time.sleep(.01)
        return True

    def Box(self, over, say, may_stop):
        self.may_stop = may_stop
        return types.SimpleNamespace(over=over, say=say, stop=lambda: setattr(self, "place", box.Place("menu")))


def wait(true, seconds=3):
    end = time.monotonic() + seconds
    while not true(): assert time.monotonic() < end; time.sleep(.01)


@pytest.fixture
def it(): f = Fake(); return f, jobs.Jobs(lambda rom: None, f)


def test_done(it):
    f, j = it
    j.start("Dune", lambda b: b.say("Opening Kodi"))
    wait(lambda: j.job["state"] == "done")
    assert j.state()["job"]["text"] == "On the TV"


def test_failed(it):
    f, j = it
    def work(b): raise box.Trouble("Kodi did not open")
    j.start("Dune", work); wait(lambda: j.job["state"] == "failed"); assert j.job["text"] == "Kodi did not open"
    j.start("Dune", lambda b: 1 / 0)
    wait(lambda: j.job["state"] == "failed")
    assert j.job["text"] == "It did not work"


def test_one_at_a_time(it):
    f, j = it; go = threading.Event(); j.start("A", lambda b: go.wait(3))
    with pytest.raises(jobs.Busy): j.start("B", lambda b: None)
    go.set(); wait(lambda: j.job["state"] == "done"); j.start("B", lambda b: None)


def test_asks_before_it_stops_something(it):
    f, j = it; f.place = box.Place("game", "/roms/Tetris (USA).gb", 5); did = []
    with pytest.raises(jobs.Running) as e: j.start("Dune", lambda b: did.append(1))
    assert e.value.now["name"] == "Tetris" and not did
    with pytest.raises(jobs.Running): j.start("Dune", lambda b: did.append(1), stop="game:/roms/other.gb")
    j.start("Dune", lambda b: did.append(1), stop=e.value.now["key"])
    wait(lambda: did)
    assert f.may_stop == e.value.now["key"]


def test_kodi_with_nothing_on_is_free(it):
    f, j = it
    f.place = box.Place("kodi")
    assert j.now()["key"] == ""
    f.film = {"name": "Dune", "paused": False}
    assert j.now()["key"] == "film:Dune"


def test_ready(it):
    f, j = it
    did = []
    j.start("Melee", lambda b: did.append(1), ready=True)
    time.sleep(0.05)
    assert j.job["state"] == "waiting" and not did
    f.here.set(); wait(lambda: did)


def test_ready_stops_nothing(it):
    """whoever plays presses buttons too"""
    f, j = it
    did = []
    f.place = box.Place("game", "/x.gb", 5)
    f.here.set()
    j.start("Melee", lambda b: did.append(1), ready=True)
    time.sleep(0.3)
    assert j.job["state"] == "waiting" and not did and f.place.kind == "game"
    f.place = box.Place("menu"); wait(lambda: did, 6)


def test_ready_waits_again_when_something_begins(it):
    f, j = it
    did = []
    j.start("Melee", lambda b: did.append(1), ready=True)
    f.film = {"name": "Dune", "paused": False}
    f.here.set()
    time.sleep(0.3)
    assert not did and j.job["state"] == "waiting"
    j.cancel()
    wait(lambda: j.job["state"] == "over")


def test_ready_gives_way(it):
    f, j = it
    did = []
    j.start("A", lambda b: did.append("A"), ready=True)
    first = j.job
    j.start("B", lambda b: did.append("B"))
    wait(lambda: did == ["B"] and first["state"] == "over")


def test_ready_ends(it):
    f, j = it; j.hold = .05; j.start("A", lambda b: None, ready=True); wait(lambda: j.job["state"] == "over")
    j.hold = 9; j.start("A", lambda b: None, ready=True); j.cancel(); wait(lambda: j.job["state"] == "over")


def test_stop(it):
    f, j = it; j.stop("x"); assert j.job is None; f.place = box.Place("game", "/x.gb", 5)
    with pytest.raises(jobs.Running): j.stop("game:/other")
    j.stop("game:/x.gb")
    wait(lambda: j.job["state"] == "done")
    assert f.place.kind == "menu" and j.job["text"] == "Stopped"


def test_stop_keeps_what_waits(it):
    f, j = it
    did = []
    f.place = box.Place("game", "/x.gb", 5)
    j.start("Melee", lambda b: did.append(1), ready=True)
    j.stop("game:/x.gb")
    wait(lambda: f.place.kind == "menu" and j.job["name"] == "Melee" and j.job["state"] == "waiting")
    assert not did
    f.here.set()
    wait(lambda: did, 6)


def test_the_tv_beside(it):
    f, j = it
    did = []
    j.start("Dune", lambda b: None, beside=lambda over: did.append(1) or True)
    wait(lambda: j.job["state"] == "done")
    assert did and j.job["text"] == "On the TV"
    j.start("Dune", lambda b: None, beside=lambda over: False)
    wait(lambda: j.job["state"] == "done")
    assert j.job["text"] == "The TV is off"
    j.start("Dune", lambda b: None, ready=True, beside=lambda over: did.append(2))
    time.sleep(0.1)
    assert did == [1]
    f.here.set()
    wait(lambda: did == [1, 2])


def test_the_tv_is_told_when_nobody_wants_it_any_more(it):
    f, j = it; overs = []
    def fails(b): raise box.Trouble("The game is not on the box any more")
    j.start("A", fails, beside=overs.append); wait(lambda: j.job["state"] == "failed" and overs); assert overs[0]()
    go = threading.Event()
    j.start("B", lambda b: go.wait(3), beside=overs.append)
    wait(lambda: len(overs) == 2)
    assert not overs[1]()
    j.cancel()
    assert overs[1]()
    go.set()
