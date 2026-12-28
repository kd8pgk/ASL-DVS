const test = require('node:test');
const assert = require('node:assert/strict');
const H = require('../src/health');
const { createSessions } = require('../src/sessions');

test('the free shared memory is read on Linux only, and an odd answer is no answer', () => {
  const statfs = () => ({ blocks: 1000, bavail: 512, bsize: 1024 * 1024 });
  assert.equal(H.shmFreeMb({ platform: 'linux', statfs }), 512);
  assert.equal(H.shmFreeMb({ platform: 'win32', statfs }), null);
  assert.equal(H.shmFreeMb({ platform: 'linux', statfs: () => { throw new Error('no'); } }), null);
  assert.equal(H.shmFreeMb({ platform: 'linux', statfs: () => ({ blocks: 0, bavail: 0, bsize: 4096 }) }), null);
  assert.equal(H.shmFreeMb({ platform: 'linux', statfs: () => ({}) }), null);
});

test('almost no shared memory is noticed, and no answer is not', () => {
  assert.equal(H.lowShm(0), true);
  assert.equal(H.lowShm(H.LOW_SHM_MB - 1), true);
  assert.equal(H.lowShm(H.LOW_SHM_MB), false);
  assert.equal(H.lowShm(null), false);
});

test('the log line says how much room was left', () => {
  assert.equal(H.roomNote({ freemem: () => 900 * 1024 * 1024, shm: () => 40 }), 'memory free 900 MB, /dev/shm free 40 MB');
  assert.equal(H.roomNote({ freemem: () => 1024 * 1024, shm: () => null }), 'memory free 1 MB');
});

test('the window is loaded again three times in a minute, not a fourth time', () => {
  let t = 0;
  const lim = H.createLimit({ now: () => t });
  assert.deepEqual([lim.hit(), lim.hit(), lim.hit(), lim.hit()], [false, false, false, true]);
  t = 60001;
  assert.equal(lim.hit(), false);
});

test('a page that cannot be started offers a restart, a crashed one does not', () => {
  assert.equal(H.goneError('launch-failed').restart, true);
  for (const r of ['crashed', 'killed', 'oom', 'abnormal-exit']) assert.equal(H.goneError(r).restart, false, r);
  assert.match(H.goneError('crashed').message, /stopped working \(crashed\)/);
  assert.match(H.goneError('oom').message, /ran out of memory/);
});

function fakeSessions(fail = '') {
  const log = [];
  const made = new Map();
  const step = (name, what) => {
    log.push(`${name} ${what}`);
    if (fail === what) return Promise.reject(new Error('no'));
    return fail === 'hang' ? new Promise(() => {}) : Promise.resolve();
  };
  const fromPartition = (name) => {
    if (!made.has(name)) {
      made.set(name, {
        setPermissionRequestHandler() {},
        setPermissionCheckHandler() {},
        setDevicePermissionHandler() {},
        setSpellCheckerEnabled() {},
        setSpellCheckerLanguages(list) {
          log.push(`${name} spelling ${list.length}`);
        },
        webRequest: { onBeforeRequest() {}, onCompleted() {} },
        closeAllConnections: () => step(name, 'connections'),
        clearHostResolverCache: () => step(name, 'names'),
        clearCache: () => step(name, 'cache'),
        clearStorageData: () => step(name, 'storage'),
      });
    }
    return made.get(name);
  };
  const nodes = [{ id: 'a', host: '192.168.1.5' }, { id: 'b', host: '192.168.1.6' }];
  return { log, ses: createSessions({ session: { fromPartition }, getNodes: () => nodes, log: () => {} }) };
}

test('a reset clears the connections and the cache of every node, and never the log-ins', async () => {
  const { log, ses } = fakeSessions();
  assert.equal(await ses.refresh(1000), 'ok');
  for (const p of ['persist:node-a', 'persist:node-b', 'lasthard']) {
    for (const w of ['connections', 'names', 'cache']) assert.ok(log.includes(`${p} ${w}`), `${p} ${w}`);
  }
  assert.equal(log.some((l) => l.endsWith('storage')), false);
  assert.deepEqual(log.filter((l) => / spelling /.test(l)).map((l) => l.split(' ')[2]), ['0', '0', '0'], 'and no spelling list is fetched');
});

test('a step that fails or never ends does not hold the reset', async () => {
  assert.equal(await fakeSessions('cache').ses.refresh(1000), '3 of 9 steps failed');
  assert.equal(await fakeSessions('hang').ses.refresh(30), 'no answer');
});
