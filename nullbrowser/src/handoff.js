const fs = require('node:fs');
const net = require('node:net');
const crypto = require('node:crypto');
const path = require('node:path');
const P = require('./policy');

const DD_PREFIX = 'null-downloader-';
const DD_LEGACY_PREFIX = 'desktop-downloader-';
const DD_SCHEME = 'nulldl';
const DD_SOCKET = 'hand.sock';
const DD_TOKEN = 'hand.token';
const DD_PIPE_PREFIX = '\\\\.\\pipe\\null-downloader-';
const SCHEME = 'nullbrowser';
const MAX_SIGNIN = 8192;
const TIMEOUT_MS = 3000;

function ddSocket(uid, base = '/dev/shm') {
  return path.join(base, `${DD_PREFIX}${uid}`, DD_SOCKET);
}

function ddSockets(uid, base = '/dev/shm') {
  return [ddSocket(uid, base), path.join(base, `${DD_LEGACY_PREFIX}${uid}`, DD_SOCKET)];
}

function ddPipe(user) {
  return `${DD_PIPE_PREFIX}${crypto.createHash('sha256').update(String(user).toLowerCase()).digest('hex').slice(0, 16)}`;
}

function ddTokenFile(tempDir) {
  return path.win32.join(tempDir, `${DD_PREFIX}u`, DD_TOKEN);
}

function readToken(file) {
  try {
    const t = fs.readFileSync(file, 'utf8').trim();
    return /^[0-9a-f]{64}$/.test(t) ? t : '';
  } catch {
    return '';
  }
}

function ddPlan(params, ok, blocked) {
  const p = params || {};
  const good = (u) => typeof u === 'string' && u.length > 0 && u.length <= 4096 && ok(u) && /^https?:/i.test(u) && !(blocked && blocked(P.hostOf(u)));
  const out = [];
  if (good(p.linkURL)) {
    const host = P.hostOf(p.linkURL);
    out.push({ id: 'link-dd', url: p.linkURL, host }, { id: 'link-dd-signin', url: p.linkURL, host });
  }
  if (p.mediaType === 'image' && good(p.srcURL)) out.push({ id: 'img-dd', url: p.srcURL, host: P.hostOf(p.srcURL) });
  return out;
}

function ddLabel(item) {
  const h = item.host || 'this address';
  if (item.id === 'link-dd') return `Send link to Null Downloader (${h})`;
  if (item.id === 'img-dd') return `Send image to Null Downloader (${h})`;
  return `Send link with ${h} sign-in to Null Downloader`;
}

function cookieHeader(cookies) {
  const parts = [];
  for (const c of Array.isArray(cookies) ? cookies : []) {
    if (!c || typeof c.name !== 'string' || typeof c.value !== 'string') continue;
    if (/[\r\n\0;]/.test(c.name) || /[\r\n\0]/.test(c.value)) continue;
    parts.push(`${c.name}=${c.value}`);
  }
  const text = parts.join('; ');
  return text.length <= MAX_SIGNIN ? text : '';
}

function roundTrip(file, message, opts, read) {
  const connect = opts.connect || net.createConnection;
  const ms = opts.timeoutMs || TIMEOUT_MS;
  return new Promise((resolve) => {
    let done = false;
    let got = '';
    const finish = (r) => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      try {
        conn.destroy();
      } catch {}
      resolve(r);
    };
    const conn = connect(file);
    const timer = setTimeout(() => finish({ ok: false, reason: 'timeout' }), ms);
    conn.setEncoding('utf8');
    conn.on('connect', () => {
      conn.write(`${JSON.stringify(message)}\n`);
    });
    conn.on('data', (d) => {
      got += d;
      if (got.length > 16384) finish({ ok: false, reason: 'bad answer' });
    });
    conn.on('end', () => {
      try {
        const r = JSON.parse(got.trim());
        finish(r && r.ok === true ? read(r) : { ok: false, reason: 'refused' });
      } catch {
        finish({ ok: false, reason: 'bad answer' });
      }
    });
    conn.on('error', (err) => finish({ ok: false, reason: err && (err.code === 'ENOENT' || err.code === 'ECONNREFUSED') ? 'not-running' : 'error' }));
  });
}

async function proven(file, opts) {
  if (!opts.tokenFile) return { ok: true, extra: {} };
  const token = readToken(opts.tokenFile);
  if (!token) return { ok: false, reason: 'not-running' };
  const nonce = crypto.randomBytes(16).toString('hex');
  const hello = await roundTrip(file, { v: 1, op: 'hello', nonce }, opts, (r) => ({ ok: true, proof: typeof r.proof === 'string' ? r.proof : '' }));
  if (!hello.ok) return { ok: false, reason: hello.reason };
  const want = Buffer.from(crypto.createHmac('sha256', token).update(nonce).digest('hex'));
  const got = Buffer.from(hello.proof);
  if (want.length !== got.length || !crypto.timingSafeEqual(want, got)) return { ok: false, reason: 'refused' };
  return { ok: true, extra: { token } };
}

async function sendLinks(file, links, opts = {}) {
  const p = await proven(file, opts);
  if (!p.ok) return p;
  return roundTrip(file, { v: 1, from: 'Null Browser', quiet: true, links, ...p.extra }, opts, (r) => ({ ok: true, waiting: Number(r.waiting) || 0 }));
}

async function askFlags(file, opts = {}) {
  const p = await proven(file, opts);
  if (!p.ok) return { ok: false, hosts: [], reason: p.reason };
  return roundTrip(file, { v: 1, op: 'flags', ...p.extra }, opts, (r) => ({
    ok: true,
    hosts: (Array.isArray(r.hosts) ? r.hosts : []).filter((h) => typeof h === 'string' && h.length <= 253 && /^[a-z0-9.-]+$/i.test(h)).slice(0, 50),
  })).then((r) => (r.ok ? r : { ok: false, hosts: [], reason: r.reason }));
}

function linkFromArg(arg) {
  let t = String(arg || '').trim();
  if (!t || t.startsWith('-') || t.length > 4200) return '';
  if (t.toLowerCase().startsWith(`${SCHEME}:`)) {
    t = t.slice(SCHEME.length + 1);
    if (/^\/\/https?(:|%3a)/i.test(t)) t = t.slice(2);
    try {
      if (/^https?%3a/i.test(t)) t = decodeURIComponent(t);
    } catch {
      return '';
    }
  }
  return /^https?:\/\//i.test(t) ? t : '';
}

function linksFromArgv(argv) {
  const out = [];
  for (const a of Array.isArray(argv) ? argv : []) {
    const l = linkFromArg(a);
    if (l && !out.includes(l)) out.push(l);
    if (out.length >= 8) break;
  }
  return out;
}

module.exports = { DD_TOKEN, DD_PIPE_PREFIX, ddPipe, ddTokenFile, readToken, DD_PREFIX, DD_LEGACY_PREFIX, DD_SCHEME, DD_SOCKET, SCHEME, MAX_SIGNIN, ddSocket, ddSockets, ddPlan, ddLabel, cookieHeader, sendLinks, askFlags, linkFromArg, linksFromArgv };
