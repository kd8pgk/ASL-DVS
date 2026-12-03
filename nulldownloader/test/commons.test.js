const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const CM = require('../src/commons');
const SI = require('../src/sites');

const json = fs.readFileSync(path.join(__dirname, 'fixtures', 'commons-file.json'), 'utf8');

test('links: a Commons file page is recognised, other Commons pages and hosts are not', () => {
  const m = SI.match('https://commons.wikimedia.org/wiki/File:Harbour%20at%20dusk.jpg');
  assert.equal(m.site, 'commons');
  assert.equal(m.title, 'File:Harbour at dusk.jpg');
  assert.match(m.lookup, /^https:\/\/commons\.wikimedia\.org\/w\/api\.php\?/);
  assert.match(m.lookup, /titles=File%3AHarbour\+at\+dusk\.jpg/);
  assert.equal(m.page, 'https://commons.wikimedia.org/wiki/File:Harbour%20at%20dusk.jpg');
  for (const u of [
    'https://commons.wikimedia.org/wiki/Category:Harbours',
    'https://commons.wikimedia.org/wiki/Main_Page',
    'https://commons.wikimedia.org/w/index.php?title=File:x.jpg',
    'https://upload.wikimedia.org/wikipedia/commons/a/ab/Harbour_at_dusk.jpg',
    'http://commons.wikimedia.org/wiki/File:x.jpg',
    'https://commons.wikimedia.example/wiki/File:x.jpg',
  ]) assert.equal(CM.match(u), null, u);
});

test('the answer is read into one original file with its licence and artist', () => {
  const book = CM.parse(json, 'https://commons.wikimedia.org/wiki/File:Harbour%20at%20dusk.jpg');
  assert.equal(book.error, undefined);
  assert.equal(book.site, 'commons');
  assert.equal(book.title, 'Harbour at dusk');
  assert.deepEqual(book.authors, ['Example & Friends']);
  assert.equal(book.rights, 'CC BY-SA 4.0');
  assert.equal(book.fileName, 'Harbour at dusk.jpg');
  assert.equal(book.formats.length, 1);
  assert.equal(book.formats[0].key, 'original');
  assert.equal(book.formats[0].label, 'Original file (image/jpeg)');
  assert.equal(book.formats[0].url, 'https://upload.wikimedia.org/wikipedia/commons/a/ab/Harbour_at_dusk.jpg');
  assert.equal(book.formats[0].size, 2345678);
  assert.equal(book.formats[0].ext, '.jpg');
  assert.equal(CM.fileName(book), 'Harbour at dusk.jpg');
});

test('a file answer is refused when it is missing, malformed or points off Wikimedia', () => {
  assert.equal(CM.parse('not json', 'p').error, 'Wikimedia Commons did not answer with a file record');
  assert.equal(CM.parse('{"query":{"pages":[{"title":"File:x.jpg","missing":true}]}}', 'p').error, 'Wikimedia Commons has no file with that name');
  const off = JSON.parse(json);
  off.query.pages[0].imageinfo[0].url = 'https://evil.example/x.jpg';
  const book = CM.parse(JSON.stringify(off), 'p');
  assert.deepEqual(book.formats, [], 'no download is offered from another host');
  const plain = JSON.parse(json);
  delete plain.query.pages[0].imageinfo[0].extmetadata;
  const noLicence = CM.parse(JSON.stringify(plain), 'p');
  assert.equal(noLicence.rights, 'Licence not stated on the file page');
  assert.equal(noLicence.title, 'Harbour at dusk.jpg');
});

test('the credit file names the licence, the artist and the source', () => {
  const book = CM.parse(json, 'https://commons.wikimedia.org/wiki/File:Harbour%20at%20dusk.jpg');
  const text = CM.credit(book, book.source);
  assert.ok(text.startsWith('Harbour at dusk\nby Example & Friends\n\nWikimedia Commons\nFile: Harbour at dusk.jpg\n'));
  assert.ok(text.includes('Source: https://commons.wikimedia.org/wiki/File:Harbour%20at%20dusk.jpg\nLicence: CC BY-SA 4.0\n'));
  assert.ok(!text.includes('\n\n\n'));
  assert.ok(text.endsWith('\n'));
});

test('only Wikimedia hosts get the identifying User-Agent, and other headers are kept', () => {
  const h = { Accept: '*/*', Range: 'bytes=10-' };
  const wiki = CM.requestHeaders('https://upload.wikimedia.org/wikipedia/commons/a.jpg', h);
  assert.equal(wiki['User-Agent'], CM.USER_AGENT);
  assert.equal(wiki.Range, 'bytes=10-');
  assert.match(CM.USER_AGENT, /^NullDownloader \(https:\/\/github\.com\/kd8pgk\/ASL-DVS\)$/);
  assert.equal(CM.requestHeaders('https://example.org/a.jpg', h)['User-Agent'], undefined);
  assert.deepEqual(CM.requestHeaders('https://example.org/a.jpg', undefined), {});
});
