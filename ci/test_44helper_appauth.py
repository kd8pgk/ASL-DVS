import configparser
import glob
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="h44_appauth_")


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("h44_appauth_under_test", newest("44helper_v[0-9]*.py"))
H = importlib.util.module_from_spec(spec)
sys.modules["h44_appauth_under_test"] = H
spec.loader.exec_module(H)
H._cfg = configparser.ConfigParser()

OLD_SECTION = """[allstar-public]
exten => s,1,Ringing
\tsame => n,Set(RESP=${CURL(https://register.allstarlink.org/cgi-bin/authwebphone.pl?${CALLERID(name)})})
\tsame => n,GotoIf($["${RESP:0:1}" = "?"]?hangit)
\tsame => n,GotoIf($["${RESP:0:5}" != "OHYES"]?hangit)
\tsame => n,Set(CALLSIGN=${RESP:5})
\tsame => n,Set(NODENUM=${CALLERID(num)})
\tsame => n,Rpt(${NODENUM},X)
\tsame => n,Hangup

\t; hangup!
\tsame => n(hangit),Answer
\tsame => n,Hangup
"""

BEFORE = "[globals]\nNODE = 1999\n\n[radio-secure]\nexten => _1.,1,Hangup\n\n"
AFTER = "\n[telemetry]\nexten => s,1,Playback(x)\n"
OLD_FILE = BEFORE + OLD_SECTION + AFTER


def live_out(appauth):
    url = H._APPAUTH_URL if appauth else "register.allstarlink.org/cgi-bin/authwebphone.pl"
    return "[ Context 'allstar-public' created by 'pbx_config' ]\n  's' => 3. Set(RESP=${CURL(https://" + url + ")})\n"


class FakeAst:
    def __init__(self, live=True, curl=True, running=True, installed="2:22.10.1+asl3-3.10.9-1.deb12",
                 candidate="2:22.10.1+asl3-3.10.9-1.deb12", script=None):
        self.live, self.curl, self.running = live, curl, running
        self.installed, self.candidate, self.script = installed, candidate, script
        self.calls = []

    def __call__(self, argv, timeout=8, input_text=None):
        self.calls.append(list(argv))
        if argv[:2] == ["asterisk", "-rx"]:
            if not self.running:
                return 1, "Unable to connect to remote asterisk (does /var/run/asterisk/asterisk.ctl exist?)"
            if argv[2].startswith("dialplan show"):
                return 0, live_out(self.live)
            if argv[2].startswith("module show"):
                return 0, ("Module  Description\nfunc_curl.so  Load external URL  Running  core\n1 modules loaded"
                           if self.curl else "Module  Description\n0 modules loaded")
        if argv[0] == "dpkg-query" and "-f=${Version}" in argv:
            return (0, self.installed) if self.installed else (1, "no packages found")
        if argv[0] == "dpkg-query":
            return 0, "asl3\tii \nasl3-asterisk\tii \nasl3-asterisk-config\tii \nasl3-old\trc \n"
        if argv[:2] == ["apt-cache", "policy"]:
            return 0, f"{argv[2]}:\n  Installed: {self.installed}\n  Candidate: {self.candidate or '(none)'}\n"
        if self.script and argv[0] == self.script:
            return self.script_run(argv)
        return 127, "not found"


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=WORK)
        self.ext = os.path.join(self.dir, "extensions.conf")
        with open(self.ext, "w") as f:
            f.write(OLD_FILE)
        os.chmod(self.ext, 0o640)
        self.ast = FakeAst()
        mock.patch.object(H, "_APPAUTH_EXT", self.ext).start()
        mock.patch.object(H, "_APPAUTH_STATE", os.path.join(self.dir, "state", "appauth.json")).start()
        mock.patch.object(H, "_APPAUTH_SCRIPT", os.path.join(self.dir, "no-such-script")).start()
        mock.patch.object(H, "_half_q", self.ast).start()
        mock.patch.object(H, "_appauth_reach", return_value={"ok": True, "stage": "tls", "note": ""}).start()
        self.reloads = []
        mock.patch.object(H, "_run_argv", side_effect=lambda a, timeout=20: self.reloads.append(a) or
                          {"success": True, "returncode": 0, "output": ""}).start()
        mock.patch.object(H.os, "geteuid", return_value=0).start()

    def tearDown(self):
        mock.patch.stopall()
        shutil.rmtree(self.dir, ignore_errors=True)

    def text(self):
        with open(self.ext) as f:
            return f.read()

    def mark_step_a(self):
        H._appauth_state_write({"pkg_update_at": "2026-12-14 10:00:00"})


class Parse(unittest.TestCase):
    def test_old_and_new_sections(self):
        self.assertEqual(H._appauth_section_state(OLD_FILE), {"found": True, "appauth": False, "legacy": True})
        new = H._appauth_section_state(BEFORE + H._APPAUTH_CONTEXT + AFTER)
        self.assertEqual(new, {"found": True, "appauth": True, "legacy": False})
        self.assertEqual(H._appauth_section_state(BEFORE + AFTER)["found"], False)

    def test_a_commented_out_url_does_not_count(self):
        text = OLD_FILE.replace("exten => s,1,Ringing",
                                "exten => s,1,Ringing\n;\tsame => n,Set(RESP=${CURL(https://" + H._APPAUTH_URL + ")})")
        self.assertFalse(H._appauth_section_state(text)["appauth"])

    def test_the_url_in_another_context_does_not_count(self):
        text = OLD_FILE + "\n[other]\nexten => s,1,Set(R=${CURL(https://" + H._APPAUTH_URL + ")})\n"
        self.assertFalse(H._appauth_section_state(text)["appauth"])

    def test_replace_changes_only_the_section(self):
        new = H._appauth_replaced(OLD_FILE, H._APPAUTH_CONTEXT)
        self.assertTrue(new.startswith(BEFORE))
        self.assertTrue(new.endswith(AFTER))
        self.assertIn(H._APPAUTH_CONTEXT.rstrip("\n") + "\n" + AFTER, new)
        self.assertNotIn("authwebphone", new)
        self.assertEqual(H._appauth_replaced(new, H._APPAUTH_CONTEXT), new)
        self.assertIsNone(H._appauth_replaced(BEFORE + AFTER, H._APPAUTH_CONTEXT))

    def test_the_built_in_context_is_the_asl3_one(self):
        c = H._APPAUTH_CONTEXT
        self.assertIn("same => n,Set(RESP=${CURL(https://api.allstarlink.org/v1/appauth/validate?t=${TOKEN}&u=${CALLSIGN})})", c)
        self.assertIn("same => n,GotoIf($[\"${RCALLSIGN}\" != \"${CALLSIGN}\"]?hangit)", c)
        self.assertNotIn("|", c)
        self.assertNotIn("authwebphone", c)

    def test_asl3_versions(self):
        self.assertEqual(H._appauth_asl3_ver("2:22.10.1+asl3-3.10.9-1.deb12"), (3, 10, 9))
        self.assertLess(H._appauth_asl3_ver("2:22.10.1+asl3-3.10.8-1.deb12"), H._APPAUTH_MIN)
        self.assertGreater(H._appauth_asl3_ver("2:22.10.1+asl3-3.11.0-1.deb12"), H._APPAUTH_MIN)
        self.assertIsNone(H._appauth_asl3_ver(""))

    def test_deadlines(self):
        d = H._appauth_deadlines(date(2026, 12, 14))
        self.assertEqual([x["date"] for x in d], ["2027-06-03", "2027-12-06"])
        self.assertEqual(d[0]["days_left"], (date(2027, 6, 3) - date(2026, 12, 14)).days)

    def test_update_command_is_a_package_job(self):
        cmd = H._appauth_update_cmd(["asl3", "asl3-asterisk-config"])
        self.assertTrue(H._is_apt_mutating(cmd))
        self.assertIn("--only-upgrade", cmd)
        self.assertIn("--force-confold", cmd)
        self.assertIn("--force-confdef", cmd)
        self.assertNotIn("curl", cmd)
        self.assertNotIn("hotfix", cmd)


class Status(Case):
    def test_old_file_needs_update_and_fix_is_not_offered_before_step_a(self):
        self.ast.live = False
        s = H.action_appauth_status()
        self.assertEqual(s["verdict"], "update")
        self.assertTrue(s["file"]["legacy"])
        self.assertFalse(s["offer_fix"])
        self.mark_step_a()
        self.assertTrue(H.action_appauth_status()["offer_fix"])

    def test_ready(self):
        with open(self.ext, "w") as f:
            f.write(BEFORE + H._APPAUTH_CONTEXT + AFTER)
        s = H.action_appauth_status()
        self.assertEqual(s["verdict"], "ready")
        self.assertFalse(s["offer_fix"])
        self.assertTrue(s["pkg"]["installed_ok"])

    def test_reload_needed_when_the_file_is_new_but_asterisk_is_not(self):
        with open(self.ext, "w") as f:
            f.write(BEFORE + H._APPAUTH_CONTEXT + AFTER)
        self.ast.live = False
        self.assertEqual(H.action_appauth_status()["verdict"], "reload")

    def test_asterisk_down_still_reads_the_file(self):
        with open(self.ext, "w") as f:
            f.write(BEFORE + H._APPAUTH_CONTEXT + AFTER)
        self.ast.running = False
        s = H.action_appauth_status()
        self.assertEqual(s["verdict"], "ready")
        self.assertFalse(s["live"]["known"])

    def test_no_func_curl_is_a_problem(self):
        with open(self.ext, "w") as f:
            f.write(BEFORE + H._APPAUTH_CONTEXT + AFTER)
        self.ast.curl = False
        self.assertEqual(H.action_appauth_status()["verdict"], "problem")

    def test_unreadable_file(self):
        os.unlink(self.ext)
        self.assertEqual(H.action_appauth_status()["verdict"], "problem")

    def test_old_package(self):
        self.ast.installed = self.ast.candidate = "2:22.10.1+asl3-3.10.8-1.deb12"
        p = H.action_appauth_status()["pkg"]
        self.assertFalse(p["installed_ok"])
        self.assertFalse(p["candidate_ok"])

    def test_section_in_an_include(self):
        inc = os.path.join(self.dir, "custom")
        os.makedirs(inc)
        with open(os.path.join(inc, "public.conf"), "w") as f:
            f.write(H._APPAUTH_CONTEXT)
        with open(self.ext, "w") as f:
            f.write(BEFORE + "#include custom/*.conf\n" + AFTER)
        fc = H._appauth_file_check()
        self.assertTrue(fc["appauth"])
        self.assertTrue(fc["where"].endswith("public.conf"))

    def test_not_an_asl3_node_is_not_needed(self):
        self.ast.installed = ""
        s = H.action_appauth_status()
        self.assertEqual(s["verdict"], "none")
        self.assertIn("not an ASL3 node", s["reason"])
        os.unlink(self.ext)
        self.assertEqual(H.action_appauth_status()["verdict"], "none")

    def test_no_public_context_is_not_needed(self):
        with open(self.ext, "w") as f:
            f.write(BEFORE + AFTER)
        s = H.action_appauth_status()
        self.assertEqual(s["verdict"], "none")
        self.assertFalse(s["offer_fix"])

    def test_reach_is_skipped_on_request(self):
        H.action_appauth_status(reach=False)
        H._appauth_reach.assert_not_called()


class Actions(Case):
    def act(self, action):
        return H._dispatch_appauth_action({"action": action})

    def test_root_is_needed(self):
        H.os.geteuid.return_value = 1000
        for a in ("update", "reload", "preview", "fix", "undo"):
            r = self.act(a)
            self.assertFalse(r["success"], a)
            self.assertIn("message", r)
        self.assertEqual(self.text(), OLD_FILE)

    def test_unknown_action(self):
        r = self.act("rm")
        self.assertFalse(r["success"])
        self.assertIn("message", r)

    def test_fix_and_preview_wait_for_step_a(self):
        for a in ("preview", "fix"):
            r = self.act(a)
            self.assertFalse(r["success"])
            self.assertIn("first", r["message"])
        self.assertEqual(self.text(), OLD_FILE)

    def test_update_starts_a_package_job_and_records_it(self):
        with mock.patch.object(H, "_masked_gate", return_value=None), \
                mock.patch.object(H, "_pkg_health_gate", return_value=None), \
                mock.patch.object(H, "_start_unit_job", return_value={"job_key": "appauth_update", "status": "running"}) as job:
            r = self.act("update")
        self.assertEqual(r["job_key"], "appauth_update")
        key, cmd = job.call_args[0]
        self.assertEqual(key, "appauth_update")
        self.assertIn(" asl3 asl3-asterisk asl3-asterisk-config ", cmd + " ")
        self.assertNotIn("asl3-old", cmd)
        self.assertTrue(H._appauth_state_read().get("pkg_update_at"))

    def test_update_in_quiet_mode(self):
        with mock.patch.object(H, "_masked_gate", return_value=None), \
                mock.patch.object(H, "_pkg_health_gate", return_value=None), \
                mock.patch.object(H, "_start_unit_job", return_value={"job_key": "appauth_update", "status": "running"}) as job:
            H._dispatch_appauth_action({"action": "update", "quiet": True})
        self.assertTrue(job.call_args.kwargs.get("quiet"))
        self.assertTrue(job.call_args.kwargs.get("low_priority"))

    def test_update_respects_the_package_gates(self):
        gate = {"success": False, "status": "done", "output": "dpkg is busy", "message": "dpkg is busy"}
        with mock.patch.object(H, "_masked_gate", return_value=None), \
                mock.patch.object(H, "_pkg_health_gate", return_value=gate), \
                mock.patch.object(H, "_start_unit_job") as job:
            self.assertEqual(self.act("update"), gate)
        job.assert_not_called()
        self.assertFalse(H._appauth_state_read())

    def test_reload(self):
        r = self.act("reload")
        self.assertTrue(r["success"])
        self.assertEqual(self.reloads, [["asterisk", "-rx", "dialplan reload"]])

    def test_preview_writes_nothing(self):
        self.mark_step_a()
        r = self.act("preview")
        self.assertTrue(r["success"])
        self.assertEqual(r["method"], "replace")
        self.assertIn("+\tsame => n,Set(RESP=${CURL(https://api.allstarlink.org/v1/appauth/validate", r["output"])
        self.assertEqual(self.text(), OLD_FILE)

    def test_fix_then_undo(self):
        self.mark_step_a()
        r = self.act("fix")
        self.assertTrue(r["success"], r)
        new = self.text()
        self.assertTrue(H._appauth_section_state(new)["appauth"])
        self.assertTrue(new.startswith(BEFORE) and new.endswith(AFTER))
        self.assertEqual(os.stat(self.ext).st_mode & 0o777, 0o640)
        with open(self.ext + ".44helper-bak") as f:
            self.assertEqual(f.read(), OLD_FILE)
        self.assertIn(["asterisk", "-rx", "dialplan reload"], self.reloads)
        self.assertTrue(H.action_appauth_status()["backup"])
        r = self.act("undo")
        self.assertTrue(r["success"])
        self.assertEqual(self.text(), OLD_FILE)
        self.assertFalse(os.path.exists(self.ext + ".44helper-bak"))
        self.assertFalse(self.act("undo")["success"])

    def test_fix_keeps_bytes_that_are_not_utf8(self):
        self.mark_step_a()
        raw = OLD_FILE.encode().replace(b"[globals]", b"[globals]\n; caf\xe9 \xff")
        with open(self.ext, "wb") as f:
            f.write(raw)
        self.assertTrue(self.act("fix")["success"])
        with open(self.ext + ".44helper-bak", "rb") as f:
            self.assertEqual(f.read(), raw)
        with open(self.ext, "rb") as f:
            self.assertIn(b"; caf\xe9 \xff", f.read())
        self.assertTrue(self.act("undo")["success"])
        with open(self.ext, "rb") as f:
            self.assertEqual(f.read(), raw)

    def test_undo_warns_about_later_changes(self):
        self.mark_step_a()
        self.assertTrue(self.act("fix")["success"])
        self.assertFalse(H.action_appauth_status()["changed_since_fix"])
        with open(self.ext, "a") as f:
            f.write("\n[later]\nexten => s,1,Hangup\n")
        self.assertTrue(H.action_appauth_status()["changed_since_fix"])
        self.assertTrue(self.act("undo")["success"])
        s = H.action_appauth_status()
        self.assertFalse(s["backup"] or s["changed_since_fix"])

    def test_fix_in_an_include_lets_the_asl3_tool_keep_its_copy(self):
        self.mark_step_a()
        inc = os.path.join(self.dir, "public.conf")
        with open(inc, "w") as f:
            f.write(OLD_SECTION)
        with open(self.ext, "w") as f:
            f.write(BEFORE + "#include public.conf\n" + AFTER)
        script = os.path.join(self.dir, "asl3-appauth-update")
        with open(script, "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(script, 0o755)

        def run(argv):
            with open(inc) as f:
                t = f.read()
            with open(inc + ".pre-appauth", "w") as f:
                f.write(t)
            with open(inc, "w") as f:
                f.write(H._APPAUTH_CONTEXT)
            return 0, "updated"
        self.ast.script = script
        self.ast.script_run = run
        with mock.patch.object(H, "_APPAUTH_SCRIPT", script):
            r = self.act("fix")
        self.assertTrue(r["success"], r)
        self.assertIn([script, self.ext], self.ast.calls)
        self.assertIn(".pre-appauth", r["output"])

    def test_fix_uses_the_package_copy_when_it_has_appauth(self):
        self.mark_step_a()
        dist = H._APPAUTH_CONTEXT.replace("Wait(3)", "Wait(2)")
        with open(self.ext + ".dpkg-dist", "w") as f:
            f.write(BEFORE + dist + AFTER)
        self.assertTrue(H.action_appauth_status()["dist_appauth"])
        r = self.act("fix")
        self.assertTrue(r["success"])
        self.assertIn("dpkg-dist", r["output"])
        self.assertIn("Wait(2)", self.text())

    def test_fix_prefers_the_asl3_tool(self):
        self.mark_step_a()
        script = os.path.join(self.dir, "asl3-appauth-update")
        with open(script, "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(script, 0o755)

        def run(argv):
            if "--dry-run" in argv:
                return 0, "--- a\n+++ b\n+ same => n,Set(RESP=${CURL(https://" + H._APPAUTH_URL + ")})\n"
            with open(self.ext) as f:
                t = f.read()
            with open(self.ext, "w") as f:
                f.write(t.replace("https://register.allstarlink.org/cgi-bin/authwebphone.pl?${CALLERID(name)}",
                                  "https://" + H._APPAUTH_URL + "?t=${TOKEN}&u=${CALLSIGN}"))
            return 0, "asl3-appauth-update: updated " + self.ext
        self.ast.script = script
        self.ast.script_run = run
        with mock.patch.object(H, "_APPAUTH_SCRIPT", script):
            p = self.act("preview")
            self.assertEqual(p["method"], "script")
            self.assertEqual(self.text(), OLD_FILE)
            r = self.act("fix")
        self.assertTrue(r["success"], r)
        self.assertIn("asl3-appauth-update (exit 0)", r["output"])
        self.assertNotIn("Replaced the [allstar-public] context", r["output"])
        self.assertIn([script, "--no-backup", self.ext], self.ast.calls)

    def test_fix_falls_back_when_the_asl3_tool_cannot(self):
        self.mark_step_a()
        script = os.path.join(self.dir, "asl3-appauth-update")
        with open(script, "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(script, 0o755)
        self.ast.script = script
        self.ast.script_run = lambda argv: (1, "asl3-appauth-update: WARNING: manual review needed")
        with mock.patch.object(H, "_APPAUTH_SCRIPT", script):
            r = self.act("fix")
        self.assertTrue(r["success"], r)
        self.assertIn("Replaced the [allstar-public] context", r["output"])
        self.assertTrue(H._appauth_section_state(self.text())["appauth"])

    def test_fix_adds_no_context_when_there_is_none(self):
        self.mark_step_a()
        with open(self.ext, "w") as f:
            f.write(BEFORE + AFTER)
        r = self.act("fix")
        self.assertFalse(r["success"])
        self.assertEqual(self.text(), BEFORE + AFTER)

    def test_fix_does_nothing_when_ready(self):
        self.mark_step_a()
        with open(self.ext, "w") as f:
            f.write(BEFORE + H._APPAUTH_CONTEXT + AFTER)
        r = self.act("fix")
        self.assertTrue(r["success"])
        self.assertFalse(os.path.exists(self.ext + ".44helper-bak"))


class Routes(unittest.TestCase):
    def test_routes_are_registered(self):
        self.assertIn("/api/appauth/status", H._GET_ROUTES)
        self.assertIn("/api/appauth/action", H._POST_JSON)
        self.assertNotIn("/api/appauth/action", H._POST_NO_BODY)


class Bundle(unittest.TestCase):
    def test_the_pi02w_bundle_has_the_appauth_context(self):
        base = os.path.join(ROOT, "configs", "pi02w")
        with open(os.path.join(base, "manifest.json")) as f:
            man = json.load(f)
        entry = [x for x in man["files"] if x["path"] == "/etc/asterisk/extensions.conf"][0]
        with open(os.path.join(base, entry["file"]), "rb") as f:
            data = f.read()
        self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])
        self.assertEqual(len(data), entry["size"])
        text = data.decode()
        self.assertEqual(H._appauth_section_state(text), {"found": True, "appauth": True, "legacy": False})
        lines = text.splitlines()
        a, b = H._appauth_span(lines)
        while not lines[b - 1].strip():
            b -= 1
        self.assertEqual("\n".join(lines[a:b]) + "\n", H._APPAUTH_CONTEXT)


PAGE_JS = r"""
import { createRequire } from "module";
import { readFileSync } from "fs";
const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const require = createRequire(import.meta.url);
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({skip: "no playwright"})); process.exit(0); }
let browser;
try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({skip: "no browser: " + e.message.slice(0, 200)})); process.exit(0); }
const out = { sizes: {}, errors: [] };
for (const [w, h] of input.sizes) {
  const r = {};
  for (const name of ["update", "offer", "ready", "none", "unreached"]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h } });
    const page = await ctx.newPage();
    page.on("pageerror", (e) => out.errors.push(name + ": " + String(e.message || e)));
    await page.route("**/*", async (route) => {
      const u = new URL(route.request().url());
      if (u.pathname === "/") return route.fulfill({ status: 200, contentType: "text/html", body: input.html });
      if (u.pathname === "/api/appauth/status") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(input.status[name]) });
      if (u.pathname === "/api/update/script") return route.fulfill({ status: 200, contentType: "application/json", body: "[]" });
      if (u.pathname === "/api/update/status") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ upgradable: [], held: [], reboot_required: false, checked_at: "now" }) });
      if (u.pathname === "/api/action_status") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ status: "unknown" }) });
      if (u.pathname.startsWith("/api/")) return route.fulfill({ status: 200, contentType: "application/json", body: "{}" });
      return route.fulfill({ status: 404, body: "" });
    });
    await page.goto("http://node.test/");
    await page.waitForTimeout(500);
    await page.evaluate(() => { clickTab("update"); refreshUpdate(); });
    await page.waitForFunction(() => document.getElementById("aa-pill").textContent !== "Checking…", null, { timeout: 5000 });
    await page.waitForTimeout(100);
    r[name] = await page.evaluate(() => {
      const card = document.getElementById("aa-card");
      const shown = (id) => document.getElementById(id).style.display !== "none";
      const b = card.getBoundingClientRect();
      return {
        slot: card.parentNode.id,
        pill: document.getElementById("aa-pill").textContent,
        rows: document.querySelectorAll("#aa-checks .ov-finding").length,
        dates: document.getElementById("aa-dates").textContent,
        update: shown("aa-update-btn"), quiet: shown("aa-quiet-lbl"), reload: shown("aa-reload-btn"), fix: shown("aa-fix-btn"),
        preview: shown("aa-preview-btn"), undo: shown("aa-undo-btn"),
        overflow: Math.round(b.right - window.innerWidth),
        inner: card.scrollWidth - card.clientWidth,
        docWide: document.documentElement.scrollWidth - window.innerWidth,
      };
    });
    if (name === "update") {
      await page.evaluate(() => { _termEnsureBox().classList.add("open"); });
      await page.waitForTimeout(100);
      r.term = await page.$eval("#term-box .term-panel", (el) => { const b = el.getBoundingClientRect(); return { l: b.left, t: b.top, r: window.innerWidth - b.right, b: window.innerHeight - b.bottom }; });
    }
    await ctx.close();
  }
  out.sizes[w + "x" + h] = r;
}
await browser.close();
console.log(JSON.stringify(out));
"""


def fake_status(verdict, offer=False, backup=False):
    return {"verdict": verdict, "checked_at": "2026-12-14 10:00:00",
            "file": {"readable": True, "found": True, "appauth": verdict == "ready", "legacy": verdict != "ready",
                     "path": "/etc/asterisk/extensions.conf", "where": "/etc/asterisk/extensions.conf"},
            "live": {"known": True, "appauth": verdict == "ready"}, "curl": {"known": True, "loaded": True},
            "reach": {"ok": True}, "pkg": {"installed": "2:22.10.1+asl3-3.10.8-1.deb12", "candidate": "2:22.10.1+asl3-3.10.9-1.deb12",
                                           "installed_ok": verdict == "ready", "candidate_ok": True},
            "pkg_update_at": "2026-12-14 09:00:00" if offer else "", "offer_fix": offer, "backup": backup,
            "dist_appauth": False, "script": False, "deadlines": H._appauth_deadlines(date(2026, 12, 14))}


class PageInBrowser(unittest.TestCase):
    def test_card_moves_and_stays_on_screen(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        d = tempfile.mkdtemp(dir=WORK)
        script = os.path.join(d, "page.mjs")
        with open(script, "w") as f:
            f.write(PAGE_JS)
        arg = {"mod": os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or "", "html": H.render_page(H._cfg),
               "status": {"update": fake_status("update"), "offer": fake_status("update", offer=True, backup=True),
                          "ready": fake_status("ready"), "none": fake_status("none"),
                          "unreached": dict(fake_status("ready"), reach={"ok": False, "note": "Name lookup failed"})},
               "sizes": [[320, 480], [900, 560], [1280, 800]]}
        arg_file = os.path.join(d, "page.json")
        with open(arg_file, "w") as f:
            json.dump(arg, f)
        p = subprocess.run([node, script, arg_file], capture_output=True, text=True, timeout=240, cwd=d)
        lines = [ln for ln in p.stdout.splitlines() if ln.startswith("{")]
        self.assertTrue(lines, p.stdout + p.stderr)
        res = json.loads(lines[-1])
        if "skip" in res:
            self.skipTest(res["skip"])
        self.assertEqual(res["errors"], [])
        for size, r in res["sizes"].items():
            u, o, ready = r["update"], r["offer"], r["ready"]
            self.assertEqual((u["slot"], u["pill"]), ("aa-top", "Needs update"), size)
            self.assertTrue(u["update"] and u["quiet"] and not u["fix"] and not u["preview"] and not u["undo"], (size, u))
            self.assertEqual((r["unreached"]["slot"], r["unreached"]["pill"]), ("aa-bottom", "Ready, server not reached"), size)
            n = r["none"]
            self.assertEqual((n["slot"], n["pill"]), ("aa-bottom", "Not needed"), size)
            self.assertFalse(n["update"] or n["quiet"] or n["fix"], size)
            self.assertTrue(o["fix"] and o["preview"] and o["undo"], (size, o))
            self.assertEqual((ready["slot"], ready["pill"]), ("aa-bottom", "Ready"), size)
            self.assertFalse(ready["update"] or ready["fix"] or ready["reload"], size)
            self.assertIn("2027-06-03", u["dates"])
            self.assertIn("2027-12-06", u["dates"])
            self.assertGreaterEqual(u["rows"], 5, size)
            for x in (u, o, ready, n):
                self.assertLessEqual(x["overflow"], 0, size)
                self.assertLessEqual(x["inner"], 0, size)
            for edge in ("l", "t", "r", "b"):
                self.assertGreaterEqual(round(r["term"][edge]), 8, f"{size} term {edge}: {r['term']}")


def tearDownModule():
    shutil.rmtree(WORK, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
