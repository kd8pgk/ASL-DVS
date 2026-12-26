#!/usr/bin/env python3
import glob
import hashlib
import http.client
import http.server
import importlib.util
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = sorted(glob.glob(os.path.join(ROOT, "routerflasher_v*.py")))[-1]
GL_NAME = "openwrt-ar300m16-3.300-0101-1700000000.bin"
OW_NAME = "openwrt-24.10.0-ath79-generic-glinet_gl-ar300m-nor-squashfs-sysupgrade.bin"
NAND_NAME = "openwrt-24.10.0-ath79-generic-glinet_gl-ar300m-nand-squashfs-sysupgrade.bin"
GL_BYTES = b"hsqs" + hashlib.sha256(b"gl").digest() * 70000
OW_BYTES = b"hsqs" + hashlib.sha256(b"ow").digest() * 70000
GL_SHA = hashlib.sha256(GL_BYTES).hexdigest()
OW_SHA = hashlib.sha256(OW_BYTES).hexdigest()
COUNTER = [0]


def load(env):
    os.environ.update(env)
    COUNTER[0] += 1
    spec = importlib.util.spec_from_file_location("routerflasher_under_test_%d" % COUNTER[0], FILE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Vendor:
    def __init__(self, gl_sha=None):
        self.gl_sha = gl_sha or GL_SHA
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, code, body, ctype="text/plain"):
                data = body if isinstance(body, bytes) else body.encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                port = outer.port
                if self.path == "/.versions.json":
                    return self.reply(200, json.dumps({"stable_version": "24.10.0", "versions_list": ["24.10.0", "23.05.5", "24.10.1-rc1"]}))
                if self.path == "/releases/24.10.0/targets/ath79/generic/profiles.json":
                    return self.reply(200, json.dumps({"profiles": {
                        "glinet_gl-ar300m-nor": {"images": [{"name": OW_NAME, "sha256": OW_SHA, "type": "sysupgrade"},
                                                            {"name": "openwrt-24.10.0-factory.bin", "sha256": "0" * 64, "type": "factory"}]},
                        "glinet_gl-ar300m-nand": {"images": [{"name": NAND_NAME, "sha256": "1" * 64, "type": "sysupgrade"}]}}}))
                if self.path == "/router/ar300m16":
                    html = ('<a href="http://127.0.0.1:%d/fw/%s">v3.300</a> sha256: %s <a href="/fw/openwrt-ar300m16-3.300-0101-1700000000.img">img</a>'
                            % (port, GL_NAME, outer.gl_sha))
                    return self.reply(200, html, "text/html")
                if self.path == "/fw/" + GL_NAME:
                    return self.reply(200, GL_BYTES, "application/octet-stream")
                if self.path == "/releases/24.10.0/targets/ath79/generic/" + OW_NAME:
                    return self.reply(200, OW_BYTES, "application/octet-stream")
                self.reply(404, "no")

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def env(self, data_dir):
        base = "http://127.0.0.1:%d" % self.port
        return {"ROUTERFLASHER_DIR": data_dir, "ROUTERFLASHER_OPENWRT_BASE": base,
                "ROUTERFLASHER_GL_PAGES": base + "/router/ar300m16", "ROUTERFLASHER_GL_FILEBASE": base + "/fw/"}

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class FakeRouter:
    def __init__(self, mode="stock", nand=False):
        self.mode = mode
        self.pw = "goodpass"
        self.after_mode = "stock"
        self.upgrade_reply = None
        self.version = "3.300"
        self.reboot_pings = 0
        self.await_recovery = False
        self.recovery_polls = 0
        self.reject_check = False
        self.bad_hash = False
        self.scp_fallback = False
        self.fw = None
        self.mac = "94:83:c4:aa:bb:cc"
        self.meminfo = "MemTotal: 124000 kB\nMemFree:  60000 kB\nMemAvailable:  90000 kB\nCached:  20000 kB\nShmem: 1000 kB\n"
        self.tmp_files = ""
        self.host_addrs = ["192.168.8.2/24"]
        self.mtd = [(0, "u-boot", 0x10000), (1, "u-boot-env", 0x10000), (2, "firmware", 0x20000),
                    (3, "kernel", 0x8000), (4, "rootfs", 0x18000), (5, "art", 0x10000)]
        if nand:
            self.mtd.append((6, "nand-data", 0x1000))
        self.parts = {d: hashlib.sha256(b"part%d" % d).digest() * (s // 32) for d, _n, s in self.mtd}

    def ip(self):
        return {"stock": "192.168.8.1", "openwrt": "192.168.1.1", "uboot": "192.168.1.1"}.get(self.mode, "")

    def tick(self):
        if self.mode == "rebooting":
            self.reboot_pings -= 1
            if self.reboot_pings <= 0:
                self.mode = self.after_mode
        elif self.await_recovery and self.mode in ("stock", "openwrt"):
            self.recovery_polls += 1
            if self.recovery_polls > 2:
                self.mode = "uboot"
                self.await_recovery = False

    def ping(self, ip, count=1, wait=1, nic=None):
        if ip == "192.168.1.1" and self.await_recovery:
            self.tick()
            return self.mode == "uboot"
        if self.mode == "rebooting":
            self.tick()
            return False
        return bool(self.ip()) and ip == self.ip()

    def tcp_open(self, ip, port, timeout=0.8, nic=None):
        if not self.ip() or ip != self.ip():
            return False
        return port == 80 or (port == 22 and self.mode in ("stock", "openwrt"))

    def http_peek(self, ip, port=80, path="/", timeout=3.0, limit=16384, nic=None):
        if not self.ip() or ip != self.ip() or port != 80:
            return None
        bodies = {"stock": "<html><title>GL.iNet Admin Panel</title></html>",
                  "openwrt": "<html><title>LuCI</title>OpenWrt</html>",
                  "uboot": '<html><form method="post" action="/index.html" enctype="multipart/form-data"><input type="file" name="firmware"><input type="submit"></form></html>'}
        return {"status": 200, "location": "", "server": "", "body": bodies[self.mode]}

    def mtd_text(self):
        return "dev:    size   erasesize  name\n" + "".join('mtd%d: %08x 00010000 "%s"\n' % (d, s, n) for d, n, s in self.mtd)

    def ssh_run(self, host, password, command, timeout=30):
        if self.mode not in ("stock", "openwrt") or host != self.ip():
            return 255, "ssh: connect to host %s port 22: Connection refused" % host
        if password != self.pw:
            return 255, "root@%s: Permission denied (publickey,password)." % host
        if command == "echo rf-ok":
            return 0, "rf-ok\n"
        if command.startswith("cat /tmp/sysinfo/model"):
            return 0, "GL.iNet GL-AR300M16\nar300m16\n---\n" + self.mtd_text()
        if command == "cat /proc/mtd":
            return 0, self.mtd_text()
        m = re.match(r"sha256sum /dev/mtd(\d+)$", command)
        if m:
            digest = hashlib.sha256(self.parts[int(m.group(1))]).hexdigest()
            return 0, "%s  /dev/mtd%s\n" % ("f" * 64 if self.bad_hash else digest, m.group(1))
        if command.startswith("sysupgrade -b"):
            return 0, ""
        if command.startswith("if [ -f /tmp/fw.bin ]"):
            old = "removed-old\n" if self.fw is not None else ""
            self.fw = None
            return 0, old + self.meminfo + "---\n" + self.tmp_files
        if command == "sha256sum /tmp/fw.bin":
            return 0, "%s  /tmp/fw.bin\n" % hashlib.sha256(self.fw or b"").hexdigest()
        if command.startswith("sysupgrade -T"):
            return 0, "rc=%d\n" % (1 if self.reject_check else 0)
        if command.startswith("sysupgrade -n -v"):
            self.mode = "rebooting"
            self.reboot_pings = 4
            if self.upgrade_reply:
                return self.upgrade_reply
            return 0, "Commencing upgrade. Closing all shell sessions.\n"
        if command.startswith("cat /etc/openwrt_release"):
            return 0, "DISTRIB_RELEASE='%s'\nphy0\n" % self.version
        return 127, "unknown command: " + command

    def ssh_to_file(self, host, password, command, path, timeout=180):
        rc, out = self.ssh_run(host, password, "echo rf-ok")
        if rc != 0:
            return rc, out
        m = re.match(r"cat /dev/mtd(\d+)$", command)
        with open(path, "wb") as fh:
            if m:
                fh.write(self.parts[int(m.group(1))])
            elif command == "cat /tmp/rf-config.tar.gz":
                fh.write(b"config-bytes")
        return 0, ""

    def push_file(self, host, password, local, remote, timeout=240):
        rc, out = self.ssh_run(host, password, "echo rf-ok")
        if rc != 0:
            return False, "", [out]
        with open(local, "rb") as fh:
            self.fw = fh.read()
        if self.scp_fallback:
            return True, "scp", ["scp -O: unknown option"]
        return True, "scp -O", []

    def run(self, real):
        def fake(argv, timeout=20, env=None, inp=None):
            if argv and argv[0] == "ip" and argv[1:3] == ["addr", "add"]:
                self.host_addrs.append(argv[3])
                return 0, ""
            if argv and argv[0] == "ip" and argv[1:3] == ["addr", "del"]:
                if argv[3] in self.host_addrs:
                    self.host_addrs.remove(argv[3])
                return 0, ""
            return real(argv, timeout, env, inp)
        return fake

    def conn_factory(self, real):
        router = self

        class Conn:
            def __init__(self, host, port=80, timeout=None):
                self.host = host
                self.parts = []
                self.headers = {}

            def putrequest(self, method, path):
                self.path = path

            def putheader(self, k, v):
                self.headers[k] = v

            def endheaders(self):
                pass

            def send(self, data):
                self.parts.append(data)

            def getresponse(self):
                body = b"".join(self.parts)
                m = re.search(rb'filename="[^"]*"\r\nContent-Type: [^\r]*\r\n\r\n', body)
                start = m.end()
                end = body.rindex(b"\r\n--")
                router.fw = body[start:end]
                router.mode = "rebooting"
                router.reboot_pings = 4
                return types.SimpleNamespace(status=200, read=lambda n=0: b"Upload complete, flashing", )

            def close(self):
                pass

        def make(host, port=80, timeout=None):
            if host == "127.0.0.1":
                return real(host, port, timeout=timeout)
            return Conn(host, port, timeout)
        return make


class Api:
    def __init__(self, port):
        self.port = port
        self.cookie = ""

    def call(self, method, path, body=None, headers=None, xhr=True):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = dict(headers or {})
        if self.cookie:
            h["Cookie"] = self.cookie
        if method == "POST" and xhr:
            h["X-Requested-With"] = "XMLHttpRequest"
            h["Content-Type"] = "application/json"
        data = json.dumps(body if body is not None else {}) if method == "POST" else None
        conn.request(method, path, body=data, headers=h)
        resp = conn.getresponse()
        raw = resp.read()
        sc = resp.getheader("Set-Cookie")
        if sc and sc.startswith("routerflasher_session=") and "Max-Age=0" not in sc:
            self.cookie = sc.split(";")[0]
        conn.close()
        try:
            return resp.status, json.loads(raw)
        except ValueError:
            return resp.status, raw


class Rig:
    def __init__(self, router, gl_sha=None):
        self.tmp = tempfile.mkdtemp(prefix="rf-test-")
        self.vendor = Vendor(gl_sha)
        self.router = router
        data = os.path.join(self.tmp, "data")
        self.mod = load(self.vendor.env(data))
        m = self.mod
        m.verify_root_password = lambda pw: pw == "rootpw"
        m.auth_stamp = lambda: "stamp"
        m.have = lambda cmd: True
        m.os = types.SimpleNamespace(**{k: getattr(os, k) for k in dir(os) if not k.startswith("__")})
        m.os.geteuid = lambda: 0
        m.ping = router.ping
        m.tcp_open = router.tcp_open
        m.http_peek = router.http_peek
        m.ssh_run = router.ssh_run
        m.ssh_to_file = router.ssh_to_file
        m.push_file = router.push_file
        real_run = m.run
        m.run = router.run(real_run)
        m.HTTP_CONNECT = router.conn_factory(http.client.HTTPConnection)
        m.nic_list = lambda: [
            {"name": "eth9", "wireless": False, "carrier": True, "state": "UP", "mac": "aa:aa:aa:aa:aa:09", "addrs": list(router.host_addrs), "default_route": False},
            {"name": "eth8", "wireless": False, "carrier": True, "state": "UP", "mac": "aa:aa:aa:aa:aa:08", "addrs": list(router.host_addrs), "default_route": False},
            {"name": "wlan0", "wireless": True, "carrier": True, "state": "UP", "mac": "aa:aa:aa:aa:aa:10", "addrs": ["10.0.0.5/24"], "default_route": True}]
        m.nic_gateways = lambda nic: []
        m.neigh_mac = lambda ip, nic="": router.mac if router.ip() and ip == router.ip() else ""
        m.renew_dhcp = lambda nic: "fake dhcp"
        m.WAIT_DOWN_SEC = 5
        m.WAIT_UP_SEC = 20
        m.RECOVERY_SEC = 20
        m.POLL_SEC = 0
        m.time = types.SimpleNamespace(sleep=lambda s: time.sleep(0.002), time=time.time, strftime=time.strftime)
        m.state_reset()
        self.srv = m.Server(("127.0.0.1", 0), m.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.api = Api(self.srv.server_address[1])

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.vendor.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def login(self):
        st, body = self.api.call("POST", "/api/login", {"password": "rootpw"})
        assert st == 200, (st, body)

    def wait_job(self, limit=60):
        end = time.time() + limit
        while time.time() < end:
            st, job = self.api.call("GET", "/api/job")
            if job["state"] != "running":
                return job
            time.sleep(0.05)
        raise AssertionError("job did not finish")

    def step(self, sid, **extra):
        body = {"step": sid}
        body.update(extra)
        st, resp = self.api.call("POST", "/api/step/run", body)
        if st != 200:
            return {"state": "refused", "message": resp.get("message", ""), "tests": []}
        self.wait_job()
        return self.api.call("GET", "/api/state")[1]["steps"][sid]

    def state(self):
        return self.api.call("GET", "/api/state")[1]

    def download(self, source):
        st, look = self.api.call("POST", "/api/firmware/lookup")
        item = next(i for i in look["items"] if i["source"] == source and i["name"] in (GL_NAME, OW_NAME))
        st, resp = self.api.call("POST", "/api/firmware/download", {"id": item["id"]})
        job = self.wait_job()
        return item, job

    def names(self, step):
        return {t["name"]: t["level"] for t in step["tests"]}


def failed(step):
    return [t["name"] for t in step["tests"] if t["level"] == "fail"]


class FlowA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rig = Rig(FakeRouter("stock"))
        cls.rig.login()

    @classmethod
    def tearDownClass(cls):
        cls.rig.stop()

    def test_full_method_a(self):
        r = self.rig
        s = r.step("preflight")
        self.assertEqual(s["state"], "pass", failed(s))
        st, _ = r.api.call("POST", "/api/settings", {"nic": "eth9", "password": "goodpass", "label_ok": True})
        self.assertEqual(st, 200)
        s = r.step("locate")
        self.assertEqual(s["state"], "pass", failed(s))
        state = r.state()
        self.assertEqual(state["settings"]["router_ip"], "192.168.8.1")
        self.assertEqual(state["settings"]["method"], "A")
        self.assertEqual(state["locate"]["state"], "stock_gl")
        item, job = r.download("GL.iNet")
        self.assertEqual(job["state"], "done", job["tests"])
        self.assertTrue(item["verified"])
        st, lib = r.api.call("GET", "/api/firmware/library")
        self.assertEqual([f["name"] for f in lib["files"]], [GL_NAME])
        self.assertTrue(lib["files"][0]["verified"])
        s = r.step("firmware")
        self.assertEqual(s["state"], "fail")
        st, _ = r.api.call("POST", "/api/settings", {"fw": GL_NAME})
        s = r.step("firmware")
        self.assertEqual(s["state"], "pass", failed(s))
        s = r.step("flash", confirm="FLASH")
        self.assertEqual(s["state"], "refused")
        self.assertIn("finish", s["message"])
        s = r.step("network")
        self.assertEqual(s["state"], "pass", failed(s))
        s = r.step("backup")
        self.assertEqual(s["state"], "pass", failed(s))
        folder = r.api.call("GET", "/api/state")[1]["backup"]["folder"]
        with open(os.path.join(folder, "manifest.json")) as fh:
            manifest = json.load(fh)
        self.assertEqual(sorted(v["partition"] for v in manifest["files"].values()), ["art", "config", "firmware", "u-boot", "u-boot-env"])
        s = r.step("stage")
        self.assertEqual(s["state"], "pass", failed(s))
        self.assertEqual(r.router.fw, GL_BYTES)
        s = r.step("flash")
        self.assertEqual(s["state"], "refused")
        self.assertIn("FLASH", s["message"])
        s = r.step("flash", confirm="FLASH")
        self.assertEqual(s["state"], "pass", failed(s))
        s = r.step("wait")
        self.assertEqual(s["state"], "pass", failed(s))
        s = r.step("verify")
        self.assertEqual(s["state"], "pass", failed(s))
        self.assertEqual(r.names(s)["MAC address is unchanged"], "pass")
        self.assertEqual(r.names(s)["Firmware version matches"], "pass")
        s = r.step("restore")
        self.assertEqual(s["state"], "pass", failed(s))
        s = r.step("report")
        self.assertEqual(s["state"], "pass", failed(s))
        st, text = r.api.call("GET", "/api/report")
        self.assertEqual(st, 200)
        self.assertIn(b"RouterFlasher", text)
        self.assertNotIn(b"goodpass", text)
        s = r.step("locate")
        self.assertEqual(s["state"], "refused")
        self.assertIn("already flashed", s["message"])


class LowRam(unittest.TestCase):
    def test_short_of_ram_stops_before_copying_and_names_big_files(self):
        router = FakeRouter("stock")
        r = Rig(router)
        try:
            r.login()
            r.step("preflight")
            r.api.call("POST", "/api/settings", {"nic": "eth9", "password": "goodpass", "label_ok": True})
            r.step("locate")
            r.download("GL.iNet")
            r.api.call("POST", "/api/settings", {"fw": GL_NAME})
            r.step("firmware")
            r.step("network")
            r.step("backup")
            router.fw = b"left from an earlier try"
            router.meminfo = "MemTotal: 124000 kB\nMemFree: 3000 kB\nMemAvailable: 6000 kB\nCached: 30000 kB\n"
            router.tmp_files = "-rw-r--r--    1 root     root      15466496 Dec 12 10:01 /tmp/firmware.img\n"
            s = r.step("stage")
            t = {x["name"]: x for x in s["tests"]}
            row = t["Router has room in RAM for the image"]
            self.assertEqual(row["level"], "fail")
            self.assertIn("/tmp/firmware.img (14 MB)", row["detail"])
            self.assertIn("old copy from an earlier try was removed", row["detail"])
            self.assertIn("Method B", row["detail"])
            self.assertNotIn("Image copied to /tmp/fw.bin", t, "nothing is copied when it cannot fit")
            self.assertIsNone(router.fw)
            router.meminfo = "MemTotal: 124000 kB\nMemAvailable: 90000 kB\n"
            router.tmp_files = ""
            s = r.step("stage")
            self.assertEqual(s["state"], "pass", failed(s))
        finally:
            r.stop()


class FlowB(unittest.TestCase):
    def test_full_method_b_and_network_is_put_back(self):
        router = FakeRouter("stock")
        r = Rig(router)
        try:
            r.login()
            before = list(router.host_addrs)
            self.assertEqual(r.step("preflight")["state"], "pass")
            r.api.call("POST", "/api/settings", {"nic": "eth9", "password": "goodpass", "label_ok": True, "unverified_ok": True})
            self.assertEqual(r.step("locate")["state"], "pass")
            item, job = r.download("OpenWrt")
            self.assertEqual(job["state"], "done", job["tests"])
            router.after_mode = "openwrt"
            r.api.call("POST", "/api/settings", {"fw": OW_NAME, "method": "B"})
            s = r.step("firmware")
            self.assertEqual(s["state"], "pass", failed(s))
            s = r.step("network")
            self.assertEqual(s["state"], "pass", failed(s))
            self.assertIn("192.168.1.2/24", router.host_addrs)
            self.assertEqual(r.state()["steps"]["backup"]["state"], "todo")
            order = {o["id"]: o for o in r.state()["order"]}
            self.assertFalse(order["backup"]["applies"])
            router.await_recovery = True
            s = r.step("stage")
            self.assertEqual(s["state"], "pass", failed(s))
            s = r.step("flash", confirm="FLASH")
            self.assertEqual(s["state"], "pass", failed(s))
            self.assertEqual(router.fw, OW_BYTES)
            router.host_addrs.remove("192.168.1.2/24")
            s = r.step("wait")
            self.assertEqual(s["state"], "pass", failed(s))
            self.assertEqual(r.state()["wait"]["state"], "openwrt")
            self.assertIn("192.168.1.2/24", router.host_addrs)
            s = r.step("verify")
            self.assertEqual(s["state"], "pass", failed(s))
            s = r.step("restore")
            self.assertEqual(s["state"], "pass", failed(s))
            self.assertEqual(router.host_addrs, before)
            self.assertEqual(r.state()["net"], {})
        finally:
            r.stop()

    def method_b_ready(self, router):
        r = Rig(router)
        r.login()
        r.step("preflight")
        r.api.call("POST", "/api/settings", {"nic": "eth9", "password": "goodpass", "label_ok": True, "unverified_ok": True})
        r.step("locate")
        r.download("OpenWrt")
        r.api.call("POST", "/api/settings", {"fw": OW_NAME, "method": "B"})
        r.step("firmware")
        s = r.step("network")
        self.assertEqual(s["state"], "pass", failed(s))
        return r

    def test_router_stuck_in_recovery_mode_is_named_and_flash_can_run_again(self):
        router = FakeRouter("stock")
        r = self.method_b_ready(router)
        try:
            router.await_recovery = True
            self.assertEqual(r.step("stage")["state"], "pass")
            router.after_mode = "uboot"
            self.assertEqual(r.step("flash", confirm="FLASH")["state"], "pass")
            r.mod.WAIT_UBOOT_SEC = 0
            s = r.step("wait")
            self.assertEqual(s["state"], "fail")
            self.assertIn("came back in recovery mode", " ".join(t["detail"] for t in s["tests"]))
            text = "\n".join(r.api.call("GET", "/api/log")[1]["lines"])
            self.assertIn("answers as U-Boot recovery page", text)
            router.after_mode = "openwrt"
            self.assertEqual(r.step("flash", confirm="FLASH")["state"], "pass")
            s = r.step("wait")
            self.assertEqual(s["state"], "pass", failed(s))
            self.assertEqual(r.state()["wait"]["state"], "openwrt")
        finally:
            r.stop()

    def test_address_removed_while_waiting_is_put_back(self):
        router = FakeRouter("stock")
        r = self.method_b_ready(router)
        try:
            self.assertIn("192.168.1.2/24", router.host_addrs)
            router.host_addrs.remove("192.168.1.2/24")
            router.await_recovery = True
            s = r.step("stage")
            self.assertEqual(s["state"], "pass", failed(s))
            self.assertIn("192.168.1.2/24", router.host_addrs)
            st, log = r.api.call("GET", "/api/log")
            text = "\n".join(log["lines"])
            self.assertIn("is no longer on eth9", text)
            self.assertIn("=== start step stage", text)
            self.assertNotIn("goodpass", text, "the router password is never logged")
            st, more = r.api.call("GET", "/api/log?since=%d" % log["seq"])
            self.assertEqual(more["lines"], [])
        finally:
            r.stop()

    def test_recovery_wait_that_fails_says_what_it_saw(self):
        router = FakeRouter("stock")
        r = self.method_b_ready(router)
        try:
            router.mode = "openwrt"
            s = r.step("stage")
            self.assertEqual(s["state"], "fail")
            names = r.names(s)
            self.assertEqual(names["Recovery page answers at 192.168.1.1"], "fail")
            self.assertEqual(names["The router started normally instead"], "fail")
            self.assertEqual(names["Link on eth9 went down while the power was out"], "warn")
        finally:
            r.stop()

    def test_recovery_page_found_first_suggests_b(self):
        r = Rig(FakeRouter("uboot"))
        try:
            r.login()
            r.api.call("POST", "/api/settings", {"nic": "eth9", "label_ok": True})
            self.assertEqual(r.step("preflight")["state"], "pass")
            s = r.step("locate")
            self.assertEqual(s["state"], "pass", failed(s))
            state = r.state()
            self.assertEqual(state["locate"]["state"], "uboot")
            self.assertEqual(state["settings"]["method"], "B")
        finally:
            r.stop()

    def test_network_refuses_the_internet_port_and_a_clash(self):
        router = FakeRouter("uboot")
        r = Rig(router)
        try:
            r.login()
            self.assertEqual(r.step("preflight")["state"], "pass")
            r.api.call("POST", "/api/settings", {"nic": "eth9", "label_ok": True})
            self.assertEqual(r.step("locate")["state"], "pass")
            item, job = r.download("GL.iNet")
            r.api.call("POST", "/api/settings", {"fw": GL_NAME, "unverified_ok": True})
            self.assertEqual(r.step("firmware")["state"], "pass")
            router.host_addrs.append("192.168.1.77/24")
            s = r.step("network")
            self.assertEqual(s["state"], "pass", failed(s))
            clash = [t for t in s["tests"] if t["name"] == "No other address in 192.168.1.0/24 on this port"]
            self.assertEqual(clash[0]["level"], "warn")
            r.api.call("POST", "/api/net/restore", {})
            r.api.call("POST", "/api/settings", {"nic": "eth8"})
            s = r.step("network")
            self.assertEqual(s["state"], "fail")
            self.assertIn("No other address in 192.168.1.0/24 on this port", failed(s))
            self.assertNotIn("192.168.1.2/24", router.host_addrs)
            router.host_addrs.remove("192.168.1.77/24")
            r.api.call("POST", "/api/settings", {"nic": "wlan0"})
            s = r.step("network")
            self.assertEqual(s["state"], "fail")
            self.assertIn("Not your internet connection", failed(s))
        finally:
            r.stop()


class Refusals(unittest.TestCase):
    def test_nand_variant_is_refused(self):
        r = Rig(FakeRouter("stock", nand=True))
        try:
            r.login()
            r.api.call("POST", "/api/settings", {"nic": "eth9", "password": "goodpass", "label_ok": True})
            self.assertEqual(r.step("preflight")["state"], "pass")
            s = r.step("locate")
            self.assertEqual(s["state"], "fail")
            self.assertIn("Flash is NOR only (no NAND)", failed(s))
            self.assertIn("Model is confirmed as GL.iNet GL-AR300M16", failed(s))
        finally:
            r.stop()

    def test_model_needs_ssh_or_the_label(self):
        r = Rig(FakeRouter("stock"))
        try:
            r.login()
            r.api.call("POST", "/api/settings", {"nic": "eth9", "password": "wrong"})
            self.assertEqual(r.step("preflight")["state"], "pass")
            s = r.step("locate")
            self.assertEqual(s["state"], "fail")
            self.assertIn("Model is confirmed as GL.iNet GL-AR300M16", failed(s))
            self.assertIn("refused the password", " ".join(t["detail"] for t in s["tests"]))
            r.api.call("POST", "/api/settings", {"label_ok": True})
            self.assertEqual(r.step("locate")["state"], "pass")
        finally:
            r.stop()

    def test_router_found_among_neighbours(self):
        router = FakeRouter("stock")
        router.ip = lambda: "192.168.50.1" if router.mode == "stock" else ""
        router.host_addrs = ["192.168.50.20/24"]
        r = Rig(router)
        try:
            r.mod.nic_neighbours = lambda n: [{"ip": "192.168.50.20", "mac": "aa:aa:aa:aa:aa:09", "state": "REACHABLE"},
                                              {"ip": "192.168.50.7", "mac": "11:22:33:44:55:66", "state": "STALE"},
                                              {"ip": "192.168.50.1", "mac": router.mac, "state": "REACHABLE"}]
            r.login()
            r.api.call("POST", "/api/settings", {"nic": "eth9"})
            self.assertEqual(r.step("preflight")["state"], "pass")
            s = r.step("locate")
            names = r.names(s)
            self.assertEqual(names["Other devices seen on eth9"], "pass")
            self.assertEqual(names["Something answers"], "pass")
            self.assertNotIn("The port asks the router for an address", names)
            self.assertEqual(r.state()["settings"]["router_ip"], "192.168.50.1")
            self.assertEqual(r.state()["locate"]["state"], "stock_gl")
        finally:
            r.stop()

    def test_nothing_answers_lists_neighbours_and_the_address_manager(self):
        router = FakeRouter("off")
        router.host_addrs = []
        r = Rig(router)
        try:
            r.mod.nic_neighbours = lambda n: [{"ip": "192.168.50.7", "mac": "11:22:33:44:55:66", "state": "STALE"}]
            r.mod.nm_port_state = lambda n: (None, "NetworkManager ignores eth9 (unmanaged)")
            r.login()
            r.api.call("POST", "/api/settings", {"nic": "eth9"})
            r.step("preflight")
            s = r.step("locate")
            t = {x["name"]: x for x in s["tests"]}
            self.assertIn("192.168.50.7 (11:22:33:44:55:66)", t["Other devices seen on eth9"]["detail"])
            self.assertEqual(t["Other devices seen on eth9"]["level"], "warn")
            self.assertIn("unmanaged", t["The port asks the router for an address"]["detail"])
            self.assertEqual(t["Something answers"]["level"], "fail")
        finally:
            r.stop()

    def test_nothing_answers(self):
        r = Rig(FakeRouter("off"))
        try:
            r.login()
            r.api.call("POST", "/api/settings", {"nic": "eth9"})
            self.assertEqual(r.step("preflight")["state"], "pass")
            s = r.step("locate")
            self.assertEqual(s["state"], "fail")
            self.assertIn("Something answers", failed(s))
            self.assertEqual(r.state()["locate"]["state"], "silent")
            st, where = r.api.call("POST", "/api/whereami", {"nic": "eth9"})
            self.assertEqual(st, 200)
            self.assertIsNone(where["found"])
        finally:
            r.stop()

    def test_hash_mismatch_is_refused_and_nothing_is_kept(self):
        r = Rig(FakeRouter("stock"), gl_sha="a" * 64)
        try:
            r.login()
            item, job = r.download("GL.iNet")
            self.assertEqual(job["state"], "failed")
            self.assertIn("SHA-256 matches the vendor's value", failed({"tests": job["tests"]}))
            self.assertEqual(r.api.call("GET", "/api/firmware/library")[1]["files"], [])
            left = [n for n in os.listdir(r.mod.LIB_DIR) if n.startswith(".dl-")]
            self.assertEqual(left, [])
        finally:
            r.stop()

    def test_lookup_ignores_nand_and_factory_and_keeps_the_pinned_build(self):
        r = Rig(FakeRouter("stock"))
        try:
            r.login()
            self.assertEqual(r.api.call("GET", "/api/firmware/lookup")[1]["items"], [])
            st, look = r.api.call("POST", "/api/firmware/lookup")
            names = {i["name"] for i in look["items"]}
            self.assertIn(OW_NAME, names)
            self.assertIn(GL_NAME, names)
            self.assertIn("openwrt-ar300m16-3.216-0321-1679391734.bin", names)
            self.assertFalse([n for n in names if "nand" in n or "factory" in n or n.endswith(".img")])
            pinned = next(i for i in look["items"] if i["version"] == "3.216")
            self.assertFalse(pinned["verified"])
            self.assertEqual(look["errors"], {})
        finally:
            r.stop()

    def test_wrong_files_are_refused(self):
        r = Rig(FakeRouter("stock"))
        try:
            r.login()
            r.api.call("POST", "/api/settings", {"nic": "eth9", "label_ok": True})
            self.assertEqual(r.step("preflight")["state"], "pass")
            self.assertEqual(r.step("locate")["state"], "pass")
            d = os.path.join(r.tmp, "in")
            os.makedirs(d)
            cases = {
                "openwrt-ar300m16-1.0.img": b"hsqs" + b"x" * (3 << 20),
                "openwrt-ar300m16-1.0.bin": b"<html>error</html>" + b"x" * (3 << 20),
                "openwrt-ar300m16-2.0.bin": b"hsqs" + b"x" * 1000,
                "something-else.bin": b"hsqs" + b"x" * (3 << 20),
                "openwrt-ar300m-nand-3.0.bin": b"hsqs" + b"x" * (3 << 20),
            }
            for name, data in cases.items():
                p = os.path.join(d, name)
                with open(p, "wb") as fh:
                    fh.write(data)
                st, _ = r.api.call("POST", "/api/firmware/import", {"path": p})
                self.assertEqual(st, 200)
                job = r.wait_job()
                self.assertEqual(job["state"], "failed", name)
            self.assertEqual(r.api.call("GET", "/api/firmware/library")[1]["files"], [])
            good = os.path.join(d, GL_NAME)
            with open(good, "wb") as fh:
                fh.write(GL_BYTES)
            r.api.call("POST", "/api/firmware/import", {"path": good})
            self.assertEqual(r.wait_job()["state"], "done")
            files = r.api.call("GET", "/api/firmware/library")[1]["files"]
            self.assertFalse(files[0]["verified"])
            r.api.call("POST", "/api/settings", {"fw": GL_NAME})
            s = r.step("firmware")
            self.assertEqual(s["state"], "fail")
            self.assertIn("Hash matches the vendor's value", failed(s))
            st, _ = r.api.call("POST", "/api/settings", {"unverified_ok": True})
            s = r.step("firmware")
            self.assertEqual(s["state"], "pass", failed(s))
        finally:
            r.stop()

    def test_host_not_allowed_for_downloads(self):
        r = Rig(FakeRouter("stock"))
        try:
            m = r.mod
            self.assertFalse(m.allowed_url("https://evil.example/openwrt-ar300m16-1.bin"))
            self.assertFalse(m.allowed_url("http://downloads.openwrt.org/x"))
            self.assertFalse(m.allowed_url("https://notgl-inet.com/x"))
            self.assertTrue(m.allowed_url("https://downloads.openwrt.org/x"))
            self.assertTrue(m.allowed_url("https://fw.gl-inet.com/x"))
        finally:
            r.stop()

    def test_backup_stops_on_a_hash_mismatch(self):
        router = FakeRouter("stock")
        r = Rig(router)
        try:
            r.login()
            r.api.call("POST", "/api/settings", {"nic": "eth9", "password": "goodpass", "label_ok": True, "unverified_ok": True})
            self.assertEqual(r.step("preflight")["state"], "pass")
            self.assertEqual(r.step("locate")["state"], "pass")
            r.download("GL.iNet")
            r.api.call("POST", "/api/settings", {"fw": GL_NAME})
            self.assertEqual(r.step("firmware")["state"], "pass")
            self.assertEqual(r.step("network")["state"], "pass")
            router.bad_hash = True
            s = r.step("backup")
            self.assertEqual(s["state"], "fail")
            self.assertTrue([n for n in failed(s) if "hash matches the router's own" in n])
            router.bad_hash = False
            r.api.call("POST", "/api/step/skip", {"step": "backup", "confirm": "no"})
            self.assertEqual(r.state()["steps"]["backup"]["state"], "fail")
            st, resp = r.api.call("POST", "/api/step/skip", {"step": "backup", "confirm": "NO BACKUP"})
            self.assertEqual(st, 200)
            self.assertEqual(r.state()["steps"]["backup"]["state"], "skip")
            router.reject_check = True
            s = r.step("stage")
            self.assertEqual(s["state"], "fail")
            self.assertIn("Router accepts the image (sysupgrade -T)", failed(s))
            self.assertIn("Method B", " ".join(t["detail"] for t in s["tests"]))
        finally:
            r.stop()

    def test_dropped_ubus_call_after_commencing_counts_as_started(self):
        router = FakeRouter("stock")
        router.upgrade_reply = (1, "Sat Oct 17 22:02:56 GMT 2026 upgrade: Commencing upgrade. Closing all shell sessions.\n"
                                   "Command failed: ubus call system sysupgrade { \"path\": \"/tmp/fw.bin\" } (Connection failed)\n")
        r = Rig(router)
        try:
            r.login()
            r.api.call("POST", "/api/settings", {"nic": "eth9", "password": "goodpass", "label_ok": True, "unverified_ok": True})
            for sid in ("preflight", "locate"):
                self.assertEqual(r.step(sid)["state"], "pass")
            r.download("GL.iNet")
            r.api.call("POST", "/api/settings", {"fw": GL_NAME})
            for sid in ("firmware", "network", "backup", "stage"):
                s = r.step(sid)
                self.assertEqual(s["state"], "pass", (sid, failed(s)))
            s = r.step("flash", confirm="FLASH")
            self.assertEqual(s["state"], "pass", failed(s))
            self.assertIn("Commencing upgrade", r.names(s) and s["tests"][-1]["detail"])
        finally:
            r.stop()

    def test_router_that_never_comes_back_fails_the_wait(self):
        router = FakeRouter("stock")
        r = Rig(router)
        try:
            r.login()
            r.api.call("POST", "/api/settings", {"nic": "eth9", "password": "goodpass", "label_ok": True, "unverified_ok": True})
            for sid in ("preflight", "locate"):
                self.assertEqual(r.step(sid)["state"], "pass")
            r.download("GL.iNet")
            r.api.call("POST", "/api/settings", {"fw": GL_NAME})
            for sid in ("firmware", "network", "backup", "stage"):
                s = r.step(sid)
                self.assertEqual(s["state"], "pass", (sid, failed(s)))
            router.after_mode = "off"
            self.assertEqual(r.step("flash", confirm="FLASH")["state"], "pass")
            r.mod.WAIT_UP_SEC = 1
            s = r.step("wait")
            self.assertEqual(s["state"], "fail")
            self.assertIn("Router is back and serves a web page", failed(s))
            self.assertEqual(r.step("verify")["state"], "refused")
        finally:
            r.stop()

    def test_scp_fallback_is_reported_not_hidden(self):
        router = FakeRouter("stock")
        router.scp_fallback = True
        r = Rig(router)
        try:
            r.login()
            r.api.call("POST", "/api/settings", {"nic": "eth9", "password": "goodpass", "label_ok": True, "unverified_ok": True})
            for sid in ("preflight", "locate"):
                self.assertEqual(r.step(sid)["state"], "pass")
            r.download("GL.iNet")
            r.api.call("POST", "/api/settings", {"fw": GL_NAME})
            for sid in ("firmware", "network"):
                self.assertEqual(r.step(sid)["state"], "pass")
            r.api.call("POST", "/api/step/skip", {"step": "backup", "confirm": "NO BACKUP"})
            s = r.step("stage")
            self.assertEqual(s["state"], "pass", failed(s))
            copied = next(t for t in s["tests"] if t["name"].startswith("Image copied"))
            self.assertIn("scp", copied["detail"])
            self.assertIn("unknown option", copied["detail"])
        finally:
            r.stop()


class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rig = Rig(FakeRouter("stock"))

    @classmethod
    def tearDownClass(cls):
        cls.rig.stop()

    def test_login_is_needed_and_the_page_is_safe(self):
        api = Api(self.rig.api.port)
        for path in ("/api/state", "/api/job", "/api/nics", "/api/firmware/lookup", "/api/report"):
            self.assertEqual(api.call("GET", path)[0], 401, path)
        for path in ("/api/whereami", "/api/firmware/lookup"):
            self.assertEqual(api.call("POST", path)[0], 401, path)
        st, body = api.call("POST", "/api/step/run", {"step": "preflight"})
        self.assertEqual(st, 401)
        st, page = api.call("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn(b"RouterFlasher", page)
        self.assertEqual(api.call("POST", "/api/login", {"password": "x"}, xhr=False)[0], 403)

    def test_ticking_the_label_box_is_saved_on_its_own(self):
        r = self.rig
        r.login()
        st, page = r.api.call("GET", "/")
        self.assertIn(b"addEventListener('change',saveLabel)", page)
        self.assertIn(b"await saveIfDirty();var body={step:id}", page)
        st, s = r.api.call("POST", "/api/settings", {"label_ok": True})
        self.assertEqual(st, 200)
        self.assertTrue(s["settings"]["label_ok"])
        st, s = r.api.call("POST", "/api/settings", {"label_ok": False})
        self.assertFalse(s["settings"]["label_ok"])

    def test_full_log_needs_a_login_and_downloads_as_text(self):
        api = Api(self.rig.api.port)
        self.assertEqual(api.call("GET", "/api/log")[0], 401)
        r = self.rig
        r.login()
        r.mod.flog("hello from the test")
        st, body = r.api.call("GET", "/api/log")
        self.assertEqual(st, 200)
        self.assertTrue(any("hello from the test" in l for l in body["lines"]))
        st, page = r.api.call("GET", "/")
        self.assertIn(b"Copy last 200", page)

    def test_only_this_pc_can_talk_to_it(self):
        api = Api(self.rig.api.port)
        self.assertEqual(api.call("GET", "/api/ping", headers={"Host": "192.168.1.9:5555"})[0], 400)
        self.assertEqual(api.call("GET", "/api/ping", headers={"Host": "evil.example"})[0], 400)
        self.assertEqual(api.call("GET", "/api/ping", headers={"Origin": "http://evil.example"})[0], 400)
        self.assertEqual(api.call("GET", "/api/ping")[0], 200)

    def test_password_is_never_returned_and_logout_ends_the_session(self):
        r = self.rig
        r.login()
        r.api.call("POST", "/api/settings", {"password": "supersecret-pw"})
        st, state = r.api.call("GET", "/api/state")
        self.assertTrue(state["settings"]["password_set"])
        self.assertNotIn(b"supersecret-pw", json.dumps(state).encode())
        r.api.call("POST", "/api/settings", {"password": ""})
        self.assertEqual(r.api.call("POST", "/api/logout", {})[0], 200)
        self.assertEqual(r.api.call("GET", "/api/state")[0], 401)

    def test_every_get_route_answers_fast_even_when_the_network_is_dead(self):
        r = self.rig
        r.login()
        m = r.mod
        saved = (m.ping, m.tcp_open, m.http_peek, m.fetch_bytes, m.run)
        slow = lambda *a, **k: time.sleep(8)
        m.ping = m.tcp_open = m.http_peek = m.fetch_bytes = slow
        try:
            for path in m.GET_ROUTES:
                t0 = time.time()
                st, _ = r.api.call("GET", path)
                self.assertLess(time.time() - t0, 3, path)
                self.assertLess(st, 500, path)
        finally:
            m.ping, m.tcp_open, m.http_peek, m.fetch_bytes, m.run = saved

    def test_settings_are_checked(self):
        r = self.rig
        r.login()
        for body in ({"nic": "eth0; reboot"}, {"router_ip": "8.8.8.8"}, {"router_ip": "127.0.0.1"}, {"method": "C"},
                     {"fw": "../../etc/passwd"}, {"password": "a\nb"}):
            self.assertEqual(r.api.call("POST", "/api/settings", body)[0], 400, body)


class NetSafety(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="rfnet-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.m = m = load({"ROUTERFLASHER_DIR": self.tmp})
        m.WINDOWS = False
        m.state_reset()
        self.nic = {"name": "eno2", "addrs": [], "carrier": True, "wireless": False, "default_route": False, "gateways": [], "mac": ""}
        m.nic_list = lambda: [self.nic]
        m.is_admin = lambda: True
        m.renew_dhcp = lambda nic: "stub"
        m.time = types.SimpleNamespace(sleep=lambda s: None, time=m.time.time, strftime=m.time.strftime)
        m.STATE["settings"].update(method="B", nic="eno2")
        m.addr_del = lambda nic, cidr, rec=None: (True, "")
        real = m.os.path.exists
        patch = unittest.mock.patch.object(m.os.path, "exists", lambda p: True if p == "/sys/class/net/eno2" else real(p))
        patch.start()
        self.addCleanup(patch.stop)

    def step(self):
        fn = self.m.STEP_FUNCS["network"]
        return fn()

    def test_noted_first_and_undone_when_it_fails(self):
        seen = []

        def refuse(nic, cidr, metric=0):
            seen.append(self.m.net_pending_load())
            return False, "refused", {}
        self.m.addr_add = refuse
        tests = self.step()
        self.assertFalse(self.m.tests_ok(tests))
        self.assertEqual(seen[0]["nic"], "eno2", tests)
        self.assertEqual((self.m.STATE["net"], self.m.net_pending_load()), ({}, {}))

    def test_nothing_changes_without_a_note(self):
        self.m.net_pending_save = lambda net: False
        self.m.addr_add = lambda *a: self.fail("the address was added")
        self.assertFalse(self.m.tests_ok(self.step()))
        self.assertEqual(self.m.STATE["net"], {})

    def test_a_second_run_keeps_the_first_record(self):
        def add(nic, cidr, metric=0):
            self.nic["addrs"] = [cidr]
            return True, "", {}
        self.m.addr_add = add
        self.assertTrue(self.m.tests_ok(self.step()))
        self.m.STATE["net"]["rec"] = {"index": 7, "dhcp_was_on": True}
        self.assertTrue(self.m.tests_ok(self.step()))
        self.assertTrue(self.m.STATE["net"]["rec"]["dhcp_was_on"])
        self.m.NET_TIMER["timer"].cancel()

    def test_restore_does_not_guess(self):
        net = {"nic": "eno2", "added": "192.168.1.2/24", "before": [], "rec": {}}
        self.m.STATE["net"] = dict(net)
        self.m.addr_del = lambda *a: (False, "ip did not answer")
        self.m.nic_list = lambda: []
        self.assertFalse(self.m.tests_ok(self.m.net_restore()))
        self.assertEqual(self.m.STATE["net"], net)

    def test_timer_waits_for_a_running_job(self):
        armed, undone = [], []
        self.m.net_arm_timer = lambda *a: armed.append(a)
        self.m.net_restore_quiet = lambda: undone.append(1)
        self.m.JOB["state"] = "running"
        self.m.net_timer_fire()
        self.m.JOB["state"] = "done"
        self.m.net_timer_fire()
        self.assertEqual((armed, undone), ([(self.m.NET_BUSY_SEC,)], [1]))

    def test_empty_result_fails(self):
        self.m.job_main("step", "locate", lambda: [])
        self.assertEqual(self.m.STATE["steps"]["locate"]["state"], "fail")

    def test_unfinished_backup_is_marked(self):
        a = self.m.new_folder("x")
        self.assertTrue(a.endswith("x.incomplete"))
        self.assertTrue(self.m.new_folder("x").endswith("x-2.incomplete"))
        self.assertTrue(os.path.isdir(self.m.keep_folder(a)))

    def test_report_starts_with_warnings(self):
        self.m.STATE["steps"]["backup"].update(state="skip", tests=[])
        self.m.STATE["steps"]["locate"].update(state="pass", tests=[{"name": "odd", "level": "warn", "detail": "why"}])
        text = self.m.report_text(self.m.STATE)
        self.assertLess(text.index("odd - why"), text.index("[PASS]"))
        self.assertIn(": skipped", text)

    def test_redirect_is_checked_before_it_is_followed(self):
        hits = []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                hits.append(self.path)
                self.send_response(302)
                self.send_header("Location", "http://localhost:%d/other" % self.server.server_port)
                self.send_header("Content-Length", "0")
                self.end_headers()

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.m.OVERRIDE_HOSTS.clear()
        self.m.OVERRIDE_HOSTS.add("127.0.0.1")
        with self.assertRaises(ValueError):
            self.m.open_url("http://127.0.0.1:%d/first" % srv.server_port)
        self.assertEqual(hits, ["/first"])

    def test_bad_requests(self):
        srv = self.m.Server(("127.0.0.1", 0), self.m.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        port = srv.server_port
        for extra, want in ((("Content-Length", "-1"), 400), (("Content-Length", "x"), 400), (("Origin", "http://127.0.0.1:1"), 400),
                            (("Origin", "http://127.0.0.1:%d" % port), 401)):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            c.putrequest("POST", "/api/reset")
            c.putheader("X-Requested-With", "XMLHttpRequest")
            c.putheader(*extra)
            c.endheaders()
            self.assertEqual(c.getresponse().status, want, extra)
            c.close()


class Script(unittest.TestCase):
    def test_the_file_run_as_a_script_serves_its_page(self):
        tmp = tempfile.mkdtemp(prefix="rf-script-")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        proc = subprocess.Popen([sys.executable, FILE, "--port", str(port)], env=dict(os.environ, ROUTERFLASHER_DIR=tmp),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            body = b""
            for _ in range(50):
                try:
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
                    conn.request("GET", "/")
                    resp = conn.getresponse()
                    body = resp.read()
                    conn.close()
                    break
                except OSError:
                    time.sleep(0.1)
            self.assertEqual(resp.status, 200)
            self.assertIn(b"RouterFlasher", body)
            self.assertIn(b"Readex Pro", body)
        finally:
            proc.terminate()
            proc.wait(timeout=10)
            shutil.rmtree(tmp, ignore_errors=True)


class SshHelpers(unittest.TestCase):
    def test_askpass_and_the_scp_fallback_with_stub_programs(self):
        tmp = tempfile.mkdtemp(prefix="rf-stub-")
        try:
            data = os.path.join(tmp, "data")
            mod = load({"ROUTERFLASHER_DIR": data})
            bin_dir = os.path.join(tmp, "bin")
            os.makedirs(bin_dir)
            seen = os.path.join(tmp, "seen.jsonl")
            stub = ("#!/usr/bin/env python3\nimport json, os, sys\n"
                    "rec = {'prog': os.path.basename(sys.argv[0]), 'args': sys.argv[1:], 'pw': os.environ.get('RF_PW'),\n"
                    "       'req': os.environ.get('SSH_ASKPASS_REQUIRE'), 'askpass': os.environ.get('SSH_ASKPASS')}\n"
                    "open(%r, 'a').write(json.dumps(rec) + '\\n')\n"
                    "if rec['prog'] == 'scp' and '-O' in sys.argv:\n    sys.stderr.write('unknown option -- O\\n'); sys.exit(1)\n"
                    "if rec['prog'] == 'ssh' and 'rf-ok' in sys.argv[-1]:\n    print('rf-ok')\n" % seen)
            for name in ("ssh", "scp"):
                p = os.path.join(bin_dir, name)
                with open(p, "w") as fh:
                    fh.write(stub)
                os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
            old = os.environ["PATH"]
            os.environ["PATH"] = bin_dir + os.pathsep + old
            try:
                rc, out = mod.ssh_run("192.168.8.1", "pa ss'word", "echo rf-ok", 10)
                self.assertEqual((rc, out.strip()), (0, "rf-ok"))
                local = os.path.join(tmp, "fw.bin")
                with open(local, "wb") as fh:
                    fh.write(b"x")
                ok, how, tried = mod.push_file("192.168.8.1", "pw", local, "/tmp/fw.bin")
            finally:
                os.environ["PATH"] = old
            self.assertTrue(ok)
            self.assertEqual(how, "scp")
            self.assertTrue(any("unknown option" in t for t in tried))
            with open(seen) as fh:
                rows = [json.loads(line) for line in fh]
            self.assertEqual(rows[0]["pw"], "pa ss'word")
            self.assertEqual(rows[0]["req"], "force")
            self.assertIn("root@192.168.8.1", rows[0]["args"])
            self.assertNotIn("pa ss'word", " ".join(rows[0]["args"]))
            self.assertIn("-O", rows[1]["args"])
            self.assertNotIn("-O", rows[2]["args"])
            echo = subprocess.run([rows[0]["askpass"]], env=dict(os.environ, RF_PW="pa ss'word"), capture_output=True, text=True)
            self.assertEqual(echo.stdout, "pa ss'word\n")
            self.assertEqual(stat.S_IMODE(os.stat(rows[0]["askpass"]).st_mode), 0o700)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_classify_and_mtd_parsing(self):
        tmp = tempfile.mkdtemp(prefix="rf-cls-")
        try:
            mod = load({"ROUTERFLASHER_DIR": tmp})
            gl = {"ping": True, "ports": {"22": True, "80": True}, "web": {"body": "<title>GL.iNet</title>", "location": ""}}
            ow = {"ping": True, "ports": {"22": True, "80": True}, "web": {"body": "LuCI", "location": ""}}
            ub = {"ping": True, "ports": {"22": False, "80": True},
                  "web": {"body": "<form><input type='file' name='firmware'></form>", "location": ""}}
            self.assertEqual(mod.classify(gl), "stock_gl")
            self.assertEqual(mod.classify(ow), "openwrt")
            self.assertEqual(mod.classify(ub), "uboot")
            self.assertEqual(mod.classify({"ping": False, "ports": {"22": False}, "web": None}), "silent")
            parts = mod.parse_mtd('dev: size erasesize name\nmtd0: 00010000 00010000 "u-boot"\nmtd5: 00010000 00010000 "art"\n')
            self.assertEqual([(p["dev"], p["name"], p["size"]) for p in parts], [(0, "u-boot", 65536), (5, "art", 65536)])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


NICS_JSON = {
    "a": [
        {"Name": "Ethernet 2", "InterfaceDescription": "Realtek USB GbE Family Controller", "ifIndex": 7, "Status": "Up",
         "MacAddress": "00-E0-4C-68-01-02", "MediaType": "802.3", "PhysicalMediaType": "802.3"},
        {"Name": "Wi-Fi", "InterfaceDescription": "Intel(R) Wi-Fi 6 AX201 160MHz", "ifIndex": 12, "Status": "Up",
         "MacAddress": "AA-BB-CC-DD-EE-FF", "MediaType": "Native 802.11", "PhysicalMediaType": "Native 802.11"},
        {"Name": "Ethernet", "InterfaceDescription": "Intel(R) Ethernet Connection I219-V", "ifIndex": 4, "Status": "Disconnected",
         "MacAddress": "11-22-33-44-55-66", "MediaType": "802.3", "PhysicalMediaType": "802.3"},
        {"Name": "bad;name", "ifIndex": 9, "Status": "Up"},
    ],
    "i": [
        {"InterfaceIndex": 7, "IPAddress": "192.168.8.123", "PrefixLength": 24},
        {"InterfaceIndex": 12, "IPAddress": "192.168.1.50", "PrefixLength": 24},
        {"InterfaceIndex": 4, "IPAddress": "169.254.10.20", "PrefixLength": 16},
    ],
    "r": [{"InterfaceIndex": 7, "NextHop": "192.168.8.1"}, {"InterfaceIndex": 12, "NextHop": "192.168.1.1"}],
    "d": [{"InterfaceIndex": 7, "Dhcp": "Enabled"}, {"InterfaceIndex": 12, "Dhcp": "Enabled"}, {"InterfaceIndex": 4, "Dhcp": "Disabled"}],
}


def load_windows():
    tmp = tempfile.mkdtemp(prefix="rfwin-")
    mod = load({"ROUTERFLASHER_DIR": tmp})
    mod.WINDOWS = True
    mod.state_reset()
    mod._tmp = tmp
    return mod


class LinuxParts(unittest.TestCase):
    def test_access_code_or_root_password(self):
        tmp = tempfile.mkdtemp(prefix="rflin-")
        try:
            m = load({"ROUTERFLASHER_DIR": tmp})
            m.WINDOWS = False
            m.verify_root_password = lambda pw: pw == "rootpw"
            m.ACCESS["code"] = "ABCD-EFGH-JKLM"
            self.assertTrue(m.login_ok("abcd-efgh-jklm"))
            self.assertTrue(m.login_ok("rootpw"), "a root password still works on Linux")
            self.assertFalse(m.login_ok("ABCD-EFGH-JKLN"))
            self.assertFalse(m.login_ok(""))
            self.assertIn("Access code shown in the terminal", m.page_text())
            self.assertIn("/home/you/glinet_fw/", m.page_text())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_restore_passes_when_the_address_is_already_gone(self):
        tmp = tempfile.mkdtemp(prefix="rflin-")
        try:
            m = load({"ROUTERFLASHER_DIR": tmp})
            m.WINDOWS = False
            m.run = lambda argv, timeout=20, env=None, inp=None: (2, "Error: ipv4: Address not found.")
            m.net_before = lambda nic: []
            m.renew_dhcp = lambda nic: "nmcli device connect"
            m.time = types.SimpleNamespace(sleep=lambda s: None, time=m.time.time, strftime=m.time.strftime)
            with m.STATE_LOCK:
                m.STATE["net"] = {"nic": "eno2", "added": "192.168.1.2/24", "before": [], "rec": {}}
            tests = m.net_restore()
            self.assertTrue(m.tests_ok(tests), tests)
            self.assertEqual(tests[0]["detail"], "it was already gone")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_quiet_reads_stay_out_of_the_log(self):
        tmp = tempfile.mkdtemp(prefix="rflin-")
        try:
            m = load({"ROUTERFLASHER_DIR": tmp})
            m.log_wanted = lambda: True
            seen = []
            m.flog = lambda text: seen.append(text)
            m.run([sys.executable, "-c", "pass"])
            m.run(["ip", "-j", "addr"])
            m.run(["ssh", "-V"])
            self.assertEqual(len(seen), 1, seen)
            m.run(["ip", "-j", "no-such-object"])
            self.assertEqual(len(seen), 2, seen)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_missing_packages_and_apt_install(self):
        tmp = tempfile.mkdtemp(prefix="rflin-")
        try:
            m = load({"ROUTERFLASHER_DIR": tmp})
            m.WINDOWS = False
            present = {"ssh", "ip"}
            m.have = lambda c: c in present
            calls = []

            def fake_run(argv, timeout=20, env=None, inp=None):
                calls.append(list(argv))
                if argv[:2] == ["ssh", "-V"]:
                    return 0, "OpenSSH_9.2p1 Debian-2, OpenSSL 3.0.15"
                if argv[:2] == ["apt-get", "install"]:
                    present.update({"scp", "ping", "dhcpcd"})
                    self.assertEqual(env.get("DEBIAN_FRONTEND"), "noninteractive")
                    return 0, "Setting up iputils-ping ..."
                return 0, ""
            m.run = fake_run
            m.japt = lambda argv, env: fake_run(argv, env=env)
            m.nic_list = lambda: []
            self.assertEqual(m.missing_packages(), ["openssh-client", "iputils-ping", "dhcpcd-base"])
            tests = []
            m.preflight_linux(tests)
            row = next(t for t in tests if t["name"] == "Packages this tool needs")
            self.assertEqual(row["level"], "fail")
            self.assertIn("sudo apt install openssh-client iputils-ping dhcpcd-base", row["detail"])
            out = m.job_install_deps()
            self.assertIn(["apt-get", "install", "-y", "--no-install-recommends", "openssh-client", "iputils-ping", "dhcpcd-base"], calls)
            self.assertEqual(out[0]["level"], "pass")
            self.assertEqual(m.missing_packages(), [])
            row = next(t for t in out if t["name"] == "Packages this tool needs")
            self.assertEqual(row["level"], "pass")
            present.clear()
            present.update({"ssh", "scp", "ping", "ip"})
            self.assertEqual(m.missing_packages(), ["dhcpcd-base"])
            tests = []
            m.preflight_linux(tests)
            self.assertEqual(next(t for t in tests if t["name"] == "Packages this tool needs")["level"], "warn")
            m.run = lambda argv, timeout=20, env=None, inp=None: (0, "OpenSSH_8.2p1 Ubuntu")
            present.add("dhcpcd")
            self.assertEqual(m.missing_packages(), ["openssh-client"])
            m.WINDOWS = True
            self.assertEqual(m.missing_packages(), [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_offline_lookup_explains_the_router_cable(self):
        tmp = tempfile.mkdtemp(prefix="rflin-")
        try:
            m = load({"ROUTERFLASHER_DIR": tmp})
            dns = "<urlopen error [Errno -3] Temporary failure in name resolution>"
            m.nic_list = lambda: [{"name": "enx1", "gateways": ["192.168.8.1"]}, {"name": "wlp2s0", "gateways": ["10.0.0.1"]}]
            hint = m.offline_hint({"OpenWrt": dns, "GL.iNet": "https://dl.gl-inet.com/router/ar300m16: " + dns})
            self.assertIn("goes to the router on enx1 (192.168.8.1)", hint)
            self.assertIn("Unplug the cable", hint)
            self.assertEqual(m.offline_hint({"OpenWrt": dns, "GL.iNet": "HTTP Error 500"}), "")
            self.assertEqual(m.offline_hint({}), "")
            m.nic_list = lambda: [{"name": "wlp2s0", "gateways": []}]
            self.assertIn("no name lookups", m.offline_hint({"OpenWrt": "[Errno 101] Network is unreachable"}))
            m.lookup_openwrt = lambda: ([], [dns])
            m.lookup_glinet = lambda: ([{"id": "glinet:old.bin", "source": "GL.iNet", "version": "3.216", "name": "old.bin",
                                         "sha256": "", "verified": False, "note": "known build; the vendor site did not list it"}], [dns])
            r = m.lookup_all(force=True)
            self.assertEqual(r["items"], [], "a known build cannot be downloaded without internet")
            self.assertTrue(r["offline"])
            m.lookup_openwrt = lambda: ([{"id": "o", "source": "OpenWrt", "version": "24.10.0", "name": "o.bin",
                                          "sha256": "a" * 64, "verified": True, "note": ""}], [])
            r = m.lookup_all()
            self.assertFalse(r["cached"], "a failed lookup is not kept")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_neighbours_and_networkmanager(self):
        tmp = tempfile.mkdtemp(prefix="rflin-")
        try:
            m = load({"ROUTERFLASHER_DIR": tmp})
            m.WINDOWS = False
            m.ip_json = lambda *a: [
                {"dst": "192.168.10.1", "dev": "eno2", "lladdr": "94:83:C4:AA:BB:CC", "state": ["STALE"]},
                {"dst": "192.168.10.9", "dev": "eno2", "state": ["FAILED"]},
                {"dst": "192.168.10.255", "dev": "eno2", "lladdr": "ff:ff:ff:ff:ff:ff", "state": ["NOARP"]},
                {"dst": "8.8.8.8", "dev": "eno2", "lladdr": "94:83:c4:aa:bb:cc", "state": ["REACHABLE"]}]
            self.assertEqual(m.nic_neighbours({"name": "eno2"}), [{"ip": "192.168.10.1", "mac": "94:83:c4:aa:bb:cc", "state": "STALE"}])
            m.have = lambda c: c == "nmcli"
            answers = {}

            def fake_run(argv, timeout=20, env=None, inp=None):
                if argv[:3] == ["nmcli", "-t", "-f"]:
                    return 0, answers["dev"]
                return 0, answers.get("method", "auto")
            m.run = fake_run
            n = {"name": "eno2"}
            answers["dev"] = "eno1:connected:Wired connection 1\neno2:unmanaged:\nwlp3s0:connected:Home\\:5G\n"
            ok, why = m.nm_port_state(n)
            self.assertIsNone(ok)
            self.assertIn("sudo nmcli device set eno2 managed yes", why)
            answers["dev"] = "eno2:disconnected:--\n"
            self.assertIn("sudo nmcli device connect eno2", m.nm_port_state(n)[1])
            answers["dev"] = "eno2:connecting (getting IP configuration):Wired connection 2\n"
            self.assertIn("still asking", m.nm_port_state(n)[1])
            answers["dev"] = "eno2:connected:Wired connection 2\n"
            answers["method"] = "manual\n"
            ok, why = m.nm_port_state(n)
            self.assertIsNone(ok)
            self.assertIn("fixed address (manual)", why)
            answers["method"] = "auto\n"
            self.assertTrue(m.nm_port_state(n)[0])
            m.have = lambda c: False
            self.assertEqual(m.nm_port_state(n), (None, ""))
            m.WINDOWS = True
            self.assertTrue(m.nm_port_state({"name": "Ethernet", "dhcp": True})[0])
            self.assertIn("Automatic (DHCP)", m.nm_port_state({"name": "Ethernet", "dhcp": False})[1])
            m.ps_json = lambda script, timeout=25: [
                {"IPAddress": "192.168.10.1", "LinkLayerAddress": "94-83-C4-AA-BB-CC", "State": "Stale"},
                {"IPAddress": "192.168.10.255", "LinkLayerAddress": "FF-FF-FF-FF-FF-FF", "State": "Permanent"},
                {"IPAddress": "192.168.10.5", "LinkLayerAddress": "00-00-00-00-00-00", "State": "Unreachable"}]
            self.assertEqual(m.nic_neighbours({"name": "Ethernet", "index": 7}), [{"ip": "192.168.10.1", "mac": "94:83:c4:aa:bb:cc", "state": "Stale"}])
            self.assertEqual(m.nic_neighbours({"name": "Ethernet", "index": "7; rm"}), [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_router_ram_is_read_the_way_linux_counts_it(self):
        tmp = tempfile.mkdtemp(prefix="rflin-")
        try:
            m = load({"ROUTERFLASHER_DIR": tmp})
            out = ("removed-old\nMemTotal: 124000 kB\nMemFree: 9000 kB\nMemAvailable: 41000 kB\nCached: 30000 kB\nShmem: 16000 kB\n---\n"
                   "-rw-r--r--    1 root     root      15466496 Dec 12 10:01 /tmp/firmware.img\n"
                   "-rw-r--r--    1 root     root       2097152 Dec 12 10:01 /tmp/luci-indexcache\n")
            r = m.parse_router_ram(out)
            self.assertEqual(r["avail"], 41000 * 1024)
            self.assertEqual(r["total"], 124000 * 1024)
            self.assertTrue(r["removed_old"])
            self.assertEqual(r["big"][0], ("/tmp/firmware.img", 15104))
            r = m.parse_router_ram("MemTotal: 124000 kB\nMemFree: 9000 kB\nBuffers: 1000 kB\nCached: 30000 kB\nShmem: 16000 kB\n---\n")
            self.assertEqual(r["avail"], (9000 + 1000 + 14000) * 1024, "tmpfs files in Cached cannot be freed")
            self.assertEqual(m.ram_needed(7 * 1024 * 1024), 15 * 1024 * 1024)
            self.assertEqual(m.ram_needed(40 * 1024 * 1024), 52 * 1024 * 1024)
            self.assertIn("\\;", m.RAM_CMD)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_old_package_lists_are_updated_once(self):
        tmp = tempfile.mkdtemp(prefix="rflin-")
        try:
            m = load({"ROUTERFLASHER_DIR": tmp})
            m.WINDOWS = False
            present = {"ssh", "scp", "ip", "dhcpcd"}
            m.have = lambda c: c in present
            calls = []

            def fake_run(argv, timeout=20, env=None, inp=None):
                calls.append(argv[:2])
                if argv[:2] == ["apt-get", "install"]:
                    if ["apt-get", "update"] not in calls:
                        return 100, "E: Unable to locate package iputils-ping"
                    present.add("ping")
                return 0, "OpenSSH_9.2p1"
            m.run = fake_run
            m.japt = lambda argv, env: fake_run(argv, env=env)
            m.nic_list = lambda: []
            out = m.job_install_deps()
            self.assertEqual([c for c in calls if c[0] == "apt-get"],
                             [["apt-get", "install"], ["apt-get", "update"], ["apt-get", "install"]])
            self.assertEqual(out[0]["level"], "pass")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class Calls:
    def __init__(self, answers=None):
        self.argv = []
        self.answers = answers or []

    def __call__(self, argv, timeout=20, env=None, inp=None):
        self.argv.append(list(argv))
        for match, rc, out in self.answers:
            if match(argv):
                return rc, out
        return 0, ""


class WindowsLayer(unittest.TestCase):
    def setUp(self):
        self.m = load_windows()
        self.ps = []
        m = self.m

        def fake_ps_json(script, timeout=25):
            self.ps.append(script)
            return json.loads(json.dumps(NICS_JSON))
        m.ps_json = fake_ps_json

    def tearDown(self):
        shutil.rmtree(self.m._tmp, ignore_errors=True)

    def test_ports_are_read_from_powershell(self):
        nics = {n["name"]: n for n in self.m.nic_list()}
        self.assertEqual(set(nics), {"Ethernet 2", "Wi-Fi", "Ethernet"})
        e = nics["Ethernet 2"]
        self.assertEqual((e["index"], e["carrier"], e["wireless"], e["dhcp"]), (7, True, False, True))
        self.assertEqual(e["addrs"], ["192.168.8.123/24"])
        self.assertEqual(e["gateways"], ["192.168.8.1"])
        self.assertEqual(e["mac"], "00:e0:4c:68:01:02")
        self.assertTrue(nics["Wi-Fi"]["wireless"])
        self.assertEqual(nics["Ethernet"]["addrs"], [], "an APIPA 169.254 address is not an address from the router")
        self.assertFalse(nics["Ethernet"]["carrier"])
        self.m.nic_list()
        self.assertEqual(len(self.ps), 1, "the list is kept for 3 s so probes do not start PowerShell each time")

    def test_one_adapter_comes_back_as_an_object_not_a_list(self):
        one = {"a": NICS_JSON["a"][0], "i": NICS_JSON["i"][0], "r": NICS_JSON["r"][0], "d": NICS_JSON["d"][0]}
        nics = self.m.win_parse_nics(one)
        self.assertEqual([n["name"] for n in nics], ["Ethernet 2"])
        self.assertEqual(nics[0]["gateways"], ["192.168.8.1"])

    def test_port_choice_on_a_laptop(self):
        tests = []
        n = self.m.pick_nic({"nic": ""}, tests)
        self.assertEqual(n["name"], "Ethernet 2", tests)

    def test_port_names_with_spaces_are_allowed_and_odd_ones_are_not(self):
        v = self.m.valid_nic
        self.assertTrue(v("Ethernet 2"))
        self.assertTrue(v("Ethernet (USB)"))
        for bad in ("a;b", "$(calc)", "x`y", "", "a\"b", "a&b", "a|b", "-dash"):
            self.assertFalse(v(bad), bad)

    def test_ping_needs_a_real_reply(self):
        m = self.m
        m.run = Calls([(lambda a: a[0] == "ping" and a[-1] == "192.168.8.1", 0,
                        "Pinging 192.168.8.1 with 32 bytes of data:\r\nReply from 192.168.8.1: bytes=32 time<1ms TTL=64\r\n"),
                       (lambda a: a[0] == "ping" and a[-1] == "192.168.1.1", 0,
                        "Pinging 192.168.1.1 with 32 bytes of data:\r\nReply from 192.168.8.123: Destination host unreachable.\r\n")])
        self.assertTrue(m.ping("192.168.8.1", nic="Ethernet 2"))
        self.assertFalse(m.ping("192.168.1.1", nic="Ethernet 2"), "Windows ping exits 0 on 'Destination host unreachable'")
        argv = m.run.argv[0]
        self.assertEqual(argv[:5], ["ping", "-n", "1", "-w", "1000"])
        self.assertEqual(argv[5:7], ["-S", "192.168.8.123"])

    def test_mac_from_arp(self):
        m = self.m
        m.run = Calls([(lambda a: a[0] == "arp", 0,
                        "\r\nInterface: 192.168.8.123 --- 0x7\r\n  Internet Address      Physical Address      Type\r\n"
                        "  192.168.8.1           94-83-c4-aa-bb-cc     dynamic   \r\n")])
        self.assertEqual(m.neigh_mac("192.168.8.1", "Ethernet 2"), "94:83:c4:aa:bb:cc")
        self.assertEqual(m.neigh_mac("192.168.8.9", "Ethernet 2"), "")

    def test_temporary_address_turns_dhcp_off_and_back_on(self):
        m = self.m
        scripts = []
        m.ps_run = lambda script, timeout=40: (scripts.append(script) or (0, ""))
        ok, out, rec = m.addr_add("Ethernet 2", "192.168.1.2/24")
        self.assertTrue(ok)
        self.assertEqual(rec, {"index": 7, "dhcp_was_on": True})
        self.assertIn("Set-NetIPInterface -InterfaceIndex 7 -AddressFamily IPv4 -Dhcp Disabled", scripts[0])
        self.assertIn("New-NetIPAddress -InterfaceIndex 7 -IPAddress 192.168.1.2 -PrefixLength 24 -PolicyStore ActiveStore", scripts[0])
        ok, out = m.addr_del("Ethernet 2", "192.168.1.2/24", rec)
        self.assertTrue(ok)
        self.assertIn("Remove-NetIPAddress -InterfaceIndex 7 -IPAddress 192.168.1.2", scripts[1])
        self.assertIn("-Dhcp Enabled", scripts[1])

    def test_a_static_port_keeps_its_settings(self):
        m = self.m
        scripts = []
        m.ps_run = lambda script, timeout=40: (scripts.append(script) or (0, ""))
        ok, out, rec = m.addr_add("Ethernet", "192.168.1.2/24")
        self.assertNotIn("Dhcp", scripts[0])
        m.addr_del("Ethernet", "192.168.1.2/24", rec)
        self.assertNotIn("Dhcp", scripts[1])

    def test_a_failed_add_turns_dhcp_back_on(self):
        m = self.m
        scripts = []
        m.ps_run = lambda script, timeout=40: (scripts.append(script) or (1 if "New-NetIPAddress" in script else 0, "Access is denied"))
        ok, out, rec = m.addr_add("Ethernet 2", "192.168.1.2/24")
        self.assertFalse(ok)
        self.assertIn("-Dhcp Enabled", scripts[-1])

    def test_only_checked_values_reach_powershell(self):
        m = self.m
        scripts = []
        m.ps_run = lambda script, timeout=40: (scripts.append(script) or (0, ""))
        self.assertFalse(m.addr_add("Ethernet 2", "192.168.1.2/24; Remove-Item C:\\")[0])
        self.assertFalse(m.addr_add("nope", "192.168.1.2/24")[0])
        self.assertEqual(scripts, [])

    def test_dhcp_renew_uses_ipconfig(self):
        m = self.m
        m.run = Calls()
        self.assertEqual(m.renew_dhcp("Ethernet 2"), "ipconfig /renew")
        self.assertEqual(m.run.argv[0], ["ipconfig", "/renew", "Ethernet 2"])

    def test_ssh_password_helper_and_known_hosts(self):
        m = self.m
        text = m.askpass_text()
        self.assertTrue(text.startswith('@"%s" -c ' % sys.executable))
        self.assertIn("RF_PW", text)
        self.assertTrue(text.endswith("\r\n"))
        self.assertNotIn("%", text.replace(sys.executable, ""), "cmd would expand %...% in the password helper")
        self.assertEqual(m.askpass_name(), "askpass.cmd")
        base = m.ssh_base()
        self.assertIn("UserKnownHostsFile=NUL", base)
        self.assertNotIn("UserKnownHostsFile=/dev/null", base)

    def test_scp_gets_a_bare_file_name(self):
        m = self.m
        seen = []

        class P:
            returncode = 0
            stdout = b""
            stderr = b""

        def fake(argv, **kw):
            seen.append((argv, kw.get("cwd")))
            return P()
        real = m.subprocess
        m.subprocess = types.SimpleNamespace(run=fake, DEVNULL=real.DEVNULL, PIPE=real.PIPE, TimeoutExpired=real.TimeoutExpired)
        local = os.path.join(m._tmp, "openwrt-ar300m16-4.3.25-0614-1718335000.bin")
        open(local, "wb").close()
        ok, how, tried = m.push_file("192.168.8.1", "pw", local, "/tmp/fw.bin")
        self.assertTrue(ok)
        argv, cwd = seen[0]
        self.assertIn("openwrt-ar300m16-4.3.25-0614-1718335000.bin", argv)
        self.assertNotIn(local, argv, "scp would read C:\\... as a host name")
        self.assertEqual(cwd, m._tmp)

    def test_access_code_login(self):
        m = self.m
        m.verify_root_password = lambda pw: True
        m.ACCESS["code"] = "ABCD-EFGH-JKLM"
        self.assertTrue(m.login_ok("ABCD-EFGH-JKLM"))
        self.assertTrue(m.login_ok("abcd efgh jklm"))
        self.assertTrue(m.login_ok("abcdefghjklm"))
        self.assertFalse(m.login_ok("ABCD-EFGH-JKLN"))
        self.assertFalse(m.login_ok(""))
        self.assertFalse(m.login_ok("rootpw"), "Windows has no root password to fall back to")
        code = m.new_access_code()
        self.assertRegex(code, r"^[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}$")
        self.assertFalse(set(code) & set("01IO"))

    def test_preflight_on_windows(self):
        m = self.m
        m.have = lambda c: c != "scp"
        m.is_admin = lambda: False
        m.sys = types.SimpleNamespace(getwindowsversion=lambda: types.SimpleNamespace(build=26100), executable=sys.executable,
                                      stderr=sys.stderr)
        m.run = Calls([(lambda a: a[:2] == ["ssh", "-V"], 0, "OpenSSH_for_Windows_9.5p1, LibreSSL 3.8.2")])
        m.nic_list = lambda: [{"name": "Ethernet 2", "wireless": False}]
        tests = {t["name"]: t for t in m.step_preflight()}
        self.assertEqual(tests["Windows 11"]["level"], "pass")
        self.assertEqual(tests["Running as administrator"]["level"], "fail")
        self.assertIn("Run as administrator", tests["Running as administrator"]["detail"])
        self.assertEqual(tests["scp is installed"]["level"], "fail")
        self.assertIn("OpenSSH Client", tests["scp is installed"]["detail"])
        self.assertEqual(tests["ssh can take the password without a terminal (OpenSSH 8.4 or newer)"]["level"], "pass")
        self.assertNotIn("Debian 13", tests)

    def test_page_names_the_access_code(self):
        page = self.m.page_text()
        self.assertIn("Access code shown in the RouterFlasher window", page)
        self.assertNotIn("Root password of this PC", page)

    def test_a_change_left_by_a_crash_is_found_and_undone(self):
        m = self.m
        scripts = []
        m.ps_run = lambda script, timeout=40: (scripts.append(script) or (0, ""))
        m.renew_dhcp = lambda nic: "ipconfig /renew"
        m.time = types.SimpleNamespace(sleep=lambda s: None, time=m.time.time, strftime=m.time.strftime)
        net = {"nic": "Ethernet 2", "added": "192.168.1.2/24", "before": [], "at": 1, "rec": {"index": 7, "dhcp_was_on": True}}
        m.net_pending_save(net)
        left = m.net_pending_load()
        self.assertEqual(left["added"], "192.168.1.2/24")
        with m.STATE_LOCK:
            m.STATE["net"] = left
        tests = m.net_restore()
        self.assertTrue(m.tests_ok(tests), tests)
        self.assertIn("-Dhcp Enabled", scripts[-1])
        self.assertEqual(m.net_pending_load(), {})

    def test_quick_restore_for_a_closing_window_skips_the_renew(self):
        m = self.m
        m.ps_run = lambda script, timeout=40: (0, "")
        called = []
        m.renew_dhcp = lambda nic: called.append(nic) or "x"
        with m.STATE_LOCK:
            m.STATE["net"] = {"nic": "Ethernet 2", "added": "192.168.1.2/24", "before": [], "rec": {"index": 7, "dhcp_was_on": True}}
        m.net_restore_quiet()
        self.assertEqual(called, [])
        self.assertEqual(m.STATE["net"], {})

if __name__ == "__main__":
    unittest.main(verbosity=2)
