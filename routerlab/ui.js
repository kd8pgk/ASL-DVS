const { chromium } = require('playwright');
const OW = process.argv[2];
const SHOTS = process.argv[3];
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', e => errors.push(String(e)));
  page.on('dialog', d => d.accept());
  const t0 = Date.now();
  const log = s => console.log(`[ui ${((Date.now() - t0) / 1000).toFixed(0)}s] ${s}`);
  await page.goto('http://127.0.0.1:5555/');
  await page.fill('#login-pw', 'labroot');
  await page.click('#login-btn');
  await page.waitForSelector('#steps .step', { timeout: 15000 });
  log('logged in');
  await page.fill('#s-pw', 'goodpass');
  await page.click('#b-save');
  await page.waitForTimeout(800);
  const card = title => page.locator('#steps .step').filter({ has: page.locator('.stitle', { hasText: title }) }).first();
  const chip = async title => (await card(title).locator('.chip').getAttribute('class')).replace('chip ', '');
  async function run(title, before) {
    const c = card(title);
    if (before) await before(c);
    const btn = c.locator('button.go');
    await btn.waitFor();
    for (let i = 0; i < 40 && await btn.isDisabled(); i++) await page.waitForTimeout(250);
    await btn.click();
    let st = '';
    for (let i = 0; i < 1800; i++) {
      await page.waitForTimeout(500);
      st = await chip(title);
      if (st !== 'running' && st !== 'todo') break;
    }
    const tests = await c.locator('ul.tests li').allInnerTexts();
    log(`${title}: ${st}`);
    tests.filter(t => !t.startsWith('pass')).forEach(t => log('    ' + t.replace(/\n/g, ' ')));
    return st;
  }
  async function needPass(title, before) {
    const st = await run(title, before);
    if (st !== 'pass') { await page.screenshot({ path: `${SHOTS}/fail-${title.replace(/\W+/g, '_')}.png`, fullPage: true }); throw new Error(`${title} -> ${st}`); }
  }
  await needPass('Check this PC');
  await needPass('Find the router');
  await page.screenshot({ path: `${SHOTS}/1-found.png`, fullPage: true });
  await page.getByRole('button', { name: 'Look up firmware online' }).click();
  await page.locator('tr', { hasText: OW }).getByRole('button', { name: 'Download' }).waitFor({ timeout: 20000 });
  await page.locator('tr', { hasText: OW }).getByRole('button', { name: 'Download' }).click();
  await page.locator('tr', { hasText: OW }).getByRole('button', { name: 'Use this' }).waitFor({ timeout: 60000 });
  await page.locator('tr', { hasText: OW }).getByRole('button', { name: 'Use this' }).click();
  await page.waitForTimeout(800);
  log('firmware downloaded and chosen');
  await page.screenshot({ path: `${SHOTS}/2-firmware.png`, fullPage: true });
  await needPass('Firmware');
  await needPass('Method and network');
  await needPass('Back up the router');
  await needPass('Copy the image to the router');
  await page.screenshot({ path: `${SHOTS}/3-ready.png`, fullPage: true });
  await needPass('Flash', async c => { await c.locator('input[placeholder="type FLASH"]').fill('FLASH'); });
  await needPass("Restore this PC's network");
  await needPass('Wait for the router');
  await needPass('Verify');
  await needPass('Report');
  const link = card('Report').locator('a', { hasText: 'Download the report' });
  const href = await link.getAttribute('href');
  const rep = await page.evaluate(async h => (await fetch(h)).text(), href);
  log('report: ' + rep.split('\n')[0]);
  await page.screenshot({ path: `${SHOTS}/4-done.png`, fullPage: true });
  await page.click('#logout');
  await page.waitForSelector('#login-pw', { state: 'visible', timeout: 10000 });
  log('logged out');
  console.log('CONSOLE ERRORS: ' + JSON.stringify(errors));
  await browser.close();
})().catch(e => { console.log('UI FAILED: ' + e.message); process.exit(1); });
