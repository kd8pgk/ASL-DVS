import glob
import importlib.util
import json
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newest(pattern):
    return max(glob.glob(os.path.join(ROOT, pattern)), key=lambda p: [int(x) for x in re.findall(r"\d+", os.path.basename(p))])


spec = importlib.util.spec_from_file_location("sm_net_under_test", newest("sysmon_pi02w_v[0-9]*.py"))
SM = importlib.util.module_from_spec(spec)
sys.modules["sm_net_under_test"] = SM
spec.loader.exec_module(SM)

spec = importlib.util.spec_from_file_location("sm_net_full", newest("sysmon_v[0-9]*.py"))
FULL = importlib.util.module_from_spec(spec)
sys.modules["sm_net_full"] = FULL
spec.loader.exec_module(FULL)

ADDRS = json.dumps([
    {"ifname": "lo", "flags": ["LOOPBACK", "UP"], "addr_info": [{"family": "inet", "local": "127.0.0.1"}]},
    {"ifname": "wlan0", "flags": ["BROADCAST", "UP"], "addr_info": [{"family": "inet", "local": "192.168.0.20"}]},
    {"ifname": "docker0", "flags": ["BROADCAST", "UP"], "addr_info": [{"family": "inet", "local": "172.17.0.1"}]},
    {"ifname": "wg0", "flags": ["POINTOPOINT", "UP"], "addr_info": [{"family": "inet", "local": "10.44.0.2"}]}])
PUBLIC = "public (active)\n  target: default\n  interfaces: wlan0\n  services: dhcpv6-client ssh%s\n  ports: 9999/tcp%s\n"


class Net(unittest.TestCase):
    def run_with(self, zone_text, active="public\n  interfaces: wlan0\n"):
        def fake(argv, timeout=5, **kw):
            line = " ".join(argv)
            return (ADDRS if line.startswith("ip ") else "public\n" if "--get-default-zone" in line else
                    active if "--get-active-zones" in line else zone_text if "--list-all" in line else "")
        return mock.patch.object(SM, "_run", fake)

    def test_addresses_leave_out_loopback_and_containers(self):
        with self.run_with(""), mock.patch.object(SM.shutil, "which", lambda n: None):
            got = SM._net_addrs()
        self.assertEqual([(a["label"], a["ip"], a["lan"]) for a in got],
                         [("Wi-Fi (wlan0)", "192.168.0.20", True), ("Tunnel (wg0)", "10.44.0.2", False)])

    def test_the_stock_zone_blocks_the_announcer(self):
        with mock.patch.object(SM, "firewall_backend", lambda: "firewalld"):
            for extra, active, want in ((("", ""), "public\n  interfaces: wlan0\n", ["wlan0"]), ((" mdns", ""), "", []),
                                        (("", " 5353/udp"), "", []), (("", ""), "", ["wlan0"])):
                with self.run_with(PUBLIC % extra, active):
                    self.assertEqual(SM._net_blocked(["wlan0"]), want, (extra, active))
            with self.run_with("trusted (active)\n  target: ACCEPT\n  services: \n"):
                self.assertEqual(SM._net_blocked(["wlan0"]), [])
        with mock.patch.object(SM, "firewall_backend", lambda: "none"):
            self.assertEqual(SM._net_blocked(["wlan0"]), [])

    def test_names_are_checked_before_anything_runs(self):
        started = []
        with mock.patch.object(SM, "_net_start_job", lambda *a, **k: started.append(a) or {"ok": True}), \
                mock.patch.object(SM.os, "geteuid", lambda: 0), self.run_with(""):
            for bad in ("", "-a", "a-", "a b", "a;b", "a.b", "x" * 64, "a\nb", "$(id)"):
                self.assertFalse(SM._net_dispatch("host_set", bad)["ok"], bad)
            self.assertFalse(SM._net_dispatch("install_mtr")["ok"])
            self.assertEqual(started, [])
            self.assertTrue(SM._net_dispatch("host_set", "Pocket")["ok"])
            self.assertEqual(started[0][2][-1], "pocket")
            self.assertTrue(SM._net_dispatch("host_avahi")["ok"])
            self.assertEqual(started[1][2][4:], ["wlan0"])

    def test_changes_need_root(self):
        with mock.patch.object(SM.os, "geteuid", lambda: 1000):
            self.assertFalse(SM._net_dispatch("host_set", "pocket")["ok"])
            self.assertFalse(SM._net_dispatch("host_avahi")["ok"])

    def test_the_scripts_are_valid_shell(self):
        for text in (SM._NET_HOST_SET_SCRIPT, SM._NET_HOST_AVAHI_SCRIPT, SM._NET_HOST_TEST_SCRIPT):
            self.assertEqual(subprocess.run(["bash", "-n"], input=text, text=True, capture_output=True).stderr, "")

    def test_the_name_seen_is_counted_per_address(self):
        class Sock:
            def __init__(self, ip):
                self.ip = ip

            def getpeername(self):
                return (self.ip, 5)
        with mock.patch.object(SM, "_net_seen", {}):
            for ip, name in (("192.168.0.9", "pocket.local"), ("192.168.0.9", "POCKET.local"), ("192.168.0.9", None),
                             ("192.168.0.9", "example.com"), ("192.168.0.8", "pocket.local")):
                SM._net_note_name(Sock(ip), name, None)
            self.assertEqual(SM._net_seen, {"192.168.0.9": 2, "192.168.0.8": 1})

    def test_the_tab_shows_once_on_an_older_setup_and_can_be_hidden(self):
        for flag, want in (("", True), ("1", False)):
            cfg = {("ui", "enabled_tabs"): "overview,ai,firewall,edit", ("ui", "firewall_tab"): "1", ("ui", "ai_tab"): "1", ("ui", "net_tab"): flag}
            with mock.patch.object(SM, "_cfg", mock.Mock(get=lambda s, k, fallback="": cfg.get((s, k), fallback))):
                self.assertEqual("net" in SM._get_enabled_tabs(), want)

    def test_the_announced_name_comes_from_the_announcer(self):
        with mock.patch.object(SM, "_run", lambda *a, **k: "77\n"), \
                mock.patch.object(SM.Path, "read_text", lambda self, **k: "avahi-daemon: running [pocket-2.local]\0"):
            self.assertEqual(SM._net_announced("pocket"), "pocket-2.local")
        with mock.patch.object(SM, "_run", lambda *a, **k: "0"):
            self.assertEqual(SM._net_announced("pocket"), "pocket.local")

    def test_the_full_build_opens_and_checks_the_firewall_the_same_way(self):
        for name in ("_NET_HOST_AVAHI_SCRIPT", "_NET_AVAHI_NOTE", "_NET_AVAHI_BEFORE_SCRIPT", "_NET_AVAHI_AFTER_SCRIPT", "_NET_AVAHI_RESET_SCRIPT"):
            self.assertEqual(getattr(FULL, name), getattr(SM, name), name)

        def fake(argv, timeout=5, **kw):
            line = " ".join(argv)
            return (ADDRS if line.startswith("ip ") else "public\n" if "--get-default-zone" in line else
                    "public\n  interfaces: wlan0\n" if "--get-active-zones" in line else PUBLIC % ("", "") if "--list-all" in line else "")
        started = []
        with mock.patch.object(FULL, "_run", fake), mock.patch.object(FULL, "firewall_backend", lambda: "firewalld"), \
                mock.patch.object(FULL.os, "geteuid", lambda: 0), \
                mock.patch.object(FULL, "_net_start_job", lambda *a, **k: started.append(a) or {"ok": True}):
            self.assertEqual(FULL._net_blocked(FULL._net_lan_devs()), ["wlan0"])
            self.assertTrue(FULL._net_dispatch("host_avahi")["ok"])
            self.assertTrue(FULL._net_dispatch("host_reset")["ok"])
            self.assertTrue(FULL._net_dispatch("mtr_reset")["ok"])
        self.assertEqual(started[0][2][4:], ["wlan0"])
        self.assertEqual(started[0][2][2], SM._NET_AVAHI_BEFORE_SCRIPT + SM._NET_HOST_AVAHI_SCRIPT + SM._NET_AVAHI_AFTER_SCRIPT)
        self.assertEqual([s[2][2] for s in started[1:]], [FULL._NET_AVAHI_RESET_SCRIPT, FULL._NET_MTR_RESET_SCRIPT])
        with mock.patch.object(FULL.os, "geteuid", lambda: 1000):
            for action in ("host_reset", "mtr_reset"):
                self.assertFalse(FULL._net_dispatch(action)["ok"], action)


if __name__ == "__main__":
    unittest.main()
