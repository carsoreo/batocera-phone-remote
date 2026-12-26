"""the copying, with a shell of this computer in the place of the box's"""
import os, shutil, subprocess, sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import install

SH = (
    shutil.which("sh")
    if os.name != "nt"
    else next(
        (
            p
            for p in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\sh.exe")
            if os.path.exists(p)
        ),
        None,
    )
)
pytestmark = pytest.mark.skipif(not SH, reason="without a shell")


@pytest.fixture
def box(tmp_path, monkeypatch):
    """the box is a folder; cut: how much of what was sent arrives"""
    there = tmp_path / "box"
    there.mkdir()
    (there / "old.py").write_text("old")
    here = tmp_path / "here"
    here.mkdir()
    cut = [None]
    root = str(there).replace("\\", "/"); root = "/" + root[0].lower() + root[2:] if os.name == "nt" else root
    for name in ("old.py", "b.py", "run"): (here / name).write_bytes(b"#!/bin/sh\r\nnew " + name.encode() * 400)
    files = {
        root + "/" + to: str(here / name) for to, name in (("old.py", "old.py"), ("in/b.py", "b.py"), ("in/run", "run"))
    }
    def ssh(host, script, data=b"", check=True):
        done = subprocess.run([SH, "-c", script], input=data[:cut[0]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if check and done.returncode: sys.exit("The box said: " + done.stdout.decode())
        return done.stdout.decode().strip()
    monkeypatch.setattr(install, "ssh", ssh); monkeypatch.setattr(install, "LIST", root + "/new-files")
    return there, files, cut


def left(there): return sorted(p.relative_to(there).as_posix() for p in there.rglob("*") if p.is_file())


def test_all_of_it(box):
    there, files, _ = box
    install.send("x", files)
    assert left(there) == ["in/b.py", "in/run", "old.py"] and (there / "old.py").read_bytes().startswith(
        b"#!/bin/sh\nnew old.py"
    )
    # Windows' sha256sum writes another sign before the name
    if os.name != "nt": assert install.differences("x", files) == []


@pytest.mark.parametrize("part", [0, 100, 512, 1024, 1536, 4608, 7168, 8000])
def test_a_line_that_breaks(box, part):
    """in the middle of a file, and right between two: tar takes that for the end"""
    there, files, cut = box; cut[0] = part
    with pytest.raises(SystemExit): install.send("x", files)
    assert left(there) == ["old.py"] and (there / "old.py").read_text() == "old"


def test_the_command_stays_short(monkeypatch):
    """from Windows ssh takes about 8000 signs, and cuts the rest off"""
    said = []; monkeypatch.setattr(install, "ssh", lambda host, script, data=b"", check=True: said.append(script) or "")
    many = {**install.PROGRAM, **{"%s/more/%03d.py" % (install.TO, n): __file__ for n in range(300)}}
    install.send("x", many); install.differences("x", many)
    assert max(map(len, said)) < 1500


def test_nothing_of_ours_needs_a_quote():
    for to in {**install.PROGRAM, **install.ENTRY}:
        assert to.startswith("/userdata/system/") and not set(to) & set(" '\"$`\\;&*?\n") and "/state/" not in to, to


def test_all_of_the_program_goes_along():
    names = {to[len(install.TO) + 1 :] for to in install.PROGRAM}
    assert {"remote.py", "home.py", "say.py", "plain.py", "words/en.json", "words/de.json", "page/page.js"} <= names


def test_here_is_this_box(monkeypatch):
    ran = []
    monkeypatch.setattr(
        install.subprocess, "run", lambda what, **more: ran.append(what) or subprocess.CompletedProcess(what, 0, b"")
    )
    install.ssh(None, "true")
    install.ssh("tv", "true")
    assert ran[0] == ["bash", "-c", "true"] and ran[1][0] == "ssh" and ran[1][-2:] == ["tv", "true"]
    monkeypatch.setattr(sys, "argv", ["install.py", "--here"])
    monkeypatch.setattr(install, "BATOCERA", "/no/such/file")
    ran.clear()
    with pytest.raises(SystemExit, match="not a Batocera box"): install.main()
    assert not ran


def test_the_address_of_nobodys_home():
    """what is given away knows no home: not the page, not the app, not the network rules. An address in a test is an
    example"""
    import re

    top = os.path.dirname(os.path.abspath(install.__file__))
    private = re.compile(r"(?<![\d.])(?:192\.168|10\.\d+|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+(?![\d.])")
    for folder, names, files in os.walk(top):
        names[:] = [n for n in names if n not in (".git", ".gradle", "build", "tests", "__pycache__", "state")]
        for name in files:
            if name.endswith((".png", ".ttf", ".jar", ".apk")): continue
            # what a virtual phone calls the computer it runs on
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                found = set(private.findall(f.read())) - {"10.0.2.2"}
            assert not found, (name, found)


def test_the_service_hands_on_every_command(tmp_path):
    """phone_remote <command> on the box: one that it does not know ends without a word"""
    (tmp_path / "python3").write_bytes(b'#!/bin/sh\nshift 2; echo "$@"\n'); os.chmod(tmp_path / "python3", 0o755)
    service = os.path.join(os.path.dirname(os.path.abspath(install.__file__)), "box", "phone_remote")
    here = os.path.dirname(SH) + os.pathsep + os.environ["PATH"]
    for command in ("code", "address", "phones", "forget x", "tv", "forget-tv", "settings", "set name Living room"):
        done = subprocess.run(
            [SH, service.replace("\\", "/"), *command.split()], stdout=subprocess.PIPE,
            env={**os.environ, "PATH": str(tmp_path) + os.pathsep + here},
        )
        assert done.stdout.decode().strip() == command
