const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const P = require('./policy');
const Q = require('./quarantine');

const FILE = 'queue.json';
const FORMAT = 1;
const MAX_ITEMS = 500;
const STATES = new Set(['waiting', 'paused', 'ready', 'released', 'failed', 'login', 'cancelled', 'room', 'page', 'feed', 'book']);
const SITES = new Set(['gutenberg', 'librivox', 'archive', 'commons', 'peertube', 'hls']);
const MAX_FORMATS = 24;
const MAX_CHAPTERS = 500;
const MAX_CREDIT = 8192;
const MAX_EPISODES = 500;
const MAX_PAGE_FILES = 200;
const RESTART = new Set(['fetching', 'checking']);
const VERDICTS = new Set(['', 'clean', 'program', 'held']);
const MODES = new Set(['auto', 'on', 'off']);
const STAGES = new Set(['ram', 'disk']);
const SHA_RE = /^[0-9a-f]{64}$/;
const MAX_PENDING = 50;

function text(v, max) {
  return typeof v === 'string' ? v.replace(/[\x00-\x1f\x7f]/g, '').slice(0, max) : '';
}

function count(v) {
  const n = Number(v);
  return Number.isSafeInteger(n) && n >= 0 ? n : 0;
}

function cleanPage(raw) {
  if (!raw || typeof raw !== 'object' || !Array.isArray(raw.files)) return null;
  const files = [];
  const seen = new Set();
  for (const f of raw.files.slice(0, MAX_PAGE_FILES)) {
    if (!f || typeof f !== 'object') continue;
    const link = P.normalizeLink(f.href);
    if (link.error || seen.has(link.url)) continue;
    seen.add(link.url);
    files.push({ href: link.url, name: Q.safeFileName(text(f.name, 200) || Q.nameFromUrl(link.url)), host: link.host, ext: text(f.ext, 9).toLowerCase(), media: f.media === true, ...(f.note ? { note: text(f.note, 200) } : {}), ...(SHA_RE.test(String(f.digest || '')) ? { digest: f.digest } : {}) });
  }
  const feeds = [];
  for (const f of Array.isArray(raw.feeds) ? raw.feeds.slice(0, 10) : []) {
    if (!f || typeof f !== 'object') continue;
    const link = P.normalizeLink(f.href);
    if (link.error || feeds.some((x) => x.href === link.url)) continue;
    feeds.push({ href: link.url, title: text(f.title, 200) || link.host, host: link.host });
  }
  return { files, feeds, others: count(raw.others), total: Math.max(count(raw.total), files.length) };
}

function lines(v, max) {
  return typeof v === 'string' ? v.replace(/\r\n?/g, '\n').replace(/[\x00-\x09\x0b-\x1f\x7f]/g, '').slice(0, max) : '';
}

function cleanBook(raw) {
  if (!raw || typeof raw !== 'object' || !SITES.has(raw.site)) return null;
  const link = (v) => {
    const n = P.normalizeLink(v);
    return n.error ? '' : n.url;
  };
  const formats = [];
  for (const f of Array.isArray(raw.formats) ? raw.formats.slice(0, MAX_FORMATS) : []) {
    if (!f || typeof f !== 'object') continue;
    const key = text(f.key, 20);
    if (!/^[a-z0-9-]+$/.test(key) || formats.some((x) => x.key === key)) continue;
    const url = link(f.url);
    const files = [];
    for (const x of Array.isArray(f.files) ? f.files.slice(0, MAX_CHAPTERS) : []) {
      if (!x || typeof x !== 'object') continue;
      const u = link(x.url);
      if (u) files.push({ url: u, name: Q.safeFileName(text(x.name, 200) || Q.nameFromUrl(u)), size: count(x.size), seconds: count(x.seconds) });
    }
    if (key !== 'chapters' && !url && !files.length) continue;
    const ext = /^\.[a-z0-9]{2,5}$/.test(f.ext) ? f.ext : '';
    formats.push({ key, label: text(f.label, 80), ext, url, size: count(f.size), ...(files.length ? { files } : {}) });
  }
  const chapters = [];
  for (const c of Array.isArray(raw.chapters) ? raw.chapters.slice(0, MAX_CHAPTERS) : []) {
    if (!c || typeof c !== 'object') continue;
    const url = link(c.url);
    if (!url) continue;
    chapters.push({ number: count(c.number) || chapters.length + 1, title: text(c.title, 200) || 'Section', url, seconds: count(c.seconds), readers: (Array.isArray(c.readers) ? c.readers : []).map((r) => text(r, 120)).filter(Boolean).slice(0, 5) });
  }
  return {
    site: raw.site,
    id: count(raw.id),
    title: text(raw.title, 300) || 'Untitled',
    authors: (Array.isArray(raw.authors) ? raw.authors : []).map((a) => text(a, 120)).filter(Boolean).slice(0, 10),
    language: text(raw.language, 40),
    rights: text(raw.rights, 300),
    source: link(raw.source),
    totalSeconds: count(raw.totalSeconds),
    formats,
    chapters,
    ...(raw.site === 'archive' ? { ident: text(raw.ident, 100), date: text(raw.date, 40), licence: text(raw.licence, 300) } : {}),
    ...(raw.site === 'commons' ? { fileName: Q.safeFileName(text(raw.fileName, 240) || 'file'), licence: text(raw.licence, 200), licenceUrl: link(raw.licenceUrl), creditLine: text(raw.creditLine, 300), attribution: raw.attribution === true } : {}),
    ...(raw.site === 'peertube' ? { licence: text(raw.licence, 120) } : {}),
  };
}

function cleanFeedItem(raw) {
  if (!raw || typeof raw !== 'object' || !Array.isArray(raw.episodes)) return null;
  const link = P.normalizeLink(raw.url);
  if (link.error) return null;
  const episodes = [];
  const keys = new Set();
  for (const e of raw.episodes.slice(0, MAX_EPISODES)) {
    if (!e || typeof e !== 'object') continue;
    const u = P.normalizeLink(e.url);
    const key = text(e.key, 500);
    if (u.error || !key || keys.has(key)) continue;
    keys.add(key);
    episodes.push({ key, title: text(e.title, 200) || 'Episode', date: /^\d{4}-\d{2}-\d{2}$/.test(e.date) ? e.date : '', url: u.url, type: text(e.type, 80), size: count(e.size), duration: count(e.duration) });
  }
  return { url: link.url, title: text(raw.title, 200) || link.host, episodes, total: Math.max(count(raw.total), episodes.length) };
}

function cleanItem(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const id = count(raw.id);
  if (!id) return null;
  const link = P.normalizeLink(raw.url);
  if (link.error) return null;
  let state = String(raw.state || '');
  if (RESTART.has(state)) state = 'waiting';
  if (!STATES.has(state)) return null;
  const sha = SHA_RE.test(String(raw.sha || '')) ? raw.sha : '';
  const verdict = VERDICTS.has(raw.verdict) ? raw.verdict : '';
  if (state === 'ready' && (!sha || !verdict)) state = 'waiting';
  const page = state === 'page' ? cleanPage(raw.page) : null;
  if (state === 'page' && !page) return null;
  const feed = state === 'feed' ? cleanFeedItem(raw.feed) : null;
  if (state === 'feed' && !feed) return null;
  const book = state === 'book' ? cleanBook(raw.book) : null;
  if (state === 'book' && !book) return null;
  const saved = state === 'released' && typeof raw.saved === 'string' && path.isAbsolute(raw.saved) ? raw.saved.slice(0, 4096) : '';
  return {
    id,
    url: link.url,
    host: link.host,
    name: Q.safeFileName(text(raw.name, 300) || Q.nameFromUrl(link.url)),
    state,
    reason: state === 'waiting' ? '' : text(raw.reason, 300),
    got: count(raw.got),
    total: count(raw.total),
    validator: text(raw.validator, 300),
    verdict,
    label: text(raw.label, 40),
    sha,
    saved,
    stage: STAGES.has(raw.stage) ? raw.stage : 'ram',
    serverName: text(raw.serverName, 300),
    type: text(raw.type, 200),
    asFile: raw.asFile === true,
    ...(raw.hls === true ? { hls: true, hlsSeg: count(raw.hlsSeg), hlsBytes: count(raw.hlsBytes), hlsCount: count(raw.hlsCount) } : {}),
    fixedName: raw.fixedName ? Q.safeFileName(text(raw.fixedName, 300)) : '',
    credit: lines(raw.credit, MAX_CREDIT),
    expect: SHA_RE.test(String(raw.expect || '')) ? raw.expect : '',
    page,
    feed,
    book,
  };
}

function cleanState(raw) {
  const out = { items: [], seq: 0, stopped: false, mode: 'off', dest: '' };
  if (!raw || typeof raw !== 'object' || raw.format !== FORMAT || !Array.isArray(raw.items)) return null;
  const seen = new Set();
  for (const r of raw.items.slice(0, MAX_ITEMS)) {
    const it = cleanItem(r);
    if (!it || seen.has(it.id)) continue;
    seen.add(it.id);
    out.items.push(it);
  }
  out.seq = Math.max(count(raw.seq), ...out.items.map((i) => i.id), 0);
  out.stopped = raw.stopped === true;
  out.mode = MODES.has(raw.mode) ? raw.mode : 'off';
  out.dest = typeof raw.dest === 'string' && path.isAbsolute(raw.dest) ? raw.dest.slice(0, 4096) : '';
  out.pending = [];
  for (const u of Array.isArray(raw.pending) ? raw.pending.slice(0, MAX_PENDING) : []) {
    const n = typeof u === 'string' ? P.normalizeLink(u) : { error: true };
    if (!n.error && !out.pending.includes(n.url)) out.pending.push(n.url);
  }
  return out;
}

function fsyncDir(dir) {
  try {
    const fd = fs.openSync(dir, 'r');
    try {
      fs.fsyncSync(fd);
    } finally {
      fs.closeSync(fd);
    }
  } catch {}
}

function save(dir, data) {
  fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
  const body = JSON.stringify({ format: FORMAT, seq: data.seq, stopped: Boolean(data.stopped), mode: data.mode, dest: data.dest || '', pending: (Array.isArray(data.pending) ? data.pending : []).slice(0, MAX_PENDING).filter((u) => typeof u === 'string' && !P.normalizeLink(u).error), items: data.items.map(cleanItem).filter(Boolean) });
  const tmp = path.join(dir, `.${FILE}.${crypto.randomBytes(6).toString('hex')}`);
  try {
    const fd = fs.openSync(tmp, 'wx', 0o600);
    try {
      fs.writeSync(fd, body);
      fs.fsyncSync(fd);
    } finally {
      fs.closeSync(fd);
    }
    fs.renameSync(tmp, path.join(dir, FILE));
    fsyncDir(dir);
  } finally {
    try {
      fs.rmSync(tmp, { force: true });
    } catch {}
  }
}

function load(dir) {
  const file = path.join(dir, FILE);
  let raw;
  try {
    raw = fs.readFileSync(file, 'utf8');
  } catch (err) {
    return { data: null, problem: err.code === 'ENOENT' ? '' : `the saved queue could not be read (${err.code})` };
  }
  let data = null;
  try {
    data = cleanState(JSON.parse(raw));
  } catch {
    data = null;
  }
  if (data) return { data, problem: '' };
  const kept = path.join(dir, `${FILE}.bad-${Date.now()}`);
  try {
    fs.renameSync(file, kept);
  } catch {}
  return { data: null, problem: `the saved queue was damaged and was set aside as ${path.basename(kept)}` };
}

function sizeOf(file) {
  try {
    const st = fs.lstatSync(file);
    return st.isFile() ? st.size : -1;
  } catch {
    return -1;
  }
}

function reconcile(items, where) {
  const lost = [];
  for (const it of items) {
    const part = where.part(it);
    const held = where.held(it);
    if (it.state === 'ready') {
      if (sizeOf(held) < 0) {
        Object.assign(it, { state: 'waiting', got: 0, validator: '', sha: '', verdict: '', label: '', reason: '' });
        lost.push(it);
      }
      continue;
    }
    if (!['waiting', 'paused', 'failed', 'login', 'room'].includes(it.state)) continue;
    let size = sizeOf(part);
    if (size < 0 && sizeOf(held) >= 0) {
      try {
        fs.renameSync(held, part);
        size = sizeOf(part);
      } catch {}
    }
    if (size < 0) {
      if (it.got > 0) lost.push(it);
      it.got = 0;
      it.validator = '';
    } else {
      it.got = size;
    }
    it.sha = '';
    it.verdict = '';
  }
  return lost;
}

function orphans(dirs, items) {
  const keep = new Set();
  for (const it of items) keep.add(String(it.id));
  let removed = 0;
  for (const dir of dirs) {
    let names = [];
    try {
      names = fs.readdirSync(dir);
    } catch {
      continue;
    }
    for (const n of names) {
      const m = /^(\d+)\.(part|bin)$/.exec(n);
      if (m && keep.has(m[1])) continue;
      try {
        fs.rmSync(path.join(dir, n), { recursive: true, force: true });
        removed += 1;
      } catch {}
    }
  }
  return removed;
}

module.exports = { FILE, FORMAT, cleanItem, cleanState, save, load, reconcile, orphans };
