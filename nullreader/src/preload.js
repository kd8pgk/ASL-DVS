const { contextBridge, ipcRenderer, webUtils } = require('electron');

contextBridge.exposeInMainWorld('nr', {
  version: () => ipcRenderer.invoke('app-version'),
  openDialog: (mode) => ipcRenderer.invoke('open-dialog', String(mode || '')),
  openPath: (file, mode) => ipcRenderer.invoke('open-path', String(file || ''), String(mode || '')),
  openDropped: (file, mode) => {
    let p = '';
    try {
      p = webUtils.getPathForFile(file);
    } catch {
      p = '';
    }
    return ipcRenderer.invoke('open-path', p, String(mode || ''));
  },
  view: (mode) => ipcRenderer.invoke('view', String(mode || '')),
  marks: () => ipcRenderer.invoke('marks'),
  markAdd: (at, pct, label) => ipcRenderer.invoke('mark-add', Number(at), Number(pct), String(label || '')),
  markRemove: (id) => ipcRenderer.invoke('mark-remove', String(id || '')),
  markRename: (id, label) => ipcRenderer.invoke('mark-rename', String(id || ''), String(label || '')),
  markGo: (id, mode) => ipcRenderer.invoke('mark-go', String(id || ''), String(mode || '')),
  closeBook: () => ipcRenderer.invoke('close-book'),
  launcherStatus: () => ipcRenderer.invoke('launcher-status'),
  addLauncher: () => ipcRenderer.invoke('launcher-install'),
  removeLauncher: () => ipcRenderer.invoke('launcher-remove'),
  clearClipboard: () => ipcRenderer.invoke('clear-clipboard'),
  awake: (on) => ipcRenderer.invoke('awake', Boolean(on)),
  pdfData: () => ipcRenderer.invoke('pdf-data'),
  pdfPages: (n) => ipcRenderer.invoke('pdf-pages', Number(n)),
  pdfAsset: (kind, filename) => ipcRenderer.invoke('pdf-asset', String(kind || ''), String(filename || '')),
  pibState: () => ipcRenderer.invoke('pib-state'),
  pibConnect: (address, password) => ipcRenderer.invoke('pib-connect', String(address || ''), String(password || '')),
  pibShelf: () => ipcRenderer.invoke('pib-shelf'),
  pibOpen: (kind, id, mode) => ipcRenderer.invoke('pib-open', String(kind || ''), String(id || ''), String(mode || '')),
  pibPlace: (at) => ipcRenderer.invoke('pib-place', Number(at)),
  pibDisconnect: () => ipcRenderer.invoke('pib-disconnect'),
  pibForget: () => ipcRenderer.invoke('pib-forget'),
  onPibNote: (fn) => {
    ipcRenderer.removeAllListeners('pib-note');
    ipcRenderer.on('pib-note', (e, n) => fn(String(n || '')));
  },
  offerOpen: (mode) => ipcRenderer.invoke('offer-open', String(mode || '')),
  offerIgnore: () => ipcRenderer.invoke('offer-ignore'),
  onOfferFile: (fn) => {
    ipcRenderer.removeAllListeners('offer-file');
    ipcRenderer.on('offer-file', (e, n) => fn(String(n || '')));
  },
  onOpenFile: (fn) => {
    ipcRenderer.removeAllListeners('open-file');
    ipcRenderer.on('open-file', (e, p) => fn(String(p || '')));
  },
});
