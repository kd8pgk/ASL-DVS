const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const Q = require('../src/quarantine');
const RL = require('../src/release');
const GH = require('../src/github');

test('Windows file names: reserved device names and trailing dots or spaces are fixed, other systems are left alone', () => {
  assert.equal(Q.safeFileName('CON', 'win32'), '_CON');
  assert.equal(Q.safeFileName('nul.txt', 'win32'), '_nul.txt');
  assert.equal(Q.safeFileName('Com1.tar.gz', 'win32'), '_Com1.tar.gz');
  assert.equal(Q.safeFileName('LPT9', 'win32'), '_LPT9');
  assert.equal(Q.safeFileName('console.txt', 'win32'), 'console.txt');
  assert.equal(Q.safeFileName('report. . ', 'win32'), 'report');
  assert.equal(Q.safeFileName('...', 'win32'), 'download');
  assert.equal(Q.safeFileName('a:b*c?.txt', 'win32'), 'a_b_c_.txt');
  assert.equal(Q.safeFileName('CON', 'linux'), 'CON');
  assert.equal(Q.safeFileName('report.', 'linux'), 'report.');
});

test('Windows runs these extensions as programs, so they need the second click there', () => {
  const text = Buffer.from('echo hello\r\npause\r\n');
  for (const name of ['setup.bat', 'run.CMD', 'x.ps1', 'a.vbs', 'invoice.pdf.js', 'tool.msi', 'link.lnk', 'page.hta', 'lib.dll', 'app.jar']) {
    const v = Q.checkBuffer(name, '', text, true, 'win32');
    assert.equal(v.verdict, 'program', name);
    assert.match(v.reason, /Windows runs/);
  }
  assert.notEqual(Q.checkBuffer('setup.bat', '', text, true, 'linux').verdict, 'program');
  assert.notEqual(Q.checkBuffer('notes.txt', '', text, true, 'win32').verdict, 'program');
  assert.equal(Q.winProgramExt('a.EXE'), '.exe');
  assert.equal(Q.winProgramExt('a.pdf'), '');
});

test('a locked file is tried again on Windows, with a limit, and never on other systems', async () => {
  let n = 0;
  const flaky = () => {
    n += 1;
    if (n < 4) throw Object.assign(new Error('locked'), { code: 'EBUSY' });
    return 'ok';
  };
  assert.equal(await RL.whileBusy(flaky, 'win32', 1), 'ok');
  assert.equal(n, 4);
  let m = 0;
  await assert.rejects(RL.whileBusy(() => {
    m += 1;
    throw Object.assign(new Error('locked'), { code: 'EPERM' });
  }, 'win32', 1), /locked/);
  assert.equal(m, 9);
  let k = 0;
  await assert.rejects(RL.whileBusy(() => {
    k += 1;
    throw Object.assign(new Error('locked'), { code: 'EBUSY' });
  }, 'linux', 1), /locked/);
  assert.equal(k, 1);
  let j = 0;
  await assert.rejects(RL.whileBusy(() => {
    j += 1;
    throw Object.assign(new Error('gone'), { code: 'ENOENT' });
  }, 'win32', 1), /gone/);
  assert.equal(j, 1);
});

test('placing a file never overwrites: an existing name is reported, on every system', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ddwin-'));
  const a = path.join(dir, 'a');
  fs.writeFileSync(a, 'one');
  await RL.placeFile(a, path.join(dir, 'b'));
  assert.equal(fs.readFileSync(path.join(dir, 'b'), 'utf8'), 'one');
  await assert.rejects(RL.placeFile(a, path.join(dir, 'b')), { code: 'EEXIST' });
  await RL.placeFile(a, path.join(dir, 'c'), 'win32', 1);
  await assert.rejects(RL.placeFile(a, path.join(dir, 'c'), 'win32', 1), { code: 'EEXIST' });
  assert.equal(fs.readFileSync(path.join(dir, 'c'), 'utf8'), 'one');
});

test('the Internet-zone mark is written on Windows only, and a failure is not fatal', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ddwin-'));
  const f = path.join(dir, 'x.bin');
  fs.writeFileSync(f, 'x');
  assert.equal(RL.markDownloaded(f, 'linux'), false);
  assert.deepEqual(fs.readdirSync(dir), ['x.bin']);
  if (process.platform !== 'win32') assert.equal(RL.markDownloaded(path.join(dir, 'missing', 'x'), 'win32'), false);
  else {
    assert.equal(RL.markDownloaded(f, 'win32'), true);
    assert.match(fs.readFileSync(`${f}:Zone.Identifier`, 'utf8'), /ZoneId=3/);
  }
});

test('Update Null apps picks the Windows exe builds on Windows and the AppImages elsewhere', () => {
  const dl = (tag, name) => ({ name, size: 5, browser_download_url: `https://github.com/kd8pgk/ASL-DVS/releases/download/${tag}/${name}` });
  const rel = (tag, when, name) => ({ tag_name: tag, published_at: when, prerelease: true, assets: [dl(tag, name)] });
  const body = JSON.stringify([
    rel('nullbrowser-win-v0.26.0', '2026-12-05T00:00:00Z', 'NullBrowserWin-0.26.0.exe'),
    rel('nullreader-win-v0.5.0', '2026-12-04T00:00:00Z', 'NullReaderWin-0.5.0.exe'),
    rel('desktop-win-v0.15.0', '2026-12-05T01:00:00Z', 'NodeControllerWin-0.15.0.exe'),
    rel('nullbrowser-v0.26.0', '2026-12-05T00:00:00Z', 'NullBrowser-0.26.0.AppImage'),
  ]);
  const assets = GH.assetsFrom(body, 'kd8pgk', 'ASL-DVS');
  const win = GH.updatesFrom(assets, 'desktop', 'win32');
  assert.deepEqual(win.map(([l, a]) => [l, a.name]), [['Node Controller Desktop Win', 'NodeControllerWin-0.15.0.exe'], ['Null Browser Win', 'NullBrowserWin-0.26.0.exe'], ['Null Reader Win', 'NullReaderWin-0.5.0.exe']]);
  const linux = GH.updatesFrom(assets, 'desktop', 'linux');
  assert.deepEqual(linux.map(([l]) => l), ['Null Browser']);
  const wantWin = GH.updatesFrom(assets, 'windows', 'linux');
  assert.deepEqual(wantWin.map(([l]) => l), win.map(([l]) => l), 'the Windows list can be asked for from Linux');
  assert.equal(GH.updateFamilies('windows', 'linux').length, 4);
  assert.equal(GH.platformName('windows'), 'Windows');
  assert.ok(GH.updateFamilies('desktop', 'linux').some(([f]) => f === 'desktop'), 'Node Controller Desktop is offered on Linux too');
  assert.equal(GH.updateFamilies('desktop', 'win32').length, 4);
  assert.equal(GH.updateFamilies('android', 'win32').length, 4);
  assert.match(GH.updatePage(win, 'desktop', { 'nullreader-win': '0.5.0' }, 'win32').reason, /: 2, 1 up to date, 1 not found/);
});
