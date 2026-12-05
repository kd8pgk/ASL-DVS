const test = require('node:test');
const assert = require('node:assert/strict');
const D = require('../src/frames');

test('frames are read together, a failing or slow frame is counted, and a failing main frame is reported', async () => {
  const frames = [{ id: 'm', main: true }, { id: 'a' }, { id: 'b' }, { id: 'c' }];
  const run = (f) => {
    if (f.id === 'b') return Promise.reject(new Error('gone'));
    if (f.id === 'c') return new Promise(() => {});
    return Promise.resolve({ items: [{ href: `https://x.test/${f.id}.pdf` }] });
  };
  const got = await D.collectFrames(frames, run, 50);
  assert.equal(got.items.length, 2);
  assert.equal(got.failed, 2);
  assert.equal(got.mainFailed, false);
  const bad = await D.collectFrames([{ id: 'm', main: true }], () => Promise.reject(new Error('x')), 50);
  assert.equal(bad.mainFailed, true);
  assert.equal(bad.failed, 0);
});
