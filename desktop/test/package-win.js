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

const { getCurrentFuseWire, FuseV1Options, FuseState } = require('@electron/fuses');

async function main() {
  const wire = await getCurrentFuseWire(exe);
  for (const [name, want] of Object.entries(EXPECT_FUSES)) {
    const state = wire[FuseV1Options[name]];
    assert.equal(state, want === 'Enabled' ? FuseState.ENABLE : FuseState.DISABLE, `fuse ${name}`);
  }
  const asar = require('@electron/asar');
  const files = asar.listPackage(path.join(unpacked, 'resources', 'app.asar')).map((f) => f.replace(/\\/g, '/'));
  for (const need of ['/src/main.js', '/src/ipc.js', '/ui/index.html', '/package.json']) assert.ok(files.includes(need), `${need} is not in the app archive`);
  assert.ok(!files.some((f) => f.startsWith('/test/') || f.startsWith('/node_modules/')), 'tests or modules were packed');

  console.log('windows package ok');
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
