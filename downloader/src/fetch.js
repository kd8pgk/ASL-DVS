const fs = require('node:fs');
const S = require('./slow');
const Q = require('./quarantine');

const PIECE_BYTES = 256 * 1024;
const STALL_MS = 60000;
const RETRIES = 5;
const SLOW_RETRY_MS = 5 * 60 * 1000;
const MAX_HOPS = 5;
const WINDOW_MS = 2000;
const ROOM_EVERY_BYTES = 16 * 1024 * 1024;

function redirectProblem(from, to) {
  let next;
  try {
    next = new URL(to, from);
  } catch {
    return 'the site sent a bad redirect';
  }
  if (next.protocol !== 'https:' && next.protocol !== 'http:') return 'the redirect leaves the web';
  if (new URL(from).protocol === 'https:' && next.protocol === 'http:') return 'the redirect drops https';
  if (next.username || next.password) return 'the redirect carries a password';
  return '';
}

function rangeFor(got, slow, ranged, piece) {
  if (slow && ranged) return `bytes=${got}-${got + piece - 1}`;
  if (got > 0) return `bytes=${got}-`;
  return '';
}

function fetchToFile(job, deps) {
  const open = deps.open;
  const meter = deps.meter || S.createMeter();
  const slow = deps.slow || (() => false);
  const onProgress = deps.onProgress || (() => {});
  const room = deps.room || (() => true);
  const now = deps.now || Date.now;
  const stallMs = deps.stallMs || STALL_MS;
  const piece = deps.pieceBytes || PIECE_BYTES;
  const backoff = deps.backoffMs || S.backoffMs;
  const slowRetryMs = deps.slowRetryMs || SLOW_RETRY_MS;

  let fd = null;
  let req = null;
  let dead = false;
  let timer = null;
  let stall = null;
  let tries = 0;
  let ranged = true;
  let resolveFn;
  const promise = new Promise((r) => {
    resolveFn = r;
  });

  try {
    fd = fs.openSync(job.file, fs.existsSync(job.file) ? 'r+' : 'w+', 0o600);
    const size = fs.fstatSync(fd).size;
    if (!(job.got >= 0) || job.got > size) job.got = size;
    if (size > job.got) fs.ftruncateSync(fd, job.got);
  } catch (err) {
    resolveFn({ ok: false, reason: `the RAM folder could not be written (${err.code || err.message})` });
    return { promise, abort() {} };
  }
  if (job.got === 0) job.validator = '';

  const clearTimers = () => {
    if (timer) clearTimeout(timer);
    if (stall) clearTimeout(stall);
    timer = null;
    stall = null;
  };
  const drop = () => {
    const r = req;
    req = null;
    if (r) {
      try {
        r.abort();
      } catch {}
    }
  };
  const finish = (result) => {
    if (dead) return;
    dead = true;
    clearTimers();
    drop();
    try {
      fs.closeSync(fd);
    } catch {}
    job.retrying = null;
    job.rate = 0;
    resolveFn(result);
  };
  const restart = () => {
    job.got = 0;
    job.validator = '';
    fs.ftruncateSync(fd, 0);
  };
  const retry = (reason, progressed) => {
    if (dead) return;
    clearTimers();
    drop();
    tries = progressed ? 1 : tries + 1;
    const wait = tries > RETRIES ? slowRetryMs : backoff(tries);
    job.retrying = { reason, at: now() + wait };
    job.rate = 0;
    onProgress(job);
    timer = setTimeout(() => {
      timer = null;
      job.retrying = null;
      attempt();
    }, wait);
  };

  function attempt() {
    if (dead) return;
    const t0 = now();
    let hops = 0;
    let url = job.url;
    let gotHere = 0;
    let winStart = t0;
    let winBytes = 0;
    let sinceRoom = 0;
    let settled = false;
    const asked = rangeFor(job.got, slow(), ranged, piece);
    const headers = { Accept: '*/*', 'Accept-Encoding': 'identity' };
    if (asked) {
      headers.Range = asked;
      if (job.validator) headers['If-Range'] = job.validator;
    }
    const once = (fn) => (...a) => {
      if (settled || dead) return;
      settled = true;
      if (stall) clearTimeout(stall);
      stall = null;
      fn(...a);
    };
    const armStall = () => {
      if (stall) clearTimeout(stall);
      stall = setTimeout(once(() => retry('the line stalled', gotHere > 0)), stallMs);
    };
    const secret = typeof deps.secret === 'function' ? deps.secret() : null;
    const home = new URL(job.url).origin;
    const send = (target, withSecret) => {
      const h = { ...headers };
      if (withSecret && secret) h[secret.name] = secret.value;
      let r;
      try {
        r = open({ url: target, headers: h });
      } catch {
        finish({ ok: false, reason: 'the address could not be opened' });
        return;
      }
      req = r;
      wire(r, withSecret);
      r.end();
    };
    armStall();
    send(url, true);

    function wire(mine, withSecret) {
      mine.on('redirect', (status, method, location) => {
        if (dead || req !== mine) return;
        const problem = redirectProblem(url, location);
        hops += 1;
        if (problem || hops > MAX_HOPS) {
          once(() => finish({ ok: false, reason: problem || 'too many redirects' }))();
          return;
        }
        url = new URL(location, url).href;
        job.finalUrl = url;
        if (withSecret && secret && new URL(url).origin !== home) {
          req = null;
          try {
            mine.abort();
          } catch {}
          send(url, false);
          return;
        }
        mine.followRedirect();
      });
      mine.on('response', (res) => {
        if (dead || settled || req !== mine) return;
        meter.wait(now() - t0);
        const h = res.headers || {};
        const code = res.statusCode;
        if (code === 401 || code === 403) return once(() => finish({ ok: false, login: true, refused: Boolean(secret), reason: secret ? 'The site refused the sign-in.' : 'This site asks for a sign-in.' }))();
        if (code === 416) {
          if (job.total && job.got >= job.total) return once(() => finish({ ok: true }))();
          return once(() => {
            restart();
            retry('the site refused the resume point', false);
          })();
        }
        if (code === 408 || code === 429 || code >= 500) return once(() => retry(`the site answered ${code}`, false))();
        if (code < 200 || code >= 300) return once(() => finish({ ok: false, reason: `the site answered ${code}` }))();
        if (code === 206) {
          const cr = S.parseContentRange(S.header(h, 'content-range'));
          if (!cr || cr.start !== job.got) {
            return once(() => {
              restart();
              retry('the site sent the wrong part', false);
            })();
          }
          if (cr.total) job.total = cr.total;
        } else {
          if (asked && !asked.endsWith('-')) ranged = false;
          if (job.got > 0) restart();
          const len = Number(S.header(h, 'content-length'));
          job.total = len > 0 ? len : 0;
        }
        const cd = Q.dispositionName(S.header(h, 'content-disposition'));
        if (cd) job.serverName = cd;
        job.type = S.header(h, 'content-type') || job.type || '';
        job.validator = S.header(h, 'etag') || S.header(h, 'last-modified') || job.validator || '';
        if (job.total && !room(job.total - job.got)) {
          return once(() => finish({ ok: false, room: true, reason: 'not enough room in the RAM folder for this file' }))();
        }
        onProgress(job);
        res.on('data', (c) => {
          if (dead || settled || req !== mine) return;
          try {
            fs.writeSync(fd, c, 0, c.length, job.got);
          } catch (err) {
            once(() => finish({ ok: false, reason: `the RAM folder is full or could not be written (${err.code || err.message})` }))();
            return;
          }
          job.got += c.length;
          gotHere += c.length;
          winBytes += c.length;
          sinceRoom += c.length;
          armStall();
          const t = now();
          if (t - winStart >= WINDOW_MS) {
            meter.transfer(winBytes, t - winStart);
            job.rate = Math.round((winBytes * 1000) / (t - winStart));
            winStart = t;
            winBytes = 0;
            onProgress(job);
          }
          if (sinceRoom >= ROOM_EVERY_BYTES) {
            sinceRoom = 0;
            if (!room(ROOM_EVERY_BYTES)) once(() => finish({ ok: false, room: true, reason: 'the RAM folder is running out of room' }))();
          }
        });
        res.on('end', once(() => {
          const t = now();
          if (winBytes && t > winStart) {
            meter.transfer(winBytes, t - winStart);
            job.rate = Math.round((winBytes * 1000) / Math.max(1, t - winStart));
          }
          if (job.total && job.got > job.total) {
            restart();
            retry('the file came out longer than the site said', false);
            return;
          }
          const pieceAsk = code === 206 && asked && !asked.endsWith('-');
          const more = job.total ? job.got < job.total : pieceAsk && gotHere >= piece;
          if (more && pieceAsk && gotHere > 0) {
            tries = 0;
            onProgress(job);
            req = null;
            attempt();
            return;
          }
          if (job.total && job.got < job.total) {
            retry('the line dropped', gotHere > 0);
            return;
          }
          finish({ ok: true });
        }));
        const broken = once(() => retry('the line dropped', gotHere > 0));
        res.on('aborted', broken);
        res.on('error', broken);
      });
      mine.on('error', (err) => {
        if (dead || req !== mine) return;
        once(() => retry(`the line dropped (${(err && err.code) || 'network error'})`, gotHere > 0))();
      });
    }
  }

  attempt();
  return {
    promise,
    abort() {
      finish({ ok: false, aborted: true, reason: 'stopped' });
    },
  };
}

module.exports = { PIECE_BYTES, STALL_MS, RETRIES, SLOW_RETRY_MS, MAX_HOPS, redirectProblem, rangeFor, fetchToFile };
