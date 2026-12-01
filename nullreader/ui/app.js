const $ = (id) => document.getElementById(id);
const SIZES = [14, 15, 16, 17, 19, 21, 23, 26, 29, 33];
const view = { mode: 'formatted', weight: '300', size: 4, book: null, blocks: [], marks: { here: [], others: [], problem: '' }, editing: '' };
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

function render(v, at) {
  view.book = v;
  view.blocks = v.blocks;
  view.mode = v.mode;
  $('mode').value = v.mode;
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
  $('mark').disabled = false;
  $('info').textContent = `${v.title ? `${v.title} \u00b7 ` : ''}${v.encoding} \u00b7 ${sizeText(v.size)}${v.kind === 'markdown' ? ' \u00b7 Markdown' : ''}`;
  $('mode').disabled = v.kind === 'mono' || v.comic;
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
  return i < 0 ? 0 : Number(blockEls()[i].dataset.at);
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
  $('marks-problem').hidden = !m.problem;
  $('marks-problem').textContent = m.problem ? `Note: ${m.problem}.` : '';
  $('here-h').hidden = !m.here.length;
  $('others-h').hidden = !m.others.length;
  $('marks-empty').hidden = Boolean(m.here.length || m.others.length);
  fillList($('here'), m.here, true);
  const sorted = m.others.slice().sort((a, b) => a.name.localeCompare(b.name) || a.at - b.at);
  fillList($('others'), sorted, false);
  for (const e of $('doc').querySelectorAll('.marked')) e.classList.remove('marked');
  const kids = blockEls();
  if (kids.length) for (const b of m.here) kids[findIndex(b.at)].classList.add('marked');
}

function fillList(ul, list, here) {
  ul.replaceChildren();
  for (const b of list) {
    const li = el('li');
    li.dataset.id = b.id;
    if (view.editing === b.id) {
      const input = el('input');
      input.value = b.label;
      input.maxLength = 120;
      input.setAttribute('aria-label', 'Bookmark name');
      input.addEventListener('keydown', async (ev) => {
        if (ev.key === 'Enter') {
          view.editing = '';
          const r = await window.nr.markRename(b.id, input.value);
          view.marks = r.marks;
          if (r.error) notice(r.error, true);
          drawMarks();
        } else if (ev.key === 'Escape') {
          view.editing = '';
          drawMarks();
        }
      });
      li.appendChild(input);
      setTimeout(() => input.focus(), 0);
    } else {
      const label = el('span', 'mlabel', b.label || `${b.pct}%`);
      label.tabIndex = 0;
      label.title = here ? 'Go to this place' : `Find ${b.name} to go to this place`;
      label.addEventListener('click', () => go(b.id));
      label.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter') go(b.id);
      });
      li.appendChild(label);
    }
    li.appendChild(el('span', 'mmeta', here ? `${b.pct}%` : `${b.name} \u00b7 ${b.pct}%`));
    const actions = el('div', 'actions');
    const ren = el('button', '', 'Rename');
    ren.type = 'button';
    ren.addEventListener('click', () => {
      view.editing = b.id;
      drawMarks();
    });
    const del = el('button', 'danger', 'Remove');
    del.type = 'button';
    del.addEventListener('click', async () => {
      const r = await window.nr.markRemove(b.id);
      view.marks = r.marks;
      if (r.error) notice(r.error, true);
      drawMarks();
    });
    actions.append(ren, del);
    li.appendChild(actions);
    ul.appendChild(li);
  }
}

async function go(id) {
  const r = await window.nr.markGo(id, view.mode);
  if (r.canceled) return;
  if (r.error) {
    notice(r.error, true);
    return;
  }
  if (r.view) render(r.view, r.at);
  else goTo(r.at);
}

async function addMark() {
  if (!view.book) return;
  const i = currentIndex();
  const at = currentAt();
  const pct = pctOf(at);
  const head = headingBefore(i);
  const label = head || `Place at ${pct}%`;
  const r = await window.nr.markAdd(at, pct, label);
  if (r.marks) view.marks = r.marks;
  if (r.error) notice(r.error, true);
  else notice(`Bookmarked: ${r.entry.label}`);
  drawMarks();
  if (!r.error) toggleMarks(true);
}

function toggleMarks(open) {
  const show = typeof open === 'boolean' ? open : $('marks').hidden;
  $('marks').hidden = !show;
  $('marksbtn').setAttribute('aria-expanded', String(show));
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

function resize(step) {
  const at = currentAt();
  view.size = Math.max(0, Math.min(SIZES.length - 1, view.size + step));
  applyLook();
  if (view.book) goTo(at);
}

$('open').addEventListener('click', openDialog);
$('mode').addEventListener('change', () => setMode($('mode').value));
$('weight').addEventListener('change', () => {
  view.weight = $('weight').value;
  applyLook();
});
$('smaller').addEventListener('click', () => resize(-1));
$('larger').addEventListener('click', () => resize(1));
$('mark').addEventListener('click', addMark);
$('marksbtn').addEventListener('click', async () => {
  const r = await window.nr.marks();
  view.marks = r;
  drawMarks();
  toggleMarks();
});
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
  notice(`Fetching ${it.name}\u2026`);
  const r = await window.nr.pibOpen(it.kind, it.id, view.mode);
  if (r.error) {
    notice(r.error, true);
    return;
  }
  pib.open = { kind: it.kind, id: it.id };
  render(r.view, r.at);
  notice(r.resumed ? `Continued where you left off (${pctOf(r.at)}%), from Pibrary.` : `${it.name}, from Pibrary.`);
  drawPib();
}

async function togglePib(open) {
  const show = typeof open === 'boolean' ? open : $('pib').hidden;
  $('pib').hidden = !show;
  $('pibbtn').setAttribute('aria-expanded', String(show));
  if (!show) return;
  const s = await window.nr.pibState();
  pib.saved = s.saved;
  pib.origin = s.origin;
  if (!$('pib-addr').value) $('pib-addr').value = s.saved ? s.saved.replace(/^http:\/\//, '') : '';
  drawPib();
  if (!pib.origin) ($('pib-addr').value ? $('pib-pass') : $('pib-addr')).focus();
}

$('pibbtn').addEventListener('click', () => togglePib());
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

document.addEventListener('keydown', (ev) => {
  if (!ev.ctrlKey || ev.altKey || ev.metaKey) return;
  const k = ev.key.toLowerCase();
  if (k === 'o') openDialog();
  else if (k === 'd') addMark();
  else if (k === 'b') $('marksbtn').click();
  else if (k === 'l') togglePib();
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
window.nr.marks().then((m) => {
  view.marks = m;
  drawMarks();
});
