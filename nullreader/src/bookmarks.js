const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const FILE = 'bookmarks.json';
const MAX_BOOKMARKS = 2000;
const MAX_PER_BOOK = 200;
const MAX_FILE_BYTES = 2 * 1024 * 1024;
const MAX_LABEL = 120;
const MAX_NAME = 200;

function cleanText(value, max) {
  return String(value == null ? '' : value).replace(/[\u0000-\u001f\u007f\u2028\u2029]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, max);
}

function baseName(value) {
  const s = String(value == null ? '' : value).replace(/\\/g, '/');
  return cleanText(s.slice(s.lastIndexOf('/') + 1), MAX_NAME);
}

function cleanEntry(e) {
  if (!e || typeof e !== 'object') return null;
  const id = String(e.id || '');
  const hash = String(e.hash || '');
  if (!/^[0-9a-f]{12}$/.test(id) || !/^[0-9a-f]{64}$/.test(hash)) return null;
  const at = Number(e.at);
  const size = Number(e.size);
  const pct = Number(e.pct);
  if (!Number.isSafeInteger(at) || at < 0 || !Number.isSafeInteger(size) || size < 0) return null;
  return {
    id,
    hash,
    name: baseName(e.name) || 'untitled',
    size,
    at,
    pct: Number.isFinite(pct) ? Math.max(0, Math.min(100, Math.round(pct))) : 0,
    label: cleanText(e.label, MAX_LABEL),
  };
}

function cleanList(list) {
  const out = [];
  const ids = new Set();
  for (const e of Array.isArray(list) ? list : []) {
    const c = cleanEntry(e);
    if (!c || ids.has(c.id)) continue;
    ids.add(c.id);
    out.push(c);
    if (out.length >= MAX_BOOKMARKS) break;
  }
  return out;
}

function storePath(configDir) {
  return path.join(configDir, 'null-reader', FILE);
}

function load(file) {
  let text;
  try {
    const st = fs.lstatSync(file);
    if (!st.isFile()) return { list: [], pibrary: '', problem: 'the bookmarks file is not a plain file, so it was not read' };
    if (st.size > MAX_FILE_BYTES) throw new Error('too big');
    text = fs.readFileSync(file, 'utf8');
  } catch (err) {
    if (err && err.code === 'ENOENT') return { list: [], pibrary: '', problem: '' };
    if (!(err && err.message === 'too big')) return { list: [], pibrary: '', problem: 'the bookmarks file could not be read' };
    text = null;
  }
  try {
    if (text === null) throw new Error('too big');
    const data = JSON.parse(text);
    if (!data || data.version !== 1 || !Array.isArray(data.bookmarks)) throw new Error('shape');
    return { list: cleanList(data.bookmarks), pibrary: cleanOrigin(data.pibrary), problem: '' };
  } catch {
    const aside = `${file}.damaged`;
    try {
      fs.renameSync(file, aside);
    } catch {}
    return { list: [], pibrary: '', problem: 'the bookmarks file was damaged and was set aside as bookmarks.json.damaged' };
  }
}

function cleanOrigin(value) {
  const v = String(value || '');
  if (!v || v.length > 300) return '';
  try {
    const u = new URL(v);
    if ((u.protocol !== 'http:' && u.protocol !== 'https:') || u.username || u.password || u.origin !== v) return '';
    return u.origin;
  } catch {
    return '';
  }
}

function save(file, list, extra = {}) {
  const dir = path.dirname(file);
  fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
  const tmp = path.join(dir, `.${FILE}.${process.pid}.${crypto.randomBytes(4).toString('hex')}`);
  const data = { version: 1, bookmarks: cleanList(list) };
  const origin = cleanOrigin(extra.pibrary);
  if (origin) data.pibrary = origin;
  const body = `${JSON.stringify(data, null, 1)}\n`;
  const fd = fs.openSync(tmp, 'wx', 0o600);
  try {
    fs.writeSync(fd, body);
    fs.fsyncSync(fd);
  } finally {
    fs.closeSync(fd);
  }
  try {
    fs.renameSync(tmp, file);
  } catch (err) {
    fs.rmSync(tmp, { force: true });
    throw err;
  }
  fs.chmodSync(file, 0o600);
}

function newId() {
  return crypto.randomBytes(6).toString('hex');
}

function add(list, entry) {
  const c = cleanEntry({ ...entry, id: entry.id || newId() });
  if (!c) return { list, error: 'that bookmark could not be made' };
  if (list.length >= MAX_BOOKMARKS) return { list, error: `there are already ${MAX_BOOKMARKS} bookmarks; remove some first` };
  if (list.filter((b) => b.hash === c.hash).length >= MAX_PER_BOOK) return { list, error: `this book already has ${MAX_PER_BOOK} bookmarks` };
  if (list.some((b) => b.hash === c.hash && b.at === c.at)) return { list, error: 'there is already a bookmark here' };
  return { list: [...list, c], entry: c };
}

function remove(list, id) {
  return list.filter((b) => b.id !== id);
}

function rename(list, id, label) {
  return list.map((b) => (b.id === id ? { ...b, label: cleanText(label, MAX_LABEL) } : b));
}

function hashOf(buf) {
  return crypto.createHash('sha256').update(buf).digest('hex');
}

module.exports = { cleanOrigin, FILE, MAX_BOOKMARKS, MAX_PER_BOOK, MAX_LABEL, cleanText, baseName, cleanEntry, cleanList, storePath, load, save, add, remove, rename, hashOf };
