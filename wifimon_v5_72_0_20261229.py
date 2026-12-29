#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import base64
import configparser
import ctypes
import ctypes.util
import getpass
import hashlib
import io
import json
import logging
import os
import re
import secrets
import select
import fcntl
import array
import shutil
import signal
import socket
import ssl
import stat
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, List, Optional, Tuple
from urllib.parse import unquote as urllib_unquote, urlsplit

APP_VERSION = "5.72.0"

INTERFACE                 = "wlan0"
PING_TARGET               = "8.8.8.8"
CHECK_INTERVAL            = 5
PING_TIMEOUT              = 2
NO_CONN_SHUTDOWN_SECS     = 180
NETWORK_LOSS_ACTION       = "reboot"
NET_REBOOT_LIMIT          = 3
NET_REBOOT_WINDOW_SECS    = 6 * 3600
LOW_VOLTAGE_THRESHOLD     = 0.90
LOW_VOLTAGE_SHUTDOWN_SECS = 30
RECONNECT_INTERVAL_SECS   = 15
MISSES_BEFORE_LOST        = 3
STUCK_LINK_SECS           = 60
NM_HEAD_START_SECS        = 30
NM_BUSY_MAX_SECS          = 45
RECONNECT_VERIFY_SECS     = 15
AUTH_WARN_SECS            = 30

HTTP_BIND        = "0.0.0.0"
HTTP_PORT        = 8991
USE_TLS          = False
STATUS_FAST_SECS = 5
STATUS_SLOW_SECS = 30
MAX_CONNECTIONS  = 16
MAX_CONNECTIONS_PER_IP = 8

CHANGE_UNDO_SECS  = 60
CHANGE_GRACE_SECS = 180

NEW_NETWORK_TEST_SECS = 30
FALLBACK_TEST_SECS    = 20

SNAPSHOT_EVERY_SECS      = 10
SNAPSHOT_LOWV_EVERY_SECS = 5
SNAPSHOT_KEEP            = 20
REPORT_KEEP              = 10
REPORT_MAX_BYTES         = 256 * 1024

DETECT_LOGIN_PAGES    = False

WIFI_WATCHDOG_ON      = True
VOLTAGE_WATCHDOG_ON   = True

KEEP_POWERSAVE_OFF    = False

HW_WATCHDOG_ON        = True
HW_WATCHDOG_SECS      = 15
LOOP_STALL_SECS       = 180

DEVMODE_CHECK_SECS    = 10

BAND_TICK_SECS        = 5
BAND_LISTEN_SECS      = 300
BAND_GOOD_SECS        = 60
BAND_GOOD_CHECKS      = 3
BAND_JOIN_SECS        = 30
BAND_TEST_CHECKS      = 12
BAND_LOST_LIMIT       = 3
BAND_FADE_DB          = 10
BAND_WEAK_TICKS       = 6
BAND_RETRY_SECS       = 1800
BAND_RETRY_MAX_SECS   = 4 * 3600
BAND_QUIET_SECS       = 10
BAND_QUIET_PPS        = 8
BAND_BURST            = 10

CONFIG_DIR  = "/etc/asl_dvs/wifimon"
LEGACY_CONFIG_DIR = "/etc/wifimon"
STATE_DIR   = "/var/lib/asl_dvs/wifimon"
LEGACY_STATE_DIR = "/var/lib/wifimon"
CONFIG_FILE = os.path.join(CONFIG_DIR, "wifimon.conf")
TLS_DIR     = os.path.join(CONFIG_DIR, "tls")
TLS_CERT    = os.path.join(TLS_DIR, "cert.pem")
TLS_KEY     = os.path.join(TLS_DIR, "key.pem")

SHUTDOWN_STATE_DIR  = "/run/wifimon"
SHUTDOWN_STATE_FILE = os.path.join(SHUTDOWN_STATE_DIR, "shutdown_state.json")
PENDING_FILE        = os.path.join(SHUTDOWN_STATE_DIR, "pending_change.json")
STATE_FILE          = os.path.join(CONFIG_DIR, "state.json")
NM_CONN_DIR         = "/etc/NetworkManager/system-connections"
NM_RUN_CONN_DIR     = "/run/NetworkManager/system-connections"
NM_CONF_FILE        = "/etc/NetworkManager/conf.d/90-wifimon-connectivity.conf"
NM_PS_CONF_FILE     = "/etc/NetworkManager/conf.d/90-wifimon-powersave.conf"
HEALTH_FILE         = os.path.join(SHUTDOWN_STATE_DIR, "health.json")
WIFI_LINK_FILE      = "/run/asl_dvs/wifi_link.json"
ROAM_MODPROBE       = "/etc/modprobe.d/wifimon-brcmfmac.conf"
REPORT_DIR          = "/var/log/wifimon"
RUN_MARKER          = os.path.join(STATE_DIR, "running.json")
NET_REBOOT_FILE     = os.path.join(STATE_DIR, "net_reboots.json")
ALERTS_FILE         = os.path.join(CONFIG_DIR, "alerts.json")
ALERTS_QUEUE_FILE   = os.path.join(STATE_DIR, "alerts_queue.json")
ASL_REG_STATUS_FILE = "/run/asl_dvs/asl_reg.json"
HW_WD_CONF_FILE     = "/etc/systemd/system.conf.d/90-asl_dvs-hwwatchdog.conf"

_DEFAULT_CONFIG = {
    "network_1": {
        "ssid": "",
        "psk": "",
        "priority": "1",
    },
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


_conf_lock = threading.RLock()

def _write_config_atomic(cfg: "configparser.ConfigParser") -> None:
    with _conf_lock:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        old = configparser.ConfigParser(interpolation=None)
        try:
            old.read(CONFIG_FILE)
        except configparser.Error:
            pass
        for section in old.sections():
            if not section.startswith("network_") and not cfg.has_section(section):
                cfg[section] = dict(old.items(section))
        buf = io.StringIO()
        cfg.write(buf)
        atomic_write(CONFIG_FILE, buf.getvalue(), mode=0o600)

def _section_text(section: str, old_path: str) -> str:
    raw = None
    conf_mtime = -1
    with _conf_lock:
        try:
            conf_mtime = os.stat(CONFIG_FILE).st_mtime_ns
            cp = configparser.ConfigParser(interpolation=None)
            cp.optionxform = str
            cp.read(CONFIG_FILE)
            if cp.has_section(section):
                raw = {k: json.loads(v) for k, v in cp.items(section)}
        except (OSError, ValueError, configparser.Error):
            raw = None
    try:
        old_newer = os.stat(old_path).st_mtime_ns > conf_mtime
    except OSError:
        old_newer = False
    if raw is not None and not old_newer:
        return json.dumps(raw, sort_keys=True)
    return _read_text(old_path) or ""

def _section_save(section: str, data: Dict[str, object]) -> None:
    with _conf_lock:
        try:
            text = _read_text(CONFIG_FILE) or ""
        except OSError:
            text = ""
        kept = []
        skip = False
        for line in text.splitlines():
            head = line.strip()
            if head.startswith("[") and head.endswith("]"):
                skip = head[1:-1].strip() == section
            if not skip:
                kept.append(line)
        values = {k: json.dumps(v, sort_keys=True) for k, v in data.items()}
        atomic_write(CONFIG_FILE, ini_update("\n".join(kept), section, values), mode=0o600)

def _ensure_config() -> None:
    if os.path.exists(CONFIG_FILE):
        return
    cfg = configparser.ConfigParser(interpolation=None)
    for section, values in _DEFAULT_CONFIG.items():
        cfg[section] = values
    _write_config_atomic(cfg)
    log.info("Created default config at %s", CONFIG_FILE)

def load_wifi_networks() -> List[Dict[str, object]]:
    _ensure_config()
    cfg = configparser.ConfigParser(interpolation=None)
    try:
        cfg.read(CONFIG_FILE)
    except configparser.Error as e:
        log.error("Failed to parse %s: %s", CONFIG_FILE, e)
        return []

    networks = []
    for section in cfg.sections():
        if not section.startswith("network_"):
            continue
        ssid = cfg.get(section, "ssid", fallback="").strip()
        if not ssid:
            continue
        psk = cfg.get(section, "psk", fallback="")
        psk_b64 = cfg.get(section, "psk_b64", fallback="").strip()
        if psk_b64:
            try:
                psk = base64.b64decode(psk_b64, validate=True).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                log.error("Bad psk_b64 for %s in %s", ssid, CONFIG_FILE)
        try:
            priority = int(cfg.get(section, "priority", fallback="99"))
        except ValueError:
            priority = 99
        net: Dict[str, object] = {"ssid": ssid, "psk": psk, "priority": priority}
        for key in ("status", "security"):
            value = cfg.get(section, key, fallback="").strip()
            if value:
                net[key] = value
        if cfg.get(section, "hidden", fallback="").strip().lower() in ("yes", "true", "1"):
            net["hidden"] = True
        networks.append(net)

    networks.sort(key=lambda n: n["priority"])
    return networks

def save_wifi_networks(networks: List[Dict[str, object]], quiet: bool = False) -> None:
    cfg = configparser.ConfigParser(interpolation=None)
    for i, n in enumerate(networks, start=1):
        psk = str(n.get("psk", ""))
        section = {
            "ssid": n["ssid"],
            "psk": psk,
            "priority": str(n.get("priority", i)),
        }
        if psk != psk.strip():
            section["psk"] = ""
            section["psk_b64"] = base64.b64encode(psk.encode("utf-8")).decode("ascii")
        for key in ("status", "security"):
            if n.get(key):
                section[key] = str(n[key])
        if n.get("hidden"):
            section["hidden"] = "true"
        cfg[f"network_{i}"] = section
    _write_config_atomic(cfg)
    if not quiet:
        print(f"  [+] Saved {len(networks)} network(s) to {CONFIG_FILE}")

INSTALL_BIN_PATH = "/usr/local/bin/wifimon.py"
INSTALL_DIR = "/usr/local/lib/asl_dvs/wifimon"
SYSTEMD_SERVICE_PATH = "/etc/systemd/system/wifimon.service"

_LAUNCHER_PATH = "/usr/local/bin/asl_dvs_launch.py"
_SYSTEMD_UNIT_DIR = "/etc/systemd/system"
_LAUNCHER_CODE = '''#!/usr/bin/env python3
import os
import runpy
import sys

_OFF = "/etc/asl_dvs/launch_no_"
_AGAIN = "ASL_DVS_LAUNCH"

if _AGAIN in os.environ:
    if os.environ.pop(_AGAIN) == "arena":
        os.environ.pop("MALLOC_ARENA_MAX", None)
else:
    flags = []
    env = dict(os.environ)
    env[_AGAIN] = ""
    if sys.flags.optimize < 2 and not os.path.exists(_OFF + "optimize"):
        flags.append("-OO")
    if "MALLOC_ARENA_MAX" not in env and not os.path.exists(_OFF + "arena_cap"):
        env["MALLOC_ARENA_MAX"] = "2"
        env[_AGAIN] = "arena"
    if (flags or env[_AGAIN]) and sys.executable:
        try:
            os.execve(sys.executable, [sys.executable] + flags + sys.argv, env)
        except OSError:
            pass

def _trim_loop():
    import time
    time.sleep(60)
    try:
        import ctypes
        trim = ctypes.CDLL("libc.so.6").malloc_trim
    except (ImportError, OSError, AttributeError):
        return
    trim.argtypes = [ctypes.c_size_t]
    while True:
        trim(0)
        time.sleep(300)

if not os.path.exists(_OFF + "trim"):
    import threading
    threading.Thread(target=_trim_loop, name="mem-trim", daemon=True).start()

target = os.path.realpath(sys.argv[1])
name = os.path.splitext(os.path.basename(target))[0]
sys.argv = [target] + sys.argv[2:]
sys.path.insert(0, os.path.dirname(target))
if name.isidentifier():
    runpy.run_module(name, run_name="__main__", alter_sys=True)
else:
    import importlib.util
    spec = importlib.util.spec_from_file_location("__main__", target)
    main = importlib.util.module_from_spec(spec)
    sys.modules["__main__"] = main
    spec.loader.exec_module(main)
'''

SYSTEMD_SERVICE_CONTENT = f"""[Unit]
Description=WiFi and Voltage Watchdog + Dashboard (port {HTTP_PORT})
After=network.target

[Service]
Type=notify
NotifyAccess=main
ExecStart=/usr/bin/python3 {_LAUNCHER_PATH} {INSTALL_BIN_PATH}
Restart=always
RestartSec=3s
WatchdogSec=60
StandardOutput=journal
StandardError=journal

Nice=-5
OOMScoreAdjust=-500

[Install]
WantedBy=multi-user.target
"""

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    stream=sys.stdout,
)
log = logging.getLogger("wifimon")

_LOG_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")

class _SanitizeFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            return True
        clean = _LOG_CTRL_RE.sub(" ", msg)
        record.msg, record.args = clean, None
        return True

_ACTIVITY_MAX = 100
_activity_lock = threading.Lock()
_activity: List[Dict[str, object]] = []
_activity_seq = 0

class _ActivityHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        global _activity_seq
        try:
            msg = record.getMessage()[:500]
        except Exception:
            return
        with _activity_lock:
            _activity_seq += 1
            _activity.append({"seq": _activity_seq, "at": record.created,
                              "level": record.levelname.lower(), "msg": msg})
            del _activity[:-_ACTIVITY_MAX]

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


def _activity_since(after: int) -> Dict[str, object]:
    with _activity_lock:
        return {"seq": _activity_seq,
                "entries": [dict(e) for e in _activity if int(e["seq"]) > after]}

log.addFilter(_SanitizeFilter())
log.addHandler(_ActivityHandler(logging.INFO))

_shutdown_event = threading.Event()

def _handle_sigterm(signum: int, frame: object) -> None:
    log.info("Signal %d received — exiting cleanly", signum)
    _shutdown_event.set()

signal.signal(signal.SIGTERM, _handle_sigterm)
signal.signal(signal.SIGINT,  _handle_sigterm)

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


def _sd_notify(state):
    return sd_notify(state)

_loop_beat = time.monotonic()

def _sd_watchdog_loop() -> None:
    try:
        usec = int(os.environ.get("WATCHDOG_USEC") or 0)
    except ValueError:
        usec = 0
    if usec <= 0:
        return
    every = max(1.0, min(15.0, usec / 1e6 / 4))
    stalled = False
    while not _shutdown_event.wait(every):
        age = time.monotonic() - _loop_beat
        if age < LOOP_STALL_SECS:
            if stalled:
                log.info("Watchdog loop is running again")
                stalled = False
            _sd_notify("WATCHDOG=1")
        elif not stalled:
            stalled = True
            log.error("Watchdog loop hasn't run for %d s — letting systemd restart wifimon", int(age))

def launcher_write(path, code):
    atomic_write(path, code, 0o755)
    print(f"  [+] Wrote launcher {path}")


def _write_launcher():
    launcher_write(_LAUNCHER_PATH, _LAUNCHER_CODE)

def _pyc_for(src: str) -> list:
    import os
    name = os.path.splitext(os.path.basename(src))[0]
    return _glob_pyc(os.path.dirname(src), name)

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


def _remove_launcher_if_unused():
    launcher_remove(_LAUNCHER_PATH, _SYSTEMD_UNIT_DIR)

ROAM_RESTORE_FILE    = os.path.join(CONFIG_DIR, "roam_restore.json")
ROAM_RESTORE_MAX_AGE = 1800

def _roam_save_for_update() -> bool:
    text = _read_text(ROAM_MODPROBE)
    if not text or not text.startswith("# Written by wifimon"):
        return False
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        atomic_write(ROAM_RESTORE_FILE, json.dumps({"saved_at": time.time(), "text": text}), mode=0o600)
    except OSError:
        return False
    return True

def _roam_reapply_saved() -> bool:
    try:
        with open(ROAM_RESTORE_FILE) as fh:
            d = json.load(fh)
    except OSError:
        return False
    except ValueError:
        d = {}
    try:
        os.remove(ROAM_RESTORE_FILE)
    except OSError:
        pass
    try:
        text = d.get("text")
        fresh = time.time() - float(d.get("saved_at", 0)) <= ROAM_RESTORE_MAX_AGE
    except (AttributeError, TypeError, ValueError):
        return False
    if not fresh or not isinstance(text, str) or not text.startswith("# Written by wifimon"):
        return False
    if _read_text(ROAM_MODPROBE) is not None:
        return False
    try:
        _write_if_changed(ROAM_MODPROBE, text)
    except OSError:
        return False
    return True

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


def _move_files() -> None:
    if os.geteuid() != 0:
        return
    move_dir(LEGACY_CONFIG_DIR, CONFIG_DIR, 0o700)
    move_dir(LEGACY_STATE_DIR, STATE_DIR, 0o755)
    owned_record("wifimon", OWNED_PATTERNS)

OWNED_PATTERNS = ("/etc/NetworkManager/conf.d/90-wifimon-*.conf", "/etc/modprobe.d/wifimon-*.conf",
                  "/etc/systemd/system.conf.d/90-asl_dvs-hwwatchdog.conf")

def install_service() -> None:
    if os.geteuid() != 0:
        print("Error: Installation requires root privileges. Run with 'sudo'.")
        sys.exit(1)

    current_script = os.path.realpath(__file__)
    fresh = not os.path.exists(CONFIG_FILE) and not os.path.exists(STATE_FILE)

    print("Installing wifimon...")
    if fresh:
        _save_state({"watchdogs": {"wifi": False, "voltage": False}})
        print("  [+] First install: the WiFi and voltage watchdogs start OFF")

    os.makedirs(INSTALL_DIR, exist_ok=True)
    dest = os.path.join(INSTALL_DIR, os.path.basename(current_script))
    if current_script != dest:
        tmp = dest + ".tmp"
        shutil.copy2(current_script, tmp)
        os.chmod(tmp, 0o755)
        os.replace(tmp, dest)
        print(f"  [+] Copied {os.path.basename(current_script)} -> {dest}")
    os.chmod(dest, 0o755)

    was_plain = os.path.isfile(INSTALL_BIN_PATH) and not os.path.islink(INSTALL_BIN_PATH)
    tmp_link = INSTALL_BIN_PATH + ".tmp"
    if os.path.lexists(tmp_link):
        os.remove(tmp_link)
    os.symlink(dest, tmp_link)
    os.replace(tmp_link, INSTALL_BIN_PATH)
    print(f"  [+] Symlinked {INSTALL_BIN_PATH} -> {dest}")
    if was_plain:
        for pyc in _pyc_for(INSTALL_BIN_PATH):
            try:
                os.remove(pyc)
            except OSError:
                pass
        print(f"  [-] Replaced the old plain copy at {INSTALL_BIN_PATH}")

    for name in os.listdir(INSTALL_DIR):
        old = os.path.join(INSTALL_DIR, name)
        if old != dest and name.endswith(".py") and os.path.isfile(old) and not os.path.islink(old):
            os.remove(old)
            print(f"  [-] Removed the previous version {old}")
    _prune_pyc(INSTALL_DIR)
    _write_launcher()
    if _roam_reapply_saved():
        print(f"  [+] Put back {ROAM_MODPROBE} (Stop chip roaming, set before this update; takes effect after a reboot)")

    if USE_TLS:
        if _ensure_tls_cert():
            print(f"  [+] HTTPS certificate ready in {TLS_DIR}")
        else:
            print("  [!] Could not create an HTTPS certificate (is openssl installed?)")
            print("      The dashboard will fall back to plain HTTP.")

    with open(SYSTEMD_SERVICE_PATH, "w") as f:
        f.write(SYSTEMD_SERVICE_CONTENT)
    print(f"  [+] Created service file at {SYSTEMD_SERVICE_PATH}")
    _apply_hw_watchdog(_saved_hw_watchdog(), verbose=True)

    mark, msg = open_firewall_port(HTTP_PORT)
    print(f"  [{mark}] {msg}")
    
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "enable", "wifimon.service"], check=True)
    subprocess.run(["systemctl", "restart", "wifimon.service"], check=True)
    print("  [+] Enabled and restarted wifimon.service")

    if not load_wifi_networks():
        if sys.stdin.isatty():
            run_wifi_setup()
            if load_wifi_networks():
                subprocess.run(["systemctl", "restart", "wifimon.service"], check=False)
                print("  [+] Restarted wifimon.service to pick up the new network(s)")
        else:
            print(f"  [i] No WiFi networks configured. Run "
                  f"'sudo python3 {INSTALL_BIN_PATH} --setup-wifi' to add some,")
            print(f"      or edit {CONFIG_FILE} directly.")

    scheme = "https" if (USE_TLS and os.path.exists(TLS_CERT)) else "http"
    print(f"\nDashboard: {scheme}://{socket.gethostname()}.local:{HTTP_PORT}"
          f"  (or the node's IP address)")
    print("  Log in with the root password.")
    if fresh:
        print("  The watchdogs are off: wifimon only watches until you turn them on")
        print("  on its page (it asks when you log in).")
        print("  The hardware watchdog (reboot if the Pi freezes) is on; turn it off")
        print("  under Change settings on the Watchdog card.")
    if _root_password_status() != "set":
        print("  [!] root has no usable password, so dashboard login will fail.")
        print("      Set one with:  sudo passwd root")
    if scheme == "https":
        print("  The browser will warn about the self-signed certificate the first")
        print("  time. That's expected -- accept it once per browser.")

    print("\nInstallation complete! View logs anytime using:")
    print("  journalctl -u wifimon -f")

def uninstall_service() -> None:
    if os.geteuid() != 0:
        print("Error: Uninstallation requires root privileges. Run with 'sudo'.")
        sys.exit(1)

    print("Uninstalling wifimon...")

    subprocess.run(["systemctl", "disable", "--now", "wifimon.service"], stderr=subprocess.DEVNULL)
    print("  [-] Stopped and disabled wifimon.service")

    if os.path.exists(SYSTEMD_SERVICE_PATH):
        os.remove(SYSTEMD_SERVICE_PATH)
        print(f"  [-] Removed {SYSTEMD_SERVICE_PATH}")

    subprocess.run(["systemctl", "daemon-reload"], stderr=subprocess.DEVNULL)

    if _hw_wd_ours():
        _apply_hw_watchdog(False, verbose=True)

    target = None
    if os.path.lexists(INSTALL_BIN_PATH):
        if os.path.islink(INSTALL_BIN_PATH):
            target = os.path.realpath(INSTALL_BIN_PATH)
        os.remove(INSTALL_BIN_PATH)
        print(f"  [-] Removed {INSTALL_BIN_PATH}")
    for pyc in _pyc_for(INSTALL_BIN_PATH):
        try:
            os.remove(pyc)
        except FileNotFoundError:
            pass
    if target and os.path.dirname(target) == INSTALL_DIR and os.path.isfile(target):
        os.remove(target)
        print(f"  [-] Removed {target}")
        for pyc in _pyc_for(target):
            try:
                os.remove(pyc)
            except FileNotFoundError:
                pass
    for d in (os.path.join(INSTALL_DIR, "__pycache__"), INSTALL_DIR, os.path.dirname(INSTALL_DIR)):
        try:
            os.rmdir(d)
        except OSError:
            pass
    _remove_launcher_if_unused()

    if os.path.isdir(REPORT_DIR):
        print(f"  [i] Shutdown reports kept in {REPORT_DIR} (delete it by hand if unwanted)")

    if os.path.exists(KEEPOFF_NM_CONF):
        os.remove(KEEPOFF_NM_CONF)
        subprocess.run(["nmcli", "general", "reload", "conf"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"  [-] Removed {KEEPOFF_NM_CONF} (Keep-off adapters are managed again from the next boot)")

    if os.path.exists(KEEPOFF_UNIT_PATH) or os.path.exists(KEEPOFF_SCRIPT_PATH):
        subprocess.run(["systemctl", "disable", KEEPOFF_UNIT], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for path in (KEEPOFF_UNIT_PATH, KEEPOFF_SCRIPT_PATH):
            if os.path.exists(path):
                os.remove(path)
                print(f"  [-] Removed {path}")
        subprocess.run(["systemctl", "daemon-reload"], stderr=subprocess.DEVNULL)

    if os.path.exists(NM_CONF_FILE):
        os.remove(NM_CONF_FILE)
        subprocess.run(["nmcli", "general", "reload", "conf"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"  [-] Removed {NM_CONF_FILE}")

    if os.path.exists(NM_PS_CONF_FILE):
        os.remove(NM_PS_CONF_FILE)
        subprocess.run(["nmcli", "general", "reload", "conf"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"  [-] Removed {NM_PS_CONF_FILE}")

    if (_read_text(ROAM_MODPROBE) or "").startswith("# Written by wifimon"):
        kept = _roam_save_for_update()
        os.remove(ROAM_MODPROBE)
        print(f"  [-] Removed {ROAM_MODPROBE} (takes effect after a reboot)")
        if kept:
            print("  [i] Your choice is kept for 30 minutes: installing wifimon again in that time puts it back")

    mark, msg = close_firewall_port(HTTP_PORT)
    print(f"  [{mark}] {msg}")

    print("\nUninstallation complete.")

def _prompt_manual_networks(start_priority: int = 1) -> List[Dict[str, object]]:
    networks: List[Dict[str, object]] = []
    priority = start_priority
    while True:
        ssid = input("  SSID: ").strip()
        if not ssid:
            print("  (blank SSID, skipping)")
        else:
            psk = getpass.getpass("  Password (blank for open network): ")
            networks.append({"ssid": ssid, "psk": psk, "priority": priority})
            priority += 1
        again = input("Add another network? [y/N]: ").strip().lower()
        if again != "y":
            break
    return networks

def _discover_nmcli_networks() -> List[Dict[str, object]]:
    found: List[Dict[str, object]] = []
    seen = set()
    for prof in _nm_wifi_profiles():
        ssid = str(prof["ssid"])
        if ssid in seen:
            continue
        seen.add(ssid)
        psk = _run_text(["nmcli", "-s", "--escape", "no", "-g", "802-11-wireless-security.psk",
                         "connection", "show", "uuid", str(prof["uuid"])], timeout=10).rstrip("\n")
        net: Dict[str, object] = {"ssid": ssid, "psk": psk, "found_pw": bool(psk)}
        if prof.get("hidden"):
            net["hidden"] = True
        if prof.get("name") and prof["name"] != ssid:
            net["profile"] = prof["name"]
        found.append(net)
    return found

def _discover_wpa_supplicant_networks() -> List[Dict[str, object]]:
    found: List[Dict[str, object]] = []
    path = "/etc/wpa_supplicant/wpa_supplicant.conf"
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
    except OSError:
        return found

    for block in content.split("network={")[1:]:
        block = block.split("}", 1)[0]
        ssid = None
        psk = ""
        hashed = False
        for line in block.splitlines():
            line = line.strip()
            if line.startswith("ssid="):
                ssid = line.split("=", 1)[1].strip().strip('"')
            elif line.startswith("psk="):
                raw = line.split("=", 1)[1].strip().strip('"')
                psk = raw
                if '"' not in line.split("=", 1)[1] and len(raw) == 64:
                    hashed = True
        if ssid:
            found.append({"ssid": ssid, "psk": psk, "found_pw": bool(psk),
                           "hashed": hashed})
    return found

def _discover_system_networks() -> List[Dict[str, object]]:
    backend = _wifi_backend()
    if backend == "nmcli":
        return _discover_nmcli_networks()
    if backend == "wpa_cli":
        return _discover_wpa_supplicant_networks()
    return []

def _prompt_import_networks(start_priority: int = 1) -> List[Dict[str, object]]:
    discovered = _discover_system_networks()
    if not discovered:
        print("  No saved networks found on this system — switching to manual entry.")
        return _prompt_manual_networks(start_priority)

    print(f"  Found {len(discovered)} saved network(s):")
    for i, n in enumerate(discovered, start=1):
        pw_note = "password saved" if n.get("found_pw") else "no password found"
        if n.get("hashed"):
            pw_note += ", pre-hashed key (wpa_cli-only)"
        prof = f" (profile {n['profile']})" if n.get("profile") else ""
        print(f"    {i}) {n['ssid']}{prof}  [{pw_note}]")

    choice = input("Import all? [Y/n], or enter numbers (e.g. 1,3): ").strip().lower()
    if choice in ("", "y", "yes"):
        selected = discovered
    elif choice in ("n", "no"):
        return []
    else:
        idxs = []
        for tok in choice.split(","):
            tok = tok.strip()
            if tok.isdigit() and 1 <= int(tok) <= len(discovered):
                idxs.append(int(tok) - 1)
        selected = [discovered[i] for i in idxs]

    networks = []
    for i, n in enumerate(selected, start=start_priority):
        if n.get("hashed"):
            log.info("Imported %s as a pre-hashed key (wpa_cli-only)", n["ssid"])
        net = {"ssid": n["ssid"], "psk": n.get("psk", ""), "priority": i}
        if n.get("hidden"):
            net["hidden"] = True
        networks.append(net)
    return networks

def run_wifi_setup() -> None:
    if os.geteuid() != 0:
        print("ERROR: WiFi setup requires root  →  sudo python3 wifimon.py --setup-wifi",
              file=sys.stderr)
        sys.exit(1)

    existing = load_wifi_networks()
    next_priority = (max((n["priority"] for n in existing), default=0) + 1)

    print("\nWiFi network setup for wifimon:")
    print("  1) Enter a network manually (SSID + password)")
    print("  2) Import known networks already saved on this system")
    print("  3) Skip for now — edit /etc/wifimon/wifimon.conf later")
    choice = input("Choice [1/2/3]: ").strip()

    if choice == "1":
        new_networks = _prompt_manual_networks(next_priority)
    elif choice == "2":
        new_networks = _prompt_import_networks(next_priority)
    else:
        print(f"  Skipped. Edit {CONFIG_FILE} manually, or re-run --setup-wifi later.")
        return

    if not new_networks:
        print("  No networks added.")
        return

    save_wifi_networks(existing + new_networks)

def _has_carrier() -> bool:
    try:
        with open(f"/sys/class/net/{INTERFACE}/carrier", "r") as f:
            return f.read().strip() == "1"
    except OSError:
        return False

def _get_gateway() -> Optional[str]:
    try:
        with open("/proc/net/route", "r") as f:
            for line in f:
                fields = line.strip().split()
                if len(fields) >= 3 and fields[0] == INTERFACE and fields[1] == "00000000":
                    gw_hex = fields[2]
                    if gw_hex != "00000000":
                        gw_ip = socket.inet_ntoa(struct.pack("<I", int(gw_hex, 16)))
                        if gw_ip != "0.0.0.0":
                            return gw_ip
    except (OSError, ValueError, struct.error):
        pass
    return None

_state_lock = threading.Lock()
_wd: Dict[str, object] = {
    "connected": None,
    "internet": None,
    "via": None,
    "ping_ms": None,
    "down_since_mono": None,
    "lowv_since_mono": None,
    "low_v": None,
    "last_good_ssid": None,
    "last_drop_at": None,
    "last_restore_at": None,
    "last_check_at": None,
    "reconnect_attempts": 0,
    "last_reconnect_at": None,
    "last_reconnect_ssid": None,
    "last_reconnect_ok": None,
    "networks_configured": 0,
    "loop_errors": 0,
    "net_reboot_held": False,
}

def _wd_update(**changes: object) -> None:
    with _state_lock:
        _wd.update(changes)

def _wd_incr(key: str) -> None:
    with _state_lock:
        _wd[key] = int(_wd.get(key) or 0) + 1

_PING_TIME_RE = re.compile(r"time[=<]\s*([\d.]+)\s*ms")

def _ping_once(host: str) -> Tuple[bool, Optional[float]]:
    try:
        res = subprocess.run(
            ["ping", "-c", "1", "-W", str(PING_TIMEOUT), "-I", INTERFACE, host],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            timeout=PING_TIMEOUT + 2,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False, None
    if res.returncode != 0:
        return False, None
    m = _PING_TIME_RE.search(res.stdout or "")
    return True, (float(m.group(1)) if m else None)

def is_connected() -> bool:
    if not _has_carrier():
        _wd_update(internet=False, via=None, ping_ms=None)
        return False

    ok, ms = _ping_once(PING_TARGET)
    if ok:
        _wd_update(internet=True, via="internet", ping_ms=ms)
        return True

    gw = _get_gateway()
    if gw:
        ok, ms = _ping_once(gw)
        if ok:
            _wd_update(internet=False, via="gateway", ping_ms=ms)
            return True

    _wd_update(internet=False, via=None, ping_ms=None)
    return False

_reconnect_lock = threading.Lock()
_reconnecting = False
_last_absent: List[str] = []

_system_cache: Dict[str, object] = {"at": -1e9, "data": None}

def _system() -> Dict[str, object]:
    now = time.monotonic()
    if _system_cache["data"] is None or now - float(_system_cache["at"]) > 60:
        try:
            _system_cache["data"] = system_profile()
        except Exception:
            log.debug("system profile failed", exc_info=True)
            if _system_cache["data"] is None:
                _system_cache["data"] = {"board": "other", "wifi_manager": "unknown", "wifi_iface": ""}
        _system_cache["at"] = now
    return _system_cache["data"]

def _system_text() -> str:
    sysinfo = _system()
    os_part = str(sysinfo.get("os_name") or sysinfo.get("os_id") or "Linux")
    board = str(sysinfo.get("model") or "") if sysinfo.get("board") == "pi" else "not a Raspberry Pi"
    manager = str(sysinfo.get("wifi_manager") or "unknown")
    if _wifi_backend() is None:
        manager += " (no supported WiFi tool: monitor only)"
    parts = [os_part, str(sysinfo.get("arch") or ""), board, manager]
    return " · ".join(p for p in parts if p)

def _nm_on() -> bool:
    return bool(shutil.which("nmcli")) and _system().get("wifi_manager") in ("NetworkManager", "unknown")

def _wifi_backend() -> Optional[str]:
    if _nm_on():
        return "nmcli"
    if shutil.which("wpa_cli") and _system().get("wifi_manager") in ("wpa_supplicant", "unknown"):
        return "wpa_cli"
    return None

def _connect_nmcli(ssid: str, psk: str) -> bool:
    try:
        profiles = _profiles_for(ssid)
    except Exception:
        profiles = []
    if profiles:
        ok, msg = _nmcli_ok(["connection", "up", "uuid", str(profiles[0]["uuid"]),
                             "ifname", INTERFACE], timeout=25)
        if not ok:
            log.debug("nmcli connection up for %s failed: %s", ssid, msg)
        return ok
    try:
        if psk:
            cmd = ["nmcli", "device", "wifi", "connect", ssid,
                   "password", psk, "ifname", INTERFACE]
        else:
            cmd = ["nmcli", "device", "wifi", "connect", ssid, "ifname", INTERFACE]
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                              timeout=20, text=True)
        if res.returncode != 0:
            log.debug("nmcli connect to %s failed: %s", ssid, res.stderr.strip())
        return res.returncode == 0
    except subprocess.TimeoutExpired:
        log.debug("nmcli connect to %s timed out", ssid)
        return False
    except FileNotFoundError as e:
        log.debug("nmcli connect to %s error: %s", ssid, e)
        return False

def _wpa_cli_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'

def _connect_wpa_cli(ssid: str, psk: str) -> bool:
    try:
        out = subprocess.run(["wpa_cli", "-i", INTERFACE, "list_networks"],
                              capture_output=True, text=True, timeout=10)
        if out.returncode != 0:
            log.debug("wpa_cli list_networks failed: %s", (out.stdout or out.stderr).strip())
            return False
        net_id = None
        for line in out.stdout.splitlines()[1:]:
            fields = line.split("\t")
            if len(fields) >= 2 and fields[1] == ssid:
                net_id = fields[0]
                break

        if net_id is None:
            add_out = subprocess.run(["wpa_cli", "-i", INTERFACE, "add_network"],
                                      capture_output=True, text=True, timeout=10)
            net_id = add_out.stdout.strip().splitlines()[-1]
            if not net_id.isdigit():
                log.debug("wpa_cli add_network gave %r", net_id)
                return False
            subprocess.run(["wpa_cli", "-i", INTERFACE, "set_network", net_id,
                             "ssid", _wpa_cli_quote(ssid)], capture_output=True, timeout=10)
            if psk:
                subprocess.run(["wpa_cli", "-i", INTERFACE, "set_network", net_id,
                                 "psk", _wpa_cli_quote(psk)], capture_output=True, timeout=10)
            else:
                subprocess.run(["wpa_cli", "-i", INTERFACE, "set_network", net_id,
                                 "key_mgmt", "NONE"], capture_output=True, timeout=10)

        subprocess.run(["wpa_cli", "-i", INTERFACE, "enable_network", net_id],
                        capture_output=True, timeout=10)
        sel = subprocess.run(["wpa_cli", "-i", INTERFACE, "select_network", net_id],
                              capture_output=True, text=True, timeout=10)
        if (sel.stdout or "").strip() != "OK":
            log.debug("wpa_cli select_network for %s said %r", ssid, (sel.stdout or sel.stderr).strip())
            return False
        subprocess.run(["wpa_cli", "-i", INTERFACE, "save_config"],
                        capture_output=True, timeout=10)
        return True
    except subprocess.TimeoutExpired:
        log.debug("wpa_cli reconnect to %s timed out", ssid)
        return False
    except (FileNotFoundError, IndexError) as e:
        log.debug("wpa_cli reconnect to %s error: %s", ssid, e)
        return False

def _nm_device_state() -> Optional[str]:
    nm = shutil.which("nmcli")
    if not nm or not _nm_on():
        return None
    try:
        r = subprocess.run([nm, "-t", "-f", "DEVICE,STATE", "device"], capture_output=True,
                           text=True, timeout=5, env=dict(os.environ, LC_ALL="C"))
    except (subprocess.SubprocessError, OSError):
        return None
    for line in r.stdout.splitlines():
        dev, sep, state = line.partition(":")
        if sep and dev == INTERFACE:
            return state.strip()
    return None

def _nm_busy() -> bool:
    state = _nm_device_state() or ""
    return state.startswith("connecting") or state.startswith("deactivating")

def _hidden_ssids() -> set:
    hidden: set = set()
    try:
        hidden |= {str(n["ssid"]) for n in _conf_networks() if n.get("hidden")}
        hidden |= {str(p["ssid"]) for p in _nm_wifi_profiles() if p.get("hidden")}
    except Exception:
        pass
    return hidden

def _joined_ssid() -> Optional[str]:
    if not _has_carrier():
        return None
    return _current_ssid()

def _attempt_reconnect(networks: List[Dict[str, object]], last_ssid: Optional[str],
                       allow_rejoin: bool = False, interrupt_nm: bool = False) -> None:
    global _reconnecting
    try:
        _reconnect_body(networks, last_ssid, allow_rejoin, interrupt_nm)
    except Exception:
        log.exception("Reconnect pass failed -- the watchdog will try again")
    finally:
        _reconnecting = False

def _reconnect_body(networks: List[Dict[str, object]], last_ssid: Optional[str],
                    allow_rejoin: bool = False, interrupt_nm: bool = False) -> None:
    global _reconnecting, _last_absent
    backend = _wifi_backend()
    if backend is None:
        log.warning("Reconnect: no usable WiFi tool (NetworkManager with nmcli, or wpa_supplicant with wpa_cli) — cannot retry")
        _reconnecting = False
        return

    connect_fn = _connect_nmcli if backend == "nmcli" else _connect_wpa_cli

    ordered: List[Dict[str, object]] = []
    if last_ssid:
        for n in networks:
            if n["ssid"] == last_ssid:
                ordered.append(n)
                break
    rank = {"known_good": 0, "failed": 2}
    rest = [n for n in networks if n["ssid"] != last_ssid]
    rest.sort(key=lambda n: rank.get(str(n.get("status")), 1))
    ordered.extend(rest)
    try:
        skip = _autojoin_off_ssids() if backend == "nmcli" else set()
    except Exception:
        skip = set()
    ordered = [n for n in ordered if n["ssid"] not in skip]

    if backend == "nmcli" and ordered and not _shutdown_event.is_set():
        try:
            visible = _visible_ssids()
            hidden = _hidden_ssids()
        except Exception:
            visible, hidden = None, set()
        if visible is not None:
            absent = [str(n["ssid"]) for n in ordered
                      if n["ssid"] not in visible and n["ssid"] not in hidden]
            if absent and absent != _last_absent:
                log.info("Reconnect: not in range, skipped: %s", ", ".join(absent))
            _last_absent = absent
            ordered = [n for n in ordered if n["ssid"] not in absent]

    for n in ordered:
        if _shutdown_event.is_set():
            break
        joined = _joined_ssid()
        if joined and joined == n["ssid"] and not allow_rejoin:
            log.debug("Reconnect: already joined to %s — not rejoining it", n["ssid"])
            continue
        if joined and _ping_once(PING_TARGET)[0]:
            log.info("Reconnect: back online via %s without a retry", joined)
            break
        if backend == "nmcli" and not interrupt_nm and _nm_busy():
            log.info("Reconnect: NetworkManager is already joining a network — leaving it to finish")
            break
        log.info("Reconnect: trying %s (%s)", n["ssid"], backend)
        _wd_incr("reconnect_attempts")
        _wd_update(last_reconnect_at=time.time(), last_reconnect_ssid=n["ssid"],
                   last_reconnect_ok=None)
        if connect_fn(n["ssid"], n["psk"]):
            log.info("Reconnect: %s command succeeded, verifying...", n["ssid"])
            deadline = time.monotonic() + RECONNECT_VERIFY_SECS
            online = False
            while not _shutdown_event.is_set():
                if _shutdown_event.wait(2):
                    break
                if is_connected():
                    online = True
                    break
                if time.monotonic() >= deadline:
                    break
            if online:
                log.info("Reconnect: back online via %s", n["ssid"])
                _wd_update(last_reconnect_ok=True)
                _reconnecting = False
                return
        _wd_update(last_reconnect_ok=False)
        log.debug("Reconnect: %s did not come up", n["ssid"])

    _reconnecting = False

def _boot_join_now() -> bool:
    if _tg_uptime() >= NET_LOSS_BOOT_GRACE:
        return False
    state = next((str(d.get("state") or "") for d in _wifi_devices() if d["device"] == INTERFACE), "")
    return state == "disconnected"

def maybe_reconnect(networks: List[Dict[str, object]], last_ssid: Optional[str],
                    allow_rejoin: bool = False, interrupt_nm: bool = False) -> None:
    global _reconnecting
    if not networks:
        return
    with _reconnect_lock:
        if _reconnecting:
            return
        _reconnecting = True
    threading.Thread(target=_attempt_reconnect, args=(networks, last_ssid, allow_rejoin, interrupt_nm),
                      daemon=True, name="wifi-reconnect").start()

def _current_ssid() -> Optional[str]:
    try:
        r = subprocess.run(["iwgetid", "-r", INTERFACE], capture_output=True,
                            text=True, timeout=5)
        ssid = r.stdout.strip()
        if ssid:
            return ssid
    except (subprocess.SubprocessError, FileNotFoundError):
        pass

    ssid = _parse_iw_link(_run_text(["iw", "dev", INTERFACE, "link"])).get("ssid_iw")
    if ssid:
        return str(ssid)

    if _wpa_socket(INTERFACE):
        wpa_state, ssid = _wpa_status(INTERFACE)
        if wpa_state == "connected" and ssid:
            return ssid

    for f in (_nmcli_split(line) for line in _run_text(
            ["nmcli", "-t", "-f", "ACTIVE,SSID", "device", "wifi", "list", "ifname", INTERFACE,
             "--rescan", "no"]).splitlines()):
        if len(f) >= 2 and f[0] == "yes" and f[1]:
            return f[1]

    return None

def _is_pi() -> bool:
    return _system().get("board") == "pi"

def _volt_alarm_paths() -> List[str]:
    base = "/sys/class/hwmon"
    paths: List[str] = []
    try:
        names = sorted(os.listdir(base))
    except OSError:
        names = []
    for n in names:
        if (_read_text(os.path.join(base, n, "name")) or "").strip() == "rpi_volt":
            paths.append(os.path.join(base, n, "in0_lcrit_alarm"))
    if not paths:
        paths.append(base + "/hwmon0/in0_lcrit_alarm")
    return paths

def _volt_flag() -> Optional[bool]:
    seen = False
    for path in _volt_alarm_paths():
        txt = _read_text(path)
        if txt is None:
            continue
        seen = True
        if txt.strip() == "1":
            return True
    if shutil.which("vcgencmd"):
        m = re.search(r"throttled=(0x[0-9a-fA-F]+)", _run_text(["vcgencmd", "get_throttled"]))
        if m:
            seen = True
            if int(m.group(1), 16) & 0x1:
                return True
    return False if seen else None

def _check_voltage() -> Optional[float]:
    if not _is_pi():
        return None
    flag = _volt_flag()
    if flag is True:
        return 0.80
    if flag is False:
        return None

    if not shutil.which("vcgencmd"):
        return None
    try:
        r = subprocess.run(["vcgencmd", "measure_volts", "core"], capture_output=True, text=True, timeout=5)
        _, _, val_part = r.stdout.strip().partition("=")
        if val_part:
            volts = float(val_part.rstrip("Vv"))
            if 0.50 <= volts < LOW_VOLTAGE_THRESHOLD:
                return volts
    except (OSError, subprocess.SubprocessError, ValueError):
        pass

    return None

def _clear_shutdown_state() -> None:
    try:
        os.remove(SHUTDOWN_STATE_FILE)
    except FileNotFoundError:
        pass
    except OSError as e:
        log.debug("_clear_shutdown_state: %s", e)

def _write_shutdown_state(reason: str, trigger: str, action: str = "poweroff") -> None:
    try:
        os.makedirs(SHUTDOWN_STATE_DIR, exist_ok=True)
        payload = {
            "active":  True,
            "reason":  reason,
            "trigger": trigger,
            "action":  action,
            "since":   time.time(),
        }
        atomic_write(SHUTDOWN_STATE_FILE, json.dumps(payload), mode=0o644)
    except OSError as e:
        log.warning("_write_shutdown_state: failed to write state file: %s", e)

def do_shutdown(reason: str, trigger: str, action: str = "poweroff") -> None:
    reboot = action == "reboot"
    log.critical("%s: %s", "Rebooting" if reboot else "Shutting down", reason)
    try:
        alert("shutdown", "Rebooting" if reboot else "Powering off", reason,
              send_now=(trigger == "low_voltage"))
    except Exception as e:
        log.warning("Couldn't record the shutdown alert: %s", e)
    _write_shutdown_state(reason, trigger, action)
    _shutdown_report(reason, trigger)
    try:
        subprocess.run(["sync"], timeout=5)
        subprocess.run(["systemctl", "reboot" if reboot else "poweroff"], timeout=10)
    except Exception:
        pass
    time.sleep(15)
    subprocess.run(["reboot" if reboot else "poweroff", "-f"])

ALERT_EVENTS = (
    ("shutdown", "wifimon shuts down or reboots the node"),
    ("unclean", "The node or wifimon stopped without a clean shutdown"),
    ("restarts", "A service keeps restarting (3 times in 10 minutes)"),
    ("oom", "The kernel killed a process for lack of memory"),
    ("asl_reg", "AllStarLink registration lost for 5 minutes, and back"),
    ("tunnel", "The 44Net tunnel has no handshake, and what the tunnel watchdog did"),
)
ALERT_UNITS = ("nodecontrol", "asl_dvs_dashboard", "sysmon", "instmon", "44helper", "asterisk",
               "analog_bridge", "mmdvm_bridge", "usrp2m17")
ALERT_REPEAT_SECS = 1800
ALERT_QUEUE_MAX = 50
ALERT_QUEUE_TTL = 24 * 3600
ALERT_RESTART_WINDOW = 600
ALERT_RESTART_COUNT = 3
ASL_REG_LOST_SECS = 300
_alerts_lock = threading.Lock()
_alerts_sent_at: Dict[str, float] = {}
_alerts_last: Dict[str, object] = {"at": None, "ok": None, "error": ""}

def _alerts_defaults() -> Dict[str, object]:
    return {"enabled": False, "kind": "ntfy", "url": "", "token": "",
            "events": {k: True for k, _d in ALERT_EVENTS}}

def _alerts_cfg() -> Dict[str, object]:
    cfg = _alerts_defaults()
    try:
        data = json.loads(_section_text("alerts", ALERTS_FILE) or "{}")
    except ValueError:
        data = {}
    if isinstance(data, dict):
        if isinstance(data.get("enabled"), bool):
            cfg["enabled"] = data["enabled"]
        if data.get("kind") in ("ntfy", "webhook"):
            cfg["kind"] = data["kind"]
        for k in ("url", "token"):
            if isinstance(data.get(k), str):
                cfg[k] = data[k]
        ev = data.get("events")
        if isinstance(ev, dict):
            for k, _d in ALERT_EVENTS:
                if isinstance(ev.get(k), bool):
                    cfg["events"][k] = ev[k]
    return cfg

def _alerts_queue_load() -> List[Dict[str, object]]:
    try:
        data = json.loads(_read_text(ALERTS_QUEUE_FILE) or "[]")
    except ValueError:
        return []
    now = time.time()
    return [q for q in data if isinstance(q, dict) and now - float(q.get("at") or 0) < ALERT_QUEUE_TTL][-ALERT_QUEUE_MAX:] \
        if isinstance(data, list) else []

def _alerts_queue_save(queue: List[Dict[str, object]]) -> None:
    try:
        _durable_write(ALERTS_QUEUE_FILE, json.dumps(queue[-ALERT_QUEUE_MAX:]).encode("utf-8"), dir_mode=0o755)
    except OSError as e:
        log.warning("Couldn't save the alert queue: %s", e)

def _alerts_public() -> Dict[str, object]:
    cfg = _alerts_cfg()
    with _alerts_lock:
        last = dict(_alerts_last)
        queued = len(_alerts_queue_load())
    return {"enabled": cfg["enabled"], "kind": cfg["kind"], "url": cfg["url"], "token_set": bool(cfg["token"]),
            "events": cfg["events"], "event_list": [[k, d] for k, d in ALERT_EVENTS],
            "queued": queued, "last": last}

def _alerts_validate(raw: object) -> Tuple[Optional[Dict[str, object]], str]:
    if not isinstance(raw, dict):
        return None, "No alert settings given."
    cfg = _alerts_cfg()
    if "enabled" in raw:
        if not isinstance(raw["enabled"], bool):
            return None, "Say whether alerts are on or off."
        cfg["enabled"] = raw["enabled"]
    if "kind" in raw:
        if raw["kind"] not in ("ntfy", "webhook"):
            return None, "Pick ntfy or webhook."
        cfg["kind"] = raw["kind"]
    if "url" in raw:
        url = raw["url"].strip() if isinstance(raw["url"], str) else None
        if url is None or len(url) > 500 or (url and not re.match(r"^https?://[^\s/?#]+[^\s]*$", url)):
            return None, "The address must start with https:// (or http:// on your own network) and have no spaces."
        cfg["url"] = url
    if raw.get("clear_token") is True:
        cfg["token"] = ""
    elif isinstance(raw.get("token"), str) and raw["token"]:
        if len(raw["token"]) > 500 or _LOG_CTRL_RE.search(raw["token"]):
            return None, "That token has characters wifimon can't send."
        cfg["token"] = raw["token"]
    if "events" in raw:
        ev = raw["events"]
        if not isinstance(ev, dict) or not all(isinstance(v, bool) for v in ev.values()):
            return None, "Bad event list."
        for k, _d in ALERT_EVENTS:
            if k in ev:
                cfg["events"][k] = ev[k]
    if cfg["enabled"] and not cfg["url"]:
        return None, "Enter the address to send alerts to, or leave alerts off."
    return cfg, ""

def _alerts_save(cfg: Dict[str, object]) -> None:
    _durable_write(ALERTS_FILE, json.dumps(cfg, sort_keys=True).encode("utf-8"))
    _section_save("alerts", cfg)

def _alert_header(text: str) -> str:
    return text.encode("latin-1", "replace").decode("latin-1")[:200]

def _alert_send_now(cfg: Dict[str, object], item: Dict[str, object], timeout: float) -> Tuple[bool, str]:
    url = str(cfg.get("url") or "")
    if not url:
        return False, "no address set"
    headers = {"User-Agent": f"wifimon/{APP_VERSION}"}
    if cfg.get("token"):
        headers["Authorization"] = f"Bearer {cfg['token']}"
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(item.get("at") or time.time())))
    if cfg.get("kind") == "webhook":
        headers["Content-Type"] = "application/json"
        body = json.dumps(dict(item, sent_at=time.time())).encode("utf-8")
    else:
        headers["Title"] = _alert_header(f"{item.get('host')}: {item.get('title')}")
        headers["Priority"] = "high" if item.get("level") == "bad" else "default"
        headers["Tags"] = "warning" if item.get("level") == "bad" else "white_check_mark"
        body = f"{item.get('message')}\n({when})".encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            code = resp.status
    except urllib.error.HTTPError as e:
        return False, f"the server answered HTTP {e.code}"
    except (urllib.error.URLError, OSError, ValueError) as e:
        return False, _log_safe(getattr(e, "reason", e))
    if 200 <= code < 300:
        return True, ""
    return False, f"the server answered HTTP {code}"

def _alerts_note(ok: bool, error: str) -> None:
    with _alerts_lock:
        _alerts_last.update(at=time.time(), ok=ok, error=error)

def alert(event: str, title: str, message: str, level: str = "bad", key: Optional[str] = None,
          send_now: bool = False, force: bool = False) -> Tuple[bool, str]:
    cfg = _alerts_cfg()
    if not force and (not cfg["enabled"] or not cfg["events"].get(event, True) or not cfg["url"]):
        return False, "alerts are off"
    key = key or event
    now = time.time()
    with _alerts_lock:
        if not force and now - _alerts_sent_at.get(key, 0.0) < ALERT_REPEAT_SECS:
            return False, "sent recently"
        _alerts_sent_at[key] = now
    item = {"event": event, "title": title, "message": message, "level": level,
            "host": socket.gethostname(), "at": now}
    if send_now:
        ok, err = _alert_send_now(cfg, item, 5.0)
        _alerts_note(ok, err)
        if ok:
            log.info("Alert sent: %s", title)
            return True, ""
        if force:
            return False, err
    with _alerts_lock:
        queue = _alerts_queue_load()
        queue.append(item)
        _alerts_queue_save(queue)
    log.info("Alert queued: %s", title)
    return True, "queued"

def _alerts_flush() -> int:
    cfg = _alerts_cfg()
    with _alerts_lock:
        queue = _alerts_queue_load()
    if not queue or not cfg["url"]:
        return 0
    sent = 0
    for item in list(queue):
        ok, err = _alert_send_now(cfg, item, 10.0)
        _alerts_note(ok, err)
        if not ok:
            log.info("Alert not sent yet (%s); %d waiting", err, len(queue) - sent)
            break
        sent += 1
    if sent:
        with _alerts_lock:
            rest = _alerts_queue_load()[sent:]
            _alerts_queue_save(rest)
        log.info("Sent %d queued alert(s)", sent)
    return sent

def _vmstat_oom_kills() -> Optional[int]:
    for ln in (_read_text("/proc/vmstat") or "").splitlines():
        if ln.startswith("oom_kill "):
            try:
                return int(ln.split()[1])
            except ValueError:
                return None
    return None

def _unit_restart_counts() -> Dict[str, int]:
    if not shutil.which("systemctl"):
        return {}
    try:
        r = subprocess.run(["systemctl", "show", "-p", "Id", "-p", "LoadState", "-p", "NRestarts"]
                           + [u + ".service" for u in ALERT_UNITS],
                           capture_output=True, text=True, timeout=15)
    except (subprocess.SubprocessError, OSError):
        return {}
    out: Dict[str, int] = {}
    for block in r.stdout.split("\n\n"):
        kv = dict(ln.split("=", 1) for ln in block.splitlines() if "=" in ln)
        if kv.get("LoadState") == "loaded" and kv.get("NRestarts", "").isdigit():
            out[kv.get("Id", "?").replace(".service", "")] = int(kv["NRestarts"])
    return out

class _AlertWatch:
    def __init__(self) -> None:
        self.restarts = _unit_restart_counts()
        self.restart_hits: Dict[str, List[float]] = {}
        self.oom = _vmstat_oom_kills()
        self.reg_alerted = False

    def tick(self, now: float) -> None:
        counts = _unit_restart_counts()
        for unit, n in counts.items():
            prev = self.restarts.get(unit)
            if prev is not None and n > prev:
                hits = [t for t in self.restart_hits.get(unit, []) if now - t < ALERT_RESTART_WINDOW]
                hits += [now] * min(n - prev, ALERT_RESTART_COUNT)
                self.restart_hits[unit] = hits
                if len(hits) >= ALERT_RESTART_COUNT:
                    alert("restarts", f"{unit} keeps restarting",
                          f"systemd restarted {unit} {len(hits)} times in the last {ALERT_RESTART_WINDOW // 60} minutes "
                          f"({n} since it was started). Check its log.", key=f"restarts:{unit}")
            self.restarts[unit] = n
        kills = _vmstat_oom_kills()
        if kills is not None and self.oom is not None and kills > self.oom:
            victims = ""
            if shutil.which("journalctl"):
                try:
                    r = subprocess.run(["journalctl", "-k", "-b", "--no-pager", "-o", "cat", "-g", "Killed process",
                                        "-n", str(min(5, kills - self.oom))], capture_output=True, text=True, timeout=8)
                    victims = "; ".join(m.group(1) for m in re.finditer(r"Killed process \d+ \(([^)]+)\)", r.stdout))
                except (subprocess.SubprocessError, OSError):
                    pass
            alert("oom", "Out of memory",
                  f"The kernel killed {kills - self.oom} process(es) for lack of memory"
                  + (f": {victims}." if victims else ".") + " Check SysMon's Node Health card.")
        if kills is not None:
            self.oom = kills
        try:
            reg = json.loads(_read_text(ASL_REG_STATUS_FILE) or "null")
        except ValueError:
            reg = None
        if isinstance(reg, dict):
            wall = time.time()
            fresh = wall - float(reg.get("checked_at") or 0) <= float(reg.get("next_check_secs") or 900) * 2 + 120
            state, node = reg.get("state"), reg.get("node") or "?"
            if fresh and state == "unregistered" and wall - float(reg.get("since") or wall) >= ASL_REG_LOST_SECS \
                    and not self.reg_alerted:
                self.reg_alerted = True
                alert("asl_reg", f"Node {node} is not registered",
                      f"AllStarLink registration for node {node} has been lost for "
                      f"{int((wall - float(reg.get('since') or wall)) // 60)} minutes.", key="asl_reg")
            elif fresh and state == "registered" and self.reg_alerted:
                self.reg_alerted = False
                alert("asl_reg", f"Node {node} is registered again",
                      f"AllStarLink registration for node {node} is back.", level="ok", key="asl_reg_ok")

def _alerts_loop() -> None:
    watch = _AlertWatch()
    last_check = time.monotonic()
    while not _shutdown_event.wait(30):
        try:
            with _state_lock:
                online = bool(_wd.get("connected"))
            if online:
                _alerts_flush()
            if time.monotonic() - last_check >= 60:
                last_check = time.monotonic()
                watch.tick(time.monotonic())
        except Exception:
            log.exception("Alert check failed -- continuing")

TG_FILE = os.path.join(CONFIG_DIR, "tunnel_guard.json")
TG_STATUS_FILE = "/run/asl_dvs/tunnel_guard.json"
TG_RESTART_WAIT = 240
TG_LATE_UNIT = "44helper-netready-late.service"
TG_WG_CONF = "/etc/wireguard/wg0.conf"
TG_UNIT = "wg-quick@wg0.service"
TG_IFACE = "wg0"
TG_HS_MAX = 180
TG_EVERY = 60
TG_WAIT_HS = 60
TG_BACKOFF = (0, 600, 1800, 3600)
TG_MAX_TRIES = 6
TG_PROBE = "44.0.0.1"
TG_PROBE_WAIT = 6
TG_DV_UNITS = ("netcheck.service", "analog_bridge.service", "Analog_Bridge.service", "mmdvm_bridge.service",
               "MMDVM_Bridge.service", "md380-emu.service", "stfu.service", "STFU.service", "ysfgateway.service",
               "ysfparrot.service", "p25gateway.service", "nxdngateway.service", "ircddbgatewayd.service",
               "webproxy.service")
TG_TEST_STATES = ("/run/44helper-half/state.json", "/run/44helper-fullx/state.json")
_tg_lock = threading.Lock()
_tg_state: Dict[str, object] = {"state": "starting", "detail": "", "hs_age": None, "bad": 0, "tries": 0,
                                "next_at": None, "last_action": "", "last_result": "", "last_at": None,
                                "checked_at": None}

def _tg_defaults() -> Dict[str, object]:
    return {"enabled": True, "bad_checks": 3, "restart_dv": True, "boot_delay": 300}

def _tg_cfg() -> Dict[str, object]:
    cfg = _tg_defaults()
    try:
        data = json.loads(_section_text("tunnel_guard", TG_FILE) or "{}")
    except ValueError:
        data = {}
    if isinstance(data, dict):
        for k in ("enabled", "restart_dv"):
            if isinstance(data.get(k), bool):
                cfg[k] = data[k]
        if isinstance(data.get("bad_checks"), int) and 2 <= data["bad_checks"] <= 10:
            cfg["bad_checks"] = data["bad_checks"]
        if isinstance(data.get("boot_delay"), int) and 60 <= data["boot_delay"] <= 1800:
            cfg["boot_delay"] = data["boot_delay"]
    return cfg

def _tg_validate(raw: object) -> Tuple[Optional[Dict[str, object]], str]:
    if not isinstance(raw, dict):
        return None, "No tunnel watchdog settings given."
    cfg = _tg_cfg()
    for k in ("enabled", "restart_dv"):
        if k in raw:
            if not isinstance(raw[k], bool):
                return None, "Bad on/off value."
            cfg[k] = raw[k]
    if "bad_checks" in raw:
        v = raw["bad_checks"]
        if not isinstance(v, int) or isinstance(v, bool) or not 2 <= v <= 10:
            return None, "Failed checks before acting: 2 to 10."
        cfg["bad_checks"] = v
    if "boot_delay" in raw:
        v = raw["boot_delay"]
        if not isinstance(v, int) or isinstance(v, bool) or not 60 <= v <= 1800:
            return None, "Wait after boot: 60 to 1800 seconds."
        cfg["boot_delay"] = v
    return cfg, ""

def _tg_public() -> Dict[str, object]:
    with _tg_lock:
        st = dict(_tg_state)
    return dict(st, settings=_tg_cfg())

def _tg_set(**changes: object) -> None:
    with _tg_lock:
        _tg_state.update(changes)
        _tg_state["checked_at"] = time.time()
        data = dict(_tg_state)
    try:
        _durable_write(TG_STATUS_FILE, json.dumps(data).encode("utf-8"), dir_mode=0o755)
        os.chmod(TG_STATUS_FILE, 0o644)
    except OSError:
        pass

def _tg_run(argv: List[str], timeout: float = 10) -> Tuple[int, str]:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (subprocess.SubprocessError, OSError) as e:
        return -1, str(e)
    return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()

def _tg_uptime() -> float:
    try:
        return float((_read_text("/proc/uptime") or "0").split()[0])
    except (ValueError, IndexError):
        return 0.0

def _tg_unit_prop(unit: str, prop: str) -> str:
    rc, out = _tg_run(["systemctl", "show", unit, "--property=" + prop, "--value"])
    return out.strip() if rc == 0 else ""

def _tg_test_running() -> bool:
    for path in TG_TEST_STATES:
        try:
            st = json.loads(_read_text(path) or "{}")
        except ValueError:
            continue
        if isinstance(st, dict) and (st.get("armed_at") or st.get("steps")):
            return True
    return False

def _tg_lan_route() -> str:
    rc, out = _tg_run(["ip", "-4", "route", "show", "table", "main", "default"])
    for line in out.splitlines() if rc == 0 else []:
        m = re.search(r"((?:via [0-9.]+ )?dev (\S+))", line)
        if m and not m.group(2).startswith("wg"):
            return m.group(1)
    return ""

def _tg_hs_age() -> Optional[int]:
    rc, out = _tg_run(["wg", "show", TG_IFACE, "latest-handshakes"])
    if rc != 0:
        return None
    stamps = [int(t) for t in re.findall(r"\s(\d+)\s*$", out, re.M)]
    if not stamps or max(stamps) == 0:
        return -1
    return max(0, int(time.time()) - max(stamps))

def _tg_keepalive() -> bool:
    rc, out = _tg_run(["wg", "show", TG_IFACE, "persistent-keepalive"])
    return rc == 0 and any(t.isdigit() and int(t) > 0 for t in out.split())

def _tg_endpoint_ip() -> str:
    rc, out = _tg_run(["wg", "show", TG_IFACE, "endpoints"])
    m = re.search(r"\s(\d+\.\d+\.\d+\.\d+):\d+", out) if rc == 0 else None
    return m.group(1) if m else ""

def _tg_fwmark() -> str:
    rc, out = _tg_run(["wg", "show", TG_IFACE, "fwmark"])
    mark = out.strip() if rc == 0 else ""
    return mark if mark and mark != "off" and re.match(r"^(0x[0-9a-fA-F]+|\d+)$", mark) else ""

def _tg_loop(ip: str) -> bool:
    if not ip:
        return False
    mark = _tg_fwmark()
    rc, out = _tg_run(["ip", "-4", "route", "get", ip] + (["mark", mark] if mark else []))
    toks = out.split()
    return rc == 0 and "dev" in toks[:-1] and toks[toks.index("dev") + 1] == TG_IFACE

def _tg_wait_hs(limit: int) -> bool:
    end = time.monotonic() + limit
    while True:
        age = _tg_hs_age()
        if age is not None and 0 <= age < TG_HS_MAX:
            return True
        if time.monotonic() >= end or _shutdown_event.wait(5):
            return False

def _tg_restart_dv() -> str:
    done, bad = [], []
    for unit in TG_DV_UNITS:
        if _tg_unit_prop(unit, "LoadState") != "loaded" or _tg_unit_prop(unit, "UnitFileState") not in ("enabled", "static"):
            continue
        rc, out = _tg_run(["systemctl", "restart", unit], timeout=90)
        (done if rc == 0 else bad).append(unit.replace(".service", ""))
    msg = ("restarted " + ", ".join(done)) if done else "no DVSwitch services to restart"
    return msg + (("; failed: " + ", ".join(bad)) if bad else "")

class _TunnelGuard:
    def __init__(self) -> None:
        self.bad = 0
        self.tries = 0
        self.next_at = 0.0
        self.acted = False

    def _check(self) -> Tuple[Optional[str], Dict[str, object]]:
        active = _tg_unit_prop(TG_UNIT, "ActiveState")
        if active in ("activating", "deactivating", "reloading"):
            return None, {"state": "waiting", "detail": f"the tunnel is {active}"}
        if active == "failed":
            return "the tunnel unit failed to start", {"hs_age": None}
        if active != "active":
            return None, {"state": "idle", "detail": "the tunnel is stopped; left alone (start it on 44helper's tunnel tab)",
                          "hs_age": None}
        if not os.path.exists(f"/sys/class/net/{TG_IFACE}"):
            return "the tunnel unit is up but wg0 is missing", {"hs_age": None}
        age = _tg_hs_age()
        loop = _tg_loop(_tg_endpoint_ip())
        info: Dict[str, object] = {"hs_age": age}
        if loop:
            return "the tunnel server routes back into wg0 (routing loop)", dict(info, loop=True)
        stale = age == -1 or (age is not None and age >= TG_HS_MAX)
        if stale and not _tg_keepalive():
            _tg_run(["ping", "-c", "1", "-W", "3", "-I", TG_IFACE, TG_PROBE], timeout=6)
            _shutdown_event.wait(TG_PROBE_WAIT)
            age = _tg_hs_age()
            info["hs_age"] = age
            stale = age == -1 or (age is not None and age >= TG_HS_MAX)
            if stale:
                return ("no handshake, even after sending a packet into the tunnel" if age == -1 else
                        f"last handshake {age} s ago, even after sending a packet into the tunnel"), info
        elif age == -1:
            return "no handshake yet", info
        elif stale:
            return f"last handshake {age} s ago", info
        return None, dict(info, state="healthy", detail="handshake " + ("ok" if age is None else f"{age} s ago"))

    def tick(self) -> None:
        cfg = _tg_cfg()
        if not cfg["enabled"]:
            self.bad = 0
            _tg_set(state="off", detail="the tunnel watchdog is off", bad=0)
            return
        if not os.path.exists(TG_WG_CONF) or _tg_unit_prop(TG_UNIT, "UnitFileState") not in ("enabled", "enabled-runtime"):
            self.bad = 0
            _tg_set(state="idle", detail="no tunnel set to start at boot (wg0.conf and wg-quick@wg0 enabled)", bad=0)
            return
        up = _tg_uptime()
        if up < cfg["boot_delay"]:
            if self._boot_loop_fix():
                return
            _tg_set(state="waiting", detail=f"giving the boot order {int(cfg['boot_delay'] - up)} s more")
            return
        if _tg_test_running():
            self.bad = 0
            _tg_set(state="paused", detail="a 44helper half-tunnel or exceptions test is running", bad=0)
            return
        if not _tg_lan_route():
            self.bad = 0
            _tg_set(state="waiting", detail="no normal network route; that isn't a tunnel problem", bad=0)
            return
        problem, info = self._check()
        if problem is None:
            if info.get("state") == "healthy":
                if self.acted:
                    alert("tunnel", "Tunnel is back", "The 44Net tunnel has a handshake again.", level="ok", key="tunnel_back")
                    log.info("Tunnel watchdog: tunnel is back")
                self.bad, self.tries, self.next_at, self.acted = 0, 0, 0.0, False
            else:
                self.bad = 0
            _tg_set(bad=self.bad, tries=self.tries, next_at=None, **{k: v for k, v in info.items() if k != "loop"})
            return
        self.bad += 1
        if self.bad < cfg["bad_checks"] and not info.get("loop"):
            _tg_set(state="watching", detail=f"{problem} ({self.bad} of {cfg['bad_checks']} checks)", bad=self.bad,
                    hs_age=info.get("hs_age"))
            return
        if self.tries >= TG_MAX_TRIES:
            _tg_set(state="gave up", detail=f"{problem}; tried {self.tries} times this boot. Check the tunnel on 44helper.",
                    bad=self.bad, hs_age=info.get("hs_age"))
            return
        now = time.time()
        if now < self.next_at:
            _tg_set(state="backing off", detail=f"{problem}; next try at {time.strftime('%H:%M', time.localtime(self.next_at))}",
                    bad=self.bad, next_at=self.next_at, hs_age=info.get("hs_age"))
            return
        self._act(problem, info, cfg)

    def _boot_loop_fix(self) -> bool:
        if _tg_test_running() or _tg_unit_prop(TG_UNIT, "ActiveState") != "active":
            return False
        route, ip = _tg_lan_route(), _tg_endpoint_ip()
        if not route or not ip or not _tg_loop(ip):
            return False
        rc, out = _tg_run(["ip", "-4", "route", "replace", f"{ip}/32"] + route.split())
        result = f"route {ip}/32 {route}: " + ("added" if rc == 0 else f"failed ({out.strip()})")
        log.warning("Tunnel watchdog: routing loop during boot (the tunnel server routes back into wg0) -- %s", result)
        _tg_set(state="waiting", detail="fixed a routing loop during boot; the boot order has the rest of its time",
                last_action="routing loop during boot", last_result=result, last_at=time.time())
        return True

    def _act(self, problem: str, info: Dict[str, object], cfg: Dict[str, object]) -> None:
        self.acted = True
        steps: List[str] = []
        _tg_set(state="acting", detail=problem)
        log.warning("Tunnel watchdog: %s -- acting (try %d)", problem, self.tries + 1)
        if self.tries == 0:
            alert("tunnel", "Tunnel has no handshake",
                  f"{problem}. The tunnel watchdog is restarting it (a remote SSH or Cockpit session over a full "
                  "tunnel may drop).", key="tunnel_down")
        ok = False
        if info.get("loop"):
            ip, route = _tg_endpoint_ip(), _tg_lan_route()
            if ip and route:
                rc, out = _tg_run(["ip", "-4", "route", "replace", f"{ip}/32"] + route.split())
                steps.append(f"route {ip}/32 {route}: " + ("added" if rc == 0 else f"failed ({out})"))
                ok = rc == 0 and _tg_wait_hs(TG_WAIT_HS)
        if not ok:
            rc, out = _tg_run(["systemctl", "restart", TG_UNIT], timeout=TG_RESTART_WAIT)
            steps.append("tunnel restart: " + ("ok" if rc == 0 else f"failed ({out.splitlines()[-1] if out else rc})"))
            ok = rc == 0 and _tg_wait_hs(TG_WAIT_HS)
        if ok:
            steps.append("handshake back")
            if cfg["restart_dv"] and _tg_unit_prop(TG_LATE_UNIT, "ActiveState") in ("active", "activating"):
                steps.append("DVSwitch services left to 44helper's late follow-up, which is restarting them")
            elif cfg["restart_dv"]:
                steps.append(_tg_restart_dv())
            self.bad, self.tries, self.next_at = 0, 0, 0.0
            result = "; ".join(steps)
            log.info("Tunnel watchdog: recovered: %s", result)
            alert("tunnel", "Tunnel is back", f"The tunnel watchdog fixed it: {result}.", level="ok", key="tunnel_back")
            self.acted = False
            _tg_set(state="healthy", detail="recovered", bad=0, tries=0, next_at=None, last_action=problem,
                    last_result=result, last_at=time.time(), hs_age=_tg_hs_age())
            return
        self.tries += 1
        self.next_at = time.time() + TG_BACKOFF[min(self.tries, len(TG_BACKOFF) - 1)]
        result = "; ".join(steps + ["still no handshake"])
        log.warning("Tunnel watchdog: not fixed (try %d): %s", self.tries, result)
        if self.tries >= TG_MAX_TRIES:
            alert("tunnel", "Tunnel watchdog gave up",
                  f"No handshake after {self.tries} tries this boot ({result}). Check the tunnel on 44helper's tunnel tab.",
                  key="tunnel_gaveup")
        _tg_set(state="backing off" if self.tries < TG_MAX_TRIES else "gave up", detail=problem, bad=self.bad,
                tries=self.tries, next_at=self.next_at, last_action=problem, last_result=result, last_at=time.time())

def _tunnel_guard_loop() -> None:
    guard = _TunnelGuard()
    while not _shutdown_event.wait(TG_EVERY):
        try:
            guard.tick()
        except Exception:
            log.exception("Tunnel watchdog check failed -- continuing")

def _net_reboots_load() -> List[float]:
    try:
        data = json.loads(_read_text(NET_REBOOT_FILE) or "[]")
    except ValueError:
        return []
    if not isinstance(data, list):
        return []
    stamps = sorted(float(t) for t in data if isinstance(t, (int, float)) and not isinstance(t, bool))
    if not stamps:
        return []
    now = max(time.time(), stamps[-1])
    return [t for t in stamps if now - t < NET_REBOOT_WINDOW_SECS]

def _net_reboots_record(when: Optional[float] = None) -> List[float]:
    stamps = _net_reboots_load() + [time.time() if when is None else when]
    try:
        os.makedirs(os.path.dirname(NET_REBOOT_FILE), exist_ok=True)
        atomic_write(NET_REBOOT_FILE, json.dumps(stamps), mode=0o644)
    except OSError as e:
        log.warning("Couldn't record the reboot in %s: %s", NET_REBOOT_FILE, e)
    return stamps

def _net_reboots_public() -> Dict[str, object]:
    stamps = _net_reboots_load()
    return {"count": len(stamps), "limit": NET_REBOOT_LIMIT, "window_secs": NET_REBOOT_WINDOW_SECS,
            "reset_at": (stamps[0] + NET_REBOOT_WINDOW_SECS) if stamps else None}

NET_LOSS_BOOT_GRACE = 600
_net_grace_logged = False

def _net_loss_boot_grace_over() -> bool:
    global _net_grace_logged
    up = _tg_uptime()
    if up >= NET_LOSS_BOOT_GRACE:
        return True
    if not _net_grace_logged:
        _net_grace_logged = True
        log.warning("No network, but the Pi booted %d s ago: no shutdown or reboot until %d s after boot "
                    "(the router may still be starting)", int(up), NET_LOSS_BOOT_GRACE)
    return False

def _net_loss_act(down_secs: int) -> bool:
    if NETWORK_LOSS_ACTION != "reboot":
        _recorder_final("no_conn")
        do_shutdown(f"No network connection for {down_secs}s", trigger="no_conn")
        return True
    done = _net_reboots_load()
    if len(done) >= NET_REBOOT_LIMIT:
        return False
    stamps = _net_reboots_record()
    _recorder_final("no_conn")
    do_shutdown(f"No network connection for {down_secs}s — rebooting "
                f"(reboot {len(stamps)} of {NET_REBOOT_LIMIT} allowed in {NET_REBOOT_WINDOW_SECS // 3600} h)",
                trigger="no_conn", action="reboot")
    return True

_health_lock = threading.Lock()
_health: Dict[str, object] = {"date": None, "blips": 0, "drops": 0, "chip_stalls": None,
                              "last_stall_at": None, "last_stall_line": None}
_chip_lines: List[Dict[str, object]] = []
_STALL_RE = re.compile(r"timeout|timed out|err=-110|error -110|halted|crashed|firmware trap", re.I)

def _today() -> str:
    return time.strftime("%Y-%m-%d")

def _health_roll_locked() -> None:
    today = _today()
    if _health["date"] != today:
        stalls = 0 if _health["chip_stalls"] is not None else None
        _health.update(date=today, blips=0, drops=0, chip_stalls=stalls,
                       last_stall_at=None, last_stall_line=None)

def _health_save_locked() -> None:
    try:
        os.makedirs(SHUTDOWN_STATE_DIR, exist_ok=True)
        body = json.dumps({"date": _health["date"], "blips": _health["blips"],
                           "drops": _health["drops"]})
        atomic_write(HEALTH_FILE, body, mode=0o644)
    except OSError as e:
        log.debug("Couldn't write %s: %s", HEALTH_FILE, e)

def _health_load() -> None:
    try:
        data = json.loads(_read_text(HEALTH_FILE) or "null")
    except ValueError:
        data = None
    with _health_lock:
        _health_roll_locked()
        if isinstance(data, dict) and data.get("date") == _health["date"]:
            for key in ("blips", "drops"):
                if isinstance(data.get(key), int) and data[key] >= 0:
                    _health[key] = data[key]

def _health_incr(key: str) -> None:
    with _health_lock:
        _health_roll_locked()
        _health[key] = int(_health.get(key) or 0) + 1
        _health_save_locked()

def _health_public(full: bool = False) -> Dict[str, object]:
    with _health_lock:
        _health_roll_locked()
        out = dict(_health)
        if full:
            out["chip_lines"] = [dict(x) for x in _chip_lines]
    return out

_auth_pending_since: Optional[float] = None

def _auth_watch_tick() -> None:
    global _auth_pending_since
    since = _auth_pending_since
    if since is None or time.monotonic() - since < AUTH_WARN_SECS:
        return
    _auth_pending_since = None
    state = _nm_device_state() or ""
    if not state.startswith("connected"):
        log.warning("WiFi still hasn't joined %ds after the password handshake started "
                    "-- the saved password may be wrong or changed", AUTH_WARN_SECS)

def _kmsg_parse(raw: bytes) -> Optional[Tuple[float, str]]:
    try:
        head, _, msg = raw.decode("utf-8", "replace").partition(";")
        ts_us = int(head.split(",")[2])
    except (ValueError, IndexError):
        return None
    return ts_us / 1e6, msg.split("\n", 1)[0].strip()

def _kmsg_loop() -> None:
    try:
        fd = os.open("/dev/kmsg", os.O_RDONLY | os.O_NONBLOCK)
    except OSError as e:
        log.info("WiFi chip stall counting is off (can't read the kernel log: %s)", e)
        return
    try:
        up = float((_read_text("/proc/uptime") or "0").split()[0])
    except ValueError:
        up = 0.0
    boot_wall = time.time() - up
    midnight = time.mktime(time.strptime(_today(), "%Y-%m-%d"))
    last_ts = -1e9
    backlog = True
    backlog_count = 0
    warned_at, unlogged = -1e9, 0
    with _health_lock:
        _health_roll_locked()
        _health["chip_stalls"] = int(_health["chip_stalls"] or 0)
    try:
        while not _shutdown_event.is_set():
            try:
                raw = os.read(fd, 8192)
            except BlockingIOError:
                if backlog:
                    backlog = False
                    if backlog_count:
                        log.info("Kernel log shows %d WiFi chip stall(s) earlier today", backlog_count)
                select.select([fd], [], [], 1.0)
                continue
            except BrokenPipeError:
                continue
            except OSError as e:
                log.warning("Kernel log reader stopped: %s", e)
                return
            parsed = _kmsg_parse(raw)
            if not parsed:
                continue
            ts, text = parsed
            if "brcmf" in text and ("for chip " in text or "Firmware: " in text):
                _pi_chip_boot_lines[("fw" if "Firmware: " in text else "chip")] = text[:300]
            if "brcmf" not in text or not _STALL_RE.search(text):
                continue
            at = boot_wall + ts
            if backlog and at < midnight:
                last_ts = ts
                continue
            new_stall = ts - last_ts > 2.0
            last_ts = ts
            with _health_lock:
                _health_roll_locked()
                _chip_lines.append({"at": at, "text": text[:300]})
                del _chip_lines[:-20]
                if new_stall:
                    _health["chip_stalls"] = int(_health["chip_stalls"] or 0) + 1
                    _health["last_stall_at"] = at
                    _health["last_stall_line"] = text[:300]
            if not new_stall:
                continue
            if backlog:
                backlog_count += 1
                continue
            now = time.monotonic()
            if now - warned_at >= 60:
                more = f" ({unlogged} more since the last note)" if unlogged else ""
                log.warning("WiFi chip stall: %s%s", text[:200], more)
                warned_at, unlogged = now, 0
            else:
                unlogged += 1
    finally:
        os.close(fd)

_pi_chip_boot_lines: Dict[str, str] = {}
_pi_chip_cache: Optional[Dict[str, object]] = None
_ap_chip_cache: Dict[str, object] = {"bssid": None, "info": None, "tried": -1e9}
_SDIO_CHIPS = {"0xa9a6": "BCM43430/BCM43436", "0x4345": "BCM43455"}
_CHIP_OUIS = {
    "00:10:18": "Broadcom", "00:90:4c": "Broadcom",
    "00:03:7f": "Qualcomm Atheros", "00:13:74": "Qualcomm Atheros",
    "8c:fd:f0": "Qualcomm", "00:0a:f5": "Qualcomm",
    "00:0c:e7": "MediaTek", "00:0c:43": "MediaTek (Ralink)",
    "00:e0:4c": "Realtek", "00:50:43": "Marvell", "00:26:86": "Quantenna",
}
_OUI_FILES = ("/usr/share/ieee-data/oui.txt", "/var/lib/ieee-data/oui.txt",
              "/usr/share/misc/oui.txt", "/usr/share/nmap/nmap-mac-prefixes")

def _drvinfo() -> Dict[str, str]:
    buf = array.array("B", struct.pack("I", 0x00000003) + bytes(192))
    addr, _n = buf.buffer_info()
    ifr = struct.pack("16sP", INTERFACE.encode()[:15], addr)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            fcntl.ioctl(sock.fileno(), 0x8946, ifr)
    except OSError:
        return {}
    raw = buf.tobytes()
    field = lambda a: raw[a:a + 32].split(b"\0", 1)[0].decode("utf-8", "replace").strip()
    return {"driver": field(4), "version": field(36), "firmware": field(68), "bus": field(100)}

def _chip_from_line(text: str) -> Optional[str]:
    m = re.search(r"for chip (\S+)", text) or re.search(r"Firmware: (\S+)", text)
    return m.group(1) if m else None

def _pi_chip_info() -> Dict[str, object]:
    global _pi_chip_cache
    if _pi_chip_cache is not None and _pi_chip_cache.get("chip"):
        return _pi_chip_cache
    dev = f"/sys/class/net/{INTERFACE}/device"
    info: Dict[str, object] = {"chip": None, "maker": None, "source": None}
    d = _drvinfo()
    info.update(driver=d.get("driver") or _roam_state().get("driver"),
                firmware=d.get("firmware") or None, bus=d.get("bus") or None)
    lines = dict(_pi_chip_boot_lines)
    brcm = str(info.get("driver") or "").startswith("brcm")
    if not lines and (_is_pi() or brcm) and shutil.which("journalctl") and _pi_chip_cache is None:
        txt = _run_text(["journalctl", "-k", "-b", "-o", "cat", "--no-pager"], timeout=15)
        for line in txt.splitlines():
            if "brcmf" in line and ("for chip " in line or "Firmware: " in line):
                lines["fw" if "Firmware: " in line else "chip"] = line.strip()[:300]
    chip = _chip_from_line(lines.get("chip", "")) or _chip_from_line(lines.get("fw", ""))
    if chip:
        info.update(chip=chip, maker="Broadcom/Cypress/Infineon", source="kernel boot log")
        if not info["firmware"] and lines.get("fw"):
            m = re.search(r"version (\S+)", lines["fw"])
            info["firmware"] = m.group(1) if m else None
    else:
        vendor = (_read_text(dev + "/vendor") or "").strip().lower()
        device = (_read_text(dev + "/device") or "").strip().lower()
        if vendor == "0x02d0" and device:
            info.update(chip=_SDIO_CHIPS.get(device, f"Broadcom SDIO chip {device}"),
                        maker="Broadcom/Cypress/Infineon", source="chip ID")
        else:
            usb = os.path.realpath(dev + "/..")
            maker = (_read_text(usb + "/manufacturer") or "").strip()
            product = (_read_text(usb + "/product") or "").strip()
            ids = [(_read_text(usb + f) or "").strip() for f in ("/idVendor", "/idProduct")]
            if product or maker:
                info.update(chip=product or None, maker=maker or None, source="USB adapter")
            if all(ids):
                info["usb_id"] = f"{ids[0]}:{ids[1]}"
    _pi_chip_cache = info
    return info

def _oui_vendor(mac: str) -> Optional[str]:
    hexes = re.sub(r"[^0-9A-Fa-f]", "", mac or "").upper()
    if len(hexes) < 6:
        return None
    dashed, plain = "-".join(hexes[i:i + 2] for i in (0, 2, 4)), hexes[:6]
    for path in _OUI_FILES:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    if line.startswith(dashed) and "(hex)" in line:
                        return line.split("(hex)", 1)[1].strip() or None
                    if line.startswith(plain + " ") or line.startswith(plain + "\t"):
                        return line[6:].strip() or None
        except OSError:
            continue
    return None

def _parse_scan_dump(txt: str, bssid: Optional[str]) -> Optional[Dict[str, object]]:
    blocks = re.split(r"(?m)^BSS ", txt)
    pick = None
    for b in blocks[1:]:
        head = b.split("\n", 1)[0].lower()
        if "-- associated" in head or (bssid and head.startswith(bssid.lower())):
            pick = b
            if "-- associated" in head:
                break
    if pick is None:
        return None
    mac = pick[:17].lower()
    wps: Dict[str, str] = {}
    for key, name in (("Manufacturer", "maker"), ("Model", "model"), ("Model Number", "model_number"),
                      ("Device name", "device_name")):
        m = re.search(r"\*\s*" + key + r":\s*(.+)", pick)
        if m and m.group(1).strip():
            wps[name] = m.group(1).strip()[:80]
    ouis = [o.lower() for o in re.findall(r"Vendor specific: OUI ([0-9a-f]{2}:[0-9a-f]{2}:[0-9a-f]{2})", pick, re.I)]
    chips: List[str] = []
    for o in ouis:
        name = _CHIP_OUIS.get(o)
        if name and name not in chips:
            chips.append(name)
    local = bool(int(mac[:2], 16) & 2) if re.match(r"[0-9a-f]{2}:", mac) else False
    return {"bssid": mac, "wps": wps, "chip_guess": chips, "local_mac": local,
            "mac_vendor": None if local else _oui_vendor(mac)}

def _ap_chip_info(bssid: Optional[str]) -> Optional[Dict[str, object]]:
    c = _ap_chip_cache
    now = time.monotonic()
    if c["info"] is not None and (bssid is None or c["bssid"] == bssid):
        return c["info"]
    if c["bssid"] == bssid and now - float(c["tried"]) < 60:
        return None
    c.update(bssid=bssid, tried=now, info=None)
    if not shutil.which("iw"):
        return None
    info = _parse_scan_dump(_run_text(["iw", "dev", INTERFACE, "scan", "dump"], timeout=8), bssid)
    if info is not None:
        c.update(bssid=bssid or info["bssid"], info=info)
    return info

def _roam_state() -> Dict[str, object]:
    try:
        driver = os.path.basename(os.readlink(f"/sys/class/net/{INTERFACE}/device/driver"))
    except OSError:
        driver = None
    live_txt = (_read_text("/sys/module/brcmfmac/parameters/roamoff") or "").strip()
    live = None if not live_txt else live_txt in ("1", "Y", "y")
    ours = (_read_text(ROAM_MODPROBE) or "").startswith("# Written by wifimon")
    return {"driver": driver, "roam_off_now": live, "roam_off_next_boot": ours}

def _watchdog_loop() -> None:
    wifi_networks = load_wifi_networks()
    if wifi_networks:
        log.info("Loaded %d known WiFi network(s) from %s for aggressive reconnect",
                  len(wifi_networks), CONFIG_FILE)
    else:
        log.info("No WiFi networks configured in %s — reconnect feature is idle", CONFIG_FILE)
    _wd_update(networks_configured=len(wifi_networks))

    down_since: Optional[float] = None
    low_voltage_since: Optional[float] = None
    last_good_ssid: Optional[str] = None
    last_reconnect_attempt: Optional[float] = None
    last_tagged: Optional[str] = None
    misses = 0
    first_miss_at: Optional[float] = None
    head_start_noted = False
    ever_online = False
    nm_busy_since: Optional[float] = None
    nm_step_in_noted = False
    net_reboot_held = False

    global _loop_beat
    while not _shutdown_event.is_set():
        loop_start = time.monotonic()
        _loop_beat = loop_start

        try:
            if _networks_changed.is_set():
                _networks_changed.clear()
                wifi_networks = load_wifi_networks()
                _wd_update(networks_configured=len(wifi_networks))
                log.info("Reloaded %d known WiFi network(s)", len(wifi_networks))
                last_tagged = None

            if _timers_reset.is_set():
                _timers_reset.clear()
                if down_since is not None:
                    down_since = loop_start
                    _wd_update(down_since_mono=loop_start)
                if low_voltage_since is not None:
                    low_voltage_since = loop_start
                    _wd_update(lowv_since_mono=loop_start)
                log.info("Watchdog settings changed — running countdowns restarted")

            low_v = _check_voltage()
            if low_v is not None and not VOLTAGE_WATCHDOG_ON:
                if low_voltage_since is not None:
                    log.info("Voltage watchdog is off — low-voltage timer stopped")
                    low_voltage_since = None
                _wd_update(lowv_since_mono=None, low_v=low_v)
            elif low_v is not None:
                if low_voltage_since is None:
                    low_voltage_since = loop_start
                    log.warning("Low voltage: %.4fV — starting timer", low_v)
                    _wd_update(lowv_since_mono=loop_start, low_v=low_v)
                elif (loop_start - low_voltage_since) >= LOW_VOLTAGE_SHUTDOWN_SECS:
                    _recorder_final("low_voltage")
                    do_shutdown(f"Low voltage ({low_v:.4f}V) sustained for {LOW_VOLTAGE_SHUTDOWN_SECS}s",
                                trigger="low_voltage")
                    break
                else:
                    _wd_update(low_v=low_v)
            else:
                if low_voltage_since is not None:
                    log.info("Voltage restored to normal")
                    low_voltage_since = None
                    _wd_update(lowv_since_mono=None, low_v=None)

            connected = is_connected()
            _wd_update(connected=connected, last_check_at=time.time())
            if net_reboot_held and (connected or down_since is None or NETWORK_LOSS_ACTION != "reboot"):
                net_reboot_held = False
                _wd_update(net_reboot_held=False)
            if connected:
                ever_online = True
                if misses and down_since is None:
                    log.info("Brief blip: %d missed check(s), back without a drop", misses)
                    _health_incr("blips")
                misses, first_miss_at = 0, None
                head_start_noted, nm_busy_since, nm_step_in_noted = False, None, False
                if down_since is not None:
                    _ps_check.set()
                    log.info("Network restored")
                    down_since = None
                    last_reconnect_attempt = None
                    _wd_update(down_since_mono=None, last_restore_at=time.time())
                ssid_now = _current_ssid()
                if ssid_now:
                    last_good_ssid = ssid_now
                    _wd_update(last_good_ssid=ssid_now)
                    if ssid_now != last_tagged:
                        last_tagged = ssid_now
                        _set_network_status(ssid_now, "known_good")
                if _ps_check.is_set():
                    _ps_check.clear()
                    _keep_powersave_check()
            elif not WIFI_WATCHDOG_ON or not wifi_networks:
                misses, first_miss_at = 0, None
                head_start_noted, nm_busy_since, nm_step_in_noted = False, None, False
                if down_since is not None:
                    log.info("WiFi watchdog %s — shutdown timer stopped, no reconnects",
                             "is off" if not WIFI_WATCHDOG_ON else "has no saved networks")
                    down_since = None
                    last_reconnect_attempt = None
                    _wd_update(down_since_mono=None)
            elif _grace_remaining() > 0 or _hotspot_active():
                misses, first_miss_at = 0, None
                head_start_noted, nm_busy_since, nm_step_in_noted = False, None, False
                if down_since is not None:
                    log.info("Shutdown timer paused — dashboard change in progress")
                    down_since = None
                    last_reconnect_attempt = None
                    _wd_update(down_since_mono=None)
            else:
                link_up = _has_carrier()
                if first_miss_at is None:
                    first_miss_at = loop_start
                misses += 1
                if down_since is None and link_up and misses < MISSES_BEFORE_LOST:
                    log.debug("Connection check missed (%d of %d) — WiFi link still up, waiting",
                              misses, MISSES_BEFORE_LOST)
                else:
                    if down_since is None:
                        down_since = first_miss_at
                        if _tg_uptime() < NET_LOSS_BOOT_GRACE and not ever_online:
                            log.info("No network yet after boot -- waiting for it (no shutdown or reboot in the first "
                                     "%d min)", NET_LOSS_BOOT_GRACE // 60)
                        else:
                            log.warning("Network lost — starting shutdown timer")
                            _health_incr("drops")
                        _wd_update(down_since_mono=down_since, last_drop_at=time.time())
                    if (loop_start - down_since) >= NO_CONN_SHUTDOWN_SECS and _net_loss_boot_grace_over():
                        if _net_loss_act(NO_CONN_SHUTDOWN_SECS):
                            break
                        if not net_reboot_held:
                            net_reboot_held = True
                            _wd_update(net_reboot_held=True)
                            log.warning("No network for %ds, but wifimon already rebooted %d times in %d h — "
                                        "staying up and still trying to reconnect", NO_CONN_SHUTDOWN_SECS,
                                        NET_REBOOT_LIMIT, NET_REBOOT_WINDOW_SECS // 3600)

                    stuck = link_up and (loop_start - down_since) >= STUCK_LINK_SECS
                    waiting = False
                    if wifi_networks and not link_up:
                        if (loop_start - down_since) < NM_HEAD_START_SECS and not _boot_join_now():
                            waiting = True
                            if not head_start_noted:
                                head_start_noted = True
                                log.info("Waiting up to %ds for the WiFi to rejoin by itself",
                                         NM_HEAD_START_SECS)
                    step_in = False
                    if wifi_networks and (not link_up or stuck) and not waiting:
                        if _nm_busy():
                            if nm_busy_since is None:
                                nm_busy_since = loop_start
                            if (loop_start - nm_busy_since) < NM_BUSY_MAX_SECS:
                                waiting = True
                            else:
                                step_in = True
                                if not nm_step_in_noted:
                                    nm_step_in_noted = True
                                    log.warning("NetworkManager has been joining for %ds — wifimon is stepping in",
                                                NM_BUSY_MAX_SECS)
                        else:
                            nm_busy_since = None
                    if wifi_networks and (not link_up or stuck) and not waiting and (
                        last_reconnect_attempt is None
                        or (loop_start - last_reconnect_attempt) >= RECONNECT_INTERVAL_SECS
                    ):
                        last_reconnect_attempt = loop_start
                        maybe_reconnect(wifi_networks, last_good_ssid, allow_rejoin=stuck,
                                        interrupt_nm=step_in)

            _auth_watch_tick()
            _recorder_tick(down_since, low_voltage_since, time.monotonic())
        except Exception:
            log.exception("Watchdog pass failed — continuing with the next pass")
            _wd_incr("loop_errors")

        elapsed = time.monotonic() - loop_start
        if _shutdown_event.wait(timeout=max(0.1, CHECK_INTERVAL - elapsed)):
            break

_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")

def _read_text(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None

def _read_sys(name: str) -> Optional[str]:
    txt = _read_text(f"/sys/class/net/{INTERFACE}/{name}")
    return txt.strip() if txt is not None else None

def _run_text(cmd: List[str], timeout: float = 5) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (subprocess.SubprocessError, OSError):
        return ""
    return r.stdout if r.returncode == 0 else ""

def _to_int(s: Optional[str]) -> Optional[int]:
    try:
        return int(str(s).strip())
    except (TypeError, ValueError):
        return None

def _first_num(s: Optional[str]) -> Optional[float]:
    m = _NUM_RE.search(s or "")
    return float(m.group(0)) if m else None

def _first_int(s: Optional[str]) -> Optional[int]:
    v = _first_num(s)
    return int(v) if v is not None else None

def _parse_proc_wireless(text: str, iface: str) -> Dict[str, object]:
    for line in text.splitlines():
        head, sep, rest = line.strip().partition(":")
        if not sep or head.strip() != iface:
            continue
        parts = rest.split()
        if len(parts) < 4:
            return {}

        def num(tok: str) -> Optional[float]:
            try:
                return float(tok.rstrip("."))
            except ValueError:
                return None

        link, level, noise = num(parts[1]), num(parts[2]), num(parts[3])
        if level is not None and level > 0:
            level -= 256
        if noise is not None and noise > 0:
            noise -= 256
        if noise is not None and (noise <= -256 or noise == 0):
            noise = None
        return {"link_quality": link, "proc_signal_dbm": level, "noise_dbm": noise}
    return {}

def _parse_iw_link(text: str) -> Dict[str, object]:
    if not text.strip():
        return {}
    if text.strip().startswith("Not connected"):
        return {"linked": False}
    out: Dict[str, object] = {"linked": True}
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("Connected to "):
            fields = line.split()
            if len(fields) >= 3:
                out["bssid"] = fields[2].lower()
        elif line.startswith("SSID:"):
            out["ssid_iw"] = line[5:].strip() or None
        elif line.startswith("freq:"):
            out["freq_mhz"] = _first_int(line[5:])
        elif line.startswith("signal:"):
            out["signal_dbm"] = _first_num(line[7:])
        elif line.startswith("rx bitrate:"):
            out["rx_bitrate"] = _first_num(line[11:])
        elif line.startswith("tx bitrate:"):
            out["tx_bitrate"] = _first_num(line[11:])
    return out

def _parse_station_dump(text: str) -> Dict[str, object]:
    out: Dict[str, object] = {}
    stations = 0
    for raw in text.splitlines():
        if raw.startswith("Station "):
            stations += 1
            if stations > 1:
                break
            continue
        key, sep, value = raw.strip().partition(":")
        if not sep:
            continue
        key = key.strip()
        if key == "connected time":
            out["connected_secs"] = _first_int(value)
        elif key == "tx packets":
            out["tx_packets"] = _first_int(value)
        elif key == "tx retries":
            out["tx_retries"] = _first_int(value)
        elif key == "tx failed":
            out["tx_failed"] = _first_int(value)
        elif key == "beacon loss":
            out["beacon_loss"] = _first_int(value)
    return out

def _freq_band_channel(freq: Optional[int]) -> Tuple[Optional[str], Optional[int]]:
    if not freq:
        return None, None
    if 2400 <= freq <= 2500:
        return "2.4 GHz", (14 if freq == 2484 else (freq - 2407) // 5)
    if 4900 <= freq < 5925:
        return "5 GHz", (freq - 5000) // 5
    if 5925 <= freq <= 7125:
        return "6 GHz", (freq - 5950) // 5
    return None, None

def _nmcli_split(line: str) -> List[str]:
    fields: List[str] = []
    cur: List[str] = []
    i = 0
    while i < len(line):
        c = line[i]
        if c == "\\" and i + 1 < len(line):
            cur.append(line[i + 1])
            i += 2
            continue
        if c == ":":
            fields.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    fields.append("".join(cur))
    return fields

def _nm_scan_lines() -> List[List[str]]:
    txt = _run_text(["nmcli", "-t", "-f", "IN-USE,SSID,BSSID,CHAN,FREQ,SIGNAL,SECURITY",
                     "device", "wifi", "list", "ifname", INTERFACE, "--rescan", "no"],
                    timeout=8)
    return [f for f in (_nmcli_split(line) for line in txt.splitlines()) if len(f) >= 7]

def _nmcli_active_ap(lines: Optional[List[List[str]]] = None) -> Dict[str, object]:
    for f in (lines if lines is not None else _nm_scan_lines()):
        if f[0].strip() == "*":
            sec = f[6].strip()
            return {
                "nm_ssid": f[1] or None,
                "nm_bssid": f[2].strip().lower() or None,
                "nm_channel": _first_int(f[3]),
                "nm_freq_mhz": _first_int(f[4]),
                "signal_pct": _first_int(f[5]),
                "security": sec if sec and sec != "--" else "Open",
            }
    return {}

def _nmcli_device_info() -> Tuple[Optional[str], List[str]]:
    txt = _run_text(["nmcli", "-t", "-f", "GENERAL.CONNECTION,IP4.DNS",
                     "device", "show", INTERFACE])
    profile: Optional[str] = None
    dns: List[str] = []
    for line in txt.splitlines():
        parts = _nmcli_split(line)
        key, value = parts[0], ":".join(parts[1:]).strip()
        if key == "GENERAL.CONNECTION":
            profile = value if value and value != "--" else None
        elif key.startswith("IP4.DNS") and value:
            dns.append(value)
    return profile, dns

def _nmcli_radio() -> Optional[bool]:
    state = _run_text(["nmcli", "radio", "wifi"]).strip().lower()
    if state == "enabled":
        return True
    if state == "disabled":
        return False
    return None

def _ip4_address() -> Dict[str, object]:
    txt = _run_text(["ip", "-4", "-o", "addr", "show", "dev", INTERFACE])
    m = re.search(r"\binet\s+([\d.]+)/(\d+)", txt)
    if not m:
        return {"ip4": None, "ip4_prefix": None}
    return {"ip4": m.group(1), "ip4_prefix": int(m.group(2))}

def _resolv_dns() -> List[str]:
    txt = _read_text("/etc/resolv.conf") or ""
    out = []
    for line in txt.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0] == "nameserver":
            out.append(fields[1])
    return out

def _rfkill_wlan() -> Tuple[Optional[bool], Optional[bool]]:
    base = "/sys/class/rfkill"
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return None, None
    soft: Optional[bool] = None
    hard: Optional[bool] = None
    for name in names:
        kind = _read_text(os.path.join(base, name, "type"))
        if not kind or kind.strip() != "wlan":
            continue
        s = _read_text(os.path.join(base, name, "soft"))
        h = _read_text(os.path.join(base, name, "hard"))
        soft = bool(soft) or (s is not None and s.strip() == "1")
        hard = bool(hard) or (h is not None and h.strip() == "1")
    return soft, hard

def _reg_country() -> Optional[str]:
    m = re.search(r"^country\s+([A-Z0-9]{2}):", _run_text(["iw", "reg", "get"]), re.M)
    return m.group(1) if m else None

def _power_save() -> Optional[bool]:
    m = re.search(r"Power save:\s*(on|off)",
                  _run_text(["iw", "dev", INTERFACE, "get", "power_save"]), re.I)
    return (m.group(1).lower() == "on") if m else None

def _wpa_sec(flags: str) -> str:
    for word in ("SAE", "WPA2", "WPA", "WEP"):
        if word in flags:
            return "WPA3" if word == "SAE" else word
    return "--"

def _wpa_cli_ok(args: List[str], timeout: float = 15) -> Tuple[bool, str]:
    try:
        r = subprocess.run(["wpa_cli", "-i", INTERFACE] + args, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    out = (r.stdout or "").strip()
    return out == "OK", out or (r.stderr or "").strip()

_WPA_STATE_MAP = {"COMPLETED": "connected", "SCANNING": "connecting", "AUTHENTICATING": "connecting",
                  "ASSOCIATING": "connecting", "ASSOCIATED": "connecting", "4WAY_HANDSHAKE": "connecting",
                  "GROUP_HANDSHAKE": "connecting", "DISCONNECTED": "disconnected", "INACTIVE": "disconnected",
                  "INTERFACE_DISABLED": "disconnected"}

def _wpa_socket(name: str) -> bool:
    return any(os.path.exists(os.path.join(d, name)) for d in ("/run/wpa_supplicant", "/var/run/wpa_supplicant"))

def _wpa_missing_msg(name: str) -> str:
    return (f"wpa_supplicant isn't running for {name}. On Debian, make sure its config is in "
            f"/etc/wpa_supplicant/wpa_supplicant-{name}.conf (or wpa-conf is set for {name} in "
            f"/etc/network/interfaces), then run: systemctl enable --now wpa_supplicant@{name}")

def _wpa_status(name: str) -> Tuple[Optional[str], Optional[str]]:
    if not _wpa_socket(name):
        return "no supplicant", None
    kv: Dict[str, str] = {}
    for line in _run_text(["wpa_cli", "-i", name, "status"], timeout=8).splitlines():
        k, sep, v = line.partition("=")
        if sep:
            kv[k.strip()] = v.strip()
    st = kv.get("wpa_state")
    if not st:
        return None, None
    return _WPA_STATE_MAP.get(st, "unknown"), kv.get("ssid") or None

def _wpa_on(name: str, args: List[str], timeout: float = 15) -> Tuple[bool, str]:
    if not _wpa_socket(name):
        return False, _wpa_missing_msg(name)
    try:
        r = subprocess.run(["wpa_cli", "-i", name] + args, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    out = (r.stdout or "").strip()
    return out == "OK", out or (r.stderr or "").strip()

def _no_wifi_tool() -> Tuple[bool, str]:
    return False, ("No supported WiFi tool is running here: NetworkManager, or wpa_supplicant with wpa_cli. "
                   "Install one from the System tools card.")

def _radio_set(on: bool) -> Tuple[bool, str]:
    if _nm_on():
        return _nmcli_ok(["radio", "wifi", "on" if on else "off"])
    if not shutil.which("rfkill"):
        return False, "rfkill is not installed. Install it from the System tools card first."
    return _nmcli_free_run(["rfkill", "unblock" if on else "block", "wlan"], timeout=15)

def _dev_disconnect(name: str) -> Tuple[bool, str]:
    if _nm_on():
        return _nmcli_ok(["device", "disconnect", name])
    if _wifi_backend() != "wpa_cli":
        return _no_wifi_tool()
    return _wpa_on(name, ["disconnect"])

def _dev_connect(name: str) -> Tuple[bool, str]:
    if _nm_on():
        return _nmcli_ok(["device", "connect", name], timeout=45)
    if _wifi_backend() != "wpa_cli":
        return _no_wifi_tool()
    return _wpa_on(name, ["reconnect"], timeout=45)

def _wpa_scan_lines(current: Optional[str]) -> List[List[str]]:
    lines: List[List[str]] = []
    for row in _run_text(["wpa_cli", "-i", INTERFACE, "scan_results"], timeout=10).splitlines():
        parts = row.split("\t")
        if len(parts) < 5 or parts[0] == "bssid":
            continue
        bssid, freq, signal, flags, ssid = parts[0], parts[1], parts[2], parts[3], "\t".join(parts[4:])
        in_use = "*" if current and ssid == current else ""
        dbm = _first_int(signal)
        pct = max(0, min(100, 2 * (dbm + 100))) if dbm is not None and dbm < 0 else (dbm or 0)
        lines.append([in_use, ssid, bssid, "", freq, str(pct), _wpa_sec(flags)])
    return lines

def _adapter_info(name: str) -> Dict[str, Optional[str]]:
    dev = f"/sys/class/net/{name}/device"
    info: Dict[str, Optional[str]] = {"driver": None, "bus": None, "usb_id": None, "maker": None, "product": None}
    try:
        info["driver"] = os.path.basename(os.readlink(dev + "/driver")) or None
    except OSError:
        pass
    if os.path.islink(dev + "/subsystem"):
        info["bus"] = os.path.basename(os.path.realpath(dev + "/subsystem")) or None
    if info["bus"] == "usb":
        parent = os.path.realpath(dev + "/..")
        vendor = (_read_text(parent + "/idVendor") or "").strip()
        product_id = (_read_text(parent + "/idProduct") or "").strip()
        if vendor and product_id:
            info["usb_id"] = f"{vendor}:{product_id}"
        info["maker"] = (_read_text(parent + "/manufacturer") or "").strip() or None
        info["product"] = (_read_text(parent + "/product") or "").strip() or None
    return info

def _wifi_devices() -> List[Dict[str, object]]:
    if _nm_on():
        out: List[Dict[str, object]] = []
        txt = _run_text(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"])
        for line in txt.splitlines():
            f = _nmcli_split(line)
            if len(f) >= 4 and f[1] == "wifi":
                conn = f[3].strip()
                out.append({"device": f[0], "kind": "wifi", "state": f[2],
                            "connection": conn if conn and conn != "--" else None,
                            "hw": _adapter_key(f[0]), **_adapter_info(f[0])})
        return out
    out = []
    try:
        names = sorted(os.listdir("/sys/class/net"))
    except OSError:
        return out
    for name in names:
        if os.path.isdir(f"/sys/class/net/{name}/wireless"):
            state = (_read_text(f"/sys/class/net/{name}/operstate") or "").strip() or None
            conn = None
            if _wifi_backend() == "wpa_cli":
                wpa_state, ssid = _wpa_status(name)
                if wpa_state is not None:
                    state, conn = wpa_state, ssid
            out.append({"device": name, "kind": "wifi", "state": state, "connection": conn,
                        "hw": _adapter_key(name), **_adapter_info(name)})
    return out

def _eth_cable(name: str) -> Optional[bool]:
    txt = _read_text(f"/sys/class/net/{name}/carrier")
    return None if txt is None else txt.strip() == "1"

def _eth_devices() -> List[Dict[str, object]]:
    out: List[Dict[str, object]] = []
    if _nm_on():
        txt = _run_text(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"])
        for line in txt.splitlines():
            f = _nmcli_split(line)
            if len(f) >= 4 and f[1] == "ethernet" and _IFACE_RE.match(f[0]):
                conn = f[3].strip()
                out.append({"device": f[0], "kind": "ethernet", "state": f[2],
                            "connection": conn if conn and conn != "--" else None,
                            "cable": _eth_cable(f[0]), "hw": _adapter_key(f[0]), **_adapter_info(f[0])})
        return out
    try:
        names = sorted(os.listdir("/sys/class/net"))
    except OSError:
        return out
    for name in names:
        base = f"/sys/class/net/{name}"
        if os.path.isdir(base + "/wireless") or not os.path.exists(base + "/device") or not _IFACE_RE.match(name):
            continue
        if (_read_text(base + "/type") or "").strip() != "1":
            continue
        out.append({"device": name, "kind": "ethernet",
                    "state": (_read_text(base + "/operstate") or "").strip() or None, "connection": None,
                    "cable": _eth_cable(name), "hw": _adapter_key(name), **_adapter_info(name)})
    return out

def _net_devices() -> List[Dict[str, object]]:
    return _wifi_devices() + _eth_devices()

def _ipv4_map() -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in _run_text(["ip", "-4", "-o", "addr", "show"]).splitlines():
        m = re.search(r"^\d+:\s+(\S+?)(?:@\S+)?\s+inet\s+([\d.]+)/", line)
        if m:
            out[m.group(2)] = m.group(1)
    return out

def _read_power() -> Dict[str, object]:
    out: Dict[str, object] = {
        "volts": None, "lcrit_alarm": None, "throttled_raw": None,
        "undervoltage_now": None, "undervoltage_seen": None,
        "throttled_now": None, "freq_capped_now": None,
    }
    if not _is_pi():
        return out
    for apath in _volt_alarm_paths():
        alarm = _read_text(apath)
        if alarm is not None:
            out["lcrit_alarm"] = bool(out["lcrit_alarm"]) or alarm.strip() == "1"
    if shutil.which("vcgencmd"):
        m = re.search(r"=\s*([\d.]+)", _run_text(["vcgencmd", "measure_volts", "core"]))
        if m:
            out["volts"] = float(m.group(1))
        m = re.search(r"throttled=(0x[0-9a-fA-F]+)", _run_text(["vcgencmd", "get_throttled"]))
        if m:
            bits = int(m.group(1), 16)
            out.update(
                throttled_raw=m.group(1),
                undervoltage_now=bool(bits & 0x1),
                freq_capped_now=bool(bits & 0x2),
                throttled_now=bool(bits & 0x4),
                undervoltage_seen=bool(bits & 0x10000),
            )
    return out

_slow_refresh = threading.Event()
_status_lock = threading.Lock()
_status: Dict[str, object] = {"fast": {}, "slow": {}, "fast_at": None, "slow_at": None}
_counters_prev: Optional[Tuple[float, int, int]] = None

def _collect_fast() -> Dict[str, object]:
    global _counters_prev
    out: Dict[str, object] = {
        "iface": INTERFACE,
        "mac": _read_sys("address"),
        "operstate": _read_sys("operstate"),
    }
    out.update(_parse_proc_wireless(_read_text("/proc/net/wireless") or "", INTERFACE))
    out.update(_parse_iw_link(_run_text(["iw", "dev", INTERFACE, "link"])))
    out.update(_parse_station_dump(_run_text(["iw", "dev", INTERFACE, "station", "dump"])))

    rx = _to_int(_read_sys("statistics/rx_bytes"))
    tx = _to_int(_read_sys("statistics/tx_bytes"))
    out.update(rx_bytes=rx, tx_bytes=tx, rx_rate=None, tx_rate=None)
    if rx is not None and tx is not None:
        now = time.monotonic()
        prev = _counters_prev
        if prev is not None:
            dt = now - prev[0]
            if dt > 0 and rx >= prev[1] and tx >= prev[2]:
                out["rx_rate"] = (rx - prev[1]) / dt
                out["tx_rate"] = (tx - prev[2]) / dt
        _counters_prev = (now, rx, tx)

    out["power"] = _read_power()
    return out

def _collect_slow() -> Dict[str, object]:
    if not os.path.isdir(f"/sys/class/net/{INTERFACE}/wireless"):
        _default_interface()
    out: Dict[str, object] = {"backend": _wifi_backend()}
    out.update(_ip4_address())
    out["gateway"] = _get_gateway()
    if _nm_on():
        lines = _nm_scan_lines()
        out.update(_nmcli_active_ap(lines))
        out["scan"] = _scan_from_lines(lines)
        out["profiles"] = _nm_wifi_profiles()
        profile, dns = _nmcli_device_info()
        out["profile"] = profile
        out["dns"] = dns or _resolv_dns()
        out["radio"] = _nmcli_radio()
    else:
        out["ssid_fallback"] = _current_ssid()
        out["scan"] = _scan_from_lines(_wpa_scan_lines(out["ssid_fallback"])) if _wifi_backend() == "wpa_cli" else []
        out["dns"] = _resolv_dns()
        out["radio"] = None
    soft, hard = _rfkill_wlan()
    out["rfkill_soft"], out["rfkill_hard"] = soft, hard
    if out["radio"] is None and soft is not None:
        out["radio"] = not (soft or hard)
    out["country"] = _reg_country()
    out["power_save"] = _power_save()
    out["roam"] = _roam_state()
    try:
        out["chips"] = {"pi": _pi_chip_info(),
                        "ap": _ap_chip_info(out.get("nm_bssid")) if out.get("radio") is not False else None}
    except Exception:
        log.debug("chip info failed", exc_info=True)
        out["chips"] = None
    if KEEP_POWERSAVE_OFF and out["power_save"] is True:
        _ps_check.set()
    out["has_5ghz"] = _has_5ghz()
    out["connectivity"] = (_run_text(["nmcli", "networking", "connectivity"]).strip() or None
                           if _nm_on() else None)
    out["devices"] = _wifi_devices()
    out["eth"] = _eth_devices()
    out["ipmap"] = _ipv4_map()
    return out

_NODE_IPS_CACHE: Dict[str, object] = {"at": 0.0, "ips": []}

def _node_ips() -> List[str]:
    now = time.monotonic()
    if now - float(_NODE_IPS_CACHE["at"]) < 30 and _NODE_IPS_CACHE["ips"]:
        return list(_NODE_IPS_CACHE["ips"])
    rc, out = _tg_run(["ip", "-4", "-o", "addr", "show", "scope", "global"], timeout=3)
    ips: List[str] = []
    for line in out.splitlines() if rc == 0 else []:
        m = re.match(r"\d+:\s+(\S+)\s+inet (\d+\.\d+\.\d+\.\d+)/", line)
        if not m or re.match(r"(wg|tun|tap|docker|veth|br-|virbr)", m.group(1)):
            continue
        try:
            if ipaddress.IPv4Address(m.group(2)).is_private and m.group(2) not in ips:
                ips.append(m.group(2))
        except ValueError:
            continue
    _NODE_IPS_CACHE.update(at=now, ips=ips[:4])
    return ips[:4]

def _wifi_link_snapshot(fast: Dict[str, object], health: Dict[str, object], slow: Dict[str, object],
                        now: Optional[float] = None) -> Dict[str, object]:
    linked = fast.get("linked")
    if linked is None and fast.get("operstate"):
        linked = fast.get("operstate") == "up"
    bssid = fast.get("bssid")
    band, channel = _freq_band_channel(fast.get("freq_mhz")) if linked else (None, None)
    signal = fast.get("signal_dbm")
    if signal is None:
        signal = fast.get("proc_signal_dbm")
    out: Dict[str, object] = {
        "v": 1,
        "at": time.time() if now is None else now,
        "iface": fast.get("iface", INTERFACE),
        "linked": linked,
        "bssid_id": hashlib.sha1(str(bssid).encode("utf-8")).hexdigest()[:8] if linked and bssid else None,
        "band": band,
        "channel": channel,
        "signal_dbm": signal if linked else None,
        "noise_dbm": fast.get("noise_dbm") if linked else None,
        "rx_bitrate": fast.get("rx_bitrate") if linked else None,
        "tx_bitrate": fast.get("tx_bitrate") if linked else None,
        "tx_packets": fast.get("tx_packets") if linked else None,
        "tx_retries": fast.get("tx_retries") if linked else None,
        "tx_failed": fast.get("tx_failed") if linked else None,
        "beacon_loss": fast.get("beacon_loss") if linked else None,
        "connected_secs": fast.get("connected_secs") if linked else None,
        "power_save": slow.get("power_save"),
        "blips": health.get("blips"),
        "drops": health.get("drops"),
        "chip_stalls": health.get("chip_stalls"),
        "ips": _node_ips(),
    }
    return out

def _wifi_link_write(data: Dict[str, object]) -> None:
    try:
        _durable_write(WIFI_LINK_FILE, json.dumps(data).encode("utf-8"), dir_mode=0o755)
        os.chmod(WIFI_LINK_FILE, 0o644)
    except OSError:
        pass

def _wifi_link_publish(fast: Dict[str, object]) -> None:
    try:
        with _status_lock:
            slow = dict(_status["slow"])
        _wifi_link_write(_wifi_link_snapshot(fast, _health_public(), slow))
    except Exception:
        log.debug("Couldn't publish the Wi-Fi link file", exc_info=True)

def _collector_loop() -> None:
    next_slow = 0.0
    while not _shutdown_event.is_set():
        t0 = time.monotonic()
        try:
            fast = _collect_fast()
            with _status_lock:
                _status["fast"] = fast
                _status["fast_at"] = time.time()
            _wifi_link_publish(fast)
            if t0 >= next_slow or _slow_refresh.is_set():
                _slow_refresh.clear()
                slow = _collect_slow()
                with _status_lock:
                    _status["slow"] = slow
                    _status["slow_at"] = time.time()
                next_slow = t0 + STATUS_SLOW_SECS
        except Exception:
            log.exception("Status collector pass failed — continuing")
        deadline = t0 + STATUS_FAST_SECS
        while not _slow_refresh.is_set() and time.monotonic() < deadline:
            if _shutdown_event.wait(0.5):
                return

def _read_shutdown_state() -> Optional[Dict[str, object]]:
    txt = _read_text(SHUTDOWN_STATE_FILE)
    if not txt:
        return None
    try:
        data = json.loads(txt)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None

_started_wall = time.time()
_started_mono = time.monotonic()
_service_info: Dict[str, object] = {"tls": False, "root_pw": "unknown"}

def _build_status() -> Dict[str, object]:
    with _status_lock:
        fast = dict(_status["fast"])
        slow = dict(_status["slow"])
        fast_at, slow_at = _status["fast_at"], _status["slow_at"]
    with _state_lock:
        wd = dict(_wd)
    now_m = time.monotonic()
    now = time.time()

    linked = fast.get("linked")
    bssid = fast.get("bssid") or slow.get("nm_bssid")
    nm_ssid, nm_bssid = slow.get("nm_ssid"), slow.get("nm_bssid")
    if nm_ssid and (not fast.get("bssid") or not nm_bssid or nm_bssid == fast.get("bssid")):
        ssid = nm_ssid
    else:
        ssid = fast.get("ssid_iw") or slow.get("ssid_fallback")
    freq = fast.get("freq_mhz") or slow.get("nm_freq_mhz")
    band, channel = _freq_band_channel(freq)
    if channel is None:
        channel = slow.get("nm_channel")
    signal_dbm = fast.get("signal_dbm")
    if signal_dbm is None:
        signal_dbm = fast.get("proc_signal_dbm")

    wifi: Dict[str, object] = {
        "iface": fast.get("iface", INTERFACE),
        "mac": fast.get("mac"),
        "operstate": fast.get("operstate"),
        "backend": slow.get("backend"),
        "system": _system_text(),
        "ssid": ssid,
        "profile": slow.get("profile"),
        "bssid": bssid,
        "freq_mhz": freq,
        "band": band,
        "channel": channel,
        "security": slow.get("security"),
        "connected_secs": fast.get("connected_secs"),
        "signal_dbm": signal_dbm,
        "signal_pct": slow.get("signal_pct"),
        "link_quality": fast.get("link_quality"),
        "noise_dbm": fast.get("noise_dbm"),
        "rx_bitrate": fast.get("rx_bitrate"),
        "tx_bitrate": fast.get("tx_bitrate"),
        "tx_retries": fast.get("tx_retries"),
        "tx_failed": fast.get("tx_failed"),
        "beacon_loss": fast.get("beacon_loss"),
        "ip4": slow.get("ip4"),
        "ip4_prefix": slow.get("ip4_prefix"),
        "gateway": slow.get("gateway"),
        "dns": slow.get("dns") or [],
        "rx_bytes": fast.get("rx_bytes"),
        "tx_bytes": fast.get("tx_bytes"),
        "rx_rate": fast.get("rx_rate"),
        "tx_rate": fast.get("tx_rate"),
        "radio": slow.get("radio"),
        "rfkill_soft": slow.get("rfkill_soft"),
        "rfkill_hard": slow.get("rfkill_hard"),
        "country": slow.get("country"),
        "power_save": slow.get("power_save"),
        "has_5ghz": slow.get("has_5ghz"),
        "chips": slow.get("chips"),
        "linked": linked,
    }
    if linked is False:
        for key in ("ssid", "profile", "bssid", "freq_mhz", "band", "channel", "security",
                    "connected_secs", "signal_dbm", "signal_pct", "link_quality",
                    "noise_dbm", "rx_bitrate", "tx_bitrate", "tx_retries", "tx_failed",
                    "beacon_loss"):
            wifi[key] = None

    def remaining(since: object, total: float) -> Optional[float]:
        if since is None:
            return None
        return max(0.0, total - (now_m - float(since)))

    net_held = bool(wd.get("net_reboot_held")) and NETWORK_LOSS_ACTION == "reboot"
    watchdog = {
        "connected": wd["connected"],
        "no_conn_remaining": None if net_held else remaining(wd["down_since_mono"], NO_CONN_SHUTDOWN_SECS),
        "net_action": NETWORK_LOSS_ACTION,
        "net_reboots": _net_reboots_public(),
        "net_reboot_held": net_held,
        "no_conn_total": NO_CONN_SHUTDOWN_SECS,
        "lowv_remaining": remaining(wd["lowv_since_mono"], LOW_VOLTAGE_SHUTDOWN_SECS),
        "lowv_total": LOW_VOLTAGE_SHUTDOWN_SECS,
        "low_v": wd["low_v"],
        "low_v_threshold": LOW_VOLTAGE_THRESHOLD,
        "last_good_ssid": wd["last_good_ssid"],
        "last_drop_at": wd["last_drop_at"],
        "last_restore_at": wd["last_restore_at"],
        "last_check_at": wd["last_check_at"],
        "reconnect_attempts": wd["reconnect_attempts"],
        "reconnecting": bool(_reconnecting),
        "last_reconnect_at": wd["last_reconnect_at"],
        "last_reconnect_ssid": wd["last_reconnect_ssid"],
        "last_reconnect_ok": wd["last_reconnect_ok"],
        "networks_configured": wd["networks_configured"],
        "check_interval": CHECK_INTERVAL,
        "settings": _settings_public(),
        "wifi_on": bool(WIFI_WATCHDOG_ON),
        "wifi_active": bool(WIFI_WATCHDOG_ON and wd["networks_configured"]),
        "voltage_on": bool(VOLTAGE_WATCHDOG_ON),
        "reconnect_interval": RECONNECT_INTERVAL_SECS,
        "loop_errors": wd["loop_errors"],
        "interface": INTERFACE,
        "recording": _recording_public(),
        "hw": _hw_wd_status(),
    }
    net = {
        "internet": wd["internet"],
        "via": wd["via"],
        "ping_ms": wd["ping_ms"],
        "ping_target": PING_TARGET,
        "connectivity": slow.get("connectivity") if DETECT_LOGIN_PAGES else None,
        "login_detect": bool(DETECT_LOGIN_PAGES),
    }
    service = {
        "version": APP_VERSION,
        "host": socket.gethostname(),
        "pid": os.getpid(),
        "started_at": _started_wall,
        "uptime_secs": now_m - _started_mono,
        "tls": bool(_service_info.get("tls")),
        "tls_wanted": bool(USE_TLS),
        "port": HTTP_PORT,
        "is_root": os.geteuid() == 0,
        "systemd": bool(os.environ.get("INVOCATION_ID")),
        "root_pw": _service_info.get("root_pw"),
    }
    devices, eth_devices, absent = _devices_public(slow.get("devices") or [], slow.get("eth") or [])
    return {
        "now": now,
        "fast_at": fast_at,
        "slow_at": slow_at,
        "wifi": wifi,
        "net": net,
        "watchdog": watchdog,
        "power": fast.get("power") or {},
        "shutdown": _read_shutdown_state(),
        "health": dict(_health_public(), roam=slow.get("roam") or {}),
        "service": service,
        "devices": devices,
        "eth_devices": eth_devices,
        "adapters_absent": absent,
        "control": _control_public(),
        "saved": _saved_public(slow, wifi["ssid"]),
        "scan": {"networks": slow.get("scan") or [], "at": slow_at},
        "job": _job_public(),
        "log_seq": _activity_since(1 << 62)["seq"],
        "reports_stamp": _reports_stamp(),
        "hotspot": _hotspot_public(),
        "band5": _band_public(),
        "last_report": _last_report_banner(),
        "alerts": _alerts_public(),
        "tunnel_guard": _tg_public(),
    }

_KEEP_MIN_SECS = 5
_IFACE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,14}$")
_action_lock = threading.Lock()
_change_lock = threading.Lock()
_grace_until: Optional[float] = None
_pending: Optional[Dict[str, object]] = None
_last_result: Optional[Dict[str, object]] = None

def _grace_start(reason: str) -> None:
    global _grace_until
    until = time.monotonic() + CHANGE_GRACE_SECS
    with _change_lock:
        if _grace_until is None or until > _grace_until:
            _grace_until = until
    log.info("Shutdown timer paused for %d s: %s", CHANGE_GRACE_SECS, reason)

def _grace_remaining() -> float:
    with _change_lock:
        until = _grace_until
    return 0.0 if until is None else max(0.0, until - time.monotonic())

def _nmcli_ok(args: List[str], timeout: float = 30) -> Tuple[bool, str]:
    nm = shutil.which("nmcli")
    if not nm:
        return False, "nmcli not found"
    try:
        r = subprocess.run([nm] + args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"nmcli timed out after {int(timeout)} s"
    except (subprocess.SubprocessError, OSError) as e:
        return False, _log_safe(e)
    msg = (r.stderr or r.stdout or "").strip()
    return r.returncode == 0, _log_safe(msg[:300])

_state_file_lock = threading.Lock()

def _save_state(data: Dict[str, object]) -> None:
    with _state_file_lock:
        _save_state_locked(data)

def _save_state_locked(data: Dict[str, object]) -> None:
    merged: Dict[str, object] = {}
    try:
        old = json.loads(_section_text("settings", STATE_FILE) or "{}")
        if isinstance(old, dict):
            merged.update(old)
    except ValueError:
        pass
    merged.update(data)
    body = json.dumps(merged, sort_keys=True)
    if _read_text(STATE_FILE) == body and _section_text("settings", STATE_FILE) == body:
        return
    os.makedirs(CONFIG_DIR, exist_ok=True)
    atomic_write(STATE_FILE, body, mode=0o600)
    _section_save("settings", merged)

def _set_interface(name: str, persist: bool = True) -> None:
    global INTERFACE, _counters_prev
    if name == INTERFACE:
        return
    log.info("Watchdog now watching %s (was %s)", name, INTERFACE)
    INTERFACE = name
    _counters_prev = None
    if persist:
        try:
            _save_state({"interface": name})
        except OSError as e:
            log.warning("Couldn't save the chosen WiFi device to %s: %s", STATE_FILE, e)

def _load_saved_interface() -> None:
    txt = _section_text("settings", STATE_FILE)
    if not txt:
        return
    try:
        name = json.loads(txt).get("interface")
    except (ValueError, AttributeError):
        return
    if isinstance(name, str) and _IFACE_RE.match(name):
        for _ in range(10):
            if os.path.isdir(f"/sys/class/net/{name}/wireless"):
                break
            time.sleep(1)
    if isinstance(name, str) and _IFACE_RE.match(name) \
            and os.path.isdir(f"/sys/class/net/{name}/wireless"):
        _set_interface(name, persist=False)
    elif name:
        log.warning("Saved WiFi device %r not found — using %s", name, INTERFACE)

def _default_interface() -> None:
    if os.path.isdir(f"/sys/class/net/{INTERFACE}/wireless"):
        return
    name = str(_system().get("wifi_iface") or "")
    if name and _IFACE_RE.match(name) and os.path.isdir(f"/sys/class/net/{name}/wireless"):
        log.info("No WiFi device %s here — using the detected WiFi device %s", INTERFACE, name)
        _set_interface(name, persist=False)

def _pending_persist(p: Optional[Dict[str, object]]) -> None:
    try:
        if p is None:
            os.remove(PENDING_FILE)
            return
        os.makedirs(SHUTDOWN_STATE_DIR, exist_ok=True)
        tmp = PENDING_FILE + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"id": p["id"], "kind": p["kind"], "desc": p["desc"],
                       "undo": p["undo"]}, f)
        os.replace(tmp, PENDING_FILE)
    except FileNotFoundError:
        pass
    except OSError as e:
        log.warning("Couldn't update %s: %s", PENDING_FILE, e)

def _begin_change(kind: str, desc: str, undo: Dict[str, object]) -> Dict[str, object]:
    global _pending
    p: Dict[str, object] = {
        "id": secrets.token_hex(6), "kind": kind, "desc": desc, "undo": undo,
        "keep_after": float("inf"), "deadline": float("inf"),
    }
    with _change_lock:
        _pending = p
    _pending_persist(p)
    return p

def _arm_change(p: Dict[str, object]) -> None:
    now = time.monotonic()
    with _change_lock:
        p["keep_after"] = now + _KEEP_MIN_SECS
        p["deadline"] = now + float(p.get("undo_secs") or CHANGE_UNDO_SECS)
    threading.Thread(target=_pending_watch, args=(p["id"],), name="undo-timer",
                     daemon=True).start()
    log.info("Pending change: %s (undoes itself in %d s unless the page checks in)",
             p["desc"], int(p.get("undo_secs") or CHANGE_UNDO_SECS))

def _drop_change(p: Dict[str, object]) -> None:
    global _pending
    with _change_lock:
        if _pending is p:
            _pending = None
    _pending_persist(None)

def _finish_change(p: Dict[str, object], outcome: str, ok: bool, message: str, by: str = "") -> None:
    global _pending, _last_result
    with _change_lock:
        if _pending is not None and _pending.get("id") == p.get("id"):
            _pending = None
        _last_result = {"id": p.get("id"), "desc": p.get("desc"), "outcome": outcome,
                        "ok": ok, "message": message, "at": time.time(), "by": by}
    _pending_persist(None)
    level = logging.INFO if ok else logging.WARNING
    log.log(level, "Change %s: %s (%s)", outcome, p.get("desc"), message)

def _apply_undo(undo: Dict[str, object]) -> Tuple[bool, str]:
    ok_all, notes = True, []
    dm = undo.get("dev_mode")
    if isinstance(dm, dict) and dm.get("mode") in _DEV_MODES and isinstance(dm.get("key"), str) \
            and _DEV_KEY_RE.match(dm["key"]) and isinstance(dm.get("name"), str) and _IFACE_RE.match(dm["name"]):
        _set_dev_mode(dm["key"], dm["name"], dm["mode"])
        ok, msg = _nmcli_ok(["device", "set", dm["name"], "autoconnect",
                             "no" if dm["mode"] == "off" else "yes"])
        if not ok:
            notes.append("adapter setting: " + msg)
    if undo.get("country"):
        code = str(undo["country"])
        if code == "00":
            ok, msg = _nmcli_free_run(["iw", "reg", "set", "00"])
            try:
                if (_read_text(COUNTRY_MODPROBE) or "").startswith("# Written by wifimon"):
                    os.remove(COUNTRY_MODPROBE)
            except OSError:
                pass
        else:
            ok, msg, _v = _country_apply(code)
        ok_all &= ok
        if not ok:
            notes.append("country: " + msg)
    if undo.get("nm_restore"):
        rest = undo["nm_restore"]
        for uuid_, props in rest["props"].items():
            args = ["connection", "modify", "uuid", uuid_]
            for k, v in props.items():
                args += [k, v]
            ok, msg = _nmcli_ok(args)
            ok_all &= ok
            if not ok:
                notes.append("restore: " + msg)
        if rest.get("activate"):
            ok, msg = _nmcli_ok(["--wait", str(WM_CONNECT_WAIT), "connection", "up", "uuid",
                                 str(rest["activate"]), "ifname", INTERFACE],
                                timeout=WM_CONNECT_WAIT + 15)
            ok_all &= ok
            if not ok:
                notes.append("reconnect: " + msg)
    if undo.get("radio_on"):
        ok, msg = _radio_set(True)
        ok_all &= ok
        if not ok:
            notes.append("radio on: " + msg)
        time.sleep(3)
    if undo.get("interface"):
        _set_interface(str(undo["interface"]))
    if undo.get("disconnect"):
        ok, msg = _dev_disconnect(str(undo["disconnect"]))
        if not ok:
            notes.append("disconnect: " + msg)
    if undo.get("reconnect"):
        dev, prof = str(undo["reconnect"]), undo.get("profile")
        if prof and _nm_on():
            ok, msg = _nmcli_ok(["connection", "up", "id", str(prof), "ifname", dev], timeout=45)
        else:
            ok, msg = _dev_connect(dev)
        ok_all &= ok
        if not ok:
            notes.append("reconnect: " + msg)
    return ok_all, "; ".join(notes)

def _undo_change(change_id: str, why: str, by: str = "timer") -> bool:
    with _action_lock:
        with _change_lock:
            p = _pending
        if p is None or p.get("id") != change_id:
            return False
        _grace_start("undoing a dashboard change")
        ok, msg = _apply_undo(p["undo"])
        _finish_change(p, "undone", ok, why if ok else f"{why}; undo had problems: {msg}", by=by)
        _slow_refresh.set()
        return True

def _pending_watch(change_id: str) -> None:
    while not _shutdown_event.wait(0.5):
        with _change_lock:
            p = _pending
            if p is None or p.get("id") != change_id:
                return
            due = time.monotonic() >= float(p["deadline"])
        if due:
            _undo_change(change_id, f"the page didn't check in within {CHANGE_UNDO_SECS} s")
            return

def _recover_pending_change() -> None:
    global _last_result
    txt = _read_text(PENDING_FILE)
    if not txt:
        return
    try:
        data = json.loads(txt)
        undo = data["undo"]
        if not isinstance(undo, dict):
            raise TypeError("undo is not a dict")
    except (ValueError, KeyError, TypeError):
        _pending_persist(None)
        return
    log.warning("A dashboard change was still pending when wifimon stopped (%s) — undoing it",
                _log_safe(data.get("desc")))
    _grace_start("undoing a change left pending by a restart")
    ok, msg = _apply_undo(undo)
    with _change_lock:
        _last_result = {"id": data.get("id"), "desc": data.get("desc"), "outcome": "undone",
                        "ok": ok, "message": "wifimon restarted before the change was kept"
                        + ("" if ok else f"; undo had problems: {msg}"), "at": time.time()}
    _pending_persist(None)

def _pending_public() -> Optional[Dict[str, object]]:
    with _change_lock:
        p = dict(_pending) if _pending else None
    if not p:
        return None
    now = time.monotonic()
    armed = p["deadline"] != float("inf")
    return {
        "id": p["id"], "kind": p["kind"], "desc": p["desc"], "armed": armed,
        "remaining": max(0.0, float(p["deadline"]) - now) if armed else None,
        "keep_after": max(0.0, float(p["keep_after"]) - now) if armed else None,
        "total": p.get("undo_secs") or CHANGE_UNDO_SECS,
        "open_url": p.get("open_url"),
    }

def _control_public() -> Dict[str, object]:
    grace = _grace_remaining()
    with _change_lock:
        last = dict(_last_result) if _last_result else None
    return {
        "available": _wifi_backend() is not None,
        "nm": _nm_on(),
        "pending": _pending_public(),
        "grace_remaining": grace if grace > 0 else None,
        "grace_total": CHANGE_GRACE_SECS,
        "undo_secs": CHANGE_UNDO_SECS,
        "last_result": last,
    }

def _connected_state(state: object) -> bool:
    return isinstance(state, str) and state.startswith("connected")

_DEV_MODES = ("auto", "on", "off")
_DEV_MODE_WORDS = {"auto": "Auto", "on": "Keep on", "off": "Keep off"}
_DEV_KEY_RE = re.compile(r"^(?:[0-9a-f]{2}:){5}[0-9a-f]{2}$|^if:[A-Za-z0-9][A-Za-z0-9_.-]{0,14}$")
_devmode_lock = threading.Lock()
_dev_modes: Dict[str, Dict[str, str]] = {}
_devmode_wake = threading.Event()
_devmode_last_try: Dict[str, float] = {}
_devmode_notes: Dict[str, str] = {}
_devmode_off_log: Dict[str, List[float]] = {}
_devmode_applied: set = set()

def _adapter_key(name: str) -> Optional[str]:
    buf = array.array("B", struct.pack("II", 0x00000020, 32) + bytes(32))
    addr, _n = buf.buffer_info()
    ifr = struct.pack("16sP", name.encode()[:15], addr)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            fcntl.ioctl(sock.fileno(), 0x8946, ifr)
        size = struct.unpack_from("I", buf.tobytes(), 4)[0]
        data = buf.tobytes()[8:8 + size]
        if size == 6 and any(data):
            return ":".join(f"{b:02x}" for b in data)
    except (OSError, struct.error):
        pass
    if (_read_text(f"/sys/class/net/{name}/addr_assign_type") or "").strip() == "0":
        mac = (_read_text(f"/sys/class/net/{name}/address") or "").strip().lower()
        if _DEV_KEY_RE.match(mac) and mac != "00:00:00:00:00:00":
            return mac
    return f"if:{name}" if _IFACE_RE.match(name) else None

def _dev_mode_of(key: Optional[str]) -> str:
    if not key:
        return "auto"
    with _devmode_lock:
        m = _dev_modes.get(key)
    return m["mode"] if m else "auto"

def _save_dev_modes() -> None:
    with _devmode_lock:
        data = {k: dict(v) for k, v in _dev_modes.items()}
    try:
        _save_state({"device_modes": data})
    except OSError as e:
        log.warning("Couldn't save the adapter settings to %s: %s", STATE_FILE, e)
    _keepoff_sync()

def _set_dev_mode(key: str, name: str, mode: str, persist: bool = True) -> None:
    with _devmode_lock:
        if mode == "auto":
            _dev_modes.pop(key, None)
        else:
            _dev_modes[key] = {"mode": mode, "name": name}
        _devmode_notes.pop(key, None)
        _devmode_last_try.pop(key, None)
        _devmode_applied.discard(key)
    if persist:
        _save_dev_modes()
    _devmode_wake.set()

KEEPOFF_SCRIPT_PATH = "/usr/local/sbin/wifimon-keepoff"
KEEPOFF_UNIT = "wifimon-keepoff.service"
KEEPOFF_UNIT_PATH = "/etc/systemd/system/" + KEEPOFF_UNIT
def _keepoff_write(path: str, text: str, mode: int) -> bool:
    if _read_text(path) == text:
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)
    return True

KEEPOFF_NM_CONF = "/etc/NetworkManager/conf.d/90-wifimon-keepoff.conf"

def _keepoff_spec(key: str) -> str:
    return ("interface-name:" + key[3:]) if key.startswith("if:") else ("mac:" + key)

def _keepoff_nm_text(keys: List[str]) -> str:
    return "[keyfile]\nunmanaged-devices+=" + ";".join(_keepoff_spec(k) for k in keys) + "\n"

def _keepoff_nm_keys() -> List[str]:
    m = re.search(r"unmanaged-devices\+?=(.*)", _read_text(KEEPOFF_NM_CONF) or "")
    out = []
    for spec in (m.group(1).strip().split(";") if m else []):
        if spec.startswith("mac:"):
            out.append(spec[4:].lower())
        elif spec.startswith("interface-name:"):
            out.append("if:" + spec[15:])
    return out

def _keepoff_sync() -> None:
    with _devmode_lock:
        offs = {k: v["name"] for k, v in _dev_modes.items() if v["mode"] == "off"}
    if os.geteuid() != 0 or not _nm_on():
        return
    keys = sorted(offs)
    try:
        if os.path.exists(KEEPOFF_UNIT_PATH) or os.path.exists(KEEPOFF_SCRIPT_PATH):
            subprocess.run(["systemctl", "disable", KEEPOFF_UNIT], capture_output=True, timeout=30)
            for path in (KEEPOFF_UNIT_PATH, KEEPOFF_SCRIPT_PATH):
                if os.path.exists(path):
                    os.remove(path)
            _run_text(["systemctl", "daemon-reload"], timeout=30)
            log.info("Keep off: replaced %s with a NetworkManager setting", KEEPOFF_UNIT)
        before = _keepoff_nm_keys()
        if keys:
            changed = _keepoff_write(KEEPOFF_NM_CONF, _keepoff_nm_text(keys), 0o644)
        else:
            changed = os.path.exists(KEEPOFF_NM_CONF)
            if changed:
                os.remove(KEEPOFF_NM_CONF)
        if changed:
            _nmcli_ok(["general", "reload", "conf"], timeout=20)
            names = {d.get("hw"): str(d["device"]) for d in _net_devices()}
            for k in keys:
                if k in names:
                    _nmcli_ok(["device", "set", names[k], "managed", "no"], timeout=20)
            for k in before:
                if k not in keys and k in names:
                    _nmcli_ok(["device", "set", names[k], "managed", "yes"], timeout=20)
            if keys:
                log.info("Keep off: NetworkManager now ignores %s from the start of every boot (%s)",
                         ", ".join(offs[k] for k in keys), KEEPOFF_NM_CONF)
            else:
                log.info("Keep off: no adapter is set to Keep off any more -- removed %s", KEEPOFF_NM_CONF)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("Keep off: couldn't update %s: %s", KEEPOFF_NM_CONF, _log_safe(e))

def _load_dev_modes() -> None:
    txt = _section_text("settings", STATE_FILE)
    if not txt:
        return
    try:
        raw = json.loads(txt).get("device_modes") or {}
    except (ValueError, AttributeError):
        return
    if not isinstance(raw, dict):
        return
    loaded = {}
    for key, v in raw.items():
        if not (isinstance(key, str) and _DEV_KEY_RE.match(key) and isinstance(v, dict)):
            continue
        mode, name = v.get("mode"), v.get("name")
        if mode in ("on", "off") and isinstance(name, str) and _IFACE_RE.match(name):
            loaded[key] = {"mode": mode, "name": name}
    with _devmode_lock:
        _dev_modes.clear()
        _dev_modes.update(loaded)
    for key, v in loaded.items():
        log.info("Adapter setting: %s (%s) is set to %s", v["name"], key, _DEV_MODE_WORDS[v["mode"]])

def _devmode_note(key: str, text: Optional[str]) -> None:
    with _devmode_lock:
        if text:
            _devmode_notes[key] = text
        else:
            _devmode_notes.pop(key, None)

def _devmode_log_off(name: str) -> None:
    now = time.monotonic()
    times = [t for t in _devmode_off_log.get(name, []) if now - t < 60]
    if not times:
        log.info("Keep off: %s was joining or had joined a network again -- disconnected it", name)
    times.append(now)
    if len(times) == 5:
        log.warning("Keep off: %s keeps trying to connect (5 times in a minute)", name)
    _devmode_off_log[name] = times

def _job_running() -> bool:
    with _change_lock:
        return bool(_job and _job.get("state") == "running")

def _keep_on_join(name: str) -> Tuple[bool, str]:
    active = set()
    for line in _run_text(["nmcli", "-t", "-f", "UUID", "connection", "show", "--active"]).splitlines():
        if line.strip():
            active.add(line.strip())
    visible = {f[1] for f in _nm_scan_lines() if len(f) > 1 and f[1]}
    cands = [p for p in _nm_wifi_profiles()
             if p["uuid"] not in active and p.get("autoconnect", True)
             and (p.get("hidden") or not visible or p["ssid"] in visible)]
    if not cands:
        return False, "no free saved network in range (each one is off, out of range, or in use on another adapter)"
    cands.sort(key=lambda p: -(p.get("nm_priority") or 0))
    last = ""
    for p in cands[:3]:
        ok, msg = _nmcli_ok(["--wait", "20", "connection", "up", "uuid", str(p["uuid"]),
                             "ifname", name], timeout=30)
        if ok:
            return True, str(p["ssid"])
        last = msg
    return False, last or "couldn't join"

def _devmode_tick_eth(d: Dict[str, object], key: str, m: Dict[str, str], nm_off: set) -> None:
    name, state = str(d["device"]), str(d.get("state") or "")
    ours = m["mode"] == "off" and key in nm_off
    if state == "unmanaged" and not ours:
        _devmode_note(key, "NetworkManager isn't managing this adapter, so wifimon can't control it.")
        return
    if m["mode"] == "off":
        _devmode_note(key, None)
        if state == "unmanaged":
            return
        if key not in _devmode_applied:
            ok, _m = _nmcli_ok(["device", "set", name, "autoconnect", "no"])
            if ok:
                _devmode_applied.add(key)
        if state.startswith("connect"):
            ok, msg = _nmcli_ok(["device", "disconnect", name])
            if ok:
                _devmode_log_off(name)
            else:
                log.warning("Keep off: couldn't disconnect %s: %s", name, msg)
        return
    if key not in _devmode_applied:
        ok, _m = _nmcli_ok(["device", "set", name, "autoconnect", "yes"])
        if ok:
            _devmode_applied.add(key)
    if state.startswith("connected"):
        _devmode_note(key, None)
        return
    if state != "disconnected":
        _devmode_note(key, "No cable is plugged in. wifimon will bring it up when one is." if d.get("cable") is False else None)
        return
    now = time.monotonic()
    if now - _devmode_last_try.get(key, -1e9) < RECONNECT_INTERVAL_SECS:
        return
    _devmode_last_try[key] = now
    ok, msg = _nmcli_ok(["device", "connect", name], timeout=45)
    if ok:
        log.info("Keep on: %s had dropped -- brought it up again", name)
        _devmode_note(key, None)
    else:
        log.warning("Keep on: couldn't bring up %s: %s", name, msg)
        _devmode_note(key, "Last try to bring it up failed: " + msg)

def _devmode_tick() -> None:
    with _devmode_lock:
        modes = {k: dict(v) for k, v in _dev_modes.items()}
    if not modes or not _nm_on() or _hotspot_active():
        return
    if not _action_lock.acquire(blocking=False):
        return
    try:
        with _change_lock:
            if _pending is not None:
                return
        devs = _net_devices()
        renamed = False
        for d in devs:
            key = d.get("hw")
            m = modes.get(key) if key else None
            if m and m["name"] != d["device"]:
                log.info("Adapter %s is now called %s (was %s) -- its %s setting follows it",
                         key, d["device"], m["name"], _DEV_MODE_WORDS[m["mode"]])
                with _devmode_lock:
                    if key in _dev_modes:
                        _dev_modes[key]["name"] = d["device"]
                renamed = True
        if renamed:
            _save_dev_modes()
        nm_off = set(_keepoff_nm_keys())
        for d in devs:
            key = d.get("hw")
            m = modes.get(key) if key else None
            if not m:
                continue
            if d.get("kind") == "ethernet":
                _devmode_tick_eth(d, str(key), m, nm_off)
                continue
            name, state = str(d["device"]), str(d.get("state") or "")
            ours = m["mode"] == "off" and key in nm_off
            if state == "unmanaged" and not ours:
                _devmode_note(key, "NetworkManager isn't managing this adapter, so wifimon can't control it.")
                continue
            if m["mode"] == "off":
                if name == INTERFACE:
                    alt = None
                    for pref in ("on", "connected", "any"):
                        for o in devs:
                            om = _dev_mode_of(o.get("hw"))
                            if o["device"] == name or om == "off" or o.get("state") == "unmanaged" \
                                    or o.get("kind") == "ethernet":
                                continue
                            if pref == "on" and om != "on":
                                continue
                            if pref == "connected" and not _connected_state(o.get("state")):
                                continue
                            alt = str(o["device"])
                            break
                        if alt:
                            break
                    if not alt:
                        if state == "unmanaged":
                            ok, msg = _nmcli_ok(["device", "set", name, "managed", "yes"], timeout=20)
                            log.warning("Keep off: %s is the only WiFi adapter -- letting NetworkManager use it until the "
                                        "next boot%s", name, "" if ok else f" (failed: {msg})")
                        _devmode_note(key, "The watchdog is using this adapter and there's no other one "
                                           "to move it to, so it isn't being kept off.")
                        continue
                    log.warning("%s is set to Keep off but the watchdog was using it "
                                "(adapter names may have changed) -- watchdog moved to %s", name, alt)
                    _grace_start(f"watchdog moved from {name} to {alt} (Keep off)")
                    _set_interface(alt)
                _devmode_note(key, None)
                if state == "unmanaged":
                    continue
                if key not in _devmode_applied:
                    ok, _m = _nmcli_ok(["device", "set", name, "autoconnect", "no"])
                    if ok:
                        _devmode_applied.add(key)
                if state.startswith("connect"):
                    ok, msg = _nmcli_ok(["device", "disconnect", name])
                    if ok:
                        _devmode_log_off(name)
                        watched = next((str(o.get("state") or "") for o in devs if o["device"] == INTERFACE), "")
                        if INTERFACE != name and watched == "disconnected":
                            _nmcli_ok(["-w", "0", "device", "connect", INTERFACE], timeout=10)
                            log.info("Keep off: asked NetworkManager to connect %s now", INTERFACE)
                    else:
                        log.warning("Keep off: couldn't disconnect %s: %s", name, msg)
                continue
            if key not in _devmode_applied:
                ok, _m = _nmcli_ok(["device", "set", name, "autoconnect", "yes"])
                if ok:
                    _devmode_applied.add(key)
            if name == INTERFACE:
                _devmode_note(key, None)
                continue
            if state.startswith("connected"):
                _devmode_note(key, None)
                continue
            if state != "disconnected" or _job_running():
                continue
            now = time.monotonic()
            if now - _devmode_last_try.get(key, -1e9) < RECONNECT_INTERVAL_SECS:
                continue
            _devmode_last_try[key] = now
            ok, msg = _keep_on_join(name)
            if ok:
                log.info("Keep on: %s had dropped -- joined it to %s", name, msg)
                _devmode_note(key, None)
            else:
                log.warning("Keep on: couldn't join %s: %s", name, msg)
                _devmode_note(key, "Last try to join failed: " + msg)
        _slow_refresh.set()
    finally:
        _action_lock.release()

def _devmode_loop() -> None:
    while not _shutdown_event.is_set():
        try:
            _devmode_tick()
        except Exception:
            log.exception("Adapter keep on/off check failed -- continuing")
        _devmode_wake.wait(DEVMODE_CHECK_SECS)
        _devmode_wake.clear()

def _devices_public(devs: List[Dict[str, object]], eth: Optional[List[Dict[str, object]]] = None) \
        -> Tuple[List[Dict[str, object]], List[Dict[str, object]], List[Dict[str, object]]]:
    with _devmode_lock:
        modes = {k: dict(v) for k, v in _dev_modes.items()}
        notes = dict(_devmode_notes)
    present = set()

    def shape(group: List[Dict[str, object]], wifi: bool) -> List[Dict[str, object]]:
        out = []
        for d in group:
            key = d.get("hw")
            present.add(key)
            m = modes.get(key) if key else None
            out.append(dict(d, watched=(wifi and d.get("device") == INTERFACE),
                            mode=m["mode"] if m else "auto", mode_note=notes.get(key) if key else None))
        return out

    wifi_out = shape(devs, True)
    eth_out = shape(eth or [], False)
    absent = [{"key": k, "name": v["name"], "mode": v["mode"]}
              for k, v in sorted(modes.items()) if k not in present]
    return wifi_out, eth_out, absent

_conf_lock = threading.Lock()
_networks_changed = threading.Event()
_job: Optional[Dict[str, object]] = None
_STATUS_KNOWN = ("known_good", "unverified", "failed")
_SECURITY_KEYMGMT = {"open": None, "wpa2": "wpa-psk", "wpa3": "sae"}

def _conf_networks() -> List[Dict[str, object]]:
    if not os.path.exists(CONFIG_FILE):
        return []
    return load_wifi_networks()

def _set_network_status(ssid: str, status: str) -> None:
    with _conf_lock:
        nets = _conf_networks()
        changed = False
        for n in nets:
            if n["ssid"] == ssid and n.get("status") != status:
                n["status"] = status
                changed = True
        if changed:
            save_wifi_networks(nets, quiet=True)
            _mark_networks_changed()
            log.info("Network %s tagged %s", ssid, status)

def _security_label(key_mgmt: Optional[str]) -> str:
    return {"": "Open", "none": "Open", "wpa-psk": "WPA2", "sae": "WPA3",
            "wpa-eap": "Enterprise", "owe": "Open (OWE)"}.get((key_mgmt or "").strip(),
                                                              key_mgmt or "Open")

def _nm_wifi_profiles() -> List[Dict[str, object]]:
    uuids = []
    for line in _run_text(["nmcli", "-t", "-f", "UUID,TYPE", "connection", "show"]).splitlines():
        f = _nmcli_split(line)
        if len(f) >= 2 and f[1] == "802-11-wireless":
            uuids.append(f[0])
    if not uuids:
        return []
    args = ["nmcli", "-t", "-f",
            "connection.id,connection.uuid,802-11-wireless.ssid,802-11-wireless.hidden,"
            "802-11-wireless-security.key-mgmt,connection.autoconnect-priority,"
            "connection.autoconnect,802-11-wireless.powersave,ipv4.method,ipv4.addresses,"
            "ipv4.gateway,ipv4.dns,ipv4.ignore-auto-dns,802-11-wireless.cloned-mac-address,"
            "802-11-wireless.band,802-11-wireless.mode",
            "connection", "show"]
    for u in uuids:
        args += ["uuid", u]
    out: List[Dict[str, object]] = []
    cur: Dict[str, object] = {}
    for line in _run_text(args, timeout=10).splitlines():
        parts = _nmcli_split(line)
        key, value = parts[0], ":".join(parts[1:])
        if key == "connection.id":
            cur = {"name": value}
            out.append(cur)
        elif key == "connection.uuid":
            cur["uuid"] = value
        elif key == "802-11-wireless.ssid":
            cur["ssid"] = value if value and value != "--" else None
        elif key == "802-11-wireless.hidden":
            cur["hidden"] = value.strip().lower() == "yes"
        elif key == "802-11-wireless-security.key-mgmt":
            cur["security"] = _security_label(value if value != "--" else "")
        elif key == "connection.autoconnect-priority":
            cur["nm_priority"] = _to_int(value)
        elif key == "connection.autoconnect":
            cur["autoconnect"] = value.strip().lower() != "no"
        elif key == "802-11-wireless.powersave":
            cur["powersave"] = _powersave_code(value)
        elif key in _OPTION_KEYS:
            cur[key] = "" if value.strip() == "--" else value.strip()
    return [p for p in out if p.get("ssid") and p.get("uuid") and p.get("802-11-wireless.mode") != "ap"
            and p.get("name") not in _BAND_COPIES.values()]

def _scan_from_lines(lines: List[List[str]]) -> List[Dict[str, object]]:
    best: Dict[str, Dict[str, object]] = {}
    for f in lines:
        ssid = f[1]
        if not ssid:
            continue
        signal = _first_int(f[5]) or 0
        freq = _first_int(f[4])
        band, _chan = _freq_band_channel(freq)
        sec = f[6].strip()
        entry = {"ssid": ssid, "signal": signal, "band": band,
                 "security": sec if sec and sec != "--" else "Open",
                 "in_use": f[0].strip() == "*"}
        old = best.get(ssid)
        if old is None or signal > int(old["signal"]) or entry["in_use"]:
            entry["in_use"] = entry["in_use"] or bool(old and old["in_use"])
            best[ssid] = entry
    return sorted(best.values(), key=lambda e: -int(e["signal"]))

def _saved_public(slow: Dict[str, object], active_ssid: object) -> Dict[str, object]:
    rows: Dict[str, Dict[str, object]] = {}
    order: List[str] = []
    for n in _conf_networks():
        ssid = str(n["ssid"])
        if ssid in rows:
            continue
        status = n.get("status") if n.get("status") in _STATUS_KNOWN else "unverified"
        rows[ssid] = {"ssid": ssid, "priority": n["priority"], "status": status,
                      "hidden": bool(n.get("hidden")), "security": n.get("security"),
                      "in_conf": True, "in_nm": False}
        order.append(ssid)
    nm_only: List[str] = []
    for prof in slow.get("profiles") or []:
        ssid = str(prof["ssid"])
        row = rows.get(ssid)
        if row is None:
            row = {"ssid": ssid, "priority": None, "status": None,
                   "hidden": bool(prof.get("hidden")), "security": prof.get("security"),
                   "in_conf": False, "in_nm": True}
            rows[ssid] = row
            nm_only.append(ssid)
        row["in_nm"] = True
        row["hidden"] = bool(row["hidden"] or prof.get("hidden"))
        if not row.get("security"):
            row["security"] = prof.get("security")
    by_ssid: Dict[str, List[Dict[str, object]]] = {}
    for prof in slow.get("profiles") or []:
        by_ssid.setdefault(str(prof["ssid"]), []).append(prof)
    scan = {e["ssid"]: e for e in (slow.get("scan") or [])}
    result = []
    for ssid in order + sorted(nm_only, key=str.lower):
        row = rows[ssid]
        profs = by_ssid.get(ssid, [])
        row["autojoin"] = all(p.get("autoconnect", True) for p in profs) if profs else None
        row["powersave"] = (("off" if all(p.get("powersave") == 2 for p in profs) else "default")
                            if profs else None)
        row["options"] = _options_public(profs[0]) if profs else None
        row["in_use"] = ssid == active_ssid
        row["signal"] = scan[ssid]["signal"] if ssid in scan else None
        row["security"] = row.get("security") or (scan[ssid]["security"] if ssid in scan else None)
        result.append(row)
    return {"available": _wifi_backend() is not None, "nm": _nm_on(), "networks": result,
            "test_secs": NEW_NETWORK_TEST_SECS, "fallback_secs": FALLBACK_TEST_SECS}

def _keyfile_escape(value: str) -> str:
    out = value.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\r")
    if out.startswith(" "):
        out = "\\s" + out[1:]
    return out

def _nm_add_profile(ssid: str, security: str, password: str, hidden: bool,
                    autoconnect: bool = True, powersave: Optional[int] = None,
                    real_mac: bool = False) -> Tuple[bool, str]:
    if not os.path.isdir(NM_CONN_DIR):
        return False, f"{NM_CONN_DIR} not found"
    con_uuid = str(uuid.uuid4())
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", ssid)[:24] or "wifi"
    path = os.path.join(NM_CONN_DIR, f"{safe}-wifimon-{con_uuid[:8]}.nmconnection")
    lines = [
        "[connection]",
        f"id={_keyfile_escape(ssid)}",
        f"uuid={con_uuid}",
        "type=wifi",
        "autoconnect=" + ("true" if autoconnect else "false"),
        "",
        "[wifi]",
        "mode=infrastructure",
        "ssid=" + ";".join(str(b) for b in ssid.encode("utf-8")) + ";",
    ]
    if hidden:
        lines.append("hidden=true")
    if powersave is not None:
        lines.append(f"powersave={int(powersave)}")
    if real_mac:
        lines.append("cloned-mac-address=permanent")
    key_mgmt = _SECURITY_KEYMGMT[security]
    if key_mgmt:
        lines += ["", "[wifi-security]", f"key-mgmt={key_mgmt}", f"psk={_keyfile_escape(password)}"]
    lines += ["", "[ipv4]", "method=auto", "", "[ipv6]", "method=auto", ""]
    tmp = path + ".tmp"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        os.replace(tmp, path)
    except OSError as e:
        return False, f"couldn't write the profile: {e}"
    ok, msg = _nmcli_ok(["connection", "load", path])
    if not ok:
        try:
            os.remove(path)
        except OSError:
            pass
        return False, msg or "nmcli couldn't load the profile"
    return True, con_uuid

def _profiles_for(ssid: str) -> List[Dict[str, object]]:
    return [p for p in _nm_wifi_profiles() if p["ssid"] == ssid]

def _activate_and_check(ssid: str, secs: int) -> Tuple[bool, str]:
    deadline = time.monotonic() + secs
    if not _nm_on():
        conf = next((n for n in _conf_networks() if n["ssid"] == ssid), None)
        if conf is None:
            return False, "no saved network"
        if _wifi_backend() != "wpa_cli":
            return False, _no_wifi_tool()[1]
        ok, msg = _connect_wpa_cli(ssid, str(conf.get("psk") or "")), ""
        if not ok:
            return False, "couldn't join " + ssid + " through wpa_supplicant"
        profiles = []
    else:
        profiles = _profiles_for(ssid)
    if profiles:
        ok, msg = _nmcli_ok(["--wait", str(secs), "connection", "up",
                             "uuid", str(profiles[0]["uuid"]), "ifname", INTERFACE],
                            timeout=secs + 15)
    elif _nm_on():
        conf = next((n for n in _conf_networks() if n["ssid"] == ssid), None)
        if conf is None:
            return False, "no saved profile"
        ok, msg = _connect_nmcli(ssid, str(conf.get("psk") or "")), ""
    if not ok:
        return False, msg or "couldn't join"
    while True:
        if is_connected():
            return True, ""
        if time.monotonic() >= deadline:
            return False, _no_internet_reason()
        time.sleep(2)

def _visible_ssids() -> Optional[set]:
    if not _nm_on():
        if _wifi_backend() != "wpa_cli":
            return None
        _wpa_cli_ok(["scan"])
        time.sleep(3)
        names = {f[1] for f in _wpa_scan_lines(None) if f[1]}
        return names or None
    _nmcli_ok(["device", "wifi", "rescan", "ifname", INTERFACE], timeout=15)
    time.sleep(3)
    names = {f[1] for f in _nm_scan_lines() if f[1]}
    return names or None

def _job_public() -> Optional[Dict[str, object]]:
    with _change_lock:
        if _job is None:
            return None
        job = dict(_job)
        job["steps"] = [dict(st) for st in _job["steps"]]
    return job

def _job_step(job: Dict[str, object], ssid: str, role: str, result: str, note: str = "") -> Dict[str, object]:
    step = {"ssid": ssid, "role": role, "result": result, "note": note}
    with _change_lock:
        job["steps"].append(step)
        if result == "trying":
            job["phase"] = f"Trying {ssid}"
    return step

def _job_finish(job: Dict[str, object], state: str, message: str) -> None:
    with _change_lock:
        job["state"] = state
        job["message"] = message
        job["ended_at"] = time.time()
        job["phase"] = None
    level = logging.INFO if state in ("ok", "fallback") else logging.WARNING
    log.log(level, "Connect job: %s", message)

def _try_network(job: Dict[str, object], ssid: str, role: str, secs: int) -> bool:
    _grace_start(f"trying {ssid} from the dashboard")
    step = _job_step(job, ssid, role, "trying")
    ok, note = _activate_and_check(ssid, secs)
    with _change_lock:
        step["result"] = "ok" if ok else "failed"
        step["note"] = note
    return ok

def _connect_job(job: Dict[str, object], previous: Optional[str]) -> None:
    target = str(job["target"])
    try:
        if _try_network(job, target, "target", NEW_NETWORK_TEST_SECS):
            _set_network_status(target, "known_good")
            done = "Reconnected to" if job.get("kind") == "reconnect" else "Switched to"
            _job_finish(job, "ok", f"{done} {target}.")
            return
        _set_network_status(target, "failed")
        with _change_lock:
            why = str(job["steps"][0].get("note") or "") if job["steps"] else ""
        why = f" ({why})" if why else ""

        candidates: List[Tuple[str, str]] = []
        if previous and previous != target:
            candidates.append((previous, "return"))
        no_auto = _autojoin_off_ssids()
        for n in _conf_networks():
            if n.get("status") == "known_good" and n["ssid"] not in (target, previous) \
                    and n["ssid"] not in no_auto:
                candidates.append((str(n["ssid"]), "fallback"))
        hidden = {str(n["ssid"]) for n in _conf_networks() if n.get("hidden")}
        hidden |= {str(p["ssid"]) for p in _nm_wifi_profiles() if p.get("hidden")}
        visible = _visible_ssids() if candidates else None

        for ssid, role in candidates:
            if _shutdown_event.is_set():
                break
            if visible is not None and ssid not in visible and ssid not in hidden:
                _job_step(job, ssid, role, "skipped", "not in range")
                continue
            if _try_network(job, ssid, role, FALLBACK_TEST_SECS):
                _set_network_status(ssid, "known_good")
                _job_finish(job, "fallback", f"{target} didn't connect{why}, so the node went back to {ssid}.")
                return

        _grace_clear()
        _job_finish(job, "failed", f"{target} didn't connect{why}, and no known-good network came back. "
                                   "The watchdog has taken over.")
    except Exception:
        log.exception("Connect job crashed")
        _grace_clear()
        _job_finish(job, "failed", "The connect job hit an unexpected error. The watchdog has taken over.")
    finally:
        _slow_refresh.set()
        _action_lock.release()

def _start_connect_job(target: str, kind: str = "connect") -> Dict[str, object]:
    global _job
    active = _nmcli_active_ap().get("nm_ssid") or _current_ssid()
    job: Dict[str, object] = {
        "id": secrets.token_hex(6), "target": target, "state": "running", "kind": kind,
        "phase": f"Trying {target}", "steps": [], "started_at": time.time(),
        "ended_at": None, "message": None, "previous": active,
    }
    with _change_lock:
        _job = job
    log.info("Connect job: %s (return point: %s)", target, active or "none")
    threading.Thread(target=_connect_job, args=(job, active), name="connect-job",
                     daemon=True).start()
    return job

def _grace_clear() -> None:
    global _grace_until
    with _change_lock:
        _grace_until = None
    log.info("Shutdown timer pause ended")

_SSID_BAD_RE = re.compile(r"[\x00-\x1f\x7f]")

def _check_new_network(body: Dict[str, object]) -> Tuple[Optional[Dict[str, object]], str]:
    ssid, security = body.get("ssid"), body.get("security")
    password, hidden = body.get("password") or "", body.get("hidden") is True
    if not isinstance(ssid, str) or not ssid:
        return None, "Enter the network name."
    if len(ssid.encode("utf-8")) > 32:
        return None, "Network names can be at most 32 bytes."
    if _SSID_BAD_RE.search(ssid) or ssid != ssid.strip():
        return None, "That network name has characters wifimon can't store (control characters, or a space at the start or end)."
    if security not in _SECURITY_KEYMGMT:
        return None, "Pick the security type."
    if not isinstance(password, str):
        return None, "Bad password."
    if security == "open":
        password = ""
    elif not (8 <= len(password) <= 63 and all(" " <= c <= "~" for c in password)) \
            and not (security == "wpa2" and re.fullmatch(r"[0-9A-Fa-f]{64}", password)):
        return None, "WiFi passwords are 8 to 63 ordinary characters (letters, numbers, symbols)."
    return {"ssid": ssid, "security": security, "password": password, "hidden": hidden}, ""

_SETTINGS_SPEC: Dict[str, Tuple[str, type, Optional[float], Optional[float]]] = {
    "no_conn_shutdown_secs":     ("NO_CONN_SHUTDOWN_SECS", int, 60, 86400),
    "network_loss_action":       ("NETWORK_LOSS_ACTION", str, None, None),
    "low_voltage_shutdown_secs": ("LOW_VOLTAGE_SHUTDOWN_SECS", int, 10, 3600),
    "low_voltage_threshold":     ("LOW_VOLTAGE_THRESHOLD", float, 0.70, 1.00),
    "reconnect_interval_secs":   ("RECONNECT_INTERVAL_SECS", int, 5, 600),
    "check_interval":            ("CHECK_INTERVAL", int, 2, 60),
    "ping_target":               ("PING_TARGET", str, None, None),
    "detect_login_pages":        ("DETECT_LOGIN_PAGES", bool, None, None),
    "keep_powersave_off":        ("KEEP_POWERSAVE_OFF", bool, None, None),
    "hw_watchdog":               ("HW_WATCHDOG_ON", bool, None, None),
}
_SETTING_DEFAULTS: Dict[str, object] = {k: globals()[g] for k, (g, _t, _a, _b) in _SETTINGS_SPEC.items()}
_NET_LOSS_ACTIONS = ("reboot", "poweroff")
_HOST_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")
_timers_reset = threading.Event()
_settings_unread: Dict[str, object] = {}

def _settings_current() -> Dict[str, object]:
    return {k: globals()[g] for k, (g, _t, _a, _b) in _SETTINGS_SPEC.items()}

def _settings_public() -> Dict[str, object]:
    return {"values": _settings_current(), "defaults": dict(_SETTING_DEFAULTS),
            "limits": {k: [lo, hi] for k, (_g, _t, lo, hi) in _SETTINGS_SPEC.items()
                       if lo is not None}}

def _validate_settings(raw: object) -> Tuple[Optional[Dict[str, object]], str]:
    if not isinstance(raw, dict):
        return None, "No settings given."
    out: Dict[str, object] = {}
    for key, value in raw.items():
        if key not in _SETTINGS_SPEC:
            return None, f"Unknown setting: {key}"
        _g, kind, lo, hi = _SETTINGS_SPEC[key]
        if kind is bool:
            if not isinstance(value, bool):
                return None, f"{key} must be on or off."
            out[key] = value
            continue
        if key == "network_loss_action":
            if value not in _NET_LOSS_ACTIONS:
                return None, "When the network is lost: pick Reboot or Power off."
            out[key] = value
            continue
        if kind is str:
            if not isinstance(value, str) or not _HOST_RE.match(value.strip()):
                return None, "The internet-check address must be a host name or IP address."
            out[key] = value.strip()
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None, f"{key} must be a number."
        if kind is int:
            if value != int(value):
                return None, f"{key} must be a whole number."
            value = int(value)
        else:
            value = round(float(value), 3)
        if not (lo <= value <= hi):
            return None, f"{key} must be between {lo} and {hi}."
        out[key] = value
    return out, ""

def _apply_settings(values: Dict[str, object], persist: bool = True) -> Optional[str]:
    before = _settings_current()
    for key, value in values.items():
        globals()[_SETTINGS_SPEC[key][0]] = value
    if any(before[k] != v for k, v in values.items()
           if k not in ("detect_login_pages", "keep_powersave_off", "hw_watchdog", "network_loss_action")):
        _timers_reset.set()
    notes: List[str] = []
    if "detect_login_pages" in values:
        notes.append(_apply_login_page_detection(bool(values["detect_login_pages"])) or "")
    if "keep_powersave_off" in values:
        notes.append(_apply_keep_powersave_off(bool(values["keep_powersave_off"])) or "")
    if "hw_watchdog" in values and persist:
        notes.append(_apply_hw_watchdog(bool(values["hw_watchdog"])) or "")
    if persist:
        for key in values:
            _settings_unread.pop(key, None)
        _save_state({"settings": {**_settings_current(), **_settings_unread}})
    return " ".join(n for n in notes if n) or None

def _watchdogs_public() -> Dict[str, bool]:
    return {"wifi": bool(WIFI_WATCHDOG_ON), "voltage": bool(VOLTAGE_WATCHDOG_ON)}

def _set_watchdogs(wifi: Optional[bool] = None, voltage: Optional[bool] = None,
                   persist: bool = True) -> None:
    global WIFI_WATCHDOG_ON, VOLTAGE_WATCHDOG_ON
    if wifi is not None:
        WIFI_WATCHDOG_ON = bool(wifi)
    if voltage is not None:
        VOLTAGE_WATCHDOG_ON = bool(voltage)
    if persist:
        _save_state({"watchdogs": _watchdogs_public()})

def _load_watchdogs() -> None:
    try:
        data = json.loads(_section_text("settings", STATE_FILE) or "{}")
    except ValueError:
        return
    saved = data.get("watchdogs") if isinstance(data, dict) else None
    if not isinstance(saved, dict):
        return
    _set_watchdogs(wifi=saved.get("wifi") if isinstance(saved.get("wifi"), bool) else None,
                   voltage=saved.get("voltage") if isinstance(saved.get("voltage"), bool) else None,
                   persist=False)
    if not (WIFI_WATCHDOG_ON and VOLTAGE_WATCHDOG_ON):
        log.info("Watchdogs: WiFi %s, voltage %s", "on" if WIFI_WATCHDOG_ON else "OFF",
                 "on" if VOLTAGE_WATCHDOG_ON else "OFF")

def _saved_hw_watchdog() -> bool:
    try:
        data = json.loads(_section_text("settings", STATE_FILE) or "{}")
    except ValueError:
        return bool(HW_WATCHDOG_ON)
    saved = (data.get("settings") or {}) if isinstance(data, dict) else {}
    value = saved.get("hw_watchdog") if isinstance(saved, dict) else None
    return value if isinstance(value, bool) else bool(HW_WATCHDOG_ON)

def _load_saved_settings() -> None:
    try:
        data = json.loads(_section_text("settings", STATE_FILE) or "{}")
    except ValueError:
        return
    saved = data.get("settings") if isinstance(data, dict) else None
    if not saved:
        return
    if not isinstance(saved, dict):
        log.warning("Ignoring saved watchdog settings in %s: not a list of settings", STATE_FILE)
        return
    values: Dict[str, object] = {}
    for key, value in saved.items():
        good, err = _validate_settings({key: value})
        if good is None:
            _settings_unread[str(key)] = value
            log.warning("Saved watchdog setting %s not used, the others are kept: %s", _log_safe(str(key)), err)
        else:
            values.update(good)
    _apply_settings(values, persist=False)
    log.info("Loaded watchdog settings from %s", STATE_FILE)

def _nm_secret(ssid: str) -> str:
    for prof in _profiles_for(ssid):
        txt = _run_text(["nmcli", "-s", "--escape", "no", "-g",
                         "802-11-wireless-security.psk", "connection", "show",
                         "uuid", str(prof["uuid"])])
        secret = txt.rstrip("\n")
        if secret:
            return secret
    return ""

def _move_network(ssid: str, direction: str) -> Optional[str]:
    with _conf_lock:
        nets = _conf_networks()
        idx = next((i for i, n in enumerate(nets) if n["ssid"] == ssid), None)
        if idx is None:
            return f"{ssid} isn't in the reconnect list."
        other = idx - 1 if direction == "up" else idx + 1
        if not 0 <= other < len(nets):
            return None
        nets[idx], nets[other] = nets[other], nets[idx]
        for i, n in enumerate(nets, start=1):
            n["priority"] = i
        save_wifi_networks(nets, quiet=True)
    _mark_networks_changed()
    return None

def _track_networks(ssids: List[str]) -> List[str]:
    added: List[str] = []
    with _conf_lock:
        nets = _conf_networks()
        have = {str(n["ssid"]) for n in nets}
        profiles = _nm_wifi_profiles()
        for ssid in ssids:
            prof = next((p for p in profiles if p["ssid"] == ssid), None)
            if ssid in have or prof is None:
                continue
            nets.append({"ssid": ssid, "psk": _nm_secret(ssid),
                         "priority": max((int(n["priority"]) for n in nets), default=0) + 1,
                         "status": "unverified", "hidden": bool(prof.get("hidden")),
                         "security": prof.get("security") or ""})
            have.add(ssid)
            added.append(ssid)
        if added:
            save_wifi_networks(nets, quiet=True)
    if added:
        _mark_networks_changed()
    return added

_SECURITY_FROM_LABEL = {"Open": "open", "WPA2": "wpa2", "WPA3": "wpa3"}

_rec_lock = threading.Lock()
_rec: Dict[str, object] = {"active": False}

def _cpu_temp() -> Optional[float]:
    raw = _read_text("/sys/class/thermal/thermal_zone0/temp")
    try:
        return round(int(str(raw).strip()) / 1000.0, 1)
    except (TypeError, ValueError):
        return None

def _snapshot(label: str) -> Dict[str, object]:
    st = _build_status()
    now = float(st["now"])
    wd = {k: v for k, v in dict(st["watchdog"]).items()
          if k not in ("settings", "recording")}
    return {
        "label": label,
        "at": now,
        "interface": INTERFACE,
        "wifi": st["wifi"],
        "net": st["net"],
        "watchdog": wd,
        "power": st["power"],
        "temp_c": _cpu_temp(),
        "data_age_secs": {
            "fast": round(now - st["fast_at"], 1) if st.get("fast_at") else None,
            "slow": round(now - st["slow_at"], 1) if st.get("slow_at") else None,
        },
    }

_TRIGGER_WORDS = {"no_conn": "no connection", "low_voltage": "low voltage"}

def _recorder_tick(down_since: Optional[float], lowv_since: Optional[float], now_mono: float) -> None:
    trigger = "low_voltage" if lowv_since is not None else ("no_conn" if down_since is not None else None)
    with _rec_lock:
        active = bool(_rec.get("active"))
        current = _rec.get("trigger")
        last = _rec.get("last_mono")
    if trigger is None:
        if active:
            with _rec_lock:
                n = len(_rec.get("items") or []) + 1
                _rec.clear()
                _rec["active"] = False
            log.info("Problem cleared -- %d recorded snapshot(s) discarded", n)
        return
    if not active:
        _slow_refresh.set()
        snap = _snapshot("problem started")
        with _rec_lock:
            _rec.clear()
            _rec.update(active=True, trigger=trigger, started_at=time.time(), first=snap,
                        items=[], last_mono=now_mono, final=None)
        log.info("Recording details in case of a shutdown (%s)", _TRIGGER_WORDS[trigger])
        return
    if trigger != current:
        with _rec_lock:
            _rec["trigger"] = trigger
        log.info("Recording continues -- now %s", _TRIGGER_WORDS[trigger])
    every = SNAPSHOT_LOWV_EVERY_SECS if trigger == "low_voltage" else SNAPSHOT_EVERY_SECS
    if last is not None and now_mono - float(last) < every:
        return
    if trigger == "no_conn":
        _slow_refresh.set()
    snap = _snapshot("during countdown")
    with _rec_lock:
        items = _rec.setdefault("items", [])
        items.append(snap)
        del items[:-SNAPSHOT_KEEP]
        _rec["last_mono"] = now_mono

def _recorder_final(trigger: str) -> None:
    try:
        fast = _collect_fast()
        with _status_lock:
            _status["fast"] = fast
            _status["fast_at"] = time.time()
        if trigger != "low_voltage":
            slow = _collect_slow()
            with _status_lock:
                _status["slow"] = slow
                _status["slow_at"] = time.time()
    except Exception:
        log.exception("Couldn't refresh details for the final snapshot")
    snap = _snapshot("shutdown decided")
    with _rec_lock:
        if not _rec.get("active"):
            _rec.clear()
            _rec.update(active=True, trigger=trigger, started_at=time.time(), first=None, items=[])
        _rec["trigger"] = trigger
        _rec["final"] = snap
    log.info("Final snapshot taken before shutdown")

def _recording_public(full: bool = False) -> Optional[Dict[str, object]]:
    with _rec_lock:
        if not _rec.get("active"):
            return None
        items = list(_rec.get("items") or [])
        out: Dict[str, object] = {
            "trigger": _rec.get("trigger"),
            "started_at": _rec.get("started_at"),
            "count": len(items) + (1 if _rec.get("first") else 0) + (1 if _rec.get("final") else 0),
            "final": _rec.get("final") is not None,
        }
        if full:
            out["snapshots"] = ([_rec["first"]] if _rec.get("first") else []) + items + \
                               ([_rec["final"]] if _rec.get("final") else [])
    return out

_REPORT_NAME_RE = re.compile(r"^(shutdown|test|unclean)-\d{8}-\d{6}(-\d+)?\.json$")
_report_lock = threading.Lock()
_report_cache: Dict[str, Tuple[float, Dict[str, object]]] = {}
_KIND_WORDS = {"shutdown": "Shutdown", "test": "Test report", "unclean": "Unclean stop"}

def _durable_write(path: str, data: bytes, dir_mode: int = 0o700) -> None:
    folder = os.path.dirname(path)
    os.makedirs(folder, mode=dir_mode, exist_ok=True)
    atomic_write(path, data, mode=0o600)

def _report_files() -> List[str]:
    try:
        names = [n for n in os.listdir(REPORT_DIR) if _REPORT_NAME_RE.match(n)]
    except OSError:
        return []
    def mtime(n: str) -> float:
        try:
            return os.stat(os.path.join(REPORT_DIR, n)).st_mtime
        except OSError:
            return 0.0
    return sorted(names, key=lambda n: (mtime(n), n))

def _report_path(name: object) -> Optional[str]:
    if not isinstance(name, str) or not _REPORT_NAME_RE.match(name):
        return None
    return os.path.join(REPORT_DIR, name)

def _fit_report(report: Dict[str, object]) -> bytes:
    data = json.dumps(report, indent=1).encode("utf-8")
    while len(data) > REPORT_MAX_BYTES:
        diag = report.get("diagnostics") or {}
        snaps = report.get("snapshots") or []
        acts = report.get("activity") or []
        if diag:
            key = max(diag, key=lambda k: len(str(diag[k])))
            text = str(diag[key])
            if len(text) > 400:
                diag[key] = "...(shortened)\n" + text[-(len(text) // 2):]
            else:
                del diag[key]
        elif len(snaps) > 2:
            snaps.pop(1)
        elif acts:
            acts.pop(0)
        else:
            break
        report["trimmed"] = True
        data = json.dumps(report, indent=1).encode("utf-8")
    return data

def _save_report(report: Dict[str, object], name: Optional[str] = None) -> str:
    with _report_lock:
        if name is None:
            base = f"{report['kind']}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(float(report['created_at'])))}"
            name, n = base + ".json", 1
            while os.path.exists(os.path.join(REPORT_DIR, name)):
                name, n = f"{base}-{n}.json", n + 1
        _durable_write(os.path.join(REPORT_DIR, name), _fit_report(report))
        for old in _report_files()[:-REPORT_KEEP]:
            try:
                os.remove(os.path.join(REPORT_DIR, old))
            except OSError:
                pass
    return name

def _build_report(kind: str, trigger: str, reason: str) -> Dict[str, object]:
    rec = _recording_public(full=True) or {}
    snaps = list(rec.get("snapshots") or [])
    if not snaps and kind == "test":
        snaps = [_snapshot("test (now)")]
    return {
        "format": 1,
        "kind": kind,
        "trigger": trigger,
        "reason": reason,
        "created_at": time.time(),
        "host": socket.gethostname(),
        "wifimon_version": APP_VERSION,
        "interface": INTERFACE,
        "problem_started_at": rec.get("started_at"),
        "settings": _settings_current(),
        "snapshots": snaps,
        "activity": _activity_since(0)["entries"],
        "health": _health_public(full=True),
        "diagnostics": {},
    }

def _diagnostics(budget: float) -> Dict[str, str]:
    deadline = time.monotonic() + budget
    nm = _nm_on()
    cmds = [
        ("WiFi link", ["iw", "dev", INTERFACE, "link"]),
        ("Devices", ["nmcli", "-t", "device"] if nm else ["ip", "-br", "link"]),
        ("Addresses", ["ip", "addr", "show"]),
        ("Routes", ["ip", "route", "show"]),
        ("Radio blocks", ["rfkill", "list"]),
        ("NetworkManager log" if nm else "wpa_supplicant log",
         ["journalctl", "-u", "NetworkManager" if nm else "wpa_supplicant", "-n", "50",
          "--no-pager", "-o", "short-iso"]),
        ("Kernel messages", ["journalctl", "-k", "-n", "40", "--no-pager", "-o", "short-iso"]),
    ]
    out: Dict[str, str] = {}
    for label, cmd in cmds:
        left = deadline - time.monotonic()
        if left < 0.5:
            out[label] = "(skipped: out of time before power-off)"
            continue
        if not shutil.which(cmd[0]):
            continue
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                               timeout=min(5.0, left))
            text = (r.stdout or "") + (r.stderr or "")
        except subprocess.TimeoutExpired:
            text = "(timed out)"
        except OSError as e:
            text = f"({e})"
        out[label] = text[-8000:] if len(text) > 8000 else text
    return out

def _shutdown_report(reason: str, trigger: str) -> None:
    try:
        report = _build_report("shutdown", trigger, reason)
        name = _save_report(report)
        log.info("Shutdown report saved: %s/%s", REPORT_DIR, name)
        report["diagnostics"] = _diagnostics(5.0 if trigger == "low_voltage" else 10.0)
        report["activity"] = _activity_since(0)["entries"]
        _save_report(report, name)
    except Exception:
        log.exception("Couldn't save the shutdown report")

def _report_summary(name: str) -> Optional[Dict[str, object]]:
    path = os.path.join(REPORT_DIR, name)
    try:
        mtime = os.stat(path).st_mtime
    except OSError:
        return None
    cached = _report_cache.get(name)
    if cached and cached[0] == mtime:
        return cached[1]
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    summary = {
        "name": name, "kind": data.get("kind"), "trigger": data.get("trigger"),
        "reason": data.get("reason"), "created_at": data.get("created_at"),
        "size": os.path.getsize(path), "snapshots": len(data.get("snapshots") or []),
    }
    _report_cache[name] = (mtime, summary)
    return summary

def _reports_list() -> List[Dict[str, object]]:
    out = [s for s in (_report_summary(n) for n in reversed(_report_files())) if s]
    for stale in set(_report_cache) - {str(s["name"]) for s in out}:
        _report_cache.pop(stale, None)
    return out

def _reports_stamp() -> str:
    files = _report_files()
    return f"{len(files)}:{files[-1] if files else ''}"

def _last_report_banner() -> Optional[Dict[str, object]]:
    for s in _reports_list():
        if s["kind"] in ("shutdown", "unclean"):
            at = float(s.get("created_at") or 0)
            if at < _started_wall and time.time() - at < 7 * 86400:
                return s
            return None
    return None

def _fmt_time(t: object) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(t)))
    except (TypeError, ValueError):
        return "unknown"

def _report_text(r: Dict[str, object]) -> str:
    kind = _KIND_WORDS.get(str(r.get("kind")), str(r.get("kind")))
    lines = [f"wifimon {kind.lower()}", "=" * 40,
             f"Node:           {r.get('host')} ({r.get('interface')}), wifimon {r.get('wifimon_version')}",
             f"What happened:  {r.get('reason')}",
             f"Saved at:       {_fmt_time(r.get('created_at'))}"]
    if r.get("problem_started_at"):
        secs = float(r["created_at"]) - float(r["problem_started_at"])
        lines.append(f"Problem began:  {_fmt_time(r['problem_started_at'])} ({int(secs)} s before)")
    st = r.get("settings") or {}
    if st:
        lines.append("Limits:         no connection {no_conn_shutdown_secs} s, low voltage {low_voltage_shutdown_secs} s "
                     "below {low_voltage_threshold} V, internet check {ping_target}".format(**st))
    if r.get("previous_run"):
        pr = r["previous_run"]
        lines.append(f"Previous run:   started {_fmt_time(pr.get('started_at'))}, wifimon {pr.get('version')}")
    hl = r.get("health") or {}
    if hl:
        stalls = hl.get("chip_stalls")
        lines.append(f"WiFi today:     {hl.get('blips', 0)} brief blip(s), {hl.get('drops', 0)} drop(s), "
                     f"{'n/a' if stalls is None else stalls} WiFi chip stall(s)")
    if r.get("trimmed"):
        lines.append("Note:           this report was shortened to fit the size limit")
    snaps = r.get("snapshots") or []
    lines += ["", f"Timeline ({len(snaps)} snapshots)", "-" * 40,
              f"{'Time':<9} {'Network':<18} {'Signal':>8} {'IP address':<16} {'Internet':<10} {'Volts':>6} {'Temp':>6}  Note"]
    for sn in snaps:
        w, n, p = sn.get("wifi") or {}, sn.get("net") or {}, sn.get("power") or {}
        net = "yes" if n.get("internet") else ("router" if n.get("via") == "gateway" else "no")
        sig = f"{w['signal_dbm']:.0f} dBm" if isinstance(w.get("signal_dbm"), (int, float)) else "-"
        lines.append(f"{time.strftime('%H:%M:%S', time.localtime(sn.get('at', 0))):<9} "
                     f"{str(w.get('ssid') or '(none)')[:18]:<18} {sig:>8} {str(w.get('ip4') or '-'):<16} {net:<10} "
                     f"{str(p.get('volts') or '-'):>6} {str(sn.get('temp_c') or '-'):>6}  {sn.get('label', '')}")
    acts = r.get("activity") or []
    lines += ["", f"Activity log ({len(acts)} lines)", "-" * 40]
    for a in acts:
        lines.append(f"{time.strftime('%H:%M:%S', time.localtime(a.get('at', 0)))} {str(a.get('level')).upper():<8} {a.get('msg')}")
    chip = hl.get("chip_lines") or []
    if chip:
        lines += ["", f"Recent WiFi chip messages ({len(chip)})", "-" * 40]
        for c in chip:
            lines.append(f"{_fmt_time(c.get('at'))}  {c.get('text')}")
    for label, text in (r.get("diagnostics") or {}).items():
        lines += ["", f"--- {label} ---", str(text).rstrip()]
    lines += ["", "Full detail (every value of every snapshot) is in the JSON version of this report."]
    return "\n".join(lines) + "\n"

def _boot_id() -> str:
    return (_read_text("/proc/sys/kernel/random/boot_id") or "").strip()

def _marker_check_and_set() -> None:
    try:
        prev = json.loads(_read_text(RUN_MARKER) or "null")
    except ValueError:
        prev = None
    if isinstance(prev, dict):
        started = float(prev.get("started_at") or 0)
        explained = any(s["kind"] == "shutdown" and float(s.get("created_at") or 0) >= started
                        for s in _reports_list())
        if not explained:
            same_boot = bool(prev.get("boot_id")) and prev.get("boot_id") == _boot_id()
            if same_boot:
                reason = "wifimon stopped unexpectedly (crashed or was killed); the node kept running"
                cmd = ["journalctl", "-u", "wifimon", "-n", "40", "--no-pager", "-o", "short-iso"]
                label = "wifimon log (end)"
            else:
                reason = "The node lost power or restarted without a clean shutdown"
                cmd = ["journalctl", "-b", "-1", "-n", "60", "--no-pager", "-o", "short-iso"]
                label = "Previous boot log (end)"
            diag: Dict[str, str] = {}
            if shutil.which("journalctl"):
                try:
                    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=10)
                    text = (r.stdout or "") + (r.stderr or "")
                except (subprocess.SubprocessError, OSError) as e:
                    text = f"({e})"
                if not same_boot and ("No journal boot entry" in text or not text.strip()):
                    text = ("The system journal isn't kept across restarts on this node, so there is "
                            "no log from before the power loss.\n" + text)
                diag[label] = text[-8000:]
            report = {
                "format": 1, "kind": "unclean", "trigger": "unclean", "reason": reason,
                "created_at": time.time(), "host": socket.gethostname(), "wifimon_version": APP_VERSION,
                "interface": INTERFACE, "problem_started_at": None, "settings": _settings_current(),
                "previous_run": prev, "snapshots": [], "activity": [], "diagnostics": diag,
            }
            try:
                name = _save_report(report)
                log.warning("%s -- report saved: %s/%s", reason, REPORT_DIR, name)
            except OSError as e:
                log.warning("%s (couldn't save a report: %s)", reason, e)
            try:
                alert("unclean", "Unclean stop", reason + ".")
            except Exception as e:
                log.warning("Couldn't record the unclean-stop alert: %s", e)
    marker = {"started_at": _started_wall, "boot_id": _boot_id(), "pid": os.getpid(),
              "version": APP_VERSION}
    try:
        _durable_write(RUN_MARKER, json.dumps(marker).encode("utf-8"), dir_mode=0o755)
    except OSError as e:
        log.warning("Couldn't write %s: %s", RUN_MARKER, e)

def _marker_clear() -> None:
    try:
        os.remove(RUN_MARKER)
    except FileNotFoundError:
        pass
    except OSError as e:
        log.warning("Couldn't remove %s: %s", RUN_MARKER, e)

_nm_sync_wanted = threading.Event()

def _mark_networks_changed() -> None:
    _networks_changed.set()
    _nm_sync_wanted.set()

def _nm_profile_files() -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in _run_text(["nmcli", "-t", "-f", "UUID,FILENAME", "connection", "show"]).splitlines():
        f = _nmcli_split(line)
        if len(f) >= 2 and f[0]:
            out[f[0]] = ":".join(f[1:])
    return out

def _nm_modify_auto(uuid_: str, props: Dict[str, str]) -> Tuple[bool, str]:
    args = ["connection", "modify"]
    if _nm_profile_files().get(uuid_, "").startswith(NM_RUN_CONN_DIR + "/"):
        args.append("--temporary")
    args += ["uuid", uuid_]
    for k, v in props.items():
        args += [k, v]
    return _nmcli_ok(args)

_NM_TEMP_RE = re.compile(r"^(.+\.nmconnection)\.[A-Za-z0-9]{6}$")
_NM_TIDY_MIN_AGE = 600
_NM_TIDY_MAX_READ = 65536
NETWORKD_OFF_FILE = os.path.join(STATE_DIR, "networkd_off.json")
_tidy_lock = threading.Lock()

def _nm_keyfile_ids(path: str) -> Tuple[str, str]:
    try:
        with open(path, "rb") as f:
            text = f.read(_NM_TIDY_MAX_READ).decode("utf-8", "replace")
    except OSError:
        return "", ""
    section, uid, name = "", "", ""
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s[1:-1].strip().lower()
            continue
        if section != "connection" or "=" not in s:
            continue
        k, _, v = s.partition("=")
        k = k.strip().lower()
        if k == "uuid" and not uid:
            uid = v.strip()
        elif k == "id" and not name:
            name = v.strip()
    return uid, name

def _nm_tidy_scan() -> Dict[str, object]:
    now = time.time()
    try:
        names = sorted(os.listdir(NM_CONN_DIR))
    except OSError as e:
        return {"ok": False, "message": f"Couldn't read {NM_CONN_DIR}: {e.strerror or e}", "remove": [], "keep": []}
    files: Dict[str, Dict[str, object]] = {}
    for n in names:
        path = os.path.join(NM_CONN_DIR, n)
        try:
            st = os.lstat(path)
        except OSError:
            continue
        if not stat.S_ISREG(st.st_mode):
            continue
        files[n] = {"name": n, "size": st.st_size, "mtime": st.st_mtime, "age": now - st.st_mtime}
    in_use = {os.path.basename(p) for p in _nm_profile_files().values()
              if os.path.dirname(p) == NM_CONN_DIR}
    remove: List[Dict[str, object]] = []
    keep: List[Dict[str, object]] = []
    groups: Dict[str, List[Dict[str, object]]] = {}
    for n, f in files.items():
        m = _NM_TEMP_RE.match(n)
        if m:
            if m.group(1) in files and f["age"] >= _NM_TIDY_MIN_AGE:
                remove.append({"name": n, "why": "a leftover temporary copy of " + m.group(1) +
                               " (a write that a reset or power cut stopped)"})
            continue
        if not n.endswith(".nmconnection"):
            continue
        if f["size"] == 0:
            if n not in in_use and f["age"] >= _NM_TIDY_MIN_AGE:
                remove.append({"name": n, "why": "an empty profile file"})
            continue
        uid, label = _nm_keyfile_ids(os.path.join(NM_CONN_DIR, n))
        if uid:
            f["label"] = label or uid
            groups.setdefault(uid, []).append(f)
    for uid, group in groups.items():
        if len(group) < 2:
            continue
        used = [g for g in group if g["name"] in in_use]
        kept = used[0] if used else max(group, key=lambda g: (g["mtime"], g["name"]))
        keep.append({"name": kept["name"], "why": ("the copy NetworkManager uses" if used else "the newest copy") +
                     " of " + str(kept["label"])})
        for g in group:
            if g is not kept and g["name"] not in in_use:
                remove.append({"name": g["name"], "why": "another saved copy of " + str(g["label"]) +
                               " (same profile ID)"})
    remove.sort(key=lambda r: str(r["name"]))
    return {"ok": True, "folder": NM_CONN_DIR, "remove": remove, "keep": keep}

def _nm_tidy_clean(names: List[str]) -> Tuple[int, List[str]]:
    with _tidy_lock:
        allowed = {str(r["name"]) for r in _nm_tidy_scan().get("remove", [])}
        removed, problems = 0, []
        for n in names:
            if n not in allowed or "/" in n or n in (".", ".."):
                continue
            path = os.path.join(NM_CONN_DIR, n)
            try:
                if not stat.S_ISREG(os.lstat(path).st_mode):
                    continue
                os.remove(path)
                removed += 1
            except OSError as e:
                problems.append(f"{n}: {e.strerror or e}")
        if removed:
            ok, msg = _nmcli_ok(["connection", "reload"])
            if not ok:
                problems.append("nmcli connection reload: " + msg)
        return removed, problems

def _systemctl_word(verb: str, unit: str) -> str:
    try:
        r = subprocess.run(["systemctl", verb, unit], capture_output=True, text=True, timeout=10)
    except (subprocess.SubprocessError, OSError):
        return "unknown"
    return (r.stdout or "").strip().splitlines()[0] if (r.stdout or "").strip() else "unknown"

def _networkd_units() -> List[Tuple[str, str]]:
    out = []
    for line in _run_text(["systemctl", "list-unit-files", "--no-legend", "--no-pager",
                           "systemd-networkd*"], timeout=10).splitlines():
        f = line.split()
        if len(f) >= 2 and re.match(r"^systemd-networkd[A-Za-z0-9-]*\.(service|socket)$", f[0]):
            out.append((f[0], f[1]))
    return out

def _networkd_off_record() -> Dict[str, object]:
    try:
        with open(NETWORKD_OFF_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or not isinstance(data.get("units"), list):
        return {}
    units = [u for u in data["units"] if isinstance(u, str) and re.match(
        r"^systemd-networkd[A-Za-z0-9-]*\.(service|socket)$", u)]
    return {"units": units, "at": data.get("at")}

def _netwait_scan() -> Dict[str, object]:
    nm = _systemctl_word("is-active", "NetworkManager.service") == "active"
    nd = _systemctl_word("is-active", "systemd-networkd.service") == "active"
    managed: List[str] = []
    if nd:
        for line in _run_text(["networkctl", "list", "--no-legend", "--no-pager"], timeout=10).splitlines():
            f = line.split()
            if len(f) >= 5 and f[1] != "lo" and f[4] not in ("unmanaged",):
                managed.append(f"{f[1]} ({f[4]})")
    rec = _networkd_off_record()
    state = "ok"
    if nm and nd and not managed:
        state = "idle_networkd"
    elif nm and nd and managed:
        state = "both"
    return {"networkmanager": nm, "networkd": nd, "networkd_links": managed, "state": state,
            "turned_off": rec.get("units") or [], "turned_off_at": rec.get("at")}

def _netwait_fix() -> Tuple[bool, str]:
    with _tidy_lock:
        scan = _netwait_scan()
        if scan["state"] != "idle_networkd":
            return False, "Nothing to fix: systemd-networkd is not running idle next to NetworkManager."
        units = [u for u, st in _networkd_units() if st == "enabled"]
        prev = _networkd_off_record().get("units") or []
        try:
            _durable_write(NETWORKD_OFF_FILE, json.dumps(
                {"units": sorted(set(units) | set(prev)), "at": int(time.time())}, sort_keys=True).encode("utf-8"))
        except OSError as e:
            return False, f"Couldn't save what is being turned off: {e}"
        notes = []
        if units:
            ok, msg = _nmcli_free_run(["systemctl", "disable"] + units)
            if not ok:
                notes.append(msg)
        names = [u for u, _st in _networkd_units()]
        socks = [u for u in names if u.endswith(".socket")]
        ok, msg = _nmcli_free_run(["systemctl", "stop"] + socks + ["systemd-networkd.service"])
        if not ok:
            notes.append(msg)
        still = _systemctl_word("is-active", "systemd-networkd.service") == "active"
        if still:
            return False, "systemd-networkd is still running. " + "; ".join(notes)
        return True, "systemd-networkd is off. NetworkManager keeps running the network." + (
            " " + "; ".join(notes) if notes else "")

def _netwait_undo() -> Tuple[bool, str]:
    with _tidy_lock:
        units = _networkd_off_record().get("units") or []
        if not units:
            return False, "wifimon has not turned systemd-networkd off on this node."
        ok, msg = _nmcli_free_run(["systemctl", "enable"] + list(units))
        start = [u for u in units if u.endswith(".socket")] + ["systemd-networkd.service"]
        ok2, msg2 = _nmcli_free_run(["systemctl", "start"] + start)
        if not (ok and ok2):
            return False, "Couldn't turn systemd-networkd back on: " + "; ".join(m for m in (msg, msg2) if m)
        try:
            os.remove(NETWORKD_OFF_FILE)
        except OSError:
            pass
        return True, "systemd-networkd is back on, as it was."

def _sync_nm_priorities() -> None:
    if not _nm_on():
        return
    with _conf_lock:
        nets = _conf_networks()
    want: Dict[str, int] = {}
    for i, net in enumerate(nets):
        want.setdefault(str(net["ssid"]), len(nets) - i)
    changed = []
    for prof in _nm_wifi_profiles():
        target = want.get(str(prof["ssid"]))
        if target is None or prof.get("nm_priority") == target:
            continue
        ok, msg = _nm_modify_auto(str(prof["uuid"]), {"connection.autoconnect-priority": str(target)})
        if ok:
            changed.append(f"{prof['name']}={target}")
        else:
            log.warning("Couldn't set NetworkManager join order for %s: %s", prof["ssid"], msg)
    if changed:
        log.info("NetworkManager join order updated to match the reconnect list: %s",
                 ", ".join(changed))

def _nm_sync_loop() -> None:
    while not _shutdown_event.is_set():
        if not _nm_sync_wanted.wait(timeout=1.0):
            continue
        if _shutdown_event.wait(1.0):
            return
        _nm_sync_wanted.clear()
        try:
            _sync_nm_priorities()
        except Exception:
            log.exception("NetworkManager join-order sync failed")

def _nm_event(line: str) -> Optional[Tuple[int, str]]:
    line = line.strip()
    if not line:
        return None
    if line.startswith("Connectivity is now"):
        m = re.search(r"'(\w+)'", line)
        state = m.group(1) if m else ""
        return (logging.WARNING if state in ("portal", "limited", "none") else logging.INFO, line)
    if "primary connection" in line:
        return logging.INFO, line
    dev, sep, rest = line.partition(": ")
    if not sep or dev.startswith("p2p-dev-") or not (dev.startswith("wl") or dev == INTERFACE):
        return None
    rest = rest.strip()
    if rest.startswith("using connection"):
        return logging.INFO, line
    if rest == "connecting (need authentication)":
        return logging.INFO, f"{line} (password handshake)"
    if rest in ("connected", "disconnected"):
        return logging.INFO, line
    if rest in ("unavailable", "unmanaged", "device removed"):
        return logging.WARNING, line
    return None

_NM_EVENT_REPEAT_SECS = 10.0
_NM_EVENT_PER_MIN = 30
_nm_event_last: Dict[str, float] = {}
_nm_event_times: List[float] = []
_nm_monitor_proc: Optional[subprocess.Popen] = None

def _nm_event_log(line: str) -> None:
    global _auth_pending_since
    stripped = line.strip()
    if _dev_modes and stripped.startswith("wl") and ": " in stripped \
            and not stripped.startswith("p2p-dev-"):
        _devmode_wake.set()
    if KEEP_POWERSAVE_OFF and stripped == f"{INTERFACE}: connected":
        _ps_check.set()
    if stripped == f"{INTERFACE}: connecting (need authentication)":
        if _auth_pending_since is None:
            _auth_pending_since = time.monotonic()
    elif stripped.startswith(f"{INTERFACE}: connected"):
        _auth_pending_since = None
    event = _nm_event(line)
    if event is None:
        return
    level, text = event
    now = time.monotonic()
    if now - _nm_event_last.get(text, -1e9) < _NM_EVENT_REPEAT_SECS:
        return
    _nm_event_last[text] = now
    if len(_nm_event_last) > 200:
        for k in [k for k, t in _nm_event_last.items() if now - t > _NM_EVENT_REPEAT_SECS]:
            del _nm_event_last[k]
    _nm_event_times[:] = [t for t in _nm_event_times if now - t < 60]
    if len(_nm_event_times) >= _NM_EVENT_PER_MIN:
        if len(_nm_event_times) == _NM_EVENT_PER_MIN:
            _nm_event_times.append(now)
            log.warning("NetworkManager: too many events -- skipping more for a minute")
        return
    _nm_event_times.append(now)
    log.log(level, "NetworkManager: %s", text[:300])

def _nm_monitor_loop() -> None:
    global _nm_monitor_proc
    delay = 5
    while not _shutdown_event.is_set():
        nm = shutil.which("nmcli")
        if not nm or not _nm_on():
            if _shutdown_event.wait(60):
                return
            continue
        started = time.monotonic()
        try:
            proc = subprocess.Popen([nm, "monitor"], stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                    errors="replace", bufsize=1,
                                    env=dict(os.environ, LC_ALL="C"))
        except OSError as e:
            log.warning("Couldn't start nmcli monitor: %s", e)
            proc = None
        if proc is not None:
            _nm_monitor_proc = proc
            try:
                for line in proc.stdout:
                    if _shutdown_event.is_set():
                        break
                    _nm_event_log(line)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                _nm_monitor_proc = None
        if _shutdown_event.is_set():
            return
        delay = 5 if time.monotonic() - started > 300 else min(delay * 2, 300)
        log.warning("nmcli monitor stopped -- restarting it in %d s", delay)
        if _shutdown_event.wait(delay):
            return

_NM_CONF_BODY = """# Written by wifimon ("Detect login pages" setting). wifimon owns this
# file: turning the setting off in wifimon removes it.
[connectivity]
enabled=true
uri=http://nmcheck.gnome.org/check_network_status.txt
interval=300
"""

def _apply_login_page_detection(enabled: bool) -> Optional[str]:
    try:
        current = _read_text(NM_CONF_FILE)
        if enabled:
            if current == _NM_CONF_BODY:
                return None
            conf_dir = os.path.dirname(NM_CONF_FILE)
            if not os.path.isdir(conf_dir):
                return f"Login-page detection needs NetworkManager ({conf_dir} not found)."
            tmp = NM_CONF_FILE + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
            with os.fdopen(fd, "w") as f:
                f.write(_NM_CONF_BODY)
            os.replace(tmp, NM_CONF_FILE)
        else:
            if current is None:
                return None
            os.remove(NM_CONF_FILE)
    except OSError as e:
        log.warning("Couldn't update %s: %s", NM_CONF_FILE, e)
        return f"Couldn't update NetworkManager's settings: {e}"
    ok, msg = _nmcli_ok(["general", "reload", "conf"])
    log.info("Login-page detection turned %s", "on" if enabled else "off")
    if not ok:
        log.warning("nmcli general reload conf failed: %s", msg)
        return "NetworkManager will pick this up after its next restart."
    return None

_POWERSAVE_WORDS = {"default": 0, "ignore": 1, "disable": 2, "enable": 3}

def _powersave_code(value: str) -> Optional[int]:
    value = (value or "").strip().lower()
    m = re.match(r"(\d+)", value)
    if m:
        return int(m.group(1))
    for word, code in _POWERSAVE_WORDS.items():
        if word in value:
            return code
    return None

def _autojoin_off_ssids() -> set:
    if not _nm_on():
        return set()
    seen: Dict[str, bool] = {}
    for p in _nm_wifi_profiles():
        ssid = str(p["ssid"])
        seen[ssid] = seen.get(ssid, False) or bool(p.get("autoconnect", True))
    return {ssid for ssid, any_on in seen.items() if not any_on}

def _iw_power_save_off() -> bool:
    iw = shutil.which("iw")
    if not iw:
        return False
    try:
        r = subprocess.run([iw, "dev", INTERFACE, "set", "power_save", "off"],
                           capture_output=True, text=True, timeout=10)
    except (subprocess.SubprocessError, OSError):
        return False
    return r.returncode == 0

_NM_PS_CONF_BODY = """# Written by wifimon ("Keep WiFi power save off" setting). wifimon owns
# this file: turning the setting off in wifimon removes it.
[connection-wifimon-powersave]
wifi.powersave=2
"""
_ps_check = threading.Event()
_ps_warned_at = -1e9

def _apply_keep_powersave_off(enabled: bool) -> Optional[str]:
    note = None
    try:
        current = _read_text(NM_PS_CONF_FILE)
        changed = False
        if enabled and current != _NM_PS_CONF_BODY:
            conf_dir = os.path.dirname(NM_PS_CONF_FILE)
            if not os.path.isdir(conf_dir):
                note = f"Power save setting: NetworkManager not found ({conf_dir}); only the live WiFi is kept off."
            else:
                tmp = NM_PS_CONF_FILE + ".tmp"
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
                with os.fdopen(fd, "w") as f:
                    f.write(_NM_PS_CONF_BODY)
                os.replace(tmp, NM_PS_CONF_FILE)
                changed = True
        elif not enabled and current is not None:
            os.remove(NM_PS_CONF_FILE)
            changed = True
    except OSError as e:
        log.warning("Couldn't update %s: %s", NM_PS_CONF_FILE, e)
        return f"Couldn't update NetworkManager's settings: {e}"
    if changed:
        ok, msg = _nmcli_ok(["general", "reload", "conf"])
        log.info("Keep power save off turned %s", "on" if enabled else "off")
        if not ok:
            log.warning("nmcli general reload conf failed: %s", msg)
            note = "NetworkManager will pick up the power save default after its next restart."
    if enabled and _nm_on():
        fixed = 0
        for p in _nm_wifi_profiles():
            if p.get("powersave") in (1, 3):
                ok, msg = _nm_modify_auto(str(p["uuid"]), {"802-11-wireless.powersave": "2"})
                if ok:
                    fixed += 1
                else:
                    log.warning("Couldn't turn power save off for %s: %s", p.get("ssid"), msg)
        if fixed:
            log.info("Power save turned off in %d saved network(s)", fixed)
    if enabled:
        _ps_check.set()
    return note

_HW_WD_TAG = "# Written by wifimon"
_HW_WD_SPAN_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(us|ms|s|min|h)\b")
_HW_WD_UNIT = {"us": 1e-6, "ms": 1e-3, "s": 1.0, "min": 60.0, "h": 3600.0}
_hw_wd_lock = threading.Lock()
_hw_wd_cache: Dict[str, object] = {"at": None, "data": None}

def _hw_wd_body() -> str:
    return (f"{_HW_WD_TAG}: reboot the Pi if it freezes (Change settings on wifimon's page)\n"
            "[Manager]\n"
            f"RuntimeWatchdogSec={HW_WATCHDOG_SECS}s\n"
            "RebootWatchdogSec=2min\n")

def _hw_wd_device() -> Optional[str]:
    for dev in ("/dev/watchdog0", "/dev/watchdog"):
        if os.path.exists(dev):
            return dev
    return None

def _hw_wd_conflict() -> Optional[str]:
    if not shutil.which("systemctl"):
        return None
    try:
        r = subprocess.run(["systemctl", "is-active", "watchdog.service"],
                           capture_output=True, text=True, timeout=10)
    except (subprocess.SubprocessError, OSError):
        return None
    return "watchdog.service" if r.stdout.strip() == "active" else None

def _hw_wd_parse_span(text: str) -> Optional[float]:
    text = (text or "").strip()
    if text in ("", "0", "infinity", "off"):
        return 0.0
    parts = _HW_WD_SPAN_RE.findall(text)
    if not parts:
        return None
    return sum(float(n) * _HW_WD_UNIT[u] for n, u in parts)

def _hw_wd_runtime() -> Optional[float]:
    if not shutil.which("systemctl"):
        return None
    try:
        r = subprocess.run(["systemctl", "show", "-p", "RuntimeWatchdogUSec", "--value"],
                           capture_output=True, text=True, timeout=10)
    except (subprocess.SubprocessError, OSError):
        return None
    if r.returncode != 0:
        return None
    return _hw_wd_parse_span(r.stdout)

def _hw_wd_ours() -> bool:
    return (_read_text(HW_WD_CONF_FILE) or "").startswith(_HW_WD_TAG)

def _hw_wd_reexec() -> Optional[str]:
    try:
        r = subprocess.run(["systemctl", "daemon-reexec"], capture_output=True, text=True, timeout=60)
    except (subprocess.SubprocessError, OSError) as e:
        return f"systemd will pick this up after the next reboot ({_log_safe(e)})."
    if r.returncode != 0:
        return "systemd will pick this up after the next reboot (" + _log_safe((r.stderr or r.stdout).strip()[:200]) + ")."
    return None

def _hw_wd_status(max_age: float = 60.0) -> Dict[str, object]:
    with _hw_wd_lock:
        at = _hw_wd_cache["at"]
        if at is not None and time.monotonic() - float(at) < max_age and _hw_wd_cache["data"]:
            return dict(_hw_wd_cache["data"])
    data = {"on": bool(HW_WATCHDOG_ON), "secs": HW_WATCHDOG_SECS, "device": _hw_wd_device(),
            "conflict": _hw_wd_conflict(), "runtime_secs": _hw_wd_runtime(), "file": _hw_wd_ours()}
    with _hw_wd_lock:
        _hw_wd_cache["at"], _hw_wd_cache["data"] = time.monotonic(), data
    return dict(data)

def _apply_hw_watchdog(enabled: bool, verbose: bool = False) -> Optional[str]:
    def say(msg: str) -> None:
        if verbose:
            print(msg)
    note: Optional[str] = None
    changed = False
    try:
        if enabled:
            dev = _hw_wd_device()
            conflict = _hw_wd_conflict()
            if dev is None:
                note = "This Pi has no hardware watchdog (/dev/watchdog), so there is nothing to turn on."
                say("  [i] No hardware watchdog found (/dev/watchdog); skipped")
            elif conflict:
                note = f"{conflict} already runs the hardware watchdog, so wifimon leaves it alone."
                say(f"  [i] {conflict} runs the hardware watchdog; wifimon leaves it alone")
            elif _read_text(HW_WD_CONF_FILE) != _hw_wd_body():
                os.makedirs(os.path.dirname(HW_WD_CONF_FILE), exist_ok=True)
                tmp = HW_WD_CONF_FILE + ".tmp"
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
                with os.fdopen(fd, "w") as f:
                    f.write(_hw_wd_body())
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, HW_WD_CONF_FILE)
                changed = True
                log.info("Hardware watchdog on: the Pi reboots if it freezes for %d s", HW_WATCHDOG_SECS)
                say(f"  [+] Hardware watchdog on ({HW_WD_CONF_FILE}, {HW_WATCHDOG_SECS} s)")
        elif _hw_wd_ours():
            os.remove(HW_WD_CONF_FILE)
            changed = True
            log.info("Hardware watchdog off (removed %s)", HW_WD_CONF_FILE)
            say(f"  [-] Hardware watchdog off (removed {HW_WD_CONF_FILE})")
    except OSError as e:
        log.warning("Couldn't update %s: %s", HW_WD_CONF_FILE, e)
        note = f"Couldn't change the hardware watchdog setting: {e}"
    if changed:
        problem = _hw_wd_reexec()
        if problem:
            log.warning("Hardware watchdog: %s", problem)
            note = "Hardware watchdog: " + problem
    with _hw_wd_lock:
        _hw_wd_cache["at"] = None
    return note

def _keep_powersave_check() -> None:
    global _ps_warned_at
    if not KEEP_POWERSAVE_OFF or _hotspot_active():
        return
    if _power_save() is not True:
        return
    if _iw_power_save_off() and _power_save() is not True:
        log.info("Power save had come back on — turned it off again")
        _slow_refresh.set()
        return
    now = time.monotonic()
    if now - _ps_warned_at >= 600:
        _ps_warned_at = now
        log.warning("Power save is on and couldn't be turned off (iw failed)")

def _no_internet_reason() -> str:
    if DETECT_LOGIN_PAGES and _nm_on():
        state = _run_text(["nmcli", "networking", "connectivity", "check"], timeout=20).strip()
        if state == "portal":
            return "it wants a login page, which the node can't fill in by itself"
        if state in ("limited", "none"):
            return f"joined, but no internet ({state})"
    return "joined, but the connection check didn't pass in time"

_OPTION_KEYS = ("ipv4.method", "ipv4.addresses", "ipv4.gateway", "ipv4.dns",
                "ipv4.ignore-auto-dns", "802-11-wireless.cloned-mac-address",
                "802-11-wireless.band", "802-11-wireless.mode")
WM_CONNECT_WAIT = 30
_OPTIONS_UNDO_SECS = 120
_has_5ghz_cache: Dict[str, Optional[bool]] = {}

def _has_5ghz() -> Optional[bool]:
    if INTERFACE in _has_5ghz_cache:
        return _has_5ghz_cache[INTERFACE]
    m = re.search(r"wiphy (\d+)", _run_text(["iw", "dev", INTERFACE, "info"]))
    result: Optional[bool] = None
    if m:
        info = _run_text(["iw", "phy", f"phy{m.group(1)}", "info"], timeout=10)
        if info:
            result = any(re.search(r"\b5\d{3}(\.\d+)? MHz", line) and "disabled" not in line
                         for line in info.splitlines())
    _has_5ghz_cache[INTERFACE] = result
    return result

_BAND_COPIES = {"a": "WifiMon 5 GHz", "bg": "WifiMon 2.4 GHz"}
_BAND_LEVELS = (-65, -70, -75)
_band_cfg: Dict[str, object] = {"on": False, "at": -70, "net": "", "back": ""}
_band: Dict[str, object] = {"state": "idle", "note": "", "heard": None, "hits": 0, "due": 0.0, "retry": 0.0,
                            "fails": 0, "weak": 0, "lost": 0, "since": 0.0}
_band_traffic: Dict[str, object] = {"at": None, "packets": None, "busy_at": 0.0}
_band_ask = threading.Event()
_band_wake = threading.Event()
_aim_at: Dict[str, float] = {"read": -1e9, "scan": -1e9}

def _pct_to_dbm(pct: int) -> int:
    return int(round(-40 - (100 - max(0, min(100, pct))) * 0.6))

def _air_list() -> List[Dict[str, object]]:
    lines = _nm_scan_lines() if _nm_on() else _wpa_scan_lines(None) if _wifi_backend() == "wpa_cli" else []
    exact: Dict[str, float] = {}
    mac = ""
    for line in _run_text(["iw", "dev", INTERFACE, "scan", "dump"], timeout=8).splitlines():
        m = re.match(r"BSS ([0-9a-fA-F:]{17})", line)
        if m:
            mac = m.group(1).lower()
        elif mac and line.strip().startswith("signal:"):
            level = _first_num(line.partition(":")[2])
            if level is not None and level < 0:
                exact[mac] = level
            mac = ""
    out: List[Dict[str, object]] = []
    for f in lines:
        band, channel = _freq_band_channel(_first_int(f[4]))
        bssid = f[2].strip().lower()
        if band and (not exact or bssid in exact):
            out.append({"ssid": f[1], "bssid": bssid, "band": band, "channel": channel,
                        "signal": int(round(exact[bssid])) if bssid in exact else _pct_to_dbm(_first_int(f[5]) or 0)})
    return sorted(out, key=lambda a: -int(a["signal"]))

def _link_now() -> Dict[str, object]:
    iw = _parse_iw_link(_run_text(["iw", "dev", INTERFACE, "link"]))
    proc = _parse_proc_wireless(_read_text("/proc/net/wireless") or "", INTERFACE)
    linked = iw.get("linked")
    if linked is None:
        linked = _has_carrier()
    band, channel = _freq_band_channel(iw.get("freq_mhz"))
    signal_dbm = iw.get("signal_dbm")
    if signal_dbm is None:
        signal_dbm = proc.get("proc_signal_dbm")
    return {"linked": bool(linked), "ssid": iw.get("ssid_iw"), "band": band if linked else None,
            "channel": channel if linked else None,
            "signal": int(round(float(signal_dbm))) if linked and signal_dbm is not None else None,
            "rx": iw.get("rx_bitrate"), "tx": iw.get("tx_bitrate"),
            "speed": max(float(iw.get("rx_bitrate") or 0), float(iw.get("tx_bitrate") or 0))}

def _aim_public() -> Dict[str, object]:
    _aim_at["read"] = time.monotonic()
    link = _link_now()
    if link["linked"]:
        if link["signal"] is None:
            return {"ok": False, "message": "The WiFi driver doesn't report a signal."}
        return dict(link, ok=True, joined=True, ssid=link["ssid"] or _current_ssid())
    if _wifi_backend() is None:
        return {"ok": False, "message": "Not connected. Aiming without a connection needs NetworkManager or wpa_supplicant."}
    if time.monotonic() - _aim_at["scan"] > 4 and _action_lock.acquire(blocking=False):
        try:
            _aim_at["scan"] = time.monotonic()
            if _nm_on():
                _nmcli_ok(["device", "wifi", "rescan", "ifname", INTERFACE], timeout=10)
            else:
                _wpa_cli_ok(["scan"])
        finally:
            _action_lock.release()
    saved = {str(n["ssid"]) for n in _conf_networks()}
    if _nm_on():
        saved |= {str(p["ssid"]) for p in _nm_wifi_profiles()}
    with _state_lock:
        last = _wd["last_good_ssid"]
    heard = [a for a in _air_list() if a["ssid"] in saved]
    best = next((a for a in heard if a["ssid"] == last), None) or (heard[0] if heard else None)
    if best is None:
        return {"ok": False, "message": "Not connected, and no saved network is heard in this direction."}
    return {"ok": True, "joined": False, "ssid": best["ssid"], "signal": best["signal"], "band": best["band"],
            "channel": best["channel"], "rx": None, "tx": None}

def _band_note(text: str, say: bool = False) -> None:
    _band["note"] = text
    if say:
        log.info("5 GHz: %s", text)

def _band_save(**changes: object) -> None:
    _band_cfg.update(changes)
    try:
        _save_state({"band5": dict(_band_cfg)})
    except OSError as e:
        log.warning("Couldn't save the 5 GHz settings: %s", e)

def _band_load() -> None:
    try:
        data = json.loads(_section_text("settings", STATE_FILE) or "{}")
    except ValueError:
        return
    saved = data.get("band5") if isinstance(data, dict) else None
    if not isinstance(saved, dict):
        return
    if isinstance(saved.get("on"), bool):
        _band_cfg["on"] = saved["on"]
    if saved.get("at") in _BAND_LEVELS:
        _band_cfg["at"] = saved["at"]
    for key in ("net", "back"):
        if isinstance(saved.get(key), str) and len(saved[key]) <= 64:
            _band_cfg[key] = saved[key]

def _band_public() -> Dict[str, object]:
    why = ""
    if not _nm_on():
        why = "Moving between 2.4 and 5 GHz needs NetworkManager (nmcli), which isn't running on this node."
    elif _has_5ghz_cache.get(INTERFACE) is False:
        why = (f"{INTERFACE} can't use 5 GHz. The Pi Zero 2 W's own WiFi is 2.4 GHz only; a dual-band USB adapter "
               "can be picked on the Devices tab.")
    left = float(_band["retry"]) - time.monotonic()
    return {"available": not why, "why": why, "on": _band_cfg["on"], "at": _band_cfg["at"], "net": _band_cfg["net"],
            "levels": list(_BAND_LEVELS), "state": _band["state"], "note": _band["note"], "heard": _band["heard"],
            "busy": _band_ask.is_set() or _band["state"] in ("try", "back"), "retry_in": round(left) if left > 0 else None}

def _band_copies() -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    for line in _run_text(["nmcli", "-t", "-f", "UUID,NAME,TYPE,ACTIVE", "connection", "show"]).splitlines():
        f = _nmcli_split(line)
        if len(f) >= 4 and f[2] == "802-11-wireless" and f[1] in _BAND_COPIES.values():
            out.append((f[0], f[3]))
    return out

def _band_tidy() -> None:
    for con_uuid, active in _band_copies():
        if active != "yes":
            _nmcli_ok(["connection", "delete", "uuid", con_uuid])

def _band_copy(ssid: str, band: str) -> Tuple[Optional[str], str]:
    profiles = _profiles_for(ssid)
    if not profiles:
        return None, f"{ssid} has no NetworkManager profile"
    before = {u for u, _active in _band_copies()}
    ok, msg = _nmcli_ok(["connection", "clone", "--temporary", "uuid", str(profiles[0]["uuid"]), _BAND_COPIES[band]])
    fresh = next((u for u, _active in _band_copies() if u not in before), None)
    if not ok or fresh is None:
        return None, msg or "NetworkManager couldn't copy the profile"
    args = ["connection", "modify", "--temporary", "uuid", fresh, "connection.autoconnect", "no",
            "802-11-wireless.band", band, "802-11-wireless.bssid", ""]
    mac = _read_sys("address") or ""
    if ssid == _current_ssid() and re.match(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$", mac):
        args += ["802-11-wireless.cloned-mac-address", mac]
    ok, msg = _nmcli_ok(args)
    if not ok:
        _nmcli_ok(["connection", "delete", "uuid", fresh])
        return None, msg
    return fresh, ""

def _band_up(con_uuid: str) -> Tuple[bool, str]:
    return _nmcli_ok(["--wait", str(BAND_JOIN_SECS), "connection", "up", "uuid", con_uuid, "ifname", INTERFACE],
                     timeout=BAND_JOIN_SECS + 10)

def _band_answers() -> bool:
    if _ping_once(PING_TARGET)[0]:
        return True
    gateway = _get_gateway()
    return bool(gateway) and _ping_once(str(gateway))[0]

def _band_burst() -> Tuple[bool, float]:
    host = _get_gateway()
    if host:
        _run_text(["ping", "-q", "-c", str(BAND_BURST), "-i", "0.2", "-s", "1400", "-W", str(PING_TIMEOUT),
                   "-I", INTERFACE, str(host)], timeout=PING_TIMEOUT + 5)
    link = _link_now()
    return link["band"] == "5 GHz" and _band_answers(), float(link["speed"])

def _band_quiet(now: float) -> bool:
    rx, tx = _to_int(_read_sys("statistics/rx_packets")), _to_int(_read_sys("statistics/tx_packets"))
    packets = (None if rx is None else rx - (_to_int(_read_sys("statistics/multicast")) or 0), tx)
    at, old = _band_traffic["at"], _band_traffic["packets"]
    _band_traffic.update(at=now, packets=packets)
    if None in packets or at is None or old is None or now <= float(at):
        _band_traffic["busy_at"] = now
        return False
    pace = max((packets[i] - old[i]) / (now - float(at)) for i in (0, 1))
    if pace >= BAND_QUIET_PPS or pace < 0:
        _band_traffic["busy_at"] = now
    return now - float(_band_traffic["busy_at"]) >= BAND_QUIET_SECS

def _band_free() -> bool:
    with _change_lock:
        waiting = _pending is not None or (_job is not None and _job["state"] == "running")
    aiming = time.monotonic() - _aim_at["read"] < 2 * BAND_TICK_SECS
    return not (waiting or aiming or _reconnecting or _hotspot_active() or _grace_remaining() > 0)

def _band_listen(ssid: str, count: bool) -> Optional[Dict[str, object]]:
    _nmcli_ok(["device", "wifi", "rescan", "ifname", INTERFACE], timeout=15)
    _shutdown_event.wait(6)
    five = [a for a in _air_list() if a["band"] == "5 GHz"]
    best = next((a for a in five if a["ssid"] == ssid), None)
    _band["heard"] = best["signal"] if best else None
    if best is None:
        _band["hits"] = 0
        _band_note(f'"{ssid}" is not heard on 5 GHz. ' + (
            f"{len(five)} other 5 GHz signal(s) are, so the adapter and antenna do receive it." if five else
            "No 5 GHz signal is heard at all: the antenna or the adapter may be for 2.4 GHz only."))
        return None
    heard = f'"{ssid}" is heard on 5 GHz at {best["signal"]} dBm'
    if int(best["signal"]) < int(_band_cfg["at"]):
        _band["hits"] = 0
        _band_note(f'{heard}. It moves at {_band_cfg["at"]} or better.')
    elif not count:
        _band_note(f"{heard}: strong enough.")
    else:
        _band["hits"] = int(_band["hits"]) + 1
        _band_note(f'{heard}: strong enough, {min(BAND_GOOD_CHECKS, int(_band["hits"]))} of {BAND_GOOD_CHECKS} checks.')
    return best

def _band_return(why: str) -> None:
    now = time.monotonic()
    long_stay = _band["state"] == "on" and now - float(_band["since"]) >= BAND_RETRY_SECS
    _band["fails"] = 1 if long_stay else int(_band["fails"]) + 1
    wait = min(BAND_RETRY_MAX_SECS, BAND_RETRY_SECS * 2 ** (int(_band["fails"]) - 1))
    back = str(_band_cfg["back"])
    _band.update(state="back", hits=0, weak=0, lost=0, retry=now + wait)
    _band_note(f'Going back to "{back}" on 2.4 GHz: {why}.', True)
    _grace_start("going back to 2.4 GHz")
    con_uuid, msg = _band_copy(back, "bg")
    ok = False
    if con_uuid:
        ok, msg = _band_up(con_uuid)
    if not ok:
        log.warning("5 GHz: 2.4 GHz only didn't work (%s), using the saved profile as it is", msg)
        profiles = _profiles_for(back)
        if profiles:
            ok, msg = _band_up(str(profiles[0]["uuid"]))
    _band["state"] = "idle"
    after = f"Not trying 5 GHz again for {wait // 60} minutes."
    if ok and _link_now()["band"] == "5 GHz":
        _band_note(f'Still on "{back}" at 5 GHz: {why}, but 2.4 GHz did not join. Leaving it alone for {wait // 60} minutes.', True)
    elif ok:
        _band_note(f'Back on "{back}": {why}. {after}', True)
    else:
        _band_note(f'Could not go back to "{back}" ({msg}). The WiFi watchdog takes it from here. {after}', True)
    _band_tidy()

def _band_test(before: float) -> str:
    lost, speed = 0, 0.0
    for _i in range(BAND_TEST_CHECKS):
        if _shutdown_event.wait(BAND_TICK_SECS - 2):
            return ""
        answers, now_speed = _band_burst()
        speed = max(speed, now_speed)
        if not answers:
            lost += 1
            if lost >= BAND_LOST_LIMIT:
                return "checks were lost on 5 GHz"
    if speed and speed < before:
        return f"5 GHz was slower, {speed:g} Mbit/s against {before:g}"
    _band_note(f"On 5 GHz since {time.strftime('%H:%M')}" + (
        f": {speed:g} Mbit/s, it was {before:g} on 2.4 GHz." if speed and before else "."), True)
    return ""

def _band_move(target: str, back: str, best: Dict[str, object], link: Dict[str, object]) -> None:
    _band.update(state="try", hits=0, weak=0, lost=0, since=time.monotonic())
    _band_save(back=back)
    _band_note(f'Moving to "{target}" on 5 GHz ({best["signal"]} dBm; 2.4 GHz was {link["signal"]} dBm).', True)
    before = max(_band_burst()[1] for _i in range(3))
    _grace_start("moving to 5 GHz")
    con_uuid, msg = _band_copy(target, "a")
    if con_uuid is None:
        _band.update(state="idle", retry=time.monotonic() + BAND_RETRY_SECS)
        _band_note(f"Couldn't move to 5 GHz: {msg}. The link stays on 2.4 GHz.", True)
        return
    ok, msg = _band_up(con_uuid)
    why = _band_test(before) if ok else "it did not join" + (f" ({msg})" if msg else "")
    if why:
        _band_return(why)
    else:
        _band.update(state="on", since=time.monotonic())
        _band_tidy()

def _band_locked(work) -> None:
    if not _action_lock.acquire(blocking=False):
        return
    if not _band_free():
        _action_lock.release()
        return
    try:
        work()
    except Exception:
        log.exception("Changing the WiFi band failed")
        _band.update(state="idle", hits=0, retry=time.monotonic() + BAND_RETRY_SECS)
        _band_note("The change hit an unexpected error. The log on the System & log tab says more.")
    finally:
        if _grace_remaining() > 0:
            _grace_clear()
        _action_lock.release()
        _slow_refresh.set()

def _band_watch(link: Dict[str, object]) -> None:
    if not _band_cfg["on"]:
        _band.update(state="idle", weak=0, lost=0)
        _band_note("Off. The link stays on 5 GHz until it reconnects." if link["band"] == "5 GHz" else "")
        return
    if not _band_free():
        _band.update(weak=0, lost=0)
        return
    if link["linked"] and link["band"] in ("2.4 GHz", "6 GHz"):
        _band.update(state="idle", hits=0, weak=0, lost=0, retry=time.monotonic() + BAND_RETRY_SECS)
        _band_note(f"NetworkManager went back to {link['band']} by itself.", True)
        _band_tidy()
        return
    with _state_lock:
        answers = _wd["connected"] is not False
    _band["lost"] = 0 if link["linked"] and answers else int(_band["lost"]) + 1
    faded = link["signal"] is not None and int(link["signal"]) < int(_band_cfg["at"]) - BAND_FADE_DB
    _band["weak"] = int(_band["weak"]) + 1 if faded else 0
    if int(_band["lost"]) >= BAND_LOST_LIMIT:
        _band_locked(lambda: _band_return("the connection was lost"))
    elif int(_band["weak"]) >= BAND_WEAK_TICKS:
        _band_locked(lambda: _band_return(f"the signal faded to {link['signal']} dBm"))

def _band_adopt(ssid: str) -> None:
    saved = {str(p["ssid"]) for p in _nm_wifi_profiles() if p.get("802-11-wireless.band") != "a"}
    back = str(_band_cfg["back"])
    if back not in saved or not any(active == "yes" for _u, active in _band_copies()):
        low = [a for a in _air_list() if a["band"] == "2.4 GHz" and a["ssid"] in saved]
        back = str((next((a for a in low if a["ssid"] == ssid), None) or (low[0] if low else {"ssid": ""}))["ssid"])
    if not back:
        _band["due"] = time.monotonic() + BAND_LISTEN_SECS
        _band_note("On 5 GHz already. No saved network is heard on 2.4 GHz to go back to.")
        return
    _band.update(state="on", hits=0, weak=0, lost=0, since=time.monotonic())
    if back != _band_cfg["back"]:
        _band_save(back=back)
    _band_note(f'On 5 GHz already. It goes back to "{back}" on 2.4 GHz if this fades.', True)

def _band_hunt(target: str, ssid: str, ask: bool, link: Dict[str, object]) -> None:
    profiles = _profiles_for(target)
    if not profiles or profiles[0].get("802-11-wireless.band") == "bg":
        _band["hits"] = 0
        _band_note(f'"{target}" is set to 2.4 GHz only in its Options.' if profiles else
                   f'"{target}" has no NetworkManager profile, so WifiMon can\'t move it.')
        return
    best = _band_listen(target, count=not ask)
    if best is None or ask or not _band_cfg["on"] or int(_band["hits"]) < BAND_GOOD_CHECKS:
        return
    left = float(_band["retry"]) - time.monotonic()
    if left > 0:
        _band_note(f'"{target}" is strong enough on 5 GHz ({best["signal"]} dBm). '
                   f"The next try is in {int(left) // 60 + 1} minutes.")
    elif not _band_quiet(time.monotonic()):
        _band_note(f'"{target}" is strong enough on 5 GHz. Waiting for a quiet moment to move.')
    else:
        _band_move(target, ssid, best, link)

def _band_tick() -> None:
    now = time.monotonic()
    ask = _band_ask.is_set()
    if _band["state"] != "on" and not _band_cfg["on"] and not ask:
        return
    if not _nm_on() or _has_5ghz() is False:
        _band_ask.clear()
        return
    quiet = _band_quiet(now)
    link = _link_now()
    if _band["state"] == "on":
        _band_ask.clear()
        _band_watch(link)
        return
    if not _band_free():
        _band_ask.clear()
        return
    with _state_lock:
        answers = _wd["connected"] is not False
    ssid = str(_current_ssid() or "") if link["linked"] else ""
    if not ssid or not answers or link["band"] != "2.4 GHz":
        _band["hits"] = 0
        _band_ask.clear()
        if not ssid or not answers:
            if ask:
                _band_note("Connect on 2.4 GHz first.")
        elif link["band"] is None:
            _band_note("Can't tell which band the link is on. This needs iw (System tools card).")
        elif not _band_cfg["on"] or link["band"] != "5 GHz":
            _band_note(f"The link is on {link['band']} already.")
        elif now >= max(float(_band["due"]), float(_band["retry"])):
            _band_adopt(ssid)
        elif ask:
            _band_note("The link is on 5 GHz already.")
        return
    if not ask and now < float(_band["due"]):
        return
    if not ask and not quiet:
        if int(_band["hits"]) >= BAND_GOOD_CHECKS:
            _band_note(f'"{_band_cfg["net"] or ssid}" is strong enough on 5 GHz. Waiting for a quiet moment to move.')
        return
    _band_locked(lambda: _band_hunt(str(_band_cfg["net"]) or ssid, ssid, ask, link))
    _band_ask.clear()
    _band["due"] = time.monotonic() + (BAND_GOOD_SECS if int(_band["hits"]) else BAND_LISTEN_SECS)

def _band_loop() -> None:
    try:
        if _nm_on():
            _band_tidy()
    except Exception:
        log.exception("Couldn't tidy the temporary band profiles")
    while not _shutdown_event.is_set():
        _band_wake.wait(BAND_TICK_SECS)
        _band_wake.clear()
        if _shutdown_event.is_set():
            return
        try:
            _band_tick()
        except Exception:
            log.exception("5 GHz pass failed -- continuing with the next pass")

def _split_list(value: str) -> List[str]:
    return [v for v in re.split(r"[,\s]+", value or "") if v]

def _options_public(prof: Dict[str, object]) -> Dict[str, object]:
    method = str(prof.get("ipv4.method") or "auto")
    ignore = str(prof.get("ipv4.ignore-auto-dns") or "no").lower() == "yes"
    dns = _split_list(str(prof.get("ipv4.dns") or ""))
    addrs = _split_list(str(prof.get("ipv4.addresses") or ""))
    if method == "manual":
        mode = "fixed"
    elif ignore and dns:
        mode = "auto_dns"
    else:
        mode = "auto"
    band = str(prof.get("802-11-wireless.band") or "")
    return {
        "ip_mode": mode,
        "address": addrs[0] if addrs else "",
        "gateway": str(prof.get("ipv4.gateway") or ""),
        "dns": dns,
        "real_mac": str(prof.get("802-11-wireless.cloned-mac-address") or "") == "permanent",
        "band": band if band in ("a", "bg") else "any",
    }

def _options_props(body: Dict[str, object]) -> Tuple[Optional[Dict[str, str]], str]:
    import ipaddress
    mode = body.get("ip_mode")
    if mode not in ("auto", "fixed", "auto_dns"):
        return None, "Pick how the address is set."
    dns_raw = body.get("dns") or []
    if isinstance(dns_raw, str):
        dns_raw = _split_list(dns_raw)
    if not isinstance(dns_raw, list) or len(dns_raw) > 3:
        return None, "Give up to three DNS servers."
    dns = []
    for d in dns_raw:
        try:
            dns.append(str(ipaddress.IPv4Address(str(d).strip())))
        except ValueError:
            return None, f"{d} isn't an IPv4 address."
    props: Dict[str, str] = {}
    if mode == "fixed":
        try:
            iface = ipaddress.IPv4Interface(str(body.get("address") or "").strip())
        except ValueError:
            return None, "Address must look like 192.168.1.50/24."
        if not 8 <= iface.network.prefixlen <= 30:
            return None, "The prefix (after the /) must be 8 to 30."
        if iface.ip in (iface.network.network_address, iface.network.broadcast_address):
            return None, "That address is the network's own or broadcast address."
        try:
            gw = ipaddress.IPv4Address(str(body.get("gateway") or "").strip())
        except ValueError:
            return None, "Gateway must look like 192.168.1.1."
        if gw not in iface.network or gw == iface.ip:
            return None, f"The gateway must be another address inside {iface.network}."
        if not dns:
            dns = [str(gw)]
        props.update({"ipv4.method": "manual", "ipv4.addresses": str(iface),
                      "ipv4.gateway": str(gw), "ipv4.dns": ",".join(dns), "ipv4.ignore-auto-dns": "no"})
    elif mode == "auto_dns":
        if not dns:
            return None, "Give at least one DNS server."
        props.update({"ipv4.method": "auto", "ipv4.addresses": "", "ipv4.gateway": "",
                      "ipv4.dns": ",".join(dns), "ipv4.ignore-auto-dns": "yes"})
    else:
        props.update({"ipv4.method": "auto", "ipv4.addresses": "", "ipv4.gateway": "",
                      "ipv4.dns": "", "ipv4.ignore-auto-dns": "no"})
    props["802-11-wireless.cloned-mac-address"] = "permanent" if body.get("real_mac") is True else ""
    band = body.get("band", "any")
    if band not in ("any", "bg", "a"):
        return None, "Pick a band."
    if band == "a" and _has_5ghz() is False:
        return None, "This WiFi device can't use 5 GHz."
    props["802-11-wireless.band"] = "" if band == "any" else str(band)
    return props, ""

def _norm_opt(key: str, value: object) -> str:
    v = str(value or "").strip()
    if key == "ipv4.dns":
        return ",".join(_split_list(v))
    if key == "ipv4.addresses":
        return ",".join(_split_list(v))
    if key == "ipv4.ignore-auto-dns":
        return "yes" if v.lower() == "yes" else "no"
    if key == "ipv4.method":
        return v or "auto"
    return "" if v == "--" else v

def _changed_options(prof: Dict[str, object], props: Dict[str, str]) -> Dict[str, str]:
    return {k: v for k, v in props.items() if _norm_opt(k, prof.get(k)) != _norm_opt(k, v)}

def _nm_active_uuid() -> Optional[str]:
    for line in _run_text(["nmcli", "-t", "-f", "UUID,DEVICE,NAME", "connection", "show", "--active"]).splitlines():
        f = _nmcli_split(line)
        if len(f) >= 3 and f[1] == INTERFACE:
            if f[2] in _BAND_COPIES.values():
                return next((str(p["uuid"]) for p in _profiles_for(str(_current_ssid() or ""))), None)
            return f[0]
    return None

def _copy_nm_options(old: Dict[str, object], new_uuid: str) -> List[str]:
    props = {k: _norm_opt(k, old.get(k)) for k in _OPTION_KEYS}
    props = {k: v for k, v in props.items()
             if v and not (k == "ipv4.method" and v == "auto") and not (k == "ipv4.ignore-auto-dns" and v == "no")}
    if not props:
        return []
    args = ["connection", "modify", "uuid", new_uuid]
    for k, v in props.items():
        args += [k, v]
    ok, msg = _nmcli_ok(args)
    return [] if ok else [f"couldn't carry the network options over: {msg}"]

_COUNTRY_LIST = """AD Andorra|AE United Arab Emirates|AF Afghanistan|AG Antigua and Barbuda|AI Anguilla|AL Albania|AM Armenia|AO Angola|AQ Antarctica|AR Argentina|AS American Samoa|AT Austria|AU Australia|AW Aruba|AX Åland Islands|AZ Azerbaijan|BA Bosnia and Herzegovina|BB Barbados|BD Bangladesh|BE Belgium|BF Burkina Faso|BG Bulgaria|BH Bahrain|BI Burundi|BJ Benin|BL Saint Barthélemy|BM Bermuda|BN Brunei|BO Bolivia|BQ Caribbean Netherlands|BR Brazil|BS Bahamas|BT Bhutan|BV Bouvet Island|BW Botswana|BY Belarus|BZ Belize|CA Canada|CC Cocos (Keeling) Islands|CD Congo (DRC)|CF Central African Republic|CG Congo (Republic)|CH Switzerland|CI Côte d'Ivoire|CK Cook Islands|CL Chile|CM Cameroon|CN China|CO Colombia|CR Costa Rica|CU Cuba|CV Cabo Verde|CW Curaçao|CX Christmas Island|CY Cyprus|CZ Czechia|DE Germany|DJ Djibouti|DK Denmark|DM Dominica|DO Dominican Republic|DZ Algeria|EC Ecuador|EE Estonia|EG Egypt|EH Western Sahara|ER Eritrea|ES Spain|ET Ethiopia|FI Finland|FJ Fiji|FK Falkland Islands|FM Micronesia|FO Faroe Islands|FR France|GA Gabon|GB United Kingdom|GD Grenada|GE Georgia|GF French Guiana|GG Guernsey|GH Ghana|GI Gibraltar|GL Greenland|GM Gambia|GN Guinea|GP Guadeloupe|GQ Equatorial Guinea|GR Greece|GS South Georgia and the South Sandwich Islands|GT Guatemala|GU Guam|GW Guinea-Bissau|GY Guyana|HK Hong Kong|HM Heard Island and McDonald Islands|HN Honduras|HR Croatia|HT Haiti|HU Hungary|ID Indonesia|IE Ireland|IL Israel|IM Isle of Man|IN India|IO British Indian Ocean Territory|IQ Iraq|IR Iran|IS Iceland|IT Italy|JE Jersey|JM Jamaica|JO Jordan|JP Japan|KE Kenya|KG Kyrgyzstan|KH Cambodia|KI Kiribati|KM Comoros|KN Saint Kitts and Nevis|KP North Korea|KR South Korea|KW Kuwait|KY Cayman Islands|KZ Kazakhstan|LA Laos|LB Lebanon|LC Saint Lucia|LI Liechtenstein|LK Sri Lanka|LR Liberia|LS Lesotho|LT Lithuania|LU Luxembourg|LV Latvia|LY Libya|MA Morocco|MC Monaco|MD Moldova|ME Montenegro|MF Saint Martin|MG Madagascar|MH Marshall Islands|MK North Macedonia|ML Mali|MM Myanmar|MN Mongolia|MO Macao|MP Northern Mariana Islands|MQ Martinique|MR Mauritania|MS Montserrat|MT Malta|MU Mauritius|MV Maldives|MW Malawi|MX Mexico|MY Malaysia|MZ Mozambique|NA Namibia|NC New Caledonia|NE Niger|NF Norfolk Island|NG Nigeria|NI Nicaragua|NL Netherlands|NO Norway|NP Nepal|NR Nauru|NU Niue|NZ New Zealand|OM Oman|PA Panama|PE Peru|PF French Polynesia|PG Papua New Guinea|PH Philippines|PK Pakistan|PL Poland|PM Saint Pierre and Miquelon|PN Pitcairn Islands|PR Puerto Rico|PS Palestine|PT Portugal|PW Palau|PY Paraguay|QA Qatar|RE Réunion|RO Romania|RS Serbia|RU Russia|RW Rwanda|SA Saudi Arabia|SB Solomon Islands|SC Seychelles|SD Sudan|SE Sweden|SG Singapore|SH Saint Helena|SI Slovenia|SJ Svalbard and Jan Mayen|SK Slovakia|SL Sierra Leone|SM San Marino|SN Senegal|SO Somalia|SR Suriname|SS South Sudan|ST São Tomé and Príncipe|SV El Salvador|SX Sint Maarten|SY Syria|SZ Eswatini|TC Turks and Caicos Islands|TD Chad|TF French Southern Territories|TG Togo|TH Thailand|TJ Tajikistan|TK Tokelau|TL Timor-Leste|TM Turkmenistan|TN Tunisia|TO Tonga|TR Türkiye|TT Trinidad and Tobago|TV Tuvalu|TW Taiwan|TZ Tanzania|UA Ukraine|UG Uganda|UM U.S. Minor Outlying Islands|US United States|UY Uruguay|UZ Uzbekistan|VA Vatican City|VC Saint Vincent and the Grenadines|VE Venezuela|VG British Virgin Islands|VI U.S. Virgin Islands|VN Vietnam|VU Vanuatu|WF Wallis and Futuna|WS Samoa|YE Yemen|YT Mayotte|ZA South Africa|ZM Zambia|ZW Zimbabwe"""
COUNTRIES: Dict[str, str] = {e[:2]: e[3:] for e in _COUNTRY_LIST.split("|")}

def _nmcli_free_run(cmd: List[str], timeout: float = 30) -> Tuple[bool, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"{cmd[0]} timed out"
    except OSError as e:
        return False, _log_safe(e)
    return r.returncode == 0, _log_safe(((r.stderr or r.stdout) or "").strip()[:300])

def _write_if_changed(path: str, body: str, mode: int = 0o644) -> None:
    if _read_text(path) == body:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    atomic_write(path, body, mode=mode)

def _country_apply(code: str) -> Tuple[bool, str, Optional[str]]:
    if shutil.which("raspi-config"):
        ok, msg = _nmcli_free_run(["raspi-config", "nonint", "do_wifi_country", code], timeout=60)
        if not ok:
            return False, msg or "raspi-config failed", _reg_country()
    else:
        ok, msg = _nmcli_free_run(["iw", "reg", "set", code])
        if not ok:
            return False, msg or "iw reg set failed", _reg_country()
        try:
            _write_if_changed(COUNTRY_MODPROBE, "# Written by wifimon (WiFi country code). Used at boot.\n"
                                                f"options cfg80211 ieee80211_regdom={code}\n")
        except OSError as e:
            return False, f"set for now, but couldn't save it for the next boot: {e}", _reg_country()
    _has_5ghz_cache.clear()
    if _wifi_backend() == "wpa_cli":
        for conf in WPA_CONFS:
            txt = _read_text(conf)
            if txt is None:
                continue
            if re.search(r"^country=", txt, re.M):
                new = re.sub(r"^country=.*$", f"country={code}", txt, count=1, flags=re.M)
            else:
                new = f"country={code}\n" + txt
            try:
                _write_if_changed(conf, new, 0o600)
            except OSError as e:
                log.warning("Couldn't update %s: %s", conf, e)
    time.sleep(1)
    return True, "", _reg_country()

HOTSPOT_FILE = os.path.join(SHUTDOWN_STATE_DIR, "hotspot.json")
COUNTRY_MODPROBE = "/etc/modprobe.d/wifimon-country.conf"
WPA_CONFS = ("/etc/wpa_supplicant/wpa_supplicant.conf", "/etc/wpa_supplicant/wpa_supplicant-wlan0.conf")
_hotspot: Dict[str, object] = {}
_hotspot_lock = threading.Lock()

def _hotspot_active() -> bool:
    with _hotspot_lock:
        return bool(_hotspot.get("active"))

def _hotspot_ready() -> Tuple[bool, str]:
    if not _nm_on():
        return False, "The hotspot needs NetworkManager (nmcli)."
    if not (shutil.which("dnsmasq") or os.path.exists("/usr/sbin/dnsmasq")):
        return False, "The hotspot needs dnsmasq to hand out addresses (install dnsmasq-base from the System tools card)."
    return True, ""

def _hotspot_public() -> Dict[str, object]:
    ok, why = _hotspot_ready()
    with _hotspot_lock:
        h = dict(_hotspot)
    out: Dict[str, object] = {"available": ok, "why": why, "active": bool(h.get("active")),
                              "default_name": f"{socket.gethostname()}-setup"[:32]}
    if h.get("active"):
        out.update(ssid=h.get("ssid"), previous=h.get("previous"), address=h.get("address"),
                   remaining=max(0.0, float(h["stop_at"]) - time.monotonic()),
                   minutes=h.get("minutes"))
    return out

def _hotspot_profiles() -> List[str]:
    uuids = []
    for line in _run_text(["nmcli", "-t", "-f", "UUID,NAME,TYPE", "connection", "show"]).splitlines():
        f = _nmcli_split(line)
        if len(f) >= 3 and f[2] == "802-11-wireless" and f[1] == "wifimon-hotspot":
            uuids.append(f[0])
    return uuids

def _hotspot_persist() -> None:
    try:
        with _hotspot_lock:
            h = dict(_hotspot)
        if not h.get("active"):
            os.remove(HOTSPOT_FILE)
            return
        os.makedirs(SHUTDOWN_STATE_DIR, exist_ok=True)
        atomic_write(HOTSPOT_FILE, json.dumps({k: h.get(k) for k in ("uuid", "ssid", "previous")}), mode=0o600)
    except FileNotFoundError:
        pass
    except OSError as e:
        log.warning("Couldn't update %s: %s", HOTSPOT_FILE, e)

def _hotspot_keyfile(ssid: str, password: str) -> Tuple[bool, str]:
    if not os.path.isdir(NM_CONN_DIR):
        return False, f"{NM_CONN_DIR} not found"
    for u in _hotspot_profiles():
        _nmcli_ok(["connection", "delete", "uuid", u])
    con_uuid = str(uuid.uuid4())
    path = os.path.join(NM_CONN_DIR, f"wifimon-hotspot-{con_uuid[:8]}.nmconnection")
    lines = ["[connection]", "id=wifimon-hotspot", f"uuid={con_uuid}", "type=wifi",
             "autoconnect=false", f"interface-name={INTERFACE}", "",
             "[wifi]", "mode=ap", "band=bg",
             "ssid=" + ";".join(str(b) for b in ssid.encode("utf-8")) + ";", "",
             "[wifi-security]", "key-mgmt=wpa-psk", "proto=rsn", "pairwise=ccmp", "group=ccmp",
             f"psk={_keyfile_escape(password)}", "",
             "[ipv4]", "method=shared", "", "[ipv6]", "method=ignore", ""]
    try:
        fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        os.replace(path + ".tmp", path)
    except OSError as e:
        return False, f"couldn't write the hotspot profile: {e}"
    ok, msg = _nmcli_ok(["connection", "load", path])
    if not ok:
        try:
            os.remove(path)
        except OSError:
            pass
        return False, msg or "NetworkManager couldn't load the hotspot profile"
    return True, con_uuid

def _hotspot_timer(token: str) -> None:
    while not _shutdown_event.wait(1.0):
        with _hotspot_lock:
            if not _hotspot.get("active") or _hotspot.get("token") != token:
                return
            due = time.monotonic() >= float(_hotspot["stop_at"])
        if due:
            if not _action_lock.acquire(timeout=5):
                continue
            log.info("Hotspot auto-stop time reached")
            try:
                _hotspot_stop(None, "auto-stop")
            except Exception:
                log.exception("Hotspot auto-stop failed")
            return

def _hotspot_stop(connect_to: Optional[str], why: str) -> str:
    with _hotspot_lock:
        h = dict(_hotspot)
        _hotspot.clear()
    _hotspot_persist()
    if h.get("uuid"):
        _nmcli_ok(["connection", "down", "uuid", str(h["uuid"])])
    log.info("Hotspot stopped (%s)", why)
    try:
        target = connect_to or h.get("previous")
        if target and (_profiles_for(str(target)) or any(n["ssid"] == target for n in _conf_networks())):
            _start_connect_job(str(target), kind="return")
            return f"Hotspot stopped. Connecting to {target}…"
    except Exception:
        log.exception("Couldn't start the reconnect after the hotspot")
    _action_lock.release()
    _grace_clear()
    return "Hotspot stopped. The watchdog will reconnect to a known network."

def _hotspot_recover() -> None:
    txt = _read_text(HOTSPOT_FILE)
    if not txt:
        return
    try:
        data = json.loads(txt)
    except ValueError:
        data = {}
    if data.get("uuid"):
        _nmcli_ok(["connection", "down", "uuid", str(data["uuid"])])
    try:
        os.remove(HOTSPOT_FILE)
    except OSError:
        pass
    log.warning("A hotspot was still on when wifimon stopped -- it has been taken down")

_PAM_SERVICE = "wifimon"
_PAM_PROMPT_ECHO_OFF = 1
_PAM_BUF_ERR = 5

def _load_lib(name: str, fallback: str) -> Optional[ctypes.CDLL]:
    path = ctypes.util.find_library(name) or fallback
    try:
        return ctypes.CDLL(path)
    except OSError:
        return None

def _pam_authenticate(user: str, password: str) -> Optional[bool]:
    libpam = _load_lib("pam", "libpam.so.0")
    libc = _load_lib("c", "libc.so.6")
    if libpam is None or libc is None:
        return None

    class PamHandle(ctypes.Structure):
        _fields_ = [("handle", ctypes.c_void_p)]

    class PamMessage(ctypes.Structure):
        _fields_ = [("msg_style", ctypes.c_int), ("msg", ctypes.c_char_p)]

    class PamResponse(ctypes.Structure):
        _fields_ = [("resp", ctypes.c_void_p), ("resp_retcode", ctypes.c_int)]

    conv_t = ctypes.CFUNCTYPE(
        ctypes.c_int, ctypes.c_int,
        ctypes.POINTER(ctypes.POINTER(PamMessage)),
        ctypes.POINTER(ctypes.POINTER(PamResponse)),
        ctypes.c_void_p,
    )

    class PamConv(ctypes.Structure):
        _fields_ = [("conv", conv_t), ("appdata_ptr", ctypes.c_void_p)]

    calloc = libc.calloc
    calloc.restype = ctypes.c_void_p
    calloc.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
    pw = password.encode("utf-8")

    def _conv(n, msgs, resp, _appdata):
        addr = calloc(n, ctypes.sizeof(PamResponse))
        if not addr:
            return _PAM_BUF_ERR
        resp[0] = ctypes.cast(addr, ctypes.POINTER(PamResponse))
        for i in range(n):
            if msgs[i].contents.msg_style == _PAM_PROMPT_ECHO_OFF:
                buf = calloc(len(pw) + 1, 1)
                if not buf:
                    return _PAM_BUF_ERR
                ctypes.memmove(buf, pw, len(pw))
                resp[0][i].resp = buf
                resp[0][i].resp_retcode = 0
        return 0

    conv_cb = conv_t(_conv)
    conv = PamConv(conv_cb, None)
    handle = PamHandle()

    pam_start = libpam.pam_start
    pam_start.restype = ctypes.c_int
    pam_start.argtypes = [ctypes.c_char_p, ctypes.c_char_p,
                          ctypes.POINTER(PamConv), ctypes.POINTER(PamHandle)]
    pam_authenticate = libpam.pam_authenticate
    pam_authenticate.restype = ctypes.c_int
    pam_authenticate.argtypes = [PamHandle, ctypes.c_int]
    pam_end = libpam.pam_end
    pam_end.restype = ctypes.c_int
    pam_end.argtypes = [PamHandle, ctypes.c_int]

    rc = pam_start(_PAM_SERVICE.encode(), user.encode(), ctypes.byref(conv), ctypes.byref(handle))
    if rc != 0:
        return None
    try:
        rc = pam_authenticate(handle, 0)
    finally:
        pam_end(handle, rc)
    return rc == 0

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


_crypt = CryptCheck(log.warning)


def _crypt_verify(password, stored_hash):
    return _crypt.verify(password, stored_hash)

def _shadow_authenticate(user: str, password: str) -> Optional[bool]:
    txt = _read_text("/etc/shadow")
    if txt is None:
        return None
    stored = None
    for line in txt.splitlines():
        parts = line.split(":")
        if len(parts) > 1 and parts[0] == user:
            stored = parts[1]
            break
    if not stored or stored[0] in "!*":
        return False
    return _crypt_verify(password, stored)

def _verify_root_password(password: str) -> bool:
    if not password:
        return False
    result = _pam_authenticate("root", password)
    if result is None:
        result = _shadow_authenticate("root", password)
    return bool(result)

def _root_password_status() -> str:
    txt = _read_text("/etc/shadow")
    if txt is None:
        return "unknown"
    for line in txt.splitlines():
        parts = line.split(":")
        if parts and parts[0] == "root":
            stored = parts[1] if len(parts) > 1 else ""
            return "none" if (not stored or stored[0] in "!*") else "set"
    return "unknown"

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


def _root_shadow_hash():
    txt = _read_text("/etc/shadow")
    for line in (txt or "").splitlines():
        parts = line.split(":")
        if len(parts) > 1 and parts[0] == "root":
            return parts[1]
    return ""


_COOKIE_NAME = "wifimon_session"
_SESS_POLICY = sess_policy("standard")
_sessions = {}
_sessions_lock = threading.Lock()
_sess_local = threading.local()
_stamp_cache = [0.0, ""]


def _sess_now():
    return time.monotonic()


def _pw_stamp():
    now = time.time()
    if now - _stamp_cache[0] > 5:
        try:
            value = sess_stamp(_root_shadow_hash())
        except Exception:
            value = ""
        _stamp_cache[0] = now
        _stamp_cache[1] = value
    return _stamp_cache[1]


def _issue_session():
    with _sessions_lock:
        result = sess_new(_sessions, _SESS_POLICY, _sess_now(), _pw_stamp())
    return result


def _check_session(token):
    _sess_local.renew = 0
    with _sessions_lock:
        ok, renew, age = sess_check(_sessions, token, _SESS_POLICY, _sess_now(), _pw_stamp())
    if ok and renew:
        _sess_local.renew = age
    return ok


def _revoke_all_sessions():
    with _sessions_lock:
        return sess_drop_all(_sessions)


_lock_state = {}
_lock_lock = threading.Lock()


def _lockout_remaining(client_ip, wan=False):
    with _lock_lock:
        return lock_wait(_lock_state, client_ip, time.monotonic(), wan)


def _auth_record_failure(client_ip, wan=False):
    with _lock_lock:
        wait = lock_fail(_lock_state, client_ip, time.monotonic(), wan)
    if wait > 0:
        log.warning(f"Auth: {client_ip} locked out for {int(wait)}s after repeated failed attempts")


def _auth_record_success(client_ip):
    with _lock_lock:
        lock_ok(_lock_state, client_ip)


def _cookie_header(token, max_age):
    return sess_cookie(_COOKIE_NAME, token, max_age, bool(_service_info.get("tls")))

_HOSTNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,62}$")

def _ensure_tls_cert() -> bool:
    if os.path.exists(TLS_CERT) and os.path.exists(TLS_KEY):
        return True
    openssl = shutil.which("openssl")
    if not openssl:
        log.warning("openssl not found — can't create the dashboard's HTTPS certificate")
        return False
    host = socket.gethostname()
    if not _HOSTNAME_RE.match(host):
        host = "wifimon"
    try:
        os.makedirs(TLS_DIR, mode=0o700, exist_ok=True)
        os.chmod(TLS_DIR, 0o700)
    except OSError as e:
        log.warning("Can't create %s: %s", TLS_DIR, e)
        return False
    key_tmp, cert_tmp = TLS_KEY + ".tmp", TLS_CERT + ".tmp"
    cmd = [openssl, "req", "-x509", "-newkey", "ec",
           "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
           "-keyout", key_tmp, "-out", cert_tmp, "-days", "3650",
           "-subj", f"/CN={host}",
           "-addext", f"subjectAltName=DNS:{host},DNS:{host}.local"]
    old_umask = os.umask(0o077)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (subprocess.SubprocessError, OSError) as e:
        log.warning("openssl failed: %s", e)
        return False
    finally:
        os.umask(old_umask)
    if r.returncode != 0 or not (os.path.exists(key_tmp) and os.path.exists(cert_tmp)):
        log.warning("openssl failed: %s", _log_safe(r.stderr.strip()[:300]))
        for p in (key_tmp, cert_tmp):
            try:
                os.remove(p)
            except OSError:
                pass
        return False
    os.chmod(key_tmp, 0o600)
    os.chmod(cert_tmp, 0o644)
    os.replace(key_tmp, TLS_KEY)
    os.replace(cert_tmp, TLS_CERT)
    log.info("Created self-signed HTTPS certificate for %s in %s", host, TLS_DIR)
    return True

def _make_ssl_context() -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(TLS_CERT, TLS_KEY)
    return ctx

_MAX_BODY = 16 * 1024
_LOG_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

_SECURITY_HEADERS = (
    ("X-Frame-Options", "DENY"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("Content-Security-Policy",
     "default-src 'self'; font-src 'self' data:; script-src 'self' 'unsafe-inline'; "
     "style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
     "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"),
)

def _log_safe(text: object) -> str:
    return _LOG_CONTROL_RE.sub(" ", str(text))

import ipaddress

_INSTALL_DIR = "/run/wifimon"
_INSTALL_TIMEOUT = 1800
_NM_WARN = ("Installing NetworkManager on a node that gets its network another way (ifupdown, dhcpcd or "
            "systemd-networkd) can change how the node joins WiFi and may cut you off.")
_INSTALL_TOOLS: Dict[str, Dict[str, object]] = {
    "iproute2": {"label": "iproute2 (ip)", "pkg": "iproute2", "group": "required", "bins": ("ip",),
                 "desc": "addresses and routes"},
    "iputils-ping": {"label": "iputils-ping (ping)", "pkg": "iputils-ping", "group": "required", "bins": ("ping",),
                     "desc": "the internet check"},
    "iw": {"label": "iw", "pkg": "iw", "group": "required", "bins": ("iw",),
           "desc": "signal, bitrate, scan details, power save and country code"},
    "network-manager": {"label": "NetworkManager", "pkg": "network-manager", "group": "manager", "bins": ("nmcli",),
                        "desc": "nmcli and nmtui: Keep on and Keep off, adding and editing networks, network options, "
                                "Auto-join and the hotspot", "warn": _NM_WARN},
    "wpasupplicant": {"label": "wpa_supplicant", "pkg": "wpasupplicant", "group": "manager", "bins": ("wpa_cli",),
                      "desc": "wpa_cli: WiFi control without NetworkManager"},
    "rfkill": {"label": "rfkill", "pkg": "rfkill", "group": "recommended", "bins": ("rfkill",),
               "desc": "radio on and off (needed without NetworkManager)"},
    "wireless-tools": {"label": "wireless-tools (iwgetid)", "pkg": "wireless-tools", "group": "recommended",
                       "bins": ("iwgetid",), "desc": "the network name without NetworkManager"},
    "libraspberrypi-bin": {"label": "libraspberrypi-bin (vcgencmd)", "pkg": "libraspberrypi-bin", "group": "recommended",
                           "bins": ("vcgencmd",), "pi": True, "desc": "supply voltage and throttle readings"},
    "dnsmasq-base": {"label": "dnsmasq-base", "pkg": "dnsmasq-base", "group": "optional", "bins": ("dnsmasq",),
                     "paths": ("/usr/sbin/dnsmasq",), "desc": "the emergency hotspot"},
    "wireguard-tools": {"label": "wireguard-tools (wg)", "pkg": "wireguard-tools", "group": "optional",
                        "bins": ("wg",), "desc": "the tunnel watchdog"},
    "openssl": {"label": "openssl", "pkg": "openssl", "group": "optional", "bins": ("openssl",),
                "desc": "the HTTPS certificate (only when HTTPS is on)"},
    "raspi-config": {"label": "raspi-config", "pkg": "raspi-config", "group": "optional", "bins": ("raspi-config",),
                     "pi": True, "desc": "the WiFi country code on a Pi"},
}
_INSTALL_GROUPS = ("required", "manager", "recommended", "optional")
_INSTALL_ALL_GROUPS = ("required", "recommended")
_fw_cache: Dict[str, object] = {"at": -1e9, "name": "none"}
_INSTALL_STATE: Dict[str, object] = {"tool": None, "running": False, "rc": None,
                                     "started": 0.0, "message": ""}
LANSCAN_PORTS = (
    (8989, "Node Controller"), (9999, "SysMon"), (8990, "instmon"), (8991, "wifimon"),
    (9997, "44helper"), (8993, "Node Talker"), (8995, "Node Recorder"), (9000, "Pibrary"),
    (7777, "Node Monitor"), (8765, "Pi-Piper TTS"), (7878, "Terminal Monitor"),
)
LANSCAN_MAX_HOSTS = 1022
LANSCAN_WORKERS = 16
LANSCAN_CONNECT_SECS = 0.5
LANSCAN_PROBE_SECS = 1.5
_LANSCAN_LOCK = threading.Lock()
_LANSCAN: Dict[str, object] = {"running": False, "started": 0.0, "finished": 0.0, "net": "",
                               "done": 0, "total": 0, "hosts": [], "message": ""}

def _lanscan_net() -> Tuple[Optional["ipaddress.IPv4Network"], str, str]:
    dev = ""
    rc, out = _tg_run(["ip", "-4", "route", "show", "table", "main", "default"])
    for line in out.splitlines() if rc == 0 else []:
        m = re.search(r"dev (\S+)", line)
        if m and not m.group(1).startswith("wg"):
            dev = m.group(1)
            break
    if not dev:
        return None, "", "No network connection to scan."
    rc, out = _tg_run(["ip", "-4", "-o", "addr", "show", "dev", dev, "scope", "global"])
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+/\d+)", out) if rc == 0 else None
    if not m:
        return None, dev, "No IPv4 address on " + dev + "."
    iface = ipaddress.IPv4Interface(m.group(1))
    if not iface.ip.is_private:
        return None, dev, "Only a private (home or office) network is scanned."
    net = iface.network
    if net.num_addresses - 2 > LANSCAN_MAX_HOSTS:
        net = ipaddress.IPv4Network((int(iface.ip) & 0xFFFFFF00, 24))
    return net, str(iface.ip), ""

def _lanscan_probe(ip: str, port: int) -> Dict[str, object]:
    row: Dict[str, object] = {"port": port, "version": ""}
    for scheme in ("http", "https"):
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            req = urllib.request.Request("%s://%s:%d/api/whoami" % (scheme, ip, port))
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                                 urllib.request.HTTPSHandler(context=ctx))
            with opener.open(req, timeout=LANSCAN_PROBE_SECS) as r:
                data = json.loads(r.read(4096).decode("utf-8", "replace"))
            if isinstance(data, dict) and isinstance(data.get("version"), str):
                row["version"] = data["version"][:24]
                row["scheme"] = scheme
                return row
        except Exception:
            continue
    return row

def _lanscan_host(ip: str, own: str) -> Optional[Dict[str, object]]:
    found = []
    for port, name in LANSCAN_PORTS:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(LANSCAN_CONNECT_SECS)
        try:
            is_open = s.connect_ex((ip, port)) == 0
        except OSError:
            is_open = False
        finally:
            s.close()
        if is_open:
            row = _lanscan_probe(ip, port)
            row["name"] = name
            found.append(row)
    if not found:
        return None
    return {"ip": ip, "self": ip == own, "ports": found}

def _lanscan_run(net: "ipaddress.IPv4Network", own: str) -> None:
    import concurrent.futures
    hosts = [str(h) for h in net.hosts()]
    with _LANSCAN_LOCK:
        _LANSCAN.update(total=len(hosts), done=0, hosts=[])
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=LANSCAN_WORKERS) as pool:
            for res in pool.map(lambda ip: _lanscan_host(ip, own), hosts):
                with _LANSCAN_LOCK:
                    _LANSCAN["done"] = int(_LANSCAN["done"]) + 1
                    if res:
                        _LANSCAN["hosts"].append(res)
        msg = "Done."
    except Exception as exc:
        msg = "Scan stopped: %s" % exc
    with _LANSCAN_LOCK:
        _LANSCAN.update(running=False, finished=time.time(), message=msg)

def _lanscan_start() -> Tuple[int, Dict[str, object]]:
    with _LANSCAN_LOCK:
        if _LANSCAN["running"]:
            return 409, {"error": "A scan is already running."}
        net, own, err = _lanscan_net()
        if net is None:
            return 409, {"error": err}
        _LANSCAN.update(running=True, started=time.time(), finished=0.0, net=str(net),
                        done=0, total=net.num_addresses - 2, hosts=[], message="")
    threading.Thread(target=_lanscan_run, args=(net, own), daemon=True, name="lanscan").start()
    return 200, {"ok": True, "message": "Scanning " + str(net) + "."}

def _lanscan_public() -> Dict[str, object]:
    with _LANSCAN_LOCK:
        out = dict(_LANSCAN)
        out["hosts"] = sorted(out["hosts"], key=lambda h: tuple(int(x) for x in h["ip"].split(".")))
    out["ports"] = [{"port": p, "name": n} for p, n in LANSCAN_PORTS]
    return out

DRV_CACHE_SECS = 60
DRV_FIRMWARE = (
    ("brcmfmac", ("firmware-brcm80211",)),
    ("rtl", ("firmware-realtek",)),
    ("r8", ("firmware-realtek",)),
    ("ath", ("firmware-atheros",)),
    ("carl9170", ("firmware-atheros",)),
    ("iwlwifi", ("firmware-iwlwifi",)),
    ("mt7", ("firmware-mediatek", "firmware-misc-nonfree")),
    ("mwifiex", ("firmware-misc-nonfree",)),
    ("rt2", ("firmware-ralink", "firmware-misc-nonfree")),
    ("rt3", ("firmware-ralink", "firmware-misc-nonfree")),
    ("rt5", ("firmware-ralink", "firmware-misc-nonfree")),
)
_DRV_LOCK = threading.Lock()
_DRV_CACHE: Dict[str, object] = {"at": 0.0, "data": None}

def _drv_pending() -> Optional[Dict[str, str]]:
    rc, out = _tg_run(["apt-get", "-s", "-o", "Debug::NoLocking=1", "dist-upgrade"], timeout=40)
    if rc != 0 and "Inst " not in out:
        return None
    pend: Dict[str, str] = {}
    for line in out.splitlines():
        m = re.match(r"Inst (\S+) (?:\[([^\]]+)\] )?\((\S+) ", line)
        if m:
            pend[m.group(1)] = m.group(3)
    return pend

def _drv_pkg_version(pkg: str) -> Optional[str]:
    rc, out = _tg_run(["dpkg-query", "-W", "-f", "${db:Status-Abbrev} ${Version}", pkg])
    if rc != 0:
        return None
    m = re.match(r"ii\s+(\S+)", out.strip())
    return m.group(1) if m else None

def _drv_lists_age() -> Optional[float]:
    newest = 0.0
    try:
        for name in os.listdir("/var/lib/apt/lists"):
            try:
                newest = max(newest, os.stat("/var/lib/apt/lists/" + name).st_mtime)
            except OSError:
                continue
    except OSError:
        return None
    return max(0.0, time.time() - newest) if newest else None

def _drv_module_origin(driver: str) -> Tuple[str, Optional[str]]:
    rc, out = _tg_run(["modinfo", "-F", "filename", driver], timeout=5)
    path = out.splitlines()[0].strip() if rc == 0 and out.strip() else ""
    rc, ver = _tg_run(["modinfo", "-F", "version", driver], timeout=5)
    version = ver.splitlines()[0].strip() if rc == 0 and ver.strip() else None
    if not path:
        return "unknown", version
    if "/updates/dkms/" in path or "/extra/" in path or "/updates/" in path:
        return "dkms", version
    return "kernel", version

def _drv_dkms() -> List[Dict[str, str]]:
    rc, out = _tg_run(["dkms", "status"], timeout=10)
    rows: List[Dict[str, str]] = []
    if rc != 0:
        return rows
    for line in out.splitlines():
        m = re.match(r"([^/,\s]+)/([^,\s]+),\s*([^,]+),\s*([^:]+):\s*(\S+)", line.strip())
        if m:
            rows.append({"name": m.group(1), "version": m.group(2), "kernel": m.group(3).strip(),
                         "state": m.group(5)})
    return rows

def _drv_firmware_for(driver: str) -> List[str]:
    for prefix, pkgs in DRV_FIRMWARE:
        if driver.startswith(prefix):
            return list(pkgs)
    return []

def _drv_check_one(dev: Dict[str, object], pend: Optional[Dict[str, str]], dkms: List[Dict[str, str]],
                   running: str, kernel_pending: Optional[str]) -> Dict[str, object]:
    driver = str(dev.get("driver") or "")
    row: Dict[str, object] = {"device": dev.get("device"), "driver": driver or None, "bus": dev.get("bus"),
                              "product": dev.get("product"), "usb_id": dev.get("usb_id"),
                              "origin": "unknown", "module_version": None, "firmware": [], "dkms": [],
                              "verdict": "unknown", "notes": []}
    notes: List[str] = row["notes"]
    if not driver:
        notes.append("No driver is bound to this adapter.")
        return row
    origin, mver = _drv_module_origin(driver)
    row["origin"] = origin
    row["module_version"] = mver
    update = False
    known = origin != "unknown"
    for pkg in _drv_firmware_for(driver):
        inst = _drv_pkg_version(pkg)
        if inst is None:
            continue
        cand = pend.get(pkg) if pend is not None else None
        row["firmware"].append({"package": pkg, "installed": inst, "available": cand,
                                "pending": bool(cand)})
        if cand:
            update = True
            notes.append("Firmware package %s has a newer version (%s)." % (pkg, cand))
    if origin == "kernel":
        if kernel_pending:
            update = True
            notes.append("The kernel that carries this driver has an update waiting (%s)." % kernel_pending)
        else:
            notes.append("The driver is part of the running kernel (%s)." % running)
    if origin == "dkms":
        mine = [d for d in dkms if d["name"].replace("-", "_") in (driver, driver.replace("-", "_"))
                or driver.replace("-", "_") in d["name"].replace("-", "_")
                or d["name"].replace("-", "_") in driver.replace("-", "_")]
        row["dkms"] = mine
        if not mine:
            notes.append("This is an add-on driver, but DKMS does not list it. Nothing can be compared.")
            known = False
        for d in mine:
            if d["kernel"] != running or d["state"] != "installed":
                update = True
                notes.append("DKMS driver %s %s is %s for kernel %s, not the running one." % (
                    d["name"], d["version"], d["state"], d["kernel"]))
            else:
                notes.append("DKMS driver %s %s is built for the running kernel. There is no source to compare it with." % (
                    d["name"], d["version"]))
    if pend is None:
        notes.append("The package list could not be read, so firmware updates are unknown.")
        known = False
    row["verdict"] = "update" if update else ("ok" if known else "unknown")
    return row

def _drv_build() -> Dict[str, object]:
    running = os.uname().release
    pend = _drv_pending()
    kernel_pending = None
    if pend:
        for pkg, ver in pend.items():
            if pkg.startswith("linux-image") or pkg.startswith("raspi-firmware") or pkg.startswith("raspberrypi-kernel"):
                kernel_pending = "%s %s" % (pkg, ver)
                break
    try:
        mods = sorted(d for d in os.listdir("/lib/modules") if d[:1].isdigit())
    except OSError:
        mods = []
    reboot = False
    if mods and running in mods:
        newer = [m for m in mods if m != running]
        key = lambda v: [int(x) if x.isdigit() else x for x in re.split(r"[.+\-]", v)]
        try:
            reboot = any(key(m) > key(running) for m in newer)
        except TypeError:
            reboot = False
    dkms = _drv_dkms()
    devs = _wifi_devices()
    rows = [_drv_check_one(d, pend, dkms, running, kernel_pending) for d in devs]
    age = _drv_lists_age()
    return {"checked": time.time(), "kernel": running, "kernel_update": kernel_pending,
            "reboot_needed": reboot, "lists_age": age, "adapters": rows,
            "stale_lists": age is None or age > 7 * 86400}

def _drv_public() -> Dict[str, object]:
    with _DRV_LOCK:
        now = time.time()
        if _DRV_CACHE["data"] is None or now - float(_DRV_CACHE["at"]) > DRV_CACHE_SECS:
            _DRV_CACHE["data"] = _drv_build()
            _DRV_CACHE["at"] = now
        return dict(_DRV_CACHE["data"])

_DRVJ: Dict[str, object] = {"mode": None, "running": False, "rc": None, "started": 0.0, "message": ""}
_JOB_LOCK = threading.Lock()
_JOB_NEW = "Packages: "
_JOBS: Dict[str, Dict[str, object]] = {
    "install": {"log": os.path.join(_INSTALL_DIR, "install.log"), "unit": "wifimon-install", "state": _INSTALL_STATE},
    "drivers": {"log": os.path.join(_INSTALL_DIR, "drivers.log"), "unit": "wifimon-drivers", "state": _DRVJ},
}
_DRV_ALLOWED = frozenset(p for _, pkgs in DRV_FIRMWARE for p in pkgs)

_APT_STATUS_RE = re.compile(r"^(?:dlstatus|pmstatus):[^:]*:(\d+)(?:\.\d+)?:")
_JOB_STALL_SEC = 20

def _job_view(path: str, job: Dict[str, object], raw: str) -> Tuple[Dict[str, object], str]:
    pct = None
    lines = []
    for line in raw.split("\n"):
        found = _APT_STATUS_RE.match(line)
        if found:
            pct = min(100, int(found.group(1)))
        else:
            lines.append(line)
    bar = ""
    if job.get("running"):
        now = time.time()
        if pct is not None:
            full = pct // 5
            bar = "\u2588" * full + "\u2591" * (20 - full) + " %d%%  " % pct
        bar += "%d s" % max(0, int(now - float(job.get("started") or now)))
        try:
            idle = int(now - os.path.getmtime(path))
        except OSError:
            idle = 0
        if idle >= _JOB_STALL_SEC:
            bar += "  No data for %d s. It may have stalled." % idle
    job["bar"] = bar
    return job, "\n".join(lines)[-16000:]

def _job_log(path: str) -> str:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 65536))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""

def _job_new_log(path: str, first: str) -> None:
    os.makedirs(_INSTALL_DIR, mode=0o700, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(first + "\n")

def _job_spawn(kind: str, cmd: str) -> str:
    path, unit = _JOBS[kind]["log"], _JOBS[kind]["unit"]
    subprocess.run(["systemctl", "stop", unit], capture_output=True, timeout=30)
    subprocess.run(["systemctl", "reset-failed", unit], capture_output=True, timeout=30)
    start = subprocess.run(["systemd-run", f"--unit={unit}", "-p", "RemainAfterExit=yes",
                            "-p", f"StandardOutput=append:{path}", "-p", f"StandardError=append:{path}",
                            "--setenv=DEBIAN_FRONTEND=noninteractive", "/bin/sh", "-c", cmd + "; echo WIFIMON_RC=$?"],
                           capture_output=True, text=True, timeout=30)
    return "" if start.returncode == 0 else "Could not start the job: " + (start.stderr or start.stdout).strip()

def _job_watch(kind: str, reset: bool = False) -> None:
    path, unit, state = _JOBS[kind]["log"], _JOBS[kind]["unit"], _JOBS[kind]["state"]
    rc = None
    message = ""
    t0 = time.time()
    try:
        while True:
            time.sleep(2)
            if reset or kind == "drivers":
                _grace_start("package job running")
            found = re.findall(r"WIFIMON_RC=(\d+)", _job_log(path))
            if found:
                rc = int(found[-1])
                message = "Finished OK." if rc == 0 else f"Failed (exit {rc}). See the output."
                break
            if time.time() - t0 > 10:
                st = subprocess.run(["systemctl", "show", "-p", "ActiveState", "--value", unit],
                                    capture_output=True, text=True, timeout=10).stdout.strip()
                if st in ("inactive", "failed"):
                    message = "The job ended without a result."
                    break
            if time.time() - t0 > _INSTALL_TIMEOUT:
                subprocess.run(["systemctl", "stop", unit], capture_output=True, timeout=30)
                message = "Timed out. The job was stopped."
                break
        if reset and rc == 0:
            open(path, "w").close()
            message = "Reset done. You can start again."
        elif reset:
            message = "The reset could not finish. The output says what is left."
    except Exception as exc:
        message = f"Package job watcher error: {exc}"
    finally:
        with _DRV_LOCK:
            _DRV_CACHE["data"] = None
        with _JOB_LOCK:
            state.update(running=False, rc=rc, message=message)
        _action_lock.release()

def _job_failed(kind: str) -> bool:
    with _JOB_LOCK:
        if _JOBS[kind]["state"]["running"]:
            return False
    raw = _job_log(_JOBS[kind]["log"])
    found = re.findall(r"WIFIMON_RC=(\d+)", raw)
    return bool(raw.strip()) and (not found or found[-1] != "0")

def _job_reset(kind: str) -> Tuple[int, Dict[str, object]]:
    path, unit, state = _JOBS[kind]["log"], _JOBS[kind]["unit"], _JOBS[kind]["state"]
    blocker = _install_blocker()
    if blocker:
        return 409, {"error": blocker}
    if not _job_failed(kind):
        return 409, {"error": "There is no failed job to reset, or it is still running."}
    sub = _run_text(["systemctl", "show", "-p", "SubState", "--value", unit]).strip()
    if sub == "running" or _apt_locked():
        return 409, {"error": "A package job is still running. Try again when it finishes."}
    if _volt_flag() is True:
        return 409, {"error": "Refused: the supply voltage is low. Fix the power first."}
    first = ""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            first = f.readline().strip()
    except OSError:
        pass
    known = {str(t["pkg"]) for t in _INSTALL_TOOLS.values()}
    new = [x for x in first[len(_JOB_NEW):].split() if x in known] if first.startswith(_JOB_NEW) else []
    cmd = "dpkg --force-confdef --force-confold --configure -a; "
    for pkg in new:
        cmd += (f'if dpkg -s {pkg} 2>/dev/null | grep -Eq "^Status: [a-z]+ [a-z]+ (unpacked|half)"; '
                f"then dpkg --force-remove-reinstreq --remove {pkg}; fi; ")
    cmd += "rm -f /var/cache/apt/archives/partial/* /var/lib/apt/lists/partial/*; ! dpkg --audit | grep ."
    if not _action_lock.acquire(blocking=False):
        return 409, {"error": "Another change is running. Try again when it finishes."}
    try:
        with _change_lock:
            busy = _pending is not None
        bad = "A change is still waiting to be kept or undone. Finish that one first." if busy else ""
        if not bad:
            _job_new_log(path, first if new else "Reset")
            bad = _job_spawn(kind, cmd)
    except Exception as exc:
        bad = f"Could not start the reset: {exc}"
    if bad:
        _action_lock.release()
        return 409, {"error": bad}
    with _JOB_LOCK:
        state.update(running=True, rc=None, started=time.time(), message="Resetting...")
    _grace_start("resetting a failed install")
    threading.Thread(target=_job_watch, args=(kind, True), daemon=True, name="jobreset").start()
    log.info("Reset of the failed %s job started", kind)
    return 200, {"ok": True, "message": "Resetting. Installed tools and your files stay."}

def _apt_locked() -> bool:
    for path in ("/var/lib/dpkg/lock-frontend", "/var/lib/dpkg/lock", "/var/lib/apt/lists/lock"):
        try:
            fd = os.open(path, os.O_RDWR)
        except OSError:
            continue
        try:
            fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        finally:
            os.close(fd)
    return False

def _default_route_devs() -> List[str]:
    rc, out = _tg_run(["ip", "-4", "route", "show", "table", "main", "default"])
    devs: List[str] = []
    for line in out.splitlines() if rc == 0 else []:
        m = re.search(r"dev (\S+)", line)
        if m and not m.group(1).startswith("wg") and m.group(1) not in devs:
            devs.append(m.group(1))
    return devs

def _drvj_start(mode: str, device: Optional[str], link_ok: bool) -> Tuple[int, Dict[str, object]]:
    if mode not in ("refresh", "firmware"):
        return 400, {"error": "Pick refresh or firmware."}
    if not (shutil.which("dpkg") and shutil.which("apt-get") and shutil.which("systemd-run")):
        return 409, {"error": "This needs a Debian-based system with dpkg, apt-get and systemd-run."}
    if _volt_flag() is True:
        return 409, {"error": "Refused: the supply voltage is low. Fix the power first."}
    if _apt_locked():
        return 409, {"error": "Refused: another package job is running. Try again when it finishes."}
    packages: List[str] = []
    if mode == "firmware":
        with _DRV_LOCK:
            _DRV_CACHE["data"] = None
        data = _drv_public()
        rows = [r for r in data.get("adapters", []) if device in (None, r.get("device"))]
        if device is not None and not rows:
            return 400, {"error": "That adapter is not on this node."}
        for r in rows:
            for f in r.get("firmware", []):
                if f.get("pending") and f.get("package") in _DRV_ALLOWED and f["package"] not in packages:
                    packages.append(str(f["package"]))
        if not packages:
            return 409, {"error": "No firmware update is waiting."}
        if not link_ok:
            defaults = _default_route_devs()
            names = [str(r.get("device")) for r in rows]
            if len(defaults) == 1 and defaults[0] in names:
                return 409, {"error": "This adapter carries the only network link of this node.",
                             "needs_link_ok": True}
    try:
        audit = subprocess.run(["dpkg", "--audit"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return 409, {"error": "Refused: could not check the package system (dpkg --audit)."}
    if (audit.stdout or "").strip():
        return 409, {"error": "Refused: the package system has unfinished or broken packages. Fix them first.\n"
                     + audit.stdout.strip()}
    if not _action_lock.acquire(blocking=False):
        return 409, {"error": "Another change is running. Try again when it finishes."}
    try:
        with _change_lock:
            busy = _pending is not None
        if busy:
            _action_lock.release()
            return 409, {"error": "A change is still waiting to be kept or undone. Finish that one first."}
        if mode == "refresh":
            cmd = "apt-get -o APT::Status-Fd=1 update"
        else:
            cmd = ("apt-get -o APT::Status-Fd=1 install -y --only-upgrade "
                   "-o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold " + " ".join(packages))
        _job_new_log(_JOBS["drivers"]["log"], "Update: " + (" ".join(packages) or "package lists"))
        bad = _job_spawn("drivers", cmd)
        if bad:
            _action_lock.release()
            return 409, {"error": bad}
    except Exception as exc:
        _action_lock.release()
        return 409, {"error": "Could not start the job: %s" % exc}
    label = "Refreshing the package lists..." if mode == "refresh" else "Updating " + ", ".join(packages) + "..."
    with _JOB_LOCK:
        _DRVJ.update(mode=mode, running=True, rc=None, started=time.time(), message=label)
    _grace_start("driver " + mode)
    threading.Thread(target=_job_watch, args=("drivers",), daemon=True, name="driverjob").start()
    log.info("Driver job started: %s %s", mode, " ".join(packages))
    return 200, {"ok": True, "message": label}

def _drvj_status() -> Dict[str, object]:
    with _JOB_LOCK:
        job = dict(_DRVJ)
    path = _JOBS["drivers"]["log"]
    job, output = _job_view(path, job, _job_log(path))
    return {"job": job, "output": output, "can_reset": _job_failed("drivers")}

def _handle_job_reset(h, body: Dict[str, object], kind: str) -> None:
    if body.get("confirm") is not True:
        h._json(400, {"error": "This reset needs confirmation."})
        return
    code, obj = _job_reset(kind)
    h._json(code, obj)

def _handle_drivers_start(h, body: Dict[str, object]) -> None:
    if body.get("confirm") is not True:
        h._json(400, {"error": "This needs confirmation."})
        return
    device = body.get("device")
    if device is not None and (not isinstance(device, str) or not _IFACE_RE.match(device)):
        h._json(400, {"error": "Bad adapter name."})
        return
    mode = body.get("mode")
    code, obj = _drvj_start(mode if isinstance(mode, str) else "", device, body.get("link_ok") is True)
    h._json(code, obj)

_PROXY_HEADERS = ("X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Real-Ip",
                  "Forwarded", "Via", "Cf-Connecting-Ip", "Cf-Ray", "Cf-Visitor", "Cf-Ipcountry")
_CONTROL_PATHS = frozenset({"/api/radio", "/api/device/disconnect", "/api/device/switch",
                            "/api/device/mode", "/api/device/forget", "/api/service/restart",
                            "/api/install/start", "/api/install/reset", "/api/lanscan/start",
                            "/api/drivers/start", "/api/drivers/reset",
                            "/api/tidy/clean", "/api/netwait/fix", "/api/netwait/undo", "/api/band5"})

def _source_allowed(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(str(ip).split("%", 1)[0])
    except ValueError:
        return False
    if addr.version == 6 and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return addr.is_loopback or (addr.is_private and not addr.is_unspecified)

def _control_gate(h) -> bool:
    if not h._authed():
        h._json(401, {"error": "Log in first."})
        return False
    if not _source_allowed(h.client_address[0]) or any(h.headers.get(x) for x in _PROXY_HEADERS):
        h._json(403, {"error": "Changes only work from this machine or the local network, not through a proxy."})
        return False
    return True

def _tool_present(spec: Dict[str, object]) -> bool:
    return any(shutil.which(b) for b in spec.get("bins", ())) or any(os.path.exists(p) for p in spec.get("paths", ()))

def _firewall_name() -> str:
    now = time.monotonic()
    if now - float(_fw_cache["at"]) > 300:
        _fw_cache.update(at=now, name=firewall_backend())
    return str(_fw_cache["name"])

def _install_rows() -> List[Dict[str, object]]:
    pi = _is_pi()
    present = {k: _tool_present(v) for k, v in _INSTALL_TOOLS.items()}
    manager_ok = present["network-manager"] or present["wpasupplicant"]
    rows: List[Dict[str, object]] = []
    for group in _INSTALL_GROUPS:
        for k, v in _INSTALL_TOOLS.items():
            if v["group"] != group or (v.get("pi") and not pi):
                continue
            have = present[k]
            if have:
                level = "good"
            elif group == "required" or (group == "manager" and not manager_ok):
                level = "bad"
            else:
                level = ""
            rows.append({"id": k, "label": v["label"], "desc": v["desc"], "group": group, "pkg": v["pkg"],
                         "status": "installed" if have else "missing", "level": level,
                         "installable": True, "warn": v.get("warn")})
    checks = (
        ("systemd", "systemd (systemctl, systemd-run, journalctl)", "the service, restarts, installs and logs",
         bool(shutil.which("systemctl") and shutil.which("systemd-run") and shutil.which("journalctl"))),
        ("pam", "PAM library", "dashboard login", bool(ctypes.util.find_library("pam"))),
        ("crypt", "crypt library", "dashboard login when PAM is unavailable", bool(ctypes.util.find_library("crypt"))),
    )
    for k, label, desc, have in checks:
        rows.append({"id": k, "label": label, "desc": desc, "group": "system", "pkg": None,
                     "status": "installed" if have else "missing", "level": "good" if have else "bad",
                     "installable": False, "warn": None})
    fw = _firewall_name()
    rows.append({"id": "firewall", "label": "Firewall", "desc": "port " + str(HTTP_PORT) + " is opened in it by the installer",
                 "group": "system", "pkg": None, "status": "info", "level": "muted",
                 "installable": False, "detail": "active: " + fw if fw != "none" else "none active", "warn": None})
    return rows

def _install_blocker() -> str:
    if not (shutil.which("dpkg") and shutil.which("apt-get") and shutil.which("systemd-run")):
        return "Installing needs a Debian-based system with dpkg, apt-get and systemd-run."
    return ""

def _install_start(tools: List[str]) -> Tuple[bool, str]:
    picked: List[str] = []
    for tool in tools:
        spec = _INSTALL_TOOLS.get(tool)
        if spec is None:
            return False, "That tool is not on the install list."
        if tool in picked:
            continue
        if spec.get("pi") and not _is_pi():
            return False, str(spec["label"]) + " is only for a Raspberry Pi."
        if _tool_present(spec):
            continue
        picked.append(tool)
    if not picked:
        return False, "Everything picked is already installed."
    blocker = _install_blocker()
    if blocker:
        return False, blocker
    labels = ", ".join(str(_INSTALL_TOOLS[t]["label"]) for t in picked)
    packages = " ".join(str(_INSTALL_TOOLS[t]["pkg"]) for t in picked)
    try:
        audit = subprocess.run(["dpkg", "--audit"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False, "Install refused: could not check the package system (dpkg --audit)."
    if (audit.stdout or "").strip():
        return False, ("Install refused: the package system has unfinished or broken packages. "
                       "Fix them first.\n" + audit.stdout.strip())
    if not _action_lock.acquire(blocking=False):
        return False, "Another change is running. Try again when it finishes."
    try:
        with _change_lock:
            busy = _pending is not None
        if busy:
            _action_lock.release()
            return False, "A change is still waiting to be kept or undone. Finish that one first."
        _job_new_log(_JOBS["install"]["log"], _JOB_NEW + packages)
        bad = _job_spawn("install", "apt-get -o APT::Status-Fd=1 update && apt-get -o APT::Status-Fd=1 install -y "
                         "-o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold " + packages)
        if bad:
            _action_lock.release()
            return False, bad
    except Exception as exc:
        _action_lock.release()
        return False, f"Could not start the install job: {exc}"
    with _JOB_LOCK:
        _INSTALL_STATE.update(tool=labels, running=True, rc=None, started=time.time(),
                              message="Installing " + labels + "...")
    threading.Thread(target=_job_watch, args=("install",), daemon=True).start()
    log.info("Install started: %s", packages)
    return True, "Installing " + labels + ". Output appears below."

def _install_status() -> Dict[str, object]:
    with _JOB_LOCK:
        job = dict(_INSTALL_STATE)
    blocker = _install_blocker()
    path = _JOBS["install"]["log"]
    job, output = _job_view(path, job, _job_log(path))
    return {"tools": _install_rows(), "can_install": not blocker, "reason": blocker, "job": job,
            "output": output, "can_reset": not blocker and _job_failed("install")}

def _handle_install_start(h, body: Dict[str, object]) -> None:
    if body.get("confirm") is not True:
        h._json(400, {"error": "This install needs confirmation."})
        return
    tools = body.get("tools")
    if body.get("missing") is True:
        tools = [str(r["id"]) for r in _install_rows()
                 if r["installable"] and r["status"] == "missing" and r["group"] in _INSTALL_ALL_GROUPS]
    elif tools is None and isinstance(body.get("tool"), str):
        tools = [body["tool"]]
    if not isinstance(tools, list) or not tools or len(tools) > 16 or not all(isinstance(t, str) for t in tools):
        h._json(400, {"error": "Pick what to install."})
        return
    ok, msg = _install_start(tools)
    h._json(200 if ok else 409, {"ok": ok, "message": msg})

class _Handler(BaseHTTPRequestHandler):
    server_version = "wifimon"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 30
    disable_nagle_algorithm = True
    _refresh_cookie: Optional[str] = None
    _defer = False
    _deferred: Optional[Tuple[int, object, Optional[List[Tuple[str, str]]]]] = None

    def log_message(self, fmt: str, *args: object) -> None:
        log.debug("http %s %s", self.client_address[0], _log_safe(fmt % args))

    def end_headers(self) -> None:
        for name, value in _SECURITY_HEADERS:
            self.send_header(name, value)
        super().end_headers()

    def _send(self, status: int, body: bytes, ctype: str,
              extra: Optional[List[Tuple[str, str]]] = None) -> None:
        extra = extra or []
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in extra:
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        if self._refresh_cookie and not any(n.lower() == "set-cookie" for n, _ in extra):
            self.send_header("Set-Cookie", self._refresh_cookie)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, obj: object,
              extra: Optional[List[Tuple[str, str]]] = None) -> None:
        if status >= 400 and isinstance(obj, dict) and "message" not in obj and isinstance(obj.get("error"), str):
            obj = dict(obj, message=obj["error"])
        if self._defer:
            self._deferred = (status, obj, extra)
            return
        if status in (400, 413):
            self.close_connection = True
        self._send(status, json.dumps(obj).encode("utf-8"),
                   "application/json; charset=utf-8", extra)

    def _session_token(self) -> Optional[str]:
        cookie = self.headers.get("Cookie")
        return sess_token_from(cookie, "__Host-" + _COOKIE_NAME) or sess_token_from(cookie, _COOKIE_NAME)

    def _authed(self) -> bool:
        token = self._session_token()
        if token and _check_session(token):
            age = getattr(_sess_local, "renew", 0)
            if age:
                self._refresh_cookie = _cookie_header(token, age)
            return True
        return False

    def _csrf_ok(self) -> bool:
        if self.headers.get("X-Requested-With") != "XMLHttpRequest":
            return False
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return False
        origin = self.headers.get("Origin")
        if origin:
            host = (self.headers.get("Host") or "").lower()
            if urlsplit(origin).netloc.lower() != host:
                return False
        return True

    def do_GET(self) -> None:
        self._refresh_cookie = None
        path = urlsplit(self.path).path
        if path in ("/", "/index.html"):
            self._send(200, _page_bytes(), "text/html; charset=utf-8")
        elif path == "/api/whoami":
            self._json(200, {"auth": self._authed(), "version": APP_VERSION})
        elif path == "/api/status":
            if not self._authed():
                self._json(401, {"error": "Log in first."})
                return
            status = _build_status()
            status["client"] = self._client_path()
            self._json(200, status)
        elif path == "/api/countries":
            self._json(200, {"countries": COUNTRIES})
        elif path in ("/api/reports", "/api/report"):
            if not self._authed():
                self._json(401, {"error": "Log in first."})
                return
            self._get_reports(path)
        elif path == "/api/snapshots":
            if not self._authed():
                self._json(401, {"error": "Log in first."})
                return
            self._json(200, {"recording": _recording_public(full=True)})
        elif path == "/api/log/download":
            if not self._authed():
                self._json(401, {"error": "Log in first."})
                return
            query = dict(p.split("=", 1) for p in urlsplit(self.path).query.split("&") if "=" in p)
            which = query.get("which", "activity")
            if which == "drivers":
                tool, title, sources = "wifimon-drivers", "driver check", [("file", _JOBS["drivers"]["log"], "driver check")]
            elif which == "install":
                tool, title, sources = "wifimon-install", "install output", [("file", _JOBS["install"]["log"], "install output")]
            else:
                with _activity_lock:
                    mem = "\n".join(time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e["at"])) + "  " + str(e["level"]).upper() + "  " + str(e["msg"]) for e in _activity)
                tool, title = "wifimon", "activity log"
                sources = [("journal", "wifimon.service", "service"), ("fallback", mem, "in memory (last 100 events)")]
            name, data = log_collect(tool, "WifiMon " + APP_VERSION + " · " + title, sources)
            self._send(200, data, "text/plain; charset=utf-8", [("Content-Disposition", f'attachment; filename="{name}"')])
        elif path == "/api/log":
            if not self._authed():
                self._json(401, {"error": "Log in first."})
                return
            query = dict(p.split("=", 1) for p in urlsplit(self.path).query.split("&") if "=" in p)
            after = _to_int(query.get("after")) or 0
            self._json(200, _activity_since(max(0, after)))
        else:
            self._json(404, {"error": "Not found."})

    def _get_reports(self, path: str) -> None:
        if path == "/api/reports":
            self._json(200, {"reports": _reports_list(), "keep": REPORT_KEEP, "dir": REPORT_DIR})
            return
        query = dict(p.split("=", 1) for p in urlsplit(self.path).query.split("&") if "=" in p)
        name = urllib_unquote(query.get("name", ""))
        rpath = _report_path(name)
        if rpath is None or not os.path.isfile(rpath):
            self._json(404, {"error": "No such report."})
            return
        try:
            with open(rpath, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            self._json(500, {"error": "That report can't be read."})
            return
        if query.get("format") == "json":
            self._json(200, data)
            return
        extra = []
        if query.get("download") == "1":
            extra.append(("Content-Disposition", f'attachment; filename="wifimon-{name[:-5]}.txt"'))
        self._send(200, _report_text(data).encode("utf-8"), "text/plain; charset=utf-8", extra)

    def _client_path(self) -> Dict[str, object]:
        try:
            local = self.connection.getsockname()[0]
        except OSError:
            local = None
        with _status_lock:
            ipmap = dict(_status["slow"].get("ipmap") or {})
            wifi_names = {d.get("device") for d in (_status["slow"].get("devices") or [])}
            eth_names = {d.get("device") for d in (_status["slow"].get("eth") or [])}
        iface = ipmap.get(local) if local else None
        return {"local_ip": local, "via_iface": iface, "via_wifi": iface in wifi_names,
                "via_eth": iface in eth_names}

    def do_POST(self) -> None:
        self._refresh_cookie = None
        self._defer, self._deferred = False, None
        path = urlsplit(self.path).path
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0 or length > _MAX_BODY:
            self.close_connection = True
            self._json(413, {"error": "Request too large."})
            return
        raw = self.rfile.read(length) if length else b""

        if not self._csrf_ok():
            self._json(403, {"error": "Blocked: this request didn't come from the dashboard page."})
            return
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
        except (UnicodeDecodeError, ValueError):
            body = None
        if not isinstance(body, dict):
            self._json(400, {"error": "Bad request body."})
            return

        if path in _CONTROL_PATHS and not _control_gate(self):
            return
        if path == "/api/login":
            self._handle_login(body)
        elif path == "/api/logout":
            self._handle_logout()
        elif not self._authed():
            self._json(401, {"error": "Log in first."})
        elif path == "/api/service/restart":
            self._handle_restart(body)
        elif path == "/api/install/status":
            self._json(200, _install_status())
        elif path == "/api/install/start":
            _handle_install_start(self, body)
        elif path == "/api/install/reset":
            _handle_job_reset(self, body, "install")
        elif path == "/api/radio":
            self._handle_radio(body)
        elif path == "/api/device/disconnect":
            self._handle_disconnect(body)
        elif path == "/api/device/switch":
            self._handle_switch(body)
        elif path == "/api/device/mode":
            self._handle_devmode(body)
        elif path == "/api/device/forget":
            self._handle_devforget(body)
        elif path == "/api/change/keep":
            self._handle_keep(body)
        elif path == "/api/change/undo":
            self._handle_undo(body)
        elif path == "/api/scan":
            self._handle_scan(body)
        elif path == "/api/aim":
            self._json(200, _aim_public())
        elif path == "/api/band5":
            self._handle_band(body)
        elif path == "/api/band5/check":
            self._handle_band_check()
        elif path == "/api/lanscan/start":
            code, obj = _lanscan_start()
            self._json(code, obj)
        elif path == "/api/lanscan/status":
            self._json(200, _lanscan_public())
        elif path == "/api/drivers":
            self._json(200, _drv_public())
        elif path == "/api/drivers/status":
            self._json(200, _drvj_status())
        elif path == "/api/drivers/start":
            _handle_drivers_start(self, body)
        elif path == "/api/drivers/reset":
            _handle_job_reset(self, body, "drivers")
        elif path == "/api/network/connect":
            self._handle_net_connect(body)
        elif path == "/api/network/add":
            self._handle_net_add(body)
        elif path == "/api/network/delete":
            self._handle_net_delete(body)
        elif path == "/api/network/password":
            self._handle_net_password(body)
        elif path == "/api/network/move":
            self._handle_net_move(body)
        elif path == "/api/network/track":
            self._handle_net_track(body)
        elif path == "/api/network/untrack":
            self._handle_net_untrack(body)
        elif path == "/api/network/edit":
            self._handle_net_edit(body)
        elif path == "/api/network/reconnect":
            self._handle_reconnect(body)
        elif path == "/api/powersave":
            self._handle_powersave(body)
        elif path == "/api/country":
            self._handle_country(body)
        elif path == "/api/roaming":
            self._handle_roaming(body)
        elif path == "/api/hotspot/start":
            self._handle_hotspot_start(body)
        elif path == "/api/hotspot/stop":
            self._handle_hotspot_stop(body)
        elif path == "/api/network/options":
            self._handle_options(body)
        elif path == "/api/network/autojoin":
            self._handle_autojoin(body)
        elif path == "/api/reports/delete":
            self._handle_report_delete(body)
        elif path == "/api/reports/test":
            self._handle_report_test(body)
        elif path == "/api/settings":
            self._handle_settings(body)
        elif path == "/api/settings/reset":
            self._handle_settings_reset(body)
        elif path == "/api/watchdogs":
            self._handle_watchdogs(body)
        elif path == "/api/alerts":
            self._handle_alerts(body)
        elif path == "/api/alerts/test":
            self._handle_alerts_test(body)
        elif path == "/api/tunnel_guard":
            self._handle_tunnel_guard(body)
        elif path == "/api/tidy":
            self._handle_tidy(body)
        elif path == "/api/tidy/clean":
            self._handle_tidy_clean(body)
        elif path == "/api/netwait/fix":
            self._handle_netwait(body, True)
        elif path == "/api/netwait/undo":
            self._handle_netwait(body, False)
        else:
            self._json(404, {"error": "Not found."})

    def _handle_login(self, body: Dict[str, object]) -> None:
        ip = self.client_address[0]
        wait = _lockout_remaining(ip)
        if wait > 0:
            secs = int(wait) + 1
            self._json(429, {"error": f"Too many wrong passwords. Try again in {secs} s.",
                             "retry_after": secs}, [("Retry-After", str(secs))])
            return
        password = body.get("password")
        if not isinstance(password, str) or not password or len(password) > 1024:
            self._json(400, {"error": "Enter the root password."})
            return
        if _verify_root_password(password):
            _auth_record_success(ip)
            token, age = _issue_session()
            log.info("Dashboard login from %s", ip)
            self._json(200, {"ok": True}, [("Set-Cookie", _cookie_header(token, age))])
        else:
            _auth_record_failure(ip)
            log.warning("Failed dashboard login from %s", ip)
            self._json(401, {"error": "That password didn't work."})

    def _handle_logout(self) -> None:
        _revoke_all_sessions()
        self._json(200, {"ok": True}, [("Set-Cookie", _cookie_header("", 0))])

    def _handle_restart(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "Restart needs confirmation."})
            return
        if not os.environ.get("INVOCATION_ID"):
            self._json(409, {"error": "wifimon isn't running as a systemd service here, "
                                      "so it can't restart itself. Restart it from the terminal."})
            return
        run_bin, sctl = shutil.which("systemd-run"), shutil.which("systemctl")
        if not run_bin or not sctl:
            self._json(500, {"error": "systemd-run or systemctl not found."})
            return
        unit = f"wifimon-restart-{int(time.time())}"
        try:
            r = subprocess.run([run_bin, "--quiet", "--collect", f"--unit={unit}",
                                "--on-active=2", sctl, "restart", "wifimon.service"],
                               capture_output=True, text=True, timeout=10)
        except (subprocess.SubprocessError, OSError) as e:
            self._json(500, {"error": f"Restart failed: {e}"})
            return
        if r.returncode != 0:
            msg = _log_safe(r.stderr.strip()[:200]) or f"exit code {r.returncode}"
            log.warning("Dashboard restart failed: %s", msg)
            self._json(500, {"error": f"Restart failed: {msg}"})
            return
        log.info("Service restart requested from the dashboard by %s", self.client_address[0])
        self._json(200, {"ok": True, "message": "Restarting in about 2 seconds."})

    def _change_begin_checks(self, body: Dict[str, object], allow_hotspot: bool = False,
                             need_nm: bool = False) -> bool:
        if _hotspot_active() and not allow_hotspot:
            self._json(409, {"error": "The hotspot is on. Stop it first (Radio & device card)."})
            return False
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return False
        if need_nm and not _nm_on():
            self._json(409, {"error": "This needs NetworkManager (nmcli), which isn't running here."})
            return False
        if _wifi_backend() is None:
            self._json(409, {"error": "This needs NetworkManager (nmcli) or wpa_supplicant (wpa_cli), and neither is running here."})
            return False
        if not _action_lock.acquire(blocking=False):
            self._json(409, {"error": "Another change is running. Try again in a moment."})
            return False
        with _change_lock:
            busy = _pending is not None
        if busy:
            _action_lock.release()
            self._json(409, {"error": "A change is still waiting to be kept or undone. "
                                      "Finish that one first."})
            return False
        self._defer = True
        return True

    def _release_and_send(self, release: bool = True) -> None:
        if release:
            _action_lock.release()
        self._defer = False
        if self._deferred is not None:
            status, obj, extra = self._deferred
            self._deferred = None
            self._json(status, obj, extra)

    def _device_from_body(self, body: Dict[str, object], wired: bool = False) -> Optional[Dict[str, object]]:
        name = body.get("device")
        if not isinstance(name, str) or not _IFACE_RE.match(name):
            self._json(400, {"error": "Pick a WiFi or wired device." if wired else "Pick a WiFi device."})
            return None
        for d in (_net_devices() if wired else _wifi_devices()):
            if d["device"] == name:
                return d
        self._json(400, {"error": f"{name} isn't a {'WiFi or wired' if wired else 'WiFi'} device on this node."})
        return None

    def _change_result(self, p: Dict[str, object], ok: bool, msg: str, done_text: str,
                       guard: bool = True) -> None:
        _slow_refresh.set()
        if ok and not guard:
            _finish_change(p, "kept", True, "cannot cut this page off, so it stays set")
            self._json(200, {"ok": True, "message": done_text, "pending": None})
        elif ok:
            _arm_change(p)
            self._json(200, {"ok": True, "message": done_text, "pending": _pending_public()})
        else:
            _drop_change(p)
            self._json(500, {"error": f"That didn't work: {msg or 'the command failed'}"})

    def _handle_radio(self, body: Dict[str, object]) -> None:
        on = body.get("on")
        if not isinstance(on, bool):
            self._json(400, {"error": "Say whether to turn the radio on or off."})
            return
        if not self._change_begin_checks(body):
            return
        try:
            log.info("Dashboard: WiFi radio %s requested by %s", "on" if on else "off",
                     self.client_address[0])
            _grace_start("WiFi radio turned " + ("on" if on else "off") + " from the dashboard")
            if on:
                ok, msg = _radio_set(True)
                _slow_refresh.set()
                if ok:
                    self._json(200, {"ok": True, "message": "WiFi radio turned on."})
                else:
                    self._json(500, {"error": f"That didn't work: {msg or 'the command failed'}"})
                return
            profile = None
            for d in _wifi_devices():
                if d["device"] == INTERFACE:
                    profile = d["connection"]
            p = _begin_change("radio_off", "WiFi radio turned off",
                              {"radio_on": True, "reconnect": INTERFACE, "profile": profile})
            ok, msg = _radio_set(False)
            self._change_result(p, ok, msg, "WiFi radio turned off.")
        finally:
            self._release_and_send()

    def _handle_disconnect(self, body: Dict[str, object]) -> None:
        if not self._change_begin_checks(body):
            return
        try:
            dev = self._device_from_body(body)
            if dev is None:
                return
            if not _connected_state(dev["state"]):
                self._json(409, {"error": f"{dev['device']} isn't connected."})
                return
            if _dev_mode_of(dev.get("hw")) == "on":
                self._json(409, {"error": f"{dev['device']} is set to Keep on, so it would just rejoin. "
                                          "Set it to Auto or Keep off instead."})
                return
            name, profile = str(dev["device"]), dev["connection"]
            log.info("Dashboard: disconnect %s requested by %s", name, self.client_address[0])
            _grace_start(f"{name} disconnected from the dashboard")
            p = _begin_change("disconnect",
                              f"Disconnected {name}" + (f" from {profile}" if profile else ""),
                              {"reconnect": name, "profile": profile})
            ok, msg = _dev_disconnect(name)
            self._change_result(p, ok, msg, f"{name} disconnected.")
        finally:
            self._release_and_send()

    def _handle_switch(self, body: Dict[str, object]) -> None:
        if not self._change_begin_checks(body):
            return
        try:
            dev = self._device_from_body(body)
            if dev is None:
                return
            name = str(dev["device"])
            if name == INTERFACE:
                self._json(409, {"error": f"{name} is already the device in use."})
                return
            if _dev_mode_of(dev.get("hw")) == "off":
                self._json(409, {"error": f"{name} is set to Keep off. Set it to Auto or Keep on first."})
                return
            previous = INTERFACE
            was_connected = _connected_state(dev["state"])
            log.info("Dashboard: switch %s -> %s requested by %s", previous, name,
                     self.client_address[0])
            _grace_start(f"switching WiFi device to {name} from the dashboard")
            p = _begin_change("switch", f"Switched WiFi device from {previous} to {name}",
                              {"interface": previous,
                               "disconnect": None if was_connected else name})
            ok, msg = True, ""
            if not was_connected:
                ok, msg = _dev_connect(name)
            if ok:
                _set_interface(name)
            self._change_result(p, ok, msg, f"Now using {name}.")
        finally:
            self._release_and_send()

    def _handle_devmode(self, body: Dict[str, object]) -> None:
        mode = body.get("mode")
        if mode not in _DEV_MODES:
            self._json(400, {"error": "Pick Auto, Keep on or Keep off."})
            return
        if not self._change_begin_checks(body, need_nm=True):
            return
        try:
            dev = self._device_from_body(body, wired=True)
            if dev is None:
                return
            name, key = str(dev["device"]), dev.get("hw")
            wired = dev.get("kind") == "ethernet"
            word = _DEV_MODE_WORDS[str(mode)]
            if not key:
                self._json(409, {"error": f"Couldn't identify the {name} adapter."})
                return
            prev = _dev_mode_of(key)
            if prev == mode:
                self._json(200, {"ok": True, "message": f"{name} is already set to {word}."})
                return
            if not _nm_on():
                self._json(409, {"error": "Keep on and Keep off need NetworkManager. This node is not "
                                          "running NetworkManager, so the adapter's mode can't be changed here."})
                return
            if mode == "off" and name == INTERFACE and not wired:
                self._json(409, {"error": f"The watchdog is using {name}. Press \"Use this device\" on "
                                          "another adapter first, then set this one to Keep off."})
                return
            state = str(dev.get("state") or "")
            undo: Dict[str, object] = {"dev_mode": {"key": key, "name": name, "mode": prev}}
            if mode == "off" and _connected_state(state):
                undo["reconnect"] = name
                undo["profile"] = dev["connection"]
            log.info("Dashboard: %s set to %s by %s", name, word, self.client_address[0])
            _grace_start(f"{name} set to {word} from the dashboard")
            p = _begin_change("device_mode", f"{name} set to {word}", undo)
            ok, msg = _nmcli_ok(["device", "set", name, "autoconnect", "no" if mode == "off" else "yes"])
            if ok and mode == "off" and state.startswith("connect"):
                ok, msg = _nmcli_ok(["device", "disconnect", name])
            if ok:
                _set_dev_mode(key, name, str(mode))
                _devmode_applied.add(key)
            else:
                _nmcli_ok(["device", "set", name, "autoconnect", "no" if prev == "off" else "yes"])
            done = f"{name} set to {word}."
            if mode == "on" and wired and not _connected_state(state):
                done += " wifimon will bring it up in a few seconds if a cable is plugged in."
            elif mode == "on" and wired:
                done += " wifimon will bring it up again if it drops."
            elif mode == "on" and name != INTERFACE and not _connected_state(state):
                done += " wifimon will join it to a saved network in a few seconds."
            elif mode == "on" and name == INTERFACE:
                done += " The watchdog already reconnects this adapter; NetworkManager may now rejoin it too."
            self._change_result(p, ok, msg, done, guard=mode == "off" and state.startswith("connect"))
        finally:
            self._release_and_send()

    def _handle_devforget(self, body: Dict[str, object]) -> None:
        key = body.get("key")
        if not isinstance(key, str) or not _DEV_KEY_RE.match(key):
            self._json(400, {"error": "Pick an adapter."})
            return
        with _devmode_lock:
            m = dict(_dev_modes[key]) if key in _dev_modes else None
        if m is None:
            self._json(409, {"error": "That adapter has no saved setting."})
            return
        if any(d.get("hw") == key for d in _net_devices()):
            self._json(409, {"error": f"{m['name']} is plugged in. Set it to Auto instead."})
            return
        _set_dev_mode(key, m["name"], "auto")
        log.info("Dashboard: forgot the %s setting for unplugged adapter %s (was %s) -- by %s",
                 _DEV_MODE_WORDS[m["mode"]], key, m["name"], self.client_address[0])
        _slow_refresh.set()
        self._json(200, {"ok": True, "message": f"Forgot the setting for {m['name']} ({key})."})

    def _handle_keep(self, body: Dict[str, object]) -> None:
        change_id = body.get("id")
        with _change_lock:
            p = _pending
            if p is None or p.get("id") != change_id:
                self._json(409, {"error": "No matching change is waiting."})
                return
            wait = float(p["keep_after"]) - time.monotonic()
        if wait > 0:
            self._json(409, {"error": "Too soon to confirm.",
                             "wait": None if wait == float("inf") else round(wait, 1)})
            return
        _finish_change(p, "kept", True, f"confirmed by the dashboard from {self.client_address[0]}")
        self._json(200, {"ok": True, "message": f"Change kept: {p['desc']}."})

    def _saved_row(self, ssid: object) -> Optional[Dict[str, object]]:
        if not isinstance(ssid, str) or not ssid:
            self._json(400, {"error": "Pick a network."})
            return None
        with _status_lock:
            slow = dict(_status["slow"])
        slow["profiles"] = _nm_wifi_profiles()
        for row in _saved_public(slow, None)["networks"]:
            if row["ssid"] == ssid:
                return row
        self._json(404, {"error": f"{ssid} isn't a saved network."})
        return None

    def _in_use_ssid(self) -> Optional[str]:
        return _nmcli_active_ap().get("nm_ssid") or _current_ssid()

    def _handle_scan(self, body: Dict[str, object]) -> None:
        backend = _wifi_backend()
        if backend is None:
            self._json(409, {"error": "Scanning needs NetworkManager (nmcli) or wpa_supplicant (wpa_cli)."})
            return
        if not _action_lock.acquire(blocking=False):
            self._json(409, {"error": "Busy with another change. Try again in a moment."})
            return
        try:
            if backend == "nmcli":
                ok, msg = _nmcli_ok(["device", "wifi", "rescan", "ifname", INTERFACE], timeout=15)
            else:
                ok, msg = _wpa_cli_ok(["scan"])
        finally:
            _action_lock.release()
        _slow_refresh.set()
        if ok:
            self._json(200, {"ok": True, "message": "Scanning. The list updates in a few seconds."})
        else:
            self._json(500, {"error": f"Scan didn't start: {msg or backend + ' failed'}"})

    def _handle_net_connect(self, body: Dict[str, object]) -> None:
        if not self._change_begin_checks(body):
            return
        started = False
        try:
            row = self._saved_row(body.get("ssid"))
            if row is None:
                return
            if row["ssid"] == self._in_use_ssid():
                self._json(409, {"error": f"Already connected to {row['ssid']}."})
                return
            job = _start_connect_job(str(row["ssid"]))
            started = True
            self._json(202, {"ok": True, "message": f"Connecting to {row['ssid']}…", "job": job["id"]})
        finally:
            self._release_and_send(release=not started)

    def _handle_net_add(self, body: Dict[str, object]) -> None:
        net, err = _check_new_network(body)
        if net is None:
            self._json(400, {"error": err})
            return
        connect = body.get("connect") is True
        if not self._change_begin_checks({"confirm": True} if not connect else body,
                                         allow_hotspot=not connect, need_nm=True):
            return
        started = False
        try:
            ssid = str(net["ssid"])
            with _status_lock:
                slow = dict(_status["slow"])
            slow["profiles"] = _nm_wifi_profiles()
            if any(r["ssid"] == ssid for r in _saved_public(slow, None)["networks"]):
                self._json(409, {"error": f"{ssid} is already saved. Use Connect, or delete it first."})
                return
            ok, result = _nm_add_profile(ssid, str(net["security"]), str(net["password"]),
                                         bool(net["hidden"]), real_mac=body.get("real_mac") is True)
            if not ok:
                self._json(500, {"error": f"Couldn't save {ssid}: {result}"})
                return
            with _conf_lock:
                nets = _conf_networks()
                nets.append({"ssid": ssid, "psk": net["password"],
                             "priority": max((int(n["priority"]) for n in nets), default=0) + 1,
                             "status": "unverified", "hidden": net["hidden"],
                             "security": {"open": "Open", "wpa2": "WPA2", "wpa3": "WPA3"}[str(net["security"])]})
                save_wifi_networks(nets, quiet=True)
            _mark_networks_changed()
            _slow_refresh.set()
            log.info("Dashboard: saved network %s (%s) from %s", ssid, net["security"],
                     self.client_address[0])
            if not connect:
                self._json(200, {"ok": True, "message": f"Saved {ssid}."})
                return
            job = _start_connect_job(ssid)
            started = True
            self._json(202, {"ok": True, "message": f"Saved {ssid}. Connecting…", "job": job["id"]})
        finally:
            self._release_and_send(release=not started)

    def _handle_net_delete(self, body: Dict[str, object]) -> None:
        if not self._change_begin_checks(body):
            return
        try:
            row = self._saved_row(body.get("ssid"))
            if row is None:
                return
            ssid = str(row["ssid"])
            if ssid == self._in_use_ssid():
                self._json(409, {"error": f"{ssid} is in use. Connect to another network first."})
                return
            problems = []
            for prof in _profiles_for(ssid):
                ok, msg = _nmcli_ok(["connection", "delete", "uuid", str(prof["uuid"])])
                if not ok:
                    problems.append(msg)
            with _conf_lock:
                nets = _conf_networks()
                kept = [n for n in nets if n["ssid"] != ssid]
                if len(kept) != len(nets):
                    save_wifi_networks(kept, quiet=True)
                    _mark_networks_changed()
            _slow_refresh.set()
            log.info("Dashboard: deleted network %s (from %s)", ssid, self.client_address[0])
            if problems:
                self._json(500, {"error": f"Deleted with problems: {'; '.join(problems)}"})
            else:
                self._json(200, {"ok": True, "message": f"Deleted {ssid}."})
        finally:
            self._release_and_send()

    def _handle_net_password(self, body: Dict[str, object]) -> None:
        ip = self.client_address[0]
        wait = _lockout_remaining(ip)
        if wait > 0:
            secs = int(wait) + 1
            self._json(429, {"error": f"Too many wrong passwords. Try again in {secs} s."},
                       [("Retry-After", str(secs))])
            return
        login_pw = body.get("password")
        if not isinstance(login_pw, str) or not login_pw or len(login_pw) > 1024:
            self._json(400, {"error": "Enter the root password."})
            return
        if not _verify_root_password(login_pw):
            _auth_record_failure(ip)
            log.warning("Failed password check for Show password from %s", ip)
            self._json(401, {"error": "That password didn't work."})
            return
        _auth_record_success(ip)
        row = self._saved_row(body.get("ssid"))
        if row is None:
            return
        ssid = str(row["ssid"])
        secret = _nm_secret(ssid)
        if not secret:
            conf = next((n for n in _conf_networks() if n["ssid"] == ssid), None)
            secret = str(conf.get("psk") or "") if conf else ""
        log.info("Dashboard: password for %s shown to %s", ssid, ip)
        if not secret:
            self._json(404, {"error": f"No password is saved for {ssid}."})
            return
        self._json(200, {"ok": True, "ssid": ssid, "password": secret})

    def _handle_net_move(self, body: Dict[str, object]) -> None:
        ssid, direction = body.get("ssid"), body.get("dir")
        if not isinstance(ssid, str) or direction not in ("up", "down"):
            self._json(400, {"error": "Pick a network and a direction."})
            return
        err = _move_network(ssid, str(direction))
        _slow_refresh.set()
        if err:
            self._json(409, {"error": err})
        else:
            self._json(200, {"ok": True})

    def _handle_net_track(self, body: Dict[str, object]) -> None:
        if not _nm_on():
            self._json(409, {"error": "This needs NetworkManager (nmcli)."})
            return
        if body.get("all") is True:
            conf = {str(n["ssid"]) for n in _conf_networks()}
            wanted = sorted({str(p["ssid"]) for p in _nm_wifi_profiles()} - conf, key=str.lower)
        elif isinstance(body.get("ssid"), str):
            wanted = [str(body["ssid"])]
        else:
            self._json(400, {"error": "Pick a network."})
            return
        added = _track_networks(wanted)
        _slow_refresh.set()
        if added:
            log.info("Dashboard: added to reconnect list: %s", ", ".join(added))
            self._json(200, {"ok": True, "message": "Added to the reconnect list: " + ", ".join(added) + "."})
        else:
            self._json(409, {"error": "Nothing to add."})

    def _handle_net_untrack(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return
        ssid = body.get("ssid")
        if not isinstance(ssid, str) or not _profiles_for(ssid):
            self._json(409, {"error": "Only networks NetworkManager also has can be taken off the "
                                      "list. Use Delete instead."})
            return
        with _conf_lock:
            nets = _conf_networks()
            kept = [n for n in nets if n["ssid"] != ssid]
            if len(kept) != len(nets):
                for i, n in enumerate(kept, start=1):
                    n["priority"] = i
                save_wifi_networks(kept, quiet=True)
        if len(kept) == len(nets):
            self._json(409, {"error": f"{ssid} isn't in the reconnect list."})
            return
        _mark_networks_changed()
        _slow_refresh.set()
        log.info("Dashboard: %s taken off the reconnect list", ssid)
        self._json(200, {"ok": True, "message": f"{ssid} taken off the reconnect list."})

    def _handle_net_edit(self, body: Dict[str, object]) -> None:
        if not self._change_begin_checks(body, need_nm=True):
            return
        try:
            row = self._saved_row(body.get("ssid"))
            if row is None:
                return
            ssid = str(row["ssid"])
            if ssid == self._in_use_ssid():
                self._json(409, {"error": f"{ssid} is in use. Connect to another network before editing it."})
                return
            if row.get("security") and row["security"] not in _SECURITY_FROM_LABEL:
                self._json(409, {"error": f"{row['security']} networks can't be edited here."})
                return
            security = body.get("security")
            password = body.get("password") or ""
            if security in ("wpa2", "wpa3") and not password:
                password = _nm_secret(ssid) or next(
                    (str(n.get("psk") or "") for n in _conf_networks() if n["ssid"] == ssid), "")
                if not password:
                    self._json(400, {"error": "No saved password to keep. Enter the password."})
                    return
            net, err = _check_new_network({"ssid": ssid, "security": security,
                                           "password": password, "hidden": body.get("hidden") is True})
            if net is None:
                self._json(400, {"error": err})
                return
            old = _profiles_for(ssid)
            autoconnect = all(p.get("autoconnect", True) for p in old) if old else True
            ps_choice = body.get("powersave")
            if ps_choice == "off":
                powersave: Optional[int] = 2
            elif ps_choice == "default":
                powersave = None
            else:
                kept = [p.get("powersave") for p in old if p.get("powersave")]
                powersave = kept[0] if kept else None
            if row.get("in_nm") or not row.get("in_conf"):
                ok, result = _nm_add_profile(ssid, str(net["security"]), str(net["password"]),
                                             bool(net["hidden"]), autoconnect=autoconnect,
                                             powersave=powersave)
                if not ok:
                    self._json(500, {"error": f"Couldn't save the change: {result}"})
                    return
            problems = []
            if old and (row.get("in_nm") or not row.get("in_conf")):
                problems += _copy_nm_options(old[0], result)
            for prof in old:
                ok, msg = _nmcli_ok(["connection", "delete", "uuid", str(prof["uuid"])])
                if not ok:
                    problems.append(msg)
            with _conf_lock:
                nets = _conf_networks()
                changed = False
                for n in nets:
                    if n["ssid"] == ssid:
                        n.update(psk=net["password"], hidden=net["hidden"], status="unverified",
                                 security={"open": "Open", "wpa2": "WPA2", "wpa3": "WPA3"}[str(net["security"])])
                        changed = True
                if changed:
                    save_wifi_networks(nets, quiet=True)
            _mark_networks_changed()
            _slow_refresh.set()
            log.info("Dashboard: edited network %s (from %s)", ssid, self.client_address[0])
            if problems:
                self._json(500, {"error": "Saved, but the old profile couldn't be removed: " + "; ".join(problems)})
            else:
                self._json(200, {"ok": True, "message": f"Saved changes to {ssid}."})
        finally:
            self._release_and_send()

    def _handle_roaming(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return
        off = body.get("off")
        if not isinstance(off, bool):
            self._json(400, {"error": "Bad roaming request."})
            return
        st = _roam_state()
        if st["driver"] != "brcmfmac":
            self._json(409, {"error": "This only applies to the Pi's built-in Broadcom WiFi (brcmfmac driver)."})
            return
        current = _read_text(ROAM_MODPROBE)
        try:
            if off:
                _write_if_changed(ROAM_MODPROBE, "# Written by wifimon (Stop chip roaming). Used at boot.\n"
                                                 "options brcmfmac roamoff=1\n")
            elif current is not None:
                if not current.startswith("# Written by wifimon"):
                    self._json(409, {"error": f"{ROAM_MODPROBE} wasn't written by wifimon, so it was left alone."})
                    return
                os.remove(ROAM_MODPROBE)
        except OSError as e:
            self._json(500, {"error": f"Couldn't update {ROAM_MODPROBE}: {e}"})
            return
        _slow_refresh.set()
        log.info("Dashboard: chip roaming set to %s after the next reboot by %s",
                 "off" if off else "on", self.client_address[0])
        now_same = st["roam_off_now"] is off
        msg = ("Saved. " + ("Chip roaming is already " + ("off" if off else "on") + " now." if now_same
                            else "It takes effect after the next reboot."))
        self._json(200, {"ok": True, "message": msg})

    def _handle_country(self, body: Dict[str, object]) -> None:
        code = body.get("code")
        if not isinstance(code, str) or code.upper() not in COUNTRIES:
            self._json(400, {"error": "Pick a country from the list."})
            return
        code = code.upper()
        if not shutil.which("iw") and not shutil.which("raspi-config"):
            self._json(409, {"error": "Setting the country needs iw or raspi-config."})
            return
        before = _reg_country() or "00"
        if before == code:
            self._json(200, {"ok": True, "message": f"The country code is already {code}."})
            return
        if not self._change_begin_checks(body):
            return
        try:
            log.info("Dashboard: WiFi country %s -> %s requested by %s", before, code, self.client_address[0])
            _grace_start(f"setting the WiFi country to {code} from the dashboard")
            p = _begin_change("country", f"WiFi country code set to {code} (was {before})",
                              {"country": before})
            ok, msg, now = _country_apply(code)
            if ok and now != code:
                note = f"Set to {code}, but the node still reports {now or 'no code'}. A reboot may be needed."
            else:
                note = f"WiFi country code set to {code} ({COUNTRIES[code]})."
            _slow_refresh.set()
            self._change_result(p, ok, msg, note)
        finally:
            self._release_and_send()

    def _handle_hotspot_start(self, body: Dict[str, object]) -> None:
        ready, why = _hotspot_ready()
        if not ready:
            self._json(409, {"error": why})
            return
        ssid, password, minutes = body.get("name"), body.get("password"), body.get("minutes")
        if not isinstance(ssid, str) or not ssid or len(ssid.encode("utf-8")) > 32 \
                or _SSID_BAD_RE.search(ssid) or ssid != ssid.strip():
            self._json(400, {"error": "Hotspot names are 1 to 32 characters, no control characters or edge spaces."})
            return
        if not isinstance(password, str) or not (8 <= len(password) <= 63) \
                or not all(" " <= c <= "~" for c in password):
            self._json(400, {"error": "The hotspot password must be 8 to 63 ordinary characters."})
            return
        if isinstance(minutes, bool) or not isinstance(minutes, int) or not 5 <= minutes <= 240:
            self._json(400, {"error": "Auto-stop must be 5 to 240 minutes."})
            return
        if _hotspot_active():
            self._json(409, {"error": "The hotspot is already on."})
            return
        if not self._change_begin_checks(body):
            return
        started_job = False
        try:
            if not _nm_on():
                self._json(409, {"error": "The hotspot needs NetworkManager (nmcli)."})
                return
            previous = self._in_use_ssid()
            ok, result = _hotspot_keyfile(ssid, password)
            if not ok:
                self._json(500, {"error": f"Couldn't set up the hotspot: {result}"})
                return
            token = secrets.token_hex(6)
            with _hotspot_lock:
                _hotspot.update(active=True, token=token, uuid=result, ssid=ssid, previous=previous,
                                minutes=minutes, stop_at=time.monotonic() + minutes * 60, address=None)
            _hotspot_persist()
            log.info("Dashboard: hotspot %s starting (auto-stop %d min, was on %s) by %s",
                     ssid, minutes, previous or "nothing", self.client_address[0])
            ok, msg = _nmcli_ok(["--wait", str(WM_CONNECT_WAIT), "connection", "up", "uuid", result,
                                 "ifname", INTERFACE], timeout=WM_CONNECT_WAIT + 15)
            if not ok:
                log.warning("Hotspot didn't start: %s", msg)
                started_job = True
                note = _hotspot_stop(None, "failed to start")
                self._json(500, {"error": f"The hotspot didn't start: {msg or 'nmcli failed'}. {note}"})
                return
            addr = _ip4_address().get("ip4") or "10.42.0.1"
            with _hotspot_lock:
                _hotspot["address"] = addr
            threading.Thread(target=_hotspot_timer, args=(token,), name="hotspot-timer", daemon=True).start()
            _slow_refresh.set()
            self._json(200, {"ok": True, "message": f"Hotspot {ssid} is on. Join it and open http://{addr}:{HTTP_PORT}",
                             "url": f"http://{addr}:{HTTP_PORT}"})
        finally:
            self._release_and_send(release=not started_job)

    def _handle_hotspot_stop(self, body: Dict[str, object]) -> None:
        if not _hotspot_active():
            self._json(409, {"error": "The hotspot isn't on."})
            return
        connect_to = body.get("connect_to")
        if connect_to is not None and not isinstance(connect_to, str):
            self._json(400, {"error": "Bad network name."})
            return
        if not self._change_begin_checks(body, allow_hotspot=True):
            return
        log.info("Dashboard: hotspot stop requested by %s", self.client_address[0])
        msg = _hotspot_stop(connect_to or None, "stopped from the dashboard")
        self._json(202, {"ok": True, "message": msg})
        self._release_and_send(release=False)

    def _handle_options(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return
        ssid = body.get("ssid")
        profs = _profiles_for(ssid) if isinstance(ssid, str) else []
        if not profs:
            self._json(409, {"error": "Options need a NetworkManager profile for that network."})
            return
        props, err = _options_props(body)
        if props is None:
            self._json(400, {"error": err})
            return
        changes = {str(p["uuid"]): _changed_options(p, props) for p in profs}
        changes = {u: c for u, c in changes.items() if c}
        if not changes:
            self._json(200, {"ok": True, "message": "Nothing changed."})
            return
        old = {u: {k: _norm_opt(k, next(p for p in profs if p["uuid"] == u).get(k)) for k in c}
               for u, c in changes.items()}
        in_use = ssid == self._in_use_ssid()
        if not in_use:
            problems = []
            for u, c in changes.items():
                args = ["connection", "modify", "uuid", u]
                for k, v in c.items():
                    args += [k, v]
                ok, msg = _nmcli_ok(args)
                if not ok:
                    problems.append(msg)
            _slow_refresh.set()
            log.info("Dashboard: options for %s changed by %s", ssid, self.client_address[0])
            if problems:
                self._json(500, {"error": "Couldn't save: " + "; ".join(problems)})
            else:
                self._json(200, {"ok": True, "message": f"Options saved for {ssid}. They apply the next time it connects."})
            return
        if not self._change_begin_checks(body):
            return
        try:
            active = _nm_active_uuid() or next(iter(changes))
            new_ip = props["ipv4.addresses"].split("/")[0] if props["ipv4.method"] == "manual" else ""
            open_url = f"http://{new_ip}:{HTTP_PORT}" if new_ip else ""
            _grace_start(f"changing options for {ssid} from the dashboard")
            p = _begin_change("options", f"New options for {ssid}" + (f" (fixed address {new_ip})" if new_ip else ""),
                              {"nm_restore": {"props": old, "activate": active}})
            with _change_lock:
                p["undo_secs"] = _OPTIONS_UNDO_SECS
                p["open_url"] = open_url or None
            problems = []
            for u, c in changes.items():
                args = ["connection", "modify", "uuid", u]
                for k, v in c.items():
                    args += [k, v]
                ok, msg = _nmcli_ok(args)
                if not ok:
                    problems.append(msg)
            ok, msg = (False, "; ".join(problems)) if problems else _nmcli_ok(
                ["--wait", str(WM_CONNECT_WAIT), "connection", "up", "uuid", active, "ifname", INTERFACE],
                timeout=WM_CONNECT_WAIT + 15)
            if not ok:
                _apply_undo(p["undo"])
                _drop_change(p)
                _slow_refresh.set()
                self._json(500, {"error": f"That didn't work, so the old options were put back: {msg}"})
                return
            log.info("Dashboard: options for %s (in use) changed by %s", ssid, self.client_address[0])
            self._change_result(p, True, "", "Options applied." + (
                f" If this page stops updating, open {open_url} (or http://{socket.gethostname()}.local:{HTTP_PORT}) "
                f"and log in within 2 minutes, or the old options come back." if open_url else ""))
        finally:
            self._release_and_send()

    def _handle_reconnect(self, body: Dict[str, object]) -> None:
        if not self._change_begin_checks(body):
            return
        started = False
        try:
            ssid = self._in_use_ssid()
            if not ssid:
                self._json(409, {"error": "Not connected to a network right now."})
                return
            if not _profiles_for(ssid) and not any(n["ssid"] == ssid for n in _conf_networks()):
                self._json(409, {"error": f"{ssid} isn't saved, so it can't be reconnected from here."})
                return
            log.info("Dashboard: reconnect to %s requested by %s", ssid, self.client_address[0])
            job = _start_connect_job(ssid, kind="reconnect")
            started = True
            self._json(202, {"ok": True, "message": f"Reconnecting to {ssid}…", "job": job["id"]})
        finally:
            self._release_and_send(release=not started)

    def _handle_powersave(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return
        if not _nm_on():
            self._json(409, {"error": "This needs NetworkManager (nmcli)."})
            return
        scope, value = body.get("scope"), body.get("value", "off")
        if value not in ("off", "default") or scope not in ("current", "all", "ssid"):
            self._json(400, {"error": "Bad power-save request."})
            return
        profiles = _nm_wifi_profiles()
        in_use = self._in_use_ssid()
        if scope == "current":
            targets = [p for p in profiles if p["ssid"] == in_use]
            what = str(in_use or "the network in use")
        elif scope == "ssid":
            targets = [p for p in profiles if p["ssid"] == body.get("ssid")]
            what = str(body.get("ssid"))
        else:
            targets = profiles
            what = "all saved networks"
        if not targets:
            self._json(409, {"error": f"No NetworkManager profile found for {what}."})
            return
        code = 2 if value == "off" else 0
        problems, changed = [], 0
        for p in targets:
            if (p.get("powersave") or 0) == code:
                continue
            ok, msg = _nmcli_ok(["connection", "modify", "uuid", str(p["uuid"]),
                                 "802-11-wireless.powersave", str(code)])
            if ok:
                changed += 1
            else:
                problems.append(msg)
        now = value == "off" and any(p["ssid"] == in_use for p in targets) and _iw_power_save_off()
        _slow_refresh.set()
        log.info("Dashboard: power save %s for %s (%d profile(s) changed) by %s",
                 value, what, changed, self.client_address[0])
        if problems:
            self._json(500, {"error": "Some networks couldn't be changed: " + "; ".join(problems)})
            return
        if value == "off":
            msg = f"Power save is off for {what}" + (", starting now." if now else
                                                     ". It takes effect the next time it connects.")
        else:
            msg = f"Power save is back to the default for {what}. It takes effect the next time it connects."
        self._json(200, {"ok": True, "message": msg})

    def _handle_autojoin(self, body: Dict[str, object]) -> None:
        ssid, on = body.get("ssid"), body.get("on")
        if not isinstance(ssid, str) or not isinstance(on, bool):
            self._json(400, {"error": "Pick a network and on or off."})
            return
        profs = _profiles_for(ssid)
        if not profs:
            self._json(409, {"error": f"Auto-join needs a NetworkManager profile, and {ssid} has none."})
            return
        problems = []
        for p in profs:
            if bool(p.get("autoconnect", True)) == on:
                continue
            ok, msg = _nmcli_ok(["connection", "modify", "uuid", str(p["uuid"]),
                                 "connection.autoconnect", "yes" if on else "no"])
            if not ok:
                problems.append(msg)
        _slow_refresh.set()
        log.info("Dashboard: auto-join %s for %s by %s", "on" if on else "off", ssid,
                 self.client_address[0])
        if problems:
            self._json(500, {"error": "Couldn't change auto-join: " + "; ".join(problems)})
        elif on:
            self._json(200, {"ok": True, "message": f"Auto-join is on for {ssid}."})
        else:
            self._json(200, {"ok": True, "message": f"Auto-join is off for {ssid}. The node won't join it by "
                                                    "itself; Connect still works."})

    def _handle_report_delete(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return
        rpath = _report_path(body.get("name"))
        if rpath is None or not os.path.isfile(rpath):
            self._json(404, {"error": "No such report."})
            return
        with _report_lock:
            os.remove(rpath)
        log.info("Dashboard: report %s deleted by %s", body.get("name"), self.client_address[0])
        self._json(200, {"ok": True, "message": "Report deleted."})

    def _handle_report_test(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This needs confirmation."})
            return
        report = _build_report("test", "test", "Test report saved from the dashboard (nothing shut down)")
        report["diagnostics"] = _diagnostics(10.0)
        try:
            name = _save_report(report)
        except OSError as e:
            self._json(500, {"error": f"Couldn't save the report: {e}"})
            return
        log.info("Dashboard: test report %s saved by %s", name, self.client_address[0])
        self._json(200, {"ok": True, "message": "Test report saved.", "name": name})

    def _handle_settings(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return
        values, err = _validate_settings(body.get("values"))
        if values is None:
            self._json(400, {"error": err})
            return
        before = _settings_current()
        note = _apply_settings(values)
        changes = [f"{k} {before[k]} -> {v}" for k, v in values.items() if before[k] != v]
        log.info("Dashboard: watchdog settings changed by %s: %s", self.client_address[0],
                 _log_safe(", ".join(changes) or "no change"))
        self._json(200, {"ok": True, "message": "Watchdog settings saved." + (f" {note}" if note else ""),
                         "settings": _settings_public()})

    def _handle_watchdogs(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return
        wifi, voltage = body.get("wifi"), body.get("voltage")
        if (wifi is None and voltage is None) or any(
                v is not None and not isinstance(v, bool) for v in (wifi, voltage)):
            self._json(400, {"error": "Say which watchdog to turn on or off."})
            return
        _set_watchdogs(wifi=wifi, voltage=voltage)
        now = _watchdogs_public()
        log.info("Dashboard: watchdogs set by %s: WiFi %s, voltage %s", self.client_address[0],
                 "on" if now["wifi"] else "off", "on" if now["voltage"] else "off")
        msg = "WiFi watchdog {}, voltage watchdog {}.".format(
            "on" if now["wifi"] else "off", "on" if now["voltage"] else "off")
        self._json(200, {"ok": True, "message": msg, "watchdogs": now})

    def _handle_band(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return
        on, at, net = body.get("on"), body.get("at"), body.get("net")
        if on is None and at is None and net is None:
            self._json(400, {"error": "Say what to change."})
            return
        if (on is not None and not isinstance(on, bool)) or isinstance(at, bool) or \
                (at is not None and at not in _BAND_LEVELS) or (net is not None and not isinstance(net, str)):
            self._json(400, {"error": "Bad 5 GHz setting."})
            return
        if net and not _profiles_for(net):
            self._json(409, {"error": f"{net} has no NetworkManager profile. Save it first."})
            return
        public = _band_public()
        if on and not public["available"]:
            self._json(409, {"error": public["why"]})
            return
        was = dict(_band_cfg)
        _band_save(**{k: v for k, v in (("on", on), ("at", at), ("net", net)) if v is not None})
        if _band_cfg != was:
            _band.update(hits=0, due=0.0)
            if _band["state"] == "idle":
                _band["note"] = ""
        log.info("Dashboard: move to 5 GHz %s by %s (at %s dBm, network %s)", "on" if _band_cfg["on"] else "off",
                 self.client_address[0], _band_cfg["at"], _band_cfg["net"] or "same name")
        _band_wake.set()
        self._json(200, {"ok": True, "message": "Moving to 5 GHz is " + ("on." if _band_cfg["on"] else "off."),
                         "band5": _band_public()})

    def _handle_band_check(self) -> None:
        public = _band_public()
        if not public["available"]:
            self._json(409, {"error": public["why"]})
            return
        if public["state"] in ("try", "back"):
            self._json(409, {"error": "It is changing bands right now. Try again in a minute."})
            return
        if not _band_free():
            self._json(409, {"error": "Another change is running, or the antenna is being aimed. Try again in a minute."})
            return
        _band_ask.set()
        _band_wake.set()
        self._json(200, {"ok": True, "message": "Listening for 5 GHz. It takes about 10 seconds."})

    def _handle_alerts(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return
        cfg, err = _alerts_validate(body.get("values"))
        if cfg is None:
            self._json(400, {"error": err})
            return
        try:
            _alerts_save(cfg)
        except OSError as e:
            self._json(500, {"error": f"Couldn't save the alert settings: {e}"})
            return
        log.info("Dashboard: alerts %s by %s (%s)", "on" if cfg["enabled"] else "off",
                 self.client_address[0], cfg["kind"])
        self._json(200, {"ok": True, "message": "Alert settings saved." + ("" if cfg["enabled"] else " Alerts are off."),
                         "alerts": _alerts_public()})

    def _handle_tunnel_guard(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return
        cfg, err = _tg_validate(body.get("values"))
        if cfg is None:
            self._json(400, {"error": err})
            return
        try:
            _durable_write(TG_FILE, json.dumps(cfg, sort_keys=True).encode("utf-8"))
            _section_save("tunnel_guard", cfg)
        except OSError as e:
            self._json(500, {"error": f"Couldn't save the tunnel watchdog settings: {e}"})
            return
        log.info("Dashboard: tunnel watchdog %s by %s (%d checks, DVSwitch restart %s, wait %d s)",
                 "on" if cfg["enabled"] else "off", self.client_address[0], cfg["bad_checks"],
                 "on" if cfg["restart_dv"] else "off", cfg["boot_delay"])
        self._json(200, {"ok": True, "message": "Tunnel watchdog " + ("on." if cfg["enabled"] else "off."),
                         "tunnel_guard": _tg_public()})

    def _handle_tidy(self, body: Dict[str, object]) -> None:
        self._json(200, {"ok": True, "profiles": _nm_tidy_scan(), "netwait": _netwait_scan()})

    def _handle_tidy_clean(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return
        names = body.get("names")
        if not isinstance(names, list) or not names or len(names) > 500 or \
                not all(isinstance(n, str) and 0 < len(n) <= 255 for n in names):
            self._json(400, {"error": "Say which files to remove."})
            return
        removed, problems = _nm_tidy_clean(names)
        log.info("Dashboard: %d NetworkManager file(s) tidied away by %s", removed, self.client_address[0])
        payload = {"profiles": _nm_tidy_scan(), "netwait": _netwait_scan()}
        if problems:
            self._json(500, dict(payload, error=f"Removed {removed}; some couldn't be removed: " + "; ".join(problems)))
        elif not removed:
            self._json(409, dict(payload, error="Nothing was removed: the list changed. Check again."))
        else:
            self._json(200, dict(payload, ok=True, message=f"Removed {removed} file(s) and reloaded NetworkManager."))

    def _handle_netwait(self, body: Dict[str, object], fix: bool) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return
        ok, msg = _netwait_fix() if fix else _netwait_undo()
        log.info("Dashboard: systemd-networkd %s by %s: %s", "turned off" if fix else "turned back on",
                 self.client_address[0], msg)
        payload = {"profiles": _nm_tidy_scan(), "netwait": _netwait_scan()}
        if ok:
            self._json(200, dict(payload, ok=True, message=msg))
        else:
            self._json(409, dict(payload, error=msg))

    def _handle_alerts_test(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This needs confirmation."})
            return
        if not _alerts_cfg()["url"]:
            self._json(400, {"error": "Save an address first."})
            return
        ok, err = alert("test", "Test alert", "This is a test alert from wifimon. Alerts reach you.",
                        level="ok", send_now=True, force=True)
        log.info("Dashboard: test alert by %s: %s", self.client_address[0], "sent" if ok else err)
        if ok:
            self._json(200, {"ok": True, "message": "Test alert sent."})
        else:
            self._json(502, {"error": f"The test alert didn't go through: {err}"})

    def _handle_settings_reset(self, body: Dict[str, object]) -> None:
        if body.get("confirm") is not True:
            self._json(400, {"error": "This change needs confirmation."})
            return
        note = _apply_settings(dict(_SETTING_DEFAULTS))
        log.info("Dashboard: watchdog settings reset to defaults by %s", self.client_address[0])
        self._json(200, {"ok": True, "message": "Watchdog settings reset to defaults." + (f" {note}" if note else ""),
                         "settings": _settings_public()})

    def _handle_undo(self, body: Dict[str, object]) -> None:
        change_id = body.get("id")
        if not isinstance(change_id, str) or not _undo_change(change_id, "undone from the dashboard", by="user"):
            self._json(409, {"error": "No matching change is waiting."})
            return
        with _change_lock:
            last = dict(_last_result) if _last_result else {}
        if last.get("ok"):
            self._json(200, {"ok": True, "message": f"Undone: {last.get('desc')}."})
        else:
            self._json(500, {"error": f"Undo had problems: {last.get('message')}"})

class _Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = True
    request_queue_size = 16

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self._per_ip: Dict[str, int] = {}
        self._per_ip_lock = threading.Lock()

    def _take(self, ip: str) -> bool:
        with self._per_ip_lock:
            if self._per_ip.get(ip, 0) >= MAX_CONNECTIONS_PER_IP:
                return False
            if not self._slots.acquire(blocking=False):
                return False
            self._per_ip[ip] = self._per_ip.get(ip, 0) + 1
            return True

    def _give(self, ip: str) -> None:
        with self._per_ip_lock:
            left = self._per_ip.get(ip, 1) - 1
            if left > 0:
                self._per_ip[ip] = left
            else:
                self._per_ip.pop(ip, None)
            self._slots.release()

    def process_request(self, request, client_address):
        if not self._take(client_address[0]):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._give(client_address[0])
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._give(client_address[0])

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ssl.SSLError, ConnectionError, TimeoutError, socket.timeout)):
            log.debug("Connection from %s dropped: %s", client_address[0], _log_safe(exc))
        else:
            log.exception("Error handling request from %s", client_address[0])

def _start_web() -> Optional[_Server]:
    try:
        httpd = _Server((HTTP_BIND, HTTP_PORT), _Handler)
    except OSError as e:
        log.error("Dashboard disabled — can't listen on port %d: %s (watchdog keeps running)",
                  HTTP_PORT, e)
        return None
    tls = False
    if USE_TLS:
        if _ensure_tls_cert():
            try:
                ctx = _make_ssl_context()
                httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True,
                                               do_handshake_on_connect=False)
                tls = True
            except (ssl.SSLError, OSError) as e:
                log.error("HTTPS setup failed (%s) — serving plain HTTP", e)
        else:
            log.error("No HTTPS certificate — serving plain HTTP")
    if not tls and USE_TLS:
        log.warning("Dashboard is NOT encrypted: passwords cross the network in clear text. "
                    "Use it only on a trusted network.")
    elif not tls:
        log.info("Dashboard uses plain HTTP (USE_TLS is off)")
    _service_info["tls"] = tls
    return httpd

_PAGE_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
html[data-theme="light"]{filter:invert(1) hue-rotate(180deg);--red:#ff7d8c;--red2:#ff7d8c;--red-line:#ff7d8c;--green:#44be99;--amber:#ce9e44;--blue:#59b9de;--teal:#44bcb0;--accent:#44bcb0;--fcs:#51c1af;--orange:#e89542;--cloudflare:#ed9647;--pink:#ff78d2;--purple:#d778ff;--lime:#9bab41}
html[data-theme="light"] img,html[data-theme="light"] video,html[data-theme="light"] canvas,html[data-theme="light"] iframe,html[data-theme="light"] input[type="checkbox"],html[data-theme="light"] input[type="radio"]{filter:invert(1) hue-rotate(180deg)}
html[data-theme="light"] *{text-shadow:none!important}
.theme-row{grid-column:1/-1;display:flex;justify-content:flex-end;align-items:center;gap:.5rem;margin:1rem 0 .4rem;padding:0 .2rem}
.theme-row .theme-lbl{font-size:.72rem;color:#aab8cc;letter-spacing:.04em}
.theme-sw{display:inline-flex;border:1px solid #3a5278;border-radius:4px;overflow:hidden}
.theme-sw>button.theme-opt{all:unset;box-sizing:border-box;cursor:pointer;padding:.28rem .75rem;font-family:inherit;font-size:.72rem;line-height:1.2;color:#aab8cc;background:transparent}
.theme-sw>button.theme-opt+button.theme-opt{border-left:1px solid #3a5278}
.theme-sw>button.theme-opt[aria-pressed="true"]{background:#1e2a3f;color:#ffffff}
.theme-sw>button.theme-opt:focus-visible{outline:2px solid #22d4ff;outline-offset:-2px}
</style>
<script>
(function(){var K="asl_dvs_theme",d=document.documentElement;function g(){try{return localStorage.getItem(K)==="light"?"light":"dark"}catch(e){return"dark"}}function a(t){d.setAttribute("data-theme",t);var b=document.querySelectorAll("[data-theme-set]");for(var i=0;i<b.length;i++)b[i].setAttribute("aria-pressed",String(b[i].getAttribute("data-theme-set")===t))}a(g());document.addEventListener("DOMContentLoaded",function(){a(g())});document.addEventListener("click",function(e){var b=e.target&&e.target.closest?e.target.closest("[data-theme-set]"):null;if(!b)return;var t=b.getAttribute("data-theme-set")==="light"?"light":"dark";try{localStorage.setItem(K,t)}catch(x){}a(t)});window.addEventListener("storage",function(e){if(e.key===K)a(g())})})();
</script>
<title>WiFi Monitor</title>
<style>
@font-face{font-family:"Readex Pro";font-style:normal;font-weight:400;font-display:swap;src:url(data:font/woff2;base64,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) format("woff2")}
@font-face{font-family:"Readex Pro";font-style:normal;font-weight:700;font-display:swap;src:url(data:font/woff2;base64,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) format("woff2")}
:root{
  --bg:#0d1117;--surface:#161e2e;--surface2:#1e2a3f;
  --border:#2e4060;--border2:#3a5278;
  --amber:#ffd040;--amber-dim:#6b4800;
  --green:#00ffb0;--green-dim:#005538;
  --red:#ff3d5a;--red-dim:#6b0e20;
  --blue:#22d4ff;--blue-dim:#083a58;
  --purple:#d466ff;--purple-dim:#52087a;
  --teal:#00ffe5;--teal-dim:#004840;
  --orange:#ffaa22;--orange-dim:#703800;
  --lime:#d4ff00;--lime-dim:#425200;
  --pink:#ff44cc;--pink-dim:#700050;
  --fcs:#00c4a0;--fcs-dim:#004840;
  --text:#ffffff;--text-bright:#f0f8ff;--muted:#ffffff;
  --sans:"Readex Pro",Arial,Helvetica,sans-serif;
  --mono:ui-monospace,Menlo,Consolas,"DejaVu Sans Mono",monospace;
  --fs-xs:.66rem;--fs-sm:.72rem;--fs-base:.8rem;--fs-md:.9rem;--fs-lg:1rem;--fs-logo:1.21rem;
}
button,input,select{font-family:var(--sans)}
textarea,pre,code{font-family:var(--mono)!important}
*{box-sizing:border-box}
[hidden]{display:none!important}
html,body{margin:0;background:var(--bg);color:var(--text);
  font-family:var(--sans);font-size:var(--fs-md);line-height:1.45}
button{font-family:var(--sans);font-size:var(--fs-base);font-weight:700;letter-spacing:.05em;
  text-transform:uppercase;cursor:pointer;border-radius:4px;border:1px solid var(--border2);
  background:var(--surface2);color:var(--text);padding:.4rem .9rem}
button:hover{border-color:var(--blue)}
button:disabled{opacity:.55;cursor:default}
button.danger{border-color:var(--red);background:rgba(255,61,90,.12);color:#ffffff}
button:focus-visible,input:focus-visible{outline:2px solid var(--blue);outline-offset:2px}
.good{color:var(--green)} .warn{color:var(--amber)} .bad{color:var(--red)}

label{font-weight:600}
input[type=password]{font:inherit;padding:9px 10px;border-radius:6px;border:1px solid var(--border2);
  background:var(--bg);color:var(--text)}
.err{color:var(--red);min-height:1.4em}
.muted{color:var(--muted)}

header{display:flex;align-items:center;gap:10px 14px;flex-wrap:wrap;padding:.45rem 1rem;
  background:linear-gradient(90deg,#0f1a2e,var(--surface) 50%,#0f1a2e);border-bottom:2px solid var(--amber);
  box-shadow:0 2px 0 rgba(255,208,64,.25),0 6px 30px rgba(0,0,0,.7)}
.hdr-left{display:flex;flex-direction:column;min-width:0}
header h1{margin:0;font-size:var(--fs-logo);font-weight:400;letter-spacing:.1em;color:var(--amber);
  text-shadow:0 0 10px rgba(255,208,64,.9),0 0 30px rgba(255,208,64,.5),0 0 60px rgba(255,208,64,.2)}
.logo-sub{font-size:var(--fs-xs);letter-spacing:.22em;text-transform:uppercase;color:var(--amber);margin-top:.1rem}
header .host{color:var(--blue);font-weight:600}
header .grow{flex:1}
.badge{font-size:var(--fs-sm);padding:2px 9px;border-radius:999px;border:1px solid currentColor;white-space:nowrap}

.banner{max-width:1100px;margin:16px auto 0;padding:12px 16px;border-radius:8px;
  background:rgba(255,61,90,.14);border:1px solid var(--red);color:var(--red);font-weight:600}
main{max-width:1100px;margin:0 auto;padding:16px}
.tabp{display:grid;gap:16px;align-items:start;grid-template-columns:repeat(auto-fit,minmax(300px,1fr))}
.tabp[hidden]{display:none}
#tabs{max-width:1100px;margin:16px auto 0;padding:0 16px;display:flex;gap:6px;overflow-x:auto;
  border-bottom:1px solid var(--border2)}
#tabs .tab-btn{flex:0 0 auto;position:relative;border-radius:6px 6px 0 0;border-bottom:0;opacity:.75;white-space:nowrap}
#tabs .tab-btn[aria-selected="true"]{opacity:1;border-color:var(--amber);color:var(--amber);background:var(--surface)}
#tabs .tab-dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--red);margin-left:6px;vertical-align:middle}
#tabs .tab-dot[hidden]{display:none}
.card{background:var(--surface);border:1px solid var(--border2);border-radius:6px;padding:16px 18px;min-width:0}
.card h2{margin:0 0 12px;font-size:var(--fs-lg);color:var(--amber)}
#card-status{grid-column:1/-1}

.ssid{font-size:clamp(22px,5vw,30px);font-weight:700;line-height:1.2;overflow-wrap:anywhere}
.ssid.dim{color:var(--muted);font-weight:600}
.sub{color:var(--muted);min-height:1.4em;margin-top:2px}
.meter{margin:16px 0 4px}
.meter-track{position:relative;height:20px;border-radius:4px;background:var(--bg);
  border:1px solid var(--border2);overflow:hidden}
.meter-track::after{content:"";position:absolute;inset:0;pointer-events:none;
  background:repeating-linear-gradient(90deg,transparent 0 calc(100%/6 - 1px),
  rgba(232,238,245,.22) calc(100%/6 - 1px) calc(100%/6))}
.meter-fill{height:100%;width:0;background:var(--muted);transition:width .6s ease}
.meter-fill.good{background:var(--green)} .meter-fill.warn{background:var(--amber)}
.meter-fill.bad{background:var(--red)}
.meter-scale{display:flex;justify-content:space-between;font-size:var(--fs-sm);color:var(--muted);
  margin-top:4px;font-variant-numeric:tabular-nums}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:14px}
.fact .k{font-size:var(--fs-base);color:var(--muted)}
.fact .v{font-size:var(--fs-lg);font-weight:650;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.more{margin-top:16px}
.details{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:18px;
  margin-top:14px;padding-top:14px;border-top:1px solid var(--border2)}
.group h3{margin:0 0 8px;font-size:var(--fs-md);color:var(--blue)}
.kv{display:grid;grid-template-columns:auto 1fr;gap:5px 14px;margin:0}
.details .kv{grid-template-columns:minmax(11rem,44%) 1fr}
.kv dt{color:var(--muted)}
.kv dd{margin:0;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}

.timer{padding:10px 0;border-bottom:1px solid var(--border2)}
.t-head{display:flex;justify-content:space-between;gap:8px}
.t-val{font-weight:650;color:var(--green);font-variant-numeric:tabular-nums}
.timer.active .t-val{color:var(--red)}
.timer.idle .t-val{color:var(--muted)}
.t-bar{height:6px;border-radius:3px;background:var(--bg);margin-top:6px;overflow:hidden}
.t-bar div{height:100%;width:0;background:var(--red);transition:width 1s linear}
.rules{font-size:var(--fs-base);color:var(--muted);margin:10px 0 12px}
.actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}

.banner.pending{background:rgba(255,208,64,.12);border-color:var(--amber);color:#ffedcc;
  display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.banner.pending span{flex:1;min-width:200px}
.timer.paused .t-val{color:var(--amber)}
.grace{margin:10px 0 0;padding:8px 10px;border-radius:6px;border:1px solid var(--amber);
  color:#ffedcc;background:rgba(255,208,64,.12);font-size:var(--fs-md)}
.radio-row{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.radio-row .v{font-size:var(--fs-lg);font-weight:650;flex:1}
.card h3{margin:16px 0 8px;font-size:var(--fs-md);color:var(--blue)}
.dev{padding:10px 0;border-top:1px solid var(--border2)}
.dev-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.dev-name{font-weight:650}
.dev-state{color:var(--muted);margin-top:2px;overflow-wrap:anywhere}
.dev .actions{margin-top:8px}
.seg{display:inline-flex;margin-top:8px;border:1px solid var(--border2);border-radius:6px;overflow:hidden}
.seg button{border:0;border-radius:0;padding:6px 12px;background:transparent}
.seg button+button{border-left:1px solid var(--border2)}
.seg button[aria-pressed="true"]{background:var(--surface2);color:var(--blue);font-weight:650}
.seg button[aria-pressed="true"]:disabled{opacity:1}
.dev-note{color:var(--amber);margin-top:4px;overflow-wrap:anywhere}
.note{margin:0 0 10px;padding:8px 10px;border-radius:6px;border:1px solid var(--border2);
  background:var(--bg);color:var(--muted);font-size:var(--fs-md)}
.wide{grid-column:1/-1}
#card-log{grid-column:1/-1}
.card-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px}
.card-head h2{margin:0;flex:1}
.net{padding:10px 0;border-top:1px solid var(--border2)}
.net-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.net-name{font-weight:650;overflow-wrap:anywhere}
.prio{min-width:2.2em;text-align:center;font-variant-numeric:tabular-nums;color:var(--blue);
  border:1px solid var(--border2);border-radius:5px;padding:0 5px}
.net-meta{color:var(--muted);margin-top:2px;font-size:var(--fs-md)}
.net .actions{margin-top:8px;align-items:center}
.badge.muted{color:var(--muted)} .badge.cyan{color:var(--blue)}
.pw{font-family:ui-monospace,"DejaVu Sans Mono",monospace;overflow-wrap:anywhere;
  background:var(--bg);border:1px solid var(--border2);border-radius:5px;padding:2px 8px}
.pw-ask{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}
.form{display:grid;gap:10px;padding:14px;margin-bottom:12px;border:1px solid var(--blue);
  border-radius:8px;background:var(--bg)}
.form .row{display:grid;gap:4px}
.form input[type=text],.form input[type=password],.form select,.pw-ask input{font:inherit;padding:8px 10px;
  border-radius:6px;border:1px solid var(--border2);background:var(--surface);color:var(--text)}
.pw-field{display:flex;gap:6px}
.pw-field input{flex:1;min-width:0}
.check{display:flex;gap:8px;align-items:center;font-weight:400}
.aim-n{font-size:clamp(44px,14vw,72px);font-weight:700;line-height:1.1;margin-top:12px;font-variant-numeric:tabular-nums}
.aim-best{position:absolute;top:0;bottom:0;width:3px;margin-left:-1px;background:var(--text);z-index:1}
.wd-sw #bd-btn{white-space:nowrap;flex:none}
.bd-row{display:grid;gap:4px;margin-top:10px}
.bd-row select{font:inherit;padding:8px 10px;border-radius:6px;border:1px solid var(--border2);background:var(--bg);
  color:var(--text);width:100%;min-width:0}
.sig{display:inline-block;width:52px;height:8px;border-radius:4px;background:var(--bg);
  border:1px solid var(--border2);overflow:hidden;vertical-align:middle}
.sig span{display:block;height:100%}
.steps{margin:6px 0 0;padding-left:20px;font-weight:400}
.banner.job{background:rgba(34,212,255,.12);border-color:var(--blue);color:#ffffff}
.arrow{padding:1px 8px;line-height:1.2}
.form h3{margin:0;font-size:var(--fs-md);color:var(--blue)}
.form input[type=number]{font:inherit;padding:8px 10px;border-radius:6px;border:1px solid var(--border2);
  background:var(--surface);color:var(--text);width:100%}
.form .hint{font-size:var(--fs-base);color:var(--muted)}
.log{list-style:none;margin:0;padding:0;max-height:420px;overflow-y:auto;
  border:1px solid var(--border2);border-radius:6px;background:var(--bg)}
.log li{display:grid;grid-template-columns:auto 1fr;gap:2px 12px;padding:6px 10px;
  border-bottom:1px solid var(--border2);font-size:var(--fs-md)}
.log li:last-child{border-bottom:0}
.log time{color:var(--muted);font-variant-numeric:tabular-nums;white-space:nowrap}
.log .m{overflow-wrap:anywhere}
.log li.warning .m{color:var(--amber)}
.log li.error .m,.log li.critical .m{color:var(--red)}
.pre{max-height:460px;overflow:auto;margin:10px 0 0;padding:10px;border-radius:6px;
  border:1px solid var(--border2);background:var(--bg);white-space:pre;
  font:12.5px/1.4 ui-monospace,"DejaVu Sans Mono",monospace}
a.btnlink{display:inline-block;border-radius:6px;border:1px solid var(--border2);background:var(--surface2);
  color:var(--text);padding:7px 14px;text-decoration:none}
a.btnlink:hover{border-color:var(--blue)}
.popup{position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);z-index:10;
  background:var(--surface);border:1px solid var(--blue);border-radius:10px;padding:16px 22px;
  width:max-content;max-width:min(90vw,calc(100vw - 16px));max-height:calc(100vh - 16px);overflow:auto;
  overflow-wrap:anywhere;box-sizing:border-box;box-shadow:0 12px 40px rgba(0,0,0,.55)}
.popup.ok{border-color:var(--green);color:var(--green)}
.popup.err{border-color:var(--red);color:var(--red)}
.wd-sw{display:flex;align-items:center;justify-content:space-between;gap:10px;
  padding:8px 0;border-bottom:1px solid var(--border2)}
.wd-sw .st{font-weight:600;margin-left:6px}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
.hdr-logout{font-family:var(--sans);font-size:var(--fs-sm);color:var(--muted);background:transparent;border:1px solid var(--border2);border-radius:5px;padding:.2rem .5rem;cursor:pointer}
</style>
</head>
<body>

<div id="login" class="lg-screen" hidden>
  <form id="login-form" class="lg-card">
    <h2 class="lg-title">WiFi Monitor</h2>
    <input class="lg-in" id="login-pw" type="password" autocomplete="current-password" placeholder="Password" aria-label="Password">
    <button class="lg-btn" type="submit" id="login-btn">Log in</button>
    <p id="login-err" class="lg-msg" role="alert"></p>
  </form>
  <div class="lg-license">WiFi Monitor · <a href="https://creativecommons.org/licenses/by-nc/4.0/" target="_blank" rel="noopener">CC BY-NC 4.0</a></div>
</div>

<div id="app" hidden>
  <header>
    <div class="hdr-left">
      <h1>WiFi Monitor</h1>
      <div class="logo-sub">Wi-Fi and power watchdog</div>
    </div>
    <span class="host" id="h-host"></span>
    <span class="grow"></span>
    <span class="badge bad" id="h-stale" hidden>Lost contact</span>
    <span class="badge" id="h-tls"></span>
    <button type="button" class="hdr-logout" id="hdr-logout">Log Out</button>
  </header>
  <div id="banner" class="banner" role="alert" hidden></div>
  <div id="portal" class="banner pending" role="status" hidden></div>
  <div id="rep-banner" class="banner pending" role="status" hidden>
    <span id="rep-banner-text"></span>
    <button type="button" id="rep-banner-view">View report</button>
    <button type="button" id="rep-banner-close">Dismiss</button>
  </div>
  <div id="undone" class="banner pending" role="status" hidden>
    <span id="undone-text"></span>
    <button type="button" id="undone-close">OK</button>
  </div>
  <div id="job" class="banner job" role="status" hidden>
    <div id="j-text"></div>
    <ol class="steps" id="j-steps"></ol>
  </div>
  <div id="hs-banner" class="banner job" role="status" hidden></div>
  <div id="pending" class="banner pending" role="status" hidden>
    <span id="p-text"></span>
    <button type="button" id="btn-undo">Undo now</button>
  </div>

  <nav id="tabs" role="tablist" aria-label="Sections">
    <button type="button" class="tab-btn" role="tab" id="tab-status" aria-controls="tabp-status" data-tab="status" aria-selected="true">Status<span class="tab-dot" hidden></span></button>
    <button type="button" class="tab-btn" role="tab" id="tab-networks" aria-controls="tabp-networks" data-tab="networks" aria-selected="false">Networks<span class="tab-dot" hidden></span></button>
    <button type="button" class="tab-btn" role="tab" id="tab-devices" aria-controls="tabp-devices" data-tab="devices" aria-selected="false">Devices<span class="tab-dot" hidden></span></button>
    <button type="button" class="tab-btn" role="tab" id="tab-watchdogs" aria-controls="tabp-watchdogs" data-tab="watchdogs" aria-selected="false">Watchdogs<span class="tab-dot" hidden></span></button>
    <button type="button" class="tab-btn" role="tab" id="tab-system" aria-controls="tabp-system" data-tab="system" aria-selected="false">System &amp; log<span class="tab-dot" hidden></span></button>
  </nav>
  <main>
    <div class="tabp" id="tabp-status" data-tab="status" role="tabpanel" aria-label="Status">
    <section class="card" id="card-status" aria-labelledby="st-h">
      <h2 id="st-h">Status</h2>
      <div class="ssid" id="s-ssid">Loading…</div>
      <div class="sub" id="s-sub"></div>
      <div class="meter" role="img" id="s-meter" aria-label="Signal strength">
        <div class="meter-track"><div class="meter-fill" id="m-fill"></div></div>
        <div class="meter-scale"><span>-90</span><span>-80</span><span>-70</span><span>-60</span><span>-50</span><span>-40</span><span>-30 dBm</span></div>
      </div>
      <div class="facts">
        <div class="fact"><div class="k">Signal</div><div class="v" id="s-sig">n/a</div></div>
        <div class="fact"><div class="k">IP address</div><div class="v" id="s-ip">n/a</div></div>
        <div class="fact"><div class="k">Internet</div><div class="v" id="s-net">n/a</div></div>
      </div>
      <p class="muted" id="s-today" hidden style="margin:10px 0 0;font-size:var(--fs-base)"></p>
      <div class="note" id="s-ps" hidden style="margin-top:14px">
        Power save is on. That can make the WiFi drop out.
        <div class="actions" style="margin-top:8px">
          <button type="button" id="btn-ps-cur">Turn off for this network</button>
          <button type="button" id="btn-ps-all">Turn off for all saved networks</button>
        </div>
      </div>
      <div class="note" id="s-cc" hidden style="margin-top:14px">
        No WiFi country code is set. That can keep a Pi's WiFi off or limited.
        <button type="button" id="btn-cc-fix" style="margin-left:8px">Fix</button>
      </div>
      <div class="more actions">
        <button type="button" id="btn-details" aria-expanded="false" aria-controls="details">More details</button>
        <button type="button" id="btn-reconnect">Reconnect now</button>
      </div>
      <div class="details" id="details" hidden></div>
    </section>
    <section class="card wide" id="card-aim" aria-labelledby="aim-h">
      <div class="card-head">
        <h2 id="aim-h">Aim the antenna</h2>
        <button type="button" id="aim-btn">Start</button>
      </div>
      <p class="muted" style="margin:0">Shows the signal every second while you turn the antenna. Turn it a little, wait 3 seconds, then read it. Closer to zero is stronger.</p>
      <div id="aim-box" hidden>
        <div class="aim-n" id="aim-n" aria-live="off">…</div>
        <div class="meter" role="img" id="aim-meter" aria-label="Signal while aiming">
          <div class="meter-track"><div class="meter-fill" id="aim-fill"></div><div class="aim-best" id="aim-mark" hidden></div></div>
          <div class="meter-scale"><span>-90</span><span>-80</span><span>-70</span><span>-60</span><span>-50</span><span>-40</span><span>-30 dBm</span></div>
        </div>
        <p class="muted" id="aim-text" style="margin:8px 0 0"></p>
        <div class="actions"><button type="button" id="aim-reset">Forget the best</button></div>
      </div>
    </section>
    </div>
    <div class="tabp" id="tabp-networks" data-tab="networks" role="tabpanel" aria-label="Networks">
    <section class="card wide" id="card-saved" aria-labelledby="sn-h">
      <div class="card-head">
        <h2 id="sn-h">Saved networks</h2>
        <button type="button" id="btn-track-all" hidden>Add all to reconnect list</button>
        <button type="button" id="btn-add">Add network</button>
      </div>
      <p class="note" id="n-note" hidden></p>
      <form class="form" id="add-form" hidden autocomplete="off">
        <h3 id="f-title">Add network</h3>
        <div class="row"><label for="f-ssid">Network name</label>
          <input type="text" id="f-ssid" maxlength="32" spellcheck="false"></div>
        <div class="row"><label for="f-sec">Security</label>
          <select id="f-sec"><option value="wpa2">WPA2</option><option value="wpa3">WPA3</option><option value="open">Open (no password)</option></select></div>
        <div class="row" id="f-pw-row"><label for="f-pw">Password</label>
          <div class="pw-field"><input type="password" id="f-pw" maxlength="64" autocomplete="new-password">
          <button type="button" id="f-eye" aria-pressed="false">Show</button></div></div>
        <label class="check"><input type="checkbox" id="f-hidden"> Hidden network (doesn't broadcast its name)</label>
        <label class="check" id="f-mac-row"><input type="checkbox" id="f-mac"> Use this Pi's real MAC address (for hotels and routers that register devices)</label>
        <div class="row" id="f-ps-row" hidden><label for="f-ps">Power save</label>
          <select id="f-ps"><option value="default">Leave as default</option><option value="off">Off (fewer dropouts)</option></select></div>
        <p class="err" id="f-err" role="alert"></p>
        <div class="actions">
          <button type="button" id="f-connect">Save &amp; connect</button>
          <button type="button" id="f-save">Save only</button>
          <button type="button" id="f-update" hidden>Save changes</button>
          <button type="button" id="f-cancel">Cancel</button>
        </div>
      </form>
      <form class="form" id="opt-form" hidden autocomplete="off">
        <h3 id="o-title">Options</h3>
        <div class="row"><label for="o-mode">IP address</label>
          <select id="o-mode"><option value="auto">Automatic</option><option value="fixed">Fixed address</option><option value="auto_dns">Automatic, with my own DNS servers</option></select></div>
        <div class="row" id="o-addr-row"><label for="o-addr">Address / prefix</label>
          <input type="text" id="o-addr" placeholder="192.168.1.50/24" spellcheck="false"></div>
        <div class="row" id="o-gw-row"><label for="o-gw">Gateway (router)</label>
          <input type="text" id="o-gw" placeholder="192.168.1.1" spellcheck="false"></div>
        <div class="row" id="o-dns-row"><label for="o-dns">DNS servers (up to 3, space separated)</label>
          <input type="text" id="o-dns" placeholder="1.1.1.1 8.8.8.8" spellcheck="false"></div>
        <label class="check"><input type="checkbox" id="o-mac"> Use this Pi's real MAC address (for hotels and routers that register devices)</label>
        <div class="row" id="o-band-row" hidden><label for="o-band">Band</label>
          <select id="o-band"><option value="any">Any</option><option value="bg">2.4 GHz only</option><option value="a">5 GHz only</option></select></div>
        <p class="err" id="o-err" role="alert"></p>
        <div class="actions">
          <button type="button" id="o-save">Save options</button>
          <button type="button" id="o-cancel">Cancel</button>
        </div>
      </form>
      <div id="n-list"><p class="muted">Loading…</p></div>
      <p class="rules" id="n-rules"></p>
    </section>
    <section class="card" id="card-scan" aria-labelledby="sc-h">
      <div class="card-head">
        <h2 id="sc-h">Nearby networks</h2>
        <button type="button" id="btn-scan">Rescan</button>
      </div>
      <p class="rules" id="sc-age"></p>
      <div id="sc-list"><p class="muted">Loading…</p></div>
    </section>
    <section class="card" id="card-band" aria-labelledby="bd-h">
      <div class="card-head">
        <h2 id="bd-h">5 GHz</h2>
        <button type="button" id="bd-check">Check now</button>
      </div>
      <p class="note" id="bd-why" hidden></p>
      <div id="bd-box">
        <div class="wd-sw"><span>Move to 5 GHz when it is strong enough<span class="st" id="bd-st"></span></span>
          <button type="button" id="bd-btn">…</button></div>
        <p class="note" id="bd-note" style="margin-top:10px"></p>
        <div class="bd-row"><label for="bd-at">Strong enough means</label><select id="bd-at"></select></div>
        <div class="bd-row"><label for="bd-net">5 GHz network</label><select id="bd-net"></select></div>
        <p class="rules">While it is on, it listens every 5 minutes. After 3 good checks in a row it waits until no audio or other traffic is passing, moves, and tests the link for a minute. It goes back to 2.4 GHz if 5 GHz does not join, is slower, loses checks or fades 10 dB, and then waits 30 minutes before the next try, longer each time, up to 4 hours. Each move drops the WiFi for a few seconds. Your saved networks are not changed. <b>Check now</b> only listens.</p>
      </div>
    </section>
    </div>
    <div class="tabp" id="tabp-devices" data-tab="devices" role="tabpanel" aria-label="Devices">
    <section class="card" id="card-radio" aria-labelledby="rd-h">
      <h2 id="rd-h">Radio</h2>
      <p class="note" id="r-note" hidden></p>
      <div class="radio-row">
        <span>WiFi radio</span>
        <span class="v" id="r-radio">n/a</span>
        <button type="button" id="btn-radio" disabled>Turn off</button>
      </div>
    </section>
    <section class="card" id="card-wifidevs" aria-labelledby="wd2-h">
      <h2 id="wd2-h">WiFi devices</h2>
      <div id="r-devs"><p class="muted">Loading…</p></div>
      <p class="rules" id="r-rules"></p>
    </section>
    <section class="card" id="card-wired" aria-labelledby="eth-h">
      <h2 id="eth-h">Wired (Ethernet)</h2>
      <div id="r-eth"><p class="muted">Loading…</p></div>
    </section>
    <section class="card" id="card-drivers" aria-labelledby="dr-h">
      <h2 id="dr-h">Driver check</h2>
      <p class="muted" style="margin:0 0 8px">Looks at each WiFi adapter's driver and firmware and says whether a newer version is waiting. It only reads: it installs nothing. It compares with the package lists the node last downloaded, so it can't see updates published since.</p>
      <div class="actions"><button type="button" id="dr-start">Check drivers</button><button type="button" id="dr-refresh">Refresh package lists</button></div>
      <p class="note" id="dr-note" hidden></p>
      <div id="dr-out"></div>
      <p class="note" id="dr-job" hidden></p>
      <pre class="pre" id="dr-log" role="log" aria-live="polite" hidden style="max-height:240px;overflow:auto"></pre>
      <div class="actions" id="dr-log-act" hidden><button type="button" id="dr-log-down">Download log</button><button type="button" id="dr-log-copy">Copy last 200</button><button type="button" id="dr-reset" hidden>Reset</button></div>
    </section>
    <section class="card" id="card-tidy" aria-labelledby="td-h">
      <h2 id="td-h">Network tidy-up</h2>
      <p class="muted" style="margin:0 0 8px">Looks for extra saved copies of the same WiFi profile, empty profile files and leftover temporary files in NetworkManager's folder, and for a systemd-networkd that runs next to NetworkManager without a network to manage (it makes the daily apt jobs and anything else that waits for the network time out). It only reads until you press a button.</p>
      <div class="actions"><button type="button" id="td-start">Check</button></div>
      <p class="note" id="td-note" hidden></p>
      <div id="td-out"></div>
    </section>
    <section class="card" id="card-lanscan" aria-labelledby="ls-h">
      <h2 id="ls-h">Find nodes on the network</h2>
      <p class="muted" style="margin:0 0 8px">Checks every address on this node's own network for the Node Controller tool ports and shows what answers. Takes a minute or two; only the local private network is scanned.</p>
      <div class="actions"><button type="button" id="ls-start">Scan network</button></div>
      <p class="note" id="ls-note" hidden></p>
      <div id="ls-out"></div>
    </section>
    <section class="card" id="card-hotspot" aria-labelledby="hs-h">
      <h2 id="hs-h">Emergency hotspot</h2>
      <p class="note" id="h-note" hidden></p>
      <div id="h-off">
        <p class="muted" style="margin:0 0 8px">The node makes its own WiFi so a phone can reach this page, for example to add a hotel network. It leaves its current WiFi while the hotspot is on.</p>
        <button type="button" id="btn-hs-open">Start hotspot</button>
        <form class="form" id="hs-form" hidden autocomplete="off" style="margin-top:12px">
          <div class="row"><label for="hs-name">Hotspot name</label><input type="text" id="hs-name" maxlength="32" spellcheck="false"></div>
          <div class="row"><label for="hs-pw">Password</label>
            <div class="pw-field"><input type="text" id="hs-pw" maxlength="63" spellcheck="false" autocomplete="off">
            <button type="button" id="hs-new">New</button></div></div>
          <div class="row"><label for="hs-min">Turn off by itself after</label>
            <select id="hs-min"><option value="15">15 minutes</option><option value="30" selected>30 minutes</option><option value="60">1 hour</option><option value="120">2 hours</option></select></div>
          <p class="err" id="hs-err" role="alert"></p>
          <div class="actions"><button type="button" id="hs-start">Start</button><button type="button" id="hs-cancel">Cancel</button></div>
        </form>
      </div>
      <div id="h-on" hidden>
        <p id="h-on-text" style="margin:0 0 8px"></p>
        <div class="row" style="display:grid;gap:4px;margin-bottom:8px"><label for="hs-back">Afterwards connect to</label><select id="hs-back"></select></div>
        <button type="button" class="danger" id="hs-stop">Stop hotspot</button>
      </div>
    </section>
    <section class="card" id="card-country" aria-labelledby="cr-h">
      <h2 id="cr-h">Country &amp; roaming</h2>
      <div id="cc-box">
        <h3 style="margin:0 0 6px;font-size:var(--fs-md);color:var(--blue)">WiFi country code</h3>
        <div class="radio-row"><span class="v" id="cc-now">n/a</span><button type="button" id="cc-change">Change</button></div>
        <form class="form" id="cc-form" hidden autocomplete="off" style="margin-top:10px">
          <div class="row"><label for="cc-sel">Country</label><select id="cc-sel"></select></div>
          <p class="muted" style="margin:0;font-size:var(--fs-base)">Sets which WiFi channels and power levels are allowed. Use the country the node is in.</p>
          <div class="actions"><button type="button" id="cc-set">Set</button><button type="button" id="cc-cancel">Cancel</button></div>
        </form>
      </div>
      <div id="roam-box" hidden style="margin-top:14px;padding-top:12px;border-top:1px solid var(--border2)">
        <h3 style="margin:0 0 6px;font-size:var(--fs-md);color:var(--blue)">WiFi chip roaming</h3>
        <div class="radio-row"><span class="v" id="roam-now">n/a</span><button type="button" id="roam-toggle">Stop chip roaming</button></div>
        <p class="muted" style="margin:6px 0 0;font-size:var(--fs-base)">The Pi's WiFi chip keeps looking for a better access point by itself. With one router that only causes short dropouts, so stopping it can help. Takes effect after a reboot.</p>
      </div>
    </section>
    </div>
    <div class="tabp" id="tabp-watchdogs" data-tab="watchdogs" role="tabpanel" aria-label="Watchdogs">
    <section class="card" id="card-watchdog" aria-labelledby="wd-h">
      <h2 id="wd-h">Watchdog</h2>
      <div class="wd-sw"><span>WiFi watchdog<span class="st" id="wd-wifi-st"></span></span>
        <button type="button" id="wd-wifi-btn">…</button></div>
      <div class="wd-sw" style="margin-bottom:10px"><span>Voltage watchdog<span class="st" id="wd-voltage-st"></span></span>
        <button type="button" id="wd-voltage-btn">…</button></div>
      <div class="timer idle" id="t-conn">
        <div class="t-head"><span>No connection</span><span class="t-val" id="t-conn-val">Checking…</span></div>
        <div class="t-bar"><div id="t-conn-fill"></div></div>
      </div>
      <div class="timer idle" id="t-lowv">
        <div class="t-head"><span>Low voltage</span><span class="t-val" id="t-lowv-val">Checking…</span></div>
        <div class="t-bar"><div id="t-lowv-fill"></div></div>
      </div>
      <p class="grace" id="w-grace" hidden></p>
      <p class="rules" id="w-rules"></p>
      <dl class="kv" id="w-kv"></dl>
      <div class="actions"><button type="button" id="btn-settings">Change settings</button></div>
      <form class="form" id="set-form" hidden autocomplete="off" style="margin-top:12px">
        <h3>Watchdog settings</h3>
        <div class="row"><label for="s-netact">When the network is lost</label>
          <select id="s-netact" data-key="network_loss_action" data-hint="Default Reboot. Reboot: at most 3 times in 6 hours; after that the node stays up and keeps trying to reconnect. Power off: the node stays off until someone powers it back on (for battery or hotspot nodes)."><option value="reboot">Reboot</option><option value="poweroff">Power off</option></select><span class="hint"></span></div>
        <div class="row"><label for="s-noconn">Reboot or power off after no connection for (seconds)</label>
          <input type="number" id="s-noconn" data-key="no_conn_shutdown_secs" step="1"><span class="hint"></span></div>
        <div class="row"><label for="s-lowvs">Shut down after low voltage for (seconds)</label>
          <input type="number" id="s-lowvs" data-key="low_voltage_shutdown_secs" step="1"><span class="hint"></span></div>
        <div class="row"><label for="s-lowv">Low voltage means core below (volts)</label>
          <input type="number" id="s-lowv" data-key="low_voltage_threshold" step="0.01"><span class="hint"></span></div>
        <div class="row"><label for="s-recon">Retry WiFi every (seconds) while offline</label>
          <input type="number" id="s-recon" data-key="reconnect_interval_secs" step="1"><span class="hint"></span></div>
        <div class="row"><label for="s-check">Check the connection every (seconds)</label>
          <input type="number" id="s-check" data-key="check_interval" step="1"><span class="hint"></span></div>
        <div class="row"><label for="s-ping">Internet check pings</label>
          <input type="text" id="s-ping" data-key="ping_target" spellcheck="false"><span class="hint"></span></div>
        <div class="row"><label class="check"><input type="checkbox" id="s-portal" data-key="detect_login_pages" data-hint="Default off. When on, NetworkManager fetches a small test page from nmcheck.gnome.org about every 5 minutes."> Detect login pages (hotel and guest WiFi)</label>
          <span class="hint"></span></div>
        <div class="row"><label class="check"><input type="checkbox" id="s-kps" data-key="keep_powersave_off" data-hint="Default off. When on, power save is off for every saved network and any added later, and wifimon turns it off again if a reconnect switches it back on. Turning this off leaves networks as they are; use each network's Options to change one back."> Keep WiFi power save off (all networks)</label>
          <span class="hint"></span></div>
        <div class="row"><label class="check"><input type="checkbox" id="s-hwwd" data-key="hw_watchdog" data-hint="Default on. The Pi's watchdog chip reboots the node if Linux freezes for 15 seconds; systemd keeps it fed while the system runs. Off removes wifimon's setting. Not used when watchdog.service already runs the chip."> Reboot the Pi if it freezes (hardware watchdog)</label>
          <span class="hint"></span></div>
        <p class="err" id="s-err" role="alert"></p>
        <div class="actions">
          <button type="button" id="s-save">Save settings</button>
          <button type="button" id="s-reset">Reset to defaults</button>
          <button type="button" id="s-cancel">Cancel</button>
        </div>
      </form>
    </section>
    <section class="card" id="card-tunnel" aria-labelledby="tg-h">
      <h2 id="tg-h">Tunnel watchdog</h2>
      <p id="tg-state" style="margin:0 0 8px">…</p>
      <dl class="kv" id="tg-kv"></dl>
      <div class="actions"><button type="button" id="btn-tg">Settings</button></div>
      <form class="form" id="tg-form" hidden autocomplete="off" style="margin-top:12px">
        <h3>Tunnel watchdog settings</h3>
        <div class="row"><label class="check"><input type="checkbox" id="tg-on"> Watch the 44Net tunnel</label>
          <span class="hint">Every minute, checks that the tunnel set up by 44helper (wg0) has a handshake. After the failed checks below it re-adds the tunnel server's route if it loops into wg0, restarts the tunnel, and once the handshake is back restarts the DVSwitch services. Backs off (10 min, 30 min, then hourly), at most 6 tries per boot. It never reboots and never edits wg0.conf. A tunnel you stopped is left alone.</span></div>
        <div class="row"><label for="tg-bad">Failed checks before acting</label>
          <input type="number" id="tg-bad" min="2" max="10" step="1"><span class="hint">2 to 10, one a minute. Default 3.</span></div>
        <div class="row"><label for="tg-delay">Wait after boot (seconds)</label>
          <input type="number" id="tg-delay" min="60" max="1800" step="30"><span class="hint">Gives the boot order and the tunnel's own retry time first. Default 300.</span></div>
        <div class="row"><label class="check"><input type="checkbox" id="tg-dv"> Restart the DVSwitch services after the tunnel is back</label>
          <span class="hint">netcheck, the bridges, md380-emu, STFU, the gateways, ircDDBGateway and webproxy (the enabled ones), so services that started without the tunnel reconnect.</span></div>
        <p class="err" id="tg-err" role="alert"></p>
        <div class="actions"><button type="button" id="tg-save">Save</button><button type="button" id="tg-cancel">Cancel</button></div>
      </form>
    </section>
    <section class="card" id="card-alerts" aria-labelledby="al-h">
      <h2 id="al-h">Alerts</h2>
      <p id="al-state" style="margin:0 0 8px">…</p>
      <div class="actions"><button type="button" id="btn-alerts">Set up alerts</button><button type="button" id="al-test">Send test</button></div>
      <form class="form" id="al-form" hidden autocomplete="off" style="margin-top:12px">
        <h3>Alert settings</h3>
        <div class="row"><label class="check"><input type="checkbox" id="al-on"> Send alerts</label></div>
        <div class="row"><label for="al-kind">Send with</label>
          <select id="al-kind"><option value="ntfy">ntfy (phone app)</option><option value="webhook">Webhook (JSON)</option></select>
          <span class="hint">ntfy: install the ntfy app, subscribe to a topic name only you know, and put https://ntfy.sh/that-topic below. Webhook: wifimon POSTs JSON (host, event, title, message, level, at).</span></div>
        <div class="row"><label for="al-url">Address</label>
          <input type="text" id="al-url" spellcheck="false" placeholder="https://ntfy.sh/your-secret-topic"><span class="hint"></span></div>
        <div class="row"><label for="al-token">Access token (optional)</label>
          <input type="password" id="al-token" autocomplete="new-password" placeholder="leave blank to keep the current one">
          <label class="check"><input type="checkbox" id="al-clear"> Remove the saved token</label>
          <span class="hint">Sent as "Authorization: Bearer …". Stored on the node, readable by root only, never shown again.</span></div>
        <div class="row" id="al-events"></div>
        <p class="err" id="al-err" role="alert"></p>
        <div class="actions"><button type="button" id="al-save">Save</button><button type="button" id="al-cancel">Cancel</button></div>
      </form>
    </section>
    </div>
    <div class="tabp" id="tabp-system" data-tab="system" role="tabpanel" aria-label="System and log">
    <section class="card" id="card-service" aria-labelledby="sv-h">
      <h2 id="sv-h">Service</h2>
      <dl class="kv" id="v-kv"></dl>
      <div class="actions">
        <button type="button" class="danger" id="btn-restart">Restart service</button>
        <button type="button" id="btn-logout">Log Out</button>
      </div>
    </section>
    <section class="card wide" id="card-install" aria-labelledby="in-h">
      <div class="card-head">
        <h2 id="in-h">System tools</h2>
        <button type="button" id="btn-in-all" hidden>Install missing required and recommended</button>
      </div>
      <p class="note" id="in-note" hidden></p>
      <div id="in-tools"><p class="muted">Loading…</p></div>
      <p class="rules">Required tools are what wifimon needs to work. Recommended ones add readings and controls, and optional ones add one feature each. Installs run apt in the background, so they keep going if this page reloads. Output is kept in RAM only, and nothing is changed until you press Install and confirm.</p>
      <h3>Install output</h3>
      <p class="muted" id="in-state"></p>
      <pre class="pre" id="in-out" role="log" aria-live="polite"></pre>
      <div class="actions"><button type="button" id="in-out-down">Download log</button><button type="button" id="in-out-copy">Copy last 200</button><button type="button" id="in-reset" hidden>Reset</button></div>
    </section>
    <section class="card wide" id="card-log" aria-labelledby="lg-h">
      <div class="card-head">
        <h2 id="lg-h">Activity log</h2>
        <label class="check"><input type="checkbox" id="lg-warn"> Warnings and errors only</label>
        <button type="button" id="btn-down-log">Download log</button>
        <button type="button" id="btn-copy-log">Copy last 200</button>
      </div>
      <ul class="log" id="lg-list" aria-live="off"></ul>
      <p class="rules">The last 100 events since wifimon started, newest first. Kept in memory only; the full history is in the system journal (journalctl -u wifimon).</p>
      <div class="card-head" style="margin-top:16px">
        <h3 style="margin:0;flex:1">Shutdown reports</h3>
        <button type="button" id="btn-test-report">Save a test report</button>
      </div>
      <div id="rep-list"><p class="muted">Loading…</p></div>
      <div id="rep-view" hidden>
        <div class="card-head" style="margin-top:12px">
          <h3 id="rep-title" style="margin:0;flex:1"></h3>
          <a class="btnlink" id="rep-dl" href="#">Download</a>
          <button type="button" id="rep-close">Close</button>
        </div>
        <pre class="pre" id="rep-text"></pre>
      </div>
      <p class="rules">A report is saved every time wifimon shuts the node down, and after a stop that wasn't clean (power lost or a crash). The newest ones are kept.</p>
    </section>
    </div>
    <div class="theme-row"><span class="theme-lbl">Theme</span><span class="theme-sw" role="group" aria-label="Page theme"><button type="button" class="theme-opt" data-theme-set="dark" aria-pressed="true">Dark</button><button type="button" class="theme-opt" data-theme-set="light" aria-pressed="false">Light</button></span></div>
  </main>
</div>

<div id="popup" class="popup" role="status" hidden></div>

<script>
"use strict";
(function () {
  const $ = (id) => document.getElementById(id);
  const NA = "n/a";
  const POLL_MS = 5000;
  let polling = false, pollTimer = null, popupTimer = null;
  let detailsOpen = false;
  let lastData = null;
  let busy = false;          // a change request is in flight
  let keepSent = null;       // id of the pending change we've already confirmed
  let pendingView = null;    // pending change + when it arrived, for the 1 s ticker
  let showing = null;        // {ssid, password, until} for Show password
  let askingFor = null;      // ssid whose Show password prompt is open
  const SHOW_SECS = 30;
  let timers = null;   // last countdowns + when they arrived, for the 1 s ticker

  try { detailsOpen = localStorage.getItem("wifimon.details") === "open"; } catch (e) {}

  const has = (x) => x !== null && x !== undefined && x !== "";
  const val = (x, unit) => has(x) ? String(x) + (unit || "") : NA;
  const yesno = (x, y, n) => x === true ? (y || "Yes") : x === false ? (n || "No") : NA;

  function dur(s) {
    if (!has(s)) return NA;
    s = Math.max(0, Math.floor(s));
    const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600),
          m = Math.floor(s % 3600 / 60), sec = s % 60;
    if (d) return d + "d " + h + "h";
    if (h) return h + "h " + m + "m";
    if (m) return m + "m " + sec + "s";
    return sec + "s";
  }
  function clock(s) {
    s = Math.max(0, Math.ceil(s));
    return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
  }
  function bytes(n) {
    if (!has(n)) return NA;
    const u = ["B", "KB", "MB", "GB", "TB"];
    let i = 0; n = Number(n);
    while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
    return (i ? n.toFixed(1) : String(Math.round(n))) + " " + u[i];
  }
  const rate = (n) => has(n) ? bytes(n) + "/s" : NA;
  const mbit = (x) => has(x) ? String(Number(Number(x).toFixed(1))) + " Mbit/s" : NA;
  const ago = (ts, now) => has(ts) ? dur(now - ts) + " ago" : "Never";

  function sigInfo(dbm) {
    if (!has(dbm)) return { label: NA, cls: "" };
    if (dbm >= -60) return { label: "Strong", cls: "good" };
    if (dbm >= -70) return { label: "Fair", cls: "warn" };
    return { label: "Weak", cls: "bad" };
  }
  function internet(n) {
    if (n.login_detect && n.connectivity === "portal") return { text: "Login page needed", cls: "warn" };
    if (n.internet === true) return { text: "Online", cls: "good" };
    if (n.via === "gateway") return { text: "Router only, no internet", cls: "warn" };
    if (n.internet === false) return { text: "Offline", cls: "bad" };
    return { text: "Checking…", cls: "" };
  }

  async function api(path, body) {
    const opts = { credentials: "same-origin", cache: "no-store" };
    if (body !== undefined) {
      opts.method = "POST";
      opts.headers = { "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest" };
      opts.body = JSON.stringify(body);
    }
    const r = await fetch(path, opts);
    let data = {};
    try { data = await r.json(); } catch (e) {}
    return { status: r.status, data: data || {} };
  }

  function showPopup(msg, isErr, ms) {
    const p = $("popup");
    p.textContent = msg;
    p.className = "popup" + (isErr ? " err" : " ok");
    p.hidden = false;
    clearTimeout(popupTimer);
    popupTimer = setTimeout(() => { p.hidden = true; }, ms || 2500);
  }

  // ── Login ────────────────────────────────────────────────────────────
  function showLogin(msg) {
    stopPolling();
    if (aimTimer) aimStop();
    logEntries = []; logSeq = 0;
    $("app").hidden = true;
    $("login").hidden = false;
    $("login-err").textContent = msg || "";
    $("login-pw").focus();
  }
  function showApp() {
    $("login").hidden = true;
    $("app").hidden = false;
    startPolling();
  }
  $("login-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const pw = $("login-pw").value;
    if (!pw) { $("login-err").textContent = "Enter the root password."; return; }
    $("login-btn").disabled = true;
    $("login-err").textContent = "";
    try {
      const r = await api("/api/login", { password: pw });
      if (r.status === 200) { $("login-pw").value = ""; showApp(); }
      else $("login-err").textContent = r.data.error || ("Login failed (" + r.status + ").");
    } catch (e) {
      $("login-err").textContent = "Can't reach wifimon.";
    } finally {
      $("login-btn").disabled = false;
    }
  });

  // ── Polling (paused while the tab is hidden) ────────────────────────
  function startPolling() { if (!polling) { polling = true; tick(); } }
  function stopPolling() { polling = false; clearTimeout(pollTimer); }
  async function tick() {
    clearTimeout(pollTimer);
    if (!polling) return;
    try {
      const r = await api("/api/status");
      if (r.status === 401) { showLogin("Your session ended. Log in again."); return; }
      if (r.status === 200) { render(r.data); $("h-stale").hidden = true; }
      else $("h-stale").hidden = false;
    } catch (e) {
      $("h-stale").hidden = false;
    }
    if (polling && !document.hidden) pollTimer = setTimeout(tick, POLL_MS);
  }
  document.addEventListener("visibilitychange", () => {
    if (!polling) return;
    clearTimeout(pollTimer);
    if (!document.hidden) tick();
  });

  // ── Rendering ───────────────────────────────────────────────────────
  function fillKv(dl, rows) {
    dl.textContent = "";
    for (const [k, v] of rows) {
      const dt = document.createElement("dt"); dt.textContent = k;
      const dd = document.createElement("dd"); dd.textContent = v;
      dl.append(dt, dd);
    }
  }

  function detailGroups(d) {
    const w = d.wifi || {}, n = d.net || {}, wd = d.watchdog || {}, now = d.now;
    const blocked = w.rfkill_hard ? "Yes (hardware switch)"
                  : w.rfkill_soft ? "Yes (software)"
                  : w.rfkill_soft === false ? "No" : NA;
    let reTry = "Never";
    if (has(wd.last_reconnect_at)) {
      reTry = (wd.last_reconnect_ssid || "") + ", " + ago(wd.last_reconnect_at, now)
            + (wd.last_reconnect_ok === true ? " (worked)" : wd.last_reconnect_ok === false ? " (failed)" : "");
    }
    return [
      ["Connection", [
        ["Network name", val(w.ssid)],
        ["Saved profile", val(w.profile)],
        ["Access point (BSSID)", val(w.bssid)],
        ["Band / channel", has(w.band) ? w.band + (has(w.channel) ? ", channel " + w.channel : "") : NA],
        ["Security", val(w.security)],
        ["Connected for", dur(w.connected_secs)],
        ["Interface", val(w.iface) + (has(w.operstate) ? " (" + w.operstate + ")" : "")],
        ["Interface MAC", val(w.mac)],
      ]],
      ["Signal", [
        ["Strength", has(w.signal_dbm) ? w.signal_dbm + " dBm, " + sigInfo(w.signal_dbm).label.toLowerCase() : NA],
        ["Strength (%)", val(w.signal_pct, "%")],
        ["Link quality", val(w.link_quality)],
        ["Noise", val(w.noise_dbm, " dBm")],
        ["Receive speed", mbit(w.rx_bitrate)],
        ["Send speed", mbit(w.tx_bitrate)],
        ["Send retries", val(w.tx_retries)],
        ["Failed sends", val(w.tx_failed)],
        ["Beacon loss", val(w.beacon_loss)],
      ]],
      ["Network", [
        ["IP address", has(w.ip4) ? w.ip4 + (has(w.ip4_prefix) ? "/" + w.ip4_prefix : "") : NA],
        ["Gateway", val(w.gateway)],
        ["DNS servers", (w.dns && w.dns.length) ? w.dns.join(", ") : NA],
        ["Internet check", internet(n).text + (has(n.ping_target) ? " (pings " + n.ping_target + ")" : "")],
        ["Ping time", val(n.ping_ms, " ms")],
        ["Login-page check", n.login_detect ? val(n.connectivity) : "Off (Watchdog settings)"],
        ["Received since boot", bytes(w.rx_bytes)],
        ["Sent since boot", bytes(w.tx_bytes)],
        ["Download rate", rate(w.rx_rate)],
        ["Upload rate", rate(w.tx_rate)],
      ]],
      ["Pi health", [
        ["WiFi radio", yesno(w.radio, "On", "Off")],
        ["Radio blocked (rfkill)", blocked],
        ["Country code", !has(w.country) ? NA : w.country === "00" ? "Not set (00), WiFi may be limited" : w.country + (COUNTRY[w.country] ? " (" + COUNTRY[w.country] + ")" : "")],
        ["Power save", w.power_save === true ? "On (can cause dropouts)" : yesno(w.power_save, "On", "Off")],
      ]],
      ["WiFi health (today)", healthRows(d)],
      ["WiFi chips", chipRows(d)],
      ["Watchdog", [
        ["Last good network", val(wd.last_good_ssid)],
        ["Last connection drop", ago(wd.last_drop_at, now)],
        ["Last restored", ago(wd.last_restore_at, now)],
        ["Reconnect attempts", val(wd.reconnect_attempts) + " since service start"],
        ["Last reconnect try", reTry],
        ["Networks for auto-reconnect", val(wd.networks_configured)],
      ]],
    ];
  }

  // ── WiFi health (v5.19) ─────────────────────────────────────────────
  function roamText(rm) {
    const w = (x) => x === true ? "Off" : x === false ? "On" : "Unknown";
    const now = w(rm.roam_off_now), next = rm.roam_off_next_boot ? "Off" : "On";
    return "Now: " + now + (rm.roam_off_now !== null && next !== now ? ", after reboot: " + next : "");
  }
  function healthRows(d) {
    const h = d.health || {}, rm = h.roam || {};
    return [
      ["Brief blips", val(h.blips) + " (missed checks that came back by themselves)"],
      ["Connection drops", val(h.drops)],
      ["WiFi chip stalls", h.chip_stalls === null || h.chip_stalls === undefined ? "n/a (needs the kernel log)" : String(h.chip_stalls)],
      ["Last chip stall", has(h.last_stall_at) ? ago(h.last_stall_at, d.now) : "None today"],
      ["Last chip message", val(h.last_stall_line)],
      ["Chip roaming", rm.driver === "brcmfmac" ? roamText(rm) : "n/a (" + (rm.driver || "unknown driver") + ")"],
    ];
  }
  // ── WiFi chips (v5.20) ──────────────────────────────────────────────
  const NOT_SAID = "Not announced by the router";
  function chipRows(d) {
    const w = d.wifi || {}, c = w.chips || {}, pi = c.pi || {}, ap = c.ap;
    let piChip = NA;
    if (pi.chip || pi.maker) piChip = [pi.chip, pi.maker ? "(" + pi.maker + ")" : ""].filter(Boolean).join(" ");
    if (pi.usb_id) piChip += " [USB " + pi.usb_id + "]";
    const rows = [
      ["This Pi's WiFi chip", piChip + (pi.source ? " — from " + pi.source : "")],
      ["Driver", val(pi.driver) + (pi.bus ? " (" + pi.bus + ")" : "")],
      ["Chip firmware", val(pi.firmware)],
    ];
    if (!has(w.ssid)) { rows.push(["Router", "Not connected"]); return rows; }
    if (!ap) { rows.push(["Router", "No details cached yet (they appear after the Pi's next WiFi scan)"]); return rows; }
    const wp = ap.wps || {};
    const model = [wp.maker, wp.model, wp.model_number].filter(Boolean);
    rows.push(["Router maker / model", model.length ? model.join(" ") : NOT_SAID]);
    if (wp.device_name) rows.push(["Router device name", wp.device_name]);
    rows.push(["Router's WiFi chip (best guess)", (ap.chip_guess && ap.chip_guess.length)
      ? ap.chip_guess.join(", ") + " (from the tags it broadcasts)" : NOT_SAID]);
    rows.push(["Maker of its hardware address", ap.local_mac ? "None (the router set this address itself)"
      : ap.mac_vendor ? ap.mac_vendor : "Unknown (no maker list installed on this Pi)"]);
    return rows;
  }
  function todayLine(h) {
    if (!h || h.blips === undefined) return "";
    const n = (x, one, many) => x + " " + (x === 1 ? one : many);
    const parts = [n(h.blips || 0, "brief blip", "brief blips"), n(h.drops || 0, "drop", "drops")];
    if (h.chip_stalls !== null && h.chip_stalls !== undefined) parts.push(n(h.chip_stalls, "WiFi chip stall", "WiFi chip stalls"));
    return "Today: " + parts.join(" · ");
  }
  $("roam-toggle").addEventListener("click", async () => {
    const rm = ((lastData || {}).health || {}).roam || {};
    const off = !rm.roam_off_next_boot;
    if (!confirm(off ? "Stop the WiFi chip's own roaming after the next reboot?\n\nGood with one router. With several access points for the same network, the node will stay on the first one it joins."
                     : "Let the WiFi chip roam again after the next reboot?")) return;
    await post("/api/roaming", { off: off, confirm: true });
  });

  function renderDetails(d) {
    const box = $("details");
    box.textContent = "";
    for (const [title, rows] of detailGroups(d)) {
      const sec = document.createElement("section");
      sec.className = "group";
      const h = document.createElement("h3");
      h.textContent = title;
      const dl = document.createElement("dl");
      dl.className = "kv";
      fillKv(dl, rows);
      sec.append(h, dl);
      box.appendChild(sec);
    }
  }

  // ── WiFi country code (v5.15) ───────────────────────────────────────
  let COUNTRY = {};
  async function loadCountries() {
    if (Object.keys(COUNTRY).length) return;
    try { const r = await api("/api/countries"); if (r.status === 200) COUNTRY = r.data.countries || {}; } catch (e) {}
  }
  async function openCountry() {
    await loadCountries();
    const sel = $("cc-sel");
    if (!sel.options.length) {
      for (const [code, name] of Object.entries(COUNTRY).sort((a, b) => a[1].localeCompare(b[1]))) {
        const o = document.createElement("option");
        o.value = code; o.textContent = name + " (" + code + ")";
        sel.appendChild(o);
      }
    }
    const cur = ((lastData || {}).wifi || {}).country;
    const region = ((navigator.language || "").split("-")[1] || "").toUpperCase();
    sel.value = COUNTRY[cur] ? cur : (COUNTRY[region] ? region : "US");
    $("cc-form").hidden = false;
    sel.focus();
  }
  $("cc-change").addEventListener("click", openCountry);
  $("btn-cc-fix").addEventListener("click", () => {
    showTab("devices");
    openCountry();
    if ($("cc-box").scrollIntoView) $("cc-box").scrollIntoView({ block: "nearest" });
  });
  $("cc-cancel").addEventListener("click", () => { $("cc-form").hidden = true; });
  $("cc-form").addEventListener("submit", (ev) => ev.preventDefault());
  $("cc-set").addEventListener("click", async () => {
    const code = $("cc-sel").value;
    if (!confirm("Set the WiFi country code to " + COUNTRY[code] + " (" + code + ")?\n\nIf the channel in use isn't allowed there, "
        + "the WiFi drops briefly. If this page can't reach the node within 1 minute, the old code comes back.")) return;
    const r = await post("/api/country", { code: code, confirm: true });
    if (r && r.status < 300) $("cc-form").hidden = true;
  });
  loadCountries();

  function setDetails(open) {
    detailsOpen = open;
    $("details").hidden = !open;
    $("btn-details").setAttribute("aria-expanded", String(open));
    $("btn-details").textContent = open ? "Fewer details" : "More details";
    try { localStorage.setItem("wifimon.details", open ? "open" : "closed"); } catch (e) {}
    if (open && lastData) renderDetails(lastData);
  }
  $("btn-details").addEventListener("click", () => setDetails(!detailsOpen));

  function renderStatus(d) {
    const w = d.wifi || {}, n = d.net || {};
    const ssidEl = $("s-ssid");
    ssidEl.textContent = has(w.ssid) ? w.ssid : "Not connected";
    ssidEl.classList.toggle("dim", !has(w.ssid));
    const sub = [];
    if (has(w.band)) sub.push(w.band + (has(w.channel) ? ", channel " + w.channel : ""));
    if (has(w.security)) sub.push(w.security);
    $("s-sub").textContent = sub.join(", ");

    const s = sigInfo(w.signal_dbm);
    const pct = has(w.signal_dbm) ? Math.max(0, Math.min(100, (w.signal_dbm + 90) / 60 * 100)) : 0;
    $("m-fill").style.width = pct + "%";
    $("m-fill").className = "meter-fill " + s.cls;
    $("s-meter").setAttribute("aria-label", "Signal strength: " + (has(w.signal_dbm) ? w.signal_dbm + " dBm, " + s.label : "unknown"));
    $("s-sig").textContent = has(w.signal_dbm) ? w.signal_dbm + " dBm, " + s.label.toLowerCase() : NA;
    $("s-sig").className = "v " + s.cls;

    $("s-ip").textContent = val(w.ip4);
    const net = internet(n);
    $("s-net").textContent = net.text + (net.cls === "good" && has(n.ping_ms) ? ", " + n.ping_ms + " ms" : "");
    $("s-net").className = "v " + net.cls;

    // v5.19: today's WiFi health line + chip roaming box
    const tl = todayLine(d.health);
    $("s-today").textContent = tl;
    $("s-today").hidden = !tl;
    const rmx = (d.health || {}).roam || {};
    $("roam-box").hidden = rmx.driver !== "brcmfmac";
    if (rmx.driver === "brcmfmac") {
      $("roam-now").textContent = roamText(rmx);
      $("roam-toggle").textContent = rmx.roam_off_next_boot ? "Allow chip roaming" : "Stop chip roaming";
    }
    $("roam-toggle").disabled = locked(d);
    // v5.15: country code block + Fix warning
    $("cc-now").textContent = !has(w.country) ? NA : w.country === "00" ? "Not set" : w.country + (COUNTRY[w.country] ? " (" + COUNTRY[w.country] + ")" : "");
    $("s-cc").hidden = w.country !== "00";
    $("cc-change").disabled = locked(d);
    $("btn-cc-fix").disabled = locked(d);
    // v5.7: power-save offer + Reconnect now
    const sv = d.saved || {}, lockNow = locked(d);
    const savedNames = new Set((sv.networks || []).map((x) => x.ssid));
    $("s-ps").hidden = !(w.power_save === true && sv.nm);
    $("btn-ps-cur").disabled = lockNow || !has(w.ssid) || !savedNames.has(w.ssid);
    $("btn-ps-all").disabled = lockNow;
    $("btn-reconnect").disabled = lockNow || !has(w.ssid) || !savedNames.has(w.ssid);
    if (detailsOpen) renderDetails(d);
  }

  function drawTimer(prefix, remaining, total, idleText, idleCls) {
    const el = $(prefix);
    if (has(remaining)) {
      el.className = "timer active";
      $(prefix + "-val").textContent = "Shutdown in " + clock(remaining);
      $(prefix + "-fill").style.width = Math.min(100, (total - remaining) / total * 100) + "%";
    } else {
      el.className = "timer " + (idleCls || "");
      $(prefix + "-val").textContent = idleText;
      $(prefix + "-fill").style.width = "0%";
    }
  }
  function drawTimers() {
    if (!timers) return;
    const gone = (performance.now() - timers.at) / 1000;
    const left = (r) => has(r) ? Math.max(0, r - gone) : null;
    const grace = left(timers.grace);
    const g = $("w-grace");
    if (has(grace) && grace > 0) {
      g.textContent = "Shutdown timer paused for " + clock(grace) + " after a change from this page.";
      g.hidden = false;
    } else {
      g.hidden = true;
    }
    if (has(grace) && grace > 0 && !has(timers.conn) && timers.connected !== true) {
      drawTimer("t-conn", null, timers.connTotal, "Paused, " + clock(grace), "paused");
    } else {
      drawTimer("t-conn", left(timers.conn), timers.connTotal, timers.connIdle, timers.connIdleCls);
    }
    drawTimer("t-lowv", left(timers.lowv), timers.lowvTotal, timers.lowvIdle, timers.lowvIdleCls);
  }
  setInterval(() => { drawTimers(); drawPending(); }, 1000);

  function renderWatchdog(d) {
    const wd = d.watchdog || {}, p = d.power || {};
    timers = {
      at: performance.now(),
      conn: wd.no_conn_remaining, connTotal: wd.no_conn_total,
      connIdle: wd.wifi_on === false ? "Watchdog off"
        : !wd.networks_configured ? "No saved networks"
        : wd.net_reboot_held ? "Reboot limit reached, still trying"
        : wd.connected === true ? "Connected" : "Checking…",
      connIdleCls: wd.wifi_active && wd.connected === true ? "" : "idle",
      lowv: wd.lowv_remaining, lowvTotal: wd.lowv_total,
      lowvIdle: wd.voltage_on === false ? "Watchdog off" : "Normal",
      lowvIdleCls: wd.voltage_on === false ? "idle" : "",
      grace: (d.control || {}).grace_remaining, connected: wd.connected,
    };
    drawTimers();
    const rules = [];
    const nr = wd.net_reboots || {};
    if (wd.wifi_active) rules.push(wd.net_action === "poweroff"
      ? "Shuts the node down after " + dur(wd.no_conn_total) + " with no connection."
      : "Reboots the node after " + dur(wd.no_conn_total) + " with no connection (at most "
        + (nr.limit || 3) + " times in " + Math.round((nr.window_secs || 21600) / 3600)
        + " hours; after that it stays up and keeps trying).");
    if (wd.voltage_on !== false) rules.push("Shuts the node down after " + dur(wd.lowv_total)
      + " of low voltage (below " + wd.low_v_threshold + " V core).");
    $("w-rules").textContent = rules.length
      ? rules.join(" ")
        + (wd.wifi_on === false ? " The WiFi watchdog is off: no reconnects, nothing happens on a lost connection."
          : !wd.wifi_active ? " The WiFi watchdog is waiting for a saved network: no reconnects, nothing happens on a lost connection until one is added." : "")
        + (wd.voltage_on === false ? " The voltage watchdog is off: no shutdown on low voltage." : "")
      : wd.wifi_on !== false && !wd.wifi_active
        ? "The WiFi watchdog is waiting for a saved network, and the voltage watchdog is off: wifimon only watches until a network is added."
        : "Both watchdogs are off: wifimon only watches. It won't reconnect the WiFi or shut the node down.";
    fillKv($("w-kv"), [
      ["Core voltage", val(p.volts, " V")],
      ["Under-voltage now", yesno(p.undervoltage_now)],
      ["Under-voltage since boot", yesno(p.undervoltage_seen)],
      ["CPU throttled now", yesno(p.throttled_now)],
      ["Trying to reconnect", yesno(wd.reconnecting)],
      ["Reboots for a lost network", netRebootText(wd)],
      ["Hardware watchdog", hwText(wd.hw)],
      ["Shutdown report", wd.recording
        ? "Recording details (" + wd.recording.count + " snapshots since " + stamp(wd.recording.started_at) + ")"
        : "Not needed right now"],
    ]);
  }

  function netRebootText(wd) {
    const nr = wd.net_reboots;
    if (!nr) return "—";
    let t = nr.count + " of " + nr.limit + " in the last " + Math.round(nr.window_secs / 3600) + " hours";
    if (nr.count && nr.reset_at) t += " (one frees up " + stamp(nr.reset_at) + ")";
    if (wd.net_action === "poweroff") t += "; set to Power off";
    return t;
  }

  function hwText(hw) {
    if (!hw) return "—";
    if (hw.conflict) return "Run by " + hw.conflict;
    if (!hw.device) return "Not found on this Pi";
    const secs = hw.runtime_secs;
    if (secs === null || secs === undefined) return hw.on ? "On (systemd state unknown)" : "Off";
    if (secs > 0) return "On: reboots if the Pi freezes for " + Math.round(secs) + " s"
      + (hw.on && hw.file ? "" : " (set outside wifimon)");
    return hw.on ? "Turning on (after the next reboot at the latest)" : "Off";
  }

  function renderAlerts(d) {
    const a = d.alerts;
    if (!a) return;
    let t = a.enabled ? "On: " + (a.kind === "webhook" ? "webhook" : "ntfy") + " to " + a.url : "Off. Nothing is sent.";
    if (a.queued) t += " · " + a.queued + " waiting to send";
    if (a.last && a.last.at) t += " · last try " + stamp(a.last.at) + (a.last.ok ? " sent" : " failed (" + a.last.error + ")");
    $("al-state").textContent = t;
    $("al-test").disabled = !a.url;
  }
  function fillAlerts() {
    const a = (lastData && lastData.alerts) || {};
    $("al-on").checked = !!a.enabled;
    $("al-kind").value = a.kind || "ntfy";
    $("al-url").value = a.url || "";
    $("al-token").value = "";
    $("al-clear").checked = false;
    $("al-token").placeholder = a.token_set ? "a token is saved -- leave blank to keep it" : "none";
    const box = $("al-events");
    box.textContent = "";
    for (const [k, label] of (a.event_list || [])) {
      const l = document.createElement("label");
      l.className = "check";
      const c = document.createElement("input");
      c.type = "checkbox"; c.dataset.ev = k; c.checked = (a.events || {})[k] !== false;
      l.append(c, " " + label);
      box.append(l, document.createElement("br"));
    }
    $("al-err").textContent = "";
  }
  $("btn-alerts").addEventListener("click", () => { fillAlerts(); $("al-form").hidden = false; $("al-url").focus(); });
  $("al-cancel").addEventListener("click", () => { $("al-form").hidden = true; $("al-token").value = ""; });
  $("al-form").addEventListener("submit", (ev) => ev.preventDefault());
  $("al-save").addEventListener("click", async () => {
    const events = {};
    $("al-events").querySelectorAll("input[data-ev]").forEach(c => { events[c.dataset.ev] = c.checked; });
    const values = { enabled: $("al-on").checked, kind: $("al-kind").value, url: $("al-url").value.trim(), events: events };
    if ($("al-clear").checked) values.clear_token = true;
    else if ($("al-token").value) values.token = $("al-token").value;
    const r = await post("/api/alerts", { confirm: true, values: values });
    if (r && r.status === 200) { $("al-form").hidden = true; $("al-token").value = ""; }
    else if (r) $("al-err").textContent = r.data.error || "";
  });
  $("al-test").addEventListener("click", () => {
    if (!confirm("Send a test alert now?")) return;
    post("/api/alerts/test", { confirm: true });
  });

  function renderTunnelGuard(d) {
    const g = d.tunnel_guard;
    if (!g) return;
    const names = { healthy: "Healthy", watching: "Watching", acting: "Acting", "backing off": "Backing off",
                    "gave up": "Gave up for this boot", waiting: "Waiting", paused: "Paused", idle: "Idle",
                    off: "Off", starting: "Starting" };
    $("tg-state").textContent = (names[g.state] || g.state) + (g.detail ? ": " + g.detail : "");
    const kv = $("tg-kv");
    kv.textContent = "";
    const rows = [["Last handshake", g.hs_age === null || g.hs_age === undefined ? "unknown" : (g.hs_age < 0 ? "never" : g.hs_age + " s ago")],
                  ["Tries this boot", String(g.tries || 0) + " of 6"]];
    if (g.next_at) rows.push(["Next try", stamp(g.next_at)]);
    if (g.last_at) rows.push(["Last action", stamp(g.last_at) + ": " + (g.last_action || "") + " -> " + (g.last_result || "")]);
    for (const [k, v] of rows) {
      const dt = document.createElement("dt"); dt.textContent = k;
      const dd = document.createElement("dd"); dd.textContent = v;
      kv.append(dt, dd);
    }
  }
  function fillTunnelGuard() {
    const s = ((lastData && lastData.tunnel_guard) || {}).settings || {};
    $("tg-on").checked = s.enabled !== false;
    $("tg-bad").value = s.bad_checks || 3;
    $("tg-delay").value = s.boot_delay || 300;
    $("tg-dv").checked = s.restart_dv !== false;
    $("tg-err").textContent = "";
  }
  $("btn-tg").addEventListener("click", () => { fillTunnelGuard(); $("tg-form").hidden = false; });
  $("tg-cancel").addEventListener("click", () => { $("tg-form").hidden = true; });
  $("tg-form").addEventListener("submit", (ev) => ev.preventDefault());
  $("tg-save").addEventListener("click", async () => {
    const values = { enabled: $("tg-on").checked, restart_dv: $("tg-dv").checked,
                     bad_checks: parseInt($("tg-bad").value, 10), boot_delay: parseInt($("tg-delay").value, 10) };
    if (!values.enabled && !confirm("Turn the tunnel watchdog off? A tunnel that loses its handshake will then stay down until you fix it.")) return;
    const r = await post("/api/tunnel_guard", { confirm: true, values: values });
    if (r && r.status === 200) $("tg-form").hidden = true;
    else if (r) $("tg-err").textContent = (r.data && r.data.error) || "";
  });

  function renderService(d) {
    const sv = d.service || {}, w = d.wifi || {};
    $("h-host").textContent = sv.host || "";
    // v5.5: the red badge only when HTTPS was switched on but isn't running.
    const tls = $("h-tls");
    tls.hidden = !sv.tls && !sv.tls_wanted;
    tls.textContent = sv.tls ? "HTTPS" : "Not encrypted";
    tls.className = "badge " + (sv.tls ? "good" : "bad");
    fillKv($("v-kv"), [
      ["Version", val(sv.version)],
      ["Running for", dur(sv.uptime_secs)],
      ["Connection", sv.tls ? "Encrypted (HTTPS)" : sv.tls_wanted ? "Not encrypted (HTTPS failed to start)" : "Plain HTTP"],
      ["WiFi tool", val(w.backend)],
      ["System", val(w.system)],
      ["Running as root", yesno(sv.is_root)],
      ["Started by systemd", yesno(sv.systemd)],
    ]);
    $("btn-restart").disabled = !sv.systemd;
    $("btn-restart").title = sv.systemd ? "" : "Only works when wifimon runs as a service";
  }

  function renderPortal(d) {
    const n = d.net || {}, box = $("portal");
    if (n.login_detect && n.connectivity === "portal") {
      box.textContent = ((d.wifi || {}).ssid || "This network") + " wants a login page (like hotel or guest WiFi) before it lets the node online. "
        + "The node can't fill that page in by itself. Use another network, or ask for one without a login page.";
      box.hidden = false;
    } else {
      box.hidden = true;
    }
  }

  function renderBanner(d) {
    renderPortal(d);
    const s = d.shutdown, b = $("banner");
    if (s && s.active) {
      b.textContent = (s.action === "reboot" ? "This node is rebooting: " : "This node is shutting down: ")
        + (s.reason || "watchdog triggered");
      b.hidden = false;
    } else {
      b.hidden = true;
    }
  }

  // ── Radio & device card (v5.1) ──────────────────────────────────────
  const DEV_MODE_ASK = {
    auto: (n) => "Set " + n + " to Auto? NetworkManager decides when it connects.",
    on: (n) => "Set " + n + " to Keep on? wifimon will keep it joined to a saved network.",
    off: (n) => "Set " + n + " to Keep off? wifimon will disconnect it and keep it off, even after a reboot."
  };
  function stateText(dv) {
    const st = has(dv.state) ? dv.state : "unknown";
    return has(dv.connection) ? st + " to " + dv.connection : st;
  }
  function renderRadio(d) {
    const ctl = d.control || {}, w = d.wifi || {};
    const locked = busy || !ctl.available || !!ctl.pending || !!(d.job && d.job.state === "running");
    const note = $("r-note");
    if (!ctl.available) {
      note.textContent = "These controls need NetworkManager (nmcli) or wpa_supplicant (wpa_cli), and neither is running on this node.";
      note.hidden = false;
    } else if (ctl.pending) {
      note.textContent = "Waiting for the last change to be kept or undone.";
      note.hidden = false;
    } else if (ctl.nm === false) {
      note.textContent = "Keep on and Keep off, for WiFi and wired adapters, need NetworkManager (nmcli), which isn't running on this node.";
      note.hidden = false;
    } else {
      note.hidden = true;
    }
    const radio = $("r-radio"), rb = $("btn-radio");
    radio.textContent = yesno(w.radio, "On", "Off");
    radio.className = "v " + (w.radio === true ? "good" : w.radio === false ? "bad" : "");
    rb.textContent = w.radio === false ? "Turn on" : "Turn off";
    rb.className = w.radio === false ? "" : "danger";
    rb.disabled = locked || !has(w.radio);

    const box = $("r-devs");
    box.textContent = "";
    const devs = d.devices || [];
    if (!devs.length) {
      const p = document.createElement("p");
      p.className = "muted";
      p.textContent = "No WiFi devices found.";
      box.appendChild(p);
    }
    for (const dv of devs) {
      const row = document.createElement("div");
      row.className = "dev";
      const head = document.createElement("div");
      head.className = "dev-head";
      const name = document.createElement("span");
      name.className = "dev-name";
      name.textContent = dv.device;
      head.appendChild(name);
      if (dv.watched) {
        const b = document.createElement("span");
        b.className = "badge good";
        b.textContent = "In use";
        head.appendChild(b);
      }
      if (dv.mode === "on" || dv.mode === "off") {
        const b = document.createElement("span");
        b.className = "badge " + (dv.mode === "on" ? "cyan" : "muted");
        b.textContent = dv.mode === "on" ? "Kept on" : "Kept off";
        head.appendChild(b);
      }
      const st = document.createElement("div");
      st.className = "dev-state";
      st.textContent = stateText(dv);
      const acts = document.createElement("div");
      acts.className = "actions";
      if (String(dv.state || "").startsWith("connected") && dv.mode !== "on") {
        const btn = document.createElement("button");
        btn.type = "button"; btn.className = "danger"; btn.textContent = "Disconnect";
        btn.disabled = locked;
        btn.addEventListener("click", () => doChange("/api/device/disconnect", { device: dv.device },
          "Disconnect " + dv.device + (has(dv.connection) ? " from " + dv.connection : "") + "?", dv.device));
        acts.appendChild(btn);
      }
      if (!dv.watched && dv.mode !== "off") {
        const btn = document.createElement("button");
        btn.type = "button"; btn.textContent = "Use this device";
        btn.disabled = locked;
        btn.addEventListener("click", () => doChange("/api/device/switch", { device: dv.device },
          "Switch WiFi to " + dv.device + "? The watchdog will follow the new device.", null));
        acts.appendChild(btn);
      }
      row.append(head, st);
      if (dv.mode_note) {
        const n = document.createElement("div");
        n.className = "dev-note";
        n.textContent = dv.mode_note;
        row.appendChild(n);
      }
      if (dv.hw) {
        const seg = document.createElement("div");
        seg.className = "seg";
        seg.setAttribute("role", "group");
        seg.setAttribute("aria-label", dv.device + " setting");
        for (const [m, label] of [["auto", "Auto"], ["on", "Keep on"], ["off", "Keep off"]]) {
          const b = document.createElement("button");
          b.type = "button"; b.textContent = label;
          const cur = (dv.mode || "auto") === m;
          b.setAttribute("aria-pressed", String(cur));
          b.disabled = locked || !ctl.nm || cur || (m === "off" && dv.watched);
          if (m === "off" && dv.watched) b.title = "The watchdog is using this adapter. Use another one first.";
          b.addEventListener("click", () => doChange("/api/device/mode", { device: dv.device, mode: m },
            DEV_MODE_ASK[m](dv.device), m === "off" ? dv.device : "-", !(m === "off" && /^connect/.test(dv.state || ""))));
          seg.appendChild(b);
        }
        row.appendChild(seg);
      }
      if (acts.childNodes.length) row.appendChild(acts);
      box.appendChild(row);
    }
    const ebox = $("r-eth");
    ebox.textContent = "";
    const eths = d.eth_devices || [];
    if (!eths.length) {
      const p = document.createElement("p");
      p.className = "muted";
      p.textContent = "No wired (Ethernet) adapters found.";
      ebox.appendChild(p);
    }
    for (const dv of eths) {
      const row = document.createElement("div");
      row.className = "dev";
      const head = document.createElement("div");
      head.className = "dev-head";
      const name = document.createElement("span");
      name.className = "dev-name";
      name.textContent = dv.device;
      head.appendChild(name);
      if (dv.cable === true || dv.cable === false) {
        const b = document.createElement("span");
        b.className = "badge " + (dv.cable ? "good" : "muted");
        b.textContent = dv.cable ? "Cable in" : "No cable";
        head.appendChild(b);
      }
      if (dv.mode === "on" || dv.mode === "off") {
        const b = document.createElement("span");
        b.className = "badge " + (dv.mode === "on" ? "cyan" : "muted");
        b.textContent = dv.mode === "on" ? "Kept on" : "Kept off";
        head.appendChild(b);
      }
      const st = document.createElement("div");
      st.className = "dev-state";
      st.textContent = stateText(dv);
      row.append(head, st);
      if (dv.mode_note) {
        const n = document.createElement("div");
        n.className = "dev-note";
        n.textContent = dv.mode_note;
        row.appendChild(n);
      }
      if (dv.hw) {
        const seg = document.createElement("div");
        seg.className = "seg";
        seg.setAttribute("role", "group");
        seg.setAttribute("aria-label", dv.device + " setting");
        for (const [m, label] of [["auto", "Auto"], ["on", "Keep on"], ["off", "Keep off"]]) {
          const b = document.createElement("button");
          b.type = "button"; b.textContent = label;
          const cur = (dv.mode || "auto") === m;
          b.setAttribute("aria-pressed", String(cur));
          b.disabled = locked || !ctl.nm || cur;
          b.addEventListener("click", () => doChange("/api/device/mode", { device: dv.device, mode: m },
            ETH_MODE_ASK[m](dv.device), m === "off" ? dv.device : "-", !(m === "off" && /^connect/.test(dv.state || ""))));
          seg.appendChild(b);
        }
        row.appendChild(seg);
      }
      ebox.appendChild(row);
    }
    for (const ab of (d.adapters_absent || [])) {
      const row = document.createElement("div");
      row.className = "dev";
      const head = document.createElement("div");
      head.className = "dev-head";
      const name = document.createElement("span");
      name.className = "dev-name";
      name.textContent = ab.name + " (" + ab.key.replace(/^if:/, "") + ")";
      const b = document.createElement("span");
      b.className = "badge muted";
      b.textContent = "Not plugged in";
      head.append(name, b);
      const st = document.createElement("div");
      st.className = "dev-state";
      st.textContent = "Set to " + (ab.mode === "on" ? "Keep on" : "Keep off") + ". The setting comes back if this adapter is plugged in again.";
      const acts = document.createElement("div");
      acts.className = "actions";
      const fb = document.createElement("button");
      fb.type = "button"; fb.textContent = "Forget";
      fb.disabled = busy;
      fb.addEventListener("click", () => {
        if (confirm("Forget the setting for " + ab.name + " (" + ab.key + ")?")) post("/api/device/forget", { key: ab.key });
      });
      acts.appendChild(fb);
      row.append(head, st, acts);
      box.appendChild(row);
    }
    $("r-rules").textContent = "Auto: NetworkManager decides. Keep on: wifimon rejoins the adapter if it drops "
      + "(the adapter in use is reconnected by the watchdog). Keep off: wifimon keeps the adapter disconnected, "
      + "even after a reboot. Wired adapters work the same way: Keep on brings the cable connection up again "
      + "when it drops, and Keep off disconnects it. Settings follow the adapter itself, even if its name changes. "
      + "Keep off on the adapter you reach this page through cuts you off until the change undoes itself. "
      + "Turning the radio off, disconnecting, switching devices, or setting a connected adapter to Keep off undoes itself after "
      + dur(ctl.undo_secs) + " unless this page can still reach the node. The watchdog's shutdown timer pauses for "
      + dur(ctl.grace_total) + " after any change here.";
  }

  function drawPending() {
    const box = $("pending");
    if (!pendingView) { box.hidden = true; return; }
    const p = pendingView.p;
    let text = p.desc + ". ";
    if (!p.armed) text += "Working on it…";
    else {
      const left = Math.max(0, p.remaining - (performance.now() - pendingView.at) / 1000);
      text += "Undoes itself in " + clock(left) + " unless this page can still reach the node.";
      if (p.open_url) text += " New address: " + p.open_url;
    }
    $("p-text").textContent = text;
    box.hidden = false;
  }

  // The first successful poll at least a few seconds after a change proves
  // the browser can still reach the node, so the change is kept.
  function handleControl(d) {
    const ctl = d.control || {}, p = ctl.pending;
    pendingView = p ? { p: p, at: performance.now() } : null;
    drawPending();
    if (p && p.armed && p.keep_after <= 0 && keepSent !== p.id) {
      keepSent = p.id;
      api("/api/change/keep", { id: p.id })
        .then((r) => { if (r.status === 200) { showPopup(r.data.message); tick(); } else keepSent = null; })
        .catch(() => { keepSent = null; });
    }
    renderUndone(ctl.last_result);
  }
  let undoneId = null;
  function renderUndone(last) {
    let seen = null;
    try { seen = localStorage.getItem("wifimon.seenResult"); } catch (e) {}
    const show = !!last && last.outcome === "undone" && last.by !== "user" && last.id !== undoneId && last.id !== seen;
    if (show) $("undone-text").textContent = "Change undone: " + last.desc + " (" + last.message + ")";
    $("undone").hidden = !show;
  }
  $("undone-close").addEventListener("click", () => {
    const last = ((lastData || {}).control || {}).last_result;
    if (last) {
      undoneId = last.id;
      try { localStorage.setItem("wifimon.seenResult", last.id); } catch (e) {}
    }
    $("undone").hidden = true;
    if (lastData) renderDots(lastData);
  });

  const ETH_MODE_ASK = {
    auto: (n) => "Set " + n + " to Auto? NetworkManager decides when it connects.",
    on: (n) => "Set " + n + " to Keep on? wifimon will bring the wired connection up again whenever it drops.",
    off: (n) => "Set " + n + " to Keep off? wifimon will disconnect the wired connection and keep it off, even after a reboot."
  };
  async function doChange(path, body, question, dropsIface, stays) {
    const c = (lastData && lastData.client) || {};
    const undoSecs = ((lastData && lastData.control) || {}).undo_secs || 60;
    let q = question;
    if (stays) q += "\n\nIt stays set until you change it.";
    else if ((c.via_wifi || c.via_eth) && (!dropsIface || dropsIface === c.via_iface)) {
      q += "\n\nYou're reaching this page through " + c.via_iface + ", so this may cut you off. "
         + "If the page can't reach the node again within " + undoSecs + " seconds, the change undoes itself.";
    } else {
      q += "\n\nIf this page can't reach the node within " + undoSecs + " seconds afterwards, the change undoes itself.";
    }
    if (!confirm(q)) return;
    await sendChange(path, body);
  }
  async function sendChange(path, body) {
    busy = true;
    if (lastData) renderRadio(lastData);
    try {
      const r = await api(path, Object.assign({ confirm: true }, body));
      showPopup(r.data.message || r.data.error || ("Status " + r.status), r.status !== 200);
    } catch (e) {
      showPopup("Lost contact with the node. If the change cut you off, it undoes itself in about a minute.", true, 6000);
    }
    busy = false;
    tick();
  }

  // ── Saved networks + nearby networks (v5.2) ────────────────────────
  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const btn = (text, cls, onClick, disabled) => {
    const b = el("button", cls, text);
    b.type = "button"; b.disabled = !!disabled;
    b.addEventListener("click", onClick);
    return b;
  };
  function locked(d) {
    const ctl = d.control || {};
    return busy || !!ctl.pending || !!(d.job && d.job.state === "running") || !(d.saved || {}).available;
  }
  function sigBar(pct) {
    const bar = el("span", "sig");
    const fill = el("span");
    fill.style.width = Math.max(0, Math.min(100, pct || 0)) + "%";
    fill.style.background = pct >= 60 ? "var(--green)" : pct >= 35 ? "var(--amber)" : "var(--red)";
    bar.appendChild(fill);
    return bar;
  }
  const TAGS = { known_good: ["Known good", "good"], unverified: ["Not verified", "muted"], failed: ["Failed", "bad"] };

  function renderSaved(d) {
    const sv = d.saved || {}, lock = locked(d), list = $("n-list");
    const note = $("n-note");
    note.hidden = sv.nm !== false;
    note.textContent = "Saving new networks, Auto-join and network options need NetworkManager (nmcli), which isn't running on this node.";
    $("btn-add").disabled = lock || sv.nm === false;
    // Keep a half-typed Show-password prompt across the 5 s refresh.
    const oldAsk = list.querySelector(".pw-ask input");
    const typed = oldAsk ? oldAsk.value : "";
    const hadFocus = !!oldAsk && document.activeElement === oldAsk;
    list.textContent = "";
    const nets = sv.networks || [];
    if (!nets.length) list.appendChild(el("p", "muted", "No saved networks yet. Use Add network, or pick one under Nearby networks."));
    const listed = nets.filter((n) => n.in_conf).map((n) => n.ssid);
    const nmOnly = nets.filter((n) => !n.in_conf).length;
    $("btn-track-all").hidden = nmOnly < 2;
    $("btn-track-all").disabled = busy || sv.nm === false;
    for (const n of nets) {
      const row = el("div", "net");
      const head = el("div", "net-head");
      if (n.in_conf) {
        const i = listed.indexOf(n.ssid);
        const up = btn("▲", "arrow", () => move(n.ssid, "up"), busy || i === 0);
        const down = btn("▼", "arrow", () => move(n.ssid, "down"), busy || i === listed.length - 1);
        up.setAttribute("aria-label", "Move " + n.ssid + " up");
        down.setAttribute("aria-label", "Move " + n.ssid + " down");
        head.append(up, down);
      } else {
        const gap1 = btn("▲", "arrow", () => {}, true);
        const gap2 = btn("▼", "arrow", () => {}, true);
        for (const g of [gap1, gap2]) { g.style.visibility = "hidden"; g.setAttribute("aria-hidden", "true"); g.tabIndex = -1; }
        head.append(gap1, gap2);
      }
      head.appendChild(el("span", "prio", has(n.priority) ? String(n.priority) : "–"));
      head.appendChild(el("span", "net-name", n.ssid));
      if (n.in_use) head.appendChild(el("span", "badge good", "In use"));
      if (n.status && TAGS[n.status]) head.appendChild(el("span", "badge " + TAGS[n.status][1], TAGS[n.status][0]));
      if (n.hidden) head.appendChild(el("span", "badge cyan", "Hidden"));
      if (n.autojoin === false) head.appendChild(el("span", "badge muted", "Auto-join off"));
      row.appendChild(head);
      const meta = [];
      meta.push(has(n.security) ? n.security : "Security unknown");
      meta.push(has(n.signal) ? "in range, " + n.signal + "%" : "not seen in the last scan");
      if (!n.in_conf) meta.push("not in the watchdog's reconnect list");
      row.appendChild(el("div", "net-meta", meta.join(", ")));

      const acts = el("div", "actions");
      if (n.security !== "Open") {
        if (showing && showing.ssid === n.ssid) {
          acts.appendChild(el("span", "pw", showing.password));
          acts.appendChild(btn("Hide", "", () => { showing = null; renderSaved(lastData); }));
        } else {
          acts.appendChild(el("span", "pw", "••••••••"));
          acts.appendChild(btn("Show", "", () => { askingFor = n.ssid; showing = null; renderSaved(lastData); }));
        }
      }
      if (!n.in_use) acts.appendChild(btn("Connect", "", () => connectSaved(n.ssid), lock));
      if (!n.in_use && (!n.security || EDITABLE[n.security])) acts.appendChild(btn("Edit", "", () => openEdit(n), lock));
      if (n.options) acts.appendChild(btn("Options", "", () => openOptions(n), lock));
      if (n.autojoin !== null && n.autojoin !== undefined) {
        const aj = btn(n.autojoin ? "Auto-join: on" : "Auto-join: off", "", () => setAutojoin(n.ssid, !n.autojoin), busy || sv.nm === false);
        aj.setAttribute("aria-pressed", String(!!n.autojoin));
        acts.appendChild(aj);
      }
      if (!n.in_conf) acts.appendChild(btn("Add to reconnect list", "", () => post("/api/network/track", { ssid: n.ssid }), busy));
      else if (n.in_nm) acts.appendChild(btn("Take off list", "", () => untrack(n.ssid), busy));
      if (!n.in_use) acts.appendChild(btn("Delete", "danger", () => deleteSaved(n.ssid), lock));
      row.appendChild(acts);

      if (askingFor === n.ssid) {
        const ask = el("form", "pw-ask");
        const inp = el("input");
        inp.type = "password"; inp.placeholder = "Root password"; inp.autocomplete = "current-password";
        inp.setAttribute("aria-label", "Root password to show the WiFi password");
        const go = el("button", "", "Show password"); go.type = "submit";
        ask.append(inp, go, btn("Cancel", "", () => { askingFor = null; renderSaved(lastData); }));
        ask.addEventListener("submit", (ev) => { ev.preventDefault(); revealPassword(n.ssid, inp.value); });
        row.appendChild(ask);
        if (oldAsk) {
          inp.value = typed;
          if (hadFocus) inp.focus();
        } else {
          setTimeout(() => inp.focus(), 0);
        }
      }
      list.appendChild(row);
    }
    $("n-rules").textContent = "The number is the order the watchdog tries networks in when the connection drops; use the arrows to change it. "
      + "Connecting gives a network " + dur(sv.test_secs) + " to join. If it doesn't, the node goes back to the network it was on, "
      + "then tries other known-good networks (" + dur(sv.fallback_secs) + " each).";
  }

  function renderScan(d) {
    const sc = d.scan || {}, lock = locked(d), list = $("sc-list");
    const saved = new Set(((d.saved || {}).networks || []).map((n) => n.ssid));
    $("btn-scan").disabled = lock;
    $("sc-age").textContent = has(sc.at) ? "List from " + ago(sc.at, d.now) + "." : "";
    list.textContent = "";
    const nets = sc.networks || [];
    if (!nets.length) list.appendChild(el("p", "muted", (d.saved || {}).available === false ? "Scanning needs NetworkManager (nmcli) or wpa_supplicant (wpa_cli)." : "No networks found. Try Rescan."));
    for (const n of nets) {
      const row = el("div", "net");
      const head = el("div", "net-head");
      head.append(sigBar(n.signal), el("span", "net-name", n.ssid));
      if (n.in_use) head.appendChild(el("span", "badge good", "In use"));
      else if (saved.has(n.ssid)) head.appendChild(el("span", "badge cyan", "Saved"));
      row.appendChild(head);
      row.appendChild(el("div", "net-meta", [n.signal + "%", n.band, n.security].filter(has).join(", ")));
      if (!n.in_use) {
        const acts = el("div", "actions");
        if (saved.has(n.ssid)) acts.appendChild(btn("Connect", "", () => connectSaved(n.ssid), lock));
        else if (n.security === "Open") acts.appendChild(btn("Connect", "", () => addNetwork({ ssid: n.ssid, security: "open", password: "", hidden: false }, true), lock));
        else acts.appendChild(btn("Add…", "", () => openForm(n.ssid, /WPA3/.test(n.security) && !/WPA2/.test(n.security) ? "wpa3" : "wpa2"), lock));
        row.appendChild(acts);
      }
      list.appendChild(row);
    }
  }

  function switchWarning(target) {
    const d = lastData || {}, c = d.client || {}, sv = d.service || {}, cur = (d.wifi || {}).ssid;
    let q = "Connect to " + target + "?";
    if (c.via_wifi) {
      q += "\n\nThis page will lose contact while the node switches. Its address may change, so come back at " + location.protocol + "//"
         + (sv.host || "your-node") + ".local:" + (sv.port || 8991) + " instead of the IP number.";
    }
    q += "\n\nIf " + target + " doesn't connect, the node goes back to " + (cur || "the network it was on")
       + ", then tries other known-good networks.";
    return q;
  }
  async function post(path, body) {
    busy = true;
    if (lastData) render(lastData);
    try {
      const r = await api(path, body);
      showPopup(r.data.message || r.data.error || ("Status " + r.status), r.status >= 300);
      return r;
    } catch (e) {
      showPopup("Lost contact with the node. If it's switching networks, reload this page in a minute.", true, 6000);
      return null;
    } finally {
      busy = false;
      tick();
    }
  }
  function connectSaved(ssid) {
    if (!confirm(switchWarning(ssid))) return;
    post("/api/network/connect", { ssid: ssid, confirm: true });
  }
  function deleteSaved(ssid) {
    if (!confirm("Delete " + ssid + "? Its saved password is removed from this node.")) return;
    post("/api/network/delete", { ssid: ssid, confirm: true });
  }
  async function revealPassword(ssid, loginPw) {
    if (!loginPw) return;
    try {
      const r = await api("/api/network/password", { ssid: ssid, password: loginPw });
      if (r.status === 200) {
        askingFor = null;
        showing = { ssid: ssid, password: r.data.password, until: Date.now() + SHOW_SECS * 1000 };
      } else {
        showPopup(r.data.error || ("Status " + r.status), true);
      }
    } catch (e) {
      showPopup("Can't reach wifimon.", true);
    }
    if (lastData) renderSaved(lastData);
  }
  setInterval(() => {
    if (showing && Date.now() >= showing.until) { showing = null; if (lastData) renderSaved(lastData); }
  }, 1000);

  const EDITABLE = { Open: "open", WPA2: "wpa2", WPA3: "wpa3" };
  let editing = null;        // ssid being edited, or null when adding
  function setFormMode(edit) {
    editing = edit;
    $("f-title").textContent = edit ? "Edit " + edit : "Add network";
    $("f-ssid").readOnly = !!edit;
    $("f-pw").placeholder = edit ? "Leave blank to keep the current password" : "";
    $("f-connect").hidden = !!edit;
    $("f-save").hidden = !!edit;
    $("f-update").hidden = !edit;
    $("f-ps-row").hidden = true;
    $("f-mac-row").hidden = !!edit;
  }
  function openEdit(n) {
    openForm(n.ssid, EDITABLE[n.security] || "wpa2");
    setFormMode(n.ssid);
    $("f-hidden").checked = !!n.hidden;
    $("f-ps-row").hidden = !(n.in_nm || !n.in_conf);
    $("f-ps").value = n.powersave === "off" ? "off" : "default";
    $("f-pw").focus();
  }
  function setAutojoin(ssid, on) { post("/api/network/autojoin", { ssid: ssid, on: on }); }
  function reconnectNow() {
    const d = lastData || {}, c = d.client || {}, cur = (d.wifi || {}).ssid;
    let q = "Reconnect to " + cur + "? The WiFi drops for a few seconds.";
    if (c.via_wifi) q += "\n\nThis page may lose contact for a moment.";
    q += "\n\nIf " + cur + " doesn't come back, the node tries other known-good networks.";
    if (!confirm(q)) return;
    post("/api/network/reconnect", { confirm: true });
  }
  function powerSaveOff(scope) {
    const cur = ((lastData || {}).wifi || {}).ssid;
    const what = scope === "all" ? "all saved networks" : cur;
    if (!confirm("Turn off power save for " + what + "? It stays off after reboots.")) return;
    post("/api/powersave", { scope: scope, value: "off", confirm: true });
  }
  $("btn-reconnect").addEventListener("click", reconnectNow);
  $("btn-ps-cur").addEventListener("click", () => powerSaveOff("current"));
  $("btn-ps-all").addEventListener("click", () => powerSaveOff("all"));
  function move(ssid, dir) { post("/api/network/move", { ssid: ssid, dir: dir }); }
  function untrack(ssid) {
    if (!confirm("Take " + ssid + " off the watchdog's reconnect list? NetworkManager keeps it saved.")) return;
    post("/api/network/untrack", { ssid: ssid, confirm: true });
  }
  async function saveEdit() {
    const v = formValues();
    if (v.security !== "open" && v.password && (v.password.length < 8 || v.password.length > 64)) {
      $("f-err").textContent = "WiFi passwords are 8 to 63 characters.";
      return;
    }
    if (!confirm("Save changes to " + editing + "? Its tag goes back to Not verified until it connects again.")) return;
    const extra = $("f-ps-row").hidden ? {} : { powersave: $("f-ps").value };
    const r = await post("/api/network/edit", Object.assign({ confirm: true }, v, extra, { ssid: editing }));
    if (r && r.status < 300) closeForm();
    else if (r) $("f-err").textContent = r.data.error || "";
  }
  $("f-update").addEventListener("click", saveEdit);

  // ── Per-network options (v5.12) ─────────────────────────────────────
  let optFor = null;
  function syncOptForm() {
    const m = $("o-mode").value;
    $("o-addr-row").hidden = m !== "fixed";
    $("o-gw-row").hidden = m !== "fixed";
    $("o-dns-row").hidden = m === "auto";
  }
  function openOptions(n) {
    const o = n.options || {};
    optFor = n;
    $("o-title").textContent = "Options for " + n.ssid;
    $("o-mode").value = o.ip_mode || "auto";
    $("o-addr").value = o.address || "";
    $("o-gw").value = o.gateway || "";
    $("o-dns").value = (o.dns || []).join(" ");
    $("o-mac").checked = !!o.real_mac;
    const five = ((lastData || {}).wifi || {}).has_5ghz === true;
    $("o-band-row").hidden = !five && o.band === "any";
    $("o-band").value = o.band || "any";
    $("o-err").textContent = "";
    syncOptForm();
    $("opt-form").hidden = false;
    $("o-mode").focus();
  }
  $("o-mode").addEventListener("change", syncOptForm);
  $("o-cancel").addEventListener("click", () => { $("opt-form").hidden = true; optFor = null; });
  $("opt-form").addEventListener("submit", (ev) => ev.preventDefault());
  $("o-save").addEventListener("click", async () => {
    if (!optFor) return;
    const body = { ssid: optFor.ssid, ip_mode: $("o-mode").value, address: $("o-addr").value.trim(),
                   gateway: $("o-gw").value.trim(), dns: $("o-dns").value.trim(), real_mac: $("o-mac").checked,
                   band: $("o-band-row").hidden ? "any" : $("o-band").value, confirm: true };
    let q = "Save these options for " + optFor.ssid + "?";
    if (optFor.in_use) {
      q += "\n\nThis is the network in use: the WiFi drops for a few seconds while it reconnects.";
      if (body.ip_mode === "fixed") q += " The node's address becomes " + body.address.split("/")[0] + ", so this page may need to be reopened there (and you'll log in again).";
      q += " If no page checks in within 2 minutes, the old options come back.";
    }
    if (!confirm(q)) return;
    const r = await post("/api/network/options", body);
    if (r && r.status < 300) { $("opt-form").hidden = true; optFor = null; }
    else if (r) $("o-err").textContent = r.data.error || "";
  });
  $("btn-track-all").addEventListener("click", () => post("/api/network/track", { all: true }));

  // ── Watchdog settings (v5.3) ─────────────────────────────────────────
  const setInputs = () => [...$("set-form").querySelectorAll("input[data-key], select[data-key]")];
  function fillSettings(values) {
    const st = ((lastData && lastData.watchdog) || {}).settings || {};
    for (const inp of setInputs()) {
      const k = inp.dataset.key, lim = (st.limits || {})[k];
      const hint = inp.closest(".row").querySelector(".hint");
      if (inp.type === "checkbox") {
        inp.checked = !!values[k];
        hint.textContent = inp.dataset.hint || "Default off.";
        continue;
      }
      if (inp.tagName === "SELECT") {
        inp.value = values[k];
        hint.textContent = inp.dataset.hint || "";
        continue;
      }
      inp.value = values[k];
      if (lim) { inp.min = lim[0]; inp.max = lim[1]; }
      hint.textContent = "Default " + (st.defaults || {})[k]
        + (lim ? ", allowed " + lim[0] + " to " + lim[1] : "") + ".";
    }
  }
  $("btn-settings").addEventListener("click", () => {
    const st = ((lastData && lastData.watchdog) || {}).settings;
    if (!st) return;
    fillSettings(st.values);
    $("s-err").textContent = "";
    $("set-form").hidden = false;
    $("s-noconn").focus();
  });
  $("s-cancel").addEventListener("click", () => { $("set-form").hidden = true; });
  $("set-form").addEventListener("submit", (ev) => ev.preventDefault());
  $("s-save").addEventListener("click", async () => {
    const values = {};
    for (const inp of setInputs()) {
      const k = inp.dataset.key;
      if (inp.type === "checkbox") values[k] = inp.checked;
      else if (inp.tagName === "SELECT") values[k] = inp.value;
      else if (k === "ping_target") values[k] = inp.value.trim();
      else {
        if (inp.value === "" || isNaN(Number(inp.value))) { $("s-err").textContent = "Fill in every number."; return; }
        values[k] = Number(inp.value);
      }
    }
    if (!confirm("Apply these watchdog settings? If a time limit changed, a countdown that's running now starts over.")) return;
    const r = await post("/api/settings", { confirm: true, values: values });
    if (r && r.status === 200) $("set-form").hidden = true;
    else if (r) $("s-err").textContent = r.data.error || "";
  });
  $("s-reset").addEventListener("click", async () => {
    if (!confirm("Reset every watchdog setting to its default?")) return;
    const r = await post("/api/settings/reset", { confirm: true });
    if (r && r.status === 200) $("set-form").hidden = true;
  });

  function openForm(ssid, sec) {
    setFormMode(null);
    $("add-form").hidden = false;
    $("f-ssid").value = ssid || "";
    $("f-sec").value = sec || "wpa2";
    $("f-pw").value = "";
    $("f-hidden").checked = false;
    $("f-mac").checked = false;
    $("f-err").textContent = "";
    syncForm();
    (ssid ? $("f-pw") : $("f-ssid")).focus();
  }
  function closeForm() { $("add-form").hidden = true; $("f-pw").value = ""; setFormMode(null); }
  function syncForm() { $("f-pw-row").hidden = $("f-sec").value === "open"; }
  function formValues() {
    return { ssid: $("f-ssid").value, security: $("f-sec").value,
             password: $("f-sec").value === "open" ? "" : $("f-pw").value, hidden: $("f-hidden").checked };
  }
  function formError(v) {
    if (!v.ssid.trim()) return "Enter the network name.";
    if (v.security !== "open" && (v.password.length < 8 || v.password.length > 64)) return "WiFi passwords are 8 to 63 characters.";
    return "";
  }
  async function addNetwork(v, connect) {
    const err = formError(v);
    if (err) { $("f-err").textContent = err; return; }
    if (connect && !confirm(switchWarning(v.ssid))) return;
    const r = await post("/api/network/add", Object.assign({ connect: connect, confirm: true, real_mac: $("f-mac").checked }, v));
    if (r && r.status < 300) closeForm();
    else if (r) $("f-err").textContent = r.data.error || "";
  }
  $("btn-add").addEventListener("click", () => openForm("", "wpa2"));
  $("f-sec").addEventListener("change", syncForm);
  $("f-eye").addEventListener("click", () => {
    const shown = $("f-pw").type === "text";
    $("f-pw").type = shown ? "password" : "text";
    $("f-eye").textContent = shown ? "Show" : "Hide";
    $("f-eye").setAttribute("aria-pressed", String(!shown));
  });
  $("f-connect").addEventListener("click", () => addNetwork(formValues(), true));
  $("f-save").addEventListener("click", () => addNetwork(formValues(), false));
  $("f-cancel").addEventListener("click", closeForm);
  $("add-form").addEventListener("submit", (ev) => ev.preventDefault());
  $("btn-scan").addEventListener("click", async () => {
    await post("/api/scan", {});
    setTimeout(tick, 4000);
  });

  let aimTimer = null, aimBest = null, aimBusy = false;
  const aimPlace = (dbm) => Math.max(0, Math.min(100, (dbm + 90) / 60 * 100)) + "%";
  function aimStop() {
    clearInterval(aimTimer);
    aimTimer = null;
    $("aim-btn").textContent = "Start";
    $("aim-box").hidden = true;
  }
  async function aimRead() {
    if (aimBusy || document.hidden) return;
    aimBusy = true;
    let r = null;
    try { r = await api("/api/aim", {}); } catch (e) {}
    aimBusy = false;
    if (!aimTimer) return;
    if (r && r.status === 401) { showLogin("Your session ended. Log in again."); return; }
    const a = r && r.status === 200 ? r.data : { ok: false, message: "Lost contact with the node." };
    const n = $("aim-n"), fill = $("aim-fill"), mark = $("aim-mark");
    if (!a.ok) {
      n.textContent = "n/a"; n.className = "aim-n"; fill.style.width = "0";
      $("aim-text").textContent = a.message;
      return;
    }
    if (aimBest === null || a.signal > aimBest) aimBest = a.signal;
    const s = sigInfo(a.signal);
    n.textContent = a.signal + " dBm"; n.className = "aim-n " + s.cls;
    fill.style.width = aimPlace(a.signal); fill.className = "meter-fill " + s.cls;
    mark.hidden = false; mark.style.left = aimPlace(aimBest);
    $("aim-meter").setAttribute("aria-label", "Signal " + a.signal + " dBm, best " + aimBest + " dBm");
    const parts = ["Best " + aimBest + " dBm" + (a.signal < aimBest ? " (" + (aimBest - a.signal) + " dB below it now)" : ""), val(a.ssid)];
    if (has(a.band)) parts.push(a.band + (has(a.channel) ? ", channel " + a.channel : ""));
    if (!a.joined) parts.push("not connected, so it updates every few seconds");
    else if (has(a.tx) || has(a.rx)) parts.push([has(a.rx) ? "receive " + mbit(a.rx) : "", has(a.tx) ? "send " + mbit(a.tx) : ""].filter(Boolean).join(", "));
    $("aim-text").textContent = parts.join(" · ");
  }
  $("aim-btn").addEventListener("click", () => {
    if (aimTimer) { aimStop(); return; }
    aimBest = null;
    $("aim-n").textContent = "…"; $("aim-n").className = "aim-n"; $("aim-text").textContent = ""; $("aim-mark").hidden = true;
    $("aim-fill").style.width = "0";
    $("aim-btn").textContent = "Stop"; $("aim-box").hidden = false;
    aimTimer = setInterval(aimRead, 1000);
    aimRead();
  });
  $("aim-reset").addEventListener("click", () => { aimBest = null; aimRead(); });

  const BAND_WORDS = { "-65": "-65 dBm (strict)", "-70": "-70 dBm", "-75": "-75 dBm (weaker is fine)" };
  let bandQuick = null;
  function fillSelect(sel, items, value) {
    if (document.activeElement === sel) return;
    const want = JSON.stringify(items);
    if (sel.dataset.items !== want) {
      sel.textContent = "";
      items.forEach(([v, t]) => { const o = el("option", "", t); o.value = v; sel.appendChild(o); });
      sel.dataset.items = want;
    }
    sel.value = value;
  }
  function renderBand(d) {
    const b = d.band5 || {}, w = d.wifi || {};
    $("bd-why").hidden = b.available !== false;
    $("bd-why").textContent = b.why || "";
    $("bd-box").hidden = b.available === false;
    $("bd-check").hidden = b.available === false;
    if (b.available === false) return;
    $("bd-st").textContent = b.on ? "On" : "Off";
    $("bd-st").className = "st " + (b.on ? "good" : "muted");
    $("bd-btn").textContent = b.on ? "Turn off" : "Turn on";
    $("bd-btn").disabled = busy;
    $("bd-check").disabled = busy || b.busy;
    $("bd-check").textContent = b.busy ? "Working…" : "Check now";
    const idle = b.on ? "On. The first check runs as soon as nothing is passing." : "Off. Check now shows whether 5 GHz is heard here.";
    $("bd-note").textContent = b.busy && b.state === "idle" ? "Listening…" : b.note || idle;
    fillSelect($("bd-at"), (b.levels || []).map((x) => [String(x), BAND_WORDS[x] || x + " dBm"]), String(b.at));
    const nets = ((d.saved || {}).networks || []).filter((n) => n.in_nm).map((n) => n.ssid);
    if (b.net && !nets.includes(b.net)) nets.push(b.net);
    fillSelect($("bd-net"), [["", "Same name as now" + (has(w.ssid) ? " (" + w.ssid + ")" : "")]].concat(nets.map((n) => [n, n])), b.net || "");
    clearTimeout(bandQuick);
    if (b.busy) bandQuick = setTimeout(() => { if (polling) tick(); }, 1500);
  }
  $("bd-btn").addEventListener("click", async () => {
    const b = (lastData || {}).band5 || {};
    if (!b.on && !confirm("Move to 5 GHz when it is strong enough?\n\nEach move drops the WiFi for a few seconds. It waits until no audio or other traffic is passing, "
      + "and goes back to 2.4 GHz by itself if 5 GHz is worse.")) return;
    await post("/api/band5", { confirm: true, on: !b.on });
  });
  $("bd-check").addEventListener("click", () => post("/api/band5/check", { confirm: true }));
  $("bd-at").addEventListener("change", (ev) => { ev.target.blur(); post("/api/band5", { confirm: true, at: Number(ev.target.value) }); });
  $("bd-net").addEventListener("change", (ev) => { ev.target.blur(); post("/api/band5", { confirm: true, net: ev.target.value }); });

  // Connect job progress + its result, shown once per job.
  const ROLE = { target: "", "return": " (going back)", fallback: " (known good)" };
  const RESULT = { trying: "trying…", ok: "connected", failed: "didn't connect", skipped: "skipped, not in range" };
  function renderJob(d) {
    const j = d.job, box = $("job");
    if (j && j.state === "running") {
      $("j-text").textContent = (j.kind === "reconnect" ? "Reconnecting to " : "Connecting to ") + j.target + ". " + (j.phase || "") + "…";
      const ol = $("j-steps");
      ol.textContent = "";
      for (const st of j.steps || []) {
        ol.appendChild(el("li", "", st.ssid + ROLE[st.role] + ": " + RESULT[st.result]
          + (st.result === "failed" && st.note ? " (" + st.note + ")" : "")));
      }
      box.hidden = false;
      return;
    }
    box.hidden = true;
    if (j && j.ended_at && d.now - j.ended_at < 600) {
      let seen = null;
      try { seen = localStorage.getItem("wifimon.seenJob"); } catch (e) {}
      if (seen !== j.id) {
        try { localStorage.setItem("wifimon.seenJob", j.id); } catch (e) {}
        showPopup(j.message, j.state === "failed", 8000);
      }
    }
  }

  // ── Activity log (v5.4) ────────────────────────────────────────────
  let logEntries = [], logSeq = 0, logBusy = false;
  function pad(n) { return String(n).padStart(2, "0"); }
  function stamp(t) {
    const dt = new Date(t * 1000);
    return pad(dt.getHours()) + ":" + pad(dt.getMinutes()) + ":" + pad(dt.getSeconds());
  }
  function visibleLog() {
    const warnOnly = $("lg-warn").checked;
    return logEntries.filter((e) => !warnOnly || e.level !== "info").slice().reverse();
  }
  function drawLog() {
    const ul = $("lg-list");
    ul.textContent = "";
    const rows = visibleLog();
    if (!rows.length) {
      const li = el("li", "", "");
      li.appendChild(el("span", "m muted", "Nothing to show yet."));
      ul.appendChild(li);
    }
    for (const e of rows) {
      const li = el("li", e.level);
      const t = el("time", "", stamp(e.at));
      t.dateTime = new Date(e.at * 1000).toISOString();
      li.append(t, el("span", "m", (e.level === "info" ? "" : e.level.toUpperCase() + ": ") + e.msg));
      ul.appendChild(li);
    }
  }
  async function syncLog(seq) {
    if (logBusy || !has(seq) || seq === logSeq) return;
    if (seq < logSeq) { logEntries = []; logSeq = 0; }     // wifimon restarted
    logBusy = true;
    try {
      const r = await api("/api/log?after=" + logSeq);
      if (r.status === 200) {
        logEntries = logEntries.concat(r.data.entries || []).slice(-100);
        logSeq = r.data.seq;
        drawLog();
      }
    } catch (e) {
    } finally {
      logBusy = false;
    }
  }
  $("lg-warn").addEventListener("change", drawLog);
  async function copyText(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); return true; }
    } catch (e) {}
    const ta = document.createElement("textarea");
    ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e) {}
    ta.remove();
    return ok;
  }
  function logHead(what, n) {
    return "== WifiMon __APP_VERSION__ · " + what + " · " + location.hostname + " · last " + n + (n === 1 ? " line" : " lines") + " · copied " + new Date().toLocaleString() + " ==\n";
  }
  function logDownload(which) {
    const a = document.createElement("a");
    a.href = "/api/log/download?which=" + which;
    a.download = "";
    document.body.appendChild(a);
    a.click();
    setTimeout(() => a.remove(), 1000);
  }
  async function copyLast(what, text) {
    const lines = String(text || "").replace(/\n+$/, "").split("\n").filter((l, i, a) => a.length > 1 || l).slice(-200);
    if (!lines.length) { showPopup("Nothing to copy.", true); return; }
    showPopup(await copyText(logHead(what, lines.length) + lines.join("\n") + "\n") ? "Copied " + lines.length + " log lines." : "Couldn't copy. Select the lines and copy them by hand.", false);
  }
  $("btn-down-log").addEventListener("click", () => logDownload("activity"));
  $("dr-log-down").addEventListener("click", () => logDownload("drivers"));
  $("in-out-down").addEventListener("click", () => logDownload("install"));
  $("dr-log-copy").addEventListener("click", () => copyLast("driver check", $("dr-log").textContent));
  $("in-out-copy").addEventListener("click", () => copyLast("install output", $("in-out").textContent));
  $("btn-copy-log").addEventListener("click", async () => {
    const rows = visibleLog().slice(0, 200).reverse();
    if (!rows.length) { showPopup("Nothing to copy.", true); return; }
    const text = logHead("activity log", rows.length) + rows.map((e) => new Date(e.at * 1000).toISOString() + "  " + e.level.toUpperCase() + "  " + e.msg).join("\n") + "\n";
    showPopup(await copyText(text) ? "Copied " + rows.length + " log lines." : "Couldn't copy. Select the lines and copy them by hand.", false);
  });

  // ── Shutdown reports (v5.10) ────────────────────────────────────────
  let reportsStamp = null;
  const KIND = { shutdown: "Shutdown", test: "Test report", unclean: "Unclean stop" };
  const fmtWhen = (t) => has(t) ? new Date(t * 1000).toLocaleString() : NA;
  const reportUrl = (name, extra) => "/api/report?name=" + encodeURIComponent(name) + "&format=text" + (extra || "");
  async function loadReports() {
    try {
      const r = await api("/api/reports");
      if (r.status === 200) drawReports(r.data.reports || []);
    } catch (e) {}
  }
  function drawReports(list) {
    const box = $("rep-list");
    box.textContent = "";
    if (!list.length) { box.appendChild(el("p", "muted", "No reports saved yet.")); return; }
    for (const rp of list) {
      const row = el("div", "net");
      const head = el("div", "net-head");
      head.append(el("span", "net-name", fmtWhen(rp.created_at)),
                  el("span", "badge " + (rp.kind === "test" ? "muted" : "bad"), KIND[rp.kind] || rp.kind));
      row.append(head, el("div", "net-meta", (rp.reason || "") + " (" + rp.snapshots + " snapshots)"));
      const acts = el("div", "actions");
      acts.appendChild(btn("View", "", () => viewReport(rp)));
      const a = el("a", "btnlink", "Download");
      a.href = reportUrl(rp.name, "&download=1");
      acts.appendChild(a);
      acts.appendChild(btn("Delete", "danger", () => deleteReport(rp)));
      row.appendChild(acts);
      box.appendChild(row);
    }
  }
  async function viewReport(rp) {
    try {
      const r = await fetch(reportUrl(rp.name), { credentials: "same-origin", cache: "no-store" });
      if (r.status !== 200) { showPopup("Couldn't open that report.", true); return; }
      $("rep-text").textContent = await r.text();
    } catch (e) { showPopup("Can't reach wifimon.", true); return; }
    $("rep-title").textContent = (KIND[rp.kind] || rp.kind) + ", " + fmtWhen(rp.created_at);
    $("rep-dl").href = reportUrl(rp.name, "&download=1");
    $("rep-view").hidden = false;
    if ($("rep-view").scrollIntoView) $("rep-view").scrollIntoView({ block: "nearest" });
  }
  async function deleteReport(rp) {
    if (!confirm("Delete the report from " + fmtWhen(rp.created_at) + "?")) return;
    await post("/api/reports/delete", { name: rp.name, confirm: true });
    $("rep-view").hidden = true;
    loadReports();
  }
  $("rep-close").addEventListener("click", () => { $("rep-view").hidden = true; });
  $("btn-test-report").addEventListener("click", async () => {
    if (!confirm("Save a test report now? Nothing shuts down; it takes about 10 seconds.")) return;
    $("btn-test-report").disabled = true;
    await post("/api/reports/test", { confirm: true });
    $("btn-test-report").disabled = false;
    loadReports();
  });
  let bannerReport = null;
  function renderReportBanner(d) {
    const lr = d.last_report, box = $("rep-banner");
    let seen = null;
    try { seen = localStorage.getItem("wifimon.seenReport"); } catch (e) {}
    if (lr && seen !== lr.name) {
      bannerReport = lr;
      $("rep-banner-text").textContent = (lr.kind === "unclean" ? "The last run didn't stop cleanly (" : "The node shut down at ")
        + fmtWhen(lr.created_at) + (lr.kind === "unclean" ? "): " : ": ") + (lr.reason || "") + ".";
      box.hidden = false;
    } else {
      box.hidden = true;
    }
  }
  $("rep-banner-view").addEventListener("click", () => { if (bannerReport) { showTab("system"); viewReport(bannerReport); } });
  $("rep-banner-close").addEventListener("click", () => {
    if (bannerReport) { try { localStorage.setItem("wifimon.seenReport", bannerReport.name); } catch (e) {} }
    $("rep-banner").hidden = true;
  });

  // ── Emergency hotspot (v5.13) ───────────────────────────────────────
  let hsView = null;
  function randomPassword() {
    const abc = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    const a = new Uint32Array(12);
    (window.crypto || window.msCrypto).getRandomValues(a);
    return Array.from(a, (x) => abc[x % abc.length]).join("");
  }
  function drawHotspotTimer() {
    if (!hsView) { $("hs-banner").hidden = true; return; }
    const h = hsView.h, left = Math.max(0, h.remaining - (performance.now() - hsView.at) / 1000);
    const url = "http://" + (h.address || "10.42.0.1") + ":" + ((lastData || {}).service || {}).port;
    $("hs-banner").textContent = "Hotspot " + h.ssid + " is on. Join it and open " + url + ". Turns off in " + clock(left) + ".";
    $("hs-banner").hidden = false;
    $("h-on-text").textContent = "On: " + h.ssid + ". Phones that join it can open " + url + ". Turns off by itself in " + clock(left) + ".";
  }
  setInterval(drawHotspotTimer, 1000);
  function renderHotspot(d) {
    const h = d.hotspot || {};
    $("h-note").hidden = h.available !== false || h.active;
    $("h-note").textContent = h.why || "";
    $("btn-hs-open").disabled = !h.available || busy || !!(d.control || {}).pending || !!(d.job && d.job.state === "running");
    $("h-off").hidden = !!h.active;
    $("h-on").hidden = !h.active;
    hsView = h.active ? { h: h, at: performance.now() } : null;
    if (h.active) {
      const sel = $("hs-back"), keep = sel.value;
      const names = ((d.saved || {}).networks || []).map((n) => n.ssid);
      if (sel.options.length !== names.length + 1) {
        sel.textContent = "";
        const first = el("option", "", h.previous ? h.previous + " (where it was)" : "Let the watchdog choose");
        first.value = h.previous || "";
        sel.appendChild(first);
        for (const n of names) if (n !== h.previous) { const o = el("option", "", n); o.value = n; sel.appendChild(o); }
        if (keep) sel.value = keep;
      }
    }
    drawHotspotTimer();
  }
  $("btn-hs-open").addEventListener("click", () => {
    $("hs-name").value = ((lastData || {}).hotspot || {}).default_name || "wifimon-setup";
    $("hs-pw").value = randomPassword();
    $("hs-err").textContent = "";
    $("hs-form").hidden = false;
  });
  $("hs-new").addEventListener("click", () => { $("hs-pw").value = randomPassword(); });
  $("hs-cancel").addEventListener("click", () => { $("hs-form").hidden = true; });
  $("hs-form").addEventListener("submit", (ev) => ev.preventDefault());
  $("hs-start").addEventListener("click", async () => {
    const name = $("hs-name").value, pw = $("hs-pw").value, mins = Number($("hs-min").value);
    if (!name.trim()) { $("hs-err").textContent = "Give the hotspot a name."; return; }
    if (pw.length < 8 || pw.length > 63) { $("hs-err").textContent = "The password must be 8 to 63 characters."; return; }
    const cur = ((lastData || {}).wifi || {}).ssid;
    if (!confirm("Start hotspot " + name + "?\n\nWrite down the password: " + pw + "\n\nThe node leaves "
        + (cur || "its current WiFi") + " while the hotspot is on, so this page will stop updating. Join " + name
        + " from your phone and open http://10.42.0.1:" + (((lastData || {}).service || {}).port || 8991)
        + " (the address can differ; the result appears here if you stay connected).\n\nIt turns off by itself after "
        + mins + " minutes and the node goes back to " + (cur || "a known network") + ".")) return;
    const r = await post("/api/hotspot/start", { name: name, password: pw, minutes: mins, confirm: true });
    if (r && r.status < 300) $("hs-form").hidden = true;
    else if (r) $("hs-err").textContent = r.data.error || "";
  });
  $("hs-stop").addEventListener("click", () => {
    const to = $("hs-back").value;
    if (!confirm("Stop the hotspot" + (to ? " and connect to " + to : "") + "? Phones joined to it will lose this page.")) return;
    post("/api/hotspot/stop", { confirm: true, connect_to: to || null });
  });

  let lsTimer = null;
  function lsRender(d) {
    const note = $("ls-note"), out = $("ls-out");
    note.hidden = false;
    if (d.running) note.textContent = "Scanning " + d.net + ": " + d.done + " of " + d.total + " addresses.";
    else if (d.finished) note.textContent = "Scanned " + d.net + ": " + d.hosts.length + " host(s) answered. " + (d.message || "");
    else { note.hidden = true; }
    out.textContent = "";
    (d.hosts || []).forEach((h) => {
      const box = document.createElement("div");
      box.style.cssText = "margin:8px 0";
      const t = document.createElement("strong");
      t.textContent = h.ip + (h.self ? " (this node)" : "");
      box.appendChild(t);
      h.ports.forEach((p) => {
        const line = document.createElement("div");
        const url = (p.scheme || "http") + "://" + h.ip + ":" + p.port + "/";
        line.appendChild(document.createTextNode(p.name + " (" + p.port + ")" + (p.version ? " v" + p.version : "") + " "));
        if (p.version) {
          const a = document.createElement("a");
          a.href = url; a.target = "_blank"; a.rel = "noopener"; a.textContent = "open";
          line.appendChild(a);
        }
        box.appendChild(line);
      });
      out.appendChild(box);
    });
  }
  async function lsPoll() {
    try {
      const r = await api("/api/lanscan/status", {});
      if (r.status === 200) {
        lsRender(r.data);
        if (r.data.running) { lsTimer = setTimeout(lsPoll, 2000); $("ls-start").disabled = true; return; }
      }
    } catch (e) {}
    $("ls-start").disabled = false;
  }
  $("ls-start").addEventListener("click", async () => {
    $("ls-start").disabled = true;
    const r = await post("/api/lanscan/start", {});
    if (r && r.status < 300) { clearTimeout(lsTimer); lsPoll(); }
    else $("ls-start").disabled = false;
  });
  lsPoll();

  function drAge(sec) {
    if (sec === null || sec === undefined) return "never";
    if (sec < 3600) return Math.max(1, Math.round(sec / 60)) + " min ago";
    if (sec < 172800) return Math.round(sec / 3600) + " h ago";
    return Math.round(sec / 86400) + " days ago";
  }
  function drRender(d) {
    const note = $("dr-note"), out = $("dr-out");
    out.textContent = "";
    note.hidden = false;
    let msg = "Running kernel " + d.kernel + ". Package lists refreshed " + drAge(d.lists_age) + ".";
    if (d.stale_lists) msg += " They are old: run apt update on the node for a fair answer.";
    if (d.reboot_needed) msg += " A newer kernel is installed: reboot to use it.";
    note.textContent = msg;
    (d.adapters || []).forEach((a) => {
      const box = document.createElement("div");
      box.style.cssText = "margin:8px 0";
      const t = document.createElement("strong");
      const label = a.verdict === "update" ? "update available" : (a.verdict === "ok" ? "up to date" : "can't tell");
      t.textContent = a.device + " (" + (a.driver || "no driver") + (a.product ? ", " + a.product : "") + "): " + label;
      box.appendChild(t);
      const lines = [];
      if (a.origin === "kernel") lines.push("Driver: in the kernel" + (a.module_version ? ", version " + a.module_version : ""));
      else if (a.origin === "dkms") lines.push("Driver: add-on (DKMS)" + (a.module_version ? ", version " + a.module_version : ""));
      (a.firmware || []).forEach((f) => {
        lines.push("Firmware " + f.package + " " + f.installed + (f.pending ? " (newer: " + f.available + ")" : " (current)"));
      });
      (a.notes || []).forEach((n) => lines.push(n));
      lines.forEach((l) => {
        const line = document.createElement("div");
        line.className = "muted";
        line.textContent = l;
        box.appendChild(line);
      });
      if ((a.firmware || []).some((f) => f.pending)) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = "Update firmware";
        btn.disabled = drBusy;
        btn.addEventListener("click", () => drUpdate(a, false));
        box.appendChild(btn);
      }
      out.appendChild(box);
    });
    if (!(d.adapters || []).length) out.textContent = "No WiFi adapter found.";
  }
  let drBusy = false, drTimer = null;
  function drJobRender(r) {
    const job = r.job || {};
    drBusy = !!job.running;
    $("dr-start").disabled = drBusy;
    $("dr-refresh").disabled = drBusy;
    const note = $("dr-job"), log = $("dr-log"), told = (job.message || "") + (job.bar ? "  " + job.bar : "");
    const shown = !!(job.mode || r.can_reset);
    note.hidden = !shown || !told;
    note.textContent = told;
    log.hidden = $("dr-log-act").hidden = !shown || !r.output;
    log.textContent = r.output || "";
    log.scrollTop = log.scrollHeight;
    $("dr-reset").hidden = !r.can_reset;
  }
  async function drJobPoll() {
    clearTimeout(drTimer);
    let running = false;
    try {
      const r = await api("/api/drivers/status", {});
      if (r.status === 200) { drJobRender(r.data); running = !!(r.data.job || {}).running; }
    } catch (e) {}
    if (running) drTimer = setTimeout(drJobPoll, 2000);
    else if (drWasRunning) { drWasRunning = false; drCheck(); }
    if (running) drWasRunning = true;
  }
  let drWasRunning = false;
  const askReset = (what) => confirm("Reset the failed " + what + "?\n\nIt finishes or removes what was left half done, deletes partly downloaded packages and clears the output. "
    + "Tools that work and your own files stay.");
  $("dr-reset").addEventListener("click", async () => {
    if (!askReset("driver job")) return;
    const r = await post("/api/drivers/reset", { confirm: true });
    if (r && r.status < 300) drJobPoll();
  });
  async function drUpdate(a, linkOk) {
    const names = (a.firmware || []).filter((f) => f.pending).map((f) => f.package + " " + f.installed + " to " + f.available);
    if (!linkOk && !confirm("Update the firmware for " + a.device + " with apt?\n\n" + names.join("\n") + "\n\nThis changes system software on this node. A reboot is needed to load new firmware.")) return;
    const r = await post("/api/drivers/start", { mode: "firmware", device: a.device, confirm: true, link_ok: !!linkOk });
    if (r && r.status === 409 && r.data.needs_link_ok) {
      if (confirm(a.device + " carries the only network link of this node. The firmware loads at the next reboot, so the link should stay up now, but a failed update could still cut this page off. Go on?")) return drUpdate(a, true);
      return;
    }
    if (r && r.status < 300) drJobPoll();
  }
  $("dr-refresh").addEventListener("click", async () => {
    if (!confirm("Download the package lists with apt update? This uses the node's internet link.")) return;
    const r = await post("/api/drivers/start", { mode: "refresh", confirm: true });
    if (r && r.status < 300) drJobPoll();
  });
  async function drCheck() {
    $("dr-start").disabled = true;
    $("dr-note").hidden = false;
    $("dr-note").textContent = "Checking…";
    try {
      const r = await api("/api/drivers", {});
      if (r.status === 200) drRender(r.data);
      else $("dr-note").textContent = r.data.message || r.data.error || ("Status " + r.status);
    } catch (e) {
      $("dr-note").textContent = "Lost contact with the node.";
    }
    $("dr-start").disabled = false;
  }
  $("dr-start").addEventListener("click", drCheck);
  let tdLast = null;
  function tdLine(parent, text, cls) {
    const d = document.createElement("div");
    if (cls) d.className = cls;
    d.textContent = text;
    parent.appendChild(d);
    return d;
  }
  function tdRender(d) {
    tdLast = d;
    const out = $("td-out"), note = $("td-note");
    out.textContent = "";
    note.hidden = true;
    const p = d.profiles || {}, w = d.netwait || {};
    const box = document.createElement("div");
    box.style.cssText = "margin:8px 0";
    const h = document.createElement("strong");
    box.appendChild(h);
    if (p.ok === false) {
      h.textContent = "Saved profiles: can't tell";
      tdLine(box, p.message || "", "muted");
    } else if (!(p.remove || []).length) {
      h.textContent = "Saved profiles: nothing to tidy";
    } else {
      h.textContent = "Saved profiles: " + p.remove.length + " file(s) to remove";
      (p.keep || []).forEach((k) => tdLine(box, "Keep " + k.name + ": " + k.why, "muted"));
      p.remove.forEach((r) => tdLine(box, "Remove " + r.name + ": " + r.why, "muted"));
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = "Remove these files";
      b.addEventListener("click", tdClean);
      box.appendChild(b);
    }
    out.appendChild(box);
    const box2 = document.createElement("div");
    box2.style.cssText = "margin:8px 0";
    const h2 = document.createElement("strong");
    box2.appendChild(h2);
    if (w.state === "idle_networkd") {
      h2.textContent = "Network wait: systemd-networkd runs with nothing to manage";
      tdLine(box2, "NetworkManager runs this node's network, but systemd-networkd is running too and manages no link. Anything that waits for it (the daily apt jobs, for example) waits and then fails.", "muted");
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = "Turn systemd-networkd off";
      b.addEventListener("click", () => tdNetwait(true));
      box2.appendChild(b);
    } else if (w.state === "both") {
      h2.textContent = "Network wait: two network managers";
      tdLine(box2, "NetworkManager and systemd-networkd both run, and systemd-networkd manages: " + (w.networkd_links || []).join(", ") + ". wifimon leaves this alone; a link systemd-networkd waits for that never comes up makes the network wait time out.", "muted");
    } else {
      h2.textContent = "Network wait: fine";
    }
    if ((w.turned_off || []).length) {
      tdLine(box2, "wifimon turned off: " + w.turned_off.join(", ") + ".", "muted");
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = "Turn systemd-networkd back on";
      b.addEventListener("click", () => tdNetwait(false));
      box2.appendChild(b);
    }
    out.appendChild(box2);
  }
  async function tdCall(path, body) {
    const r = await post(path, body);
    if (r && r.data && (r.data.profiles || r.data.netwait)) tdRender(r.data);
  }
  function tdClean() {
    const names = ((tdLast && tdLast.profiles && tdLast.profiles.remove) || []).map((r) => r.name);
    if (!names.length) return;
    if (!confirm("Remove these files from NetworkManager's folder and reload NetworkManager?\n\n" + names.join("\n") + "\n\nThe profile NetworkManager uses now is kept.")) return;
    tdCall("/api/tidy/clean", { names: names, confirm: true });
  }
  function tdNetwait(fix) {
    const q = fix ? "Turn systemd-networkd off? It manages no network on this node; NetworkManager keeps running the network. It can be turned back on here."
                  : "Turn systemd-networkd back on, as it was?";
    if (!confirm(q)) return;
    tdCall(fix ? "/api/netwait/fix" : "/api/netwait/undo", { confirm: true });
  }
  async function tdCheck() {
    $("td-start").disabled = true;
    $("td-note").hidden = false;
    $("td-note").textContent = "Checking…";
    try {
      const r = await api("/api/tidy", {});
      if (r.status === 200) tdRender(r.data);
      else $("td-note").textContent = r.data.message || r.data.error || ("Status " + r.status);
    } catch (e) {
      $("td-note").textContent = "Lost contact with the node.";
    }
    $("td-start").disabled = false;
  }
  $("td-start").addEventListener("click", tdCheck);
  drJobPoll();

  const TABS = ["status", "networks", "devices", "watchdogs", "system"];
  let curTab = "status";
  try {
    const saved = localStorage.getItem("wifimon.tab");
    if (TABS.indexOf(saved) >= 0) curTab = saved;
  } catch (e) {}
  function tabOn(name) { return curTab === name; }
  function showTab(name) {
    if (TABS.indexOf(name) < 0) name = "status";
    curTab = name;
    document.querySelectorAll("#tabs [data-tab]").forEach((b) => {
      const on = b.getAttribute("data-tab") === name;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    document.querySelectorAll(".tabp").forEach((p) => { p.hidden = p.getAttribute("data-tab") !== name; });
    if (name !== "status" && aimTimer) aimStop();
    try { localStorage.setItem("wifimon.tab", name); } catch (e) {}
    if (lastData) render(lastData);
    if (name === "system" && lastInstall && lastInstall.tools) renderInstall(lastInstall);
  }
  document.querySelectorAll("#tabs [data-tab]").forEach((b) => {
    b.addEventListener("click", () => showTab(b.getAttribute("data-tab")));
  });
  $("tabs").addEventListener("keydown", (ev) => {
    if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
    const i = TABS.indexOf(curTab) + (ev.key === "ArrowRight" ? 1 : -1);
    showTab(TABS[(i + TABS.length) % TABS.length]);
    $("tab-" + curTab).focus();
    ev.preventDefault();
  });
  function setDot(name, on) {
    const dot = document.querySelector("#tab-" + name + " .tab-dot");
    if (dot) dot.hidden = !on;
  }
  function renderDots(d) {
    const wd = d.watchdog || {}, tg = d.tunnel_guard || {}, w = d.wifi || {}, h = d.hotspot || {};
    setDot("watchdogs", wd.wifi_on === false || wd.voltage_on === false || has(wd.no_conn_remaining) || has(wd.lowv_remaining)
      || ["acting", "backing off", "gave up"].indexOf(tg.state) >= 0);
    setDot("devices", w.radio === false || !$("undone").hidden || !!h.active || w.country === "00");
    setDot("system", ((lastInstall || {}).tools || []).some((t) => t.level === "bad")
      || !$("rep-banner").hidden || (d.service || {}).root_pw === "none");
  }

  function render(d) {
    lastData = d;
    syncLog(d.log_seq);
    renderReportBanner(d);
    if (d.reports_stamp !== reportsStamp) { reportsStamp = d.reports_stamp; loadReports(); }
    renderBanner(d);
    renderJob(d);
    renderStatus(d);
    if (tabOn("networks")) { renderSaved(d); renderScan(d); renderBand(d); }
    if (tabOn("devices")) renderRadio(d);
    renderHotspot(d);
    if (tabOn("watchdogs")) { renderWatchdog(d); renderAlerts(d); renderTunnelGuard(d); }
    renderWatchdogSwitches(d);
    renderService(d);
    handleControl(d);
    renderDots(d);
  }

  // ── Watchdog on/off (v5.25) ─────────────────────────────────────────
  function renderWatchdogSwitches(d) {
    const wd = d.watchdog || {};
    [["wifi", wd.wifi_on], ["voltage", wd.voltage_on]].forEach(([k, on]) => {
      const st = $("wd-" + k + "-st"), b = $("wd-" + k + "-btn");
      const waiting = k === "wifi" && on !== false && !wd.wifi_active;
      st.textContent = on === false ? "Off" : waiting ? "On, waiting for a saved network" : "On";
      st.className = "st " + (on === false || waiting ? "warn" : "good");
      b.textContent = on === false ? "Turn on" : "Turn off";
      b.disabled = busy;
    });
  }
  ["wifi", "voltage"].forEach((k) => {
    $("wd-" + k + "-btn").addEventListener("click", async () => {
      const wd = (lastData && lastData.watchdog) || {};
      const on = (k === "wifi" ? wd.wifi_on : wd.voltage_on) !== false;
      const msg = k === "wifi"
        ? (on ? "Turn the WiFi watchdog off?\n\nwifimon will stop reconnecting the WiFi and won't shut the node down when the connection is lost."
              : "Turn the WiFi watchdog on?\n\nwifimon will reconnect to your saved networks, and shut the node down after "
                + dur(wd.no_conn_total) + " with no connection."
                + (wd.networks_configured ? "" : "\n\nNo WiFi networks are saved yet: it starts once one is added."))
        : (on ? "Turn the voltage watchdog off?\n\nwifimon will keep showing the voltage but won't shut the node down on low voltage."
              : "Turn the voltage watchdog on?\n\nwifimon will shut the node down after " + dur(wd.lowv_total) + " of low voltage.");
      if (!confirm(msg)) return;
      await post("/api/watchdogs", { confirm: true, [k]: !on });
    });
  });

  // ── Actions ─────────────────────────────────────────────────────────
  $("btn-restart").addEventListener("click", async () => {
    if (!confirm("Restart the wifimon service?\n\nThe watchdog pauses for a few seconds, and you'll need to log in again afterwards.")) return;
    try {
      const r = await api("/api/service/restart", { confirm: true });
      showPopup(r.data.message || r.data.error || ("Status " + r.status), r.status !== 200);
    } catch (e) {
      showPopup("Can't reach wifimon.", true);
    }
  });
  $("btn-radio").addEventListener("click", () => {
    const w = (lastData && lastData.wifi) || {};
    if (w.radio === false) sendChange("/api/radio", { on: true });
    else doChange("/api/radio", { on: false }, "Turn the WiFi radio off? Every WiFi device goes offline.", null);
  });
  $("btn-undo").addEventListener("click", async () => {
    if (!pendingView) return;
    $("btn-undo").disabled = true;
    try {
      const r = await api("/api/change/undo", { id: pendingView.p.id });
      showPopup(r.data.message || r.data.error || ("Status " + r.status), r.status !== 200);
      try { localStorage.setItem("wifimon.seenResult", pendingView.p.id); } catch (e) {}
    } catch (e) {
      showPopup("Can't reach wifimon.", true);
    }
    $("btn-undo").disabled = false;
    tick();
  });
  ["btn-logout", "hdr-logout"].forEach((id) => $(id).addEventListener("click", async () => {
    try { await api("/api/logout", {}); } catch (e) {}
    showLogin("");
  }));

  // ── Start ───────────────────────────────────────────────────────────
  // ── Install card (5.44.0) ─────────────────────────────────────────
  let installTimer = null;
  let installPolling = false;
  function installOutputText(raw) {
    return String(raw || "").split("\n").map((l) =>
      l.indexOf("WIFIMON_RC=") === 0 ? "[exit " + l.slice(11) + "]" : l).join("\n");
  }
  let lastInstall = {};
  const INSTALL_GROUPS = [["required", "Required"], ["manager", "WiFi manager (at least one)"],
                          ["recommended", "Recommended"], ["optional", "Optional"], ["system", "Checked only"]];
  function installBusy(s) {
    return !s.can_install || !!(s.job && s.job.running) || busy;
  }
  function renderInstall(s) {
    lastInstall = s;
    const note = $("in-note"), tools = $("in-tools");
    const job = s.job || {};
    if (!s.can_install) {
      note.textContent = s.reason || "Installing is not available on this system.";
      note.hidden = false;
    } else {
      note.hidden = true;
    }
    const rows = s.tools || [];
    const missing = rows.filter((t) => t.installable && t.status === "missing" && (t.group === "required" || t.group === "recommended"));
    const all = $("btn-in-all");
    all.hidden = !missing.length;
    all.disabled = installBusy(s);
    tools.textContent = "";
    for (const [group, title] of INSTALL_GROUPS) {
      const list = rows.filter((t) => t.group === group);
      if (!list.length) continue;
      const h = document.createElement("h3");
      h.textContent = title;
      tools.append(h);
      list.forEach((t) => {
        const row = document.createElement("div");
        row.className = "radio-row";
        const name = document.createElement("span");
        name.textContent = t.label + " \u2014 " + t.desc;
        const st = document.createElement("span");
        st.className = "v " + (t.level || "");
        st.textContent = t.status === "installed" ? "Installed" : t.status === "missing" ? "Missing" : (t.detail || "");
        row.append(name, st);
        if (t.installable) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.textContent = "Install";
          btn.disabled = t.status === "installed" || installBusy(s);
          btn.addEventListener("click", () => {
            let q = "Install " + t.label + " with apt (" + t.pkg + ")? This changes system software on this node.";
            if (t.warn) q += "\n\n" + t.warn;
            if (!confirm(q)) return;
            post("/api/install/start", { tools: [t.id], confirm: true }).then(() => pollInstall());
          });
          row.append(btn);
        }
        tools.append(row);
      });
    }
    $("in-reset").hidden = !s.can_reset;
    $("in-reset").disabled = busy;
    $("in-state").textContent = (job.message || "") + (job.bar ? "  " + job.bar : "");
    const out = $("in-out");
    out.textContent = installOutputText(s.output);
    out.scrollTop = out.scrollHeight;
  }
  $("btn-in-all").addEventListener("click", () => {
    const todo = ((lastInstall || {}).tools || []).filter((t) => t.installable && t.status === "missing" && (t.group === "required" || t.group === "recommended"));
    if (!todo.length) return;
    if (!confirm("Install these with apt?\n\n" + todo.map((t) => t.pkg).join(", ") + "\n\nThis changes system software on this node. A WiFi manager is never installed from here; use its own Install button.")) return;
    post("/api/install/start", { missing: true, confirm: true }).then(() => pollInstall());
  });
  $("in-reset").addEventListener("click", () => {
    if (askReset("install")) post("/api/install/reset", { confirm: true }).then(() => pollInstall());
  });
  async function pollInstall() {
    if (installPolling) return;
    installPolling = true;
    let r = null;
    try {
      r = await api("/api/install/status", {});
      if (r.status === 200) {
        if (tabOn("system")) renderInstall(r.data);
        else lastInstall = r.data;
        if (lastData) renderDots(lastData);
      }
    } catch (e) {
      // Not reachable right now; try again on the next tick.
    } finally {
      installPolling = false;
    }
  }
  setInterval(pollInstall, 5000);
  pollInstall();

  setDetails(detailsOpen);
  showTab(curTab);
  api("/api/whoami")
    .then((r) => { if (r.data.auth) showApp(); else showLogin(""); })
    .catch(() => showLogin("Can't reach wifimon."));
})();
</script>
</body>
</html>
"""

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

def login_ui_inject(html, input_id, nonce=""):
    head, sep, tail = html.rpartition("</body>")
    if not sep:
        return html
    return head + login_ui_html(input_id, nonce) + sep + tail


_page_cache: Optional[bytes] = None

def _page_bytes() -> bytes:
    global _page_cache
    if _page_cache is None:
        _page_cache = login_focus_inject(login_ui_inject(_PAGE_HTML.replace("__APP_VERSION__", APP_VERSION), "login-pw"), "login-pw").encode("utf-8")
    return _page_cache

def run() -> None:
    log.info("wifimon %s starting — watchdog active on %s", APP_VERSION, INTERFACE)
    if os.geteuid() != 0:
        log.warning("Not running as root -- shutdown/poweroff and WiFi "
                     "reconnect commands will likely fail with permission errors.")

    _clear_shutdown_state()
    _marker_check_and_set()
    _load_saved_interface()
    _default_interface()
    _load_dev_modes()
    _keepoff_sync()
    _load_saved_settings()
    _load_watchdogs()
    _band_load()
    _apply_login_page_detection(DETECT_LOGIN_PAGES)
    _apply_keep_powersave_off(KEEP_POWERSAVE_OFF)
    _apply_hw_watchdog(HW_WATCHDOG_ON)
    _health_load()
    _recover_pending_change()
    _hotspot_recover()

    _service_info["root_pw"] = _root_password_status()
    if _service_info["root_pw"] == "none":
        log.warning("root has no usable password, so dashboard login will fail. "
                    "Set one with: sudo passwd root")

    watchdog = threading.Thread(target=_watchdog_loop, name="watchdog", daemon=True)
    watchdog.start()
    threading.Thread(target=_sd_watchdog_loop, name="sd-watchdog", daemon=True).start()
    threading.Thread(target=_alerts_loop, name="alerts", daemon=True).start()
    threading.Thread(target=_tunnel_guard_loop, name="tunnel-guard", daemon=True).start()
    _sd_notify("READY=1")
    threading.Thread(target=_collector_loop, name="status", daemon=True).start()
    threading.Thread(target=_nm_sync_loop, name="nm-sync", daemon=True).start()
    threading.Thread(target=_kmsg_loop, name="kmsg", daemon=True).start()
    threading.Thread(target=_nm_monitor_loop, name="nm-monitor", daemon=True).start()
    threading.Thread(target=_devmode_loop, name="dev-mode", daemon=True).start()
    threading.Thread(target=_band_loop, name="band", daemon=True).start()
    _nm_sync_wanted.set()

    httpd = _start_web()
    if httpd is None:
        while not _shutdown_event.wait(1.0):
            pass
    else:
        def _stopper() -> None:
            _shutdown_event.wait()
            httpd.shutdown()

        threading.Thread(target=_stopper, name="web-stop", daemon=True).start()
        scheme = "https" if _service_info["tls"] else "http"
        tool_announce("wifimon", HTTP_PORT, scheme, APP_VERSION)
        log.info("Dashboard listening on %s://%s:%d", scheme, HTTP_BIND, HTTP_PORT)
        try:
            httpd.serve_forever(poll_interval=0.5)
        finally:
            httpd.server_close()

    watchdog.join(timeout=10)
    _marker_clear()
    proc = _nm_monitor_proc
    if proc is not None and proc.poll() is None:
        proc.terminate()
    log.info("wifimon exiting")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="WiFi and Voltage Watchdog + Dashboard for Raspberry Pi")
    parser.add_argument("--install", action="store_true", help="Install wifimon as a systemd service")
    parser.add_argument("--uninstall", action="store_true", help="Remove wifimon systemd service")
    parser.add_argument("--setup-wifi", action="store_true", help="Add/import WiFi networks")
    parser.add_argument("--enable-changes", action="store_true", help="Does nothing now: dashboard changes are always on")
    parser.add_argument("--disable-changes", action="store_true", help="Does nothing now: dashboard changes are always on")
    args = parser.parse_args()
    _move_files()

    if args.enable_changes or args.disable_changes:
        print("  [i] Dashboard changes are always on now. Login and a local-network address are still required,")
        print("      so there is nothing to switch.")
        if not (args.install or args.uninstall or args.setup_wifi):
            sys.exit(0)

    if args.install:
        install_service()
    elif args.uninstall:
        uninstall_service()
    elif args.setup_wifi:
        run_wifi_setup()
        result = subprocess.run(["systemctl", "is-active", "--quiet", "wifimon.service"])
        if result.returncode == 0:
            subprocess.run(["systemctl", "restart", "wifimon.service"], check=False)
            print("  [+] Restarted wifimon.service to pick up the new network(s)")
    else:
        run()
