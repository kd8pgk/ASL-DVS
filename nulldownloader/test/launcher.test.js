const nodeTest = require('node:test');
const SKIP = process.platform === 'win32' ? 'the AppImage launcher and its .desktop files are Linux-only; Windows has src/winlauncher.js' : false;
const test = (name, fn) => nodeTest(name, { skip: SKIP }, fn);
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const L = require('../src/launcher');

test('the menu entry opens dsdl: links and quotes its path safely', () => {
  const e = L.desktopEntry({ exec: '/home/a/.local/share/null-downloader/NullDownloader.AppImage', version: '0.8.0' });
  assert.match(e, /^Name=Null Downloader$/m);
  assert.match(e, /^Exec="\/home\/a\/\.local\/share\/null-downloader\/NullDownloader\.AppImage" %u$/m);
  assert.match(e, /^MimeType=x-scheme-handler\/nulldl;x-scheme-handler\/dsdl;$/m);
  assert.match(e, /^StartupWMClass=nulldownloader$/m);
  assert.equal(L.desktopEntry({ exec: '/home/a$(rm -rf ~)/x', version: '1' }), '');
  assert.equal(L.desktopEntry({ exec: '/home/a"b/x', version: '1' }), '');
});

test('links are taken from dsdl: and http(s) arguments only', () => {
  assert.deepEqual(L.linksFromArgv(['nulldl:https://ex.com/n.iso', 'nulldl://https://ex.com/n2.iso']), ['https://ex.com/n.iso', 'https://ex.com/n2.iso']);
  assert.deepEqual(L.linksFromArgv(['/opt/app', '--no-sandbox', 'dsdl:https://ex.com/a.iso', 'dsdl://https://ex.com/b.zip', 'dsdl:https%3A%2F%2Fex.com%2Fc.pdf', 'https://ex.com/d', 'file:///etc/passwd', 'dsdl:javascript:alert(1)', 'dsdl://evil.com/x', 'dsdl:https://ex.com/a.iso', '.']), ['https://ex.com/a.iso', 'https://ex.com/b.zip', 'https://ex.com/c.pdf', 'https://ex.com/d']);
  assert.equal(L.linksFromArgv(Array.from({ length: 80 }, (_, i) => `https://ex.com/${i}`)).length, 50);
});

test('mimeapps.list: our handler goes first, the user\'s others stay and come back', () => {
  const start = '[Added Associations]\ntext/html=firefox.desktop;\n\n[Default Applications]\ntext/html=firefox.desktop\nx-scheme-handler/dsdl=other.desktop\n';
  const on = L.withSchemes(start, true);
  assert.match(on, /^x-scheme-handler\/dsdl=nulldownloader\.desktop;other\.desktop$/m);
  assert.match(on, /^x-scheme-handler\/nulldl=nulldownloader\.desktop$/m);
  assert.match(on, /^text\/html=firefox\.desktop;$/m);
  assert.equal(L.schemeOwned(on), true);
  assert.equal(L.withSchemes(on, true), on, 'adding twice changes nothing');
  assert.equal(L.withSchemes(on, false), start);
  assert.equal(L.withScheme('', true), '[Default Applications]\nx-scheme-handler/nulldl=nulldownloader.desktop\n');
  assert.equal(L.withScheme('[Default Applications]\nx-scheme-handler/nulldl=nulldownloader.desktop\n', false), '[Default Applications]\n');
  assert.equal(L.schemeOwned('[Added Associations]\nx-scheme-handler/nulldl=nulldownloader.desktop\n'), false);
  const both = L.withSchemes('[Default Applications]\nx-scheme-handler/dsdl=desktopdownloader.desktop\n', true);
  assert.equal(both, '[Default Applications]\nx-scheme-handler/dsdl=nulldownloader.desktop\nx-scheme-handler/nulldl=nulldownloader.desktop\n', 'the old entry name is replaced, both schemes point at the new one');
  assert.equal(L.withSchemes(both, false), '[Default Applications]\n');
});

test('add to menu and remove from menu, in a scratch home', () => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-launch-'));
  fs.mkdirSync(path.join(home, 'Desktop'));
  fs.mkdirSync(path.join(home, '.config'));
  fs.writeFileSync(path.join(home, '.config', 'mimeapps.list'), '[Default Applications]\ntext/html=firefox.desktop\n');
  const running = path.join(home, 'Downloads-NullDownloader-0.8.0.AppImage');
  fs.writeFileSync(running, 'appimage');
  const env = L.launcherEnv({ packaged: false, env: { DD_TEST_APPIMAGE: running, DD_TEST_HOME: home }, home: '/nowhere' });
  const paths = env.launcherPaths();
  assert.equal(L.launcherStatus(paths, running, '0.4.0').installed, false);
  assert.deepEqual(L.installLauncher({ paths, running, iconPng: Buffer.from('png'), version: '0.4.0' }), { ok: true, shortcut: path.join(home, 'Desktop', 'nulldownloader.desktop') });
  const s = L.launcherStatus(paths, running, '0.4.0');
  assert.equal(s.installed, true);
  assert.equal(s.scheme, true);
  assert.equal(s.shortcut, true);
  assert.equal(fs.statSync(paths.app).mode & 0o777, 0o755);
  assert.match(fs.readFileSync(paths.menu, 'utf8'), /%u/);
  assert.match(fs.readFileSync(paths.mimeapps, 'utf8'), /text\/html=firefox\.desktop\nx-scheme-handler\/nulldl=nulldownloader\.desktop\nx-scheme-handler\/dsdl=nulldownloader\.desktop/);
  L.removeLauncher({ paths });
  for (const f of [paths.app, paths.menu, paths.icon, paths.version, paths.shortcut, paths.appDir]) assert.equal(fs.existsSync(f), false, f);
  assert.equal(fs.readFileSync(paths.mimeapps, 'utf8'), '[Default Applications]\ntext/html=firefox.desktop\n');
  assert.ok(fs.existsSync(running), 'the AppImage you ran is left alone');
  assert.match(L.installLauncher({ paths, running: '', version: '1' }).error, /not running from an AppImage/);
  fs.rmSync(home, { recursive: true, force: true });
});

test('Add to menu replaces an old Desktop Downloader entry', () => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-legacy-'));
  fs.mkdirSync(path.join(home, 'Desktop'));
  const share = path.join(home, '.local', 'share');
  const oldFiles = [path.join(share, 'desktop-downloader', 'DesktopDownloader.AppImage'), path.join(share, 'desktop-downloader', 'version'), path.join(share, 'applications', 'desktopdownloader.desktop'), path.join(share, 'icons', 'hicolor', '256x256', 'apps', 'desktopdownloader.png'), path.join(home, 'Desktop', 'desktopdownloader.desktop')];
  for (const f of oldFiles) {
    fs.mkdirSync(path.dirname(f), { recursive: true });
    fs.writeFileSync(f, 'old');
  }
  fs.mkdirSync(path.join(home, '.config'), { recursive: true });
  fs.writeFileSync(path.join(home, '.config', 'mimeapps.list'), '[Default Applications]\nx-scheme-handler/dsdl=desktopdownloader.desktop\n');
  const running = path.join(home, 'NullDownloader-0.8.0.AppImage');
  fs.writeFileSync(running, 'new');
  const env = L.launcherEnv({ packaged: false, env: { DD_TEST_APPIMAGE: running, DD_TEST_HOME: home }, home: '/nowhere' });
  const paths = env.launcherPaths();
  L.installLauncher({ paths, running, iconPng: null, version: '0.8.0' });
  for (const f of oldFiles) assert.equal(fs.existsSync(f), false, f);
  assert.equal(fs.existsSync(path.join(share, 'desktop-downloader')), false);
  assert.ok(fs.existsSync(path.join(share, 'null-downloader', 'NullDownloader.AppImage')));
  assert.ok(fs.existsSync(path.join(home, 'Desktop', 'nulldownloader.desktop')));
  assert.equal(fs.readFileSync(paths.mimeapps, 'utf8'), '[Default Applications]\nx-scheme-handler/dsdl=nulldownloader.desktop\nx-scheme-handler/nulldl=nulldownloader.desktop\n');
  fs.rmSync(home, { recursive: true, force: true });
});
