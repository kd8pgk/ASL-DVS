const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const Q = require('../src/quarantine');

function pdf() {
  return Buffer.from('%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n3 0 obj << /Type /Page /Parent 2 0 R >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n', 'latin1');
}

function elf() {
  return Buffer.concat([Buffer.from([0x7f, 0x45, 0x4c, 0x46, 2, 1, 1, 0]), Buffer.alloc(200)]);
}

function pe() {
  const b = Buffer.alloc(512);
  b.write('MZ', 0, 'latin1');
  b.writeUInt32LE(0x80, 0x3c);
  b.write('PE\0\0', 0x80, 'latin1');
  return b;
}

test('a real PDF is clean', () => {
  const r = Q.checkBuffer('report.pdf', 'application/pdf', pdf(), true);
  assert.equal(r.verdict, 'clean');
  assert.equal(r.label, 'PDF');
});

test('a program dressed as a PDF is held', () => {
  const r = Q.checkBuffer('report.pdf', '', elf(), true);
  assert.equal(r.verdict, 'held');
  assert.match(r.reason, /named like a PDF but it is a Linux program/);
  assert.equal(Q.checkBuffer('song.mp3', '', pe(), true).verdict, 'held');
});

test('a program named as one is a program: allowed, but asks twice', () => {
  assert.equal(Q.checkBuffer('tool.AppImage', '', elf(), true).verdict, 'program');
  assert.equal(Q.checkBuffer('setup.exe', '', pe(), true).verdict, 'program');
  const sh = Q.checkBuffer('install.sh', 'text/x-sh', Buffer.from('#!/bin/sh\necho hi\n'), true);
  assert.equal(sh.verdict, 'program');
  assert.match(sh.reason, /a script/);
  assert.equal(Q.checkBuffer('app.desktop', '', Buffer.from('[Desktop Entry]\nExec=x\n'), true).verdict, 'program');
});

test('a file whose first bytes do not match its name is held', () => {
  const r = Q.checkBuffer('photo.png', '', Buffer.from('<html><script>alert(1)</script></html>'.padEnd(64)), true);
  assert.equal(r.verdict, 'held');
  assert.match(r.reason, /first bytes are not/);
  const swap = Q.checkBuffer('photo.png', '', pdf(), true);
  assert.match(swap.reason, /first bytes are a PDF/);
});

test('a PDF that runs code is held', () => {
  const bad = Buffer.from(pdf().toString('latin1').replace('/Type /Catalog', '/Type /Catalog /OpenAction << /S /JavaScript /JS (app.alert(1)) >>'), 'latin1');
  const r = Q.checkBuffer('a.pdf', '', bad, true);
  assert.equal(r.verdict, 'held');
  assert.match(r.reason, /runs code/);
});

test('the EICAR test string is held under any name', () => {
  const eicar = Buffer.from('X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*', 'latin1');
  assert.equal(Q.checkBuffer('notes.txt', '', eicar, true).verdict, 'held');
  assert.match(Q.checkBuffer('notes.txt', '', eicar, true).reason, /EICAR/);
});

test('any other file is allowed and labelled from its first bytes', () => {
  const zip = Buffer.concat([Buffer.from([0x50, 0x4b, 0x03, 0x04]), Buffer.alloc(100)]);
  assert.deepEqual(Q.checkBuffer('a.zip', '', zip, true), { verdict: 'clean', label: 'ZIP', reason: '' });
  assert.equal(Q.checkBuffer('readme', '', Buffer.from('hello there, plain text'), true).label, 'text');
  assert.equal(Q.checkBuffer('blob', '', Buffer.from([1, 0, 2, 0, 3, 0, 4, 0, 5, 0, 6, 0, 7]), true).label, 'other');
  assert.equal(Q.checkBuffer('x', '', Buffer.alloc(0), true).verdict, 'held');
});

test('a file too big for a full check is still checked at its start', () => {
  const r = Q.checkBuffer('a.pdf', '', pdf().subarray(0, 40), false);
  assert.equal(r.verdict, 'clean');
  assert.match(r.reason, /only its start/);
  assert.equal(Q.checkBuffer('a.pdf', '', elf(), false).verdict, 'held');
});

test('file names cannot climb out, hide characters or start with a dot', () => {
  assert.equal(Q.safeFileName('../../etc/passwd'), 'passwd');
  assert.equal(Q.safeFileName('..\\..\\win.ini'), 'win.ini');
  assert.equal(Q.safeFileName('.bashrc'), 'bashrc');
  assert.equal(Q.safeFileName('evil‮gnp.exe'), 'evilgnp.exe');
  assert.equal(Q.safeFileName('a:b*c?.txt'), 'a_b_c_.txt');
  assert.equal(Q.safeFileName(''), 'download');
  assert.equal(Q.safeFileName('..'), 'download');
  const long = Q.safeFileName(`${'x'.repeat(300)}.tar.gz`);
  assert.equal(long.length, 140);
  assert.ok(long.endsWith('.gz'));
});

test('names come from Content-Disposition, then the link', () => {
  assert.equal(Q.dispositionName('attachment; filename="a b.pdf"'), 'a b.pdf');
  assert.equal(Q.dispositionName("attachment; filename*=UTF-8''%E2%82%AC%20rates.pdf"), '€ rates.pdf');
  assert.equal(Q.dispositionName('attachment; filename=plain.zip; size=3'), 'plain.zip');
  assert.equal(Q.dispositionName('inline'), '');
  assert.equal(Q.nameFromUrl('https://ex.com/dir/My%20File.iso?x=1'), 'My File.iso');
  assert.equal(Q.nameFromUrl('https://ex.com/'), 'ex.com');
});

test('checkFile and hashFile read from disk', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dd-q-'));
  const f = path.join(dir, '1.bin');
  fs.writeFileSync(f, pdf());
  const r = await Q.checkFile(f, 'x.pdf', '');
  assert.equal(r.verdict, 'clean');
  assert.equal(r.size, pdf().length);
  assert.equal(await Q.hashFile(f), Q.sha256(pdf()));
  fs.rmSync(dir, { recursive: true, force: true });
});

test('books: EPUB and Kindle are named for what they are; a program dressed as a book is held', () => {
  const epub = Buffer.concat([Buffer.from([0x50, 0x4b, 0x03, 0x04]), Buffer.alloc(26), Buffer.from('mimetypeapplication/epub+zip'), Buffer.alloc(200)]);
  assert.deepEqual(Q.checkBuffer('Austen - Pride.epub', 'application/epub+zip', epub, true), { verdict: 'clean', label: 'EPUB', reason: '' });
  const kindle = Buffer.concat([Buffer.alloc(60), Buffer.from('BOOKMOBI'), Buffer.alloc(200)]);
  assert.equal(Q.checkBuffer('Pride.azw3', '', kindle, true).label, 'Kindle');
  const zip = Buffer.concat([Buffer.from([0x50, 0x4b, 0x03, 0x04]), Buffer.alloc(200)]);
  assert.equal(Q.checkBuffer('a.zip', '', zip, true).label, 'ZIP');
  const r = Q.checkBuffer('Pride.epub', '', elf(), true);
  assert.equal(r.verdict, 'held');
  assert.match(r.reason, /named as a \.epub file but it is a Linux program/);
  assert.equal(Q.checkBuffer('chapter.mp3', '', pe(), true).verdict, 'held');
  assert.equal(Q.checkBuffer('tool', '', elf(), true).verdict, 'program', 'a program with no book or media name still only needs a second click');
});
