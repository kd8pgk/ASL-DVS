const WINDOW_MS = 120000;
const COUNT = 2;

function createOffenders() {
  const seen = new Map();
  const flagged = new Set();
  let announce = '';
  return {
    disguised(verdict, reason) {
      return verdict === 'held' && (String(reason).startsWith('it is named as') || String(reason).startsWith('it is named like'));
    },
    note(host, now = Date.now()) {
      if (!host) return false;
      const list = seen.get(host) || [];
      seen.set(host, list);
      list.push(now);
      while (list.length && now - list[0] > WINDOW_MS) list.shift();
      if (list.length < COUNT) return false;
      list.length = 0;
      flagged.add(host);
      announce = `${host} sent disguised files repeatedly. Null Browser will clear that site when it is next opened.`;
      return true;
    },
    take() {
      const out = [...flagged];
      flagged.clear();
      return out;
    },
    announcement() {
      const out = announce;
      announce = '';
      return out;
    },
    reset() {
      seen.clear();
      flagged.clear();
      announce = '';
    },
  };
}

module.exports = { WINDOW_MS, COUNT, createOffenders };
