const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');

const PREFIX = 'null-downloader-';
const LEGACY_PREFIX = 'desktop-downloader-';
const SUBS = ['dlq', 'quarantine'];
const RESERVE_BYTES = 64 * 1024 * 1024;

function ramBase(override) {
  if (override) return { dir: override, ram: true };
  try {
    const st = fs.statSync('/dev/shm');
    if (st.isDirectory()) {
      fs.accessSync('/dev/shm', fs.constants.W_OK);
      return { dir: '/dev/shm', ram: true };
    }
  } catch {
    return { dir: os.tmpdir(), ram: false };
  }
  return { dir: os.tmpdir(), ram: false };
}

function uid() {
  return typeof process.getuid === 'function' ? process.getuid() : -1;
}

function ours(dir) {
  try {
    const st = fs.lstatSync(dir);
    if (!st.isDirectory() || st.isSymbolicLink()) return false;
    if (uid() >= 0 && st.uid !== uid()) return false;
    fs.chmodSync(dir, 0o700);
    return true;
  } catch {
    return false;
  }
}

function makeDir(dir) {
  try {
    fs.mkdirSync(dir, { mode: 0o700 });
  } catch (err) {
    if (err.code !== 'EEXIST') return false;
  }
  return ours(dir);
}

function moveLegacyDir(oldDir, newDir) {
  try {
    if (fs.existsSync(newDir)) return false;
    const st = fs.lstatSync(oldDir);
    if (!st.isDirectory() || st.isSymbolicLink()) return false;
    if (uid() >= 0 && st.uid !== uid()) return false;
    fs.renameSync(oldDir, newDir);
    return true;
  } catch {
    return false;
  }
}

function openRamDir(base) {
  const tag = uid() >= 0 ? uid() : 'u';
  moveLegacyDir(path.join(base, `${LEGACY_PREFIX}${tag}`), path.join(base, `${PREFIX}${tag}`));
  let dir = path.join(base, `${PREFIX}${uid() >= 0 ? uid() : 'u'}`);
  let fixed = true;
  if (!makeDir(dir)) {
    dir = path.join(base, `${PREFIX}${uid() >= 0 ? uid() : 'u'}-${crypto.randomBytes(6).toString('hex')}`);
    fixed = false;
    fs.mkdirSync(dir, { mode: 0o700 });
    fs.chmodSync(dir, 0o700);
  }
  const sub = {};
  for (const name of SUBS) {
    sub[name] = path.join(dir, name);
    if (!makeDir(sub[name])) {
      fs.rmSync(sub[name], { recursive: true, force: true });
      fs.mkdirSync(sub[name], { mode: 0o700 });
    }
  }
  return { dir, sub, fixed };
}

function emptyDir(dir) {
  let names = [];
  try {
    names = fs.readdirSync(dir);
  } catch {
    return;
  }
  for (const n of names) {
    try {
      fs.rmSync(path.join(dir, n), { recursive: true, force: true });
    } catch {}
  }
}

function removeRamDir(dir) {
  if (!dir || !path.isAbsolute(dir) || !path.basename(dir).startsWith(PREFIX)) return false;
  try {
    fs.rmSync(dir, { recursive: true, force: true });
    return !fs.existsSync(dir);
  } catch {
    return false;
  }
}

function freeBytes(dir) {
  try {
    const s = fs.statfsSync(dir);
    return Number(s.bavail) * Number(s.bsize);
  } catch {
    return Infinity;
  }
}

function hasRoom(dir, bytes, free = freeBytes) {
  return free(dir) - RESERVE_BYTES >= Math.max(0, bytes);
}

module.exports = { PREFIX, LEGACY_PREFIX, moveLegacyDir, SUBS, RESERVE_BYTES, ramBase, openRamDir, emptyDir, removeRamDir, freeBytes, hasRoom };
