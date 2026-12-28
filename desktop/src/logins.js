const { PAGES, originOf } = require('./node');

const LOGIN_PAGES = ['controller', 'sysmon', 'nodemon', 'talker', 'lastheard', 'recorder', 'wifimon', 'piper', 'pibrary'];
const LAST = ['pibrary'];
const LOGIN_PATH = '/api/login';
const LOGOUT_PATH = '/api/logout';
const STATE_PATH = '/api/whoami';
const STATE_PATHS = { piper: '/api/status' };
const PATHS = [LOGIN_PATH, STATE_PATH, ...Object.values(STATE_PATHS)];
const MAX_PASSWORD = 512;
const MAX_ANSWER = 256 * 1024;
const ASK_MS = 10000;

const pageOf = (id) => PAGES.find((p) => p.id === id);
const labelOf = (id) => (pageOf(id) || { label: id }).label;

function statePath(pageId) {
  return Object.hasOwn(STATE_PATHS, pageId) ? STATE_PATHS[pageId] : STATE_PATH;
}

function allowLoginRequest(url, hosts) {
  try {
    const u = new URL(url);
    if (u.protocol !== 'http:' && u.protocol !== 'https:') return false;
    if (u.username || u.password || u.search || u.hash) return false;
    return hosts.includes(u.hostname.replace(/^\[|\]$/g, '').toLowerCase()) && PATHS.includes(u.pathname);
  } catch {
    return false;
  }
}

function fail(code, message) {
  return Object.assign(new Error(message || code), { code });
}

function createAsker({ net, getSession, idleMs = ASK_MS }) {
  return function ask(node, target, pathName, { cookie = '', body = null } = {}) {
    return new Promise((resolve, reject) => {
      if (!PATHS.includes(pathName)) {
        reject(fail('refused'));
        return;
      }
      const req = net.request({ url: `${originOf(target)}${pathName}`, method: body ? 'POST' : 'GET', session: getSession(node), redirect: 'error', credentials: 'omit', cache: 'no-store' });
      let done = false;
      let timer = null;
      const end = (err, value) => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        if (err) {
          req.abort();
          reject(err);
        } else resolve(value);
      };
      const broke = (err) => {
        const text = String(err && err.message ? err.message : err);
        end(fail(/ERR_CERT_/.test(text) ? 'cert' : 'net', text));
      };
      timer = setTimeout(() => end(fail('net', 'no answer in time')), idleMs);
      req.setHeader('User-Agent', 'NodeControllerDesktop');
      req.setHeader('X-Requested-With', 'XMLHttpRequest');
      if (cookie) req.setHeader('Cookie', cookie);
      if (body) req.setHeader('Content-Type', 'application/json');
      req.on('error', broke);
      req.on('response', (res) => {
        const parts = [];
        let size = 0;
        res.on('error', broke);
        res.on('aborted', () => end(fail('net', 'the connection closed early')));
        res.on('data', (d) => {
          size += d.length;
          if (size > MAX_ANSWER) end(fail('net', 'the answer is too long'));
          else parts.push(d);
        });
        res.on('end', () => {
          let data = null;
          try {
            data = JSON.parse(Buffer.concat(parts).toString('utf8'));
          } catch {
            data = null;
          }
          const set = res.headers['set-cookie'];
          end(null, { status: res.statusCode, data: data && typeof data === 'object' ? data : null, cookies: Array.isArray(set) ? set : set ? [set] : [] });
        });
      });
      if (body) req.write(JSON.stringify(body));
      req.end();
    });
  };
}

function stateOf({ status, data }) {
  if (status === 401) return 'out';
  if (status !== 200 || !data) return 'unknown';
  for (const k of ['authed', 'auth']) if (typeof data[k] === 'boolean') return data[k] ? 'in' : 'out';
  return 'in';
}

function outFrom({ url, method, statusCode }) {
  let where;
  try {
    where = new URL(url).pathname;
  } catch {
    return null;
  }
  if (where === LOGIN_PATH) return method === 'POST' && statusCode === 200 ? false : null;
  if (where === LOGOUT_PATH) return method === 'POST' && statusCode === 200 ? true : null;
  return statusCode === 401 && where.startsWith('/api/') ? true : null;
}

function parseCookie(line, now) {
  const [first, ...rest] = String(line).split(';');
  const eq = first.indexOf('=');
  const name = first.slice(0, eq).trim();
  const value = first.slice(eq + 1).trim();
  if (eq < 1 || !/^[A-Za-z0-9_.-]{1,80}$/.test(name) || !/^[\x21\x23-\x2b\x2d-\x3a\x3c-\x5b\x5d-\x7e]{0,4096}$/.test(value)) return null;
  const at = {};
  for (const part of rest) {
    const i = part.indexOf('=');
    at[(i < 0 ? part : part.slice(0, i)).trim().toLowerCase()] = i < 0 ? '' : part.slice(i + 1).trim();
  }
  const site = { strict: 'strict', lax: 'lax', none: 'no_restriction' }[String(at.samesite || '').toLowerCase()] || 'lax';
  const age = /^-?\d{1,10}$/.test(at['max-age'] || '') ? Number(at['max-age']) : null;
  const out = { name, value, path: '/', secure: 'secure' in at, httpOnly: 'httponly' in at, sameSite: site };
  if (age !== null) out.expirationDate = Math.floor(now / 1000) + Math.max(0, age);
  return { cookie: out, gone: age !== null && age <= 0 };
}

async function within(job, ms, code) {
  let timer = null;
  const late = new Promise((resolve, reject) => {
    timer = setTimeout(() => reject(fail(code)), ms);
  });
  try {
    return await Promise.race([job, late]);
  } finally {
    clearTimeout(timer);
  }
}

function andList(items) {
  if (items.length < 2) return items.join('');
  return `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;
}

function describe(name, d) {
  const inside = [...d.into, ...d.already];
  const parts = [];
  if (d.waiting) parts.push('This computer\'s keyring is still locked, so nothing was sent. Answer its question first.');
  else if (d.into.length) parts.push(`Logged in to ${name}: ${inside.length === 1 ? labelOf(inside[0]) : `${inside.length} pages`}.`);
  else if (inside.length) parts.push(`You are already logged in to ${name}.`);
  else if (!d.busy.length && !d.cert.length && !d.unproven.length) parts.push(`No page of ${name} that takes the root password answered.`);
  if (d.refused.length) parts.push(`${andList(d.refused.map(labelOf))} did not take this password. ${d.refused.length > 1 ? 'They may have their own.' : 'It may have its own.'}`);
  if (d.left.length && !d.into.length) parts.push(`Not sent to ${andList(d.left.map(labelOf))}, which did not take this password before: log in on the page itself.`);
  if (d.busy.length) parts.push(`${andList(d.busy.map(labelOf))} refused after too many wrong passwords. Wait a few minutes.`);
  if (d.cert.length) parts.push(`Not sent to ${andList(d.cert.map(labelOf))}: open ${d.cert.length > 1 ? 'each page once and trust its certificate' : 'the page once and trust its certificate'}.`);
  if (d.unproven.length) parts.push(`Not sent to ${andList(d.unproven.map(labelOf))}: it has no https, and no page with your trusted certificate answered to show that this is your node. Log in on the page itself.`);
  if (d.silent.length && inside.length) parts.push(`No answer from ${andList(d.silent.map(labelOf))}.`);
  return parts.join(' ');
}

const KEEP_SAYS = {
  kept: 'The password is kept in this computer\'s keyring.',
  none: 'The password was not kept: this computer has no unlocked keyring that the app can use. If you cancelled the keyring\'s question, restart the app and try again.',
  waiting: 'The password was not kept: the keyring was not unlocked.',
  failed: 'The password was not kept: it could not be saved.',
};
const OPEN_SAYS = {
  none: 'The saved password cannot be read. Type it again.',
  locked: 'The keyring did not give the saved password. If you cancelled its question, restart the app to be asked again, or type the password here.',
  waiting: 'The keyring is still locked. Unlock it in its own window, or type the password here.',
};

function createLogins({ getNodes, pick, ask, cookiesOf, isDown, keyring, vault, log, onState, now = Date.now, storeMs = ASK_MS }) {
  const running = new Set();
  const nodeOf = (id) => getNodes().find((n) => n.id === id) || null;
  const nameOf = (n) => n.name || n.host;

  async function cookieLine(node, target) {
    const all = await within(cookiesOf(node).get({ url: originOf(target) }), storeMs, 'store');
    return all.map((c) => `${c.name}=${c.value}`).join('; ');
  }

  async function look(node, pageId, target) {
    return ask(node, target, statePath(pageId), { cookie: await cookieLine(node, target) });
  }

  async function keepCookies(node, target, lines) {
    const url = originOf(target);
    const jar = cookiesOf(node);
    for (const line of lines) {
      const c = parseCookie(line, now());
      if (!c) continue;
      if (c.gone) await within(jar.remove(url, c.cookie.name), storeMs, 'store');
      else await within(jar.set({ url, ...c.cookie }), storeMs, 'store');
    }
  }

  async function plan(node, skip) {
    const ids = LOGIN_PAGES.filter((id) => !skip.includes(id) && !isDown(`${node.id}:${id}`));
    const jobs = await Promise.all(ids.map(async (id) => ({ id, target: await pick(node, pageOf(id)) })));
    const rank = (j) => (LAST.includes(j.id) ? 2 : 0) + (j.target.https ? 0 : 1);
    return jobs.map((j, i) => ({ j, i })).sort((a, b) => rank(a.j) - rank(b.j) || a.i - b.i).map((x) => x.j);
  }

  async function run(node, password, { verify = false, skip = [] } = {}) {
    const d = { into: [], already: [], refused: [], busy: [], cert: [], unproven: [], silent: [], left: skip.filter((id) => !isDown(`${node.id}:${id}`)), wrong: false, waiting: false };
    const proved = new Set();
    let must = verify;
    for (const { id, target } of await plan(node, skip)) {
      if (target.via === 'away' && !target.https) {
        d.unproven.push(id);
        continue;
      }
      try {
        const seen = stateOf(await look(node, id, target));
        if (target.https) proved.add(target.host);
        if (seen === 'unknown') {
          d.silent.push(id);
          continue;
        }
        if (seen === 'in' && !must) {
          d.already.push(id);
          onState(node.id, id, false);
          continue;
        }
        if (!target.https && node.pins.length && !proved.has(target.host)) {
          d.unproven.push(id);
          continue;
        }
        const r = await ask(node, target, LOGIN_PATH, { cookie: await cookieLine(node, target), body: { password } });
        if (r.status === 200) {
          await keepCookies(node, target, r.cookies);
          d.into.push(id);
          must = false;
          onState(node.id, id, false);
        } else if (r.status === 401 && !d.into.length) {
          d.wrong = true;
          break;
        } else if (r.status === 401) d.refused.push(id);
        else if (r.status === 429) d.busy.push(id);
        else d.silent.push(id);
      } catch (err) {
        if (err && err.code === 'store') {
          d.waiting = true;
          break;
        }
        d[err && err.code === 'cert' ? 'cert' : 'silent'].push(id);
      }
    }
    if (d.into.length) {
      try {
        await within(cookiesOf(node).flushStore(), storeMs, 'store');
      } catch {
        log('log-in cookies could not be written yet');
      }
    }
    log(`log-in to ${node.id}: into=${d.into.join(',') || '-'} already=${d.already.join(',') || '-'} ${d.wrong ? 'wrong password' : ''}${d.waiting ? 'keyring locked' : ''} refused=${d.refused.join(',') || '-'} busy=${d.busy.join(',') || '-'} cert=${d.cert.join(',') || '-'} unproven=${d.unproven.join(',') || '-'} silent=${d.silent.join(',') || '-'}`);
    return d;
  }

  async function keep(node, password, skip) {
    let pw;
    try {
      pw = await keyring.seal(password);
    } catch (err) {
      return err && err.code === 'waiting' ? 'waiting' : 'none';
    }
    if (!nodeOf(node.id)) return 'failed';
    try {
      vault.put(node.id, { pw, skip });
    } catch (err) {
      log(`the saved password could not be written: ${err && err.code ? err.code : err}`);
      return 'failed';
    }
    return 'kept';
  }

  async function withSaved(node, entry) {
    if (entry.old) return { ask: true, bad: true, text: `The saved password of ${nameOf(node)} no longer works. Type the new one.` };
    let password;
    try {
      password = await keyring.unseal(entry.pw);
    } catch (err) {
      return { ask: true, bad: true, text: OPEN_SAYS[err && err.code] || OPEN_SAYS.none };
    }
    const d = await run(node, password, { skip: entry.skip });
    if (d.wrong) {
      vault.put(node.id, { ...entry, old: true });
      return { ask: true, bad: true, text: `The saved password of ${nameOf(node)} no longer works. Type the new one.` };
    }
    if (d.refused.length) vault.put(node.id, { ...entry, skip: [...entry.skip, ...d.refused] });
    return { ok: d.into.length + d.already.length > 0, bad: !(d.into.length + d.already.length), text: describe(nameOf(node), d) };
  }

  async function withTyped(node, password, remember) {
    const d = await run(node, password, { verify: true });
    if (d.wrong) return { ask: true, bad: true, text: `${nameOf(node)} did not take that password.` };
    const text = describe(nameOf(node), d);
    if (!d.into.length) return { ask: true, bad: true, text };
    if (!remember) {
      forget(node.id);
      return { ok: true, text };
    }
    const kept = await keep(node, password, d.refused);
    return { ok: true, bad: kept !== 'kept', kept, text: `${text} ${KEEP_SAYS[kept]}` };
  }

  async function start({ nodeId, password, remember }) {
    const node = nodeOf(nodeId);
    if (!node) return { bad: true, text: 'That node is gone.' };
    if (running.has(nodeId)) return { bad: true, text: 'Still logging in.' };
    const typed = typeof password === 'string';
    if (typed && (!password || password.length > MAX_PASSWORD)) return { ask: true, bad: true, text: 'Type the root password.' };
    const entry = vault.get(nodeId);
    if (!typed && !entry) return { ask: true, text: '' };
    running.add(nodeId);
    try {
      return typed ? await withTyped(node, password, remember === true) : await withSaved(node, entry);
    } catch (err) {
      log(`log-in failed: ${err && err.message ? err.message : err}`);
      return { bad: true, text: 'The log-in did not work. See diagnostics.log.' };
    } finally {
      running.delete(nodeId);
    }
  }

  function forget(nodeId) {
    try {
      return vault.remove(nodeId);
    } catch (err) {
      log(`the saved password could not be removed: ${err && err.code ? err.code : err}`);
      return false;
    }
  }

  function moved(before) {
    const gone = [];
    for (const old of before) {
      const now2 = nodeOf(old.id);
      if (!now2 || now2.pins.length || !vault.get(old.id)) continue;
      if (now2.host === old.host && now2.lanIp === old.lanIp && now2.awayHost === old.awayHost) continue;
      if (forget(old.id)) gone.push(nameOf(now2));
    }
    return gone;
  }

  function info(nodeId) {
    return { saved: Boolean(vault.get(nodeId)), keyring: keyring.state() };
  }

  return { start, forget, moved, info, look };
}

module.exports = { LOGIN_PAGES, PATHS, allowLoginRequest, createAsker, stateOf, outFrom, parseCookie, describe, statePath, createLogins };
