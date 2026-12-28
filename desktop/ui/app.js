(function () {
  const $ = (id) => document.getElementById(id);
  const GAP = 6;
  let nodes = [];
  let pages = [];
  let lay = null;
  let editing = null;
  let noticeTimer = 0;
  let drag = null;
  let sizing = false;
  let menuOpen = false;
  let paneSig = '';
  let sideSig = '';

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  function notice(text, bad, stay) {
    const n = $('notice');
    if (!text) {
      if (n.dataset.stay) n.hidden = true;
      return;
    }
    if (stay) n.dataset.stay = '1';
    else delete n.dataset.stay;
    n.textContent = text;
    n.className = bad ? 'notice bad' : 'notice';
    n.hidden = false;
    clearTimeout(noticeTimer);
    if (!stay) noticeTimer = setTimeout(() => { n.hidden = true; }, Math.max(6000, text.length * 60));
  }

  function tabText(label) {
    if (nodes.length > 1) return label;
    const i = String(label).indexOf(' · ');
    return i >= 0 ? label.slice(i + 3) : label;
  }

  function nodeLabel(n) {
    return n.name || n.host;
  }

  function placeRect(e, r) {
    e.style.left = `${r.x}px`;
    e.style.top = `${r.y}px`;
    e.style.width = `${r.w}px`;
    e.style.height = `${r.h}px`;
  }

  function wantsOverlay() {
    return Boolean(drag) || menuOpen || $('dlg').open || $('dlg-name').open || $('dlg-power').open || $('dlg-reset').open || $('dlg-login').open;
  }

  function setOverlay() {
    window.nc.overlay(wantsOverlay());
  }

  function argOf(src) {
    return src.key ? { key: src.key } : { nodeId: src.nodeId, pageId: src.pageId };
  }

  function activate(src, ev) {
    if (ev && (ev.ctrlKey || ev.metaKey)) return window.nc.addNext(argOf(src));
    if (src.key) return window.nc.activateTab(src.key);
    return window.nc.openTab(src.nodeId, src.pageId);
  }

  function startDrag(ev, src) {
    drag = src;
    ev.dataTransfer.effectAllowed = 'move';
    ev.dataTransfer.setData('text/plain', src.key || `${src.nodeId}:${src.pageId}`);
    setTimeout(() => {
      if (drag) setOverlay();
      if (drag && lay) renderPanes();
    }, 0);
  }

  function endDrag() {
    if (!drag) return;
    drag = null;
    sideSig = '';
    setOverlay();
    if (lay) render();
  }

  const SLOT_NAMES = { left: 'Left slot', right: 'Right slot', lower: 'Lower slot' };

  function zoneLabel(id) {
    return SLOT_NAMES[id] || id;
  }

  function closeMenu() {
    if (!menuOpen) return;
    menuOpen = false;
    $('menu').hidden = true;
    setOverlay();
  }

  const EDGE = 8;

  function placeMenu(menu, x, y, up) {
    menu.style.left = '0px';
    menu.style.top = '0px';
    menu.hidden = false;
    const W = window.innerWidth;
    const H = window.innerHeight;
    const w = menu.offsetWidth;
    const h = menu.offsetHeight;
    let left = x;
    if (left + w > W - EDGE) left = x - w;
    left = Math.max(EDGE, Math.min(left, W - EDGE - w));
    let top = up ? y - h : y;
    if (top + h > H - EDGE) top = y - h;
    if (top < EDGE && !up) top = y;
    top = Math.max(EDGE, Math.min(top, H - EDGE - h));
    menu.style.left = `${Math.round(left)}px`;
    menu.style.top = `${Math.round(top)}px`;
  }

  function tabFor(src) {
    if (!lay) return null;
    if (src.key) return lay.tabs.find((t) => t.key === src.key) || null;
    return lay.tabs.find((t) => t.nodeId === src.nodeId && t.pageId === src.pageId) || null;
  }

  function isSingleOnly(src) {
    const t = tabFor(src);
    if (t) return t.singleOnly;
    const p = pages.find((x) => x.id === src.pageId);
    return Boolean(p && p.single);
  }

  function showMenu(ev, src) {
    ev.preventDefault();
    if (!lay) return;
    const menu = $('menu');
    menu.textContent = '';
    const tab = tabFor(src);
    const add = (label, fn) => {
      const b = el('button', 'menu-item', label);
      b.type = 'button';
      b.addEventListener('click', () => {
        closeMenu();
        fn();
      });
      menu.append(b);
    };
    add('Show alone', () => window.nc.showAlone(argOf(src)));
    if (!isSingleOnly(src)) {
      for (const z of lay.zones) {
        if (tab && tab.slot === z.id) continue;
        add(`Put in ${SLOT_NAMES[z.id]}`, () => window.nc.dropTab({ ...argOf(src), slot: z.id }));
      }
    }
    if (tab && tab.slot) add('Take out of its slot', () => window.nc.unslot({ key: tab.key }));
    if (tab) add('Close tab', () => window.nc.closeTab(tab.key));
    placeMenu(menu, ev.clientX, ev.clientY, false);
    menuOpen = true;
    setOverlay();
  }

  function entry(src, label, cls, extra, draggable, key) {
    const li = el('li', `entry ${cls || ''}`.trim());
    const b = el('button', 'entry-main', label);
    b.type = 'button';
    li.draggable = draggable !== false;
    if (key) li.dataset.key = key;
    b.addEventListener('click', (ev) => activate(src, ev));
    li.addEventListener('contextmenu', (ev) => showMenu(ev, src));
    if (li.draggable) {
      li.addEventListener('dragstart', (ev) => startDrag(ev, src));
      li.addEventListener('dragend', endDrag);
    }
    li.append(b);
    if (extra) li.append(extra);
    return li;
  }

  function smallButton(text, title, fn) {
    const x = el('button', 'x', text);
    x.type = 'button';
    x.title = title;
    x.addEventListener('click', (ev) => {
      ev.stopPropagation();
      fn();
    });
    return x;
  }

  function dropTarget(node, onDrop) {
    node.addEventListener('dragenter', (ev) => {
      if (!drag) return;
      ev.preventDefault();
      node.classList.add('over');
    });
    node.addEventListener('dragover', (ev) => {
      if (!drag) return;
      ev.preventDefault();
      ev.dataTransfer.dropEffect = 'move';
      node.classList.add('over');
    });
    node.addEventListener('dragleave', (ev) => {
      if (!node.contains(ev.relatedTarget)) node.classList.remove('over');
    });
    node.addEventListener('drop', (ev) => {
      ev.preventDefault();
      const src = drag;
      node.classList.remove('over');
      endDrag();
      if (src) onDrop(src);
    });
  }

  function cardHead(id, name, cls, count, held, extra) {
    const closed = lay.collapsed.includes(id);
    const head = el('div', 'head');
    const tog = el('button', 'tog');
    tog.type = 'button';
    tog.setAttribute('aria-expanded', String(!closed));
    tog.setAttribute('aria-label', `${closed ? 'Show' : 'Hide'} ${name}`);
    tog.title = closed ? 'Show' : 'Hide';
    tog.textContent = closed ? '▸' : '▾';
    const flip = () => window.nc.toggleCard(id);
    tog.addEventListener('click', flip);
    const title = el('span', `${cls}${closed && held ? ' held' : ''}`, name);
    title.addEventListener('click', flip);
    head.append(tog, title);
    if (closed) head.append(el('span', 'count', count));
    if (extra) head.append(extra);
    return head;
  }

  function countText(n, one, many) {
    return `${n} ${n === 1 ? one : many}`;
  }

  function renderSlots() {
    const box = $('slots-box');
    box.textContent = '';
    if (!lay) return;
    for (const sl of lay.slots) {
      const sec = el('section', `sec slot${lay.view === 'slots' && lay.focus === sl.slot ? ' focus' : ''}`);
      sec.dataset.slot = sl.slot;
      const id = `slot:${sl.slot}`;
      const closed = lay.collapsed.includes(id);
      sec.classList.toggle('closed', closed);
      sec.append(cardHead(id, `${sl.label} slot`, 'title', countText(sl.pages.length, 'page', 'pages'), sl.pages.some((pg) => pg.selected && lay.view === 'slots' && lay.focus === sl.slot)));
      const ul = el('ul', 'entries');
      if (!sl.pages.length) ul.append(el('li', 'hint', 'Drop a page here'));
      for (const pg of sl.pages) {
        const src = { key: pg.key };
        const out = smallButton('×', 'Take out of this slot', () => window.nc.unslot(src));
        ul.append(entry(src, tabText(pg.label), pg.selected ? 'sel' : '', out));
      }
      if (!closed) sec.append(ul);
      dropTarget(sec, (src) => {
        if (closed) window.nc.toggleCard(id);
        window.nc.dropTab({ ...argOf(src), slot: sl.slot });
      });
      box.append(sec);
    }
  }

  function entryClasses(tab, down, p) {
    const c = [];
    if (tab) c.push(tab.shown ? 'sel' : 'open');
    if (tab && tab.idle) c.push('idle');
    if (tab && tab.status === 'failed') c.push('failed');
    if (down) c.push('down');
    return c.join(' ');
  }

  function renderPages() {
    const box = $('pages');
    box.textContent = '';
    if (!nodes.length) {
      box.append(el('div', 'hint', 'Add a node to see its pages.'));
      return;
    }
    for (const n of nodes) {
      const grp = el('div', 'group');
      const edit = el('button', 'btn', 'Edit');
      edit.type = 'button';
      edit.addEventListener('click', async () => {
        nodes = await window.nc.listNodes();
        openDialog(nodes.find((x) => x.id === n.id) || n);
      });
      const ul = el('ul', 'entries');
      const id = `node:${n.id}`;
      const closed = lay ? lay.collapsed.includes(id) : false;
      let count = 0;
      let kept = 0;
      for (const p of pages) {
        if (p.id === 'instmon') continue;
        const key = `${n.id}:${p.id}`;
        const tab = lay && lay.tabs.find((t) => t.key === key);
        if (tab && tab.slot) continue;
        const down = Boolean(lay && lay.down.includes(key));
        if (!tab && down) continue;
        count += 1;
        if (closed && !tab) continue;
        kept += 1;
        const close = tab ? smallButton('×', 'Close this page', () => window.nc.closeTab(tab.key)) : null;
        ul.append(entry({ nodeId: n.id, pageId: p.id }, p.label, entryClasses(tab, down, p), close, !p.single, key));
      }
      if (!count) ul.append(el('li', 'hint', 'Nothing is running on this node.'));
      grp.classList.toggle('closed', closed);
      grp.append(cardHead(id, nodeLabel(n), 'group-name', kept ? `${count - kept} hidden` : countText(count, 'page', 'pages'), false, edit));
      if (!closed || kept) grp.append(ul);
      box.append(grp);
    }
    const lhs = lay ? lay.tabs.filter((t) => t.kind === 'lh' && !t.slot) : [];
    if (lhs.length) {
      const grp = el('div', 'group');
      const closed = lay.collapsed.includes('lh');
      grp.classList.toggle('closed', closed);
      grp.append(cardHead('lh', 'Last Heard', 'group-name', countText(lhs.length, 'panel', 'panels'), lhs.some((t) => t.shown)));
      const ul = el('ul', 'entries');
      for (const lh of lhs) ul.append(entry({ key: lh.key }, lh.label, entryClasses(lh, false, {}), smallButton('×', `Close ${lh.label}`, () => window.nc.closeTab(lh.key)), true, lh.key));
      if (!closed) grp.append(ul);
      box.append(grp);
    }
  }

  function renderFoot() {
    const box = $('side-foot');
    box.textContent = '';
    const p = pages.find((x) => x.id === 'instmon');
    if (!p || !nodes.length) return;
    const ul = el('ul', 'entries');
    for (const n of nodes) {
      const key = `${n.id}:${p.id}`;
      const tab = lay && lay.tabs.find((t) => t.key === key);
      const down = Boolean(lay && lay.down.includes(key));
      const label = nodes.length > 1 ? `${nodeLabel(n)} · ${p.label}` : p.label;
      ul.append(entry({ nodeId: n.id, pageId: p.id }, label, entryClasses(tab, down, p), null, false, key));
    }
    box.append(ul);
  }

  function renderSplits() {
    const list = lay ? lay.splits : [];
    $('splits-box').hidden = list.length === 0;
    const closed = lay ? lay.collapsed.includes('splits') : false;
    const head = $('splits-head');
    head.textContent = '';
    if (lay) head.append(cardHead('splits', 'Saved splits', 'title', countText(list.length, 'split', 'splits'), false));
    const ul = $('splits');
    ul.textContent = '';
    ul.hidden = closed;
    for (const sp of closed ? [] : list) {
      const li = el('li', 'split-row');
      const b = el('button', 'split-name', sp.name);
      b.type = 'button';
      b.title = `Show ${sp.count} pages together`;
      b.addEventListener('click', async () => {
        const r = await window.nc.applySplit(sp.id);
        if (r.error) notice(r.error, true);
      });
      const x = el('button', 'x', '×');
      x.type = 'button';
      x.title = 'Delete this saved split';
      x.addEventListener('click', () => window.nc.removeSplit(sp.id));
      li.append(b, x);
      ul.append(li);
    }
  }

  function renderTitle() {
    const box = $('title');
    box.textContent = '';
    const t = lay && lay.tabs.find((x) => x.focused);
    if (!t) {
      box.append(el('span', 'title-text muted', 'Pick a page from the list'));
      return;
    }
    box.append(el('span', `dot ${t.status}${t.idle ? ' idle' : ''}`));
    const via = t.via === 'away' ? ' (away)' : t.via === 'lan' ? ' (LAN address)' : '';
    box.append(el('span', 'title-text', `${t.label}${via}`));
    if (t.zoom && t.zoom !== 1) {
      const chip = el('button', 'zoom-chip', `${Math.round(t.zoom * 100)}%`);
      chip.type = 'button';
      chip.title = 'This page is scaled to fit its pane. Click to fit it again (Ctrl+0).';
      chip.addEventListener('click', () => window.nc.zoomTab({ key: t.key, op: 'fit' }));
      box.append(chip);
    }
  }

  function renderControls() {
    if (!lay) return;
    for (const b of $('views').querySelectorAll('button')) {
      const v = b.dataset.view;
      b.classList.toggle('on', lay.view === v);
      b.disabled = v === 'slots' ? !lay.canSplit : !lay.tabs.length;
    }
    $('save-split').disabled = !lay.canSave;
    $('reload').disabled = !lay.tabs.length;
    const t = lay.tabs.find((x) => x.focused);
    $('login').hidden = !(t && t.out);
  }

  function failPanel(pane) {
    const e = pane.error;
    const key = pane.key;
    const box = el('div', 'pane-msg');
    placeRect(box, pane.view);
    box.append(el('h2', '', `Could not open ${pane.label || 'the page'}`));
    box.append(el('p', '', e.message || 'The page did not load.'));
    if (e.cert) box.append(el('p', 'mono', `This node's certificate is not trusted. SHA-256 ${e.cert.fingerprint}`));
    const row = el('div', 'row');
    if (e.cert) {
      const trust = el('button', 'primary', 'Trust this certificate');
      trust.type = 'button';
      trust.addEventListener('click', async () => {
        const r = await window.nc.trustCert(e.nodeId, e.cert.raw);
        if (r.error) return notice(r.error, true);
        takeNodes(r.nodes);
      });
      row.append(trust);
    }
    const retry = el('button', '', 'Try again');
    retry.type = 'button';
    retry.addEventListener('click', () => window.nc.reloadTab(key));
    row.append(retry);
    if (e.restart) {
      const again = el('button', 'primary', 'Restart app');
      again.type = 'button';
      again.addEventListener('click', () => window.nc.restartApp());
      row.append(again);
    }
    box.append(row);
    return box;
  }

  function dividerValue(axis, m) {
    const first = lay.panes[0].rect;
    if (axis === 'x') {
      const total = first.w + GAP + lay.panes[1].rect.w;
      return (m.clientX - first.x - GAP / 2) / (total - GAP);
    }
    const low = lay.panes[lay.panes.length - 1].rect;
    const bottom = low.y + low.h;
    return (bottom - m.clientY - GAP / 2) / (bottom - first.y - GAP);
  }

  function startDivider(ev, divider, axis) {
    ev.preventDefault();
    const send = axis === 'x' ? window.nc.setRatio : window.nc.setLow;
    divider.classList.add('drag');
    divider.setPointerCapture(ev.pointerId);
    sizing = true;
    let queued = null;
    const flush = () => {
      if (queued === null) return;
      send(queued);
      queued = null;
    };
    const move = (m) => {
      if (queued === null) requestAnimationFrame(flush);
      queued = dividerValue(axis, m);
    };
    const stop = () => {
      divider.removeEventListener('pointermove', move);
      divider.removeEventListener('lostpointercapture', stop);
      divider.classList.remove('drag');
      flush();
      sizing = false;
      renderPanes();
    };
    divider.addEventListener('pointermove', move);
    divider.addEventListener('lostpointercapture', stop);
  }

  function strip(pane, i) {
    const s = el('div', `pane-strip${lay.focus === pane.slot ? ' focus' : ''}`);
    placeRect(s, { x: pane.rect.x, y: pane.rect.y, w: pane.rect.w, h: lay.grid.strip });
    s.dataset.strip = String(i);
    s.append(el('span', 'strip-slot', SLOT_NAMES[pane.slot] ? SLOT_NAMES[pane.slot].replace(' slot', '') : ''));
    const stack = el('div', 'strip-stack');
    if (pane.stack.length > 1) {
      for (const item of pane.stack) {
        const b = el('button', item.selected ? 'on' : '', item.label);
        b.type = 'button';
        b.addEventListener('click', (ev) => {
          ev.stopPropagation();
          window.nc.activateTab(item.key);
        });
        stack.append(b);
      }
    } else {
      stack.append(el('span', 'strip-title', tabText(pane.label)));
    }
    s.append(stack);
    const zoom = el('div', 'zoom');
    const zm = el('button', '', '−');
    zm.type = 'button';
    zm.title = 'Smaller (Ctrl+minus)';
    zm.addEventListener('click', (ev) => {
      ev.stopPropagation();
      window.nc.zoomTab({ key: pane.key, op: 'out' });
    });
    const zp = el('button', '', '+');
    zp.type = 'button';
    zp.title = 'Bigger (Ctrl+plus)';
    zp.addEventListener('click', (ev) => {
      ev.stopPropagation();
      window.nc.zoomTab({ key: pane.key, op: 'in' });
    });
    const zf = el('button', `zoom-pct${pane.zoomSet ? ' set' : ''}`, `${Math.round(pane.zoom * 100)}%`);
    zf.type = 'button';
    zf.title = pane.zoomSet ? 'Fit the pane again (Ctrl+0)' : 'Scaled to fit the pane. Click to keep this size.';
    zf.addEventListener('click', (ev) => {
      ev.stopPropagation();
      window.nc.zoomTab({ key: pane.key, op: pane.zoomSet ? 'fit' : 'keep' });
    });
    zoom.append(zm, zf, zp);
    s.append(zoom);
    const alone = el('button', '', 'Alone');
    alone.type = 'button';
    alone.title = 'Show this page by itself, with its own title bar (Log Out and the version are there)';
    alone.addEventListener('click', (ev) => {
      ev.stopPropagation();
      window.nc.showAlone({ key: pane.key });
    });
    const out = el('button', '', 'Out');
    out.type = 'button';
    out.title = 'Take this page out of its slot';
    out.addEventListener('click', (ev) => {
      ev.stopPropagation();
      window.nc.unslot({ key: pane.key });
    });
    s.append(alone, out);
    s.addEventListener('click', () => window.nc.focusSlot(pane.slot));
    return s;
  }

  function zoneLayer(box) {
    for (const z of lay.zones) {
      const d = el('div', 'zone');
      placeRect(d, z.rect);
      d.dataset.zone = z.id;
      d.append(el('span', 'zone-label', zoneLabel(z.id)));
      d.addEventListener('dragenter', (ev) => {
        ev.preventDefault();
        d.classList.add('over');
      });
      d.addEventListener('dragover', (ev) => {
        ev.preventDefault();
        ev.dataTransfer.dropEffect = 'move';
        d.classList.add('over');
      });
      d.addEventListener('dragleave', () => d.classList.remove('over'));
      d.addEventListener('drop', (ev) => {
        ev.preventDefault();
        const src = drag;
        endDrag();
        if (src) window.nc.dropTab({ ...argOf(src), slot: z.id });
      });
      box.append(d);
    }
  }

  function sigOf() {
    return JSON.stringify([lay.view, lay.overlay, Boolean(drag), lay.dividers.length, lay.focus, lay.strips, lay.panes.map((p) => [p.slot, p.status, p.key, p.label, p.error && p.error.message, p.zoom, p.zoomSet, p.stack.map((x) => `${x.key}:${x.selected}`)])]);
  }

  function positionPanes() {
    for (const c of $('panes').children) {
      if (c.dataset.empty !== undefined) {
        const a = lay.zones;
        placeRect(c, { x: a[0].rect.x, y: a[0].rect.y, w: a[2].rect.w, h: a[0].rect.h + a[2].rect.h });
      } else if (c.dataset.divider !== undefined) placeRect(c, lay.dividers[Number(c.dataset.divider)].rect);
      else if (c.dataset.strip !== undefined) placeRect(c, { x: lay.panes[Number(c.dataset.strip)].rect.x, y: lay.panes[Number(c.dataset.strip)].rect.y, w: lay.panes[Number(c.dataset.strip)].rect.w, h: lay.grid.strip });
      else if (c.dataset.pane !== undefined) placeRect(c, lay.panes[Number(c.dataset.pane)].view);
      else if (c.dataset.zone !== undefined) placeRect(c, lay.zones.find((z) => z.id === c.dataset.zone).rect);
    }
  }

  function renderPanes() {
    const sig = sigOf();
    if (sizing && !drag && lay.dividers.length === $('panes').querySelectorAll('.divider').length) {
      positionPanes();
      return;
    }
    sizing = false;
    if (sig === paneSig) {
      positionPanes();
      return;
    }
    paneSig = sig;
    const box = $('panes');
    box.textContent = '';
    if (drag) {
      zoneLayer(box);
      return;
    }
    if (lay.overlay) return;
    if (!lay.panes.length) {
      const a = lay.zones;
      const m = el('div', 'pane-msg');
      placeRect(m, { x: a[0].rect.x, y: a[0].rect.y, w: a[2].rect.w, h: a[0].rect.h + a[2].rect.h });
      m.append(el('p', '', 'Add a node with the button at the bottom left, then open a page from the list. Drag a page into the Left, Right or Lower slot, or onto this area, to show pages together.'));
      m.dataset.empty = '1';
      box.append(m);
    }
    lay.panes.forEach((pane, i) => {
      if (lay.strips && pane.key) box.append(strip(pane, i));
      if (pane.status === 'ok') return;
      let m;
      if (pane.status === 'failed') {
        m = failPanel(pane);
      } else {
        m = el('div', 'pane-msg');
        placeRect(m, pane.view);
        m.append(el('p', '', 'Connecting…'));
      }
      m.dataset.pane = String(i);
      box.append(m);
    });
    lay.dividers.forEach((dv, i) => {
      const cols = dv.axis === 'x';
      const d = el('div', cols ? 'divider cols' : 'divider rows');
      placeRect(d, dv.rect);
      d.dataset.divider = String(i);
      d.title = cols ? 'Drag to set the width of the Left and Right slots. Double-click for equal halves.' : 'Drag to set the height of the Lower slot. Double-click for half and half.';
      d.addEventListener('pointerdown', (ev) => {
        if (ev.button === 0) startDivider(ev, d, dv.axis);
      });
      d.addEventListener('dblclick', () => (cols ? window.nc.setRatio(0.5) : window.nc.setLow(0.5)));
      box.append(d);
    });
  }

  function sideSigOf() {
    return JSON.stringify([
      lay.view,
      lay.focus,
      lay.slots,
      lay.collapsed,
      lay.down,
      lay.splits,
      lay.tabs.map((t) => [t.key, t.slot, t.shown, t.idle, t.status]),
      nodes.map((n) => [n.id, n.name, n.host]),
    ]);
  }

  function render() {
    $('restart').hidden = !lay.restart;
    renderTitle();
    renderControls();
    const sig = sideSigOf();
    if (sig !== sideSig) {
      sideSig = sig;
      renderSlots();
      renderPages();
      renderFoot();
      renderSplits();
    }
    renderPanes();
  }

  function takeNodes(list) {
    nodes = list;
    sideSig = '';
    paneSig = '';
    if (lay && !drag && !menuOpen) render();
  }

  function onLayout(next) {
    lay = next;
    const root = document.documentElement.style;
    root.setProperty('--sidebar', `${lay.grid.sidebar}px`);
    root.setProperty('--header', `${lay.grid.header}px`);
    if (drag || menuOpen) {
      renderPanes();
      return;
    }
    render();
  }

  function buildPortInputs() {
    const box = $('f-ports');
    box.textContent = '';
    for (const p of pages) {
      const label = el('label', '', `${p.label} port`);
      const input = el('input');
      input.id = `f-port-${p.id}`;
      input.type = 'number';
      input.min = '1';
      input.max = '65535';
      label.append(input);
      box.append(label);
    }
  }

  function awayText(n) {
    if (!n || !n.awayHost) return '';
    const host = n.awayHost.includes(':') ? `[${n.awayHost}]` : n.awayHost;
    return `${n.awayHttps ? 'https' : 'http'}://${host}${n.awayPort === (n.awayHttps ? 443 : 80) ? '' : `:${n.awayPort}`}`;
  }

  function dialogError(text) {
    $('f-error').textContent = text;
    $('f-error').hidden = !text;
    if (text) $('dlg').scrollTop = $('dlg').scrollHeight;
  }

  async function once(button, fn) {
    if (button.disabled) return;
    button.disabled = true;
    try {
      await fn();
    } catch {
      notice('That did not work. See diagnostics.log.', true);
    } finally {
      button.disabled = false;
    }
  }

  function openDialog(n) {
    $('dlg-title').textContent = n ? 'Edit node' : 'Add node';
    $('f-name').value = n ? n.name : '';
    $('f-host').value = n ? n.host : '';
    $('f-https').checked = n ? n.https : false;
    for (const p of pages) $(`f-port-${p.id}`).value = n ? n.ports[p.id] : p.port;
    $('f-away').value = awayText(n);
    $('f-lan').value = n ? n.lanIp : '';
    const learned = n ? Object.entries(n.schemes || {}) : [];
    $('f-scheme-row').hidden = !learned.length;
    $('f-schemes').textContent = learned.map(([id, v]) => `${(pages.find((p) => p.id === id) || { label: id }).label} on ${v}`).join(' · ');
    const pins = n ? n.pins : [];
    $('f-pin-row').hidden = !pins.length;
    $('f-pin').textContent = pins.map((p) => `${p.slice(0, 8).toUpperCase()}…`).join('  ');
    $('f-login-row').hidden = true;
    if (n) showSaved(n.id);
    $('f-delete').hidden = !n;
    $('f-delete').textContent = 'Delete';
    dialogError('');
    editing = n ? { ...n } : null;
    $('dlg').showModal();
    setOverlay();
    $('f-name').focus();
  }

  async function showSaved(id) {
    const i = await window.nc.loginInfo(id);
    if (editing && editing.id === id) $('f-login-row').hidden = !(i && i.saved);
  }

  async function forgetSaved() {
    if (!editing) return;
    const r = await window.nc.forgetLogin(editing.id);
    if (r && r.ok) $('f-login-row').hidden = true;
    else dialogError('The saved password could not be removed. See diagnostics.log.');
  }

  let loginNode = '';

  async function loginClick() {
    const t = lay && lay.tabs.find((x) => x.focused);
    if (!t) return;
    const r = await window.nc.logIn({ nodeId: t.nodeId });
    if (r.ask) openLogin(t.nodeId, r.text);
    else notice(r.text, r.bad);
  }

  async function openLogin(nodeId, text) {
    const n = nodes.find((x) => x.id === nodeId);
    if (!n || $('dlg-login').open) return;
    loginNode = nodeId;
    const i = await window.nc.loginInfo(nodeId);
    $('l-title').textContent = `Log in to ${nodeLabel(n)}`;
    $('l-pw').value = '';
    $('l-keep').checked = Boolean(i && i.saved);
    $('l-status').hidden = true;
    loginError(text);
    $('dlg-login').showModal();
    setOverlay();
    $('l-pw').focus();
  }

  function loginError(text) {
    $('l-error').textContent = text || '';
    $('l-error').hidden = !text;
  }

  function closeLogin() {
    $('dlg-login').close();
  }

  function loginClosed() {
    loginNode = '';
    $('l-pw').value = '';
    setOverlay();
  }

  function sendLogin(ev) {
    ev.preventDefault();
    once($('l-go'), logInNow);
  }

  async function logInNow() {
    const nodeId = loginNode;
    loginError('');
    $('l-status').textContent = 'Logging in\u2026';
    $('l-status').hidden = false;
    const r = await window.nc.logIn({ nodeId, password: $('l-pw').value, remember: $('l-keep').checked });
    if (loginNode !== nodeId) {
      notice(r.text, r.bad);
      return;
    }
    $('l-status').hidden = true;
    if (r.ask || !r.ok) {
      loginError(r.text);
      $('l-pw').select();
      return;
    }
    closeLogin();
    notice(r.text, r.bad);
  }

  function closeDialog() {
    $('dlg').close();
    setOverlay();
  }

  function saveDialog(ev) {
    ev.preventDefault();
    once($('f-save'), saveNode);
  }

  async function saveNode() {
    const raw = {
      id: editing ? editing.id : undefined,
      name: $('f-name').value,
      host: $('f-host').value,
      https: $('f-https').checked,
      ports: {},
      awayHost: $('f-away').value,
      lanIp: $('f-lan').value,
      pins: editing ? editing.pins : [],
      schemes: editing ? editing.schemes : {},
    };
    for (const p of pages) raw.ports[p.id] = $(`f-port-${p.id}`).value;
    const r = await window.nc.saveNode(raw);
    if (r.error) {
      dialogError(r.error);
      return;
    }
    takeNodes(r.nodes);
    closeDialog();
    if (r.saved !== false) notice(r.forgot ? 'Node saved. Its saved password was removed, because the address changed.' : 'Node saved.');
  }

  function askRemove() {
    if (!editing) return;
    if ($('f-delete').textContent === 'Delete') {
      const lost = (lay ? lay.splits : []).filter((s) => s.nodes.includes(editing.id)).map((s) => s.name);
      const more = lost.length ? ` The saved ${lost.length === 1 ? 'split' : 'splits'} that use it (${lost.join(', ')}) ${lost.length === 1 ? 'goes' : 'go'} too.` : '';
      $('f-delete').textContent = 'Delete for good';
      dialogError(`Delete ${nodeLabel(editing)}, with its log-ins, saved password and trusted certificates?${more} Press Delete for good.`);
      return;
    }
    once($('f-delete'), removeNode);
  }

  async function removeNode() {
    const r = await window.nc.removeNode(editing.id);
    if (!r || r.error) {
      dialogError((r && r.error) || 'The node could not be deleted.');
      return;
    }
    takeNodes(r.nodes || nodes);
    closeDialog();
    if (r.saved !== false) notice('Node deleted.');
  }

  const mb = (n) => (n / 1e6).toFixed(0);
  let updateState = null;

  function renderUpdate(u, first) {
    if (!u) return;
    const was = updateState;
    updateState = u;
    const busy = ['looking', 'downloading', 'checking-file'].includes(u.state);
    const pct = u.size ? Math.min(100, Math.floor((u.got / u.size) * 100)) : 0;
    const texts = {
      looking: 'Looking for a newer version\u2026',
      downloading: `Getting version ${u.version}: ${pct}%`,
      'checking-file': 'Checking the download\u2026',
      ready: `Version ${u.version} is in place. Restart to use it. Your nodes, pages and log-ins stay.${u.note ? ` ${u.note}` : ''}`,
      stopped: u.size ? `Stopped at ${pct}%. Press Update to carry on from there.` : '',
      failed: u.text,
    };
    const text = texts[u.state] || '';
    $('update').hidden = !u.available;
    $('update').disabled = busy;
    $('update').textContent = u.state === 'ready' ? 'Restart to update' : 'Update';
    $('update-box').hidden = !text;
    $('update-box').className = `notice update${u.state === 'failed' ? ' bad' : ''}${u.state === 'ready' ? ' done' : ''}`;
    $('update-text').textContent = text;
    const meter = busy || (u.size > 0 && u.state !== 'ready');
    $('update-meter').hidden = !meter;
    const fill = u.state === 'checking-file' ? 100 : pct;
    $('update-meter').setAttribute('aria-valuenow', fill);
    $('update-fill').style.width = `${fill}%`;
    $('update-size').hidden = !u.size;
    $('update-size').textContent = u.size ? `${mb(u.got)} of ${mb(u.size)} MB${u.waiting ? '. No connection, trying again\u2026' : ''}` : '';
    $('update-restart').hidden = u.state !== 'ready';
    $('update-again').hidden = u.state !== 'failed';
    $('update-stop').hidden = !['looking', 'downloading'].includes(u.state);
    $('update-close').hidden = busy;
    $('update-close').textContent = u.state === 'ready' ? 'Later' : 'Close';
    if (first === true) return;
    if (u.state === 'newest') notice(`This is the newest version (${u.version}).`);
    if (u.state === 'ready' && (!was || was.state !== 'ready')) showLauncher();
  }

  function updateClick() {
    $('notice').hidden = true;
    if (updateState && updateState.state === 'ready') $('update-box').hidden = false;
    else window.nc.startUpdate();
  }

  const POWER = {
    quit: { label: 'Close Node Controller', title: 'Close', go: 'Close', text: 'Close Node Controller Desktop? Your open pages come back the next time it starts.' },
    logout: { label: 'Log out', title: 'Log out', go: 'Log out', text: 'Log out of this computer? Node Controller closes first. Other programs that are open are closed without asking to save.' },
    reboot: { label: 'Restart computer', title: 'Restart', go: 'Restart', text: 'Restart this computer? Node Controller closes first.' },
    poweroff: { label: 'Shut down computer', title: 'Shut down', go: 'Shut down', text: 'Shut down this computer? Node Controller closes first.' },
  };
  let powerChoices = ['quit'];
  let powerAction = '';

  function showPowerMenu() {
    if (menuOpen) {
      closeMenu();
      return;
    }
    const menu = $('menu');
    menu.textContent = '';
    for (const a of powerChoices) {
      const b = el('button', 'menu-item', POWER[a].label);
      b.type = 'button';
      b.dataset.power = a;
      b.addEventListener('click', () => {
        closeMenu();
        openPowerDialog(a);
      });
      menu.append(b);
    }
    const r = $('power').getBoundingClientRect();
    placeMenu(menu, r.left, r.top - 4, true);
    menuOpen = true;
    setOverlay();
  }

  function openPowerDialog(action) {
    powerAction = action;
    const p = POWER[action];
    $('p-title').textContent = p.title;
    $('p-text').textContent = p.text;
    $('p-go').textContent = p.go;
    $('p-go').disabled = false;
    $('p-error').hidden = true;
    $('dlg-power').showModal();
    setOverlay();
    $('p-cancel').focus();
  }

  function closePowerDialog() {
    $('dlg-power').close();
    setOverlay();
  }

  async function goPower(ev) {
    ev.preventDefault();
    const action = powerAction;
    if (!action) return;
    $('p-go').disabled = true;
    $('p-error').hidden = true;
    if (action !== 'quit') {
      $('p-text').textContent = 'Asking the computer. It may ask for a password in its own window.';
    }
    const r = await window.nc.power(action);
    if (r && r.error) {
      if (!$('dlg-power').open || powerAction !== action) {
        notice(`${POWER[action].go}: the computer said no: ${r.error}`, true);
        return;
      }
      $('p-text').textContent = POWER[action].text;
      $('p-error').textContent = `The computer said no: ${r.error}`;
      $('p-error').hidden = false;
      $('p-go').disabled = false;
    }
  }

  function openResetDialog() {
    window.nc.resetAsked();
    if ($('dlg-reset').open) return;
    closeMenu();
    endDrag();
    $('r-go').disabled = false;
    $('dlg-reset').showModal();
    setOverlay();
    $('r-cancel').focus();
  }

  function closeResetDialog() {
    $('dlg-reset').close();
    setOverlay();
  }

  function goReset(ev) {
    ev.preventDefault();
    $('r-go').disabled = true;
    window.nc.resetPages();
  }

  function openNameDialog() {
    $('n-name').value = '';
    $('n-error').hidden = true;
    $('dlg-name').showModal();
    setOverlay();
    $('n-name').focus();
  }

  function closeNameDialog() {
    $('dlg-name').close();
    setOverlay();
  }

  function saveName(ev) {
    ev.preventDefault();
    once($('n-save'), saveSplit);
  }

  async function saveSplit() {
    const r = await window.nc.saveSplit($('n-name').value);
    if (r.error) {
      $('n-error').textContent = r.error;
      $('n-error').hidden = false;
      return;
    }
    closeNameDialog();
    if (r.saved !== false) notice('Split saved.');
  }

  let launcher = null;

  function renderLauncher() {
    const b = $('launcher');
    if (!launcher || !launcher.available) {
      b.hidden = true;
      return;
    }
    b.hidden = false;
    if (!launcher.installed) {
      b.textContent = 'Add to menu';
      b.title = 'Add Node Controller Desktop to the app menu and the desktop';
    } else if (!launcher.fromInstalled) {
      b.textContent = 'Update menu copy';
      b.title = `Replace the copy the menu starts (${launcher.installedVersion || 'unknown version'}) with this one`;
    } else {
      b.textContent = 'Remove from menu';
      b.title = 'Take Node Controller Desktop out of the app menu and off the desktop';
    }
  }

  async function showLauncher() {
    launcher = await window.nc.launcherStatus();
    renderLauncher();
  }

  async function launcherClick() {
    if (!launcher) return;
    const removing = launcher.installed && launcher.fromInstalled;
    const r = removing ? await window.nc.removeLauncher() : await window.nc.addLauncher();
    if (r.error) return notice(r.error, true);
    launcher = r.status;
    renderLauncher();
    if (removing && launcher && launcher.installed) notice('Some of it could not be removed. See the files under ~/.local/share.', true);
    else if (removing) notice('Removed from the app menu and the desktop.');
    else notice(r.shortcut ? 'Added to the app menu and the desktop.' : 'Added to the app menu.');
  }

  async function init() {
    const info = await window.nc.info();
    pages = info.pages;
    $('ver').textContent = `Version ${info.version}`;
    nodes = await window.nc.listNodes();
    buildPortInputs();
    $('add').addEventListener('click', () => openDialog(null));
    $('update').addEventListener('click', updateClick);
    $('update-again').addEventListener('click', updateClick);
    $('update-stop').addEventListener('click', () => window.nc.stopUpdate());
    $('update-close').addEventListener('click', () => { $('update-box').hidden = true; });
    $('update-restart').addEventListener('click', () => window.nc.restartApp());
    window.nc.onUpdate(renderUpdate);
    renderUpdate(await window.nc.updateStatus(), true);
    $('reload').addEventListener('click', () => {
      const t = lay && lay.tabs.find((x) => x.focused);
      if (t) window.nc.reloadTab(t.key);
    });
    $('login').addEventListener('click', () => once($('login'), loginClick));
    $('l-cancel').addEventListener('click', closeLogin);
    $('dlg-login').addEventListener('close', loginClosed);
    $('form-login').addEventListener('submit', sendLogin);
    $('f-login-forget').addEventListener('click', () => once($('f-login-forget'), forgetSaved));
    $('reset').addEventListener('click', openResetDialog);
    $('r-cancel').addEventListener('click', closeResetDialog);
    $('r-restart').addEventListener('click', () => window.nc.restartApp());
    $('dlg-reset').addEventListener('close', setOverlay);
    $('form-reset').addEventListener('submit', goReset);
    window.nc.onAskReset(openResetDialog);
    $('save-split').addEventListener('click', openNameDialog);
    $('restart-now').addEventListener('click', () => window.nc.restartApp());
    $('launcher').addEventListener('click', () => once($('launcher'), launcherClick));
    await showLauncher();
    for (const b of $('views').querySelectorAll('button')) b.addEventListener('click', () => window.nc.setView(b.dataset.view));
    $('f-cancel').addEventListener('click', closeDialog);
    $('dlg').addEventListener('close', setOverlay);
    $('form').addEventListener('submit', saveDialog);
    $('f-delete').addEventListener('click', askRemove);
    $('f-scheme-clear').addEventListener('click', () => {
      if (editing) editing.schemes = {};
      $('f-scheme-row').hidden = true;
    });
    $('f-pin-clear').addEventListener('click', () => {
      if (editing) editing.pins = [];
      $('f-pin-row').hidden = true;
    });
    $('n-cancel').addEventListener('click', closeNameDialog);
    $('dlg-name').addEventListener('close', setOverlay);
    $('form-name').addEventListener('submit', saveName);
    powerChoices = (await window.nc.powerChoices()).filter((a) => POWER[a]);
    if (!powerChoices.length) powerChoices = ['quit'];
    $('power').addEventListener('click', showPowerMenu);
    $('p-cancel').addEventListener('click', closePowerDialog);
    $('dlg-power').addEventListener('close', setOverlay);
    $('form-power').addEventListener('submit', goPower);
    document.addEventListener('mousedown', (ev) => {
      endDrag();
      if (menuOpen && !$('menu').contains(ev.target) && ev.target !== $('power')) closeMenu();
    });
    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape') {
        closeMenu();
        endDrag();
      }
    });
    document.addEventListener('dragend', endDrag);
    document.addEventListener('drop', () => setTimeout(endDrag, 0));
    window.addEventListener('blur', closeMenu);
    dropTarget($('side-mid'), (src) => {
      const t = tabFor(src);
      if (t && t.slot) window.nc.unslot({ key: t.key });
      else if (!t) window.nc.showAlone(argOf(src));
    });
    window.nc.onLayout(onLayout);
    window.nc.onNotice((n) => {
      notice(n.text, n.bad, n.stay);
      if ($('dlg-login').open && !$('l-status').hidden) $('l-status').textContent = n.stay ? n.text : 'Logging in\u2026';
    });
    onLayout(await window.nc.getLayout());
  }

  init();
})();
