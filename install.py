#!/usr/bin/env python3
"""Puts the phone remote on a Batocera box: from a PC over ssh, or on the box itself.

  python install.py               the program and its service; the phones that were let in stay
  python install.py --kodi-entry  the hidden Kodi entry of the games menu too. It works after the next start of the box
  python install.py --check       is all of it there, the same as here, and running? Changes nothing
  python install.py --remove      takes all of it off again
  --host <name>                   the box for ssh: root@<address>, or a name out of ~/.ssh/config.
                                  Without it: "tv", if that is one there, else root@batocera.local
  --here                          this is the box

Files are written beside the old ones and then swapped, so a broken connection leaves the old version."""
import argparse
import hashlib
import io
import os
import subprocess
import sys
import tarfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SYSTEM = "/userdata/system"
TO = SYSTEM + "/remote"
LIST = SYSTEM + "/phone-remote.new-files"        # what is on its way, for as long as it is
ROM = "/userdata/roms/kodi"                     # the hidden system of the games menu that opens Kodi
SERVICE = SYSTEM + "/services/phone_remote"
MENU = SYSTEM + "/configs/emulationstation"
BATOCERA = "/usr/share/batocera/batocera.version"
PORT = "$(python3 -I %s/remote.py address | sed 's/.*://')" % TO            # 8096, or what the settings say


def program():
    """{place on the box: file here} of all in remote/, without what a run leaves there"""
    top, files = os.path.join(HERE, "remote"), {}
    for folder, names, found in os.walk(top):
        names[:] = [n for n in names if n not in ("__pycache__", "state")]
        for n in found:
            path = os.path.join(folder, n); files[TO + "/" + os.path.relpath(path, top).replace(os.sep, "/")] = path
    return files


PROGRAM = {**program(), SERVICE: os.path.join(HERE, "box", "phone_remote")}
ENTRY = {
    TO + "/kodi-entry.sh": os.path.join(HERE, "box", "kodi-entry", "kodi-entry.sh"),
    MENU + "/es_systems_kodi.cfg": os.path.join(HERE, "box", "kodi-entry", "es_systems_kodi.cfg"),
}

# runs on the box, with "hide" or "show": the system kodi among the menu's hidden ones. The file from before is kept
HIDE = r"""
import os, re, shutil, sys, time
path = "/userdata/system/configs/emulationstation/es_settings.cfg"
want = sys.argv[1] == "hide"
text = open(path, encoding="utf-8").read()
hit = re.search(r'(<string name="HiddenSystems" value=")([^"]*)(")', text)
names = [n for n in hit[2].split(";") if n] if hit else []
if want == ("kodi" in names): sys.exit()
names = names + ["kodi"] if want else [n for n in names if n != "kodi"]
if hit: new = text[:hit.start()] + hit[1] + ";".join(names) + hit[3] + text[hit.end():]
else: new = text.replace("</config>", '\t<string name="HiddenSystems" value="%s" />\n</config>' % ";".join(names))
assert new != text
folder = "/userdata/system/backups/phone-remote"
os.makedirs(folder, mode=0o700, exist_ok=True)
shutil.copy2(path, folder + time.strftime("/es_settings-%Y%m%d-%H%M%S.cfg"))
with open(path + ".new", "w", encoding="utf-8") as f: f.write(new); f.flush(); os.fsync(f.fileno())
os.chmod(path + ".new", os.stat(path).st_mode & 0o777)
os.replace(path + ".new", path)
print("HiddenSystems:", ";".join(names))
"""


def ssh(host, script, data=b"", check=True):
    """a script on the box, and what it says. No host: this is the box"""
    done = subprocess.run(
        ["ssh", "-o", "ConnectTimeout=10", "-q", host, script] if host else ["bash", "-c", script],
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=90,
    )
    if check and done.returncode: sys.exit("The box said: " + done.stdout.decode("utf-8", "replace"))
    return done.stdout.decode("utf-8", "replace").strip()


def usual():
    """the box when nobody says which"""
    quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.DEVNULL}
    try: done = subprocess.run(["ssh", "-G", "tv"], **quiet, timeout=10)
    except (OSError, subprocess.SubprocessError): return "root@batocera.local"
    said = done.stdout.decode("utf-8", "replace").lower().split("\n")
    named = any(line.startswith("hostname ") and line.split()[1:] != ["tv"] for line in said)
    return "tv" if named else "root@batocera.local"


def read(path):
    with open(path, "rb") as f: data = f.read()
    return data if path.endswith((".ttf", ".png")) else data.replace(b"\r\n", b"\n")


def send(host, files):
    """each file beside its place as <name>.remote-new, then all of them moved at once, but only when all of them
    arrived whole: a shell whose line has broken goes on with what it has. With the time of now: Python goes by it to
    see that a compiled copy is old. What they are called comes first and with them, not in the command: from Windows
    that one ends after 8 KB"""
    pack, data = io.BytesIO(), {to: read(path) for to, path in files.items()}
    sums = "".join("%s  %s.remote-new\n" % (hashlib.sha256(d).hexdigest(), to) for to, d in data.items())
    with tarfile.open(fileobj=pack, mode="w") as tar:
        for to, said in {LIST: sums.encode(), **data}.items():
            entry = tarfile.TarInfo(to.lstrip("/") + ("" if to == LIST else ".remote-new"))
            entry.size, entry.mtime = len(said), int(time.time())
            entry.mode = 0o755 if said.startswith(b"#!") else 0o644
            tar.addfile(entry, io.BytesIO(said))
    each = "while read -r sum new; do %s; done < " + LIST
    script = [
        "set -e",
        "rm -f " + LIST,
        "trap '[ ! -e %s ] || %s; rm -f %s' EXIT" % (LIST, each % 'rm -f "$new"', LIST),
        "mkdir -p " + " ".join(sorted({os.path.dirname(to) for to in (LIST, *files)})),
        "tar -C / -xf -",
        "sha256sum -c %s >/dev/null" % LIST,
        "sync",
        each % 'mv "$new" "${new%.remote-new}"',
    ]
    ssh(host, "; ".join(script), pack.getvalue())


def differences(host, files):
    """those that are missing on the box, or not the same there"""
    ask = 'while read -r f; do sha256sum "$f" 2>/dev/null; done'
    said = ssh(host, ask, "".join(f + "\n" for f in files).encode(), check=False)
    there = dict(reversed(line.split(None, 1)) for line in said.splitlines() if line)
    return [f for f, path in files.items() if there.get(f) != hashlib.sha256(read(path)).hexdigest()]


def check(host):
    """says what differs and what runs. 0 when all of it is as it should be"""
    # none of the Kodi entry: it was not asked for
    entry = ssh(host, "ls %s/Kodi.kodi %s 2>/dev/null" % (ROM, " ".join(ENTRY)), check=False)
    bad = differences(host, {**PROGRAM, **(ENTRY if entry else {})})
    for f in bad: print("not the same:", f)
    service = ssh(host, SERVICE + " status", check=False)
    print("service:", service or "missing")
    page = ssh(host, "curl -s -m 5 -o /dev/null -w '%%{http_code}' http://127.0.0.1:%s/" % PORT, check=False)
    print("page:", page)
    kodi = "none"
    if entry:
        hidden = "grep -c 'HiddenSystems.*[;\"]kodi[;\"]' %s/es_settings.cfg; ls %s/Kodi.kodi" % (MENU, ROM)
        said = ssh(host, hidden, check=False).split("\n")
        whole = said[0] == "1" and len(said) == 2 and "No such" not in said[1]
        kodi = "hidden, there" if whole else "not complete"
    print("Kodi entry:", kodi)
    return 1 if bad or service != "on" or page != "200" else 0


def remove(host):
    files = [SERVICE + "*", MENU + "/es_systems_kodi.cfg*", "/var/run/batocera-phone.code"]
    script = [
        "python3 -I %s/remote.py set all default" % TO,
        "batocera-services stop phone_remote",
        "batocera-services disable phone_remote",
        "rm -f %s %s/Kodi.kodi %s/gamelist.xml" % (" ".join(files), ROM, ROM),
        "rmdir %s 2>/dev/null" % ROM,
        "rm -rf " + TO,
        "true",
    ]
    ssh(host, "; ".join(script))
    print(ssh(host, "python3 -I - show", HIDE.encode()))
    print("Removed. The Kodi entry goes with the next start of the box")


def install(host):
    send(host, PROGRAM)
    up = 'echo "The remote is up: $(python3 -I %s/remote.py address)"' % TO
    script = [
        "chmod 700 " + TO,
        "batocera-services stop phone_remote",
        "batocera-services enable phone_remote",
        "sleep 1",
        "batocera-services start phone_remote",
        "for i in $(seq 20)",
        "do sleep .5",
        "curl -s -m 2 http://127.0.0.1:%s/api/box | grep -q batoceraphone && %s && exit 0" % (PORT, up),
        "done",
        "echo 'The remote does not answer. What it said:'",
        "tail -n 5 /var/run/phone_remote.log",
        "exit 1",
    ]
    print(ssh(host, "; ".join(script)))


def kodi_entry(host):
    send(host, ENTRY)
    listed = ROM + "/gamelist.xml"
    script = ["mkdir -p " + ROM, "touch %s/Kodi.kodi" % ROM, "[ -e %s ] || cat > %s" % (listed, listed)]
    ssh(host, "; ".join(script), read(os.path.join(HERE, "box", "kodi-entry", "gamelist.xml")))
    print(ssh(host, "python3 -I - hide", HIDE.encode()) or "Already hidden")
    print("The Kodi entry works after the next start of the box")


def tell_of_kodi(host):
    """when Fen Light is there and the entry is not"""
    said = ssh(
        host,
        "[ ! -d %s/.kodi/addons/plugin.video.fenlight ] || [ -e %s/Kodi.kodi ] || "
        "echo 'For Kodi and movies too: once more with --kodi-entry'" % (SYSTEM, ROM),
    )
    if said: print(said)


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    where = ask.add_mutually_exclusive_group()
    where.add_argument("--host")
    where.add_argument("--here", action="store_true")
    for name in ("--kodi-entry", "--check", "--remove"): ask.add_argument(name, action="store_true")
    said = ask.parse_args()
    host = None if said.here else said.host or usual()
    if said.here and not os.path.exists(BATOCERA):
        sys.exit("This is not a Batocera box. From a PC: install.py --host root@batocera.local")
    if said.check: return check(host)
    if said.remove: remove(host); return 0
    install(host)
    if said.kodi_entry: kodi_entry(host)
    else: tell_of_kodi(host)
    return 0


if __name__ == "__main__": sys.exit(main())
