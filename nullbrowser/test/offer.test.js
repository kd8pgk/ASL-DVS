const test = require('node:test');
const assert = require('node:assert/strict');
const O = require('../src/offer');

test('PDF, audio and video are told apart by the type the server states', () => {
  assert.equal(O.kindOfMime('application/pdf'), 'pdf');
  assert.equal(O.kindOfMime('Audio/MPEG; charset=x'), 'audio');
  assert.equal(O.kindOfMime('video/mp4'), 'video');
  assert.equal(O.kindOfMime('application/zip'), null);
  assert.equal(O.kindOfMime(''), null);
});

test('a file name is made safe and short, and the question names the file and the host', () => {
  assert.equal(O.safeName('../../etc/passwd'), '_.._etc_passwd');
  assert.equal(O.safeName(''), 'file');
  assert.equal(O.safeName('a<b>.pdf'), 'a_b_.pdf');
  assert.equal(O.question('talk.mp3', 'ex.com'), 'Send talk.mp3 from ex.com to Null Downloader? It opens and asks before it downloads anything.');
  assert.ok(O.question('x'.repeat(200), 'ex.com').length < 200);
});
