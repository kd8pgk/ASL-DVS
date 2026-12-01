const path = require('node:path');
const fs = require('node:fs');
const os = require('node:os');
const { app, BrowserWindow, Menu, ipcMain, session, dialog, screen } = require('electron');
const P = require('./policy');
const R = require('./ram');
const T = require('./text');
const M = require('./markdown');
const B = require('./bookmarks');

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

process.env.NULLREADER_REAL_HOME = REAL_HOME;
process.env.NULLREADER_REAL_CONFIG = REAL_CONFIG;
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
  { name: 'Text and Markdown', extensions: ['txt', 'text', 'md', 'markdown', 'log', 'csv', 'tsv', 'json', 'xml', 'yaml', 'yml', 'ini', 'conf', 'nfo', 'srt'] },
  { name: 'All files', extensions: ['*'] },
];

const st = { win: null, book: null, marks: null, marksProblem: '', closing: false, cleaned: false };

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
    st.marksProblem = r.problem;
  }
  return st.marks;
}

function setMarks(list) {
  B.save(BOOKMARKS, list);
  st.marks = list;
}

function marksView() {
  const hash = st.book ? st.book.hash : '';
  return {
    here: marks().filter((b) => b.hash === hash).sort((a, b) => a.at - b.at),
    others: marks().filter((b) => b.hash !== hash),
    problem: st.marksProblem,
  };
}

function layout(book, mode) {
  if (mode === 'written' || book.kind === 'mono') return T.formatPlain(book.text);
  if (book.kind === 'markdown') return M.formatMarkdown(book.text);
  return T.formatProse(book.text);
}

function bookView(mode) {
  const b = st.book;
  if (!b) return null;
  const m = mode === 'written' ? 'written' : 'formatted';
  const out = layout(b, m);
  return { name: b.name, kind: b.kind, encoding: b.encoding, size: b.size, length: b.text.length, mode: m, blocks: out.blocks, marks: marksView() };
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
  if (stat.size > T.MAX_BYTES) return { error: `the file is larger than ${T.MAX_BYTES / 1024 / 1024} MB` };
  let buf;
  try {
    buf = fs.readFileSync(file);
  } catch {
    return { error: 'the file could not be read' };
  }
  if (T.looksBinary(buf)) return { error: 'this is not a text file; PDF and EPUB come in a later version' };
  const { text, encoding } = T.decode(buf);
  const name = B.baseName(path.basename(file));
  const kind = T.kindOfName(name) === 'unknown' ? 'prose' : T.kindOfName(name);
  return { book: { name, kind, encoding, size: buf.length, hash: B.hashOf(buf), text: T.normalize(text) } };
}

function openPath(file, mode) {
  const r = readBook(file);
  if (r.error) return { error: r.error };
  st.book = r.book;
  return { view: bookView(mode) };
}

function fileFromArgv(argv, cwd) {
  const args = argv.slice(app.isPackaged ? 1 : 2);
  for (const a of args) {
    const s = String(a);
    if (!s || s.startsWith('-')) continue;
    const p = path.resolve(cwd || START_CWD, s.startsWith('file://') ? decodeURIComponent(new URL(s).pathname) : s);
    try {
      if (fs.statSync(p).isFile()) return p;
    } catch {
      continue;
    }
  }
  return '';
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
  const r = B.add(marks(), { hash: st.book.hash, name: st.book.name, size: st.book.size, at: Math.max(0, Math.min(st.book.text.length, Math.floor(Number(at) || 0))), pct, label });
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
  const r = await dialog.showOpenDialog(st.win, { title: `Find "${m.name}"`, properties: ['openFile'], filters: OPEN_FILTERS });
  if (r.canceled || !r.filePaths.length) return { canceled: true };
  const got = readBook(r.filePaths[0]);
  if (got.error) return { error: got.error };
  if (got.book.hash !== m.hash) return { error: `that file is not the one bookmarked as "${m.name}" (its contents differ), so it was not opened` };
  st.book = got.book;
  return { view: bookView(mode), at: m.at };
});

ipcMain.handle('close-book', () => {
  st.book = null;
  return { marks: marksView() };
});

function createWindow(first) {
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
  });

  app.whenReady().then(() => {
    Menu.setApplicationMenu(null);
    harden(session.defaultSession);
    createWindow(fileFromArgv(process.argv, START_CWD));
  });

  app.on('window-all-closed', () => app.quit());
  app.on('quit', cleanup);
  process.on('exit', cleanup);
}
