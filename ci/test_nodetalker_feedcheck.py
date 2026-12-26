#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import array
import contextlib
import glob
import http.client
import importlib.util
import io
import json
import math
import os
import random
import sys
import tempfile
import threading
import unittest
import wave
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = sorted(glob.glob(os.path.join(ROOT, "nodetalker_v[0-9]*.py")))[-1]
_tmp = tempfile.mkdtemp()
os.environ["NODETALKER_SUITELOG"] = os.path.join(_tmp, "suitelog.jsonl")
os.environ["NODETALKER_SUITELOG_FLAG"] = os.path.join(_tmp, "suitelog.on")
spec = importlib.util.spec_from_file_location("nt_feedcheck_under_test", path)
nt = importlib.util.module_from_spec(spec)
sys.modules["nt_feedcheck_under_test"] = nt
spec.loader.exec_module(nt)

FRAME = nt.FRAME_SAMPLES
QUIET = [0] * FRAME


def speech(secs, seed=1, level=9000):
    rnd = random.Random(seed)
    out, n = [], int(secs * 8000)
    phase, gain, pitch, tone = 0.0, 0.0, 130.0, 900.0
    for i in range(n):
        if i % 640 == 0:
            goal = rnd.choice((0.15, 0.4, 0.7, 1.0))
            pitch, tone = rnd.uniform(95, 190), rnd.uniform(400, 2400)
        gain += (goal - gain) * 0.004
        phase += 2 * math.pi * pitch / 8000
        buzz = sum(math.sin(phase * k) / k for k in (1, 2, 3, 5))
        out.append(int(level * gain * (0.5 * buzz + 0.35 * math.sin(2 * math.pi * tone * i / 8000) + 0.05 * rnd.uniform(-1, 1))))
    return out


def ulaw_pass(samples):
    out = []
    for x in samples:
        u = ~nt._ulaw_byte(x) & 0xFF
        v = ((((u & 0x0F) << 3) + 0x84) << ((u & 0x70) >> 4)) - 0x84
        out.append(-v if u & 0x80 else v)
    return out


def scaled(samples, db):
    g = 10 ** (db / 20)
    return [int(max(-32768, min(32767, x * g))) for x in samples]


class Rig:
    def __init__(self, seed=5):
        self.rnd = random.Random(seed)
        self.t = 5000.0
        self.now = self.t
        self.main, self.node, self.keys = [], [], []

    def mix(self, buf, at, samples):
        buf.append((at, samples))

    def say(self, at, samples, main=True, node=True, delay=0.04, node_db=0.0, codec=True):
        if main:
            self.main.append((at, samples))
        if node:
            self.node.append((at + delay, scaled(ulaw_pass(samples) if codec else samples, node_db)))

    def run(self, fc, secs, hole=None, jitter=0.004, own=()):
        n = int(secs / 0.02)
        feeds = []
        for parts, always in ((self.main, True), (self.node, False)):
            line = array.array("h", bytes(2 * FRAME * n))
            live = [always] * n
            for at, samples in parts:
                i = int(round(at * 8000))
                line[i:i + len(samples)] = array.array("h", samples)
                for f in range(i // FRAME, min(n, (i + len(samples)) // FRAME + 1)):
                    live[f] = True
            feeds.append((line, live))
        events, came = [], [0.0, 0.0]
        for f in range(n):
            t = self.t + f * 0.02
            for w in (0, 1):
                came[w] = max(came[w], t + self.rnd.uniform(0, jitter))
            pcm = feeds[0][0][f * FRAME:(f + 1) * FRAME].tobytes()
            events.append((came[0], 0, pcm))
            if feeds[1][1][f] and not (hole and hole[0] <= f * 0.02 < hole[1]):
                events.append((came[1], 1, feeds[1][0][f * FRAME:(f + 1) * FRAME].tobytes()))
            elif f and feeds[1][1][f - 1] and not feeds[1][1][f]:
                events.append((t, 2, b""))
            if f % 12 == 0:
                events.append((t, 3, b""))
        events.sort(key=lambda e: e[0])
        seq = 0
        for t, kind, pcm in events:
            self.now = t
            nt.TALKER.keyed = any(a <= t - self.t < b for a, b in own)
            if kind == 0:
                fc.main(pcm, t)
            elif kind in (1, 2):
                seq += 1
                fc.node(nt.USRP_HEADER.pack(b"USRP", seq, 0, int(kind == 1), 0, 0, 0, 0) + pcm, t)
            else:
                self.step(fc, t)
        nt.TALKER.keyed = False

    @staticmethod
    def step(fc, t):
        job = fc._cut(t)
        if job:
            fc._row(job, 0.0)


@contextlib.contextmanager
def quiet_world(rig, keyups=(), ready=True):
    def who(_since):
        off = nt.time.time() - rig.now
        return {"ready": ready, "keyups": [dict(k, start=k["start"] + rig.t + off, end=k["end"] and k["end"] + rig.t + off, call=k.get("call", ""))
                                           for k in keyups]}
    with mock.patch.object(nt, "local_keyups", who), mock.patch.object(nt.time, "monotonic", lambda: rig.now), \
            mock.patch.object(nt.KEYED, "wake", lambda now: None), mock.patch.object(nt.TALKER, "last_unkey", -1e9):
        yield


def checker():
    fc = nt.FeedCheck()
    fc.on, fc.linked, fc.minutes = True, True, 5
    return fc


def key(start, end, node="2000", kind="asl", **k):
    return dict(k, start=start, end=end, node=node, kind=kind)


class Grid(unittest.TestCase):
    def frames(self, times, first=()):
        return [(t, b"\1\0" * FRAME, i in first) for i, t in enumerate(times)]

    def test_late_packets_are_not_gaps(self):
        times = [i * 0.02 for i in range(20)]
        times[8:12] = [0.225, 0.225, 0.226, 0.226]
        start, slots, gaps = nt.feed_grid(self.frames(times))
        self.assertEqual((slots, gaps), (list(range(20)), []))
        self.assertAlmostEqual(start, 0.0)

    def test_a_real_gap_is_found(self):
        times = [i * 0.02 for i in range(10)] + [0.12 + i * 0.02 for i in range(10, 20)]
        _start, slots, gaps = nt.feed_grid(self.frames(times))
        self.assertEqual(gaps, [120])
        self.assertEqual(slots[10], 16)

    def test_a_new_key_up_is_not_a_gap(self):
        times = [i * 0.02 for i in range(10)] + [1.0 + i * 0.02 for i in range(10)]
        self.assertEqual(nt.feed_grid(self.frames(times, first={0, 10}))[2], [])

    def test_empty(self):
        self.assertEqual(nt.feed_grid([]), (0.0, [], []))
        self.assertEqual(len(nt.feed_track([], [])), 0)


class Compare(unittest.TestCase):
    def one(self, rig, secs, keyups=(), ready=True, **k):
        fc = checker()
        with quiet_world(rig, keyups, ready):
            rig.run(fc, secs, **k)
        return list(fc.rows), fc

    def test_same_audio_with_a_delay(self):
        for delay in (0.0, 0.06, 0.225, -0.05):
            rig = Rig()
            rig.say(1.0, speech(3.0), delay=delay)
            rows, _ = self.one(rig, 6.0, [key(1.0, 4.0)])
            self.assertEqual(len(rows), 1)
            r = rows[0]
            self.assertAlmostEqual(r["delay_ms"], delay * 1000, delta=11)
            self.assertAlmostEqual(r["level_db"], 0.0, delta=0.3)
            self.assertGreater(r["match_db"], 25)
            self.assertEqual((r["only_main_ms"], r["only_node_ms"], r["gaps_main"], r["gaps_node"]), (0, 0, [], []))
            self.assertEqual((r["kind"], r["who"]), ("key", "Node 2000"))
            self.assertAlmostEqual(r["secs"], 3.0, delta=0.3)
            self.assertIn("same sound", r["text"])

    def test_a_steady_tone_lines_up(self):
        rig = Rig()
        rig.say(1.0, [int(6000 * math.sin(2 * math.pi * 1000 * i / 8000)) for i in range(3200)], delay=0.1)
        r = self.one(rig, 4.0)[0][0]
        self.assertAlmostEqual(r["delay_ms"], 100, delta=11)
        self.assertEqual((r["only_main_ms"], r["only_node_ms"]), (0, 0))

    def test_a_run_that_starts_mid_sentence_skips_that_piece(self):
        rig = Rig()
        rig.say(0.0, speech(2.0))
        rig.say(5.0, speech(2.0, 3))
        fc = checker()
        fc.skip = rig.t + nt.FEED_SKIP_SEC
        with quiet_world(rig):
            rig.run(fc, 9.0)
        self.assertEqual(len(fc.rows), 1)
        self.assertIn("On both.", fc.rows[0]["text"])

    def test_level_difference(self):
        rig = Rig()
        rig.say(1.0, speech(3.0), node_db=-6.0)
        r = self.one(rig, 6.0)[0][0]
        self.assertAlmostEqual(r["level_db"], -6.0, delta=0.4)
        self.assertIn("6.0 dB quieter", r["text"])
        self.assertEqual(r["only_main_ms"], 0)

    def test_worse_sound_is_noticed(self):
        rig = Rig()
        voice = speech(3.0)
        rnd = random.Random(3)
        rig.main.append((1.0, voice))
        rig.node.append((1.05, [int(max(-32768, min(32767, x + rnd.gauss(0, 900)))) for x in voice]))
        r = self.one(rig, 6.0)[0][0]
        self.assertLess(r["match_db"], 25)
        self.assertNotIn("same sound", r["text"])

    def test_own_transmission_only_on_the_main_feed(self):
        rig = Rig()
        rig.say(1.0, speech(2.0), node=False)
        rows, fc = self.one(rig, 5.0, own=[(0.9, 3.1)])
        self.assertEqual([(r["kind"], r["node_ms"], r["text"]) for r in rows], [("own", 0, "Only on the main feed.")])
        v = nt.feed_verdict(rows)
        self.assertEqual(v["cls"], "warn")
        self.assertIn("Only on the main feed: 1, of which 1 of your own.", v["lines"])
        self.assertIn("another station talking", v["todo"])

    def test_an_id_without_a_key_up(self):
        rig = Rig()
        rig.say(1.0, speech(2.0), node=False)
        rows, _ = self.one(rig, 5.0)
        self.assertEqual(rows[0]["kind"], "none")
        rows, _ = self.one(rig, 5.0, ready=False)
        self.assertEqual(rows[0]["kind"], "unknown")

    def test_a_courtesy_tone_missing_at_the_end(self):
        rig = Rig()
        rig.say(1.0, speech(3.0))
        tone = [int(8000 * math.sin(2 * math.pi * 800 * i / 8000)) for i in range(2400)]
        rig.say(4.4, tone, node=False)
        r = self.one(rig, 7.0, [key(1.0, 4.0)])[0][0]
        self.assertAlmostEqual(r["only_main_ms"], 300, delta=60)
        self.assertEqual(r["only_main_at"], "end")
        self.assertIn("at the end only on the main feed", r["text"])

    def test_only_on_the_node(self):
        rig = Rig()
        rig.say(1.0, speech(2.0), main=False)
        rows, _ = self.one(rig, 5.0)
        self.assertEqual(rows[0]["text"], "Only on node 1921.")
        self.assertIn("main feed was silent", nt.feed_verdict(rows)["head"])

    def test_missing_audio_in_the_node_feed(self):
        rig = Rig()
        rig.say(1.0, speech(4.0))
        r = self.one(rig, 7.0, hole=(2.5, 2.9))[0][0]
        self.assertEqual(len(r["gaps_node"]), 1)
        self.assertAlmostEqual(r["gaps_node"][0], 400, delta=25)
        self.assertEqual(r["gaps_main"], [])
        self.assertAlmostEqual(r["delay_ms"], 40, delta=11)

    def test_bunched_packets(self):
        for seed in range(1, 7):
            rig = Rig(seed)
            rig.say(1.0, speech(3.0, seed), delay=0.1)
            r = self.one(rig, 6.0, jitter=0.06)[0][0]
            self.assertAlmostEqual(r["delay_ms"], 100, delta=11)
            self.assertGreater(r["match_db"], 25)
            self.assertEqual((r["gaps_main"], r["gaps_node"], r["only_main_ms"], r["only_node_ms"]), ([], [], 0, 0))

    def test_a_long_over_is_cut_and_goes_on(self):
        rig = Rig()
        voice = speech(4.0)
        with mock.patch.object(nt, "FEED_SPAN_SEC", 5.0):
            rig.say(1.0, voice + speech(4.0, 2) + speech(4.0, 3))
            rows, _ = self.one(rig, 16.0, [key(1.0, 13.0)])
        self.assertGreaterEqual(len(rows), 2)
        self.assertEqual([r["cont"] for r in rows], [False] + [True] * (len(rows) - 1))
        self.assertEqual([(r["only_main_ms"], r["only_node_ms"]) for r in rows], [(0, 0)] * len(rows))
        self.assertEqual({r["kind"] for r in rows}, {"key"})

    def test_two_transmissions_are_two_rows(self):
        rig = Rig()
        rig.say(1.0, speech(2.0))
        rig.say(5.0, speech(2.0, 7))
        rows, _ = self.one(rig, 9.0, [key(1.0, 3.0), key(5.0, 7.0, "3001234", "echolink", call="W1AW")])
        self.assertEqual([r["who"] for r in rows], ["Node 2000", "EchoLink W1AW"])

    def test_clips_line_up(self):
        rig = Rig()
        rig.say(1.0, speech(3.0), delay=0.2)
        rows, fc = self.one(rig, 6.0)
        got = []
        for feed in ("main", "node"):
            with wave.open(io.BytesIO(fc.clip(rows[0]["id"], feed))) as w:
                self.assertEqual((w.getframerate(), w.getnchannels(), w.getsampwidth()), (8000, 1, 2))
                a = array.array("h")
                a.frombytes(w.readframes(w.getnframes()))
                got.append(a)
        self.assertEqual(len(got[0]), len(got[1]))
        firsts = [next(i for i, x in enumerate(a) if abs(x) > 1500) for a in got]
        self.assertLess(abs(firsts[0] - firsts[1]), 200)
        self.assertIsNone(fc.clip(99, "main"))
        self.assertIsNone(fc.clip(rows[0]["id"], "other"))

    def test_only_the_last_clips_are_kept(self):
        rig = Rig()
        for i in range(11):
            rig.say(1.0 + 3 * i, speech(0.8, i + 1))
        rows, fc = self.one(rig, 35.0)
        self.assertEqual(len(rows), 11)
        self.assertEqual(sorted(fc.clips), [r["id"] for r in rows][-nt.FEED_CLIPS:])

    def test_silence_makes_no_rows_and_keeps_little(self):
        rows, fc = self.one(Rig(), 10.0)
        self.assertEqual(rows, [])
        self.assertLessEqual(len(fc.q[0]), 30)

    def test_not_linked_is_not_counted(self):
        rig = Rig()
        rig.say(1.0, speech(2.0), node=False)
        fc = checker()
        fc.linked = False
        with quiet_world(rig):
            rig.run(fc, 5.0)
        self.assertIn("was not linked", fc.rows[0]["text"])
        self.assertEqual(nt.feed_verdict(list(fc.rows))["head"], "Nothing heard yet.")


class Verdict(unittest.TestCase):
    def test_all_good(self):
        fc = checker()
        rig = Rig()
        rig.say(1.0, speech(2.0))
        rig.say(5.0, speech(2.0, 4))
        rig.say(9.0, speech(2.0, 6))
        with quiet_world(rig, [key(1.0, 3.0)]):
            rig.run(fc, 13.0, own=[(4.9, 7.1)])
        v = nt.feed_verdict(list(fc.rows))
        self.assertEqual((v["cls"], v["todo"]), ("ok", []))
        self.assertIn("On both feeds: 3 of 3.", v["lines"])
        fc.began = 1.8e9
        text = fc.report(list(fc.rows), v)
        self.assertIn("all of the audio so far", text)
        self.assertEqual(len([ln for ln in text.splitlines() if "On both." in ln]), 3)


class Control(unittest.TestCase):
    def test_refusals(self):
        good = {"ready": True, "linked": True, "main": "1999"}
        fc = nt.FeedCheck()
        with mock.patch.object(nt, "tx_state", lambda **k: good):
            self.assertIn("5, 15 or 60", fc.start(7)["error"])
            with mock.patch.object(nt.HUB, "last_rx", 0.0):
                self.assertIn("main feed", fc.start(5)["error"])
        with mock.patch.object(nt, "tx_state", lambda **k: dict(good, ready=False)):
            self.assertIn("not set up", fc.start(5)["error"])
        with mock.patch.object(nt, "tx_state", lambda **k: dict(good, linked=False)):
            self.assertIn("not linked", fc.start(5)["error"])
        self.assertFalse(fc.on)
        self.assertFalse(fc.stop()["ok"])
        self.assertFalse(nt.feed_action({})["ok"])
        self.assertFalse(nt.feed_action({"op": "start", "minutes": True})["ok"])

    def test_start_stop_over_http(self):
        srv = nt.Server(("127.0.0.1", 0), nt.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        fc = nt.FeedCheck()

        def ask(method, url, body=None, authed=True):
            with mock.patch.object(nt.Handler, "_authed", lambda self: authed):
                c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
                c.request(method, url, json.dumps(body) if body is not None else None,
                          {"X-Requested-With": "XMLHttpRequest", "Content-Type": "application/json"})
                r = c.getresponse()
                data = r.read()
                c.close()
                return r.status, r.getheader("Content-Type"), data

        try:
            with mock.patch.object(nt, "FEEDCHECK", fc), mock.patch.object(nt.HUB, "last_rx", nt.time.monotonic()), \
                    mock.patch.object(nt, "tx_state", lambda **k: {"ready": True, "linked": True, "main": "1999"}):
                for method, url in (("GET", "/api/feedcheck"), ("GET", "/api/feedcheck/audio?id=1&feed=main"), ("POST", "/api/feedcheck")):
                    self.assertEqual(ask(method, url, {} if method == "POST" else None, authed=False)[0], 401)
                d = json.loads(ask("POST", "/api/feedcheck", {"op": "start", "minutes": 5})[2])
                self.assertTrue(d["ok"] and d["on"], d)
                fc.skip = 0.0
                self.assertIn("already running", json.loads(ask("POST", "/api/feedcheck", {"op": "start", "minutes": 5})[2])["error"])
                pcm = array.array("h", speech(1.0)).tobytes()
                t = nt.time.monotonic()
                for i in range(0, len(pcm), 320):
                    fc.main(pcm[i:i + 320], t - 1.0 + i / 16000)
                    fc.node(nt.USRP_HEADER.pack(b"USRP", i, 0, 1, 0, 0, 0, 0) + pcm[i:i + 320], t - 0.95 + i / 16000)
                self.assertTrue(json.loads(ask("POST", "/api/feedcheck", {"op": "stop"})[2])["ok"])
                for _ in range(100):
                    if not fc.on:
                        break
                    nt.time.sleep(0.05)
                d = json.loads(ask("GET", "/api/feedcheck")[2])
                self.assertEqual((d["on"], d["ended"], d["count"], d["rows"][0]["clip"]), (False, "stopped", 1, True))
                self.assertIn("stopped early", d["report"])
                rid = d["rows"][0]["id"]
                code, ctype, data = ask("GET", f"/api/feedcheck/audio?id={rid}&feed=node")
                self.assertEqual((code, ctype, data[:4]), (200, "audio/wav", b"RIFF"))
                for bad in ("id=99&feed=main", "id=x&feed=main", f"id={rid}&feed=../x", ""):
                    self.assertEqual(ask("GET", "/api/feedcheck/audio?" + bad)[0], 404)
                fc._drop_clips(fc.run)
                self.assertEqual(ask("GET", f"/api/feedcheck/audio?id={rid}&feed=node")[0], 404)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_nothing_is_kept_when_off(self):
        fc = nt.FeedCheck()
        fc.main(b"\1\0" * 160, 1.0)
        fc.node(nt.USRP_HEADER.pack(b"USRP", 1, 0, 1, 0, 0, 0, 0) + b"\1\0" * 160, 1.0)
        self.assertEqual((len(fc.q[0]), len(fc.q[1])), (0, 0))


if __name__ == "__main__":
    unittest.main()
