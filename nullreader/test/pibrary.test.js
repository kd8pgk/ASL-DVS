const test = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const PB = require('../src/pibrary');

function fakePibrary(opts = {}) {
  const seen = [];
  const positions = {};
  const book = Buffer.from('CHAPTER I\n\nA short book.\n');
  const items = {
    book: [
      { id: 'MDpTY2kvYS50eHQ', rel: 'Sci/a.txt', name: 'a.txt', size: book.length },
      { id: 'MDpiLmVwdWI', rel: 'b.epub', name: 'b.epub', size: 10 },
      { id: 'bad id!', rel: 'x.txt', name: 'x.txt', size: 1 },
    ],
    pdf: [{ id: 'MDpjLnBkZg', rel: 'c.pdf', name: 'c.pdf', size: 5 }],
  };
  const server = http.createServer((req, res) => {
    let body = '';
    req.on('data', (c) => {
      body += c;
    });
    req.on('end', () => {
      seen.push({ method: req.method, url: req.url, cookie: req.headers.cookie || '', xrw: req.headers['x-requested-with'] || '', body });
      const send = (code, obj, headers = {}) => {
        res.writeHead(code, { 'Content-Type': 'application/json', Server: opts.server || 'pibrary/0.18.0 Python/3.13', ...headers });
        res.end(JSON.stringify(obj));
      };
      const authed = req.headers.cookie === 'pibrary_session=abc';
      const u = new URL(req.url, 'http://x');
      if (u.pathname === '/api/health') return send(200, { ok: true });
      if (u.pathname === '/api/login') {
        if (JSON.parse(body).password !== 'pw') return send(401, { ok: false, error: 'Invalid password' });
        return send(200, { ok: true }, { 'Set-Cookie': 'pibrary_session=abc; HttpOnly; Path=/; SameSite=Strict' });
      }
      if (!authed) return send(401, { error: 'Login required', message: 'Login required' });
      if (u.pathname === '/api/lib/list') return send(200, { items: items[u.searchParams.get('type')] || [], truncated: false, offline: false });
      if (u.pathname === '/api/lib/file') {
        res.writeHead(200, { 'Content-Type': 'text/plain', 'Content-Length': book.length });
        return res.end(book);
      }
      if (u.pathname === '/api/positions' && req.method === 'GET') {
        if (opts.noPositions) return send(200, { available: false, reason: 'Positions stay in each browser while the library is on the SD card.' });
        return send(200, { available: true, positions });
      }
      if (u.pathname === '/api/positions' && req.method === 'POST') {
        if (opts.noPositions) return send(200, { ok: false, available: false, reason: 'SD card' });
        Object.assign(positions, JSON.parse(body).positions);
        return send(200, { ok: true, available: true, accepted: 1 });
      }
      return send(404, { error: 'Not found' });
    });
  });
  const stop = () => {
    server.closeAllConnections();
    server.close();
  };
  return new Promise((r) => server.listen(0, '127.0.0.1', () => r({ server: { close: stop }, seen, positions, book, url: `127.0.0.1:${server.address().port}` })));
}

test('only addresses on your own network are accepted, and port 9000 is assumed', () => {
  assert.deepEqual(PB.normalizeAddress('192.168.1.20'), { origin: 'http://192.168.1.20:9000' });
  assert.deepEqual(PB.normalizeAddress('http://10.0.0.5:9100/whatever'), { origin: 'http://10.0.0.5:9100' });
  assert.deepEqual(PB.normalizeAddress('node.local'), { origin: 'http://node.local:9000' });
  assert.deepEqual(PB.normalizeAddress('pi02w'), { origin: 'http://pi02w:9000' });
  assert.deepEqual(PB.normalizeAddress('44.31.2.3:9000'), { origin: 'http://44.31.2.3:9000' });
  assert.deepEqual(PB.normalizeAddress('[fd00::5]:9000'), { origin: 'http://[fd00::5]:9000' });
  for (const bad of ['example.com', '8.8.8.8', 'ftp://192.168.1.2', 'http://u:p@192.168.1.2', '', 'http://[2001:db8::1]']) assert.ok(PB.normalizeAddress(bad).error, bad);
});

test('places are stored in the units Pibrary accepts', () => {
  assert.deepEqual(PB.posScale(500, 1000), { t: 500, d: 1000 });
  const big = PB.posScale(15000000, 30000000);
  assert.ok(big.d <= 9999999 && big.t <= big.d);
  assert.equal(PB.posToAt({ t: big.t, d: big.d }, 30000000), 15000000);
  assert.equal(PB.posToAt({ del: true, t: 1, d: 2 }, 10), -1);
  assert.equal(PB.posKey({ rel: 'Sci/a.txt', size: 9 }), 'book:Sci/a.txt:9');
});

test('a server that is not Pibrary never gets the password', async () => {
  const f = await fakePibrary({ server: 'nginx' });
  const c = PB.createClient();
  const r = await c.connect(f.url, 'pw');
  assert.match(r.error, /not a Pibrary/);
  assert.equal(f.seen.some((s) => s.url === '/api/login'), false);
  f.server.close();
});

test('connect, list the shelf, fetch a book and keep the place on Pibrary', async () => {
  const f = await fakePibrary();
  const c = PB.createClient();
  assert.equal((await c.connect(f.url, 'nope')).error, 'wrong password');
  const r = await c.connect(f.url, 'pw');
  assert.equal(r.origin, `http://${f.url}`);
  const login = f.seen.find((s) => s.url === '/api/login' && s.body.includes('"pw"'));
  assert.equal(login.xrw, 'XMLHttpRequest');
  const shelf = await c.shelf();
  assert.deepEqual(shelf.items.map((i) => [i.kind, i.name, i.text]), [['book', 'a.txt', true], ['book', 'b.epub', true], ['pdf', 'c.pdf', true]]);
  assert.ok(f.seen.filter((s) => s.url.startsWith('/api/lib/')).every((s) => s.cookie === 'pibrary_session=abc'));
  const item = shelf.items[0];
  const got = await c.fetchBook(item, 1024);
  assert.deepEqual(got.buf, f.book);
  assert.match(f.seen.find((s) => s.url.startsWith('/api/lib/file')).url, /type=book&id=MDpTY2kvYS50eHQ&download=1/);
  assert.equal(c.placeOf(item, 100), -1);
  assert.deepEqual(await c.savePlace(item, 40, 100), { ok: true });
  const saved = f.positions[`book:Sci/a.txt:${f.book.length}`];
  assert.equal(saved.t, 40);
  assert.equal(saved.d, 100);
  assert.equal(saved.rel, 'Sci/a.txt');
  const again = PB.createClient();
  await again.connect(f.url, 'pw');
  const s2 = await again.shelf();
  assert.equal(s2.items[0].pct, 40);
  assert.equal(again.placeOf(s2.items[0], 200), 80);
  const tooBig = await c.fetchBook(item, 5);
  assert.match(tooBig.error, /too large/);
  f.server.close();
});

test('a Pibrary that keeps no places says why, and nothing is posted', async () => {
  const f = await fakePibrary({ noPositions: true });
  const c = PB.createClient();
  await c.connect(f.url, 'pw');
  const shelf = await c.shelf();
  assert.match(shelf.posNote, /SD card/);
  assert.deepEqual(await c.savePlace(shelf.items[0], 1, 10), { skipped: true });
  assert.equal(f.seen.some((s) => s.method === 'POST' && s.url === '/api/positions'), false);
  f.server.close();
});

test('an ended login asks to connect again; nothing answering is reported plainly', async () => {
  const f = await fakePibrary();
  const c = PB.createClient();
  await c.connect(f.url, 'pw');
  await c.shelf();
  const cut = PB.createClient();
  await cut.connect(f.url, 'nope');
  const port = Number(f.url.split(':')[1]);
  f.server.close();
  await new Promise((r) => setTimeout(r, 50));
  const r = await PB.createClient().connect(`127.0.0.1:${port}`, 'pw');
  assert.match(r.error, /nothing is answering/);
});

test('shelf items are checked like any input', () => {
  assert.equal(PB.cleanItem({ id: 'a/b', rel: 'x', name: 'x', size: 1 }, 'book'), null);
  assert.equal(PB.cleanItem({ id: 'ab', rel: '', name: 'x', size: 1 }, 'book'), null);
  assert.equal(PB.cleanItem({ id: 'ab', rel: 'x', name: 'x', size: -1 }, 'book'), null);
  assert.equal(PB.cleanItem({ id: 'ab', rel: 'a\u0000b.md', name: 'b.md', size: 1 }, 'book').rel, 'ab.md');
  assert.equal(PB.cleanItem({ id: 'ab', rel: 'x.pdf', name: 'x.pdf', size: 1 }, 'pdf').text, true);
  assert.equal(PB.cleanItem({ id: 'ab', rel: 'x.exe', name: 'x.exe', size: 1 }, 'book').text, false);
  assert.equal(PB.posKey({ kind: 'pdf', rel: 'm.pdf', size: 3 }), 'book:@pdf/m.pdf:3');
  assert.equal(PB.cookieFrom({ 'set-cookie': ['__Host-pibrary_session=zz; Secure; Path=/'] }), '__Host-pibrary_session=zz');
});

test('requests never leave the connected Pibrary', async () => {
  await assert.rejects(PB.request('http://127.0.0.1:1', 'GET', 'http://192.168.1.9/x'), /wrong origin/);
  await assert.rejects(PB.request('http://127.0.0.1:1', 'GET', '//192.168.1.9/x'), /wrong origin/);
});
