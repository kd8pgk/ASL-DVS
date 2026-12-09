const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const P = require('../src/policy');
const R = require('../src/ram');
const { releaseFile } = require('../src/release');
const Q = require('../src/quarantine');

const src = (f) => fs.readFileSync(path.join(__dirname, '..', f), 'utf8').replace(/\r\n/g, '\n');

const POSIX = process.platform !== 'win32';
const TAG = typeof process.getuid === 'function' ? process.getuid() : 'u';

test('links: web addresses only, no passwords, a bare name gets https', () => {
  assert.equal(P.normalizeLink('example.com/a.iso').url, 'https://example.com/a.iso');
  assert.equal(P.normalizeLink('http://example.com/a#frag').url, 'http://example.com/a');
  assert.equal(P.normalizeLink('<https://example.com/x>').url, 'https://example.com/x');
  assert.match(P.normalizeLink('file:///etc/passwd').error, /file links/);
  assert.match(P.normalizeLink('javascript:alert(1)').error, /javascript links/);
  assert.match(P.normalizeLink('https://u:p@example.com/').error, /password/);
  assert.match(P.normalizeLink(`https://e.com/${'a'.repeat(5000)}`).error, /too long/);
  assert.deepEqual(P.splitLinks(' a\nb  c\t'), ['a', 'b', 'c']);
});

test('debugging switches are refused in the packaged app', () => {
  assert.deepEqual(P.unsafeSwitches(['--remote-debugging-port=9222', '--inspect', '-js-flags=x', '--no-sandbox']), ['remote-debugging-port', 'inspect', 'js-flags']);
  assert.match(src('src/main.js'), /if \(app\.isPackaged\) \{\s+const bad = P\.unsafeSwitches/);
});

test('Chromium background services are off, so the idle app talks to no one', () => {
  for (const sw of ['disable-background-networking', 'disable-component-update', 'disable-domain-reliability', 'no-pings', 'dns-over-https-mode=off', 'password-store=basic']) assert.ok(P.SWITCHES.includes(sw), sw);
  for (const f of ['OptimizationHints', 'CertificateTransparencyComponentUpdater', 'NetworkTimeServiceQuerying', 'DnsOverHttpsUpgrade', 'AsyncDns']) assert.ok(P.DISABLED_FEATURES.includes(f), f);
  const main = src('src/main.js');
  assert.match(main, /appendSwitch\('disable-features', P\.DISABLED_FEATURES\.join\(','\)\)/);
  assert.match(main, /for \(const sw of P\.SWITCHES\)/);
  assert.ok(main.includes('ses.setSpellCheckerEnabled(false);') && main.includes('ses.setSpellCheckerLanguages([]);'), 'no dictionary download');
});

test('the window is locked down', () => {
  const main = src('src/main.js');
  for (const s of ['sandbox: true', 'contextIsolation: true', 'nodeIntegration: false', 'devTools: false', 'webviewTag: false', "setWindowOpenHandler(() => ({ action: 'deny' }))", "on('will-navigate', (e) => e.preventDefault())", 'setPermissionRequestHandler((wc, perm, cb) => cb(false))', "credentials: 'omit'", 'useSessionCookies: false', "redirect: 'manual'"]) {
    assert.ok(main.includes(s), s);
  }
  assert.match(src('ui/index.html'), /default-src 'none'; script-src 'self'/);
  for (const f of fs.readdirSync(path.join(__dirname, '..', 'src'))) {
    assert.equal(/child_process|eval\(|new Function/.test(src(`src/${f}`)), false, f);
  }
  const pkg = JSON.parse(src('package.json'));
  assert.equal(pkg.dependencies, undefined);
  assert.deepEqual(Object.keys(pkg.devDependencies).sort(), ['@electron/fuses', 'electron', 'electron-builder']);
  assert.match(pkg.devDependencies.electron, /^44\./);
});

test('the RAM folder is fixed per user, private, and not taken over', () => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-ram-'));
  const a = R.openRamDir(base);
  assert.equal(a.fixed, true);
  assert.equal(path.basename(a.dir), `${R.PREFIX}${TAG}`);
  if (POSIX) assert.equal(fs.statSync(a.dir).mode & 0o777, 0o700);
  assert.ok(fs.statSync(a.sub.dlq).isDirectory() && fs.statSync(a.sub.quarantine).isDirectory());
  if (POSIX) fs.chmodSync(a.dir, 0o755);
  const b = R.openRamDir(base);
  assert.equal(b.dir, a.dir);
  if (POSIX) assert.equal(fs.statSync(a.dir).mode & 0o777, 0o700);
  fs.writeFileSync(path.join(a.sub.dlq, '1.part'), 'x');
  R.emptyDir(a.sub.dlq);
  assert.deepEqual(fs.readdirSync(a.sub.dlq), []);
  assert.equal(R.removeRamDir(a.dir), true);
  if (!POSIX) return;
  const elsewhere = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-else-'));
  fs.symlinkSync(elsewhere, path.join(base, `${R.PREFIX}${TAG}`));
  const c = R.openRamDir(base);
  assert.equal(c.fixed, false);
  assert.notEqual(fs.realpathSync(c.dir), elsewhere);
  assert.equal(R.removeRamDir('/etc'), false);
  assert.equal(R.hasRoom('/x', 10, () => R.RESERVE_BYTES + 10), true);
  assert.equal(R.hasRoom('/x', 11, () => R.RESERVE_BYTES + 10), false);
  fs.rmSync(base, { recursive: true, force: true });
  fs.rmSync(elsewhere, { recursive: true, force: true });
});

test('release: hash checked, never overwrites, never executable', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-rel-'));
  const held = path.join(dir, 'held.bin');
  const dest = path.join(dir, 'Downloads');
  fs.writeFileSync(held, '#!/bin/sh\necho hi\n', { mode: 0o755 });
  const sha = Q.sha256(fs.readFileSync(held));
  const one = await releaseFile(held, dest, 'run.sh', sha);
  const two = await releaseFile(held, dest, 'run.sh', sha);
  assert.equal(path.basename(one), 'run.sh');
  assert.equal(path.basename(two), 'run-2.sh');
  assert.equal(fs.statSync(one).mode & 0o111, 0);
  assert.deepEqual(fs.readdirSync(dest).sort(), ['run-2.sh', 'run.sh']);
  await assert.rejects(releaseFile(held, dest, 'x', 'f'.repeat(64)), /changed in quarantine/);
  const sneaky = await releaseFile(held, dest, '../../escape.sh', sha);
  assert.equal(path.dirname(sneaky), dest);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('Downloads comes from user-dirs.dirs, or ~/Downloads', { skip: POSIX ? false : 'user-dirs.dirs and POSIX paths are Linux-only' }, () => {
  assert.equal(P.downloadsFromUserDirs('XDG_DOWNLOAD_DIR="$HOME/Hent"\n', '/home/a'), '/home/a/Hent');
  assert.equal(P.downloadsFromUserDirs('', '/home/a'), '/home/a/Downloads');
});

test('the app is Null Downloader through and through, and moves its old folders once', () => {
  const main = src('src/main.js');
  assert.match(main, /app\.setName\('Null Downloader'\);\nR\.moveLegacyDir\(path\.join\(app\.getPath\('appData'\), 'Desktop Downloader'\), path\.join\(app\.getPath\('appData'\), 'Null Downloader'\)\);\napp\.setPath\('userData', path\.join\(app\.getPath\('appData'\), 'Null Downloader'\)\);/);
  const pkg = JSON.parse(src('package.json'));
  assert.equal(pkg.name, 'null-downloader');
  assert.equal(pkg.productName, 'Null Downloader');
  assert.equal(pkg.build.linux.artifactName, 'NullDownloader-${version}.${ext}');
  assert.equal(pkg.build.linux.executableName, 'nulldownloader');
  assert.equal(pkg.build.appId, 'io.github.kd8pgk.nulldownloader');
  assert.equal(pkg.desktopName, 'nulldownloader.desktop');
  assert.match(src('ui/index.html'), /<title>Null Downloader<\/title>/);
  assert.equal(R.PREFIX, 'null-downloader-');
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-move-'));
  const old = path.join(base, `${R.LEGACY_PREFIX}${TAG}`);
  fs.mkdirSync(path.join(old, 'dlq'), { recursive: true, mode: 0o700 });
  fs.writeFileSync(path.join(old, 'dlq', '7.part'), 'partial');
  const r = R.openRamDir(base);
  assert.equal(path.basename(r.dir), `${R.PREFIX}${TAG}`);
  assert.equal(fs.readFileSync(path.join(r.sub.dlq, '7.part'), 'utf8'), 'partial', 'a partial download survives the move');
  assert.equal(fs.existsSync(old), false);
  const data = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-data-'));
  fs.mkdirSync(path.join(data, 'Desktop Downloader'));
  fs.writeFileSync(path.join(data, 'Desktop Downloader', 'queue.json'), '{}');
  assert.equal(R.moveLegacyDir(path.join(data, 'Desktop Downloader'), path.join(data, 'Null Downloader')), true);
  assert.equal(fs.readFileSync(path.join(data, 'Null Downloader', 'queue.json'), 'utf8'), '{}');
  fs.mkdirSync(path.join(data, 'Desktop Downloader'));
  assert.equal(R.moveLegacyDir(path.join(data, 'Desktop Downloader'), path.join(data, 'Null Downloader')), false, 'an existing new folder is never overwritten');
  fs.rmSync(base, { recursive: true, force: true });
  fs.rmSync(data, { recursive: true, force: true });
});
