#!/usr/bin/env python3
import contextlib
import glob
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDERS = {"CONFIG": "etc", "RUN": "run", "STATE": "state", "PROGRAM": "lib/hotspot", "UNIT": "units"}


def load(stem, name, env):
    path = sorted(glob.glob(os.path.join(ROOT, stem + "_v*.py")))[-1]
    with mock.patch.dict(os.environ, env):
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


class GatewayUpdateTests(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)
        for folder in FOLDERS.values():
            os.makedirs(self.at(folder))
        self.gw = gw = load("dmrgate", "dmrgate_updated", {"DMRGATE_%s_DIR" % key: self.at(folder) for key, folder in FOLDERS.items()})
        self.im = load("instmon", "instmon_updating", {"INSTMON_LIBRARY_DIR": self.at("library"), "INSTMON_CONFIG_DIR": self.at("instmon")})
        self.patch(gw, INSTALL_DIR=self.at("lib"), INSTALL_BIN_PATH=self.at("dmrgate.py"), SYSTEMD_SERVICE_PATH=self.at("units", gw.SERVICE_NAME),
                   _systemctl=lambda *args, **kw: subprocess.CompletedProcess(args, 0, "", ""), _run=self.asked,
                   _write_launcher=lambda: None, launcher_remove=lambda *args: None, find_radio=lambda: None,
                   open_firewall_port=lambda port: ("+", ""), close_firewall_port=lambda port: ("+", ""))
        root = mock.patch.object(gw.os, "geteuid", lambda: 0)
        root.start()
        self.addCleanup(root.stop)
        gw.change_settings(self.everything)
        for key in gw.PROGRAMS:
            os.makedirs(os.path.dirname(gw.program_path(key)), exist_ok=True)
            with open(gw.program_path(key), "w", encoding="utf-8") as fh:
                fh.write(key)
        units = dict(gw.hotspot_units())
        for bridge in gw.BRIDGES:
            units.update(gw.bridge_units(bridge))
        for name, text in units.items():
            with open(self.at("units", name), "w", encoding="utf-8") as fh:
                fh.write(text)
        with open(self.at("state", "users.txt"), "w", encoding="utf-8") as fh:
            fh.write("list")
        self.quietly(gw.install_service)

    def at(self, *parts):
        return os.path.join(self.top, *parts)

    def patch(self, mod, **what):
        for name, value in what.items():
            one = mock.patch.object(mod, name, value)
            one.start()
            self.addCleanup(one.stop)

    def asked(self, cmd, *_args, **_kw):
        if cmd[:2] != ["systemctl", "show"]:
            return ""
        return "\n\n".join("Id=%s\nLoadState=%s" % (name, "loaded" if os.path.exists(self.at("units", name)) else "not-found")
                           for name in cmd if name.endswith(".service"))

    def everything(self, new):
        new["radio"].update(id="3100000", call="N0CALL")
        for net in new["nets"]:
            net.update(on=True, password=net["password"] or "word")

    def quietly(self, work):
        with contextlib.redirect_stdout(io.StringIO()):
            work()

    def files(self):
        return {os.path.relpath(os.path.join(folder, name), self.top) for part in ("lib", "units", "state", "etc")
                for folder, _dirs, names in os.walk(self.at(part)) for name in names}

    def said(self):
        view = self.gw.status_view()
        return view["install"]["complete"], [net["text"] for net in view["nets"]]

    def full_update(self, codes=None):
        gw, im, ran = self.gw, self.im, []
        comp = next(c for c in im.COMPONENTS if c["category"] == "dmrgate")

        def cli(_path, flag, stoppable=True):
            ran.append(flag)
            self.quietly(gw.uninstall_service if flag == "--uninstall" else gw.install_service)
            return codes.pop(0) if codes else 0

        self.patch(im, _fu_run_cli=cli, script_has_self_uninstall=lambda path: True, installed_link=lambda comp: gw.INSTALL_BIN_PATH,
                   resolve_installed_target=lambda comp: gw.__file__, stage_installed_copy_if_missing=lambda comp: (True, "old.py", "", None),
                   service_user_stopped=lambda comp: False, _unit_enabled_state=lambda unit: "enabled", quiet_forget=lambda name: None,
                   prepare_install=lambda comp, path: None, _fu_wait_healthy=lambda *args, **kw: (True, "active"), FU_STABLE_SEC=0,
                   _fu_save=lambda: None, log_event=lambda *args: None)
        row = {"installed_version": "1.0", "version": "2.0", "status": "update", "note": ""}
        return im._fu_update_one(comp, row, "/x/new.py"), ran

    def test_a_full_update_keeps_the_hotspot(self):
        before, said = self.files(), self.said()
        self.assertTrue(said[0])
        self.assertEqual(len(said[1]), 2 + len(self.gw.BRIDGES))
        self.assertEqual(self.full_update(), (("updated", "v1.0 -> v2.0"), ["--install"]))
        self.assertEqual(self.files(), before)
        self.assertEqual(self.said(), said)
        self.assertNotIn("Not installed yet", said[1])

    def test_a_new_version_that_fails_keeps_the_hotspot_too(self):
        before = self.files()
        result, ran = self.full_update([1, 0])
        self.assertEqual((result[0], ran), ("skipped", ["--install", "--install"]))
        self.assertEqual(self.files(), before)

    def test_an_update_keeps_the_versions_for_a_roll_back(self):
        im, gw, folder = self.im, self.gw, self.at("library", "dmrgate")
        os.makedirs(folder, exist_ok=True)
        name = lambda number: "dmrgate_v0_%d_0_20261230.py" % number
        text = lambda number: b'VERSION = "0.%d.0"\n' % number
        for number in (37, 38, 39):
            with open(os.path.join(folder, name(number)), "wb") as fh:
                fh.write(text(number))
        entry = {"name": name(40), "category": "dmrgate", "glob": im._gh_kind_for_name(name(40))[1], "version": "0.40.0", "blob": "x", "size": len(text(40))}
        self.patch(im, ROLLBACK_LISTS={"dmrgate": gw.ROLL_PATH}, _gh_fetch_impl=lambda url, limit: text(40), _gh_entry_url=lambda entry: "x",
                   _gh_verify_content=lambda entry, data: None, _fetched_record=lambda entry: None, _gh_compare=lambda entry: entry, log_event=lambda *args: None)
        for keep, left in ((b"not json", [40]), (b'{"keep": 5}', [40]), (b"[]", [40])):
            os.makedirs(gw.ROLL_DIR, exist_ok=True)
            with open(gw.ROLL_PATH, "wb") as fh:
                fh.write(keep)
            self.assertEqual(im._kept_for_rollback("dmrgate"), set())
        self.assertEqual(im._kept_for_rollback("sysmon"), set())
        with open(gw.ROLL_PATH, "w", encoding="utf-8") as fh:
            fh.write('{"keep": ["%s", "%s"]}' % (name(38), name(39)))
        im._gh_group_update_bg(entry)
        self.assertEqual(sorted(os.listdir(folder)), [name(38), name(39), name(40)])
        os.remove(gw.ROLL_PATH)
        im._gh_group_update_bg(entry)
        self.assertEqual(os.listdir(folder), [name(40)])

    def test_an_uninstall_still_takes_the_hotspot_away(self):
        self.quietly(self.gw.uninstall_service)
        self.assertEqual(self.files(), {"etc/dmrgate.json"})
        self.quietly(self.gw.install_service)
        complete, said = self.said()
        self.assertFalse(complete)
        self.assertEqual(said.count("Not installed yet"), len(self.gw.BRIDGES))


if __name__ == "__main__":
    unittest.main()
