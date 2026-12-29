#!/usr/bin/env python3
import base64
import glob
import hashlib
import http.client
import http.server
import importlib.util
import json
import os
import re
import shutil
import socketserver
import stat
import subprocess
import sys
import tempfile
import threading
import zlib
import time
import unittest
import unittest.mock
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = sorted(glob.glob(os.path.join(ROOT, "lastheard_v*.py")))[-1]
TMP = tempfile.mkdtemp(prefix="lastheard-test-")
for sub in ("cfg", "run", "ab"):
    os.makedirs(os.path.join(TMP, sub), exist_ok=True)
os.environ.update({"LASTHEARD_CONFIG_DIR": os.path.join(TMP, "cfg"), "LASTHEARD_RUN_DIR": os.path.join(TMP, "run"),
                   "LASTHEARD_NC_CONF": os.path.join(TMP, "no-node-controller.conf"),
                   "LASTHEARD_ABINFO_DIR": os.path.join(TMP, "ab")})
spec = importlib.util.spec_from_file_location("lastheard_under_test", PATH)
lh = importlib.util.module_from_spec(spec)
sys.modules["lastheard_under_test"] = lh
spec.loader.exec_module(lh)
lh._SHARED_AUTH_DIR = os.path.join(TMP, "auth")


REAL_TIME = time.time


def wait_for(cond, seconds=5.0):
    end = REAL_TIME() + seconds
    while REAL_TIME() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


def page_fn(page, head):
    i = page.index(head)
    end = page.index("\n", i)
    if page[i:end].rstrip().endswith("}"):
        return page[i:end]
    return page[i:page.index("\n}\n", i) + 2]


def offer_nets(it, s):
    return [nid for nid, nd in s["networks"].items()
            if any(f["num"] == it["num"] for f in lh.nc_offer(nid, nd, [it], None))]


def pass_all(case):
    p = unittest.mock.patch.object(lh.HUB, "_passes", lambda nid, row: True)
    p.start()
    case.addCleanup(p.stop)


def own_favs(path, mode):
    return [lh.stored_fav(i) for i in lh.fav_items(path) if i["mode"] == mode]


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

    def test_all_networks_card_sets_every_network(self):
        cur = self.cur()
        self.assertEqual(cur["feeds"], {"poll": 3, "history": 100, "keep": 50, "low": False, "pause": True})
        new = lh._deepcopy(cur)
        new["feeds"] = {"poll": 7, "history": 0, "keep": 50, "low": True, "pause": False}
        new["networks"]["tgif"].update({"poll": 99, "keep": 400, "history": 300, "low": False})
        out = lh.check_settings(new, cur)
        self.assertEqual(out["feeds"], {"poll": 7, "history": 0, "keep": 50, "low": True, "pause": False})
        for nd in out["networks"].values():
            self.assertEqual((nd["poll"], nd["history"], nd["keep"], nd["low"]), (7, 0, 50, True))
        for bad in ({"poll": 0}, {"keep": 4}, {"history": 501}, {"poll": ""}, {"keep": True}, {"low": "yes"}, {"low": 1}, {"pause": "no"}):
            new["feeds"] = bad
            with self.assertRaises(lh.SettingsError, msg=bad):
                lh.check_settings(new, cur)
        del new["feeds"]
        self.assertEqual(lh.check_settings(new, cur)["feeds"], cur["feeds"])

    def test_public_settings_hide_the_server(self):
        new = lh.public_settings(self.cur())
        self.assertNotIn("server", new)
        self.assertNotIn("ami_secret", json.dumps(new))

    def test_bad_values_are_refused(self):
        cur = self.cur()
        for net, key, val in (("tgif", "url", "ftp://x"), ("tgif", "url", "https://"),
                              ("tgif", "tz", "../x"), ("tgif", "type", "zz")):
            new = lh._deepcopy(cur)
            new["networks"][net][key] = val
            with self.assertRaises(lh.SettingsError, msg=(key, val)):
                lh.check_settings(new, cur)
        new = lh._deepcopy(cur)
        del new["networks"]["tgif"]
        with self.assertRaises(lh.SettingsError):
            lh.check_settings(new, cur)
        new = lh._deepcopy(cur)
        new["slots"] = ["tgif", "tgif", "ysf", "nope"]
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

    def test_asl3_feeds_keyed_tab_and_saved_slots_are_dropped(self):
        with open(lh.CONF_PATH, "w") as fh:
            json.dump({"networks": {"asl3": {"ami_port": 5038, "node": "652701"},
                                    "mynode": {"name": "Mine", "type": "asl3", "node": "1999"},
                                    "aslkeyed": {"name": "AllStar Keyed", "type": "aslnodes", "webview": True},
                                    "tgif": {"tgs": "91"}},
                       "slots": ["brandmeister", "tgif", "asl3", "hamsunited"]}, fh)
        try:
            s = lh.load_settings()
        finally:
            os.remove(lh.CONF_PATH)
        for gone in ("asl3", "mynode", "aslkeyed"):
            self.assertNotIn(gone, s["networks"])
        self.assertEqual(s["networks"]["tgif"]["tgs"], "")
        self.assertEqual(s["slots"], ["aslfav", "brandmeister", "tgif", "ysf"])
        self.assertEqual(lh.DEFAULT_SLOTS, ["aslfav", "brandmeister", "tgif", "ysf"])
        for gone in ("asl3", "aslkeyed"):
            self.assertNotIn(gone, lh.DEFAULT_NETWORKS)
            self.assertNotIn(gone, lh.FEED_CLASSES)


class HubRows(unittest.TestCase):
    def setUp(self):
        lh.HUB.settings = lh.default_settings()
        pass_all(self)
        lh.HUB.rows.clear()

    def test_filters_and_keep(self):
        unittest.mock.patch.stopall()
        lh.HUB.settings["networks"]["tgif"].update({"favs": [{"mode": "DMR", "num": "91"}, {"mode": "DMR", "num": "3100"}],
                                                     "keep": 20})
        for i in range(30):
            lh.HUB.ingest("tgif", {"k": str(i), "t": i, "call": "W8A%d" % i, "tg": "91"})
        lh.HUB.ingest("tgif", {"k": "x", "t": 99, "call": "K8A", "tg": "91"})
        lh.HUB.ingest("tgif", {"k": "y", "t": 99, "call": "W8B", "tg": "92"})
        rows = lh.HUB.rows["tgif"]
        self.assertEqual(len(rows), 20)
        self.assertIn("x", rows)
        self.assertNotIn("y", rows)
        lh.HUB.settings["networks"]["tgif"]["favs"] = []
        lh.HUB.ingest("tgif", {"k": "z", "t": 100, "call": "W8C", "tg": "91"})
        self.assertNotIn("z", rows)

    def test_update_broadcasts_a_copy(self):
        q = lh.HUB.add_client()
        try:
            lh.HUB.ingest("tgif", {"k": "a", "t": 1, "call": "W8A", "tg": "91", "live": True})
            lh.HUB.ingest("tgif", {"k": "a", "t": 1, "call": "W8A", "tg": "91", "live": False, "dur": 3})
            msgs = [json.loads(q.get_nowait()) for _ in range(4)]
            self.assertEqual([m["e"] for m in msgs], ["add", "fd", "upd", "fd"])
            self.assertEqual(msgs[2]["r"]["dur"], 3)
            self.assertEqual((msgs[3]["r"]["dur"], msgs[3]["r"]["live"]), (3, False))
        finally:
            lh.HUB.drop_client(q)

    def test_a_stopped_feed_adds_nothing(self):
        f = lh.Feed("tgif", {})
        f.stop()
        f.emit({"k": "z", "t": 1, "call": "W8Z", "tg": "91"})
        f.status("live", "x")
        self.assertNotIn("z", lh.HUB.rows.get("tgif", {}))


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
        pass_all(self)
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


def tgif_rec(sid, rid, call, ts, tg=31665, rpt=318000001):
    return {"streamid": sid, "radio_id": rid, "callsign": call, "shortname": "Ann", "name": "Ann ",
            "talkgroup": tg, "talkgroup_name": "Ohio ", "repeater_id": rpt, "rptcallsign": "n8rpt",
            "timestamp": ts}


class FakeTgif(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, answer=200):
        self.answer = answer
        self.got = []
        super().__init__(("127.0.0.1", 0), TgifHandler)


class TgifHandler(SIOHandler):
    def handle(self):
        key, path = "", ""
        while True:
            line = self.rfile.readline().decode().strip()
            if not line:
                break
            if line.startswith("GET "):
                path = line.split()[1]
            if line.lower().startswith("sec-websocket-key:"):
                key = line.split(":", 1)[1].strip()
        self.server.got.append(path)
        acc = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        self.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                          "Sec-WebSocket-Accept: %s\r\n\r\n" % acc).encode())
        self.wfile.write(ws_frame('0{"sid":"a","upgrades":[],"pingInterval":25000,"pingTimeout":5000}'))
        self.wfile.write(ws_frame("40"))
        now = int(time.time())
        while True:
            try:
                op, text = self.read_frame()
            except (ValueError, OSError):
                return
            if op == 8:
                return
            self.server.got.append(text)
            if text == "40":
                return
            if not text.startswith("42"):
                continue
            ev = json.loads(text[2:])
            if ev[0] == "handshake":
                self.wfile.write(ws_frame("42" + json.dumps(["status", self.server.answer])))
            elif ev[0] == "cli-state":
                self.wfile.write(ws_frame("42" + json.dumps(["lastheard_backlog", [
                    tgif_rec(1, 3100001, "k1old", now - 300), dict(tgif_rec(1, 0, "", now - 290), repeater_id=0)]])))
                for rec in (tgif_rec(5, 3100005, "w8abc", now - 20), tgif_rec(5, 3100005, "w8abc", now - 5),
                            tgif_rec(5, 0, "", now - 12, rpt=0), tgif_rec(5, 3100005, "w8abc", now - 11),
                            tgif_rec(5, 3100009, "k8new", now - 8), tgif_rec(77, 3100077, "", now - 2, tg=0)):
                    self.wfile.write(ws_frame("42" + json.dumps(["lastheard", rec])))


class TgifCase(unittest.TestCase):
    def setUp(self):
        lh.HUB.settings = lh.default_settings()
        pass_all(self)
        lh.HUB.rows.clear()
        lh.HUB.status.clear()

    def run_feed(self, srv, until):
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        nd = dict(lh.DEFAULT_NETWORKS["tgif"], url="http://127.0.0.1:%d" % srv.server_address[1])
        feed = lh.TgifFeed("tgif", nd)
        feed.start()
        try:
            return wait_for(until)
        finally:
            feed.stop()
            feed.join(5)
            srv.shutdown()
            srv.server_close()
            self.assertFalse(feed.is_alive())

    def test_live_watch_rows(self):
        srv = FakeTgif()
        self.assertTrue(self.run_feed(srv, lambda: len(lh.HUB.rows.get("tgif", {})) == 4))
        self.assertTrue(srv.got[0].startswith("/socket.io/?EIO=3&transport=websocket"))
        self.assertNotIn("40", srv.got)
        self.assertEqual(json.loads(srv.got[1][2:]), ["handshake", ""])
        rows = list(lh.HUB.rows["tgif"].values())
        self.assertEqual([r["call"] for r in rows], ["K1OLD", "W8ABC", "W8ABC", "K8NEW"])
        old, first, second, new = rows
        self.assertEqual((old["live"], old["dur"], old["tg"], old["tgname"], old["via"], old["name"]),
                         (False, None, "31665", "Ohio", "N8RPT", "Ann"))
        self.assertEqual((first["live"], first["dur"]), (False, 8))
        self.assertEqual((second["live"], second["dur"]), (False, 3))
        self.assertEqual((new["live"], new["dur"], new["id"]), (True, None, 3100009))
        self.assertEqual(lh.HUB.status["tgif"]["state"], "live")

    def test_refused_sign_in_says_so(self):
        srv = FakeTgif(answer=401)
        self.assertTrue(self.run_feed(srv, lambda: lh.HUB.status.get("tgif", {}).get("state") == "error"))
        self.assertIn("status 401", lh.HUB.status["tgif"]["msg"])
        self.assertFalse(any(t.startswith('42["cli-state"') for t in srv.got))

    def test_pinger_sends_engine_io_3_pings(self):
        class WS:
            sent = []

            def send_text(self, t):
                self.sent.append(t)
                if len(self.sent) >= 3:
                    feed.stopping.set()

            def abort(self):
                pass
        feed = lh.TgifFeed("tgif", {})
        ws = WS()
        feed.conn = ws
        feed.pinger(ws, 0.01)
        self.assertEqual(ws.sent, ["2", "2", "2"])

    def test_bad_records_are_skipped(self):
        self.assertIsNone(lh.tgif_row({"streamid": 1, "talkgroup": 0}))
        self.assertIsNone(lh.tgif_row({"talkgroup": 91}))
        self.assertIsNone(lh.tgif_row("x"))
        r = lh.tgif_row({"streamid": 2, "talkgroup": "91", "radio_id": 31, "timestamp": 1797449088})
        self.assertEqual((r["call"], r["t"], r["k"]), ("31", 1797449088, "tgif:2:31:1797449088"))


HU_REPLY = {"qso": 9, "repeaters": 0, "hotspots": 8, "activity": "<div>x</div>", "lastheard": (
    "\n    <tr>\n        <td>2026-12-16</td>\n        <td>13:31:37</td>\n"
    "        <td><a href='?page=operator&amp;id=3211718'>KF8COS</a></td>\n        <td>Jason</td>\n"
    "        <td>31391</td>\n        <td>\n            <a href='?page=tg_profile&amp;id=31391'>Talkgroup 31391</a>"
    "\n        </td>\n        <td>RX</td>\n    </tr>"
    "<tr><td>2026-07-04</td><td>09:00:00</td><td>DMR-2348007</td><td>Unknown</td><td>2351</td><td>CQ UK</td>"
    "<td>RX</td></tr><tr><td colspan=\"7\">No traffic</td></tr>"
    "<tr><td>2026-12-16</td><td>25:00:00</td><td>W8BAD</td><td></td><td>91</td><td></td><td>RX</td></tr>")}


class HamUnitedCase(unittest.TestCase):
    def test_rows_and_site_time(self):
        tz = lh.zone_of("America/Chicago")
        if tz is None:
            self.skipTest("no time zone data")
        rows = lh.hu_records(json.dumps(HU_REPLY), tz, now=1797500000)
        self.assertEqual(len(rows), 2)
        a, b = rows
        self.assertEqual((a["call"], a["name"], a["tg"], a["tgname"], a["live"], a["dur"]),
                         ("KF8COS", "Jason", "31391", "Talkgroup 31391", False, None))
        self.assertEqual(a["t"], 1797449497)
        self.assertEqual((b["call"], b["name"], b["t"]), ("DMR-2348007", "", 1783173600))

    def test_tx_rx_pairs_and_live(self):
        def tr(d, t, call, tg, ev):
            return "<tr><td>%s</td><td>%s</td><td>%s</td><td>Op</td><td>%s</td><td>TG</td><td>%s</td></tr>" % (d, t, call, tg, ev)
        html = (tr("2026-12-20", "19:40:00", "W1AAA", "43389", "TX") + tr("2026-12-20", "19:30:05", "W2BBB", "36940", "RX") +
                tr("2026-12-20", "19:30:00", "W2BBB", "36940", "TX"))
        reply = json.dumps({"lastheard": html})
        tz = lh.zone_of("UTC")
        import datetime
        now = int(datetime.datetime(2026, 12, 20, 19, 40, 20, tzinfo=datetime.timezone.utc).timestamp())
        rows = lh.hu_records(reply, tz, now=now)
        self.assertEqual(len(rows), 2)
        live, done = rows
        self.assertEqual((live["call"], live["live"], live["dur"]), ("W1AAA", True, None))
        self.assertEqual((done["call"], done["live"], done["dur"]), ("W2BBB", False, 5))
        late = lh.hu_records(reply, tz, now=now + 600)
        self.assertFalse(late[0]["live"])

    def test_same_second_rx_before_tx_pairs_with_its_own_tx(self):
        def tr(t, ev):
            return "<tr><td>2026-12-21</td><td>%s</td><td>KN1B</td><td>Kirk</td><td>36940</td><td>Doghouse</td><td>%s</td></tr>" % (t, ev)
        html = (tr("06:30:13", "RX") + tr("06:30:12", "TX") + tr("05:31:13", "RX") + tr("05:31:13", "TX") +
                tr("01:10:04", "RX") + tr("01:10:04", "TX"))
        import datetime
        now = int(datetime.datetime(2026, 12, 21, 7, 0, 0, tzinfo=datetime.timezone.utc).timestamp())
        rows = lh.hu_records(json.dumps({"lastheard": html}), lh.zone_of("UTC"), now=now)
        self.assertEqual([(r["t"] % 86400, r["dur"], r["live"]) for r in rows],
                         [(6 * 3600 + 30 * 60 + 12, 1, False), (5 * 3600 + 31 * 60 + 13, 0, False), (1 * 3600 + 10 * 60 + 4, 0, False)])

    def test_future_rows_and_bad_replies(self):
        tz = lh.zone_of("UTC")
        self.assertEqual(lh.hu_records(json.dumps(HU_REPLY), tz, now=1700000000), [])
        for bad in ("[]", '{"qso": 1}', "not json"):
            with self.assertRaises(ValueError):
                lh.hu_records(bad, tz)
        self.assertIsNone(lh.zone_of("Not/AZone"))

    def test_feed_polls_the_dashboard(self):
        lh.HUB.settings = lh.default_settings()
        pass_all(self)
        lh.HUB.rows.clear()
        nd = dict(lh.DEFAULT_NETWORKS["hamsunited"], url="https://hamunited.invalid/x", poll=600)
        feed = lh.HamUnitedFeed("hamsunited", nd)
        with unittest.mock.patch.object(lh, "http_get_text", return_value=json.dumps(HU_REPLY)) as get:
            feed.start()
            try:
                self.assertTrue(wait_for(lambda: len(lh.HUB.rows.get("hamsunited", {})) == 2))
            finally:
                feed.stop()
                feed.join(5)
        self.assertEqual(get.call_args[0][0], "https://hamunited.invalid/x")
        self.assertEqual(lh.HUB.status["hamsunited"]["state"], "live")


SVX_HIST = {"entries": [
    {"duration_seconds": 4, "node_name": "bluelight", "started_at": "23:32 16/12/2026", "tg": 911},
    {"duration_seconds": 85, "node_name": "DVSPH", "started_at": "23:38 16/12/2026", "tg": 23556},
    {"duration_seconds": 5, "node_name": "", "started_at": "23:21 16/12/2026", "tg": 31482},
    {"duration_seconds": 5, "node_name": "X", "started_at": "bad", "tg": 1},
    {"duration_seconds": 5, "node_name": "X", "started_at": "23:21 16/12/2026", "tg": 0},
    "junk"]}
SVX_NOW = 1797464400 + 23 * 3600 + 40 * 60


def svx_status(talkers):
    nodes = {"QUIET": {"isTalker": False, "tg": 0}}
    for name, (tg, el) in talkers.items():
        nodes[name] = {"isTalker": True, "tg": tg, "talkingElapsedSeconds": el}
    return {"nodes": nodes, "timestamp": "x"}


class SvxLinkCase(unittest.TestCase):
    def test_history_rows(self):
        rows = lh.svx_history(SVX_HIST, now=SVX_NOW)
        self.assertEqual([(r["call"], r["tg"], r["dur"]) for r in rows], [("BLUELIGHT", "911", 4), ("DVSPH", "23556", 85)])
        self.assertEqual(rows[0]["t"], int(lh._dt.datetime(2026, 12, 16, 23, 32, tzinfo=lh._dt.timezone.utc).timestamp()))
        self.assertFalse(rows[0]["live"])
        for bad in ([], {"nodes": {}}, {"entries": "x"}):
            with self.assertRaises(ValueError):
                lh.svx_history(bad)

    def test_talkers(self):
        t = lh.svx_talkers(svx_status({"dvsph": (23556, 20), "BAD": (0, 3)}), now=1000)
        self.assertEqual(t, {"DVSPH": {"tg": "23556", "start": 980, "dur": 20}})
        with self.assertRaises(ValueError):
            lh.svx_talkers({"entries": []})

    def test_feed_live_then_done_without_a_double(self):
        lh.HUB.settings = lh.default_settings()
        pass_all(self)
        lh.HUB.rows.clear()
        start = int(lh._dt.datetime(2026, 12, 16, 23, 38, 13, tzinfo=lh._dt.timezone.utc).timestamp())
        clock = [start + 20]
        replies = {"status": svx_status({"DVSPH": (23556, 20)}), "hist": {"entries": []}}

        def get(url, timeout=20):
            return replies["status"] if url.endswith("/api/status") else replies["hist"]
        nd = dict(lh.DEFAULT_NETWORKS["svxlink"], url="https://svx.invalid/", poll=3)
        feed = lh.SvxFeed("svxlink", nd)
        feed.stopping.wait = lambda s=None: (clock.__setitem__(0, clock[0] + 3), time.sleep(0.05))[1]
        with unittest.mock.patch.object(lh, "http_get_json", side_effect=get), \
                unittest.mock.patch.object(lh.time, "time", side_effect=lambda: clock[0]):
            feed.start()
            try:
                self.assertTrue(wait_for(lambda: any(r["live"] for r in lh.HUB.rows.get("svxlink", {}).values())))
                replies["status"] = svx_status({})
                replies["hist"] = SVX_HIST
                self.assertTrue(wait_for(lambda: len(lh.HUB.rows.get("svxlink", {})) == 2))
                time.sleep(0.3)
            finally:
                feed.stop()
                feed.join(5)
        rows = list(lh.HUB.rows["svxlink"].values())
        self.assertEqual(len(rows), 2, rows)
        dv = [r for r in rows if r["call"] == "DVSPH"][0]
        self.assertFalse(dv["live"])
        self.assertEqual(dv["t"], start)
        self.assertGreaterEqual(dv["dur"], 20)
        self.assertEqual(lh.HUB.status["svxlink"]["state"], "live")

    def test_status_every_poll_history_every_30s(self):
        lh.HUB.settings = lh.default_settings()
        pass_all(self)
        clock, asked = [1000.0], []

        class Stop:
            def is_set(self):
                return clock[0] >= 1000 + 64

            def wait(self, t=None):
                clock[0] += t
                return self.is_set()

        def get(url, timeout=20):
            asked.append((clock[0], url.rsplit("/", 1)[-1]))
            if url.endswith("/api/status"):
                return svx_status({"DVSPH": (23556, int(clock[0] - 1007))} if 1010 <= clock[0] < 1020 else {})
            return {"entries": []}
        feed = lh.SvxFeed("svxlink", dict(lh.DEFAULT_NETWORKS["svxlink"], url="https://svx.invalid/"))
        feed.stopping = Stop()
        with unittest.mock.patch.object(lh, "http_get_json", side_effect=get), \
                unittest.mock.patch.object(lh.time, "time", side_effect=lambda: clock[0]), \
                unittest.mock.patch.object(lh.HUB, "ingest"), unittest.mock.patch.object(lh.HUB, "ingest_many"):
            feed.run()
        self.assertEqual(lh.DEFAULT_NETWORKS["svxlink"]["poll"], 5)
        self.assertEqual(sum(1 for _, u in asked if u == "status"), 13)
        self.assertEqual([t for t, u in asked if u == "lastheard_data"], [1000.0, 1025.0, 1055.0])
        self.assertEqual(lh.HUB.status["svxlink"]["msg"], "Live (every 5s)")

    def test_new_key_up_and_a_missed_poll(self):
        lh.HUB.settings = lh.default_settings()
        pass_all(self)
        lh.HUB.rows.clear()
        clock = [1000.0]
        seq = {1000: (990, 10), 1002: (1000, 2), 1004: None, 1006: (1000, 6), 1008: None}

        class Stop:
            def is_set(self):
                return clock[0] >= 1010

            def wait(self, t=None):
                clock[0] += t
                return self.is_set()

        def get(url, timeout=20):
            if url.endswith("/api/status"):
                cur = seq.get(int(clock[0]))
                return svx_status({"BUFFALO": (3167813, int(clock[0]) - cur[0])} if cur else {})
            return {"entries": []}
        feed = lh.SvxFeed("svxlink", dict(lh.DEFAULT_NETWORKS["svxlink"], url="https://svx.invalid/", poll=2))
        feed.stopping = Stop()
        with unittest.mock.patch.object(lh, "http_get_json", side_effect=get), \
                unittest.mock.patch.object(lh.time, "time", side_effect=lambda: clock[0]), \
                unittest.mock.patch.object(lh, "SVX_MIN_EVERY", 2):
            feed.run()
        rows = sorted(lh.HUB.rows["svxlink"].values(), key=lambda r: r["t"])
        self.assertEqual([(r["t"], r["dur"], r["live"]) for r in rows], [(990, 10, False), (1000, 6, False)])

    def test_poll_comes_from_the_all_networks_card(self):
        with open(lh.CONF_PATH, "w") as fh:
            json.dump({"feeds": {"poll": 9}, "networks": {"svxlink": {"poll": 5}, "hamsunited": {"poll": 5},
                       "svx2": {"type": "svx", "name": "Svx Two", "url": "https://s.invalid", "poll": 5, "poll2": True}}}, fh)
        try:
            n = lh.load_settings()["networks"]
        finally:
            os.remove(lh.CONF_PATH)
        self.assertEqual((n["svxlink"]["poll"], n["hamsunited"]["poll"], n["svx2"]["poll"]), (9, 9, 9))
        self.assertNotIn("poll2", n["svx2"])
        self.assertNotIn("poll", lh.check_network("svxlink", {"poll": 5}, n["svxlink"]))

    def test_type_is_known(self):
        self.assertIs(lh.FEED_CLASSES["svx"], lh.SvxFeed)
        self.assertIn("svxlink", lh.default_settings()["networks"])


def m17_mrefd(rows, tx=False):
    head = ('<table class="table"><tr><th colspan="9"><table><tr><td><form><input name="f"> Apply</form></td>'
            '</tr></table></th></tr><tr><th>#</th><th>Flag</th><th>Source</th><th>Location</th><th>Destination</th>'
            '<th>Mode</th><th>Via / Peer</th><th>Last heard</th><th>Module</th></tr>')
    body = ""
    for i, (call, mod, clock, ago) in enumerate(rows):
        img = '<img src="./images/tx.gif" height="20"/>' if tx and i == 0 else ""
        body += ('<tr><td>%s%d</td><td><img src="./images/flags/us.svg"></td><td><a href="#">%s</a></td><td></td>'
                 '<td>M17-TST %s</td><td>Stream</td><td>%s H</td><td>%s<br />%s ago</td><td>%s</td></tr>'
                 % (img, i + 1, call, mod, call, clock, ago, mod))
    return "<html><body><div>" + head + body + "</table></div></body></html>"


def m17_xlxd(rows, tx=False):
    body = ""
    for i, (call, mod, clock) in enumerate(rows):
        img = '<img src="./img/tx.gif" style="margin-top:3px;" height="20"/>' if tx and i == 0 else ""
        body += ('<tr><td>%s%d</td><td><img src="./img/flags/us.png"></td><td><a href="#">%s</a></td><td>M17</td>'
                 '<td><img src="./img/sat.png"></td><td>%s B</td><td>%s</td><td>%s</td></tr>'
                 % (img, i + 1, call, call, clock, mod))
    return ('<html><body><table width="100%"><tr><td><table class="listinguser"><tr><th>#</th><th>Flag</th>'
            '<th>Callsign</th><th>Suffix</th><th>DPRS</th><th>Via / Peer</th><th>Last heard</th>'
            '<th><img src="./img/ear.png" alt="Listening on"></th></tr>' + body +
            '</table></td><td><table><tr><th>A</th></tr><tr><td>W1AW</td></tr></table></td></tr></table></body></html>')


def utc(*a):
    return int(lh._dt.datetime(*a, tzinfo=lh._dt.timezone.utc).timestamp())


M17_FAVS = """[M17]
# name|base|module|ip[|url]
Test Ref C|M17-TST|C|ref.invalid|http://127.0.0.1:1/
Test Ref all|M17-TST|@ALL|ref.invalid|http://127.0.0.1:1/
M17-OLD|10.0.0.1
blank|blank|@ALL|000000
[ASL]
Hub|2560
"""


class M17Case(unittest.TestCase):
    NOW = utc(2026, 12, 17, 17, 0, 30)

    def test_mrefd_learns_the_offset_from_ago(self):
        page = lh.m17_table(m17_mrefd([("KB2OIE-9", "C", "2026-12-17 11:58", "2 minutes"),
                                       ("K0EG", "A", "2026-12-17 09:00", "4 hours")], tx=True))
        self.assertTrue(page["tx"])
        mem = {}
        rows = lh.m17_times(page, mem, self.NOW)
        self.assertEqual(mem["off"], -5 * 3600)
        self.assertEqual([(r["call"], r["mod"], r["tzq"], r["live"]) for r in rows],
                         [("KB2OIE-9", "C", False, True), ("K0EG", "A", False, False)])
        self.assertEqual(rows[0]["t"], utc(2026, 12, 17, 16, 58))
        self.assertEqual(rows[1]["t"], utc(2026, 12, 17, 14, 0))
        self.assertEqual(rows[0]["via"], "KB2OIE-9 H")

    def test_xlxd_clock_until_the_offset_is_learned(self):
        html = m17_xlxd([("KC2VRJ", "D", "17.12.2026 11:55"), ("SP2AHP", "A", "17.12.2026 08:46")])
        page = lh.m17_table(html)
        self.assertFalse(page["tx"])
        mem = {}
        rows = lh.m17_times(page, mem, self.NOW)
        self.assertTrue(rows[0]["tzq"])
        self.assertEqual(rows[0]["clock"], "17.12.2026 11:55")
        self.assertEqual([r["mod"] for r in rows], ["D", "A"])
        self.assertIsNone(mem.get("off"))
        later = lh.m17_table(m17_xlxd([("W1AW", "D", "17.12.2026 12:01"), ("KC2VRJ", "D", "17.12.2026 11:55")]))
        rows = lh.m17_times(later, mem, self.NOW + 60)
        self.assertEqual(mem["off"], -5 * 3600)
        self.assertEqual([(r["call"], r["tzq"], r["t"]) for r in rows],
                         [("W1AW", False, utc(2026, 12, 17, 17, 1)), ("KC2VRJ", False, utc(2026, 12, 17, 16, 55))])

    def test_xlxd_on_air_sets_the_offset(self):
        mem = {}
        rows = lh.m17_times(lh.m17_table(m17_xlxd([("PY2JD", "E", "17/12/2026, 18:00:10")], tx=True)), mem, self.NOW)
        self.assertEqual(mem["off"], 3600)
        self.assertTrue(rows[0]["live"])
        self.assertEqual(rows[0]["t"], utc(2026, 12, 17, 17, 0, 10))

    def test_no_table(self):
        self.assertIsNone(lh.m17_table("<html><table><tr><th>Name</th></tr></table></html>"))
        self.assertIsNone(lh.m17_table("not html at all <<<"))

    def test_lim_json(self):
        heard = [{"call": "OE5HWN   ", "room": "Z", "lastseen": "2026-12-17T13:50:44Z", "via": "OE5HWN"},
                 {"call": "PA7LIM", "room": "A", "lastseen": "2026-12-17T14:10:00Z", "via": "PA7LIM"}, "junk"]
        active = [{"Call": "DL1ABC", "room": "Z", "startPTT2": "2026-12-17T16:59:50Z", "suffix": "H"}]
        rows = lh.m17_lim(heard, active, self.NOW)
        self.assertEqual([(r["call"], r["mod"], r["live"]) for r in rows],
                         [("DL1ABC", "Z", True), ("PA7LIM", "A", False), ("OE5HWN", "Z", False)])
        self.assertTrue(lh.m17_is_lim('<script src="assets/js/david.js"></script>'))
        self.assertFalse(lh.m17_is_lim(m17_mrefd([])))
        z = lh.M17Feed.board_row(("M17-LIM", "Z"), {"label": "LIM Z"}, rows)
        self.assertEqual((z["call"], z["live"], z["tgname"]), ("DL1ABC", True, "Module Z"))

    def test_board_row_follows_the_module(self):
        got = [{"call": "A1A", "mod": "D", "t": 50, "tzq": False, "clock": "", "via": "", "live": True},
               {"call": "B2B", "mod": "C", "t": 40, "tzq": False, "clock": "", "via": "X", "live": False}]
        c = lh.M17Feed.board_row(("M17-TST", "C"), {"label": "Test"}, got)
        self.assertEqual((c["call"], c["t"], c["live"], c["k"], c["name"]), ("B2B", 40, False, "m17:M17-TST:C", "Test"))
        a = lh.M17Feed.board_row(("M17-TST", "@ALL"), {"label": "Test"}, got)
        self.assertEqual((a["call"], a["live"], a["tgname"]), ("A1A", True, "All modules"))
        z = lh.M17Feed.board_row(("M17-TST", "Z"), {"label": "Test"}, got, "Dashboard: down")
        self.assertEqual((z["call"], z["t"], z["err"]), ("", 0, "Dashboard: down"))

    def test_watch_list_and_hosts(self):
        path = os.path.join(TMP, "m17favs.conf")
        with open(path, "w") as fh:
            fh.write(M17_FAVS)
        items = lh.fav_items(path)
        m17 = [i for i in items if i["mode"] == "M17"]
        self.assertEqual([(i["num"], i["module"], i.get("url", "")) for i in m17],
                         [("M17-TST", "C", "http://127.0.0.1:1/"), ("M17-TST", "@ALL", "http://127.0.0.1:1/"),
                          ("M17-OLD", "@ALL", "")])
        w = lh.M17Feed.watch_list(items, lh.split_list("M17-M17/C, M17-TST/C, BAD/12, M17-020"))
        self.assertEqual([k for k, _ in w], [("M17-TST", "C"), ("M17-TST", "@ALL"), ("M17-OLD", "@ALL"),
                                            ("M17-M17", "C"), ("M17-020", "@ALL")])
        hosts = os.path.join(TMP, "M17Hosts.json")
        with open(hosts, "w") as fh:
            json.dump({"reflectors": [{"designator": "M17-OLD", "url": "https://old.invalid"},
                                      {"designator": "M17-BAD", "url": "javascript:alert(1)"}, "x"]}, fh)
        self.assertEqual(lh.m17_hosts(hosts), {"M17-OLD": "https://old.invalid"})
        self.assertEqual(lh.m17_hosts(os.path.join(TMP, "none.json")), {})
        s = lh.default_settings()
        self.assertEqual(offer_nets(m17[0], s), ["m17"])
        self.assertIs(lh.FEED_CLASSES["m17"], lh.M17Feed)

    def test_feed_builds_the_board(self):
        html = {"page": m17_mrefd([("KB2OIE-9", "C", "2026-12-17 11:58", "2 minutes")], tx=True)}

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                b = html["page"].encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *a):
                pass
        srv = socketserver.TCPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        path = os.path.join(TMP, "m17feed.conf")
        with open(path, "w") as fh:
            fh.write(M17_FAVS.replace("http://127.0.0.1:1/", "http://127.0.0.1:%d/" % srv.server_address[1]))
        lh.HUB.settings = lh.default_settings()
        lh.HUB.boards.clear()
        clock = [self.NOW]
        feed = lh.M17Feed("m17", dict(lh.DEFAULT_NETWORKS["m17"], tgs="M17-NONE/A", favs=own_favs(path, "M17")))
        feed.stopping.wait = lambda s=None: (clock.__setitem__(0, clock[0] + 30), time.sleep(0.05))[1]
        with unittest.mock.patch.object(lh, "NC_CONF", os.path.join(TMP, "no-nc.conf")), \
                unittest.mock.patch.object(lh, "M17_HOSTS", os.path.join(TMP, "no-hosts.json")), \
                unittest.mock.patch.object(lh.time, "time", side_effect=lambda: clock[0]):
            feed.start()
            try:
                self.assertTrue(wait_for(lambda: len(lh.HUB.boards.get("m17", [])) == 3 and
                                         not any(r.get("wait") for r in lh.HUB.boards["m17"])))
                first = lh.HUB.boards["m17"]
                html["page"] = m17_mrefd([("KB2OIE-9", "C", "2026-12-17 12:01", "1 minute")])
                self.assertTrue(wait_for(lambda: not lh.HUB.boards["m17"][0]["live"]))
            finally:
                feed.stop()
                feed.join(5)
        self.assertEqual([(r["tg"], r["mod"], r["call"], r["live"]) for r in first],
                         [("M17-TST", "C", "KB2OIE-9", True), ("M17-TST", "@ALL", "KB2OIE-9", True),
                          ("M17-OLD", "@ALL", "", False)])
        self.assertTrue(first[2]["err"].startswith("No dashboard address"))
        done = lh.HUB.boards["m17"][0]
        self.assertEqual(done["call"], "KB2OIE-9")
        self.assertLessEqual(done["t"], utc(2026, 12, 17, 17, 1))
        self.assertGreater(first[0]["t"], 0)
        self.assertEqual(lh.HUB.status["m17"]["state"], "live")
        snap = lh.HUB.snapshot()
        self.assertEqual(len(snap["nets"]["m17"]["rows"]), 3)


def ysf_dg9vh(rows, tz="America/New_York"):
    def tr(cells):
        return "<tr>" + "".join("<td nowrap>%s</td>" % c for c in cells) + "</tr>\n"
    return ('<html><body><div class="card"><div class="card-header">Currently TXing</div>'
            '<table id="currtx"><thead><tr><th>Time (%s)</th><th>Callsign</th><th>Target</th><th>Gateway</th>'
            '<th>TX-Time</th></tr></thead><tbody id="txline"></tbody></table></div>'
            '<table><thead><tr><th>Reporting Time (%s)</th><th>Callsign</th></tr></thead>'
            '<tr><td>2026-12-17 11:00:00</td><td>GW1</td></tr></table>'
            '<table><thead><tr><th>Time (%s)</th><th>Callsign</th><th>Target</th><th>Gateway</th><th>Dur (s)</th>'
            '</tr></thead><tbody>%s</tbody></table></body></html>'
            % (tz, tz, tz, "".join(tr(r) for r in rows)))


def ysf_pysf(rows):
    body = "".join("<tr><th scope='row'>%d</th><td>%s</td><td>%s</td><td>%s</td><td>desc</td><td>FT-70</td>"
                   "<td>x</td><td>ALL</td><td>0</td><td>1234567</td><td>VD</td><td>R</td><td>V</td><td>W</td>"
                   "<td>%s</td><td></td></tr>\n" % (i + 1, st, call, gw, tm) for i, (st, call, gw, tm) in enumerate(rows))
    heads = "".join("<th scope=\"col\">%s</th>" % h for h in (
        "#", "Status", "Call", "Gateway", "Description", "Radio", "Serial", "Target", "GID", "Stream", "Data_type",
        "Call_mode", "Frame", "Deviation", "UTC_Time(QSO)", "Map"))
    return '<html><body><table class="table"><thead class="thead-dark"><tr>%s</tr></thead><tbody>%s</tbody></table>' \
           '</body></html>' % (heads, body)


YSF_FAVS = """[YSF]
40557 US-Ohio-Link|98.30.116.247:42002|http://127.0.0.1:1
00112 US-AMERICA|217.160.209.125:42012|
America Link|US-AMERICA|
blank|000000
[M17]
DXLINK|M17-177|A|k2hzem17.invalid|https://k2hzem17.invalid
"""


DCS_USER = """<table><thead><tr><th colspan="100">
2026-12-17 13:00:20</th></tr></thead>
<tr><th>Nr.</th><th>MyCall</th><th>Short</th><th>MyRef</th><th>S+Modul</th><th>Your</th><th>Message</th>
<th>System</th><th>Last Heard</th><th>GROUP</th></tr>
<tr class="trow"><td><div></div></td><td><div></div></td>
<tr class="trow"><td><div>1</div></td><td><div>DL9OH   </div></td><td><div></div></td><td><div>DCS001 E</div></td>
<td><div>DL9OH  E</div></td><td><div>CQCQCQ</div></td><td><div></div></td><td><div>DCS</div></td>
<td><div>2026-12-17 13:00:12</div></td><td><div>(E)</div></td>
<tr class="trow"><td><div>2</div></td><td><div>W8ABC <img src=flags/x.gif></div></td><td><div></div></td>
<td><div>DCS001 C</div></td><td><div>W8ABC  C</div></td><td><div>CQCQCQ</div></td><td><div></div></td>
<td><div>DCS</div></td><td><div>2026-12-17 12:40:00</div></td><td><div>(C)</div></td>
</table>"""
DSTAR_FAVS = """[DSTAR]
REF001 Mod-B|REF001 BL|http://127.0.0.1:1
DCS001 Mod-C|DCS001 CL|
XLX020 Mod-A|XLX020AL|
"""


TG_FAVS = """[P25]
Ohio P25|10200|http://127.0.0.1:1
World|10100|
Nowhere|31999|
[NXDN]
Ohio NXDN|65000|
"""


class TgBoardCase(unittest.TestCase):
    NOW = utc(2026, 12, 17, 17, 0, 30)

    def test_hosts_file_and_favorites(self):
        hosts = os.path.join(TMP, "P25Hosts.txt")
        with open(hosts, "w") as fh:
            fh.write("# P25 hosts\n10100\tp25.world.example\t41000\n10200 dup.example 41000\nbad line\n"
                     "31998\t-x\t41000\n")
        self.assertEqual(lh.tg_hosts([hosts, os.path.join(TMP, "missing")]),
                         {"10100": "p25.world.example", "10200": "dup.example", "31998": "-x"})
        path = os.path.join(TMP, "tgfavs.conf")
        with open(path, "w") as fh:
            fh.write(TG_FAVS)
        items = lh.fav_items(path)
        w = lh.P25Feed.watch_list(items)
        self.assertEqual([k[0] for k, _ in w], ["10200", "10100", "31999"])
        feed = lh.P25Feed("p25", dict(lh.DEFAULT_NETWORKS["p25"]))
        h = lh.tg_hosts([hosts])
        self.assertEqual([feed.base_url(k[0], v, h) for k, v in w],
                         ["http://127.0.0.1:1", "http://p25.world.example", ""])
        self.assertEqual(lh.tg_guess_url("-x"), "")
        self.assertEqual([k[0] for k, _ in lh.NxdnFeed.watch_list(items)], ["65000"])
        p25 = [i for i in items if i["mode"] == "P25"][0]
        self.assertEqual(offer_nets(p25, lh.default_settings()), ["p25"])
        self.assertIs(lh.FEED_CLASSES["nxdn"], lh.NxdnFeed)

    def test_dashboard_rows(self):
        page = lh.ysf_table(ysf_dg9vh([("2026-12-17 11:59:10", "W8&Oslash;AB", "10200", "W8&Oslash;AB-HS",
                                        "transmitting")]), self.NOW)
        got = lh.ysf_times(page, {}, self.NOW)
        r = lh.P25Feed.board_row(("10200",), {"label": "Ohio P25"}, got)
        self.assertEqual((r["k"], r["tg"], r["call"], r["live"], r["via"]),
                         ("p25:10200", "10200", "W80AB", True, "W80AB-HS"))
        e = lh.NxdnFeed.board_row(("65000",), {"label": "Ohio NXDN"}, None, "Dashboard: timed out")
        self.assertEqual((e["k"], e["call"], e["err"]), ("nxdn:65000", "", "Dashboard: timed out"))

    def test_json_hosts_file(self):
        hosts = os.path.join(TMP, "NXDNHosts.json")
        with open(hosts, "w") as fh:
            json.dump({"reflectors": [{"designator": 10200, "ipv4": "1.2.3.4", "port": 41400},
                                      {"designator": "97", "ipv4": "5.6.7.8", "url": "https://urf.example/"},
                                      {"designator": 0, "ipv4": "9.9.9.9"}, "junk",
                                      {"designator": 31313, "url": "javascript:x", "ipv4": None}]}, fh)
        h = lh.tg_hosts([hosts])
        self.assertEqual(h, {"10200": "1.2.3.4", "97": "https://urf.example/"})
        self.assertEqual(lh.tg_guess_url(h["97"]), "https://urf.example/")
        self.assertEqual(lh.tg_guess_url(h["10200"]), "http://1.2.3.4")
        self.assertIn("/var/lib/mmdvm/NXDNHosts.json", lh.TG_HOSTS["NXDN"])

    def test_modern_dashboard_api(self):
        html = ("<tbody id=\"last-heard-body\"></tbody><script>const r = await fetch('api.php?' + "
                "urlParams.toString());</script>")
        self.assertEqual(lh.modern_api("https://d.example/Modern/?conf=NXDN_NA", html),
                         "https://d.example/Modern/api.php?conf=NXDN_NA")
        self.assertEqual(lh.modern_api("https://d.example/Modern/index.php", html), "https://d.example/Modern/api.php")
        self.assertEqual(lh.modern_api("https://d.example/", "<table></table>"), "")
        data = {"transmitting": {"callsign": "K8AA", "gateway": "K8AA-HS"},
                "heard": [{"time": "2026-12-17 16:58:28.597", "callsign": "SV1FKQ", "gateway": "SV1FKQ"},
                          {"time": "bad", "callsign": "X"}, "junk"]}
        rows = lh.modern_rows(data, self.NOW)
        self.assertEqual([(r["call"], r["live"], r["t"], r["via"]) for r in rows],
                         [("K8AA", True, self.NOW, "K8AA-HS"), ("SV1FKQ", False, utc(2026, 12, 17, 16, 58, 28), "SV1FKQ")])
        with self.assertRaises(ValueError):
            lh.modern_rows({"heard": "x"}, self.NOW)

    def test_urf_page_reads_its_own_times(self):
        html = ("<table><tr><th>#</th><th>Callsign</th><th>Suffix</th><th>Via / Peer</th><th>Last heard</th>"
                "<th>Module</th></tr><tr><td>1</td><td>KC1VAX</td><td></td><td>KC1VAX B / URF097</td>"
                "<td>17.12.2026 16:57</td><td>B</td></tr></table>")
        with unittest.mock.patch.object(lh, "http_get_text", lambda *a: html):
            rows = lh.tg_read("http://urf.example", {}, self.NOW)
        self.assertEqual([(r["call"], r["mod"]) for r in rows], [("KC1VAX", "B")])
        self.assertIsNotNone(rows[0]["t"])
        feed = lh.YsfFeed("ysf", dict(lh.DEFAULT_NETWORKS["ysf"]))
        with unittest.mock.patch.object(lh, "http_get_text", lambda *a: html):
            self.assertEqual([r["call"] for r in feed.read("http://xlx.example", {}, self.NOW)], ["KC1VAX"])


class RowsKeptCase(unittest.TestCase):
    def test_old_per_network_values_give_way_to_the_card(self):
        self.assertEqual({nd["keep"] for nd in lh.default_settings()["networks"].values()}, {50})
        with open(lh.CONF_PATH, "w") as fh:
            json.dump({"feeds": {"keep": 40, "history": 25}, "networks": {
                "tgif": {"keep": 200, "history": 200}, "brandmeister": {"keep": 50, "history": 50, "keep10": True}}}, fh)
        try:
            n = lh.load_settings()["networks"]
        finally:
            os.remove(lh.CONF_PATH)
        self.assertEqual({(nd["keep"], nd["history"]) for nd in n.values()}, {(40, 25)})
        self.assertNotIn("keep10", n["brandmeister"])

    def test_the_old_numbers_move_once_and_yours_stay(self):
        def load(**disk):
            with open(lh.CONF_PATH, "w") as fh:
                json.dump(dict({"networks": {}}, **disk), fh)
            try:
                s = lh.load_settings()
            finally:
                os.remove(lh.CONF_PATH)
            self.assertIs(s["feeds_set"], True)
            self.assertEqual({(nd["history"], nd["keep"]) for nd in s["networks"].values()}, {(s["feeds"]["history"], s["feeds"]["keep"])})
            return s["feeds"]["history"], s["feeds"]["keep"]
        self.assertEqual(load(feeds={"poll": 3, "history": 10, "keep": 10}), (100, 50))
        self.assertEqual(load(), (100, 50))
        self.assertEqual(load(feeds={"history": 0, "keep": 10}), (0, 50))
        self.assertEqual(load(feeds={"history": 10, "keep": 30}), (100, 30))
        self.assertEqual(load(feeds={"history": 10, "keep": 10}, feeds_set=True), (10, 10))
        self.assertIs(lh.check_settings(lh.default_settings(), dict(lh.default_settings(), feeds_set=False))["feeds_set"], True)

    def test_bad_card_values_on_disk_fall_back(self):
        with open(lh.CONF_PATH, "w") as fh:
            json.dump({"feeds": {"keep": 4, "history": "x", "poll": 601}}, fh)
        try:
            s = lh.load_settings()
        finally:
            os.remove(lh.CONF_PATH)
        self.assertEqual(s["feeds"], lh.DEFAULT_FEEDS)


class DstarCase(unittest.TestCase):
    NOW = utc(2026, 12, 17, 18, 0, 25)

    def test_tune_text_and_guessed_dashboards(self):
        self.assertEqual(lh.dstar_split("REF001 BL"), ("REF001", "B"))
        self.assertEqual(lh.dstar_split("XLX020AL"), ("XLX020", "A"))
        self.assertEqual(lh.dstar_split("DCS001"), ("DCS001", ""))
        self.assertEqual(lh.dstar_guess_url("REF030"), "http://ref030.dstargateway.org")
        self.assertEqual(lh.dstar_guess_url("DCS001"), "https://dcs001.xreflector.net")
        self.assertEqual(lh.dstar_guess_url("XLX020"), "")
        self.assertEqual(lh.dstar_guess_url("../x"), "")

    def test_dcs_user_list(self):
        rows = lh.dstar_dcs(DCS_USER, self.NOW)
        self.assertEqual([(r["call"], r["mod"], r["live"], r["tzq"]) for r in rows],
                         [("DL9OH", "E", True, False), ("W8ABC", "C", False, False)])
        self.assertEqual(rows[0]["t"], utc(2026, 12, 17, 18, 0, 12))
        self.assertEqual(rows[1]["t"], utc(2026, 12, 17, 17, 40))
        self.assertTrue(lh.dstar_is_dcs('<script>$("#u").load("_user.html")</script> DCS001'))
        with self.assertRaises(ValueError):
            lh.dstar_dcs("<table><tr><th>x</th></tr></table>", self.NOW)

    def test_favorites_and_board(self):
        path = os.path.join(TMP, "dstarfavs.conf")
        with open(path, "w") as fh:
            fh.write(DSTAR_FAVS)
        items = [i for i in lh.fav_items(path) if i["mode"] == "DSTAR"]
        self.assertEqual([(i["ref"], i["dmod"], i.get("url", "")) for i in items],
                         [("REF001", "B", "http://127.0.0.1:1"), ("DCS001", "C", ""), ("XLX020", "A", "")])
        self.assertEqual(offer_nets(items[0], lh.default_settings()), ["dstar"])
        w = lh.DstarFeed.watch_list(items)
        feed = lh.DstarFeed("dstar", dict(lh.DEFAULT_NETWORKS["dstar"]))
        self.assertEqual([feed.base_url(k[0], v, {}) for k, v in w],
                         ["http://127.0.0.1:1", "https://dcs001.xreflector.net", ""])
        got = lh.dstar_dcs(DCS_USER, self.NOW)
        r = lh.DstarFeed.board_row(w[1][0], w[1][1], got)
        self.assertEqual((r["k"], r["tg"], r["ref"], r["mod"], r["call"], r["live"]),
                         ("dstar:" + items[1]["num"], items[1]["num"], "DCS001", "C", "W8ABC", False))
        self.assertIs(lh.FEED_CLASSES["dstar"], lh.DstarFeed)

    def test_dplus_last_heard_table(self):
        html = ('<table><tr><td class="pageName">Last Heard</td></tr><tr><td><table>'
                '<tr><th><span>Callsign</span></th><th>User Message</th><th>Last TX on</th><th>Time<br /></th></tr>'
                '<tr><td><a href="x"><strong>W8ABC </strong></a></td><td>hi</td><td>B</td>'
                '<td>2026/12/17 17:40:00</td></tr>'
                '<tr><td>KD8XYZ </td><td> </td><td>C</td><td>2026/12/17 18:00:12<br /></td></tr>'
                '</table></td></tr></table>')
        rows = lh.dstar_plus(html, self.NOW)
        self.assertEqual([(r["call"], r["mod"], r["t"], r["tzq"]) for r in rows],
                         [("KD8XYZ", "C", utc(2026, 12, 17, 18, 0, 12), False),
                          ("W8ABC", "B", utc(2026, 12, 17, 17, 40), False)])
        self.assertIsNone(lh.dstar_plus("<table><tr><th>Callsign</th></tr></table>", self.NOW))

    def test_dstarusers_station_list(self):
        html = ('<table><tr class="rowreshdr"><td>Callsign</td><td>Time Heard</td><td>Reporting Node</td></tr>'
                '<tr><td>N8FAL</td><td>12/17/26 17:21:12 UTC</td><td>K8WGR B 440 MHz</td></tr>'
                '<tr><td>K2GRG\xff\xff</td><td>12/13/26 16:14:45 UTC</td><td>K8WGR C 2 Meters</td></tr></table>')
        rows = lh.dstar_users(html, self.NOW)
        self.assertEqual([(r["call"], r["mod"], r["t"]) for r in rows],
                         [("N8FAL", "B", utc(2026, 12, 17, 17, 21, 12)), ("K2GRG", "C", utc(2026, 12, 13, 16, 14, 45))])
        self.assertEqual(lh.dstarusers_url("K8WGR.DSTARGATEWAY.ORG"),
                         "https://dstarusers.org/viewrepeater.php?system=K8WGR")
        self.assertEqual(lh.dstarusers_url("XLX237"), "")

    def test_link_with_a_query_and_fallbacks(self):
        path = os.path.join(TMP, "dstarlinks.conf")
        with open(path, "w") as fh:
            fh.write("[DSTAR]\nK8WGR|K8WGR BL|https://www.dstarusers.org/viewrepeater.php?system=K8WGR\n"
                     "REF001 C|REF001CL|https://ref001.dstargateway.org\nX|XLX237AL\n")
        items = lh.fav_items(path)
        self.assertEqual(items[0]["urls"], ["https://www.dstarusers.org/viewrepeater.php?system=K8WGR"])
        feed = lh.DstarFeed("dstar", dict(lh.DEFAULT_NETWORKS["dstar"]))
        got = [feed.candidates(k[0], v, {}) for k, v in lh.DstarFeed.watch_list(items)]
        self.assertEqual(got, [["https://dstarusers.org/viewrepeater.php?system=K8WGR"],
                               ["https://ref001.dstargateway.org", "http://ref001.dstargateway.org",
                                "https://dstarusers.org/viewrepeater.php?system=REF001"], []])

    def test_dstarusers_is_read_at_most_every_two_minutes(self):
        url = "https://dstarusers.org/viewrepeater.php?system=K8WGR"
        page = ('<table><tr><td>Callsign</td><td>Time Heard</td><td>Reporting Node</td></tr>'
                '<tr><td>N8FAL</td><td>12/17/26 17:21:12 UTC</td><td>K8WGR B 440 MHz</td></tr></table>')
        calls = []

        def fake(u, *a):
            calls.append(u)
            if len(calls) == 2:
                raise OSError("down")
            return page
        feed, mem = lh.DstarFeed("dstar", dict(lh.DEFAULT_NETWORKS["dstar"])), {}
        with unittest.mock.patch.object(lh, "http_get_text", fake):
            self.assertEqual(feed.read(url, mem, self.NOW)[0]["call"], "N8FAL")
            self.assertEqual(feed.read(url, mem, self.NOW + 60)[0]["call"], "N8FAL")
            with self.assertRaises(OSError):
                feed.read(url, mem, self.NOW + 121)
            with self.assertRaises(ValueError):
                feed.read(url, mem, self.NOW + 200)
            self.assertEqual(feed.read(url, mem, self.NOW + 242)[0]["call"], "N8FAL")
        self.assertEqual(len(calls), 3)



FCS_PAGE = ("<h1><strong>USER ACTIV</strong></h1>(Version F.11.24) 2026-12-17 19:00:25</div>"
            "<table><tr><th>NR</th><th>TIME</th><th>DUR</th><th>FROM</th><th>RPTR</th><th>CALL</th><th>DG-ID</th></tr>"
            "<tr class='trow'><td>1</td><td>2026-12-17 19:00:20</td><td>0.0</td><td>FCS</td><td>FCS00290</td>"
            "<td>KE9AEK</td><td>90</td></tr>"
            "<tr><td>USER LASTHEARD</td></tr>"
            "<tr><th>NR</th><th>TIME</th><th>DUR</th><th>FROM</th><th>RPTR</th><th>CALL</th><th>DG-ID</th></tr>"
            "<tr><td>2</td><td>2026-12-17 18:59:00</td><td>4.0</td><td>FCS</td><td>FCS00290</td><td>K7RAN</td>"
            "<td>90</td></tr><tr><td>3</td><td>2026-12-17 18:40:00</td><td>2.0</td><td>FCS</td><td>FCS00237</td>"
            "<td>W8ABC</td><td>37</td></tr><tr><td>4</td><td>bad</td><td></td><td></td><td>FCS00290</td><td>X</td>"
            "<td></td></tr></table>")


class FcsCase(unittest.TestCase):
    NOW = utc(2026, 12, 17, 18, 0, 30)

    def test_room_numbers(self):
        self.assertEqual([lh.fcs_num(x) for x in ("900290", "FCS00290", "FCS002-90", "fcs 002 90", "00290")],
                         ["900290"] * 5)
        self.assertEqual([lh.fcs_num(x) for x in ("000000", "FCS00000", "FCS00200", "9002900", "x", "")], [""] * 6)
        self.assertEqual((lh.fcs_ref("900290"), lh.fcs_room("900290")), ("FCS002", "FCS00290"))
        self.assertEqual(lh.fcs_guess_url("900290"), "https://fcs002.xreflector.net")
        self.assertEqual(lh.fcs_guess_url("900105"), "http://fcs001.xreflector.net")
        self.assertEqual(lh.fcs_guess_url("909901"), "http://fcs099.xreflector.net")

    def test_activity_page(self):
        rows = lh.fcs_monitor(FCS_PAGE, self.NOW)
        self.assertEqual([(r["call"], r["mod"], r["live"], r["t"]) for r in rows],
                         [("KE9AEK", "FCS00290", True, utc(2026, 12, 17, 18, 0, 20)),
                          ("K7RAN", "FCS00290", False, utc(2026, 12, 17, 17, 59)),
                          ("W8ABC", "FCS00237", False, utc(2026, 12, 17, 17, 40))])
        noclock = FCS_PAGE.replace("(Version F.11.24) 2026-12-17 19:00:25", "")
        self.assertEqual(lh.fcs_monitor(noclock, self.NOW)[1]["t"], utc(2026, 12, 17, 17, 59))
        with self.assertRaises(ValueError):
            lh.fcs_monitor("<table><tr><th>x</th></tr></table>", self.NOW)
        r = lh.FcsFeed.board_row(("900290",), {"label": "America Link"}, rows)
        self.assertEqual((r["k"], r["tg"], r["ref"], r["call"], r["live"]),
                         ("fcs:900290", "900290", "FCS002", "KE9AEK", True))
        r = lh.FcsFeed.board_row(("900237",), {"label": "x"}, rows)
        self.assertEqual((r["call"], r["live"]), ("W8ABC", False))
        self.assertEqual(lh.FcsFeed.board_row(("900299",), {"label": "x"}, rows)["call"], "")

    def test_feed_tries_the_ycs_folder_and_shares_one_page(self):
        asked = []

        def fake(u, *a):
            asked.append(u)
            if not u.endswith("/ycs/_monitor.html"):
                raise OSError("404")
            return FCS_PAGE
        feed = lh.FcsFeed("fcs", dict(lh.DEFAULT_NETWORKS["fcs"]))
        with unittest.mock.patch.object(lh, "http_get_text", fake):
            self.assertEqual(len(feed.read("http://fcs004.example/", {}, self.NOW)), 3)
            feed.read("http://fcs004.example/", {}, self.NOW + 2)
        self.assertEqual(asked, ["http://fcs004.example/_monitor.html", "http://fcs004.example/ycs/_monitor.html"])
        self.assertIs(lh.FEED_CLASSES["fcs"], lh.FcsFeed)

    def test_filled_later_tuned_as_ysf(self):
        path = os.path.join(TMP, "fcsfavs.conf")
        with open(path, "w") as fh:
            fh.write("[FCS]\nnetwork_url=http://xreflector.net\nFCS002-90 America-Link|900290|"
                     "https://fcs002.xreflector.net\nFCS001-05 GB|900105|http://fcs001.xreflector.net\n"
                     "FCS001-02 Europe|900102|\nblank|000000\n")
        s = lh.default_settings()
        s["favs_filled"] = True
        with unittest.mock.patch.object(lh, "NC_CONF", path):
            self.assertTrue(lh.fill_favs_once(s))
            self.assertFalse(lh.fill_favs_once(s))
        n = s["networks"]
        self.assertEqual(s["favs_more"], ["FCS", "EchoLink"])
        self.assertNotIn("fcs", n)
        self.assertEqual([(f["num"], f["links"]) for f in n["fcs-fcs001"]["favs"]],
                         [("900105", ["http://fcs001.xreflector.net"]), ("900102", [])])
        self.assertEqual((n["fcs-fcs002"]["name"], n["fcs-fcs002"]["reflector"]), ("FCS002", "FCS002"))
        feed = lh.FcsFeed("fcs-fcs001", n["fcs-fcs001"])
        self.assertEqual([feed.candidates(k[0], v, {}) for k, v in feed.watched()],
                         [["http://fcs001.xreflector.net"], ["http://fcs001.xreflector.net"]])
        it = dict(lh.fav_full(n["fcs-fcs002"]["favs"][0]), nets=["fcs-fcs002"])
        self.assertEqual(lh.fav_body(it, None, {}),
                         ({"action": "dvs-tune", "mode": "YSF", "tg": "900290", "name": "FCS002-90 America-Link"}, ""))
        self.assertEqual(lh.check_fav({"mode": "FCS", "num": "FCS003-15"}, "x")["num"], "900315")


class YsfCase(unittest.TestCase):
    NOW = utc(2026, 12, 17, 17, 0, 30)

    def test_dg9vh_zone_from_the_header(self):
        page = lh.ysf_table(ysf_dg9vh([("2026-12-17 11:59:10", "W8&Oslash;AB", "ALL", "W8&Oslash;AB-HS", "transmitting"),
                                       ("2026-12-17 11:40:00", "KD8***", "ALL", "KD8***", "12")]), self.NOW)
        rows = lh.ysf_times(page, {}, self.NOW)
        self.assertEqual([(r["call"], r["live"], r["tzq"], r["via"]) for r in rows],
                         [("W80AB", True, False, "W80AB-HS"), ("KD8***", False, False, "KD8***")])
        self.assertEqual(rows[0]["t"], utc(2026, 12, 17, 16, 59, 10))
        self.assertEqual(rows[1]["t"], utc(2026, 12, 17, 16, 40))
        utcpage = lh.ysf_table(ysf_dg9vh([("2026-12-17 16:50:00", "N0CALL", "ALL", "GW", "3")], "UTC"), self.NOW)
        self.assertEqual(lh.ysf_times(utcpage, {}, self.NOW)[0]["t"], utc(2026, 12, 17, 16, 50))

    def test_pysf3_status_and_utc(self):
        page = lh.ysf_table(ysf_pysf([("TX/00", "IU5JAE", "IU5JAE-RPT", "2026-12-17 16:59:58.123"),
                                      ("TC/00", "IZ5IZW", "IZ5IZW", "2026-12-17 16:30:00.500")]), self.NOW)
        rows = lh.ysf_times(page, {}, self.NOW)
        self.assertEqual([(r["call"], r["live"], r["t"]) for r in rows],
                         [("IU5JAE", True, utc(2026, 12, 17, 16, 59, 58)), ("IZ5IZW", False, utc(2026, 12, 17, 16, 30))])

    def test_unknown_zone_learns_the_offset(self):
        page = lh.ysf_table(ysf_dg9vh([("2026-12-17 12:00:10", "K8AA", "ALL", "GW", "transmitting")], "Local"),
                            self.NOW)
        self.assertIsNone(page["zone"])
        mem = {}
        rows = lh.ysf_times(page, mem, self.NOW)
        self.assertEqual(mem["off"], -5 * 3600)
        self.assertEqual((rows[0]["tzq"], rows[0]["live"]), (False, True))
        page = lh.ysf_table(ysf_dg9vh([("2026-12-17 12:00:10", "K8AA", "ALL", "GW", "5")], "Local"), self.NOW)
        rows = lh.ysf_times(page, {}, self.NOW)
        self.assertEqual((rows[0]["tzq"], rows[0]["clock"]), (True, "2026-12-17 12:00:10"))

    def test_no_table_and_only_the_empty_tx_table(self):
        self.assertIsNone(lh.ysf_table("<html><table><tr><th>Reporting Time (UTC)</th><th>Callsign</th></tr></table>"))
        page = lh.ysf_table(ysf_dg9vh([]))
        self.assertEqual(page["rows"], [])

    def test_favorites_keep_the_address(self):
        path = os.path.join(TMP, "ysffavs.conf")
        with open(path, "w") as fh:
            fh.write(YSF_FAVS)
        items = [i for i in lh.fav_items(path) if i["mode"] == "YSF"]
        self.assertEqual([(i["num"], i.get("ref", ""), i.get("url", ""), i["label"]) for i in items],
                         [("98.30.116.247:42002", "40557", "http://127.0.0.1:1", "40557 US-Ohio-Link"),
                          ("217.160.209.125:42012", "00112", "", "00112 US-AMERICA"),
                          ("US-AMERICA", "", "", "America Link")])
        w = lh.YsfFeed.watch_list(lh.fav_items(path))
        feed = lh.YsfFeed("ysf", dict(lh.DEFAULT_NETWORKS["ysf"]))
        self.assertEqual([feed.base_url(k[0], v, {}) for k, v in w],
                         ["http://127.0.0.1:1", "http://217.160.209.125", ""])
        self.assertEqual(lh.ysf_guess_url("[2001:db8::1]:42000"), "http://[2001:db8::1]")
        self.assertEqual(lh.ysf_guess_url("bad host:42000"), "")
        self.assertEqual(offer_nets(items[0], lh.default_settings()), ["ysf"])
        body, err = lh.fav_body(items[0], None, {})
        self.assertEqual((body["action"], body["tg"], err), ("dvs-tune", "98.30.116.247:42002", ""))
        self.assertIs(lh.FEED_CLASSES["ysf"], lh.YsfFeed)

    def test_board_row(self):
        got = [{"call": "W80AB", "mod": "", "t": 50, "tzq": False, "clock": "", "via": "GW", "live": True}]
        r = lh.YsfFeed.board_row(("98.30.116.247:42002",), {"label": "40557 US-Ohio-Link", "ref": "40557"}, got)
        self.assertEqual((r["k"], r["tg"], r["ref"], r["tgname"], r["call"], r["live"]),
                         ("ysf:98.30.116.247:42002", "98.30.116.247:42002", "40557", "98.30.116.247:42002", "W80AB", True))
        e = lh.YsfFeed.board_row(("US-AMERICA",), {"label": "America Link"}, None, "No dashboard address in the favorite")
        self.assertEqual((e["call"], e["t"], e["tgname"], e["err"]), ("", 0, "", "No dashboard address in the favorite"))

    def test_feed_builds_the_board(self):
        html = {"page": ysf_dg9vh([("2026-12-17 11:59:10", "W8&Oslash;AB", "ALL", "GW", "transmitting")])}

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                b = html["page"].encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *a):
                pass
        srv = socketserver.TCPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        path = os.path.join(TMP, "ysffeed.conf")
        with open(path, "w") as fh:
            fh.write(YSF_FAVS.replace("http://127.0.0.1:1", "http://127.0.0.1:%d" % srv.server_address[1])
                     .replace("217.160.209.125:42012|", "x.invalid:42012|"))
        lh.HUB.settings = lh.default_settings()
        lh.HUB.boards.clear()
        clock = [self.NOW]
        feed = lh.YsfFeed("ysf", dict(lh.DEFAULT_NETWORKS["ysf"], favs=own_favs(path, "YSF")))
        feed.stopping.wait = lambda s=None: (clock.__setitem__(0, clock[0] + (30 if s and s >= 10 else 0)),
                                             time.sleep(0.05))[1]
        with unittest.mock.patch.object(lh, "NC_CONF", os.path.join(TMP, "no-nc.conf")), \
                unittest.mock.patch.object(lh, "http_get_text", side_effect=lambda url, *a, **k: (
                    html["page"] if "127.0.0.1" in url else (_ for _ in ()).throw(OSError("unreachable")))), \
                unittest.mock.patch.object(lh.time, "time", side_effect=lambda: clock[0]):
            feed.start()
            try:
                self.assertTrue(wait_for(lambda: len(lh.HUB.boards.get("ysf", [])) == 3 and
                                         not any(r.get("wait") for r in lh.HUB.boards["ysf"])))
                first = lh.HUB.boards["ysf"]
                html["page"] = ysf_dg9vh([("2026-12-17 12:00:40", "W8&Oslash;AB", "ALL", "GW", "31")])
                self.assertTrue(wait_for(lambda: not lh.HUB.boards["ysf"][0]["live"]))
            finally:
                feed.stop()
                feed.join(5)
        self.assertEqual([(r["ref"], r["call"], r["live"]) for r in first],
                         [("40557", "W80AB", True), ("00112", "", False), ("", "", False)])
        self.assertTrue(first[1]["err"].startswith("Dashboard:"))
        self.assertEqual(first[2]["err"], "No dashboard address in the favorite")
        self.assertEqual(lh.HUB.boards["ysf"][0]["call"], "W80AB")
        self.assertEqual(lh.HUB.status["ysf"]["state"], "live")


class NetworkCapCase(unittest.TestCase):
    def auto_nets(self, s, count):
        for i in range(count):
            nd = dict(lh.DEFAULT_NETWORKS["hamsunited"], name="DMR %d" % i, auto=True, nc_group="g%d" % i)
            s["networks"]["dmr-g%d" % i] = nd
        return s

    def test_built_ins_and_seventeen_dmr_networks_save(self):
        cur = self.auto_nets(lh.default_settings(), 17)
        self.assertEqual(len(cur["networks"]), 28)
        new = lh._deepcopy(cur)
        out = lh.check_settings(new, cur)
        self.assertEqual(len(out["networks"]), 28)

    def test_over_the_cap_is_refused_with_the_count(self):
        cur = lh.default_settings()
        new = self.auto_nets(lh._deepcopy(cur), lh.MAX_NETWORKS)
        with self.assertRaises(lh.SettingsError) as e:
            lh.check_settings(new, cur)
        self.assertIn("at most %d networks (%d given)" % (lh.MAX_NETWORKS, lh.MAX_NETWORKS + 11), str(e.exception))

    def test_load_trims_the_last_auto_networks(self):
        s = self.auto_nets(lh.default_settings(), lh.MAX_NETWORKS)
        s["networks"]["mine"] = dict(lh.DEFAULT_NETWORKS["hamsunited"], name="Mine")
        lh.write_settings(s)
        got = lh.load_settings()
        self.assertEqual(len(got["networks"]), lh.MAX_NETWORKS)
        self.assertIn("mine", got["networks"])
        for nid in lh.DEFAULT_NETWORKS:
            self.assertIn(nid, got["networks"])
        self.assertEqual(sum(1 for n in got["networks"] if n.startswith("dmr-g")),
                         lh.MAX_NETWORKS - len(lh.DEFAULT_NETWORKS) - 1)
        lh.check_settings(lh._deepcopy(got), got)


class FavFileRules(unittest.TestCase):
    TEXT = ("[DMR]\nOhio|31665\n; Off|3139\n[STFU]|x\nWorld|91\n[DMR_SERVERS]\nTGIF Two|pw|tgif.example\n"
            "[DMR_TGIF_TWO]\nHams|31339\n")

    def write(self, name):
        path = os.path.join(TMP, name)
        with open(path, "w") as f:
            f.write(self.TEXT)
        return path

    def nums(self, items):
        return sorted((it["mode"], it["num"]) for it in items)

    def test_node_controller_file_follows_node_controller(self):
        nc = self.write("rules_nc.conf")
        with unittest.mock.patch.object(lh, "NC_CONF", nc):
            fav = lh.read_nc_favorites(nc)
            items = lh.fav_items(nc)
        self.assertEqual(fav["lists"]["DMR"], ["31665", "3139"])
        self.assertEqual(fav["lists"]["STFU"], ["91"])
        self.assertEqual(self.nums(items), [("DMR", "31339"), ("DMR", "3139"), ("DMR", "31665"), ("STFU", "91")])


class FillOnceCase(unittest.TestCase):
    NC = ("[YSF]\nYSF US TOADS|55295|ysf.toads.site\nOhio Link|40557\n"
          "[M17]\nDXLINK|M17-177|A|k2hzem17.duckdns.org|https://k2hzem17.duckdns.org\n"
          "DXLINK B|M17-177|B|k2hzem17.duckdns.org|https://k2hzem17.duckdns.org\n"
          "[XLX]\nRef 30|REF030 CL\n"
          "[STFU]\nOhio|3139\n[DMR]\nLocal|9\n"
          "[DMR_SERVERS]\nTGIF|pw|tgif.network:62031|\n[DMR_TGIF]\nHams|31665\n")

    def setUp(self):
        self.nc = os.path.join(TMP, "fillonce-nc.conf")
        with open(self.nc, "w") as fh:
            fh.write(self.NC)
        for name, path in (("NC_CONF", self.nc), ("M17_HOSTS", os.path.join(TMP, "no-hosts.json"))):
            pt = unittest.mock.patch.object(lh, name, path)
            pt.start()
            self.addCleanup(pt.stop)
        self.s = lh.default_settings()

    def test_check_net_favs(self):
        got = lh.check_net_favs([{"mode": "YSF", "num": "40557", "label": " Ohio ", "links": "ysf.ke8o.net, https://b.example.org"},
                                 {"mode": "M17", "num": "M17-177", "module": "a"},
                                 {"mode": "YSF", "num": "40557"}], "YSF")
        self.assertEqual(got, [{"mode": "YSF", "num": "40557", "module": "", "net": "", "label": "Ohio",
                                "links": ["http://ysf.ke8o.net", "https://b.example.org"]},
                               {"mode": "M17", "num": "M17-177", "module": "A", "net": "", "label": "M17-177 A", "links": []}])
        self.assertEqual(lh.check_net_favs(None, "x"), [])
        for bad in ([{"mode": "NOPE", "num": "1"}], [{"mode": "YSF", "num": ""}], [{"mode": "M17", "num": "M17-1", "module": "12"}],
                    [{"mode": "YSF", "num": "1", "links": "javascript:alert(1)"}],
                    [{"mode": "YSF", "num": "1", "links": ["a%d.example.org" % i for i in range(lh.FAV_LINKS_MAX + 1)]}],
                    "x", [{"mode": "YSF", "num": str(i)} for i in range(lh.NET_FAV_MAX + 1)]):
            with self.assertRaises(lh.SettingsError):
                lh.check_net_favs(bad, "x")
        nd = lh.check_network("tgif", {"favs": [{"mode": "DMR", "num": "31665", "net": "TGIF"}]}, self.s["networks"]["tgif"])
        self.assertEqual(nd["favs"][0]["label"], "31665")

    def test_fill_once_makes_reflector_entries(self):
        self.s["lh_from"] = {"YSF|40557|": "http://ysf.ke8o.net"}
        self.assertTrue(lh.fill_favs_once(self.s))
        nets = self.s["networks"]
        refs = {nid: (nd["type"], nd["reflector"], [(f["num"], f["module"]) for f in nd["favs"]])
                for nid, nd in nets.items() if nd.get("reflector")}
        self.assertEqual(sorted(refs.values()), [
            ("dstar", "REF030", [("REF030 CL", "")]),
            ("m17", "M17-177", [("M17-177", "A"), ("M17-177", "B")]),
            ("ysf", "40557", [("40557", "")]), ("ysf", "55295", [("55295", "")])])
        for gone in ("ysf", "m17", "dstar"):
            self.assertNotIn(gone, nets)
            self.assertIn(gone, self.s["dropped"])
        self.assertIn("p25", nets)
        ohio = [nd for nd in nets.values() if nd.get("reflector") == "40557"][0]
        self.assertEqual(ohio["favs"][0]["links"], ["http://ysf.ke8o.net"])
        self.assertEqual(ohio["name"], "Ohio Link")
        m17 = [nd for nd in nets.values() if nd.get("reflector") == "M17-177"][0]
        self.assertEqual(m17["favs"][0]["links"], ["https://k2hzem17.duckdns.org"])
        self.assertEqual([(f["num"], f["net"]) for f in nets["tgif"]["favs"]], [("31665", "TGIF")])
        self.assertEqual([f["num"] for f in nets["brandmeister"]["favs"]], ["3139"])
        self.assertNotIn("lh_from", self.s)
        self.assertTrue(self.s["favs_filled"])
        self.assertTrue(all(x in nets or x == "" for x in self.s["slots"]))
        self.assertFalse(lh.fill_favs_once(self.s))
        out = lh.check_settings(lh._deepcopy(self.s), self.s)
        self.assertEqual(out["dropped"], self.s["dropped"])
        self.assertEqual(len(out["networks"]), len(nets))
        lh.write_settings(out)
        try:
            got = lh.load_settings()
        finally:
            os.remove(lh.CONF_PATH)
        self.assertEqual(set(got["networks"]), set(nets))
        self.assertEqual(got["slots"][:3], ["aslfav", "brandmeister", "tgif"])
        self.assertEqual(got["networks"][got["slots"][3]]["type"], "ysf")
        self.assertTrue(got["favs_filled"])

    def test_offer_marks_the_general_dmr_list(self):
        fav = lh.read_nc_favorites(self.nc)
        items = lh.fav_items(self.nc)
        offer = lh.nc_offer("tgif", self.s["networks"]["tgif"], items, fav)
        self.assertEqual([(f["num"], f["net"], f.get("general", False)) for f in offer],
                         [("9", "TGIF", True), ("31665", "TGIF", False)])
        self.assertEqual([f["num"] for f in lh.nc_offer("ysf", self.s["networks"]["ysf"], items, fav)], ["55295", "40557"])

    def test_feeds_and_snapshot_use_each_list(self):
        lh.fill_favs_once(self.s)
        snap = lh.fav_snapshot(self.s)
        by = {(i["mode"], i["num"], i["module"]): i for i in snap["items"]}
        self.assertEqual(by[("STFU", "3139", "")]["nets"], ["brandmeister"])
        self.assertEqual(snap["tuner"], "Node Controller")
        nid = by[("YSF", "40557", "")]["nets"][0]
        feed = lh.YsfFeed(nid, self.s["networks"][nid])
        self.assertEqual([k[0] for k, _ in feed.watched()], ["40557"])
        self.s["networks"][nid]["enabled"] = False
        self.assertNotIn(("YSF", "40557", ""), {(i["mode"], i["num"], i["module"]) for i in lh.fav_snapshot(self.s)["items"]})

    def test_auto_links_read_each_host_file_once_and_are_cached(self):
        lh._AUTO_LINKS.clear()
        nets = {"ysf-a": dict(lh.DEFAULT_NETWORKS["ysf"], reflector="1", favs=[
            {"mode": "YSF", "num": str(n), "module": "", "net": "", "label": "x", "links": []} for n in range(1, 30)] + [
            {"mode": "YSF", "num": "99", "module": "", "net": "", "label": "y", "links": ["http://own.example.org"]}])}
        calls = []
        real = lh.ysf_hosts
        with unittest.mock.patch.object(lh, "ysf_hosts", side_effect=lambda *a: calls.append(1) or real(*a)):
            first = lh.auto_links(nets, now=100)
            self.assertEqual(len(calls), 1)
            self.assertEqual(lh.auto_links(nets, now=200), first)
            self.assertEqual(len(calls), 1)
            lh.auto_links(nets, now=100 + lh.AUTO_LINK_SEC + 1)
            self.assertEqual(len(calls), 2)
        self.assertEqual(len(first["ysf-a"]), 30)
        self.assertEqual(first["ysf-a"][-1], "")
        self.assertNotIn("tgif", lh.auto_links(self.s["networks"], now=100))

    def test_favorite_tgs_pass_the_filter(self):
        lh.HUB.settings = lh._deepcopy(self.s)
        nd = lh.HUB.settings["networks"]["tgif"]
        nd["tgs"] = "91"
        nd["all_tgs"] = False
        nd["favs"] = [{"mode": "DMR", "num": "31665", "module": "", "net": "TGIF", "label": "Hams", "links": []}]
        self.assertTrue(lh.HUB._passes("tgif", {"tg": "31665", "call": "W8A"}))
        self.assertFalse(lh.HUB._passes("tgif", {"tg": "91", "call": "W8A"}))
        self.assertFalse(lh.HUB._passes("tgif", {"tg": "3100", "call": "W8A"}))
        nd["favs"] = []
        self.assertFalse(lh.HUB._passes("tgif", {"tg": "31665", "call": "W8A"}))
        self.assertTrue(lh.HUB._passes("m17", {"tg": "M17-XYZ", "call": "W8A"}))


class YsfHostsCase(unittest.TestCase):
    TEXT = ("# Last Update: 2026-12-17\n"
            "55295;US TOADS;Toads;44.1.2.3;42000;004;http://ysf.toads.site/\n"
            "40557;US-Ohio-Link;Ohio;98.30.116.247;42002;010;https://ysf.ke8o.net\n"
            "00001;No link;x;1.2.3.4;42000;001;\n"
            "00002;Bad link;x;1.2.3.5;42000;001;javascript:alert(1)\n"
            "junk line\n")

    def setUp(self):
        self.path = os.path.join(TMP, "YSFHosts.txt")
        with open(self.path, "w") as fh:
            fh.write(self.TEXT)
        pt = unittest.mock.patch.object(lh, "YSF_HOSTS", (os.path.join(TMP, "no-ysf.txt"), self.path))
        pt.start()
        self.addCleanup(pt.stop)
        gi = unittest.mock.patch.dict(lh.GW_INI, {"YSF": (os.path.join(TMP, "no-gw.ini"), TMP),
                                                  "P25": (os.path.join(TMP, "no-p25.ini"), TMP)})
        gi.start()
        self.addCleanup(gi.stop)

    def test_gateway_ini_names_the_files(self):
        ysf = "[General]\nHosts=/etc/nope.txt\n[YSF Network]\nHosts=MyHosts.txt\n[FCS Network]\nRooms=FCSRooms.txt\n"
        self.assertEqual(lh.gw_ini_hosts("YSF", ysf), (os.path.join(TMP, "MyHosts.txt"), ""))
        p25 = "[Network]\nHostsFile1=/var/lib/mmdvm/P25Hosts.txt\nHostsFile2='Private.txt'\n"
        self.assertEqual(lh.gw_ini_hosts("P25", p25), ("/var/lib/mmdvm/P25Hosts.txt", os.path.join(TMP, "Private.txt")))
        self.assertEqual(lh.gw_ini_hosts("P25", "[Network]\nHosts=Old.txt\n"), (os.path.join(TMP, "Old.txt"), ""))
        ini = os.path.join(TMP, "gw-p25.ini")
        with open(ini, "w") as fh:
            fh.write("[Network]\nHostsFile1=Main.txt\nHostsFile2=/x/Private.txt\n")
        with unittest.mock.patch.dict(lh.GW_INI, {"P25": (ini, TMP)}):
            self.assertEqual(lh.hosts_files("P25", ("/var/lib/mmdvm/P25Hosts.txt",)),
                             ["/x/Private.txt", os.path.join(TMP, "Main.txt"), "/var/lib/mmdvm/P25Hosts.txt"])
        self.assertEqual(lh.hosts_files("P25", ("/a/P25Hosts.txt", "/b/P25Hosts.txt")),
                         [os.path.join(TMP, "P25Hosts.txt"), "/a/P25Hosts.txt", "/b/P25Hosts.txt"])

    def test_ysf_file_named_in_the_ini_is_used(self):
        other = os.path.join(TMP, "IniHosts.txt")
        with open(other, "w") as fh:
            fh.write("55295;US TOADS;x;44.1.2.3;42000;004;https://from.ini.example/\n")
        ini = os.path.join(TMP, "gw-ysf.ini")
        with open(ini, "w") as fh:
            fh.write("[YSF Network]\nHosts=IniHosts.txt\n")
        with unittest.mock.patch.dict(lh.GW_INI, {"YSF": (ini, TMP)}):
            self.assertEqual(lh.ysf_dash("55295", "", lh.ysf_hosts()), "https://from.ini.example/")

    def test_parse(self):
        m = lh.ysf_hosts_parse(self.TEXT)
        self.assertEqual(m["55295"], "http://ysf.toads.site/")
        self.assertEqual(m["98.30.116.247:42002"], "https://ysf.ke8o.net")
        self.assertNotIn("00001", m)
        self.assertNotIn("00002", m)

    def test_dashboard_found_by_number_address_or_name(self):
        hosts = lh.ysf_hosts()
        self.assertEqual(lh.ysf_dash("55295", "", hosts), "http://ysf.toads.site/")
        self.assertEqual(lh.ysf_dash("98.30.116.247:42002", "", hosts), "https://ysf.ke8o.net")
        self.assertEqual(lh.ysf_dash("9.9.9.9:42000", "40557", hosts), "https://ysf.ke8o.net")
        self.assertEqual(lh.ysf_dash("9.9.9.9:42000", "", hosts), "http://9.9.9.9")
        self.assertEqual(lh.ysf_dash("12345", "", hosts), "")
        feed = lh.YsfFeed("ysf", dict(lh.DEFAULT_NETWORKS["ysf"]))
        self.assertEqual(feed.base_url("55295", {"url": "", "ref": ""}, feed.hosts()), "http://ysf.toads.site/")
        self.assertEqual(feed.base_url("55295", {"url": "http://own.example.org", "ref": ""}, feed.hosts()),
                         "http://own.example.org")
        self.assertEqual(lh.fav_auto_from({"mode": "YSF", "num": "55295", "ref": ""}), "http://ysf.toads.site/")
        self.assertEqual(lh.fav_auto_from({"mode": "YSF", "num": "55295", "ref": "", "url": "http://own.example.org"}),
                         "http://own.example.org")
        for bad in ("javascript:alert(1)", "ftp://x.example", "own.example.org", "http://a b", "http://"):
            self.assertEqual(lh.fav_auto_from({"mode": "YSF", "num": "55295", "ref": "", "url": bad}),
                             "http://ysf.toads.site/", bad)
            self.assertEqual(lh.fav_auto_from({"mode": "YSF", "num": "12345", "ref": "", "url": bad}), "", bad)


class MoreReflectors(unittest.TestCase):
    def test_every_board_takes_more_reflectors(self):
        sl = lh.split_list
        ysf = lh.YsfFeed.watch_list([{"mode": "YSF", "num": "55295", "label": "Toads"}],
                                    sl("55295, 40557, bad/x, 98.30.116.247:42002"))
        self.assertEqual([(k, bool(w.get("extra"))) for k, w in ysf],
                         [(("55295",), False), (("40557",), True), (("98.30.116.247:42002",), True)])
        ds = lh.DstarFeed.watch_list([{"mode": "DSTAR", "num": "REF001CL", "label": "R1"}],
                                     sl("REF001/C, ref001 b, DCS001A, XLX020, foo, REF001/12"))
        self.assertEqual([k for k, _ in ds], [("REF001", "C", "REF001CL"), ("REF001", "B", "REF001BL"),
                                             ("DCS001", "A", "DCS001AL"), ("XLX020", "@ALL", "XLX020")])
        self.assertEqual([w["label"] for _, w in ds[1:]], ["REF001 B", "DCS001 A", "XLX020"])
        for cls in (lh.P25Feed, lh.NxdnFeed):
            w = cls.watch_list([{"mode": cls.MODE, "num": "10200", "label": "N"}], sl("10200, 031665, 0, abc, 123456789"))
            self.assertEqual([(k, bool(i.get("extra"))) for k, i in w], [(("10200",), False), (("31665",), True)])
        self.assertEqual(len(lh.YsfFeed.watch_list([], [str(n) for n in range(1, 40)])), lh.M17_MAX_WATCH)

    def test_feed_watches_only_its_favorites(self):
        for cls, nid, typed in ((lh.YsfFeed, "ysf", "40557"), (lh.DstarFeed, "dstar", "REF001/C"), (lh.P25Feed, "p25", "31665"),
                                (lh.NxdnFeed, "nxdn", "65000"), (lh.M17Feed, "m17", "M17-020")):
            feed = cls(nid, dict(lh.DEFAULT_NETWORKS[nid], tgs=typed))
            self.assertEqual(feed.watched(), [], nid)
            self.assertIn("add some on its card in Settings", cls.EMPTY)

    def test_settings_cards_have_no_extra_fields(self):
        page = lh.PAGE
        for t in ("m17", "ysf", "dstar", "p25", "nxdn"):
            self.assertIn(" %s:['tgs']," % t, page)
        for gone in ("refMore", "REF_POLL", "'webview'", "'page_url'", "'calls'", "'reload'", "data-f=\"all_tgs\"",
                     "function openPick", "function webOf", "soloweb", "'pick'"):
            self.assertNotIn(gone, page)


class BoardCycle(unittest.TestCase):
    def cycle(self, poll):
        lh.HUB.settings = lh.default_settings()
        clock = [1000.0]
        waits = []

        class Stop:
            def is_set(self):
                return len(waits) >= 3

            def wait(self, t):
                waits.append(round(t, 3))
                clock[0] += t
                return len(waits) >= 3

        def read(url, mem, now):
            clock[0] += 5
            return {}

        feed = lh.M17Feed("m17", {"type": "m17", "poll": str(poll), "tgs": ""})
        feed.stopping = Stop()
        feed.watched = lambda: [((r, "@ALL"), {"label": r, "url": "https://%s.invalid/" % r.lower()}) for r in ("A", "B", "C")]
        feed.read = read
        feed.publish = lambda *a: None
        with unittest.mock.patch.object(lh.time, "monotonic", lambda: clock[0]), \
                unittest.mock.patch.object(lh.HUB, "set_board"):
            feed.run()
        return waits, lh.HUB.status["m17"]["msg"]

    def test_gap_only_between_reflectors_and_wait_counts_the_cycle(self):
        waits, msg = self.cycle(30)
        self.assertEqual(waits, [lh.M17_GAP, lh.M17_GAP, 30 - (15 + 2 * lh.M17_GAP)])
        self.assertEqual(msg, "Watching 3 reflectors (every 30s)")

    def test_status_says_the_real_cycle_when_it_runs_long(self):
        waits, msg = self.cycle(10)
        self.assertEqual(waits[-1], 1.0)
        self.assertEqual(msg, "Watching 3 reflectors (every %ds)" % round(15 + 2 * lh.M17_GAP))


class BoardEarlyCase(unittest.TestCase):
    def test_every_favorite_shows_before_the_dashboards_answer(self):
        path = os.path.join(TMP, "ysfearly.conf")
        with open(path, "w") as fh:
            fh.write("[YSF]\nYSF Parrot|nlparrot204z.ddns.net:42002|ysf.kr1p.org\n"
                     "YSF US TOADS|55295|ysf.toads.site\nOhio Link|40557\n")
        lh.HUB.settings = lh.default_settings()
        lh.HUB.boards.clear()
        lh.HUB.status.pop("ysf", None)
        gate, seen = threading.Event(), []
        feed = lh.YsfFeed("ysf", dict(lh.DEFAULT_NETWORKS["ysf"], favs=own_favs(path, "YSF")))
        feed.stopping.wait = lambda s=None: time.sleep(0.02)

        def slow(url, *a, **k):
            seen.append(url)
            gate.wait(5)
            raise OSError("unreachable")
        with unittest.mock.patch.object(lh, "NC_CONF", os.path.join(TMP, "no-nc.conf")), \
                unittest.mock.patch.object(lh, "http_get_text", side_effect=slow):
            feed.start()
            try:
                self.assertTrue(wait_for(lambda: len(lh.HUB.boards.get("ysf", [])) == 3))
                early = lh.HUB.boards["ysf"]
                state = lh.HUB.status["ysf"]["state"]
                self.assertTrue(wait_for(lambda: seen))
            finally:
                gate.set()
                feed.stop()
                feed.join(5)
        self.assertEqual([r["name"] for r in early], ["YSF Parrot", "YSF US TOADS", "Ohio Link"])
        self.assertTrue(all(r.get("wait") and not r["call"] for r in early))
        self.assertEqual(state, "connecting")
        self.assertEqual(seen[0], "http://ysf.kr1p.org")

    def test_a_bare_dashboard_host_is_read_as_http(self):
        self.assertEqual(lh.fav_dash_url("ysf.kr1p.org"), "http://ysf.kr1p.org")
        self.assertEqual(lh.fav_dash_url("ysf.example.net:8080/"), "http://ysf.example.net:8080")
        self.assertEqual(lh.fav_dash_url("https://ycs235.com"), "https://ycs235.com")
        for bad in ("", "nodots", "bad host.org", "-x.org", "x.org:abc", "javascript:alert(1)"):
            self.assertEqual(lh.fav_dash_url(bad), "", bad)


def fdmr_classic(rows, active=()):
    chips = "".join('<span class="badge"><table><tr><td rowspan="2">%s |</td><td>%s</td></tr>'
                    '<tr><td class="text-xs">TG %s</td></tr></table></span>' % a for a in active)
    body = "".join('<tr><td>%s</td><td>%s</td><td><img src="/flags/x.png">&nbsp;<b><a href=x>%s</a></b>&nbsp;'
                   '<span class="badge">%s</span></td><td><b>%s</b></td><td><a href=""><b>%s</b></a></td>'
                   '<td>%s</td><td>%s</td></tr>' % r for r in rows)
    return ('i<div class="row"><h3>2</h3></div><div class="card">%s</div><table><thead><tr><th id="lh_date"></th>'
            '<th>TX</th></tr></thead><tbody>%s</tbody></table>' % (chips, body))


def fdmr_cquk(rows, active=()):
    qso = " ".join("[ O : %s >> TG %s ]" % a for a in active)
    body = "".join("<tr><td>%s</td><td>%s</td><td>%s (%s)</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
                   "<td>OBP-X</td></tr>" % r for r in rows)
    return ('i<fieldset><table><tr><th>Active QSO\'s</th></tr><tr><td>%s</td></tr></table><table><tr><th>Date</th>'
            '<th>Time</th><th>Callsign (DMR-Id)</th><th>Name</th><th>TG#</th><th>TG Name</th><th>TX (s)</th>'
            '<th>System</th></tr>%s</table></fieldset>' % (qso, body))


def fdmr_new_rows(rows):
    return "4" + "".join('<tr class="lh-row"><td class="lh-date-cell">%s</td><td>%s</td><td><div><img src="f.png">'
                         '<a class="lh-callsign">%s</a><span class="badge">%s</span></div></td><td><strong>%s</strong>'
                         '</td><td><a href=""><strong>%s</strong></a></td><td><div><img src="f.png"><strong>%s'
                         '</strong></div></td><td>%s</td><td><img alt="DMR"></td><td>31051</td></tr>' % r for r in rows)


def fdmr_new_active(active):
    return "3" + "".join('<div><table><tbody><tr><td rowspan="2">%s |</td><td>%s</td></tr><tr>'
                         '<td>TG %s</td></tr></tbody></table></div>' % a for a in active)


class FakeFdmr(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self):
        self.asked = []
        self.out = __import__("queue").Queue()
        super().__init__(("127.0.0.1", 0), FdmrHandler)


class FdmrHandler(SIOHandler):
    def handle(self):
        key = ""
        first = self.rfile.readline().decode()
        while True:
            line = self.rfile.readline().decode().strip()
            if not line:
                break
            if line.lower().startswith("sec-websocket-key:"):
                key = line.split(":", 1)[1].strip()
        acc = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        self.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                          "Sec-WebSocket-Accept: %s\r\n\r\n" % acc).encode())
        op, text = self.read_frame()
        self.server.asked.append((first.split()[1], text))
        self.wfile.write(ws_frame("vVer 1.6.6"))
        while True:
            msg = self.server.out.get()
            if msg is None:
                return
            self.wfile.write(msg if isinstance(msg, bytes) else ws_frame(msg))


def site_clock(off_h, ago=0):
    d = lh._dt.datetime.now(lh._dt.timezone.utc) + lh._dt.timedelta(hours=off_h, seconds=-ago)
    return d.strftime("%Y-%m-%d"), d.strftime("%H:%M:%S")


class FdmrCase(unittest.TestCase):
    def test_rows_in_all_three_layouts(self):
        d, t = "2026-12-17", "10:52:22"
        for html in (fdmr_classic([(d, t, "K2HZE", "3136665", "Tom", "31777", "DX-LINK", "3")])[1:],
                     fdmr_cquk([(d, t, "K2HZE", "3136665", "Tom", "31777", "DX-LINK", "3")])[1:],
                     fdmr_new_rows([(d, t, "K2HZE", "3136665", "Tom", "31777", "DX-LINK", "3")])[1:]):
            rows = lh.fdmr_rows(lh.fdmr_parse(html)[0])
            self.assertEqual(len(rows), 1, html)
            r = rows[0]
            self.assertEqual((r["call"], r["id"], r["name"], r["tg"], r["tgname"], r["dur"]),
                             ("K2HZE", 3136665, "Tom", "31777", "DX-LINK", 3))
            self.assertEqual(r["naive"], lh._dt.datetime(2026, 12, 17, 10, 52, 22))

    def test_id_only_data_and_junk_rows(self):
        cells = [["2026-12-17", "05:32:39", "9998", "", "3189", "SKYWARN USA", "38"],
                 ["2026-12-17", "05:32:39", "N0CALL 1", "x", "91", "WW", "DATA"],
                 ["Date", "Time", "Callsign", "Name", "TG#", "TG Name", "TX"],
                 ["2026-12-17", "5:32", "N0CALL", "x", "91", "WW", "3"],
                 ["2026-12-17", "05:32:39", "N0CALL", "x", "none", "WW", "3"]]
        rows = lh.fdmr_rows(cells)
        self.assertEqual([(r["call"], r["id"], r["tg"]) for r in rows], [("9998", 9998, "3189")])

    def test_active_chips(self):
        text = lh.fdmr_parse(fdmr_classic([], [("RX", "KN4UVP", "31959"), ("TX", "W1AW", "91")]))[1]
        self.assertEqual(lh.fdmr_active(text), {"KN4UVP": "31959"})
        text = lh.fdmr_parse(fdmr_cquk([], [("JQ3AAL", "23426"), ("KE4KMD", "47502")]))[1]
        self.assertEqual(lh.fdmr_active(text), {"JQ3AAL": "23426", "KE4KMD": "47502"})
        text = lh.fdmr_parse(fdmr_new_active([("RX", "9998", "47502")]))[1]
        self.assertEqual(lh.fdmr_active(text), {"9998": "47502"})

    def test_websocket_addresses(self):
        u = lambda **k: lh.fdmr_ws_urls(k)
        self.assertEqual(u(url="http://3103.amcomm.network/"),
                         ["ws://3103.amcomm.network:9000/", "ws://3103.amcomm.network/wss/"])
        self.assertEqual(u(url="https://dmr.freestar.network/dashboard"),
                         ["wss://dmr.freestar.network/wss/", "wss://dmr.freestar.network:9000/"])
        self.assertEqual(u(url="http://example.org:9100/x"), ["ws://example.org:9100/"])
        self.assertEqual(u(url="https://dmr.cq-uk.uk/"), ["wss://dmr.cq-uk.uk/wss/", "wss://dmr.cq-uk.uk:9000/"])
        self.assertEqual(u(url="", page_url="https://dmr.cq-uk.uk/"), [])
        self.assertEqual(u(url=""), [])

    def test_type_and_settings(self):
        self.assertIs(lh.FEED_CLASSES["fdmr"], lh.FdmrFeed)
        out = lh.check_network("amcomm", {"type": "fdmr", "url": "http://3103.amcomm.network/", "tz": ""}, {})
        self.assertEqual(out["type"], "fdmr")
        self.assertIn("fdmr:'FDMR-Monitor dashboard, live'", lh.PAGE)
        self.assertIn(" fdmr:['url','tz','tgs','tg_names_url']}", lh.PAGE)

    def run_feed(self, srv, nd, cond):
        lh.HUB.settings = lh.default_settings()
        pass_all(self)
        lh.HUB.settings["networks"]["amcomm"] = dict(nd, name="AmComm", enabled=True, keep=200)
        lh.HUB.rows.clear()
        lh.HUB.status.clear()
        feed = lh.FdmrFeed("amcomm", lh.HUB.settings["networks"]["amcomm"])
        feed.start()
        try:
            return feed, wait_for(cond)
        except Exception:
            feed.stop()
            raise

    def stop(self, feed, srv):
        feed.stop()
        srv.out.put(None)
        feed.join(5)
        srv.shutdown()
        srv.server_close()

    def test_feed_learns_the_site_clock_and_merges_live_calls(self):
        srv = FakeFdmr()
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_address[1]
        d1, t1 = site_clock(-6, 120)
        d0, t0 = site_clock(-6, 900)
        srv.out.put(fdmr_classic([(d1, t1, "N8BM", "3211558", "Marvin", "31483", "Texas Chat", "5"),
                                  (d0, t0, "N3BBF", "3230503", "Abe", "9517", "M17", "6")],
                                 [("RX", "KN4UVP", "31959")]))
        feed, ok = self.run_feed(srv, {"type": "fdmr", "url": "http://127.0.0.1:%d/" % port},
                                 lambda: len(lh.HUB.rows.get("amcomm", {})) == 3)
        try:
            self.assertTrue(ok, lh.HUB.rows.get("amcomm"))
            self.assertEqual(srv.asked, [("/", "conf,log")])
            self.assertEqual(lh.HUB.status["amcomm"]["state"], "live")
            rows = {r["call"]: r for r in lh.HUB.rows["amcomm"].values()}
            self.assertLess(abs(rows["N8BM"]["t"] - (time.time() - 120)), 30)
            self.assertLess(abs(rows["N3BBF"]["t"] - (time.time() - 900)), 30)
            self.assertTrue(rows["KN4UVP"]["live"])
            self.assertEqual(rows["KN4UVP"]["tg"], "31959")
            d2, t2 = site_clock(-6, 1)
            srv.out.put(fdmr_classic([(d2, t2, "KN4UVP", "3143388", "Ronald", "31959", "Waffle", "4"),
                                      (d1, t1, "N8BM", "3211558", "Marvin", "31483", "Texas Chat", "5")]))
            self.assertTrue(wait_for(lambda: not any(r["live"] for r in lh.HUB.rows["amcomm"].values())
                                     and any(r.get("name") == "Ronald" for r in lh.HUB.rows["amcomm"].values())))
            rows = list(lh.HUB.rows["amcomm"].values())
            self.assertEqual(len(rows), 3, rows)
            kn = [r for r in rows if r["call"] == "KN4UVP"][0]
            self.assertEqual((kn["tgname"], kn["live"]), ("Waffle", False))
            self.assertTrue(kn["k"].startswith("fdmr:live:"))
        finally:
            self.stop(feed, srv)

    def test_newer_layout_and_a_set_time_zone(self):
        srv = FakeFdmr()
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_address[1]
        d1, t1 = site_clock(0, 300)
        srv.out.put("i<div id=\"main-stats\"></div><table><tbody id=\"main-lastheard-rows\"></tbody></table>")
        srv.out.put(fdmr_new_rows([(d1, t1, "M0YSF", "2357127", "Cumbria Cq", "23534", "Cumbria CQ", "6")]))
        srv.out.put(fdmr_new_active([("RX", "MB6ER", "2351"), ("TX", "GB7XX", "2351")]))
        feed, ok = self.run_feed(srv, {"type": "fdmr", "url": "http://127.0.0.1:%d/" % port, "tz": "UTC"},
                                 lambda: len(lh.HUB.rows.get("amcomm", {})) == 2)
        try:
            self.assertTrue(ok, lh.HUB.rows.get("amcomm"))
            rows = {r["call"]: r for r in lh.HUB.rows["amcomm"].values()}
            self.assertLess(abs(rows["M0YSF"]["t"] - (time.time() - 300)), 5)
            self.assertTrue(rows["MB6ER"]["live"])
            self.assertNotIn("GB7XX", rows)
            srv.out.put(None)
            self.assertTrue(wait_for(lambda: not any(r["live"] for r in lh.HUB.rows["amcomm"].values())))
        finally:
            self.stop(feed, srv)

    def test_no_address_asks_for_one(self):
        lh.HUB.status.clear()
        lh.FdmrFeed("amcomm", {"type": "fdmr", "url": ""}).run()
        self.assertEqual(lh.HUB.status["amcomm"]["state"], "setup")


def fdmr_log(*lines):
    return "l" + "\n".join(lines)


def log_line(kind, sys_, tg, tgname, sub, call, name, dur=None, ago=0, off_h=0, adn=False):
    t = (lh._dt.datetime.now(lh._dt.timezone.utc) + lh._dt.timedelta(hours=off_h, seconds=-ago)).strftime("%H:%M:%S")
    mid = ("%s RX SYS: %-10s STREAM: 1 " % (kind, sys_)) if adn else ("%s SYS: %-10s " % (kind, sys_))
    end = (" Time: %ds" % dur) if dur is not None else ""
    return " %s VOICE %sSRC_ID: 1 TS: 1 TGID: %-7s %-17s SUB: %-8s ; %s, %-10s%s" % (t, mid, tg, tgname, sub, call, name, end)


def ws_bin(data):
    head = bytes([0x82])
    if len(data) < 126:
        head += bytes([len(data)])
    else:
        head += bytes([126]) + len(data).to_bytes(2, "big")
    return head + data


FREEDMR_PAGE = ('<table class="lh-table" id="last-heard-table"><thead><tr><th scope="col">Time</th>'
                '<th scope="col">Subscriber</th><th scope="col">Talkgroup</th><th scope="col">Duration</th>'
                '<th scope="col">Source server</th><th scope="col">Repeater / hotspot / bridge</th></tr></thead>'
                '<tbody><tr><td class="time-cell"><time datetime="2026-12-23T18:28:01Z">2026-12-23T18:28:01Z</time>'
                '</td><td><a class="primary-value" href="/?subid=5053323">VK3HJQ</a> <span class="secondary-value">'
                '5053323<span class="external-links"><a href="x"><img src="q.png" alt="QRZ"></a></span></span></td>'
                '<td><a class="primary-value numeric" href="/?tg=50556">50556</a> <span class="secondary-value">'
                '# ANZEL EchoLink Network</span></td><td class="numeric">8.2s</td><td><a href="/?srvr=50523">'
                'Australia-OZ-DMR (3)</a> <span>50523</span></td><td><a href="/?rptr=505332399">VK3HJQ-99</a> '
                '<span>505332399</span></td></tr></tbody></table>')


class DmrNetworksCase(unittest.TestCase):
    def feed(self, nd=None):
        f = lh.FdmrFeed("x", nd or {"type": "fdmr", "url": "https://h/"})
        out = []
        f.emit = lambda r: out.append(dict(r))
        f.offset, f.seen, f.live, f.done, f.first, f.last_active = None, set(), {}, [], True, None
        f.live_log, f.live_sys, f.got_log = {}, {}, False
        return f, out

    def test_log_lines_parse_in_both_layouts(self):
        r = lh.fdmr_log_line(" 18:32:31 VOICE END   SYS: OBP-PEER   SRC_ID: 2353  TS: 1 TGID: 9517    "
                             "M17 Project Multi SUB: 2550510  ; US1GJK, Andriy     Time: 12s")
        self.assertEqual((r["start"], r["tg"], r["tgname"], r["sub"], r["call"], r["name"], r["dur"], r["sys"]),
                         (False, "9517", "M17 Project Multi", "2550510", "US1GJK", "Andriy", 12, "OBP-PEER"))
        r = lh.fdmr_log_line(" 13:38:16 VOICE START   RX SYS: OBP-DOMINI STREAM: 3507325009 SRC_ID: 37010 TS: 1 "
                             "TGID: 37050   REPDOM            SUB: 3142891  ; ND3I, Miguel      ")
        self.assertEqual((r["start"], r["tg"], r["call"], r["dur"], r["sec"]), (True, "37050", "ND3I", None, 49096))
        r = lh.fdmr_log_line(" 13:38:38 VOICE START   RX SYS: ADN_2222_I STREAM: 1 SRC_ID: 22239 TS: 1 TGID: 222  "
                             "   Italy             SUB: 2220000  ; 2220000           ")
        self.assertEqual((r["call"], r["name"]), ("2220000", ""))
        for bad in ("", " 13:38:16 VOICE INGRESS RX SYS: X STREAM: 1 SRC_ID: 1 TS: 1 TGID: 1 A SUB: 2 ; B, C",
                    " 25:00:00 VOICE START SYS: X SRC_ID: 1 TS: 1 TGID: 1 A SUB: 2 ; B, C", "DATA START"):
            self.assertIsNone(lh.fdmr_log_line(bad), bad)

    def test_one_over_seen_by_many_systems_is_one_row(self):
        f, out = self.feed()
        now = time.time()
        f.handle(fdmr_log(log_line("START", "OBP-EU", "31486", "US-TEXAS-MRN", "3199677", "KJ5APA", "Ron", ago=6)), now)
        f.handle(fdmr_log(log_line("END", "OBP-APOLLO", "31486", "US-TEXAS-MRN", "3199677", "KJ5APA", "Ron", 9, 5)), now)
        f.handle(fdmr_log(log_line("END", "OBP-EU", "31486", "US-TEXAS-MRN", "3199677", "KJ5APA", "Ron", 5, 1)), now)
        f.handle(fdmr_log(log_line("END", "OBP-PEER", "31486", "US-TEXAS-MRN", "3199677", "KJ5APA", "Ron", 5, 0),
                          log_line("END", "OBP-APOLLO", "31486", "US-TEXAS-MRN", "3199677", "KJ5APA", "Ron", 5, 0)), now)
        rows = {r["k"]: r for r in out}
        self.assertEqual(len(rows), 1, out)
        r = list(rows.values())[0]
        self.assertEqual((r["call"], r["id"], r["tg"], r["tgname"], r["dur"], r["live"]),
                         ("KJ5APA", 3199677, "31486", "US-TEXAS-MRN", 5, False))
        self.assertLess(abs(r["t"] - (now - 6)), 2)
        self.assertTrue(out[0]["live"])
        f.handle(fdmr_log(log_line("START", "OBP-EU", "31486", "US-TEXAS-MRN", "3199677", "KJ5APA", "Ron", ago=0)),
                 now + 2)
        self.assertEqual(len({r["k"] for r in out}), 2)

    def test_an_end_without_its_start_and_the_site_clock(self):
        f, out = self.feed()
        now = time.time()
        f.handle(fdmr_log(log_line("END", "OBP-DOMINI", "37050", "REPDOM", "3142891", "ND3I", "Miguel", 23, 2,
                                   off_h=-5, adn=True)), now)
        self.assertEqual(f.offset, -5 * 3600)
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["dur"], out[0]["live"]), (23, False))
        self.assertLess(abs(out[0]["t"] - (now - 25)), 2)
        f.handle("l" + log_line("START", "X", "1", "A", "2", "B", "C", ago=0, off_h=-5), now)
        f.end_stale(now + f.STALE_SEC + 1)
        self.assertFalse(out[-1]["live"])
        self.assertEqual(f.live_log, {})

    def test_set_time_zone_and_compressed_messages(self):
        f, out = self.feed({"type": "fdmr", "url": "https://h/", "tz": "UTC"})
        msg = fdmr_log(log_line("END", "S", "91", "WW", "3100001", "W1AW", "Hiram", 4, 10))
        self.assertEqual(lh.fdmr_inflate(zlib.compress(msg.encode())), msg)
        f.handle(lh.fdmr_inflate(zlib.compress(msg.encode())), time.time())
        self.assertLess(abs(out[0]["t"] - (time.time() - 14)), 2)
        with self.assertRaises(ValueError):
            lh.fdmr_inflate(zlib.compress(b"l" + b" " * (lh.FDMR_INFLATE_MAX + 10)))

    def test_feed_asks_for_the_log_and_reads_binary_frames(self):
        srv = FakeFdmr()
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_address[1]
        srv.out.put(fdmr_log(log_line("START", "S", "9050", "ECR", "3100002", "N0CALL", "Al", ago=3)))
        lh.HUB.settings = lh.default_settings()
        pass_all(self)
        nd = {"type": "fdmr", "url": "http://127.0.0.1:%d/ws" % port, "name": "ADN", "enabled": True, "keep": 200}
        lh.HUB.settings["networks"]["adn"] = nd
        lh.HUB.rows.clear()
        lh.HUB.status.clear()
        self.assertEqual(lh.fdmr_ws_urls(nd), ["ws://127.0.0.1:%d/ws?z=1" % port])
        feed = lh.FdmrFeed("adn", nd)
        feed.start()
        try:
            self.assertTrue(wait_for(lambda: any(r["live"] for r in lh.HUB.rows.get("adn", {}).values())))
            self.assertEqual(srv.asked, [("/ws?z=1", "conf,log")])
            self.assertEqual(lh.HUB.status["adn"]["state"], "live")
            srv.out.put(ws_bin(zlib.compress(fdmr_log(log_line("END", "S", "9050", "ECR", "3100002", "N0CALL", "Al",
                                                               3, 0)).encode())))
            self.assertTrue(wait_for(lambda: not any(r["live"] for r in lh.HUB.rows["adn"].values())))
            r = list(lh.HUB.rows["adn"].values())
            self.assertEqual((len(r), r[0]["dur"], r[0]["call"]), (1, 3, "N0CALL"))
        finally:
            feed.stop()
            srv.out.put(None)
            feed.join(5)
            srv.shutdown()
            srv.server_close()

    def test_freedmr_last_heard_page(self):
        recs = lh.table_records(FREEDMR_PAGE)
        r = lh.generic_row(recs[0])
        self.assertEqual((r["call"], r["tg"], r["tgname"], r["dur"], r["via"], r["t"]),
                         ("VK3HJQ", "50556", "ANZEL EchoLink Network", 8, "VK3HJQ-99 505332399", 1798050481))
        self.assertEqual(lh.head_field("Subscriber ID"), "dmrid")

    def test_node_controller_dmr_servers_get_their_feeds(self):
        fav = {"lists": {"DMR_FREEDMR": ["91"], "DMR_ADN": ["3165"], "DMR_AMCOMM": ["9050"],
                         "DMR_HAM_UNITED_1_(DAY)": ["31777"], "DMR_BM_CANADA": ["30205"]},
               "servers": [{"name": "FreeDMR", "address": "freedmr.dvswitch.org:62031", "url": "https://x.org/"},
                           {"name": "ADN", "address": "3102.adn.systems:62031", "url": "3102.adn.systems"},
                           {"name": "AmComm", "address": "3103.amcomm.network:62031", "url": ""},
                           {"name": "Ham United 1 (Day)", "address": "104.251.223.142:62031", "url": ""},
                           {"name": "BM Canada", "address": "3104.master.brandmeister.network:62031", "url": ""}]}
        s = lh.default_settings()
        lh.nc_fill(s, fav)
        n = s["networks"]
        self.assertEqual((n["dmr-freedmr"]["type"], n["dmr-freedmr"]["url"]),
                         ("html", "https://freedmr-lh.gb7fr.org.uk/?limit=25"))
        self.assertEqual((n["dmr-adn"]["type"], n["dmr-adn"]["url"]), ("fdmr", "https://3102.adn.systems/ws"))
        self.assertEqual(lh.fdmr_ws_urls(n["dmr-adn"]), ["wss://3102.adn.systems/ws?z=1"])
        self.assertEqual((n["dmr-amcomm"]["type"], n["dmr-amcomm"]["url"]), ("fdmr", "http://3103.amcomm.network/"))
        self.assertFalse([k for k in n if "hamunited" in k and k != "hamsunited"], list(n))
        self.assertEqual(lh.net_kind("dmr-brandmeister", n["dmr-brandmeister"]), "DMR")
        self.assertEqual(lh.net_kind("brandmeister", n["brandmeister"]), "STFU")
        lh.check_network("dmr-adn", n["dmr-adn"], {})


class ActiveNow(unittest.TestCase):
    def setUp(self):
        lh.HUB.settings = lh.default_settings()
        lh.HUB.rows.clear()
        lh.HUB.air.clear()
        lh.HUB.seen.clear()

    def test_settings_are_checked_and_kept(self):
        cur = lh.default_settings()
        self.assertEqual(cur["active"], {"off": [], "modes": [], "all": False, "hide": False, "rows": 1, "w": 0, "fs": 100})
        new = {"slots": cur["slots"], "networks": cur["networks"],
               "active": {"modes": ["dmr", "nope", "dmr", 5, "echo"], "all": "yes"}}
        out = lh.check_settings(new, cur)
        self.assertEqual(out["active"], {"off": ["tgif", "hamsunited"], "modes": ["echo", "dmr"], "all": False, "hide": False,
                                         "rows": 1, "w": 0, "fs": 100})
        out = lh.check_settings(dict(new, active={"off": [], "all": True}), cur)
        self.assertTrue(out["active"]["all"])
        kept = lh.check_settings({"slots": cur["slots"], "networks": cur["networks"]}, out)
        self.assertEqual(kept["active"], out["active"])
        self.assertEqual(lh.check_active("x", cur["networks"]), {"off": [], "modes": [], "all": False, "hide": False, "rows": 1, "w": 0, "fs": 100})

    def test_modes_come_from_the_old_network_list(self):
        nets = lh.default_settings()["networks"]
        nets["dstar-xlx020"] = {"type": "dstar", "reflector": "XLX020", "enabled": True}
        nets["dstar-ref001"] = {"type": "dstar", "reflector": "REF001", "enabled": True}
        self.assertEqual([lh.act_modes(n, nets[n]) for n in ("aslfav", "brandmeister", "tgif", "svxlink", "dstar-xlx020",
                                                             "dstar-ref001", "fcs")],
                         [("asl", "echo"), ("stfu",), ("dmr",), ("svx",), ("xlx",), ("dstar",), ("fcs",)])
        a = lh.check_active({"off": ["tgif", "aslfav", "dstar-xlx020", "svxlink"]}, nets)
        self.assertEqual(a["modes"], ["asl", "echo", "svx", "xlx"])
        self.assertEqual(a["off"], ["svxlink", "aslfav", "dstar-xlx020"])
        a = lh.check_active({"modes": ["asl"], "off": ["tgif"]}, nets)
        self.assertEqual((a["modes"], a["off"]), (["asl"], []))

    def test_saved_and_read_back(self):
        s = lh.default_settings()
        s["active"] = {"modes": ["dmr"], "all": True}
        lh.write_settings(s)
        self.assertEqual(lh.load_settings()["active"], {"off": ["tgif", "hamsunited"], "modes": ["dmr"], "all": True,
                                                        "hide": False, "rows": 1, "w": 0, "fs": 100})

    def test_all_keeps_filtered_traffic_apart(self):
        lh.HUB.settings["networks"]["tgif"]["favs"] = [{"mode": "DMR", "num": "91"}]
        q = lh.HUB.add_client()
        try:
            lh.HUB.ingest("tgif", {"k": "a", "t": 1, "call": "W8A", "tg": "3100", "live": True})
            self.assertEqual(lh.HUB.air.get("tgif", {}), {})
            lh.HUB.settings["active"] = {"off": [], "all": True}
            lh.HUB.ingest("tgif", {"k": "b", "t": 2, "call": "W8B", "tg": "3100", "live": True})
            lh.HUB.ingest("tgif", {"k": "c", "t": 3, "call": "W8C", "tg": "91", "live": True})
            lh.HUB.ingest("tgif", {"k": "b", "t": 2, "call": "W8B", "tg": "3100", "live": False, "dur": 4})
            self.assertEqual(list(lh.HUB.rows["tgif"]), ["c"])
            self.assertEqual(lh.HUB.air["tgif"]["b"]["live"], False)
            self.assertEqual(lh.HUB.air["tgif"]["b"]["dur"], 4)
            evs = []
            while not q.empty():
                evs.append(q.get_nowait())
            kinds = [json.loads(e)["e"] if isinstance(e, str) else e.get("e") for e in evs]
            self.assertEqual(kinds.count("air"), 2, kinds)
            snap = lh.HUB.snapshot()
            self.assertEqual([r["k"] for r in snap["nets"]["tgif"]["air"]], ["b"])
            lh.HUB.settings["active"] = {"off": ["tgif"], "all": True}
            lh.HUB.ingest("tgif", {"k": "d", "t": 5, "call": "W8D", "tg": "3100", "live": True})
            self.assertNotIn("d", lh.HUB.air["tgif"])
        finally:
            lh.HUB.drop_client(q)

    def test_air_is_capped_swept_and_cleared(self):
        lh.HUB.settings["networks"]["tgif"]["favs"] = [{"mode": "DMR", "num": "91"}]
        lh.HUB.settings["active"] = {"off": [], "all": True}
        old = int(time.time()) - lh.LIVE_SWEEP_SEC - 10
        for i in range(lh.AIR_KEEP + 5):
            lh.HUB.ingest("tgif", {"k": str(i), "t": old, "call": "W8A", "tg": "3100", "live": True})
        self.assertEqual(len(lh.HUB.air["tgif"]), lh.AIR_KEEP)
        sweep_later()
        self.assertFalse(any(r["live"] for r in lh.HUB.air["tgif"].values()))
        new = lh._deepcopy(lh.HUB.settings)
        new["active"] = {"off": [], "all": False}
        with unittest.mock.patch.object(lh, "start_feeds"):
            lh.apply_settings(new)
        self.assertNotIn("tgif", lh.HUB.air)

    def test_page_has_the_card(self):
        for bit in ('<h3>Active now</h3>', 'data-actm="', "['VoIP',[['asl','AllStar Link'],['echo','EchoLink'],['svx','SvxLink']]]",
                    "['xlx','XLX'],['dstar','D-Star'],['m17','M17']", 'id="actall"', "m.e==='air'", "active:d.active"):
            self.assertIn(bit, lh.PAGE)


class TunerFallback(unittest.TestCase):
    def setUp(self):
        lh._TUNE_STATUS.update(at=-1e9, v={}, src="nc")

    def nets_file(self):
        path = os.path.join(TMP, "nt_favs.conf")
        with open(path, "w") as fh:
            fh.write("[CONFIG]\nx=1\n[DMR_SERVERS]\nTGIF NT|pw|tgif.network:62031|\nHU|pw|dmr.hamunited.com:62031|\n"
                     "[FAVORITES]\nOhio|DMR|31665|TGIF NT\n")
        return path

    def test_picks_node_controller_first(self):
        up = set()
        with unittest.mock.patch.object(lh, "port_up", side_effect=lambda p: p in up), \
                unittest.mock.patch.object(lh, "nc_port", return_value=8989), \
                unittest.mock.patch.object(lh, "nt_port", return_value=(8993, True)):
            self.assertEqual(lh.pick_tuner(), "")
            up.add(8993)
            self.assertEqual(lh.pick_tuner(), "nt")
            up.add(8989)
            self.assertEqual(lh.pick_tuner(), "nc")

    def test_bodies_for_node_talker(self):
        nets = lh.nt_dmr_nets(self.nets_file())
        self.assertEqual(nets, [{"name": "TGIF NT", "address": "tgif.network:62031"},
                                {"name": "HU", "address": "dmr.hamunited.com:62031"}])
        cases = [
            ({"action": "connect", "mode": "EchoLink", "node": "927382", "name": "ECR"},
             {"action": "fav-tune", "mode": "EchoLink", "num": "927382", "label": "ECR"}),
            ({"action": "svx-tune", "tg": "9050", "name": "ECR"}, {"action": "fav-tune", "mode": "SVX", "num": "9050", "label": "ECR"}),
            ({"action": "m17-connect", "reflector": "M17-KCW", "module": "A", "name": "KCW"},
             {"action": "fav-tune", "mode": "M17", "num": "M17-KCW", "module": "A", "label": "KCW"}),
            ({"action": "dvs-tune", "mode": "YSF", "tg": "900290", "name": "America Link"},
             {"action": "fav-tune", "mode": "YSF", "num": "900290", "label": "America Link"}),
            ({"action": "dvs-tune", "mode": "DMR", "tg": "31665", "name": "Ohio",
              "net": {"name": "TGIF", "address": "TGIF.network:62031 ", "password": "", "url": ""}},
             {"action": "fav-tune", "mode": "DMR", "num": "31665", "net": "TGIF NT", "label": "Ohio"}),
            ({"action": "dvs-tune", "mode": "DMR", "tg": "3100", "name": "USA",
              "net": {"name": "HU", "address": "other:1", "password": "", "url": ""}},
             {"action": "fav-tune", "mode": "DMR", "num": "3100", "net": "HU", "label": "USA"}),
        ]
        for nc, nt in cases:
            self.assertEqual(lh.nt_body(nc, nets), (nt, ""))
        body, err = lh.nt_body({"action": "dvs-tune", "mode": "DMR", "tg": "91",
                                "net": {"name": "System-X", "address": "dmr.freestar.network:62031"}}, nets)
        self.assertIsNone(body)
        self.assertIn("Node Talker has no DMR network for System-X", err)

    def test_send_goes_to_node_talker_when_node_controller_is_down(self):
        sent = []

        def call(src, body, timeout=25):
            sent.append((src, body))
            return {"ok": True, "message": "Tuned ECR"}
        with unittest.mock.patch.object(lh, "pick_tuner", return_value="nt"), \
                unittest.mock.patch.object(lh, "tuner_call", side_effect=call), \
                unittest.mock.patch.object(lh, "NT_FAV_CONF", self.nets_file()):
            code, out = lh._tune_send({"action": "connect", "mode": "ASL", "node": "45192", "name": "ECR"}, "AllStar node 45192")
        self.assertEqual(code, 200)
        self.assertEqual(sent, [("nt", {"action": "fav-tune", "mode": "ASL", "num": "45192", "label": "ECR"})])
        self.assertIn("through Node Talker", out["message"])
        self.assertEqual(lh.current_tuner(), "Node Talker")
        with unittest.mock.patch.object(lh, "pick_tuner", return_value="nc"), \
                unittest.mock.patch.object(lh, "tuner_call", side_effect=call):
            code, out = lh._tune_send({"action": "svx-tune", "tg": "9050", "name": "ECR"}, "SvxLink TG 9050", "svx")
        self.assertEqual((code, sent[-1]), (200, ("nc", {"action": "svx-tune", "tg": "9050", "name": "ECR"})))
        self.assertEqual(out["message"], "Tuned ECR")
        with unittest.mock.patch.object(lh, "pick_tuner", return_value=""), \
                unittest.mock.patch.object(lh, "tuner_call", side_effect=call):
            code, out = lh._tune_send({"action": "svx-tune", "tg": "9050"}, "SvxLink TG 9050")
        self.assertEqual(code, 503)
        self.assertIn("Neither Node Controller nor Node Talker", out["error"])
        self.assertEqual(len(sent), 2)

    def test_node_talker_status_marks_the_favorite(self):
        st = json.dumps({"mode": "SVX", "target": "SVX|9050", "tune": "9050", "links": ["45192"]})
        with unittest.mock.patch.object(lh, "pick_tuner", return_value="nt"), \
                unittest.mock.patch.object(lh, "nt_call", return_value={"ok": True, "message": st}):
            v = lh.cached_status()
        self.assertEqual((v["page"], v["svx_tg"], v["links"]), ("SVX", "9050", ["45192"]))
        items = [{"mode": "SVX", "num": "9050", "net": "", "module": ""}, {"mode": "ASL", "num": "45192", "net": "", "module": ""}]
        self.assertEqual(lh.fav_on(items, v), [0, 1])
        self.assertEqual(lh.current_tuner(), "Node Talker")


def sweep_later():
    now = time.time() + lh.LIVE_SWEEP_SEC + 10
    with unittest.mock.patch.object(lh.time, "time", lambda: now):
        lh.HUB.sweep_live()


class M17Dashboards(unittest.TestCase):
    def test_known_reflector_gets_its_dashboard(self):
        feed = lh.M17Feed("m17", {})
        it = {"mode": "M17", "num": "M17-KCW", "module": "A", "label": "KCW", "net": ""}
        self.assertEqual(lh.fav_auto_from(it), "http://m17.kansascitywide.com")
        self.assertEqual(feed.guess_url("M17-NOPE", {}, {}), "")

    def test_host_name_in_the_line_is_the_dashboard(self):
        conf = lh.fav_items(self._conf("[M17]\nKCW|M17-KCW|A|m17.example.org\nIP|M17-IP|B|10.0.0.1\n"))
        self.assertEqual(conf[0]["url"], "http://m17.example.org")
        self.assertNotIn("url", conf[1])

    def test_several_addresses_are_all_kept_in_order(self):
        items = lh.fav_items(self._conf(
            "[YSF]\nA|x.example.org:42000|ysf.one.org, https://two.org/dash ysf.three.org\n"
            "[M17]\nB|M17-ZZZ|A|m17.host.org|https://dash.one.org;dash.two.org\n"))
        self.assertEqual(items[0]["urls"], ["http://ysf.one.org", "https://two.org/dash", "http://ysf.three.org"])
        self.assertEqual(items[1]["urls"], ["https://dash.one.org", "http://dash.two.org", "http://m17.host.org"])
        self.assertEqual(items[1]["url"], "https://dash.one.org")

    def test_candidates_put_the_favorite_first_and_the_guess_last(self):
        feed = lh.M17Feed("m17", {})
        info = {"url": "", "urls": ["http://a.org", "http://b.org"]}
        self.assertEqual(feed.candidates("M17-KCW", info, {}), ["http://a.org", "http://b.org", "http://m17.kansascitywide.com"])
        self.assertEqual(feed.candidates("M17-KCW", {"url": "http://a.org, http://c.org"}, {})[:2], ["http://a.org", "http://c.org"])

    def test_late_sections_survive_a_long_favorites_file(self):
        text = "[ASL]\n" + "".join("Node %d|%d\n" % (n, 1000 + n) for n in range(80)) + "[M17]\nKCW|M17-KCW|A|m17.example.org\n"
        items = lh.fav_items(self._conf(text))
        self.assertEqual(items[-1]["num"], "M17-KCW")
        self.assertEqual(len(items), 81)

    def _conf(self, text):
        import tempfile
        f = tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False)
        f.write(text)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name


class NetworkTextSize(unittest.TestCase):
    def test_text_size_is_kept_and_limited(self):
        n = lh.default_settings()["networks"]
        self.assertEqual(lh.check_network("tgif", {"fs": 120}, n["tgif"])["fs"], 120)
        for bad in (10, 400):
            with self.assertRaises(lh.SettingsError):
                lh.check_network("tgif", {"fs": bad}, n["tgif"])
        self.assertNotIn("fs", lh.check_network("tgif", {"name": "TGIF"}, n["tgif"]))


class NoWaterfall(unittest.TestCase):
    def test_old_setting_is_dropped(self):
        cur = lh.default_settings()
        self.assertNotIn("wf", cur)
        body = {"slots": cur["slots"], "networks": cur["networks"], "wf": {"on": False, "speed": 3, "dir": "up"}}
        self.assertNotIn("wf", lh.check_settings(body, cur))
        with open(lh.CONF_PATH, "w") as fh:
            json.dump({"wf": {"on": True}}, fh)
        try:
            self.assertNotIn("wf", lh.load_settings())
        finally:
            os.remove(lh.CONF_PATH)

    def test_page_has_no_waterfall_or_favorite_row(self):
        page = lh.PAGE
        for gone in ("<canvas", "id=\"wf\"", "function wfFrame(", "Preview for 10 s", "data-wf=", "WFMODES",
                     "solofav", "function fbTick(", "setInterval(fbTick"):
            self.assertNotIn(gone, page)


class RowsKeptFull(unittest.TestCase):
    def test_an_older_row_than_the_full_list_is_not_added_again(self):
        lh.HUB.settings = lh.default_settings()
        pass_all(self)
        for d in (lh.HUB.rows, lh.HUB.air, lh.HUB.last, lh.HUB.active.items, lh.HUB.active.prev, lh.HUB.seen):
            d.clear()
        lh.HUB.settings["networks"]["svxlink"]["keep"] = 5
        q = lh.HUB.add_client()
        try:
            hist = [{"k": "h%d" % i, "t": 1000 + i * 60, "call": "W8A%d" % i, "tg": "91", "dur": 9} for i in range(8)]
            lh.HUB.ingest_many("svxlink", [dict(r) for r in hist])
            while not q.empty():
                q.get_nowait()
            lh.HUB.ingest_many("svxlink", [dict(r) for r in hist])
            again = []
            while not q.empty():
                again.append(q.get_nowait())
            self.assertEqual(again, [])
            self.assertEqual(list(lh.HUB.rows["svxlink"]), ["h3", "h4", "h5", "h6", "h7"])
            lh.HUB.ingest("svxlink", {"k": "new", "t": 2000, "call": "W8N", "tg": "91", "dur": 9})
            self.assertEqual(list(lh.HUB.rows["svxlink"]), ["h4", "h5", "h6", "h7", "new"])
        finally:
            lh.HUB.drop_client(q)


class FeedCase(unittest.TestCase):
    def setUp(self):
        lh.HUB.settings = lh.default_settings()
        pass_all(self)
        for d in (lh.HUB.rows, lh.HUB.air, lh.HUB.last, lh.HUB.active.items, lh.HUB.boards, lh.HUB.active.prev, lh.HUB.seen):
            d.clear()

    def test_kerchunks_stay_out_and_bring_back_the_last_real_one(self):
        lh.HUB.ingest("tgif", {"k": "a", "t": 100, "call": "W8A", "tg": "91", "dur": 12})
        lh.HUB.ingest("tgif", {"k": "b", "t": 200, "call": "K8B", "tg": "91", "dur": 1})
        self.assertEqual([x["r"]["k"] for x in lh.HUB.snapshot()["feed"]], ["a"])
        q = lh.HUB.add_client()
        try:
            lh.HUB.ingest("tgif", {"k": "c", "t": 300, "call": "W8A", "tg": "91", "live": True})
            self.assertEqual([x["r"]["k"] for x in lh.HUB.snapshot()["feed"]], ["c"])
            lh.HUB.ingest("tgif", {"k": "c", "t": 300, "call": "W8A", "tg": "91", "live": False, "dur": 1})
            self.assertEqual([x["r"]["k"] for x in lh.HUB.snapshot()["feed"]], ["a"])
            lh.HUB.ingest("tgif", {"k": "d", "t": 400, "call": "N8D", "tg": "91", "live": True})
            lh.HUB.ingest("tgif", {"k": "d", "t": 400, "call": "N8D", "tg": "91", "live": False, "dur": 0})
            evs = []
            while not q.empty():
                evs.append(json.loads(q.get_nowait()))
        finally:
            lh.HUB.drop_client(q)
        fds = [e for e in evs if e["e"] == "fd"]
        self.assertEqual([e["r"] and e["r"]["k"] for e in fds], ["c", "a", "d", None])
        self.assertEqual([x["r"]["k"] for x in lh.HUB.snapshot()["feed"]], ["a"])
        lh.HUB.ingest("tgif", {"k": "e", "t": 500, "call": "W8A", "tg": "91", "dur": 2})
        self.assertEqual([x["r"]["k"] for x in lh.HUB.snapshot()["feed"]], ["e"])

    def test_reflector_extras_go_to_active_now(self):
        watch = lh.M17Feed.watch_list([{"mode": "M17", "num": "M17-USA", "module": "A", "label": "USA"}], ["M17-020/C"])
        self.assertEqual([(k, bool(w.get("extra"))) for k, w in watch], [(("M17-USA", "A"), False), (("M17-020", "C"), True)])
        fav = dict(lh.M17Feed.board_row(("M17-USA", "A"), {"label": "USA"}, [{"call": "W8A", "mod": "A", "t": 100, "via": "", "live": False, "tzq": False, "clock": ""}]))
        ext = dict(lh.M17Feed.board_row(("M17-020", "C"), {"label": "M17-020 C"}, [{"call": "K8B", "mod": "C", "t": 200, "via": "", "live": False, "tzq": False, "clock": ""}]), extra=True)
        lh.HUB.set_board("m17", [fav, ext])
        self.assertEqual([x["r"]["call"] for x in lh.HUB.snapshot()["feed"]], ["K8B", "W8A"])
        self.assertEqual(len(lh.HUB.boards["m17"]), 2)

    def test_page_drops_kerchunks(self):
        page = lh.page_html() if hasattr(lh, "page_html") else open(lh.__file__).read()
        for s in ("KERCHUNK=2", "function shortR(r)", "!shortR(x.r)).slice(0,FEED_MAX)", "if(shortR(r))return;", "if(!m.r){paintActive();return;}"):
            self.assertIn(s, page)

    def test_newest_first_and_capped(self):
        for i in range(lh.FEED_MAX + 20):
            lh.HUB.ingest("tgif", {"k": "k%d" % i, "t": 1000 + i, "call": "W8A%d" % i, "tg": "91"})
        feed = lh.HUB.snapshot()["feed"]
        self.assertEqual(len(feed), lh.FEED_MAX)
        self.assertEqual(feed[0]["r"]["call"], "W8A%d" % (lh.FEED_MAX + 19))
        self.assertEqual(feed[-1]["r"]["t"], 1020)
        self.assertEqual([x["r"]["t"] for x in feed], sorted((x["r"]["t"] for x in feed), reverse=True))

    def test_same_call_and_talkgroup_moves_to_top(self):
        lh.HUB.ingest("tgif", {"k": "a", "t": 100, "call": "W8A", "tg": "91"})
        lh.HUB.ingest("tgif", {"k": "b", "t": 200, "call": "K8B", "tg": "91"})
        lh.HUB.ingest("tgif", {"k": "c", "t": 300, "call": "W8A", "tg": "91", "live": True})
        lh.HUB.ingest("tgif", {"k": "d", "t": 400, "call": "W8A", "tg": "3100"})
        feed = lh.HUB.snapshot()["feed"]
        self.assertEqual([(x["r"]["call"], x["r"]["tg"], x["r"]["k"]) for x in feed],
                         [("W8A", "3100", "d"), ("W8A", "91", "c"), ("K8B", "91", "b")])
        lh.HUB.ingest("tgif", {"k": "c", "t": 300, "call": "W8A", "tg": "91", "live": False, "dur": 9})
        top = [x for x in lh.HUB.snapshot()["feed"] if x["r"]["k"] == "c"][0]["r"]
        self.assertEqual((top["live"], top["dur"]), (False, 9))
        self.assertIsNone(lh.HUB.active.put("tgif", {"k": "a", "t": 100, "call": "W8A", "tg": "91"}))

    def test_no_idle_rows_and_boards_add_on_change(self):
        lh.HUB.set_board("m17", [{"k": "m17:A", "tg": "M17-USA", "mod": "A", "call": "", "t": 0},
                                 {"k": "m17:B", "tg": "M17-DMR", "mod": "B", "call": "W8X", "t": 50, "wait": True}])
        self.assertEqual(lh.HUB.active.items, {})
        q = lh.HUB.add_client()
        try:
            row = {"k": "m17:B", "tg": "M17-DMR", "mod": "B", "call": "W8X", "t": 50, "live": False}
            lh.HUB.set_board("m17", [row])
            lh.HUB.set_board("m17", [dict(row, err="Dashboard: timed out")])
            lh.HUB.set_board("m17", [dict(row, t=90, call="N8Y")])
            evs = []
            while not q.empty():
                evs.append(json.loads(q.get_nowait()))
        finally:
            lh.HUB.drop_client(q)
        self.assertEqual([(m["e"], m["r"]["call"]) for m in evs if m["e"] == "fd"], [("fd", "W8X"), ("fd", "N8Y")])
        self.assertEqual(len(lh.HUB.active.items), 2)

    def test_removed_network_leaves_the_feed(self):
        lh.HUB.ingest("tgif", {"k": "a", "t": 100, "call": "W8A", "tg": "91"})
        lh.HUB.ingest("brandmeister", {"k": "a", "t": 100, "call": "W8A", "tg": "91"})
        new = lh._deepcopy(lh.HUB.settings)
        new["networks"]["tgif"]["url"] = "https://other.invalid"
        with unittest.mock.patch.object(lh, "start_feeds"):
            lh.apply_settings(new)
        self.assertEqual([x["n"] for x in lh.HUB.snapshot()["feed"]], ["brandmeister"])

    def test_stale_live_entry_is_swept(self):
        old = int(time.time()) - lh.LIVE_SWEEP_SEC - 10
        lh.HUB.set_board("m17", [{"k": "m17:A", "tg": "M17-USA", "mod": "A", "call": "W8A", "t": old, "live": True}])
        lh.HUB.sweep_live()
        self.assertTrue(list(lh.HUB.active.items.values())[0][1]["live"])
        sweep_later()
        self.assertFalse(list(lh.HUB.active.items.values())[0][1]["live"])

    def test_long_key_up_stays_live_while_reported(self):
        start = int(time.time())
        board = {"k": "m17:A", "tg": "M17-USA", "mod": "A", "call": "W8A", "t": start, "live": True, "dur": 0}
        for step in (200, 400, 600, 800):
            with unittest.mock.patch.object(lh.time, "time", lambda s=step: start + s):
                lh.HUB.set_board("m17", [dict(board, dur=step)])
                lh.HUB.ingest("brandmeister", {"k": "bm", "t": start, "call": "W8B", "tg": "91", "live": True})
                lh.HUB.sweep_live()
            self.assertTrue(all(r["live"] for _, r in lh.HUB.active.items.values()), step)
            self.assertTrue(lh.HUB.rows["brandmeister"]["bm"]["live"], step)
        with unittest.mock.patch.object(lh.time, "time", lambda: start + 800 + lh.LIVE_SWEEP_SEC + 1):
            lh.HUB.sweep_live()
        self.assertFalse(any(r["live"] for _, r in lh.HUB.active.items.values()))
        self.assertFalse(lh.HUB.rows["brandmeister"]["bm"]["live"])
        self.assertEqual(lh.HUB.seen, {})

    def test_each_network_keeps_its_newest(self):
        lh.HUB.ingest("brandmeister", {"k": "s1", "t": 10, "call": "W8S", "tg": "91"})
        lh.HUB.ingest("brandmeister", {"k": "s2", "t": 11, "call": "W8T", "tg": "91"})
        for i in range(lh.FEED_MAX + 50):
            lh.HUB.ingest("tgif", {"k": "k%d" % i, "t": 1000 + i, "call": "W8A%d" % i, "tg": "91"})
        nets = [x["n"] for x in lh.HUB.snapshot()["feed"]]
        self.assertEqual(len(nets), lh.FEED_MAX)
        self.assertEqual(nets.count("brandmeister"), 2)
        self.assertEqual(nets[-2:], ["brandmeister", "brandmeister"])

    def test_page_orders_settings_like_node_controller(self):
        for bit in ("function ncRank(nd)", "ids=ncOrder(nets)", "function feedEvict(F)", "while(F.length>FEED_MAX)feedEvict(F)"):
            self.assertIn(bit, lh.PAGE)
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        page = lh.PAGE
        i = page.index("function ncRank(nd)")
        src = page[i:page.index("\nfunction netOrder(", i)]
        nets = {k: {"type": v["type"], "nc_lists": v.get("nc_lists", [])} for k, v in lh.DEFAULT_NETWORKS.items()}
        nets["dmr-g1"] = {"type": "hu", "nc_group": "g1", "auto": True}
        nets["mine"] = {"type": "json"}
        js = src + ";console.log(JSON.stringify(ncOrder(" + json.dumps(nets) + ")))"
        out = subprocess.run([node, "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), ["aslfav", "tgif", "hamsunited", "svxlink", "dmr-g1", "brandmeister",
                                                  "ysf", "dstar", "p25", "nxdn", "m17", "fcs", "mine"])

    def test_one_pause_on_every_page(self):
        page = lh.PAGE
        self.assertEqual(page.count('data-actp aria-pressed="false"'), 3)
        self.assertIn('<span id="pgtools" class="actt"><button type="button" class="btn small actp" data-actf aria-pressed="false" hidden>Filter</button><button type="button" class="btn small actp" data-actp', page)
        self.assertIn('<b id="soloname"></b><span class="actt"><button type="button" class="btn small actp" data-actp', page)
        self.assertIn("'<div class=\"lab\"><span>Active now</span>'+FILTER_BTN+PAUSE_BTN+'</div><div class=\"actdown\" hidden></div><div id=\"actl\"></div>'", page)
        self.assertIn("$('pause').addEventListener('click',togglePause);", page)
        self.assertIn("const HOLD={add:1,upd:1,fd:1,air:1,bd:1},PAUSE_MAX=3000;", page)
        self.assertNotIn("pgtools').innerHTML", page)
        self.assertNotIn("actPauseBtn", page)

    def test_page_has_pause_and_full_names(self):
        for bit in ("function togglePause(){", "data-actp", "if(e.target.closest('button[data-actp]')){e.preventDefault();togglePause();return;}",
                    "const l=$('actl'),F=actRows();", "function fullName(n,r){",
                    "S.actHtml=F.map(x=>afHtml(x))", "const h=F.map(x=>afHtml(x))", 'id="pgtools"', "@container (max-width:340px){#act .af{"):
            self.assertIn(bit, lh.PAGE)
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        page = lh.PAGE
        src = page_fn(page, "function fullName(n,r){")
        js = ("const S={favs:{items:[{nets:['tgif'],num:'31665',label:'Hams'}]}};"
              "const isM17=n=>n==='m17',isNodes=n=>n==='aslfav';" + src +
              ";console.log(JSON.stringify([fullName('m17',{name:'New England',tgname:'Module B'}),"
              "fullName('aslfav',{tgname:'Columbus, OH',name:'note'}),fullName('tgif',{tg:'91',tgname:'World'}),"
              "fullName('tgif',{tg:'31665',tgname:''}),fullName('tgif',{tg:'3100',tgname:''})]))")
        out = subprocess.run([node, "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), ["New England", "Columbus, OH", "World", "Hams", ""])

    def test_page_is_a_feed(self):
        for bit in ("function actRows(", "function afHtml(", "if(m.e==='fd')", "S.feed=Array.isArray(d.feed)",
                    "FEED_MAX=200", 'data-go="\'+esc(n)+\'"'):
            self.assertIn(bit, lh.PAGE)
        for gone in ("function moreMenu(", "function liveTgs(", "quiet, last ", "data-more"):
            self.assertNotIn(gone, lh.PAGE)


class FixedListCase(unittest.TestCase):
    def setUp(self):
        lh.HUB.settings = lh.default_settings()
        lh.HUB.rows.clear()
        lh.HUB.air.clear()
        lh.HUB.seen.clear()
        lh.HUB.last.clear()
        lh.HUB.settings["networks"]["tgif"].update({"favs": [{"mode": "DMR", "num": "91"}, {"mode": "DMR", "num": "3100"}],
                                                     "keep": 5})

    def test_last_per_favorite_outlives_keep(self):
        now = int(time.time())
        lh.HUB.ingest("tgif", {"k": "a", "t": now - 100, "call": "W8A", "tg": "3100", "live": False})
        for i in range(8):
            lh.HUB.ingest("tgif", {"k": "b%d" % i, "t": now - 50 + i, "call": "W8B", "tg": "91", "live": False})
        lh.HUB.ingest("tgif", {"k": "x", "t": now, "call": "W8X", "tg": "9999", "live": False})
        self.assertNotIn("a", lh.HUB.rows["tgif"])
        snap = lh.HUB.snapshot()["nets"]["tgif"]
        got = {r["tg"]: r["k"] for r in snap["last"]}
        self.assertEqual(got, {"3100": "a", "91": "b7"})
        self.assertEqual(lh.HUB.snapshot()["nets"]["m17"]["last"], [])

    def test_sweep_and_settings_change(self):
        old = int(time.time()) - lh.LIVE_SWEEP_SEC - 10
        lh.HUB.ingest("tgif", {"k": "a", "t": old, "call": "W8A", "tg": "3100", "live": True})
        lh.HUB.rows["tgif"].clear()
        sweep_later()
        self.assertFalse(lh.HUB.last["tgif"]["3100"]["live"])
        lh.HUB.ingest("tgif", {"k": "b", "t": old, "call": "W8B", "tg": "91", "live": False})
        new = lh._deepcopy(lh.HUB.settings)
        new["networks"]["tgif"]["favs"] = [{"mode": "DMR", "num": "91"}]
        with unittest.mock.patch.object(lh, "start_feeds"):
            lh.apply_settings(new)
        self.assertEqual(list(lh.HUB.last["tgif"]), ["91"])
        new = lh._deepcopy(lh.HUB.settings)
        new["networks"]["tgif"]["url"] = "https://other.invalid"
        with unittest.mock.patch.object(lh, "start_feeds"):
            lh.apply_settings(new)
        self.assertNotIn("tgif", lh.HUB.last)

    def test_stale_on_air_row_ends(self):
        out, since = [], {}
        now = int(time.time())

        class F(lh.M17Feed):
            def __init__(f):
                f.nid = "m17"

            @classmethod
            def board_row(cls, key, info, got, err=""):
                return dict(got)

        def run(**over):
            row = dict({"k": "x", "call": "W1AW", "t": now, "live": True, "tzq": False, "clock": ""}, **over)
            with unittest.mock.patch.object(lh.HUB, "set_board", lambda nid, rows: out.append(rows)):
                F().publish([(("R", "A"), {})], {"R": row}, {}, since)
            return out[-1][0]

        self.assertTrue(run(t=now - 30)["live"])
        since.clear()
        self.assertFalse(run(t=now - lh.LIVE_SWEEP_SEC - 10)["live"])
        since.clear()
        self.assertTrue(run(t=now - 20000, tzq=True)["live"])
        since["x"] = ("W1AW", now - lh.LIVE_SWEEP_SEC - 10)
        self.assertFalse(run()["live"])

    def test_page_orders_favorites(self):
        for bit in ("const FAV_RECENT=300;", "now-(h.r.t||0)<=FAV_RECENT", "on the Favorites page</a>",
                    "favOrder().map(i=>favHtml(items[i],i,now))",
                    "key:{n:(it.nets||[])[0]||'',mode:it.mode,num:it.num,net:it.net||'',module:it.module||''}",
                    "function favEditor(id,nd){", "data-favimp=", "data-favadd=", "data-favdel=", "data-favlinks=",
                    "const GRP=['AllStar','SvxLink','DMR','YSF','D-STAR','P25','NXDN','M17','FCS'];",
                    "const REFG=MODES,seenG={};", "const MODES={ysf:'YSF',fcs:'FCS',dstar:'D-STAR',p25:'P25',nxdn:'NXDN',m17:'M17'};",
                    "v:'m:'+t,label:MODES[t]", "function soloIds(){", "No favorites yet, so nothing is shown",
                    "<h3>All networks</h3>", "feeds:d.feeds,follow:d.follow===true,removed:"):
            self.assertIn(bit, lh.PAGE)
        for gone in ("function ntList", "favSrcPaint", "data-favsrc", "lh_from", "Node Talker", "data-g=", "mi sub"):
            self.assertNotIn(gone, lh.PAGE)


def asl_rec(keyed, keyups, call="WB7TJD", links=3):
    return {"stats": {"node": 53656, "user_node": {"callsign": call, "server": {"Location": "Mesa, Arizona "}},
                      "data": {"keyed": keyed, "totalkeyups": str(keyups), "links": ["1"] * links}},
            "node": {}, "keyups": []}


ASL_KEYED = """<html><body><table class="table table-striped table-sm"> <thead> <th>Node</th> <th>Chart</th>
<th>Callsign</th> <th>Frequency</th> <th>CTCSS</th> <th>Location</th> <th>Connected Nodes</th> </thead> <tbody>
<tr> <td><a href="/stats/51953">51953</a></td> <td><a href="/stats/51953/networkMap">Bubble</a></td>
<td><a href="/stats/byCallsign?callsign=WA5TBB">WA5TBB</td> <td>146.840</td> <td>88.5</td> <td>Lubbock, TX</td>
<td> <a href="/stats/45192">45192</a> <a href="/stats/2288">2288</a> </td> </tr>
<tr> <td><a href="/stats/53101">53101</a></td> <td><a href="/stats/53101/networkMap">Bubble</a></td>
<td><a href="/stats/byCallsign?callsign=GB3MO">GB3MO</td> <td>145.650</td> <td></td> <td>Morecambe, Lancashire, UK</td>
<td> <a href="/stats/53573">53573</a> </td> </tr>
<tr> <td><a href="/stats/515420">515420</a></td> <td><a href="/stats/515420/networkMap">Bubble</a></td>
<td><a href="/stats/byCallsign?callsign=AE5ME">AE5ME</td> <td>147.090 Repeater</td> <td>88.5</td> <td>Claremore, OK</td>
<td> <a href="/stats/3101960">3101960</a> <a href="/stats/3746258">3746258</a> </td> </tr>
</tbody></table></body></html>"""


class AllStarStats(unittest.TestCase):
    def test_node_record(self):
        i = lh.asl_stats_node(asl_rec(True, 4345))
        self.assertEqual(i, {"keyed": True, "keyups": 4345, "call": "WB7TJD", "where": "Mesa, Arizona", "links": 3,
                             "linked": ["1", "1", "1"]})
        for bad in ([], {"stats": "x"}, {"nodes": {}}):
            with self.assertRaises(ValueError):
                lh.asl_stats_node(bad)

    def test_asl_favorites_fill_the_watch_list(self):
        conf = os.path.join(TMP, "nc_asl.conf")
        with open(conf, "w") as fh:
            fh.write("[ASL]\nnetwork_url=https://stats.allstarlink.org/\nHub|2560|\nblank|000000\nHome|4000|\n"
                     "[STFU]\nDisconnect|4000|\nWorld|91|\n")
        fav = lh.read_nc_favorites(conf)
        self.assertEqual(fav["lists"]["ASL"], ["2560", "4000"])
        self.assertEqual(fav["lists"]["STFU"], ["91"])
        s = lh.default_settings()
        with unittest.mock.patch.object(lh, "NC_CONF", conf):
            lh.nc_fill(s, fav)
        self.assertEqual(s["networks"]["aslfav"]["tgs"], "2560, 4000")
        self.assertEqual(s["networks"]["brandmeister"]["tgs"], "91")
        s["networks"]["aslfav"]["favs"].pop(0)
        lh.nc_fill(s, fav)
        self.assertEqual(s["networks"]["aslfav"]["tgs"], "4000")

    def test_page_settings_are_gone(self):
        old = lh.DEFAULT_NETWORKS["aslfav"]
        out = lh.check_network("aslfav", {"reload": 5, "webview": True, "page_url": "https://x.org/", "calls": "W8*",
                                          "all_tgs": True, "crop_x": 4}, old)
        for k in ("reload", "webview", "page_url", "calls", "all_tgs", "crop_x"):
            self.assertNotIn(k, out)
        for nd in lh.DEFAULT_NETWORKS.values():
            self.assertFalse(set(nd) & set(lh.NET_GONE))

    def test_keyed_list(self):
        rows = lh.asl_keyed(ASL_KEYED)
        self.assertEqual(rows, [
            {"node": "51953", "call": "WA5TBB", "where": "Lubbock, TX", "links": ["45192", "2288"]},
            {"node": "53101", "call": "GB3MO", "where": "Morecambe, Lancashire, UK", "links": ["53573"]},
            {"node": "515420", "call": "AE5ME", "where": "Claremore, OK", "links": ["3101960", "3746258"]}])
        self.assertEqual(lh.asl_keyed(ASL_KEYED.split("<tbody>")[0] + "<tbody></tbody></table>"), [])
        with self.assertRaises(ValueError):
            lh.asl_keyed("<html><table><tr><th>Call</th></tr></table></html>")
        self.assertEqual((lh.echo_node("927382"), lh.echo_node("4"), lh.echo_node("0"), lh.echo_node("1234567")),
                         ("3927382", "3000004", "", ""))

    def test_feed_reads_the_keyed_list(self):
        lh.HUB.settings = lh.default_settings()
        lh.HUB.rows.clear()
        hub = asl_rec(False, 10, "W2ECR")
        hub["stats"]["data"]["links"] = ["51953", "3927382"]
        replies = {"45192": hub, "53573": asl_rec(False, 5, "NWAG")}
        page = {"html": ASL_KEYED}
        asked = []

        def get(url, timeout=20):
            asked.append(url)
            return replies[url.rsplit("/", 1)[1]]

        def text(url, accept, timeout=15):
            asked.append(url)
            return page["html"]
        favs = [{"mode": "ASL", "num": "45192", "label": "ECR"}, {"mode": "ASL", "num": "53573", "label": "NWAG Hub"},
                {"mode": "EchoLink", "num": "927382", "label": "ECR Echo"},
                {"mode": "EchoLink", "num": "746258", "label": "KC Wide"}]
        nd = dict(lh.DEFAULT_NETWORKS["aslfav"], favs=favs, url="https://asl.invalid/", poll=3)
        nd["tgs"] = lh.own_tgs(nd)
        self.assertEqual(nd["tgs"], "45192, 53573, 3927382, 3746258")
        feed = lh.AslStatsFeed("aslfav", nd)
        feed.stopping.wait = lambda s=None: time.sleep(0.02)
        rows = lambda: {(r["tg"], r["src"] if "src" in r else ""): r for r in lh.HUB.rows.get("aslfav", {}).values()}
        with unittest.mock.patch.object(lh, "http_get_json", side_effect=get), \
                unittest.mock.patch.object(lh, "http_get_text", side_effect=text):
            feed.start()
            try:
                self.assertTrue(wait_for(lambda: len(rows()) >= 4))
                page["html"] = ASL_KEYED.split("<tbody>")[0] + "<tbody></tbody></table>"
                self.assertTrue(wait_for(lambda: not any(r["live"] for r in rows().values())))
            finally:
                feed.stop()
                feed.join(5)
        got = rows()
        self.assertEqual(set(got), {("45192", "51953"), ("53573", "53101"), ("3927382", "51953"), ("3746258", "515420")})
        ecr = got[("45192", "51953")]
        self.assertEqual((ecr["call"], ecr["name"], ecr["tgname"], ecr["via"]), ("WA5TBB", "Lubbock, TX", "ECR", "node 51953"))
        self.assertGreaterEqual(ecr["dur"], 1)
        self.assertEqual(got[("3927382", "51953")]["via"], "through AllStar 45192")
        self.assertEqual(got[("3746258", "515420")]["tgname"], "KC Wide")
        self.assertTrue(all(u.startswith("https://asl.invalid/") for u in asked))
        self.assertIn("https://asl.invalid/stats/keyed", asked)
        self.assertEqual(lh.HUB.status["aslfav"]["state"], "live")

    def test_key_ups_between_checks_when_not_on_the_list(self):
        lh.HUB.settings = lh.default_settings()
        lh.HUB.rows.clear()
        replies = {"2560": asl_rec(False, 5, "HUB")}
        feed = lh.AslStatsFeed("aslfav", dict(lh.DEFAULT_NETWORKS["aslfav"], tgs="2560", url="https://asl.invalid"))
        feed.stopping.wait = lambda s=None: time.sleep(0.02)
        empty = ASL_KEYED.split("<tbody>")[0] + "<tbody></tbody></table>"
        with unittest.mock.patch.object(lh, "http_get_json", side_effect=lambda u, timeout=20: replies["2560"]), \
                unittest.mock.patch.object(lh, "http_get_text", return_value=empty), \
                unittest.mock.patch.object(lh, "ASL_RECORD_EVERY", 0.05):
            feed.start()
            try:
                time.sleep(0.2)
                replies["2560"] = asl_rec(False, 8, "HUB")
                self.assertTrue(wait_for(lambda: lh.HUB.rows.get("aslfav")))
            finally:
                feed.stop()
                feed.join(5)
        r = list(lh.HUB.rows["aslfav"].values())[0]
        self.assertEqual((r["call"], r["tg"], r["name"], r["live"]), ("HUB", "2560", "3 key-ups between checks", False))

    def test_echolink_favorites_join_the_allstar_list(self):
        conf = os.path.join(TMP, "nc_echo.conf")
        with open(conf, "w") as fh:
            fh.write("[ASL]\nECR|45192\n[ECHO]\nnetwork_url=\nECR|927382\nWØFH-L KC Wide|746258\nblank|000000\n")
        fav = lh.read_nc_favorites(conf)
        s = lh.default_settings()
        with unittest.mock.patch.object(lh, "NC_CONF", conf):
            lh.nc_fill(s, fav)
            self.assertEqual(s["networks"]["aslfav"]["tgs"], "45192, 3927382, 3746258")
            old = lh.default_settings()
            old["favs_filled"] = True
            old["favs_more"] = ["FCS"]
            old["networks"]["aslfav"]["favs"] = [{"mode": "ASL", "num": "45192", "module": "", "net": "", "label": "ECR",
                                                  "links": []}]
            with unittest.mock.patch.object(lh, "log_event") as ev:
                self.assertTrue(lh.fill_favs_once(old))
                self.assertFalse(lh.fill_favs_once(old))
            self.assertIn("Favorites: EchoLink filled once from Node Controller (2 added)", [c.args[0] for c in ev.call_args_list])
        self.assertEqual(old["networks"]["aslfav"]["tgs"], "45192, 3927382, 3746258")
        self.assertEqual(old["favs_more"], ["FCS", "EchoLink"])
        out = lh.check_net_favs(old["networks"]["aslfav"]["favs"], "AllStar")
        self.assertEqual([(f["mode"], f["num"]) for f in out], [("ASL", "45192"), ("EchoLink", "927382"), ("EchoLink", "746258")])
        body, err = lh.fav_body(lh.fav_full(out[1]), None, None)
        self.assertEqual(body, {"action": "connect", "mode": "EchoLink", "node": "927382", "name": "ECR"})

    def test_no_nodes_needs_setup(self):
        lh.HUB.settings = lh.default_settings()
        feed = lh.AslStatsFeed("aslfav", dict(lh.DEFAULT_NETWORKS["aslfav"], tgs=""))
        feed.run()
        self.assertEqual(lh.HUB.status["aslfav"]["state"], "setup")

    def test_types_and_tabs(self):
        self.assertIs(lh.FEED_CLASSES["aslnodes"], lh.AslStatsFeed)
        s = lh.default_settings()["networks"]
        self.assertEqual(s["aslfav"]["nc_lists"], ["ASL"])


class OldDefaults(unittest.TestCase):
    def load(self, nets):
        with open(lh.CONF_PATH, "w") as fh:
            json.dump({"networks": nets, "slots": lh.DEFAULT_SLOTS}, fh)
        try:
            return lh.load_settings()["networks"]
        finally:
            os.remove(lh.CONF_PATH)

    def test_untouched_old_defaults_move(self):
        n = self.load({"tgif": {"type": "html", "url": "https://prime.tgif.network/lastheard.php", "tgs": "91"},
                       "hamsunited": {"name": "Hams United", "type": "json", "url": "", "enabled": False}})
        self.assertEqual((n["tgif"]["type"], n["tgif"]["url"], n["tgif"]["tgs"]),
                         ("tgif", "https://prime.tgif.network", ""))
        self.assertEqual((n["hamsunited"]["type"], n["hamsunited"]["name"], n["hamsunited"]["enabled"]),
                         ("hu", "Ham United", False))
        self.assertEqual(n["hamsunited"]["url"], "https://hamunited.com/pages/home_live_data.php")

    def test_changed_settings_stay(self):
        n = self.load({"tgif": {"type": "html", "url": "https://example.org/lh"},
                       "hamsunited": {"name": "My Room", "type": "json", "url": ""},
                       "asl3": {"node": "652701"}, "mynode": {"type": "asl3", "node": "652701"}})
        self.assertEqual((n["tgif"]["type"], n["tgif"]["url"]), ("html", "https://example.org/lh"))
        self.assertEqual((n["hamsunited"]["type"], n["hamsunited"]["name"]), ("hu", "My Room"))
        self.assertNotIn("asl3", n)
        self.assertNotIn("mynode", n)
        n = self.load({"hamsunited": {"type": "json", "url": "https://example.org/x.json"}})
        self.assertEqual(n["hamsunited"]["type"], "json")

    def test_time_zone_setting_is_checked(self):
        old = lh.DEFAULT_NETWORKS["hamsunited"]
        self.assertEqual(lh.check_network("hamsunited", {"tz": "America/New_York"}, old)["tz"], "America/New_York")
        for bad in ("../etc/passwd", "/etc/x", "a b", "x;y"):
            with self.assertRaises(lh.SettingsError):
                lh.check_network("hamsunited", {"tz": bad}, old)


class NoWebView(unittest.TestCase):
    def test_pages_are_not_framed(self):
        self.assertIn("frame-src 'none';", lh._csp("n"))
        self.assertIn("frame-ancestors 'none'", lh._csp("n"))
        for gone in ("page_origin", "frame_origins", "shows_page"):
            self.assertFalse(hasattr(lh, gone), gone)

    def test_old_web_view_settings_are_dropped(self):
        with open(lh.CONF_PATH, "w") as fh:
            json.dump({"networks": {"hamsunited": {"webview": True, "page_url": "https://hamunited.com/", "page_w": 1300,
                                                   "crop_x": 56, "reload": 60, "calls": "W8*", "all_tgs": True}}}, fh)
        try:
            n = lh.load_settings()["networks"]["hamsunited"]
        finally:
            os.remove(lh.CONF_PATH)
        self.assertFalse(set(n) & set(lh.NET_GONE))

    def test_unknown_type_needs_setup(self):
        old = lh.HUB.settings
        lh.HUB.settings = lh.default_settings()
        lh.HUB.settings["networks"]["custom"] = dict(lh.DEFAULT_NETWORKS["tgif"], type="nope")
        try:
            with unittest.mock.patch.object(lh.Feed, "start"), unittest.mock.patch.object(lh.TgifFeed, "start"):
                lh.start_feeds()
            self.assertNotIn("custom", lh.FEEDS)
            self.assertEqual(lh.HUB.status["custom"]["state"], "setup")
        finally:
            for nid in list(lh.FEEDS):
                lh.FEEDS.pop(nid)
            lh.HUB.settings = old


NC_SAMPLE = """# asl_dvs.conf
[CONFIG]
port=8080
[STFU]
network_url=https://hose.brandmeister.network/
Ohio|3139|
blank|000000
Disconnect|4000|
World|91|
[DMR]
blank|000000
Local|9|
Ohio again|3139|
[DMR_SERVERS]
TGIF|passw0rd|tgif.network:62031|https://tgif.network/activetg.php
TGIF Two|secret|prime.tgif.network:62031|
FreeDMR|passw0rd|freedmr.example.com:62031|
[DMR_TGIF]
Hams|31665|
Parrot|9990|
[DMR_TGIF_TWO]
Ohio|31665|
Net|31339|
[DMR_FREEDMR]
Free|2350|
[XLX]
blank|000000
"""


class NodeControllerFavorites(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(TMP, "asl_dvs.conf")
        with open(self.path, "w") as fh:
            fh.write(NC_SAMPLE)
        self.fav = lh.read_nc_favorites(self.path)

    def test_read_lists_and_skip(self):
        self.assertEqual(self.fav["lists"]["STFU"], ["3139", "91"])
        self.assertEqual(self.fav["lists"]["DMR"], ["9", "3139"])
        self.assertEqual([x["name"] for x in self.fav["servers"]], ["TGIF", "TGIF Two", "FreeDMR"])
        self.assertNotIn("password", json.dumps(self.fav))
        self.assertNotIn("passw0rd", json.dumps(self.fav))
        self.assertIsNone(lh.read_nc_favorites(os.path.join(TMP, "missing.conf")))

    def test_every_tgif_server_and_the_dmr_list(self):
        self.assertEqual(lh.nc_numbers(self.fav, ["NET_TGIF", "DMR"]), ["31665", "9990", "31339", "9", "3139"])
        self.assertEqual(lh.nc_numbers(self.fav, ["TGIF"]), ["31665", "9990", "31339"])
        self.assertEqual(lh.nc_numbers(self.fav, ["STFU"]), ["3139", "91"])
        self.assertEqual(lh.nc_numbers(self.fav, ["DMR_FREEDMR"]), ["2350"])
        self.assertEqual(lh.nc_numbers(self.fav, ["NET_FREEDMR"]), [])
        self.assertEqual(lh.nc_numbers(None, ["STFU"]), [])
        ids = [c["id"] for c in lh.nc_choices(self.fav)]
        self.assertEqual(ids, ["STFU", "DMR", "ASL", "NET_TGIF", "DMR_TGIF", "DMR_TGIF_TWO"])

    def test_watch_list_is_each_networks_own_favorites(self):
        s = lh.default_settings()
        s["networks"]["hamsunited"]["tgs"] = "1"
        with unittest.mock.patch.object(lh, "NC_CONF", self.path):
            self.assertTrue(lh.nc_fill(s, self.fav))
            n = s["networks"]
            for nid, nd in n.items():
                want = [] if nd["type"] in lh.BOARD_TYPES else list(dict.fromkeys(str(f["num"]).upper() for f in nd["favs"]))
                self.assertEqual(lh.split_list(nd["tgs"]), want, nid)
            self.assertEqual(n["hamsunited"]["tgs"], "1, 3100, 91")
            self.assertFalse(lh.nc_fill(s, self.fav))
            n["tgif"]["favs"] = [{"mode": "DMR", "num": "777", "module": "", "net": "", "label": "x", "links": []}]
            self.assertTrue(lh.nc_fill(s, self.fav))
            self.assertEqual(n["tgif"]["tgs"], "777")
        s["networks"]["brandmeister"]["tgs"] = "1"
        with unittest.mock.patch.object(lh, "NC_CONF", os.path.join(TMP, "missing.conf")):
            self.assertTrue(lh.nc_fill(s))
            self.assertFalse(lh.nc_fill(s))

    def test_tgif_and_ham_united_start_with_favorites_once(self):
        s = lh.default_settings()
        s["networks"]["tgif"]["favs"] = [{"mode": "DMR", "num": "9990", "module": "", "net": "TGIF", "label": "P", "links": []}]
        with unittest.mock.patch.object(lh, "NC_CONF", os.path.join(TMP, "missing.conf")):
            self.assertTrue(lh.nc_fill(s))
        n = s["networks"]
        self.assertTrue(s["seeded"])
        self.assertEqual([f["num"] for f in n["tgif"]["favs"]], ["9990"])
        self.assertEqual([(f["num"], f["label"], f["net"]) for f in n["hamsunited"]["favs"]],
                         [("1", "HU-DMR Main", ""), ("3100", "USA", ""), ("91", "Worldwide", "")])
        self.assertEqual(n["hamsunited"]["tgs"], "1, 3100, 91")
        n["hamsunited"]["favs"] = []
        n["tgif"]["favs"] = []
        lh.nc_fill(s, self.fav)
        self.assertEqual((n["hamsunited"]["favs"], n["tgif"]["favs"]), ([], []))
        s = lh.default_settings()
        s["favs_filled"] = True
        lh.nc_fill(s, self.fav)
        self.assertEqual([(f["num"], f["net"]) for f in s["networks"]["tgif"]["favs"]], [("31665", "TGIF")])
        lh.write_settings(s)
        try:
            self.assertTrue(lh.load_settings()["seeded"])
        finally:
            os.remove(lh.CONF_PATH)
        self.assertTrue(lh.check_settings(lh.public_settings(s), s)["seeded"])

    def test_unknown_names_are_blank(self):
        self.assertEqual(lh.no_unknown("Unknown"), "")
        self.assertEqual(lh.no_unknown("Glenn"), "Glenn")

    def test_old_talkgroup_fields_are_dropped(self):
        with open(lh.CONF_PATH, "w") as fh:
            json.dump({"networks": {"brandmeister": {"tgs": "91, 3100", "nc_lists": []},
                                    "tgif": {"tgs": "", "nc_lists": [], "all_tgs": True},
                                    "svxlink": {"tgs": "", "calls": "W8*"}},
                       "slots": lh.DEFAULT_SLOTS}, fh)
        try:
            n = lh.load_settings()["networks"]
        finally:
            os.remove(lh.CONF_PATH)
        self.assertEqual((n["brandmeister"]["nc_lists"], n["brandmeister"]["tgs"]), (["STFU"], ""))
        self.assertEqual(n["tgif"]["nc_lists"], ["NET_TGIF", "DMR"])
        for nid in ("brandmeister", "tgif", "svxlink"):
            self.assertNotIn("all_tgs", n[nid])
            self.assertNotIn("calls", n[nid])

    def test_choices_are_checked(self):
        old = lh.DEFAULT_NETWORKS["tgif"]
        self.assertEqual(lh.check_network("tgif", {"nc_lists": ["tgif", "DMR", "DMR", "NET_TGIF"]}, old)["nc_lists"],
                         ["NET_TGIF", "DMR"])
        for bad in ("STFU", ["a b"], ["x" * 50], [1, "../x"], ["DMR"] * 21):
            with self.assertRaises(lh.SettingsError):
                lh.check_network("tgif", {"nc_lists": bad}, old)

    def test_settings_info_lists_them(self):
        with unittest.mock.patch.object(lh, "NC_CONF", self.path):
            info = lh.settings_info()
        self.assertTrue(info["nc"]["found"])
        self.assertEqual(info["nc"]["lists"][0], {"id": "STFU", "label": "STFU (BrandMeister)", "tgs": ["3139", "91"]})
        with unittest.mock.patch.object(lh, "NC_CONF", os.path.join(TMP, "missing.conf")):
            self.assertFalse(lh.settings_info()["nc"]["found"])


NC_SERVERS = """[STFU]
World|91|
[DMR_SERVERS]
TGIF|x|tgif.network:62031|https://tgif.network/activetg.php
TGIF Backup|x|prime.tgif.network:62031|
DMR+|passw0rd|87.98.234.22:62030|
BrandMeister US|x|3103.master.brandmeister.network:62031|
AmComm|passw0rd|amcomm.example.com:62031|
ORM|passw0rd|orm.example.com:62031|
Club|x|dmr.myclub.org:62031|https://myclub.org/lh
Club 2|x|dmr2.myclub.org:62031|
[DMR_BRANDMEISTER_US]
Ohio|3139|
[DMR_DMRPLUS]
Plus|262|
[DMR_CLUB_2]
Club|1234|
"""


class DmrTabs(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(TMP, "asl_dvs_tabs.conf")
        with open(self.path, "w") as fh:
            fh.write(NC_SERVERS)
        self.fav = lh.read_nc_favorites(self.path)

    def test_groups_merge_doubles_and_skip_placeholders(self):
        g = lh.nc_groups(self.fav)
        self.assertEqual(list(g), ["tgif", "dmrplus", "brandmeister", "myclub"])
        self.assertEqual([x["name"] for x in g["tgif"]["servers"]], ["TGIF", "TGIF Backup"])
        self.assertEqual([x["name"] for x in g["myclub"]["servers"]], ["Club", "Club 2"])
        self.assertEqual((g["dmrplus"]["label"], g["myclub"]["url"]), ("DMR+", "https://myclub.org/lh"))
        self.assertEqual(g["brandmeister"]["url"], "https://brandmeister.network/?page=lh")

    def test_one_address_is_one_network_and_ham_united_uses_its_own_tab(self):
        fav = {"lists": {"DMR_HAM_UNITED": ["9990"], "DMR_HAM_UNITED_2": ["320"]},
               "servers": [{"name": "Ham United", "address": "104.251.223.142:62031", "url": "hamunited.com"},
                           {"name": "Ham United 2", "address": "104.251.223.142:62031", "url": "hamunited.com"},
                           {"name": "Club A", "address": "10.9.8.7:62031", "url": ""},
                           {"name": "Club B", "address": "10.9.8.7:62031", "url": ""}]}
        g = lh.nc_groups(fav)
        self.assertEqual(list(g), ["hamunited", "cluba"])
        self.assertEqual([x["name"] for x in g["hamunited"]["servers"]], ["Ham United", "Ham United 2"])
        self.assertEqual([x["name"] for x in g["cluba"]["servers"]], ["Club A", "Club B"])
        s = lh.default_settings()
        s["networks"]["dmr-hamunited"] = lh.nc_network({"id": "hamunited", "label": "Ham United", "url": ""},
                                                        lh.DEFAULT_NETWORKS["hamsunited"])
        s["networks"]["dmr-hamunited2"] = lh.nc_network({"id": "hamunited2", "label": "Ham United 2", "url": ""},
                                                         lh.DEFAULT_NETWORKS["hamsunited"])
        s["slots"] = ["dmr-hamunited2", "tgif", "", ""]
        lh.nc_fill(s, fav)
        n = s["networks"]
        self.assertEqual([k for k in n if k.startswith("dmr-")], ["dmr-cluba"])
        self.assertEqual(s["slots"], ["", "tgif", "", ""])
        self.assertEqual([x["name"] for x in lh.tune_plan("hamsunited", n["hamsunited"], fav)["servers"]],
                         ["Ham United", "Ham United 2"])

    def test_system_x_and_quadnet_read_their_fdmr_dashboards(self):
        fav = {"lists": {"DMR_SYSTEM-X": ["91"], "DMR_QUADNET": ["320"]},
               "servers": [{"name": "System-X", "address": "usa.freestar.network:62031",
                            "url": "https://dmr.freestar.network/dashboard"},
                           {"name": "QuadNet", "address": "quadnet2.ddns.net:62031",
                            "url": "https://openquad.net/last.php"}]}
        s = lh.default_settings()
        lh.nc_fill(s, fav)
        n = s["networks"]
        self.assertEqual((n["dmr-freestar"]["type"], n["dmr-freestar"]["url"]),
                         ("fdmr", "https://dmr.freestar.network/dashboard"))
        self.assertEqual((n["dmr-quadnet"]["type"], n["dmr-quadnet"]["url"]),
                         ("fdmr", "https://quadnet2.ddns.net/dashboard/"))
        self.assertEqual(lh.fdmr_ws_urls(n["dmr-quadnet"])[0], "wss://quadnet2.ddns.net/wss/")
        n["dmr-quadnet"].update(type="json", url="")
        n["dmr-freestar"].update(type="json", url="https://mine.example/lh.json")
        self.assertTrue(lh.nc_fill(s, fav))
        self.assertEqual(n["dmr-quadnet"]["type"], "fdmr")
        self.assertEqual((n["dmr-freestar"]["type"], n["dmr-freestar"]["url"]), ("json", "https://mine.example/lh.json"))
        self.assertEqual(lh.group_feed({"id": "quadnet", "servers": []}), None)
        self.assertEqual(lh.group_feed({"id": "myclub", "servers": []}), None)

    STAR = {"lists": {"DMR_SYSTEM-X": ["91"], "DMR_FREEDMR": ["235"], "DMR_CLUB": ["1"]},
            "servers": [{"name": "System-X", "address": "usa.freestar.network:62031",
                         "url": "https://dmr.freestar.network/dashboard"},
                        {"name": "FreeDMR", "address": "dmr.freedmr.test:62031", "url": ""},
                        {"name": "Club", "address": "dmr.myclub.org:62031", "url": ""}]}
    HU_ZONE = "America/Chicago"

    def heard_on_a_utc_site(self, nd):
        feed = lh.FdmrFeed("dmr-freestar", nd)
        out = []
        feed.emit_many = out.extend
        feed.offset, feed.seen, feed.live, feed.done, feed.first, feed.last_active = None, set(), {}, [], True, None
        day, clock = site_clock(0, 60)
        now = time.time()
        feed.handle(fdmr_classic([(day, clock, "K2HZE", "3136665", "Tom", "31777", "DX-LINK", "3")]), now)
        return [(r["call"], abs(r["t"] - (now - 60)) <= 2) for r in out]

    def test_a_new_network_learns_its_site_clock(self):
        s = lh.default_settings()
        lh.nc_fill(s, self.STAR)
        n = s["networks"]
        self.assertEqual([(k, n[k]["type"], n[k]["tz"]) for k in n if k.startswith("dmr-")],
                         [("dmr-freestar", "fdmr", ""), ("dmr-freedmr", "html", ""), ("dmr-myclub", "json", "")])
        self.assertEqual(self.heard_on_a_utc_site(n["dmr-freestar"]), [("K2HZE", True)])
        for gid in ("quadnet", "amcomm", "adn"):
            nd = lh.nc_network({"id": gid, "label": gid, "servers": [{"address": "dmr.example.org:62031"}]},
                               lh.DEFAULT_NETWORKS["hamsunited"])
            self.assertEqual((nd["type"], nd["tz"]), ("fdmr", ""), gid)
        bm = lh.nc_network({"id": "brandmeister", "label": "BrandMeister"}, lh.DEFAULT_NETWORKS["brandmeister"])
        self.assertNotIn("tz", bm)

    def test_ham_united_keeps_its_zone(self):
        for gid in ("hamunited", "hamsunited"):
            nd = lh.nc_network({"id": gid, "label": "Ham United", "url": ""}, lh.DEFAULT_NETWORKS["hamsunited"])
            self.assertEqual(nd["tz"], self.HU_ZONE)
            nd["auto"] = True
            self.assertFalse(lh.clear_old_zones({"networks": {"x": nd}}))
            self.assertEqual(nd["tz"], self.HU_ZONE)
        s = lh.default_settings()
        lh.nc_fill(s, {"lists": {}, "servers": [{"name": "Ham United", "address": "hamunited.com:62031", "url": ""}]})
        self.assertEqual(s["networks"]["hamsunited"]["tz"], self.HU_ZONE)
        self.assertEqual([k for k in s["networks"] if k.startswith("dmr-")], [])

    def saved(self, **change):
        s = lh.default_settings()
        lh.nc_fill(s, self.STAR)
        for nid in ("dmr-freestar", "dmr-freedmr", "dmr-myclub"):
            s["networks"][nid]["tz"] = self.HU_ZONE
        s["networks"]["dmr-freestar"].update(change)
        with open(lh.CONF_PATH, "w") as fh:
            json.dump(s, fh)
        try:
            return lh.load_settings()
        finally:
            os.remove(lh.CONF_PATH)

    def test_a_saved_network_loses_the_zone_it_was_given(self):
        for fav in (self.STAR, None):
            s = self.saved()
            n = s["networks"]
            self.assertEqual(self.heard_on_a_utc_site(n["dmr-freestar"]), [])
            with unittest.mock.patch.object(lh, "NC_CONF", os.path.join(TMP, "missing.conf")):
                self.assertTrue(lh.nc_fill(s, fav))
                self.assertFalse(lh.nc_fill(s, fav))
            self.assertEqual([n[k]["tz"] for k in ("dmr-freestar", "dmr-freedmr", "dmr-myclub")], ["", "", ""])
            self.assertEqual([n[k]["auto"] for k in ("dmr-freestar", "dmr-freedmr", "dmr-myclub")], [True] * 3)
            self.assertEqual(n["hamsunited"]["tz"], self.HU_ZONE)
            self.assertEqual(self.heard_on_a_utc_site(n["dmr-freestar"]), [("K2HZE", True)])

    def test_a_saved_network_with_no_feed_yet_gets_one_that_learns(self):
        s = self.saved(type="json", url="")
        self.assertTrue(lh.nc_fill(s, self.STAR))
        nd = s["networks"]["dmr-freestar"]
        self.assertEqual((nd["type"], nd["tz"]), ("fdmr", ""))

    def test_a_zone_the_user_picked_stays(self):
        for zone, auto in (("America/New_York", False), ("UTC", False), (self.HU_ZONE, False), ("UTC", True)):
            s = self.saved(tz=zone, auto=auto)
            lh.nc_fill(s, self.STAR)
            self.assertEqual(s["networks"]["dmr-freestar"]["tz"], zone, (zone, auto))
        cur = lh.default_settings()
        lh.nc_fill(cur, self.STAR)
        body = lh.public_settings(cur)
        body["networks"]["dmr-freestar"]["tz"] = self.HU_ZONE
        new = lh.check_settings(body, cur)
        lh.nc_fill(new, self.STAR)
        nd = new["networks"]["dmr-freestar"]
        self.assertEqual((nd["tz"], nd["auto"]), (self.HU_ZONE, False))

    def test_a_tab_for_each_network(self):
        s = lh.default_settings()
        p = unittest.mock.patch.object(lh, "NC_CONF", self.path)
        p.start()
        self.addCleanup(p.stop)
        self.assertTrue(lh.nc_fill(s, self.fav))
        n = s["networks"]
        self.assertEqual(n["brandmeister"]["name"], "STFU")
        self.assertEqual(n["brandmeister"]["tgs"], "91")
        self.assertEqual([k for k in n if k.startswith("dmr-")], ["dmr-dmrplus", "dmr-brandmeister", "dmr-myclub"])
        self.assertNotIn("dmr-tgif", n)
        bm = n["dmr-brandmeister"]
        self.assertEqual((bm["name"], bm["type"]), ("BrandMeister", "bm"))
        plus = n["dmr-dmrplus"]
        self.assertEqual((plus["name"], plus["auto"]), ("DMR+", True))
        self.assertEqual(n["dmr-myclub"]["type"], "json")
        for nd in n.values():
            self.assertFalse(set(nd) & set(lh.NET_GONE))
            self.assertEqual(nd["tgs"], lh.own_tgs(nd))
        self.assertEqual(s["slots"], lh.DEFAULT_SLOTS)
        self.assertFalse(lh.nc_fill(s, self.fav))

    def test_removed_tabs_stay_away_and_a_gone_server_goes(self):
        cur = lh.default_settings()
        lh.nc_fill(cur, self.fav)
        cur["slots"] = ["brandmeister", "dmr-myclub", "aslfav", "hamsunited"]
        body = lh.public_settings(cur)
        del body["networks"]["dmr-dmrplus"]
        del body["networks"]["dmr-myclub"]
        body["slots"] = ["brandmeister", "tgif", "aslfav", "hamsunited"]
        body["removed"] = ["dmr-dmrplus"]
        new = lh.check_settings(body, cur)
        self.assertNotIn("dmr-dmrplus", new["networks"])
        self.assertIn("dmr-myclub", new["networks"])
        self.assertEqual(new["nc_skip"], ["dmrplus"])
        self.assertFalse(lh.nc_fill(new, self.fav))
        self.assertNotIn("dmr-dmrplus", new["networks"])
        new["slots"] = ["brandmeister", "dmr-myclub", "aslfav", "hamsunited"]
        gone = dict(self.fav, servers=[x for x in self.fav["servers"] if "club" not in x["name"].lower()])
        self.assertTrue(lh.nc_fill(new, gone))
        self.assertNotIn("dmr-myclub", new["networks"])
        self.assertEqual(new["slots"], ["brandmeister", "", "aslfav", "hamsunited"])
        again = lh.check_settings(dict(lh.public_settings(new), nc_skip=[]), new)
        self.assertEqual(again["nc_skip"], [])

    def test_an_edited_tab_is_kept(self):
        cur = lh.default_settings()
        lh.nc_fill(cur, self.fav)
        body = lh.public_settings(cur)
        body["networks"]["dmr-myclub"]["name"] = "My club"
        new = lh.check_settings(body, cur)
        self.assertFalse(new["networks"]["dmr-myclub"]["auto"])
        gone = dict(self.fav, servers=[])
        lh.nc_fill(new, gone)
        self.assertIn("dmr-myclub", new["networks"])

    def test_overview_can_show_fewer_than_four(self):
        cur = lh.default_settings()
        body = lh.public_settings(cur)
        body["slots"] = ["", "tgif", "", ""]
        self.assertEqual(lh.check_settings(body, cur)["slots"], ["", "tgif", "", ""])
        for bad in (["", "", "", ""], ["tgif", "nope", "", ""], ["tgif", "", ""], ["tgif", None, "", ""]):
            body["slots"] = bad
            with self.assertRaises(lh.SettingsError):
                lh.check_settings(body, cur)
        cur["slots"] = ["", "dmr-x", "", ""]
        cur["networks"]["dmr-x"] = {"auto": True, "nc_group": "x", "type": "json"}
        lh.nc_networks(cur, {"lists": {}, "servers": []})
        self.assertEqual(cur["slots"], lh.DEFAULT_SLOTS)

    def test_old_brandmeister_name_becomes_stfu(self):
        with open(lh.CONF_PATH, "w") as fh:
            json.dump({"networks": {"brandmeister": {"name": "BrandMeister"}, "tgif": {"name": "My TGIF"}},
                       "slots": lh.DEFAULT_SLOTS}, fh)
        try:
            n = lh.load_settings()["networks"]
        finally:
            os.remove(lh.CONF_PATH)
        self.assertEqual((n["brandmeister"]["name"], n["tgif"]["name"]), ("STFU", "My TGIF"))


class FakeNC(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, key):
        super().__init__(("127.0.0.1", 0), FakeNCHandler)
        self.key = key
        self.got = []
        self.status = {"page": "DMR", "fav": "31665", "server": "TGIF Two", "address": "prime.tgif.network:62031"}
        self.code = 200
        self.unknown = False
        self.ntstatus = {"mode": "DMR", "target": "DMR|TGIF Two|31665", "tune": "31665", "name": "Hams",
                         "nc": False, "node": "1999", "links": ["2560"]}


class FakeNCHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if self.path != "/api/local/action" or self.server.code == 404:
            self.send_response(404)
            self.end_headers()
            return
        if self.headers.get("X-ASL-DVS-Local-Key") != self.server.key:
            out, code = {"ok": False, "message": "Forbidden"}, 403
        else:
            d = json.loads(raw)
            self.server.got.append(d)
            if d.get("action") == "dvs-status":
                out, code = {"ok": True, "message": json.dumps(self.server.status)}, 200
            elif d.get("action") == "tune-status":
                out, code = {"ok": True, "message": json.dumps(self.server.ntstatus)}, 200
            elif d.get("action") == "fav-tune" and d.get("num") == "666":
                out, code = {"ok": False, "error": "Recording in progress", "message": "Recording in progress"}, 400
            elif d.get("action") == "fav-tune":
                out, code = {"ok": True, "message": "Tuned %s" % d.get("label")}, 200
            elif d.get("action") == "svx-tune" and self.server.unknown:
                out, code = {"ok": False, "message": "Unknown local action 'svx-tune'"}, 400
            elif d.get("tg") == "666":
                out, code = {"ok": False, "message": "Recording in progress"}, 400
            else:
                out, code = {"ok": True, "message": "Tuned %s" % (d.get("tg") or d.get("node"))}, 200
        body = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


NT_SAMPLE = """# nodetalker_favorites.conf
[CONFIG]
callsign=N0CALL
[DMR_SERVERS]
TGIF Two|secret|prime.tgif.network:62031|
Ham United|pw|dmr.hamunited.com:62031|
[DMR_TGIF_TWO]
Hams|31665|
Parrot|9990|rx=-3
[DMR_HAM_UNITED]
Hams|31665|
[DMR_NOWHERE]
Lost|1234|
[STFU]
World|91|
Disconnect|4000|
blank|000000
[ASL]
Hub|2560|
Hub again|2560|
[ECHO]
Echo test|9999|
[SVX]
Chat|240|
[YSF]
America Link|US-AMERICA|
[DSTAR]
Ref 1|REF001CL|
[M17]
M17 USA|M17-USA|C|1.2.3.4
[ZELLO]
Ham Radio|ham radio channel|
[STRANGE]
Odd|5|
"""


class FavoritesCase(unittest.TestCase):
    def setUp(self):
        self.conf = os.path.join(TMP, "nc_favorites.conf")
        with open(self.conf, "w") as fh:
            fh.write(NT_SAMPLE)
        self.keyp = os.path.join(TMP, "local_api.key")
        if os.path.exists(self.keyp):
            os.remove(self.keyp)
        self.missing = os.path.join(TMP, "no-such-asl_dvs.conf")
        self.p = [unittest.mock.patch.object(lh, "NC_CONF", self.conf),
                  unittest.mock.patch.object(lh, "NC_KEY_PATH", self.keyp)]
        for p in self.p:
            p.start()
        lh._TUNE_LAST[0] = -1e9
        lh._TUNE_STATUS["at"] = -1e9
        lh.HUB.settings = lh.default_settings()
        lh.nc_fill(lh.HUB.settings)

    def tearDown(self):
        for p in self.p:
            p.stop()
        os.environ.pop("LASTHEARD_NC_PORT", None)

    def fake(self):
        nc = FakeNC(lh.nc_local_key())
        threading.Thread(target=nc.serve_forever, daemon=True).start()
        self.addCleanup(nc.server_close)
        self.addCleanup(nc.shutdown)
        os.environ["LASTHEARD_NC_PORT"] = str(nc.server_address[1])
        return nc

    def index(self, mode, num, net=""):
        items = lh.net_fav_items(lh.HUB.settings)
        return [k for k, i in enumerate(items) if (i["mode"], i["num"], i["net"]) == (mode, num, net)][0]

    def test_defaults(self):
        self.assertEqual(lh.check_favs({"source": "x", "column": 0}), {"column": True, "w": 0, "fs": 100})
        self.assertEqual(lh.check_favs("no"), dict(lh.DEFAULT_FAVS, w=0, fs=100))
        self.assertFalse(hasattr(lh, "fav_source"))

    def test_column_look(self):
        self.assertEqual(lh.check_favs({"column": False, "w": 300, "fs": 120}),
                         {"column": False, "w": 300, "fs": 120})
        self.assertEqual(lh.check_look({"w": 50, "fs": 500}), {"w": 140, "fs": 150})
        self.assertEqual(lh.check_look({"w": 9999, "fs": 1}), {"w": 480, "fs": 70})
        self.assertEqual(lh.check_look({"w": -5, "fs": "big"}), {"w": 0, "fs": 100})
        self.assertEqual(lh.check_look({"w": True, "fs": False}), {"w": 0, "fs": 100})
        a = lh.check_active({"off": [], "hide": True, "w": 260, "fs": 90}, {})
        self.assertEqual((a["hide"], a["w"], a["fs"]), (True, 260, 90))
        self.assertFalse(lh.check_active({"hide": "yes"}, {})["hide"])

    def test_active_rows(self):
        self.assertEqual([lh.act_rows(v) for v in ({}, {"fs": 70}, {"fs": 100}, {"fs": 125}, {"fs": 150})], [1, 1, 1, 2, 3])
        self.assertEqual([lh.act_rows({"rows": v}) for v in (2.3, 0, 9, 1.5, "x", True)], [2.25, 1, 3, 1.5, 1, 1])
        self.assertEqual(lh.check_active({"rows": 2.5}, {})["rows"], 2.5)
        page = lh.PAGE
        for bit in ("function actLook(", "rows:[1,3,.25,", "#ov>#act{flex:0 0 50%;max-width:50%}",
                    "#ov:has(>#cols:empty)>#act{flex:1 1 0;max-width:none}",
                    "100cqi * var(--big,1)", "From normal to twice the size"):
            self.assertIn(bit, page)

    def test_fit_from_averages(self):
        page = lh.PAGE
        for bit in ("function avgLen(", "function favFit(", "function actFit(",
                    ".fv{display:grid;grid-template-columns:minmax(0,1fr) auto;", "grid-row:1/3;justify-self:end;",
                    "--fit:clamp(13px,calc(100cqi / (var(--need,25) * .58)),18px)",
                    ".col.favcol{flex:1 1 0}", "#cols:empty{display:none}",
                    "#act{flex:1 1 0;min-width:0;container-type:inline-size;"):
            self.assertIn(bit, page)
        for gone in (".r{display:grid;", "function netFit(", "function colMenu(", "function addMenu(", "function slots(",
                     "data-k=\"crop_x\"", "page_w:[0,4000"):
            self.assertNotIn(gone, page)
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        src = page_fn(page, "function avgLen(")
        js = src + ";console.log(JSON.stringify([avgLen(['W8AB','KD8PGK','N8XYZ'],6,4,10),avgLen(['W8AB'],6,4,10),"
        js += "avgLen(['A','','B'],6,4,10),avgLen(['ABCDEFGHIJKLMNOP','ABCDEFGHIJKLMNOPQ','ABCDEFGHIJKLMNOPQR'],6,4,10)]))"
        out = subprocess.run([node, "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), [5, 6, 6, 10])

    def test_mixed_list(self):
        items = lh.fav_items(self.conf)
        got = [(i["mode"], i["num"], i["net"], i["module"], i["label"]) for i in items]
        self.assertEqual(got, [
            ("DMR", "31665", "TGIF Two", "", "Hams"), ("DMR", "9990", "TGIF Two", "", "Parrot"),
            ("DMR", "31665", "Ham United", "", "Hams"), ("STFU", "91", "", "", "World"),
            ("ASL", "2560", "", "", "Hub"), ("EchoLink", "9999", "", "", "Echo test"),
            ("SVX", "240", "", "", "Chat"), ("YSF", "US-AMERICA", "", "", "America Link"),
            ("DSTAR", "REF001CL", "", "", "Ref 1"), ("M17", "M17-USA", "", "C", "M17 USA"),
            ("ZELLO", "ham radio channel", "", "", "Ham Radio")])
        self.assertIsNone(lh.fav_items(self.missing))
        self.assertNotIn("secret", json.dumps(items))

    def test_networks_and_snapshot(self):
        nets = lh.HUB.settings["networks"]
        self.assertIn("tgif", nets)
        self.assertIn("hamsunited", nets)
        snap = lh.fav_snapshot(lh.HUB.settings)
        self.assertEqual((snap["tuner"], snap["column"], snap["found"]), ("Node Controller", True, True))
        by = {(i["mode"], i["num"], i["net"]): i["nets"] for i in snap["items"]}
        self.assertEqual(by[("DMR", "31665", "TGIF Two")], ["tgif"])
        self.assertEqual(by[("DMR", "31665", "Ham United")], ["hamsunited"])
        self.assertEqual(by[("STFU", "91", "")], ["brandmeister"])
        self.assertEqual(by[("ASL", "2560", "")], ["aslfav"])
        self.assertEqual(by[("SVX", "240", "")], ["svxlink"])
        ysf = by[("YSF", "US-AMERICA", "")][0]
        self.assertEqual((nets[ysf]["type"], nets[ysf]["reflector"]), ("ysf", "US-AMERICA"))
        self.assertNotIn(("ZELLO", "ham radio channel", ""), by)
        self.assertEqual(by[("EchoLink", "9999", "")], ["aslfav"])
        self.assertNotIn("secret", json.dumps(snap))

    def test_tune_by_index(self):
        nc = self.fake()
        code, r = lh.do_fav_tune(self.index("DMR", "31665", "TGIF Two"))
        self.assertEqual(code, 200, r)
        self.assertEqual(nc.got[-1]["action"], "dvs-tune")
        self.assertEqual(nc.got[-1]["net"]["name"], "TGIF Two")
        lh._TUNE_LAST[0] = -1e9
        code, r = lh.do_fav_tune(self.index("M17", "M17-USA"))
        self.assertEqual(code, 200, r)
        self.assertEqual(nc.got[-1], {"action": "m17-connect", "reflector": "M17-USA", "module": "C", "name": "M17 USA"})
        lh._TUNE_LAST[0] = -1e9
        self.assertEqual(lh.do_fav_tune(len(lh.net_fav_items(lh.HUB.settings)))[0], 404)

    def test_tune_by_key_survives_a_changed_list(self):
        nc = self.fake()
        key = {"n": "hamsunited", "mode": "DMR", "num": "31665", "net": "Ham United", "module": ""}
        lh.HUB.settings["networks"]["tgif"]["favs"] = []
        code, r = lh.do_fav_tune(0, key)
        self.assertEqual(code, 200, r)
        self.assertEqual(nc.got[-1]["net"]["name"], "Ham United")
        lh._TUNE_LAST[0] = -1e9
        self.assertEqual(lh.do_fav_tune(0, dict(key, num="9"))[0], 404)
        self.assertIsNone(lh.fav_find(lh.net_fav_items(lh.HUB.settings), dict(key, n="tgif")))

    def test_status(self):
        self.fake()
        st = lh.tune_status(lh.HUB.settings)
        self.assertEqual(st["tuner"], "Node Controller")
        self.assertIn(self.index("DMR", "31665", "TGIF Two"), st["favs_on"])

    def test_node_controller_mapping(self):
        fav = {"lists": {}, "servers": [{"name": "TGIF Two", "address": "prime.tgif.network:62031", "url": ""}]}
        items = lh.fav_items(self.conf)
        body, err = lh.fav_body(items[0], fav, {})
        self.assertEqual(body["net"], {"name": "TGIF Two", "address": "prime.tgif.network:62031",
                                       "password": "", "url": ""})
        self.assertIsNone(lh.fav_body(items[2], fav, {})[0])
        self.assertEqual(lh.fav_body(items[5], fav, {})[0],
                         {"action": "connect", "mode": "EchoLink", "node": "9999", "name": "Echo test"})
        self.assertEqual(lh.fav_body(items[7], fav, {})[0],
                         {"action": "dvs-tune", "mode": "YSF", "tg": "US-AMERICA", "name": "America Link"})
        self.assertEqual(lh.fav_body(items[9], fav, {})[0],
                         {"action": "m17-connect", "reflector": "M17-USA", "module": "C", "name": "M17 USA"})
        self.assertIn("Zello", lh.fav_body(items[10], fav, {})[1])
        general = dict(items[0], net="")
        self.assertEqual(lh.fav_body(general, fav, {"server": "TGIF Two"})[0]["net"]["name"], "TGIF Two")
        self.assertIsNone(lh.fav_body(general, fav, {})[0])


class TuneCase(unittest.TestCase):
    def setUp(self):
        self.conf = os.path.join(TMP, "tune_asl_dvs.conf")
        with open(self.conf, "w") as fh:
            fh.write(NC_SAMPLE + "[DMR_SERVERS]\nHam United|pw|dmr.hamunited.com:62031|\n[ASL]\nThai|59436|\nHub|2560|\n[SVX]\nnetwork_url=https://north.america.svxlink.net/\nChat|240|\nOhio|4000|\n")
        self.keyp = os.path.join(TMP, "local_api.key")
        if os.path.exists(self.keyp):
            os.remove(self.keyp)
        self.fav = lh.read_nc_favorites(self.conf)
        self.p = [unittest.mock.patch.object(lh, "NC_CONF", self.conf),
                  unittest.mock.patch.object(lh, "NC_KEY_PATH", self.keyp)]
        for p in self.p:
            p.start()
        lh._TUNE_LAST[0] = -1e9
        lh.HUB.settings = lh.default_settings()
        lh.nc_fill(lh.HUB.settings, self.fav)

    def tearDown(self):
        for p in self.p:
            p.stop()
        os.environ.pop("LASTHEARD_NC_PORT", None)

    def fake(self):
        key = lh.nc_local_key()
        self.assertEqual(len(key), 64)
        self.assertEqual(stat.S_IMODE(os.stat(self.keyp).st_mode), 0o600)
        self.assertEqual(lh.nc_local_key(), key)
        nc = FakeNC(key)
        threading.Thread(target=nc.serve_forever, daemon=True).start()
        self.addCleanup(nc.server_close)
        self.addCleanup(nc.shutdown)
        os.environ["LASTHEARD_NC_PORT"] = str(nc.server_address[1])
        return nc

    def test_port_from_config(self):
        self.assertEqual(lh.nc_port(self.conf), 8080)
        self.assertEqual(lh.nc_port(os.path.join(TMP, "missing.conf")), 8989)
        os.environ["LASTHEARD_NC_PORT"] = "9123"
        self.assertEqual(lh.nc_port(self.conf), 9123)

    def test_plans(self):
        nets = lh.HUB.settings["networks"]
        info = lh.tune_info(lh.HUB.settings, self.fav)
        self.assertEqual(info["brandmeister"], {"kind": "stfu", "label": "STFU"})
        self.assertEqual(info["tgif"], {"kind": "dmr", "label": "TGIF"})
        self.assertEqual(info["aslfav"], {"kind": "asl", "label": "AllStar", "only": ["59436", "2560"]})
        self.assertEqual(info["hamsunited"]["kind"], "dmr")
        self.assertEqual(info["svxlink"], {"kind": "svx", "label": "SvxLink", "only": ["240", "4000"]})
        self.assertIsNone(lh.tune_plan("svxlink", nets["svxlink"], {"lists": {}, "servers": []}))
        self.assertNotIn("aslkeyed", info)
        self.assertEqual([s["name"] for s in lh.tune_plan("tgif", nets["tgif"], self.fav)["servers"]],
                         ["TGIF", "TGIF Two"])
        self.assertEqual([s["name"] for s in lh.tune_plan("hamsunited", nets["hamsunited"], self.fav)["servers"]],
                         ["Ham United"])
        self.assertNotIn("password", json.dumps(info))
        self.assertIsNone(lh.tune_plan("tgif", nets["tgif"], None))
        self.assertIsNone(lh.tune_plan("aslfav", nets["aslfav"], None))
        self.assertIsNone(lh.tune_plan("aslfav", nets["aslfav"], {"lists": {}, "servers": []}))
        off = dict(nets["tgif"], enabled=False)
        self.assertIsNone(lh.tune_plan("tgif", off, self.fav))
        self.assertIsNone(lh.tune_plan("tgif", dict(nets["tgif"], enabled=False), self.fav))

    def test_stays_on_current_server(self):
        servers = lh.tune_plan("tgif", lh.HUB.settings["networks"]["tgif"], self.fav)["servers"]
        self.assertEqual(lh.pick_server(servers, {"server": "TGIF Two"})["name"], "TGIF Two")
        self.assertEqual(lh.pick_server(servers, {"server": "x", "address": "prime.tgif.network:62031"})["name"],
                         "TGIF Two")
        self.assertEqual(lh.pick_server(servers, {"server": "FreeDMR"})["name"], "TGIF")
        self.assertEqual(lh.pick_server(servers, {})["name"], "TGIF")

    def test_tune_through_node_controller(self):
        nc = self.fake()
        code, r = lh.do_tune("tgif", "31665", "Hams")
        self.assertEqual(code, 200, r)
        self.assertEqual(nc.got[0], {"action": "dvs-status"})
        self.assertEqual(nc.got[1], {"action": "dvs-tune", "mode": "DMR", "tg": "31665", "name": "Hams",
                                     "net": {"name": "TGIF Two", "address": "prime.tgif.network:62031",
                                             "password": "", "url": ""}})
        code, r = lh.do_tune("tgif", "9", "")
        self.assertEqual(code, 429)
        lh._TUNE_LAST[0] = -1e9
        code, r = lh.do_tune("brandmeister", "91", "")
        self.assertEqual(code, 200)
        self.assertEqual(nc.got[-1], {"action": "dvs-tune", "mode": "STFU", "tg": "91", "name": "TG 91"})
        lh._TUNE_LAST[0] = -1e9
        code, r = lh.do_tune("aslfav", "2560", "")
        self.assertEqual(code, 200)
        self.assertEqual(nc.got[-1], {"action": "connect", "mode": "ASL", "node": "2560", "name": "Node 2560"})
        lh._TUNE_LAST[0] = -1e9
        code, r = lh.do_tune("aslfav", "1999", "")
        self.assertEqual(code, 400)
        self.assertIn("not in your AllStar favorites", r["error"])
        self.assertEqual(nc.got[-1]["node"], "2560")
        lh._TUNE_LAST[0] = -1e9
        code, r = lh.do_tune("svxlink", "240", "Chat")
        self.assertEqual(code, 200)
        self.assertEqual(nc.got[-1], {"action": "svx-tune", "tg": "240", "name": "Chat"})
        lh._TUNE_LAST[0] = -1e9
        self.assertEqual(lh.do_tune("svxlink", "241", "")[0], 400)
        nc.unknown = True
        lh._TUNE_LAST[0] = -1e9
        code, r = lh.do_tune("svxlink", "240", "")
        self.assertEqual(code, 409)
        self.assertIn("9.3.129", r["error"])
        nc.unknown = False
        lh._TUNE_LAST[0] = -1e9
        code, r = lh.do_tune("brandmeister", "666", "")
        self.assertEqual(code, 409)
        self.assertEqual(r["error"], "Recording in progress")
        lh._TUNE_LAST[0] = -1e9
        self.assertEqual(lh.do_tune("svxlink", "91", "")[0], 400)
        self.assertEqual(lh.do_tune("nope", "91", "")[0], 404)
        nc.code = 404
        lh._TUNE_LAST[0] = -1e9
        code, r = lh.do_tune("brandmeister", "91", "")
        self.assertEqual(code, 409)
        self.assertIn("too old", r["error"])

    def test_what_node_controller_is_on(self):
        s = lh.HUB.settings
        on = lh.tune_now(s, self.fav, {"page": "DMR", "fav": "31665", "server": "TGIF Two"})
        self.assertEqual(on, {"tgif": "31665"})
        self.assertEqual(lh.tune_now(s, self.fav, {"page": "DMR", "fav": "31665", "server": "Ham United"}),
                         {"hamsunited": "31665"})
        self.assertEqual(lh.tune_now(s, self.fav, {"page": "STFU", "fav": "91"}), {"brandmeister": "91"})
        self.assertEqual(lh.tune_now(s, self.fav, {"page": "DMR", "fav": "", "server": "TGIF"}), {})
        self.assertEqual(lh.tune_now(s, self.fav, {"page": "YSF", "fav": "91"}), {})
        self.assertEqual(lh.tune_now(s, self.fav, {"page": "SVX", "fav": "", "svx_tg": "240"}), {"svxlink": "240"})
        self.assertEqual(lh.tune_now(s, self.fav, {"page": "DMR", "fav": "9", "svx_tg": "240"}), {})
        self.assertEqual(lh.tune_now(s, self.fav, {}), {})
        nc = self.fake()
        lh._TUNE_STATUS["at"] = -1e9
        st = lh.tune_status(s)
        self.assertEqual(st["on"], {"tgif": "31665"})
        self.assertIn("aslfav", st["tune"])
        n = len(nc.got)
        lh.tune_status(s)
        self.assertEqual(len(nc.got), n)
        nc.status = {"page": "STFU", "fav": "91"}
        lh._TUNE_LAST[0] = -1e9
        lh.do_tune("brandmeister", "91", "")
        self.assertEqual(lh.tune_status(s)["on"], {"brandmeister": "91"})

    def test_wrong_key_and_no_answer(self):
        nc = self.fake()
        nc.key = "x" * 64
        code, r = lh.do_tune("brandmeister", "91", "")
        self.assertEqual(code, 409)
        self.assertEqual(r["error"], "Forbidden")
        nc.shutdown()
        nc.server_close()
        lh._TUNE_LAST[0] = -1e9
        code, r = lh.do_tune("brandmeister", "91", "")
        self.assertEqual(code, 503)
        self.assertFalse(lh._TUNE_LOCK.locked())


class FakeAnswer:
    def __init__(self, body, enc=None, ctype="text/html; charset=utf-8"):
        import email.message
        self.body, self.headers = body, email.message.Message()
        self.headers["Content-Type"] = ctype
        if enc:
            self.headers["Content-Encoding"] = enc

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        return self.body if n is None or n < 0 else self.body[:n]


class BandwidthCase(unittest.TestCase):
    def test_downloads_ask_for_gzip_and_unpack_it(self):
        import gzip
        sent = []

        def opener(req, timeout=None):
            sent.append(dict(req.header_items()))
            return FakeAnswer(gzip.compress("<p>caf\u00e9</p>".encode()), "gzip")
        with unittest.mock.patch.object(lh.urllib.request, "urlopen", opener):
            self.assertEqual(lh.http_get_text("https://x.invalid/", "text/html"), "<p>caf\u00e9</p>")
        self.assertEqual(sent[0]["Accept-encoding"], "gzip")
        with unittest.mock.patch.object(lh.urllib.request, "urlopen", lambda req, timeout=None: FakeAnswer(b'{"a":1}')):
            self.assertEqual(lh.http_get_json("https://x.invalid/"), {"a": 1})

    def test_unpacked_size_is_capped(self):
        import gzip
        big = gzip.compress(b"x" * 500000)
        self.assertEqual(len(lh.unzip_body(big, 1000)), 1000)
        self.assertEqual(lh.unzip_body(gzip.compress(b"abc"), 1000), b"abc")
        with unittest.mock.patch.object(lh.urllib.request, "urlopen", lambda req, timeout=None: FakeAnswer(big, "gzip")):
            self.assertEqual(len(lh.http_get_text("https://x.invalid/", "text/html", limit=4096)), 4096)

    def test_low_bandwidth_spreads_the_checks(self):
        self.assertEqual([lh.pace({}, 5, k) for k in ("timer", "svx", "asl", "board")], [5, 5, 5, 5])
        self.assertEqual([lh.pace({"low": True}, 5, k) for k in ("timer", "svx", "asl", "board")], [30, 15, 15, 60])
        self.assertEqual(lh.pace({"low": True}, 90, "timer"), 90)
        self.assertEqual(lh.pace({"low": "yes"}, 5, "timer"), 5)
        s = lh.default_settings()
        s["feeds"]["low"] = True
        lh.tidy_all(s)
        self.assertTrue(all(nd["low"] is True for nd in s["networks"].values()))
        self.assertEqual(lh.check_feeds({"low": 1}), {"poll": 3, "history": 100, "keep": 50, "low": False, "pause": True})

    def test_svxlink_low_bandwidth_every_15s_and_keeps_a_gap(self):
        lh.HUB.settings = lh.default_settings()
        pass_all(self)
        lh.HUB.rows.clear()
        clock, asked = [1000.0], []
        seq = {1000: (995, 5), 1015: None, 1030: (995, 35), 1045: None}

        class Stop:
            def is_set(self):
                return clock[0] >= 1060

            def wait(self, t=None):
                clock[0] += t
                return self.is_set()

        def get(url, timeout=20):
            asked.append(clock[0])
            if url.endswith("/api/status"):
                cur = seq.get(int(clock[0]))
                return svx_status({"BUFFALO": (3167813, int(clock[0]) - cur[0])} if cur else {})
            return {"entries": []}
        feed = lh.SvxFeed("svxlink", dict(lh.DEFAULT_NETWORKS["svxlink"], url="https://svx.invalid/", poll=3, low=True))
        feed.stopping = Stop()
        with unittest.mock.patch.object(lh, "http_get_json", side_effect=get), \
                unittest.mock.patch.object(lh.time, "time", side_effect=lambda: clock[0]):
            feed.run()
        self.assertEqual(sorted(set(asked)), [1000.0, 1015.0, 1030.0, 1045.0])
        self.assertEqual(lh.HUB.status["svxlink"]["msg"], "Live (every 15s)")
        rows = list(lh.HUB.rows["svxlink"].values())
        self.assertEqual([(r["t"], r["live"]) for r in rows], [(995, False)])
        self.assertGreaterEqual(rows[0]["dur"], 35)

    def test_svxlink_never_checks_faster_than_5s(self):
        feed = lh.SvxFeed("svxlink", dict(lh.DEFAULT_NETWORKS["svxlink"], url="https://svx.invalid/", poll=1))
        feed.stopping = unittest.mock.Mock(is_set=lambda: False)
        waits = []

        def wait(t=None):
            waits.append(t)
            feed.stopping.is_set = lambda: True
        feed.stopping.wait = wait
        with unittest.mock.patch.object(lh, "http_get_json", return_value={"entries": []}), \
                unittest.mock.patch.object(lh, "svx_talkers", return_value={}), \
                unittest.mock.patch.object(lh.HUB, "ingest_many"):
            feed.run()
        self.assertEqual(waits, [5.0])


class RunningCase(unittest.TestCase):
    def test_unticking_running_stops_the_feed_and_it_stays_off(self):
        started, stopped = [], []

        class Fake(lh.Feed):
            def run(self):
                started.append(self.nid)
                self.stopping.wait(30)
                stopped.append(self.nid)
        s = lh.default_settings()
        for nid, nd in s["networks"].items():
            nd["enabled"] = nid in ("svxlink", "tgif")
        types = {nd["type"] for nd in s["networks"].values()}
        old = dict(lh.FEEDS)
        lh.FEEDS.clear()
        try:
            with unittest.mock.patch.dict(lh.FEED_CLASSES, {t: Fake for t in types}), \
                    unittest.mock.patch.object(lh, "write_settings"):
                lh.HUB.settings = s
                lh.start_feeds()
                self.assertEqual(sorted(lh.FEEDS), ["svxlink", "tgif"])
                new = lh._deepcopy(s)
                new["networks"]["svxlink"]["enabled"] = False
                cur = lh.check_settings(new, s)
                lh.apply_settings(cur)
                self.assertEqual(sorted(lh.FEEDS), ["tgif"])
                self.assertTrue(wait_for(lambda: "svxlink" in stopped))
                self.assertEqual(lh.HUB.status["svxlink"]["state"], "off")
                again = lh._deepcopy(cur)
                lh.nc_fill(again, None)
                self.assertFalse(again["networks"]["svxlink"]["enabled"])
                new = lh._deepcopy(cur)
                for nd in new["networks"].values():
                    nd["enabled"] = False
                lh.apply_settings(lh.check_settings(new, cur))
                self.assertEqual(lh.FEEDS, {})
                self.assertTrue(wait_for(lambda: "tgif" in stopped))
        finally:
            for f in list(lh.FEEDS.values()):
                f.stop()
            lh.FEEDS.clear()
            lh.FEEDS.update(old)
            lh.HUB.settings = lh.default_settings()

    def test_page_has_running_on_every_card_and_group(self):
        page = lh.PAGE
        for bit in ("data-grun=\"'+esc(gt)+'\"", "function grunSync(", "box.indeterminate=on>0&&on<l.length",
                    "'\" data-f=\"enabled\"'+(nd.enabled?' checked':'')+'> Running</label>'+(custom?",
                    "S.dirty=true;grunSync(gt);"):
            self.assertIn(bit, page)
        self.assertNotIn("<span>On</span>", page)


class FollowCase(unittest.TestCase):
    FAV = {"lists": {"DMR_SYSTEM-X": ["91"], "DMR_TGIF": ["31665"]},
           "servers": [{"name": "System-X", "address": "usa.freestar.network:62031",
                        "url": "https://dmr.freestar.network/dashboard"},
                       {"name": "TGIF", "address": "tgif.network:62031", "url": ""}]}

    def setUp(self):
        self.s = lh.default_settings()
        lh.nc_fill(self.s, self.FAV)
        self.s["follow"] = True

    def tab(self, page, server="", fav="", last_page="ASL", last_server="", last_fav=""):
        last = {"page": last_page, "server": last_server, "fav": last_fav}
        return lh.follow_tab(self.s, {"page": page, "server": server, "fav": fav}, last, self.FAV)

    def test_each_tab_opens_its_page(self):
        want = {"DSTAR": "mode-dstar", "XLX": "mode-dstar", "YSF": "mode-ysf", "P25": "mode-p25",
                "NXDN": "mode-nxdn", "M17": "mode-m17", "FCS": "mode-fcs", "STFU": "net-brandmeister",
                "ECHO": "net-aslfav", "PHONE": "page-favs"}
        for page, tab in want.items():
            self.assertEqual(self.tab(page, last_page="YSF" if page != "YSF" else "M17"), tab, page)
        self.assertEqual(self.tab("ASL", last_page="M17"), "net-aslfav")
        for page in ("OVERVIEW", "SETTINGS", "", "ZELLO"):
            self.assertEqual(self.tab(page, last_page="M17"), "", page)
        self.assertEqual(self.tab("M17", last_page="M17"), "")
        self.assertEqual(lh.follow_tab(self.s, {"page": "M17", "server": "", "fav": ""}, None, self.FAV), "")

    def test_dmr_waits_for_a_network(self):
        self.assertEqual(self.tab("DMR", "System-X", last_page="M17"), "")
        self.assertEqual(self.tab("DMR", "System-X", last_page="DMR", last_server="System-X"), "")
        self.assertEqual(self.tab("DMR", "System-X", last_page="DMR", last_server="TGIF"), "net-dmr-freestar")
        self.assertEqual(self.tab("DMR", "tgif", last_page="DMR", last_server="System-X"), "net-tgif")
        self.assertEqual(self.tab("DMR", "System-X", "91", last_page="DMR", last_server="System-X"),
                         "net-dmr-freestar")
        self.assertEqual(self.tab("DMR", "System-X", "91", last_page="DMR", last_server="System-X", last_fav="91"), "")
        self.assertEqual(self.tab("DMR", "Nowhere", last_page="DMR", last_server="System-X"), "")
        self.assertEqual(self.tab("DMR", "", last_page="DMR", last_server="System-X"), "")

    def test_step_follows_node_controller_only_while_on_and_watched(self):
        lh.HUB.settings = self.s
        sent = []
        answers = [{"page": "M17"}, {"page": "DSTAR"}, {"page": "DSTAR"}, {}, {"page": "DMR", "server": "System-X"},
                   {"page": "DMR", "server": "TGIF"}]
        with unittest.mock.patch.object(lh, "dvs_status", side_effect=answers), \
                unittest.mock.patch.object(lh, "fav_nc", return_value=self.FAV), \
                unittest.mock.patch.object(lh.HUB, "broadcast", side_effect=sent.append), \
                unittest.mock.patch.object(lh.HUB, "clients", [object()]):
            last = None
            for _ in answers:
                last = lh.follow_step(last)
        self.assertEqual(sent, [{"e": "follow", "tab": "mode-dstar"}, {"e": "follow", "tab": "net-tgif"}])
        with unittest.mock.patch.object(lh, "dvs_status") as st, unittest.mock.patch.object(lh.HUB, "clients", []):
            self.assertIsNone(lh.follow_step({"page": "M17", "server": "", "fav": ""}))
            st.assert_not_called()
        self.s["follow"] = False
        with unittest.mock.patch.object(lh, "dvs_status") as st, unittest.mock.patch.object(lh.HUB, "clients", [object()]):
            self.assertIsNone(lh.follow_step({"page": "M17", "server": "", "fav": ""}))
            st.assert_not_called()

    def test_setting_is_kept_checked_and_off_by_default(self):
        cur = lh.default_settings()
        self.assertIs(cur["follow"], False)
        body = lh.public_settings(cur)
        body["follow"] = True
        out = lh.check_settings(body, cur)
        self.assertIs(out["follow"], True)
        body.pop("follow")
        self.assertIs(lh.check_settings(body, out)["follow"], True)
        body["follow"] = "yes"
        with self.assertRaises(lh.SettingsError):
            lh.check_settings(body, cur)
        with unittest.mock.patch.object(lh, "nc_fill"):
            self.assertIs(lh.reset_settings(out)["follow"], True)
        page = lh.PAGE
        for want in ('id="fefollow"', "Follow Node Controller", "m.e==='follow'", "function followGo(",
                     "followTune((it.nets||[])[0]||'');", "followTune(n);", "S.tab==='settings'",
                     "['overview','page-act','page-favs'].includes(S.tab)", "follow:d.follow===true,removed:"):
            self.assertIn(want, page)


class LoginFocusCase(unittest.TestCase):
    def test_login_page_focuses_the_password(self):
        html = lh.login_focus_inject("<body><input id=pw></body>", "pw", "N")
        self.assertIn('<script nonce="N">(function(){var ID="pw";', html)
        self.assertIn("input.focus(", html)
        self.assertTrue(html.endswith("</script></body>"))
        self.assertEqual(lh.login_focus_inject("<p>no body</p>", "pw"), "<p>no body</p>")
        self.assertIn('html = login_focus_inject(html, "pw", "__NONCE__")', open(lh.__file__, encoding="utf-8").read())


class PauseCase(unittest.TestCase):
    def setUp(self):
        self.keep = (dict(lh.HUB.views), dict(lh.HUB.leaving))
        lh.HUB.views.clear()
        lh.HUB.leaving.clear()
        self.addCleanup(lambda: (lh.HUB.views.clear(), lh.HUB.views.update(self.keep[0]), lh.HUB.leaving.clear(),
                                 lh.HUB.leaving.update(self.keep[1])))
        self.s = lh.default_settings()
        for nid, nd in self.s["networks"].items():
            nd["enabled"] = nid in ("svxlink", "tgif", "aslfav", "ysf")
        self.s["networks"]["aslfav"]["favs"] = [{"mode": "AllStar", "num": "45192", "module": "", "net": "", "label": "ECR",
                                                 "links": []}]
        self.s["networks"]["tgif"]["favs"] = []
        self.s["networks"]["svxlink"]["favs"] = []
        self.s["networks"]["ysf"]["favs"] = []

    def test_views_are_checked(self):
        self.assertIsNone(lh.check_view({"view": "all"}))
        self.assertIsNone(lh.check_view({"view": "bogus"}))
        self.assertIsNone(lh.check_view("act"))
        self.assertIsNone(lh.check_view({"view": "nets", "ids": "svxlink"}))
        self.assertEqual(lh.check_view({"view": "act", "ids": ["x"]}), ("act", ()))
        self.assertEqual(lh.check_view({"view": "none"}), ("none", ()))
        self.assertEqual(lh.check_view({"view": "nets", "ids": ["tgif", "svxlink", "tgif", 5, "", "x" * 65]}),
                         ("nets", ("svxlink", "tgif")))

    def test_what_each_page_keeps_running(self):
        s = self.s
        d = lambda *v: lh.view_demand(s, list(v))
        self.assertEqual(d(), set())
        self.assertIsNone(d(None))
        self.assertIsNone(d(("nets", ("tgif",)), None))
        self.assertEqual(d(("none", ())), set())
        self.assertEqual(d(("nets", ("tgif", "nope"))), {"tgif"})
        self.assertEqual(d(("nets", ("tgif",)), ("nets", ("svxlink",))), {"tgif", "svxlink"})
        self.assertEqual(d(("favs", ())), {"aslfav"})
        s["active"] = {"modes": ["svx", "dmr"]}
        act = d(("act", ()))
        self.assertIn("aslfav", act)
        self.assertNotIn("svxlink", act)
        self.assertNotIn("tgif", act)
        s["feeds"]["pause"] = False
        self.assertIsNone(d())
        self.assertIsNone(d(("none", ())))

    def test_feeds_pause_and_come_back(self):
        started, stopped = [], []

        class Fake(lh.Feed):
            def run(self):
                started.append(self.nid)
                self.stopping.wait(30)
                stopped.append(self.nid)
        types = {nd["type"] for nd in self.s["networks"].values()}
        old = dict(lh.FEEDS)
        lh.FEEDS.clear()
        clients = []
        try:
            with unittest.mock.patch.dict(lh.FEED_CLASSES, {t: Fake for t in types}), \
                    unittest.mock.patch.object(lh, "VIEW_GRACE_SEC", 0.2):
                lh.HUB.settings = self.s
                lh.start_feeds()
                self.assertEqual(lh.FEEDS, {})
                self.assertEqual(lh.HUB.status["tgif"]["state"], "paused")
                self.assertEqual(lh.HUB.status["ysf"]["state"], "paused")
                self.assertNotEqual(lh.HUB.status.get("hamsunited", {}).get("state"), "paused")
                q = lh.HUB.add_client(("nets", ("svxlink",)))
                clients.append(q)
                lh.start_feeds()
                self.assertEqual(sorted(lh.FEEDS), ["svxlink"])
                self.assertTrue(lh.HUB.set_view(q.sid, None))
                self.assertFalse(lh.HUB.set_view(q.sid, None))
                self.assertIsNone(lh.HUB.set_view("nope", None))
                lh.start_feeds()
                self.assertEqual(sorted(lh.FEEDS), ["aslfav", "svxlink", "tgif", "ysf"])
                lh.HUB.set_view(q.sid, ("nets", ("tgif",)))
                lh.start_feeds()
                self.assertEqual(sorted(lh.FEEDS), ["tgif"])
                self.assertTrue(wait_for(lambda: {"svxlink", "aslfav", "ysf"} <= set(stopped)))
                self.assertEqual(lh.HUB.status["svxlink"]["state"], "paused")
                lh.HUB.drop_client(q)
                clients.remove(q)
                lh.start_feeds()
                self.assertEqual(sorted(lh.FEEDS), ["tgif"])
                time.sleep(0.3)
                lh.start_feeds()
                self.assertEqual(lh.FEEDS, {})
                self.s["feeds"]["pause"] = False
                lh.tidy_all(self.s)
                lh.start_feeds()
                self.assertEqual(sorted(lh.FEEDS), ["aslfav", "svxlink", "tgif", "ysf"])
        finally:
            for q in clients:
                lh.HUB.drop_client(q)
            lh.HUB.leaving.clear()
            for f in list(lh.FEEDS.values()):
                f.stop()
            lh.FEEDS.clear()
            lh.FEEDS.update(old)
            lh.HUB.settings = lh.default_settings()

    def test_favorites_are_read_a_while_after_the_page_is_left(self):
        self.s["networks"]["brandmeister"]["enabled"] = True
        for nid in ("tgif", "svxlink"):
            self.s["networks"][nid]["favs"] = [{"mode": "DMR", "num": "9050", "module": "", "net": "", "label": "ECR", "links": []}]
        lh.tidy_all(self.s)
        now, hub = [1000.0], lh.Hub()
        hub.settings = self.s
        with unittest.mock.patch.object(lh.time, "monotonic", lambda: now[0]):
            q = hub.add_client(None)
            now[0] += 7200
            self.assertIsNone(hub.demand())
            hub.set_view(q.sid, ("nets", ("ysf",)))
            self.assertEqual(hub.demand(), {"ysf", "tgif"})
            now[0] += 600
            hub.set_view(q.sid, None)
            hub.drop_client(q)
            now[0] += lh.VIEW_GRACE_SEC + 1
            self.assertEqual(hub.demand(), {"tgif"})
            self.assertFalse(hub.lapsed())
            now[0] += lh.LINGER_SEC
            self.assertEqual(hub.demand(), set())
            self.assertEqual((hub.lapsed(), hub.lapsed()), (True, False))
            for change in ({"low": True}, {"pause": False}):
                q = hub.add_client(None)
                self.s["feeds"].update(dict({"low": False, "pause": True}, **change))
                hub.drop_client(q)
                self.assertEqual(hub.lately, {})
                hub.leaving.clear()

    def test_reading_stops_when_the_while_is_over(self):
        runs = []
        with unittest.mock.patch.object(lh, "views_changed", lambda: runs.append(1)), \
                unittest.mock.patch.object(lh.HUB, "lapsed", unittest.mock.Mock(side_effect=[False, True])), \
                unittest.mock.patch.object(lh.time, "sleep", unittest.mock.Mock(side_effect=[None, None, KeyboardInterrupt])):
            with self.assertRaises(KeyboardInterrupt):
                lh.housekeeping_loop()
        self.assertEqual(runs, [1])

    def test_page_reports_what_it_shows(self):
        page = lh.PAGE
        for bit in ("function viewOf(", "function sendView(", "if(document.hidden)return {view:'none'};",
                    "if(t==='settings')return S.lastView||{view:'all'};", "addEventListener('visibilitychange',()=>sendView());",
                    "new EventSource('api/stream?v='+encodeURIComponent(JSON.stringify(viewOf())))",
                    "if(m.e==='hi'){S.sid=String(m.sid||'');sendView(true);return;}", 'id="fepause"', ".dot.paused{"):
            self.assertIn(bit, page)


class FilterCase(unittest.TestCase):
    def setUp(self):
        keep = lh.HUB.settings
        self.addCleanup(lambda: setattr(lh.HUB, "settings", keep))
        self.s = lh.default_settings()
        fav = {"mode": "DMR", "num": "31665", "module": "", "net": "", "label": "TGIF Main", "links": []}
        self.s["networks"]["tgif"]["favs"] = [fav]
        self.s["networks"]["brandmeister"]["favs"] = [dict(fav, mode="STFU", num="3100", label="USA")]
        self.s["networks"]["ysf"]["favs"] = [dict(fav, mode="YSF", num="44444", label="US-East Coast Ref")]
        lh.tidy_all(self.s)

    def on(self, *lines, on=True):
        self.s["filter"] = lh.check_filter({"on": on, "lines": [{"text": t, "net": n} for t, n in lines]}, self.s["networks"], strict=True)
        return self.s

    def test_the_list_is_checked(self):
        s = self.on(("09050", "tgif"), ("9050", "tgif"), ("East  Coast\tReflector", "tgif"), ("east coast REFLECTOR", "tgif"),
                    ("9050", "brandmeister"), ("9050", "gone"), ("ECR", "ysf"), ("ECR", "*ysf"), ("ECR", "*bm"))
        self.assertEqual(s["filter"], {"on": True, "lines": [
            {"text": "9050", "net": "tgif"}, {"text": "East Coast Reflector", "net": "tgif"}, {"text": "9050", "net": "brandmeister"},
            {"text": "ECR", "net": "*ysf"}]})
        self.assertEqual(self.on()["filter"], {"on": False, "lines": []})
        bad = [{"on": 1}, {"on": None}, {"lines": "9050"}, {"lines": ["9050"]}, {"lines": [{"net": "tgif"}]},
               {"lines": [{"text": "EC", "net": "tgif"}]}, {"lines": [{"text": "000", "net": "tgif"}]},
               {"lines": [{"text": str(i + 1), "net": "tgif"} for i in range(lh.FILTER_MAX + 1)]}]
        for one in bad:
            with self.assertRaises(lh.SettingsError):
                lh.check_filter(one, self.s["networks"], strict=True)
            self.assertIn(len(lh.check_filter(one, self.s["networks"])["lines"]), (0, lh.FILTER_MAX))

    def test_it_is_kept_with_the_settings(self):
        cur = self.on(("9050", "tgif"))
        new = json.loads(json.dumps(lh.public_settings(cur)))
        self.assertEqual(lh.check_settings(new, cur)["filter"], cur["filter"])
        del new["filter"]
        self.assertEqual(lh.check_settings(new, cur)["filter"], cur["filter"])
        new["filter"] = {"on": True, "lines": [{"text": "EC", "net": "tgif"}]}
        with self.assertRaises(lh.SettingsError):
            lh.check_settings(new, cur)
        with unittest.mock.patch.object(lh, "nc_fill"):
            self.assertEqual(lh.reset_settings(cur)["filter"], cur["filter"])
        with open(lh.CONF_PATH, "w") as fh:
            json.dump(cur, fh)
        try:
            self.assertEqual(lh.load_settings()["filter"], cur["filter"])
        finally:
            os.remove(lh.CONF_PATH)

    def test_what_gets_through(self):
        s = self.on(("9050", "tgif"), ("east coast", "tgif"), ("usa", "brandmeister"), ("coast ref", "*ysf"), ("KCW A", "*m17"))
        hit = lambda nid, **row: lh.filter_hit(s, nid, row)
        self.assertTrue(hit("tgif", tg="9050"))
        self.assertTrue(hit("tgif", tg="777", tgname="The East Coast Reflector"))
        self.assertTrue(hit("brandmeister", tg="3100"))
        self.assertTrue(hit("ysf", tg="44444", name="US-East Coast Ref", tgname="Room"))
        self.assertTrue(hit("m17", tg="M17-KCW", mod="A", name="Kansas"))
        self.assertFalse(hit("m17", tg="M17-KCW", mod="B", name="Kansas"))
        self.assertFalse(hit("tgif", tg="31665"))
        self.assertFalse(hit("tgif", tg="90500", tgname="9050"))
        self.assertFalse(hit("tgif", tg="1", name="Joe East Coast"))
        self.assertFalse(hit("brandmeister", tg="9050", tgname="East Coast Reflector"))
        self.assertFalse(hit("gone", tg="9050"))
        self.assertEqual(lh.filter_nets(s), {"tgif", "brandmeister", "ysf", "m17"})
        self.on(("9050", "tgif"), on=False)
        self.assertFalse(hit("tgif", tg="9050"))
        self.assertIsNone(lh.filter_nets(s))

    def test_only_its_networks_are_read_for_overview_and_active_now(self):
        s = self.on(("9050", "tgif"))
        for view in (None, ("act", ())):
            self.assertEqual(lh.view_demand(s, [view]), {"tgif"})
        self.assertEqual(lh.view_demand(s, [("favs", ())]), {"tgif", "brandmeister", "ysf"})
        self.assertEqual(lh.view_demand(s, [("nets", ("ysf",)), None]), {"tgif", "ysf"})
        self.assertEqual(lh.view_demand(s, [("none", ())]), set())
        hub = lh.Hub()
        hub.settings = s
        hub.drop_client(hub.add_client(None))
        self.assertEqual(set(hub.lately), {"tgif"})

    def test_brandmeister_sends_the_listed_talkgroups_too(self):
        rooms = lambda: lh.SocketIOFeed("brandmeister", lh.CALLERS.feed("brandmeister", lh.HUB.settings["networks"]["brandmeister"], True)).rooms()
        lh.HUB.settings = self.on(("3172", "brandmeister"), ("northeast", "brandmeister"), ("9050", "tgif"))
        with unittest.mock.patch.dict(lh.HUB.tgnames, {"brandmeister": {"3172": "Northeast US", "31720": "NorthEast Net", "91": "World"}}):
            self.assertEqual(rooms(), ["dst_3100", "dst_3172", "dst_31720"])
            nd = lh.HUB.settings["networks"]["brandmeister"]
            self.assertIs(lh.CALLERS.feed("brandmeister", nd, False), nd)
            self.on(("3172", "brandmeister"), on=False)
            self.assertEqual(rooms(), ["dst_3100"])

    def test_calls_on_the_list_reach_active_now(self):
        hub = lh.Hub()
        hub.settings = self.on(("9050", "tgif"))
        q = hub.add_client(None)
        row = lambda k, tg, **more: dict({"k": k, "t": int(time.time()), "call": "K8" + k.upper(), "tg": tg, "live": True}, **more)
        with unittest.mock.patch.object(lh, "HUB", hub):
            hub.ingest("tgif", row("aa", "9050"))
            hub.ingest("tgif", row("bb", "31665"))
            hub.ingest("tgif", row("cc", "777"))
        got = []
        while not q.empty():
            got.append(json.loads(q.get()))
        self.assertEqual([(m["e"], m["r"]["call"], m.get("m")) for m in got],
                         [("air", "K8AA", None), ("fd", "K8AA", 1), ("add", "K8BB", None), ("fd", "K8BB", None)])
        snap = hub.snapshot()
        self.assertEqual({x["r"]["call"]: x.get("m") for x in snap["feed"]}, {"K8AA": 1, "K8BB": None})
        self.assertEqual([r["call"] for r in snap["nets"]["tgif"]["rows"]], ["K8BB"])
        off = json.loads(json.dumps(self.s))
        off["filter"]["on"] = False
        hub.forget(off)
        self.assertEqual([x["r"]["call"] for x in hub.active.list()], ["K8BB"])

    def test_the_favorites_on_the_list_are_marked(self):
        items = lh.net_fav_items(self.on(("east coast", "*ysf"), ("3100", "brandmeister")))
        self.assertEqual({it["num"] for it in items if it.get("m")}, {"44444", "3100"})
        self.assertFalse(any("m" in it for it in lh.net_fav_items(self.on(("3100", "brandmeister"), on=False))))

    def test_the_switch(self):
        lh.HUB.settings = self.on(("9050", "tgif"), on=False)
        saved = []
        with unittest.mock.patch.multiple(lh, write_settings=lambda s: bool(saved.append(s["filter"]["on"])) or True, start_feeds=lambda: None,
                                          nc_fill=lambda s: False):
            for on, code in ((True, 200), (False, 200), (None, 400), ("yes", 400)):
                h = unittest.mock.Mock()
                lh.Handler.post_filter(h, {} if on is None else {"on": on})
                self.assertEqual(h._json.call_args[0][0], code, on)
            self.assertEqual(saved, [True, False])
            self.assertEqual(lh.HUB.settings["filter"]["lines"], [{"text": "9050", "net": "tgif"}])
            lh.HUB.settings = self.on()
            lh.Handler.post_filter(h, {"on": True})
            self.assertEqual(h._json.call_args[0], (400, {"ok": False, "error": "The filter list is empty. Add a line in Settings."}))
        self.assertEqual(lh.POST_ROUTES["/api/filter"], ("auth", "post_filter"))


class LocalCallers(unittest.TestCase):
    def setUp(self):
        self.s = lh.default_settings()
        for nid, nd in self.s["networks"].items():
            nd["enabled"] = nid in ("tgif", "aslfav")
        self.s["networks"]["aslfav"]["tgs"] = "45192, 51234, 3012345"
        self.who = lh.Callers()
        self.keyp = os.path.join(TMP, "callers.key")
        with open(self.keyp, "w") as fh:
            fh.write("k" * 64)
        for name, fake in (("CALLERS", self.who), ("NC_KEY_PATH", self.keyp)):
            p = unittest.mock.patch.object(lh, name, fake)
            p.start()
            self.addCleanup(p.stop)
        for name, value in (("settings", self.s), ("views", {}), ("leaving", {})):
            p = unittest.mock.patch.object(lh.HUB, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_only_what_is_connected_is_wanted(self):
        fav = {"lists": {"ASL": ["45192"]}, "servers": []}
        with unittest.mock.patch.object(lh, "tune_now", lambda s, f, st: {"tgif": "31665"} if st else {}):
            self.assertEqual(lh.callers_want(self.s, fav, {"links": ["45192", "9999"]}, ["51234", "9999"]),
                             {"tgif": {"31665"}, "aslfav": {"51234"}})
            self.assertEqual(lh.callers_want(self.s, fav, {}, []), {})
            self.s["networks"]["aslfav"]["enabled"] = False
            self.assertEqual(lh.callers_want(self.s, fav, {}, ["51234"]), {})

    def test_rows_of_the_wanted_group_are_kept(self):
        self.who.set_want({"tgif": {"31665"}})
        row = {"k": "a", "t": 1000, "call": "n8fal", "name": "John", "tg": "31665", "dur": None, "live": True}
        self.who.note("tgif", row)
        self.who.note("tgif", dict(row, k="b", tg="91"))
        self.who.note("aslfav", dict(row, k="c"))
        self.assertEqual(self.who.since(1001), [{"n": "tgif", "tg": "31665", "call": "N8FAL", "name": "John", "start": 1000, "end": 0, "src": ""}])
        self.who.note("tgif", dict(row, live=False, dur=12, name=""))
        self.assertEqual([(r["end"], r["name"]) for r in self.who.since(1001)], [(1012, "John")])
        self.assertEqual(self.who.since(1013), [])
        for n in range(lh.CALLERS_KEEP + 5):
            self.who.note("tgif", dict(row, k=str(n)))
        self.assertEqual(len(self.who.rows), lh.CALLERS_KEEP)

    def test_feeds_run_for_the_asker_and_stop_after(self):
        started = []

        class Fake(lh.Feed):
            def run(self):
                started.append((self.nid, self.nd["tgs"], self.nd["poll"]))
                self.stopping.wait(30)
        types = {nd["type"] for nd in self.s["networks"].values()}
        old = dict(lh.FEEDS)
        lh.FEEDS.clear()
        try:
            with unittest.mock.patch.dict(lh.FEED_CLASSES, {t: Fake for t in types}), \
                    unittest.mock.patch.object(lh, "cached_status", lambda: {"mode": "ASL", "links": []}), \
                    unittest.mock.patch.object(lh, "fav_nc", lambda s=None: None), \
                    unittest.mock.patch.object(lh, "views_changed", lh.start_feeds):
                lh.start_feeds()
                self.assertEqual(lh.FEEDS, {})
                self.who.ask(["51234", "x", 5, "9" * 8])
                lh.callers_step()
                lh.callers_step()
                self.assertTrue(wait_for(lambda: started == [("aslfav", "51234", 5)]), started)
                q = lh.HUB.add_client(("nets", ("aslfav",)))
                lh.start_feeds()
                self.assertTrue(wait_for(lambda: started[1:] == [("aslfav", "45192, 51234, 3012345", 5)]), started)
                lh.HUB.drop_client(q)
                lh.HUB.leaving.clear()
                self.who.until = -1e9
                lh.callers_step()
                self.assertEqual((lh.FEEDS, self.who.nets()), ({}, set()))
        finally:
            for f in list(lh.FEEDS.values()):
                f.stop()
            lh.FEEDS.clear()
            lh.FEEDS.update(old)

    def test_the_route_needs_the_key(self):
        srv = lh.Server(("127.0.0.1", 0), lh.Handler)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.who.set_want({"tgif": {"31665"}})
        self.who.note("tgif", {"k": "a", "t": 1000, "call": "N8FAL", "name": "John", "tg": "31665", "dur": 5, "live": False})
        for headers, code in (({}, 403), ({"X-ASL-DVS-Local-Key": "x" * 64}, 403), ({"X-Requested-With": "XMLHttpRequest"}, 403),
                              ({"X-ASL-DVS-Local-Key": "k" * 64, "X-Forwarded-For": "192.0.2.1"}, 403),
                              ({"X-ASL-DVS-Local-Key": "k" * 64}, 200)):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
            c.request("POST", "/api/local/callers", json.dumps({"since": 900, "nodes": ["51234"]}), headers)
            r = c.getresponse()
            body = json.loads(r.read())
            c.close()
            self.assertEqual(r.status, code, headers)
            self.assertEqual(self.who.on(), code == 200)
        self.assertEqual(body["callers"], [{"tg": "31665", "call": "N8FAL", "name": "John", "start": 1000, "end": 1005, "src": "",
                                            "net": "TGIF", "type": "tgif"}])


class AuditFixes(unittest.TestCase):
    def test_a_damaged_settings_file_is_kept(self):
        for text in ('{"networks": {"tgif": ', "[1, 2]", "null"):
            with open(lh.CONF_PATH, "w") as fh:
                fh.write(text)
            self.assertEqual(lh.load_settings()["networks"].keys(), lh.default_settings()["networks"].keys())
            self.assertFalse(os.path.exists(lh.CONF_PATH))
            folder, base = os.path.split(lh.CONF_PATH)
            kept = [os.path.join(folder, x) for x in os.listdir(folder) if x.startswith(base + ".damaged-")]
            self.assertEqual(len(kept), 1)
            with open(kept[0]) as fh:
                self.assertEqual(fh.read(), text)
            os.remove(kept[0])

    def test_a_failed_favorites_update_is_tried_again(self):
        path, calls, mem = os.path.join(TMP, "sync.conf"), [], {}
        with open(path, "w") as fh:
            fh.write("x")

        def fill(s):
            calls.append(1)
            if len(calls) < 3:
                raise OSError("disk full")
            return False
        with unittest.mock.patch.object(lh, "NC_CONF", path), unittest.mock.patch.object(lh, "nc_fill", fill), \
                unittest.mock.patch.object(lh, "log") as said:
            for _ in range(5):
                lh.nc_sync_step(mem)
        self.assertEqual((len(calls), said.call_count), (3, 1))

    def test_two_saves_at_once_do_not_undo_each_other(self):
        lh.HUB.settings = lh.default_settings()
        wrote, inside = [], []

        def write(s):
            inside.append(1)
            self.assertEqual(len(inside), 1)
            time.sleep(0.05)
            wrote.append(s["n"])
            inside.pop()
            return True

        def check(body, cur):
            return dict(cur, n=cur.get("n", 0) + 1)

        def apply(s):
            lh.HUB.settings = s
        h = unittest.mock.Mock()
        with unittest.mock.patch.multiple(lh, write_settings=write, check_settings=check, apply_settings=apply,
                                          nc_fill=lambda s: False):
            ts = [threading.Thread(target=lh.Handler.post_settings, args=(h, {})) for _ in range(4)]
            [x.start() for x in ts]
            [x.join() for x in ts]
        lh.HUB.settings = lh.default_settings()
        self.assertEqual(wrote, [1, 2, 3, 4])

    def test_an_answer_without_a_list_is_an_error(self):
        for data, want in (({"error": "gone"}, "error"), ({"a": {"b": 1}}, "error"), ([], "live"), ({}, "live"),
                           ({"data": []}, "live"), ({"data": {"rows": []}}, "live")):
            f = lh.JsonPollFeed("x", {"url": "http://192.0.2.1/", "type": "json"})
            said = []
            with unittest.mock.patch.object(lh, "http_get_json", lambda *a, **k: data), \
                    unittest.mock.patch.object(f, "status", lambda s, m="": (said.append(s), f.stopping.set())):
                f.run()
            self.assertEqual(said, [want], data)

    def test_down_time_lasts_until_it_is_live_again(self):
        hub = lh.Hub()
        with unittest.mock.patch.object(lh.time, "time", lambda: 1000):
            hub.set_status("x", "error", "a")
        with unittest.mock.patch.object(lh.time, "time", lambda: 1090):
            hub.set_status("x", "connecting", "b")
            hub.set_status("x", "error", "c")
            self.assertEqual((hub.status["x"]["down"], hub.status["x"]["since"]), (1000, 1090))
            hub.set_status("x", "live", "")
            self.assertNotIn("down", hub.status["x"])
            hub.set_status("x", "error", "a")
            self.assertEqual(hub.status["x"]["down"], 1090)

    def test_many_closed_pages_start_one_timer(self):
        runs = []
        with unittest.mock.patch.object(lh, "start_feeds", lambda: runs.append(1)), \
                unittest.mock.patch.object(lh, "VIEW_GRACE_SEC", -0.3), \
                unittest.mock.patch.object(lh.FEEDS_LIVE, "is_set", lambda: True):
            before = threading.active_count()
            for _ in range(30):
                lh.views_changed_later()
            self.assertLessEqual(threading.active_count(), before + 1)
            time.sleep(0.6)
            lh.views_changed_later()
            time.sleep(0.5)
        self.assertEqual(len(runs), 2)

    def test_the_login_page_says_when_https_did_not_start(self):
        try:
            for note in ("", "HTTPS could not start"):
                lh._page_cache.clear()
                with unittest.mock.patch.object(lh, "_TLS_NOTE", note):
                    self.assertIn('id="tlsnote">%s</div>' % note, lh.render_page("n").decode())
        finally:
            lh._page_cache.clear()

    def test_page_script(self):
        page = lh.PAGE
        self.assertEqual(page.count("signal:tuneStop()"), 2)
        self.assertIn("not saved yet');return;}\n     S.dirty=false", page)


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
        lh.auth_shared_mutate(lambda d: d.clear())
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

    def test_page_and_big_answers_are_gzipped_when_asked(self):
        import gzip
        st, h, body = self.req("GET", "/", headers={"Accept-Encoding": "gzip, deflate, br"})
        self.assertEqual((st, h.get("Content-Encoding"), h.get("Vary")), (200, "gzip", "Accept-Encoding"))
        self.assertEqual(int(h["Content-Length"]), len(body))
        page = gzip.decompress(body).decode()
        self.assertIn('id="felow"', page)
        self.assertLess(len(body), len(page.encode()) * 0.7)
        st, h, plain = self.req("GET", "/")
        self.assertNotIn("Content-Encoding", h)
        self.assertEqual(len(plain), len(page.encode()))
        st, h, body = self.req("GET", "/api/health", headers={"Accept-Encoding": "gzip"})
        self.assertNotIn("Content-Encoding", h)
        self.assertEqual(json.loads(body)["ok"], True)
        cookie = self.login()
        st, h, body = self.req("GET", "/api/snapshot", headers={"Cookie": cookie, "Accept-Encoding": "gzip"})
        self.assertEqual(h.get("Content-Encoding"), "gzip")
        self.assertIn("nets", json.loads(gzip.decompress(body)))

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

    def test_tune_route_guards(self):
        st, _, _ = self.req("POST", "/api/tune", {"n": "brandmeister", "num": "91"})
        self.assertEqual(st, 401)
        cookie = self.login()
        st, _, _ = self.req("POST", "/api/tune", {"n": "brandmeister", "num": "91"},
                            {"Cookie": cookie, "X-Requested-With": "no"})
        self.assertEqual(st, 403)
        for bad in ({"n": "../x", "num": "91"}, {"n": "brandmeister", "num": "9a"},
                    {"n": "brandmeister", "num": "0"}, {"n": "brandmeister", "num": "1234567890"},
                    {"n": "brandmeister", "num": True}):
            st, _, body = self.req("POST", "/api/tune", bad, {"Cookie": cookie})
            self.assertEqual(st, 400, bad)
            self.assertIn("message", json.loads(body))
        st, _, body = self.req("GET", "/api/snapshot", headers={"Cookie": cookie})
        self.assertIn("tune", json.loads(body))
        st, _, body = self.req("GET", "/api/tune-status", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        self.assertEqual(set(json.loads(body)), {"ok", "tune", "on", "favs_on", "tuner"})
        for bad in ({"fav": -1}, {"fav": "1"}, {"fav": True}, {"fav": lh.FAV_INDEX_MAX}, {"fav": 1.5},
                    {"fav": 0, "key": "x"}, {"fav": 0, "key": {"n": "..", "mode": "DMR"}},
                    {"fav": 0, "key": {"n": "tgif", "mode": "NOPE"}},
                    {"fav": 0, "key": {"n": "tgif", "mode": "DMR", "num": 5}}):
            st, _, body = self.req("POST", "/api/tune", bad, {"Cookie": cookie})
            self.assertEqual(st, 400, bad)
            self.assertIn("message", json.loads(body))
        st, _, body = self.req("POST", "/api/tune", {"fav": 0}, {"Cookie": cookie})
        self.assertEqual(st, 404)
        lh.HUB.settings["view_open"] = True
        st, _, body = self.req("GET", "/api/snapshot")
        self.assertNotIn("tune", json.loads(body))
        st, _, _ = self.req("GET", "/api/tune-status")
        self.assertEqual(st, 401)

    def test_the_cookie_is_secure_behind_an_https_proxy(self):
        on = unittest.mock.patch.dict(lh.HUB.settings["server"], {"allow_wan": True})
        on.start()
        self.addCleanup(on.stop)
        for proto, want in (("https", True), ("http", False)):
            _, h, _ = self.req("POST", "/api/login", {"password": "right"},
                               {"X-Forwarded-For": "203.0.113.9", "X-Forwarded-Proto": proto})
            self.assertEqual("; Secure" in h["Set-Cookie"], want)

    def test_whoami_does_not_renew(self):
        cookie = self.login()
        token = cookie.split("=", 1)[1]
        key = lh.sess_digest(token)

        def older(d):
            d["sessions"][key] -= 100
        before = lh.auth_shared_mutate(older)["sessions"][key]
        st, _, body = self.req("GET", "/api/whoami", headers={"Cookie": cookie})
        self.assertTrue(json.loads(body)["auth"])
        self.assertEqual(lh.auth_shared_mutate(lambda d: None)["sessions"][key], before)

    def test_a_node_talker_login_opens_last_heard(self):
        nt_path = sorted(glob.glob(os.path.join(ROOT, "nodetalker_v[0-9]*.py")),
                         key=lambda f: [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]])[-1]
        os.environ.setdefault("NODETALKER_CONFIG_DIR", os.path.join(TMP, "nt"))
        nspec = importlib.util.spec_from_file_location("nt_for_lastheard", nt_path)
        nt = importlib.util.module_from_spec(nspec)
        sys.modules["nt_for_lastheard"] = nt
        nspec.loader.exec_module(nt)
        nt._SHARED_AUTH_DIR = lh._SHARED_AUTH_DIR
        with unittest.mock.patch.object(nt, "_pw_stamp", lambda: "stamp"):
            token, _ = nt._issue_session()
            set_cookies = nt.sess_cookies_set(nt._SESSION_COOKIE_NAME, token, 3600, True, True)
        for c in set_cookies:
            st, _, body = self.req("GET", "/api/whoami", headers={"Cookie": c.split(";")[0]})
            self.assertTrue(json.loads(body)["auth"], c)
        self.req("POST", "/api/logout", headers={"Cookie": set_cookies[0].split(";")[0]})
        with unittest.mock.patch.object(nt, "_pw_stamp", lambda: "stamp"):
            self.assertFalse(nt._check_session(token))

    def test_login_is_shared_through_the_node_file(self):
        cookie = self.login()
        self.assertTrue(cookie.startswith("asl_dvs_session="))
        token, _ = lh.auth_issue(lh._SESS_POLICY, "stamp")
        st, _, body = self.req("GET", "/api/whoami", headers={"Cookie": "asl_dvs_session=" + token})
        self.assertTrue(json.loads(body)["auth"])
        self.assertNotIn(token, open(os.path.join(lh._SHARED_AUTH_DIR, "auth_session.json")).read())

    def test_stream_view_and_view_route(self):
        cookie = self.login()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/api/stream?v=" + urllib.parse.quote(json.dumps({"view": "nets", "ids": ["tgif"]})),
                     headers={"Cookie": cookie})
        r = conn.getresponse()
        r.fp.readline()
        r.fp.readline()
        sid = json.loads(r.fp.readline()[6:])["sid"]
        self.assertEqual(lh.HUB.views[sid], ("nets", ("tgif",)))
        st, _, _ = self.req("POST", "/api/view", {"sid": sid, "view": "act"}, {"Cookie": cookie})
        self.assertEqual(st, 200)
        self.assertEqual(lh.HUB.views[sid], ("act", ()))
        st, _, _ = self.req("POST", "/api/view", {"sid": sid, "view": "all"})
        self.assertEqual(st, 401)
        st, _, body = self.req("POST", "/api/view", {"sid": "gone", "view": "all"}, {"Cookie": cookie})
        self.assertEqual(st, 404)
        self.assertIn("message", json.loads(body))
        r.close()
        conn.close()
        self.assertTrue(wait_for(lambda: sid not in lh.HUB.views, 8))
        self.assertIn(sid, lh.HUB.leaving)
        lh.HUB.leaving.clear()

    def test_logout_ends_an_open_stream(self):
        cookie = self.login()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/api/stream", headers={"Cookie": cookie})
        r = conn.getresponse()
        self.assertEqual(r.status, 200)
        self.assertEqual(r.fp.readline(), b"retry: 3000\n")
        self.assertEqual(r.fp.readline(), b"\n")
        self.assertTrue(r.fp.readline().startswith(b'data: {"e": "hi", "sid": "'))
        self.assertEqual(r.fp.readline(), b"\n")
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
