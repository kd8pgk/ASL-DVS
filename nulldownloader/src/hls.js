const fs = require('node:fs');
const P = require('./policy');
const Q = require('./quarantine');

const MAX_PLAYLIST_BYTES = 2 * 1024 * 1024;
const MAX_SEGMENTS = 20000;
const MAX_VARIANTS = 24;
const COPY_BYTES = 1024 * 1024;
const GENERIC = new Set(['index', 'master', 'playlist', 'prog_index', 'stream', 'manifest', 'main', 'video', 'audio', 'chunklist', 'media', 'mono', 'hls']);

function looksLikePlaylist(head) {
  return /^(?:﻿)?\s*#EXTM3U/.test(String(head || ''));
}

function attrs(s) {
  const out = {};
  const re = /([A-Z0-9-]+)=("[^"]*"|[^,]*)/g;
  let m;
  while ((m = re.exec(String(s || '')))) out[m[1]] = m[2].replace(/^"|"$/g, '');
  return out;
}

function resolve(uri, base) {
  let abs;
  try {
    abs = new URL(uri, base).href;
  } catch {
    return '';
  }
  const n = P.normalizeLink(abs);
  if (n.error) return '';
  if (!n.secure && String(base).startsWith('https:')) return '';
  return n.url;
}

function parsePlaylist(text, base) {
  const lines = String(text || '').replace(/^﻿/, '').split(/\r?\n/).map((l) => l.trim());
  if (!lines.length || !lines[0].startsWith('#EXTM3U')) return { kind: 'none' };
  const master = lines.some((l) => l.startsWith('#EXT-X-STREAM-INF'));
  const media = lines.some((l) => l.startsWith('#EXT-X-TARGETDURATION'));
  if (!master && !media) return { kind: 'none' };
  const keys = [];
  if (master) {
    const variants = [];
    const audio = [];
    for (let i = 0; i < lines.length; i += 1) {
      const l = lines[i];
      if (l.startsWith('#EXT-X-SESSION-KEY:')) keys.push(attrs(l.slice(19)));
      else if (l.startsWith('#EXT-X-MEDIA:')) {
        const a = attrs(l.slice(13));
        if (a.TYPE === 'AUDIO' && a.URI) {
          const url = resolve(a.URI, base);
          if (url) audio.push({ group: a['GROUP-ID'] || '', name: (a.NAME || a.LANGUAGE || 'Sound').slice(0, 60), language: (a.LANGUAGE || '').slice(0, 20), url });
        }
      } else if (l.startsWith('#EXT-X-STREAM-INF:')) {
        const a = attrs(l.slice(18));
        let j = i + 1;
        while (j < lines.length && (!lines[j] || lines[j].startsWith('#'))) j += 1;
        if (j >= lines.length) break;
        const url = resolve(lines[j], base);
        i = j;
        if (!url) continue;
        const res = /^(\d{1,5})x(\d{1,5})$/.exec(a.RESOLUTION || '');
        variants.push({ url, bandwidth: Number(a['AVERAGE-BANDWIDTH'] || a.BANDWIDTH) || 0, width: res ? Number(res[1]) : 0, height: res ? Number(res[2]) : 0, codecs: (a.CODECS || '').slice(0, 80), audio: a.AUDIO || '' });
      }
    }
    return { kind: 'master', variants, audio, keys };
  }
  const segments = [];
  let map = '';
  let ended = false;
  let byterange = false;
  let pending = 0;
  let total = 0;
  let bad = 0;
  for (const l of lines) {
    if (l.startsWith('#EXT-X-KEY:')) keys.push(attrs(l.slice(11)));
    else if (l.startsWith('#EXT-X-MAP:')) {
      const a = attrs(l.slice(11));
      if (a.BYTERANGE) byterange = true;
      if (a.URI && !map) map = resolve(a.URI, base) || '-';
    } else if (l.startsWith('#EXT-X-BYTERANGE')) byterange = true;
    else if (l.startsWith('#EXT-X-ENDLIST')) ended = true;
    else if (l.startsWith('#EXTINF:')) pending = Math.max(0, parseFloat(l.slice(8)) || 0);
    else if (l && !l.startsWith('#')) {
      const url = resolve(l, base);
      if (url) segments.push({ url, seconds: pending });
      else bad += 1;
      total += pending;
      pending = 0;
    }
  }
  return { kind: 'media', segments, map, ended, byterange, keys, bad, seconds: Math.round(total) };
}

function encryption(keys) {
  const k = (keys || []).find((x) => x.METHOD && x.METHOD.toUpperCase() !== 'NONE');
  return k ? k.METHOD.toUpperCase().slice(0, 20) : '';
}

function refusal(pl) {
  const enc = encryption(pl.keys);
  if (enc) return `this stream is encrypted (${enc}): Null Downloader downloads only open streams and never removes DRM`;
  if (pl.kind === 'master') return pl.variants.length ? '' : 'the stream lists no versions it can download';
  if (!pl.ended) return 'this is a live stream, which is not downloaded';
  if (pl.byterange) return 'this stream keeps its parts as ranges of one file, which Null Downloader does not read yet';
  if (pl.map === '-' || pl.bad) return 'some parts of this stream are on plain http or are not web links, so it is not downloaded';
  if (!pl.segments.length) return 'the stream lists no parts';
  if (pl.segments.length > MAX_SEGMENTS) return `the stream has more than ${MAX_SEGMENTS} parts`;
  return '';
}

function rate(bits) {
  if (!bits) return '';
  return bits >= 1e6 ? `${(bits / 1e6).toFixed(1)} Mb/s` : `${Math.max(1, Math.round(bits / 1e3))} kb/s`;
}

function streamName(url) {
  let parts = [];
  try {
    const u = new URL(url);
    parts = u.pathname.split('/').filter(Boolean).map((p) => {
      try {
        return decodeURIComponent(p);
      } catch {
        return p;
      }
    });
    if (!parts.length) parts = [u.hostname];
  } catch {
    return 'stream';
  }
  let stem = parts[parts.length - 1].replace(/\.m3u8?$/i, '');
  if (GENERIC.has(stem.toLowerCase()) && parts.length > 1) stem = parts[parts.length - 2].replace(/\.m3u8?$/i, '');
  return Q.safeFileName(stem.slice(0, 120) || 'stream');
}

function masterBook(pl, url, name) {
  const audioGroups = new Set(pl.audio.map((a) => a.group));
  const variants = [...pl.variants].sort((a, b) => a.bandwidth - b.bandwidth || a.height - b.height);
  const seen = new Set();
  const formats = [];
  for (const v of variants) {
    if (seen.has(v.url)) continue;
    seen.add(v.url);
    const silent = v.audio && audioGroups.has(v.audio);
    const what = v.height ? `${v.height}p` : /^mp4a|^ac-3|^ec-3/.test(v.codecs) ? 'Sound only' : 'Version';
    const label = `${what}${v.bandwidth ? `, ${rate(v.bandwidth)}` : ''}${silent ? ' (picture only; the sound is separate)' : ''}`;
    formats.push({ key: `v${formats.length + 1}`, label: label.slice(0, 80), ext: '', url: v.url, size: 0 });
    if (formats.length >= MAX_VARIANTS) break;
  }
  const heard = new Set();
  for (const a of pl.audio) {
    if (heard.has(a.url) || formats.length >= MAX_VARIANTS + 8) continue;
    heard.add(a.url);
    formats.push({ key: `a${heard.size}`, label: `Sound: ${a.name}${a.language && a.language !== a.name ? ` (${a.language})` : ''}`.slice(0, 80), ext: '', url: a.url, size: 0 });
  }
  return { site: 'hls', id: 0, title: name, authors: [], language: '', rights: '', source: url, totalSeconds: 0, formats, chapters: [] };
}

function entryName(book, f) {
  const what = f.label.replace(/\s*\(.*$/, '').replace(/,.*$/, '').replace(/^Sound: /, 'sound ');
  return Q.safeFileName(`${book.title} (${what})`.slice(0, 140));
}

function outputOf(pl) {
  if (pl.map) return { ext: '.mp4', type: 'video/mp4' };
  if (pl.segments.every((s) => /\.aac$/i.test(new URL(s.url).pathname))) return { ext: '.aac', type: 'audio/aac' };
  return { ext: '.ts', type: 'video/mp2t' };
}

async function append(from, to, at) {
  const src = await fs.promises.open(from, 'r');
  const dst = await fs.promises.open(to, fs.existsSync(to) ? 'r+' : 'w+', 0o600);
  try {
    await dst.truncate(at);
    const buf = Buffer.alloc(COPY_BYTES);
    let pos = 0;
    for (;;) {
      const { bytesRead } = await src.read(buf, 0, buf.length, pos);
      if (!bytesRead) break;
      await dst.write(buf, 0, bytesRead, at + pos);
      pos += bytesRead;
    }
    await dst.sync();
    return at + pos;
  } finally {
    await src.close();
    await dst.close();
  }
}

function download(item, deps) {
  let stopped = false;
  let current = null;
  const promise = (async () => {
    const r = await (current = deps.small(item.url, MAX_PLAYLIST_BYTES)).promise;
    if (stopped) return null;
    if (!r.ok) return { ok: false, reason: /\b(401|403)\b/.test(r.reason || '') ? 'this stream asks for a sign-in: Null Downloader downloads only open streams' : `the stream's list did not load (${r.reason})` };
    const pl = parsePlaylist(r.body, r.finalUrl || item.url);
    if (pl.kind === 'none') return { ok: false, reason: 'this is not a stream list any more' };
    if (pl.kind === 'master') return { ok: false, reason: 'this is a list of versions: add the stream link again to choose one' };
    const no = refusal(pl);
    if (no) return { ok: false, reason: no };
    const parts = (pl.map ? [{ url: pl.map, seconds: 0 }] : []).concat(pl.segments);
    let size = 0;
    try {
      size = fs.statSync(deps.part).size;
    } catch {}
    if (!(item.hlsSeg > 0) || !(item.hlsBytes > 0) || size < item.hlsBytes || item.hlsCount !== parts.length || item.got === 0) {
      item.hlsSeg = 0;
      item.hlsBytes = 0;
    }
    item.hlsCount = parts.length;
    item.got = item.hlsBytes;
    for (let i = item.hlsSeg; i < parts.length; i += 1) {
      if (stopped) return null;
      item.reason = `part ${i + 1} of ${parts.length}`;
      try {
        fs.rmSync(deps.seg, { force: true });
      } catch {}
      const job = { url: parts[i].url, file: deps.seg, got: 0, total: 0, validator: '' };
      const base = item.hlsBytes;
      const s = await (current = deps.fetch(job, () => {
        item.got = base + job.got;
        item.rate = job.rate || 0;
        item.retrying = job.retrying || null;
        deps.notify();
      })).promise;
      if (stopped || (s && s.aborted)) return null;
      if (!s.ok) {
        if (s.login) return { ok: false, reason: `part ${i + 1} asks for a sign-in: Null Downloader downloads only open streams` };
        if (s.room) return { ok: false, room: true, reason: s.reason };
        return { ok: false, reason: `part ${i + 1} of ${parts.length} did not download (${s.reason})` };
      }
      item.hlsBytes = await append(deps.seg, deps.part, base);
      item.hlsSeg = i + 1;
      item.got = item.hlsBytes;
      item.total = Math.round((item.hlsBytes / item.hlsSeg) * parts.length);
      deps.notify();
    }
    try {
      fs.rmSync(deps.seg, { force: true });
    } catch {}
    item.reason = '';
    return { ok: true, seconds: pl.seconds, ...outputOf(pl) };
  })();
  return {
    promise,
    abort() {
      stopped = true;
      if (current) current.abort();
    },
  };
}

module.exports = { MAX_PLAYLIST_BYTES, MAX_SEGMENTS, MAX_VARIANTS, looksLikePlaylist, attrs, parsePlaylist, encryption, refusal, streamName, masterBook, entryName, outputOf, download };
