const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const KINDS = {
  pdf: { ext: '.pdf', mimes: ['application/pdf'], label: 'PDF' },
  mp3: { ext: '.mp3', mimes: ['audio/mpeg', 'audio/mp3'], label: 'MP3' },
  wav: { ext: '.wav', mimes: ['audio/wav', 'audio/x-wav', 'audio/wave'], label: 'WAV' },
  webm: { ext: '.webm', mimes: ['video/webm', 'audio/webm'], label: 'WebM' },
  mp4: { ext: '.mp4', mimes: ['video/mp4'], label: 'MP4' },
  jpg: { ext: '.jpg', mimes: ['image/jpeg'], label: 'JPG' },
  mpeg: { ext: '.mpeg', mimes: ['video/mpeg'], label: 'MPEG' },
  webp: { ext: '.webp', mimes: ['image/webp'], label: 'WebP' },
  png: { ext: '.png', mimes: ['image/png'], label: 'PNG' },
  gif: { ext: '.gif', mimes: ['image/gif'], label: 'GIF' },
  ts: { ext: '.ts', mimes: ['video/mp2t'], label: 'MPEG-TS' },
  aac: { ext: '.aac', mimes: ['audio/aac', 'audio/aacp', 'audio/x-aac'], label: 'AAC' },
};

const IMAGE_KINDS = ['jpg', 'webp', 'png', 'gif'];

const EXT_KIND = {
  '.pdf': 'pdf',
  '.mp3': 'mp3',
  '.wav': 'wav',
  '.webm': 'webm',
  '.mp4': 'mp4',
  '.jpg': 'jpg',
  '.jpeg': 'jpg',
  '.mpeg': 'mpeg',
  '.mpg': 'mpeg',
  '.webp': 'webp',
  '.png': 'png',
  '.gif': 'gif',
};

function kindOfPath(pathname) {
  const ext = path.extname(String(pathname || '')).toLowerCase();
  return EXT_KIND[ext] || '';
}

function kindOfMime(mime) {
  const m = String(mime || '').split(';')[0].trim().toLowerCase();
  if (!m) return '';
  for (const [kind, k] of Object.entries(KINDS)) if (k.mimes.includes(m)) return kind;
  return '';
}

function kindOfHead(buf) {
  if (!Buffer.isBuffer(buf) || buf.length < 12) return '';
  if (startsWith(buf, Buffer.from('%PDF-'))) return 'pdf';
  if (startsWith(buf, [0x1a, 0x45, 0xdf, 0xa3])) return buf.subarray(0, 64).toString('latin1').includes('webm') ? 'webm' : '';
  if (startsWith(buf, Buffer.from('ftyp'), 4)) return 'mp4';
  if (startsWith(buf, Buffer.from('RIFF'))) {
    if (startsWith(buf, Buffer.from('WAVE'), 8)) return 'wav';
    if (startsWith(buf, Buffer.from('WEBP'), 8)) return 'webp';
    return '';
  }
  if (startsWith(buf, [0xff, 0xd8, 0xff])) return 'jpg';
  if (startsWith(buf, [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) return 'png';
  if (startsWith(buf, Buffer.from('GIF87a')) || startsWith(buf, Buffer.from('GIF89a'))) return 'gif';
  if (buf.length >= 377 && buf[0] === 0x47 && buf[188] === 0x47 && buf[376] === 0x47) return 'ts';
  if (startsWith(buf, [0, 0, 1, 0xba]) || startsWith(buf, [0, 0, 1, 0xb3])) return 'mpeg';
  const at = afterId3(buf);
  if (at < 0) return 'mp3';
  if (isAdts(buf, at)) return 'aac';
  if (startsWith(buf, Buffer.from('ID3'))) return 'mp3';
  if (buf[0] === 0xff && (buf[1] & 0xe0) === 0xe0) return 'mp3';
  return '';
}

function afterId3(buf) {
  let at = 0;
  while (startsWith(buf, Buffer.from('ID3'), at)) {
    if (at + 10 > buf.length) return -1;
    const s = buf.subarray(at + 6, at + 10);
    if (s.some((b) => b & 0x80)) return -1;
    at += 10 + ((s[0] << 21) | (s[1] << 14) | (s[2] << 7) | s[3]);
  }
  return at;
}

function isAdts(buf, at) {
  return at + 7 <= buf.length && buf[at] === 0xff && (buf[at + 1] & 0xf6) === 0xf0;
}

function startsWith(buf, bytes, at = 0) {
  if (buf.length < at + bytes.length) return false;
  for (let i = 0; i < bytes.length; i += 1) if (buf[at + i] !== bytes[i]) return false;
  return true;
}

function mp4Boxes(buf) {
  const seen = new Set();
  let at = 0;
  while (at + 8 <= buf.length) {
    let size = buf.readUInt32BE(at);
    const type = buf.toString('latin1', at + 4, at + 8);
    if (size === 1) {
      if (at + 16 > buf.length) return null;
      size = Number(buf.readBigUInt64BE(at + 8));
    } else if (size === 0) {
      size = buf.length - at;
    }
    if (size < 8 || at + size > buf.length) return null;
    seen.add(type);
    at += size;
  }
  if (at !== buf.length) return null;
  return seen;
}

function structureOk(kind, buf) {
  if (!buf || buf.length < 16) return { ok: false, reason: 'the file is too small' };
  if (kind === 'pdf') {
    if (!startsWith(buf, Buffer.from('%PDF-'))) return { ok: false, reason: 'it does not start like a PDF' };
    if (!buf.subarray(Math.max(0, buf.length - 1024)).toString('latin1').includes('%%EOF')) return { ok: false, reason: 'it does not end like a PDF' };
    const pages = (buf.toString('latin1').match(/\/Type\s*\/Page(?!s)/g) || []).length;
    if (pages < 1) return { ok: false, reason: 'it has no readable page' };
    return { ok: true };
  }
  if (kind === 'mp3') {
    let at = 0;
    if (startsWith(buf, Buffer.from('ID3'))) {
      const s = buf.subarray(6, 10);
      if (s.some((b) => b & 0x80)) return { ok: false, reason: 'its tag is damaged' };
      at = 10 + ((s[0] << 21) | (s[1] << 14) | (s[2] << 7) | s[3]);
    }
    if (at + 2 > buf.length || buf[at] !== 0xff || (buf[at + 1] & 0xe0) !== 0xe0) return { ok: false, reason: 'it has no audio frames' };
    return { ok: true };
  }
  if (kind === 'wav') {
    if (!startsWith(buf, Buffer.from('RIFF')) || !startsWith(buf, Buffer.from('WAVE'), 8)) return { ok: false, reason: 'it is not a WAV file' };
    if (buf.readUInt32LE(4) + 8 !== buf.length) return { ok: false, reason: 'its size does not match its header' };
    return { ok: true };
  }
  if (kind === 'webm') {
    if (!startsWith(buf, [0x1a, 0x45, 0xdf, 0xa3])) return { ok: false, reason: 'it does not start like a WebM file' };
    if (!buf.subarray(0, 64).toString('latin1').includes('webm')) return { ok: false, reason: 'its type is not WebM' };
    return { ok: true };
  }
  if (kind === 'mp4') {
    const boxes = mp4Boxes(buf);
    if (!boxes || !boxes.has('ftyp')) return { ok: false, reason: 'its boxes do not add up' };
    if (!boxes.has('moov') && !boxes.has('mdat')) return { ok: false, reason: 'it has no video' };
    return { ok: true };
  }
  if (kind === 'jpg') {
    if (!startsWith(buf, [0xff, 0xd8, 0xff])) return { ok: false, reason: 'it does not start like a JPG' };
    if (!startsWith(buf, [0xff, 0xd9], buf.length - 2)) return { ok: false, reason: 'it does not end like a JPG' };
    return { ok: true };
  }
  if (kind === 'png') {
    if (!startsWith(buf, [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) return { ok: false, reason: 'it is not a PNG file' };
    let at = 8;
    let first = true;
    let idat = false;
    let end = false;
    while (at + 12 <= buf.length) {
      const len = buf.readUInt32BE(at);
      const type = buf.toString('latin1', at + 4, at + 8);
      if (len > 0x7fffffff || at + 12 + len > buf.length) return { ok: false, reason: 'its pieces do not add up' };
      if (first && (type !== 'IHDR' || len !== 13)) return { ok: false, reason: 'it has no image header' };
      first = false;
      if (type === 'IDAT') idat = true;
      at += 12 + len;
      if (type === 'IEND') {
        end = true;
        break;
      }
    }
    if (!idat) return { ok: false, reason: 'it has no image data' };
    if (!end || at !== buf.length) return { ok: false, reason: 'it does not end like a PNG' };
    return { ok: true };
  }
  if (kind === 'gif') {
    if (!startsWith(buf, Buffer.from('GIF87a')) && !startsWith(buf, Buffer.from('GIF89a'))) return { ok: false, reason: 'it is not a GIF file' };
    if (buf.readUInt16LE(6) < 1 || buf.readUInt16LE(8) < 1) return { ok: false, reason: 'it has no picture size' };
    if (!buf.subarray(Math.max(0, buf.length - 8)).includes(0x3b)) return { ok: false, reason: 'it does not end like a GIF' };
    return { ok: true };
  }
  if (kind === 'webp') {
    if (!startsWith(buf, Buffer.from('RIFF')) || !startsWith(buf, Buffer.from('WEBP'), 8)) return { ok: false, reason: 'it is not a WebP file' };
    if (buf.readUInt32LE(4) + 8 > buf.length) return { ok: false, reason: 'it is cut short' };
    const chunk = buf.toString('latin1', 12, 16);
    if (chunk !== 'VP8 ' && chunk !== 'VP8L' && chunk !== 'VP8X') return { ok: false, reason: 'it has no image data' };
    return { ok: true };
  }
  if (kind === 'ts') {
    if (buf.length % 188 !== 0) return { ok: false, reason: 'its packets do not add up' };
    for (let at = 0; at < buf.length; at += 188) if (buf[at] !== 0x47) return { ok: false, reason: 'its packets do not add up' };
    return { ok: true };
  }
  if (kind === 'aac') {
    const at = afterId3(buf);
    if (at < 0 || !isAdts(buf, at)) return { ok: false, reason: 'it has no audio frames' };
    return { ok: true };
  }
  if (kind === 'mpeg') {
    const head = buf.subarray(0, 64);
    const found = [0xba, 0xb3].some((code) => head.indexOf(Buffer.from([0, 0, 1, code])) >= 0);
    if (!found) return { ok: false, reason: 'it has no MPEG start code' };
    return { ok: true };
  }
  return { ok: false, reason: 'the type is not allowed' };
}

const PROGRAM_PATTERNS = [
  Buffer.from([0x7f, 0x45, 0x4c, 0x46]),
  Buffer.from([0xfe, 0xed, 0xfa, 0xce]),
  Buffer.from([0xfe, 0xed, 0xfa, 0xcf]),
  Buffer.from([0xce, 0xfa, 0xed, 0xfe]),
  Buffer.from([0xcf, 0xfa, 0xed, 0xfe]),
];

const WEB_TAGS = ['script', 'html', 'iframe', 'object', 'embed'].flatMap((t) => [Buffer.from(`<${t}`), Buffer.from(`<${t.toUpperCase()}`), Buffer.from(`<${t[0].toUpperCase()}${t.slice(1)}`)]);

function peAt(buf, at) {
  if (at + 0x40 > buf.length) return false;
  const lfanew = buf.readUInt32LE(at + 0x3c);
  if (lfanew < 0x40 || lfanew > 0x1000) return false;
  const pe = at + lfanew;
  return pe + 4 <= buf.length && buf[pe] === 0x50 && buf[pe + 1] === 0x45 && buf[pe + 2] === 0 && buf[pe + 3] === 0;
}

function edgesOf(buf) {
  const edge = 1024;
  if (buf.length <= edge * 2) return buf;
  return Buffer.concat([buf.subarray(0, edge), buf.subarray(buf.length - edge)]);
}

function hiddenCodeReason(kind, buf) {
  const lead = IMAGE_KINDS.includes(kind) ? edgesOf(buf) : buf;
  for (const pat of PROGRAM_PATTERNS) if (lead.indexOf(pat) >= 0) return 'it contains a program';
  let at = buf.indexOf('MZ');
  while (at >= 0) {
    if (peAt(buf, at)) return 'it contains a Windows program';
    at = buf.indexOf('MZ', at + 1);
  }
  if (lead.indexOf('#!/') >= 0) return 'it contains a script';
  for (const tag of WEB_TAGS) if (buf.indexOf(tag) >= 0) return 'it contains web page code';
  if (kind === 'pdf') {
    const text = buf.toString('latin1');
    if (/\/(JavaScript|JS|Launch|EmbeddedFile)(?![A-Za-z])/.test(text)) return 'it contains a PDF action that runs code';
  }
  return '';
}

function sha256(buf) {
  return crypto.createHash('sha256').update(buf).digest('hex');
}

function safeName(serverName, kind) {
  const base = path.posix.basename(String(serverName || '')).replace(/[\\/:*?"<>|\x00-\x1f\x7f]/g, '_').replace(/^\.+/, '').trim();
  const want = KINDS[kind] ? KINDS[kind].ext : '';
  let name = base || `download${want}`;
  const ext = path.extname(name).toLowerCase();
  name = `${name.slice(0, name.length - ext.length)}${want}`;
  if (name.length > 140) name = `${name.slice(0, 136)}${want}`;
  return name;
}

function uniqueName(name, exists) {
  if (!exists(name)) return name;
  const ext = path.extname(name);
  const stem = name.slice(0, name.length - ext.length);
  for (let i = 2; i < 1000; i += 1) {
    const next = `${stem}-${i}${ext}`;
    if (!exists(next)) return next;
  }
  return null;
}

const PEEK_BYTES = 64 * 1024;
const FULL_CHECK_BYTES = 512 * 1024 * 1024;
const EICAR = Buffer.from('X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*', 'latin1');
const DOC_EXTS = new Set(['.epub', '.mobi', '.azw', '.azw3', '.txt', '.html', '.htm', '.pdf', '.zip', '.mp3', '.m4a', '.m4b', '.ogg', '.opus', '.flac', '.wav', '.mp4', '.m4v', '.webm', '.mkv', '.jpg', '.jpeg', '.png', '.gif', '.webp', '.doc', '.docx', '.odt', '.rtf', '.csv', '.json', '.xml']);
const WIN_PROGRAM_EXTS = new Set(['.exe', '.msi', '.msp', '.bat', '.cmd', '.com', '.scr', '.pif', '.ps1', '.psm1', '.vbs', '.vbe', '.js', '.jse', '.wsf', '.wsh', '.hta', '.cpl', '.lnk', '.reg', '.jar', '.dll', '.sys', '.msix', '.appx', '.appinstaller', '.gadget', '.inf', '.scf', '.url', '.application', '.msc', '.chm']);
const WIN_RESERVED = /^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])$/i;
const HIDDEN_CHARS = /[­؜᠎​-‏‪-‮⁠-⁩﻿]/g;

const OTHER_KINDS = [
  { bytes: [0x50, 0x4b, 0x03, 0x04], label: 'ZIP' },
  { bytes: [0x1f, 0x8b], label: 'gzip' },
  { bytes: [0xfd, 0x37, 0x7a, 0x58, 0x5a, 0x00], label: 'xz' },
  { bytes: [0x37, 0x7a, 0xbc, 0xaf, 0x27, 0x1c], label: '7z' },
  { bytes: [0x42, 0x5a, 0x68], label: 'bzip2' },
  { bytes: [0x28, 0xb5, 0x2f, 0xfd], label: 'zstd' },
  { bytes: [0x4f, 0x67, 0x67, 0x53], label: 'Ogg' },
  { bytes: [0x66, 0x4c, 0x61, 0x43], label: 'FLAC' },
];

function programOf(head) {
  if (!Buffer.isBuffer(head) || head.length < 2) return '';
  if (startsWith(head, [0x7f, 0x45, 0x4c, 0x46])) return 'a Linux program';
  for (const pat of PROGRAM_PATTERNS.slice(1)) if (startsWith(head, pat)) return 'a Mac program';
  if (startsWith(head, [0xca, 0xfe, 0xba, 0xbe]) && head.length >= 8 && head.readUInt32BE(4) < 40) return 'a Mac program';
  if (startsWith(head, Buffer.from('MZ'))) return 'a Windows program';
  if (startsWith(head, Buffer.from('#!'))) return 'a script';
  const text = head.subarray(0, 256).toString('latin1').replace(/^﻿|^\xef\xbb\xbf/, '').trimStart();
  if (text.startsWith('[Desktop Entry]')) return 'a desktop launcher';
  return '';
}

function otherLabel(head) {
  if (startsWith(head, [0x50, 0x4b, 0x03, 0x04]) && head.length >= 58 && head.toString('latin1', 30, 58) === 'mimetypeapplication/epub+zip') return 'EPUB';
  if (head.length >= 68 && head.toString('latin1', 60, 68) === 'BOOKMOBI') return 'Kindle';
  for (const k of OTHER_KINDS) if (startsWith(head, k.bytes)) return k.label;
  if (head.length >= 0x8006 && head.toString('latin1', 0x8001, 0x8006) === 'CD001') return 'disk image';
  const sample = head.subarray(0, 4096);
  if (sample.length && !sample.includes(0)) return 'text';
  return 'other';
}

function winProgramExt(name) {
  const ext = path.extname(String(name || '')).toLowerCase();
  return WIN_PROGRAM_EXTS.has(ext) ? ext : '';
}

function checkBuffer(name, type, buf, whole, platform = process.platform) {
  if (!Buffer.isBuffer(buf) || buf.length === 0) return { verdict: 'held', label: 'empty', reason: 'the file is empty' };
  const head = buf.subarray(0, PEEK_BYTES);
  const named = kindOfPath(name) || kindOfMime(type);
  const real = kindOfHead(head);
  if (buf.indexOf(EICAR) >= 0) return { verdict: 'held', label: 'test file', reason: 'it is the EICAR antivirus test file' };
  const prog = programOf(head);
  if (prog) {
    if (named) return { verdict: 'held', label: KINDS[named].label, reason: `it is named like a ${KINDS[named].label} but it is ${prog}` };
    const ext = path.extname(String(name || '')).toLowerCase();
    if (DOC_EXTS.has(ext)) return { verdict: 'held', label: 'program', reason: `it is named as a ${ext} file but it is ${prog}` };
    return { verdict: 'program', label: 'program', reason: `it is ${prog}` };
  }
  const winExt = platform === 'win32' ? winProgramExt(name) : '';
  if (winExt) return { verdict: 'program', label: 'program', reason: `Windows runs ${winExt} files as programs` };
  if (named) {
    const label = KINDS[named].label;
    if (real !== named) return { verdict: 'held', label, reason: `it is named like a ${label} but its first bytes ${real ? `are a ${KINDS[real].label}` : 'are not'}` };
    if (!whole) return { verdict: 'clean', label, reason: 'too big for a full check: only its start was checked' };
    const hidden = hiddenCodeReason(named, buf);
    if (hidden) return { verdict: 'held', label, reason: hidden };
    const shape = structureOk(named, buf);
    if (!shape.ok) return { verdict: 'held', label, reason: `not really a ${label}: ${shape.reason}` };
    return { verdict: 'clean', label, reason: '' };
  }
  if (real) return { verdict: 'clean', label: KINDS[real].label, reason: '' };
  return { verdict: 'clean', label: otherLabel(head), reason: '' };
}

async function readEdges(file, size) {
  const fh = await fs.promises.open(file, 'r');
  try {
    const head = Buffer.alloc(Math.min(size, PEEK_BYTES));
    await fh.read(head, 0, head.length, 0);
    return head;
  } finally {
    await fh.close();
  }
}

async function checkFile(file, name, type) {
  const size = (await fs.promises.stat(file)).size;
  const whole = size <= FULL_CHECK_BYTES;
  const buf = whole ? await fs.promises.readFile(file) : await readEdges(file, size);
  return { ...checkBuffer(name, type, buf, whole), size };
}

function hashFile(file) {
  return new Promise((resolve, reject) => {
    const h = crypto.createHash('sha256');
    fs.createReadStream(file).on('data', (c) => h.update(c)).on('error', reject).on('end', () => resolve(h.digest('hex')));
  });
}

function safeFileName(name, platform = process.platform) {
  let base = path.posix.basename(String(name || '').replace(/\\/g, '/'));
  base = base.replace(HIDDEN_CHARS, '').replace(/[\\/:*?"<>|\x00-\x1f\x7f]/g, '_').replace(/^[.\s]+/, '').trim();
  if (!base) base = 'download';
  if (base.length > 140) {
    const ext = path.extname(base).slice(0, 16);
    base = `${base.slice(0, 140 - ext.length)}${ext}`;
  }
  if (platform === 'win32') {
    base = base.replace(/[. ]+$/, '');
    if (!base) base = 'download';
    if (WIN_RESERVED.test(base.split('.')[0].trim())) base = `_${base}`;
  }
  return base;
}

function nameFromUrl(url) {
  try {
    const u = new URL(url);
    let last = u.pathname.split('/').filter(Boolean).pop() || '';
    try {
      last = decodeURIComponent(last);
    } catch {}
    return last || u.hostname;
  } catch {
    return '';
  }
}

function dispositionName(value) {
  const v = String(value || '');
  const star = /filename\*\s*=\s*([^']*)'[^']*'([^;]+)/i.exec(v);
  if (star) {
    try {
      return decodeURIComponent(star[2].trim().replace(/^"|"$/g, ''));
    } catch {}
  }
  const plain = /filename\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^;]+))/i.exec(v);
  if (plain) return (plain[1] !== undefined ? plain[1].replace(/\\(.)/g, '$1') : plain[2]).trim();
  return '';
}

module.exports = { KINDS, PEEK_BYTES, FULL_CHECK_BYTES, kindOfHead, structureOk, hiddenCodeReason, sha256, uniqueName, programOf, otherLabel, checkBuffer, checkFile, hashFile, safeFileName, winProgramExt, nameFromUrl, dispositionName };
