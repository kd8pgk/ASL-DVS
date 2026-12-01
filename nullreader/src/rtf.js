const B = require('./blocks');

const SKIP_DEST = new Set(['fonttbl', 'colortbl', 'stylesheet', 'info', 'pict', 'header', 'footer', 'headerl', 'headerr', 'headerf', 'footerl', 'footerr', 'footerf', 'footnote', 'listtable', 'listoverridetable', 'revtbl', 'rsidtbl', 'generator', 'xmlnstbl', 'themedata', 'colorschememapping', 'latentstyles', 'datastore', 'object', 'fldinst', 'bkmkstart', 'bkmkend', 'nonshppict', 'shp', 'mmathpr', 'pgdsctbl', 'filetbl', 'listtext', 'pntext', 'pntxta', 'pntxtb']);
const SYMBOLS = { emdash: '\u2014', endash: '\u2013', lquote: '\u2018', rquote: '\u2019', ldblquote: '\u201c', rdblquote: '\u201d', bullet: '\u2022', emspace: '\u2003', enspace: '\u2002', qmspace: '\u2005', tab: '\t', line: '\n', '~': '\u00a0', '_': '\u2011', '-': '\u00ad' };

function decoderFor(cp) {
  try {
    return new TextDecoder(cp === 65001 ? 'utf-8' : `windows-${cp}`);
  } catch {
    return new TextDecoder('windows-1252');
  }
}

function readRtf(buf) {
  const src = buf.toString('latin1');
  if (!src.startsWith('{\\rtf')) throw new Error('this is not an RTF file');
  const raw = [];
  let runs = [];
  let para = { level: 0, list: false };
  let state = { b: false, i: false, skip: false, uc: 1 };
  const stack = [];
  let decoder = decoderFor(1252);
  let bytes = [];
  let pendingSkip = 0;
  let title = '';
  let inTitle = false;
  const flushBytes = () => {
    if (!bytes.length) return;
    emit(decoder.decode(Buffer.from(bytes)));
    bytes = [];
  };
  function emit(text) {
    if (!text) return;
    if (inTitle) {
      title += text;
      return;
    }
    if (state.skip) return;
    runs.push({ text, b: state.b, i: state.i });
  }
  const endPara = () => {
    flushBytes();
    if (para.level) raw.push({ t: 'h', level: Math.min(4, para.level), runs });
    else if (para.list) raw.push({ t: 'li', depth: 0, mark: '\u2022', runs });
    else raw.push({ t: 'p', runs });
    runs = [];
  };
  let i = 0;
  while (i < src.length) {
    const c = src[i];
    if (c === '{') {
      flushBytes();
      if (stack.length > 400) throw new Error('the RTF file nests too deeply');
      stack.push({ ...state, inTitle });
      i += 1;
      if (src.startsWith('\\*', i)) {
        state = { ...state, skip: true };
        i += 2;
      }
      continue;
    }
    if (c === '}') {
      flushBytes();
      const prev = stack.pop();
      if (prev) {
        state = prev;
        inTitle = prev.inTitle;
      }
      i += 1;
      continue;
    }
    if (c === '\\') {
      const next = src[i + 1];
      if (next === '\\' || next === '{' || next === '}') {
        if (pendingSkip > 0) pendingSkip -= 1;
        else bytes.push(next.charCodeAt(0));
        i += 2;
        continue;
      }
      if (next === "'") {
        const hex = parseInt(src.substr(i + 2, 2), 16);
        if (pendingSkip > 0) pendingSkip -= 1;
        else if (Number.isFinite(hex)) bytes.push(hex);
        i += 4;
        continue;
      }
      if (next === '~' || next === '_' || next === '-') {
        flushBytes();
        if (next !== '-') emit(SYMBOLS[next]);
        i += 2;
        continue;
      }
      const m = /^\\([a-zA-Z]{1,32})(-?\d{1,10})? ?/.exec(src.slice(i, i + 48));
      if (!m) {
        i += 2;
        continue;
      }
      i += m[0].length;
      const word = m[1];
      const arg = m[2] === undefined ? null : Number(m[2]);
      if (SKIP_DEST.has(word)) {
        state = { ...state, skip: true };
        continue;
      }
      switch (word) {
        case 'ansicpg':
          decoder = decoderFor(arg);
          break;
        case 'title':
          inTitle = true;
          break;
        case 'par':
        case 'sect':
        case 'page':
          endPara();
          if (word === 'page') raw.push({ t: 'hr' });
          break;
        case 'pard':
          flushBytes();
          para = { level: 0, list: false };
          break;
        case 'outlinelevel':
          para.level = arg !== null ? arg + 1 : 1;
          break;
        case 'pnlvlblt':
        case 'ls':
          para.list = true;
          break;
        case 'plain':
          flushBytes();
          state = { ...state, b: false, i: false };
          break;
        case 'b':
          flushBytes();
          state = { ...state, b: arg !== 0 };
          break;
        case 'i':
          flushBytes();
          state = { ...state, i: arg !== 0 };
          break;
        case 'uc':
          state = { ...state, uc: Math.max(0, Math.min(10, arg || 0)) };
          break;
        case 'u': {
          flushBytes();
          let code = arg;
          if (code < 0) code += 65536;
          emit(String.fromCharCode(code));
          pendingSkip = state.uc;
          continue;
        }
        case 'cell':
          flushBytes();
          emit(' | ');
          break;
        case 'row':
          endPara();
          break;
        default:
          if (SYMBOLS[word]) {
            flushBytes();
            emit(SYMBOLS[word]);
          }
      }
      pendingSkip = 0;
      continue;
    }
    if (c === '\r' || c === '\n') {
      i += 1;
      continue;
    }
    if (pendingSkip > 0) {
      pendingSkip -= 1;
      i += 1;
      continue;
    }
    bytes.push(src.charCodeAt(i));
    i += 1;
  }
  flushBytes();
  if (runs.length) endPara();
  return B.finish(raw, title.trim());
}

module.exports = { readRtf };
