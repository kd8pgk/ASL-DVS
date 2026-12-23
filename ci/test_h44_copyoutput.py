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


def newest():
    return max(glob.glob(os.path.join(ROOT, "44helper_v[0-9]*.py")),
               key=lambda f: [int(x) for x in re.findall(r"\d+", os.path.basename(f)[8:])[:3]])


spec = importlib.util.spec_from_file_location("h44_copyoutput_under_test", newest())
h44 = importlib.util.module_from_spec(spec)
sys.modules["h44_copyoutput_under_test"] = h44
spec.loader.exec_module(h44)

PAGE_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({skip: "no playwright"})); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({skip: "no browser"})); return; }
  const page = await browser.newPage({ viewport: { width: 420, height: 800 } });
  const errors = [];
  await page.route("**/*", (r) => {
    const u = new URL(r.request().url());
    if (u.pathname === "/") return r.fulfill({ contentType: "text/html", body: input.html });
    const d = input.api[u.pathname];
    return r.fulfill({ status: d ? 200 : 503, contentType: "application/json", body: JSON.stringify(d || {}) });
  });
  await page.goto("http://node.test/");
  await page.waitForTimeout(300);
  await page.evaluate(() => { ["asl3", "dvswitch", "zello", "update", "bluetooth"].forEach((t) => clickTab(t)); });
  await page.waitForTimeout(700);
  page.on("pageerror", (e) => errors.push(String(e.message)));
  const out = await page.evaluate(async () => {
    const wait = (ms) => new Promise((r) => setTimeout(r, ms));
    const copied = [];
    window.copyTextToClipboard = (t) => copied.push(t);
    const boxes = [...document.querySelectorAll(OUT_BOXES)];
    const res = { boxes: boxes.length, missing: [], wrong: [], twice: 0 };
    const nl = String.fromCharCode(10);
    boxes.forEach((el, i) => { el.classList.remove("placeholder"); el.style.display = "block"; el.textContent = "out " + i + nl + "  second <b> line"; });
    await wait(400);
    boxes.forEach((el, i) => {
      const b = el._outBtn;
      if (!b || !b.isConnected || b.hidden || b.disabled) { res.missing.push(el.id || el.className); return; }
      b.click();
      if (copied.pop() !== "out " + i + nl + "  second <b> line") res.wrong.push(el.id || el.className);
    });
    res.twice = document.querySelectorAll(".btn-out").length - boxes.length;
    const el = document.getElementById("bt-out"), b = el._outBtn;
    el.style.display = "none"; await wait(300); res.hidden = b.hidden;
    el.style.display = "block"; el.classList.add("placeholder"); await wait(300); res.placeholder = [b.hidden, b.disabled];
    el.classList.remove("placeholder");
    jobCmdBar(el, { cmd: "apt-get update", status: "running" }); jobCmdBar(el, { cmd: "apt-get update", status: "done" });
    await wait(300);
    res.bars = el.parentNode.querySelectorAll(".job-cmd").length;
    const p = el.parentNode; el.remove(); await wait(300);
    res.stale = p.contains(b);
    let passes = 0; const real = outButtons; outButtons = () => { passes++; real(); };
    await wait(700); res.idle = passes;
    const line = (t, w) => ({ isWrapped: !!w, translateToString: (trim) => (trim ? t.trimEnd() : t) });
    const rows = [line("$ ls   "), line("long li"), line("ne   ", true), line("   ")];
    res.term = termText({ buffer: { active: { length: rows.length, getLine: (i) => rows[i] } } });
    _termEnsureBox(); res.termButton = document.getElementById("term-copy").textContent;
    return res;
  });
  console.log(JSON.stringify(Object.assign(out, { errors })));
  await browser.close();
})();
"""


class CopyOutput(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_every_output_box_has_its_button(self):
        cfg = h44._cfg = configparser.ConfigParser()
        api = {f"/api/{k}/script": json.loads(getattr(h44, f"_route_{k}_script")({})[2]) for k in ("asl3", "dvswitch", "zello", "update")}
        with tempfile.TemporaryDirectory() as d:
            js, arg = os.path.join(d, "t.js"), os.path.join(d, "a.json")
            with open(js, "w") as fh:
                fh.write(PAGE_JS)
            with open(arg, "w") as fh:
                json.dump({"html": h44.render_page(cfg), "api": api, "mod": os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or ""}, fh)
            r = subprocess.run(["node", js, arg], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[:1500])
        out = json.loads(r.stdout)
        if out.get("skip"):
            self.skipTest(out["skip"])
        self.assertGreater(out["boxes"], 40)
        self.assertEqual((out["missing"], out["wrong"], out["twice"], out["errors"]), ([], [], 0, []))
        self.assertTrue(out["hidden"])
        self.assertEqual(out["placeholder"], [False, True])
        self.assertEqual((out["bars"], out["stale"]), (1, False))
        self.assertLessEqual(out["idle"], 2)
        self.assertEqual(out["term"], "$ ls\nlong line")
        self.assertEqual(out["termButton"], "Copy output")


if __name__ == "__main__":
    unittest.main()
