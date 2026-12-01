const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const T = require('../src/text');

const book = fs.readFileSync(path.join(__dirname, 'fixtures', 'book.txt'), 'utf8');

test('a hard-wrapped book is joined back into paragraphs with headings, verse and a break kept', () => {
  const { blocks } = T.formatProse(book);
  assert.deepEqual(blocks.map((b) => b.t), ['p', 'h', 'h', 'p', 'p', 'v', 'hr', 'p']);
  assert.match(blocks[3].text, /^It was the kind of night .* set down his tea and listened\.$/);
  assert.equal(blocks[3].text.includes('\n'), false);
  assert.equal(blocks[5].lines.length, 4);
  assert.equal(blocks[5].lines[0].text, 'The sea is wide and the night is long,');
  assert.equal(blocks[5].lines[1].text, '  And the keeper keeps his light;');
});

test('every block points at its own place in the text, so a bookmark survives a change of view', () => {
  const text = T.normalize(book);
  for (const b of T.formatProse(book).blocks) {
    if (b.t === 'p') assert.equal(text.slice(b.at, b.at + 8), b.text.slice(0, 8));
  }
  for (const b of T.formatPlain(book).blocks) assert.equal(text.slice(b.at, b.at + b.text.length), b.text);
});

test('one paragraph per long line, without blank lines, gives one paragraph per line', () => {
  const long = (w) => `${w} `.repeat(40).trim();
  const { blocks } = T.formatProse(`${long('alpha')}\n${long('beta')}\n${long('gamma')}\n`);
  assert.deepEqual(blocks.map((b) => b.t), ['p', 'p', 'p']);
});

test('wrapped paragraphs with no blank line between them split at a short closing line', () => {
  const text = [
    'The first paragraph runs along for a while and wraps at about seventy',
    'characters, the way plain text books usually do in their files.',
    'It ends here.',
    'The second paragraph starts on the very next line and also wraps at',
    'about the same width before it comes to its own natural stop now.',
  ].join('\n');
  const { blocks } = T.formatProse(text);
  assert.equal(blocks.length, 2);
  assert.match(blocks[0].text, /It ends here\.$/);
});

test('first-line indents mark new paragraphs', () => {
  const text = [
    '  The first paragraph runs along for a while and wraps at about seventy',
    'characters, the way plain text books usually do in their files and it',
    'goes on a little further than that before stopping at the end of it',
    '  The second paragraph starts on the very next line and also wraps at',
    'about the same width before it comes to its own natural stop right now.',
  ].join('\n');
  const { blocks } = T.formatProse(text);
  assert.equal(blocks.length, 2);
});

test('a word split over two lines at a hyphen is joined with the hyphen kept', () => {
  assert.equal(T.joinLines([{ text: 'a well-' }, { text: 'known road' }]), 'a well-known road');
  assert.equal(T.joinLines([{ text: 'the well-' }, { text: 'Known road' }]), 'the well- Known road');
});

test('headings and rules are recognised, ordinary sentences are not', () => {
  for (const h of ['CHAPTER I', 'Chapter 12', 'I', 'Chapter XIV. The Return', 'PROLOGUE', 'IV.', 'THE STORM']) assert.equal(T.isHeading(h), true, h);
  for (const p of ['It was late.', 'A', 'Chapter and verse were quoted at length by everyone, all evening,', 'OK, fine.']) assert.equal(T.isHeading(p), false, p);
  for (const r of ['* * *', '-----', '~~~', '. . .']) assert.equal(T.isRule(r), true, r);
  assert.equal(T.isRule('**'), false);
});

test('text is read as UTF-8, UTF-16 with a mark, or Windows-1252', () => {
  assert.deepEqual(T.decode(Buffer.from('caf\u00e9', 'utf8')), { text: 'caf\u00e9', encoding: 'UTF-8' });
  assert.deepEqual(T.decode(Buffer.from([0xef, 0xbb, 0xbf, 0x41])), { text: 'A', encoding: 'UTF-8' });
  assert.deepEqual(T.decode(Buffer.concat([Buffer.from([0xff, 0xfe]), Buffer.from('Hi', 'utf16le')])), { text: 'Hi', encoding: 'UTF-16' });
  assert.deepEqual(T.decode(Buffer.from([0x63, 0x61, 0x66, 0xe9, 0x20, 0x93, 0x71, 0x94])), { text: 'caf\u00e9 \u201cq\u201d', encoding: 'Windows-1252' });
});

test('binary files are turned away; text with a UTF-16 mark is not', () => {
  assert.equal(T.looksBinary(Buffer.from('%PDF-1.7\n\u0000\u0001')), true);
  assert.equal(T.looksBinary(Buffer.from([0x7f, 0x45, 0x4c, 0x46, 2, 1, 1, 0])), true);
  assert.equal(T.looksBinary(Buffer.from('plain words\n')), false);
  assert.equal(T.looksBinary(Buffer.concat([Buffer.from([0xff, 0xfe]), Buffer.from('Hi', 'utf16le')])), false);
});

test('files are sorted into prose, Markdown and kept-as-is by their names', () => {
  assert.equal(T.kindOfName('book.txt'), 'prose');
  assert.equal(T.kindOfName('README'), 'prose');
  assert.equal(T.kindOfName('notes.MD'), 'markdown');
  assert.equal(T.kindOfName('server.log'), 'mono');
  assert.equal(T.kindOfName('data.csv'), 'mono');
  assert.equal(T.kindOfName('x.weird'), 'unknown');
});

test('line endings, tabs and control characters are tidied', () => {
  assert.equal(T.normalize('a\r\nb\rc\td\u0007'), 'a\nb\nc    d');
});
