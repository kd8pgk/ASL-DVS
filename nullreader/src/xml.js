const MAX_NODES = 400000;
const MAX_DEPTH = 256;

const VOID = new Set(['br', 'img', 'hr', 'meta', 'link', 'input', 'col', 'area', 'base', 'wbr', 'source', 'param', 'embed', 'track']);
const RAW = new Set(['script', 'style']);

const NAMED = {
  amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: '\u00a0', shy: '\u00ad', ensp: '\u2002', emsp: '\u2003', thinsp: '\u2009',
  zwnj: '\u200c', zwj: '\u200d', ndash: '\u2013', mdash: '\u2014', lsquo: '\u2018', rsquo: '\u2019', sbquo: '\u201a', ldquo: '\u201c',
  rdquo: '\u201d', bdquo: '\u201e', dagger: '\u2020', Dagger: '\u2021', bull: '\u2022', hellip: '\u2026', prime: '\u2032', Prime: '\u2033',
  lsaquo: '\u2039', rsaquo: '\u203a', laquo: '\u00ab', raquo: '\u00bb', copy: '\u00a9', reg: '\u00ae', trade: '\u2122', deg: '\u00b0',
  plusmn: '\u00b1', times: '\u00d7', divide: '\u00f7', frac12: '\u00bd', frac14: '\u00bc', frac34: '\u00be', sup1: '\u00b9', sup2: '\u00b2',
  sup3: '\u00b3', middot: '\u00b7', para: '\u00b6', sect: '\u00a7', cent: '\u00a2', pound: '\u00a3', euro: '\u20ac', yen: '\u00a5',
  iexcl: '\u00a1', iquest: '\u00bf', ordf: '\u00aa', ordm: '\u00ba', not: '\u00ac', macr: '\u00af', acute: '\u00b4', micro: '\u00b5',
  cedil: '\u00b8', uml: '\u00a8', larr: '\u2190', rarr: '\u2192', uarr: '\u2191', darr: '\u2193', harr: '\u2194', minus: '\u2212',
  Agrave: '\u00c0', Aacute: '\u00c1', Acirc: '\u00c2', Atilde: '\u00c3', Auml: '\u00c4', Aring: '\u00c5', AElig: '\u00c6', Ccedil: '\u00c7',
  Egrave: '\u00c8', Eacute: '\u00c9', Ecirc: '\u00ca', Euml: '\u00cb', Igrave: '\u00cc', Iacute: '\u00cd', Icirc: '\u00ce', Iuml: '\u00cf',
  ETH: '\u00d0', Ntilde: '\u00d1', Ograve: '\u00d2', Oacute: '\u00d3', Ocirc: '\u00d4', Otilde: '\u00d5', Ouml: '\u00d6', Oslash: '\u00d8',
  Ugrave: '\u00d9', Uacute: '\u00da', Ucirc: '\u00db', Uuml: '\u00dc', Yacute: '\u00dd', THORN: '\u00de', szlig: '\u00df',
  agrave: '\u00e0', aacute: '\u00e1', acirc: '\u00e2', atilde: '\u00e3', auml: '\u00e4', aring: '\u00e5', aelig: '\u00e6', ccedil: '\u00e7',
  egrave: '\u00e8', eacute: '\u00e9', ecirc: '\u00ea', euml: '\u00eb', igrave: '\u00ec', iacute: '\u00ed', icirc: '\u00ee', iuml: '\u00ef',
  eth: '\u00f0', ntilde: '\u00f1', ograve: '\u00f2', oacute: '\u00f3', ocirc: '\u00f4', otilde: '\u00f5', ouml: '\u00f6', oslash: '\u00f8',
  ugrave: '\u00f9', uacute: '\u00fa', ucirc: '\u00fb', uuml: '\u00fc', yacute: '\u00fd', thorn: '\u00fe', yuml: '\u00ff',
  OElig: '\u0152', oelig: '\u0153', Scaron: '\u0160', scaron: '\u0161', Yuml: '\u0178', fnof: '\u0192', circ: '\u02c6', tilde: '\u02dc',
  alpha: '\u03b1', beta: '\u03b2', gamma: '\u03b3', delta: '\u03b4', pi: '\u03c0', sigma: '\u03c3', omega: '\u03c9', infin: '\u221e',
};

const TAG = /<(\/?)([A-Za-z_][\w:.-]{0,200})((?:[^>"']|"[^"]{0,8192}"|'[^']{0,8192}'){0,4096})>/y;

function decodeEntities(s) {
  if (s.indexOf('&') === -1) return s;
  return s.replace(/&(#x[0-9a-f]{1,6}|#[0-9]{1,7}|[a-z][a-z0-9]{1,31});/gi, (m, e) => {
    if (e[0] === '#') {
      const n = e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
      if (!Number.isFinite(n) || n <= 0 || n > 0x10ffff || (n >= 0xd800 && n <= 0xdfff)) return '\ufffd';
      return String.fromCodePoint(n);
    }
    return Object.prototype.hasOwnProperty.call(NAMED, e) ? NAMED[e] : m;
  });
}

function node(name, attrs) {
  const lower = name.toLowerCase();
  const k = lower.indexOf(':');
  return { name: lower, local: k === -1 ? lower : lower.slice(k + 1), attrs, children: [] };
}

function parseAttrs(src) {
  const attrs = {};
  const re = /([^\s=/>"']+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g;
  let m;
  let n = 0;
  while ((m = re.exec(src)) && n < 200) {
    n += 1;
    const v = m[2] !== undefined ? m[2] : m[3] !== undefined ? m[3] : m[4] !== undefined ? m[4] : '';
    const key = m[1].toLowerCase();
    if (!(key in attrs)) attrs[key] = decodeEntities(v);
  }
  return attrs;
}

function parse(text, { html = false } = {}) {
  const src = String(text);
  const root = node('#root', {});
  const stack = [root];
  let count = 0;
  let i = 0;
  let lowerSrc = null;
  const top = () => stack[stack.length - 1];
  const addText = (t) => {
    if (!t) return;
    const parent = top();
    const last = parent.children[parent.children.length - 1];
    if (typeof last === 'string') parent.children[parent.children.length - 1] = last + t;
    else {
      parent.children.push(t);
      count += 1;
    }
  };
  while (i < src.length) {
    if (count > MAX_NODES) throw new Error('the document is too large to read');
    const lt = src.indexOf('<', i);
    if (lt === -1) {
      addText(decodeEntities(src.slice(i)));
      break;
    }
    if (lt > i) addText(decodeEntities(src.slice(i, lt)));
    if (src.startsWith('<!--', lt)) {
      const e = src.indexOf('-->', lt + 4);
      i = e === -1 ? src.length : e + 3;
      continue;
    }
    if (src.startsWith('<![CDATA[', lt)) {
      const e = src.indexOf(']]>', lt + 9);
      addText(src.slice(lt + 9, e === -1 ? src.length : e));
      i = e === -1 ? src.length : e + 3;
      continue;
    }
    if (src[lt + 1] === '!' || src[lt + 1] === '?') {
      let e = src.indexOf('>', lt + 2);
      if (src.startsWith('<!DOCTYPE', lt) || src.startsWith('<!doctype', lt)) {
        const b = src.indexOf('[', lt);
        if (b !== -1 && (e === -1 || b < e)) {
          const close = src.indexOf(']>', b);
          e = close === -1 ? -1 : close + 1;
        }
      }
      i = e === -1 ? src.length : e + 1;
      continue;
    }
    TAG.lastIndex = lt;
    const m = TAG.exec(src);
    if (!m) {
      addText('<');
      i = lt + 1;
      continue;
    }
    i = lt + m[0].length;
    const name = m[2];
    const lower = name.toLowerCase();
    if (m[1]) {
      for (let d = stack.length - 1; d > 0; d -= 1) {
        if (stack[d].name === lower) {
          stack.length = d;
          break;
        }
      }
      continue;
    }
    let rest = m[3];
    const selfClose = /\/\s*$/.test(rest);
    if (selfClose) rest = rest.replace(/\/\s*$/, '');
    const el = node(name, parseAttrs(rest));
    top().children.push(el);
    count += 1;
    if (selfClose || (html && VOID.has(el.local))) continue;
    if (html && RAW.has(el.local)) {
      if (lowerSrc === null) lowerSrc = src.toLowerCase();
      const close = lowerSrc.indexOf(`</${lower}`, i);
      i = close === -1 ? src.length : src.indexOf('>', close) + 1 || src.length;
      continue;
    }
    if (stack.length >= MAX_DEPTH) continue;
    stack.push(el);
  }
  return root;
}

function find(el, pred, out = [], limit = 100000) {
  for (const c of el.children) {
    if (typeof c === 'string') continue;
    if (pred(c)) out.push(c);
    if (out.length >= limit) break;
    find(c, pred, out, limit);
  }
  return out;
}

function first(el, local) {
  return find(el, (c) => c.local === local, [], 1)[0] || null;
}

function textOf(el) {
  if (typeof el === 'string') return el;
  let s = '';
  for (const c of el.children) s += textOf(c);
  return s;
}

function attr(el, ...names) {
  for (const n of names) {
    const k = n.toLowerCase();
    if (el.attrs[k] !== undefined) return el.attrs[k];
    for (const key of Object.keys(el.attrs)) if (key.endsWith(`:${k}`)) return el.attrs[key];
  }
  return '';
}

module.exports = { parse, find, first, textOf, attr, decodeEntities };
