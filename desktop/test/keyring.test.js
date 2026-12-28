const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const K = require('../src/keyring');

function fakeSafe({ tag = 'v11', available = true, wait = null, refuse = false } = {}) {
  const s = {
    tag, available, wait, refuse, calls: 0,
    async isAsyncEncryptionAvailable() {
      s.calls += 1;
      if (s.wait) await s.wait;
      return s.available;
    },
    async encryptStringAsync(t) {
      return Buffer.concat([Buffer.from(s.tag), Buffer.from(t).map((b) => b ^ 0x5a)]);
    },
    async decryptStringAsync(b) {
      if (s.refuse) throw new Error('Error while decrypting');
      return { result: Buffer.from(b.subarray(3).map((x) => x ^ 0x5a)).toString(), shouldReEncrypt: false };
    },
  };
  return s;
}

const dirs = [];
function file(name = 'logins.json') {
  const d = fs.mkdtempSync(path.join(os.tmpdir(), 'ncd-kr-'));
  dirs.push(d);
  return path.join(d, name);
}
test.after(() => dirs.forEach((d) => fs.rmSync(d, { recursive: true, force: true })));

test('a password goes in and comes back, and is not readable in between', async () => {
  const k = K.createKeyring({ safe: fakeSafe(), platform: 'linux' });
  assert.equal(k.state(), 'unknown');
  const sealed = await k.seal('pässword 1');
  assert.doesNotMatch(Buffer.from(sealed, 'base64').toString('latin1'), /ssword/);
  assert.equal(await k.unseal(sealed), 'pässword 1');
  assert.equal(k.state(), 'real');
  assert.equal(await k.check(), 'real');
});

test('Linux without a real keyring is refused, whatever Electron says', async () => {
  for (const safe of [fakeSafe({ tag: 'v10' }), fakeSafe({ available: false }), fakeSafe({ tag: 'xyz' })]) {
    const k = K.createKeyring({ safe, platform: 'linux' });
    await assert.rejects(k.seal('secret-word'), { code: 'none' });
    assert.equal(await k.check(), 'none');
  }
  const clear = { ...fakeSafe(), encryptStringAsync: async (t) => Buffer.from(`v11${t}`) };
  await assert.rejects(K.createKeyring({ safe: clear, platform: 'linux' }).seal('secret-word'), { code: 'none' }, 'text that is still readable');
  await assert.rejects(K.createKeyring({ safe: { ...fakeSafe(), encryptStringAsync: async () => { throw new Error('x'); } }, platform: 'win32' }).seal('a'), { code: 'none' });
  assert.ok(await K.createKeyring({ safe: fakeSafe({ tag: 'v10' }), platform: 'win32' }).seal('secret-word'), 'Windows protects it for the user account under its own tag');
});

test('something sealed without a keyring is never opened', async () => {
  const weak = (await fakeSafe({ tag: 'v10' }).encryptStringAsync('secret')).toString('base64');
  await assert.rejects(K.createKeyring({ safe: fakeSafe(), platform: 'linux' }).unseal(weak), { code: 'none' });
  await assert.rejects(K.createKeyring({ safe: fakeSafe(), platform: 'linux' }).unseal(''), { code: 'none' });
});

test('a keyring that says no is told apart from one that does not answer', async () => {
  const sealed = await K.createKeyring({ safe: fakeSafe(), platform: 'linux' }).seal('secret');
  await assert.rejects(K.createKeyring({ safe: fakeSafe({ refuse: true }), platform: 'linux' }).unseal(sealed), { code: 'locked' });
  await assert.rejects(K.createKeyring({ safe: fakeSafe({ available: false }), platform: 'linux' }).unseal(sealed), { code: 'locked' });
  const never = new Promise(() => {});
  const k = K.createKeyring({ safe: fakeSafe({ wait: never }), platform: 'linux', waitMs: 40, slowMs: 10 });
  await assert.rejects(k.unseal(sealed), { code: 'waiting' });
  await assert.rejects(k.seal('x'), { code: 'waiting' });
  assert.equal(k.waiting(), false);
});

test('a slow keyring is announced once and taken back when it answers', async () => {
  let open;
  const told = [];
  const k = K.createKeyring({ safe: fakeSafe({ wait: new Promise((r) => { open = r; }) }), platform: 'linux', waitMs: 5000, slowMs: 10, onSlow: () => told.push('slow'), onEnd: () => told.push('end') });
  const p = k.check();
  await new Promise((r) => setTimeout(r, 40));
  assert.deepEqual([told, k.waiting()], [['slow'], true]);
  open();
  assert.equal(await p, 'real');
  assert.deepEqual([told, k.waiting()], [['slow', 'end'], false]);
  await k.check();
  assert.deepEqual(told, ['slow', 'end'], 'a quick answer says nothing');
});

test('the file of saved passwords is only for this user and comes back as it was', () => {
  const f = file();
  const v = K.createVault(f);
  v.load();
  assert.equal(fs.existsSync(f), false, 'nothing is written until something is kept');
  v.put('n1', { pw: 'djExAAAA', skip: ['pibrary'] });
  v.put('n2', { pw: 'djExBBBB' });
  v.sawKeyring();
  if (process.platform !== 'win32') assert.equal(fs.statSync(f).mode & 0o777, 0o600);
  const again = K.createVault(f);
  again.load();
  assert.deepEqual(again.get('n1'), { pw: 'djExAAAA', skip: ['pibrary'], old: false });
  assert.deepEqual([again.hadKeyring(), again.damaged(), again.get('n3')], [true, false, null]);
  assert.equal(again.remove('n1'), true);
  assert.equal(again.remove('n1'), false);
  assert.equal(again.keepOnly([]), true);
  assert.deepEqual(JSON.parse(fs.readFileSync(f, 'utf8')).logins, {});
});

test('a damaged file is set aside, and odd entries are dropped', () => {
  for (const text of ['{', '[]', 'null', '{"format":"other","logins":{}}', '{"format":"nodecontroller-desktop-logins"}']) {
    const f = file();
    fs.writeFileSync(f, text);
    const v = K.createVault(f);
    v.load();
    assert.equal(v.damaged(), true, text);
    assert.equal(fs.readFileSync(`${f}.damaged`, 'utf8'), text);
  }
  const f = file();
  fs.writeFileSync(f, JSON.stringify({ format: K.FORMAT, version: 1, logins: { a: { pw: 'djExAAAA', skip: ['x', 5, '../x'], old: 'yes' }, b: { pw: 'not base64!' }, c: 7 } }));
  const v = K.createVault(f);
  v.load();
  assert.deepEqual([v.get('a'), v.get('b'), v.get('c'), v.damaged()], [{ pw: 'djExAAAA', skip: ['x'], old: false }, null, null, true]);
});

test('a password that could not be written is not half kept', () => {
  const f = file();
  const v = K.createVault(f);
  v.load();
  v.put('n1', { pw: 'djExAAAA' });
  fs.rmSync(path.dirname(f), { recursive: true });
  fs.writeFileSync(path.dirname(f), 'in the way');
  assert.throws(() => v.put('n1', { pw: 'djExBBBB' }));
  assert.throws(() => v.put('n2', { pw: 'djExBBBB' }));
  assert.deepEqual([v.get('n1').pw, v.get('n2')], ['djExAAAA', null]);
});
