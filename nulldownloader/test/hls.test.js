const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const HL = require('../src/hls');
const Q = require('../src/quarantine');
const SI = require('../src/sites');
const ST = require('../src/store');

const MASTER = [
  '#EXTM3U',
  '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="aud",NAME="English",LANGUAGE="en",URI="audio/en.m3u8"',
  '#EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1280x720,CODECS="avc1.4d401f,mp4a.40.2"',
  '720/index.m3u8',
  '#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360',
  '360/index.m3u8',
  '#EXT-X-STREAM-INF:BANDWIDTH=5000000,RESOLUTION=1920x1080,AUDIO="aud"',
  'http://cdn.example/1080/index.m3u8',
  '#EXT-X-I-FRAME-STREAM-INF:BANDWIDTH=100000,URI="iframes.m3u8"',
].join('\n');

const MEDIA = ['#EXTM3U', '#EXT-X-VERSION:3', '#EXT-X-TARGETDURATION:6', '#EXT-X-PLAYLIST-TYPE:VOD', '#EXTINF:6.0,', 'seg0.ts', '#EXTINF:6.0,', 'seg1.ts', '#EXTINF:4.5,', 'https://cdn.example/seg2.ts', '#EXT-X-ENDLIST', ''].join('\r\n');

test('playlists: only #EXTM3U lists with HLS tags are streams; a music .m3u is not', () => {
  assert.equal(HL.looksLikePlaylist('﻿#EXTM3U\n'), true);
  assert.equal(HL.looksLikePlaylist('<html>#EXTM3U'), false);
  assert.equal(HL.parsePlaylist('#EXTM3U\n#EXTINF:215,Artist - Song\nhttps://music.example/song.mp3\n', 'https://a.example/x.m3u').kind, 'none');
  assert.equal(HL.parsePlaylist('#EXTM3U\nhttp://radio.example/stream\n', 'https://a.example/x.m3u').kind, 'none');
  assert.equal(HL.parsePlaylist('not a list', 'https://a.example/').kind, 'none');
  assert.deepEqual(HL.attrs('BANDWIDTH=1,CODECS="a,b",X=y'), { BANDWIDTH: '1', CODECS: 'a,b', X: 'y' });
});

test('a master list becomes a version picker: smallest first, plain http left out, separate sound offered', () => {
  const pl = HL.parsePlaylist(MASTER, 'https://tv.example/show/ep1/master.m3u8');
  assert.equal(pl.kind, 'master');
  assert.equal(HL.refusal(pl), '');
  const name = HL.streamName('https://tv.example/show/ep1/master.m3u8');
  assert.equal(name, 'ep1', 'a generic list name takes its folder name');
  const book = HL.masterBook(pl, 'https://tv.example/show/ep1/master.m3u8', name);
  assert.deepEqual(book.formats.map((f) => [f.key, f.label, f.url]), [
    ['v1', '360p, 800 kb/s', 'https://tv.example/show/ep1/360/index.m3u8'],
    ['v2', '720p, 2.5 Mb/s', 'https://tv.example/show/ep1/720/index.m3u8'],
    ['a1', 'Sound: English (en)', 'https://tv.example/show/ep1/audio/en.m3u8'],
  ]);
  assert.equal(HL.entryName(book, book.formats[1]), 'ep1 (720p)');
  assert.equal(HL.entryName(book, book.formats[2]), 'ep1 (sound English)');
  const silent = HL.masterBook(HL.parsePlaylist(MASTER.replace('http://cdn.example/1080', 'https://cdn.example/1080'), 'https://tv.example/m.m3u8'), 'https://tv.example/m.m3u8', 'm');
  assert.equal(silent.formats[2].label, '1080p, 5.0 Mb/s (picture only; the sound is separate)');
  assert.equal(HL.streamName('https://tv.example/films/night.m3u8'), 'night');
});

test('a media list gives its parts in order and is downloaded only when it is open, finished and whole', () => {
  const pl = HL.parsePlaylist(MEDIA, 'https://tv.example/show/ep1/360/index.m3u8');
  assert.equal(pl.kind, 'media');
  assert.deepEqual(pl.segments.map((s) => s.url), ['https://tv.example/show/ep1/360/seg0.ts', 'https://tv.example/show/ep1/360/seg1.ts', 'https://cdn.example/seg2.ts']);
  assert.equal(pl.seconds, 17);
  assert.equal(HL.refusal(pl), '');
  assert.deepEqual(HL.outputOf(pl), { ext: '.ts', type: 'video/mp2t' });
  const base = 'https://tv.example/a/index.m3u8';
  assert.match(HL.refusal(HL.parsePlaylist(MEDIA.replace('#EXT-X-ENDLIST', ''), base)), /live stream/);
  assert.match(HL.refusal(HL.parsePlaylist(MEDIA.replace('#EXT-X-VERSION:3', '#EXT-X-KEY:METHOD=AES-128,URI="key.bin"'), base)), /encrypted \(AES-128\).*never removes DRM/);
  assert.match(HL.refusal(HL.parsePlaylist(MEDIA.replace('#EXT-X-VERSION:3', '#EXT-X-KEY:METHOD=SAMPLE-AES,KEYFORMAT="com.apple.streamingkeydelivery"'), base)), /SAMPLE-AES/);
  assert.equal(HL.refusal(HL.parsePlaylist(MEDIA.replace('#EXT-X-VERSION:3', '#EXT-X-KEY:METHOD=NONE'), base)), '');
  assert.match(HL.refusal(HL.parsePlaylist(MASTER.replace('#EXTM3U', '#EXTM3U\n#EXT-X-SESSION-KEY:METHOD=SAMPLE-AES,URI="skd://x"'), base)), /encrypted/);
  assert.match(HL.refusal(HL.parsePlaylist(MEDIA.replace('#EXTINF:4.5,', '#EXTINF:4.5,\n#EXT-X-BYTERANGE:100@0'), base)), /ranges of one file/);
  assert.match(HL.refusal(HL.parsePlaylist(MEDIA.replace('https://cdn.example/seg2.ts', 'http://cdn.example/seg2.ts'), base)), /plain http/);
  const fmp4 = HL.parsePlaylist(MEDIA.replace('#EXT-X-VERSION:3', '#EXT-X-MAP:URI="init.mp4"').replace(/seg(\d)\.ts/g, 'seg$1.m4s'), base);
  assert.equal(fmp4.map, 'https://tv.example/a/init.mp4');
  assert.deepEqual(HL.outputOf(fmp4), { ext: '.mp4', type: 'video/mp4' });
  assert.deepEqual(HL.outputOf(HL.parsePlaylist(MEDIA.replace(/seg(\d)\.ts/g, 'a$1.aac').replace('cdn.example/seg2.ts', 'cdn.example/a2.aac'), base)), { ext: '.aac', type: 'audio/aac' });
});

function tsBytes(packets, fill) {
  const b = Buffer.alloc(188 * packets, fill);
  for (let i = 0; i < packets; i += 1) b[i * 188] = 0x47;
  return b;
}

test('the download fetches each part in order into one file, resumes after the last whole part and refuses an encrypted list', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'hls-'));
  const parts = { 'https://tv.example/a/seg0.ts': tsBytes(3, 1), 'https://tv.example/a/seg1.ts': tsBytes(2, 2), 'https://cdn.example/seg2.ts': tsBytes(4, 3) };
  const asked = [];
  let failOn = 'https://tv.example/a/seg1.ts';
  const deps = {
    part: path.join(dir, '1.part'),
    seg: path.join(dir, '1.seg'),
    notify() {},
    small: () => ({ promise: Promise.resolve({ ok: true, body: MEDIA.replace(/seg([01])\.ts/g, 'seg$1.ts'), finalUrl: 'https://tv.example/a/index.m3u8' }), abort() {} }),
    fetch: (job, onProgress) => {
      asked.push(job.url);
      if (job.url === failOn) return { promise: Promise.resolve({ ok: false, reason: 'the site answered 500' }), abort() {} };
      fs.writeFileSync(job.file, parts[job.url]);
      job.got = parts[job.url].length;
      onProgress(job);
      return { promise: Promise.resolve({ ok: true }), abort() {} };
    },
  };
  const item = { id: 1, url: 'https://tv.example/a/index.m3u8', got: 0, total: 0 };
  let r = await HL.download(item, deps).promise;
  assert.equal(r.ok, false);
  assert.match(r.reason, /part 2 of 3/);
  assert.equal(item.hlsSeg, 1);
  assert.equal(item.hlsBytes, 188 * 3);
  failOn = '';
  asked.length = 0;
  r = await HL.download(item, deps).promise;
  assert.deepEqual(r, { ok: true, seconds: 17, ext: '.ts', type: 'video/mp2t' });
  assert.deepEqual(asked, ['https://tv.example/a/seg1.ts', 'https://cdn.example/seg2.ts'], 'it carries on after the last whole part');
  const out = fs.readFileSync(deps.part);
  assert.deepEqual(out, Buffer.concat(Object.values(parts)));
  assert.equal(item.got, out.length);
  assert.equal(fs.existsSync(deps.seg), false);
  assert.deepEqual(Q.checkBuffer('ep1.ts', 'video/mp2t', out, true), { verdict: 'clean', label: 'MPEG-TS', reason: '' });
  const enc = { ...deps, small: () => ({ promise: Promise.resolve({ ok: true, body: MEDIA.replace('#EXT-X-VERSION:3', '#EXT-X-KEY:METHOD=AES-128,URI="k"') }), abort() {} }) };
  r = await HL.download({ id: 2, url: 'https://tv.example/b.m3u8', got: 0 }, enc).promise;
  assert.match(r.reason, /encrypted/);
  const gone = await HL.download({ id: 3, url: 'https://tv.example/c.m3u8', got: 0 }, { ...deps, small: () => ({ promise: Promise.resolve({ ok: false, reason: 'the site answered 403' }), abort() {} }) }).promise;
  assert.match(gone.reason, /asks for a sign-in: Null Downloader downloads only open streams/);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('a stopped download answers nothing and keeps its place', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'hls-'));
  let release;
  const item = { id: 1, url: 'https://tv.example/a/index.m3u8', got: 0 };
  const h = HL.download(item, {
    part: path.join(dir, 'p'),
    seg: path.join(dir, 's'),
    notify() {},
    small: () => ({ promise: Promise.resolve({ ok: true, body: MEDIA }), abort() {} }),
    fetch: () => ({ promise: new Promise((r) => { release = r; }), abort: () => release({ ok: false, aborted: true }) }),
  });
  await new Promise((r) => setTimeout(r, 20));
  h.abort();
  assert.equal(await h.promise, null);
  assert.equal(item.hlsSeg, 0);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('the quarantine knows MPEG-TS and AAC by their content type, not by a .ts name', () => {
  const ts = tsBytes(4, 0);
  assert.equal(Q.kindOfHead(ts), 'ts');
  assert.equal(Q.checkBuffer('x.ts', 'video/mp2t', Buffer.concat([ts, Buffer.alloc(5)]), true).verdict, 'held', 'a cut packet is held');
  assert.equal(Q.checkBuffer('types.ts', 'text/plain', Buffer.from('export const a = 1;\n'.repeat(4)), true).verdict, 'clean', 'a TypeScript file named .ts is not taken for a video');
  const adts = Buffer.from([0xff, 0xf1, 0x50, 0x80, 0x02, 0x1f, 0xfc, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]);
  const id3 = Buffer.concat([Buffer.from('ID3'), Buffer.from([4, 0, 0, 0, 0, 0, 2]), Buffer.alloc(2), adts]);
  assert.equal(Q.kindOfHead(adts), 'aac');
  assert.equal(Q.kindOfHead(id3), 'aac', 'packed HLS sound starts with a timestamp tag');
  assert.equal(Q.checkBuffer('a.aac', 'audio/aac', id3, true).verdict, 'clean');
  const mp3 = Buffer.concat([Buffer.from('ID3'), Buffer.from([4, 0, 0, 0, 0, 0, 0]), Buffer.from([0xff, 0xfb, 0x90, 0x64]), Buffer.alloc(16)]);
  assert.equal(Q.kindOfHead(mp3), 'mp3');
});

test('a chosen version is queued as a stream entry and the saved queue keeps its place', () => {
  const pl = HL.parsePlaylist(MASTER, 'https://tv.example/show/ep1/master.m3u8');
  const book = HL.masterBook(pl, 'https://tv.example/show/ep1/master.m3u8', 'ep1');
  const [e] = SI.entries(book, book.formats[0], SI.credit(book, ''));
  assert.equal(e.name, 'ep1 (360p)');
  assert.equal(e.credit, '');
  const it = {};
  e.init(it);
  assert.equal(it.hls, true);
  assert.equal(SI.KINDS.hls, 'Stream');
  const raw = { id: 4, url: 'https://tv.example/show/ep1/360/index.m3u8', state: 'paused', got: 900, hls: true, hlsSeg: 2, hlsBytes: 900, hlsCount: 3 };
  const c = ST.cleanItem(raw);
  assert.deepEqual([c.hls, c.hlsSeg, c.hlsBytes, c.hlsCount], [true, 2, 900, 3]);
  assert.equal(ST.cleanItem({ ...raw, hls: 'yes' }).hls, undefined);
  const b = ST.cleanItem({ id: 5, url: 'https://tv.example/show/ep1/master.m3u8', state: 'book', book });
  assert.equal(b.book.site, 'hls');
  assert.equal(b.book.formats.length, 3);
});
