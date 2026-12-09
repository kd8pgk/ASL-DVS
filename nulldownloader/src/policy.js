const path = require('node:path');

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

function unsafeSwitches(argv) {
  const found = [];
  for (const a of argv) {
    const m = /^--?([a-z][a-z0-9-]*)(=|$)/i.exec(String(a));
    if (m && UNSAFE_SWITCHES.includes(m[1].toLowerCase())) found.push(m[1].toLowerCase());
  }
  return found;
}

function downloadsFromUserDirs(text, home) {
  const m = /^\s*XDG_DOWNLOAD_DIR\s*=\s*"?([^"\n]*)"?/m.exec(String(text || ''));
  if (!m || !m[1].trim()) return path.join(home, 'Downloads');
  const value = m[1].trim().replace(/\$HOME|\$\{HOME\}/g, home);
  if (!path.isAbsolute(value)) return path.join(home, 'Downloads');
  return value;
}

const MAX_URL = 4096;

function normalizeLink(text) {
  let t = String(text || '').trim().replace(/^<|>$/g, '');
  if (!t) return { error: 'empty' };
  if (t.length > MAX_URL) return { error: 'the link is too long' };
  if (!/^[a-z][a-z0-9+.-]*:/i.test(t)) t = `https://${t}`;
  let u;
  try {
    u = new URL(t);
  } catch {
    return { error: 'not a web link' };
  }
  if (u.protocol !== 'http:' && u.protocol !== 'https:') return { error: `${u.protocol.replace(':', '')} links are not downloaded` };
  if (u.username || u.password) return { error: 'links with a user name or password are not used' };
  if (!u.hostname) return { error: 'not a web link' };
  u.hash = '';
  return { url: u.href, host: u.host, secure: u.protocol === 'https:' };
}

function splitLinks(text) {
  return String(text || '').split(/\s+/).map((s) => s.trim()).filter(Boolean);
}

module.exports = { DISABLED_FEATURES, SWITCHES, UNSAFE_SWITCHES, unsafeSwitches, downloadsFromUserDirs, normalizeLink, splitLinks };
