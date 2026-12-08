const test = require('node:test');
const assert = require('node:assert/strict');
const OF = require('../src/offer');

test('a nullreader: link carries an absolute path, plain or percent-encoded, or a file: address', () => {
  assert.equal(OF.pathFromScheme('nullreader:/home/jim/My%20Book.epub'), '/home/jim/My Book.epub');
  assert.equal(OF.pathFromScheme('nullreader:///home/jim/b.epub'), '/home/jim/b.epub');
  assert.equal(OF.pathFromScheme(OF.schemeLink('/home/jim/a b/ü.txt')), '/home/jim/a b/ü.txt');
  assert.equal(OF.pathFromScheme(OF.schemeLink('C:\\Users\\jim\\book.epub')), 'C:\\Users\\jim\\book.epub');
  assert.equal(OF.pathFromScheme('nullreader:file:///home/jim/b%20c.pdf'), '/home/jim/b c.pdf');
  assert.equal(OF.pathFromScheme('nullreader:file:///C:/Users/jim/b.pdf'), 'C:/Users/jim/b.pdf');
  assert.equal(OF.pathFromScheme('NULLREADER:/x/y.txt'), '/x/y.txt');
});

test('anything that is not a plain absolute path is refused', () => {
  for (const bad of ['', 'nullreader:', 'nullreader:relative/x.txt', 'nullreader:%00/x', 'nullreader:/a%0Ab', 'nullreader:%E0%A4%A', 'nullreader://server/share/b.epub', 'nullreader:\\\\server\\share\\b.epub', 'nullreader:file://server/share/b.epub', 'http://x/y', '/home/jim/x.txt', 'nullreader:' + '/a'.repeat(3000)]) assert.equal(OF.pathFromScheme(bad), '', bad);
  assert.equal(OF.isSchemeArg('nullreader:/x'), true);
  assert.equal(OF.isSchemeArg('/x/nullreader:'), false);
});

test('only an existing file is offered, first match wins, and other arguments are ignored', () => {
  const real = new Set(['/home/jim/b.epub', '/home/jim/c.epub']);
  const isFile = (f) => real.has(f);
  assert.equal(OF.offerFromArgv(['--x', '/plain/a.epub', 'nullreader:/nope', 'nullreader:/home/jim/b.epub', 'nullreader:/home/jim/c.epub'], isFile), '/home/jim/b.epub');
  assert.equal(OF.offerFromArgv(['nullreader:/nope'], isFile), '');
  assert.equal(OF.offerFromArgv([], isFile), '');
});
