#!/usr/bin/env python3
import glob
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("h44_purge_under_test", newest("44helper_v[0-9]*.py"))
h44 = importlib.util.module_from_spec(spec)
sys.modules["h44_purge_under_test"] = h44
spec.loader.exec_module(h44)

WG = "[Interface]\nPrivateKey = x\nAddress = 44.1.2.3/32\n\n[Peer]\nPublicKey = y\nAllowedIPs = 44.0.0.0/8\n"
OK = {"success": True, "output": ""}


class Purge(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.up, self.calls, self.stops = False, [], ("wg-quick down",)
        self.patch(_require_root=lambda: None, _hl_testing_refusal=lambda: None, _wg_conf_replace_refusal=lambda: None,
                   WG0_CONF_PATH=self.path("wg0.conf"), _ARDC_FALLBACK_UNIT_PATH=self.path("44net-tunnel.service"),
                   _AST_IAX_CONF=self.path("iax.conf"), _HL_UNDO_PATH=self.path("undo"), _cfg={},
                   _wg_library_path=lambda: self.path("library.conf"), _wg0_interface_present=lambda: self.up,
                   _run_argv=self.run_argv, _ov_q=lambda argv, **k: (0, "2: eth0    inet 192.168.1.5/24 scope global eth0\n"),
                   _daemon_reload=lambda: dict(OK), status_paste_config=lambda: {"done": os.path.exists(self.path("wg0.conf"))})

    def patch(self, **kw):
        p = mock.patch.multiple(h44, create=True, **kw)
        p.start()
        self.addCleanup(p.stop)

    def path(self, name):
        return os.path.join(self.d.name, name)

    def write(self, name, text):
        with open(self.path(name), "w") as f:
            f.write(text)

    def run_argv(self, argv, timeout=20):
        cmd = " ".join(argv)
        self.calls.append(cmd)
        if cmd.startswith(self.stops):
            self.up = False
        return {"success": cmd.startswith(self.stops) or not cmd.startswith(("wg-quick", "ip link")), "output": ""}

    def test_a_tunnel_stopped_by_its_service_is_left_alone(self):
        self.write("wg0.conf", WG)
        res = h44.action_purge_disable_tunnel()
        self.assertTrue(res["success"] and res["verified"])
        self.assertFalse([c for c in self.calls if not c.startswith("systemctl")])

    def test_a_tunnel_started_by_hand_is_taken_down(self):
        for conf, stops in ((True, ("wg-quick down",)), (True, ("ip link delete",)), (False, ("ip link delete",))):
            with self.subTest(conf=conf, stops=stops):
                self.up, self.stops = True, stops
                if conf:
                    self.write("wg0.conf", WG)
                elif os.path.exists(self.path("wg0.conf")):
                    os.remove(self.path("wg0.conf"))
                res = h44.action_purge_disable_tunnel()
                self.assertTrue(res["success"] and res["verified"], res["output"])
                self.assertIn("confirmed down", res["output"])

    def test_still_up_is_never_called_down(self):
        self.up, self.stops = True, ("nothing",)
        res = h44.action_purge_disable_tunnel()
        self.assertFalse(res["success"] or res["verified"])
        self.assertIn("still up", res["output"])

    def test_step_two_removes_the_old_config_and_our_unit(self):
        self.write("wg0.conf", WG)
        self.write("wg0.conf.pre-replace", WG)
        self.write("44net-tunnel.service", h44._ARDC_FALLBACK_UNIT_CONTENT)
        res = h44.action_purge_remove_wg0_conf()
        self.assertTrue(res["success"] and res["verified"], res["output"])
        self.assertEqual(sorted(os.listdir(self.d.name)), ["library.conf"])
        self.assertNotIn("WARN", res["output"])

    def test_the_old_config_goes_even_when_wg0_conf_is_gone(self):
        self.write("wg0.conf.pre-replace", WG)
        h44.action_purge_remove_wg0_conf()
        self.assertEqual(os.listdir(self.d.name), [])

    def test_a_unit_changed_by_hand_stays(self):
        self.write("44net-tunnel.service", "[Unit]\n")
        res = h44.action_purge_remove_wg0_conf()
        self.assertTrue(res["success"])
        self.assertTrue(os.path.exists(self.path("44net-tunnel.service")))
        self.assertIn("changed by hand", res["output"])

    def test_refused_while_up_removes_nothing(self):
        self.up = True
        self.write("wg0.conf.pre-replace", WG)
        self.assertFalse(h44.action_purge_remove_wg0_conf()["success"])
        self.assertTrue(os.path.exists(self.path("wg0.conf.pre-replace")))

    def test_asterisk_on_the_tunnel_address_is_warned_about(self):
        for bind, warns in (("44.1.2.3", True), ("0.0.0.0", False), ("192.168.1.5", False)):
            with self.subTest(bind=bind):
                self.write("wg0.conf", WG)
                self.write("iax.conf", f"[general]\nbindaddr={bind}\n")
                self.assertEqual("WARN" in h44.action_purge_remove_wg0_conf()["output"], warns)
                self.assertEqual(bool(h44._purge_ast_bind_warning(None)), warns)

    def test_a_44_address_the_node_still_has_is_no_problem(self):
        self.write("iax.conf", "[general]\nbindaddr=44.1.2.3\n")
        self.patch(_ov_q=lambda argv, **k: (0, "2: eth0    inet 44.1.2.3/24 scope global eth0\n"))
        self.assertEqual(h44._purge_ast_bind_warning(None), [])

    def test_step_five_undoes_netcheck_too(self):
        with mock.patch.object(h44, "action_boot_order_revert", lambda: {"success": True, "verified": True, "output": "boot"}), \
                mock.patch.object(h44, "action_netcheck_revert", lambda: {"success": True, "verified": True, "output": "net"}):
            res = h44._PI_INSTALL_SIMPLE_ACTIONS["purge_boot_order"]({})
        self.assertEqual((res["success"], res["output"]), (True, "boot\nnetcheck: net"))

    def test_the_boot_text_says_what_is_true(self):
        for state, word in (("enabled", "stays enabled at boot"), ("disabled", "does not start at boot")):
            with self.subTest(state=state):
                names = ("_BOOT_UNIT_PATH", "_BOOT_SCRIPT_PATH", "_BOOT_TIME_SCRIPT_PATH", "_BOOT_HEAL_PATH",
                         "_BOOT_HEAL_APT_PATH", "_BOOT_NM_HOOK_PATH", "_BOOT_NONLOCAL_PATH")
                self.patch(_sc_is_enabled=lambda u, st=state: st, _netcheck_nonfatal_path=lambda: self.path("nf"),
                           _boot_dropin_path=lambda u: self.path(u), **{n: self.path(n) for n in names})
                self.write("_BOOT_UNIT_PATH", "x")
                self.assertIn(word, h44.action_boot_order_revert()["output"])

    def test_a_netcheck_that_is_a_program_can_be_read(self):
        with open(self.path("prog"), "wb") as f:
            f.write(b"\x7fELF\xb7\x00\xff")
        self.assertTrue(h44._netcheck_script_info(f"{{ path={self.path('prog')} ; }}")["readable"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_a_purge_card_shows_how_its_step_ended(self):
        src = h44._JS_PI_INSTALL
        fns = "\n".join(re.search(r"^function %s\(.*?^}" % n, src, re.S | re.M).group(0)
                        for n in ("_piWriteOutputBoth", "piFinishStep"))
        js = ("var out={}; var window={}; var document={getElementById:function(){return out;}}; function refreshPiInstall(){}\n" + fns
              + "\npiFinishStep('x',{success:false,output:'no'}); console.log(out.className+'|'+out.textContent);"
              + "piFinishStep('x',{success:true}); console.log(out.className+'|'+out.textContent);")
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.stdout.splitlines(), ["asl3-console shown fail|no", "asl3-console shown ok|(no output)"], r.stderr)


if __name__ == "__main__":
    unittest.main()
