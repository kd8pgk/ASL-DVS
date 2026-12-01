const { contextBridge, ipcRenderer, webUtils } = require('electron');

contextBridge.exposeInMainWorld('nr', {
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
  onOpenFile: (fn) => {
    ipcRenderer.removeAllListeners('open-file');
    ipcRenderer.on('open-file', (e, p) => fn(String(p || '')));
  },
});
