import glob
import importlib.util
import os
import re
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NR_FILE = sorted(glob.glob(os.path.join(ROOT, "noderecorder_v*.py")),
                 key=lambda f: [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]])[-1]
WORK = tempfile.mkdtemp(prefix="nr_return_")
os.environ["NODERECORDER_CONFIG_DIR"] = os.path.join(WORK, "conf")
os.environ["NODERECORDER_RPT_CONF"] = os.path.join(WORK, "rpt.conf")
os.makedirs(os.environ["NODERECORDER_CONFIG_DIR"], exist_ok=True)
with open(os.environ["NODERECORDER_RPT_CONF"], "w") as fh:
    fh.write("[general]\n")

spec = importlib.util.spec_from_file_location("noderecorder_return_under_test", NR_FILE)
nr = importlib.util.module_from_spec(spec)
sys.modules["noderecorder_return_under_test"] = nr
spec.loader.exec_module(nr)

RET = {"mode": "ASL", "num": "1999"}


def mk_entry(**extra):
    raw = {"id": "r1", "name": "net", "days": [0, 1, 2, 3, 4, 5, 6], "start": "20:00", "end": "21:00",
           "target": {"mode": "ASL", "num": "2000"}, "format": "pcm", "kind": "regular", "date": "", "enabled": True}
    raw.update(extra)
    return nr.schedule_norm_entry(raw, check_target=False)


class Acts:
    def __init__(self, fail_return=False, alive=True):
        self.calls = []
        self.fail_return = fail_return
        self.alive = alive

    def connect(self, entry):
        self.calls.append(("connect", entry["target"]["num"]))
        if self.fail_return and entry["target"]["num"] == RET["num"]:
            return False, "no answer", None
        return True, "", None

    def link_alive(self, entry):
        return self.alive

    def healthy(self, entry):
        return True, ""

    def start(self, entry, window):
        self.calls.append(("start",))
        return True, "", "f.wav"

    def stop(self):
        self.calls.append(("stop",))
        return True, "", None

    def disconnect(self, entry):
        self.calls.append(("disconnect",))
        return True, "", None


def run(entry, acts, abort=None):
    clock = [0.0]
    states = []

    def sleep(sec):
        clock[0] += max(sec, 1.0)

    res = nr.run_sequence(entry, acts, 5.0, abort or threading.Event(), lambda s, file=None: states.append(s),
                          lambda: clock[0], sleep)
    return res, states


class Norm(unittest.TestCase):
    def test_old_entry_has_no_return_target(self):
        self.assertNotIn("return_target", mk_entry())

    def test_return_target_is_kept(self):
        self.assertEqual(mk_entry(return_target=RET)["return_target"], RET)

    def test_same_as_target_or_empty_is_dropped(self):
        self.assertNotIn("return_target", mk_entry(return_target={"mode": "ASL", "num": "2000"}))
        self.assertNotIn("return_target", mk_entry(return_target={}))
        self.assertNotIn("return_target", mk_entry(return_target={"mode": "ASL", "num": ""}))
        self.assertNotIn("return_target", mk_entry(return_target="x"))

    def test_unknown_keys_are_cut(self):
        e = mk_entry(return_target=dict(RET, evil="x"))
        self.assertEqual(e["return_target"], RET)

    def test_renorm_is_stable(self):
        e = mk_entry(return_target=RET)
        self.assertEqual(nr.schedule_norm_entry(e, check_target=False), e)


class Sequence(unittest.TestCase):
    def test_return_linked_after_disconnect(self):
        acts = Acts()
        res, states = run(mk_entry(return_target=RET), acts)
        self.assertEqual(res["result"], "ok")
        self.assertEqual(acts.calls[-2:], [("disconnect",), ("connect", "1999")])
        self.assertIn("returned to ASL 1999", res["detail"])
        self.assertEqual(states[-1], "returning")
        self.assertEqual([s["step"] for s in res["steps"]][-2:], ["disconnect", "return"])

    def test_link_only_window_returns_too(self):
        acts = Acts()
        res, _ = run(mk_entry(return_target=RET, record=False), acts)
        self.assertNotIn(("start",), acts.calls)
        self.assertEqual(acts.calls[-1], ("connect", "1999"))
        self.assertIn("linked, not recorded", res["detail"])
        self.assertIn("returned to", res["detail"])

    def test_no_return_target_changes_nothing(self):
        acts = Acts()
        res, states = run(mk_entry(), acts)
        self.assertEqual(acts.calls[-1], ("disconnect",))
        self.assertNotIn("returning", states)
        self.assertEqual(res["result"], "ok")

    def test_failed_return_keeps_the_result(self):
        res, _ = run(mk_entry(return_target=RET), Acts(fail_return=True))
        self.assertEqual(res["result"], "ok")
        self.assertIn("return link failed: no answer", res["detail"])

    def test_skipped_when_stopped(self):
        abort = threading.Event()
        abort.set()
        acts = Acts()
        res, _ = run(mk_entry(return_target=RET), acts, abort)
        self.assertEqual(res["result"], "aborted")
        self.assertNotIn(("connect", "1999"), acts.calls)

    def test_skipped_when_the_link_was_lost(self):
        acts = Acts(alive=False)
        res = nr.run_sequence(mk_entry(return_target=RET), acts, 60.0, threading.Event(), lambda s, file=None: None,
                                 *self._clock())
        self.assertEqual(res["result"], "link_lost")
        self.assertNotIn(("connect", "1999"), acts.calls)

    def _clock(self):
        clock = [0.0]

        def sleep(sec):
            clock[0] += max(sec, 1.0)
        return (lambda: clock[0], sleep)


class PageSource(unittest.TestCase):
    def test_page_has_the_return_row(self):
        with open(NR_FILE, encoding="utf-8") as fh:
            src = fh.read()
        for needle in ("id=\"sc-rmode\"", "return_target: schedReturnValue()", "schedReturnSet(e.return_target)", "returning: 'Linking the return node...'"):
            self.assertIn(needle, src)


if __name__ == "__main__":
    unittest.main()
