const KB = 1024;
const SLOW_BPS = 16 * KB;
const FAST_BPS = 48 * KB;
const SLOW_TTFB_MS = 3000;
const MIN_SAMPLE_BYTES = 8 * KB;
const SAMPLES = 3;

function createMeter() {
  const rates = [];
  const waits = [];
  let slow = false;
  let lastRate = 0;
  function median(list) {
    if (!list.length) return 0;
    const s = [...list].sort((a, b) => a - b);
    return s[Math.floor(s.length / 2)];
  }
  function decide() {
    const r = rates.length >= SAMPLES ? median(rates) : 0;
    const w = waits.length ? waits[waits.length - 1] : 0;
    if (!slow && ((r && r < SLOW_BPS) || w > SLOW_TTFB_MS)) slow = true;
    else if (slow && r >= FAST_BPS && w <= SLOW_TTFB_MS) slow = false;
  }
  return {
    transfer(bytes, ms) {
      if (!(bytes >= MIN_SAMPLE_BYTES) || !(ms > 0)) return;
      lastRate = (bytes * 1000) / ms;
      rates.push(lastRate);
      if (rates.length > SAMPLES) rates.shift();
      decide();
    },
    wait(ms) {
      if (!(ms >= 0)) return;
      waits.push(ms);
      if (waits.length > SAMPLES) waits.shift();
      decide();
    },
    isSlow: () => slow,
    rate: () => Math.round(lastRate),
    reset() {
      rates.length = 0;
      waits.length = 0;
      slow = false;
      lastRate = 0;
    },
  };
}

function isActive(mode, meterSlow) {
  if (mode === 'on') return true;
  if (mode === 'off') return false;
  return Boolean(meterSlow);
}

function header(headers, name) {
  const n = name.toLowerCase();
  for (const [k, v] of Object.entries(headers || {})) if (k.toLowerCase() === n) return String([].concat(v)[0]);
  return '';
}

function parseContentRange(value) {
  const m = /^bytes\s+(\d+)-(\d+)\/(\d+|\*)$/i.exec(String(value || '').trim());
  if (!m) return null;
  return { start: Number(m[1]), end: Number(m[2]), total: m[3] === '*' ? 0 : Number(m[3]) };
}

function backoffMs(attempt) {
  return Math.min(32000, 2000 * 2 ** Math.max(0, attempt - 1));
}


module.exports = { SLOW_BPS, FAST_BPS, createMeter, isActive, header, parseContentRange, backoffMs };
