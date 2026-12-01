const X = require('./xml');

const SKIP = new Set(['head', 'script', 'style', 'title', 'noscript', 'template', 'svg', 'math', 'iframe', 'object', 'embed', 'form', 'input', 'button', 'select', 'textarea', 'nav', 'audio', 'video', 'canvas', 'map']);
const BLOCK = new Set(['p', 'div', 'section', 'article', 'body', 'html', 'main', 'aside', 'header', 'footer', 'figure', 'figcaption', 'address', 'center', 'dl', 'dt', 'dd', 'caption', 'tbody', 'thead', 'tfoot', 'table', 'details', 'summary', 'hgroup']);
const HEADINGS = { h1: 1, h2: 2, h3: 3, h4: 4, h5: 4, h6: 4 };

function pageBreakMarker(el) {
  const type = `${X.attr(el, 'type')} ${el.attrs.role || ''} ${el.attrs.class || ''}`.toLowerCase();
  return /pagebreak|doc-pagebreak|\bpagenum\b|\bpage-number\b/.test(type);
}

function hidden(el) {
  const st = String(el.attrs.style || '').toLowerCase();
  return el.attrs.hidden !== undefined || /display\s*:\s*none/.test(st);
}

function externalLink(href) {
  return /^https?:\/\//i.test(String(href || '')) ? String(href).slice(0, 2048) : '';
}

function convert(root, opts = {}) {
  const out = [];
  const image = opts.image || (() => '');
  let cur = null;
  const flush = () => {
    if (cur && cur.runs.length) out.push({ t: cur.t, runs: cur.runs, ...(cur.extra || {}) });
    cur = null;
  };
  const begin = (t, extra) => {
    flush();
    cur = { t, runs: [], extra };
  };
  const push = (text, style, ctx) => {
    if (!text) return;
    if (!cur) cur = { t: ctx.quote ? 'q' : 'p', runs: [], extra: null };
    cur.runs.push({ text, b: style.b, i: style.i, code: style.code, link: style.link });
  };
  const collapse = (s, ctx) => (ctx.pre ? s : s.replace(/[ \t\r\n\f]+/g, ' '));
  const lists = [];

  function inlineRuns(el, style) {
    const saved = cur;
    cur = { t: 'x', runs: [], extra: null };
    walkChildren(el, style, { quote: false, pre: false, inline: true });
    const runs = cur.runs;
    cur = saved;
    return runs;
  }

  function walkChildren(el, style, ctx) {
    for (const c of el.children) {
      if (typeof c === 'string') push(collapse(c, ctx), style, ctx);
      else walk(c, style, ctx);
    }
  }

  function walk(el, style, ctx) {
    const n = el.local;
    if (SKIP.has(n) || hidden(el)) return;
    if (pageBreakMarker(el) && n !== 'div') return;
    if (n === 'br') {
      push('\n', style, ctx);
      return;
    }
    if (n === 'img' || n === 'image') {
      const src = X.attr(el, 'src', 'href', 'recindex');
      const alt = String(el.attrs.alt || el.attrs.title || '').trim().slice(0, 200);
      const uri = src ? image(src, el) : '';
      if (uri) {
        if (ctx.inline) push(alt ? `[${alt}]` : '', style, ctx);
        else {
          flush();
          out.push({ t: 'img', src: uri, alt });
        }
      } else if (alt) push(`[${alt}]`, style, ctx);
      return;
    }
    if (ctx.inline && (BLOCK.has(n) || HEADINGS[n] || n === 'li' || n === 'tr')) {
      push(' ', style, ctx);
      walkChildren(el, style, ctx);
      push(' ', style, ctx);
      return;
    }
    if (n === 'hr' || n === 'pagebreak') {
      flush();
      out.push({ t: 'hr' });
      return;
    }
    if (HEADINGS[n]) {
      flush();
      out.push({ t: 'h', level: HEADINGS[n], runs: inlineRuns(el, style) });
      return;
    }
    if (n === 'pre') {
      flush();
      out.push({ t: 'pre', text: X.textOf(el).replace(/\r\n?/g, '\n').replace(/^\n/, '') });
      return;
    }
    if (n === 'ul' || n === 'ol') {
      flush();
      lists.push({ ordered: n === 'ol', n: Number(el.attrs.start) > 0 ? Number(el.attrs.start) : 1 });
      walkChildren(el, style, ctx);
      flush();
      lists.pop();
      return;
    }
    if (n === 'li') {
      const list = lists[lists.length - 1] || { ordered: false, n: 1 };
      const mark = list.ordered ? `${list.n++}.` : '\u2022';
      begin('li', { depth: Math.max(0, Math.min(4, lists.length - 1)), mark });
      walkChildren(el, style, ctx);
      flush();
      return;
    }
    if (n === 'blockquote') {
      flush();
      walkChildren(el, style, { ...ctx, quote: true });
      flush();
      return;
    }
    if (n === 'tr') {
      flush();
      const cells = el.children.filter((c) => typeof c !== 'string' && (c.local === 'td' || c.local === 'th')).slice(0, 20);
      if (cells.length) out.push({ t: 'row', cells: cells.map((c) => inlineRuns(c, c.local === 'th' ? { ...style, b: true } : style)) });
      return;
    }
    if (BLOCK.has(n)) {
      flush();
      walkChildren(el, style, ctx);
      flush();
      return;
    }
    let s = style;
    if (n === 'b' || n === 'strong') s = { ...style, b: true };
    else if (n === 'i' || n === 'em' || n === 'cite' || n === 'dfn' || n === 'var') s = { ...style, i: true };
    else if (n === 'code' || n === 'kbd' || n === 'samp' || n === 'tt') s = { ...style, code: true };
    else if (n === 'a') {
      const link = externalLink(X.attr(el, 'href'));
      if (link) s = { ...style, link };
    } else if (n === 'sup' || n === 'sub') {
      push(n === 'sup' ? '^' : '_', style, ctx);
    } else if (n === 'font' || n === 'span') {
      const st = String(el.attrs.style || '').toLowerCase();
      if (/font-weight\s*:\s*(bold|[6-9]00)/.test(st)) s = { ...s, b: true };
      if (/font-style\s*:\s*italic/.test(st)) s = { ...s, i: true };
    }
    walkChildren(el, s, ctx);
  }

  walk(root.local === '#root' ? { ...root, local: 'body' } : root, {}, { quote: false, pre: false, inline: false });
  flush();
  return out;
}

function htmlToBlocks(text, opts = {}) {
  const root = X.parse(text, { html: true });
  const bodies = [];
  const seek = (el) => {
    for (const c of el.children) {
      if (typeof c === 'string') continue;
      if (c.local === 'body') bodies.push(c);
      else if (c.local !== 'head') seek(c);
    }
  };
  seek(root);
  if (!bodies.length) return convert(root, opts);
  return bodies.flatMap((b) => convert(b, opts));
}

module.exports = { convert, htmlToBlocks };
