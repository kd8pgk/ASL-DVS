const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const R = require('../ui/reflow');

const root = path.join(__dirname, '..');
const vendor = path.join(root, 'ui', 'vendor', 'pdfjs');
const items = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'sample-items.json'), 'utf8'));

test('Reflow joins printed lines into paragraphs and drops running heads and page numbers', () => {
  const blocks = R.reflow(items);
  assert.deepEqual(blocks.map((b) => b.t), ['h', 'p', 'p', 'p', 'h', 'p', 'p', 'p']);
  assert.equal(blocks[0].text, 'Chapter One');
  assert.equal(blocks[0].level, 1);
  assert.match(blocks[1].text, /^This is paragraph 1 .* the way a printed page breaks .* ending here number 1\.$/);
  assert.equal(blocks[3].text, 'A word broken over two lines is hyphenated in print.');
  assert.equal(blocks.some((b) => /running head/.test(b.text)), false);
  assert.equal(blocks.some((b) => /^\d+$/.test(b.text)), false);
  assert.ok(blocks.every((b, i) => i === 0 || b.at >= blocks[i - 1].at));
  assert.equal(Math.floor(blocks[4].at / R.UNIT), 1, 'Chapter Two is on the second page');
  assert.equal(Math.floor(blocks[7].at / R.UNIT), 2);
});

test('a paragraph that runs over a page break is joined; one that ends is not', () => {
  const page = (lines, extra = []) => ({ height: 800, items: [...lines.map((t, k) => ({ str: t, x: 72, y: 700 - k * 14, h: 11, w: t.length * 5.5 })), ...extra] });
  const full = 'a line of text that fills the measure of the printed page quite well';
  const blocks = R.reflow([page([full, full, 'and it goes on to the next']), page(['page without stopping here.', full, 'Short end.'])]);
  assert.equal(blocks.length, 2);
  assert.match(blocks[0].text, /goes on to the next page without stopping here\.$/);
  assert.equal(Math.floor(blocks[1].at / R.UNIT), 1);
  const two = R.reflow([page([full, 'It ended.']), page([full, 'Again.'])]);
  assert.equal(two.length, 2);
});

test('lines are built from pieces in reading order, with spaces only where there is a gap', () => {
  const lines = R.linesOf([
    { str: 'world', x: 140, y: 500, h: 10, w: 25 },
    { str: 'Hello', x: 100, y: 500.4, h: 10, w: 25 },
    { str: 'Next', x: 100, y: 480, h: 10, w: 20 },
    { str: 'line', x: 120, y: 480, h: 10, w: 20 },
  ]);
  assert.deepEqual(lines.map((l) => l.text), ['Hello world', 'Nextline']);
  assert.equal(R.isPageNumber('12'), true);
  assert.equal(R.isPageNumber('xiv'), true);
  assert.equal(R.isPageNumber('Page 3 of 10'), true);
  assert.equal(R.isPageNumber('12 apples'), false);
});

test('the bundled pdf.js is exactly the published 6.5.438 files and nothing else', () => {
  const m = JSON.parse(fs.readFileSync(path.join(vendor, 'MANIFEST.json'), 'utf8'));
  assert.equal(m.package, 'pdfjs-dist');
  const seen = [];
  const walk = (d) => {
    for (const n of fs.readdirSync(d)) {
      const p = path.join(d, n);
      if (fs.statSync(p).isDirectory()) walk(p);
      else if (n !== 'MANIFEST.json') seen.push(path.relative(vendor, p).split(path.sep).join('/'));
    }
  };
  walk(vendor);
  assert.deepEqual(seen.sort(), Object.keys(m.files).sort());
  for (const [f, sum] of Object.entries(m.files)) assert.equal(crypto.createHash('sha256').update(fs.readFileSync(path.join(vendor, f))).digest('hex'), sum, f);
  assert.ok(m.files['pdf.min.mjs'] && m.files['pdf.worker.min.mjs'] && m.files.LICENSE);
  assert.equal(seen.some((f) => /quickjs|sandbox|\.js$/.test(f)), false, 'no PDF script runner and no plain .js files');
});

test('the page loads pdf.js with no eval, no XFA and its files handed over by the app', () => {
  const app = fs.readFileSync(path.join(root, 'ui', 'app.js'), 'utf8');
  for (const s of ['isEvalSupported: false', 'enableXfa: false', 'BinaryDataFactory: AppData', 'useWorkerFetch: false', "import('./vendor/pdfjs/pdf.min.mjs')"]) assert.ok(app.includes(s), s);
  assert.equal(/renderInteractiveForms|enableScripting|annotationMode|AnnotationLayer/.test(app), false, 'no forms, links or scripts from the PDF');
  const main = fs.readFileSync(path.join(root, 'src', 'main.js'), 'utf8');
  assert.match(main, /const ASSET_DIRS = \{ standardFontDataUrl: 'standard_fonts', cMapUrl: 'cmaps', wasmUrl: 'wasm' \};/);
  assert.match(main, /\/\^\[A-Za-z0-9\]\[A-Za-z0-9\._-\]\{0,80\}\$\//);
  const html = fs.readFileSync(path.join(root, 'ui', 'index.html'), 'utf8');
  assert.match(html, /default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:"/);
  assert.equal(/connect-src|unsafe-eval|worker-src \*/.test(html), false);
});
