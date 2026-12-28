const http = require('node:http');
const https = require('node:https');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { _electron } = require('playwright');

const root = path.join(__dirname, '..');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ncd-login-'));
const names = ['controller', 'talker', 'sysmon', 'nodemon', 'recorder', 'wifimon', 'h44', 'instmon', 'termon', 'piper', 'pibrary', 'lastheard'];
const SHARED = ['controller', 'talker', 'sysmon', 'nodemon', 'lastheard'];
const PLAIN = ['controller', 'h44', 'instmon', 'termon'];
const STOPPED = ['wifimon', 'piper', 'lastheard'];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitFor(fn, what, ms = 10000) {
  const end = Date.now() + ms;
  for (;;) {
    const v = await fn();
    if (v) return v;
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
    await sleep(100);
  }
}

function certificate(name) {
  const key = path.join(tmp, `${name}.key`);
  const crt = path.join(tmp, `${name}.crt`);
  execFileSync('openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '30', '-subj', `/CN=${name}`, '-keyout', key, '-out', crt], { stdio: 'ignore' });
  const cert = fs.readFileSync(crt);
  return { key: fs.readFileSync(key), cert, pin: crypto.createHash('sha256').update(new crypto.X509Certificate(cert).raw).digest('hex') };
}

function tool(n, state) {
  const jar = SHARED.includes(n) ? 'asl_dvs_session' : `${n}_session`;
  return (req, res) => {
    const secure = Boolean(req.socket.encrypted);
    const name = secure ? `__Host-${jar}` : jar;
    const has = (req.headers.cookie || '').split('; ').find((c) => c.startsWith(`${name}=`));
    const inside = Boolean(has) && state.tokens.has(has.slice(name.length + 1));
    const say = (code, body) => {
      res.statusCode = code;
      res.setHeader('content-type', 'application/json');
      res.end(JSON.stringify(body));
    };
    if (req.url === '/api/login') {
      let body = '';
      req.on('data', (d) => { body += d; });
      req.on('end', () => {
        if (req.method !== 'POST' || req.headers['x-requested-with'] !== 'XMLHttpRequest') {
          say(403, { ok: false });
          return;
        }
        const ok = JSON.parse(body).password === (n === 'pibrary' ? state.books : state.root);
        state.posts.push(`${n}:${ok ? 'ok' : 'no'}`);
        if (!ok) {
          say(401, { ok: false, message: 'Wrong password' });
          return;
        }
        const token = crypto.randomBytes(16).toString('hex');
        state.tokens.add(token);
        res.setHeader('set-cookie', `${name}=${token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=43200${secure ? '; Secure' : ''}`);
        say(200, { ok: true });
      });
      return;
    }
    if (req.url === '/api/logout') {
      state.tokens.clear();
      say(200, { ok: true });
      return;
    }
    if (req.url === '/api/whoami' && ['talker', 'nodemon', 'recorder'].includes(n)) {
      say(200, { ok: true, authed: inside });
      return;
    }
    if (req.url.startsWith('/api/')) {
      say(inside ? 200 : 401, { ok: inside });
      return;
    }
    state.loads[n] = (state.loads[n] || 0) + 1;
    res.setHeader('content-type', 'text/html');
    res.end(`<!doctype html><title>${n}</title><body><header>${n}</header><h1>${n} ${inside ? 'inside' : 'outside'}</h1></body>`);
  };
}

async function main() {
  const tls = certificate('stub');
  const other = certificate('stranger');
  const state = { root: 'root pass 1', books: 'other', tokens: new Set(), posts: [], loads: {} };
  const ports = {};
  const servers = {};
  for (const n of names) {
    const s = PLAIN.includes(n) ? http.createServer(tool(n, state)) : https.createServer(n === 'nodemon' ? other : tls, tool(n, state));
    await new Promise((r) => s.listen(0, '127.0.0.1', r));
    ports[n] = s.address().port;
    servers[n] = s;
    if (STOPPED.includes(n)) await new Promise((r) => s.close(r));
  }
  const data = path.join(tmp, 'data');
  fs.mkdirSync(data, { recursive: true });
  const schemes = Object.fromEntries(names.filter((n) => n !== 'controller').map((n) => [n, PLAIN.includes(n) ? 'http' : 'https']));
  fs.writeFileSync(path.join(data, 'nodes.json'), JSON.stringify({ version: 1, nodes: [{ id: 'n1', name: 'Shack', host: '127.0.0.1', ports, schemes, pins: [tls.pin] }] }));
  const secrets = path.join(data, 'logins.json');
  const open = async (keyring) => {
    fs.rmSync(path.join(data, 'layout.json'), { force: true });
    const app = await _electron.launch({
      executablePath: require('electron'),
      args: [root, '--no-sandbox'],
      env: { ...process.env, NODECONTROLLER_DATA: data, NODECONTROLLER_PROBE_MS: '400', NODECONTROLLER_LOAD_MS: '6000', NODECONTROLLER_TEST_HOME: tmp },
    });
    const win = await app.firstWindow();
    await win.waitForSelector('#pages .group');
    await app.evaluate(({ safeStorage }, k) => {
      const flip = (b) => Buffer.from(b.map((x) => x ^ 0x5a));
      const wait = () => new Promise((r) => { setTimeout(r, k.wait || 0); });
      safeStorage.isAsyncEncryptionAvailable = async () => { await wait(); return true; };
      safeStorage.encryptStringAsync = async (t) => Buffer.concat([Buffer.from(k.tag), flip(Buffer.from(t))]);
      safeStorage.decryptStringAsync = async (b) => { if (k.refuse) throw new Error('Error while decrypting'); return { result: flip(b.subarray(3)).toString(), shouldReEncrypt: false }; };
    }, keyring);
    const call = (name, ...args) => win.evaluate((a) => window.nc[a.name](...a.args), { name, args });
    const text = (part) => app.evaluate(({ BrowserWindow }, p) => {
      const v = BrowserWindow.getAllWindows()[0].contentView.children.find((c) => c.webContents && c.webContents.getURL().includes(p));
      return v ? v.webContents.executeJavaScript('document.querySelector("h1").textContent').catch(() => '') : '';
    }, `:${ports[part]}/`);
    const run = (part, code) => app.evaluate(({ BrowserWindow }, a) => BrowserWindow.getAllWindows()[0].contentView.children.find((c) => c.webContents && c.webContents.getURL().includes(a.p)).webContents.executeJavaScript(a.code), { p: `:${ports[part]}/`, code });
    const shows = (sel) => win.locator(sel).isVisible();
    const notice = async () => ((await shows('#notice')) ? win.textContent('#notice') : '');
    return { app, win, call, text, run, shows, notice };
  };

  let a = await open({ tag: 'v11' });
  assert.equal(await a.shows('#login'), false, 'no page open, no button');
  await a.call('openTab', 'n1', 'sysmon');
  await waitFor(() => a.shows('#login'), 'the Log in button on a page that needs it');
  await a.call('openTab', 'n1', 'h44');
  await waitFor(async () => (await a.text('h44')) === 'h44 outside', '44helper');
  await a.run('h44', "fetch('/api/x').then(() => 1)");
  await sleep(300);
  assert.equal(await a.shows('#login'), false, '44helper keeps its own log-in');
  await a.call('openTab', 'n1', 'controller');
  await waitFor(() => a.shows('#login'), 'the button on Node Controller');
  await a.call('openTab', 'n1', 'sysmon');
  await waitFor(() => a.shows('#login'), 'the button is back on SysMon');

  for (const [w, h] of [[900, 560], [1280, 800]]) {
    await a.app.evaluate(({ BrowserWindow }, s) => { const b = BrowserWindow.getAllWindows()[0]; b.unmaximize(); b.setContentSize(s[0], s[1]); }, [w, h]);
    await waitFor(async () => (await a.win.evaluate(() => window.innerWidth)) === w, `a window ${w} wide`);
    await a.win.click('#login');
    await a.win.waitForSelector('#dlg-login[open]');
    const out = await a.win.evaluate(() => {
      const head = document.getElementById('head');
      const d = document.getElementById('dlg-login').getBoundingClientRect();
      return { wide: head.scrollWidth > head.clientWidth, off: d.left < 8 || d.top < 8 || d.right > window.innerWidth - 8 || d.bottom > window.innerHeight - 8, focus: document.activeElement.id, keep: document.getElementById('l-keep').checked };
    });
    assert.deepEqual(out, { wide: false, off: false, focus: 'l-pw', keep: false }, `${w} by ${h}`);
    if (process.env.NODECONTROLLER_SHOTS) await a.win.screenshot({ path: path.join(process.env.NODECONTROLLER_SHOTS, `login-${w}.png`) });
    if (w === 900) await a.win.click('#l-cancel');
  }

  await a.win.fill('#l-pw', 'wrong');
  await a.win.check('#l-keep');
  await a.win.click('#l-go');
  await a.win.waitForSelector('#l-error:not([hidden])');
  assert.equal(await a.win.textContent('#l-error'), 'Shack did not take that password.');
  assert.deepEqual(state.posts, ['sysmon:no'], 'a wrong password is sent once');
  assert.equal(fs.existsSync(secrets) && /"pw"/.test(fs.readFileSync(secrets, 'utf8')), false);

  const seen = state.loads.h44;
  state.posts.length = 0;
  await a.win.fill('#l-pw', state.root);
  await a.win.click('#l-go');
  await a.win.waitForSelector('#dlg-login:not([open])', { state: 'attached' });
  assert.deepEqual(state.posts, ['sysmon:ok', 'recorder:ok', 'controller:ok', 'pibrary:no'], 'one page at a time, nothing twice');
  assert.match(await a.notice(), /^Logged in to Shack: 4 pages\. Pibrary did not take this password\. It may have its own\. Not sent to Node Monitor: open the page once and trust its certificate\. The password is kept in this computer's keyring\.$/);
  await waitFor(async () => (await a.text('sysmon')) === 'sysmon inside', 'SysMon opens logged in');
  assert.equal(await a.shows('#login'), false, 'the button is gone');
  await a.call('openTab', 'n1', 'controller');
  await waitFor(async () => (await a.text('controller')) === 'controller inside', 'Node Controller opens logged in');
  assert.equal(state.loads.h44, seen, 'a page that was not part of it is left alone');
  await a.call('openTab', 'n1', 'talker');
  await waitFor(async () => (await a.text('talker')) === 'talker inside', 'Node Talker is in through the shared log-in');
  await sleep(300);
  assert.equal(await a.shows('#login'), false);

  const kept = fs.readFileSync(secrets, 'utf8');
  assert.deepEqual(JSON.parse(kept).logins.n1.skip, ['pibrary']);
  assert.equal(JSON.parse(kept).keyring, true);
  if (process.platform !== 'win32') assert.equal(fs.statSync(secrets).mode & 0o777, 0o600);
  for (const f of fs.readdirSync(data).filter((x) => /\.(json|log)$/.test(x))) assert.equal(fs.readFileSync(path.join(data, f), 'latin1').includes(state.root), false, `${f} does not hold the password`);

  state.posts.length = 0;
  await a.run('talker', "fetch('/api/logout', { method: 'POST' }).then(() => 1)");
  await waitFor(() => a.shows('#login'), 'the button after a log out');
  await a.win.click('#login');
  const loads = state.loads.talker;
  await waitFor(async () => state.loads.talker > loads && (await a.text('talker')) === 'talker inside', 'one press logs in again');
  assert.equal(await a.shows('#dlg-login'), false);
  assert.deepEqual(state.posts, ['sysmon:ok', 'recorder:ok', 'controller:ok'], 'Pibrary is not tried with a password it refused');
  await a.app.close();

  state.tokens.clear();
  state.posts.length = 0;
  a = await open({ tag: 'v11', wait: 4000 });
  await a.call('openTab', 'n1', 'nodemon');
  await waitFor(async () => /keyring is locked/.test(await a.notice()), 'the message while the keyring waits');
  await waitFor(async () => (await a.notice()) === '', 'the message goes when the keyring answers');
  await a.call('openTab', 'n1', 'sysmon');
  await waitFor(() => a.shows('#login'), 'the button after a restart');
  await a.win.click('#login');
  await waitFor(async () => (await a.text('sysmon')) === 'sysmon inside', 'the saved password works after a restart');
  state.root = 'changed 2';
  state.tokens.clear();
  state.posts.length = 0;
  await a.call('reloadTab', 'n1:sysmon');
  await waitFor(() => a.shows('#login'), 'the button after the password changed');
  await a.win.click('#login');
  await a.win.waitForSelector('#dlg-login[open]', { timeout: 10000 });
  assert.match(await a.win.textContent('#l-error'), /no longer works/);
  assert.equal(await a.win.isChecked('#l-keep'), true);
  await a.win.click('#l-cancel');
  await a.win.click('#login');
  await a.win.waitForSelector('#dlg-login[open]');
  assert.deepEqual(state.posts, ['sysmon:no'], 'an old password is sent once and never again');
  await a.win.click('#l-cancel');

  await a.win.click('#pages .group button:text-is("Edit")');
  await a.win.waitForSelector('#f-login-row:not([hidden])');
  await a.win.click('#f-login-forget');
  await a.win.waitForSelector('#f-login-row', { state: 'hidden' });
  assert.deepEqual(JSON.parse(fs.readFileSync(secrets, 'utf8')).logins, {});
  await a.win.click('#f-cancel');
  await a.app.close();

  a = await open({ tag: 'v10' });
  await a.call('openTab', 'n1', 'sysmon');
  await waitFor(async () => /keyring was not unlocked/.test(await a.notice()), 'the message when a keyring that was there is not');
  await waitFor(() => a.shows('#login'), 'the button without a keyring');
  await a.win.click('#login');
  await a.win.waitForSelector('#dlg-login[open]');
  await a.win.fill('#l-pw', state.root);
  await a.win.check('#l-keep');
  await a.win.press('#l-pw', 'Enter');
  await a.win.waitForSelector('#dlg-login:not([open])', { state: 'attached' });
  assert.match(await a.notice(), /The password was not kept: this computer has no unlocked keyring/);
  assert.deepEqual(JSON.parse(fs.readFileSync(secrets, 'utf8')).logins, {}, 'nothing is kept without a keyring');
  await a.app.close();

  for (const n of names) if (!STOPPED.includes(n)) {
    servers[n].closeAllConnections();
    servers[n].close();
  }
  console.log('login test ok');
}

main().then(() => {
  fs.rmSync(tmp, { recursive: true, force: true });
  process.exit(0);
}, (err) => {
  console.error(err);
  process.exit(1);
});
