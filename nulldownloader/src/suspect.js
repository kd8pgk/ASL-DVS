const Q = require('./quarantine');

const MAX_EXCERPT = 48 * 1024;
const WINDOW = 4096;
const IMAGE_KINDS = ['png', 'jpg', 'gif', 'webp'];
const PNG_SIG = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
const PNG_KEEP = new Set(['IHDR', 'PLTE', 'IDAT', 'IEND', 'tRNS', 'gAMA', 'cHRM', 'sRGB', 'iCCP', 'sBIT', 'pHYs', 'bKGD', 'acTL', 'fcTL', 'fdAT']);
const PNG_TEXT = new Set(['tEXt', 'zTXt', 'iTXt', 'eXIf']);
const WEBP_KEEP = new Set(['VP8 ', 'VP8L', 'VP8X', 'ALPH', 'ANIM', 'ANMF', 'ICCP']);
const WEB_TAG_RE = /<(script|html|iframe|object|embed)\b/gi;

function kindOf(name, type, buf) {
  const k = Q.kindOfHead(buf.subarray(0, 64));
  return IMAGE_KINDS.includes(k) ? k : '';
}

function pngChunks(buf) {
  if (buf.length < 8 || !buf.subarray(0, 8).equals(PNG_SIG)) return null;
  const out = [];
  let at = 8;
  while (at + 12 <= buf.length) {
    const len = buf.readUInt32BE(at);
    const type = buf.toString('latin1', at + 4, at + 8);
    const end = at + 12 + len;
    if (len > 0x7fffffff || end > buf.length || !/^[A-Za-z]{4}$/.test(type)) return null;
    out.push({ type, start: at, end, dataStart: at + 8, dataEnd: at + 8 + len });
    at = end;
    if (type === 'IEND') return { chunks: out, end: at };
  }
  return null;
}

function jpegParts(buf) {
  if (buf.length < 4 || buf[0] !== 0xff || buf[1] !== 0xd8) return null;
  const out = [];
  let at = 2;
  while (at + 4 <= buf.length) {
    if (buf[at] !== 0xff) return null;
    let m = buf[at + 1];
    while (m === 0xff && at + 2 < buf.length) {
      at += 1;
      m = buf[at + 1];
    }
    if (m === 0xd9) return { parts: out, end: at + 2 };
    if ((m >= 0xd0 && m <= 0xd7) || m === 0x01) {
      at += 2;
      continue;
    }
    const len = buf.readUInt16BE(at + 2);
    if (len < 2 || at + 2 + len > buf.length) return null;
    let end = at + 2 + len;
    if (m === 0xda) {
      let p = end;
      while (p + 1 < buf.length) {
        if (buf[p] === 0xff) {
          const n = buf[p + 1];
          if (n !== 0x00 && !(n >= 0xd0 && n <= 0xd7) && n !== 0xff) break;
        }
        p += 1;
      }
      if (p + 1 >= buf.length) return null;
      end = p;
    }
    out.push({ marker: m, start: at, end });
    at = end;
  }
  return null;
}

function gifParts(buf) {
  if (buf.length < 13 || !/^GIF8[79]a$/.test(buf.toString('latin1', 0, 6))) return null;
  const flags = buf[10];
  let at = 13 + (flags & 0x80 ? 3 * (1 << ((flags & 7) + 1)) : 0);
  if (at > buf.length) return null;
  const out = [{ kind: 'head', start: 0, end: at }];
  const subBlocks = (p) => {
    while (p < buf.length) {
      const n = buf[p];
      p += 1 + n;
      if (n === 0) return p;
    }
    return -1;
  };
  while (at < buf.length) {
    const b = buf[at];
    if (b === 0x3b) return { parts: out, end: at + 1 };
    if (b === 0x2c) {
      if (at + 10 > buf.length) return null;
      const f = buf[at + 9];
      let p = at + 10 + (f & 0x80 ? 3 * (1 << ((f & 7) + 1)) : 0) + 1;
      p = subBlocks(p);
      if (p < 0) return null;
      out.push({ kind: 'image', start: at, end: p });
      at = p;
    } else if (b === 0x21) {
      const label = buf[at + 1];
      const p = subBlocks(at + 2);
      if (p < 0) return null;
      let kind = 'other';
      if (label === 0xf9) kind = 'control';
      else if (label === 0xfe) kind = 'comment';
      else if (label === 0xff) kind = buf.toString('latin1', at + 3, at + 14) === 'NETSCAPE2.0' ? 'loop' : 'app';
      out.push({ kind, start: at, end: p });
      at = p;
    } else return null;
  }
  return null;
}

function webpChunks(buf) {
  if (buf.length < 12 || buf.toString('latin1', 0, 4) !== 'RIFF' || buf.toString('latin1', 8, 12) !== 'WEBP') return null;
  const riffEnd = Math.min(buf.length, 8 + buf.readUInt32LE(4));
  const out = [];
  let at = 12;
  while (at + 8 <= riffEnd) {
    const type = buf.toString('latin1', at, at + 4);
    const len = buf.readUInt32LE(at + 4);
    const end = at + 8 + len + (len & 1);
    if (end > buf.length) return null;
    out.push({ type, start: at, end });
    at = end;
  }
  return { chunks: out, end: riffEnd };
}

function imageEnd(kind, buf) {
  if (kind === 'png') return (pngChunks(buf) || {}).end || 0;
  if (kind === 'jpg') return (jpegParts(buf) || {}).end || 0;
  if (kind === 'gif') return (gifParts(buf) || {}).end || 0;
  if (kind === 'webp') return (webpChunks(buf) || {}).end || 0;
  return 0;
}

function textRegions(kind, buf) {
  const out = [];
  if (kind === 'png') {
    for (const c of (pngChunks(buf) || { chunks: [] }).chunks) if (PNG_TEXT.has(c.type) || !PNG_KEEP.has(c.type)) out.push({ label: `the picture's ${c.type} block`, start: c.dataStart, end: c.dataEnd });
  } else if (kind === 'jpg') {
    for (const p of (jpegParts(buf) || { parts: [] }).parts) if (p.marker === 0xfe || (p.marker >= 0xe1 && p.marker <= 0xef && p.marker !== 0xee)) out.push({ label: p.marker === 0xfe ? 'the picture\'s comment' : `the picture's APP${p.marker - 0xe0} block`, start: p.start + 4, end: p.end });
  } else if (kind === 'gif') {
    for (const p of (gifParts(buf) || { parts: [] }).parts) if (p.kind === 'comment' || p.kind === 'app' || p.kind === 'other') out.push({ label: `the picture's ${p.kind === 'comment' ? 'comment' : 'extension'} block`, start: p.start, end: p.end });
  } else if (kind === 'webp') {
    for (const c of (webpChunks(buf) || { chunks: [] }).chunks) if (!WEBP_KEEP.has(c.type)) out.push({ label: `the picture's ${c.type.trim()} block`, start: c.start + 8, end: c.end });
  }
  return out;
}

function findings(kind, buf) {
  const regions = [];
  const end = kind ? imageEnd(kind, buf) : 0;
  if (end > 0 && end < buf.length) regions.push({ label: 'data after the end of the picture', start: end, end: buf.length });
  regions.push(...textRegions(kind, buf));
  const text = buf.toString('latin1');
  for (const m of text.matchAll(WEB_TAG_RE)) {
    const close = text.toLowerCase().indexOf(`</${m[1].toLowerCase()}`, m.index);
    regions.push({ label: `web page code (<${m[1].toLowerCase()}>)`, start: m.index, end: close > 0 ? Math.min(close + 12, m.index + WINDOW * 4) : Math.min(buf.length, m.index + WINDOW) });
  }
  let s = text.indexOf('#!/');
  while (s >= 0 && regions.length < 50) {
    regions.push({ label: 'a script (#!)', start: s, end: Math.min(buf.length, s + WINDOW) });
    s = text.indexOf('#!/', s + 3);
  }
  for (const [sig, label] of [['\x7fELF', 'a Linux program (ELF)'], ['MZ', 'a Windows program (MZ)']]) {
    let p = text.indexOf(sig);
    while (p >= 0 && regions.length < 50) {
      if (sig !== 'MZ' || (p + 0x40 <= buf.length && (() => {
        const lf = buf.readUInt32LE(p + 0x3c);
        return lf >= 0x40 && lf <= 0x1000 && p + lf + 4 <= buf.length && buf.toString('latin1', p + lf, p + lf + 4) === 'PE\0\0';
      })())) regions.push({ label, start: p, end: Math.min(buf.length, p + WINDOW) });
      p = text.indexOf(sig, p + 2);
    }
  }
  return merge(regions);
}

function merge(regions) {
  const sorted = regions.filter((r) => r.end > r.start).sort((a, b) => a.start - b.start);
  const out = [];
  for (const r of sorted) {
    const last = out[out.length - 1];
    if (last && r.start <= last.end) {
      last.end = Math.max(last.end, r.end);
      if (!last.label.includes(r.label)) last.label = `${last.label}; ${r.label}`;
    } else out.push({ ...r });
  }
  return out;
}

function printable(buf) {
  const runs = [];
  let cur = '';
  for (const b of buf) {
    if ((b >= 0x20 && b < 0x7f) || b === 0x09 || b === 0x0a || b === 0x0d) cur += String.fromCharCode(b);
    else {
      if (cur.trim().length >= 4) runs.push(cur);
      cur = '';
    }
  }
  if (cur.trim().length >= 4) runs.push(cur);
  return runs.join('\n');
}

function hex(buf) {
  return [...buf.subarray(0, 64)].map((b) => b.toString(16).padStart(2, '0')).join(' ');
}

function excerpt(regions, buf) {
  let out = '';
  let cut = false;
  for (const r of regions) {
    const part = buf.subarray(r.start, r.end);
    const block = `--- ${r.label}, bytes ${r.start}-${r.end - 1} (${r.end - r.start} bytes) ---\nfirst bytes (hex): ${hex(part)}\nreadable text:\n${printable(part)}\n\n`;
    if (out.length + block.length > MAX_EXCERPT) {
      out += block.slice(0, Math.max(0, MAX_EXCERPT - out.length));
      cut = true;
      break;
    }
    out += block;
  }
  return { text: out, cut };
}

function cleanPng(buf) {
  const p = pngChunks(buf);
  if (!p) return null;
  const parts = [PNG_SIG];
  for (const c of p.chunks) if (PNG_KEEP.has(c.type)) parts.push(buf.subarray(c.start, c.end));
  return Buffer.concat(parts);
}

function cleanJpeg(buf) {
  const p = jpegParts(buf);
  if (!p) return null;
  const parts = [Buffer.from([0xff, 0xd8])];
  for (const s of p.parts) {
    const m = s.marker;
    const keep = m === 0xdb || m === 0xc4 || m === 0xdd || m === 0xda || m === 0xe0 || m === 0xee || (m >= 0xc0 && m <= 0xcf && m !== 0xc4 && m !== 0xc8 && m !== 0xcc);
    if (keep) parts.push(buf.subarray(s.start, s.end));
  }
  parts.push(Buffer.from([0xff, 0xd9]));
  return Buffer.concat(parts);
}

function cleanGif(buf) {
  const p = gifParts(buf);
  if (!p) return null;
  const parts = p.parts.filter((x) => x.kind === 'head' || x.kind === 'image' || x.kind === 'control' || x.kind === 'loop').map((x) => buf.subarray(x.start, x.end));
  return Buffer.concat([...parts, Buffer.from([0x3b])]);
}

function cleanWebp(buf) {
  const p = webpChunks(buf);
  if (!p) return null;
  const chunks = p.chunks.filter((c) => WEBP_KEEP.has(c.type)).map((c) => {
    const b = Buffer.from(buf.subarray(c.start, c.end));
    if (c.type === 'VP8X' && b.length >= 9) b[8] &= ~0x0c;
    return b;
  });
  const body = Buffer.concat([Buffer.from('WEBP', 'latin1'), ...chunks]);
  const head = Buffer.alloc(8);
  head.write('RIFF', 0, 'latin1');
  head.writeUInt32LE(body.length, 4);
  return Buffer.concat([head, body]);
}

function clean(kind, buf) {
  if (kind === 'png') return cleanPng(buf);
  if (kind === 'jpg') return cleanJpeg(buf);
  if (kind === 'gif') return cleanGif(buf);
  if (kind === 'webp') return cleanWebp(buf);
  return null;
}

function cleanName(name, kind) {
  const ext = Q.KINDS[kind] ? Q.KINDS[kind].ext : '';
  const base = String(name || 'picture').replace(/\.[A-Za-z0-9]{1,6}$/, '');
  return Q.safeFileName(`${base} (cleaned)${ext}`);
}

function cleanCopy(name, type, buf) {
  const kind = kindOf(name, type, buf);
  if (!kind) return { error: 'only a PNG, JPG, GIF or WebP picture can be cleaned' };
  const out = clean(kind, buf);
  if (!out) return { error: 'the picture is damaged, so a clean copy could not be made' };
  const outName = cleanName(name, kind);
  const v = Q.checkBuffer(outName, Q.KINDS[kind].mimes[0], out, true);
  if (v.verdict !== 'clean') return { error: `the cleaned copy still fails the check (${v.reason})` };
  if (findings(kind, out).length) return { error: 'the cleaned copy still carries extra data' };
  return { buf: out, name: outName, kind, removed: buf.length - out.length };
}

function inspect(name, type, buf) {
  const kind = kindOf(name, type, buf);
  const regions = findings(kind, buf);
  const ex = excerpt(regions, buf);
  return { kind, regions: regions.map(({ label, start, end }) => ({ label, start, end })), excerpt: ex.text, cut: ex.cut, cleanable: Boolean(kind) };
}

module.exports = { MAX_EXCERPT, kindOf, findings, excerpt, printable, clean, cleanCopy, inspect, imageEnd, pngChunks, jpegParts, gifParts, webpChunks };
