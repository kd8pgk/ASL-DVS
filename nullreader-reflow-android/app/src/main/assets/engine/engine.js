import * as pdfjs from '/pdfjs/pdf.min.mjs';

pdfjs.GlobalWorkerOptions.workerSrc = '/pdfjs/pdf.worker.min.mjs';

const native = window.Native;
const MAX_PAGES = 5000;

async function run() {
  try {
    const task = pdfjs.getDocument({
      url: '/doc.pdf',
      cMapUrl: '/cmaps/',
      cMapPacked: true,
      standardFontDataUrl: '/standard_fonts/',
      wasmUrl: '/wasm/',
      isEvalSupported: false,
      enableXfa: false,
      useSystemFonts: false,
      disableAutoFetch: true,
      disableRange: true,
      disableStream: true,
    });
    const doc = await task.promise;
    if (doc.numPages > MAX_PAGES) {
      native.fail('toolong');
      return;
    }
    native.pages(doc.numPages);
    let title = '';
    try {
      const meta = await doc.getMetadata();
      title = String((meta && meta.info && meta.info.Title) || '').replace(/\s+/g, ' ').trim().slice(0, 200);
    } catch {}
    native.title(title);
    const pages = [];
    for (let n = 1; n <= doc.numPages; n += 1) {
      const page = await doc.getPage(n);
      const vp = page.getViewport({ scale: 1 });
      const tc = await page.getTextContent();
      pages.push({ height: vp.height, items: tc.items.map((i) => ({ str: i.str, x: i.transform[4], y: i.transform[5], h: i.height, w: i.width, eol: i.hasEOL })) });
      native.progress(n, doc.numPages);
    }
    const blocks = window.NRReflow.reflow(pages);
    if (!blocks.length) {
      native.fail('empty');
      return;
    }
    for (const b of blocks) native.line(JSON.stringify({ t: b.t, level: b.level || 0, text: b.text, at: b.at }));
    native.done(blocks.length);
  } catch (err) {
    native.fail(/password/i.test(String((err && err.message) || '')) || (err && err.name === 'PasswordException') ? 'password' : 'unreadable');
  }
}

run();
