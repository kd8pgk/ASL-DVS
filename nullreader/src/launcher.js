const fs = require('node:fs');
const path = require('node:path');

const APP_ID = 'nullreader';
const WM_CLASS = 'nullreader';
const PREFIX = 'null-reader-';
const SCHEME = 'nullreader';
const MIME = `x-scheme-handler/${SCHEME}`;
const MIMES = [
  'application/epub+zip',
  'application/x-fictionbook+xml',
  'application/vnd.oasis.opendocument.text',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'application/rtf',
  'text/rtf',
  'application/x-mobipocket-ebook',
  'application/vnd.amazon.ebook',
  'application/vnd.comicbook+zip',
  'application/x-cbz',
  'application/pdf',
  'text/plain',
  'text/markdown',
  'text/x-markdown',
];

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


function launcherPaths(home, desktopDir) {
  const share = path.join(home, '.local', 'share');
  return {
    appDir: path.join(share, 'null-reader'),
    app: path.join(share, 'null-reader', 'NullReader.AppImage'),
    version: path.join(share, 'null-reader', 'version'),
    menu: path.join(share, 'applications', `${APP_ID}.desktop`),
    icon: path.join(share, 'icons', 'hicolor', '256x256', 'apps', `${APP_ID}.png`),
    shortcut: desktopDir ? path.join(desktopDir, `${APP_ID}.desktop`) : '',
    mimeapps: path.join(home, '.config', 'mimeapps.list'),
  };
}

function desktopEntry({ exec, version }) {
  const cmd = execQuote(exec);
  if (!cmd) return '';
  return [
    '[Desktop Entry]',
    'Type=Application',
    'Name=Null Reader',
    'Comment=A private reader that keeps no history',
    `Exec=${cmd} %U`,
    `TryExec=${String(exec).replace(/%/g, '%%')}`,
    `Icon=${APP_ID}`,
    'Terminal=false',
    'Categories=Office;Viewer;',
    `MimeType=${[...MIMES, MIME].join(';')};`,
    `StartupWMClass=${WM_CLASS}`,
    `X-NullReader-Version=${version}`,
    '',
  ].join('\n');
}

function withScheme(text, on) {
  const ours = `${APP_ID}.desktop`;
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
      const others = kv[2].split(';').map((v) => v.trim()).filter((v) => v && v !== ours);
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
  };
}

function installLauncher({ paths, running, iconPng, version, desktop = true }) {
  if (!running || !fs.existsSync(running)) return { error: 'This copy is not running from an AppImage, so there is nothing to add.' };
  if (paths.appDir.includes(`${path.sep}${PREFIX}`)) return { error: 'The home folder is a RAM folder, so nothing was added.' };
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
  if (paths.mimeapps) writeAtomic(paths.mimeapps, withScheme(readText(paths.mimeapps), true), 0o644);
  let shortcut = '';
  if (desktop && paths.shortcut && fs.existsSync(path.dirname(paths.shortcut))) {
    writeAtomic(paths.shortcut, entry, 0o755);
    shortcut = paths.shortcut;
  }
  return { ok: true, shortcut };
}

function removeLauncher({ paths }) {
  if (paths.mimeapps && fs.existsSync(paths.mimeapps)) {
    const before = readText(paths.mimeapps);
    const after = withScheme(before, false);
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
  const runningAppImage = () => (packaged ? env.APPIMAGE || '' : env.NULLREADER_TEST_APPIMAGE || '');
  const homeDir = () => (!packaged && env.NULLREADER_TEST_HOME ? env.NULLREADER_TEST_HOME : home);
  const desktopDir = () => {
    const h = homeDir();
    let text = '';
    try {
      text = fs.readFileSync(path.join(h, '.config', 'user-dirs.dirs'), 'utf8');
    } catch {
      text = '';
    }
    return desktopDirFrom(h, text);
  };
  return { runningAppImage, homeDir, desktopDir, launcherPaths: () => launcherPaths(homeDir(), desktopDir()) };
}

module.exports = { launcherEnv, MIME, SCHEME, MIMES, withScheme, APP_ID, WM_CLASS, desktopDirFrom, launcherPaths, execQuote, desktopEntry, launcherStatus, installLauncher, removeLauncher };
