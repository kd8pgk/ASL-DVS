const http = require('node:http');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const assert = require('node:assert/strict');
const { _electron } = require('playwright');

const root = path.join(__dirname, '..');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ncd-recover-'));
const names = ['controller', 'talker', 'sysmon', 'nodemon', 'recorder', 'wifimon', 'h44', 'instmon', 'termon', 'piper', 'pibrary', 'lastheard'];

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitFor(fn, what, ms = 10000) {
  const end = Date.now() + ms;
  for (;;) {
    const v = await fn();
    if (v) return v;
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
    await sleep(100);
  }
}

async function main() {
  const ports = {};
  const servers = [];
  const hits = {};
  const cookies = {};
  let silent = '';
  for (const n of names) {
    hits[n] = 0;
    const s = http.createServer((req, res) => {
      if (req.url !== '/') {
        res.end();
        return;
      }
      hits[n] += 1;
      cookies[n] = req.headers.cookie || '';
      if (silent === n) return;
      res.setHeader('content-type', 'text/html');
      res.setHeader('set-cookie', `login-${n}=yes; Max-Age=9999`);
      res.end(`<!doctype html><title>${n}</title><body><header>${n}</header><h1>${n}</h1></body>`);
    });
    await new Promise((r) => s.listen(0, '127.0.0.1', r));
    ports[n] = s.address().port;
    servers.push(s);
  }
  const outside = [];
  const proxy = http.createServer((req, res) => {
    outside.push(req.url);
    res.statusCode = 502;
    res.end();
  });
  proxy.on('connect', (req, sock) => {
    outside.push(req.url);
    sock.end('HTTP/1.1 502 no\r\n\r\n');
  });
  await new Promise((r) => proxy.listen(0, '127.0.0.1', r));
  servers.push(proxy);
  const proxyUrl = `http://127.0.0.1:${proxy.address().port}`;
  const viaProxy = {};
  for (const k of ['http_proxy', 'https_proxy']) {
    viaProxy[k] = proxyUrl;
    viaProxy[k.toUpperCase()] = proxyUrl;
  }
  viaProxy.no_proxy = '127.0.0.1,localhost';
  viaProxy.NO_PROXY = viaProxy.no_proxy;
  const data = path.join(tmp, 'data');
  fs.mkdirSync(data, { recursive: true });
  fs.writeFileSync(path.join(data, 'nodes.json'), JSON.stringify({ version: 1, nodes: [{ id: 'n1', name: 'Stub', host: '127.0.0.1', ports }] }));
  const launch = () => _electron.launch({
    executablePath: require('electron'),
    args: [root, '--no-sandbox'],
    env: { ...process.env, ...viaProxy, NODECONTROLLER_DATA: data, NODECONTROLLER_PROBE_MS: '400', NODECONTROLLER_LOAD_MS: '4000', NODECONTROLLER_TEST_HOME: tmp },
  });
  let app = await launch();
  let win = await app.firstWindow();
  await win.waitForSelector('#pages .group');
  const log = () => fs.readFileSync(path.join(data, 'diagnostics.log'), 'utf8');
  const drop = (pageId, slot) => win.evaluate((a) => window.nc.dropTab({ nodeId: 'n1', ...a }), { pageId, slot });
  const open = (pageId) => win.evaluate((p) => window.nc.openTab('n1', p), pageId);
  const layout = () => win.evaluate(() => window.nc.getLayout());
  const statusOf = async (pageId) => ((await layout()).tabs.find((t) => t.pageId === pageId) || {}).status;
  const slotsNow = async () => (await layout()).slots.map((s) => s.pages.map((p) => p.key).join(','));
  const shown = () => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].contentView.children.filter((v) => v.webContents && v.getVisible()).map((v) => v.webContents.getTitle()).sort().join(' '));
  const inView = (part, code) => app.evaluate(({ BrowserWindow }, a) => {
    const v = BrowserWindow.getAllWindows()[0].contentView.children.find((c) => c.webContents && c.webContents.getURL().includes(a.part));
    v.webContents.executeJavaScript(a.code, true).catch(() => {});
  }, { part: `:${ports[part]}/`, code });
  const crash = (part) => app.evaluate(({ BrowserWindow }, p) => {
    BrowserWindow.getAllWindows()[0].contentView.children.find((c) => c.webContents && c.webContents.getURL().includes(p)).webContents.forcefullyCrashRenderer();
  }, `:${ports[part]}/`);
  const size = (w, h) => app.evaluate(({ BrowserWindow }, s) => BrowserWindow.getAllWindows()[0].setSize(s.w, s.h), { w, h });
  const chord = (modifiers) => app.evaluate(({ BrowserWindow }, m) => {
    const wc = BrowserWindow.getAllWindows()[0].webContents;
    wc.focus();
    wc.sendInputEvent({ type: 'keyDown', keyCode: 'R', modifiers: m });
    wc.sendInputEvent({ type: 'keyUp', keyCode: 'R', modifiers: m });
  }, modifiers);
  let ended = null;
  const watch = () => {
    const p = app.process();
    ended = null;
    p.once('exit', (code, signal) => {
      ended = `${code} ${signal}`;
    });
    return p;
  };
  watch();
  const alive = () => ended === null;

  await drop('controller', 'left');
  await drop('sysmon', 'right');
  await drop('nodemon', 'lower');
  await waitFor(async () => (await shown()) === 'controller nodemon sysmon', 'three pages in the slots');

  await crash('sysmon');
  await waitFor(async () => (await statusOf('sysmon')) === 'failed', 'the crash is seen');
  await waitFor(async () => (await shown()) === 'controller nodemon', 'the crashed page is taken off the screen');
  await size(1000, 640);
  await sleep(400);
  await win.evaluate(() => window.nc.setRatio(0.35));
  await win.evaluate(() => window.nc.setLow(0.3));
  await sleep(400);
  assert.ok(alive(), 'resizing with a crashed page in a slot does not take the app down');
  assert.match(await win.textContent('.pane-msg p'), /stopped working/);
  assert.equal(await win.locator('.pane-msg button', { hasText: 'Restart app' }).count(), 0);
  await win.click('.pane-msg button:has-text("Try again")');
  await waitFor(async () => (await shown()) === 'controller nodemon sysmon', 'the crashed page is back');
  assert.match(log(), /page process gone: n1:sysmon reason=\S+ exit=\d+, memory free \d+ MB/);

  await inView('sysmon', 'window.close()');
  await waitFor(async () => (await statusOf('sysmon')) === 'failed', 'a page that closes itself is seen');
  assert.match(await win.textContent('.pane-msg p'), /closed itself/);
  assert.equal((await open('wifimon')).ok, true);
  await waitFor(async () => (await shown()) === 'wifimon', 'other pages still open after a page closed itself');
  await win.evaluate(() => window.nc.setView('slots'));
  await win.click('.pane-msg button:has-text("Try again")');
  await waitFor(async () => (await shown()) === 'controller nodemon sysmon', 'the closed page is back');

  silent = 'recorder';
  await open('recorder');
  await waitFor(async () => (await statusOf('recorder')) === 'failed', 'a page that never answers is given up');
  assert.match(await win.textContent('.pane-msg p'), /did not answer within 4 seconds/);
  silent = '';
  await win.click('.pane-msg button:has-text("Try again")');
  await waitFor(async () => (await shown()) === 'recorder', 'it opens once its node answers');

  await open('talker');
  await waitFor(async () => (await shown()) === 'talker', 'Node Talker is open');
  await win.evaluate(() => window.nc.setView('slots'));
  await waitFor(async () => (await shown()) === 'controller nodemon sysmon', 'the slots are shown');

  await size(900, 560);
  await waitFor(async () => (await win.evaluate(() => window.innerWidth)) <= 900, 'the smallest window');
  for (const id of ['#reload', '#reset', '#save-split']) {
    const r = await win.locator(id).evaluate((e) => {
      const b = e.getBoundingClientRect();
      return { ok: b.width > 0 && b.left >= 0 && b.right <= window.innerWidth && b.bottom <= window.innerHeight && e.scrollWidth <= e.clientWidth + 1, right: b.right };
    });
    assert.ok(r.ok, `${id} is inside the smallest window`);
  }
  await win.click('#reset');
  await waitFor(async () => (await shown()) === '', 'the pages are hidden under the question');
  const box = await win.locator('#dlg-reset').evaluate((e) => {
    const b = e.getBoundingClientRect();
    return { l: b.left, t: b.top, r: window.innerWidth - b.right, b: window.innerHeight - b.bottom, scroll: e.scrollHeight - e.clientHeight };
  });
  for (const k of ['l', 't', 'r', 'b']) assert.ok(box[k] >= 8, `the question is 8 px inside the window (${k} ${box[k]})`);
  assert.ok(box.scroll <= 0, 'the question fits without scrolling');
  if (process.env.NODECONTROLLER_SHOT) await win.screenshot({ path: process.env.NODECONTROLLER_SHOT });
  await win.click('#r-cancel');
  await waitFor(async () => (await shown()) === 'controller nodemon sysmon', 'Cancel changes nothing');

  const slotsBefore = await slotsNow();
  const before = { ...hits };
  await win.click('#reset');
  await win.click('#r-go');
  await win.waitForFunction(() => /pages were reset/.test(document.getElementById('notice').textContent));
  await waitFor(async () => (await shown()) === 'controller nodemon sysmon', 'the slots are back after the reset');
  assert.deepEqual(await slotsNow(), slotsBefore, 'every page is in its slot');
  for (const n of ['controller', 'sysmon', 'nodemon']) {
    await waitFor(() => hits[n] === before[n] + 1, `${n} is loaded again`);
    assert.match(cookies[n], new RegExp(`login-${n}=yes`), `${n} is still logged in`);
  }
  await waitFor(() => hits.talker === before.talker + 1, 'Node Talker runs again in the background');
  assert.equal(hits.wifimon, before.wifimon, 'a page in the background is loaded when it is opened');
  assert.match(log(), /connections and cache cleared: ok/);
  assert.equal(await win.locator('#dlg-reset[open]').count(), 0);

  await chord(['control', 'shift']);
  await win.waitForSelector('#dlg-reset[open]');
  await sleep(1800);
  assert.equal(hits.controller, before.controller + 1, 'the keys only ask');
  await win.click('#r-cancel');

  const shellReset = log().split('pages reset:').length;
  await app.evaluate(({ BrowserWindow }) => {
    BrowserWindow.getAllWindows()[0].webContents.executeJavaScript('setTimeout(() => { for (;;) {} }, 0)').catch(() => {});
  });
  await sleep(300);
  await chord(['control', 'shift']);
  await waitFor(() => log().split('pages reset:').length === shellReset + 1, 'the keys reset by themselves when the window hangs');
  assert.match(log(), /pages reset: the window did not answer/);
  await waitFor(() => hits.controller === before.controller + 2, 'the pages are loaded again');
  await waitFor(async () => (await shown()) === 'controller nodemon sysmon', 'and shown');
  await waitFor(() => app.evaluate(({ BrowserWindow }) => {
    const wc = BrowserWindow.getAllWindows()[0].webContents;
    return !wc.isCrashed() && !wc.isLoading();
  }), 'the window is back');
  assert.ok(alive());

  await app.evaluate(({ app: a }) => a.quit()).catch(() => {});
  await waitFor(() => !alive(), 'the app closes');
  assert.equal(fs.existsSync(path.join(data, 'running.json')), false, 'cleanly');

  app = await launch();
  const proc = watch();
  win = await app.firstWindow();
  await win.waitForSelector('#pages .group');
  await waitFor(async () => (await shown()) === 'controller nodemon sysmon', 'the pages are back at the next start');
  await app.evaluate(({ app: a }) => {
    a.relaunch = (o) => {
      globalThis.relaunched = o || true;
    };
    a.quit = () => {
      globalThis.quitAsked = true;
    };
    a.exit = () => {};
  });
  await win.click('#reset');
  await win.click('#r-restart');
  await waitFor(() => app.evaluate(() => Boolean(globalThis.relaunched && globalThis.quitAsked)), 'Restart app starts the app again');
  assert.equal(fs.existsSync(path.join(data, 'running.json')), false, 'as a clean exit, so the pages come back');
  assert.deepEqual(outside, [], 'the app contacts nothing but the node');
  proc.kill('SIGKILL');
  await waitFor(() => !alive(), 'the second run ends');
  for (const s of servers) {
    s.closeAllConnections();
    s.close();
  }
  fs.rmSync(tmp, { recursive: true, force: true });
  process.stdout.write('recover ok\n');
  process.exit(0);
}

main().catch((err) => {
  process.stderr.write(`${err && err.stack ? err.stack : err}\n`);
  process.exit(1);
});
