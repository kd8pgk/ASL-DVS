const path = require('node:path');
const fs = require('node:fs');
const os = require('node:os');
const { app, BrowserWindow, WebContentsView, Menu, dialog, net, safeStorage, session, shell, screen, powerMonitor } = require('electron');
const { PAGES, SCHEME_FLIP_CODES, certError, flipDecision, otherScheme, originOf, sameOrigin, homeTarget, lanTarget, awayTarget, matchPage } = require('./node');
const { createRouter } = require('./route');
const { createMonitor } = require('./status');
const { createSessionMarker } = require('./session');
const { createLog } = require('./diag');
const LN = require('./launcher');
const WL = require('./winlauncher');
const { certDecision, formatFingerprint, refusedKey, refusedKeyOfUrl } = require('./pin');
const { createStore } = require('./store');
const L = require('./layout');
const P = require('./policy');
const PR = require('./presets');
const { buildPayload, labelOf } = require('./payload');
const { createSessions } = require('./sessions');
const { registerIpc } = require('./ipc');
const PW = require('./power');
const TB = require('./titlebar');
const H = require('./health');
const UP = require('./updater');
const LG = require('./logins');
const KR = require('./keyring');

const S = { ls: null, nodes: [], splits: [], win: null, overlay: false, shellHung: false, notice: '', noticeBad: true };

const FLIP_WINDOW_MS = 30000;
const LOAD_MS = !app.isPackaged && Number(process.env.NODECONTROLLER_LOAD_MS) >= 500 ? Number(process.env.NODECONTROLLER_LOAD_MS) : 45000;
const ASK_MS = 1500;

app.setName('Node Controller');

if (app.isPackaged) {
  const bad = P.unsafeSwitches(process.argv.slice(1));
  if (bad.length) {
    process.stderr.write(`Refused: --${bad.join(', --')} is not allowed in this build.\n`);
    app.exit(2);
  }
}

app.commandLine.appendSwitch('disable-features', P.DISABLED_FEATURES.join(','));
for (const sw of P.SWITCHES) app.commandLine.appendSwitch(sw);
const shmAtStart = H.shmFreeMb();
if (H.lowShm(shmAtStart)) app.commandLine.appendSwitch('disable-dev-shm-usage');

const userData = process.env.NODECONTROLLER_DATA || app.getPath('userData');
if (process.env.NODECONTROLLER_DATA) app.setPath('userData', userData);
const primary = app.requestSingleInstanceLock();
if (!primary) app.exit(0);
const marker = createSessionMarker(path.join(userData, 'running.json'));
const crashedLast = primary ? marker.begin().crashed : false;
const store = createStore(path.join(userData, 'nodes.json'));
const layoutFile = path.join(userData, 'layout.json');
const presetStore = PR.createPresetStore(path.join(userData, 'splits.json'));
S.splits = presetStore.load();
S.nodes = store.load();
const vault = KR.createVault(path.join(userData, 'logins.json'));
vault.load();
const router = createRouter();
const refused = new Map();
const flips = new Map();
const confirmed = new Set();
const rt = new Map();
const probeMs = !app.isPackaged && Number(process.env.NODECONTROLLER_PROBE_MS) >= 100 ? Number(process.env.NODECONTROLLER_PROBE_MS) : undefined;
const monitor = createMonitor({
  getNodes: () => S.nodes,
  getPages: () => PAGES,
  onChange: (snap, back) => {
    retryBack(back);
    push();
  },
  interval: probeMs,
});

function readJson(file) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch {
    return null;
  }
}

S.ls = crashedLast ? L.emptyState() : L.restore(readJson(layoutFile), S.nodes, PAGES);
if (crashedLast) {
  try {
    fs.unlinkSync(layoutFile);
  } catch {
    S.ls = L.emptyState();
  }
}
S.notice = [
  crashedLast ? 'The app closed unexpectedly last time, so it started with no pages open. Your nodes, saved splits and trusted certificates are kept.' : '',
  store.damaged() ? `Part of the node list could not be read. The old file is kept as ${path.join(userData, 'nodes.json.damaged')}.` : '',
  vault.damaged() ? `Part of the saved passwords could not be read. The old file is kept as ${path.join(userData, 'logins.json.damaged')}.` : '',
  presetStore.damaged() ? `Part of the saved splits could not be read. The old file is kept as ${path.join(userData, 'splits.json.damaged')}.` : '',
].filter(Boolean).join(' ');

function plainOrigins() {
  const out = new Set();
  for (const n of S.nodes) {
    for (const page of PAGES) {
      for (const t of [homeTarget(n, page), lanTarget(n, page), awayTarget(n, page)]) {
        if (t && !t.https) out.add(originOf(t));
      }
    }
  }
  return [...out];
}

const insecure = plainOrigins();
if (insecure.length) app.commandLine.appendSwitch('unsafely-treat-insecure-origin-as-secure', insecure.join(','));
const securedAtStart = new Set(insecure);
let restartLogged = false;

function needsRestart() {
  const need = plainOrigins().some((o) => !securedAtStart.has(o));
  if (need && !restartLogged) {
    restartLogged = true;
    logLine('a page on plain http was added: a restart lets it use the microphone and clipboard');
  }
  return need;
}

const updateTest = !app.isPackaged && process.env.NODECONTROLLER_TEST_UPDATE ? process.env.NODECONTROLLER_TEST_UPDATE : '';
const SES = createSessions({ session, getNodes: () => S.nodes, log: (t) => logLine(t), onAnswer: noteAnswer, updateTest });
const { nodeSession, lastHeardSession, harden, allNodeHosts } = SES;
const lhOk = (url) => P.lastHeardOk(url, allNodeHosts());
S.ls = L.dropLastHeard(S.ls, (t) => lhOk(t.url));

S.win = null;
S.overlay = false;
let saveTimer = null;

function alive() {
  return S.win && !S.win.isDestroyed();
}

function fromShell(e) {
  return alive() && e.sender === S.win.webContents;
}

function gridNow() {
  const [w, h] = S.win.getContentSize();
  return L.grid(w, h);
}

function area() {
  return gridNow().area;
}

const diag = createLog(path.join(userData, 'diagnostics.log'));

function logLine(text) {
  diag.write(text);
}

function emitNotice(text, bad, stay) {
  if (alive()) S.win.webContents.send('notice', { text, bad: Boolean(bad), stay: Boolean(stay) });
}

const KEYRING_SLOW = 'This computer\'s keyring is locked. Answer its question in its own window: the pages wait for it.';
const keyring = KR.createKeyring({
  safe: safeStorage,
  onSlow: () => {
    logLine('waiting for the keyring of this computer');
    emitNotice(KEYRING_SLOW, true, true);
  },
  onEnd: () => {
    logLine('the keyring question is over');
    emitNotice('', false, false);
  },
});
const askLogin = LG.createAsker({ net, getSession: (node) => SES.loginSession(node) });
const logins = LG.createLogins({
  getNodes: () => S.nodes,
  pick: (node, page) => router.pick(node, page),
  ask: askLogin,
  cookiesOf: (node) => nodeSession(node).cookies,
  isDown: (key) => monitor.isDown(key),
  keyring,
  vault,
  log: logLine,
  onState: (nodeId, pageId, out) => setOut(`${nodeId}:${pageId}`, out),
});
if (!store.damaged()) trySave('saved passwords', () => vault.keepOnly(S.nodes.map((n) => n.id)));

function setOut(key, out) {
  const e = rt.get(key);
  if (!e || e.out === out) return;
  e.out = out;
  push();
}

function noteAnswer(node, details) {
  const out = LG.outFrom(details);
  if (out === null) return;
  const hit = matchPage(details.url, [node]);
  if (!hit || !LG.LOGIN_PAGES.includes(hit.pageId)) return;
  setOut(`${hit.nodeId}:${hit.pageId}`, out);
}

async function checkOut(key, e, node, page, target) {
  try {
    const st = LG.stateOf(await logins.look(node, page.id, target));
    if (rt.get(key) === e && st !== 'unknown') setOut(key, st === 'out');
  } catch {
    return;
  }
}

async function logInNode(arg) {
  const outside = [...rt].filter(([key, e]) => key.startsWith(`${arg.nodeId}:`) && e.out).map(([key]) => key);
  const r = await logins.start(arg);
  const inside = outside.filter((key) => rt.has(key) && !rt.get(key).out);
  if (inside.length) restartPages(inside);
  return r;
}

let keyringAsked = false;

async function watchKeyring() {
  if (keyringAsked || process.platform !== 'linux') return;
  keyringAsked = true;
  const r = await keyring.check();
  if (r === 'real') trySave('saved passwords', () => vault.sawKeyring());
  else if (vault.hadKeyring()) {
    logLine('the keyring was not unlocked: the log-ins it protects cannot be read in this run');
    emitNotice('This computer\'s keyring was not unlocked, so the app could not read your log-ins. Log in to your nodes again. To be asked by the keyring again, restart the app.', true, true);
  }
  const waited = [...rt].filter(([, e]) => e.error && e.error.keyring).map(([key]) => key);
  if (waited.length) restartPages(waited);
}

function payload() {
  return buildPayload({ ls: S.ls, nodes: S.nodes, splits: S.splits, rt, grid: gridNow(), down: monitor.snapshot().down, overlay: S.overlay, restart: needsRestart() });
}

function push() {
  if (alive()) S.win.webContents.send('layout', payload());
}

function saveSoon() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(saveNow, 300);
}

function saveNow() {
  clearTimeout(saveTimer);
  saveTimer = null;
  try {
    fs.mkdirSync(userData, { recursive: true });
    const tmp = `${layoutFile}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify(L.serialize(S.ls)));
    fs.renameSync(tmp, layoutFile);
  } catch {
    return;
  }
}

function wcOf(e) {
  const wc = e && e.view && !e.lost ? e.wc : null;
  return wc && !wc.isDestroyed() && !wc.isCrashed() ? wc : null;
}

function applyScale(e, rect) {
  const wc = wcOf(e);
  if (!wc || (!wc.getURL() && !wc.isLoadingMainFrame())) return;
  const z = e.zoom;
  const tag = z === 1 ? 'off' : `${rect.w}x${rect.h}@${z}`;
  if (e.emu === tag) return;
  e.emu = tag;
  if (z === 1) {
    wc.disableDeviceEmulation();
    return;
  }
  const vw = Math.max(1, Math.round(rect.w / z));
  const vh = Math.max(1, Math.round(rect.h / z));
  wc.enableDeviceEmulation({
    screenPosition: 'desktop',
    screenSize: { width: vw, height: vh },
    viewPosition: { x: 0, y: 0 },
    viewSize: { width: vw, height: vh },
    deviceScaleFactor: 0,
    scale: z,
  });
}

function viewRectOf(key) {
  const list = L.paneList(S.ls);
  const i = list.findIndex((p) => p.key === key);
  if (i < 0) return { w: 0, h: 0 };
  return L.viewRect(S.ls, L.rects(S.ls, area()).panes[i]);
}

function zoomKey(key, op) {
  if (!key || !S.ls.tabs.some((t) => t.key === key)) return;
  const v = viewRectOf(key);
  if (op === 'fit') S.ls = L.fitZoom(S.ls, key);
  else if (op === 'keep') S.ls = L.setZoom(S.ls, key, L.zoomFor(S.ls, key, v.w, v.h));
  else if (op === 'in' || op === 'out') S.ls = L.stepZoom(S.ls, key, op === 'in' ? 1 : -1, v.w, v.h);
  else return;
  sync();
}

function setIdle(e, idle) {
  const wc = wcOf(e);
  if (!wc || e.idle === idle) return;
  e.idle = idle;
  wc.setBackgroundThrottling(idle);
  wc.setAudioMuted(idle);
}

function place(key, e, vis, r) {
  const i = vis.indexOf(key);
  const tab = S.ls.tabs.find((t) => t.key === key);
  setIdle(e, i < 0 && !(tab && P.neverIdle(tab.pageId)));
  if (e.bar) e.bar.set(L.barHidden(S.ls, key));
  if (i < 0 || !r.panes[i]) {
    e.view.setVisible(false);
    return;
  }
  const p = L.viewRect(S.ls, r.panes[i]);
  e.view.setBounds({ x: p.x, y: p.y, width: p.w, height: p.h });
  e.zoom = L.zoomFor(S.ls, key, p.w, p.h);
  e.rect = p;
  applyScale(e, p);
  e.view.setVisible(!S.overlay && e.status !== 'failed');
}

function sync() {
  if (!alive()) return;
  const r = L.rects(S.ls, area());
  const vis = L.shown(S.ls);
  if (!resetting) for (const key of vis) if (key) ensureView(key);
  for (const [key, e] of [...rt]) {
    if (!e.view) continue;
    try {
      place(key, e, vis, r);
    } catch (err) {
      logLine(`page view failed: ${key} ${err && err.message ? err.message : err}`);
      lose(key, e, { message: 'The page stopped working. Try again to reload it.' });
    }
  }
  push();
  saveSoon();
}

function update(next) {
  S.ls = next;
  sync();
}

function focusView() {
  const key = L.focusedKey(S.ls);
  const e = key ? rt.get(key) : null;
  const wc = wcOf(e);
  if (wc && e.status !== 'failed') wc.focus();
}

function externalOpen(url) {
  try {
    const u = new URL(url);
    if (u.protocol !== 'http:' && u.protocol !== 'https:') return;
    if (!app.isPackaged && process.env.NODECONTROLLER_EXTERNAL_LOG) {
      fs.appendFileSync(process.env.NODECONTROLLER_EXTERNAL_LOG, `${u.toString()}\n`);
      return;
    }
    shell.openExternal(u.toString());
  } catch {
    return;
  }
}

function openLink(url) {
  const m = matchPage(url, S.nodes);
  if (!m) {
    externalOpen(url);
    return;
  }
  update(L.openTab(S.ls, m.nodeId, m.pageId));
  focusView();
}

function dropView(e) {
  const { view, wc } = e;
  clearTimeout(e.timer);
  e.view = null;
  e.wc = null;
  e.bar = null;
  if (!view) return;
  try {
    if (alive()) S.win.contentView.removeChildView(view);
    if (wc && !wc.isDestroyed()) wc.close();
  } catch (err) {
    logLine(`a page view could not be closed: ${err && err.message ? err.message : err}`);
  }
}

function closeRt(key) {
  const e = rt.get(key);
  rt.delete(key);
  if (e) dropView(e);
}

function keepsRunning(key) {
  return rt.has(key) && S.ls.tabs.some((t) => t.key === key && P.neverIdle(t.pageId));
}

function restartPages(keys) {
  const again = keys.filter(keepsRunning);
  for (const key of keys) closeRt(key);
  for (const key of again) ensureView(key);
  sync();
}

function failedKeys(nodeId) {
  return S.ls.tabs.filter((t) => t.nodeId === nodeId && t.kind !== 'lh' && rt.has(t.key) && rt.get(t.key).status === 'failed').map((t) => t.key);
}

function retryBack(back) {
  const keys = back.filter((key) => {
    const e = rt.get(key);
    return Boolean(e) && e.status === 'failed' && !e.lost && Boolean(e.error) && !e.error.cert;
  });
  if (!keys.length) return;
  logLine(`answering again: ${keys.join(', ')}`);
  for (const key of keys) router.forget(key.slice(0, key.lastIndexOf(':')));
  restartPages(keys);
}

function lose(key, e, error) {
  if (rt.get(key) !== e || e.lost) return;
  const tab = S.ls.tabs.find((t) => t.key === key);
  e.lost = true;
  e.status = 'failed';
  e.error = { message: '', code: 0, via: e.via, nodeId: tab ? tab.nodeId : '', cert: null, restart: false, ...error };
  clearTimeout(e.timer);
  setImmediate(() => {
    dropView(e);
    if (rt.get(key) === e) sync();
  });
}

let resetting = false;

async function resetPages(why, hung = false) {
  if (resetting || !alive()) return;
  resetting = true;
  logLine(`pages reset: ${why}, ${rt.size} running, ${H.roomNote()}`);
  const keep = [...rt.keys()].filter(keepsRunning);
  for (const key of [...rt.keys()]) closeRt(key);
  flips.clear();
  confirmed.clear();
  refused.clear();
  for (const n of S.nodes) router.forget(n.id);
  let result = 'failed';
  try {
    result = await SES.refresh();
  } catch (err) {
    result = `failed: ${err && err.message ? err.message : err}`;
  }
  resetting = false;
  logLine(`connections and cache cleared: ${result}`);
  if (!alive()) return;
  S.notice = 'The pages were reset and loaded again.';
  S.noticeBad = false;
  S.overlay = false;
  for (const key of keep) if (S.ls.tabs.some((t) => t.key === key)) ensureView(key);
  sync();
  const wc = S.win.webContents;
  if (hung && !wc.isCrashed()) wc.forcefullyCrashRenderer();
  else wc.reload();
  monitor.refresh();
}

let askTimer = null;

function askReset() {
  if (!alive() || askTimer) return;
  const wc = S.win.webContents;
  if (wc.isCrashed() || S.shellHung) {
    resetPages('the window did not answer', true);
    return;
  }
  askTimer = setTimeout(() => {
    askTimer = null;
    resetPages('the window did not answer', true);
  }, ASK_MS);
  wc.send('ask-reset');
}

function resetAsked() {
  clearTimeout(askTimer);
  askTimer = null;
}

function onKey(event, input) {
  if (input.type !== 'keyDown' || !(input.control || input.meta) || input.alt) return;
  const k = String(input.key).toLowerCase();
  const shift = Boolean(input.shift);
  if (!['1', '2', 'w', '=', '+', '-', '0', 'r', 'tab'].includes(k)) return;
  event.preventDefault();
  if (input.isAutoRepeat && (k === 'r' || k === 'w')) return;
  if (S.overlay && !(k === 'r' && shift)) return;
  setImmediate(() => runKey(k, shift));
}

function runKey(k, shift) {
  const key = L.focusedKey(S.ls);
  if (k === '1') {
    update(L.setView(S.ls, 'single'));
  } else if (k === '2') {
    update(L.setView(S.ls, 'slots'));
  } else if (k === 'w' && key) {
    closeTab(key);
  } else if ((k === '=' || k === '+') && key) {
    zoomKey(key, 'in');
  } else if (k === '-' && key) {
    zoomKey(key, 'out');
  } else if (k === '0' && key) {
    zoomKey(key, 'fit');
  } else if (k === 'r' && shift) {
    askReset();
  } else if (k === 'r' && key) {
    reloadTab(key);
  } else if (k === 'tab' && S.ls.tabs.length > 1) {
    const i = S.ls.tabs.findIndex((t) => t.key === key);
    const step = shift ? -1 : 1;
    update(L.openKey(S.ls, S.ls.tabs[(i + step + S.ls.tabs.length) % S.ls.tabs.length].key));
    focusView();
  }
}

function openLastHeard(nodeId, frameUrl) {
  const parts = P.splitLastHeardName(frameUrl);
  if (!lhOk(parts.url)) {
    emitNotice('That Last Heard address was refused: only web addresses on the public internet, or on one of your nodes, are opened here.', true);
    return;
  }
  const name = P.lastHeardName(parts.url, parts.name);
  closeRt(L.lhKey(name));
  S.ls = L.openLastHeard(S.ls, nodeId, parts.url, name);
  sync();
  focusView();
}

function labelOfKey(key) {
  const tab = S.ls.tabs.find((t) => t.key === key);
  return tab ? labelOf(tab, S.nodes) : 'The page';
}

function makeView(key, e, ses, { via, nodeId, onOk }) {
  const view = new WebContentsView({
    webPreferences: {
      session: ses,
      sandbox: true,
      contextIsolation: true,
      nodeIntegration: false,
      webviewTag: false,
      spellcheck: false,
    },
  });
  const wc = view.webContents;
  e.view = view;
  e.wc = wc;
  S.win.contentView.addChildView(view);
  e.timer = setTimeout(() => {
    logLine(`no answer: ${key} after ${Math.round(LOAD_MS / 1000)} s via=${via}`);
    router.forget(nodeId);
    if (keyring.waiting()) lose(key, e, { message: 'The page waits for this computer\'s keyring. Answer the keyring\'s question in its own window, then the page loads.', keyring: true });
    else lose(key, e, { message: `The page did not answer within ${Math.round(LOAD_MS / 1000)} seconds.` });
  }, LOAD_MS);
  wc.setWebRTCIPHandlingPolicy('disable_non_proxied_udp');
  wc.on('before-input-event', onKey);
  wc.on('did-navigate', () => {
    clearTimeout(e.timer);
    if (e.bar) e.bar.loaded();
    e.emu = '';
    if (e.rect) applyScale(e, e.rect);
  });
  const focused = () => {
    const next = L.focusKey(S.ls, key);
    if (next !== S.ls) {
      S.ls = next;
      push();
      saveSoon();
    }
  };
  wc.on('focus', focused);
  wc.on('input-event', (ev, input) => {
    if (input && input.type === 'mouseDown') focused();
  });
  wc.on('did-finish-load', () => {
    if (rt.get(key) === e && e.status === 'loading') {
      e.status = 'ok';
      if (onOk) onOk();
      push();
    }
  });
  wc.on('render-process-gone', (ev, details) => {
    logLine(`page process gone: ${key} reason=${details.reason} exit=${details.exitCode}, ${H.roomNote()}`);
    lose(key, e, H.goneError(details.reason));
  });
  wc.once('destroyed', () => {
    if (e.wc !== wc || closing || cleanedUp) return;
    logLine(`page closed itself: ${key}`);
    lose(key, e, { message: 'The page closed itself. Try again to open it.' });
  });
  wc.on('unresponsive', () => {
    logLine(`page not answering: ${key}, ${H.roomNote()}`);
    emitNotice(`${labelOfKey(key)} is not answering. Wait for it, or press Reload.`, true);
  });
  wc.on('responsive', () => logLine(`page answering again: ${key}`));
  return wc;
}

function startLastHeard(key, e, tab) {
  const wc = makeView(key, e, lastHeardSession(), { via: 'home', nodeId: tab.nodeId });
  wc.setWindowOpenHandler(({ url }) => {
    externalOpen(url);
    return { action: 'deny' };
  });
  wc.on('will-navigate', (ev, url) => {
    if (!P.lastHeardOk(url, allNodeHosts())) {
      ev.preventDefault();
      emitNotice('The Last Heard page tried to go somewhere that is not allowed.', true);
    }
  });
  wc.on('certificate-error', (event, url, error, certificate, callback) => {
    event.preventDefault();
    callback(false);
  });
  wc.on('did-fail-load', (ev, code, desc, url, isMain) => {
    if (!isMain || code === -3 || rt.get(key) !== e) return;
    logLine(`load failed: ${key} ${desc} (${code}) ${url}`);
    clearTimeout(e.timer);
    e.status = 'failed';
    e.error = { message: desc, code, via: 'home', nodeId: tab.nodeId, cert: null };
    sync();
  });
  wc.loadURL(tab.url).catch(() => {});
  sync();
}

async function ensureView(key) {
  if (rt.has(key)) return;
  const tab = S.ls.tabs.find((t) => t.key === key);
  if (!tab) return;
  const e = { view: null, wc: null, bar: null, timer: null, lost: false, status: 'loading', error: null, via: 'home', origin: '', out: false };
  try {
    if (tab.kind === 'lh') {
      rt.set(key, e);
      startLastHeard(key, e, tab);
    } else {
      await startPage(key, e, tab);
    }
  } catch (err) {
    logLine(`page could not be started: ${key} ${err && err.stack ? err.stack : err}`);
    lose(key, e, { message: 'The page could not be started. Try again.' });
  }
}

async function startPage(key, e, tab) {
  const node = S.nodes.find((n) => n.id === tab.nodeId);
  const page = PAGES.find((p) => p.id === tab.pageId);
  if (!node || !page) return;
  rt.set(key, e);
  const target = await router.pick(node, page);
  if (rt.get(key) !== e || !alive()) return;
  e.via = target.via;
  e.origin = originOf(target);
  watchKeyring();
  const wc = makeView(key, e, nodeSession(node), {
    via: target.via,
    nodeId: node.id,
    onOk: () => {
      flips.delete(key);
      confirmed.add(`${key} ${originOf(target)}`);
    },
  });
  e.bar = TB.createBar(wc, TB.barCss(page.id));
  if (LG.LOGIN_PAGES.includes(page.id)) {
    wc.on('did-finish-load', () => {
      const now = S.nodes.find((n) => n.id === node.id);
      if (now && rt.get(key) === e) checkOut(key, e, now, page, target);
    });
  }
  wc.on('console-message', (ev) => {
    if (!P.promptRefused(ev.message)) return;
    logLine(`${key} asked for a text box (prompt), which the app does not have`);
    emitNotice(`That button in ${labelOfKey(key)} asks for text in a way this app cannot show. Use it in a web browser: ${e.origin || ''}`, true);
  });
  wc.setWindowOpenHandler(({ url, frameName }) => {
    const own = P.ownLink(url, e.origin);
    if (P.isLastHeardWindow(page.id, frameName)) openLastHeard(node.id, url);
    else if (own === 'file') wc.downloadURL(url);
    else if (own === 'page') openInside(wc, url, page.label);
    else openLink(url);
    return { action: 'deny' };
  });
  wc.on('will-navigate', (ev, url) => {
    if (!sameOrigin(url, target)) {
      ev.preventDefault();
      openLink(url);
    }
  });
  wc.on('certificate-error', (event, url, error, certificate, callback) => {
    let hostname = '';
    try {
      hostname = new URL(url).hostname.replace(/^\[|\]$/g, '');
    } catch {
      hostname = '';
    }
    const d = certDecision({ hostname, certPem: certificate && certificate.data }, S.nodes);
    if (d.refused) {
      const rk = refusedKeyOfUrl(url);
      refused.set(rk, { ...d.refused, key: rk });
    }
    event.preventDefault();
    callback(d.trust);
  });
  wc.on('did-fail-load', (ev, code, desc, url, isMain) => {
    if (!isMain || code === -3 || rt.get(key) !== e) return;
    logLine(`load failed: ${key} ${desc} (${code}) ${url} via=${target.via} scheme=${target.https ? 'https' : 'http'}`);
    clearTimeout(e.timer);
    router.forget(node.id);
    const last = flips.get(key);
    const recent = Boolean(last && Date.now() - last.at < FLIP_WINDOW_MS);
    const known = `${key} ${originOf(target)}`;
    const decision = flipDecision({ code, via: target.via, recent, confirmed: confirmed.has(known) });
    if (SCHEME_FLIP_CODES.includes(code)) confirmed.delete(known);
    if (certError(code)) flips.delete(key);
    if (decision !== 'none') {
      const idx = S.nodes.findIndex((n) => n.id === node.id);
      if (idx >= 0 && decision === 'flip') {
        const now = target.https ? 'https' : 'http';
        const next = otherScheme(now);
        S.nodes[idx].schemes = { ...S.nodes[idx].schemes, [page.id]: next };
        persist();
        logLine(`scheme for ${key}: ${now} -> ${next}`);
        flips.set(key, { at: Date.now(), from: now });
        emitNotice(`${page.label} on ${node.name || node.host} answers on ${next}, not ${now}. That is what will be used for it from now on.`, false);
        setImmediate(() => {
          if (rt.get(key) === e) restartPages([key]);
        });
        return;
      }
      if (idx >= 0 && decision === 'revert') {
        S.nodes[idx].schemes = { ...S.nodes[idx].schemes, [page.id]: last.from };
        persist();
        logLine(`scheme for ${key}: back to ${last.from}, the other one failed too`);
        flips.delete(key);
      }
    }
    const hit = certError(code) ? refused.get(refusedKey(target.host, target.port, target.https)) : null;
    e.status = 'failed';
    e.error = {
      message: desc,
      code,
      via: target.via,
      nodeId: node.id,
      cert: hit && target.via !== 'away' ? { fingerprint: formatFingerprint(hit.fingerprint), raw: hit.fingerprint } : null,
    };
    sync();
  });
  wc.loadURL(`${originOf(target)}/`).catch((err) => {
    if (err && err.code === 'ERR_INVALID_URL') lose(key, e, { message: 'The address of this node is not valid. Press Edit beside its name.' });
  });
  sync();
}

function openInside(wc, url, label) {
  setImmediate(() => {
    if (wc.isDestroyed()) return;
    wc.loadURL(url).catch(() => {});
    emitNotice(`Opened in place of ${label}. Press Reload to go back to it.`, false);
  });
}

function closeTab(key) {
  closeRt(key);
  update(L.closeTab(S.ls, key));
  focusView();
}

function reloadTab(key) {
  const tab = S.ls.tabs.find((t) => t.key === key);
  if (!tab) return;
  closeRt(key);
  router.forget(tab.nodeId);
  sync();
  focusView();
}

function snapshot() {
  return S.nodes.map((n) => ({ ...n }));
}

function trySave(what, save) {
  try {
    save();
    return true;
  } catch (err) {
    logLine(`${what} could not be saved: ${err && err.code ? err.code : err}`);
    emitNotice(`The ${what} could not be saved: the disk is full or cannot be written. The change is lost when the app closes.`, true);
    return false;
  }
}

function persist() {
  return trySave('node list', () => store.save(S.nodes));
}

function persistSplits() {
  return trySave('saved splits', () => presetStore.save(S.splits));
}

let closing = false;
let cleanedUp = false;

function cleanExit(why) {
  if (cleanedUp) return;
  cleanedUp = true;
  logLine(`closing cleanly: ${why}`);
  if (saveTimer) saveNow();
  if (primary) marker.end();
}

function resumeRun(why) {
  if (!cleanedUp) return;
  cleanedUp = false;
  logLine(`still running: ${why}`);
  if (primary) marker.begin();
}

const powerBus = !app.isPackaged && process.env.NODECONTROLLER_TEST_BUS ? process.env.NODECONTROLLER_TEST_BUS : PW.SYSTEM_BUS;

const { runningAppImage, launcherPaths } = LN.launcherEnv({ packaged: app.isPackaged, env: process.env, home: os.homedir() });
const winLauncher = process.platform === 'win32' ? WL.winLauncher({ app, shell, env: process.env }) : null;

function updateMenuCopy({ file, version }) {
  if (winLauncher) {
    const st = winLauncher.status();
    return st.installed ? winLauncher.install({ running: file, version, desktop: st.shortcut }) : null;
  }
  const paths = launcherPaths();
  const st = LN.launcherStatus(paths, file, version);
  return st.installed ? LN.installLauncher({ paths, running: file, iconPng: null, version, desktop: st.shortcut }) : null;
}

const updateTestLimits = { minSize: 1000, idleMs: 1500, retryMs: 300 };
const updater = UP.createUpdater({
  platform: process.platform,
  version: app.getVersion(),
  dir: path.join(userData, 'update'),
  getRunning: () => (winLauncher ? winLauncher.running() : runningAppImage()),
  get: UP.createRequester({
    net,
    getSession: () => SES.updateSession(),
    allow: (url) => UP.allowUpdateRequest(url, updateTest),
    idleMs: updateTest ? updateTestLimits.idleMs : UP.LIMITS.idleMs,
  }),
  menuCopy: updateMenuCopy,
  onState: (u) => {
    if (alive()) S.win.webContents.send('update', u);
  },
  log: logLine,
  test: updateTest,
  limits: updateTest ? updateTestLimits : {},
});

function sweepUpdate(tries = 4) {
  let left = 0;
  try {
    left = updater.sweep();
  } catch (err) {
    logLine(`update: the old version could not be cleared away: ${err && err.code ? err.code : err}`);
  }
  if (left && tries > 1) setTimeout(() => sweepUpdate(tries - 1), 10000).unref();
}

function restartApp(why) {
  logLine(`restarting: ${why}`);
  const updated = updater.ready();
  const execPath = updated ? updated.file : P.relaunchExec(process.env, process.platform, app.isPackaged, (f) => {
    try {
      return fs.statSync(f).isFile();
    } catch {
      return false;
    }
  });
  if (execPath) app.relaunch({ execPath, args: process.argv.slice(1) });
  else app.relaunch();
  cleanExit(why);
  app.quit();
  setTimeout(() => app.exit(0), 3000).unref();
}

const shellLimit = H.createLimit();

async function shellGone(details) {
  logLine(`window process gone: reason=${details.reason} exit=${details.exitCode}, ${H.roomNote()}`);
  if (!alive()) return;
  if (!shellLimit.hit()) {
    setImmediate(() => {
      if (alive()) S.win.webContents.reload();
    });
    return;
  }
  const r = await dialog.showMessageBox({
    type: 'error',
    title: 'Node Controller Desktop',
    message: 'The window keeps stopping.',
    detail: 'Restart the app: your open pages come back.',
    buttons: ['Restart', 'Close'],
    defaultId: 0,
    cancelId: 1,
    noLink: true,
  });
  if (r.response === 0) restartApp('the window kept stopping');
  else app.quit();
}

function createWindow() {
  const size = L.windowSize(screen.getPrimaryDisplay().workAreaSize);
  S.win = new BrowserWindow({
    width: size.width,
    height: size.height,
    minWidth: size.minWidth,
    minHeight: size.minHeight,
    center: true,
    title: 'Node Controller Desktop',
    backgroundColor: '#0d1117',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      sandbox: true,
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  S.win.webContents.on('before-input-event', onKey);
  S.win.webContents.on('will-navigate', (e) => e.preventDefault());
  S.win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  if (size.maximize) S.win.maximize();
  S.win.loadFile(path.join(__dirname, '..', 'ui', 'index.html'));
  S.win.webContents.on('did-fail-load', (e, code, desc, url, isMain) => {
    if (!isMain || code === -3) return;
    process.stderr.write(`Failed to load the window: ${desc}\n`);
    app.exit(3);
  });
  S.win.webContents.on('did-finish-load', () => {
    S.shellHung = false;
    S.overlay = false;
    sync();
  });
  S.win.webContents.on('unresponsive', () => {
    S.shellHung = true;
    logLine(`the window is not answering, ${H.roomNote()}`);
  });
  S.win.webContents.on('responsive', () => {
    S.shellHung = false;
    logLine('the window is answering again');
  });
  S.win.on('resize', sync);
  S.win.webContents.on('render-process-gone', (ev, details) => shellGone(details));
  S.win.on('close', () => {
    closing = true;
    logLine('window closed by the user or the system');
  });
  S.win.on('session-end', () => cleanExit('the Windows session is ending'));
  S.win.on('closed', () => {
    S.win = null;
    rt.clear();
  });
}

app.on('web-contents-created', (e, contents) => {
  contents.on('will-attach-webview', (ev) => ev.preventDefault());
});

app.on('second-instance', () => {
  if (S.win && !S.win.isDestroyed()) {
    if (S.win.isMinimized()) S.win.restore();
    S.win.focus();
  }
});

for (const sig of ['SIGINT', 'SIGTERM', 'SIGHUP']) {
  process.on(sig, () => {
    cleanExit(`signal ${sig}`);
    app.quit();
    setTimeout(() => process.exit(0), 3000).unref();
  });
}

app.whenReady().then(() => {
  logLine(`started: version ${app.getVersion()}, Electron ${process.versions.electron}, ${process.platform} ${process.arch}, ${H.roomNote()}`);
  if (H.lowShm(shmAtStart)) logLine('/dev/shm is almost full, so the pages use the temp folder instead');
  if (crashedLast) logLine('the last run did not exit cleanly: the open pages were not restored');
  if (P.sandboxOff(process.argv.slice(1)) || app.commandLine.hasSwitch('no-sandbox')) {
    logLine('WARNING: running without the Chromium sandbox (--no-sandbox). The AppImage turns it off by itself when this system does not allow unprivileged user namespaces; the pages are less isolated from this computer than they should be.');
  }
  Menu.setApplicationMenu(null);
  harden(session.defaultSession, 'shell');
  registerIpc({
    S, SES, refused, router, monitor,
    fromShell, payload, persist, persistSplits, push, sync, update, focusView, closeRt, restartPages, failedKeys, closeTab, reloadTab, resetPages, resetAsked, restartApp, zoomKey,
    snapshot, emitNotice, logLine, launcherPaths, runningAppImage, lhOk, winLauncher,
    cleanExit, resumeRun, powerBus, updater, logins, logInNode,
  });
  powerMonitor.on('shutdown', () => {
    cleanExit('the system is shutting down');
    app.quit();
  });
  createWindow();
  monitor.start();
  if (primary) sweepUpdate();
});

app.on('child-process-gone', (ev, details) => {
  logLine(`helper process gone: type=${details.type} name=${details.name || ''} reason=${details.reason} exit=${details.exitCode}, ${H.roomNote()}`);
});

process.on('uncaughtException', (err) => {
  logLine(`error in the main process: ${err && err.stack ? err.stack : err}`);
});

process.on('unhandledRejection', (err) => {
  logLine(`unhandled promise rejection: ${err && err.stack ? err.stack : err}`);
});

app.on('before-quit', () => {
  logLine('quitting');
  cleanExit('quit');
  updater.stop();
  monitor.stop();
});

app.on('window-all-closed', () => app.quit());
