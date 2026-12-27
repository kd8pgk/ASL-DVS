const fs = require('node:fs');
const path = require('node:path');
const { normalizeNode } = require('./node');

const FORMAT = 'nodecontroller-desktop-nodes';

function setAside(file, move) {
  try {
    if (move) fs.renameSync(file, `${file}.damaged`);
    else fs.copyFileSync(file, `${file}.damaged`);
    return true;
  } catch {
    return false;
  }
}

function readList(file, field) {
  let text;
  try {
    text = fs.readFileSync(file, 'utf8');
  } catch (err) {
    return { list: [], damaged: Boolean(err) && err.code !== 'ENOENT' && setAside(file, true) };
  }
  try {
    const data = JSON.parse(text);
    const list = Array.isArray(data) ? data : data[field];
    if (Array.isArray(list)) return { list, damaged: false };
  } catch {
    return { list: [], damaged: setAside(file, true) };
  }
  return { list: [], damaged: setAside(file, true) };
}

function writeList(file, data) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const tmp = `${file}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(data, null, 2), { flush: true });
  fs.renameSync(tmp, file);
}

function cleanList(list) {
  const out = [];
  const ids = new Set();
  for (const raw of Array.isArray(list) ? list : []) {
    const r = normalizeNode(raw);
    if (r.node && !ids.has(r.node.id)) {
      ids.add(r.node.id);
      out.push(r.node);
    }
  }
  return out;
}

function createStore(file) {
  let damaged = false;

  function load() {
    const r = readList(file, 'nodes');
    const nodes = cleanList(r.list);
    damaged = r.damaged || (nodes.length < r.list.length && setAside(file, false));
    return nodes;
  }

  function save(nodes) {
    writeList(file, { format: FORMAT, version: 1, nodes });
  }

  return { load, save, damaged: () => damaged };
}

function exportText(nodes) {
  const copy = nodes.map((n) => ({ ...n }));
  return JSON.stringify({ format: FORMAT, version: 1, nodes: copy }, null, 2);
}

function importText(existing, text) {
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    return { error: 'That file is not valid JSON.' };
  }
  const list = Array.isArray(data) ? data : data && data.nodes;
  if (!Array.isArray(list)) return { error: 'That file has no nodes in it.' };
  const nodes = existing.map((n) => ({ ...n }));
  let added = 0;
  let replaced = 0;
  let skipped = 0;
  for (const raw of list) {
    const r = normalizeNode(raw);
    if (!r.node) {
      skipped += 1;
      continue;
    }
    const i = nodes.findIndex((n) => n.id === r.node.id);
    if (i >= 0) {
      nodes[i] = r.node;
      replaced += 1;
    } else {
      nodes.push(r.node);
      added += 1;
    }
  }
  return { nodes, added, replaced, skipped };
}

module.exports = { createStore, exportText, importText, cleanList, readList, writeList, setAside, FORMAT };
