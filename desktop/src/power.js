const net = require('node:net');

const SYSTEM_BUS = '/run/dbus/system_bus_socket';
const LOGIN1 = 'org.freedesktop.login1';
const MAX_MESSAGE = 1024 * 1024;
const TIMEOUT_MS = 120000;

const ACTIONS = {
  logout: { path: '/org/freedesktop/login1/session/auto', iface: 'org.freedesktop.login1.Session', member: 'Terminate', sig: '', args: [] },
  reboot: { path: '/org/freedesktop/login1', iface: 'org.freedesktop.login1.Manager', member: 'Reboot', sig: 'b', args: [true] },
  poweroff: { path: '/org/freedesktop/login1', iface: 'org.freedesktop.login1.Manager', member: 'PowerOff', sig: 'b', args: [true] },
};

const FIELD = { path: 1, iface: 2, member: 3, errorName: 4, replySerial: 5, dest: 6, sender: 7, sig: 8, fds: 9 };

function choices(platform) {
  return platform === 'linux' ? ['quit', 'logout', 'reboot', 'poweroff'] : ['quit'];
}

function createWriter() {
  const parts = [];
  let len = 0;
  const push = (b) => {
    parts.push(b);
    len += b.length;
  };
  const w = {
    get length() {
      return len;
    },
    pad(n) {
      const p = (n - (len % n)) % n;
      if (p) push(Buffer.alloc(p));
    },
    byte(v) {
      push(Buffer.from([v & 0xff]));
    },
    u32(v) {
      w.pad(4);
      const b = Buffer.alloc(4);
      b.writeUInt32LE(v >>> 0);
      push(b);
      return b;
    },
    str(s) {
      const d = Buffer.from(String(s), 'utf8');
      w.u32(d.length);
      push(d);
      push(Buffer.from([0]));
    },
    sig(s) {
      const d = Buffer.from(String(s), 'latin1');
      if (d.length > 255) throw new Error('signature too long');
      push(Buffer.from([d.length]));
      push(d);
      push(Buffer.from([0]));
    },
    done() {
      return Buffer.concat(parts);
    },
  };
  return w;
}

function writeValue(w, type, v) {
  if (type === 'y') w.byte(v);
  else if (type === 'b') w.u32(v ? 1 : 0);
  else if (type === 'u') w.u32(v);
  else if (type === 's' || type === 'o') w.str(v);
  else if (type === 'g') w.sig(v);
  else throw new Error(`type ${type} is not supported`);
}

function encodeCall(call) {
  const sig = call.sig || '';
  const args = call.args || [];
  if (sig.length !== args.length) throw new Error('arguments do not match the signature');
  const body = createWriter();
  for (let i = 0; i < sig.length; i += 1) writeValue(body, sig[i], args[i]);
  const bodyBuf = body.done();
  const h = createWriter();
  h.byte(0x6c);
  h.byte(1);
  h.byte(0);
  h.byte(1);
  h.u32(bodyBuf.length);
  h.u32(call.serial);
  const lenBuf = h.u32(0);
  h.pad(8);
  const start = h.length;
  const fields = [
    [FIELD.path, 'o', call.path],
    [FIELD.iface, 's', call.iface],
    [FIELD.member, 's', call.member],
    [FIELD.dest, 's', call.dest],
  ];
  if (sig) fields.push([FIELD.sig, 'g', sig]);
  for (const [code, type, value] of fields) {
    if (value === undefined || value === null) continue;
    h.pad(8);
    h.byte(code);
    h.sig(type);
    writeValue(h, type, value);
  }
  lenBuf.writeUInt32LE(h.length - start);
  h.pad(8);
  return Buffer.concat([h.done(), bodyBuf]);
}

function decodeMessage(buf) {
  if (buf.length < 16) return null;
  let le;
  if (buf[0] === 0x6c) le = true;
  else if (buf[0] === 0x42) le = false;
  else throw new Error('not a D-Bus message');
  const r32 = (o) => {
    if (o + 4 > buf.length) throw new Error('message cut short');
    return le ? buf.readUInt32LE(o) : buf.readUInt32BE(o);
  };
  const bodyLen = r32(4);
  const fieldsLen = r32(12);
  const hdrEnd = 16 + fieldsLen;
  const bodyStart = hdrEnd + ((8 - (hdrEnd % 8)) % 8);
  const total = bodyStart + bodyLen;
  if (total > MAX_MESSAGE) throw new Error('message too big');
  if (buf.length < total) return null;
  const msg = { type: buf[1], serial: r32(8), total };
  let off = 16;
  const align = (n, base = 0) => {
    off += (n - ((off - base) % n)) % n;
  };
  const readSig = () => {
    const n = buf[off];
    const s = buf.toString('latin1', off + 1, off + 1 + n);
    off += n + 2;
    return s;
  };
  const readStr = (base = 0) => {
    align(4, base);
    const n = r32(off);
    if (off + 4 + n + 1 > buf.length) throw new Error('string cut short');
    const s = buf.toString('utf8', off + 4, off + 4 + n);
    off += 4 + n + 1;
    return s;
  };
  const readValue = (type, base = 0) => {
    if (type === 'u') {
      align(4, base);
      const v = r32(off);
      off += 4;
      return v;
    }
    if (type === 's' || type === 'o') return readStr(base);
    if (type === 'g') return readSig();
    throw new Error(`header type ${type} is not supported`);
  };
  while (off < hdrEnd) {
    align(8);
    if (off >= hdrEnd) break;
    const code = buf[off];
    off += 1;
    const type = readSig();
    const v = readValue(type);
    if (code === FIELD.errorName) msg.errorName = v;
    else if (code === FIELD.replySerial) msg.replySerial = v;
    else if (code === FIELD.sig) msg.sig = v;
    else if (code === FIELD.member) msg.member = v;
    else if (code === FIELD.path) msg.path = v;
    else if (code === FIELD.iface) msg.iface = v;
  }
  msg.bodyStart = bodyStart;
  if (msg.sig && msg.sig[0] === 's' && bodyLen) {
    off = bodyStart;
    msg.text = readStr(bodyStart);
  }
  return msg;
}

function cleanText(s) {
  return String(s || '').replace(/[^\x20-\x7e]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 200);
}

function busCall(socketPath, call, opts = {}) {
  const uid = opts.uid !== undefined ? opts.uid : process.getuid();
  const timeoutMs = opts.timeoutMs || TIMEOUT_MS;
  return new Promise((resolve) => {
    let buf = Buffer.alloc(0);
    let authed = false;
    let done = false;
    let timer = null;
    let sock = null;
    const finish = (r) => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      if (sock) sock.destroy();
      resolve(r);
    };
    timer = setTimeout(() => finish({ error: 'The computer did not answer in time.' }), timeoutMs);
    try {
      sock = net.createConnection(socketPath);
    } catch {
      finish({ error: 'The system bus could not be reached.' });
      return;
    }
    sock.on('error', (err) => finish({ error: `The system bus could not be reached (${cleanText(err && err.code) || 'error'}).` }));
    sock.on('close', () => finish({ error: 'The system bus closed the connection.' }));
    sock.on('connect', () => {
      sock.write(Buffer.concat([Buffer.from([0]), Buffer.from(`AUTH EXTERNAL ${Buffer.from(String(uid)).toString('hex')}\r\n`, 'latin1')]));
    });
    sock.on('data', (d) => {
      buf = Buffer.concat([buf, d]);
      if (buf.length > MAX_MESSAGE) {
        finish({ error: 'The system bus sent too much.' });
        return;
      }
      if (!authed) {
        const i = buf.indexOf('\r\n');
        if (i < 0) return;
        const line = buf.toString('latin1', 0, i);
        buf = buf.subarray(i + 2);
        if (!line.startsWith('OK ')) {
          finish({ error: 'The system bus refused the connection.' });
          return;
        }
        authed = true;
        sock.write(Buffer.concat([
          Buffer.from('BEGIN\r\n', 'latin1'),
          encodeCall({ serial: 1, path: '/org/freedesktop/DBus', iface: 'org.freedesktop.DBus', member: 'Hello', dest: 'org.freedesktop.DBus' }),
          encodeCall({ ...call, serial: 2 }),
        ]));
      }
      for (;;) {
        let m;
        try {
          m = decodeMessage(buf);
        } catch {
          finish({ error: 'The system bus sent something unreadable.' });
          return;
        }
        if (!m) return;
        buf = buf.subarray(m.total);
        if (m.type === 3 && (m.replySerial === 1 || m.replySerial === 2)) {
          finish({ error: cleanText(m.text) || cleanText(m.errorName) || 'Refused.', name: cleanText(m.errorName) });
          return;
        }
        if (m.type === 2 && m.replySerial === 2) {
          finish({ ok: true });
          return;
        }
      }
    });
  });
}

function callLogin1(action, opts = {}) {
  const a = Object.prototype.hasOwnProperty.call(ACTIONS, action) ? ACTIONS[action] : null;
  if (!a) return Promise.resolve({ error: 'Not allowed.' });
  if ((opts.platform || process.platform) !== 'linux' || typeof process.getuid !== 'function') return Promise.resolve({ error: 'Not on this system.' });
  return busCall(opts.socketPath || SYSTEM_BUS, { ...a, dest: LOGIN1 }, opts);
}

module.exports = { SYSTEM_BUS, LOGIN1, ACTIONS, choices, encodeCall, decodeMessage, busCall, callLogin1 };
