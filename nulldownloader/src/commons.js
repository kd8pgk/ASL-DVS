const P = require('./policy');
const Q = require('./quarantine');
const G = require('./gutenberg');

const HOSTS = ['commons.wikimedia.org', 'commons.m.wikimedia.org'];
const FILE_HOSTS = ['upload.wikimedia.org'];
const MAX_JSON_BYTES = 1024 * 1024;
const SCALED_WIDTH = 1280;

function match(url) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  if (!HOSTS.includes(u.hostname.toLowerCase())) return null;
  let title = '';
  try {
    if (u.pathname.startsWith('/wiki/')) title = decodeURIComponent(u.pathname.slice(6));
    else if (u.pathname === '/w/index.php') title = u.searchParams.get('title') || '';
  } catch {
    return null;
  }
  title = title.replace(/_/g, ' ').trim();
  const m = /^(?:file|image):\s*(.+)$/i.exec(title);
  if (!m || m[1].length > 240 || /[#<>[\]{}|\x00-\x1f]/.test(m[1])) return null;
  const name = m[1];
  const base = `${u.protocol}//${u.hostname.toLowerCase() === 'commons.m.wikimedia.org' ? `commons.wikimedia.org${u.port ? `:${u.port}` : ''}` : u.host}`;
  const lookup = `${base}/w/api.php?action=query&format=json&formatversion=2&prop=imageinfo&iiprop=url%7Csize%7Cmime%7Cextmetadata&iiurlwidth=${SCALED_WIDTH}&titles=${encodeURIComponent(`File:${name}`)}`;
  return { site: 'commons', id: 0, name, lookup, page: `${base}/wiki/${encodeURIComponent(`File:${name}`.replace(/ /g, '_'))}`, base };
}

function meta(ext, key, max) {
  const v = ext && ext[key] && typeof ext[key] === 'object' ? ext[key].value : '';
  return G.decode(typeof v === 'string' || typeof v === 'number' ? String(v).replace(/&nbsp;|&#160;/gi, ' ') : '').slice(0, max);
}

function fileLink(v, okHosts) {
  const n = P.normalizeLink(typeof v === 'string' ? v : '');
  if (n.error) return '';
  try {
    const h = new URL(n.url).hostname.toLowerCase();
    return okHosts.includes(h) ? n.url : '';
  } catch {
    return '';
  }
}

function num(v) {
  return Number.isSafeInteger(v) && v > 0 ? v : 0;
}

function parseApi(body, okHosts = FILE_HOSTS) {
  let data;
  try {
    data = JSON.parse(String(body || ''));
  } catch {
    return { error: 'Wikimedia Commons did not answer with a file record' };
  }
  const pages = data && data.query && Array.isArray(data.query.pages) ? data.query.pages : [];
  const p = pages[0];
  if (!p || typeof p !== 'object' || p.missing || p.invalid) return { error: 'Wikimedia Commons has no file with that name' };
  const info = Array.isArray(p.imageinfo) ? p.imageinfo[0] : null;
  if (!info || typeof info !== 'object') return { error: 'Wikimedia Commons has no file with that name' };
  const ext = info.extmetadata && typeof info.extmetadata === 'object' ? info.extmetadata : {};
  const name = String(p.title || '').replace(/^File:/i, '').slice(0, 240) || 'file';
  const dot = (/\.[A-Za-z0-9]{2,5}$/.exec(name) || [''])[0].toLowerCase();
  const formats = [];
  const width = num(info.width);
  const height = num(info.height);
  const mime = String(info.mime || '').slice(0, 60);
  const original = fileLink(info.url, okHosts);
  if (original) formats.push({ key: 'original', label: `Original file${width && height ? `, ${width} × ${height}` : ''}${mime ? `, ${mime}` : ''}`.slice(0, 80), ext: dot, url: original, size: num(info.size) });
  const thumb = fileLink(info.thumburl, okHosts);
  const tw = num(info.thumbwidth);
  if (thumb && tw && width && tw < width && /^image\//.test(mime)) {
    const tdot = (/\.[A-Za-z0-9]{2,5}$/.exec(new URL(thumb).pathname) || [dot])[0].toLowerCase();
    formats.push({ key: 'scaled', label: `Smaller copy, ${tw} × ${num(info.thumbheight) || '?'}`, ext: tdot, url: thumb, size: 0 });
  }
  const artist = meta(ext, 'Artist', 200);
  const licence = meta(ext, 'LicenseShortName', 120) || meta(ext, 'UsageTerms', 200);
  return {
    site: 'commons',
    id: 0,
    title: meta(ext, 'ObjectName', 300) || name.replace(/\.[A-Za-z0-9]{2,5}$/, ''),
    fileName: name,
    authors: artist ? [artist] : [],
    language: '',
    licence,
    licenceUrl: fileLink(meta(ext, 'LicenseUrl', 400), ['creativecommons.org', 'www.gnu.org', 'opensource.org', 'en.wikipedia.org', 'commons.wikimedia.org']) || '',
    creditLine: meta(ext, 'Credit', 300),
    attribution: meta(ext, 'AttributionRequired', 10).toLowerCase() === 'true',
    rights: licence ? `Licence: ${licence}` : 'See the file page for its licence.',
    source: fileLink(info.descriptionurl, ['commons.wikimedia.org']) || '',
    formats: formats.sort((a, b) => (a.key === 'scaled' ? -1 : 0) - (b.key === 'scaled' ? -1 : 0)),
    chapters: [],
  };
}

function fileName(book, f) {
  const base = book.fileName.replace(/\.[A-Za-z0-9]{2,5}$/, '').replace(/[\\/:*?"<>|]/g, '_').slice(0, 120);
  return Q.safeFileName(`${base}${f.key === 'scaled' ? ' (smaller)' : ''}${f.ext}`);
}

function credit(book) {
  return [
    `${book.title}`,
    book.authors.length ? `by ${book.authors.join('; ')}` : '',
    '',
    `Wikimedia Commons file: ${book.fileName}`,
    book.source ? `Source: ${book.source}` : '',
    book.licence ? `Licence: ${book.licence}${book.licenceUrl ? ` (${book.licenceUrl})` : ''}` : '',
    book.creditLine ? `Credit: ${book.creditLine}` : '',
    '',
    'Files on Wikimedia Commons are free to use under the licence above.',
    book.attribution ? 'This licence asks you to credit the author and name the licence when you share the file.' : 'Check the licence for what it asks when you share the file.',
    '',
  ].filter((l, i, a) => l !== '' || a[i - 1] !== '').join('\n');
}

module.exports = { HOSTS, FILE_HOSTS, MAX_JSON_BYTES, SCALED_WIDTH, match, parseApi, fileName, credit };
