function withTimeout(promise, ms) {
  let timer;
  const limit = new Promise((resolve, reject) => {
    timer = setTimeout(() => reject(new Error('timeout')), ms);
  });
  return Promise.race([promise, limit]).finally(() => clearTimeout(timer));
}

async function collectFrames(frames, runFrame, ms = 3000) {
  const out = [];
  let failed = 0;
  let mainFailed = false;
  const results = await Promise.all(frames.map((f) => withTimeout(Promise.resolve().then(() => runFrame(f)), ms).then((r) => ({ f, r }), () => ({ f, r: null }))));
  for (const { f, r } of results) {
    if (r && Array.isArray(r.items)) {
      for (const it of r.items) out.push(it);
    } else if (f.main) {
      mainFailed = true;
    } else {
      failed += 1;
    }
  }
  return { items: out, failed, mainFailed };
}

module.exports = { withTimeout, collectFrames };
