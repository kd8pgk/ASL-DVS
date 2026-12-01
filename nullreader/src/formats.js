const path = require('node:path');
const Z = require('./zip');
const E = require('./ebook');
const R = require('./rtf');
const MO = require('./mobi');

const RICH_EXTS = ['.epub', '.fb2', '.odt', '.docx', '.rtf', '.mobi', '.azw3', '.azw', '.prc', '.cbz'];
const MAX_RICH_BYTES = 64 * 1024 * 1024;

function richKind(buf, name) {
  const lower = String(name || '').toLowerCase();
  const ext = lower.endsWith('.fb2.zip') ? '.fb2' : path.extname(lower);
  if (Z.isZip(buf)) return E.zipKind(buf, ext) || (RICH_EXTS.includes(ext) ? 'unknown-zip' : '');
  if (buf.subarray(0, 5).toString('latin1') === '{\\rtf') return 'rtf';
  if (MO.isMobi(buf)) return 'mobi';
  const head = buf.subarray(0, 1024).toString('latin1');
  if (/<FictionBook[\s>]/.test(head) || (ext === '.fb2' && /^\s*(\ufeff)?<\?xml/.test(head))) return 'fb2';
  return '';
}

const LABELS = { epub: 'EPUB', fb2: 'FictionBook', odt: 'OpenDocument', docx: 'Word', rtf: 'RTF', mobi: 'Kindle', cbz: 'Comic' };

function readRich(buf, name) {
  let kind;
  try {
    kind = richKind(buf, name);
  } catch (err) {
    return { error: `this archive could not be read (${String((err && err.message) || 'damaged')})` };
  }
  if (!kind) return null;
  if (kind === 'unknown-zip') return { error: 'this archive is not a book Null Reader knows' };
  try {
    let out;
    if (kind === 'epub') out = E.readEpub(buf);
    else if (kind === 'fb2') out = E.readFb2(buf);
    else if (kind === 'odt') out = E.readOdt(buf);
    else if (kind === 'docx') out = E.readDocx(buf);
    else if (kind === 'cbz') out = E.readCbz(buf);
    else if (kind === 'rtf') out = R.readRtf(buf);
    else if (kind === 'mobi') out = MO.readMobi(buf);
    if (!out.blocks.length) return { error: 'no text was found in this book' };
    return { kind, label: LABELS[kind], ...out };
  } catch (err) {
    const msg = String((err && err.message) || 'the book could not be read');
    return { error: err instanceof E.BookError || err instanceof MO.MobiError || /^(this|the|no|none) /.test(msg) || / is (too large|damaged)/.test(msg) ? msg : 'the book could not be read' };
  }
}

module.exports = { RICH_EXTS, MAX_RICH_BYTES, LABELS, richKind, readRich };
