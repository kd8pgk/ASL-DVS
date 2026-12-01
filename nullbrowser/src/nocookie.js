const { contextBridge, ipcRenderer } = require('electron');

if (window.top !== window) {
  let cross = true;
  try {
    cross = ipcRenderer.sendSync('nb-frame-party') !== false;
  } catch {}
  if (cross) {
    contextBridge.executeInMainWorld({
      func: () => {
        try {
          Object.defineProperty(Document.prototype, 'cookie', {
            get() {
              return '';
            },
            set() {},
            configurable: false,
          });
        } catch {}
        try {
          if (Object.prototype.hasOwnProperty.call(Window.prototype, 'cookieStore')) delete Window.prototype.cookieStore;
        } catch {}
        try {
          Object.defineProperty(window, 'cookieStore', { value: undefined, writable: false, configurable: false });
        } catch {}
      },
    });
  }
}
