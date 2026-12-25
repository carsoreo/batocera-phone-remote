"""Which phones may use the remote. A phone shows it was let in once, with a code that only the TV shows.

Each address has a code of its own, so nobody at home can use up or end the code that somebody else is typing. How safe
that is: a wrong code is one guess in a million. An address has ten a day. After twenty wrong ones in a day, from all of
them, a new code has eight digits, one in a hundred million; six digits are taken until forty, and none at all from a
thousand on. So whoever tries without a break and from any number of addresses has 40 / 10^6 + 960 / 10^8 = one chance
in 20,000 a day, while the TV shows a card for every code. The counting outlives a restart of the service.

A code that somebody asks for on the box itself is the way in when all of that is used up: it goes by none of these
limits. It always has eight digits, lasts three minutes too, and takes twenty tries from one address and a thousand in
all: 1000 / 10^8, one chance in 100,000 for each such code."""
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time

import accent
import library
import settings

LASTS, TRIES = 180, 5                   # seconds a code is good for, and how many wrong ones end it
OFTEN, OFTEN_ALL = 3, 20                # codes within ten minutes: for one address, and for all of them
WRONG = 10                              # wrong codes within a day, for one address
# and wrong ones within a day for all of them: from LONG on a new code has eight digits, from SIX on one with six is not
# taken any more, from MOST on none is
LONG, SIX, MOST = 20, 40, 1000
BOX, BOX_ALL = 20, 1000                 # tries for a code from the box itself: from one address, and in all
CARDS = 3                               # codes that have a card on the TV at once; the newest ones
TOLD = 5                                # new phones that a phone hears of at once
TURN = 5                                # seconds to wait for the other program: the command on the box
DAY = 86400
# December 2026: a time before this is a box whose clock is not set yet, and says nothing
BUILT = 1798000000


def mark(token): return hashlib.sha256(token.encode()).hexdigest()


class Phones:
    def __init__(self, folder, code_file="/var/run/batocera-phone.code", days=lambda: settings.get("phone_days")):
        self.days = days
        self.news_file = os.path.join(folder, "news.json")
        self.tries_file = os.path.join(folder, "tries.json")
        self.turn_file = os.path.join(folder, "phones.lock")
        self.path, self.used_file, self.code_file, self.lock, self.asked, self.wrong = (
            os.path.join(folder, "phones.json"),
            os.path.join(folder, "used.json"),
            code_file,
            threading.Lock(),
            {},
            {},
        )
        self._remember()

    @contextlib.contextmanager
    def _turn(self):
        """from reading a file to writing it: neither another thread nor `remote.py forget` on the box does that
        meanwhile, or a phone that was put out would be back. OSError when it is not our turn in time: better not done
        than done halfway"""
        with self.lock:
            file = None
            try:
                if accent.fcntl:
                    file = open(self.turn_file, "a")
                    if not accent.hold(file, TURN): raise OSError("phones.lock is held")
                yield
            finally:
                if file: file.close()

    def lasts(self):
        """seconds that a phone is let in for, from its last use: a year, unless the settings say something else"""
        return self.days() * DAY

    def all(self): return library.read(self.path, {})

    def known(self, token):
        """the name of the phone that has this token, or None. The browser drops it at its end, but a copy of it would
        not"""
        if not token or len(token) > 100: return None
        said = mark(token)
        return next(
            (
                p["name"]
                for m, p in self.all().items()
                if hmac.compare_digest(m, said) and time.time() - self.last(m, p) < self.lasts()
            ),
            None,
        )

    def last(self, m, phone):
        """when it was used last. Now, when it was let in while the clock was wrong: a phone is not locked out for
        that"""
        used = library.read(self.used_file, {}).get(m)
        try:
            at = (
                used if isinstance(used, (int, float)) else time.mktime(time.strptime(phone["since"], "%Y-%m-%d %H:%M"))
            )
        except (KeyError, TypeError, ValueError): return 0
        except OverflowError: at = 0
        return at if at >= BUILT else time.time()

    def prove(self, who, sign, place):
        """for a phone that finds us at another address than before: that we know its pass, without the pass. who: what
        it says of itself, from the mark of the pass; sign: its own, new each time; place: where it asked us, so that
        nobody else can hand on our answer"""
        for m, p in self.all().items():
            if (
                len(sign) >= 16
                and hmac.compare_digest(
                    hashlib.sha256(("who " + m).encode()).hexdigest().encode(), who.encode("utf-8", "replace")
                )
                and time.time() - self.last(m, p) < self.lasts()
            ):
                return hmac.new(m.encode(), ("%s %s" % (sign, place)).encode(), "sha256").hexdigest()
        return None

    def used(self, token):
        """all of its time from now on. True when that was written down. In a file of its own: `forget` is another
        program, and would be undone by one that writes the phones"""
        with self.lock:
            used, phones, now, m = library.read(self.used_file, {}), self.all(), time.time(), mark(token)
            # never back to an earlier time
            if now < BUILT or isinstance(used.get(m), (int, float)) and now - used[m] < min(DAY, self.lasts() / 24):
                return False
            try:
                library.write(
                    self.used_file, json.dumps({**{k: t for k, t in used.items() if k in phones}, m: int(now)})
                )
                return True
            except OSError: return False

    def losing(self, days):
        """how many of those that are let in now would need a new code if a phone lasted only so long"""
        now = [time.time() - self.last(m, p) for m, p in self.all().items()]
        return sum(days * DAY <= gone < self.lasts() for gone in now)

    # ---- counting: {address: [when]}, by a clock that nobody sets

    def _remember(self):
        """what was counted before a restart. The box's clock may be wrong until the network is there: then it is as if
        it had just been"""
        said, wall, now = library.read(self.tries_file, {}), time.time(), time.monotonic()
        for name, kept, lasts in (("asked", self.asked, 600), ("wrong", self.wrong, DAY)):
            for who, times in (said[name] if isinstance(said.get(name), dict) else {}).items():
                ages = (
                    [0 if wall < BUILT or t < BUILT else max(0, wall - t) for t in times if isinstance(t, (int, float))]
                    if isinstance(times, list)
                    else []
                )
                if (still := [now - a for a in ages if a < lasts]): kept[who] = still

    def _count(self, kept, who):
        kept.setdefault(who, []).append(time.monotonic()); wall, now = time.time(), time.monotonic()
        try:
            library.write(
                self.tries_file,
                json.dumps(
                    {
                        n: {w: [int(wall - (now - t)) for t in times] for w, times in k.items()}
                        for n, k in (("asked", self.asked), ("wrong", self.wrong))
                    }
                ),
            )
        except OSError: pass                    # it is counted here all the same

    @staticmethod
    def _many(kept, lasts, who=None):
        """how many there were in that time, from one address or from all"""
        now = time.monotonic()
        for w in list(kept):
            kept[w] = [t for t in kept[w] if now - t < lasts]
            if not kept[w]: del kept[w]
        return len(kept.get(who, ())) if who is not None else sum(map(len, kept.values()))

    def worn_out(self, who=""):
        """were there too many wrong codes today? `remote.py code` on the box still gives one"""
        return self._many(self.wrong, DAY, who) >= WRONG or self._many(self.wrong, DAY) >= MOST

    # ---- letting one in

    def codes(self):
        """{address: {code, until, wrong, card}} that can still be typed. "" is the box itself, whose code is for
        everybody: it has {address: tries} instead of wrong"""
        now = time.time()
        return {
            who: c
            for who, c in library.read(self.code_file, {}).items()
            if isinstance(c, dict)
            and {"code", "until"} <= c.keys()
            and isinstance(c["code"], str)
            and isinstance(c["until"], (int, float))
            and 0 < c["until"] - now <= LASTS
            and isinstance(c.get("tries" if who == "" else "wrong"), dict if who == "" else int)
        }

    def _codes(self, codes):
        if codes: library.write(self.code_file, json.dumps(codes))
        else: self.no_code()

    def new_code(self, who):
        """a code for the TV, or None when too many were asked for. It replaces the one that this address had before,
        and no other"""
        with self._turn():
            if (
                self._many(self.asked, 600, who) >= OFTEN
                or self._many(self.asked, 600) >= OFTEN_ALL
                or self.worn_out(who)
            ):
                return None
            self._count(self.asked, who)
            digits = 8 if self._many(self.wrong, DAY) >= LONG else 6
            code = str(secrets.randbelow(10**digits)).zfill(digits)
            codes = {w: c for w, c in self.codes().items() if w != who}
            at = [c.get("card") for c in sorted(codes.values(), key=lambda c: -c["until"])][:CARDS]
            # a free place, else that of the oldest card: it goes, its code stays good
            card = next((n for n in range(CARDS) if n not in at), None); card = at[-1] if card is None else card
            self._codes({**codes, who: {"code": code, "until": time.time() + LASTS, "wrong": 0, "card": card}})
            return code

    def box_code(self):
        """one that is read on the box itself, by who can give commands there: always"""
        with self._turn():
            code = str(secrets.randbelow(10**8)).zfill(8)
            self._codes({**self.codes(), "": {"code": code, "until": time.time() + LASTS, "tries": {}}})
            return code

    def take_back(self, code):
        """nobody saw this one"""
        with self._turn(): self._codes({who: c for who, c in self.codes().items() if c["code"] != code})

    def waits(self, who):
        """is there a code that this address can still type? It ends after its three minutes, and after too many wrong
        ones"""
        return bool({who, ""} & self.codes().keys())

    def let_in(self, code, name, who):
        """a token for the phone that knows the code, else None. What is not six or eight digits is a wrong one, too"""
        with self._turn():
            codes = self.codes()
            said = code if isinstance(code, str) and re.fullmatch("[0-9]{6}|[0-9]{8}", code) else ""
            # others have guessed too often: a new one is needed, and nothing is counted for it
            if self._many(self.wrong, DAY) >= SIX: codes = {w: c for w, c in codes.items() if len(c["code"]) != 6}
            own, ours = codes.get(who) if who and not self.worn_out(who) else None, codes.get("")
            if ours and (ours["tries"].get(who, 0) >= BOX or sum(ours["tries"].values()) >= BOX_ALL): ours = None
            same = lambda c: bool(c and said) and hmac.compare_digest(c["code"].encode(), said.encode())
            if not own and not ours: return None
            hit = "" if same(ours) else who if same(own) else None
            if hit is None:
                if ours: ours["tries"][who] = ours["tries"].get(who, 0) + 1
                if own: self._count(self.wrong, who); own["wrong"] += 1
                try: self._codes({w: c for w, c in codes.items() if w == "" or c["wrong"] < TRIES})
                except OSError: self.no_code()          # a try that cannot be counted is the last one
                return None
            del codes[hit]; self._codes(codes)
            token = secrets.token_urlsafe(32)
            new, phones = mark(token), self.all()
            taken = {p.get("name") for p in phones.values()}
            name = "Phone" if name.lower() == "all" else name
            # two of a kind can be told apart
            called = next(
                n for n in (name if i == 1 else "%s %d" % (name, i) for i in range(1, len(taken) + 3)) if n not in taken
            )
            library.write(
                self.path,
                json.dumps({**phones, new: {"name": called, "since": time.strftime("%Y-%m-%d %H:%M")}}, indent=1),
            )
            self._tell(new, called, phones)
            return token

    def no_code(self):
        try: os.remove(self.code_file)
        except OSError: pass

    # ---- the list, for the phones themselves. id: the beginning of a phone's mark, which is no secret

    def list(self, here=""):
        """those that are let in now, the one that asks first. since and used: seconds since 1970, or None where the
        clock was wrong"""
        out = []
        for m, p in self.all().items():
            used = self.last(m, p)
            if time.time() - used >= self.lasts(): continue
            try: since = time.mktime(time.strptime(p["since"], "%Y-%m-%d %H:%M"))
            except (KeyError, ValueError, OverflowError, TypeError): since = 0
            out.append(
                {
                    "id": m[:16],
                    "name": str(p.get("name", "")),
                    "since": int(since) if since >= BUILT else None,
                    "used": int(used),
                    "here": m[:16] == here,
                }
            )
        return sorted(out, key=lambda p: (not p["here"], -p["used"], p["name"]))

    def _one(self, id_):
        return next((m for m in self.all() if m[:16] == id_), None) if isinstance(id_, str) and len(id_) == 16 else None

    def rename(self, id_, name):
        """False when there is no such phone. ValueError for a name that another one has, and for "all", which means
        something else to `remote.py forget`"""
        with self._turn():
            phones, m = self.all(), self._one(id_)
            if name.lower() in {"all", *(str(p.get("name")).lower() for o, p in phones.items() if o != m)}:
                raise ValueError(name)
            if m: phones[m]["name"] = name; library.write(self.path, json.dumps(phones, indent=1))
            return bool(m)

    def drop(self, id_):
        """this one needs a new code from now on. False when there is no such phone"""
        with self._turn():
            phones, m = self.all(), self._one(id_)
            if m: del phones[m]; library.write(self.path, json.dumps(phones, indent=1))
            return bool(m)

    def _tell(self, new, name, others):
        """each of the others hears once that there is a new one, by the name that it came with"""
        news = library.read(self.news_file, {})
        try:
            library.write(
                self.news_file,
                json.dumps(
                    {
                        m: ([n for n in news.get(m, []) if isinstance(n, dict)] + [{"id": new[:16], "name": name}])[
                            -TOLD:
                        ]
                        for m in others
                    }
                ),
            )
        except OSError: pass

    def news(self, here):
        """[{id, name}] of the phones that this one has not heard of, as far as they are still let in"""
        said = next(
            (new for m, new in library.read(self.news_file, {}).items() if m[:16] == here and isinstance(new, list)), []
        )
        there = {m[:16] for m in self.all()}; return [n for n in said if isinstance(n, dict) and n.get("id") in there]

    def heard(self, here, ids):
        """these have been shown"""
        with self._turn():
            news = library.read(self.news_file, {})
            left = {
                m: [n for n in new if n.get("id") not in ids] if m[:16] == here else new
                for m, new in news.items()
                if isinstance(new, list)
            }
            if left != news: library.write(self.news_file, json.dumps(left))

    def forget(self, which):
        """forget the phone with this token, name or beginning of its mark, or "all". How many were forgotten"""
        with self._turn():
            phones = self.all()
            keep = (
                {}
                if which == "all"
                else {
                    m: p
                    for m, p in phones.items()
                    if not (m == mark(which) or p["name"] == which or len(which) >= 6 and m.startswith(which))
                }
            )
            if len(keep) != len(phones): library.write(self.path, json.dumps(keep, indent=1))
            return len(phones) - len(keep)
