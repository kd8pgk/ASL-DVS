const P = require('./policy');

const MAX_TABS = 8;
const LABEL_MAX = 22;

function menuPlan(params, ok, blocked) {
  const p = params || {};
  const out = [];
  const good = (u) => typeof u === 'string' && u.length > 0 && u.length <= 4096 && ok(u);
  const host = (u) => P.hostOf(u);
  const hit = (u) => Boolean(blocked && blocked(host(u)));
  if (good(p.linkURL) && !hit(p.linkURL)) {
    out.push({ id: 'link-new', url: p.linkURL, host: host(p.linkURL) });
    out.push({ id: 'link-bg', url: p.linkURL, host: host(p.linkURL) });
  }
  if (p.mediaType === 'image' && good(p.srcURL) && /^https?:/i.test(p.srcURL) && !hit(p.srcURL)) {
    out.push({ id: 'img-new', url: p.srcURL, host: host(p.srcURL) });
  }
  return out;
}

function menuLabel(item) {
  const h = item.host || 'this address';
  if (item.id === 'link-new') return `Open link in new tab (${h})`;
  if (item.id === 'link-bg') return `Open link in background tab (${h})`;
  return `Open image in new tab (${h})`;
}

function tabLabel(tab) {
  const t = String(tab.title || '').trim();
  const h = P.hostOf(tab.url || '');
  let base = t || h || 'New tab';
  if (tab.kind === 'image') base = `Image: ${h || 'picture'}`;
  return base.length > LABEL_MAX ? `${base.slice(0, LABEL_MAX - 1)}…` : base;
}

function canOpen(count) {
  return count < MAX_TABS;
}

function afterClose(count, index) {
  if (count <= 1) return -1;
  return index > 0 ? index - 1 : 0;
}

function othersHoldSite(tabs, selfId, site) {
  if (!site) return false;
  return tabs.some((t) => t.id !== selfId && t.url && P.siteOf(P.hostOf(t.url)) === site);
}

module.exports = { MAX_TABS, menuPlan, menuLabel, tabLabel, canOpen, afterClose, othersHoldSite };
