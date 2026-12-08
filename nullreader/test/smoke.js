const { _electron } = require('playwright');
const crypto = require('node:crypto');
const { spawn } = require('node:child_process');
const BM = require('./bookmaker');
const PM = require('./pdfmaker');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const root = path.join(__dirname, '..');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'nr-smoke-'));
const home = path.join(tmp, 'home');
const ramBase = path.join(tmp, 'shm');
const secret = path.join(tmp, 'secret-folder');
const moved = path.join(tmp, 'elsewhere');
for (const d of [home, ramBase, secret, moved]) fs.mkdirSync(d);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function openMenu(w) {
  if (await w.locator('#menu').isHidden()) await w.click('#menubtn');
}

async function menuClick(w, id) {
  await openMenu(w);
  await w.click(`#${id}`);
}

async function addMark(w) {
  await menuClick(w, 'mark');
  await w.waitForSelector('#addmark-box');
  const label = await w.inputValue('#mark-label');
  await w.locator('#addmark-box button', { hasText: /^Add$/ }).click();
  await w.waitForSelector('#addmark-box', { state: 'detached' });
  return label;
}

async function showMarks(w) {
  if (await w.locator('#marks-box').count()) return;
  await menuClick(w, 'marksbtn');
  await w.waitForSelector('#marks-box');
}

async function openBox(w, btn, id) {
  await menuClick(w, btn);
  await w.waitForSelector(`#${id}`);
}

async function findFor(w, q) {
  await openBox(w, 'findbtn', 'find-box');
  await w.fill('#find-q', q);
  await w.click('#find-go');
}

async function closeBox(w, id) {
  if (await w.locator(`#${id}`).count()) {
    await w.keyboard.press('Escape');
    await w.waitForSelector(`#${id}`, { state: 'detached' });
  }
}

async function manage(w, sel, what) {
  await w.click(sel, { button: 'right' });
  await w.waitForSelector('#manage-box');
  await w.locator('#manage-box button', { hasText: new RegExp(`^${what}$`) }).click();
}

async function setMode(w, label) {
  await openMenu(w);
  if ((await w.textContent('#mode')) === label) await w.click('#mode');
  await waitFor(async () => (await w.textContent('#mode')) !== label, `the view switched away from ${label}`);
}

async function waitFor(fn, what, ms = 15000) {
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

function walk(dir) {
  const out = [];
  for (const name of fs.readdirSync(dir)) {
    const p = path.join(dir, name);
    out.push(path.relative(home, p));
    if (fs.lstatSync(p).isDirectory()) out.push(...walk(p));
  }
  return out.sort();
}

const env = {
  ...process.env,
  HOME: home,
  XDG_CONFIG_HOME: path.join(home, '.config'),
  XDG_DATA_HOME: path.join(home, '.local', 'share'),
  XDG_CACHE_HOME: path.join(home, '.cache'),
  NULLREADER_RAM_BASE: ramBase,
};
delete env.NULLREADER_REAL_HOME;
delete env.NULLREADER_REAL_CONFIG;
delete env.NULLREADER_PRELAUNCH_DIR;

const launch = (file) => _electron.launch({ executablePath: require('electron'), args: [root, '--no-sandbox', ...(file ? [file] : [])], env });
let baseline = new Set();
const added = () => walk(home).filter((p) => !baseline.has(p));
const ramDirs = () => fs.readdirSync(ramBase).filter((n) => n.startsWith('null-reader-'));


function newestPibrary() {
  const repo = path.join(root, '..');
  const files = fs.readdirSync(repo).filter((n) => /^pibrary_v[\d_]+\.py$/.test(n));
  const key = (n) => n.match(/\d+/g).slice(0, 3).map(Number);
  files.sort((a, b) => {
    const x = key(a);
    const y = key(b);
    return x[0] - y[0] || x[1] - y[1] || x[2] - y[2];
  });
  return files.length ? path.join(repo, files[files.length - 1]) : '';
}

async function startPibrary() {
  const file = newestPibrary();
  if (!file) return null;
  const dir = path.join(tmp, 'pibrary');
  for (const d of ['config', 'staged', 'lib/books/Sea', 'lib/pdf']) fs.mkdirSync(path.join(dir, d), { recursive: true });
  fs.copyFileSync(path.join(__dirname, 'fixtures', 'book.txt'), path.join(dir, 'lib', 'books', 'Sea', 'keeper.txt'));
  fs.writeFileSync(path.join(dir, 'lib', 'books', 'later.epub'), BM.makeEpub({ title: 'Shelf Copy' }));
  fs.writeFileSync(path.join(dir, 'lib', 'pdf', 'manual.pdf'), PM.bookPdf());
  const port = 20000 + Math.floor(Math.random() * 20000);
  fs.writeFileSync(path.join(dir, 'config', 'pibrary.conf'), `[pibrary]\nport = ${port}\nauth_enabled = true\nlibrary_root = ${path.join(dir, 'lib')}\n`);
  const salt = crypto.randomBytes(16);
  const dk = crypto.scryptSync('shelf-pass', salt, 32, { N: 16384, r: 8, p: 1 });
  fs.writeFileSync(path.join(dir, 'config', 'pibrary.auth'), `scrypt$16384$8$1$${salt.toString('base64')}$${dk.toString('base64')}`);
  const child = spawn('python3', [file], { env: { ...process.env, PIBRARY_CONFIG_DIR: path.join(dir, 'config'), PIBRARY_STAGE_DIR: path.join(dir, 'staged') }, stdio: 'ignore' });
  const http = require('node:http');
  await waitFor(() => new Promise((r) => http.get(`http://127.0.0.1:${port}/api/health`, (res) => {
    res.resume();
    r(res.statusCode === 200);
  }).on('error', () => r(false))), 'Pibrary to start', 20000);
  return { child, port };
}

async function main() {
  const book = path.join(secret, 'book.txt');
  fs.copyFileSync(path.join(__dirname, 'fixtures', 'book.txt'), book);
  fs.writeFileSync(path.join(secret, 'notes.md'), '# Notes\n\nSome **bold** and `code`.\n\n<script>document.title="pwned"</script>\n\n- one\n- two\n');
  fs.writeFileSync(path.join(secret, 'tool.bin'), Buffer.from([0x7f, 0x45, 0x4c, 0x46, 2, 1, 1, 0, 0, 0]));
  fs.writeFileSync(path.join(secret, 'server.log'), 'line one\n    indented two\n');

  const warm = await launch();
  await (await warm.firstWindow()).waitForSelector('#empty');
  await sleep(1500);
  await warm.close();
  await waitFor(() => ramDirs().length === 0, 'the warm-up RAM folder removed');
  baseline = new Set(walk(home));

  const app = await launch(book);
  const win = await app.firstWindow();
  const pageErrors = [];
  win.on('pageerror', (e) => pageErrors.push(String(e && e.message)));
  await win.waitForSelector('#doc p');
  assert.equal(await win.evaluate(() => typeof window.require), 'undefined', 'no Node in the page');
  assert.equal(ramDirs().length, 1, 'one RAM folder');
  assert.equal(fs.statSync(path.join(ramBase, ramDirs()[0])).mode & 0o777, 0o700);
  assert.match(await win.title(), /^book\.txt - Null Reader$/);

  const look = await win.evaluate(async () => {
    await document.fonts.ready;
    const p = document.querySelector('#doc p');
    const cs = getComputedStyle(p);
    return { family: cs.fontFamily, weight: cs.fontWeight, gap: parseFloat(cs.marginBottom), light: document.fonts.check('300 19px "Readex Pro"') };
  });
  assert.match(look.family, /Readex Pro/);
  assert.equal(look.weight, '300', 'Readex Pro Light by default');
  assert.ok(look.gap > 10, `a space between paragraphs (${look.gap}px)`);
  assert.equal(look.light, true, 'the Light face is loaded from the app');

  const shape = await win.evaluate(() => Array.from(document.querySelectorAll('#doc > *')).map((e) => e.tagName + (e.className ? `.${e.className}` : '')));
  assert.deepEqual(shape, ['P', 'H2', 'H2', 'P', 'P', 'DIV.v', 'HR', 'P']);
  assert.match(await win.textContent('#doc > p:nth-of-type(2)'), /^It was the kind of night .* listened\.$/);

  const blocked = await win.evaluate(() => fetch('https://example.com/').then(() => 'loaded', () => 'blocked'));
  assert.equal(blocked, 'blocked', 'no network from the page');

  assert.deepEqual(added(), [], 'reading writes nothing to the real home folder');

  await openMenu(win);
  assert.equal(await win.textContent('#weight'), 'Text: Light');
  await win.click('#weight');
  assert.equal(await win.textContent('#weight'), 'Text: Regular');
  assert.equal(await win.evaluate(() => getComputedStyle(document.querySelector('#doc p')).fontWeight), '400');
  await win.click('#weight');
  await win.click('#weight');
  assert.equal(await win.textContent('#weight'), 'Text: Light');
  assert.equal(await win.evaluate(() => getComputedStyle(document.querySelector('#doc p')).fontWeight), '300');
  await win.click('#theme');
  assert.equal(await win.evaluate(() => document.body.classList.contains('light')), true, 'the light theme');
  await menuClick(win, 'theme');
  assert.equal(await win.evaluate(() => document.body.classList.contains('light')), false);
  await openMenu(win);
  await win.click('#awake');
  await waitFor(async () => (await win.textContent('#awake')) === 'Awake: on', 'awake on');
  assert.equal(await app.evaluate(({ powerSaveBlocker }) => [0, 1, 2, 3].some((i) => powerSaveBlocker.isStarted(i))), true, 'the screen is kept on');
  await win.click('#awake');
  await waitFor(async () => (await win.textContent('#awake')) === 'Awake: off', 'awake off');
  await win.keyboard.press('Escape');
  const before = await win.evaluate(() => document.getElementById('page').scrollTop);
  await win.click('#next');
  await waitFor(() => win.evaluate((b) => document.getElementById('page').scrollTop > b, before), 'Next turns on');
  await win.click('#prev');
  await waitFor(() => win.evaluate((b) => document.getElementById('page').scrollTop <= b, before), 'Prev turns back');

  await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].setSize(640, 440));
  for (let i = 0; i < 4; i += 1) {
    await openMenu(win);
    await win.click('#larger');
  }
  await win.evaluate(() => {
    const v = document.querySelector('#doc .v');
    document.getElementById('page').scrollTop = v.offsetTop;
  });
  assert.match(await addMark(win), /^THE STORM/, 'the box offers the heading as the name');
  await showMarks(win);
  await waitFor(async () => (await win.locator('#here li').count()) === 1, 'the bookmark in the list');
  const file = path.join(home, '.config', 'null-reader', 'bookmarks.json');
  assert.deepEqual(added().filter((p) => p !== '.config'), ['.config/null-reader', '.config/null-reader/bookmarks.json'], 'only the bookmarks file is written');
  assert.equal(fs.statSync(file).mode & 0o777, 0o600);
  const saved = fs.readFileSync(file, 'utf8');
  assert.equal(saved.includes('secret-folder'), false, 'no folder path in the bookmarks');
  assert.equal(saved.includes(tmp), false);
  const entry = JSON.parse(saved).bookmarks[0];
  assert.equal(entry.name, 'book.txt');
  assert.match(entry.label, /^THE STORM/);
  const verseAt = await win.evaluate(() => Number(document.querySelector('#doc .v').dataset.at));
  assert.equal(entry.at, verseAt);

  await manage(win, '#here li', 'Rename');
  await win.fill('#rename-value', 'The verse');
  await win.press('#rename-value', 'Enter');
  await waitFor(() => JSON.parse(fs.readFileSync(file, 'utf8')).bookmarks[0].label === 'The verse', 'the rename saved');
  await waitFor(async () => (await win.textContent('#here .mlabel')) === 'The verse', 'the open list follows the rename');
  await closeBox(win, 'marks-box');

  await setMode(win, 'As written');
  await win.waitForSelector('#doc .l');
  assert.equal(await win.evaluate(() => getComputedStyle(document.querySelector('#doc .l')).fontWeight), '300');
  const top = await win.evaluate(() => {
    const kids = document.getElementById('doc').children;
    const page = document.getElementById('page');
    for (const k of kids) if (k.offsetTop + k.offsetHeight > page.scrollTop + 4) return Number(k.dataset.at);
    return -1;
  });
  assert.ok(Math.abs(top - verseAt) < 80, 'the same place is kept when the view changes');
  await setMode(win, 'Formatted');
  await win.waitForSelector('#doc p');

  let r = await win.evaluate((p) => window.nr.openPath(p, 'formatted'), path.join(secret, 'tool.bin'));
  assert.match(r.error, /not a text file/);

  r = await win.evaluate(async (p) => {
    const res = await window.nr.openPath(p, 'formatted');
    return res;
  }, path.join(secret, 'notes.md'));
  assert.equal(r.view.kind, 'markdown');
  await app.evaluate(({ BrowserWindow }, p) => BrowserWindow.getAllWindows()[0].webContents.send('open-file', p), path.join(secret, 'notes.md'));
  await win.waitForSelector('#doc h1');
  assert.equal(await win.textContent('#doc h1'), 'Notes');
  assert.equal(await win.locator('#doc b').count(), 1);
  assert.equal(await win.locator('#doc code').count(), 1);
  assert.equal(await win.locator('#doc script').count(), 0);
  assert.equal(await win.title(), 'notes.md - Null Reader');
  await showMarks(win);
  assert.equal(await win.locator('#here li').count(), 0);
  assert.equal(await win.locator('#others li').count(), 1, 'the other book\'s bookmark is listed');
  await closeBox(win, 'marks-box');

  const pibServer = await startPibrary();
  if (pibServer) {
    await menuClick(win, 'pibbtn');
    await win.waitForSelector('#pib-box #pib-form');
    await app.evaluate(({ clipboard }) => clipboard.writeText('secret-from-elsewhere'));
    await win.click('#pib-pass');
    await win.keyboard.press('Control+V');
    await waitFor(async () => (await app.evaluate(({ clipboard }) => clipboard.readText())) === '', 'the clipboard is cleared after a paste into a field');
    await win.fill('#pib-pass', '');
    await win.fill('#pib-addr', '8.8.8.8');
    await win.fill('#pib-pass', 'shelf-pass');
    await win.click('#pib-connect');
    await waitFor(async () => /own network/.test(await win.textContent('#notice')), 'a public address refused');
    await win.fill('#pib-addr', `127.0.0.1:${pibServer.port}`);
    await win.fill('#pib-pass', 'wrong');
    await win.click('#pib-connect');
    await waitFor(async () => /wrong password/.test(await win.textContent('#notice')), 'a wrong password refused');
    await win.fill('#pib-pass', 'shelf-pass');
    await win.click('#pib-connect');
    await waitFor(() => win.isVisible('#pib-shelf'), 'the Pibrary shelf');
    assert.equal(await win.inputValue('#pib-pass'), '', 'the password field is emptied');
    const names = await win.locator('#pib-list li.book .mlabel').allTextContents();
    assert.deepEqual(names.sort(), ['keeper.txt', 'later.epub', 'manual.pdf']);
    assert.equal(await win.locator('#pib-list li.book.off').count(), 0, 'every book on the shelf opens');
    await win.click('#pib-list li.book:has-text("manual.pdf") .mlabel');
    await win.waitForSelector('#pib-box', { state: 'detached' });
    await win.waitForSelector('#doc.pdf .pg canvas', { timeout: 20000 });
    assert.equal(await win.title(), 'manual.pdf - Null Reader');
    assert.match(await win.textContent('#pib-note'), /each browser/, 'an SD-card Pibrary keeps no places, and says so');
    await menuClick(win, 'pibbtn');
    await win.waitForSelector('#pib-box #pib-shelf');
    await win.click('#pib-list li.book:has-text("later.epub") .mlabel');
    await waitFor(async () => (await win.title()) === 'later.epub - Null Reader', 'the Pibrary EPUB open');
    assert.match(await win.textContent('#info'), /^Shelf Copy \u00b7 EPUB/);
    await menuClick(win, 'pibbtn');
    await win.waitForSelector('#pib-box #pib-shelf');
    await win.click('#pib-list li.book:has-text("keeper.txt") .mlabel');
    await waitFor(async () => (await win.title()) === 'keeper.txt - Null Reader', 'the Pibrary book open');
    assert.deepEqual(await win.evaluate(() => Array.from(document.querySelectorAll('#doc > *')).map((e) => {
      const c = Array.from(e.classList).filter((x) => x !== 'marked').join('.');
      return e.tagName + (c ? `.${c}` : '');
    })), shape);
    await showMarks(win);
    await waitFor(async () => (await win.locator('#here li').count()) === 1, 'the bookmark of the same book found by its contents');
    await closeBox(win, 'marks-box');
    const store = JSON.parse(fs.readFileSync(file, 'utf8'));
    assert.equal(store.pibrary, `http://127.0.0.1:${pibServer.port}`, 'the address is kept with the bookmarks');
    const holds = (dir) => {
      const hits = [];
      const scan = (x) => {
        for (const n of fs.readdirSync(x)) {
          const q = path.join(x, n);
          const st = fs.lstatSync(q);
          if (st.isDirectory()) scan(q);
          else if (st.isFile() && fs.readFileSync(q).includes('shelf-pass')) hits.push(q);
        }
      };
      scan(dir);
      return hits;
    };
    assert.deepEqual(holds(home), [], 'no password in the real home');
    for (const d of ramDirs()) assert.deepEqual(holds(path.join(ramBase, d)), [], 'no password in the RAM folder either');
    await menuClick(win, 'pibbtn');
    await win.waitForSelector('#pib-box #pib-shelf');
    await win.click('#pib-disconnect');
    await waitFor(() => win.isVisible('#pib-form'), 'disconnected');
    assert.equal(await win.inputValue('#pib-addr'), `127.0.0.1:${pibServer.port}`);
    await closeBox(win, 'pib-box');
    pibServer.child.kill('SIGTERM');
  } else {
    console.log('note: no pibrary_v*.py next to nullreader/, so the Pibrary part was skipped');
  }

  fs.writeFileSync(path.join(secret, 'keeper.epub'), BM.makeEpub());
  await app.evaluate(({ BrowserWindow }, p) => BrowserWindow.getAllWindows()[0].webContents.send('open-file', p), path.join(secret, 'keeper.epub'));
  await win.waitForSelector('#doc figure.img img', { state: 'attached' });
  assert.equal(await win.title(), 'keeper.epub - Null Reader');
  assert.deepEqual(await win.locator('#doc h1, #doc h2').allTextContents(), ['Chapter I', 'Chapter II']);
  await waitFor(() => win.evaluate(() => {
    const im = document.querySelector('#doc figure.img img');
    im.scrollIntoView();
    return im.complete && im.naturalWidth === 1;
  }), 'the EPUB picture shown from memory');
  assert.equal(await win.evaluate(() => getComputedStyle(document.querySelector('#doc p')).fontWeight), '300');
  assert.equal(await win.locator('#doc script').count(), 0);
  assert.equal(await win.evaluate(() => document.querySelector('#doc p em, #doc p i') !== null), true);
  await setMode(win, 'As written');
  await win.waitForSelector('#doc .l');
  await setMode(win, 'Formatted');
  await win.waitForSelector('#doc figure.img', { state: 'attached' });
  await openBox(win, 'contentsbtn', 'contents-box');
  assert.deepEqual(await win.locator('#contents-list .mlabel').allTextContents(), ['Chapter I', 'Chapter II']);
  await win.locator('#contents-list .mlabel', { hasText: 'Chapter II' }).click();
  await win.waitForSelector('#contents-box', { state: 'detached' });
  await waitFor(() => win.evaluate(() => document.querySelector('#doc h2').classList.contains('found')), 'the heading marked after Contents');
  await findFor(win, 'AT DAWN');
  await win.waitForSelector('#find-hits li');
  assert.equal(await win.locator('#find-hits li').count(), 1);
  assert.match(await win.textContent('#find-hits .mlabel'), /At dawn the boat was there/);
  await win.click('#find-hits .mlabel');
  await win.waitForSelector('#find-box', { state: 'detached' });
  await findFor(win, 'zzzzq');
  await waitFor(async () => /Not found/.test((await win.textContent('#find-out')) || ''), 'a search with no match');
  await closeBox(win, 'find-box');
  fs.writeFileSync(path.join(secret, 'watch.cbz'), BM.makeCbz());
  await app.evaluate(({ BrowserWindow }, p) => BrowserWindow.getAllWindows()[0].webContents.send('open-file', p), path.join(secret, 'watch.cbz'));
  await waitFor(async () => (await win.locator('#doc.comic figure.img img').count()) === 3, 'the comic pages');
  assert.equal(await win.isDisabled('#mode'), true);
  await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].setSize(1000, 720));
  fs.writeFileSync(path.join(secret, 'sample.pdf'), PM.bookPdf());
  await app.evaluate(({ BrowserWindow }, p) => BrowserWindow.getAllWindows()[0].webContents.send('open-file', p), path.join(secret, 'sample.pdf'));
  await win.waitForSelector('#doc.pdf .pg canvas', { timeout: 20000 });
  assert.match(await win.textContent('#info'), /^Sample Book \u00b7 PDF \u00b7 3 pages/);
  await openMenu(win);
  assert.equal(await win.textContent('#mode'), 'Reflow', 'a PDF offers Reflow in place of As written');
  await win.keyboard.press('Escape');
  const ink = await win.evaluate(() => {
    const c = document.querySelector('#doc.pdf .pg canvas');
    const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
    let dark = 0;
    for (let k = 0; k < d.length; k += 4) if (d[k] < 100 && d[k + 3] > 0) dark += 1;
    return dark;
  });
  assert.ok(ink > 500, `the page is drawn with its text (${ink} dark pixels)`);
  assert.equal(await win.evaluate(() => fetch('https://example.com/').then(() => 'loaded', () => 'blocked')), 'blocked');
  assert.equal(await addMark(win), 'Page 1');
  await showMarks(win);
  await waitFor(async () => (await win.locator('#here li').count()) === 1, 'a PDF bookmark');
  assert.equal(await win.textContent('#here .mlabel'), 'Page 1');
  await closeBox(win, 'marks-box');
  await openBox(win, 'contentsbtn', 'contents-box');
  await waitFor(async () => /no contents list of its own/.test((await win.textContent('#contents-box .hint')) || ''), 'the PDF without an outline');
  await closeBox(win, 'contents-box');
  await findFor(win, 'paragraph 3');
  await win.waitForSelector('#find-hits li', { timeout: 30000 });
  assert.equal(await win.locator('#find-hits li').count(), 1);
  assert.equal(await win.textContent('#find-hits .mmeta'), 'page 2');
  await win.click('#find-hits .mlabel');
  await win.waitForSelector('#find-box', { state: 'detached' });
  await setMode(win, 'Reflow');
  await win.waitForSelector('#doc h1, #doc h2');
  await openBox(win, 'contentsbtn', 'contents-box');
  assert.deepEqual(await win.locator('#contents-list .mlabel').allTextContents(), ['Chapter One', 'Chapter Two']);
  await closeBox(win, 'contents-box');
  await setMode(win, 'Pages');
  await win.waitForSelector('#doc.pdf .pg canvas', { timeout: 20000 });
  await setMode(win, 'Reflow');
  await win.waitForSelector('#doc h1, #doc h2');
  assert.deepEqual(await win.locator('#doc h1, #doc h2').allTextContents(), ['Chapter One', 'Chapter Two']);
  assert.equal(await win.evaluate(() => getComputedStyle(document.querySelector('#doc p')).fontWeight), '300');
  assert.match(await win.evaluate(() => getComputedStyle(document.querySelector('#doc p')).fontFamily), /Readex Pro/);
  assert.equal(await win.evaluate(() => Array.from(document.querySelectorAll('#doc p')).some((p) => /running head/.test(p.textContent))), false);
  await setMode(win, 'Pages');
  await win.waitForSelector('#doc.pdf .pg canvas', { timeout: 20000 });
  await showMarks(win);
  await manage(win, '#here li', 'Remove');
  await waitFor(async () => (await win.locator('#here li').count()) === 0, 'the PDF bookmark removed');
  await closeBox(win, 'marks-box');

  fs.writeFileSync(path.join(secret, 'locked.epub'), BM.makeEpub({ drm: 'adobe' }));
  r = await win.evaluate((p) => window.nr.openPath(p, 'formatted'), path.join(secret, 'locked.epub'));
  assert.match(r.error, /DRM/);

  await app.evaluate(({ BrowserWindow }, p) => BrowserWindow.getAllWindows()[0].webContents.send('open-file', p), path.join(secret, 'server.log'));
  await win.waitForSelector('#doc.mono .l');
  assert.match(await win.evaluate(() => getComputedStyle(document.querySelector('#doc .l')).fontFamily), /monospace/);
  assert.equal(await win.isDisabled('#mode'), true);

  assert.deepEqual(pageErrors, [], 'no errors in the page');
  await app.close();
  await waitFor(() => ramDirs().length === 0, 'the RAM folder removed on quit');
  assert.deepEqual(added().filter((p) => p !== '.config'), ['.config/null-reader', '.config/null-reader/bookmarks.json'], 'nothing else in the real home after quitting');
  assert.ok(JSON.parse(fs.readFileSync(file, 'utf8')).pibrary || !newestPibrary(), 'the Pibrary address is still there');

  fs.renameSync(book, path.join(moved, 'renamed.txt'));
  const app2 = await launch(path.join(moved, 'renamed.txt'));
  const w2 = await app2.firstWindow();
  await w2.waitForSelector('#doc p');
  await showMarks(w2);
  await waitFor(async () => (await w2.locator('#here li').count()) === 1, 'the moved file matched by its contents');
  assert.equal(await w2.textContent('#here .mlabel'), 'The verse');
  assert.equal(await w2.evaluate(() => document.getElementById('page').scrollTop), 0);
  await w2.click('#here .mlabel');
  await waitFor(() => w2.evaluate(() => document.getElementById('page').scrollTop > 0 || document.getElementById('page').scrollHeight <= document.getElementById('page').clientHeight), 'jumped to the bookmark');
  await showMarks(w2);
  await manage(w2, '#here li', 'Remove');
  await waitFor(() => JSON.parse(fs.readFileSync(file, 'utf8')).bookmarks.length === 0, 'the removal saved');
  await app2.close();
  await waitFor(() => ramDirs().length === 0, 'the RAM folder removed again');

  const offerLink = `nullreader:${encodeURIComponent(path.join(moved, 'renamed.txt'))}`;
  const offerApp = await launch(offerLink);
  const ow = await offerApp.firstWindow();
  await ow.waitForSelector('.box h2');
  assert.match(await ow.textContent('.box h2'), /^Open .+\?$/);
  assert.equal(await ow.locator('#doc p').count(), 0, 'nothing opens before the question is answered');
  await ow.click('.box button:has-text("Ignore")');
  await sleep(500);
  assert.equal(await ow.locator('#doc p').count(), 0, 'Ignore opens nothing');
  await offerApp.close();
  await waitFor(() => ramDirs().length === 0, 'the offer run cleans up its RAM folder');
  const offerApp2 = await launch(offerLink);
  const ow2 = await offerApp2.firstWindow();
  await ow2.waitForSelector('.box h2');
  await ow2.click('.box button:has-text("Open")');
  await ow2.waitForSelector('#doc p');
  await offerApp2.close();
  await waitFor(() => ramDirs().length === 0, 'the second offer run cleans up its RAM folder');

  const lhome = path.join(tmp, 'lhome');
  fs.mkdirSync(path.join(lhome, 'Desktop'), { recursive: true });
  const lapp = path.join(tmp, 'Run.AppImage');
  fs.writeFileSync(lapp, 'fake appimage');
  const launchAs = (extra) => _electron.launch({ executablePath: require('electron'), args: [root, '--no-sandbox'], env: { ...env, ...extra } });
  const lnch = await launchAs({ NULLREADER_TEST_HOME: lhome, NULLREADER_TEST_APPIMAGE: lapp });
  const lw = await lnch.firstWindow();
  await lw.waitForFunction(() => window.nr !== undefined);
  await openMenu(lw);
  await lw.waitForFunction(() => document.getElementById('launcher') && !document.getElementById('launcher').hidden);
  assert.equal(await lw.textContent('#launcher'), 'Add to menu');
  assert.equal(fs.existsSync(path.join(lhome, '.local')), false, 'nothing is written until the button is pressed');
  await lw.click('#launcher');
  await lw.waitForFunction(() => document.getElementById('launcher').textContent === 'Update menu copy');
  const entryFile = path.join(lhome, '.local', 'share', 'applications', 'nullreader.desktop');
  assert.match(fs.readFileSync(entryFile, 'utf8'), /^\[Desktop Entry\]\nType=Application\nName=Null Reader\n/);
  assert.match(fs.readFileSync(entryFile, 'utf8'), /MimeType=application\/epub\+zip;/);
  assert.equal(fs.readFileSync(path.join(lhome, '.local', 'share', 'null-reader', 'NullReader.AppImage'), 'utf8'), 'fake appimage');
  assert.equal(fs.statSync(path.join(lhome, '.local', 'share', 'icons', 'hicolor', '256x256', 'apps', 'nullreader.png')).size > 1000, true, 'the icon is written');
  assert.equal(fs.statSync(path.join(lhome, 'Desktop', 'nullreader.desktop')).mode & 0o777, 0o755, 'the desktop icon is written and runnable');
  assert.equal(fs.readFileSync(path.join(lhome, '.config', 'mimeapps.list'), 'utf8'), '[Default Applications]\nx-scheme-handler/nullreader=nullreader.desktop\n', 'only the nullreader: link is registered, no file type default is taken');
  await lnch.close();
  await waitFor(() => ramDirs().length === 0, 'the launcher run cleans up its RAM folder');
  const lnch2 = await launchAs({ NULLREADER_TEST_HOME: lhome, NULLREADER_TEST_APPIMAGE: path.join(lhome, '.local', 'share', 'null-reader', 'NullReader.AppImage') });
  const lw2 = await lnch2.firstWindow();
  await lw2.waitForFunction(() => window.nr !== undefined);
  await openMenu(lw2);
  await lw2.waitForFunction(() => document.getElementById('launcher') && document.getElementById('launcher').textContent === 'Remove from menu');
  await lw2.click('#launcher');
  await lw2.waitForFunction(() => document.getElementById('launcher').textContent === 'Add to menu');
  assert.equal(fs.existsSync(entryFile), false, 'removing takes the menu entry away');
  assert.equal(fs.existsSync(path.join(lhome, 'Desktop', 'nullreader.desktop')), false, 'and the desktop icon');
  assert.equal(fs.existsSync(path.join(lhome, '.local', 'share', 'null-reader')), false, 'and the copy');
  assert.equal(fs.readFileSync(path.join(lhome, '.config', 'mimeapps.list'), 'utf8').trim(), '[Default Applications]', 'and the link registration');
  await lnch2.close();
  await waitFor(() => ramDirs().length === 0, 'the second launcher run cleans up its RAM folder');

  const plain = await launchAs({});
  const pw = await plain.firstWindow();
  await pw.waitForFunction(() => window.nr !== undefined);
  await sleep(500);
  await openMenu(pw);
  assert.equal(await pw.isHidden('#launcher'), true, 'the button is hidden when this is not an AppImage');
  await plain.close();
  await waitFor(() => ramDirs().length === 0, 'the plain run cleans up its RAM folder');

  fs.rmSync(tmp, { recursive: true, force: true });
  console.log('smoke ok');
}

main().then(() => process.exit(0), (e) => {
  console.error(e);
  process.exit(1);
});
