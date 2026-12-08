const path = require('node:path');

const SCHEME = 'nullreader';
const MAX_LEN = 4096;

function pathFromScheme(arg) {
  const text = String(arg || '');
  if (text.length > MAX_LEN) return '';
  const m = /^nullreader:(.*)$/is.exec(text);
  if (!m) return '';
  let v = m[1];
  if (/^\/\/(?=\/)/.test(v)) v = v.slice(2);
  try {
    v = decodeURIComponent(v);
  } catch {
    return '';
  }
  if (/^file:/i.test(v)) {
    if (!/^file:\/\/\//i.test(v)) return '';
    try {
      v = decodeURIComponent(new URL(v).pathname);
    } catch {
      return '';
    }
    if (/^\/[A-Za-z]:[\\/]/.test(v)) v = v.slice(1);
  }
  if (!v || /[\u0000-\u001f]/.test(v) || /^[\\/]{2}/.test(v)) return '';
  if (!path.posix.isAbsolute(v) && !path.win32.isAbsolute(v)) return '';
  return v;
}

function offerFromArgv(argv, isFile) {
  for (const a of argv) {
    const p = pathFromScheme(a);
    if (p && isFile(p)) return p;
  }
  return '';
}

function isSchemeArg(arg) {
  return /^nullreader:/i.test(String(arg || ''));
}

function schemeLink(file) {
  return `${SCHEME}:${encodeURIComponent(String(file || ''))}`;
}

module.exports = { SCHEME, pathFromScheme, offerFromArgv, isSchemeArg, schemeLink };
