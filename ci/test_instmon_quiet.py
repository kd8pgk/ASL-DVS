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
WORK = tempfile.mkdtemp(prefix="instmon_quiet_")
for key, sub in (("INSTMON_CONFIG_DIR", "config"), ("INSTMON_LIBRARY_DIR", "library"), ("INSTMON_SUITELOG", "run/suitelog.jsonl"),
                 ("INSTMON_SUITELOG_FLAG", "run/suitelog.on")):
    os.environ[key] = os.path.join(WORK, sub)
os.environ["INSTMON_RECORDER_STATUS_URL"] = "http://127.0.0.1:9/x"


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("instmon_quiet_under_test", newest("instmon_v[0-9]*.py"))
im = importlib.util.module_from_spec(spec)
sys.modules["instmon_quiet_under_test"] = im
spec.loader.exec_module(im)

COMP = next(c for c in im.COMPONENTS if c["category"] == "44helper")


class Flow(unittest.TestCase):
    def setUp(self):
        self.did = []
        self.on = False
        self.events = []

        def start():
            self.did.append("quiet")
            self.on = True
            return True, "quiet", "ok"

        def restore():
            self.did.append("restore")
            self.on = False
            return True, "back", "ok"

        def install(src, name, comp):
            self.did.append("install")
            im._running_installs.discard(comp["service"])

        def check(path):
            self.did.append("check")
        for name, fn in (("quiet_start", start), ("quiet_restore", restore), ("run_self_install_bg", install),
                         ("check_script_syntax", check), ("quiet_status", lambda: {"on": self.on}),
                         ("_gh_event", lambda msg, level: self.events.append((msg, level)))):
            p = mock.patch.object(im, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def go(self):
        im._running_installs.add(COMP["service"])
        im.install_quietly("/x/44helper.py", "44helper.py", COMP)
        self.assertNotIn(COMP["service"], im._running_installs)

    def test_quiet_check_install_restore(self):
        self.go()
        self.assertEqual(self.did, ["quiet", "check", "install", "restore"])

    def test_a_quiet_you_started_stays_on(self):
        self.on = True
        self.go()
        self.assertEqual(self.did, ["check", "install"])

    def test_nothing_is_installed_when_the_quiet_fails(self):
        with mock.patch.object(im, "quiet_start", lambda: (False, "SysMon would not stop.", "err")):
            self.go()
        self.assertEqual(self.did, [])
        self.assertIn("SysMon would not stop", self.events[0][0])

    def test_a_bad_file_brings_the_tools_back(self):
        with mock.patch.object(im, "check_script_syntax", lambda p: "bad line 3"):
            self.go()
        self.assertEqual(self.did, ["quiet", "restore"])
        self.assertIn("bad line 3", self.events[0][0])

    def test_a_crash_in_the_install_brings_the_tools_back(self):
        def boom(*a):
            im._running_installs.discard(COMP["service"])
            raise RuntimeError("x")
        with mock.patch.object(im, "run_self_install_bg", boom), self.assertRaises(RuntimeError):
            self.go()
        self.assertEqual(self.did, ["quiet", "check", "restore"])

    def test_install_selected_quiets_once(self):
        with mock.patch.object(im, "_suite_run", lambda plan: self.did.append("suite")):
            im.suite_quietly([1, 2])
        self.assertEqual(self.did, ["quiet", "suite", "restore"])
        with mock.patch.object(im, "quiet_start", lambda: (False, "no", "err")):
            im._suite_state.update(running=True)
            im.suite_quietly([1])
        self.assertFalse(im._suite_state["running"])

    def test_the_half_hour_restore_waits_for_an_install(self):
        im._running_installs.add("x")
        try:
            with mock.patch.object(im, "_quiet_arm_timer", lambda d: self.did.append(d)):
                im._quiet_auto_restore()
        finally:
            im._running_installs.discard("x")
        self.assertEqual(self.did, [60])

    def test_the_button_asks_for_a_quiet_only_when_told_to(self):
        path = os.path.join(im.LIB_SUBDIRS["44helper"], "44helper_v9_9_9.py")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write('def install_service():\n    pass\np.add_argument("--install")\n')
        for quiet, want in ((True, ["quiet", "check", "install", "restore"]), (None, ["check", "install"]), ("yes", ["check", "install"])):
            self.did.clear()
            sent = []
            h = mock.Mock()
            h._send_json = lambda code, d: sent.append(code)
            im.InstmonHandler._action_install(h, {"confirm": True, "category": "44helper", "name": "44helper_v9_9_9.py", "quiet": quiet})
            end = time.time() + 5
            while self.did != want and time.time() < end:
                time.sleep(0.01)
            self.assertEqual((sent, self.did), ([200], want), quiet)


class Check(unittest.TestCase):
    def check(self, text):
        with tempfile.NamedTemporaryFile("w", suffix=".py") as fh:
            fh.write(text)
            fh.flush()
            return im.check_python_syntax(fh.name)

    def test_good_bad_and_out_of_memory(self):
        self.assertIsNone(self.check("x = '\\d'\n"))
        self.assertIn("SyntaxError", self.check("def f(:\n"))
        self.assertTrue(self.check("x = 1\0\n"))
        for rc in (4, -9):
            with mock.patch.object(im.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, rc, "", "")):
                self.assertIn("ran out of free memory", self.check("x = 1\n"))

    def test_the_check_does_not_grow_this_process(self):
        def rss():
            with open("/proc/self/statm") as fh:
                return int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") // 1048576
        before = rss()
        self.assertIsNone(im.check_python_syntax(newest("44helper_v[0-9]*.py")))
        self.assertLess(rss() - before, 15)


PAGE_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({skip: "no playwright"})); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({skip: "no browser"})); return; }
  const out = { sizes: [], posts: [], errors: [] };
  for (const [w, h] of [[1280, 800], [360, 640], [320, 300]]) {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    page.on("pageerror", (e) => out.errors.push(String(e.message)));
    await page.route("**/*", (r) => {
      const u = new URL(r.request().url());
      if (u.pathname === "/") return r.fulfill({ contentType: "text/html", body: input.html });
      if (u.pathname === "/api/action") { out.posts.push(JSON.parse(r.request().postData())); return r.fulfill({ contentType: "application/json", body: '{"message":"ok","level":"info"}' }); }
      return r.fulfill({ status: 503, contentType: "application/json", body: "{}" });
    });
    await page.goto("http://node.test/");
    await page.waitForTimeout(200);
    page.on("dialog", (d) => { out.errors.push("dialog " + d.message()); d.dismiss(); });
    const open = () => page.evaluate(() => {
      const b = document.createElement("button");
      b.dataset.action = "install"; b.dataset.category = "44helper"; b.dataset.name = "44helper_v0_1_103_20261222.py";
      document.getElementById("components").appendChild(b); wireButtons(); b.click();
    });
    await open();
    await page.waitForSelector("#ask-box[open]", { timeout: 4000 }).catch((e) => { console.error(JSON.stringify(out)); throw e; });
    out.sizes.push(await page.evaluate(() => {
      const box = document.getElementById("ask-box"), b = box.getBoundingClientRect(), last = document.getElementById("ask-actions").lastChild;
      last.scrollIntoView();
      const l = last.getBoundingClientRect();
      return { left: b.left, top: b.top, right: innerWidth - b.right, bottom: innerHeight - b.bottom, reach: l.bottom <= b.bottom && l.top >= b.top,
               labels: [...document.querySelectorAll("#ask-actions button")].map((x) => x.textContent) };
    }));
    if (input.shot && w !== 320) await page.screenshot({ path: input.shot + w + ".png" });
    if (w === 1280) {
      await page.click("#ask-actions button:nth-child(1)"); await page.waitForTimeout(150);
      await open(); await page.click("#ask-actions button:nth-child(2)"); await page.waitForTimeout(150);
      await open(); await page.click("#ask-actions button:nth-child(3)"); await page.waitForTimeout(150);
      await open(); await page.keyboard.press("Escape"); await page.waitForTimeout(150);
      await page.evaluate(() => { _quietNow = { on: true }; });
      await open();
      out.already = await page.evaluate(() => [...document.querySelectorAll("#ask-actions button")].map((x) => x.textContent));
    }
    await page.close();
  }
  console.log(JSON.stringify(out));
  await browser.close();
})();
"""


class Popup(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_question_in_a_browser(self):
        with tempfile.TemporaryDirectory() as d:
            js, arg = os.path.join(d, "t.js"), os.path.join(d, "a.json")
            with open(js, "w") as fh:
                fh.write(PAGE_JS)
            with open(arg, "w") as fh:
                json.dump({"html": im.render_page(), "mod": os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or "",
                           "shot": os.environ.get("INSTMON_SHOT") or ""}, fh)
            r = subprocess.run(["node", js, arg], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[:1500])
        out = json.loads(r.stdout)
        if out.get("skip"):
            self.skipTest(out["skip"])
        self.assertEqual(out["errors"], [])
        for s in out["sizes"]:
            self.assertGreaterEqual(min(s["left"], s["top"], s["right"], s["bottom"]), 7.5, s)
            self.assertTrue(s["reach"], s)
            self.assertEqual(s["labels"], ["Quiet, then install", "Install without quiet", "Cancel"])
        self.assertEqual([p["quiet"] for p in out["posts"] if p["action"] == "install"], [True, False])
        self.assertEqual(out["already"], ["Install", "Cancel"])


if __name__ == "__main__":
    unittest.main()
