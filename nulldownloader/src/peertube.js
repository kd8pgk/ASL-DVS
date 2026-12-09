const P = require('./policy');
const Q = require('./quarantine');

const MAX_JSON_BYTES = 2 * 1024 * 1024;
const MAX_FILES = 20;
const SHORT_RE = /^[1-9A-HJ-NP-Za-km-z]{16,24}$/;
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function match(url) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  if (u.search) return null;
  const parts = u.pathname.split('/').filter(Boolean);
  let id = '';
  if (parts.length === 2 && parts[0] === 'w' && (SHORT_RE.test(parts[1]) || UUID_RE.test(parts[1]))) id = parts[1];
  else if (parts.length === 3 && parts[0] === 'videos' && parts[1] === 'watch' && (UUID_RE.test(parts[2]) || SHORT_RE.test(parts[2]))) id = parts[2];
  if (!id) return null;
  const base = `${u.protocol}//${u.host}`;
  return { site: 'peertube', id: 0, video: id, lookup: `${base}/api/v1/videos/${id}`, page: `${base}/w/${id}`, base };
}

function text(v, max) {
  return typeof v === 'string' || typeof v === 'number' ? String(v).replace(/[\x00-\x1f\x7f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, max) : '';
}

function looksLikeVideo(data) {
  return Boolean(data && typeof data === 'object' && typeof data.uuid === 'string' && UUID_RE.test(data.uuid) && typeof data.name === 'string' && (Array.isArray(data.files) || Array.isArray(data.streamingPlaylists)));
}

function fileLink(v, base) {
  const n = P.normalizeLink(text(v, 4096));
  if (n.error) return '';
  if (!n.secure && !base.startsWith('http:')) return '';
  return n.url;
}

function parseVideo(body, m) {
  let data;
  try {
    data = JSON.parse(String(body || ''));
  } catch {
    return { notSite: true };
  }
  if (!looksLikeVideo(data)) return { notSite: true };
  if (data.isLive === true) return { error: 'this PeerTube video is a live stream, which is not downloaded' };
  if (data.downloadEnabled === false) return { error: 'the owner of this PeerTube video turned downloads off, so Null Downloader leaves it alone' };
  const found = new Map();
  const add = (list, kind) => {
    for (const f of Array.isArray(list) ? list : []) {
      if (!f || typeof f !== 'object') continue;
      const url = fileLink(f.fileDownloadUrl || f.fileUrl, m.base);
      if (!url) continue;
      const res = f.resolution && typeof f.resolution === 'object' ? f.resolution : {};
      const rid = Number.isSafeInteger(res.id) && res.id >= 0 ? res.id : -1;
      if (rid < 0 || found.has(rid)) continue;
      const ext = (/\.[A-Za-z0-9]{2,5}$/.exec(new URL(url).pathname) || ['.mp4'])[0].toLowerCase();
      const size = Number.isSafeInteger(f.size) && f.size > 0 ? f.size : 0;
      const label = text(res.label, 30) || (rid === 0 ? 'Audio only' : `${rid}p`);
      found.set(rid, { key: `r${rid}`, label: `${label} (${ext.slice(1).toUpperCase()}${kind === 'hls' ? ', from the stream' : ''})`, ext, url, size });
    }
  };
  add(data.files, 'web');
  for (const pl of Array.isArray(data.streamingPlaylists) ? data.streamingPlaylists : []) if (pl && typeof pl === 'object') add(pl.files, 'hls');
  const formats = [...found.values()].sort((a, b) => (a.size || Infinity) - (b.size || Infinity)).slice(0, MAX_FILES);
  const account = data.account && typeof data.account === 'object' ? data.account : {};
  const channel = data.channel && typeof data.channel === 'object' ? data.channel : {};
  const who = text(channel.displayName, 120) || text(account.displayName, 120) || text(account.name, 120);
  const licence = data.licence && typeof data.licence === 'object' ? text(data.licence.label, 120) : '';
  const language = data.language && typeof data.language === 'object' ? text(data.language.label, 40) : '';
  const shortId = text(data.shortUUID, 30);
  return {
    site: 'peertube',
    id: 0,
    title: text(data.name, 300) || 'Video',
    authors: who ? [who] : [],
    language,
    licence,
    rights: licence ? `Licence: ${licence}` : 'No licence is given; check with the owner before sharing it.',
    totalSeconds: Number.isSafeInteger(data.duration) && data.duration > 0 ? data.duration : 0,
    source: `${m.base}/w/${SHORT_RE.test(shortId) ? shortId : data.uuid}`,
    formats,
    chapters: [],
  };
}

function fileName(book, f) {
  const who = book.authors && book.authors.length ? book.authors[0] : '';
  const res = f.label.replace(/\s*\(.*$/, '');
  let s = [who, book.title].filter(Boolean).join(' - ').replace(/[\\/:*?"<>|]/g, '_');
  if (s.length > 120) s = s.slice(0, 120).trim();
  return Q.safeFileName(`${s} (${res})${f.ext}`);
}

function credit(book) {
  return [
    `${book.title}`,
    book.authors.length ? `by ${book.authors.join('; ')}` : '',
    '',
    `PeerTube video`,
    `Source: ${book.source}`,
    book.language ? `Language: ${book.language}` : '',
    `Rights: ${book.rights}`,
    '',
    'Downloaded from a PeerTube server where the owner allows downloads. Check the',
    'licence above before you share it.',
    '',
  ].filter((l, i, a) => l !== '' || a[i - 1] !== '').join('\n');
}

module.exports = { MAX_JSON_BYTES, MAX_FILES, match, looksLikeVideo, parseVideo, fileName, credit };
