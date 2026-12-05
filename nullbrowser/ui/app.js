(function () {
  const $ = (id) => document.getElementById(id);
  let editing = false;
  let askId = 0;
  let leaveId = 0;
  let extId = 0;
  let bmOpen = false;
  let fastJsNow = false;
  let lineNow = { mode: 'off', images: true, saveData: false, readAhead: false, shotWindow: false };
  let clipOn = false;
  const NEXT_MODE = { auto: 'on', on: 'off', off: 'auto' };
  const MODE_LABEL = { auto: 'Slow: Auto', on: 'Slow: On', off: 'Slow: Off' };

  function renderLine(l) {
    lineNow = l;
    $('ls-mode').textContent = MODE_LABEL[l.mode] || 'Slow: Off';
    $('ls-images').textContent = l.images ? 'Images: On' : 'Images: Off';
    $('ls-save').textContent = l.saveData ? 'Save-Data: On' : 'Save-Data: Off';
    $('ls-ahead').textContent = l.readAhead ? 'Read ahead: On' : 'Read ahead: Off';
    $('ls-shotwin').textContent = l.shotWindow ? 'Include toolbar: On' : 'Include toolbar: Off';
    const loading = Boolean(l.active && (l.busy || l.retrying));
    show($('linebar'), loading || Boolean(l.ahead));
    const parts = [];
    if (loading) {
      parts.push('Slow line');
      if (l.retrying) parts.push('the line dropped, trying again');
      if (l.total) parts.push(`image ${Math.min(l.done + 1, l.total)} of ${l.total}, in viewing order`);
      if (l.rate) parts.push(l.rate);
    }
    if (l.ahead) parts.push(l.ahead);
    $('linebar-text').textContent = parts.join(' \u00b7 ');
    show($('ls-stop'), loading);
    return loading || l.ahead ? 1 : 0;
  }

  function renderGates(g) {
    clipOn = Boolean(g.clip);
    $('clipbtn').textContent = g.clip ? 'Clipboard: On' : 'Clipboard: Off';
    $('linksbtn').textContent = g.links ? 'Links: On' : 'Links: Off';
    $('clipbtn').classList.toggle('on', Boolean(g.clip));
    $('linksbtn').classList.toggle('on', Boolean(g.links));
    const on = Boolean(g.clip || g.links);
    show($('gatebar'), on);
    const parts = [];
    if (g.clip) parts.push('Clipboard is on: copy or cut, then paste. It turns off after the paste.');
    if (g.links) parts.push('Links are on: follow one link. It turns off after that.');
    $('gate-text').textContent = parts.join(' ');
    return on ? 1 : 0;
  }

  function renderBookmarks(list) {
    const ul = $('bm-list');
    ul.textContent = '';
    for (const b of list) {
      const li = document.createElement('li');
      const link = document.createElement('button');
      link.type = 'button';
      link.className = 'bm-link';
      link.title = b.url;
      link.textContent = b.title || b.url;
      link.addEventListener('click', () => {
        bmOpen = false;
        show($('bm-panel'), false);
        go(b.url);
      });
      const rm = document.createElement('button');
      rm.type = 'button';
      rm.className = 'bm-remove';
      rm.setAttribute('aria-label', `Remove ${b.title || b.url}`);
      rm.textContent = '✕';
      rm.addEventListener('click', (ev) => {
        ev.stopPropagation();
        window.nb.removeBookmark(b.id);
      });
      li.appendChild(link);
      li.appendChild(rm);
      ul.appendChild(li);
    }
    show($('bm-empty'), list.length === 0);
    $('bm').textContent = list.length ? `★ ${list.length}` : '☆';
  }

  function renderTabs(tabs) {
    const strip = $('tabstrip');
    const list = tabs || [];
    show(strip, list.length > 1);
    strip.textContent = '';
    if (list.length < 2) return;
    for (const t of list) {
      const box = document.createElement('div');
      box.className = 'tab' + (t.active ? ' active' : '') + (t.image ? ' image' : '');
      box.setAttribute('role', 'tab');
      box.setAttribute('aria-selected', t.active ? 'true' : 'false');
      const name = document.createElement('button');
      name.type = 'button';
      name.className = 'tab-name';
      name.title = t.full || t.label;
      name.textContent = t.loading ? `\u2026 ${t.label}` : t.label;
      name.addEventListener('click', () => window.nb.tabSwitch(t.id));
      const x = document.createElement('button');
      x.type = 'button';
      x.className = 'tab-x';
      x.setAttribute('aria-label', `Close ${t.label}`);
      x.textContent = '\u2715';
      x.addEventListener('click', () => window.nb.tabClose(t.id));
      box.appendChild(name);
      box.appendChild(x);
      strip.appendChild(box);
    }
    const add = document.createElement('button');
    add.type = 'button';
    add.className = 'tab-new';
    add.title = 'New blank tab';
    add.setAttribute('aria-label', 'New tab');
    add.textContent = '+';
    add.addEventListener('click', () => window.nb.tabNew());
    strip.appendChild(add);
  }

  function show(el, on) {
    el.hidden = !on;
  }

  function render(s) {
    if (!s) return;
    $('back').disabled = !s.canBack;
    $('forward').disabled = !s.canForward;
    $('reload').textContent = s.loading ? '✕' : '⟳';
    $('reload').title = s.loading ? 'Stop (Esc)' : 'Reload (Ctrl+R)';
    if (!editing) $('addr').value = s.error && s.error.url ? s.error.url : s.url;
    const sec = $('sec');
    if (s.url && s.secure) {
      sec.textContent = 'Secure';
      sec.className = 'sec ok';
      show(sec, true);
    } else if (s.url && s.insecure) {
      sec.textContent = 'Not secure';
      sec.className = 'sec bad';
      show(sec, true);
    } else {
      show(sec, false);
    }
    document.title = s.title ? `${s.title} - Null Browser` : 'Null Browser';
    show($('notice'), Boolean(s.notice));
    $('notice').textContent = s.notice || '';
    askId = s.ask ? s.ask.id : 0;
    show($('ask'), Boolean(s.ask));
    if (s.ask) {
      $('ask-text').textContent = s.ask.text;
    }
    show($('popbar'), Boolean(s.popup));
    $('pop-text').textContent = s.popup ? `A pop-up from ${s.popup} was blocked.` : '';
    fastJsNow = Boolean(s.fastJs);
    $('fastjs').textContent = s.fastJs ? 'JIT: On' : 'JIT: Off';
    $('fastjs').title = s.fastJs
      ? 'Faster JavaScript is on for this run. Turning it off restarts Null Browser.'
      : 'Turn on faster JavaScript (restarts Null Browser now; off again next time you start it).';
    leaveId = s.leave ? s.leave.id : 0;
    show($('leavebar'), Boolean(s.leave));
    extId = s.ext ? s.ext.id : 0;
    show($('extbar'), Boolean(s.ext));
    if (s.ext) $('ext-text').textContent = `Another app asks to open ${s.ext.host}: ${s.ext.url}`;
    if (s.leave) $('leave-text').textContent = s.leave.text;
    const jsAsking = s.jsAsk !== null && s.jsAsk !== undefined;
    show($('jsbar'), jsAsking);
    if (jsAsking) {
      $('jsbar-text').textContent = s.jsAsk
        ? 'Turn on faster JavaScript? Null Browser restarts now, and goes back to JIT off the next time you start it.'
        : 'Turn off faster JavaScript and go back to JIT off? Null Browser restarts now.';
    }
    const lineRows = renderLine(s.line || lineNow);
    show($('shotbar'), Boolean(s.shot));
    if (s.shot) {
      $('shot-text').textContent = s.shot.text;
      $('shot-save').disabled = s.shot.busy;
      $('shot-cancel').disabled = s.shot.busy;
    }
    renderView(s.view || {});
    renderPop(s.pop || {});
    const gateRows = renderGates(s.gates || {});
    const rows = (s.notice ? 1 : 0) + (s.ask ? 1 : 0) + (s.popup ? 1 : 0) + (jsAsking ? 1 : 0) + (s.leave ? 1 : 0) + (s.ext ? 1 : 0) + (s.shot ? 1 : 0) + lineRows + gateRows + (s.tabs && s.tabs.length > 1 ? 1 : 0);
    document.documentElement.style.setProperty('--top', `${74 + 34 * rows}px`);
    show($('blank'), s.blank);
    show($('blank-ram'), !s.ram);
    renderBookmarks(s.bookmarks || []);
    renderTabs(s.tabs);
    renderError(s.error);
  }

  let viewNow = {};
  let viewOpen = false;
  function renderView(v) {
    viewNow = v;
    $('viewbtn').textContent = `View: ${v.short || 'Full'}`;
    const t = v.tier === undefined ? 4 : v.tier;
    $('vt-text').checked = t >= 1;
    $('vt-links').checked = t >= 2;
    $('vt-layout').checked = t >= 3;
    $('vt-scripts').checked = t >= 4;
    $('view-label').textContent = v.label || '';
    $('viewbtn').setAttribute('aria-expanded', viewOpen ? 'true' : 'false');
    show($('view-panel'), viewOpen);
  }
  function setViewOpen(on) {
    viewOpen = on;
    if (on) {
      bmOpen = false;
      show($('bm-panel'), false);
      if (popState.open) window.nb.popPanel(false);
    }
    renderView(viewNow);
  }
  let popState = {};
  function popButton(label, title, fn) {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = label;
    if (title) b.title = title;
    b.addEventListener('click', fn);
    return b;
  }
  function popRow(main, sub, buttons) {
    const li = document.createElement('li');
    const what = document.createElement('span');
    what.className = 'pop-what';
    what.textContent = main;
    li.appendChild(what);
    for (const b of buttons) li.appendChild(b);
    if (sub) {
      const small = document.createElement('small');
      small.textContent = sub;
      li.appendChild(small);
    }
    return li;
  }
  function renderPop(p) {
    popState = p;
    const btn = $('popbtn');
    btn.setAttribute('aria-expanded', p.open ? 'true' : 'false');
    show($('pop-panel'), Boolean(p.open));
    if (!p.open) return;
    $('pop-pick').textContent = p.picking ? 'Stop picking' : 'Pick';
    $('pop-note').textContent = p.note || '';
    show($('pop-note'), Boolean(p.note));
    const kinds = { frame: 'Ad frame', overlay: 'Overlay', cover: 'Covers the page', picked: 'Picked' };
    const found = $('pop-found');
    found.textContent = '';
    for (const f of p.found || []) {
      const hosts = [...new Set([...(f.thirdParty && f.frameHost ? [f.frameHost] : []), ...(f.hosts || [])])];
      const buttons = [];
      if (f.selector) {
        buttons.push(popButton('Show', 'Outline it on the page', () => window.nb.popShow(f.id)));
        buttons.push(popButton('Hide', `Hide ${f.selector} on ${f.frameHost} (this run)`, () => window.nb.popHide(f.id)));
      }
      for (const h of hosts.slice(0, 3)) buttons.push(popButton(`Block ${h}`, `Block every request to ${h} and its subdomains (this run)`, () => window.nb.popBlock(f.id, h)));
      found.appendChild(popRow(`${kinds[f.kind] || 'Item'}: ${f.tag} ${f.w}×${f.h} · ${f.frameHost}`, [f.text, f.selector].filter(Boolean).join('  ·  '), buttons));
    }
    if (!(p.found || []).length) {
      const li = document.createElement('li');
      li.textContent = 'Nothing listed. Use Find on this page, or Pick.';
      found.appendChild(li);
    }
    const log = $('pop-log');
    log.textContent = '';
    const words = { window: 'pop-up window', leave: 'jump to another site' };
    for (const e of p.log || []) {
      const buttons = [];
      if (e.action !== 'blocked') buttons.push(popButton(`Block ${e.host}`, `Block every request to ${e.host} and its subdomains (this run)`, () => window.nb.popBlockLog(e.id)));
      log.appendChild(popRow(`${e.action}: ${words[e.kind] || e.kind} to ${e.host}${e.n > 1 ? ` ×${e.n}` : ''}`, `from ${e.from}`, buttons));
    }
    if (!(p.log || []).length) {
      const li = document.createElement('li');
      li.textContent = 'Nothing has tried to open a window or jump away yet.';
      log.appendChild(li);
    }
    $('pop-counts').textContent = `${p.hostCount || 0} blocked host${p.hostCount === 1 ? '' : 's'}, ${p.elementCount || 0} hidden element rule${p.elementCount === 1 ? '' : 's'}. Kept only until Null Browser closes.`;
    const list = $('pop-list');
    list.textContent = '';
    const hitMap = new Map(p.hits || []);
    for (const h of p.hosts || []) list.appendChild(popRow(`${h}${hitMap.has(h) ? `  ·  blocked ${hitMap.get(h)} request${hitMap.get(h) === 1 ? '' : 's'}` : ''}`, '', [popButton('✕', `Remove ${h}`, () => window.nb.popRemove('host', h))]));
    for (const e of p.elements || []) list.appendChild(popRow(`${e.host}  ·  hide ${e.selector}`, '', [popButton('✕', 'Remove this rule', () => window.nb.popRemove('element', e.host, e.selector))]));
  }

  function renderError(e) {
    show($('msg'), Boolean(e));
    if (!e) return;
    const main = $('msg-main');
    show($('msg-mono'), false);
    show(main, false);
    if (e.kind === 'nohttps') {
      $('msg-title').textContent = 'This site has no secure version';
      $('msg-text').textContent = `${e.host} did not answer over https. If you open it anyway, everything you send and see can be read or changed on the way.`;
      main.textContent = 'Open anyway (not secure)';
      main.onclick = () => window.nb.allowHttp();
      show(main, true);
    } else if (e.kind === 'cert') {
      $('msg-title').textContent = 'This site’s certificate is not valid';
      $('msg-text').textContent = e.trustable
        ? `${e.host} is on your own network. If this is your own device, check that the fingerprint matches before trusting it. It is trusted only until Null Browser closes.`
        : `${e.host} could not prove who it is (${e.message}). The page was not opened.`;
      if (e.shown) {
        $('msg-mono').textContent = `SHA-256 ${e.shown}`;
        show($('msg-mono'), true);
      }
      if (e.trustable) {
        main.textContent = 'Trust for this session';
        main.onclick = () => window.nb.trustCert();
        show(main, true);
      }
    } else {
      $('msg-title').textContent = 'The page could not be opened';
      $('msg-text').textContent = e.message || 'It did not load.';
    }
  }

  function go(text) {
    window.nb.go(text);
  }

  for (const type of ['copy', 'cut', 'paste', 'drop']) {
    document.addEventListener(type, (ev) => {
      if (clipOn && ev.isTrusted && type !== 'drop') {
        if (type === 'paste') window.nb.clipUsed();
        return;
      }
      ev.preventDefault();
      ev.stopImmediatePropagation();
    }, true);
  }
  document.addEventListener('auxclick', (ev) => {
    if (ev.button === 1) ev.preventDefault();
  }, true);
  document.addEventListener('mouseup', (ev) => {
    if (ev.button === 1) ev.preventDefault();
  }, true);
  $('form').addEventListener('submit', (ev) => {
    ev.preventDefault();
    editing = false;
    go($('addr').value);
    $('addr').blur();
  });
  $('addr').addEventListener('focus', () => {
    editing = true;
    $('addr').select();
  });
  $('addr').addEventListener('blur', () => {
    editing = false;
  });
  $('addr').addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
      editing = false;
      window.nb.state().then(render);
      $('addr').blur();
    }
  });
  $('back').addEventListener('click', () => window.nb.nav('back'));
  $('forward').addEventListener('click', () => window.nb.nav('forward'));
  $('reload').addEventListener('click', async () => {
    const s = await window.nb.state();
    window.nb.nav(s && s.loading ? 'stop' : 'reload');
  });
  $('home').addEventListener('click', () => window.nb.nav('home'));
  $('msg-retry').addEventListener('click', () => window.nb.nav('reload'));
  $('ask-open').addEventListener('click', () => window.nb.fileAnswer(askId, true));
  $('ask-cancel').addEventListener('click', () => window.nb.fileAnswer(askId, false));
  $('pop-allow').addEventListener('click', () => window.nb.allowSite());
  $('pop-close').addEventListener('click', () => window.nb.dismissPopup());
  $('bm').addEventListener('click', (ev) => {
    ev.stopPropagation();
    bmOpen = !bmOpen;
    show($('bm-panel'), bmOpen);
  });
  $('bm-import').addEventListener('click', () => window.nb.importBookmarks());
  $('ls-mode').addEventListener('click', () => window.nb.lineSet('mode', NEXT_MODE[lineNow.mode] || 'auto'));
  $('ls-images').addEventListener('click', () => window.nb.lineSet('images', !lineNow.images));
  $('ls-save').addEventListener('click', () => window.nb.lineSet('saveData', !lineNow.saveData));
  $('ls-ahead').addEventListener('click', () => window.nb.lineSet('readAhead', !lineNow.readAhead));
  $('ls-stop').addEventListener('click', () => window.nb.stopImages());
  $('ls-shot').addEventListener('click', () => window.nb.screenshot());
  $('ls-shotwin').addEventListener('click', () => window.nb.lineSet('shotWindow', !lineNow.shotWindow));
  $('sendpage').addEventListener('click', () => window.nb.sendPage());
  $('clipbtn').addEventListener('click', (ev) => {
    if (ev.isTrusted) window.nb.gateToggle('clip');
  });
  $('linksbtn').addEventListener('click', (ev) => {
    if (ev.isTrusted) window.nb.gateToggle('links');
  });
  $('gate-off').addEventListener('click', (ev) => {
    if (ev.isTrusted) window.nb.gatesOff();
  });
  $('shot-save').addEventListener('click', () => window.nb.shotAnswer(true));
  $('shot-cancel').addEventListener('click', () => window.nb.shotAnswer(false));
  $('fastjs').addEventListener('click', () => window.nb.requestFastJs(!fastJsNow));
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
      b.title = 'Add Null Browser to the app menu and the desktop (writes a few files to your home folder)';
    } else if (!launcher.fromInstalled) {
      b.textContent = 'Update menu copy';
      b.title = `Replace the copy the menu starts (${launcher.installedVersion || 'unknown version'}) with this one`;
    } else {
      b.textContent = 'Remove from menu';
      b.title = 'Take Null Browser out of the app menu and off the desktop';
    }
  }
  async function launcherClick() {
    if (!launcher) return;
    const removing = launcher.installed && launcher.fromInstalled;
    const r = removing ? await window.nb.removeLauncher() : await window.nb.addLauncher();
    if (r.status) launcher = r.status;
    renderLauncher();
  }
  $('launcher').addEventListener('click', launcherClick);
  window.nb.launcherStatus().then((st) => {
    launcher = st;
    renderLauncher();
  });
  $('ramopen').addEventListener('click', () => window.nb.openRam());
  $('wipe').addEventListener('click', () => window.nb.wipeAll());
  $('leave-go').addEventListener('click', () => window.nb.leaveAnswer(leaveId, true));
  $('ext-open').addEventListener('click', () => window.nb.extAnswer(extId, true));
  $('ext-ignore').addEventListener('click', () => window.nb.extAnswer(extId, false));
  $('leave-stay').addEventListener('click', () => window.nb.leaveAnswer(leaveId, false));
  $('jsbar-yes').addEventListener('click', () => window.nb.confirmFastJs());
  $('jsbar-no').addEventListener('click', () => window.nb.cancelFastJs());
  document.addEventListener('click', (ev) => {
    if (bmOpen && ev.target !== $('bm') && !$('bm-panel').contains(ev.target)) {
      bmOpen = false;
      show($('bm-panel'), false);
    }
  });
  let panelSent = 0;
  function reportPanels() {
    let bottom = 0;
    for (const el of document.querySelectorAll('.panel')) {
      if (el.hidden) continue;
      bottom = Math.max(bottom, Math.ceil(el.getBoundingClientRect().bottom));
    }
    if (bottom !== panelSent) {
      panelSent = bottom;
      window.nb.panelSpace(bottom);
    }
  }
  const panelWatch = new ResizeObserver(reportPanels);
  for (const el of document.querySelectorAll('.panel')) panelWatch.observe(el);
  $('viewbtn').addEventListener('click', () => setViewOpen(!viewOpen));
  $('view-close').addEventListener('click', () => setViewOpen(false));
  for (const [id, key] of [['vt-text', 'text'], ['vt-links', 'links'], ['vt-layout', 'layout'], ['vt-scripts', 'scripts']]) $(id).addEventListener('change', (ev) => window.nb.viewTick(key, ev.target.checked));
  $('popbtn').addEventListener('click', () => {
    setViewOpen(false);
    bmOpen = false;
    show($('bm-panel'), false);
    window.nb.popPanel(!popState.open);
  });
  $('pop-close').addEventListener('click', () => window.nb.popPanel(false));
  $('pop-find').addEventListener('click', () => window.nb.popFind());
  $('pop-pick').addEventListener('click', () => window.nb.popPick());
  $('pop-import').addEventListener('click', () => window.nb.popImport());
  $('pop-clearlog').addEventListener('click', () => window.nb.popClearLog());
  document.addEventListener('keydown', (ev) => {
    if (ev.key !== 'Escape') return;
    if (viewOpen) setViewOpen(false);
    else if (popState.open) window.nb.popPanel(false);
  });
  window.nb.onState(render);
  function closeMenu() {
    $('menu').hidden = true;
    $('menubtn').setAttribute('aria-expanded', 'false');
  }
  $('menubtn').addEventListener('click', () => {
    $('menu').hidden = !$('menu').hidden;
    $('menubtn').setAttribute('aria-expanded', $('menu').hidden ? 'false' : 'true');
  });
  $('menu').addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (b && !b.hasAttribute('data-keep')) closeMenu();
  });
  document.addEventListener('mousedown', (e) => {
    if (!$('menu').hidden && !$('menu').contains(e.target) && !$('menubtn').contains(e.target)) closeMenu();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeMenu();
  });
  window.nb.version().then((v) => {
    $('ver').textContent = v;
  });
  window.nb.onFocusAddress(() => $('addr').focus());
  window.nb.state().then(render);
  $('addr').focus();
})();
