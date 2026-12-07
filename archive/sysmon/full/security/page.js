function _ovSecurityJump(checkId) {
  if (!_enabledTabSet.has("security")) return;
  switchTab("security", "255,90,120");
  setTimeout(() => {
    if (typeof secToggle === "function" && !_secOpen.has(checkId + ":why")) {
      secToggle(checkId, "why");
    }
    document.getElementById("sec-row-" + checkId)
            ?.scrollIntoView({block: "center", behavior: "smooth"});
  }, 350);
}
function _ovWireSecurityJump(el, checkId, why) {
  if (!_enabledTabSet.has("security")) return;
  el.classList.add("sec-link");
  el.title = (el.title ? el.title + "\n\n" : "") + why;
  el.onclick = e => { e.preventDefault(); e.stopPropagation(); _ovSecurityJump(checkId); };
}
  if (svc.owner_is_root && !svc.owner_exempt) {
    _ovWireSecurityJump(el, "service_nonroot",
                         "Click for the Security tab's explanation");
  }
  if (svc.perm_verdict === "fail" || svc.perm_verdict === "warn") {
    _ovWireSecurityJump(el, "unit_file_perms",
                         "Click for the Security tab's explanation");
  }
let _secData = null;
let _secBusy = false;
const _secOpen = new Set();
const _SEC_LAYER_IDS = ["dvswitch", "asl", "usrp2m17", "cross-cutting"];
function secToggle(id, kind) {
  const key   = id + ":" + kind;
  const panel = document.getElementById("sec-" + kind + "-" + id);
  const btn   = document.getElementById("sec-btn-" + kind + "-" + id);
  if (!panel) return;
  const show = panel.hidden;
  panel.hidden = !show;
  if (show) _secOpen.add(key); else _secOpen.delete(key);
  if (btn) {
    btn.classList.toggle("on", show);
    btn.setAttribute("aria-expanded", show ? "true" : "false");
  }
}
window.loadTab_security = function() {
  if (!_enabledTabSet.has("security")) return;
  _secFetch(false);
};
// ========================================================================
// TAB: Security
// ========================================================================
// ---- general ----
function _secIcon(status) {
  if (status === "pass") return ["ok",   "✓"];
  if (status === "fail") return ["fail", "✗"];
  if (status === "warn") return ["warn", "⚠"];
  return ["pend", "◌"];
}

function _secRowDetail(c) {
  const d = c.detail || {};
  if (Array.isArray(d.binds) && d.binds.length) {
    const bad = d.binds.filter(b => b.verdict && b.verdict !== "pass");
    if (bad.length) {
      const b = bad[0];
      return `${b.addr || "?"}:${b.port} ${b.scope}` +
             (bad.length > 1 ? ` +${bad.length - 1}` : "");
    }
    const listening = d.binds.filter(b => b.scope !== "not_listening");
    return listening.length ? `${listening.length} bind(s), all local/VPN`
                            : "configured, not listening";
  }
  if (Array.isArray(d.units) && d.units.length) {
    const bad = d.units.filter(u => u.verdict !== "pass");
    return bad.length ? `${bad.length} unit(s) as root` : `${d.units.length} unit(s) ok`;
  }
  if (Array.isArray(d.reasons) && d.reasons.length) return d.reasons[0];
  if (Array.isArray(d.notes)   && d.notes.length)   return d.notes[0];
  if (Array.isArray(d.findings) && d.findings.length) return d.findings[0];
  if (d.jails && d.jails.length) return d.jails.join(", ");
  return "";
}

function _secRefs(refs) {
  if (!Array.isArray(refs) || !refs.length) return "";
  const items = refs.map(r => r && r.url
    ? `<a href="${_esc(r.url)}" target="_blank" rel="noopener noreferrer"
         >&#8599; ${_esc(r.label)}</a>`
    : `<span class="sec-ref-plain">&#8226; ${_esc((r && r.label) || "")}</span>`
  ).join("");
  return `<span class="sec-note-h">References</span>
    <span class="sec-refs">${items}</span>`;
}

function _secNoteWhy(c) {
  const p = t => `<span class="sec-note-p">${_esc(t)}</span>`;
  return `<div class="ast-check-note sec-note" id="sec-why-${_esc(c.id)}"${
      _secOpen.has(c.id + ":why") ? "" : " hidden"}>
    <span class="sec-note-h">Severity</span>
    <span class="sec-sev ${_esc(c.severity)}">${_esc(c.severity)}</span>
    <span class="sec-note-h">What this check reads</span>${p(c.source)}
    <span class="sec-note-h">What the result means</span>${p(c.meaning)}
    ${c.risk ? `<span class="sec-note-h">Why it matters</span>${p(c.risk)}` : ""}
    <span class="sec-note-h">How to fix it</span>${p(c.remediation)}
    ${_secRefs(c.references)}
  </div>`;
}

function _secNoteRaw(c) {
  let body;
  try { body = JSON.stringify(c.detail, null, 2); }
  catch (e) { body = String(c.detail); }
  const redacted = c.sensitive
    ? `<div class="sec-redacted">&#128274; This check reads credential
         material. What you see below is all the backend produces for it:
         booleans and lengths, redacted server-side before the response was
         built. No secret value is sent to this page.</div>`
    : "";
  return `<div class="ast-check-note sec-note" id="sec-raw-${_esc(c.id)}"${
      _secOpen.has(c.id + ":raw") ? "" : " hidden"}>
    <span class="sec-note-h">Raw check output</span>
    ${redacted}
    <div class="sec-note-raw">${_esc(body)}</div>
  </div>`;
}

function _secRow(c) {
  const [icls, ichar] = _secIcon(c.status);
  const dcls = c.status === "pass" ? "ok" : c.status === "fail" ? "fail"
             : c.status === "warn" ? "warn" : "";
  const id   = _esc(c.id);
  const whyOn = _secOpen.has(c.id + ":why") ? " on" : "";
  const rawOn = _secOpen.has(c.id + ":raw") ? " on" : "";
  return `<div class="hw-check-row" id="sec-row-${id}">
    <span class="hw-check-icon ${icls}">${ichar}</span>
    <span class="hw-check-label">${_esc(c.label)}</span>
    <span class="sec-row-actions">
      <span class="sec-row-detail ${dcls}" title="${_esc(_secRowDetail(c))}"
        >${_esc(_secRowDetail(c))}</span>
      <button class="ast-toggle${whyOn}" id="sec-btn-why-${id}"
              aria-expanded="${_secOpen.has(c.id + ":why")}"
              title="source, meaning and fix"
              onclick="secToggle('${id}','why')">?</button>
      <button class="ast-toggle${rawOn}" id="sec-btn-raw-${id}"
              aria-expanded="${_secOpen.has(c.id + ":raw")}"
              title="raw check output"
              onclick="secToggle('${id}','raw')">raw</button>
    </span>
  </div>` + _secNoteWhy(c) + _secNoteRaw(c);
}

function _secSetCard(layerId, layer, checks) {
  const body   = document.getElementById("sec-body-" + layerId);
  const badge  = document.getElementById("sec-status-" + layerId);
  const meta   = document.getElementById("sec-meta-" + layerId);
  if (!body) return;

  if (badge) {
    const st = (layer && layer.status) || "info";
    badge.className   = "reg-card-status " + (st === "not_implemented" || st === "error" ? "info" : st);
    badge.textContent = st.replace("_", " ").toUpperCase();
  }
  if (meta) {
    const c = (layer && layer.counts) || {};
    meta.textContent = c.fail ? `${c.fail} issue${c.fail === 1 ? "" : "s"}`
                     : c.warn ? `${c.warn} warning${c.warn === 1 ? "" : "s"}`
                     : c.total ? "all clear" : "—";
  }
  if (!checks.length) {
    body.innerHTML = '<div class="stub-panel" style="min-height:60px">No checks in this layer</div>';
    return;
  }
  body.innerHTML = checks.map(_secRow).join("");
}

function _secShowUnreachable() {
  _SEC_LAYER_IDS.forEach(l => {
    const body = document.getElementById("sec-body-" + l);
    if (body) body.innerHTML =
      '<div class="stub-panel" style="min-height:60px">Server unreachable</div>';
    const badge = document.getElementById("sec-status-" + l);
    if (badge) { badge.className = "reg-card-status"; badge.textContent = "—"; }
  });
  ["pass","warn","fail","total"].forEach(k => {
    const el = document.getElementById("sec-n-" + k);
    if (el) el.textContent = "–";
  });
}

function secRender(d) {
  _secData = d;
  const sum = d.summary || {};
  const set = (id, v) => { const el = document.getElementById(id);
                            if (el) el.textContent = (v === undefined ? "–" : v); };
  set("sec-n-pass",  sum.pass);
  set("sec-n-warn",  sum.warn);
  set("sec-n-fail",  sum.fail);
  set("sec-n-total", sum.total);

  const ts = document.getElementById("sec-last-run");
  if (ts) {
    const when = d.last_run_timestamp
      ? new Date(d.last_run_timestamp * 1000).toLocaleTimeString()
      : "never";
    ts.textContent = d.cached
      ? `last run ${when} · cached (${d.cache_age_sec || 0}s old)`
      : `last run ${when}`;
  }

  const byLayer = {};
  (d.layers || []).forEach(l => { byLayer[l.id] = l; });
  _SEC_LAYER_IDS.forEach(l => {
    _secSetCard(l, byLayer[l], (d.checks || []).filter(c => c.layer === l));
  });
}

function _secSetBusy(busy) {
  _secBusy = busy;
  const all = document.getElementById("sec-rerun-all");
  if (all) {
    all.disabled    = busy;
    all.textContent = busy ? "Running…" : "↻ Re-run checks";
  }
  document.querySelectorAll(".sec-card-rerun").forEach(b => { b.disabled = busy; });
  const bar = document.querySelector("#panel-security .sec-summary");
  if (bar) bar.classList.toggle("sec-busy", busy);
}

async function _secFetch(refresh) {
  if (_secBusy) return;
  _secSetBusy(true);
  try {
    const d = await api("/api/security/checks" + (refresh ? "?refresh=1" : ""));
    if (!d || !d.ok) { _secShowUnreachable(); return; }
    secRender(d);
  } finally {
    _secSetBusy(false);
  }
}

function secRerun() { _secFetch(true); }
function secText() {
  const d = _secData;
  if (!d || !d.checks) return "";
  const s = d.summary || {};
  const out = _dtStamp(`Security - pass ${s.pass ?? "-"}, warn ${s.warn ?? "-"}, fail ${s.fail ?? "-"}, checks ${s.total ?? "-"}`);
  const byLayer = {};
  (d.layers || []).forEach(l => { byLayer[l.id] = l; });
  _SEC_LAYER_IDS.forEach(id => {
    const cs = d.checks.filter(c => c.layer === id);
    if (!cs.length) return;
    const l = byLayer[id] || {};
    out.push(`[${id}] ${(l.status || "").toUpperCase()}`);
    cs.forEach(c => {
      const det = _secRowDetail(c);
      out.push(`  ${String(c.status || "").toUpperCase().padEnd(5)} ${c.label}${det ? " - " + det : ""}`);
      if (c.status && c.status !== "pass" && c.status !== "info") {
        if (c.meaning) out.push("        Meaning: " + c.meaning);
        if (c.remediation) out.push("        Fix: " + c.remediation);
      }
    });
    out.push("");
  });
  return out.join("\n").trimEnd();
}
