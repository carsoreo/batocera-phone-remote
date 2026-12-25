"""One thing at a time: what the phone asked for, how far it is, and what is on the screen."""
import threading
import time

import box
import settings
from say import Say


class Busy(Exception): pass


class Running(Exception):
    """something is on that would be stopped"""
    def __init__(self, now): self.now = now


class Jobs:
    def __init__(self, names=lambda rom: None, box_=box, hold=None):
        self.names, self.box, self.hold = names, box_, hold
        self.lock, self.job, self.cancelled, self.waiting = threading.Lock(), None, threading.Event(), None

    def now(self): return self.box.now(self.names)

    def state(self):
        job = self.job
        return {
            "now": self.now(),
            "job": (
                {**{k: job[k] for k in ("name", "text", "state")}, "age": int(time.monotonic() - job["at"])}
                if job
                else None
            ),
        }

    # ---- start something

    def start(self, name, work, ready=False, stop="", first=Say("starting"), done=Say("on_tv"), then=None, beside=None):
        """work(box) does it. first, done: what the phone reads at the start and at the end. stop: the key of what may
        be stopped for it, as the phone was shown it. A "Ready" stops nothing: it waits until nothing is on. then: what
        goes on waiting afterwards. beside(over): done at the same time, the TV, until over() says that nobody wants it
        any more. When it answers False the phone reads that the TV is off"""
        with self.lock:
            if self.job and self.job["state"] == "working": raise Busy()
            on = self.now()
            if on["key"] and not ready and on["key"] != stop: raise Running(on)
            # a "Ready" that still waits gives way
            self.cancelled.set()
            over = self.cancelled = threading.Event()
            job = self.job = {
                "name": name,
                "text": Say("waiting") if ready else first,
                "state": "waiting" if ready else "working",
                "at": time.monotonic(),
            }
            self.waiting = (name, work, beside) if ready else None
        threading.Thread(
            target=self._do, args=(job, work, over, ready, on["key"], done, then, beside), daemon=True
        ).start()

    def _do(self, job, work, over, ready, on, done, then, beside):
        failed = threading.Event()
        def end(state, text):
            if state != "done": failed.set()
            job.update(state=state, text=text, at=time.monotonic())
        try:
            if ready: self._wait(job, over); on = ""
            helper = (
                threading.Thread(
                    target=lambda: tv.append(beside(lambda: over.is_set() or failed.is_set())), daemon=True
                )
                if beside
                else None
            )
            tv = []
            if helper: helper.start()
            work(self.box.Box(over.is_set, lambda text: job.update(text=text), on))
            if helper: helper.join(30)
            end("done", done if tv != [False] else Say("tv_off"))
        except self.box.Over: end("over", Say("cancelled"))
        except self.box.Trouble as e: end("failed", e.args[0])
        except Exception as e:
            # the log hears what went wrong, not what was started: that is nobody's matter there
            end("failed", Say("failed")); print("start: %r" % e, flush=True)
        if then and not over.is_set():
            try: self.start(then[0], then[1], ready=True, beside=then[2])
            except Busy: pass                       # somebody was quicker

    def _wait(self, job, over):
        """until nothing is on and somebody takes a controller. Whoever plays presses buttons too: those do not count"""
        until, looked = time.monotonic() + (self.hold or 60 * settings.get("ready")), [0.0, False]
        late = lambda: over.is_set() or time.monotonic() > until
        def busy():
            if time.monotonic() - looked[0] > 2: looked[:] = time.monotonic(), bool(self.now()["key"])
            return looked[1]
        while True:
            while busy():
                if over.wait(1) or late(): raise self.box.Over()
            here = self.box.someone_there(lambda: late() or busy())
            if late(): raise self.box.Over()
            with self.lock:
                if over.is_set(): raise self.box.Over()
                if here and not self.now()["key"]: return job.update(state="working", text=Say("starting"))
            looked[:] = 0.0, True

    def cancel(self): self.cancelled.set()

    def stop(self, key):
        """the Stop button, for what the phone was shown. A "Ready" that waits for the end of it goes on waiting"""
        now = self.now()
        if not now["key"]: return
        if now["key"] != key: raise Running(now)
        self.start(
            now["name"],
            lambda b: b.stop(),
            stop=key,
            first=Say("stopping"),
            done=Say("stopped"),
            then=self.waiting if self.job and self.job["state"] == "waiting" else None,
        )
