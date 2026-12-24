import email.message
import glob
import importlib.util
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="nt_local_")
os.environ["NODETALKER_SUITELOG"] = os.path.join(WORK, "suitelog.jsonl")
os.environ["NODETALKER_SUITELOG_FLAG"] = os.path.join(WORK, "suitelog.on")
os.environ.setdefault("NODETALKER_CONFIG_DIR", os.path.join(WORK, "nt"))
os.environ["NODETALKER_LOCAL_KEY"] = os.path.join(WORK, "local_api.key")
os.environ["NODETALKER_TOOLS_DIR"] = os.path.join(WORK, "tools")


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("nt_local_under_test", newest("nodetalker_v[0-9]*.py"))
nt = importlib.util.module_from_spec(spec)
sys.modules["nt_local_under_test"] = nt
spec.loader.exec_module(nt)
KEY = "k" * 64
with open(os.environ["NODETALKER_LOCAL_KEY"], "w") as fh:
    fh.write(KEY + "\n")

FAVS = [{"mode": "DMR", "num": "31665", "net": "TGIF", "label": "Hams"},
        {"mode": "DMR", "num": "91", "net": "AmComm", "label": "World"},
        {"mode": "ASL", "num": "2560", "net": "", "label": "Hub"},
        {"mode": "M17", "num": "M17-USA", "module": "A", "net": "", "label": "M17 USA"},
        {"mode": "YSF", "num": "33034", "net": "", "label": "Ohio"}]


class Patched(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.saved = {}
        self.rec = None
        self.need = None
        fakes = {
            "fav_load": lambda: [dict(f) for f in FAVS],
            "fav_connect": lambda i, net_action=None: (self.calls.append(("fav", i)), {"ok": True, "message": "Tuned fav"})[1],
            "tune_connect": lambda b: (self.calls.append(("adhoc", b)), {"ok": True, "message": "Tuned adhoc"})[1],
            "recorder_busy": lambda: self.rec,
            "rec_confirm_needed": lambda path, body: self.need,
            "main_node": lambda: "1000",
            "rpt_links": lambda node, max_age=2.0: (True, [{"node": "2560", "state": "ESTABLISHED"},
                                                           {"node": "41522", "state": "CONNECTING"}]),
            "nc_running": lambda cached=False: False,
        }
        for k, v in fakes.items():
            self.saved[k] = getattr(nt, k)
            setattr(nt, k, v)

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(nt, k, v)


class LocalActions(Patched):
    def test_finds_the_favorite(self):
        self.assertEqual(nt.local_find_fav({"mode": "DMR", "num": "31665"}), 0)
        self.assertEqual(nt.local_find_fav({"mode": "DMR", "num": "091", "net": "amcomm"}), 1)
        self.assertIsNone(nt.local_find_fav({"mode": "DMR", "num": "91", "net": "TGIF"}))
        self.assertEqual(nt.local_find_fav({"mode": "asl", "num": "2560"}), 2)
        self.assertEqual(nt.local_find_fav({"mode": "M17", "num": "m17-usa", "module": "A"}), 3)
        self.assertIsNone(nt.local_find_fav({"mode": "M17", "num": "M17-USA", "module": "B"}))
        with self.assertRaises(ValueError):
            nt.local_find_fav({"mode": "FAX", "num": "1"})

    def test_tunes_a_favorite_or_any_station(self):
        r = nt.local_action({"action": "fav-tune", "mode": "YSF", "num": "33034"})
        self.assertTrue(r["ok"])
        self.assertEqual(self.calls, [("fav", 4)])
        nt.local_action({"action": "fav-tune", "mode": "DMR", "num": "3100", "net": "TGIF", "label": "USA", "x": 1})
        self.assertEqual(self.calls[-1], ("adhoc", {"mode": "DMR", "num": "3100", "net": "TGIF", "label": "USA", "module": None}))
        self.assertFalse(nt.local_action({"action": "fav-tune", "mode": "FAX", "num": "1"})["ok"])
        self.assertFalse(nt.local_action({"action": "nope"})["ok"])

    def test_a_recording_blocks_a_tune(self):
        self.rec = {"entry": "Net", "elapsed": 61, "end": ""}
        r = nt.local_action({"action": "fav-tune", "mode": "YSF", "num": "33034"})
        self.assertFalse(r["ok"])
        self.assertIn("recording", r["error"])
        self.rec = None
        self.need = {"kind": "digital", "message": "A scheduled recording is using the digital bridge."}
        r = nt.local_action({"action": "fav-tune", "mode": "YSF", "num": "33034"})
        self.assertFalse(r["ok"])
        self.assertIn("from Node Talker", r["error"])
        self.assertEqual(self.calls, [])

    def test_status(self):
        nt._solo.update(mode="DMR", target="DMR|TGIF|31665", tune="31665", name="DMR TGIF 31665")
        try:
            r = nt.local_action({"action": "tune-status"})
        finally:
            nt._solo.update(mode="", target="", tune="", name="")
        d = json.loads(r["message"])
        self.assertEqual((d["mode"], d["target"], d["tune"], d["nc"], d["links"]), ("DMR", "DMR|TGIF|31665", "31665", False, ["2560"]))


class FakeHandler(nt.Handler):
    def __init__(self, peer, headers, body):
        self.client_address = (peer, 5555)
        self.headers = email.message.Message()
        for k, v in headers.items():
            self.headers[k] = v
        self.body = body
        self.out = None

    def _read_json(self):
        return self.body

    def _json(self, code, obj, headers=None, etag_skip=()):
        self.out = (code, obj)


class LocalRoute(Patched):
    def call(self, peer="127.0.0.1", key=KEY, extra=None, body=None):
        h = {"X-ASL-DVS-Local-Key": key} if key is not None else {}
        h.update(extra or {})
        x = FakeHandler(peer, h, body if body is not None else {"action": "fav-tune", "mode": "ASL", "num": "2560"})
        x._local_action()
        return x.out

    def test_key_loopback_and_no_proxy(self):
        code, obj = self.call()
        self.assertEqual(code, 200, obj)
        self.assertEqual(self.calls, [("fav", 2)])
        for kw in ({"key": None}, {"key": "0" * 64}, {"peer": "192.168.1.9"},
                   {"extra": {"X-Forwarded-For": "203.0.113.9"}}, {"extra": {"CF-Connecting-IP": "203.0.113.9"}}):
            code, obj = self.call(**kw)
            self.assertEqual(code, 403, kw)
            self.assertEqual(obj["message"], "Forbidden")
        self.assertEqual(len(self.calls), 1)

    def test_errors_carry_a_message(self):
        code, obj = self.call(body={"action": "nope"})
        self.assertEqual(code, 400)
        self.assertIn("Unknown local action", obj["message"])
        self.assertEqual(obj["error"], obj["message"])


class LastHeardPeer(unittest.TestCase):
    def setUp(self):
        self.dir = nt.TOOLS_RUN_DIR
        os.makedirs(self.dir, exist_ok=True)
        for f in os.listdir(self.dir):
            os.remove(os.path.join(self.dir, f))
        nt._LH_PEER["at"] = -1e9

    def write(self, d, name="lastheard.json"):
        with open(os.path.join(self.dir, name), "w") as fh:
            json.dump(d, fh)
        nt._LH_PEER["at"] = -1e9

    def test_running_last_heard_is_reported(self):
        self.assertIsNone(nt.lastheard_peer())
        self.write({"tool": "lastheard", "port": 8992, "scheme": "https", "version": "0.20.0", "pid": os.getpid()})
        self.assertEqual(nt.lastheard_peer(), {"port": 8992, "scheme": "https"})

    def test_stale_or_bad_files_are_ignored(self):
        self.write({"tool": "lastheard", "port": 8992, "scheme": "https", "pid": 2 ** 22 + 12345})
        self.assertIsNone(nt.lastheard_peer())
        for bad in ({"tool": "lastheard", "port": 0, "scheme": "https", "pid": os.getpid()},
                    {"tool": "lastheard", "port": "8992", "scheme": "https", "pid": os.getpid()},
                    {"tool": "other", "port": 8992, "scheme": "https", "pid": os.getpid()},
                    {"tool": "lastheard", "port": 8992, "scheme": "ftp", "pid": os.getpid()}):
            self.write(bad)
            self.assertIsNone(nt.lastheard_peer(), bad)
        with open(os.path.join(self.dir, "lastheard.json"), "w") as fh:
            fh.write("{not json")
        nt._LH_PEER["at"] = -1e9
        self.assertIsNone(nt.lastheard_peer())

    def test_answer_is_cached_briefly(self):
        self.write({"tool": "lastheard", "port": 8992, "scheme": "http", "pid": os.getpid()})
        self.assertEqual(nt.lastheard_peer()["scheme"], "http")
        os.remove(os.path.join(self.dir, "lastheard.json"))
        self.assertEqual(nt.lastheard_peer()["port"], 8992)
        nt._LH_PEER["at"] = -1e9
        self.assertIsNone(nt.lastheard_peer())



class Speak(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.saved = (nt.tx_state, nt.TALKER._packet, nt.HUB.audio_active, nt._cfg_get)
        self.ready = {"ready": True, "linked": True}
        real = nt._cfg_get
        nt.tx_state = lambda *a, **k: dict(self.ready)
        nt.TALKER._packet = lambda payload, keyup: self.sent.append((payload, keyup))
        nt.HUB.audio_active = lambda: False
        nt._cfg_get = lambda k: 30 if k == "tot_sec" else real(k)

    def tearDown(self):
        nt.speak_stop()
        nt.tx_state, nt.TALKER._packet, nt.HUB.audio_active, nt._cfg_get = self.saved
        nt.PTT_LOCK["on"] = False

    def run_pacer(self, secs=3.0):
        end = nt.time.monotonic() + secs
        while nt.time.monotonic() < end:
            nt.TALKER._tick()
            nt.time.sleep(0.02)
            if not nt.TALKER.keyed:
                return

    def test_a_clip_is_sent_whole_and_unkeys(self):
        audio = bytes([1, 0]) * 160 * 25
        r = nt.speak_start(audio)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["seconds"], 0.5)
        self.assertFalse(nt.speak_start(audio)["ok"])
        self.run_pacer()
        self.assertFalse(nt.TALKER.keyed)
        voiced = [p for p, k in self.sent if k and any(p)]
        self.assertEqual(len(voiced), 25)
        self.assertFalse(self.sent[-1][1])

    def test_limits_and_locks_refuse_it(self):
        self.assertIn("time-out", nt.speak_start(bytes(16000 * 29))["error"])
        nt.PTT_LOCK["on"] = True
        self.assertIn("locked", nt.speak_start(bytes(3200))["error"])
        nt.PTT_LOCK["on"] = False
        self.ready = {"ready": True, "linked": False}
        self.assertIn("not linked", nt.speak_start(bytes(3200))["error"])
        self.assertEqual(self.sent, [])

    def test_stop_unkeys(self):
        self.assertTrue(nt.local_action({"action": "speak-stop"})["ok"])
        self.assertTrue(nt.speak_start(bytes(16000 * 5))["ok"])
        self.assertTrue(nt.local_action({"action": "speak-stop"})["ok"])
        self.assertFalse(nt.TALKER.keyed)

    def test_the_route_needs_the_key(self):
        with open(newest("nodetalker_v[0-9]*.py"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("def _local_speak(self):\n        if not self._local_allowed():", text)


def usrp(keyup, payload=bytes([1, 0]) * 160):
    return nt.USRP_HEADER.pack(b"USRP", 1, 0, keyup, 0, 0, 0, 0) + payload


class Received(unittest.TestCase):
    def setUp(self):
        self.rx = nt.RxClips()

    def over(self, frames, start=1000.0):
        for n in range(frames):
            self.rx.packet(usrp(1), start + n * 0.02)
        self.rx.packet(usrp(0), start + frames * 0.02)

    def test_each_transmission_is_one_clip(self):
        self.assertIsNone(self.rx.next_after(0, 999.0))
        self.over(60)
        self.over(70, 1005.0)
        first = self.rx.next_after(0, 1010.0)
        self.assertEqual(len(first[2]), 60 * 320)
        second = self.rx.next_after(first[0], 1010.0)
        self.assertEqual(len(second[2]), 70 * 320)
        self.assertIsNone(self.rx.next_after(second[0], 1010.0))

    def test_nothing_is_kept_unless_asked_or_when_short(self):
        self.over(60)
        self.assertIsNone(self.rx.next_after(0, 1002.0))
        self.over(10, 1003.0)
        self.assertIsNone(self.rx.next_after(0, 1004.0))
        self.over(60, 1200.0)
        self.assertIsNone(self.rx.next_after(0, 1202.0))

    def test_a_long_over_is_cut_at_pauses_and_at_the_cap(self):
        loud = (3000).to_bytes(2, "little", signed=True) * 160
        hush = bytes(320)
        self.rx.next_after(0, 999.0)
        frames = [loud] * 200 + [hush] * 20 + [loud] * 500 + [hush] * 20
        for n, frame in enumerate(frames):
            self.rx.packet(usrp(1, frame), 1000.0 + n * 0.02)
        self.rx.packet(usrp(0), 1000.0 + len(frames) * 0.02)
        lengths, last = [], 0
        while True:
            clip = self.rx.next_after(last, 1020.0)
            if clip is None:
                break
            last = clip[0]
            lengths.append(len(clip[2]) // 320)
        self.assertEqual(lengths, [215, 400, 125])

    def test_the_split_level_can_be_changed(self):
        loud = (3000).to_bytes(2, "little", signed=True) * 160
        soft = (900).to_bytes(2, "little", signed=True) * 160
        for pct, want in ((15, 1), (40, 2)):
            rx = nt.RxClips()
            rx.set_quiet(pct)
            rx.next_after(0, 999.0)
            for n, frame in enumerate([loud] * 150 + [soft] * 20 + [loud] * 60):
                rx.packet(usrp(1, frame), 1000.0 + n * 0.02)
            rx.packet(usrp(0), 1005.0)
            got, last = 0, 0
            while rx.next_after(last, 1006.0):
                last = rx.next_after(last, 1006.0)[0]
                got += 1
            self.assertEqual(got, want, pct)

    def test_the_noise_floor_decides_what_a_pause_is(self):
        loud = (3000).to_bytes(2, "little", signed=True) * 160
        hiss = (900).to_bytes(2, "little", signed=True) * 160
        for floor, want in ((400, 1), (1200, 2)):
            rx = nt.RxClips()
            rx.set_quiet(3, floor)
            rx.next_after(0, 999.0)
            for n, frame in enumerate([loud] * 150 + [hiss] * 20 + [loud] * 60):
                rx.packet(usrp(1, frame), 1000.0 + n * 0.02)
            rx.packet(usrp(0), 1005.0)
            got, last = 0, 0
            while rx.next_after(last, 1006.0):
                last = rx.next_after(last, 1006.0)[0]
                got += 1
            self.assertEqual(got, want, floor)

    def test_the_meter_shows_level_and_pause_point(self):
        loud = (3000).to_bytes(2, "little", signed=True) * 160
        self.assertEqual(self.rx.meter(999.0), {"ok": True, "keyed": False, "level": 0, "pause": 400})
        self.rx.packet(usrp(1, loud), 1000.0)
        self.assertEqual(self.rx.meter(1000.1), {"ok": True, "keyed": True, "level": 3000, "pause": 450})
        self.assertFalse(self.rx.meter(1001.0)["keyed"])

    def test_net_mode_holds_far_more(self):
        rx = self.rx
        piece = bytes(nt.SPEAK_BYTES_PER_SEC)

        def fill():
            for i in range(nt.RXCLIP_KEEP + 20):
                rx.started, rx.buf = 1000.0 + i, bytearray(piece)
                rx._cut()

        fill()
        self.assertEqual(len(rx.clips), nt.RXCLIP_KEEP)
        rx.set_net(True)
        fill()
        self.assertEqual(len(rx.clips), nt.RXCLIP_KEEP * 2 + 20)

    def test_a_lost_unkey_ends_after_a_gap(self):
        self.rx.next_after(0, 999.0)
        for n in range(60):
            self.rx.packet(usrp(1), 1000.0 + n * 0.02)
        self.assertIsNone(self.rx.next_after(0, 1001.3))
        self.assertIsNotNone(self.rx.next_after(0, 1003.0))

if __name__ == "__main__":
    unittest.main(verbosity=2)
