const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const net = require('node:net');
const path = require('node:path');
const H = require('../src/handoff');

function talk(file, text) {
  return new Promise((resolve, reject) => {
    const c = net.createConnection(file);
    let got = '';
    c.setEncoding('utf8');
    c.on('data', (d) => {
      got += d;
    });
    c.on('end', () => resolve(got.trim() ? JSON.parse(got) : null));
    c.on('error', reject);
    c.write(text);
  });
}

test('messages are cleaned: web links only, a sign-in only if it is one sane line', () => {
  assert.equal(H.cleanMessage({ v: 2, links: [] }).error, 'not a hand-off message');
  assert.equal(H.cleanMessage({ v: 1, links: [{ url: 'file:///etc/passwd' }] }).error, 'no web links');
  const m = H.cleanMessage({
    v: 1,
    from: 'Null Browser',
    links: [
      { url: 'https://ex.com/a.iso', cookie: 'sid=1; t=2' },
      { url: 'https://ex.com/b.iso', cookie: 'sid=1\r\nX-Evil: 1' },
      { url: 'https://ex.com/c.iso', cookie: 'x'.repeat(9000) },
      { url: 'javascript:alert(1)' },
      'junk',
    ],
  });
  assert.equal(m.from, 'Null Browser');
  assert.deepEqual(m.links, [{ url: 'https://ex.com/a.iso', cookie: 'sid=1; t=2' }, { url: 'https://ex.com/b.iso', cookie: '' }, { url: 'https://ex.com/c.iso', cookie: '' }]);
  assert.equal(H.cleanMessage({ v: 1, from: 'Something Else', links: [{ url: 'https://ex.com/' }] }).from, 'another app');
  assert.equal(H.cleanMessage({ v: 1, links: Array.from({ length: 80 }, (_, i) => ({ url: `https://ex.com/${i}` })) }).links.length, H.MAX_LINKS);
});

test('the socket is private to the user, answers once per connection, and goes on close', { skip: process.platform === 'win32' ? 'the hand-off is a Unix socket; Windows gets a named pipe' : false }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-hand-'));
  fs.writeFileSync(path.join(dir, H.SOCKET), 'stale');
  const seen = [];
  const h = await H.startServer(dir, (msg) => {
    seen.push(msg);
    return { ok: true, waiting: msg.links.length };
  });
  assert.ok(h);
  const st = fs.statSync(h.file);
  assert.ok(st.isSocket());
  assert.equal(st.mode & 0o777, 0o600);
  assert.deepEqual(await talk(h.file, `${JSON.stringify({ v: 1, from: 'Null Browser', links: [{ url: 'https://ex.com/a', cookie: 'sid=1' }] })}\n`), { ok: true, waiting: 1 });
  assert.equal(seen[0].links[0].cookie, 'sid=1');
  assert.deepEqual(await talk(h.file, 'not json\n'), { ok: false, message: 'not JSON' });
  assert.deepEqual(await talk(h.file, `${JSON.stringify({ v: 1, links: [{ url: 'ftp://x' }] })}\n`), { ok: false, message: 'no web links' });
  assert.deepEqual(await talk(h.file, 'x'.repeat(H.MAX_BYTES + 10)), { ok: false, message: 'too big' });
  assert.equal(seen.length, 1, 'only the good message reached the app');
  h.close();
  assert.equal(fs.existsSync(h.file), false);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('only Null Browser can ask for a quiet hand-off', () => {
  assert.equal(H.cleanMessage({ v: 1, from: 'Null Browser', quiet: true, links: [{ url: 'https://ex.com/' }] }).quiet, true);
  assert.equal(H.cleanMessage({ v: 1, from: 'Null Browser', links: [{ url: 'https://ex.com/' }] }).quiet, false);
  assert.equal(H.cleanMessage({ v: 1, from: 'Something Else', quiet: true, links: [{ url: 'https://ex.com/' }] }).quiet, false);
});

test('flags: the hosts are given once, host names only, and a link message is not mistaken for it', { skip: process.platform === 'win32' ? 'the hand-off is a Unix socket; Windows gets a named pipe' : false }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-flags-'));
  let held = ['evil.example', 'x'.repeat(300), 5];
  const seen = [];
  const h = await H.startServer(dir, (msg) => {
    seen.push(msg);
    return { ok: true, waiting: 0 };
  }, () => {
    const out = held;
    held = [];
    return out;
  });
  assert.deepEqual(await talk(h.file, `${JSON.stringify({ v: 1, op: 'flags' })}\n`), { ok: true, hosts: ['evil.example'] });
  assert.deepEqual(await talk(h.file, `${JSON.stringify({ v: 1, op: 'flags' })}\n`), { ok: true, hosts: [] });
  assert.equal(seen.length, 0);
  assert.deepEqual(await talk(h.file, `${JSON.stringify({ v: 2, op: 'flags' })}\n`), { ok: false, message: 'not a hand-off message' });
  h.close();
  const bare = await H.startServer(dir, () => ({ ok: true }));
  assert.deepEqual(await talk(bare.file, `${JSON.stringify({ v: 1, op: 'flags' })}\n`), { ok: true, hosts: [] });
  bare.close();
  fs.rmSync(dir, { recursive: true, force: true });
});
