const { chromium } = require(process.env.ASL_TEST_PLAYWRIGHT_MODULE || "playwright");
const jobs = JSON.parse(process.argv[2]);
(async () => {
  const browser = await chromium.launch({ headless: true });
  const res = [];
  for (const j of jobs) {
    const ctx = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 1280, height: 900 } });
    const [name, value] = j.cookie.split(/=(.*)/s);
    await ctx.addCookies([{ name, value, url: j.url }]);
    const page = await ctx.newPage();
    const errs = [];
    page.on("pageerror", (e) => errs.push("pageerror: " + String(e && e.message || e)));
    page.on("console", (m) => { if (m.type() === "error" && !/status of (401|403|404)/.test(m.text())) errs.push("console: " + m.text()); });
    const out = { key: j.key, errs };
    try {
      await page.goto(j.url, { waitUntil: "load", timeout: 20000 });
      await page.waitForTimeout(2500);
      if (j.tab) {
        const cand = page.locator("button, a, .tab, [role=tab]").filter({ hasText: new RegExp("^\\s*" + j.tab + "\\s*$", "i") });
        out.tabCount = await cand.count();
        let clicked = false;
        for (let i = 0; i < out.tabCount && !clicked; i++) {
          const el = cand.nth(i);
          if (await el.isVisible()) { await el.click({ timeout: 5000 }); clicked = true; }
        }
        out.clicked = clicked;
        await page.waitForTimeout(4000);
      }
      const body = await page.evaluate(() => document.body.innerText + "\n" + [...document.querySelectorAll("input,textarea")].map((e) => e.type === "password" ? "" : e.value).join("\n"));
      out.pwFields = await page.evaluate(() => [...document.querySelectorAll("input[type=password]")].map((e) => e.value).filter(Boolean).length);
      if (j.probe) out.probe = await page.evaluate((sel) => { const e = document.querySelector(sel); return e ? e.innerText : null; }, j.probe);
      out.mentions = (j.expect || []).map((t) => [t, body.includes(t)]);
      out.passwordLeak = body.includes("correct horse battery") || (await page.content()).includes("correct horse battery");
      await page.screenshot({ path: `${j.shot}`, fullPage: false });
    } catch (e) { out.error = String(e && e.message || e).slice(0, 300); }
    res.push(out);
    await ctx.close();
  }
  await browser.close();
  console.log(JSON.stringify(res));
})();
