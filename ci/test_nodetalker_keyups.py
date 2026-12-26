#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import glob
import http.client
import importlib.util
import json
import os
import re
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = sorted(glob.glob(os.path.join(ROOT, "nodetalker_v[0-9]*.py")))[-1]
_tmp = tempfile.mkdtemp()
os.environ["NODETALKER_SUITELOG"] = os.path.join(_tmp, "suitelog.jsonl")
os.environ["NODETALKER_SUITELOG_FLAG"] = os.path.join(_tmp, "suitelog.on")
spec = importlib.util.spec_from_file_location("nt_keyups_under_test", path)
nt = importlib.util.module_from_spec(spec)
sys.modules["nt_keyups_under_test"] = nt
spec.loader.exec_module(nt)

LOUD, QUIET = -12.0, -90.0


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Watch(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.rows = []
        for p in (mock.patch.object(nt.time, "monotonic", self.clock),
                  mock.patch.object(nt, "_kc_add", lambda secs, peak, **k: self.rows.append(dict(k, secs=secs, peak=peak)))):
            p.start()
            self.addCleanup(p.stop)
        self.w = nt.KeyedWatch()
        self.w.ok = True

    def audio(self, secs, db=LOUD):
        for _ in range(int(round(secs / 0.02))):
            self.w.note_frame(db)
            self.clock.t += 0.02

    def poll(self, keyed, who="2000"):
        self.w.update(keyed, who if keyed else "", self.clock.t)

    def asleep(self):
        self.w.fresh = True

    def test_the_first_key_up_after_a_quiet_spell_is_logged(self):
        self.asleep()
        self.audio(0.1)
        self.poll(True)
        self.audio(0.2)
        self.poll(False)
        self.assertEqual(len(self.rows), 1)
        r = self.rows[0]
        self.assertEqual((r["source"], r["who"], r["kerchunk"]), ("keyed", "2000", True))
        self.assertAlmostEqual(r["secs"], 0.3, places=2)
        self.assertAlmostEqual(r["keyed_secs"], 0.3, places=2)

    def test_a_long_first_transmission_is_not_a_kerchunk(self):
        self.asleep()
        self.audio(0.1)
        self.poll(True)
        self.audio(5)
        self.poll(False)
        self.assertEqual([r["kerchunk"] for r in self.rows], [False])

    def test_a_key_up_over_before_the_first_answer_is_logged_from_audio(self):
        self.asleep()
        self.audio(0.2)
        self.clock.t += 0.3
        self.poll(False)
        self.assertEqual(len(self.rows), 1)
        self.assertNotIn("source", self.rows[0])
        self.assertAlmostEqual(self.rows[0]["secs"], 0.2, places=2)

    def test_node_audio_without_a_key_up_is_not_logged(self):
        self.asleep()
        self.audio(0.2)
        self.poll(False)
        self.audio(1)
        self.poll(False)
        self.clock.t += 2
        self.poll(False)
        self.assertEqual(self.rows, [])

    def test_a_session_that_starts_mid_key_up_with_no_audio_seen_is_left_out(self):
        self.asleep()
        self.poll(True)
        self.poll(False)
        self.assertEqual(self.rows, [])

    def test_your_own_audio_is_left_out(self):
        self.asleep()
        with mock.patch.object(nt.TALKER, "keyed", True):
            self.audio(0.2)
        self.clock.t += 0.3
        self.poll(False)
        self.assertEqual(self.rows, [])

    def test_the_tail_of_one_key_up_is_not_added_to_the_next(self):
        self.poll(True)
        self.audio(1)
        self.poll(False)
        self.audio(0.06)
        self.poll(True)
        self.audio(0.1)
        self.poll(False)
        self.assertAlmostEqual(self.rows[1]["secs"], 0.1, places=2)

    def test_audio_asks_asterisk_at_once(self):
        self.w.note_frame(QUIET)
        self.assertFalse(self.w.poll_now.is_set())
        self.w.note_frame(LOUD)
        self.assertTrue(self.w.poll_now.is_set())

    def test_losing_asterisk_logs_a_finished_burst_once(self):
        self.asleep()
        self.audio(0.2)
        self.clock.t += 1
        self.w._down("gone")
        self.w._down("gone")
        self.assertEqual(len(self.rows), 1)


class Manager(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"Asterisk Call Manager/9.0\r\n")
        q = {}
        for raw in self.rfile:
            line = raw.decode().strip()
            if line:
                k, _, v = line.partition(": ")
                q[k] = v
                continue
            if q.get("Action") == "Login":
                time.sleep(self.server.login_sec)
            body = "Response: Success\r\nActionID: %s\r\n" % q.get("ActionID", "")
            if q.get("Action") == "RptStatus":
                links = self.server.links or "1,2000TU"
                body += "Var: RPT_RXKEYED=%d\r\nVar: RPT_ALINKS=%s\r\n" % (self.server.keyed, links)
            try:
                self.wfile.write((body + "\r\n").encode())
            except OSError:
                return
            q = {}


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    keyed = 0
    links = ""
    login_sec = 0.0


class Live(unittest.TestCase):
    def test_key_ups_after_quiet_spells_reach_the_log(self):
        srv = Server(("127.0.0.1", 0), Manager)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        rows = []
        for p in (mock.patch.object(nt, "AMI_PORT", srv.server_address[1]), mock.patch.object(nt, "AMI_IDLE_SEC", 0.8),
                  mock.patch.object(nt, "ami_credentials", lambda *a: ("u", "s")),
                  mock.patch.object(nt, "main_node", lambda: "1999"),
                  mock.patch.object(nt, "_kc_add", lambda secs, peak, **k: rows.append(dict(k, secs=secs)))):
            p.start()
            self.addCleanup(p.stop)
        w = nt.KeyedWatch()
        threading.Thread(target=w.loop, daemon=True).start()
        self.addCleanup(setattr, w, "_wanted", lambda now: False)
        end = time.monotonic() + 10
        while not w.ok and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(w.ok)
        for login, secs in ((0.0, 0.15), (0.0, 0.3), (0.4, 0.2), (0.0, 1.0)):
            time.sleep(1.6)
            srv.login_sec = login
            before = len(rows)
            srv.keyed = 1
            end = time.monotonic() + secs
            while time.monotonic() < end:
                w.note_frame(LOUD)
                w.wake(time.monotonic())
                time.sleep(0.02)
            srv.keyed = 0
            time.sleep(0.9)
            self.assertEqual(len(rows) - before, 1, (login, secs, rows))
            self.assertEqual(rows[-1].get("source"), None if login else "keyed")


class WhoKeyedUp(unittest.TestCase):
    def setUp(self):
        self.log = nt.KeyLog()
        bridges = {"digital": "1999", "m17": "1998", "svx": "1997", "zello": "1996"}
        for name, fake in (("KEYLOG", self.log), ("bridge_nodes", lambda: bridges), ("main_node", lambda: "1000"),
                           ("_echodb_rows", lambda: ([("12345", "12345 \u00b7 KD8PGK-L", "")], True))):
            p = mock.patch.object(nt, name, fake)
            p.start()
            self.addCleanup(p.stop)

    def test_each_node_gets_its_own_key_up(self):
        for t, keyed, node in ((100, True, "51234"), (100.3, True, "51234"), (104, True, "1999"), (109, False, ""),
                               (109.3, False, ""), (120, True, "local")):
            self.log.note(keyed, node, t)
        self.assertEqual([(k["node"], k["start"], k["end"]) for k in self.log.since(0)],
                         [("51234", 100, 104), ("1999", 104, 109), ("local", 120, 0.0)])
        self.assertEqual([k["node"] for k in self.log.since(105)], ["1999", "local"])

    def test_the_answer_names_the_kind_of_node(self):
        for n, node in enumerate(("local", "1999", "1998", "1997", "1996", "3012345", "1500", "51234")):
            self.log.note(True, node, 100 + n)
        r = nt.local_keyups(0)
        self.assertEqual([k["kind"] for k in r["keyups"]],
                         ["local", "digital", "m17", "svx", "zello", "echolink", "private", "asl"])
        self.assertEqual([k["call"] for k in r["keyups"]], [""] * 5 + ["KD8PGK-L", "", ""])
        self.assertEqual((r["ok"], r["ready"]), (True, nt.KEYED.ok))

    def test_asterisk_going_away_ends_the_key_up(self):
        self.log.note(True, "51234", 100)
        w = nt.KeyedWatch()
        w.ok = w.keyed = True
        w._down("gone")
        self.assertGreater(self.log.since(0)[0]["end"], 100)

    def test_the_watch_fills_the_list(self):
        srv = Server(("127.0.0.1", 0), Manager)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        for p in (mock.patch.object(nt, "AMI_PORT", srv.server_address[1]),
                  mock.patch.object(nt, "ami_credentials", lambda *a: ("u", "s")),
                  mock.patch.object(nt, "_kc_add", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)
        w = nt.KeyedWatch()
        w.wake(time.monotonic())
        threading.Thread(target=w.loop, daemon=True).start()
        self.addCleanup(setattr, w, "_wanted", lambda now: False)
        for links in ("2,51234TK,1999TU", "2,51234TU,1999TK", "2,51234TU,1999TU"):
            time.sleep(0.7)
            srv.links = links
        time.sleep(0.7)
        self.assertEqual([(k["node"], k["end"] > k["start"]) for k in self.log.since(0)], [("51234", True), ("1999", True)])


class LocalRoute(unittest.TestCase):
    def test_the_key_is_needed(self):
        key = "k" * 64
        with mock.patch.object(nt, "_read_local_key", lambda: key), mock.patch.object(nt, "local_keyups", lambda since: {"ok": True, "since": since}):
            srv = nt.ThreadingHTTPServer(("127.0.0.1", 0), nt.Handler)
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            for headers, code in (({}, 403), ({"X-ASL-DVS-Local-Key": "x" * 64}, 403),
                                  ({"X-ASL-DVS-Local-Key": key, "X-Forwarded-For": "192.0.2.1"}, 403),
                                  ({"X-ASL-DVS-Local-Key": key}, 200)):
                c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
                c.request("POST", "/api/local/keyups", json.dumps({"since": 12.5}), headers)
                r = c.getresponse()
                body = json.loads(r.read())
                c.close()
                self.assertEqual(r.status, code, headers)
            self.assertEqual(body["since"], 12.5)


class Settings(unittest.TestCase):
    def test_waits_that_drop_nothing_become_one_second(self):
        for old, new in ((0, 0), (100, 1000), (400, 1000), (500, 1000), (599, 1000), (600, 600), (900, 900), (1000, 1000)):
            self.assertEqual(nt._norm_kc_delay(old), new)
        for bad in (50, 1001, -1):
            with self.assertRaises(ValueError):
                nt._norm_kc_delay(bad)

    def test_the_page_offers_only_waits_that_work(self):
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        sel = re.search(r'id="cfg-kerchunk_delay_ms">(.*?)</select>', text).group(1)
        self.assertEqual(re.findall(r'value="(\d+)"', sel), ["0", "600", "700", "800", "900", "1000"])


BAL = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
const a = src.indexOf('const AUTO_WINDOW_MIN = 1'), b = src.indexOf('async function balEnsureSnap(run)');
const c = src.indexOf('function autoStop()'), d = src.indexOf('function balPick(');
if (a < 0 || b < 0 || c < 0 || d < 0) { console.log('NOFIND'); process.exit(2); }
let now = 1e6, playing = false, authed = true, balOff = false, keyed = false, talking = false, chk = null, wakes = 0, held = 0;
const out = {starts: [], posts: [], loads: 0, notes: [], listens: 0};
const Date2 = {now: () => now};
const BAL_WATCH_MS = 3000, BAL_ID = 'pabcdefgh', CHK_MIN_SPEECH = 5;
const BAL_RX_KEYS = ['rx_gain_db'], BAL_TX_KEYS = ['tx_gain_db'], NET = {delay: (x) => x};
const document = {visibilityState: 'visible'};
const navigator = {wakeLock: {request: async () => { wakes++; held++; return {released: false, release() { if (!this.released) { this.released = true; held--; } }}; }}};
const timers = [];
const sleep = (ms) => new Promise((r) => timers.push({at: now + ms, fn: r}));
const setTimeout2 = (fn, ms) => timers.push({at: now + ms, fn: fn});
const setInterval2 = (fn, ms) => { const t = {at: now + ms, fn: fn, every: ms}; timers.push(t); return t; };
const clearInterval2 = (t) => { const i = timers.indexOf(t); if (i >= 0) timers.splice(i, 1); };
let pickFor = () => null, act = 30;
const appInfo = () => null, appAudio = () => false, appStatsOk = () => true, note = (i, k, t) => out.notes.push(t);
const startListen = () => { out.listens++; };
const api = async (p) => { if (p === '/api/load') out.loads++; return {ok: true, config: {}, cpu_pct: 5}; };
const post = async (p, b) => { out.posts.push([p, b]); return {ok: true, owner: true}; };
const chkStart = (m) => { out.starts.push(now); chk = {running: true}; const mine = chk; setTimeout2(() => { if (chk === mine) chkStop(); }, m * 60000); };
const chkStop = () => { chk = null; const w = autoRun.wait; autoRun.wait = null; autoRun.window = false; w({rx: {actSecs: act}, tx: {actSecs: 0}}); };
const balRxScore = () => 0, balTxScore = () => 0, balPick = () => pickFor(), balQuiet = async () => true, balEnsureSnap = async () => {};
const balApply = async () => ({ok: true}), balRefreshSnap = () => {}, balIsGain = () => true, balRevert = async () => {};
eval((src.slice(a, b) + src.slice(c, d)).replace(/\bDate\.now/g, 'Date2.now').replace(/\bsetTimeout\(/g, 'setTimeout2(')
  .replace(/\bsetInterval\(/g, 'setInterval2(').replace(/\bclearInterval\(/g, 'clearInterval2(').replace(/^let autoRun/m, 'var autoRun')
  .replace(/^const /gm, 'var ') + '\n;globalThis.T = {autoStart, balSeeLinks, balSeeCfg, autoStop};');
const flush = async () => { for (let i = 0; i < 30; i++) await null; };
const run = async (ms) => {
  const end = now + ms;
  await flush();
  for (;;) {
    timers.sort((x, y) => x.at - y.at);
    if (!timers.length || timers[0].at > end) break;
    const t = timers.shift();
    now = t.at;
    if (t.every) { t.at += t.every; timers.push(t); }
    t.fn();
    await flush();
  }
  now = end;
};
(async () => {
  const res = {};
  T.autoStart();
  await run(600000);
  res.off = {starts: out.starts.length, listens: out.listens, wakes: wakes, loads: out.loads};
  playing = true;
  await run(5000);
  res.held_in_window = held;
  await run(695000);
  res.three = out.starts.length;
  res.rest_note = out.notes[out.notes.length - 1];
  res.held_in_rest = held;
  const l0 = out.loads;
  await run(1200000);
  res.rest = {starts: out.starts.length, loads: out.loads - l0};
  T.balSeeLinks(['1999']); T.balSeeLinks(['1999']);
  await run(5000);
  res.first_links = out.starts.length;
  T.balSeeLinks([]); T.balSeeLinks(['1999']);
  await run(5000);
  res.same_link = out.starts.length;
  T.balSeeLinks(['1999', '2000']);
  await run(5000);
  res.new_link = out.starts.length;
  await run(700000);
  const n0 = out.starts.length;
  T.balSeeCfg({rx_gain_db: 0}); T.balSeeCfg({rx_gain_db: 0});
  await run(5000);
  res.same_cfg = out.starts.length - n0;
  T.balSeeCfg({rx_gain_db: 3});
  await run(5000);
  res.new_cfg = out.starts.length - n0;
  playing = false;
  const s1 = out.starts.length;
  await run(600000);
  res.stopped = {starts: out.starts.length - s1, held: held, listens: out.listens};
  playing = true; act = 1;
  const s2 = out.starts.length;
  await run(3600000);
  res.no_speech = out.starts.length - s2;
  act = 30; pickFor = () => ({change: {rx_gain_db: 1}, text: 'x.'});
  const s3 = out.starts.length;
  await run(3600000);
  res.changing = out.starts.length - s3;
  console.log(JSON.stringify(res));
  process.exit(0);
})();
"""


class Balancer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as fh:
            fh.write(BAL)
        out = subprocess.run(["node", fh.name, path], capture_output=True, text=True, timeout=60)
        os.remove(fh.name)
        if out.returncode:
            raise AssertionError(out.stdout + out.stderr)
        cls.r = json.loads(out.stdout)
        with open(path, encoding="utf-8") as src:
            cls.text = src.read()

    def test_it_does_nothing_and_never_turns_listen_on_while_listen_is_off(self):
        self.assertEqual(self.r["off"], {"starts": 0, "listens": 0, "wakes": 0, "loads": 0})
        self.assertNotIn("startListen('system', 'balancer')", self.text)

    def test_it_stops_when_listen_stops(self):
        self.assertEqual(self.r["stopped"], {"starts": 0, "held": 0, "listens": 0})

    def test_it_rests_after_three_measurements_with_nothing_to_change(self):
        self.assertEqual(self.r["three"], 3)
        self.assertEqual(self.r["rest"], {"starts": 3, "loads": 0})
        self.assertIn("resting for 30 min", self.r["rest_note"])

    def test_the_screen_is_held_only_while_it_measures(self):
        self.assertEqual((self.r["held_in_window"], self.r["held_in_rest"]), (1, 0))

    def test_only_a_new_node_or_a_changed_setting_ends_the_rest(self):
        self.assertEqual((self.r["first_links"], self.r["same_link"], self.r["new_link"]), (3, 3, 4))
        self.assertEqual((self.r["same_cfg"], self.r["new_cfg"]), (0, 1))

    def test_measurements_without_speech_do_not_count_as_nothing_to_change(self):
        self.assertGreater(self.r["no_speech"], 10)
        self.assertGreater(self.r["changing"], 10)

    def test_the_reset_question_says_what_happens(self):
        self.assertNotIn("kept as a backup file. The cut-off", self.text)
        self.assertNotIn("a running test stops", self.text)


if __name__ == "__main__":
    unittest.main()
