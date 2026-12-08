const test = require('node:test');
const assert = require('node:assert/strict');
const RD = require('../src/reader');

test('Open in Null Reader is for the books and documents Null Reader reads', () => {
  for (const n of ['a.epub', 'A.PDF', 'notes.md', 'x.txt', 'b.fb2', 'c.odt', 'd.docx', 'e.rtf', 'f.mobi', 'g.azw3', 'h.cbz']) assert.equal(RD.canRead(n), true, n);
  for (const n of ['a.mp3', 'setup.exe', 'archive.zip', 'x.epub.exe', '', 'noext']) assert.equal(RD.canRead(n), false, n);
  assert.equal(RD.canRead(null), false);
});

test('the link carries the saved path percent-encoded in one piece', () => {
  assert.equal(RD.readerLink('/home/jim/My Books/a&b.epub'), 'nullreader:%2Fhome%2Fjim%2FMy%20Books%2Fa%26b.epub');
  assert.equal(RD.readerLink('C:\\Users\\jim\\b.pdf'), 'nullreader:C%3A%5CUsers%5Cjim%5Cb.pdf');
  assert.equal(RD.readerLink(''), 'nullreader:');
});
