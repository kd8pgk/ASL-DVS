import glob
import importlib.util
import json
import os
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="nr_keyups_")
os.environ["NODERECORDER_CONFIG_DIR"] = os.path.join(WORK, "conf")
os.makedirs(os.environ["NODERECORDER_CONFIG_DIR"], exist_ok=True)


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("nr_keyups_under_test", newest("noderecorder_v[0-9]*.py"))
nr = importlib.util.module_from_spec(spec)
sys.modules["nr_keyups_under_test"] = nr
spec.loader.exec_module(nr)


class Clock:
    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at


class KeyupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.clock = Clock(datetime(2026, 12, 3, 10, 2, 30))
        self.cfg = {"keyups_track": True, "node": "1234", "schedule_tz": ""}
        self.patches = [
            mock.patch.object(nr, "KEYUP_DIR", os.path.join(self.tmp.name, "keyups")),
            mock.patch.object(nr, "KEYUP_CURRENT_PATH", os.path.join(self.tmp.name, "keyups_current.json")),
            mock.patch.object(nr, "sched_now", self.clock),
            mock.patch.object(nr, "_cfg_get", side_effect=lambda k: self.cfg[k]),
            mock.patch.object(nr, "keyup_where_now", return_value=("ASL", "2000", "")),
        ]
        for p in self.patches:
            p.start()
        self.log = nr.KeyupLog()
        self.log.roll()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def add(self, keyed, audio, who="local"):
        self.log.note(keyed, audio, -20.0, who)
        for t in [t for t in __import__("threading").enumerate() if t.name == "keyup-add"]:
            t.join(5)

    def test_split(self):
        self.add(0.3, 0.1)
        self.add(2.0, 1.5)
        self.add(10.0, 0.1)
        self.add(3.0, 2.0)
        self.add(12.0, 8.0)
        self.assertEqual(self.log.excluded, {"kerchunk": 1, "short": 1, "noise": 1})
        self.assertEqual([r["keyed_secs"] for r in self.log.rows], [3.0, 12.0])

    def test_off_counts_nothing(self):
        self.cfg["keyups_track"] = False
        self.add(12.0, 8.0)
        self.add(0.3, 0.0)
        self.assertEqual(self.log.rows, [])
        self.assertEqual(sum(self.log.excluded.values()), 0)

    def test_blocks_are_five_minutes_by_mode_and_talkgroup(self):
        self.clock.at = datetime(2026, 12, 3, 10, 7, 0)
        self.add(10.0, 5.0)
        self.add(20.0, 5.0)
        self.clock.at = datetime(2026, 12, 3, 10, 7, 40)
        with mock.patch.object(nr, "keyup_where_now", return_value=("DMR", "91", "")):
            self.add(5.0, 3.0)
        blocks = nr.keyup_blocks(self.log.rows)
        self.assertEqual(sorted((b["start"], b["mode"], b["talkgroup"], b["keyups"]) for b in blocks),
                         [("10:05", "ASL", "2000", 2), ("10:05", "DMR", "91", 1)])
        self.assertEqual(blocks[0]["talk_secs"], 30.0)

    def test_midnight_saves_the_day_and_keeps_three(self):
        for day in (30, 1, 2):
            self.clock.at = datetime(2026, 11 if day == 30 else 12, day, 9, 0, 0)
            self.log.roll()
            self.add(8.0, 4.0)
        self.clock.at = datetime(2026, 12, 3, 0, 0, 5)
        self.log.roll()
        files = [f["name"] for f in nr.keyup_files()]
        self.assertEqual(files, ["20261202", "20261201", "20261130"])
        self.add(6.0, 3.0)
        self.clock.at = datetime(2026, 12, 4, 0, 0, 5)
        self.log.roll()
        self.assertEqual([f["name"] for f in nr.keyup_files()], ["20261203", "20261202", "20261201"])
        doc = self.log.document("20261203")
        self.assertEqual(doc["date"], "2026-12-03")
        self.assertEqual(doc["period_start"], "2026-12-03T00:00:00")
        self.assertEqual(doc["period_end"], "2026-12-03T23:59:59")
        self.assertFalse(doc["partial"])
        self.assertEqual(len(doc["keyups"]), 1)
        self.assertEqual(self.log.rows, [])

    def test_restart_keeps_the_day_and_a_missed_midnight_saves_it(self):
        self.add(8.0, 4.0)
        self.log.flush(True)
        again = nr.KeyupLog()
        again.load()
        self.assertEqual(len(again.rows), 1)
        self.clock.at = datetime(2026, 12, 5, 7, 0, 0)
        late = nr.KeyupLog()
        late.load()
        self.assertEqual(late.rows, [])
        self.assertEqual([f["name"] for f in nr.keyup_files()], ["20261203"])

    def test_today_document_and_names(self):
        self.add(8.0, 4.0)
        doc = self.log.document("today")
        self.assertTrue(doc["partial"])
        self.assertEqual(doc["format"], 1)
        self.assertEqual(doc["excluded"], {"kerchunk": 0, "short": 0, "noise": 0})
        for bad in ("../x", "2026120", "20261299", "20261203x", ""):
            self.assertIsNone(self.log.document(bad))
        json.dumps(doc)

    def test_reset_keeps_saved_days(self):
        self.add(8.0, 4.0)
        self.clock.at = datetime(2026, 12, 4, 1, 0, 0)
        self.log.roll()
        self.add(8.0, 4.0)
        self.log.reset()
        self.assertEqual(self.log.rows, [])
        self.assertEqual([f["name"] for f in nr.keyup_files()], ["20261203"])

    def test_bad_rows_in_the_journal_are_dropped(self):
        with open(nr.KEYUP_CURRENT_PATH, "w") as fh:
            json.dump({"day": "20261203", "excluded": {"kerchunk": 2},
                       "rows": [{"block": 999}, {"x": 1}, 5,
                                {"ts": "2026-12-03T01:00:00", "block": 12, "keyed_secs": 5, "audio_secs": 2, "peak": -9,
                                 "mode": "ASL", "talkgroup": "1", "who": "a b"}]}, fh)
        again = nr.KeyupLog()
        again.load()
        self.assertEqual(len(again.rows), 1)
        self.assertEqual(again.rows[0]["who"], "ab")
        self.assertEqual(again.excluded["kerchunk"], 2)


class KeyedWatchTests(unittest.TestCase):
    def test_audio_is_counted_only_while_keyed(self):
        w = nr.KeyedWatch()
        w.ok = True
        w.note_frame(-10.0)
        self.assertEqual(w.audio_frames, 0)
        with mock.patch.object(nr.KEYUPS, "note") as note:
            w.update(True, "local", 100.0)
            for _ in range(50):
                w.note_frame(-10.0)
            w.note_frame(-90.0)
            w.update(False, "local", 104.0)
        args = note.call_args[0]
        self.assertAlmostEqual(args[0], 4.0)
        self.assertAlmostEqual(args[1], 1.0)
        self.assertEqual(args[3], "local")

    def test_first_sample_of_a_session_is_not_counted(self):
        w = nr.KeyedWatch()
        w.fresh = True
        with mock.patch.object(nr.KEYUPS, "note") as note:
            w.update(True, "local", 1.0)
            w.update(False, "local", 9.0)
        note.assert_not_called()

    def test_tracking_keeps_the_watch_awake(self):
        w = nr.KeyedWatch()
        with mock.patch.object(nr, "_cfg_get", return_value=True):
            self.assertTrue(w._wanted(1e6))
        with mock.patch.object(nr, "_cfg_get", return_value=False):
            self.assertFalse(w._wanted(1e6))


class ConfigTests(unittest.TestCase):
    def test_default_off_and_a_bool(self):
        self.assertIs(nr.DEFAULT_CONFIG["keyups_track"], False)
        self.assertIs(nr._NORMALIZERS["keyups_track"]("true"), True)


class PageTests(unittest.TestCase):
    def test_card_and_routes(self):
        html = nr.render_page(False, False)
        html = html.decode() if isinstance(html, bytes) else html
        for needle in ("id=\"ku-graph\"", "id=\"ku-dl\"", "/api/keyups/file?name=", "'ku'"):
            self.assertIn(needle, html)
        self.assertIn("/api/keyups/reset", nr._POST_ACTIONS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
