const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const P = require('./policy');

const FILE = 'feeds.json';
const FORMAT = 1;
const MAX_FEEDS = 100;
const MAX_SEEN = 1000;
const EVERY_MS = 6 * 60 * 60 * 1000;
const MAX_NEW_PER_CHECK = 20;

function text(v, max) {
  return typeof v === 'string' ? v.replace(/[\x00-\x1f\x7f]/g, '').slice(0, max) : '';
}

function cleanFeed(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const link = P.normalizeLink(raw.url);
  if (link.error) return null;
  const seen = Array.isArray(raw.seen) ? [...new Set(raw.seen.filter((k) => typeof k === 'string' && k.length <= 500))].slice(-MAX_SEEN) : [];
  const checked = typeof raw.checked === 'string' && !Number.isNaN(Date.parse(raw.checked)) ? new Date(raw.checked).toISOString() : '';
  return { url: link.url, host: link.host, title: text(raw.title, 200) || link.host, seen, checked, note: text(raw.note, 200) };
}

function cleanList(raw) {
  if (!raw || typeof raw !== 'object' || raw.format !== FORMAT || !Array.isArray(raw.feeds)) return null;
  const out = [];
  for (const r of raw.feeds) {
    const f = cleanFeed(r);
    if (f && !out.some((x) => x.url === f.url)) out.push(f);
    if (out.length >= MAX_FEEDS) break;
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

function save(dir, feeds) {
  fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
  const body = JSON.stringify({ format: FORMAT, feeds: feeds.map(cleanFeed).filter(Boolean) });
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
    return { feeds: [], problem: err.code === 'ENOENT' ? '' : `the followed feeds could not be read (${err.code})` };
  }
  let feeds = null;
  try {
    feeds = cleanList(JSON.parse(raw));
  } catch {
    feeds = null;
  }
  if (feeds) return { feeds, problem: '' };
  const kept = path.join(dir, `${FILE}.bad-${Date.now()}`);
  try {
    fs.renameSync(file, kept);
  } catch {}
  return { feeds: [], problem: `the followed feeds were damaged and were set aside as ${path.basename(kept)}` };
}

function due(feed, now, startedAt) {
  if (!feed.checked) return true;
  const last = Date.parse(feed.checked);
  if (Number.isNaN(last)) return true;
  if (startedAt && last < startedAt) return true;
  return now - last >= EVERY_MS;
}

function afterCheck(feed, episodes, fresh, now) {
  const keys = episodes.map((e) => e.key);
  const take = fresh.slice(-MAX_NEW_PER_CHECK);
  return {
    feed: { ...feed, seen: [...new Set(keys)].slice(-MAX_SEEN), checked: new Date(now).toISOString() },
    take,
    skipped: fresh.length - take.length,
  };
}

module.exports = { FILE, FORMAT, MAX_FEEDS, MAX_SEEN, EVERY_MS, MAX_NEW_PER_CHECK, cleanFeed, cleanList, save, load, due, afterCheck };
