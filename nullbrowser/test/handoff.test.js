const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const net = require('node:net');
const path = require('node:path');
const HO = require('../src/handoff');
const P = require('../src/policy');

const ok = (u) => P.allowPageUrl(u);

test('the menu offers Null Downloader only for web links that are not blocked', () => {
  assert.deepEqual(HO.ddPlan({ linkURL: 'https://a.example/f.iso' }, ok).map((i) => i.id), ['link-dd', 'link-dd-signin']);
  assert.deepEqual(HO.ddPlan({ linkURL: 'https://ads.example/x' }, ok, (h) => h === 'ads.example'), []);
  for (const u of ['javascript:alert(1)', 'file:///etc/passwd', 'data:text/plain,x', '', `https://a.example/${'x'.repeat(5000)}`]) assert.deepEqual(HO.ddPlan({ linkURL: u }, ok), [], u);
  assert.deepEqual(HO.ddPlan({ mediaType: 'image', srcURL: 'https://cdn.example/p.png' }, ok).map((i) => [i.id, i.url, i.host]), [['img-dd', 'https://cdn.example/p.png', 'cdn.example']], 'a picture is offered on its own, with no sign-in');
  assert.deepEqual(HO.ddPlan({ linkURL: 'https://a.example/page', mediaType: 'image', srcURL: 'https://cdn.example/p.png' }, ok).map((i) => i.id), ['link-dd', 'link-dd-signin', 'img-dd'], 'a picture in a link offers both');
  for (const u of ['blob:https://a.example/1', 'data:image/png;base64,AAAA', 'file:///tmp/p.png']) assert.deepEqual(HO.ddPlan({ mediaType: 'image', srcURL: u }, ok), [], u);
  assert.deepEqual(HO.ddPlan({ mediaType: 'image', srcURL: 'https://ads.example/p.png' }, ok, (h) => h === 'ads.example'), [], 'blocked hosts are left out');
  assert.deepEqual(HO.ddPlan({ mediaType: 'video', srcURL: 'https://a.example/v.mp4' }, ok), [], 'only pictures');
  assert.equal(HO.ddLabel({ id: 'img-dd', host: 'cdn.example' }), 'Send image to Null Downloader (cdn.example)');
  assert.equal(HO.ddLabel({ id: 'link-dd', host: 'a.example' }), 'Send link to Null Downloader (a.example)');
  assert.equal(HO.ddLabel({ id: 'link-dd-signin', host: 'a.example' }), 'Send link with a.example sign-in to Null Downloader');
});

test('the sign-in sent is the site\'s own cookies, one sane line, or nothing', () => {
  assert.equal(HO.cookieHeader([{ name: 'sid', value: 'abc' }, { name: 'theme', value: 'dark' }]), 'sid=abc; theme=dark');
  assert.equal(HO.cookieHeader([{ name: 'a;b', value: '1' }, { name: 'x', value: 'y\r\nEvil: 1' }, { name: 'ok', value: '1' }]), 'ok=1');
  assert.equal(HO.cookieHeader([{ name: 'big', value: 'x'.repeat(9000) }]), '');
  assert.equal(HO.cookieHeader(null), '');
  if (process.platform !== 'win32') {
    assert.equal(HO.ddSocket(1000), '/dev/shm/null-downloader-1000/hand.sock');
    assert.deepEqual(HO.ddSockets(1000), ['/dev/shm/null-downloader-1000/hand.sock', '/dev/shm/desktop-downloader-1000/hand.sock'], 'a Desktop Downloader 0.5 to 0.7 is still found');
  }
  assert.equal(HO.DD_SCHEME, 'nulldl');
});

test('links handed to Null Browser: its own scheme or plain web links, at most 8', () => {
  assert.deepEqual(HO.linksFromArgv(['.', '--no-sandbox', 'nullbrowser:https://a.example/x', 'nullbrowser://https://b.example/', 'nullbrowser:https%3A%2F%2Fc.example%2F', 'https://d.example/', 'file:///etc/passwd', 'nullbrowser:javascript:alert(1)', '--nb-fast-js']), ['https://a.example/x', 'https://b.example/', 'https://c.example/', 'https://d.example/']);
  assert.equal(HO.linksFromArgv(Array.from({ length: 20 }, (_, i) => `https://e.example/${i}`)).length, 8);
  assert.deepEqual(P.relaunchArgv(['--no-sandbox', '.', 'nullbrowser:https://a.example/', 'https://b.example/'], false), ['--no-sandbox', '.'], 'a restart does not offer the link again');
});

test('sending: one JSON line to the running downloader; a missing one is reported as not running', { skip: process.platform === 'win32' ? 'the hand-off is a Unix socket; Windows gets a named pipe with Null Downloader Win' : false }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'nb-hand-'));
  const file = path.join(dir, 'hand.sock');
  const got = [];
  const server = net.createServer((c) => {
    let b = '';
    c.setEncoding('utf8');
    c.on('data', (d) => {
      b += d;
      if (b.includes('\n')) {
        got.push(JSON.parse(b));
        c.end('{"ok":true,"waiting":1}\n');
      }
    });
  });
  await new Promise((r) => server.listen(file, r));
  assert.deepEqual(await HO.sendLinks(file, [{ url: 'https://a.example/f.iso', cookie: 'sid=1' }]), { ok: true, waiting: 1 });
  assert.deepEqual(got[0], { v: 1, from: 'Null Browser', quiet: true, links: [{ url: 'https://a.example/f.iso', cookie: 'sid=1' }] });
  server.close();
  assert.deepEqual(await HO.sendLinks(path.join(dir, 'none.sock'), [{ url: 'https://a.example/' }]), { ok: false, reason: 'not-running' });
  fs.rmSync(dir, { recursive: true, force: true });
});

test('flags: one JSON line asks for the disguised-file hosts; only clean host names come back; an old or missing downloader gives none', { skip: process.platform === 'win32' ? 'the hand-off is a Unix socket; Windows gets a named pipe with Null Downloader Win' : false }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'nb-flags-'));
  const file = path.join(dir, 'hand.sock');
  const got = [];
  let answer = '{"ok":true,"hosts":["evil.example","bad host","x.example/y",5,"ok-2.example"]}\n';
  const server = net.createServer((c) => {
    let b = '';
    c.setEncoding('utf8');
    c.on('data', (d) => {
      b += d;
      if (b.includes('\n')) {
        got.push(JSON.parse(b));
        c.end(answer);
      }
    });
  });
  await new Promise((r) => server.listen(file, r));
  assert.deepEqual(await HO.askFlags(file), { ok: true, hosts: ['evil.example', 'ok-2.example'] });
  assert.deepEqual(got[0], { v: 1, op: 'flags' });
  answer = '{"ok":false,"message":"not a hand-off message"}\n';
  assert.deepEqual(await HO.askFlags(file), { ok: false, hosts: [], reason: 'refused' });
  server.close();
  assert.deepEqual(await HO.askFlags(path.join(dir, 'none.sock')), { ok: false, hosts: [], reason: 'not-running' });
  fs.rmSync(dir, { recursive: true, force: true });
});
