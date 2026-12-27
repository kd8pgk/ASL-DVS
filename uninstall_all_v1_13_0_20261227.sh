#!/usr/bin/env bash
# uninstall_all.sh  v1.13.0  (2026-12-27)
set -u

RED=$'\033[0;31m'; GRN=$'\033[0;32m'; YEL=$'\033[0;33m'; CYN=$'\033[0;36m'; RST=$'\033[0m'
ok()   { echo "${GRN}  ✔ ${RST}$*"; }
info() { echo "${CYN}  → ${RST}$*"; }
warn() { echo "${YEL}  ⚠ ${RST}$*"; }

[[ $EUID -eq 0 ]] || { echo "${RED}Run as root: sudo bash $0${RST}"; exit 1; }

echo "== Suite — Mass Uninstall (instmon, library, and config are left alone) =="
echo

DASH_PATH=/usr/local/bin/nodecontrol.py
if [[ ! -e "$DASH_PATH" && -e /usr/local/bin/asl_dvs_dashboard.py ]]; then
    DASH_PATH=/usr/local/bin/asl_dvs_dashboard.py
fi

HELPER_PATH=/usr/local/bin/44helper.py
if [[ ! -e "$HELPER_PATH" && -e /opt/44helper/asl_dvs_m17_44helper.py ]]; then
    HELPER_PATH=/opt/44helper/asl_dvs_m17_44helper.py
fi
TALKER_PATH=/usr/local/bin/nodetalker.py
if [[ ! -e "$TALKER_PATH" && -e /usr/local/bin/nodelisten.py ]]; then
    TALKER_PATH=/usr/local/bin/nodelisten.py
fi

COMPONENTS=(
    "nodecontrol|${DASH_PATH}|python3"
    "sysmon|/usr/local/bin/sysmon.py|python3"
    "wifimon|/usr/local/bin/wifimon.py|python3"
    "44helper|${HELPER_PATH}|python3"
    "nodetalker|${TALKER_PATH}|python3"
    "lastheard|/usr/local/bin/lastheard.py|python3"
    "noderecorder|/usr/local/bin/noderecorder.py|python3"
    "piper_dashboard|/usr/local/bin/piper_dashboard.py|python3"
    "pibrary|/usr/local/bin/pibrary.py|python3"
    "termon|/usr/local/bin/termon.py|python3"
    "nodemon|/usr/local/bin/nodemon.py|python3"
    "dmrgate|/usr/local/bin/dmrgate.py|python3"
)

for entry in "${COMPONENTS[@]}"; do
    IFS='|' read -r name path interp <<< "$entry"
    echo "-- ${name} --"
    if [[ -f "$path" ]]; then
        info "Found ${path}, running its own --uninstall..."
        if "$interp" "$path" --uninstall; then
            ok "${name} uninstalled"
        else
            warn "${name} --uninstall reported an error (see output above) — check manually"
        fi
    else
        info "Not installed at ${path}, skipping"
    fi
    echo
done

echo "-- confgetter --"
if [[ -e /usr/local/bin/confgetter.sh || -L /usr/local/bin/confgetter.sh ]]; then
    if rm -f /usr/local/bin/confgetter.sh; then
        ok "Removed /usr/local/bin/confgetter.sh (its snapshots stay in the instmon library)"
    else
        warn "Could not remove /usr/local/bin/confgetter.sh — check manually"
    fi
else
    info "Not installed at /usr/local/bin/confgetter.sh, skipping"
fi
echo

echo "-- confputter --"
if [[ -e /usr/local/bin/confputter.py || -L /usr/local/bin/confputter.py ]]; then
    if rm -f /usr/local/bin/confputter.py; then
        ok "Removed /usr/local/bin/confputter.py (its backups stay in /var/lib/confputter/backups)"
    else
        warn "Could not remove /usr/local/bin/confputter.py — check manually"
    fi
else
    info "Not installed at /usr/local/bin/confputter.py, skipping"
fi
echo

OWNED=/var/lib/asl_dvs/owned_files.json
echo "-- system files the tools left behind --"
if [[ -f "$OWNED" ]]; then
    left=0
    while IFS= read -r -d '' f; do
        if rm -f -- "$f"; then
            ok "Removed ${f}"
            left=1
        else
            warn "Could not remove ${f} — check manually"
        fi
    done < <(python3 - "$OWNED" <<'PY'
import glob, json, os, re, sys
try:
    tools = json.load(open(sys.argv[1], encoding="utf-8")).get("tools", {})
except (OSError, ValueError, AttributeError):
    tools = {}
tag = re.compile(r"44helper|wifimon|asl_dvs|sysmon")
seen = set()
for ent in tools.values() if isinstance(tools, dict) else ():
    pats = ent.get("patterns", []) if isinstance(ent, dict) else []
    for p in pats if isinstance(pats, list) else []:
        if not isinstance(p, str) or not p.startswith("/etc/") or "/../" in p or not tag.search(os.path.basename(p)):
            continue
        for f in glob.glob(p):
            if f not in seen and (os.path.islink(f) or os.path.isfile(f)) and tag.search(os.path.basename(f)):
                seen.add(f)
                sys.stdout.write(f + "\0")
PY
)
    if [[ "$left" == 1 ]]; then
        systemctl daemon-reload 2>/dev/null || true
        warn "Reboot to apply the removed system settings"
    else
        info "None left"
    fi
else
    info "No list at ${OWNED}, skipping"
fi
echo

BOOT_CFG=/boot/firmware/config.txt
echo "-- config.txt (HDMI/video driver, GPU memory) --"
if [[ -f "$BOOT_CFG" ]] && grep -q -e '^#ASL-DVS-VIDEO-OFF# ' -e '^#ASL-DVS-GPUMEM-BEGIN' "$BOOT_CFG"; then
    cp -p "$BOOT_CFG" "${BOOT_CFG}.asl_dvs.bak"
    if sed -i -e 's/^#ASL-DVS-VIDEO-OFF# //' -e '/^#ASL-DVS-GPUMEM-BEGIN/,/^#ASL-DVS-GPUMEM-END/d' "$BOOT_CFG"; then
        sync
        ok "Restored the video driver and GPU memory in ${BOOT_CFG} (backup ${BOOT_CFG}.asl_dvs.bak)"
        warn "Reboot to apply"
    else
        warn "Could not edit ${BOOT_CFG} — restore it from ${BOOT_CFG}.asl_dvs.bak"
    fi
else
    info "No ASL-DVS changes in ${BOOT_CFG}, skipping"
fi
echo

echo "== Done =="
echo "Untouched by design: instmon (and /usr/local/lib/asl_dvs/instmon), /etc/asl_dvs/ (config, including sysmon,"
echo "wifimon, 44helper and pibrary), /var/lib/asl_dvs/ (working data and the instmon library). Terminal Monitor's settings, certificate (/etc/asl_dvs/termon_tls)"
echo "and its 'termon' system user also stay. So do Node Monitor's settings (/etc/asl_dvs/nodemon.conf)"
echo "and DMR_1701_Gateway's (/etc/asl_dvs/dmrgate/dmrgate.json), with its DMR network passwords."
echo "Last Heard's settings (/etc/asl_dvs/lastheard.json), Node Recorder's recordings, Pibrary's media library"
echo "and Pi-Piper's voices and files (/srv/piper_dashboard) stay too."
if grep -q -e 'nodelisten' -e 'nodetalker' /etc/asterisk/rpt.conf 2>/dev/null; then
    warn "rpt.conf still has Node Talker lines (nodelisten / nodetalker) — check /etc/asterisk/rpt.conf"
fi
