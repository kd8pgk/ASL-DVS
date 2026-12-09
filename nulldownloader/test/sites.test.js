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

const IA = require('../src/archive');
const WC = require('../src/commons');
const PT = require('../src/peertube');
const iaJson = fs.readFileSync(path.join(__dirname, 'fixtures', 'archive-item.json'), 'utf8');
const wcJson = fs.readFileSync(path.join(__dirname, 'fixtures', 'commons-file.json'), 'utf8');
const ptJson = fs.readFileSync(path.join(__dirname, 'fixtures', 'peertube-video.json'), 'utf8');

test('links: Internet Archive items, Commons file pages and PeerTube videos are recognised, other pages are not', () => {
  assert.deepEqual(SI.match('https://archive.org/details/night_of_the_living_dead'), { site: 'archive', id: 'night_of_the_living_dead', lookup: 'https://archive.org/metadata/night_of_the_living_dead', page: 'https://archive.org/details/night_of_the_living_dead', base: 'https://archive.org' });
  assert.equal(SI.match('https://archive.org/details/night_of_the_living_dead/night.mp4').site, 'archive');
  for (const u of ['https://archive.org/download/x/y.mp4', 'https://archive.org/details/', 'https://archive.org/search?query=x', 'https://archive.org/details/bad%20id']) assert.equal(SI.match(u), null, u);
  const c = SI.match('https://commons.wikimedia.org/wiki/File:Example_photo.jpg');
  assert.equal(c.site, 'commons');
  assert.equal(c.name, 'Example photo.jpg');
  assert.match(c.lookup, /^https:\/\/commons\.wikimedia\.org\/w\/api\.php\?action=query&format=json&formatversion=2&prop=imageinfo&iiprop=url%7Csize%7Cmime%7Cextmetadata&iiurlwidth=1280&titles=File%3AExample%20photo\.jpg$/);
  assert.equal(SI.match('https://commons.m.wikimedia.org/wiki/File:A.png').lookup.startsWith('https://commons.wikimedia.org/w/api.php'), true, 'the mobile site asks the main API');
  assert.equal(SI.match('https://commons.wikimedia.org/w/index.php?title=File:A.png').name, 'A.png');
  for (const u of ['https://commons.wikimedia.org/wiki/Category:Cats', 'https://upload.wikimedia.org/wikipedia/commons/a/a9/Example.jpg', 'https://commons.wikimedia.org/wiki/Main_Page']) assert.equal(SI.match(u), null, u);
  const p = SI.match('https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxbv');
  assert.deepEqual([p.site, p.video, p.lookup], ['peertube', 'kkGMgK9ZtnKfYAgnEtQxbv', 'https://framatube.org/api/v1/videos/kkGMgK9ZtnKfYAgnEtQxbv']);
  assert.equal(SI.match('https://tube.example/videos/watch/9c9de5e8-0a1e-484a-b099-e80766180a6d').video, '9c9de5e8-0a1e-484a-b099-e80766180a6d');
  for (const u of ['https://framatube.org/w/p/kkGMgK9ZtnKfYAgnEtQxbv', 'https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxbv?start=10', 'https://framatube.org/w/short', 'https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxb0']) assert.equal(SI.match(u), null, u);
  assert.equal(SI.match('https://www.gutenberg.org/ebooks/1342').site, 'gutenberg', 'the libraries are still matched first');
});

test('Internet Archive record: files grouped by format, smallest first, metadata, private and odd names left out', () => {
  const b = IA.parseMetadata(iaJson, IA.match('https://archive.org/details/night_of_the_living_dead'));
  assert.equal(b.title, 'Night of the Living Dead');
  assert.deepEqual(b.authors, ['George A. Romero']);
  assert.equal(b.ident, 'night_of_the_living_dead');
  assert.equal(b.licence, 'http://creativecommons.org/publicdomain/mark/1.0/');
  assert.deepEqual(b.formats.map((f) => [f.key, f.label, f.size]), [['f4', 'SubRip (original), 2 files', 82000], ['f2', '512Kb MPEG4', 320000000], ['f3', 'Ogg Video', 410000000], ['f1', 'MPEG2 (original)', 1530000000]]);
  assert.deepEqual(b.formats[0].files.map((f) => f.url), ['https://archive.org/download/night_of_the_living_dead/subs/part%201.srt', 'https://archive.org/download/night_of_the_living_dead/subs/part%202.srt']);
  assert.equal(b.formats[1].url, 'https://archive.org/download/night_of_the_living_dead/night_of_the_living_dead_512kb.mp4');
  assert.equal(b.formats[0].url, '', 'a group of several files has no single link');
  assert.equal(IA.fileName(b, b.formats[1], b.formats[1].files[0]), 'George A. Romero - Night of the Living Dead.mp4');
  assert.equal(IA.fileName(b, b.formats[0], b.formats[0].files[1]), 'George A. Romero - Night of the Living Dead - part 2.srt');
  const m = IA.match('https://archive.org/details/x');
  assert.match(IA.parseMetadata(JSON.stringify({ metadata: { identifier: 'x', 'access-restricted-item': 'true' }, files: [] }), m).error, /lending library item/);
  assert.match(IA.parseMetadata(JSON.stringify({ metadata: { identifier: 'x', mediatype: 'collection' }, files: [] }), m).error, /collection/);
  assert.match(IA.parseMetadata(JSON.stringify({ is_dark: true, metadata: { identifier: 'x' } }), m).error, /not available/);
  assert.equal(IA.parseMetadata('{}', m).error, 'the Internet Archive has no item with that name');
  assert.match(IA.credit(b), /^Night of the Living Dead\nby George A\. Romero\n\nInternet Archive item night_of_the_living_dead\nSource: https:\/\/archive\.org\/details\/night_of_the_living_dead\nDate: 1968\nLanguage: eng\nLicence: http:\/\/creativecommons\.org\/publicdomain\/mark\/1\.0\//);
});

test('Wikimedia Commons record: the original and a smaller copy, licence and author for the credit file', () => {
  const b = WC.parseApi(wcJson);
  assert.equal(b.title, 'Example photo');
  assert.deepEqual(b.authors, ['Some One']);
  assert.equal(b.licence, 'CC BY-SA 4.0');
  assert.equal(b.licenceUrl, 'https://creativecommons.org/licenses/by-sa/4.0');
  assert.equal(b.creditLine, 'Own work');
  assert.equal(b.attribution, true);
  assert.deepEqual(b.formats.map((f) => [f.key, f.label, f.size, f.ext]), [['scaled', 'Smaller copy, 1280 × 960', 0, '.jpg'], ['original', 'Original file, 4000 × 3000, image/jpeg', 3456789, '.jpg']]);
  assert.equal(WC.fileName(b, b.formats[0]), 'Example photo (smaller).jpg');
  assert.equal(WC.fileName(b, b.formats[1]), 'Example photo.jpg');
  assert.match(WC.credit(b), /by Some One\n\nWikimedia Commons file: Example photo\.jpg\nSource: https:\/\/commons\.wikimedia\.org\/wiki\/File:Example_photo\.jpg\nLicence: CC BY-SA 4\.0 \(https:\/\/creativecommons\.org\/licenses\/by-sa\/4\.0\)\nCredit: Own work/);
  assert.match(WC.credit(b), /asks you to credit the author/);
  assert.equal(WC.parseApi('{"query":{"pages":[{"title":"File:Nope.jpg","missing":true}]}}').error, 'Wikimedia Commons has no file with that name');
  assert.equal(WC.parseApi(wcJson.replaceAll('upload.wikimedia.org', 'evil.example')).formats.length, 0, 'files only from upload.wikimedia.org');
});

test('PeerTube record: one file per resolution, smallest first, the owner\'s download switch respected', () => {
  const m = PT.match('https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxbv');
  const b = PT.parseVideo(ptJson, m);
  assert.equal(b.title, 'What is PeerTube?');
  assert.deepEqual(b.authors, ['Join PeerTube']);
  assert.equal(b.rights, 'Licence: Attribution');
  assert.equal(b.totalSeconds, 113);
  assert.equal(b.source, 'https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxbv');
  assert.deepEqual(b.formats.map((f) => [f.key, f.label, f.size]), [['r360', '360p (MP4)', 8000000], ['r720', '720p (MP4)', 21000000], ['r1080', '1080p (MP4, from the stream)', 45000000]], 'a plain-http file from an https server is left out');
  assert.equal(b.formats[2].url, 'https://framatube.org/download/streaming-playlists/hls/videos/9c9de5e8-1080-fragmented.mp4', 'the download link is preferred');
  assert.equal(PT.fileName(b, b.formats[0]), 'Join PeerTube - What is PeerTube_ (360p).mp4');
  const off = JSON.parse(ptJson);
  off.downloadEnabled = false;
  assert.match(PT.parseVideo(JSON.stringify(off), m).error, /owner of this PeerTube video turned downloads off/);
  off.downloadEnabled = true;
  off.isLive = true;
  assert.match(PT.parseVideo(JSON.stringify(off), m).error, /live stream/);
  assert.deepEqual(PT.parseVideo('<html>not a video</html>', m), { notSite: true }, 'another site with a link of the same shape downloads as usual');
  assert.deepEqual(PT.parseVideo('{"name":"x"}', m), { notSite: true });
  assert.match(PT.credit(b), /PeerTube video\nSource: https:\/\/framatube\.org\/w\/kkGMgK9ZtnKfYAgnEtQxbv\nLanguage: English\nRights: Licence: Attribution/);
});

test('a chosen format becomes named queue entries, the credit on the first only', () => {
  const ia = IA.parseMetadata(iaJson, IA.match('https://archive.org/details/night_of_the_living_dead'));
  const subs = SI.entries(ia, ia.formats[0], SI.credit(ia, ''));
  assert.deepEqual(subs.map((e) => [e.name, e.host, Boolean(e.credit)]), [['George A. Romero - Night of the Living Dead - part 1.srt', 'archive.org', true], ['George A. Romero - Night of the Living Dead - part 2.srt', 'archive.org', false]]);
  assert.equal(subs[0].fixedName, subs[0].name);
  const wc = WC.parseApi(wcJson);
  assert.deepEqual(SI.entries(wc, wc.formats[1], '').map((e) => [e.url, e.name, e.credit]), [['https://upload.wikimedia.org/wikipedia/commons/a/a9/Example_photo.jpg', 'Example photo.jpg', '']]);
  const pt = PT.parseVideo(ptJson, PT.match('https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxbv'));
  assert.equal(SI.entries(pt, pt.formats[1], 'c')[0].name, 'Join PeerTube - What is PeerTube_ (720p).mp4');
  const lv = LV.parseApi(lvJson);
  assert.equal(SI.entries(lv, lv.formats[0], 'c').length, 2, 'LibriVox chapters still work');
  assert.equal(SI.KINDS.archive, 'Internet Archive item');
});

test('the new library rows survive a restart, cleaned', () => {
  const ia = IA.parseMetadata(iaJson, IA.match('https://archive.org/details/night_of_the_living_dead'));
  const raw = { id: 9, url: 'https://archive.org/details/night_of_the_living_dead', state: 'book', book: { ...ia, formats: [...ia.formats, { key: 'f9', label: 'bad', files: [{ url: 'javascript:1' }] }] } };
  const it = ST.cleanItem(raw);
  assert.equal(it.book.site, 'archive');
  assert.equal(it.book.ident, 'night_of_the_living_dead');
  assert.deepEqual(it.book.formats.map((f) => f.key), ['f4', 'f2', 'f3', 'f1']);
  assert.equal(it.book.formats[0].files.length, 2);
  const wc = ST.cleanItem({ id: 10, url: 'https://commons.wikimedia.org/wiki/File:Example_photo.jpg', state: 'book', book: WC.parseApi(wcJson) });
  assert.deepEqual([wc.book.fileName, wc.book.attribution, wc.book.creditLine], ['Example photo.jpg', true, 'Own work']);
  const pt = ST.cleanItem({ id: 11, url: 'https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxbv', state: 'book', book: PT.parseVideo(ptJson, PT.match('https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxbv')) });
  assert.equal(pt.book.formats.length, 3);
  assert.equal(ST.cleanItem({ ...raw, book: { ...raw.book, site: 'somewhere' } }), null);
});
