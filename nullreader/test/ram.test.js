const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const R = require('../src/ram');

function base() {
  return fs.mkdtempSync(path.join(os.tmpdir(), 'nrram-'));
}

test('the working folder is private and holds every place Chromium and the desktop write to', () => {
  const r = R.createRamDir(base());
  if (process.platform !== 'win32') assert.equal(fs.statSync(r.dir).mode & 0o777, 0o700);
  for (const k of R.SUBS) assert.ok(fs.statSync(r.sub[k]).isDirectory(), k);
  assert.ok(path.basename(r.dir).startsWith(R.PREFIX));
  fs.writeFileSync(path.join(r.sub.data, 'recently-used.xbel'), 'x');
  assert.equal(R.removeRamDir(r.dir), true);
  assert.equal(fs.existsSync(r.dir), false);
});

test('a folder left by a crashed run is removed at the next start; a running one is kept', () => {
  const b = base();
  const dead = R.createRamDir(b, 999999);
  const live = R.createRamDir(b, process.pid);
  assert.equal(R.sweepRamDirs(b), 1);
  assert.equal(fs.existsSync(dead.dir), false);
  assert.equal(fs.existsSync(live.dir), true);
});

test('only Null Reader folders are ever removed', () => {
  const b = base();
  const other = path.join(b, 'null-browser-0-1-x');
  fs.mkdirSync(other);
  assert.equal(R.removeRamDir(other), false);
  assert.equal(R.removeRamDir(`${R.PREFIX}relative`), false);
  assert.equal(R.sweepRamDirs(b), 0);
  assert.equal(fs.existsSync(other), true);
  assert.equal(R.removeAfterExit(other, 1, () => assert.fail('must not run')), false);
});

test('the real home and config folders are never inside a RAM folder', () => {
  const home = base();
  assert.equal(R.realHome({ NULLREADER_REAL_HOME: home }, '/fallback'), home);
  assert.equal(R.realHome({ NULLREADER_REAL_HOME: 'relative' }, '/fallback'), '/fallback');
  assert.equal(R.realHome({ NULLREADER_REAL_HOME: '/dev/shm/null-reader-0-1-abc' }, '/fallback'), '/fallback');
  assert.equal(R.realConfig({ NULLREADER_REAL_CONFIG: '/c' }, '/h', true), '/c');
  assert.equal(R.realConfig({ XDG_CONFIG_HOME: '/x' }, '/h', false), '/x');
  assert.equal(R.realConfig({ XDG_CONFIG_HOME: '/x' }, '/h', true), path.join('/h', '.config'));
  assert.equal(R.realConfig({ NULLREADER_REAL_CONFIG: '/dev/shm/null-reader-0-1-a/config' }, '/h', true), path.join('/h', '.config'));
});

test('the launcher folder is adopted only when it is a Null Reader folder', () => {
  const r = R.createRamDir(base());
  assert.equal(R.prelaunchDir(r.dir), r.dir);
  assert.equal(R.prelaunchDir('/tmp'), '');
  assert.equal(R.prelaunchDir('relative/null-reader-x'), '');
});

test('on Windows the cleaner is a hidden PowerShell that waits for the reader, with the pid and folder in the environment', () => {
  const calls = [];
  const fake = (cmd, args, opts) => {
    calls.push({ cmd, args, opts });
    return { unref() {} };
  };
  const dir = path.join(os.tmpdir(), `${R.PREFIX}u-77-abc`);
  assert.equal(R.removeAfterExit(dir, 77, fake, 'win32'), true);
  assert.equal(calls[0].cmd, 'powershell.exe');
  assert.ok(!calls[0].args.join(' ').includes(dir));
  assert.match(calls[0].args[calls[0].args.length - 1], /Get-Process -Id .*Remove-Item -LiteralPath \$env:NR_DIR/);
  assert.equal(calls[0].opts.env.NR_PID, '77');
  assert.equal(calls[0].opts.env.NR_DIR, dir);
  assert.equal(calls[0].opts.windowsHide, true);
  assert.equal(R.removeAfterExit('relative/null-reader-x', 1, fake, 'win32'), false);
  assert.equal(calls.length, 1);
});

test('on Windows the real config folder is the real AppData, never the redirected one', () => {
  const roaming = 'C:\\Users\\u\\AppData\\Roaming';
  assert.equal(R.realConfig({ APPDATA: roaming }, 'C:\\Users\\u', false, 'win32'), roaming);
  assert.equal(R.realConfig({ APPDATA: `C:\\T\\${R.PREFIX}u-1-a\\config` }, '/h', true, 'win32'), path.join('/h', '.config'));
  assert.equal(R.realConfig({ NULLREADER_REAL_CONFIG: '/c', APPDATA: roaming }, '/h', true, 'win32'), '/c');
  assert.equal(R.realConfig({ APPDATA: roaming }, '/h', true, 'linux'), path.join('/h', '.config'));
  assert.deepEqual(Object.keys(R.winOriginals({ APPDATA: 'a', TEMP: 't', PATH: 'p' })).sort(), ['APPDATA', 'TEMP']);
});
