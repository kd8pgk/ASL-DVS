const Q = require('./quarantine');

const HOSTS = ['archive.org', 'www.archive.org'];
const MAX_JSON_BYTES = 4 * 1024 * 1024;
const MAX_FILES = 200;
const ID_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/;
const META_NAME_RE = /^(?:__ia_thumb\.jpg|_.*|.*_(?:meta|files|reviews)\.xml)$/i;

function match(url) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  if (u.protocol !== 'https:' || !HOSTS.includes(u.hostname.toLowerCase())) return null;
  const m = /^\/details\/([^/]+)\/?$/.exec(u.pathname);
  if (!m) return null;
  let id;
  try {
    id = decodeURIComponent(m[1]);
  } catch {
    return null;
  }
  if (!ID_RE.test(id)) return null;
  return { site: 'archive', id, lookup: `https://archive.org/metadata/${encodeURIComponent(id)}`, page: `https://archive.org/details/${encodeURIComponent(id)}` };
}

function downloadUrl(id, name) {
  return `https://archive.org/download/${encodeURIComponent(id)}/${name.split('/').map(encodeURIComponent).join('/')}`;
}

function text(v, max) {
  return typeof v === 'string' ? v.replace(/<[^>]*>/g, ' ').replace(/[\x00-\x1f\x7f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, max) : '';
}

function parse(body, id) {
  let data;
  try {
    data = JSON.parse(String(body || ''));
  } catch {
    return { error: 'Internet Archive did not answer with an item record' };
  }
  if (!data || typeof data !== 'object' || !Array.isArray(data.files)) return { error: 'Internet Archive has no item with that identifier' };
  const meta = data.metadata && typeof data.metadata === 'object' ? data.metadata : {};
  const title = text(meta.title, 300) || id;
  const licence = text(meta.licenseurl, 300) || 'not stated';
  const files = [];
  let total = 0;
  for (const f of data.files) {
    if (!f || typeof f !== 'object') continue;
    if (f.source !== undefined && f.source !== 'original') continue;
    const raw = text(f.name, 1000);
    if (!raw || META_NAME_RE.test(raw.split('/').pop())) continue;
    total += 1;
    if (files.length >= MAX_FILES) continue;
    const size = Number(f.size);
    const note = [text(f.format, 60), Number.isSafeInteger(size) && size > 0 ? `${Math.max(1, Math.round(size / 1024))} KB` : ''].filter(Boolean).join(' · ');
    files.push({
      href: downloadUrl(id, raw),
      name: Q.safeFileName(raw.split('/').pop()),
      host: 'archive.org',
      ext: (/\.([A-Za-z0-9]{1,9})$/.exec(raw) || ['', ''])[1].toLowerCase(),
      media: false,
      note,
    });
  }
  if (total === 0) return { error: 'this Internet Archive item has no original files' };
  return {
    page: { files, feeds: [], others: 0, total },
    reason: `Internet Archive ${title}: ${total} original file${total === 1 ? '' : 's'}; licence: ${licence}`,
  };
}

module.exports = { HOSTS, MAX_JSON_BYTES, MAX_FILES, match, downloadUrl, parse };
