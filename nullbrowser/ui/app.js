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
  let gatesNow = {};
  let mediaNow = 0;
  let bookmarksNow = [];
  let viewBox = null;
  let leaveBox = null;
  let leaveShown = 0;
  let jsBox = null;
  let jsShown = null;
  let menu = null;

  function renderLine(l) {
    lineNow = l;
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
    gatesNow = g;
    const on = Boolean(g.clip || g.links);
    show($('gatebar'), on);
    const parts = [];
    if (g.clip) parts.push('Clipboard is on: copy or cut, then paste. It turns off after the paste.');
    if (g.links) parts.push('Links are on: follow one link. It turns off after that.');
    $('gate-text').textContent = parts.join(' ');
    return on ? 1 : 0;
  }

  function renderBookmarks(list) {
    bookmarksNow = list;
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
    show($('ask'), Boolean(s.ask || s.shot));
    if (s.shot) {
      $('ask').dataset.kind = 'shot';
      $('ask-text').textContent = s.shot.text;
      $('ask-open').textContent = 'Save';
      $('ask-open').disabled = s.shot.busy;
      $('ask-cancel').disabled = s.shot.busy;
    } else if (s.ask) {
      $('ask').dataset.kind = 'send';
      $('ask-text').textContent = s.ask.text;
      $('ask-open').textContent = 'Send';
      $('ask-open').disabled = false;
      $('ask-cancel').disabled = false;
    }
    show($('popbar'), Boolean(s.popup));
    $('pop-text').textContent = s.popup ? `A pop-up from ${s.popup} was blocked.` : '';
    fastJsNow = Boolean(s.fastJs);
    leaveId = s.leave ? s.leave.id : 0;
    renderLeave(s.leave);
    extId = s.ext ? s.ext.id : 0;
    show($('extbar'), Boolean(s.ext));
    if (s.ext) $('ext-text').textContent = `Another app asks to open ${s.ext.host}: ${s.ext.url}`;
    renderJs(s.jsAsk);
    const lineRows = renderLine(s.line || lineNow);
    renderView(s.view || {});
    renderPop(s.pop || {});
    mediaNow = Number(s.media) || 0;
    const gateRows = renderGates(s.gates || {});
    const rows = (s.notice ? 1 : 0) + (s.ask || s.shot ? 1 : 0) + (s.popup ? 1 : 0) + (s.ext ? 1 : 0) + lineRows + gateRows + (s.tabs && s.tabs.length > 1 ? 1 : 0);
    document.documentElement.style.setProperty('--top', `${74 + 34 * rows}px`);
    show($('blank'), s.blank);
    show($('blank-ram'), !s.ram);
    renderBookmarks(s.bookmarks || []);
    renderTabs(s.tabs);
    renderError(s.error);
    if (menu) menu.refresh();
  }

  function renderLeave(l) {
    if (!l) {
      leaveShown = 0;
      if (leaveBox) leaveBox.close();
      return;
    }
    if (leaveShown === l.id && leaveBox) return;
    if (leaveBox) leaveBox.close();
    leaveShown = l.id;
    let answered = false;
    const id = l.id;
    const box = Chrome.box({
      id: 'leave-box',
      title: l.text.replace(/\?.*$/, '?'),
      text: l.text.slice(l.text.indexOf('?') + 1).trim() || undefined,
      onClose: () => {
        if (leaveBox === box) leaveBox = null;
        if (!answered) window.nb.leaveAnswer(id, false);
      },
      buttons: [
        { label: 'Go', id: 'leave-go', cls: 'primary', action: () => {
          answered = true;
          window.nb.leaveAnswer(id, true);
        } },
        { label: 'Stay', id: 'leave-stay', action: () => {
          answered = true;
          window.nb.leaveAnswer(id, false);
        } },
      ],
    });
    leaveBox = box;
  }

  function renderJs(ask) {
    const asking = ask !== null && ask !== undefined;
    if (!asking) {
      jsShown = null;
      if (jsBox) jsBox.close();
      return;
    }
    if (jsShown === ask && jsBox) return;
    if (jsBox) jsBox.close();
    jsShown = ask;
    let answered = false;
    const box = Chrome.box({
      id: 'js-box',
      title: ask ? 'Turn on faster JavaScript?' : 'Turn off faster JavaScript?',
      text: ask ? 'Null Browser restarts now, and goes back to JIT off the next time you start it.' : 'Null Browser restarts now, with JIT off.',
      onClose: () => {
        if (jsBox === box) jsBox = null;
        if (!answered) window.nb.cancelFastJs();
      },
      buttons: [
        { label: 'Restart', id: 'js-yes', cls: 'primary', action: () => {
          answered = true;
          window.nb.confirmFastJs();
        } },
        { label: 'Cancel', id: 'js-no' },
      ],
    });
    jsBox = box;
  }

  let viewNow = {};
  function renderView(v) {
    viewNow = v;
    if (!viewBox) return;
    const t = v.tier === undefined ? 4 : v.tier;
    $('vt-text').checked = t >= 1;
    $('vt-links').checked = t >= 2;
    $('vt-layout').checked = t >= 3;
    $('vt-scripts').checked = t >= 4;
    $('view-label').textContent = v.label || '';
  }
  function showView() {
    if (viewBox) return;
    if (popState.open) window.nb.popPanel(false);
    bmOpen = false;
    show($('bm-panel'), false);
    const rows = [];
    for (const [id, key, text] of [['vt-text', 'text', 'Text'], ['vt-links', 'links', 'Links'], ['vt-layout', 'layout', 'The page\'s own layout, video and audio (still no scripts)'], ['vt-scripts', 'scripts', 'Scripts (the full page)']]) {
      const label = document.createElement('label');
      label.className = 'view-row';
      const c = document.createElement('input');
      c.type = 'checkbox';
      c.id = id;
      c.addEventListener('change', (ev) => window.nb.viewTick(key, ev.target.checked));
      label.append(c, document.createTextNode(` ${text}`));
      rows.push(label);
    }
    const note = document.createElement('p');
    note.id = 'view-label';
    note.className = 'hint';
    viewBox = Chrome.box({
      id: 'view-box',
      title: 'View',
      text: 'Pictures only is the base. Each box turns more of the page back on, and ticks the ones above it. Changing it reloads the page.',
      body: [...rows, note],
      onClose: () => {
        viewBox = null;
      },
      buttons: [{ label: 'Close', id: 'view-close' }],
    });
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
  $('msg-retry').addEventListener('click', () => window.nb.nav('reload'));
  $('ask-open').addEventListener('click', () => {
    if ($('ask').dataset.kind === 'shot') window.nb.shotAnswer(true);
    else window.nb.fileAnswer(askId, true);
  });
  $('ask-cancel').addEventListener('click', () => {
    if ($('ask').dataset.kind === 'shot') window.nb.shotAnswer(false);
    else window.nb.fileAnswer(askId, false);
  });
  $('pop-allow').addEventListener('click', () => window.nb.allowSite());
  $('pop-close').addEventListener('click', () => window.nb.dismissPopup());
  $('bm-import').addEventListener('click', () => window.nb.importBookmarks());
  $('ls-stop').addEventListener('click', () => window.nb.stopImages());
  $('gate-off').addEventListener('click', (ev) => {
    if (ev.isTrusted) window.nb.gatesOff();
  });
  let launcher = null;
  function launcherLabel() {
    if (!launcher || !launcher.installed) return 'Add to menu';
    return launcher.fromInstalled ? 'Remove from menu' : 'Update menu copy';
  }
  function launcherTitle() {
    if (!launcher || !launcher.installed) return 'Add Null Browser to the app menu and the desktop (writes a few files to your home folder)';
    if (!launcher.fromInstalled) return `Replace the copy the menu starts (${launcher.installedVersion || 'unknown version'}) with this one`;
    return 'Take Null Browser out of the app menu and off the desktop';
  }
  async function launcherClick() {
    if (!launcher) return;
    const removing = launcher.installed && launcher.fromInstalled;
    const r = removing ? await window.nb.removeLauncher() : await window.nb.addLauncher();
    if (r.status) launcher = r.status;
    if (menu) menu.refresh();
  }
  window.nb.launcherStatus().then((st) => {
    launcher = st;
    if (menu) menu.refresh();
  });
  $('wipe').addEventListener('click', () => window.nb.wipeAll());
  $('ext-open').addEventListener('click', () => window.nb.extAnswer(extId, true));
  $('ext-ignore').addEventListener('click', () => window.nb.extAnswer(extId, false));
  document.addEventListener('click', (ev) => {
    if (bmOpen && ev.target !== $('bm') && !$('bm-panel').contains(ev.target)) {
      bmOpen = false;
      show($('bm-panel'), false);
    }
  });
  let panelSent = 0;
  function reportPanels() {
    let bottom = 0;
    for (const el of document.querySelectorAll('.panel, .box')) {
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
  new MutationObserver((changes) => {
    for (const c of changes) {
      for (const n of c.addedNodes) if (n.nodeType === 1 && n.classList.contains('box-back')) panelWatch.observe(n.querySelector('.box'));
    }
    reportPanels();
  }).observe(document.body, { childList: true });

  async function showMedia() {
    const r = await window.nb.mediaList();
    if (!r) return;
    Chrome.ticks({
      id: 'media-box',
      title: 'Media on this page',
      text: r.items.length ? 'Sound, video and streams this page has played. Ticked links go to Null Downloader without any sign-in; it asks before it downloads anything.' : '',
      empty: 'Nothing played yet. Start the video or sound on the page, then look again. Media from services that forbid downloads is never listed.',
      items: r.items,
      add: 'Send ticked',
      onAdd: (ids) => window.nb.mediaSend(ids),
    });
  }

  menu = Chrome.menu($('menubtn'), $('menu'), [
    { id: 'ls-mode', keep: true, label: () => MODE_LABEL[lineNow.mode] || 'Slow: Off', title: 'Slow mode: Auto turns it on when pages arrive slowly', action: () => window.nb.lineSet('mode', NEXT_MODE[lineNow.mode] || 'auto') },
    { id: 'ls-images', keep: true, label: () => (lineNow.images ? 'Images: On' : 'Images: Off'), title: 'Images: Off shows text only', action: () => window.nb.lineSet('images', !lineNow.images) },
    { id: 'ls-save', keep: true, label: () => (lineNow.saveData ? 'Save-Data: On' : 'Save-Data: Off'), title: 'Ask sites for lighter pages with the Save-Data header (sites can see it)', action: () => window.nb.lineSet('saveData', !lineNow.saveData) },
    { id: 'ls-ahead', keep: true, label: () => (lineNow.readAhead ? 'Read ahead: On' : 'Read ahead: Off'), title: 'When a page is done, load the next page and its images ahead (sites can see it)', action: () => window.nb.lineSet('readAhead', !lineNow.readAhead) },
    { id: 'ls-shot', label: 'Screenshot', title: 'Make a PDF of the web page, off-screen parts included, and check it before saving', action: () => window.nb.screenshot() },
    { id: 'ls-shotwin', keep: true, label: () => (lineNow.shotWindow ? 'Screenshot includes toolbar: Yes' : 'Screenshot includes toolbar: No'), title: 'Also include the toolbar (the whole window)', action: () => window.nb.lineSet('shotWindow', !lineNow.shotWindow) },
    { id: 'bm', label: () => (bookmarksNow.length ? `Bookmarks (${bookmarksNow.length})` : 'Bookmarks'), title: 'Bookmarks, kept only until Null Browser closes', action: () => {
      if (viewBox) viewBox.close();
      if (popState.open) window.nb.popPanel(false);
      bmOpen = true;
      show($('bm-panel'), true);
    } },
    { id: 'sendpage', label: 'Send page to Null Downloader', title: 'Send this page\'s address to Null Downloader, which lists its files and asks before it downloads anything', action: () => window.nb.sendPage() },
    { id: 'mediabtn', label: () => (mediaNow ? `Media on this page (${mediaNow})` : 'Media on this page'), title: 'Send the sound, video and streams this page has played to Null Downloader, which asks before it downloads anything', action: showMedia },
    { id: 'viewbtn', label: () => `View: ${viewNow.short || 'Full'}`, title: 'How much of each page to show: pictures only, or more', action: showView },
    { id: 'popbtn', label: 'Pop-ups', title: 'Find pop-ups on this page and block them (the list lasts until Null Browser closes)', action: () => {
      if (viewBox) viewBox.close();
      bmOpen = false;
      show($('bm-panel'), false);
      window.nb.popPanel(!popState.open);
    } },
    { id: 'clipbtn', keep: true, deliberate: true, label: () => (gatesNow.clip ? 'Clipboard: ON (one use)' : 'Clipboard: Off'), cls: () => (gatesNow.clip ? 'warn' : ''), title: 'Let one copy, cut or paste work (turns itself off after the paste, or after a minute; the clipboard is cleared)', action: () => window.nb.gateToggle('clip') },
    { id: 'linksbtn', keep: true, deliberate: true, label: () => (gatesNow.links ? 'Links: ON (one link)' : 'Links: Off'), cls: () => (gatesNow.links ? 'warn' : ''), title: 'Let one link be followed (turns itself off after one link, or after a minute)', action: () => window.nb.gateToggle('links') },
    { id: 'ramopen', label: 'RAM folder', title: 'Open this run\'s RAM folder in your file manager (it is removed when Null Browser closes)', action: () => window.nb.openRam() },
    { id: 'launcher', shown: () => Boolean(launcher && launcher.available), label: launcherLabel, title: launcherTitle, action: launcherClick },
    { id: 'fastjs', label: () => (fastJsNow ? 'JIT: On' : 'JIT: Off'), title: () => (fastJsNow ? 'Faster JavaScript is on for this run. Turning it off restarts Null Browser.' : 'Turn on faster JavaScript (restarts Null Browser now; off again next time you start it).'), action: () => window.nb.requestFastJs(!fastJsNow) },
  ]);
  $('pop-close').addEventListener('click', () => window.nb.popPanel(false));
  $('pop-find').addEventListener('click', () => window.nb.popFind());
  $('pop-pick').addEventListener('click', () => window.nb.popPick());
  $('pop-import').addEventListener('click', () => window.nb.popImport());
  $('pop-clearlog').addEventListener('click', () => window.nb.popClearLog());
  document.addEventListener('keydown', (ev) => {
    if (ev.key !== 'Escape') return;
    if (popState.open) window.nb.popPanel(false);
  });
  window.nb.onState(render);

  window.nb.version().then((v) => {
    $('ver').textContent = v;
  });
  window.nb.onFocusAddress(() => $('addr').focus());
  window.nb.state().then(render);
  $('addr').focus();
})();
