const test = require('node:test');
const assert = require('node:assert/strict');
const LG = require('../src/logins');
const { normalizeNode, homeTarget, awayTarget } = require('../src/node');

const PIN = 'a'.repeat(64);
const IDS = LG.LOGIN_PAGES;

function world({ node: raw = {}, tools = {}, saved = null, seal = 'real', down = [], pick } = {}) {
  const node = normalizeNode({ id: 'n1', name: 'Shack', host: 'pi.local', pins: [PIN], schemes: Object.fromEntries(IDS.filter((i) => i !== 'controller').map((i) => [i, 'https'])), ...raw }).node;
  const w = { nodes: [node], asked: [], sent: [], states: [], logs: [], jar: new Map(), vault: new Map(saved ? [['n1', saved]] : []), flushed: 0 };
  const jar = {
    get: async () => [...w.jar].map(([name, value]) => ({ name, value })),
    set: async (c) => { w.jar.set(c.name, c.value); w.lastSet = c; },
    remove: async (u, name) => { w.jar.delete(name); },
    flushStore: async () => { w.flushed += 1; },
  };
  const ask = async (n, target, where, { cookie = '', body = null } = {}) => {
    const id = IDS.find((i) => n.ports[i] === target.port) || 'talker';
    const t = { pw: 'root', in: false, shared: ['sysmon', 'nodemon', 'talker', 'lastheard'].includes(id), ...tools[id] };
    w.asked.push(`${id} ${where}`);
    if (t.fail) throw Object.assign(new Error('x'), { code: t.fail });
    if (where !== '/api/login') {
      if (t.odd) return { status: 200, data: null, cookies: [] };
      const inside = t.in || cookie.includes(t.shared ? 'shared=1' : `${id}=1`);
      return id === 'controller' || id === 'sysmon' || id === 'pibrary' ? { status: inside ? 200 : 401, data: { ok: inside }, cookies: [] } : { status: 200, data: { ok: true, [id === 'talker' ? 'authed' : 'auth']: inside }, cookies: [] };
    }
    w.sent.push(id);
    assert.equal(where, '/api/login');
    if (t.busy) return { status: 429, data: {}, cookies: [] };
    if (body.password !== t.pw) return { status: 401, data: {}, cookies: [] };
    return { status: 200, data: { ok: true }, cookies: [`${t.shared ? 'shared' : id}=1; Path=/; HttpOnly; SameSite=Strict; Max-Age=100${target.https ? '; Secure' : ''}`] };
  };
  w.keyringState = seal;
  const keyring = {
    seal: async (t) => { if (w.keyringState !== 'real') throw Object.assign(new Error('x'), { code: w.keyringState }); return `sealed-${t}`; },
    unseal: async (t) => { if (w.keyringState !== 'real') throw Object.assign(new Error('x'), { code: w.keyringState }); return t.slice(7); },
    state: () => 'unknown',
  };
  const vault = { get: (id) => w.vault.get(id) || null, put: (id, e) => w.vault.set(id, { old: false, ...e }), remove: (id) => w.vault.delete(id) };
  w.lg = LG.createLogins({ getNodes: () => w.nodes, pick: pick || (async (n, p) => homeTarget(n, p)), ask, cookiesOf: () => jar, isDown: (k) => down.includes(k.slice(3)), keyring, vault, log: (t) => w.logs.push(t), onState: (n, id, out) => w.states.push([id, out]), storeMs: 200 });
  w.type = (password, remember = false) => w.lg.start({ nodeId: 'n1', password, remember });
  w.press = () => w.lg.start({ nodeId: 'n1' });
  return w;
}

const entry = (pw = 'root', more = {}) => ({ pw: `sealed-${pw}`, skip: [], old: false, ...more });

test('one typed password logs in everywhere, and a page that is in through a shared cookie is not sent it again', async () => {
  const w = world();
  const r = await w.type('root');
  assert.deepEqual(w.sent, ['sysmon', 'recorder', 'wifimon', 'piper', 'controller', 'pibrary'], 'https pages first, Pibrary last');
  assert.deepEqual([r.ok, r.text, w.vault.size, w.flushed], [true, 'Logged in to Shack: 9 pages.', 0, 1]);
  assert.deepEqual(w.states.map(([id, out]) => [id, out]).sort(), IDS.map((id) => [id, false]).sort());
  assert.deepEqual(w.asked.filter((x) => x.startsWith('piper')), ['piper /api/status', 'piper /api/login']);
});

test('a wrong password is tried once and nowhere else', async () => {
  const w = world();
  const r = await w.type('nope', true);
  assert.deepEqual([w.sent, r.ask, r.text, w.vault.size], [['sysmon'], true, 'Shack did not take that password.', 0]);
});

test('Remember keeps the password only after the node took it, and only in the keyring', async () => {
  const w = world();
  const r = await w.type('root', true);
  assert.deepEqual([r.kept, w.vault.get('n1').pw], ['kept', 'sealed-root']);
  assert.match(r.text, /kept in this computer's keyring/);
  for (const state of ['none', 'waiting']) {
    const x = world({ seal: state });
    const got = await x.type('root', true);
    assert.deepEqual([got.ok, got.bad, got.kept, x.vault.size], [true, true, state, 0]);
    assert.match(got.text, /^Logged in to Shack: 9 pages\. The password was not kept/);
  }
  assert.doesNotMatch(w.logs.join('\n'), /root/);
});

test('with every page already open, a typed password is still checked before it is kept', async () => {
  const all = Object.fromEntries(IDS.map((i) => [i, { in: true }]));
  const w = world({ tools: all });
  assert.equal((await w.type('nope', true)).ask, true);
  assert.equal(w.vault.size, 0);
  await w.type('root', true);
  assert.deepEqual([w.sent, w.vault.size], [['sysmon', 'sysmon'], 1]);
});

test('one press uses the saved password, and sends nothing where you are already in', async () => {
  const w = world({ saved: entry() });
  assert.equal((await w.press()).text, 'Logged in to Shack: 9 pages.');
  w.sent.length = 0;
  assert.deepEqual([(await w.press()).text, w.sent], ['You are already logged in to Shack.', []]);
});

test('without a saved password the press asks for one', async () => {
  const w = world();
  assert.deepEqual([await w.press(), w.asked], [{ ask: true, text: '' }, []]);
});

test('a saved password that no longer works is tried once and never again', async () => {
  const w = world({ saved: entry('old') });
  const r = await w.press();
  assert.deepEqual([r.ask, w.sent, w.vault.get('n1').old], [true, ['sysmon'], true]);
  assert.match((await w.press()).text, /no longer works/);
  assert.deepEqual(w.sent, ['sysmon']);
  await w.type('root', true);
  assert.deepEqual(w.vault.get('n1'), { pw: 'sealed-root', skip: [], old: false });
});

test('leaving Remember unticked forgets an old saved password', async () => {
  const w = world({ saved: entry('old', { old: true }) });
  await w.type('root');
  assert.equal(w.vault.size, 0);
});

test('a page with a password of its own is named once and then left alone', async () => {
  const w = world({ tools: { pibrary: { pw: 'books' } } });
  const r = await w.type('root', true);
  assert.match(r.text, /Pibrary did not take this password/);
  assert.deepEqual(w.vault.get('n1').skip, ['pibrary']);
  w.jar.clear();
  w.sent.length = 0;
  assert.equal((await w.press()).text, 'Logged in to Shack: 8 pages.');
  assert.equal(w.sent.includes('pibrary'), false);
  assert.equal((await w.press()).text, 'You are already logged in to Shack. Not sent to Pibrary, which did not take this password before: log in on the page itself.');
  const two = world({ tools: { pibrary: { pw: 'a' }, wifimon: { pw: 'b' } } });
  assert.match((await two.type('root')).text, /WifiMon and Pibrary did not take this password\. They may have their own\./);
});

test('a page on plain http gets the password only after the node showed its trusted certificate', async () => {
  const quiet = Object.fromEntries(IDS.filter((i) => i !== 'controller').map((i) => [i, { fail: 'net' }]));
  const w = world({ tools: quiet, saved: entry() });
  const r = await w.press();
  assert.deepEqual([w.sent, r.bad], [[], true]);
  assert.match(r.text, /^Not sent to Node Controller: it has no https/);
  const free = world({ tools: quiet, saved: entry(), node: { pins: [] } });
  assert.match((await free.press()).text, /^Logged in to Shack: Node Controller\. No answer from /, 'a node without any trusted certificate works as before');
  const bad = world({ tools: Object.fromEntries(IDS.filter((i) => i !== 'controller').map((i) => [i, { fail: 'cert' }])), saved: entry() });
  const b = await bad.press();
  assert.deepEqual(bad.sent, []);
  assert.match(b.text, /open each page once and trust its certificate\./);
});

test('the internet address of Node Talker is used only over https', async () => {
  const pick = async (n, p) => awayTarget(n, p) || homeTarget(n, p);
  const down = IDS.filter((i) => i !== 'talker');
  const w = world({ node: { awayHost: 'http://node.example.com' }, down, pick, saved: entry() });
  await w.press();
  assert.deepEqual(w.asked, []);
  const s = world({ node: { awayHost: 'https://node.example.com' }, down, pick, saved: entry() });
  assert.equal((await s.press()).ok, true);
});

test('stopped pages are not asked, odd answers get no password, and too many tries are told', async () => {
  const w = world({ down: ['sysmon'], tools: { nodemon: { odd: true }, talker: { busy: true }, lastheard: { fail: 'net' } } });
  const r = await w.type('root');
  assert.equal(w.asked.some((a) => a.startsWith('sysmon')), false);
  assert.equal(w.sent.includes('nodemon'), false);
  assert.match(r.text, /Node Talker refused after too many wrong passwords.*No answer from Node Monitor and Last Heard\./);
});

test('a keyring that holds back the cookies stops the log-in before anything is sent', async () => {
  const w = world({ saved: entry() });
  w.lg = LG.createLogins({ getNodes: () => w.nodes, pick: async (n, p) => homeTarget(n, p), ask: async () => assert.fail('asked'), cookiesOf: () => ({ get: () => new Promise(() => {}) }), isDown: () => false, keyring: { unseal: async () => 'root', state: () => 'real' }, vault: { get: () => entry(), put() {}, remove() {} }, log: () => {}, onState: () => {}, storeMs: 20 });
  assert.match((await w.lg.start({ nodeId: 'n1' })).text, /keyring is still locked, so nothing was sent/);
});

test('a keyring that does not give the password asks for it, and keeps what is saved', async () => {
  for (const [state, re] of [['locked', /restart the app/], ['waiting', /still locked/], ['none', /cannot be read/]]) {
    const w = world({ saved: entry(), seal: state });
    const r = await w.press();
    assert.deepEqual([r.ask, w.vault.size, w.asked.length], [true, 1, 0]);
    assert.match(r.text, re);
  }
});

test('a changed address forgets the password, unless a trusted certificate still names the node', () => {
  const go = (pins, change) => {
    const w = world({ saved: entry(), node: { pins } });
    const before = w.nodes;
    w.nodes = [{ ...before[0], ...change }];
    return [w.lg.moved(before), w.vault.size];
  };
  assert.deepEqual(go([], { host: 'other.local' }), [['Shack'], 0]);
  assert.deepEqual(go([], { name: 'New' }), [[], 1]);
  assert.deepEqual(go([PIN], { host: 'other.local' }), [[], 1]);
});

test('two presses at once, a gone node and an empty password do nothing', async () => {
  const w = world({ saved: entry() });
  const [a, b] = await Promise.all([w.press(), w.press()]);
  assert.deepEqual([a.ok, b.text], [true, 'Still logging in.']);
  assert.equal((await w.lg.start({ nodeId: 'zz' })).text, 'That node is gone.');
  for (const pw of ['', 'x'.repeat(513)]) assert.equal((await w.type(pw)).ask, true);
});

test('what the pages answer tells whether you are logged in', () => {
  for (const [answer, want] of [[{ status: 401, data: null }, 'out'], [{ status: 200, data: { authed: false } }, 'out'], [{ status: 200, data: { auth: true } }, 'in'], [{ status: 200, data: { ok: true } }, 'in'], [{ status: 200, data: null }, 'unknown'], [{ status: 404, data: {} }, 'unknown']]) assert.equal(LG.stateOf(answer), want);
  const out = (url, method, statusCode) => LG.outFrom({ url: `https://pi.local:9999${url}`, method, statusCode });
  assert.deepEqual([out('/api/x', 'GET', 401), out('/api/login', 'POST', 200), out('/api/login', 'POST', 401), out('/api/logout', 'POST', 200), out('/api/x', 'GET', 200), out('/', 'GET', 401), LG.outFrom({ url: 'junk' })], [true, false, null, true, null, null, null]);
});

test('a login cookie is read as the browser would, and a strange one is left out', () => {
  const now = 1e12;
  assert.deepEqual(LG.parseCookie('__Host-sid=tok-1; Path=/; HttpOnly; SameSite=Strict; Max-Age=100; Secure', now), { cookie: { name: '__Host-sid', value: 'tok-1', path: '/', secure: true, httpOnly: true, sameSite: 'strict', expirationDate: 1e9 + 100 }, gone: false });
  assert.equal(LG.parseCookie('sid=; Path=/; Max-Age=0', now).gone, true);
  assert.equal(LG.parseCookie('sid=x', now).cookie.expirationDate, undefined);
  for (const bad of ['', 'novalue', '=x', 'a b=c', 'sid=a\nb', 'sid="x y"']) assert.equal(LG.parseCookie(bad, now), null, JSON.stringify(bad));
});
