const test = require('node:test');
const assert = require('node:assert/strict');
const MD = require('../src/markdown');

const plain = (runs) => runs.map((r) => r.text).join('');

test('blocks: headings, paragraphs, lists, quotes, code, rules and tables', () => {
  const src = [
    '# Title', '', 'Setext', '======', '', 'One line', 'wrapped.', '', '- a', '- b', '  - nested', '1. first', '- [x] done',
    '', '> quoted', '> on', '', '```', 'code <b>', '```', '', '***', '', '| a | b |', '|---|---|', '| 1 | 2 |', '',
    '    indented code',
  ].join('\n');
  const { blocks } = MD.formatMarkdown(src);
  assert.deepEqual(blocks.map((b) => b.t), ['h', 'h', 'p', 'li', 'li', 'li', 'li', 'li', 'q', 'pre', 'hr', 'row', 'row', 'pre']);
  assert.equal(blocks[1].level, 1);
  assert.equal(plain(blocks[2].runs), 'One line wrapped.');
  assert.equal(blocks[5].depth, 1);
  assert.equal(blocks[6].mark, '1.');
  assert.equal(blocks[7].mark, '\u2611');
  assert.equal(plain(blocks[8].runs), 'quoted on');
  assert.equal(blocks[9].text, 'code <b>');
  assert.equal(blocks[13].text, 'indented code');
});

test('inline styles become runs of plain text, never markup', () => {
  const runs = MD.inline('a **bold** and *it* `x<y` [link](https://e.org) ![pic](p.png) <b>tag</b> snake_case_name \\*no\\*');
  assert.equal(plain(runs), 'a bold and it x<y link [picture: pic] tag snake_case_name *no*');
  assert.ok(runs.some((r) => r.b && r.text === 'bold'));
  assert.ok(runs.some((r) => r.i && r.text === 'it'));
  assert.ok(runs.some((r) => r.code && r.text === 'x<y'));
  assert.ok(runs.some((r) => r.link === 'https://e.org' && r.text === 'link'));
  assert.equal(runs.some((r) => r.i && r.text.includes('case')), false);
});

test('a raw HTML script tag is dropped as a tag and its text shown as text', () => {
  const { blocks } = MD.formatMarkdown('<script>alert(1)</script>');
  assert.equal(plain(blocks[0].runs), 'alert(1)');
});

test('blocks keep their place in the source text', () => {
  const src = 'intro\n\n## Two\n\nbody';
  const { blocks } = MD.formatMarkdown(src);
  assert.deepEqual(blocks.map((b) => b.at), [0, 7, 15]);
});
