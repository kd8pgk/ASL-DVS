const { _electron } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');

const root = path.join(__dirname, '..');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-smoke-'));
const ramBase = path.join(tmp, 'ram');
const dest = path.join(tmp, 'Downloads');
const home = path.join(tmp, 'home');
fs.mkdirSync(ramBase);
fs.mkdirSync(home);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitFor(fn, what, ms = 20000) {
  const until = Date.now() + ms;
  for (;;) {
    let ok = false;
    try {
      ok = await fn();
    } catch {
      ok = false;
    }
    if (ok) return;
    if (Date.now() > until) throw new Error(`timed out waiting for ${what}`);
    await sleep(100);
  }
}

function noProxy(env) {
  const out = {};
  for (const [k, v] of Object.entries(env)) if (!/^(https?|all|no)_proxy$/i.test(k)) out[k] = v;
  out.NO_PROXY = '*';
  out.no_proxy = '*';
  return out;
}

const PDF = Buffer.from('%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n3 0 obj << /Type /Page /Parent 2 0 R >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n', 'latin1');
const ELF = Buffer.concat([Buffer.from([0x7f, 0x45, 0x4c, 0x46, 2, 1, 1, 0]), crypto.randomBytes(4000)]);
const BIG = crypto.randomBytes(400 * 1024);
const BIG2 = crypto.randomBytes(600 * 1024);
const log = [];
let live = 0;
let maxLive = 0;
let dropped = false;

function serveRange(req, res, body, extra = {}) {
  const m = /^bytes=(\d+)-(\d*)$/.exec(req.headers.range || '');
  if (m) {
    const start = Number(m[1]);
    const end = m[2] ? Math.min(Number(m[2]), body.length - 1) : body.length - 1;
    res.writeHead(206, { 'content-range': `bytes ${start}-${end}/${body.length}`, 'content-length': end - start + 1, etag: '"e1"', ...extra });
    return res.end(body.subarray(start, end + 1));
  }
  res.writeHead(200, { 'content-length': body.length, etag: '"e1"', ...extra });
  res.end(body);
}

const server = http.createServer((req, res) => {
  log.push({ url: req.url, range: req.headers.range || '', cookie: req.headers.cookie || '' });
  live += 1;
  maxLive = Math.max(maxLive, live);
  res.on('close', () => {
    live -= 1;
  });
  setTimeout(() => {
    if (req.url === '/report.pdf') return serveRange(req, res, PDF, { 'content-type': 'application/pdf' });
    if (req.url === '/invoice.pdf') return serveRange(req, res, ELF, { 'content-type': 'application/pdf' });
    if (req.url === '/drop.bin') {
      if (!dropped) {
        dropped = true;
        res.writeHead(200, { 'content-length': BIG.length, etag: '"e1"' });
        res.write(BIG.subarray(0, 150 * 1024));
        setTimeout(() => res.socket.destroy(), 100);
        return undefined;
      }
      return serveRange(req, res, BIG, { 'content-disposition': 'attachment; filename="../sneaky.bin"' });
    }
    if (req.url === '/slow.bin') return serveRange(req, res, BIG2);
    res.writeHead(404);
    return res.end();
  }, 300);
});

async function states(win) {
  return win.$$eval('#list li', (els) => els.map((e) => e.dataset.state));
}

async function main() {
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const base = `http://127.0.0.1:${server.address().port}`;
  const env = noProxy({ ...process.env, DD_RAM_BASE: ramBase, DD_DOWNLOADS: dest, HOME: home, XDG_CONFIG_HOME: path.join(home, '.config') });
  const app = await _electron.launch({ executablePath: require('electron'), args: [root, '--no-sandbox'], env });
  const win = await app.firstWindow();
  await win.waitForSelector('#addform');

  assert.equal(await win.evaluate(() => typeof window.require), 'undefined', 'no Node in the page');
  assert.equal(await win.evaluate(() => typeof window.dd.add), 'function');
  const ram = path.join(ramBase, `desktop-downloader-${process.getuid()}`);
  assert.ok(fs.statSync(ram).isDirectory(), 'the RAM folder exists');
  assert.equal(fs.statSync(ram).mode & 0o777, 0o700);
  assert.match(await win.textContent('#dest'), /Downloads$/);

  await win.fill('#link', `${base}/report.pdf\n${base}/drop.bin ${base}/invoice.pdf ftp://nope/x`);
  await win.click('#addbtn');
  await waitFor(async () => (await states(win)).length === 3, 'three items');
  assert.match(await win.textContent('#notice'), /3 added.*Not added: ftp:\/\/nope\/x: ftp links/);
  assert.equal(await win.inputValue('#link'), '');
  await waitFor(async () => (await states(win)).every((s) => s === 'ready'), 'all three in quarantine', 30000);

  assert.equal(maxLive, 1, 'one file at a time');
  const order = log.map((l) => l.url).filter((u, i, a) => a.indexOf(u) === i);
  assert.deepEqual(order, ['/report.pdf', '/drop.bin', '/invoice.pdf'], 'in the order added');
  const dropLog = log.filter((l) => l.url === '/drop.bin');
  assert.equal(dropLog.length, 2);
  assert.match(dropLog[1].range, /^bytes=\d+-$/, 'the dropped file resumed with a range');
  assert.ok(Number(/=(\d+)/.exec(dropLog[1].range)[1]) >= 100 * 1024);
  assert.equal(log.some((l) => l.cookie), false, 'no cookies sent');

  const held = fs.readdirSync(path.join(ram, 'quarantine')).sort();
  assert.deepEqual(held, ['1.bin', '2.bin', '3.bin'], 'all three wait in quarantine');
  assert.equal(fs.existsSync(dest), false, 'nothing reached Downloads before release');

  const row = (i) => win.locator('#list li').nth(i);
  const btnIn = (i, text) => row(i).locator('button', { hasText: new RegExp(`^${text}$`) });
  assert.match(await row(0).textContent(), /PDF/);
  assert.match(await row(1).textContent(), /sneaky\.bin/);
  assert.match(await row(2).textContent(), /held/i);
  assert.match(await row(2).textContent(), /named like a PDF but it is a Linux program/);

  await btnIn(0, 'Release').click();
  await waitFor(async () => (await states(win))[0] === 'released', 'report released');
  assert.deepEqual(fs.readFileSync(path.join(dest, 'report.pdf')), PDF);
  assert.equal(fs.statSync(path.join(dest, 'report.pdf')).mode & 0o111, 0);

  await btnIn(1, 'Release').click();
  await waitFor(async () => (await states(win))[1] === 'released', 'binary released');
  assert.deepEqual(fs.readFileSync(path.join(dest, 'sneaky.bin')), BIG, 'the resumed file is byte for byte right');

  await btnIn(2, 'Release anyway').click();
  assert.equal(fs.existsSync(path.join(dest, 'invoice.pdf')), false, 'one click does not release a held file');
  await btnIn(2, 'Click again to release').click();
  await waitFor(async () => (await states(win))[2] === 'released', 'held file released on the second click');
  assert.equal(fs.statSync(path.join(dest, 'invoice.pdf')).mode & 0o111, 0);
  assert.equal(await btnIn(2, 'Open').count(), 0, 'a held file offers no Open');
  assert.equal(await btnIn(0, 'Open').count(), 1, 'a clean file offers Open');
  assert.deepEqual(fs.readdirSync(path.join(ram, 'quarantine')), [], 'quarantine is empty after release');

  log.length = 0;
  await win.selectOption('#mode', 'on');
  await win.fill('#link', `${base}/slow.bin`);
  await win.click('#addbtn');
  await waitFor(async () => (await states(win))[3] === 'ready', 'slow file in quarantine', 30000);
  assert.deepEqual(log.map((l) => l.range), ['bytes=0-262143', 'bytes=262144-524287', 'bytes=524288-786431'], 'slow line asks in 256 KB pieces');
  assert.match(await win.textContent('#linestate'), /slow/);

  await win.selectOption('#mode', 'auto');
  await win.click('#all');
  await waitFor(async () => (await win.textContent('#all')) === 'Resume all', 'pause all');
  await win.fill('#link', `${base}/report.pdf`);
  await win.click('#addbtn');
  await sleep(800);
  assert.equal((await states(win))[4], 'waiting', 'nothing starts while the queue is paused');
  await win.click('#all');
  await waitFor(async () => (await states(win))[4] === 'ready', 'resumed queue runs');
  await btnIn(4, 'Delete').click();
  await waitFor(async () => (await states(win))[4] === 'cancelled', 'deleted from quarantine');
  await win.click('#clear');
  await waitFor(async () => (await states(win)).length === 1, 'clear finished keeps the unreleased one');

  await app.close();
  await waitFor(() => !fs.existsSync(ram), 'the RAM folder is removed on quit', 10000);
  const walk = (dir) => fs.readdirSync(dir).flatMap((n) => {
    const p = path.join(dir, n);
    return fs.lstatSync(p).isDirectory() ? [p, ...walk(p)] : [p];
  });
  const written = walk(home).map((p) => p.slice(home.length + 1));
  console.log(`written in home: ${written.filter((p) => !p.startsWith('.config/Desktop Downloader/')).join(', ')}`);
  const systemCache = /^(\.config|\.config\/Desktop Downloader|\.cache|\.cache\/fontconfig(\/.*)?|\.local|\.local\/share|\.local\/share\/fonts|\.local\/share\/pki|\.local\/share\/pki\/nssdb(\/(cert9\.db|key4\.db|pkcs11\.txt))?)$/;
  assert.deepEqual(written.filter((p) => !p.startsWith('.config/Desktop Downloader/') && !systemCache.test(p)), [], 'only the data folder and the system font cache are written in home');
  console.log('smoke ok');
}

main().then(() => {
  server.close();
  fs.rmSync(tmp, { recursive: true, force: true });
  process.exit(0);
}, (e) => {
  console.error(e);
  server.close();
  process.exit(1);
});
