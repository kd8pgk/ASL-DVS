const net = require('node:net');
const path = require('node:path');
const P = require('./policy');

const DD_PREFIX = 'null-downloader-';
const DD_LEGACY_PREFIX = 'desktop-downloader-';
const DD_SCHEME = 'nulldl';
const DD_SOCKET = 'hand.sock';
const SCHEME = 'nullbrowser';
const MAX_SIGNIN = 8192;
const TIMEOUT_MS = 3000;

function ddSocket(uid, base = '/dev/shm') {
  return path.join(base, `${DD_PREFIX}${uid}`, DD_SOCKET);
}

function ddSockets(uid, base = '/dev/shm') {
  return [ddSocket(uid, base), path.join(base, `${DD_LEGACY_PREFIX}${uid}`, DD_SOCKET)];
}

function ddPlan(params, ok, blocked) {
  const p = params || {};
  const u = p.linkURL;
  if (typeof u !== 'string' || !u || u.length > 4096 || !ok(u) || !/^https?:/i.test(u)) return [];
  const host = P.hostOf(u);
  if (blocked && blocked(host)) return [];
  return [
    { id: 'link-dd', url: u, host },
    { id: 'link-dd-signin', url: u, host },
  ];
}

function ddLabel(item) {
  const h = item.host || 'this address';
  if (item.id === 'link-dd') return `Send link to Null Downloader (${h})`;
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

function sendLinks(file, links, opts = {}) {
  return roundTrip(file, { v: 1, from: 'Null Browser', quiet: true, links }, opts, (r) => ({ ok: true, waiting: Number(r.waiting) || 0 }));
}

function askFlags(file, opts = {}) {
  return roundTrip(file, { v: 1, op: 'flags' }, opts, (r) => ({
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

module.exports = { DD_PREFIX, DD_LEGACY_PREFIX, DD_SCHEME, DD_SOCKET, SCHEME, MAX_SIGNIN, ddSocket, ddSockets, ddPlan, ddLabel, cookieHeader, sendLinks, askFlags, linkFromArg, linksFromArgv };
