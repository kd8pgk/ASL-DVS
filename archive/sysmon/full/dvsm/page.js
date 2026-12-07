window.loadTab_dvsm = function() { loadDvsm(); };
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
