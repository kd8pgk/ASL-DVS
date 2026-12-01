const path = require('node:path');
const P = require('./policy');
const Q = require('./quarantine');

const MAX_FEED_BYTES = 5 * 1024 * 1024;
const MAX_EPISODES = 500;
const FEED_TYPES = ['application/rss+xml', 'application/atom+xml', 'application/xml', 'text/xml', 'application/rdf+xml'];
const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };
const EXT_OF_TYPE = {
  'audio/mpeg': '.mp3',
  'audio/mp3': '.mp3',
  'audio/x-m4a': '.m4a',
  'audio/m4a': '.m4a',
  'audio/mp4': '.m4a',
  'audio/aac': '.aac',
  'audio/ogg': '.ogg',
  'audio/opus': '.opus',
  'audio/flac': '.flac',
  'audio/wav': '.wav',
  'audio/x-wav': '.wav',
  'video/mp4': '.mp4',
  'video/x-m4v': '.m4v',
  'video/webm': '.webm',
  'video/quicktime': '.mov',
  'application/pdf': '.pdf',
};
const MONTHS = { jan: 0, feb: 1, mar: 2, apr: 3, may: 4, jun: 5, jul: 6, aug: 7, sep: 8, oct: 9, nov: 10, dec: 11 };

function looksLikeFeed(type, head) {
  const t = String(type || '').split(';')[0].trim().toLowerCase();
  const text = String(head || '').replace(/^﻿/, '').trimStart().slice(0, 2048);
  const start = text.replace(/^<\?xml[^>]*\?>\s*/i, '').replace(/^(<!--[\s\S]*?-->\s*)+/, '');
  const root = /^<(rss|feed|rdf:RDF)[\s>]/i.test(start);
  if (!root) return false;
  return FEED_TYPES.includes(t) || t === '' || t === 'text/plain' || t === 'application/octet-stream' || t === 'text/html';
}

function decode(v) {
  let s = String(v || '');
  const cdata = [];
  s = s.replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, (m, c) => {
    cdata.push(c);
    return `\u0000${cdata.length - 1}\u0000`;
  });
  s = s.replace(/<[^>]*>/g, ' ');
  s = s.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, e) => {
    if (e[0] === '#') {
      const n = e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
      return Number.isFinite(n) && n > 0 && n < 0x110000 ? String.fromCodePoint(n) : '';
    }
    return ENTITIES[e.toLowerCase()] !== undefined ? ENTITIES[e.toLowerCase()] : m;
  });
  s = s.replace(/\u0000(\d+)\u0000/g, (m, i) => cdata[Number(i)].replace(/<[^>]*>/g, ' '));
  return s.replace(/[\x00-\x1f\x7f]/g, ' ').replace(/\s+/g, ' ').trim();
}

function attrs(text) {
  const out = {};
  for (const m of String(text || '').matchAll(/([a-zA-Z_:][\w:.-]*)\s*=\s*("([^"]*)"|'([^']*)')/g)) {
    const k = m[1].toLowerCase();
    if (!(k in out)) out[k] = decode(m[3] !== undefined ? m[3] : m[4]);
  }
  return out;
}

function tag(block, name) {
  const re = new RegExp(`<${name}(?:\\s[^>]*)?>([\\s\\S]*?)<\\/${name}\\s*>`, 'i');
  const m = re.exec(block);
  return m ? decode(m[1]) : '';
}

function selfClosing(block, name) {
  const re = new RegExp(`<${name}\\b([^>]*?)\\/?>`, 'gi');
  return [...block.matchAll(re)].map((m) => attrs(m[1]));
}

function parseDate(v) {
  const s = String(v || '').trim();
  if (!s) return '';
  let t = Date.parse(s);
  if (Number.isNaN(t)) {
    const m = /(\d{1,2})\s+([A-Za-z]{3})[a-z]*\s+(\d{4})/.exec(s);
    if (m && MONTHS[m[2].toLowerCase()] !== undefined) t = Date.UTC(Number(m[3]), MONTHS[m[2].toLowerCase()], Number(m[1]));
  }
  if (Number.isNaN(t)) return '';
  const d = new Date(t);
  if (d.getUTCFullYear() < 1990 || d.getUTCFullYear() > 2200) return '';
  return d.toISOString().slice(0, 10);
}

function parseDuration(v) {
  const s = String(v || '').trim();
  if (/^\d+$/.test(s)) return Math.min(Number(s), 1e6);
  const m = /^(?:(\d+):)?(\d{1,2}):(\d{1,2})$/.exec(s);
  if (!m) return 0;
  return (Number(m[1] || 0) * 3600) + (Number(m[2]) * 60) + Number(m[3]);
}

function count(v) {
  const n = Number(String(v || '').trim());
  return Number.isSafeInteger(n) && n > 0 ? n : 0;
}

function webLink(raw, base) {
  if (!raw) return '';
  let u;
  try {
    u = new URL(String(raw).trim(), base);
  } catch {
    return '';
  }
  const n = P.normalizeLink(u.href);
  return n.error ? '' : n.url;
}

function parseFeed(xml, feedUrl) {
  const text = String(xml || '');
  const atom = /<feed[\s>]/i.test(text.slice(0, 4096)) && !/<rss[\s>]/i.test(text.slice(0, 4096));
  const blocks = atom ? [...text.matchAll(/<entry[\s>][\s\S]*?<\/entry\s*>/gi)].map((m) => m[0]) : [...text.matchAll(/<item[\s>][\s\S]*?<\/item\s*>/gi)].map((m) => m[0]);
  const head = text.slice(0, Math.max(0, text.search(atom ? /<entry[\s>]/i : /<item[\s>]/i))) || text;
  const title = (tag(head, 'title') || 'Feed').slice(0, 200);
  const episodes = [];
  const seen = new Set();
  let total = 0;
  for (const b of blocks) {
    let url = '';
    let type = '';
    let size = 0;
    if (atom) {
      const enc = selfClosing(b, 'link').find((l) => (l.rel || '').toLowerCase() === 'enclosure');
      if (enc) {
        url = webLink(enc.href, feedUrl);
        type = enc.type || '';
        size = count(enc.length);
      }
    } else {
      const enc = selfClosing(b, 'enclosure')[0];
      if (enc) {
        url = webLink(enc.url, feedUrl);
        type = enc.type || '';
        size = count(enc.length);
      }
      if (!url) {
        const media = selfClosing(b, 'media:content').find((m) => m.url);
        if (media) {
          url = webLink(media.url, feedUrl);
          type = media.type || '';
          size = count(media.filesize);
        }
      }
    }
    if (!url) continue;
    total += 1;
    const guid = tag(b, atom ? 'id' : 'guid') || url;
    const key = guid.slice(0, 500);
    if (seen.has(key)) continue;
    seen.add(key);
    if (episodes.length >= MAX_EPISODES) continue;
    episodes.push({
      key,
      title: (tag(b, 'title') || Q.nameFromUrl(url) || 'Episode').slice(0, 200),
      date: parseDate(atom ? tag(b, 'published') || tag(b, 'updated') : tag(b, 'pubDate') || tag(b, 'dc:date')),
      url,
      type: String(type).toLowerCase().slice(0, 80),
      size,
      duration: parseDuration(tag(b, 'itunes:duration')),
    });
  }
  episodes.sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0));
  return { title, episodes, total };
}

function extFor(episode) {
  let ext = '';
  try {
    ext = path.posix.extname(decodeURIComponent(new URL(episode.url).pathname)).toLowerCase();
  } catch {
    ext = '';
  }
  if (!/^\.[a-z0-9]{2,5}$/.test(ext)) ext = '';
  return ext || EXT_OF_TYPE[String(episode.type || '').split(';')[0].trim()] || '';
}

function episodeName(show, episode) {
  const parts = [String(show || '').trim(), episode.date, String(episode.title || '').trim()].filter(Boolean);
  let stem = parts.join(' - ').replace(/[\\/:*?"<>|]/g, '_');
  const ext = extFor(episode);
  if (stem.length > 140 - ext.length) stem = stem.slice(0, 140 - ext.length).trim();
  return Q.safeFileName(`${stem}${ext}`);
}

function newEpisodes(episodes, seenKeys) {
  const seen = new Set(seenKeys || []);
  return (episodes || []).filter((e) => !seen.has(e.key)).sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
}

module.exports = { MAX_FEED_BYTES, MAX_EPISODES, looksLikeFeed, decode, parseFeed, parseDate, parseDuration, extFor, episodeName, newEpisodes };
