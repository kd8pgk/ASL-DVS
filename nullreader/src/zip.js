const zlib = require('node:zlib');

const MAX_ENTRIES = 20000;
const MAX_ENTRY_BYTES = 64 * 1024 * 1024;
const MAX_TOTAL_BYTES = 256 * 1024 * 1024;

function findEnd(buf) {
  const stop = Math.max(0, buf.length - 65557);
  for (let i = buf.length - 22; i >= stop; i -= 1) {
    if (buf.readUInt32LE(i) === 0x06054b50) return i;
  }
  return -1;
}

function decodeName(raw, utf8) {
  if (utf8) return raw.toString('utf8');
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(raw);
  } catch {
    return raw.toString('latin1');
  }
}

function cleanName(name) {
  return name.replace(/\\/g, '/').replace(/^(\.\/)+/, '').replace(/^\/+/, '');
}

function openZip(buf) {
  if (!Buffer.isBuffer(buf) || buf.length < 22 || buf.readUInt32LE(0) !== 0x04034b50) throw new Error('not a zip file');
  const end = findEnd(buf);
  if (end < 0) throw new Error('the zip file is cut short');
  const count = buf.readUInt16LE(end + 10);
  const cdSize = buf.readUInt32LE(end + 12);
  const cdOffset = buf.readUInt32LE(end + 16);
  if (count === 0xffff || cdOffset === 0xffffffff) throw new Error('large (zip64) archives are not read');
  if (count > MAX_ENTRIES) throw new Error('the archive has too many files');
  if (cdOffset + cdSize > buf.length) throw new Error('the zip file is damaged');
  const entries = new Map();
  let p = cdOffset;
  for (let n = 0; n < count; n += 1) {
    if (p + 46 > buf.length || buf.readUInt32LE(p) !== 0x02014b50) throw new Error('the zip file is damaged');
    const flags = buf.readUInt16LE(p + 8);
    const method = buf.readUInt16LE(p + 10);
    const csize = buf.readUInt32LE(p + 20);
    const size = buf.readUInt32LE(p + 24);
    const nlen = buf.readUInt16LE(p + 28);
    const xlen = buf.readUInt16LE(p + 30);
    const clen = buf.readUInt16LE(p + 32);
    const local = buf.readUInt32LE(p + 42);
    const name = cleanName(decodeName(buf.subarray(p + 46, p + 46 + nlen), Boolean(flags & 0x800)));
    p += 46 + nlen + xlen + clen;
    if (!name || name.endsWith('/')) continue;
    if (!entries.has(name)) entries.set(name, { name, flags, method, csize, size, local });
  }
  let used = 0;
  function read(name, cap = MAX_ENTRY_BYTES) {
    const e = entries.get(cleanName(String(name)));
    if (!e) return null;
    if (e.flags & 1) throw new Error('the archive is encrypted');
    if (e.size > cap || e.size > MAX_ENTRY_BYTES) throw new Error(`${e.name} is too large`);
    if (used + e.size > MAX_TOTAL_BYTES) throw new Error('the archive unpacks to too much data');
    const h = e.local;
    if (h + 30 > buf.length || buf.readUInt32LE(h) !== 0x04034b50) throw new Error('the zip file is damaged');
    const start = h + 30 + buf.readUInt16LE(h + 26) + buf.readUInt16LE(h + 28);
    if (start + e.csize > buf.length) throw new Error('the zip file is cut short');
    const raw = buf.subarray(start, start + e.csize);
    let out;
    if (e.method === 0) out = Buffer.from(raw);
    else if (e.method === 8) {
      try {
        out = zlib.inflateRawSync(raw, { maxOutputLength: Math.max(1, e.size) });
      } catch {
        throw new Error(`${e.name} could not be unpacked`);
      }
    } else throw new Error(`${e.name} uses a packing method that is not read`);
    if (out.length !== e.size) throw new Error(`${e.name} is damaged`);
    used += out.length;
    return out;
  }
  return {
    names: () => Array.from(entries.keys()),
    has: (name) => entries.has(cleanName(String(name))),
    size: (name) => (entries.get(cleanName(String(name))) || {}).size,
    read,
    text: (name, cap) => {
      const b = read(name, cap);
      return b === null ? null : b.toString('utf8').replace(/^\ufeff/, '');
    },
  };
}

function isZip(buf) {
  return buf.length >= 4 && buf.readUInt32LE(0) === 0x04034b50;
}

module.exports = { MAX_ENTRY_BYTES, MAX_TOTAL_BYTES, openZip, isZip, cleanName };
