const test = require('node:test');
const assert = require('node:assert/strict');
const SU = require('../src/suspect');
const Q = require('../src/quarantine');

function frame() {
  const f = Buffer.alloc(417);
  f[0] = 0xff;
  f[1] = 0xfb;
  f[2] = 0x90;
  return f;
}

function id3v2(size) {
  const h = Buffer.from('ID3\x03\x00\x00\x00\x00\x00\x00', 'latin1');
  h[6] = (size >> 21) & 0x7f;
  h[7] = (size >> 14) & 0x7f;
  h[8] = (size >> 7) & 0x7f;
  h[9] = size & 0x7f;
  return Buffer.concat([h, Buffer.from('x'.repeat(size))]);
}

function mp3(extra = true) {
  const tag = Buffer.alloc(128);
  tag.write('TAG', 'latin1');
  return Buffer.concat(extra ? [id3v2(40), frame(), frame(), frame(), tag] : [frame(), frame(), frame()]);
}

function le(n) {
  const b = Buffer.alloc(4);
  b.writeUInt32LE(n);
  return b;
}

function wavChunk(tag, data) {
  return Buffer.concat([Buffer.from(tag, 'latin1'), le(data.length), data, data.length & 1 ? Buffer.alloc(1) : Buffer.alloc(0)]);
}

function wav(extra) {
  const fmt = Buffer.alloc(16);
  fmt.writeUInt16LE(1, 0);
  fmt.writeUInt16LE(1, 2);
  fmt.writeUInt32LE(8000, 4);
  fmt.writeUInt32LE(16000, 8);
  fmt.writeUInt16LE(2, 12);
  fmt.writeUInt16LE(16, 14);
  const body = Buffer.concat([Buffer.from('WAVE'), wavChunk('fmt ', fmt), ...(extra ? [wavChunk('LIST', Buffer.from('INFOhidden text here'))] : []), wavChunk('data', Buffer.alloc(100))]);
  return Buffer.concat([Buffer.from('RIFF'), le(body.length), body]);
}

function el(idBytes, data) {
  const len = Buffer.alloc(8);
  len[0] = 0x01;
  len.writeUIntBE(data.length, 2, 6);
  return Buffer.concat([Buffer.from(idBytes), len, data]);
}

function webm(extra) {
  const ebml = el([0x1a, 0x45, 0xdf, 0xa3], Buffer.from('webm'));
  const kids = [el([0x15, 0x49, 0xa9, 0x66], Buffer.from('info')), el([0x16, 0x54, 0xae, 0x6b], Buffer.from('tracks'))];
  if (extra) kids.push(el([0x12, 0x54, 0xc3, 0x67], Buffer.from('<script>alert(1)</script>')));
  kids.push(el([0x1f, 0x43, 0xb6, 0x75], Buffer.alloc(50)));
  return Buffer.concat([ebml, el([0x18, 0x53, 0x80, 0x67], Buffer.concat(kids))]);
}

function box(tag, data) {
  const h = Buffer.alloc(8);
  h.writeUInt32BE(8 + data.length);
  h.write(tag, 4, 'latin1');
  return Buffer.concat([h, data]);
}

function mp4(extra) {
  const parts = [box('ftyp', Buffer.from('isom\0\0\0\0isom')), box('moov', box('trak', Buffer.alloc(20)))];
  if (extra) parts.push(box('udta', Buffer.from('hidden camera notes')));
  parts.push(box('mdat', Buffer.alloc(60)));
  return Buffer.concat(parts);
}

const cases = [
  ['mp3', 'a.mp3', () => mp3(true), () => mp3(false)],
  ['wav', 'a.wav', () => wav(true), () => wav(false)],
  ['webm', 'a.webm', () => webm(true), () => webm(false)],
  ['mp4', 'a.mp4', () => mp4(true), () => mp4(false)],
];

for (const [kind, name, dirty, tidy] of cases) {
  test(`${kind}: extra parts are found and a clean copy is made`, () => {
    const d = dirty();
    assert.equal(SU.kindOf(name, '', d), kind);
    const look = SU.inspect(name, '', d);
    assert.ok(look.cleanable);
    assert.ok(look.regions.length > 0, 'regions found');
    const r = SU.cleanCopy(name, '', d);
    assert.ok(r.buf, r.error);
    assert.ok(r.removed > 0);
    assert.equal(SU.findings(kind, r.buf).length, 0);
    assert.equal(Q.checkBuffer(r.name, Q.KINDS[kind].mimes[0], r.buf, true).verdict, 'clean');
  });

  test(`${kind}: a file with nothing extra has no findings`, () => {
    assert.equal(SU.findings(kind, tidy()).length, 0);
  });

  test(`${kind}: cut-off and damaged input does not throw`, () => {
    const d = dirty();
    for (let n = 0; n < d.length; n += Math.max(1, Math.floor(d.length / 40))) {
      SU.findings(kind, d.subarray(0, n));
      SU.clean(kind, d.subarray(0, n));
    }
    const bad = Buffer.from(d);
    for (let i = 0; i < bad.length; i += 7) bad[i] ^= 0x5a;
    SU.findings(kind, bad);
    SU.clean(kind, bad);
  });
}

test('trailing data after an mp4 is found', () => {
  const d = Buffer.concat([mp4(false), Buffer.from('MZ' + 'x'.repeat(100))]);
  assert.ok(SU.findings('mp4', d).some((r) => r.label.startsWith('data after the end of the file')));
});
