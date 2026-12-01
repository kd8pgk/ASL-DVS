const P = require('./policy');
const Q = require('./quarantine');

const HOSTS = ['www.gutenberg.org', 'gutenberg.org'];
const MAX_RDF_BYTES = 2 * 1024 * 1024;
const BATCH_NOTE = 10;
const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" };

const FORMATS = [
  { suffix: '.epub.noimages', key: 'epub-small', label: 'EPUB, no images', ext: '.epub', rank: 1 },
  { suffix: '.epub3.images', key: 'epub3', label: 'EPUB 3 with images', ext: '.epub', rank: 2 },
  { suffix: '.epub.images', key: 'epub', label: 'EPUB with images', ext: '.epub', rank: 3 },
  { suffix: '.kf8.images', key: 'kf8', label: 'Kindle (KF8)', ext: '.azw3', rank: 4 },
  { suffix: '.kindle.images', key: 'kindle', label: 'Kindle (older)', ext: '.mobi', rank: 5 },
  { suffix: '.txt.utf-8', key: 'txt', label: 'Plain text (UTF-8)', ext: '.txt', rank: 6 },
  { suffix: '.html.images', key: 'html', label: 'HTML with images', ext: '.html', rank: 7 },
];

function match(url) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  if (!HOSTS.includes(u.hostname.toLowerCase())) return null;
  const m = /^\/ebooks\/(\d{1,7})\/?$/.exec(u.pathname);
  if (!m) return null;
  const id = Number(m[1]);
  return { site: 'gutenberg', id, lookup: `${u.protocol}//${u.host}/ebooks/${id}.rdf`, page: `${u.protocol}//${u.host}/ebooks/${id}` };
}

function decode(v) {
  return String(v || '')
    .replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, '$1')
    .replace(/<[^>]*>/g, ' ')
    .replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, e) => {
      if (e[0] === '#') {
        const n = e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
        return Number.isFinite(n) && n > 0 && n < 0x110000 ? String.fromCodePoint(n) : '';
      }
      return ENTITIES[e.toLowerCase()] !== undefined ? ENTITIES[e.toLowerCase()] : m;
    })
    .replace(/[\x00-\x1f\x7f]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function first(block, name) {
  const m = new RegExp(`<${name}(?:\\s[^>]*)?>([\\s\\S]*?)<\\/${name}\\s*>`, 'i').exec(block);
  return m ? m[1] : '';
}

function all(block, name) {
  return [...String(block).matchAll(new RegExp(`<${name}(?:\\s[^>]*)?>([\\s\\S]*?)<\\/${name}\\s*>`, 'gi'))].map((m) => m[1]);
}

function formatOf(url) {
  const lower = url.toLowerCase();
  return FORMATS.find((f) => lower.endsWith(f.suffix)) || null;
}

function parseRdf(xml, lookupUrl) {
  const text = String(xml || '');
  if (!/<rdf:RDF[\s>]/.test(text.slice(0, 4096))) return { error: 'not a Project Gutenberg catalogue record' };
  const book = first(text, 'pgterms:ebook');
  if (!book) return { error: 'the catalogue record has no book' };
  const title = decode(first(book, 'dcterms:title')).slice(0, 300) || 'Untitled';
  const authors = all(book, 'dcterms:creator').map((c) => decode(first(c, 'pgterms:name'))).filter(Boolean).slice(0, 10);
  const language = decode(first(first(book, 'dcterms:language'), 'rdf:value')).slice(0, 20);
  const rights = decode(first(book, 'dcterms:rights')).slice(0, 300);
  const idm = /rdf:about="ebooks\/(\d+)"/.exec(text);
  const formats = [];
  for (const m of text.matchAll(/<pgterms:file\s+rdf:about="([^"]+)"\s*>([\s\S]*?)<\/pgterms:file\s*>/gi)) {
    const f = formatOf(m[1]);
    if (!f) continue;
    let url;
    try {
      url = new URL(decode(m[1]), lookupUrl).href;
    } catch {
      continue;
    }
    const link = P.normalizeLink(url);
    if (link.error) continue;
    let host = '';
    try {
      host = new URL(link.url).hostname.toLowerCase();
    } catch {
      continue;
    }
    if (!HOSTS.includes(host)) continue;
    if (formats.some((x) => x.key === f.key)) continue;
    const size = Number(decode(first(m[2], 'dcterms:extent')));
    formats.push({ key: f.key, label: f.label, ext: f.ext, url: link.url, size: Number.isSafeInteger(size) && size > 0 ? size : 0, rank: f.rank });
  }
  formats.sort((a, b) => a.rank - b.rank);
  return {
    site: 'gutenberg',
    id: idm ? Number(idm[1]) : 0,
    title,
    authors,
    language,
    rights,
    formats: formats.map(({ rank, ...rest }) => rest),
    chapters: [],
  };
}

function bookName(book, ext) {
  const who = book.authors && book.authors.length ? book.authors[0] : '';
  let stem = [who, book.title].filter(Boolean).join(' - ').replace(/[\\/:*?"<>|]/g, '_');
  if (stem.length > 140 - ext.length) stem = stem.slice(0, 140 - ext.length).trim();
  return Q.safeFileName(`${stem}${ext}`);
}

function credit(book, source) {
  return [
    `${book.title}`,
    book.authors.length ? `by ${book.authors.join('; ')}` : '',
    '',
    `Project Gutenberg eBook #${book.id}`,
    `Source: ${source}`,
    book.language ? `Language: ${book.language}` : '',
    `Rights: ${book.rights || 'see the source page'}`,
    '',
    'This eBook is from Project Gutenberg (www.gutenberg.org). Its texts are free of',
    'copyright in the United States; check the laws of your own country before using',
    'one elsewhere. If you share the file with the Project Gutenberg name and licence',
    'in it, keep them as they are; the full licence is at www.gutenberg.org/license.',
    '',
  ].filter((l, i, a) => l !== '' || a[i - 1] !== '').join('\n');
}

module.exports = { HOSTS, MAX_RDF_BYTES, BATCH_NOTE, FORMATS, match, decode, parseRdf, formatOf, bookName, credit };
