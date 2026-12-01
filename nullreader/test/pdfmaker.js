function esc(s) {
  return String(s).replace(/\\/g, '\\\\').replace(/\(/g, '\\(').replace(/\)/g, '\\)');
}

function makePdf(pages, { title = 'Test PDF', header = '' } = {}) {
  const objs = [];
  const add = (body) => {
    objs.push(body);
    return objs.length;
  };
  const catalog = add('');
  const pagesId = add('');
  const font = add('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>');
  const bold = add('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>');
  const kids = [];
  pages.forEach((lines, n) => {
    let y = 760;
    const ops = ['BT'];
    if (header) ops.push(`/F1 9 Tf 1 0 0 1 72 800 Tm (${esc(header)}) Tj`);
    for (const line of lines) {
      if (line === '') {
        y -= 14;
        continue;
      }
      const big = line.startsWith('# ');
      const text = big ? line.slice(2) : line;
      ops.push(`${big ? '/F2 20' : '/F1 11'} Tf 1 0 0 1 72 ${y} Tm (${esc(text)}) Tj`);
      y -= big ? 30 : 14;
    }
    ops.push(`/F1 9 Tf 1 0 0 1 300 40 Tm (${n + 1}) Tj`, 'ET');
    const stream = ops.join('\n');
    const content = add(`<< /Length ${Buffer.byteLength(stream, 'latin1')} >>\nstream\n${stream}\nendstream`);
    kids.push(add(`<< /Type /Page /Parent ${pagesId} 0 R /MediaBox [0 0 612 842] /Resources << /Font << /F1 ${font} 0 R /F2 ${bold} 0 R >> >> /Contents ${content} 0 R >>`));
  });
  objs[catalog - 1] = `<< /Type /Catalog /Pages ${pagesId} 0 R >>`;
  objs[pagesId - 1] = `<< /Type /Pages /Kids [${kids.map((k) => `${k} 0 R`).join(' ')}] /Count ${kids.length} >>`;
  const info = add(`<< /Title (${esc(title)}) >>`);
  let out = '%PDF-1.4\n%âãÏÓ\n';
  const offsets = [];
  objs.forEach((body, i) => {
    offsets.push(Buffer.byteLength(out, 'latin1'));
    out += `${i + 1} 0 obj\n${body}\nendobj\n`;
  });
  const xref = Buffer.byteLength(out, 'latin1');
  out += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n`;
  for (const o of offsets) out += `${String(o).padStart(10, '0')} 00000 n \n`;
  out += `trailer\n<< /Size ${objs.length + 1} /Root ${catalog} 0 R /Info ${info} 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(out, 'latin1');
}

function bookPdf() {
  const para = (k) => [
    `This is paragraph ${k} of the sample book. It runs over more than one line, the way`,
    'a printed page breaks its text at the margin, and the reader should join it back',
    `into one paragraph again when it reflows the page, ending here number ${k}.`,
    '',
  ];
  return makePdf([
    ['# Chapter One', '', ...para(1), ...para(2), 'A word broken over two lines is hy-', 'phenated in print.'],
    ['# Chapter Two', '', ...para(3), ...para(4)],
    [...para(5)],
  ], { title: 'Sample Book', header: 'Sample Book - running head' });
}

module.exports = { makePdf, bookPdf };
