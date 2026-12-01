const path = require('node:path');
const fs = require('node:fs');
const os = require('node:os');
const { app, BrowserWindow, Menu, ipcMain, session, shell, dialog, net } = require('electron');
const P = require('./policy');
const R = require('./ram');
const S = require('./slow');
const F = require('./fetch');
const Q = require('./quarantine');
const QU = require('./queue');
const { releaseFile } = require('./release');

app.setName('Desktop Downloader');
app.disableHardwareAcceleration();
app.commandLine.appendSwitch('disable-features', P.DISABLED_FEATURES.join(','));
for (const sw of P.SWITCHES) {
  const eq = sw.indexOf('=');
  if (eq === -1) app.commandLine.appendSwitch(sw);
  else app.commandLine.appendSwitch(sw.slice(0, eq), sw.slice(eq + 1));
}

if (app.isPackaged) {
  const bad = P.unsafeSwitches(process.argv.slice(1));
  if (bad.length) {
    process.stderr.write(`Refused: --${bad.join(', --')} is not allowed in this build.\n`);
    app.exit(2);
  }
}

const dev = !app.isPackaged;
const base = R.ramBase(dev ? process.env.DD_RAM_BASE || '' : '');
const HOME = os.homedir();
const meter = S.createMeter();
const st = { win: null, ram: null, ses: null, mode: 'auto', dest: '', destPicked: false, notice: '', pushTimer: null };

function userDirsText() {
  const cfg = process.env.XDG_CONFIG_HOME && path.isAbsolute(process.env.XDG_CONFIG_HOME) ? process.env.XDG_CONFIG_HOME : path.join(HOME, '.config');
  try {
    return fs.readFileSync(path.join(cfg, 'user-dirs.dirs'), 'utf8');
  } catch {
    return '';
  }
}

function defaultDest() {
  if (dev && process.env.DD_DOWNLOADS && path.isAbsolute(process.env.DD_DOWNLOADS)) return process.env.DD_DOWNLOADS;
  return P.downloadsFromUserDirs(userDirsText(), HOME);
}

function slowNow() {
  return S.isActive(st.mode, meter.isSlow());
}

function partOf(item) {
  return path.join(st.ram.sub.dlq, `${item.id}.part`);
}

function heldOf(item) {
  return path.join(st.ram.sub.quarantine, `${item.id}.bin`);
}

function discard(item) {
  for (const f of [partOf(item), heldOf(item)]) {
    try {
      fs.rmSync(f, { force: true });
    } catch {}
  }
}

function netOpen({ url, headers }) {
  const req = net.request({ method: 'GET', url, session: st.ses, credentials: 'omit', useSessionCookies: false, redirect: 'manual' });
  for (const [k, v] of Object.entries(headers || {})) {
    try {
      req.setHeader(k, v);
    } catch {}
  }
  return req;
}

function runItem(item, notify) {
  item.file = partOf(item);
  const handle = F.fetchToFile(item, {
    open: netOpen,
    meter,
    slow: slowNow,
    room: (bytes) => R.hasRoom(st.ram.dir, bytes),
    onProgress: () => notify(),
  });
  const promise = handle.promise.then(async (r) => {
    if (!r.ok) {
      if (r.aborted) return null;
      if (r.login) return { state: 'login', reason: r.reason };
      return { state: 'failed', reason: r.reason };
    }
    queue.setChecking(item.id);
    const name = Q.safeFileName(item.serverName || Q.nameFromUrl(item.finalUrl || item.url));
    const held = heldOf(item);
    try {
      fs.renameSync(item.file, held);
      const sha = await Q.hashFile(held);
      const check = await Q.checkFile(held, name, item.type);
      return { state: 'ready', name, sha, verdict: check.verdict, label: check.label, reason: check.reason, total: check.size, got: check.size };
    } catch (err) {
      return { state: 'failed', reason: `the quarantine check failed (${err.code || err.message})` };
    }
  });
  return { promise, abort: handle.abort };
}

const queue = QU.createQueue(runItem, { discard });

function lineInfo() {
  return { mode: st.mode, slow: slowNow(), meterSlow: meter.isSlow(), rate: meter.rate() };
}

function state() {
  return { items: queue.snapshot(), line: lineInfo(), dest: st.dest, stopped: queue.isStopped(), notice: st.notice, ram: st.ram ? st.ram.dir : '' };
}

function push() {
  if (st.pushTimer) return;
  st.pushTimer = setTimeout(() => {
    st.pushTimer = null;
    if (st.win && !st.win.isDestroyed()) st.win.webContents.send('state', state());
  }, 120);
}

queue.onChange(push);

function say(text) {
  st.notice = text;
  push();
}

function addLinks(text) {
  const links = P.splitLinks(text);
  const good = [];
  const bad = [];
  for (const l of links) {
    const n = P.normalizeLink(l);
    if (n.error) bad.push(`${l.slice(0, 60)}: ${n.error}`);
    else good.push({ url: n.url, host: n.host, name: Q.safeFileName(Q.nameFromUrl(n.url)) });
  }
  const room = QU.MAX_ITEMS - queue.snapshot().length;
  const added = queue.add(good.slice(0, Math.max(0, room)));
  const parts = [];
  if (added.length) parts.push(`${added.length} added to the queue.`);
  if (good.length > added.length) parts.push(`The queue is full (${QU.MAX_ITEMS}).`);
  if (bad.length) parts.push(`Not added: ${bad.slice(0, 3).join('; ')}${bad.length > 3 ? ` and ${bad.length - 3} more` : ''}.`);
  say(parts.join(' ') || 'No link found.');
  return { added: added.length, refused: bad.length };
}

async function release(id, confirmed) {
  const item = queue.get(id);
  if (!item || item.state !== 'ready') return { ok: false };
  if (item.verdict !== 'clean' && !confirmed) return { ok: false, ask: true };
  try {
    const saved = await releaseFile(heldOf(item), st.dest, item.name, item.sha);
    discard(item);
    queue.markReleased(id, saved);
    say(`${path.basename(saved)} saved to ${st.dest}.`);
    return { ok: true };
  } catch (err) {
    say(`${item.name} was not saved: ${err.message}`);
    return { ok: false };
  }
}

function registerIpc() {
  ipcMain.handle('state', () => state());
  ipcMain.handle('add', (e, text) => addLinks(text));
  ipcMain.handle('pause', (e, id) => queue.pause(id));
  ipcMain.handle('resume', (e, id) => queue.resume(id));
  ipcMain.handle('cancel', (e, id) => queue.cancel(id));
  ipcMain.handle('remove', (e, id) => queue.remove(id));
  ipcMain.handle('move', (e, id, delta) => queue.move(id, delta < 0 ? -1 : 1));
  ipcMain.handle('pause-all', () => queue.pauseAll());
  ipcMain.handle('resume-all', () => queue.resumeAll());
  ipcMain.handle('clear-finished', () => queue.clearFinished());
  ipcMain.handle('release', (e, id, confirmed) => release(id, Boolean(confirmed)));
  ipcMain.handle('line-mode', (e, mode) => {
    if (['auto', 'on', 'off'].includes(mode)) st.mode = mode;
    push();
    return lineInfo();
  });
  ipcMain.handle('open', async (e, id) => {
    const item = queue.get(id);
    if (!item || item.state !== 'released' || item.verdict !== 'clean' || !item.saved) return false;
    const err = await shell.openPath(item.saved);
    if (err) say(`Could not open ${item.name}: ${err}`);
    return !err;
  });
  ipcMain.handle('show', (e, id) => {
    const item = queue.get(id);
    if (!item || item.state !== 'released' || !item.saved) return false;
    shell.showItemInFolder(item.saved);
    return true;
  });
  ipcMain.handle('choose-folder', async () => {
    if (!st.win) return st.dest;
    const r = await dialog.showOpenDialog(st.win, { title: 'Save released files in', defaultPath: st.dest, properties: ['openDirectory', 'createDirectory'] });
    if (!r.canceled && r.filePaths[0]) {
      st.dest = r.filePaths[0];
      st.destPicked = true;
      push();
    }
    return st.dest;
  });
}

function harden(ses) {
  ses.setSpellCheckerEnabled(false);
  ses.setSpellCheckerLanguages([]);
  ses.setPermissionRequestHandler((wc, perm, cb) => cb(false));
  ses.setPermissionCheckHandler(() => false);
  ses.setDevicePermissionHandler(() => false);
}

function createWindow() {
  st.win = new BrowserWindow({
    width: 980,
    height: 680,
    minWidth: 640,
    minHeight: 420,
    title: 'Desktop Downloader',
    backgroundColor: '#0d1117',
    icon: path.join(__dirname, '..', 'ui', 'icon.png'),
    show: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      sandbox: true,
      contextIsolation: true,
      nodeIntegration: false,
      devTools: false,
      spellcheck: false,
      webviewTag: false,
    },
  });
  st.win.webContents.on('will-navigate', (e) => e.preventDefault());
  st.win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  st.win.webContents.once('did-finish-load', () => {
    process.stderr.write('shell-ready\n');
    push();
  });
  st.win.on('closed', () => {
    st.win = null;
  });
  st.win.loadFile(path.join(__dirname, '..', 'ui', 'index.html'));
}

function cleanup() {
  try {
    queue.stopAll();
  } catch {}
  if (st.ram) R.removeRamDir(st.ram.dir);
}

app.on('web-contents-created', (e, contents) => {
  contents.on('will-attach-webview', (ev) => ev.preventDefault());
  contents.on('will-navigate', (ev) => ev.preventDefault());
  contents.setWindowOpenHandler(() => ({ action: 'deny' }));
});

for (const sig of ['SIGINT', 'SIGTERM', 'SIGHUP']) {
  process.on(sig, () => {
    app.quit();
    setTimeout(() => process.exit(0), 3000).unref();
  });
}

const primary = app.requestSingleInstanceLock();
if (!primary) {
  app.exit(0);
} else {
  app.on('second-instance', () => {
    if (st.win) {
      if (st.win.isMinimized()) st.win.restore();
      st.win.focus();
    }
  });

  app.whenReady().then(() => {
    Menu.setApplicationMenu(null);
    st.ram = R.openRamDir(base.dir);
    for (const name of R.SUBS) R.emptyDir(st.ram.sub[name]);
    st.dest = defaultDest();
    st.ses = session.fromPartition('desktop-downloader-net');
    harden(session.defaultSession);
    harden(st.ses);
    registerIpc();
    createWindow();
    if (!base.ram) say('No RAM folder (/dev/shm) here: downloads are held in the temporary folder instead.');
  });

  app.on('window-all-closed', () => app.quit());
  app.on('quit', cleanup);
  process.on('exit', cleanup);
}
