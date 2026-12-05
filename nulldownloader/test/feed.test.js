const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const FE = require('../src/feed');
const FD = require('../src/feeds');

const RSS = `<?xml version="1.0" encoding="UTF-8"?>
<!-- a comment first -->
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
<channel><title>Tech &amp; Talk</title><link>https://ex.com/</link>
<image><title>Not the show title</title></image>
<item><title><![CDATA[Ep 2: <b>Bits</b> & Bytes]]></title><pubDate>Sun, 30 Nov 2026 10:00:00 GMT</pubDate><guid isPermaLink="false">g2</guid>
<enclosure url="https://cdn.ex.com/e2.mp3?x=1&amp;y=2" length="12345" type="audio/mpeg"/><itunes:duration>1:02:03</itunes:duration></item>
<item><title>Ep 1</title><pubDate>Mon, 03 Nov 2026 10:00:00 +0000</pubDate><guid>g1</guid><enclosure url="javascript:alert(1)" type="audio/mpeg"/></item>
<item><title>No file</title><guid>g9</guid></item>
<item><title>Ep 0</title><pubDate>1 Oct 2026</pubDate><enclosure url="/files/e0" type="audio/x-m4a" length="9"/><itunes:duration>754</itunes:duration></item>
<item><title>Ep 2 again</title><guid>g2</guid><enclosure url="https://cdn.ex.com/dup.mp3" type="audio/mpeg"/></item>
</channel></rss>`;

test('a feed is recognised by its root, whatever the server calls it', () => {
  assert.equal(FE.looksLikeFeed('application/rss+xml', RSS), true);
  assert.equal(FE.looksLikeFeed('text/xml', '<feed xmlns="http://www.w3.org/2005/Atom">'), true);
  assert.equal(FE.looksLikeFeed('text/html', '﻿<?xml version="1.0"?><rss>'), true);
  assert.equal(FE.looksLikeFeed('text/html', '<!doctype html><html>'), false);
  assert.equal(FE.looksLikeFeed('application/xml', '<svg xmlns="x">'), false);
  assert.equal(FE.looksLikeFeed('audio/mpeg', '<rss>'), false, 'a media type is a file, not a feed');
});

test('RSS: episodes with a web file, newest first, cleaned and de-duplicated', () => {
  const f = FE.parseFeed(RSS, 'https://ex.com/feed.xml');
  assert.equal(f.title, 'Tech & Talk');
  assert.deepEqual(f.episodes.map((e) => [e.key, e.title, e.date, e.url, e.size, e.duration]), [
    ['g2', 'Ep 2: Bits & Bytes', '2026-11-30', 'https://cdn.ex.com/e2.mp3?x=1&y=2', 12345, 3723],
    ['https://ex.com/files/e0', 'Ep 0', '2026-10-01', 'https://ex.com/files/e0', 9, 754],
  ]);
  assert.equal(f.total, 3, 'the repeated guid is counted but listed once');
});

test('Atom feeds work too', () => {
  const a = '<feed xmlns="http://www.w3.org/2005/Atom"><title>Atom Show</title><entry><title>A1</title><id>tag:a1</id><published>2026-11-20T00:00:00Z</published><link rel="alternate" href="https://ex.com/a1"/><link rel="enclosure" href="https://ex.com/a1.ogg" type="audio/ogg" length="7"/></entry></feed>';
  const f = FE.parseFeed(a, 'https://ex.com/atom');
  assert.equal(f.title, 'Atom Show');
  assert.deepEqual(f.episodes.map((e) => [e.key, e.url, e.date, e.type]), [['tag:a1', 'https://ex.com/a1.ogg', '2026-11-20', 'audio/ogg']]);
});

test('hostile feeds: no entity tricks, no huge lists, no odd links', () => {
  const bomb = `<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;">]><rss><channel><title>&b;</title><item><title>&b;</title><enclosure url="https://ex.com/x.mp3"/></item></channel></rss>`;
  const f = FE.parseFeed(bomb, 'https://ex.com/');
  assert.equal(f.title, '&b;', 'custom entities are never expanded');
  const many = `<rss><channel><title>T</title>${Array.from({ length: 700 }, (_, i) => `<item><guid>k${i}</guid><enclosure url="https://ex.com/${i}.mp3"/></item>`).join('')}</channel></rss>`;
  const m = FE.parseFeed(many, 'https://ex.com/');
  assert.equal(m.episodes.length, FE.MAX_EPISODES);
  assert.equal(m.total, 700);
  const odd = '<rss><channel><item><enclosure url="file:///etc/passwd"/></item><item><enclosure url="https://u:p@ex.com/a.mp3"/></item><item><enclosure url="data:audio/mpeg;base64,AA"/></item></channel></rss>';
  assert.deepEqual(FE.parseFeed(odd, 'https://ex.com/').episodes, []);
});

test('episode file names: show, date and title, with the right extension', () => {
  assert.equal(FE.episodeName('Tech & Talk', { date: '2026-11-30', title: 'Ep 2: Bits/Bytes', url: 'https://cdn.ex.com/e2.mp3?x=1', type: 'audio/mpeg' }), 'Tech & Talk - 2026-11-30 - Ep 2_ Bits_Bytes.mp3');
  assert.equal(FE.episodeName('Show', { date: '', title: 'Talk', url: 'https://ex.com/get?id=4', type: 'audio/x-m4a' }), 'Show - Talk.m4a');
  assert.equal(FE.episodeName('../../etc', { date: '2026-01-01', title: '.hidden', url: 'https://ex.com/a', type: '' }), '.._.._etc - 2026-01-01 - .hidden'.replace(/^\.+/, ''));
  const long = FE.episodeName('S'.repeat(100), { date: '2026-01-01', title: 'T'.repeat(200), url: 'https://ex.com/a.mp3', type: '' });
  assert.ok(long.length <= 140 && long.endsWith('.mp3'));
});

test('dates and durations in the forms feeds use', () => {
  assert.equal(FE.parseDate('Tue, 01 Dec 2026 08:00:00 -0500'), '2026-12-01');
  assert.equal(FE.parseDate('2026-11-20T00:00:00Z'), '2026-11-20');
  assert.equal(FE.parseDate('soon'), '');
  assert.equal(FE.parseDuration('45:10'), 2710);
  assert.equal(FE.parseDuration('3600'), 3600);
  assert.equal(FE.parseDuration('about an hour'), 0);
});

test('following: only episodes not seen before are new, oldest first, at most 20 a check', () => {
  const eps = [{ key: 'c', date: '2026-03-01' }, { key: 'b', date: '2026-02-01' }, { key: 'a', date: '2026-01-01' }];
  assert.deepEqual(FE.newEpisodes(eps, ['a']).map((e) => e.key), ['b', 'c']);
  const many = Array.from({ length: 30 }, (_, i) => ({ key: `k${i}`, date: `2026-01-${String(i + 1).padStart(2, '0')}` }));
  const r = FD.afterCheck({ url: 'https://ex.com/f', seen: [] }, many, FE.newEpisodes(many, []), Date.UTC(2026, 11, 1));
  assert.equal(r.take.length, FD.MAX_NEW_PER_CHECK);
  assert.equal(r.take[r.take.length - 1].key, 'k29', 'the newest are the ones taken');
  assert.equal(r.skipped, 10);
  assert.equal(r.feed.seen.length, 30, 'everything listed now counts as seen');
  assert.equal(r.feed.checked, '2026-12-01T00:00:00.000Z');
});

test('a feed is due at start and every 6 hours', () => {
  const now = Date.UTC(2026, 11, 1, 12);
  assert.equal(FD.due({ checked: '' }, now, now), true);
  assert.equal(FD.due({ checked: new Date(now - 60000).toISOString() }, now, now - 120000), false, 'checked since this start');
  assert.equal(FD.due({ checked: new Date(now - 60000).toISOString() }, now, now), true, 'checked before this start');
  assert.equal(FD.due({ checked: new Date(now - FD.EVERY_MS).toISOString() }, now, 0), true);
  assert.equal(FD.due({ checked: new Date(now - FD.EVERY_MS + 1000).toISOString() }, now, 0), false);
});

test('the followed list is saved privately and cleaned when read', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-feeds-'));
  FD.save(dir, [{ url: 'https://ex.com/feed.xml', title: 'Show', seen: ['a', 'b'], checked: '2026-12-01T00:00:00Z' }, { url: 'file:///etc/passwd', title: 'x' }]);
  if (process.platform !== 'win32') assert.equal(fs.statSync(path.join(dir, FD.FILE)).mode & 0o777, 0o600);
  const { feeds, problem } = FD.load(dir);
  assert.equal(problem, '');
  assert.deepEqual(feeds, [{ url: 'https://ex.com/feed.xml', host: 'ex.com', title: 'Show', seen: ['a', 'b'], checked: '2026-12-01T00:00:00.000Z', note: '' }]);
  fs.writeFileSync(path.join(dir, FD.FILE), '{"format":1,"feeds":[');
  assert.match(FD.load(dir).problem, /damaged/);
  assert.deepEqual(FD.load(dir).feeds, []);
  fs.rmSync(dir, { recursive: true, force: true });
});
