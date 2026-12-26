"""A TV that is not there: the TV's side of the remote service. With the package androidtvremote2 (pip) every message
goes through its message descriptions, so what we write is checked by somebody else's reading of the protocol"""
import contextlib, hashlib, socket, ssl, threading, time
import tv

try: from androidtvremote2 import polo_pb2 as polo, remotemessage_pb2 as remote_pb
except ImportError: polo = remote_pb = None


class StandIn:
    def __init__(self, folder, on=False, known=(), lazy=0, slow=0):
        self.pem = str(folder / "their.pem"); tv.make_pass(self.pem)
        self.on = on
        self.known = set(known)
        self.got = []
        self.code = None
        self.lines = []
        self.typed = []
        self.lazy = lazy
        self.slow = slow
        self.field = 9
        self.doors = [self._door(self._keys), self._door(self._let_in)]
        self.ports = tuple(d.getsockname()[1] for d in self.doors)

    def _door(self, serve):
        s = socket.create_server(("127.0.0.1", 0))
        def go():
            while True:
                try: c, _ = s.accept()
                except OSError: return
                threading.Thread(target=self._meet, args=(c, serve), daemon=True).start()
        threading.Thread(target=go, daemon=True).start(); return s

    def _meet(self, c, serve):
        rules = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        rules.load_cert_chain(self.pem)
        rules.verify_mode = ssl.CERT_OPTIONAL
        # any certificate will do, as on a TV: which one it was is looked at afterwards
        if getattr(self, "ca", None): rules.load_verify_locations(cadata=self.ca)
        try:
            line = tv.Line.__new__(tv.Line)
            line.s = rules.wrap_socket(c, server_side=True)
            line.lock, line.left = threading.Lock(), b""
            serve(line)
        except (OSError, ValueError): pass

    def trust(self, pem):
        """Python's ssl only hands over a certificate it can verify, so the test says which"""
        with open(pem) as f: self.ca = f.read().split("-----BEGIN RSA")[0]

    def _let_in(self, line):
        say = lambda *f: line.send((1, 2), (2, 200), *f)
        said = line.hear(); assert tv.text(tv.unpack(said[10])[1]) == "atvremote"; say((11, ((1, "TV"),)))
        said = line.hear()
        options = tv.unpack(said[20])
        assert tv.unpack(options[1]) == {1: 3, 2: 6} and options[3] == 1
        say((20, ((1, ((1, 3), (2, 6))),)))
        said = line.hear(); assert tv.unpack(tv.unpack(said[30])[1]) == {1: 3, 2: 6}
        theirs = line.s.getpeercert(True); proof = None
        from cryptography import x509
        h = hashlib.sha256()
        with open(self.pem, "rb") as f: mine = x509.load_pem_x509_certificate(f.read())
        for cert in (x509.load_der_x509_certificate(theirs), mine):
            n = cert.public_key().public_numbers()
            h.update(n.n.to_bytes((n.n.bit_length() + 7) // 8, "big"))
            h.update(n.e.to_bytes(3, "big"))
        h.update(bytes.fromhex("A1B2")); proof = h.digest(); self.code = "%02X" % proof[0] + "A1B2"; say((31, ()))
        said = line.hear(); assert tv.unpack(said[40])[1] == proof; self.known.add(theirs); say((41, ((1, proof),)))

    def _keys(self, line):
        if line.s.getpeercert(True) not in self.known: return line.close()
        self.lines.append(line)
        line.send((1, ((1, 639), (2, ((1, "X100"), (2, "TCL"))))))
        said = line.hear()
        self.features = tv.unpack(said[1])[1]
        line.send((2, ())); assert 2 in line.hear()
        time.sleep(self.lazy)
        line.send((40, ((1, int(self.on)),)))
        line.send((50, ((6, 100), (7, 23), (8, 0))))
        line.send((20, ((1, ((1, 7), (12, "com.google.android.youtube.tv"))), (2, ((1, self.field),)))))
        while True:
            said = line.hear()
            if 10 in said:
                key = tv.unpack(said[10]); assert key[2] == 3; self.got.append(key[1])
                if key[1] == 26:
                    self.on = not self.on
                    now = self.on
                    threading.Timer(self.slow, lambda: line.send((40, ((1, int(now)),)))).start()
            elif 90 in said: self.got.append(tv.text(tv.unpack(said[90])[1]))
            elif 21 in said: self.typed.append(tv.unpack(said[21]))
            elif 9 in said: self.got.append("pong")

    def ping(self): self.lines[-1].send((8, ((1, 5), (2, 1))))
    def hang_up(self):
        with contextlib.suppress(OSError): self.lines[-1].s.shutdown(socket.SHUT_RDWR)          # the other side may have been first
        self.lines[-1].close()
    def close(self): [d.close() for d in self.doors]
