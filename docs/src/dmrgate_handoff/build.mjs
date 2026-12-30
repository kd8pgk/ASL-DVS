import { createRequire } from "module";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");

const here = path.dirname(fileURLToPath(import.meta.url));
const names = { dmr_1701_gateway: ["DMR_1701_Gateway", "DMR_1701_GATEWAY HANDOFF"], dstar_repeater: ["DStar_Repeater", "D-STAR REPEATER HANDOFF"] };
const folder = process.argv[2] || "dmr_1701_gateway";
const src = path.join(here, "..", "..", "handoff", folder, "HANDOFF.md");
const css = path.join(here, "..", "dmrgate_manual", "manual.css");
const out = process.argv[3] || path.join(here, "..", "..", `Node_Controller_${names[folder][0]}_Handoff.pdf`);

const esc = (t) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const inline = (t) => t.split(/(`[^`]+`)/).map((part) => part.startsWith("`") && part.length > 2
  ? "<code>" + esc(part.slice(1, -1)) + "</code>"
  : esc(part).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(https:\/\/[^\s)<]*[^\s)<.,:])/g, '<a href="$1">$1</a>')).join("")
  .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
const cells = (line) => line.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());

function blocks(text) {
  const lines = text.split("\n");
  const html = [];
  let title = "";
  let at = 0;
  const special = /^(#{1,3} |```|\||- |\d+\. )/;
  while (at < lines.length) {
    const line = lines[at];
    if (!line.trim()) { at++; continue; }
    if (line.startsWith("```")) {
      const code = [];
      for (at++; !lines[at].startsWith("```"); at++) code.push(lines[at]);
      at++;
      html.push("<pre>" + esc(code.join("\n")) + "</pre>");
    } else if (line.startsWith("|")) {
      const rows = [];
      for (; at < lines.length && lines[at].startsWith("|"); at++) rows.push(cells(lines[at]));
      const head = rows[0].some(Boolean) ? "<tr>" + rows[0].map((c) => "<th>" + inline(c) + "</th>").join("") + "</tr>" : "";
      html.push('<table class="w' + rows[0].length + '">' + head + rows.slice(2).map((r) => "<tr>" + r.map((c) => "<td>" + inline(c) + "</td>").join("") + "</tr>").join("") + "</table>");
    } else if (/^#{1,3} /.test(line)) {
      const level = line.indexOf(" ");
      const words = line.slice(level + 1);
      const part = /^(\d+)\. (.*)$/.exec(words);
      if (level === 1) title = words;
      else if (level === 2) html.push("<h2>" + (part ? '<span class="n">' + part[1] + "</span>" + inline(part[2]) : inline(words)) + "</h2>");
      else html.push("<h3>" + inline(words) + "</h3>");
      at++;
    } else if (/^(- |\d+\. )/.test(line)) {
      const tag = line.startsWith("- ") ? "ul" : "ol";
      const items = [];
      for (; at < lines.length && lines[at].trim(); at++) {
        const item = /^(?:- |\d+\. )(.*)$/.exec(lines[at]);
        if (item) items.push(item[1]);
        else items[items.length - 1] += " " + lines[at].trim();
      }
      html.push("<" + tag + ">" + items.map((i) => "<li>" + inline(i) + "</li>").join("") + "</" + tag + ">");
    } else {
      const words = [line.trim()];
      for (at++; at < lines.length && lines[at].trim() && !special.test(lines[at]); at++) words.push(lines[at].trim());
      html.push("<p>" + inline(words.join(" ")) + "</p>");
    }
  }
  return { title, html: html.join("\n") };
}

const doc = blocks(fs.readFileSync(src, "utf8"));
const page_css = `${fs.readFileSync(css, "utf8")}
@page{@bottom-left{content:"${names[folder][1]}"}}
h1.ch{margin-top:.5em}
h2{border-top:1px solid var(--line);padding-top:.7em}
code{overflow-wrap:anywhere;white-space:pre-wrap}
td:first-child code{white-space:nowrap}
table.w6{font-size:8pt}`;
const page_html = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>${esc(doc.title)}</title><style>${page_css}</style></head><body>
<div class="kicker">Node Controller</div><h1 class="ch">${esc(doc.title)}</h1>${doc.html}</body></html>`;

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
const page = await browser.newPage();
await page.setContent(page_html, { waitUntil: "networkidle" });
await page.evaluate(() => document.fonts.ready);
await page.pdf({ path: out, format: "Letter", printBackground: true, preferCSSPageSize: true });
await browser.close();
console.log("wrote " + out);
