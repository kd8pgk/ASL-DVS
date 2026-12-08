const READER_EXTS = ['.txt', '.md', '.markdown', '.epub', '.fb2', '.odt', '.docx', '.rtf', '.mobi', '.azw3', '.cbz', '.pdf'];

function canRead(name) {
  const n = String(name || '').toLowerCase();
  return READER_EXTS.some((e) => n.endsWith(e));
}

function readerLink(file) {
  return `nullreader:${encodeURIComponent(String(file || ''))}`;
}

module.exports = { READER_EXTS, canRead, readerLink };
