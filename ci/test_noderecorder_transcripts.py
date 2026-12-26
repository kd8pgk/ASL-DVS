import glob
import importlib.util
import json
import os
import re
import stat
import sys
import tempfile
import threading
import unittest
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="nr_trans_")
os.environ["NODERECORDER_CONFIG_DIR"] = os.path.join(WORK, "conf")
os.environ["NODERECORDER_WHISPER_DIR"] = os.path.join(WORK, "whisper")
os.makedirs(os.environ["NODERECORDER_CONFIG_DIR"], exist_ok=True)


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("nr_trans_under_test", newest("noderecorder_v[0-9]*.py"))
nr = importlib.util.module_from_spec(spec)
sys.modules["nr_trans_under_test"] = nr
spec.loader.exec_module(nr)

SAMPLE = ("Victor. Les, well, so good to hear from you. Your temperature sounds good, but that Claude watch "
          "doesn't sound like any good at all. Some parts of Florida have had a lot of rain.")
SAMPLE_CLEAN = ("Victor. Les, well, so good to hear from you. Your temperature sounds good, but that flood watch [?] "
                "doesn't sound good at all. Some parts of Florida have had a lot of rain.")


class Mock:
    replies = []
    seen = []


class MockHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _reply(self):
        n = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(n) if n else b""
        Mock.seen.append({"path": self.path, "method": self.command, "headers": dict(self.headers),
                          "body": json.loads(body) if body else None})
        code, obj = Mock.replies.pop(0) if Mock.replies else (500, {"error": {"message": "no reply queued"}})
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_POST = _reply
    do_GET = _reply


def answer(res, stop="end_turn"):
    return 200, {"type": "message", "stop_reason": stop, "content": [
        {"type": "thinking", "thinking": ""}, {"type": "text", "text": json.dumps(res)}]}


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), MockHandler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}/v1/messages"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        Mock.replies, Mock.seen = [], []
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = dict(nr.DEFAULT_CONFIG, node="652703")
        self.patches = [mock.patch.object(nr, "CLAUDE_URL", self.url),
                        mock.patch.object(nr, "CLAUDE_RETRY_SEC", (0, 0)),
                        mock.patch.object(nr, "_cfg_get", side_effect=lambda k: self.cfg[k])]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()


class CallsignTests(unittest.TestCase):
    def test_phonetics(self):
        self.assertEqual(nr.calls_spoken("This is kilo delta eight papa golf kilo, over."), ["KD8PGK"])
        self.assertEqual(nr.calls_spoken("W 1 A W for the net"), ["W1AW"])
        self.assertEqual(nr.calls_spoken("kilo delta 8 papa golf kilo and november nine x-ray yankee zulu"),
                         ["KD8PGK", "N9XYZ"])

    def test_no_false_calls(self):
        self.assertEqual(nr.calls_spoken(SAMPLE), [])
        self.assertEqual(nr.calls_spoken("I have a radio and I am on one two three"), [])
        self.assertEqual(nr.calls_spoken("kilo delta eight papa golf kilo, W 1 A W. Over"), ["KD8PGK", "W1AW"])

    def test_written(self):
        self.assertEqual(nr.calls_in_text("KD8PGK checks in, W1AW too, MP3 and B12 are not calls; VE3ABC"),
                         ["KD8PGK", "W1AW", "VE3ABC"])


class SegmentTests(unittest.TestCase):
    def test_turns(self):
        doc = {"transcription": [
            {"offsets": {"from": 0, "to": 2000}, "text": " Victor."},
            {"offsets": {"from": 2500, "to": 6000}, "text": " Les, well, so good to hear from you."},
            {"offsets": {"from": 6000, "to": 6500}, "text": " Les, well, so good to hear from you."},
            {"offsets": {"from": 7000, "to": 9000}, "text": " [BLANK_AUDIO]"},
            {"offsets": {"from": 20000, "to": 23000}, "text": " This is net control."},
            {"offsets": "bad", "text": "x"}]}
        segs = nr.whisper_segments(doc)
        self.assertEqual(len(segs), 3)
        turns = nr.segments_to_turns(segs)
        self.assertEqual([t["ms"] for t in turns], [0, 20000])
        self.assertEqual(turns[0]["text"], "Victor. Les, well, so good to hear from you.")


def pdf_check(test, data):
    test.assertTrue(data.startswith(b"%PDF-1.4"))
    test.assertTrue(data.rstrip().endswith(b"%%EOF"))
    start = int(re.search(rb"startxref\n(\d+)", data).group(1))
    test.assertEqual(data[start:start + 4], b"xref")
    rows = re.findall(rb"(\d{10}) 00000 n ", data[start:])
    for i, off in enumerate(rows, 1):
        test.assertTrue(data[int(off):].startswith(b"%d 0 obj" % i))
    text = b""
    for m in re.finditer(rb"stream\n(.*?)\nendstream", data, re.S):
        text += zlib.decompress(m.group(1))
    return text


class PdfTests(unittest.TestCase):
    def test_structure_and_pages(self):
        turns = [{"ms": i * 15000, "speaker": "KD8PGK" if i % 3 == 0 else "", "text": SAMPLE + " (paren) back\\slash ’"}
                 for i in range(120)]
        data = nr.transcript_pdf("Transcript: Net - 2026-12-14 19:00", ["Recording: x.mp3", "Node 652703"],
                                 [{"call": "KD8PGK", "first": 0, "n": 2, "at": [0, 45000]}],
                                 "The net talked about rain in Florida.", turns, "A machine transcript.")
        text = pdf_check(self, data)
        count = int(re.search(rb"/Count (\d+)", data).group(1))
        self.assertGreater(count, 3)
        self.assertEqual(count, len(re.findall(rb"/Type /Page /Parent", data)))
        self.assertIn(b"\\(paren\\)", text)
        self.assertIn(b"back\\\\slash", text)
        self.assertIn(b"Callsigns heard \\(1\\)", text)
        self.assertIn(b"KD8PGK     00:00:00    2x  00:00:00, 00:00:45", text)
        self.assertIn(b"page 1 of %d" % count, text)
        try:
            import pypdf
        except ImportError:
            return
        import io
        r = pypdf.PdfReader(io.BytesIO(data))
        self.assertEqual(len(r.pages), count)
        self.assertIn("KD8PGK", r.pages[0].extract_text())

    def test_empty(self):
        text = pdf_check(self, nr.transcript_pdf("T", [], [], "", [], "note"))
        self.assertIn(b"No speech was recognised.", text)
        self.assertIn(b"None recognised.", text)

    def test_callsigns_only(self):
        text = pdf_check(self, nr.transcript_pdf("Callsigns: Net", ["Node 1"], [{"call": "W1AW", "first": 61000, "n": 1, "at": [61000]}],
                                                 "", None, "note"))
        self.assertIn(b"W1AW", text)
        self.assertIn(b"00:01:01", text)
        self.assertNotIn(b"Transcript", text)
        self.assertNotIn(b"Summary", text)

    def test_calls_heard(self):
        turns = [{"ms": 0, "text": "W1AW here, KD8PGK go ahead"}, {"ms": 5000, "text": "nothing"},
                 {"ms": 9000, "text": "kd8pgk back to you, XKD8PGKX is not it"}]
        spoken = ["", "this is whiskey one alpha whiskey", ""]
        h = nr.calls_heard(turns, spoken, ["KD8PGK", "W1AW", "N8ABC"])
        self.assertEqual([(x["call"], x["first"], x["n"]) for x in h],
                         [("KD8PGK", 0, 2), ("W1AW", 0, 2), ("N8ABC", None, 0)])
        self.assertEqual(h[0]["at"], [0, 9000])
        self.assertEqual(h[1]["at"], [0, 5000])


class ClaudeTests(Base):
    def test_sample_cleanup(self):
        turns = [{"ms": 0, "text": SAMPLE}, {"ms": 30000, "text": "This is kilo delta eight papa golf kilo, over."}]
        Mock.replies = [answer({"turns": [{"id": 0, "speaker": "", "text": SAMPLE_CLEAN},
                                          {"id": 1, "speaker": "KD8PGK", "text": "This is KD8PGK, over."}],
                                "callsigns": ["kd8pgk", "W9ZZZ", "not a call"], "summary": "Weather on the net."})]
        cleaned, calls, summary, errors = nr.claude_clean(turns, "Net", "sk-ant-test-key-0123456789", "claude-opus-5-5", True)
        self.assertEqual(errors, [])
        self.assertEqual(cleaned[0]["text"], SAMPLE_CLEAN)
        self.assertIn("flood watch [?]", cleaned[0]["text"])
        self.assertEqual(cleaned[1]["speaker"], "KD8PGK")
        self.assertEqual(calls, ["KD8PGK"])
        self.assertEqual(summary, "Weather on the net.")
        req = Mock.seen[0]
        h = {k.lower(): v for k, v in req["headers"].items()}
        self.assertEqual(h["x-api-key"], "sk-ant-test-key-0123456789")
        self.assertEqual(h["anthropic-version"], "2026-10-21")
        self.assertEqual(h["anthropic-beta"], "server-side-fallback-2026-07-01")
        body = req["body"]
        self.assertEqual(body["model"], "claude-opus-5-5")
        self.assertEqual(body["fallbacks"], "default")
        self.assertEqual(body["output_config"]["effort"], "low")
        self.assertEqual(body["output_config"]["format"]["type"], "json_schema")
        self.assertNotIn("thinking", body)
        self.assertNotIn("temperature", body)
        self.assertIn("[0] [00:00:00] Victor.", body["messages"][0]["content"])
        self.assertIn("[?]", body["system"])
        self.assertIn("two to four", body["system"])

    def test_haiku_has_no_fallback(self):
        Mock.replies = [answer({"turns": [], "callsigns": [], "summary": ""})]
        nr.claude_clean([{"ms": 0, "text": "hello"}], "Net", "sk-ant-test-key-0123456789", "claude-haiku-5-5", False)
        h = {k.lower(): v for k, v in Mock.seen[0]["headers"].items()}
        self.assertNotIn("anthropic-beta", h)
        self.assertNotIn("fallbacks", Mock.seen[0]["body"])
        self.assertIn("return an empty string", Mock.seen[0]["body"]["system"])

    def test_bad_lines_keep_raw(self):
        turns = [{"ms": 0, "text": "short"}, {"ms": 5000, "text": "second"}]
        Mock.replies = [answer({"turns": [{"id": 0, "speaker": "", "text": "x" * 500}, {"id": 7, "speaker": "", "text": "y"}],
                                "callsigns": [], "summary": ""})]
        cleaned, _c, _s, _e = nr.claude_clean(turns, "Net", "sk-ant-test-key-0123456789", "claude-opus-5-5", True)
        self.assertEqual([c["text"] for c in cleaned], ["short", "second"])
        self.assertFalse(any(c["fixed"] for c in cleaned))

    def test_refusal_and_errors(self):
        Mock.replies = [answer({}, stop="refusal")]
        cleaned, _c, _s, errors = nr.claude_clean([{"ms": 0, "text": "a b"}], "Net", "sk-ant-test-key-0123456789",
                                                  "claude-opus-5-5", True)
        self.assertEqual(cleaned[0]["text"], "a b")
        self.assertIn("declined", errors[0])
        Mock.replies = [(401, {"error": {"message": "invalid x-api-key"}})]
        _cl, _c, _s, errors = nr.claude_clean([{"ms": 0, "text": "a b"}], "Net", "sk-ant-test-key-0123456789",
                                              "claude-opus-5-5", True)
        self.assertIn("did not accept the API key", errors[0])
        self.assertEqual(Mock.replies, [])

    def test_retry_then_ok(self):
        Mock.replies = [(529, {"error": {"message": "overloaded"}}),
                        answer({"turns": [{"id": 0, "speaker": "", "text": "Hello."}], "callsigns": [], "summary": ""})]
        cleaned, _c, _s, errors = nr.claude_clean([{"ms": 0, "text": "hello"}], "Net", "sk-ant-test-key-0123456789",
                                                  "claude-opus-5-5", True)
        self.assertEqual(errors, [])
        self.assertEqual(cleaned[0]["text"], "Hello.")

    def test_chunks(self):
        turns = [{"ms": i * 1000, "text": "w" * 900} for i in range(40)]
        chunks = nr._clean_chunks(turns)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(sum(len(c) for c in chunks), 40)
        self.assertTrue(all(sum(len(x) + 1 for x in c) <= nr.CLAUDE_CHUNK_CHARS + 1000 for c in chunks))

    def test_key_store(self):
        path = os.path.join(self.tmp.name, "anthropic.key")
        with mock.patch.object(nr, "CLAUDE_KEY_PATH", path):
            self.assertFalse(nr.claude_key_set({"key": "hello"})["ok"])
            self.assertFalse(nr.claude_key_set({"key": "sk-ant-bad key with spaces 12345"})["ok"])
            res = nr.claude_key_set({"key": "sk-ant-api03-abcdefghijklmnop_QRST-uv"})
            self.assertTrue(res["ok"])
            self.assertNotIn("abcdefghijklmnop", json.dumps(res))
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            self.assertEqual(nr.claude_key_get(), "sk-ant-api03-abcdefghijklmnop_QRST-uv")
            Mock.replies = [(200, {"id": "claude-opus-5-5", "type": "model"})]
            self.assertTrue(nr.claude_test()["ok"])
            self.assertEqual(Mock.seen[-1]["method"], "GET")
            self.assertTrue(Mock.seen[-1]["path"].endswith("/v1/models/claude-opus-5-5"))
            self.assertTrue(nr.claude_key_set({"key": ""})["ok"])
            self.assertFalse(os.path.exists(path))
            self.assertEqual(nr.claude_key_get(), "")

    def test_no_credit(self):
        Mock.replies = [(400, {"type": "error", "error": {"type": "invalid_request_error",
                         "message": "Your credit balance is too low to access the Anthropic API. "
                                    "Please go to Plans & Billing to upgrade or purchase credits."}})]
        cleaned, _c, _s, errors = nr.claude_clean([{"ms": 0, "text": "a b"}], "Net", "sk-ant-test-key-0123456789",
                                                  "claude-opus-5-5", True)
        self.assertEqual(cleaned[0]["text"], "a b")
        self.assertIn("no credit yet", errors[0])
        self.assertEqual(Mock.replies, [])
        self.assertEqual(len(Mock.seen), 1)

    def test_key_test_says_credit_not_checked(self):
        path = os.path.join(self.tmp.name, "anthropic.key")
        with mock.patch.object(nr, "CLAUDE_KEY_PATH", path):
            nr.claude_key_set({"key": "sk-ant-api03-abcdefghijklmnop_QRST-uv"})
            Mock.replies = [(200, {"id": "claude-opus-5-5", "type": "model"})]
            res = nr.claude_test()
            self.assertTrue(res["ok"])
            self.assertIn("free", res["message"])
            Mock.replies = [(401, {"error": {"message": "invalid x-api-key"}})]
            res = nr.claude_test()
            self.assertFalse(res["ok"])
            self.assertIn("did not accept", res["error"])
            self.assertIsNone(Mock.seen[-1]["body"])

    def test_key_not_in_config(self):
        self.assertFalse(any("api" in k or "anthropic" in k or k.endswith("_key") for k in nr.DEFAULT_CONFIG))


FAKE_WHISPER = r'''#!/usr/bin/env python3
import json, sys
a = sys.argv
out = a[a.index("-of") + 1]
src = a[a.index("-f") + 1]
assert open(src, "rb").read(4) == b"RIFF"
sys.stderr.write("whisper_print_progress_callback: progress =  50%\n")
segs = [(0, 9000, " Victor. Les, well, so good to hear from you. Your temperature sounds good, but that Claude watch doesn't sound like any good at all."),
        (9200, 12000, " Some parts of Florida have had a lot of rain."),
        (30000, 34000, " This is kilo delta eight papa golf kilo, over."),
        (40000, 41000, " [BLANK_AUDIO]")]
doc = {"transcription": [{"offsets": {"from": f, "to": t}, "text": x} for f, t, x in segs]}
open(out + ".json", "w").write(json.dumps(doc))
'''


class PipelineTests(Base):
    def setUp(self):
        super().setUp()
        t = self.tmp.name
        self.lib = os.path.join(t, "media")
        self.rec = os.path.join(self.lib, nr.RECORD_SUBDIR)
        os.makedirs(self.rec)
        self.stem = "20261214-190000_Wednesday_Net"
        with open(os.path.join(self.rec, self.stem + ".wav"), "wb") as fh:
            fh.write(nr.wav_header("pcm", 1600, 800) + b"\0" * 1600)
        os.makedirs(os.path.join(nr.WHISPER_DIR, "models"), exist_ok=True)
        with open(nr.WHISPER_BIN, "w") as fh:
            fh.write(FAKE_WHISPER)
        os.chmod(nr.WHISPER_BIN, 0o755)
        with open(nr.whisper_model_path("base.en"), "wb") as fh:
            fh.write(b"model")
        pick = {"path": self.rec, "pibrary_root": self.lib, "recorder_path": "", "ok": True}
        self.patches += [mock.patch.object(nr, "storage_pick", return_value=pick),
                         mock.patch.object(nr, "TRANSCRIBE_WORK", os.path.join(t, "work")),
                         mock.patch.object(nr, "TRANSCRIPT_INDEX", os.path.join(t, "transcripts.json")),
                         mock.patch.object(nr, "CALLSIGN_LOG", os.path.join(t, "callsigns.json")),
                         mock.patch.object(nr, "CLAUDE_KEY_PATH", os.path.join(t, "anthropic.key")),
                         mock.patch.object(nr, "TRANSCRIPTS", nr.TranscriptLog()),
                         mock.patch.object(nr, "CALLSIGNS", nr.CallsignLog())]
        for p in self.patches[3:]:
            p.start()

    def run_one(self):
        ok, msg = nr.transcribe_one(self.stem)
        self.assertTrue(ok, msg)
        path = os.path.join(self.lib, "pdf", "Transcripts", self.stem + ".pdf")
        self.assertTrue(os.path.isfile(path))
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o644)
        return path

    def test_raw_only(self):
        path = self.run_one()
        text = pdf_check(self, open(path, "rb").read())
        self.assertIn(b"Callsigns: Wednesday Net", text)
        self.assertIn(b"KD8PGK     00:00:30    1x", text)
        self.assertNotIn(b"Claude watch", text)
        self.assertNotIn(b"Transcript", text)
        e = nr.TRANSCRIPTS.get(self.stem)
        self.assertEqual(e["heard"], [{"call": "KD8PGK", "first": 30000, "n": 1}])
        self.assertEqual(nr.transcripts_view()["items"][0]["heard"], [{"call": "KD8PGK", "at": "00:00:30", "n": 1}])
        self.cfg["transcribe_full"] = True
        path = self.run_one()
        text = pdf_check(self, open(path, "rb").read())
        self.assertIn(b"Claude watch", text)
        self.assertIn(b"Speech-to-text only", text)
        self.assertIn(b"KD8PGK", text)
        e = nr.TRANSCRIPTS.get(self.stem)
        self.assertEqual(e["status"], "done")
        self.assertFalse(e["cleaned"])
        self.assertEqual(e["calls"], ["KD8PGK"])
        self.assertEqual(Mock.seen, [])
        self.assertEqual(nr.transcript_pdf_file(self.stem)[:5], b"%PDF-")
        self.assertIsNone(nr.transcript_pdf_file("../etc/passwd"))

    def test_with_claude(self):
        self.cfg["transcribe_full"] = True
        nr.claude_key_set({"key": "sk-ant-api03-abcdefghijklmnop_QRST-uv"})
        Mock.replies = [answer({"turns": [
            {"id": 0, "speaker": "", "text": SAMPLE_CLEAN},
            {"id": 1, "speaker": "KD8PGK", "text": "This is KD8PGK, over."}],
            "callsigns": ["KD8PGK"], "summary": "Stations talked about rain and a flood watch in Florida."})]
        path = self.run_one()
        text = pdf_check(self, open(path, "rb").read())
        self.assertIn(b"flood watch [?]", text)
        self.assertIn(b"KD8PGK: This is KD8PGK, over.", text)
        self.assertIn(b"Cleaned up by Claude Opus 5.5", text)
        self.assertIn(b"Summary", text)
        self.assertIn(b"Node 652703", text)
        e = nr.TRANSCRIPTS.get(self.stem)
        self.assertTrue(e["cleaned"])
        calls = nr.CALLSIGNS.view()
        self.assertEqual([c["call"] for c in calls], ["KD8PGK"])
        self.assertEqual(calls[0]["last"], "2026-12-14 19:00")
        self.run_one()
        self.assertEqual(nr.CALLSIGNS.view()[0]["count"], 1)
        self.assertIn(b"KD8PGK,2026-12-14 19:00,2026-12-14 19:00,1", nr.CALLSIGNS.csv())
        v = nr.transcripts_view()
        self.assertEqual(v["items"][0]["status"], "done")
        self.assertTrue(v["items"][0]["pdf"])
        self.assertTrue(v["claude"]["key"])
        self.assertNotIn("abcdefghijklmnop", json.dumps(v))
        self.assertEqual(v["items"][0]["heard"][0], {"call": "KD8PGK", "at": "00:00:30", "n": 1})

    def test_text_and_ai(self):
        self.assertIsNone(nr.transcript_text_file(self.stem))
        self.run_one()
        data = nr.transcript_text_file(self.stem).decode()
        self.assertTrue(data.startswith("Wednesday Net"))
        self.assertIn("Callsigns: KD8PGK", data)
        self.assertIn("[00:00:00] Victor. Les", data)
        self.assertIsNone(nr.transcript_text_file("../" + self.stem))
        v = nr.transcripts_view()
        self.assertTrue(v["items"][0]["text"])
        self.assertEqual(v["ai_url"], "https://claude.ai/new")
        for good in ("https://chatgpt.com/", "https://gemini.google.com/app", "http://192.168.1.5:3000/chat"):
            self.assertEqual(nr._norm_ai_url(good), good)
        for bad in ("javascript:alert(1)", "https://x\"><script>", "file:///etc/passwd", "https://a b.com", "", "https://localhost/"):
            with self.assertRaises(ValueError):
                nr._norm_ai_url(bad)

    def test_apt(self):
        self.assertFalse(nr.tr_apt_install({"pkg": "nano"})["ok"])
        self.assertEqual([a["id"] for a in nr.transcripts_view()["apt"]], ["build", "opus"])
        ran = []

        def job(cmd, line, status, *a, **k):
            ran.append(cmd)
            line("Setting up opus-tools")
            return 0
        with mock.patch.object(nr.os, "geteuid", return_value=0), \
                mock.patch.object(nr, "tr_apt_ready", side_effect=[False, True]), \
                mock.patch.object(nr, "stream_job", side_effect=job), \
                mock.patch.object(nr.threading, "Thread", side_effect=lambda target, args, **k: mock.Mock(start=lambda: target(*args))):
            self.assertTrue(nr.tr_apt_install({"pkg": "opus"})["ok"])
        self.assertIn("apt-get -o APT::Status-Fd=1 install -y --no-install-recommends -o DPkg::Lock::Timeout=120 opus-tools", ran[0][2])
        self.assertFalse(nr._wh_job["running"])
        self.assertEqual(nr._wh_job["rc"], 0)
        self.assertIn("opusdec installed.", list(nr._wh_job["lines"]))

    def test_missing_engine(self):
        os.remove(nr.whisper_model_path("base.en"))
        ok, msg = nr.transcribe_one(self.stem)
        self.assertFalse(ok)
        self.assertIn("not downloaded", msg)
        self.assertFalse(nr.transcribe_start({"stem": self.stem})["ok"])
        self.assertFalse(nr.transcribe_start({"stem": "../x"})["ok"])

    def test_queue(self):
        done = threading.Event()
        real = nr.transcribe_one

        def one(stem):
            try:
                return real(stem)
            finally:
                done.set()

        with mock.patch.object(nr, "transcribe_one", side_effect=one):
            self.assertTrue(nr.transcribe_start({"stem": self.stem})["ok"])
            self.assertTrue(done.wait(30))
        for _ in range(100):
            if nr.TRANSCRIPTS.get(self.stem).get("status") == "done":
                break
            threading.Event().wait(0.05)
        self.assertEqual(nr.TRANSCRIPTS.get(self.stem)["status"], "done")

    def test_pdf_dir_custom_folder(self):
        pick = {"path": "/mnt/usb/recs", "pibrary_root": "", "recorder_path": "/mnt/usb/recs"}
        with mock.patch.object(nr, "storage_pick", return_value=pick):
            self.assertEqual(nr.transcript_pdf_dir(), "/mnt/usb/recs/transcripts")
        pick = {"path": "/srv/x/audio/recordings", "pibrary_root": "/srv/x", "recorder_path": ""}
        with mock.patch.object(nr, "storage_pick", return_value=pick):
            self.assertEqual(nr.transcript_pdf_dir(), "/srv/x/pdf/Transcripts")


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
    def test_page_has_parts(self):
        page = nr.render_page(False, False)
        page = page.decode() if isinstance(page, bytes) else page
        for part in ('id="tr-ai"', 'id="trs-ai"', "/api/transcripts/text", 'id="cd-trans"', 'id="cd-calls"', 'id="cd-trs"', 'id="cs-find"', "/api/transcripts/pdf"):
            self.assertIn(part, page)
        self.assertNotIn("nav-trans", page)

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


class WhisperInstall(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.wd = os.path.join(self.tmp.name, "data", "whisper")
        self.old = os.path.join(self.tmp.name, "lib", "whisper")
        for name, val in (("WHISPER_DIR", self.wd), ("WHISPER_OLD_DIR", self.old),
                          ("WHISPER_BIN", os.path.join(self.wd, "whisper-cli")),
                          ("WHISPER_LOCK", os.path.join(self.tmp.name, "data", "whisper-install.lock"))):
            p = mock.patch.object(nr, name, val)
            p.start()
            self.addCleanup(p.stop)

    def test_kept_out_of_the_install_folder(self):
        src = open(newest("noderecorder_v[0-9]*.py"), encoding="utf-8").read()
        self.assertIn('os.path.join(DATA_DIR, "whisper")', src)
        self.assertTrue(nr.WHISPER_OLD_DIR.endswith("whisper"))

    def test_move_old(self):
        os.makedirs(os.path.join(self.old, "models"))
        open(os.path.join(self.old, "whisper-cli"), "w").close()
        env = {k: v for k, v in os.environ.items() if k != "NODERECORDER_WHISPER_DIR"}
        with mock.patch.dict(os.environ, env, clear=True):
            nr.whisper_move_old()
        self.assertTrue(os.path.isfile(os.path.join(self.wd, "whisper-cli")))
        self.assertTrue(os.path.islink(self.old))
        with mock.patch.dict(os.environ, env, clear=True):
            nr.whisper_move_old()
        self.assertTrue(os.path.isfile(os.path.join(self.wd, "whisper-cli")))

    def test_move_skipped_with_env(self):
        os.makedirs(self.old)
        nr.whisper_move_old()
        self.assertFalse(os.path.islink(self.old))
        self.assertFalse(os.path.exists(self.wd))

    def test_lock(self):
        a, busy = nr._wh_lock_take()
        self.assertIsNotNone(a)
        self.assertEqual(busy, "")
        b, busy = nr._wh_lock_take()
        self.assertIsNone(b)
        self.assertIn("Another", busy)
        a.close()
        c, busy = nr._wh_lock_take()
        self.assertIsNotNone(c)
        c.close()

    def _fake_build(self):
        os.makedirs(self.wd, exist_ok=True)
        with open(nr.WHISPER_BIN, "w") as fh:
            fh.write("#!/bin/sh\n")
        os.chmod(nr.WHISPER_BIN, 0o755)
        nr._wh_line("whisper-cli is built.")
        return 0

    def _fake_fetch(self, model):
        os.makedirs(os.path.dirname(nr.whisper_model_path(model)), exist_ok=True)
        open(nr.whisper_model_path(model), "wb").close()
        return True

    def test_cli(self):
        import io
        from contextlib import redirect_stdout
        out = io.StringIO()
        with mock.patch.object(nr.os, "geteuid", return_value=0), \
                mock.patch.object(nr, "_wh_build", side_effect=self._fake_build) as build, \
                mock.patch.object(nr, "_wh_fetch_model", side_effect=self._fake_fetch) as fetch, \
                mock.patch.object(nr.shutil, "which", return_value=None), redirect_stdout(out):
            self.assertEqual(nr.install_whisper_cli("medium"), 2)
            self.assertEqual(nr.install_whisper_cli("tiny.en"), 0)
            self.assertEqual(build.call_count, 1)
            fetch.assert_called_once_with("tiny.en")
            self.assertEqual(nr._cfg_get("transcribe_model"), "tiny.en")
            self.assertEqual(nr.install_whisper_cli("tiny.en"), 0)
            self.assertEqual(build.call_count, 1)
            lock, _b = nr._wh_lock_take()
            self.assertEqual(nr.install_whisper_cli("base.en"), 1)
            lock.close()
        text = out.getvalue()
        self.assertIn("whisper-cli is built.", text)
        self.assertIn("The speech engine is ready.", text)
        self.assertIn("already installed", text)
        self.assertIn("Another speech engine install", text)
        self.assertFalse(nr._wh_job["running"])
        nr._wh_job["echo"] = False
        nr._config["transcribe_model"] = "base.en"
        with mock.patch.object(nr.os, "geteuid", return_value=1000), redirect_stdout(io.StringIO()):
            self.assertEqual(nr.install_whisper_cli(""), 1)

    def test_page_install_refused_while_cli_runs(self):
        lock, _b = nr._wh_lock_take()
        try:
            with mock.patch.object(nr.os, "geteuid", return_value=0), mock.patch.object(nr.shutil, "which", return_value=None):
                res = nr.whisper_install({"model": "tiny.en"})
        finally:
            lock.close()
        self.assertFalse(res["ok"])
        self.assertIn("Another", res["error"])
        self.assertFalse(nr._wh_job["running"])

    def test_argument(self):
        src = open(newest("noderecorder_v[0-9]*.py"), encoding="utf-8").read()
        self.assertIn('"--install-whisper"', src)
        import subprocess
        r = subprocess.run([sys.executable, newest("noderecorder_v[0-9]*.py"), "--help"], capture_output=True, text=True,
                           env=dict(os.environ), timeout=60)
        self.assertIn("--install-whisper", r.stdout)


class ResetInstall(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.src = os.path.join(self.tmp.name, "src")
        for name, val in (("WHISPER_DIR", os.path.join(self.tmp.name, "whisper")), ("WHISPER_SRC", self.src),
                          ("WHISPER_LOCK", os.path.join(self.tmp.name, "lock")), ("log_event", lambda *a: None)):
            p = unittest.mock.patch.object(nr, name, val)
            p.start()
            self.addCleanup(p.stop)
        self.model = nr.whisper_model_path("base.en")
        os.makedirs(os.path.dirname(self.model))
        os.makedirs(os.path.join(self.src, "build"))
        for path in (self.model, nr.whisper_model_path("tiny.en") + ".part"):
            with open(path, "w") as fh:
                fh.write("x")
        self.addCleanup(nr._wh_job.update, running=False, rc=None)
        self.addCleanup(nr._enc_job.update, running=False, rc=None)

    def test_speech_engine(self):
        nr._wh_job.update(running=True, rc=None)
        self.assertFalse(nr.whisper_reset()["ok"])
        self.assertFalse(nr.transcripts_view()["job"]["reset"])
        self.assertTrue(os.path.isdir(self.src))
        nr._wh_job.update(running=False, rc=1)
        nr._wh_job["lines"].append("The install did not finish (exit 1).")
        self.assertTrue(nr.transcripts_view()["job"]["reset"])
        held, _busy = nr._wh_lock_take()
        self.assertIn("Another speech engine install", nr.whisper_reset()["error"])
        held.close()
        self.assertTrue(nr.whisper_reset()["ok"])
        self.assertEqual((os.path.exists(self.src), os.listdir(os.path.dirname(self.model))), (False, ["ggml-base.en.bin"]))
        job = nr.transcripts_view()["job"]
        self.assertEqual((job["reset"], job["lines"], job["rc"]), (False, [], None))
        os.makedirs(self.src)
        self.assertTrue(nr.transcripts_view()["job"]["reset"])

    def test_encoder(self):
        nr._enc_job.update(running=True, rc=None)
        self.assertFalse(nr.encoder_reset()["ok"])
        nr._enc_job.update(running=False, rc=100)
        self.assertTrue(nr.encoder_view()["job"]["reset"])
        self.assertTrue(nr.encoder_reset()["ok"])
        self.assertFalse(nr.encoder_view()["job"]["reset"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
