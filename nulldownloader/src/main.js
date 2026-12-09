const path = require('node:path');
const fs = require('node:fs');
const os = require('node:os');
const { app, BrowserWindow, Menu, ipcMain, session, shell, dialog, net, clipboard, powerSaveBlocker } = require('electron');
const P = require('./policy');
const R = require('./ram');
const S = require('./slow');
const F = require('./fetch');
const Q = require('./quarantine');
const QU = require('./queue');
const ST = require('./store');
const PG = require('./page');
const L = require('./launcher');
const WL = require('./winlauncher');
const H = require('./handoff');
const GT = require('./gate');
const OF = require('./offenders');
const FE = require('./feed');
const FD = require('./feeds');
const crypto = require('node:crypto');
const { releaseFile, writeText, markDownloaded } = require('./release');
const SI = require('./sites');
const GH = require('./github');
const EX = require('./expect');
const SU = require('./suspect');
const AN = require('./analyze');
const G = require('./gutenberg');
const LV = require('./librivox');
const IA = require('./archive');
const WC = require('./commons');
const PT = require('./peertube');
const RD = require('./reader');
const HL = require('./hls');

app.setName('Null Downloader');
R.moveLegacyDir(path.join(app.getPath('appData'), 'Desktop Downloader'), path.join(app.getPath('appData'), 'Null Downloader'));
app.setPath('userData', path.join(app.getPath('appData'), 'Null Downloader'));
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
const st = { win: null, ram: null, disk: null, data: '', ses: null, mode: 'off', dest: '', destPicked: false, notice: '', pushTimer: null, saveTimer: null, closing: false };
const secrets = new Map();
const feedState = { list: [], checking: '', startedAt: Date.now(), forced: new Set(), timer: null };
const FEED_CHECK_MS = 2 * 60 * 1000;
const incoming = [];
const MAX_INCOMING = 50;
let incomingSeq = 0;
const launcherNow = L.launcherEnv({ packaged: app.isPackaged, env: process.env, home: HOME });
const IS_WIN = process.platform === 'win32';
const winLauncher = IS_WIN ? WL.winLauncher({ app, shell, env: process.env, real: { APPDATA: app.getPath('appData'), LOCALAPPDATA: process.env.LOCALAPPDATA || '', desktop: app.getPath('desktop') } }) : null;
const SIGNIN_HEADERS = ['Cookie', 'Authorization'];
const KEEP_SECRET = new Set(['waiting', 'fetching', 'paused', 'failed', 'login', 'room']);
const PENDING = new Set(['waiting', 'fetching', 'checking', 'paused', 'failed', 'login', 'room', 'ready']);
const fakeRamFree = dev && Number(process.env.DD_RAM_FREE) > 0 ? Number(process.env.DD_RAM_FREE) : 0;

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

function stageOf(item) {
  return item.stage === 'disk' ? st.disk : st.ram;
}

function partOf(item) {
  return path.join(stageOf(item).sub.dlq, `${item.id}.part`);
}

function heldOf(item) {
  return path.join(stageOf(item).sub.quarantine, `${item.id}.bin`);
}

function discard(item) {
  for (const where of [st.ram, st.disk]) {
    for (const f of [path.join(where.sub.dlq, `${item.id}.part`), path.join(where.sub.dlq, `${item.id}.seg`), path.join(where.sub.quarantine, `${item.id}.bin`)]) {
      try {
        fs.rmSync(f, { force: true });
      } catch {}
    }
  }
}

function roomFor(item) {
  if (item.stage === 'disk') return (bytes) => R.hasRoom(st.disk.dir, bytes);
  if (fakeRamFree) return (bytes) => R.hasRoom(st.ram.dir, bytes, () => fakeRamFree);
  return (bytes) => R.hasRoom(st.ram.dir, bytes);
}

function openDisk(dir) {
  const sub = {};
  fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
  fs.chmodSync(dir, 0o700);
  for (const name of R.SUBS) {
    sub[name] = path.join(dir, name);
    fs.mkdirSync(sub[name], { recursive: true, mode: 0o700 });
  }
  return { dir, sub };
}

async function moveToDisk(item) {
  const from = path.join(st.ram.sub.dlq, `${item.id}.part`);
  const to = path.join(st.disk.sub.dlq, `${item.id}.part`);
  if (fs.existsSync(from)) {
    await fs.promises.copyFile(from, to);
    fs.chmodSync(to, 0o600);
    fs.rmSync(from, { force: true });
  }
}

function netOpen({ url, headers }) {
  const req = net.request({ method: 'GET', url, session: st.ses, credentials: 'omit', useSessionCookies: false, redirect: 'manual' });
  req.on('login', (info, answer) => answer());
  for (const [k, v] of Object.entries(headers || {})) {
    try {
      req.setHeader(k, v);
    } catch {}
  }
  return req;
}

function fetchSmall(url, max) {
  const file = path.join(st.ram.sub.dlq, `look-${crypto.randomBytes(6).toString('hex')}.part`);
  const job = { url, file, got: 0, total: 0, validator: '' };
  const h = F.fetchToFile(job, { open: netOpen, meter, slow: slowNow, room: (b) => b <= max && R.hasRoom(st.ram.dir, b) });
  const stop = setTimeout(() => h.abort(), FEED_CHECK_MS);
  const promise = h.promise.then((r) => {
    clearTimeout(stop);
    let body = '';
    try {
      if (r.ok && job.got <= max) body = fs.readFileSync(file).toString('utf8');
    } finally {
      try {
        fs.rmSync(file, { force: true });
      } catch {}
    }
    if (r.ok && job.got > max) return { ok: false, reason: 'the answer was too big' };
    return r.ok ? { ok: true, body, finalUrl: job.finalUrl || url } : { ...r, reason: r.aborted ? 'the site took too long' : r.reason };
  });
  return { promise, abort: () => h.abort() };
}

function lookupBook(item, m) {
  let current = null;
  let stopped = false;
  const step = (url, max) => {
    if (stopped) return Promise.resolve({ ok: false, aborted: true });
    current = fetchSmall(url, max);
    return current.promise;
  };
  const promise = (async () => {
    let book;
    if (m.site === 'gutenberg') {
      const r = await step(m.lookup, G.MAX_RDF_BYTES);
      if (r.aborted && stopped) return null;
      if (!r.ok) return { state: 'failed', reason: /404/.test(r.reason || '') ? 'Project Gutenberg has no book with that number' : `Project Gutenberg did not answer (${r.reason})` };
      book = G.parseRdf(r.body, m.lookup);
      if (!book.error) book.source = m.page;
    } else if (m.site === 'librivox') {
      const page = await step(m.lookupPage, LV.MAX_PAGE_BYTES);
      if (page.aborted && stopped) return null;
      if (!page.ok) return { state: 'failed', reason: `LibriVox did not answer (${page.reason})` };
      const id = LV.idFromPage(page.body, m.base);
      if (!id) return { state: 'failed', reason: 'this LibriVox page is not a book page' };
      const r = await step(LV.api(m.base, id), LV.MAX_JSON_BYTES);
      if (r.aborted && stopped) return null;
      if (!r.ok) return { state: 'failed', reason: `the LibriVox catalogue did not answer (${r.reason})` };
      book = LV.parseApi(r.body);
      if (!book.error && !book.source) book.source = m.page;
    } else if (m.site === 'archive') {
      const r = await step(m.lookup, IA.MAX_JSON_BYTES);
      if (r.aborted && stopped) return null;
      if (!r.ok) return { state: 'failed', reason: `the Internet Archive did not answer (${r.reason})` };
      book = IA.parseMetadata(r.body, m);
    } else if (m.site === 'commons') {
      const r = await step(m.lookup, WC.MAX_JSON_BYTES);
      if (r.aborted && stopped) return null;
      if (!r.ok) return { state: 'failed', reason: `Wikimedia Commons did not answer (${r.reason})` };
      book = WC.parseApi(r.body);
      if (!book.error && !book.source) book.source = m.page;
    } else {
      const r = await step(m.lookup, PT.MAX_JSON_BYTES);
      if (r.aborted && stopped) return null;
      if (!r.ok && /\b(401|403)\b/.test(r.reason || '')) return { state: 'failed', reason: 'this PeerTube video is private or needs a sign-in' };
      book = r.ok ? PT.parseVideo(r.body, m) : { notSite: true };
      if (book.notSite) return { state: 'waiting', noSite: true, reason: '' };
    }
    if (book.error) return { state: 'failed', reason: book.error };
    if (!book.formats.length) return { state: 'failed', reason: m.site === 'gutenberg' || m.site === 'librivox' ? 'no downloadable format was listed for this book' : 'no downloadable file was listed' };
    return { state: 'book', book, name: Q.safeFileName([book.authors[0], book.title].filter(Boolean).join(' - ')), got: 0, total: 0, validator: '', reason: '' };
  })();
  return {
    promise,
    abort() {
      stopped = true;
      if (current) current.abort();
    },
  };
}

function lookupUpdate(platform) {
  let current = null;
  let stopped = false;
  const step = (url) => {
    if (stopped) return Promise.resolve({ ok: false, aborted: true });
    current = fetchSmall(url, GH.MAX_JSON_BYTES);
    return current.promise;
  };
  const promise = (async () => {
    const families = GH.updateFamilies(platform, process.platform).length;
    const assets = [];
    for (let page = 1; page <= GH.UPDATE_PAGES; page += 1) {
      const r = await step(GH.updatePageUrl(GH.API, page));
      if (r.aborted && stopped) return null;
      if (!r.ok) {
        if (page > 1 && assets.length) break;
        return { state: 'failed', reason: /\b(403|429)\b/.test(r.reason || '') ? 'GitHub refused the lookup (it allows 60 anonymous lookups an hour; try again later)' : `GitHub did not answer (${r.reason})` };
      }
      const list = GH.assetsFrom(r.body, GH.UPDATE_OWNER, GH.UPDATE_REPO);
      if (!list) return { state: 'failed', reason: 'GitHub sent a list that could not be read' };
      if (!list.length && !JSON.parse(String(r.body || '[]')).length) break;
      assets.push(...list);
      if (GH.updatesFrom(assets, platform, process.platform).length === families) break;
    }
    const found = GH.updatesFrom(assets, platform, process.platform);
    if (!found.length) return { state: 'failed', reason: `No testing build of the Null ${GH.platformName(platform)} apps was found on GitHub` };
    const u = GH.updatePage(found, platform, platform === 'desktop' || (platform === 'windows' && IS_WIN) ? { [IS_WIN ? 'nulldownloader-win' : 'nulldownloader']: app.getVersion() } : {}, process.platform);
    if (!u.page) return { state: 'failed', reason: u.reason };
    return { state: 'page', page: u.page, got: 0, total: 0, validator: '', reason: u.reason };
  })();
  return {
    promise,
    abort() {
      stopped = true;
      if (current) current.abort();
    },
  };
}

function lookupGithub(item, m) {
  let current = null;
  let stopped = false;
  const step = (url) => {
    if (stopped) return Promise.resolve({ ok: false, aborted: true });
    current = fetchSmall(url, GH.MAX_JSON_BYTES);
    return current.promise;
  };
  const refused = (r) => (/\b(403|429)\b/.test(r.reason || '') ? 'GitHub refused the lookup (it allows 60 anonymous lookups an hour; try again later)' : /\b404\b/.test(r.reason || '') ? `GitHub has no ${m.repo ? 'repository' : 'user or organization'} named ${m.repo ? `${m.owner}/${m.repo}` : m.owner}` : `GitHub did not answer (${r.reason})`);
  const promise = (async () => {
    let repos = m.repo ? [m.repo] : null;
    if (!repos) {
      const r = await step(m.reposUrl);
      if (r.aborted && stopped) return null;
      if (!r.ok) return { state: 'failed', reason: refused(r) };
      repos = GH.reposFrom(r.body, m.owner);
      if (!repos) return { state: 'failed', reason: 'GitHub sent a list that could not be read' };
    }
    const assets = [];
    let skipped = 0;
    for (const repo of repos) {
      const r = await step(m.releasesUrl(repo));
      if (r.aborted && stopped) return null;
      if (!r.ok) {
        if (m.repo) return { state: 'failed', reason: refused(r) };
        skipped += 1;
        continue;
      }
      const list = GH.assetsFrom(r.body, m.owner, repo);
      if (list) assets.push(...list);
    }
    const page = GH.build(assets);
    const where = m.repo ? `${m.owner}/${m.repo}` : `${m.owner} (${repos.length} repositor${repos.length === 1 ? 'y' : 'ies'})`;
    const parts = [`GitHub ${where}: ${page.total} release download${page.total === 1 ? '' : 's'}, ${page.latest} latest`];
    if (page.others) parts.push(`${page.others} manual${page.others === 1 ? '' : 's'} and scripts left out`);
    if (skipped) parts.push(`${skipped} repositor${skipped === 1 ? 'y' : 'ies'} could not be read`);
    delete page.latest;
    return { state: 'page', page, got: 0, total: 0, validator: '', reason: parts.join('; ') };
  })();
  return {
    promise,
    abort() {
      stopped = true;
      if (current) current.abort();
    },
  };
}

async function holdAndCheck(item, name, type) {
  queue.setChecking(item.id);
  const held = heldOf(item);
  try {
    fs.renameSync(item.file, held);
    const sha = await Q.hashFile(held);
    const check = EX.judge(await Q.checkFile(held, name, type), sha, item.expect);
    if (offenders.disguised(check.verdict, check.reason) && offenders.note(item.host)) say(offenders.announcement());
    return { state: 'ready', name, sha, verdict: check.verdict, label: check.label, reason: check.reason, total: check.size, got: check.size };
  } catch (err) {
    return { state: 'failed', reason: `the quarantine check failed (${err.code || err.message})` };
  }
}

function runStream(item, notify) {
  item.file = partOf(item);
  const handle = HL.download(item, {
    small: fetchSmall,
    part: item.file,
    seg: path.join(stageOf(item).sub.dlq, `${item.id}.seg`),
    notify,
    fetch: (job, onProgress) => F.fetchToFile(job, { open: netOpen, meter, slow: slowNow, room: roomFor(item), onProgress }),
  });
  const promise = handle.promise.then(async (r) => {
    if (!r) return null;
    item.retrying = null;
    if (!r.ok) {
      if (r.room && item.stage !== 'disk') return { state: 'room', reason: `${r.reason}. Stage it on disk instead, or free some memory and retry.` };
      if (r.room) return { state: 'failed', reason: 'not enough room on the disk either' };
      return { state: 'failed', reason: r.reason };
    }
    const stem = (item.fixedName || HL.streamName(item.url)).replace(/\.(m3u8?|ts|mp4|aac)$/i, '');
    return holdAndCheck(item, Q.safeFileName(`${stem}${r.ext}`), r.type);
  });
  return { promise, abort: handle.abort };
}

function playlistResult(item) {
  let pl;
  try {
    pl = HL.parsePlaylist(fs.readFileSync(item.file).toString('utf8'), item.finalUrl || item.url);
  } catch (err) {
    return { state: 'failed', reason: `the stream list could not be read (${err.code || err.message})` };
  }
  if (pl.kind === 'none') return null;
  discard(item);
  const no = HL.refusal(pl);
  if (no) return { state: 'failed', reason: no, got: 0, total: 0, validator: '' };
  const name = HL.streamName(item.finalUrl || item.url);
  if (pl.kind === 'master') return { state: 'book', book: HL.masterBook(pl, item.finalUrl || item.url, name), name, got: 0, total: 0, validator: '', reason: '' };
  return { state: 'waiting', hls: true, name, fixedName: item.fixedName || name, got: 0, total: 0, validator: '', reason: '', hlsSeg: 0, hlsBytes: 0 };
}

function runItem(item, notify) {
  if (item.hls) return runStream(item, notify);
  const up = !item.asFile ? GH.updatePlatform(item.url) : '';
  if (up) return lookupUpdate(up);
  const gh = !item.asFile ? GH.match(item.url) : null;
  if (gh) return lookupGithub(item, gh);
  const siteMatch = !item.asFile && !item.noSite ? SI.match(item.url) : null;
  if (siteMatch) return lookupBook(item, siteMatch);
  item.file = partOf(item);
  const handle = F.fetchToFile(item, {
    open: netOpen,
    meter,
    slow: slowNow,
    room: roomFor(item),
    secret: () => secrets.get(item.id) || null,
    onProgress: () => notify(),
  });
  const promise = handle.promise.then(async (r) => {
    if (!r.ok) {
      if (r.aborted) return null;
      if (r.login) {
        if (r.refused) secrets.delete(item.id);
        return { state: 'login', reason: r.reason };
      }
      if (r.room && item.stage !== 'disk') return { state: 'room', reason: `${r.reason}. Stage it on disk instead, or free some memory and retry.` };
      if (r.room) return { state: 'failed', reason: 'not enough room on the disk either' };
      return { state: 'failed', reason: r.reason };
    }
    if (!item.asFile && item.got > 0 && item.got <= FE.MAX_FEED_BYTES) {
      let head = '';
      try {
        const fd = fs.openSync(item.file, 'r');
        try {
          const b = Buffer.alloc(Math.min(2048, item.got));
          fs.readSync(fd, b, 0, b.length, 0);
          head = b.toString('utf8');
        } finally {
          fs.closeSync(fd);
        }
      } catch {
        head = '';
      }
      if (item.got <= HL.MAX_PLAYLIST_BYTES && HL.looksLikePlaylist(head)) {
        const r = playlistResult(item);
        if (r) return r;
      }
      if (FE.looksLikeFeed(item.type, head)) {
        try {
          const parsed = FE.parseFeed(fs.readFileSync(item.file).toString('utf8'), item.finalUrl || item.url);
          discard(item);
          return { state: 'feed', feed: { url: item.url, title: parsed.title, episodes: parsed.episodes, total: parsed.total }, name: Q.safeFileName(parsed.title), got: 0, total: 0, validator: '', reason: '' };
        } catch (err) {
          return { state: 'failed', reason: `the feed could not be read (${err.code || err.message})` };
        }
      }
    }
    if (!item.asFile && PG.isPage(item.type, item.got)) {
      try {
        const html = fs.readFileSync(item.file).toString('utf8');
        const page = PG.filesOn(html, item.finalUrl || item.url);
        discard(item);
        return { state: 'page', page, got: 0, total: 0, validator: '', reason: '' };
      } catch (err) {
        return { state: 'failed', reason: `the page could not be read (${err.code || err.message})` };
      }
    }
    let name = Q.safeFileName(item.fixedName || item.serverName || Q.nameFromUrl(item.finalUrl || item.url));
    if (item.fixedName && !path.extname(name)) {
      const ext = path.extname(Q.safeFileName(item.serverName || Q.nameFromUrl(item.finalUrl || item.url)));
      if (/^\.[A-Za-z0-9]{2,5}$/.test(ext)) name = Q.safeFileName(`${name}${ext}`);
    }
    return holdAndCheck(item, name, item.type);
  });
  return { promise, abort: handle.abort };
}

const links = GT.createGate();
const offenders = OF.createOffenders();
const queue = QU.createQueue(runItem, { discard });

function saveNow() {
  if (!st.data || !st.ram) return;
  if (st.saveTimer) clearTimeout(st.saveTimer);
  st.saveTimer = null;
  try {
    ST.save(st.data, { items: queue.records(), seq: queue.seq(), stopped: queue.isStopped(), mode: st.mode, dest: st.destPicked ? st.dest : '', pending: incoming.map((x) => x.url) });
  } catch (err) {
    st.notice = `The queue could not be saved (${err.code || err.message}).`;
  }
}

function saveSoon() {
  if (st.closing || st.saveTimer) return;
  st.saveTimer = setTimeout(saveNow, 2000);
}

function restore() {
  const { data, problem } = ST.load(st.data);
  const notes = [];
  if (problem) notes.push(`Note: ${problem}.`);
  if (!data) return notes;
  for (const url of data.pending || []) {
    const n = P.normalizeLink(url);
    if (n.error || SI.notAllowed(n.url) || incoming.length >= MAX_INCOMING) continue;
    incomingSeq += 1;
    incoming.push({ id: incomingSeq, url: n.url, host: n.host, from: 'the last run', cookie: '' });
  }
  if (incoming.length) notes.push(`${incoming.length} link${incoming.length === 1 ? '' : 's'} still waiting in the Add to queue? card from the last run.`);
  st.mode = data.mode;
  if (data.dest) {
    st.dest = data.dest;
    st.destPicked = true;
  }
  const lost = ST.reconcile(data.items, { part: partOf, held: heldOf });
  ST.orphans([st.ram.sub.dlq, st.ram.sub.quarantine, st.disk.sub.dlq, st.disk.sub.quarantine], data.items.filter((i) => PENDING.has(i.state)));
  queue.restore(data.items, data.seq, data.stopped);
  const left = data.items.filter((i) => PENDING.has(i.state)).length;
  if (left) notes.push(`${left} item${left === 1 ? '' : 's'} picked up from the last run${data.stopped ? ' (the queue is paused)' : ''}.`);
  if (lost.length) notes.push(`${lost.length} partial or checked file${lost.length === 1 ? ' was' : 's were'} gone from the RAM folder (cleared by a restart?) and download${lost.length === 1 ? 's' : ''} again from the start.`);
  return notes;
}

function ramInUse() {
  return queue.records().some((i) => i.stage !== 'disk' && PENDING.has(i.state) && (i.got > 0 || i.state === 'ready'));
}

function lineInfo() {
  return { mode: st.mode, slow: slowNow(), meterSlow: meter.isSlow(), rate: meter.rate() };
}

const ai = { keys: new Map(), geminiModel: AN.GEMINI_MODEL, looks: new Map(), answers: new Map() };
const AI_PREVIEW = 4000;
const AI_TIMEOUT_MS = 5 * 60 * 1000;
const AI_MAX_BYTES = 1024 * 1024;

function lookView(id) {
  const l = ai.looks.get(id);
  if (!l) return null;
  return { regions: l.regions, cleanable: l.cleanable, chars: l.excerpt.length, cut: l.cut, preview: l.excerpt.slice(0, AI_PREVIEW) };
}

function state() {
  return { ai: { claude: ai.keys.has('claude'), gemini: ai.keys.has('gemini'), geminiModel: ai.geminiModel, claudeModel: AN.CLAUDE_MODEL }, items: queue.snapshot().map((i) => ({ ...i, readable: i.state === 'released' && i.verdict === 'clean' && RD.canRead(i.name), signin: secrets.has(i.id), look: lookView(i.id), answers: ai.answers.get(i.id) || null })), line: lineInfo(), dest: st.dest, stopped: queue.isStopped(), links: links.armed(), notice: st.notice, ram: st.ram ? st.ram.dir : '', incoming: incoming.map(({ id, url, host, from, cookie }) => ({ id, url, host, from, signin: Boolean(cookie) })), nullbrowser: nullBrowserHandles(), nullreader: nullReaderHandles(), feeds: feedState.list.map((f) => ({ url: f.url, host: f.host, title: f.title, checked: f.checked, note: f.note, checking: feedState.checking === f.url })) };
}

function offer(links, how, quiet) {
  let taken = 0;
  let dropped = 0;
  let refusedNote = '';
  for (const raw of Array.isArray(links) ? links.slice(0, MAX_INCOMING) : []) {
    const url = typeof raw === 'string' ? raw : raw && typeof raw.url === 'string' ? raw.url : '';
    const cookie = raw && typeof raw === 'object' && typeof raw.cookie === 'string' ? raw.cookie : '';
    const n = P.normalizeLink(url);
    if (n.error) continue;
    const no = SI.notAllowed(n.url);
    if (no) {
      refusedNote = no.message;
      continue;
    }
    const had = incoming.find((x) => x.url === n.url);
    if (had) {
      if (cookie) had.cookie = cookie;
      continue;
    }
    if (incoming.length >= MAX_INCOMING) {
      dropped += 1;
      continue;
    }
    incomingSeq += 1;
    incoming.push({ id: incomingSeq, url: n.url, host: n.host, from: how, cookie });
    taken += 1;
  }
  saveSoon();
  if (!taken && !dropped) {
    if (refusedNote) say(refusedNote);
    return;
  }
  const signed = incoming.filter((x) => x.cookie).length;
  say(`${taken} link${taken === 1 ? '' : 's'} came from ${how}${signed ? `, ${signed} with a sign-in` : ''}. Nothing is added until you say so.${dropped ? ` ${dropped} more were left out (${MAX_INCOMING} can wait at once).` : ''}`);
  if (st.win && !quiet) {
    if (st.win.isMinimized()) st.win.restore();
    st.win.show();
    st.win.focus();
  }
}

function answerIncoming(add) {
  const list = incoming.splice(0, incoming.length);
  saveSoon();
  if (!add) {
    say(`${list.length} link${list.length === 1 ? '' : 's'} from another app ignored.`);
    return 0;
  }
  const room = Math.max(0, QU.MAX_ITEMS - queue.snapshot().length);
  const take = list.slice(0, room);
  const added = queue.add(take.map((x) => ({ url: x.url, host: x.host, name: Q.safeFileName(Q.nameFromUrl(x.url)), init: (it) => { if (x.cookie) secrets.set(it.id, { name: 'Cookie', value: x.cookie }); } })));
  const signed = take.filter((x) => x.cookie).length;
  say(`${added.length} added to the queue${signed ? `, ${signed} with the sign-in from Null Browser (kept in memory only, sent only to its own site)` : ''}.${list.length > take.length ? ` The queue is full (${QU.MAX_ITEMS}).` : ''}`);
  push();
  return added.length;
}

const schemeCache = new Map();
function schemeHandled(scheme) {
  const hit = schemeCache.get(scheme);
  if (hit && Date.now() - hit.at < 5000) return hit.on;
  let on = false;
  if (IS_WIN) {
    let name = '';
    try {
      name = app.getApplicationNameForProtocol(`${scheme}://open`);
    } catch {
      name = '';
    }
    on = Boolean(name);
  } else {
    let text = '';
    try {
      text = fs.readFileSync(launcherNow.launcherPaths().mimeapps, 'utf8');
    } catch {
      text = '';
    }
    let section = '';
    const want = new RegExp(`^\\s*x-scheme-handler/${scheme}\\s*=\\s*\\S`);
    for (const line of text.split('\n')) {
      const head = /^\s*\[([^\]]+)\]\s*$/.exec(line);
      if (head) section = head[1];
      else if (section === 'Default Applications' && want.test(line)) on = true;
    }
  }
  schemeCache.set(scheme, { at: Date.now(), on });
  return on;
}

function nullBrowserHandles() {
  return schemeHandled('nullbrowser');
}

function nullReaderHandles() {
  return schemeHandled('nullreader');
}

function episodeEntry(show, ep) {
  const fixedName = FE.episodeName(show, ep);
  return { url: ep.url, host: P.normalizeLink(ep.url).host || '', name: fixedName, fixedName };
}

function saveFeeds() {
  try {
    FD.save(st.data, feedState.list);
  } catch (err) {
    say(`The followed feeds could not be saved (${err.code || err.message}).`);
  }
  push();
}

async function checkFeed(f) {
  feedState.checking = f.url;
  feedState.forced.delete(f.url);
  push();
  const file = path.join(st.ram.sub.dlq, `feed-${crypto.randomBytes(6).toString('hex')}.part`);
  const job = { url: f.url, file, got: 0, total: 0, validator: '' };
  const h = F.fetchToFile(job, { open: netOpen, meter, slow: slowNow, room: (b) => b <= FE.MAX_FEED_BYTES && R.hasRoom(st.ram.dir, b) });
  const stop = setTimeout(() => h.abort(), FEED_CHECK_MS);
  let r;
  try {
    r = await h.promise;
  } finally {
    clearTimeout(stop);
  }
  const now = Date.now();
  let note = '';
  let queued = 0;
  let skipped = 0;
  let updated = { ...f, checked: new Date(now).toISOString() };
  try {
    if (!r.ok) {
      note = r.aborted ? 'the check took too long' : r.login ? 'the feed asks for a sign-in; only public feeds can be followed' : r.room ? 'the feed is too big' : r.reason;
    } else if (job.got > FE.MAX_FEED_BYTES) {
      note = 'the feed is too big';
    } else {
      const parsed = FE.parseFeed(fs.readFileSync(file).toString('utf8'), job.finalUrl || f.url);
      const fresh = FE.newEpisodes(parsed.episodes, f.seen);
      const after = FD.afterCheck(f, parsed.episodes, fresh, now);
      updated = { ...after.feed, title: parsed.title || f.title };
      const room = Math.max(0, QU.MAX_ITEMS - queue.snapshot().length);
      const take = after.take.slice(-room);
      if (take.length) queued = queue.add(take.map((ep) => episodeEntry(updated.title, ep))).length;
      skipped = after.skipped + (after.take.length - take.length);
      if (!parsed.episodes.length) note = 'no episodes with a file were found';
    }
  } catch (err) {
    note = `the feed could not be read (${err.code || err.message})`;
  } finally {
    try {
      fs.rmSync(file, { force: true });
    } catch {}
  }
  updated.note = note;
  const i = feedState.list.findIndex((x) => x.url === f.url);
  if (i >= 0) feedState.list[i] = FD.cleanFeed(updated) || feedState.list[i];
  feedState.checking = '';
  saveFeeds();
  if (queued) say(`${queued} new episode${queued === 1 ? '' : 's'} of ${updated.title} added to the queue.${skipped ? ` ${skipped} older new one${skipped === 1 ? ' was' : 's were'} left out (at most ${FD.MAX_NEW_PER_CHECK} per check).` : ''}`);
  else if (note) say(`${updated.title}: ${note}.`);
}

function feedTick(manual) {
  if (feedState.checking || st.closing || !st.ram) return;
  const now = Date.now();
  const next = feedState.list.find((f) => feedState.forced.has(f.url)) || (!queue.busy() ? feedState.list.find((f) => FD.due(f, now, feedState.startedAt)) : null);
  if (!next) {
    if (manual) push();
    return;
  }
  checkFeed(next).then(() => setImmediate(() => feedTick(false)), () => {
    feedState.checking = '';
    push();
  });
}

function launcherReply(extra = {}) {
  return { ...extra, status: winLauncher ? { ...winLauncher.status(), win: true } : L.launcherStatus(launcherNow.launcherPaths(), launcherNow.runningAppImage(), app.getVersion()) };
}

function push() {
  if (st.pushTimer) return;
  st.pushTimer = setTimeout(() => {
    st.pushTimer = null;
    if (st.win && !st.win.isDestroyed()) st.win.webContents.send('state', state());
  }, 120);
}

queue.onChange(push);
queue.onChange(saveSoon);
queue.onChange(() => {
  const working = !queue.isStopped() && queue.snapshot().some((i) => i.state === 'waiting' || i.state === 'fetching' || i.state === 'checking');
  if (working && st.blocker === undefined) st.blocker = powerSaveBlocker.start('prevent-app-suspension');
  else if (!working && st.blocker !== undefined) {
    powerSaveBlocker.stop(st.blocker);
    st.blocker = undefined;
  }
});
queue.onChange(() => {
  for (const id of [...secrets.keys()]) {
    const it = queue.get(id);
    if (!it || !KEEP_SECRET.has(it.state)) secrets.delete(id);
  }
  for (const id of [...ai.looks.keys()]) {
    const it = queue.get(id);
    if (!it || it.state !== 'ready') ai.looks.delete(id);
  }
  for (const id of [...ai.answers.keys()]) if (!queue.get(id)) ai.answers.delete(id);
});

async function readHeld(item) {
  const file = heldOf(item);
  const size = (await fs.promises.stat(file)).size;
  if (size > Q.FULL_CHECK_BYTES) throw new Error('the file is too big to look inside');
  const buf = await fs.promises.readFile(file);
  if (item.sha && Q.sha256(buf) !== item.sha) throw new Error('the held file changed since it was checked');
  return buf;
}

async function lookInside(id) {
  const item = queue.get(id);
  if (!item || item.state !== 'ready' || item.verdict === 'clean') return { ok: false };
  try {
    const buf = await readHeld(item);
    const look = SU.inspect(item.name, item.type || '', buf);
    ai.looks.set(id, { ...look, size: buf.length });
    say(look.regions.length ? `Found ${look.regions.length} suspicious part${look.regions.length === 1 ? '' : 's'} in ${item.name}. Nothing has been sent anywhere.` : `Nothing could be pointed to inside ${item.name}; it stays held.`);
    return { ok: true };
  } catch (err) {
    say(`${item.name} could not be read (${err.message}).`);
    return { ok: false };
  }
}

async function verifyDigest(id, text) {
  const item = queue.get(id);
  if (!item || item.state !== 'ready') return { ok: false };
  const want = EX.parse(text);
  if (!want) {
    say('No single SHA-256 (64 hex characters) was found in what was pasted.');
    return { ok: false };
  }
  try {
    const held = heldOf(item);
    if (!item.sha || (await Q.hashFile(held)) !== item.sha) throw new Error('the held file changed since it was checked');
    const check = EX.judge(await Q.checkFile(held, item.name, item.type || ''), item.sha, want);
    queue.update(id, { expect: want, verdict: check.verdict, label: check.label, reason: check.reason });
    say(item.sha === want ? `${item.name}: SHA-256 matches.` : `${item.name}: SHA-256 does NOT match. The file is held.`);
    return { ok: true };
  } catch (err) {
    say(`${item.name} could not be checked (${err.code || err.message}).`);
    return { ok: false };
  }
}

let copied = null;

function copyExtract(id) {
  const look = ai.looks.get(id);
  if (!look || !look.excerpt) return { ok: false };
  clipboard.writeText(look.excerpt);
  copied = look.excerpt;
  setTimeout(() => {
    if (copied && clipboard.readText() === copied) clipboard.clear();
    copied = null;
  }, 60000).unref();
  say('The extract was copied. The clipboard is cleared after 60 seconds.');
  return { ok: true };
}

async function cleanCopy(id) {
  const item = queue.get(id);
  if (!item || item.state !== 'ready' || item.verdict === 'clean') return { ok: false };
  let buf;
  try {
    buf = await readHeld(item);
  } catch (err) {
    say(`${item.name} could not be read (${err.message}).`);
    return { ok: false };
  }
  const r = SU.cleanCopy(item.name, item.type || '', buf);
  if (r.error) {
    say(`No clean copy of ${item.name}: ${r.error}. The original stays held.`);
    return { ok: false };
  }
  const added = queue.addReady(id, { url: item.url, host: item.host, name: r.name, verdict: 'clean', label: Q.KINDS[r.kind].label, sha: Q.sha256(r.buf), size: r.buf.length, reason: `a cleaned copy of ${item.name}: ${r.removed} bytes left out, checked again` });
  if (!added) {
    say('The queue is full.');
    return { ok: false };
  }
  try {
    fs.writeFileSync(heldOf(added), r.buf, { mode: 0o600, flag: 'wx' });
  } catch (err) {
    queue.cancel(added.id);
    say(`The clean copy could not be written (${err.code || err.message}).`);
    return { ok: false };
  }
  say(`Made ${r.name}: the ${SU.CLEANABLE.indexOf(r.kind) < 4 ? "picture" : "file"} alone, with ${r.removed} bytes of extra data left out, checked again and ready to release. The original stays held.`);
  return { ok: true };
}

function setAiKey(provider, key, model) {
  if (!AN.PROVIDERS.includes(provider)) return { ok: false, message: 'Choose Claude or Gemini.' };
  const k = AN.cleanKey(key);
  if (!k) return { ok: false, message: 'Paste the API key (one line, no spaces).' };
  ai.keys.set(provider, k);
  if (provider === 'gemini') ai.geminiModel = AN.cleanModel(model, AN.GEMINI_MODEL);
  say(`The ${provider === 'claude' ? 'Anthropic' : 'Gemini'} key is held in memory only, until you forget it or the app closes.`);
  return { ok: true };
}

function netPost(req) {
  return new Promise((resolve) => {
    let done = false;
    const chunks = [];
    let size = 0;
    const r = net.request({ method: 'POST', url: req.url, session: st.ses, credentials: 'omit', useSessionCookies: false, redirect: 'error' });
    r.on('login', (info, answer) => answer());
    const finish = (x) => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      resolve(x);
    };
    const timer = setTimeout(() => {
      try {
        r.abort();
      } catch {}
      finish({ status: 0, error: 'it took too long' });
    }, AI_TIMEOUT_MS);
    for (const [k, v] of Object.entries(req.headers)) r.setHeader(k, v);
    r.on('response', (res) => {
      res.on('data', (c) => {
        size += c.length;
        if (size > AI_MAX_BYTES) {
          try {
            r.abort();
          } catch {}
          finish({ status: 0, error: 'the answer was too big' });
          return;
        }
        chunks.push(c);
      });
      res.on('end', () => finish({ status: res.statusCode, body: Buffer.concat(chunks).toString('utf8') }));
      res.on('error', () => finish({ status: 0, error: 'the connection dropped' }));
    });
    r.on('error', (e) => finish({ status: 0, error: e && e.message ? e.message.slice(0, 120) : 'no connection' }));
    r.end(req.body);
  });
}

async function analyze(id, provider) {
  const item = queue.get(id);
  if (!item || !AN.PROVIDERS.includes(provider)) return { ok: false };
  const key = ai.keys.get(provider);
  if (!key) return { ok: false, needKey: true };
  if (!ai.looks.has(id)) await lookInside(id);
  const look = ai.looks.get(id);
  if (!look) return { ok: false };
  const who = provider === 'claude' ? 'Claude' : 'Gemini';
  const info = { name: item.name, label: item.label, size: look.size, reason: item.reason, regions: look.regions, excerpt: look.excerpt, cut: look.cut };
  const answers = { ...(ai.answers.get(id) || {}) };
  answers[provider] = { busy: true };
  ai.answers.set(id, answers);
  push();
  const req = provider === 'claude' ? AN.claudeRequest(key, info) : AN.geminiRequest(key, ai.geminiModel, info);
  const res = await netPost(req);
  const read = res.status === 0 ? { ok: false, text: `Could not reach ${who} (${res.error}).` } : provider === 'claude' ? AN.readClaude(res.status, res.body) : AN.readGemini(res.status, res.body);
  if (!queue.get(id)) return { ok: false };
  ai.answers.set(id, { ...(ai.answers.get(id) || {}), [provider]: { ...read, when: new Date().toISOString() } });
  say(read.ok ? `${who} answered about ${item.name}.` : read.text);
  return { ok: read.ok };
}

function setSignin(id, name, value) {
  const item = queue.get(id);
  if (!item || item.state !== 'login') return { ok: false, message: 'This file is not waiting for a sign-in.' };
  if (!SIGNIN_HEADERS.includes(name)) return { ok: false, message: 'Choose Cookie or Authorization.' };
  const v = typeof value === 'string' ? value.trim() : '';
  if (!v) return { ok: false, message: 'Paste the value first.' };
  if (v.length > 8192) return { ok: false, message: 'That value is too long (8 KB at most).' };
  if (/[\r\n\0]/.test(v)) return { ok: false, message: 'The value must be on one line.' };
  const clean = name === 'Cookie' ? v.replace(/^cookie:\s*/i, '') : v.replace(/^authorization:\s*/i, '');
  secrets.set(id, { name, value: clean });
  queue.resume(id);
  say(`Retrying ${item.name} with the sign-in you pasted. It is kept in memory only, sent only to ${item.host}, and forgotten when the file is done or the app closes.`);
  return { ok: true };
}


function say(text) {
  st.notice = text;
  push();
}

function addLinks(text) {
  const links = P.splitLinks(text).map((l) => GH.shorthand(l) || l);
  const good = [];
  const bad = [];
  for (const l of links) {
    const n = P.normalizeLink(l);
    const no = n.error ? null : SI.notAllowed(n.url);
    if (n.error) bad.push(`${l.slice(0, 60)}: ${n.error}`);
    else if (no) bad.push(no.message);
    else good.push({ url: n.url, host: n.host, name: Q.safeFileName(Q.nameFromUrl(n.url)) });
  }
  const room = QU.MAX_ITEMS - queue.snapshot().length;
  const added = queue.add(good.slice(0, Math.max(0, room)));
  const parts = [];
  if (added.length) parts.push(`${added.length} added to the queue.`);
  if (good.length > added.length) parts.push(`The queue is full (${QU.MAX_ITEMS}).`);
  if (bad.length) parts.push(`Not added: ${bad.slice(0, 3).map((b) => b.replace(/\.+$/, '')).join('; ')}${bad.length > 3 ? ` and ${bad.length - 3} more` : ''}.`);
  say(parts.join(' ') || 'No link found.');
  return { added: added.length, refused: bad.length };
}

async function releaseAll() {
  const ids = queue.snapshot().filter((i) => i.state === 'ready' && i.verdict === 'clean').map((i) => i.id);
  if (!ids.length) {
    say('Nothing is ready to release without a warning.');
    return 0;
  }
  let saved = 0;
  for (const id of ids) {
    const r = await release(id, false);
    if (r && r.ok) saved += 1;
  }
  const held = queue.snapshot().filter((i) => i.state === 'ready').length;
  say(`Released ${saved} of ${ids.length} in queue order.${held ? ` ${held} still wait in quarantine: those have a warning or could not be saved.` : ''}`);
  return saved;
}

async function release(id, confirmed) {
  const item = queue.get(id);
  if (!item || item.state !== 'ready') return { ok: false };
  if (item.verdict !== 'clean' && !confirmed) return { ok: false, ask: true };
  try {
    const saved = await releaseFile(heldOf(item), st.dest, item.name, item.sha);
    markDownloaded(saved);
    discard(item);
    queue.markReleased(id, saved);
    let creditNote = '';
    if (item.credit) {
      try {
        const base = path.basename(saved).replace(/\.[A-Za-z0-9]{1,6}$/, '');
        const c = await writeText(st.dest, `${base} - credit.txt`, item.credit);
        creditNote = ` Credit saved as ${path.basename(c)}.`;
      } catch (err) {
        creditNote = ` The credit file could not be written (${err.code || err.message}).`;
      }
    }
    say(`${path.basename(saved)} saved to ${st.dest}.${creditNote}`);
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
  ipcMain.handle('app-version', () => app.getVersion());
  ipcMain.handle('clear-finished', () => queue.clearFinished());
  ipcMain.handle('release-all', () => releaseAll());
  ipcMain.handle('remove-all', () => {
    const total = queue.snapshot().length;
    const n = queue.removeAll();
    say(total ? `Removed ${n} of ${total}.` : 'The queue is empty.');
    return n;
  });
  ipcMain.handle('release', (e, id, confirmed) => release(id, Boolean(confirmed)));
  ipcMain.handle('line-mode', (e, mode) => {
    if (['auto', 'on', 'off'].includes(mode)) st.mode = mode;
    saveSoon();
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
  ipcMain.handle('open-nullreader', async (e, id) => {
    const item = queue.get(id);
    if (!item || item.state !== 'released' || item.verdict !== 'clean' || !item.saved || !RD.canRead(item.name) || !nullReaderHandles()) return false;
    try {
      await shell.openExternal(RD.readerLink(item.saved));
      say(`Asked Null Reader to open ${item.name}. It asks before it opens it.`);
      return true;
    } catch {
      say('Null Reader could not be opened.');
      return false;
    }
  });
  ipcMain.handle('show', (e, id) => {
    const item = queue.get(id);
    if (!item || item.state !== 'released' || !item.saved) return false;
    shell.showItemInFolder(item.saved);
    return true;
  });
  ipcMain.handle('incoming-answer', (e, add) => answerIncoming(add === true));
  ipcMain.handle('launcher-status', () => launcherReply().status);
  ipcMain.handle('launcher-install', () => {
    let r;
    try {
      const icon = fs.readFileSync(path.join(__dirname, '..', 'ui', 'icon.png'));
      r = winLauncher ? winLauncher.install() : L.installLauncher({ paths: launcherNow.launcherPaths(), running: launcherNow.runningAppImage(), iconPng: icon, version: app.getVersion() });
    } catch (err) {
      r = { error: `The launcher could not be added (${err && err.code ? err.code : 'error'}).` };
    }
    if (r.error) {
      say(r.error);
      return launcherReply({ ok: false });
    }
    say(`Added to your applications menu${r.shortcut ? ' and desktop' : ''}. nulldl: links (and the older dsdl: links) now open here, and always ask before anything is added.`);
    return launcherReply({ ok: true });
  });
  ipcMain.handle('launcher-remove', () => {
    try {
      if (winLauncher) winLauncher.remove();
      else L.removeLauncher({ paths: launcherNow.launcherPaths() });
    } catch (err) {
      say(`The launcher could not be removed (${err && err.code ? err.code : 'error'}).`);
      return launcherReply({ ok: false });
    }
    say('Removed from your applications menu and desktop; nulldl: and dsdl: links no longer open here.');
    return launcherReply({ ok: true });
  });
  ipcMain.handle('links-toggle', () => {
    const on = links.toggle();
    say(on ? 'Links are on for one link: use Open in browser or Open in Null Browser. They turn off by themselves after a minute.' : '');
    return on;
  });
  ipcMain.handle('clear-clipboard', () => {
    clipboard.clear();
    return true;
  });
  ipcMain.handle('open-nullbrowser', async (e, id) => {
    const item = queue.get(id);
    if (!item || !nullBrowserHandles()) return false;
    if (!links.use()) {
      say('Links are off. Open the menu and tap Links, then tap Open in Null Browser.');
      return false;
    }
    const link = P.normalizeLink(item.url);
    if (link.error) return false;
    try {
      await shell.openExternal(`nullbrowser:${link.url}`);
      say(`Asked Null Browser to open ${link.host}. Sign in there, then use Send link with sign-in to Null Downloader on the file's link.`);
      return true;
    } catch {
      say('Null Browser could not be opened.');
      return false;
    }
  });
  ipcMain.handle('open-browser', async (e, id) => {
    const item = queue.get(id);
    if (!item) return false;
    if (!links.use()) {
      say('Links are off. Open the menu and tap Links, then tap Open in browser.');
      return false;
    }
    const link = P.normalizeLink(item.url);
    if (link.error) return false;
    try {
      await shell.openExternal(link.url);
      say(`Opened ${link.host} in your browser. Sign in there, then use Add sign-in, or download it from the browser.`);
      return true;
    } catch {
      say('Your default browser could not be opened.');
      return false;
    }
  });
  ipcMain.handle('set-signin', (e, id, name, value) => setSignin(id, String(name || ''), value));
  ipcMain.handle('look-inside', (e, id) => lookInside(Number(id)));
  ipcMain.handle('clean-copy', (e, id) => cleanCopy(Number(id)));
  ipcMain.handle('verify-digest', (e, id, text) => verifyDigest(Number(id), typeof text === 'string' ? text.slice(0, 2000) : ''));
  ipcMain.handle('copy-extract', (e, id) => copyExtract(Number(id)));
  ipcMain.handle('add-update', (e, platform) => {
    if (platform !== 'android' && platform !== 'desktop' && platform !== 'windows') return 0;
    const added = queue.add([{ url: GH.updateUrl(platform), host: 'github.com', name: `Null ${GH.platformName(platform)} apps (testing)` }]);
    say(`Looking up the newest testing builds of the Null ${GH.platformName(platform)} apps. Tick the ones you want, then they download like any file.`);
    return added.length;
  });
  ipcMain.handle('ai-key', (e, provider, key, model) => setAiKey(String(provider || ''), key, model));
  ipcMain.handle('ai-forget', () => {
    ai.keys.clear();
    say('The analysis keys were forgotten.');
    return true;
  });
  ipcMain.handle('analyze', (e, id, provider) => analyze(Number(id), String(provider || '')));
  ipcMain.handle('forget-signin', (e, id) => {
    const had = secrets.delete(id);
    push();
    return had;
  });
  ipcMain.handle('page-pick', (e, id, hrefs) => {
    const item = queue.get(id);
    if (!item || item.state !== 'page' || !item.page || !Array.isArray(hrefs)) return 0;
    const wanted = new Set(hrefs.filter((h) => typeof h === 'string'));
    const picked = item.page.files.filter((f) => wanted.has(f.href)).map((f) => ({ url: f.href, host: f.host, name: f.name, expect: f.digest || '' }));
    const added = queue.addAfter(id, picked);
    if (added.length) {
      const queuedNote = `${(item.picked || 0) + added.length} queued`;
      item.reason = /^GitHub /.test(item.reason || '') ? `${item.reason.split(' — ')[0]} — ${queuedNote}` : `${queuedNote} from this page`;
      item.picked = (item.picked || 0) + added.length;
    }
    say(added.length ? `${added.length} file${added.length === 1 ? '' : 's'} from ${item.host} added to the queue.` : 'Nothing ticked.');
    return added.length;
  });
  ipcMain.handle('page-as-file', (e, id) => queue.asFile(id));
  ipcMain.handle('page-feed', (e, id, href) => {
    const item = queue.get(id);
    if (!item || item.state !== 'page' || !item.page || !Array.isArray(item.page.feeds)) return 0;
    const f = item.page.feeds.find((x) => x.href === href);
    if (!f) return 0;
    const added = queue.addAfter(id, [{ url: f.href, host: f.host, name: Q.safeFileName(f.title) }]);
    say(`The feed ${f.title} is being read.`);
    return added.length;
  });
  ipcMain.handle('book-queue', (e, id, key, wantCredit) => {
    const item = queue.get(id);
    if (!item || item.state !== 'book' || !item.book) return 0;
    const book = item.book;
    const f = book.formats.find((x) => x.key === key);
    if (!f) return 0;
    const credit = wantCredit === true ? SI.credit(book, item.url) : '';
    const entries = SI.entries(book, f, credit);
    const room = Math.max(0, QU.MAX_ITEMS - queue.snapshot().length);
    const added = queue.addAfter(id, entries.slice(0, room));
    if (!added.length) {
      say(`The queue is full (${QU.MAX_ITEMS}).`);
      return 0;
    }
    item.reason = `queued: ${f.label}${credit ? ', with a credit file' : ''}`;
    let note = '';
    if (book.site === 'gutenberg') {
      st.gutenbergQueued = (st.gutenbergQueued || 0) + 1;
      if (st.gutenbergQueued === G.BATCH_NOTE + 1) note = ' Project Gutenberg asks that many books not be fetched from its website in a row: for larger collections, use one of its mirrors or its offline catalogue.';
    }
    say(`${added.length === 1 ? added[0].name : `${added.length} files of ${book.title}`} added to the queue.${entries.length > added.length ? ` ${entries.length - added.length} did not fit (the queue holds ${QU.MAX_ITEMS}).` : ''}${note}`);
    return added.length;
  });
  ipcMain.handle('feed-pick', (e, id, keys) => {
    const item = queue.get(id);
    if (!item || item.state !== 'feed' || !item.feed || !Array.isArray(keys)) return 0;
    const wanted = new Set(keys.filter((k) => typeof k === 'string'));
    const picked = item.feed.episodes.filter((ep) => wanted.has(ep.key)).sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
    const added = queue.addAfter(id, picked.map((ep) => episodeEntry(item.feed.title, ep)));
    if (added.length) {
      item.picked = (item.picked || 0) + added.length;
      item.reason = `${item.picked} queued from this feed`;
    }
    say(added.length ? `${added.length} episode${added.length === 1 ? '' : 's'} of ${item.feed.title} added to the queue.` : 'Nothing ticked.');
    return added.length;
  });
  ipcMain.handle('feed-follow', (e, id) => {
    const item = queue.get(id);
    if (!item || item.state !== 'feed' || !item.feed) return false;
    if (feedState.list.some((f) => f.url === item.feed.url)) return true;
    if (feedState.list.length >= FD.MAX_FEEDS) {
      say(`At most ${FD.MAX_FEEDS} feeds can be followed.`);
      return false;
    }
    const f = FD.cleanFeed({ url: item.feed.url, title: item.feed.title, seen: item.feed.episodes.map((ep) => ep.key), checked: new Date().toISOString() });
    if (!f) return false;
    feedState.list.push(f);
    saveFeeds();
    say(`Following ${f.title}. New episodes are added to the queue when the app starts and every 6 hours; what is already listed is not downloaded unless you tick it.`);
    return true;
  });
  ipcMain.handle('feed-unfollow', (e, url) => {
    const before = feedState.list.length;
    feedState.list = feedState.list.filter((f) => f.url !== url);
    if (feedState.list.length !== before) {
      saveFeeds();
      say('No longer following that feed. Episodes already downloaded stay where they are.');
    }
    return before !== feedState.list.length;
  });
  ipcMain.handle('feed-check', (e, url) => {
    const targets = url ? feedState.list.filter((f) => f.url === url) : feedState.list;
    for (const f of targets) feedState.forced.add(f.url);
    feedTick(true);
    return targets.length;
  });
  ipcMain.handle('stage-disk', async (e, id) => {
    const item = queue.get(id);
    if (!item || item.state !== 'room') return false;
    try {
      await moveToDisk(item);
    } catch (err) {
      say(`${item.name} could not be moved to disk: ${err.code || err.message}`);
      return false;
    }
    say(`${item.name} is staged on disk in ${st.disk.dir}; it is still checked there before release.`);
    return queue.setStage(id, 'disk');
  });
  ipcMain.handle('choose-folder', async () => {
    if (!st.win) return st.dest;
    const r = await dialog.showOpenDialog(st.win, { title: 'Save released files in', defaultPath: st.dest, properties: ['openDirectory', 'createDirectory'] });
    if (!r.canceled && r.filePaths[0]) {
      st.dest = r.filePaths[0];
      st.destPicked = true;
      saveSoon();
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
    title: 'Null Downloader',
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
      backgroundThrottling: false,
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
  if (st.closing) return;
  saveNow();
  st.closing = true;
  if (st.hand) st.hand.close();
  try {
    queue.stopAll();
  } catch {}
  if (st.ram && !ramInUse()) R.removeRamDir(st.ram.dir);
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

const primary = app.requestSingleInstanceLock({ links: L.linksFromArgv(process.argv.slice(1)) });
if (!primary) {
  app.exit(0);
} else {
  app.on('second-instance', (e, argv, cwd, data) => {
    const links = data && Array.isArray(data.links) ? data.links : L.linksFromArgv(Array.isArray(argv) ? argv.slice(1) : []);
    if (links.length && st.ram) offer(links, 'another app');
    else if (st.win) {
      if (st.win.isMinimized()) st.win.restore();
      st.win.focus();
    }
  });

  app.whenReady().then(() => {
    Menu.setApplicationMenu(null);
    st.ram = R.openRamDir(base.dir);
    st.data = app.getPath('userData');
    st.disk = openDisk(path.join(st.data, 'staging'));
    st.dest = defaultDest();
    st.ses = session.fromPartition('null-downloader-net');
    harden(session.defaultSession);
    harden(st.ses);
    const notes = restore();
    const loaded = FD.load(st.data);
    feedState.list = loaded.feeds;
    if (loaded.problem) notes.push(`Note: ${loaded.problem}.`);
    feedState.timer = setInterval(() => feedTick(false), 30000);
    feedState.timer.unref();
    setTimeout(() => feedTick(false), 15000).unref();
    registerIpc();
    createWindow();
    if (!base.ram && !IS_WIN) notes.push('No RAM folder (/dev/shm) here: downloads are held in the temporary folder instead.');
    if (notes.length) say(notes.join(' '));
    const first = L.linksFromArgv(process.argv.slice(1));
    if (first.length) offer(first, 'the command line');
    let nbWas = nullBrowserHandles();
    let nrWas = nullReaderHandles();
    let linksWas = false;
    setInterval(() => {
      const now = nullBrowserHandles();
      const nr = nullReaderHandles();
      const on = links.armed();
      if (now !== nbWas || nr !== nrWas || on !== linksWas) {
        nbWas = now;
        nrWas = nr;
        linksWas = on;
        push();
      }
    }, 5000).unref();
    if (st.ram.fixed) {
      H.startServer(st.ram.dir, (msg) => {
        offer(msg.links, msg.from, msg.quiet);
        return { ok: true, waiting: incoming.length };
      }, () => offenders.take(), { platform: process.platform }).then((h) => {
        if (st.closing && h) h.close();
        else st.hand = h;
      });
    }
  });

  app.on('window-all-closed', () => app.quit());
  app.on('before-quit', cleanup);
  app.on('quit', cleanup);
  process.on('exit', cleanup);
}
