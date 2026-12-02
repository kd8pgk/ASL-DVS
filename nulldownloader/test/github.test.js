const test = require('node:test');
const assert = require('node:assert/strict');
const GH = require('../src/github');
const ST = require('../src/store');

test('github/owner and github/owner/repo are understood, other GitHub pages are not', () => {
  assert.equal(GH.shorthand('github/kd8pgk'), 'https://github.com/kd8pgk');
  assert.equal(GH.shorthand('GitHub/KD8PGK'), 'https://github.com/KD8PGK');
  assert.equal(GH.shorthand('github.com/kd8pgk/ASL-DVS/'), 'https://github.com/kd8pgk/ASL-DVS');
  assert.equal(GH.shorthand('https://www.github.com/kd8pgk'), 'https://github.com/kd8pgk');
  assert.equal(GH.shorthand('github/kd8pgk/ASL-DVS/releases'), '');
  assert.equal(GH.shorthand('github/-bad'), '');
  assert.equal(GH.shorthand('github/features'), '');
  assert.equal(GH.shorthand('gitlab/kd8pgk'), '');
  const m = GH.match('https://github.com/kd8pgk');
  assert.equal(m.owner, 'kd8pgk');
  assert.equal(m.repo, '');
  assert.equal(m.reposUrl, 'https://api.github.com/users/kd8pgk/repos?per_page=100&sort=pushed&type=owner');
  assert.equal(m.releasesUrl('ASL-DVS'), 'https://api.github.com/repos/kd8pgk/ASL-DVS/releases?per_page=100');
  assert.equal(GH.match('https://github.com/kd8pgk/ASL-DVS.git').repo, 'ASL-DVS');
  for (const u of ['http://github.com/kd8pgk', 'https://github.com/kd8pgk/ASL-DVS/releases', 'https://github.com/kd8pgk?tab=repos', 'https://gist.github.com/kd8pgk', 'https://github.com/', 'https://github.com/login', 'https://github.com/kd8pgk/ASL-DVS/releases/download/v1/a.apk']) assert.equal(GH.match(u), null, u);
});

test('the owner list keeps the owner\'s own repositories, forks left out, at most 20', () => {
  const list = [{ name: 'ASL-DVS', owner: { login: 'kd8pgk' } }, { name: 'forked', fork: true, owner: { login: 'kd8pgk' } }, { name: 'other', owner: { login: 'someone' } }, { name: '../x' }, 'junk'];
  assert.deepEqual(GH.reposFrom(JSON.stringify(list), 'kd8pgk'), ['ASL-DVS']);
  const many = Array.from({ length: 40 }, (_, i) => ({ name: `r${i}`, owner: { login: 'kd8pgk' } }));
  assert.equal(GH.reposFrom(JSON.stringify(many), 'kd8pgk').length, GH.MAX_REPOS);
  assert.equal(GH.reposFrom('not json', 'kd8pgk'), null);
});

test('release downloads: newest of each app first, older after, manuals and scripts left out', () => {
  const dl = (tag, name) => ({ name, browser_download_url: `https://github.com/kd8pgk/ASL-DVS/releases/download/${tag}/${name}`, size: 6 * 1024 * 1024 });
  const releases = [
    { tag_name: 'android-v0.10.38', published_at: '2026-11-10T00:00:00Z', assets: [dl('android-v0.10.38', 'NodeTalker-0.10.38.apk')] },
    { tag_name: 'android-v0.10.39', published_at: '2026-11-11T00:00:00Z', prerelease: true, assets: [dl('android-v0.10.39', 'NodeTalker-0.10.39.apk')] },
    { tag_name: 'android-v0.10.40', published_at: '2026-11-12T00:00:00Z', prerelease: true, assets: [dl('android-v0.10.40', 'NodeTalker-0.10.40.apk')] },
    { tag_name: 'desktop-v0.12.1', published_at: '2026-11-20T00:00:00Z', assets: [dl('desktop-v0.12.1', 'NodeController-0.12.1.AppImage'), dl('desktop-v0.12.1', 'install.sh'), dl('desktop-v0.12.1', 'User_Manual.pdf'), dl('desktop-v0.12.1', 'Quick-Guide-1.2.zip'), dl('desktop-v0.12.1', 'tool.py')] },
    { tag_name: 'draft', draft: true, assets: [dl('draft', 'Secret-1.0.apk')] },
    { tag_name: 'evil', published_at: '2026-11-30T00:00:00Z', assets: [{ name: 'x.apk', browser_download_url: 'https://evil.example/x.apk' }, { name: 'y.apk', browser_download_url: 'https://github.com/other/repo/releases/download/v1/y.apk' }] },
  ];
  const assets = GH.assetsFrom(JSON.stringify(releases), 'kd8pgk', 'ASL-DVS');
  assert.equal(assets.length, 8);
  const page = GH.build(assets);
  assert.deepEqual(page.files.map((f) => f.name), ['NodeController-0.12.1.AppImage', 'NodeTalker-0.10.38.apk', 'NodeTalker-0.10.40.apk', 'NodeTalker-0.10.39.apk']);
  assert.equal(page.latest, 3);
  assert.equal(page.total, 4);
  assert.equal(page.others, 4);
  assert.equal(page.files[1].note, 'ASL-DVS · android-v0.10.38 · Stable · latest · 6.0 MB');
  assert.equal(page.files[2].note, 'ASL-DVS · android-v0.10.40 · Testing · latest · 6.0 MB');
  assert.match(page.files[3].note, / Testing · older /);
  assert.equal(page.files[0].host, 'github.com');
  for (const n of ['a.PDF', 'b.sh', 'c.ps1', 'Install Guide.zip', 'README.txt', 'run.js']) assert.ok(GH.excluded(n), n);
  for (const n of ['NodeTalker-0.10.39.apk', 'NullBrowser-0.24.0.AppImage', 'image.img.xz', 'guidelines-tool.deb']) assert.ok(!GH.excluded(n), n);
});

test('a GitHub list kept in the queue keeps its notes and nothing else', () => {
  const page = GH.build(GH.assetsFrom(JSON.stringify([{ tag_name: 't', published_at: '2026-01-01T00:00:00Z', assets: [{ name: 'A-1.apk', browser_download_url: 'https://github.com/o/r/releases/download/t/A-1.apk', size: 10 }] }]), 'o', 'r'));
  delete page.latest;
  const raw = { format: ST.FORMAT, items: [{ id: 1, url: 'https://github.com/o/r', host: 'github.com', name: 'r', state: 'page', page }] };
  const back = ST.cleanState(raw);
  const it = back.items.find((i) => i.id === 1);
  assert.equal(it.page.files[0].note, 'r · t · Stable · latest · 1 KB');
});
