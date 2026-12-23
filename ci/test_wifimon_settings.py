import glob
import importlib.util
import json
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


def load():
    path = max(glob.glob(os.path.join(ROOT, "wifimon_v[0-9]*.py")),
               key=lambda f: [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]])
    spec = importlib.util.spec_from_file_location("wm_settings", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["wm_settings"] = mod
    spec.loader.exec_module(mod)
    return mod


wm = load()


class Saved(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        for name, value in (("CONFIG_DIR", d), ("CONFIG_FILE", os.path.join(d, "wifimon.conf")),
                            ("STATE_FILE", os.path.join(d, "state.json")), ("PENDING_FILE", os.path.join(d, "pending.json")),
                            ("SHUTDOWN_STATE_DIR", d), ("_settings_unread", {}), ("_pending", None), ("_last_result", None)):
            p = mock.patch.object(wm, name, value)
            p.start()
            self.addCleanup(p.stop)
        before = wm._settings_current()
        self.addCleanup(lambda: wm._apply_settings(before, persist=False))

    def saved(self):
        return json.loads(wm._section_text("settings", wm.STATE_FILE))["settings"]

    def test_one_bad_value_does_not_reset_the_others(self):
        wm._save_state({"settings": {"check_interval": 17, "low_voltage_shutdown_secs": 99999, "from_a_newer_version": 5}})
        wm._load_saved_settings()
        self.assertEqual(wm.CHECK_INTERVAL, 17)
        self.assertEqual(wm.LOW_VOLTAGE_SHUTDOWN_SECS, wm._SETTING_DEFAULTS["low_voltage_shutdown_secs"])
        wm._apply_settings({"reconnect_interval_secs": 44})
        got = self.saved()
        self.assertEqual((got["check_interval"], got["reconnect_interval_secs"], got["low_voltage_shutdown_secs"], got["from_a_newer_version"]),
                         (17, 44, 99999, 5))
        wm._apply_settings({"low_voltage_shutdown_secs": 60})
        self.assertEqual(self.saved()["low_voltage_shutdown_secs"], 60)

    def test_a_watchdog_you_turned_off_stays_off(self):
        on = wm.WIFI_WATCHDOG_ON, wm.VOLTAGE_WATCHDOG_ON
        self.addCleanup(lambda: wm._set_watchdogs(*on, persist=False))
        wm._set_watchdogs(wifi=False)
        wm._set_watchdogs(wifi=True, voltage=True, persist=False)
        wm._load_watchdogs()
        self.assertEqual(wm._watchdogs_public(), {"wifi": False, "voltage": True})

    def mode(self, mode, state):
        h = mock.Mock()
        h.client_address = ("127.0.0.1", 1)
        h._change_begin_checks = lambda body, need_nm=False: True
        h._device_from_body = lambda body, wired=False: {"device": "wlan9", "hw": "aa:bb:cc:dd:ee:ff", "kind": "wifi",
                                                         "state": state, "connection": "home"}
        h._change_result = lambda *a, **k: wm._Handler._change_result(h, *a, **k)
        with mock.patch.object(wm, "_nm_on", lambda: True), mock.patch.object(wm, "_nmcli_ok", lambda *a, **k: (True, "")), \
                mock.patch.object(wm, "_keepoff_sync", lambda: None), \
                mock.patch.object(wm, "_dev_modes", {"aa:bb:cc:dd:ee:ff": {"mode": "off", "name": "wlan9"}} if mode != "off" else {}), \
                mock.patch.object(wm, "_arm_change") as arm:
            wm._Handler._handle_devmode(h, {"mode": mode, "device": "wlan9", "confirm": True})
        self.assertEqual(h._json.call_args[0][0], 200, h._json.call_args)
        return arm.called

    def test_only_a_change_that_can_cut_you_off_waits_for_the_page(self):
        self.assertFalse(self.mode("on", "disconnected"))
        self.assertIsNone(wm._pending)
        self.assertEqual(wm._last_result["outcome"], "kept")
        self.assertFalse(self.mode("auto", "connected"))
        self.assertFalse(self.mode("off", "disconnected"))
        self.assertTrue(self.mode("off", "connected"))

    def test_an_undo_says_who_asked(self):
        for kw, want in (({}, "timer"), ({"by": "user"}, "user")):
            p = wm._begin_change("x", "x", {})
            with mock.patch.object(wm, "_grace_start", lambda *a: None):
                self.assertTrue(wm._undo_change(p["id"], "why", **kw))
            self.assertEqual(wm._last_result["by"], want)


PAGE_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({skip: "no playwright"})); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({skip: "no browser"})); return; }
  const page = await browser.newPage({ viewport: { width: 320, height: 300 } });
  const out = { errors: [], dialogs: 0 };
  let status = input.status;
  page.on("dialog", (d) => { out.dialogs++; d.dismiss(); });
  await page.route("**/*", (r) => {
    const u = new URL(r.request().url());
    if (u.pathname === "/") return r.fulfill({ contentType: "text/html", body: input.html });
    if (u.pathname === "/api/status") return r.fulfill({ contentType: "application/json", body: JSON.stringify(status) });
    return r.fulfill({ contentType: "application/json", body: u.pathname === "/api/whoami" ? '{"auth":true}' : "{}" });
  });
  page.on("pageerror", (e) => out.errors.push(String(e.message)));
  const look = () => page.evaluate(() => {
    const dot = (n) => !document.querySelector("#tab-" + n + " .tab-dot").hidden;
    return { watchdogs: dot("watchdogs"), devices: dot("devices"), undone: !document.getElementById("undone").hidden,
             text: document.getElementById("undone-text").textContent, popup: !document.getElementById("popup").hidden,
             dialog: !!document.querySelector("[aria-modal]") };
  });
  const open = async (s) => { status = Object.assign({}, input.status, s); await page.goto("http://node.test/"); await page.waitForTimeout(900); };
  const W = input.status.watchdog;
  await open({ watchdog: Object.assign({}, W, { wifi_on: false, voltage_on: true }) }); out.off = await look();
  await open({ watchdog: Object.assign({}, W, { wifi_on: true, voltage_on: true }) }); out.on = await look();
  const last = { id: "abc", desc: "wlan0 off", outcome: "undone", ok: true, message: "no page", at: 1, by: "timer" };
  await open({ control: { last_result: last }, watchdog: Object.assign({}, W, { wifi_on: true, voltage_on: true }) }); out.undone = await look();
  await page.evaluate(() => document.getElementById("undone-close").click()); out.closed = await look();
  await page.reload(); await page.waitForTimeout(900); out.later = await look();
  await open({ control: { last_result: Object.assign({}, last, { id: "def", by: "user" }) } }); out.mine = await look();
  out.box = await page.evaluate(() => {
    const p = document.getElementById("popup"); p.className = "popup err"; p.hidden = false; p.textContent = "a long message without end ".repeat(60) + "x".repeat(300);
    const b = p.getBoundingClientRect();
    return [b.left, b.top, innerWidth - b.right, innerHeight - b.bottom, p.scrollHeight > p.clientHeight ? 99 : 0];
  });
  console.log(JSON.stringify(out));
  await browser.close();
})();
"""


class Page(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_dots_and_lines_instead_of_popups(self):
        with tempfile.TemporaryDirectory() as d:
            js, arg = os.path.join(d, "t.js"), os.path.join(d, "a.json")
            with open(js, "w") as fh:
                fh.write(PAGE_JS)
            with open(arg, "w") as fh:
                json.dump({"html": wm._PAGE_HTML, "status": dict(wm._build_status(), now=time.time()),
                           "mod": os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or ""}, fh, default=str)
            r = subprocess.run(["node", js, arg], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[:1500])
        out = json.loads(r.stdout)
        if out.get("skip"):
            self.skipTest(out["skip"])
        self.assertEqual((out["errors"], out["dialogs"]), ([], 0))
        self.assertEqual((out["off"]["watchdogs"], out["off"]["dialog"], out["off"]["popup"]), (True, False, False))
        self.assertFalse(out["on"]["watchdogs"])
        self.assertEqual((out["undone"]["undone"], out["undone"]["devices"], out["undone"]["popup"]), (True, True, False))
        self.assertIn("wlan0 off", out["undone"]["text"])
        for k in ("closed", "later", "mine"):
            self.assertFalse(out[k]["undone"], k)
        self.assertGreaterEqual(min(out["box"]), 7.5, out["box"])


if __name__ == "__main__":
    unittest.main()
