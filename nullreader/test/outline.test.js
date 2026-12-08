const test = require('node:test');
const assert = require('node:assert');
const O = require('../ui/outline');

test('contents keeps headings in order, clamps level, drops empty ones', () => {
  const c = O.contents([
    { at: 0, level: 1, text: '  Chapter   One ' },
    { at: 50, level: 9, text: 'Deep' },
    { at: 60, level: 2, text: '   ' },
    { at: -1, level: 1, text: 'Bad' },
    { at: NaN, level: 1, text: 'Bad' },
    { at: 90, text: 'No level' },
  ]);
  assert.deepStrictEqual(c.map((x) => [x.at, x.level, x.text]), [[0, 1, 'Chapter One'], [50, 4, 'Deep'], [90, 1, 'No level']]);
});

test('search is case-insensitive, gives snippets and every match', () => {
  const r = O.search([{ at: 0, text: 'The Cat sat.' }, { at: 20, text: 'no match' }, { at: 40, text: 'cat and CAT' }], 'cat');
  assert.deepStrictEqual(r.hits.map((h) => h.at), [0, 40, 40]);
  assert.strictEqual(r.hits[0].text, 'The Cat sat.');
  assert.strictEqual(r.more, false);
});

test('search ignores a query under two characters and caps the hits', () => {
  assert.strictEqual(O.search([{ at: 0, text: 'aaa' }], 'a').hits.length, 0);
  const many = O.search([{ at: 0, text: 'ab '.repeat(500) }], 'ab');
  assert.strictEqual(many.hits.length, O.MAX_HITS);
  assert.strictEqual(many.more, true);
});

test('long text is cut around the match', () => {
  const t = `${'x'.repeat(200)} needle ${'y'.repeat(200)}`;
  const h = O.search([{ at: 0, text: t }], 'needle').hits[0];
  assert.ok(h.text.startsWith('…') && h.text.endsWith('…') && h.text.includes('needle') && h.text.length < 130);
});
