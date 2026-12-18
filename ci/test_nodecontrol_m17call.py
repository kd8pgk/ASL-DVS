import glob
import importlib.util
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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


class M17Callsign:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ini = os.path.join(self.tmp.name, "USRP2M17.ini")
        self.saved = (self.nc.M17_INI_PATH, self.nc._cfg.callsign, self.nc._read_callsign)
        self.nc.M17_INI_PATH = self.ini
        self.nc._read_callsign = lambda: "DV1SW"

    def tearDown(self):
        self.nc.M17_INI_PATH, self.nc._cfg.callsign, self.nc._read_callsign = self.saved
        self.tmp.cleanup()

    def put(self, call):
        with open(self.ini, "w") as f:
            f.write(self.nc._m17_ini_content(call, "M17-USA", "1.2.3.4", "A"))

    def st(self, call):
        return type("S", (), {"callsign": call})()

    def test_ini_callsign_survives_a_rewrite(self):
        self.nc._cfg.callsign = ""
        self.put("KD8PGK D")
        call = self.nc._m17_callsign(self.st("DV1SW"))
        self.assertEqual(call, "KD8PGK D")
        self.nc._write_m17_ini(self.nc._m17_ini_placeholder(call))
        self.assertEqual(self.nc._m17_ini_callsign(), "KD8PGK D")

    def test_ini_beats_saved_and_detected(self):
        self.nc._cfg.callsign = "W1AW"
        self.put("KD8PGK")
        self.assertEqual(self.nc._m17_callsign(self.st("DV1SW")), "KD8PGK")

    def test_placeholder_or_empty_falls_back_to_saved(self):
        self.nc._cfg.callsign = "W1AW"
        for bad in ("", "N0CALL", "x"):
            self.put(bad)
            self.assertEqual(self.nc._m17_callsign(self.st("DV1SW")), "W1AW")

    def test_no_ini_saved_beats_detected(self):
        self.nc._cfg.callsign = "W1AW"
        self.assertEqual(self.nc._m17_callsign(self.st("DV1SW")), "W1AW")
        self.nc._cfg.callsign = ""
        self.assertEqual(self.nc._m17_callsign(self.st("DV1SW")), "DV1SW")

    def test_empty_saved_callsign_keeps_detected(self):
        self.nc._apply_config({"callsign": ""})
        self.assertEqual(self.nc.get_state().callsign, "DV1SW")
        self.nc._apply_config({"callsign": "w1aw"})
        self.assertEqual(self.nc.get_state().callsign, "W1AW")


class FullBuild(M17Callsign, unittest.TestCase):
    nc = load("nc_m17call_full", newest("nodecontrol_v[0-9]*.py"))


class Pi02wBuild(M17Callsign, unittest.TestCase):
    nc = load("nc_m17call_pi02w", newest("nodecontrol_pi02w_v[0-9]*.py"))


if __name__ == "__main__":
    unittest.main()
