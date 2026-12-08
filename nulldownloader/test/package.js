const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const assert = require('node:assert/strict');
const { execFileSync, spawn, spawnSync } = require('node:child_process');

const root = path.join(__dirname, '..');
const unpacked = process.env.DD_UNPACKED || path.join(root, 'dist', 'linux-unpacked');
const bin = path.join(unpacked, 'nulldownloader');
const ram = path.join('/dev/shm', `null-downloader-${process.getuid()}`);

const EXPECT_FUSES = {
  RunAsNode: 'Disabled',
  EnableCookieEncryption: 'Enabled',
  EnableNodeOptionsEnvironmentVariable: 'Disabled',
  EnableNodeCliInspectArguments: 'Disabled',
  EnableEmbeddedAsarIntegrityValidation: 'Enabled',
  OnlyLoadAppFromAsar: 'Enabled',
  GrantFileProtocolExtraPrivileges: 'Enabled',
};

function fuses() {
  const out = execFileSync(path.join(root, 'node_modules', '.bin', 'electron-fuses'), ['read', '--app', bin], { encoding: 'utf8' });
  const got = {};
  for (const m of out.matchAll(/^\s+(\w+) is (Enabled|Disabled)/gm)) got[m[1]] = m[2];
  return got;
}

function asarFiles() {
  const asar = require('@electron/asar');
  return asar.listPackage(path.join(unpacked, 'resources', 'app.asar')).map((f) => f.replace(/\\/g, '/')).sort();
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

async function waitFor(fn, ms) {
  const until = Date.now() + ms;
  for (;;) {
    if (fn()) return;
    if (Date.now() > until) throw new Error('timed out');
    await sleep(100);
  }
}

function walk(dir) {
  const out = [];
  for (const name of fs.readdirSync(dir)) {
    const p = path.join(dir, name);
    out.push(p);
    if (fs.statSync(p).isDirectory()) out.push(...walk(p));
  }
  return out;
}

async function main() {
  assert.ok(fs.existsSync(bin), 'run npm run dist first');
  const got = fuses();
  for (const [k, v] of Object.entries(EXPECT_FUSES)) assert.equal(got[k], v, `fuse ${k}`);

  const files = asarFiles().filter((f) => !f.endsWith('/') && f !== '/');
  const allowed = /^\/(package\.json|src|ui|src\/[a-z]+\.js|ui\/(app\.js|chrome\.js|chrome\.css|index\.html|style\.css|icon\.png|fonts|fonts\/readex-pro-(400|700)\.woff2))$/;
  for (const f of files) assert.match(f, allowed, `unexpected file in the app archive: ${f}`);
  assert.ok(files.includes('/src/main.js') && files.includes('/ui/index.html'));
  assert.equal(files.some((f) => f.includes('node_modules') || f.includes('/test/')), false);
  assert.deepEqual(fs.readdirSync(path.join(unpacked, 'locales')), ['en-US.pak']);
  assert.equal(fs.existsSync(path.join(unpacked, 'resources', 'app-update.yml')), false);

  for (const flag of ['--remote-debugging-port=9433', '--inspect=9434', '--js-flags=--expose-gc']) {
    const r = spawnSync(bin, ['--no-sandbox', flag], { encoding: 'utf8', timeout: 20000, killSignal: 'SIGKILL' });
    assert.equal(r.status, 2, `${flag} should be refused, got ${r.status}`);
    assert.match(r.stderr, /Refused/);
  }
  const viaEnv = spawnSync(bin, ['--no-sandbox'], { env: { ...process.env, NODE_OPTIONS: '--inspect=9435', ELECTRON_RUN_AS_NODE: '1' }, input: 'console.log(1)', encoding: 'utf8', timeout: 8000, killSignal: 'SIGKILL' });
  assert.notEqual((viaEnv.stdout || '').trim(), '1', 'ELECTRON_RUN_AS_NODE must not run a script');

  fs.rmSync(ram, { recursive: true, force: true });
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-pkg-home-'));
  const env = { ...process.env, HOME: home, XDG_CONFIG_HOME: path.join(home, '.config'), XDG_CACHE_HOME: path.join(home, '.cache'), DD_RAM_BASE: home, DD_DOWNLOADS: home };
  const child = spawn(bin, ['--no-sandbox'], { env, stdio: ['ignore', 'ignore', 'pipe'] });
  let err = '';
  child.stderr.on('data', (d) => {
    err += d.toString();
  });
  await waitFor(() => err.includes('shell-ready') || child.exitCode !== null, 20000);
  assert.ok(err.includes('shell-ready'), `the packaged window did not load its page:\n${err.slice(-600)}`);
  assert.equal(/Failed to load/.test(err), false, `the packaged app reported a load failure:\n${err.slice(-600)}`);
  await sleep(3000);
  assert.equal(child.exitCode, null, 'the packaged app should still be running');
  assert.ok(fs.statSync(ram).isDirectory(), 'the packaged app uses the RAM folder in /dev/shm, not a folder from the environment');
  assert.equal(fs.statSync(ram).mode & 0o777, 0o700);
  await waitFor(() => fs.existsSync(path.join(ram, 'hand.sock')), 5000);
  assert.deepEqual(fs.readdirSync(ram).sort(), ['dlq', 'hand.sock', 'quarantine']);
  assert.ok(fs.statSync(path.join(ram, 'hand.sock')).isSocket());
  assert.equal(fs.statSync(path.join(ram, 'hand.sock')).mode & 0o777, 0o600, 'the hand-off socket is the user\'s alone');
  const ss = spawnSync('ss', ['-H', '-tunap'], { encoding: 'utf8' });
  const mine = (ss.stdout || '').split('\n').filter((l) => /nulldownloader|chrome_crashpad/.test(l));
  const outside = mine.filter((l) => {
    const cols = l.trim().split(/\s+/);
    const peer = cols[5] || '';
    return peer && !/^(127\.|\[::1\]|\*|0\.0\.0\.0|\[::\]|::)/.test(peer);
  });
  assert.deepEqual(outside, [], 'the idle app must not talk to any other host');
  assert.equal(mine.some((l) => /LISTEN/.test(l)), false, 'the app must not listen on any port');
  const second = spawnSync(bin, ['--no-sandbox'], { env, encoding: 'utf8', timeout: 15000, killSignal: 'SIGKILL' });
  assert.equal(second.status, 0, 'a second copy hands over to the first and exits');
  assert.equal(child.exitCode, null, 'the first copy keeps running');
  child.kill('SIGTERM');
  await waitFor(() => child.exitCode !== null, 10000);
  await waitFor(() => !fs.existsSync(ram), 10000);
  const written = walk(home).map((p) => p.slice(home.length + 1)).filter((p) => !p.startsWith(`.config${path.sep}Null Downloader`) && p !== '.config');
  const systemCache = /^(\.cache|\.cache\/fontconfig(\/.*)?|\.local|\.local\/share|\.local\/share\/fonts|\.local\/share\/pki|\.local\/share\/pki\/nssdb(\/(cert9\.db|key4\.db|pkcs11\.txt))?)$/;
  assert.deepEqual(written.filter((p) => !systemCache.test(p)), [], 'only the app data folder and the system font and certificate caches are written in home');
  fs.rmSync(home, { recursive: true, force: true });
  console.log('package ok');
}

main().then(() => process.exit(0), (e) => {
  console.error(e);
  process.exit(1);
});
