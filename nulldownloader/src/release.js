const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { pipeline } = require('node:stream/promises');
const { Transform } = require('node:stream');
const Q = require('./quarantine');

const BUSY = new Set(['EBUSY', 'EPERM', 'EACCES']);
const RETRY_WAIT_MS = 250;
const RETRIES = 8;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function whileBusy(fn, platform = process.platform, wait = RETRY_WAIT_MS) {
  for (let i = 0; ; i += 1) {
    try {
      return await fn();
    } catch (err) {
      if (platform !== 'win32' || !err || !BUSY.has(err.code) || i >= RETRIES) throw err;
      await sleep(wait);
    }
  }
}

async function placeFile(tmp, target, platform = process.platform, wait = RETRY_WAIT_MS) {
  if (platform !== 'win32') {
    fs.linkSync(tmp, target);
    return;
  }
  try {
    await whileBusy(() => fs.linkSync(tmp, target), platform, wait);
  } catch (err) {
    if (err.code === 'EEXIST') throw err;
    if (!BUSY.has(err.code) && err.code !== 'ENOTSUP' && err.code !== 'EOPNOTSUPP' && err.code !== 'EXDEV') throw err;
    await whileBusy(() => fs.copyFileSync(tmp, target, fs.constants.COPYFILE_EXCL), platform, wait);
  }
}

function markDownloaded(file, platform = process.platform) {
  if (platform !== 'win32') return false;
  try {
    fs.writeFileSync(`${file}:Zone.Identifier`, '[ZoneTransfer]\r\nZoneId=3\r\nHostUrl=about:internet\r\n');
    return true;
  } catch {
    return false;
  }
}

function fsyncDir(dir) {
  try {
    const fd = fs.openSync(dir, 'r');
    try {
      fs.fsyncSync(fd);
    } finally {
      fs.closeSync(fd);
    }
  } catch {}
}

async function copyHashed(src, dst) {
  const h = crypto.createHash('sha256');
  const tap = new Transform({
    transform(chunk, enc, cb) {
      h.update(chunk);
      cb(null, chunk);
    },
  });
  const out = fs.createWriteStream(dst, { flags: 'wx', mode: 0o644 });
  await pipeline(fs.createReadStream(src), tap, out);
  const fd = fs.openSync(dst, 'r+');
  try {
    fs.fsyncSync(fd);
  } finally {
    fs.closeSync(fd);
  }
  return h.digest('hex');
}

async function releaseFile(src, destDir, name, sha) {
  if (!sha) throw new Error('the file has no recorded hash');
  if ((await Q.hashFile(src)) !== sha) throw new Error('the file changed in quarantine');
  fs.mkdirSync(destDir, { recursive: true });
  const tmp = path.join(destDir, `.dd-partial-${crypto.randomBytes(6).toString('hex')}`);
  try {
    const copied = await copyHashed(src, tmp);
    if (copied !== sha || (await whileBusy(() => Q.hashFile(tmp))) !== sha) throw new Error('the file changed while it was saved');
    fs.chmodSync(tmp, 0o644);
    const exists = (n) => fs.existsSync(path.join(destDir, n));
    let candidate = Q.uniqueName(Q.safeFileName(name), exists);
    for (let i = 0; i < 50 && candidate; i += 1) {
      try {
        await placeFile(tmp, path.join(destDir, candidate));
        fsyncDir(destDir);
        return path.join(destDir, candidate);
      } catch (err) {
        if (err.code === 'EEXIST') {
          candidate = Q.uniqueName(candidate, exists);
          continue;
        }
        if (err.code === 'EPERM' || err.code === 'ENOTSUP' || err.code === 'EXDEV' || err.code === 'EOPNOTSUPP') throw new Error('this folder does not support safe saves');
        throw err;
      }
    }
    throw new Error('no free file name');
  } finally {
    try {
      await whileBusy(() => fs.rmSync(tmp, { force: true }));
    } catch {}
  }
}

async function writeText(destDir, name, body) {
  const data = Buffer.from(String(body || ''), 'utf8');
  fs.mkdirSync(destDir, { recursive: true });
  const tmp = path.join(destDir, `.dd-partial-${crypto.randomBytes(6).toString('hex')}`);
  try {
    const fd = fs.openSync(tmp, 'wx', 0o644);
    try {
      fs.writeSync(fd, data);
      fs.fsyncSync(fd);
    } finally {
      fs.closeSync(fd);
    }
    const exists = (n) => fs.existsSync(path.join(destDir, n));
    let candidate = Q.uniqueName(Q.safeFileName(name), exists);
    for (let i = 0; i < 50 && candidate; i += 1) {
      try {
        await placeFile(tmp, path.join(destDir, candidate));
        fsyncDir(destDir);
        return path.join(destDir, candidate);
      } catch (err) {
        if (err.code === 'EEXIST') {
          candidate = Q.uniqueName(candidate, exists);
          continue;
        }
        throw err;
      }
    }
    throw new Error('no free file name');
  } finally {
    try {
      fs.rmSync(tmp, { force: true });
    } catch {}
  }
}

module.exports = { releaseFile, writeText, whileBusy, placeFile, markDownloaded };
