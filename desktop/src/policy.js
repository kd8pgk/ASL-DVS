const ALLOWED_PERMISSIONS = new Set(['media', 'clipboard-sanitized-write', 'speaker-selection']);

const DISABLED_FEATURES = [
  'Translate',
  'MediaRouter',
  'OptimizationHints',
  'OptimizationGuideModelDownloading',
  'AutofillServerCommunication',
  'CertificateTransparencyComponentUpdater',
  'InterestFeedContentSuggestions',
  'PrivacySandboxSettings4',
  'NetworkTimeServiceQuerying',
  'Prerender2',
];

const SWITCHES = [
  'disable-background-networking',
  'disable-component-update',
  'disable-default-apps',
  'disable-sync',
  'disable-domain-reliability',
  'disable-client-side-phishing-detection',
  'disable-breakpad',
  'no-pings',
  'no-default-browser-check',
];

const UNSAFE_SWITCHES = [
  'remote-debugging-port',
  'remote-debugging-pipe',
  'remote-debugging-address',
  'remote-allow-origins',
  'inspect',
  'inspect-brk',
  'inspect-port',
  'js-flags',
  'load-extension',
  'disable-extensions-except',
  'disable-web-security',
  'ignore-certificate-errors',
  'allow-running-insecure-content',
  'host-rules',
  'host-resolver-rules',
  'proxy-server',
  'user-data-dir',
  'enable-logging',
  'renderer-cmd-prefix',
  'utility-cmd-prefix',
  'gpu-launcher',
];

function unsafeSwitches(argv) {
  const found = [];
  for (const a of argv) {
    const m = /^--?([a-z][a-z0-9-]*)(=|$)/i.exec(String(a));
    if (m && UNSAFE_SWITCHES.includes(m[1].toLowerCase())) found.push(m[1].toLowerCase());
  }
  return found;
}

function sandboxOff(argv) {
  return argv.some((a) => /^--?no-sandbox$/i.test(String(a)));
}

function originHost(origin) {
  try {
    return new URL(origin).hostname.replace(/^\[|\]$/g, '').toLowerCase();
  } catch {
    return '';
  }
}

function audioOnly(types) {
  if (typeof types === 'string') return types === 'audio';
  return Array.isArray(types) && types.length > 0 && types.every((t) => t === 'audio');
}

function allowPermission(permission, origin, hosts, media) {
  if (!ALLOWED_PERMISSIONS.has(permission)) return false;
  if (!hosts.includes(originHost(origin))) return false;
  if (permission === 'media') return audioOnly(media);
  return true;
}

function allowRequest(url, hosts) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return false;
  }
  if (u.protocol === 'data:' || u.protocol === 'blob:') return true;
  if (!['http:', 'https:', 'ws:', 'wss:'].includes(u.protocol)) return false;
  if (u.pathname.toLowerCase() === '/favicon.ico') return false;
  return hosts.includes(u.hostname.replace(/^\[|\]$/g, '').toLowerCase());
}

function allowShellRequest(url) {
  return /^(file|data):/i.test(url);
}

const NEVER_IDLE = new Set(['talker', 'piper', 'pibrary']);

function neverIdle(pageId) {
  return NEVER_IDLE.has(pageId);
}

const LAST_HEARD_NAMES = { talker: 'nt_lh', controller: 'asl_dvs_lh', recorder: 'nt_lh' };

function isLastHeardWindow(pageId, frameName) {
  return Object.prototype.hasOwnProperty.call(LAST_HEARD_NAMES, pageId) && LAST_HEARD_NAMES[pageId] === frameName;
}

function promptRefused(message) {
  return /^Uncaught (\(in promise\) )?Error: prompt\(\) is not supported\.$/.test(String(message));
}

function ownLink(url, origin) {
  try {
    const u = new URL(url);
    if (!origin || u.origin !== new URL(origin).origin || !['http:', 'https:'].includes(u.protocol)) return '';
    if (u.pathname.startsWith('/api/')) return 'file';
    return u.pathname === '/' ? '' : 'page';
  } catch {
    return '';
  }
}

function isPrivateHost(host) {
  const h = String(host || '').toLowerCase().replace(/^\[|\]$/g, '');
  if (!h) return true;
  if (h === 'localhost' || h.endsWith('.localhost') || h.endsWith('.local') || h.endsWith('.internal') || h.endsWith('.lan') || h.endsWith('.home.arpa')) return true;
  const v4 = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(h);
  if (v4) {
    const [a, b] = [Number(v4[1]), Number(v4[2])];
    return a === 0 || a === 10 || a === 127 || (a === 169 && b === 254) || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || (a === 100 && b >= 64 && b <= 127) || a >= 224;
  }
  if (h.includes(':')) {
    if (h === '::' || h === '::1') return true;
    const dotted = /^::ffff:(\d+\.\d+\.\d+\.\d+)$/.exec(h);
    if (dotted) return isPrivateHost(dotted[1]);
    const hex = /^::ffff:([0-9a-f]{1,4}):([0-9a-f]{1,4})$/.exec(h);
    if (hex) {
      const hi = parseInt(hex[1], 16);
      const lo = parseInt(hex[2], 16);
      return isPrivateHost(`${hi >> 8}.${hi & 255}.${lo >> 8}.${lo & 255}`);
    }
    return /^f[cd]/.test(h) || /^fe[89ab]/.test(h);
  }
  if (!h.includes('.')) return true;
  return false;
}

function urlHost(u) {
  return u.hostname.replace(/^\[|\]$/g, '').toLowerCase();
}

function reachable(host, nodeHosts) {
  return nodeHosts.includes(host) || !isPrivateHost(host.replace(/\.+$/, ''));
}

function lastHeardOk(url, nodeHosts) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return false;
  }
  if (u.protocol !== 'http:' && u.protocol !== 'https:') return false;
  if (u.username || u.password || String(url).length > 2048) return false;
  return reachable(urlHost(u), nodeHosts);
}

function allowLastHeardRequest(url, nodeHosts) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return false;
  }
  if (u.protocol === 'data:' || u.protocol === 'blob:') return true;
  if (!['http:', 'https:', 'ws:', 'wss:'].includes(u.protocol)) return false;
  return reachable(urlHost(u), nodeHosts);
}

const LAST_HEARD_NAME_HOSTS = {
  'stats.allstarlink.org': 'ASL',
  'hose.brandmeister.network': 'Brandmeister',
  'tgif.network': 'TGIF',
  'freedmr.uk': 'FreeDMR',
  'openquad.net': 'QuadNet',
  'amcomm.network': 'AMCOMM',
  'kc3ol.net': 'QRM',
  'dmr.freestar.network': 'FreeStar',
  'register.ysfreflector.de': 'YSF',
  'xreflector.net': 'FCS',
  'fcs00.xreflector.net': 'FCS',
  'dstarusers.org': 'D-STAR',
  'xlx.ham-digital.net': 'XLX',
  'p25.mwtelemetry.com': 'P25',
  'nxdn.mwtelemetry.com': 'NXDN',
};
const NAME_PARAM = 'nc-name';
const NAME_MAX = 24;
const NAME_RE = /^[A-Za-z0-9 .+/&_-]+$/;

function cleanLastHeardName(value) {
  const s = String(value == null ? '' : value).trim();
  return s && s.length <= NAME_MAX && NAME_RE.test(s) ? s : '';
}

function splitLastHeardName(url) {
  const text = String(url || '');
  const i = text.indexOf('#');
  if (i < 0) return { url: text, name: '' };
  const parts = text.slice(i + 1).split('&');
  const hit = parts.find((p) => p.startsWith(`${NAME_PARAM}=`));
  if (!hit) return { url: text, name: '' };
  let raw = '';
  try {
    raw = decodeURIComponent(hit.slice(NAME_PARAM.length + 1));
  } catch {
    raw = '';
  }
  const rest = parts.filter((p) => p !== hit).join('&');
  return { url: text.slice(0, i) + (rest ? `#${rest}` : ''), name: cleanLastHeardName(raw) };
}

function lastHeardName(url, given) {
  const name = cleanLastHeardName(given);
  if (name) return name;
  let host = '';
  try {
    host = new URL(url).hostname.toLowerCase().replace(/^www\./, '');
  } catch {
    host = '';
  }
  if (Object.prototype.hasOwnProperty.call(LAST_HEARD_NAME_HOSTS, host)) return LAST_HEARD_NAME_HOSTS[host];
  return cleanLastHeardName(host) || 'Last Heard';
}

function hostsOfNode(node) {
  return [node.host, node.lanIp, node.awayHost].filter(Boolean).map((h) => h.toLowerCase());
}

function relaunchExec(env, platform, packaged, isFile) {
  if (platform === 'win32') {
    const exe = env && env.PORTABLE_EXECUTABLE_FILE;
    if (packaged && exe && /^[A-Za-z]:[\\/]/.test(exe) && /\.exe$/i.test(exe) && isFile(exe)) return exe;
    return '';
  }
  const image = env && env.APPIMAGE;
  if (image && image.startsWith('/') && isFile(image)) return image;
  return '';
}

module.exports = {
  relaunchExec,
  sandboxOff,
  ALLOWED_PERMISSIONS,
  DISABLED_FEATURES,
  SWITCHES,
  UNSAFE_SWITCHES,
  unsafeSwitches,
  allowPermission,
  allowRequest,
  allowShellRequest,
  NEVER_IDLE,
  neverIdle,
  LAST_HEARD_NAMES,
  isLastHeardWindow,
  promptRefused,
  ownLink,
  isPrivateHost,
  lastHeardOk,
  allowLastHeardRequest,
  hostsOfNode,
  cleanLastHeardName,
  splitLastHeardName,
  lastHeardName,
};
