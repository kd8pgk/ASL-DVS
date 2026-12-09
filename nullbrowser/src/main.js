const path = require('node:path');
const fs = require('node:fs');
const crypto = require('node:crypto');
const os = require('node:os');
const { app, BrowserWindow, WebContentsView, Menu, ipcMain, session, screen, shell, dialog, net, protocol, clipboard } = require('electron');
const P = require('./policy');
const R = require('./ram');
const B = require('./bookmarks');
const W = require('./watchdog');
const S = require('./slow');
const SH = require('./shot');
const T = require('./tabs');
const HO = require('./handoff');

const REAL_HOME = R.realHome(process.env, os.homedir());

app.setName('Null Browser');
protocol.registerSchemesAsPrivileged([{ scheme: S.SCHEME, privileges: { standard: true, secure: true, corsEnabled: true, supportFetchAPI: true } }]);

if (app.isPackaged) {
  const bad = P.unsafeSwitches(process.argv.slice(1));
  if (bad.length) {
    process.stderr.write(`Refused: --${bad.join(', --')} is not allowed in this build.\n`);
    app.exit(2);
  }
}

const base = R.ramBase(app.isPackaged ? '' : process.env.NULLBROWSER_RAM_BASE || '');
R.rammaidSweep(base.dir);
const preDir = R.prelaunchDir(process.env.NULLBROWSER_PRELAUNCH_DIR);
const ram = preDir ? R.adoptRamDir(preDir) : R.createRamDir(base.dir);

const IS_WIN = process.platform === 'win32';
const REAL_WIN = R.winOriginals(process.env);
const REAL_DESKTOP = IS_WIN ? app.getPath('desktop') : '';

process.env.NULLBROWSER_REAL_HOME = REAL_HOME;
if (IS_WIN) {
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

const fastJs = process.argv.slice(1).includes(P.FAST_JS_ARG);

app.commandLine.appendSwitch('disable-features', P.DISABLED_FEATURES.join(','));
for (const sw of P.SWITCHES) {
  const eq = sw.indexOf('=');
  if (eq === -1) app.commandLine.appendSwitch(sw);
  else app.commandLine.appendSwitch(sw.slice(0, eq), sw.slice(eq + 1));
}
if (!fastJs) app.commandLine.appendSwitch('js-flags', P.JS_FLAGS);
app.disableHardwareAcceleration();

const { st } = require('./state');
const OF = require('./offer');
const GT = require('./gate');
const shared = require('./ctx');
const { makeShot, answerShot } = require('./screenshot');
const LN = require('./launcher');
const WL = require('./winlauncher');
const PG = require('./popguard');
const PV = require('./viewmain');
const { hardenShell, pageLang, fingerprint, showFingerprint, topUrlOf, litterbugRequest, thirdParty } = require('./network');
const { line, meter, starts, served, ahead, own, pageId, slowActive, lineState, lineChanged, serve, resetLine, clearAhead, stopImages, holdImage, pump, onReport, setLine, lineErrored, tellPage } = require('./slowline');
const SC = require('./siteclear');
const MD = require('./media');

const TOOLBAR = 74;
const BAR = 34;
const GESTURE_MS = 1000;
const LITTERBUG_MS = 3000;
const STUCK_MS = 2000;
const MAX_LITTERBUGS = 3;

const clipGate = GT.createGate();
const linkGate = GT.createGate();

const siteOrigins = SC.createSiteOrigins();

let cleanerStarted = false;

function rammaid() {
  R.rammaidRemove(ram.dir);
  if (!cleanerStarted) {
    cleanerStarted = true;
    R.rammaidAfterExit(ram.dir);
  }
}

function alive() {
  return st.win && !st.win.isDestroyed();
}

function pageUrl() {
  if (!st.view || st.view.webContents.isDestroyed()) return '';
  const u = st.view.webContents.getURL();
  return u === 'about:blank' ? '' : u;
}

function displayUrl() {
  const u = pageUrl();
  const tab = st.activeTab;
  if (tab && tab.kind === 'image' && u.startsWith('nbimg:')) return tab.src;
  return u;
}

function tabUrl(tab) {
  if (tab.pending) return tab.pending;
  const wc = tab.view.webContents;
  if (wc.isDestroyed()) return '';
  const u = wc.getURL();
  if (u === 'about:blank') return '';
  if (tab.kind === 'image' && u.startsWith('nbimg:')) return tab.src;
  return u;
}

function tabsState() {
  return st.tabs.map((tab) => {
    const wc = tab.view.webContents;
    const url = tabUrl(tab);
    return {
      id: tab.id,
      active: tab === st.activeTab,
      label: T.tabLabel({ title: wc.isDestroyed() || tab.pending ? '' : wc.getTitle(), url, kind: tab.kind }),
      full: url,
      image: tab.kind === 'image',
      loading: !wc.isDestroyed() && wc.isLoading(),
    };
  });
}

function state() {
  const wc = st.view && !st.view.webContents.isDestroyed() ? st.view.webContents : null;
  const url = displayUrl();
  return {
    url,
    tabs: tabsState(),
    title: wc && url ? wc.getTitle() : '',
    canBack: Boolean(wc && wc.navigationHistory.canGoBack()),
    canForward: Boolean(wc && wc.navigationHistory.canGoForward()),
    loading: Boolean(wc && wc.isLoading()),
    secure: url.startsWith('https:') && !st.error,
    insecure: url.startsWith('http:'),
    blank: !url && !st.error,
    error: st.error,
    notice: st.notice,
    ask: st.pendingFile ? { id: st.pendingFile.id, text: st.pendingFile.text } : null,
    popup: st.blockedSite && !st.allowedSites.has(st.blockedSite) ? st.blockedSite : '',
    allowed: st.allowedSites.has(P.siteOf(P.hostOf(url))),
    ram: base.ram,
    bookmarks: st.bookmarks.map(({ id, url: u, title }) => ({ id, url: u, title })),
    fastJs,
    jsAsk: st.pendingJs,
    leave: st.pendingLeave ? { id: st.pendingLeave.id, text: st.pendingLeave.text } : null,
    ext: st.pendingExternal ? { id: st.pendingExternal.id, url: st.pendingExternal.url, host: st.pendingExternal.host } : null,
    line: lineState(),
    shot: st.pendingShot ? { text: st.pendingShot.text, busy: st.pendingShot.busy } : null,
    pop: PG.popState(),
    view: PV.viewState(),
    gates: { clip: clipGate.armed(), links: linkGate.armed() },
    media: st.activeTab && st.activeTab.media ? st.activeTab.media.size() : 0,
  };
}

function lineRows(l) {
  return (l.active && (l.busy || l.retrying)) || l.ahead ? 1 : 0;
}

function bars() {
  const s = state();
  return (s.notice ? 1 : 0) + (s.ask || s.shot ? 1 : 0) + (s.popup ? 1 : 0) + (s.ext ? 1 : 0) + lineRows(s.line) + (s.gates.clip || s.gates.links ? 1 : 0) + (st.tabs.length > 1 ? 1 : 0);
}

function layout() {
  if (!alive() || !st.view) return;
  const [w, h] = st.win.getContentSize();
  const top = Math.max(TOOLBAR + BAR * bars(), st.panelSpace);
  st.view.setBounds({ x: 0, y: top, width: w, height: Math.max(0, h - top) });
  st.view.setVisible(Boolean(pageUrl()) && !st.error);
}

function push() {
  layout();
  if (alive()) st.win.webContents.send('state', state());
}

function say(text) {
  st.notice = text;
  push();
  setTimeout(() => {
    if (st.notice === text) {
      st.notice = '';
      push();
    }
  }, 6000);
}

function tabOfContents(id) {
  if (id === undefined || id === null) return null;
  return st.tabs.find((t) => !t.view.webContents.isDestroyed() && t.view.webContents.id === id) || null;
}

function purgeSite(site, leaving, stays = false) {
  if (!site || !st.ses) return;
  const origins = SC.siteOrigins(site, stays ? siteOrigins.peek(site) : siteOrigins.take(site), P.originOf(leaving));
  st.ses.clearData({ origins, originMatchingMode: 'third-parties-included' }).catch(() => {});
  st.ses.cookies.get({}).then((list) => {
    for (const c of list) {
      if (SC.cookieMatchesSite(c, site)) st.ses.cookies.remove(SC.cookieUrl(c), c.name).catch(() => {});
    }
  }).catch(() => {});
  st.ses.clearCache().catch(() => {});
}

function purgeIfSiteChanged(tab, nextUrl) {
  const leaving = tabUrl(tab);
  if (!leaving || leaving.startsWith('nbimg:')) return;
  const leavingSite = P.siteOf(P.hostOf(leaving));
  const nextSite = P.siteOf(P.hostOf(nextUrl));
  if (!leavingSite || leavingSite === nextSite) return;
  if (tab === st.activeTab) clearAhead();
  if (st.allowedSites.has(leavingSite)) return;
  if (T.othersHoldSite(st.tabs.map((t) => ({ id: t.id, url: tabUrl(t) })), tab.id, leavingSite)) return;
  purgeSite(leavingSite, leaving);
}

function wipeAll() {
  PG.resetRun();
  gatesOff();
  resetLine();
  clearAhead();
  st.allowHttp.clear();
  st.upgraded.clear();
  st.trusted.clear();
  st.allowedSites.clear();
  st.blockedSite = '';
  st.nextPopup = '';
  st.pendingCert = null;
  st.error = null;
  st.pendingFile = null;
  for (const tab of st.tabs) if (tab.media) tab.media.clear();
  for (const name of fs.readdirSync(ram.sub.files)) {
    if (name === 'quarantine') continue;
    try {
      fs.rmSync(path.join(ram.sub.files, name), { recursive: true, force: true });
    } catch {}
  }
  st.watchdog = W.createWatchdog({ onFlag: watchdogFlag });
  st.pendingLeave = null;
  siteOrigins.clear();
  if (st.ses) {
    st.ses.clearStorageData().catch(() => {});
    st.ses.clearCache().catch(() => {});
    st.ses.clearAuthCache().catch(() => {});
    st.ses.clearHostResolverCache().catch(() => {});
  }
  for (const tab of st.tabs.slice()) {
    if (tab === st.activeTab) continue;
    if (tab.image) PV.dropTabImage(tab.image);
    st.tabs.splice(st.tabs.indexOf(tab), 1);
    try {
      st.win.contentView.removeChildView(tab.view);
    } catch {}
    if (!tab.view.webContents.isDestroyed()) tab.view.webContents.close();
  }
  st.tabImages.clear();
  if (st.activeTab) {
    st.activeTab.kind = 'page';
    st.activeTab.src = '';
    st.activeTab.image = '';
    st.activeTab.pendingImage = false;
    st.activeTab.pending = '';
  }
  if (st.view && !st.view.webContents.isDestroyed()) st.view.webContents.loadURL('about:blank').catch(() => {});
  say('Cleared: this run\'s pages and tabs, cookies, storage, cache, sign-ins, allowed sites and what was waiting to be sent. Kept: bookmarks and quarantined screenshots.');
}

function watchdogFlag(site, reason) {
  if (!site || st.allowedSites.has(site)) return;
  const hit = st.tabs.map((t) => tabUrl(t)).find((u) => P.siteOf(P.hostOf(u)) === site);
  purgeSite(site, hit || pageUrl(), true);
  say(`Watchdog: ${site} ${reason}, so it was cleared.`);
}

st.watchdog = W.createWatchdog({ onFlag: watchdogFlag });

const CPU_CORES = Math.max(os.cpus().length, 1);

function watchdogCpuPoll() {
  const metrics = app.getAppMetrics();
  const idle = Date.now() - st.lastInput > W.CPU_IDLE_MS;
  const bySite = new Map();
  for (const tab of st.tabs) {
    const wc = tab.view.webContents;
    if (wc.isDestroyed() || tab.pending || tab.pendingImage) continue;
    const m = metrics.find((x) => x.pid === wc.getOSProcessId());
    if (!m) continue;
    const site = P.siteOf(P.hostOf(tabUrl(tab)));
    bySite.set(site, Math.max(bySite.get(site) || 0, m.cpu.percentCPUUsage * CPU_CORES));
  }
  for (const [site, percent] of bySite) st.watchdog.noteCpu(site, idle, percent);
}

function readUserDirs() {
  try {
    return fs.readFileSync(path.join(REAL_HOME, '.config', 'user-dirs.dirs'), 'utf8');
  } catch {
    return '';
  }
}

function hardenPage(s) {
  s.setPermissionRequestHandler((wc, permission, callback) => callback(false));
  s.setPermissionCheckHandler(() => false);
  s.setDevicePermissionHandler(() => false);
  s.setSpellCheckerEnabled(false);
  s.setSpellCheckerLanguages([]);
  s.setUserAgent(P.chromiumUserAgent(s.getUserAgent()), pageLang());
  s.on('will-download', offerDownload);
  s.webRequest.onBeforeRequest((details, callback) => {
    if (litterbugRequest(details)) return callback({ cancel: true });
    if (details.url.startsWith(`${S.SCHEME}://`)) return callback({});
    if (details.resourceType !== 'mainFrame') {
      const hit = PG.blockedBy(P.hostOf(details.url));
      if (hit) {
        PG.noteBlocked(hit);
        return callback({ cancel: true });
      }
    }
    if (details.url !== 'about:blank' && !P.allowSubresource(details.url)) return callback({ cancel: true });
    if (details.resourceType === 'mainFrame') {
      const up = P.httpsUpgrade(details.url, st.allowHttp);
      if (up) {
        st.upgraded.add(up);
        return callback({ redirectURL: up });
      }
    } else if (!(details.webContentsId === undefined && own.has(details.url))) {
      st.watchdog.noteSubresource(P.siteOf(P.hostOf(topUrlOf(details))), P.hostOf(details.url));
    }
    if (details.resourceType === 'mainFrame' || details.resourceType === 'subFrame') siteOrigins.note(details.url);
    const bgTab = details.resourceType !== 'mainFrame' && details.webContentsId !== pageId() ? tabOfContents(details.webContentsId) : null;
    if (bgTab) {
      const type = details.resourceType;
      if (type === 'image' && (!line.images || slowActive())) {
        bgTab.missedImages = true;
        return callback({ cancel: true });
      }
      if (slowActive() && (type === 'font' || type === 'ping')) return callback({ cancel: true });
    }
    if (details.webContentsId === pageId() && details.resourceType !== 'mainFrame') {
      const type = details.resourceType;
      if (type === 'image' && !line.images) return callback({ cancel: true });
      if (type === 'image' && ahead.has(details.url)) return callback({ redirectURL: serve(ahead.get(details.url)) });
      if (slowActive()) {
        if (type === 'font' || type === 'ping') return callback({ cancel: true });
        if (type === 'image' && details.method === 'GET' && /^https?:/i.test(details.url)) return holdImage(details, callback);
      }
    }
    if (details.webContentsId === pageId()) starts.set(details.id, Date.now());
    return callback({});
  });
  s.webRequest.onBeforeSendHeaders((details, callback) => {
    const page = details.webContentsId === pageId() || Boolean(tabOfContents(details.webContentsId));
    if (page && details.resourceType !== 'mainFrame' && slowActive() && S.isPrefetch(details.requestHeaders)) return callback({ cancel: true });
    const strip = thirdParty(details);
    const addSave = line.saveData && (page || details.webContentsId === undefined);
    const minimal = P.minimalRequestHeaders(details.requestHeaders, details.url, pageLang());
    if (!strip && !addSave && !minimal.changed) return callback({});
    const requestHeaders = {};
    for (const [k, v] of Object.entries(minimal.headers)) if (!(strip && k.toLowerCase() === 'cookie')) requestHeaders[k] = v;
    if (addSave) requestHeaders['Save-Data'] = 'on';
    return callback({ requestHeaders });
  });
  s.webRequest.onResponseStarted((details) => {
    const t = starts.get(details.id);
    if (t === undefined || details.fromCache) return;
    meter.wait(Date.now() - t);
    lineChanged();
  });
  s.webRequest.onCompleted((details) => {
    const t = starts.get(details.id);
    starts.delete(details.id);
    if (t === undefined || details.fromCache) return;
    const len = Number(S.header(details.responseHeaders, 'content-length'));
    if (len > 0) {
      meter.transfer(len, Date.now() - t);
      lineChanged();
    }
    if (details.resourceType === 'mainFrame' || details.resourceType === 'image') setImmediate(pump);
  });
  s.webRequest.onErrorOccurred(lineErrored);
  s.webRequest.onHeadersReceived((details, callback) => {
    noteMedia(details);
    const doc = details.resourceType === 'mainFrame' || details.resourceType === 'subFrame';
    const asks = P.dropHintAsks(details.responseHeaders);
    if (asks) details = { ...details, responseHeaders: asks };
    const csp = doc ? S.cspHeaders(details.responseHeaders) : null;
    if (csp) details = { ...details, responseHeaders: csp };
    let headers = csp || asks;
    if (doc) {
      const viewed = PV.headersFor(headers || details.responseHeaders);
      if (viewed) headers = viewed;
    }
    if (details.resourceType === 'mainFrame' && details.statusCode >= 200 && details.statusCode < 300) {
      const ct = Object.entries(details.responseHeaders || {}).find(([k]) => k.toLowerCase() === 'content-type');
      if (OF.kindOfMime(ct ? [].concat(ct[1])[0] : '')) {
        headers = {};
        for (const [k, v] of Object.entries(details.responseHeaders)) if (k.toLowerCase() !== 'content-disposition') headers[k] = v;
        const name = OF.safeName(decodeURIComponent((new URL(details.url).pathname.split('/').pop() || 'file')));
        headers['Content-Disposition'] = [`attachment; filename="${name}"`];
      }
    }
    if (!thirdParty(details)) return callback(headers ? { responseHeaders: headers } : {});
    if (headers) {
      const r0 = P.stripCookieHeaders(headers);
      return callback({ responseHeaders: r0.headers });
    }
    const r = P.stripCookieHeaders(details.responseHeaders);
    return callback(r.removed ? { responseHeaders: r.headers } : {});
  });
}

function unstick(redo) {
  const wc = st.view.webContents;
  const id = ++st.leaving;
  const seen = st.commits;
  let answered = false;
  const frame = wc.mainFrame;
  if (!frame) return;
  frame.executeJavaScript('1').then(() => { answered = true; }, () => { answered = true; });
  setTimeout(() => {
      if (answered || id !== st.leaving || seen !== st.commits || wc.isDestroyed() || wc.isCrashed()) return;
      st.unsticking = redo;
    wc.forcefullyCrashRenderer();
  }, STUCK_MS).unref();
}

function askLeave(url) {
  const from = pageUrl();
  if (from.startsWith('nbimg:') || !P.leavesPage(from, url)) return false;
  const leaving = P.siteOf(P.hostOf(from));
  const target = P.hostOf(url);
  const hit = PG.blockedBy(target);
  if (hit) {
    PG.logPop('leave', leaving, target, 'blocked');
    PG.noteBlocked(hit);
    say(`Blocked a jump to ${target} (it is on your block list).`);
    return true;
  }
  PG.logPop('leave', leaving, target, 'asked');
  const cleared = st.allowedSites.has(leaving) ? '' : ' Its cookies and storage are cleared.';
  st.leaveSeq += 1;
  st.pendingLeave = { id: st.leaveSeq, url, text: `Leave ${P.hostOf(from)} for ${P.hostOf(url)}?${cleared}` };
  push();
  return true;
}

function load(url) {
  st.pendingLeave = null;
  st.error = null;
  st.pendingCert = null;
  st.view.webContents.loadURL(url).catch(() => {});
  unstick(() => st.view.webContents.loadURL(url).catch(() => {}));
  push();
}

const LINKS_OFF = 'Links are off. Open the menu and tap Links, then tap the link.';
let clipWas = false;
let linksWas = false;

function clearClipboard() {
  try {
    clipboard.clear();
  } catch {}
}

function gateChanged() {
  const c = clipGate.armed();
  const wasClip = clipWas;
  clipWas = c;
  linksWas = linkGate.armed();
  if (wasClip && !c) clearClipboard();
  push();
}

function gatesOff() {
  clipGate.disarm();
  linkGate.disarm();
  gateChanged();
}

function gateWatch() {
  if (clipGate.armed() !== clipWas || linkGate.armed() !== linksWas) gateChanged();
}

function openPath(file, what) {
  if (!app.isPackaged && process.env.NULLBROWSER_OPEN_LOG) {
    fs.appendFileSync(process.env.NULLBROWSER_OPEN_LOG, `${file}\n`);
    return;
  }
  shell.openPath(file).then((err) => {
    if (err) say(`No app on this computer could open ${what || path.basename(file)}.`);
  });
}

function offerDownload(event, item) {
  const chain = item.getURLChain();
  const url = chain.length ? chain[chain.length - 1] : item.getURL();
  const name = OF.safeName(item.getFilename());
  item.cancel();
  if (st.pendingFile || st.pendingShot) {
    say('Answer the question about the other file first.');
    return;
  }
  if (!/^https?:\/\//i.test(url) || url.length > 4096) {
    say('This file is made by the page itself, so it cannot be sent to Null Downloader.');
    return;
  }
  st.fileSeq += 1;
  st.pendingFile = { id: st.fileSeq, url, name, text: OF.question(name, P.hostOf(url)) };
  push();
}

function clipKey(input) {
  if (input.type !== 'keyDown' && input.type !== 'rawKeyDown' && input.type !== 'char') return false;
  const k = String(input.key).toLowerCase();
  if ((input.control || input.meta) && (k === 'c' || k === 'x' || k === 'v' || k === 'insert')) return true;
  return Boolean(input.shift) && (k === 'insert' || k === 'delete');
}

function noClipKeys(event, input) {
  if (clipKey(input) && !clipGate.armed()) event.preventDefault();
}

function onKey(event, input) {
  if (input.type === 'mouseDown' || input.type === 'keyDown') st.lastInput = Date.now();
  if (clipKey(input)) {
    if (!clipGate.armed()) event.preventDefault();
    return;
  }
  if (input.type !== 'keyDown') return;
  const k = String(input.key).toLowerCase();
  let act = null;
  if ((input.control || input.meta) && k === 'l') act = () => alive() && st.win.webContents.send('focus-address');
  else if ((input.control || input.meta) && k === 'r') act = () => (st.error ? retry() : st.view.webContents.reload());
  else if (input.alt && k === 'arrowleft') act = () => st.view.webContents.navigationHistory.goBack();
  else if (input.alt && k === 'arrowright') act = () => st.view.webContents.navigationHistory.goForward();
  else if (k === 'escape') act = () => st.view.webContents.stop();
  else if ((input.control || input.meta) && k === 'w') act = () => closeTab(st.activeTab);
  else if (input.control && k === 'tab') act = () => cycleTab(input.shift ? -1 : 1);
  if (!act) return;
  event.preventDefault();
  setImmediate(act);
}

function cycleTab(dir) {
  if (st.tabs.length < 2) return;
  const i = st.tabs.indexOf(st.activeTab);
  activate(st.tabs[(i + dir + st.tabs.length) % st.tabs.length]);
}

function retry() {
  const last = st.error && st.error.url;
  if (last) load(last);
  else st.view.webContents.reload();
}

function createTab(init = {}) {
  const tab = {
    id: 0,
    view: null,
    kind: 'page',
    src: '',
    pending: '',
    viewMark: 0,
    image: '',
    pendingImage: false,
    s: { error: null, pendingCert: null, pendingLeave: null, blockedSite: '' },
    media: MD.createList(),
  };
  st.tabSeq += 1;
  tab.id = st.tabSeq;
  const view = new WebContentsView({
    webPreferences: {
      session: st.ses,
      sandbox: true,
      contextIsolation: true,
      nodeIntegration: false,
      webviewTag: false,
      spellcheck: false,
      plugins: false,
      safeDialogs: true,
      navigateOnDragDrop: false,
      nodeIntegrationInSubFrames: true,
    },
  });
  tab.view = view;
  st.tabs.push(tab);
  view.setVisible(false);
  st.win.contentView.addChildView(view);
  const wc = view.webContents;
  const mine = () => st.view === view;
  const slot = () => (mine() ? st : tab.s);
  wc.setWebRTCIPHandlingPolicy('disable_non_proxied_udp');
  wc.on('will-prevent-unload', (ev) => ev.preventDefault());
  wc.on('before-input-event', onKey);
  wc.on('input-event', (ev, input) => {
    if (input && (input.type === 'mouseDown' || input.type === 'keyDown')) st.lastInput = Date.now();
    if (input && input.type === 'mouseUp' && input.button === 'right' && mine()) rightClickFallback(wc, input.x, input.y);
  });
  for (const ev of ['did-start-loading', 'did-stop-loading', 'did-navigate', 'did-navigate-in-page', 'page-title-updated']) wc.on(ev, push);
  wc.on('did-stop-loading', () => {
    if (!mine()) return;
    setImmediate(pump);
  });
  wc.on('did-finish-load', () => {
    if (mine()) PV.apply();
  });
  wc.on('did-start-navigation', (ev, url, isInPlace, isMainFrame) => {
    if (isMainFrame && !isInPlace) {
      const s = slot();
      s.pendingLeave = null;
      purgeIfSiteChanged(tab, url);
      tab.media.clear();
      if (!String(url).startsWith('nbimg:')) tab.kind = 'page';
      if (mine()) {
        PG.resetPage();
        PV.resetPage();
        resetLine();
      }
      s.error = null;
      s.pendingCert = null;
    }
  });
  wc.setWindowOpenHandler(({ url, disposition, features, frameName }) => {
    if (!mine()) return { action: 'deny' };
    const tabbed = disposition === 'foreground-tab' || disposition === 'background-tab';
    const clicked = Date.now() - st.lastInput < GESTURE_MS;
    const target = P.hostOf(url);
    const listed = PG.blockedBy(target);
    if (listed) {
      PG.logPop('window', P.siteOf(P.hostOf(pageUrl())), target, 'blocked');
      PG.noteBlocked(listed);
      if (clicked) say(`Blocked a pop-up to ${target} (it is on your block list).`);
      return { action: 'deny' };
    }
    if (tabbed && clicked && !features && !frameName && P.allowPageUrl(url)) {
      if (!linkGate.armed()) {
        say(LINKS_OFF);
        return { action: 'deny' };
      }
      if (!askLeave(url)) {
        linkGate.use();
        gateChanged();
        setImmediate(() => load(url));
      }
      return { action: 'deny' };
    }
    const site = P.siteOf(P.hostOf(pageUrl()));
    if (site && st.allowedSites.has(site) && P.allowPageUrl(url)) {
      PG.logPop('window', site, target, 'opened');
      st.nextPopup = 'real';
      return { action: 'allow', outlivesOpener: false, overrideBrowserWindowOptions: realPopupOptions(features) };
    }
    if (site) {
      st.blockedSite = site;
      setImmediate(push);
    }
    if (st.litterbugIds.size >= MAX_LITTERBUGS) {
      PG.logPop('window', site, target, 'dropped');
      st.watchdog.notePopupCapped(site);
      return { action: 'deny' };
    }
    PG.logPop('window', site, target, 'dropped');
    st.nextPopup = 'litterbug';
    return { action: 'allow', outlivesOpener: false, overrideBrowserWindowOptions: LITTERBUG_OPTIONS };
  });
  wc.on('did-create-window', (child) => {
    const kind = st.nextPopup;
    st.nextPopup = '';
    if (kind === 'litterbug') litterbugSink(child);
    else if (kind === 'real') realPopup(child);
    else child.destroy();
  });
  wc.on('did-navigate', (ev, url) => {
    litterbugClose();
    const site = P.siteOf(P.hostOf(url));
    const s = slot();
    if (s.blockedSite && s.blockedSite !== site) s.blockedSite = '';
  });
  wc.on('will-navigate', (ev, url) => {
    if (!P.allowPageUrl(url)) {
      ev.preventDefault();
      if (mine()) say('Only web addresses (http and https) are opened here.');
      return;
    }
    if (!mine()) {
      if (P.leavesPage(wc.getURL(), url)) ev.preventDefault();
      return;
    }
    if (!linkGate.armed()) {
      ev.preventDefault();
      if (!PG.blockedBy(P.hostOf(url)) || !askLeave(url)) say(LINKS_OFF);
      return;
    }
    if (askLeave(url)) {
      ev.preventDefault();
      return;
    }
    linkGate.use();
    gateChanged();
  });
  wc.on('context-menu', (ev, params) => {
    if (!mine()) return;
    contextMenu(params);
  });
  wc.on('certificate-error', (event, url, err, cert, callback) => {
    const host = P.hostOf(url);
    const fp = fingerprint(cert);
    event.preventDefault();
    if (fp && st.trusted.has(`${host} ${fp}`)) return callback(true);
    slot().pendingCert = { host, fingerprint: fp, shown: showFingerprint(fp), reason: err, trustable: P.certTrustable(host) };
    return callback(false);
  });
  wc.on('did-fail-load', (ev, code, desc, url, isMain) => {
    if (!isMain || code === -3) return;
    const s = slot();
    if (s.pendingCert && s.pendingCert.host === P.hostOf(url)) {
      s.error = { kind: 'cert', url, message: desc, ...s.pendingCert };
    } else if (st.upgraded.has(url)) {
      const http = url.replace(/^https:/, 'http:');
      s.error = { kind: 'nohttps', url: http, host: P.hostOf(url), message: desc };
    } else {
      s.error = { kind: 'fail', url, message: desc, code };
    }
    push();
  });
  wc.on('did-navigate', () => {
    st.commits += 1;
  });
  wc.on('render-process-gone', (ev, details) => {
    if (st.unsticking && mine()) {
      const redo = st.unsticking;
      st.unsticking = null;
      redo();
      return;
    }
    const url = tabUrl(tab);
    slot().error = { kind: 'fail', url, message: `The page stopped working (${details.reason}).`, code: 0 };
    st.watchdog.noteCrash(P.siteOf(P.hostOf(url)));
    push();
  });
  if (init.image) {
    tab.kind = 'image';
    tab.src = init.image;
    tab.pendingImage = true;
  } else if (init.url) tab.pending = init.url;
  else wc.loadURL('about:blank').catch(() => {});
  return tab;
}

function activate(tab) {
  if (!tab || st.activeTab === tab || !st.tabs.includes(tab)) return;
  const old = st.activeTab;
  if (old) {
    old.s = { error: st.error, pendingCert: st.pendingCert, pendingLeave: st.pendingLeave, blockedSite: st.blockedSite };
    old.viewMark = st.viewApplied;
    old.view.setVisible(false);
  }
  st.activeTab = tab;
  st.view = tab.view;
  st.error = tab.s.error;
  st.pendingCert = tab.s.pendingCert;
  st.pendingLeave = tab.s.pendingLeave;
  st.blockedSite = tab.s.blockedSite;
  st.popOpen = false;
  PG.resetPage();
  resetLine();
  clearAhead();
  const missed = Boolean(tab.missedImages);
  tab.missedImages = false;
  tellPage({ reloadImages: missed && line.images });
  const wc = tab.view.webContents;
  if (tab.pendingImage) {
    tab.pendingImage = false;
    tab.image = PV.tabImageUrl(tab.src);
    if (tab.image) wc.loadURL(tab.image).catch(() => {});
  } else if (tab.pending) {
    const url = tab.pending;
    tab.pending = '';
    load(url);
  } else if (old && PV.viewState().tier <= 2 && tab.viewMark !== st.viewApplied && /^https?:/.test(wc.getURL())) {
    wc.reload();
  }
  wc.focus();
  push();
}

function startInBackground(tab) {
  const wc = tab.view.webContents;
  if (tab.pendingImage) {
    tab.pendingImage = false;
    tab.image = PV.tabImageUrl(tab.src);
    if (tab.image) wc.loadURL(tab.image).catch(() => {});
  } else if (tab.pending) {
    const url = tab.pending;
    tab.pending = '';
    wc.loadURL(url).catch(() => {});
  }
}

function openTab(init, background) {
  if (!T.canOpen(st.tabs.length)) {
    say(`At most ${T.MAX_TABS} tabs. Close one first.`);
    return null;
  }
  const tab = createTab(init);
  if (!background) activate(tab);
  else startInBackground(tab);
  push();
  return tab;
}

function closeTab(tab) {
  const i = st.tabs.indexOf(tab);
  if (i === -1) return;
  if (st.tabs.length === 1) {
    tab.view.webContents.loadURL('about:blank').catch(() => {});
    push();
    return;
  }
  const url = tabUrl(tab);
  const wasActive = tab === st.activeTab;
  const count = st.tabs.length;
  st.tabs.splice(i, 1);
  if (wasActive) {
    st.activeTab = null;
    st.view = null;
  }
  const site = P.siteOf(P.hostOf(url));
  if (url && site && !st.allowedSites.has(site) && !T.othersHoldSite(st.tabs.map((t) => ({ id: t.id, url: tabUrl(t) })), 0, site)) purgeSite(site, url);
  if (tab.image) PV.dropTabImage(tab.image);
  try {
    st.win.contentView.removeChildView(tab.view);
  } catch {}
  if (!tab.view.webContents.isDestroyed()) tab.view.webContents.close();
  if (wasActive) activate(st.tabs[T.afterClose(count, i)]);
  else push();
}

function tabById(id) {
  return st.tabs.find((t) => t.id === id) || null;
}

const HIT_WORLD = 7001;

function hitCode(x, y) {
  return `(function(x,y){var e=document.elementFromPoint(x,y);var a=e&&e.closest?e.closest('a[href]'):null;var m=e&&e.closest?e.closest('img'):null;return {linkURL:a&&typeof a.href==='string'?a.href:'',srcURL:m?String(m.currentSrc||m.src||''):'',mediaType:m?'image':''}})(${Math.round(Number(x)) || 0},${Math.round(Number(y)) || 0})`;
}

function rightClickFallback(wc, x, y) {
  setTimeout(async () => {
    if (Date.now() - st.ctxAt < 400 || st.view === null || st.view.webContents !== wc || wc.isDestroyed()) return;
    let params = null;
    try {
      params = await wc.executeJavaScriptInIsolatedWorld(HIT_WORLD, [{ code: hitCode(x, y) }]);
    } catch {
      params = null;
    }
    if (!params || Date.now() - st.ctxAt < 400 || st.view === null || st.view.webContents !== wc) return;
    contextMenu(params);
  }, 150);
}

function contextMenu(params) {
  st.ctxAt = Date.now();
  if (!alive()) return;
  const plan = T.menuPlan(params, P.allowPageUrl, (h) => Boolean(PG.blockedBy(h)));
  const dd = HO.ddPlan(params, P.allowPageUrl, (h) => Boolean(PG.blockedBy(h)));
  if (!plan.length && !dd.length) return;
  const items = plan.map((it) => ({
    label: T.menuLabel(it),
    click: () => {
      if (it.id === 'img-new') openTab({ image: it.url }, true);
      else openTab({ url: it.url }, true);
    },
  }));
  const ddItems = dd.map((it) => ({ label: HO.ddLabel(it), click: () => sendToDownloader(it.url, it.id === 'link-dd-signin') }));
  const forced = app.isPackaged ? '' : process.env.NULLBROWSER_TEST_PICK;
  if (forced) {
    const all = [...plan, ...dd];
    const clicks = [...items, ...ddItems];
    const hit = all.findIndex((it) => it.id === forced);
    if (hit !== -1) clicks[hit].click();
    return;
  }
  const template = [...items, ...(items.length && ddItems.length ? [{ type: 'separator' }] : []), ...ddItems];
  Menu.buildFromTemplate(template).popup({ window: st.win });
}

function ddOpts() {
  return IS_WIN ? { tokenFile: HO.ddTokenFile(REAL_WIN.TEMP || os.tmpdir()) } : {};
}

function ddFiles() {
  if (IS_WIN) return [HO.ddPipe(os.userInfo().username)];
  return !app.isPackaged && process.env.NULLBROWSER_DD_SOCKET ? [process.env.NULLBROWSER_DD_SOCKET] : HO.ddSockets(typeof process.getuid === 'function' ? process.getuid() : 'u');
}

let flagsAt = 0;
let flagsBusy = false;

async function pollFlags() {
  if (flagsBusy || Date.now() - flagsAt < 2000) return;
  flagsBusy = true;
  flagsAt = Date.now();
  try {
    for (const file of ddFiles()) {
      const r = await HO.askFlags(file, ddOpts());
      if (!r.ok) continue;
      for (const h of r.hosts) {
        const site = P.siteOf(h);
        if (site) watchdogFlag(site, 'sent disguised files to Null Downloader');
      }
      break;
    }
  } finally {
    flagsBusy = false;
  }
}

function noteMedia(details) {
  if (details.resourceType === 'mainFrame' || details.resourceType === 'subFrame') return;
  const tab = tabOfContents(details.webContentsId);
  if (!tab || !tab.media) return;
  const hit = MD.seen(details, topUrlOf(details));
  if (hit && tab.media.note(hit) && tab === st.activeTab) setImmediate(push);
}

async function sendManyToDownloader(urls) {
  if (urls.length === 1) return sendToDownloader(urls[0], false);
  let r = { ok: false, reason: 'not-running' };
  for (const file of ddFiles()) {
    r = await HO.sendLinks(file, urls.map((url) => ({ url })), ddOpts());
    if (r.ok || r.reason !== 'not-running') break;
  }
  if (r.ok) say(`Sent ${urls.length} links to Null Downloader. Confirm them there.`);
  else if (r.reason === 'not-running') say('Start Null Downloader first to send several links at once, or send them one at a time.');
  else say('Null Downloader did not take the links.');
  return undefined;
}

async function sendToDownloader(url, withSignin) {
  const host = P.hostOf(url);
  const files = ddFiles();
  let cookie = '';
  if (withSignin && st.ses) {
    try {
      cookie = HO.cookieHeader(await st.ses.cookies.get({ url }));
    } catch {
      cookie = '';
    }
  }
  const note = withSignin && !cookie ? `There is no sign-in for ${host} in this run, so the link went without one. ` : '';
  let r = { ok: false, reason: 'not-running' };
  for (const file of files) {
    r = await HO.sendLinks(file, [cookie ? { url, cookie } : { url }], ddOpts());
    if (r.ok || r.reason !== 'not-running') break;
  }
  if (r.ok) {
    say(`${note}Sent to Null Downloader${cookie ? ` with the ${host} sign-in` : ''}. Confirm it there.`);
    return;
  }
  if (r.reason === 'not-running' && !cookie) {
    const link = `${HO.DD_SCHEME}:${url}`;
    if (!app.isPackaged && process.env.NULLBROWSER_OPEN_LOG) {
      fs.appendFileSync(process.env.NULLBROWSER_OPEN_LOG, `${link}\n`);
      say(`${note}Asked your system to open the link in Null Downloader.`);
      return;
    }
    try {
      await shell.openExternal(link);
      say(`${note}Asked your system to open the link in Null Downloader.`);
    } catch {
      say(`Null Downloader is not running, and no app is set up for ${HO.DD_SCHEME}: links.`);
    }
    return;
  }
  if (r.reason === 'not-running') say('Start Null Downloader first: a sign-in is only handed to a copy that is already running.');
  else say('Null Downloader did not take the link.');
}

const POPUP_PREFS = {
  sandbox: true,
  contextIsolation: true,
  nodeIntegration: false,
  webviewTag: false,
  spellcheck: false,
  plugins: false,
  safeDialogs: true,
  navigateOnDragDrop: false,
  nodeIntegrationInSubFrames: true,
};

const LITTERBUG_OPTIONS = {
  show: false,
  width: 1,
  height: 1,
  frame: false,
  skipTaskbar: true,
  focusable: false,
  paintWhenInitiallyHidden: false,
  webPreferences: { ...POPUP_PREFS },
};

function realPopupOptions(features) {
  const w = Number((/(?:^|,)\s*width\s*=\s*(\d+)/i.exec(features || '') || [])[1]) || 520;
  const h = Number((/(?:^|,)\s*height\s*=\s*(\d+)/i.exec(features || '') || [])[1]) || 680;
  return {
    show: true,
    width: Math.min(Math.max(w, 320), 1200),
    height: Math.min(Math.max(h, 320), 1000),
    autoHideMenuBar: true,
    backgroundColor: '#0d1117',
    webPreferences: { ...POPUP_PREFS },
  };
}

function litterbugClose() {
  for (const w of BrowserWindow.getAllWindows()) {
    if (st.litterbugIds.has(w.webContents.id)) w.destroy();
  }
}

function litterbugSink(child) {
  const id = child.webContents.id;
  st.litterbugIds.add(id);
  child.webContents.setAudioMuted(true);
  child.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  child.on('closed', () => st.litterbugIds.delete(id));
  setTimeout(() => {
    if (!child.isDestroyed()) child.destroy();
  }, LITTERBUG_MS).unref();
}

function realPopup(child) {
  const wc = child.webContents;
  child.setMenu(null);
  wc.setWebRTCIPHandlingPolicy('disable_non_proxied_udp');
  wc.on('before-input-event', noClipKeys);
  wc.on('will-prevent-unload', (ev) => ev.preventDefault());
  wc.setWindowOpenHandler(() => ({ action: 'deny' }));
  wc.on('will-navigate', (ev, url) => {
    if (!P.allowPageUrl(url)) ev.preventDefault();
  });
  wc.on('certificate-error', (event, url, err, cert, callback) => {
    event.preventDefault();
    callback(false);
  });
}

function fromShell(e) {
  return alive() && e.sender === st.win.webContents;
}

const launcherNow = LN.launcherEnv({ packaged: app.isPackaged, env: process.env, home: REAL_HOME });
const winLauncher = IS_WIN ? WL.winLauncher({ app, shell, env: process.env, real: { ...REAL_WIN, desktop: REAL_DESKTOP } }) : null;

let shellReady = false;

function register() {
  ipcMain.on('nb-report', onReport);
  PG.register(fromShell);
  PV.register(fromShell);
  ipcMain.handle('app-version', () => app.getVersion());
  ipcMain.handle('file-answer', (e, id, send) => {
    if (!fromShell(e) || !st.pendingFile || st.pendingFile.id !== id) return { ok: false };
    const rec = st.pendingFile;
    st.pendingFile = null;
    push();
    if (send === true) sendToDownloader(rec.url, false);
    return { ok: true };
  });
  ipcMain.handle('send-page', (e) => {
    if (!fromShell(e)) return { ok: false };
    const url = displayUrl();
    if (!/^https?:\/\//i.test(url) || url.length > 4096) {
      say('There is no web page to send.');
      return { ok: false };
    }
    sendToDownloader(url, false);
    return { ok: true };
  });
  ipcMain.handle('media-list', (e) => {
    if (!fromShell(e)) return null;
    const list = st.activeTab && st.activeTab.media ? st.activeTab.media.list() : [];
    return { host: P.hostOf(displayUrl()), items: MD.choices(list) };
  });
  ipcMain.handle('media-send', (e, ids) => {
    if (!fromShell(e) || !st.activeTab || !st.activeTab.media) return { ok: false };
    const picked = st.activeTab.media.pick(ids);
    if (!picked.length) return { ok: false };
    sendManyToDownloader(picked.map((x) => x.url));
    return { ok: true, count: picked.length };
  });
  ipcMain.handle('gate-toggle', (e, which) => {
    if (!fromShell(e)) return { ok: false };
    if (which === 'clip') clipGate.toggle();
    else if (which === 'links') linkGate.toggle();
    else return { ok: false };
    gateChanged();
    return { ok: true };
  });
  ipcMain.handle('gates-off', (e) => {
    if (!fromShell(e)) return { ok: false };
    gatesOff();
    return { ok: true };
  });
  ipcMain.on('nb-clip-armed', (e) => {
    e.returnValue = clipGate.armed();
  });
  ipcMain.on('nb-clip-used', (e) => {
    if (!clipGate.armed()) return;
    setTimeout(() => {
      clipGate.disarm();
      gateChanged();
    }, 300).unref();
  });
  ipcMain.handle('panel-space', (e, px) => {
    if (!fromShell(e)) return { ok: false };
    const n = Number(px);
    st.panelSpace = Number.isFinite(n) ? Math.min(Math.max(Math.round(n), 0), 600) : 0;
    layout();
    return { ok: true };
  });
  ipcMain.on('nb-line-now', (e) => {
    e.returnValue = { active: Boolean(tabOfContents(e.sender.id) && slowActive()) };
  });
  ipcMain.on('nb-frame-party', (e) => {
    let cross = true;
    try {
      const f = e.senderFrame;
      const own2 = /^https?:/i.test(f.url) ? f.url : f.origin;
      cross = SC.crossSiteFrame(own2, f.top ? f.top.url : '', st.allowedSites) || own2 === 'null';
    } catch {}
    e.returnValue = cross;
  });
  ipcMain.handle('line-set', (e, key, value) => {
    if (!fromShell(e)) return { ok: false };
    return { ok: setLine(key, value) };
  });
  const launcherStatusNow = () => (winLauncher ? winLauncher.status() : LN.launcherStatus(launcherNow.launcherPaths(), launcherNow.runningAppImage(), app.getVersion()));
  ipcMain.handle('launcher-status', (e) => (fromShell(e) ? launcherStatusNow() : null));
  ipcMain.handle('launcher-install', (e) => {
    if (!fromShell(e)) return { error: 'Not allowed.' };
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
      const error = `The launcher could not be added (${err && err.code ? err.code : 'error'}).`;
      say(error);
      return { error };
    }
    if (r.error) {
      say(r.error);
      return r;
    }
    say(r.shortcut ? 'Added Null Browser to the app menu and the desktop.' : 'Added Null Browser to the app menu.');
    return { ok: true, shortcut: Boolean(r.shortcut), status: launcherStatusNow() };
  });
  ipcMain.handle('launcher-remove', (e) => {
    if (!fromShell(e)) return { error: 'Not allowed.' };
    if (winLauncher) winLauncher.remove();
    else LN.removeLauncher({ paths: launcherNow.launcherPaths() });
    say('Removed Null Browser from the app menu and the desktop.');
    return { ok: true, status: launcherStatusNow() };
  });
  ipcMain.handle('open-ram', (e) => {
    if (!fromShell(e)) return { ok: false };
    openPath(ram.dir, 'the RAM folder');
    say(`This run's RAM folder is ${ram.dir}. It is removed when Null Browser closes.`);
    return { ok: true };
  });
  ipcMain.handle('screenshot', async (e) => {
    if (!fromShell(e)) return { ok: false };
    await makeShot(line.shotWindow);
    return { ok: true };
  });
  ipcMain.handle('shot-answer', (e, save) => {
    if (!fromShell(e) || !st.pendingShot || st.pendingShot.busy) return { ok: false };
    answerShot(Boolean(save));
    return { ok: true };
  });
  ipcMain.handle('stop-images', (e) => {
    if (!fromShell(e)) return { ok: false };
    stopImages();
    push();
    return { ok: true };
  });
  ipcMain.handle('state', (e) => {
    if (!fromShell(e)) return null;
    if (!shellReady) {
      shellReady = true;
      process.stderr.write('shell-ready\n');
    }
    return state();
  });
  ipcMain.handle('go', (e, text) => {
    if (!fromShell(e)) return { error: 'Not allowed.' };
    const r = P.normalizeInput(text);
    if (r.error) {
      say(r.error);
      return r;
    }
    if (r.blank) {
      st.error = null;
      st.view.webContents.loadURL('about:blank').catch(() => {});
      unstick(() => st.view.webContents.loadURL('about:blank').catch(() => {}));
      push();
      return { ok: true };
    }
    load(r.url);
    return { ok: true };
  });
  ipcMain.handle('tab-switch', (e, id) => {
    if (!fromShell(e)) return { ok: false };
    activate(tabById(Number(id)));
    return { ok: true };
  });
  ipcMain.handle('tab-close', (e, id) => {
    if (!fromShell(e)) return { ok: false };
    const tab = tabById(Number(id));
    if (tab) closeTab(tab);
    return { ok: true };
  });
  ipcMain.handle('tab-new', (e) => {
    if (!fromShell(e)) return { ok: false };
    openTab({}, false);
    return { ok: true };
  });
  ipcMain.handle('wipe-all', (e) => {
    if (!fromShell(e)) return { ok: false };
    wipeAll();
    return { ok: true };
  });
  ipcMain.handle('nav', (e, what) => {
    if (!fromShell(e)) return { ok: false };
    const wc = st.view.webContents;
    if (what === 'back' && wc.navigationHistory.canGoBack()) {
      const to = wc.navigationHistory.getEntryAtIndex(wc.navigationHistory.getActiveIndex() - 1);
      wc.navigationHistory.goBack();
      if (to) unstick(() => wc.loadURL(to.url).catch(() => {}));
    } else if (what === 'forward' && wc.navigationHistory.canGoForward()) {
      const to = wc.navigationHistory.getEntryAtIndex(wc.navigationHistory.getActiveIndex() + 1);
      wc.navigationHistory.goForward();
      if (to) unstick(() => wc.loadURL(to.url).catch(() => {}));
    } else if (what === 'reload') retry();
    else if (what === 'stop') wc.stop();
    else if (what === 'home') {
      st.error = null;
      wc.loadURL('about:blank').catch(() => {});
      unstick(() => wc.loadURL('about:blank').catch(() => {}));
    }
    push();
    return { ok: true };
  });
  ipcMain.handle('allow-http', (e) => {
    if (!fromShell(e) || !st.error || st.error.kind !== 'nohttps') return { ok: false };
    st.allowHttp.add(st.error.host);
    load(st.error.url);
    return { ok: true };
  });
  ipcMain.handle('ext-answer', (e, id, open) => {
    if (!fromShell(e) || !st.pendingExternal || st.pendingExternal.id !== id) return { ok: false };
    const { url } = st.pendingExternal;
    st.pendingExternal = null;
    if (open) {
      if (pageUrl()) openTab({ url }, false);
      else load(url);
    }
    push();
    return { ok: true };
  });
  ipcMain.handle('leave-answer', (e, id, go) => {
    if (!fromShell(e) || !st.pendingLeave || st.pendingLeave.id !== id) return { ok: false };
    const { url } = st.pendingLeave;
    st.pendingLeave = null;
    if (go) {
      linkGate.use();
      gateChanged();
      load(url);
    } else push();
    return { ok: true };
  });
  ipcMain.handle('allow-site', (e) => {
    if (!fromShell(e) || !st.blockedSite) return { ok: false };
    const site = st.blockedSite;
    st.allowedSites.add(site);
    st.blockedSite = '';
    say(`Pop-ups and sign-in cookies are allowed for ${site} until Null Browser closes.`);
    return { ok: true };
  });
  ipcMain.handle('dismiss-popup', (e) => {
    if (!fromShell(e)) return { ok: false };
    st.blockedSite = '';
    push();
    return { ok: true };
  });
  ipcMain.handle('trust-cert', (e) => {
    if (!fromShell(e) || !st.error || st.error.kind !== 'cert' || !st.error.trustable || !st.error.fingerprint) return { ok: false };
    st.trusted.add(`${st.error.host} ${st.error.fingerprint}`);
    load(st.error.url);
    return { ok: true };
  });
  ipcMain.handle('import-bookmarks', async (e) => {
    if (!fromShell(e)) return { ok: false };
    const res = await dialog.showOpenDialog(st.win, {
      title: 'Import bookmarks',
      filters: [{ name: 'Bookmarks', extensions: ['html', 'htm'] }],
      properties: ['openFile'],
    });
    if (res.canceled || !res.filePaths[0]) return { ok: false };
    let text = '';
    try {
      const st = fs.statSync(res.filePaths[0]);
      if (st.size > B.MAX_FILE_BYTES) {
        say('That bookmarks file is too big to import.');
        return { ok: false };
      }
      text = fs.readFileSync(res.filePaths[0], 'utf8');
    } catch {
      say('That file could not be read.');
      return { ok: false };
    }
    const found = B.parseBookmarks(text);
    const have = new Set(st.bookmarks.map((b) => b.url));
    let added = 0;
    let full = false;
    for (const f of found) {
      if (have.has(f.url)) continue;
      if (st.bookmarks.length >= B.MAX_BOOKMARKS) {
        full = true;
        continue;
      }
      have.add(f.url);
      st.bookmarkSeq += 1;
      st.bookmarks.push({ id: st.bookmarkSeq, url: f.url, title: f.title });
      added += 1;
    }
    if (added) say(`${added} bookmark${added === 1 ? '' : 's'} imported${full ? ' (the list is now full)' : ''}.`);
    else say(full ? 'The bookmarks list is full.' : found.length ? 'Those bookmarks were already imported.' : 'No bookmarks were found in that file.');
    push();
    return { ok: true };
  });
  ipcMain.handle('remove-bookmark', (e, id) => {
    if (!fromShell(e)) return { ok: false };
    st.bookmarks = st.bookmarks.filter((b) => b.id !== id);
    push();
    return { ok: true };
  });
  ipcMain.handle('request-fast-js', (e, on) => {
    if (!fromShell(e)) return { ok: false };
    if (Boolean(on) === fastJs) return { ok: true };
    st.pendingJs = Boolean(on);
    push();
    return { ok: true };
  });
  ipcMain.handle('cancel-fast-js', (e) => {
    if (!fromShell(e)) return { ok: false };
    st.pendingJs = null;
    push();
    return { ok: true };
  });
  ipcMain.handle('confirm-fast-js', (e) => {
    if (!fromShell(e) || st.pendingJs === null) return { ok: false };
    const isFile = (f) => {
      try {
        fs.accessSync(f, fs.constants.X_OK);
        return fs.statSync(f).isFile();
      } catch {
        return false;
      }
    };
    const execPath = P.relaunchExec(process.env, process.execPath, app.isPackaged, isFile);
    for (const [k, v] of Object.entries(R.relaunchEnv(process.env, ram.dir, REAL_HOME, REAL_WIN))) {
      if (v === null) delete process.env[k];
      else process.env[k] = v;
    }
    app.relaunch(execPath ? { execPath, args: P.relaunchArgv(process.argv.slice(1), st.pendingJs) } : { args: P.relaunchArgv(process.argv.slice(1), st.pendingJs) });
    app.quit();
    return { ok: true };
  });
}

let shellPartition = '';

function shellSession() {
  if (!shellPartition) shellPartition = `nb-shell-${crypto.randomBytes(8).toString('hex')}`;
  return session.fromPartition(shellPartition);
}

function createWindow() {
  const work = screen.getPrimaryDisplay().workAreaSize;
  st.win = new BrowserWindow({
    width: Math.min(1280, work.width),
    height: Math.min(860, work.height),
    minWidth: Math.min(640, work.width),
    minHeight: Math.min(400, work.height),
    center: true,
    title: 'Null Browser',
    backgroundColor: '#0d1117',
    webPreferences: {
      session: shellSession(),
      preload: path.join(__dirname, 'preload.js'),
      sandbox: true,
      contextIsolation: true,
      nodeIntegration: false,
      spellcheck: false,
    },
  });
  st.win.webContents.on('before-input-event', onKey);
  st.win.webContents.on('will-navigate', (e) => e.preventDefault());
  st.win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  st.win.on('resize', layout);
  st.win.on('closed', () => {
    st.win = null;
  });
  activate(createTab({}));
  st.win.webContents.once('did-finish-load', push);
  st.win.loadFile(path.join(__dirname, '..', 'ui', 'index.html'));
}

app.on('web-contents-created', (e, contents) => {
  contents.on('will-attach-webview', (ev) => ev.preventDefault());
});

for (const sig of ['SIGINT', 'SIGTERM', 'SIGHUP']) {
  process.on(sig, () => {
    app.quit();
    setTimeout(() => process.exit(0), 3000).unref();
  });
}

Object.assign(shared, { REAL_HOME, alive, pageUrl, push, ram, readUserDirs, say });

const primary = app.requestSingleInstanceLock();
if (!primary) {
  rammaid();
  app.exit(0);
}

function offerExternal(links) {
  const url = links.map((l) => P.normalizeInput(l)).find((r) => r && r.url && P.allowPageUrl(r.url));
  if (!url) return;
  st.externalSeq = (st.externalSeq || 0) + 1;
  st.pendingExternal = { id: st.externalSeq, url: url.url, host: P.hostOf(url.url) };
  if (links.length > 1) say('Only the first link from the other app is offered.');
  push();
}

app.on('second-instance', (e, argv) => {
  if (alive()) {
    if (st.win.isMinimized()) st.win.restore();
    st.win.focus();
    offerExternal(HO.linksFromArgv(Array.isArray(argv) ? argv.slice(1) : []));
  }
});

app.whenReady().then(() => {
  Menu.setApplicationMenu(null);
  app.userAgentFallback = P.chromiumUserAgent(app.userAgentFallback);
  hardenShell(session.defaultSession);
  hardenShell(shellSession());
  st.ses = session.fromPartition(`nullbrowser-${crypto.randomBytes(8).toString('hex')}`);
  hardenPage(st.ses);
  st.ses.protocol.handle(S.SCHEME, (req) => {
    let token = '';
    let kind = '';
    try {
      const u = new URL(req.url);
      token = u.pathname.slice(1);
      kind = u.hostname;
    } catch {
      token = '';
    }
    if (kind === 'f') return PV.picture(token);
    const hit = served.get(token);
    if (!hit) return new Response('', { status: 404 });
    return new Response(hit.buf, { headers: { 'content-type': hit.type || 'application/octet-stream', 'access-control-allow-origin': '*', 'cache-control': 'no-store' } });
  });
  st.ses.registerPreloadScript({ type: 'frame', filePath: path.join(__dirname, 'vieworder.js') });
  st.ses.registerPreloadScript({ type: 'frame', filePath: path.join(__dirname, 'lessinfo.js') });
  st.ses.registerPreloadScript({ type: 'frame', filePath: path.join(__dirname, 'noclip.js') });
  st.ses.registerPreloadScript({ type: 'frame', filePath: path.join(__dirname, 'blockfront.js') });
  st.ses.registerPreloadScript({ type: 'frame', filePath: path.join(__dirname, 'nocookie.js') });
  register();
  createWindow();
  offerExternal(HO.linksFromArgv(process.argv.slice(1)));
  setInterval(watchdogCpuPoll, W.CPU_IDLE_MS).unref();
  setInterval(gateWatch, 1000).unref();
  st.win.on('focus', pollFlags);
  pollFlags();
});

app.on('window-all-closed', () => app.quit());

app.on('will-quit', () => {
  if (st.ses) {
    st.ses.clearStorageData().catch(() => {});
    st.ses.clearCache().catch(() => {});
  }
});

app.on('quit', rammaid);
process.on('exit', rammaid);
