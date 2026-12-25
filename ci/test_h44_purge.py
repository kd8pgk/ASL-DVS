#!/usr/bin/env python3
import glob
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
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


HIST = """
Start-Date: 2026-01-01  10:00:00
Commandline: apt-get install -y %s firewalld
Install: firewalld:arm64 (2.3.1), ipset:arm64 (7.22, automatic)
End-Date: 2026-01-01  10:00:10

Start-Date: 2026-01-02  10:00:00
Commandline: apt install wireguard-tools
Requested-By: pi (1000)
Install: wireguard-tools:arm64 (1.0)
End-Date: 2026-01-02  10:00:10
""" % h44._APT_NI_OPTS


class Setup(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.here = {"bash", "python3"}
        self.needs = {}
        self.active, self.calls, self.names = {"NetworkManager": False}, [], [True, True]
        os.mkdir(self.path("apt"))
        self.write("resolv.conf", "nameserver 192.168.1.1\n")
        for n, v in dict(_require_root=lambda: None, _wg_conf_replace_refusal=lambda: None, _wg0_interface_present=lambda: False,
                         WG0_CONF_PATH=self.path("wireguard/wg0.conf"), _TS_PATH=self.path("rec.json"),
                         _APT_HISTORY_DIR=self.path("apt"), _RESOLV_CONF=self.path("resolv.conf"),
                         _RESOLV_BAK=self.path("bak"), _RS_DNS_DROPIN=self.path("rd/44helper-dns.conf"),
                         _wg_library_path=lambda: self.path("lib"), _half_lib_pre_path=lambda: self.path("lib-half"),
                         _fx_lib_pre_path=lambda: self.path("lib-fx"), _purge_fw_leftovers=lambda lines: None,
                         _ts_installed=lambda: set(self.here), _sc_is_enabled=lambda u: "disabled",
                         _systemctl_is_active=lambda u: self.active.get(u, False), firewall_backend=lambda: "none",
                         _name_lookup_ok=lambda: self.names.pop(0) if self.names else True, _ov_q=self.ov_q,
                         _run_argv=self.run_argv, _run_pkg_unit=self.pkg).items():
            p = mock.patch.object(h44, n, v, create=True)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(h44.shutil, "rmtree", lambda *a, **k: None)
        p.start()
        self.addCleanup(p.stop)

    path, write = Purge.path, Purge.write

    def ov_q(self, argv, timeout=6):
        if argv[:2] == ["apt-get", "-s"]:
            gone, names = set(), [a for a in argv[argv.index("purge") + 1:] if not a.startswith("-")]
            while names:
                n = names.pop()
                if n in self.here and n not in gone:
                    gone.add(n)
                    names += self.needs.get(n, [])
            if "--autoremove" in argv:
                gone |= {"ipset", "strangers-leftover"} & self.here
            if "APT::AutoRemove::RecommendsImportant=false" in argv:
                gone |= {"polkitd"} & self.here
            return 0, "".join(f"Purg {g} [1.0]\n" for g in sorted(gone))
        if argv[0] == "dpkg-query" and "desktop" in argv:
            return 0, "polkitd (>= 1), other\n"
        return 1, ""

    def run_argv(self, argv, timeout=20):
        self.calls.append(" ".join(argv))
        return {"success": True, "output": ""}

    def pkg(self, key, cmd):
        self.calls.append(cmd)
        self.here -= set(cmd.split())
        return {"success": True, "output": ""}

    def install(self, unit, *pkgs):
        was = h44._ts_before(unit)
        self.here |= set(pkgs)
        h44._ts_record(was)

    def setup_step(self, update_ok=True, install_ok=True, extra="", step="firewalld", fresh=None):
        h44._TS_LISTS["at"] = fresh
        self.addCleanup(h44._TS_LISTS.update, at=None)
        cmds = []

        def pkg(key, cmd):
            cmds.append(cmd)
            out = [f"$ {cmd}", extra]
            if "update" in cmd and not update_ok:
                out.append(h44._TS_LISTS_FAIL)
            return {"success": install_ok, "returncode": 0 if install_ok else 100, "output": "\n".join(out)}
        done = {"done": install_ok, "active": install_ok, "answers": install_ok, "installed": install_ok, "why": ""}
        with mock.patch.object(h44, "_run_pkg_unit", pkg), mock.patch.object(h44, "status_firewalld_prereq", lambda: done), \
                mock.patch.object(h44, "status_resolved_prereq", lambda force=False: done), \
                mock.patch.object(h44, "_firewalld_keep_lan_ports", lambda: []), mock.patch.object(h44, "_resolved_has_servers", lambda: True):
            res = h44.action_install_firewalld() if step == "firewalld" else h44.action_install_resolved()
        return cmds, res

    def test_the_package_lists_are_refreshed_before_the_setup_installs(self):
        for step in ("firewalld", "resolved"):
            cmds, res = self.setup_step(step=step)
            self.assertEqual(len(cmds), 1)
            self.assertLess(cmds[0].index("Error-Mode=any update"), cmds[0].index("apt-get install"))
            self.assertTrue(res["success"], res["output"])
            self.assertNotIn("WARN", res["output"])
            self.assertNotIn("FAIL", res["output"])

    def test_no_refresh_when_it_is_recent_or_all_is_installed(self):
        cmds, _res = self.setup_step(fresh=time.monotonic())
        self.assertNotIn("update", cmds[0])
        cmds, _res = self.setup_step(fresh=time.monotonic() - h44._TS_LISTS_FRESH_SEC - 5)
        self.assertIn("update", cmds[0])
        self.here.add("firewalld")
        cmds, _res = self.setup_step()
        self.assertNotIn("update", cmds[0])

    def test_a_failed_refresh_is_said_plainly(self):
        _cmds, res = self.setup_step(update_ok=False, install_ok=False)
        self.assertFalse(res["success"])
        self.assertIn("FAIL  The package lists could not be refreshed, and firewalld could not be installed", res["output"])
        self.assertIsNone(h44._TS_LISTS["at"])
        _cmds, res = self.setup_step(update_ok=False, install_ok=False, extra="E: Release file is not valid yet", step="resolved")
        self.assertIn("clock is behind", res["output"])
        self.assertIn("wireguard-tools and systemd-resolved", res["output"])
        _cmds, res = self.setup_step(update_ok=False)
        self.assertTrue(res["success"])
        self.assertIn("WARN  The package lists could not be refreshed", res["output"])
        self.assertIsNone(h44._TS_LISTS["at"])

    def test_what_was_installed_goes_and_the_rest_stays(self):
        self.here |= {"strangers-leftover"}
        self.install("firewalld", "firewalld", "ipset")
        self.install("systemd-resolved", "wireguard-tools", "systemd-resolved")
        res = h44.action_purge_setup()
        self.assertTrue(res["success"] and res["verified"], res["output"])
        self.assertEqual(self.here, {"bash", "python3", "strangers-leftover"})
        self.assertFalse(os.path.exists(self.path("rec.json")))
        self.assertIn("no active firewall", res["output"])

    def test_packages_that_were_already_here_stay(self):
        self.here |= {"firewalld", "wireguard-tools", "systemd-resolved"}
        self.install("firewalld")
        self.active["firewalld"] = True
        res = h44.action_purge_setup()
        self.assertTrue(res["success"], res["output"])
        self.assertFalse([c for c in self.calls if "purge" in c])
        self.assertIn("systemctl disable --now firewalld", self.calls)

    def test_a_package_other_software_needs_stays(self):
        self.install("firewalld", "firewalld", "ipset")
        self.here.add("myfirewall")
        self.needs["firewalld"] = ["myfirewall"]
        res = h44.action_purge_setup()
        self.assertIn("kept  firewalld: other software needs it now (myfirewall)", res["output"])
        self.assertIn("firewalld", self.here)

    def test_an_older_setup_is_found_in_the_apt_history(self):
        self.write("apt/history.log", HIST)
        self.here |= {"firewalld", "ipset", "wireguard-tools"}
        res = h44.action_purge_setup()
        self.assertEqual(self.here, {"bash", "python3", "wireguard-tools"}, res["output"])
        self.assertIn("kept  wireguard-tools: no record", res["output"])

    def test_a_later_install_by_the_owner_wins(self):
        self.install("firewalld", "firewalld")
        self.write("apt/history.log", "Commandline: apt install firewalld\nRequested-By: pi (1000)\nInstall: firewalld:arm64 (2.3.1)\n")
        h44.action_purge_setup()
        self.assertIn("firewalld", self.here)

    def test_resolv_conf_comes_back(self):
        stub = "/run/systemd/resolve/stub-resolv.conf"
        self.write("nm.conf", "nameserver 10.1.1.1\n")
        for before, want in (("text", "nameserver 192.168.1.1\n"), ("link", "nameserver 10.1.1.1\n"), ("none", "nameserver 9.9.9.9\n")):
            with self.subTest(before=before):
                self.here -= {"systemd-resolved"}
                self.names = [True, True]
                os.remove(self.path("resolv.conf"))
                if before == "link":
                    os.symlink("nm.conf", self.path("resolv.conf"))
                else:
                    self.write("resolv.conf", "nameserver 192.168.1.1\n")
                self.install("systemd-resolved", "systemd-resolved")
                if before == "none":
                    rec = h44._ts_load()
                    del rec["resolv"]
                    self.write("rec.json", h44.json.dumps(rec))
                    os.makedirs(self.path("rd"), exist_ok=True)
                    self.write("rd/44helper-dns.conf", "[Resolve]\nDNS=9.9.9.9\n")
                os.remove(self.path("resolv.conf"))
                os.symlink(stub, self.path("resolv.conf"))
                res = h44.action_purge_setup()
                self.assertTrue(res["success"], res["output"])
                with open(self.path("resolv.conf")) as f:
                    self.assertEqual(f.read(), want)
                self.assertEqual(os.path.islink(self.path("resolv.conf")), before == "link")
                self.assertFalse(os.path.exists(self.path("rd")))

    def test_a_merely_recommended_package_goes_unless_newer_software_wants_it(self):
        for newer in (False, True):
            with self.subTest(newer=newer):
                self.here = {"bash", "desktop"} if newer else {"bash"}
                self.write("apt/history.log", HIST + ("\nCommandline: apt install desktop\nInstall: desktop:arm64 (1)\n" if newer else ""))
                self.names = [True, True]
                self.install("firewalld", "firewalld", "polkitd")
                res = h44.action_purge_setup()
                self.assertEqual("polkitd" in self.here, newer, res["output"])

    def test_the_file_resolved_leaves_behind_is_replaced(self):
        for where in ("record", "bak"):
            with self.subTest(where=where):
                self.names = [True, True, True]
                self.write("resolv.conf", "nameserver 192.168.1.1\n")
                self.install("systemd-resolved", "systemd-resolved")
                if where == "bak":
                    os.replace(self.path("resolv.conf"), self.path("bak"))
                    self.write("rec.json", h44.json.dumps({"pkgs": ["systemd-resolved"]}))
                self.write("resolv.conf", "# managed by man:systemd-resolved(8)\nnameserver 9.9.9.9\n")
                res = h44.action_purge_setup()
                with open(self.path("resolv.conf")) as f:
                    self.assertEqual(f.read(), "nameserver 192.168.1.1\n", res["output"])

    def test_an_old_resolv_conf_that_stopped_working_is_not_kept(self):
        self.install("systemd-resolved", "systemd-resolved")
        self.write("resolv.conf", "# managed by man:systemd-resolved(8)\nnameserver 9.9.9.9\n")
        self.names = [True, False, True]
        self.assertTrue(h44.action_purge_setup()["success"])
        with open(self.path("resolv.conf")) as f:
            self.assertEqual(f.read(), "nameserver 9.9.9.9\n")

    def test_names_that_stop_resolving_are_a_failure(self):
        self.install("systemd-resolved", "systemd-resolved")
        self.names = [True, False]
        self.assertFalse(h44.action_purge_setup()["success"])

    def test_refused_while_the_tunnel_is_here(self):
        os.mkdir(self.path("wireguard"))
        self.write("wireguard/wg0.conf", WG)
        self.write("lib", WG)
        self.install("firewalld", "firewalld")
        self.assertFalse(h44.action_purge_setup()["success"])
        self.assertFalse(h44.action_purge_saved_copies()["success"])
        self.assertIn("firewalld", self.here)
        self.assertTrue(os.path.exists(self.path("lib")))

    def test_the_saved_copies_go(self):
        for n in ("lib", "lib-half", "lib-fx"):
            self.write(n, WG)
        self.assertTrue(h44.action_purge_saved_copies()["success"])
        self.assertFalse([n for n in os.listdir(self.d.name) if n.startswith("lib")])

    def test_both_steps_are_on_the_page_and_run_as_jobs(self):
        for step in ("purge_setup", "purge_saved_copies"):
            self.assertIn(step, h44._PI_INSTALL_SIMPLE_ACTIONS)
            self.assertIn(step, h44._PI_INSTALL_JOB_STEPS)
            self.assertIn("id: '" + step + "'", h44._JS_PI_INSTALL)


if __name__ == "__main__":
    unittest.main()
