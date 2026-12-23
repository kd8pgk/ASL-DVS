import configparser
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
PATH = max(glob.glob(os.path.join(ROOT, "44helper_v[0-9]*.py")),
           key=lambda f: [int(x) for x in re.findall(r"\d+", os.path.basename(f)[8:])[:3]])
spec = importlib.util.spec_from_file_location("h44_tabwarn_under_test", PATH)
h44 = importlib.util.module_from_spec(spec)
sys.modules["h44_tabwarn_under_test"] = h44
spec.loader.exec_module(h44)
h44._cfg = configparser.ConfigParser()
TAB_IDS = {t[0] for t in h44.TABS}
WARN = {"level": "warn", "msg": "w1"}
OK = {"level": "ok", "msg": "fine"}


def patch(case, **kw):
    for k, v in kw.items():
        p = mock.patch.object(h44, k, v)
        p.start()
        case.addCleanup(p.stop)


class Checks(unittest.TestCase):
    def test_overview_ports_and_tunnel(self):
        checks = [WARN, OK, {"level": "danger", "msg": "port", "tab": "ports"}]
        patch(self, overview_shared=lambda cfg: {"self_check": checks}, WG0_CONF_PATH=PATH,
              _pi_tunnel_mode=lambda: "half", check_allstarlink_zone_guardrail=lambda: {"wg0_attached": False})
        self.assertEqual(h44._tw_overview(), {"overview": ["w1", "port"], "ports": ["port"], "split_tunnel": ["w1"]})
        patch(self, WG0_CONF_PATH="/nonexistent/wg0.conf")
        self.assertNotIn("split_tunnel", h44._tw_overview())

    def test_an_exposed_port_is_marked_for_the_ports_tab(self):
        patch(self, _ov_endpoint_findings_cached=lambda: [], _ov_health_findings=lambda: [])
        got = h44._run_self_check(9997, {"ports": ["9997/tcp", "9999/tcp"], "services": ["astmgr"]}, True)
        self.assertEqual({f.get("tab") for f in got if f["level"] == "danger"}, {"ports"})

    def test_masked_unless_you_keep_it_and_failed(self):
        patch(self, _guard_masked_all=lambda: {"md380-emu.service": "masked", "svxlink.service": "masked", "asl-zello-bridge.service": "masked"},
              _guard_keep_list=lambda: ["svxlink.service"],
              _ov_q=lambda *a, **k: (0, "firewalld.service loaded failed failed x"))
        got = h44._tw_units()
        self.assertEqual(set(got), {"dvswitch", "zello", "services"})
        self.assertIn("firewalld", got["services"][0])

    def test_bluetooth_only_after_set_up(self):
        patch(self, _BT_WP_CONF="/nonexistent/a", _BT_WP_LUA="/nonexistent/b", _bt_masked=lambda: [("bluetooth.service", "masked")])
        self.assertEqual(h44._tw_bluetooth(), {})
        patch(self, _BT_WP_CONF=PATH)
        self.assertIn("masked", h44._tw_bluetooth()["bluetooth"][0])
        patch(self, _bt_masked=lambda: [], bt_run=lambda *a, **k: (0, "active"), _bt_adapters=lambda: ["hci0"])
        self.assertEqual(h44._tw_bluetooth(), {})
        patch(self, _bt_adapters=lambda: [])
        self.assertIn("adapter", h44._tw_bluetooth()["bluetooth"][0])

    def test_every_tab_named_is_a_real_tab(self):
        self.assertTrue(set(h44._TW_TAB_OF.values()) <= TAB_IDS)
        for guard in set(h44._GUARD_TAB_UNITS) - {"update"}:
            self.assertIn(h44._TW_TAB_OF.get(guard, guard), TAB_IDS)
        self.assertTrue({"overview", "ports", "split_tunnel", "full_tunnel", "nodes", "config", "update", "bluetooth", "services", "boot"} <= TAB_IDS)

    def test_one_broken_check_does_not_hide_the_others_and_it_is_cached(self):
        runs = []

        def bad():
            raise OSError("x")

        def good():
            runs.append(1)
            return {"nodes": ["a", "a"], "ports": []}
        patch(self, _tw_config=bad, _tw_nodes=good, _TABWARN_CHECKS=("_tw_config", "_tw_nodes"), _tw_boot=lambda: {"boot": ["b"]},
              _TABWARN_CACHE={"at": None, "slow_at": None, "data": {}, "slow": {}}, log=lambda m: None)
        for force in (False, False, True):
            self.assertEqual(h44.tab_warnings(force), {"boot": ["b"], "nodes": ["a"]})
        self.assertEqual(len(runs), 1)

    def test_the_real_checks_run_here(self):
        lines = []
        patch(self, log=lines.append)
        got = h44._tw_run(h44._TABWARN_CHECKS + ("_tw_boot",))
        self.assertEqual(lines, [])
        self.assertTrue(set(got) <= TAB_IDS)


PAGE_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({skip: "no playwright"})); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({skip: "no browser"})); return; }
  const page = await browser.newPage({ viewport: { width: 420, height: 800 } });
  const out = { dialogs: 0, asked: [] };
  let tabs = { update: ["A reboot is <b>due</b>.", "Two"], overview: ["x"] };
  page.on("dialog", (d) => { out.dialogs++; d.dismiss(); });
  await page.route("**/*", (r) => {
    const u = new URL(r.request().url());
    if (u.pathname === "/") return r.fulfill({ contentType: "text/html", body: input.html });
    if (u.pathname === "/api/tab_warnings") { out.asked.push(u.search); return r.fulfill({ contentType: "application/json", body: JSON.stringify({ tabs }) }); }
    if (u.pathname === "/api/whoami") return r.fulfill({ contentType: "application/json", body: '{"success":true,"authenticated":true,"user":"root"}' });
    return r.fulfill({ status: 503, contentType: "application/json", body: "{}" });
  });
  await page.goto("http://node.test/");
  await page.waitForTimeout(500);
  await page.evaluate(() => { if (!_tabWarn.timer) _startApp(); });
  await page.waitForTimeout(1900);
  const look = () => page.evaluate(() => ({ dots: [...document.querySelectorAll(".tab-dot")].filter((d) => !d.hidden).map((d) => d.parentNode.id),
    why: [...document.querySelectorAll(".tab-why")].map((b) => [b.id, b.textContent]) }));
  out.first = await look();
  tabs = { nodes: ["n"] };
  await page.evaluate(() => clickTab("update"));
  if (input.shot) await page.screenshot({ path: input.shot });
  await page.waitForTimeout(3400);
  out.after = await look();
  console.log(JSON.stringify(out));
  await browser.close();
})();
"""


class Page(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_dot_on_the_page(self):
        with tempfile.TemporaryDirectory() as d:
            js, arg = os.path.join(d, "t.js"), os.path.join(d, "a.json")
            with open(js, "w") as fh:
                fh.write(PAGE_JS)
            with open(arg, "w") as fh:
                json.dump({"html": h44.render_page(h44._cfg), "mod": os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or "",
                           "shot": os.environ.get("H44_SHOT") or ""}, fh)
            r = subprocess.run(["node", js, arg], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[:1500])
        out = json.loads(r.stdout)
        if out.get("skip"):
            self.skipTest(out["skip"])
        self.assertEqual(sorted(out["first"]["dots"]), ["tab-overview", "tab-update"])
        self.assertEqual(out["first"]["why"], [["tab-why-update", "Warnings on this tab:A reboot is <b>due</b>.Two"]])
        self.assertEqual(out["after"], {"dots": ["tab-nodes"], "why": [["tab-why-nodes", out["after"]["why"][0][1]]]})
        self.assertIn("?force=1", out["asked"])
        self.assertEqual(out["dialogs"], 0)


if __name__ == "__main__":
    unittest.main()
