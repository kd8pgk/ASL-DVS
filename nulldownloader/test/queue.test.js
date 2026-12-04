const test = require('node:test');
const assert = require('node:assert/strict');
const { createQueue } = require('../src/queue');

function fakeRun() {
  const calls = [];
  let live = 0;
  let maxLive = 0;
  const run = (item) => {
    let resolve;
    const promise = new Promise((r) => {
      resolve = r;
    });
    live += 1;
    maxLive = Math.max(maxLive, live);
    const c = {
      item,
      done: (r = { state: 'ready', verdict: 'clean' }) => {
        live -= 1;
        resolve(r);
      },
      aborted: false,
    };
    calls.push(c);
    return {
      promise,
      abort: () => {
        c.aborted = true;
        live -= 1;
        resolve(null);
      },
    };
  };
  return { run, calls, max: () => maxLive };
}

const tick = () => new Promise((r) => setImmediate(r));
const states = (q) => q.snapshot().map((i) => i.state);

test('one file at a time, in order', async () => {
  const f = fakeRun();
  const q = createQueue(f.run);
  q.add([{ url: 'https://a/1' }, { url: 'https://a/2' }, { url: 'https://a/3' }]);
  await tick();
  assert.deepEqual(states(q), ['fetching', 'waiting', 'waiting']);
  f.calls[0].done();
  await tick();
  assert.deepEqual(states(q), ['ready', 'fetching', 'waiting']);
  f.calls[1].done({ state: 'failed', reason: 'x' });
  await tick();
  f.calls[2].done();
  await tick();
  assert.deepEqual(states(q), ['ready', 'failed', 'ready']);
  assert.equal(f.max(), 1);
  assert.deepEqual(f.calls.map((c) => c.item.url), ['https://a/1', 'https://a/2', 'https://a/3']);
});

test('pause moves on to the next file; resume puts it back in line', async () => {
  const f = fakeRun();
  const q = createQueue(f.run);
  const [a] = q.add([{ url: 'https://a/1' }, { url: 'https://a/2' }]);
  await tick();
  q.pause(a.id);
  await tick();
  assert.equal(f.calls[0].aborted, true);
  assert.deepEqual(states(q), ['paused', 'fetching']);
  q.resume(a.id);
  assert.deepEqual(states(q), ['waiting', 'fetching']);
  f.calls[1].done();
  await tick();
  assert.equal(f.calls[2].item.id, a.id);
  assert.equal(f.max(), 1);
});

test('cancel discards what arrived; remove only takes finished items', async () => {
  const f = fakeRun();
  const gone = [];
  const q = createQueue(f.run, { discard: (i) => gone.push(i.id) });
  const [a, b] = q.add([{ url: 'https://a/1' }, { url: 'https://a/2' }]);
  await tick();
  assert.equal(q.remove(a.id), false);
  q.cancel(a.id);
  await tick();
  assert.deepEqual(gone, [a.id]);
  assert.deepEqual(states(q), ['cancelled', 'fetching']);
  f.calls[1].done();
  await tick();
  assert.equal(q.remove(a.id), true);
  assert.equal(q.remove(b.id), false);
  q.cancel(b.id);
  assert.deepEqual(gone, [a.id, b.id]);
});

test('move reorders the waiting line', async () => {
  const f = fakeRun();
  const q = createQueue(f.run);
  q.pauseAll();
  const [, , c] = q.add([{ url: 'https://a/1' }, { url: 'https://a/2' }, { url: 'https://a/3' }]);
  q.move(c.id, -1);
  q.move(c.id, -1);
  assert.equal(q.move(c.id, -1), false);
  q.resumeAll();
  await tick();
  assert.equal(f.calls[0].item.url, 'https://a/3');
});

test('pause all stops after putting the current file back first in line', async () => {
  const f = fakeRun();
  const q = createQueue(f.run);
  q.add([{ url: 'https://a/1' }, { url: 'https://a/2' }]);
  await tick();
  q.pauseAll();
  await tick();
  assert.deepEqual(states(q), ['waiting', 'waiting']);
  assert.equal(f.calls.length, 1);
  q.resumeAll();
  await tick();
  assert.equal(f.calls[1].item.url, 'https://a/1');
});

test('the snapshot leaves out the partial file path and validator', () => {
  const q = createQueue(fakeRun().run);
  q.pauseAll();
  const [a] = q.add([{ url: 'https://a/1' }]);
  a.file = '/dev/shm/x';
  a.validator = '"v"';
  const s = q.snapshot()[0];
  assert.equal('file' in s, false);
  assert.equal('validator' in s, false);
});

test('restore brings back order, numbering and the paused flag', async () => {
  const f = fakeRun();
  const q = createQueue(f.run);
  q.restore([{ id: 4, url: 'https://a/4', state: 'ready', verdict: 'clean' }, { id: 9, url: 'https://a/9', state: 'waiting', got: 20 }], 3, false);
  await tick();
  assert.deepEqual(states(q), ['ready', 'fetching']);
  assert.equal(f.calls[0].item.got, 20);
  const [added] = q.add([{ url: 'https://a/new' }]);
  assert.equal(added.id, 10, 'new numbers never reuse an old file name');
  assert.equal(q.restore([], 0, false), false, 'restore only into an empty queue');
  const p = createQueue(fakeRun().run);
  p.restore([{ id: 1, url: 'https://a/1', state: 'waiting' }], 1, true);
  await tick();
  assert.deepEqual(states(p), ['waiting'], 'a queue paused before the restart stays paused');
  assert.equal(p.isStopped(), true);
});

test('a file that needs room waits for the user, then runs from disk', async () => {
  const f = fakeRun();
  const gone = [];
  const q = createQueue(f.run, { discard: (i) => gone.push(i.id) });
  const [a] = q.add([{ url: 'https://a/1' }]);
  await tick();
  assert.equal(a.stage, 'ram');
  f.calls[0].done({ state: 'room', reason: 'not enough room' });
  await tick();
  assert.deepEqual(states(q), ['room']);
  assert.equal(q.setStage(a.id, 'disk'), true);
  await tick();
  assert.equal(f.calls[1].item.stage, 'disk');
  assert.equal(q.setStage(a.id, 'disk'), false);
  f.calls[1].done({ state: 'room', reason: 'x' });
  await tick();
  assert.equal(q.remove(a.id), true);
  assert.deepEqual(gone, [a.id]);
});

test('records keep what a restart needs and drop what is live only', () => {
  const q = createQueue(fakeRun().run);
  q.pauseAll();
  const [a] = q.add([{ url: 'https://a/1' }]);
  Object.assign(a, { file: '/x', rate: 5, retrying: { at: 1 }, validator: '"v"' });
  const r = q.records()[0];
  assert.equal(r.validator, '"v"');
  for (const k of ['file', 'rate', 'retrying']) assert.equal(k in r, false, k);
  q.stopAll();
  assert.equal(q.isStopped(), true);
});

test('a page becomes a file on request, and picked files queue right after it', async () => {
  const f = fakeRun();
  const gone = [];
  const q = createQueue(f.run, { discard: (i) => gone.push(i.id) });
  const [p, later] = q.add([{ url: 'https://a/page' }, { url: 'https://a/later' }]);
  await tick();
  f.calls[0].done({ state: 'page', page: { files: [], others: 0, total: 0 } });
  await tick();
  q.pauseAll();
  const picked = q.addAfter(p.id, [{ url: 'https://a/x.zip' }, { url: 'https://a/y.zip' }]);
  assert.deepEqual(q.snapshot().map((i) => i.id), [p.id, picked[0].id, picked[1].id, later.id]);
  assert.equal(q.asFile(later.id), false);
  assert.equal(q.asFile(p.id), true);
  assert.equal(q.get(p.id).asFile, true);
  assert.equal(q.get(p.id).state, 'waiting');
  assert.deepEqual(gone, [p.id]);
});

test('removeAll takes every download off, in queue order', async () => {
  const gone = [];
  const q = createQueue(() => ({ promise: new Promise(() => {}), abort() {} }), { discard: (i) => gone.push(i.id) });
  q.stopAll();
  const added = q.add([1, 2, 3].map((n) => ({ url: `https://example.com/${n}`, host: 'example.com', name: `f${n}` })));
  assert.equal(q.removeAll(), 3);
  assert.equal(q.snapshot().length, 0);
  assert.deepEqual(gone, added.map((i) => i.id));
});
