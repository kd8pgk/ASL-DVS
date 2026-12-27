const fs = require('node:fs');
const path = require('node:path');
const { app, ipcMain, dialog } = require('electron');
const { PAGES, MAX_PINS, normalizeNode, sameTargets } = require('./node');
const { exportText, importText } = require('./store');
const L = require('./layout');
const PR = require('./presets');
const LN = require('./launcher');
const P = require('./policy');
const PW = require('./power');

function registerIpc(ctx) {
  const {
    S, SES, refused, router, monitor,
    fromShell, payload, persist, persistSplits, push, sync, update, focusView, closeRt, restartPages, failedKeys, closeTab, reloadTab, resetPages, resetAsked, restartApp, zoomKey,
    snapshot, emitNotice, logLine, launcherPaths, runningAppImage, lhOk, winLauncher,
    cleanExit, resumeRun, powerBus,
  } = ctx;
  let powerBusy = false;
  let shellReady = false;
  const str = (v) => typeof v === 'string';
  const launcherState = () => {
    try {
      return winLauncher ? winLauncher.status() : LN.launcherStatus(launcherPaths(), runningAppImage(), app.getVersion());
    } catch (err) {
      logLine(`launcher status failed: ${err && err.message ? err.message : err}`);
      return { available: false };
    }
  };
  const nodesChanged = async (before) => {
    const stale = [];
    for (const old of before) {
      const now = S.nodes.find((n) => n.id === old.id);
      if (!now) continue;
      router.forget(now.id);
      for (const t of S.ls.tabs) {
        const page = t.nodeId === now.id && t.kind !== 'lh' ? PAGES.find((p) => p.id === t.pageId) : null;
        if (page && !sameTargets(old, now, page)) stale.push(t.key);
      }
      if (old.pins.some((p) => !now.pins.includes(p))) await SES.disconnect(now);
    }
    restartPages(stale);
    monitor.refresh();
  };
  ipcMain.handle('app:info', (e) => (fromShell(e) ? { version: app.getVersion(), pages: PAGES } : null));
  ipcMain.handle('layout:get', (e) => {
    if (!fromShell(e)) return null;
    if (!shellReady) {
      shellReady = true;
      process.stderr.write('shell-ready\n');
    }
    if (S.notice) {
      const { notice, noticeBad } = S;
      S.notice = '';
      setTimeout(() => emitNotice(notice, noticeBad), 400);
    }
    return payload();
  });
  ipcMain.handle('nodes:list', (e) => (fromShell(e) ? snapshot() : []));
  ipcMain.handle('nodes:save', async (e, raw) => {
    if (!fromShell(e)) return { error: 'Not allowed.' };
    const r = normalizeNode(raw);
    if (!r.node) return { error: r.error };
    const before = S.nodes;
    S.nodes = before.some((n) => n.id === r.node.id) ? before.map((n) => (n.id === r.node.id ? r.node : n)) : [...before, r.node];
    const saved = persist();
    await nodesChanged(before);
    return { node: r.node, nodes: snapshot(), saved };
  });
  ipcMain.handle('nodes:remove', async (e, id) => {
    if (!fromShell(e) || !str(id)) return { error: 'Not allowed.' };
    for (const t of S.ls.tabs) if (t.nodeId === id) closeRt(t.key);
    S.ls = L.closeNode(S.ls, id);
    S.nodes = S.nodes.filter((n) => n.id !== id);
    S.splits = S.splits.filter((p) => !L.SLOTS.some((sl) => p.slots[sl].some((it) => it.nodeId === id)));
    persistSplits();
    router.forget(id);
    const saved = persist();
    sync();
    monitor.refresh();
    try {
      await SES.nodePartition(id).clearStorageData();
    } catch {
      return { nodes: snapshot(), saved };
    }
    return { nodes: snapshot(), saved };
  });
  ipcMain.handle('nodes:export', async (e) => {
    if (!fromShell(e)) return { error: 'Not allowed.' };
    const r = await dialog.showSaveDialog(S.win, {
      defaultPath: 'nodecontroller-nodes.json',
      filters: [{ name: 'JSON', extensions: ['json'] }],
    });
    if (r.canceled || !r.filePath) return { canceled: true };
    try {
      fs.writeFileSync(r.filePath, exportText(S.nodes));
    } catch (err) {
      logLine(`export failed: ${err && err.code ? err.code : err}`);
      return { error: 'The node list could not be written there. Pick another folder.' };
    }
    return { path: r.filePath };
  });
  ipcMain.handle('nodes:import', async (e) => {
    if (!fromShell(e)) return { error: 'Not allowed.' };
    const r = await dialog.showOpenDialog(S.win, { properties: ['openFile'], filters: [{ name: 'JSON', extensions: ['json'] }] });
    if (r.canceled || !r.filePaths.length) return { canceled: true };
    let text;
    try {
      text = fs.readFileSync(r.filePaths[0], 'utf8');
    } catch {
      return { error: 'That file could not be read.' };
    }
    const res = importText(S.nodes, text);
    if (res.error) return res;
    const before = S.nodes;
    S.nodes = res.nodes;
    const saved = persist();
    await nodesChanged(before);
    return { nodes: snapshot(), added: res.added, replaced: res.replaced, skipped: res.skipped, saved };
  });
  ipcMain.handle('tabs:open', (e, nodeId, pageId) => {
    if (!fromShell(e) || !str(nodeId) || !str(pageId)) return { ok: false };
    if (!S.nodes.some((n) => n.id === nodeId) || !PAGES.some((p) => p.id === pageId)) return { ok: false };
    update(L.openTab(S.ls, nodeId, pageId));
    focusView();
    return { ok: true };
  });
  ipcMain.handle('tabs:activate', (e, key) => {
    if (!fromShell(e) || !str(key)) return { ok: false };
    update(L.openKey(S.ls, key));
    focusView();
    return { ok: true };
  });
  ipcMain.handle('tabs:close', (e, key) => {
    if (fromShell(e) && str(key)) closeTab(key);
    return { ok: true };
  });
  ipcMain.handle('tabs:reload', (e, key) => {
    if (fromShell(e) && str(key)) reloadTab(key);
    return { ok: true };
  });
  ipcMain.handle('pages:reset-asked', (e) => {
    if (fromShell(e)) resetAsked();
    return { ok: true };
  });
  ipcMain.handle('pages:reset', (e) => {
    if (!fromShell(e)) return { ok: false };
    resetPages('asked by the user');
    return { ok: true };
  });
  const resolveKey = (arg) => {
    if (!arg || typeof arg !== 'object') return null;
    if (str(arg.key)) return S.ls.tabs.some((t) => t.key === arg.key) ? arg.key : null;
    if (str(arg.nodeId) && str(arg.pageId) && S.nodes.some((n) => n.id === arg.nodeId) && PAGES.some((p) => p.id === arg.pageId)) {
      S.ls = L.addTab(S.ls, arg.nodeId, arg.pageId);
      return L.keyOf(arg.nodeId, arg.pageId);
    }
    return null;
  };
  ipcMain.handle('tabs:drop', (e, arg) => {
    if (!fromShell(e) || !arg || !str(arg.slot) || !L.SLOTS.includes(arg.slot)) return { ok: false };
    const key = resolveKey(arg);
    if (!key) return { ok: false };
    update(L.putInSlot(S.ls, key, arg.slot));
    focusView();
    return { ok: true };
  });
  ipcMain.handle('tabs:next', (e, arg) => {
    if (!fromShell(e)) return { ok: false };
    const key = resolveKey(arg);
    if (!key) return { ok: false };
    update(L.addNext(S.ls, key));
    focusView();
    return { ok: true };
  });
  ipcMain.handle('tabs:alone', (e, arg) => {
    if (!fromShell(e)) return { ok: false };
    const key = resolveKey(arg);
    if (!key) return { ok: false };
    update(L.showAlone(S.ls, key));
    focusView();
    return { ok: true };
  });
  ipcMain.handle('tabs:unslot', (e, arg) => {
    if (!fromShell(e)) return { ok: false };
    const key = resolveKey(arg);
    if (!key) return { ok: false };
    update(L.unslot(S.ls, key));
    focusView();
    return { ok: true };
  });
  ipcMain.handle('tabs:zoom', (e, arg) => {
    if (!fromShell(e) || !arg || !str(arg.op)) return { ok: false };
    zoomKey(str(arg.key) ? arg.key : L.focusedKey(S.ls), arg.op);
    return { ok: true };
  });
  ipcMain.handle('tabs:view', (e, view) => {
    if (fromShell(e) && str(view)) {
      update(L.setView(S.ls, view));
      focusView();
    }
    return { ok: true };
  });
  ipcMain.handle('cards:toggle', (e, id) => {
    if (fromShell(e) && str(id)) update(L.toggleCard(S.ls, id));
    return { ok: true };
  });
  ipcMain.handle('splits:save', (e, name) => {
    if (!fromShell(e)) return { error: 'Not allowed.' };
    const made = PR.fromState(S.ls, name);
    if (made.error) return { error: made.error };
    const r = PR.put(S.splits, made.preset);
    if (r.error) return { error: r.error };
    S.splits = r.list;
    const saved = persistSplits();
    push();
    return { ok: true, saved };
  });
  ipcMain.handle('splits:apply', (e, id) => {
    if (!fromShell(e) || !str(id)) return { error: 'Not allowed.' };
    const preset = S.splits.find((p) => p.id === id);
    if (!preset) return { error: 'That split is gone.' };
    const r = PR.apply(S.ls, preset, S.nodes, PAGES, lhOk);
    if (r.error) return { error: r.error };
    for (const t of S.ls.tabs) {
      if (t.kind !== 'lh') continue;
      const next = r.state.tabs.find((x) => x.key === t.key);
      if (next && next.url !== t.url) closeRt(t.key);
    }
    update(r.state);
    focusView();
    return { ok: true };
  });
  ipcMain.handle('splits:remove', (e, id) => {
    if (!fromShell(e) || !str(id)) return { error: 'Not allowed.' };
    S.splits = S.splits.filter((p) => p.id !== id);
    persistSplits();
    push();
    return { ok: true };
  });
  ipcMain.handle('tabs:ratio', (e, ratio) => {
    if (fromShell(e)) update(L.setRatio(S.ls, ratio));
    return { ok: true };
  });
  ipcMain.handle('tabs:low', (e, low) => {
    if (fromShell(e)) update(L.setLow(S.ls, low));
    return { ok: true };
  });
  ipcMain.handle('tabs:focus', (e, slot) => {
    if (fromShell(e) && str(slot)) {
      update(L.focusSlot(S.ls, slot));
      focusView();
    }
    return { ok: true };
  });
  ipcMain.handle('app:restart', (e) => {
    if (!fromShell(e)) return { ok: false };
    restartApp('asked by the user');
    return { ok: true };
  });
  ipcMain.handle('power:choices', (e) => (fromShell(e) ? PW.choices(process.platform) : []));
  ipcMain.handle('power:act', async (e, action) => {
    if (!fromShell(e)) return { error: 'Not allowed.' };
    if (!str(action) || !PW.choices(process.platform).includes(action)) return { error: 'Not allowed.' };
    if (powerBusy) return { error: 'Already waiting for the computer to answer.' };
    if (action === 'quit') {
      logLine('closing at the user\'s request');
      app.quit();
      return { ok: true };
    }
    powerBusy = true;
    logLine(`${action} asked by the user`);
    cleanExit(`${action} asked by the user`);
    const r = await PW.callLogin1(action, { socketPath: powerBus });
    powerBusy = false;
    if (r.ok) {
      logLine(`${action} accepted by the system`);
      app.quit();
      return { ok: true };
    }
    logLine(`${action} refused: ${r.name || ''} ${r.error}`);
    resumeRun(`${action} was refused`);
    return { error: r.error };
  });
  ipcMain.handle('launcher:status', (e) => {
    return fromShell(e) ? launcherState() : null;
  });
  ipcMain.handle('launcher:install', (e) => {
    if (!fromShell(e)) return { error: 'Not allowed.' };
    let r;
    try {
      let icon = null;
      try {
        icon = fs.readFileSync(path.join(__dirname, '..', 'ui', 'icon.png'));
      } catch {
        icon = null;
      }
      r = winLauncher ? winLauncher.install() : LN.installLauncher({ paths: launcherPaths(), running: runningAppImage(), iconPng: icon, version: app.getVersion() });
    } catch (err) {
      logLine(`launcher install failed: ${err && err.code ? err.code : err}`);
      return { error: 'The launcher could not be added. See diagnostics.log.' };
    }
    if (r.error) return r;
    logLine(`launcher added${r.shortcut ? ' with a desktop icon' : ''}`);
    return { ok: true, shortcut: Boolean(r.shortcut), status: launcherState() };
  });
  ipcMain.handle('launcher:remove', (e) => {
    if (!fromShell(e)) return { error: 'Not allowed.' };
    if (winLauncher) winLauncher.remove();
    else LN.removeLauncher({ paths: launcherPaths() });
    logLine('launcher removed');
    return { ok: true, status: launcherState() };
  });
  ipcMain.handle('ui:overlay', (e, on) => {
    if (!fromShell(e)) return { ok: false };
    S.overlay = Boolean(on);
    sync();
    return { ok: true };
  });
  ipcMain.handle('cert:trust', (e, nodeId, fingerprint) => {
    if (!fromShell(e)) return { error: 'Not allowed.' };
    const node = S.nodes.find((n) => n.id === nodeId);
    if (!node) return { error: 'That node is gone.' };
    const want = String(fingerprint || '').toLowerCase().replace(/[^0-9a-f]/g, '');
    const hit = [...refused.values()].find((r) => r.fingerprint === want && r.nodeIds.includes(nodeId));
    if (!hit) return { error: 'That certificate was not the one refused.' };
    node.pins = [...node.pins.filter((p) => p !== hit.fingerprint), hit.fingerprint].slice(-MAX_PINS);
    for (const [k, r] of refused) if (r.fingerprint === hit.fingerprint) refused.delete(k);
    router.forget(nodeId);
    persist();
    restartPages(failedKeys(nodeId));
    return { nodes: snapshot() };
  });
}

module.exports = { registerIpc };
