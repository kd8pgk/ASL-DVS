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

module.exports = { createStore, cleanList, readList, writeList, setAside, FORMAT };
