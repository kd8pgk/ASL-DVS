const zlib = require('node:zlib');

const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==', 'base64');

function crc32(buf) {
  return zlib.crc32(buf) >>> 0;
}

function makeZip(files, { deflate = true, encrypted = false, lie = '' } = {}) {
  const locals = [];
  const centrals = [];
  let offset = 0;
  for (const [name, content] of files) {
    const data = Buffer.isBuffer(content) ? content : Buffer.from(content, 'utf8');
    const method = deflate && name !== 'mimetype' ? 8 : 0;
    const comp = method === 8 ? zlib.deflateRawSync(data) : data;
    const nameBuf = Buffer.from(name, 'utf8');
    const size = name === lie ? data.length + 1000 : data.length;
    const flags = 0x800 | (encrypted ? 1 : 0);
    const lh = Buffer.alloc(30);
    lh.writeUInt32LE(0x04034b50, 0);
    lh.writeUInt16LE(20, 4);
    lh.writeUInt16LE(flags, 6);
    lh.writeUInt16LE(method, 8);
    lh.writeUInt32LE(crc32(data), 14);
    lh.writeUInt32LE(comp.length, 18);
    lh.writeUInt32LE(size, 22);
    lh.writeUInt16LE(nameBuf.length, 26);
    locals.push(lh, nameBuf, comp);
    const ch = Buffer.alloc(46);
    ch.writeUInt32LE(0x02014b50, 0);
    ch.writeUInt16LE(20, 4);
    ch.writeUInt16LE(20, 6);
    ch.writeUInt16LE(flags, 8);
    ch.writeUInt16LE(method, 10);
    ch.writeUInt32LE(crc32(data), 16);
    ch.writeUInt32LE(comp.length, 20);
    ch.writeUInt32LE(size, 24);
    ch.writeUInt16LE(nameBuf.length, 28);
    ch.writeUInt32LE(offset, 42);
    centrals.push(ch, nameBuf);
    offset += 30 + nameBuf.length + comp.length;
  }
  const cd = Buffer.concat(centrals);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(files.length, 8);
  end.writeUInt16LE(files.length, 10);
  end.writeUInt32LE(cd.length, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, cd, end]);
}

function makeEpub({ drm = '', title = 'The Lighthouse Keeper' } = {}) {
  const files = [
    ['mimetype', 'application/epub+zip'],
    ['META-INF/container.xml', '<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'],
    ['OEBPS/content.opf', `<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>${title}</dc:title></metadata><manifest><item id="c1" href="text/ch1.xhtml" media-type="application/xhtml+xml"/><item id="c2" href="text/ch%202.xhtml" media-type="application/xhtml+xml"/><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="img" href="images/dot.png" media-type="image/png"/></manifest><spine><itemref idref="nav" linear="no"/><itemref idref="c1"/><itemref idref="c2"/></spine></package>`],
    ['OEBPS/nav.xhtml', '<html><body><nav><ol><li>Contents should not show</li></ol></nav></body></html>'],
    ['OEBPS/text/ch1.xhtml', '<?xml version="1.0" encoding="utf-8"?><!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>One</title><style>p{color:red}</style></head><body><h1>Chapter I</h1><p>It was the kind of night when the sea <em>forgets</em> its manners.</p><span epub:type="pagebreak" title="12">12</span><p><img src="../images/dot.png" alt="a dot"/></p><script>alert(1)</script></body></html>'],
    ['OEBPS/text/ch 2.xhtml', '<html xmlns="http://www.w3.org/1999/xhtml"><body><h2>Chapter II</h2><p>At dawn the boat was there.</p><p><a href="https://example.org/">a link</a> and <a href="ch1.xhtml#x">an inside link</a>.</p></body></html>'],
    ['OEBPS/images/dot.png', PNG],
  ];
  if (drm === 'adobe') files.push(['META-INF/rights.xml', '<rights/>']);
  if (drm === 'encrypted') files.push(['META-INF/encryption.xml', '<encryption><EncryptedData><EncryptionMethod Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/></EncryptedData></encryption>']);
  if (drm === 'fonts') files.push(['META-INF/encryption.xml', '<encryption><EncryptedData><EncryptionMethod Algorithm="http://www.idpf.org/2008/embedding"/></EncryptedData></encryption>']);
  return makeZip(files);
}

function makeFb2() {
  return Buffer.from(`<?xml version="1.0" encoding="utf-8"?>
<FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0" xmlns:l="http://www.w3.org/1999/xlink">
<description><title-info><book-title>Sea Tales</book-title><coverpage><image l:href="#cover.png"/></coverpage></title-info></description>
<body><section><title><p>Chapter One</p></title><epigraph><p>The sea is wide.</p></epigraph><p>First <emphasis>line</emphasis> of text.</p><empty-line/><poem><stanza><v>The sea is wide and the night is long,</v><v>And the keeper keeps his light;</v></stanza></poem><section><title><p>Part A</p></title><p>Nested <strong>part</strong>.</p></section></section></body>
<binary id="cover.png" content-type="image/png">${PNG.toString('base64')}</binary>
</FictionBook>`);
}

function makeOdt() {
  return makeZip([
    ['mimetype', 'application/vnd.oasis.opendocument.text'],
    ['meta.xml', '<office:document-meta xmlns:office="o" xmlns:dc="d"><office:meta><dc:title>Notes</dc:title></office:meta></office:document-meta>'],
    ['content.xml', '<office:document-content xmlns:office="o" xmlns:text="t" xmlns:style="s" xmlns:fo="f" xmlns:table="tb" xmlns:draw="dr" xmlns:xlink="x"><office:automatic-styles><style:style style:name="T1" style:family="text"><style:text-properties fo:font-weight="bold"/></style:style><style:style style:name="T2" style:family="text"><style:text-properties fo:font-style="italic"/></style:style></office:automatic-styles><office:body><office:text><text:h text:outline-level="1">Heading One</text:h><text:p>Plain <text:span text:style-name="T1">bold</text:span> and <text:span text:style-name="T2">italic</text:span>.<text:s text:c="2"/>end<text:line-break/>next</text:p><text:list><text:list-item><text:p>first</text:p></text:list-item><text:list-item><text:p>second</text:p></text:list-item></text:list><table:table><table:table-row><table:table-cell><text:p>a</text:p></table:table-cell><table:table-cell><text:p>b</text:p></table:table-cell></table:table-row></table:table><text:p><draw:frame><draw:image xlink:href="Pictures/dot.png"/></draw:frame></text:p></office:text></office:body></office:document-content>'],
    ['Pictures/dot.png', PNG],
  ]);
}

function makeDocx() {
  return makeZip([
    ['[Content_Types].xml', '<Types/>'],
    ['word/styles.xml', '<w:styles xmlns:w="w"><w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/></w:style><w:style w:type="paragraph" w:styleId="Titel"><w:name w:val="Title"/></w:style><w:style w:type="paragraph" w:styleId="Quote"><w:name w:val="Quote"/></w:style></w:styles>'],
    ['word/_rels/document.xml.rels', '<Relationships><Relationship Id="rId1" Target="media/dot.png" Type="image"/><Relationship Id="rId2" Target="https://example.org/" TargetMode="External" Type="hyperlink"/><Relationship Id="rId3" Target="file:///etc/passwd" TargetMode="External" Type="hyperlink"/></Relationships>'],
    ['word/document.xml', '<w:document xmlns:w="w" xmlns:r="r" xmlns:a="a"><w:body><w:p><w:pPr><w:pStyle w:val="Titel"/></w:pPr><w:r><w:t>Report</w:t></w:r></w:p><w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Intro</w:t></w:r></w:p><w:p><w:r><w:t xml:space="preserve">Some </w:t></w:r><w:r><w:rPr><w:b/></w:rPr><w:t>bold</w:t></w:r><w:r><w:rPr><w:b w:val="0"/><w:i/></w:rPr><w:t xml:space="preserve"> words</w:t></w:r><w:hyperlink r:id="rId2"><w:r><w:t xml:space="preserve"> link</w:t></w:r></w:hyperlink><w:hyperlink r:id="rId3"><w:r><w:t xml:space="preserve"> local</w:t></w:r></w:hyperlink></w:p><w:p><w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>item</w:t></w:r></w:p><w:p><w:pPr><w:pStyle w:val="Quote"/></w:pPr><w:r><w:t>quoted</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>x</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>y</w:t></w:r></w:p></w:tc></w:tr></w:tbl><w:p><w:r><w:drawing><a:blip r:embed="rId1"/></w:drawing></w:r></w:p></w:body></w:document>'],
    ['word/media/dot.png', PNG],
    ['docProps/core.xml', '<cp:coreProperties xmlns:cp="c" xmlns:dc="d"><dc:title>Quarterly</dc:title></cp:coreProperties>'],
  ]);
}

function makeCbz() {
  return makeZip([
    ['comic/page10.png', PNG],
    ['comic/page2.png', PNG],
    ['comic/page1.png', PNG],
    ['__MACOSX/comic/._page1.png', 'junk'],
    ['comic/notes.txt', 'not a page'],
    ['ComicInfo.xml', '<ComicInfo><Title>Night Watch</Title></ComicInfo>'],
  ], { deflate: false });
}

function palmEncode(buf) {
  const out = [];
  for (const b of buf) {
    if (b >= 0x09 && b <= 0x7f) out.push(b);
    else out.push(1, b);
  }
  return Buffer.from(out);
}

function makeHuffcdic() {
  const huff = Buffer.alloc(16 + 1024 + 256);
  huff.write('HUFF', 0, 'latin1');
  huff.writeUInt32BE(0x18, 4);
  huff.writeUInt32BE(16, 8);
  huff.writeUInt32BE(16 + 1024, 12);
  for (let i = 0; i < 256; i += 1) huff.writeUInt32BE(((255 * 256) | 0x80 | 8) >>> 0, 16 + i * 4);
  const special = { 1: 'the ', 2: '<p>', 3: 'ab' };
  const entries = [];
  for (let i = 0; i < 256; i += 1) {
    const b = 255 - i;
    entries.push(special[b] !== undefined ? Buffer.from(special[b]) : Buffer.from([b]));
  }
  const table = Buffer.alloc(512);
  const body = [];
  let off = 512;
  entries.forEach((e, i) => {
    table.writeUInt16BE(off, i * 2);
    const head = Buffer.alloc(2);
    head.writeUInt16BE(e.length | (255 - i === 3 ? 0 : 0x8000), 0);
    body.push(head, e);
    off += 2 + e.length;
  });
  const cdic = Buffer.alloc(16);
  cdic.write('CDIC', 0, 'latin1');
  cdic.writeUInt32BE(0x10, 4);
  cdic.writeUInt32BE(256, 8);
  cdic.writeUInt32BE(8, 12);
  return [huff, Buffer.concat([cdic, table, ...body])];
}

function makeMobi({ html, title = 'Kindle Book', compression = 2, encryption = 0, trailing = false, image = true } = {}) {
  const text = Buffer.from(html || '<html><head><title>x</title></head><body><h2>Chapter One</h2><p>It was a dark night \u2014 truly.</p><mbp:pagebreak/><p>Next <b>page</b>. <img recindex="00001"/></p></body></html>', 'utf8');
  const chunks = [];
  for (let i = 0; i < text.length; i += 4096) chunks.push(text.subarray(i, i + 4096));
  const textRecs = chunks.map((c) => {
    const body = compression === 2 ? palmEncode(c) : c;
    return trailing ? Buffer.concat([body, Buffer.from([0x78, 0x79, 0x83])]) : body;
  });
  const name = Buffer.from(title, 'utf8');
  const r0 = Buffer.alloc(16 + 232 + name.length + 4);
  r0.writeUInt16BE(compression, 0);
  r0.writeUInt32BE(text.length, 4);
  r0.writeUInt16BE(textRecs.length, 8);
  r0.writeUInt16BE(4096, 10);
  r0.writeUInt16BE(encryption, 12);
  r0.write('MOBI', 16, 'latin1');
  r0.writeUInt32BE(232, 20);
  r0.writeUInt32BE(2, 24);
  r0.writeUInt32BE(65001, 28);
  r0.writeUInt32BE(6, 36);
  r0.writeUInt32BE(16 + 232, 84);
  r0.writeUInt32BE(name.length, 88);
  r0.writeUInt32BE(image ? 1 + textRecs.length : 0xffffffff, 108);
  r0.writeUInt16BE(trailing ? 2 : 0, 0xf2);
  name.copy(r0, 16 + 232);
  const extra = compression === 17480 ? makeHuffcdic() : [];
  if (extra.length) {
    r0.writeUInt32BE(1 + textRecs.length + (image ? 1 : 0), 112);
    r0.writeUInt32BE(extra.length, 116);
  }
  const recs = [r0, ...textRecs, ...(image ? [PNG] : []), ...extra];
  const header = Buffer.alloc(78 + recs.length * 8 + 2);
  header.write('Kindle Book', 0, 'latin1');
  header.write('BOOKMOBI', 60, 'latin1');
  header.writeUInt16BE(recs.length, 76);
  let off = header.length;
  recs.forEach((r, k) => {
    header.writeUInt32BE(off, 78 + k * 8);
    header.writeUInt32BE(k * 2, 78 + k * 8 + 4);
    off += r.length;
  });
  return Buffer.concat([header, ...recs]);
}

const RTF = Buffer.from('{\\rtf1\\ansi\\ansicpg1252\\deff0{\\fonttbl{\\f0 Times New Roman;}}{\\colortbl;\\red0\\green0\\blue0;}{\\info{\\title Letters}}{\\*\\generator Writer;}\\pard\\outlinelevel0 Dear Friend\\par\\pard Caf\\\'e9 {\\b strong} and {\\i soft} \\u8212? dash.\\par\\pard Line one\\line line two\\par{\\pict\\pngblip 89504e47}\\pard\\ls1 a point\\par}', 'latin1');

module.exports = { PNG, makeZip, makeEpub, makeFb2, makeOdt, makeDocx, makeCbz, makeMobi, makeHuffcdic, palmEncode, RTF };
