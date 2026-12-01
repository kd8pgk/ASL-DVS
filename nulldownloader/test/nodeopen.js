const http = require('node:http');
const { EventEmitter } = require('node:events');

function nodeOpen({ url, headers }) {
  const ee = new EventEmitter();
  let req = null;
  let follow = null;
  let dead = false;
  const go = (u) => {
    req = http.request(u, { headers, agent: false }, (res) => {
      if (dead) return res.resume();
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
        res.resume();
        const loc = res.headers.location;
        follow = () => go(new URL(loc, u).href);
        ee.emit('redirect', res.statusCode, 'GET', loc);
        return;
      }
      ee.emit('response', res);
    });
    req.on('error', (e) => {
      if (!dead) ee.emit('error', e);
    });
    req.end();
  };
  ee.followRedirect = () => follow && follow();
  ee.abort = () => {
    dead = true;
    if (req) req.destroy();
  };
  ee.end = () => go(url);
  return ee;
}

function listen(server) {
  return new Promise((r) => server.listen(0, '127.0.0.1', () => r(`http://127.0.0.1:${server.address().port}`)));
}

module.exports = { nodeOpen, listen };
