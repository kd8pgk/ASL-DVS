const P = require('./policy');
const G = require('./gutenberg');
const LV = require('./librivox');
const IA = require('./archive');
const WC = require('./commons');
const PT = require('./peertube');
const HL = require('./hls');

const NOT_ALLOWED = [
  { hosts: ['youtube.com', 'youtu.be', 'youtube-nocookie.com'], name: 'YouTube', hint: 'If it is your own video, use the Download button in YouTube Studio, or Google Takeout.' },
  { hosts: ['netflix.com'], name: 'Netflix', hint: '' },
  { hosts: ['spotify.com', 'scdn.co'], name: 'Spotify', hint: '' },
  { hosts: ['disneyplus.com'], name: 'Disney+', hint: '' },
  { hosts: ['primevideo.com'], name: 'Prime Video', hint: '' },
  { hosts: ['hulu.com'], name: 'Hulu', hint: '' },
  { hosts: ['max.com', 'hbomax.com'], name: 'Max', hint: '' },
  { hosts: ['tiktok.com'], name: 'TikTok', hint: '' },
  { hosts: ['twitch.tv'], name: 'Twitch', hint: '' },
];

function hostOf(url) {
  try {
    return new URL(url).hostname.toLowerCase();
  } catch {
    return '';
  }
}

function notAllowed(url) {
  const h = hostOf(url);
  if (!h) return null;
  for (const s of NOT_ALLOWED) {
    if (s.hosts.some((x) => h === x || h.endsWith(`.${x}`))) return { name: s.name, message: `${s.name} does not allow downloads outside its own apps, so Null Downloader leaves it alone.${s.hint ? ` ${s.hint}` : ''}` };
  }
  return null;
}

function match(url) {
  return G.match(url) || LV.match(url) || IA.match(url) || WC.match(url) || PT.match(url) || null;
}

const KINDS = { gutenberg: 'Project Gutenberg eBook', librivox: 'LibriVox audiobook', archive: 'Internet Archive item', commons: 'Wikimedia Commons file', peertube: 'PeerTube video', hls: 'Stream' };

function credit(book, itemUrl) {
  if (book.site === 'gutenberg') return G.credit(book, book.source || itemUrl);
  if (book.site === 'librivox') return LV.credit(book);
  if (book.site === 'archive') return IA.credit(book);
  if (book.site === 'commons') return WC.credit(book);
  if (book.site === 'peertube') return PT.credit(book);
  return '';
}

function entries(book, f, creditText) {
  const host = (u) => P.normalizeLink(u).host || '';
  let list;
  if (book.site === 'librivox' && f.key === 'chapters') list = book.chapters.map((c) => ({ url: c.url, name: LV.chapterName(book, c) }));
  else if (book.site === 'archive') list = (f.files || []).map((x) => ({ url: x.url, name: IA.fileName(book, f, x) }));
  else if (book.site === 'gutenberg') list = [{ url: f.url, name: G.bookName(book, f.ext) }];
  else if (book.site === 'librivox') list = [{ url: f.url, name: LV.zipName(book) }];
  else if (book.site === 'commons') list = [{ url: f.url, name: WC.fileName(book, f) }];
  else if (book.site === 'peertube') list = [{ url: f.url, name: PT.fileName(book, f) }];
  else if (book.site === 'hls') list = [{ url: f.url, name: HL.entryName(book, f), init: (it) => Object.assign(it, { hls: true, hlsSeg: 0, hlsBytes: 0 }) }];
  else list = [];
  return list.filter((e) => e.url && !notAllowed(e.url)).map((e, i) => ({ url: e.url, host: host(e.url), name: e.name, fixedName: e.name, credit: i === 0 ? creditText : '', ...(e.init ? { init: e.init } : {}) }));
}

module.exports = { NOT_ALLOWED, KINDS, notAllowed, match, credit, entries };
