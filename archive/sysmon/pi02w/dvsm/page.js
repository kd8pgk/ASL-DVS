window.loadTab_dvsm = function() { loadDvsm(); };
const _dvsmRevealed = new Map();
const _dvsmSecrets  = new Map();
// ========================================================================
// TAB: DVSM
// ========================================================================
// ---- general ----
async function loadDvsm() {
  
  ["direct", "iaxrpt", "node", "usrp"].forEach(k =>
    _dvsmSetBadge("dvsm-badge-" + k, "info", "...")
  );

  const d = await api("/api/dvsm");
  if (!d) {
    ["direct", "iaxrpt", "node", "usrp"].forEach(k =>
      _dvsmSetBadge("dvsm-badge-" + k, "fail", "ERR")
    );
    toast("DVSM: failed to load config", "warn");
    return;
  }

  const ipEl = document.getElementById("dvsm-node-ip");
  if (ipEl) ipEl.textContent = d.node_ip || "—";

  const a = d.accounts || {};
  _dvsmRenderAccount("dvsm-body-direct", "dvsm-badge-direct", a.direct_iax2 || {}, "direct");
  _dvsmRenderAccount("dvsm-body-iaxrpt", "dvsm-badge-iaxrpt", a.iaxrpt      || {}, "iaxrpt");
  _dvsmRenderAccount("dvsm-body-node",   "dvsm-badge-node",   a.node_mode   || {}, "node");
  _dvsmRenderAccount("dvsm-body-usrp",   "dvsm-badge-usrp",   a.usrp        || {}, "usrp");

  _dvsmRenderCompat("dvsm-body-compat", d.compat || []);
}
function dvsmCopySecret(btn, fid) { dvsmCopy(btn, _dvsmSecrets.get(fid) || ""); }
function dvsmReveal(eyeBtn, fid) {
  _toggleReveal(eyeBtn, fid, _dvsmRevealed, _dvsmSecrets);
}
function _dvsmRenderAccount(bodyId, badgeId, acct, cardKey) {
  _dvsmSetBadge(badgeId, acct.status);
  const body = document.getElementById(bodyId);
  if (!body) return;

  if (!acct.fields) {
    body.innerHTML = `<div class="dvsm-note err">&#x26A0; ${_esc(acct.error || "No data")}</div>`;
    return;
  }

  let rows = "";
  (acct.fields || []).forEach((f, i) => {
    const fid = "dvsm-fv-" + cardKey + "-" + i;
    let valTd, actTd;

    if (f.masked) {
      
      _dvsmRevealed.delete(fid);
      if (f.secret) {
        _dvsmSecrets.set(fid, f.secret);
        valTd = `<td class="dvsm-val-cell">` +
                `<span id="${fid}" class="dvsm-val masked">` +
                `&#x25CF;&#x25CF;&#x25CF;&#x25CF;&#x25CF;&#x25CF;&#x25CF;&#x25CF;</span></td>`;
        actTd = `<td class="dvsm-actions">` +
                `<button class="dvsm-eye" title="Reveal"` +
                ` onclick="dvsmReveal(this,'${fid}')">&#x1F441;</button>` +
                `<button class="dvsm-copy"` +
                ` onclick="dvsmCopySecret(this,'${fid}')">&#x2398;</button>` +
                `</td>`;
      } else {
        
        valTd = `<td class="dvsm-val-cell">` +
                `<span class="dvsm-val placeholder">${_esc(f.note || "not found")}</span></td>`;
        actTd = `<td class="dvsm-actions"></td>`;
      }
    } else {
      const raw = (f.value !== null && f.value !== undefined) ? String(f.value) : "—";
      const noteHtml = f.note
        ? `<span style="display:block;font-size:var(--fs-xs);color:#fff;margin-top:.1rem">` +
          `${_esc(f.note)}</span>`
        : "";
      valTd = `<td class="dvsm-val-cell">` +
              `<span class="dvsm-val${raw === "—" ? " placeholder" : ""}">` +
              `${_esc(raw)}</span>${noteHtml}</td>`;
      actTd = raw !== "—"
        ? `<td class="dvsm-actions">` +
          `<button class="dvsm-copy" data-copyval="${_esc(raw)}"` +
          ` onclick="dvsmCopyAttr(this)">&#x2398;</button></td>`
        : `<td class="dvsm-actions"></td>`;
    }
    rows += `<tr><td class="dvsm-lbl">${_esc(f.label)}</td>${valTd}${actTd}</tr>`;
  });

  let notesHtml = "";
  (acct.notes   || []).forEach(n => {
    notesHtml += `<div class="dvsm-note warn">&#x26A0; ${_esc(n)}</div>`;
  });
  (acct.missing || []).forEach(n => {
    notesHtml += `<div class="dvsm-note err">&#x2717; ${_esc(n)}</div>`;
  });
  if (acct.error) {
    notesHtml += `<div class="dvsm-note src">Source error: ${_esc(acct.error)}</div>`;
  }

  body.innerHTML = `<table class="dvsm-fields">${rows}</table>${notesHtml}`;
}
function _dvsmRenderCompat(bodyId, compat) {
  const body = document.getElementById(bodyId);
  if (!body) return;
  if (!compat || !compat.length) {
    body.innerHTML = `<div class="stub-panel" style="min-height:40px">No checks available</div>`;
    return;
  }

  let html = "";
  let curFile = null;
  compat.forEach(c => {
    const fileKey = (c.source || "").split(/[\s[]/)[0];
    if (fileKey !== curFile) {
      if (curFile !== null) html += `</table>`;
      curFile = fileKey;
      html += `<span class="dvsm-sec-lbl">${_esc(c.source)}</span>` +
              `<table class="dvsm-compat-tbl">`;
    }
    const sub = c.fix || (c.status === "info" && c.value ? c.value : null);
    html += _compatRowHtml(c.key, c.enables, c.status, sub);
  });
  if (curFile !== null) html += `</table>`;
  body.innerHTML = html;
}
