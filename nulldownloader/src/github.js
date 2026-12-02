const P = require('./policy');
const Q = require('./quarantine');

const API = 'https://api.github.com';
const MAX_JSON_BYTES = 2 * 1024 * 1024;
const MAX_REPOS = 20;
const MAX_FILES = 200;
const OWNER = '[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})';
const REPO = '[A-Za-z0-9._-]{1,100}';
const SHORT_RE = new RegExp(`^(?:https?://)?(?:www\\.)?github(?:\\.com)?/(${OWNER})(?:/(${REPO}))?/?$`, 'i');
const RESERVED = new Set(['about', 'apps', 'blog', 'collections', 'contact', 'customer-stories', 'enterprise', 'events', 'explore', 'features', 'join', 'login', 'logout', 'marketplace', 'new', 'notifications', 'orgs', 'organizations', 'pricing', 'pulls', 'issues', 'search', 'settings', 'sponsors', 'topics', 'trending', 'security', 'site', 'readme', 'codespaces']);
const MANUAL_EXTS = new Set(['pdf', 'epub', 'doc', 'docx', 'odt', 'rtf', 'md', 'txt', 'htm', 'html', 'chm']);
const SCRIPT_EXTS = new Set(['py', 'pyc', 'sh', 'bash', 'zsh', 'js', 'mjs', 'cjs', 'ts', 'ps1', 'psm1', 'bat', 'cmd', 'vbs', 'pl', 'rb', 'lua', 'php', 'tcl', 'awk']);
const MANUAL_WORDS = /(^|[^a-z])(manual|guide|handbook|readme)([^a-z]|$)/i;

function parse(pathname) {
  const parts = String(pathname || '').split('/').filter(Boolean);
  if (parts.length < 1 || parts.length > 2) return null;
  const owner = parts[0];
  const repo = parts[1] ? parts[1].replace(/\.git$/i, '') : '';
  if (!new RegExp(`^${OWNER}$`).test(owner) || RESERVED.has(owner.toLowerCase())) return null;
  if (repo && !new RegExp(`^${REPO}$`).test(repo)) return null;
  return { owner, repo };
}

function shorthand(text) {
  const m = SHORT_RE.exec(String(text || '').trim());
  if (!m) return '';
  const r = parse(`/${m[1]}${m[2] ? `/${m[2]}` : ''}`);
  return r ? `https://github.com/${r.owner}${r.repo ? `/${r.repo}` : ''}` : '';
}

function match(url) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  if (u.protocol !== 'https:' || u.hostname.toLowerCase() !== 'github.com' || u.search || u.port) return null;
  const r = parse(u.pathname);
  if (!r) return null;
  return {
    owner: r.owner,
    repo: r.repo,
    reposUrl: r.repo ? '' : `${API}/users/${encodeURIComponent(r.owner)}/repos?per_page=100&sort=pushed&type=owner`,
    releasesUrl: (repo) => `${API}/repos/${encodeURIComponent(r.owner)}/${encodeURIComponent(repo)}/releases?per_page=100`,
  };
}

function extOf(name) {
  const m = /\.([A-Za-z0-9]{1,9})$/.exec(String(name || ''));
  return m ? m[1].toLowerCase() : '';
}

function excluded(name) {
  const ext = extOf(name);
  if (MANUAL_EXTS.has(ext) || SCRIPT_EXTS.has(ext)) return true;
  return MANUAL_WORDS.test(String(name || ''));
}

function json(body) {
  try {
    return JSON.parse(String(body || ''));
  } catch {
    return null;
  }
}

function reposFrom(body, owner) {
  const list = json(body);
  if (!Array.isArray(list)) return null;
  const out = [];
  for (const r of list) {
    if (!r || typeof r !== 'object' || r.fork === true || typeof r.name !== 'string') continue;
    if (!new RegExp(`^${REPO}$`).test(r.name)) continue;
    const o = r.owner && typeof r.owner.login === 'string' ? r.owner.login : owner;
    if (o.toLowerCase() !== owner.toLowerCase()) continue;
    out.push(r.name);
    if (out.length >= MAX_REPOS) break;
  }
  return out;
}

function sizeText(n) {
  if (!Number.isFinite(n) || n <= 0) return '';
  if (n >= 1024 * 1024 * 1024) return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(n / 1024))} KB`;
}

function assetsFrom(body, owner, repo) {
  const list = json(body);
  if (!Array.isArray(list)) return null;
  const prefix = `https://github.com/${owner}/${repo}/releases/download/`.toLowerCase();
  const out = [];
  for (const rel of list) {
    if (!rel || typeof rel !== 'object' || rel.draft === true || !Array.isArray(rel.assets)) continue;
    const when = Date.parse(rel.published_at || rel.created_at || '') || 0;
    const tag = typeof rel.tag_name === 'string' ? rel.tag_name.slice(0, 100) : '';
    const channel = rel.prerelease === true ? 'testing' : 'stable';
    for (const a of rel.assets) {
      if (!a || typeof a !== 'object' || typeof a.name !== 'string' || typeof a.browser_download_url !== 'string') continue;
      const link = P.normalizeLink(a.browser_download_url);
      if (link.error || !link.url.toLowerCase().startsWith(prefix)) continue;
      out.push({ repo, tag, channel, when, name: Q.safeFileName(a.name.slice(0, 200)), url: link.url, size: Number.isSafeInteger(a.size) ? a.size : 0 });
    }
  }
  return out;
}

function appKey(a) {
  return `${a.repo}/${a.channel || 'stable'}/${a.name.replace(/\d+(?:\.\d+)*/g, '#')}`.toLowerCase();
}

function build(assets) {
  const sorted = [...assets].sort((a, b) => b.when - a.when || a.name.localeCompare(b.name));
  const seen = new Set();
  const keys = new Set();
  const latest = [];
  const older = [];
  let left = 0;
  for (const a of sorted) {
    if (seen.has(a.url)) continue;
    seen.add(a.url);
    if (excluded(a.name)) {
      left += 1;
      continue;
    }
    const key = appKey(a);
    const first = !keys.has(key);
    keys.add(key);
    (first ? latest : older).push({ ...a, newest: first });
  }
  latest.sort((a, b) => a.repo.localeCompare(b.repo) || (a.channel === b.channel ? 0 : a.channel === 'stable' ? -1 : 1) || a.name.localeCompare(b.name));
  const all = [...latest, ...older];
  const files = all.slice(0, MAX_FILES).map((a) => ({
    href: a.url,
    name: a.name,
    host: 'github.com',
    ext: extOf(a.name),
    media: false,
    note: [a.repo, a.tag, a.channel === 'testing' ? 'Testing' : 'Stable', a.newest ? 'latest' : 'older', sizeText(a.size)].filter(Boolean).join(' · '),
  }));
  return { files, feeds: [], others: left, total: all.length, latest: latest.length };
}

module.exports = { API, MAX_JSON_BYTES, MAX_REPOS, MAX_FILES, shorthand, match, excluded, reposFrom, assetsFrom, build, appKey, extOf };
