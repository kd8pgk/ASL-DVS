import glob
import http.client
import importlib.util
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="nr_live_")
os.environ["NODERECORDER_CONFIG_DIR"] = os.path.join(WORK, "conf")
os.environ["NODERECORDER_RPT_CONF"] = os.path.join(WORK, "rpt.conf")
os.environ["NODERECORDER_LOCAL_KEY"] = os.path.join(WORK, "local_api.key")
os.makedirs(os.environ["NODERECORDER_CONFIG_DIR"], exist_ok=True)
KEY = "k" * 64
with open(os.environ["NODERECORDER_LOCAL_KEY"], "w") as fh:
    fh.write(KEY + "\n")
with open(os.environ["NODERECORDER_RPT_CONF"], "w") as fh:
    fh.write("[general]\n")


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("nr_live_under_test", newest("noderecorder_v[0-9]*.py"))
nr = importlib.util.module_from_spec(spec)
sys.modules["nr_live_under_test"] = nr
spec.loader.exec_module(nr)


def packet(level, keyup=1):
    pcm = (level.to_bytes(2, "little", signed=True) + (-level).to_bytes(2, "little", signed=True)) * 80
    return nr.USRP_HEADER.pack(b"USRP", 0, 0, keyup, 0, 0, 0, 0) + (pcm if keyup else b"")


class LocalRoutes(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(nr, "RXCLIPS", nr.RxClips()), mock.patch.object(nr, "KEYLOG", nr.KeyLog()),
                  mock.patch.object(nr.Handler, "_wan_refused", lambda self: False), mock.patch.object(nr, "bridge_nodes", lambda *a: {"digital": "1999"}), mock.patch.object(nr, "log_event", lambda *a: None)):
            p.start()
            self.addCleanup(p.stop)
        self.srv = nr.ThreadingHTTPServer(("127.0.0.1", 0), nr.Handler)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def post(self, path, body, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
        try:
            c.request("POST", path, json.dumps(body), {"X-ASL-DVS-Local-Key": KEY} if headers is None else headers)
            r = c.getresponse()
            return r.status, r.read(), dict(r.getheaders())
        finally:
            c.close()

    def test_the_key_is_needed(self):
        for path in ("/api/local/level", "/api/local/rx", "/api/local/keyups"):
            for headers in ({}, {"X-ASL-DVS-Local-Key": "x" * 64}, {"X-ASL-DVS-Local-Key": KEY, "X-Forwarded-For": "192.0.2.1"},
                            {"X-Requested-With": "XMLHttpRequest"}):
                code, raw, _ = self.post(path, {"after": 0}, headers)
                self.assertEqual((code, json.loads(raw)["message"]), (403, "Forbidden"), (path, headers))
            self.assertEqual(self.post(path, {})[0], 200, path)
            self.assertEqual(self.post(path, [1])[0], 200, path)

    def test_received_audio_is_handed_over_once(self):
        self.assertEqual(json.loads(self.post("/api/local/rx", {"after": 0, "quiet": 3, "floor": 750})[1]), {"ok": True, "clip": False})
        began = time.time()
        for _ in range(100):
            nr.RXCLIPS.packet(packet(4000))
        level = json.loads(self.post("/api/local/level", {"quiet": 15, "floor": 400})[1])
        self.assertEqual((level["keyed"], level["level"], level["pause"], level["problem"]), (True, 4000, 600, ""))
        nr.RXCLIPS.packet(packet(0, keyup=0))
        code, raw, head = self.post("/api/local/rx", {"after": 0})
        self.assertEqual((code, head["Content-Type"], len(raw)), (200, "application/octet-stream", 32000))
        self.assertAlmostEqual(float(head["X-Clip-Time"]), began, delta=1.5)
        self.assertEqual(json.loads(self.post("/api/local/rx", {"after": int(head["X-Clip-Id"])})[1])["clip"], False)

    def test_who_keyed_up(self):
        now = time.time()
        for keyed, node, at in ((True, "51234", now - 9), (True, "1999", now - 6), (False, "", now - 2)):
            nr.KEYLOG.note(keyed, node, at)
        d = json.loads(self.post("/api/local/keyups", {"since": now - 60})[1])
        self.assertEqual([(k["node"], k["kind"], round(k["end"] - k["start"])) for k in d["keyups"]], [("51234", "asl", 3), ("1999", "digital", 4)])
        self.assertEqual((d["ok"], d["ready"]), (True, nr.KEYED.ok))


class AudioLink(unittest.TestCase):
    def turn(self, state, talker=False):
        linked, naps = [], [None, None]

        def nap(_secs):
            if not naps:
                raise SystemExit
            naps.pop()

        with mock.patch.object(nr, "talker_active", lambda: talker), mock.patch.object(nr, "rec_node_state", lambda: dict(state)), \
                mock.patch.object(nr, "ilink", lambda main, how, node: (linked.append((main, how, node)), (True, ""))[1]), \
                mock.patch.object(nr, "log_event", lambda *a: None), mock.patch.object(nr.time, "sleep", nap):
            try:
                nr.link_keeper_loop()
            except SystemExit:
                pass
        return linked

    def test_the_node_is_linked_while_node_talker_is_stopped(self):
        state = {"main": "1000", "ready": True, "linked": False, "owner": "recorder"}
        want = [("1000", 3, nr.REC_NODE)] * 2
        self.assertEqual(self.turn(state), want)
        self.assertEqual(self.turn(dict(state, owner="talker")), want)
        self.assertIn("not linked", nr._rx_problem["text"])
        self.assertEqual(self.turn(dict(state, owner="talker"), talker=True), [])
        self.assertEqual(nr._rx_problem["text"], "")
        self.assertEqual(self.turn(dict(state, owner="")), [])
        self.assertEqual(self.turn(dict(state, linked=True)), [])
        self.assertEqual(nr._rx_problem["text"], "")

    def test_what_is_missing_is_said(self):
        state = {"main": "1000", "ready": True, "linked": True, "owner": "recorder"}
        self.assertEqual(nr.rx_problem(state), "")
        for change, words in (({"main": ""}, "node number"), ({"ready": False}, "Setup tab"), ({"linked": None}, "Asterisk"),
                              ({"linked": False}, "not linked")):
            self.assertIn(words, nr.rx_problem(dict(state, **change)))


if __name__ == "__main__":
    unittest.main()
