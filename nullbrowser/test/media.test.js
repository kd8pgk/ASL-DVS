const test = require('node:test');
const assert = require('node:assert');
const MD = require('../src/media');

const resp = (url, ct, extra = {}) => ({ url, method: 'GET', statusCode: 200, resourceType: 'media', responseHeaders: ct ? { 'Content-Type': [ct] } : {}, ...extra });

test('kinds come from the type or, for media requests, the extension', () => {
  assert.strictEqual(MD.kindOf('https://a.org/x/master.m3u8', '', 'xhr'), 'stream');
  assert.strictEqual(MD.kindOf('https://a.org/x/list', 'application/vnd.apple.mpegurl', 'xhr'), 'stream');
  assert.strictEqual(MD.kindOf('https://a.org/v.webm', '', 'media'), 'video');
  assert.strictEqual(MD.kindOf('https://a.org/s', 'audio/mpeg; charset=x', 'other'), 'audio');
  assert.strictEqual(MD.kindOf('https://a.org/s.mp3', '', 'image'), null);
  assert.strictEqual(MD.kindOf('https://a.org/seg1.ts', 'video/mp2t', 'xhr'), null);
  assert.strictEqual(MD.kindOf('https://a.org/seg1.m4s', 'video/mp4', 'xhr'), null);
  assert.strictEqual(MD.kindOf('blob:https://a.org/1', 'video/mp4', 'media'), null);
  assert.strictEqual(MD.kindOf('data:video/mp4,xx', 'video/mp4', 'media'), null);
  assert.strictEqual(MD.kindOf('https://a.org/page.html', 'text/html', 'xhr'), null);
});

test('services that forbid downloads are never listed, as media or as the page', () => {
  assert.strictEqual(MD.seen(resp('https://rr1.googlevideo.youtube.com/v.mp4', 'video/mp4'), 'https://a.org/'), null);
  assert.strictEqual(MD.seen(resp('https://cdn.a.org/v.mp4', 'video/mp4'), 'https://www.youtube.com/watch?v=1'), null);
  assert.strictEqual(MD.seen(resp('https://x.twitch.tv/live.m3u8', ''), 'https://a.org/'), null);
  assert.deepStrictEqual(MD.seen(resp('https://cdn.a.org/v.mp4', 'video/mp4'), 'https://a.org/'), { url: 'https://cdn.a.org/v.mp4', kind: 'video' });
  assert.ok(MD.notAllowed('https://open.spotify.com/x'));
});

test('failed and non-GET answers are skipped, 206 kept', () => {
  assert.strictEqual(MD.seen(resp('https://a.org/v.mp4', 'video/mp4', { statusCode: 404 }), ''), null);
  assert.strictEqual(MD.seen(resp('https://a.org/v.mp4', 'video/mp4', { method: 'POST' }), ''), null);
  assert.ok(MD.seen(resp('https://a.org/v.mp4', 'video/mp4', { statusCode: 206 }), ''));
});

test('the list keeps each link once, hides variant lists under a stream and is capped', () => {
  const l = MD.createList(3);
  assert.ok(l.note({ url: 'https://a.org/hls/master.m3u8', kind: 'stream' }));
  assert.ok(!l.note({ url: 'https://a.org/hls/master.m3u8', kind: 'stream' }));
  assert.ok(!l.note({ url: 'https://a.org/hls/720/index.m3u8', kind: 'stream' }));
  assert.ok(l.note({ url: 'https://b.org/a%20song.mp3', kind: 'audio' }));
  assert.ok(l.note({ url: 'https://b.org/v.mp4', kind: 'video' }));
  assert.ok(!l.note({ url: 'https://b.org/w.mp4', kind: 'video' }));
  assert.strictEqual(l.size(), 3);
  const items = l.list();
  assert.strictEqual(items[1].name, 'a song.mp3');
  assert.strictEqual(items[1].host, 'b.org');
  assert.deepStrictEqual(l.pick([items[2].id, 99, 'x']).map((x) => x.url), ['https://b.org/v.mp4']);
  const ch = MD.choices(items);
  assert.deepStrictEqual(ch[0], { value: String(items[0].id), name: 'master.m3u8', note: 'stream · a.org', checked: false });
  assert.strictEqual(MD.choices(items.slice(0, 1))[0].checked, true);
  l.clear();
  assert.strictEqual(l.size(), 0);
  assert.ok(l.note({ url: 'https://b.org/w.mp4', kind: 'video' }));
});

test('names drop control characters', () => {
  assert.strictEqual(MD.nameOf('https://a.org/x/%0Abad%07.mp4'), 'bad.mp4');
  assert.strictEqual(MD.nameOf('https://a.org/'), 'a.org');
});
