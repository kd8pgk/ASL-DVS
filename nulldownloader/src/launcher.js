const fs = require('node:fs');
const path = require('node:path');

const APP_ID = 'nulldownloader';
const LEGACY_ID = 'desktopdownloader';
const SCHEME = 'nulldl';
const SCHEMES = ['nulldl', 'dsdl'];
const MIME = `x-scheme-handler/${SCHEME}`;
const MIMES = SCHEMES.map((x) => `x-scheme-handler/${x}`);

function desktopDirFrom(home, userDirsText) {
  const m = /^\s*XDG_DESKTOP_DIR\s*=\s*"([^"\n]*)"/m.exec(String(userDirsText || ''));
  if (m) {
    const v = m[1].replace(/^\$HOME(?=\/|$)/, home);
    if (path.isAbsolute(v) && path.resolve(v) !== path.resolve(home)) return v;
  }
  return path.join(home, 'Desktop');
}

function execQuote(file) {
  const p = String(file);
  if (!p || /["`$\\\n\r]/.test(p)) return '';
  return `"${p.replace(/%/g, '%%')}"`;
}

function readText(file) {
  try {
    return fs.readFileSync(file, 'utf8').trim();
  } catch {
    return '';
  }
}

function writeAtomic(file, data, mode) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const tmp = `${file}.tmp`;
  fs.writeFileSync(tmp, data);
  if (mode) fs.chmodSync(tmp, mode);
  fs.renameSync(tmp, file);
}

function launcherPaths(home, desktopDir, configDir) {
  const share = path.join(home, '.local', 'share');
  return {
    appDir: path.join(share, 'null-downloader'),
    app: path.join(share, 'null-downloader', 'NullDownloader.AppImage'),
    version: path.join(share, 'null-downloader', 'version'),
    menu: path.join(share, 'applications', `${APP_ID}.desktop`),
    icon: path.join(share, 'icons', 'hicolor', '256x256', 'apps', `${APP_ID}.png`),
    shortcut: desktopDir ? path.join(desktopDir, `${APP_ID}.desktop`) : '',
    mimeapps: path.join(configDir || path.join(home, '.config'), 'mimeapps.list'),
    legacy: {
      appDir: path.join(share, 'desktop-downloader'),
      files: [
        path.join(share, 'desktop-downloader', 'DesktopDownloader.AppImage'),
        path.join(share, 'desktop-downloader', 'version'),
        path.join(share, 'applications', `${LEGACY_ID}.desktop`),
        path.join(share, 'icons', 'hicolor', '256x256', 'apps', `${LEGACY_ID}.png`),
        desktopDir ? path.join(desktopDir, `${LEGACY_ID}.desktop`) : '',
      ].filter(Boolean),
    },
  };
}

function desktopEntry({ exec, version }) {
  const cmd = execQuote(exec);
  if (!cmd) return '';
  return [
    '[Desktop Entry]',
    'Type=Application',
    'Name=Null Downloader',
    'Comment=Downloads one file at a time, resumes after drops, checks each file before release',
    `Exec=${cmd} %u`,
    `TryExec=${String(exec).replace(/%/g, '%%')}`,
    `Icon=${APP_ID}`,
    'Terminal=false',
    'Categories=Network;FileTransfer;',
    `MimeType=${MIMES.join(';')};`,
    `StartupWMClass=${APP_ID}`,
    `X-NullDownloader-Version=${version}`,
    '',
  ].join('\n');
}

function withSchemes(text, on) {
  return MIMES.reduce((t, mime) => withScheme(t, on, mime), text);
}

function withScheme(text, on, mime = MIME) {
  const MIME = mime;
  const ours = `${APP_ID}.desktop`;
  const old = `${LEGACY_ID}.desktop`;
  const lines = String(text || '').split('\n');
  if (lines.length && lines[lines.length - 1] === '') lines.pop();
  const out = [];
  let section = '';
  let placed = false;
  let sawDefaults = false;
  for (const line of lines) {
    const head = /^\s*\[([^\]]+)\]\s*$/.exec(line);
    if (head) {
      if (section === 'Default Applications' && on && !placed) {
        out.push(`${MIME}=${ours}`);
        placed = true;
      }
      section = head[1];
      if (section === 'Default Applications') sawDefaults = true;
      out.push(line);
      continue;
    }
    const kv = /^\s*([^=]+?)\s*=\s*(.*)$/.exec(line);
    if (section === 'Default Applications' && kv && kv[1] === MIME) {
      const others = kv[2].split(';').map((v) => v.trim()).filter((v) => v && v !== ours && v !== old);
      if (on && !placed) {
        out.push(`${MIME}=${[ours, ...others].join(';')}`);
        placed = true;
      } else if (!on && others.length) {
        out.push(`${MIME}=${others.join(';')}`);
      }
      continue;
    }
    out.push(line);
  }
  if (on && !placed) {
    if (!sawDefaults) {
      if (out.length && out[out.length - 1] !== '') out.push('');
      out.push('[Default Applications]');
    }
    out.push(`${MIME}=${ours}`);
  }
  return out.length ? `${out.join('\n')}\n` : '';
}

function schemeOwned(text) {
  let section = '';
  for (const line of String(text || '').split('\n')) {
    const head = /^\s*\[([^\]]+)\]\s*$/.exec(line);
    if (head) {
      section = head[1];
      continue;
    }
    const kv = /^\s*([^=]+?)\s*=\s*(.*)$/.exec(line);
    if (section === 'Default Applications' && kv && kv[1] === MIME) return kv[2].split(';')[0] === `${APP_ID}.desktop`;
  }
  return false;
}

function launcherStatus(paths, running, version) {
  const installed = fs.existsSync(paths.app) && fs.existsSync(paths.menu);
  const installedVersion = installed ? readText(paths.version) : '';
  return {
    available: Boolean(running),
    installed,
    installedVersion,
    fromInstalled: Boolean(running) && path.resolve(running) === path.resolve(paths.app),
    newer: installed && installedVersion !== '' && installedVersion !== version,
    shortcut: Boolean(paths.shortcut) && fs.existsSync(paths.shortcut),
    scheme: schemeOwned(readText(paths.mimeapps)),
  };
}

function installLauncher({ paths, running, iconPng, version, desktop = true }) {
  if (!running || !fs.existsSync(running)) return { error: 'This copy is not running from an AppImage, so there is nothing to add.' };
  const entry = desktopEntry({ exec: paths.app, version });
  if (!entry) return { error: 'The home folder path has characters a launcher cannot hold.' };
  fs.mkdirSync(paths.appDir, { recursive: true });
  if (path.resolve(running) !== path.resolve(paths.app)) {
    const tmp = `${paths.app}.tmp`;
    fs.copyFileSync(running, tmp);
    fs.chmodSync(tmp, 0o755);
    fs.renameSync(tmp, paths.app);
  }
  writeAtomic(paths.version, `${version}\n`);
  if (iconPng) writeAtomic(paths.icon, iconPng);
  writeAtomic(paths.menu, entry, 0o644);
  writeAtomic(paths.mimeapps, withSchemes(readText(paths.mimeapps), true), 0o644);
  removeLegacy(paths);
  let shortcut = '';
  if (desktop && paths.shortcut && fs.existsSync(path.dirname(paths.shortcut))) {
    writeAtomic(paths.shortcut, entry, 0o755);
    shortcut = paths.shortcut;
  }
  return { ok: true, shortcut };
}

function removeLegacy(paths) {
  const legacy = paths.legacy || { files: [], appDir: '' };
  let removed = 0;
  for (const f of legacy.files) {
    try {
      fs.unlinkSync(f);
      removed += 1;
    } catch {
      continue;
    }
  }
  if (legacy.appDir) {
    try {
      fs.rmdirSync(legacy.appDir);
    } catch {}
  }
  return removed;
}

function removeLauncher({ paths }) {
  removeLegacy(paths);
  if (fs.existsSync(paths.mimeapps)) {
    const before = readText(paths.mimeapps);
    const after = withSchemes(before, false);
    if (after.trim() !== before.trim()) writeAtomic(paths.mimeapps, after, 0o644);
  }
  for (const f of [paths.shortcut, paths.menu, paths.icon, paths.version, paths.app]) {
    if (!f) continue;
    try {
      fs.unlinkSync(f);
    } catch {
      continue;
    }
  }
  try {
    fs.rmdirSync(paths.appDir);
  } catch {
    return { ok: true };
  }
  return { ok: true };
}

function launcherEnv({ packaged, env, home }) {
  const runningAppImage = () => (packaged ? env.APPIMAGE || '' : env.DD_TEST_APPIMAGE || '');
  const homeDir = () => (!packaged && env.DD_TEST_HOME ? env.DD_TEST_HOME : home);
  const configDir = () => {
    if (!packaged && env.DD_TEST_HOME) return path.join(env.DD_TEST_HOME, '.config');
    return env.XDG_CONFIG_HOME && path.isAbsolute(env.XDG_CONFIG_HOME) ? env.XDG_CONFIG_HOME : path.join(homeDir(), '.config');
  };
  const desktopDir = () => {
    const h = homeDir();
    let text = '';
    try {
      text = fs.readFileSync(path.join(configDir(), 'user-dirs.dirs'), 'utf8');
    } catch {
      text = '';
    }
    return desktopDirFrom(h, text);
  };
  return { runningAppImage, homeDir, desktopDir, launcherPaths: () => launcherPaths(homeDir(), desktopDir(), configDir()) };
}

function linkFromArg(arg) {
  let t = String(arg || '').trim();
  if (!t || t.startsWith('-') || t.length > 4200) return '';
  const scheme = SCHEMES.find((x) => t.toLowerCase().startsWith(`${x}:`));
  if (scheme) {
    t = t.slice(scheme.length + 1);
    if (/^\/\/https?(:|%3a)/i.test(t)) t = t.slice(2);
    try {
      if (/^https?%3a/i.test(t)) t = decodeURIComponent(t);
    } catch {
      return '';
    }
  }
  return /^https?:\/\//i.test(t) ? t : '';
}

function linksFromArgv(argv) {
  const out = [];
  for (const a of Array.isArray(argv) ? argv : []) {
    const l = linkFromArg(a);
    if (l && !out.includes(l)) out.push(l);
    if (out.length >= 50) break;
  }
  return out;
}

module.exports = { APP_ID, LEGACY_ID, SCHEME, SCHEMES, MIME, MIMES, withSchemes, removeLegacy, launcherEnv, desktopDirFrom, launcherPaths, execQuote, desktopEntry, withScheme, schemeOwned, launcherStatus, installLauncher, removeLauncher, linkFromArg, linksFromArgv };
