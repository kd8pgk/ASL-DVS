const fs = require('node:fs');
const os = require('node:os');

const LOW_SHM_MB = 256;
const MB = 1024 * 1024;

function shmFreeMb({ platform = process.platform, statfs = fs.statfsSync } = {}) {
  if (platform !== 'linux') return null;
  try {
    const s = statfs('/dev/shm');
    const free = Math.floor((Number(s.bavail) * Number(s.bsize)) / MB);
    return Number.isFinite(free) && Number(s.blocks) > 0 ? free : null;
  } catch {
    return null;
  }
}

function lowShm(free) {
  return typeof free === 'number' && free < LOW_SHM_MB;
}

function roomNote({ freemem = os.freemem, shm = shmFreeMb } = {}) {
  const free = shm();
  const parts = [`memory free ${Math.floor(freemem() / MB)} MB`];
  if (free !== null) parts.push(`/dev/shm free ${free} MB`);
  return parts.join(', ');
}

function createLimit({ max = 3, within = 60000, now = Date.now } = {}) {
  let times = [];
  return {
    hit() {
      const t = now();
      times = times.filter((x) => t - x < within);
      times.push(t);
      return times.length > max;
    },
    clear() {
      times = [];
    },
  };
}

function goneError(reason) {
  if (reason === 'launch-failed') {
    return { message: 'The app can no longer start pages. Restart it: your open pages come back.', restart: true };
  }
  if (reason === 'oom') return { message: 'The page stopped working: this computer ran out of memory for it. Try again to reload it.', restart: false };
  return { message: `The page stopped working (${reason}). Try again to reload it.`, restart: false };
}

module.exports = { LOW_SHM_MB, shmFreeMb, lowShm, roomNote, createLimit, goneError };
