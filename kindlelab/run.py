#!/usr/bin/env python3
import http.server
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import lab

TOOL = os.path.join(REPO, sorted(p for p in os.listdir(REPO) if p.startswith("kindleflasher_v") and p.endswith(".py"))[-1])
CONTROL = 8089
PORT = 5556


def control(kindle, packs):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            code, body = 200, b""
            if url.path == "/kindle/update":
                body = kindle.update().encode()
            elif url.path == "/kindle/toggle":
                body = kindle.toggle().encode()
            elif url.path == "/forums/attachment.php":
                num = urllib.parse.parse_qs(url.query).get("attachmentid", [""])[0]
                body = next((p["archive"] for p in packs.values() if p["url"].endswith("=" + num)), b"")
            code = 200 if body else 404
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", CONTROL), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def serve_tool():
    spec = importlib.util.spec_from_file_location("kindleflasher_lab", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.PACKAGES.clear()
    mod.PACKAGES.update({k: {n: v for n, v in p.items() if n not in ("archive", "data")} for k, p in lab.packages(mod.MR_BASE).items()})
    sys.argv = [TOOL, "--port", str(PORT)]
    sys.exit(mod.main())


def main():
    if os.geteuid() != 0:
        print("run it as root: it makes a network namespace")
        return 2
    base = tempfile.mkdtemp(prefix="kindlelab-")
    shots = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(base, "shots")
    os.makedirs(shots, exist_ok=True)
    mr = "http://127.0.0.1:%d/forums/" % CONTROL
    kindle = lab.Kindle(base)
    srv = control(kindle, lab.packages(mr))
    for version in ("3.4", "3.4.2", "3.4.3"):
        with open(os.path.join(base, "Update_kindle_%s_B008.bin" % version), "wb") as fh:
            fh.write(lab.firmware(version))
    env = dict(os.environ, KINDLEFLASHER_DIR=os.path.join(base, "data"), KINDLEFLASHER_MR_BASE=mr, KINDLEFLASHER_EXTRA_NICS=lab.HOST_IF,
               KINDLEFLASHER_EXTRA_DRIVES="%s|%s" % (kindle.drive, kindle.serial), PYTHONUNBUFFERED="1")
    out_path = os.path.join(base, "tool.out")
    rc = 1
    with open(out_path, "wb") as out:
        tool = subprocess.Popen([sys.executable, os.path.abspath(__file__), "tool"], env=env, stdout=out, stderr=out)
    try:
        code = ""
        for _ in range(60):
            m = re.search(r"Access code: (\S+)", open(out_path).read())
            if m:
                code = m.group(1)
                break
            time.sleep(0.25)
        rc = subprocess.run(["node", os.path.join(HERE, "ui.js"), code, base, shots, "http://127.0.0.1:%d" % CONTROL]).returncode
        left = subprocess.run(["ip", "-br", "addr", "show"], capture_output=True, text=True).stdout
        print("address left on this PC: %s" % ("yes" if "192.168.2.1/" in left else "no"))
    finally:
        tool.terminate()
        tool.wait(20)
        if kindle.net:
            kindle.net_off()
        srv.shutdown()
        if rc:
            print(open(out_path).read()[-3000:])
            print("kept for a look: " + base)
        else:
            shutil.rmtree(base, ignore_errors=True)
    print("LAB PASSED" if rc == 0 else "LAB FAILED")
    return rc


if __name__ == "__main__":
    if sys.argv[1:] == ["tool"]:
        serve_tool()
    sys.exit(main())
