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


spec = importlib.util.spec_from_file_location("h44_fincard_under_test", newest("44helper_v[0-9]*.py"))
h44 = importlib.util.module_from_spec(spec)
sys.modules["h44_fincard_under_test"] = h44
spec.loader.exec_module(h44)


class Finish(unittest.TestCase):
    def setUp(self):
        self.ran, self.said = [], []
        self.installed = [{"key": "asl3", "state": "installed"}, {"key": "dvs", "state": "installed"}]
        self.units = {"asterisk.service": ("enabled", "active"), "allmon3.service": ("disabled", "inactive"),
                      "mmdvm_bridge.service": ("enabled", "failed"), "analog_bridge.service": ("disabled", "active")}

        def unit(u):
            e, a = self.units.get(u, ("not-found", "inactive"))
            return {"exists": e != "not-found", "enabled": e, "active": a}

        p = mock.patch.multiple(
            h44, _detect_installed_products=lambda force=False: self.installed, _sysopt_unit_state=unit,
            _cfgr_installed=lambda: {"asl3": True, "dvs": True, "m17": True},
            _run_argv=lambda argv, timeout=60: self.ran.append(argv) or {"success": True, "output": ""},
            _bld_run_wiring=lambda preview, which: (True, ["wired"]),
            _bld_run_ports=lambda preview, mode, inst: (True, ["ports " + mode]),
            _fin_mode=lambda: "none", _cfgr_usrp_pairs=lambda: ([], ["pair off"]), _pn_status=lambda: {"available": False},
            _bld_soft_wiring=lambda: ["clash"], _bld_final_list=lambda force=False: ["Nodes: x"], _FIN_SETTLE=0, log=lambda m: None,
            _JOBS={})
        p.start()
        self.addCleanup(p.stop)

    def test_only_asl3_and_this_system_restart_and_services_turned_off_stay_off(self):
        self.assertEqual(h44._fin_units("dvs"), (["asterisk", "mmdvm_bridge", "analog_bridge"], ["allmon3"]))
        self.assertEqual(h44._fin_units("asl3"), (["asterisk"], ["allmon3"]))
        ok, lines = h44._fin_restart("dvs", False)
        self.assertTrue(ok)
        self.assertEqual([a[-1] for a in self.ran], ["asterisk", "mmdvm_bridge", "analog_bridge"])
        self.assertIn("allmon3: turned off, left off", lines)

    def test_preview_changes_nothing_and_says_what_is_wrong_now(self):
        res = h44._bld_act_finish({"product": "dvs", "preview": True})
        self.assertTrue(res["success"])
        self.assertEqual(self.ran, [])
        for want in ("wired", "Now: pair off", "Now: clash", "ports none", "would restart asterisk"):
            self.assertIn(want, res["notes"])

    def test_the_worker_runs_in_order_and_ends_with_the_warnings(self):
        h44._JOBS["k"] = {"status": "running", "output": "", "started_at": 0}
        with mock.patch.object(h44, "_job_status", lambda k: {"output": h44._JOBS[k]["output"]}):
            res = h44._fin_worker("k", "dvs")
        self.assertTrue(res["success"])
        at = [res["output"].index(x) for x in ("== Wiring ==", "Still to fix: pair off", "== Ports ==", "== Restart ==", "== Final check ==", "Nodes: x", "1 warning(s)")]
        self.assertEqual(at, sorted(at))

    def test_a_failed_step_fails_the_run_but_the_rest_still_runs(self):
        with mock.patch.object(h44, "_bld_run_ports", mock.Mock(side_effect=OSError)):
            self.assertFalse(h44._fin_steps("dvs", False, self.said.append))
        self.assertIn("failed: OSError", self.said)
        self.assertTrue(self.ran)

    def test_refusals(self):
        with mock.patch.object(h44, "_start_python_job", mock.Mock(side_effect=AssertionError)):
            self.assertFalse(h44._bld_act_finish({"product": "x"})["success"])
            self.assertIn("not fully installed", h44._bld_act_finish({"product": "m17"})["message"])
            h44._JOBS["dv_step"] = {"status": "running"}
            self.assertIn("dv_step", h44._bld_act_finish({"product": "dvs"})["message"])
            h44._JOBS["build_finish_dvs"] = {"status": "running"}
            self.assertEqual(h44._bld_act_finish({"product": "dvs"})["job_key"], "build_finish_dvs")
            self.assertIn("still running", h44._bld_act_finish({"product": "asl3"})["message"])

    def test_starts_as_a_build_job(self):
        started = []
        with mock.patch.object(h44, "_start_python_job", lambda k, fn: started.append(k)):
            self.assertTrue(h44._dispatch_build_action({"action": "finish", "product": "dvs"})["success"] or os.geteuid())
        if os.geteuid() == 0:
            self.assertEqual(started, ["build_finish_dvs"])


class Mode(unittest.TestCase):
    def test_ports_follow_the_tunnel_that_is_there(self):
        with mock.patch.object(h44, "WG0_CONF_PATH", "/nonexistent/wg0.conf"):
            self.assertEqual(h44._fin_mode(), "none")
        with mock.patch.object(h44, "WG0_CONF_PATH", __file__), mock.patch.object(h44, "_pi_tunnel_mode", lambda: "full"):
            self.assertEqual(h44._fin_mode(), "full")


class Page(unittest.TestCase):
    def test_each_install_tab_has_one_card(self):
        for tab, product in (("asl3", "asl3"), ("dvswitch", "dvs"), ("svxlink", "svx"), ("m17", "m17")):
            html = h44._PANEL_RENDERERS[tab]()
            self.assertEqual(html.count('id="fin-' + product + '"'), 1)
            self.assertIn("finRun('" + product + "', false, this)", html)
            self.assertIn(product, h44._FIN_PRODUCTS)
            self.assertIn(product, h44._CFGR_GROUPS)


if __name__ == "__main__":
    unittest.main()
