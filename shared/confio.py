USED_BY = {
    "stream_job": ("routerflasher", "kindleflasher", "noderecorder", "piper_dashboard", "dmrgate"),
    "svx_log_state": ("nodetalker", "nodemon", "nodecontrol", "noderecorder"),
    "zello_bridge_state": ("sysmon", "nodecontrol", "nodetalker", "noderecorder"),
    "atomic_write": ("termon", "instmon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "nodetalker", "amp_nodetalker", "44helper", "wifimon", "confputter", "pibrary", "noderecorder", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "ami_credentials": ("nodetalker", "noderecorder", "nodemon", "sysmon_pi02w", "sysmon"),
    "move_dir": ("sysmon_pi02w", "wifimon", "44helper", "pibrary", "instmon", "nodetalker", "noderecorder"),
    "move_file": ("sysmon_pi02w", "wifimon", "44helper", "pibrary", "instmon", "nodetalker", "noderecorder"),
    "ini_update": ("nodetalker", "noderecorder", "nodemon", "pibrary", "termon", "piper_dashboard", "instmon", "wifimon", "dmrgate"),
    "tool_announce": ("nodecontrol_pi02w", "sysmon_pi02w", "nodetalker", "noderecorder", "nodemon", "instmon", "wifimon", "44helper", "pibrary", "piper_dashboard", "lastheard", "dmrgate"),
    "tool_ports": ("nodecontrol_pi02w", "sysmon_pi02w", "instmon", "nodemon", "nodetalker", "piper_dashboard"),
    "owned_record": ("wifimon", "44helper", "sysmon_pi02w"),
    "http_get": ("44helper",),
    "bt_run": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_clean": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_users": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_user": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_user_argv": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_mac_ok": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_parse_devices": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_parse_info": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_parse_cards": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_headset_profile": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_cards": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_info": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_devices": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_step": ("44helper", "sysmon", "sysmon_pi02w"),
    "BtSession": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_use_headset": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_pair": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_scan": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_device": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_power": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_set_profile": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_prepare": ("44helper", "sysmon", "sysmon_pi02w"),
    "bt_overview": ("sysmon", "sysmon_pi02w"),
    "BtJob": ("sysmon", "sysmon_pi02w"),
    "fill_secrets": ("44helper", "confputter"),
    "firewall_backend": ("termon", "nodecontrol", "sysmon", "sysmon_pi02w", "nodecontrol_pi02w", "wifimon", "instmon", "44helper", "nodetalker", "amp_nodetalker", "pibrary", "noderecorder", "nodemon", "piper_dashboard", "lastheard", "dmrgate"),
    "open_firewall_port": ("termon", "nodecontrol", "sysmon", "sysmon_pi02w", "nodecontrol_pi02w", "wifimon", "instmon", "44helper", "nodetalker", "amp_nodetalker", "pibrary", "noderecorder", "nodemon", "piper_dashboard", "lastheard", "dmrgate"),
    "close_firewall_port": ("termon", "nodecontrol", "sysmon", "sysmon_pi02w", "nodecontrol_pi02w", "wifimon", "instmon", "44helper", "nodetalker", "amp_nodetalker", "pibrary", "noderecorder", "nodemon", "piper_dashboard", "lastheard", "dmrgate"),
    "system_profile": ("44helper", "wifimon"),
    "allmon3_sync": ("44helper", "nodecontrol", "nodecontrol_pi02w", "nodetalker", "noderecorder"),
    "suitelog_redact": ("nodetalker", "instmon"),
    "suitelog_append": ("nodetalker", "instmon"),
    "suitelog_rows": ("nodetalker", "instmon"),
    "suitelog_flag": ("nodetalker", "instmon"),
    "rpt_scan": ("noderecorder", "44helper", "nodecontrol", "nodecontrol_pi02w", "nodemon"),
    "rpt_next_free": ("44helper", "nodecontrol", "nodecontrol_pi02w"),
    "rpt_remove_private": ("noderecorder",),
    "svc_table": ("nodetalker", "nodecontrol", "nodecontrol_pi02w"),
    "svc_uptime_text": ("nodetalker", "nodecontrol", "nodecontrol_pi02w", "dmrgate"),
    "svc_unit_info": ("nodetalker", "nodecontrol", "nodecontrol_pi02w", "sysmon_pi02w", "dmrgate"),
    "svc_classify": ("nodetalker", "nodecontrol", "nodecontrol_pi02w", "dmrgate"),
    "svc_rows": ("nodetalker", "nodecontrol", "nodecontrol_pi02w"),
    "reg_parse": ("nodecontrol",),
    "svc_reg_state": ("nodetalker", "nodecontrol", "nodecontrol_pi02w"),
    "reg_nodes": ("nodetalker", "sysmon_pi02w", "nodecontrol_pi02w"),
    "reg_verdict": ("nodetalker", "sysmon_pi02w", "nodecontrol_pi02w"),
    "sess_policy": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "termon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "sess_digest": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "termon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "sess_stamp": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "termon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "sess_dead": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "termon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "sess_new": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "termon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "sess_check": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "termon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "sess_drop": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "nodemon"),
    "sess_drop_all": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "termon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher"),
    "sess_dump": ("44helper",),
    "sess_load": ("44helper",),
    "sess_cookie_name": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "sess_cookie": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "sess_cookie_clear": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher"),
    "sess_token_from": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher"),
    "lock_wait": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "lock_fail": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "lock_ok": ("nodetalker", "noderecorder", "instmon", "pibrary", "wifimon", "44helper", "nodecontrol_pi02w", "sysmon_pi02w", "nodecontrol", "sysmon", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "sess_tokens_from": ("nodetalker", "nodemon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "lastheard", "dmrgate"),
    "sess_cookies_set": ("nodetalker", "nodemon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "lastheard", "dmrgate"),
    "sess_refused_note": ("nodetalker", "nodemon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w"),
    "auth_shared_mutate": ("nodetalker", "nodemon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "lastheard", "dmrgate"),
    "auth_sess_load": ("nodetalker", "nodemon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "lastheard", "dmrgate"),
    "auth_sess_save": ("nodetalker", "nodemon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "lastheard", "dmrgate"),
    "auth_issue": ("nodetalker", "nodemon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "lastheard", "dmrgate"),
    "auth_check": ("nodetalker", "nodemon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "lastheard", "dmrgate"),
    "auth_drop": ("nodetalker", "nodemon"),
    "auth_revoke_all": ("nodetalker", "nodemon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "lastheard", "dmrgate"),
    "auth_lock_wait": ("nodetalker", "nodemon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "lastheard", "dmrgate"),
    "auth_lock_fail": ("nodetalker", "nodemon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "lastheard", "dmrgate"),
    "auth_lock_ok": ("nodetalker", "nodemon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "lastheard", "dmrgate"),
    "login_ui_html": ("nodetalker", "noderecorder", "instmon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "pibrary", "wifimon", "44helper", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "login_ui_inject": ("nodetalker", "noderecorder", "instmon", "nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "pibrary", "wifimon", "44helper", "nodemon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "login_focus_inject": ("lastheard", "nodetalker", "piper_dashboard", "instmon", "routerflasher", "kindleflasher", "wifimon", "noderecorder", "sysmon_pi02w", "nodecontrol_pi02w", "sysmon", "termon", "44helper", "pibrary", "nodemon", "dmrgate"),
    "tls_refusal_text": ("nodemon",),
    "tls_lan_ips": ("nodetalker", "noderecorder", "sysmon_pi02w", "nodecontrol_pi02w", "sysmon", "nodemon", "lastheard", "dmrgate"),
    "tls_ensure_cert": ("nodetalker", "noderecorder", "sysmon_pi02w", "nodecontrol_pi02w", "sysmon", "nodemon", "lastheard", "dmrgate"),
    "tls_node_dir": ("nodetalker", "noderecorder", "sysmon_pi02w", "nodecontrol_pi02w", "nodemon", "lastheard", "dmrgate"),
    "tls_set_aside": ("nodetalker", "noderecorder", "sysmon_pi02w", "nodecontrol_pi02w", "sysmon", "lastheard", "dmrgate"),
    "tls_context": ("nodetalker", "noderecorder", "sysmon_pi02w", "nodecontrol_pi02w", "sysmon", "lastheard", "dmrgate"),
    "tls_redirect": ("nodetalker", "noderecorder", "sysmon_pi02w", "nodecontrol_pi02w", "sysmon", "lastheard", "dmrgate"),
    "tls_finish_request": ("nodetalker", "noderecorder", "sysmon_pi02w", "nodecontrol_pi02w", "sysmon", "lastheard", "dmrgate"),
    "tls_start": ("nodetalker", "noderecorder", "sysmon_pi02w", "nodecontrol_pi02w", "sysmon", "lastheard", "dmrgate"),
    "tls_secure": ("nodetalker", "noderecorder", "sysmon_pi02w", "nodecontrol_pi02w", "sysmon", "lastheard", "dmrgate"),
    "ami_msg": ("sysmon_pi02w", "nodetalker", "nodemon", "noderecorder", "sysmon"),
    "ami_read": ("sysmon_pi02w", "nodetalker", "nodemon", "noderecorder", "sysmon"),
    "ami_read_for": ("sysmon_pi02w", "nodetalker", "nodemon", "noderecorder", "sysmon"),
    "ami_output": ("sysmon_pi02w", "nodetalker", "nodemon", "noderecorder", "sysmon"),
    "AmiCmd": ("sysmon_pi02w", "nodetalker", "noderecorder", "sysmon"),
    "ami_or_cli": ("sysmon_pi02w", "nodetalker", "noderecorder", "sysmon"),
    "etag_of": ("sysmon_pi02w", "nodecontrol_pi02w", "nodetalker", "nodemon", "noderecorder", "pibrary", "instmon", "sysmon", "nodecontrol"),
    "etag_match": ("sysmon_pi02w", "nodecontrol_pi02w", "nodetalker", "nodemon", "noderecorder", "pibrary", "instmon", "sysmon", "nodecontrol"),
    "with_work_ms": ("sysmon_pi02w", "nodecontrol_pi02w", "nodetalker", "nodemon", "noderecorder", "pibrary", "instmon", "sysmon", "nodecontrol"),
    "Warm": ("nodetalker", "noderecorder"),
    "etag_stable": ("nodetalker", "noderecorder"),
    "ami_read_many": ("nodemon",),
    "CryptCheck": ("nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "nodetalker", "noderecorder", "nodemon", "instmon", "pibrary", "wifimon", "44helper", "termon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "_glob_pyc": ("nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "44helper", "instmon", "wifimon"),
    "_prune_pyc": ("nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "44helper", "instmon", "wifimon"),
    "_pyc_for": ("sysmon", "sysmon_pi02w", "44helper", "instmon", "wifimon"),
    "_read_wifimon_shutdown_state": ("nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w"),
    "_parse_ip": ("nodetalker", "noderecorder", "nodemon", "lastheard", "dmrgate"),
    "page_answers": ("nodetalker", "noderecorder", "nodemon"),
    "_ws_frame": ("44helper",),
    "_WSProtocolError": ("44helper",),
    "read_shadow_hash": ("nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "nodetalker", "noderecorder", "nodemon", "instmon", "pibrary", "44helper", "termon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "verify_password": ("nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "nodetalker", "noderecorder", "nodemon", "instmon", "pibrary", "44helper", "termon", "piper_dashboard", "routerflasher", "kindleflasher", "lastheard", "dmrgate"),
    "sd_notify": ("nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "nodetalker", "noderecorder", "nodemon", "instmon", "pibrary", "wifimon", "44helper", "termon", "piper_dashboard", "lastheard", "dmrgate"),
    "launcher_write": ("nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "nodetalker", "noderecorder", "nodemon", "instmon", "pibrary", "wifimon", "44helper", "piper_dashboard", "lastheard", "dmrgate"),
    "launcher_remove": ("nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "nodetalker", "noderecorder", "nodemon", "instmon", "pibrary", "wifimon", "44helper", "piper_dashboard", "lastheard", "dmrgate"),
    "appauth_state": ("sysmon_pi02w", "nodecontrol_pi02w"),
    "log_collect": ("sysmon", "sysmon_pi02w", "nodetalker", "noderecorder", "nodemon", "wifimon", "44helper", "instmon", "pibrary", "routerflasher", "kindleflasher", "piper_dashboard"),
}


def atomic_write(path, data, mode=None, new_mode=0o600, skip_same=False):
    import os
    import secrets
    import stat
    path = os.fspath(path)
    if isinstance(data, str):
        data = data.encode("utf-8")
    folder = os.path.dirname(path) or "."
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        st = None
    if st is not None and not stat.S_ISREG(st.st_mode):
        st = None
    if skip_same and st is not None:
        try:
            with open(path, "rb") as fh:
                if fh.read() == data:
                    return False
        except OSError:
            pass
    tmp = os.path.join(folder, ".%s.%s.tmp" % (os.path.basename(path), secrets.token_hex(6)))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        if st is not None and os.geteuid() == 0:
            os.fchown(fd, st.st_uid, st.st_gid)
        if mode is not None:
            os.fchmod(fd, mode)
        elif st is not None:
            os.fchmod(fd, stat.S_IMODE(st.st_mode))
        else:
            os.fchmod(fd, new_mode)
        os.fsync(fd)
    except BaseException:
        os.close(fd)
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    os.close(fd)
    try:
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    try:
        dfd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except OSError:
        pass
    return True



def tool_announce(name, port, scheme, version, run_dir="/run/asl_dvs/tools"):
    import json
    import os
    try:
        os.makedirs(run_dir, mode=0o755, exist_ok=True)
        data = json.dumps({"tool": str(name), "port": int(port), "scheme": "https" if scheme == "https" else "http",
                           "version": str(version)[:40], "pid": os.getpid()}, sort_keys=True) + "\n"
        atomic_write(os.path.join(run_dir, str(name) + ".json"), data, mode=0o644, new_mode=0o644)
        return True
    except (OSError, ValueError, TypeError):
        return False


def tool_ports(run_dir="/run/asl_dvs/tools"):
    import json
    import os
    import re
    out = {}
    try:
        names = sorted(os.listdir(run_dir))
    except OSError:
        return out
    for fname in names:
        name = fname[:-5]
        if not fname.endswith(".json") or not re.fullmatch(r"[a-z0-9_]{1,32}", name):
            continue
        try:
            fd = os.open(os.path.join(run_dir, fname), os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as fh:
                d = json.loads(fh.read(4096).decode("utf-8"))
            port, pid = d["port"], d["pid"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if d.get("tool") != name or d.get("scheme") not in ("http", "https"):
            continue
        if type(port) is not int or not 1 <= port <= 65535 or type(pid) is not int or pid < 2:
            continue
        if not os.path.exists("/proc/%d" % pid):
            continue
        out[name] = {"port": port, "scheme": d["scheme"], "version": str(d.get("version", ""))[:40]}
    return out


def owned_record(tool, patterns, list_path="/var/lib/asl_dvs/owned_files.json"):
    import fcntl
    import glob
    import json
    import os
    try:
        os.makedirs(os.path.dirname(list_path), mode=0o755, exist_ok=True)
        fd = os.open(list_path + ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            with open(list_path, encoding="utf-8") as fh:
                tools = json.load(fh).get("tools")
        except (OSError, ValueError, AttributeError):
            tools = None
        if not isinstance(tools, dict):
            tools = {}
        pats = sorted({p for p in patterns if isinstance(p, str) and p.startswith("/etc/") and "/../" not in p})
        files = sorted({f for p in pats for f in glob.glob(p) if os.path.islink(f) or os.path.isfile(f)})
        tools[str(tool)] = {"patterns": pats, "files": files}
        atomic_write(list_path, json.dumps({"v": 1, "tools": tools}, indent=1, sort_keys=True) + "\n",
                     mode=0o644, new_mode=0o644)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)

def move_dir(old, new, mode=0o755):
    import os
    try:
        if os.path.isdir(new) and not os.path.islink(new):
            if not os.path.lexists(old):
                os.symlink(new, old)
            return new
        if os.path.isdir(old) and not os.path.islink(old) and not os.path.lexists(new):
            os.makedirs(os.path.dirname(new), mode=0o755, exist_ok=True)
            try:
                os.rename(old, new)
            except OSError:
                os.symlink(old, new)
                return new
            os.symlink(new, old)
            return new
        if not os.path.lexists(new) and (not os.path.lexists(old) or os.path.islink(old)):
            os.makedirs(new, mode=mode)
            if not os.path.lexists(old):
                os.symlink(new, old)
            return new
    except OSError:
        pass
    return new if os.path.isdir(new) else old


def move_file(old, new, link=False):
    import os
    import shutil
    try:
        if os.path.isfile(old) and not os.path.islink(old):
            os.makedirs(os.path.dirname(new), mode=0o755, exist_ok=True)
            try:
                os.replace(old, new)
            except OSError:
                shutil.copy2(old, new + ".moving")
                os.replace(new + ".moving", new)
                os.remove(old)
        if link and os.path.exists(new) and not os.path.lexists(old):
            os.symlink(new, old)
    except OSError:
        pass
    return old if os.path.isfile(old) and not os.path.islink(old) else new


def ini_update(text, section, values):
    import configparser
    import re
    try:
        configparser.ConfigParser(interpolation=None).read_string(text or "")
    except configparser.Error:
        text = ""
    head = re.compile(r"^\s*\[([^\]]+)\]\s*$")
    pair = re.compile(r"^([^=:#;\s][^=:]*?)\s*[=:]")
    want = {}
    for key, value in values.items():
        clean = " ".join(str(value).splitlines()).strip()
        want[str(key).strip().lower()] = (str(key).strip(), clean)
    lines = (text or "").splitlines()
    out = []
    cur = None
    seen = set()
    last = None
    skipping = False
    for line in lines:
        m = head.match(line)
        if m:
            skipping = False
            cur = m.group(1).strip()
            out.append(line)
            if cur == section:
                last = len(out)
            continue
        if cur == section:
            if skipping and line[:1] in (" ", "\t") and line.strip():
                continue
            skipping = False
            p = pair.match(line)
            if p and p.group(1).strip().lower() in want:
                k = p.group(1).strip().lower()
                skipping = True
                if k in seen:
                    continue
                seen.add(k)
                out.append("%s = %s" % want[k])
                last = len(out)
                continue
            out.append(line)
            if line.strip():
                last = len(out)
            continue
        out.append(line)
    missing = ["%s = %s" % want[k] for k in want if k not in seen]
    if last is None:
        while out and not out[-1].strip():
            out.pop()
        if out:
            out.append("")
        out.append("[%s]" % section)
        out.extend(missing)
    else:
        out[last:last] = missing
    return "\n".join(out) + "\n"


def http_get(url, max_bytes, timeout=20):
    import urllib.request
    if not url.startswith("https://"):
        raise ValueError("only https addresses are fetched")
    req = urllib.request.Request(url, headers={"User-Agent": "asl-dvs"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("the download is larger than %d bytes" % max_bytes)
    return data


def fill_secrets(text, current, supplied=None, is_json=False):
    import json
    import re
    tag_re = re.compile(r"<redacted:[0-9a-f]{8}>")
    hdr_re = re.compile(r"^\s*\[([^\]]+)\]")
    supplied = supplied or {}
    if is_json:
        try:
            data = json.loads(text)
            cur = json.loads(current) if current is not None else None
        except ValueError:
            data = None
            cur = None
        if data is not None:
            resolved = [0]
            unresolved = []

            def walk(node, cnode, path):
                if isinstance(node, dict):
                    return {k: walk(v, cnode.get(k) if isinstance(cnode, dict) else None, path + [str(k)])
                            for k, v in node.items()}
                if isinstance(node, list):
                    return [walk(v, cnode[i] if isinstance(cnode, list) and i < len(cnode) else None,
                                 path + [str(i)]) for i, v in enumerate(node)]
                if isinstance(node, str) and tag_re.fullmatch(node):
                    if node in supplied:
                        resolved[0] += 1
                        return supplied[node]
                    if cnode is not None and not (isinstance(cnode, str) and tag_re.fullmatch(cnode)):
                        resolved[0] += 1
                        return cnode
                    unresolved.append({"line": 0, "key": ".".join(path), "tag": node})
                    return ""
                return node
            out = walk(data, cur, [])
            return json.dumps(out, indent=1, sort_keys=True) + "\n", resolved[0], unresolved
    by_sec = {}
    if current is not None:
        sec = ""
        for line in current.split("\n"):
            hm = hdr_re.match(line)
            if hm:
                sec = hm.group(1)
            by_sec.setdefault(sec, []).append(line)
    out = []
    unresolved = []
    resolved = 0
    seen = {}
    sec = ""
    for n, line in enumerate(text.split("\n"), 1):
        hm = hdr_re.match(line)
        if hm:
            sec = hm.group(1)
        body = line.lstrip()
        tags = tag_re.findall(body)
        if not tags:
            out.append(line)
            continue
        indent = line[:len(line) - len(body)]
        parts = tag_re.split(body)
        shape = tag_re.sub("\x00", body)
        k = seen.get((sec, shape), 0)
        seen[(sec, shape)] = k + 1
        got = None
        if not all(t in supplied for t in tags):
            pats = [re.escape(p).replace("\\ ", r"\s*") for p in parts]
            rx = "^" + "".join(pats[i] + ("(.*?)" if i < len(pats) - 1 else "") for i in range(len(pats))) + "$"
            try:
                pat = re.compile(rx)
            except re.error:
                pat = None
            if pat is not None:
                hits = []
                for cur_line in by_sec.get(sec, []):
                    cm = pat.match(cur_line.lstrip())
                    if cm:
                        hits.append(cm)
                if k < len(hits):
                    got = hits[k].groups()
        vals = []
        for i, t in enumerate(tags):
            if t in supplied:
                vals.append(supplied[t])
                resolved += 1
            elif got is not None:
                vals.append(got[i])
                resolved += 1
            else:
                vals.append("")
                if not body.startswith((";", "#")):
                    unresolved.append({"line": n, "key": parts[0].strip()[:40], "tag": t})
        new = indent + parts[0]
        for i, v in enumerate(vals):
            new += v + parts[i + 1]
        out.append(new)
    return "\n".join(out), resolved, unresolved


def firewall_backend():
    import shutil
    import subprocess
    try:
        if shutil.which("firewall-cmd") and subprocess.run(
                ["firewall-cmd", "--state"], capture_output=True, text=True, timeout=10).stdout.strip() == "running":
            return "firewalld"
        if shutil.which("ufw") and "Status: active" in subprocess.run(
                ["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout:
            return "ufw"
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "none"


def open_firewall_port(port, proto="tcp"):
    import re
    import subprocess
    spec = "%d/%s" % (port, proto)
    backend = firewall_backend()
    if backend == "firewalld":
        zone = subprocess.run(["firewall-cmd", "--get-default-zone"],
                              capture_output=True, text=True, timeout=10).stdout.strip()
        check = ["firewall-cmd", "--zone=" + zone, "--query-port=" + spec]
        target = subprocess.run(["firewall-cmd", "--zone=" + zone, "--get-target"],
                                capture_output=True, text=True, timeout=10).stdout.strip()
        if target == "ACCEPT" or subprocess.run(check, capture_output=True, text=True,
                                                timeout=10).stdout.strip() == "yes":
            return "=", "%s is already open in firewalld zone %s" % (spec, zone)
        subprocess.run(["firewall-cmd", "--zone=" + zone, "--add-port=" + spec],
                       capture_output=True, text=True, timeout=10)
        subprocess.run(["firewall-cmd", "--permanent", "--zone=" + zone, "--add-port=" + spec],
                       capture_output=True, text=True, timeout=10)
        if subprocess.run(check, capture_output=True, text=True, timeout=10).stdout.strip() == "yes":
            return "+", "opened %s in firewalld zone %s (now and after a reboot)" % (spec, zone)
        return "!", "could not open %s in firewalld zone %s" % (spec, zone)
    if backend == "ufw":
        allow = r"^%d/%s\s+ALLOW" % (port, proto)
        status = subprocess.run(["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout
        if "Default: allow (incoming)" in status or re.search(allow, status, re.M):
            return "=", "%s is already open in ufw" % spec
        subprocess.run(["ufw", "allow", spec], capture_output=True, text=True, timeout=10)
        status = subprocess.run(["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout
        if re.search(allow, status, re.M):
            return "+", "opened %s in ufw" % spec
        return "!", "could not open %s in ufw" % spec
    return "=", "no active firewall (ufw or firewalld), so %s is not blocked" % spec


def close_firewall_port(port, proto="tcp"):
    import re
    import subprocess
    spec = "%d/%s" % (port, proto)
    backend = firewall_backend()
    if backend == "firewalld":
        zone = subprocess.run(["firewall-cmd", "--get-default-zone"],
                              capture_output=True, text=True, timeout=10).stdout.strip()
        check = ["firewall-cmd", "--zone=" + zone, "--query-port=" + spec]
        was_open = subprocess.run(check, capture_output=True, text=True, timeout=10).stdout.strip() == "yes"
        subprocess.run(["firewall-cmd", "--zone=" + zone, "--remove-port=" + spec],
                       capture_output=True, text=True, timeout=10)
        subprocess.run(["firewall-cmd", "--permanent", "--zone=" + zone, "--remove-port=" + spec],
                       capture_output=True, text=True, timeout=10)
        if subprocess.run(check, capture_output=True, text=True, timeout=10).stdout.strip() == "yes":
            return "!", "could not close %s in firewalld zone %s" % (spec, zone)
        if was_open:
            return "-", "closed %s in firewalld zone %s" % (spec, zone)
        return "=", "%s was not open in firewalld zone %s" % (spec, zone)
    if backend == "ufw":
        allow = r"^%d/%s\s+ALLOW" % (port, proto)
        status = subprocess.run(["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout
        if not re.search(allow, status, re.M):
            return "=", "%s was not open in ufw" % spec
        subprocess.run(["ufw", "--force", "delete", "allow", spec], capture_output=True, text=True, timeout=10)
        status = subprocess.run(["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout
        if re.search(allow, status, re.M):
            return "!", "could not close %s in ufw" % spec
        if "Default: allow (incoming)" in status:
            return "!", "closed %s in ufw, but ufw's default allows incoming traffic, so it stays reachable" % spec
        return "-", "closed %s in ufw" % spec
    return "=", "no active firewall (ufw or firewalld), so there is no %s rule to close" % spec


def ami_credentials(conf_path, user="", secret=""):
    if user and secret:
        return user, secret
    try:
        with open(conf_path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return "", ""
    name = ""
    word = ""
    section = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith((";", "#")):
            continue
        if line.startswith("[") and "]" in line:
            if name and word and section.lower() != "general":
                return name, word
            section = line[1:line.index("]")].strip()
            name = section
            word = ""
            continue
        if "=" in line:
            k, _, v = line.partition("=")
            if k.strip().lower() == "secret":
                word = v.strip()
    if name and word and section.lower() != "general":
        return name, word
    return "", ""


def system_profile(root="/"):
    import os
    import subprocess

    def path(rel):
        return os.path.join(root, rel)

    def read(rel):
        try:
            with open(path(rel), encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return ""

    def active(unit):
        try:
            return subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True,
                                  timeout=5).stdout.strip() == "active"
        except (OSError, subprocess.SubprocessError):
            return False

    osr = {}
    for line in read("etc/os-release").splitlines():
        key, sep, val = line.partition("=")
        if sep:
            osr[key.strip()] = val.strip().strip('"').strip("'")
    model = read("proc/device-tree/model").replace("\0", "").strip()
    arch = ""
    try:
        arch = subprocess.run(["dpkg", "--print-architecture"], capture_output=True, text=True,
                              timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    if not arch:
        arch = os.uname().machine
    ifaces = []
    try:
        for name in sorted(os.listdir(path("sys/class/net"))):
            if os.path.isdir(path("sys/class/net/" + name + "/wireless")):
                ifaces.append(name)
    except OSError:
        pass
    wpa_sockets = False
    for rel in ("run/wpa_supplicant", "var/run/wpa_supplicant"):
        try:
            if os.listdir(path(rel)):
                wpa_sockets = True
        except OSError:
            pass
    if active("NetworkManager.service"):
        manager = "NetworkManager"
    elif wpa_sockets:
        manager = "wpa_supplicant"
    elif active("systemd-networkd.service"):
        manager = "systemd-networkd"
    else:
        manager = "unknown"
    up = [name for name in ifaces if read("sys/class/net/" + name + "/operstate").strip() == "up"]
    if up:
        wifi_iface = up[0]
    else:
        wifi_iface = "wlan0" if "wlan0" in ifaces else (ifaces[0] if ifaces else "")
    return {
        "board": "pi" if "raspberry pi" in model.lower() else "other",
        "model": model,
        "os_id": osr.get("ID", ""),
        "os_name": osr.get("PRETTY_NAME", ""),
        "codename": osr.get("VERSION_CODENAME", ""),
        "version_id": osr.get("VERSION_ID", ""),
        "arch": arch,
        "wifi_manager": manager,
        "wifi_iface": wifi_iface,
        "wifi_ifaces": ifaces,
    }


def allmon3_sync(text, add=(), remove=(), own=""):
    import re
    hdr = re.compile(r"^\s*\[([^\]]+)\]")
    kvre = re.compile(r"^\s*([^;=\s][^=]*?)\s*=>?\s*(.*)$")
    lines = text.splitlines()
    secs = []
    for i, line in enumerate(lines):
        m = hdr.match(line)
        if m:
            if secs:
                secs[-1]["end"] = i
            secs.append({"name": m.group(1).strip(), "start": i, "end": len(lines)})
    names = {s["name"] for s in secs}
    notes = []
    public = [s for s in secs if s["name"].isdigit() and not 1000 <= int(s["name"]) <= 1999]
    public.sort(key=lambda s: s["name"] != own)
    drop = set()
    for s in secs:
        if s["name"] in remove:
            drop.update(range(s["start"], s["end"]))
            notes.append("allmon3.ini: [%s] removed" % s["name"])
    out = [line for i, line in enumerate(lines) if i not in drop]
    adds = sorted((n for n in add if n not in names and n not in remove), key=int)
    if adds and not public:
        notes.append("allmon3.ini has no public node section to copy host/user/pass from; add "
                     + ", ".join(adds) + " to Allmon3 by hand")
        return "\n".join(out) + "\n", notes
    for n in adds:
        src = public[0]
        body = []
        for i in range(src["start"] + 1, src["end"]):
            s = lines[i].strip()
            m = None if not s or s.startswith(";") or s.startswith("[") else kvre.match(lines[i])
            if m and m.group(1).strip().lower() in ("host", "port", "user", "pass"):
                body.append(lines[i].rstrip())
        while out and not out[-1].strip():
            out.pop()
        out += ["", "[%s]" % n] + body
        notes.append("allmon3.ini: [%s] added (host/user/pass copied from [%s])" % (n, src["name"]))
    return "\n".join(out) + "\n", notes


def suitelog_redact(text, salt):
    import hashlib
    import ipaddress
    import re

    def tag(kind, value):
        return "%s:%s" % (kind, hashlib.sha256((salt + value.lower()).encode("utf-8")).hexdigest()[:4])

    def hide(m):
        return m.group(1) + "[hidden]"

    def ip4(m):
        if m.string[max(0, m.start() - 5):m.start()] == '"v":"':
            return m.group(0)
        try:
            a = ipaddress.IPv4Address(m.group(0))
        except ValueError:
            return m.group(0)
        if a.is_loopback or a.is_unspecified:
            return m.group(0)
        return tag("ip", m.group(0))

    def ip6(m):
        try:
            a = ipaddress.IPv6Address(m.group(0))
        except ValueError:
            return m.group(0)
        if a.is_loopback or a.is_unspecified:
            return m.group(0)
        return tag("ip", m.group(0))

    text = re.sub(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+", "Bearer [hidden]", text)
    text = re.sub(r"(?i)(\b(?:pass(?:word|wd|phrase)?|psk|secret|token|api[_-]?key|auth(?:orization)?|cookie|credential)s?[\"']?\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;&\"']+)", hide, text)
    text = re.sub(r"(?i)(\bssid\b\s*[:=]?\s*)(?:\"[^\"]*\"|'[^']*')", lambda m: m.group(1) + tag("ssid", m.group(0)), text)
    text = re.sub(r"\b[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\b", lambda m: tag("mac", m.group(0)), text)
    text = re.sub(r"(?<![\w:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:.])", ip6, text)
    text = re.sub(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])", ip4, text)
    return text


def suitelog_append(path, row, salt=None, seg_max=10000000):
    import fcntl
    import json
    import os
    import time
    if "t" not in row:
        row = dict(row, t=int(time.time() * 1000))
    line = json.dumps(row, separators=(",", ":"))
    if salt:
        line = suitelog_redact(line, salt)
    data = (line + "\n").encode("utf-8")
    os.makedirs(os.path.dirname(path) or ".", mode=0o755, exist_ok=True)
    lock = os.open(path + ".lock", os.O_RDWR | os.O_CREAT, 0o644)
    try:
        locked = False
        for _ in range(50):
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
                break
            except BlockingIOError:
                time.sleep(0.01)
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, data)
            size = os.fstat(fd).st_size
        finally:
            os.close(fd)
        if not locked or size < seg_max:
            return False
        try:
            if os.stat(path).st_size >= seg_max:
                os.replace(path, path + ".1")
                return True
        except FileNotFoundError:
            pass
        return False
    finally:
        os.close(lock)


def suitelog_rows(path, kinds=None):
    import json
    for name in (path + ".1", path):
        try:
            fh = open(name, "r", encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for ln in fh:
                try:
                    row = json.loads(ln)
                except ValueError:
                    continue
                if isinstance(row, dict) and (kinds is None or row.get("kind") in kinds):
                    yield row


def suitelog_flag(path):
    try:
        with open(path, "r", encoding="ascii", errors="replace") as fh:
            return fh.read(64).strip() or "x"
    except OSError:
        return None


def rpt_scan(text):
    import re
    hdr = re.compile(r"^\s*\[([^\]]+)\]\s*(\([^)]*\))?")
    rxline = re.compile(r"^\s*rxchannel\s*=>?\s*([^;\s]+)", re.I)
    usrp = re.compile(r"USRP/[^:\s]+:(\d+):(\d+)", re.I)
    lines = text.split("\n")
    secs = []
    for i, line in enumerate(lines):
        m = hdr.match(line)
        if m:
            if secs:
                secs[-1]["end"] = i
            secs.append({"name": m.group(1).strip(), "start": i, "end": len(lines),
                         "template": (m.group(2) or "").replace(" ", "")})
    used = set()
    ports = set()
    notes = {}
    rx = {}
    nodes_sec = None
    for s in secs:
        name = s["name"]
        if name.isdigit():
            used.add(name)
        elif name.lower().startswith("functions") and name[9:].isdigit():
            used.add(name[9:])
        if name.lower() == "nodes":
            nodes_sec = s
            for i in range(s["start"] + 1, s["end"]):
                body = lines[i].split(";", 1)[0]
                key = body.split("=", 1)[0].strip()
                if "=" in body and key.isdigit():
                    used.add(key)
        for i in range(s["start"] + 1, s["end"]):
            m = rxline.match(lines[i])
            if m:
                rx[name] = m.group(1)
                u = usrp.match(m.group(1))
                if u:
                    ports.update((int(u.group(1)), int(u.group(2))))
        notes[name] = lines[s["start"] - 1].strip() if s["start"] > 0 else ""
    return {"lines": lines, "secs": secs, "used": used, "ports": ports, "notes": notes, "rx": rx,
            "nodes": nodes_sec}


def rpt_next_free(used, start, stop, reserved=()):
    for n in range(int(start), int(stop) + 1):
        s = str(n)
        if s not in used and s not in reserved:
            return s
    return ""


def rpt_remove_private(text, node, marker):
    scan = rpt_scan(text)
    sec = next((s for s in scan["secs"] if s["name"] == node), None)
    if sec is None or scan["notes"].get(node) != marker:
        return text, False
    lines = scan["lines"]
    stop = sec["end"]
    if stop - 1 > sec["start"] and lines[stop - 1].strip().startswith(";"):
        stop -= 1
    while stop - 1 > sec["start"] and not lines[stop - 1].strip():
        stop -= 1
    drop = set(range(sec["start"] - 1, stop))
    ns = scan["nodes"]
    if ns is not None:
        for i in range(ns["start"] + 1, ns["end"]):
            body = lines[i].split(";", 1)[0]
            if "=" in body and body.split("=", 1)[0].strip() == node:
                drop.add(i)
    out = []
    after_drop = False
    for i, line in enumerate(lines):
        if i in drop:
            after_drop = True
            continue
        if not line.strip() and after_drop and out and not out[-1].strip():
            continue
        if line.strip():
            after_drop = False
        out.append(line)
    return "\n".join(out), True


def svc_table():
    return (("asterisk", "Asterisk", ("asterisk",)),
            ("ab", "Analog Bridge", ("analog_bridge", "Analog_Bridge")),
            ("mmdvm", "MMDVM Bridge", ("mmdvm_bridge",)),
            ("stfu", "STFU", ("stfu",)),
            ("m17", "USRP2M17", ("usrp2m17",)))


def svc_uptime_text(sec):
    sec = int(max(0, sec))
    if sec < 60:
        return "Running"
    if sec < 3600:
        return f"Running {sec // 60} min"
    if sec < 86400:
        return f"Running {sec // 3600} h {sec % 3600 // 60} min"
    return f"Running {sec // 86400} d {sec % 86400 // 3600} h"


def svc_unit_info(units, run):
    out = {}
    text = run(["show", "-p", "Id,LoadState,ActiveState,SubState,Result,ExecMainStatus,NRestarts,ActiveEnterTimestampMonotonic",
                *units]) or ""
    for block in text.split("\n\n"):
        kv = dict(ln.split("=", 1) for ln in block.splitlines() if "=" in ln)
        if kv.get("Id"):
            out[kv["Id"]] = kv
    return out


def svc_classify(kv, now_mono):
    if not kv:
        return "warn", "Could not read the service state", True
    if kv.get("LoadState") == "not-found":
        return "off", "Not installed", False
    active, sub = kv.get("ActiveState", ""), kv.get("SubState", "")
    try:
        restarts = int(kv.get("NRestarts") or 0)
    except ValueError:
        restarts = 0
    if active == "active":
        try:
            began = int(kv.get("ActiveEnterTimestampMonotonic") or 0) / 1e6
        except ValueError:
            began = 0.0
        up = now_mono - began if began > 0 else None
        if restarts >= 3 and up is not None and up < 600.0:
            return "warn", f"Restarting often: {restarts} restarts", True
        return "on", svc_uptime_text(up) if up is not None else "Running", True
    if active == "activating":
        if sub == "auto-restart":
            return "warn", "Restarting after a stop" + (f" ({restarts} restarts)" if restarts else ""), True
        return "warn", "Starting...", True
    if active == "reloading":
        return "warn", "Reloading...", True
    if active == "deactivating":
        return "warn", "Stopping...", True
    if active == "failed":
        code = kv.get("ExecMainStatus", "")
        nice = {"exit-code": "exited with an error", "signal": "killed by a signal", "core-dump": "crashed",
                "timeout": "timed out", "start-limit-hit": "restarted too often", "watchdog": "watchdog timeout",
                "oom-kill": "out of memory"}
        why = f"exit code {code}" if code not in ("", "0") else nice.get(kv.get("Result") or "", "")
        return "fail", "Failed" + (f": {why}" if why else ""), True
    if active == "inactive":
        return "fail", "Stopped", True
    return "warn", f"State: {active or 'unknown'}", True


def svc_rows(run, now_mono, stfu_probe=None):
    table = svc_table()
    info = svc_unit_info([u + ".service" for _k, _l, units in table for u in units], run)
    rows = []
    for key, label, units in table:
        unit = next((u for u in units if (info.get(u + ".service") or {}).get("LoadState") not in (None, "not-found")), units[0])
        light, detail, installed = svc_classify(info.get(unit + ".service"), now_mono)
        restartable = installed and light != "off"
        if key == "stfu" and not installed and stfu_probe is not None:
            by_hand = stfu_probe()
            if by_hand is not None:
                light, detail = ("on", "Running, started by hand (no service)") if by_hand else ("fail", "Not running (no service)")
        rows.append({"key": key, "label": label, "unit": unit + ".service", "light": light, "detail": detail,
                     "installed": installed, "restartable": restartable})
    return rows


def reg_parse(out, node):
    import re
    if not out.strip() or not node:
        return "unknown"
    bad = ("unregist", "rejected", "failed", "timeout", "timed out", "authentication")
    cols_re = re.compile(r"^\s*(\S+)\s+(\S+)\s+(\S+)\s+(\d+)\s+(.+?)\s*$")
    pat = re.compile(r"(?<!\d)" + re.escape(node) + r"(?!\d)")
    state = "unregistered"
    for line in out.splitlines():
        cols = cols_re.match(line)
        if cols and cols.group(2) == node:
            text = cols.group(5).lower()
        elif pat.search(line):
            text = " ".join(t for t in line.lower().split() if "." not in t)
        else:
            continue
        if any(w in text for w in bad):
            return "unregistered"
        state = "registered" if re.search(r"\bregistered\b", text) else "unknown"
    return state


def reg_nodes(out):
    import re
    bad = ("unregist", "rejected", "failed", "timeout", "timed out", "authentication")
    cols_re = re.compile(r"^\s*(\S+)\s+(\S+)\s+(\S+)\s+(\d+)\s+(.+?)\s*$")
    nodes = {}
    for line in (out or "").splitlines():
        cols = cols_re.match(line)
        if cols and re.fullmatch(r"\d{4,6}", cols.group(2)):
            node, text = cols.group(2), cols.group(5).lower()
        else:
            toks = line.split()
            node = next((t for t in toks if re.fullmatch(r"\d{4,6}", t)), "")
            if not node:
                continue
            text = " ".join(t for t in line.lower().split() if "." not in t)
        if any(w in text for w in bad):
            state = "unregistered"
        elif re.search(r"\bregistered\b", text):
            state = "registered"
        else:
            state = "unknown"
        if nodes.get(node) != "unregistered":
            nodes[node] = state
    return nodes


def reg_verdict(nodes, main=""):
    nodes = dict(nodes or {})
    main = str(main or "").strip()
    if main and main not in nodes:
        return "unregistered"
    if "unregistered" in nodes.values():
        return "unregistered"
    if not nodes:
        return "unknown"
    if all(v == "registered" for v in nodes.values()):
        return "registered"
    return "unknown"


def svc_reg_state(node, asterisk_on, parsed):
    node = str(node or "").strip()
    if not node.isdigit():
        return "none", "No node number found"
    if 1000 <= int(node) <= 1999:
        return "private", "Private node: it never registers with AllStarLink"
    if not asterisk_on:
        return "unknown", "Asterisk is not running"
    if parsed is None:
        return "unknown", "Asterisk did not answer"
    if parsed == "registered":
        return "registered", "Registered"
    if parsed == "unregistered":
        return "unregistered", "Not registered"
    return "unknown", "Not known yet"


def sess_policy(tier):
    if tier == "standard":
        return {"idle": 12 * 3600, "absolute": 0, "renew": 3600, "max": 50}
    if tier == "strict":
        return {"idle": 2 * 3600, "absolute": 12 * 3600, "renew": 3600, "max": 50}
    raise ValueError("unknown session tier: %s" % (tier,))


def sess_digest(token):
    import hashlib
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def sess_stamp(password_hash):
    import hashlib
    return hashlib.sha256((password_hash or "").encode("utf-8")).hexdigest()[:32]


def sess_dead(rec, now):
    return rec["idle"] <= now or bool(rec["abs"] and rec["abs"] <= now)


def sess_new(store, policy, now, stamp="", ip=""):
    import secrets
    for key in [k for k, r in store.items() if sess_dead(r, now)]:
        del store[key]
    while len(store) >= policy["max"]:
        del store[min(store, key=lambda k: store[k]["born"])]
    token = secrets.token_hex(32)
    idle = now + policy["idle"]
    hard = now + policy["absolute"] if policy["absolute"] else 0
    store[sess_digest(token)] = {"idle": min(idle, hard) if hard else idle, "abs": hard, "born": now,
                                 "renew": now, "stamp": stamp, "ip": ip}
    return token, int(min(idle, hard) - now if hard else idle - now)


def sess_check(store, token, policy, now, stamp=None, touch=True, ip=None):
    if not token:
        return False, False, 0
    key = sess_digest(token)
    rec = store.get(key)
    if rec is None:
        return False, False, 0
    if (sess_dead(rec, now) or (stamp is not None and rec["stamp"] != stamp)
            or (ip is not None and rec["ip"] and rec["ip"] != ip)):
        del store[key]
        return False, False, 0
    if touch:
        rec["idle"] = now + policy["idle"]
        if rec["abs"]:
            rec["idle"] = min(rec["idle"], rec["abs"])
    renew = bool(touch and now - rec["renew"] >= policy["renew"])
    if renew:
        rec["renew"] = now
    return True, renew, int(rec["idle"] - now)


def sess_drop(store, token):
    return store.pop(sess_digest(token), None) is not None if token else False


def sess_drop_all(store):
    count = len(store)
    store.clear()
    return count


def sess_dump(store, boot):
    return {"v": 1, "boot": boot, "sessions": {k: dict(r) for k, r in store.items()}}


def sess_load(store, data, boot, now):
    if (not isinstance(data, dict) or data.get("v") != 1 or data.get("boot") != boot
            or not isinstance(data.get("sessions"), dict)):
        return 0
    loaded = 0
    for key, rec in data["sessions"].items():
        if not isinstance(key, str) or len(key) != 64 or not isinstance(rec, dict):
            continue
        if not all(isinstance(rec.get(f), (int, float)) and not isinstance(rec.get(f), bool)
                   for f in ("idle", "abs", "born", "renew")):
            continue
        if not isinstance(rec.get("stamp"), str) or not isinstance(rec.get("ip"), str):
            continue
        clean = {f: rec[f] for f in ("idle", "abs", "born", "renew", "stamp", "ip")}
        if sess_dead(clean, now):
            continue
        store[key] = clean
        loaded += 1
    return loaded


def sess_tokens_from(cookie_header, name):
    found = {"__Host-" + name: [], name: []}
    for part in (cookie_header or "").split(";"):
        key, _, value = part.strip().partition("=")
        if key in found and value and value not in found[key]:
            found[key].append(value)
    out = []
    for value in found["__Host-" + name] + found[name]:
        if value not in out:
            out.append(value)
    return out[:4]


def sess_cookies_set(name, token, max_age, secure, twin=False):
    out = [sess_cookie(name, token, max_age, secure)]
    if secure and twin:
        out.append(sess_cookie(name, token, max_age, False))
    return out


def sess_refused_note(state, ip, count, now, every=300):
    if not count or now - state.get(ip, 0) < every:
        return False
    if len(state) >= 200:
        state.clear()
    state[ip] = now
    return True


def sess_cookie_name(name, secure):
    return ("__Host-" if secure else "") + name


def sess_cookie(name, token, max_age, secure):
    parts = [sess_cookie_name(name, secure) + "=" + token, "Path=/", "HttpOnly", "SameSite=Strict",
             "Max-Age=%d" % max(0, int(max_age))]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


def sess_cookie_clear(name, secure):
    return sess_cookie(name, "", 0, secure)


def sess_token_from(cookie_header, name):
    wanted = (name, "__Host-" + name)
    for part in (cookie_header or "").split(";"):
        key, _, value = part.strip().partition("=")
        if key in wanted and value:
            return value
    return None


def lock_wait(state, ip, now, wan=False):
    recent = state.setdefault("wan", [])
    while recent and now - recent[0] > 600:
        recent.pop(0)
    rec = state.setdefault("ip", {}).get(ip)
    wait = max(0.0, rec["until"] - now) if rec else 0.0
    if wan and len(recent) >= 20:
        wait = max(wait, recent[0] + 600 - now)
    return wait


def lock_fail(state, ip, now, wan=False):
    table = state.setdefault("ip", {})
    recent = state.setdefault("wan", [])
    for key in [k for k, r in table.items() if now - r["last"] > 3600 and r["until"] <= now]:
        del table[key]
    while len(table) >= 1000 and ip not in table:
        del table[min(table, key=lambda k: table[k]["last"])]
    if wan:
        recent.append(now)
        del recent[:-20]
    rec = table.setdefault(ip, {"n": 0, "until": 0.0, "last": now})
    rec["n"] += 1
    rec["last"] = now
    if rec["n"] >= 5:
        rec["until"] = now + min(5 * 2 ** min(rec["n"] - 5, 10), 300)
    return max(0.0, rec["until"] - now)


def lock_ok(state, ip):
    state.setdefault("ip", {}).pop(ip, None)


def auth_shared_mutate(mutator, warn=None):
    import fcntl
    import json
    import os
    folder = str(globals().get("_SHARED_AUTH_DIR", "/run/asl_dvs"))
    kept = auth_shared_mutate.__dict__

    def clean(data):
        if not isinstance(data, dict):
            data = {}
        for key in ("sessions", "failures", "locked"):
            if not isinstance(data.get(key), dict):
                data[key] = {}
        if "meta" in data and not isinstance(data["meta"], dict):
            del data["meta"]
        lock = data.get("lock")
        if lock is not None and not (isinstance(lock, dict) and isinstance(lock.get("ip", {}), dict)
                                     and isinstance(lock.get("wan", []), list)
                                     and all(isinstance(r, dict) for r in lock.get("ip", {}).values())):
            del data["lock"]
        return data

    problem = None
    for _attempt in (0, 1):
        try:
            os.makedirs(folder, mode=0o700, exist_ok=True)
            try:
                os.chmod(folder, 0o700)
            except OSError:
                pass
            fd = os.open(os.path.join(folder, "auth_session.json"), os.O_RDWR | os.O_CREAT, 0o600)
        except OSError as exc:
            problem = exc
            continue
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            chunks = []
            while True:
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                chunks.append(chunk)
            raw = b"".join(chunks)
            try:
                data = json.loads(raw) if raw.strip() else {}
            except ValueError:
                data = {}
                if warn:
                    warn("auth_shared_mutate: auth_session.json was damaged; it starts again empty")
            data = clean(data)
            mutator(data)
            out = memoryview(json.dumps(data).encode())
            os.lseek(fd, 0, os.SEEK_SET)
            os.ftruncate(fd, 0)
            while out:
                out = out[os.write(fd, out):]
            os.fsync(fd)
            if kept.pop("memory", None) is not None and warn:
                warn("auth_shared_mutate: the shared session file works again")
            return data
        except OSError as exc:
            problem = exc
        finally:
            os.close(fd)
    if "memory" not in kept:
        kept["memory"] = {"sessions": {}, "failures": {}, "locked": {}}
        if warn:
            warn("auth_shared_mutate: %s; sessions are kept in memory for this tool only" % problem)
    data = clean(kept["memory"])
    mutator(data)
    return data


def auth_sess_load(d):
    def num(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    meta = d.get("meta") if isinstance(d.get("meta"), dict) else {}
    d["meta"] = meta
    store = {}
    for key, rec in meta.items():
        idle = d["sessions"].get(key)
        if (isinstance(rec, dict) and num(idle) and all(num(rec.get(f)) for f in ("abs", "born", "renew"))
                and isinstance(rec.get("stamp"), str)):
            store[key] = {"idle": float(idle), "abs": rec["abs"], "born": rec["born"], "renew": rec["renew"],
                          "stamp": rec["stamp"], "ip": ""}
    return store


def auth_sess_save(d, store, now):
    def num(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    old_meta = d.get("meta") or {}
    legacy = {k: v for k, v in d["sessions"].items() if k not in old_meta and num(v) and v > now}
    d["sessions"] = legacy
    d["meta"] = {}
    for key, rec in store.items():
        d["sessions"][key] = rec["idle"]
        d["meta"][key] = {"abs": rec["abs"], "born": rec["born"], "renew": rec["renew"], "stamp": rec["stamp"]}


def auth_issue(policy, stamp, warn=None):
    import time
    box = {}
    def mut(d):
        now = time.time()
        store = auth_sess_load(d)
        for key in [k for k, r in store.items() if sess_dead(r, now)]:
            del store[key]
        while len(store) >= policy["max"]:
            del store[min(store, key=lambda k: store[k]["idle"])]
        box["result"] = sess_new(store, policy, now, stamp)
        auth_sess_save(d, store, now)
    auth_shared_mutate(mut, warn)
    return box["result"]


def auth_check(token, policy, stamp, touch=True, warn=None):
    import time
    if not token:
        return False, 0
    box = {"ok": False, "renew": False, "age": 0}
    def mut(d):
        now = time.time()
        store = auth_sess_load(d)
        ok, renew, age = sess_check(store, token, policy, now, stamp, touch)
        legacy = d["sessions"].get(token)
        if (not ok and token not in d["meta"] and isinstance(legacy, (int, float))
                and not isinstance(legacy, bool) and legacy > now):
            d["sessions"].pop(token, None)
            store[sess_digest(token)] = {"idle": now + policy["idle"], "abs": 0, "born": now, "renew": now,
                                         "stamp": stamp, "ip": ""}
            ok, renew, age = True, True, int(policy["idle"])
        box.update(ok=ok, renew=renew, age=age)
        auth_sess_save(d, store, now)
    auth_shared_mutate(mut, warn)
    return box["ok"], (box["age"] if box["ok"] and box["renew"] else 0)


def auth_drop(digests, warn=None):
    import time
    def mut(d):
        now = time.time()
        store = auth_sess_load(d)
        for key in digests:
            store.pop(key, None)
        auth_sess_save(d, store, now)
    auth_shared_mutate(mut, warn)


def auth_revoke_all(warn=None):
    box = {"n": 0}
    def mut(d):
        box["n"] = len(d["sessions"])
        d["sessions"] = {}
        d["meta"] = {}
    auth_shared_mutate(mut, warn)
    return box["n"]


def auth_lock_wait(ip, wan=False, warn=None):
    import time
    box = {"wait": 0.0}
    def mut(d):
        now = time.time()
        d.setdefault("lock", {})
        wait = lock_wait(d["lock"], ip, now, wan)
        legacy = d["locked"].get(ip)
        if isinstance(legacy, (int, float)) and not isinstance(legacy, bool) and legacy > now:
            wait = max(wait, legacy - now)
        box["wait"] = wait
    auth_shared_mutate(mut, warn)
    return box["wait"]


def auth_lock_fail(ip, wan=False, warn=None):
    import time
    box = {"wait": 0.0, "wan": 0}
    def mut(d):
        now = time.time()
        d.setdefault("lock", {})
        wait = lock_fail(d["lock"], ip, now, wan)
        if wait > 0:
            d["locked"][ip] = now + wait
        box["wait"] = wait
        box["wan"] = len(d["lock"].get("wan", ()))
    auth_shared_mutate(mut, warn)
    return box["wait"], box["wan"]


def auth_lock_ok(ip, warn=None):
    def mut(d):
        d.setdefault("lock", {})
        lock_ok(d["lock"], ip)
        d["failures"].pop(ip, None)
        d["locked"].pop(ip, None)
    auth_shared_mutate(mut, warn)


def login_ui_html(input_id, nonce=""):
    import json
    attr = ' nonce="%s"' % nonce if nonce else ""
    css = (
        ".pw-wrap{position:relative;display:block}"
        ".pw-wrap>input{box-sizing:border-box;width:100%;padding-right:2.7rem}"
        ".pw-wrap>.pw-eye{position:absolute!important;top:50%!important;right:.3rem!important;transform:translateY(-50%)!important;"
        "width:2.1rem!important;height:2.1rem!important;min-width:0!important;min-height:0!important;margin:0!important;padding:0!important;"
        "border:0!important;border-radius:4px!important;background:transparent!important;color:inherit!important;opacity:.7;"
        "cursor:pointer;box-shadow:none!important;filter:none!important;text-shadow:none!important;text-transform:none!important;"
        "letter-spacing:0!important;font-size:1rem!important;line-height:1!important;display:flex!important;align-items:center!important;"
        "justify-content:center!important}"
        ".pw-wrap>.pw-eye:hover,.pw-wrap>.pw-eye:focus-visible{opacity:1;background:rgba(127,127,127,.2)!important;box-shadow:none!important;filter:none!important}"
        ".pw-wrap>.pw-eye:active{transform:translateY(-50%)!important}"
        ".pw-eye svg{width:1.25rem;height:1.25rem;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;"
        "stroke-linejoin:round;pointer-events:none}"
        ".pw-eye .pw-off{display:none}"
        '.pw-eye[aria-pressed="true"] .pw-on{display:none}'
        '.pw-eye[aria-pressed="true"] .pw-off{display:block}'
    )
    skin = (
        ".lg-screen{position:fixed;inset:0;z-index:9999;display:flex;flex-direction:column;align-items:center;justify-content:center;"
        "gap:14px;box-sizing:border-box;padding:24px 16px 56px;background:#070b13;color:#e6edf6;"
        "font-family:'Readex Pro',Arial,Helvetica,sans-serif}"
        ".lg-screen.hidden,.lg-screen[hidden]{display:none}"
        ".lg-card{box-sizing:border-box;width:100%;max-width:320px;margin:0;padding:25.6px 22.4px 19.2px;background:#121a29;"
        "border:1px solid #2c3d5a;border-radius:10px;box-shadow:0 12px 40px rgba(0,0,0,.5);display:flex;flex-direction:column;"
        "gap:12px;text-align:center}"
        ".lg-form{margin:0;padding:0;display:flex;flex-direction:column;gap:12px}"
        ".lg-title{margin:0 0 4px;padding:0;font-family:inherit;font-size:18.4px;font-weight:700;line-height:1.2;"
        "letter-spacing:.02em;color:#ffd040;text-shadow:none}"
        "input.lg-in{box-sizing:border-box;width:100%;min-height:0;height:auto;margin:0;padding:9.6px 11.2px;font-family:inherit;"
        "font-size:15.2px;line-height:1.2;background:#0a1020;color:#fff;border:1px solid #2c3d5a;border-radius:6px;outline:none}"
        "input.lg-in:focus,input.lg-in:focus-visible{border-color:#ffd040;outline:none}"
        "button.lg-btn{box-sizing:border-box;width:100%;min-height:0;margin:0;padding:10.4px;font-family:inherit;font-size:14.4px;"
        "font-weight:700;line-height:1.2;letter-spacing:0;text-transform:none;background:#ffd040;color:#1a1300;border:0;"
        "border-radius:6px;cursor:pointer;box-shadow:none;text-shadow:none;filter:none;transition:none}"
        "button.lg-btn:hover:not(:disabled){background:#ffd040;color:#1a1300;filter:brightness(1.08);box-shadow:none}"
        "button.lg-btn:disabled{opacity:.5;cursor:default}"
        ".lg-msg{min-height:17.6px;margin:0;font-size:12.8px;line-height:1.3;color:#ff5d73;text-align:center}"
        ".lg-note{margin:0;max-width:300px;font-size:12.5px;color:#ff5d73}.lg-note:empty{display:none}"
        "button.lg-link{width:auto;min-height:0;margin:0 auto;padding:3.2px 8px;background:none;border:0;box-shadow:none;"
        "color:#8aa0bf;font-family:inherit;font-size:12.8px;text-decoration:underline;text-transform:none;letter-spacing:0;cursor:pointer}"
        ".lg-license{position:absolute;left:0;right:0;bottom:14px;text-align:center;font-size:11.5px;letter-spacing:.04em;color:#7d8aa0}"
        ".lg-license a{color:#6cb6ff}"
    )
    js = (
        "(function(){var ID=" + json.dumps(input_id).replace("</", "<\\/") + ";"
        "function go(){var input=document.getElementById(ID);if(!input||input.getAttribute('data-pw-eye'))return;"
        "input.setAttribute('data-pw-eye','1');"
        "var wrap=document.createElement('span');wrap.className='pw-wrap';"
        "input.parentNode.insertBefore(wrap,input);wrap.appendChild(input);"
        "var b=document.createElement('button');b.type='button';b.className='pw-eye';"
        "b.innerHTML='<svg class=\"pw-on\" viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z\"/>"
        "<circle cx=\"12\" cy=\"12\" r=\"3\"/></svg><svg class=\"pw-off\" viewBox=\"0 0 24 24\" aria-hidden=\"true\">"
        "<path d=\"M17.9 17.9A10.9 10.9 0 0 1 12 19C5 19 1 12 1 12a18.5 18.5 0 0 1 5.1-5.9M9.9 5.1A10.9 10.9 0 0 1 12 5c7 0 11 7 11 7"
        "a18.5 18.5 0 0 1-2.2 3.2M14.1 14.1a3 3 0 1 1-4.2-4.2\"/><path d=\"M1 1l22 22\"/></svg>';"
        "function show(on){input.type=on?'text':'password';b.setAttribute('aria-pressed',on?'true':'false');"
        "var t=on?'Hide password':'Show password';b.setAttribute('aria-label',t);b.title=t;}"
        "show(false);"
        "b.addEventListener('mousedown',function(e){e.preventDefault();});"
        "b.addEventListener('click',function(){show(input.type==='password');input.focus();});"
        "if(input.form)input.form.addEventListener('submit',function(){show(false);});"
        "document.addEventListener('visibilitychange',function(){if(document.hidden)show(false);});"
        "window.addEventListener('pagehide',function(){show(false);});"
        "wrap.appendChild(b);}"
        "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',go);else go();})();"
    )
    return "<style%s>%s</style><script%s>%s</script>" % (attr, skin + css, attr, js)


def login_ui_inject(html, input_id, nonce=""):
    head, sep, tail = html.rpartition("</body>")
    if not sep:
        return html
    return head + login_ui_html(input_id, nonce) + sep + tail


def tls_refusal_text(exc):
    reason = str(getattr(exc, "reason", "") or "").upper()
    if any(w in reason for w in ("CERTIFICATE_UNKNOWN", "UNKNOWN_CA", "BAD_CERTIFICATE")):
        return ("did not know this page's certificate at first. This is normal each time a browser or the desktop app "
                "starts: the node made the certificate itself")
    if reason == "HTTP_REQUEST":
        return "asked with http, and this page answers only https"
    return ""


def login_focus_inject(html, input_id, nonce=""):
    import json
    attr = ' nonce="%s"' % nonce if nonce else ""
    js = (
        "(function(){var ID=" + json.dumps(input_id).replace("</", "<\\/") + ";"
        "function go(){var input=document.getElementById(ID);if(!input||input.getAttribute('data-lg-focus'))return;"
        "input.setAttribute('data-lg-focus','1');var shown=false;"
        "function check(){var vis=input.getClientRects().length>0&&!input.disabled;"
        "if(vis&&!shown&&document.activeElement!==input){try{input.focus({preventScroll:true});}catch(e){input.focus();}}"
        "shown=vis;}"
        "var o=new MutationObserver(check);"
        "for(var el=input;el&&el.nodeType===1;el=el.parentElement)"
        "o.observe(el,{attributes:true,attributeFilter:['hidden','class','style']});"
        "window.addEventListener('pageshow',function(){shown=false;check();});check();}"
        "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',go);else go();})();"
    )
    head, sep, tail = html.rpartition("</body>")
    if not sep:
        return html
    return head + "<script%s>%s</script>" % (attr, js) + sep + tail


def tls_lan_ips():
    import re
    import socket
    import subprocess
    ips = set()
    try:
        r = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=3)
        ips.update(x for x in r.stdout.split() if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", x))
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    ips.add("127.0.0.1")
    return sorted(ips)


def tls_ensure_cert(tls_dir, fallback_name, log=None):
    import os
    import re
    import shutil
    import socket
    import subprocess
    say = log or (lambda msg, level="info": None)
    cert, key = os.path.join(tls_dir, "cert.pem"), os.path.join(tls_dir, "key.pem")
    if os.path.exists(cert) and os.path.exists(key):
        return True
    openssl = shutil.which("openssl")
    if not openssl:
        say("openssl not found: can't create the HTTPS certificate", "err")
        return False
    host = socket.gethostname().split(".")[0]
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9-]{0,62}$", host):
        host = fallback_name
    try:
        os.makedirs(tls_dir, mode=0o700, exist_ok=True)
        os.chmod(tls_dir, 0o700)
    except OSError as exc:
        say("Can't create %s: %s" % (tls_dir, exc), "err")
        return False
    san = ",".join(["DNS:%s" % host, "DNS:%s.local" % host] + ["IP:%s" % ip for ip in tls_lan_ips()])
    key_tmp, cert_tmp = key + ".tmp", cert + ".tmp"
    cmd = [openssl, "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
           "-keyout", key_tmp, "-out", cert_tmp, "-days", "3650", "-subj", "/CN=%s" % host,
           "-addext", "subjectAltName=%s" % san]
    old_umask = os.umask(0o077)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (subprocess.SubprocessError, OSError) as exc:
        say("openssl failed: %s" % exc, "err")
        return False
    finally:
        os.umask(old_umask)
    if r.returncode != 0 or not (os.path.exists(key_tmp) and os.path.exists(cert_tmp)):
        say("openssl failed: %s" % r.stderr.strip()[:300], "err")
        for p in (key_tmp, cert_tmp):
            try:
                os.remove(p)
            except OSError:
                pass
        return False
    os.chmod(key_tmp, 0o600)
    os.chmod(cert_tmp, 0o644)
    os.replace(key_tmp, key)
    os.replace(cert_tmp, cert)
    say("Created a self-signed HTTPS certificate for %s (%s)" % (host, san), "ok")
    return True


def tls_node_dir(node_dir, sources, fallback_name, log=None):
    import fcntl
    import os
    import ssl
    say = log or (lambda msg, level="info": None)
    cert, key = os.path.join(node_dir, "cert.pem"), os.path.join(node_dir, "key.pem")
    try:
        os.makedirs(os.path.dirname(node_dir), mode=0o700, exist_ok=True)
        lock = os.open(node_dir + ".lock", os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except OSError as exc:
        say("Can't prepare the node certificate in %s: %s" % (node_dir, exc), "err")
        return None
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if os.path.exists(cert) and os.path.exists(key):
            return node_dir
        os.makedirs(node_dir, mode=0o700, exist_ok=True)
        os.chmod(node_dir, 0o700)
        for src in sources:
            s_cert, s_key = os.path.join(src, "cert.pem"), os.path.join(src, "key.pem")
            if not (os.path.isfile(s_cert) and os.path.isfile(s_key)):
                continue
            try:
                ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(s_cert, s_key)
                with open(s_key, "rb") as fh:
                    key_data = fh.read()
                with open(s_cert, "rb") as fh:
                    cert_data = fh.read()
            except (ssl.SSLError, OSError):
                continue
            for path, data, mode in ((key, key_data, 0o600), (cert, cert_data, 0o644)):
                tmp = path + ".adopt"
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), mode)
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.chmod(tmp, mode)
                os.replace(tmp, path)
            say("The node's HTTPS certificate is now the one from %s" % src, "ok")
            return node_dir
        if tls_ensure_cert(node_dir, fallback_name, log):
            return node_dir
        return None
    except OSError as exc:
        say("Can't prepare the node certificate in %s: %s" % (node_dir, exc), "err")
        return None
    finally:
        os.close(lock)


def tls_set_aside(tls_dir, log=None):
    import os
    import time
    say = log or (lambda msg, level="info": None)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for name in ("cert.pem", "key.pem"):
        p = os.path.join(tls_dir, name)
        if os.path.exists(p):
            try:
                os.replace(p, "%s.%s.bad" % (p, stamp))
            except OSError as exc:
                say("Can't move %s aside: %s" % (p, exc), "err")
                return False
    return True


def tls_context(tls_dir):
    import os
    import ssl
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(os.path.join(tls_dir, "cert.pem"), os.path.join(tls_dir, "key.pem"))
    return ctx


def tls_redirect(sock, port):
    import re
    data = b""
    try:
        sock.settimeout(5)
        while b"\r\n\r\n" not in data and len(data) < 8192:
            chunk = sock.recv(2048)
            if not chunk:
                break
            data += chunk
    except OSError:
        return
    lines = data.decode("latin-1", "replace").split("\r\n")
    parts = lines[0].split(" ") if lines else []
    path = parts[1] if len(parts) >= 2 and parts[1].startswith("/") else "/"
    if any(c in path for c in "\r\n ") or path.startswith("//"):
        path = "/"
    host = ""
    for ln in lines[1:]:
        k, _, v = ln.partition(":")
        if k.strip().lower() == "host":
            host = v.strip()
            break
    if not re.match(r"^[A-Za-z0-9.\-]{1,253}(?::\d{1,5})?$|^\[[0-9A-Fa-f:.]{2,45}\](?::\d{1,5})?$", host):
        ips = [ip for ip in tls_lan_ips() if not ip.startswith("127.")] or ["127.0.0.1"]
        host = "%s:%d" % (ips[0], port)
    body = b"This page is served over HTTPS.\r\n"
    resp = ("HTTP/1.1 301 Moved Permanently\r\nLocation: https://%s%s\r\n"
            "Content-Type: text/plain\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"
            % (host, path, len(body))).encode("latin-1") + body
    try:
        sock.sendall(resp)
    except OSError:
        pass


def tls_finish_request(server, request, client_address, port, plain_loopback=True):
    import ipaddress
    import socket
    import ssl
    if getattr(server, "ssl_ctx", None) is None:
        server.RequestHandlerClass(request, client_address, server)
        return
    try:
        request.settimeout(10)
        first = request.recv(1, socket.MSG_PEEK)
    except OSError:
        return
    if not first:
        return
    if first[0] != 0x16:
        local = False
        if plain_loopback and client_address:
            try:
                ip = ipaddress.ip_address(str(client_address[0]).split("%")[0])
                local = (ip.ipv4_mapped or ip).is_loopback if ip.version == 6 else ip.is_loopback
            except ValueError:
                local = False
        if not local:
            tls_redirect(request, port)
            return
        request.settimeout(None)
        server.RequestHandlerClass(request, client_address, server)
        return
    try:
        tls = server.ssl_ctx.wrap_socket(request, server_side=True)
    except (ssl.SSLError, OSError):
        return
    try:
        tls.settimeout(None)
        server.RequestHandlerClass(tls, client_address, server)
    finally:
        try:
            tls.close()
        except OSError:
            pass


def tls_start(server, enabled, tls_dir, fallback_name, log=None):
    import ssl
    say = log or (lambda msg, level="info": None)
    server.ssl_ctx = None
    if not enabled:
        return ""
    if tls_ensure_cert(tls_dir, fallback_name, log):
        try:
            server.ssl_ctx = tls_context(tls_dir)
        except (ssl.SSLError, OSError) as exc:
            say("HTTPS certificate could not be loaded (%s); making a new one" % exc, "err")
            if tls_set_aside(tls_dir, log) and tls_ensure_cert(tls_dir, fallback_name, log):
                try:
                    server.ssl_ctx = tls_context(tls_dir)
                except (ssl.SSLError, OSError) as exc2:
                    say("The new HTTPS certificate could not be loaded either (%s); serving plain HTTP" % exc2, "err")
            else:
                say("No new HTTPS certificate; serving plain HTTP", "err")
    else:
        say("No HTTPS certificate; serving plain HTTP", "err")
    if server.ssl_ctx is None:
        return ("HTTPS is on in Setup but could not start, so this page is not encrypted and the password "
                "is sent in plain text. See the log.")
    return ""


def tls_secure(connection, headers=None, proxied=False):
    import ssl
    if isinstance(connection, ssl.SSLSocket):
        return True
    return bool(proxied and headers is not None and headers.get("X-Forwarded-Proto", "").strip().lower() == "https")


def ami_msg(**fields):
    return ("".join(f"{k}: {v}\r\n" for k, v in fields.items()) + "\r\n").encode("utf-8")


def ami_read(fh, max_bytes=1000000):
    lines = []
    size = 0
    while True:
        raw = fh.readline(65536)
        if not raw:
            raise OSError("AMI closed the connection")
        size += len(raw)
        if size > max_bytes:
            raise OSError("AMI sent too much without finishing a reply")
        ln = raw.decode("utf-8", "replace").rstrip("\r\n")
        if not ln:
            if lines:
                return lines
            continue
        lines.append(ln)


def ami_read_for(fh, action_id, seconds=5.0):
    import time
    end = time.monotonic() + seconds
    while True:
        lines = ami_read(fh)
        if f"ActionID: {action_id}" in lines:
            return lines
        if time.monotonic() > end:
            raise OSError("AMI did not answer in time")


def ami_read_many(fh, action_ids, seconds=10.0):
    import time
    end = time.monotonic() + seconds
    want = set(action_ids)
    got = {}
    while len(got) < len(want):
        lines = ami_read(fh)
        for aid in want:
            if aid not in got and f"ActionID: {aid}" in lines:
                got[aid] = lines
                break
        if time.monotonic() > end:
            raise OSError("AMI did not answer in time")
    return got


def ami_output(lines):
    out = [ln[8:] for ln in lines if ln.startswith("Output: ")]
    if out:
        return "\n".join(out)
    if any(ln.startswith("Response: Follows") for ln in lines):
        body = [ln for ln in lines if not ln.startswith(("Response:", "ActionID:", "Privilege:", "--END COMMAND--"))]
        return "\n".join(body)
    return ""


class AmiCmd:
    def __init__(self, conf_path, host="127.0.0.1", port=5038, idle_sec=60.0):
        import threading
        self.conf_path = conf_path
        self.host = host
        self.port = port
        self.idle_sec = idle_sec
        self.lock = threading.Lock()
        self.sock = None
        self.fh = None
        self.n = 0
        self.used = 0.0
        self.refused = None
        self.skip_until = 0.0

    def close(self):
        try:
            if self.sock is not None:
                self.sock.close()
        except OSError:
            pass
        self.sock = self.fh = None

    def open(self):
        import socket
        user, secret = ami_credentials(self.conf_path)
        if not user or not secret:
            raise ValueError("no AMI login")
        if self.refused == (user, secret):
            raise ValueError("AMI login refused")
        sock = socket.create_connection((self.host, self.port), timeout=3)
        try:
            sock.settimeout(5.0)
            fh = sock.makefile("rb")
            if not fh.readline(256).startswith(b"Asterisk Call Manager"):
                raise ValueError("that port is not the Asterisk manager")
            sock.sendall(ami_msg(Action="Login", Username=user, Secret=secret, Events="off", ActionID="cmdlogin"))
            reply = ami_read_for(fh, "cmdlogin")
            if "Response: Success" not in reply:
                if "Response: Error" in reply:
                    self.refused = (user, secret)
                raise ValueError("AMI login failed")
        except BaseException:
            sock.close()
            raise
        self.sock, self.fh = sock, fh

    def run(self, command, timeout=6.0):
        import time
        now = time.monotonic()
        if now < self.skip_until or not self.lock.acquire(timeout=timeout):
            return None
        try:
            if self.sock is not None and now - self.used > self.idle_sec:
                self.close()
            for _ in range(2):
                fresh = self.sock is None
                try:
                    if fresh:
                        self.open()
                    self.n += 1
                    aid = f"cmd{self.n}"
                    self.sock.settimeout(timeout)
                    self.sock.sendall(ami_msg(Action="Command", Command=command, ActionID=aid))
                    lines = ami_read_for(self.fh, aid, timeout)
                    self.used = time.monotonic()
                    return "Response: Error" not in lines, ami_output(lines)
                except (OSError, ValueError):
                    self.close()
                    if fresh:
                        break
            self.skip_until = time.monotonic() + (300.0 if self.refused else 30.0)
            return None
        finally:
            self.lock.release()


def ami_or_cli(amicmd, command, timeout, fallback):
    r = amicmd.run(command, timeout)
    if r is not None:
        return r
    return fallback(command, timeout)


class Warm:
    def __init__(self, work, every=1.0, idle=30.0, stale=8.0):
        import threading
        self.work = work
        self.every = every
        self.idle = idle
        self.stale = stale
        self.on = False
        self.quit = False
        self.t = -1e9
        self.event = threading.Event()
        self.local = threading.local()

    def asked(self):
        import time
        now = time.monotonic()
        was_idle = now - self.t > self.idle
        self.t = now
        if was_idle:
            self.event.set()

    def kick(self):
        self.event.set()

    def wanted(self):
        import time
        return time.monotonic() - self.t <= self.idle

    def stale_ok(self, stamp):
        import time
        return self.on and getattr(self.local, "fast", False) and time.monotonic() - stamp < self.stale

    def fast(self, call, *args):
        self.local.fast = True
        try:
            return call(*args)
        finally:
            self.local.fast = False

    def loop(self, log=None):
        self.on = True
        while not self.quit:
            if not self.wanted():
                self.event.clear()
                if not self.wanted():
                    self.event.wait(5.0)
                continue
            try:
                self.work()
            except Exception as exc:
                if log:
                    log(f"Background refresh failed: {exc.__class__.__name__}", "warn")
            self.event.wait(self.every)
            self.event.clear()


def text_cached(cache, text, parse):
    if cache[1] is None or cache[0] != text:
        cache[:] = [text, parse(text)]
    return cache[1]


def tail_cached(cache, path, limit, parse):
    import os
    with open(path, "rb") as fh:
        st = os.fstat(fh.fileno())
        sig = (path, st.st_ino, st.st_size, st.st_mtime_ns)
        if cache[1] is not None and cache[0] == sig:
            return cache[1]
        fh.seek(max(0, st.st_size - limit))
        value = parse(fh.read().decode("utf-8", "replace").splitlines())
    cache[:] = [sig, value]
    return value


def etag_of(body):
    import hashlib
    return 'W/"' + hashlib.sha1(body).hexdigest()[:24] + '"'


def etag_match(header, etag):
    if not header:
        return False
    if header.strip() == "*":
        return True
    bare = etag[2:] if etag.startswith("W/") else etag
    return any((i.strip()[2:] if i.strip().startswith("W/") else i.strip()) == bare for i in header.split(","))


def etag_stable(obj, skip=()):
    import json
    return json.dumps({k: v for k, v in obj.items() if k not in skip}).encode("utf-8")


def with_work_ms(cls):
    import time
    parse = cls.parse_request
    end = cls.end_headers

    def parse_request(self):
        self._t0 = time.perf_counter()
        return parse(self)

    def end_headers(self):
        t0 = getattr(self, "_t0", None)
        if t0 is not None and getattr(self, "command", "") == "GET":
            self._t0 = None
            self.send_header("X-Work-Ms", str(int((time.perf_counter() - t0) * 1000)))
        end(self)

    cls.parse_request = parse_request
    cls.end_headers = end_headers
    return cls


class CryptCheck:
    def __init__(self, warn=None):
        import threading
        self.warn = warn
        self.lock = threading.Lock()
        self.fn = None
        self.name = ""
        self.warned = set()

    def say(self, text):
        if self.warn is not None:
            try:
                self.warn(text)
            except Exception:
                pass

    def load(self):
        import ctypes
        import ctypes.util
        for name in ("libcrypt.so.1", "libcrypt.so.2", "libcrypt.so",
                     ctypes.util.find_library("crypt"), "libc.so.6"):
            if not name:
                continue
            try:
                fn = ctypes.CDLL(name).crypt
                fn.restype = ctypes.c_char_p
                fn.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
            except (OSError, AttributeError):
                continue
            self.name = name
            return fn
        self.say("_crypt_verify: no usable libcrypt found on this system")
        return False

    def verify(self, password, stored_hash):
        import hmac
        if not isinstance(password, str) or not isinstance(stored_hash, str):
            return False
        if not stored_hash or stored_hash[0] in "!*":
            return False
        try:
            secret = password.encode("utf-8", "surrogateescape")
            salt = stored_hash.encode("utf-8", "surrogateescape")
        except UnicodeError:
            return False
        if b"\0" in secret or b"\0" in salt:
            return False
        with self.lock:
            if self.fn is None:
                self.fn = self.load()
            if self.fn is False:
                return False
            try:
                out = self.fn(secret, salt)
            except Exception as exc:
                self.say(f"_crypt_verify: crypt(3) call failed: {exc}")
                return False
        if not out or out.startswith(b"*"):
            self.unsupported(stored_hash)
            return False
        return hmac.compare_digest(out, salt)

    def unsupported(self, stored_hash):
        parts = stored_hash.split("$")
        kind = parts[1] if stored_hash.startswith("$") and len(parts) > 2 else "unknown"
        with self.lock:
            if kind in self.warned:
                return
            self.warned.add(kind)
        self.say(f"Password hash type ${kind}$ was not accepted by {self.name or 'libcrypt'}; "
                 "login is refused. Yescrypt ($y$) needs libxcrypt 4.4 or later.")


def _glob_pyc(dir_path: str, name: str = "*") -> list:
    import glob
    import os
    return glob.glob(os.path.join(dir_path, "__pycache__", f"{name}.*.pyc"))


def _prune_pyc(dir_path: str) -> None:
    import os
    for pyc in _glob_pyc(dir_path):
        name = os.path.basename(pyc).split(".", 1)[0]
        if not os.path.exists(os.path.join(dir_path, name + ".py")):
            try:
                os.remove(pyc)
            except OSError:
                pass


def _pyc_for(src: str) -> list:
    import os
    name = os.path.splitext(os.path.basename(src))[0]
    return _glob_pyc(os.path.dirname(src), name)


def _read_wifimon_shutdown_state() -> dict:
    import json
    path = str(globals().get("WIFIMON_SHUTDOWN_STATE_FILE", "/run/wifimon/shutdown_state.json"))
    try:
        with open(path, "r") as f:
            d = json.load(f)
        if not isinstance(d, dict) or not d.get("active"):
            return {"active": False}
        return {
            "active":  True,
            "reason":  str(d.get("reason", "")),
            "trigger": str(d.get("trigger", "")),
            "since":   d.get("since"),
        }
    except (OSError, ValueError):
        return {"active": False}


def _parse_ip(text):
    import ipaddress
    try:
        ip = ipaddress.ip_address(str(text).strip().strip("[]"))
    except ValueError:
        return None
    return ip.ipv4_mapped or ip if ip.version == 6 else ip


def page_answers(path, port=80, timeout=0.5):
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("HEAD", path)
        return conn.getresponse().status < 400
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def _ws_frame(opcode: int, payload: bytes = b"") -> bytes:
    import struct
    n = len(payload)
    b0 = 0x80 | opcode
    if n < 126:
        hdr = struct.pack("!BB", b0, n)
    elif n < 65536:
        hdr = struct.pack("!BBH", b0, 126, n)
    else:
        hdr = struct.pack("!BBQ", b0, 127, n)
    return hdr + payload


class _WSProtocolError(Exception):
    def __init__(self, code: int, msg: str) -> None:
        super().__init__(msg)
        self.code = code


def read_shadow_hash(account, warn=None):
    try:
        with open("/etc/shadow", "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.rstrip("\n").split(":")
                if len(parts) >= 2 and parts[0] == account:
                    return parts[1]
    except Exception as exc:
        if warn is not None:
            warn(f"_read_shadow_hash: {exc}")
    return None


def verify_password(password, account, check, warn=None, fallback=True):
    def say(text):
        if warn is not None:
            try:
                warn(text)
            except Exception:
                pass
    if not isinstance(password, str) or not password:
        return False
    try:
        import pam
    except ImportError:
        pam = None
    except Exception as exc:
        say(f"_verify_root_password: the pam module failed to load: {exc}")
        pam = None
    if pam is not None:
        try:
            return bool(pam.pam().authenticate(account, password, service="login"))
        except Exception as exc:
            if not fallback:
                say(f"_verify_root_password: PAM check errored, login refused: {exc}")
                return False
            say(f"_verify_root_password: PAM check errored, trying shadow fallback: {exc}")
    stored = read_shadow_hash(account, say)
    if not stored:
        return False
    return check.verify(password, stored)


def sd_notify(message):
    import os
    import socket
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return False
    if addr[0] == "@":
        addr = "\0" + addr[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.settimeout(2)
            sock.connect(addr)
            sock.sendall(message.encode("utf-8"))
        return True
    except (OSError, ValueError):
        return False


def launcher_write(path, code):
    atomic_write(path, code, 0o755)
    print(f"  [+] Wrote launcher {path}")


def launcher_remove(path, unit_dir):
    import os
    if not os.path.exists(path):
        return False
    try:
        names = os.listdir(unit_dir)
    except OSError:
        return False
    for n in names:
        p = os.path.join(unit_dir, n)
        try:
            if os.path.isfile(p):
                with open(p, errors="replace") as fh:
                    if path in fh.read():
                        return False
        except OSError:
            continue
    try:
        os.remove(path)
    except FileNotFoundError:
        return False
    print(f"  [-] Removed {path} (no other service uses it)")
    return True


def svx_log_state(path, limit=4194304):
    import re
    stamp = re.compile(r"^(?:\w{3} \w{3}\s+\d+ [\d:]+ \d{4}: )(.*)$")
    pick = re.compile(r"ReflectorLogic: Selecting TG #(\d+)")
    link = re.compile(r"(?:(De)a|A)ctivating link '?ReflectorLink'?")
    out = {"state": "", "tg": "", "host": "", "link": None}
    connecting = False
    left = limit
    readable = False
    for name in (path, path + ".1"):
        if out["state"] and out["tg"]:
            break
        try:
            fh = open(name, "rb")
        except OSError:
            continue
        readable = True
        with fh:
            pos = fh.seek(0, 2)
            carry = b""
            while pos > 0 and left > 0 and not (out["state"] and out["tg"]):
                n = min(65536, pos, left)
                pos -= n
                left -= n
                fh.seek(pos)
                parts = (fh.read(n) + carry).split(b"\n")
                carry = parts[0] if pos > 0 else b""
                for raw in reversed(parts[1:] if pos > 0 else parts):
                    line = raw.decode("utf-8", "replace").rstrip()
                    m = stamp.match(line)
                    text = m.group(1) if m else line.strip()
                    if text.startswith("ReflectorLogic: Authentication OK"):
                        out["state"] = out["state"] or "connected"
                    elif text.startswith("ReflectorLogic: Disconnected from "):
                        out["state"] = out["state"] or "down"
                        out["host"] = out["host"] or ":".join(text[len("ReflectorLogic: Disconnected from "):].split(":", 2)[:2]).strip()
                    elif text.startswith("NOTICE[ReflectorLogic]: Connected to "):
                        out["host"] = out["host"] or text.split("Connected to ", 1)[1].split(" ", 1)[0]
                    elif text.startswith("ReflectorLogic: Connecting to"):
                        connecting = True
                    else:
                        mt = pick.match(text)
                        if mt:
                            out["tg"] = out["tg"] or mt.group(1)
                            continue
                        ml = link.match(text)
                        if ml and out["link"] is None:
                            out["link"] = not ml.group(1)
    if not readable:
        return None
    if not out["state"] and connecting:
        out["state"] = "connecting"
    if out["link"] is None:
        out["link"] = True
    return out


def zello_bridge_state(health_port="", lines=200):
    import json
    import re
    import subprocess
    import urllib.request
    try:
        raw = subprocess.run(["journalctl", "-u", "asl-zello-bridge", "-n", str(int(lines)), "--no-pager", "-o", "short-iso"],
                             capture_output=True, text=True, timeout=8).stdout or ""
    except (OSError, subprocess.SubprocessError, ValueError):
        raw = ""
    st = {"authenticated": False, "channel_ready": False, "currently_keyed": False, "keyed_by": None,
          "radio_keyed": False, "last_activity": None, "last_activity_ts": "", "last_warn": None,
          "last_error": None, "journal_ok": bool(raw), "health": None}
    ts_re = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})")
    unkeyed = re.compile(r"UnKeyed:(\S+)(?:\s*\(([\d.]+)s\))?")
    keyed = re.compile(r"(?<!Un)Keyed:(\S+)\s*$")
    for line in raw.splitlines():
        m = ts_re.match(line)
        ts = m.group(1) if m else ""
        if "Logged in!" in line:
            st["authenticated"] = True
            st["last_error"] = None
        elif "Channel is ready" in line:
            st["channel_ready"] = True
        elif "Websocket closed" in line:
            st.update(authenticated=False, channel_ready=False, currently_keyed=False, radio_keyed=False,
                      last_warn="Websocket closed")
        elif "Kicked from channel" in line:
            st.update(authenticated=False, channel_ready=False, currently_keyed=False,
                      last_error="Kicked from channel")
        elif "not authorized" in line or "Authentication failed" in line:
            st.update(authenticated=False, channel_ready=False, last_error="Not authorized")
        elif "Authentication timeout" in line:
            st["last_warn"] = "Zello did not answer the login"
        elif "Woodpecker protection triggered" in line or "woodpecker prohibited" in line:
            st["last_warn"] = "Woodpecker protection (rate-limited by Zello)"
        elif "Channel not ready" in line or "channel is not ready" in line:
            st["channel_ready"] = False
            st["last_warn"] = "Channel not ready"
            continue
        mu = unkeyed.search(line)
        mk = None if mu else keyed.search(line)
        if mu:
            user, dur = mu.group(1), mu.group(2)
            if user == "USRP":
                st["radio_keyed"] = False
            else:
                st["currently_keyed"] = False
                st["keyed_by"] = None
            st["last_activity"] = f"UnKeyed: {user} ({dur}s)" if dur else f"UnKeyed: {user}"
            st["last_activity_ts"] = ts
        elif mk:
            user = mk.group(1)
            if user == "USRP":
                st["radio_keyed"] = True
            else:
                st["currently_keyed"] = True
                st["keyed_by"] = user
            st["last_activity"] = f"Keyed: {user}"
            st["last_activity_ts"] = ts
    if str(health_port).isdigit():
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{int(health_port)}/", timeout=2) as resp:
                data = json.loads(resp.read(65536).decode("utf-8", "replace"))
            z = data.get("zello") if isinstance(data.get("zello"), dict) else {}
            st["health"] = {"ok": bool(data.get("ok")), "logged_in": bool(z.get("logged_in")),
                            "channel_ready": bool(z.get("channel_ready"))}
            st["authenticated"] = st["health"]["logged_in"]
            st["channel_ready"] = st["health"]["channel_ready"]
        except (OSError, ValueError) as e:
            st["health"] = {"ok": False, "error": str(e)[:200]}
    return st


def appauth_state(conf="/etc/asterisk/extensions.conf", pkg_list="/var/lib/dpkg/info/asl3-asterisk-config.list", today=None):
    import datetime
    import os
    import re
    try:
        with open(conf, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        lines = None
    inside = found = ready = False
    for line in lines or ():
        head = re.match(r"\s*\[([^\]]+)\]", line)
        if head:
            inside = head.group(1).strip() == "allstar-public"
            found = found or inside
            continue
        if inside and "api.allstarlink.org/v1/appauth/validate" in re.split(r"(?<!\\);", line, 1)[0]:
            ready = True
    if ready:
        state = "ready"
    elif lines is None or not found or not os.path.exists(pkg_list):
        state = "none"
    else:
        state = "old"
    today = today or datetime.date.today()
    deadlines = []
    for day, label in (("2027-06-03", "Old web-phone apps stop working"),
                       ("2027-12-06", "Nodes without AppAuth stop accepting apps")):
        d = datetime.date(*(int(x) for x in day.split("-")))
        deadlines.append({"date": day, "label": label, "days_left": (d - today).days})
    return {"state": state, "deadlines": deadlines}


def log_collect(tool, title, sources, cap=20000000, limit_sec=60.0):
    import collections
    import glob
    import gzip
    import os
    import re
    import socket
    import subprocess
    import time

    def tail_of(chunks):
        buf = collections.deque()
        size = 0
        for chunk in chunks:
            if not chunk:
                continue
            buf.append(chunk)
            size += len(chunk)
            while buf and size - len(buf[0]) >= cap:
                size -= len(buf.popleft())
        data = b"".join(buf)
        return data[-cap:] if len(data) > cap else data

    def file_chunks(path):
        if path.endswith(".gz"):
            with gzip.open(path, "rb") as fh:
                while True:
                    chunk = fh.read(65536)
                    if not chunk:
                        return
                    yield chunk
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - cap))
            while True:
                chunk = fh.read(65536)
                if not chunk:
                    return
                yield chunk

    def rotations(path):
        found = []
        for name in glob.glob(glob.escape(path) + ".*"):
            m = re.fullmatch(re.escape(path) + r"\.(\d+)(\.gz)?", name)
            if m:
                found.append((int(m.group(1)), name))
        out = [name for _n, name in sorted(found, reverse=True)]
        if os.path.isfile(path):
            out.append(path)
        return out

    def journal_chunks(unit):
        pick = list(unit) if isinstance(unit, (list, tuple)) else ["-u", unit]
        cmd = ["journalctl"] + pick + ["-o", "short-iso", "--no-pager", "-q"]
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:
            return
        end = time.monotonic() + limit_sec
        try:
            while True:
                chunk = proc.stdout.read(65536)
                if not chunk:
                    break
                yield chunk
                if time.monotonic() > end:
                    yield b"\n[journal read stopped after %d s]\n" % int(limit_sec)
                    break
        finally:
            try:
                proc.kill()
            except OSError:
                pass
            proc.stdout.close()
            proc.wait()

    parts = []
    for kind, value, label in sources:
        if kind == "file":
            for name in rotations(value):
                try:
                    data = tail_of(file_chunks(name))
                except (OSError, EOFError):
                    continue
                if data.strip():
                    parts.append(("%s: %s" % (label, name), data))
        elif kind == "journal":
            data = tail_of(journal_chunks(value))
            if data.strip() and data.strip() != b"-- No entries --":
                what = " ".join(value) if isinstance(value, (list, tuple)) else value
                parts.append(("%s: journal %s (local time)" % (label, what), data))
        elif kind == "text" or (kind == "fallback" and not parts):
            data = (value or "").encode("utf-8", "replace")
            if data.strip():
                parts.append((label, data))
    body = []
    for label, data in parts:
        body.append(("== %s ==\n" % label).encode("utf-8", "replace"))
        body.append(data if data.endswith(b"\n") else data + b"\n")
        body.append(b"\n")
    joined = b"".join(body)
    cut = len(joined) > cap
    if cut:
        joined = joined[-cap:]
        nl = joined.find(b"\n")
        if 0 <= nl < 4096:
            joined = joined[nl + 1:]
    if not parts:
        joined = b"(the log is empty)\n"
    host = re.sub(r"[^A-Za-z0-9.-]", "", socket.gethostname()) or "node"
    now = time.localtime()
    head = "== %s · %s · whole log · saved %s ==\n" % (title, host, time.strftime("%Y-%m-%d %H:%M:%S %Z", now))
    if cut:
        head += "== cut to the newest %d MB; older lines left out ==\n" % (cap // 1000000)
    name = "%s-%s-%s.log" % (tool, host, time.strftime("%Y%m%d-%H%M", now))
    return name, head.encode("utf-8") + b"\n" + joined


def bt_run(argv, timeout=8):
    import subprocess
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        return -1, str(exc)
    return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()


def bt_clean(text):
    import re
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|[\x00-\x08\x0b-\x1f]", "", text or "")


def bt_users():
    import pwd
    found = []
    for ent in pwd.getpwall():
        if 1000 <= ent.pw_uid < 60000 and not ent.pw_shell.endswith(("nologin", "false")):
            found.append((ent.pw_uid, ent.pw_name))
    return [name for _uid, name in sorted(found)]


def bt_user(state_file="/var/lib/asl_dvs/44helper/bluetooth.json"):
    import json
    users = bt_users()
    try:
        with open(state_file, "r") as fh:
            saved = json.load(fh).get("user", "")
    except (OSError, ValueError, AttributeError):
        saved = ""
    if saved in users:
        return saved
    return users[0] if users else ""


def bt_user_argv(user: str, argv: list) -> list:
    import pwd
    uid = pwd.getpwnam(user).pw_uid
    return ["runuser", "-u", user, "--", "env", f"XDG_RUNTIME_DIR=/run/user/{uid}",
            f"DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/{uid}/bus"] + argv


def bt_mac_ok(mac):
    import re
    return re.match(r"^[0-9A-F]{2}(?::[0-9A-F]{2}){5}$", mac) is not None


def bt_parse_devices(text: str) -> list:
    import re
    out = []
    seen = set()
    for line in bt_clean(text).splitlines():
        m = re.match(r"\s*Device\s+([0-9A-Fa-f:]{17})\s*(.*)$", line)
        if not m:
            continue
        mac = m.group(1).upper()
        if bt_mac_ok(mac) and mac not in seen:
            seen.add(mac)
            out.append({"mac": mac, "name": m.group(2).strip()[:80]})
    return out


def bt_parse_info(text: str) -> dict:
    info = {"name": "", "paired": False, "trusted": False, "connected": False, "audio": False, "mic": False}
    for line in bt_clean(text).splitlines():
        line = line.strip()
        key, _sep, val = line.partition(": ")
        if key in ("Alias", "Name") and (key == "Alias" or not info["name"]):
            info["name"] = val.strip()[:80]
        elif key in ("Paired", "Trusted", "Connected"):
            info[key.lower()] = val.strip() == "yes"
        elif key == "UUID":
            if val.startswith(("Audio Sink", "Audio Source")):
                info["audio"] = True
            elif val.startswith(("Headset", "Handsfree")):
                info["audio"] = True
                info["mic"] = True
    return info


def bt_parse_cards(text: str) -> dict:
    import re
    cards = {}
    card = None
    in_profiles = False
    for line in bt_clean(text).splitlines():
        s = line.strip()
        if s.startswith("Name: "):
            m = re.match(r"bluez_card\.([0-9A-Fa-f_]{17})$", s[6:])
            card = None
            in_profiles = False
            if m:
                card = {"name": s[6:], "profiles": [], "active": ""}
                cards[m.group(1).upper().replace("_", ":")] = card
        elif card is None:
            continue
        elif s == "Profiles:":
            in_profiles = True
        elif s.startswith("Active Profile: "):
            card["active"] = s[len("Active Profile: "):].strip()
            in_profiles = False
        elif in_profiles:
            m = re.match(r"([A-Za-z0-9_+.-]+): ", s)
            if m and m.group(1) != "off" and not s.endswith("available: no)"):
                card["profiles"].append(m.group(1))
    return cards


def bt_headset_profile(profiles: list) -> str:
    for want in ("headset-head-unit", "headset-head-unit-msbc", "headset-head-unit-cvsd", "handsfree_head_unit",
                 "headset_head_unit"):
        if want in profiles:
            return want
    return ""


def bt_cards(user: str) -> tuple:
    if not user:
        return {}, "No login user."
    rc, out = bt_run(bt_user_argv(user, ["env", "LC_ALL=C", "pactl", "list", "cards"]), timeout=8)
    if rc != 0:
        return {}, out[-300:] or "pactl failed"
    return bt_parse_cards(out), ""


def bt_info(mac: str) -> dict:
    rc, out = bt_run(["bluetoothctl", "info", mac], timeout=8)
    return bt_parse_info(out)


def bt_devices(cards):
    out = []
    for dev in bt_parse_devices(bt_run(["bluetoothctl", "devices"])[1])[:40]:
        info = bt_info(dev["mac"])
        dev.update({k: info[k] for k in ("paired", "trusted", "connected", "audio", "mic")})
        dev["name"] = info["name"] or dev["name"]
        card = cards.get(dev["mac"])
        dev["profiles"] = card["profiles"] if card else []
        dev["active"] = card["active"] if card else ""
        out.append(dev)
    out.sort(key=lambda x: (not x["connected"], not x["paired"], not x["audio"], x["name"].lower()))
    return out


def bt_step(lines: list, label: str, argv: list, timeout: int = 30) -> bool:
    rc, out = bt_run(argv, timeout=timeout)
    lines.append(("OK    " if rc == 0 else "FAIL  ") + label + ("" if rc == 0 else ": " + out[-300:]))
    return rc == 0


class BtSession:
    def __init__(self, argv=("bluetoothctl",)):
        import os
        import subprocess
        master, slave = os.openpty()
        try:
            self.proc = subprocess.Popen(list(argv), stdin=slave, stdout=slave, stderr=slave, close_fds=True)
        except OSError:
            os.close(master)
            raise
        finally:
            os.close(slave)
        self.fd = master
        self.text = ""

    def read(self, seconds: float) -> None:
        import os
        import select
        import time
        ready, _w, _x = select.select([self.fd], [], [], seconds)
        if not ready:
            return
        try:
            data = os.read(self.fd, 4096)
        except OSError:
            data = b""
        if not data:
            time.sleep(min(seconds, 0.1))
            return
        self.text = (self.text + bt_clean(data.decode("utf-8", "replace")))[-60000:]

    def send(self, line: str) -> int:
        import os
        mark = len(self.text)
        os.write(self.fd, (line + "\n").encode("ascii"))
        return mark

    def wait(self, wanted: tuple, seconds: float, mark: int = 0) -> str:
        import time
        end = time.monotonic() + seconds
        asked = mark
        while True:
            tail = self.text[mark:]
            for w in wanted:
                if w in tail:
                    return w
            if "(yes/no)" in self.text[asked:]:
                asked = len(self.text)
                self.send("yes")
            if time.monotonic() >= end:
                return ""
            self.read(0.3)

    def close(self) -> None:
        import os
        import subprocess
        try:
            self.send("quit")
            self.proc.wait(timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            self.proc.kill()
            self.proc.wait()
        os.close(self.fd)


def bt_use_headset(user: str, mac: str, lines: list, seconds: float = 10.0) -> None:
    import time
    end = time.monotonic() + seconds
    while True:
        card = bt_cards(user)[0].get(mac)
        profile = bt_headset_profile(card["profiles"]) if card else ""
        if profile or time.monotonic() >= end:
            break
        time.sleep(1)
    if not profile:
        lines.append("No headset (mic) mode showed up for this device. Press Refresh in a moment and pick it on the device.")
        return
    bt_step(lines, "Switch to headset mode (mic and speaker)",
             bt_user_argv(user, ["pactl", "set-card-profile", card["name"], profile]))


def bt_pair(mac: str, user: str) -> dict:
    lines = []
    try:
        session = BtSession()
    except OSError as exc:
        return {"success": False, "output": f"Cannot run bluetoothctl: {exc}"}
    try:
        for cmd in ("power on", "agent off", "agent NoInputNoOutput", "default-agent"):
            session.send(cmd)
            session.read(0.5)
        if not bt_info(mac)["paired"]:
            mark = session.send("scan on")
            session.wait((mac,), 25, mark)
            mark = session.send("pair " + mac)
            got = session.wait(("Pairing successful", "AlreadyExists", "Failed to pair", "not available"), 40, mark)
            if got not in ("Pairing successful", "AlreadyExists"):
                lines.append("FAIL  Pair. Put the device in pairing mode, keep it close, and try again.")
                lines.append(session.text[mark:].strip()[-400:])
                return {"success": False, "output": "\n".join(lines)}
        lines.append("OK    Paired")
        mark = session.send("trust " + mac)
        trusted = session.wait(("trust succeeded", "Failed", "not available"), 15, mark) == "trust succeeded"
        lines.append("OK    Trusted (reconnects by itself)" if trusted else "FAIL  Trust")
        mark = session.send("connect " + mac)
        connected = session.wait(("Connection successful", "Failed to connect", "not available"), 30, mark) == "Connection successful"
        lines.append("OK    Connected" if connected else "FAIL  Connect: " + session.text[mark:].strip()[-300:])
        session.send("scan off")
    finally:
        session.close()
    if connected and user and bt_info(mac)["mic"]:
        bt_use_headset(user, mac, lines)
    return {"success": trusted and connected, "output": "\n".join(lines)}


def bt_scan() -> dict:
    lines = []
    if not bt_step(lines, "Power on the adapter", ["bluetoothctl", "power", "on"]):
        return {"success": False, "output": "\n".join(lines)}
    bt_run(["bluetoothctl", "--timeout", "15", "scan", "on"], timeout=25)
    found = bt_parse_devices(bt_run(["bluetoothctl", "devices"])[1])
    lines.append(f"Scan finished: {len(found)} device(s) listed below.")
    return {"success": True, "output": "\n".join(lines)}


def bt_device(action: str, mac: str, user: str) -> dict:
    lines = []
    ok = bt_step(lines, action.capitalize() + " " + mac, ["bluetoothctl", action, mac], 30)
    if ok and action == "connect" and user and bt_info(mac)["mic"]:
        bt_use_headset(user, mac, lines)
    return {"success": ok, "output": "\n".join(lines)}


def bt_power(on):
    lines = []
    if on:
        bt_step(lines, "Unblock the Bluetooth radio", ["rfkill", "unblock", "bluetooth"])
    ok = bt_step(lines, "Power on the adapter" if on else "Power off the adapter",
                 ["bluetoothctl", "power", "on" if on else "off"])
    return {"success": ok, "output": "\n".join(lines)}


def bt_set_profile(user, card, profile):
    lines = []
    ok = bt_step(lines, "Audio mode " + profile, bt_user_argv(user, ["pactl", "set-card-profile", card, profile]))
    return {"success": ok, "output": "\n".join(lines)}


def bt_prepare(action, payload, user):
    if action == "scan":
        return "", bt_scan
    if action in ("power_on", "power_off"):
        return "", lambda: bt_power(action == "power_on")
    if action not in ("pair", "connect", "disconnect", "remove", "profile"):
        return f"Unknown action: {action}", None
    mac = str(payload.get("mac", "")).strip().upper()
    if not bt_mac_ok(mac):
        return "That is not a Bluetooth address.", None
    if action == "pair":
        return "", lambda: bt_pair(mac, user)
    if action == "profile":
        card = bt_cards(user)[0].get(mac)
        profile = str(payload.get("profile", ""))
        if not card or profile not in card["profiles"]:
            return "That audio mode is not offered by this device right now. Press Refresh.", None
        return "", lambda: bt_set_profile(user, card["name"], profile)
    return "", lambda: bt_device(action, mac, user)


def bt_overview(user):
    import glob
    import os
    missing = []
    for pkg in ("bluez", "pipewire", "wireplumber", "libspa-0.2-bluetooth", "pulseaudio-utils"):
        rc, out = bt_run(["dpkg-query", "-W", "-f=${Status}", pkg])
        if rc != 0 or not out.startswith("install ok installed"):
            missing.append(pkg)
    adapters = sorted(os.path.basename(d) for d in glob.glob("/sys/class/bluetooth/hci*") if ":" not in os.path.basename(d))
    service = bt_run(["systemctl", "is-active", "bluetooth"])[1].strip() == "active"
    d = {"missing": missing, "adapters": adapters, "service": service, "powered": False, "user": user,
         "audio": False, "audio_note": "", "devices": []}
    if user:
        d["audio"] = all(bt_run(bt_user_argv(user, ["systemctl", "--user", "is-active", u]))[1].strip() == "active"
                         for u in ("pipewire", "pipewire-pulse", "wireplumber"))
    if "bluez" in missing or not service:
        return d
    d["powered"] = "Powered: yes" in bt_run(["bluetoothctl", "show"])[1]
    cards, note = ({}, "") if "pulseaudio-utils" in missing else bt_cards(user)
    d["audio_note"] = note
    d["devices"] = bt_devices(cards)
    return d


class BtJob:
    def __init__(self):
        import threading
        self.lock = threading.Lock()
        self.state = {"status": "idle", "action": "", "success": None, "output": ""}

    def status(self):
        with self.lock:
            return dict(self.state)

    def start(self, action, fn):
        import threading
        with self.lock:
            if self.state["status"] == "running":
                return False
            self.state = {"status": "running", "action": action, "success": None, "output": ""}
        threading.Thread(target=self._work, args=(action, fn), daemon=True).start()
        return True

    def _work(self, action, fn):
        try:
            result = fn()
        except Exception as exc:
            result = {"success": False, "output": f"error: {exc}"}
        with self.lock:
            self.state = {"status": "done", "action": action, "success": bool(result.get("success")),
                          "output": str(result.get("output", ""))}


def stream_job(argv, line_cb, status_cb, timeout=1800, env=None, stall=20):
    import codecs
    import os
    import re
    import select
    import signal
    import subprocess
    import time
    status_re = re.compile(r"^(?:dlstatus|pmstatus):[^:]*:(\d+)(?:\.\d+)?:")
    argv = list(argv)
    if argv and os.path.basename(argv[0]) == "apt-get":
        argv[1:1] = ["-o", "APT::Status-Fd=1"]
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, env=env, start_new_session=True)
    except OSError as exc:
        line_cb("could not run %s: %s" % (argv[0], exc))
        return 127
    fd = proc.stdout.fileno()
    decode = codecs.getincrementaldecoder("utf-8")("replace").decode
    start = moved = time.monotonic()
    pending, pct, shown, timed_out = "", None, 0.0, False
    while True:
        ready = select.select([fd], [], [], 1.0)[0]
        now = time.monotonic()
        if ready:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            parts = re.split(r"[\r\n]", pending + decode(chunk))
            pending = parts.pop()
            for line in parts:
                m = status_re.match(line)
                if m:
                    if int(m.group(1)) != pct:
                        pct, moved = min(100, int(m.group(1))), now
                elif line.strip():
                    moved = now
                    line_cb(line)
        elif proc.poll() is not None:
            break
        if now - shown >= 1.0:
            shown = now
            text = "\u25b6 "
            if pct is not None:
                full = pct // 5
                text += "\u2588" * full + "\u2591" * (20 - full) + " %d%%  " % pct
            text += "%d s" % (now - start)
            if now - moved >= stall:
                text += "  No data for %d s. It may have stalled." % (now - moved)
            status_cb(text, pct)
        if now - start > timeout:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                proc.kill()
            break
    if pending.strip() and not status_re.match(pending):
        line_cb(pending)
    proc.stdout.close()
    rc = proc.wait()
    status_cb("", None)
    if timed_out:
        line_cb("timed out after %d s and was stopped" % timeout)
        return 124
    return rc
