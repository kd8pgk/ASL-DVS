const _con = {ws: null, xt: null, fit: null, loaded: null, mode: "", ended: "", st: null};

let _conCat = null;
const _conRes = [];
const _CON_RES_MAX = 40;

const _dbg = {rtp: false, sipOn: false, until: 0, dec: null, part: "", rin: 0, rout: 0, lastIn: 0, lastOut: 0,
              rateIn: 0, rateOut: 0, sipPend: null, sip: [], tick: null, peer: ""};
const _DBG_STRIP = new RegExp(String.fromCharCode(27) + "\\[[0-9;?]*[A-Za-z]", "g");
window.conDbgCopy = async function() {
  const out = ["sysmon v__VERSION__ · Console debug summary · " + new Date().toLocaleString(), ""];
  if (_dbg.rin || _dbg.rout) out.push("Audio: in " + _dbg.rin + " packets, out " + _dbg.rout + " packets" + (_dbg.peer ? ", far end " + _dbg.peer : ""),
                                      (conEl("con-dbg-audio-note") || {}).textContent || "", "");
  if (_dbg.sip.length) { out.push("SIP messages (newest first):"); _dbg.sip.forEach(s => out.push(s.t + "  " + (s.dir === "in" ? "<- " : "-> ") + s.msg + "  " + s.addr)); }
  if (out.length < 3) { toast("Nothing to copy", "err"); return; }
  await _copyWithVerify(out.join("\n") + "\n");
};

let _tsCat = null;

let _tsAll = null;
window.tsCopyReport = async function() {
  if (!_tsAll || !_tsAll.results.length) { toast("Press Run all first", "err"); return; }
  const c = _tsCat || {};
  const rank = {fail: 0, warn: 1, info: 2, pass: 3};
  const res = _tsAll.results.slice().sort((a, b) =>
    (rank[(a.summary || {}).status] ?? 2) - (rank[(b.summary || {}).status] ?? 2));
  const head = ["Troubleshooting report · " + (c.host || "") + " · " + _tsAll.started.toLocaleString(),
    "sysmon v" + (c.sysmon || "__VERSION__") + (c.dashboard ? " · dashboard v" + c.dashboard : ""),
    "Summary: " + ["fail", "warn", "info", "pass"].map(s => res.filter(r => (r.summary || {}).status === s).length + " " + s.toUpperCase()).join(", "),
    ...(_tsAll.missed && _tsAll.missed.length ? ["Couldn't run: " + _tsAll.missed.join(", ")] : []),
    ""];
  await _copyWithVerify(head.join("\n") + "\n" + res.map(r => conResText(r, false)).join("\n"));
};
window.conCopyAll = async function() {
  if (!_conRes.length) { toast("Nothing to copy", "err"); return; }
  const head = "sysmon v__VERSION__ · Console results · " + new Date().toLocaleString() + "\n\n";
  await _copyWithVerify(head + _conRes.map(r => conResText(r, false)).join("\n"));
};
window.conResClear = function() { _conRes.length = 0; conResPaint(); };
window.loadTab_console = function() {
  if (!_enabledTabSet.has("console")) return;
  conRefresh();
  if (!_conCat) conLoadCatalog();
  if (!_tsCat) tsLoadCatalog();
};
window.conAskPw = function(mode) {
  _con.mode = mode;
  conEl("con-auth-lbl").textContent = mode === "enable" ? "Root password to switch the console on" : "Root password";
  conEl("con-pw-go").textContent = mode === "enable" ? "Enable" : "Open";
  conEl("con-err").textContent = "";
  conEl("con-pw").value = "";
  conShow("con-auth", true);
  setTimeout(() => conEl("con-pw").focus(), 0);
};
window.conPwCancel = function() { conEl("con-pw").value = ""; conShow("con-auth", false); };
window.conPwGo = async function() {
  const pw = conEl("con-pw").value, err = conEl("con-err");
  if (!pw) { err.textContent = "Enter the root password."; return; }
  const go = conEl("con-pw-go"); go.disabled = true; err.textContent = "";
  const d = await api(_con.mode === "enable" ? "/api/console/enable" : "/api/console/open", "POST", {password: pw});
  conEl("con-pw").value = ""; go.disabled = false;
  if (!d || !d.ok) { err.textContent = (d && d.message) || "Refused."; return; }
  conShow("con-auth", false);
  if (_con.mode === "enable") { toast("Console switched on", "ok"); conRefresh(); return; }
  try { await conLoad(); } catch (e) { err.textContent = "Could not load the console screen: " + e; conShow("con-auth", true); return; }
  conConnect(d.ticket);
};
window.conDisable = async function() {
  const msg = _con.ws ? "Switch the console off? The open console will be closed." : "Switch the console off?";
  if (!await confirm(msg)) return;
  const d = await api("/api/console/disable", "POST", {});
  if (d && d.ok) toast("Console switched off", "ok");
  conRefresh();
};
function conFit() {
  if (!_con.xt || !_con.fit) return;
  try { _con.fit.fit(); } catch (e) { return; }
  if (_con.ws && _con.ws.readyState === 1) _con.ws.send(JSON.stringify({t: "r", cols: _con.xt.cols, rows: _con.xt.rows}));
}
window.conClose = async function() {
  if (_con.ws) {
    if (!await confirm("Close the console?")) return;
    try { _con.ws.close(1000); } catch (e) {}
  }
};
window.conCopy = async function() {
  if (!_con.xt) { toast("Nothing to copy", "err"); return; }
  _con.xt.selectAll();
  const text = _con.xt.getSelection();
  _con.xt.clearSelection();
  if (!text.trim()) { toast("Nothing to copy", "err"); return; }
  await _copyWithVerify(text.replace(/\s+$/, "") + "\n");
};
window.conClear = function() { if (_con.xt) _con.xt.clear(); };
window.addEventListener("resize", () => conFit());
// ========================================================================
// TAB: Console
// ========================================================================
// ---- general ----
function conEl(id) { return document.getElementById(id); }

function conShow(id, on) { const e = conEl(id); if (e) e.style.display = on ? "" : "none"; }

function conStatusPaint(st) {
  _con.st = st;
  const live = !!_con.ws;
  let cls = "info", label = "OFF", meta = "switched off";
  if (live) { cls = "pass"; label = "OPEN"; meta = "console running"; }
  else if (!st.client_ok) { label = "N/A"; meta = "home network only"; }
  else if (st.enabled && !st.asterisk) { cls = "warn"; label = "ON"; meta = "Asterisk is not running"; }
  else if (st.enabled && st.busy) { cls = "warn"; label = "IN USE"; meta = "open in another window"; }
  else if (st.enabled) { cls = "pass"; label = "READY"; meta = "ready to open"; }
  const s = conEl("con-status"); if (s) { s.className = "reg-card-status " + cls; s.textContent = label; }
  const m = conEl("con-meta"); if (m) m.textContent = meta;
  const why = conEl("con-why");
  const reason = !st.client_ok ? st.client_reason : (!st.enabled && !st.can_enable ? "sysmon is not running as root" : "");
  if (why) { why.textContent = reason || ""; why.style.display = reason ? "" : "none"; }
  conShow("con-enable-btn", !live && st.client_ok && !st.enabled && st.can_enable);
  conShow("con-disable-btn", st.enabled);
  conShow("con-open-btn", !live && st.client_ok && st.enabled && !st.busy && st.asterisk);
  conShow("con-close-btn", live);
  conBtnsState();
}

async function conRefresh() {
  const st = await api("/api/console/status");
  if (st && st.ok) conStatusPaint(st);
}

async function conLoadCatalog() {
  const d = await api("/api/console/catalog");
  const box = conEl("con-btns");
  if (!d || !d.ok || !box) { if (box) box.innerHTML = '<div class="stub-panel">Could not load the buttons</div>'; return; }
  _conCat = d;
  const sel = conEl("con-node");
  if (sel && !sel.options.length) {
    (d.nodes || []).forEach(n => { const o = document.createElement("option"); o.value = n; o.textContent = n; sel.appendChild(o); });
  }
  box.innerHTML = "";
  d.groups.forEach(g => {
    const wrap = phEl("div", "con-grp");
    wrap.appendChild(phEl("div", "con-grp-name", g.name));
    const row = phEl("div", "con-grp-btns");
    g.buttons.forEach(b => {
      const btn = phEl("button", "btn btn-muted btn-sm" + (b.kind === "act" ? " con-btn-act" : "") + (b.kind === "live" ? " con-btn-live" : ""), b.label);
      btn.title = b.kind === "act" ? "Changes something -- asks first" : (b.kind === "live" ? "Needs the live console open" : "");
      btn.onclick = () => conRun(b, btn);
      btn.dataset.kind = b.kind;
      row.appendChild(btn);
    });
    wrap.appendChild(row);
    box.appendChild(wrap);
  });
  conBtnsState();
}

function conBtnsState() {
  const st = _con.st || {};
  const astUp = st.asterisk !== false;
  document.querySelectorAll("#con-btns button").forEach(btn => {
    const live = btn.dataset.kind === "live";
    if (btn.dataset.kind === "sys") { btn.disabled = false; btn.title = "Reads the Pi directly -- works even if Asterisk is down"; return; }
    btn.disabled = !astUp || (live && !_con.ws);
    if (live) btn.title = _con.ws ? "Shows its output in the live console and the Debug summary" : "Open the live console first";
  });
  const meta = conEl("con-cmd-meta");
  if (meta) meta.textContent = !astUp ? "Asterisk is not running"
    : (_con.ws ? "results show below" : "work with the console closed · results show below");
}

async function conRun(b, btn) {
  const node = b.needs_node ? (conEl("con-node") || {}).value : "";
  if (b.needs_node && !node) { toast("Pick a node first", "err"); return; }
  if (b.kind === "act" && !await confirm("Are you sure? " + b.label + (node ? " on " + node : "") + ".")) return;
  if (b.kind === "live" && !_con.ws) { toast("Open the live console first -- debug output only shows there", "err"); return; }
  btn.disabled = true;
  const d = await api("/api/console/run", "POST", {id: b.id, node: node, confirm: b.kind === "act"});
  btn.disabled = false;
  if (!d || !d.ok) { toast((d && d.message) || "Command failed", "err"); return; }
  if (typeof conDebugStarted === "function") conDebugStarted(b.id);
  _conRes.unshift(d);
  if (_conRes.length > _CON_RES_MAX) _conRes.pop();
  conResPaint();
}

function conSumText(r) {
  const s = r.summary;
  if (!s) return (r.raw || "(no output)").replace(/\s+$/, "");
  const out = [];
  if (s.headline) out.push((s.status ? s.status.toUpperCase() + " " : "") + s.headline);
  (s.rows || []).forEach(x => out.push(x[0] + ": " + x[1]));
  if (s.table) { out.push(s.table.head.join(" | ")); s.table.rows.forEach(row => out.push(row.map(c => Array.isArray(c) ? c[0] : c).join(" | "))); }
  if (s.note) out.push(s.note);
  return out.join("\n");
}

function conResText(r, full) {
  return r.title + " — " + r.time + "\n" + "$ " + r.cmd + "\n" + (full ? (r.raw || "(no output)").replace(/\s+$/, "") : conSumText(r)) + "\n";
}

function conCell(c) {
  const td = phEl("td");
  if (Array.isArray(c)) { td.textContent = c[0]; if (c[1]) td.className = "con-c-" + c[1]; }
  else td.textContent = c;
  return td;
}

function conResPaint() {
  const box = conEl("con-results"); if (!box) return;
  box.innerHTML = "";
  const meta = conEl("con-res-meta"); if (meta) meta.textContent = _conRes.length ? _conRes.length + " shown" : "none yet";
  _conRes.forEach(r => {
    const card = phEl("div", "con-res");
    const hdr = phEl("div", "con-res-hdr");
    const s = r.summary;
    if (s && s.status) hdr.appendChild(phBadge(s.status.toUpperCase(), s.status));
    hdr.appendChild(phEl("span", "con-res-title", r.title));
    hdr.appendChild(phEl("span", "con-res-cmd", r.time + " · " + r.cmd));
    const btns = phEl("span", "con-res-btns");
    const c1 = phEl("button", "btn btn-muted btn-sm", "⎘ Copy"); c1.onclick = () => _copyWithVerify(conResText(r, false));
    btns.appendChild(c1);
    if (s) { const c2 = phEl("button", "btn btn-muted btn-sm", "⎘ Copy full"); c2.onclick = () => _copyWithVerify(conResText(r, true)); btns.appendChild(c2); }
    hdr.appendChild(btns);
    card.appendChild(hdr);
    if (!s) {
      card.appendChild(phEl("pre", "", (r.raw || "(no output)").replace(/\s+$/, "")));
    } else {
      if (s.headline) card.appendChild(phEl("div", "con-res-head" + (s.status ? " con-c-" + s.status : ""), s.headline));
      if (s.rows && s.rows.length) card.appendChild(phKV(s.rows.map(x => [x[0], x[1]])));
      if (s.table && s.table.rows.length) {
        const tb = phEl("table", "ph-tbl");
        const h = phEl("tr"); s.table.head.forEach(x => h.appendChild(phEl("th", "", x))); tb.appendChild(h);
        s.table.rows.forEach(row => { const tr = phEl("tr"); row.forEach(c => tr.appendChild(conCell(c))); tb.appendChild(tr); });
        card.appendChild(tb);
      }
      if (s.note) card.appendChild(phEl("div", "ph-note", s.note));
      const more = phEl("span", "con-res-full", "Show full output");
      const pre = phEl("pre", "", (r.raw || "(no output)").replace(/\s+$/, "")); pre.style.display = "none";
      more.onclick = () => { const on = pre.style.display === "none"; pre.style.display = on ? "" : "none"; more.textContent = on ? "Hide full output" : "Show full output"; };
      card.appendChild(more); card.appendChild(pre);
    }
    box.appendChild(card);
  });
}

function conDebugStarted(id) {
  const sec = (_conCat && _conCat.debug_sec) || 300;
  if (id === "rtp_on") { _dbg.rtp = true; _dbg.rin = _dbg.rout = 0; _dbg.lastIn = _dbg.lastOut = 0; }
  else if (id === "sip_log_on") { _dbg.sip = []; _dbg.sipOn = true; }
  else if (id === "rtp_off") _dbg.rtp = false;
  else if (id === "sip_log_off") _dbg.sipOn = false;
  else return;
  if (id === "rtp_on" || id === "sip_log_on") _dbg.until = Date.now() + sec * 1000;
  if (id === "sip_log_on") _dbg.sipOn = true;
  conDbgArm();
}

function conDbgActive() { return (_dbg.rtp || _dbg.sipOn) && Date.now() < _dbg.until && !!_con.ws; }

function conDbgArm() {
  if (_dbg.tick) clearInterval(_dbg.tick);
  _dbg.tick = setInterval(conDbgPaint, 1000);
  conDbgPaint();
}

function conDbgStop() {
  _dbg.rtp = false; _dbg.sipOn = false;
  if (_dbg.tick) { clearInterval(_dbg.tick); _dbg.tick = null; }
  conDbgPaint();
}

function conDbgFeed(u8) {
  if (!_dbg.rtp && !_dbg.sipOn) return;
  if (!_dbg.dec) _dbg.dec = new TextDecoder("utf-8");
  const text = _dbg.part + _dbg.dec.decode(u8, {stream: true}).replace(_DBG_STRIP, "");
  const lines = text.split(/\r?\n/);
  _dbg.part = lines.pop();
  if (_dbg.part.length > 4000) _dbg.part = "";
  const now = Date.now();
  for (const ln of lines) {
    if (_dbg.rtp) {
      let m = ln.match(/Got\s+RTP packet from\s+(\S+)/);
      if (m) { _dbg.rin++; _dbg.lastIn = now; _dbg.peer = m[1]; continue; }
      m = ln.match(/Sent\s+RTP packet to\s+(\S+)/);
      if (m) { _dbg.rout++; _dbg.lastOut = now; _dbg.peer = _dbg.peer || m[1]; continue; }
    }
    if (_dbg.sipOn) {
      const h = ln.match(/<--- (Received|Transmitting) SIP (request|response) \(\d+ bytes\) (?:from|to) (\S+) --->/);
      if (h) { _dbg.sipPend = {dir: h[1] === "Received" ? "in" : "out", addr: h[3]}; continue; }
      if (_dbg.sipPend && ln.trim()) {
        const first = ln.trim();
        const label = first.startsWith("SIP/2.0") ? first.replace(/^SIP\/2\.0\s+/, "") : first.split(/\s+/)[0];
        _dbg.sip.unshift({t: new Date().toLocaleTimeString(), dir: _dbg.sipPend.dir, msg: label, addr: _dbg.sipPend.addr});
        if (_dbg.sip.length > 40) _dbg.sip.pop();
        _dbg.sipPend = null;
      }
    }
  }
}

function conDbgPaint() {
  const card = conEl("con-dbg-card"); if (!card) return;
  const active = conDbgActive();
  if (!active && (_dbg.rtp || _dbg.sipOn) && (Date.now() >= _dbg.until || !_con.ws)) { _dbg.rtp = false; _dbg.sipOn = false; }
  const anyData = _dbg.rin || _dbg.rout || _dbg.sip.length;
  card.style.display = (active || anyData) ? "" : "none";
  const left = Math.max(0, Math.round((_dbg.until - Date.now()) / 1000));
  const st = conEl("con-dbg-status"), mt = conEl("con-dbg-meta");
  _dbg.rateIn = _dbg.rin - (_dbg.prevIn || 0); _dbg.rateOut = _dbg.rout - (_dbg.prevOut || 0);
  _dbg.prevIn = _dbg.rin; _dbg.prevOut = _dbg.rout;
  let status = "info", label = active ? "ON" : "OFF", note = "";
  if (_dbg.rtp || _dbg.rin || _dbg.rout) {
    conShow("con-dbg-audio", true);
    const now = Date.now();
    const inGone = _dbg.lastIn && now - _dbg.lastIn > 3000, outGone = _dbg.lastOut && now - _dbg.lastOut > 3000;
    if (active) {
      if (!_dbg.lastIn && !_dbg.lastOut) note = "No audio packets yet -- start or answer a call";
      else if (inGone && !outGone) { status = "fail"; note = "Audio stopped coming IN (sending still works) -- one-way audio"; }
      else if (outGone && !inGone) { status = "warn"; note = "Nothing going OUT -- normal on a simplex node while nobody talks; key up and watch"; }
      else if (inGone && outGone) { status = "info"; note = "Audio stopped both ways -- the call may have ended"; }
      else { status = "pass"; note = "Audio is flowing both ways"; }
    }
    const kv = conEl("con-dbg-audio-kv");
    if (kv) kv.replaceWith(Object.assign(phKV([["In", _dbg.rateIn + "/s · " + _dbg.rin + " total"],
                                               ["Out", _dbg.rateOut + "/s · " + _dbg.rout + " total"],
                                               ["Far end", _dbg.peer]]), {id: "con-dbg-audio-kv"}));
    const n = conEl("con-dbg-audio-note"); if (n) n.textContent = note;
  } else conShow("con-dbg-audio", false);
  if (_dbg.sipOn || _dbg.sip.length) {
    conShow("con-dbg-sip", true);
    const tb = conEl("con-dbg-sip-tbl");
    if (tb) {
      tb.innerHTML = "";
      const h = phEl("tr"); ["Time", "", "Message", "Address"].forEach(x => h.appendChild(phEl("th", "", x))); tb.appendChild(h);
      _dbg.sip.slice(0, 25).forEach(s => {
        const tr = phEl("tr");
        const ok = /^2\d\d/.test(s.msg), bad = /^[4-6]\d\d/.test(s.msg) && !/^401|^407/.test(s.msg);
        [s.t, s.dir === "in" ? "← in" : "→ out"].forEach(x => tr.appendChild(phEl("td", "", x)));
        tr.appendChild(phEl("td", ok ? "con-c-pass" : (bad ? "con-c-fail" : ""), s.msg));
        tr.appendChild(phEl("td", "", s.addr));
        tb.appendChild(tr);
      });
      if (!_dbg.sip.length) { const tr = phEl("tr"); tr.appendChild(phEl("td", "", "Waiting for SIP messages…")); tb.appendChild(tr); }
    }
  } else conShow("con-dbg-sip", false);
  if (st) { st.className = "reg-card-status " + status; st.textContent = active ? (status === "info" ? label : status.toUpperCase()) : "OFF"; }
  if (mt) mt.textContent = active ? "switches off in " + Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0") : "stopped";
  if (!active && _dbg.tick) { clearInterval(_dbg.tick); _dbg.tick = null; }
}

async function tsRun(c, btn, quiet) {
  if (c.kind === "act" && !await confirm("Are you sure? " + c.label + ".")) return null;
  if (btn) btn.disabled = true;
  const d = await api("/api/console/trun", "POST", {id: c.id, confirm: c.kind === "act"});
  if (btn) btn.disabled = false;
  if (!d || !d.ok) { if (!quiet) toast((d && d.message) || "Check failed", "err"); return null; }
  _conRes.unshift(d);
  if (_conRes.length > _CON_RES_MAX) _conRes.pop();
  conResPaint();
  return d;
}

function tsHdr() {
  const box = conEl("ts-hdr-btns"); if (!box || box.childElementCount) return;
  const run = phEl("button", "btn btn-sm", "Run all"); run.id = "ts-runall"; run.onclick = tsRunAll;
  const cp = phEl("button", "btn btn-muted btn-sm", "⎘ Copy report"); cp.onclick = tsCopyReport;
  box.appendChild(run); box.appendChild(cp);
}

async function tsRunAll() {
  if (!_tsCat) return;
  const btn = conEl("ts-runall"); if (btn) btn.disabled = true;
  const meta = conEl("ts-meta");
  const all = [];
  _tsCat.groups.forEach(g => g.checks.forEach(c => { if (c.kind !== "act") all.push(c); }));
  _tsAll = {started: new Date(), results: [], missed: []};
  for (let i = 0; i < all.length; i++) {
    if (meta) meta.textContent = "running " + (i + 1) + " of " + all.length + ": " + all[i].label + "…";
    const d = await tsRun(all[i], null, true);
    if (d) _tsAll.results.push(d); else _tsAll.missed.push(all[i].label);
  }
  const bad = _tsAll.results.filter(r => r.summary && (r.summary.status === "fail" || r.summary.status === "warn"));
  if (meta) meta.textContent = "done: " + _tsAll.results.length + " checks · " +
    bad.filter(r => r.summary.status === "fail").length + " FAIL · " + bad.filter(r => r.summary.status === "warn").length + " WARN" +
    (_tsAll.missed.length ? " · couldn't run: " + _tsAll.missed.join(", ") : "");
  if (btn) btn.disabled = false;
  toast("All checks done — Copy report to share them", "ok");
}

function conLoad() {
  if (_con.loaded) return _con.loaded;
  _con.loaded = new Promise((resolve, reject) => {
    const css = document.createElement("link"); css.rel = "stylesheet"; css.href = "/static/xterm.css";
    document.head.appendChild(css);
    const s1 = document.createElement("script"); s1.src = "/static/xterm.js";
    s1.onload = () => {
      const s2 = document.createElement("script"); s2.src = "/static/addon-fit.js";
      s2.onload = () => resolve(); s2.onerror = () => reject("could not load addon-fit.js");
      document.head.appendChild(s2);
    };
    s1.onerror = () => reject("could not load xterm.js");
    document.head.appendChild(s1);
  });
  _con.loaded.catch(() => { _con.loaded = null; });
  return _con.loaded;
}

// ---- card: Asterisk console ----
function conState(txt) { const e = conEl("con-state"); if (e) e.textContent = txt; }

function conConnect(ticket) {
  const scr = conEl("con-screen"); scr.innerHTML = ""; conShow("con-screen", true); conShow("con-tools", true);
  if (_con.xt) { try { _con.xt.dispose(); } catch (e) {} }
  const xt = new window.Terminal({cursorBlink: true, fontSize: 13, convertEol: false, scrollback: 5000});
  const fit = new window.FitAddon.FitAddon();
  xt.loadAddon(fit); xt.open(scr);
  _con.xt = xt; _con.fit = fit; _con.ended = "";
  const proto = location.protocol === "https:" ? "wss://" : "ws://";
  const ws = new WebSocket(proto + location.host + "/api/console/ws?ticket=" + encodeURIComponent(ticket));
  ws.binaryType = "arraybuffer";
  _con.ws = ws;
  conState("connecting…");
  ws.onopen = () => { conState("running"); conFit(); xt.focus(); if (_con.st) conStatusPaint(_con.st); };
  ws.onmessage = ev => {
    if (typeof ev.data !== "string") { const u8 = new Uint8Array(ev.data); xt.write(u8); conDbgFeed(u8); return; }
    let m; try { m = JSON.parse(ev.data); } catch (e) { return; }
    if (m.t === "hello") conState("running: " + m.cmd);
    else if (m.t === "exit") {
      _con.ended = m.reason === "idle" ? "closed after 10 idle minutes"
        : m.reason === "logged_out" ? "closed because you were logged out"
        : m.reason === "switched_off" ? "closed because the console was switched off"
        : "finished (exit code " + m.code + ")";
    }
  };
  ws.onclose = ev => {
    conState("ended: " + (_con.ended || ev.reason || "connection closed"));
    if (_con.xt) _con.xt.write("\r\n[console " + (_con.ended || "closed") + "]\r\n");
    _con.ws = null;
    if (_dbg.rtp || _dbg.sipOn) conDbgStop();
    conRefresh();
  };
  xt.onData(d => { if (ws.readyState === 1) ws.send(JSON.stringify({t: "i", d: d})); });
}

// ---- card: Troubleshooting ----
async function tsLoadCatalog() {
  const d = await api("/api/console/tcatalog");
  const box = conEl("ts-btns");
  if (!d || !d.ok || !box) { if (box) box.innerHTML = '<div class="stub-panel">Could not load the checks</div>'; return; }
  _tsCat = d;
  box.innerHTML = "";
  d.groups.forEach(g => {
    const wrap = phEl("div", "con-grp");
    wrap.appendChild(phEl("div", "con-grp-name", g.name));
    const row = phEl("div", "con-grp-btns");
    g.checks.forEach(c => {
      const btn = phEl("button", "btn btn-muted btn-sm" + (c.kind === "act" ? " con-btn-act" : ""), c.label);
      btn.onclick = () => tsRun(c, btn);
      row.appendChild(btn);
    });
    wrap.appendChild(row);
    box.appendChild(wrap);
  });
  if (typeof tsHdr === "function") tsHdr();
}
