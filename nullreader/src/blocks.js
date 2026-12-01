const MAX_BLOCKS = 200000;
const IMAGE_TYPES = [
  { mime: 'image/jpeg', test: (b) => b.length > 3 && b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff },
  { mime: 'image/png', test: (b) => b.length > 8 && b.readUInt32BE(0) === 0x89504e47 && b.readUInt32BE(4) === 0x0d0a1a0a },
  { mime: 'image/gif', test: (b) => b.length > 6 && /^GIF8[79]a$/.test(b.subarray(0, 6).toString('latin1')) },
  { mime: 'image/webp', test: (b) => b.length > 12 && b.subarray(0, 4).toString('latin1') === 'RIFF' && b.subarray(8, 12).toString('latin1') === 'WEBP' },
];
const MAX_IMAGE = 16 * 1024 * 1024;
const MAX_IMAGES_TOTAL = 160 * 1024 * 1024;

function imageMime(buf) {
  if (!buf) return '';
  const t = IMAGE_TYPES.find((x) => x.test(buf));
  return t ? t.mime : '';
}

function createImages() {
  let total = 0;
  let skipped = 0;
  return {
    dataUri(buf) {
      const mime = imageMime(buf);
      if (!mime || buf.length > MAX_IMAGE || total + buf.length > MAX_IMAGES_TOTAL) {
        skipped += 1;
        return '';
      }
      total += buf.length;
      return `data:${mime};base64,${buf.toString('base64')}`;
    },
    skipped: () => skipped,
  };
}

function runsText(runs) {
  return (runs || []).map((r) => r.text).join('');
}

function tidyRuns(runs) {
  const out = [];
  for (const r of runs || []) {
    if (!r || !r.text) continue;
    const last = out[out.length - 1];
    if (last && last.b === r.b && last.i === r.i && last.code === r.code && last.link === r.link) last.text += r.text;
    else out.push({ text: r.text, b: Boolean(r.b), i: Boolean(r.i), code: Boolean(r.code), link: r.link || '' });
  }
  if (out.length) {
    out[0].text = out[0].text.replace(/^[ \t\u00a0]+/, '');
    out[out.length - 1].text = out[out.length - 1].text.replace(/[ \t\u00a0\n]+$/, '');
  }
  return out.filter((r) => r.text);
}

function plainOf(b) {
  switch (b.t) {
    case 'pre':
      return b.text;
    case 'v':
      return b.lines.map((l) => l.text).join('\n');
    case 'hr':
      return '* * *';
    case 'img':
      return b.alt ? `[picture: ${b.alt}]` : '[picture]';
    case 'row':
      return b.cells.map(runsText).join(' | ');
    default:
      return b.runs ? runsText(b.runs) : b.text || '';
  }
}

function finish(raw, title) {
  const blocks = [];
  const parts = [];
  let at = 0;
  for (const b of raw) {
    if (blocks.length >= MAX_BLOCKS) break;
    if (b.runs) {
      b.runs = tidyRuns(b.runs);
      if (!b.runs.length && b.t !== 'li') continue;
    }
    if (b.t === 'row') {
      b.cells = b.cells.map(tidyRuns);
      if (!b.cells.some((c) => c.length)) continue;
    }
    if (b.t === 'pre' && !b.text.trim()) continue;
    if (b.t === 'hr' && (!blocks.length || blocks[blocks.length - 1].t === 'hr')) continue;
    const text = plainOf(b);
    b.at = at;
    if (b.t === 'v') {
      let off = at;
      for (const l of b.lines) {
        l.at = off;
        off += l.text.length + 1;
      }
    }
    blocks.push(b);
    parts.push(text);
    at += text.length + 2;
  }
  while (blocks.length && blocks[blocks.length - 1].t === 'hr') {
    blocks.pop();
    parts.pop();
  }
  return { blocks, text: parts.join('\n\n'), title: String(title || '').replace(/\s+/g, ' ').trim().slice(0, 200) };
}

module.exports = { MAX_IMAGE, imageMime, createImages, runsText, tidyRuns, plainOf, finish };
