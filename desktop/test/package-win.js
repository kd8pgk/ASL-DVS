const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');

const root = path.join(__dirname, '..');
const version = require('../package.json').version;
const unpacked = process.env.NC_UNPACKED || path.join(root, 'dist', 'win-unpacked');
const exe = path.join(unpacked, 'Node Controller Desktop.exe');
const portable = path.join(root, 'dist', `NodeControllerWin-${version}.exe`);

const EXPECT_FUSES = {
  RunAsNode: 'Disabled',
  EnableCookieEncryption: 'Enabled',
  EnableNodeOptionsEnvironmentVariable: 'Disabled',
  EnableNodeCliInspectArguments: 'Disabled',
  EnableEmbeddedAsarIntegrityValidation: 'Enabled',
  OnlyLoadAppFromAsar: 'Enabled',
  GrantFileProtocolExtraPrivileges: 'Enabled',
};

assert.ok(fs.existsSync(portable), `${portable} was not built`);
assert.ok(fs.statSync(portable).size > 50 * 1024 * 1024, 'the portable exe is too small to hold the app');
assert.ok(fs.existsSync(exe), `${exe} is missing`);

const cli = path.join(root, 'node_modules', '.bin', process.platform === 'win32' ? 'electron-fuses.cmd' : 'electron-fuses');
const out = execFileSync(cli, ['read', '--app', exe], { encoding: 'utf8', shell: process.platform === 'win32' });
const got = {};
for (const m of out.matchAll(/^\s+(\w+) is (Enabled|Disabled)/gm)) got[m[1]] = m[2];
for (const [k, v] of Object.entries(EXPECT_FUSES)) assert.equal(got[k], v, `fuse ${k}`);

const asar = require('@electron/asar');
const files = asar.listPackage(path.join(unpacked, 'resources', 'app.asar')).map((f) => f.replace(/\\/g, '/'));
for (const need of ['/src/main.js', '/src/ipc.js', '/ui/index.html', '/package.json']) assert.ok(files.includes(need), `${need} is not in the app archive`);
assert.ok(!files.some((f) => f.startsWith('/test/') || f.startsWith('/node_modules/')), 'tests or modules were packed');

console.log('windows package ok');
