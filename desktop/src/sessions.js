const crypto = require('node:crypto');
const P = require('./policy');
const { certDecision } = require('./pin');
const { allowLoginRequest } = require('./logins');
const { allowUpdateRequest } = require('./updater');

const LH_PARTITION = 'lasthard';
const UPDATE_PARTITION = 'update';
const REFRESH_MS = 3000;

function createSessions({ session, getNodes, log, onAnswer = () => {}, updateTest = '' }) {
  const hardened = new WeakSet();
  const partitions = new Map();

  function nodeOfPartition(ses) {
    const hit = [...partitions].find(([, v]) => v === ses);
    return hit ? getNodes().find((n) => n.id === hit[0]) : null;
  }

  function allNodeHosts() {
    return getNodes().flatMap((n) => P.hostsOfNode(n));
  }

  function nodeSession(node) {
    const ses = session.fromPartition(`persist:node-${node.id}`);
    partitions.set(node.id, ses);
    harden(ses, 'node');
    return ses;
  }

  function loginSession(node) {
    const pins = crypto.createHash('sha256').update(JSON.stringify([P.hostsOfNode(node), [...node.pins].sort()])).digest('hex').slice(0, 16);
    const ses = session.fromPartition(`login-${node.id}-${pins}`);
    if (!hardened.has(ses)) {
      harden(ses, 'login', P.hostsOfNode(node));
      ses.setCertificateVerifyProc((req, callback) => {
        const now = getNodes().find((n) => n.id === node.id);
        const ok = Boolean(now) && certDecision({ hostname: req.hostname, certPem: req.certificate && req.certificate.data }, [now]).trust;
        callback(ok ? 0 : -3);
      });
    }
    return ses;
  }

  function lastHeardSession() {
    const ses = session.fromPartition(LH_PARTITION);
    harden(ses, 'lh');
    return ses;
  }

  function updateSession() {
    const ses = session.fromPartition(UPDATE_PARTITION);
    harden(ses, 'update');
    return ses;
  }

  const refusedSeen = new Set();

  function logRefused(kind, permission) {
    const k = `${kind}:${permission}`;
    if (refusedSeen.has(k)) return;
    refusedSeen.add(k);
    log(`permission refused: ${permission} (${kind} pages)`);
  }

  function harden(ses, kind, own = []) {
    if (hardened.has(ses)) return;
    hardened.add(ses);
    const hostsFor = () => {
      const n = kind === 'node' ? nodeOfPartition(ses) : null;
      return n ? P.hostsOfNode(n) : [];
    };
    ses.setPermissionRequestHandler((wc, permission, callback, details) => {
      const origin = (details && details.requestingUrl) || (wc && !wc.isDestroyed() ? wc.getURL() : '');
      const media = permission === 'media' && details ? details.mediaTypes : undefined;
      const ok = P.allowPermission(permission, origin, hostsFor(), media);
      if (!ok) logRefused(kind, permission);
      callback(ok);
    });
    ses.setPermissionCheckHandler((wc, permission, origin, details) => {
      const media = permission === 'media' && details ? details.mediaType : undefined;
      const ok = P.allowPermission(permission, origin, hostsFor(), media);
      if (!ok) logRefused(kind, permission);
      return ok;
    });
    ses.setDevicePermissionHandler(() => false);
    ses.setSpellCheckerEnabled(false);
    ses.setSpellCheckerLanguages([]);
    ses.webRequest.onBeforeRequest({ urls: ['<all_urls>'] }, (details, callback) => {
      let ok;
      if (kind === 'node') ok = P.allowRequest(details.url, hostsFor());
      else if (kind === 'lh') ok = P.allowLastHeardRequest(details.url, allNodeHosts());
      else if (kind === 'update') ok = allowUpdateRequest(details.url, updateTest);
      else if (kind === 'login') ok = allowLoginRequest(details.url, own);
      else ok = P.allowShellRequest(details.url);
      callback({ cancel: !ok });
    });
    if (kind === 'node') {
      ses.webRequest.onCompleted({ urls: ['*://*/api/*'] }, (details) => {
        const n = nodeOfPartition(ses);
        if (n) onAnswer(n, details);
      });
    }
  }

  function nodePartition(id) {
    return partitions.get(id) || session.fromPartition(`persist:node-${id}`);
  }

  async function within(jobs, ms) {
    let timer = null;
    const late = new Promise((resolve) => {
      timer = setTimeout(() => resolve(null), ms);
    });
    const done = await Promise.race([Promise.allSettled(jobs.map(async (job) => job())), late]);
    clearTimeout(timer);
    return done;
  }

  async function disconnect(node, ms = REFRESH_MS) {
    const ses = nodeSession(node);
    await within([() => ses.closeAllConnections()], ms);
  }

  async function refresh(ms = REFRESH_MS) {
    const all = getNodes().map((n) => nodeSession(n)).concat(lastHeardSession());
    const done = await within(all.flatMap((ses) => [() => ses.closeAllConnections(), () => ses.clearHostResolverCache(), () => ses.clearCache()]), ms);
    if (!done) return 'no answer';
    const bad = done.filter((r) => r.status === 'rejected').length;
    return bad ? `${bad} of ${done.length} steps failed` : 'ok';
  }

  return { nodeSession, loginSession, lastHeardSession, updateSession, harden, allNodeHosts, nodePartition, disconnect, refresh };
}

module.exports = { createSessions, LH_PARTITION };
