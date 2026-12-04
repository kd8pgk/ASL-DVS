const MAX_ITEMS = 500;
const FINAL = new Set(['released', 'failed', 'login', 'cancelled', 'room', 'page', 'feed', 'book']);
const STOPPABLE = new Set(['waiting', 'fetching', 'paused', 'ready', 'failed', 'login', 'room']);
const RESUMABLE = new Set(['paused', 'failed', 'login', 'room']);
const LIVE_ONLY = ['file', 'rate', 'retrying'];

function createQueue(run, opts = {}) {
  const items = [];
  const listeners = new Set();
  const discard = opts.discard || (() => {});
  let seq = 0;
  let current = null;
  let stopped = false;

  function notify() {
    for (const fn of listeners) fn();
  }

  function find(id) {
    return items.find((i) => i.id === id) || null;
  }

  async function loop() {
    if (current || stopped) return;
    const item = items.find((i) => i.state === 'waiting');
    if (!item) return;
    item.state = 'fetching';
    item.reason = '';
    let handle;
    try {
      handle = run(item, notify);
    } catch (err) {
      item.state = 'failed';
      item.reason = (err && err.message) || 'the download could not start';
      notify();
      setImmediate(loop);
      return;
    }
    current = { item, handle };
    notify();
    let result = null;
    try {
      result = await handle.promise;
    } catch (err) {
      result = { state: 'failed', reason: (err && err.message) || 'the download failed' };
    }
    current = null;
    if (result && (item.state === 'fetching' || item.state === 'checking')) {
      Object.assign(item, result);
      item.rate = 0;
    }
    notify();
    loop();
  }

  function stopCurrent(id, next) {
    if (!current || current.item.id !== id) return false;
    const { item, handle } = current;
    item.state = next;
    item.rate = 0;
    try {
      handle.abort();
    } catch {}
    return true;
  }

  return {
    add(entries) {
      const added = [];
      for (const e of entries) {
        if (items.length >= MAX_ITEMS) break;
        seq += 1;
        const item = { id: seq, url: e.url, host: e.host || '', name: e.name || '', fixedName: e.fixedName || '', credit: e.credit || '', expect: e.expect || '', state: 'waiting', reason: '', got: 0, total: 0, rate: 0, validator: '', verdict: '', label: '', sha: '', saved: '', stage: 'ram' };
        if (typeof e.init === 'function') e.init(item);
        items.push(item);
        added.push(item);
      }
      notify();
      loop();
      return added;
    },
    pause(id) {
      const item = find(id);
      if (!item) return false;
      if (item.state === 'waiting') item.state = 'paused';
      else if (item.state === 'fetching') stopCurrent(id, 'paused');
      else return false;
      notify();
      loop();
      return true;
    },
    resume(id) {
      const item = find(id);
      if (!item || !RESUMABLE.has(item.state)) return false;
      item.state = 'waiting';
      item.reason = '';
      notify();
      loop();
      return true;
    },
    cancel(id) {
      const item = find(id);
      if (!item || !STOPPABLE.has(item.state)) return false;
      if (!stopCurrent(id, 'cancelled')) item.state = 'cancelled';
      item.got = 0;
      discard(item);
      notify();
      loop();
      return true;
    },
    remove(id) {
      const i = items.findIndex((x) => x.id === id);
      if (i < 0 || !FINAL.has(items[i].state)) return false;
      const [item] = items.splice(i, 1);
      if (item.state === 'failed' || item.state === 'login' || item.state === 'room') discard(item);
      notify();
      return true;
    },
    removeAll() {
      let n = 0;
      for (const id of items.map((i) => i.id)) {
        this.cancel(id);
        if (this.remove(id)) n += 1;
      }
      return n;
    },
    clearFinished() {
      for (let i = items.length - 1; i >= 0; i -= 1) {
        if (items[i].state === 'released' || items[i].state === 'cancelled') items.splice(i, 1);
      }
      notify();
    },
    move(id, delta) {
      const i = items.findIndex((x) => x.id === id);
      const j = i + delta;
      if (i < 0 || j < 0 || j >= items.length) return false;
      const [item] = items.splice(i, 1);
      items.splice(j, 0, item);
      notify();
      return true;
    },
    pauseAll() {
      stopped = true;
      if (current && current.item.state === 'fetching') stopCurrent(current.item.id, 'waiting');
      notify();
    },
    resumeAll() {
      stopped = false;
      notify();
      loop();
    },
    stopAll() {
      stopped = true;
      if (current && current.item.state === 'fetching') stopCurrent(current.item.id, 'waiting');
    },
    restore(list, nextSeq, wasStopped) {
      if (current || items.length) return false;
      for (const it of list.slice(0, MAX_ITEMS)) items.push({ rate: 0, ...it });
      seq = Math.max(Number(nextSeq) || 0, ...items.map((i) => i.id), 0);
      stopped = Boolean(wasStopped);
      notify();
      loop();
      return true;
    },
    asFile(id) {
      const item = find(id);
      if (!item || (item.state !== 'page' && item.state !== 'feed')) return false;
      Object.assign(item, { state: 'waiting', asFile: true, got: 0, total: 0, validator: '', reason: '', page: null, feed: null });
      discard(item);
      notify();
      loop();
      return true;
    },
    addAfter(id, entries) {
      const at = items.findIndex((i) => i.id === id);
      const added = this.add(entries);
      if (at >= 0) {
        for (const it of added) items.splice(items.indexOf(it), 1);
        items.splice(at + 1, 0, ...added);
        notify();
      }
      return added;
    },
    addReady(id, entry) {
      if (items.length >= MAX_ITEMS) return null;
      seq += 1;
      const item = { id: seq, url: entry.url, host: entry.host || '', name: entry.name || '', fixedName: entry.name || '', credit: '', state: 'ready', reason: entry.reason || '', got: entry.size || 0, total: entry.size || 0, rate: 0, validator: '', verdict: entry.verdict || 'clean', label: entry.label || '', sha: entry.sha || '', saved: '', stage: 'ram' };
      const at = items.findIndex((i) => i.id === id);
      if (at >= 0) items.splice(at + 1, 0, item);
      else items.push(item);
      notify();
      return item;
    },
    update(id, fields) {
      const item = items.find((i) => i.id === id);
      if (!item || item.state !== 'ready') return false;
      for (const k of ['expect', 'verdict', 'label', 'reason']) if (typeof fields[k] === 'string') item[k] = fields[k];
      notify();
      return true;
    },
    setStage(id, stage) {
      const item = find(id);
      if (!item || item.state !== 'room') return false;
      item.stage = stage;
      item.state = 'waiting';
      item.reason = '';
      notify();
      loop();
      return true;
    },
    setChecking(id) {
      const item = find(id);
      if (item && item.state === 'fetching') item.state = 'checking';
      notify();
    },
    markReleased(id, saved) {
      const item = find(id);
      if (!item || item.state !== 'ready') return false;
      item.state = 'released';
      item.saved = saved;
      notify();
      return true;
    },
    get: find,
    isStopped: () => stopped,
    seq: () => seq,
    records() {
      return items.map((i) => {
        const out = { ...i };
        for (const k of LIVE_ONLY) delete out[k];
        return out;
      });
    },
    busy: () => Boolean(current),
    snapshot() {
      return items.map(({ file, validator, ...rest }) => rest);
    },
    onChange(fn) {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
  };
}

module.exports = { MAX_ITEMS, createQueue };
