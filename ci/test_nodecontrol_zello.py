import glob
import importlib.util
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="nc_zello_")


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


nc = load("nc_zello_under_test", newest("nodecontrol_v[0-9]*.py"))


class Slot(unittest.TestCase):
    def setUp(self):
        self.saved = (list(nc._cfg.bridge_nodes), nc._detect_zello)

    def tearDown(self):
        nc._cfg.bridge_nodes, nc._detect_zello = self.saved

    def test_fifth_slot(self):
        self.assertEqual(nc.BRIDGE_SLOT_ZELLO, 4)
        self.assertEqual(nc.BRIDGE_SLOT_COUNT, 5)
        self.assertEqual(nc.BRIDGE_SLOT_LABELS[4], "Zello Bridge")
        self.assertEqual(len(nc.DEFAULT_BRIDGE_NODES), 5)

    def test_blank_slot_means_1918(self):
        nc._cfg.bridge_nodes = ["1999", "1917", "1001", "", ""]
        self.assertEqual(nc._slot_node(nc.BRIDGE_SLOT_ZELLO), "1918")
        nc._cfg.bridge_nodes[4] = "1925"
        self.assertEqual(nc._slot_node(nc.BRIDGE_SLOT_ZELLO), "1925")

    def test_1918_counts_as_a_bridge_only_when_the_bridge_is_installed(self):
        nc._cfg.bridge_nodes = ["1999", "1917", "1001", "", ""]
        nc._detect_zello = lambda: True
        self.assertIn("1918", nc._bridge_set())
        self.assertIn("1918", nc._phone_reserved_nodes())
        self.assertEqual(nc._bridge_slot_of("1918"), nc.BRIDGE_SLOT_ZELLO)
        nc._detect_zello = lambda: False
        self.assertNotIn("1918", nc._bridge_set())
        self.assertIsNone(nc._bridge_slot_of("1918"))

    def test_an_older_four_slot_list_is_padded(self):
        items, err = nc._validate_bridge_nodes(["1999", "1917", "1001", "1900"])
        self.assertIsNone(err)
        self.assertEqual(items, ["1999", "1917", "1001", "1900", ""])
        items, err = nc._validate_bridge_nodes("1999,1917,1001,,abc")
        self.assertIn("Zello Bridge", err)


if __name__ == "__main__":
    unittest.main()
