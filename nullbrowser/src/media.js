const MAX_MEDIA = 20;
const MAX_URL = 4096;

const NOT_ALLOWED = [
  { hosts: ['youtube.com', 'youtu.be', 'youtube-nocookie.com'], name: 'YouTube', hint: 'If it is your own video, use the Download button in YouTube Studio, or Google Takeout.' },
  { hosts: ['netflix.com'], name: 'Netflix', hint: '' },
  { hosts: ['spotify.com', 'scdn.co'], name: 'Spotify', hint: '' },
  { hosts: ['disneyplus.com'], name: 'Disney+', hint: '' },
  { hosts: ['primevideo.com'], name: 'Prime Video', hint: '' },
  { hosts: ['hulu.com'], name: 'Hulu', hint: '' },
  { hosts: ['max.com', 'hbomax.com'], name: 'Max', hint: '' },
  { hosts: ['tiktok.com'], name: 'TikTok', hint: '' },
  { hosts: ['twitch.tv'], name: 'Twitch', hint: '' },
];

function hostOf(url) {
  try {
    return new URL(url).hostname.toLowerCase();
  } catch {
    return '';
  }
}

function notAllowed(url) {
  const h = hostOf(url);
  if (!h) return null;
  for (const s of NOT_ALLOWED) {
    if (s.hosts.some((x) => h === x || h.endsWith(`.${x}`))) return { name: s.name, message: `${s.name} does not allow downloads outside its own apps, so Null Downloader leaves it alone.${s.hint ? ` ${s.hint}` : ''}` };
  }
  return null;
}

const PLAYLIST_MIMES = new Set(['application/vnd.apple.mpegurl', 'application/x-mpegurl', 'audio/mpegurl', 'audio/x-mpegurl']);
const PART_MIMES = new Set(['video/mp2t', 'video/iso.segment', 'audio/iso.segment']);
const VIDEO_EXTS = new Set(['mp4', 'm4v', 'webm', 'mkv', 'mov', 'ogv']);
const AUDIO_EXTS = new Set(['mp3', 'm4a', 'ogg', 'oga', 'opus', 'flac', 'wav', 'aac']);
const PART_EXTS = new Set(['ts', 'm4s', 'm4f', 'cmfv', 'cmfa']);

function headerOf(headers, name) {
  for (const [k, v] of Object.entries(headers || {})) if (k.toLowerCase() === name) return String([].concat(v)[0] || '');
  return '';
}

function extOf(url) {
  try {
    const last = new URL(url).pathname.split('/').pop() || '';
    const m = /\.([a-z0-9]{1,5})$/i.exec(last);
    return m ? m[1].toLowerCase() : '';
  } catch {
    return '';
  }
}

function kindOf(url, mime, resourceType) {
  if (typeof url !== 'string' || url.length > MAX_URL || !/^https?:\/\//i.test(url)) return null;
  const m = String(mime || '').toLowerCase().split(';')[0].trim();
  const ext = extOf(url);
  if (PART_MIMES.has(m) || PART_EXTS.has(ext)) return null;
  if (PLAYLIST_MIMES.has(m) || ext === 'm3u8') return 'stream';
  if (m.startsWith('video/')) return 'video';
  if (m.startsWith('audio/')) return 'audio';
  if (resourceType === 'media' || resourceType === 'xhr' || resourceType === 'other') {
    if (VIDEO_EXTS.has(ext)) return 'video';
    if (AUDIO_EXTS.has(ext)) return 'audio';
  }
  return null;
}

function nameOf(url) {
  try {
    const parts = new URL(url).pathname.split('/').filter(Boolean);
    let n = parts.pop() || '';
    try {
      n = decodeURIComponent(n);
    } catch {}
    n = n.replace(/[\0-\x1f\x7f]/g, '').slice(-80);
    return n || hostOf(url) || 'media';
  } catch {
    return 'media';
  }
}

function folderOf(url) {
  try {
    const u = new URL(url);
    return `${u.origin}${u.pathname.replace(/[^/]*$/, '')}`;
  } catch {
    return '';
  }
}

function seen(details, pageUrl) {
  const d = details || {};
  if (d.statusCode && (d.statusCode < 200 || d.statusCode >= 300)) return null;
  if (d.method && d.method !== 'GET') return null;
  const kind = kindOf(d.url, headerOf(d.responseHeaders, 'content-type'), d.resourceType);
  if (!kind) return null;
  if (notAllowed(d.url) || (pageUrl && notAllowed(pageUrl))) return null;
  return { url: d.url, kind };
}

function createList(max = MAX_MEDIA) {
  let items = [];
  let seq = 0;
  return {
    note(hit) {
      if (!hit || !hit.url) return false;
      if (items.some((x) => x.url === hit.url)) return false;
      if (hit.kind === 'stream') {
        const dir = folderOf(hit.url);
        if (items.some((x) => x.kind === 'stream' && dir.startsWith(folderOf(x.url)))) return false;
      }
      if (items.length >= max) return false;
      seq += 1;
      items.push({ id: seq, url: hit.url, kind: hit.kind, name: nameOf(hit.url), host: hostOf(hit.url) });
      return true;
    },
    clear() {
      items = [];
    },
    list() {
      return items.slice();
    },
    pick(ids) {
      const want = new Set((Array.isArray(ids) ? ids : []).map(Number));
      return items.filter((x) => want.has(x.id));
    },
    size() {
      return items.length;
    },
  };
}

const KIND_LABEL = { stream: 'stream', video: 'video', audio: 'sound' };

function choices(list) {
  return list.map((x) => ({ value: String(x.id), name: x.name, note: `${KIND_LABEL[x.kind] || x.kind} · ${x.host}`, checked: list.length === 1 }));
}

module.exports = { MAX_MEDIA, NOT_ALLOWED, hostOf, notAllowed, kindOf, nameOf, seen, createList, choices };
