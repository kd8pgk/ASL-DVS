const Q = require('./quarantine');
const G = require('./gutenberg');

const API_HOST = 'commons.wikimedia.org';
const FILE_HOST = 'upload.wikimedia.org';
const MAX_JSON_BYTES = 512 * 1024;
const USER_AGENT = 'NullDownloader (https://github.com/kd8pgk/ASL-DVS)';

function api(title) {
  const q = new URLSearchParams({
    action: 'query',
    titles: title,
    prop: 'imageinfo',
    iiprop: 'url|size|mime|extmetadata',
    iiextmetadatafilter: 'LicenseShortName|LicenseUrl|Artist|ObjectName',
    format: 'json',
    formatversion: '2',
  });
  return `https://${API_HOST}/w/api.php?${q}`;
}

function match(url) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  if (u.protocol !== 'https:' || u.hostname.toLowerCase() !== API_HOST) return null;
  const m = /^\/wiki\/File:([^/]+)$/i.exec(u.pathname);
  if (!m) return null;
  let name;
  try {
    name = `File:${decodeURIComponent(m[1])}`;
  } catch {
    return null;
  }
  if (name.length > 260 || /[\x00-\x1f\x7f]/.test(name)) return null;
  return { site: 'commons', id: 0, title: name, lookup: api(name), page: `https://${API_HOST}/wiki/${encodeURIComponent(name).replace(/%3A/g, ':')}` };
}

function isWikimedia(url) {
  try {
    const h = new URL(url).hostname.toLowerCase();
    return h === API_HOST || h === FILE_HOST;
  } catch {
    return false;
  }
}

function requestHeaders(url, headers) {
  const out = { ...(headers || {}) };
  if (isWikimedia(url)) out['User-Agent'] = USER_AGENT;
  return out;
}

function fileUrl(v) {
  try {
    const u = new URL(String(v || ''));
    if (u.protocol !== 'https:' || u.hostname.toLowerCase() !== FILE_HOST) return '';
    return u.href;
  } catch {
    return '';
  }
}

function clean(v, max) {
  return typeof v === 'string' ? G.decode(v).slice(0, max) : '';
}

function parse(body, page) {
  let data;
  try {
    data = JSON.parse(String(body || ''));
  } catch {
    return { error: 'Wikimedia Commons did not answer with a file record' };
  }
  const p = data && data.query && Array.isArray(data.query.pages) ? data.query.pages[0] : null;
  if (!p || p.missing || p.invalid) return { error: 'Wikimedia Commons has no file with that name' };
  const info = Array.isArray(p.imageinfo) ? p.imageinfo[0] : null;
  if (!info || typeof info !== 'object') return { error: 'Wikimedia Commons has no file information for this name' };
  const meta = info.extmetadata && typeof info.extmetadata === 'object' ? info.extmetadata : {};
  const field = (k) => clean(meta[k] && meta[k].value, 300);
  const fileName = clean(p.title, 260) || 'File';
  const bare = fileName.replace(/^File:/, '');
  const title = field('ObjectName') || bare;
  const artist = field('Artist');
  const license = field('LicenseShortName');
  const url = fileUrl(info.url);
  const size = Number.isSafeInteger(info.size) && info.size > 0 ? info.size : 0;
  const formats = url ? [{ key: 'original', label: `Original file${typeof info.mime === 'string' ? ` (${info.mime.slice(0, 60)})` : ''}`, ext: extOf(url), url, size }] : [];
  return {
    site: 'commons',
    id: Number(p.pageid) || 0,
    title,
    authors: artist ? [artist] : [],
    language: '',
    rights: license || 'Licence not stated on the file page',
    source: page,
    fileName: bare,
    formats,
    chapters: [],
  };
}

function extOf(url) {
  const m = /\.([a-z0-9]{1,6})$/i.exec(new URL(url).pathname);
  return m ? `.${m[1].toLowerCase()}` : '';
}

function fileName(book) {
  return Q.safeFileName(book.fileName || book.title);
}

function lines(list) {
  return list.filter((l, i, a) => l !== '' || a[i - 1] !== '').join('\n');
}

function credit(book, source) {
  return lines([
    book.title,
    book.authors.length ? `by ${book.authors.join('; ')}` : '',
    '',
    'Wikimedia Commons',
    `File: ${book.fileName}`,
    `Source: ${source}`,
    `Licence: ${book.rights}`,
    '',
    'This file is from Wikimedia Commons (commons.wikimedia.org). Check the licence and',
    'attribution on its file page before you reuse it; the licence above is as the file',
    'page states it.',
    '',
  ]);
}

module.exports = { API_HOST, FILE_HOST, MAX_JSON_BYTES, USER_AGENT, api, match, isWikimedia, requestHeaders, parse, fileName, credit };
