const fs = require('node:fs');
const path = require('node:path');

const APP_NAME = 'Null Downloader';
const APP_DIR_NAME = 'Null Downloader';
const EXE_NAME = 'NullDownloaderWin.exe';
const SCHEMES = ['nulldl', 'dsdl'];
const APP_USER_MODEL_ID = 'io.github.kd8pgk.nulldownloader';

function winPaths({ localAppData, appData, desktop }) {
  const w = path.win32;
  const appDir = w.join(localAppData, 'Programs', APP_DIR_NAME);
  return {
    appDir,
    app: w.join(appDir, EXE_NAME),
    version: w.join(appDir, 'version'),
    menu: w.join(appData, 'Microsoft', 'Windows', 'Start Menu', 'Programs', `${APP_NAME}.lnk`),
    shortcut: desktop ? w.join(desktop, `${APP_NAME}.lnk`) : '',
  };
}

function runningExe(env, packaged, isFile) {
  const exe = env && env.PORTABLE_EXECUTABLE_FILE;
  if (packaged && exe && /^[A-Za-z]:[\\/]/.test(exe) && /\.exe$/i.test(exe) && isFile(exe)) return exe;
  return '';
}

function sameFile(a, b) {
  return path.resolve(a).toLowerCase() === path.resolve(b).toLowerCase();
}

function readText(file) {
  try {
    return fs.readFileSync(file, 'utf8').trim();
  } catch {
    return '';
  }
}

function winStatus(paths, running, version) {
  const installed = fs.existsSync(paths.app) && fs.existsSync(paths.menu);
  const installedVersion = installed ? readText(paths.version) : '';
  return {
    available: Boolean(running),
    installed,
    installedVersion,
    fromInstalled: Boolean(running) && sameFile(running, paths.app),
    newer: installed && installedVersion !== '' && installedVersion !== version,
    shortcut: Boolean(paths.shortcut) && fs.existsSync(paths.shortcut),
  };
}

function link(shell, file, target) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  return shell.writeShortcutLink(file, 'create', {
    target,
    cwd: path.dirname(target),
    description: APP_NAME,
    icon: target,
    iconIndex: 0,
    appUserModelId: APP_USER_MODEL_ID,
  });
}

function winInstall({ paths, running, version, shell, app, desktop = true }) {
  if (!running || !fs.existsSync(running)) return { error: 'This copy is not the portable exe, so there is nothing to add.' };
  fs.mkdirSync(paths.appDir, { recursive: true });
  if (!sameFile(running, paths.app)) {
    const tmp = `${paths.app}.tmp`;
    try {
      fs.copyFileSync(running, tmp);
      fs.renameSync(tmp, paths.app);
    } catch (err) {
      try {
        fs.unlinkSync(tmp);
      } catch {}
      if (err && (err.code === 'EBUSY' || err.code === 'EPERM' || err.code === 'EACCES')) return { error: 'The copy the menu starts is open. Close it, then try again.' };
      throw err;
    }
  }
  fs.writeFileSync(paths.version, `${version}\n`);
  if (!link(shell, paths.menu, paths.app)) return { error: 'The Start menu entry could not be made.' };
  let shortcut = '';
  if (desktop && paths.shortcut && fs.existsSync(path.dirname(paths.shortcut))) {
    if (link(shell, paths.shortcut, paths.app)) shortcut = paths.shortcut;
  }
  let scheme = false;
  try {
    scheme = Boolean(app) && SCHEMES.map((x) => app.setAsDefaultProtocolClient(x, paths.app, [])).every(Boolean);
  } catch {
    scheme = false;
  }
  return { ok: true, shortcut, scheme };
}

function winRemove({ paths, app }) {
  try {
    if (app) for (const x of SCHEMES) app.removeAsDefaultProtocolClient(x, paths.app, []);
  } catch {}
  for (const f of [paths.shortcut, paths.menu, paths.version, paths.app]) {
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

function winLauncher({ app, shell, env, real }) {
  const paths = () => winPaths({ localAppData: real.LOCALAPPDATA || '', appData: real.APPDATA || '', desktop: real.desktop || '' });
  const running = () => runningExe(env, app.isPackaged, (f) => {
    try {
      return fs.statSync(f).isFile();
    } catch {
      return false;
    }
  });
  return {
    status: () => winStatus(paths(), running(), app.getVersion()),
    install: () => winInstall({ paths: paths(), running: running(), version: app.getVersion(), shell, app }),
    remove: () => winRemove({ paths: paths(), app }),
  };
}

module.exports = { SCHEMES, winPaths, runningExe, winStatus, winInstall, winRemove, winLauncher, EXE_NAME, APP_NAME };
