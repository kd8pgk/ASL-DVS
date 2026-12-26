#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import array
import contextlib
import glob
import importlib.util
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = sorted(glob.glob(os.path.join(ROOT, "nodetalker_v[0-9]*.py")))[-1]
_tmp = tempfile.mkdtemp()
os.environ["NODETALKER_SUITELOG"] = os.path.join(_tmp, "suitelog.jsonl")
os.environ["NODETALKER_SUITELOG_FLAG"] = os.path.join(_tmp, "suitelog.on")
spec = importlib.util.spec_from_file_location("nt_listenfrom_under_test", path)
nt = importlib.util.module_from_spec(spec)
sys.modules["nt_listenfrom_under_test"] = nt
spec.loader.exec_module(nt)

FRAME = nt.FRAME_SAMPLES
LINKED = {"ready": True, "linked": True, "main": "2000"}
MAIN, NODE = 3000, 5000


def tone(level):
    return array.array("h", [level if i // 8 % 2 else -level for i in range(FRAME)]).tobytes()


def usrp(pcm, keyup=True):
    return nt.USRP_HEADER.pack(b"USRP", 1, 0, 1 if keyup else 0, 0, 0, 0, 0) + pcm


class ListenFrom(unittest.TestCase):
    def setUp(self):
        self.t = 1000.0
        self.heard = []
        for p in (mock.patch.object(nt.time, "monotonic", lambda: self.t), mock.patch.object(nt, "HUB", nt.Hub()),
                  mock.patch.object(nt, "LISTEN", nt.ListenPick()), mock.patch.object(nt, "KEYED", nt.KeyedWatch()),
                  mock.patch.object(nt, "TALKER", nt.Talker()), mock.patch.object(nt, "RXH", nt.RxHealth()),
                  mock.patch.object(nt, "RXC", nt.RxClean()),
                  mock.patch.dict(nt._config, {"listen_from": "node", "rx_hpf": False, "rx_agc": False, "rx_gate": 0}),
                  contextlib.redirect_stdout(io.StringIO())):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)
        nt.KEYED.ok = True
        nt.TALKER.last_unkey = -1e9
        self.lst = nt.HUB.add_listener("127.0.0.1", True)

    def run_for(self, secs, main=0, node=None, keyed=None):
        got = set()
        if keyed is not None:
            nt.KEYED.keyed = keyed
        for _ in range(round(secs / 0.02)):
            self.t += 0.02
            if main is not None:
                nt.HUB.feed(tone(main))
            if node is not None:
                nt.LISTEN.node(usrp(tone(node)), self.t)
            nt.HUB.tick()
            out = array.array("h", nt.HUB.wait_chunk(self.lst, 0))
            got.add(max(out) if out else None)
        return got

    def over(self, secs=1.0, main=MAIN, node=NODE):
        got = self.run_for(secs, main, node, keyed=True)
        nt.LISTEN.node(usrp(nt.PCM_SILENCE, False), self.t)
        return got

    def on_node(self):
        nt.LISTEN.link(LINKED)
        self.run_for(1.0, keyed=False)
        self.assertEqual(nt.LISTEN.using, "node")

    def test_the_main_feed_is_the_default(self):
        self.assertEqual(nt.DEFAULT_CONFIG["listen_from"], "main")
        nt._config["listen_from"] = "main"
        nt.LISTEN.link(LINKED)
        self.run_for(1.0)
        self.assertEqual(self.over(), {MAIN})
        self.assertEqual(nt.LISTEN.state(), {"pick": "main", "using": "main", "note": "", "falls": 0, "last": None})

    def test_moves_at_a_pause_once_linked(self):
        self.run_for(1.0)
        self.assertEqual(self.over(), {MAIN})
        nt.LISTEN.link(LINKED)
        self.assertEqual(self.over(2.0), {MAIN})
        self.assertIn("next pause", nt.LISTEN.state()["note"])
        self.run_for(1.0, keyed=False)
        self.assertEqual(nt.LISTEN.state()["note"], "")
        self.assertEqual(self.over(), {0, NODE})
        self.assertEqual(self.run_for(0.5, keyed=False) - {0, NODE}, set())

    def test_a_key_up_starts_with_a_short_buffer(self):
        self.on_node()
        nt.LISTEN.node(usrp(tone(NODE)), self.t)
        self.assertEqual(list(nt.HUB.frames), [nt.PCM_SILENCE] * nt.LISTEN_PRIME + [tone(NODE)])
        nt.LISTEN.node(usrp(tone(NODE)), self.t)
        self.assertEqual(len(nt.HUB.frames), nt.LISTEN_PRIME + 2)
        nt.LISTEN.node(usrp(nt.PCM_SILENCE, False), self.t)
        nt.LISTEN.node(usrp(tone(NODE)), self.t)
        self.assertEqual(len(nt.HUB.frames), nt.LISTEN_PRIME + 3)

    def test_silent_node_goes_back_within_two_seconds_and_returns(self):
        self.on_node()
        self.over()
        self.run_for(2.0, keyed=False)
        self.assertEqual(self.run_for(1.9, MAIN, None, keyed=True), {0})
        self.assertIn(MAIN, self.run_for(0.3, MAIN))
        st = nt.LISTEN.state()
        self.assertEqual((st["using"], st["falls"], st["last"]["why"]), ("main", 1, nt.LISTEN_BACK["silent"]))
        self.assertIn("was silent", st["note"])
        nt.LISTEN.link(LINKED)
        self.run_for(5.0, keyed=False)
        self.assertEqual(nt.LISTEN.using, "main")
        self.assertEqual(self.over(1.5), {MAIN})
        self.run_for(1.0, keyed=False)
        self.assertEqual((nt.LISTEN.using, nt.LISTEN.state()["note"]), ("node", ""))

    def test_a_node_sending_silence_counts_as_silent(self):
        self.on_node()
        self.assertIn(MAIN, self.run_for(3.0, MAIN, 0, keyed=True))
        self.assertEqual(nt.LISTEN.using, "main")

    def test_ids_and_own_transmissions_are_no_fault(self):
        self.on_node()
        self.assertEqual(self.run_for(8.0, MAIN, None, keyed=False), {0})
        nt.TALKER.keyed = True
        self.assertEqual(self.run_for(8.0, MAIN, None, keyed=True), {0})
        self.assertEqual(nt.LISTEN.using, "node")

    def test_without_key_up_state_it_waits_longer(self):
        self.on_node()
        nt.KEYED.ok = False
        self.run_for(10.0, MAIN)
        self.assertEqual(nt.LISTEN.using, "node")
        self.run_for(6.0, MAIN)
        self.assertEqual(nt.LISTEN.using, "main")

    def test_three_silences_in_an_hour_keep_the_main_feed(self):
        self.on_node()
        for n in range(3):
            self.run_for(2.5, MAIN, None, keyed=True)
            self.assertEqual(nt.LISTEN.using, "main")
            self.over(1.5)
            self.run_for(1.0, keyed=False)
            self.assertEqual(nt.LISTEN.using, "node" if n < 2 else "main")
        self.assertIn("3 times", nt.LISTEN.state()["note"])
        nt.LISTEN.link({"ready": True, "linked": False})
        nt.LISTEN.link(LINKED)
        self.run_for(2.0)
        self.assertEqual(nt.LISTEN.using, "main")
        self.t += 3600
        self.over(1.5)
        self.run_for(1.0, keyed=False)
        self.assertEqual(nt.LISTEN.using, "node")

    def test_link_lost_and_back(self):
        self.on_node()
        nt.LISTEN.link({"ready": True, "linked": None})
        self.assertEqual(nt.LISTEN.using, "node")
        nt.LISTEN.link({"ready": True, "linked": False})
        self.assertIn("not linked", nt.LISTEN.state()["note"])
        self.assertEqual(self.over(), {MAIN})
        nt.LISTEN.link(LINKED)
        self.run_for(1.0, keyed=False)
        self.assertEqual((nt.LISTEN.using, nt.LISTEN.state()["falls"]), ("node", 1))
        nt.LISTEN.link({"ready": False, "linked": None})
        self.assertIn("not set up", nt.LISTEN.state()["note"])

    def test_the_node_carries_on_without_the_main_feed(self):
        self.run_for(1.0)
        self.run_for(4.0, None)
        self.assertFalse(nt.HUB.snapshot()["receiving"])
        self.assertIn(NODE, self.run_for(1.0, None, NODE, keyed=True))
        self.assertTrue(nt.HUB.snapshot()["receiving"])
        nt.LISTEN.link({"ready": True, "linked": False})
        self.assertEqual(nt.LISTEN.using, "node")
        self.assertIn("no audio arrives on the main feed", nt.LISTEN.state()["note"])

    def test_pauses_between_overs_are_no_gaps_in_the_health_check(self):
        self.on_node()
        nt.RXH = nt.RxHealth()
        for _ in range(4):
            self.over(0.5)
            self.run_for(0.2, keyed=False)
        row = nt.RXH.window()[-1]
        self.assertEqual((row["gaps"], row["pkts"]), (0, 100))

    def test_picking_it_in_the_settings(self):
        nt._config["listen_from"] = "main"
        with mock.patch.object(nt, "save_config"), mock.patch.object(nt, "tx_state", lambda *a, **k: LINKED), \
                mock.patch.object(nt.threading, "Thread", lambda target, **k: mock.Mock(start=target)):
            self.assertFalse(nt.config_update({"listen_from": "both"})["ok"])
            r = nt.config_update({"listen_from": "node"})
            self.assertEqual((r["ok"], r["restart"]), (True, False))
            self.assertIn("next pause", r["message"])
            self.run_for(1.0)
            self.assertEqual(nt.LISTEN.using, "node")
            self.assertNotIn("Listen", nt.config_update({"tot_sec": 60})["message"])
            self.assertIn("main feed", nt.config_update({"listen_from": "main"})["message"])
            self.assertEqual(self.over(), {MAIN})

    def test_bad_packets_are_ignored(self):
        self.on_node()
        n = len(nt.HUB.frames)
        for data in (b"", b"USRP", usrp(b"\x01" * 10), b"XXXX" + usrp(tone(NODE))[4:],
                     nt.USRP_HEADER.pack(b"USRP", 1, 0, 1, 0, 2, 0, 0) + tone(NODE)):
            nt.LISTEN.node(data, self.t)
        self.assertEqual(len(nt.HUB.frames), n)

    def test_the_comparison_still_hears_both(self):
        self.on_node()
        with mock.patch.object(nt.FEEDCHECK, "on", True), mock.patch.object(nt.FEEDCHECK, "main") as main:
            self.over(0.1)
        self.assertEqual(main.call_count, 5)

    def test_public_status_does_not_show_it(self):
        self.assertNotIn("listen", nt.build_status(False))


if __name__ == "__main__":
    unittest.main()
