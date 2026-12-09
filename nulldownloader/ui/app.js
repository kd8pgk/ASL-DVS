const $ = (id) => document.getElementById(id);
const { el } = Chrome;
const armed = new Map();
const CONFIRM_MS = 5000;
let last = null;
let launcher = null;

function launcherTitle() {
  const win = Boolean(launcher && launcher.win);
  if (launcher && launcher.installed) return win ? 'Take Null Downloader out of the Start menu and off the desktop, and stop nulldl: and dsdl: links opening here' : 'Take Null Downloader out of your applications menu and desktop, and stop nulldl: and dsdl: links opening here';
  return win ? 'Copy this exe into your user folder, add it to the Start menu and the desktop, and open nulldl: and dsdl: links here' : 'Copy this AppImage into your home folder, add it to your applications menu and desktop, and open nulldl: and dsdl: links here';
}

let hiddenNotice = '';
let menu = null;

function size(n) {
  if (!(n > 0)) return '0 B';
  if (n >= 1024 * 1024 * 1024) return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  if (n >= 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${n} B`;
}

function rate(n) {
  return n > 0 ? `${size(n)}/s` : '';
}

function left(item) {
  if (!(item.rate > 0) || !(item.total > item.got)) return '';
  const s = Math.round((item.total - item.got) / item.rate);
  if (s < 60) return `${s} s left`;
  if (s < 3600) return `${Math.round(s / 60)} min left`;
  return `${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min left`;
}

function clock(secs) {
  if (!(secs > 0)) return '';
  const h = Math.floor(secs / 3600);
  const m = Math.floor((secs % 3600) / 60);
  return h ? `${h} h ${m} min` : `${m} min`;
}

function ago(t) {
  if (!(t > 0)) return 'not checked yet';
  const m = Math.floor((Date.now() - t) / 60000);
  if (m < 1) return 'checked just now';
  if (m < 60) return `checked ${m} min ago`;
  if (m < 48 * 60) return `checked ${Math.floor(m / 60)} h ago`;
  return `checked ${Math.floor(m / 1440)} days ago`;
}

function folderName(p) {
  const parts = String(p || '').split(/[\\/]/).filter(Boolean);
  return parts.length ? parts[parts.length - 1] : String(p || '');
}

function following(url) {
  return Boolean(last && Array.isArray(last.feeds) && last.feeds.some((f) => f.url === url));
}

function act(p) {
  return Promise.resolve(p).then(refresh, refresh);
}

function refresh() {
  return window.dd.state().then(render);
}

function stateLabel(item) {
  switch (item.state) {
    case 'waiting': return 'Waiting';
    case 'fetching': return 'Downloading';
    case 'paused': return 'Paused';
    case 'checking': return 'Checking';
    case 'ready':
      if (item.verdict === 'clean') return `Checked: ${item.label || 'file'}, ready to release`;
      if (item.verdict === 'program') return `A program (${item.label}): released only on a second click`;
      return `Held: ${item.label || 'this file'}`;
    case 'released': return item.saved ? `Saved as ${item.saved}` : 'Saved';
    case 'failed': return 'Failed';
    case 'login': return 'Needs a sign-in';
    case 'room': return 'Needs room';
    case 'page': return /^GitHub /.test(item.reason || '') ? 'GitHub releases' : 'Web page';
    case 'feed': return `Podcast feed${item.feed && following(item.feed.url) ? ' (following)' : ''}`;
    case 'book': return bookLabel(item.book);
    default: return 'Cancelled';
  }
}

function bookLabel(book) {
  const site = book && book.site;
  if (site === 'archive') return 'Internet Archive item';
  if (site === 'commons') return 'Wikimedia Commons file';
  if (site === 'peertube') return 'PeerTube video';
  if (site === 'hls') return 'Stream';
  return 'Book';
}

function bookKind(book, long) {
  const length = long && book.totalSeconds ? `, ${clock(book.totalSeconds)}` : '';
  if (book.site === 'gutenberg') return `Project Gutenberg eBook #${book.id}`;
  if (book.site === 'librivox') return `LibriVox audiobook${book.chapters.length ? `, ${book.chapters.length} chapters` : ''}${length}`;
  if (book.site === 'archive') return `Internet Archive item ${book.ident || ''}${long && book.date ? `, ${book.date}` : ''}`.trim();
  if (book.site === 'commons') return `Wikimedia Commons file${book.attribution ? ' (its licence asks for credit)' : ''}`;
  if (book.site === 'peertube') return `PeerTube video${length}`;
  if (book.site === 'hls') return `A stream in ${book.formats.length} version${book.formats.length === 1 ? '' : 's'}`;
  return 'Book';
}

function filesBox(item) {
  const files = (item.page && item.page.files) || [];
  if (!files.length) return;
  Chrome.ticks({
    id: 'pick-files',
    title: `Files on ${item.host}`,
    text: item.page.total > files.length ? `The first ${files.length} of ${item.page.total} file links are listed.` : '',
    items: files.map((f) => ({ value: f.href, name: f.name, note: f.note ? f.note : `${f.host}${f.media ? ' · on the page' : ''}`, title: f.href })),
    quick: [{ label: 'Tick all', values: () => files.map((f) => f.href) }],
    add: 'Add ticked',
    allLabel: `Add all ${files.length}`,
    onAdd: (hrefs) => act(window.dd.pagePick(item.id, hrefs)),
  });
}

function episodesBox(item) {
  const eps = (item.feed && item.feed.episodes) || [];
  if (!eps.length) return;
  const newest = Math.min(10, eps.length);
  Chrome.ticks({
    id: 'pick-episodes',
    title: item.feed.title || item.name,
    text: 'Ticked episodes are added oldest first, right after this feed.',
    items: eps.map((e) => ({ value: e.key, name: e.title, note: [e.date, e.size ? size(e.size) : '', clock(e.duration)].filter(Boolean).join(' · '), title: e.url })),
    quick: [
      { label: 'Newest', values: () => eps.slice(0, 1).map((e) => e.key) },
      { label: 'Newest 5', values: () => eps.slice(0, 5).map((e) => e.key) },
      { label: 'Tick all', values: () => eps.map((e) => e.key) },
    ],
    add: 'Add ticked',
    allLabel: `Add newest ${newest}`,
    allValues: () => eps.slice(0, newest).map((e) => e.key),
    onAdd: (keys) => act(window.dd.feedPick(item.id, keys)),
  });
}

function bookBox(item) {
  const book = item.book;
  if (!book || !book.formats.length) return;
  const credit = el('label', 'tick');
  const c = el('input');
  c.type = 'checkbox';
  c.id = 'book-credit';
  credit.append(c, el('span', '', 'Save a credit file (title, author, licence, source)'));
  const kind = bookKind(book, false);
  if (book.attribution) c.checked = true;
  Chrome.choose({
    id: 'pick-book',
    title: item.name,
    text: book.site === 'hls' ? `${kind}. Choose one; its parts are fetched one by one into one file, right after this row.` : `${kind}. Choose a format; it is added right after this row.`,
    options: book.formats.map((f) => ({
      value: f.key,
      label: f.label,
      note: f.key === 'chapters' ? [book.totalSeconds ? clock(book.totalSeconds) : '', 'each chapter resumes on its own'].filter(Boolean).join(' · ') : [f.size ? size(f.size) : '', f.files && f.files.length > 1 ? 'each file resumes on its own' : ''].filter(Boolean).join(' · '),
    })),
    extra: book.site === 'hls' ? [] : [credit],
    ok: 'Queue',
    onOk: (key) => act(window.dd.bookQueue(item.id, key, c.checked)),
  });
}

function signinBox(item) {
  const note = el('p', '', `Sign in to ${item.host} in your browser, then copy the Cookie (or Authorization) value it sends and paste it here. It is kept in memory only, never saved, sent only to ${item.host}, and forgotten when the file is done or the app closes.`);
  const radios = el('div', 'radios');
  let kind = 'Cookie';
  for (const n of ['Cookie', 'Authorization']) {
    const l = el('label');
    const r = el('input');
    r.type = 'radio';
    r.name = 'signin-kind';
    r.value = n;
    r.checked = n === kind;
    r.addEventListener('change', () => {
      if (r.checked) kind = n;
    });
    l.append(r, el('span', '', n));
    radios.appendChild(l);
  }
  const f = Chrome.field({ placeholder: 'Paste the value', secret: true, id: 'signin-value' });
  const err = el('div', 'reason bad');
  Chrome.box({
    id: 'signin-box',
    title: `Add sign-in for ${item.name}`,
    body: [note, radios, f.wrap, err],
    onClose: () => {
      f.input.value = '';
    },
    buttons: [
      { label: 'Retry with sign-in', cls: 'primary', default: true, action: (b) => {
        window.dd.setSignin(item.id, kind, f.input.value).then((r) => {
          if (r && r.ok) {
            b.close();
            refresh();
          } else err.textContent = (r && r.message) || 'Not accepted.';
        });
        return false;
      } },
      { label: 'Cancel' },
    ],
  });
}

function verifyBox(item) {
  const f = Chrome.field({ placeholder: 'Paste the SHA-256 the publisher gives', id: 'verify-value' });
  Chrome.box({
    id: 'verify-box',
    title: `Verify ${item.name}`,
    body: [f.wrap],
    buttons: [
      { label: 'Check', cls: 'primary', default: true, action: () => {
        const text = f.input.value;
        f.input.value = '';
        act(window.dd.verifyDigest(item.id, text));
      } },
      { label: 'Cancel' },
    ],
  });
}

function keysBox() {
  const ai = (last && last.ai) || {};
  const note = el('p', '', 'Paste an API key for either or both. Keys are kept in memory only, never saved, and forgotten when the app closes or you press Forget keys.');
  const claude = Chrome.field({ label: 'Anthropic', placeholder: ai.claude ? 'Anthropic key (set; paste to replace)' : 'Anthropic API key (sk-ant-…)', secret: true, id: 'key-claude' });
  const gemini = Chrome.field({ label: 'Gemini', placeholder: ai.gemini ? 'Gemini key (set; paste to replace)' : 'Gemini API key', secret: true, id: 'key-gemini' });
  const model = Chrome.field({ label: 'Gemini model', value: ai.geminiModel || '', id: 'key-model' });
  const err = el('div', 'reason bad');
  const wipe = () => {
    claude.input.value = '';
    gemini.input.value = '';
  };
  Chrome.box({
    id: 'keys-box',
    title: 'Analysis keys',
    body: [note, claude.wrap, gemini.wrap, model.wrap, err],
    onClose: wipe,
    buttons: [
      { label: 'Use', cls: 'primary', default: true, action: (b) => {
        const jobs = [];
        if (claude.input.value.trim()) jobs.push(window.dd.aiKey('claude', claude.input.value, '').then((r) => (r && r.ok ? '' : `Anthropic: ${(r && r.message) || 'not accepted'}`)));
        if (gemini.input.value.trim()) jobs.push(window.dd.aiKey('gemini', gemini.input.value, model.input.value).then((r) => (r && r.ok ? '' : `Gemini: ${(r && r.message) || 'not accepted'}`)));
        wipe();
        Promise.all(jobs).then((problems) => {
          const bad = problems.filter(Boolean);
          if (bad.length) err.textContent = bad.join('\n');
          else b.close();
          refresh();
        });
        return false;
      } },
      { label: 'Forget keys', action: () => {
        act(window.dd.aiForget());
      } },
      { label: 'Cancel' },
    ],
  });
}

function analyzeBox(item) {
  const look = item.look;
  if (!look) return;
  const ai = (last && last.ai) || {};
  const parts = look.regions.length ? look.regions.map((r) => `• ${r.label}: bytes ${r.start}–${r.end - 1}`).join('\n') : 'No suspicious part could be pointed to.';
  const regions = el('p', '', parts);
  regions.style.whiteSpace = 'pre-line';
  const note = el('p', '', `Only this extract is sent, not the file: ${look.chars} characters${look.cut ? ' (cut to fit; the file holds more)' : ''}, with the file's name, size and why it was held. It goes straight to the company you choose, only when you press Send, and is not saved.`);
  const pre = el('pre', '', look.preview + (look.chars > look.preview.length ? `\n… ${look.chars - look.preview.length} more characters` : ''));
  const copy = look.chars ? Chrome.button('Copy extract', '', () => act(window.dd.copyExtract(item.id)), 'Copy the whole extract; the clipboard is cleared after 60 seconds') : null;
  const keys = el('p', 'hint', `Keys: Anthropic ${ai.claude ? 'set' : 'not set'}, Gemini ${ai.gemini ? `set (${ai.geminiModel})` : 'not set'}. Kept in memory only.`);
  const send = (provider) => {
    if (!ai[provider]) {
      keysBox();
      return;
    }
    act(window.dd.analyze(item.id, provider));
  };
  Chrome.box({
    id: 'analyze-box',
    title: `Analyze ${item.name}`,
    wide: true,
    body: [regions, note, pre, copy, keys],
    buttons: [
      { label: 'Send to Claude', cls: 'warn', action: () => send('claude') },
      { label: 'Send to Gemini', cls: 'warn', action: () => send('gemini') },
      { label: 'Keys…', action: () => keysBox() },
      { label: 'Close' },
    ],
  });
}

function openAnalyze(item) {
  if (item.look) {
    analyzeBox(item);
    return;
  }
  window.dd.lookInside(item.id).then(() => refresh()).then(() => {
    const fresh = last && last.items.find((i) => i.id === item.id);
    if (fresh && fresh.look) analyzeBox(fresh);
  });
}

function answersText(item) {
  const all = item.answers || {};
  return [['claude', 'Claude'], ['gemini', 'Gemini']].map(([p, who]) => {
    const a = all[p];
    if (!a) return '';
    if (a.busy) return `${who}: waiting for an answer…`;
    if (a.ok) return `${who}${a.model ? ` (${a.model})` : ''} says:\n\n${a.text}`;
    return `${who}: ${a.text}`;
  }).filter(Boolean).join('\n\n────────\n\n');
}

function answersBox(item) {
  Chrome.box({ id: 'answers-box', title: `About ${item.name}`, wide: true, body: [el('pre', '', answersText(item))] });
}

function updateBox() {
  Chrome.box({
    id: 'update-box',
    title: 'Update Null apps',
    text: 'Get the newest testing build (from the main branch) of the Null apps. You pick the files afterwards; nothing downloads until you tick it.',
    buttons: [
      { label: 'Android apps', cls: 'primary', action: () => act(window.dd.addUpdate('android')) },
      { label: 'Desktop apps', cls: 'primary', action: () => act(window.dd.addUpdate('desktop')) },
      ...(launcher && launcher.win ? [] : [{ label: 'Windows apps', cls: 'primary', id: 'update-windows', action: () => act(window.dd.addUpdate('windows')) }]),
      { label: 'Cancel' },
    ],
  });
}

function removeAll() {
  const n = last ? last.items.length : 0;
  if (!n) return;
  Chrome.confirm({
    title: `Remove all ${n}?`,
    text: `Every download is taken off the list in queue order. Ones still running or waiting are cancelled, and files not yet released are deleted from quarantine. Released files in ${folderName(last.dest)} stay.`,
    yes: 'Remove all',
    danger: true,
  }).then((yes) => {
    if (yes) act(window.dd.removeAll());
  });
}

function release(item) {
  if (item.verdict === 'clean') {
    act(window.dd.release(item.id, false));
    return;
  }
  const key = item.id;
  if ((armed.get(key) || 0) > Date.now()) {
    armed.delete(key);
    act(window.dd.release(item.id, true));
    return;
  }
  armed.set(key, Date.now() + CONFIRM_MS);
  setTimeout(() => render(last), CONFIRM_MS + 50);
  render(last);
}

function buttonsFor(item) {
  const id = item.id;
  const armedNow = (armed.get(id) || 0) > Date.now();
  const b = (label, fn, cls, title) => Chrome.button(label, cls || '', fn, title);
  const out = [];
  if (item.signin) out.push(b('Forget sign-in', () => act(window.dd.forgetSignin(id))));
  switch (item.state) {
    case 'waiting':
      out.push(b('Pause', () => act(window.dd.pause(id))), b('Up', () => act(window.dd.move(id, -1))), b('Down', () => act(window.dd.move(id, 1))), b('Cancel', () => act(window.dd.cancel(id)), 'danger'));
      break;
    case 'fetching':
      out.push(b('Pause', () => act(window.dd.pause(id))), b('Cancel', () => act(window.dd.cancel(id)), 'danger'));
      break;
    case 'paused':
      out.push(b('Resume', () => act(window.dd.resume(id)), 'primary'), b('Cancel', () => act(window.dd.cancel(id)), 'danger'));
      break;
    case 'ready': {
      const label = item.verdict === 'clean' ? 'Release' : armedNow ? 'Release now' : item.verdict === 'program' ? 'Release program' : 'Release anyway';
      out.push(b(label, () => release(item), item.verdict === 'clean' ? 'primary' : armedNow ? 'danger' : 'warn'));
      if (item.verdict !== 'clean') {
        if (!item.look) out.push(b('Look inside', () => act(window.dd.lookInside(id)), '', 'Find the hidden parts and show what they say; nothing is sent anywhere'));
        if (item.look && item.look.cleanable && item.look.regions.length) out.push(b('Make clean copy', () => act(window.dd.cleanCopy(id)), 'primary', 'Rebuild the file from its own parts only, check it again, and add it ready to release; the original stays held'));
        out.push(b('Analyze…', () => openAnalyze(item), 'warn', 'Send the hidden parts to Claude or Gemini for a second opinion'));
      }
      out.push(b('Verify SHA-256…', () => verifyBox(item), '', 'Check the file against a SHA-256 the publisher gives'));
      if (item.answers && Object.values(item.answers).some((a) => a && !a.busy)) out.push(b('Answers', () => answersBox(item)));
      out.push(b('Discard', () => act(window.dd.cancel(id)), 'danger', 'Delete it from quarantine'));
      break;
    }
    case 'released':
      if (item.verdict === 'clean') out.push(b('Open', () => act(window.dd.open(id)), 'primary', 'Open with your usual app'));
      if (item.readable) {
        const nr = b('Open in Null Reader', () => act(window.dd.openNullReader(id)), '', last && last.nullreader ? 'Open this book or document in Null Reader (it asks before it opens it)' : 'Needs Null Reader 0.8.0 or later, added to your menu');
        nr.disabled = !(last && last.nullreader);
        out.push(nr);
      }
      out.push(b('Show in folder', () => act(window.dd.show(id))), b('Remove', () => act(window.dd.remove(id))));
      break;
    case 'login': {
      out.push(b('Add sign-in…', () => signinBox(item), 'warn'), b('Open in browser', () => act(window.dd.openBrowser(id)), '', 'Open the link in your default browser to sign in (turn Links on first)'));
      const nb = b('Open in Null Browser', () => act(window.dd.openNullBrowser(id)), '', last && last.nullbrowser ? 'Open the link in Null Browser to sign in there, then send it back with its sign-in' : 'Needs Null Browser 0.22.0 or later, added to your menu');
      nb.disabled = !(last && last.nullbrowser);
      out.push(nb, b('Retry', () => act(window.dd.resume(id)), 'primary'), b('Remove', () => act(window.dd.remove(id))));
      break;
    }
    case 'room':
      out.push(b('Stage on disk', () => act(window.dd.stageDisk(id)), 'warn', 'Download it to a private folder on disk instead of RAM; it is still checked there before release'), b('Retry', () => act(window.dd.resume(id)), 'primary'), b('Cancel', () => act(window.dd.cancel(id)), 'danger'));
      break;
    case 'feed': {
      const eps = (item.feed && item.feed.episodes) || [];
      if (eps.length) out.push(b('Choose episodes', () => episodesBox(item), 'primary'));
      const on = item.feed && following(item.feed.url);
      out.push(on ? b('Unfollow', () => act(window.dd.feedUnfollow(item.feed.url))) : b('Follow', () => act(window.dd.feedFollow(id)), 'warn', 'Add new episodes of this feed to the queue when the app starts and every 6 hours'));
      out.push(b('Download the feed itself', () => act(window.dd.pageAsFile(id))), b('Remove', () => act(window.dd.remove(id))));
      break;
    }
    case 'page': {
      const files = (item.page && item.page.files) || [];
      if (files.length) out.push(b('Choose files', () => filesBox(item), 'primary'));
      for (const f of (item.page && item.page.feeds) || []) out.push(b(`Open feed: ${f.title}`, () => act(window.dd.pageFeed(id, f.href)), 'warn', `Read the feed at ${f.href}`));
      out.push(b('Download the page itself', () => act(window.dd.pageAsFile(id))), b('Open in browser', () => act(window.dd.openBrowser(id))), b('Remove', () => act(window.dd.remove(id))));
      break;
    }
    case 'book':
      if (item.book && item.book.formats.length) out.push(b('Choose format', () => bookBox(item), 'primary'));
      out.push(b('Remove', () => act(window.dd.remove(id))));
      break;
    case 'failed':
      out.push(b('Retry', () => act(window.dd.resume(id)), 'primary'), b('Remove', () => act(window.dd.remove(id))));
      break;
    case 'cancelled':
      out.push(b('Remove', () => act(window.dd.remove(id))));
      break;
    default:
      break;
  }
  return out;
}

function details(item) {
  const lines = [];
  if (item.state === 'book' && item.book) {
    const bk = item.book;
    const kind = bookKind(bk, true);
    lines.push(`${[kind, bk.authors.length ? `by ${bk.authors.join('; ')}` : '', bk.language, bk.rights].filter(Boolean).join(' · ').replace(/\.+$/, '')}.`);
  }
  if (item.state === 'feed' && item.feed) {
    const n = item.feed.episodes.length;
    const newest = n ? item.feed.episodes[0].date : '';
    lines.push(`A podcast or RSS feed: ${n} episode${n === 1 ? '' : 's'} with a file${newest ? `, newest ${newest}` : ''}.`);
  }
  if (item.state === 'page' && item.page) {
    if (/^GitHub /.test(item.reason || '')) lines.push(`${item.reason}. Choose files lists them, newest version of each app first.`);
    else lines.push(`A web page, not a file: ${item.page.total} file link${item.page.total === 1 ? '' : 's'}${item.page.total > item.page.files.length ? ` (the first ${item.page.files.length} listed)` : ''}${item.page.others ? `, ${item.page.others} other link${item.page.others === 1 ? '' : 's'} left out` : ''}.`);
    if (item.page.feeds && item.page.feeds.length) lines.push(`This page links ${item.page.feeds.length === 1 ? 'a feed' : `${item.page.feeds.length} feeds`}: ${item.page.feeds.map((f) => f.title).join(', ')}.`);
  }
  return lines;
}

function reasonOf(item) {
  const out = [];
  if (item.retrying) out.push(`${item.retrying.reason}; trying again in ${Math.max(1, Math.round((item.retrying.at - Date.now()) / 1000))} s`);
  else if (item.reason && !(item.state === 'page' && /^GitHub /.test(item.reason))) out.push(item.reason);
  if (item.state === 'login') out.push('Sign in with your browser, or paste a sign-in for this file.');
  if (item.signin) out.push(`A sign-in is held in memory for this file, sent only to ${item.host}.`);
  for (const [p, who] of [['claude', 'Claude'], ['gemini', 'Gemini']]) if (item.answers && item.answers[p] && item.answers[p].busy) out.push(`Waiting for ${who}… (this can take a minute or two)`);
  if ((armed.get(item.id) || 0) > Date.now()) out.push(`Click again to release it to ${folderName(last && last.dest)}.`);
  return out.join('\n');
}

function rowFor(old, item) {
  const li = old || el('li');
  li.className = `item${item.state === 'fetching' ? ' current' : ''}`;
  li.dataset.id = String(item.id);
  li.dataset.state = item.state;
  const sizeText = item.total > 0 ? `${size(item.got)} of ${size(item.total)}` : item.got > 0 ? size(item.got) : '';
  const meta = [item.host, sizeText, item.state === 'fetching' ? rate(item.rate) : '', item.state === 'fetching' ? left(item) : '', item.stage === 'disk' && item.state !== 'released' ? 'staged on disk' : ''].filter(Boolean);
  const reason = reasonOf(item);
  const infoKey = JSON.stringify([item.name, item.url, stateLabel(item), meta, reason, details(item), item.sha, item.total, item.got, item.state, item.verdict]);
  if (li.dataset.infoKey !== infoKey) {
    const info = el('div', 'info');
    info.appendChild(el('div', 'name', item.name || item.url));
    const m = el('div', 'meta');
    m.append(el('span', `st ${item.state}${item.state === 'ready' ? ` ${item.verdict}` : ''}`, stateLabel(item)));
    if (meta.length) m.append(` · ${meta.join(' · ')}`);
    info.appendChild(m);
    const showBar = ['fetching', 'paused', 'checking'].includes(item.state) || (item.state === 'waiting' && item.got > 0);
    if (showBar) {
      const bar = el('div', 'progress');
      const fill = el('span');
      if (item.state === 'checking') {
        bar.classList.add('done');
        fill.style.width = '100%';
      } else if (item.total > 0) fill.style.width = `${Math.min(100, (item.got * 100) / item.total).toFixed(1)}%`;
      else if (item.state === 'fetching') bar.classList.add('unknown');
      bar.appendChild(fill);
      info.appendChild(bar);
    }
    for (const d of details(item)) info.appendChild(el('div', 'meta', d));
    if (reason) info.appendChild(el('div', `reason${item.state === 'failed' || (item.state === 'ready' && item.verdict === 'held') ? ' bad' : ''}`, reason));
    if (item.sha && (item.state === 'ready' || item.state === 'released')) info.appendChild(el('div', 'hash', `SHA-256 ${item.sha}`));
    if (li.firstChild && li.firstChild.classList.contains('info')) li.replaceChild(info, li.firstChild);
    else li.insertBefore(info, li.firstChild);
    li.dataset.infoKey = infoKey;
  }
  const actKey = JSON.stringify([last && last.nullbrowser, item.state, item.verdict, (armed.get(item.id) || 0) > Date.now(), Boolean(item.signin), item.page ? [item.page.files.length, (item.page.feeds || []).length] : 0, item.feed ? [item.feed.episodes.length, following(item.feed.url)] : 0, item.book ? item.book.formats.length : 0, Boolean(item.look), item.look ? [item.look.cleanable, item.look.regions.length] : 0, item.answers ? Object.values(item.answers).map((a) => a && a.busy) : 0]);
  if (li.dataset.actKey !== actKey) {
    const box = el('div', 'actions');
    box.append(...buttonsFor(item));
    if (li.lastChild && li.lastChild.classList.contains('actions')) li.replaceChild(box, li.lastChild);
    else li.appendChild(box);
    li.dataset.actKey = actKey;
  }
  return li;
}

function lineText(s) {
  const parts = [];
  if (s.stopped) parts.push('Paused: press Resume all in the menu.');
  if (s.line.slow) parts.push('Slow line: files come in 256 KB pieces.');
  if (s.line.rate > 0) parts.push(`Last speed ${rate(s.line.rate)}.`);
  return parts.length ? parts.join(' ') : 'One file at a time, in the order of the queue.';
}

function renderFeeds(s) {
  const list = s.feeds || [];
  $('feeds').hidden = list.length === 0;
  const key = JSON.stringify([list, Math.floor(Date.now() / 60000)]);
  if ($('feeds-list').dataset.key === key) return;
  $('feeds-list').dataset.key = key;
  $('feeds-list').replaceChildren(...list.map((f) => {
    const li = el('li');
    li.dataset.url = f.url;
    const text = el('div', 'feed-text');
    text.append(el('b', '', f.title), el('span', 'host', [f.host, f.checking ? 'checking now…' : ago(f.checked), f.note].filter(Boolean).join(' · ')));
    const acts = el('div', 'actions');
    const check = Chrome.button('Check now', '', () => act(window.dd.feedCheck(f.url)), 'Look for new episodes now');
    check.disabled = f.checking;
    acts.append(check, Chrome.button('Unfollow', 'danger', () => act(window.dd.feedUnfollow(f.url)), 'Stop adding new episodes'));
    li.append(text, acts);
    return li;
  }));
}

function renderIncoming(s) {
  const inc = s.incoming || [];
  $('incoming').hidden = inc.length === 0;
  const key = JSON.stringify(inc.map((x) => [x.id, x.from]));
  if ($('incoming-list').dataset.key === key) return;
  $('incoming-list').dataset.key = key;
  const froms = [...new Set(inc.map((x) => x.from).filter(Boolean))];
  $('incoming-h').textContent = froms.length === 1 ? `Add to queue? (from ${froms[0]})` : 'Add to queue?';
  const rows = inc.slice(0, 10).map((x) => {
    const li = el('li');
    li.append(el('b', 'host', x.host), el('span', 'inc-url', x.url));
    if (froms.length > 1 && x.from) li.appendChild(el('span', 'host', `from ${x.from}`));
    if (x.signin) li.appendChild(el('span', 'badge login', `with a sign-in for ${x.host}`));
    return li;
  });
  if (inc.length > 10) rows.push(el('li', 'hint', `…and ${inc.length - 10} more`));
  $('incoming-list').replaceChildren(...rows);
}

function render(s) {
  if (!s) return;
  last = s;
  const list = $('list');
  const old = new Map([...list.children].map((li) => [li.dataset.id, li]));
  const rows = s.items.map((it) => rowFor(old.get(String(it.id)), it));
  const kept = new Set(rows);
  for (const li of old.values()) if (!kept.has(li)) list.removeChild(li);
  rows.forEach((li, i) => {
    if (list.children[i] !== li) list.insertBefore(li, list.children[i] || null);
  });
  $('empty').hidden = s.items.length > 0;
  $('linetext').textContent = lineText(s);
  $('linetext').className = s.line.slow ? 'slow' : '';
  $('dest').textContent = s.dest;
  $('dest').title = s.dest;
  const notice = s.notice || '';
  if (notice !== hiddenNotice) hiddenNotice = '';
  $('notice').textContent = hiddenNotice ? '' : notice;
  $('notice').hidden = !notice || Boolean(hiddenNotice);
  renderFeeds(s);
  renderIncoming(s);
  if (menu) menu.refresh();
}

const MODE_NEXT = { auto: 'on', on: 'off', off: 'auto' };
const MODE_LABEL = { auto: 'Auto', on: 'Slow', off: 'Fast' };

menu = Chrome.menu($('menubtn'), $('menu'), [
  { id: 'all', keep: true, label: () => (last && last.stopped ? 'Resume all' : 'Pause all'), cls: () => (last && last.stopped ? 'warn' : ''), title: 'Stop the queue after the current file, or start it again', action: () => act(last && last.stopped ? window.dd.resumeAll() : window.dd.pauseAll()) },
  { id: 'clear', label: 'Clear finished', title: 'Take saved and cancelled files off the list', action: () => act(window.dd.clearFinished()) },
  { id: 'update', label: 'Update Null apps…', title: 'Look up the newest testing builds of the Null apps', action: () => updateBox() },
  { id: 'linksbtn', keep: true, deliberate: true, label: () => (last && last.links ? 'Links: On (one link)' : 'Links: Off'), cls: () => (last && last.links ? 'warn' : ''), title: 'Let one link open in your browser (turns itself off after one use or a minute)', action: () => act(window.dd.linksToggle()) },
  { id: 'linebtn', keep: true, label: () => `Line: ${MODE_LABEL[last ? last.line.mode : 'off'] || 'Fast'}`, title: 'Slow line: fetch in small pieces so a drop loses little. Auto turns it on when the line is slow.', action: () => act(window.dd.lineMode(MODE_NEXT[last ? last.line.mode : 'off'] || 'auto')) },
  { id: 'folder', label: () => `Save to: ${folderName(last && last.dest)}…`, title: () => (last ? `Released files go to ${last.dest}` : ''), action: () => act(window.dd.chooseFolder()) },
  { id: 'launcher', shown: () => Boolean(launcher && launcher.available), label: () => (launcher && launcher.installed ? 'Remove from menu' : 'Add to menu'), title: launcherTitle, action: () => {
    const p = launcher && launcher.installed ? window.dd.removeLauncher() : window.dd.addLauncher();
    p.then((r) => {
      if (r && r.status) launcher = r.status;
      refresh();
    });
  } },
]);

$('addform').addEventListener('submit', (e) => {
  e.preventDefault();
  const text = $('link').value;
  if (!text.trim()) return;
  window.dd.add(text).then((r) => {
    if (r && r.added) $('link').value = '';
    refresh();
  });
});
document.addEventListener('paste', (e) => {
  const t = e.target;
  if (e.isTrusted && t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA')) setTimeout(() => window.dd.clearClipboard(), 0);
});
document.addEventListener('dragover', (e) => e.preventDefault());
document.addEventListener('drop', (e) => {
  e.preventDefault();
  const dt = e.dataTransfer;
  if (!dt) return;
  const text = (dt.getData('text/uri-list') || dt.getData('text/plain') || '').split('\n').filter((l) => !l.startsWith('#')).join('\n');
  if (text.trim()) act(window.dd.add(text));
});
$('notice').addEventListener('click', () => {
  hiddenNotice = (last && last.notice) || '';
  render(last);
});
$('releaseall').addEventListener('click', () => act(window.dd.releaseAll()));
$('removeall').addEventListener('click', removeAll);
$('incoming-add').addEventListener('click', () => act(window.dd.incomingAnswer(true)));
$('incoming-ignore').addEventListener('click', () => act(window.dd.incomingAnswer(false)));
$('feeds-check').addEventListener('click', () => act(window.dd.feedCheck('')));

window.dd.version().then((v) => {
  $('ver').textContent = v;
});
window.dd.launcherStatus().then((st) => {
  launcher = st || null;
  if (menu) menu.refresh();
});
window.dd.onState(render);
refresh();
setInterval(() => {
  if (last && last.items.some((i) => i.retrying)) render(last);
}, 1000);
