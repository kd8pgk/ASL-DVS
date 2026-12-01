const P = require('./policy');
const Q = require('./quarantine');

const HOSTS = ['librivox.org', 'www.librivox.org'];
const FILE_HOSTS = ['archive.org', 'www.archive.org'];
const MAX_JSON_BYTES = 2 * 1024 * 1024;
const MAX_PAGE_BYTES = 2 * 1024 * 1024;
const MAX_CHAPTERS = 500;
const RESERVED = new Set(['api', 'rss', 'search', 'reader', 'author', 'group', 'genre', 'pages', 'forum', 'wp-content', 'wp-admin', 'wp-login.php', 'category', 'tag']);

function api(base, id) {
  return `${base}/api/feed/audiobooks/?id=${id}&format=json&extended=1`;
}

function match(url) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  if (!HOSTS.includes(u.hostname.toLowerCase())) return null;
  const base = `${u.protocol}//${u.host}`;
  const parts = u.pathname.split('/').filter(Boolean);
  if (parts.length !== 1 || RESERVED.has(parts[0].toLowerCase()) || !/^[a-z0-9][a-z0-9-]{2,200}$/i.test(parts[0])) return null;
  return { site: 'librivox', id: 0, lookupPage: `${base}/${parts[0]}/`, base, page: `${base}/${parts[0]}/` };
}

function idFromPage(html, base) {
  const esc = base.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/^https?/, 'https?');
  const m = new RegExp(`(?:${esc}|^|["'\\s])/rss/(\\d{1,7})(?:[/"'\\s?#]|$)`, 'm').exec(String(html || ''));
  return m ? Number(m[1]) : 0;
}

function text(v, max) {
  return typeof v === 'string' || typeof v === 'number' ? String(v).replace(/[\x00-\x1f\x7f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, max) : '';
}

function fileLink(v, okHosts) {
  const n = P.normalizeLink(text(v, 4096));
  if (n.error) return '';
  try {
    const h = new URL(n.url).hostname.toLowerCase();
    if (!okHosts.some((x) => h === x || h.endsWith(`.${x}`))) return '';
  } catch {
    return '';
  }
  return n.url;
}

function secs(v) {
  const s = text(v, 20);
  if (/^\d+$/.test(s)) return Number(s);
  const m = /^(?:(\d+):)?(\d{1,2}):(\d{1,2})$/.exec(s);
  return m ? (Number(m[1] || 0) * 3600) + (Number(m[2]) * 60) + Number(m[3]) : 0;
}

function parseApi(body, okHosts = FILE_HOSTS) {
  let data;
  try {
    data = JSON.parse(String(body || ''));
  } catch {
    return { error: 'LibriVox did not answer with a book record' };
  }
  const b = data && Array.isArray(data.books) ? data.books[0] : null;
  if (!b || typeof b !== 'object') return { error: 'LibriVox has no such book' };
  const authors = (Array.isArray(b.authors) ? b.authors : []).map((a) => text([a && a.first_name, a && a.last_name].filter(Boolean).join(' '), 120)).filter(Boolean).slice(0, 10);
  const chapters = [];
  for (const s of Array.isArray(b.sections) ? b.sections.slice(0, MAX_CHAPTERS) : []) {
    if (!s || typeof s !== 'object') continue;
    const url = fileLink(s.listen_url, okHosts);
    if (!url) continue;
    const readers = (Array.isArray(s.readers) ? s.readers : []).map((r) => text(r && r.display_name, 120)).filter(Boolean).slice(0, 5);
    chapters.push({ number: Number(text(s.section_number, 6)) || chapters.length + 1, title: text(s.title, 200) || `Section ${chapters.length + 1}`, url, seconds: secs(s.playtime), readers });
  }
  chapters.sort((x, y) => x.number - y.number);
  const zip = fileLink(b.url_zip_file, okHosts);
  const formats = [];
  if (chapters.length) formats.push({ key: 'chapters', label: `Chapter by chapter (${chapters.length} MP3 files)`, ext: '.mp3', url: '', size: 0 });
  if (zip) formats.push({ key: 'zip', label: 'Whole book (one ZIP of MP3s)', ext: '.zip', url: zip, size: 0 });
  return {
    site: 'librivox',
    id: Number(text(b.id, 10)) || 0,
    title: text(b.title, 300) || 'Untitled',
    authors,
    language: text(b.language, 40),
    rights: 'LibriVox recordings are in the public domain.',
    totalSeconds: secs(b.totaltimesecs) || secs(b.totaltime),
    source: fileLink(b.url_librivox, HOSTS) || '',
    formats,
    chapters,
  };
}

function stem(book) {
  const who = book.authors && book.authors.length ? book.authors[0] : '';
  return [who, book.title].filter(Boolean).join(' - ').replace(/[\\/:*?"<>|]/g, '_');
}

function zipName(book) {
  let s = stem(book);
  if (s.length > 136) s = s.slice(0, 136).trim();
  return Q.safeFileName(`${s}.zip`);
}

function chapterName(book, ch) {
  const width = Math.max(2, String(book.chapters.length).length);
  const n = String(ch.number).padStart(width, '0');
  let s = `${stem(book)} - ${n} - ${String(ch.title).replace(/[\\/:*?"<>|]/g, '_')}`;
  if (s.length > 136) s = s.slice(0, 136).trim();
  return Q.safeFileName(`${s}.mp3`);
}

function credit(book) {
  const readers = [...new Set(book.chapters.flatMap((c) => c.readers))];
  return [
    `${book.title}`,
    book.authors.length ? `by ${book.authors.join('; ')}` : '',
    '',
    `LibriVox recording #${book.id}`,
    book.source ? `Source: ${book.source}` : '',
    book.language ? `Language: ${book.language}` : '',
    readers.length ? `Read by: ${readers.join(', ')}` : '',
    '',
    'LibriVox recordings are in the public domain: free to listen to, copy and share.',
    'Thank you to the volunteers who read this book.',
    '',
  ].filter((l, i, a) => l !== '' || a[i - 1] !== '').join('\n');
}

module.exports = { HOSTS, FILE_HOSTS, MAX_JSON_BYTES, MAX_PAGE_BYTES, MAX_CHAPTERS, api, match, idFromPage, parseApi, chapterName, zipName, credit };
