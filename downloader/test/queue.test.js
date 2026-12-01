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
