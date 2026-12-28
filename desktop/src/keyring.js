const fs = require('node:fs');
const path = require('node:path');
const { setAside } = require('./store');

const FORMAT = 'nodecontroller-desktop-logins';
const WAIT_MS = 60000;
const SLOW_MS = 3000;
const LINUX_TAG = 'v11';
const MAX_SEALED = 8192;
const PAGE_ID_RE = /^[a-z0-9]{1,20}$/;

function fail(code) {
  return Object.assign(new Error(code), { code });
}

function isKept(buf, platform, text) {
  if (!Buffer.isBuffer(buf) || buf.length < 4) return false;
  if (text && buf.includes(text)) return false;
  return platform !== 'linux' || buf.subarray(0, 3).toString('latin1') === LINUX_TAG;
}

function createKeyring({ safe, platform = process.platform, waitMs = WAIT_MS, slowMs = SLOW_MS, onSlow = () => {}, onEnd = () => {} }) {
  let state = 'unknown';
  let slow = 0;

  async function ask(fn, limit) {
    let limitTimer = null;
    let told = false;
    const slowTimer = setTimeout(() => {
      told = true;
      slow += 1;
      onSlow();
    }, slowMs);
    try {
      const late = limit ? new Promise((resolve, reject) => {
        limitTimer = setTimeout(() => reject(fail('waiting')), limit);
      }) : null;
      return await (late ? Promise.race([fn(), late]) : fn());
    } finally {
      clearTimeout(slowTimer);
      clearTimeout(limitTimer);
      if (told) {
        slow -= 1;
        onEnd();
      }
    }
  }

  async function lock(text) {
    if (!(await safe.isAsyncEncryptionAvailable())) return null;
    return safe.encryptStringAsync(text);
  }

  async function seal(text, limit = waitMs) {
    let buf;
    try {
      buf = await ask(() => lock(text), limit);
    } catch (err) {
      throw err && err.code === 'waiting' ? err : fail('none');
    }
    if (!isKept(buf, platform, text)) {
      state = 'none';
      throw fail('none');
    }
    state = 'real';
    return buf.toString('base64');
  }

  async function unseal(sealed) {
    const buf = Buffer.from(String(sealed), 'base64');
    if (!isKept(buf, platform, '')) throw fail('none');
    let out;
    try {
      out = await ask(async () => ((await safe.isAsyncEncryptionAvailable()) ? safe.decryptStringAsync(buf) : null), waitMs);
    } catch (err) {
      throw err && err.code === 'waiting' ? err : fail('locked');
    }
    if (!out || typeof out.result !== 'string' || !out.result) throw fail('locked');
    return out.result;
  }

  async function check() {
    try {
      await seal('keyring check', 0);
      return 'real';
    } catch {
      return 'none';
    }
  }

  return { seal, unseal, check, state: () => state, waiting: () => slow > 0 };
}

function cleanEntry(raw) {
  if (!raw || typeof raw !== 'object' || typeof raw.pw !== 'string') return null;
  if (!raw.pw || raw.pw.length > MAX_SEALED || !/^[A-Za-z0-9+/]+=*$/.test(raw.pw)) return null;
  const skip = Array.isArray(raw.skip) ? raw.skip.filter((s) => typeof s === 'string' && PAGE_ID_RE.test(s)).slice(0, 20) : [];
  return { pw: raw.pw, skip, old: raw.old === true };
}

function createVault(file) {
  let keyring = false;
  let damaged = false;
  const list = new Map();

  function load() {
    let text;
    try {
      text = fs.readFileSync(file, 'utf8');
    } catch (err) {
      damaged = Boolean(err) && err.code !== 'ENOENT' && setAside(file, true);
      return;
    }
    let data = null;
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
    if (!data || typeof data !== 'object' || data.format !== FORMAT || !data.logins || typeof data.logins !== 'object') {
      damaged = setAside(file, true);
      return;
    }
    keyring = data.keyring === true;
    let bad = false;
    for (const [id, raw] of Object.entries(data.logins)) {
      const e = cleanEntry(raw);
      if (e) list.set(id, e);
      else bad = true;
    }
    if (bad) damaged = setAside(file, false);
  }

  function save() {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    const tmp = `${file}.tmp`;
    fs.rmSync(tmp, { force: true });
    fs.writeFileSync(tmp, JSON.stringify({ format: FORMAT, version: 1, keyring, logins: Object.fromEntries(list) }, null, 2), { mode: 0o600, flush: true });
    fs.renameSync(tmp, file);
  }

  return {
    load,
    damaged: () => damaged,
    get: (id) => list.get(id) || null,
    put(id, entry) {
      const before = list.get(id);
      list.set(id, { pw: entry.pw, skip: entry.skip || [], old: Boolean(entry.old) });
      try {
        save();
      } catch (err) {
        if (before) list.set(id, before);
        else list.delete(id);
        throw err;
      }
    },
    remove(id) {
      if (!list.delete(id)) return false;
      save();
      return true;
    },
    keepOnly(ids) {
      let gone = false;
      for (const id of [...list.keys()]) if (!ids.includes(id)) gone = list.delete(id) || gone;
      if (gone) save();
      return gone;
    },
    hadKeyring: () => keyring,
    sawKeyring() {
      if (keyring) return;
      keyring = true;
      save();
    },
  };
}

module.exports = { createKeyring, createVault, isKept, FORMAT, LINUX_TAG };
