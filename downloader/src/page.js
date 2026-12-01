const path = require('node:path');

function displayOf(url) {
  const u = new URL(url);
  let pathname = u.pathname;
  try {
    pathname = decodeURIComponent(pathname);
  } catch {}
  pathname = pathname.replace(/[\x00-\x1f\x7f]/g, '?');
  const name = path.posix.basename(pathname) || pathname;
  return { name: name.slice(0, 140), path: pathname.slice(0, 300), host: u.host };
}

const MAX_PAGE_BYTES = 2 * 1024 * 1024;
const MAX_LINKS = 200;
const PAGE_TYPES = ['text/html', 'application/xhtml+xml'];
const PAGE_EXTS = new Set(['', 'html', 'htm', 'xhtml', 'shtml', 'php', 'asp', 'aspx', 'jsp', 'cgi', 'pl', 'cfm', 'do', 'action']);
const FILE_EXTS = new Set([
  'pdf', 'epub', 'mobi', 'txt', 'csv', 'json', 'xml', 'md', 'rtf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'odt', 'ods', 'odp',
  'zip', 'gz', 'tgz', 'xz', 'txz', 'bz2', 'tbz2', 'zst', '7z', 'rar', 'tar', 'lz', 'lzma', 'cab',
  'iso', 'img', 'dmg', 'vhd', 'vhdx', 'qcow2', 'raw',
  'exe', 'msi', 'deb', 'rpm', 'apk', 'appimage', 'flatpak', 'snap', 'jar', 'run', 'sh', 'bin', 'pkg',
  'mp3', 'wav', 'flac', 'ogg', 'oga', 'opus', 'm4a', 'aac', 'wma',
  'mp4', 'm4v', 'mkv', 'webm', 'avi', 'mov', 'mpg', 'mpeg', 'wmv', 'flv', 'ts',
  'jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'tif', 'tiff', 'svg', 'heic',
  'sig', 'asc', 'gpg', 'sha1', 'sha256', 'sha512', 'md5', 'torrent', 'ttf', 'otf', 'woff', 'woff2',
]);
const TAG_RE = /<\s*(a|area|base|img|source|video|audio|embed|object|track|link)\b([^>]*)>/gi;
const FEED_TYPES = ['application/rss+xml', 'application/atom+xml'];
const MAX_FEEDS = 10;
const ATTR_RE = /([a-z][a-z0-9_:-]*)\s*=\s*("([^"]*)"|'([^']*)'|([^\s"'=<>`]+))/gi;
const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };

function isPage(type, size) {
  const t = String(type || '').split(';')[0].trim().toLowerCase();
  return PAGE_TYPES.includes(t) && size > 0 && size <= MAX_PAGE_BYTES;
}

function unescapeHtml(v) {
  return String(v).replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);?/gi, (m, e) => {
    if (e[0] === '#') {
      const n = e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
      return Number.isFinite(n) && n > 0 && n < 0x110000 ? String.fromCodePoint(n) : '';
    }
    return ENTITIES[e.toLowerCase()] !== undefined ? ENTITIES[e.toLowerCase()] : m;
  });
}

function attrsOf(text) {
  const out = {};
  for (const m of String(text).matchAll(ATTR_RE)) {
    const k = m[1].toLowerCase();
    if (!(k in out)) out[k] = unescapeHtml(m[3] !== undefined ? m[3] : m[4] !== undefined ? m[4] : m[5]);
  }
  return out;
}

function extOf(pathname) {
  const m = /\.([A-Za-z0-9]{1,9})$/.exec(String(pathname || ''));
  return m ? m[1].toLowerCase() : '';
}

function linksIn(html, pageUrl) {
  const text = String(html || '').replace(/<!--[\s\S]*?-->/g, '').replace(/<(script|style)\b[\s\S]*?<\/\1\s*>/gi, '');
  let base;
  try {
    base = new URL(pageUrl);
  } catch {
    return [];
  }
  const found = [];
  for (const m of text.matchAll(TAG_RE)) {
    const tag = m[1].toLowerCase();
    const a = attrsOf(m[2]);
    if (tag === 'base') {
      if (a.href) {
        try {
          const b = new URL(a.href, base);
          if (b.protocol === 'http:' || b.protocol === 'https:') base = b;
        } catch {}
      }
      continue;
    }
    if (tag === 'link') {
      const rel = String(a.rel || '').toLowerCase().split(/\s+/);
      if (a.href && rel.includes('alternate') && FEED_TYPES.includes(String(a.type || '').toLowerCase().trim())) {
        found.push({ href: a.href.trim(), tag: 'feed', named: '', title: String(a.title || '').slice(0, 200), base: base.href });
      }
      continue;
    }
    const raw = tag === 'a' || tag === 'area' ? a.href : tag === 'object' ? a.data : a.src;
    if (!raw) continue;
    found.push({ href: raw.trim(), tag, named: tag === 'a' && a.download !== undefined ? a.download : '', base: base.href });
  }
  return found;
}

function filesOn(html, pageUrl) {
  const seen = new Set();
  const files = [];
  const feeds = [];
  let others = 0;
  let self = '';
  try {
    const u = new URL(pageUrl);
    u.hash = '';
    self = u.href;
  } catch {
    return { files, feeds, others, total: 0 };
  }
  for (const l of linksIn(html, pageUrl)) {
    if (l.href.length > 4096) continue;
    let u;
    try {
      u = new URL(l.href, l.base);
    } catch {
      continue;
    }
    if ((u.protocol !== 'http:' && u.protocol !== 'https:') || u.username || u.password) continue;
    u.hash = '';
    const href = u.href;
    if (href === self || seen.has(href)) continue;
    seen.add(href);
    if (l.tag === 'feed') {
      if (feeds.length < MAX_FEEDS) feeds.push({ href, title: l.title || displayOf(href).name, host: u.host });
      continue;
    }
    const ext = extOf(u.pathname);
    const file = l.named !== '' || l.tag !== 'a' || FILE_EXTS.has(ext) || (!PAGE_EXTS.has(ext) && ext !== '');
    if (!file) {
      others += 1;
      continue;
    }
    const shown = displayOf(href);
    files.push({ href, name: shown.name, host: shown.host, ext, media: l.tag !== 'a' && l.tag !== 'area' });
  }
  const total = files.length;
  return { files: files.slice(0, MAX_LINKS), feeds, others, total };
}

module.exports = { MAX_PAGE_BYTES, MAX_LINKS, isPage, unescapeHtml, attrsOf, extOf, linksIn, filesOn, displayOf };
