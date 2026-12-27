const http = require('node:http');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { _electron } = require('playwright');
const { version } = require('../package.json');

const root = path.join(__dirname, '..');
const tmp = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'ncd-update-')));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const NEXT = version.replace(/^(\d+)\.(\d+)\..*$/, (m, a, b) => `${a}.${Number(b) + 1}.0`);

async function waitFor(fn, what, ms = 10000) {
  const end = Date.now() + ms;
  for (;;) {
    const v = await fn();
    if (v) return v;
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
    await sleep(50);
  }
}

async function main() {
  const file = Buffer.concat([Buffer.from([0x7f, 0x45, 0x4c, 0x46, 2, 1, 1, 0, 0x41, 0x49, 2]), crypto.randomBytes(3e6)]);
  const good = crypto.createHash('sha256').update(file).digest('hex');
  const gh = { latest: version, digest: good, cut: 0, slow: 0, away: false, asked: [] };
  const other = http.createServer((req, res) => {
    gh.asked.push(`other ${req.url}`);
    res.end(file);
  });
  await new Promise((r) => other.listen(0, '127.0.0.1', r));
  const srv = http.createServer(async (req, res) => {
    gh.asked.push(`${req.url}${req.headers.range ? ` ${req.headers.range}` : ''}${req.headers.cookie ? ' cookie' : ''}`);
    const json = (o) => {
      res.setHeader('content-type', 'application/json');
      res.setHeader('set-cookie', 'a=b');
      res.end(JSON.stringify(o));
    };
    if (req.url.includes('/matching-refs/')) return json([{ ref: 'refs/tags/desktop-v0.3.0' }, { ref: `refs/tags/desktop-v${gh.latest}` }]);
    if (req.url.includes('/releases/tags/')) return json({ tag_name: `desktop-v${gh.latest}`, assets: [{ name: `NodeController-${gh.latest}.AppImage`, size: file.length, digest: `sha256:${gh.digest}` }] });
    if (req.url.includes('/releases/download/')) {
      res.writeHead(302, { location: gh.away ? `http://127.0.0.1:${other.address().port}/stolen` : '/files/blob?signed=1' });
      return res.end();
    }
    const from = req.headers.range ? Number(/^bytes=(\d+)-$/.exec(req.headers.range)[1]) : 0;
    res.writeHead(from ? 206 : 200, { 'content-length': file.length - from, ...(from ? { 'content-range': `bytes ${from}-${file.length - 1}/${file.length}` } : {}) });
    const { cut } = gh;
    gh.cut = 0;
    for (let i = from; i < file.length; i += 1e5) {
      if (res.destroyed) return undefined;
      if (cut && i - from >= cut) return res.destroy();
      res.write(file.subarray(i, i + 1e5));
      if (gh.slow) await sleep(gh.slow);
    }
    return res.end();
  });
  await new Promise((r) => srv.listen(0, '127.0.0.1', r));

  const data = path.join(tmp, 'data');
  const home = path.join(tmp, 'home');
  const downloads = path.join(home, 'Downloads');
  fs.mkdirSync(downloads, { recursive: true });
  fs.mkdirSync(path.join(home, 'Desktop'));
  const old = path.join(downloads, `NodeController-${version}.AppImage`);
  const next = path.join(downloads, `NodeController-${NEXT}.AppImage`);
  const copy = path.join(home, '.local', 'share', 'node-controller', 'NodeController.AppImage');
  fs.writeFileSync(old, 'old version');
  const launch = (more = {}) => _electron.launch({
    executablePath: require('electron'),
    args: [root, '--no-sandbox'],
    env: { ...process.env, NODECONTROLLER_DATA: data, NODECONTROLLER_TEST_APPIMAGE: old, NODECONTROLLER_TEST_HOME: home, NODECONTROLLER_TEST_UPDATE: `http://127.0.0.1:${srv.address().port}`, ...more },
  });
  let app = await launch();
  let win = await app.firstWindow();
  const text = () => win.textContent('#update-text');
  const boxShown = () => win.locator('#update-box').isVisible();
  const oldStays = () => assert.equal(fs.readFileSync(old, 'utf8'), 'old version');
  await win.waitForSelector('#update:not([hidden])');
  assert.equal(await win.locator('#import, #export').count(), 0, 'Import and Export are gone');
  assert.deepEqual(await win.locator('.bar button:visible').allTextContents(), ['Add node', 'Update', 'Add to menu']);
  await win.click('#launcher');
  await waitFor(() => fs.existsSync(copy), 'the menu copy');
  await sleep(1500);
  assert.deepEqual(gh.asked, [], 'nothing is asked before Update is pressed');

  await win.click('#update');
  await win.waitForFunction(() => /This is the newest version/.test(document.getElementById('notice').textContent));
  assert.equal(await boxShown(), false);
  assert.equal(gh.asked.length, 1, 'only the version is looked up');
  oldStays();

  gh.latest = NEXT;
  gh.away = true;
  await win.click('#update');
  await waitFor(async () => /not GitHub/.test(await text()), 'a download sent to another address is refused');
  assert.equal(gh.asked.some((a) => a.startsWith('other')), false, 'that address is never asked');
  gh.away = false;

  gh.digest = 'c'.repeat(64);
  await win.click('#update-again');
  await waitFor(async () => /thrown away/.test(await text()), 'a file that does not match is thrown away');
  assert.match(await win.getAttribute('#update-box', 'class'), /bad/);
  gh.digest = good;
  oldStays();
  await win.click('#update-close');
  assert.equal(await boxShown(), false);

  gh.slow = 40;
  gh.asked.length = 0;
  await win.click('#update');
  await waitFor(async () => /: [1-9]\d?%/.test(await text()), 'the progress');
  assert.equal(await win.locator('#update').isDisabled(), true);
  await app.evaluate(({ BrowserWindow }) => {
    const b = BrowserWindow.getAllWindows()[0];
    b.unmaximize();
    b.setContentSize(900, 560);
  });
  await win.waitForFunction(() => window.innerHeight === 560);
  const seen = await win.evaluate(() => {
    const box = (id) => document.getElementById(id).getBoundingClientRect();
    const side = document.getElementById('side').getBoundingClientRect();
    return { fill: box('update-fill').width / box('update-meter').width, now: Number(document.getElementById('update-meter').getAttribute('aria-valuenow')),
      inside: ['update-box', 'update-meter', 'update-stop', 'add', 'power'].every((id) => { const r = box(id); return r.height > 0 && r.left >= side.left && r.right <= side.right && r.bottom <= window.innerHeight; }) };
  });
  assert.ok(seen.fill > 0 && seen.fill < 1 && Math.abs(seen.fill * 100 - seen.now) < 25, JSON.stringify(seen));
  assert.equal(seen.inside, true, 'the box fits at the smallest window');
  if (process.env.NC_SHOT) await win.screenshot({ path: `${process.env.NC_SHOT}downloading.png` });
  await win.click('#update-stop');
  await waitFor(async () => /^Stopped at \d+%/.test(await text()), 'Stop');
  oldStays();
  await app.close();

  app = await launch();
  win = await app.firstWindow();
  await win.waitForSelector('#update:not([hidden])');
  gh.asked.length = 0;
  gh.slow = 5;
  gh.cut = 8e5;
  await win.click('#update');
  await waitFor(async () => /is in place/.test(await text()), 'the new version', 20000);
  const parts = gh.asked.filter((a) => a.startsWith('/files/'));
  assert.equal(parts.length, 2, 'one drop, one more try');
  assert.ok(parts.every((a) => / bytes=[1-9]\d+-$/.test(a)), `a download goes on from the part that is here: ${parts}`);
  assert.equal(gh.asked.some((a) => /cookie/.test(a)), false, 'no cookies are kept or sent');
  assert.equal(fs.existsSync(old), false, 'the old version is gone');
  for (const f of [next, copy]) {
    assert.ok(fs.readFileSync(f).equals(file), f);
    assert.equal(fs.statSync(f).mode & 0o777, 0o755);
  }
  assert.equal(fs.readFileSync(path.join(path.dirname(copy), 'version'), 'utf8').trim(), NEXT);
  assert.deepEqual(fs.readdirSync(downloads), [path.basename(next)]);
  assert.deepEqual(fs.readdirSync(path.join(data, 'update')), []);
  await waitFor(async () => !(await win.locator('#launcher').isVisible()), 'the menu button waits for the restart');
  assert.equal(await win.textContent('#update'), 'Restart to update');
  if (process.env.NC_SHOT) await win.screenshot({ path: `${process.env.NC_SHOT}ready.png` });
  await win.click('#update-close');
  assert.equal(await boxShown(), false, 'Later');
  await win.click('#update');
  assert.equal(await boxShown(), true);
  await app.evaluate(({ app: a }) => {
    a.relaunch = (o) => { globalThis.relaunched = o; };
    a.quit = () => { globalThis.quitAsked = true; };
    a.exit = () => {};
  });
  await win.click('#update-restart');
  const how = await waitFor(() => app.evaluate(() => globalThis.quitAsked && globalThis.relaunched), 'Restart now');
  assert.equal(how.execPath, next, 'the new version is started');
  const proc = app.process();
  proc.kill('SIGKILL');
  await waitFor(() => proc.exitCode !== null || proc.signalCode !== null, 'the end');

  app = await launch({ NODECONTROLLER_TEST_APPIMAGE: '' });
  win = await app.firstWindow();
  await win.waitForSelector('#add');
  await sleep(500);
  assert.equal(await win.locator('#update').isVisible(), false, 'a copy that is no AppImage has no Update');
  await app.close();
  for (const s of [srv, other]) {
    s.closeAllConnections();
    s.close();
  }
  fs.rmSync(tmp, { recursive: true, force: true });
  process.stdout.write('update ok\n');
  process.exit(0);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
