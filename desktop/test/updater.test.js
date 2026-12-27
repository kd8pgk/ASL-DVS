const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');
const U = require('../src/updater');

const sha = (b) => crypto.createHash('sha256').update(b).digest('hex');
const LIN = Buffer.concat([Buffer.from([0x7f, 0x45, 0x4c, 0x46, 2, 1, 1, 0, 0x41, 0x49, 2]), crypto.randomBytes(5000)]);
const WIN = Buffer.concat([Buffer.from('MZ'), crypto.randomBytes(5000)]);

function setup(o = {}) {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'ncup-')));
  const platform = o.platform || 'linux';
  const kind = U.KINDS[platform];
  const body = o.body || (platform === 'win32' ? WIN : LIN);
  const latest = o.latest || '0.24.0';
  const running = path.join(root, o.file || kind.name('0.23.0'));
  fs.writeFileSync(running, 'old version');
  const states = [];
  const asked = [];
  const menu = [];
  const drops = [...(o.drops || [])];
  const get = async (url, { headers = {}, signal, onHead, onData }) => {
    asked.push({ url, range: headers.Range || '' });
    if (signal.aborted) throw Object.assign(new Error('Stopped.'), { code: 'stopped' });
    if (o.offline) throw Object.assign(new Error('offline'), { code: 'net' });
    const send = (data) => {
      onHead(200, {});
      onData(Buffer.from(JSON.stringify(data)));
    };
    if (url.includes('/matching-refs/')) return send([{ ref: `refs/tags/${kind.tag}0.9.0` }, { ref: `refs/tags/${kind.tag}${latest}` }, { ref: `refs/tags/${kind.tag}0.10.0` }, { ref: `refs/tags/${kind.tag}x` }]);
    if (url.includes('/releases/tags/')) {
      if (o.noRelease) return onHead(404, {});
      return send({ tag_name: `${kind.tag}${latest}`, assets: [{ name: kind.name(latest), size: body.length, digest: `sha256:${o.sha || sha(body)}`, browser_download_url: 'https://evil.example/x' }] });
    }
    const from = headers.Range ? Number(/^bytes=(\d+)-$/.exec(headers.Range)[1]) : 0;
    if (from && o.noRange) onHead(200, {});
    else onHead(from ? 206 : 200, from ? { 'content-range': [`bytes ${from}-${body.length - 1}/${body.length}`] } : {});
    const start = from && o.noRange ? 0 : from;
    const cut = drops.shift();
    if (cut) {
      onData(body.subarray(start, start + cut));
      if (o.onCut) o.onCut();
      if (signal.aborted) throw Object.assign(new Error('Stopped.'), { code: 'stopped' });
      throw Object.assign(new Error('dropped'), { code: 'net' });
    }
    onData(body.subarray(start));
    return undefined;
  };
  const make = (extra = {}) => U.createUpdater({
    platform, version: o.version || '0.23.0', dir: path.join(root, 'data', 'update'), getRunning: () => (o.none ? '' : running), get,
    menuCopy: (m) => {
      menu.push(m);
      if (o.menuFails) return { error: 'open' };
      return null;
    },
    onState: (s) => states.push(s), log: () => {}, limits: { minSize: 1000, retryMs: 1, spare: 0 }, ...extra,
  });
  return { root, running, body, states, asked, menu, make, up: make(), names: () => fs.readdirSync(root).filter((n) => n !== 'data').sort(), update: () => { try { return fs.readdirSync(path.join(root, 'data', 'update')); } catch { return []; } } };
}

async function held(name, fn) {
  const real = fs.unlinkSync;
  fs.unlinkSync = (f) => {
    if (name.test(f)) throw Object.assign(new Error('open'), { code: 'EBUSY' });
    return real(f);
  };
  try {
    await fn();
  } finally {
    fs.unlinkSync = real;
  }
}

test('versions compare by number, and only plain versions count', () => {
  assert.equal(U.newer('0.10.0', '0.9.9'), true);
  assert.equal(U.newer('0.9.9', '0.10.0'), false);
  assert.equal(U.newer('1.0.0', '1.0.0'), false);
  for (const bad of ['1.0', '1.0.0.1', 'v1.0.0', '1.0.0-rc', '', '../1']) assert.equal(U.newer(bad, '0.0.1'), false, bad);
  assert.equal(U.newestVersion([{ ref: 'refs/tags/desktop-v0.9.0' }, { ref: 'refs/tags/desktop-v0.21.0' }, { ref: 'refs/tags/desktop-win-v0.30.0' }, { ref: 'refs/tags/desktop-v0.3.0' }, null, {}], U.KINDS.linux), '0.21.0');
  assert.equal(U.newestVersion({ message: 'x' }, U.KINDS.linux), '');
});

test('only a finished release with the right name, size and SHA-256 is taken', () => {
  const kind = U.KINDS.linux;
  const good = { name: 'NodeController-1.2.3.AppImage', size: 1e8, digest: `sha256:${'a'.repeat(64)}` };
  const rel = (a, more = {}) => ({ tag_name: 'desktop-v1.2.3', assets: [a], ...more });
  assert.deepEqual(U.pickAsset(rel(good), kind, '1.2.3'), { version: '1.2.3', name: good.name, size: 1e8, sha: 'a'.repeat(64) });
  for (const bad of [{ ...good, digest: null }, { ...good, digest: 'md5:1' }, { ...good, size: 5 }, { ...good, size: 9e9 }, { ...good, size: '1e8' }, { ...good, name: 'Other.AppImage' }]) assert.equal(U.pickAsset(rel(bad), kind, '1.2.3'), null);
  assert.equal(U.pickAsset(rel(good, { draft: true }), kind, '1.2.3'), null);
  assert.equal(U.pickAsset(rel(good, { tag_name: 'desktop-v1.2.4' }), kind, '1.2.3'), null);
});

test('only this repository on GitHub, and the two hosts GitHub keeps its files on, may be asked', () => {
  for (const u of ['https://api.github.com/repos/kd8pgk/ASL-DVS/releases/tags/desktop-v1.0.0', 'https://github.com/kd8pgk/ASL-DVS/releases/download/desktop-v1.0.0/x', 'https://objects.githubusercontent.com/a?b=c', 'https://release-assets.githubusercontent.com/a']) assert.equal(U.allowUpdateRequest(u), true, u);
  for (const u of ['http://github.com/kd8pgk/ASL-DVS/releases/download/a/b', 'https://github.com/other/repo/releases/download/a/b', 'https://github.com/kd8pgk/ASL-DVS/../../other/x', 'https://api.github.com/user', 'https://github.com:8443/kd8pgk/ASL-DVS/releases/download/a/b', 'https://a@github.com/kd8pgk/ASL-DVS/releases/download/a/b', 'https://raw.githubusercontent.com/a', 'https://objects.githubusercontent.com.evil.example/a', 'http://127.0.0.1/', 'file:///etc/passwd', 'junk']) assert.equal(U.allowUpdateRequest(u), false, u);
  assert.equal(U.allowUpdateRequest('http://127.0.0.1:81/x', 'http://127.0.0.1:81'), true);
  assert.equal(U.allowUpdateRequest('http://127.0.0.1:82/x', 'http://127.0.0.1:81'), false);
});

test('the new file takes the new version in its name, a file with another name keeps it', () => {
  assert.equal(U.newPath('/h/Downloads/NodeController-0.23.0.AppImage', '0.24.0', 'linux'), '/h/Downloads/NodeController-0.24.0.AppImage');
  assert.equal(U.newPath('/h/NodeController-0.23.0 (1).AppImage', '0.24.0', 'linux'), '/h/NodeController-0.24.0.AppImage');
  assert.equal(U.newPath('/h/.local/share/node-controller/NodeController.AppImage', '0.24.0', 'linux'), '/h/.local/share/node-controller/NodeController.AppImage');
  assert.equal(U.newPath('/h/my app.AppImage', '0.24.0', 'linux'), '/h/my app.AppImage');
  assert.equal(U.newPath('C:\\Users\\u\\Downloads\\NodeControllerWin-0.23.0.exe', '0.24.0', 'win32'), 'C:\\Users\\u\\Downloads\\NodeControllerWin-0.24.0.exe');
  assert.equal(U.newPath('C:\\P\\Node Controller\\NodeControllerWin.exe', '0.24.0', 'win32'), 'C:\\P\\Node Controller\\NodeControllerWin.exe');
});

test('one press gets the new version, checks it and puts it in place of the old one', async () => {
  const s = setup();
  const r = await s.up.start();
  assert.equal(r.state, 'ready');
  assert.deepEqual(s.names(), ['NodeController-0.24.0.AppImage']);
  const file = path.join(s.root, 'NodeController-0.24.0.AppImage');
  assert.deepEqual(fs.readFileSync(file), s.body);
  if (process.platform !== 'win32') assert.equal(fs.statSync(file).mode & 0o777, 0o755);
  assert.deepEqual(s.menu, [{ file, version: '0.24.0' }]);
  assert.deepEqual(s.up.ready(), { version: '0.24.0', file });
  assert.deepEqual(s.update(), []);
  assert.deepEqual([...new Set(s.states.map((x) => x.state))], ['looking', 'downloading', 'checking-file', 'ready']);
  assert.ok(s.asked.every((a) => /^https:\/\/(api\.)?github\.com\//.test(a.url)), 'the address in the answer is never used');
  const n = s.asked.length;
  await s.up.start();
  assert.equal(s.asked.length, n, 'nothing more is asked until the restart');
});

test('nothing is downloaded when this is the newest version, or a newer one than GitHub has', async () => {
  for (const version of ['0.24.0', '0.25.0']) {
    const s = setup({ version });
    assert.equal((await s.up.start()).state, 'newest');
    assert.equal(s.asked.length, 1);
    assert.equal(fs.readFileSync(s.running, 'utf8'), 'old version');
  }
});

test('a dropped download goes on from where it stopped', async () => {
  const s = setup({ drops: [1000, 700] });
  assert.equal((await s.up.start()).state, 'ready');
  assert.deepEqual(s.asked.slice(2).map((a) => a.range), ['', 'bytes=1000-', 'bytes=1700-']);
  assert.ok(s.states.some((x) => x.waiting));
});

test('a server that cannot go on in the middle is asked for the whole file again', async () => {
  const s = setup({ drops: [1000], noRange: true });
  assert.equal((await s.up.start()).state, 'ready');
  assert.deepEqual(fs.readFileSync(path.join(s.root, 'NodeController-0.24.0.AppImage')), s.body);
});

test('Stop keeps what is here, and the next press goes on from it, also after a restart', async () => {
  const o = { drops: [1200] };
  const s = setup(o);
  o.onCut = () => s.up.stop();
  const r = await s.up.start();
  assert.deepEqual([r.state, r.got, r.size], ['stopped', 1200, s.body.length]);
  assert.equal(fs.readFileSync(s.running, 'utf8'), 'old version');
  assert.equal(s.update().length, 1);
  assert.equal((await s.make().start()).state, 'ready');
  assert.equal(s.asked.at(-1).range, 'bytes=1200-');
});

test('a connection that keeps dropping gives up, says so and keeps the part', async () => {
  const s = setup({ offline: true });
  const r = await s.up.start();
  assert.equal(r.state, 'failed');
  assert.match(r.text, /Check the internet connection/);
  const part = setup({ drops: [500, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1] });
  const p = await part.up.start();
  assert.equal(p.state, 'failed');
  assert.match(p.text, /Press Update to carry on/);
  assert.equal(p.got, 500);
  assert.equal(part.update().length, 1);
});

test('a file that does not match is thrown away and the old version stays', async () => {
  for (const o of [{ sha: 'b'.repeat(64) }, { body: Buffer.concat([Buffer.from('#!/bin/sh\n'), Buffer.alloc(3000)]) }, { platform: 'win32', body: LIN }]) {
    const s = setup(o);
    const before = s.names();
    const r = await s.up.start();
    assert.equal(r.state, 'failed');
    assert.match(r.text, /thrown away/);
    assert.deepEqual(s.names(), before);
    assert.equal(fs.readFileSync(s.running, 'utf8'), 'old version');
    assert.deepEqual(s.update(), []);
    assert.equal(s.up.ready(), null);
    assert.deepEqual(s.menu, []);
  }
});

test('a part of another version is cleared away', async () => {
  const s = setup();
  const dir = path.join(s.root, 'data', 'update');
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, 'NodeController-0.23.5.AppImage.aaaaaaaaaaaa.part'), 'x');
  await s.up.start();
  assert.deepEqual(s.update(), []);
});

test('no room, no right to write and a release that is not finished are said before the download', async (t) => {
  const room = setup();
  assert.match((await room.make({ limits: { minSize: 1000, spare: 1e18 } }).start()).text, /not enough room/);
  assert.match((await setup({ noRelease: true }).up.start()).text, /not ready on GitHub yet/);
  assert.equal(room.asked.length, 2);
  if (process.platform === 'win32' || process.getuid() === 0) {
    t.diagnostic('the folder check needs a user that is not root');
    return;
  }
  const s = setup();
  fs.chmodSync(s.root, 0o555);
  const r = await s.make({ dir: fs.mkdtempSync(path.join(os.tmpdir(), 'ncup-d-')) }).start();
  fs.chmodSync(s.root, 0o755);
  assert.match(r.text, /cannot replace itself in/);
});

test('Windows: a copy with a plain name is moved aside, replaced, and the old one cleared at the next start', async () => {
  const s = setup({ platform: 'win32', file: 'NodeControllerWin.exe' });
  await held(/\.old$/, async () => assert.equal((await s.up.start()).state, 'ready'));
  const [now, old] = s.names();
  assert.equal(now, 'NodeControllerWin.exe');
  assert.match(old, /^NodeControllerWin\.exe\.\d+\.old$/);
  assert.deepEqual(fs.readFileSync(s.running), s.body);
  assert.equal(fs.readFileSync(path.join(s.root, old), 'utf8'), 'old version');
  const next = s.make();
  assert.equal(next.sweep(), 0);
  assert.deepEqual(s.names(), ['NodeControllerWin.exe']);
  assert.equal(next.sweep(), 0);
});

test('Windows: an old exe that is still open is cleared later, never the one that runs', async () => {
  const s = setup({ platform: 'win32' });
  await held(/0\.23\.0\.exe$/, async () => {
    assert.equal((await s.up.start()).state, 'ready');
    assert.deepEqual(s.names(), ['NodeControllerWin-0.23.0.exe', 'NodeControllerWin-0.24.0.exe']);
    assert.equal(s.make({ getRunning: () => path.join(s.root, 'NodeControllerWin-0.24.0.exe') }).sweep(), 1);
  });
  assert.equal(s.make({ getRunning: () => path.join(s.root, 'NodeControllerWin-0.24.0.exe') }).sweep(), 0);
  assert.deepEqual(s.names(), ['NodeControllerWin-0.24.0.exe']);
});

test('when the new file cannot be put in place the old one is back where it was', async () => {
  const s = setup({ platform: 'win32', file: 'NodeControllerWin.exe' });
  const real = fs.renameSync;
  fs.renameSync = (a, b) => {
    if (a.endsWith('.new')) throw Object.assign(new Error('no'), { code: 'EIO' });
    return real(a, b);
  };
  let r;
  try {
    r = await s.up.start();
  } finally {
    fs.renameSync = real;
  }
  assert.equal(r.state, 'failed');
  assert.deepEqual(s.names(), ['NodeControllerWin.exe']);
  assert.equal(fs.readFileSync(s.running, 'utf8'), 'old version');
});

test('the leftovers list only ever removes this app\'s own old files', () => {
  for (const f of ['/h/NodeController-0.24.0.AppImage.new', '/h/NodeControllerWin.exe.5.old', '/h/NodeControllerWin-0.23.0.exe']) assert.equal(U.ownLeftover(f), true, f);
  for (const f of ['/etc/passwd', 'NodeController.new', '/h/nodes.json', '/h/NodeController-0.24.0.AppImage', '', null, 5]) assert.equal(U.ownLeftover(f), false, String(f));
});

test('a menu copy that could not be updated is said, and a copy that is no AppImage has no Update', async () => {
  const s = setup({ menuFails: true });
  const r = await s.up.start();
  assert.equal(r.state, 'ready');
  assert.match(r.note, /menu starts could not be updated/);
  const none = setup({ none: true });
  assert.equal(none.up.status().available, false);
  await none.up.start();
  assert.equal(none.asked.length, 0);
});
