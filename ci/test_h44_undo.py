#!/usr/bin/env python3
import glob
import importlib.util
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("h44_undo_under_test", newest("44helper_v[0-9]*.py"))
h44 = importlib.util.module_from_spec(spec)
sys.modules["h44_undo_under_test"] = h44
spec.loader.exec_module(h44)

WG = "[Interface]\nPrivateKey = x\nAddress = 44.1.2.3/32\n\n[Peer]\nPublicKey = y\nAllowedIPs = 44.0.0.0/8\n"


class Undo(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.enabled = set()
        self.calls = []
        names = ("WG0_CONF_PATH", "_BOOT_UNIT_PATH", "_BOOT_SCRIPT_PATH", "_BOOT_TIME_SCRIPT_PATH", "_BOOT_HEAL_PATH",
                 "_BOOT_HEAL_APT_PATH", "_BOOT_NM_HOOK_PATH", "_BOOT_NONLOCAL_PATH", "_HL_UNDO_PATH")
        for n in names:
            self.patch(n, self.path(n))
        self.patch("_netcheck_dropin_dir", lambda u: self.path(u + ".d"))
        self.patch("_netcheck_override_path", lambda u: self.path("override-" + u))
        self.patch("_netcheck_waitonline_marker", lambda: self.path("waitonline"))
        self.patch("_boot_dropin_path", lambda u: self.path(u + ".d-boot.conf"))
        self.patch("_run_argv", self.run_argv)
        self.patch("_sc_is_enabled", lambda u: "enabled" if u in self.enabled else "disabled")
        self.patch("_systemctl_show", lambda u, p: {})
        self.patch("_systemctl_is_active", lambda u: False)
        self.patch("_hl_testing_refusal", lambda: None)
        self.patch("_hl_stopped_units", lambda: [])
        p = mock.patch.object(h44.os, "geteuid", lambda: 0)
        p.start()
        self.addCleanup(p.stop)

    def patch(self, name, value):
        p = mock.patch.object(h44, name, value)
        p.start()
        self.addCleanup(p.stop)

    def path(self, name):
        return os.path.join(self.d.name, name)

    def run_argv(self, argv, timeout=20):
        self.calls.append(argv)
        if argv[:2] == ["systemctl", "enable"]:
            self.enabled.add(argv[2])
        if argv[:2] == ["systemctl", "disable"]:
            self.enabled.discard(argv[2])
        return {"success": True, "returncode": 0, "output": ""}

    def write(self, path, text):
        with open(path, "w") as f:
            f.write(text)

    def read(self, path):
        with open(path) as f:
            return f.read()

    def tree(self):
        return {n: self.read(self.path(n)) for n in os.listdir(self.d.name) if n != "_HL_UNDO_PATH"}

    def test_every_health_fix_is_recorded(self):
        for step in h44._HL_UNDO_LABELS:
            self.assertIn(step, h44._PI_INSTALL_SIMPLE_ACTIONS)
        self.assertIn("health_undo", h44._PI_INSTALL_SIMPLE_ACTIONS)

    def test_boot_order_is_put_back(self):
        self.write(h44.WG0_CONF_PATH, WG)
        self.write(h44._BOOT_UNIT_PATH, "my own unit\n")
        before = self.tree()
        with mock.patch.object(h44, "status_boot_order", lambda: {"done": True, "missing": []}), \
                mock.patch.object(h44, "_network_backend", lambda: {"manager": "unknown", "wait_enabled": "", "wait_unit": ""}), \
                mock.patch.object(h44, "_wg_routing_outdated", lambda: False), \
                mock.patch.object(h44, "_wg_pin_outdated", lambda: False), \
                mock.patch.object(h44, "_boot_dv_units", lambda: []), \
                mock.patch.object(h44, "_boot_asl_units", lambda: []):
            res = h44._dispatch_pi_install_action({"step": "health_boot_order"})
        self.assertIn("Undo", res["output"])
        self.assertTrue(self.enabled)
        self.assertNotEqual(self.tree(), before)
        self.assertEqual(h44._hl_undo_peek()["label"], "Set the boot order")
        self.assertEqual(os.stat(h44._HL_UNDO_PATH).st_mode & 0o777, 0o600)
        res = h44._dispatch_pi_install_action({"step": "health_undo"})
        self.assertTrue(res["success"], res["output"])
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.enabled, set())
        self.assertIsNone(h44._hl_undo_peek())

    def test_later_change_is_not_overwritten(self):
        self.write(h44._BOOT_UNIT_PATH, "old\n")
        h44._hl_recorded("health_boot_order", lambda: self.write(h44._BOOT_UNIT_PATH, "fix\n") or {"success": True, "output": ""})
        self.write(h44._BOOT_UNIT_PATH, "mine\n")
        res = h44.action_health_undo()
        self.assertEqual(self.read(h44._BOOT_UNIT_PATH), "mine\n")
        self.assertIn("skip", res["output"])

    def test_wg_conf_is_put_back_newest_first(self):
        self.write(h44.WG0_CONF_PATH, WG)
        with mock.patch.object(h44, "_wg_swap_write", lambda text, out: self.write(h44.WG0_CONF_PATH, text)), \
                mock.patch.object(h44, "_wg0_interface_present", lambda: False):
            for step, text in (("health_address32", WG + "# one\n"), ("health_keepalive", WG + "# two\n")):
                h44._hl_recorded(step, lambda t=text: self.write(h44.WG0_CONF_PATH, t) or {"success": True, "output": ""})
            h44.action_health_undo()
            self.assertEqual(self.read(h44.WG0_CONF_PATH), WG + "# one\n")
            h44.action_health_undo()
            self.assertEqual(self.read(h44.WG0_CONF_PATH), WG)
        self.assertEqual(h44.action_health_undo()["output"], "There is nothing to undo.")

    def test_nothing_changed_records_nothing(self):
        res = h44._hl_recorded("health_dns_off", lambda: {"success": True, "output": "no change"})
        self.assertEqual(res["output"], "no change")
        self.assertIsNone(h44._hl_undo_peek())


if __name__ == "__main__":
    unittest.main(verbosity=2)
