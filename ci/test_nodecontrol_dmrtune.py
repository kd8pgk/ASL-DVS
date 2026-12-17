import glob
import importlib.util
import os
import re
import sys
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


BUILDS = [load("nc_dmrtune_full", newest("nodecontrol_v[0-9]*.py")),
          load("nc_dmrtune_pi02w", newest("nodecontrol_pi02w_v[0-9]*.py"))]
SERVERS = [{"name": "TGIF", "address": "tgif.network:62031", "password": "x"},
           {"name": "AmComm", "address": "3103.amcomm.network:62031", "password": "x"}]


class DmrTune(unittest.TestCase):
    def run_tune(self, nc, switch_msg, ready_after, net=None, page="DMR", once=False):
        log = []
        clock = [0.0]
        saved = {}
        fakes = {
            "get_state": lambda: type("S", (), {"dmr_servers": SERVERS, "page": page, "has_stfu": True})(),
            "action_switch_tab": lambda p: (log.append(("tab", p)), (True, ""))[1],
            "action_switch_dmr_server": lambda n: (log.append(("server", n, clock[0])), (True, switch_msg))[1],
            "_dmr_tune_once": lambda n: (log.append(("once", n["name"], clock[0])), (True, "Joined %s for this tune" % n["name"]))[1],
            "action_dmr_server_ready": lambda: {"ready": clock[0] >= ready_after},
            "action_tune": lambda mode, tg, name: (log.append(("tune", mode, tg, clock[0])), (True, "Tuned"))[1],
        }
        for k, v in fakes.items():
            saved[k] = getattr(nc, k)
            setattr(nc, k, v)
        real_sleep, real_mono = nc.time.sleep, nc.time.monotonic
        nc.time.sleep = lambda s: clock.__setitem__(0, clock[0] + s)
        nc.time.monotonic = lambda: clock[0]
        try:
            ok, msg = nc._local_dvs_tune({"mode": "DMR", "tg": "31665", "name": "Hams", "once": once,
                                          "net": net or {"name": "AmComm", "address": "3103.amcomm.network:62031",
                                                         "password": "", "url": ""}})
        finally:
            nc.time.sleep, nc.time.monotonic = real_sleep, real_mono
            for k, v in saved.items():
                setattr(nc, k, v)
        return ok, msg, log

    def test_waits_for_the_new_network_before_the_talkgroup(self):
        for nc in BUILDS:
            with self.subTest(nc.VERSION):
                ok, msg, log = self.run_tune(nc, "Switched to AmComm", ready_after=6)
                self.assertTrue(ok, msg)
                self.assertEqual(log[0], ("server", "AmComm", 0.0))
                self.assertEqual(log[-1][:3], ("tune", "DMR", "31665"))
                self.assertGreaterEqual(log[-1][3], 6)

    def test_switches_to_the_dmr_tab_first(self):
        for nc in BUILDS:
            with self.subTest(nc.VERSION):
                ok, msg, log = self.run_tune(nc, "Switched to AmComm", ready_after=0, page="ASL")
                self.assertEqual([x[0] for x in log], ["tab", "server", "tune"])

    def test_same_network_tunes_at_once(self):
        for nc in BUILDS:
            with self.subTest(nc.VERSION):
                ok, msg, log = self.run_tune(nc, "Already connected — AmComm|same_net", ready_after=99)
                self.assertTrue(ok, msg)
                self.assertEqual(log[-1][3], 0.0)

    def test_gives_up_waiting_after_twenty_seconds_and_tunes(self):
        for nc in BUILDS:
            with self.subTest(nc.VERSION):
                ok, msg, log = self.run_tune(nc, "Switched to AmComm", ready_after=999)
                self.assertTrue(ok, msg)
                self.assertEqual(log[-1][:3], ("tune", "DMR", "31665"))
                self.assertGreaterEqual(log[-1][3], nc._LOCAL_DMR_READY_SEC)
                self.assertLess(log[-1][3], nc._LOCAL_DMR_READY_SEC + 2)

    def test_a_network_for_this_tune_only_waits_too(self):
        new = {"name": "New", "address": "new.example:62031", "password": "pw", "url": ""}
        for nc in BUILDS:
            with self.subTest(nc.VERSION):
                ok, msg, log = self.run_tune(nc, "", ready_after=4, net=new, once=True)
                self.assertTrue(ok, msg)
                self.assertEqual(log[0][:2], ("once", "New"))
                self.assertGreaterEqual(log[-1][3], 4)
                ok, msg, log = self.run_tune(nc, "", ready_after=4, net=new)
                self.assertFalse(ok)
                self.assertIn("dmr-network-missing", msg)
                self.assertEqual(log, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
