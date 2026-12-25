"""the make-believe box of demo.py starts, and shows what its switches promise"""
import http.client, json, os, socket, subprocess, sys, time

DEMO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo.py")


def test_the_others_hear_of_a_new_phone(tmp_path):
    with socket.create_server(("127.0.0.1", 0)) as s: port = s.getsockname()[1]
    demo = subprocess.Popen([sys.executable, DEMO, str(port), "--phones", "--state", str(tmp_path)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                line = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                line.request("GET", "/api/recent?new=1")
                said = json.loads(line.getresponse().read()); break
            except OSError: time.sleep(.1)
            finally: line.close()
        assert [phone["name"] for phone in said["new"]] == ["Android Chrome"]
    finally: demo.kill(); demo.wait()
