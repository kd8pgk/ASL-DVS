const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const REPO = 'kd8pgk/ASL-DVS';
const API = 'https://api.github.com';
const WEB = 'https://github.com';
const FILE_HOSTS = ['objects.githubusercontent.com', 'release-assets.githubusercontent.com'];
const KINDS = {
  linux: { tag: 'desktop-v', name: (v) => `NodeController-${v}.AppImage`, magic: (b) => b.length > 10 && b.readUInt32BE(0) === 0x7f454c46 && b[8] === 0x41 && b[9] === 0x49 && b[10] === 2 },
  win32: { tag: 'desktop-win-v', name: (v) => `NodeControllerWin-${v}.exe`, magic: (b) => b.length > 1 && b[0] === 0x4d && b[1] === 0x5a },
};
const LIMITS = { minSize: 30e6, maxSize: 500e6, idleMs: 30000, retryMs: 4000, tries: 5, spare: 20e6 };
const MAX_HOPS = 5;
const MAX_TEXT = 2e6;

function fail(code, message) {
  const err = new Error(message);
  err.code = code;
  return err;
}

function parseVersion(text) {
  const m = /^(\d{1,5})\.(\d{1,5})\.(\d{1,5})$/.exec(String(text));
  return m ? m.slice(1).map(Number) : null;
}

function newer(a, b) {
  const x = parseVersion(a);
  const y = parseVersion(b);
  if (!x || !y) return false;
  for (let i = 0; i < 3; i += 1) if (x[i] !== y[i]) return x[i] > y[i];
  return false;
}

function newestVersion(refs, kind) {
  let best = '';
  for (const r of Array.isArray(refs) ? refs : []) {
    const name = r && typeof r.ref === 'string' ? r.ref : '';
    const lead = `refs/tags/${kind.tag}`;
    if (!name.startsWith(lead)) continue;
    const v = name.slice(lead.length);
    if (parseVersion(v) && (!best || newer(v, best))) best = v;
  }
  return best;
}

function pickAsset(release, kind, version, limits = LIMITS) {
  if (!release || release.draft || release.tag_name !== `${kind.tag}${version}`) return null;
  const name = kind.name(version);
  const a = (Array.isArray(release.assets) ? release.assets : []).find((x) => x && x.name === name);
  const sha = a && /^sha256:([0-9a-f]{64})$/i.exec(String(a.digest || ''));
  if (!sha || !Number.isSafeInteger(a.size) || a.size < limits.minSize || a.size > limits.maxSize) return null;
  return { version, name, size: a.size, sha: sha[1].toLowerCase() };
}

function allowUpdateRequest(url, test = '') {
  let u;
  try {
    u = new URL(url);
  } catch {
    return false;
  }
  if (test) return u.origin === new URL(test).origin;
  if (u.protocol !== 'https:' || u.port || u.username || u.password) return false;
  if (u.hostname === 'api.github.com') return u.pathname.startsWith(`/repos/${REPO}/`);
  if (u.hostname === 'github.com') return u.pathname.startsWith(`/${REPO}/releases/download/`);
  return FILE_HOSTS.includes(u.hostname);
}

function newPath(running, version, platform = process.platform) {
  const base = (platform === 'win32' ? path.win32 : path).basename(running);
  const m = /^(NodeController(?:Win)?-)\d+\.\d+\.\d+(?: ?\(\d+\))?(\.AppImage|\.exe)$/i.exec(base);
  return m ? `${running.slice(0, running.length - base.length)}${m[1]}${version}${m[2]}` : running;
}

function ownLeftover(file) {
  return typeof file === 'string' && path.isAbsolute(file) && /^NodeController[^/\\]*(\.new|\.old|\.exe)$/i.test(path.basename(file));
}

function sizeOf(file) {
  try {
    return fs.statSync(file).size;
  } catch {
    return 0;
  }
}

function unlink(file) {
  try {
    fs.unlinkSync(file);
    return true;
  } catch (err) {
    return err.code === 'ENOENT';
  }
}

function sha256(file) {
  return new Promise((resolve, reject) => {
    const h = crypto.createHash('sha256');
    fs.createReadStream(file, { highWaterMark: 1 << 20 }).on('error', reject).on('data', (d) => h.update(d)).on('end', () => resolve(h.digest('hex')));
  });
}

function firstBytes(file) {
  const fd = fs.openSync(file, 'r');
  try {
    const b = Buffer.alloc(16);
    return b.subarray(0, fs.readSync(fd, b, 0, 16, 0));
  } finally {
    fs.closeSync(fd);
  }
}

function freeSpace(dir) {
  try {
    const s = fs.statfsSync(dir);
    return s.bavail * s.bsize;
  } catch {
    return Infinity;
  }
}

function wait(ms, signal) {
  return new Promise((resolve, reject) => {
    const stop = () => {
      clearTimeout(timer);
      reject(fail('stopped', 'Stopped.'));
    };
    const timer = setTimeout(() => {
      signal.removeEventListener('abort', stop);
      resolve();
    }, ms);
    if (signal.aborted) stop();
    else signal.addEventListener('abort', stop, { once: true });
  });
}

async function persistently(fn, tries = 6, ms = 300) {
  for (let i = 1; ; i += 1) {
    try {
      return fn();
    } catch (err) {
      if (i >= tries || !['EBUSY', 'EPERM', 'EACCES'].includes(err.code)) throw err;
      await new Promise((r) => setTimeout(r, ms));
    }
  }
}

function createRequester({ net, getSession, allow, idleMs }) {
  return function get(url, { headers = {}, signal, onHead, onData }) {
    return new Promise((resolve, reject) => {
      if (!allow(url)) {
        reject(fail('refused', 'The download pointed to an address that is not GitHub.'));
        return;
      }
      const req = net.request({ url, session: getSession(), redirect: 'manual', credentials: 'omit', cache: 'no-store' });
      let timer = null;
      let done = false;
      let hops = 0;
      const end = (err, value) => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        signal.removeEventListener('abort', stop);
        if (err) {
          req.abort();
          reject(err);
        } else resolve(value);
      };
      const stop = () => end(fail('stopped', 'Stopped.'));
      const touch = () => {
        clearTimeout(timer);
        timer = setTimeout(() => end(fail('net', 'Nothing arrived for a while.')), idleMs);
      };
      if (signal.aborted) {
        stop();
        return;
      }
      signal.addEventListener('abort', stop, { once: true });
      for (const [k, v] of Object.entries({ 'User-Agent': 'NodeControllerDesktop', ...headers })) req.setHeader(k, v);
      req.on('error', (err) => end(fail('net', String(err && err.message ? err.message : err))));
      req.on('redirect', (status, method, to) => {
        hops += 1;
        if (hops > MAX_HOPS || !allow(to)) {
          end(fail('refused', 'The download pointed to an address that is not GitHub.'));
          return;
        }
        touch();
        req.followRedirect();
      });
      req.on('response', (res) => {
        const guard = (fn) => (arg) => {
          if (done) return;
          try {
            fn(arg);
          } catch (err) {
            end(err);
          }
        };
        res.on('error', (err) => end(fail('net', String(err && err.message ? err.message : err))));
        res.on('aborted', () => end(fail('net', 'The connection closed early.')));
        guard(() => {
          touch();
          onHead(res.statusCode, res.headers);
        })();
        if (done) return;
        res.on('data', guard((d) => {
          touch();
          onData(d);
        }));
        res.on('end', () => end(null, true));
      });
      touch();
      req.end();
    });
  };
}

function statusError(status) {
  if (status === 403 || status === 429) return fail('busy', 'GitHub is not answering more questions from this address for now. Try again in an hour.');
  if (status === 404) return fail('gone', 'The new version is not ready on GitHub yet. Try again in a few minutes.');
  return fail(status >= 500 ? 'net' : 'http', `GitHub answered with an error (${status}). Try again later.`);
}

function createUpdater(opts) {
  const { platform, version, dir, getRunning, get, menuCopy, onState, log, test = '' } = opts;
  const limits = { ...LIMITS, ...(opts.limits || {}) };
  const kind = KINDS[platform];
  const api = test || API;
  const web = test || WEB;
  const listFile = path.join(dir, 'leftovers.json');
  let state = { state: 'idle' };
  let busy = null;
  let placing = false;
  let ready = null;
  let sentAt = 0;

  const available = () => Boolean(kind && getRunning());

  function status() {
    return { available: available(), ...state };
  }

  function set(next, quiet) {
    state = next;
    const now = Date.now();
    if (quiet && now - sentAt < 200) return;
    sentAt = now;
    onState(status());
  }

  function leftovers() {
    try {
      const l = JSON.parse(fs.readFileSync(listFile, 'utf8'));
      return Array.isArray(l) ? l.filter(ownLeftover) : [];
    } catch {
      return [];
    }
  }

  function remember(files) {
    if (!files.length) {
      unlink(listFile);
      return;
    }
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(listFile, JSON.stringify(files));
  }

  function sweep() {
    const list = leftovers();
    if (!list.length) return 0;
    const running = getRunning();
    const left = list.filter((f) => f !== running && !unlink(f));
    remember(left);
    return left.length;
  }

  async function text(url, signal) {
    const parts = [];
    let size = 0;
    await get(url, {
      signal,
      headers: { Accept: 'application/vnd.github+json' },
      onHead: (code) => {
        if (code !== 200) throw statusError(code);
      },
      onData: (d) => {
        size += d.length;
        if (size > MAX_TEXT) throw fail('http', 'GitHub sent an answer that is too long.');
        parts.push(Buffer.from(d));
      },
    });
    try {
      return JSON.parse(Buffer.concat(parts).toString('utf8'));
    } catch {
      throw fail('http', 'GitHub sent an answer that could not be read. Try again later.');
    }
  }

  async function lookUp(signal) {
    const latest = newestVersion(await text(`${api}/repos/${REPO}/git/matching-refs/tags/${kind.tag}`, signal), kind);
    if (!latest) throw fail('http', 'No version was found on GitHub. Try again later.');
    if (!newer(latest, version)) return null;
    const asset = pickAsset(await text(`${api}/repos/${REPO}/releases/tags/${kind.tag}${latest}`, signal), kind, latest, limits);
    if (!asset) throw statusError(404);
    return asset;
  }

  async function piece(asset, part, signal) {
    const have = sizeOf(part);
    const fd = fs.openSync(part, have ? 'r+' : 'w');
    let got = have;
    try {
      await get(`${web}/${REPO}/releases/download/${kind.tag}${asset.version}/${asset.name}`, {
        signal,
        headers: have ? { Range: `bytes=${have}-` } : {},
        onHead: (code, headers) => {
          const range = String([].concat(headers['content-range'] || '')[0]);
          if (code === 206 && have && range.startsWith(`bytes ${have}-`)) return;
          if (code === 200 || code === 206 || code === 416) {
            fs.ftruncateSync(fd, 0);
            got = 0;
            if (code === 200) return;
            throw fail('net', 'The download has to start again.');
          }
          throw statusError(code);
        },
        onData: (d) => {
          if (got + d.length > asset.size) throw fail('bad', 'The download is bigger than GitHub says it is. Nothing was replaced.');
          let off = 0;
          while (off < d.length) off += fs.writeSync(fd, d, off, d.length - off, got + off);
          got += d.length;
          set({ state: 'downloading', version: asset.version, got, size: asset.size }, true);
        },
      });
    } finally {
      fs.closeSync(fd);
    }
  }

  async function download(asset, part, signal) {
    let tries = 0;
    set({ state: 'downloading', version: asset.version, got: sizeOf(part), size: asset.size });
    while (sizeOf(part) !== asset.size) {
      const had = sizeOf(part);
      if (had > asset.size) unlink(part);
      try {
        await piece(asset, part, signal);
      } catch (err) {
        if (err.code !== 'net') {
          if (err.code === 'bad') unlink(part);
          throw err;
        }
        log(`update: the download stopped at ${sizeOf(part)} of ${asset.size}: ${err.message}`);
      }
      const got = sizeOf(part);
      if (got === asset.size) return;
      tries = got > had ? 1 : tries + 1;
      if (tries > limits.tries) throw fail('net', 'The connection keeps stopping. Press Update to carry on from here.');
      set({ state: 'downloading', version: asset.version, got, size: asset.size, waiting: true });
      await wait(limits.retryMs, signal);
    }
  }

  async function check(asset, part) {
    set({ state: 'checking-file', version: asset.version });
    if ((await sha256(part)) !== asset.sha || !kind.magic(firstBytes(part))) {
      unlink(part);
      throw fail('bad', 'The download does not match what GitHub lists, so it was thrown away. Nothing was replaced. Press Update to try again.');
    }
  }

  function roomFor(asset, part, folder) {
    const need = asset.size - Math.min(sizeOf(part), asset.size);
    const same = fs.statSync(dir).dev === fs.statSync(folder).dev;
    const short = same ? need + asset.size + limits.spare > freeSpace(folder)
      : need + limits.spare > freeSpace(dir) || asset.size + limits.spare > freeSpace(folder);
    if (short) throw fail('room', `There is not enough room on this computer. Make about ${Math.ceil((need + asset.size + limits.spare) / 1e6)} MB free and try again.`);
  }

  function writable(folder) {
    const probe = path.join(folder, `NodeController-${process.pid}.new`);
    try {
      fs.writeFileSync(probe, '');
      return true;
    } catch {
      return false;
    } finally {
      unlink(probe);
    }
  }

  async function place(asset, part, running) {
    const target = newPath(running, asset.version);
    const tmp = `${target}.new`;
    unlink(tmp);
    remember([...leftovers(), tmp]);
    try {
      await fs.promises.copyFile(part, tmp);
      if (platform !== 'win32') fs.chmodSync(tmp, 0o755);
      const fh = await fs.promises.open(tmp, 'r+');
      try {
        await fh.sync();
      } finally {
        await fh.close();
      }
      if ((await sha256(tmp)) !== asset.sha) throw fail('bad', 'The new version could not be written correctly. Nothing was replaced.');
      let old = target === running ? '' : running;
      if (platform === 'win32' && target === running) {
        old = `${running}.${Date.now()}.old`;
        await persistently(() => fs.renameSync(running, old));
        try {
          await persistently(() => fs.renameSync(tmp, target));
        } catch (err) {
          fs.renameSync(old, running);
          throw err;
        }
      } else {
        await persistently(() => fs.renameSync(tmp, target));
      }
      const keep = leftovers().filter((f) => f !== tmp && f !== target);
      if (old && !unlink(old)) keep.push(old);
      remember(keep);
    } catch (err) {
      unlink(tmp);
      remember(leftovers().filter((f) => f !== tmp));
      throw err;
    }
    return target;
  }

  function tidy(keep) {
    let names = [];
    try {
      names = fs.readdirSync(dir);
    } catch {
      return;
    }
    for (const n of names) if (n.endsWith('.part') && n !== keep) unlink(path.join(dir, n));
  }

  async function run(signal) {
    const running = fs.realpathSync(getRunning());
    const folder = path.dirname(running);
    set({ state: 'looking' });
    const asset = await lookUp(signal);
    if (!asset) {
      tidy('');
      set({ state: 'newest', version });
      return;
    }
    if (!writable(folder)) throw fail('folder', `The app cannot replace itself in ${folder}, because this user may not write there. Move it to a folder of your own first.`);
    const name = `${asset.name}.${asset.sha.slice(0, 12)}.part`;
    const part = path.join(dir, name);
    fs.mkdirSync(dir, { recursive: true });
    tidy(name);
    roomFor(asset, part, folder);
    log(`update: getting ${asset.version}, ${sizeOf(part)} of ${asset.size} bytes are here already`);
    await download(asset, part, signal);
    await check(asset, part);
    if (signal.aborted) throw fail('stopped', 'Stopped.');
    placing = true;
    const file = await place(asset, part, running);
    ready = { version: asset.version, file };
    unlink(part);
    let note = '';
    try {
      const r = menuCopy({ file, version: asset.version });
      if (r && r.error) note = r.error;
    } catch (err) {
      note = String(err && err.code ? err.code : err);
    }
    log(`update: ${asset.version} is in place${note ? `, but the menu copy was not updated: ${note}` : ''}`);
    set({ state: 'ready', version: asset.version, note: note ? 'The copy the menu starts could not be updated. Press Update menu copy after the restart.' : '' });
  }

  async function start() {
    if (busy || ready || !available()) return status();
    busy = new AbortController();
    try {
      await run(busy.signal);
    } catch (err) {
      const got = state.state === 'downloading' ? { got: state.got, size: state.size, version: state.version } : {};
      if (err.code === 'stopped') {
        log('update: stopped by the user');
        set({ state: 'stopped', ...got });
      } else {
        log(`update failed: ${err.code || ''} ${err.message}`);
        const known = ['net', 'busy', 'gone', 'http', 'refused', 'bad', 'room', 'folder'].includes(err.code);
        const words = !known ? 'The update did not work. Nothing was replaced. See diagnostics.log.'
          : err.code === 'net' && !got.size ? 'GitHub could not be reached. Check the internet connection and try again.' : err.message;
        set({ state: 'failed', text: words, ...got });
      }
    } finally {
      busy = null;
      placing = false;
    }
    return status();
  }

  function stop() {
    if (busy && !placing) busy.abort();
  }

  return { start, stop, status, sweep, ready: () => ready };
}

module.exports = { createUpdater, createRequester, allowUpdateRequest, parseVersion, newer, newestVersion, pickAsset, newPath, ownLeftover, KINDS, LIMITS, REPO, API, WEB, FILE_HOSTS };
