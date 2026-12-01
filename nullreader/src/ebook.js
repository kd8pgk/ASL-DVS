const path = require('node:path').posix;
const Z = require('./zip');
const X = require('./xml');
const H = require('./html');
const B = require('./blocks');

const FONT_OBFUSCATION = ['http://www.idpf.org/2008/embedding', 'http://ns.adobe.com/pdf/enc#rc'];

class BookError extends Error {}

function resolve(base, href) {
  let h = String(href || '').split('#')[0].split('?')[0];
  try {
    h = decodeURIComponent(h);
  } catch {}
  if (!h || /^[a-z][a-z0-9+.-]*:/i.test(h)) return '';
  const joined = path.normalize(path.join(path.dirname(base), h));
  return joined.startsWith('../') ? '' : joined.replace(/^\.\//, '');
}

function naturalSort(a, b) {
  return a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' });
}

function checkEpubDrm(zip) {
  if (zip.has('META-INF/rights.xml')) throw new BookError('this EPUB is locked with DRM (Adobe rights), so it cannot be read');
  const enc = zip.text('META-INF/encryption.xml', 4 * 1024 * 1024);
  if (!enc) return;
  const doc = X.parse(enc);
  const methods = X.find(doc, (e) => e.local === 'encryptionmethod').map((e) => X.attr(e, 'algorithm').toLowerCase());
  if (methods.some((m) => !FONT_OBFUSCATION.includes(m))) throw new BookError('this EPUB is locked with DRM, so it cannot be read');
}

function readEpub(buf) {
  const zip = Z.openZip(buf);
  checkEpubDrm(zip);
  const container = zip.text('META-INF/container.xml', 1024 * 1024);
  let opfPath = '';
  if (container) {
    const rf = X.first(X.parse(container), 'rootfile');
    if (rf) opfPath = Z.cleanName(X.attr(rf, 'full-path'));
  }
  if (!opfPath || !zip.has(opfPath)) opfPath = zip.names().find((n) => n.toLowerCase().endsWith('.opf')) || '';
  if (!opfPath) throw new BookError('this EPUB has no table of contents file (OPF)');
  const opf = X.parse(zip.text(opfPath, 8 * 1024 * 1024));
  const titleEl = X.first(opf, 'title');
  const manifest = new Map();
  for (const it of X.find(opf, (e) => e.local === 'item')) {
    manifest.set(X.attr(it, 'id'), { href: resolve(opfPath, X.attr(it, 'href')), type: X.attr(it, 'media-type').toLowerCase() });
  }
  const order = X.find(opf, (e) => e.local === 'itemref').filter((r) => X.attr(r, 'linear').toLowerCase() !== 'no').map((r) => manifest.get(X.attr(r, 'idref'))).filter(Boolean);
  const docs = order.filter((m) => m.href && zip.has(m.href) && /html|xml/.test(m.type || 'html'));
  if (!docs.length) throw new BookError('this EPUB has no readable chapters');
  const images = B.createImages();
  const raw = [];
  for (const d of docs) {
    const xhtml = zip.text(d.href, 32 * 1024 * 1024);
    const image = (src) => {
      const p = resolve(d.href, src);
      if (!p || !zip.has(p) || zip.size(p) > B.MAX_IMAGE) return '';
      return images.dataUri(zip.read(p));
    };
    const blocks = H.htmlToBlocks(xhtml, { image });
    if (raw.length && blocks.length) raw.push({ t: 'hr', chapter: true });
    raw.push(...blocks);
  }
  return B.finish(raw, titleEl ? X.textOf(titleEl) : '');
}

function fb2Runs(el, style = {}, out = []) {
  for (const c of el.children) {
    if (typeof c === 'string') out.push({ text: c.replace(/[ \t\r\n]+/g, ' '), ...style });
    else if (c.local === 'emphasis') fb2Runs(c, { ...style, i: true }, out);
    else if (c.local === 'strong') fb2Runs(c, { ...style, b: true }, out);
    else if (c.local === 'code') fb2Runs(c, { ...style, code: true }, out);
    else if (c.local === 'a') {
      const href = X.attr(c, 'href');
      fb2Runs(c, /^https?:\/\//i.test(href) ? { ...style, link: href } : style, out);
    } else fb2Runs(c, style, out);
  }
  return out;
}

function readFb2Text(text) {
  const doc = X.parse(text);
  const fb = X.first(doc, 'fictionbook');
  if (!fb) throw new BookError('this is not a FictionBook file');
  const binaries = new Map();
  for (const b of X.find(fb, (e) => e.local === 'binary')) binaries.set(X.attr(b, 'id'), X.textOf(b));
  const images = B.createImages();
  const imageOf = (href) => {
    const id = String(href || '').replace(/^#/, '');
    const data = binaries.get(id);
    if (!data || data.length > B.MAX_IMAGE * 1.4) return '';
    return images.dataUri(Buffer.from(data.replace(/\s+/g, ''), 'base64'));
  };
  const title = X.first(fb, 'book-title');
  const raw = [];
  const section = (el, depth, quote) => {
    for (const c of el.children) {
      if (typeof c === 'string') continue;
      const n = c.local;
      if (n === 'title') raw.push({ t: 'h', level: Math.max(1, Math.min(4, depth)), runs: X.find(c, (e) => e.local === 'p').flatMap((p, i) => (i ? [{ text: ' \u2014 ' }, ...fb2Runs(p)] : fb2Runs(p))) });
      else if (n === 'subtitle') raw.push({ t: 'h', level: Math.min(4, depth + 1), runs: fb2Runs(c) });
      else if (n === 'p') raw.push({ t: quote ? 'q' : 'p', runs: fb2Runs(c) });
      else if (n === 'empty-line') continue;
      else if (n === 'image') {
        const uri = imageOf(X.attr(c, 'href'));
        if (uri) raw.push({ t: 'img', src: uri, alt: '' });
      } else if (n === 'poem') {
        for (const part of c.children) {
          if (typeof part === 'string') continue;
          if (part.local === 'title') raw.push({ t: 'h', level: Math.min(4, depth + 1), runs: fb2Runs(part) });
          if (part.local === 'stanza') {
            const lines = part.children.filter((v) => typeof v !== 'string' && v.local === 'v').map((v) => ({ text: X.textOf(v).replace(/\s+/g, ' ').trim() }));
            if (lines.length) raw.push({ t: 'v', lines });
          }
          if (part.local === 'text-author') raw.push({ t: 'q', runs: fb2Runs(part) });
        }
      } else if (n === 'epigraph' || n === 'cite') section(c, depth, true);
      else if (n === 'text-author') raw.push({ t: 'q', runs: fb2Runs(c, { i: true }) });
      else if (n === 'table') {
        for (const tr of c.children) if (typeof tr !== 'string' && tr.local === 'tr') raw.push({ t: 'row', cells: tr.children.filter((x) => typeof x !== 'string').map((td) => fb2Runs(td)) });
      } else if (n === 'section') section(c, depth + 1, quote);
    }
  };
  const bodies = fb.children.filter((c) => typeof c !== 'string' && c.local === 'body');
  bodies.forEach((body, i) => {
    if (i) raw.push({ t: 'hr' });
    section(body, 0, false);
  });
  const cover = X.first(X.first(fb, 'description') || fb, 'coverpage');
  if (cover) {
    const img = X.first(cover, 'image');
    const uri = img ? imageOf(X.attr(img, 'href')) : '';
    if (uri) raw.unshift({ t: 'img', src: uri, alt: 'cover' });
  }
  return B.finish(raw, title ? X.textOf(title) : '');
}

function readFb2(buf) {
  if (Z.isZip(buf)) {
    const zip = Z.openZip(buf);
    const name = zip.names().find((n) => n.toLowerCase().endsWith('.fb2'));
    if (!name) throw new BookError('this archive holds no FictionBook file');
    return readFb2Text(decodeXml(zip.read(name)));
  }
  return readFb2Text(decodeXml(buf));
}

function decodeXml(buf) {
  const head = buf.subarray(0, 200).toString('latin1');
  const m = /encoding\s*=\s*["']([A-Za-z0-9_-]+)["']/.exec(head);
  const enc = m ? m[1].toLowerCase() : 'utf-8';
  try {
    return new TextDecoder(enc).decode(buf).replace(/^\ufeff/, '');
  } catch {
    return buf.toString('utf8');
  }
}

function odtStyles(doc) {
  const styles = new Map();
  for (const s of X.find(doc, (e) => e.local === 'style')) {
    const name = X.attr(s, 'name');
    const props = X.first(s, 'text-properties');
    const parent = X.attr(s, 'parent-style-name');
    const level = Number(X.attr(s, 'default-outline-level')) || 0;
    styles.set(name, {
      b: props ? /bold|[6-9]00/.test(X.attr(props, 'font-weight')) : false,
      i: props ? X.attr(props, 'font-style') === 'italic' : false,
      parent,
      level,
      display: X.attr(s, 'display-name') || name,
    });
  }
  return styles;
}

function readOdt(buf) {
  const zip = Z.openZip(buf);
  const content = zip.text('content.xml', 48 * 1024 * 1024);
  if (!content) throw new BookError('this ODT has no content');
  const doc = X.parse(content);
  const stylesText = zip.text('styles.xml', 16 * 1024 * 1024);
  const styles = odtStyles(doc);
  if (stylesText) for (const [k, v] of odtStyles(X.parse(stylesText))) if (!styles.has(k)) styles.set(k, v);
  const look = (name) => {
    let s = styles.get(name);
    const out = { b: false, i: false, level: 0, title: false };
    for (let n = 0; s && n < 10; n += 1) {
      out.b = out.b || s.b;
      out.i = out.i || s.i;
      out.level = out.level || s.level;
      if (/^title$/i.test(s.display)) out.title = true;
      s = styles.get(s.parent);
    }
    return out;
  };
  const images = B.createImages();
  const raw = [];
  const runs = (el, style, out = []) => {
    for (const c of el.children) {
      if (typeof c === 'string') out.push({ text: c, ...style });
      else if (c.local === 's') out.push({ text: ' '.repeat(Math.min(50, Number(X.attr(c, 'c')) || 1)), ...style });
      else if (c.local === 'tab') out.push({ text: '\t', ...style });
      else if (c.local === 'line-break') out.push({ text: '\n', ...style });
      else if (c.local === 'note') continue;
      else if (c.local === 'span') {
        const l = look(X.attr(c, 'style-name'));
        runs(c, { ...style, b: style.b || l.b, i: style.i || l.i }, out);
      } else if (c.local === 'a') {
        const href = X.attr(c, 'href');
        runs(c, /^https?:\/\//i.test(href) ? { ...style, link: href } : style, out);
      } else if (c.local === 'frame') {
        const img = X.first(c, 'image');
        const p = img ? Z.cleanName(X.attr(img, 'href')) : '';
        const uri = p && zip.has(p) && zip.size(p) <= B.MAX_IMAGE ? images.dataUri(zip.read(p)) : '';
        if (uri) raw.push({ t: 'img', src: uri, alt: '' });
      } else runs(c, style, out);
    }
    return out;
  };
  const walk = (el, depth) => {
    for (const c of el.children) {
      if (typeof c === 'string') continue;
      const n = c.local;
      if (n === 'h') {
        const l = Number(X.attr(c, 'outline-level')) || 1;
        raw.push({ t: 'h', level: Math.min(4, l), runs: runs(c, {}) });
      } else if (n === 'p') {
        const l = look(X.attr(c, 'style-name'));
        const r = runs(c, { b: l.b, i: l.i });
        if (l.title) raw.push({ t: 'h', level: 1, runs: r });
        else if (l.level) raw.push({ t: 'h', level: Math.min(4, l.level), runs: r });
        else raw.push({ t: 'p', runs: r });
      } else if (n === 'list') {
        for (const item of c.children) {
          if (typeof item === 'string' || item.local !== 'list-item') continue;
          let firstPara = true;
          for (const part of item.children) {
            if (typeof part === 'string') continue;
            if (part.local === 'list') walk({ children: [part] }, depth + 1);
            else if (part.local === 'p' || part.local === 'h') {
              raw.push({ t: 'li', depth: Math.min(4, depth), mark: firstPara ? '\u2022' : '', runs: runs(part, {}) });
              firstPara = false;
            }
          }
        }
      } else if (n === 'table') {
        for (const tr of X.find(c, (e) => e.local === 'table-row')) raw.push({ t: 'row', cells: tr.children.filter((x) => typeof x !== 'string' && x.local === 'table-cell').map((td) => runs(td, {})) });
      } else if (n === 'section' || n === 'text' || n === 'body' || n === 'index-body' || n === 'table-of-content') walk(c, depth);
    }
  };
  const body = X.first(doc, 'text');
  if (!body) throw new BookError('this ODT has no text');
  walk(body, 0);
  const meta = zip.text('meta.xml', 1024 * 1024);
  const t = meta ? X.first(X.parse(meta), 'title') : null;
  return B.finish(raw, t ? X.textOf(t) : '');
}

function docxRels(zip, file) {
  const rels = new Map();
  const relPath = path.join(path.dirname(file), '_rels', `${path.basename(file)}.rels`);
  const t = zip.text(relPath, 4 * 1024 * 1024);
  if (!t) return rels;
  for (const r of X.find(X.parse(t), (e) => e.local === 'relationship')) {
    const target = X.attr(r, 'target');
    rels.set(X.attr(r, 'id'), { target: X.attr(r, 'targetmode').toLowerCase() === 'external' ? target : resolve(file, target), external: X.attr(r, 'targetmode').toLowerCase() === 'external' });
  }
  return rels;
}

function readDocx(buf) {
  const zip = Z.openZip(buf);
  const file = 'word/document.xml';
  const xml = zip.text(file, 48 * 1024 * 1024);
  if (!xml) throw new BookError('this DOCX has no document');
  const doc = X.parse(xml);
  const rels = docxRels(zip, file);
  const levels = new Map();
  const stylesXml = zip.text('word/styles.xml', 16 * 1024 * 1024);
  if (stylesXml) {
    for (const s of X.find(X.parse(stylesXml), (e) => e.local === 'style')) {
      const id = X.attr(s, 'styleid');
      const nameEl = X.first(s, 'name');
      const name = nameEl ? X.attr(nameEl, 'val').toLowerCase() : '';
      const ol = X.first(s, 'outlinelvl');
      let level = 0;
      const m = /^heading\s*(\d)$/.exec(name);
      if (m) level = Number(m[1]);
      else if (name === 'title') level = 1;
      else if (ol) level = Number(X.attr(ol, 'val')) + 1;
      if (/quote/.test(name)) level = -1;
      if (level) levels.set(id, level);
    }
  }
  const images = B.createImages();
  const raw = [];
  const flag = (rpr, local) => {
    const e = rpr ? rpr.children.find((x) => typeof x !== 'string' && x.local === local) : null;
    if (!e) return false;
    const v = X.attr(e, 'val').toLowerCase();
    return v !== '0' && v !== 'false' && v !== 'none';
  };
  const runsOf = (p) => {
    const out = [];
    const pics = [];
    const run = (r, link) => {
      const rpr = r.children.find((x) => typeof x !== 'string' && x.local === 'rpr');
      const style = { b: flag(rpr, 'b'), i: flag(rpr, 'i'), link };
      for (const c of r.children) {
        if (typeof c === 'string') continue;
        if (c.local === 't') out.push({ text: X.textOf(c), ...style });
        else if (c.local === 'tab') out.push({ text: '\t', ...style });
        else if (c.local === 'br' || c.local === 'cr') out.push({ text: '\n', ...style });
        else if (c.local === 'drawing' || c.local === 'pict') {
          for (const blip of X.find(c, (e) => e.local === 'blip' || e.local === 'imagedata')) {
            const rel = rels.get(X.attr(blip, 'embed', 'id'));
            if (rel && !rel.external && zip.has(rel.target) && zip.size(rel.target) <= B.MAX_IMAGE) {
              const uri = images.dataUri(zip.read(rel.target));
              if (uri) pics.push({ t: 'img', src: uri, alt: '' });
            }
          }
        }
      }
    };
    const walkP = (el, link) => {
      for (const c of el.children) {
        if (typeof c === 'string') continue;
        if (c.local === 'r') run(c, link);
        else if (c.local === 'hyperlink') {
          const rel = rels.get(X.attr(c, 'id'));
          walkP(c, rel && rel.external && /^https?:\/\//i.test(rel.target) ? rel.target : '');
        } else if (c.local === 'ins' || c.local === 'smarttag' || c.local === 'sdt' || c.local === 'sdtcontent' || c.local === 'fldsimple') walkP(c, link);
      }
    };
    walkP(p, '');
    return { out, pics };
  };
  const para = (p) => {
    const ppr = p.children.find((x) => typeof x !== 'string' && x.local === 'ppr');
    const st = ppr ? X.first(ppr, 'pstyle') : null;
    const level = st ? levels.get(X.attr(st, 'val')) || 0 : 0;
    const num = ppr ? X.first(ppr, 'numpr') : null;
    const ilvl = num ? Number(X.attr(X.first(num, 'ilvl') || { attrs: {} }, 'val')) || 0 : 0;
    const { out, pics } = runsOf(p);
    raw.push(...pics);
    if (level > 0) raw.push({ t: 'h', level: Math.min(4, level), runs: out });
    else if (level < 0) raw.push({ t: 'q', runs: out });
    else if (num) raw.push({ t: 'li', depth: Math.min(4, ilvl), mark: '\u2022', runs: out });
    else raw.push({ t: 'p', runs: out });
  };
  const walk = (el) => {
    for (const c of el.children) {
      if (typeof c === 'string') continue;
      if (c.local === 'p') para(c);
      else if (c.local === 'tbl') {
        for (const tr of c.children) {
          if (typeof tr === 'string' || tr.local !== 'tr') continue;
          raw.push({ t: 'row', cells: tr.children.filter((x) => typeof x !== 'string' && x.local === 'tc').map((tc) => X.find(tc, (e) => e.local === 'p').flatMap((p, i) => (i ? [{ text: ' ' }, ...runsOf(p).out] : runsOf(p).out))) });
        }
      } else if (c.local === 'sdt' || c.local === 'sdtcontent' || c.local === 'body' || c.local === 'customxml') walk(c);
    }
  };
  const body = X.first(doc, 'body');
  if (!body) throw new BookError('this DOCX has no body');
  walk(body);
  const core = zip.text('docProps/core.xml', 1024 * 1024);
  const t = core ? X.first(X.parse(core), 'title') : null;
  return B.finish(raw, t ? X.textOf(t) : '');
}

function readCbz(buf) {
  const zip = Z.openZip(buf);
  const pages = zip.names().filter((n) => !/(^|\/)(__macosx|\.)/i.test(n) && /\.(jpe?g|png|gif|webp)$/i.test(n)).sort(naturalSort);
  if (!pages.length) throw new BookError('this comic archive holds no pictures');
  const images = B.createImages();
  const raw = [];
  pages.forEach((p, i) => {
    if (zip.size(p) > B.MAX_IMAGE) return;
    const uri = images.dataUri(zip.read(p));
    if (uri) {
      raw.push({ t: 'h', level: 4, runs: [{ text: `Page ${i + 1}` }], page: true });
      raw.push({ t: 'img', src: uri, alt: `page ${i + 1}` });
    }
  });
  if (!raw.length) throw new BookError('none of the pictures in this comic could be shown');
  let title = '';
  const info = zip.names().find((n) => /(^|\/)comicinfo\.xml$/i.test(n));
  if (info) {
    const t = X.first(X.parse(zip.text(info, 1024 * 1024) || ''), 'title');
    if (t) title = X.textOf(t);
  }
  const out = B.finish(raw, title);
  out.comic = true;
  return out;
}

function zipKind(buf, ext) {
  const zip = Z.openZip(buf);
  const mt = zip.has('mimetype') ? (zip.text('mimetype', 1024) || '').trim() : '';
  if (mt === 'application/epub+zip' || ext === '.epub') return 'epub';
  if (/opendocument\.text/.test(mt) || ext === '.odt') return 'odt';
  if (zip.has('word/document.xml')) return 'docx';
  if (zip.names().some((n) => n.toLowerCase().endsWith('.fb2'))) return 'fb2';
  if (ext === '.cbz' || zip.names().some((n) => /\.(jpe?g|png|webp)$/i.test(n))) return 'cbz';
  return '';
}

module.exports = { BookError, resolve, naturalSort, readEpub, readFb2, readFb2Text, readOdt, readDocx, readCbz, zipKind, decodeXml };
