const http = require('node:http');
const https = require('node:https');
const net = require('node:net');

const TIMEOUT_MS = 15000;
const MAX_JSON = 8 * 1024 * 1024;
const POS_LIMIT = 9999999;
const TEXT_EXTS = ['.txt', '.md', '.markdown', '.epub', '.fb2', '.odt', '.docx', '.rtf', '.mobi', '.azw3', '.cbz'];
const KINDS = ['book', 'pdf'];

function privateIp(ip) {
  if (net.isIPv4(ip)) {
    const [a, b] = ip.split('.').map(Number);
    return a === 10 || a === 127 || a === 44 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || (a === 169 && b === 254) || (a === 100 && b >= 64 && b <= 127);
  }
  if (net.isIPv6(ip)) {
    const l = ip.toLowerCase();
    if (l === '::1') return true;
    if (l.startsWith('::ffff:')) return privateIp(l.slice(7));
    return /^f[cd][0-9a-f]{2}:/.test(l) || /^fe[89ab][0-9a-f]:/.test(l);
  }
  return false;
}

function localName(host) {
  const h = String(host || '').toLowerCase().replace(/\.$/, '');
  if (!/^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$/.test(h)) return false;
  return !h.includes('.') || h.endsWith('.local') || h.endsWith('.lan') || h.endsWith('.home.arpa') || h.endsWith('.internal');
}

function normalizeAddress(text) {
  let t = String(text || '').trim();
  if (!t) return { error: 'enter the Pibrary address, for example 192.168.1.20:9000' };
  if (t.length > 300) return { error: 'that address is too long' };
  if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(t)) t = `http://${t}`;
  let u;
  try {
    u = new URL(t);
  } catch {
    return { error: 'that is not an address' };
  }
  if (u.protocol !== 'http:' && u.protocol !== 'https:') return { error: 'the address must start with http:// or https://' };
  if (u.username || u.password) return { error: 'leave the user name and password out of the address' };
  const host = u.hostname.replace(/^\[|\]$/g, '');
  if (!(net.isIP(host) ? privateIp(host) : localName(host))) {
    return { error: 'only an address on your own network is allowed (a private or 44.x address, a .local name or a plain node name)' };
  }
  if (!u.port) u.port = u.protocol === 'http:' ? '9000' : '';
  return { origin: u.origin };
}

function textBook(name) {
  const n = String(name || '').toLowerCase();
  return TEXT_EXTS.some((e) => n.endsWith(e));
}

function posKey(it) {
  return it.kind === 'pdf' ? `book:@pdf/${it.rel}:${it.size}` : `book:${it.rel}:${it.size}`;
}

function posScale(at, length) {
  const len = Math.max(1, Math.floor(length));
  const k = Math.max(1, Math.ceil(len / POS_LIMIT));
  return { t: Math.min(POS_LIMIT, Math.floor(Math.max(0, at) / k)), d: Math.min(POS_LIMIT, Math.max(1, Math.floor(len / k))) };
}

function posToAt(entry, length) {
  if (!entry || entry.del || !(entry.d > 0) || !(entry.t >= 0)) return -1;
  return Math.max(0, Math.min(length, Math.round((entry.t / entry.d) * length)));
}

function cleanItem(it, kind) {
  if (!it || typeof it !== 'object') return null;
  const id = String(it.id || '');
  const rel = String(it.rel || '');
  const name = String(it.name || '');
  const size = Number(it.size);
  if (!id || id.length > 2048 || !/^[A-Za-z0-9_-]+$/.test(id) || !rel || rel.length > 1024 || !name || !Number.isSafeInteger(size) || size < 0) return null;
  return { kind, id, rel: rel.replace(/[\u0000-\u001f\u007f]/g, ''), name: name.replace(/[\u0000-\u001f\u007f]/g, '').slice(0, 255), size, text: kind === 'pdf' || (kind === 'book' && textBook(name)) };
}

function cookieFrom(headers) {
  const set = headers['set-cookie'];
  const list = Array.isArray(set) ? set : set ? [set] : [];
  for (const c of list) {
    const m = /^\s*([A-Za-z0-9_.-]+)=([^;]*)/.exec(String(c));
    if (m && m[2]) return `${m[1]}=${m[2]}`;
  }
  return '';
}

function request(origin, method, pathname, { cookie = '', body = null, maxBytes = MAX_JSON, transport } = {}) {
  return new Promise((resolve, reject) => {
    const u = new URL(pathname, origin);
    if (u.origin !== origin) {
      reject(new Error('wrong origin'));
      return;
    }
    const mod = transport || (u.protocol === 'https:' ? https : http);
    const headers = { Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest', 'User-Agent': 'NullReader' };
    if (cookie) headers.Cookie = cookie;
    let data = null;
    if (body !== null) {
      data = Buffer.from(JSON.stringify(body));
      headers['Content-Type'] = 'application/json';
      headers['Content-Length'] = String(data.length);
    }
    const req = mod.request(u, { method, headers, timeout: TIMEOUT_MS, agent: false }, (res) => {
      const chunks = [];
      let got = 0;
      let over = Number(res.headers['content-length']) > maxBytes;
      if (over) {
        req.destroy(new Error('too big'));
        return;
      }
      res.on('data', (c) => {
        got += c.length;
        if (got > maxBytes) {
          over = true;
          req.destroy(new Error('too big'));
          return;
        }
        chunks.push(c);
      });
      res.on('end', () => (over ? reject(new Error('too big')) : resolve({ status: res.statusCode, headers: res.headers, body: Buffer.concat(chunks) })));
      res.on('error', reject);
    });
    req.on('timeout', () => req.destroy(new Error('timed out')));
    req.on('error', reject);
    if (data) req.write(data);
    req.end();
  });
}

function jsonOf(res) {
  try {
    return JSON.parse(res.body.toString('utf8'));
  } catch {
    return null;
  }
}

function problem(err) {
  const m = String((err && err.message) || err || '');
  if (/too big/.test(m)) return 'the file is too large for Null Reader';
  if (/timed out/.test(m)) return 'Pibrary did not answer in time';
  if (/ECONNREFUSED/.test(m)) return 'nothing is answering at that address (is Pibrary running?)';
  if (/ENOTFOUND|EAI_AGAIN/.test(m)) return 'that name could not be found on your network';
  if (/EHOSTUNREACH|ENETUNREACH/.test(m)) return 'that address cannot be reached from here';
  if (/certificate|self.signed|CERT/i.test(m)) return 'the https certificate was refused';
  return 'Pibrary could not be reached';
}

function createClient(opts = {}) {
  const s = { origin: '', cookie: '', positions: null, posNote: '' };
  const call = (method, p, extra = {}) => request(s.origin, method, p, { cookie: s.cookie, transport: opts.transport, ...extra });

  async function connect(address, password) {
    const a = normalizeAddress(address);
    if (a.error) return { error: a.error };
    s.origin = a.origin;
    s.cookie = '';
    s.positions = null;
    try {
      const who = await call('GET', '/api/health');
      const h = jsonOf(who) || {};
      if (who.status !== 200 || !(/^pibrary\//i.test(String(who.headers.server || '')) || /pibrary/i.test(String(h.app || h.name || '')))) {
        s.origin = '';
        return { error: 'that address is not a Pibrary, so the password was not sent' };
      }
    } catch (err) {
      s.origin = '';
      return { error: problem(err) };
    }
    let res;
    try {
      res = await call('POST', '/api/login', { body: { password: String(password || '') } });
    } catch (err) {
      return { error: problem(err) };
    }
    const j = jsonOf(res) || {};
    if (res.status === 429) return { error: j.error || 'too many failed logins; wait a little and try again' };
    if (res.status === 401) return { error: 'wrong password' };
    if (res.status !== 200 || !j.ok) return { error: j.message || j.error || `Pibrary answered ${res.status}` };
    s.cookie = cookieFrom(res.headers);
    return { origin: s.origin };
  }

  async function shelf() {
    if (!s.origin) return { error: 'not connected' };
    const out = { items: [], offline: false, truncated: false };
    for (const kind of KINDS) {
      let res;
      try {
        res = await call('GET', `/api/lib/list?type=${kind}`);
      } catch (err) {
        return { error: problem(err) };
      }
      if (res.status === 401) return { error: 'the Pibrary login has ended; connect again', relogin: true };
      const j = jsonOf(res);
      if (res.status === 400 && kind === 'book') {
        out.noBooks = true;
        continue;
      }
      if (res.status !== 200 || !j || !Array.isArray(j.items)) return { error: (j && (j.message || j.error)) || `Pibrary answered ${res.status}` };
      if (j.offline) out.offline = true;
      if (j.truncated) out.truncated = true;
      for (const it of j.items) {
        const c = cleanItem(it, kind);
        if (c) out.items.push(c);
      }
    }
    await loadPositions();
    for (const it of out.items) {
      const e = s.positions && s.positions[posKey(it)];
      if (e && !e.del && e.d > 0) it.pct = Math.round((e.t / e.d) * 100);
    }
    out.posNote = s.posNote;
    return out;
  }

  async function loadPositions() {
    s.positions = {};
    s.posNote = '';
    try {
      const res = await call('GET', '/api/positions');
      const j = jsonOf(res);
      if (res.status === 200 && j && j.available && j.positions && typeof j.positions === 'object') s.positions = j.positions;
      else s.posNote = (j && j.reason) || 'this Pibrary does not keep reading places';
    } catch {
      s.posNote = 'reading places could not be read from Pibrary';
    }
  }

  async function fetchBook(item, maxBytes) {
    if (!s.origin) return { error: 'not connected' };
    let res;
    try {
      res = await call('GET', `/api/lib/file?type=${encodeURIComponent(item.kind)}&id=${encodeURIComponent(item.id)}&download=1`, { maxBytes });
    } catch (err) {
      return { error: problem(err) };
    }
    if (res.status === 401) return { error: 'the Pibrary login has ended; connect again', relogin: true };
    if (res.status !== 200) {
      const j = jsonOf(res);
      return { error: (j && (j.message || j.error)) || `Pibrary answered ${res.status}` };
    }
    return { buf: res.body };
  }

  function placeOf(item, length) {
    if (!s.positions) return -1;
    return posToAt(s.positions[posKey(item)], length);
  }

  async function savePlace(item, at, length) {
    if (!s.origin || s.posNote) return { skipped: true };
    const { t, d } = posScale(at, length);
    const entry = { ts: Date.now(), t, d, name: item.name, rel: item.rel, size: item.size, id: item.id };
    try {
      const res = await call('POST', '/api/positions', { body: { positions: { [posKey(item)]: entry } } });
      const j = jsonOf(res) || {};
      if (res.status === 200 && j.available === false) {
        s.posNote = j.reason || 'this Pibrary does not keep reading places';
        return { note: s.posNote };
      }
      if (res.status !== 200) return { error: j.message || j.error || `Pibrary answered ${res.status}` };
      if (s.positions) s.positions[posKey(item)] = entry;
      return { ok: true };
    } catch (err) {
      return { error: problem(err) };
    }
  }

  function disconnect() {
    s.origin = '';
    s.cookie = '';
    s.positions = null;
    s.posNote = '';
  }

  return { connect, shelf, fetchBook, placeOf, savePlace, disconnect, state: () => ({ origin: s.origin, posNote: s.posNote }) };
}

module.exports = { TEXT_EXTS, privateIp, localName, normalizeAddress, textBook, posKey, posScale, posToAt, cleanItem, cookieFrom, request, problem, createClient };
