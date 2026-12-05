const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const ST = require('../src/store');

function tmp() {
  return fs.mkdtempSync(path.join(os.tmpdir(), 'dd-store-'));
}

const SHA = 'a'.repeat(64);

function item(extra = {}) {
  return { id: 1, url: 'https://ex.com/a.iso', host: 'ex.com', name: 'a.iso', state: 'waiting', reason: '', got: 0, total: 0, validator: '', verdict: '', label: '', sha: '', saved: '', stage: 'ram', ...extra };
}

test('save and load round trip, private and atomic', () => {
  const dir = tmp();
  ST.save(dir, { items: [item({ got: 10, total: 99, validator: '"v1"' }), item({ id: 2, state: 'ready', sha: SHA, verdict: 'clean', label: 'PDF' })], seq: 7, stopped: true, mode: 'on', dest: '/home/a/Dl' });
  assert.deepEqual(fs.readdirSync(dir), [ST.FILE], 'no temporary file left');
  if (process.platform !== 'win32') assert.equal(fs.statSync(path.join(dir, ST.FILE)).mode & 0o777, 0o600);
  const { data, problem } = ST.load(dir);
  assert.equal(problem, '');
  assert.equal(data.seq, 7);
  assert.equal(data.stopped, true);
  assert.equal(data.mode, 'on');
  assert.equal(data.dest, '/home/a/Dl');
  assert.equal(data.items.length, 2);
  assert.equal(data.items[0].got, 10);
  assert.equal(data.items[0].validator, '"v1"');
  assert.equal(data.items[1].state, 'ready');
  fs.rmSync(dir, { recursive: true, force: true });
});

test('live-only and secret fields are never written', () => {
  const dir = tmp();
  ST.save(dir, { items: [item({ rate: 500, retrying: { at: 1 }, file: '/dev/shm/x', cookie: 'sid=1', authorization: 'Bearer x', headers: { Cookie: 'x' } })], seq: 1, mode: 'auto' });
  const raw = fs.readFileSync(path.join(dir, ST.FILE), 'utf8');
  for (const word of ['rate', 'retrying', 'file', 'cookie', 'Cookie', 'authorization', 'Bearer', 'headers']) assert.equal(raw.includes(word), false, word);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('what is read back is cleaned: bad links, unknown states and odd numbers dropped', () => {
  const s = ST.cleanState({
    format: 1,
    seq: 'x',
    mode: 'turbo',
    dest: 'relative/path',
    items: [
      item({ state: 'fetching', got: 5 }),
      item({ id: 2, state: 'checking' }),
      item({ id: 3, url: 'file:///etc/passwd' }),
      item({ id: 4, state: 'exploded' }),
      item({ id: 5, got: -4, total: 1.5, name: '../../.bashrc' }),
      item({ id: 5 }),
      item({ id: 6, state: 'ready', sha: 'nothex' }),
      item({ id: 7, state: 'released', saved: 'not/absolute' }),
      'junk',
    ],
  });
  assert.deepEqual(s.items.map((i) => [i.id, i.state]), [[1, 'waiting'], [2, 'waiting'], [5, 'waiting'], [6, 'waiting'], [7, 'released']]);
  assert.equal(s.items[2].got, 0);
  assert.equal(s.items[2].total, 0);
  assert.equal(s.items[2].name, 'bashrc');
  assert.equal(s.items[4].saved, '');
  assert.equal(s.mode, 'off');
  assert.equal(s.dest, '');
  assert.equal(s.seq, 7);
  assert.equal(ST.cleanState({ format: 2, items: [] }), null);
});

test('a damaged file is set aside and the app starts empty', () => {
  const dir = tmp();
  fs.writeFileSync(path.join(dir, ST.FILE), '{"format":1,"items":[');
  const { data, problem } = ST.load(dir);
  assert.equal(data, null);
  assert.match(problem, /damaged/);
  assert.equal(fs.existsSync(path.join(dir, ST.FILE)), false);
  assert.equal(fs.readdirSync(dir).filter((n) => n.startsWith(`${ST.FILE}.bad-`)).length, 1);
  assert.deepEqual(ST.load(tmp()), { data: null, problem: '' });
  fs.rmSync(dir, { recursive: true, force: true });
});

test('reconcile: what the RAM folder lost starts again; what survived resumes', () => {
  const dir = tmp();
  const where = { part: (i) => path.join(dir, `${i.id}.part`), held: (i) => path.join(dir, `${i.id}.bin`) };
  fs.writeFileSync(path.join(dir, '1.part'), Buffer.alloc(300));
  fs.writeFileSync(path.join(dir, '4.bin'), Buffer.alloc(50));
  fs.writeFileSync(path.join(dir, '5.bin'), Buffer.alloc(80));
  const items = [
    item({ id: 1, got: 200, validator: '"v"' }),
    item({ id: 2, got: 500, validator: '"v"', state: 'paused' }),
    item({ id: 3, state: 'ready', sha: SHA, verdict: 'clean', got: 9, total: 9 }),
    item({ id: 4, state: 'ready', sha: SHA, verdict: 'clean', got: 50, total: 50 }),
    item({ id: 5, got: 0 }),
    item({ id: 6, state: 'released', saved: '/x' }),
  ];
  const lost = ST.reconcile(items, where);
  assert.deepEqual(lost.map((i) => i.id), [2, 3]);
  assert.equal(items[0].got, 300, 'the bytes on disk are what was written');
  assert.equal(items[1].got, 0);
  assert.equal(items[1].validator, '');
  assert.equal(items[1].state, 'paused', 'a paused file stays paused');
  assert.equal(items[2].state, 'waiting', 'a checked file that is gone downloads again');
  assert.equal(items[2].sha, '');
  assert.equal(items[3].state, 'ready', 'a checked file that survived stays ready');
  assert.equal(items[4].got, 80, 'a file caught mid-check goes back to being a finished download');
  assert.equal(fs.existsSync(path.join(dir, '5.part')), true);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('orphans: files no item points at are removed', () => {
  const dir = tmp();
  for (const n of ['1.part', '2.bin', '9.part', 'junk', '3.bin']) fs.writeFileSync(path.join(dir, n), 'x');
  const removed = ST.orphans([dir, path.join(dir, 'missing')], [{ id: 1 }, { id: 2 }]);
  assert.equal(removed, 3);
  assert.deepEqual(fs.readdirSync(dir).sort(), ['1.part', '2.bin']);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('a page and its file list survive a restart, cleaned', () => {
  const page = { files: [{ href: 'https://ex.com/a.iso', name: '../a.iso', host: 'x', ext: 'ISO', media: 'yes' }, { href: 'javascript:alert(1)' }, { href: 'https://ex.com/a.iso' }, 'junk'], others: 3, total: 9 };
  const s = ST.cleanState({ format: 1, items: [item({ state: 'page', page }), item({ id: 2, state: 'page', page: 'nope' }), item({ id: 3, asFile: 'true' })] });
  assert.equal(s.items.length, 2);
  assert.deepEqual(s.items[0].page, { files: [{ href: 'https://ex.com/a.iso', name: 'a.iso', host: 'ex.com', ext: 'iso', media: false }], feeds: [], others: 3, total: 9 });
  assert.equal(s.items[1].asFile, false);
  assert.equal(s.items[1].page, null);
});
