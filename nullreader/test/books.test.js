const test = require('node:test');
const assert = require('node:assert/strict');
const zlib = require('node:zlib');
const F = require('../src/formats');
const Z = require('../src/zip');
const X = require('../src/xml');
const MO = require('../src/mobi');
const B = require('../src/blocks');
const M = require('./bookmaker');

const kinds = (r) => r.blocks.map((b) => b.t);
const plain = (r) => r.blocks.map(B.plainOf);

function offsetsOk(r) {
  for (const b of r.blocks) assert.equal(r.text.slice(b.at, b.at + B.plainOf(b).length), B.plainOf(b));
}

test('EPUB: chapters in spine order, headings, styles, pictures, no scripts, no page numbers, no navigation', () => {
  const r = F.readRich(M.makeEpub(), 'keeper.epub');
  assert.equal(r.kind, 'epub');
  assert.equal(r.title, 'The Lighthouse Keeper');
  assert.deepEqual(kinds(r), ['h', 'p', 'img', 'hr', 'h', 'p', 'p']);
  assert.deepEqual(plain(r).filter((t, i) => r.blocks[i].t !== 'img'), ['Chapter I', 'It was the kind of night when the sea forgets its manners.', '* * *', 'Chapter II', 'At dawn the boat was there.', 'a link and an inside link.']);
  assert.ok(r.blocks[1].runs.some((x) => x.i && x.text === 'forgets'));
  assert.match(r.blocks[2].src, /^data:image\/png;base64,/);
  assert.equal(r.blocks[2].alt, 'a dot');
  const links = r.blocks[6].runs.filter((x) => x.link);
  assert.deepEqual(links.map((x) => x.link), ['https://example.org/']);
  assert.equal(r.text.includes('alert'), false);
  assert.equal(r.text.includes('Contents should not show'), false);
  assert.equal(r.text.includes('12'), false);
  offsetsOk(r);
});

test('EPUB with DRM is refused; font obfuscation alone is not DRM', () => {
  assert.match(F.readRich(M.makeEpub({ drm: 'adobe' }), 'x.epub').error, /DRM/);
  assert.match(F.readRich(M.makeEpub({ drm: 'encrypted' }), 'x.epub').error, /DRM/);
  assert.equal(F.readRich(M.makeEpub({ drm: 'fonts' }), 'x.epub').kind, 'epub');
});

test('FictionBook: title, cover, epigraph, poem and nested sections', () => {
  const r = F.readRich(M.makeFb2(), 'sea.fb2');
  assert.equal(r.title, 'Sea Tales');
  assert.deepEqual(kinds(r), ['img', 'h', 'q', 'p', 'v', 'h', 'p']);
  assert.equal(r.blocks[4].lines[1].text, 'And the keeper keeps his light;');
  assert.equal(r.blocks[1].level, 1);
  assert.equal(r.blocks[5].level, 2);
  const zipped = F.readRich(M.makeZip([['sea.fb2', M.makeFb2()]]), 'sea.fb2.zip');
  assert.equal(zipped.kind, 'fb2');
  offsetsOk(r);
});

test('OpenDocument: headings, bold and italic styles, spaces, lists, tables and pictures', () => {
  const r = F.readRich(M.makeOdt(), 'notes.odt');
  assert.equal(r.title, 'Notes');
  assert.deepEqual(kinds(r), ['h', 'p', 'li', 'li', 'row', 'img']);
  assert.equal(plain(r)[1], 'Plain bold and italic.  end\nnext');
  assert.ok(r.blocks[1].runs.some((x) => x.b && x.text === 'bold'));
  assert.ok(r.blocks[1].runs.some((x) => x.i && x.text === 'italic'));
  assert.equal(plain(r)[4], 'a | b');
});

test('Word: title and heading styles by name, runs, web links only, lists, quotes, tables, pictures', () => {
  const r = F.readRich(M.makeDocx(), 'report.docx');
  assert.equal(r.kind, 'docx');
  assert.equal(r.title, 'Quarterly');
  assert.deepEqual(kinds(r), ['h', 'h', 'p', 'li', 'q', 'row', 'img']);
  assert.equal(plain(r)[2], 'Some bold words link local');
  const runs = r.blocks[2].runs;
  assert.ok(runs.some((x) => x.b && x.text === 'bold'));
  assert.ok(runs.some((x) => x.i && !x.b && x.text === ' words'));
  assert.deepEqual(runs.filter((x) => x.link).map((x) => x.link), ['https://example.org/']);
  assert.equal(r.blocks[3].depth, 1);
});

test('RTF: code page, unicode, bold and italic, outline headings, lists; pictures and tables of fonts skipped', () => {
  const r = F.readRich(M.RTF, 'letter.rtf');
  assert.equal(r.title, 'Letters');
  assert.deepEqual(kinds(r), ['h', 'p', 'p', 'li']);
  assert.equal(plain(r)[1], 'Caf\u00e9 strong and soft \u2014 dash.');
  assert.equal(plain(r)[2], 'Line one\nline two');
  assert.equal(r.text.includes('Times'), false);
  assert.equal(r.text.includes('89504e47'), false);
});

test('Kindle MOBI: PalmDOC text, trailing bytes, pictures by record, page breaks; DRM and HUFF refused', () => {
  for (const opts of [{}, { compression: 1 }, { trailing: true }]) {
    const r = F.readRich(M.makeMobi(opts), 'book.mobi');
    assert.equal(r.kind, 'mobi', JSON.stringify(opts));
    assert.equal(r.title, 'Kindle Book');
    assert.deepEqual(kinds(r), ['h', 'p', 'hr', 'p', 'img'], JSON.stringify(opts));
    assert.equal(plain(r)[1], 'It was a dark night \u2014 truly.');
  }
  const long = `<html><body>${'<p>Paragraph number filler text to cross record bounds.</p>'.repeat(300)}</body></html>`;
  const many = F.readRich(M.makeMobi({ html: long, trailing: true, image: false }), 'long.mobi');
  assert.equal(many.blocks.length, 300);
  assert.match(F.readRich(M.makeMobi({ encryption: 2 }), 'x.azw3').error, /DRM/);
  const huff = F.readRich(M.makeMobi({ compression: 17480 }), 'h.mobi');
  assert.equal(huff.error, undefined);
  assert.equal(huff.title, 'Kindle Book');
  assert.deepEqual(kinds(huff), ['h', 'p', 'hr', 'p', 'img']);
  assert.equal(plain(huff)[1], 'It was a dark night \u2014 truly.');
});

test('PalmDOC: literals, escaped bytes, space pairs and back references', () => {
  const enc = Buffer.from([0x61, 0x62, 0x63, 0xc4, 0x02, 0xe9, 0xff, 0x80 | 0x00, (3 << 3) | 2]);
  assert.equal(MO.palmdoc(enc).toString('latin1'), 'abc D\u00e9\u00ffD\u00e9\u00ffD\u00e9');
  const simple = MO.palmdoc(Buffer.from([0x61, 0x62, 0x63, 0x80, (3 << 3) | 0]));
  assert.equal(simple.toString(), 'abcabc');
  assert.throws(() => MO.palmdoc(Buffer.from([0x80, 0x08])), /damaged/);
  assert.equal(MO.base32('0001'), 1);
  assert.equal(MO.base32('000A'), 10);
});

test('comic archives list pages in natural order and skip everything that is not a page', () => {
  const r = F.readRich(M.makeCbz(), 'watch.cbz');
  assert.equal(r.title, 'Night Watch');
  assert.equal(r.comic, true);
  assert.deepEqual(r.blocks.filter((b) => b.t === 'img').map((b) => b.alt), ['page 1', 'page 2', 'page 3']);
});

test('zip safety: encrypted, lying sizes, zip bombs, damaged archives', () => {
  const enc = M.makeZip([['a.xhtml', 'x']], { encrypted: true });
  assert.throws(() => Z.openZip(enc).read('a.xhtml'), /encrypted/);
  const liar = M.makeZip([['a.txt', 'hello']], { lie: 'a.txt' });
  assert.throws(() => Z.openZip(liar).read('a.txt'), /damaged/);
  const bomb = Buffer.alloc(80 * 1024 * 1024);
  const z = M.makeZip([['big.xhtml', zlib.deflateRawSync(bomb)]], { deflate: false });
  assert.ok(z.length < 200 * 1024);
  const bombZip = M.makeZip([['big.bin', bomb]]);
  assert.ok(bombZip.length < 200 * 1024);
  assert.throws(() => Z.openZip(bombZip).read('big.bin'), /too large/);
  assert.throws(() => Z.openZip(Buffer.from('PK\u0003\u0004 not really')), /not a zip|cut short|damaged/);
  assert.throws(() => Z.openZip(Buffer.concat([Buffer.from('PK\u0003\u0004'), Buffer.alloc(40)])), /cut short|damaged/);
  assert.equal(F.readRich(Buffer.concat([M.makeEpub().subarray(0, 300)]), 'x.epub').error !== undefined, true);
});

test('the XML reader never expands outside entities and copes with broken markup', () => {
  const evil = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd"><!ENTITY big "aaaaaaaa">]><x>&e;&big;&amp;</x>';
  const r = X.parse(evil);
  assert.equal(X.textOf(r), '&e;&big;&');
  const broken = X.parse('<p>one <b>two <i>three</p><p>four', { html: true });
  assert.match(X.textOf(broken), /one two three\s*four/);
  const quote = X.parse(`${'<a "'.repeat(20000)}<p>ok</p>`, { html: true });
  assert.match(X.textOf(quote), /ok/);
});

test('plain text and unknown binaries are left to the text reader', () => {
  assert.equal(F.readRich(Buffer.from('just text'), 'a.txt'), null);
  assert.equal(F.readRich(Buffer.from('%PDF-1.7'), 'a.pdf'), null);
  assert.match(F.readRich(M.makeZip([['readme.md', 'x']]), 'a.zip') === null ? 'null' : 'x', /null/);
  assert.match(F.readRich(M.makeZip([['readme.md', 'x']]), 'a.epub').error, /could not be read|not a book|readable|table of contents/);
});

test('Huffman (HUFF/CDIC): phrases, compressed phrases and damaged tables', () => {
  const MO = require('../src/mobi');
  const [huff, cdic] = M.makeHuffcdic();
  const h = MO.loadHuffcdic(huff, [cdic]);
  const coded = Buffer.from('<body><h1>Title</h1>\u0002\u0001cat \u0003</p></body>', 'latin1');
  assert.equal(MO.huffUnpack(h, coded).toString('latin1'), '<body><h1>Title</h1><p>the cat ab</p></body>');
  const bad = Buffer.from(huff);
  bad[0] = 0x58;
  assert.throws(() => MO.loadHuffcdic(bad, [cdic]), /damaged/);
  assert.throws(() => MO.loadHuffcdic(huff, [cdic.subarray(0, 20)]), /damaged/);
  assert.throws(() => MO.readMobi(Buffer.alloc(10)), /not a MOBI/);
});
