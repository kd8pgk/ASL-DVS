const $ = (id) => document.getElementById(id);
const SIZES = [14, 15, 16, 17, 19, 21, 23, 26, 29, 33];
const view = { mode: 'formatted', weight: '300', size: 4, book: null, blocks: [], marks: { here: [], others: [], problem: '' }, light: false, awake: false };
const WEIGHTS = [['300', 'Light'], ['400', 'Regular'], ['700', 'Bold']];
let menu = null;
let marksOpen = null;
let pibOpen = null;
let noticeTimer = null;
let posTimer = null;
let placeTimer = null;
const pib = { origin: '', saved: '', items: [], note: '', open: null };

function notice(text, bad) {
  const n = $('notice');
  n.textContent = text || '';
  n.classList.toggle('bad', Boolean(bad));
  clearTimeout(noticeTimer);
  if (text) noticeTimer = setTimeout(() => notice(''), 8000);
}

let launcher = null;

function launcherLabel() {
  if (!launcher || !launcher.installed) return 'Add to menu';
  return launcher.fromInstalled ? 'Remove from menu' : 'Update menu copy';
}

function launcherTitle() {
  const win = Boolean(launcher && launcher.win);
  if (!launcher || !launcher.installed) return win ? 'Copy this exe into your user folder and add Null Reader to the Start menu and the desktop' : 'Copy this AppImage into your home folder and add Null Reader to your applications menu and desktop, so it shows in Open with for books and PDFs';
  if (!launcher.fromInstalled) return `Replace the copy the menu starts (${launcher.installedVersion || 'unknown version'}) with this one`;
  return win ? 'Take Null Reader out of the Start menu and off the desktop' : 'Take Null Reader out of your applications menu and desktop';
}

async function launcherClick() {
  if (!launcher) return;
  const removing = launcher.installed && launcher.fromInstalled;
  const r = await (removing ? window.nr.removeLauncher() : window.nr.addLauncher());
  if (r && r.status) launcher = r.status;
  if (r && (r.error || r.message)) notice(r.error || r.message, Boolean(r.error));
  if (menu) menu.refresh();
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function runsInto(parent, runs) {
  for (const r of runs || []) {
    let node = document.createTextNode(r.text);
    if (r.code) {
      const c = el('code');
      c.appendChild(node);
      node = c;
    }
    if (r.i) {
      const c = el('i');
      c.appendChild(node);
      node = c;
    }
    if (r.b) {
      const c = el('b');
      c.appendChild(node);
      node = c;
    }
    if (r.link) {
      const c = el('span', 'link');
      c.title = r.link;
      c.appendChild(node);
      node = c;
    }
    parent.appendChild(node);
  }
}

function blockEl(b) {
  let e;
  switch (b.t) {
    case 'h':
      e = el(`h${Math.min(4, b.level || 2)}`);
      if (b.runs) runsInto(e, b.runs);
      else e.textContent = b.text;
      break;
    case 'p':
      e = el('p');
      if (b.runs) runsInto(e, b.runs);
      else e.textContent = b.text;
      break;
    case 'c':
      e = el('div', 'c', b.text);
      break;
    case 'v':
      e = el('div', 'v');
      for (const l of b.lines) e.appendChild(el('div', '', l.text));
      break;
    case 'hr':
      e = el('hr');
      break;
    case 'l':
      e = el('div', 'l', b.text);
      break;
    case 'pre':
      e = el('pre', '', b.text);
      break;
    case 'q':
      e = el('blockquote');
      runsInto(e, b.runs);
      break;
    case 'li': {
      e = el('div', 'li');
      e.style.marginLeft = `${(b.depth || 0) * 1.4}em`;
      e.appendChild(el('span', 'mk', b.mark == null ? '\u2022' : b.mark));
      const body = el('span');
      runsInto(body, b.runs);
      e.appendChild(body);
      break;
    }
    case 'img': {
      e = el('figure', 'img');
      const im = el('img');
      im.alt = b.alt || '';
      im.decoding = 'async';
      im.loading = 'lazy';
      if (/^data:image\/(jpeg|png|gif|webp);base64,/.test(b.src || '')) im.src = b.src;
      e.appendChild(im);
      break;
    }
    case 'row':
      e = el('div', 'row');
      for (const cell of b.cells) {
        const s = el('span');
        runsInto(s, cell);
        e.appendChild(s);
      }
      break;
    default:
      e = el('p', '', b.text || '');
  }
  e.dataset.at = String(b.at);
  return e;
}

function applyLook() {
  const doc = $('doc');
  doc.style.setProperty('--read-weight', view.weight);
  doc.style.setProperty('--read-size', `${SIZES[view.size]}px`);
  doc.classList.toggle('mono', Boolean(view.book && view.book.kind === 'mono'));
}

function render(v, at, frac) {
  pdfClose();
  if (v.kind === 'pdf') {
    pdfOpen(v, at, frac);
    return;
  }
  view.book = v;
  view.blocks = v.blocks;
  view.mode = v.mode;
  view.marks = v.marks;
  const doc = $('doc');
  doc.replaceChildren();
  const frag = document.createDocumentFragment();
  for (const b of v.blocks) frag.appendChild(blockEl(b));
  doc.appendChild(frag);
  doc.hidden = false;
  $('empty').hidden = true;
  $('name').textContent = v.name;
  document.title = `${v.name} - Null Reader`;
  $('name').title = v.name;
  $('info').textContent = `${v.title ? `${v.title} \u00b7 ` : ''}${v.encoding} \u00b7 ${sizeText(v.size)}${v.kind === 'markdown' ? ' \u00b7 Markdown' : ''}`;
  if (menu) menu.refresh();
  doc.classList.toggle('comic', Boolean(v.comic));
  applyLook();
  drawMarks();
  goTo(at || 0);
  $('page').focus();
}

function sizeText(n) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

function blockEls() {
  return $('doc').children;
}

function findIndex(at) {
  const kids = blockEls();
  let lo = 0;
  let hi = kids.length - 1;
  let best = 0;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (Number(kids[mid].dataset.at) <= at) {
      best = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return best;
}

function goTo(at) {
  const kids = blockEls();
  if (!kids.length) return;
  if (pdfPagesShown()) {
    const unit = window.NRReflow.UNIT;
    const pg = kids[Math.min(kids.length - 1, Math.floor(at / unit))];
    $('page').scrollTop = Math.max(0, pg.offsetTop + ((at % unit) / unit) * pg.offsetHeight - 12);
    showWhere();
    return;
  }
  if (!at) {
    $('page').scrollTop = 0;
  } else {
    const e = kids[findIndex(at)];
    $('page').scrollTop = Math.max(0, e.offsetTop - 24);
  }
  showWhere();
}

function currentIndex() {
  const kids = blockEls();
  if (!kids.length) return -1;
  const top = $('page').scrollTop + 4;
  let lo = 0;
  let hi = kids.length - 1;
  let best = 0;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    const e = kids[mid];
    if (e.offsetTop + e.offsetHeight <= top) {
      lo = mid + 1;
    } else {
      best = mid;
      hi = mid - 1;
    }
  }
  return best;
}

function currentAt() {
  const i = currentIndex();
  if (i < 0) return 0;
  const e = blockEls()[i];
  if (pdfPagesShown()) {
    const unit = window.NRReflow.UNIT;
    const into = Math.max(0, Math.min(0.9999, ($('page').scrollTop + 12 - e.offsetTop) / Math.max(1, e.offsetHeight)));
    return i * unit + Math.floor(into * unit);
  }
  return Number(e.dataset.at);
}

function pctOf(at) {
  if (!view.book || !view.book.length) return 0;
  return Math.round((at / view.book.length) * 100);
}

function showWhere() {
  if (!view.book) {
    $('where').textContent = '';
    return;
  }
  const p = $('page');
  const end = p.scrollTop + p.clientHeight >= p.scrollHeight - 4 - window.innerHeight * 0.4;
  $('where').textContent = `${end ? 100 : pctOf(currentAt())}% read`;
}

function headingBefore(i) {
  const kids = blockEls();
  for (let j = i; j >= 0; j -= 1) {
    if (/^H[1-4]$/.test(kids[j].tagName)) return kids[j].textContent.trim().slice(0, 80);
  }
  return '';
}

function drawMarks() {
  const m = view.marks || { here: [], others: [], problem: '' };
  for (const e of $('doc').querySelectorAll('.marked')) e.classList.remove('marked');
  const kids = blockEls();
  if (kids.length) for (const b of m.here) kids[findIndex(b.at)].classList.add('marked');
  if (marksOpen) fillMarks(marksOpen);
  if (menu) menu.refresh();
}

function fillMarks(box) {
  const m = view.marks || { here: [], others: [], problem: '' };
  const parts = [];
  if (m.problem) parts.push(el('p', 'reason', `Note: ${m.problem}.`));
  if (m.here.length) {
    parts.push(el('h3', 'marks-h', 'In this file'));
    const ul = el('ul', 'marks-list');
    ul.id = 'here';
    fillList(ul, m.here, true);
    parts.push(ul);
  }
  if (m.others.length) {
    parts.push(el('h3', 'marks-h', 'Other files'));
    const ul = el('ul', 'marks-list');
    ul.id = 'others';
    fillList(ul, m.others.slice().sort((a, b) => a.name.localeCompare(b.name) || a.at - b.at), false);
    parts.push(ul);
  }
  if (!m.here.length && !m.others.length) parts.push(el('p', 'hint', view.book ? 'This book has no bookmarks yet. Choose Bookmark in the menu (Ctrl+D) to keep your place.' : 'No bookmarks yet.'));
  box.body.replaceChildren(...parts);
}

async function showMarks() {
  view.marks = await window.nr.marks();
  if (marksOpen) marksOpen.close();
  marksOpen = Chrome.box({
    id: 'marks-box',
    title: 'Bookmarks (right-click to rename or remove)',
    wide: true,
    onClose: () => {
      marksOpen = null;
    },
  });
  fillMarks(marksOpen);
}

function manageMark(b) {
  Chrome.box({
    id: 'manage-box',
    title: b.label || 'Bookmark',
    buttons: [
      { label: 'Rename', action: () => renameMark(b) },
      { label: 'Remove', cls: 'danger', action: () => removeMark(b) },
      { label: 'Cancel' },
    ],
  });
}

function renameMark(b) {
  const f = Chrome.field({ value: b.label, id: 'rename-value' });
  f.input.maxLength = 120;
  Chrome.box({
    id: 'rename-box',
    title: 'Rename bookmark',
    body: [f.wrap],
    buttons: [
      { label: 'Save', cls: 'primary', default: true, action: () => {
        window.nr.markRename(b.id, f.input.value).then((r) => {
          view.marks = r.marks;
          if (r.error) notice(r.error, true);
          drawMarks();
        });
      } },
      { label: 'Cancel' },
    ],
  });
  setTimeout(() => f.input.select(), 0);
}

async function removeMark(b) {
  const r = await window.nr.markRemove(b.id);
  view.marks = r.marks;
  if (r.error) notice(r.error, true);
  drawMarks();
}

function fillList(ul, list, here) {
  ul.replaceChildren();
  for (const b of list) {
    const li = el('li');
    li.dataset.id = b.id;
    const label = el('span', 'mlabel', b.label || `${b.pct}%`);
    label.tabIndex = 0;
    label.title = here ? 'Go to this place' : `Find ${b.name} to go to this place`;
    label.addEventListener('click', () => go(b.id));
    label.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') go(b.id);
      else if (ev.key === 'ContextMenu' || (ev.shiftKey && ev.key === 'F10')) {
        ev.preventDefault();
        manageMark(b);
      }
    });
    li.appendChild(label);
    li.appendChild(el('span', 'mmeta', here ? `${b.pct}%` : `${b.name} \u00b7 ${b.pct}%`));
    li.addEventListener('contextmenu', (ev) => {
      ev.preventDefault();
      manageMark(b);
    });
    ul.appendChild(li);
  }
}

async function go(id) {
  if (marksOpen) marksOpen.close();
  const r = await window.nr.markGo(id, view.mode);
  if (r.canceled) return;
  if (r.error) {
    notice(r.error, true);
    return;
  }
  if (r.view) render(r.view, r.at);
  else goTo(r.at);
}

const PDF_ZOOMS = [0.5, 0.67, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3];
let pdfLib = null;

class AppData {
  async fetch({ kind, filename }) {
    const d = await window.nr.pdfAsset(kind, filename);
    if (!d) throw new Error(`missing ${kind} ${filename}`);
    return d;
  }
}

function pdfPagesShown() {
  return Boolean(view.pdf && view.pdf.mode === 'pages');
}

function pdfClose() {
  const p = view.pdf;
  if (!p) return;
  view.pdf = null;
  p.closed = true;
  if (p.observer) p.observer.disconnect();
  if (p.task) {
    try {
      Promise.resolve(p.task.destroy()).catch(() => {});
    } catch {}
  }
  $('doc').classList.remove('pdf');
}

async function loadPdfLib() {
  if (!pdfLib) {
    pdfLib = await import('./vendor/pdfjs/pdf.min.mjs');
    pdfLib.GlobalWorkerOptions.workerSrc = './vendor/pdfjs/pdf.worker.min.mjs';
  }
  return pdfLib;
}

async function pdfOpen(v, at, frac) {
  const p = { v, mode: view.pdfMode || 'pages', zoom: 4, doc: null, sizes: [], rendered: new Map(), reflow: null, closed: false, observer: null };
  view.pdf = p;
  view.book = v;
  view.blocks = [];
  view.marks = v.marks;
  $('empty').hidden = true;
  $('name').textContent = v.name;
  $('name').title = v.name;
  document.title = `${v.name} - Null Reader`;
  if (menu) menu.refresh();
  $('doc').replaceChildren();
  $('doc').hidden = false;
  $('where').textContent = 'Opening\u2026';
  try {
    const lib = await loadPdfLib();
    const data = await window.nr.pdfData();
    if (p.closed) return;
    if (!data) throw new Error('no data');
    p.task = lib.getDocument({
      data,
      BinaryDataFactory: AppData,
      useWorkerFetch: false,
      cMapUrl: 'cmaps/',
      cMapPacked: true,
      standardFontDataUrl: 'fonts/',
      wasmUrl: 'wasm/',
      isEvalSupported: false,
      enableXfa: false,
      useSystemFonts: false,
      disableAutoFetch: true,
    });
    const doc = await p.task.promise;
    if (p.closed) return;
    p.doc = doc;
    for (let n = 1; n <= doc.numPages; n += 1) {
      const page = await doc.getPage(n);
      const vp = page.getViewport({ scale: 1 });
      p.sizes.push({ w: vp.width, h: vp.height });
      if (p.closed) return;
    }
    v.length = await window.nr.pdfPages(doc.numPages);
    let title = '';
    try {
      const meta = await doc.getMetadata();
      title = String((meta && meta.info && meta.info.Title) || '').replace(/\s+/g, ' ').trim().slice(0, 200);
    } catch {}
    v.title = title;
    $('info').textContent = `${title ? `${title} \u00b7 ` : ''}PDF \u00b7 ${doc.numPages} page${doc.numPages === 1 ? '' : 's'} \u00b7 ${sizeText(v.size)}`;
    if (menu) menu.refresh();
    const start = frac > 0 ? Math.floor(frac * v.length) : at || 0;
    await pdfShow(start);
  } catch (err) {
    if (p.closed) return;
    const msg = String((err && err.message) || '');
    notice(/password/i.test(msg) ? 'this PDF is locked with a password, which Null Reader does not ask for' : 'this PDF could not be read', true);
    $('where').textContent = '';
  }
}

async function pdfShow(at) {
  const p = view.pdf;
  if (!p || !p.doc) return;
  if (p.observer) p.observer.disconnect();
  p.rendered.clear();
  const doc = $('doc');
  doc.replaceChildren();
  if (p.mode === 'reflow') {
    doc.classList.remove('pdf');
    if (!p.reflow) {
      const pages = [];
      for (let n = 1; n <= p.doc.numPages; n += 1) {
        $('where').textContent = `Reflowing page ${n} of ${p.doc.numPages}\u2026`;
        const page = await p.doc.getPage(n);
        const tc = await page.getTextContent();
        if (p.closed || view.pdf !== p) return;
        pages.push({ height: p.sizes[n - 1].h, items: tc.items.map((i) => ({ str: i.str, x: i.transform[4], y: i.transform[5], h: i.height, w: i.width, eol: i.hasEOL })) });
      }
      p.reflow = window.NRReflow.reflow(pages);
    }
    if (!p.reflow.length) notice('this PDF has no text to reflow (it may be scanned pictures); showing the pages');
    if (!p.reflow.length) {
      p.mode = 'pages';
      view.pdfMode = 'pages';
      if (menu) menu.refresh();
      return pdfShow(at);
    }
    const frag = document.createDocumentFragment();
    for (const b of p.reflow) frag.appendChild(blockEl(b));
    doc.appendChild(frag);
    applyLook();
    drawMarks();
    goTo(at);
    return;
  }
  doc.classList.add('pdf');
  const width = Math.max(200, Math.min($('page').clientWidth - 32, 1000)) * PDF_ZOOMS[p.zoom];
  const frag = document.createDocumentFragment();
  p.sizes.forEach((sz, i) => {
    const pg = el('div', 'pg');
    pg.dataset.at = String(i * window.NRReflow.UNIT);
    pg.dataset.n = String(i + 1);
    pg.style.width = `${Math.round(width)}px`;
    pg.style.height = `${Math.round((width * sz.h) / sz.w)}px`;
    frag.appendChild(pg);
  });
  doc.appendChild(frag);
  p.observer = new IntersectionObserver((entries) => {
    for (const en of entries) if (en.isIntersecting) pdfDraw(p, Number(en.target.dataset.n));
  }, { root: $('page'), rootMargin: '150% 0px' });
  for (const pg of doc.children) p.observer.observe(pg);
  drawMarks();
  goTo(at);
}

async function pdfDraw(p, n) {
  if (p.closed || view.pdf !== p || p.rendered.has(n)) return;
  const pg = $('doc').children[n - 1];
  if (!pg) return;
  p.rendered.set(n, Date.now());
  const page = await p.doc.getPage(n);
  const scale = pg.clientWidth / p.sizes[n - 1].w;
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const vp = page.getViewport({ scale: scale * dpr });
  const canvas = document.createElement('canvas');
  canvas.width = Math.floor(vp.width);
  canvas.height = Math.floor(vp.height);
  try {
    await page.render({ canvas, canvasContext: canvas.getContext('2d'), viewport: vp }).promise;
  } catch {
    p.rendered.delete(n);
    return;
  }
  if (p.closed || view.pdf !== p || !pg.isConnected) return;
  pg.replaceChildren(canvas);
  if (p.rendered.size > 14) {
    const keep = currentIndex() + 1;
    const far = Array.from(p.rendered.keys()).sort((a, b) => Math.abs(b - keep) - Math.abs(a - keep)).slice(0, p.rendered.size - 14);
    for (const k of far) {
      const other = $('doc').children[k - 1];
      if (other) other.replaceChildren();
      p.rendered.delete(k);
    }
  }
}

function textItems() {
  const out = [];
  for (const e of blockEls()) out.push({ at: Number(e.dataset.at), level: /^H[1-4]$/.test(e.tagName) ? Number(e.tagName[1]) : 0, text: e.textContent });
  return out;
}

async function pdfOutline(p) {
  const raw = await p.doc.getOutline();
  const items = [];
  const walk = async (nodes, depth) => {
    for (const n of nodes || []) {
      if (items.length >= 500 || p.closed) return;
      try {
        let dest = n.dest;
        if (typeof dest === 'string') dest = await p.doc.getDestination(dest);
        if (Array.isArray(dest) && dest[0] !== null && dest[0] !== undefined) {
          const idx = typeof dest[0] === 'object' ? await p.doc.getPageIndex(dest[0]) : Number(dest[0]);
          if (Number.isInteger(idx) && idx >= 0) items.push({ at: idx * window.NRReflow.UNIT, level: depth, text: n.title });
        }
      } catch {}
      await walk(n.items, depth + 1);
    }
  };
  await walk(raw, 1);
  return items;
}

async function pdfTexts(p, onPage) {
  if (!p.texts) {
    p.texts = [];
    for (let n = 1; n <= p.doc.numPages; n += 1) {
      const page = await p.doc.getPage(n);
      const tc = await page.getTextContent();
      if (p.closed || view.pdf !== p) return null;
      p.texts.push({ at: (n - 1) * window.NRReflow.UNIT, text: tc.items.map((i) => i.str).join(' ') });
      if (onPage) onPage(n);
    }
  }
  return p.texts;
}

function jumpTo(at) {
  goTo(at);
  const kids = blockEls();
  if (!kids.length) return;
  const e = kids[findIndex(at)];
  e.classList.add('found');
  setTimeout(() => e.classList.remove('found'), 2500);
  $('page').focus();
}

function hitList(id, rows, onPick) {
  const ul = el('ul', 'marks-list');
  ul.id = id;
  for (const r of rows) {
    const li = el('li');
    li.style.paddingLeft = `${Math.max(0, (r.level || 1) - 1) * 1.1}em`;
    const label = el('span', 'mlabel', r.text);
    label.tabIndex = 0;
    label.addEventListener('click', () => onPick(r));
    label.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') onPick(r);
    });
    li.appendChild(label);
    if (r.meta) li.appendChild(el('span', 'mmeta', r.meta));
    ul.appendChild(li);
  }
  return ul;
}

async function showContents() {
  if (!view.book || (view.pdf && !view.pdf.doc)) return;
  const b = Chrome.box({ id: 'contents-box', title: 'Contents', wide: true });
  let items;
  if (pdfPagesShown()) {
    b.body.replaceChildren(el('p', 'hint', 'Reading the PDF\u2019s contents\u2026'));
    try {
      items = await pdfOutline(view.pdf);
    } catch {
      items = [];
    }
  } else {
    items = textItems().filter((x) => x.level);
  }
  const rows = window.NROutline.contents(items);
  if (!rows.length) {
    b.body.replaceChildren(el('p', 'hint', view.pdf && view.pdf.mode === 'pages' ? 'This PDF has no contents list of its own. Reflow lists the headings it finds.' : 'This book has no headings to list.'));
    return;
  }
  b.body.replaceChildren(hitList('contents-list', rows.map((r) => ({ ...r, meta: `${pctOf(r.at)}%` })), (r) => {
    b.close();
    jumpTo(r.at);
  }));
}

function showFind() {
  if (!view.book || (view.pdf && !view.pdf.doc)) return;
  const f = Chrome.field({ placeholder: 'Find in this book', id: 'find-q' });
  f.input.maxLength = 120;
  const out = el('div', 'find-out');
  out.id = 'find-out';
  let seq = 0;
  const run = async () => {
    const mine = (seq += 1);
    const q = f.input.value;
    if (q.trim().length < 2) {
      out.replaceChildren(el('p', 'hint', 'Type at least two letters.'));
      return;
    }
    let items;
    if (pdfPagesShown()) {
      out.replaceChildren(el('p', 'hint', 'Reading the PDF\u2019s text\u2026'));
      items = await pdfTexts(view.pdf, (n) => {
        if (mine === seq) out.firstChild.textContent = `Reading page ${n} of ${view.pdf.doc.numPages}\u2026`;
      });
      if (!items || mine !== seq) return;
    } else {
      items = textItems();
    }
    const r = window.NROutline.search(items, q);
    if (!r.hits.length) {
      out.replaceChildren(el('p', 'hint', 'Not found.'));
      return;
    }
    const note = el('p', 'hint', r.more ? `First ${r.hits.length} matches.` : `${r.hits.length} match${r.hits.length === 1 ? '' : 'es'}.`);
    note.id = 'find-count';
    out.replaceChildren(note, hitList('find-hits', r.hits.map((h) => ({ ...h, meta: view.pdf && view.pdf.mode === 'pages' ? `page ${Math.floor(h.at / window.NRReflow.UNIT) + 1}` : `${pctOf(h.at)}%` })), (h) => {
      b.close();
      jumpTo(h.at);
    }));
  };
  const b = Chrome.box({
    id: 'find-box',
    title: 'Find',
    wide: true,
    body: [f.wrap, out],
    buttons: [{ label: 'Find', cls: 'primary', default: true, id: 'find-go', action: () => { run(); return false; } }, { label: 'Close' }],
  });
  f.input.focus();
}

function addMark() {
  if (!view.book || (view.pdf && !view.pdf.doc)) return;
  const i = currentIndex();
  const at = currentAt();
  const pct = pctOf(at);
  const head = pdfPagesShown() ? `Page ${i + 1}` : headingBefore(i);
  const f = Chrome.field({ value: head || (view.pdf ? `Page ${Math.floor(at / window.NRReflow.UNIT) + 1}` : `${pct}%`), id: 'mark-label' });
  f.input.maxLength = 120;
  Chrome.box({
    id: 'addmark-box',
    title: 'Add bookmark',
    body: [f.wrap],
    buttons: [
      { label: 'Add', cls: 'primary', default: true, action: () => {
        window.nr.markAdd(at, pct, f.input.value).then((r) => {
          if (r.marks) view.marks = r.marks;
          if (r.error) notice(r.error, true);
          else notice(`Bookmarked: ${r.entry.label}`);
          drawMarks();
        });
      } },
      { label: 'Cancel' },
    ],
  });
  setTimeout(() => f.input.select(), 0);
}

function opened(r) {
  if (!r || r.canceled) return;
  if (r.error) {
    notice(r.error, true);
    return;
  }
  notice('');
  render(r.view, 0);
}

async function openDialog() {
  opened(await window.nr.openDialog(view.mode));
}

async function setMode(mode) {
  if (!view.book) {
    view.mode = mode;
    return;
  }
  const at = currentAt();
  const r = await window.nr.view(mode);
  if (r.view) render(r.view, at);
}

function modeOn() {
  if (!view.book) return false;
  if (view.pdf) return Boolean(view.pdf.doc);
  return !(view.book.kind === 'mono' || view.book.comic);
}

function modeLabel() {
  if (view.pdf) return view.pdf.mode === 'reflow' ? 'Pages' : 'Reflow';
  return view.mode === 'written' ? 'Formatted' : 'As written';
}

function toggleMode() {
  if (!modeOn()) return;
  if (view.pdf) {
    const at = currentAt();
    view.pdfMode = view.pdf.mode === 'reflow' ? 'pages' : 'reflow';
    view.pdf.mode = view.pdfMode;
    pdfShow(at).then(() => menu.refresh());
    return;
  }
  setMode(view.mode === 'written' ? 'formatted' : 'written').then(() => menu.refresh());
}

function turn(dir) {
  if (!view.book) return;
  const p = $('page');
  p.scrollBy({ top: dir * Math.round(p.clientHeight * 0.9), behavior: 'smooth' });
}

function nextWeight() {
  const i = WEIGHTS.findIndex((w) => w[0] === view.weight);
  view.weight = WEIGHTS[(i + 1) % WEIGHTS.length][0];
  applyLook();
}

function toggleTheme() {
  view.light = !view.light;
  document.body.classList.toggle('light', view.light);
}

async function toggleAwake() {
  view.awake = Boolean(await window.nr.awake(!view.awake));
  menu.refresh();
}

function resize(step) {
  const at = currentAt();
  if (pdfPagesShown()) {
    const p = view.pdf;
    p.zoom = Math.max(0, Math.min(PDF_ZOOMS.length - 1, step === 0 ? 4 : p.zoom + step));
    pdfShow(at);
    return;
  }
  view.size = Math.max(0, Math.min(SIZES.length - 1, view.size + step));
  applyLook();
  if (view.book) goTo(at);
}

$('open').addEventListener('click', openDialog);
$('prev').addEventListener('click', () => turn(-1));
$('next').addEventListener('click', () => turn(1));
$('page').addEventListener('scroll', () => {
  clearTimeout(posTimer);
  posTimer = setTimeout(showWhere, 80);
  if (view.book && view.book.from === 'pibrary') {
    clearTimeout(placeTimer);
    placeTimer = setTimeout(() => window.nr.pibPlace(currentAt()), 1500);
  }
});

function sizeOf(n) {
  return sizeText(n);
}

function dirOf(rel) {
  const k = rel.lastIndexOf('/');
  return k > 0 ? rel.slice(0, k) : '';
}

function drawPib() {
  const on = Boolean(pib.origin);
  $('pib-form').hidden = on;
  $('pib-shelf').hidden = !on;
  $('pib-forget').hidden = !pib.saved;
  $('pib-origin').textContent = pib.origin;
  $('pib-note').hidden = !pib.note;
  $('pib-note').textContent = pib.note ? `Reading places: ${pib.note}` : '';
  const ul = $('pib-list');
  ul.replaceChildren();
  if (!on) return;
  const f = $('pib-filter').value.trim().toLowerCase();
  const items = pib.items.filter((it) => !f || it.rel.toLowerCase().includes(f)).sort((a, b) => a.rel.localeCompare(b.rel, undefined, { numeric: true, sensitivity: 'base' }));
  let dir = null;
  for (const it of items.slice(0, 1000)) {
    const d = dirOf(it.rel);
    if (d !== dir) {
      dir = d;
      if (d) ul.appendChild(el('li', 'dir', `${d}/`));
    }
    const li = el('li', `book${it.text ? '' : ' off'}${pib.open && pib.open.kind === it.kind && pib.open.id === it.id ? ' current' : ''}`);
    const label = el('span', 'mlabel', it.name);
    if (it.text) {
      label.tabIndex = 0;
      label.title = 'Read this book';
      label.addEventListener('click', () => openShelf(it));
      label.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter') openShelf(it);
      });
    } else {
      label.title = it.kind === 'pdf' ? 'PDF opens in a later version' : 'This kind of book opens in a later version';
    }
    li.appendChild(label);
    const meta = [sizeOf(it.size)];
    if (it.pct != null) meta.push(`${it.pct}% read`);
    if (!it.text) meta.push(it.kind === 'pdf' ? 'PDF: later version' : 'later version');
    li.appendChild(el('span', 'mmeta', meta.join(' \u00b7 ')));
    ul.appendChild(li);
  }
  if (!items.length) ul.appendChild(el('li', 'hint', f ? 'Nothing matches.' : 'No books on this Pibrary yet. Put them in its Books tab.'));
}

function shelfResult(r) {
  if (r.error) {
    notice(r.error, true);
    if (r.relogin) {
      pib.origin = '';
      drawPib();
    }
    return;
  }
  pib.origin = r.origin;
  pib.items = r.shelf.items || [];
  pib.note = r.shelf.posNote || '';
  if (r.shelf.error) notice(r.shelf.error, true);
  else if (r.shelf.noBooks) notice('This Pibrary has no Books tab yet (it needs Pibrary 0.18.0); only PDFs are listed.');
  else if (r.shelf.offline) notice('The Pibrary library drive is offline.');
  if (r.shelf.relogin) pib.origin = '';
  drawPib();
}

async function openShelf(it) {
  if (pibOpen) pibOpen.close();
  notice(`Fetching ${it.name}\u2026`);
  const r = await window.nr.pibOpen(it.kind, it.id, view.mode);
  if (r.error) {
    notice(r.error, true);
    return;
  }
  pib.open = { kind: it.kind, id: it.id };
  render(r.view, r.at, r.frac);
  notice(r.resumed ? `Continued where you left off (${pctOf(r.at)}%), from Pibrary.` : `${it.name}, from Pibrary.`);
  drawPib();
}

async function showPib() {
  if (pibOpen) return;
  const node = $('pib');
  pibOpen = Chrome.box({
    id: 'pib-box',
    title: 'Pibrary',
    wide: true,
    body: [node],
    onClose: () => {
      pibOpen = null;
      $('holder').appendChild(node);
    },
  });
  const s = await window.nr.pibState();
  pib.saved = s.saved;
  pib.origin = s.origin;
  if (!$('pib-addr').value) $('pib-addr').value = s.saved ? s.saved.replace(/^http:\/\//, '') : '';
  drawPib();
  if (!pib.origin) ($('pib-addr').value ? $('pib-pass') : $('pib-addr')).focus();
}

$('pib-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  $('pib-connect').disabled = true;
  notice('Connecting to Pibrary\u2026');
  const r = await window.nr.pibConnect($('pib-addr').value, $('pib-pass').value);
  $('pib-connect').disabled = false;
  if (r.error) {
    notice(r.error, true);
    return;
  }
  $('pib-pass').value = '';
  pib.saved = r.origin;
  notice(r.note || '');
  shelfResult(r);
});
$('pib-refresh').addEventListener('click', async () => shelfResult(await window.nr.pibShelf()));
$('pib-disconnect').addEventListener('click', async () => {
  const r = await window.nr.pibDisconnect();
  pib.origin = '';
  pib.items = [];
  pib.saved = r.saved;
  drawPib();
});
$('pib-forget').addEventListener('click', async () => {
  const r = await window.nr.pibForget();
  pib.saved = r.saved;
  $('pib-addr').value = '';
  if (r.note) notice(r.note, true);
  drawPib();
});
$('pib-filter').addEventListener('input', drawPib);
window.nr.onPibNote((n) => {
  pib.note = n;
  drawPib();
});

menu = Chrome.menu($('menubtn'), $('menu'), [
  { id: 'mark', label: 'Bookmark', enabled: () => Boolean(view.book && (!view.pdf || view.pdf.doc)), title: 'Bookmark this place (Ctrl+D)', action: addMark },
  { id: 'contentsbtn', label: 'Contents', enabled: () => Boolean(view.book && (!view.pdf || view.pdf.doc)), title: 'Chapters and headings (Ctrl+T)', action: showContents },
  { id: 'findbtn', label: 'Find', enabled: () => Boolean(view.book && (!view.pdf || view.pdf.doc)), title: 'Find words in this book (Ctrl+F)', action: showFind },
  { id: 'marksbtn', label: 'Bookmarks', title: 'Bookmarks (Ctrl+B)', action: showMarks },
  { id: 'mode', keep: true, label: modeLabel, enabled: modeOn, title: () => (view.pdf ? 'Pages shows the PDF as printed; Reflow shows its text in Readex Pro' : 'Formatted joins wrapped lines into paragraphs; As written keeps the file\'s own line breaks'), action: toggleMode },
  { id: 'smaller', keep: true, label: 'Text smaller', title: 'Smaller text (Ctrl+-)', action: () => resize(-1) },
  { id: 'larger', keep: true, label: 'Text larger', title: 'Larger text (Ctrl+=)', action: () => resize(1) },
  { id: 'weight', keep: true, label: () => `Text: ${(WEIGHTS.find((w) => w[0] === view.weight) || WEIGHTS[0])[1]}`, title: 'Font weight', action: nextWeight },
  { id: 'theme', label: () => (view.light ? 'Theme: Light' : 'Theme: Dark'), title: 'Light or dark page (not saved)', action: toggleTheme },
  { id: 'awake', keep: true, label: () => (view.awake ? 'Awake: on' : 'Awake: off'), title: 'Keep the screen on while Null Reader is open (not saved)', action: toggleAwake },
  { id: 'pibbtn', label: 'Pibrary…', title: 'Books on your Pibrary (Ctrl+L)', action: showPib },
  { id: 'launcher', shown: () => Boolean(launcher && launcher.available), label: launcherLabel, title: launcherTitle, action: launcherClick },
]);
window.nr.launcherStatus().then((st) => {
  launcher = st || null;
  if (menu) menu.refresh();
});
window.nr.version().then((v) => {
  $('ver').textContent = v;
});

document.addEventListener('paste', (e) => {
  const t = e.target;
  if (e.isTrusted && t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA')) setTimeout(() => window.nr.clearClipboard(), 0);
});
document.addEventListener('keydown', (ev) => {
  if (!ev.ctrlKey || ev.altKey || ev.metaKey) return;
  const k = ev.key.toLowerCase();
  if (k === 'o') openDialog();
  else if (k === 'd') addMark();
  else if (k === 'b') showMarks();
  else if (k === 't') showContents();
  else if (k === 'f') showFind();
  else if (k === 'l') showPib();
  else if (k === '=' || k === '+') resize(1);
  else if (k === '-') resize(-1);
  else if (k === '0') {
    view.size = 4;
    resize(0);
  } else return;
  ev.preventDefault();
});

let dragDepth = 0;
document.addEventListener('dragenter', (ev) => {
  if (!ev.dataTransfer || !Array.from(ev.dataTransfer.types || []).includes('Files')) return;
  dragDepth += 1;
  $('drop').hidden = false;
});
document.addEventListener('dragleave', () => {
  dragDepth = Math.max(0, dragDepth - 1);
  if (!dragDepth) $('drop').hidden = true;
});
document.addEventListener('dragover', (ev) => ev.preventDefault());
document.addEventListener('drop', async (ev) => {
  ev.preventDefault();
  dragDepth = 0;
  $('drop').hidden = true;
  const f = ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0];
  if (f) opened(await window.nr.openDropped(f, view.mode));
});

window.nr.onOpenFile(async (p) => opened(await window.nr.openPath(p, view.mode)));
window.nr.onOfferFile(async (name) => {
  const yes = await Chrome.confirm({ title: `Open ${name}?`, text: 'Another app asked Null Reader to open this file. Nothing opens until you say so.', yes: 'Open', no: 'Ignore' });
  if (yes) opened(await window.nr.offerOpen(view.mode));
  else window.nr.offerIgnore();
});
window.nr.marks().then((m) => {
  view.marks = m;
  drawMarks();
});
