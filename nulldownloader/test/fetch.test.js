const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');
const F = require('../src/fetch');
const S = require('../src/slow');
const { nodeOpen, listen } = require('./nodeopen');

const BODY = crypto.randomBytes(300 * 1024);
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-fetch-'));
let n = 0;

function job(url, extra = {}) {
  n += 1;
  return { url, file: path.join(tmp, `${n}.part`), got: 0, total: 0, validator: '', ...extra };
}

function run(j, deps = {}) {
  return F.fetchToFile(j, { open: nodeOpen, backoffMs: () => 20, slowRetryMs: 50, ...deps }).promise;
}

function serveRange(req, res, body, etag = '"v1"') {
  const m = /^bytes=(\d+)-(\d*)$/.exec(req.headers.range || '');
  const ifRange = req.headers['if-range'];
  if (m && (!ifRange || ifRange === etag)) {
    const start = Number(m[1]);
    const end = m[2] ? Math.min(Number(m[2]), body.length - 1) : body.length - 1;
    if (start >= body.length) {
      res.writeHead(416, { 'content-range': `bytes */${body.length}` });
      return res.end();
    }
    res.writeHead(206, { 'content-range': `bytes ${start}-${end}/${body.length}`, 'content-length': end - start + 1, etag });
    return res.end(body.subarray(start, end + 1));
  }
  res.writeHead(200, { 'content-length': body.length, etag, 'content-disposition': 'attachment; filename="../../evil name.bin"' });
  res.end(body);
}

test('a plain file arrives whole, with its name and validator', async () => {
  const server = http.createServer((req, res) => serveRange(req, res, BODY));
  const base = await listen(server);
  const j = job(`${base}/f.bin`);
  const r = await run(j);
  server.close();
  assert.equal(r.ok, true);
  assert.deepEqual(fs.readFileSync(j.file), BODY);
  assert.equal(j.total, BODY.length);
  assert.equal(j.validator, '"v1"');
  assert.equal(j.serverName, '../../evil name.bin');
});

test('a dropped line resumes with Range and If-Range, not from the start', async () => {
  const seen = [];
  let first = true;
  const server = http.createServer((req, res) => {
    seen.push(req.headers.range || '');
    if (first) {
      first = false;
      res.writeHead(200, { 'content-length': BODY.length, etag: '"v1"' });
      res.write(BODY.subarray(0, 100 * 1024));
      setTimeout(() => res.socket.destroy(), 50);
      return;
    }
    assert.equal(req.headers['if-range'], '"v1"');
    serveRange(req, res, BODY);
  });
  const base = await listen(server);
  const j = job(`${base}/f.bin`);
  const r = await run(j);
  server.close();
  assert.equal(r.ok, true);
  assert.deepEqual(fs.readFileSync(j.file), BODY);
  assert.equal(seen[0], '');
  assert.match(seen[1], /^bytes=\d+-$/);
  assert.ok(Number(/=(\d+)/.exec(seen[1])[1]) > 0);
});

test('a changed file (new ETag) starts over instead of mixing versions', async () => {
  const NEW = crypto.randomBytes(200 * 1024);
  const server = http.createServer((req, res) => serveRange(req, res, NEW, '"v2"'));
  const base = await listen(server);
  const j = job(`${base}/f.bin`, { got: 0 });
  fs.writeFileSync(j.file, BODY.subarray(0, 50000));
  j.got = 50000;
  j.validator = '"v1"';
  const r = await run(j);
  server.close();
  assert.equal(r.ok, true);
  assert.deepEqual(fs.readFileSync(j.file), NEW);
});

test('a 206 from the wrong place is not trusted', async () => {
  let wrong = true;
  const server = http.createServer((req, res) => {
    if (wrong && req.headers.range) {
      wrong = false;
      res.writeHead(206, { 'content-range': `bytes 0-9/${BODY.length}`, 'content-length': 10 });
      return res.end(BODY.subarray(0, 10));
    }
    serveRange(req, res, BODY);
  });
  const base = await listen(server);
  const j = job(`${base}/f.bin`);
  fs.writeFileSync(j.file, BODY.subarray(0, 1000));
  j.got = 1000;
  j.validator = '"v1"';
  const r = await run(j);
  server.close();
  assert.equal(r.ok, true);
  assert.deepEqual(fs.readFileSync(j.file), BODY);
});

test('on a slow line the file comes in pieces, each a small range', async () => {
  const ranges = [];
  const server = http.createServer((req, res) => {
    ranges.push(req.headers.range || '');
    serveRange(req, res, BODY);
  });
  const base = await listen(server);
  const j = job(`${base}/f.bin`);
  const r = await run(j, { slow: () => true, pieceBytes: 100 * 1024 });
  server.close();
  assert.equal(r.ok, true);
  assert.deepEqual(fs.readFileSync(j.file), BODY);
  assert.deepEqual(ranges, ['bytes=0-102399', 'bytes=102400-204799', 'bytes=204800-307199']);
});

test('a server without ranges still works on a slow line (whole file)', async () => {
  const server = http.createServer((req, res) => {
    res.writeHead(200, { 'content-length': BODY.length });
    res.end(BODY);
  });
  const base = await listen(server);
  const j = job(`${base}/f.bin`);
  const r = await run(j, { slow: () => true, pieceBytes: 100 * 1024 });
  server.close();
  assert.equal(r.ok, true);
  assert.deepEqual(fs.readFileSync(j.file), BODY);
});

test('busy and broken answers are retried; refusals and sign-ins are not', async () => {
  let calls = 0;
  const server = http.createServer((req, res) => {
    if (req.url === '/busy') {
      calls += 1;
      if (calls < 3) {
        res.writeHead(503);
        return res.end();
      }
      return serveRange(req, res, BODY);
    }
    if (req.url === '/gone') {
      res.writeHead(404);
      return res.end();
    }
    res.writeHead(401);
    res.end();
  });
  const base = await listen(server);
  const busy = job(`${base}/busy`);
  assert.equal((await run(busy)).ok, true);
  assert.equal(calls, 3);
  const gone = await run(job(`${base}/gone`));
  assert.equal(gone.ok, false);
  assert.match(gone.reason, /404/);
  const login = await run(job(`${base}/login`));
  assert.equal(login.login, true);
  server.close();
});

test('a stalled line is dropped and picked up again', async () => {
  let first = true;
  const server = http.createServer((req, res) => {
    if (first) {
      first = false;
      res.writeHead(200, { 'content-length': BODY.length, etag: '"v1"' });
      res.write(BODY.subarray(0, 64 * 1024));
      return;
    }
    serveRange(req, res, BODY);
  });
  const base = await listen(server);
  const j = job(`${base}/f.bin`);
  const r = await run(j, { stallMs: 300 });
  server.closeAllConnections();
  server.close();
  assert.equal(r.ok, true);
  assert.deepEqual(fs.readFileSync(j.file), BODY);
});

test('redirects: followed up to five, never from https to http or out of the web', async () => {
  assert.equal(F.redirectProblem('https://a.example/x', 'http://b.example/y'), 'the redirect drops https');
  assert.equal(F.redirectProblem('https://a.example/x', 'file:///etc/passwd'), 'the redirect leaves the web');
  assert.equal(F.redirectProblem('https://a.example/x', 'https://u:p@b.example/'), 'the redirect carries a password');
  assert.equal(F.redirectProblem('http://a.example/x', 'https://b.example/y'), '');
  assert.equal(F.redirectProblem('https://a.example/x', '/y'), '');
  const server = http.createServer((req, res) => {
    const k = Number(req.url.slice(1)) || 0;
    if (req.url === '/loop' || k < 3) {
      res.writeHead(302, { location: req.url === '/loop' ? '/loop' : `/${k + 1}` });
      return res.end();
    }
    serveRange(req, res, BODY);
  });
  const base = await listen(server);
  const ok = job(`${base}/0`);
  assert.equal((await run(ok)).ok, true);
  assert.equal(ok.finalUrl, `${base}/3`);
  const loop = await run(job(`${base}/loop`));
  assert.equal(loop.ok, false);
  assert.match(loop.reason, /too many redirects/);
  server.close();
});

test('no room in the RAM folder: refused before the first byte is written', async () => {
  const server = http.createServer((req, res) => serveRange(req, res, BODY));
  const base = await listen(server);
  const j = job(`${base}/f.bin`);
  const r = await run(j, { room: () => false });
  server.close();
  assert.equal(r.ok, false);
  assert.equal(r.room, true);
  assert.equal(fs.statSync(j.file).size, 0);
});

test('stopping keeps what arrived, so a later run resumes it', async () => {
  const server = http.createServer((req, res) => {
    if (!req.headers.range) {
      res.writeHead(200, { 'content-length': BODY.length, etag: '"v1"' });
      res.write(BODY.subarray(0, 80 * 1024));
      return;
    }
    serveRange(req, res, BODY);
  });
  const base = await listen(server);
  const j = job(`${base}/f.bin`);
  const h = F.fetchToFile(j, { open: nodeOpen });
  await new Promise((r) => setTimeout(r, 300));
  h.abort();
  const r1 = await h.promise;
  assert.equal(r1.aborted, true);
  assert.equal(j.got, 80 * 1024);
  const r2 = await run(j);
  server.closeAllConnections();
  server.close();
  assert.equal(r2.ok, true);
  assert.deepEqual(fs.readFileSync(j.file), BODY);
});

test('the meter hears every transfer, so Auto can switch to slow pieces', async () => {
  const meter = S.createMeter();
  const server = http.createServer((req, res) => {
    setTimeout(() => serveRange(req, res, BODY), 3200);
  });
  const base = await listen(server);
  const r = await run(job(`${base}/f.bin`), { meter });
  server.close();
  assert.equal(r.ok, true);
  assert.equal(meter.isSlow(), true);
});

test.after(() => fs.rmSync(tmp, { recursive: true, force: true }));

test('a pasted sign-in goes only to the link\'s own site, never across a redirect', async () => {
  const seen = [];
  const other = http.createServer((req, res) => {
    seen.push({ where: 'other', cookie: req.headers.cookie || '', auth: req.headers.authorization || '' });
    serveRange(req, res, BODY);
  });
  const otherBase = await listen(other);
  const server = http.createServer((req, res) => {
    seen.push({ where: req.url, cookie: req.headers.cookie || '', auth: req.headers.authorization || '' });
    if (req.headers.cookie !== 'sid=ok') {
      res.writeHead(401);
      return res.end();
    }
    if (req.url === '/same') {
      res.writeHead(302, { location: '/file' });
      return res.end();
    }
    if (req.url === '/away') {
      res.writeHead(302, { location: `${otherBase}/cdn/file` });
      return res.end();
    }
    return serveRange(req, res, BODY);
  });
  const base = await listen(server);
  const secret = () => ({ name: 'Cookie', value: 'sid=ok' });
  const none = await run(job(`${base}/file`));
  assert.equal(none.login, true);
  assert.equal(none.refused, false);
  assert.equal((await run(job(`${base}/same`), { secret })).ok, true);
  assert.deepEqual(seen.slice(-2).map((s) => [s.where, s.cookie]), [['/same', 'sid=ok'], ['/file', 'sid=ok']], 'kept on the same site');
  assert.equal((await run(job(`${base}/away`), { secret })).ok, true);
  const last = seen[seen.length - 1];
  assert.deepEqual(last, { where: 'other', cookie: '', auth: '' }, 'dropped when the redirect leaves the site');
  const wrong = await run(job(`${base}/file`), { secret: () => ({ name: 'Cookie', value: 'sid=bad' }) });
  assert.equal(wrong.login, true);
  assert.equal(wrong.refused, true);
  assert.match(wrong.reason, /refused the sign-in/);
  server.close();
  other.close();
});
