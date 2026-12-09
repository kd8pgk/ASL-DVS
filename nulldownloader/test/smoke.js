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
const oldData = path.join(home, '.config', 'Desktop Downloader');
fs.mkdirSync(oldData, { recursive: true });
fs.writeFileSync(path.join(oldData, 'feeds.json'), '{"format":1,"feeds":[]}');
const oldRam = path.join(ramBase, `desktop-downloader-${process.getuid()}`);
fs.mkdirSync(path.join(oldRam, 'dlq'), { recursive: true, mode: 0o700 });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function openMenu(w) {
  if (await w.locator('#menu').isHidden()) await w.click('#menubtn');
}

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
const MP3 = Buffer.concat([Buffer.from('ID3'), Buffer.from([3, 0, 0, 0, 0, 0, 0]), Buffer.from([0xff, 0xfb, 0x90, 0x00]), Buffer.alloc(4000)]);
const EPUB = Buffer.concat([Buffer.from([0x50, 0x4b, 0x03, 0x04]), Buffer.alloc(26), Buffer.from('mimetypeapplication/epub+zip'), Buffer.alloc(3000)]);
let lvDropped = false;
const EPISODES = [['1', '2026-10-01', 'Episode One'], ['2', '2026-11-01', 'Episode Two'], ['3', '2026-11-30', 'Episode Three']];
function podcastXml() {
  const items = EPISODES.map(([n, d, t]) => `<item><title>${t}</title><guid>ep-${n}</guid><pubDate>${new Date(`${d}T09:00:00Z`).toUTCString()}</pubDate><enclosure url="/ep/${n}.mp3" type="audio/mpeg" length="${MP3.length}"/></item>`).join('');
  return `<?xml version="1.0"?><rss version="2.0"><channel><title>My Show</title>${items}</channel></rss>`;
}
const MP4 = Buffer.concat([Buffer.from([0, 0, 0, 16]), Buffer.from('ftypisom'), Buffer.from([0, 0, 2, 0]), Buffer.from([0, 0, 0x07, 0xd8]), Buffer.from('mdat'), Buffer.alloc(2000)]);
const TS = (fill) => {
  const b = Buffer.alloc(188 * 20, fill);
  for (let i = 0; i < 20; i += 1) b[i * 188] = 0x47;
  return b;
};
const HLS_MASTER = '#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1500000,RESOLUTION=1280x720\n720/index.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=600000,RESOLUTION=640x360\n360/index.m3u8\n';
const HLS_MEDIA = '#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\nseg0.ts\n#EXTINF:4,\nseg1.ts\n#EXTINF:2,\nseg2.ts\n#EXT-X-ENDLIST\n';
const SRT = Buffer.from('1\n00:00:01,000 --> 00:00:02,000\nThey are coming to get you\n');
const ZIP = Buffer.concat([Buffer.from([0x50, 0x4b, 0x03, 0x04]), crypto.randomBytes(3000)]);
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

const SLOWBODY = crypto.randomBytes(900 * 1024);

function trickle(req, res) {
  const m = /^bytes=(\d+)-$/.exec(req.headers.range || '');
  const start = m ? Number(m[1]) : 0;
  const head = { etag: '"t1"', 'content-length': SLOWBODY.length - start };
  if (m) head['content-range'] = `bytes ${start}-${SLOWBODY.length - 1}/${SLOWBODY.length}`;
  res.writeHead(m ? 206 : 200, head);
  let at = start;
  const t = setInterval(() => {
    if (res.destroyed) return clearInterval(t);
    const next = Math.min(SLOWBODY.length, at + 16 * 1024);
    res.write(SLOWBODY.subarray(at, next));
    at = next;
    if (at >= SLOWBODY.length) {
      clearInterval(t);
      res.end();
    }
    return undefined;
  }, 100);
  res.on('close', () => clearInterval(t));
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
    if (req.url.startsWith('/trickle')) return trickle(req, res);
    if (req.url === '/roomy.bin') return serveRange(req, res, BIG);
    if (req.url === '/files/') {
      res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
      return res.end('<!doctype html><title>Files</title><a href="a.zip">A</a> <a href="b.pdf">B</a> <a href="/about">About</a><img src="pic.png"><script>location="/elsewhere"</script>');
    }
    if (req.url === '/files/a.zip') return serveRange(req, res, ZIP);
    if (req.url === '/files/b.pdf') return serveRange(req, res, PDF);
    if (req.url === '/files/pic.png') return serveRange(req, res, ZIP);
    if (req.url.split('?')[0] === '/private.bin' || req.url === '/private-away') {
      if (req.headers.cookie !== 'sid=ok') {
        res.writeHead(401, { 'www-authenticate': 'Basic realm="lab"' });
        return res.end();
      }
      if (req.url === '/private-away') {
        res.writeHead(302, { location: `http://localhost:${server.address().port}/landing.bin` });
        return res.end();
      }
      return serveRange(req, res, BIG);
    }
    if (req.url === '/landing.bin') return serveRange(req, res, BIG2);
    if (req.url === '/show/') {
      res.writeHead(200, { 'content-type': 'text/html' });
      return res.end('<!doctype html><head><title>My Show</title><link rel="alternate" type="application/rss+xml" title="My Show" href="/podcast.xml"></head><p>Listen</p>');
    }
    if (req.url === '/podcast.xml') {
      res.writeHead(200, { 'content-type': 'application/rss+xml' });
      return res.end(podcastXml());
    }
    if (/^\/ep\/\d\.mp3$/.test(req.url)) return serveRange(req, res, MP3, { 'content-type': 'audio/mpeg' });
    const port = server.address().port;
    if (req.url === '/ebooks/1342.rdf') {
      res.writeHead(200, { 'content-type': 'application/rdf+xml' });
      return res.end(fs.readFileSync(path.join(__dirname, 'fixtures', 'gutenberg-1342.rdf'), 'utf8').replaceAll('https://www.gutenberg.org/', `http://www.gutenberg.org:${port}/`));
    }
    if (req.url === '/ebooks/1342.epub.noimages') return serveRange(req, res, EPUB, { 'content-type': 'application/epub+zip' });
    if (req.url === '/pride-and-prejudice-by-jane-austen/') {
      res.writeHead(200, { 'content-type': 'text/html' });
      return res.end('<!doctype html><title>Pride and Prejudice</title><a href="https://librivox.org/rss/52">RSS</a><a href="/rss/52">feed</a>');
    }
    if (req.url === '/api/feed/audiobooks/?id=52&format=json&extended=1') {
      res.writeHead(200, { 'content-type': 'application/json' });
      return res.end(fs.readFileSync(path.join(__dirname, 'fixtures', 'librivox-52.json'), 'utf8').replaceAll('https://www.archive.org/', `http://www.archive.org:${port}/`).replaceAll('https://librivox.org/', `http://librivox.org:${port}/`));
    }
    if (/^\/download\/pride_and_prejudice_librivox\/prideandprejudice_0[12]_austen_64kb\.mp3$/.test(req.url)) {
      if (req.url.includes('_02_') && !lvDropped) {
        lvDropped = true;
        res.writeHead(200, { 'content-length': MP3.length, etag: '"m2"' });
        res.write(MP3.subarray(0, 1000));
        setTimeout(() => res.socket.destroy(), 100);
        return undefined;
      }
      return serveRange(req, res, MP3, { 'content-type': 'audio/mpeg', etag: '"m2"' });
    }
    if (req.url === '/metadata/night_of_the_living_dead') {
      res.writeHead(200, { 'content-type': 'application/json' });
      return res.end(fs.readFileSync(path.join(__dirname, 'fixtures', 'archive-item.json'), 'utf8'));
    }
    if (/^\/download\/night_of_the_living_dead\/subs\/part%20[12]\.srt$/.test(req.url)) return serveRange(req, res, SRT, { 'content-type': 'application/x-subrip' });
    if (req.url === '/api/v1/videos/kkGMgK9ZtnKfYAgnEtQxbv') {
      res.writeHead(200, { 'content-type': 'application/json' });
      return res.end(fs.readFileSync(path.join(__dirname, 'fixtures', 'peertube-video.json'), 'utf8').replaceAll('https://framatube.org', `http://tube.example:${port}`));
    }
    if (req.url === '/download/web-videos/9c9de5e8-360.mp4') return serveRange(req, res, MP4, { 'content-type': 'video/mp4' });
    if (req.url === '/hls/ep1/master.m3u8' || req.url === '/hls/ep1/360/index.m3u8' || req.url === '/hls/live.m3u8') {
      res.writeHead(200, { 'content-type': 'application/vnd.apple.mpegurl' });
      return res.end(req.url === '/hls/ep1/master.m3u8' ? HLS_MASTER : req.url === '/hls/live.m3u8' ? HLS_MEDIA.replace('#EXT-X-ENDLIST\n', '') : HLS_MEDIA);
    }
    const seg = /^\/hls\/ep1\/360\/seg([0-2])\.ts$/.exec(req.url);
    if (seg) return serveRange(req, res, TS(Number(seg[1]) + 1), { 'content-type': 'video/mp2t' });
    if (req.url === '/w/abcdefghijkmnopqrstuvw') {
      res.writeHead(200, { 'content-type': 'text/html' });
      return res.end('<!doctype html><title>Not a video</title><a href="/doc.pdf">doc</a>');
    }
    res.writeHead(404);
    return res.end();
  }, 300);
});

async function win2Click(w, id, text) {
  await w.locator(`#list li[data-id="${id}"] button`, { hasText: new RegExp(`^${text}$`) }).click();
}

async function setLine(w, label) {
  for (let i = 0; i < 3; i += 1) {
    await openMenu(w);
    if ((await w.textContent('#linebtn')) === `Line: ${label}`) return;
    await w.click('#linebtn');
  }
  assert.equal(await w.textContent('#linebtn'), `Line: ${label}`);
}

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
  const ram = path.join(ramBase, `null-downloader-${process.getuid()}`);
  assert.ok(fs.statSync(ram).isDirectory(), 'the RAM folder exists');
  assert.equal(fs.existsSync(oldRam), false, 'the old Desktop Downloader RAM folder was moved to the new name');
  assert.equal(fs.existsSync(oldData), false, 'the old Desktop Downloader data folder was moved');
  assert.equal(fs.readFileSync(path.join(home, '.config', 'Null Downloader', 'feeds.json'), 'utf8'), '{"format":1,"feeds":[]}', 'with its contents');
  assert.equal(fs.statSync(ram).mode & 0o777, 0o700);
  assert.match(await win.textContent('#dest'), /Downloads$/);

  await win.fill('#link', `${base}/report.pdf\n${base}/drop.bin ${base}/invoice.pdf ftp://nope/x`);
  await win.click('#addbtn');
  await waitFor(async () => (await states(win)).length === 3, 'three items');
  await waitFor(async () => /3 added.*Not added: ftp:\/\/nope\/x: ftp links/.test(await win.textContent('#notice')), 'the notice about the three added and the refused one');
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
  assert.equal(await btnIn(0, 'Open in Null Reader').isDisabled(), true, 'a released PDF offers Open in Null Reader, off until Null Reader takes its links');
  assert.equal((await win.evaluate(() => window.dd.state())).nullreader, false);

  await btnIn(1, 'Release').click();
  await waitFor(async () => (await states(win))[1] === 'released', 'binary released');
  assert.deepEqual(fs.readFileSync(path.join(dest, 'sneaky.bin')), BIG, 'the resumed file is byte for byte right');

  await btnIn(2, 'Release anyway').click();
  assert.equal(fs.existsSync(path.join(dest, 'invoice.pdf')), false, 'one click does not release a held file');
  assert.match(await row(2).textContent(), /Click again to release it to Downloads/);
  await btnIn(2, 'Release now').click();
  await waitFor(async () => (await states(win))[2] === 'released', 'held file released on the second click');
  assert.equal(fs.statSync(path.join(dest, 'invoice.pdf')).mode & 0o111, 0);
  assert.equal(await btnIn(2, 'Open').count(), 0, 'a held file offers no Open');
  assert.equal(await btnIn(0, 'Open').count(), 1, 'a clean file offers Open');
  assert.deepEqual(fs.readdirSync(path.join(ram, 'quarantine')), [], 'quarantine is empty after release');

  log.length = 0;
  await setLine(win, 'Slow');
  await win.fill('#link', `${base}/slow.bin`);
  await win.click('#addbtn');
  await waitFor(async () => (await states(win))[3] === 'ready', 'slow file in quarantine', 30000);
  assert.deepEqual(log.map((l) => l.range), ['bytes=0-262143', 'bytes=262144-524287', 'bytes=524288-786431'], 'slow line asks in 256 KB pieces');
  assert.match(await win.textContent('#linetext'), /Slow line/);

  await setLine(win, 'Auto');
  await openMenu(win);
  assert.equal(await win.textContent('#linksbtn'), 'Links: Off');
  await win.click('#linksbtn');
  await waitFor(async () => (await win.textContent('#linksbtn')) === 'Links: On (one link)', 'links gate on');
  await win.click('#linksbtn');
  await waitFor(async () => (await win.textContent('#linksbtn')) === 'Links: Off', 'links gate off');
  await openMenu(win);
  await win.click('#all');
  await waitFor(async () => (await win.textContent('#all')) === 'Resume all', 'pause all');
  await win.fill('#link', `${base}/report.pdf`);
  await win.click('#addbtn');
  await sleep(800);
  assert.equal((await states(win))[4], 'waiting', 'nothing starts while the queue is paused');
  await openMenu(win);
  await win.click('#all');
  await waitFor(async () => (await states(win))[4] === 'ready', 'resumed queue runs');
  await btnIn(4, 'Discard').click();
  await waitFor(async () => (await states(win))[4] === 'cancelled', 'deleted from quarantine');
  await openMenu(win);
  await win.click('#clear');
  await waitFor(async () => (await states(win)).length === 1, 'clear finished keeps the unreleased one');

  await app.close();
  const dataDir = path.join(home, '.config', 'Null Downloader');
  const saved = () => JSON.parse(fs.readFileSync(path.join(dataDir, 'queue.json'), 'utf8'));
  assert.ok(fs.existsSync(path.join(ram, 'quarantine', '4.bin')), 'a checked file waiting for release stays in RAM after quit');
  assert.deepEqual(saved().items.map((i) => [i.id, i.state]), [[4, 'ready']]);
  assert.equal(fs.statSync(path.join(dataDir, 'queue.json')).mode & 0o777, 0o600);

  const launch = (extra = {}) => _electron.launch({ executablePath: require('electron'), args: [root, '--no-sandbox'], env: { ...env, ...extra } });
  const stateOf = (w) => w.evaluate(() => window.dd.state());
  const itemOf = async (w, id) => (await stateOf(w)).items.find((i) => i.id === id);

  let app2 = await launch();
  let w2 = await app2.firstWindow();
  await w2.waitForSelector('#addform');
  await waitFor(async () => (await states(w2))[0] === 'ready', 'the checked file is back after a restart');
  assert.match(await w2.textContent('#notice'), /1 item picked up/);
  assert.equal((await stateOf(w2)).line.mode, 'auto');

  log.length = 0;
  await w2.fill('#link', `${base}/trickle-a.bin`);
  await w2.click('#addbtn');
  await waitFor(async () => ((await itemOf(w2, 6)) || {}).got > 200 * 1024, 'half the slow file has arrived');
  await app2.close();
  const partA = path.join(ram, 'dlq', '6.part');
  const kept = fs.statSync(partA).size;
  assert.ok(kept > 200 * 1024 && kept < SLOWBODY.length, `the partial file stays in RAM (${kept} bytes)`);
  assert.equal(saved().items.find((i) => i.id === 6).validator, '"t1"');

  log.length = 0;
  app2 = await launch();
  w2 = await app2.firstWindow();
  await w2.waitForSelector('#addform');
  await waitFor(async () => ((await itemOf(w2, 6)) || {}).state === 'ready', 'the slow file finishes after the restart', 30000);
  const resumed = log.filter((l) => l.url === '/trickle-a.bin');
  assert.equal(resumed.length, 1);
  assert.equal(resumed[0].range, `bytes=${kept}-`, 'it resumed from the last byte on disk, not from the start');
  await win2Click(w2, 6, 'Release');
  await waitFor(async () => (await itemOf(w2, 6)).state === 'released', 'the resumed file released');
  assert.deepEqual(fs.readFileSync(path.join(dest, 'trickle-a.bin')), SLOWBODY, 'the resumed file is byte for byte right');

  await w2.fill('#link', `${base}/trickle-b.bin`);
  await w2.click('#addbtn');
  await waitFor(async () => ((await itemOf(w2, 7)) || {}).got > 100 * 1024, 'part of the next slow file has arrived');
  await app2.close();
  fs.rmSync(ram, { recursive: true, force: true });

  log.length = 0;
  app2 = await launch();
  w2 = await app2.firstWindow();
  await w2.waitForSelector('#addform');
  await waitFor(async () => /gone from the RAM folder/.test(await w2.textContent('#notice')), 'the lost files are reported');
  await waitFor(async () => ((await itemOf(w2, 4)) || {}).state === 'ready', 'the lost checked file downloads again', 30000);
  const lostPath = new URL((await itemOf(w2, 4)).url).pathname;
  assert.ok(log.some((l) => l.url === lostPath), 'a checked file lost with the RAM folder goes back in the queue and is fetched again');
  await waitFor(async () => ((await itemOf(w2, 7)) || {}).state === 'ready', 'the lost slow file downloads again', 40000);
  assert.equal(log.find((l) => l.url === '/trickle-b.bin').range, '', 'after a reboot the lost file starts from the beginning');
  await app2.close();

  app2 = await launch({ DD_RAM_FREE: String(64 * 1024 * 1024 + 100 * 1024) });
  w2 = await app2.firstWindow();
  await w2.waitForSelector('#addform');
  await w2.fill('#link', `${base}/roomy.bin`);
  await w2.click('#addbtn');
  await waitFor(async () => ((await itemOf(w2, 8)) || {}).state === 'room', 'a file too big for RAM waits for room');
  assert.match((await itemOf(w2, 8)).reason, /not enough room in the RAM folder/);
  await win2Click(w2, 8, 'Stage on disk');
  await waitFor(async () => ((await itemOf(w2, 8)) || {}).state === 'ready', 'the staged file is checked on disk', 30000);
  assert.ok(fs.existsSync(path.join(dataDir, 'staging', 'quarantine', '8.bin')), 'it waits in the disk quarantine');
  assert.equal(fs.statSync(path.join(dataDir, 'staging')).mode & 0o777, 0o700);
  assert.match(await w2.locator('#list li[data-id="8"]').textContent(), /staged on disk/);
  await win2Click(w2, 8, 'Release');
  await waitFor(async () => (await itemOf(w2, 8)).state === 'released', 'the staged file released');
  assert.deepEqual(fs.readFileSync(path.join(dest, 'roomy.bin')), BIG);
  assert.deepEqual(fs.readdirSync(path.join(dataDir, 'staging', 'quarantine')), [], 'nothing left in the disk quarantine');

  for (const id of [4, 7]) await win2Click(w2, id, id === 4 ? 'Release' : 'Discard');
  await waitFor(async () => (await stateOf(w2)).items.every((i) => ['released', 'cancelled'].includes(i.state)), 'everything finished');
  await openMenu(w2);
  await w2.click('#clear');
  await app2.close();
  await waitFor(() => !fs.existsSync(ram), 'the RAM folder is removed on quit once nothing waits in it', 10000);
  assert.deepEqual(saved().items, []);

  log.length = 0;
  const app3 = await launch();
  const w3 = await app3.firstWindow();
  await w3.waitForSelector('#addform');
  await w3.fill('#link', `${base}/files/`);
  await w3.click('#addbtn');
  await waitFor(async () => ((await itemOf(w3, 9)) || {}).state === 'page', 'a page link is read as a page');
  const page = (await itemOf(w3, 9)).page;
  assert.deepEqual(page.files.map((f) => f.name), ['a.zip', 'b.pdf', 'pic.png']);
  assert.equal(page.others, 1);
  assert.equal(log.some((l) => l.url === '/elsewhere'), false, 'the page script never ran');
  assert.equal(fs.readdirSync(path.join(ram, 'dlq')).length, 0, 'the page itself is not kept');
  await win2Click(w3, 9, 'Choose files');
  await w3.waitForSelector('#pick-files');
  assert.equal(await w3.locator('#pick-files #box-add').isDisabled(), true, 'nothing ticked yet');
  for (const n of ['a.zip', 'b.pdf']) await w3.locator(`#pick-files input[type=checkbox][value="${base}/files/${n}"]`).check();
  assert.match(await w3.locator('#pick-files .box-quick').textContent(), /2 of 3 ticked/);
  assert.equal(await w3.textContent('#pick-files #box-all'), 'Add all 3');
  await w3.click('#pick-files #box-add');
  await w3.waitForSelector('#pick-files', { state: 'detached' });
  await waitFor(async () => ((await itemOf(w3, 11)) || {}).state === 'ready', 'the picked files download');
  assert.deepEqual((await stateOf(w3)).items.map((i) => [i.id, i.name]), [[9, 'files'], [10, 'a.zip'], [11, 'b.pdf']]);
  assert.equal((await itemOf(w3, 10)).label, 'ZIP');
  await win2Click(w3, 9, 'Download the page itself');
  await waitFor(async () => (await itemOf(w3, 9)).state === 'ready', 'the page downloads as a file when asked');
  assert.equal((await itemOf(w3, 9)).label, 'text');

  await w3.fill('#link', `${base}/private.bin ${base}/private-away`);
  await w3.click('#addbtn');
  await waitFor(async () => ((await itemOf(w3, 13)) || {}).state === 'login', 'both private files ask for a sign-in');
  assert.equal((await itemOf(w3, 12)).state, 'login');
  assert.equal(await w3.locator('#list li[data-id="12"] button', { hasText: 'Open in Null Browser' }).isDisabled(), true);
  assert.equal(await w3.locator('#list li[data-id="12"] button', { hasText: /^Open in browser$/ }).count(), 1);
  for (const id of [12, 13]) {
    await win2Click(w3, id, 'Add sign-in…');
    await w3.locator('#signin-box input[type=radio][value="Cookie"]').check();
    await w3.fill('#signin-value', 'Cookie: sid=ok');
    await w3.locator('#signin-box button', { hasText: 'Retry with sign-in' }).click();
    await w3.waitForSelector('#signin-box', { state: 'detached' });
  }
  await waitFor(async () => ['ready'].includes(((await itemOf(w3, 12)) || {}).state) && ((await itemOf(w3, 13)) || {}).state === 'ready', 'both download with the sign-in', 30000);
  assert.equal(log.filter((l) => l.url === '/private.bin').pop().cookie, 'sid=ok', 'the sign-in reached its own site');
  assert.equal(log.filter((l) => l.url === '/landing.bin').pop().cookie, '', 'and was not sent to the other site the redirect led to');
  assert.equal((await stateOf(w3)).items.some((i) => i.signin), false, 'the sign-in is forgotten once the file is done');
  await app3.close();
  const raw = fs.readFileSync(path.join(dataDir, 'queue.json'), 'utf8');
  assert.equal(raw.includes('sid=ok'), false, 'no sign-in in the saved queue');
  assert.equal(raw.includes('"page"'), true);

  const fakeImage = path.join(tmp, 'NullDownloader-test.AppImage');
  fs.writeFileSync(fakeImage, 'not really an AppImage');
  const lhome = path.join(tmp, 'lhome');
  fs.mkdirSync(path.join(lhome, 'Desktop'), { recursive: true });
  const app4 = await _electron.launch({ executablePath: require('electron'), args: [root, '--no-sandbox', `nulldl:${base}/report.pdf`], env: { ...env, DD_TEST_APPIMAGE: fakeImage, DD_TEST_HOME: lhome } });
  const w4 = await app4.firstWindow();
  await w4.waitForSelector('#addform');
  const before = (await stateOf(w4)).items.length;
  await waitFor(async () => !(await w4.locator('#incoming').isHidden()), 'a link from the command line waits to be confirmed');
  assert.match(await w4.textContent('#incoming-list'), new RegExp(`${base.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}/report\\.pdf`));
  assert.equal((await stateOf(w4)).items.length, before, 'nothing is added before you say so');
  const second = require('node:child_process').spawnSync(require('electron'), [root, '--no-sandbox', `dsdl://${base}/files/b.pdf`, `${base}/roomy.bin`, 'file:///etc/passwd'], { env, timeout: 30000, encoding: 'utf8' });
  assert.equal(second.status, 0, 'a second start hands its links over and exits');
  await waitFor(async () => (await stateOf(w4)).incoming.length === 3, 'the second start\'s links join the confirm list');
  await waitFor(async () => (await w4.locator('#incoming-list li').count()) === 3, 'the card lists the three links');
  assert.equal(await w4.textContent('#incoming-h'), 'Add to queue?', 'links from two places name each sender');
  assert.match(await w4.textContent('#incoming-list'), /from the command line[\s\S]*from another app/);
  await w4.click('#incoming-ignore');
  await waitFor(async () => (await stateOf(w4)).incoming.length === 0, 'ignored');
  assert.equal((await stateOf(w4)).items.length, before, 'ignored links are not queued');
  const third = require('node:child_process').spawnSync(require('electron'), [root, '--no-sandbox', `dsdl:${base}/report.pdf`], { env, timeout: 30000, encoding: 'utf8' });
  assert.equal(third.status, 0);
  await waitFor(async () => (await stateOf(w4)).incoming.length === 1, 'another link offered');
  await waitFor(async () => (await w4.textContent('#incoming-h')) === 'Add to queue? (from another app)', 'one sender is named in the title');
  await w4.click('#incoming-add');
  await waitFor(async () => (await stateOf(w4)).items.length === before + 1, 'a confirmed link is queued');

  assert.equal(await w4.textContent('#launcher'), 'Add to menu');
  await openMenu(w4);
  await w4.click('#launcher');
  await waitFor(async () => (await w4.textContent('#launcher')) === 'Remove from menu', 'added to the menu');
  const share = path.join(lhome, '.local', 'share');
  assert.equal(fs.readFileSync(path.join(share, 'null-downloader', 'NullDownloader.AppImage'), 'utf8'), 'not really an AppImage');
  assert.match(fs.readFileSync(path.join(share, 'applications', 'nulldownloader.desktop'), 'utf8'), /MimeType=x-scheme-handler\/nulldl;x-scheme-handler\/dsdl;/);
  assert.ok(fs.existsSync(path.join(lhome, 'Desktop', 'nulldownloader.desktop')));
  assert.match(fs.readFileSync(path.join(lhome, '.config', 'mimeapps.list'), 'utf8'), /x-scheme-handler\/nulldl=nulldownloader\.desktop\nx-scheme-handler\/dsdl=nulldownloader\.desktop/);
  await openMenu(w4);
  await w4.click('#launcher');
  await waitFor(async () => (await w4.textContent('#launcher')) === 'Add to menu', 'removed from the menu');
  assert.equal(fs.existsSync(path.join(share, 'applications', 'nulldownloader.desktop')), false);
  assert.equal(fs.existsSync(path.join(lhome, 'Desktop', 'nulldownloader.desktop')), false);
  assert.equal(fs.readFileSync(path.join(lhome, '.config', 'mimeapps.list'), 'utf8').includes('dsdl'), false);

  const sock = path.join(ram, 'hand.sock');
  assert.ok(fs.statSync(sock).isSocket(), 'the hand-off socket is in the RAM folder');
  assert.equal(fs.statSync(sock).mode & 0o777, 0o600);
  const handOver = (msg) => new Promise((resolve, reject) => {
    const c = require('node:net').createConnection(sock);
    let got = '';
    c.setEncoding('utf8');
    c.on('connect', () => c.write(`${JSON.stringify(msg)}\n`));
    c.on('data', (d) => {
      got += d;
    });
    c.on('end', () => resolve(JSON.parse(got)));
    c.on('error', reject);
  });
  const nBefore = (await stateOf(w4)).items.length;
  assert.deepEqual(await handOver({ v: 1, from: 'Null Browser', links: [{ url: `${base}/private.bin?nb=1`, cookie: 'sid=ok' }, { url: 'file:///etc/passwd' }] }), { ok: true, waiting: 1 });
  await waitFor(async () => (await stateOf(w4)).incoming.length === 1, 'the link from Null Browser waits to be confirmed');
  assert.equal((await stateOf(w4)).incoming[0].signin, true);
  assert.equal(JSON.stringify(await stateOf(w4)).includes('sid=ok'), false, 'the window never sees the sign-in');
  await w4.waitForSelector('#incoming-list .badge.login');
  assert.equal((await stateOf(w4)).items.length, nBefore, 'nothing queued yet');
  await w4.click('#incoming-add');
  await waitFor(async () => ((await stateOf(w4)).items.find((i) => i.url.endsWith('/private.bin?nb=1')) || {}).state === 'ready', 'the file from Null Browser downloads with its sign-in', 30000);
  assert.equal(log.filter((l) => l.url === '/private.bin?nb=1').pop().cookie, 'sid=ok');
  assert.deepEqual(await handOver({ v: 1, links: [{ url: 'ftp://x' }] }), { ok: false, message: 'no web links' });

  fs.writeFileSync(path.join(lhome, '.config', 'mimeapps.list'), '[Default Applications]\nx-scheme-handler/nullbrowser=nullbrowser.desktop\nx-scheme-handler/nullreader=nullreader.desktop\n');
  await w4.fill('#link', `${base}/private.bin?nb=2`);
  await w4.click('#addbtn');
  await waitFor(async () => ((await stateOf(w4)).items.find((i) => i.url.endsWith('?nb=2')) || {}).state === 'login', 'a private file asks for a sign-in');
  const loginId = (await stateOf(w4)).items.find((i) => i.url.endsWith('?nb=2')).id;
  await waitFor(async () => !(await w4.locator(`#list li[data-id="${loginId}"] button`, { hasText: 'Open in Null Browser' }).isDisabled()), 'Open in Null Browser turns on once Null Browser takes links', 15000);
  await waitFor(async () => (await stateOf(w4)).nullreader === true, 'Open in Null Reader turns on once Null Reader takes links', 15000);
  await app4.close();
  assert.equal(fs.existsSync(sock), false, 'the socket is removed on quit');

  const app5 = await launch();
  const w5 = await app5.firstWindow();
  await w5.waitForSelector('#addform');
  const find5 = async (fn) => (await stateOf(w5)).items.find(fn);
  await w5.fill('#link', `${base}/show/`);
  await w5.click('#addbtn');
  await waitFor(async () => ((await find5((i) => i.url === `${base}/show/`)) || {}).state === 'page', 'the show page is read');
  const showId = (await find5((i) => i.url === `${base}/show/`)).id;
  await win2Click(w5, showId, 'Open feed: My Show');
  await waitFor(async () => ((await find5((i) => i.url === `${base}/podcast.xml`)) || {}).state === 'feed', 'the feed is read as a feed');
  const feedItem = await find5((i) => i.url === `${base}/podcast.xml`);
  assert.equal(feedItem.name, 'My Show');
  assert.deepEqual(feedItem.feed.episodes.map((e) => e.title), ['Episode Three', 'Episode Two', 'Episode One'], 'newest first');
  await win2Click(w5, feedItem.id, 'Choose episodes');
  await w5.waitForSelector('#pick-episodes');
  await w5.locator('#pick-episodes .box-quick button', { hasText: /^Newest$/ }).click();
  await w5.locator('#pick-episodes input[type=checkbox][value="ep-1"]').check();
  assert.match(await w5.locator('#pick-episodes .box-quick').textContent(), /2 of 3 ticked/);
  assert.equal(await w5.textContent('#pick-episodes #box-all'), 'Add newest 3');
  await w5.click('#pick-episodes #box-add');
  const one = 'My Show - 2026-10-01 - Episode One.mp3';
  const three = 'My Show - 2026-11-30 - Episode Three.mp3';
  await waitFor(async () => ((await find5((i) => i.url === `${base}/ep/3.mp3`)) || {}).state === 'ready', 'the picked episodes download', 30000);
  const order5 = (await stateOf(w5)).items.map((i) => i.url);
  assert.ok(order5.indexOf(`${base}/ep/1.mp3`) === order5.indexOf(`${base}/podcast.xml`) + 1, 'oldest first, right after the feed');
  assert.equal((await find5((i) => i.url === `${base}/ep/1.mp3`)).name, one);
  assert.equal((await find5((i) => i.url === `${base}/ep/3.mp3`)).name, three);
  assert.equal((await find5((i) => i.url === `${base}/ep/3.mp3`)).label, 'MP3');
  await win2Click(w5, (await find5((i) => i.url === `${base}/ep/3.mp3`)).id, 'Release');
  await waitFor(() => fs.existsSync(path.join(dest, three)), 'the episode is saved under its tidy name');
  assert.deepEqual(fs.readFileSync(path.join(dest, three)), MP3);

  await win2Click(w5, feedItem.id, 'Follow');
  await waitFor(async () => (await stateOf(w5)).feeds.length === 1, 'the feed is followed');
  const followed = JSON.parse(fs.readFileSync(path.join(dataDir, 'feeds.json'), 'utf8'));
  assert.deepEqual(followed.feeds[0].seen.sort(), ['ep-1', 'ep-2', 'ep-3'], 'what was listed is not downloaded later');
  assert.equal(fs.statSync(path.join(dataDir, 'feeds.json')).mode & 0o777, 0o600);
  await w5.waitForSelector('#feeds:not([hidden])');
  assert.match(await w5.textContent('#feeds-list'), /My Show/);
  EPISODES.push(['4', '2026-12-01', 'Episode Four']);
  await w5.click('#feeds-check');
  await waitFor(async () => ((await find5((i) => i.url === `${base}/ep/4.mp3`)) || {}).state === 'ready', 'a new episode of a followed feed is queued and downloaded', 30000);
  assert.equal((await find5((i) => i.url === `${base}/ep/4.mp3`)).name, 'My Show - 2026-12-01 - Episode Four.mp3');
  assert.equal((await stateOf(w5)).items.filter((i) => i.url === `${base}/ep/2.mp3`).length, 0, 'an episode you did not tick is never fetched');
  await app5.close();

  log.length = 0;
  const app6 = await launch();
  const w6 = await app6.firstWindow();
  await w6.waitForSelector('#addform');
  assert.equal((await stateOf(w6)).feeds.length, 1, 'followed feeds survive a restart');
  await waitFor(() => log.some((l) => l.url === '/podcast.xml'), 'the followed feed is checked after the start', 40000);
  await waitFor(async () => (await stateOf(w6)).feeds[0].checking === false, 'the start check finishes');
  await sleep(500);
  assert.equal((await stateOf(w6)).items.filter((i) => i.url === `${base}/ep/4.mp3`).length, 1, 'nothing already seen is queued again');
  await w6.locator('#feeds-list button', { hasText: 'Unfollow' }).click();
  await waitFor(async () => (await stateOf(w6)).feeds.length === 0, 'unfollowed');
  await app6.close();

  const port = server.address().port;
  const app7 = await _electron.launch({ executablePath: require('electron'), args: [root, '--no-sandbox', '--host-resolver-rules=MAP www.gutenberg.org 127.0.0.1,MAP librivox.org 127.0.0.1,MAP www.archive.org 127.0.0.1,MAP archive.org 127.0.0.1,MAP tube.example 127.0.0.1'], env });
  const w7 = await app7.firstWindow();
  await w7.waitForSelector('#addform');
  const find7 = async (fn) => (await stateOf(w7)).items.find(fn);
  const n7 = (await stateOf(w7)).items.length;
  await w7.fill('#link', 'https://www.youtube.com/watch?v=abc123');
  await w7.click('#addbtn');
  await w7.waitForFunction(() => /YouTube does not allow downloads outside its own apps/.test(document.getElementById('notice').textContent));
  assert.equal((await stateOf(w7)).items.length, n7, 'a YouTube link is not queued');

  const gUrl = `http://www.gutenberg.org:${port}/ebooks/1342`;
  await w7.fill('#link', gUrl);
  await w7.click('#addbtn');
  await waitFor(async () => ((await find7((i) => i.url === gUrl)) || {}).state === 'book', 'a Project Gutenberg book page is read from its catalogue record', 20000);
  const gBook = await find7((i) => i.url === gUrl);
  assert.equal(gBook.name, 'Austen, Jane - Pride and Prejudice');
  assert.deepEqual(gBook.book.formats.map((f) => f.label), ['EPUB, no images', 'EPUB 3 with images', 'Kindle (KF8)', 'Plain text (UTF-8)']);
  assert.equal(log.some((l) => l.url === '/ebooks/1342'), false, 'only the catalogue record is fetched, not the web page');
  await win2Click(w7, gBook.id, 'Choose format');
  await w7.waitForSelector('#pick-book');
  assert.equal(await w7.locator('#pick-book input[type=radio][value="epub-small"]').isChecked(), true, 'the smallest format is picked first');
  await w7.locator('#book-credit').check();
  await w7.locator('#pick-book button', { hasText: /^Queue$/ }).click();
  const epubName = 'Austen, Jane - Pride and Prejudice.epub';
  await waitFor(async () => ((await find7((i) => i.name === epubName)) || {}).state === 'ready', 'the EPUB downloads', 20000);
  const epubItem = await find7((i) => i.name === epubName);
  assert.equal(epubItem.label, 'EPUB');
  await win2Click(w7, epubItem.id, 'Release');
  await waitFor(() => fs.existsSync(path.join(dest, 'Austen, Jane - Pride and Prejudice - credit.txt')), 'the ticked credit file is saved beside the book');
  assert.deepEqual(fs.readFileSync(path.join(dest, epubName)), EPUB);
  assert.match(fs.readFileSync(path.join(dest, 'Austen, Jane - Pride and Prejudice - credit.txt'), 'utf8'), /Project Gutenberg eBook #1342[\s\S]*Public domain in the USA/);

  const lvUrl = `http://librivox.org:${port}/pride-and-prejudice-by-jane-austen/`;
  await w7.fill('#link', lvUrl);
  await w7.click('#addbtn');
  await waitFor(async () => ((await find7((i) => i.url === lvUrl)) || {}).state === 'book', 'a LibriVox book page is read through the catalogue', 20000);
  const lvBook = await find7((i) => i.url === lvUrl);
  assert.equal(lvBook.book.chapters.length, 2, 'only chapters hosted on archive.org are listed');
  await win2Click(w7, lvBook.id, 'Choose format');
  await w7.waitForSelector('#pick-book');
  assert.equal(await w7.locator('#pick-book input[type=radio][value="chapters"]').isChecked(), true, 'chapter by chapter is picked first');
  await w7.locator('#pick-book button', { hasText: /^Queue$/ }).click();
  const ch1 = 'Jane Austen - Pride and Prejudice - 01 - Chapter 01.mp3';
  const ch2 = 'Jane Austen - Pride and Prejudice - 02 - Chapter 02.mp3';
  await waitFor(async () => ((await find7((i) => i.name === ch2)) || {}).state === 'ready', 'both chapters download, the second after a drop', 30000);
  assert.equal(((await find7((i) => i.name === ch1)) || {}).state, 'ready');
  const ch2Log = log.filter((l) => l.url.includes('_02_'));
  assert.ok(ch2Log.length >= 2 && /^bytes=\d+-$/.test(ch2Log[ch2Log.length - 1].range), 'the dropped chapter resumed');
  const order7 = (await stateOf(w7)).items.map((i) => i.name);
  assert.ok(order7.indexOf(ch1) < order7.indexOf(ch2), 'chapters are queued in order');
  assert.equal((await find7((i) => i.name === ch1)).credit, '', 'no credit file unless ticked');

  const iaUrl = `http://archive.org:${port}/details/night_of_the_living_dead`;
  await w7.fill('#link', iaUrl);
  await w7.click('#addbtn');
  await waitFor(async () => ((await find7((i) => i.url === iaUrl)) || {}).state === 'book', 'an Internet Archive item is read from its metadata', 20000);
  const iaItem = await find7((i) => i.url === iaUrl);
  assert.deepEqual(iaItem.book.formats.map((f) => f.label), ['SubRip (original), 2 files', '512Kb MPEG4', 'Ogg Video', 'MPEG2 (original)']);
  await waitFor(async () => (await w7.locator(`#list li[data-id="${iaItem.id}"]`).getAttribute('data-state')) === 'book', 'the window shows the item row', 10000);
  assert.match(await w7.locator(`#list li[data-id="${iaItem.id}"]`).textContent(), /Internet Archive item/);
  await win2Click(w7, iaItem.id, 'Choose format');
  await w7.waitForSelector('#pick-book');
  await w7.locator('#book-credit').check();
  await w7.locator('#pick-book button', { hasText: /^Queue$/ }).click();
  const sub1 = 'George A. Romero - Night of the Living Dead - part 1.srt';
  const sub2 = 'George A. Romero - Night of the Living Dead - part 2.srt';
  await waitFor(async () => ((await find7((i) => i.name === sub2)) || {}).state === 'ready', 'both files of the group download', 20000);
  const s1 = await find7((i) => i.name === sub1);
  assert.equal(s1.state, 'ready');
  await win2Click(w7, s1.id, s1.verdict === 'clean' ? 'Release' : 'Release anyway');
  if (s1.verdict !== 'clean') await win2Click(w7, s1.id, 'Release now');
  await waitFor(() => fs.existsSync(path.join(dest, 'George A. Romero - Night of the Living Dead - part 1 - credit.txt')), 'the Internet Archive credit file is saved beside the first file');
  assert.match(fs.readFileSync(path.join(dest, 'George A. Romero - Night of the Living Dead - part 1 - credit.txt'), 'utf8'), /Internet Archive item night_of_the_living_dead[\s\S]*publicdomain\/mark/);

  const ptUrl = `http://tube.example:${port}/w/kkGMgK9ZtnKfYAgnEtQxbv`;
  await w7.fill('#link', ptUrl);
  await w7.click('#addbtn');
  await waitFor(async () => ((await find7((i) => i.url === ptUrl)) || {}).state === 'book', 'a PeerTube video is read through its server API', 20000);
  const ptItem = await find7((i) => i.url === ptUrl);
  assert.deepEqual(ptItem.book.formats.map((f) => f.key), ['r0', 'r360', 'r720', 'r1080']);
  await win2Click(w7, ptItem.id, 'Choose format');
  await w7.waitForSelector('#pick-book');
  await w7.locator('#pick-book input[type=radio][value="r360"]').check();
  await w7.locator('#pick-book button', { hasText: /^Queue$/ }).click();
  const mp4Name = 'Join PeerTube - What is PeerTube_ (360p).mp4';
  await waitFor(async () => ((await find7((i) => i.name === mp4Name)) || {}).state === 'ready', 'the chosen PeerTube file downloads', 20000);
  assert.equal((await find7((i) => i.name === mp4Name)).verdict, 'clean');

  const notPt = `http://tube.example:${port}/w/abcdefghijkmnopqrstuvw`;
  await w7.fill('#link', notPt);
  await w7.click('#addbtn');
  await waitFor(async () => ((await find7((i) => i.url === notPt)) || {}).state === 'page', 'a link shaped like a PeerTube video on another kind of site is read as a page', 20000);
  assert.ok(log.some((l) => l.url === '/api/v1/videos/abcdefghijkmnopqrstuvw'), 'the PeerTube API was asked first');

  const hlsUrl = `http://tube.example:${port}/hls/ep1/master.m3u8`;
  await w7.fill('#link', hlsUrl);
  await w7.click('#addbtn');
  await waitFor(async () => ((await find7((i) => i.url === hlsUrl)) || {}).state === 'book', 'an HLS master list offers its versions', 20000);
  const hlsItem = await find7((i) => i.url === hlsUrl);
  assert.deepEqual(hlsItem.book.formats.map((f) => f.label), ['360p, 600 kb/s', '720p, 1.5 Mb/s']);
  await waitFor(async () => (await w7.locator(`#list li[data-id="${hlsItem.id}"]`).getAttribute('data-state')) === 'book', 'the window shows the stream row', 10000);
  assert.match(await w7.locator(`#list li[data-id="${hlsItem.id}"]`).textContent(), /Stream/);
  await win2Click(w7, hlsItem.id, 'Choose format');
  await w7.waitForSelector('#pick-book');
  assert.equal(await w7.locator('#book-credit').count(), 0, 'a stream has no credit file');
  await w7.locator('#pick-book button', { hasText: /^Queue$/ }).click();
  await waitFor(async () => ((await find7((i) => i.name === 'ep1 (360p).ts')) || {}).state === 'ready', 'the parts of the chosen version download into one file', 20000);
  const hlsDone = await find7((i) => i.name === 'ep1 (360p).ts');
  assert.deepEqual([hlsDone.verdict, hlsDone.label, hlsDone.total], ['clean', 'MPEG-TS', 188 * 60]);
  assert.ok(['/hls/ep1/360/seg0.ts', '/hls/ep1/360/seg1.ts', '/hls/ep1/360/seg2.ts'].every((u) => log.some((l) => l.url === u)), 'every part was fetched');
  const liveUrl = `http://tube.example:${port}/hls/live.m3u8`;
  await w7.fill('#link', liveUrl);
  await w7.click('#addbtn');
  await waitFor(async () => ((await find7((i) => i.url === liveUrl)) || {}).state === 'failed', 'a live stream is refused', 20000);
  assert.match((await find7((i) => i.url === liveUrl)).reason, /live stream/);
  await app7.close();
  const walk = (dir) => fs.readdirSync(dir).flatMap((n) => {
    const p = path.join(dir, n);
    return fs.lstatSync(p).isDirectory() ? [p, ...walk(p)] : [p];
  });
  const written = walk(home).map((p) => p.slice(home.length + 1));
  console.log(`written in home: ${written.filter((p) => !p.startsWith('.config/Null Downloader/')).join(', ')}`);
  const systemCache = /^(\.config|\.config\/Null Downloader|\.cache|\.cache\/fontconfig(\/.*)?|\.local|\.local\/share|\.local\/share\/fonts|\.local\/share\/pki|\.local\/share\/pki\/nssdb(\/(cert9\.db|key4\.db|pkcs11\.txt))?)$/;
  assert.deepEqual(written.filter((p) => !p.startsWith('.config/Null Downloader/') && !systemCache.test(p)), [], 'only the data folder and the system font cache are written in home');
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
