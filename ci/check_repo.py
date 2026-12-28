#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import tokenize
import io

TOOL_RE = re.compile(
    r"^(?P<stem>[A-Za-z0-9][A-Za-z0-9_]*?)_v(?P<ver>\d{1,6}(?:_\d{1,6})*)(?:_(?P<date>\d{8}))?\.(?P<ext>py|sh)$")
PY_VERSION_RE = re.compile(r"""^(?:VERSION|APP_VERSION|SCRIPT_VERSION)\s*=\s*["']([^"']+)["']""", re.M)
SH_VERSION_RE = re.compile(r"^#\s*\S+\.sh\s+v(\S+)", re.M)
SCRIPT_RE = re.compile(r"<script(?P<attrs>[^>]*)>(?P<body>.*?)</script\s*>", re.S | re.I)
PAGE_RE = re.compile(r"<!doctype html|<html[\s>]|<body[\s>]", re.I)
JS_NAME_RE = re.compile(r"^_*(?:[A-Z0-9]+_)*JS$")
PLACEHOLDER_RE = re.compile(r"^\s*\{\w+\}\s*$")
CHANNEL_FILES = ("channels/rules.json", "channels/overrides.json")
STABLE_FILE = "channels/stable.json"
ANDROID_DIR = "android/"
ANDROID_GRADLE = "android/app/build.gradle.kts"
ANDROID_LOG = "changelogs/nodetalker_android.md"
ANDROID_VERSION_RE = re.compile(r'^val appVersion = "([^"]+)"', re.M)
NULLBROWSER_ANDROID_DIR = "nullbrowser-android/"
NULLBROWSER_ANDROID_GRADLE = "nullbrowser-android/app/build.gradle.kts"
NULLBROWSER_ANDROID_LOG = "changelogs/nullbrowser_android.md"
NULLDOWNLOADER_ANDROID_DIR = "nulldownloader-android/"
NULLDOWNLOADER_ANDROID_GRADLE = "nulldownloader-android/app/build.gradle.kts"
NULLDOWNLOADER_ANDROID_LOG = "changelogs/nulldownloader_android.md"
NULLREADER_ANDROID_DIR = "nullreader-android/"
NULLREADER_ANDROID_GRADLE = "nullreader-android/app/build.gradle.kts"
NULLREADER_ANDROID_LOG = "changelogs/nullreader_android.md"
NULLREADER_REFLOW_DIR = "nullreader-reflow-android/"
NULLREADER_REFLOW_GRADLE = "nullreader-reflow-android/app/build.gradle.kts"
NULLREADER_REFLOW_LOG = "changelogs/nullreader_reflow_android.md"
LASTHEARD_ANDROID_DIR = "lastheard-android/"
LASTHEARD_ANDROID_GRADLE = "lastheard-android/app/build.gradle.kts"
LASTHEARD_ANDROID_LOG = "changelogs/lastheard_android.md"
DMRGATE_ANDROID_DIR = "dmrgate-android/"
DMRGATE_ANDROID_GRADLE = "dmrgate-android/app/build.gradle.kts"
DMRGATE_ANDROID_LOG = "changelogs/dmrgate_android.md"
DESKTOP_DIR = "desktop/"
DESKTOP_PACKAGE = "desktop/package.json"
DESKTOP_LOG = "changelogs/nodecontroller_desktop.md"
DESKTOP_VERSION_RE = re.compile(r'^\s*"version":\s*"([^"]+)"', re.M)
NULLBROWSER_DIR = "nullbrowser/"
NULLBROWSER_PACKAGE = "nullbrowser/package.json"
NULLBROWSER_LOG = "changelogs/nullbrowser.md"
DOWNLOADER_DIR = "nulldownloader/"
DOWNLOADER_PACKAGE = "nulldownloader/package.json"
DOWNLOADER_LOG = "changelogs/nulldownloader.md"
NULLREADER_DIR = "nullreader/"
NULLREADER_PACKAGE = "nullreader/package.json"
NULLREADER_LOG = "changelogs/nullreader.md"
JS_APP_DIRS = (DESKTOP_DIR, NULLBROWSER_DIR, DOWNLOADER_DIR, NULLREADER_DIR)
JS_COPIES = (
    ("nulldownloader/src/slow.js", "nullbrowser/src/slow.js",
     ("KB", "SLOW_BPS", "FAST_BPS", "SLOW_TTFB_MS", "MIN_SAMPLE_BYTES", "SAMPLES",
      "createMeter", "isActive", "header", "parseContentRange", "backoffMs")),
    ("nulldownloader/src/policy.js", "nullbrowser/src/policy.js", ("DISABLED_FEATURES", "SWITCHES", "UNSAFE_SWITCHES", "unsafeSwitches")),
    ("nulldownloader/src/policy.js", "nullbrowser/src/shot.js", ("downloadsFromUserDirs",)),
    ("nulldownloader/src/ram.js", "nullbrowser/src/ram.js", ("ramBase",)),
    ("nulldownloader/src/launcher.js", "nullbrowser/src/launcher.js", ("desktopDirFrom", "execQuote", "readText", "writeAtomic")),
    ("nullreader/src/policy.js", "nullbrowser/src/policy.js", ("DISABLED_FEATURES", "SWITCHES", "UNSAFE_SWITCHES", "unsafeSwitches")),
    ("nullreader/src/ram.js", "nullbrowser/src/ram.js", ("ramBase", "ownerTag", "prelaunchDir", "alive")),
    ("nullreader/src/ram.js", "nulldownloader/src/ram.js", ("removeRamDir",)),
    ("nulldownloader/src/page.js", "nullbrowser/src/bookmarks.js", ("ENTITIES", "unescapeHtml")),
    ("desktop/src/launcher.js", "nullbrowser/src/launcher.js", ("desktopDirFrom", "execQuote", "readText", "writeAtomic")),
    ("nullreader/src/launcher.js", "nullbrowser/src/launcher.js", ("desktopDirFrom", "execQuote", "readText", "writeAtomic")),
    ("desktop/src/policy.js", "nullbrowser/src/policy.js", ("unsafeSwitches", "isPrivateHost")),
    ("nullbrowser/src/viewmain.js", "nullbrowser/src/popguard.js", ("contents",)),
    ("nullreader/ui/app.js", "nulldownloader/ui/app.js", ("$",)),
    ("nullbrowser/src/gate.js", "nulldownloader/src/gate.js", ("LIMIT_MS", "createGate")),
    ("nullbrowser/src/media.js", "nulldownloader/src/sites.js", ("NOT_ALLOWED", "hostOf", "notAllowed")),
)
PY_COPIES = (
    ("noderecorder", "nodetalker", (
        "log_event", "_parse_bool", "_norm_int", "_norm_node", "_norm_gain", "_norm_notch", "_cfg_get",
        "_remove_quiet", "_atomic_write", "_read_shadow_hash", "_crypt_verify", "_verify_root_password",
        "_root_backend_available", "_pw_stamp", "_is_lan", "_sd_notify", "_http_responsive", "_ulaw_byte",
        "_samples", "ulaw_encode", "frame_db", "tune_value", "apply_gain", "fade_out", "fade_in", "peak_db",
        "_hp_section", "_notch_section", "paced_loop", "udp_socket", "AmiRefused", "_squash",
        "_is_node_name", "_find_stanza", "_strip_comment", "_backup_rpt", "_write_rpt", "_write_failed",
        "allmon_follow", "_changed", "_reset_installed", "disconnect_all_status", "_reset_step",
        "_reset_bg", "quick_links", "pi_read_temp", "pi_read_throttled", "pi_flags", "pi_sample", "pi_loop",
        "pi_snapshot", "iax_bindport", "ast_cli_fast", "ast_cli", "ilink", "rpt_links",
        "_lstats_invalidate", "_file_key", "_label", "_server_key", "_mode_of", "_mode_safe", "_clean_tg",
        "dstar_tune_str", "_norm_m17_fav", "_norm_gain_opt", "_norm_fav", "_norm_net", "nets_public",
        "fav_target", "fav_name", "_fav_section", "_fav_gain_tail", "_fav_line", "parse_fav_conf",
        "dashboard_conf", "main_node", "_write_fav_doc", "fav_doc", "fav_load", "nets_load",
        "favcfg", "nets_save", "nets_import", "_norm_callsign", "digital_save", "_ini_read", "_ports_of",
        "bridge_nodes", "callsign_now", "port_open", "port_open_cached", "_read_local_key", "local_key",
        "dash_call", "_connect_node", "m17_current", "_has_m17", "nc_running", "dvs_path", "dvs",
        "_svc_active", "_gateway_up", "service_states", "_linked", "_solo_load", "_m17_ini_text",
        "_m17_park", "_m17_present", "m17_lookup", "is_private", "perm_links", "drop_link", "_leave",
        "_busy", "_guard_owner", "_guard_drop", "guard_loop", "_hide", "_nc_old", "nc_dvs_current",
        "nc_dvs_target", "_has_dvs", "solo_disconnect", "solo_status", "digital_info", "wait_link",
        "_link_outcome", "_set_active", "_clear_active", "_fav_at", "fav_disconnect",
        "_fav_disconnect_impl", "_still_linked", "drop_peers", "_host_url", "_list_text", "_ysf_rows",
        "_tg_host_rows", "_stfu_rows", "_dstar_rows", "_m17_rows", "_tune_paths", "tune_list",
        "_astdb_rows", "_echodb_rows", "_tune_fav", "_tune_connect_impl", "tune_connect", "tune_disconnect",
        "_tune_disconnect_impl", "tuned_text", "_dvs_label", "astdb_name", "svx_events", "_svx_ready",
        "_svx_send", "_svx_saved_rows", "_zello_env_words", "_zello_env", "zello_text", "zello_now", "_zello_saved_rows", "_zello_sd_quote",
        "_zello_set_channel", "_zello_link_bridge", "zello_connect", "zello_release", "_svx_link_bridge", "svx_release", "svx_text", "svx_now",
        "_bridge_tune", "_default_tune_mode", "tuned_now", "_has_line", "Server", "_write_launcher",
        "_remove_launcher_if_unused", "_systemctl", "_replace_link", "setup_pending", "setup_mark",
        "_print_digital", "KeyLog", "keyup_kind", "echolink_call", "local_keyups", "RxClips")),
    ("sysmon", "44helper", (
        "_cfgr_managed_mask", "_cfgr_id_parse", "_cfgr_id_render", "_cfgr_setcall_new", "_cfgr_setcall_file",
        "_cfgr_set_callsign_value")),
    ("dmrgate", "lastheard", (
        "log_event", "_verify_root_password", "_pw_stamp", "_auth_warn", "_issue_session",
        "_check_session", "_revoke_all_sessions", "_lockout_remaining", "_record_failure", "_record_success",
        "_is_lan", "SettingsError", "settings_set_aside", "write_settings", "render_page", "Server",
        "Handler.log_message", "Handler._peer", "Handler._proxied", "Handler._wan", "Handler._ip",
        "Handler._secure", "Handler._tokens", "Handler._cookie", "Handler._head", "Handler._zipped",
        "Handler._read_json", "Handler.do_GET", "Handler.do_POST", "Handler.get_page", "Handler.get_health",
        "_write_launcher", "_systemctl", "_replace_link", "install_service",
        "_deepcopy", "low_bw", "pace", "echo_node", "own_tgs", "split_list", "kerchunk", "ActiveFeed", "Callers",
        "Hub._keep", "Hub._passes", "Hub.wants_air", "Hub.ingest_air", "Hub.ingest", "Hub.ingest_many", "Hub._mark",
        "Hub._stale", "Hub.sweep_live", "Hub.set_status", "unzip_body", "http_get_text", "WSClosed", "WSClient", "Feed",
        "_int", "_ct", "bm_row", "decode_payload", "_strip_tags", "_first_digits", "_pick", "parse_time", "generic_row",
        "SocketIOFeed", "no_unknown", "tgif_row", "TgifFeed", "_Tables", "head_field", "parse_html", "table_records",
        "HtmlTableFeed", "_Rows", "fdmr_parse", "_is_date", "_is_clock", "fdmr_rows", "fdmr_active", "fdmr_log_line",
        "fdmr_inflate", "fdmr_ws_urls", "zone_of", "FdmrFeed", "hu_records", "HamUnitedFeed", "friendly", "_srv_host",
        "net_group", "group_feed", "nc_network", "start_feeds", "apply_settings")),
    ("dmrgate", "nodetalker", (
        "_read_cpu_times", "pi_read_temp", "pi_read_throttled", "pi_flags", "_label", "_server_key", "_mode_of",
        "_clean_tg", "dstar_tune_str", "_norm_m17_fav", "_norm_gain", "_norm_gain_opt", "_norm_fav",
        "_norm_fav_core", "_norm_net", "nets_public", "fav_target", "fav_name", "parse_fav_conf")),
    ("dmrgate", "nodemon", (
        "system_power",)),
    ("dmrgate", "sysmon_pi02w", (
        "_hc_meminfo",)),
    ("dmrgate", "instmon", (
        "_get_boot_disk", "ensure_dirs", "safe_join", "_file_sha256_uncached", "compare_before_write", "_pref_encode",
        "_pref_decode", "_pref_load", "_pref_save", "_locks_read", "lib_locked", "lib_lock_set", "_locked_msg",
        "_stage_library_file", "_scan_file_header_uncached", "_scan_header_text", "_file_meta", "file_sha256",
        "read_installed_version", "script_has_self_install", "check_python_syntax", "human_size", "_version_sort_key",
        "_gh_rate_note", "gh_link_slow", "gh_link_note", "GhRejected", "_gh_kind_for_name", "_git_blob_id", "_gh_local_blob_id", "channel_get",
        "_gh_entry_url", "_gh_stable_cands", "_GhRetry", "_GhBadGzip", "_gh_gunzip", "_gh_conn_pool", "_GhReply",
        "_gh_open", "_gh_part_key", "_gh_part_drop", "_gh_part_meta", "_gh_part_load", "_gh_part_append",
        "_gh_part_prune", "_gh_fetch_once", "_gh_fetch_https_core", "_gh_fetch_https", "_gh_file_url",
        "_gh_parse_listing", "_gh_variant", "_gh_local_files", "_gh_versions_load", "_gh_version_store",
        "_gh_version_of", "_gh_version_known", "_xfer_begin", "_xfer_bytes", "_xfer_finish", "_xfer_speed",
        "_xfer_snapshot", "_xfer_for", "_gh_compare", "_gh_collect_full", "_gh_progress", "_gh_is_stall",
        "_gh_is_network_error", "stage_installed_copy_if_missing")),
    ("dmrgate", "wifimon", (
        "_job_log",)),
    ("dmrgate", "44helper", (
        "_bt_uptime", "_apt_bytes", "_apt_size_text", "_apt_bar", "_AptProgress")),
    ("dmrgate", "termon", (
        "_proc_table",)),
    ("dmrgate", "kindleflasher", (
        "read_sys",)),
)
KT_SRC = "app/src/main/java/io/github/kd8pgk/"
KT_COPIES = (
    ("nulldownloader-android/" + KT_SRC + "nulldownloader/Slow.kt", "nullbrowser-android/" + KT_SRC + "nullbrowser/Slow.kt"),
    ("nulldownloader-android/" + KT_SRC + "nulldownloader/MiniJson.kt", "nullbrowser-android/" + KT_SRC + "nullbrowser/MiniJson.kt"),
    ("nulldownloader-android/" + KT_SRC + "nulldownloader/Signer.kt", "nullbrowser-android/" + KT_SRC + "nullbrowser/Signer.kt"),
    ("nullreader-android/" + KT_SRC + "nullreader/MiniJson.kt", "nullbrowser-android/" + KT_SRC + "nullbrowser/MiniJson.kt"),
    ("nulldownloader-android/" + KT_SRC + "nulldownloader/Gate.kt", "nullbrowser-android/" + KT_SRC + "nullbrowser/Gate.kt"),
    ("nulldownloader-android/" + KT_SRC + "nulldownloader/Chrome.kt", "nullbrowser-android/" + KT_SRC + "nullbrowser/Chrome.kt"),
    ("nullreader-android/" + KT_SRC + "nullreader/Chrome.kt", "nullbrowser-android/" + KT_SRC + "nullbrowser/Chrome.kt"),
    ("nullreader-android/" + KT_SRC + "nullreader/ClipWipe.kt", "nulldownloader-android/" + KT_SRC + "nulldownloader/ClipWipe.kt"),
    ("nullreader-android/" + KT_SRC + "nullreader/SafeFile.kt", "nulldownloader-android/" + KT_SRC + "nulldownloader/SafeFile.kt"),
    ("nullreader-android/" + KT_SRC + "nullreader/Bytes.kt", "nulldownloader-android/" + KT_SRC + "nulldownloader/Bytes.kt"),
    ("nullbrowser-android/" + KT_SRC + "nullbrowser/Bytes.kt", "nulldownloader-android/" + KT_SRC + "nulldownloader/Bytes.kt"),
    ("nullreader-android/" + KT_SRC + "nullreader/ClosedProvider.kt", "nulldownloader-android/" + KT_SRC + "nulldownloader/ClosedProvider.kt"),
    ("nullreader-reflow-android/" + KT_SRC + "nullreader/reflow/ClosedProvider.kt", "nulldownloader-android/" + KT_SRC + "nulldownloader/ClosedProvider.kt"),
    ("dmrgate-android/" + KT_SRC + "dmrgate/SplashActivity.kt", "lastheard-android/" + KT_SRC + "lastheard/SplashActivity.kt"),
    ("dmrgate-android/" + KT_SRC + "dmrgate/NodesActivity.kt", "lastheard-android/" + KT_SRC + "lastheard/NodesActivity.kt"),
    ("dmrgate-android/" + KT_SRC + "dmrgate/Node.kt", "lastheard-android/" + KT_SRC + "lastheard/Node.kt"),
)
KT_OWN = {"dmrgate-android/" + KT_SRC + "dmrgate/Node.kt": (('PREFS = "dmrgate"', 'PREFS = "lastheard"'), ("DEFAULT_PORT = 8988", "DEFAULT_PORT = 8992"))}
FILE_COPIES = (
    ("nullreader-reflow-android/app/src/main/assets/engine/reflow.js", "nullreader/ui/reflow.js"),
    ("nullreader-reflow-android/app/src/main/assets/pdfjs/MANIFEST.json", "nullreader/ui/vendor/pdfjs/MANIFEST.json"),
    ("nullreader/ui/chrome.js", "nulldownloader/ui/chrome.js"),
    ("nullreader/ui/chrome.css", "nulldownloader/ui/chrome.css"),
    ("nullbrowser/ui/chrome.js", "nulldownloader/ui/chrome.js"),
    ("nullbrowser/ui/chrome.css", "nulldownloader/ui/chrome.css"),
    ("dmrgate-android/app/src/main/res/layout/activity_nodes.xml", "lastheard-android/app/src/main/res/layout/activity_nodes.xml"),
    ("dmrgate-android/app/src/main/res/layout/activity_splash.xml", "lastheard-android/app/src/main/res/layout/activity_splash.xml"),
    ("dmrgate-android/app/src/main/res/layout/activity_viewer.xml", "lastheard-android/app/src/main/res/layout/activity_viewer.xml"),
    ("dmrgate-android/app/src/main/res/layout/dialog_node.xml", "lastheard-android/app/src/main/res/layout/dialog_node.xml"),
    ("dmrgate-android/app/src/main/res/layout/row_node.xml", "lastheard-android/app/src/main/res/layout/row_node.xml"),
    ("dmrgate-android/app/src/main/res/values/colors.xml", "lastheard-android/app/src/main/res/values/colors.xml"),
    ("dmrgate-android/app/src/main/res/xml/network_security_config.xml", "lastheard-android/app/src/main/res/xml/network_security_config.xml"),
    ("dmrgate-android/app/src/main/res/xml/data_extraction_rules.xml", "lastheard-android/app/src/main/res/xml/data_extraction_rules.xml"),
)
JS_TOP_RE = re.compile(r"^(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(|^const\s+([A-Za-z_$][\w$]*)\s*=")
CODING_RE = re.compile(r"^#.*coding[:=]")
SH_TITLE_RE = re.compile(r"^#\s*\S+\.sh\s+v\S+")
JS_FUNC_RE = re.compile(r"(\(\s*(?:async\s+)?)?\bfunction\s+([A-Za-z_][\w]*)\s*\(")
BUILT_NAME_RE = re.compile(r"\{[A-Za-z_]+\}([A-Za-z_]\w*)\(")
WORD_RE = re.compile(r"[A-Za-z_$][\w$]*")
HEREDOC_RE = re.compile(r"<<-?\s*['\"]?([A-Za-z_]\w*)['\"]?")
DOCS_SRC = "docs/src"

errors = []
notes = []


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def fail(msg):
    errors.append(msg)


def git(*args, check=True):
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


def show(rev, path):
    r = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True)
    if r.returncode != 0:
        return None
    return r.stdout.decode("utf-8", errors="replace")


def parse_tool(name):
    m = TOOL_RE.match(os.path.basename(name))
    if not m or "/" in name:
        return None
    return m.group("stem"), tuple(int(p) for p in m.group("ver").split("_")), m.group("ext")


def split_version(v):
    core, _, suffix = v.partition("-")
    try:
        return tuple(int(p) for p in core.split(".")), suffix
    except ValueError:
        return None, suffix


def file_version(text, ext):
    m = (PY_VERSION_RE if ext == "py" else SH_VERSION_RE).search(text)
    return m.group(1) if m else None


def load_aliases(rev):
    text = show(rev, "channels/rules.json")
    if text is None:
        return {}
    try:
        return json.loads(text).get("aliases", {})
    except ValueError:
        return {}


class _Strip(ast.NodeTransformer):
    def visit_Constant(self, node):
        if isinstance(node.value, (str, bytes)):
            return ast.copy_location(ast.Constant(value=type(node.value)()), node)
        return node


def py_shape(text):
    return ast.dump(_Strip().visit(ast.parse(text)), include_attributes=False)


def sh_shape(text):
    lines = [ln for ln in text.splitlines() if not SH_VERSION_RE.match(ln)]
    body = "\n".join(lines)
    body = re.sub(r'"(?:\\.|[^"\\])*"', '""', body)
    body = re.sub(r"'[^']*'", "''", body)
    return body


def module_strings(tree):
    env = {}

    def ev(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name):
            return env.get(node.id)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            a, b = ev(node.left), ev(node.right)
            return a + b if a is not None and b is not None else None
        return None

    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            v = ev(node.value)
            if v is not None:
                env[node.targets[0].id] = v
    return env


def page_scripts(text):
    tree = ast.parse(text)
    env = module_strings(tree)
    sources = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "<script" in node.value:
            sources.append((node.lineno, node.value))
        elif isinstance(node, ast.JoinedStr):
            parts = []
            for v in node.values:
                if isinstance(v, ast.Constant):
                    parts.append(v.value)
                elif isinstance(v.value, ast.Name) and v.value.id in env:
                    parts.append(env[v.value.id])
                else:
                    parts.append("null")
            s = "".join(parts)
            if "<script" in s:
                sources.append((node.lineno, s))
    for name, value in env.items():
        if "<script" in value:
            sources.append((0, value))
    seen = set()
    for name, value in env.items():
        if JS_NAME_RE.match(name) and not PAGE_RE.search(value) and value.strip():
            seen.add(value)
            yield 0, value, False
    for lineno, src in sources:
        if not PAGE_RE.search(src):
            continue
        for m in SCRIPT_RE.finditer(src):
            attrs = m.group("attrs").lower()
            if "src=" in attrs:
                continue
            t = re.search(r"type\s*=\s*[\"']?([^\"'\s>]+)", attrs)
            if t and t.group(1) not in ("text/javascript", "module", "application/javascript"):
                continue
            body = m.group("body")
            if not body.strip() or body in seen or PLACEHOLDER_RE.match(body):
                continue
            seen.add(body)
            yield lineno, body, (t and t.group(1) == "module")


def check_python(path, text):
    try:
        compile(text, path, "exec")
    except SyntaxError as e:
        fail(f"{path}: does not compile: {e}")
        return False
    r = subprocess.run([sys.executable, "-m", "pyflakes", path], capture_output=True, text=True)
    if r.returncode != 0:
        out = (r.stdout + r.stderr).strip()
        if "No module named pyflakes" in out:
            fail("pyflakes is not installed (pip install pyflakes)")
        else:
            fail(f"{path}: pyflakes:\n{out}")
    check_no_comments(path, text)
    return True


def check_no_comments(path, text):
    try:
        toks = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, SyntaxError):
        return
    for t in toks:
        if t.type != tokenize.COMMENT:
            continue
        line = t.start[0]
        if line == 1 and t.string.startswith("#!"):
            continue
        if line <= 2 and CODING_RE.match(t.string):
            continue
        fail(f"{path}: line {line} has a comment; scripts carry no comments (CLAUDE.md)")
        break
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                where = getattr(node, "name", "the module")
                fail(f"{path}: {where} has a docstring; scripts carry no docstrings (CLAUDE.md)")
                return


def note_unused_page_functions(path, text):
    words = {}
    for w in WORD_RE.findall(text):
        words[w] = words.get(w, 0) + 1
    built = set(BUILT_NAME_RE.findall(text))
    unused = []
    for m in JS_FUNC_RE.finditer(text):
        if m.group(1):
            continue
        name = m.group(2)
        if words.get(name, 0) > 1 or any(name.endswith(b) for b in built):
            continue
        unused.append(name)
    if unused:
        notes.append(f"{path}: page function(s) defined and never named: {', '.join(sorted(set(unused)))}")


def note_docs_naming(old_path):
    name = os.path.basename(old_path)
    hits = []
    for root, _dirs, files in os.walk(DOCS_SRC):
        for f in files:
            if not f.endswith(".html"):
                continue
            p = os.path.join(root, f)
            try:
                if name in read(p):
                    hits.append(p)
            except OSError:
                continue
    if hits:
        notes.append(f"{name} was replaced; these docs still name it, so recheck them: {', '.join(sorted(hits))}")


def check_page_js(path, text):
    for lineno, body, is_module in page_scripts(text):
        with tempfile.NamedTemporaryFile("w", suffix=".mjs" if is_module else ".js", delete=False) as f:
            f.write(body)
            tmp = f.name
        try:
            r = subprocess.run(["node", "--check", tmp], capture_output=True, text=True)
        except FileNotFoundError:
            fail("node is not installed, so page JavaScript could not be checked")
            return
        finally:
            os.unlink(tmp)
        if r.returncode != 0:
            msg = (r.stderr or r.stdout).strip().replace(tmp, f"{path}<script near line {lineno}>")
            fail(f"{path}: page JavaScript does not parse:\n{msg}")


def check_shell(path):
    r = subprocess.run(["bash", "-n", path], capture_output=True, text=True)
    if r.returncode != 0:
        fail(f"{path}: bash -n:\n{r.stderr.strip()}")
    check_shell_comments(path, read(path))
    try:
        r = subprocess.run(["shellcheck", "-S", "error", path], capture_output=True, text=True)
    except FileNotFoundError:
        if os.environ.get("ASL_REQUIRE_SHELLCHECK") == "1":
            fail("shellcheck is not installed, so shell scripts could not be checked")
        else:
            notes.append(f"{path}: shellcheck is not installed here; CI runs it")
        return
    if r.returncode != 0:
        fail(f"{path}: shellcheck -S error:\n{(r.stdout + r.stderr).strip()}")


def check_shell_comments(path, text):
    end = None
    for n, line in enumerate(text.splitlines(), 1):
        if end is not None:
            if line.strip() == end:
                end = None
            continue
        m = HEREDOC_RE.search(line)
        if m and not line.lstrip().startswith("#"):
            end = m.group(1)
        if not line.lstrip().startswith("#"):
            continue
        if n == 1 and line.startswith("#!"):
            continue
        if n <= 3 and SH_TITLE_RE.match(line):
            continue
        fail(f"{path}: line {n} has a comment; shell scripts keep only the shebang and title line (CLAUDE.md)")
        return


SHARED_LOOK_TOOLS = {"nodecontrol", "nodecontrol_pi02w", "sysmon", "sysmon_pi02w", "instmon", "44helper", "wifimon", "pibrary", "routerflasher", "kindleflasher", "lastheard", "dmrgate"}
SHARED_LOOK_LINES = (
    '@font-face{font-family:"Readex Pro";',
    '--sans:"Readex Pro",Arial,Helvetica,sans-serif;',
    '--mono:ui-monospace,Menlo,Consolas,"DejaVu Sans Mono",monospace;',
    "--fs-xs:.66rem;--fs-sm:.72rem;--fs-base:.8rem;--fs-md:.9rem;--fs-lg:1rem;--fs-logo:1.21rem;",
    "--amber:#ffd040;--amber-dim:#6b4800;",
    "textarea,pre,code{font-family:var(--mono)!important}",
)


SHARED_LOGIN_OLD = (
    "#login-screen,#login{flex-direction:column;gap:18px;padding:40px 16px 56px}",
    ".welcome{font-size:1.1rem;font-weight:700;color:var(--text-bright);letter-spacing:.02em;text-wrap:balance;max-width:44ch}",
    ".welcome b{color:var(--amber);font-weight:700;text-shadow:0 0 12px rgba(255,208,64,.5)}",
    ".splash-license{position:absolute;left:0;right:0;bottom:14px;text-align:center;font-size:var(--fs-xs);letter-spacing:.04em;color:var(--muted)}",
    ".splash-license a{color:var(--blue)}",
    '<div class="welcome">Welcome to the <b>KD8PGK</b> ',
    '<div class="splash-license">',
    ' · <a href="https://creativecommons.org/licenses/by-nc/4.0/" target="_blank" rel="noopener">CC BY-NC 4.0</a></div>',
)
SHARED_LOGIN_NEW = (
    'class="lg-screen',
    '<h2 class="lg-title">',
    'class="lg-in"',
    'class="lg-btn"',
    '<div class="lg-license">',
    ' · <a href="https://creativecommons.org/licenses/by-nc/4.0/" target="_blank" rel="noopener">CC BY-NC 4.0</a></div>',
)


def check_shared_look(path, text):
    login = SHARED_LOGIN_NEW if "def login_ui_html(" in text else SHARED_LOGIN_OLD
    missing = [s for s in SHARED_LOOK_LINES + login if s not in text]
    if missing:
        fail(f"{path}: not on the shared Node Control look (missing {missing[0]!r}"
             f"{f' and {len(missing) - 1} more' if len(missing) > 1 else ''})")


SHARED_FILE = "shared/confio.py"


def top_functions(text, names=None):
    tree = ast.parse(text)
    return {n.name: ast.get_source_segment(text, n) for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and (names is None or n.name in names)}


def copy_units(text, names):
    out = top_functions(text, names)
    for cls in ast.parse(text).body:
        if isinstance(cls, ast.ClassDef):
            out.update({f"{cls.name}.{n.name}": ast.get_source_segment(text, n) for n in cls.body
                        if isinstance(n, ast.FunctionDef) and f"{cls.name}.{n.name}" in names})
    return out


def check_shared_code(rev, head_tools):
    ref = show(rev, SHARED_FILE)
    if ref is None:
        return
    try:
        tree = ast.parse(ref)
        funcs = top_functions(ref)
        used_by = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                       and any(isinstance(t, ast.Name) and t.id == "USED_BY" for t in n.targets))
    except (SyntaxError, StopIteration, ValueError) as e:
        fail(f"{SHARED_FILE}: cannot read USED_BY and its functions ({e})")
        return
    shared = set(used_by)
    found = {}

    def tool_functions(path):
        if path not in found:
            try:
                found[path] = top_functions(show(rev, path) or "", shared)
            except SyntaxError:
                found[path] = None
        return found[path]

    for name, stems in used_by.items():
        if name not in funcs:
            fail(f"{SHARED_FILE}: USED_BY names {name}, but the file does not define it")
            continue
        for stem in stems:
            for path in head_tools.get(stem, []):
                have = tool_functions(path)
                if have is None:
                    continue
                got = have.get(name)
                if got is None:
                    fail(f"{path}: must carry {name} from {SHARED_FILE}")
                elif got != funcs[name]:
                    fail(f"{path}: {name} differs from {SHARED_FILE}; copy it unchanged")


def cosmetic_after(vt, prev):
    return len(vt) == 4 and vt[:3] == prev[:3] and vt[3] > (prev[3] if len(prev) == 4 else 0)


def cosmetic_next(vt, prev):
    return len(vt) == 4 and vt[:3] == prev[:3] and vt[3] == (prev[3] + 1 if len(prev) == 4 else 1)


def check_changelog(stem, name, version):
    path = f"changelogs/{stem}.md"
    if not os.path.isfile(path):
        fail(f"{name}: {path} is missing")
        return
    text = read(path)
    cur = next((ln for ln in text.splitlines() if ln.startswith("Current file:")), "")
    if f"`{name}`" not in cur:
        fail(f"{path}: the 'Current file' line does not name `{name}`")
    head = next((ln for ln in text.splitlines() if ln.startswith("## ")), "")
    if version not in head.split():
        fail(f"{path}: the top entry is '{head}', not {version}")


def check_android_app(base, paths, android_dir, gradle_path, log_path):
    if not any(p.startswith(android_dir) for p in paths):
        return
    m = ANDROID_VERSION_RE.search(read(gradle_path) if os.path.isfile(gradle_path) else "")
    if not m:
        fail(f"{gradle_path}: no 'val appVersion = \"X.Y.Z\"' line found")
        return
    version = m.group(1)
    vt, suffix = split_version(version)
    if vt is None or suffix or len(vt) != 3:
        fail(f"{gradle_path}: appVersion '{version}' must be X.Y.Z")
        return
    om = ANDROID_VERSION_RE.search(show(base, gradle_path) or "")
    if om:
        ot, _ = split_version(om.group(1))
        if ot is not None and vt <= ot:
            fail(f"{gradle_path}: {android_dir} changed but appVersion {version} is not newer than {om.group(1)}")
    if not os.path.isfile(log_path):
        fail(f"{android_dir}: {log_path} is missing")
        return
    lines = read(log_path).splitlines()
    cur = next((ln for ln in lines if ln.startswith("Current version:")), "")
    if f"`{version}`" not in cur:
        fail(f"{log_path}: the 'Current version' line does not name `{version}`")
    head = next((ln for ln in lines if ln.startswith("## ")), "")
    if version not in head.split():
        fail(f"{log_path}: the top entry is '{head}', not {version}")


JS_PREV_REGEX = set("(,=:[!&|?{};+-*%<>~^")
JS_REGEX_WORDS = {"return", "typeof", "case", "delete", "void", "throw", "in", "of", "new", "else", "do"}


def js_comment_lines(text):
    n = len(text)
    lines = []
    state = {"line": 1}

    def newlines(a, b):
        state["line"] += text.count("\n", a, b)

    def skip_string(i, q):
        j = i + 1
        while j < n and text[j] != q:
            j += 2 if text[j] == "\\" else 1
        newlines(i, min(j, n))
        return min(j + 1, n)

    def skip_regex(i):
        j = i + 1
        in_class = False
        while j < n and text[j] != "\n":
            c = text[j]
            if c == "\\":
                j += 2
                continue
            if c == "[":
                in_class = True
            elif c == "]":
                in_class = False
            elif c == "/" and not in_class:
                break
            j += 1
        j += 1
        while j < n and (text[j].isalpha()):
            j += 1
        return min(j, n)

    def skip_template(i):
        j = i + 1
        while j < n and text[j] != "`":
            if text[j] == "\\":
                j += 2
            elif text[j] == "$" and j + 1 < n and text[j + 1] == "{":
                j = scan(j + 2, True)
            else:
                if text[j] == "\n":
                    state["line"] += 1
                j += 1
        return min(j + 1, n)

    def scan(i, until_brace):
        depth = 0
        prev = ""
        word = ""
        while i < n:
            c = text[i]
            if c == "\n":
                state["line"] += 1
                i += 1
                continue
            if c in " \t\r":
                i += 1
                continue
            if c == "/" and i + 1 < n and text[i + 1] == "/":
                lines.append(state["line"])
                while i < n and text[i] != "\n":
                    i += 1
                continue
            if c == "/" and i + 1 < n and text[i + 1] == "*":
                lines.append(state["line"])
                end = text.find("*/", i + 2)
                end = n if end < 0 else end + 2
                newlines(i, end)
                i = end
                continue
            if c in "\"'":
                i = skip_string(i, c)
                prev, word = '"', ""
                continue
            if c == "`":
                i = skip_template(i)
                prev, word = '"', ""
                continue
            if c == "/":
                if prev == "" or prev in JS_PREV_REGEX or word in JS_REGEX_WORDS:
                    i = skip_regex(i)
                    prev, word = '"', ""
                else:
                    i += 1
                    prev, word = c, ""
                continue
            if c.isalnum() or c in "_$":
                word = word + c if (prev == "w") else c
                prev = "w"
                i += 1
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                if until_brace and depth == 0:
                    return i + 1
                depth -= 1
            prev, word = c, ""
            i += 1
        return i

    scan(0, False)
    return lines


DESKTOP_STYLE = "desktop/ui/style.css"
NULLBROWSER_STYLE = "nullbrowser/ui/style.css"
DOWNLOADER_STYLE = "nulldownloader/ui/style.css"
NULLREADER_STYLE = "nullreader/ui/style.css"


def check_desktop_look(path, text):
    missing = [s for s in SHARED_LOOK_LINES if s not in text]
    if missing:
        fail(f"{path}: not on the shared Node Control look (missing {missing[0]!r}"
             f"{f' and {len(missing) - 1} more' if len(missing) > 1 else ''})")


def check_desktop_comments(path, text):
    if path.endswith(".js"):
        lines = js_comment_lines(text)
    elif path.endswith(".css"):
        lines = [text.count("\n", 0, m.start()) + 1 for m in re.finditer(r"/\*", text)]
    else:
        lines = [text.count("\n", 0, m.start()) + 1 for m in re.finditer(r"<!--", text)]
    if lines:
        fail(f"{path}: line {lines[0]} has a comment; {path.split('/')[0]}/ files carry no comments (CLAUDE.md)")


def check_js_app(base, paths, folder, package, log):
    if not any(p.startswith(folder) for p in paths):
        return
    m = DESKTOP_VERSION_RE.search(read(package) if os.path.isfile(package) else "")
    if not m:
        fail(f'{package}: no "version": "X.Y.Z" line found')
        return
    version = m.group(1)
    vt, suffix = split_version(version)
    if vt is None or suffix or len(vt) != 3:
        fail(f"{package}: version '{version}' must be X.Y.Z")
        return
    om = DESKTOP_VERSION_RE.search(show(base, package) or "")
    if om:
        ot, _ = split_version(om.group(1))
        if ot is not None and vt <= ot:
            fail(f"{package}: {folder} changed but version {version} is not newer than {om.group(1)}")
    if not os.path.isfile(log):
        fail(f"{folder}: {log} is missing")
        return
    lines = read(log).splitlines()
    cur = next((ln for ln in lines if ln.startswith("Current version:")), "")
    if f"`{version}`" not in cur:
        fail(f"{log}: the 'Current version' line does not name `{version}`")
    head = next((ln for ln in lines if ln.startswith("## ")), "")
    if version not in head.split():
        fail(f"{log}: the top entry is '{head}', not {version}")


def check_desktop(base, paths):
    check_js_app(base, paths, DESKTOP_DIR, DESKTOP_PACKAGE, DESKTOP_LOG)


def check_nullbrowser(base, paths):
    check_js_app(base, paths, NULLBROWSER_DIR, NULLBROWSER_PACKAGE, NULLBROWSER_LOG)


def check_downloader(base, paths):
    check_js_app(base, paths, DOWNLOADER_DIR, DOWNLOADER_PACKAGE, DOWNLOADER_LOG)


def check_nullreader(base, paths):
    check_js_app(base, paths, NULLREADER_DIR, NULLREADER_PACKAGE, NULLREADER_LOG)


def js_top_blocks(text):
    lines = text.split("\n")
    out = {}
    i = 0
    while i < len(lines):
        m = JS_TOP_RE.match(lines[i])
        if not m:
            i += 1
            continue
        name = m.group(1) or m.group(2)
        j = i
        if not (m.group(2) and lines[i].rstrip().endswith(";")):
            while j + 1 < len(lines) and not re.match(r"^[}\]]", lines[j]):
                j += 1
        out.setdefault(name, "\n".join(lines[i:j + 1]))
        i = j + 1
    return out


def check_py_copies(rev, head_tools):
    for copy, ref, names in PY_COPIES:
        for ref_path in head_tools.get(ref, [])[-1:]:
            try:
                theirs = copy_units(show(rev, ref_path) or "", names)
            except SyntaxError:
                continue
            for path in head_tools.get(copy, []):
                try:
                    mine = copy_units(show(rev, path) or "", names)
                except SyntaxError:
                    continue
                for name in names:
                    if name not in theirs:
                        if name in mine:
                            fail(f"{ref_path}: no longer has {name}; update PY_COPIES in ci/check_repo.py")
                    elif mine.get(name) != theirs[name]:
                        fail(f"{path}: {name} differs from {ref_path}; the copy is kept exact, so change both (CLAUDE.md)")


def check_js_copies():
    for copy, ref, names in JS_COPIES:
        if not (os.path.isfile(copy) and os.path.isfile(ref)):
            continue
        mine = js_top_blocks(read(copy))
        theirs = js_top_blocks(read(ref))
        for name in names:
            if name not in theirs:
                fail(f"{copy}: {ref} no longer has {name}; update the copy list in ci/check_repo.py")
            elif mine.get(name) != theirs[name]:
                fail(f"{copy}: {name} differs from {ref}; the copy is kept exact, so change both (CLAUDE.md)")


def kt_body(text):
    return "\n".join(ln for ln in text.split("\n") if not ln.startswith("package "))


def check_file_copies():
    for copy, ref in FILE_COPIES:
        if not (os.path.isfile(copy) and os.path.isfile(ref)):
            continue
        if read(copy) != read(ref):
            fail(f"{copy}: differs from {ref}; the copy is kept exact, so change both (CLAUDE.md)")


def check_kt_copies():
    for copy, ref in KT_COPIES:
        if not (os.path.isfile(copy) and os.path.isfile(ref)):
            continue
        body = kt_body(read(copy))
        for own, theirs in KT_OWN.get(copy, ()):
            body = body.replace(own, theirs)
        if body != kt_body(read(ref)):
            fail(f"{copy}: differs from {ref} (apart from the package line); the copy is kept exact, so change both (CLAUDE.md)")


def check_launchers():
    texts = {}
    for name in sorted(os.listdir(".")):
        if not name.endswith(".py") or not os.path.isfile(name):
            continue
        try:
            tree = ast.parse(read(name))
        except SyntaxError:
            continue
        for node in tree.body:
            if (isinstance(node, ast.Assign) and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "_LAUNCHER_CODE"
                    and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)):
                texts[name] = node.value.value
    if len(set(texts.values())) > 1:
        groups = {}
        for name, t in texts.items():
            groups.setdefault(t, []).append(name)
        fail("the shared launcher text differs between files: "
             + " | ".join(", ".join(v) for v in groups.values()))


def check_channel_json(path):
    try:
        data = json.loads(read(path))
    except (OSError, ValueError) as e:
        fail(f"{path}: not valid JSON: {e}")
        return
    if path.endswith("overrides.json"):
        for key in ("hold", "hotfix"):
            val = data.get(key, {})
            if not isinstance(val, dict) or not all(
                    isinstance(k, str) and isinstance(v, list) and all(isinstance(x, str) for x in v)
                    for k, v in val.items()):
                fail(f"{path}: '{key}' must map a tool name to a list of version strings")
        extra = set(data) - {"hold", "hotfix"}
        if extra:
            fail(f"{path}: unknown keys {sorted(extra)}")
    else:
        for key, typ in (("lag", int), ("soak_days", (int, float)), ("fallback_days", (int, float)),
                         ("cosmetic_since", str), ("floors", dict), ("aliases", dict)):
            if not isinstance(data.get(key), typ):
                fail(f"{path}: '{key}' is missing or the wrong type")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--all", action="store_true", help="also check every script file, not only changed ones")
    args = ap.parse_args()

    base = git("merge-base", args.base, args.head).strip()
    diff = git("diff", "--name-status", "--no-renames", base, args.head)
    added, deleted, modified = [], [], []
    for line in diff.splitlines():
        status, _, path = line.partition("\t")
        {"A": added, "D": deleted, "M": modified}.get(status[:1], modified).append(path)

    aliases = load_aliases(args.head)
    canon = lambda s: aliases.get(s, s)

    base_tools = {}
    for path in git("ls-tree", "--name-only", base).splitlines():
        t = parse_tool(path)
        if t:
            base_tools.setdefault(canon(t[0]), []).append(path)

    head_tools = {}
    for path in git("ls-tree", "--name-only", args.head).splitlines():
        t = parse_tool(path)
        if t:
            head_tools.setdefault(canon(t[0]), []).append(path)
    for stem, files in head_tools.items():
        if len(files) > 1:
            fail(f"more than one file for tool '{stem}': {', '.join(sorted(files))}")

    for files in head_tools.values():
        for path in files:
            if parse_tool(path)[0] in SHARED_LOOK_TOOLS:
                check_shared_look(path, show(args.head, path))
    check_shared_code(args.head, head_tools)
    check_py_copies(args.head, head_tools)

    readme = read("README.md") if os.path.isfile("README.md") else ""
    changed = [p for p in added + modified if os.path.isfile(p)]
    if args.all:
        tracked = git("ls-files").splitlines()
        changed = sorted(set(changed) | {p for p in tracked if (p.endswith((".py", ".sh")) or (p.startswith(JS_APP_DIRS) and p.endswith((".js", ".css", ".html")))) and os.path.isfile(p)
                                          and not p.startswith(("android/", "docs/"))})

    for path in changed:
        text = read(path)
        if path.endswith(".py"):
            if check_python(path, text):
                check_page_js(path, text)
                if parse_tool(path):
                    note_unused_page_functions(path, text)
        elif path.endswith(".sh"):
            check_shell(path)
        elif path.startswith(JS_APP_DIRS) and "/node_modules/" not in path and "/dist/" not in path and path.endswith((".js", ".css", ".html")):
            check_desktop_comments(path, text)
            if path in (DESKTOP_STYLE, NULLBROWSER_STYLE, DOWNLOADER_STYLE, NULLREADER_STYLE):
                check_desktop_look(path, text)
        elif path.startswith("channels/") and path.endswith(".json"):
            if path == STABLE_FILE:
                fail(f"{STABLE_FILE} is written only by the promotion workflow; leave it out of pull requests")
            elif path in CHANNEL_FILES:
                check_channel_json(path)

    for path in modified:
        t = parse_tool(path)
        if not t:
            continue
        ext = t[2]
        text = read(path)
        old = show(base, path)
        version = file_version(text, ext)
        old_version = file_version(old, ext)
        vt, suffix = split_version(version or "")
        ovt, _ = split_version(old_version or "")
        if not vt or not ovt or not cosmetic_next(vt, ovt):
            fail(f"{path}: changed in place; only a cosmetic build may keep its file name, and its version "
                 f"must be the next four-part number after {old_version}; a release needs a new file name")
            continue
        if suffix != ("pi02w" if t[0].endswith("_pi02w") else ""):
            fail(f"{path}: version '{version}' has the wrong suffix for this tool")
        try:
            same = (py_shape(old) == py_shape(text)) if ext == "py" else (sh_shape(old) == sh_shape(text))
        except SyntaxError:
            same = False
        if not same:
            fail(f"{path}: changed in place but the code changed, not just text; make it a release with a new file name")
            continue
        check_changelog(t[0], path, version)
        notes.append(f"{path}: cosmetic build {version} (file name kept, only strings changed)")

    for path in added:
        t = parse_tool(path)
        if not t:
            continue
        stem, name_ver, ext = t
        stem_c = canon(stem)
        text = read(path)
        version = file_version(text, ext)
        if not version:
            fail(f"{path}: no VERSION / APP_VERSION / SCRIPT_VERSION (or .sh title line) found")
            continue
        vt, suffix = split_version(version)
        if vt is None:
            fail(f"{path}: version '{version}' is not numeric")
            continue
        if vt != name_ver and not cosmetic_after(vt, name_ver):
            fail(f"{path}: file name says {'.'.join(map(str, name_ver))}, the file says {version}")
        want_suffix = "pi02w" if stem.endswith("_pi02w") else ""
        if suffix != want_suffix:
            fail(f"{path}: version '{version}' must {'end in -pi02w' if want_suffix else 'have no suffix'}")
        if len(vt) not in (3, 4):
            fail(f"{path}: version '{version}' must have three parts (release) or four (cosmetic)")
        if f"`{path}`" not in readme and path not in readme:
            fail(f"README.md does not list {path}")
        check_changelog(stem, path, version)

        prev = [p for p in base_tools.get(stem_c, []) if p in deleted]
        prev_ver = None
        if prev:
            pt = parse_tool(prev[0])
            prev_ver = pt[1]
            if vt <= prev_ver:
                fail(f"{path}: version {version} is not newer than {prev[0]}")
        if len(vt) == 4:
            if not prev:
                fail(f"{path}: a cosmetic version (four parts) needs the previous file of the same tool")
                continue
            if not cosmetic_next(vt, prev_ver):
                fail(f"{path}: cosmetic {version} must follow {'.'.join(map(str, prev_ver))} "
                     f"as {'.'.join(map(str, prev_ver[:3]))}.{prev_ver[3] + 1 if len(prev_ver) == 4 else 1}")
            old = show(base, prev[0])
            try:
                same = (py_shape(old) == py_shape(text)) if ext == "py" else (sh_shape(old) == sh_shape(text))
            except SyntaxError:
                same = False
            if not same:
                fail(f"{path}: marked cosmetic (four parts) but the code changed, not just text; "
                     f"make it a release ({'.'.join(map(str, prev_ver[:2]))}.{prev_ver[2] + 1})")
            else:
                notes.append(f"{path}: cosmetic check passed (only strings changed)")

    for path in deleted:
        t = parse_tool(path)
        if t and not head_tools.get(canon(t[0])):
            notes.append(f"{path}: tool '{canon(t[0])}' removed")
        if t:
            note_docs_naming(path)

    check_launchers()
    check_android_app(base, added + modified + deleted, ANDROID_DIR, ANDROID_GRADLE, ANDROID_LOG)
    check_android_app(base, added + modified + deleted, NULLBROWSER_ANDROID_DIR, NULLBROWSER_ANDROID_GRADLE, NULLBROWSER_ANDROID_LOG)
    check_android_app(base, added + modified + deleted, NULLDOWNLOADER_ANDROID_DIR, NULLDOWNLOADER_ANDROID_GRADLE, NULLDOWNLOADER_ANDROID_LOG)
    check_android_app(base, added + modified + deleted, NULLREADER_ANDROID_DIR, NULLREADER_ANDROID_GRADLE, NULLREADER_ANDROID_LOG)
    check_android_app(base, added + modified + deleted, NULLREADER_REFLOW_DIR, NULLREADER_REFLOW_GRADLE, NULLREADER_REFLOW_LOG)
    check_android_app(base, added + modified + deleted, LASTHEARD_ANDROID_DIR, LASTHEARD_ANDROID_GRADLE, LASTHEARD_ANDROID_LOG)
    check_android_app(base, added + modified + deleted, DMRGATE_ANDROID_DIR, DMRGATE_ANDROID_GRADLE, DMRGATE_ANDROID_LOG)
    check_desktop(base, [p for p in added + modified + deleted if not p.startswith("desktop/node_modules/")])
    check_nullbrowser(base, [p for p in added + modified + deleted if not p.startswith("nullbrowser/node_modules/")])
    check_downloader(base, [p for p in added + modified + deleted if not p.startswith("nulldownloader/node_modules/")])
    check_nullreader(base, [p for p in added + modified + deleted if not p.startswith("nullreader/node_modules/")])
    check_js_copies()
    check_kt_copies()
    check_file_copies()

    for n in notes:
        print(f"note: {n}")
    if errors:
        print(f"\n{len(errors)} problem(s):")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"OK: {len(changed)} changed file(s) checked against {base[:10]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
