#!/usr/bin/env python3
import configparser
import glob
import importlib.util
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[1:4]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("h44_reliability_under_test", os.environ.get("H44_UNDER_TEST") or newest("44helper_v[0-9]*.py"))
h44 = importlib.util.module_from_spec(spec)
sys.modules["h44_reliability_under_test"] = h44
spec.loader.exec_module(h44)

UCI = """#!/bin/sh
echo "$*" >> "$LOG"
case "$1" in
  add) echo cfg0a92bd ;;
  set) case "$2" in *target=*) [ "$FAIL" = set ] && { echo "bad value"; exit 1; } ;; esac ;;
esac
exit 0
"""


class Http(unittest.TestCase):
    def setUp(self):
        self.server = h44._QuietThreadingHTTPServer(("127.0.0.1", 0), h44.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, path, data=None):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.server.server_address[1], path), data=data,
                                     headers={"X-Requested-With": "XMLHttpRequest", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_an_unexpected_error_gets_a_message(self):
        def boom(*a):
            raise KeyError("nope")
        logged = []
        with mock.patch.object(h44.Handler, "_require_auth", lambda self: True), \
                mock.patch.dict(h44._POST_JSON, {"/api/config/action": boom, "/api/system_opt/action": lambda p, h: {"x": object()}}), \
                mock.patch.dict(h44._GET_ROUTES, {"/api/log": boom}), \
                mock.patch.object(h44, "log", logged.append):
            for path, data in (("/api/config/action", b"{}"), ("/api/system_opt/action", b"{}"), ("/api/log", None)):
                code, body = self.ask(path, data)
                self.assertEqual(code, 500, path)
                d = json.loads(body)
                self.assertFalse(d["success"])
                self.assertTrue(d["output"] and d["message"] == d["output"])
            self.assertEqual(self.ask("/api/config/action", b"\xff\xfe")[0], 400)
        self.assertIn("KeyError at boom", "\n".join(logged))


class Config(unittest.TestCase):
    def load(self, data):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        path = pathlib.Path(d.name) / "44helper.conf"
        path.write_bytes(data)
        with mock.patch.object(h44, "CONFIG_FILE", path), mock.patch.object(h44, "log"):
            cfg = h44.load_config()
            return cfg, h44._own_port(cfg), sorted(os.listdir(d.name))

    def test_a_damaged_file_is_set_aside(self):
        for data in (b"[server\nport=1", b"no section\n", b"[server]\nport = \xff\xfe\n"):
            cfg, port, files = self.load(data)
            self.assertEqual(port, 9997)
            self.assertEqual(len(files), 1)
            self.assertIn(".damaged-", files[0])

    def test_a_good_file_and_a_bad_port(self):
        self.assertEqual(self.load(b"[server]\nport = 8123\n")[1:], (8123, ["44helper.conf"]))
        for bad in (b"abc", b"0", b"70000", b""):
            self.assertEqual(self.load(b"[server]\nport = " + bad + b"\n")[1:], (9997, ["44helper.conf"]))


class Forward(unittest.TestCase):
    def add(self, fail="", reload_rc=0):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "log")
            for name, text in (("uci", UCI), ("fwreload", "#!/bin/sh\necho reload >> \"$LOG\"\nexit %d\n" % reload_rc)):
                with open(os.path.join(d, name), "w") as fh:
                    fh.write(text)
                os.chmod(fh.name, 0o755)
            cfg = configparser.ConfigParser()
            cfg.read_dict({"tunnels": {"tunnel.router.pi_44_address": "44.1.2.3"}})
            real = subprocess.run
            env = dict(os.environ, PATH=d + ":" + os.environ["PATH"], LOG=log, FAIL=fail)

            def run(argv, **kw):
                return real(["/bin/sh", "-c", argv[-1].replace("/etc/init.d/firewall", "fwreload")], env=env, **kw)
            with mock.patch.object(h44, "_ssh_base_argv", lambda c: ["ssh"]), mock.patch.object(h44, "save_config"), \
                    mock.patch.object(h44, "log"), mock.patch.object(h44.subprocess, "run", run):
                res = h44.action_add_port_forward(cfg, "iax", "4569", "udp")
            with open(log) as fh:
                return res, fh.read().splitlines(), cfg.get("tunnels", "tunnel.router.forwards", fallback="")

    def test_a_good_forward(self):
        res, calls, saved = self.add()
        self.assertTrue(res["success"], res)
        self.assertIn("set firewall.cfg0a92bd.dest_ip=44.1.2.3", calls)
        self.assertEqual(calls[-2:], ["commit firewall", "reload"])
        self.assertEqual(saved, "iax:4569/udp")

    def test_an_unfinished_rule_is_removed(self):
        res, calls, saved = self.add(fail="set")
        self.assertFalse(res["success"])
        self.assertEqual(calls[-1], "-q revert firewall.cfg0a92bd")
        self.assertNotIn("commit firewall", calls)
        self.assertEqual(saved, "")

    def test_a_failed_reload_says_the_rule_is_saved(self):
        res, calls, saved = self.add(reload_rc=1)
        self.assertFalse(res["success"])
        self.assertIn("saved on the router", res["output"])
        self.assertEqual(saved, "iax:4569/udp")


class Rest(unittest.TestCase):
    def test_an_old_result_does_not_come_back_after_a_fix(self):
        def compute():
            h44._hl_done({})
            return [{"old": 1}]
        with mock.patch.object(h44, "_ov_health_compute", compute), mock.patch.object(h44, "_ov_endpoint_findings", compute):
            h44._ov_health_findings(force=True)
            h44._ov_endpoint_findings_cached(force=True)
        self.assertEqual((h44._OV_HEALTH_CACHE["at"], h44._OV_EP_CACHE["at"]), (0.0, 0.0))
        with mock.patch.object(h44, "_ov_health_compute", lambda: [{"new": 1}]):
            self.assertEqual(h44._ov_health_findings(), [{"new": 1}])
        self.assertGreater(h44._OV_HEALTH_CACHE["at"], 0)

    def test_unit_states_stay_with_their_unit(self):
        def show(text):
            return mock.patch.object(h44.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, text, ""))
        with show("Id=c.service\nActiveState=active\n"):
            got = h44._installed_units_show(["b.service", "c.service"])
        self.assertEqual({k: v["active"] for k, v in got.items()}, {"c.service": "active"})
        with show("Id=real.service\nActiveState=active\n\nId=c.service\nActiveState=failed\n"):
            got = h44._installed_units_show(["alias.service", "c.service"])
        self.assertEqual({k: v["active"] for k, v in got.items()}, {"alias.service": "active", "c.service": "failed"})

    def test_address32_changes_the_whole_address(self):
        text = "[Interface]\nAddress = 144.1.2.3/24, 44.1.2.3/24\n"
        self.assertEqual(h44._wg_set_address32(text, "44.1.2.3/24"), "[Interface]\nAddress = 144.1.2.3/24, 44.1.2.3/32\n")

    def test_the_v6_default_route_on_its_own_line(self):
        head = "[Interface]\nAddress = 44.1.2.3/32\n[Peer]\n"
        both = head + "AllowedIPs = ::/0\nAllowedIPs = 0.0.0.0/0\nEndpoint = a:1\n"
        self.assertEqual(h44._wg_drop_v6_default(both), (head + "AllowedIPs = 0.0.0.0/0\nEndpoint = a:1\n", ["::/0"]))
        only = head + "AllowedIPs = ::/0\n[Peer]\nAllowedIPs = 10.0.0.0/8\n"
        self.assertEqual(h44._wg_drop_v6_default(only), (only, []))

    def test_port_fields(self):
        for key in ("port", "rx_port", "refl_port"):
            rule = h44._STEP_FIELD_RULES[key][0]
            for good in ("1", "80", "9999", "10000", "59999", "65535"):
                self.assertTrue(rule.fullmatch(good), good)
            for bad in ("", "0", "00000", "65536", "70000", "99999", "1;x"):
                self.assertFalse(rule.fullmatch(bad), bad)

    def test_a_port_that_was_not_saved(self):
        def run(argv, **kw):
            return subprocess.CompletedProcess(argv, 1, "no\n", "")
        with mock.patch.object(h44, "open_firewall_port", lambda p: ("+", "opened 9997/tcp in firewalld zone public (now and after a reboot)")), \
                mock.patch.object(h44.subprocess, "run", run):
            mark, msg = h44._open_own_port(9997)
        self.assertEqual(mark, "!")
        self.assertIn("--zone=public --add-port=9997/tcp", msg)

    def test_a_stuck_systemctl_ends_with_a_message(self):
        def run(argv, **kw):
            raise subprocess.TimeoutExpired(argv, kw["timeout"])
        out = io.StringIO()
        with mock.patch.object(h44.subprocess, "run", run), mock.patch("sys.stdout", out):
            with self.assertRaises(SystemExit):
                h44._systemctl_step(["daemon-reload"])
            h44._systemctl_step(["daemon-reload"], must=False)
        self.assertIn("no answer after 60 seconds", out.getvalue())

    def test_a_planted_temporary_link_is_not_followed(self):
        with tempfile.TemporaryDirectory() as d:
            victim, dest = os.path.join(d, "victim"), os.path.join(d, "backup")
            with open(victim, "w") as fh:
                fh.write("keep")
            os.symlink(victim, dest + ".tmp")
            self.assertEqual(h44._compare_before_write(dest, b"new"), (True, "written"))
            self.assertEqual(os.stat(dest).st_mode & 0o777, 0o600)
            with open(victim) as fh:
                self.assertEqual(fh.read(), "keep")


if __name__ == "__main__":
    unittest.main()
