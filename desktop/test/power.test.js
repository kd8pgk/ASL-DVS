const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const PW = require('../src/power');
const { fakeBus } = require('./fakebus');

const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ncd-power-'));

test('choices: Linux gets the four, every other system only Close', () => {
  assert.deepEqual(PW.choices('linux'), ['quit', 'logout', 'reboot', 'poweroff']);
  assert.deepEqual(PW.choices('win32'), ['quit']);
  assert.deepEqual(PW.choices('darwin'), ['quit']);
});

test('the three system actions are fixed logind calls', () => {
  assert.deepEqual(Object.keys(PW.ACTIONS).sort(), ['logout', 'poweroff', 'reboot']);
  assert.equal(PW.ACTIONS.poweroff.member, 'PowerOff');
  assert.deepEqual(PW.ACTIONS.poweroff.args, [true]);
  assert.equal(PW.ACTIONS.reboot.member, 'Reboot');
  assert.equal(PW.ACTIONS.logout.path, '/org/freedesktop/login1/session/auto');
  assert.equal(PW.ACTIONS.logout.member, 'Terminate');
  assert.equal(PW.SYSTEM_BUS, '/run/dbus/system_bus_socket');
});

test('a call encodes as the D-Bus spec lays it out', () => {
  const b = PW.encodeCall({ serial: 7, path: '/a', iface: 'x.y', member: 'M', dest: 'x.z', sig: 'b', args: [true] });
  assert.deepEqual([...b.subarray(0, 4)], [0x6c, 1, 0, 1]);
  assert.equal(b.readUInt32LE(4), 4);
  assert.equal(b.readUInt32LE(8), 7);
  assert.equal(b.length % 8, 4);
  assert.equal(b.readUInt32LE(b.length - 4), 1);
  const m = PW.decodeMessage(b);
  assert.equal(m.type, 1);
  assert.equal(m.serial, 7);
  assert.equal(m.member, 'M');
  assert.equal(m.path, '/a');
  assert.equal(m.iface, 'x.y');
  assert.equal(m.sig, 'b');
  assert.equal(m.total, b.length);
  assert.equal(PW.decodeMessage(b.subarray(0, b.length - 1)), null);
  assert.throws(() => PW.encodeCall({ serial: 1, path: '/a', member: 'M', sig: 'b', args: [] }));
});

test('an unknown action is refused without touching the bus', async () => {
  assert.deepEqual(await PW.callLogin1('quit', { socketPath: path.join(dir, 'none') }), { error: 'Not allowed.' });
  assert.deepEqual(await PW.callLogin1('__proto__', { socketPath: path.join(dir, 'none') }), { error: 'Not allowed.' });
});

test('only Linux asks the system', async () => {
  for (const platform of ['win32', 'darwin']) {
    assert.deepEqual(await PW.callLogin1('poweroff', { platform, socketPath: path.join(dir, 'none') }), { error: 'Not on this system.' });
  }
});

const linux = process.platform === 'linux';

test('no bus gives a plain error', async () => {
  if (!linux) {
    assert.deepEqual(await PW.callLogin1('poweroff', { socketPath: path.join(dir, 'none') }), { error: 'Not on this system.' });
    return;
  }
  const r = await PW.callLogin1('poweroff', { socketPath: path.join(dir, 'none') });
  assert.match(r.error, /could not be reached \(ENOENT\)/);
});

test('accepted, refused and silent calls', async () => {
  if (!linux) {
    assert.deepEqual(await PW.callLogin1('reboot', {}), { error: 'Not on this system.' });
    return;
  }
  const sock = path.join(dir, 'bus.sock');
  const bus = fakeBus(sock);
  await bus.listen();
  try {
    bus.answers.push({});
    assert.deepEqual(await PW.callLogin1('poweroff', { socketPath: sock, uid: 1000 }), { ok: true });
    assert.deepEqual(bus.calls.pop(), { path: '/org/freedesktop/login1', iface: 'org.freedesktop.login1.Manager', member: 'PowerOff', sig: 'b', arg: 1 });
    bus.answers.push({ error: 'org.freedesktop.DBus.Error.InteractiveAuthorizationRequired', text: 'Interactive authentication required.\n\u0007' });
    assert.deepEqual(await PW.callLogin1('reboot', { socketPath: sock }), { error: 'Interactive authentication required.', name: 'org.freedesktop.DBus.Error.InteractiveAuthorizationRequired' });
    assert.equal(bus.calls.pop().member, 'Reboot');
    bus.answers.push({});
    assert.deepEqual(await PW.callLogin1('logout', { socketPath: sock }), { ok: true });
    assert.deepEqual(bus.calls.pop(), { path: '/org/freedesktop/login1/session/auto', iface: 'org.freedesktop.login1.Session', member: 'Terminate', sig: '', arg: undefined });
    bus.answers.push({ silent: true });
    assert.match((await PW.callLogin1('poweroff', { socketPath: sock, timeoutMs: 200 })).error, /did not answer in time/);
  } finally {
    await bus.close();
  }
});
