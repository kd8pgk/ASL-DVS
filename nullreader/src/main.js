const path = require('node:path');
const fs = require('node:fs');
const os = require('node:os');
const { app, BrowserWindow, Menu, ipcMain, session, dialog, screen, clipboard, powerSaveBlocker, shell } = require('electron');
const P = require('./policy');
const R = require('./ram');
const T = require('./text');
const M = require('./markdown');
const B = require('./bookmarks');
const PB = require('./pibrary');
const F = require('./formats');
const LN = require('./launcher');
const WL = require('./winlauncher');
const OF = require('./offer');
const PDF_UNIT = 10000;
const MAX_PDF_BYTES = 128 * 1024 * 1024;
const VENDOR = path.join(__dirname, '..', 'ui', 'vendor', 'pdfjs');
const ASSET_DIRS = { standardFontDataUrl: 'standard_fonts', cMapUrl: 'cmaps', wasmUrl: 'wasm' };

app.setName('Null Reader');

if (app.isPackaged) {
  const bad = P.unsafeSwitches(process.argv.slice(1));
  if (bad.length) {
    process.stderr.write(`Refused: --${bad.join(', --')} is not allowed in this build.\n`);
    app.exit(2);
  }
}

const REAL_HOME = R.realHome(process.env, os.homedir());
const base = R.ramBase(app.isPackaged ? '' : process.env.NULLREADER_RAM_BASE || '');
R.sweepRamDirs(base.dir);
const preDir = R.prelaunchDir(process.env.NULLREADER_PRELAUNCH_DIR);
const REAL_CONFIG = R.realConfig(process.env, REAL_HOME, Boolean(preDir));
const ram = preDir ? R.adoptRamDir(preDir) : R.createRamDir(base.dir);
const START_CWD = process.cwd();
const IS_WIN = process.platform === 'win32';
const REAL_WIN = R.winOriginals(process.env);
const REAL_DESKTOP = IS_WIN ? app.getPath('desktop') : '';

process.env.NULLREADER_REAL_HOME = REAL_HOME;
process.env.NULLREADER_REAL_CONFIG = REAL_CONFIG;
if (process.platform === 'win32') {
  process.env.USERPROFILE = ram.sub.home;
  process.env.APPDATA = ram.sub.config;
  process.env.LOCALAPPDATA = ram.sub.cache;
  process.env.TEMP = ram.sub.temp;
  process.env.TMP = ram.sub.temp;
}
process.env.HOME = ram.sub.home;
process.env.XDG_CONFIG_HOME = ram.sub.config;
process.env.XDG_CACHE_HOME = ram.sub.cache;
process.env.XDG_DATA_HOME = ram.sub.data;
process.env.XDG_STATE_HOME = ram.sub.state;
process.env.TMPDIR = ram.sub.temp;
app.setPath('home', ram.sub.home);
app.setPath('appData', ram.sub.config);
app.setPath('userData', ram.sub.chromium);
app.setPath('sessionData', ram.sub.session);
app.setPath('temp', ram.sub.temp);
app.setPath('logs', path.join(ram.sub.temp, 'logs'));
app.setPath('crashDumps', path.join(ram.sub.temp, 'crash'));

app.commandLine.appendSwitch('disable-features', P.DISABLED_FEATURES.join(','));
for (const sw of [...P.SWITCHES, ...P.READER_SWITCHES]) {
  const eq = sw.indexOf('=');
  if (eq === -1) app.commandLine.appendSwitch(sw);
  else app.commandLine.appendSwitch(sw.slice(0, eq), sw.slice(eq + 1));
}
app.disableHardwareAcceleration();

const BOOKMARKS = B.storePath(REAL_CONFIG);
const OPEN_FILTERS = [
  { name: 'Books and text', extensions: ['pdf', 'epub', 'fb2', 'zip', 'odt', 'docx', 'rtf', 'mobi', 'azw3', 'azw', 'prc', 'cbz', 'txt', 'text', 'md', 'markdown', 'log', 'csv', 'tsv', 'json', 'xml', 'yaml', 'yml', 'ini', 'conf', 'nfo', 'srt'] },
  { name: 'All files', extensions: ['*'] },
];

const st = { win: null, book: null, marks: null, marksProblem: '', pibAddr: '', closing: false, cleaned: false, shelf: [], place: null, placeSent: 0, placeTimer: null, quitting: false, offer: '' };
const pib = PB.createClient();
const PLACE_EVERY_MS = 15000;

function cleanup() {
  if (st.cleaned) return;
  st.cleaned = true;
  st.book = null;
  R.removeRamDir(ram.dir);
  R.removeAfterExit(ram.dir);
}

function marks() {
  if (!st.marks) {
    const r = B.load(BOOKMARKS);
    st.marks = r.list;
    st.pibAddr = r.pibrary || '';
    st.marksProblem = r.problem;
  }
  return st.marks;
}

function setMarks(list) {
  B.save(BOOKMARKS, list, { pibrary: st.pibAddr });
  st.marks = list;
}

function setPibAddr(origin) {
  marks();
  if (st.pibAddr === origin) return '';
  const before = st.pibAddr;
  st.pibAddr = origin;
  try {
    B.save(BOOKMARKS, st.marks, { pibrary: origin });
  } catch {
    st.pibAddr = before;
    return 'the address could not be saved';
  }
  return '';
}

function marksView() {
  const hash = st.book ? st.book.hash : '';
  return {
    here: marks().filter((b) => b.hash === hash).sort((a, b) => a.at - b.at),
    others: marks().filter((b) => b.hash !== hash),
    problem: st.marksProblem,
  };
}

function lenOf(b) {
  return b.kind === 'pdf' ? b.length || 0 : b.text.length;
}

function layout(book, mode) {
  if (book.kind === 'pdf') return { blocks: [] };
  if (book.kind === 'rich' && (mode !== 'written' || book.comic)) return { blocks: book.blocks };
  if (mode === 'written' || book.kind === 'mono') return T.formatPlain(book.text);
  if (book.kind === 'markdown') return M.formatMarkdown(book.text);
  return T.formatProse(book.text);
}

function bookView(mode) {
  const b = st.book;
  if (!b) return null;
  const m = mode === 'written' ? 'written' : 'formatted';
  const out = layout(b, m);
  return { name: b.name, kind: b.kind, encoding: b.encoding, size: b.size, length: lenOf(b), mode: m, blocks: out.blocks, marks: marksView(), from: b.from ? 'pibrary' : 'file', title: b.title || '', comic: Boolean(b.comic) };
}

function readBook(file) {
  if (typeof file !== 'string' || !path.isAbsolute(file)) return { error: 'that is not a file path' };
  let stat;
  try {
    stat = fs.statSync(file);
  } catch {
    return { error: 'the file could not be found' };
  }
  if (!stat.isFile()) return { error: 'that is not a file' };
  if (stat.size > MAX_PDF_BYTES) return { error: `the file is larger than ${MAX_PDF_BYTES / 1024 / 1024} MB` };
  let buf;
  try {
    buf = fs.readFileSync(file);
  } catch {
    return { error: 'the file could not be read' };
  }
  return bookFromBuffer(buf, path.basename(file));
}

function bookFromBuffer(buf, fileName) {
  const name = B.baseName(fileName);
  const rich = buf.subarray(0, 1024).includes('%PDF-') ? null : F.readRich(buf, name);
  if (rich && rich.error) return { error: rich.error };
  if (rich) return { book: { name, kind: 'rich', format: rich.label, title: rich.title, comic: Boolean(rich.comic), encoding: rich.label, size: buf.length, hash: B.hashOf(buf), text: rich.text, blocks: rich.blocks } };
  if (buf.subarray(0, 1024).includes('%PDF-')) return { book: { name, kind: 'pdf', encoding: 'PDF', size: buf.length, hash: B.hashOf(buf), text: '', bytes: buf, length: 0 } };
  if (buf.length > F.MAX_RICH_BYTES) return { error: `a book larger than ${F.MAX_RICH_BYTES / 1024 / 1024} MB is not opened` };
  if (T.looksBinary(buf)) return { error: 'this is not a text file or a book Null Reader can read' };
  if (buf.length > T.MAX_BYTES) return { error: `a text file larger than ${T.MAX_BYTES / 1024 / 1024} MB is not opened` };
  const { text, encoding } = T.decode(buf);
  const kind = T.kindOfName(name) === 'unknown' ? 'prose' : T.kindOfName(name);
  return { book: { name, kind, encoding, size: buf.length, hash: B.hashOf(buf), text: T.normalize(text) } };
}

function setBook(book) {
  flushPlace();
  st.book = book;
  st.place = null;
}

function openPath(file, mode) {
  const r = readBook(file);
  if (r.error) return { error: r.error };
  setBook(r.book);
  return { view: bookView(mode) };
}

function flushPlace() {
  clearTimeout(st.placeTimer);
  st.placeTimer = null;
  const b = st.book;
  const p = st.place;
  if (!b || !b.from || !p || p.sent) return Promise.resolve();
  p.sent = true;
  st.placeSent = Date.now();
  return pib.savePlace(b.from, p.at, lenOf(b)).then((r) => {
    if (r && r.note) send('pib-note', r.note);
  }, () => {});
}

function notePlace(at) {
  const b = st.book;
  if (!b || !b.from) return;
  st.place = { at: Math.max(0, Math.min(lenOf(b), Math.floor(Number(at) || 0))), sent: false };
  if (st.placeTimer) return;
  const wait = Math.max(0, PLACE_EVERY_MS - (Date.now() - st.placeSent));
  st.placeTimer = setTimeout(() => {
    st.placeTimer = null;
    flushPlace();
  }, wait);
}

function shelfItem(kind, id) {
  return st.shelf.find((it) => it.kind === kind && it.id === id) || null;
}

async function fetchShelfBook(item) {
  const r = await pib.fetchBook(item, item.kind === 'pdf' ? MAX_PDF_BYTES : F.MAX_RICH_BYTES);
  if (r.error) return r;
  const got = bookFromBuffer(r.buf, item.name);
  if (got.error) return got;
  got.book.from = item;
  return got;
}

function fileFromArgv(argv, cwd) {
  const args = argv.slice(app.isPackaged ? 1 : 2);
  for (const a of args) {
    const s = String(a);
    if (!s || s.startsWith('-') || OF.isSchemeArg(s)) continue;
    const p = path.resolve(cwd || START_CWD, s.startsWith('file://') ? decodeURIComponent(new URL(s).pathname) : s);
    try {
      if (fs.statSync(p).isFile()) return p;
    } catch {
      continue;
    }
  }
  return '';
}

function offerFromArgv(argv) {
  return OF.offerFromArgv(argv.slice(app.isPackaged ? 1 : 2), (f) => {
    try {
      return fs.statSync(f).isFile();
    } catch {
      return false;
    }
  });
}

function offerFile(file) {
  st.offer = file;
  send('offer-file', path.basename(file).slice(0, 120));
}

function harden(ses) {
  ses.setSpellCheckerEnabled(false);
  ses.setSpellCheckerLanguages([]);
  ses.setPermissionRequestHandler((wc, perm, cb) => cb(false));
  ses.setPermissionCheckHandler(() => false);
  ses.setDevicePermissionHandler(() => false);
  ses.webRequest.onBeforeRequest((details, cb) => cb({ cancel: !P.localOnly(details.url) }));
}

function send(channel, payload) {
  if (st.win && !st.win.isDestroyed()) st.win.webContents.send(channel, payload);
}

ipcMain.handle('app-version', () => app.getVersion());
ipcMain.handle('open-dialog', async (e, mode) => {
  const r = await dialog.showOpenDialog(st.win, { title: 'Open a file', properties: ['openFile'], filters: OPEN_FILTERS });
  if (r.canceled || !r.filePaths.length) return { canceled: true };
  return openPath(r.filePaths[0], mode);
});

ipcMain.handle('open-path', (e, file, mode) => openPath(String(file || ''), mode));

ipcMain.handle('view', (e, mode) => ({ view: bookView(mode) }));

ipcMain.handle('marks', () => marksView());

ipcMain.handle('mark-add', (e, at, pct, label) => {
  if (!st.book) return { error: 'open a file first' };
  const r = B.add(marks(), { hash: st.book.hash, name: st.book.name, size: st.book.size, at: Math.max(0, Math.min(lenOf(st.book), Math.floor(Number(at) || 0))), pct, label });
  if (r.error) return { error: r.error, marks: marksView() };
  try {
    setMarks(r.list);
  } catch {
    return { error: 'the bookmarks file could not be written', marks: marksView() };
  }
  return { entry: r.entry, marks: marksView() };
});

ipcMain.handle('mark-remove', (e, id) => {
  try {
    setMarks(B.remove(marks(), String(id || '')));
  } catch {
    return { error: 'the bookmarks file could not be written', marks: marksView() };
  }
  return { marks: marksView() };
});

ipcMain.handle('mark-rename', (e, id, label) => {
  try {
    setMarks(B.rename(marks(), String(id || ''), label));
  } catch {
    return { error: 'the bookmarks file could not be written', marks: marksView() };
  }
  return { marks: marksView() };
});

ipcMain.handle('mark-go', async (e, id, mode) => {
  const m = marks().find((b) => b.id === String(id || ''));
  if (!m) return { error: 'that bookmark is gone' };
  if (st.book && st.book.hash === m.hash) return { at: m.at };
  const twins = st.shelf.filter((it) => it.kind === 'book' && it.text && it.size === m.size).slice(0, 3);
  for (const it of twins) {
    const got = await fetchShelfBook(it);
    if (got.book && got.book.hash === m.hash) {
      setBook(got.book);
      return { view: bookView(mode), at: m.at };
    }
  }
  const r = await dialog.showOpenDialog(st.win, { title: `Find "${m.name}"`, properties: ['openFile'], filters: OPEN_FILTERS });
  if (r.canceled || !r.filePaths.length) return { canceled: true };
  const got = readBook(r.filePaths[0]);
  if (got.error) return { error: got.error };
  if (got.book.hash !== m.hash) return { error: `that file is not the one bookmarked as "${m.name}" (its contents differ), so it was not opened` };
  setBook(got.book);
  return { view: bookView(mode), at: m.at };
});

ipcMain.handle('pib-state', () => {
  marks();
  return { saved: st.pibAddr, origin: pib.state().origin };
});

ipcMain.handle('pib-connect', async (e, address, password) => {
  const r = await pib.connect(String(address || ''), String(password || ''));
  if (r.error) return { error: r.error };
  const note = setPibAddr(r.origin);
  const shelf = await pib.shelf();
  st.shelf = shelf.items || [];
  return { origin: r.origin, shelf, note };
});

ipcMain.handle('pib-shelf', async () => {
  const shelf = await pib.shelf();
  if (shelf.relogin) pib.disconnect();
  st.shelf = shelf.items || st.shelf;
  return { origin: pib.state().origin, shelf };
});

ipcMain.handle('pib-open', async (e, kind, id, mode) => {
  const item = shelfItem(String(kind || ''), String(id || ''));
  if (!item) return { error: 'that book is no longer on the shelf; refresh the list' };
  if (!item.text) return { error: 'this kind of book opens in a later version of Null Reader' };
  const got = await fetchShelfBook(item);
  if (got.error) return { error: got.error };
  setBook(got.book);
  const frac = pib.placeOf(item, 1000000) / 1000000;
  const at = got.book.kind === 'pdf' ? 0 : Math.round(Math.max(0, frac) * lenOf(got.book));
  return { view: bookView(mode), at, frac: frac > 0 ? frac : 0, resumed: frac > 0 };
});

ipcMain.handle('pdf-data', () => {
  const b = st.book;
  if (!b || b.kind !== 'pdf') return null;
  return new Uint8Array(b.bytes);
});

ipcMain.handle('pdf-pages', (e, pages) => {
  const b = st.book;
  const n = Math.floor(Number(pages));
  if (!b || b.kind !== 'pdf' || !(n > 0) || n > 100000) return 0;
  b.length = n * PDF_UNIT;
  process.stderr.write(`pdf-ready ${n}\n`);
  return b.length;
});

ipcMain.handle('pdf-asset', (e, kind, filename) => {
  const dir = ASSET_DIRS[String(kind)];
  const name = String(filename || '');
  if (!dir || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$/.test(name)) return null;
  const file = path.join(VENDOR, dir, name);
  try {
    const st2 = fs.statSync(file);
    if (!st2.isFile() || st2.size > 16 * 1024 * 1024) return null;
    return new Uint8Array(fs.readFileSync(file));
  } catch {
    return null;
  }
});

ipcMain.handle('pib-place', (e, at) => {
  notePlace(at);
  return true;
});

ipcMain.handle('pib-disconnect', () => {
  flushPlace();
  pib.disconnect();
  st.shelf = [];
  return { saved: st.pibAddr };
});

ipcMain.handle('pib-forget', () => {
  const note = setPibAddr('');
  return { saved: st.pibAddr, note };
});

const launcherNow = LN.launcherEnv({ packaged: app.isPackaged, env: process.env, home: REAL_HOME });
const winLauncher = IS_WIN ? WL.winLauncher({ app, shell, env: process.env, real: { ...REAL_WIN, desktop: REAL_DESKTOP } }) : null;
const launcherStatusNow = () => (winLauncher ? { ...winLauncher.status(), win: true } : LN.launcherStatus(launcherNow.launcherPaths(), launcherNow.runningAppImage(), app.getVersion()));
ipcMain.handle('offer-open', (e, mode) => {
  const f = st.offer;
  st.offer = '';
  if (!f) return { canceled: true };
  return openPath(f, mode);
});
ipcMain.handle('offer-ignore', () => {
  st.offer = '';
  return true;
});
ipcMain.handle('launcher-status', () => launcherStatusNow());
ipcMain.handle('launcher-install', () => {
  let r;
  try {
    let icon = null;
    try {
      icon = fs.readFileSync(path.join(__dirname, '..', 'ui', 'icon.png'));
    } catch {
      icon = null;
    }
    r = winLauncher ? winLauncher.install() : LN.installLauncher({ paths: launcherNow.launcherPaths(), running: launcherNow.runningAppImage(), iconPng: icon, version: app.getVersion() });
  } catch (err) {
    return { error: `The launcher could not be added (${err && err.code ? err.code : 'error'}).` };
  }
  if (r.error) return { error: r.error };
  return { ok: true, message: r.shortcut ? 'Added Null Reader to the app menu and the desktop.' : 'Added Null Reader to the app menu.', status: launcherStatusNow() };
});
ipcMain.handle('launcher-remove', () => {
  if (winLauncher) winLauncher.remove();
  else LN.removeLauncher({ paths: launcherNow.launcherPaths() });
  return { ok: true, message: 'Removed Null Reader from the app menu and the desktop.', status: launcherStatusNow() };
});
ipcMain.handle('clear-clipboard', () => {
  clipboard.clear();
  return true;
});
let awakeId = -1;
ipcMain.handle('awake', (e, on) => {
  if (on && awakeId < 0) awakeId = powerSaveBlocker.start('prevent-display-sleep');
  if (!on && awakeId >= 0) {
    powerSaveBlocker.stop(awakeId);
    awakeId = -1;
  }
  return awakeId >= 0;
});
ipcMain.handle('close-book', () => {
  setBook(null);
  return { marks: marksView() };
});

function createWindow(first, offered) {
  const work = screen.getPrimaryDisplay().workAreaSize;
  st.win = new BrowserWindow({
    width: Math.min(1100, work.width),
    height: Math.min(820, work.height),
    minWidth: Math.min(560, work.width),
    minHeight: Math.min(400, work.height),
    title: 'Null Reader',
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
      navigateOnDragDrop: false,
    },
  });
  st.win.webContents.on('will-navigate', (e) => e.preventDefault());
  st.win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  st.win.webContents.once('did-finish-load', () => {
    process.stderr.write('shell-ready\n');
    if (first) send('open-file', first);
    if (offered) offerFile(offered);
  });
  st.win.on('closed', () => {
    st.win = null;
  });
  st.win.loadFile(path.join(__dirname, '..', 'ui', 'index.html'));
}

app.on('web-contents-created', (e, contents) => {
  contents.on('will-attach-webview', (ev) => ev.preventDefault());
  contents.on('will-navigate', (ev) => ev.preventDefault());
  contents.setWindowOpenHandler(() => ({ action: 'deny' }));
});

for (const sig of ['SIGINT', 'SIGTERM', 'SIGHUP']) {
  process.on(sig, () => {
    app.quit();
    setTimeout(() => {
      cleanup();
      process.exit(0);
    }, 3000).unref();
  });
}

const primary = app.requestSingleInstanceLock();
if (!primary) {
  cleanup();
  app.exit(0);
} else {
  app.on('second-instance', (e, argv, cwd) => {
    if (!st.win) return;
    if (st.win.isMinimized()) st.win.restore();
    st.win.focus();
    const f = fileFromArgv(argv, cwd);
    if (f) send('open-file', f);
    const o = offerFromArgv(argv);
    if (o) offerFile(o);
  });

  app.whenReady().then(() => {
    Menu.setApplicationMenu(null);
    harden(session.defaultSession);
    createWindow(fileFromArgv(process.argv, START_CWD), offerFromArgv(process.argv));
  });

  app.on('window-all-closed', () => app.quit());
  app.on('before-quit', (e) => {
    if (st.quitting || !st.book || !st.book.from || !st.place || st.place.sent) return;
    e.preventDefault();
    st.quitting = true;
    const done = () => app.quit();
    Promise.race([flushPlace(), new Promise((r) => setTimeout(r, 2000))]).then(done, done);
  });
  app.on('quit', cleanup);
  process.on('exit', cleanup);
}
