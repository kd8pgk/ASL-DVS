const P = require('./policy');
const Q = require('./quarantine');

const HOSTS = ['archive.org', 'www.archive.org'];
const MAX_JSON_BYTES = 8 * 1024 * 1024;
const MAX_GROUPS = 24;
const MAX_FILES = 500;
const ID_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/;
const SKIP_FORMATS = new Set([
  'metadata', 'archive bittorrent', 'item tile', 'thumbnail', 'spectrogram', 'columbia peaks', 'item cdx index', 'item cdx meta-index',
  'warc cdx index', 'djvu xml', 'scandata', 'abbyy gz', 'abbyy xml', 'hocr', 'chocr', 'ocr page index', 'ocr search text', 'page numbers json',
  'single page processed jp2 zip', 'single page original jp2 tar', 'single page processed jp2 tar', 'single page library jp2 zip', 'json', 'activity json', 'storj upload log',
]);

function match(url) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  if (!HOSTS.includes(u.hostname.toLowerCase())) return null;
  const parts = u.pathname.split('/').filter(Boolean);
  if (parts.length < 2 || parts[0] !== 'details') return null;
  let id;
  try {
    id = decodeURIComponent(parts[1]);
  } catch {
    return null;
  }
  if (!ID_RE.test(id)) return null;
  const base = `${u.protocol}//${u.host}`;
  return { site: 'archive', id, lookup: `${base}/metadata/${id}`, page: `${base}/details/${id}`, base };
}

function text(v, max) {
  const one = Array.isArray(v) ? v.filter((x) => typeof x === 'string' || typeof x === 'number').join('; ') : v;
  return typeof one === 'string' || typeof one === 'number' ? String(one).replace(/<[^>]*>/g, ' ').replace(/[\x00-\x1f\x7f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, max) : '';
}

function list(v, max, each) {
  return (Array.isArray(v) ? v : [v]).map((x) => text(x, each)).filter(Boolean).slice(0, max);
}

function yes(v) {
  return v === true || String(v).toLowerCase() === 'true';
}

function size(v) {
  const n = Number(text(v, 20));
  return Number.isSafeInteger(n) && n > 0 ? n : 0;
}

function bytesText(n) {
  if (!n) return '';
  if (n >= 1024 ** 3) return `${(n / 1024 ** 3).toFixed(2)} GB`;
  if (n >= 1024 ** 2) return `${(n / 1024 ** 2).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(n / 1024))} KB`;
}

function fileUrl(base, id, name) {
  return `${base}/download/${encodeURIComponent(id)}/${name.split('/').map(encodeURIComponent).join('/')}`;
}

function parseMetadata(body, m) {
  let data;
  try {
    data = JSON.parse(String(body || ''));
  } catch {
    return { error: 'the Internet Archive did not answer with an item record' };
  }
  if (!data || typeof data !== 'object' || !data.metadata || typeof data.metadata !== 'object') return { error: 'the Internet Archive has no item with that name' };
  if (yes(data.is_dark)) return { error: 'this Internet Archive item is not available' };
  const md = data.metadata;
  if (yes(md['access-restricted-item']) || yes(data['access-restricted-item'])) return { error: 'this is a lending library item: the Internet Archive lends it only in its own reader, so Null Downloader leaves it alone' };
  const mediatype = text(md.mediatype, 40).toLowerCase();
  if (mediatype === 'collection') return { error: 'this is an Internet Archive collection: open one of its items and add that link' };
  const id = text(md.identifier, 100) || m.id;
  const groups = new Map();
  for (const f of Array.isArray(data.files) ? data.files : []) {
    if (!f || typeof f !== 'object') continue;
    const name = text(f.name, 400);
    const format = text(f.format, 80);
    if (!name || name.includes('..') || name.startsWith('/') || yes(f.private) || f.source === 'metadata') continue;
    if (!format || SKIP_FORMATS.has(format.toLowerCase()) || /_(meta|files)\.xml$|\.torrent$|^__ia_thumb\./i.test(name)) continue;
    const link = P.normalizeLink(fileUrl(m.base, id, name));
    if (link.error) continue;
    if (!groups.has(format)) groups.set(format, { format, original: false, files: [] });
    const g = groups.get(format);
    if (f.source === 'original') g.original = true;
    if (g.files.length < MAX_FILES) g.files.push({ url: link.url, name: name.split('/').pop(), path: name, size: size(f.size), seconds: Math.round(Number(text(f.length, 20)) || 0) });
  }
  const formats = [...groups.values()].map((g, i) => {
    g.files.sort((a, b) => a.path.localeCompare(b.path, 'en', { numeric: true }));
    const total = g.files.reduce((s, f) => s + f.size, 0);
    const ext = (/\.[A-Za-z0-9]{2,5}$/.exec(g.files[0].name) || [''])[0].toLowerCase();
    const label = `${g.format}${g.original ? ' (original)' : ''}${g.files.length > 1 ? `, ${g.files.length} files` : ''}`;
    return { key: `f${i + 1}`, label: label.slice(0, 80), ext, url: g.files.length === 1 ? g.files[0].url : '', size: total, files: g.files.map(({ path: p, ...rest }) => rest) };
  });
  formats.sort((a, b) => (a.size || Infinity) - (b.size || Infinity));
  const licence = text(md.licenseurl, 300);
  return {
    site: 'archive',
    id: 0,
    ident: id,
    title: text(md.title, 300) || id,
    authors: list(md.creator, 10, 120),
    language: list(md.language, 3, 20).join(', '),
    date: text(md.date, 40),
    licence,
    rights: text(md.rights, 300) || (licence ? `Licence: ${licence}` : 'See the item page for its rights.'),
    source: m.page,
    formats: formats.slice(0, MAX_GROUPS),
    chapters: [],
  };
}

function stem(book) {
  const who = book.authors && book.authors.length ? book.authors[0] : '';
  return [who, book.title].filter(Boolean).join(' - ').replace(/[\\/:*?"<>|]/g, '_');
}

function fileName(book, f, file) {
  if (f.files.length === 1) {
    let s = stem(book);
    if (s.length > 136 - f.ext.length) s = s.slice(0, 136 - f.ext.length).trim();
    return Q.safeFileName(`${s}${(/\.[A-Za-z0-9]{2,5}$/.exec(file.name) || [''])[0]}`);
  }
  let s = `${stem(book)} - ${file.name.replace(/[\\/:*?"<>|]/g, '_')}`;
  if (s.length > 140) s = `${s.slice(0, 120).trim()} - ${file.name.slice(-18)}`;
  return Q.safeFileName(s);
}

function credit(book) {
  return [
    `${book.title}`,
    book.authors.length ? `by ${book.authors.join('; ')}` : '',
    '',
    `Internet Archive item ${book.ident}`,
    `Source: ${book.source}`,
    book.date ? `Date: ${book.date}` : '',
    book.language ? `Language: ${book.language}` : '',
    book.licence ? `Licence: ${book.licence}` : '',
    `Rights: ${book.rights}`,
    '',
    'This file is from the Internet Archive (archive.org). Check the item\'s licence or',
    'rights above before you share it or use it elsewhere.',
    '',
  ].filter((l, i, a) => l !== '' || a[i - 1] !== '').join('\n');
}

module.exports = { HOSTS, MAX_JSON_BYTES, MAX_GROUPS, MAX_FILES, SKIP_FORMATS, match, parseMetadata, fileName, credit, bytesText };
