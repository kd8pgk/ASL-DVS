const P = require('./policy');
const Q = require('./quarantine');
const EX = require('./expect');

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
      out.push({ repo, tag, channel, when, name: Q.safeFileName(a.name.slice(0, 200)), url: link.url, size: Number.isSafeInteger(a.size) ? a.size : 0, digest: EX.fromGitHub(a.digest) });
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
    note: [a.repo, a.tag, a.channel === 'testing' ? 'Testing' : 'Stable', a.newest ? 'latest' : 'older', sizeText(a.size), a.digest ? 'SHA-256 published' : ''].filter(Boolean).join(' · '),
    ...(a.digest ? { digest: a.digest } : {}),
  }));
  return { files, feeds: [], others: left, total: all.length, latest: latest.length };
}

const UPDATE_OWNER = 'kd8pgk';
const UPDATE_REPO = 'ASL-DVS';
const UPDATE_PAGES = 6;
const UPDATE_PER_PAGE = 50;
const UPDATE_ANDROID = [['nullbrowser-android', 'Null Browser Mobile'], ['nulldownloader-android', 'Null Downloader Mobile'], ['nullreader-android', 'Null Reader Mobile'], ['nullreader-reflow-android', 'Null Reader Reflow']];
const UPDATE_DESKTOP = [['desktop', 'Node Controller Desktop'], ['nullbrowser', 'Null Browser'], ['nulldownloader', 'Null Downloader'], ['nullreader', 'Null Reader']];
const UPDATE_WINDOWS = [['desktop-win', 'Node Controller Desktop Win'], ['nullbrowser-win', 'Null Browser Win'], ['nulldownloader-win', 'Null Downloader Win'], ['nullreader-win', 'Null Reader Win']];
const FAMILY_RE = /^(.+)-v\d+(?:\.\d+){1,3}$/;

function updateUrl(platform) {
  return `https://github.com/${UPDATE_OWNER}/${UPDATE_REPO}?update=${platform}`;
}

function updatePlatform(url) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return '';
  }
  if (u.protocol !== 'https:' || u.hostname.toLowerCase() !== 'github.com' || u.port || u.pathname !== `/${UPDATE_OWNER}/${UPDATE_REPO}`) return '';
  if (u.search === '?update=android') return 'android';
  if (u.search === '?update=desktop') return 'desktop';
  if (u.search === '?update=windows') return 'windows';
  return '';
}

function updateFamilies(platform, system = 'linux') {
  if (platform === 'android') return UPDATE_ANDROID;
  return platform === 'windows' || system === 'win32' ? UPDATE_WINDOWS : UPDATE_DESKTOP;
}

function platformName(platform) {
  return platform === 'android' ? 'Android' : platform === 'windows' ? 'Windows' : 'desktop';
}

function updatesFrom(assets, platform, system = 'linux') {
  const ext = platform === 'android' ? 'apk' : platform === 'windows' || system === 'win32' ? 'exe' : 'appimage';
  const out = [];
  for (const [family, label] of updateFamilies(platform, system)) {
    let best = null;
    for (const a of assets) {
      if (a.channel !== 'testing' || extOf(a.name) !== ext) continue;
      const m = FAMILY_RE.exec(a.tag);
      if (!m || m[1] !== family) continue;
      if (!best || a.when > best.when || (a.when === best.when && a.tag > best.tag)) best = a;
    }
    if (best) out.push([label, best]);
  }
  return out;
}

function updatePageUrl(api, page) {
  return `${api}/repos/${UPDATE_OWNER}/${UPDATE_REPO}/releases?per_page=${UPDATE_PER_PAGE}&page=${page}`;
}

function versionParts(v) {
  const parts = String(v || '').trim().replace(/^v/, '').split('.');
  if (parts.length < 2 || parts.length > 4 || parts.some((x) => !/^\d+$/.test(x))) return null;
  return parts.map(Number);
}

function isNewer(available, installed) {
  const a = versionParts(available);
  const i = versionParts(installed);
  if (!a || !i) return true;
  for (let k = 0; k < 4; k += 1) {
    const x = a[k] || 0;
    const y = i[k] || 0;
    if (x !== y) return x > y;
  }
  return false;
}

function updatePage(found, platform, installed = {}, system = 'linux') {
  const files = [];
  const current = [];
  for (const [label, a] of found) {
    const version = (/-v(\d+(?:\.\d+){1,3})$/.exec(a.tag) || [])[1] || a.tag;
    const family = (FAMILY_RE.exec(a.tag) || [])[1] || '';
    const have = installed[family] || '';
    if (have && !isNewer(version, have)) {
      current.push(`${label} ${have}`);
      continue;
    }
    files.push({ href: a.url, name: a.name, host: 'github.com', ext: extOf(a.name), media: false, note: [label, version, 'Testing', have ? `installed ${have}` : '', sizeText(a.size), a.digest ? 'SHA-256 published' : ''].filter(Boolean).join(' · '), ...(a.digest ? { digest: a.digest } : {}) });
  }
  const missing = updateFamilies(platform, system).length - found.length;
  const name = platformName(platform);
  if (!files.length) return { page: null, reason: `Everything installed is up to date: ${current.join(', ')}` };
  return { page: { files, feeds: [], others: 0, total: files.length }, reason: `Newer testing builds of the Null ${name} apps: ${files.length}${current.length ? `, ${current.length} up to date` : ''}${missing > 0 ? `, ${missing} not found` : ''}` };
}

module.exports = { isNewer, UPDATE_OWNER, UPDATE_REPO, UPDATE_PAGES, updateUrl, updatePlatform, updateFamilies, platformName, updatesFrom, updatePageUrl, updatePage, API, MAX_JSON_BYTES, MAX_REPOS, MAX_FILES, shorthand, match, excluded, reposFrom, assetsFrom, build, appKey, extOf };
