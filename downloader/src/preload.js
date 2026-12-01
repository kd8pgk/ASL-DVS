const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('dd', {
  state: () => ipcRenderer.invoke('state'),
  add: (text) => ipcRenderer.invoke('add', String(text || '')),
  pause: (id) => ipcRenderer.invoke('pause', Number(id)),
  resume: (id) => ipcRenderer.invoke('resume', Number(id)),
  cancel: (id) => ipcRenderer.invoke('cancel', Number(id)),
  remove: (id) => ipcRenderer.invoke('remove', Number(id)),
  move: (id, delta) => ipcRenderer.invoke('move', Number(id), Number(delta)),
  pauseAll: () => ipcRenderer.invoke('pause-all'),
  resumeAll: () => ipcRenderer.invoke('resume-all'),
  clearFinished: () => ipcRenderer.invoke('clear-finished'),
  release: (id, confirmed) => ipcRenderer.invoke('release', Number(id), Boolean(confirmed)),
  open: (id) => ipcRenderer.invoke('open', Number(id)),
  show: (id) => ipcRenderer.invoke('show', Number(id)),
  lineMode: (mode) => ipcRenderer.invoke('line-mode', String(mode)),
  chooseFolder: () => ipcRenderer.invoke('choose-folder'),
  stageDisk: (id) => ipcRenderer.invoke('stage-disk', Number(id)),
  openBrowser: (id) => ipcRenderer.invoke('open-browser', Number(id)),
  openNullBrowser: (id) => ipcRenderer.invoke('open-nullbrowser', Number(id)),
  setSignin: (id, name, value) => ipcRenderer.invoke('set-signin', Number(id), String(name || ''), String(value || '')),
  forgetSignin: (id) => ipcRenderer.invoke('forget-signin', Number(id)),
  pagePick: (id, hrefs) => ipcRenderer.invoke('page-pick', Number(id), Array.isArray(hrefs) ? hrefs.map(String).slice(0, 200) : []),
  pageAsFile: (id) => ipcRenderer.invoke('page-as-file', Number(id)),
  pageFeed: (id, href) => ipcRenderer.invoke('page-feed', Number(id), String(href || '')),
  feedPick: (id, keys) => ipcRenderer.invoke('feed-pick', Number(id), Array.isArray(keys) ? keys.map(String).slice(0, 500) : []),
  feedFollow: (id) => ipcRenderer.invoke('feed-follow', Number(id)),
  feedUnfollow: (url) => ipcRenderer.invoke('feed-unfollow', String(url || '')),
  feedCheck: (url) => ipcRenderer.invoke('feed-check', String(url || '')),
  incomingAnswer: (add) => ipcRenderer.invoke('incoming-answer', add === true),
  launcherStatus: () => ipcRenderer.invoke('launcher-status'),
  addLauncher: () => ipcRenderer.invoke('launcher-install'),
  removeLauncher: () => ipcRenderer.invoke('launcher-remove'),
  onState: (fn) => {
    ipcRenderer.removeAllListeners('state');
    ipcRenderer.on('state', (e, s) => fn(s));
  },
});
