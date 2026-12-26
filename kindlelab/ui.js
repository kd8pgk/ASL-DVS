const { chromium } = require('playwright');
const [, , CODE, BASE, SHOTS, KINDLE] = process.argv;
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', e => errors.push(String(e)));
  page.on('dialog', d => d.accept());
  const t0 = Date.now();
  const log = s => console.log(`[ui ${((Date.now() - t0) / 1000).toFixed(0)}s] ${s}`);
  const kindle = async what => { const t = await (await fetch(`${KINDLE}/kindle/${what}`)).text(); log(`Kindle ${what}: ${t}`); return t; };
  await page.goto('http://127.0.0.1:5556/');
  if (await page.evaluate(() => document.activeElement.id) !== 'login-pw') throw new Error('the cursor is not in the password box');
  await page.fill('#login-pw', CODE);
  await page.click('#login-btn');
  await page.waitForSelector('#steps .step', { timeout: 15000 });
  const card = id => page.locator('#step-' + id);
  const chip = async id => (await card(id).locator('.chip').getAttribute('class')).replace('chip ', '');
  const idle = async () => { await page.waitForFunction(async () => (await (await fetch('/api/job', { headers: { 'X-Requested-With': 'XMLHttpRequest' } })).json()).state !== 'running', null, { timeout: 120000, polling: 300 }); await page.waitForTimeout(1300); };
  const click = async loc => { await loc.waitFor(); for (let i = 0; i < 60 && await loc.isDisabled(); i++) await page.waitForTimeout(250); await loc.click(); await page.waitForTimeout(400); };
  async function step(id, want, during) {
    await click(card(id).locator('button.go'));
    if (during) await during();
    await idle();
    let st = await chip(id);
    for (let i = 0; i < 20 && (st === 'running' || st === 'todo'); i++) { await page.waitForTimeout(250); st = await chip(id); }
    log(`${id}: ${st}`);
    for (const t of await card(id).locator('ul.tests li').allInnerTexts()) if (!/^pass/i.test(t)) log('    ' + t.replace(/\n/g, ' '));
    if (st !== want) { await page.screenshot({ path: `${SHOTS}/fail-${id}.png`, fullPage: true }); throw new Error(`${id} -> ${st}, wanted ${want}`); }
  }
  async function job(loc) {
    await click(loc);
    await idle();
    const bad = await page.locator('#jobtests li').filter({ has: page.locator('.lv.fail') }).allInnerTexts();
    if (bad.length) throw new Error('job failed: ' + bad.join('; '));
  }
  async function version(text) { await page.fill('#s-version', text); await click(page.locator('#b-save')); }
  const btn = (id, name) => card(id).getByRole('button', { name });
  await step('preflight', 'pass');
  await version('3.3 (611680021)');
  await step('kindle', 'pass');
  await step('files', 'pass');
  await step('firmware', 'fail');
  await card('firmware').locator('input[type=checkbox]').check();
  for (const [v, b] of [['3.4', 2004500001], ['3.4.2', 2687240004], ['3.4.3', 3543620001]]) {
    await page.fill('#impbox', `${BASE}/Update_kindle_${v}_B008.bin`);
    await job(page.getByRole('button', { name: 'Add a file' }));
    await job(btn('firmware', 'Copy Update_kindle_' + v + '_'));
    const said = await kindle('update');
    if (!said.includes(`${v} (${b})`)) throw new Error('the Kindle did not take ' + v);
    await version(`Version: ${v} (${b})`);
  }
  await page.screenshot({ path: `${SHOTS}/1-updated.png`, fullPage: true });
  await step('firmware', 'pass');
  await click(page.locator('#tab-ssh'));
  if (await page.locator('#steps .step').count() !== 3) throw new Error('the SSH tab does not show its three steps');
  if (!(await page.locator('#sshnext').innerText()).includes('below')) throw new Error('the SSH tab does not say what is next');
  if (await page.locator('#t-open').isEnabled()) throw new Error('the terminal can open before the Kindle is connected');
  await job(btn('jailbreak', 'Download'));
  await job(btn('jailbreak', 'Copy it'));
  await step('jailbreak', 'fail');
  if (!(await kindle('update')).startsWith('Update successful')) throw new Error('jailbreak refused');
  await card('jailbreak').locator('input[type=checkbox]').check();
  await page.waitForTimeout(500);
  await step('jailbreak', 'pass');
  await job(btn('usbnet', 'Download'));
  await job(btn('usbnet', 'Copy it'));
  if (!(await kindle('update')).startsWith('Update successful')) throw new Error('usbnet refused');
  await step('usbnet', 'pass');
  await step('connect', 'pass', async () => { await page.waitForTimeout(3000); await kindle('toggle'); });
  if (!(await page.locator('#sshnext').innerText()).includes('SSH is running')) throw new Error('the SSH tab does not say that SSH is running');
  await page.screenshot({ path: `${SHOTS}/5-ssh-tab.png`, fullPage: true });
  await click(page.locator('#tab-steps'));
  await step('inside', 'pass');
  await step('backup', 'pass');
  await page.screenshot({ path: `${SHOTS}/2-backup.png`, fullPage: true });
  const screen = async want => { await page.locator('#termhost').scrollIntoViewIfNeeded(); for (let i = 0; i < 60; i++) { if ((await page.locator('#termhost .xterm-rows').innerText()).replace(/\u00a0/g, ' ').includes(want)) return; await page.waitForTimeout(250); } await page.screenshot({ path: `${SHOTS}/fail-terminal.png`, fullPage: true }); throw new Error(`the terminal never showed ${want}: ` + JSON.stringify(await page.locator('#termhost .xterm-rows').innerText())); };
  const type = async t => { await page.locator('#termhost textarea').focus(); await page.keyboard.type(t); await page.keyboard.press('Enter'); };
  await click(page.locator('#tab-ssh'));
  await click(page.locator('#t-open'));
  await type('echo kf-$((40+2)) $(gasgauge-info -c)');
  await screen('kf-42 87%');
  await type('~.');
  await type('echo still-$((1+1))');
  await screen('still-2');
  await page.locator('#termbox').screenshot({ path: `${SHOTS}/5-terminal.png` });
  await page.reload();
  await screen('still-2');
  await type('echo again-$((2+3))');
  await screen('again-5');
  for (const [w, h] of [[1280, 900], [390, 780], [320, 480]]) {
    await page.setViewportSize({ width: w, height: h });
    await click(page.locator('#t-size'));
    const b = await page.locator('#termbox').boundingBox();
    if (b.x < 7 || b.y < 7 || b.x + b.width > w - 7 || b.y + b.height > h - 7) throw new Error(`the large terminal leaves the window at ${w}: ` + JSON.stringify(b));
    await type('stty size; echo size-$((w=' + w + '))');
    await screen('size-' + w);
    await page.screenshot({ path: `${SHOTS}/6-terminal-w${w}.png` });
    await click(page.locator('#t-size'));
  }
  await page.setViewportSize({ width: 1280, height: 900 });
  for (const w of [390, 320]) { await page.setViewportSize({ width: w, height: 560 }); await page.waitForTimeout(300); const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth); if (over > 0) throw new Error(`the SSH tab is ${over} px too wide at ${w}`); }
  await page.setViewportSize({ width: 1280, height: 900 });
  log('terminal: pass');
  await click(page.locator('#tab-steps'));
  await step('finish', 'pass');
  await page.waitForFunction(() => document.getElementById('termnote').textContent.includes('USB link was closed'), null, { timeout: 10000 });
  await kindle('toggle');
  await step('report', 'pass');
  const rep = await page.evaluate(async () => (await fetch('/api/report')).text());
  if (!rep.includes('[PASS] System backup')) throw new Error('the report does not name the backup');
  for (const [w, h] of [[1280, 900], [390, 780], [320, 560]]) {
    await page.setViewportSize({ width: w, height: h });
    await page.waitForTimeout(300);
    const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (over > 0) throw new Error(`the page is ${over} px too wide at ${w}: ` + await page.evaluate(() => [...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > window.innerWidth).slice(0, 6).map(e => e.tagName + '#' + e.id + '.' + e.className).join(' ')));
    await page.screenshot({ path: `${SHOTS}/3-w${w}.png`, fullPage: true });
  }
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.click('[data-theme-set=light]');
  await page.screenshot({ path: `${SHOTS}/4-light.png`, fullPage: true });
  await page.click('#logout');
  await page.waitForSelector('#login-pw', { state: 'visible', timeout: 10000 });
  const real = errors.filter(e => !e.includes('401'));
  if (real.length) throw new Error('console errors: ' + JSON.stringify(real));
  await browser.close();
})().catch(e => { console.log('UI FAILED: ' + e.message); process.exit(1); });
