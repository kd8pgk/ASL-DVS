import glob
import gzip
import hashlib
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
WORK = tempfile.mkdtemp(prefix="instmon_dl_")
for key, sub in (("INSTMON_CONFIG_DIR", "config"), ("INSTMON_LIBRARY_DIR", "library"), ("INSTMON_SUITELOG", "run/suitelog.jsonl"),
                 ("INSTMON_SUITELOG_FLAG", "run/suitelog.on")):
    os.environ[key] = os.path.join(WORK, sub)
os.environ["INSTMON_RECORDER_STATUS_URL"] = "http://127.0.0.1:9/x"


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("instmon_dl_under_test", newest("instmon_v[0-9]*.py"))
im = importlib.util.module_from_spec(spec)
sys.modules["instmon_dl_under_test"] = im
spec.loader.exec_module(im)

URL = "https://raw.githubusercontent.com/kd8pgk/ASL-DVS/main/tool.py"


class Resp:
    def __init__(self, body, code=200, headers=None, drop_after=None):
        self.body = body
        self.code = code
        self.headers = headers or {}
        self.pos = 0
        self.drop_after = drop_after

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def geturl(self):
        return URL

    def getcode(self):
        return self.code

    def read(self, n=-1):
        if self.drop_after is not None and self.pos >= self.drop_after:
            return b""
        end = len(self.body) if n < 0 else self.pos + n
        if self.drop_after is not None:
            end = min(end, self.drop_after)
        out = self.body[self.pos:end]
        self.pos += len(out)
        return out


class Net:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, url, headers, ctx=None, timeout=None):
        self.requests.append({k.lower(): v for k, v in headers.items()})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def fetch(net, limit=10 * 1024 * 1024, head=None):
    with mock.patch.object(im, "_gh_open", net), mock.patch.object(im.time, "sleep", lambda s: None):
        return im._gh_fetch_https(URL, limit, head=head)


SOURCE = ("#!/usr/bin/env python3\nVERSION = \"1.2.3\"\n" + "x = 1\n" * 4000).encode()


class Gzip(unittest.TestCase):
    def test_asks_for_gzip_and_decodes(self):
        packed = gzip.compress(SOURCE)
        net = Net(Resp(packed, headers={"Content-Encoding": "gzip", "Content-Length": str(len(packed))}))
        self.assertEqual(fetch(net), SOURCE)
        self.assertEqual(net.requests[0]["accept-encoding"], "gzip")
        self.assertLess(len(packed), len(SOURCE) // 5)

    def test_plain_reply_still_works(self):
        net = Net(Resp(SOURCE, headers={"Content-Length": str(len(SOURCE))}))
        self.assertEqual(fetch(net), SOURCE)

    def test_unknown_encoding_refused(self):
        net = Net(Resp(b"abc", headers={"Content-Encoding": "br"}))
        with self.assertRaises(im.GhRejected) as cm:
            fetch(net)
        self.assertIn("unsupported encoding", str(cm.exception))

    def test_decompressed_size_is_limited(self):
        packed = gzip.compress(b"\0" * 5_000_000)
        net = Net(Resp(packed, headers={"Content-Encoding": "gzip", "Content-Length": str(len(packed))}))
        with self.assertRaises(im.GhRejected) as cm:
            fetch(net, limit=1_000_000)
        self.assertIn("larger than", str(cm.exception))

    def test_damaged_gzip_refused(self):
        packed = bytearray(gzip.compress(SOURCE))
        packed[len(packed) // 2] ^= 0xFF
        net = Net(Resp(bytes(packed), headers={"Content-Encoding": "gzip", "Content-Length": str(len(packed))}))
        with self.assertRaises(im.GhRejected):
            fetch(net)

    def test_truncated_gzip_refused(self):
        packed = gzip.compress(SOURCE)[:-40]
        net = Net(Resp(packed, headers={"Content-Encoding": "gzip", "Content-Length": str(len(packed))}))
        with self.assertRaises(im.GhRejected):
            fetch(net)


class Resume(unittest.TestCase):
    def test_resumes_inside_the_compressed_stream(self):
        packed = gzip.compress(SOURCE)
        cut = len(packed) // 2
        net = Net(Resp(packed, headers={"Content-Encoding": "gzip", "Content-Length": str(len(packed))}, drop_after=cut),
                  Resp(packed[cut:], code=206, headers={"Content-Encoding": "gzip", "Content-Length": str(len(packed) - cut)}))
        self.assertEqual(fetch(net), SOURCE)
        self.assertEqual(net.requests[1]["range"], f"bytes={cut}-")

    def test_resume_that_returns_garbage_starts_over(self):
        packed = gzip.compress(SOURCE)
        cut = len(packed) // 2
        bad = b"\x00" * (len(packed) - cut)
        net = Net(Resp(packed, headers={"Content-Encoding": "gzip", "Content-Length": str(len(packed))}, drop_after=cut),
                  Resp(bad, code=206, headers={"Content-Encoding": "gzip", "Content-Length": str(len(bad))}),
                  Resp(packed, headers={"Content-Encoding": "gzip", "Content-Length": str(len(packed))}))
        self.assertEqual(fetch(net), SOURCE)
        self.assertNotIn("range", net.requests[2])

    def test_encoding_change_on_resume_starts_over(self):
        packed = gzip.compress(SOURCE)
        cut = len(packed) // 2
        net = Net(Resp(packed, headers={"Content-Encoding": "gzip", "Content-Length": str(len(packed))}, drop_after=cut),
                  Resp(SOURCE[cut:], code=206, headers={"Content-Length": str(len(SOURCE) - cut)}),
                  Resp(SOURCE, headers={"Content-Length": str(len(SOURCE))}))
        self.assertEqual(fetch(net), SOURCE)


class Head(unittest.TestCase):
    def test_header_peek_asks_for_a_range_without_gzip(self):
        net = Net(Resp(SOURCE[:im.GITHUB_HEAD_BYTES], code=206, headers={"Content-Length": "im.GITHUB_HEAD_BYTES"}))
        data = fetch(net, head=im.GITHUB_HEAD_BYTES)
        self.assertEqual(data, SOURCE[:im.GITHUB_HEAD_BYTES])
        self.assertEqual(net.requests[0]["range"], "bytes=0-4095")
        self.assertEqual(net.requests[0]["accept-encoding"], "identity")

    def test_peek_stops_early_when_range_is_ignored(self):
        big = SOURCE * 40
        resp = Resp(big, headers={"Content-Length": str(len(big))})
        data = fetch(Net(resp), head=im.GITHUB_HEAD_BYTES)
        self.assertEqual(data, big[:im.GITHUB_HEAD_BYTES])
        self.assertLess(resp.pos, 40000)

    def test_version_read_uses_the_peek(self):
        seen = {}

        def impl(url, limit, head=None):
            seen["head"] = head
            return SOURCE[:head] if head else SOURCE

        cand = {"name": "tool.py", "blob": im._git_blob_id(SOURCE), "category": "termon", "glob": "termon_v*.py"}
        with mock.patch.object(im, "_gh_fetch_impl", impl), mock.patch.dict(im._gh_version_cache, clear=True):
            self.assertEqual(im._gh_version_of(cand, []), "1.2.3")
        self.assertEqual(seen["head"], im.GITHUB_HEAD_BYTES)

    def test_every_tool_names_its_version_in_the_first_16k(self):
        for path in glob.glob(os.path.join(ROOT, "*.py")) + glob.glob(os.path.join(ROOT, "*.sh")):
            with open(path, "rb") as fh:
                raw = fh.read()
            whole = im._scan_header_text(raw.decode("utf-8"))[0]
            part = im._scan_header_text(raw[:im.GITHUB_HEAD_BYTES].decode("utf-8", "ignore"))[0]
            self.assertEqual(whole, part, os.path.basename(path))


class Stalls(unittest.TestCase):
    def cand(self, name, data):
        return {"name": name, "blob": im._git_blob_id(data), "category": "termon", "glob": "termon_v*.py", "size": len(data)}

    def test_version_far_down_the_file_escalates(self):
        filler = b"# pad\n" * 1500
        data = b"#!/usr/bin/env python3\n" + filler + b'VERSION = "4.5.6"\n' + b"x = 1\n" * 100
        calls = []

        def impl(url, limit, head=None):
            calls.append(head)
            return data[:head] if head else data

        with mock.patch.object(im, "_gh_fetch_impl", impl), mock.patch.dict(im._gh_version_cache, clear=True):
            self.assertEqual(im._gh_version_of(self.cand("t.py", data), []), "4.5.6")
        self.assertEqual(calls, [4096, 65536][:len(calls)])
        self.assertGreater(len(calls), 1)

    def test_timeouts_grow_with_each_try(self):
        seen = []

        def once(url, headers, ctx, deadline, shown, max_bytes, chunks, total, enc=None):
            seen.append(enc["timeout"])
            raise im.socket.timeout()

        with mock.patch.object(im, "_gh_fetch_once", once), mock.patch.object(im.time, "sleep", lambda s: None):
            with self.assertRaises(im.GhRejected) as cm:
                im._gh_fetch_https(URL, 1000, head=100)
        self.assertEqual(seen, [30, 60, 90])
        self.assertIn("90s", str(cm.exception))

    def collect(self, outcomes):
        cands = [{"name": f"t{i}.py", "blob": str(i) * 40, "category": "termon", "glob": "termon_v*.py", "size": 5}
                 for i in range(len(outcomes))]

        def version_of(cand, local):
            out = outcomes[int(cand["blob"][0])]
            if isinstance(out, Exception):
                raise out
            return out

        with mock.patch.object(im, "_gh_fetch_impl", lambda url, limit, head=None: b"[]"), \
                mock.patch.object(im, "_gh_parse_listing", lambda raw: (cands, 0)), \
                mock.patch.object(im, "channel_get", lambda: "testing"), \
                mock.patch.object(im, "_gh_version_of", version_of), \
                mock.patch.object(im, "_gh_version_known", lambda c, l: True), \
                mock.patch.object(im, "_gh_local_files", lambda cat, g: []), \
                mock.patch.object(im, "_gh_compare", lambda e: e), \
                mock.patch.object(im, "log_event", lambda m, level="info": None):
            return im._gh_collect_full()

    def test_two_stalled_files_are_skipped_not_fatal(self):
        stall = im.GhRejected("GitHub did not answer within 90s (tried 3 times)")
        entries, skipped, listed = self.collect(["1.0.0", stall, "1.0.1", stall, "1.0.2"])
        self.assertEqual(skipped, 2)
        self.assertEqual(len(listed), 5)

    def test_three_stalled_files_in_a_row_stop_the_check(self):
        stall = im.GhRejected("GitHub did not answer within 90s (tried 3 times)")
        with self.assertRaises(im.GhRejected):
            self.collect(["1.0.0", stall, stall, stall, "1.0.2"])

    def test_a_success_resets_the_stall_count(self):
        stall = im.GhRejected("GitHub stopped sending t.py -- nothing arrived for 90s (tried 3 times)")
        entries, skipped, listed = self.collect([stall, stall, "1.0.0", stall, stall, "1.0.1"])
        self.assertEqual(skipped, 4)

    def test_offline_stops_at_once(self):
        gone = im.GhRejected("cannot reach GitHub -- is this node online? (x) (tried 3 times)")
        with self.assertRaises(im.GhRejected):
            self.collect([gone, "1.0.0"])

    def test_check_timer_waits_while_files_keep_arriving(self):
        started = []

        class T:
            def __init__(self, delay, fn, args=()):
                started.append(delay)
                self.daemon = False

            def start(self):
                pass

        now = 1000.0
        with im._gh_lock:
            im._gh_state.update(phase="checking", gen=77, started_at=now - 500, progress_at=now - 20, entries=[])
        with mock.patch.object(im.threading, "Timer", T), mock.patch.object(im.time, "monotonic", lambda: now):
            im._gh_check_timeout(77)
        self.assertEqual(im._gh_state["phase"], "checking")
        self.assertEqual(len(started), 1)
        with im._gh_lock:
            im._gh_state.update(progress_at=now - 400)
        with mock.patch.object(im.threading, "Timer", T), mock.patch.object(im.time, "monotonic", lambda: now), \
                mock.patch.object(im, "_gh_event", lambda m, l: None):
            im._gh_check_timeout(77)
        self.assertEqual(im._gh_state["phase"], "error")
        with im._gh_lock:
            im._gh_state.update(phase="idle", error=None)


class ManualsOnly(unittest.TestCase):
    def listing(self, names):
        import json
        return json.dumps([{"type": "file", "name": n, "sha": "a" * 40, "size": 1000} for n in names]).encode()

    def test_only_manuals_and_guides_are_listed(self):
        names = ["ASL-DVS_User_Manual.pdf", "ASL-DVS_44helper_Manual.pdf", "ASL-DVS_Node_Talker_Manual.pdf",
                 "ASL-DVS_Full_Build_Install_Manual.pdf", "ASL-DVS_Pi02w_Install_Manual.pdf",
                 "ASL-DVS_Pi02w_Phone_Dialplan_Guide.pdf", "ASL-DVS_Idealized_Node_Configuration.pdf",
                 "Node_Controller_Security_Hardening.pdf", "Node_Controller_instmon_1_GitHub_Updates.pdf",
                 "Node_Controller_Code_Summary_CSS.pdf", "notes.txt"]
        got = [c["name"] for c in im._docs_parse_listing(self.listing(names))]
        self.assertEqual(got, names[:6])

    def test_the_real_docs_folder_gives_seven(self):
        names = sorted(n for n in os.listdir(os.path.join(ROOT, "docs")) if n.endswith(".pdf"))
        got = [c["name"] for c in im._docs_parse_listing(self.listing(names))]
        self.assertEqual(len(got), 7, got)
        self.assertTrue(all(n.startswith("ASL-DVS_") for n in got))

    def test_files_already_on_the_node_stay_listed(self):
        self.assertTrue(im._DOCS_NAME_RE.match("Node_Controller_Security_Hardening.pdf"))


class Slow(unittest.TestCase):
    def setUp(self):
        self.addCleanup(im._gh_rate.update, bps=im._gh_rate["bps"])
        im._gh_rate["bps"] = None
        os.environ.pop("INSTMON_SLOW_LINK", None)
        self.addCleanup(os.environ.pop, "INSTMON_SLOW_LINK", None)

    def test_unknown_rate_is_not_slow(self):
        self.assertFalse(im.gh_link_slow())

    def test_measured_rate_decides(self):
        im._gh_rate_note(10_000, 5.0)
        self.assertTrue(im.gh_link_slow())
        im._gh_rate["bps"] = None
        im._gh_rate_note(1_000_000, 2.0)
        self.assertFalse(im.gh_link_slow())

    def test_tiny_transfers_are_not_counted(self):
        im._gh_rate_note(100, 5.0)
        self.assertIsNone(im._gh_rate["bps"])

    def test_environment_forces_the_answer(self):
        os.environ["INSTMON_SLOW_LINK"] = "on"
        self.assertTrue(im.gh_link_slow())
        os.environ["INSTMON_SLOW_LINK"] = "off"
        im._gh_rate["bps"] = 10.0
        self.assertFalse(im.gh_link_slow())

    def test_a_crawling_download_gives_up(self):
        clock = {"t": 1000.0}

        class Crawl(Resp):
            def read(self, n=-1):
                clock["t"] += 10.0
                out = b"x" * 100
                self.pos += 100
                return out if self.pos < 10_000_000 else b""

        net = Net(Crawl(b"", headers={"Content-Length": "9000000"}))
        with mock.patch.object(im.time, "monotonic", lambda: clock["t"]), \
                mock.patch.object(im, "GITHUB_MAX_DOWNLOAD_SLOW_SEC", 10 ** 9):
            with self.assertRaises(im.GhRejected) as cm:
                fetch(net)
        self.assertIn("too slow", str(cm.exception))

    def test_a_slow_but_steady_download_is_allowed_past_the_old_cap(self):
        data = b"y" * 20000
        clock = {"t": 0.0}

        class Steady(Resp):
            def read(self, n=-1):
                clock["t"] += 20.0
                return super().read(min(n, 2000) if n > 0 else 2000)

        net = Net(Steady(data, headers={"Content-Length": str(len(data))}))
        with mock.patch.object(im.time, "monotonic", lambda: clock["t"]), \
                mock.patch.object(im, "GITHUB_MAX_DOWNLOAD_SEC", 60), \
                mock.patch.object(im, "GITHUB_MIN_BPS", 50):
            self.assertEqual(fetch(net), data)


class MissingTools(unittest.TestCase):
    def test_slow_link_limits_missing_tool_downloads(self):
        os.environ["INSTMON_SLOW_LINK"] = "on"
        self.addCleanup(os.environ.pop, "INSTMON_SLOW_LINK", None)
        self.assertEqual(im.SLOW_FETCH_MISSING_MAX, 2)
        events = []
        with mock.patch.object(im, "log_event", lambda m, level="info": events.append(m)), \
                mock.patch.object(im, "recorder_busy", lambda: None), \
                mock.patch.object(im, "FETCH_MISSING_MAX", 8):
            im._gh_fetch_missing([])
        self.assertTrue(any("slow" in e and "at most 2" in e for e in events))

    def test_manual_first_fetch_stops_on_a_slow_link(self):
        os.environ["INSTMON_SLOW_LINK"] = "on"
        self.addCleanup(os.environ.pop, "INSTMON_SLOW_LINK", None)
        listing = [{"name": "a.pdf", "blob": "0" * 40, "size": 10}]
        said = []
        with mock.patch.object(im, "_gh_fetch_impl", lambda url, limit, head=None: b"[]"), \
                mock.patch.object(im, "_docs_parse_listing", lambda raw: listing), \
                mock.patch.object(im, "DOCS_DIR", os.path.join(WORK, "docs")), \
                mock.patch.object(im, "_docs_mark_fetched", lambda: None), \
                mock.patch.object(im, "_docs_mark_deleted", lambda remove=None: None):
            got, same, failed = im._docs_fetch(lambda m, level: said.append(m), auto=True)
        self.assertEqual((got, failed), ([], []))
        self.assertTrue(any("slow" in m for m in said))



class Dialup(unittest.TestCase):
    def setUp(self):
        im._gh_conn_pool().clear()
        if os.path.isdir(im.PARTIAL_DIR):
            for name in os.listdir(im.PARTIAL_DIR):
                os.unlink(os.path.join(im.PARTIAL_DIR, name))

    def test_a_dropped_download_resumes_where_it_stopped(self):
        full = SOURCE
        first = Resp(full, headers={"Content-Length": str(len(full)), "ETag": "\"abc\""}, drop_after=3000)
        rest = Resp(full[3000:], code=206, headers={"Content-Length": str(len(full) - 3000), "ETag": "\"abc\""})
        net = Net(first, rest)
        self.assertEqual(fetch(net), full)
        self.assertEqual(net.requests[1]["range"], "bytes=3000-")
        self.assertEqual(net.requests[1]["if-range"], "\"abc\"")
        self.assertFalse(os.path.exists(im._gh_part_key(URL)[0]))

    def test_a_restart_resumes_from_the_partial_on_disk(self):
        full = SOURCE
        im._gh_part_drop(URL)
        im._gh_part_meta(URL, "", "\"abc\"")
        im._gh_part_append(URL, full[:5000])
        net = Net(Resp(full[5000:], code=206, headers={"Content-Length": str(len(full) - 5000), "ETag": "\"abc\""}))
        self.assertEqual(fetch(net), full)
        self.assertEqual(net.requests[0]["range"], "bytes=5000-")
        self.assertFalse(os.path.exists(im._gh_part_key(URL)[0]))

    def test_a_changed_file_is_not_spliced_onto_the_old_partial(self):
        full = SOURCE
        im._gh_part_drop(URL)
        im._gh_part_meta(URL, "", "\"old\"")
        im._gh_part_append(URL, b"stale bytes" * 100)
        net = Net(Resp(full, headers={"Content-Length": str(len(full))}))
        self.assertEqual(fetch(net), full)
        self.assertEqual(net.requests[0]["if-range"], "\"old\"")

    def test_old_partials_are_pruned(self):
        im._gh_part_drop(URL)
        im._gh_part_meta(URL, "", "")
        im._gh_part_append(URL, b"x" * 100)
        part = im._gh_part_key(URL)[0]
        old = os.path.getmtime(part) - im.PARTIAL_KEEP_SEC - 10
        os.utime(part, (old, old))
        im._gh_part_prune()
        self.assertFalse(os.path.exists(part))

    def test_one_connection_serves_several_files(self):
        made = []

        class Http:
            def __init__(self):
                self.status, self.reason = 200, "OK"
                self.headers, self.will_close, self._pos = {"Content-Length": "3"}, False, 0

            def read(self, n=-1):
                out = b"abc"[self._pos:] if n < 0 else b"abc"[self._pos:self._pos + n]
                self._pos += len(out)
                return out

            def isclosed(self):
                return self._pos >= 3

        class Conn:
            def __init__(self, host, timeout=None, context=None):
                made.append(host)
                self.sock = None
                self.timeout = timeout

            def request(self, method, path, headers=None):
                pass

            def getresponse(self):
                return Http()

            def close(self):
                pass

        im._gh_conn_pool().clear()
        with mock.patch.object(im.http.client, "HTTPSConnection", Conn):
            for _ in range(3):
                with im._gh_open(URL, {}, None, 5) as reply:
                    self.assertEqual(reply.read(), b"abc")
        self.assertEqual(len(made), 1)

    def test_no_version_in_the_first_64k_means_no_whole_file_download(self):
        data = b"#!/usr/bin/env python3\n" + b"x = 1\n" * 20000 + b'VERSION = "9.9.9"\n'
        calls = []

        def impl(url, limit, head=None):
            calls.append(head)
            return data[:head] if head else data

        with mock.patch.object(im, "_gh_fetch_impl", impl), mock.patch.dict(im._gh_version_cache, clear=True):
            cand = {"name": "t.py", "blob": im._git_blob_id(data), "category": "termon", "glob": "termon_v*.py"}
            with self.assertRaises(im.GhRejected):
                im._gh_version_of(cand, [])
        self.assertEqual(calls, [4096, 65536])

    def test_versions_survive_a_restart(self):
        data = b'VERSION = "7.7.7"\n' + b"x = 1\n" * 10
        cand = {"name": "t.py", "blob": im._git_blob_id(data), "category": "termon", "glob": "termon_v*.py"}
        with mock.patch.object(im, "_gh_fetch_impl", lambda url, limit, head=None: data[:head] if head else data), \
                mock.patch.dict(im._gh_version_cache, clear=True):
            self.assertEqual(im._gh_version_of(cand, []), "7.7.7")
        with mock.patch.dict(im._gh_version_cache, clear=True), \
                mock.patch.object(im, "_gh_fetch_impl", side_effect=AssertionError("no download expected")):
            im._gh_versions_state["loaded"] = False
            self.assertEqual(im._gh_version_of(cand, []), "7.7.7")

    def test_the_check_limit_grows_with_the_number_of_files(self):
        with mock.patch.object(im, "_gh_last_cands", [1] * 18):
            self.assertEqual(im._gh_check_cap(), im.GH_CHECK_MAX_SEC + 120 * 18)
        with mock.patch.object(im, "_gh_last_cands", [1] * 500):
            self.assertEqual(im._gh_check_cap(), 7200)

    def test_time_left_shows_only_once_the_speed_is_steady(self):
        steady = {"name": "x.py", "phase": "downloading", "done": 500, "total": 1000, "speed": 100.0,
                  "steady": True, "line": "", "error": ""}
        self.assertIn("about 5 s left", im._xfer_bar_html(steady))
        steady["steady"] = False
        self.assertNotIn("left", im._xfer_bar_html(steady))

    def test_manuals_in_the_background_leave_the_install_phase_alone(self):
        with mock.patch.object(im, "skip_manuals_get", return_value={"on": False}), \
                mock.patch.object(im, "_docs_claim", return_value=True), \
                mock.patch.object(im, "_docs_fetch_bg", return_value=([], 0, [])), \
                mock.patch.object(im, "_fu_set") as fu_set:
            im._fu_manuals([], background=True)
        for call in fu_set.call_args_list:
            self.assertNotIn("phase", call.kwargs)
            self.assertNotIn("current", call.kwargs)

    def test_joining_the_manuals_keeps_their_skips(self):
        class Done:
            def join(self):
                pass

        with mock.patch.object(im, "_fu_set") as fu_set, \
                mock.patch.dict(im._fu_state, {"skipped": [{"name": "a", "note": "b"}]}):
            im._fu_bg["thread"] = Done()
            im._fu_bg["skipped"] = [{"name": "Manuals", "note": "not checked"}]
            im._fu_manuals_join()
        skipped = fu_set.call_args.kwargs["skipped"]
        self.assertEqual([s["name"] for s in skipped], ["a", "Manuals"])


def release(tag, name, data, **more):
    return {"tag_name": tag, "draft": False, "prerelease": True,
            "assets": [{"name": name, "size": len(data), "digest": "sha256:" + hashlib.sha256(data).hexdigest()}], **more}


def apk(version):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        zf.writestr("AndroidManifest.xml", "io.github.kd8pgk.nodetalker " + version)
        zf.writestr("classes.dex", "x" * 5000)
    return out.getvalue()


class AppCheckGitHub(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=WORK)
        self.old, self.new = apk("0.17.12"), apk("0.17.20")
        with open(os.path.join(self.dir, "NodeTalker-0.17.12.apk"), "wb") as fh:
            fh.write(self.old)
        self.pages = [[release("android-v0.17.20", "NodeTalker-0.17.20.apk", self.new),
                       release("android-v0.17.19", "NodeTalker-0.17.19.apk", self.old)]]
        self.asked, self.during, self.body = [], [], self.new
        for p in (mock.patch.object(im, "APP_DIR", self.dir), mock.patch.object(im, "_gh_fetch_impl", self.fetch),
                  mock.patch.object(im, "_APP_FETCHED_PATH", os.path.join(self.dir, "fetched"))):
            p.start()
            self.addCleanup(p.stop)
        im._app_state.update(phase="idle", error=None, msg="", checked_at=None, latest=None, getting=None)

    def fetch(self, url, max_bytes, head=None):
        self.asked.append(url)
        if "/releases?" in url:
            self.during.append(self.card())
            m = re.search(r"[?&]page=(\d+)", url)
            n = int(m.group(1)) if m else 1
            return json.dumps(self.pages[n - 1] if n <= len(self.pages) else []).encode()
        im._xfer_begin("app", im._xfer_local.name, "downloading")
        im._xfer_bytes(len(self.body) // 2, len(self.body))
        self.during.append(self.card())
        im._xfer_finish("app", True)
        return self.body

    def card(self):
        return im.render_app_card_html(im.app_status())

    def check(self):
        seq = im._gh_state["event_seq"]
        self.assertTrue(im._app_claim())
        rel = im._app_fetch_bg(True)
        self.assertEqual(im._gh_state["event_seq"], seq + 1)
        return rel

    def test_a_newer_version_is_downloaded_into_the_library(self):
        self.assertIsNotNone(self.check())
        self.assertEqual([f["name"] for f in im.app_list()], ["NodeTalker-0.17.20.apk"])
        with open(im.app_path("NodeTalker-0.17.20.apk"), "rb") as fh:
            self.assertEqual(fh.read(), self.new)
        self.assertIn("Version 0.17.20 is in the library", im._gh_state["event_msg"])
        self.assertIn("name=NodeTalker-0.17.20.apk", self.card())

    def test_the_card_says_checking_then_downloading(self):
        self.check()
        self.assertIn("CHECKING GITHUB", self.during[0])
        self.assertNotIn("xfer-bar", self.during[0])
        self.assertIn("GETTING 0.17.20", self.during[1])
        self.assertRegex(self.during[1], r'style="width:(49|50)%"')
        self.assertIn("Downloading v0.17.20", self.during[1])
        self.assertIn("Download APK gives version 0.17.12", self.during[1])
        self.assertNotIn("xfer-bar", self.card())

    def test_nothing_is_downloaded_when_it_is_the_newest(self):
        self.pages = [[release("android-v0.17.12", "NodeTalker-0.17.12.apk", self.old)]]
        self.check()
        self.assertEqual(len(self.asked), 1)
        self.assertIn("already in the library", im._gh_state["event_msg"])

    def test_it_looks_past_other_apps_releases(self):
        other = [release(f"nullreader-v0.{n}.0", "x.AppImage", b"x") for n in range(15)]
        self.pages = [other, other] + self.pages
        self.check()
        self.assertEqual([f["version"] for f in im.app_list()], ["0.17.20"])
        self.asked.clear()
        self.pages = [other]
        self.assertIsNone(self.check())
        self.assertEqual(len(self.asked), 2)
        self.pages = [other] * 50
        self.asked.clear()
        self.assertIsNone(self.check())
        self.assertEqual(len(self.asked), im.APP_LIST_PAGES)

    def test_a_bad_download_keeps_the_old_file_and_says_so(self):
        self.body = b"y" * len(self.new)
        self.assertIsNone(self.check())
        self.assertEqual([f["version"] for f in im.app_list()], ["0.17.12"])
        self.assertIn("checksum", im._gh_state["event_msg"])
        self.assertIn("Last fetch failed", self.card())
        self.assertIsNone(im._app_state["getting"])


if __name__ == "__main__":
    unittest.main()
