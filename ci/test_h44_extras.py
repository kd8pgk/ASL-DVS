import glob
import importlib.util
import os
import re
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("h44_extras_under_test", newest("44helper_v[0-9]*.py"))
h44 = importlib.util.module_from_spec(spec)
sys.modules["h44_extras_under_test"] = h44
spec.loader.exec_module(h44)


OFF = {"opt_disk": "", "opt_ramlog": "", "opt_bt": ""}


class Form(unittest.TestCase):
    def test_off_by_default_and_only_1_is_a_tick(self):
        for k in OFF:
            self.assertEqual(h44._BLD_DEFAULT[k], "")
            self.assertEqual(h44._bld_form_clean({k: "1"})[k], "1")
            self.assertEqual(h44._bld_form_clean({k: "yes"})[k], "")
            self.assertEqual(h44._bld_form_clean({k: ""}, dict(h44._BLD_DEFAULT, **{k: "1"}))[k], "")

    def test_both_pages_have_the_boxes(self):
        for html, pfx in ((h44._render_build_panel(), "bld"), (h44._render_magic_panel(), "mbx")):
            for k in OFF:
                self.assertIn(f'type="checkbox" id="{pfx}-{k}"', html)


class SysOpt(unittest.TestCase):
    def go(self, fn, form, fstab=False, man="enabled", journal="not_set", rsyslog="enabled", dropin=False, bad=""):
        self.ran = []
        with mock.patch.multiple(h44, _sysopt_probe_fstab_noatime=lambda: {"error": bad} if bad else {"fstab_has_noatime": fstab},
                                 _sysopt_probe_mandb=lambda: {"enabled": man}, _sysopt_probe_journald=lambda: {"storage": journal},
                                 _sysopt_probe_rsyslog=lambda: {"applicable": False} if rsyslog is None else {"enabled": rsyslog},
                                 _SYSOPT_JOURNALD_DROPIN_PATH=__file__ if dropin else "/nonexistent/x",
                                 _dispatch_system_opt_action=lambda p: self.ran.append(p["action"]) or {"success": True, "output": "ok"}):
            return fn(dict(OFF, **form))

    def test_nothing_ticked_changes_nothing(self):
        self.assertEqual(self.go(h44._bld_sysopt_state, {})[0], "done")
        self.go(lambda f: h44._bld_run_sysopt(f, False), {})
        self.assertEqual(self.ran, [])

    def test_each_tick_runs_only_its_own_open_items(self):
        run = lambda f: h44._bld_run_sysopt(f, False)
        self.go(run, {"opt_disk": "1"})
        self.assertEqual(self.ran, ["fstab_noatime_apply", "mandb_timer_disable"])
        self.go(run, {"opt_ramlog": "1"})
        self.assertEqual(self.ran, ["journald_volatile_apply", "rsyslog_disable"])
        self.go(run, {"opt_disk": "1", "opt_ramlog": "1"}, fstab=True, man="disabled", journal="volatile")
        self.assertEqual(self.ran, ["rsyslog_disable"])

    def test_preview_changes_nothing(self):
        ok, lines = self.go(lambda f: h44._bld_run_sysopt(f, True), {"opt_disk": "1"})
        self.assertEqual((ok, self.ran, len(lines)), (True, [], 2))

    def test_states(self):
        both = {"opt_disk": "1", "opt_ramlog": "1"}
        self.assertEqual(self.go(h44._bld_sysopt_state, both)[0], "todo")
        self.assertEqual(self.go(h44._bld_sysopt_state, both, True, "disabled", "volatile", None)[0], "done")
        self.assertEqual(self.go(h44._bld_sysopt_state, both, True, "disabled", "persistent", None, dropin=True)[0], "warn")
        self.assertEqual(self.go(h44._bld_sysopt_state, both, man="disabled", journal="volatile", rsyslog=None, bad="no root")[0], "warn")


class Bluetooth(unittest.TestCase):
    def patches(self, user="pi", have=True, conf=True, masked=(), linger=True, adapters=("hci0",), active="active"):
        real = os.path.exists
        return (mock.patch.multiple(h44, bt_user=lambda p: user, _sysopt_dpkg_installed=lambda p: have,
                                    _BT_WP_CONF=__file__ if conf else "/nonexistent/x", _BT_WP_LUA="/nonexistent/y",
                                    _bt_masked=lambda: list(masked), _bt_adapters=lambda wait=0: list(adapters),
                                    bt_run=lambda argv, timeout=8: (0, active)),
                mock.patch.object(h44.os.path, "exists", lambda p: linger if "linger" in str(p) else real(p)))

    def state(self, form=None, **kw):
        a, b = self.patches(**kw)
        with a, b:
            return h44._bld_bt_state(form or {"opt_bt": "1"})[0]

    def test_states(self):
        self.assertEqual(self.state({"opt_bt": ""}, have=False), "done")
        self.assertEqual(self.state(), "done")
        for kw in ({"have": False}, {"conf": False}, {"masked": [("bluetooth.service", "masked")]}, {"linger": False}, {"active": "failed"}):
            self.assertEqual(self.state(**kw), "todo", kw)
        self.assertEqual(self.state(user=""), "warn")
        self.assertEqual(self.state(adapters=(), active="inactive"), "warn")

    def work(self, results, **kw):
        calls = []
        a, b = self.patches(**kw)
        with a, b, mock.patch.multiple(h44, _dispatch_bt_action=lambda p: calls.append(p["action"]) or {"job_key": p["action"]},
                                       _bld_wait_job=lambda k, key, limit: {"success": results[k]}, _bld_job_text=lambda key, t: t):
            return h44._bld_bt_worker("k", {"opt_bt": "1"})["success"], calls

    def test_worker(self):
        self.assertEqual(self.work({"setup": True}), (True, ["setup"]))
        self.assertEqual(self.work({"install": False}, have=False), (False, ["install"]))
        self.assertEqual(self.work({"install": True, "setup": True}, have=False), (True, ["install", "setup"]))
        self.assertEqual(self.work({"setup": False}, conf=False), (False, ["setup"]))

    def test_a_node_with_no_adapter_does_not_stop_run_the_rest(self):
        self.assertEqual(self.work({"setup": False}, adapters=()), (True, ["setup"]))


if __name__ == "__main__":
    unittest.main()
