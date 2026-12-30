#!/usr/bin/env python3
import ast
import base64
import hashlib
import http.client
import json
import os
import shutil
import signal
import socket
import secrets
import ssl
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STUB_BIN = os.path.join(ROOT, "ci", "fixtures", "servers", "bin")
ROOT_PW_ENV = "ASL_TEST_ROOT_PASSWORD"
SHARED_AUTH_STATE = "/run/asl_dvs/auth_session.json"

SERVERS = {
    "nodecontrol": {"file": "nodecontrol_v9_3_132_20261218.py", "port": 8989, "scheme": "http"},
    "nodecontrol_pi02w": {"file": "nodecontrol_pi02w_v9_3_136_20261229.py", "port": 8989, "scheme": "https", "plain_loopback": True},
    "sysmon": {"file": "sysmon_v6_14_7_20261227.py", "port": 9999, "scheme": "https", "plain_loopback": True},
    "sysmon_pi02w": {"file": "sysmon_pi02w_v6_13_118_20261229.py", "port": 9999, "scheme": "https", "plain_loopback": True},
    "nodetalker": {"file": "nodetalker_v0_17_23_20261226.py", "port": 8993, "scheme": "https", "health": "/api/health", "plain_loopback": True},
    "amp_nodetalker": {"file": "amp_nodetalker_v0_3_7_20261101.py", "port": 8993, "scheme": "https", "health": "/api/health"},
    "noderecorder": {"file": "noderecorder_v0_27_0_20261226.py", "port": 8995, "scheme": "https", "health": "/api/health", "plain_loopback": True},
    "piper_dashboard": {"file": "piper_dashboard_v0_19_0_20261226.py", "port": 8765, "scheme": "http", "health": "/api/status", "health_expect": b"engine_ok"},
    "pibrary": {"file": "pibrary_v0_20_1_20261229.py", "port": 9000, "scheme": "http", "health": "/api/health",
                "dirs_env": {"PIBRARY_CONFIG_DIR": "config", "PIBRARY_STAGE_DIR": "staged"}, "login_password": True},
    "instmon": {"file": "instmon_v2_134_3_20261230.py", "port": 8990, "scheme": "http", "health": "/", "light": "/api/whoami",
                "health_expect": b"<html", "error_keys": ("message",),
                "dirs_env": {"INSTMON_CONFIG_DIR": "config", "INSTMON_LIBRARY_DIR": "library"},
                "files_env": {"INSTMON_SUITELOG": "run/suitelog.jsonl", "INSTMON_SUITELOG_FLAG": "run/suitelog.on",
                              "INSTMON_RECORDER_STATUS_URL": None}},
    "wifimon": {"file": "wifimon_v5_72_0_20261229.py", "port": 8991, "scheme": "http", "health": "/api/whoami",
                "health_expect": b'"version"', "error_keys": ("message",)},
    "44helper": {"file": "44helper_v0_1_120_20261227.py", "port": 9997, "scheme": "http",
                 "error_keys": ("message",)},
    "routerflasher": {"file": "routerflasher_v0_2_11_20261226.py", "port": 5555, "scheme": "http",
                      "no_launcher": True, "dirs_env": {"ROUTERFLASHER_DIR": "data"}, "error_keys": ("message",)},
    "kindleflasher": {"file": "kindleflasher_v0_2_0_20261226.py", "port": 5556, "scheme": "http",
                      "no_launcher": True, "dirs_env": {"KINDLEFLASHER_DIR": "data"}, "error_keys": ("message",)},
    "termon": {"file": "termon_v0_2_11_20261224.py", "port": 7878, "scheme": "https", "health": "/api/health",
               "no_launcher": True,
               "dirs_env": {"TERMON_CONFIG_DIR": "config"},
               "files_env": {"TERMON_LOCK": "run/termon.lock", "TERMON_RPT_CONF": "run/rpt.conf"}},
    "nodemon": {"file": "nodemon_v0_12_1_20261227.py", "port": 7777, "scheme": "https", "health": "/api/health",
                "tls_conf": True, "dirs_env": {"NODEMON_CONFIG_DIR": "config"},
                "files_env": {"NODEMON_RPT_CONF": "run/rpt.conf", "NODEMON_AMI_CONF": "run/manager.conf",
                              "NODEMON_M17_INI": "run/m17.ini", "NODEMON_SVX_CONF": "run/svxlink.conf",
                              "NODEMON_SVX_LOG": "run/svxlink.log", "NODEMON_ABINFO_GLOB": "run/ABInfo_none.json"}},
    "lastheard": {"file": "lastheard_v0_85_0_20261229.py", "port": 8992, "scheme": "https", "health": "/api/health",
                  "plain_loopback": True, "error_keys": ("message",),
                  "dirs_env": {"LASTHEARD_CONFIG_DIR": "config", "LASTHEARD_RUN_DIR": "run", "LASTHEARD_ABINFO_DIR": "ab"},
                  "files_env": {"LASTHEARD_RPT_CONF": "run/rpt.conf", "LASTHEARD_AMI_CONF": "run/manager.conf"}},
    "dmrgate": {"file": "dmrgate_v0_40_0_20261230.py", "port": 8988, "scheme": "https", "health": "/api/health",
                "plain_loopback": True, "error_keys": ("message",),
                "dirs_env": {"DMRGATE_CONFIG_DIR": "config", "DMRGATE_RUN_DIR": "run", "DMRGATE_STATE_DIR": "state",
                             "DMRGATE_PROGRAM_DIR": "programs", "DMRGATE_UNIT_DIR": "units"}},
}
for _spec in SERVERS.values():
    _spec.setdefault("health", "/healthz")

WORK_MS = {"sysmon_pi02w", "nodecontrol_pi02w", "nodemon", "nodetalker", "noderecorder", "pibrary", "instmon", "sysmon", "nodecontrol"}
PAGE_ETAG = {"sysmon_pi02w", "nodecontrol_pi02w", "nodetalker", "noderecorder", "pibrary", "sysmon", "nodecontrol"}

ALWAYS_PUBLIC_PREFIXES = ("/static/", "/favicon")
ALWAYS_PUBLIC_PATHS = {"/", "/index.html", "/healthz", "/api/ping"}
PUBLIC_BY_DESIGN = {
    "nodecontrol": {"/api/event"},
    "nodecontrol_pi02w": {"/api/event"},
    "sysmon": {"/api/event"},
    "sysmon_pi02w": {"/api/event"},
    "nodetalker": {"/api/health", "/api/whoami"},
    "amp_nodetalker": {"/api/health", "/api/whoami"},
    "noderecorder": {"/api/health", "/api/whoami", "/api/recorder/status"},
    "pibrary": {"/api/health", "/manifest.webmanifest", "/icon-192.png", "/icon-512.png", "/apple-touch-icon.png"},
    "instmon": {"/suitelog"},
    "wifimon": {"/api/whoami", "/api/countries"},
    "44helper": set(),
    "routerflasher": set(),
    "kindleflasher": set(),
    "termon": {"/api/health", "/api/whoami"},
    "piper_dashboard": {"/api/status"},
    "nodemon": {"/api/health", "/api/whoami"},
    "lastheard": {"/api/health", "/api/whoami"},
    "dmrgate": {"/api/health", "/api/whoami"},
}


def extract_routes(path):
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    tables = {"GET": set(), "POST": set()}
    public = set()
    for node in tree.body:
        target = None
        value = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target, value = node.targets[0].id, node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target, value = node.target.id, node.value
        if target is None or value is None:
            continue
        if (target.endswith("_ROUTES") or target.endswith("_ACTIONS")) and isinstance(value, ast.Dict):
            kind = "POST" if "POST" in target else "GET"
            for k in value.keys:
                if isinstance(k, ast.Constant) and isinstance(k.value, str) and k.value.startswith("/"):
                    tables[kind].add(k.value)
        if target.startswith("_PUBLIC") and target.endswith("PATHS"):
            for c in ast.walk(value):
                if isinstance(c, ast.Constant) and isinstance(c.value, str) and c.value.startswith("/"):
                    public.add(c.value)
    literals = {"GET": set(), "POST": set()}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in ("do_GET", "do_POST", "_do_get", "_do_post"):
            kind = "GET" if node.name in ("do_GET", "_do_get") else "POST"
            for c in ast.walk(node):
                if isinstance(c, ast.Constant) and isinstance(c.value, str) and c.value.startswith("/api/"):
                    literals[kind].add(c.value)
    return {
        "GET": sorted(tables["GET"] | literals["GET"]),
        "POST": sorted(tables["POST"] | literals["POST"]),
        "public": public,
    }


def free_port_or_fail(port):
    s = socket.socket()
    s.settimeout(1)
    try:
        s.connect(("127.0.0.1", port))
    except OSError:
        return
    else:
        raise RuntimeError(f"port {port} already answers; another server is running, stop it first")
    finally:
        s.close()


class Server:
    def __init__(self, key):
        self.key = key
        self.spec = SERVERS[key]
        self.stub_dir = tempfile.mkdtemp(prefix="asl-stub-")
        self.proc = None
        self.log_path = os.path.join(self.stub_dir, "server.log")
        self.log = None

    def env(self):
        env = dict(os.environ)
        env["STUB_DIR"] = self.stub_dir
        env["PATH"] = STUB_BIN + os.pathsep + env.get("PATH", "")
        for var, sub in self.spec.get("dirs_env", {}).items():
            path = os.path.join(self.stub_dir, sub)
            os.makedirs(path, exist_ok=True)
            env[var] = path
        for var, sub in self.spec.get("files_env", {}).items():
            if sub is None:
                env[var] = "http://127.0.0.1:9/none"
                continue
            path = os.path.join(self.stub_dir, sub)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            env[var] = path
        return env

    def seed_login(self):
        if not self.spec.get("login_password"):
            return None
        password = secrets.token_urlsafe(18)
        salt = os.urandom(16)
        dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)
        stored = "scrypt$16384$8$1$%s$%s" % (base64.b64encode(salt).decode("ascii"), base64.b64encode(dk).decode("ascii"))
        config = os.path.join(self.stub_dir, self.spec["dirs_env"]["PIBRARY_CONFIG_DIR"])
        os.makedirs(config, exist_ok=True)
        with open(os.path.join(config, "pibrary.auth"), "w") as f:
            f.write(stored + "\n")
        return password

    def start(self, timeout=30):
        free_port_or_fail(self.spec["port"])
        try:
            os.remove(SHARED_AUTH_STATE)
        except FileNotFoundError:
            pass
        self.seed_login()
        if self.spec.get("tls_conf"):
            self.write_tls_config()
        self.log = open(self.log_path, "w")
        self.proc = subprocess.Popen(
            [sys.executable] + self.launcher_args() + [os.path.join(ROOT, self.spec["file"])],
            cwd=ROOT, env=self.env(), stdout=self.log, stderr=subprocess.STDOUT,
            start_new_session=True)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"{self.key} exited at start; see {self.log_path}")
            try:
                self.request("GET", self.spec["health"], timeout=2)
                return
            except OSError:
                time.sleep(0.5)
        raise RuntimeError(f"{self.key} did not answer on port {self.spec['port']}")

    def write_tls_config(self):
        cfg = os.path.join(self.stub_dir, self.spec["dirs_env"]["NODEMON_CONFIG_DIR"])
        os.makedirs(cfg, exist_ok=True)
        cert, key = os.path.join(cfg, "nodemon.crt"), os.path.join(cfg, "nodemon.key")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
                        "-keyout", key, "-out", cert, "-subj", "/CN=localhost"], check=True, capture_output=True)
        with open(os.path.join(cfg, "nodemon.conf"), "w") as f:
            f.write("[nodemon]\nport = 7777\ncert_file = %s\nkey_file = %s\n" % (cert, key))

    def launcher_args(self):
        if os.environ.get("ASL_TEST_VIA_LAUNCHER") != "1" or self.spec.get("no_launcher"):
            return []
        with open(os.path.join(ROOT, self.spec["file"]), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "_LAUNCHER_CODE" for t in node.targets):
                path = os.path.join(self.stub_dir, "asl_dvs_launch.py")
                with open(path, "w") as out:
                    out.write(node.value.value)
                return [path]
        raise RuntimeError(f"{self.key}: no _LAUNCHER_CODE to start through")

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
                self.proc.wait(timeout=10)
            except (subprocess.TimeoutExpired, ProcessLookupError):
                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        if self.log:
            self.log.close()
        shutil.rmtree(self.stub_dir, ignore_errors=True)

    def request(self, method, path, body=None, headers=None, timeout=10):
        headers = dict(headers or {})
        if method == "POST":
            headers.setdefault("X-Requested-With", "XMLHttpRequest")
        if self.spec["scheme"] == "https":
            conn = http.client.HTTPSConnection("127.0.0.1", self.spec["port"], timeout=timeout,
                                               context=ssl._create_unverified_context())
        else:
            conn = http.client.HTTPConnection("127.0.0.1", self.spec["port"], timeout=timeout)
        try:
            conn.request(method, path, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
            if resp.status >= 500:
                with open(self.log_path, encoding="utf-8", errors="replace") as fh:
                    print(f"[{self.key}] {method} {path} -> {resp.status}; server log tail:\n{fh.read()[-2000:]}", file=sys.stderr)
            return resp.status, dict(resp.getheaders()), data
        except (http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError) as exc:
            with open(self.log_path, encoding="utf-8", errors="replace") as fh:
                tail = fh.read()[-2000:]
            raise RuntimeError(f"{self.key} dropped the connection on {method} {path}: {exc}\nserver log tail:\n{tail}") from exc
        finally:
            conn.close()


_ROUTE_CACHE = {}


def routes_for(key):
    if key not in _ROUTE_CACHE:
        _ROUTE_CACHE[key] = extract_routes(os.path.join(ROOT, SERVERS[key]["file"]))
    return _ROUTE_CACHE[key]


def is_public(key, path):
    return (path in ALWAYS_PUBLIC_PATHS or path.startswith(ALWAYS_PUBLIC_PREFIXES)
            or path in PUBLIC_BY_DESIGN.get(key, set()))


def lan_address():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            ip = s.getsockname()[0]
    except OSError:
        return ""
    return "" if ip.startswith("127.") else ip


def plain_get(host, port, path, timeout=10):
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", path, headers={"Host": "%s:%d" % (host, port)})
        resp = conn.getresponse()
        resp.read()
        return resp.status, resp.getheader("Location")
    finally:
        conn.close()


def make_case(key):
    class ServerCase(unittest.TestCase):
        server = None

        @classmethod
        def setUpClass(cls):
            if os.geteuid() != 0:
                raise unittest.SkipTest("server tests run as root (the tools require root)")
            cls.server = Server(key)
            cls.server.start()

        @classmethod
        def tearDownClass(cls):
            if cls.server:
                cls.server.stop()

        def test_public_endpoints_answer(self):
            status, _, body = self.server.request("GET", self.server.spec["health"])
            self.assertEqual(status, 200)
            self.assertIn(self.server.spec.get("health_expect", b'"ok"'), body)

        def test_replies_on_an_open_connection_do_not_wait(self):
            spec = self.server.spec
            if spec["scheme"] == "https":
                conn = http.client.HTTPSConnection("127.0.0.1", spec["port"], timeout=10, context=ssl._create_unverified_context())
            else:
                conn = http.client.HTTPConnection("127.0.0.1", spec["port"], timeout=10)
            took = []
            try:
                for _ in range(8):
                    began = time.monotonic()
                    conn.request("GET", spec.get("light", spec["health"]))
                    conn.getresponse().read()
                    took.append(time.monotonic() - began)
            finally:
                conn.close()
            self.assertLess(min(took[1:]), 0.03, "every reply waited: it is sent in two pieces and the second is held back "
                                                 "(disable_nagle_algorithm)")

        @unittest.skipUnless(key in WORK_MS, "this tool does not report its own work time yet")
        def test_a_get_reply_says_how_long_the_server_worked(self):
            _, headers, _ = self.server.request("GET", self.server.spec["health"])
            self.assertRegex(headers.get("X-Work-Ms") or "", r"^\d+$")

        @unittest.skipUnless(key in PAGE_ETAG, "this tool does not revalidate its page yet")
        def test_the_page_is_revalidated_with_a_tag(self):
            for extra in ({}, {"Accept-Encoding": "gzip"}):
                status, headers, body = self.server.request("GET", "/", headers=extra)
                self.assertEqual(status, 200)
                tag = headers.get("ETag")
                self.assertTrue(tag)
                self.assertEqual(headers.get("Cache-Control"), "no-cache")
                status2, headers2, body2 = self.server.request("GET", "/", headers=dict(extra, **{"If-None-Match": tag}))
                self.assertEqual((status2, body2), (304, b""))
                self.assertEqual(headers2.get("ETag"), tag)

        @unittest.skipUnless(SERVERS[key].get("plain_loopback"), "plain HTTP from the Pi is not served by this tool yet")
        def test_plain_http_is_served_from_the_pi_and_redirected_from_the_network(self):
            spec = self.server.spec
            status, loc = plain_get("127.0.0.1", spec["port"], spec["health"])
            self.assertEqual((status, loc), (200, None))
            lan = lan_address()
            if not lan:
                self.skipTest("this machine has no network address besides loopback")
            status, loc = plain_get(lan, spec["port"], "/x?a=1")
            self.assertEqual(status, 301)
            self.assertEqual(loc, "https://%s:%d/x?a=1" % (lan, spec["port"]))

        def test_protected_get_routes_refuse_without_login(self):
            failures = []
            checked = 0
            for path in routes_for(key)["GET"]:
                if is_public(key, path):
                    continue
                checked += 1
                status, _, body = self.server.request("GET", path)
                if 200 <= status < 300 or status >= 500:
                    failures.append(f"GET {path} -> {status}")
            self.assertGreater(checked, 0)
            self.assertEqual(failures, [], f"{len(failures)} of {checked} protected GET routes leaked or failed")

        def test_protected_post_routes_refuse_without_login(self):
            failures = []
            checked = 0
            for path in routes_for(key)["POST"]:
                if is_public(key, path) or path == "/api/login" or path == "/api/logout":
                    continue
                checked += 1
                status, _, _ = self.server.request(
                    "POST", path, body=b"{}", headers={"Content-Type": "application/json"})
                if 200 <= status < 300 or status >= 500:
                    failures.append(f"POST {path} -> {status}")
            if checked == 0:
                self.skipTest("no protected POST routes in this build")
            self.assertEqual(failures, [], f"{len(failures)} of {checked} protected POST routes leaked or failed")

        def test_unknown_path_is_refused(self):
            status, _, _ = self.server.request("GET", "/api/no-such-route-xyz")
            self.assertIn(status, (401, 404))

        def test_login_rejects_wrong_password(self):
            status, _, body = self.server.request(
                "POST", "/api/login", body=json.dumps({"password": "definitely-wrong"}),
                headers={"Content-Type": "application/json"})
            self.assertIn(status, (401, 403, 429), body[:200])
            self.assertNotIn(status, (200, 204))
            keys = self.server.spec.get("error_keys", ("message",))
            self.assertTrue(any(k in json.loads(body) for k in keys), f"error replies must carry one of {keys}")

        def test_login_rejects_empty_password(self):
            status, _, _ = self.server.request(
                "POST", "/api/login", body=json.dumps({"password": ""}),
                headers={"Content-Type": "application/json"})
            self.assertIn(status, (400, 401, 403, 429))

        def test_login_rejects_bad_json(self):
            status, _, _ = self.server.request(
                "POST", "/api/login", body=b"{not json",
                headers={"Content-Type": "application/json"})
            self.assertIn(status, (400, 403, 415, 429))

        def test_zz_login_lockout_after_repeated_failures(self):
            codes = []
            for _ in range(6):
                status, _, _ = self.server.request(
                    "POST", "/api/login", body=json.dumps({"password": "wrong-again"}),
                    headers={"Content-Type": "application/json"})
                codes.append(status)
            self.assertIn(429, codes, f"no lockout after 6 wrong passwords: {codes}")

        def test_forged_cookie_is_refused(self):
            protected = [p for p in routes_for(key)["GET"] if not is_public(key, p)]
            if not protected:
                self.skipTest("no protected GET routes in this build")
            status, _, _ = self.server.request(
                "GET", protected[0], headers={"Cookie": "session=forged-0123456789abcdef"})
            self.assertIn(status, (401, 403))

    ServerCase.__name__ = f"Server_{key}"
    ServerCase.__qualname__ = f"Server_{key}"
    return ServerCase


for _key in SERVERS:
    globals()[f"Server_{_key}"] = make_case(_key)


if __name__ == "__main__":
    unittest.main(verbosity=2)
