const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const { makePdf, bookPdf } = require('../../nullreader/test/pdfmaker');

const assets = path.join(__dirname, '..', 'app', 'src', 'main', 'assets');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.wasm': 'application/wasm' };

function route(p) {
  if (!/^\/[A-Za-z0-9._/-]{1,120}$/.test(p) || p.includes('..')) return null;
  const fixed = { '/engine.html': 'engine/engine.html', '/engine.js': 'engine/engine.js', '/reflow.js': 'engine/reflow.js' };
  if (fixed[p]) return fixed[p];
  if (p.startsWith('/pdfjs/')) return `pdfjs/${p.slice(7)}`;
  if (p.startsWith('/cmaps/')) return `pdfjs/cmaps/${p.slice(7)}`;
  if (p.startsWith('/standard_fonts/')) return `pdfjs/standard_fonts/${p.slice(16)}`;
  if (p.startsWith('/wasm/')) return `pdfjs/wasm/${p.slice(6)}`;
  return null;
}

function serve(pdf) {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const p = new URL(req.url, 'http://x').pathname;
      if (p === '/doc.pdf') {
        res.writeHead(200, { 'Content-Type': 'application/pdf' });
        res.end(pdf);
        return;
      }
      const rel = route(p);
      if (!rel) {
        res.writeHead(404);
        res.end();
        return;
      }
      try {
        const data = fs.readFileSync(path.join(assets, rel));
        res.writeHead(200, {
          'Content-Type': TYPES[path.extname(rel)] || 'application/octet-stream',
          'Content-Security-Policy': "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'; img-src 'self' data: blob:",
        });
        res.end(data);
      } catch {
        res.writeHead(404);
        res.end();
      }
    });
    server.listen(0, '127.0.0.1', () => resolve(server));
  });
}

async function runEngine(browser, pdf) {
  const server = await serve(pdf);
  const events = [];
  const page = await browser.newPage();
  const finished = new Promise((resolve) => {
    page.exposeFunction('nativeCall', (name, args) => {
      events.push([name, ...args]);
      if (name === 'done' || name === 'fail') resolve();
    });
  });
  await page.addInitScript(() => {
    window.Native = {};
    for (const n of ['pages', 'title', 'line', 'progress', 'done', 'fail']) window.Native[n] = (...a) => window.nativeCall(n, a);
  });
  page.on('pageerror', (e) => events.push(['pageerror', String(e)]));
  await page.goto(`http://127.0.0.1:${server.address().port}/engine.html`);
  await Promise.race([finished, new Promise((r) => setTimeout(r, 60000))]);
  await page.close();
  server.close();
  return events;
}

(async () => {
  const browser = await chromium.launch();
  let failed = 0;
  const check = (ok, what) => {
    process.stdout.write(`${ok ? 'ok' : 'FAIL'} ${what}\n`);
    if (!ok) failed += 1;
  };
  const book = await runEngine(browser, bookPdf());
  const lines = book.filter((e) => e[0] === 'line').map((e) => JSON.parse(e[1]));
  check(book.some((e) => e[0] === 'done'), 'a book PDF finishes');
  check(lines.length > 0 && lines.every((b) => typeof b.text === 'string' && Number.isInteger(b.at) && ['h', 'p'].includes(b.t)), 'its blocks are headings and paragraphs with places');
  check(lines.some((b) => b.t === 'h') && lines.some((b) => b.t === 'p'), 'it has both headings and paragraphs');
  check(lines.every((b, i) => i === 0 || b.at >= lines[i - 1].at), 'places never go backwards');
  check(book.some((e) => e[0] === 'pages' && e[1] >= 2), 'it reports its page count');
  check(book.some((e) => e[0] === 'progress'), 'it reports progress');
  const blank = await runEngine(browser, makePdf([[]]));
  check(blank.some((e) => e[0] === 'fail' && e[1] === 'empty'), 'a PDF with no text says empty');
  const junk = await runEngine(browser, Buffer.from('not a pdf at all'));
  check(junk.some((e) => e[0] === 'fail' && e[1] === 'unreadable'), 'junk says unreadable');
  check(![...book, ...blank, ...junk].some((e) => e[0] === 'pageerror'), 'no page errors');
  await browser.close();
  process.exit(failed ? 1 : 0);
})();
