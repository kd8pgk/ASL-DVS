#!/usr/bin/env python3
import base64
import glob
import hashlib
import http.client
import importlib.util
import json
import os
import socketserver
import stat
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = sorted(glob.glob(os.path.join(ROOT, "lastheard_v*.py")))[-1]
TMP = tempfile.mkdtemp(prefix="lastheard-test-")
for sub in ("cfg", "run", "ab"):
    os.makedirs(os.path.join(TMP, sub), exist_ok=True)
os.environ.update({"LASTHEARD_CONFIG_DIR": os.path.join(TMP, "cfg"), "LASTHEARD_RUN_DIR": os.path.join(TMP, "run"),
                   "LASTHEARD_RPT_CONF": os.path.join(TMP, "rpt.conf"),
                   "LASTHEARD_AMI_CONF": os.path.join(TMP, "manager.conf"),
                   "LASTHEARD_ABINFO_DIR": os.path.join(TMP, "ab")})
spec = importlib.util.spec_from_file_location("lastheard_under_test", PATH)
lh = importlib.util.module_from_spec(spec)
sys.modules["lastheard_under_test"] = lh
spec.loader.exec_module(lh)


def wait_for(cond, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


class Parsers(unittest.TestCase):
    def test_bm_row_group_call(self):
        r = lh.bm_row({"SourceID": 3141592, "DestinationID": 91, "SourceCall": "w8abc", "Start": 1765000000,
                       "Stop": 1765000012, "CallTypes": ["Group", "Voice"], "SourceName": "Ann"})
        self.assertEqual((r["call"], r["tg"], r["dur"], r["live"]), ("W8ABC", "91", 12, False))

    def test_bm_row_skips_private_and_data(self):
        self.assertIsNone(lh.bm_row({"SourceID": 1, "DestinationID": 2, "CallTypes": ["Private"]}))
        self.assertIsNone(lh.bm_row({"SourceID": 1, "DestinationID": 2, "CallTypes": ["Group", "Data"]}))
        self.assertIsNone(lh.bm_row({"SourceID": 1, "DestinationID": "x"}))

    def test_bm_row_empty_talker_alias(self):
        r = lh.bm_row({"SourceID": 7, "DestinationID": 91, "TalkerAlias": "   ", "CallTypes": ["Group"]})
        self.assertEqual(r["call"], "7")

    def test_generic_row_finds_fields_by_name(self):
        r = lh.generic_row({"Callsign": "<b>k8xyz</b> Bob", "TalkGroup": "TG 31665 Ohio",
                            "timestamp": "2026-12-16 20:28:00", "Duration": "7"})
        self.assertEqual((r["call"], r["tg"], r["dur"]), ("K8XYZ", "31665", 7))
        self.assertEqual(r["t"], 1797452880)

    def test_generic_row_drops_nonsense_duration(self):
        r = lh.generic_row({"call": "N0CALL", "tg": "9", "duration": "-5"})
        self.assertIsNone(r["dur"])

    def test_parse_time_forms(self):
        self.assertEqual(lh.parse_time(1765000000123), 1765000000)
        self.assertIsNone(lh.parse_time("99:99"))
        self.assertIsNone(lh.parse_time(True))
        self.assertEqual(lh.parse_time("12-16-2026 20:28:05"), 1797452885)
        self.assertIsInstance(lh.parse_time("20:28"), int)

    def test_find_records_nested(self):
        self.assertEqual(lh.find_records({"result": {"rows": [{"a": 1}]}}), [{"a": 1}])
        deep = {}
        cur = deep
        for _ in range(30):
            cur["x"] = {}
            cur = cur["x"]
        self.assertEqual(lh.find_records(deep), [])

    def test_table_records_reads_first_matching_table(self):
        html = ("<table><tr><td>menu</td></tr></table><table><tr><th>Date</th><th>Time</th><th>Callsign</th>"
                "<th>TG #</th><th>Dur</th></tr><tr><td>2026-12-16</td><td>20:28:05</td><td>W8ABC</td>"
                "<td>31665</td><td>4</td></tr><tr><td>2026-12-16</td><td>20:29:00</td><td>K8XYZ<td>91</tr></table>")
        recs = lh.table_records(html)
        self.assertEqual(len(recs), 2)
        self.assertEqual(recs[0]["time"], "2026-12-16 20:28:05")
        self.assertEqual(recs[1]["callsign"], "K8XYZ")
        self.assertIsNone(lh.table_records("<p>no table</p>"))

    def test_friendly(self):
        e = Exception("x")
        e.code = 404
        self.assertIn("address not found", lh.friendly(e))
        self.assertIn("Unknown host", lh.friendly(OSError("Temporary failure in name resolution")))


class SettingsCheck(unittest.TestCase):
    def cur(self):
        return lh.default_settings()

    def test_blank_number_keeps_the_old_value(self):
        cur = self.cur()
        new = lh._deepcopy(cur)
        new["networks"]["tgif"]["poll"] = ""
        new["networks"]["brandmeister"]["history"] = ""
        out = lh.check_settings(new, cur)
        self.assertEqual(out["networks"]["tgif"]["poll"], 15)
        self.assertEqual(out["networks"]["brandmeister"]["history"], 200)

    def test_secret_kept_cleared_and_hidden(self):
        cur = self.cur()
        cur["networks"]["asl3"]["ami_secret"] = "s3cret"
        new = lh.public_settings(cur)
        self.assertEqual(new["networks"]["asl3"]["ami_secret"], "")
        self.assertTrue(new["networks"]["asl3"]["ami_secret_set"])
        self.assertNotIn("server", new)
        self.assertEqual(lh.check_settings(new, cur)["networks"]["asl3"]["ami_secret"], "s3cret")
        new["networks"]["asl3"]["ami_secret_clear"] = True
        self.assertEqual(lh.check_settings(new, cur)["networks"]["asl3"]["ami_secret"], "")
        del new["networks"]["asl3"]["ami_secret"]
        self.assertEqual(lh.check_settings(new, cur)["networks"]["asl3"]["ami_secret"], "")

    def test_bad_values_are_refused(self):
        cur = self.cur()
        for net, key, val in (("tgif", "url", "ftp://x"), ("tgif", "url", "https://"), ("tgif", "keep", 5),
                              ("asl3", "ami_host", "a b"), ("tgif", "tgs", "91<"), ("tgif", "type", "zz")):
            new = lh._deepcopy(cur)
            new["networks"][net][key] = val
            with self.assertRaises(lh.SettingsError, msg=(key, val)):
                lh.check_settings(new, cur)
        new = lh._deepcopy(cur)
        del new["networks"]["tgif"]
        with self.assertRaises(lh.SettingsError):
            lh.check_settings(new, cur)
        new = lh._deepcopy(cur)
        new["slots"] = ["tgif", "tgif", "asl3", "nope"]
        with self.assertRaises(lh.SettingsError):
            lh.check_settings(new, cur)

    def test_server_options_survive_a_save_and_a_reset(self):
        cur = self.cur()
        cur["server"]["allow_wan"] = True
        new = lh.public_settings(cur)
        new["server"] = {"allow_wan": False, "https": False}
        self.assertTrue(lh.check_settings(new, cur)["server"]["allow_wan"])
        self.assertTrue(lh.reset_settings(cur)["server"]["allow_wan"])

    def test_view_open_must_be_true_exactly(self):
        cur = self.cur()
        new = lh.public_settings(cur)
        new["view_open"] = "yes"
        self.assertFalse(lh.check_settings(new, cur)["view_open"])

    def test_write_only_when_changed_and_private(self):
        s = self.cur()
        self.assertTrue(lh.write_settings(s))
        self.assertFalse(lh.write_settings(s))
        self.assertEqual(stat.S_IMODE(os.stat(lh.CONF_PATH).st_mode), 0o600)
        s["view_open"] = True
        self.assertTrue(lh.write_settings(s))
        self.assertTrue(lh.load_settings()["view_open"])
        os.remove(lh.CONF_PATH)

    def test_old_file_ami_port_means_manager_conf(self):
        with open(lh.CONF_PATH, "w") as fh:
            json.dump({"networks": {"asl3": {"ami_port": 5038}}, "slots": lh.DEFAULT_SLOTS}, fh)
        try:
            self.assertEqual(lh.load_settings()["networks"]["asl3"]["ami_port"], 0)
        finally:
            os.remove(lh.CONF_PATH)


class HubRows(unittest.TestCase):
    def setUp(self):
        lh.HUB.settings = lh.default_settings()
        lh.HUB.rows.clear()

    def test_filters_and_keep(self):
        lh.HUB.settings["networks"]["tgif"].update({"tgs": "91, 3100", "calls": "W8*", "keep": 20})
        for i in range(30):
            lh.HUB.ingest("tgif", {"k": str(i), "t": i, "call": "W8A%d" % i, "tg": "91"})
        lh.HUB.ingest("tgif", {"k": "x", "t": 99, "call": "K8A", "tg": "91"})
        lh.HUB.ingest("tgif", {"k": "y", "t": 99, "call": "W8B", "tg": "92"})
        rows = lh.HUB.rows["tgif"]
        self.assertEqual(len(rows), 20)
        self.assertNotIn("x", rows)
        self.assertNotIn("y", rows)

    def test_update_broadcasts_a_copy(self):
        q = lh.HUB.add_client()
        try:
            lh.HUB.ingest("tgif", {"k": "a", "t": 1, "call": "W8A", "tg": "91", "live": True})
            lh.HUB.ingest("tgif", {"k": "a", "t": 1, "call": "W8A", "tg": "91", "live": False, "dur": 3})
            msgs = [json.loads(q.get_nowait()) for _ in range(2)]
            self.assertEqual([m["e"] for m in msgs], ["add", "upd"])
            self.assertEqual(msgs[1]["r"]["dur"], 3)
        finally:
            lh.HUB.drop_client(q)

    def test_sweep_leaves_asl3_rows_to_their_feed(self):
        old = time.time() - 1000
        lh.HUB.ingest("tgif", {"k": "a", "t": old, "call": "W8A", "tg": "91", "live": True})
        lh.HUB.ingest("asl3", {"k": "b", "t": old, "call": "W8B", "tg": "2000", "live": True})
        lh.HUB.sweep_live()
        self.assertFalse(lh.HUB.rows["tgif"]["a"]["live"])
        self.assertTrue(lh.HUB.rows["asl3"]["b"]["live"])

    def test_a_stopped_feed_adds_nothing(self):
        f = lh.Feed("tgif", {})
        f.stop()
        f.emit({"k": "z", "t": 1, "call": "W8Z", "tg": "91"})
        f.status("live", "x")
        self.assertNotIn("z", lh.HUB.rows.get("tgif", {}))


class FakeAMI(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self):
        self.alinks = "0"
        self.rx = "0"
        self.logins = []
        super().__init__(("127.0.0.1", 0), AMIHandler)


class AMIHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"Asterisk Call Manager/7.0.3\r\n")
        while True:
            block = {}
            while True:
                line = self.rfile.readline()
                if not line:
                    return
                line = line.decode().rstrip("\r\n")
                if not line:
                    break
                k, _, v = line.partition(": ")
                block[k] = v
            aid = block.get("ActionID", "")
            if block.get("Action") == "Login":
                self.server.logins.append((block.get("Username"), block.get("Secret")))
                ok = block.get("Secret") == "pw"
                self.wfile.write(("Response: %s\r\nActionID: %s\r\n\r\n" % ("Success" if ok else "Error", aid)).encode())
                continue
            self.wfile.write(("Event: Noise\r\nX: y\r\n\r\nResponse: Success\r\nActionID: %s\r\nVar: RPT_RXKEYED=%s\r\n"
                              "Var: RPT_ALINKS=%s\r\n\r\n" % (aid, self.server.rx, self.server.alinks)).encode())


class AslFeedCase(unittest.TestCase):
    def setUp(self):
        lh.HUB.settings = lh.default_settings()
        lh.HUB.rows.clear()
        self.ami = FakeAMI()
        threading.Thread(target=self.ami.serve_forever, daemon=True).start()
        with open(lh.MANAGER_CONF, "w") as fh:
            fh.write("[general]\nport = 1\n\n[admin]\nsecret = pw\nread = all\n")
        with open(lh.RPT_CONF, "w") as fh:
            fh.write("[1999](node-main)\n[654321](node-main)\n")
        lh.ASTDB.map = {"45192": ("W8ABC", "Club", "Ohio")}
        lh.ASTDB.loaded = time.time()
        self._no_fetch = unittest.mock.patch.object(lh.ASTDB, "refresh", lambda: None)
        self._no_fetch.start()

    def tearDown(self):
        self._no_fetch.stop()
        self.ami.shutdown()
        self.ami.server_close()

    def test_key_up_and_unkey_become_rows(self):
        nd = dict(lh.DEFAULT_NETWORKS["asl3"], ami_port=self.ami.server_address[1], poll=0.5)
        feed = lh.AslFeed("asl3", nd)
        feed.start()
        try:
            self.assertTrue(wait_for(lambda: lh.HUB.status.get("asl3", {}).get("state") == "live"))
            self.assertEqual(self.ami.logins[0], ("admin", "pw"))
            self.assertIn("654321", lh.HUB.status["asl3"]["msg"])
            self.ami.alinks = "2,1900TU,45192TK"
            self.ami.rx = "1"
            self.assertTrue(wait_for(lambda: len(lh.HUB.rows.get("asl3", {})) == 2))
            rows = {r["tg"]: r for r in lh.HUB.rows["asl3"].values()}
            self.assertEqual((rows["45192"]["call"], rows["45192"]["via"], rows["45192"]["live"]), ("W8ABC", "Link", True))
            self.assertEqual(rows["654321"]["via"], "Local RF")
            self.ami.alinks = "2,1900TU,45192TU"
            self.ami.rx = "0"
            self.assertTrue(wait_for(lambda: not any(r["live"] for r in lh.HUB.rows["asl3"].values())))
            self.ami.alinks = "1,45192TK"
            self.assertTrue(wait_for(lambda: len(lh.HUB.rows["asl3"]) == 3))
        finally:
            feed.stop()
            feed.join(5)
        self.assertFalse(feed.is_alive())
        self.assertFalse(any(r["live"] for r in lh.HUB.rows["asl3"].values()))

    def test_wrong_secret_says_so(self):
        nd = dict(lh.DEFAULT_NETWORKS["asl3"], ami_port=self.ami.server_address[1], ami_user="admin", ami_secret="no")
        feed = lh.AslFeed("asl3", nd)
        feed.start()
        try:
            self.assertTrue(wait_for(lambda: lh.HUB.status.get("asl3", {}).get("state") == "error"))
            self.assertIn("refused the login", lh.HUB.status["asl3"]["msg"])
        finally:
            feed.stop()
            feed.join(15)


class FakeSocketIO(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self):
        self.joined = []
        super().__init__(("127.0.0.1", 0), SIOHandler)


def ws_frame(text):
    data = text.encode()
    head = bytes([0x81])
    if len(data) < 126:
        head += bytes([len(data)])
    else:
        head += bytes([126]) + len(data).to_bytes(2, "big")
    return head + data


class SIOHandler(socketserver.StreamRequestHandler):
    def read_frame(self):
        b1, b2 = self.rfile.read(2)
        n = b2 & 0x7F
        if n == 126:
            n = int.from_bytes(self.rfile.read(2), "big")
        mask = self.rfile.read(4)
        data = bytes(b ^ mask[i % 4] for i, b in enumerate(self.rfile.read(n)))
        return b1 & 0x0F, data.decode()

    def handle(self):
        key = ""
        while True:
            line = self.rfile.readline().decode().strip()
            if not line:
                break
            if line.lower().startswith("sec-websocket-key:"):
                key = line.split(":", 1)[1].strip()
        acc = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        self.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                          "Sec-WebSocket-Accept: %s\r\n\r\n" % acc).encode())
        self.wfile.write(ws_frame('0{"sid":"a","pingInterval":25000,"pingTimeout":20000}'))
        while True:
            try:
                op, text = self.read_frame()
            except (ValueError, OSError):
                return
            if op == 8:
                return
            if text == "40":
                self.wfile.write(ws_frame('40{"sid":"b"}'))
            elif text.startswith("42"):
                ev = json.loads(text[2:])
                self.server.joined.append(ev)
                if ev[0] == "searchHouse":
                    old = json.dumps({"SourceID": 1, "DestinationID": 3100, "SourceCall": "K1OLD", "Start": 1765000000,
                                      "Stop": 1765000004, "CallTypes": ["Group"]})
                    self.wfile.write(ws_frame("42" + json.dumps(["mqtt", {"topic": "LH-Startup", "payload": old}])))
                    self.wfile.write(ws_frame('42["searchHouseComplete"]'))
                    live = json.dumps({"SourceID": 2, "DestinationID": 91, "SourceCall": "W8NEW", "Start": 1765000100,
                                       "CallTypes": ["Group"], "Event": "Session-Start"})
                    self.wfile.write(ws_frame("42" + json.dumps(["mqtt", {"topic": "LH", "payload": live}])))


class SocketIOCase(unittest.TestCase):
    def test_brandmeister_style_feed(self):
        lh.HUB.settings = lh.default_settings()
        lh.HUB.rows.clear()
        srv = FakeSocketIO()
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        nd = dict(lh.DEFAULT_NETWORKS["brandmeister"], url="http://127.0.0.1:%d" % srv.server_address[1], history=5)
        feed = lh.SocketIOFeed("brandmeister", nd)
        feed.start()
        try:
            self.assertTrue(wait_for(lambda: len(lh.HUB.rows.get("brandmeister", {})) == 2))
            calls = [r["call"] for r in lh.HUB.rows["brandmeister"].values()]
            self.assertEqual(calls, ["K1OLD", "W8NEW"])
            self.assertEqual(srv.joined[0], ["join", "everything"])
            self.assertEqual(lh.HUB.status["brandmeister"]["state"], "live")
        finally:
            feed.stop()
            feed.join(5)
            srv.shutdown()
            srv.server_close()
        self.assertFalse(feed.is_alive())

    def test_talkgroup_filter_joins_only_those_rooms(self):
        f = lh.SocketIOFeed("brandmeister", dict(lh.DEFAULT_NETWORKS["brandmeister"], tgs="91, 3100"))
        self.assertEqual(f.rooms(), ["dst_91", "dst_3100"])
        f = lh.SocketIOFeed("x", {"type": "socketio", "join": " a , b,"})
        self.assertEqual(f.rooms(), ["a", "b"])


class HttpCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lh.HUB.settings = lh.default_settings()
        for nid in lh.HUB.settings["networks"]:
            lh.HUB.settings["networks"][nid]["enabled"] = False
        cls.httpd = lh.Server(("127.0.0.1", 0), lh.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.pw = unittest.mock.patch.object(lh, "_verify_root_password", lambda p: p == "right")
        cls.pw.start()
        cls.stamp = unittest.mock.patch.object(lh, "_pw_stamp", lambda: "stamp")
        cls.stamp.start()

    @classmethod
    def tearDownClass(cls):
        cls.pw.stop()
        cls.stamp.stop()
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        lh._lock_state.clear()
        lh._revoke_all_sessions()
        lh.HUB.settings["view_open"] = False

    def req(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = dict(headers or {})
        if method == "POST":
            h.setdefault("X-Requested-With", "XMLHttpRequest")
        conn.request(method, path, body=json.dumps(body) if isinstance(body, dict) else body, headers=h)
        r = conn.getresponse()
        data = r.read()
        conn.close()
        return r.status, dict(r.getheaders()), data

    def login(self):
        st, h, _ = self.req("POST", "/api/login", {"password": "right"})
        self.assertEqual(st, 200)
        self.assertIn("HttpOnly", h["Set-Cookie"])
        self.assertIn("SameSite=Strict", h["Set-Cookie"])
        return h["Set-Cookie"].split(";")[0]

    def test_login_settings_logout(self):
        cookie = self.login()
        st, _, body = self.req("GET", "/api/snapshot", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        snap = json.loads(body)
        self.assertTrue(snap["auth"])
        st, _, body = self.req("GET", "/api/settings-info", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        new = snap["settings"]
        new["view_open"] = True
        st, _, body = self.req("POST", "/api/settings", new, {"Cookie": cookie})
        self.assertEqual(st, 200, body)
        self.assertTrue(json.loads(body)["saved"])
        st, _, body = self.req("POST", "/api/settings", new, {"Cookie": cookie})
        self.assertFalse(json.loads(body)["saved"])
        new["networks"]["tgif"]["url"] = "javascript:alert(1)"
        st, _, body = self.req("POST", "/api/settings", new, {"Cookie": cookie})
        self.assertEqual(st, 400)
        self.assertIn("message", json.loads(body))
        st, _, _ = self.req("GET", "/api/snapshot")
        self.assertEqual(st, 200)
        st, _, _ = self.req("GET", "/api/settings-info")
        self.assertEqual(st, 401)
        st, h, _ = self.req("POST", "/api/logout", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        self.assertIn("Max-Age=0", h["Set-Cookie"])
        st, _, _ = self.req("GET", "/api/settings-info", headers={"Cookie": cookie})
        self.assertEqual(st, 401)
        os.remove(lh.CONF_PATH)

    def test_whoami_does_not_renew(self):
        cookie = self.login()
        token = cookie.split("=", 1)[1]
        rec = lh._sessions[lh.sess_digest(token)]
        rec["idle"] -= 100
        before = rec["idle"]
        st, _, body = self.req("GET", "/api/whoami", headers={"Cookie": cookie})
        self.assertTrue(json.loads(body)["auth"])
        self.assertEqual(rec["idle"], before)

    def test_logout_ends_an_open_stream(self):
        cookie = self.login()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/api/stream", headers={"Cookie": cookie})
        r = conn.getresponse()
        self.assertEqual(r.status, 200)
        self.assertEqual(r.fp.readline(), b"retry: 3000\n")
        self.req("POST", "/api/logout", headers={"Cookie": cookie})
        rest = r.read()
        conn.close()
        self.assertNotIn(b"data:", rest)

    def test_lockout_and_guards(self):
        st, _, _ = self.req("POST", "/api/login", {"password": "right"}, {"X-Requested-With": "no"})
        self.assertEqual(st, 403)
        codes = [self.req("POST", "/api/login", {"password": "bad"})[0] for _ in range(6)]
        self.assertEqual(codes[:5], [401] * 5)
        self.assertEqual(codes[5], 429)
        st, _, _ = self.req("GET", "/api/health", headers={"X-Forwarded-For": "203.0.113.9"})
        self.assertEqual(st, 403)
        st, h, body = self.req("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("nonce-", h["Content-Security-Policy"])
        self.assertIn(b"Readex Pro", body)
        self.assertNotIn(b"__NONCE__", body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
