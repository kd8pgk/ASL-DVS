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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.realpath(tempfile.mkdtemp(prefix="text_boxes_"))
TOOLS = ("pibrary", "nodemon", "44helper", "instmon", "sysmon_pi02w", "sysmon")
os.environ["PIBRARY_CONFIG_DIR"] = os.path.join(WORK, "pib")
os.environ["PIBRARY_STAGE_DIR"] = os.path.join(WORK, "staged")
for key, sub in (("INSTMON_CONFIG_DIR", "config"), ("INSTMON_LIBRARY_DIR", "library"), ("INSTMON_SUITELOG", "run/suitelog.jsonl"),
                 ("INSTMON_SUITELOG_FLAG", "run/suitelog.on")):
    os.environ[key] = os.path.join(WORK, sub)
os.environ["INSTMON_RECORDER_STATUS_URL"] = "http://127.0.0.1:9/x"
os.makedirs(os.environ["PIBRARY_CONFIG_DIR"])


def newest(tool):
    return sorted(glob.glob(os.path.join(ROOT, tool + "_v[0-9]*.py")),
                  key=lambda f: [int(x) for x in re.findall(r"\d+", os.path.basename(f)[len(tool):])[:3]])[-1]


def load(tool):
    name = "text_boxes_" + tool.replace("44", "h44")
    spec = importlib.util.spec_from_file_location(name, newest(tool))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    argv, sys.argv = sys.argv, ["x"]
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.argv = argv
    return mod


def pages():
    im = load("instmon")
    h44 = load("44helper")
    return {"pibrary": load("pibrary").render_page().decode("utf-8"),
            "nodemon": load("nodemon").render_page("n0nce", False).decode("utf-8"),
            "44helper": h44.render_page(configparser.ConfigParser()),
            "instmon": im.render_page(),
            "sysmon_pi02w": load("sysmon_pi02w")._HTML_BYTES.decode("utf-8"),
            "sysmon": load("sysmon")._HTML_BYTES.decode("utf-8")}


JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({skip: "no playwright"})); process.exit(0); }
const hide = "for (const id of ['login-screen','login-overlay']) { const e = document.getElementById(id); if (e) e.style.display = 'none'; }";
const CASES = {
  "pibrary folder": { tool: "pibrary", box: "#askbox .pickbox", input: "#ask-input", go: "#ask-go", no: "#ask-cancel",
    start: "loadList = async () => {}; edMkdir('audio');", post: "/api/lib/mkdir", type: "New one" },
  "pibrary rename": { tool: "pibrary", box: "#askbox .pickbox", input: "#ask-input", go: "#ask-go", no: "#ask-cancel",
    start: "loadList = async () => {}; remapAfterMove = () => {}; _M.audio.sel.clear(); _M.audio.sel.add('f:Music/old song.mp3'); edRename('audio');",
    post: "/api/lib/rename", type: "new" },
  "nodemon reboot": { tool: "nodemon", box: "#ask", input: "#ask-pw", go: "#ask-go", no: "#ask-cancel", secret: true,
    start: "authed = true; $('login-screen').classList.remove('open'); $('app').classList.remove('hidden'); sysAction('reboot');",
    post: "/api/system/reboot", type: "pass word" },
  "nodemon shutdown": { tool: "nodemon", box: "#ask", input: "#ask-pw", go: "#ask-go", no: "#ask-cancel", secret: true,
    start: "authed = true; $('login-screen').classList.remove('open'); $('app').classList.remove('hidden'); sysAction('shutdown');",
    post: "/api/system/shutdown", type: "pass word" },
  "44helper retake": { tool: "44helper", box: ".ask-box", input: ".ask-box input", go: ".ask-box .btn-run", no: ".ask-box .btn-copy",
    start: "cfgRetake(null);", post: "/api/config/action", type: "RETAKE" },
  "instmon first run": { tool: "instmon", box: "#ask-box", input: "#ask-fields input", go: "#ask-actions button:first-child", no: "#ask-actions button:last-child",
    start: "const b = document.createElement('button'); b.dataset.action = 'run_script'; b.dataset.installer = '1'; b.dataset.name = 'installer.sh'; document.getElementById('components').appendChild(b); wireButtons(); b.click();",
    post: "/api/action", type: "n0call" },
  "sysmon group": { tool: "sysmon_pi02w", box: "#modal-box", input: "#modal-input", go: "#modal-ok", no: "#modal-btns .btn-muted",
    start: "dpPinService('x.service', {value: '__new__'}, null);", post: "/api/pinned", type: "Radio" },
  "sysmon full group": { tool: "sysmon", box: "#modal-box", input: "#modal-input", go: "#modal-ok", no: "#modal-btns .btn-muted",
    start: "dpPinService('x.service', {value: '__new__'}, null);", post: "/api/pinned", type: "Radio" },
};
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({skip: "no browser"})); return; }
  const out = {};
  for (const [name, c] of Object.entries(CASES)) {
    const res = out[name] = { fits: [], sent: {}, errors: [] };
    const posts = [];
    const page = await browser.newPage({ viewport: { width: 900, height: 560 } });
    page.on("pageerror", (e) => { if (/prompt/.test(e.message)) res.errors.push(e.message); });
    page.on("dialog", (d) => d.accept());
    await page.addInitScript("window.prompt = () => { throw new Error('prompt() is not supported.'); };");
    await page.route("**/*", (r) => {
      const u = new URL(r.request().url());
      if (u.pathname === "/") return r.fulfill({ contentType: "text/html", body: input.pages[c.tool] });
      if (u.pathname === c.post && r.request().method() === "POST") { posts.push(JSON.parse(r.request().postData())); return r.fulfill({ contentType: "application/json", body: '{"ok":true,"success":true,"message":"done","moved":{},"output":"done"}' }); }
      return r.fulfill({ status: 503, contentType: "application/json", body: "{}" });
    });
    await page.goto("http://node.test/");
    await page.waitForTimeout(300);
    const open = async () => { await page.evaluate(`(() => { ${hide} ${c.start} })()`); await page.waitForSelector(c.input, { state: "visible", timeout: 4000 }); };
    const shut = () => page.waitForFunction((s) => { const e = document.querySelector(s); return !e || !e.getClientRects().length; }, c.box, { timeout: 4000 });
    const after = async (what, act) => {
      posts.length = 0;
      await open();
      await act();
      await shut();
      await page.waitForTimeout(200);
      res.sent[what] = posts.slice();
    };
    for (const [w, h] of [[900, 560], [360, 640], [320, 300]]) {
      await page.setViewportSize({ width: w, height: h });
      await open();
      await page.waitForTimeout(100);
      res.fits.push(await page.evaluate(([box, go, inp]) => {
        const b = document.querySelector(box), r = b.getBoundingClientRect(), g = document.querySelector(go);
        g.scrollIntoView({ block: "nearest" });
        const l = g.getBoundingClientRect(), i = document.querySelector(inp);
        return { edge: Math.floor(Math.min(r.left, r.top, innerWidth - r.right, innerHeight - r.bottom)),
                 reach: l.bottom <= innerHeight && l.top >= 0 && l.right <= innerWidth, focus: document.activeElement === i,
                 type: i.type, hit: b.contains(document.elementFromPoint(l.left + l.width / 2, l.top + l.height / 2)) };
      }, [c.box, c.go, c.input]));
      if (input.shot) await page.screenshot({ path: input.shot + name.replace(/ /g, "_") + w + ".png" });
      await page.click(c.no);
      await shut();
    }
    await page.setViewportSize({ width: 900, height: 560 });
    await after("typed, then the button", async () => { await page.keyboard.type(c.type); await page.click(c.go); });
    await after("typed, then Enter", async () => { await page.keyboard.type(c.type); await page.keyboard.press("Enter"); });
    await after("Cancel", async () => { await page.keyboard.type(c.type); await page.click(c.no); });
    await after("Escape", async () => { await page.keyboard.type(c.type); await page.keyboard.press("Escape"); });
    await open();
    res.again = await page.evaluate((s) => document.querySelector(s).value, c.input);
    await page.close();
  }
  const RACES = {
    nodemon: `(async () => { ${hide} authed = true; $('login-screen').classList.remove('open'); $('app').classList.remove('hidden');
      const one = askPassword('reboot'); $('ask').close(''); let early = ''; const two = askPassword('reboot'); two.then((v) => { early = 'answered'; });
      await new Promise((r) => setTimeout(r, 200)); const seen = [early, $('ask').open]; $('ask-pw').value = 'abc'; $('ask').close('go');
      return [...seen, await one, await two]; })()`,
    instmon: `(async () => { ${hide} const box = document.getElementById('ask-box'), go = [['go', 'Run', ''], ['', 'Cancel', '']];
      const one = askBox('a', 'b', go, [['x', 'X']]); box.close(); let early = ''; const two = askBox('a', 'b', go, [['x', 'X']]); two.then((v) => { early = 'answered'; });
      await new Promise((r) => setTimeout(r, 200)); const seen = [early, box.open]; document.querySelector('#ask-fields input').value = 'abc'; document.querySelector('#ask-actions button').click();
      return [...seen, await one, (await two).x]; })()` };
  for (const [tool, code] of Object.entries(RACES)) {
    const page = await browser.newPage({ viewport: { width: 900, height: 560 } });
    await page.route("**/*", (r) => new URL(r.request().url()).pathname === "/" ? r.fulfill({ contentType: "text/html", body: input.pages[tool] }) : r.fulfill({ status: 503, contentType: "application/json", body: "{}" }));
    await page.goto("http://node.test/");
    await page.waitForTimeout(300);
    out["reopened " + tool] = await Promise.race([page.evaluate(code), new Promise((r) => setTimeout(() => r("no answer"), 5000))]);
    await page.close();
  }
  for (const [tool, start, box] of [["pibrary", "copyText('http://node.test/a file', '', 'link');", "#askbox"], ["44helper", "copyTextToClipboard('some <b>output</b>', null);", ".ask-box"]]) {
    const page = await browser.newPage({ viewport: { width: 900, height: 560 } });
    await page.addInitScript("window.prompt = () => { throw new Error('prompt() is not supported.'); };");
    await page.route("**/*", (r) => new URL(r.request().url()).pathname === "/" ? r.fulfill({ contentType: "text/html", body: input.pages[tool] }) : r.fulfill({ status: 503, contentType: "application/json", body: "{}" }));
    await page.goto("http://node.test/");
    await page.waitForTimeout(300);
    await page.evaluate(`(() => { ${hide} document.execCommand = () => false; ${start} })()`);
    await page.waitForSelector(box, { state: "visible", timeout: 4000 });
    out["copy " + tool] = await page.evaluate((s) => { const i = document.querySelector(s + " input, " + s + " textarea"); return { value: i.value, readonly: i.readOnly, all: i.selectionEnd - i.selectionStart === i.value.length }; }, box);
    await page.close();
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


class Boxes(unittest.TestCase):
    def test_no_tool_asks_with_the_browser_prompt(self):
        for tool in TOOLS:
            with open(newest(tool), encoding="utf-8") as fh:
                code = [ln for ln in fh if not ln.lstrip().startswith("//")]
            self.assertEqual([ln.strip()[:80] for ln in code if re.search(r"(?<![\w.])(?:window\.)?prompt\(", ln)], [], tool)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_every_box_in_a_browser(self):
        js, arg = os.path.join(WORK, "t.js"), os.path.join(WORK, "a.json")
        with open(js, "w") as fh:
            fh.write(JS)
        with open(arg, "w") as fh:
            json.dump({"pages": pages(), "mod": os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or "", "shot": os.environ.get("ASL_TEST_SHOT") or ""}, fh)
        r = subprocess.run(["node", js, arg], capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        if out.get("skip"):
            self.skipTest(out["skip"])
        wants = {"pibrary folder": {"type": "audio", "name": "New one"}, "pibrary rename": {"rel": "Music/old song.mp3", "name": "new.mp3"},
                 "nodemon reboot": {"password": "pass word"}, "nodemon shutdown": {"password": "pass word"},
                 "44helper retake": {"action": "retake_restore", "confirm": "RETAKE"},
                 "instmon first run": {"action": "run_script", "name": "installer.sh", "auto_callsign": "n0call", "confirm": True},
                 "sysmon group": {"action": "pin", "unit": "x.service", "group": "Radio"},
                 "sysmon full group": {"action": "pin", "unit": "x.service", "group": "Radio"}}
        for name, want in wants.items():
            got = out[name]
            with self.subTest(name):
                self.assertEqual(got["errors"], [])
                self.assertEqual(len(got["fits"]), 3)
                for fit in got["fits"]:
                    self.assertGreaterEqual(fit["edge"], 8, fit)
                    self.assertTrue(fit["reach"] and fit["focus"] and fit["hit"], fit)
                    self.assertEqual(fit["type"], "password" if name.startswith("nodemon") else "text")
                for how in ("typed, then the button", "typed, then Enter"):
                    self.assertEqual(len(got["sent"][how]), 1, how)
                    self.assertEqual({k: got["sent"][how][0].get(k) for k in want}, want, how)
                for how in ("Cancel", "Escape"):
                    self.assertEqual(got["sent"][how], [], how)
                self.assertEqual(got["again"], "old song.mp3" if name == "pibrary rename" else "")
        for tool in ("nodemon", "instmon"):
            self.assertEqual(out["reopened " + tool], ["", True, "", "abc"], tool)
        self.assertEqual(out["copy pibrary"], {"value": "http://node.test/a file", "readonly": True, "all": True})
        self.assertEqual(out["copy 44helper"], {"value": "some <b>output</b>", "readonly": True, "all": True})


if __name__ == "__main__":
    unittest.main()
