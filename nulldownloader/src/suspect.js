const Q = require('./quarantine');

const MAX_EXCERPT = 48 * 1024;
const WINDOW = 4096;
const IMAGE_KINDS = ['png', 'jpg', 'gif', 'webp'];
const MEDIA_KINDS = ['mp3', 'wav', 'webm', 'mp4'];
const CLEANABLE = IMAGE_KINDS.concat(MEDIA_KINDS);
const MAX_CLEAN = 64 * 1024 * 1024;
const WAV_KEEP = new Set(['fmt ', 'data', 'fact']);
const MP4_KEEP = new Set(['ftyp', 'styp', 'moov', 'mdat', 'moof', 'sidx', 'mfra']);
const MP4_FREE = new Set(['free', 'skip', 'wide']);
const MP4_NEST = new Set(['udta', 'meta', 'uuid']);
const WEBM_KEEP = new Set(['Info', 'Tracks', 'Cluster']);
const WEBM_NAMES = new Map([
  [0x1a45dfa3, 'EBML'], [0x18538067, 'Segment'], [0x114d9b74, 'SeekHead'], [0x1549a966, 'Info'], [0x1654ae6b, 'Tracks'],
  [0x1f43b675, 'Cluster'], [0x1c53bb6b, 'Cues'], [0x1254c367, 'Tags'], [0x1941a469, 'Attachments'], [0x1043a770, 'Chapters'], [0xec, 'Void'],
]);
const MP3_BITRATES = [
  [32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448],
  [32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384],
  [32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320],
  [32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256],
  [8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160],
];
const MP3_RATES = [[11025, 12000, 8000], [0, 0, 0], [22050, 24000, 16000], [44100, 48000, 32000]];
const PNG_SIG = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
const PNG_KEEP = new Set(['IHDR', 'PLTE', 'IDAT', 'IEND', 'tRNS', 'gAMA', 'cHRM', 'sRGB', 'iCCP', 'sBIT', 'pHYs', 'bKGD', 'acTL', 'fcTL', 'fdAT']);
const PNG_TEXT = new Set(['tEXt', 'zTXt', 'iTXt', 'eXIf']);
const WEBP_KEEP = new Set(['VP8 ', 'VP8L', 'VP8X', 'ALPH', 'ANIM', 'ANMF', 'ICCP']);
const WEB_TAG_RE = /<(script|html|iframe|object|embed)\b/gi;

function kindOf(name, type, buf) {
  const k = Q.kindOfHead(buf.subarray(0, 64));
  return CLEANABLE.includes(k) ? k : '';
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

function noun(kind) {
  return IMAGE_KINDS.includes(kind) ? 'picture' : 'file';
}

function mp3Frame(b, at) {
  if (at + 4 > b.length || b[at] !== 0xff || (b[at + 1] & 0xe0) !== 0xe0) return 0;
  const ver = (b[at + 1] >> 3) & 3;
  const layer = (b[at + 1] >> 1) & 3;
  const br = b[at + 2] >> 4;
  const sr = (b[at + 2] >> 2) & 3;
  const pad = (b[at + 2] >> 1) & 1;
  if (ver === 1 || layer === 0 || br === 0 || br === 15 || sr === 3) return 0;
  const l = 4 - layer;
  const row = ver === 3 ? l - 1 : l === 1 ? 3 : 4;
  const rate = MP3_RATES[ver][sr];
  const kbps = MP3_BITRATES[row][br - 1] * 1000;
  const len = l === 1 ? (Math.floor(12 * kbps / rate) + pad) * 4 : Math.floor((l === 3 && ver !== 3 ? 72 : 144) * kbps / rate) + pad;
  return len < 4 ? 0 : len;
}

function mp3Chain(b, at) {
  const len = mp3Frame(b, at);
  if (len === 0 || at + len > b.length) return false;
  return at + len === b.length || mp3Frame(b, at + len) > 0 || (b.length - (at + len) >= 3 && b.toString('latin1', at + len, at + len + 3) === 'TAG');
}

function mp3Parts(b) {
  const out = [];
  let at = 0;
  if (b.length >= 10 && b.toString('latin1', 0, 3) === 'ID3') {
    for (let i = 6; i <= 9; i += 1) if (b[i] & 0x80) return null;
    at = 10 + ((b[6] << 21) | (b[7] << 14) | (b[8] << 7) | b[9]) + (b[5] & 0x10 ? 10 : 0);
    if (at > b.length) return null;
    out.push({ tag: 'id3v2', start: 0, end: at, dataStart: 0, dataEnd: at });
  }
  let frames = 0;
  let runStart = -1;
  let last = at;
  while (at < b.length) {
    const len = mp3Frame(b, at);
    if (len > 0 && at + len <= b.length && (frames > 0 || mp3Chain(b, at))) {
      if (runStart < 0) runStart = at;
      frames += 1;
      at += len;
      last = at;
      continue;
    }
    if (runStart >= 0) {
      out.push({ tag: 'frames', start: runStart, end: at, dataStart: runStart, dataEnd: at });
      runStart = -1;
    }
    let p = at + 1;
    while (p < b.length && !mp3Chain(b, p)) p += 1;
    if (frames === 0 && p >= b.length) return null;
    const tag = b.length - at === 128 && b.toString('latin1', at, at + 3) === 'TAG' ? 'id3v1' : b.toString('latin1', at, Math.min(b.length, at + 8)) === 'APETAGEX' ? 'ape' : 'junk';
    out.push({ tag, start: at, end: p, dataStart: at, dataEnd: p });
    at = p;
  }
  if (runStart >= 0) out.push({ tag: 'frames', start: runStart, end: at, dataStart: runStart, dataEnd: at });
  if (frames === 0) return null;
  return { parts: out, end: last };
}

function riffParts(b, form) {
  if (b.length < 12 || b.toString('latin1', 0, 4) !== 'RIFF' || b.toString('latin1', 8, 12) !== form) return null;
  const riffEnd = Math.min(b.length, 8 + b.readUInt32LE(4));
  const out = [];
  let at = 12;
  while (at + 8 <= riffEnd) {
    const tag = b.toString('latin1', at, at + 4);
    const len = b.readUInt32LE(at + 4);
    const end = at + 8 + len + (len & 1);
    if (end > b.length) return null;
    out.push({ tag, start: at, end, dataStart: at + 8, dataEnd: Math.min(end, at + 8 + len) });
    at = end;
  }
  return { parts: out, end: riffEnd };
}

function wavParts(b) {
  const r = riffParts(b, 'WAVE');
  if (!r) return null;
  const tags = r.parts.map((p) => p.tag);
  return tags.includes('fmt ') && tags.includes('data') ? r : null;
}

function vint(b, at, keepMarker) {
  if (at >= b.length) return null;
  const first = b[at];
  if (first === 0) return null;
  const len = Math.clz32(first) - 23;
  if (at + len > b.length) return null;
  const mask = (1 << (8 - len)) - 1;
  let v = keepMarker ? first : first & mask;
  let ones = (first & mask) === mask;
  for (let i = 1; i < len; i += 1) {
    v = v * 256 + b[at + i];
    if (b[at + i] !== 0xff) ones = false;
  }
  return { value: v, len, unknown: !keepMarker && ones };
}

function webmParts(b) {
  const out = [];
  const id = vint(b, 0, true);
  if (!id || id.value !== 0x1a45dfa3) return null;
  const size = vint(b, id.len, false);
  if (!size || size.unknown) return null;
  const headEnd = id.len + size.len + size.value;
  if (headEnd > b.length) return null;
  out.push({ tag: 'EBML', start: 0, end: headEnd, dataStart: 0, dataEnd: headEnd });
  const sid = vint(b, headEnd, true);
  if (!sid || sid.value !== 0x18538067) return null;
  const ssize = vint(b, headEnd + sid.len, false);
  if (!ssize || ssize.unknown) return null;
  const dataStart = headEnd + sid.len + ssize.len;
  const segEnd = dataStart + ssize.value;
  if (segEnd > b.length) return null;
  out.push({ tag: 'Segment', start: headEnd, end: dataStart, dataStart: headEnd, dataEnd: dataStart });
  let at = dataStart;
  while (at < segEnd) {
    const cid = vint(b, at, true);
    if (!cid) return null;
    const csize = vint(b, at + cid.len, false);
    if (!csize || csize.unknown) return null;
    const cs = at + cid.len + csize.len;
    const ce = cs + csize.value;
    if (ce > segEnd) return null;
    out.push({ tag: WEBM_NAMES.get(cid.value) || 'unknown', start: at, end: ce, dataStart: cs, dataEnd: ce });
    at = ce;
  }
  if (!out.some((p) => p.tag === 'Tracks') || !out.some((p) => p.tag === 'Cluster')) return null;
  return { parts: out, end: segEnd };
}

function boxAt(b, at, limit) {
  if (at + 8 > limit) return null;
  let size = b.readUInt32BE(at);
  let head = 8;
  if (size === 1) {
    if (at + 16 > limit) return null;
    size = b.readUInt32BE(at + 8) * 4294967296 + b.readUInt32BE(at + 12);
    head = 16;
  } else if (size === 0) size = limit - at;
  if (size < head || at + size > limit) return null;
  return { tag: b.toString('latin1', at + 4, at + 8), start: at, end: at + size, dataStart: at + head, dataEnd: at + size };
}

function mp4Scan(b) {
  const top = [];
  let at = 0;
  for (;;) {
    const box = boxAt(b, at, b.length);
    if (!box) break;
    top.push(box);
    at = box.end;
  }
  if (!top.length || top[0].tag !== 'ftyp' || !top.some((t) => t.tag === 'moov' || t.tag === 'mdat' || t.tag === 'moof')) return null;
  const drops = [];
  const walk = (box, nested) => {
    if (MP4_FREE.has(box.tag)) {
      for (let i = box.dataStart; i < box.end; i += 1) if (b[i] !== 0) {
        drops.push(box);
        break;
      }
    } else if (MP4_NEST.has(box.tag) || (!nested && !MP4_KEEP.has(box.tag))) {
      drops.push(box);
    } else if (box.tag === 'moov' || box.tag === 'trak') {
      let p = box.dataStart;
      for (;;) {
        const c = boxAt(b, p, box.end);
        if (!c) break;
        walk(c, true);
        p = c.end;
      }
    }
  };
  for (const t of top) walk(t, false);
  return { top, drops, end: at };
}

function imageEnd(kind, buf) {
  if (kind === 'png') return (pngChunks(buf) || {}).end || 0;
  if (kind === 'jpg') return (jpegParts(buf) || {}).end || 0;
  if (kind === 'gif') return (gifParts(buf) || {}).end || 0;
  if (kind === 'webp') return (webpChunks(buf) || {}).end || 0;
  if (kind === 'mp3') return (mp3Parts(buf) || {}).end || 0;
  if (kind === 'wav') return (wavParts(buf) || {}).end || 0;
  if (kind === 'webm') return (webmParts(buf) || {}).end || 0;
  if (kind === 'mp4') return (mp4Scan(buf) || {}).end || 0;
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
  } else if (kind === 'mp3') {
    const names = { id3v2: "the file's ID3 tag", id3v1: "the file's ID3v1 tag", ape: "the file's APE tag", junk: 'extra data between the audio frames' };
    for (const p of (mp3Parts(buf) || { parts: [] }).parts) if (names[p.tag]) out.push({ label: names[p.tag], start: p.start, end: p.end });
  } else if (kind === 'wav') {
    for (const p of (wavParts(buf) || { parts: [] }).parts) if (!WAV_KEEP.has(p.tag)) out.push({ label: `the file's ${p.tag.trim()} block`, start: p.dataStart, end: p.dataEnd });
  } else if (kind === 'webm') {
    for (const p of (webmParts(buf) || { parts: [] }).parts) if (!WEBM_KEEP.has(p.tag) && p.tag !== 'EBML' && p.tag !== 'Segment') out.push({ label: `the file's ${p.tag} block`, start: p.dataStart, end: p.dataEnd });
  } else if (kind === 'mp4') {
    for (const p of (mp4Scan(buf) || { drops: [] }).drops) out.push({ label: `the file's ${p.tag.trim()} box`, start: p.dataStart, end: p.dataEnd });
  }
  return out;
}

function findings(kind, buf) {
  const regions = [];
  const end = kind ? imageEnd(kind, buf) : 0;
  if (end > 0 && end < buf.length) regions.push({ label: `data after the end of the ${noun(kind)}`, start: end, end: buf.length });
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

function cleanMp3(buf) {
  const p = mp3Parts(buf);
  return p ? Buffer.concat(p.parts.filter((x) => x.tag === 'frames').map((x) => buf.subarray(x.start, x.end))) : null;
}

function le32(tag, n) {
  const h = Buffer.alloc(8);
  h.write(tag, 0, 'latin1');
  h.writeUInt32LE(n, 4);
  return h;
}

function cleanWav(buf) {
  const p = wavParts(buf);
  if (!p) return null;
  const body = Buffer.concat([Buffer.from('WAVE', 'latin1'), ...p.parts.filter((x) => WAV_KEEP.has(x.tag)).map((x) => buf.subarray(x.start, x.end))]);
  return Buffer.concat([le32('RIFF', body.length), body]);
}

function cleanWebm(buf) {
  const p = webmParts(buf);
  if (!p) return null;
  const body = Buffer.concat(p.parts.filter((x) => WEBM_KEEP.has(x.tag)).map((x) => buf.subarray(x.start, x.end)));
  const seg = Buffer.alloc(12);
  Buffer.from([0x18, 0x53, 0x80, 0x67, 0x01]).copy(seg);
  for (let i = 0; i < 7; i += 1) seg[5 + i] = Math.floor(body.length / 2 ** (8 * (6 - i))) & 0xff;
  return Buffer.concat([buf.subarray(0, p.parts[0].end), seg, body]);
}

function cleanMp4(buf) {
  const s = mp4Scan(buf);
  if (!s) return null;
  const out = Buffer.from(buf.subarray(0, s.end));
  for (const d of s.drops) {
    out.fill(0, d.start, d.end);
    const big = d.dataStart - d.start === 16;
    const size = d.end - d.start;
    if (big) out.writeUInt32BE(1, d.start);
    else out.writeUInt32BE(size, d.start);
    out.write('free', d.start + 4, 'latin1');
    if (big) {
      out.writeUInt32BE(Math.floor(size / 4294967296), d.start + 8);
      out.writeUInt32BE(size >>> 0, d.start + 12);
    }
  }
  return out;
}

function clean(kind, buf) {
  if (kind === 'png') return cleanPng(buf);
  if (kind === 'jpg') return cleanJpeg(buf);
  if (kind === 'gif') return cleanGif(buf);
  if (kind === 'webp') return cleanWebp(buf);
  if (kind === 'mp3') return cleanMp3(buf);
  if (kind === 'wav') return cleanWav(buf);
  if (kind === 'webm') return cleanWebm(buf);
  if (kind === 'mp4') return cleanMp4(buf);
  return null;
}

function cleanName(name, kind) {
  const ext = Q.KINDS[kind] ? Q.KINDS[kind].ext : '';
  const base = String(name || 'picture').replace(/\.[A-Za-z0-9]{1,6}$/, '');
  return Q.safeFileName(`${base} (cleaned)${ext}`);
}

function cleanCopy(name, type, buf) {
  const kind = kindOf(name, type, buf);
  if (!kind) return { error: 'only a PNG, JPG, GIF, WebP, MP3, WAV, WebM or MP4 file can be cleaned' };
  if (buf.length > MAX_CLEAN) return { error: 'the file is too big to clean here' };
  const out = clean(kind, buf);
  if (!out) return { error: `the ${noun(kind)} is damaged or unfinished, so a clean copy could not be made` };
  const outName = cleanName(name, kind);
  const v = Q.checkBuffer(outName, Q.KINDS[kind].mimes[0], out, true);
  if (v.verdict !== 'clean') return { error: `the cleaned copy still fails the check (${v.reason})` };
  if (findings(kind, out).length) return { error: 'the cleaned copy still carries extra data' };
  const removed = kind === 'mp4' ? mp4Scan(buf).drops.reduce((n, d) => n + d.end - d.start, 0) : buf.length - out.length;
  return { buf: out, name: outName, kind, removed };
}

function inspect(name, type, buf) {
  const kind = kindOf(name, type, buf);
  const regions = findings(kind, buf);
  const ex = excerpt(regions, buf);
  return { kind, regions: regions.map(({ label, start, end }) => ({ label, start, end })), excerpt: ex.text, cut: ex.cut, cleanable: Boolean(kind) };
}

module.exports = { MAX_EXCERPT, MAX_CLEAN, CLEANABLE, kindOf, findings, excerpt, printable, clean, cleanCopy, inspect, imageEnd, pngChunks, jpegParts, gifParts, webpChunks };
