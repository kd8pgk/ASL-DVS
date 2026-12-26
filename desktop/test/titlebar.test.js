const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { PAGES } = require('../src/node');
const L = require('../src/layout');
const T = require('../src/titlebar');

function fakePage() {
  const log = [];
  const on = new Set();
  let n = 0;
  let hold = null;
  return {
    log,
    on,
    dead: false,
    fail: false,
    pause() {
      let go;
      hold = new Promise((r) => { go = r; });
      return () => {
        hold = null;
        go();
      };
    },
    isDestroyed() {
      return this.dead;
    },
    async insertCSS(css, opt) {
      if (this.fail) throw new Error('gone');
      n += 1;
      const k = `k${n}`;
      log.push(['in', css, opt.cssOrigin]);
      if (hold) await hold;
      on.add(k);
      return k;
    },
    async removeInsertedCSS(k) {
      log.push(['out', k]);
      on.delete(k);
    },
  };
}

test('every page that can go in a slot has a title bar rule, and no other page has', () => {
  const slotted = PAGES.filter((p) => !p.single).map((p) => p.id).sort();
  assert.deepEqual(Object.keys(T.BARS).sort(), slotted);
  for (const p of PAGES) assert.equal(Boolean(T.barCss(p.id)), !p.single, p.id);
  for (const id of ['lasthard', '', 'constructor', '__proto__', undefined]) assert.equal(T.barCss(id), '', String(id));
});

test('the rule hides the bar and only moves the notes that sit over it', () => {
  for (const id of Object.keys(T.BARS)) {
    const css = T.barCss(id);
    assert.ok(css.startsWith(`${T.BARS[id]} { display: none !important; }`), id);
    assert.doesNotMatch(css, /url\(|@import|expression|</, id);
  }
  assert.match(T.BARS.talker, /#login-open:not\(\.hidden\)/);
  assert.match(T.BARS.lastheard, /#pause\[aria-pressed="true"\]/);
  assert.match(T.BARS.wifimon, /#h-stale:not\(\[hidden\]\)/);
});

test('the tools in this repository still have the title bar each rule names', () => {
  const root = path.join(__dirname, '..', '..');
  const names = fs.readdirSync(root);
  const tool = { controller: ['nodecontrol_v', 'nodecontrol_pi02w_v'], sysmon: ['sysmon_v', 'sysmon_pi02w_v'], nodemon: ['nodemon_v'], talker: ['nodetalker_v'], lastheard: ['lastheard_v'], recorder: ['noderecorder_v'], wifimon: ['wifimon_v'] };
  for (const [id, heads] of Object.entries(tool)) {
    for (const head of heads) {
      const file = names.find((f) => f.startsWith(head) && f.endsWith('.py'));
      assert.ok(file, head);
      const text = fs.readFileSync(path.join(root, file), 'utf8');
      assert.equal((text.match(/<header>/g) || []).length, 1, file);
      for (const m of T.BARS[id].matchAll(/#([a-z-]+)/g)) assert.ok(text.includes(`id="${m[1]}"`), `${file} #${m[1]}`);
    }
  }
});

test('a page in a slot loses its bar, a page shown alone keeps it', () => {
  let s = L.emptyState();
  for (const p of ['controller', 'talker', 'sysmon', 'nodemon']) s = L.addTab(s, 'a', p);
  s = L.showAlone(s, 'a:nodemon');
  assert.equal(L.barHidden(s, 'a:nodemon'), false);
  s = L.putInSlot(s, 'a:controller', 'left');
  assert.equal(L.barHidden(s, 'a:controller'), true, 'also when it is the only page in the slots');
  s = L.putInSlot(L.putInSlot(s, 'a:talker', 'left'), 'a:sysmon', 'lower');
  for (const k of ['a:controller', 'a:talker', 'a:sysmon']) assert.equal(L.barHidden(s, k), true, k);
  assert.equal(L.barHidden(s, 'a:nodemon'), false);
  s = L.showAlone(s, 'a:talker');
  assert.equal(L.barHidden(s, 'a:talker'), false);
  assert.equal(L.barHidden(s, 'a:sysmon'), true, 'a slot page that is not on screen is ready for its slot');
  s = L.setView(s, 'slots');
  assert.equal(L.barHidden(s, 'a:talker'), true);
  s = L.unslot(s, 'a:talker');
  assert.equal(L.barHidden(s, 'a:talker'), false);
  assert.equal(L.barHidden(s, 'a:nothing'), false);
});

test('nothing is added before the page is there, and it is added again after a reload', async () => {
  const wc = fakePage();
  const bar = T.createBar(wc, 'x');
  await bar.set(true);
  assert.equal(wc.log.length, 0);
  await bar.loaded();
  assert.deepEqual(wc.log, [['in', 'x', 'user']]);
  await bar.set(true);
  assert.equal(wc.log.length, 1, 'asking again adds nothing');
  await bar.loaded();
  assert.equal(wc.log.length, 2, 'a reload drops the style, so it is added again');
  await bar.set(false);
  assert.deepEqual(wc.log.at(-1), ['out', 'k2']);
  await bar.set(false);
  assert.equal(wc.log.length, 3);
});

test('a change while the page is still answering ends up right', async () => {
  const wc = fakePage();
  const bar = T.createBar(wc, 'x');
  const go = wc.pause();
  bar.set(true);
  const first = bar.loaded();
  bar.set(false);
  go();
  await first;
  assert.equal(wc.on.size, 0, 'added, then taken off again');
  bar.set(true);
  await new Promise((r) => setImmediate(r));
  assert.equal(wc.on.size, 1);
});

test('an answer that never comes, a closed page and a page without a rule do no harm', async () => {
  const wc = fakePage();
  const bar = T.createBar(wc, 'x');
  wc.pause();
  bar.set(true);
  bar.loaded();
  bar.loaded();
  assert.equal(wc.log.length, 2, 'a new page starts over even when the old one never answered');
  const gone = fakePage();
  gone.fail = true;
  const b2 = T.createBar(gone, 'x');
  b2.set(true);
  await b2.loaded();
  gone.fail = false;
  await b2.set(true);
  assert.equal(gone.on.size, 1, 'it is tried again the next time');
  gone.dead = true;
  await b2.set(false);
  assert.equal(gone.on.size, 1);
  const none = fakePage();
  const b3 = T.createBar(none, '');
  b3.set(true);
  await b3.loaded();
  assert.equal(none.log.length, 0);
});
