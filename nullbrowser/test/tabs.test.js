const test = require('node:test');
const assert = require('node:assert/strict');
const T = require('../src/tabs');

const ok = (u) => /^https?:/.test(u);

test('a link gives a foreground and a background entry', () => {
  const plan = T.menuPlan({ linkURL: 'https://a.example/x' }, ok);
  assert.deepEqual(plan.map((i) => i.id), ['link-new', 'link-bg']);
  assert.equal(plan[0].host, 'a.example');
});

test('an image gives one entry, a linked image gives all three', () => {
  assert.deepEqual(T.menuPlan({ mediaType: 'image', srcURL: 'https://a.example/p.png' }, ok).map((i) => i.id), ['img-new']);
  assert.deepEqual(T.menuPlan({ linkURL: 'https://b.example/', mediaType: 'image', srcURL: 'https://a.example/p.png' }, ok).map((i) => i.id), ['link-new', 'link-bg', 'img-new']);
});

test('unsafe schemes and data images get no entry', () => {
  assert.deepEqual(T.menuPlan({ linkURL: 'javascript:alert(1)' }, ok), []);
  assert.deepEqual(T.menuPlan({ linkURL: 'file:///etc/passwd' }, ok), []);
  assert.deepEqual(T.menuPlan({ mediaType: 'image', srcURL: 'data:image/png;base64,AAAA' }, ok), []);
  assert.deepEqual(T.menuPlan({ mediaType: 'image', srcURL: 'blob:https://a.example/1' }, ok), []);
  assert.deepEqual(T.menuPlan({ mediaType: 'video', srcURL: 'https://a.example/v.mp4' }, ok), []);
  assert.deepEqual(T.menuPlan(null, ok), []);
  assert.deepEqual(T.menuPlan({ linkURL: 'https://a.example/' + 'x'.repeat(5000) }, ok), []);
});

test('block-listed hosts get no entry', () => {
  const blocked = (h) => h === 'ads.example';
  assert.deepEqual(T.menuPlan({ linkURL: 'https://ads.example/' }, ok, blocked), []);
  assert.deepEqual(T.menuPlan({ mediaType: 'image', srcURL: 'https://ads.example/p.png' }, ok, blocked), []);
  assert.equal(T.menuPlan({ linkURL: 'https://fine.example/' }, ok, blocked).length, 2);
});

test('labels show the host and are cut short', () => {
  assert.match(T.menuLabel({ id: 'link-new', host: 'a.example' }), /new tab \(a\.example\)/);
  assert.match(T.menuLabel({ id: 'link-bg', host: 'a.example' }), /background/);
  assert.match(T.menuLabel({ id: 'img-new', host: 'a.example' }), /image/);
  assert.equal(T.tabLabel({ title: '', url: '' }), 'New tab');
  assert.equal(T.tabLabel({ title: '', url: 'https://a.example/' }), 'a.example');
  assert.equal(T.tabLabel({ title: 'x'.repeat(60), url: '' }).length, 22);
  assert.equal(T.tabLabel({ kind: 'image', url: 'https://a.example/p.png', title: 'p.png' }), 'Image: a.example');
});

test('the tab limit is 8', () => {
  assert.equal(T.canOpen(7), true);
  assert.equal(T.canOpen(8), false);
});

test('closing picks the left neighbour, or the first', () => {
  assert.equal(T.afterClose(3, 2), 1);
  assert.equal(T.afterClose(3, 0), 0);
  assert.equal(T.afterClose(1, 0), -1);
});

test('a site another tab holds is not cleared', () => {
  const tabs = [{ id: 1, url: 'https://www.a.example/1' }, { id: 2, url: 'https://a.example/2' }, { id: 3, url: '' }];
  assert.equal(T.othersHoldSite(tabs, 1, 'a.example'), true);
  assert.equal(T.othersHoldSite([tabs[0], tabs[2]], 1, 'a.example'), false);
  assert.equal(T.othersHoldSite(tabs, 1, 'b.example'), false);
  assert.equal(T.othersHoldSite(tabs, 1, ''), false);
});

test('every tab view is made in one place with the locked-down preferences', () => {
  const fs = require('node:fs');
  const path = require('node:path');
  const src = fs.readFileSync(path.join(__dirname, '..', 'src', 'main.js'), 'utf8');
  assert.equal(src.split('new WebContentsView(').length - 1, 1, 'one place makes page views');
  const at = src.indexOf('new WebContentsView(');
  const prefs = src.slice(at, at + 520);
  for (const want of ['session: st.ses', 'sandbox: true', 'contextIsolation: true', 'nodeIntegration: false', 'webviewTag: false', 'safeDialogs: true']) assert.ok(prefs.includes(want), want);
});

test('the menu never offers a copy entry', () => {
  for (const id of ['link-new', 'link-bg', 'img-new']) assert.doesNotMatch(T.menuLabel({ id, host: 'a.example' }), /copy|save|download/i);
});
