const test = require('node:test');
const assert = require('node:assert/strict');
const PG = require('../src/page');

test('only an HTML answer of a sensible size is a page', () => {
  assert.equal(PG.isPage('text/html; charset=utf-8', 500), true);
  assert.equal(PG.isPage('application/xhtml+xml', 500), true);
  assert.equal(PG.isPage('text/html', 0), false);
  assert.equal(PG.isPage('text/html', PG.MAX_PAGE_BYTES + 1), false);
  assert.equal(PG.isPage('application/pdf', 500), false);
  assert.equal(PG.isPage('', 500), false);
});

test('file links are found; pages, scripts, comments and odd schemes are not', () => {
  const html = `<html><head><base href="https://ex.com/dl/"></head><body>
    <a href="a.iso">Disk</a>
    <A HREF='b.zip?x=1&amp;y=2'>zip</A>
    <a href=data.tar.gz>tar</a>
    <a href="/about">About</a>
    <a href="page.html">Page</a>
    <a href="get?id=3" download="report.pdf">Report</a>
    <!-- <a href="hidden.pdf">x</a> -->
    <script>document.write('<a href="evil.exe">')</script>
    <style>a[href="style.exe"]{}</style>
    <a href="javascript:alert(1)">j</a><a href="mailto:a@b.c">m</a><a href="file:///etc/passwd">f</a>
    <a href="https://u:p@ex.com/secret.pdf">p</a>
    <img src="//cdn.ex.com/pic.png"><video><source src="clip.mp4"></video>
    <a href="a.iso#again">dup</a>
    <a href="&#104;ttps://other.org/x.deb">deb</a>
  </body></html>`;
  const r = PG.filesOn(html, 'https://ex.com/dl/index.html');
  assert.deepEqual(r.files.map((f) => f.href), [
    'https://ex.com/dl/a.iso',
    'https://ex.com/dl/b.zip?x=1&y=2',
    'https://ex.com/dl/data.tar.gz',
    'https://ex.com/dl/get?id=3',
    'https://cdn.ex.com/pic.png',
    'https://ex.com/dl/clip.mp4',
    'https://other.org/x.deb',
  ]);
  assert.equal(r.others, 2);
  assert.equal(r.files.find((f) => f.href.endsWith('pic.png')).media, true);
  assert.equal(r.files[0].name, 'a.iso');
  assert.equal(r.files[0].host, 'ex.com');
});

test('a huge page lists the first 200 files and says how many there were', () => {
  const html = Array.from({ length: 450 }, (_, i) => `<a href="f${i}.zip">x</a>`).join('');
  const r = PG.filesOn(html, 'https://ex.com/');
  assert.equal(r.files.length, PG.MAX_LINKS);
  assert.equal(r.total, 450);
});

test('entities and attributes are read the way a browser would', () => {
  assert.equal(PG.unescapeHtml('a&amp;b&lt;&#x41;&#66;&nbsp;&bogus;'), 'a&b<AB &bogus;');
  assert.deepEqual(PG.attrsOf(` HREF="x" data-x='y' download src=z href="ignored"`), { href: 'x', 'data-x': 'y', src: 'z' });
  assert.equal(PG.extOf('/a/b.TAR.GZ'), 'gz');
  assert.equal(PG.extOf('/a/'), '');
});

test('a page that links its feed offers it, apart from its files', () => {
  const html = '<head><link rel="alternate" type="application/rss+xml" title="The Show" href="/feed.xml"><link rel="alternate" type="text/html" href="/x"><link rel="stylesheet" href="s.css"><link rel="alternate" type="application/atom+xml" href="https://ex.com/atom"></head><a href="ep.mp3">ep</a>';
  const r = PG.filesOn(html, 'https://ex.com/show/');
  assert.deepEqual(r.feeds, [{ href: 'https://ex.com/feed.xml', title: 'The Show', host: 'ex.com' }, { href: 'https://ex.com/atom', title: 'atom', host: 'ex.com' }]);
  assert.deepEqual(r.files.map((f) => f.name), ['ep.mp3']);
});
