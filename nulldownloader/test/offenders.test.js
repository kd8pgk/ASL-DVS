const test = require('node:test');
const assert = require('node:assert/strict');
const O = require('../src/offenders');

test('only a held file named as or like another kind counts as disguised', () => {
  const o = O.createOffenders();
  assert.equal(o.disguised('held', 'it is named like a PDF but it is a program'), true);
  assert.equal(o.disguised('held', 'it is named as a .pdf file but it is a program'), true);
  assert.equal(o.disguised('held', 'SHA-256 does not match'), false);
  assert.equal(o.disguised('clean', 'it is named like a PDF'), false);
});

test('two disguised files from one host in two minutes flag it once, and the host is given once', () => {
  const o = O.createOffenders();
  assert.equal(o.note('a.example', 0), false);
  assert.equal(o.note('b.example', 10), false);
  assert.equal(o.note('a.example', 1000), true);
  assert.match(o.announcement(), /a\.example sent disguised files repeatedly/);
  assert.equal(o.announcement(), '');
  assert.deepEqual(o.take(), ['a.example']);
  assert.deepEqual(o.take(), []);
});

test('files more than two minutes apart do not add up, and an empty host is ignored', () => {
  const o = O.createOffenders();
  o.note('a.example', 0);
  assert.equal(o.note('a.example', O.WINDOW_MS + 1), false);
  assert.equal(o.note('', 5), false);
  o.note('c.example', 0);
  o.note('c.example', 1);
  o.reset();
  assert.deepEqual(o.take(), []);
});
