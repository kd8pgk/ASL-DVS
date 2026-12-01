const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const G = require('../src/gutenberg');
const LV = require('../src/librivox');
const SI = require('../src/sites');
const ST = require('../src/store');

const rdf = fs.readFileSync(path.join(__dirname, 'fixtures', 'gutenberg-1342.rdf'), 'utf8');
const lvJson = fs.readFileSync(path.join(__dirname, 'fixtures', 'librivox-52.json'), 'utf8');

test('links: book pages of the two libraries are recognised, files and other pages are not', () => {
  assert.deepEqual(SI.match('https://www.gutenberg.org/ebooks/1342'), { site: 'gutenberg', id: 1342, lookup: 'https://www.gutenberg.org/ebooks/1342.rdf', page: 'https://www.gutenberg.org/ebooks/1342' });
  assert.equal(SI.match('https://gutenberg.org/ebooks/84/').id, 84);
  assert.equal(SI.match('https://www.gutenberg.org/ebooks/1342.epub.noimages'), null, 'a direct file downloads as a file');
  assert.equal(SI.match('https://www.gutenberg.org/ebooks/search/?query=austen'), null);
  assert.equal(SI.match('https://gutenberg.example/ebooks/1'), null);
  assert.equal(SI.match('https://librivox.org/pride-and-prejudice-by-jane-austen/').site, 'librivox');
  for (const u of ['https://librivox.org/rss/52', 'https://librivox.org/api/feed/audiobooks', 'https://librivox.org/', 'https://librivox.org/search?q=x', 'https://librivox.org/a/b/']) assert.equal(SI.match(u), null, u);
});

test('services that forbid downloads are declined with a pointer to the legal route', () => {
  assert.match(SI.notAllowed('https://www.youtube.com/watch?v=abc').message, /YouTube does not allow.*YouTube Studio, or Google Takeout/);
  assert.equal(SI.notAllowed('https://youtu.be/abc').name, 'YouTube');
  assert.equal(SI.notAllowed('https://open.spotify.com/episode/x').name, 'Spotify');
  assert.equal(SI.notAllowed('https://rr3---sn.googlevideo.com/videoplayback?x=1'), null, 'a YouTube Studio download link of your own video is allowed');
  assert.equal(SI.notAllowed('https://notyoutube.com/x'), null);
  assert.equal(SI.notAllowed('https://www.gutenberg.org/ebooks/1'), null);
});

test('Project Gutenberg record (sample in the documented RDF layout): title, author, rights and formats, smallest first', () => {
  const b = G.parseRdf(rdf, 'https://www.gutenberg.org/ebooks/1342.rdf');
  assert.equal(b.title, 'Pride and Prejudice');
  assert.deepEqual(b.authors, ['Austen, Jane']);
  assert.equal(b.language, 'en');
  assert.equal(b.rights, 'Public domain in the USA.');
  assert.equal(b.id, 1342);
  assert.deepEqual(b.formats.map((f) => [f.key, f.size, f.ext]), [['epub-small', 389742, '.epub'], ['epub3', 24760780, '.epub'], ['kf8', 25123456, '.azw3'], ['txt', 763083, '.txt']], 'covers and other sites are left out');
  assert.equal(G.bookName(b, '.epub'), 'Austen, Jane - Pride and Prejudice.epub');
  assert.equal(G.parseRdf('<html>nope</html>', 'https://www.gutenberg.org/').error, 'not a Project Gutenberg catalogue record');
});

test('Project Gutenberg credit file', () => {
  const b = { ...G.parseRdf(rdf, 'https://www.gutenberg.org/ebooks/1342.rdf') };
  const c = G.credit(b, 'https://www.gutenberg.org/ebooks/1342');
  assert.match(c, /^Pride and Prejudice\nby Austen, Jane\n\nProject Gutenberg eBook #1342\nSource: https:\/\/www\.gutenberg\.org\/ebooks\/1342\nLanguage: en\nRights: Public domain in the USA\.\n/);
  assert.match(c, /check the laws of your own country/);
  assert.doesNotMatch(c, /\n\n\n/);
});

test('LibriVox record (sample in the documented API layout): chapters in order, whole-book ZIP, files only from archive.org', () => {
  const b = LV.parseApi(lvJson);
  assert.equal(b.title, 'Pride and Prejudice');
  assert.deepEqual(b.authors, ['Jane Austen']);
  assert.equal(b.totalSeconds, 41751);
  assert.equal(b.source, 'https://librivox.org/pride-and-prejudice-by-jane-austen/');
  assert.deepEqual(b.chapters.map((c) => [c.number, c.title, c.seconds]), [[1, 'Chapter 01', 601], [2, 'Chapter 02', 594]]);
  assert.deepEqual(b.formats.map((f) => f.key), ['chapters', 'zip']);
  assert.match(b.formats[1].url, /^https:\/\/www\.archive\.org\/download\/.*_64kb_mp3\.zip$/);
  assert.equal(LV.chapterName(b, b.chapters[0]), 'Jane Austen - Pride and Prejudice - 01 - Chapter 01.mp3');
  assert.equal(LV.zipName(b), 'Jane Austen - Pride and Prejudice.zip');
  assert.match(LV.credit(b), /Read by: Kara Shallenberg/);
  assert.equal(LV.parseApi('{"books":[]}').error, 'LibriVox has no such book');
  assert.equal(LV.parseApi('<html>').error, 'LibriVox did not answer with a book record');
  assert.equal(LV.api('https://librivox.org', 52), 'https://librivox.org/api/feed/audiobooks/?id=52&format=json&extended=1');
});

test('a book row survives a restart, cleaned', () => {
  const book = { ...LV.parseApi(lvJson) };
  const raw = { id: 5, url: 'https://librivox.org/pride-and-prejudice-by-jane-austen/', state: 'book', book: { ...book, site: 'librivox', formats: [...book.formats, { key: 'BAD KEY', url: 'https://x/' }], chapters: [...book.chapters, { url: 'javascript:1' }] }, credit: 'Title\r\nby X\u0007' };
  const it = ST.cleanItem(raw);
  assert.equal(it.state, 'book');
  assert.deepEqual(it.book.formats.map((f) => f.key), ['chapters', 'zip']);
  assert.equal(it.book.chapters.length, 2);
  assert.equal(it.credit, 'Title\nby X');
  assert.equal(ST.cleanItem({ ...raw, book: { ...raw.book, site: 'youtube' } }), null);
});
