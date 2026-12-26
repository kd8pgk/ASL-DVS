const BARS = {
  controller: 'body > header',
  sysmon: 'body > header',
  nodemon: 'body > header',
  recorder: 'body > header',
  talker: 'body > header:not(:has(#login-open:not(.hidden)))',
  lastheard: 'body > header:not(:has(#pause[aria-pressed="true"]))',
  wifimon: '#app > header:not(:has(#h-stale:not([hidden])))',
};

const TOP_NOTES = 'body > #offline-bar, body > #perm-link-bar { position: sticky !important; }';

function barCss(pageId) {
  if (!Object.hasOwn(BARS, pageId)) return '';
  return `${BARS[pageId]} { display: none !important; }\n${TOP_NOTES}\n`;
}

function createBar(wc, css) {
  let ready = false;
  let want = false;
  let key = null;
  let busy = false;
  let run = 0;

  async function step(id) {
    try {
      while (id === run && !wc.isDestroyed() && Boolean(key) !== want) {
        if (want) {
          const k = await wc.insertCSS(css, { cssOrigin: 'user' });
          if (id !== run) return;
          key = k;
        } else {
          const k = key;
          key = null;
          await wc.removeInsertedCSS(k);
        }
      }
    } catch {
      return;
    } finally {
      if (id === run) busy = false;
    }
  }

  function start() {
    if (!css || !ready || busy) return Promise.resolve();
    busy = true;
    return step(run);
  }

  return {
    set(hide) {
      want = Boolean(hide);
      return start();
    },
    loaded() {
      ready = true;
      run += 1;
      key = null;
      busy = false;
      return start();
    },
  };
}

module.exports = { BARS, barCss, createBar };
