const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const WL = require('../src/winlauncher');

function setup() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'ndwin-'));
  const downloads = path.join(root, 'Downloads');
  fs.mkdirSync(downloads);
  const exe = path.join(downloads, 'NullDownloaderWin-1.0.0.exe');
  fs.writeFileSync(exe, 'fake exe');
  const desktop = path.join(root, 'Desktop');
  fs.mkdirSync(desktop);
  const paths = {
    appDir: path.join(root, 'Programs', 'Null Downloader'),
    app: path.join(root, 'Programs', 'Null Downloader', 'NullDownloaderWin.exe'),
    version: path.join(root, 'Programs', 'Null Downloader', 'version'),
    menu: path.join(root, 'Start', 'Null Downloader.lnk'),
    shortcut: path.join(desktop, 'Null Downloader.lnk'),
  };
  const calls = [];
  const proto = [];
  const app = {
    setAsDefaultProtocolClient: (...a) => (proto.push(['set', ...a]), true),
    removeAsDefaultProtocolClient: (...a) => (proto.push(['remove', ...a]), true),
  };
  const shell = {
    writeShortcutLink(file, op, opts) {
      calls.push({ file, op, opts });
      fs.writeFileSync(file, 'lnk');
      return true;
    },
  };
  return { root, exe, paths, shell, calls, app, proto };
}

test('the Windows paths sit under the real LocalAppData, Roaming Start menu and Desktop', () => {
  const p = WL.winPaths({ localAppData: 'C:\\Users\\u\\AppData\\Local', appData: 'C:\\Users\\u\\AppData\\Roaming', desktop: 'C:\\Users\\u\\OneDrive\\Desktop' });
  assert.equal(p.app, 'C:\\Users\\u\\AppData\\Local\\Programs\\Null Downloader\\NullDownloaderWin.exe');
  assert.equal(p.menu, 'C:\\Users\\u\\AppData\\Roaming\\Microsoft\\Windows\\Start Menu\\Programs\\Null Downloader.lnk');
  assert.equal(p.shortcut, 'C:\\Users\\u\\OneDrive\\Desktop\\Null Downloader.lnk');
  assert.equal(WL.winPaths({ localAppData: 'C:\\L', appData: 'C:\\A', desktop: '' }).shortcut, '');
});

test('only a packaged portable exe with an absolute .exe path counts as running', () => {
  const yes = () => true;
  const exe = 'C:\\Users\\u\\Downloads\\NullDownloaderWin-1.0.0.exe';
  assert.equal(WL.runningExe({ PORTABLE_EXECUTABLE_FILE: exe }, true, yes), exe);
  assert.equal(WL.runningExe({ PORTABLE_EXECUTABLE_FILE: exe }, false, yes), '');
  assert.equal(WL.runningExe({ PORTABLE_EXECUTABLE_FILE: 'x.exe' }, true, yes), '');
  assert.equal(WL.runningExe({ PORTABLE_EXECUTABLE_FILE: 'C:\\a.bat' }, true, yes), '');
  assert.equal(WL.runningExe({ PORTABLE_EXECUTABLE_FILE: exe }, true, () => false), '');
  assert.equal(WL.runningExe({}, true, yes), '');
});

test('install copies the exe, writes the version and makes the Start menu and Desktop shortcuts; remove takes them away', () => {
  const s = setup();
  assert.equal(WL.winStatus(s.paths, s.exe, '1.0.0').installed, false);
  assert.equal(WL.winStatus(s.paths, s.exe, '1.0.0').available, true);
  const r = WL.winInstall({ paths: s.paths, running: s.exe, version: '1.0.0', shell: s.shell, app: s.app });
  assert.deepEqual(r, { ok: true, shortcut: s.paths.shortcut, scheme: true });
  assert.deepEqual(s.proto, [['set', 'nulldl', s.paths.app, []], ['set', 'dsdl', s.paths.app, []]]);
  assert.equal(fs.readFileSync(s.paths.app, 'utf8'), 'fake exe');
  assert.equal(fs.readFileSync(s.paths.version, 'utf8'), '1.0.0\n');
  assert.equal(s.calls.length, 2);
  assert.equal(s.calls[0].file, s.paths.menu);
  assert.equal(s.calls[0].op, 'create');
  assert.equal(s.calls[0].opts.target, s.paths.app);
  assert.equal(s.calls[0].opts.icon, s.paths.app);
  assert.equal(s.calls[0].opts.appUserModelId, 'io.github.kd8pgk.nulldownloader');
  const st = WL.winStatus(s.paths, s.exe, '1.0.0');
  assert.equal(st.installed, true);
  assert.equal(st.fromInstalled, false);
  assert.equal(st.shortcut, true);
  assert.equal(WL.winStatus(s.paths, s.exe, '2.0.0').newer, true);
  assert.equal(WL.winStatus(s.paths, s.paths.app, '1.0.0').fromInstalled, true);
  assert.deepEqual(WL.winRemove({ paths: s.paths, app: s.app }), { ok: true });
  assert.deepEqual(s.proto.slice(2), [['remove', 'nulldl', s.paths.app, []], ['remove', 'dsdl', s.paths.app, []]]);
  for (const f of [s.paths.app, s.paths.version, s.paths.menu, s.paths.shortcut, s.paths.appDir]) assert.equal(fs.existsSync(f), false, f);
  assert.equal(fs.existsSync(s.exe), true);
});

test('no Desktop folder means no Desktop shortcut, and nothing is written when this is not the portable exe', () => {
  const s = setup();
  fs.rmSync(path.dirname(s.paths.shortcut), { recursive: true });
  const r = WL.winInstall({ paths: s.paths, running: s.exe, version: '1.0.0', shell: s.shell });
  assert.deepEqual(r, { ok: true, shortcut: '', scheme: false });
  assert.equal(s.calls.length, 1);
  const t = setup();
  assert.match(WL.winInstall({ paths: t.paths, running: '', version: '1.0.0', shell: t.shell }).error, /portable exe/);
  assert.equal(fs.existsSync(t.paths.appDir), false);
  assert.equal(t.calls.length, 0);
});

test('a failed shortcut is reported, not hidden', () => {
  const s = setup();
  const r = WL.winInstall({ paths: s.paths, running: s.exe, version: '1.0.0', shell: { writeShortcutLink: () => false } });
  assert.match(r.error, /Start menu/);
});
