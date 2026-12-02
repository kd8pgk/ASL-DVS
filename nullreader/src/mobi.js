const H = require('./html');
const B = require('./blocks');

const MAX_TEXT = 64 * 1024 * 1024;

class MobiError extends Error {}

function isMobi(buf) {
  if (buf.length < 86) return false;
  const kind = buf.subarray(60, 68).toString('latin1');
  return kind === 'BOOKMOBI' || kind === 'TEXtREAd';
}

function records(buf) {
  const n = buf.readUInt16BE(76);
  if (!n || 78 + n * 8 > buf.length) throw new MobiError('the e-book file is damaged');
  const offs = [];
  for (let k = 0; k < n; k += 1) offs.push(buf.readUInt32BE(78 + k * 8));
  return offs.map((o, k) => {
    const end = k + 1 < n ? offs[k + 1] : buf.length;
    if (o > end || end > buf.length) throw new MobiError('the e-book file is damaged');
    return buf.subarray(o, end);
  });
}

function palmdoc(input, cap = MAX_TEXT) {
  const out = Buffer.alloc(Math.min(cap, Math.max(4096, input.length * 8)));
  let o = 0;
  let i = 0;
  let buf = out;
  const ensure = (n) => {
    if (o + n <= buf.length) return;
    if (o + n > cap) throw new MobiError('the e-book text is too large');
    const bigger = Buffer.alloc(Math.min(cap, Math.max(buf.length * 2, o + n)));
    buf.copy(bigger, 0, 0, o);
    buf = bigger;
  };
  while (i < input.length) {
    const c = input[i++];
    if (c >= 1 && c <= 8) {
      ensure(c);
      for (let k = 0; k < c && i < input.length; k += 1) buf[o++] = input[i++];
    } else if (c < 0x80) {
      ensure(1);
      buf[o++] = c;
    } else if (c >= 0xc0) {
      ensure(2);
      buf[o++] = 0x20;
      buf[o++] = c ^ 0x80;
    } else {
      if (i >= input.length) break;
      const x = ((c << 8) | input[i++]) & 0x3fff;
      const dist = x >> 3;
      const len = (x & 7) + 3;
      if (dist === 0 || dist > o) throw new MobiError('the e-book text is damaged');
      ensure(len);
      for (let k = 0; k < len; k += 1) {
        buf[o] = buf[o - dist];
        o += 1;
      }
    }
  }
  return buf.subarray(0, o);
}

function trailingEntrySize(data, size) {
  let bitpos = 0;
  let result = 0;
  while (size > 0) {
    const v = data[size - 1];
    result |= (v & 0x7f) << bitpos;
    bitpos += 7;
    size -= 1;
    if ((v & 0x80) !== 0 || bitpos >= 28) break;
  }
  return result;
}

function trailingSize(data, flags) {
  let num = 0;
  let f = flags >> 1;
  while (f) {
    if (f & 1) num += trailingEntrySize(data, data.length - num);
    f >>= 1;
  }
  if (flags & 1 && data.length - num - 1 >= 0) num += (data[data.length - num - 1] & 0x3) + 1;
  return Math.min(num, data.length);
}

const HUFF_MAX_DEPTH = 24;
const HUFF_MAX_PHRASES = 1 << 20;

function huffTagOk(b, tag, len) {
  return b.length >= 8 && b.subarray(0, 4).toString('latin1') === tag && b.readUInt32BE(4) === len;
}

function loadHuffcdic(huff, cdics) {
  if (huff.length < 16 || !huffTagOk(huff, 'HUFF', 0x18)) throw new MobiError('the e-book file is damaged');
  const off1 = huff.readUInt32BE(8);
  const off2 = huff.readUInt32BE(12);
  if (off1 + 256 * 4 > huff.length || off2 + 64 * 4 > huff.length) throw new MobiError('the e-book file is damaged');
  const dict1 = [];
  for (let i = 0; i < 256; i += 1) {
    const v = huff.readUInt32BE(off1 + i * 4);
    const codelen = v & 0x1f;
    const term = (v & 0x80) !== 0;
    if (codelen === 0 || (codelen <= 8 && !term)) throw new MobiError('the e-book file is damaged');
    dict1.push({ codelen, term, max: Math.floor(v / 256) });
  }
  const mincode = [0];
  const maxcode = [0];
  for (let len = 1; len <= 32; len += 1) {
    const mn = huff.readUInt32BE(off2 + (len - 1) * 8);
    const mx = huff.readUInt32BE(off2 + (len - 1) * 8 + 4);
    mincode.push(mn * 2 ** (32 - len));
    maxcode.push((mx + 1) * 2 ** (32 - len) - 1);
  }
  const phrases = [];
  for (const cdic of cdics) {
    if (cdic.length < 16 || !huffTagOk(cdic, 'CDIC', 0x10)) throw new MobiError('the e-book file is damaged');
    const count = cdic.readUInt32BE(8);
    const bits = cdic.readUInt32BE(12);
    if (bits > 16) throw new MobiError('the e-book file is damaged');
    const n = Math.min(2 ** bits, count - phrases.length);
    if (n < 0 || phrases.length + n > HUFF_MAX_PHRASES || 16 + n * 2 > cdic.length) throw new MobiError('the e-book file is damaged');
    for (let i = 0; i < n; i += 1) {
      const off = cdic.readUInt16BE(16 + i * 2);
      if (16 + off + 2 > cdic.length) throw new MobiError('the e-book file is damaged');
      const blen = cdic.readUInt16BE(16 + off);
      const len = blen & 0x7fff;
      if (18 + off + len > cdic.length) throw new MobiError('the e-book file is damaged');
      phrases.push({ data: Buffer.from(cdic.subarray(18 + off, 18 + off + len)), plain: (blen & 0x8000) !== 0 });
    }
  }
  return { dict1, mincode, maxcode, phrases };
}

function huffUnpack(h, input, cap = MAX_TEXT, depth = 0) {
  if (depth > HUFF_MAX_DEPTH) throw new MobiError('the e-book text is damaged');
  const data = Buffer.concat([input, Buffer.alloc(8)]);
  let bitsleft = input.length * 8;
  let pos = 0;
  let x = data.readBigUInt64BE(0);
  let n = 32;
  const parts = [];
  let total = 0;
  for (;;) {
    if (n <= 0) {
      pos += 4;
      if (pos + 8 > data.length) break;
      x = data.readBigUInt64BE(pos);
      n += 32;
    }
    const code = Number((x >> BigInt(n)) & 0xffffffffn);
    const e = h.dict1[Math.floor(code / 2 ** 24)];
    let codelen = e.codelen;
    let max;
    if (e.term) {
      max = (e.max + 1) * 2 ** (32 - codelen) - 1;
    } else {
      while (codelen < 32 && code < h.mincode[codelen]) codelen += 1;
      max = h.maxcode[codelen];
    }
    n -= codelen;
    bitsleft -= codelen;
    if (bitsleft < 0) break;
    const r = Math.floor((max - code) / 2 ** (32 - codelen));
    const ph = h.phrases[r];
    if (!ph) throw new MobiError('the e-book text is damaged');
    if (!ph.plain) {
      ph.data = huffUnpack(h, ph.data, cap, depth + 1);
      ph.plain = true;
    }
    parts.push(ph.data);
    total += ph.data.length;
    if (total > cap) throw new MobiError('the e-book text is too large');
  }
  return Buffer.concat(parts);
}

function base32(s) {
  let n = 0;
  for (const ch of String(s).toUpperCase()) {
    const d = parseInt(ch, 32);
    if (!Number.isFinite(d)) return -1;
    n = n * 32 + d;
  }
  return n;
}

function readMobi(buf) {
  if (!isMobi(buf)) throw new MobiError('this is not a MOBI or AZW3 e-book');
  const recs = records(buf);
  const r0 = recs[0];
  if (r0.length < 16) throw new MobiError('the e-book file is damaged');
  const compression = r0.readUInt16BE(0);
  const textRecords = r0.readUInt16BE(8);
  const encryption = r0.readUInt16BE(12);
  if (encryption !== 0) throw new MobiError('this e-book is locked with DRM, so it cannot be read');
  if (compression !== 1 && compression !== 2 && compression !== 17480) throw new MobiError('this e-book uses a compression Null Reader does not know');
  const mobi = r0.length >= 24 && r0.subarray(16, 20).toString('latin1') === 'MOBI';
  const hlen = mobi ? r0.readUInt32BE(20) : 0;
  const encoding = mobi ? r0.readUInt32BE(28) : 1252;
  const version = mobi && r0.length >= 40 ? r0.readUInt32BE(36) : 0;
  let title = '';
  let firstImage = -1;
  let extra = 0;
  let fdst = -1;
  if (mobi) {
    const nameOff = r0.readUInt32BE(84);
    const nameLen = r0.readUInt32BE(88);
    if (nameOff + nameLen <= r0.length && nameLen < 4096) title = r0.subarray(nameOff, nameOff + nameLen).toString(encoding === 65001 ? 'utf8' : 'latin1');
    if (r0.length >= 112) firstImage = r0.readUInt32BE(108);
    if (hlen >= 0xe4 && r0.length >= 0xf4) extra = r0.readUInt16BE(0xf2);
    if (version >= 8 && hlen >= 0xb8 && r0.length >= 0xc4) fdst = r0.readUInt32BE(0xc0);
  }
  if (textRecords < 1 || textRecords >= recs.length) throw new MobiError('the e-book file is damaged');
  let huffTables = null;
  if (compression === 17480) {
    const first = r0.length >= 120 ? r0.readUInt32BE(112) : 0;
    const count = r0.length >= 120 ? r0.readUInt32BE(116) : 0;
    if (first <= 0 || count < 2 || first + count > recs.length) throw new MobiError('the e-book file is damaged');
    huffTables = loadHuffcdic(recs[first], recs.slice(first + 1, first + count));
  }
  const parts = [];
  let total = 0;
  for (let k = 1; k <= textRecords; k += 1) {
    let rec = recs[k];
    if (extra) rec = rec.subarray(0, rec.length - trailingSize(rec, extra));
    const plain = compression === 2 ? palmdoc(rec, MAX_TEXT - total) : compression === 17480 ? huffUnpack(huffTables, rec, MAX_TEXT - total) : rec;
    total += plain.length;
    if (total > MAX_TEXT) throw new MobiError('the e-book text is too large');
    parts.push(plain);
  }
  let raw = Buffer.concat(parts);
  if (fdst > 0 && fdst < recs.length) {
    const f = recs[fdst];
    if (f.length >= 20 && f.subarray(0, 4).toString('latin1') === 'FDST') {
      const end = f.readUInt32BE(16);
      if (end > 0 && end <= raw.length) raw = raw.subarray(0, end);
    }
  }
  let html;
  try {
    html = new TextDecoder(encoding === 65001 ? 'utf-8' : 'windows-1252').decode(raw);
  } catch {
    html = raw.toString('latin1');
  }
  const images = B.createImages();
  const image = (src, el) => {
    let n = -1;
    const rec = el && el.attrs && el.attrs.recindex;
    if (rec) n = Number(rec);
    else {
      const m = /^kindle:embed:([0-9A-Va-v]{1,6})/.exec(String(src));
      if (m) n = base32(m[1]);
    }
    if (!(n > 0) || firstImage < 0 || firstImage === 0xffffffff) return '';
    const idx = firstImage + n - 1;
    if (idx <= 0 || idx >= recs.length) return '';
    return images.dataUri(Buffer.from(recs[idx]));
  };
  const blocks = H.htmlToBlocks(html, { image });
  if (!blocks.length) throw new MobiError('no text was found in this e-book');
  return B.finish(blocks, title);
}

module.exports = { MobiError, isMobi, palmdoc, trailingSize, base32, loadHuffcdic, huffUnpack, readMobi };
