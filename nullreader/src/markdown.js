const T = require('./text');

const MAX_RUNS = 2000;

function pushRun(out, text, style) {
  if (!text) return;
  const last = out[out.length - 1];
  if (last && last.b === style.b && last.i === style.i && last.code === style.code && last.link === style.link) {
    last.text += text;
    return;
  }
  if (out.length >= MAX_RUNS) {
    out[out.length - 1].text += text;
    return;
  }
  out.push({ text, b: Boolean(style.b), i: Boolean(style.i), code: Boolean(style.code), link: style.link || '' });
}

function closing(s, from, mark) {
  let j = s.indexOf(mark, from);
  while (j !== -1) {
    if (j > from && s[j - 1] !== ' ' && s[j - 1] !== '\\') return j;
    j = s.indexOf(mark, j + 1);
  }
  return -1;
}

function inline(s, style = {}, out = []) {
  let buf = '';
  const flush = () => {
    pushRun(out, buf, style);
    buf = '';
  };
  let i = 0;
  while (i < s.length) {
    const c = s[i];
    if (c === '\\' && i + 1 < s.length && /[\\`*_{}[\]()#+\-.!>|~]/.test(s[i + 1])) {
      buf += s[i + 1];
      i += 2;
      continue;
    }
    if (c === '`') {
      let ticks = 1;
      while (s[i + ticks] === '`') ticks += 1;
      const mark = '`'.repeat(ticks);
      const end = s.indexOf(mark, i + ticks);
      if (end !== -1) {
        flush();
        pushRun(out, s.slice(i + ticks, end).trim() || ' ', { ...style, code: true });
        i = end + ticks;
        continue;
      }
    }
    if (c === '!' && s[i + 1] === '[') {
      const m = /^!\[([^\]]*)\]\(([^)\s]*)(?:\s+"[^"]*")?\)/.exec(s.slice(i));
      if (m) {
        flush();
        pushRun(out, `[picture${m[1] ? `: ${m[1]}` : ''}]`, { ...style, i: true });
        i += m[0].length;
        continue;
      }
    }
    if (c === '[') {
      const m = /^\[([^\]]+)\]\(([^)\s]*)(?:\s+"[^"]*")?\)/.exec(s.slice(i));
      if (m) {
        flush();
        inline(m[1], { ...style, link: m[2].slice(0, 2048) || '#' }, out);
        i += m[0].length;
        continue;
      }
    }
    if ((c === '*' || c === '_') && s[i + 1] === c && s[i + 2] && s[i + 2] !== ' ') {
      const end = closing(s, i + 2, c + c);
      if (end !== -1) {
        flush();
        inline(s.slice(i + 2, end), { ...style, b: true }, out);
        i = end + 2;
        continue;
      }
    }
    if ((c === '*' || c === '_') && s[i + 1] && s[i + 1] !== ' ' && s[i + 1] !== c) {
      const wordy = c === '_' && i > 0 && /\w/.test(s[i - 1]);
      const end = wordy ? -1 : closing(s, i + 1, c);
      if (end !== -1 && !(c === '_' && /\w/.test(s[end + 1] || ''))) {
        flush();
        inline(s.slice(i + 1, end), { ...style, i: true }, out);
        i = end + 1;
        continue;
      }
    }
    if (c === '~' && s[i + 1] === '~') {
      const end = s.indexOf('~~', i + 2);
      if (end !== -1) {
        flush();
        inline(s.slice(i + 2, end), style, out);
        i = end + 2;
        continue;
      }
    }
    if (c === '<') {
      const m = /^<(https?:\/\/[^>\s]+)>/.exec(s.slice(i));
      if (m) {
        flush();
        pushRun(out, m[1], { ...style, link: m[1] });
        i += m[0].length;
        continue;
      }
      const tag = /^<\/?[a-z][a-z0-9]*(\s[^<>]*)?\/?>/i.exec(s.slice(i));
      if (tag) {
        i += tag[0].length;
        continue;
      }
    }
    buf += c;
    i += 1;
  }
  flush();
  return out;
}

function formatMarkdown(text) {
  const lines = T.splitLines(T.normalize(text));
  const blocks = [];
  let para = null;
  const endPara = () => {
    if (para) blocks.push({ t: para.t, runs: inline(para.parts.join(' ')), at: para.at, ...(para.extra || {}) });
    para = null;
  };
  let i = 0;
  while (i < lines.length) {
    const l = lines[i];
    const raw = l.text;
    const t = raw.trim();
    const fence = /^(\s{0,3})(`{3,}|~{3,})/.exec(raw);
    if (fence) {
      endPara();
      const mark = fence[2];
      const body = [];
      let j = i + 1;
      while (j < lines.length && !lines[j].text.trim().startsWith(mark)) {
        body.push(lines[j].text);
        j += 1;
      }
      blocks.push({ t: 'pre', text: body.join('\n'), at: l.at });
      i = j + 1;
      continue;
    }
    if (!t) {
      endPara();
      i += 1;
      continue;
    }
    if (/^ {4,}\S/.test(raw) && !para && !(blocks.length && blocks[blocks.length - 1].t === 'li')) {
      const body = [];
      let j = i;
      while (j < lines.length && (/^ {4,}/.test(lines[j].text) || !lines[j].text.trim())) {
        body.push(lines[j].text.slice(4));
        j += 1;
      }
      while (body.length && !body[body.length - 1].trim()) body.pop();
      blocks.push({ t: 'pre', text: body.join('\n'), at: l.at });
      i = j;
      continue;
    }
    const h = /^(#{1,6})\s+(.*?)\s*#*\s*$/.exec(t);
    if (h) {
      endPara();
      blocks.push({ t: 'h', level: h[1].length, runs: inline(h[2]), at: l.at });
      i += 1;
      continue;
    }
    if (para && para.t === 'p' && /^(=+|-+)$/.test(t)) {
      blocks.push({ t: 'h', level: t[0] === '=' ? 1 : 2, runs: inline(para.parts.join(' ')), at: para.at });
      para = null;
      i += 1;
      continue;
    }
    if (/^([*\-_])(\s*\1){2,}$/.test(t)) {
      endPara();
      blocks.push({ t: 'hr', at: l.at });
      i += 1;
      continue;
    }
    const q = /^>\s?(.*)$/.exec(t);
    if (q) {
      if (!para || para.t !== 'q') {
        endPara();
        para = { t: 'q', parts: [], at: l.at };
      }
      if (q[1].trim()) para.parts.push(q[1].trim());
      else endPara();
      i += 1;
      continue;
    }
    const li = /^(\s*)([*+-]|\d{1,9}[.)])\s+(.*)$/.exec(raw);
    if (li) {
      endPara();
      const ordered = /\d/.test(li[2]);
      const task = /^\[([ xX])\]\s+(.*)$/.exec(li[3]);
      para = {
        t: 'li',
        parts: [task ? task[2] : li[3]],
        at: l.at,
        extra: { depth: Math.min(4, Math.floor(li[1].length / 2)), mark: ordered ? li[2].replace(')', '.') : '\u2022', ...(task ? { mark: task[1] === ' ' ? '\u2610' : '\u2611' } : {}) },
      };
      i += 1;
      continue;
    }
    if (/^\|.*\|$/.test(t)) {
      endPara();
      if (!/^\|[\s:|-]+\|$/.test(t)) {
        const cells = t.slice(1, -1).split('|').map((c) => c.trim());
        blocks.push({ t: 'row', cells: cells.slice(0, 20).map((c) => inline(c)), at: l.at });
      }
      i += 1;
      continue;
    }
    if (!para) para = { t: 'p', parts: [], at: l.at };
    para.parts.push(t);
    if (/ {2,}$/.test(raw) || /\\$/.test(t)) {
      para.parts[para.parts.length - 1] = t.replace(/\\$/, '');
      endPara();
    }
    i += 1;
  }
  endPara();
  return { blocks, width: T.wrapWidthOf(lines) };
}

module.exports = { inline, formatMarkdown };
