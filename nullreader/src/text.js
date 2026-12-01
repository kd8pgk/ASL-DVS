const path = require('node:path');

const MAX_BYTES = 32 * 1024 * 1024;

const PROSE_EXT = new Set(['', '.txt', '.text', '.asc', '.me', '.1st', '.nfo', '.diz']);
const MARKDOWN_EXT = new Set(['.md', '.markdown', '.mdown', '.mkd']);
const MONO_EXT = new Set([
  '.log', '.csv', '.tsv', '.json', '.xml', '.yaml', '.yml', '.toml', '.ini', '.conf', '.cfg', '.env',
  '.js', '.mjs', '.cjs', '.ts', '.py', '.sh', '.bash', '.c', '.h', '.cc', '.cpp', '.hpp', '.java',
  '.kt', '.kts', '.go', '.rs', '.rb', '.pl', '.php', '.lua', '.sql', '.css', '.diff', '.patch', '.srt', '.vtt',
]);

function kindOfName(name) {
  const ext = path.extname(String(name || '')).toLowerCase();
  if (MARKDOWN_EXT.has(ext)) return 'markdown';
  if (MONO_EXT.has(ext)) return 'mono';
  if (PROSE_EXT.has(ext)) return 'prose';
  return 'unknown';
}

function looksBinary(buf) {
  const n = Math.min(buf.length, 8192);
  if (n === 0) return false;
  if (buf.length >= 2 && ((buf[0] === 0xff && buf[1] === 0xfe) || (buf[0] === 0xfe && buf[1] === 0xff))) return false;
  let odd = 0;
  for (let i = 0; i < n; i += 1) {
    const b = buf[i];
    if (b === 0) return true;
    if (b < 9 || (b > 13 && b < 32 && b !== 27)) odd += 1;
  }
  return odd / n > 0.05;
}

function decode(buf) {
  if (buf.length >= 3 && buf[0] === 0xef && buf[1] === 0xbb && buf[2] === 0xbf) {
    return { text: new TextDecoder('utf-8').decode(buf.subarray(3)), encoding: 'UTF-8' };
  }
  if (buf.length >= 2 && buf[0] === 0xff && buf[1] === 0xfe) {
    return { text: new TextDecoder('utf-16le').decode(buf.subarray(2)), encoding: 'UTF-16' };
  }
  if (buf.length >= 2 && buf[0] === 0xfe && buf[1] === 0xff) {
    return { text: new TextDecoder('utf-16be').decode(buf.subarray(2)), encoding: 'UTF-16' };
  }
  try {
    return { text: new TextDecoder('utf-8', { fatal: true }).decode(buf), encoding: 'UTF-8' };
  } catch {
    return { text: new TextDecoder('windows-1252').decode(buf), encoding: 'Windows-1252' };
  }
}

function normalize(text) {
  return String(text).replace(/\r\n?/g, '\n').replace(/\u2028|\u2029/g, '\n').replace(/\t/g, '    ').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, '');
}

function splitLines(text) {
  const lines = [];
  let at = 0;
  for (const raw of text.split('\n')) {
    lines.push({ text: raw.replace(/\s+$/, ''), at });
    at += raw.length + 1;
  }
  return lines;
}

function percentile(values, p) {
  if (!values.length) return 0;
  const s = values.slice().sort((a, b) => a - b);
  return s[Math.min(s.length - 1, Math.floor(s.length * p))];
}

function wrapWidthOf(lines) {
  const lengths = lines.map((l) => l.text.trim().length).filter((n) => n > 0);
  return percentile(lengths, 0.9);
}

const HEADING_WORDS = /^(chapter|book|part|section|volume|act|scene|canto|prologue|epilogue|preface|foreword|introduction|contents|appendix|afterword|letter|stave)\b[\s.:\-\u2014]*([0-9ivxlcdm]+|[a-z]+)?\b/i;
const ROMAN = /^(?=[ivxlcdm]+\.?$)m{0,3}(cm|cd|d?c{0,3})(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})\.?$/i;

function isHeading(line) {
  const t = line.trim();
  if (!t || t.length > 70) return false;
  if (HEADING_WORDS.test(t) && t.split(/\s+/).length <= 10 && !/[,;]$/.test(t)) return true;
  if (ROMAN.test(t)) return true;
  const letters = t.replace(/[^A-Za-z\u00c0-\u024f]/g, '');
  if (letters.length >= 3 && letters === letters.toUpperCase() && letters !== letters.toLowerCase() && !/[.,;:]$/.test(t)) return true;
  return false;
}

function isRule(line) {
  const t = line.trim();
  return t.length >= 3 && t.length <= 80 && /^([*\-_=~#.\u2022\u00b7]\s*){3,}$/.test(t);
}

function indentOf(line) {
  return line.length - line.replace(/^\s+/, '').length;
}

function chunks(lines) {
  const out = [];
  let cur = [];
  for (const l of lines) {
    if (l.text.trim() === '') {
      if (cur.length) out.push(cur);
      cur = [];
    } else {
      cur.push(l);
    }
  }
  if (cur.length) out.push(cur);
  return out;
}

function joinLines(group) {
  let s = '';
  for (const l of group) {
    const t = l.text.trim();
    if (!s) s = t;
    else if (/[A-Za-z\u00c0-\u024f]-$/.test(s) && /^[a-z\u00df-\u024f]/.test(t)) s += t;
    else s += ` ${t}`;
  }
  return s;
}

function centered(line, width) {
  const ind = indentOf(line);
  const len = line.trim().length;
  return width > 0 && ind >= 8 && len < width * 0.7 && Math.abs(ind + len / 2 - width / 2) < width * 0.2;
}

function formatProse(text) {
  const lines = splitLines(normalize(text));
  const width = wrapWidthOf(lines);
  const blocks = [];
  if (width > 140) {
    for (const l of lines) {
      if (!l.text.trim()) continue;
      if (isRule(l.text)) blocks.push({ t: 'hr', at: l.at });
      else if (isHeading(l.text)) blocks.push({ t: 'h', text: l.text.trim(), at: l.at });
      else blocks.push({ t: 'p', text: l.text.trim(), at: l.at });
    }
    return { blocks, width };
  }
  const full = Math.max(20, width * 0.6);
  for (const whole of chunks(lines)) {
    let group = whole;
    while (group.length > 1 && isHeading(group[0].text) && !isHeading(group[group.length - 1].text)) {
      blocks.push({ t: 'h', text: group[0].text.trim(), at: group[0].at });
      group = group.slice(1);
    }
    if (group.length === 1) {
      const l = group[0];
      if (isRule(l.text)) blocks.push({ t: 'hr', at: l.at });
      else if (isHeading(l.text)) blocks.push({ t: 'h', text: l.text.trim(), at: l.at });
      else if (centered(l.text, width)) blocks.push({ t: 'c', text: l.text.trim(), at: l.at });
      else blocks.push({ t: 'p', text: l.text.trim(), at: l.at });
      continue;
    }
    if (group.length <= 3 && group.every((l) => isHeading(l.text))) {
      for (const l of group) blocks.push({ t: 'h', text: l.text.trim(), at: l.at });
      continue;
    }
    if (group.every((l) => centered(l.text, width))) {
      for (const l of group) blocks.push({ t: 'c', text: l.text.trim(), at: l.at });
      continue;
    }
    const body = group.slice(0, -1);
    const short = body.filter((l) => l.text.trim().length < full).length;
    const indented = group.filter((l) => indentOf(l.text) >= 2).length;
    const verse = short > body.length / 2 || (indented === group.length && short > 0);
    if (verse) {
      const cut = Math.min(...group.map((l) => indentOf(l.text)));
      blocks.push({ t: 'v', lines: group.map((l) => ({ text: l.text.slice(cut), at: l.at })), at: group[0].at });
      continue;
    }
    let para = [];
    const flush = () => {
      if (para.length) blocks.push({ t: 'p', text: joinLines(para), at: para[0].at });
      para = [];
    };
    for (let i = 0; i < group.length; i += 1) {
      const l = group[i];
      const prev = group[i - 1];
      const newPara = prev && indentOf(l.text) >= 2 && indentOf(prev.text) < 2 && group.slice(1).some((x) => indentOf(x.text) < 2);
      if (newPara) flush();
      para.push(l);
      const next = group[i + 1];
      if (next && l.text.trim().length < full * 0.75 && /[.!?:"'\u201d\u2019)]$/.test(l.text.trim())) flush();
    }
    flush();
  }
  return { blocks, width };
}

function formatPlain(text) {
  const lines = splitLines(normalize(text));
  while (lines.length && !lines[lines.length - 1].text) lines.pop();
  return { blocks: lines.map((l) => ({ t: 'l', text: l.text, at: l.at })), width: wrapWidthOf(lines) };
}

module.exports = { MAX_BYTES, kindOfName, looksBinary, decode, normalize, splitLines, wrapWidthOf, isHeading, isRule, joinLines, formatProse, formatPlain };
