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
  'SpareRendererForSitePerProcess',
  'DnsOverHttpsUpgrade',
  'AsyncDns',
];

const SWITCHES = [
  'disable-background-networking',
  'disable-component-update',
  'disable-default-apps',
  'disable-sync',
  'disable-domain-reliability',
  'disable-client-side-phishing-detection',
  'disable-breakpad',
  'disable-gpu-shader-disk-cache',
  'disable-gpu-program-cache',
  'no-pings',
  'no-default-browser-check',
  'dns-over-https-mode=off',
  'password-store=basic',
];

const JS_FLAGS = '--no-opt --no-maglev --no-sparkplug --regexp-interpret-all --wasm-jitless';
const FAST_JS_ARG = '--nb-fast-js';

function relaunchExec(env, execPath, packaged, isFile, platform = process.platform) {
  if (platform === 'win32') {
    const exe = env && env.PORTABLE_EXECUTABLE_FILE;
    if (packaged && exe && /^[A-Za-z]:[\\/]/.test(exe) && /\.exe$/i.test(exe) && isFile(exe)) return exe;
    return '';
  }
  const image = env && env.APPIMAGE;
  if (image && image.startsWith('/') && isFile(image)) return image;
  if (packaged && String(execPath).endsWith('-bin')) {
    const wrapper = String(execPath).slice(0, -4);
    if (isFile(wrapper)) return wrapper;
  }
  return '';
}

function relaunchArgv(argv, on) {
  const kept = (argv || []).filter((a) => a !== FAST_JS_ARG && !/^(nullbrowser:|https?:\/\/)/i.test(String(a)));
  if (on) kept.push(FAST_JS_ARG);
  return kept;
}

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
  'user-data-dir',
  'enable-logging',
  'renderer-cmd-prefix',
  'utility-cmd-prefix',
  'gpu-launcher',
];

const PAGE_SCHEMES = new Set(['http:', 'https:']);
const SUBRESOURCE_SCHEMES = new Set(['http:', 'https:', 'ws:', 'wss:', 'data:', 'blob:']);

const MULTI_SUFFIXES = new Set([
  'co.uk', 'org.uk', 'ac.uk', 'gov.uk', 'me.uk', 'ltd.uk', 'plc.uk', 'net.uk',
  'com.au', 'net.au', 'org.au', 'edu.au', 'gov.au', 'asn.au', 'id.au',
  'co.nz', 'org.nz', 'net.nz', 'govt.nz', 'ac.nz',
  'co.jp', 'ne.jp', 'or.jp', 'ac.jp', 'go.jp',
  'com.br', 'net.br', 'org.br', 'gov.br',
  'co.za', 'org.za', 'gov.za',
  'co.in', 'net.in', 'org.in', 'gov.in', 'ac.in',
  'com.cn', 'net.cn', 'org.cn', 'gov.cn',
  'com.mx', 'org.mx', 'gob.mx',
  'co.kr', 'or.kr', 'go.kr',
  'com.tw', 'org.tw', 'gov.tw',
  'com.hk', 'org.hk', 'gov.hk',
  'com.sg', 'org.sg', 'gov.sg',
  'com.ar', 'gob.ar', 'com.tr', 'gov.tr', 'co.il', 'org.il', 'gov.il',
  'github.io', 'gitlab.io', 'netlify.app', 'vercel.app', 'pages.dev', 'herokuapp.com',
  'blogspot.com', 'appspot.com', 'web.app', 'firebaseapp.com', 'azurewebsites.net', 'cloudfront.net',
]);

function unsafeSwitches(argv) {
  const found = [];
  for (const a of argv) {
    const m = /^--?([a-z][a-z0-9-]*)(=|$)/i.exec(String(a));
    if (m && UNSAFE_SWITCHES.includes(m[1].toLowerCase())) found.push(m[1].toLowerCase());
  }
  return found;
}

function hostOf(url) {
  try {
    return new URL(url).hostname.replace(/^\[|\]$/g, '').toLowerCase();
  } catch {
    return '';
  }
}

function isIp(host) {
  return /^\d{1,3}(\.\d{1,3}){3}$/.test(host) || host.includes(':');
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

function originOf(url) {
  try {
    return new URL(url).origin;
  } catch {
    return '';
  }
}

function siteOf(host) {
  const h = String(host || '').toLowerCase().replace(/^\[|\]$/g, '').replace(/\.$/, '');
  if (!h || isIp(h)) return h;
  const parts = h.split('.');
  if (parts.length <= 2) return h;
  const last2 = parts.slice(-2).join('.');
  if (MULTI_SUFFIXES.has(last2)) return parts.slice(-3).join('.');
  return last2;
}

function isThirdParty(requestUrl, topUrl) {
  const top = hostOf(topUrl);
  const req = hostOf(requestUrl);
  if (!top || !req) return false;
  return siteOf(top) !== siteOf(req);
}

function normalizeInput(text) {
  const t = String(text || '').trim();
  if (!t) return { blank: true };
  if (t === 'about:blank') return { blank: true };
  if (/\s/.test(t)) return { error: 'Type a web address, for example example.com. There is no search box.' };
  let candidate = t;
  if (!/^[a-z][a-z0-9+.-]*:/i.test(t) || /^[^/:]+:\d+(\/|$)/.test(t)) candidate = `https://${t}`;
  let u;
  try {
    u = new URL(candidate);
  } catch {
    return { error: 'That is not a web address.' };
  }
  if (!PAGE_SCHEMES.has(u.protocol)) return { error: `${u.protocol.replace(/:$/, '')} addresses are not opened here.` };
  if (!u.hostname) return { error: 'That is not a web address.' };
  if (u.username || u.password) return { error: 'Addresses with a user name or password in them are not opened here.' };
  return { url: u.toString() };
}

function httpsUpgrade(url, allowHttp) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  if (u.protocol !== 'http:') return null;
  const host = u.hostname.replace(/^\[|\]$/g, '').toLowerCase();
  if (isPrivateHost(host)) return null;
  if (allowHttp && allowHttp.has(host)) return null;
  u.protocol = 'https:';
  return u.toString();
}

function allowPageUrl(url) {
  if (url === 'about:blank') return true;
  try {
    return PAGE_SCHEMES.has(new URL(url).protocol);
  } catch {
    return false;
  }
}

function allowSubresource(url) {
  try {
    return SUBRESOURCE_SCHEMES.has(new URL(url).protocol);
  } catch {
    return false;
  }
}

function certTrustable(host) {
  return isPrivateHost(host);
}

function stripCookieHeaders(headers) {
  const out = {};
  let removed = false;
  for (const [k, v] of Object.entries(headers || {})) {
    if (k.toLowerCase() === 'set-cookie') {
      removed = true;
      continue;
    }
    out[k] = v;
  }
  return { headers: out, removed };
}

function chromiumUserAgent(ua) {
  const s = String(ua || '');
  const platform = (/^Mozilla\/5\.0 \(([^)]*)\)/.exec(s) || [])[1];
  const major = (/\bChrome\/(\d+)/.exec(s) || [])[1];
  if (!platform || !major) return s.replace(/\s+\S*[Ee]lectron\/\S+/g, '').replace(/\s+null-?browser\/\S+/gi, '').replace(/\s{2,}/g, ' ').trim();
  return `Mozilla/5.0 (${platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/${major}.0.0.0 Safari/537.36`;
}

function firstLanguage(preferred, locale) {
  const list = [...(Array.isArray(preferred) ? preferred : []), locale, 'en-US'];
  for (const l of list) {
    const tag = String(l || '').replace(/_/g, '-').split('.')[0];
    if (/^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$/.test(tag)) return tag;
  }
  return 'en-US';
}

const LOW_HINTS = new Set(['sec-ch-ua', 'sec-ch-ua-mobile', 'sec-ch-ua-platform']);
const EXTRA_HINTS = new Set(['ect', 'rtt', 'downlink', 'device-memory', 'dpr', 'viewport-width', 'width']);

function isExtraHint(name) {
  const n = String(name).toLowerCase();
  if (n.startsWith('sec-ch-')) return !LOW_HINTS.has(n);
  return EXTRA_HINTS.has(n);
}

function trimReferer(referer, url) {
  if (!referer) return '';
  let from;
  let to;
  try {
    from = new URL(referer);
    to = new URL(url);
  } catch {
    return '';
  }
  if (from.protocol === 'https:' && to.protocol === 'http:') return '';
  if (siteOf(from.hostname) === siteOf(to.hostname) && from.protocol === to.protocol) return referer;
  return `${from.origin}/`;
}

function minimalRequestHeaders(headers, url, lang) {
  let changed = false;
  const out = {};
  for (const [k, v] of Object.entries(headers || {})) {
    const n = k.toLowerCase();
    if (isExtraHint(n)) {
      changed = true;
      continue;
    }
    if (n === 'accept-language' && String(v) !== lang) {
      out[k] = lang;
      changed = true;
      continue;
    }
    if (n === 'referer') {
      const r = trimReferer(String(v), url);
      if (r !== String(v)) changed = true;
      if (r) out[k] = r;
      continue;
    }
    out[k] = v;
  }
  return { headers: out, changed };
}

const HINT_ASKS = new Set(['accept-ch', 'critical-ch', 'delegate-ch']);

function dropHintAsks(headers) {
  let changed = false;
  const out = {};
  for (const [k, v] of Object.entries(headers || {})) {
    if (HINT_ASKS.has(k.toLowerCase())) {
      changed = true;
      continue;
    }
    out[k] = v;
  }
  return changed ? out : null;
}

function leavesPage(current, next) {
  if (!current || !next) return false;
  const from = siteOf(hostOf(current));
  return Boolean(from) && from !== siteOf(hostOf(next));
}

module.exports = {
  leavesPage,
  firstLanguage,
  isExtraHint,
  trimReferer,
  minimalRequestHeaders,
  dropHintAsks,
  DISABLED_FEATURES,
  SWITCHES,
  JS_FLAGS,
  FAST_JS_ARG,
  relaunchArgv,
  relaunchExec,
  UNSAFE_SWITCHES,
  unsafeSwitches,
  hostOf,
  originOf,
  isPrivateHost,
  isIp,
  siteOf,
  isThirdParty,
  normalizeInput,
  httpsUpgrade,
  allowPageUrl,
  allowSubresource,
  certTrustable,
  stripCookieHeaders,
  chromiumUserAgent,
};
