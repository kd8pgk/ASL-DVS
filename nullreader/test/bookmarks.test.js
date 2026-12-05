const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const B = require('../src/bookmarks');

const HASH = 'a'.repeat(64);

function dir() {
  return fs.mkdtempSync(path.join(os.tmpdir(), 'nrbm-'));
}

test('a bookmark keeps the file name, a fingerprint and the place, never a folder path', () => {
  const r = B.add([], { hash: HASH, name: '/home/someone/Private/Diary.txt', size: 10, at: 5, pct: 50, label: 'Here' });
  assert.equal(r.entry.name, 'Diary.txt');
  assert.deepEqual(Object.keys(r.entry).sort(), ['at', 'hash', 'id', 'label', 'name', 'pct', 'size']);
  const file = path.join(dir(), 'null-reader', B.FILE);
  B.save(file, r.list);
  const text = fs.readFileSync(file, 'utf8');
  assert.equal(text.includes('/home/someone'), false);
  assert.equal(text.includes('Private'), false);
});

test('the file is written privately and read back the same', () => {
  const file = path.join(dir(), 'null-reader', B.FILE);
  let list = B.add([], { hash: HASH, name: 'a.txt', size: 1, at: 0, pct: 0, label: 'one' }).list;
  list = B.add(list, { hash: HASH, name: 'a.txt', size: 1, at: 9, pct: 90, label: 'two' }).list;
  B.save(file, list);
  if (process.platform !== 'win32') {
    assert.equal(fs.statSync(file).mode & 0o777, 0o600);
    assert.equal(fs.statSync(path.dirname(file)).mode & 0o777, 0o700);
  }
  assert.deepEqual(B.load(file), { list, pibrary: '', problem: '' });
  assert.deepEqual(fs.readdirSync(path.dirname(file)), [B.FILE]);
});

test('no file means no bookmarks and nothing is written by reading', () => {
  const d = dir();
  const file = path.join(d, 'null-reader', B.FILE);
  assert.deepEqual(B.load(file), { list: [], pibrary: '', problem: '' });
  assert.deepEqual(fs.readdirSync(d), []);
});

test('a damaged file is set aside, not thrown away', () => {
  const file = path.join(dir(), B.FILE);
  fs.writeFileSync(file, '{nope');
  const r = B.load(file);
  assert.deepEqual(r.list, []);
  assert.match(r.problem, /damaged/);
  assert.equal(fs.readFileSync(`${file}.damaged`, 'utf8'), '{nope');
});

test('entries read back are cleaned like new input', () => {
  const file = path.join(dir(), B.FILE);
  const good = { id: 'abcdefabcdef', hash: HASH, name: '../../etc/passwd', size: 3, at: 1, pct: 250, label: 'x\u0000y\nz' };
  fs.writeFileSync(file, JSON.stringify({ version: 1, bookmarks: [good, { id: 'bad', hash: HASH, at: 1, size: 1 }, { ...good }, { ...good, id: '123456123456', at: -1 }] }));
  const r = B.load(file);
  assert.equal(r.list.length, 1);
  assert.equal(r.list[0].name, 'passwd');
  assert.equal(r.list[0].pct, 100);
  assert.equal(r.list[0].label, 'x y z');
});

test('the same place twice is refused; rename and remove work', () => {
  let list = B.add([], { hash: HASH, name: 'a.txt', size: 1, at: 3, pct: 1 }).list;
  assert.match(B.add(list, { hash: HASH, name: 'a.txt', size: 1, at: 3, pct: 1 }).error, /already a bookmark here/);
  const id = list[0].id;
  list = B.rename(list, id, '  Chapter   two ');
  assert.equal(list[0].label, 'Chapter two');
  assert.deepEqual(B.remove(list, id), []);
});

test('the bookmarks file lives under the real config folder', () => {
  assert.equal(B.storePath('/home/u/.config'), path.join('/home/u/.config', 'null-reader', 'bookmarks.json'));
  assert.equal(B.hashOf(Buffer.from('abc')), 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
});
