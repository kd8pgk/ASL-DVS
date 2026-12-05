const fs = require('node:fs');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');

const SOCKET = 'hand.sock';
const TOKEN_FILE = 'hand.token';
const PIPE_PREFIX = '\\\\.\\pipe\\null-downloader-';
const MAX_BYTES = 256 * 1024;
const MAX_LINKS = 50;
const MAX_SIGNIN = 8192;
const TIMEOUT_MS = 5000;
const FROM = new Set(['Null Browser']);

function cleanMessage(raw) {
  if (!raw || typeof raw !== 'object' || raw.v !== 1 || !Array.isArray(raw.links)) return { error: 'not a hand-off message' };
  const from = FROM.has(raw.from) ? raw.from : 'another app';
  const links = [];
  for (const l of raw.links.slice(0, MAX_LINKS)) {
    if (!l || typeof l !== 'object' || typeof l.url !== 'string' || l.url.length > 4096) continue;
    if (!/^https?:\/\//i.test(l.url)) continue;
    let cookie = '';
    if (typeof l.cookie === 'string' && l.cookie.length > 0 && l.cookie.length <= MAX_SIGNIN && !/[\r\n\0]/.test(l.cookie)) cookie = l.cookie;
    links.push({ url: l.url, cookie });
  }
  if (!links.length) return { error: 'no web links' };
  return { from, links, quiet: raw.quiet === true && from === 'Null Browser' };
}

function socketPath(ramDir) {
  return path.join(ramDir, SOCKET);
}

function pipeName(user) {
  return `${PIPE_PREFIX}${crypto.createHash('sha256').update(String(user).toLowerCase()).digest('hex').slice(0, 16)}`;
}

function proofFor(token, nonce) {
  return crypto.createHmac('sha256', token).update(String(nonce)).digest('hex');
}

function sameText(a, b) {
  const x = Buffer.from(String(a));
  const y = Buffer.from(String(b));
  return x.length === y.length && crypto.timingSafeEqual(x, y);
}

function startServer(ramDir, onMessage, onFlags, opts = {}) {
  const windows = (opts.platform || process.platform) === 'win32';
  const file = opts.file || (windows ? pipeName(opts.user || os.userInfo().username) : socketPath(ramDir));
  const tokenFile = path.join(ramDir, TOKEN_FILE);
  const token = windows ? crypto.randomBytes(32).toString('hex') : '';
  if (!windows) {
    try {
      const st = fs.lstatSync(file);
      if (st.isSocket() || st.isFile() || st.isSymbolicLink()) fs.unlinkSync(file);
    } catch {}
  }
  const server = net.createServer((conn) => {
    let buf = '';
    let done = false;
    conn.setEncoding('utf8');
    conn.setTimeout(TIMEOUT_MS, () => conn.destroy());
    const reply = (obj) => {
      if (done) return;
      done = true;
      conn.end(`${JSON.stringify(obj)}\n`);
    };
    conn.on('data', (chunk) => {
      if (done) return;
      buf += chunk;
      if (buf.length > MAX_BYTES) {
        reply({ ok: false, message: 'too big' });
        return;
      }
      const nl = buf.indexOf('\n');
      if (nl < 0) return;
      let msg;
      try {
        const raw = JSON.parse(buf.slice(0, nl));
        if (token && raw && typeof raw === 'object' && raw.v === 1 && raw.op === 'hello') {
          if (typeof raw.nonce !== 'string' || !/^[0-9a-f]{16,64}$/.test(raw.nonce)) reply({ ok: false, message: 'bad hello' });
          else reply({ ok: true, proof: proofFor(token, raw.nonce) });
          return;
        }
        if (token && !(raw && typeof raw === 'object' && typeof raw.token === 'string' && sameText(raw.token, token))) {
          reply({ ok: false, message: 'not allowed' });
          return;
        }
        if (raw && typeof raw === 'object' && raw.v === 1 && raw.op === 'flags') {
          let hosts = [];
          try {
            hosts = onFlags ? onFlags() : [];
          } catch {
            hosts = [];
          }
          reply({ ok: true, hosts: (Array.isArray(hosts) ? hosts : []).filter((h) => typeof h === 'string' && h.length <= 253).slice(0, 50) });
          return;
        }
        msg = cleanMessage(raw);
      } catch {
        msg = { error: 'not JSON' };
      }
      if (msg.error) {
        reply({ ok: false, message: msg.error });
        return;
      }
      let r;
      try {
        r = onMessage(msg) || {};
      } catch {
        r = { ok: false };
      }
      reply({ ok: r.ok !== false, waiting: r.waiting || 0 });
    });
    conn.on('error', () => {});
  });
  server.maxConnections = 4;
  return new Promise((resolve) => {
    server.once('error', () => resolve(null));
    server.listen(file, () => {
      if (windows) {
        try {
          fs.writeFileSync(tokenFile, token, { mode: 0o600 });
        } catch {
          try {
            server.close();
          } catch {}
          resolve(null);
          return;
        }
      } else {
        try {
          fs.chmodSync(file, 0o600);
        } catch {}
      }
      resolve({
        file,
        close() {
          try {
            server.close();
          } catch {}
          try {
            fs.unlinkSync(windows ? tokenFile : file);
          } catch {}
        },
      });
    });
  });
}

module.exports = { TOKEN_FILE, PIPE_PREFIX, pipeName, proofFor, SOCKET, MAX_BYTES, MAX_LINKS, MAX_SIGNIN, cleanMessage, socketPath, startServer };
