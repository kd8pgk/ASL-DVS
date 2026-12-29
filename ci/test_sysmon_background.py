#!/usr/bin/env python3
import glob
import importlib.util
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newest(pattern):
    return max(glob.glob(os.path.join(ROOT, pattern)), key=lambda p: [int(x) for x in re.findall(r"\d+", os.path.basename(p))])


spec = importlib.util.spec_from_file_location("sm_background_under_test", newest("sysmon_pi02w_v[0-9]*.py"))
SM = importlib.util.module_from_spec(spec)
sys.modules["sm_background_under_test"] = SM
spec.loader.exec_module(SM)

SS = ("Netid State  Recv-Q Send-Q Local Address:Port Peer Address:Port Process\n"
      "tcp   LISTEN 0      128    0.0.0.0:2222       0.0.0.0:*         users:((\"sshd\",pid=71,fd=3))\n"
      "tcp   LISTEN 0      128    [::]:9999          [::]:*            users:((\"python3\",pid=72,fd=5))\n"
      "udp   UNCONN 0      0      0.0.0.0:4569       0.0.0.0:*         users:((\"asterisk\",pid=73,fd=9))\n"
      "udp   UNCONN 0      0      0.0.0.0:4569       0.0.0.0:*         users:((\"other\",pid=74,fd=9))\n")


def unit(name, port="-", proto="-", config="-"):
    return {"unit": name, "desc": "", "config": config, "port": port, "proto": proto}


class Node:
    def __init__(self, units, alias=None):
        self.units, self.alias, self.calls = units, alias or {}, []

    def __call__(self, cmd, timeout=5):
        self.calls.append(cmd)
        if cmd[0] == "ss":
            return SS
        if cmd[1] == "show":
            blocks = []
            for name in cmd[4:]:
                load, active = self.units.get(name, ("not-found", "inactive"))
                blocks.append("Id=%s\nLoadState=%s\nActiveState=%s\nSubState=x" % (self.alias.get(name, name), load, active))
            return "\n\n".join(blocks)
        if cmd[1] == "is-active":
            return self.units[cmd[2]][1]
        if cmd[1] == "list-unit-files":
            return cmd[-1] + " alias -" if cmd[-1] in self.units else ""
        raise AssertionError(cmd)


class QuickTests(unittest.TestCase):
    def run_tests(self, pinned, node):
        with mock.patch.object(SM, "_run", node):
            return SM.run_quick_tests(pinned, SM._parse_ss_entries(SS))

    def test_all_the_services_are_asked_for_at_once(self):
        node = Node({"sysmon.service": ("loaded", "active"), "asterisk.service": ("loaded", "active"),
                     "stfu.service": ("loaded", "failed"), "ysfgateway.service": ("masked", "inactive")})
        pinned = [{"group": "System"}, unit("sysmon.service", "9999", "tcp"), unit("asterisk.service", "4569", "udp"),
                  unit("stfu.service"), unit("ysfgateway.service"), unit("wifimon.service"), unit("cockpit.socket")]
        self.assertEqual(self.run_tests(pinned, node), {
            "sysmon.service": "pass", "asterisk.service": "pass", "stfu.service": "fail", "ysfgateway.service": "fail",
            "wifimon.service": "na", "cockpit.socket": "na"})
        self.assertEqual([c[:2] for c in node.calls], [["systemctl", "show"]])
        self.assertNotIn("cockpit.socket", node.calls[0])

    def test_no_services_asks_nothing(self):
        node = Node({})
        self.assertEqual(self.run_tests([{"group": "System"}], node), {})
        self.assertEqual(node.calls, [])

    def test_a_second_name_of_a_service_is_still_found(self):
        node = Node({"sshd.service": ("loaded", "active")}, {"sshd.service": "ssh.service"})
        self.assertEqual(self.run_tests([unit("sshd.service")], node), {"sshd.service": "pass"})

    def test_a_port_counts_only_when_it_is_that_port(self):
        node = Node({"ssh.service": ("loaded", "active")})
        for port, proto, want in (("22", "tcp", "fail"), ("2222", "tcp", "pass"), ("4569", "tcp", "fail"),
                                  ("4569", "udp", "pass"), ("4569", "-", "pass"), ("parse", "tcp", "pass")):
            with self.subTest(port=port, proto=proto):
                self.assertEqual(self.run_tests([unit("ssh.service", port, proto)], node), {"ssh.service": want})

    def test_an_empty_or_missing_config_file_fails(self):
        node = Node({"ssh.service": ("loaded", "active")})
        with tempfile.TemporaryDirectory() as tmp:
            full, empty = os.path.join(tmp, "full"), os.path.join(tmp, "empty")
            Path(full).write_text("x")
            Path(empty).write_text("")
            for path, want in ((full, "pass"), (empty, "fail"), (os.path.join(tmp, "none"), "fail")):
                self.assertEqual(self.run_tests([unit("ssh.service", config=path)], node), {"ssh.service": want})

    def test_ports_used_twice_come_from_the_same_list(self):
        node = Node({})
        with mock.patch.object(SM, "_run", node):
            got = SM.check_port_duplicates(SM._parse_ss_entries(SS))
            self.assertEqual(node.calls, [])
            self.assertEqual(SM.check_port_duplicates(), got)
        self.assertEqual(got, {"udp:4569": [{"pid": 73, "process": "asterisk"}, {"pid": 74, "process": "other"}]})
        self.assertEqual(node.calls, [["ss", "-tlnpu"]])


REAL_SHOW = """Id=first.service
LoadState=loaded
ActiveState=active

Id=first.service
LoadState=loaded
ActiveState=active

Id=broken.service
LoadState=loaded
ActiveState=failed

Id=hidden.service
LoadState=masked
ActiveState=inactive

Id=idle.service
LoadState=loaded
ActiveState=inactive

Id=nope.service
LoadState=not-found
ActiveState=inactive

Id=inst@1.service
LoadState=loaded
ActiveState=active"""


class RealSystemd(unittest.TestCase):
    def test_what_systemd_255_answered_for_seven_kinds_of_service(self):
        names = ["first.service", "second.service", "broken.service", "hidden.service", "idle.service", "nope.service",
                 "inst@1.service"]
        alone = {"list-unit-files": "second.service alias   -", "is-active": "active"}
        asked = []

        def run(cmd, timeout=5):
            asked.append(cmd[1:])
            return REAL_SHOW if cmd[1] == "show" else alone[cmd[1]] if cmd[-1] == "second.service" else None

        with mock.patch.object(SM, "_run", run):
            got = SM.run_quick_tests([unit(n) for n in names], [])
        self.assertEqual(got, dict(zip(names, ["pass", "pass", "fail", "fail", "fail", "na", "pass"])))
        self.assertEqual([c[0] for c in asked], ["show", "list-unit-files", "is-active"])


class Readings(unittest.TestCase):
    def test_name_kernel_and_uptime_start_no_program(self):
        with mock.patch.object(SM.subprocess, "run", side_effect=AssertionError("a program was started")):
            with mock.patch.object(SM._socket, "gethostname", return_value="node1.example.lan"):
                self.assertEqual(SM.get_hostname(), "node1")
            self.assertEqual(SM.get_kernel(), os.uname().release)
            self.assertRegex(SM.get_uptime(), r"\d+ minutes?$")

    def test_uptime_reads_as_the_uptime_program_writes_it(self):
        for secs, want in ((0, "0 minutes"), (60, "1 minute"), (3600, "1 hour, 0 minutes"), (3660, "1 hour, 1 minute"),
                           (31449540, "51 weeks, 6 days, 23 hours, 59 minutes"), (31449600, "52 weeks, 0 minutes"),
                           (31622400, "1 year, 1 day, 0 minutes"), (96264420, "3 years, 2 weeks, 5 days, 4 hours, 7 minutes"),
                           (348710400, "1 decade, 1 year, 3 weeks, 0 minutes")):
            with self.subTest(secs=secs), mock.patch.object(Path, "read_text", lambda _p, secs=secs: "%d.37 9.00\n" % secs):
                self.assertEqual(SM.get_uptime(), want)

    def test_an_unreadable_uptime_says_so(self):
        for text in ("", "x y"):
            with mock.patch.object(Path, "read_text", lambda _p, text=text: text):
                self.assertEqual(SM.get_uptime(), "unknown")


if __name__ == "__main__":
    unittest.main()
