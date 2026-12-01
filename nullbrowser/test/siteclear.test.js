const test = require('node:test');
const assert = require('node:assert');
const SC = require('../src/siteclear');

test('origins are noted per site, capped, and taken once', () => {
  const o = SC.createSiteOrigins();
  o.note('https://www.example.com/a');
  o.note('https://auth.example.com/login');
  o.note('http://cdn.example.com:8080/x');
  o.note('https://other.org/');
  o.note('data:text/html,hi');
  o.note('not a url');
  assert.deepEqual(o.peek('example.com').sort(), ['http://cdn.example.com:8080', 'https://auth.example.com', 'https://www.example.com']);
  assert.equal(o.peek('example.com').length, 3, 'peek keeps them');
  assert.equal(o.take('example.com').length, 3);
  assert.deepEqual(o.take('example.com'), [], 'take forgets them');
  assert.deepEqual(o.peek('other.org'), ['https://other.org']);
  for (let i = 0; i < SC.MAX_ORIGINS_PER_SITE + 50; i += 1) o.note(`https://h${i}.big.com/`);
  assert.equal(o.peek('big.com').length, SC.MAX_ORIGINS_PER_SITE);
  o.clear();
  assert.equal(o.size(), 0);
});

test('a site clear covers the bare site, www, both schemes and noted subdomains only', () => {
  const list = SC.siteOrigins('example.com', ['https://auth.example.com', 'https://evil.org'], 'https://shop.example.com');
  assert.ok(list.includes('https://example.com'));
  assert.ok(list.includes('http://example.com'));
  assert.ok(list.includes('https://www.example.com'));
  assert.ok(list.includes('http://www.example.com'));
  assert.ok(list.includes('https://auth.example.com'));
  assert.ok(list.includes('https://shop.example.com'));
  assert.ok(!list.includes('https://evil.org'), 'an origin of another site is never cleared');
  assert.deepEqual(SC.siteOrigins('', []), []);
  const ip = SC.siteOrigins('127.0.0.1', [], 'http://127.0.0.1:8080');
  assert.ok(ip.includes('http://127.0.0.1:8080'));
  assert.ok(!ip.some((o) => o.includes('www.')), 'no www for an address');
  assert.ok(SC.siteOrigins('example.co.uk', ['https://a.example.co.uk']).includes('https://a.example.co.uk'));
});

test('cookies are matched to a site by their domain', () => {
  assert.equal(SC.cookieMatchesSite({ domain: '.example.com' }, 'example.com'), true);
  assert.equal(SC.cookieMatchesSite({ domain: 'auth.example.com' }, 'example.com'), true);
  assert.equal(SC.cookieMatchesSite({ domain: 'example.com.evil.org' }, 'example.com'), false);
  assert.equal(SC.cookieMatchesSite({ domain: '' }, 'example.com'), false);
  assert.equal(SC.cookieMatchesSite(null, 'example.com'), false);
  assert.equal(SC.cookieUrl({ domain: '.example.com', secure: true, path: '/a' }), 'https://example.com/a');
  assert.equal(SC.cookieUrl({ domain: 'auth.example.com', secure: false }), 'http://auth.example.com/');
});

test('a frame is cross-site only against its own top page, and not on an allowed site', () => {
  assert.equal(SC.crossSiteFrame('https://ads.net/f', 'https://www.example.com/'), true);
  assert.equal(SC.crossSiteFrame('https://auth.example.com/f', 'https://www.example.com/'), false);
  assert.equal(SC.crossSiteFrame('https://ads.net/f', 'https://www.example.com/', new Set(['example.com'])), false);
  assert.equal(SC.crossSiteFrame('', 'https://www.example.com/'), false);
  assert.equal(SC.crossSiteFrame('https://a.example.com/', 'https://a.example.com/'), false);
});
