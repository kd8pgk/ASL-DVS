const test = require('node:test');
const assert = require('node:assert/strict');
const EX = require('../src/expect');
const GH = require('../src/github');
const ST = require('../src/store');

const hex = `${'a'.repeat(32)}${'0123456789'.repeat(3)}ab`;

test('a digest is found in common forms', () => {
  assert.equal(EX.parse(hex), hex);
  assert.equal(EX.parse(`  ${hex.toUpperCase()}\n`), hex);
  assert.equal(EX.parse(`sha256:${hex}`), hex);
  assert.equal(EX.parse(`${hex}  app.AppImage`), hex);
  assert.equal(EX.parse(`SHA256 (x) = ${hex}`), hex);
  assert.equal(EX.parse(`${hex} ${hex}`), hex);
});

test('anything unclear is refused', () => {
  for (const t of [null, '', hex.slice(0, 63), `${hex}ab`, '0'.repeat(128), `${hex} ${'b'.repeat(64)}`, 'z'.repeat(64), hex + ' '.repeat(2000)]) assert.equal(EX.parse(t), '');
});

test('GitHub digests must be sha256', () => {
  assert.equal(EX.fromGitHub(`sha256:${hex}`), hex);
  assert.equal(EX.fromGitHub(`SHA256:${hex.toUpperCase()}`), hex);
  for (const t of [`sha512:${hex}`, 'sha256:abc', null, 12]) assert.equal(EX.fromGitHub(t), '');
});

test('a match keeps the verdict and a mismatch holds the file', () => {
  const ok = EX.judge({ verdict: 'program', label: 'program', reason: 'it is a Linux or Android program' }, hex, hex);
  assert.equal(ok.verdict, 'program');
  assert.match(ok.reason, /^it is a Linux or Android program; SHA-256 matches/);
  const bad = EX.judge({ verdict: 'clean', label: 'PDF', reason: '' }, hex, 'b'.repeat(64));
  assert.equal(bad.verdict, 'held');
  assert.equal(bad.label, 'PDF');
  assert.match(bad.reason, /^SHA-256 does not match/);
  assert.deepEqual(EX.judge({ verdict: 'clean', label: 'PDF', reason: '' }, hex, ''), { verdict: 'clean', label: 'PDF', reason: '' });
});

function dl(tag, name, digest) {
  return { name, size: 1000, ...(digest ? { digest } : {}), browser_download_url: `https://github.com/kd8pgk/ASL-DVS/releases/download/${tag}/${name}` };
}

test('the release list carries the published digest', () => {
  const body = JSON.stringify([{ tag_name: 'nullreader-v0.9.0', published_at: '2026-12-01T00:00:00Z', prerelease: true, assets: [dl('nullreader-v0.9.0', 'NullReader-0.9.0.AppImage', `sha256:${hex}`), dl('nullreader-v0.9.0', 'Other-0.9.0.AppImage', 'md5:zz')] }]);
  const assets = GH.assetsFrom(body, 'kd8pgk', 'ASL-DVS');
  const files = GH.build(assets).files;
  const a = files.find((f) => f.name === 'NullReader-0.9.0.AppImage');
  assert.equal(a.digest, hex);
  assert.ok(a.note.endsWith('SHA-256 published'));
  assert.equal(files.find((f) => f.name === 'Other-0.9.0.AppImage').digest, undefined);
});

test('update links are recognised only exactly', () => {
  assert.equal(GH.updatePlatform('https://github.com/kd8pgk/ASL-DVS?update=android'), 'android');
  assert.equal(GH.updatePlatform('https://github.com/kd8pgk/ASL-DVS?update=desktop'), 'desktop');
  assert.equal(GH.updatePlatform('https://github.com/kd8pgk/ASL-DVS?update=windows'), 'windows');
  for (const u of ['https://github.com/kd8pgk/ASL-DVS', 'http://github.com/kd8pgk/ASL-DVS?update=android', 'https://github.com/kd8pgk/ASL-DVS?update=ios', 'https://github.com/other/ASL-DVS?update=android', 'https://github.com/kd8pgk/ASL-DVS?update=android&x=1', 'https://github.com:444/kd8pgk/ASL-DVS?update=android', 'nonsense']) assert.equal(GH.updatePlatform(u), '', u);
});

test('the newest testing build of each app is chosen', () => {
  const rel = (tag, when, pre, name) => ({ tag_name: tag, published_at: when, prerelease: pre, assets: [dl(tag, name)] });
  const body = JSON.stringify([
    rel('nullreader-v0.9.0', '2026-12-01T00:00:00Z', true, 'NullReader-0.9.0.AppImage'),
    rel('nullreader-v0.8.0', '2026-11-01T00:00:00Z', true, 'NullReader-0.8.0.AppImage'),
    rel('nullbrowser-v1.0.0', '2026-12-02T00:00:00Z', false, 'NullBrowser-1.0.0.AppImage'),
    rel('nullbrowser-v0.9.0', '2026-11-30T00:00:00Z', true, 'NullBrowser-0.9.0.AppImage'),
    rel('nullreader-android-v0.3.0', '2026-12-03T00:00:00Z', true, 'NullReaderMobile-0.3.0.apk'),
  ]);
  const found = GH.updatesFrom(GH.assetsFrom(body, 'kd8pgk', 'ASL-DVS'), 'desktop');
  assert.deepEqual(found.map(([l, a]) => [l, a.name]), [['Null Browser', 'NullBrowser-0.9.0.AppImage'], ['Null Reader', 'NullReader-0.9.0.AppImage']]);
  const android = GH.updatesFrom(GH.assetsFrom(body, 'kd8pgk', 'ASL-DVS'), 'android');
  assert.deepEqual(android.map(([l]) => l), ['Null Reader Mobile']);
  assert.match(GH.updatePage(found, 'desktop').reason, /: 2, 2 not found/);
  const some = GH.updatePage(found, 'desktop', { nullreader: '0.9.0' });
  assert.deepEqual(some.page.files.map((f) => f.name), ['NullBrowser-0.9.0.AppImage']);
  assert.match(some.reason, /: 1, 1 up to date, 2 not found/);
  const none = GH.updatePage(found, 'desktop', { nullreader: '0.10.0', nullbrowser: '0.9.0' });
  assert.equal(none.page, null);
  assert.match(none.reason, /^Everything installed is up to date/);
  const old = GH.updatePage(found, 'desktop', { nullreader: '0.8.0' });
  assert.match(old.page.files.find((f) => f.name.startsWith('NullReader')).note, /installed 0\.8\.0/);
});

test('versions compare by number', () => {
  assert.equal(GH.isNewer('0.10.0', '0.9.9'), true);
  assert.equal(GH.isNewer('0.9.0', '0.9.0'), false);
  assert.equal(GH.isNewer('0.9.0', '0.9.0.2'), false);
  assert.equal(GH.isNewer('0.9.0', 'odd'), true);
});

test('the expected digest and waiting links survive a restart', () => {
  const item = { id: 1, url: 'https://example.com/a.pdf', host: 'example.com', name: 'a.pdf', state: 'waiting', expect: 'd'.repeat(64) };
  const raw = JSON.parse(JSON.stringify({ format: ST.FORMAT, seq: 1, stopped: false, mode: 'auto', dest: '', pending: ['https://example.com/b.zip', 'javascript:alert(1)', 5, 'https://example.com/b.zip'], items: [item] }));
  const clean = ST.cleanState(raw);
  assert.equal(clean.items[0].expect, 'd'.repeat(64));
  assert.deepEqual(clean.pending, ['https://example.com/b.zip']);
  assert.equal(ST.cleanItem({ ...item, expect: 'nope' }).expect, '');
});
