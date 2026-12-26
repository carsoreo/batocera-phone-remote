"""The TV: Google's remote service for Android TVs, version 2, which also the Google Home app uses. Two ports with TLS:
6467 to be let in once, with a code that the TV shows, and 6466 for the keys. Every message is a protocol buffer behind
its length; the few fields that are needed are written and read by hand here (names and numbers as in
github.com/tronikos/androidtvremote2)."""
import concurrent.futures
import datetime
import glob
import hashlib
import json
import os
import socket
import ssl
import threading
import time

import home
import library
import settings
from say import Say

KEYS, LET_IN = 6466, 6467
# the TV asks after us every five seconds: a state older than this may not be true any more
FRESH = 7
# a TV that sleeps takes its time: up to ten seconds between two of its questions were measured, and a new line can take as
# long then. A line that was silent for longer than that is gone
GONE = 12
SCAN = 600                      # seconds between two looks around the network for a TV that has moved
LOOK = 60                       # and between two looks for one that can be connected
IDLE = 90                       # seconds without a question from a phone until the line is closed
ASKING = 14                     # seconds for all of the way to the code on the TV: the page waits 20
PING, KEY, IME, POWER, VOLUME, LINK = 1, 2, 4, 32, 64, 512
CODES = {
    "up": 19,
    "down": 20,
    "left": 21,
    "right": 22,
    "ok": 23,
    "back": 4,
    "home": 3,
    "louder": 24,
    "quieter": 25,
    "mute": 164,
    "power": 26,
    "play": 85,
    "menu": 82,
    "delete": 67,
    "enter": 66,
}


# To the box's input. The protocol does not say which inputs there are or which one shows, and there is no way that
# every TV takes: some take the keys for HDMI 1 to 4, others do nothing at them and open the address that Android's own
# TV app has for an input. Each maker has its own addresses; these are the ones that people have found on their TVs.
# Tried for this program: the first one, on a TCL. The person at the TV says which one works, and that one is
# remembered. A row: makers, address, the number of HDMI 1 in it, how far it is to the next
ADDRESS = "content://android.media.tv/passthrough/"
LINKS = (
    (("tcl",), "com.tcl.tvinput%2F.TvPassThroughService%2FHW{hw}", 15, 1),
    (("tcl",), "com.tcl.tvinput%2F.passthrough.TvPassThroughService%2FHW{hw}", 1413744128, 256),
    (("sony",), "com.sony.dtv.tvinput.external%2F.ExternalTvInputService%2FHW{hw}", 2, 1),
    (("philips", "tpv"), "com.mediatek.tvinput%2F.hdmi.HDMIInputService%2FHW{hw}", 5, 1),
    (("philips", "tpv"), "com.mediatek.tis%2F.HdmiInputService%2FHW{hw}", 2, 1),
    (("xiaomi", "mitv"), "com.mediatek.tvinput%2F.hdmi.HDMIInputService%2FHW{hw}", 4, 1),
    (("xiaomi", "mitv"), "com.droidlogic.tvinput%2F.services.Hdmi{n}InputService%2FHW{hw}", 5, 1),
    (("hisense",), "com.hisense.tv.hitvinput%2F.hdmi.HdmiTvInputService%2FHW{hw}", 2, 1),
    (("hisense",), "com.vt.source.external%2F.hdmi.HdmiTvInputService%2FHW{hw}", 2, 1),
)
KEYS_HDMI, INPUTS = 242, (1, 2, 3, 4)           # Android's key for HDMI 1 is 243
# seconds until the TV's home screen is there: a way is tried from there, or nobody could see that it did something
LEAVE = 1.5
SETTLED = 2.5                   # seconds after it came on until it has gone back to what it showed last


class NoTv(Exception):
    """the text is for the phone"""


class Stranger(OSError):
    """something answers there that is not the TV that let us in"""


# ---- protocol buffers

def number(n):
    out = bytearray()
    while n > 127: out.append(n & 127 | 128); n >>= 7
    out.append(n); return bytes(out)


def pack(*fields):
    """(field, value) pairs: a whole number, bytes, a text, or another tuple of pairs"""
    out = b""
    for field, value in fields:
        if isinstance(value, int): out += number(field << 3) + number(int(value)); continue
        data = pack(*value) if isinstance(value, tuple) else value.encode() if isinstance(value, str) else value
        out += number(field << 3 | 2) + number(len(data)) + data
    return out


def take(data, at):
    n = shift = 0
    while True:
        byte = data[at]; at += 1; n |= (byte & 127) << shift; shift += 7
        if byte < 128: return n, at
        if shift > 63: raise ValueError("not a number")


def unpack(data):
    """{field: the last value}, whole numbers and bytes. ValueError when it is nothing of the kind"""
    if not isinstance(data, bytes): raise ValueError("not a message")
    out, at = {}, 0
    try:
        while at < len(data):
            tag, at = take(data, at); kind = tag & 7
            if kind == 0: value, at = take(data, at)
            elif kind == 2:
                size, at = take(data, at); value = data[at:at + size]; at += size
                if len(value) != size: raise ValueError("cut short")
            elif kind in (1, 5): value, at = None, at + (8 if kind == 1 else 4)
            else: raise ValueError("not known")
            out[tag >> 3] = value
    except IndexError: raise ValueError("cut short") from None
    return out


def text(value): return value.decode("utf-8", "replace") if isinstance(value, bytes) else ""
def whole(value): return value if isinstance(value, int) else 0


# ---- the line

class Line:
    """one TLS line to the TV, message by message. only: the print of the one certificate that will do. Who has another
    one does not hear a word: what is typed may be a password"""
    def __init__(self, host, port, pem, timeout=5, only=None):
        # the TV has a certificate of its own making
        rules = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); rules.check_hostname = False; rules.verify_mode = ssl.CERT_NONE
        rules.load_cert_chain(pem)
        raw = socket.create_connection((host, port), timeout)
        try: self.s = rules.wrap_socket(raw, do_handshake_on_connect=False)
        except (OSError, ValueError): raw.close(); raise
        # the limit of the socket is for each piece, not for all of it
        late = threading.Timer(2 * timeout, self._wake); late.daemon = True; late.start()
        try:
            self.s.do_handshake(); self.print = hashlib.sha256(self.s.getpeercert(True) or b"").hexdigest()
            if only and self.print != only: raise Stranger("another certificate")
        except (OSError, ValueError): self.s.close(); raise
        finally: late.cancel()
        self.lock, self.left = threading.Lock(), b""

    def _wake(self):
        try: socket.socket.shutdown(self.s, socket.SHUT_RDWR)
        except OSError: pass

    def send(self, *fields):
        data = pack(*fields)
        with self.lock: self.s.sendall(number(len(data)) + data)

    def hear(self, end=None):
        """the next message; OSError when the line is gone, TimeoutError when nothing came in time. end: when all of it
        has to be there"""
        while True:
            if end is not None:
                if (left := end - time.monotonic()) <= 0: raise TimeoutError("too slow")
                self.s.settimeout(left)
            try: size, at = take(self.left, 0)
            except IndexError: size = None
            if size is not None:
                if size > 1 << 20: raise OSError("too long")
                if len(self.left) >= at + size:
                    said, self.left = self.left[at:at + size], self.left[at + size:]
                    return unpack(said)
            data = self.s.recv(65536)
            if not data: raise ConnectionError("closed")
            self.left += data

    def close(self):
        # closing alone does not wake who listens on it
        for end in (lambda: self.s.shutdown(socket.SHUT_RDWR), self.s.close):
            try: end()
            except OSError: pass


def make_pass(path):
    """our own certificate, with its key: the TV knows us by it"""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name(
        [
            x509.NameAttribute(
                x509.NameOID.COMMON_NAME, settings.name(home.host()).encode()[:64].decode("utf-8", "ignore")
            )
        ]
    )
    start = datetime.datetime(2020, 1, 1)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(start)
        .not_valid_after(datetime.datetime(2049, 1, 1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(key, hashes.SHA256())
    )
    library.write(
        path,
        (
            cert.public_bytes(serialization.Encoding.PEM)
            + key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()
            )
        ).decode(),
    )


def secret(ours, theirs, code):
    """what proves that we saw the code: a hash over both keys and the last four of its six signs; its first byte is the
    first two"""
    from cryptography import x509
    said = hashlib.sha256()
    for cert in (x509.load_pem_x509_certificate(ours), x509.load_der_x509_certificate(theirs)):
        n = cert.public_key().public_numbers()
        for part in (n.n, n.e): said.update(part.to_bytes((part.bit_length() + 7) // 8, "big"))
    said.update(bytes.fromhex(code[2:])); found = said.digest()
    if found[0] != int(code[:2], 16): raise NoTv(Say("tv_wrong"))
    return found


def our_address():
    """the box's address in the home network; nothing is sent"""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s: s.connect(("192.0.2.1", 9)); return s.getsockname()[0]


def look_around(port=KEYS, wait=1.5):
    """the addresses at home where that port is open"""
    try: net = our_address().rsplit(".", 1)[0]
    except OSError: return []
    def there(host):
        try: socket.create_connection((host, port), wait).close(); return host
        except OSError: return None
    with concurrent.futures.ThreadPoolExecutor(128) as pool:
        return [h for h in pool.map(there, ["%s.%d" % (net, n) for n in range(1, 255)]) if h]


def ways(maker, n):
    """how HDMI n may be reached on a TV of that maker, the likeliest first: an address, or the word key"""
    link = lambda row: ADDRESS + row[1].format(n=n, hw=row[2] + row[3] * (n - 1))
    likely = [row for row in LINKS if any(m in maker.lower() for m in row[0])]
    return [link(row) for row in likely] + ["key"] + [link(row) for row in LINKS if row not in likely]


def our_input(screens="/sys/class/drm/card*-*/edid"):
    """The HDMI input that the box's cable is in, or None. A TV tells each cable its own number, for HDMI-CEC: 2.0.0.0
    is HDMI 2. Behind an amplifier it is 2.1.0.0, and the first number is still the one of the TV"""
    found = set()
    for path in glob.glob(screens):
        try:
            with open(path, "rb") as f: data = f.read(4096)
        except OSError: continue
        for block in (data[at:at + 128] for at in range(128, len(data) - 127, 128)):
            at = 4
            while block[0] == 2 and at < min(block[2], 127):
                kind, size = block[at] >> 5, block[at] & 31
                if kind == 3 and size >= 5 and block[at + 1:at + 4] == b"\x03\x0c\x00": found.add(block[at + 4] >> 4)
                at += size + 1
    return found.pop() if len(found) == 1 and found <= set(INPUTS) else None


# ---- the TV

class Tv:
    def __init__(self, folder, find=look_around, ports=(KEYS, LET_IN), plug=our_input):
        self.file = os.path.join(folder, "tv.json")     # where it is, its certificate, and the box's input
        self.pem = os.path.join(folder, "tv.pem")       # our pass for it
        self.find = find
        self.ports = ports
        self.plug = plug
        # lock: for what is in here, never held while the network is asked: the page's every question needs it.
        # turn: for the power key. meeting: for being let in
        self.lock, self.turn, self.meeting = threading.RLock(), threading.Lock(), threading.RLock()
        self.noting = threading.Lock()                  # for the file

        # what the TV said last
        self.on = self.level = None
        self.most = 0
        self.muted = False
        self.app = ""
        self.maker = ""
        self.counters = (0, 0)                          # its numbers for the open app and field, for typing
        self.heard = 0.0                                # when that was

        # the line for the keys
        self.line = None
        self.running = False                            # there is one, or it is being opened
        self.used = 0.0                                 # when a phone asked last
        self.tried = -99.0                              # when it was opened last
        self.failed = 0                                 # how often in a row that did not work
        self.wanted = False                             # somebody pressed something
        self.scanned = -SCAN                            # when the TV was looked for at other addresses
        self.gone = False                               # another TV answers in its place, or may be it

        # one that is not connected yet
        self.near = False                               # there is one at home
        self.looked = -SCAN                             # when it was looked for
        self.missed = 0                                 # how often in a row since the page was opened
        self.asking = None                              # (line, address) while the TV shows a code
        self.shown = []                                 # the addresses that have shown one
        self.trying = None                              # (HDMI number, way) that was tried last for the box's input

    @property
    def host(self): return library.read(self.file, {}).get("host")

    def input(self):
        """(the number of the box's input, the way there). (None, "") as long as nobody has said it, (0, "") when no way
        works. A TV that was connected before version 1.0 stays with what there was: HDMI 1, a TCL's way"""
        said = library.read(self.file, {})
        if "input" not in said: return 1, ways("tcl", 1)[0]
        n, way = said["input"], said.get("way")
        return (n, way) if n in INPUTS and isinstance(way, str) else (0, "") if n == 0 else (None, "")

    def look(self, opened=False):
        """is there a TV at home that could be connected? Looked for beside, while a phone shows the page and none is
        connected: when it is opened, and then less and less often"""
        with self.lock:
            if (
                self.host
                or self.near
                or time.monotonic() - self.looked < (LOOK if opened else min(LOOK << self.missed, SCAN))
            ):
                return
            self.looked = time.monotonic(); self.missed = 1 if opened else min(self.missed + 1, 9)
        def find(): self.near = bool(self.find(self.ports[1]))
        threading.Thread(target=find, daemon=True).start()

    def state(self):
        """for the page, which asks every few seconds: that keeps the line open"""
        if not self.host: return {"paired": False, "near": self.near}
        self.keep()
        # another one answers in its place: the page offers to connect it
        if self.gone: return {"paired": False, "near": True}
        line = self.line is not None and self.on is not None
        return {
            "paired": True,
            "there": line,
            "on": bool(line and self.on),
            "app": self.app if line else "",
            "volume": self.level if line else None,
            "most": self.most,
            "muted": self.muted,
            "input": self.input()[0],
        }

    def power(self, seconds=5):
        """True, False, or None as long as the TV has not said it. For other programs on the box (a screensaver nobody sees):
        looks only where the TV was last, presses nothing and wakes nothing"""
        end = time.monotonic() + seconds
        try:
            while self.host and not self.gone and time.monotonic() < end:
                self.keep()
                if self.line and self.on is not None: return self.on
                time.sleep(0.05)
            return None
        finally: self.close()

    # ---- to be let in

    def ask_in(self):
        """the TV shows a code now"""
        with self.meeting:
            end = time.monotonic() + ASKING; self.forget_question()
            if not os.path.exists(self.pem): make_pass(self.pem)
            hosts = [self.host] if self.host else []; hosts += [h for h in self.find(self.ports[1]) if h not in hosts]
            # with two TVs at home the code may have come on the wrong one: the next one, then
            for host in sorted(hosts, key=self.shown.count):
                # one that only talks is not waited for
                line, till = None, min(end, time.monotonic() + ASKING / 2)
                if time.monotonic() >= end: break
                try:
                    line = Line(host, self.ports[1], self.pem)
                    line.send((1, 2), (2, 200), (10, ((1, "atvremote"), (2, settings.name(home.host())))))
                    while True:
                        said = line.hear(till)
                        if said.get(2) != 200: raise OSError("refused")
                        # a code of six signs, 0 to F, typed here
                        if 11 in said: line.send((1, 2), (2, 200), (20, ((1, ((1, 3), (2, 6))), (3, 1))))
                        elif 20 in said: line.send((1, 2), (2, 200), (30, ((1, ((1, 3), (2, 6))), (2, 1))))
                        elif 31 in said:
                            line.s.settimeout(5)
                            self.asking = (line, host)
                            self.shown.append(host)
                            return
                except (OSError, ValueError):
                    if line: line.close()
            raise NoTv(Say("tv_silent"))

    def let_in(self, code):
        code = "".join(code.split()).upper()
        if len(code) != 6 or any(c not in "0123456789ABCDEF" for c in code): raise NoTv(Say("tv_wrong"))
        with self.meeting:
            if not self.asking: raise NoTv(Say("tv_ask"))
            line, host = self.asking
            with open(self.pem, "rb") as f: ours = f.read()
            # a wrong one is seen here already, and the TV's code stays good
            proof = secret(ours, line.s.getpeercert(True), code)
            try:
                line.send((1, 2), (2, 200), (40, ((1, proof),)))
                if 41 not in line.hear(time.monotonic() + 5): raise OSError("refused")
            except (OSError, ValueError): raise NoTv(Say("tv_refused")) from None
            finally: self.forget_question()
            # the door for the keys has to show the certificate that the code was for
            try: Line(host, self.ports[0], self.pem, 4, line.print).close()
            except Stranger:
                print("the TV's ports %d and %d show two certificates: not connected" % self.ports, flush=True)
                raise NoTv(Say("tv_other")) from None
            except (OSError, ValueError): pass          # not open yet: seen at the first key
            with self.noting:
                # the same TV keeps its input
                before = library.read(self.file, {}); known = before.pop("print", None)
                # the one that has shown the code, and no other: a TV has one certificate for both of its doors
                library.write(
                    self.file,
                    json.dumps(
                        {
                            **(before if host == before.get("host") or known == line.print else {"input": None}),
                            "host": host,
                            "print": line.print,
                        }
                    ),
                )
            self.shown = []
            self.close(); self.tried, self.gone = -99.0, False
        self.keep()

    def forget_question(self):
        if self.asking: self.asking[0].close(); self.asking = None

    def forget(self):
        self.close()
        for path in (self.file, self.pem):
            try: os.remove(path)
            except OSError: pass

    # ---- the line for the keys

    def keep(self):
        """somebody is using it: open the line if there is none. Answers at once; the opening goes on beside"""
        self.used = time.monotonic()
        with self.lock:
            if self.line or self.running or not self.host or time.monotonic() - self.tried < 3: return
            self.running, self.tried = True, time.monotonic()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        line = None
        try:
            ours = library.read(self.file, {}); host, known = ours.get("host"), ours.get("print")
            try: line = Line(host, self.ports[0], self.pem, 4, known)
            except OSError as e:
                self.failed += 1; another = isinstance(e, Stranger)
                if another and self.failed == 1:
                    print("the TV shows another certificate than it did when it was connected", flush=True)
                # looked for only when somebody presses something
                if self.failed < 3 and not another or not self.wanted or time.monotonic() - self.scanned < SCAN: return
                self.scanned = time.monotonic(); others = [h for h in self.find(self.ports[0]) if h != host]
                # it may have a new address by now. Anybody could say so: it has to have the certificate
                for other in others if known else ():
                    try:
                        line = Line(other, self.ports[0], self.pem, 4, known)
                        first = line.hear(time.monotonic() + 4)
                        break
                    except (OSError, ValueError):
                        if line: line.close(); line = None
                if not line: self.gone = another or bool(others and not known); return
                self._save(other, known); self._answer(line, first)
            self.failed, self.wanted, self.heard, self.counters = 0, False, time.monotonic(), (0, 0)
            line.s.settimeout(20)                                           # it asks after us every five seconds
            with self.lock: self.line, self.gone = line, False
            # connected before the code's own certificate was kept: from now on this one and no other
            if not known: said = line.hear(); self._save(host, line.print); self._answer(line, said)
            while time.monotonic() - self.used < IDLE:
                said = line.hear()
                self.heard = time.monotonic()
                self._answer(line, said)
        except (OSError, ValueError): pass
        finally:
            with self.lock:
                if line: line.close()
                if self.line is line: self.line = None
                self.on, self.running = None, False

    def _save(self, host, print_):
        try: self._note(host=host, print=print_)
        except OSError: pass                                                # a full disk: the keys still work

    def _note(self, **more):
        """beside what is known already. The line and a phone may both have something to say"""
        with self.noting: library.write(self.file, json.dumps({**library.read(self.file, {}), **more}))

    def _answer(self, line, said):
        if 1 in said:
            about = unpack(said[1]).get(2)
            about = unpack(about) if isinstance(about, bytes) else {}
            self.maker = "%s %s" % (text(about.get(2)), text(about.get(1)))
            line.send(
                (
                    1,
                    (
                        (1, whole(unpack(said[1]).get(1)) & (PING | KEY | IME | POWER | VOLUME | LINK)),
                        (2, ((3, 1), (4, "1"), (5, "atvremote"), (6, "1.0.0"))),
                    ),
                )
            )
        elif 2 in said: line.send((2, ((1, PING | KEY | IME | POWER | VOLUME | LINK),)))
        elif 8 in said: line.send((9, ((1, whole(unpack(said[8]).get(1))),)))
        elif 40 in said: self.on = bool(unpack(said[40]).get(1))
        elif 50 in said:
            level = unpack(said[50])
            self.level, self.most, self.muted = whole(level.get(7)), whole(level.get(6)), bool(level.get(8))
        elif 20 in said:
            about = unpack(said[20])
            app, field = unpack(about.get(1) or b""), unpack(about.get(2) or b"")
            self.app = text(app.get(12))
            self.counters = (whole(app.get(1)), whole(field.get(1)))
        elif 22 in said and (field := unpack(unpack(said[22]).get(2) or b"")):
            self.counters = (self.counters[0], whole(field.get(1)))

    def close(self):
        with self.lock: line, self.line = self.line, None
        if line: line.close()

    def ready(self, seconds=6):
        """the line, once the TV has said whether it is on"""
        end, self.wanted = time.monotonic() + seconds, True
        while True:
            self.keep(); line = self.line
            if line and self.on is not None: return line
            if time.monotonic() > end: raise NoTv(Say("tv_silent"))
            time.sleep(0.05)

    def _send(self, *fields):
        """only to a TV that is on: some keys wake one that is off, and nobody asked for that here"""
        for last in (False, True):
            line = self.ready()
            # its Wi-Fi may be gone without a word: what is sent then comes late, all of it at once
            if not last and time.monotonic() - self.heard > GONE: self.close(); continue
            if not self.on: raise NoTv(Say("tv_off"))
            try: return line.send(*fields)
            except OSError:
                self.close()
                if last: raise NoTv(Say("tv_silent")) from None

    def press(self, key):
        if key == "power": raise ValueError("switch() does that")
        if key != "input": return self._send((10, ((1, CODES[key]), (2, 3))))
        n, way = self.input()
        if not n: raise NoTv(Say("tv_no_input"))
        self._go(n, way)

    def _go(self, n, way): self._send((10, ((1, KEYS_HDMI + n), (2, 3))) if way == "key" else (90, ((1, way),)))

    # ---- which input is the box's

    def try_input(self, n, which):
        """HDMI n in one of the ways there are. How many there are: the person at the TV says whether it was the right
        one"""
        self.ready(); all_ = ways(self.maker, n)
        if not 0 <= which < len(all_): raise ValueError("no such way")
        self.press("home"); time.sleep(LEAVE); self.trying = n, all_[which]; self._go(*self.trying)
        return len(all_)

    def keep_input(self, works):
        """what was tried last is right; or nothing is, and nobody is asked again"""
        if works and not self.trying: raise NoTv(Say("tv_no_input"))
        n, way = self.trying if works else (0, "")
        self._note(input=n, way=way); self.trying = None

    def type(self, words):
        """into the field that is open on the TV. This TV says which one that is only at the start of a line: so on a
        new one"""
        self.close(); end = time.monotonic() + 6
        # the old one is still on its way out
        while self.running and time.monotonic() < end: time.sleep(0.02)
        self.tried = -99.0; self.ready(); end = time.monotonic() + 1.5
        while not self.counters[1]:
            if time.monotonic() > end: raise NoTv(Say("tv_no_field" if self.on else "tv_off"))
            time.sleep(0.02)
        n = len(words)
        self._send(
            (21, ((1, self.counters[0]), (2, self.counters[1]), (3, ((1, 1), (2, ((1, n), (2, n), (3, words)))))))
        )

    def show_box(self, over=lambda: False):
        """on, and on the box's input. True when it is on in the end"""
        if not self.host: return True
        on, pressed = self._switch(True, over, 25)
        if not on: return False
        if pressed: time.sleep(SETTLED)
        # always: the TV does not say what it shows, and when the box is there already nothing changes
        if not over() and self.input()[0]:
            try: self.press("input")
            except NoTv: pass
        return True

    def switch(self, on, seconds=15): return self._switch(on, lambda: False, seconds)[0]

    def _switch(self, on, over, seconds):
        """(did it come to that, was Power pressed). There is one key for both, so a press too many undoes the first:
        one at a time, on a state that was heard just now, once and never again. After that it only waits for what the
        TV says"""
        pressed = False
        with self.turn:
            end = time.monotonic() + seconds
            while time.monotonic() < end and (pressed or not over()):
                try: line = self.ready(min(2, max(0.1, end - time.monotonic())))
                except NoTv: continue
                # it may have gone to sleep without a word
                if time.monotonic() - self.heard > FRESH: self.close(); time.sleep(0.1); continue
                if self.on == on: return True, pressed
                if not pressed:
                    if over(): break
                    pressed = True
                    try: line.send((10, ((1, CODES["power"]), (2, 3))))
                    # nobody knows whether it arrived: the TV will say
                    except OSError: self.close()
                time.sleep(0.1)
        return False, pressed
