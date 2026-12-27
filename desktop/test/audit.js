const http = require('node:http');
const https = require('node:https');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { _electron } = require('playwright');

const root = path.join(__dirname, '..');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ncd-audit-'));
const names = ['controller', 'talker', 'sysmon', 'nodemon', 'recorder', 'wifimon', 'h44', 'instmon', 'termon', 'piper', 'pibrary', 'lastheard'];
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
  return { key: fs.readFileSync(key), cert: fs.readFileSync(crt) };
}

async function main() {
  const ports = {};
  const servers = {};
  const hits = {};
  const handler = (n) => (req, res) => {
    if (req.url === '/') hits[n] += 1;
    if (req.url.startsWith('/api/')) {
      res.setHeader('content-type', 'application/pdf');
      res.end('%PDF-1.4 stub');
      return;
    }
    res.setHeader('content-type', 'text/html');
    res.end(`<!doctype html><title>${n}${req.url === '/' ? '' : req.url}</title><body><header>${n}</header><h1>${n}</h1></body>`);
  };
  const start = async (n, tls) => {
    const s = tls ? https.createServer(tls, handler(n)) : http.createServer(handler(n));
    await new Promise((r) => s.listen(ports[n] || 0, '127.0.0.1', r));
    ports[n] = s.address().port;
    servers[n] = s;
  };
  const stop = (n) => new Promise((r) => {
    servers[n].closeAllConnections();
    servers[n].close(r);
  });
  for (const n of names) {
    hits[n] = 0;
    await start(n);
  }
  const data = path.join(tmp, 'data');
  const nodesFile = path.join(data, 'nodes.json');
  fs.mkdirSync(data, { recursive: true });
  const row = { id: 'n1', name: 'Stub', host: '127.0.0.1', ports };
  fs.writeFileSync(nodesFile, JSON.stringify({ version: 1, nodes: [row] }));
  const launch = () => _electron.launch({
    executablePath: require('electron'),
    args: [root, '--no-sandbox'],
    env: { ...process.env, NODECONTROLLER_DATA: data, NODECONTROLLER_PROBE_MS: '400', NODECONTROLLER_LOAD_MS: '4000', NODECONTROLLER_TEST_HOME: tmp },
  });
  let app = await launch();
  let win = await app.firstWindow();
  await win.waitForSelector('#pages .group');
  const saved = () => JSON.parse(fs.readFileSync(nodesFile, 'utf8')).nodes;
  const call = (name, ...args) => win.evaluate((a) => window.nc[a.name](...a.args), { name, args });
  const layout = () => call('getLayout');
  const statusOf = async (pageId) => ((await layout()).tabs.find((t) => t.pageId === pageId) || {}).status;
  const errorNow = async () => ((await layout()).panes[0] || {}).error;
  const urls = () => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].contentView.children.filter((v) => v.webContents).map((v) => v.webContents.getURL()));
  const inView = (part, code) => app.evaluate(({ BrowserWindow }, a) => {
    const v = BrowserWindow.getAllWindows()[0].contentView.children.find((c) => c.webContents && c.webContents.getURL().includes(a.part));
    v.webContents.executeJavaScript(a.code, true).catch(() => {});
  }, { part: `:${ports[part]}/`, code });
  const notice = () => win.evaluate(() => (document.getElementById('notice').hidden ? '' : document.getElementById('notice').textContent));
  const ready = (pageId) => waitFor(async () => (await statusOf(pageId)) === 'ok', `${pageId} on screen`);
  const press = (keyCode, held = []) => app.evaluate(({ BrowserWindow }, a) => {
    const wc = BrowserWindow.getAllWindows()[0].webContents;
    wc.focus();
    wc.sendInputEvent({ type: 'keyDown', keyCode: a.k, modifiers: ['control', ...a.held] });
    wc.sendInputEvent({ type: 'keyUp', keyCode: a.k, modifiers: ['control'] });
  }, { k: keyCode, held });

  for (const host of ['999.1.1.1', '127.1', '1.2.3', 'a..b', '::::']) assert.match((await call('saveNode', { name: 'h', host, ports })).error, /valid host/, host);
  const odd = await call('saveNode', { name: 'odd', host: '127.000.000.001', ports });
  assert.equal(odd.node.host, '127.0.0.1');
  await call('openTab', odd.node.id, 'nodemon');
  await ready('nodemon');
  await call('removeNode', odd.node.id);

  await call('openTab', 'n1', 'talker');
  await ready('talker');
  await call('openTab', 'n1', 'sysmon');
  await ready('sysmon');
  await stop('sysmon');
  await start('sysmon', certificate('first'));
  for (let i = 0; i < 2; i += 1) {
    await call('reloadTab', 'n1:sysmon');
    await waitFor(async () => (await statusOf('sysmon')) === 'failed', 'the tool that moved to https fails first');
  }
  const refusal = await waitFor(async () => {
    const e = await errorNow();
    return e && e.cert ? e : null;
  }, 'a tool that moved from http to https is asked about, without restarting the app');
  assert.equal(saved()[0].schemes.sysmon, 'https', 'a certificate question does not undo the scheme');
  const talkerHits = hits.talker;
  assert.equal((await call('trustCert', 'n1', refusal.cert.raw)).error, undefined);
  await ready('sysmon');
  await sleep(500);
  assert.equal(hits.talker, talkerHits, 'trusting one tool leaves the other pages alone');
  assert.equal(await statusOf('talker'), 'ok');

  await call('saveNode', { ...saved()[0], pins: [] });
  await waitFor(async () => {
    const e = await errorNow();
    return Boolean(e && e.cert);
  }, 'Forget all is asked about at once');
  await stop('sysmon');
  await call('reloadTab', 'n1:sysmon');
  await waitFor(async () => {
    const e = await errorNow();
    return Boolean(e && e.code === -102 && !e.cert);
  }, 'a stopped tool is not shown as a certificate problem');
  await waitFor(async () => (await layout()).down.includes('n1:sysmon'), 'the tool is seen as stopped');
  await start('sysmon');
  await call('saveNode', { ...saved()[0], schemes: {} });
  await ready('sysmon');

  await stop('nodemon');
  await waitFor(async () => (await layout()).down.includes('n1:nodemon'), 'Node Monitor is seen as stopped');
  await call('openTab', 'n1', 'nodemon');
  await waitFor(async () => (await statusOf('nodemon')) === 'failed', 'a stopped tool fails');
  await start('nodemon');
  await ready('nodemon');

  const moved = path.join(tmp, 'moved.json');
  fs.writeFileSync(moved, JSON.stringify({ nodes: [{ ...row, ports: { ...ports, talker: ports.wifimon, nodemon: ports.recorder } }] }));
  await app.evaluate(({ dialog }, f) => {
    dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [f] });
  }, moved);
  await win.click('#import');
  await waitFor(async () => (await urls()).sort().join(' ') === [ports.sysmon, ports.wifimon, ports.recorder].map((p) => `http://127.0.0.1:${p}/`).sort().join(' '), 'an import reaches the open pages, the talker in the background too');
  await call('saveNode', row);

  await call('openTab', 'n1', 'instmon');
  await ready('instmon');
  await inView('instmon', "window.open('/suitelog', '_blank'); 0");
  await waitFor(async () => (await urls()).some((u) => u.endsWith('/suitelog')), 'a link to a page of the same tool opens in place');
  assert.match(await notice(), /Press Reload to go back/);
  await call('reloadTab', 'n1:instmon');
  await waitFor(async () => (await urls()).includes(`http://127.0.0.1:${ports.instmon}/`), 'Reload goes back to the tool');
  const file = path.join(tmp, 'manual.pdf');
  await app.evaluate(({ BrowserWindow }, a) => {
    const v = BrowserWindow.getAllWindows()[0].contentView.children.find((c) => c.webContents && c.webContents.getURL().includes(a.part));
    v.webContents.session.once('will-download', (ev, item) => item.setSavePath(a.file));
  }, { part: `:${ports.instmon}/`, file });
  await inView('instmon', "window.open('/api/docs/file?name=manual.pdf', '_blank'); 0");
  await waitFor(() => fs.existsSync(file) && fs.readFileSync(file, 'utf8') === '%PDF-1.4 stub', 'a file of the same tool downloads');
  await inView('instmon', "(() => { const b = document.createElement('button'); b.onclick = () => { prompt('Name:'); }; document.body.append(b); b.click(); })()");
  await waitFor(async () => /asks for text in a way this app cannot show/.test(await notice()), 'a page that needs a text box says so');
  await call('openTab', 'n1', 'recorder');
  await ready('recorder');
  await inView('recorder', `window.open('http://127.0.0.1:${ports.lastheard}/heard#nc-name=TGIF', 'nt_lh'); 0`);
  await waitFor(async () => (await layout()).tabs.some((t) => t.kind === 'lh' && t.status === 'ok'), 'Last Heard from Node Recorder opens as a tile');
  await call('closeTab', (await layout()).tabs.find((t) => t.kind === 'lh').key);

  const before = (await layout()).tabs.length;
  await press('W', ['isAutoRepeat']);
  await sleep(500);
  assert.equal((await layout()).tabs.length, before, 'holding Ctrl+W does not close one page after another');
  await win.click('#add');
  await press('W');
  await sleep(500);
  assert.equal((await layout()).tabs.length, before, 'Ctrl+W in a dialog closes no page');
  await win.fill('#f-name', 'Twice');
  await win.fill('#f-host', '10.1.1.1');
  await win.fill('#f-away', 'https://[2001:db8::5]:8443');
  await win.evaluate(() => {
    document.getElementById('form').requestSubmit();
    document.getElementById('form').requestSubmit();
  });
  await win.waitForFunction(() => !document.getElementById('dlg').open);
  assert.deepEqual(saved().map((n) => n.name), ['Stub', 'Twice'], 'a double Save adds one node');
  await win.locator('.group .head .btn').nth(1).click();
  assert.equal(await win.inputValue('#f-away'), 'https://[2001:db8::5]:8443');
  await win.click('#f-save');
  await win.waitForFunction(() => !document.getElementById('dlg').open);
  assert.deepEqual([saved()[1].awayHost, saved()[1].awayPort], ['2001:db8::5', 8443], 'Edit and Save keeps an IPv6 away address');

  await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].setSize(900, 560));
  await win.locator('.group .head .btn').nth(1).click();
  await win.click('#f-delete');
  const seen = await win.evaluate(() => {
    const box = document.getElementById('dlg').getBoundingClientRect();
    return ['f-error', 'f-delete', 'f-save'].every((id) => {
      const r = document.getElementById(id).getBoundingClientRect();
      return r.height > 0 && r.top >= box.top && r.bottom <= box.bottom && box.top >= 8 && box.bottom <= innerHeight - 8;
    });
  });
  assert.equal(seen, true, 'the question about a delete is in view at the smallest window');
  await win.evaluate(() => document.getElementById('dlg').close());
  await call('dropTab', { nodeId: 'n1', pageId: 'sysmon', slot: 'left' });
  await call('dropTab', { nodeId: 'n1', pageId: 'nodemon', slot: 'right' });
  await win.waitForSelector('.zoom-pct');
  assert.equal(await win.locator('.zoom-pct.set').count(), 0);
  const size = await win.locator('.zoom-pct').first().textContent();
  await win.locator('.zoom-pct').first().click();
  await win.waitForSelector('.zoom-pct.set');
  assert.equal(await win.locator('.zoom-pct.set').first().textContent(), size, 'the size button keeps the size it shows');

  await win.evaluate(() => {
    document.querySelector('#pages .entry[draggable="true"]').dispatchEvent(new DragEvent('dragstart', { bubbles: true, dataTransfer: new DataTransfer() }));
  });
  await win.waitForSelector('.zone');
  await win.mouse.click(500, 20);
  await waitFor(async () => (await win.locator('.zone').count()) === 0, 'a click ends a drag whose end was lost');

  fs.mkdirSync(`${nodesFile}.tmp`);
  await win.click('#add');
  await win.fill('#f-name', 'Unsaved');
  await win.fill('#f-host', '10.1.1.2');
  await win.click('#f-save');
  await win.waitForFunction(() => !document.getElementById('dlg').open);
  assert.match(await notice(), /could not be saved/);
  assert.equal(saved().length, 2);
  fs.rmdirSync(`${nodesFile}.tmp`);
  await app.close();

  fs.writeFileSync(nodesFile, '{"nodes":[{"id":"n1","name":"St');
  app = await launch();
  win = await app.firstWindow();
  await waitFor(async () => /could not be read/.test(await notice()), 'a damaged node list is said out loud');
  await call('saveNode', { name: 'New', host: '10.1.1.3' });
  assert.equal(fs.readFileSync(`${nodesFile}.damaged`, 'utf8'), '{"nodes":[{"id":"n1","name":"St', 'the damaged file is kept');
  assert.deepEqual(saved().map((n) => n.name), ['New']);
  await app.close();

  for (const n of names) await stop(n);
  fs.rmSync(tmp, { recursive: true, force: true });
  console.log('audit ok');
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
