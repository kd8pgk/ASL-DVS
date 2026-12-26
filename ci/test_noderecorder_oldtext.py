#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import contextlib
import glob
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="nr_oldtext_")
os.environ["NODERECORDER_CONFIG_DIR"] = os.path.join(WORK, "conf")
os.environ.pop("NODERECORDER_WHISPER_DIR", None)
os.makedirs(os.environ["NODERECORDER_CONFIG_DIR"], exist_ok=True)


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("nr_oldtext_under_test", newest("noderecorder_v[0-9]*.py"))
nr = importlib.util.module_from_spec(spec)
sys.modules["nr_oldtext_under_test"] = nr
spec.loader.exec_module(nr)

KEY = "sk-ant-" + "x" * 30


class OldText(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = tmp.name
        self.log = []
        for name, val in (("WHISPER_DIR", self.at("data/whisper")), ("WHISPER_SRC", self.at("src")), ("WHISPER_LOCK", self.at("data/lock")),
                          ("OLD_TEXT_DIR", self.at("data/transcripts")), ("OLD_TEXT_INDEX", self.at("data/transcripts.json")),
                          ("OLD_CALLS_PATH", self.at("data/callsigns.json")), ("OLD_KEY_PATH", self.at("conf/anthropic.key")),
                          ("PIPER_CONF", self.at("piper.conf")), ("log_event", lambda *a: self.log.append(a[0]))):
            p = mock.patch.object(nr, name, val)
            p.start()
            self.addCleanup(p.stop)

    def at(self, rel):
        return os.path.join(self.d, rel)

    def put(self, rel, data="x"):
        os.makedirs(os.path.dirname(self.at(rel)), exist_ok=True)
        with open(self.at(rel), "w", encoding="utf-8") as fh:
            fh.write(data)
        return self.at(rel)

    def fill(self):
        for rel in nr.WHISPER_FILES:
            self.put("data/whisper/" + rel, "e" * 1000)
        self.put("src/build/part", "s" * 500)
        self.put("data/lock", "")
        self.put("data/transcripts/20261201-200000_Net.txt", "Net - 2026-12-01 20:00\nCallsigns: KD8PGK\n")
        self.put("data/transcripts/20261201-200000_Net.in.wav", "w" * 10)
        self.put("data/transcripts.json", "{}")
        self.put("data/callsigns.json", json.dumps({"v": 1, "calls": {
            "KD8PGK": {"first": "2026-12-01 20:01", "last": "2026-12-01 20:01", "count": 1, "in": []},
            "N8FAL": {"first": "2026-11-01 20:01", "last": "2026-12-02 20:01", "count": 3, "in": []},
            "=cmd()": {"first": "", "last": "", "count": 1}}}))
        self.put("conf/anthropic.key", KEY)

    def parts(self):
        return {p["id"]: p for p in nr.old_view()["parts"]}

    def test_a_new_install_shows_nothing(self):
        self.assertEqual(nr.old_view(), {"ok": True, "parts": []})
        self.assertIsNone(nr.old_text_zip())
        self.put("data/lock", "")
        os.makedirs(self.at("data/whisper/models"))
        self.assertEqual(nr.old_view()["parts"], [])

    def test_lists_what_is_left(self):
        self.fill()
        p = self.parts()
        self.assertEqual(list(p), ["engine", "texts", "key"])
        self.assertEqual((p["engine"]["size"], p["engine"]["warn"]), (3500, False))
        self.assertIn("Transcripts: 1. Call signs: 2.", p["texts"]["note"])
        self.assertTrue(p["texts"]["download"])
        self.assertNotIn(KEY, json.dumps(p))

    def test_looking_deletes_nothing(self):
        self.fill()
        before = sorted(os.path.join(b, n) for b, _d, names in os.walk(self.d) for n in names)
        nr.old_view()
        nr.old_text_zip()
        self.assertEqual(sorted(os.path.join(b, n) for b, _d, names in os.walk(self.d) for n in names), before)

    def test_says_what_pi_piper_would_lose(self):
        self.fill()
        self.put("piper.conf", "[paths]\nworkdir = %s\n" % self.at("piper/input"))
        note = self.parts()["engine"]
        self.assertTrue(note["warn"])
        self.assertIn("of: whisper-cli, ggml-base.en.bin, ggml-tiny.en.bin.", note["note"])
        self.put("piper/speech/whisper/whisper-cli")
        self.put("piper/speech/whisper/models/ggml-tiny.en.bin")
        self.assertIn("of: ggml-base.en.bin.", self.parts()["engine"]["note"])
        self.put("piper/speech/whisper/models/ggml-base.en.bin")
        self.assertFalse(self.parts()["engine"]["warn"])
        with mock.patch.object(nr, "PIPER_WORKDIR", self.at("elsewhere/input")):
            self.put("piper.conf", "not a config file")
            self.assertEqual(len(nr.piper_lacks()), 3)

    def test_download(self):
        self.fill()
        os.symlink(self.at("conf/anthropic.key"), self.at("data/transcripts/key.txt"))
        z = zipfile.ZipFile(io.BytesIO(nr.old_text_zip()))
        self.assertEqual(sorted(z.namelist()), ["callsigns_heard.csv", "transcripts/20261201-200000_Net.txt"])
        self.assertEqual(z.read("callsigns_heard.csv").decode().splitlines(),
                         ["callsign,first_heard,last_heard,recordings", "N8FAL,2026-11-01 20:01,2026-12-02 20:01,3",
                          "KD8PGK,2026-12-01 20:01,2026-12-01 20:01,1"])
        for bad in ("not json", "[]", '{"calls": {"N8FAL": 1}}', '{"calls": {"N8FAL": {"count": "x"}}}'):
            self.put("data/callsigns.json", bad)
            self.assertEqual(nr.old_calls(), [])

    def test_remove_takes_only_what_was_asked(self):
        self.fill()
        rec = self.put("media/20261201-200000_Net.mp3")
        pdf = self.put("media/pdf/Transcripts/20261201-200000_Net.pdf")
        self.assertTrue(nr.old_remove({"what": "engine"})["ok"])
        self.assertEqual(list(self.parts()), ["texts", "key"])
        self.assertFalse(os.path.exists(self.at("src")))
        self.assertTrue(nr.old_remove({"what": "texts"})["ok"])
        self.assertEqual(list(self.parts()), ["key"])
        self.assertTrue(nr.old_remove({"what": "key"})["ok"])
        self.assertEqual(nr.old_view()["parts"], [])
        self.assertTrue(os.path.isfile(rec) and os.path.isfile(pdf))
        self.assertTrue(nr.old_remove({"what": "engine"})["ok"])
        self.assertEqual(len(self.log), 4)

    def test_remove_refuses_other_names(self):
        self.fill()
        for body in (None, {}, {"what": ""}, {"what": "../conf"}, {"what": ["engine"]}):
            self.assertFalse(nr.old_remove(body)["ok"])
        self.assertEqual(len(self.parts()), 3)

    def test_a_link_is_removed_but_not_followed(self):
        keep = self.put("other/file")
        os.makedirs(self.at("data"))
        os.symlink(self.at("other"), self.at("data/whisper"))
        self.assertEqual(self.parts()["engine"]["size"], os.lstat(self.at("data/whisper")).st_size)
        self.assertTrue(nr.old_remove({"what": "engine"})["ok"])
        self.assertFalse(os.path.lexists(self.at("data/whisper")))
        self.assertTrue(os.path.isfile(keep))

    def test_says_when_it_cannot_remove(self):
        self.fill()
        with mock.patch.object(nr.shutil, "rmtree", side_effect=PermissionError("no")):
            got = nr.old_remove({"what": "texts"})
        self.assertFalse(got["ok"])
        self.assertIn("Could not remove", got["error"])
        self.assertEqual(self.log, [])

    def test_engine_from_the_first_versions_moves_out_of_the_install_folder(self):
        with mock.patch.object(nr, "WHISPER_OLD_DIR", self.at("install/whisper")):
            self.put("install/whisper/whisper-cli")
            nr.whisper_move_old()
        self.assertTrue(os.path.isfile(self.at("data/whisper/whisper-cli")))


class NoTextWork(unittest.TestCase):
    def test_old_settings_are_ignored(self):
        with tempfile.TemporaryDirectory() as t:
            conf = os.path.join(t, "nr.conf")
            with open(conf, "w", encoding="utf-8") as fh:
                fh.write("[noderecorder]\nnode = 652703\ntranscribe_auto = True\ntranscribe_model = base.en\nclaude_model = x\nai_url = y\n")
            with mock.patch.object(nr, "CONFIG_PATH", conf), mock.patch.dict(nr._config), contextlib.redirect_stdout(io.StringIO()) as out:
                cfg = nr.load_config()
                self.assertEqual(cfg["node"], "652703")
                self.assertFalse([k for k in cfg if k.startswith(("transcribe", "claude", "ai_"))])
                self.assertTrue(nr.config_update({"record_kbps": 64, "transcribe_auto": True})["ok"])
                self.assertNotIn("bad", out.getvalue())
                self.assertEqual(nr.load_config()["record_kbps"], 64)

    def test_routes_and_page(self):
        self.assertFalse([p for p in nr._POST_ACTIONS if re.search("transcript|claude|callsigns", p)])
        self.assertIn("/api/oldtext/remove", nr._POST_ACTIONS)
        page = nr.render_page(False, False)
        page = page.decode() if isinstance(page, bytes) else page
        for gone in ("/api/transcripts", "/api/claude", "/api/callsigns", "cd-trans", "cd-calls", "cd-trs", "sk-ant"):
            self.assertNotIn(gone, page)
        folds = re.findall(r"'(\w+)'", re.search(r"const FOLDS = \[(.*?)\]", page).group(1))
        self.assertIn("old", folds)
        for name in folds:
            for part in ("cd-", "cb-"):
                self.assertIn(f'id="{part}{name}"', page)
        self.assertIn("Transcripts tab in Pi-Piper", page)


class PibraryConfTests(unittest.TestCase):
    def test_new_then_old_path(self):
        with tempfile.TemporaryDirectory() as t:
            new, old = os.path.join(t, "new.conf"), os.path.join(t, "old.conf")
            with open(old, "w") as fh:
                fh.write("[pibrary]\nlibrary_root = /old\n")
            with mock.patch.object(nr, "PIBRARY_CONF", new), mock.patch.object(nr, "PIBRARY_CONF_OLD", old):
                self.assertEqual(nr.pibrary_storage()["root"], "/old")
                with open(new, "w") as fh:
                    fh.write("[pibrary]\nlibrary_root = /new\n")
                self.assertEqual(nr.pibrary_storage()["root"], "/new")


class PageTests(unittest.TestCase):
    def test_popups_fit_smallest_window(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright is not installed")
        page_html = nr.render_page(False, False)
        page_html = page_html.decode() if isinstance(page_html, bytes) else page_html
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "p.html")
            with open(f, "w") as fh:
                fh.write(page_html)
            with sync_playwright() as p:
                b = p.chromium.launch()
                for w, h in ((320, 480), (360, 400)):
                    pg = b.new_page(viewport={"width": w, "height": h})
                    pg.route("**/api/**", lambda r: r.fulfill(status=200, content_type="application/json",
                                                              body='{"ok":false}'))
                    pg.goto("file://" + f)
                    box = pg.evaluate("""() => {
                      const steps = document.getElementById('setup-steps');
                      for (let i = 0; i < 30; i++) { const li = document.createElement('li'); li.textContent = 'step ' + i + ' of a long setup list'; steps.appendChild(li); }
                      const d = document.getElementById('setup-dlg'); d.showModal();
                      const r = d.getBoundingClientRect();
                      return {l: r.left, t: r.top, r: r.right, b: r.bottom, sh: d.scrollHeight, ch: d.clientHeight,
                              ov: getComputedStyle(d).overflowY};
                    }""")
                    self.assertGreaterEqual(box["l"], 8 - 0.5)
                    self.assertGreaterEqual(box["t"], 8 - 0.5)
                    self.assertLessEqual(box["r"], w - 8 + 0.5)
                    self.assertLessEqual(box["b"], h - 8 + 0.5)
                    self.assertEqual(box["ov"], "auto")
                    self.assertGreater(box["sh"], box["ch"])
                    pg.close()
                b.close()


class EncoderReset(unittest.TestCase):
    def test_encoder(self):
        self.addCleanup(nr._enc_job.update, running=False, rc=None)
        nr._enc_job.update(running=True, rc=None)
        self.assertFalse(nr.encoder_reset()["ok"])
        nr._enc_job.update(running=False, rc=100)
        self.assertTrue(nr.encoder_view()["job"]["reset"])
        self.assertTrue(nr.encoder_reset()["ok"])
        self.assertFalse(nr.encoder_view()["job"]["reset"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
