(function () {
  const MAX_HITS = 200;
  const SNIP = 50;

  function squash(s) {
    return String(s || '').replace(/\s+/g, ' ').trim();
  }

  function contents(items) {
    const out = [];
    for (const it of items || []) {
      const text = squash(it && it.text).slice(0, 120);
      if (!text || !Number.isFinite(it.at) || it.at < 0) continue;
      out.push({ at: it.at, level: Math.max(1, Math.min(4, Number(it.level) || 1)), text });
    }
    return out;
  }

  function snippet(text, i, n) {
    const a = Math.max(0, i - SNIP);
    const b = Math.min(text.length, i + n + SNIP);
    return `${a > 0 ? '…' : ''}${text.slice(a, b)}${b < text.length ? '…' : ''}`;
  }

  function search(items, query) {
    const q = squash(query).toLowerCase();
    const hits = [];
    if (q.length < 2) return { hits, more: false };
    for (const it of items || []) {
      const text = squash(it && it.text);
      const low = text.toLowerCase();
      let from = 0;
      for (;;) {
        const i = low.indexOf(q, from);
        if (i < 0) break;
        if (hits.length >= MAX_HITS) return { hits, more: true };
        hits.push({ at: it.at, text: snippet(text, i, q.length), key: it.key === undefined ? it.at : it.key });
        from = i + q.length;
      }
    }
    return { hits, more: false };
  }

  const api = { MAX_HITS, contents, search };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else window.NROutline = api;
})();
