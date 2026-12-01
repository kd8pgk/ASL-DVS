(function (root) {
  const UNIT = 10000;

  function median(values) {
    if (!values.length) return 0;
    const s = values.slice().sort((a, b) => a - b);
    return s[Math.floor(s.length / 2)];
  }

  function linesOf(items) {
    const list = items
      .filter((it) => it && typeof it.str === 'string' && (it.str.trim() || it.eol))
      .map((it) => ({ str: it.str, x: Number(it.x) || 0, y: Number(it.y) || 0, h: Math.abs(Number(it.h) || 0), w: Math.abs(Number(it.w) || 0) }))
      .filter((it) => it.str.trim());
    list.sort((a, b) => b.y - a.y || a.x - b.x);
    const lines = [];
    for (const it of list) {
      const size = it.h || 10;
      const line = lines.find((l) => Math.abs(l.y - it.y) < Math.max(2, 0.45 * Math.max(size, l.size)));
      if (line) line.items.push(it);
      else lines.push({ y: it.y, size, items: [it] });
    }
    for (const l of lines) {
      l.items.sort((a, b) => a.x - b.x);
      let text = '';
      let end = null;
      for (const it of l.items) {
        if (end !== null) {
          const gap = it.x - end;
          if (gap > 0.15 * (it.h || l.size) && !/\s$/.test(text) && !/^\s/.test(it.str)) text += ' ';
        }
        text += it.str;
        end = it.x + it.w;
      }
      l.text = text.replace(/\s+/g, ' ').trim();
      l.x = l.items[0].x;
      l.right = end;
      l.size = Math.max(...l.items.map((it) => it.h || 0)) || l.size;
    }
    lines.sort((a, b) => b.y - a.y);
    return lines.filter((l) => l.text);
  }

  function furniture(text) {
    return text.toLowerCase().replace(/\d+/g, '#').replace(/\s+/g, ' ').trim();
  }

  function isPageNumber(text) {
    return /^(page\s+)?(\d{1,5}|[ivxlcdm]{1,8})(\s+of\s+\d{1,5})?$/i.test(text.trim()) || /^[-\u2013\u2014]\s*\d{1,5}\s*[-\u2013\u2014]$/.test(text.trim());
  }

  function reflow(pages) {
    const pageLines = pages.map((p) => {
      const lines = linesOf(p.items || []);
      const height = Number(p.height) || (lines.length ? lines[0].y + 50 : 800);
      return { lines, height };
    });
    const counts = new Map();
    for (const p of pageLines) {
      const seen = new Set();
      for (const l of p.lines) {
        const edge = l.y > p.height * 0.9 || l.y < p.height * 0.08;
        if (!edge) continue;
        const k = furniture(l.text);
        if (seen.has(k)) continue;
        seen.add(k);
        counts.set(k, (counts.get(k) || 0) + 1);
      }
    }
    const repeatAt = Math.max(2, Math.ceil(pageLines.length * 0.5));
    for (const p of pageLines) {
      p.lines = p.lines.filter((l) => {
        const edge = l.y > p.height * 0.9 || l.y < p.height * 0.08;
        if (!edge) return true;
        if (isPageNumber(l.text)) return false;
        return !(pageLines.length >= 3 && (counts.get(furniture(l.text)) || 0) >= repeatAt);
      });
    }
    const all = pageLines.flatMap((p) => p.lines);
    const body = median(all.flatMap((l) => Array(Math.min(20, Math.ceil(l.text.length / 10))).fill(l.size))) || 10;
    const gaps = [];
    for (const p of pageLines) {
      for (let k = 1; k < p.lines.length; k += 1) {
        const a = p.lines[k - 1];
        const b = p.lines[k];
        if (Math.abs(a.size - body) < body * 0.15 && Math.abs(b.size - body) < body * 0.15) gaps.push(a.y - b.y);
      }
    }
    const step = median(gaps.filter((g) => g > 0)) || body * 1.2;
    const lefts = all.filter((l) => Math.abs(l.size - body) < body * 0.15).map((l) => l.x);
    const left = lefts.length ? median(lefts) : 0;
    const width = median(all.filter((l) => Math.abs(l.size - body) < body * 0.15).map((l) => l.right - l.x)) || 0;
    const headingSizes = Array.from(new Set(all.filter((l) => l.size >= body * 1.2 && l.text.length <= 120).map((l) => Math.round(l.size)))).sort((a, b) => b - a);
    const levelOf = (size) => Math.min(3, headingSizes.indexOf(Math.round(size)) + 1) || 2;
    const blocks = [];
    let para = null;
    const flush = () => {
      if (para) blocks.push({ t: 'p', text: para.text, at: para.at });
      para = null;
    };
    const join = (a, b) => {
      if (/[A-Za-z\u00c0-\u024f]-$/.test(a) && /^[a-z\u00df-\u024f]/.test(b)) return a.slice(0, -1) + b;
      return `${a} ${b}`;
    };
    pageLines.forEach((p, pi) => {
      p.lines.forEach((l, li) => {
        const at = pi * UNIT + Math.floor((li / Math.max(1, p.lines.length)) * UNIT);
        const heading = l.size >= body * 1.2 && l.text.length <= 120;
        if (heading) {
          const last = blocks[blocks.length - 1];
          if (!para && last && last.t === 'h' && last.page === pi && Math.abs(last.size - l.size) < 0.5) {
            last.text += ` ${l.text}`;
            return;
          }
          flush();
          blocks.push({ t: 'h', level: levelOf(l.size), text: l.text, at, page: pi, size: l.size });
          return;
        }
        const prev = li > 0 ? p.lines[li - 1] : null;
        let breakHere = !para;
        if (para && prev) {
          const gap = prev.y - l.y;
          if (gap > step * 1.6) breakHere = true;
          else if (width && prev.right - prev.x < width * 0.75 && /[.!?:"'\u201d\u2019)]$/.test(prev.text)) breakHere = true;
          else if (l.x > left + body * 1.2 && prev.x <= left + body * 0.5) breakHere = true;
          else if (Math.abs(l.size - para.size) > body * 0.15) breakHere = true;
        }
        if (para && !prev) {
          const first = l.x > left + body * 1.2;
          if (first || /[.!?"'\u201d\u2019)]$/.test(para.text)) breakHere = true;
          else breakHere = false;
        }
        if (breakHere) {
          flush();
          para = { text: l.text, at, size: l.size };
        } else {
          para.text = join(para.text, l.text);
        }
      });
    });
    flush();
    return blocks.map((b) => (b.t === 'h' ? { t: 'h', level: b.level, text: b.text, at: b.at } : b));
  }

  const api = { UNIT, linesOf, reflow, isPageNumber };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.NRReflow = api;
})(typeof window !== 'undefined' ? window : this);
