import glob
import importlib.util
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="nr_zello_")
os.environ["NODERECORDER_CONFIG_DIR"] = os.path.join(WORK, "conf")
os.environ["NODERECORDER_RPT_CONF"] = os.path.join(WORK, "rpt.conf")
os.environ["NODERECORDER_ZELLO_OVERRIDE"] = os.path.join(WORK, "override.conf")
os.makedirs(os.environ["NODERECORDER_CONFIG_DIR"], exist_ok=True)
with open(os.environ["NODERECORDER_RPT_CONF"], "w") as fh:
    fh.write("[general]\n")


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("nr_zello_under_test", newest("noderecorder_v[0-9]*.py"))
nr = importlib.util.module_from_spec(spec)
sys.modules["nr_zello_under_test"] = nr
spec.loader.exec_module(nr)
with open(spec.origin, encoding="utf-8") as _fh:
    SRC = _fh.read()

BRIDGES = {"digital": "1999", "m17": "1998", "svx": "1900", "zello": "1918"}


class Links(unittest.TestCase):
    def test_live_link_reads_zello_and_the_channel(self):
        with mock.patch.object(nr, "bridge_nodes", lambda *a: BRIDGES), \
                mock.patch.object(nr, "zello_now", lambda: "Ham Radio · W1AW"):
            link = nr.live_link([{"node": "1918", "state": "ESTABLISHED"}], True, False, [])
        self.assertEqual((link["state"], link["mode"], link["label"]), ("connected", "ZELLO", "Ham Radio · W1AW"))

    def test_the_bridge_is_not_an_asl_station(self):
        with mock.patch.object(nr, "bridge_nodes", lambda *a: BRIDGES), \
                mock.patch.object(nr, "zello_now", lambda: "Ham Radio"), \
                mock.patch.object(nr, "astdb_name", lambda n: ""):
            link = nr.live_link([{"node": "1918", "state": "ESTABLISHED"}, {"node": "2000", "state": "ESTABLISHED"}],
                                True, False, [])
        self.assertEqual((link["mode"], link["label"], link["tag"]), ("ASL", "Node 2000", "ZELLO Ham Radio"))

    def test_a_scheduled_zello_entry_checks_the_bridge_node(self):
        with mock.patch.object(nr, "bridge_nodes", lambda *a: BRIDGES), \
                mock.patch.object(nr, "_connect_node", lambda: ("652701", "")), \
                mock.patch.object(nr, "nets_load", lambda: []):
            with mock.patch.object(nr, "rpt_links", lambda node, max_age=0: (True, [{"node": "1918"}])):
                self.assertTrue(nr._entry_linked({"mode": "ZELLO", "num": "Ham Radio"}))
            with mock.patch.object(nr, "rpt_links", lambda node, max_age=0: (True, [{"node": "1900"}])):
                self.assertFalse(nr._entry_linked({"mode": "ZELLO", "num": "Ham Radio"}))


class Modes(unittest.TestCase):
    def test_zello_is_offered(self):
        self.assertIn("ZELLO", nr.FAV_MODES)
        self.assertEqual(nr._tune_fav({"mode": "ZELLO", "num": "Ham Radio"})["num"], "Ham Radio")
        self.assertIn("ZELLO: {num: 'Channel'}", SRC)
        self.assertIn("'SVX', 'ZELLO'];", SRC)
        self.assertIn('.lk-badge[data-mode="ZELLO"]', SRC)

    def test_the_override_path_is_its_own(self):
        self.assertEqual(nr.ZELLO_OVERRIDE, os.environ["NODERECORDER_ZELLO_OVERRIDE"])


if __name__ == "__main__":
    unittest.main()
