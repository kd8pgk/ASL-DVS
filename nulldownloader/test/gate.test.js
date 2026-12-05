const test = require('node:test');
const assert = require('node:assert/strict');
const G = require('../src/gate');

test('a gate is off until turned on, and turns itself off after one use', () => {
  let t = 1000;
  const g = G.createGate(() => t);
  assert.equal(g.armed(), false);
  assert.equal(g.use(), false);
  assert.equal(g.toggle(), true);
  assert.equal(g.armed(), true);
  assert.equal(g.use(), true);
  assert.equal(g.armed(), false);
  assert.equal(g.use(), false);
});

test('a gate expires after a minute and toggles off when tapped again', () => {
  let t = 1000;
  const g = G.createGate(() => t);
  g.arm();
  t += G.LIMIT_MS;
  assert.equal(g.armed(), true);
  t += 1;
  assert.equal(g.armed(), false);
  assert.equal(g.toggle(), true);
  assert.equal(g.toggle(), false);
  assert.equal(g.armed(), false);
});
