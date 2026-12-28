const { contextBridge, ipcRenderer } = require('electron');

function listen(channel, cb) {
  const fn = (e, payload) => cb(payload);
  ipcRenderer.on(channel, fn);
  return () => ipcRenderer.removeListener(channel, fn);
}

contextBridge.exposeInMainWorld('nc', {
  info: () => ipcRenderer.invoke('app:info'),
  listNodes: () => ipcRenderer.invoke('nodes:list'),
  saveNode: (raw) => ipcRenderer.invoke('nodes:save', raw),
  removeNode: (id) => ipcRenderer.invoke('nodes:remove', id),
  loginInfo: (nodeId) => ipcRenderer.invoke('login:info', nodeId),
  logIn: (arg) => ipcRenderer.invoke('login:start', arg),
  forgetLogin: (nodeId) => ipcRenderer.invoke('login:forget', nodeId),
  getLayout: () => ipcRenderer.invoke('layout:get'),
  openTab: (nodeId, pageId) => ipcRenderer.invoke('tabs:open', nodeId, pageId),
  activateTab: (key) => ipcRenderer.invoke('tabs:activate', key),
  closeTab: (key) => ipcRenderer.invoke('tabs:close', key),
  reloadTab: (key) => ipcRenderer.invoke('tabs:reload', key),
  resetPages: () => ipcRenderer.invoke('pages:reset'),
  resetAsked: () => ipcRenderer.invoke('pages:reset-asked'),
  dropTab: (arg) => ipcRenderer.invoke('tabs:drop', arg),
  addNext: (arg) => ipcRenderer.invoke('tabs:next', arg),
  showAlone: (arg) => ipcRenderer.invoke('tabs:alone', arg),
  unslot: (arg) => ipcRenderer.invoke('tabs:unslot', arg),
  zoomTab: (arg) => ipcRenderer.invoke('tabs:zoom', arg),
  setView: (view) => ipcRenderer.invoke('tabs:view', view),
  toggleCard: (id) => ipcRenderer.invoke('cards:toggle', id),
  saveSplit: (name) => ipcRenderer.invoke('splits:save', name),
  applySplit: (id) => ipcRenderer.invoke('splits:apply', id),
  removeSplit: (id) => ipcRenderer.invoke('splits:remove', id),
  setRatio: (ratio) => ipcRenderer.invoke('tabs:ratio', ratio),
  setLow: (low) => ipcRenderer.invoke('tabs:low', low),
  focusSlot: (slot) => ipcRenderer.invoke('tabs:focus', slot),
  overlay: (on) => ipcRenderer.invoke('ui:overlay', on),
  trustCert: (nodeId, fingerprint) => ipcRenderer.invoke('cert:trust', nodeId, fingerprint),
  restartApp: () => ipcRenderer.invoke('app:restart'),
  powerChoices: () => ipcRenderer.invoke('power:choices'),
  power: (action) => ipcRenderer.invoke('power:act', action),
  updateStatus: () => ipcRenderer.invoke('update:status'),
  startUpdate: () => ipcRenderer.invoke('update:start'),
  stopUpdate: () => ipcRenderer.invoke('update:stop'),
  launcherStatus: () => ipcRenderer.invoke('launcher:status'),
  addLauncher: () => ipcRenderer.invoke('launcher:install'),
  removeLauncher: () => ipcRenderer.invoke('launcher:remove'),
  onLayout: (cb) => listen('layout', cb),
  onNotice: (cb) => listen('notice', cb),
  onUpdate: (cb) => listen('update', cb),
  onAskReset: (cb) => listen('ask-reset', cb),
});
