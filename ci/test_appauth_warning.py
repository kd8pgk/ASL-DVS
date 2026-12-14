import ast
import datetime
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="appauth_warn_")


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


CONFIO = load("aw_confio", os.path.join(ROOT, "shared", "confio.py"))
SM = load("aw_sysmon", newest("sysmon_pi02w_v[0-9]*.py"))
NC = load("aw_nodecontrol", newest("nodecontrol_pi02w_v[0-9]*.py"))

OLD = """[radio-secure]
exten => _1.,1,Hangup

[allstar-public]
exten => s,1,Ringing
\tsame => n,Set(RESP=${CURL(https://register.allstarlink.org/cgi-bin/authwebphone.pl?${CALLERID(name)})})
\tsame => n,Hangup

[telemetry]
exten => s,1,Hangup
"""
NEW = OLD.replace("https://register.allstarlink.org/cgi-bin/authwebphone.pl?${CALLERID(name)}",
                  "https://api.allstarlink.org/v1/appauth/validate?t=${TOKEN}&u=${CALLSIGN}")


class State(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=WORK)
        self.conf = os.path.join(self.dir, "extensions.conf")
        self.pkg = os.path.join(self.dir, "asl3-asterisk-config.list")
        open(self.pkg, "w").close()

    def state(self, text, pkg=True):
        with open(self.conf, "w") as f:
            f.write(text)
        return CONFIO.appauth_state(self.conf, self.pkg if pkg else self.pkg + ".none", datetime.date(2026, 12, 14))

    def test_old_ready_and_none(self):
        self.assertEqual(self.state(OLD)["state"], "old")
        self.assertEqual(self.state(NEW)["state"], "ready")
        self.assertEqual(self.state(OLD, pkg=False)["state"], "none")
        self.assertEqual(self.state("[globals]\n")["state"], "none")
        os.unlink(self.conf)
        self.assertEqual(CONFIO.appauth_state(self.conf, self.pkg)["state"], "none")

    def test_comments_and_other_contexts_do_not_count(self):
        text = OLD.replace("exten => s,1,Ringing",
                           "exten => s,1,Ringing\n;\tsame => n,Set(R=${CURL(https://api.allstarlink.org/v1/appauth/validate)})")
        self.assertEqual(self.state(text)["state"], "old")
        text = OLD + "[other]\nexten => s,1,Set(R=${CURL(https://api.allstarlink.org/v1/appauth/validate)})\n"
        self.assertEqual(self.state(text)["state"], "old")

    def test_a_trailing_comment_keeps_the_line(self):
        text = NEW.replace("&u=${CALLSIGN})})", "&u=${CALLSIGN})}) ; AppAuth")
        self.assertEqual(self.state(text)["state"], "ready")

    def test_deadlines(self):
        d = self.state(OLD)["deadlines"]
        self.assertEqual([x["date"] for x in d], ["2027-06-03", "2027-12-06"])
        self.assertEqual(d[0]["days_left"], 171)
        self.assertEqual(d[1]["days_left"], 357)

    def test_44helper_agrees_on_the_bundle(self):
        h = load("aw_44helper", newest("44helper_v[0-9]*.py"))
        with open(os.path.join(ROOT, "configs", "pi02w", "files", "etc", "asterisk", "extensions.conf")) as f:
            text = f.read()
        self.assertEqual(self.state(text)["state"], "ready")
        self.assertTrue(h._appauth_section_state(text)["appauth"])

    def test_both_tools_carry_the_shared_copy(self):
        ref = open(os.path.join(ROOT, "shared", "confio.py")).read()

        def fn(text):
            tree = ast.parse(text)
            return next(ast.get_source_segment(text, n) for n in tree.body
                        if isinstance(n, ast.FunctionDef) and n.name == "appauth_state")
        for mod in (SM, NC):
            with open(mod.__file__, encoding="utf-8") as fh:
                self.assertEqual(fn(fh.read()), fn(ref), mod.__file__)


class FakeHandler:
    def __init__(self):
        self.sent = []

    def send_json(self, data, status=200, extra_headers=None):
        self.sent.append(data)


class Routes(unittest.TestCase):
    def test_sysmon_overview_carries_the_state(self):
        h = FakeHandler()
        fake = {"state": "old", "deadlines": []}
        with mock.patch.object(SM, "appauth_state", return_value=fake), \
                mock.patch.object(SM, "_tunnel_card_info", return_value=None), \
                mock.patch.object(SM, "_overview_groups", create=True, return_value=[]):
            try:
                SM._route_overview(h)
            except Exception as e:
                self.skipTest(f"overview needs a node: {e}")
        self.assertEqual(h.sent[-1]["appauth"], fake)

    def test_nodecontrol_route(self):
        self.assertIn("/api/appauth", NC._GET_ROUTES)
        h = FakeHandler()
        with mock.patch.object(NC, "appauth_state", return_value={"state": "ready", "deadlines": []}):
            NC._GET_ROUTES["/api/appauth"](h)
        self.assertEqual(h.sent[-1], {"state": "ready", "deadlines": [], "ok": True})


PAGE_JS = r"""
import { createRequire } from "module";
import { readFileSync } from "fs";
const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const require = createRequire(import.meta.url);
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({skip: "no playwright"})); process.exit(0); }
let browser;
try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({skip: "no browser: " + e.message.slice(0, 200)})); process.exit(0); }
const out = { sm: {}, nc: {}, errors: [] };
const tools = { ok: true, tools: { "44helper": { port: 9444, scheme: "http" } } };
const deadlines = [{ date: "2027-06-03", label: "Old web-phone apps stop working", days_left: 171 },
                   { date: "2027-12-06", label: "Nodes without AppAuth stop accepting apps", days_left: 357 }];
function page404(route) { return route.fulfill({ status: 404, body: "" }); }
for (const [w, h] of input.sizes) {
  const key = w + "x" + h;
  out.sm[key] = {}; out.nc[key] = {};
  for (const state of ["old", "ready"]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h } });
    const page = await ctx.newPage();
    page.on("pageerror", (e) => out.errors.push("sysmon " + state + ": " + String(e.message || e)));
    await page.route("**/*", async (route) => {
      const u = new URL(route.request().url());
      if (u.pathname === "/") return route.fulfill({ status: 200, contentType: "text/html", body: input.sm_html });
      if (u.pathname === "/api/overview") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, groups: [{ group: "Radio", services: [] }], tunnel: null, appauth: { state, deadlines } }) });
      if (u.pathname === "/api/tools") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(tools) });
      if (u.pathname === "/api/config") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, ui: { enabled_tabs: input.sm_tabs } }) });
      if (u.pathname.startsWith("/api/")) return route.fulfill({ status: 200, contentType: "application/json", body: '{"ok":true}' });
      return page404(route);
    });
    await page.goto("http://node.test/");
    await page.waitForTimeout(900);
    await page.evaluate(() => loadOverview());
    await page.waitForTimeout(400);
    out.sm[key][state] = await page.evaluate(() => {
      const c = document.getElementById("ov-appauth");
      if (!c) return { shown: false };
      const b = c.getBoundingClientRect();
      const a = document.getElementById("ov-appauth-link");
      const first = document.querySelector("#ov-content .ov-card");
      return { shown: true, first: first === c, link: a.href, right: Math.round(window.innerWidth - b.right), inner: c.scrollWidth - c.clientWidth, text: c.textContent };
    });
    await ctx.close();
  }
  for (const state of ["old", "ready"]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h } });
    const page = await ctx.newPage();
    page.on("pageerror", (e) => out.errors.push("nodecontrol " + state + ": " + String(e.message || e)));
    await page.route("**/*", async (route) => {
      const u = new URL(route.request().url());
      if (u.pathname === "/") return route.fulfill({ status: 200, contentType: "text/html", body: input.nc_html });
      if (u.pathname === "/api/appauth") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, state, deadlines }) });
      if (u.pathname === "/api/tools") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(tools) });
      if (u.pathname.startsWith("/api/")) return route.fulfill({ status: 200, contentType: "application/json", body: '{"ok":true}' });
      return page404(route);
    });
    await page.goto("http://node.test/");
    await page.waitForTimeout(1200);
    const bar = async () => page.evaluate(() => {
      const el = document.getElementById("appauth-bar");
      const shown = !el.classList.contains("hidden") && el.getClientRects().length > 0;
      const b = el.getBoundingClientRect();
      return { shown, link: document.getElementById("appauth-link").href, days: document.getElementById("appauth-days").textContent,
               left: Math.round(b.left), right: Math.round(window.innerWidth - b.right), inner: el.scrollWidth - el.clientWidth,
               docWide: document.documentElement.scrollWidth - window.innerWidth };
    });
    const r = await bar();
    if (state === "old") {
      await page.click("#appauth-bar .aa-hide");
      r.afterHide = (await bar()).shown;
      await page.evaluate(() => appAuthCheck());
      await page.waitForTimeout(200);
      r.afterRecheck = (await bar()).shown;
      await page.evaluate(() => { localStorage.setItem("ndc_appauth_hidden_until", String(Date.now() - 1)); appAuthCheck(); });
      await page.waitForTimeout(200);
      r.afterExpiry = (await bar()).shown;
      const long = "A long line of text that must wrap inside the popup box and make it scroll when the window is small. ".repeat(40);
      r.boxes = {};
      for (const [ov, box] of [["modal-overlay", "modal-box"], ["err-modal-overlay", "err-modal-box"], ["working-overlay", "working-box"],
                               ["wfm-shutdown-overlay", "wfm-shutdown-box"], ["ph-dlg-overlay", "ph-dlg-box"],
                               ["pt-kp-overlay", "pt-kp-box"], ["pt-rep-overlay", "pt-rep-box"]]) {
        await page.evaluate(([ov, box, long]) => {
          document.querySelectorAll(".open").forEach((e) => { if (/overlay$/.test(e.id)) e.classList.remove("open"); });
          const d = document.createElement("div"); d.textContent = long; d.className = "aw-long";
          document.getElementById(box).appendChild(d);
          document.getElementById(ov).classList.add("open");
        }, [ov, box, long]);
        await page.waitForTimeout(120);
        r.boxes[box] = await page.evaluate((box) => { const b = document.getElementById(box).getBoundingClientRect();
          return { l: b.left, t: b.top, r: window.innerWidth - b.right, b: window.innerHeight - b.bottom }; }, box);
      }
    }
    out.nc[key][state] = r;
    await ctx.close();
  }
}
await browser.close();
console.log(JSON.stringify(out));
"""


class PageInBrowser(unittest.TestCase):
    def test_warnings_show_only_when_old_and_stay_on_screen(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        d = tempfile.mkdtemp(dir=WORK)
        script = os.path.join(d, "page.mjs")
        with open(script, "w") as f:
            f.write(PAGE_JS)
        arg = {"mod": os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or "",
               "sm_html": SM._HTML_BYTES.decode(), "sm_tabs": [t for t in SM._ALL_TABS if t != "zello"],
               "nc_html": NC._HTML_BYTES.decode(), "sizes": [[320, 480], [900, 560], [1280, 800]]}
        arg_file = os.path.join(d, "page.json")
        with open(arg_file, "w") as f:
            json.dump(arg, f)
        p = subprocess.run([node, script, arg_file], capture_output=True, text=True, timeout=300, cwd=d)
        lines = [ln for ln in p.stdout.splitlines() if ln.startswith("{")]
        self.assertTrue(lines, p.stdout + p.stderr)
        res = json.loads(lines[-1])
        if "skip" in res:
            self.skipTest(res["skip"])
        self.assertEqual(res["errors"], [])
        for size in res["sm"]:
            old, ready = res["sm"][size]["old"], res["sm"][size]["ready"]
            self.assertTrue(old["shown"] and old["first"], (size, old))
            self.assertEqual(old["link"], "http://node.test:9444/", size)
            self.assertIn("2027-12-06", old["text"])
            self.assertGreaterEqual(old["right"], 0, size)
            self.assertLessEqual(old["inner"], 0, size)
            self.assertFalse(ready["shown"], size)
            old, ready = res["nc"][size]["old"], res["nc"][size]["ready"]
            self.assertTrue(old["shown"], (size, old))
            self.assertEqual(old["link"], "http://node.test:9444/", size)
            self.assertIn("2027-06-03", old["days"])
            self.assertFalse(old["afterHide"] or old["afterRecheck"], size)
            self.assertTrue(old["afterExpiry"], size)
            self.assertLessEqual(old["inner"], 0, size)
            self.assertLessEqual(old["docWide"], 0, size)
            self.assertFalse(ready["shown"], size)
            for box, b in old["boxes"].items():
                for edge in ("l", "t", "r", "b"):
                    self.assertGreaterEqual(round(b[edge]), 8, f"{size} {box} {edge}: {b}")


def tearDownModule():
    shutil.rmtree(WORK, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
