const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const AR = require('../src/archive');
const SI = require('../src/sites');

const json = fs.readFileSync(path.join(__dirname, 'fixtures', 'archive-item.json'), 'utf8');

test('links: an Internet Archive item page is recognised, other archive.org pages and hosts are not', () => {
  const m = SI.match('https://archive.org/details/examplebook');
  assert.equal(m.site, 'archive');
  assert.equal(m.id, 'examplebook');
  assert.equal(m.lookup, 'https://archive.org/metadata/examplebook');
  assert.equal(SI.match('https://www.archive.org/details/examplebook/').id, 'examplebook');
  for (const u of [
    'https://archive.org/download/examplebook/examplebook.pdf',
    'https://archive.org/details/',
    'https://archive.org/details/a/b',
    'https://archive.org/search?query=x',
    'https://archive.org/details/-bad',
    'http://archive.org/details/examplebook',
    'https://archive.example/details/examplebook',
  ]) assert.equal(AR.match(u), null, u);
});

test('an item lists its original files with the derivatives and metadata left out', () => {
  const r = AR.parse(json, 'examplebook');
  assert.equal(r.error, undefined);
  assert.equal(r.page.total, 2);
  assert.deepEqual(r.page.files.map((f) => f.name), ['Example Book (1907).pdf', 'page 1 #2.jpg']);
  assert.equal(r.page.files[0].href, 'https://archive.org/download/examplebook/Example%20Book%20(1907).pdf');
  assert.equal(r.page.files[0].ext, 'pdf');
  assert.equal(r.page.files[0].host, 'archive.org');
  assert.equal(r.page.files[0].note, 'Text PDF · 1024 KB');
  assert.equal(r.page.files[1].href, 'https://archive.org/download/examplebook/scans/page%201%20%232.jpg');
  assert.match(r.reason, /^Internet Archive Example Book \(1907\): 2 original files; licence: https:\/\/creativecommons\.org\/publicdomain\/mark\/1\.0\/$/);
});

test('an answer with no item, or with no original files, is refused', () => {
  assert.equal(AR.parse('not json', 'x').error, 'Internet Archive did not answer with an item record');
  assert.equal(AR.parse('{}', 'x').error, 'Internet Archive has no item with that identifier');
  const none = JSON.parse(json);
  none.files = none.files.filter((f) => f.source !== 'original');
  assert.equal(AR.parse(JSON.stringify(none), 'x').error, 'this Internet Archive item has no original files');
});

test('an item with no stated licence says so', () => {
  const data = JSON.parse(json);
  delete data.metadata.licenseurl;
  assert.match(AR.parse(JSON.stringify(data), 'examplebook').reason, /licence: not stated$/);
});

test('the title is shown as plain text', () => {
  assert.match(AR.parse(json, 'examplebook').reason, /^Internet Archive Example Book \(1907\):/);
});
