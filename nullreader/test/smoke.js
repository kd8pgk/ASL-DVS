const { _electron } = require('playwright');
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

  await win.selectOption('#weight', '400');
  assert.equal(await win.evaluate(() => getComputedStyle(document.querySelector('#doc p')).fontWeight), '400');
  await win.selectOption('#weight', '300');

  await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].setSize(640, 440));
  for (let i = 0; i < 4; i += 1) await win.click('#larger');
  await win.evaluate(() => {
    const v = document.querySelector('#doc .v');
    document.getElementById('page').scrollTop = v.offsetTop;
  });
  await win.click('#mark');
  await waitFor(async () => (await win.locator('#here li').count()) === 1, 'the bookmark in the list');
  assert.equal(await win.isVisible('#marks'), true);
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

  await win.click('#here li button:has-text("Rename")');
  await win.fill('#here li input', 'The verse');
  await win.press('#here li input', 'Enter');
  await waitFor(() => JSON.parse(fs.readFileSync(file, 'utf8')).bookmarks[0].label === 'The verse', 'the rename saved');

  await win.selectOption('#mode', 'written');
  await win.waitForSelector('#doc .l');
  assert.equal(await win.evaluate(() => getComputedStyle(document.querySelector('#doc .l')).fontWeight), '300');
  const top = await win.evaluate(() => {
    const kids = document.getElementById('doc').children;
    const page = document.getElementById('page');
    for (const k of kids) if (k.offsetTop + k.offsetHeight > page.scrollTop + 4) return Number(k.dataset.at);
    return -1;
  });
  assert.ok(Math.abs(top - verseAt) < 80, 'the same place is kept when the view changes');
  await win.selectOption('#mode', 'formatted');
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
  assert.equal(await win.locator('#here li').count(), 0);
  assert.equal(await win.locator('#others li').count(), 1, 'the other book\'s bookmark is listed');

  await app.evaluate(({ BrowserWindow }, p) => BrowserWindow.getAllWindows()[0].webContents.send('open-file', p), path.join(secret, 'server.log'));
  await win.waitForSelector('#doc.mono .l');
  assert.match(await win.evaluate(() => getComputedStyle(document.querySelector('#doc .l')).fontFamily), /monospace/);
  assert.equal(await win.isDisabled('#mode'), true);

  await app.close();
  await waitFor(() => ramDirs().length === 0, 'the RAM folder removed on quit');
  assert.deepEqual(added().filter((p) => p !== '.config'), ['.config/null-reader', '.config/null-reader/bookmarks.json'], 'nothing else in the real home after quitting');

  fs.renameSync(book, path.join(moved, 'renamed.txt'));
  const app2 = await launch(path.join(moved, 'renamed.txt'));
  const w2 = await app2.firstWindow();
  await w2.waitForSelector('#doc p');
  await w2.click('#marksbtn');
  await waitFor(async () => (await w2.locator('#here li').count()) === 1, 'the moved file matched by its contents');
  assert.equal(await w2.textContent('#here .mlabel'), 'The verse');
  assert.equal(await w2.evaluate(() => document.getElementById('page').scrollTop), 0);
  await w2.click('#here .mlabel');
  await waitFor(() => w2.evaluate(() => document.getElementById('page').scrollTop > 0 || document.getElementById('page').scrollHeight <= document.getElementById('page').clientHeight), 'jumped to the bookmark');
  await w2.click('#here li button:has-text("Remove")');
  await waitFor(() => JSON.parse(fs.readFileSync(file, 'utf8')).bookmarks.length === 0, 'the removal saved');
  await app2.close();
  await waitFor(() => ramDirs().length === 0, 'the RAM folder removed again');

  fs.rmSync(tmp, { recursive: true, force: true });
  console.log('smoke ok');
}

main().then(() => process.exit(0), (e) => {
  console.error(e);
  process.exit(1);
});
