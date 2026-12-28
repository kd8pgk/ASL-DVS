const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const P = require('../src/policy');
const UP = require('../src/updater');
const LG = require('../src/logins');
const { normalizeNode } = require('../src/node');

const hosts = P.hostsOfNode(normalizeNode({ host: 'Pi.local', lanIp: '192.168.1.5', awayHost: 'node.example.com' }).node);

test('hosts of a node are its address, LAN address and away address, lower-case', () => {
  assert.deepEqual(hosts, ['pi.local', '192.168.1.5', 'node.example.com']);
});

test('only the microphone, speaker choice and clipboard writes can be granted', () => {
  assert.deepEqual([...P.ALLOWED_PERMISSIONS].sort(), ['clipboard-sanitized-write', 'media', 'speaker-selection']);
  assert.equal(P.allowPermission('media', 'https://pi.local:8993', hosts, ['audio']), true);
  assert.equal(P.allowPermission('media', 'https://pi.local:8993', hosts, 'audio'), true);
  assert.equal(P.allowPermission('clipboard-sanitized-write', 'http://192.168.1.5:8993', hosts), true);
  assert.equal(P.allowPermission('speaker-selection', 'https://pi.local:8993', hosts), true);
});

test('video, mixed and unknown media is refused', () => {
  assert.equal(P.allowPermission('media', 'https://pi.local', hosts, ['audio', 'video']), false);
  assert.equal(P.allowPermission('media', 'https://pi.local', hosts, ['video']), false);
  assert.equal(P.allowPermission('media', 'https://pi.local', hosts, 'unknown'), false);
  assert.equal(P.allowPermission('media', 'https://pi.local', hosts, undefined), false);
  assert.equal(P.allowPermission('media', 'https://pi.local', hosts, []), false);
});

test('every other permission is refused, even on the node', () => {
  for (const p of ['geolocation', 'notifications', 'clipboard-read', 'midi', 'midiSysex', 'display-capture', 'fullscreen', 'openExternal', 'idle-detection', 'unknown', 'fileSystem', 'pointerLock', 'keyboardLock', 'window-management', 'storage-access']) {
    assert.equal(P.allowPermission(p, 'https://pi.local', hosts, ['audio']), false, p);
  }
});

test('a permission is refused for an origin that is not the node', () => {
  assert.equal(P.allowPermission('media', 'https://evil.example', hosts, ['audio']), false);
  assert.equal(P.allowPermission('media', 'not a url', hosts, ['audio']), false);
  assert.equal(P.allowPermission('media', '', hosts, ['audio']), false);
});

test('requests go only to the node, and data or blob', () => {
  for (const u of ['https://pi.local:8993/x', 'http://192.168.1.5/y', 'wss://node.example.com/ws', 'ws://pi.local:8993/ws', 'data:text/plain,hi', 'blob:https://pi.local/abc']) {
    assert.equal(P.allowRequest(u, hosts), true, u);
  }
  for (const u of ['https://example.org/', 'http://pi.local.evil.example/', 'file:///etc/passwd', 'ftp://pi.local/', 'chrome://gpu', 'devtools://devtools/', 'junk', 'https://pi.local@evil.example/', 'https://pi.local:9999/favicon.ico', 'http://pi.local/FAVICON.ICO']) {
    assert.equal(P.allowRequest(u, hosts), false, u);
  }
});

test('the shell may read only its own files', () => {
  assert.equal(P.allowShellRequest('file:///app/ui/index.html'), true);
  assert.equal(P.allowShellRequest('data:image/png;base64,AA'), true);
  assert.equal(P.allowShellRequest('https://example.org/'), false);
  assert.equal(P.allowShellRequest('ws://127.0.0.1/'), false);
  assert.equal(P.allowShellRequest('devtools://devtools/'), false);
});

test('the shell page keeps a strict content security policy', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'ui', 'index.html'), 'utf8');
  assert.match(html, /default-src 'none'/);
  const loads = html.replace(/placeholder="[^"]*"/g, '');
  assert.doesNotMatch(loads, /unsafe-inline|unsafe-eval|https?:\/\//);
  assert.doesNotMatch(html, /<script(?![^>]*\bsrc=)/);
});

test('no source file turns off a Chromium or Electron protection or reaches the network by itself', () => {
  const dir = path.join(__dirname, '..', 'src');
  const banned = [
    /nodeIntegration:\s*true/,
    /contextIsolation:\s*false/,
    /sandbox:\s*false/,
    /webSecurity:\s*false/,
    /allowRunningInsecureContent/,
    /webviewTag:\s*true/,
    /enableRemoteModule/,
    /ignore-certificate-errors/,
    /disable-web-security/,
    /remote-debugging/,
    /--inspect/,
    /openDevTools/,
    /autoUpdater/,
    /crashReporter/,
    /require\(['"]node:(https?|dgram|dns|tls|child_process|worker_threads)['"]\)/,
    /require\(['"](https?|dgram|dns|tls|child_process|worker_threads)['"]\)/,
    /\bfetch\(/,
    /net\.request|net\.fetch/,
    /XMLHttpRequest/,
    /executeJavaScript/,
    /\beval\(/,
    /new Function\(/,
  ];
  const listed = /remote-debugging|--inspect|ignore-certificate-errors|disable-web-security|allow-running-insecure-content/;
  for (const f of fs.readdirSync(dir)) {
    const text = fs.readFileSync(path.join(dir, f), 'utf8');
    for (const re of banned) {
      if (f === 'policy.js' && listed.test(re.source)) continue;
      if (['updater.js', 'logins.js'].includes(f) && re.source === 'net\\.request|net\\.fetch') continue;
      if (f === 'logins.js' && re.source === 'XMLHttpRequest') continue;
      assert.doesNotMatch(text, re, `${f} contains ${re}`);
    }
  }
});

test('the Update button is the only thing that asks the internet, and only when it is pressed', () => {
  const dir = path.join(__dirname, '..', 'src');
  const read = (f) => fs.readFileSync(path.join(dir, f), 'utf8').replace(/\r\n/g, '\n');
  const up = read('updater.js');
  assert.equal((up.match(/net\.(request|fetch)\(/g) || []).length, 1);
  assert.deepEqual([UP.REPO, UP.API, UP.WEB, UP.FILE_HOSTS], ['kd8pgk/ASL-DVS', 'https://api.github.com', 'https://github.com', ['objects.githubusercontent.com', 'release-assets.githubusercontent.com']]);
  assert.match(up, /if \(hops > MAX_HOPS \|\| !allow\(to\)\)/);
  assert.match(up, /credentials: 'omit'/);
  const calls = fs.readdirSync(dir).flatMap((f) => (read(f).match(/updater\.start\(/g) || []).map(() => f));
  assert.deepEqual(calls, ['ipc.js']);
  assert.match(read('ipc.js'), /ipcMain\.handle\('update:start', \(e\) => \{\n    if \(!fromShell\(e\)\) return \{ ok: false \};\n    updater\.start\(\);/);
  const ui = fs.readFileSync(path.join(__dirname, '..', 'ui', 'app.js'), 'utf8');
  assert.equal((ui.match(/startUpdate\(/g) || []).length, 1);
  assert.equal((ui.match(/updateClick/g) || []).length, 3, 'the Update and Try again buttons');
  const main = read('main.js');
  assert.match(main, /const updateTest = !app\.isPackaged && process\.env\.NODECONTROLLER_TEST_UPDATE \? process\.env\.NODECONTROLLER_TEST_UPDATE : '';/);
  assert.equal((main.match(/NODECONTROLLER_TEST_UPDATE/g) || []).length, 2);
});

test('the Log in button is the only thing that sends a password, and only to a saved node', () => {
  const dir = path.join(__dirname, '..', 'src');
  const read = (f) => fs.readFileSync(path.join(dir, f), 'utf8').replace(/\r\n/g, '\n');
  const lg = read('logins.js');
  assert.equal((lg.match(/net\.(request|fetch)\(/g) || []).length, 1);
  assert.match(lg, /net\.request\(\{ url: `\$\{originOf\(target\)\}\$\{pathName\}`, method: body \? 'POST' : 'GET', session: getSession\(node\), redirect: 'error', credentials: 'omit', cache: 'no-store' \}\)/);
  assert.match(lg, /if \(!PATHS\.includes\(pathName\)\)/);
  assert.deepEqual(lg.match(/.*XMLHttpRequest.*/g), ["      req.setHeader('X-Requested-With', 'XMLHttpRequest');"], 'the header every tool asks for, never the object');
  assert.deepEqual([...LG.PATHS].sort(), ['/api/login', '/api/status', '/api/whoami']);
  assert.deepEqual(LG.LOGIN_PAGES, ['controller', 'sysmon', 'nodemon', 'talker', 'lastheard', 'recorder', 'wifimon', 'piper', 'pibrary']);
  for (const id of ['h44', 'instmon', 'termon']) assert.equal(LG.LOGIN_PAGES.includes(id), false, id);
  const users = (re) => fs.readdirSync(dir).filter((f) => re.test(read(f)));
  assert.deepEqual(users(/logins\.start\(/), ['main.js']);
  assert.deepEqual(users(/logInNode\(/).sort(), ['ipc.js', 'main.js']);
  assert.match(read('ipc.js'), /ipcMain\.handle\('login:start', \(e, arg\) => \{\n    if \(!fromShell\(e\)/);
  const ui = fs.readFileSync(path.join(__dirname, '..', 'ui', 'app.js'), 'utf8');
  assert.equal((ui.match(/nc\.logIn\(/g) || []).length, 2, 'the Log in button and the box it opens');
  const ses = read('sessions.js');
  assert.equal((ses.match(/setCertificateVerifyProc/g) || []).length, 1);
  assert.match(ses, /callback\(ok \? 0 : -3\);/);
});

test('a log-in request reaches only the log-in addresses of that node', () => {
  const own = ['pi.local', '192.168.1.5'];
  for (const u of ['https://pi.local:9999/api/login', 'http://192.168.1.5:8989/api/whoami', 'http://pi.local:8765/api/status']) assert.equal(LG.allowLoginRequest(u, own), true, u);
  for (const u of ['https://pi.local:9999/', 'https://pi.local/api/login?x=1', 'https://pi.local/api/logout', 'https://a:b@pi.local/api/login', 'https://evil.example/api/login', 'ws://pi.local/api/login', 'file:///api/login', 'x', '']) assert.equal(LG.allowLoginRequest(u, own), false, u);
});

test('a saved password goes only through the keyring, and never into the log or the node list', () => {
  const dir = path.join(__dirname, '..', 'src');
  const read = (f) => fs.readFileSync(path.join(dir, f), 'utf8');
  assert.deepEqual(fs.readdirSync(dir).filter((f) => /safeStorage/.test(read(f))), ['main.js']);
  assert.equal((read('main.js').match(/safeStorage/g) || []).length, 2, 'taken from Electron and handed to the keyring');
  assert.doesNotMatch(read('keyring.js') + read('logins.js'), /encryptString\(|decryptString\(|getSelectedStorageBackend|setUsePlainTextEncryption/);
  for (const f of ['main.js', 'logins.js', 'ipc.js', 'keyring.js']) for (const m of read(f).match(/(log|logLine)\(.*/g) || []) assert.doesNotMatch(m, /\$\{password|\$\{pw|\.password|entry\.pw/, `${f}: ${m}`);
  assert.doesNotMatch(read('store.js') + read('node.js'), /password/);
});

test('only the route probe and the power calls open sockets', () => {
  const dir = path.join(__dirname, '..', 'src');
  const users = fs.readdirSync(dir).filter((f) => /require\(['"]node:net['"]\)|require\(['"]net['"]\)/.test(fs.readFileSync(path.join(dir, f), 'utf8')));
  assert.deepEqual(users.sort(), ['power.js', 'route.js']);
});

test('the power calls reach only the local system bus, and only logind', () => {
  const dir = path.join(__dirname, '..', 'src');
  const power = fs.readFileSync(path.join(dir, 'power.js'), 'utf8');
  assert.equal((power.match(/net\.createConnection\(/g) || []).length, 1);
  assert.match(power, /net\.createConnection\(socketPath\)/);
  assert.match(power, /opts\.socketPath \|\| SYSTEM_BUS/);
  assert.match(power, /const SYSTEM_BUS = '\/run\/dbus\/system_bus_socket';/);
  assert.doesNotMatch(power, /createServer|\.listen\(|DBUS_SYSTEM_BUS_ADDRESS|DBUS_SESSION/);
  const users = fs.readdirSync(dir).filter((f) => /callLogin1|busCall/.test(fs.readFileSync(path.join(dir, f), 'utf8')));
  assert.deepEqual(users.sort(), ['ipc.js', 'power.js']);
  const main = fs.readFileSync(path.join(dir, 'main.js'), 'utf8');
  const uses = main.match(/NODECONTROLLER_TEST_BUS/g) || [];
  assert.equal(uses.length, 2);
  assert.match(main, /const powerBus = !app\.isPackaged && process\.env\.NODECONTROLLER_TEST_BUS \? process\.env\.NODECONTROLLER_TEST_BUS : PW\.SYSTEM_BUS;/);
  const ipc = fs.readFileSync(path.join(dir, 'ipc.js'), 'utf8');
  assert.match(ipc, /PW\.callLogin1\(action, \{ socketPath: powerBus \}\)/);
  assert.match(ipc, /!PW\.choices\(process\.platform\)\.includes\(action\)/);
});

test('debugging and security-weakening switches are found, in any spelling', () => {
  assert.deepEqual(P.unsafeSwitches(['--remote-debugging-port=9222']), ['remote-debugging-port']);
  assert.deepEqual(P.unsafeSwitches(['--inspect', '--Remote-Debugging-Pipe', '-disable-web-security']), ['inspect', 'remote-debugging-pipe', 'disable-web-security']);
  assert.deepEqual(P.unsafeSwitches(['--js-flags=--expose-gc', '--proxy-server=x:1', '--user-data-dir=/tmp/x']), ['js-flags', 'proxy-server', 'user-data-dir']);
  assert.deepEqual(P.unsafeSwitches(['--ignore-certificate-errors']), ['ignore-certificate-errors']);
});

test('ordinary arguments are not flagged', () => {
  assert.deepEqual(P.unsafeSwitches([]), []);
  assert.deepEqual(P.unsafeSwitches(['--no-sandbox', '--disable-gpu', '/home/u/file.json', '--inspector-not-a-switch']), []);
});

test('private, loopback and local names are recognised', () => {
  for (const h of ['localhost', 'a.localhost', 'pi.local', 'router.lan', 'x.internal', 'nas', '10.1.2.3', '127.0.0.1', '172.16.0.1', '172.31.255.1', '192.168.1.5', '169.254.1.1', '100.64.0.1', '0.0.0.0', '224.0.0.1', '::1', '::', 'fe80::1', 'fd00::1', '::ffff:192.168.1.5', '::ffff:c0a8:105', '::ffff:a00:1', '']) {
    assert.equal(P.isPrivateHost(h), true, h);
  }
  for (const h of ['example.com', 'www.allstarlink.org', '8.8.8.8', '44.1.2.3', '172.32.0.1', '172.15.0.1', '100.63.0.1', '2606:4700::1111', '::ffff:8.8.8.8', '::ffff:808:808']) {
    assert.equal(P.isPrivateHost(h), false, h);
  }
});

test('a Last Heard address must be a plain public web address, or a saved node', () => {
  const nodeHosts = ['192.168.1.50', 'pi.local'];
  for (const u of ['https://stats.example.org/lh', 'http://www.example.com/x?y=1', 'http://192.168.1.50/supermon', 'http://pi.local/lh']) {
    assert.equal(P.lastHeardOk(u, nodeHosts), true, u);
  }
  for (const u of ['http://192.168.1.51/', 'http://localhost:8080/', 'http://10.0.0.1/', 'http://[::ffff:192.168.0.1]/', 'http://[::ffff:c0a8:1]:8080/', 'file:///etc/passwd', 'javascript:alert(1)', 'ftp://example.com/', 'https://user:pw@example.com/', 'not a url', '', `https://example.com/${'a'.repeat(2100)}`]) {
    assert.equal(P.lastHeardOk(u, nodeHosts), false, u.slice(0, 40));
  }
});

test('the Last Heard tile may load from the public web but not from the private network', () => {
  const nodeHosts = ['192.168.1.50'];
  for (const u of ['https://cdn.example.net/app.js', 'wss://live.example.org/s', 'data:text/css,a', 'blob:https://x/y', 'http://192.168.1.50/y']) {
    assert.equal(P.allowLastHeardRequest(u, nodeHosts), true, u);
  }
  for (const u of ['http://192.168.1.99/', 'http://127.0.0.1:9999/', 'ws://localhost/x', 'ftp://example.com/', 'file:///x', 'junk']) {
    assert.equal(P.allowLastHeardRequest(u, nodeHosts), false, u);
  }
});

test('each page has its own Last Heard window name', () => {
  assert.equal(P.isLastHeardWindow('talker', 'nt_lh'), true);
  assert.equal(P.isLastHeardWindow('controller', 'asl_dvs_lh'), true);
  assert.equal(P.isLastHeardWindow('controller', 'nt_lh'), false);
  assert.equal(P.isLastHeardWindow('talker', 'asl_dvs_lh'), false);
  assert.equal(P.isLastHeardWindow('recorder', 'nt_lh'), true);
  assert.equal(P.isLastHeardWindow('sysmon', 'nt_lh'), false);
  assert.equal(P.isLastHeardWindow('talker', ''), false);
  assert.equal(P.isLastHeardWindow('constructor', 'nt_lh'), false);
  assert.equal(P.isLastHeardWindow('__proto__', 'nt_lh'), false);
});

test('Node Talker, Pi-Piper and Pibrary are never idle', () => {
  assert.deepEqual([...P.NEVER_IDLE], ['talker', 'piper', 'pibrary']);
  assert.equal(P.neverIdle('talker'), true);
  for (const id of ['controller', 'sysmon', 'nodemon', 'lasthard', '', 'constructor', '__proto__']) assert.equal(P.neverIdle(id), false, id);
});

test('the window page and the stylesheet carry the shared Node Control look, from local files only', () => {
  const ui = path.join(__dirname, '..', 'ui');
  const css = fs.readFileSync(path.join(ui, 'style.css'), 'utf8');
  const html = fs.readFileSync(path.join(ui, 'index.html'), 'utf8');
  for (const line of [
    '@font-face{font-family:"Readex Pro";',
    '--sans:"Readex Pro",Arial,Helvetica,sans-serif;',
    '--mono:ui-monospace,Menlo,Consolas,"DejaVu Sans Mono",monospace;',
    '--fs-xs:.66rem;--fs-sm:.72rem;--fs-base:.8rem;--fs-md:.9rem;--fs-lg:1rem;--fs-logo:1.21rem;',
    '--amber:#ffd040;--amber-dim:#6b4800;',
    'textarea,pre,code{font-family:var(--mono)!important}',
  ]) assert.ok(css.includes(line), line);
  assert.match(html, /font-src 'self'/);
  assert.doesNotMatch(css, /url\((?!fonts\/)/);
  assert.match(html, /<title>Node Controller Desktop<\/title>/);
  assert.match(html, /class="logo">Node Controller Desktop</);
  for (const w of ['400', '700']) {
    const data = fs.readFileSync(path.join(ui, 'fonts', `readex-pro-${w}.woff2`));
    assert.equal(data.subarray(0, 4).toString('latin1'), 'wOF2', w);
    assert.ok(css.includes(`fonts/readex-pro-${w}.woff2`), w);
  }
});

test('the stylesheet lets the hidden attribute win, so a row that should be hidden is', () => {
  const css = fs.readFileSync(path.join(__dirname, '..', 'ui', 'style.css'), 'utf8');
  assert.ok(css.includes('[hidden] { display: none !important; }'));
});

test('running without the sandbox is noticed, so it can be written to the log', () => {
  assert.equal(P.sandboxOff(['--no-sandbox']), true);
  assert.equal(P.sandboxOff(['/app', '--disable-gpu', '-no-sandbox']), true);
  assert.equal(P.sandboxOff(['--disable-gpu']), false);
  assert.equal(P.sandboxOff(['--no-sandboxes']), false);
  assert.equal(P.sandboxOff([]), false);
});

test('a Last Heard name comes from the page link when given, else from the known networks, else the host', () => {
  const split = P.splitLastHeardName('https://tgif.network/activetg.php#nc-name=TGIF');
  assert.deepEqual(split, { url: 'https://tgif.network/activetg.php', name: 'TGIF' });
  assert.deepEqual(P.splitLastHeardName('https://x.example/lh#view=1&nc-name=System%20X'), { url: 'https://x.example/lh#view=1', name: 'System X' });
  assert.deepEqual(P.splitLastHeardName('https://x.example/lh'), { url: 'https://x.example/lh', name: '' });
  assert.deepEqual(P.splitLastHeardName('https://x.example/lh#nc-name=%E0%A4%A'), { url: 'https://x.example/lh', name: '' });
  assert.equal(P.splitLastHeardName('https://x.example/#nc-name=' + 'a'.repeat(30)).name, '');
  assert.equal(P.splitLastHeardName('https://x.example/#nc-name=<b>').name, '');
  assert.equal(P.lastHeardName('https://tgif.network/activetg.php', 'Custom'), 'Custom');
  assert.equal(P.lastHeardName('https://tgif.network/activetg.php', ''), 'TGIF');
  assert.equal(P.lastHeardName('https://www.fcs00.xreflector.net/last_heard', ''), 'FCS');
  assert.equal(P.lastHeardName('https://stats.allstarlink.org/', ''), 'ASL');
  assert.equal(P.lastHeardName('https://lh.example.org/x', ''), 'lh.example.org');
  assert.equal(P.lastHeardName('https://lh.example.org/x', 'bad<name>'), 'lh.example.org');
});

test('a restart picks the AppImage on Linux and the portable exe on Windows, and nothing else', () => {
  const yes = () => true;
  assert.equal(P.relaunchExec({ APPIMAGE: '/home/u/NodeController.AppImage' }, 'linux', true, yes), '/home/u/NodeController.AppImage');
  assert.equal(P.relaunchExec({ APPIMAGE: 'relative.AppImage' }, 'linux', true, yes), '');
  assert.equal(P.relaunchExec({}, 'linux', true, yes), '');
  const exe = 'C:\\Users\\u\\NodeControllerWin-0.14.0.exe';
  assert.equal(P.relaunchExec({ PORTABLE_EXECUTABLE_FILE: exe }, 'win32', true, yes), exe);
  assert.equal(P.relaunchExec({ PORTABLE_EXECUTABLE_FILE: exe }, 'win32', false, yes), '');
  assert.equal(P.relaunchExec({ PORTABLE_EXECUTABLE_FILE: 'x.exe' }, 'win32', true, yes), '');
  assert.equal(P.relaunchExec({ PORTABLE_EXECUTABLE_FILE: 'C:\\a.bat' }, 'win32', true, yes), '');
  assert.equal(P.relaunchExec({ APPIMAGE: '/x.AppImage' }, 'win32', true, yes), '');
  assert.equal(P.relaunchExec({ PORTABLE_EXECUTABLE_FILE: exe }, 'win32', true, () => false), '');
});

test('a link to the same tool opens in place, its files download, and nothing else counts as its own', () => {
  const o = 'http://pi.local:9000';
  assert.equal(P.ownLink('http://pi.local:9000/api/lib/file?type=pdf&id=1', o), 'file');
  assert.equal(P.ownLink('http://pi.local:9000/api/docs/file?name=x.pdf', o), 'file');
  assert.equal(P.ownLink('http://pi.local:9000/suitelog', o), 'page');
  for (const u of ['http://pi.local:9000/', 'http://other.local:9000/api/lib/file?id=1', 'http://pi.local:9001/suitelog', 'https://pi.local:9000/suitelog', 'blob:http://pi.local:9000/x', 'javascript:1', 'file:///etc/passwd', 'x', '']) assert.equal(P.ownLink(u, o), '', u);
  assert.equal(P.ownLink('http://pi.local:9000/suitelog', ''), '');
  assert.equal(P.neverIdle('piper') && P.neverIdle('pibrary'), true);
});

test('only the engine saying it has no prompt box counts as a refused prompt', () => {
  assert.equal(P.promptRefused('Uncaught Error: prompt() is not supported.'), true);
  assert.equal(P.promptRefused('Uncaught (in promise) Error: prompt() is not supported.'), true);
  for (const m of ['prompt() is not supported.', 'x Uncaught Error: prompt() is not supported.', '', undefined, null]) assert.equal(P.promptRefused(m), false);
});

test('a private name with a dot at its end is still private for Last Heard', () => {
  for (const h of ['localhost.', 'nas.lan.', 'pi.local.', '192.168.0.1', 'printer']) {
    assert.equal(P.lastHeardOk(`http://${h}/x`, []), false, h);
    assert.equal(P.allowLastHeardRequest(`http://${h}/x`, []), false, h);
  }
  assert.equal(P.lastHeardOk('https://tgif.network./x', []), true);
  assert.equal(P.lastHeardOk('http://192.168.0.9/x', ['192.168.0.9']), true);
});
