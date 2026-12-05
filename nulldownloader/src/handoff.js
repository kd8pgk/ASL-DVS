const fs = require('node:fs');
const net = require('node:net');
const path = require('node:path');

const SOCKET = 'hand.sock';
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

function startServer(ramDir, onMessage, onFlags) {
  const file = socketPath(ramDir);
  try {
    const st = fs.lstatSync(file);
    if (st.isSocket() || st.isFile() || st.isSymbolicLink()) fs.unlinkSync(file);
  } catch {}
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
      try {
        fs.chmodSync(file, 0o600);
      } catch {}
      resolve({
        file,
        close() {
          try {
            server.close();
          } catch {}
          try {
            fs.unlinkSync(file);
          } catch {}
        },
      });
    });
  });
}

module.exports = { SOCKET, MAX_BYTES, MAX_LINKS, MAX_SIGNIN, cleanMessage, socketPath, startServer };
