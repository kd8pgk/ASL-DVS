const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');
const { spawn } = require('node:child_process');

const PREFIX = 'null-reader-';
const SUBS = ['home', 'config', 'cache', 'data', 'state', 'chromium', 'session', 'temp'];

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

function alive(pid) {
  if (!Number.isInteger(pid) || pid <= 0) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch (err) {
    return Boolean(err && err.code === 'EPERM');
  }
}

function ownerTag() {
  return typeof process.getuid === 'function' ? String(process.getuid()) : 'u';
}

function sweepRamDirs(base) {
  const tag = `${PREFIX}${ownerTag()}-`;
  let removed = 0;
  let names = [];
  try {
    names = fs.readdirSync(base);
  } catch {
    return 0;
  }
  for (const name of names) {
    if (!name.startsWith(tag)) continue;
    const dir = path.join(base, name);
    let pid = 0;
    try {
      pid = Number(fs.readFileSync(path.join(dir, 'pid'), 'utf8').trim());
    } catch {
      pid = 0;
    }
    if (pid && alive(pid)) continue;
    try {
      fs.rmSync(dir, { recursive: true, force: true });
      removed += 1;
    } catch {
      continue;
    }
  }
  return removed;
}

function subsOf(dir) {
  const sub = {};
  for (const name of SUBS) {
    sub[name] = path.join(dir, name);
    fs.mkdirSync(sub[name], { recursive: true, mode: 0o700 });
  }
  return sub;
}

function createRamDir(base, pid = process.pid) {
  const dir = path.join(base, `${PREFIX}${ownerTag()}-${pid}-${crypto.randomBytes(6).toString('hex')}`);
  fs.mkdirSync(dir, { mode: 0o700 });
  fs.chmodSync(dir, 0o700);
  fs.writeFileSync(path.join(dir, 'pid'), String(pid), { mode: 0o600 });
  return { dir, sub: subsOf(dir) };
}

function adoptRamDir(dir) {
  return { dir, sub: subsOf(dir) };
}

function prelaunchDir(value) {
  if (!value || !path.isAbsolute(value) || !path.basename(value).startsWith(PREFIX)) return '';
  try {
    if (!fs.statSync(value).isDirectory()) return '';
  } catch {
    return '';
  }
  return value;
}

function realHome(env, fallback) {
  const v = env && env.NULLREADER_REAL_HOME;
  if (!v || !path.isAbsolute(v) || path.basename(v).startsWith(PREFIX)) return fallback;
  try {
    if (!fs.statSync(v).isDirectory()) return fallback;
  } catch {
    return fallback;
  }
  return v;
}

function realConfig(env, home, adopted, platform = process.platform) {
  const pick = (env && env.NULLREADER_REAL_CONFIG) || (!adopted && env && env.XDG_CONFIG_HOME) || '';
  if (pick && path.isAbsolute(pick) && !pick.split(path.sep).some((part) => part.startsWith(PREFIX))) return pick;
  const appData = platform === 'win32' && env && env.APPDATA;
  if (appData && path.win32.isAbsolute(appData) && !appData.split(/[\\/]/).some((part) => part.startsWith(PREFIX))) return appData;
  return path.join(home, '.config');
}

const WIN_VARS = ['APPDATA', 'LOCALAPPDATA', 'USERPROFILE', 'TEMP', 'TMP'];

function winOriginals(env) {
  const out = {};
  for (const key of WIN_VARS) if (env && env[key]) out[key] = env[key];
  return out;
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

const WIN_CLEANER = 'while (Get-Process -Id ([int]$env:NR_PID) -ErrorAction SilentlyContinue) { Start-Sleep -Milliseconds 200 }; for ($i = 0; $i -lt 50 -and (Test-Path -LiteralPath $env:NR_DIR); $i++) { Remove-Item -LiteralPath $env:NR_DIR -Recurse -Force -ErrorAction SilentlyContinue; if (Test-Path -LiteralPath $env:NR_DIR) { Start-Sleep -Milliseconds 200 } }';

function removeAfterExit(dir, pid = process.pid, run = spawn, platform = process.platform) {
  if (!dir || !path.basename(dir).startsWith(PREFIX) || !path.isAbsolute(dir)) return false;
  try {
    if (platform === 'win32') {
      const env = { ...process.env, NR_PID: String(pid), NR_DIR: dir };
      const child = run('powershell.exe', ['-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden', '-Command', WIN_CLEANER], { detached: true, stdio: 'ignore', windowsHide: true, env });
      child.unref();
      return true;
    }
    const child = run('/bin/sh', ['-c', 'while kill -0 "$1" 2>/dev/null; do sleep 0.2; done; rm -rf -- "$2"', 'null-reader-clean', String(pid), dir], { detached: true, stdio: 'ignore' });
    child.unref();
    return true;
  } catch {
    return false;
  }
}

module.exports = { PREFIX, SUBS, ramBase, sweepRamDirs, createRamDir, adoptRamDir, prelaunchDir, realHome, realConfig, winOriginals, WIN_VARS, removeRamDir, removeAfterExit, alive };
