#!/usr/bin/env python3
import glob
import importlib.util
import json
import os
import re
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load():
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    path = sorted(glob.glob(os.path.join(ROOT, "wifimon_v[0-9]*.py")), key=key)[-1]
    spec = importlib.util.spec_from_file_location("wm_tidy", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["wm_tidy"] = mod
    spec.loader.exec_module(mod)
    return mod


wm = load()
UUID = "b54a4d6a-a4f6-31df-ade8-615df17782de"
BASE = "netplan-wlan0-KD8PGK004"
PROFILE = ("[connection]\nid=netplan-wlan0-KD8PGK004\nuuid=" + UUID +
           "\ntype=wifi\nautoconnect-priority=1\n\n[wifi]\nssid=KD8PGK004\n")
AP = "[connection]\nid=asl-fallback-ap\nuuid=09b9a229-b7e3-4a6c-9cf2-7d6ba7455537\ntype=wifi\n"


class Tidy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.saved = (wm.NM_CONN_DIR, wm._nm_profile_files, wm._nmcli_ok)
        wm.NM_CONN_DIR = self.dir
        self.in_use = {}
        self.calls = []
        wm._nm_profile_files = lambda: dict(self.in_use)
        wm._nmcli_ok = lambda args, timeout=30: (self.calls.append(args) or True, "")
        old = time.time() - 86400
        for i, name in enumerate([BASE + ".nmconnection", BASE + "-" + UUID + ".nmconnection"] +
                                 [f"{BASE}-{UUID}-{n}.nmconnection" for n in range(1, 24)]):
            self.write(name, "" if name.endswith("-21.nmconnection") else PROFILE, old + i)
        self.write("asl-fallback-ap.nmconnection", AP, old)
        for suffix in ("572JZ3", "HT86Y3", "PB1YZ3"):
            self.write("asl-fallback-ap.nmconnection." + suffix, AP, old)
        self.write("home-wifimon-1234abcd.nmconnection",
                   "[connection]\nid=home\nuuid=11111111-2222-3333-4444-555555555555\n", old)

    def tearDown(self):
        wm.NM_CONN_DIR, wm._nm_profile_files, wm._nmcli_ok = self.saved
        self.tmp.cleanup()

    def write(self, name, text, mtime):
        path = os.path.join(self.dir, name)
        with open(path, "w") as fh:
            fh.write(text)
        os.utime(path, (mtime, mtime))

    def names(self, rows):
        return sorted(r["name"] for r in rows)

    def test_magicbox_keeps_profile_in_use(self):
        used = f"{BASE}-{UUID}-23.nmconnection"
        self.in_use = {UUID: os.path.join(self.dir, used)}
        scan = wm._nm_tidy_scan()
        removed = self.names(scan["remove"])
        self.assertNotIn(used, removed)
        self.assertNotIn("asl-fallback-ap.nmconnection", removed)
        self.assertNotIn("home-wifimon-1234abcd.nmconnection", removed)
        self.assertIn(f"{BASE}-{UUID}-21.nmconnection", removed)
        for s in ("572JZ3", "HT86Y3", "PB1YZ3"):
            self.assertIn("asl-fallback-ap.nmconnection." + s, removed)
        self.assertEqual(len(removed), 24 + 3)
        self.assertEqual([k["name"] for k in scan["keep"]], [used])

    def test_profile_from_run_keeps_newest_copy(self):
        self.in_use = {UUID: "/run/NetworkManager/system-connections/netplan-wlan0-KD8PGK004.nmconnection"}
        scan = wm._nm_tidy_scan()
        self.assertEqual([k["name"] for k in scan["keep"]], [f"{BASE}-{UUID}-23.nmconnection"])

    def test_clean_removes_only_listed_files_and_reloads(self):
        self.in_use = {UUID: os.path.join(self.dir, BASE + ".nmconnection")}
        want = self.names(wm._nm_tidy_scan()["remove"])
        removed, problems = wm._nm_tidy_clean(want + ["asl-fallback-ap.nmconnection", "../etc", BASE + ".nmconnection"])
        self.assertEqual(problems, [])
        self.assertEqual(removed, len(want))
        left = sorted(os.listdir(self.dir))
        self.assertEqual(left, sorted([BASE + ".nmconnection", "asl-fallback-ap.nmconnection",
                                       "home-wifimon-1234abcd.nmconnection"]))
        self.assertEqual(self.calls, [["connection", "reload"]])
        self.assertEqual(wm._nm_tidy_scan()["remove"], [])

    def test_fresh_temp_file_is_left(self):
        self.write("asl-fallback-ap.nmconnection.ZZZZZZ", AP, time.time())
        self.assertNotIn("asl-fallback-ap.nmconnection.ZZZZZZ", self.names(wm._nm_tidy_scan()["remove"]))

    def test_links_are_never_removed(self):
        os.symlink("/etc/passwd", os.path.join(self.dir, "x.nmconnection.ABCDEF"))
        os.symlink("/etc/passwd", os.path.join(self.dir, "x.nmconnection"))
        self.assertNotIn("x.nmconnection.ABCDEF", self.names(wm._nm_tidy_scan()["remove"]))


class ModifyAuto(unittest.TestCase):
    def setUp(self):
        self.saved = (wm._nm_profile_files, wm._nmcli_ok)
        self.calls = []
        wm._nmcli_ok = lambda args, timeout=30: (self.calls.append(args) or True, "")

    def tearDown(self):
        wm._nm_profile_files, wm._nmcli_ok = self.saved

    def test_run_profile_is_changed_in_memory(self):
        wm._nm_profile_files = lambda: {"u1": "/run/NetworkManager/system-connections/netplan-wlan0-x.nmconnection"}
        wm._nm_modify_auto("u1", {"connection.autoconnect-priority": "1"})
        self.assertEqual(self.calls, [["connection", "modify", "--temporary", "uuid", "u1",
                                       "connection.autoconnect-priority", "1"]])

    def test_etc_profile_is_saved(self):
        wm._nm_profile_files = lambda: {"u1": "/etc/NetworkManager/system-connections/home.nmconnection"}
        wm._nm_modify_auto("u1", {"802-11-wireless.powersave": "2"})
        self.assertEqual(self.calls, [["connection", "modify", "uuid", "u1", "802-11-wireless.powersave", "2"]])


class NetWait(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (wm._systemctl_word, wm._run_text, wm._nmcli_free_run, wm.NETWORKD_OFF_FILE)
        wm.NETWORKD_OFF_FILE = os.path.join(self.tmp.name, "wm", "networkd_off.json")
        self.active = {"NetworkManager.service": "active", "systemd-networkd.service": "active"}
        self.links = "1 lo loopback carrier unmanaged\n3 wlan0 wlan routable unmanaged\n"
        self.files = {"systemd-networkd.service": "enabled", "systemd-networkd.socket": "enabled",
                      "systemd-networkd-wait-online.service": "enabled",
                      "systemd-networkd-varlink.socket": "static"}
        self.cmds = []
        wm._systemctl_word = lambda verb, unit: self.active.get(unit, "inactive")

        def run_text(cmd, timeout=5):
            if cmd[0] == "networkctl":
                return self.links
            if cmd[:2] == ["systemctl", "list-unit-files"]:
                return "".join(f"{u} {s} enabled\n" for u, s in self.files.items())
            return ""
        wm._run_text = run_text

        def free_run(cmd, timeout=30):
            self.cmds.append(cmd)
            if cmd[:2] == ["systemctl", "stop"]:
                self.active["systemd-networkd.service"] = "inactive"
            if cmd[:2] == ["systemctl", "start"]:
                self.active["systemd-networkd.service"] = "active"
            return True, ""
        wm._nmcli_free_run = free_run

    def tearDown(self):
        wm._systemctl_word, wm._run_text, wm._nmcli_free_run, wm.NETWORKD_OFF_FILE = self.saved
        self.tmp.cleanup()

    def test_idle_networkd_is_found_and_turned_off_then_back_on(self):
        self.assertEqual(wm._netwait_scan()["state"], "idle_networkd")
        ok, msg = wm._netwait_fix()
        self.assertTrue(ok, msg)
        self.assertIn(["systemctl", "disable", "systemd-networkd.service", "systemd-networkd.socket",
                       "systemd-networkd-wait-online.service"], self.cmds)
        with open(wm.NETWORKD_OFF_FILE) as fh:
            self.assertEqual(json.load(fh)["units"], ["systemd-networkd-wait-online.service",
                                                       "systemd-networkd.service", "systemd-networkd.socket"])
        scan = wm._netwait_scan()
        self.assertEqual(scan["state"], "ok")
        self.assertEqual(len(scan["turned_off"]), 3)
        self.cmds.clear()
        ok, msg = wm._netwait_undo()
        self.assertTrue(ok, msg)
        self.assertEqual(self.cmds[0][:2], ["systemctl", "enable"])
        self.assertEqual(self.cmds[1], ["systemctl", "start", "systemd-networkd.socket", "systemd-networkd.service"])
        self.assertFalse(os.path.exists(wm.NETWORKD_OFF_FILE))

    def test_networkd_with_a_link_is_left_alone(self):
        self.links += "2 eth0 ether no-carrier configuring\n"
        scan = wm._netwait_scan()
        self.assertEqual(scan["state"], "both")
        self.assertEqual(scan["networkd_links"], ["eth0 (configuring)"])
        ok, _msg = wm._netwait_fix()
        self.assertFalse(ok)
        self.assertEqual(self.cmds, [])

    def test_no_networkd_is_fine(self):
        self.active["systemd-networkd.service"] = "inactive"
        self.assertEqual(wm._netwait_scan()["state"], "ok")
        self.assertFalse(wm._netwait_fix()[0])


if __name__ == "__main__":
    unittest.main()
