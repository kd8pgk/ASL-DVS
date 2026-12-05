const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const HO = require('../src/handoff');
const DD = require('../../nulldownloader/src/handoff');

const POSIX = process.platform !== 'win32';

function tmp() {
  return fs.mkdtempSync(path.join(os.tmpdir(), 'nbpipe-'));
}

function sockPath(dir) {
  return POSIX ? path.join(dir, 'p.sock') : `\\\\.\\pipe\\nbtest-${path.basename(dir)}`;
}

test('both apps name the pipe the same way, per user, and the token file is in the downloader folder', () => {
  for (const u of ['Alice', 'bob', 'DOMAIN user']) assert.equal(HO.ddPipe(u), DD.pipeName(u));
  assert.notEqual(HO.ddPipe('alice'), HO.ddPipe('bob'));
  assert.equal(HO.ddPipe('Alice'), HO.ddPipe('alice'));
  assert.match(HO.ddPipe('alice'), /^\\\\\.\\pipe\\null-downloader-[0-9a-f]{16}$/);
  assert.equal(HO.ddTokenFile('C:\\Users\\a\\AppData\\Local\\Temp'), 'C:\\Users\\a\\AppData\\Local\\Temp\\null-downloader-u\\hand.token');
  assert.equal(DD.TOKEN_FILE, HO.DD_TOKEN);
});

test('a token is 64 hex characters or nothing', () => {
  const d = tmp();
  const f = path.join(d, 't');
  assert.equal(HO.readToken(f), '');
  fs.writeFileSync(f, 'xyz');
  assert.equal(HO.readToken(f), '');
  fs.writeFileSync(f, `${'a'.repeat(64)}\n`);
  assert.equal(HO.readToken(f), 'a'.repeat(64));
});

test('the pipe hand-off: the browser proves the downloader is the real one, then sends; a wrong or missing token gets nothing (a real named pipe on Windows)', async () => {
  const d = tmp();
  const got = [];
  const server = await DD.startServer(d, (msg) => {
    got.push(msg);
    return { ok: true, waiting: got.length };
  }, () => ['a.example', 'b.example'], { platform: 'win32', file: sockPath(d) });
  assert.ok(server);
  const tokenFile = path.join(d, DD.TOKEN_FILE);
  assert.match(fs.readFileSync(tokenFile, 'utf8'), /^[0-9a-f]{64}$/);

  const sent = await HO.sendLinks(sockPath(d), [{ url: 'https://example.com/a.zip', cookie: 'sid=1' }], { tokenFile });
  assert.deepEqual(sent, { ok: true, waiting: 1 });
  assert.equal(got[0].links[0].cookie, 'sid=1');
  assert.equal(got[0].quiet, true);

  const flags = await HO.askFlags(sockPath(d), { tokenFile });
  assert.deepEqual(flags.hosts, ['a.example', 'b.example']);

  const raw = (message) => new Promise((resolve) => {
    const c = require('node:net').createConnection(sockPath(d));
    let t = '';
    c.setEncoding('utf8');
    c.on('connect', () => c.write(`${JSON.stringify(message)}\n`));
    c.on('data', (x) => { t += x; });
    c.on('end', () => resolve(JSON.parse(t)));
  });
  assert.equal((await raw({ v: 1, from: 'Null Browser', links: [{ url: 'https://example.com/x' }] })).ok, false);
  assert.equal((await raw({ v: 1, from: 'Null Browser', token: 'b'.repeat(64), links: [{ url: 'https://example.com/x' }] })).ok, false);
  assert.equal((await raw({ v: 1, op: 'flags' })).ok, false);
  assert.equal((await raw({ v: 1, op: 'hello', nonce: 'zz' })).ok, false);
  assert.equal(got.length, 1);

  const none = await HO.sendLinks(sockPath(d), [{ url: 'https://example.com/b.zip' }], { tokenFile: path.join(d, 'missing') });
  assert.deepEqual(none, { ok: false, reason: 'not-running' });
  fs.writeFileSync(path.join(d, 'wrong'), 'c'.repeat(64));
  const wrong = await HO.sendLinks(sockPath(d), [{ url: 'https://example.com/b.zip', cookie: 'sid=secret' }], { tokenFile: path.join(d, 'wrong') });
  assert.deepEqual(wrong, { ok: false, reason: 'refused' });
  assert.equal(got.length, 1, 'a sign-in is never sent to a pipe that cannot prove the token');

  server.close();
  assert.equal(fs.existsSync(tokenFile), false);
});

test('the Linux socket hand-off is unchanged: no token, no proof', { skip: POSIX ? false : 'the Linux socket' }, async () => {
  const d = tmp();
  const server = await DD.startServer(d, () => ({ ok: true, waiting: 1 }), () => [], { platform: 'linux' });
  const r = await HO.sendLinks(DD.socketPath(d), [{ url: 'https://example.com/a.zip' }]);
  assert.deepEqual(r, { ok: true, waiting: 1 });
  assert.equal(fs.existsSync(path.join(d, DD.TOKEN_FILE)), false);
  server.close();
});
