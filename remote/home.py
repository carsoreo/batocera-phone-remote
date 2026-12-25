"""Who this box is at home, and how a phone finds it there. Two ways: Batocera's Avahi says it to everybody who looks
for services (mDNS), and a small question to all of the network gets an answer from here. What is said is no secret: a
number, the box's name and the port. Another name or port: settings.py"""
import ipaddress
import json
import os
import re
import secrets
import socket
import time
from xml.sax.saxutils import escape

import library
import settings

PORT = settings.ALL["port"].default             # 8096. The page may have another one; questions always come to this one
KIND = "_batocera-phone._tcp"
# Batocera builds /etc anew at each start: so the file is written at each start of ours
SERVICES = "/etc/avahi/services"
# a question is longer than its answer: nobody can use us to shout at somebody else
QUESTION, LONG = b"batocera-phone?", 200
OFTEN, EACH = 40, 4                             # answers a second: for everybody together, and for one address


def at_home(address):
    try: a = ipaddress.ip_address(address)
    except ValueError: return False
    a = getattr(a, "ipv4_mapped", None) or a
    return a.is_private or a.is_loopback


def host():
    """the box's name in the network: BATOCERA, unless somebody changed it in the menu"""
    try: return socket.gethostname()
    except OSError: return ""


def our_name(said, own=host):
    """was the box asked for by its address or its own name? A page out there can give a name of its own our address,
    not this one"""
    name = re.sub(r":\d+$", "", (said or "")[:260]).strip("[]").lower()
    return at_home(name) or name in {"localhost", "batocera", "batocera.local"} | {
        n for h in (own().lower(),) if h for n in (h, h + ".local")
    }


class Home:
    def __init__(self, folder):
        file = os.path.join(folder, "box.json")
        said = library.read(file, {})
        known = said.get("id")
        there = isinstance(known, str) and bool(re.fullmatch("[0-9a-f]{16}", known))
        # a phone knows us by it when we have another address one day
        self.id = known if there else secrets.token_hex(8)
        has = lambda n: os.path.exists(os.path.join(folder, n))
        # from before version 1.0: its settings are not in forest.json yet
        old = said.get("moved") is not True and (
            there or has("settings.json") or has("phones.json") and not has("box.json")
        )
        try:
            if old: settings.move(os.path.join(folder, "settings.json"))
            if not there or old: library.write(file, json.dumps({"id": self.id, "moved": True}))
        except OSError as e:
            print("not saved: %s" % e, flush=True)
            if not there:
                try: library.write(file, json.dumps({"id": self.id, "moved": not old}))
                except OSError: pass
        self.port = settings.get("port")

    @property
    def name(self):
        """as it is now: another one counts at once"""
        return settings.name(host())

    def said(self): return {"remote": "batoceraphone", "id": self.id, "name": self.name}

    # ---- for who looks for services

    def announce(self, folder=SERVICES):
        """Avahi sees by itself that a file is new, takes 63 bytes for a name, and finds another one when two boxes have
        the same. It is the box's name in the network: the app shows the one that said() has. Without Avahi there is the
        other way"""
        text = (
            '<?xml version="1.0" standalone="no"?>\n<!DOCTYPE service-group SYSTEM "avahi-service.dtd">\n'
            '<service-group>\n  <name>%s</name>\n  <service>\n    <type>%s</type>\n    <port>%d</port>\n'
            '    <txt-record>id=%s</txt-record>\n  </service>\n</service-group>\n'
            % (
                escape((settings.clean(host()) or "Batocera").encode()[:63].decode("utf-8", "ignore")),
                KIND,
                self.port,
                self.id,
            )
        )
        path = os.path.join(folder, "batocera-phone.service")
        try:
            with open(path, encoding="utf-8") as f:
                if f.read() == text: return
        except (OSError, ValueError): pass
        try:
            with open(path + ".new", "w", encoding="utf-8") as f: f.write(text)
            os.chmod(path + ".new", 0o644); os.replace(path + ".new", path)             # Avahi is not root
        except OSError as e: print("not announced: %s" % e, flush=True)

    # ---- for who asks

    def answer(self, data):
        """to "batocera-phone?", 16 signs that come back, and as much more as it takes to be long enough; None to
        anything else"""
        sign = data[len(QUESTION):len(QUESTION) + 16]
        if not data.startswith(QUESTION) or not LONG <= len(data) <= 600 or not re.fullmatch(b"[0-9a-f]{16}", sign):
            return None
        return json.dumps({"remote": sign.decode(), "id": self.id, "port": self.port}).encode()

    def listen(self, address="0.0.0.0", port=PORT):
        """answers for as long as the program runs"""
        try: door = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); door.bind((address, port))
        except OSError as e: print("nobody can ask for us: %s" % e, flush=True); return
        second, given = 0, {}
        while True:
            try: data, who = door.recvfrom(1024)
            # somebody went away before our answer came: Windows says so here
            except OSError: time.sleep(.1); continue
            if int(time.monotonic()) != second: second, given = int(time.monotonic()), {}
            said = (
                self.answer(data)
                if at_home(who[0]) and given.get(who[0], 0) < EACH and sum(given.values()) < OFTEN
                else None
            )
            if not said: continue
            given[who[0]] = given.get(who[0], 0) + 1
            try: door.sendto(said, who)
            except OSError: pass
