const P = require('./policy');

const MAX_ORIGINS_PER_SITE = 200;

function createSiteOrigins() {
  const bySite = new Map();
  return {
    note(url) {
      let u;
      try {
        u = new URL(url);
      } catch {
        return;
      }
      if (u.protocol !== 'http:' && u.protocol !== 'https:') return;
      const site = P.siteOf(u.hostname);
      if (!site) return;
      let set = bySite.get(site);
      if (!set) {
        set = new Set();
        bySite.set(site, set);
      }
      if (set.size < MAX_ORIGINS_PER_SITE) set.add(u.origin);
    },
    peek(site) {
      const set = bySite.get(site);
      return set ? [...set] : [];
    },
    take(site) {
      const set = bySite.get(site);
      bySite.delete(site);
      return set ? [...set] : [];
    },
    clear() {
      bySite.clear();
    },
    size() {
      let n = 0;
      for (const s of bySite.values()) n += s.size;
      return n;
    },
  };
}

function siteOrigins(site, noted = [], leaving = '') {
  const out = new Set();
  const s = String(site || '').toLowerCase();
  if (!s) return [];
  const bare = s.includes(':') && !s.startsWith('[') ? `[${s}]` : s;
  for (const scheme of ['https', 'http']) {
    out.add(`${scheme}://${bare}`);
    if (!P.isIp(s)) out.add(`${scheme}://www.${bare}`);
  }
  for (const o of noted) {
    if (P.siteOf(P.hostOf(o)) === s) out.add(o);
  }
  if (leaving && P.siteOf(P.hostOf(leaving)) === s) out.add(leaving);
  return [...out];
}

function cookieMatchesSite(cookie, site) {
  if (!cookie || !site) return false;
  const domain = String(cookie.domain || '').replace(/^\./, '').toLowerCase();
  return Boolean(domain) && P.siteOf(domain) === String(site).toLowerCase();
}

function cookieUrl(cookie) {
  const domain = String(cookie.domain || '').replace(/^\./, '');
  const host = domain.includes(':') ? `[${domain}]` : domain;
  return `${cookie.secure ? 'https' : 'http'}://${host}${cookie.path || '/'}`;
}

function crossSiteFrame(frameUrl, topUrl, allowedSites) {
  if (!frameUrl || !topUrl || frameUrl === topUrl) return false;
  const top = P.hostOf(topUrl);
  const frame = P.hostOf(frameUrl);
  if (!top || !frame) return false;
  if (allowedSites && allowedSites.has(P.siteOf(top))) return false;
  return P.siteOf(top) !== P.siteOf(frame);
}

module.exports = { MAX_ORIGINS_PER_SITE, createSiteOrigins, siteOrigins, cookieMatchesSite, cookieUrl, crossSiteFrame };
