const Chrome = (() => {
  const stack = [];

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  function button(label, cls, fn, title) {
    const b = el('button', cls, label);
    b.type = 'button';
    if (title) b.title = title;
    if (fn) b.addEventListener('click', fn);
    return b;
  }

  function value(v) {
    return typeof v === 'function' ? v() : v;
  }

  function menu(opener, panel, items) {
    const nodes = [];
    panel.replaceChildren();
    panel.setAttribute('role', 'menu');
    for (const it of items) {
      const b = button('', '');
      if (it.id) b.id = it.id;
      b.setAttribute('role', 'menuitem');
      b.addEventListener('click', (e) => {
        if (it.deliberate && !e.isTrusted) return;
        if (b.disabled) return;
        if (!it.keep) close();
        it.action(e);
        refresh();
      });
      panel.appendChild(b);
      nodes.push([it, b]);
    }
    function refresh() {
      for (const [it, b] of nodes) {
        const label = value(it.label);
        if (b.textContent !== label) b.textContent = label;
        b.disabled = it.enabled ? !it.enabled() : false;
        b.hidden = it.shown ? !it.shown() : false;
        b.className = it.cls ? value(it.cls) || '' : '';
        b.title = it.title ? value(it.title) || '' : '';
      }
    }
    function isOpen() {
      return !panel.hidden;
    }
    function open() {
      refresh();
      panel.hidden = false;
      opener.setAttribute('aria-expanded', 'true');
    }
    function close() {
      panel.hidden = true;
      opener.setAttribute('aria-expanded', 'false');
    }
    opener.addEventListener('click', () => {
      if (isOpen()) close();
      else open();
    });
    document.addEventListener('mousedown', (e) => {
      if (isOpen() && !panel.contains(e.target) && !opener.contains(e.target)) close();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && isOpen()) close();
    });
    refresh();
    return { refresh, open, close, isOpen };
  }

  function box(opts) {
    const back = el('div', 'box-back');
    const panel = el('div', `box${opts.wide ? ' wide' : ''}`);
    panel.setAttribute('role', 'dialog');
    panel.setAttribute('aria-modal', 'true');
    if (opts.id) panel.id = opts.id;
    const head = el('h2', '', opts.title || '');
    panel.appendChild(head);
    panel.setAttribute('aria-label', opts.title || '');
    const body = el('div', 'box-body');
    if (opts.text) body.appendChild(el('p', '', opts.text));
    for (const n of opts.body || []) if (n) body.appendChild(n);
    panel.appendChild(body);
    const row = el('div', 'box-row');
    panel.appendChild(row);
    back.appendChild(panel);
    const before = document.activeElement;
    let closed = false;
    const self = { root: panel, body, row, close, setButtons };
    function close() {
      if (closed) return;
      closed = true;
      back.remove();
      const i = stack.indexOf(self);
      if (i >= 0) stack.splice(i, 1);
      if (opts.onClose) opts.onClose();
      if (before && before.isConnected && typeof before.focus === 'function') before.focus();
    }
    function setButtons(list) {
      row.replaceChildren();
      for (const spec of list) {
        if (!spec) continue;
        const b = button(spec.label, spec.cls || '', (e) => {
          if (b.disabled) return;
          if (spec.deliberate && !e.isTrusted) return;
          const keep = spec.action ? spec.action(self, e) === false : false;
          if (!keep) close();
        }, spec.title);
        if (spec.id) b.id = spec.id;
        if (spec.enabled === false) b.disabled = true;
        if (spec.default) b.dataset.default = '1';
        row.appendChild(b);
      }
    }
    setButtons(opts.buttons || [{ label: 'Close' }]);
    back.addEventListener('mousedown', (e) => {
      if (e.target === back && opts.dismiss !== false) close();
    });
    self.escape = () => {
      if (opts.dismiss !== false) close();
    };
    panel.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && e.target && e.target.tagName === 'INPUT' && e.target.type !== 'checkbox' && e.target.type !== 'radio') {
        const d = row.querySelector('button[data-default]');
        if (d && !d.disabled) {
          e.preventDefault();
          d.click();
        }
      }
    });
    document.body.appendChild(back);
    stack.push(self);
    const first = panel.querySelector('input:not([type=checkbox]):not([type=radio]), textarea') || row.querySelector('button[data-default]:not(:disabled)') || row.querySelector('button:not(:disabled)');
    if (first) setTimeout(() => first.focus(), 0);
    return self;
  }

  function confirm(opts) {
    return new Promise((resolve) => {
      let answer = false;
      box({
        title: opts.title,
        text: opts.text,
        onClose: () => resolve(answer),
        buttons: [
          { label: opts.yes || 'OK', cls: opts.danger ? 'danger' : 'primary', default: true, action: () => { answer = true; } },
          { label: opts.no || 'Cancel' },
        ],
      });
    });
  }

  function ticks(opts) {
    const items = opts.items || [];
    const ticked = new Set(items.filter((x) => x.checked).map((x) => x.value));
    const count = el('span', 'hint');
    const list = el('ul', 'box-list');
    const boxes = [];
    for (const it of items) {
      const li = el('li');
      const label = el('label');
      const c = el('input');
      c.type = 'checkbox';
      c.value = it.value;
      c.checked = ticked.has(it.value);
      c.addEventListener('change', () => {
        if (c.checked) ticked.add(it.value);
        else ticked.delete(it.value);
        update();
      });
      label.append(c, el('span', 'pname', it.name));
      if (it.note) label.appendChild(el('span', 'host', it.note));
      if (it.title) label.title = it.title;
      li.appendChild(label);
      list.appendChild(li);
      boxes.push(c);
    }
    if (!items.length) list.appendChild(el('li', 'hint', opts.empty || 'Nothing to choose.'));
    const quick = el('div', 'box-quick');
    for (const q of opts.quick || []) {
      quick.appendChild(button(q.label, '', () => {
        ticked.clear();
        for (const v of q.values()) ticked.add(v);
        update();
      }, q.title));
    }
    if (items.length) {
      quick.appendChild(button('Tick none', '', () => {
        ticked.clear();
        update();
      }));
    }
    quick.appendChild(count);
    const all = items.map((x) => x.value);
    const b = box({
      title: opts.title,
      text: opts.text,
      wide: true,
      id: opts.id,
      body: [quick, list, ...(opts.extra || [])],
      buttons: [
        { label: opts.add || 'Add ticked', cls: 'primary', id: 'box-add', action: () => opts.onAdd(all.filter((v) => ticked.has(v))) },
        opts.allLabel && items.length ? { label: opts.allLabel, id: 'box-all', action: () => opts.onAdd(opts.allValues ? opts.allValues() : all) } : null,
        { label: 'Cancel' },
      ],
    });
    function update() {
      for (const c of boxes) c.checked = ticked.has(c.value);
      count.textContent = `${ticked.size} of ${items.length} ticked`;
      const add = b.row.querySelector('#box-add');
      if (add) add.disabled = ticked.size === 0;
    }
    update();
    return b;
  }

  function choose(opts) {
    const name = `choose-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    let picked = opts.value !== undefined ? opts.value : opts.options.length ? opts.options[0].value : '';
    const list = el('div', 'box-list');
    list.setAttribute('role', 'radiogroup');
    for (const o of opts.options) {
      const label = el('label');
      const r = el('input');
      r.type = 'radio';
      r.name = name;
      r.value = o.value;
      r.checked = o.value === picked;
      r.addEventListener('change', () => {
        if (r.checked) picked = o.value;
      });
      label.append(r, el('span', 'pname', o.label));
      if (o.note) label.appendChild(el('span', 'host', o.note));
      list.appendChild(label);
    }
    return box({
      title: opts.title,
      text: opts.text,
      id: opts.id,
      body: [list, ...(opts.extra || [])],
      buttons: [
        { label: opts.ok || 'OK', cls: 'primary', default: true, action: () => opts.onOk(picked) },
        { label: 'Cancel' },
      ],
    });
  }

  function field(opts) {
    const wrap = el('label', 'box-field');
    if (opts.label) wrap.appendChild(el('span', '', opts.label));
    const input = el('input');
    input.type = opts.secret ? 'password' : 'text';
    input.spellcheck = false;
    input.autocomplete = 'off';
    if (opts.placeholder) input.placeholder = opts.placeholder;
    if (opts.value) input.value = opts.value;
    if (opts.id) input.id = opts.id;
    input.setAttribute('aria-label', opts.label || opts.placeholder || '');
    wrap.appendChild(input);
    return { wrap, input };
  }

  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || !stack.length) return;
    e.stopImmediatePropagation();
    stack[stack.length - 1].escape();
  }, true);

  function top() {
    return stack.length ? stack[stack.length - 1] : null;
  }

  return { el, button, menu, box, confirm, ticks, choose, field, top };
})();
