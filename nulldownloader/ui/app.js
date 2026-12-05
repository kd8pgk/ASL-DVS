const $ = (id) => document.getElementById(id);
const armed = new Map();
const forms = new Set();
const labs = new Set();
const verifies = new Set();
const picks = new Map();
let last = null;

const STATE_TEXT = {
  waiting: 'waiting',
  fetching: 'downloading',
  paused: 'paused',
  checking: 'checking',
  ready: 'in quarantine',
  released: 'saved',
  failed: 'failed',
  login: 'sign-in',
  cancelled: 'cancelled',
  room: 'needs room',
  page: 'page',
  feed: 'feed',
  book: 'book',
};

const bookChoice = new Map();

function bookChooser(item) {
  const book = item.book;
  const box = el('div', 'picker book-pick');
  const choice = bookChoice.get(item.id) || { key: book.formats[0] ? book.formats[0].key : '', credit: false };
  bookChoice.set(item.id, choice);
  const list = el('div', 'formats');
  list.setAttribute('role', 'radiogroup');
  list.setAttribute('aria-label', 'Format');
  for (const f of book.formats) {
    const label = el('label', 'format');
    const r = el('input');
    r.type = 'radio';
    r.name = `fmt-${item.id}`;
    r.value = f.key;
    r.checked = choice.key === f.key;
    r.addEventListener('change', () => {
      choice.key = f.key;
    });
    const facts = f.key === 'chapters' ? [book.totalSeconds ? clock(book.totalSeconds) : '', 'each chapter resumes on its own'].filter(Boolean).join(' · ') : f.size ? size(f.size) : '';
    label.append(r, el('span', 'pname', f.label), el('span', 'host', facts));
    list.appendChild(label);
  }
  const bar = el('div', 'picker-bar');
  const credit = el('label', 'tick');
  const c = el('input');
  c.type = 'checkbox';
  c.checked = choice.credit;
  c.addEventListener('change', () => {
    choice.credit = c.checked;
  });
  credit.append(c, el('span', '', 'Save a credit file (title, author, licence, source)'));
  const go = btn('Queue', 'primary', 'Add the chosen format to the queue, right after this row', () => {
    window.dd.bookQueue(item.id, choice.key, choice.credit).then(() => {
      bookChoice.delete(item.id);
      refresh();
    });
  });
  bar.append(go, credit);
  box.append(list, bar);
  return box;
}

let feedsOpen = false;

function following(url) {
  return Boolean(last && Array.isArray(last.feeds) && last.feeds.some((f) => f.url === url));
}

function clock(secs) {
  if (!(secs > 0)) return '';
  const h = Math.floor(secs / 3600);
  const m = Math.floor((secs % 3600) / 60);
  return h ? `${h} h ${m} min` : `${m} min`;
}

function episodePicker(item) {
  const state = picks.get(item.id);
  const box = el('div', 'picker');
  const eps = (item.feed && item.feed.episodes) || [];
  const count = el('span', 'hint');
  const queueBtn = btn('Queue ticked', 'primary', 'Add the ticked episodes to the queue, oldest first, right after this feed', () => {
    window.dd.feedPick(item.id, [...state.ticked]).then(() => {
      state.ticked.clear();
      picks.delete(item.id);
      refresh();
    });
  });
  const update = () => {
    count.textContent = `${state.ticked.size} of ${eps.length} ticked`;
    queueBtn.disabled = state.ticked.size === 0;
    for (const c of box.querySelectorAll('input[type=checkbox]')) c.checked = state.ticked.has(c.value);
  };
  const bar = el('div', 'picker-bar');
  bar.append(
    btn('Newest', '', 'Tick the newest episode', () => {
      state.ticked.clear();
      if (eps[0]) state.ticked.add(eps[0].key);
      update();
    }),
    btn('Newest 5', '', 'Tick the five newest episodes', () => {
      state.ticked.clear();
      for (const e of eps.slice(0, 5)) state.ticked.add(e.key);
      update();
    }),
    btn('Tick all', '', '', () => {
      for (const e of eps) state.ticked.add(e.key);
      update();
    }),
    btn('Tick none', '', '', () => {
      state.ticked.clear();
      update();
    }),
    queueBtn,
    count,
  );
  box.appendChild(bar);
  const list = el('ul', 'picker-list');
  for (const e of eps) {
    const li = el('li');
    const label = el('label');
    const c = el('input');
    c.type = 'checkbox';
    c.value = e.key;
    c.addEventListener('change', () => {
      if (c.checked) state.ticked.add(e.key);
      else state.ticked.delete(e.key);
      update();
    });
    const facts = [e.date, e.size ? size(e.size) : '', clock(e.duration)].filter(Boolean).join(' · ');
    label.append(c, el('span', 'pname', e.title), el('span', 'host', facts));
    label.title = e.url;
    li.appendChild(label);
    list.appendChild(li);
  }
  if (!eps.length) list.appendChild(el('li', 'hint', 'This feed lists no episodes with a file.'));
  box.appendChild(list);
  update();
  return box;
}

function keyForm(provider) {
  const f = el('form', 'signin');
  f.autocomplete = 'off';
  const value = el('input');
  value.type = 'password';
  value.spellcheck = false;
  value.placeholder = provider === 'claude' ? 'Anthropic API key (sk-ant-…)' : 'Gemini API key';
  value.setAttribute('aria-label', provider === 'claude' ? 'Anthropic API key' : 'Gemini API key');
  const parts = [value];
  let model = null;
  if (provider === 'gemini') {
    model = el('input');
    model.type = 'text';
    model.spellcheck = false;
    model.value = (last && last.ai && last.ai.geminiModel) || '';
    model.setAttribute('aria-label', 'Gemini model');
    model.title = 'The Gemini model to ask; change it if Google has renamed or retired this one';
    parts.push(model);
  }
  const go = el('button', 'primary', provider === 'claude' ? 'Use this Anthropic key' : 'Use this Gemini key');
  go.type = 'submit';
  const err = el('div', 'reason bad');
  f.append(...parts, go, err);
  f.addEventListener('submit', (e) => {
    e.preventDefault();
    window.dd.aiKey(provider, value.value, model ? model.value : '').then((r) => {
      value.value = '';
      if (r && r.ok) refresh();
      else err.textContent = (r && r.message) || 'Not accepted.';
    });
  });
  return f;
}

function analysisPanel(item) {
  const box = el('div', 'picker analysis');
  const look = item.look;
  const keys = (last && last.ai) || {};
  if (look) {
    const list = el('ul', 'picker-list');
    for (const r of look.regions) list.appendChild(el('li', '', `${r.label}: bytes ${r.start}–${r.end - 1} (${r.end - r.start} bytes)`));
    if (!look.regions.length) list.appendChild(el('li', 'hint', 'No suspicious part could be pointed to.'));
    box.appendChild(list);
    box.appendChild(el('div', 'hint', `Only this extract is sent, not the file: ${look.chars} characters${look.cut ? ' (cut to fit; the file holds more)' : ''}, with the file's name, size and why it was held. It is sent only when you press a Send button, straight to that company, and not saved.`));
    const pre = el('pre', 'extract', look.preview + (look.chars > look.preview.length ? `\n… ${look.chars - look.preview.length} more characters` : ''));
    box.appendChild(pre);
    box.appendChild(btn('Copy extract', '', 'Copy the whole extract to the clipboard; the clipboard is cleared after 60 seconds', () => act(window.dd.copyExtract(item.id))));
  }
  const bar = el('div', 'picker-bar');
  const send = (provider, label) => {
    const b = btn(label, 'warn', keys[provider] ? `Send the extract to ${label.replace('Send to ', '')}` : 'Add a key below first', () => act(window.dd.analyze(item.id, provider)));
    const a = item.answers && item.answers[provider];
    b.disabled = !keys[provider] || Boolean(a && a.busy);
    return b;
  };
  bar.append(send('claude', 'Send to Claude'), send('gemini', 'Send to Gemini'));
  if (keys.claude || keys.gemini) bar.append(btn('Forget keys', '', 'Drop the pasted API keys now', () => act(window.dd.aiForget())));
  box.appendChild(bar);
  if (!keys.claude) box.appendChild(keyForm('claude'));
  if (!keys.gemini) box.appendChild(keyForm('gemini'));
  if (!keys.claude || !keys.gemini) box.appendChild(el('div', 'hint', 'Keys are kept in memory only, never written to disk, and forgotten when the app closes.'));
  for (const [provider, who] of [['claude', 'Claude'], ['gemini', 'Gemini']]) {
    const a = item.answers && item.answers[provider];
    if (!a) continue;
    if (a.busy) {
      box.appendChild(el('div', 'hint', `Waiting for ${who}… (this can take a minute or two)`));
      continue;
    }
    box.appendChild(el('div', a.ok ? 'meta' : 'reason bad', a.ok ? `${who}${a.model ? ` (${a.model})` : ''} says:` : a.text));
    if (a.ok) box.appendChild(el('pre', 'answer', a.text));
  }
  return box;
}

function verifyForm(item) {
  const f = el('form', 'signin');
  const input = document.createElement('input');
  input.type = 'text';
  input.placeholder = 'Paste the SHA-256 the publisher gives';
  input.autocomplete = 'off';
  input.spellcheck = false;
  input.setAttribute('aria-label', 'SHA-256');
  const go = btn('Check', 'primary', 'Compare it with this file', () => {});
  go.type = 'submit';
  f.append(input, go);
  f.addEventListener('submit', (e) => {
    e.preventDefault();
    const text = input.value;
    input.value = '';
    verifies.delete(item.id);
    act(window.dd.verifyDigest(item.id, text));
  });
  return f;
}

function signinForm(item) {
  const f = el('form', 'signin');
  f.autocomplete = 'off';
  const kind = el('select');
  kind.setAttribute('aria-label', 'Header');
  for (const n of ['Cookie', 'Authorization']) {
    const o = el('option', '', n);
    o.value = n;
    kind.appendChild(o);
  }
  const value = el('input');
  value.type = 'password';
  value.spellcheck = false;
  value.placeholder = 'Paste the value (for example from your browser\'s developer tools)';
  value.setAttribute('aria-label', 'Sign-in value');
  const go = el('button', 'primary', 'Retry with sign-in');
  go.type = 'submit';
  const note = el('div', 'hint', `Kept in memory only, sent only to ${item.host}, never written to disk, and forgotten when the file is done or the app closes.`);
  const err = el('div', 'reason bad');
  f.append(kind, value, go, note, err);
  f.addEventListener('submit', (e) => {
    e.preventDefault();
    window.dd.setSignin(item.id, kind.value, value.value).then((r) => {
      if (r && r.ok) {
        value.value = '';
        forms.delete(item.id);
        refresh();
      } else {
        err.textContent = (r && r.message) || 'Not accepted.';
      }
    });
  });
  setTimeout(() => value.focus(), 0);
  return f;
}

function pagePicker(item) {
  const state = picks.get(item.id);
  const box = el('div', 'picker');
  const files = (item.page && item.page.files) || [];
  const count = el('span', 'hint');
  const queueBtn = btn('Queue ticked', 'primary', 'Add the ticked files to the queue, right after this page', () => {
    window.dd.pagePick(item.id, [...state.ticked]).then(() => {
      state.ticked.clear();
      picks.delete(item.id);
      refresh();
    });
  });
  const update = () => {
    count.textContent = `${state.ticked.size} of ${files.length} ticked`;
    queueBtn.disabled = state.ticked.size === 0;
    for (const c of box.querySelectorAll('input[type=checkbox]')) c.checked = state.ticked.has(c.value);
  };
  const bar = el('div', 'picker-bar');
  bar.append(
    btn('Tick all', '', '', () => {
      for (const f of files) state.ticked.add(f.href);
      update();
    }),
    btn('Tick none', '', '', () => {
      state.ticked.clear();
      update();
    }),
    queueBtn,
    count,
  );
  box.appendChild(bar);
  const list = el('ul', 'picker-list');
  for (const f of files) {
    const li = el('li');
    const label = el('label');
    const c = el('input');
    c.type = 'checkbox';
    c.value = f.href;
    c.addEventListener('change', () => {
      if (c.checked) state.ticked.add(f.href);
      else state.ticked.delete(f.href);
      update();
    });
    label.append(c, el('span', 'pname', f.name), el('span', 'host', f.note ? f.note : `${f.host}${f.media ? ' · on the page' : ''}`));
    label.title = f.href;
    li.appendChild(label);
    list.appendChild(li);
  }
  if (!files.length) list.appendChild(el('li', 'hint', 'No file links were found on this page.'));
  box.appendChild(list);
  update();
  return box;
}

function size(n) {
  if (!(n > 0)) return '0 B';
  if (n >= 1024 * 1024 * 1024) return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  if (n >= 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${n} B`;
}

function rate(n) {
  return n > 0 ? `${size(n)}/s` : '-';
}

function left(item) {
  if (!(item.rate > 0) || !(item.total > item.got)) return '';
  const s = Math.round((item.total - item.got) / item.rate);
  if (s < 60) return `${s} s left`;
  if (s < 3600) return `${Math.round(s / 60)} min left`;
  return `${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min left`;
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function btn(label, cls, title, fn) {
  const b = el('button', cls, label);
  b.type = 'button';
  if (title) b.title = title;
  b.addEventListener('click', fn);
  return b;
}

function act(p) {
  Promise.resolve(p).then(refresh, refresh);
}

function releaseButton(item) {
  const key = `r${item.id}`;
  if (item.verdict === 'clean') return btn('Release', 'primary', 'Save it to the folder above', () => act(window.dd.release(item.id, false)));
  const first = item.verdict === 'program' ? 'Release program' : 'Release anyway';
  if (armed.get(key)) {
    return btn('Click again to release', 'danger', 'Save it to the folder above even so', () => {
      armed.delete(key);
      act(window.dd.release(item.id, true));
    });
  }
  return btn(first, 'warn', 'Asks once more before saving', () => {
    armed.set(key, true);
    setTimeout(() => {
      armed.delete(key);
      render(last);
    }, 5000);
    render(last);
  });
}

function actions(item, index, count) {
  const box = el('div', 'actions');
  const add = (b) => box.appendChild(b);
  const s = item.state;
  if (s === 'waiting' || s === 'paused') {
    const up = btn('Up', '', 'Move up the queue', () => act(window.dd.move(item.id, -1)));
    up.disabled = index === 0;
    const down = btn('Down', '', 'Move down the queue', () => act(window.dd.move(item.id, 1)));
    down.disabled = index === count - 1;
    add(up);
    add(down);
  }
  if (s === 'waiting' || s === 'fetching') add(btn('Pause', '', 'Keep what has arrived and move on', () => act(window.dd.pause(item.id))));
  if (s === 'paused') add(btn('Resume', 'primary', 'Back in the queue, from where it stopped', () => act(window.dd.resume(item.id))));
  if (s === 'room') add(btn('Stage on disk', 'warn', 'Download it to a private folder on disk instead of RAM; it is still checked there before release', () => act(window.dd.stageDisk(item.id))));
  if (s === 'login') {
    add(btn('Open in browser', '', 'Open the link in your default browser to sign in', () => act(window.dd.openBrowser(item.id))));
    const nb = btn('Open in Null Browser', '', last && last.nullbrowser ? 'Open the link in Null Browser to sign in there, then send it back with its sign-in' : 'Needs Null Browser 0.22.0 or later, added to your menu', () => act(window.dd.openNullBrowser(item.id)));
    nb.disabled = !(last && last.nullbrowser);
    add(nb);
    add(btn(forms.has(item.id) ? 'Hide sign-in' : 'Add sign-in…', 'warn', 'Paste a Cookie or Authorization value for this one file', () => {
      if (forms.has(item.id)) forms.delete(item.id);
      else forms.add(item.id);
      render(last);
    }));
  }
  if (item.signin && s !== 'login') add(btn('Forget sign-in', '', 'Drop the pasted sign-in now', () => act(window.dd.forgetSignin(item.id))));
  if (s === 'page') {
    const open = picks.has(item.id);
    add(btn(open ? 'Hide files' : 'Choose files…', 'primary', 'Tick the files on this page to queue', () => {
      if (open) picks.delete(item.id);
      else picks.set(item.id, { ticked: new Set() });
      render(last);
    }));
    add(btn('Download the page itself', '', 'Save the page as a file instead', () => act(window.dd.pageAsFile(item.id))));
    for (const f of (item.page && item.page.feeds) || []) add(btn(`Open feed: ${f.title}`, 'warn', `Read the feed at ${f.href}`, () => act(window.dd.pageFeed(item.id, f.href))));
  }
  if (s === 'feed') {
    const open = picks.has(item.id);
    add(btn(open ? 'Hide episodes' : 'Choose episodes…', 'primary', 'Tick the episodes to download', () => {
      if (open) picks.delete(item.id);
      else picks.set(item.id, { ticked: new Set() });
      render(last);
    }));
    const on = item.feed && following(item.feed.url);
    add(btn(on ? 'Unfollow' : 'Follow', on ? '' : 'warn', on ? 'Stop adding new episodes of this feed' : 'Add new episodes of this feed to the queue when the app starts and every 6 hours', () => act(on ? window.dd.feedUnfollow(item.feed.url) : window.dd.feedFollow(item.id))));
    add(btn('Download the feed itself', '', 'Save the feed file instead', () => act(window.dd.pageAsFile(item.id))));
  }
  if (s === 'failed' || s === 'login' || s === 'room') add(btn('Retry', 'primary', 'Back in the queue, from where it stopped', () => act(window.dd.resume(item.id))));
  if (s === 'ready') add(releaseButton(item));
  if (s === 'ready') add(btn(verifies.has(item.id) ? 'Hide verify' : 'Verify SHA-256…', '', 'Check the file against a SHA-256 the publisher gives', () => {
    if (verifies.has(item.id)) verifies.delete(item.id);
    else verifies.add(item.id);
    render(last);
  }));
  if (s === 'ready' && item.verdict !== 'clean') {
    if (!item.look) add(btn('Look inside', '', 'Find the hidden parts and show what they say; nothing is sent anywhere', () => act(window.dd.lookInside(item.id))));
    if (item.look && item.look.cleanable && item.look.regions.length) add(btn('Make clean copy', 'primary', 'Rebuild the file from its own parts only, check it again, and add it ready to release; the original stays held', () => act(window.dd.cleanCopy(item.id))));
    add(btn(labs.has(item.id) ? 'Hide analysis' : 'Analyze…', 'warn', 'Send the hidden parts to Claude or Gemini for a second opinion', () => {
      if (labs.has(item.id)) labs.delete(item.id);
      else {
        labs.add(item.id);
        if (!item.look) window.dd.lookInside(item.id).then(refresh, refresh);
      }
      render(last);
    }));
  }
  if (s === 'released') {
    if (item.verdict === 'clean') add(btn('Open', 'primary', 'Open with your usual app', () => act(window.dd.open(item.id))));
    add(btn('Show in folder', '', '', () => act(window.dd.show(item.id))));
  }
  if (['waiting', 'fetching', 'paused', 'failed', 'login', 'room'].includes(s)) add(btn('Cancel', 'danger', 'Stop and delete what has arrived', () => act(window.dd.cancel(item.id))));
  if (s === 'ready') add(btn('Delete', 'danger', 'Delete it from quarantine', () => act(window.dd.cancel(item.id))));
  if (['released', 'failed', 'login', 'cancelled', 'room', 'page', 'feed', 'book'].includes(s)) add(btn('Remove', '', 'Take it off the list', () => act(window.dd.remove(item.id))));
  if (s === 'ready' && labs.has(item.id)) {
    const wrap = el('div', 'actions-wide');
    wrap.append(box, analysisPanel(item));
    return wrap;
  }
  if (s === 'ready' && verifies.has(item.id)) {
    const wrap = el('div', 'actions-wide');
    wrap.append(box, verifyForm(item));
    return wrap;
  }
  if (s === 'login' && forms.has(item.id)) {
    const wrap = el('div', 'actions-wide');
    wrap.append(box, signinForm(item));
    return wrap;
  }
  if (s === 'page' && picks.has(item.id)) {
    const wrap = el('div', 'actions-wide');
    wrap.append(box, pagePicker(item));
    return wrap;
  }
  if (s === 'book' && item.book) {
    const wrap = el('div', 'actions-wide');
    wrap.append(box, bookChooser(item));
    return wrap;
  }
  if (s === 'feed' && picks.has(item.id)) {
    const wrap = el('div', 'actions-wide');
    wrap.append(box, episodePicker(item));
    return wrap;
  }
  return box;
}

function info(item) {
  const li = el('div', 'info');
  const top = el('div', 'top');
  top.appendChild(el('span', 'name', item.name || item.url));
  top.appendChild(el('span', 'host', item.host));
  const label = item.state === 'ready' ? (item.verdict === 'clean' ? 'ready' : item.verdict === 'program' ? 'program' : 'held') : STATE_TEXT[item.state] || item.state;
  top.appendChild(el('span', `badge ${item.state}${item.state === 'ready' ? ` ${item.verdict}` : ''}`, label));
  li.appendChild(top);

  const bar = el('div', 'progress');
  const fill = el('span');
  if (item.state === 'ready' || item.state === 'released' || item.state === 'checking') {
    bar.classList.add('done');
    fill.style.width = '100%';
  } else if (item.total > 0) {
    fill.style.width = `${Math.min(100, (item.got * 100) / item.total).toFixed(1)}%`;
  } else if (item.state === 'fetching') {
    bar.classList.add('unknown');
  }
  bar.appendChild(fill);
  li.appendChild(bar);

  const meta = [];
  if (item.total > 0) meta.push(`${size(item.got)} of ${size(item.total)}`);
  else if (item.got > 0) meta.push(size(item.got));
  if (item.state === 'fetching') {
    if (item.rate > 0) meta.push(rate(item.rate));
    const l = left(item);
    if (l) meta.push(l);
  }
  if (item.label) meta.push(item.label);
  if (item.stage === 'disk' && item.state !== 'released') meta.push('staged on disk');
  if (item.saved) meta.push(item.saved);
  if (meta.length) li.appendChild(el('div', 'meta', meta.join(' · ')));

  let why = '';
  let bad = false;
  if (item.retrying) why = `${item.retrying.reason}; trying again in ${Math.max(1, Math.round((item.retrying.at - Date.now()) / 1000))} s`;
  else if (item.reason) {
    why = item.reason;
    bad = item.state === 'failed' || (item.state === 'ready' && item.verdict === 'held');
  }
  if (item.state === 'login') why = `${item.reason} Sign in with your browser, or paste a sign-in for this file.`;
  if (item.state === 'book' && item.book) {
    why = '';
    const b = item.book;
    const kind = b.site === 'gutenberg' ? `Project Gutenberg eBook #${b.id}` : `LibriVox audiobook${b.chapters.length ? `, ${b.chapters.length} chapters` : ''}${b.totalSeconds ? `, ${clock(b.totalSeconds)}` : ''}`;
    const parts = [kind, b.authors.length ? `by ${b.authors.join('; ')}` : '', b.language, b.rights].filter(Boolean);
    li.appendChild(el('div', 'meta', `${parts.join(' · ').replace(/\.+$/, '')}.${item.reason ? ` ${item.reason[0].toUpperCase()}${item.reason.slice(1)}.` : ''}`));
  }
  if (item.state === 'feed' && item.feed) {
    why = '';
    const n = item.feed.episodes.length;
    const newest = n ? item.feed.episodes[0].date : '';
    li.appendChild(el('div', 'meta', `A podcast or RSS feed: ${n} episode${n === 1 ? '' : 's'} with a file${newest ? `, newest ${newest}` : ''}.${following(item.feed.url) ? ' Following.' : ''}${item.reason ? ` ${item.reason}.` : ''}`));
  }
  if (item.state === 'page' && item.page && item.page.feeds && item.page.feeds.length) {
    li.appendChild(el('div', 'hint', `This page links ${item.page.feeds.length === 1 ? 'a feed' : `${item.page.feeds.length} feeds`}: ${item.page.feeds.map((f) => f.title).join(', ')}.`));
  }
  if (item.state === 'page' && item.page) {
    why = '';
    if (/^GitHub /.test(item.reason || '')) li.appendChild(el('div', 'meta', `${item.reason}. Choose files… lists them, newest version of each app first.`));
    else li.appendChild(el('div', 'meta', `A web page, not a file: ${item.page.total} file link${item.page.total === 1 ? '' : 's'}${item.page.total > item.page.files.length ? ` (the first ${item.page.files.length} listed)` : ''}${item.page.others ? `, ${item.page.others} other link${item.page.others === 1 ? '' : 's'} left out` : ''}.${item.reason ? ` ${item.reason}.` : ''}`));
  }
  if (item.signin) li.appendChild(el('div', 'hint', 'A pasted sign-in is held in memory for this file.'));
  if (why) li.appendChild(el('div', `reason${bad ? ' bad' : ''}`, why));
  if (item.sha && (item.state === 'ready' || item.state === 'released')) li.appendChild(el('div', 'hash', `SHA-256 ${item.sha}`));
  return li;
}

function rowFor(old, item, index, count) {
  const li = old || el('li');
  li.className = `item${item.state === 'fetching' ? ' current' : ''}`;
  li.dataset.id = String(item.id);
  li.dataset.state = item.state;
  const wait = item.retrying ? Math.round((item.retrying.at - Date.now()) / 1000) : '';
  const infoKey = JSON.stringify([item.name, item.host, item.state, item.verdict, item.label, item.got, item.total, item.rate, item.reason, item.saved, item.sha, item.stage, Boolean(item.signin), item.page ? item.page.total : 0, item.feed ? item.feed.episodes.length : 0, item.feed ? following(item.feed.url) : false, wait]);
  const actKey = JSON.stringify([last && last.nullbrowser, item.state, item.verdict, index === 0, index === count - 1, Boolean(armed.get(`r${item.id}`)), forms.has(item.id), picks.has(item.id), Boolean(item.signin), item.page ? item.page.files.length : 0, item.feed ? following(item.feed.url) : false, item.book ? item.book.formats.length : 0, Boolean(item.look), labs.has(item.id), verifies.has(item.id), item.look ? item.look.chars : 0, item.answers || null, last && last.ai ? [last.ai.claude, last.ai.gemini, last.ai.geminiModel] : null]);
  if (li.dataset.infoKey !== infoKey) {
    const fresh = info(item);
    if (li.firstChild && li.firstChild.classList.contains('info')) li.replaceChild(fresh, li.firstChild);
    else li.insertBefore(fresh, li.firstChild);
    li.dataset.infoKey = infoKey;
  }
  if (li.dataset.actKey !== actKey) {
    const fresh = actions(item, index, count);
    if (li.lastChild && (li.lastChild.classList.contains('actions') || li.lastChild.classList.contains('actions-wide'))) li.replaceChild(fresh, li.lastChild);
    else li.appendChild(fresh);
    li.dataset.actKey = actKey;
  }
  return li;
}

function render(s) {
  if (!s) return;
  last = s;
  const list = $('list');
  const old = new Map([...list.children].map((li) => [li.dataset.id, li]));
  const rows = s.items.map((it, i) => rowFor(old.get(String(it.id)), it, i, s.items.length));
  const kept = new Set(rows);
  for (const li of old.values()) if (!kept.has(li)) list.removeChild(li);
  rows.forEach((li, i) => {
    if (list.children[i] !== li) list.insertBefore(li, list.children[i] || null);
  });
  $('empty').hidden = s.items.length > 0;
  $('linestate').textContent = s.line.slow ? 'slow (small pieces)' : 'fast';
  $('linestate').className = s.line.slow ? 'slow' : 'fast';
  $('linerate').textContent = rate(s.line.rate);
  $('mode').value = s.line.mode;
  $('linksbtn').textContent = s.links ? 'Links: On' : 'Links: Off';
  $('linksbtn').classList.toggle('warn', Boolean(s.links));
  $('dest').textContent = s.dest;
  $('dest').title = s.dest;
  $('all').textContent = s.stopped ? 'Resume all' : 'Pause all';
  $('all').classList.toggle('warn', s.stopped);
  $('notice').textContent = s.notice || '';
  renderFeeds(s);
  const inc = s.incoming || [];
  $('incoming').hidden = inc.length === 0;
  const key = JSON.stringify(inc.map((x) => x.id));
  if ($('incoming-list').dataset.key !== key) {
    $('incoming-list').dataset.key = key;
    $('incoming-list').replaceChildren(...inc.map((x) => {
      const li = el('li');
      li.append(el('b', 'host', x.host), el('span', 'inc-url', x.url));
      if (x.signin) li.appendChild(el('span', 'badge login', 'with sign-in'));
      return li;
    }));
    $('incoming-add').textContent = inc.length === 1 ? 'Add it' : `Add all ${inc.length}`;
  }
}

function showLauncher(st) {
  const b = $('launcher');
  if (!st || !st.available) {
    b.hidden = true;
    return;
  }
  b.hidden = false;
  b.textContent = st.installed ? 'Remove from menu' : 'Add to menu';
  b.title = st.installed ? 'Take Null Downloader out of your applications menu and desktop, and stop nulldl: and dsdl: links opening here' : 'Copy this AppImage into your home folder, add it to your applications menu and desktop, and open nulldl: and dsdl: links here';
  b.dataset.installed = st.installed ? '1' : '';
}

function refresh() {
  return window.dd.state().then(render);
}

$('addform').addEventListener('submit', (e) => {
  e.preventDefault();
  const text = $('link').value;
  if (!text.trim()) return;
  window.dd.add(text).then((r) => {
    if (r && r.added) $('link').value = '';
    refresh();
  });
});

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
$('menu').addEventListener('change', (e) => {
  if (e.target.id === 'update') closeMenu();
});
document.addEventListener('mousedown', (e) => {
  if (!$('menu').hidden && !$('menu').contains(e.target) && !$('menubtn').contains(e.target)) closeMenu();
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closeMenu();
});
window.dd.version().then((v) => {
  $('ver').textContent = v;
});
$('update').addEventListener('change', () => {
  const v = $('update').value;
  $('update').value = '';
  if (v) act(window.dd.addUpdate(v));
});
$('linksbtn').addEventListener('click', (e) => {
  if (e.isTrusted) act(window.dd.linksToggle());
});
document.addEventListener('paste', (e) => {
  const t = e.target;
  if (e.isTrusted && t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA')) setTimeout(() => window.dd.clearClipboard(), 0);
});
$('mode').addEventListener('change', () => act(window.dd.lineMode($('mode').value)));
$('all').addEventListener('click', () => act(last && last.stopped ? window.dd.resumeAll() : window.dd.pauseAll()));
$('releaseall').addEventListener('click', () => act(window.dd.releaseAll()));
let removeArmed = false;
$('removeall').addEventListener('click', () => {
  const b = $('removeall');
  if (!removeArmed) {
    removeArmed = true;
    b.textContent = 'Click again to remove all';
    setTimeout(() => {
      removeArmed = false;
      b.textContent = 'Remove all';
    }, 5000);
    return;
  }
  removeArmed = false;
  b.textContent = 'Remove all';
  act(window.dd.removeAll());
});
$('clear').addEventListener('click', () => act(window.dd.clearFinished()));
$('folder').addEventListener('click', () => act(window.dd.chooseFolder()));

document.addEventListener('dragover', (e) => e.preventDefault());
document.addEventListener('drop', (e) => {
  e.preventDefault();
  const dt = e.dataTransfer;
  if (!dt) return;
  const text = (dt.getData('text/uri-list') || dt.getData('text/plain') || '').split('\n').filter((l) => !l.startsWith('#')).join('\n');
  if (text.trim()) act(window.dd.add(text));
});

$('incoming-add').addEventListener('click', () => act(window.dd.incomingAnswer(true)));
$('incoming-ignore').addEventListener('click', () => act(window.dd.incomingAnswer(false)));
$('feedsbtn').addEventListener('click', () => {
  feedsOpen = !feedsOpen;
  $('feedsbtn').setAttribute('aria-expanded', feedsOpen ? 'true' : 'false');
  render(last);
});
$('feeds-check').addEventListener('click', () => act(window.dd.feedCheck('')));
$('launcher').addEventListener('click', () => {
  const p = $('launcher').dataset.installed ? window.dd.removeLauncher() : window.dd.addLauncher();
  p.then((r) => {
    showLauncher(r && r.status);
    refresh();
  });
});
window.dd.launcherStatus().then(showLauncher);

window.dd.onState(render);
refresh();
setInterval(() => {
  if (last && last.items.some((i) => i.retrying)) render(last);
}, 1000);

function renderFeeds(s) {
  const list = s.feeds || [];
  $('feedsbtn').textContent = list.length ? `Feeds (${list.length})` : 'Feeds';
  $('feeds').hidden = !feedsOpen;
  if (!feedsOpen) return;
  const key = JSON.stringify(list);
  if ($('feeds-list').dataset.key === key) return;
  $('feeds-list').dataset.key = key;
  $('feeds-check').disabled = list.length === 0;
  if (!list.length) {
    $('feeds-list').replaceChildren(el('li', 'hint', 'No feeds followed. Add a feed link above, then press Follow on it.'));
    return;
  }
  $('feeds-list').replaceChildren(...list.map((f) => {
    const li = el('li');
    li.dataset.url = f.url;
    const when = f.checking ? 'checking now…' : f.checked ? `checked ${new Date(f.checked).toLocaleString()}` : 'not checked yet';
    const text = el('div', 'feed-text');
    text.append(el('b', '', f.title), el('span', 'host', `${f.host} · ${when}`));
    if (f.note) text.appendChild(el('span', 'reason', f.note));
    const acts = el('div', 'actions');
    const check = btn('Check now', '', 'Look for new episodes now', () => act(window.dd.feedCheck(f.url)));
    check.disabled = f.checking;
    acts.append(check, btn('Unfollow', 'danger', 'Stop adding new episodes', () => act(window.dd.feedUnfollow(f.url))));
    li.append(text, acts);
    return li;
  }));
}
