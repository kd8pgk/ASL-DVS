const net = require('node:net');
const fs = require('node:fs');
const { decodeMessage } = require('../src/power');

function reply(serial, replySerial, err, text) {
  const body = Buffer.alloc(0);
  const parts = [];
  let len = 0;
  const push = (b) => {
    parts.push(b);
    len += b.length;
  };
  const pad = (n) => {
    const p = (n - (len % n)) % n;
    if (p) push(Buffer.alloc(p));
  };
  const u32 = (v) => {
    pad(4);
    const b = Buffer.alloc(4);
    b.writeUInt32LE(v);
    push(b);
    return b;
  };
  const str = (s) => {
    const d = Buffer.from(s);
    u32(d.length);
    push(d);
    push(Buffer.from([0]));
  };
  let bodyBuf = body;
  if (err) {
    const d = Buffer.from(text || '');
    bodyBuf = Buffer.alloc(4 + d.length + 1);
    bodyBuf.writeUInt32LE(d.length);
    d.copy(bodyBuf, 4);
  }
  push(Buffer.from([0x6c, err ? 3 : 2, 1, 1]));
  u32(bodyBuf.length);
  u32(serial);
  const lb = u32(0);
  pad(8);
  const start = len;
  pad(8);
  push(Buffer.from([5, 1, 0x75, 0]));
  u32(replySerial);
  if (err) {
    pad(8);
    push(Buffer.from([4, 1, 0x73, 0]));
    str(err);
    pad(8);
    push(Buffer.from([8, 1, 0x67, 0]));
    push(Buffer.from([1, 0x73, 0]));
  }
  lb.writeUInt32LE(len - start);
  pad(8);
  push(bodyBuf);
  return Buffer.concat(parts);
}

function fakeBus(socketPath) {
  const calls = [];
  const answers = [];
  try {
    fs.unlinkSync(socketPath);
  } catch (e) {
    if (e.code !== 'ENOENT') throw e;
  }
  const server = net.createServer((sock) => {
    let buf = Buffer.alloc(0);
    let stage = 'nul';
    let serial = 100;
    sock.on('error', () => sock.destroy());
    sock.on('data', (d) => {
      buf = Buffer.concat([buf, d]);
      if (stage === 'nul') {
        if (buf[0] !== 0) return sock.destroy();
        buf = buf.subarray(1);
        stage = 'auth';
      }
      while (stage !== 'msgs') {
        const i = buf.indexOf('\r\n');
        if (i < 0) return undefined;
        const line = buf.toString('latin1', 0, i);
        buf = buf.subarray(i + 2);
        if (stage === 'auth') {
          if (!/^AUTH EXTERNAL [0-9a-f]+$/.test(line)) return sock.destroy();
          sock.write('OK 0123456789abcdef0123456789abcdef\r\n');
          stage = 'begin';
        } else if (line === 'BEGIN') stage = 'msgs';
        else return sock.destroy();
      }
      for (;;) {
        const m = decodeMessage(buf);
        if (!m) return undefined;
        const raw = buf.subarray(0, m.total);
        buf = buf.subarray(m.total);
        if (m.member === 'Hello') {
          sock.write(reply(serial++, m.serial));
          continue;
        }
        const arg = m.sig === 'b' ? raw.readUInt32LE(m.bodyStart) : undefined;
        calls.push({ path: m.path, iface: m.iface, member: m.member, sig: m.sig || '', arg });
        const a = answers.shift() || {};
        if (a.silent) continue;
        const answer = reply(serial++, m.serial, a.error, a.text);
        if (a.wait) setTimeout(() => sock.write(answer), a.wait);
        else sock.write(answer);
      }
    });
  });
  return {
    calls,
    answers,
    listen: () => new Promise((res) => server.listen(socketPath, res)),
    close: () => new Promise((res) => server.close(res)),
  };
}

module.exports = { fakeBus };
