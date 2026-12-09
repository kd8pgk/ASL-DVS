const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const P = require('../src/policy');

const root = path.join(__dirname, '..');

test('debugging and certificate switches are refused', () => {
  assert.deepEqual(P.unsafeSwitches(['--remote-debugging-port=9222', '--inspect', 'book.txt', '--user-data-dir=/x']), ['remote-debugging-port', 'inspect', 'user-data-dir']);
  assert.deepEqual(P.unsafeSwitches(['book.txt', '--no-sandbox']), []);
});

test('the file chooser runs inside the app, so its recent-files list stays in the RAM folder', () => {
  assert.ok(P.READER_SWITCHES.includes('xdg-portal-required-version=999'));
});

test('Chromium never asks the desktop keyring for a password', () => {
  assert.ok(P.SWITCHES.includes('password-store=basic'));
});

test('only local files load; every network address is cancelled', () => {
  assert.equal(P.localOnly('file:///app/ui/index.html'), true);
  for (const u of ['https://example.com/', 'http://127.0.0.1/', 'ws://x/', 'data:text/html,x', 'blob:x', 'nonsense']) assert.equal(P.localOnly(u), false, u);
});

test('the window is locked down', () => {
  const main = fs.readFileSync(path.join(root, 'src', 'main.js'), 'utf8');
  for (const s of ['sandbox: true', 'contextIsolation: true', 'nodeIntegration: false', 'devTools: false', 'webviewTag: false', "setWindowOpenHandler(() => ({ action: 'deny' }))", 'cb(false)', 'disableHardwareAcceleration()']) assert.ok(main.includes(s), s);
  assert.equal(/\bnet\b\s*[,}]|require\('node:(http|https|net|dgram)'\)/.test(main), false, 'no network module');
  for (const f of fs.readdirSync(path.join(root, 'src'))) {
    const t = fs.readFileSync(path.join(root, 'src', f), 'utf8');
    const netty = /require\('node:(http|https|net|dgram|tls)'\)|\bnet\.request\b|\bfetch\(/.test(t);
    assert.equal(netty, f === 'pibrary.js', `${f}: only the Pibrary client may talk to the network`);
  }
  const pkg = JSON.parse(fs.readFileSync(path.join(root, 'package.json'), 'utf8'));
  assert.equal(pkg.dependencies, undefined);
  assert.deepEqual(Object.keys(pkg.devDependencies).sort(), ['@electron/fuses', 'electron', 'electron-builder']);
  assert.match(pkg.devDependencies.electron, /^44\./);
});

test('the page has a strict content policy and the shared look with Readex Pro Light', () => {
  const html = fs.readFileSync(path.join(root, 'ui', 'index.html'), 'utf8');
  assert.match(html, /default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'/);
  const css = fs.readFileSync(path.join(root, 'ui', 'style.css'), 'utf8');
  assert.match(css, /font-weight:300;font-display:swap;src:url\(fonts\/readex-pro-300\.woff2\)/);
  assert.match(css, /--read-weight:300;/);
  for (const f of ['readex-pro-300.woff2', 'readex-pro-300-ext.woff2', 'readex-pro-400.woff2', 'readex-pro-700.woff2', 'OFL.txt']) assert.ok(fs.existsSync(path.join(root, 'ui', 'fonts', f)), f);
  assert.deepEqual(fs.readFileSync(path.join(root, 'ui', 'fonts', 'readex-pro-400.woff2')), fs.readFileSync(path.join(root, '..', 'desktop', 'ui', 'fonts', 'readex-pro-400.woff2')));
});
