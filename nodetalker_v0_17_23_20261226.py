#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import argparse
import array
import base64
import configparser
import glob
import gzip
import hashlib
import http.client
import ipaddress
import json
import math
import operator
import os
import queue
import re
import secrets
import shutil
import signal
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


VERSION = "0.17.23"
DATE_STR = "2026-11-23"
APP_NAME = "Node Talker"

INSTALL_BIN_PATH = "/usr/local/bin/nodetalker.py"
INSTALL_DIR = "/usr/local/lib/asl_dvs/nodetalker"
SERVICE_NAME = "nodetalker.service"
SYSTEMD_SERVICE_PATH = "/etc/systemd/system/nodetalker.service"
LEGACY_BIN_PATH = "/usr/local/bin/nodelisten.py"
LEGACY_INSTALL_DIR = "/usr/local/lib/asl_dvs/nodelisten"
LEGACY_SERVICE = "nodelisten.service"
LEGACY_SERVICE_PATH = "/etc/systemd/system/nodelisten.service"
_SYSTEMD_UNIT_DIR = "/etc/systemd/system"

CONFIG_DIR = os.environ.get("NODETALKER_CONFIG_DIR", "/etc/asl_dvs")
DATA_DIR = os.environ.get("NODETALKER_DATA_DIR") or (CONFIG_DIR if "NODETALKER_CONFIG_DIR" in os.environ else "/var/lib/asl_dvs/nodetalker")
CONFIG_PATH = os.path.join(CONFIG_DIR, "nodetalker.conf")
CONFIG_SECTION = "nodetalker"
BACKUP_DIR = os.path.join(DATA_DIR, "nodetalker_backups")
BACKUP_KEEP = 10
RESTORE_PATH = os.path.join(DATA_DIR, "nodetalker_restore.json")
RESTORE_MAX_AGE_SEC = 1800
RPT_CONF = os.environ.get("NODETALKER_RPT_CONF", "/etc/asterisk/rpt.conf")
FEED_PYTHON = "/usr/bin/python3"
FEED_MARKS = ("nodelisten.py,--feed,", "nodetalker.py,--feed,")
HOOK_NOTE = "; nodetalker: sends this node's audio to Node Talker (remove it from the RX card)"
HOOK_NOTES = (HOOK_NOTE, "; nodelisten: sends this node's audio to the Node Listen page (remove it from that page)")

_LAUNCHER_PATH = "/usr/local/bin/asl_dvs_launch.py"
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


def service_content(run_path):
    return f"""[Unit]
Description=Node Talker: ASL node audio in the browser
After=network.target asterisk.service

[Service]
Type=notify
NotifyAccess=main
ExecStart=/usr/bin/python3 {_LAUNCHER_PATH} {run_path}
Restart=always
RestartSec=3s
TimeoutStartSec=60
WatchdogSec=60s
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
Alias=nodelisten.service
"""

MAX_JSON_BYTES = 64 * 1024
FRAME_SAMPLES = 160
FRAME_BYTES = FRAME_SAMPLES * 2
FRAME_SEC = 0.02
IN_QUEUE_MAX = 25
IN_QUEUE_TRIM = 10
LISTENER_QUEUE_MAX = 150
LISTENER_SNDBUF = 65536
ACTIVE_DB = -50.0
ACTIVE_HOLD_SEC = 0.6
KERCHUNK_MAX_SEC = 0.4

_START_TIME = time.time()

_log = deque(maxlen=400)
_log_lock = threading.Lock()
_log_seq = 0
_LOG_CTRL_RE = re.compile(r"[\r\n\x00-\x08\x0b\x0c\x0e-\x1f]")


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


def log_event(message, level="info"):
    global _log_seq
    msg = _LOG_CTRL_RE.sub(" ", str(message))
    with _log_lock:
        _log_seq += 1
        _log.append({"id": _log_seq, "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                     "level": level, "msg": msg})
    try:
        print(f"[{level}] {msg}", flush=True)
    except Exception:
        pass


DEFAULT_CONFIG = {
    "port": 8993,
    "udp_port": 6200,
    "node": "",
    "max_listeners": 3,
    "public_listen": False,
    "https": True,
    "tot_sec": 120,
    "busy_lockout": True,
    "kerchunk_delay_ms": 0,
    "kerchunk_quiet_sec": 0,
    "tune_enabled": False,
    "tx_gain_db": 0,
    "rx_gain_db": 0,
    "jitter_ms": 250,
    "jitter_adapt": True,
    "rx_plc": True,
    "tx_buffer_ms": 120,
    "allow_wan": False,
    "public_hostname": "",
    "rx_hpf": True,
    "rx_agc": True,
    "rx_gate": 1,
    "rx_notch_hz": 0.0,
    "rx_notch_auto": False,
    "balancer_off": False,
    "ptt_mode": "hold",
    "ptt_guard_sec": 60,
    "ptt_rx_gap": False,
    "phone_tones": True,
    "phone_open": "*99",
    "phone_close": "#",
    "phone_lead_ms": 500,
    "listen_from": "main",
}


def _parse_bool(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _norm_int(lo, hi, error):
    def norm(value):
        v = int(str(value).strip())
        if not lo <= v <= hi:
            raise ValueError(error)
        return v
    return norm


_norm_port = _norm_int(1024, 65535, "port must be 1024-65535")
_norm_listeners = _norm_int(1, 10, "max_listeners must be 1-10")
_norm_tot = _norm_int(30, 600, "tot_sec must be 30-600")
_norm_txbuf = _norm_int(40, 400, "tx_buffer_ms must be 40-400")
_norm_jitter = _norm_int(100, 1500, "jitter_ms must be 100-1500")


_HOST_NAME_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def _norm_public_host(value):
    v = str(value or "").strip().lower()
    if v.startswith("https://"):
        v = v[8:]
    v = v.rstrip("/")
    if v and not _HOST_NAME_RE.match(v):
        raise ValueError("public_hostname must be a host name such as node.example.com, or empty")
    return v


def _norm_kc_quiet(value):
    v = int(str(value).strip())
    if v != 0 and not 5 <= v <= 600:
        raise ValueError("kerchunk_quiet_sec must be 0 (always) or 5-600")
    return v


KC_DELAY_MIN_MS = 600


def _norm_kc_delay(value):
    v = int(str(value).strip())
    if v != 0 and not 100 <= v <= 1000:
        raise ValueError("kerchunk_delay_ms must be 0 (off) or 600-1000")
    return 1000 if 0 < v < KC_DELAY_MIN_MS else v


PTT_GUARDS = (30, 60, 90, 120, 180)


def _norm_ptt_mode(value):
    v = str(value).strip().lower()
    if v not in ("hold", "tap"):
        raise ValueError("ptt_mode must be hold or tap")
    return v


def _norm_ptt_guard(value):
    v = int(str(value).strip())
    if v not in PTT_GUARDS:
        raise ValueError("ptt_guard_sec must be 30, 60, 90, 120 or 180")
    return v


def _norm_listen_from(value):
    v = str(value).strip().lower()
    if v not in ("main", "node"):
        raise ValueError("listen_from must be main or node")
    return v


def _norm_phone_code(value):
    v = str(value).strip()
    if not re.fullmatch(r"[0-9*#]{1,8}", v):
        raise ValueError("phone tones must be 1-8 of 0-9, * and #")
    return v


def _norm_node(value):
    v = str(value).strip()
    if v and not re.fullmatch(r"\d{1,7}", v):
        raise ValueError("node must be a node number")
    return v


def _norm_gain(value):
    try:
        v = int(round(float(str(value).strip())))
    except OverflowError:
        raise ValueError("gains must be -12 to +12 dB")
    if not -12 <= v <= 12:
        raise ValueError("gains must be -12 to +12 dB")
    return v


def _norm_notch(value):
    try:
        v = round(float(str(value).strip()), 1)
    except (OverflowError, ValueError):
        raise ValueError("CTCSS notch must be 0 (off) or 60 to 300 Hz")
    if v == 0:
        return 0.0
    if not 60.0 <= v <= 300.0:
        raise ValueError("CTCSS notch must be 0 (off) or 60 to 300 Hz")
    return v


_NORMALIZERS = {
    "port": _norm_port,
    "udp_port": _norm_port,
    "node": _norm_node,
    "max_listeners": _norm_listeners,
    "public_listen": _parse_bool,
    "https": _parse_bool,
    "tot_sec": _norm_tot,
    "busy_lockout": _parse_bool,
    "kerchunk_delay_ms": _norm_kc_delay,
    "kerchunk_quiet_sec": _norm_kc_quiet,
    "tune_enabled": _parse_bool,
    "tx_gain_db": _norm_gain,
    "rx_gain_db": _norm_gain,
    "jitter_ms": _norm_jitter,
    "jitter_adapt": _parse_bool,
    "rx_plc": _parse_bool,
    "tx_buffer_ms": _norm_txbuf,
    "allow_wan": _parse_bool,
    "public_hostname": _norm_public_host,
    "ptt_mode": _norm_ptt_mode,
    "ptt_guard_sec": _norm_ptt_guard,
    "ptt_rx_gap": _parse_bool,
    "phone_tones": _parse_bool,
    "phone_open": _norm_phone_code,
    "phone_close": _norm_phone_code,
    "phone_lead_ms": _norm_int(0, 3000, "phone_lead_ms must be 0-3000"),
    "rx_hpf": _parse_bool,
    "rx_agc": _parse_bool,
    "rx_gate": _norm_int(0, 2, "rx_gate must be 0, 1 or 2"),
    "rx_notch_hz": _norm_notch,
    "rx_notch_auto": _parse_bool,
    "balancer_off": _parse_bool,
    "listen_from": _norm_listen_from,
}

_config = dict(DEFAULT_CONFIG)
_config_lock = threading.Lock()


def _cfg_get(key):
    with _config_lock:
        return _config[key]


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    cp = configparser.ConfigParser()
    try:
        cp.read(CONFIG_PATH)
    except configparser.Error as exc:
        log_event(f"Config: {CONFIG_PATH} could not be read ({exc}); using defaults", "warn")
    sec = CONFIG_SECTION
    if cp.has_section(sec):
        for key, norm in _NORMALIZERS.items():
            if cp.has_option(sec, key):
                try:
                    cfg[key] = norm(cp.get(sec, key))
                except ValueError as exc:
                    log_event(f"Config: bad {key} ({exc}); using {DEFAULT_CONFIG[key]}", "warn")
        if not cp.has_option(sec, "balancer_off") and cp.has_option(sec, "tests_off"):
            cfg["balancer_off"] = "balance" in cp.get(sec, "tests_off").split(",")
    with _config_lock:
        _config.clear()
        _config.update(cfg)
    return cfg


def _remove_quiet(path):
    try:
        os.remove(path)
    except OSError:
        pass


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


def _atomic_write(path, data, mode=0o644, like=None):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if like is not None:
        atomic_write(path, data, new_mode=like.st_mode & 0o7777)
    else:
        atomic_write(path, data, mode=mode)


def save_config(cfg):
    vals = {key: 'true' if cfg[key] is True else 'false' if cfg[key] is False else cfg[key] for key in DEFAULT_CONFIG}
    try:
        with open(CONFIG_PATH, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        text = ""
    _atomic_write(CONFIG_PATH, ini_update(_drop_section(text, "nodelisten"), CONFIG_SECTION, vals), 0o644)


def _drop_section(text, name):
    out = []
    skip = False
    for line in text.splitlines():
        head = line.strip()
        if head.startswith("[") and head.endswith("]"):
            skip = head[1:-1].strip().lower() == name
        if not skip:
            out.append(line)
    return "\n".join(out)


def config_update(body):
    with _config_lock:
        old = dict(_config)
    cfg = dict(old)
    errors = []
    for key, norm in _NORMALIZERS.items():
        if key in body:
            try:
                cfg[key] = norm(body[key])
            except (ValueError, TypeError) as exc:
                errors.append(str(exc))
    if cfg["port"] == cfg["udp_port"]:
        errors.append("port and udp_port must differ")
    if errors:
        return {"ok": False, "error": "; ".join(errors)}
    try:
        save_config(cfg)
    except OSError as exc:
        return {"ok": False, "error": f"could not save {CONFIG_PATH}: {exc}"}
    with _config_lock:
        _config.update(cfg)
    restart = any(cfg[k] != old[k] for k in ("port", "udp_port", "https"))
    msg = "Saved."
    if cfg["listen_from"] != old["listen_from"]:
        msg += " " + LISTEN.picked(cfg["listen_from"])
    if cfg["udp_port"] != old["udp_port"]:
        try:
            st = rpt_state()
            hooked = [n["node"] for n in st["nodes"] if n["ours"]]
            if hooked:
                r = hook_enable(hooked[0])
                msg += " " + r.get("message", r.get("error", ""))
        except OSError as exc:
            msg += f" rpt.conf not updated: {exc}"
    if restart:
        msg += " Node Talker restarts to use the new setting."
        if not _schedule_restart():
            msg += " (Restart it by hand: systemctl restart nodetalker)"
    log_event(f"Config saved: {json.dumps({k: cfg[k] for k in DEFAULT_CONFIG})}", "ok")
    return {"ok": True, "message": msg.strip(), "restart": restart}


_AUTH_ACCOUNT = "root"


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


def _read_shadow_hash(account):
    return read_shadow_hash(account, lambda text: log_event(text, "warn"))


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


_crypt = CryptCheck(lambda text: log_event(text, "warn"))


def _crypt_verify(password, stored_hash):
    return _crypt.verify(password, stored_hash)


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


def _verify_root_password(password):
    return verify_password(password, _AUTH_ACCOUNT, _crypt, lambda text: log_event(text, "warn"))


def _root_backend_available():
    import importlib.util
    if importlib.util.find_spec("pam") is not None:
        return True
    stored = _read_shadow_hash(_AUTH_ACCOUNT)
    return bool(stored) and stored[0] not in ("!", "*")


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


_SESSION_COOKIE_NAME = "asl_dvs_session"
_SESS_POLICY = sess_policy("standard")
_sess_local = threading.local()
_stamp_cache = [0.0, ""]
_refused_seen = {}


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


def _auth_warn(message):
    log_event(message, "warn")


def _pw_stamp():
    now = time.time()
    if now - _stamp_cache[0] > 5:
        try:
            hashed = _read_shadow_hash(_AUTH_ACCOUNT)
        except Exception:
            hashed = None
        if hashed is not None:
            _stamp_cache[0] = now
            _stamp_cache[1] = sess_stamp(hashed)
    return _stamp_cache[1] or None


def _issue_session():
    return auth_issue(_SESS_POLICY, _pw_stamp() or "", _auth_warn)


def _check_session(token):
    _sess_local.renew = 0
    ok, age = auth_check(token, _SESS_POLICY, _pw_stamp(), True, _auth_warn)
    if ok and age:
        _sess_local.renew = age
    return ok


def _revoke_all_sessions():
    return auth_revoke_all(_auth_warn)


def _auth_lockout_remaining(client_ip, wan=False):
    return auth_lock_wait(client_ip, wan, _auth_warn)


def _record_auth_failure(client_ip, wan=False):
    wait, wan_count = auth_lock_fail(client_ip, wan, _auth_warn)
    if wan and wan_count == 20:
        log_event("Auth: 20 failed internet logins in 10 min; internet logins wait until that window ends", "warn")
    if wait > 0:
        log_event(f"Auth: {client_ip} locked out for {int(wait)}s after repeated failed attempts", "warn")


def _record_auth_success(client_ip):
    auth_lock_ok(client_ip, _auth_warn)


_TAILNET = ipaddress.ip_network("100.64.0.0/10")
_PROXY_HEADERS = ("Forwarded", "X-Forwarded-For", "X-Real-IP", "CF-Connecting-IP", "Tailscale-Funnel-Request")


def _parse_ip(text):
    import ipaddress
    try:
        ip = ipaddress.ip_address(str(text).strip().strip("[]"))
    except ValueError:
        return None
    return ip.ipv4_mapped or ip if ip.version == 6 else ip


def _is_lan(text):
    ip = _parse_ip(text)
    if ip is None:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or (ip.version == 4 and ip in _TAILNET)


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


def _http_responsive(port, tls=False):
    try:
        if tls:
            conn = http.client.HTTPSConnection("127.0.0.1", port, timeout=5, context=ssl._create_unverified_context())
        else:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", "/api/health")
            resp = conn.getresponse()
            resp.read()
            return resp.status == 200
        finally:
            conn.close()
    except Exception:
        return False


def _sd_watchdog_loop(port, tls=False):
    if not os.environ.get("NOTIFY_SOCKET"):
        return
    try:
        interval_usec = int(os.environ.get("WATCHDOG_USEC", "0"))
    except ValueError:
        interval_usec = 0
    period = (interval_usec / 1e6 / 2.0) if interval_usec > 0 else 30.0
    period = max(5.0, min(period, 300.0))
    log_event(f"systemd watchdog active, pinging every {period:.0f}s while healthy")
    warned = False
    while True:
        try:
            pump_ok = time.monotonic() - HUB.pump_beat < 5.0 and time.monotonic() - TALKER.beat < 5.0
            if pump_ok and _http_responsive(port, tls):
                _sd_notify("WATCHDOG=1")
                warned = False
            elif not warned:
                warned = True
                log_event("Health check failed (web server or audio pump); withholding the watchdog ping", "err")
        except Exception:
            pass
        time.sleep(period)


def _schedule_restart():
    if not os.environ.get("NOTIFY_SOCKET") or os.geteuid() != 0:
        return False
    try:
        subprocess.Popen(["systemd-run", "--quiet", "--collect", "--on-active=2",
                          "--unit=nodetalker-selfrestart", "systemctl", "restart", SERVICE_NAME],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError as exc:
        log_event(f"Restart scheduling failed: {exc}", "err")
        return False


def _ulaw_byte(s):
    sign = 0x80 if s < 0 else 0
    s = min(-s if s < 0 else s, 32635) + 0x84
    exp, mask = 7, 0x4000
    while exp > 0 and not (s & mask):
        exp -= 1
        mask >>= 1
    return ~(sign | (exp << 4) | ((s >> (exp + 3)) & 0x0F)) & 0xFF


ULAW_TABLE = bytes(_ulaw_byte(i - 65536 if i >= 32768 else i) for i in range(65536))
ULAW_SILENCE = bytes([ULAW_TABLE[0]]) * FRAME_SAMPLES
PCM_SILENCE = b"\x00" * FRAME_BYTES


def _samples(frame, code="h"):
    a = array.array(code)
    a.frombytes(frame)
    return a


def ulaw_encode(frame):
    return bytes(map(ULAW_TABLE.__getitem__, _samples(frame, "H")))


def frame_db(frame):
    a = _samples(frame)
    if not a:
        return -120.0
    ms = sum(x * x for x in a) / len(a)
    if ms <= 0:
        return -120.0
    return max(-120.0, 10.0 * math.log10(ms / (32768.0 * 32768.0)))


_active_gain = {"target": None, "rx_gain_db": None, "tx_gain_db": None}


def tune_value(key):
    if key in ("rx_gain_db", "tx_gain_db"):
        ov = _active_gain.get(key)
        if ov is not None:
            return ov
    if not _cfg_get("tune_enabled"):
        return DEFAULT_CONFIG[key]
    return _cfg_get(key)


GAIN_KNEE = 29000
GAIN_SPAN = 32767 - GAIN_KNEE


def apply_gain(frame, gain_db):
    if not gain_db:
        return frame
    g = 10.0 ** (gain_db / 20.0)
    a = _samples(frame)
    if not a:
        return frame
    if max(max(a), -min(a)) * g <= GAIN_KNEE:
        return array.array("h", map(round, map(g.__mul__, a))).tobytes()
    for i, x in enumerate(a):
        v = x * g
        if v > GAIN_KNEE:
            v = GAIN_KNEE + GAIN_SPAN * math.tanh((v - GAIN_KNEE) / GAIN_SPAN)
        elif v < -GAIN_KNEE:
            v = -GAIN_KNEE - GAIN_SPAN * math.tanh((-v - GAIN_KNEE) / GAIN_SPAN)
        a[i] = int(round(v))
    return a.tobytes()


def fade_out(frame):
    a = _samples(frame)
    n = len(a)
    for i in range(n):
        a[i] = int(round(a[i] * (n - 1 - i) / n))
    return a.tobytes()


def fade_in(frame):
    a = _samples(frame)
    n = len(a)
    for i in range(n):
        a[i] = int(round(a[i] * (i + 1) / n))
    return a.tobytes()


def peak_db(frame):
    a = _samples(frame)
    if not a:
        return -120.0
    pk = max(max(a), -min(a))
    return -120.0 if pk <= 0 else max(-120.0, 20.0 * math.log10(pk / 32768.0))


def _hp_section(q, fc=300.0, fs=8000.0):
    w = 2 * math.pi * fc / fs
    c, al = math.cos(w), math.sin(w) / (2 * q)
    a0 = 1 + al
    return ((1 + c) / 2 / a0, -(1 + c) / a0, (1 + c) / 2 / a0, -2 * c / a0, (1 - al) / a0)


HP_SECTIONS = (_hp_section(0.5412), _hp_section(1.3066))
HP_GAIN = HP_SECTIONS[0][0] * HP_SECTIONS[1][0]
HP_GAIN2 = HP_GAIN * HP_GAIN
NOTCH_Q = 25.0
NOTCH_FS = 8000.0
_notch_cache = {}


def _notch_section(hz, q=NOTCH_Q, fs=NOTCH_FS):
    w = 2 * math.pi * hz / fs
    c, al = math.cos(w), math.sin(w) / (2 * q)
    a0 = 1 + al
    return (1 / a0, -2 * c / a0, 1 / a0, -2 * c / a0, (1 - al) / a0)


def _dot(a, b):
    if hasattr(math, "sumprod"):
        return math.sumprod(a, b)
    return sum(map(operator.mul, a, b))
AGC_TARGET_DB = -20.0
AGC_MIN_DB = -6.0
AGC_CAP_DB = -12.0
AGC_FAST_IDLE = 30
AGC_MAX_DB = 18.0
AGC_ACTIVE_DB = -45.0
GATE_DELAY = 4
RX_QUIET_DB = -65.0
GATE_RULES = {1: {"close_db": -55.0, "hold": 20, "r1": 0.3, "noise_db": -24.0, "frames": 4},
              2: {"close_db": -48.0, "hold": 12, "r1": 0.45, "noise_db": -30.0, "frames": 3}}
SPEECH_R1 = 0.55
GATE_PREROLL = 2
CTCSS_TONES = (67.0, 69.3, 71.9, 74.4, 77.0, 79.7, 82.5, 85.4, 88.5, 91.5, 94.8, 97.4, 100.0, 103.5, 107.2, 110.9,
               114.8, 118.8, 123.0, 127.3, 131.8, 136.5, 141.3, 146.2, 151.4, 156.7, 159.8, 162.2, 165.5, 167.9,
               171.3, 173.8, 177.3, 179.9, 183.5, 186.2, 189.9, 192.8, 196.6, 199.5, 203.5, 206.5, 210.7, 218.1,
               225.7, 229.1, 233.6, 241.8, 250.3, 254.1)
DET_DECIM = 8
DET_RATE = 8000.0 / DET_DECIM
DET_COEFF = tuple(2.0 * math.cos(2.0 * math.pi * hz / DET_RATE) for hz in CTCSS_TONES)
DET_FRAMES = 100
DET_SAMPLES = DET_FRAMES * 160 // DET_DECIM
DET_LINE = 30.0
DET_NEIGHBOUR = 10.0
DET_MIN_DB = -60.0
DET_CONFIRM = 2
DET_LOST = 5


class RxClean:
    def __init__(self):
        self.reset()
        self.busy_sec = 0.0
        self.load_pct = 0.0
        self._load_t = time.monotonic()

    def reset(self):
        self.z = (0.0,) * 4
        self.nz = (0.0,) * 4
        self.gain_db = 0.0
        self.level_s = None
        self.fast = 0
        self.idle = 999
        self.open = False
        self.quiet = 0
        self.noisy = 0
        self.tail = False
        self.calm = 0
        self.delay = deque()
        self.prev_g = 1.0
        self.r2 = 1.0
        self.out_keep = False
        self.auto_hz = None
        self._det_clear()

    def _det_clear(self):
        self.det_s1 = [0.0] * len(CTCSS_TONES)
        self.det_s2 = [0.0] * len(CTCSS_TONES)
        self.det_n = 0
        self.det_cand = None
        self.det_seen = 0
        self.det_miss = 0

    def _detect(self, a):
        s1, s2 = self.det_s1, self.det_s2
        coeff = DET_COEFF
        k = range(len(coeff))
        for i in range(0, len(a) - DET_DECIM + 1, DET_DECIM):
            x = sum(a[i:i + DET_DECIM]) / DET_DECIM
            for j in k:
                s0 = x + coeff[j] * s1[j] - s2[j]
                s2[j] = s1[j]
                s1[j] = s0
        self.det_n += 1
        if self.det_n >= DET_FRAMES:
            self._det_window()

    def _det_window(self):
        pw = [x * x + y * y - c * x * y for x, y, c in zip(self.det_s1, self.det_s2, DET_COEFF)]
        self.det_s1 = [0.0] * len(pw)
        self.det_s2 = [0.0] * len(pw)
        self.det_n = 0
        best = max(range(len(pw)), key=pw.__getitem__)
        top = pw[best]
        amp = 2.0 * math.sqrt(max(top, 0.0)) / DET_SAMPLES
        near = max(pw[max(best - 1, 0)] if best else 0.0, pw[best + 1] if best + 1 < len(pw) else 0.0)
        found = (top > DET_LINE * max(sorted(pw)[len(pw) // 2], 1e-9) and top > DET_NEIGHBOUR * max(near, 1e-9)
                 and amp >= 32768.0 * 10.0 ** (DET_MIN_DB / 20.0))
        if not found:
            self.det_cand = None
            self.det_seen = 0
            self.det_miss += 1
            if self.det_miss >= DET_LOST and self.auto_hz is not None:
                self.auto_hz = None
                self.nz = (0.0,) * 4
            return
        self.det_miss = 0
        if best == self.det_cand:
            self.det_seen += 1
        else:
            self.det_cand, self.det_seen = best, 1
        if self.det_seen >= DET_CONFIRM and CTCSS_TONES[best] != self.auto_hz:
            self.auto_hz = CTCSS_TONES[best]
            self.nz = (0.0,) * 4

    def _filter(self, a, hpf):
        sc = HP_GAIN if hpf else 1.0
        if not hpf:
            ys = [float(v) for v in a]
        else:
            a1, a2, d1, d2 = HP_SECTIONS[0][3], HP_SECTIONS[0][4], HP_SECTIONS[1][3], HP_SECTIONS[1][4]
            s1, s2, t1, t2 = self.z
            ys = []
            put = ys.append
            for v in a:
                w = v + s1
                s1 = s2 - 2.0 * v - a1 * w
                s2 = v - a2 * w
                y = w + t1
                t1 = t2 - 2.0 * w - d1 * y
                t2 = w - d2 * y
                put(y)
            self.z = (s1, s2, t1, t2)
        hz = _cfg_get("rx_notch_hz") or (self.auto_hz if _cfg_get("rx_notch_auto") else None)
        if hz:
            ys = self._notch(ys, hz)
        n = len(ys)
        ss = _dot(ys, ys)
        r1 = _dot(ys[1:], ys[:-1]) / ss if ss > 0 else 1.0
        self.r2 = _dot(ys[2:], ys[:-2]) / ss if ss > 0 else 1.0
        db = 10.0 * math.log10(max(ss * sc * sc / n / 1073741824.0, 1e-30)) if ss > 0 else -120.0
        return ys, db, r1, sc

    def _notch(self, ys, hz):
        sec = _notch_cache.get(hz)
        if sec is None:
            if len(_notch_cache) > 8:
                _notch_cache.clear()
            sec = _notch_cache[hz] = _notch_section(hz)
        b0, b1, b2, a1, a2 = sec
        x1, x2, y1, y2 = self.nz
        out = []
        for v in ys:
            y = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
            x2, x1, y2, y1 = x1, v, y1, y
            out.append(y)
        self.nz = (x1, x2, y1, y2)
        return out

    def _agc(self, db, speechy):
        if not speechy:
            self.idle += 1
            return
        if self.idle > AGC_FAST_IDLE:
            self.fast = 25
        self.idle = 0
        p = 10.0 ** (db / 10.0)
        self.level_s = p if self.level_s is None else 0.85 * self.level_s + 0.15 * p
        want = AGC_TARGET_DB - 10.0 * math.log10(max(self.level_s, 1e-12))
        want = max(AGC_MIN_DB, min(AGC_MAX_DB, want))
        if want < self.gain_db:
            self.gain_db = max(want, self.gain_db - 1.5)
        else:
            self.gain_db = min(want, self.gain_db + (0.5 if self.fast > 0 else 0.06))
        if self.fast > 0:
            self.fast -= 1

    def _gate(self, db, r1, mode):
        r = GATE_RULES[mode]


        flat = abs(r1) < r["r1"] and abs(self.r2) < r["r1"]
        if db > r["noise_db"] and flat:
            self.noisy += 1
            self.calm = 0
        else:
            self.noisy = 0
            self.calm = self.calm + 1 if r1 > SPEECH_R1 and db > r["close_db"] + 3 else 0
            if self.tail and self.calm >= 3:
                self.tail = False
        hit = self.noisy >= r["frames"] and self.open
        if hit and not self.tail:
            self.tail = True
        if db < r["close_db"]:
            self.quiet += 1
            if self.quiet >= r["hold"]:
                self.open = False
                self.tail = False
        else:
            self.quiet = 0
            if db > r["close_db"] + 3 and not self.tail:
                self.open = True
        return self.open and not self.tail, hit

    def _out(self, pcm, keep, t0):
        self.delay.append((pcm, keep))
        if len(self.delay) <= GATE_DELAY:
            self._account(t0)
            return PCM_SILENCE
        pcm, keep = self.delay.popleft()
        nxt = self.delay[0][1] if self.delay else keep
        was, self.out_keep = self.out_keep, keep
        if keep and not was:
            pcm = fade_in(pcm)
        if keep and not nxt:
            pcm = fade_out(pcm)
        self._account(t0)
        return pcm if keep else PCM_SILENCE

    def process(self, frame, user_db, raw_db=0.0):
        t0 = time.thread_time()
        hpf, agc, gate = _cfg_get("rx_hpf"), _cfg_get("rx_agc"), _cfg_get("rx_gate")
        notch = _cfg_get("rx_notch_hz")
        auto = bool(_cfg_get("rx_notch_auto")) and not notch
        if not auto and (self.auto_hz is not None or self.det_n):
            self.auto_hz = None
            self._det_clear()
        if not (hpf or agc or gate or notch or auto):
            if self.delay or any(self.z) or any(self.nz) or self.gain_db:
                self.reset()
            out = apply_gain(frame, user_db)
            self._account(t0)
            return out
        if raw_db < RX_QUIET_DB:
            self.z = (0.0,) * 4
            self.nz = (0.0,) * 4
            self.idle += 1
            if not gate:
                self.delay.clear()
                self._account(t0)
                return PCM_SILENCE
            self._gate(-120.0, 1.0, gate)
            return self._out(PCM_SILENCE, False, t0)
        a = _samples(frame)
        if auto:
            self._detect(a)
        ys, db, r1, sc = self._filter(a, hpf)
        speechy = db > AGC_ACTIVE_DB and r1 > 0.3
        if agc:
            self._agc(db, speechy)
        elif self.gain_db:
            self.gain_db = 0.0
        pk = max(map(abs, ys), default=0.0) * sc
        cut = False
        if agc and pk > 0:
            room = max(AGC_CAP_DB, 20.0 * math.log10(GAIN_KNEE / pk) - (user_db or 0))
            if self.gain_db > room:
                self.gain_db = room
                cut = True
        g1 = 10.0 ** ((self.gain_db + (user_db or 0)) / 20.0)
        g0, self.prev_g = self.prev_g, g1
        if cut and g1 < g0:
            g0 = g1
        n = len(ys)
        e0, e1 = g0 * sc, g1 * sc
        if pk * max(g0, g1) <= GAIN_KNEE:
            if abs(e1 - e0) < 1e-6:
                out = array.array("h", map(round, map(e1.__mul__, ys)))
            else:
                step = (e1 - e0) / n
                out = array.array("h", [round(y * (e0 + step * i)) for i, y in enumerate(ys)])
        else:
            out = array.array("h", bytes(2 * n))
            for i, y in enumerate(ys):
                v = y * (e0 + (e1 - e0) * i / n)
                if v > GAIN_KNEE:
                    v = GAIN_KNEE + GAIN_SPAN * math.tanh((v - GAIN_KNEE) / GAIN_SPAN)
                elif v < -GAIN_KNEE:
                    v = -GAIN_KNEE - GAIN_SPAN * math.tanh((-v - GAIN_KNEE) / GAIN_SPAN)
                out[i] = int(round(v))
        pcm = out.tobytes()
        if not gate:
            if self.delay:
                self.delay.clear()
            self._account(t0)
            return pcm
        was_open = self.open
        keep, hit = self._gate(db, r1, gate)
        if hit:
            for i in range(len(self.delay)):
                self.delay[i] = (self.delay[i][0], False)
        elif keep and not was_open:
            for i in range(max(0, len(self.delay) - GATE_PREROLL), len(self.delay)):
                self.delay[i] = (self.delay[i][0], True)
        return self._out(pcm, keep, t0)

    def idle_tick(self):
        self.idle += 1
        if self.idle > 150 and (self.delay or self.open):
            self.delay.clear()
            self.open = False
            self.tail = False
            self.out_keep = False

    def _account(self, t0):
        self.busy_sec += time.thread_time() - t0
        now = time.monotonic()
        if now - self._load_t >= 5.0:
            self.load_pct = round(100.0 * self.busy_sec / (now - self._load_t), 1)
            self.busy_sec = 0.0
            self._load_t = now


RXC = RxClean()


def paced_loop(step, what):
    nxt = time.monotonic()
    while True:
        nxt += FRAME_SEC
        delay = nxt - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        elif delay < -0.5:
            nxt = time.monotonic()
        try:
            step()
        except Exception as exc:
            log_event(f"{what} error: {exc}", "err")


def udp_socket(port=None):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if port is not None:
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", port))
        except OSError:
            sock.close()
            raise
    return sock


class _Listener:
    __slots__ = ("q", "closed", "ip", "since", "pcm", "sock", "client", "stalled")

    def __init__(self, ip, pcm=False):
        self.sock = None
        self.client = "other"
        self.stalled = False
        self.q = deque(maxlen=LISTENER_QUEUE_MAX)
        self.closed = False
        self.ip = ip
        self.since = time.time()
        self.pcm = pcm


SUITELOG_PATH = os.environ.get("NODETALKER_SUITELOG", "/run/asl_dvs/suitelog.jsonl")
SUITELOG_FLAG = os.environ.get("NODETALKER_SUITELOG_FLAG", "/run/asl_dvs/suitelog.on")
SUITELOG_SEG = 10000000
_sl_flag = {"at": -10.0, "salt": None}
_sl_ino = {"ino": None}


def suitelog_salt():
    now = time.monotonic()
    if now - _sl_flag["at"] > 2.0:
        _sl_flag["at"] = now
        _sl_flag["salt"] = suitelog_flag(SUITELOG_FLAG)
    return _sl_flag["salt"]


def suitelog_put(kind, data, always=False):
    salt = suitelog_salt()
    if salt is None and not always:
        return False
    try:
        suitelog_append(SUITELOG_PATH, {"kind": kind, "src": "nodetalker", "v": VERSION, "data": data},
                        salt, SUITELOG_SEG)
    except OSError:
        return False
    return True


KERCHUNK_LOG_PATH = os.path.join(DATA_DIR, "nodetalker_bursts.csv")
KERCHUNK_MIN_SEC = 0.1
KERCHUNK_LOG_MAX = 2000
KERCHUNK_LEARN_MIN = 6
KERCHUNK_LEARN_LO = 0.15
KERCHUNK_LEARN_HI = 0.8
_kc_lock = threading.Lock()
_kc_state = {"threshold": KERCHUNK_MAX_SEC, "learned": False, "labels": 0}
_kc_q = queue.Queue()
_kc_writer = None
_kc_last_id = 0


_kc_mem = threading.RLock()
_kc_cache = {"rows": None}


def _kc_csv_rows(path):
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()[1:]
    except OSError:
        return []
    rows = []
    for ln in lines:
        p = ln.split(",")
        if len(p) not in (5, 8) or not p[0].isdigit():
            continue
        try:
            row = {"id": p[0], "secs": float(p[1]), "peak": float(p[2]), "kerchunk": p[3] == "1", "label": p[4],
                   "source": "audio", "keyed_secs": None, "who": ""}
            if len(p) == 8:
                row.update(source=p[5] or "audio", keyed_secs=float(p[6]) if p[6] else None, who=p[7])
            rows.append(row)
        except ValueError:
            continue
    return rows


def _kc_norm(d):
    try:
        keyed = d.get("keyed_secs")
        return {"id": str(d["id"]), "secs": float(d["secs"]), "peak": float(d["peak"]), "kerchunk": bool(d["kerchunk"]),
                "label": str(d.get("label") or ""), "source": str(d.get("source") or "audio"),
                "keyed_secs": None if keyed is None else float(keyed), "who": str(d.get("who") or "")}
    except (KeyError, TypeError, ValueError):
        return None


def _kc_load():
    rows = []
    for r in suitelog_rows(SUITELOG_PATH, ("kc", "kc_label", "kc_reset", "kc_base")):
        kind, d = r.get("kind"), r.get("data")
        d = d if isinstance(d, dict) else {}
        if kind in ("kc_reset", "kc_base"):
            rows = []
        elif kind == "kc":
            row = _kc_norm(d)
            if row is not None:
                rows.append(row)
        elif kind == "kc_label":
            for x in rows:
                if x["id"] == str(d.get("id")):
                    x["label"] = str(d.get("label") or "")
    return rows[-KERCHUNK_LOG_MAX:]


def _kc_save(kind, data):
    suitelog_put(kind, data, always=True)
    try:
        ino = os.stat(SUITELOG_PATH).st_ino
    except OSError:
        return
    last, _sl_ino["ino"] = _sl_ino["ino"], ino
    if last is not None and ino != last:
        suitelog_put("kc_base", {}, always=True)
        for row in _kc_cache["rows"] or []:
            suitelog_put("kc", row, always=True)


def _kc_rows():
    with _kc_mem:
        if _kc_cache["rows"] is None:
            _kc_cache["rows"] = _kc_load()
        return [dict(r) for r in _kc_cache["rows"]]


def _kc_init():
    with _kc_mem:
        _kc_cache["rows"] = _kc_load()
        if _kc_cache["rows"] or not os.path.exists(KERCHUNK_LOG_PATH):
            return
        rows = _kc_csv_rows(KERCHUNK_LOG_PATH)[-KERCHUNK_LOG_MAX:]
        _kc_cache["rows"] = rows
        suitelog_put("kc_base", {}, always=True)
        for row in rows:
            suitelog_put("kc", row, always=True)
        try:
            os.replace(KERCHUNK_LOG_PATH, KERCHUNK_LOG_PATH + ".imported")
        except OSError:
            pass


def _kc_learn(rows):
    pts = sorted((r["secs"], r["label"] == "kerchunk") for r in rows if r["label"] in ("kerchunk", "real"))
    if len(pts) < KERCHUNK_LEARN_MIN or len({k for _, k in pts}) < 2:
        return KERCHUNK_MAX_SEC, False, len(pts)
    best = None
    for (a, _), (b, _) in zip(pts, pts[1:]):
        if a == b:
            continue
        t = (a + b) / 2
        err = sum(1 for s, k in pts if (s < t) != k)
        if best is None or err < best[0]:
            best = (err, t)
    if best is None or best[0] > len(pts) // 3 or best[1] > KERCHUNK_LEARN_HI:
        return KERCHUNK_MAX_SEC, False, len(pts)
    return round(min(max(best[1], KERCHUNK_LEARN_LO), KERCHUNK_LEARN_HI), 3), True, len(pts)


def _kc_refresh():
    thr, learned, n = _kc_learn(_kc_rows())
    _kc_state.update(threshold=thr, learned=learned, labels=n)


def _kc_add(secs, peak, source="audio", keyed_secs=None, who="", kerchunk=None):
    global _kc_last_id
    if kerchunk is None:
        kerchunk = secs < _kc_state["threshold"]
    _kc_last_id = max(int(time.time() * 1000), _kc_last_id + 1)
    row = {"id": str(_kc_last_id), "secs": secs, "peak": round(peak, 1), "kerchunk": kerchunk, "label": "",
           "source": source, "keyed_secs": keyed_secs, "who": re.sub(r"[^0-9A-Za-z]", "", who or "")}
    _kc_put("add", row)
    if kerchunk:
        if source == "keyed":
            log_event(f"Kerchunk: keyed {keyed_secs:.1f} s by {row['who'] or 'unknown'}, {secs:.1f} s of audio", "info")
        else:
            log_event(f"Kerchunk: {secs:.1f} s at {peak:.0f} dBFS, not treated as activity", "info")
    return row


def _kc_set_label(bid, label):
    with _kc_lock:
        with _kc_mem:
            _kc_rows()
            hit = [r for r in _kc_cache["rows"] if r["id"] == bid]
            if not hit:
                return False
            hit[0]["label"] = label
            _kc_save("kc_label", {"id": bid, "label": label})
    _kc_refresh()
    return True


def _kc_write_row(row):
    with _kc_lock:
        with _kc_mem:
            _kc_rows()
            kept = _kc_norm(row)
            if kept is None:
                return
            _kc_cache["rows"] = (_kc_cache["rows"] + [kept])[-KERCHUNK_LOG_MAX:]
            _kc_save("kc", kept)


def _kc_write_loop():
    while True:
        kind, arg = _kc_q.get()
        try:
            if kind == "add":
                _kc_write_row(arg)
            elif kind == "label":
                _kc_set_label(arg, "kerchunk")
        except Exception as exc:
            log_event(f"Burst log writer: {exc}", "err")
        finally:
            _kc_q.task_done()


def _kc_put(kind, arg):
    global _kc_writer
    if _kc_writer is None:
        _kc_writer = threading.Thread(target=_kc_write_loop, name="kc-writer", daemon=True)
        _kc_writer.start()
    _kc_q.put((kind, arg))


def _kc_report(rows):
    thr = _kc_state["threshold"]
    lab = [(r["secs"], r["label"] == "kerchunk") for r in rows if r["label"] in ("kerchunk", "real")]
    lab_k = sorted(s for s, k in lab if k)
    lab_r = sorted(s for s, k in lab if not k)
    return {"cutoff": thr, "learned": _kc_state["learned"], "bursts": len(rows),
            "kerchunk_flagged": sum(r["kerchunk"] for r in rows),
            "labels": {"kerchunk": len(lab_k), "real": len(lab_r)},
            "longest_kerchunk_label": round(lab_k[-1], 2) if lab_k else None,
            "shortest_real_label": round(lab_r[0], 2) if lab_r else None,
            "overlap": bool(lab_k and lab_r and lab_k[-1] >= lab_r[0]),
            "wrong_at_cutoff": sum(1 for s, k in lab if (s < thr) != k),
            "kerchunks_by_node": _kc_by_node(rows),
            "kerchunk_label_secs": [round(s, 2) for s in lab_k],
            "real_label_secs": [round(s, 2) for s in lab_r]}


def _kc_by_node(rows):
    out = {}
    for r in rows:
        if r["kerchunk"] and r.get("source") == "keyed":
            out[r.get("who") or "unknown"] = out.get(r.get("who") or "unknown", 0) + 1
    return out


def kerchunk_status(_body=None):
    rows = _kc_rows()
    day0 = time.mktime(time.strptime(time.strftime("%Y-%m-%d"), "%Y-%m-%d")) * 1000
    today = [r for r in rows if int(r["id"]) >= day0]
    return {"ok": True, "kerchunks_today": sum(r["kerchunk"] for r in today),
            "kerchunks_total": sum(r["kerchunk"] for r in rows), "bursts_today": len(today),
            "threshold": _kc_state["threshold"], "learned": _kc_state["learned"], "labels": _kc_state["labels"],
            "learn_min": KERCHUNK_LEARN_MIN,
            "bursts": [{"id": r["id"], "secs": round(r["secs"], 2), "peak": r["peak"], "kerchunk": r["kerchunk"],
                        "label": r["label"], "source": r.get("source", "audio"),
                        "keyed_secs": None if r.get("keyed_secs") is None else round(r["keyed_secs"], 2),
                        "who": r.get("who", "")} for r in rows[-300:][::-1]],
            "source": "keyed" if KEYED.ok else "audio", "keyed": KEYED.state(),
            "report": _kc_report(rows)}


def kerchunk_reset(_body=None):
    with _kc_lock:
        with _kc_mem:
            _kc_cache["rows"] = []
            _kc_save("kc_reset", {})
    _kc_refresh()
    log_event("Kerchunk log reset: the cut-off is back to the default", "warn")
    return {"ok": True, "message": "Reset."}


def kerchunk_label(body):
    bid = str(body.get("id", ""))
    label = body.get("label") or ""
    if label not in ("", "kerchunk", "real"):
        return {"ok": False, "error": "The label must be Kerchunk, Real, or none."}
    with _kc_lock:
        with _kc_mem:
            _kc_rows()
            hit = [r for r in _kc_cache["rows"] if r["id"] == bid]
            if not hit:
                return {"ok": False, "error": "That burst is no longer in the log."}
            hit[0]["label"] = label
            _kc_save("kc_label", {"id": bid, "label": label})
    _kc_refresh()
    return {"ok": True, "message": "Saved."}


AMI_CONF = os.environ.get("NODETALKER_AMI_CONF", "/etc/asterisk/manager.conf")
AMI_HOST = "127.0.0.1"
AMI_PORT = 5038
AMI_POLL_SEC = 0.25
AMI_RETRY_SEC = 10.0
AMI_IDLE_SEC = 20.0
AMI_PRE_GAP_SEC = 0.6
AMI_PRE_TAIL_SEC = 0.1
AMI_REPLY_SEC = 5.0
AMI_MAX_BYTES = 1000000
KERCHUNK_KEYED_MAX_SEC = 3.0


class AmiRefused(Exception):
    pass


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


def ami_output(lines):
    out = [ln[8:] for ln in lines if ln.startswith("Output: ")]
    if out:
        return "\n".join(out)
    if any(ln.startswith("Response: Follows") for ln in lines):
        body = [ln for ln in lines if not ln.startswith(("Response:", "ActionID:", "Privilege:", "--END COMMAND--"))]
        return "\n".join(body)
    return ""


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


def _ami_parse_keyed(lines):
    rx, links = False, []
    for ln in lines:
        if ln.startswith("Var: RPT_RXKEYED="):
            rx = ln.split("=", 1)[1].strip() == "1"
        elif ln.startswith("Var: RPT_ALINKS="):
            for item in ln.split("=", 1)[1].strip().split(",")[1:]:
                item = item.strip()
                if len(item) >= 3 and item[-1] == "K" and item[:-2] != TX_NODE:
                    links.append(item[:-2])
    return rx or bool(links), ("local" if rx else (links[0] if links else ""))


KEYLOG_KEEP = 200


class KeyLog:
    def __init__(self):
        self.lock = threading.Lock()
        self.items = deque(maxlen=KEYLOG_KEEP)

    def note(self, keyed, node, now=None):
        now = time.time() if now is None else now
        with self.lock:
            last = self.items[-1] if self.items else None
            if last is not None and not last["end"]:
                if keyed and last["node"] == node:
                    return
                last["end"] = now
            if keyed:
                self.items.append({"start": now, "end": 0.0, "node": node})

    def since(self, when):
        with self.lock:
            return [dict(k) for k in self.items if not k["end"] or k["end"] >= when]


KEYLOG = KeyLog()


class KeyedWatch:
    def __init__(self):
        self.lock = threading.Lock()
        self.wake_event = threading.Event()
        self.poll_now = threading.Event()
        self.wake_at = -1e9
        self.ok = False
        self.error = "not started"
        self.refused = None
        self.keyed = False
        self.fresh = False
        self.partial = False
        self.who = ""
        self.key_at = 0.0
        self.unkey_at = -1e9
        self.audio_frames = 0
        self.audio_peak = -120.0
        self.own = False
        self.pre = None

    def state(self):
        with self.lock:
            return {"ok": self.ok, "error": "" if self.ok else self.error, "keyed": self.keyed,
                    "who": self.who if self.keyed else ""}

    def wake(self, now):
        self.wake_at = now
        self.wake_event.set()

    def _wanted(self, now):
        return self.keyed or now - self.wake_at < AMI_IDLE_SEC

    def _note_pre(self, db, now):
        with self.lock:
            if not self.ok or self.keyed:
                return False
            pre = self.pre
            new = pre is None or now - pre["last"] > AMI_PRE_GAP_SEC
            if new:
                pre = self.pre = {"at": now, "last": now, "frames": 0, "peak": -120.0, "own": False}
            pre["last"] = now
            pre["frames"] += 1
            pre["peak"] = max(pre["peak"], db)
            pre["own"] = pre["own"] or bool(TALKER.keyed)
        if new:
            self.poll_now.set()
        return True

    def note_frame(self, db):
        if not self.ok:
            return
        if not self.keyed:
            if db <= ACTIVE_DB or self._note_pre(db, time.monotonic()):
                return
        if db > ACTIVE_DB:
            self.audio_frames += 1
            self.audio_peak = max(self.audio_peak, db)
        if TALKER.keyed:
            self.own = True

    def update(self, keyed, who, now):
        done = None
        lone = None
        with self.lock:
            first, self.fresh = self.fresh, False
            pre = self.pre
            if pre is not None and now - pre["last"] > AMI_PRE_GAP_SEC and not first:
                pre = self.pre = None
            if keyed and not self.keyed:
                self.keyed, self.who, self.key_at = True, who, now
                self.audio_frames, self.audio_peak = 0, -120.0
                self.own = TALKER.keyed
                self.partial = first and pre is None
                if pre is not None and (first or pre["at"] > self.unkey_at + AMI_PRE_TAIL_SEC):
                    self.key_at = pre["at"]
                    self.audio_frames, self.audio_peak = pre["frames"], pre["peak"]
                    self.own = self.own or pre["own"]
                self.pre = None
            elif not keyed and self.keyed:
                self.keyed, self.unkey_at = False, now
                if not self.partial:
                    done = (now - self.key_at, self.audio_frames * FRAME_SEC, self.audio_peak, self.who, self.own)
                self.partial = False
            elif first and not keyed and pre is not None:
                if now - pre["last"] > AMI_PRE_TAIL_SEC:
                    lone = pre
                self.pre = None
        if done:
            self._finish(*done)
        if lone:
            self._finish_audio(lone)

    def _finish_audio(self, pre):
        secs = pre["last"] - pre["at"] + FRAME_SEC
        if not pre["own"] and secs >= KERCHUNK_MIN_SEC:
            _kc_add(secs, pre["peak"])

    def _finish(self, keyed_secs, audio_secs, peak, who, own):
        if own or TALKER.keyed:
            return
        kerchunk = keyed_secs < KERCHUNK_KEYED_MAX_SEC and audio_secs < _kc_state["threshold"]
        _kc_add(audio_secs, peak, source="keyed", keyed_secs=keyed_secs, who=who, kerchunk=kerchunk)

    def _down(self, error):
        with self.lock:
            was = self.ok
            self.ok, self.error, self.keyed, self.partial = False, error, False, False
            pre, self.pre = self.pre, None
        KEYLOG.note(False, "")
        if was and pre is not None and time.monotonic() - pre["last"] > ACTIVE_HOLD_SEC:
            self._finish_audio(pre)
        if was:
            log_event(f"Key-up state from Asterisk lost ({error}); kerchunks and busy use audio again", "warn")

    def _session(self, node, user, secret):
        sock = socket.create_connection((AMI_HOST, AMI_PORT), timeout=5)
        try:
            fh = sock.makefile("rb")
            if not fh.readline(256).startswith(b"Asterisk Call Manager"):
                raise ValueError("that port is not the Asterisk manager")
            sock.sendall(ami_msg(Action="Login", Username=user, Secret=secret, Events="off", ActionID="ntlogin"))
            reply = ami_read_for(fh, "ntlogin")
            if "Response: Success" not in reply:
                if "Response: Error" in reply:
                    raise AmiRefused("Asterisk refused the AMI login")
                raise ValueError("the manager gave no answer to the login")
            with self.lock:
                self.fresh = True
            n = 0
            while True:
                n += 1
                if n % 20 == 0 and node != main_node():
                    return
                aid = f"nt{n}"
                sock.sendall(ami_msg(Action="RptStatus", Command="XStat", Node=node, ActionID=aid))
                lines = ami_read_for(fh, aid)
                if not any(ln.startswith("Var: RPT_RXKEYED=") for ln in lines):
                    raise ValueError(f"XStat for node {node} did not report RPT_RXKEYED")
                keyed, who = _ami_parse_keyed(lines)
                with self.lock:
                    first = not self.ok
                    self.ok, self.error = True, ""
                if first:
                    log_event(f"Key-up state from Asterisk (AMI {AMI_HOST}:{AMI_PORT}): kerchunks and busy follow key-ups", "ok")
                self.update(keyed, who, time.monotonic())
                KEYLOG.note(keyed, who)
                if not self._wanted(time.monotonic()):
                    return
                self.poll_now.wait(AMI_POLL_SEC)
                self.poll_now.clear()
        finally:
            sock.close()

    def loop(self):
        while True:
            if self.ok and not self._wanted(time.monotonic()):
                self.wake_event.clear()
                if not self._wanted(time.monotonic()):
                    self.wake_event.wait()
                continue
            node = main_node()
            user, secret = ami_credentials(AMI_CONF)
            if not user or not secret:
                self._down(f"no AMI login found in {AMI_CONF}")
            elif self.refused == (user, secret):
                self._down(f"Asterisk refused the AMI login for {user} in {AMI_CONF}")
            else:
                try:
                    self._session(node, user, secret)
                    continue
                except AmiRefused as exc:
                    self.refused = (user, secret)
                    self._down(f"{exc} for {user} in {AMI_CONF}")
                except (OSError, ValueError) as exc:
                    self._down(f"AMI {AMI_HOST}:{AMI_PORT}: {exc}")
            time.sleep(AMI_RETRY_SEC)

KEYED = KeyedWatch()


LISTEN_EVENTS_MAX = 20
LISTEN_WHY = ("button", "notification", "media_button", "auto_open", "balancer", "node_test", "headset_back",
              "headset_lost", "bluetooth_connect", "bluetooth_gone", "login_rejected", "stream_ended",
              "service_destroyed", "process_killed", "format_changed", "logout", "app_start", "app_stop",
              "client_closed", "write_timeout", "error", "pump_stopped", "page_frozen", "page_resumed", "page_hidden",
              "page_shown", "page_unload", "resumed_dead", "timeout", "connect", "tls", "reset", "closed", "http", "login",
              "reconnected", "other")
LISTEN_ACTIONS = ("connect", "disconnect", "page", "talk_fail", "talk_up")
LISTEN_DETAIL_NUM = ("vis", "screen", "fg", "doze", "psave", "ign", "bucket", "up", "trim", "code", "imp", "secs", "hid", "gap", "n")
LISTEN_DETAIL_STR = ("net", "exit", "err")
LISTEN_STR_MAX = 300
_LISTEN_STR_RE = re.compile(r"[^A-Za-z0-9_ .:/()\[\],%-]")
RXH_GAP_SEC = 0.06
RXH_BURST_SEC = 0.5
RXH_PUMP_LATE_SEC = 0.06
RXH_WRITE_NOTE_SEC = 0.05
RXH_WRITE_SLOW_SEC = 0.25
RXH_NET_ACTIVE_SEC = 5.0
RXH_NET_IDLE_SEC = 30.0
RXH_KEEP_MIN = 120
RXH_WINDOW_MIN = 5
RXH_JITTER_FLAG_MS = 60
RXH_CPU_FLAG = 90.0
RXH_CLIENT_MAX = 100000
RXH_LINKS_MAX = 8
RXH_OUTQ_STALL_MS = 500
RXH_OUTQ_NOTE_MS = 100
RXH_OUTQ_SEC = 0.25
RXH_CLIENT_NAMES = ("android", "browser", "other")
RXH_CLIENT_KEYS = ("client", "under", "reset", "silence_ms", "under_local", "stall_ms", "reconn", "why", "ttfb_ms", "gap_ms",
                   "net_chg", "net", "metered", "vpn", "psave", "idle", "rssi_min", "link_mbps", "mhz", "probe_ms",
                   "net_log")
WIFI_LINK_PATH = os.environ.get("NODETALKER_WIFI_LINK", "/run/asl_dvs/wifi_link.json")
WIFI_STALE_SEC = 30.0
WIFI_LINK_KEYS = ("v", "at", "linked", "bssid_id", "signal_dbm", "tx_bitrate", "tx_packets", "tx_retries", "tx_failed",
                  "beacon_loss", "connected_secs", "blips", "drops", "chip_stalls", "band", "channel")
RXH_WIFI_WEAK_DBM = 80
RXH_WIFI_RETRY_PCT = 30
RXH_WIFI_RETRY_ABS_PCT = 75
RXH_WIFI_RETRY_RISE_PCT = 20
RXH_WIFI_BASE_PKTS = 2000
RXH_WIFI_FAIL_ABS_PCT = 5.0
RXH_WIFI_FAIL_MIN_PCT = 1.0
RXH_WIFI_FAIL_X = 3
RXH_LOOPBACK = ("127.", "::1", "localhost")
RXH_RTT_PLACEHOLDER = 1000
RXH_WIFI_MIN_PKTS = 200
_RXH_SUM = ("pkts", "gaps", "over", "trim", "pump_late", "lst_overrun", "slow_writes", "net_lost", "net_drop",
            "net_ooo", "throttled", "cl_under", "cl_reset", "cl_silence_ms", "cl_under_local", "out_stalls",
            "wifi_samples", "wifi_down", "wifi_retries", "wifi_failed", "wifi_beacon", "wifi_blips", "wifi_drops",
            "wifi_stalls", "wifi_rejoins", "wifi_roams", "wifi_tx_pkts")
_RXH_MAX = ("gap_ms_max", "jit_ms_max", "pump_ms_max", "write_ms_max", "net_jit_max", "net_rtt_max", "cpu_max",
            "net_peers", "cl_stall_ms_max", "out_ms_max", "wifi_weak")
_RXH_MIN = ("wifi_rate_min",)
_RXH_FIELDS = _RXH_SUM + _RXH_MAX + _RXH_MIN
_WIFI_COUNTERS = (("tx_packets", "wifi_tx_pkts"), ("tx_retries", "wifi_retries"), ("tx_failed", "wifi_failed"),
                  ("beacon_loss", "wifi_beacon"), ("blips", "wifi_blips"), ("drops", "wifi_drops"),
                  ("chip_stalls", "wifi_stalls"))


def read_wifi_link(now=None):
    now = time.time() if now is None else now
    try:
        with open(WIFI_LINK_PATH, encoding="utf-8") as fh:
            d = json.loads(fh.read(65536))
    except FileNotFoundError:
        return None, "absent"
    except (OSError, ValueError):
        return None, "unreadable"
    if not isinstance(d, dict):
        return None, "unreadable"
    if d.get("v") != 1:
        return None, "unsupported"
    at = d.get("at")
    if not isinstance(at, (int, float)) or now - at > WIFI_STALE_SEC:
        return None, "stale"
    return d, ""
_RXH_LINK_SUM = ("lost", "drop", "ooo")
_RXH_LINK_MAX = ("jit", "rtt")
_RXH_CLIENT_SUM = ("under", "reset", "silence_ms", "under_local", "out_stalls", "reconn", "net_chg")
_RXH_CLIENT_MAX = ("stall_ms", "out_ms", "ttfb_ms", "gap_ms", "rssi_weak", "wifi", "cell", "psave", "idle", "metered", "vpn", "mhz", "probe_ms")
_RXH_CLIENT_MIN = ("link_mbps",)
_RXH_CLIENT_WHY = ("timeout", "connect", "tls", "reset", "closed", "http", "other")
RXH_NET_LOG_MAX = 8
_NET_LOG_ENTRY_RE = re.compile(r"[a-z]{2,6}>[a-z]{2,6} \d{2}:\d{2}:\d{2}")


def _net_log_join(*parts):
    items = []
    for p in parts:
        items += [x for x in str(p or "").split(";") if x]
    return ";".join(items[-RXH_NET_LOG_MAX:])


def _net_log_clean(raw):
    if not isinstance(raw, str):
        return ""
    return _net_log_join(";".join(x.strip() for x in raw.split(";") if _NET_LOG_ENTRY_RE.fullmatch(x.strip())))


def _rxh_loopback(chan):
    c = chan.split("/", 1)[-1]
    return c.startswith(RXH_LOOPBACK)


def link_key(chan):
    return re.sub(r"-\d*$", "", chan)


def rxh_client_name(name, ua):
    n = str(name or "").strip().lower()
    if n in RXH_CLIENT_NAMES:
        return n
    u = str(ua or "").lower()
    if "dalvik" in u or "okhttp" in u:
        return "android"
    if "mozilla" in u:
        return "browser"
    return "other"


def sock_unsent(sock):
    try:
        import fcntl
        import termios
        raw = fcntl.ioctl(sock.fileno(), termios.TIOCOUTQ, b"\0\0\0\0")
        return struct.unpack("i", raw)[0]
    except (ImportError, OSError, ValueError, AttributeError, struct.error):
        return None


def rxh_outq_ms(unsent, pcm):
    return int(unsent * 1000 / (16000 if pcm else 8000))


def rxh_outq_note(rxh, client, ms, stalled):
    if stalled:
        now = ms >= RXH_OUTQ_STALL_MS / 2
        rxh.note_outq(client, ms, False)
    else:
        now = ms >= RXH_OUTQ_STALL_MS
        rxh.note_outq(client, ms, now)
    return now


def rxh_outq_sample(rxh, listeners):
    for lst in listeners:
        if lst.sock is None:
            continue
        unsent = sock_unsent(lst.sock)
        if unsent is None:
            continue
        ms = rxh_outq_ms(unsent, lst.pcm)
        if ms >= RXH_OUTQ_NOTE_MS or lst.stalled:
            lst.stalled = rxh_outq_note(rxh, lst.client, ms, lst.stalled)


def _copy_row(r):
    out = dict(r)
    out["links"] = {k: dict(v) for k, v in (r.get("links") or {}).items()}
    out["clients"] = {k: dict(v) for k, v in (r.get("clients") or {}).items()}
    return out


def parse_netstats(text):
    rows = []
    for ln in (text or "").splitlines():
        parts = ln.split()
        if len(parts) < 16 or "/" not in parts[0]:
            continue
        nums = []
        for tok in parts[1:]:
            tok = tok.rstrip("%")
            try:
                nums.append(int(tok))
            except ValueError:
                nums.append(None)
        if len(nums) < 15 or any(v is None for v in nums[1:8]):
            continue
        rows.append({"chan": parts[0], "rtt": nums[0], "jit": nums[1], "lost": nums[3], "pct": nums[4],
                     "drop": nums[5], "ooo": nums[6]})
    return rows


class RxHealth:
    def __init__(self):
        self.lock = threading.Lock()
        self.buckets = deque(maxlen=RXH_KEEP_MIN)
        self.cur = None
        self.last_pkt = 0.0
        self.last_tick = 0.0
        self.net_ok = None
        self.net_why = ""
        self.net_seen = {}
        self.net_at = 0.0
        self.wifi_prev = None
        self.wifi_ok = None
        self.wifi_why = ""

    def _new(self, minute):
        row = {k: 0 for k in _RXH_FIELDS}
        row["t"] = minute
        row["wifi_band"] = ""
        row["wifi_chan"] = 0
        row["links"] = {}
        row["clients"] = {}
        return row

    def _client(self, b, name):
        c = b["clients"].get(name)
        if c is None:
            c = {k: 0 for k in _RXH_CLIENT_SUM + _RXH_CLIENT_MAX + _RXH_CLIENT_MIN}
            c["why"] = ""
            b["clients"][name] = c
        return c

    def _bucket(self):
        minute = int(time.time() // 60) * 60
        if self.cur is None:
            self.cur = self._new(minute)
        elif self.cur["t"] != minute:
            self._roll()
            self.cur = self._new(minute)
        return self.cur

    def _roll(self):
        row = self.cur
        if row is None or not (row["pkts"] or row["net_lost"] or row["cl_under"] or row["cl_reset"]):
            return
        self.buckets.append(row)
        out = dict(row)
        out["v"] = VERSION
        try:
            out["jitter_ms"] = tune_value("jitter_ms")
            out["tx_buffer_ms"] = tune_value("tx_buffer_ms")
        except Exception:
            pass
        threading.Thread(target=_rxh_write, args=(out,), name="rxh-write", daemon=True).start()

    def note_packet(self, now, first=False):
        with self.lock:
            b = self._bucket()
            b["pkts"] += 1
            gap = now - self.last_pkt if self.last_pkt and not first else 0.0
            self.last_pkt = now
            if 0 < gap < RXH_BURST_SEC:
                dev = int(abs(gap - FRAME_SEC) * 1000)
                b["jit_ms_max"] = max(b["jit_ms_max"], dev)
                if gap >= RXH_GAP_SEC:
                    b["gaps"] += 1
                    b["gap_ms_max"] = max(b["gap_ms_max"], int(gap * 1000))

    def note_drops(self, over, trim):
        if not (over or trim):
            return
        with self.lock:
            b = self._bucket()
            b["over"] += over
            b["trim"] += trim

    def note_tick(self, now):
        with self.lock:
            last, self.last_tick = self.last_tick, now
            if last and now - last > FRAME_SEC + RXH_PUMP_LATE_SEC:
                b = self._bucket()
                b["pump_late"] += 1
                b["pump_ms_max"] = max(b["pump_ms_max"], int((now - last - FRAME_SEC) * 1000))

    def note_listener_overrun(self, n):
        with self.lock:
            self._bucket()["lst_overrun"] += n

    def note_write(self, sec):
        with self.lock:
            b = self._bucket()
            b["write_ms_max"] = max(b["write_ms_max"], int(sec * 1000))
            if sec >= RXH_WRITE_SLOW_SEC:
                b["slow_writes"] += 1

    def note_pi(self, cpu, throttled):
        with self.lock:
            b = self._bucket()
            if cpu is not None:
                b["cpu_max"] = max(b["cpu_max"], int(cpu))
            if throttled:
                b["throttled"] += 1

    def note_client(self, under, reset, silence_ms, client="other", under_local=0, stall_ms=0):
        with self.lock:
            b = self._bucket()
            b["cl_under"] += under
            b["cl_reset"] += reset
            b["cl_silence_ms"] += silence_ms
            b["cl_under_local"] += under_local
            b["cl_stall_ms_max"] = max(b["cl_stall_ms_max"], stall_ms)
            c = self._client(b, client)
            c["under"] += under
            c["reset"] += reset
            c["silence_ms"] += silence_ms
            c["under_local"] += under_local
            c["stall_ms"] = max(c["stall_ms"], stall_ms)

    def note_phone(self, client, p):
        with self.lock:
            c = self._client(self._bucket(), client)
            for k in ("reconn", "net_chg"):
                c[k] += p[k]
            for k in ("ttfb_ms", "gap_ms", "rssi_weak", "wifi", "cell", "psave", "idle", "metered", "vpn", "mhz", "probe_ms"):
                c[k] = max(c[k], p[k])
            if p["link_mbps"] and (c["link_mbps"] == 0 or p["link_mbps"] < c["link_mbps"]):
                c["link_mbps"] = p["link_mbps"]
            if p["why"]:
                c["why"] = p["why"]
            if p["net_log"]:
                c["net_log"] = _net_log_join(c.get("net_log"), p["net_log"])

    def note_outq(self, client, ms, new_stall):
        with self.lock:
            b = self._bucket()
            c = self._client(b, client)
            b["out_ms_max"] = max(b["out_ms_max"], ms)
            c["out_ms"] = max(c["out_ms"], ms)
            if new_stall:
                b["out_stalls"] += 1
                c["out_stalls"] += 1

    def note_net(self, rows):
        with self.lock:
            b = self._bucket()
            self.net_ok = True
            self.net_why = ""
            seen = {}
            links = b["links"]
            rows = [r for r in rows if not _rxh_loopback(r["chan"])]
            for r in rows:
                prev = self.net_seen.get(r["chan"])
                seen[r["chan"]] = (r["lost"], r["drop"], r["ooo"])
                lk = links.setdefault(link_key(r["chan"]), {"lost": 0, "drop": 0, "ooo": 0, "jit": 0, "rtt": 0})
                if prev is not None:
                    dl, dd, do = (max(0, r["lost"] - prev[0]), max(0, r["drop"] - prev[1]), max(0, r["ooo"] - prev[2]))
                    b["net_lost"] += dl
                    b["net_drop"] += dd
                    b["net_ooo"] += do
                    lk["lost"] += dl
                    lk["drop"] += dd
                    lk["ooo"] += do
                b["net_jit_max"] = max(b["net_jit_max"], r["jit"])
                lk["jit"] = max(lk["jit"], r["jit"])
                if r["rtt"] is not None and 0 <= r["rtt"] != RXH_RTT_PLACEHOLDER:
                    b["net_rtt_max"] = max(b["net_rtt_max"], r["rtt"])
                    lk["rtt"] = max(lk["rtt"], r["rtt"])
            if len(links) > RXH_LINKS_MAX:
                keep = sorted(links, key=lambda k: (links[k]["lost"] + links[k]["drop"], links[k]["jit"]), reverse=True)
                for k in keep[RXH_LINKS_MAX:]:
                    del links[k]
            b["net_peers"] = max(b["net_peers"], len(rows))
            self.net_seen = seen

    def note_wifi(self, d, why):
        with self.lock:
            if d is None:
                self.wifi_ok = False
                self.wifi_why = why
                self.wifi_prev = None
                return
            self.wifi_ok = True
            self.wifi_why = ""
            b = self._bucket()
            b["wifi_samples"] += 1
            if not d.get("linked"):
                b["wifi_down"] += 1
                self.wifi_prev = None
                return
            sig = d.get("signal_dbm")
            if isinstance(sig, (int, float)):
                b["wifi_weak"] = max(b["wifi_weak"], max(0, int(round(-sig))))
            rate = d.get("tx_bitrate")
            if isinstance(rate, (int, float)) and int(round(rate)) > 0:
                r = int(round(rate))
                if b["wifi_rate_min"] == 0 or r < b["wifi_rate_min"]:
                    b["wifi_rate_min"] = r
            band, chan = d.get("band"), d.get("channel")
            if isinstance(band, str) and band:
                b["wifi_band"] = band[:12]
            if isinstance(chan, int) and not isinstance(chan, bool) and chan > 0:
                b["wifi_chan"] = chan
            prev = self.wifi_prev
            if prev is not None:
                for key, field in _WIFI_COUNTERS:
                    cur, old = d.get(key), prev.get(key)
                    if isinstance(cur, int) and isinstance(old, int) and cur > old:
                        b[field] += cur - old
                roamed = bool(prev.get("bssid_id") and d.get("bssid_id") and prev["bssid_id"] != d["bssid_id"])
                if roamed:
                    b["wifi_roams"] += 1
                else:
                    cs, ps = d.get("connected_secs"), prev.get("connected_secs")
                    if isinstance(cs, (int, float)) and isinstance(ps, (int, float)) and cs < ps - 2:
                        b["wifi_rejoins"] += 1
            self.wifi_prev = d

    def wifi_state(self):
        with self.lock:
            old = list(self.buckets)[:-(RXH_WINDOW_MIN - 1)] if RXH_WINDOW_MIN > 1 else list(self.buckets)
            pk = sum(r.get("wifi_tx_pkts", 0) for r in old)
            rt = sum(r.get("wifi_retries", 0) for r in old)
            fl = sum(r.get("wifi_failed", 0) for r in old)
            out = {"ok": self.wifi_ok, "why": self.wifi_why, "base_pkts": pk}
            if pk >= RXH_WIFI_BASE_PKTS:
                out["base_retry_pct"] = 100.0 * rt / pk
                out["base_failed_pct"] = 100.0 * fl / pk
            return out

    def net_down(self, why):
        with self.lock:
            self.net_ok = False
            self.net_why = why

    def window(self, minutes=RXH_WINDOW_MIN):
        with self.lock:
            self._bucket()
            rows = list(self.buckets)[-(minutes - 1):] if minutes > 1 else []
            rows.append(self.cur)
            return [_copy_row(r) for r in rows]

    def history(self, minutes=60):
        with self.lock:
            self._bucket()
            return [_copy_row(r) for r in list(self.buckets)[-minutes:]] + [_copy_row(self.cur)]

    def net_state(self):
        with self.lock:
            return {"ok": self.net_ok, "why": self.net_why}


def _rxh_write(row):
    suitelog_put("rxh", row)


def rxh_sum(rows):
    agg = {k: 0 for k in _RXH_FIELDS}
    agg["links"] = {}
    agg["clients"] = {}
    agg["wifi_band"] = ""
    agg["wifi_chan"] = 0
    for r in rows:
        if r.get("wifi_band"):
            agg["wifi_band"] = r["wifi_band"]
            agg["wifi_chan"] = r.get("wifi_chan", 0)
        for k in _RXH_SUM:
            agg[k] += r.get(k, 0)
        for k in _RXH_MAX:
            agg[k] = max(agg[k], r.get(k, 0))
        for k in _RXH_MIN:
            v = r.get(k, 0)
            if v and (agg[k] == 0 or v < agg[k]):
                agg[k] = v
        for name, lk in (r.get("links") or {}).items():
            a = agg["links"].setdefault(name, {k: 0 for k in _RXH_LINK_SUM + _RXH_LINK_MAX})
            for k in _RXH_LINK_SUM:
                a[k] += lk.get(k, 0)
            for k in _RXH_LINK_MAX:
                a[k] = max(a[k], lk.get(k, 0))
        for name, c in (r.get("clients") or {}).items():
            a = agg["clients"].setdefault(name, {k: 0 for k in _RXH_CLIENT_SUM + _RXH_CLIENT_MAX + _RXH_CLIENT_MIN})
            a.setdefault("why", "")
            a.setdefault("net_log", "")
            for k in _RXH_CLIENT_SUM:
                a[k] += c.get(k, 0)
            for k in _RXH_CLIENT_MAX:
                a[k] = max(a[k], c.get(k, 0))
            a["net_log"] = _net_log_join(a["net_log"], c.get("net_log"))
            for k in _RXH_CLIENT_MIN:
                v = c.get(k, 0)
                if v and (a[k] == 0 or v < a[k]):
                    a[k] = v
            if c.get("why"):
                a["why"] = c["why"]
    return agg


def _rxh_worst_link(links, total):
    if not links:
        return ""
    worst = max(links, key=lambda k: (links[k]["lost"] + links[k]["drop"], links[k]["jit"], links[k]["rtt"]))
    w = links[worst]
    hit = sum(1 for lk in links.values() if lk["lost"] or lk["drop"])
    return (f"; worst {worst} (lost {w['lost']}, dropped {w['drop']}, jitter up to {w['jit']} ms, "
            f"round trip up to {w['rtt']} ms); {hit} of {max(total, len(links))} links affected")


def _rxh_phone_text(c):
    bits = []
    if c.get("cell"):
        bits.append("on mobile data" + (" (also on Wi-Fi)" if c.get("wifi") else ""))
    if c.get("wifi") and c.get("rssi_weak"):
        t = f"Wi-Fi worst -{c['rssi_weak']} dBm"
        if c.get("mhz"):
            t += f" at {c['mhz']} MHz"
        if c.get("link_mbps"):
            t += f", slowest link {c['link_mbps']} Mb/s"
        bits.append(t)
    if c.get("net_chg"):
        bits.append(f"network changed {c['net_chg']}x")
    if c.get("net_log"):
        last = [re.sub(r"^([a-z]+)>([a-z]+) ", r"\1 to \2 at ", x) for x in c["net_log"].split(";")][-3:]
        bits.append("network: " + ", ".join(last))
    if c.get("reconn"):
        bits.append(f"reconnected {c['reconn']}x" + (f" (last: {c['why']})" if c.get("why") else ""))
    if c.get("gap_ms", 0) >= 1000:
        bits.append(f"audio stopped arriving for up to {c['gap_ms']} ms")
    if c.get("probe_ms", 0) >= 1000:
        bits.append(f"last report to the node took {c['probe_ms']} ms")
    for k, label in (("psave", "battery saver on"), ("idle", "phone idle mode"), ("vpn", "VPN on")):
        if c.get(k):
            bits.append(label)
    return ", ".join(bits)


def _rxh_client_text(clients):
    bits = []
    for name in sorted(clients):
        c = clients[name]
        if not (c["under"] or c["reset"]):
            continue
        t = f"{name}: {c['under']} underruns"
        if c["under_local"]:
            t += f" ({c['under_local']} with audio waiting, the phone itself)"
        t += f", {c['silence_ms']} ms of silence, {c['reset']} queue resets"
        if c["stall_ms"]:
            t += f", playback interrupted for up to {c['stall_ms']} ms"
        ph = _rxh_phone_text(c)
        if ph:
            t += " [" + ph + "]"
        bits.append(t)
    return "; ".join(bits)


_WIFI_WHY = {
    "absent": "wifimon 5.48 or newer is not running, or the Pi is not on Wi-Fi",
    "stale": "wifimon stopped updating its Wi-Fi file",
    "unreadable": "the Wi-Fi file from wifimon could not be read",
    "unsupported": "the Wi-Fi file is from a newer wifimon than this Node Talker understands",
}


def _rxh_wifi_row(agg, wifi):
    if agg["wifi_samples"] == 0:
        why = (wifi or {}).get("why") or ""
        if why:
            return "info", "No Wi-Fi data: " + _WIFI_WHY.get(why, why), False
        return "info", "No Wi-Fi data yet", False
    if agg["wifi_down"] >= agg["wifi_samples"]:
        return "info", "Wi-Fi is not connected in this window (the Pi may be on Ethernet)", False
    bits = []
    if agg["wifi_band"]:
        bits.append(agg["wifi_band"] + (f" ch {agg['wifi_chan']}" if agg["wifi_chan"] else ""))
    if agg["wifi_weak"]:
        bits.append(f"signal worst -{agg['wifi_weak']} dBm")
    if agg["wifi_rate_min"]:
        bits.append(f"slowest send {agg['wifi_rate_min']} Mb/s")
    pct = 0
    if agg["wifi_tx_pkts"] >= RXH_WIFI_MIN_PKTS:
        pct = int(round(100.0 * agg["wifi_retries"] / agg["wifi_tx_pkts"]))
        base = (wifi or {}).get("base_retry_pct")
        bits.append(f"retries {pct} % of {agg['wifi_tx_pkts']} packets" +
                    (f" (usual {int(round(base))} %)" if base is not None else ""))
    else:
        bits.append(f"retries {agg['wifi_retries']}")
    fail_pct = 100.0 * agg["wifi_failed"] / agg["wifi_tx_pkts"] if agg["wifi_tx_pkts"] else 0.0
    if agg["wifi_failed"]:
        bits.append(f"failed sends {agg['wifi_failed']}")
    events = [("wifi_beacon", "beacon loss"), ("wifi_blips", "link blips"),
              ("wifi_drops", "drops"), ("wifi_stalls", "chip stalls"), ("wifi_rejoins", "rejoins"),
              ("wifi_roams", "roams"), ("wifi_down", "samples with no link")]
    for key, label in events:
        if agg[key]:
            bits.append(f"{label} {agg[key]}")
    base = (wifi or {}).get("base_retry_pct")
    base_fail = (wifi or {}).get("base_failed_pct")
    retry_bad = bool(agg["wifi_tx_pkts"] >= RXH_WIFI_MIN_PKTS and (
        pct >= RXH_WIFI_RETRY_ABS_PCT
        or (base is not None and pct >= RXH_WIFI_RETRY_PCT and pct >= base + RXH_WIFI_RETRY_RISE_PCT)))
    fail_bad = bool(agg["wifi_failed"] and agg["wifi_tx_pkts"] >= RXH_WIFI_MIN_PKTS and (
        fail_pct >= RXH_WIFI_FAIL_ABS_PCT
        if base_fail is None else fail_pct >= max(RXH_WIFI_FAIL_MIN_PCT, RXH_WIFI_FAIL_X * base_fail)))
    bad = bool(any(agg[k] for k, _ in events) or agg["wifi_weak"] >= RXH_WIFI_WEAK_DBM or retry_bad or fail_bad)
    return ("bad" if bad else "ok"), ", ".join(bits), bad


def rxh_verdict(agg, net, wifi=None):
    rows = []

    def add(layer, level, text):
        rows.append({"layer": layer, "level": level, "text": text})

    if net.get("ok") is False:
        add("Outside the LAN (IAX links)", "warn", "Could not read link statistics: " + (net.get("why") or "unknown"))
        net_bad = False
    elif agg["net_peers"] == 0:
        add("Outside the LAN (IAX links)", "info", "No IAX link to measure in this window")
        net_bad = False
    else:
        bits = [f"{agg['net_peers']} link(s)", f"loss {agg['net_lost']} frames", f"dropped {agg['net_drop']}",
                f"out of order {agg['net_ooo']}", f"jitter up to {agg['net_jit_max']} ms",
                f"round trip up to {agg['net_rtt_max']} ms"]
        net_bad = bool(agg["net_lost"] or agg["net_drop"] or agg["net_jit_max"] >= RXH_JITTER_FLAG_MS)
        text = ", ".join(bits)
        if net_bad:
            text += _rxh_worst_link(agg["links"], agg["net_peers"])
        add("Outside the LAN (IAX links)", "bad" if net_bad else "ok", text)
    gap_bad = agg["gaps"] > 0
    add("Audio arriving at the Pi", "bad" if gap_bad else "ok",
        f"{agg['gaps']} gaps over {int(RXH_GAP_SEC * 1000)} ms (longest {agg['gap_ms_max']} ms), "
        f"arrival jitter up to {agg['jit_ms_max']} ms" if agg["pkts"] else "no audio in this window")
    pi_bits = []
    if agg["over"]:
        pi_bits.append(f"input queue overflowed {agg['over']} times")
    if agg["pump_late"]:
        pi_bits.append(f"audio pump ran late {agg['pump_late']} times (worst {agg['pump_ms_max']} ms)")
    if agg["throttled"]:
        pi_bits.append("Pi under-voltage or throttled")
    if agg["cpu_max"] >= RXH_CPU_FLAG:
        pi_bits.append(f"CPU at {agg['cpu_max']} %")
    pi_bad = bool(pi_bits)
    add("This Pi", "bad" if pi_bad else "ok",
        "; ".join(pi_bits) if pi_bad else f"queue clean, pump on time, power fine, RX load up to {agg['cpu_max']} %")
    wifi_level, wifi_text, wifi_bad = _rxh_wifi_row(agg, wifi)
    add("This Pi's Wi-Fi", wifi_level, wifi_text)
    lst_bits = []
    if agg["out_stalls"]:
        lst_bits.append(f"{agg['out_stalls']} times audio waited unsent to a listener, up to {agg['out_ms_max']} ms")
    if agg["slow_writes"]:
        lst_bits.append(f"{agg['slow_writes']} slow sends to a listener (worst {agg['write_ms_max']} ms)")
    if agg["lst_overrun"]:
        lst_bits.append(f"{agg['lst_overrun']} listener queue overruns")
    lst_bad = bool(lst_bits)
    if lst_bad:
        lst_text = "; ".join(lst_bits)
    elif agg["out_ms_max"]:
        lst_text = f"sends keep up (audio waited unsent at most {agg['out_ms_max']} ms)"
    else:
        lst_text = "sends keep up"
    add("Pi to listener", "bad" if lst_bad else "ok", lst_text)
    cl_bad = bool(agg["cl_under"] or agg["cl_reset"])
    add("Phone / browser", "bad" if cl_bad else "ok",
        (_rxh_client_text(agg["clients"]) or f"{agg['cl_under']} underruns ({agg['cl_silence_ms']} ms of silence), "
         f"{agg['cl_reset']} queue resets") if cl_bad else "no underruns reported")
    if not agg["pkts"]:
        state, text = "idle", "No received audio in the last few minutes."
    elif pi_bad:
        state, text = "pi", "This Pi is part of the problem: see the Pi row."
    elif wifi_bad and (net_bad or gap_bad or agg["out_stalls"] or agg["slow_writes"] or agg["lst_overrun"]
                       or agg["cl_under"] or agg["cl_reset"]):
        state = "wifi"
        text = ("Not the Pi's software. The Pi's own Wi-Fi link to the router was unhealthy while audio was lost or late, "
                "which is the likely cause: see the Wi-Fi row.")
    elif net_bad or gap_bad:
        state, text = "network", "Not the Pi. Audio is already late or missing before it reaches the Pi: the network outside the LAN."
        if lst_bad or cl_bad:
            text += " The phone also had underruns or stalls in this window."
    elif lst_bad or cl_bad:
        local = agg["cl_under_local"]
        starved = bool(agg["out_stalls"] or agg["slow_writes"] or agg["lst_overrun"] or agg["cl_stall_ms_max"]
                       or agg["cl_reset"] or agg["cl_under"] > local)
        state = "listener"
        if local and not starved:
            text = "Not the Pi and not the link into it. The phone itself: playback underruns while audio was waiting."
        elif local:
            text = ("Not the Pi and not the link into it. The phone: audio sometimes did not arrive, and its playback "
                    "also underran with audio waiting.")
        else:
            text = "Not the Pi and not the link into it. The loss is between the Pi and the listener: the phone's connection."
    else:
        state, text = "clean", "Clean: no loss, gaps or drops anywhere in the last few minutes."
    return {"state": state, "text": text, "rows": rows}


def rxh_status():
    agg = rxh_sum(RXH.window())
    out = rxh_verdict(agg, RXH.net_state(), RXH.wifi_state())
    out["minutes"] = RXH_WINDOW_MIN
    return out


def rxh_outq_loop():
    while True:
        try:
            with HUB.lock:
                lsts = list(HUB.listeners)
            if lsts:
                rxh_outq_sample(RXH, lsts)
        except Exception:
            pass
        time.sleep(RXH_OUTQ_SEC)


def rxh_netstats_loop():
    while True:
        try:
            live = HUB.audio_active()
            ok, out = ast_cli("iax2 show netstats", timeout=4)
            if ok:
                RXH.note_net(parse_netstats(out))
            else:
                RXH.net_down(out.strip()[:120])
            with _pi_lock:
                throttled = bool(_pi_state["now"])
            RXH.note_pi(RXC.load_pct, throttled)
        except Exception as exc:
            RXH.net_down(str(exc)[:120])
        try:
            link, why = read_wifi_link()
            RXH.note_wifi(link, why)
        except Exception:
            pass
        time.sleep(RXH_NET_ACTIVE_SEC if live else RXH_NET_IDLE_SEC)


def rxh_client(body):
    def num(key):
        try:
            return max(0, min(RXH_CLIENT_MAX, int(body.get(key) or 0)))
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be a whole number")

    name = rxh_client_name(body.get("client"), "")
    RXH.note_client(num("under"), num("reset"), num("silence_ms"), name, num("under_local"), num("stall_ms"))
    net = body.get("net")
    why = body.get("why")
    rssi = body.get("rssi_min")
    rssi = int(rssi) if isinstance(rssi, (int, float)) and not isinstance(rssi, bool) else 0
    RXH.note_phone(name, {
        "reconn": num("reconn"), "net_chg": num("net_chg"), "ttfb_ms": num("ttfb_ms"), "gap_ms": num("gap_ms"),
        "rssi_weak": max(0, min(127, -rssi)) if rssi < 0 else 0,
        "wifi": 1 if net == "wifi" else 0, "cell": 1 if net == "cell" else 0,
        "psave": 1 if num("psave") else 0, "idle": 1 if num("idle") else 0,
        "metered": 1 if num("metered") else 0, "vpn": 1 if num("vpn") else 0,
        "mhz": num("mhz"), "link_mbps": num("link_mbps"), "probe_ms": num("probe_ms"),
        "net_log": _net_log_clean(body.get("net_log")),
        "why": why if why in _RXH_CLIENT_WHY else ""})
    return {"ok": True}


def _listenlog_write(row):
    suitelog_put("listen", row)


def listen_detail(raw):
    out = {}
    if not isinstance(raw, dict):
        return out
    for k in LISTEN_DETAIL_NUM:
        v = raw.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out[k] = max(-1, min(RXH_CLIENT_MAX, int(v)))
    for k in LISTEN_DETAIL_STR:
        v = raw.get(k)
        if isinstance(v, str) and v:
            out[k] = _LISTEN_STR_RE.sub("", v)[:LISTEN_STR_MAX]
    return out


def listen_note(client, src, action, why, detail, phone_t=None):
    row = {"at": int(time.time()), "client": client, "src": src, "action": action, "why": why}
    if isinstance(phone_t, (int, float)) and not isinstance(phone_t, bool) and abs(phone_t / 1000.0 - time.time()) < 86400:
        row["t"] = int(phone_t / 1000)
    if detail:
        row["detail"] = detail
    _listenlog_write(row)
    bits = ", ".join(f"{k} {v}" for k, v in detail.items())
    log_event(f"Listen {action}: {client}, {src}, {why.replace('_', ' ')}" + (f" ({bits})" if bits else ""),
              "ok" if src != "system" or action in ("page", "talk_up") else "warn")


def listen_event(body):
    events = body.get("events")
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    client = rxh_client_name(body.get("client"), "")
    n = 0
    for ev in events[:LISTEN_EVENTS_MAX]:
        if not isinstance(ev, dict):
            continue
        action, src = ev.get("action"), ev.get("src")
        if action not in LISTEN_ACTIONS or src not in ("user", "system"):
            continue
        if action == "page" and src != "system":
            continue
        why = ev.get("why") if ev.get("why") in LISTEN_WHY else "other"
        listen_note(client, src, action, why, listen_detail(ev.get("detail")), ev.get("t"))
        n += 1
    return {"ok": True, "n": n}


PTT_LOG_MAX = 300
PTT_LOG_PER_MIN = 30
_ptt_log_times = deque(maxlen=PTT_LOG_PER_MIN)
_ptt_log_lock = threading.Lock()


def ptt_log(body):
    if not isinstance(body, dict):
        raise ValueError("bad request")
    text = re.sub(r"[\x00-\x1f\x7f]", " ", str(body.get("text") or "")).strip()[:PTT_LOG_MAX]
    if not text:
        raise ValueError("text is empty")
    level = body.get("level") if body.get("level") in ("warn", "err") else "info"
    now = time.monotonic()
    with _ptt_log_lock:
        if len(_ptt_log_times) == _ptt_log_times.maxlen and now - _ptt_log_times[0] < 60:
            return {"ok": True, "n": 0}
        _ptt_log_times.append(now)
    log_event(f"Talk button: {text}", level)
    return {"ok": True, "n": 1}


def rxh_report(body=None):
    rows = [r["data"] for r in suitelog_rows(SUITELOG_PATH, ("rxh",)) if isinstance(r.get("data"), dict)]
    if not rows:
        rows = RXH.history(RXH_KEEP_MIN)
    return {"ok": True, "version": VERSION, "rows": rows[-4000:]}


RXH = RxHealth()


class Hub:
    def __init__(self):
        self.lock = threading.Lock()
        self.cond = threading.Condition(self.lock)
        self.inbuf = bytearray()
        self.frames = deque()
        self.listeners = set()
        self.packets = 0
        self.dropped = 0
        self.dropped_over = 0
        self.dropped_trim = 0
        self.last_rx = 0.0
        self.level_db = -120.0
        self.peak_db = -120.0
        self.last_active = 0.0
        self.burst_start = -1e9
        self.burst_last = -1e9
        self.burst_peak = -120.0
        self.burst_own = False
        self.burst_seq = 0
        self.kc_seqs = deque(maxlen=64)
        self.gated = deque(maxlen=64)
        self.last_end = -1e9
        self.delayed = deque()
        self.pump_beat = time.monotonic()
        self.rate_window = deque(maxlen=60)
        self.udp_error = ""

    def feed(self, data):
        now = time.monotonic()
        with self.lock:
            self.packets += 1
            self.last_rx = now
        if LISTEN.main(data, now):
            self.play(data, now)
        if FEEDCHECK.on:
            FEEDCHECK.main(data, now)

    def main_on(self, now):
        return self.last_rx > 0 and now - self.last_rx < 3.0

    def cut_over(self):
        with self.lock:
            self.inbuf = bytearray()

    def play(self, data, now, first=False):
        over = 0
        with self.lock:
            if first:
                self.frames.extend((PCM_SILENCE,) * (LISTEN_PRIME - len(self.frames)))
            self.inbuf += data
            while len(self.inbuf) >= FRAME_BYTES:
                self.frames.append(bytes(self.inbuf[:FRAME_BYTES]))
                del self.inbuf[:FRAME_BYTES]
            while len(self.frames) > IN_QUEUE_MAX:
                self.frames.popleft()
                self.dropped += 1
                self.dropped_over += 1
                over += 1
        RXH.note_packet(now, first)
        RXH.note_drops(over, 0)

    def add_listener(self, ip, pcm=False):
        with self.lock:
            if len(self.listeners) >= _cfg_get("max_listeners"):
                return None
            lst = _Listener(ip, pcm)
            self.listeners.add(lst)
        log_event(f"Listener connected from {ip}" + (" (16-bit)" if pcm else ""))
        return lst

    def remove_listener(self, lst, how=""):
        with self.cond:
            lst.closed = True
            self.listeners.discard(lst)
            self.cond.notify_all()
        log_event(f"Listener from {lst.ip} left after {int(time.time() - lst.since)}s" +
                  (f" ({how.replace('_', ' ')})" if how else ""))

    def audio_active(self):
        now = time.monotonic()
        heard = now - self.last_active < ACTIVE_HOLD_SEC
        if KEYED.ok:
            return heard or KEYED.keyed or now - KEYED.unkey_at < ACTIVE_HOLD_SEC
        return heard

    def _close_burst(self):
        if self.burst_last < 0:
            return
        secs = self.burst_last - self.burst_start
        peak = self.burst_peak
        self.last_end = self.burst_last
        self.burst_last = -1e9
        if self.burst_own:
            return
        if secs >= KERCHUNK_MIN_SEC and not KEYED.ok:
            _kc_add(secs, peak)
        if secs < _kc_state["threshold"]:
            self.kc_seqs.append(self.burst_seq)

    def wait_chunk(self, lst, timeout=5.0):
        with self.cond:
            if not lst.q and not lst.closed:
                self.cond.wait(timeout)
            if not lst.q:
                return b""
            chunk = b"".join(lst.q)
            lst.q.clear()
            return chunk

    def tick(self):
        now = time.monotonic()
        with self.lock:
            frame = self.frames.popleft() if self.frames else None
            trimmed = 0
            if len(self.frames) > IN_QUEUE_TRIM:
                self.frames.popleft()
                self.dropped += 1
                self.dropped_trim += 1
                trimmed = 1
            have_listeners = bool(self.listeners)
        RXH.note_tick(now)
        RXH.note_drops(0, trimmed)
        if frame is not None:
            db = frame_db(frame)
            KEYED.note_frame(db)
            self.level_db = db
            self.peak_db = max(db, self.peak_db - 1.0)
            if db > ACTIVE_DB:
                KEYED.wake(now)
                if now - self.burst_last > ACTIVE_HOLD_SEC:
                    self._close_burst()
                    self.burst_seq += 1
                    quiet_sec = _cfg_get("kerchunk_quiet_sec")
                    if quiet_sec <= 0 or now - self.last_end >= quiet_sec:
                        self.gated.append(self.burst_seq)
                    self.burst_start = now
                    self.burst_peak = -120.0
                    self.burst_own = False
                self.burst_last = now
                self.burst_peak = max(self.burst_peak, db)
                if TALKER.keyed or now - TALKER.last_unkey < TX_BUSY_GRACE_SEC:
                    self.burst_own = True
                if now - self.burst_start >= KERCHUNK_MAX_SEC:
                    self.last_active = now
        else:
            self.level_db = -120.0
            self.peak_db = max(-120.0, self.peak_db - 1.0)
        seq = self.burst_seq if self.burst_last > 0 else None
        if now - self.burst_last > ACTIVE_HOLD_SEC:
            self._close_burst()
        if have_listeners:
            if frame is not None:
                pcm = RXC.process(frame, tune_value("rx_gain_db"), db)
            else:
                RXC.idle_tick()
                pcm = PCM_SILENCE
            self.delayed.append((now, seq, pcm))
        self._release(now)
        self.pump_beat = now

    def _release(self, now):
        delay = _cfg_get("kerchunk_delay_ms") / 1000.0
        with self.cond:
            sent = False
            overruns = 0
            quiet_on = _cfg_get("kerchunk_quiet_sec") > 0
            while self.delayed:
                stamp, seq, _pcm = self.delayed[0]
                hold = delay if not quiet_on or seq in self.gated else 0.0
                if now - stamp < hold:
                    break
                _, seq, pcm = self.delayed.popleft()
                if delay > 0 and seq in self.kc_seqs and (not quiet_on or seq in self.gated):
                    continue
                enc = None
                for lst in self.listeners:
                    if len(lst.q) >= LISTENER_QUEUE_MAX:
                        overruns += 1
                    if lst.pcm:
                        lst.q.append(pcm)
                    else:
                        if enc is None:
                            enc = ULAW_SILENCE if pcm == PCM_SILENCE else ulaw_encode(pcm)
                        lst.q.append(enc)
                sent = True
            if sent:
                self.cond.notify_all()
        if overruns:
            RXH.note_listener_overrun(overruns)

    def pump_loop(self):
        rate = {"t": time.monotonic(), "packets": 0}

        def count_rate():
            t = time.monotonic()
            if t - rate["t"] >= 1.0:
                self.rate_window.append(self.packets - rate["packets"])
                rate.update(t=t, packets=self.packets)

        def step():
            try:
                self.tick()
            finally:
                count_rate()

        paced_loop(step, "Audio pump")

    def snapshot(self):
        now = time.monotonic()
        with self.lock:
            n = len(self.listeners)
            listeners = [{"ip": x.ip, "secs": int(time.time() - x.since)} for x in self.listeners]
        return {
            "receiving": self.main_on(now) or LISTEN.alone(now),
            "last_rx_age": round(now - self.last_rx, 1) if self.last_rx else None,
            "packets": self.packets,
            "packets_per_sec": self.rate_window[-1] if self.rate_window else 0,
            "dropped": self.dropped,
            "dropped_over": self.dropped_over,
            "dropped_trim": self.dropped_trim,
            "level_db": round(self.level_db, 1),
            "peak_db": round(self.peak_db, 1),
            "audio_active": self.audio_active(),
            "listeners": n,
            "listener_list": listeners,
            "max_listeners": _cfg_get("max_listeners"),
            "udp_port": _cfg_get("udp_port"),
            "udp_error": self.udp_error,
            "rx_load_pct": RXC.load_pct,
            "rx_notch_auto_hz": RXC.auto_hz,
            "listen": LISTEN.state(),
        }


LISTEN_PRIME = 3
LISTEN_LATE_SEC = 0.5
LISTEN_MISS_SEC = 2.0
LISTEN_MISS_BLIND_SEC = 15.0
LISTEN_PROOF_SEC = 1.0
LISTEN_FALLS_MAX = 3
LISTEN_FALLS_SEC = 3600.0
LISTEN_BACK = {"link": "node 1921 is not linked", "setup": "node 1921 is not set up",
               "silent": "node 1921 was silent while a station was keyed"}


class ListenPick:
    def __init__(self):
        self.lock = threading.Lock()
        self.using = "main"
        self.hold = "start"
        self.linked = None
        self.unkeyed = True
        self.node_loud = -1e9
        self.main_loud = -1e9
        self.miss = 0.0
        self.proof = 0.0
        self.falls = deque(maxlen=50)

    def _use(self, which, hold, now):
        moved = self.using != which
        self.using, self.hold = which, hold
        self.miss = self.proof = 0.0
        self.unkeyed = True
        if not moved:
            return
        HUB.cut_over()
        if which == "node":
            log_event(f"Listen plays node {TX_NODE} now", "ok")
        elif hold in LISTEN_BACK:
            self.falls.append((now, time.time(), hold))
            log_event(f"Listen went back to the main feed: {LISTEN_BACK[hold]}", "warn")
        else:
            log_event("Listen plays the main feed now", "ok")

    def picked(self, which):
        with self.lock:
            self._use("main", "start", time.monotonic())
            self.falls.clear()
            self.linked = None
        if which != "node":
            return "Listen plays the main feed."
        threading.Thread(target=self._look, name="listen-pick", daemon=True).start()
        return f"Listen moves to node {TX_NODE} at the next pause."

    def _look(self):
        try:
            self.link(tx_state(shared=True))
        except Exception as exc:
            log_event(f"Listen from error: {exc}", "err")

    def link(self, st):
        if st["ready"] and st["linked"] is None:
            return
        now = time.monotonic()
        with self.lock:
            self.linked = bool(st["ready"] and st["linked"])
            hold = "start" if self.linked else "link" if st["ready"] else "setup"
            if self.using == "node":
                if not self.linked and HUB.main_on(now):
                    self._use("main", hold, now)
            elif self.hold != "silent" or not self.linked:
                self.hold = hold

    def _tired(self, now):
        return sum(1 for at, _t, hold in self.falls if hold == "silent" and now - at < LISTEN_FALLS_SEC) >= LISTEN_FALLS_MAX

    def _fit(self, now):
        if not self.linked or self._tired(now):
            return False
        return self.hold != "silent" or self.proof >= LISTEN_PROOF_SEC

    def _missed(self, secs, now):
        if (TALKER.keyed or now - TALKER.last_unkey < TX_BUSY_GRACE_SEC
                or now - self.node_loud < LISTEN_LATE_SEC):
            self.miss = 0.0
            return
        if KEYED.ok and not KEYED.keyed:
            return
        self.miss += secs
        if self.miss >= (LISTEN_MISS_SEC if KEYED.ok else LISTEN_MISS_BLIND_SEC):
            self._use("main", "silent", now)

    def main(self, data, now):
        if _cfg_get("listen_from") != "node":
            return True
        loud = frame_db(data[:len(data) & ~1]) > ACTIVE_DB
        with self.lock:
            if loud:
                self.main_loud = now
                KEYED.wake(now)
            if self.using == "main":
                if self._fit(now) and now - max(self.main_loud, self.node_loud) > ACTIVE_HOLD_SEC:
                    self._use("node", "", now)
            elif loud:
                self._missed(len(data) / 16000.0, now)
            return self.using == "main"

    def node(self, data, now):
        if _cfg_get("listen_from") != "node" or len(data) < USRP_HEADER.size:
            return
        magic, _seq, _mem, keyup, _tg, kind, _mpx, _res = USRP_HEADER.unpack(data[:USRP_HEADER.size])
        if magic != b"USRP" or kind != 0:
            return
        pcm = data[USRP_HEADER.size:]
        with self.lock:
            if not keyup:
                self.unkeyed = True
                return
            if len(pcm) != FRAME_BYTES:
                return
            if frame_db(pcm) > ACTIVE_DB:
                self.node_loud = now
                self.proof += FRAME_SEC
            if self.using == "main" and not HUB.main_on(now):
                self._use("node", "", now)
            if self.using != "node":
                return
            first, self.unkeyed = self.unkeyed, False
        HUB.play(pcm, now, first)

    def alone(self, now):
        return self.using == "node" and (bool(self.linked) or now - self.node_loud < 3.0)

    def _note(self, now):
        if self.using == "node":
            return "" if self.linked is not False else f"Node {TX_NODE} is not linked, and no audio arrives on the main feed."
        if self.hold == "link":
            return f"Node {TX_NODE} is not linked. Listen plays the main feed until it is back."
        if self.hold == "setup":
            return f"Node {TX_NODE} is not set up (see the TX card). Listen plays the main feed."
        if self._tired(now):
            return f"Node {TX_NODE} went silent {LISTEN_FALLS_MAX} times within an hour. Listen stays on the main feed for now."
        if self.hold == "silent":
            return f"Node {TX_NODE} was silent while a station was keyed. Listen plays the main feed until audio comes through it again."
        return f"Listen moves to node {TX_NODE} at the next pause."

    def state(self):
        now = time.monotonic()
        if _cfg_get("listen_from") != "node":
            return {"pick": "main", "using": "main", "note": "", "falls": 0, "last": None}
        with self.lock:
            last = self.falls[-1] if self.falls else None
            return {"pick": "node", "using": self.using, "note": self._note(now), "falls": len(self.falls),
                    "last": {"at": round(last[1]), "why": LISTEN_BACK[last[2]]} if last else None}


HUB = Hub()
LISTEN = ListenPick()


def udp_loop(port):
    while True:
        try:
            sock = udp_socket(port)
        except OSError as exc:
            HUB.udp_error = f"cannot listen on 127.0.0.1:{port}: {exc}"
            log_event(HUB.udp_error + "; retrying in 10s", "err")
            time.sleep(10)
            continue
        HUB.udp_error = ""
        log_event(f"Waiting for node audio on 127.0.0.1:{port}/udp")
        try:
            while True:
                data = sock.recv(8192)
                if data:
                    HUB.feed(data)
        except OSError as exc:
            log_event(f"UDP receive error: {exc}", "err")
        finally:
            sock.close()
        time.sleep(1)


def run_feed(port):
    sock = udp_socket()
    dest = ("127.0.0.1", port)
    fd = sys.stdin.fileno()
    while True:
        try:
            data = os.read(fd, 4096)
        except InterruptedError:
            continue
        except OSError:
            break
        if not data:
            break
        try:
            sock.sendto(data, dest)
        except OSError:
            pass
    return 0


_STANZA_RE = re.compile(r"^\s*\[([^\]]+)\]\s*(?:\(([^)]*)\))?")
_OUTSTREAM_RE = re.compile(r"^\s*outstreamcmd\s*=>?\s*(.*?)\s*$", re.I)


def legacy_bin_ours():
    if os.path.islink(LEGACY_BIN_PATH) or not os.path.lexists(LEGACY_BIN_PATH):
        return True
    try:
        with open(LEGACY_BIN_PATH, "rb") as fh:
            head = fh.read(8192)
    except OSError:
        return False
    return b'APP_NAME = "Node Listen"' in head or b'APP_NAME = "Node Talker"' in head


def hook_line():
    path = LEGACY_BIN_PATH if legacy_bin_ours() else INSTALL_BIN_PATH
    return f"outstreamcmd = {FEED_PYTHON},{path},--feed,{_cfg_get('udp_port')}"


def _squash(text):
    return text.replace(" ", "")


def _is_node_name(name):
    return re.fullmatch(r"\d+", name) is not None


def _find_stanza(stanzas, name):
    return next((s for s in stanzas if s["name"] == name), None)


def _strip_comment(value):
    return value.split(";", 1)[0].strip()


def parse_rpt(text):
    lines = text.split("\n")
    stanzas = []
    cur = None
    for i, line in enumerate(lines):
        if line.lstrip().startswith(";"):
            continue
        m = _STANZA_RE.match(line)
        if m:
            cur = {"name": m.group(1).strip(), "templates": [t.strip() for t in (m.group(2) or "").split(",") if t.strip()],
                   "header": i, "outstream": None, "outstream_line": None}
            stanzas.append(cur)
            continue
        if cur is not None:
            mo = _OUTSTREAM_RE.match(line)
            if mo:
                cur["outstream"] = _strip_comment(mo.group(1))
                cur["outstream_line"] = i
    return lines, stanzas


_rpt_parse_cache = ["", None]


def read_rpt(shared=False):
    with open(RPT_CONF, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    if shared:
        if _rpt_parse_cache[0] != text or _rpt_parse_cache[1] is None:
            _rpt_parse_cache[:] = [text, parse_rpt(text)]
        return _rpt_parse_cache[1]
    return parse_rpt(text)


def _is_ours(value):
    return bool(value) and any(m in _squash(value) for m in FEED_MARKS)


def rpt_state():
    _, stanzas = read_rpt()
    by_name = {s["name"]: s for s in stanzas}
    nodes = []
    port_end = f",{_cfg_get('udp_port')}"
    for s in stanzas:
        if not _is_node_name(s["name"]):
            continue
        inherited = None
        for t in s["templates"]:
            ts = by_name.get(t)
            if ts and ts["outstream"]:
                inherited = {"template": t, "value": ts["outstream"]}
        ours = _is_ours(s["outstream"])
        nodes.append({
            "node": s["name"],
            "outstream": s["outstream"],
            "ours": ours,
            "ours_port_ok": ours and _squash(s["outstream"]).endswith(port_end),
            "inherited": inherited,
        })
    return {"path": RPT_CONF, "nodes": nodes, "hook_line": hook_line()}


def _backup_rpt():
    os.makedirs(BACKUP_DIR, mode=0o700, exist_ok=True)
    dest = os.path.join(BACKUP_DIR, "rpt.conf." + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    shutil.copy2(RPT_CONF, dest)
    olds = sorted(f for f in os.listdir(BACKUP_DIR) if f.startswith("rpt.conf."))
    for f in olds[:-BACKUP_KEEP]:
        _remove_quiet(os.path.join(BACKUP_DIR, f))
    return dest


def _remove_ours(lines, stanzas):
    drop = set()
    for s in stanzas:
        if _is_ours(s["outstream"]):
            i = s["outstream_line"]
            drop.add(i)
            if i > 0 and lines[i - 1].strip() in HOOK_NOTES:
                drop.add(i - 1)
    return [ln for i, ln in enumerate(lines) if i not in drop], bool(drop)


def _write_rpt(lines):
    st = os.stat(RPT_CONF)
    backup = _backup_rpt()
    _atomic_write(RPT_CONF, "\n".join(lines), like=st)
    return backup


def _write_failed(exc):
    return {"ok": False, "error": f"Could not write {RPT_CONF}: {exc}"}


ALLMON3_INI = "/etc/allmon3/allmon3.ini"


def allmon_follow(add, remove, main=""):
    try:
        with open(ALLMON3_INI, encoding="utf-8", errors="replace") as fh:
            old = fh.read()
    except OSError:
        return ""
    new, notes = allmon3_sync(old, add, remove, main or main_node() or "")
    if not notes:
        return ""
    if new != old:
        try:
            atomic_write(ALLMON3_INI, new)
        except OSError as exc:
            return f" allmon3.ini not updated: {exc}."
        log_event("; ".join(notes), "ok")
    return " " + "; ".join(notes) + ". Restart Allmon3 to see it."


def _changed(backup, message):
    return {"ok": True, "changed": True, "backup": backup, "message": f"{message} Backup: {backup}"}


_rpt_lock = threading.Lock()


def hook_enable(node):
    node = _norm_node(node)
    if not node:
        return {"ok": False, "error": "Pick a node."}
    with _rpt_lock:
        lines, stanzas = read_rpt()
        target = _find_stanza(stanzas, node)
        if target is None:
            return {"ok": False, "error": f"Node {node} is not in {RPT_CONF}."}
        if target["outstream"] and not _is_ours(target["outstream"]):
            return {"ok": False, "error": f"Node {node} already has outstreamcmd = {target['outstream']} "
                                           "(a Broadcastify feed?). A node takes one outstreamcmd; remove that line first."}
        want = hook_line()
        if (_is_ours(target["outstream"]) and _squash(target["outstream"]) == _squash(want.split("=", 1)[1])
                and sum(1 for s in stanzas if _is_ours(s["outstream"])) == 1):
            return {"ok": True, "changed": False, "message": f"Node {node} already sends its audio here."}
        lines, _ = _remove_ours(lines, stanzas)
        lines, stanzas = parse_rpt("\n".join(lines))
        at = _find_stanza(stanzas, node)["header"] + 1
        lines[at:at] = [HOOK_NOTE, want]
        try:
            backup = _write_rpt(lines)
        except OSError as exc:
            return _write_failed(exc)
    with _config_lock:
        _config["node"] = node
        cfg = dict(_config)
    try:
        save_config(cfg)
    except OSError:
        pass
    log_event(f"rpt.conf: node {node} now sends its audio to Node Talker (backup {backup})", "ok")
    return _changed(backup, f"Added to node {node}. Restart Asterisk for it to take effect.")


def hook_disable():
    with _rpt_lock:
        lines, stanzas = read_rpt()
        lines, changed = _remove_ours(lines, stanzas)
        if not changed:
            return {"ok": True, "changed": False, "message": "No node sends its audio here."}
        try:
            backup = _write_rpt(lines)
        except OSError as exc:
            return _write_failed(exc)
    log_event(f"rpt.conf: Node Talker line removed (backup {backup})", "ok")
    return _changed(backup, "Removed. Restart Asterisk for it to take effect.")


def restart_asterisk():
    try:
        r = subprocess.run(["systemctl", "restart", "asterisk"], capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": f"systemctl failed: {exc}"}
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or r.stdout).strip() or f"exit {r.returncode}"}
    log_event("Asterisk restarted from Node Talker", "ok")
    return {"ok": True, "message": "Asterisk restarted. Audio should arrive within a few seconds of the node hearing anything."}


SVC_CACHE_SEC = 4.0
SVC_REG_SEC = 10.0
SVC_RESTART_SEC = 90
SVC_OWN_AFTER_RESTART_SEC = 20.0
STFU_BINARY = "/opt/STFU/STFU"
SVC_NC_FILE = os.environ.get("NODETALKER_SERVICES_FILE", "/run/asl_dvs/services.json")
SVC_NC_MAX_BYTES = 65536
SVC_LIGHTS = ("on", "warn", "fail", "off")
SVC_REG_STATES = ("registered", "unregistered", "unknown", "private", "none")
_svc_lock = threading.Lock()
_svc_cache = {"t": -1e9, "v": None}
_svc_busy = {}
_svc_own_until = {"t": 0.0}
_reg_cache = {"t": -1e9, "node": "", "state": "unknown", "detail": "", "since": None}


def svc_table():
    return (("asterisk", "Asterisk", ("asterisk",)),
            ("ab", "Analog Bridge", ("analog_bridge", "Analog_Bridge")),
            ("mmdvm", "MMDVM Bridge", ("mmdvm_bridge",)),
            ("stfu", "STFU", ("stfu",)),
            ("m17", "USRP2M17", ("usrp2m17",)))


def svc_table_nt():
    return svc_table() + (("svxlink", "SvxLink", ("svxlink-usrp",)),)


def svc_svxlink_row():
    unit = "svxlink-usrp.service"
    st = service_states([unit]).get(unit, "unknown")
    installed = st != "missing"
    return {"key": "svxlink", "label": "SvxLink", "unit": unit, "light": "on" if st == "active" else "off",
            "detail": {"active": "Running", "missing": "Not installed"}.get(st, "Stopped"),
            "installed": installed, "restartable": installed}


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


def svc_rows_nt(run, now_mono, stfu_probe=None):
    table = svc_table_nt()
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


def _svc_run(args):
    return _systemctl(*args, timeout=15).stdout


def svc_stfu_by_hand():
    if not os.path.isfile(STFU_BINARY):
        return None
    try:
        r = subprocess.run(["pgrep", "-x", "STFU"], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.returncode == 0


def svc_registration(asterisk_on):
    node = str(main_node() or "").strip()
    now = time.monotonic()
    private = node.isdigit() and 1000 <= int(node) <= 1999
    if not asterisk_on or not node.isdigit() or private:
        state, detail = svc_reg_state(node, asterisk_on, "unknown")
        return {"state": state, "node": node, "detail": detail, "since": None}
    with _svc_lock:
        c = _reg_cache
        if c["node"] == node and now - c["t"] < SVC_REG_SEC:
            return {"state": c["state"], "node": node, "detail": c["detail"], "since": c["since"]}
    ok, out = ast_cli("rpt show registrations", timeout=4)
    nodes = reg_nodes(out) if ok else {}
    parsed = None if not ok else (reg_verdict(nodes, node) if out.strip() else "unknown")
    state, detail = svc_reg_state(node, True, parsed)
    if state == "unregistered":
        others = sorted(n for n, v in nodes.items() if v == "unregistered" and n != node)
        if node not in nodes:
            detail = "Not registered: node " + node + " is not in the registration list"
        elif others:
            detail = "Not registered: node " + ", ".join(others) + " is rejected or not registered"

    with _svc_lock:
        c = _reg_cache
        if c["node"] == node and c["state"] != state and c["t"] > -1e8:
            c["since"] = time.time()
        elif c["node"] != node:
            c["since"] = None
        c.update(t=now, node=node, state=state, detail=detail)
        return {"state": state, "node": node, "detail": detail, "since": c["since"]}


def _svc_text(value, limit=160):
    return value[:limit] if isinstance(value, str) else ""


def svc_from_nc(now_epoch=None):
    import stat
    now = time.time() if now_epoch is None else now_epoch
    try:
        st = os.lstat(SVC_NC_FILE)
        if not stat.S_ISREG(st.st_mode) or st.st_size > SVC_NC_MAX_BYTES:
            return None
        if os.geteuid() == 0 and st.st_uid != 0:
            return None
        with open(SVC_NC_FILE, "rb") as fh:
            doc = json.loads(fh.read(SVC_NC_MAX_BYTES + 1).decode("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or doc.get("version") != 1 or doc.get("source") != "nodecontrol":
        return None
    checked, every = doc.get("checked_at"), doc.get("next_check_secs")
    for num in (checked, every):
        if isinstance(num, bool) or not isinstance(num, (int, float)):
            return None
    age = now - checked
    if age < -10 or age > max(45.0, 3 * every) or every <= 0 or every > 3600:
        return None
    reg, rows = doc.get("reg"), doc.get("services")
    if not isinstance(reg, dict) or reg.get("state") not in SVC_REG_STATES or not isinstance(rows, list):
        return None
    table = svc_table()
    got = {r.get("key"): r for r in rows if isinstance(r, dict)}
    out = []
    for key, label, units in table:
        r = got.get(key)
        if r is None or r.get("light") not in SVC_LIGHTS or r.get("unit") not in [u + ".service" for u in units]:
            return None
        if not isinstance(r.get("installed"), bool) or not isinstance(r.get("restartable"), bool):
            return None
        out.append({"key": key, "label": label, "unit": r["unit"], "light": r["light"], "detail": _svc_text(r.get("detail")),
                    "installed": r["installed"], "restartable": r["restartable"]})
    if "svxlink" not in got:
        out.append(svc_svxlink_row())
    since = reg.get("since")
    since = float(since) if isinstance(since, (int, float)) and not isinstance(since, bool) and 0 < since <= now + 10 else None
    node = reg.get("node")
    return {"ok": True, "source": "nodecontrol", "checked_at": checked, "age_s": round(max(0.0, age), 1),
            "reg": {"state": reg["state"], "node": node if isinstance(node, str) and node.isdigit() else "",
                    "detail": _svc_text(reg.get("detail")), "since": since},
            "services": out}


def svc_status(_body=None):
    now = time.monotonic()
    with _svc_lock:
        if _svc_cache["v"] is not None and now - _svc_cache["t"] < SVC_CACHE_SEC:
            return dict(_svc_cache["v"])
        own_only = now < _svc_own_until["t"]
    v = None if own_only else svc_from_nc()
    if v is not None:
        v["reg"] = svc_registration(any(r["key"] == "asterisk" and r["light"] == "on" for r in v["services"]))
    if v is None:
        rows = svc_rows_nt(_svc_run, now, svc_stfu_by_hand)
        reg = svc_registration(rows[0]["light"] == "on")
        v = {"ok": True, "source": "nodetalker", "checked_at": time.time(), "reg": reg, "services": rows}
    with _svc_lock:
        _svc_cache.update(t=now, v=v)
    return dict(v)


def svc_label(key):
    return next((label for k, label, _u in svc_table_nt() if k == key), "the service")


def svc_restart(body):
    key = str((body or {}).get("key", ""))
    row = next((x for x in svc_table_nt() if x[0] == key), None)
    if row is None:
        return {"ok": False, "error": "Unknown service."}
    if os.geteuid() != 0:
        return {"ok": False, "error": "root required to restart the services"}
    _k, label, units = row
    names = [u + ".service" for u in units]
    states = service_states(names)
    unit = next((n for n in names if states.get(n) != "missing"), None)
    if unit is None:
        return {"ok": False, "error": f"{label} is not installed."}
    with _svc_lock:
        if key in _svc_busy:
            return {"ok": False, "error": f"{label} is already restarting."}
        _svc_busy[key] = time.monotonic()
    try:
        if key == "asterisk":
            result = restart_asterisk()
        else:
            r = _systemctl("restart", unit, timeout=SVC_RESTART_SEC)
            if r.returncode == 0:
                log_event(f"{label} restarted from Node Talker", "ok")
                result = {"ok": True, "message": f"{label} restarted."}
            else:
                why = (r.stderr or r.stdout).strip() or f"exit {r.returncode}"
                log_event(f"{label} did not restart: {why}", "err")
                result = {"ok": False, "error": why}
    finally:
        with _svc_lock:
            _svc_busy.pop(key, None)
            _svc_cache["t"] = -1e9
            _reg_cache["t"] = -1e9
            _svc_own_until["t"] = time.monotonic() + SVC_OWN_AFTER_RESTART_SEC
    if key == "asterisk":
        _lstats_invalidate()
        _links_cache["t"] = -1e9
    return result


def svc_control(body):
    action = str((body or {}).get("action", ""))
    key = str((body or {}).get("key", ""))
    if action not in SVC_ACTIONS:
        return {"ok": False, "error": "Pick start, stop or restart."}
    if action == "restart":
        return svc_restart(body)
    if key != "svxlink":
        return {"ok": False, "error": "Only SvxLink can be started or stopped from here."}
    if os.geteuid() != 0:
        return {"ok": False, "error": "root required to start or stop SvxLink"}
    unit = "svxlink-usrp.service"
    if service_states([unit]).get(unit) == "missing":
        return {"ok": False, "error": "SvxLink is not installed."}
    with _svc_lock:
        if key in _svc_busy:
            return {"ok": False, "error": "SvxLink is busy. Try again in a moment."}
        _svc_busy[key] = time.monotonic()
    try:
        r = _systemctl(action, unit, timeout=SVC_RESTART_SEC)
        if r.returncode == 0:
            log_event(f"SvxLink {action} from Node Talker", "ok")
            result = {"ok": True, "message": f"SvxLink {action} done."}
        else:
            why = (r.stderr or r.stdout).strip() or f"exit {r.returncode}"
            log_event(f"SvxLink {action} failed: {why}", "err")
            result = {"ok": False, "error": why}
    finally:
        with _svc_lock:
            _svc_busy.pop(key, None)
            _svc_cache["t"] = -1e9
    return result


RESET_UNITS = (("md380-emu", "md380-emu"), ("Analog_Bridge", "analog_bridge"), ("MMDVM_Bridge", "mmdvm_bridge"),
               ("USRP2M17", "usrp2m17"), ("Asterisk", "asterisk"))
RESET_DISCONNECT_SEC = 5.0
RESET_UNIT_SEC = 90
_reset_lock = threading.Lock()
_reset = {"running": False, "steps": [], "message": "", "level": "", "started": 0.0, "finished": 0.0}


def _reset_installed():
    states = service_states([u + ".service" for _l, u in RESET_UNITS])
    return [label for label, u in RESET_UNITS if states.get(u + ".service") != "missing"]


def disconnect_all_status(_body=None):
    with _reset_lock:
        d = {k: _reset[k] for k in ("running", "message", "level", "started", "finished")}
        d["steps"] = [dict(x) for x in _reset["steps"]]
    d.update(ok=True, installed=_reset_installed())
    return d


def _reset_step(i, **kw):
    with _reset_lock:
        _reset["steps"][i].update(kw)


def _reset_run():
    _reset_step(0, state="running")
    stopped = []
    if TALKER.state()["keyed"]:
        try:
            TALKER._unkey("reset")
        except OSError:
            pass
        stopped.append("transmission")
    _reset_step(0, state="ok", note=("stopped the " + " and the ".join(stopped)) if stopped else "nothing was running")
    _reset_step(1, state="running")
    box = {}

    def drop():
        try:
            box["r"] = tune_disconnect()
        except Exception as exc:
            box["r"] = {"ok": False, "error": str(exc)}

    t = threading.Thread(target=drop, daemon=True)
    t.start()
    t.join(RESET_DISCONNECT_SEC)
    if t.is_alive():
        _reset_step(1, state="warn", note=f"no answer within {RESET_DISCONNECT_SEC:.0f} s -- restarting anyway")
    else:
        r = box.get("r") or {}
        _reset_step(1, state="ok" if r.get("ok") else "warn",
                    note=r.get("message") or r.get("error") or ("done" if r.get("ok") else "failed -- restarting anyway"))
    if _solo["target"]:
        _solo_set()
    states = service_states([u + ".service" for _l, u in RESET_UNITS])
    done, failed, missing = [], [], []
    for i, (label, unit) in enumerate(RESET_UNITS, 2):
        if states.get(unit + ".service") == "missing":
            _reset_step(i, state="skipped", note="not installed")
            missing.append(label)
            continue
        _reset_step(i, state="running")
        r = _systemctl("restart", unit + ".service", timeout=RESET_UNIT_SEC)
        if r.returncode == 0:
            _reset_step(i, state="ok", note="restarted")
            done.append(label)
            log_event(f"Disconnect All: {label} restarted", "ok")
        else:
            why = (r.stderr or r.stdout).strip() or f"exit {r.returncode}"
            _reset_step(i, state="failed", note=why)
            failed.append(label)
            log_event(f"Disconnect All: {label} did not restart: {why}", "err")
    _lstats_invalidate()
    _links_cache["t"] = -1e9
    _dvs_now.update(mode="", dmr="")
    parts = []
    if done:
        parts.append("restarted " + ", ".join(done))
    if failed:
        parts.append("FAILED: " + ", ".join(failed))
    if missing:
        parts.append("not installed: " + ", ".join(missing))
    return "Disconnect All finished: " + ("; ".join(parts) or "nothing to restart") + ".", "err" if failed else "ok"


def _reset_bg():
    try:
        message, level = _reset_run()
    except Exception as exc:
        message, level = f"Disconnect All stopped on an error: {exc}", "err"
    log_event(message, "warn" if level == "err" else "ok")
    with _reset_lock:
        for x in _reset["steps"]:
            if x["state"] in ("pending", "running"):
                x["state"] = "failed" if x["state"] == "running" else "skipped"
        _reset.update(running=False, message=message, level=level, finished=time.time())


def disconnect_all(_body=None):
    if os.geteuid() != 0:
        return {"ok": False, "error": "root required to restart the services"}
    with _reset_lock:
        if _reset["running"]:
            return {"ok": False, "error": "Disconnect All is already running."}
        steps = [{"name": "Stop TX and tests", "state": "pending", "note": ""},
                 {"name": "Disconnect", "state": "pending", "note": ""}]
        steps += [{"name": label, "state": "pending", "note": ""} for label, _u in RESET_UNITS]
        _reset.update(running=True, steps=steps, message="", level="", started=time.time(), finished=0.0)
    log_event("Disconnect All: emergency reset requested from Node Talker", "warn")
    threading.Thread(target=_reset_bg, daemon=True).start()
    return {"ok": True, "message": "Disconnect All started."}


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


_links_cache = {"t": -1e9, "v": {}}


def quick_links():
    now = time.monotonic()
    if now - _links_cache["t"] < LINK_TTL_SEC:
        return _links_cache["v"]
    v = {name: page_answers(path) for name, path in WEB_PAGES}
    v["cockpit"] = port_open(COCKPIT_PORT)
    v["nodemon"] = port_open(NODEMON_PORT)
    _links_cache.update(t=now, v=v)
    return v


_scheme_cache = {}


def page_scheme(port, default):
    now = time.monotonic()
    hit = _scheme_cache.get(port)
    if hit and now - hit[0] < SCHEME_TTL_SEC:
        return hit[1]
    got = default
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.8) as raw:
            with ssl._create_unverified_context().wrap_socket(raw):
                got = "https"
    except TimeoutError:
        got = default
    except ssl.SSLError:
        got = "http"
    except OSError:
        got = default
    _scheme_cache[port] = (now, got)
    return got


_tool_links_cache = {"t": -1e9, "v": {}}


def tool_links():
    now = time.monotonic()
    if now - _tool_links_cache["t"] < LINK_TTL_SEC:
        return _tool_links_cache["v"]
    pages = (("controller", dashboard_conf()["port"], "http"),) + TOOL_PAGES
    v = {"m17": page_answers("/m17/")}
    known = tool_ports(TOOLS_RUN_DIR)

    def look(name, port, default):
        said = known.get(TOOL_NAMES.get(name, name))
        if said and port_open(said["port"]):
            v[name] = {"port": said["port"], "scheme": said["scheme"]}
        else:
            v[name] = {"port": port, "scheme": page_scheme(port, default)} if port_open(port) else False

    threads = [threading.Thread(target=look, args=p, daemon=True) for p in pages]
    for t in threads:
        t.start()
    for t in threads:
        t.join(3)
    _tool_links_cache.update(t=now, v=dict(v))
    return _tool_links_cache["v"]


def system_power(what):
    cmd, message = POWER_CMDS[what]
    if os.geteuid() != 0:
        return {"ok": False, "error": f"root required for {what}"}
    log_event(f"System {what} requested from Node Talker", "warn")

    def go():
        time.sleep(1)
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            log_event(f"System {what} failed: {exc}", "err")

    threading.Thread(target=go, daemon=True).start()
    return {"ok": True, "message": message}


_feeder_cache = {"t": 0.0, "pids": []}


def feeder_pids():
    now = time.monotonic()
    if now - _feeder_cache["t"] < 5.0:
        return _feeder_cache["pids"]
    pids = []
    try:
        for name in os.listdir("/proc"):
            if not name.isdigit():
                continue
            try:
                with open(f"/proc/{name}/cmdline", "rb") as fh:
                    cmd = fh.read()
            except OSError:
                continue
            if b"nodelisten.py\0--feed\0" in cmd or b"nodetalker.py\0--feed\0" in cmd:
                pids.append(int(name))
    except OSError:
        pass
    _feeder_cache.update(t=now, pids=pids)
    return pids


PI_SAMPLE_SEC = 10
PI_THROTTLE_NOW = {0: "under-voltage", 1: "frequency capped", 2: "throttled", 3: "soft temperature limit"}
PI_THROTTLE_SINCE = {16: "under-voltage", 17: "frequency capped", 18: "throttled", 19: "soft temperature limit"}
_pi_lock = threading.Lock()
_pi_state = {"temp_c": None, "throttled": None, "now": [], "since_boot": []}


def pi_read_temp():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", encoding="ascii") as fh:
            return round(int(fh.read().strip()) / 1000.0, 1)
    except (OSError, ValueError):
        return None


def pi_read_throttled():
    try:
        r = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"0x([0-9a-fA-F]+)", r.stdout or "")
    return int(m.group(1), 16) if m else None


def pi_flags(bits):
    if bits is None:
        return [], []
    now = [name for b, name in PI_THROTTLE_NOW.items() if bits & (1 << b)]
    since = [name for b, name in PI_THROTTLE_SINCE.items() if bits & (1 << b)]
    return now, since


def pi_sample():
    bits = pi_read_throttled()
    now, since = pi_flags(bits)
    temp = pi_read_temp()
    with _pi_lock:
        _pi_state.update(temp_c=temp, throttled=bits, now=now, since_boot=since)


def pi_loop():
    while True:
        try:
            pi_sample()
        except Exception:
            pass
        time.sleep(PI_SAMPLE_SEC)


def pi_snapshot():
    with _pi_lock:
        s = dict(_pi_state)
    return {"temp_c": s["temp_c"], "throttled": s["throttled"], "now": list(s["now"]), "since_boot": list(s["since_boot"])}


def _parse_rpt_stats(text):
    keyups = secs = None
    for ln in text.splitlines():
        low = ln.lower()
        if keyups is None and "keyups since system" in low:
            m = re.search(r"(\d+)\s*$", ln.strip())
            keyups = int(m.group(1)) if m else None
        if secs is None and "tx time since system" in low:
            m = re.search(r"(\d+):(\d+):(\d+):(\d+)", ln)
            if m:
                h, mi, se, ms = (int(x) for x in m.groups())
                secs = h * 3600 + mi * 60 + se + ms / 1000.0
    if keyups is None:
        for ln in text.splitlines():
            low = ln.lower()
            if "keyup" in low and "today" not in low:
                nums = re.findall(r"\d+", ln)
                if nums:
                    keyups = int(nums[-1])
                    break
    return keyups, secs


def node_counters():
    ok, out = ast_cli(f"rpt stats {TX_NODE}", timeout=6)
    if not ok:
        return {"ok": False, "node": TX_NODE, "keyups": None, "tx_secs": None, "raw": []}
    keyups, secs = _parse_rpt_stats(out)
    lines = [ln[:120] for ln in out.splitlines() if ln.strip()][:12]
    return {"ok": True, "node": TX_NODE, "keyups": keyups, "tx_secs": secs, "raw": lines}


RECORDER_STATUS_URL = os.environ.get("NODETALKER_RECORDER_STATUS_URL", "http://127.0.0.1:8995/api/recorder/status")
_recorder_cache = {"t": -1e9, "v": None, "info": None}
_recorder_lock = threading.Lock()
_RECORDING_BLOCKED = frozenset((
    "/api/node/enable", "/api/node/disable", "/api/tx/enable", "/api/tx/disable", "/api/connect",
    "/api/disconnect", "/api/disconnect-links", "/api/disconnect-all", "/api/tune", "/api/tune/disconnect",
    "/api/digital"))
_RECORDING_CFG_KEYS = frozenset(("port", "udp_port", "https", "node"))
_RECORDING_POWER = frozenset(("/api/asterisk/restart", "/api/system/reboot", "/api/system/shutdown", "/api/setup/apply",
                              "/api/services/restart", "/api/services/control"))
_RECORDING_BRIDGE = frozenset(("/api/tune", "/api/tune/disconnect"))
_RECORDING_DIGITAL = frozenset(("DMR", "STFU", "YSF", "P25", "NXDN", "DSTAR"))


def recorder_busy():
    if time.monotonic() - _recorder_cache["t"] < 2.0 or WARM.stale_ok(_recorder_cache["t"]):
        return _recorder_cache["v"]
    with _recorder_lock:
        return _recorder_probe()


def _recorder_probe():
    now = time.monotonic()
    if now - _recorder_cache["t"] < 2.0 or WARM.stale_ok(_recorder_cache["t"]):
        return _recorder_cache["v"]
    busy = None
    info = None
    try:
        with urllib.request.urlopen(RECORDER_STATUS_URL, timeout=0.6) as resp:
            d = json.loads(resp.read(65536).decode("utf-8", "replace"))
        if isinstance(d, dict) and d.get("ok"):
            info = d
        if isinstance(d, dict) and d.get("ok") and d.get("busy"):
            busy = {k: d.get(k, "") for k in ("state", "entry", "start", "end", "elapsed", "file")}
    except (OSError, ValueError, urllib.error.URLError):
        busy = None
        info = None
    _recorder_cache.update(t=now, v=busy, info=info)
    return busy


def recorder_info():
    recorder_busy()
    return _recorder_cache["info"]


def recorder_view():
    info = recorder_info()
    if not info:
        return None
    return {"recordings": [r for r in (info.get("recordings") or []) if isinstance(r, dict)],
            "bridges": [b for b in (info.get("bridges") or []) if isinstance(b, dict)],
            "next_bridge": info.get("next_bridge") if isinstance(info.get("next_bridge"), dict) else {}}


def _rec_list(info):
    recs = [r for r in ((info or {}).get("recordings") or []) if isinstance(r, dict)]
    if not recs:
        busy = recorder_busy()
        if busy:
            recs = [{"name": busy.get("entry", ""), "end": busy.get("end", ""), "node": ""}]
    return recs


def _rec_names(recs):
    out = []
    for r in recs[:3]:
        end = str(r.get("end") or "")[11:16]
        out.append(str(r.get("name") or r.get("entry") or "Node Recorder") + (f" on node {r['node']}" if r.get("node") else "")
                   + (f" (until {end})" if end else ""))
    more = len(recs) - 3
    return ", ".join(out) + (f" and {more} more" if more > 0 else "")


def rec_confirm_needed(path, body):
    if path not in _RECORDING_POWER and path not in _RECORDING_BRIDGE:
        return None
    info = recorder_info()
    recs = _rec_list(info)
    if not recs:
        return None
    if path in _RECORDING_POWER:
        what = {"/api/system/reboot": "Rebooting", "/api/system/shutdown": "Shutting down"}.get(path, "Restarting Asterisk")
        if path == "/api/services/restart":
            what = "Restarting " + svc_label(str((body or {}).get("key", "")))
        return {"kind": "power", "message": f"A recording is in progress: {_rec_names(recs)}. {what} now cuts it short; "
                                            "what was recorded so far is saved as a partial file."}
    bridges = [b for b in ((info or {}).get("bridges") or []) if isinstance(b, dict)]
    mode = str(body.get("mode") or "").strip().upper() if path == "/api/tune" else ""
    if path == "/api/tune":
        kind = "m17" if mode == "M17" else "digital" if mode in _RECORDING_DIGITAL else ""
        hold = next((b for b in bridges if b.get("kind") == kind), None) if kind else None
    else:
        hold = bridges[0] if bridges else None
        kind = hold.get("kind", "") if hold else ""
    if hold is None:
        return None
    until = str(hold.get("end") or "")[11:16]
    return {"kind": kind, "message": f"A scheduled recording ({hold.get('name') or 'Node Recorder'}) is using the "
                                     f"{'M17' if kind == 'm17' else 'digital'} bridge" + (f" until {until}" if until else "")
                                     + ". Tuning now stops that recording and keeps what was recorded so far."}


def recording_text(rec):
    secs = int(rec.get("elapsed") or 0)
    end = str(rec.get("end") or "")[11:16]
    return (f"A recording is in progress: {rec.get('entry') or 'Node Recorder'} ({secs // 60}:{secs % 60:02d} so far"
            + (f", until {end}" if end else "") + "). Links, the receive feed and the settings that restart Node Talker are locked "
            "until it ends, so the recording is not interrupted.")


STATUS_VOLATILE = ("uptime", "last_rx_age", "listener_list")


TOOLS_RUN_DIR = os.environ.get("NODETALKER_TOOLS_DIR", "/run/asl_dvs/tools")
LH_PEER_SEC = 10
_LH_PEER = {"at": -1e9, "v": None}


def lastheard_peer():
    now = time.monotonic()
    if now - _LH_PEER["at"] < LH_PEER_SEC:
        return _LH_PEER["v"]
    p = tool_ports(TOOLS_RUN_DIR).get("lastheard")
    v = {"port": p["port"], "scheme": p["scheme"]} if p else None
    _LH_PEER.update(at=now, v=v)
    return v


def build_status(full):
    st = HUB.snapshot()
    st.update({"version": VERSION, "node": _cfg_get("node"), "uptime": int(time.time() - _START_TIME),
               "jitter_ms": tune_value("jitter_ms"), "jitter_adapt": _cfg_get("jitter_adapt"),
               "rx_plc": _cfg_get("rx_plc"), "usrp_forward": True})
    st["ptt_lock"] = ptt_lock_state()
    if full:
        st["recording"] = recorder_busy()
        st["recorder"] = recorder_view()
        st["lastheard"] = lastheard_peer()
        st["pi"] = pi_snapshot()
        st["rxh"] = rxh_status()
        st["feeder_pids"] = feeder_pids()
        node = main_node()
        st["node"] = node
        ok, links = links_steady(node, *rpt_links(node))
        st["links"], st["links_ok"] = links, ok
        nc = nc_running(cached=True)
        st["control"] = "nc" if nc else "solo"
        favs = fav_load()
        st["m17"] = m17_current() if nc and _has_m17(favs) else ""
        st["tuned"] = (nc_dvs_target(favs) if _has_dvs(favs) else "") if nc else solo_status(node)
        st["tuned_now"] = tuned_now(nc)
        st["tuned_state"] = tune_state_now(nc) if st["tuned_now"] else ""
        st["link"] = live_link(links, ok, nc, favs, st["tuned_state"] == "unconfirmed")
        st["default_mode"] = _default_tune_mode(nc)
        tx = tx_state(node, shared=True)
        tx.update(TALKER.state())
        st["tx"] = {k: tx.get(k) for k in ("node", "ready", "linked", "keyed", "who", "secs", "tot",
                                            "peak_db", "last_peak_db", "gaps", "last_gaps")}
        ph = phone_status_cached() if _cfg_get("phone_tones") and nc else None
        st["phone"] = {"on": bool(_cfg_get("phone_tones")), "known": ph is not None,
                       "active": bool(ph and ph["active"]), "supported": ph["supported"] if ph else None,
                       "state": ph["state"] if ph else "", "net": ph["net"] if ph else "",
                       "type_label": ph["type_label"] if ph else "", "error": ph["error"] if ph else "",
                       "open": _cfg_get("phone_open"), "close": _cfg_get("phone_close")}
    else:
        st.pop("listener_list", None)
        st.pop("udp_error", None)
        st.pop("listen", None)
        st.pop("rx_load_pct", None)
        st.pop("rx_notch_auto_hz", None)
    return st


AST_BIN = os.environ.get("NODETALKER_ASTERISK", "asterisk")
DASH_CONF = os.environ.get("NODETALKER_DASH_CONF", "/etc/asl_dvs/asl_dvs.conf")
FAV_CONF_PATH = os.path.join(CONFIG_DIR, "nodetalker_favorites.conf")
TUNED_PATH = os.path.join(DATA_DIR, "nodetalker_tuned.json")
FAV_MAX = 15
DMR_NET_MAX = 10
DVS_MODES = ("DMR", "STFU", "YSF", "P25", "NXDN", "DSTAR")
FAV_MODES = ("ASL", "EchoLink", "SVX") + DVS_MODES + ("M17", "ZELLO")
DVS_SEARCH_PATHS = tuple(p for p in (os.environ.get("NODETALKER_DVSWITCH", ""), "/opt/MMDVM_Bridge/dvswitch.sh",
                                     "/usr/local/sbin/dvswitch.sh", "/var/lib/dvswitch/dvswitch.sh") if p)
DVS_TIMEOUT = {"mode": 40, "tune": 40}
DVS_OTHER_TIMEOUT = 10
DVS_SETTLE_SEC = 0.4
DVS_DISCONNECT = "disconnect"
DSTAR_UNLINK = "       U"
DSTAR_BASE_LEN = 6
GATEWAY_SERVICES = {"YSF": "ysfgateway.service", "P25": "p25gateway.service", "NXDN": "nxdngateway.service",
                    "DSTAR": "ircddbgatewayd.service", "STFU": "stfu.service"}
GATEWAY_WAIT_SEC = 5.0
AB_INI = os.environ.get("NODETALKER_AB_INI", "/opt/Analog_Bridge/Analog_Bridge.ini")
M17_INI = os.environ.get("NODETALKER_M17_INI", "/opt/USRP2M17/USRP2M17.ini")
M17_HOSTS = os.environ.get("NODETALKER_M17_HOSTS", "/var/lib/mmdvm/M17Hosts.json")
M17_SERVICE = "usrp2m17"
AB_SERVICE = "analog_bridge"
M17_NET_PORTS = (17010, 17000)
M17_USRP_PORTS = (32008, 34008)
M17_GAIN_DB = 3
DEFAULT_BRIDGES = ("1999", "1917")
DEFAULT_SVX_BRIDGE = "1900"
SVX_PORTS = frozenset((34000, 32000))
SVX_USRP_CONF = os.environ.get("NODETALKER_SVX_USRP_CONF", "/usr/local/etc/svxlink/svxlink.d/UsrpLogic.conf")
SVX_SERVICE = "svxlink-usrp"
SVX_LOG = os.environ.get("NODETALKER_SVX_LOG", "/var/log/svxlink")
SVX_TTL_SEC = 3.0
SVX_CTRL_PTY = "/var/lib/svxlink/dtmf_ctrl"
ASL_DVS_CONF = os.environ.get("NODETALKER_ASL_DVS_CONF", "/etc/asl_dvs/asl_dvs.conf")
SVX_TG_MAX = 10 ** 9
ZELLO_SERVICE = "asl-zello-bridge"
ZELLO_OVERRIDE = os.environ.get("NODETALKER_ZELLO_OVERRIDE", "/etc/systemd/system/asl-zello-bridge.service.d/override.conf")
DEFAULT_ZELLO_BRIDGE = "1918"
ZELLO_PORTS = frozenset((34012, 32012))
ZELLO_TTL_SEC = 3.0
ZELLO_CHAN_MAX = 128
_ZELLO_CHAN_BAD = re.compile(r"[\x00-\x1f\x7f|]")
SVC_ACTIONS = ("start", "stop", "restart")
BLANK_NAME, BLANK_ADDR = "blank", "000000"
_DMR_ADDR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,252}:\d{1,5}$")
_CALLSIGN_RE = re.compile(r"^[A-Z0-9][A-Z0-9/-]{2,9}$")
TLS_DIR = os.path.join(CONFIG_DIR, "nodetalker_tls")
NODE_TLS_DIR = os.environ.get("ASL_DVS_NODE_TLS", os.path.join(CONFIG_DIR, "tls", "node"))
TX_NODE = "1921"
TX_USRP_SEND = 32018
TX_USRP_LISTEN = 34018
TX_NOTE = "; nodetalker: transmit node for Node Talker (remove it from the TX card)"
TX_NOTES = (TX_NOTE, "; nodelisten: transmit node for the Node Listen page (remove it from that page)")
RECORDER_NOTE = "; noderecorder: receive node for Node Recorder (remove it from the Node Recorder page)"
RECORDER_UNIT = os.environ.get("NODETALKER_RECORDER_UNIT", "/etc/systemd/system/noderecorder.service")
RECORDER_FWD_PORT = 9995
IAX_CONF = os.environ.get("NODETALKER_IAX_CONF", "/etc/asterisk/iax.conf")
LOCAL_KEY_PATH = os.environ.get("NODETALKER_LOCAL_KEY", "/etc/asl_dvs/local_api.key")
SYSMON_PORT = 9999
INSTMON_PORT = 8990
COCKPIT_PORT = 9090
NODEMON_PORT = 7777
WEB_PAGES = (("dvswitch", "/dvswitch/"),)
LINK_TTL_SEC = 30.0
TOOL_PAGES = (("sysmon", 9999, "https"), ("instmon", 8990, "http"), ("wifimon", 8991, "http"), ("h44", 9997, "http"),
              ("lastheard", 8992, "https"), ("recorder", 8995, "https"), ("termon", 7878, "https"),
              ("piper", 8765, "http"), ("pibrary", 9000, "http"))
TOOL_NAMES = {"controller": "nodecontrol", "h44": "44helper", "recorder": "noderecorder", "piper": "piper_dashboard"}
SCHEME_TTL_SEC = 300.0
POWER_CMDS = {"reboot": (["reboot"], "Rebooting…"), "shutdown": (["shutdown", "-h", "now"], "Shutting down…")}
TX_BUSY_GRACE_SEC = 1.0
PTT_LOCK = {"on": False, "since": 0.0}
PTT_LOCK_LOCK = threading.Lock()
TALK_SOCKS = set()
_TX_NODES_LINE_RE = re.compile(r"^\s*" + TX_NODE + r"\s*=\s*radio@127\.0\.0\.1(?::\d+)?/" + TX_NODE + r",NONE\s*$")
TX_QUEUE_MAX = 50
TX_DEADMAN_SEC = 1.0
USRP_HEADER = struct.Struct(">4s7i")
_CALL_TRIM = re.compile(r"[\x00-\x1f\x7f]")
_M17_REF_RE = re.compile(r"[A-Z0-9][A-Z0-9-]{0,15}")
M17_STATUS_TTL = 5.0
LINK_WAIT_SEC = 10
LINK_WAIT_STEP_SEC = 0.5
LINK_WAIT_MIN_STEPS = 10


def iax_bindport():
    base = os.path.dirname(IAX_CONF)

    def scan(path, depth, sec):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            return None
        found = None
        for raw in text.splitlines():
            ln = raw.split(";", 1)[0].strip()
            m = re.match(r'^#(?:try)?include\s+"?([^"\s]+)"?', ln)
            if m and depth < 2:
                pat = m.group(1) if m.group(1).startswith("/") else os.path.join(base, m.group(1))
                for inc in sorted(glob.glob(pat)):
                    r = scan(inc, depth + 1, sec)
                    if r:
                        found = r
                continue
            m = re.match(r"^\[([^\]]+)\]", ln)
            if m:
                sec = m.group(1).strip().lower()
                continue
            if sec == "general":
                m = re.match(r"^bindport\s*=>?\s*(\d{1,5})\b", ln, re.I)
                if m:
                    found = m.group(1)
        return found

    return scan(IAX_CONF, 0, "") or "4569"


def tx_nodes_line():
    port = iax_bindport()
    host = "127.0.0.1" if port == "4569" else f"127.0.0.1:{port}"
    return f"{TX_NODE} = radio@{host}/{TX_NODE},NONE"


WARM_SEC = 1.0
WARM_IDLE_SEC = 30.0
WARM_STALE_SEC = 8.0
AMICMD = AmiCmd(AMI_CONF, AMI_HOST, AMI_PORT)
WARM = Warm(lambda: build_status(True), every=WARM_SEC, idle=WARM_IDLE_SEC, stale=WARM_STALE_SEC)


def ast_cli_fast(command, timeout=6):
    AMICMD.conf_path, AMICMD.port = AMI_CONF, AMI_PORT
    return ami_or_cli(AMICMD, command, timeout, ast_cli)


def ast_cli(command, timeout=8):
    try:
        r = subprocess.run([AST_BIN, "-rx", command], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    out = (r.stdout or "") + (r.stderr or "")
    return r.returncode == 0, out


def ilink(node, op, peer):
    r = ast_cli(f"rpt cmd {node} ilink {op} {peer}")
    _lstats_invalidate()
    return r


LINKS_HOLD_SEC = 10.0
_links_good = {"t": -1e9, "node": "", "links": []}


def links_steady(node, ok, links):
    now = time.monotonic()
    if ok:
        _links_good.update(t=now, node=node, links=list(links))
        return ok, links
    if _links_good["node"] == node and now - _links_good["t"] < LINKS_HOLD_SEC:
        return True, list(_links_good["links"])
    return ok, links


_lstats_cache = {"t": -1e9, "node": "", "ok": False, "links": []}
_lstats_lock = threading.Lock()


def rpt_links(node, max_age=2.0):
    if not node:
        return False, []
    with _lstats_lock:
        c = _lstats_cache
        if c["node"] == node and (time.monotonic() - c["t"] < max_age or WARM.stale_ok(c["t"])):
            return c["ok"], list(c["links"])
    ok, out = ast_cli_fast(f"rpt lstats {node}", timeout=6)
    links = []
    if ok:
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[0].isdigit():
                links.append({"node": parts[0], "dir": parts[3],
                              "time": parts[4] if len(parts) > 4 else "",
                              "state": parts[5] if len(parts) > 5 else ""})
    with _lstats_lock:
        _lstats_cache.update(t=time.monotonic(), node=node, ok=ok, links=links)
    return ok, links


def _lstats_invalidate():
    with _lstats_lock:
        _lstats_cache["t"] = -1e9
    WARM.kick()


MODE_LABEL = {"DSTAR": "D-STAR", "ZELLO": "Zello"}


def _file_key(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def _label(value, fallback):
    s = _CALL_TRIM.sub(" ", str(value or "")).replace("|", "/").strip().lstrip("#;").strip()[:40]
    return s or fallback


def _server_key(name):
    return name.upper().replace(" ", "_").replace("+", "PLUS")


def _mode_of(value):
    m = str(value or "").strip().upper().replace("-", "")
    if m.startswith("ECHO"):
        return "EchoLink"
    if m in ("ASL", "M17", "SVX", "ZELLO") or m in DVS_MODES:
        return m
    raise ValueError(f"Unknown mode {str(value)[:20]!r}")


def _mode_safe(f):
    try:
        return _mode_of(f.get("mode", "ASL") or "ASL")
    except (ValueError, AttributeError):
        return None


def _clean_tg(value, mode):
    tg = str(value or "").strip()
    if not tg:
        raise ValueError(f"{MODE_LABEL.get(mode, mode)}: the talkgroup or address is empty")
    if len(tg) > 64 or _CALL_TRIM.search(tg) or "|" in tg:
        raise ValueError(f"{MODE_LABEL.get(mode, mode)} {tg[:20]}: up to 64 characters, with no | or control characters")
    return tg


def dstar_tune_str(value):
    tg = str(value or "").strip().upper()
    if " " in tg:
        base, _, mod = tg.rpartition(" ")
        if len(mod) == 1 and mod.isalpha():
            tg = base.strip().ljust(DSTAR_BASE_LEN) + mod + "L"
    elif len(tg) >= 2 and tg[-1] != "L":
        tg += "L"
    elif 5 <= len(tg) < 8:
        tg = tg[:-2].strip().ljust(DSTAR_BASE_LEN) + tg[-2] + "L"
    m = re.fullmatch(r"([A-Z0-9]{3,6}) *([A-Z])L", tg)
    if not m:
        raise ValueError(f"D-STAR {str(value).strip()[:20]}: a reflector or gateway and its module, for example REF001 C")
    return m.group(1).ljust(DSTAR_BASE_LEN) + m.group(2) + "L"


def _norm_m17_fav(f):
    ref, _, mod = str(f.get("num", "")).strip().upper().partition(" ")
    mod = mod.strip() or str(f.get("module", "")).strip().upper() or "@ALL"
    if mod == "ALL":
        mod = "@ALL"
    if not _M17_REF_RE.fullmatch(ref):
        raise ValueError("M17 reflector must look like M17-USA (letters, digits and dashes, up to 16)")
    if mod != "@ALL" and not re.fullmatch(r"[A-Z]", mod):
        raise ValueError(f"M17 module for {ref} must be a letter A-Z or @ALL")
    out = {"mode": "M17", "num": ref, "module": mod, "label": _label(f.get("label"), f"M17 {ref} {mod}")}
    ip = str(f.get("ip", "") or "").strip()
    if ip and ip != BLANK_ADDR and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:-]{0,252}", ip):
        out["ip"] = ip
    return out


def _norm_gain_opt(value):
    if value is None or str(value).strip() == "":
        return None
    return _norm_gain(value)


def _norm_fav(f, nets=None):
    out = _norm_fav_core(f, nets)
    if isinstance(f, dict):
        for k in ("rx_gain_db", "tx_gain_db"):
            g = _norm_gain_opt(f.get(k))
            if g is not None:
                out[k] = g
    return out


def _norm_fav_core(f, nets=None):
    if not isinstance(f, dict):
        raise ValueError("bad favorite")
    mode = _mode_of(f.get("mode", "ASL") or "ASL")
    if mode == "M17":
        return _norm_m17_fav(f)
    if mode == "SVX":
        num = str(f.get("num", "")).strip()
        if not num.isdigit() or not 0 < int(num) < SVX_TG_MAX:
            raise ValueError("SVX talkgroup must be digits, 1 to 999999999")
        return {"mode": "SVX", "num": str(int(num)), "label": _label(f.get("label"), f"SVX TG {int(num)}")}
    if mode == "ZELLO":
        chan = str(f.get("num", "") or "").strip()
        if not chan or len(chan) > ZELLO_CHAN_MAX or _ZELLO_CHAN_BAD.search(chan) or _GAIN_TOKEN_RE.fullmatch(chan):
            raise ValueError(f"Zello channel: 1 to {ZELLO_CHAN_MAX} characters, with no | or control characters")
        return {"mode": "ZELLO", "num": chan, "label": _label(f.get("label"), f"Zello {chan}")}
    if mode in DVS_MODES:
        tg = _clean_tg(f.get("num"), mode)
        if mode == "DSTAR":
            tg = dstar_tune_str(tg)
        out = {"mode": mode, "num": tg}
        if mode == "DMR":
            net = str(f.get("net", "") or "").strip()
            if not net:
                raise ValueError(f"DMR {tg}: pick its network")
            if nets is not None:
                hit = next((n for n in nets if n["name"].lower() == net.lower()), None)
                if hit is None:
                    raise ValueError(f"DMR {tg}: network {net} is not in the DMR network list")
                net = hit["name"]
            out["net"] = net
        out["label"] = _label(f.get("label"), fav_name(out))
        return out
    num = str(f.get("num", "")).strip()
    if not num.isdigit() or int(num) <= 0 or len(num) > (6 if mode == "EchoLink" else 7):
        raise ValueError(f"{mode} number must be digits ({'up to 6' if mode == 'EchoLink' else 'up to 7'})")
    if mode == "ASL" and num == TX_NODE:
        raise ValueError(f"Node {TX_NODE} is the transmit node, not a favorite")
    return {"mode": mode, "num": str(int(num)), "label": _label(f.get("label"), f"{mode} {int(num)}")}


def _norm_net(n):
    if not isinstance(n, dict):
        raise ValueError("bad DMR network")
    name = _CALL_TRIM.sub(" ", str(n.get("name", "") or "")).strip()
    if not name or len(name) > 24 or any(c in name for c in "|[]#;="):
        raise ValueError("A DMR network needs a name: up to 24 characters, with no | [ ] # ; =")
    addr = str(n.get("address", "") or "").strip()
    if not _DMR_ADDR_RE.fullmatch(addr) or not 0 < int(addr.rsplit(":", 1)[1]) < 65536:
        raise ValueError(f"{name}: the address must be host:port, for example tgif.network:62031")
    pw = str(n.get("password", "") or "").strip()
    if not pw:
        raise ValueError(f"{name}: the network needs its password")
    if len(pw) > 64 or _CALL_TRIM.search(pw) or "|" in pw:
        raise ValueError(f"{name}: the password must be up to 64 characters, with no |")
    url = str(n.get("url", "") or "").strip()
    if url and (not url.startswith(("http://", "https://")) or len(url) > 200 or "|" in url or _CALL_TRIM.search(url)):
        raise ValueError(f"{name}: the network link must start with http:// or https://")
    return {"name": name, "password": pw, "address": addr, "url": url}


def nets_public(nets):
    return [{"name": n["name"], "address": n["address"], "url": n["url"], "has_password": bool(n["password"])} for n in nets]


def fav_target(f):
    if f["mode"] == "M17":
        return f"{f['num']}|{f['module']}"
    if f["mode"] == "SVX":
        return f"SVX|{f['num']}"
    if f["mode"] == "ZELLO":
        return f"ZELLO|{f['num']}"
    if f["mode"] in DVS_MODES:
        return f"{f['mode']}|{f.get('net', '')}|{f['num']}"
    return f["num"] if f["mode"] == "ASL" else "3" + f["num"].zfill(6)


def fav_name(f):
    if f["mode"] == "ZELLO":
        return f"Zello {f['num']}"
    if f["mode"] == "DMR":
        return f"DMR {f.get('net', '')} {f['num']}"
    if f["mode"] == "DSTAR":
        return "D-STAR " + " ".join(f["num"].split())
    return f"{f['mode']} {f['num']}" + (f" {f['module']}" if f["mode"] == "M17" else "")


def _fav_section(f):
    if f["mode"] == "DMR":
        return "DMR_" + _server_key(f["net"])
    return {"ASL": "ASL", "EchoLink": "ECHO"}.get(f["mode"], f["mode"])


_GAIN_TOKEN_RE = re.compile(r"(rx|tx)=(-?\d+)")


def _fav_gain_tail(f):
    return "".join(f"|{k[:2]}={f[k]}" for k in ("rx_gain_db", "tx_gain_db") if k in f)


def _fav_line(f):
    if f["mode"] == "M17":
        return f"{f['label']}|{f['num']}|{f['module']}|{f.get('ip', '')}" + _fav_gain_tail(f)
    return f"{f['label']}|{f['num']}" + _fav_gain_tail(f)


def parse_fav_conf(text, fav_limit=FAV_MAX, net_limit=DMR_NET_MAX):
    nets, cfg, bad, rows = [], {}, [], []
    section = ""
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if line.startswith("[") and "]" in line and "|" not in line:
            section = line[1:line.index("]")].strip().upper()
            continue
        if section == "CONFIG":
            if "=" in line:
                k, _, v = line.partition("=")
                cfg[k.strip().lower()] = v.strip()
            continue
        if "|" not in line:
            continue
        parts = [p.strip() for p in line.split("|")]
        if section == "DMR_SERVERS":
            if len(parts) < 3:
                continue
            try:
                n = _norm_net({"name": parts[0], "password": parts[1], "address": parts[2],
                               "url": parts[3] if len(parts) > 3 else ""})
            except ValueError as exc:
                bad.append(f"line {no}: {exc}")
                continue
            if any(x["name"].lower() == n["name"].lower() for x in nets):
                bad.append(f"line {no}: network {n['name']} is listed twice")
            elif len(nets) < net_limit:
                nets.append(n)
            continue
        gains = {}
        kept = []
        for p in parts:
            m = _GAIN_TOKEN_RE.fullmatch(p)
            if m:
                gains[m.group(1) + "_gain_db"] = m.group(2)
            else:
                kept.append(p)
        parts = kept
        if len(parts) < 2:
            continue
        name, val = parts[0], parts[1]
        if not name or name.lower() == BLANK_NAME or val in ("", BLANK_ADDR):
            continue
        if section.startswith("DMR_"):
            f = {"mode": "DMR", "num": val, "label": name, "key": section[4:]}
        elif section in ("ASL", "ECHO"):
            f = {"mode": "ASL" if section == "ASL" else "EchoLink", "num": val, "label": name}
        elif (section in DVS_MODES and section != "DMR") or section in ("SVX", "ZELLO"):
            f = {"mode": section, "num": val, "label": name}
        elif section == "M17":
            if len(parts) >= 4:
                f = {"mode": "M17", "num": parts[1], "module": parts[2] or "@ALL", "ip": parts[3], "label": name}
            else:
                f = {"mode": "M17", "num": name, "module": "@ALL", "ip": val, "label": name}
        else:
            continue
        f.update(gains)
        rows.append((no, f))
    keys = {_server_key(n["name"]): n["name"] for n in nets}
    favs, seen, more = [], set(), 0
    for no, f in rows:
        if "key" in f:
            key = f.pop("key")
            if key not in keys:
                bad.append(f"line {no}: [DMR_{key}] has no network in [DMR_SERVERS]")
                continue
            f["net"] = keys[key]
        try:
            f = _norm_fav(f, nets)
        except ValueError as exc:
            bad.append(f"line {no}: {exc}")
            continue
        t = fav_target(f)
        if t in seen:
            continue
        seen.add(t)
        if len(favs) < fav_limit:
            favs.append(f)
        else:
            more += 1
    return {"favs": favs, "nets": nets, "cfg": cfg, "bad": bad, "more": more}


def render_fav_conf(favs, nets, cfg):
    out = ["# nodetalker_favorites.conf: Node Talker favorites in Node Controller's asl_dvs.conf format.",
           "# The Connect tab lists the favorites in the order they appear here.", "",
           "[CONFIG]"]
    for k in ("callsign", "bridge_nodes"):
        out.append(f"{k}={cfg.get(k, '')}")
    out += ["", "[DMR_SERVERS]", "# name|password|address:port|network_url"]
    for n in nets:
        out.append(f"{n['name']}|{n['password']}|{n['address']}|{n['url']}")
    section = None
    for f in favs:
        sec = _fav_section(f)
        if sec != section:
            out += ["", f"[{sec}]"]
            section = sec
        out.append(_fav_line(f))
    return "\n".join(out) + "\n"


_dash_cache = {"key": None, "v": None}


def dashboard_conf():
    key = _file_key(DASH_CONF)
    if key is not None and key == _dash_cache["key"]:
        return _dash_cache["v"]
    out = {"asl_node": "", "port": 8989, "bridges": set(), "bridge_list": [], "callsign": "", "favs": [], "nets": []}
    try:
        with open(DASH_CONF, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return out
    d = parse_fav_conf(text, fav_limit=200, net_limit=50)
    cfg = d["cfg"]
    if cfg.get("asl_node", "").isdigit():
        out["asl_node"] = cfg["asl_node"]
    if cfg.get("port", "").isdigit():
        out["port"] = int(cfg["port"])
    listed = cfg.get("bridge_nodes") or cfg.get("bridge_node") or ""
    out["bridge_list"] = [x.strip() for x in listed.split(",")]
    for k in ("bridge_node", "bridge_nodes"):
        out["bridges"].update(x.strip() for x in cfg.get(k, "").split(",") if x.strip())
    call = cfg.get("callsign", "").strip().upper()
    out["callsign"] = call if _CALLSIGN_RE.fullmatch(call) else ""
    out["favs"] = [f for f in d["favs"] if not (f["mode"] == "ASL" and f["num"] in out["bridges"])]
    out["nets"] = d["nets"]
    _dash_cache.update(key=key, v=out)
    return out


def main_node():
    n = _cfg_get("node")
    return n or dashboard_conf()["asl_node"]


_fav_lock = threading.RLock()
_fav_cache = {"key": None, "data": None}



def _write_fav_doc(favs, nets, cfg):
    with _fav_lock:
        _atomic_write(FAV_CONF_PATH, render_fav_conf(favs, nets, cfg), 0o600)
        _fav_cache["key"] = None


def fav_doc():
    with _fav_lock:
        key = _file_key(FAV_CONF_PATH)
        if key is None:
            return {"favs": [], "nets": [], "cfg": {}, "bad": [], "more": 0}
        if key == _fav_cache["key"]:
            return _fav_cache["data"]
        try:
            with open(FAV_CONF_PATH, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as exc:
            return {"favs": [], "nets": [], "cfg": {}, "bad": [], "more": 0, "error": str(exc)}
        data = parse_fav_conf(text)
        for b in data["bad"][:5]:
            log_event(f"Favorites file: skipped {b}", "warn")
        if data["more"]:
            log_event(f"Favorites file: {data['more']} favorite(s) past the first {FAV_MAX} skipped", "warn")
        _fav_cache.update(key=key, data=data)
        return data


def fav_load():
    return fav_doc()["favs"]


def nets_load():
    return fav_doc()["nets"]


def favcfg():
    return fav_doc()["cfg"]


def _check_favs(clean):
    bridges = {v for k, v in bridge_nodes().items() if k in ("digital", "m17") and v}
    seen = set()
    for f in clean:
        if f["mode"] == "ASL" and f["num"] in bridges:
            raise ValueError(f"Node {f['num']} is a bridge node, not a favorite")
        key = fav_target(f)
        if key in seen:
            raise ValueError(f"{fav_name(f)} is listed twice.")
        seen.add(key)


def fav_save(items):
    if not isinstance(items, list):
        return {"ok": False, "error": "favorites must be a list"}
    if len(items) > FAV_MAX:
        return {"ok": False, "error": f"At most {FAV_MAX} favorites."}
    with _fav_lock:
        doc = fav_doc()
        nets, added = list(doc["nets"]), []
        for f in items:
            if not isinstance(f, dict) or _mode_safe(f) != "DMR":
                continue
            net = str(f.get("net", "") or "").strip().lower()
            if not net or any(n["name"].lower() == net for n in nets):
                continue
            hit = next((n for n in dashboard_conf()["nets"] if n["name"].lower() == net), None)
            if hit is not None and len(nets) < DMR_NET_MAX:
                nets.append(hit)
                added.append(hit["name"])
        try:
            clean = [_norm_fav(f, nets) for f in items]
            _check_favs(clean)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        try:
            _write_fav_doc(clean, nets, doc["cfg"])
        except OSError as exc:
            return {"ok": False, "error": f"Could not save: {exc}"}
    log_event(f"Favorites saved ({len(clean)})" + (f"; DMR network {', '.join(added)} copied from Node Controller" if added else ""), "ok")
    msg = f"Saved {len(clean)} favorite(s)."
    if added:
        msg += f" Copied DMR network {', '.join(added)} from Node Controller."
    return {"ok": True, "message": msg, "favs": clean}


def nets_save(rows):
    if not isinstance(rows, list):
        return {"ok": False, "error": "networks must be a list"}
    if len(rows) > DMR_NET_MAX:
        return {"ok": False, "error": f"At most {DMR_NET_MAX} DMR networks."}
    with _fav_lock:
        doc = fav_doc()
        old = {n["name"]: n for n in doc["nets"]}
        clean, renames = [], {}
        try:
            for r in rows:
                if not isinstance(r, dict):
                    raise ValueError("bad DMR network")
                orig = str(r.get("orig", "") or "")
                pw = str(r.get("password", "") or "")
                if not pw.strip() and orig in old:
                    pw = old[orig]["password"]
                n = _norm_net(dict(r, password=pw))
                if orig in old and orig != n["name"]:
                    renames[orig] = n["name"]
                clean.append(n)
            names, keys = set(), set()
            for n in clean:
                if n["name"].lower() in names or _server_key(n["name"]) in keys:
                    raise ValueError(f"Network {n['name']} is listed twice.")
                names.add(n["name"].lower())
                keys.add(_server_key(n["name"]))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        favs = [dict(f, net=renames.get(f["net"], f["net"])) if f["mode"] == "DMR" else f for f in doc["favs"]]
        used = next((f for f in favs if f["mode"] == "DMR" and f["net"] not in {n["name"] for n in clean}), None)
        if used is not None:
            return {"ok": False, "error": f"Favorite {used['label']} uses network {used['net']}: remove that favorite first."}
        try:
            _write_fav_doc(favs, clean, doc["cfg"])
        except OSError as exc:
            return {"ok": False, "error": f"Could not save: {exc}"}
    _dvs_now["dmr"] = ""
    log_event(f"DMR networks saved ({len(clean)})", "ok")
    return {"ok": True, "message": f"Saved {len(clean)} DMR network(s).", "nets": nets_public(clean)}


def nets_import():
    dash = dashboard_conf()["nets"]
    if not dash:
        return {"ok": False, "error": f"No DMR networks found in {DASH_CONF}."}
    with _fav_lock:
        doc = fav_doc()
        nets = list(doc["nets"])
        have = {n["name"].lower() for n in nets} | {_server_key(n["name"]) for n in nets}
        added = []
        for n in dash:
            if n["name"].lower() in have or _server_key(n["name"]) in have or len(nets) >= DMR_NET_MAX:
                continue
            nets.append(n)
            added.append(n["name"])
            have.update((n["name"].lower(), _server_key(n["name"])))
        if not added:
            return {"ok": True, "message": "Every Node Controller DMR network is already in the list (or the list is full).",
                    "nets": nets_public(nets)}
        try:
            _write_fav_doc(doc["favs"], nets, doc["cfg"])
        except OSError as exc:
            return {"ok": False, "error": f"Could not save: {exc}"}
    log_event(f"DMR networks copied from Node Controller: {', '.join(added)}", "ok")
    return {"ok": True, "message": f"Copied {len(added)} DMR network(s) from Node Controller: {', '.join(added)}.",
            "nets": nets_public(nets)}


def _norm_bridge(value, what):
    v = str(value or "").strip()
    if not v:
        return ""
    if not v.isdigit() or len(v) > 7 or int(v) <= 0:
        raise ValueError(f"{what} must be a node number")
    if v == TX_NODE:
        raise ValueError(f"Node {TX_NODE} is the transmit node, not a bridge node")
    if v == main_node():
        raise ValueError(f"Node {v} is the main node, not a bridge node")
    return str(int(v))


def _norm_callsign(value):
    c = str(value or "").strip().upper()
    if c and not _CALLSIGN_RE.fullmatch(c):
        raise ValueError("The callsign must be 3 to 10 letters, digits, / or -")
    return c


def digital_save(body):
    try:
        d = _norm_bridge(body.get("digital_bridge"), "The digital bridge node")
        m = _norm_bridge(body.get("m17_bridge"), "The M17 bridge node")
        call = _norm_callsign(body.get("callsign"))
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if d and d == m:
        return {"ok": False, "error": "The digital and M17 bridge nodes must differ."}
    with _fav_lock:
        doc = fav_doc()
        cfg = dict(doc["cfg"], callsign=call, bridge_nodes=f"{d},{m}" if d or m else "")
        try:
            _write_fav_doc(doc["favs"], doc["nets"], cfg)
        except OSError as exc:
            return {"ok": False, "error": f"Could not save: {exc}"}
    _bridge_cache["t"] = -60.0
    log_event("Digital settings saved", "ok")
    return {"ok": True, "message": "Saved."}


def fav_file_text():
    doc = fav_doc()
    return render_fav_conf(doc["favs"], doc["nets"], doc["cfg"])


def fav_file_put(text):
    if not isinstance(text, str) or not text.strip():
        return {"ok": False, "error": "The file is empty."}
    if len(text) > 48 * 1024:
        return {"ok": False, "error": "The file is too big for a favorites file."}
    d = parse_fav_conf(text)
    if d["bad"]:
        return {"ok": False, "error": "Not loaded: " + "; ".join(d["bad"][:3]) + (" ..." if len(d["bad"]) > 3 else "")}
    if d["more"]:
        return {"ok": False, "error": f"Not loaded: the file has more than {FAV_MAX} favorites."}
    try:
        call = _norm_callsign(d["cfg"].get("callsign"))
        b = (d["cfg"].get("bridge_nodes", "").split(",") + ["", ""])[:2]
        dg, m = _norm_bridge(b[0], "The digital bridge node"), _norm_bridge(b[1], "The M17 bridge node")
        _check_favs(d["favs"])
    except ValueError as exc:
        return {"ok": False, "error": f"Not loaded: {exc}"}
    cfg = {"callsign": call, "bridge_nodes": f"{dg},{m}" if dg or m else ""}
    try:
        _write_fav_doc(d["favs"], d["nets"], cfg)
    except OSError as exc:
        return {"ok": False, "error": f"Could not save: {exc}"}
    _bridge_cache["t"] = -60.0
    _dvs_now["dmr"] = ""
    log_event(f"Favorites file loaded ({len(d['favs'])} favorites, {len(d['nets'])} DMR networks)", "ok")
    return {"ok": True, "message": f"Loaded {len(d['favs'])} favorite(s) and {len(d['nets'])} DMR network(s)."}


def _ini_read(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return None
    out, sec = {}, ""
    for raw in text.splitlines():
        line = raw.split(";", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and "]" in line:
            sec = line[1:line.index("]")].strip().lower()
            continue
        if "=" in line:
            k, _, v = line.partition("=")
            out.setdefault(sec, {})[k.strip().lower()] = v.strip()
    return out


def _ports_of(d, sec, a, b):
    try:
        return frozenset((int(d[sec][a]), int(d[sec][b])))
    except (KeyError, ValueError, TypeError):
        return None


_USRP_RX_RE = re.compile(r"^\s*rxchannel\s*=>?\s*USRP/[^:\s]+:(\d+):(\d+)", re.I)


def _usrp_nodes():
    try:
        lines, stanzas = read_rpt()
    except OSError:
        return {}
    out = {}
    for i, s in enumerate(stanzas):
        if not _is_node_name(s["name"]) or s["name"] == TX_NODE:
            continue
        end = stanzas[i + 1]["header"] if i + 1 < len(stanzas) else len(lines)
        for ln in lines[s["header"] + 1:end]:
            m = _USRP_RX_RE.match(ln.split(";", 1)[0])
            if m:
                out.setdefault(frozenset((int(m.group(1)), int(m.group(2)))), s["name"])
    return out


def _zello_env_words(rest):
    words, cur, quote, started, i = [], [], "", False, 0
    while i < len(rest):
        ch = rest[i]
        if quote:
            if ch == "\\" and i + 1 < len(rest):
                nxt = rest[i + 1]
                cur.append({"n": "\n", "t": "\t"}.get(nxt, nxt))
                i += 2
                continue
            if ch == quote:
                quote = ""
            else:
                cur.append(ch)
        elif ch in "\"'":
            quote, started = ch, True
        elif ch in " \t":
            if started:
                words.append("".join(cur))
                cur, started = [], False
        elif ch == "\\" and i + 1 < len(rest):
            cur.append(rest[i + 1])
            started = True
            i += 2
            continue
        else:
            cur.append(ch)
            started = True
        i += 1
    if started:
        words.append("".join(cur))
    return [w.replace("%%", "%") for w in words]


def _zello_env():
    env = {}
    try:
        with open(ZELLO_OVERRIDE, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return env
    for raw in text.splitlines():
        line = raw.strip()
        if not line.lower().startswith("environment="):
            continue
        for word in _zello_env_words(line.split("=", 1)[1]):
            k, eq, v = word.partition("=")
            if eq and k:
                env[k] = v
    return env


_bridge_cache = {"t": -60.0, "v": None}


def bridge_nodes(max_age=30.0):
    if _bridge_cache["v"] is not None and (time.monotonic() - _bridge_cache["t"] < max_age or WARM.stale_ok(_bridge_cache["t"])):
        return _bridge_cache["v"]
    setv = ([x.strip() for x in str(favcfg().get("bridge_nodes", "")).split(",")] + ["", ""])[:2]
    usrp = _usrp_nodes()
    ab = _ini_read(AB_INI) or {}
    m17 = _ini_read(M17_INI) or {}
    dash = dashboard_conf()["bridge_list"]
    ports = (_ports_of(ab, "usrp", "txport", "rxport") or frozenset((32001, 34001)),
             _ports_of(m17, "usrp network", "dstport", "localport") or frozenset(M17_USRP_PORTS))
    out = {}
    for i, kind in enumerate(("digital", "m17")):
        if setv[i].isdigit():
            node, src = setv[i], "set here"
        elif ports[i] in usrp:
            node, src = usrp[ports[i]], "rpt.conf"
        elif len(dash) > i and dash[i].isdigit():
            node, src = dash[i], "Node Controller"
        elif DEFAULT_BRIDGES[i] in usrp.values():
            node, src = DEFAULT_BRIDGES[i], "default"
        else:
            node, src = "", ""
        out[kind], out[kind + "_src"] = node, src
    svx_ports = SVX_PORTS
    for sec in (_ini_read(SVX_USRP_CONF) or {}).values():
        try:
            svx_ports = frozenset((int(sec["usrp_tx_port"]), int(sec["usrp_rx_port"])))
            break
        except (KeyError, ValueError):
            continue
    if svx_ports in usrp:
        node, src = usrp[svx_ports], "rpt.conf"
    elif len(dash) > 3 and dash[3].isdigit():
        node, src = dash[3], "Node Controller"
    elif DEFAULT_SVX_BRIDGE in usrp.values():
        node, src = DEFAULT_SVX_BRIDGE, "default"
    else:
        node, src = "", ""
    out["svx"], out["svx_src"] = node, src
    env = _zello_env()
    try:
        zports = frozenset((int(env["USRP_RXPORT"]), int(env["USRP_TXPORT"])))
    except (KeyError, ValueError):
        zports = ZELLO_PORTS
    if zports in usrp:
        node, src = usrp[zports], "rpt.conf"
    elif len(dash) > 4 and dash[4].isdigit():
        node, src = dash[4], "Node Controller"
    elif DEFAULT_ZELLO_BRIDGE in usrp.values():
        node, src = DEFAULT_ZELLO_BRIDGE, "default"
    else:
        node, src = "", ""
    out["zello"], out["zello_src"] = node, src
    _bridge_cache.update(t=time.monotonic(), v=out)
    return out


def callsign_now():
    call = str(favcfg().get("callsign", "")).strip().upper()
    if _CALLSIGN_RE.fullmatch(call):
        return call, "set here"
    ini = (_ini_read(M17_INI) or {}).get("m17 network", {})
    call = str(ini.get("callsign", "")).strip().upper()
    if _CALLSIGN_RE.fullmatch(call):
        return call, "USRP2M17.ini"
    call = dashboard_conf()["callsign"]
    if call:
        return call, "Node Controller"
    return "", ""


def port_open(port, timeout=0.5):
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


_probe_cache = {}


def port_open_cached(port, ttl=15.0):
    now = time.monotonic()
    hit = _probe_cache.get(port)
    if hit and (now - hit[0] < ttl or WARM.stale_ok(hit[0])):
        return hit[1]
    val = port_open(port)
    _probe_cache[port] = (now, val)
    return val


def _read_local_key():
    try:
        with open(LOCAL_KEY_PATH, "r", encoding="ascii") as fh:
            return fh.read().strip()
    except (OSError, UnicodeDecodeError):
        return ""


def local_key():
    key = _read_local_key()
    if len(key) >= 32:
        return key
    key = secrets.token_hex(32)
    try:
        os.makedirs(os.path.dirname(LOCAL_KEY_PATH), exist_ok=True)
        fd = os.open(LOCAL_KEY_PATH, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(key + "\n")
        return key
    except FileExistsError:
        return _read_local_key()
    except OSError:
        return ""


def dash_call(body, timeout=25):
    port = dashboard_conf()["port"]
    key = local_key()
    if not key or not port_open(port):
        return None
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        try:
            conn.request("POST", "/api/local/action", json.dumps(body),
                         {"Content-Type": "application/json", "X-ASL-DVS-Local-Key": key})
            resp = conn.getresponse()
            raw = resp.read()
        finally:
            conn.close()
    except (OSError, http.client.HTTPException):
        return None
    if resp.status in (404, 405):
        return None
    answered = f"Node Controller answered HTTP {resp.status}"
    try:
        d = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        d = None
    if not isinstance(d, dict):
        return {"ok": False, "error": answered}
    msg = str(d.get("message", ""))
    return {"ok": bool(d.get("ok")), "message": msg, "error": msg or answered}


def _connect_node():
    node = main_node()
    return (node, "") if node else (None, "Set the node on the Setup tab first.")


_m17_status = {"t": -M17_STATUS_TTL, "v": ""}


def m17_current(max_age=M17_STATUS_TTL):
    now = time.monotonic()
    if now - _m17_status["t"] < max_age or WARM.stale_ok(_m17_status["t"]):
        return _m17_status["v"]
    r = dash_call({"action": "m17-status"}, timeout=3)
    v = r["message"].strip().upper() if r and r["ok"] else ""
    _m17_status.update(t=now, v=v)
    return v


def _has_m17(favs):
    return any(f["mode"] == "M17" for f in favs)


def _m17_error(r):
    if r is None:
        return "M17 goes through Node Controller, which is not running."
    err = r["error"]
    if err.startswith("Unknown local action"):
        err = "this version can't connect M17 for Node Talker; update Node Controller."
    return f"Node Controller: {err}"


def nc_running(cached=False):
    port = dashboard_conf()["port"]
    return port_open_cached(port, ttl=5.0) if cached else port_open(port)


def dvs_path():
    return next((p for p in DVS_SEARCH_PATHS if os.path.isfile(p)), "")


_dvs_now = {"mode": "", "dmr": ""}


def dvs(sub, arg=None):
    path = dvs_path()
    if not path:
        return False, "dvswitch.sh was not found"
    if sub == "mode":
        _dvs_now["dmr"] = ""
    cmd = ["bash", path, sub] + ([str(arg)] if arg is not None else [])
    tmo = DVS_TIMEOUT.get(sub, DVS_OTHER_TIMEOUT)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=tmo)
    except subprocess.TimeoutExpired:
        return False, f"dvswitch.sh {sub} took longer than {tmo} s; it may still finish"
    except OSError as exc:
        return False, str(exc)
    return r.returncode == 0, ((r.stdout or "") + (r.stderr or "")).strip()


def _svc_active(svc):
    return _systemctl("is-active", "--quiet", svc, timeout=10).returncode == 0


def _gateway_up(mode):
    svc = GATEWAY_SERVICES.get(mode)
    if not svc or _svc_active(svc):
        return True, ""
    r = _systemctl("start", svc, timeout=30)
    deadline = time.monotonic() + GATEWAY_WAIT_SEC
    while True:
        if _svc_active(svc):
            log_event(f"Started {svc} for {MODE_LABEL.get(mode, mode)}", "ok")
            return True, ""
        if time.monotonic() >= deadline:
            return False, f"{svc} did not start: {(r.stderr or r.stdout or 'not active').strip()[:160]}"
        time.sleep(0.25)


def service_states(units):
    r = _systemctl("show", "-p", "Id,LoadState,ActiveState", *units, timeout=15)
    out = {u: "unknown" for u in units}
    for block in (r.stdout or "").split("\n\n"):
        kv = dict(ln.split("=", 1) for ln in block.splitlines() if "=" in ln)
        unit = kv.get("Id", "")
        if unit in out:
            out[unit] = "missing" if kv.get("LoadState") == "not-found" else kv.get("ActiveState", "unknown")
    return out


def _linked(node, peer, max_age=0):
    _, links = rpt_links(node, max_age=max_age)
    return any(l["node"] == peer for l in links)


_tune_lock = threading.Lock()
_solo = {"mode": "", "target": "", "name": "", "bridge": "", "tune": ""}
_solo_at = {"t": None}
ABINFO_GLOB = os.environ.get("NODETALKER_ABINFO_GLOB", "/tmp/ABInfo_*.json")
TUNE_GRACE_SEC = 15.0
TUNE_STATE_TTL = 2.0
TUNE_STATES = ("pending", "confirmed", "unconfirmed", "sent")
_tune_state_cache = {"t": -1e9, "key": None, "v": ""}


def _norm_tune(value):
    return re.sub(r"\s+", "", str(value or "")).upper()


def _abinfo_last_tune():
    try:
        files = [f for f in glob.glob(ABINFO_GLOB) if os.stat(f).st_uid == 0]
        if not files:
            return None
        with open(max(files, key=os.path.getmtime), "r", encoding="utf-8", errors="replace") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return None
    return str(d.get("last_tune", "")) if isinstance(d, dict) else None


def _m17_tuned(name):
    try:
        with open(M17_INI, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return False
    return f"Name={name}\n" in text and _svc_active(M17_SERVICE)


def solo_tune_state():
    if not _solo["target"] or not _solo["tune"]:
        return ""
    now = time.monotonic()
    key = (_solo["mode"], _solo["target"], _solo["tune"])
    c = _tune_state_cache
    if c["key"] == key and now - c["t"] < TUNE_STATE_TTL:
        return c["v"]
    if _solo["mode"] == "M17":
        ok = _m17_tuned(_solo["tune"])
    else:
        last = _abinfo_last_tune()
        ok = (last is not None and _norm_tune(last) == _norm_tune(_solo["tune"])
              and _svc_active(AB_SERVICE))
    age = now - _solo_at["t"] if _solo_at["t"] is not None else TUNE_GRACE_SEC
    v = ("confirmed" if ok else "pending" if age < TUNE_GRACE_SEC
         else "sent" if _solo["mode"] == "DSTAR" else "unconfirmed")
    if c["key"] == key and c["v"] == "confirmed" and v in ("unconfirmed", "sent"):
        log_event(f"{_solo['name']} is no longer what the bridge reports", "warn")
    c.update(t=now, key=key, v=v)
    return v


def _solo_set(**kw):
    _solo.update(mode="", target="", name="", bridge="", tune="")
    _solo_at["t"] = time.monotonic() if kw.get("target") else None
    _tune_state_cache["key"] = None
    _solo.update({k: str(v) for k, v in kw.items() if k in _solo})
    try:
        _atomic_write(TUNED_PATH, json.dumps(_solo) + "\n", 0o644)
    except OSError as exc:
        log_event(f"Could not write {TUNED_PATH}: {exc}", "warn")


def _solo_load():
    try:
        with open(TUNED_PATH, "r", encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return
    if isinstance(d, dict):
        _solo.update({k: str(d.get(k, "") or "")[:80] for k in _solo})


def _m17_ini_text(callsign, name, addr, module):
    return (
        "[M17 Network]\n"
        f"Callsign={callsign}\n"
        f"Address={addr}\n"
        f"Name={name} {module}\n"
        f"LocalPort={M17_NET_PORTS[0]}\n"
        f"DstPort={M17_NET_PORTS[1]}\n"
        f"GainAdjustdB={M17_GAIN_DB}\n"
        "Daemon=1\n"
        "Debug=0\n"
        "\n"
        "[USRP Network]\n"
        "Address=127.0.0.1\n"
        f"DstPort={M17_USRP_PORTS[0]}\n"
        f"LocalPort={M17_USRP_PORTS[1]}\n"
        f"GainAdjustdB={M17_GAIN_DB}\n"
        "Debug=0\n"
        "\n"
        "[Log]\n"
        "DisplayLevel=0\n"
        "FileLevel=0\n"
        "FilePath=/var/log/usrp\n"
        "FileRoot=USRP2M17\n"
    )


def _m17_park():
    try:
        _atomic_write(M17_INI, _m17_ini_text(callsign_now()[0], "DISCONNECTED", "0.0.0.0", "A"), 0o644)
    except OSError as exc:
        log_event(f"Could not write {M17_INI}: {exc}", "warn")
        return f"could not write {M17_INI}: {exc}"
    res = _systemctl("restart", M17_SERVICE, timeout=30)
    if res.returncode != 0:
        why = (res.stderr or res.stdout or "").strip()[:160] or f"exit {res.returncode}"
        log_event(f"{M17_SERVICE} did not restart: {why}", "warn")
        return f"{M17_SERVICE} did not restart: {why}"
    return ""


def _m17_present():
    return os.path.isfile(M17_INI) or os.path.isfile("/opt/USRP2M17/USRP2M17")


def m17_lookup(ref, module):
    try:
        with open(M17_HOSTS, "r", encoding="utf-8", errors="replace") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return "", ""
    for e in (doc.get("reflectors") if isinstance(doc, dict) else None) or []:
        if not isinstance(e, dict) or str(e.get("designator", "")).strip().upper() != ref:
            continue
        if e.get("port") not in (None, "") and str(e.get("port")) != "17000":
            continue
        addr = str(e.get("dns") or "").strip() or str(e.get("ipv4") or "").strip()
        mods = e.get("modules")
        pub = {str(x).strip().upper()[:1] for x in mods} if isinstance(mods, list) else \
            set(re.sub(r"[^A-Z]", "", mods.upper())) if isinstance(mods, str) else set()
        if pub and module != "@ALL" and module not in pub:
            return "", f"{ref} does not publish module {module} (it has {', '.join(sorted(pub))})"
        return addr, ""
    return "", ""


PRIVATE_MAX = 1999
LINK_DROP_PACING_SEC = 0.25
LINK_DROP_MAX = 16
GUARD_SEC = 5.0
GUARD_POLLS = 2
GUARD_COOLDOWN_SEC = 8.0
NO_LINK_LIST = "Asterisk did not list the node's links (rpt lstats), so nothing was changed."


def is_private(peer):
    return str(peer).isdigit() and int(peer) <= PRIVATE_MAX


def perm_links(node):
    try:
        lines, stanzas = read_rpt()
    except OSError:
        return frozenset()
    for i, s in enumerate(stanzas):
        if s["name"] != node:
            continue
        end = stanzas[i + 1]["header"] if i + 1 < len(stanzas) else len(lines)
        for ln in lines[s["header"] + 1:end]:
            k, sep, v = _strip_comment(ln).partition("=")
            if sep and k.strip().lower() == "nodes":
                return frozenset(x for x in re.split(r"[,\s>]+", v.strip()) if x.isdigit())
    return frozenset()


def drop_link(node, peer, perms=None):
    perms = perm_links(node) if perms is None else perms
    perm = peer in perms
    ilink(node, 11 if perm else 1, peer)
    return perm


def teardown(node, keep=(), what="Connect"):
    ok, links = rpt_links(node, max_age=0)
    if not ok:
        return None
    b = bridge_nodes()
    bridges = {b["digital"], b["m17"]} - {""}
    keep = set(keep) | {TX_NODE}
    perms = perm_links(node)
    dropped = []
    for l in links:
        peer = l["node"]
        if peer in keep or (peer not in bridges and is_private(peer)):
            continue
        if len(dropped) >= LINK_DROP_MAX:
            log_event(f"{what}: more than {LINK_DROP_MAX} links; the rest are left to the guard", "warn")
            break
        perm = drop_link(node, peer, perms)
        dropped.append(peer + (" (permanent)" if perm else ""))
        time.sleep(LINK_DROP_PACING_SEC)
    if dropped:
        log_event(f"{what}: dropped {', '.join(dropped)}", "info")
    return dropped


def _leave(node, next_kind, strict=False):
    mode, bridge = _solo["mode"], _solo["bridge"]
    if mode in DVS_MODES:
        if mode == "DSTAR":
            dvs("tune", DSTAR_UNLINK)
        if next_kind != "dvs":
            ok, out = dvs("tune", DVS_DISCONNECT)
            if strict and not ok:
                return f"dvswitch.sh did not disconnect: {out[:160] or 'no answer'}"
            if bridge:
                ilink(node, 1, bridge)
    elif mode == "M17" and next_kind != "m17":
        err = _m17_park()
        if strict and err:
            return err
        if bridge:
            ilink(node, 1, bridge)
    if mode:
        _solo_set()
    return ""


def _busy():
    return {"ok": False, "error": "Another connect or disconnect is still running; try again in a moment."}


_asl_keep = {"v": ""}
_guard = {"armed": False, "up": {}, "down": 0, "multi": 0, "left_alone": frozenset(), "last": {}}


def _guard_owner(node):
    return bool(node) and not (nc_running(cached=True) and node == dashboard_conf()["asl_node"])


def _guard_drop(node, peers, why):
    if not _tune_lock.acquire(blocking=False):
        return
    try:
        perms = perm_links(node)
        for peer in peers[:LINK_DROP_MAX]:
            perm = drop_link(node, peer, perms)
            log_event(f"Guard: dropped {peer}{' (permanent, ilink 11)' if perm else ''}: {why}", "warn")
            time.sleep(LINK_DROP_PACING_SEC)
    finally:
        _tune_lock.release()


def guard_tick():
    g = _guard
    node = main_node()
    if not _guard_owner(node):
        g.update(armed=False, up={}, down=0, multi=0, left_alone=frozenset())
        return
    if not g["armed"]:
        return
    ok, links = rpt_links(node, max_age=2.0)
    if not ok:
        return
    peers = [l["node"] for l in links]
    b = bridge_nodes()
    bridges = {b["digital"], b["m17"]} - {""}
    own = _solo["bridge"] if _solo["target"] else ""
    now = time.monotonic()
    for peer in list(g["up"]):
        if peer == own or peer not in peers:
            del g["up"][peer]
    for peer in peers:
        if peer not in bridges or peer == own:
            continue
        g["up"][peer] = g["up"].get(peer, 0) + 1
        if g["up"][peer] >= GUARD_POLLS and now - g["last"].get(peer, -1e9) >= GUARD_COOLDOWN_SEC:
            g["last"][peer], g["up"][peer] = now, 0
            _guard_drop(node, [peer], f"bridge node linked, but {'it is not the bridge of ' + _solo['name'] if own else 'nothing digital is tuned'}")
    if own and own not in peers:
        g["down"] += 1
        if g["down"] >= GUARD_POLLS and now - g["last"].get("watchdog", -1e9) >= GUARD_COOLDOWN_SEC \
                and _tune_lock.acquire(blocking=False):
            try:
                g["last"]["watchdog"], g["down"] = now, 0
                ok, out = ilink(node, 3, own)
                log_event(f"Guard: bridge node {own} for {_solo['name']} was not linked; linking it again"
                          + ("" if ok else f" failed: {out.strip()[:120]}"), "warn")
            finally:
                _tune_lock.release()
    else:
        g["down"] = 0
    public = [p for p in peers if p != TX_NODE and p not in bridges and not is_private(p)]
    if own or len(public) <= 1:
        g["multi"] = 0
        if len(public) <= 1:
            g["left_alone"] = frozenset()
        return
    if frozenset(public) == g["left_alone"]:
        g["multi"] = 0
        return
    g["multi"] += 1
    if g["multi"] < GUARD_POLLS:
        return
    g["multi"] = 0
    keep = _asl_keep["v"] if _asl_keep["v"] in public else public[0]
    favs = {fav_target(f) for f in fav_load() if f["mode"] in ("ASL", "EchoLink")}
    extra = [p for p in public if p != keep and p in favs]
    if not extra:
        g["left_alone"] = frozenset(public)
        log_event(f"Guard: more than one link ({', '.join(public)}), but none of the extras is a favorite; left alone", "info")
        return
    _guard_drop(node, extra, f"more than one link, keeping {keep}")


def guard_loop():
    while True:
        time.sleep(GUARD_SEC)
        try:
            guard_tick()
        except Exception as exc:
            log_event(f"Guard error: {exc}", "err")


LINK_LOG_SEC = 5.0
LINK_LOG_GONE_POLLS = 2
_link_log = {"node": None, "seen": None, "gone": {}}


def _link_tune(num, nc, bridges):
    try:
        dig, m17 = bridges.get("digital", ""), bridges.get("m17", "")
        dvs = (nc_dvs_current() or {}) if nc and num == dig else {}
        m17_now = m17_current() if nc and num == m17 else ""
        return _bridge_tune(num, nc, dvs, m17_now, dig, m17)[1]
    except Exception:
        return ""


def link_name(num, favs, bridges, nc):
    if num == TX_NODE:
        return f"transmit node {num}"
    if num in (bridges.get("digital", ""), bridges.get("m17", "")) and num:
        kind = "M17 bridge" if num == bridges.get("m17", "") else "digital bridge"
        tune = _link_tune(num, nc, bridges)
        return f"{kind} node {num}" + (f" ({tune})" if tune else "")
    fav = next((f for f in favs if fav_target(f) == num), None)
    name = (fav or {}).get("label") or astdb_name(num)
    return f"{name} (node {num})" if name else f"node {num}"


def _link_connecting(link):
    return str(link.get("state", "")).upper().startswith("CONN")


def link_log_tick():
    node = main_node()
    ok, links = rpt_links(node, max_age=2.0)
    if not ok:
        return
    st = _link_log
    cur = {l["node"]: l for l in links}
    favs = fav_load()
    bridges = bridge_nodes()
    nc = nc_running(cached=True)
    if st["node"] != node or st["seen"] is None:
        st.update(node=node, seen={}, gone={})
        names = []
        for n, l in cur.items():
            name = link_name(n, favs, bridges, nc)
            st["seen"][n] = {"connecting": _link_connecting(l), "name": name}
            names.append(name)
        if names:
            log_event("Links now: " + ", ".join(names), "info")
        return
    seen = st["seen"]
    for n, l in cur.items():
        st["gone"].pop(n, None)
        connecting = _link_connecting(l)
        old = seen.get(n)
        if old is None:
            name = link_name(n, favs, bridges, nc)
            seen[n] = {"connecting": connecting, "name": name}
            log_event(f"Link {'connecting' if connecting else 'connected'}: {name}", "info" if connecting else "ok")
        elif old["connecting"] and not connecting:
            old["connecting"] = False
            old["name"] = link_name(n, favs, bridges, nc)
            log_event(f"Link connected: {old['name']}", "ok")
    for n in [n for n in seen if n not in cur]:
        st["gone"][n] = st["gone"].get(n, 0) + 1
        if st["gone"][n] < LINK_LOG_GONE_POLLS:
            continue
        old = seen.pop(n)
        del st["gone"][n]
        if old["connecting"]:
            log_event(f"Link to {old['name']} did not connect", "warn")
        else:
            log_event(f"Link disconnected: {old['name']}", "info")


def link_log_loop():
    last_err = ""
    while True:
        time.sleep(LINK_LOG_SEC)
        try:
            link_log_tick()
            last_err = ""
        except Exception as exc:
            if str(exc) != last_err:
                last_err = str(exc)
                log_event(f"Link log error: {exc}", "err")


def _hide(text, secret):
    return (text or "").replace(secret, "***") if secret else (text or "")


NC_NET_MISSING = "dmr-network-missing"
NC_TUNE_TIMEOUT = 220
_nc_dvs_status = {"t": -M17_STATUS_TTL, "v": None}


def _nc_old(r):
    return r is not None and r["error"].startswith("Unknown local action")


def nc_dvs(f, node, net_action=None):
    dash_node = dashboard_conf()["asl_node"]
    if not dash_node:
        return {"ok": False, "error": "DVSwitch goes through Node Controller; set its node first."}
    if node != dash_node:
        return {"ok": False, "error": f"DVSwitch goes through Node Controller's node {dash_node}, but Node Talker's node is {node}. "
                                      f"Send node {dash_node}'s audio here (Setup tab, Receive) to use it."}
    body = {"action": "dvs-tune", "mode": f["mode"], "tg": f["num"], "name": f["label"]}
    net = None
    if f["mode"] == "DMR":
        net = next((n for n in nets_load() if n["name"] == f.get("net")), None)
        if net is None:
            return {"ok": False, "error": f"DMR network {f.get('net')} is not in the network list (Setup tab, Digital card)."}
        body["net"] = {"name": net["name"], "address": net["address"], "password": net["password"], "url": net["url"]}
        if net_action == "once":
            body["once"] = True
        elif net_action == "add":
            r = dash_call({"action": "dmr-server-add", "net": body["net"]}, timeout=30)
            if r is None:
                return {"ok": False, "error": "Node Controller is not answering."}
            if not r["ok"]:
                return {"ok": False, "error": "this version of Node Controller can't take networks from Node Talker; update it."
                        if _nc_old(r) else f"Node Controller: {r['error']}"}
            log_event(f"Added DMR network {net['name']} to Node Controller", "ok")
    r = dash_call(body, timeout=NC_TUNE_TIMEOUT)
    _nc_dvs_status["t"] = -M17_STATUS_TTL
    _lstats_invalidate()
    if r is None:
        return {"ok": False, "error": "Node Controller is not answering."}
    if not r["ok"]:
        if _nc_old(r):
            return {"ok": False, "error": "Node Controller is running, but this version can't tune DVSwitch for Node Talker: update Node Controller."}
        if r["error"].startswith(NC_NET_MISSING) and net is not None:
            return {"ok": False, "need_net": True, "warn": True, "net": net["name"],
                    "error": f"Node Controller doesn't have DMR network {net['name']} ({net['address']})."}
        return {"ok": False, "error": f"Node Controller: {r['error']}"}
    log_event(f"Tuned {fav_name(f)} through Node Controller", "ok")
    return {"ok": True, "message": f"{r['message'] or 'Tuned'} (through Node Controller)"}


def nc_dvs_current(max_age=M17_STATUS_TTL):
    now = time.monotonic()
    if now - _nc_dvs_status["t"] < max_age or WARM.stale_ok(_nc_dvs_status["t"]):
        return _nc_dvs_status["v"]
    r = dash_call({"action": "dvs-status"}, timeout=3)
    v = None
    if r is not None and r["ok"]:
        try:
            v = json.loads(r["message"])
        except ValueError:
            v = None
    _nc_dvs_status.update(t=now, v=v if isinstance(v, dict) else None)
    return _nc_dvs_status["v"]


def nc_dvs_target(favs, max_age=M17_STATUS_TTL):
    d = nc_dvs_current(max_age)
    if not d or not d.get("fav"):
        return ""
    nets = {n["name"]: n for n in nets_load()}
    for f in favs:
        if f["mode"] != d.get("page") or f["num"] != d["fav"]:
            continue
        if f["mode"] == "DMR":
            n = nets.get(f.get("net"))
            if not n or (n["name"].lower() != str(d.get("server", "")).lower()
                         and n["address"].lower() != str(d.get("address", "")).lower()):
                continue
        return fav_target(f)
    return ""


def _has_dvs(favs):
    return any(f["mode"] in DVS_MODES for f in favs)


def solo_dvs(f, node, net_action=None):
    label = MODE_LABEL.get(f["mode"], f["mode"])
    if nc_running():
        return nc_dvs(f, node, net_action)
    if not dvs_path():
        return {"ok": False, "error": f"dvswitch.sh was not found, so {label} can't be tuned here."}
    b = bridge_nodes(0)
    bridge = b["digital"]
    if not bridge:
        return {"ok": False, "error": "No digital bridge node was found: set it on the Setup tab (Digital card)."}
    net = None
    if f["mode"] == "DMR":
        net = next((n for n in nets_load() if n["name"] == f.get("net")), None)
        if net is None:
            return {"ok": False, "error": f"DMR network {f.get('net')} is not in the network list (Setup tab, Digital card)."}
    if not _tune_lock.acquire(timeout=1.0):
        return _busy()
    try:
        dropped = teardown(node, {bridge}, f"Tune {fav_name(f)}")
        if dropped is None:
            return {"ok": False, "error": NO_LINK_LIST}
        _guard["armed"] = True
        _asl_keep["v"] = ""
        _leave(node, "dvs")
        ok, why = _gateway_up(f["mode"])
        if not ok:
            return {"ok": False, "error": why}
        if not _linked(node, bridge):
            ok, out = ilink(node, 3, bridge)
            if not ok:
                return {"ok": False, "error": f"Asterisk refused to link bridge node {bridge}: {out.strip()[:160] or 'no answer'}"}
        dvs("tune", DVS_DISCONNECT)
        time.sleep(DVS_SETTLE_SEC)
        if _dvs_now["mode"] != f["mode"]:
            ok, out = dvs("mode", f["mode"])
            _dvs_now["mode"] = f["mode"] if ok else ""
            if not ok:
                log_event(f"dvswitch.sh mode {f['mode']} failed: {out[:160]}", "warn")
                return {"ok": False, "error": f"Could not switch DVSwitch to {label}: {out[:160] or 'no answer from dvswitch.sh'}"}
            time.sleep(DVS_SETTLE_SEC)
        if net is not None:
            tune = f"{net['password']}@{net['address']}"
            if _dvs_now["dmr"] != tune:
                ok, out = dvs("tune", tune)
                if not ok:
                    return {"ok": False, "error": f"Could not join DMR network {net['name']}: {_hide(out, net['password'])[:160]}"}
                _dvs_now["dmr"] = tune
                log_event(f"Joined DMR network {net['name']} ({net['address']})", "ok")
                time.sleep(1.0)
        ok, out = dvs("tune", f["num"])
        if not ok:
            return {"ok": False, "error": f"Tune to {fav_name(f)} failed: {out[:160] or 'no answer from dvswitch.sh'}"}
        _solo_set(mode=f["mode"], target=fav_target(f), name=fav_name(f), bridge=bridge, tune=f["num"])
    finally:
        _tune_lock.release()
    log_event(f"Tuned {fav_name(f)}; bridge node {bridge} linked to node {node}"
              + (f" (dropped {', '.join(dropped)})" if dropped else ""), "ok")
    return {"ok": True, "message": f"Tuned {fav_name(f)}. Bridge node {bridge} is linked to node {node}."}


def solo_m17(f, node):
    if not _m17_present():
        return {"ok": False, "error": "USRP2M17 was not found, so M17 can't be tuned here."}
    b = bridge_nodes(0)
    bridge = b["m17"]
    if not bridge:
        return {"ok": False, "error": "No M17 bridge node was found: set it on the Setup tab (Digital card)."}
    call = callsign_now()[0]
    if not call:
        return {"ok": False, "error": "M17 needs your callsign: set it on the Setup tab (Digital card)."}
    addr, err = m17_lookup(f["num"], f["module"])
    if err:
        return {"ok": False, "error": err}
    addr = addr or f.get("ip", "")
    if not addr:
        return {"ok": False, "error": f"{f['num']} is not in {M17_HOSTS} and its favorite has no address."}
    if not _tune_lock.acquire(timeout=1.0):
        return _busy()
    try:
        dropped = teardown(node, {bridge}, f"Tune {fav_name(f)}")
        if dropped is None:
            return {"ok": False, "error": NO_LINK_LIST}
        _guard["armed"] = True
        _asl_keep["v"] = ""
        _leave(node, "m17")
        if dvs_path():
            dvs("tune", DVS_DISCONNECT)
        try:
            _atomic_write(M17_INI, _m17_ini_text(call, f["num"], addr, f["module"]), 0o644)
        except OSError as exc:
            return {"ok": False, "error": f"Could not write {M17_INI}: {exc}"}
        r = _systemctl("restart", M17_SERVICE, timeout=30)
        if r.returncode != 0:
            return {"ok": False, "error": f"{M17_SERVICE} did not restart: {(r.stderr or r.stdout).strip()[:160]}"}
        if not _linked(node, bridge):
            ok, out = ilink(node, 3, bridge)
            if not ok:
                return {"ok": False, "error": f"Asterisk refused to link bridge node {bridge}: {out.strip()[:160] or 'no answer'}"}
        _solo_set(mode="M17", target=fav_target(f), name=fav_name(f), bridge=bridge,
                  tune=f"{f['num']} {f['module']}")
    finally:
        _tune_lock.release()
    log_event(f"Tuned {fav_name(f)} ({addr}); bridge node {bridge} linked to node {node}"
              + (f" (dropped {', '.join(dropped)})" if dropped else ""), "ok")
    return {"ok": True, "message": f"Tuned {fav_name(f)}. Bridge node {bridge} is linked to node {node}."}


def solo_disconnect(node):
    if not _tune_lock.acquire(timeout=1.0):
        return _busy()
    try:
        name = _solo["name"]
        err = _leave(node, "off", strict=True)
    finally:
        _tune_lock.release()
    if err:
        log_event(f"Disconnect {name} failed: {err}", "warn")
        return {"ok": False, "error": f"{name} is still tuned: {err}"}
    log_event(f"Disconnected {name}", "ok")
    return name


_handover_noted = {"v": False}


def solo_status(node):
    if not _solo["target"]:
        return ""
    if nc_running(cached=True):
        if not _handover_noted["v"]:
            _handover_noted["v"] = True
            log_event(f"Node Controller is running; it now does the tuning ({_solo['name']} was tuned here)", "info")
        _solo_set()
        return ""
    _handover_noted["v"] = False
    ok, links = rpt_links(node)
    if ok and not any(l["node"] == _solo["bridge"] for l in links):
        return ""
    return _solo["target"]


def digital_info():
    b = bridge_nodes(0)
    call, call_src = callsign_now()
    cfg = favcfg()
    setv = ([x.strip() for x in str(cfg.get("bridge_nodes", "")).split(",")] + ["", ""])[:2]
    m17_unit = M17_SERVICE + ".service"
    states = service_states(sorted(set(GATEWAY_SERVICES.values())) + [m17_unit])
    services = {MODE_LABEL.get(m, m): states.get(s, "unknown") for m, s in GATEWAY_SERVICES.items()}
    services["USRP2M17"] = states.get(m17_unit, "unknown")
    return {"ok": True, "control": "nc" if nc_running() else "solo", "dvswitch": dvs_path(),
            "analog_bridge": os.path.isfile(AB_INI), "m17": _m17_present(), "m17_hosts": os.path.isfile(M17_HOSTS),
            "services": services, "bridges": b,
            "set": {"digital_bridge": setv[0], "m17_bridge": setv[1], "callsign": str(cfg.get("callsign", ""))},
            "callsign": call, "callsign_src": call_src, "nets": nets_public(nets_load()), "net_max": DMR_NET_MAX,
            "dash_nets": len(dashboard_conf()["nets"]), "tuned": _solo["name"] if _solo["target"] else "",
            "file": FAV_CONF_PATH}


def m17_connect(f, node):
    if not nc_running():
        return solo_m17(f, node)
    dash_node = dashboard_conf()["asl_node"]
    if not dash_node:
        return {"ok": False, "error": "M17 goes through Node Controller; set its node first."}
    if node != dash_node:
        return {"ok": False, "error": f"M17 goes through Node Controller's node {dash_node}, but Node Talker's node is {node}. "
                                      f"Send node {dash_node}'s audio here (Setup tab, Receive) to use M17."}
    r = dash_call({"action": "m17-connect", "reflector": f["num"], "module": f["module"], "name": f["label"]}, timeout=40)
    _lstats_invalidate()
    _m17_status["t"] = -M17_STATUS_TTL
    if r is None or not r["ok"]:
        return {"ok": False, "error": _m17_error(r)}
    log_event(f"Connect {fav_name(f)} through Node Controller", "ok")
    return {"ok": True, "message": f"{r['message'] or 'Connected'} (through Node Controller)"}


def wait_link(node, target, wait=LINK_WAIT_SEC):
    seen = answered = False
    for i in range(int(wait / LINK_WAIT_STEP_SEC)):
        time.sleep(LINK_WAIT_STEP_SEC)
        ok, links = rpt_links(node, max_age=0)
        if not ok:
            continue
        answered = True
        hit = next((l for l in links if l["node"] == target), None)
        if hit is not None:
            if hit["state"].upper() in ("", "ESTABLISHED"):
                return "up"
            seen = True
        elif seen or i + 1 >= LINK_WAIT_MIN_STEPS:
            return "down"
    return "connecting" if answered else "unknown"


def _link_outcome(f, node, via):
    name = fav_name(f)
    state = wait_link(node, fav_target(f))
    if state == "up":
        log_event(f"Node {node} linked to {name}{via}", "ok")
        return {"ok": True, "message": f"Node {node} is connected to {name}{via}."}
    if state == "unknown":
        return {"ok": True, "warn": True,
                "message": f"Connect sent to {name}{via}, but Asterisk did not list the links (rpt lstats), so it could not be checked."}
    if state == "connecting":
        log_event(f"Node {node}: {name} has not answered after {LINK_WAIT_SEC} s; still trying", "warn")
        return {"ok": False, "warn": True,
                "error": f"{name} has not answered after {LINK_WAIT_SEC} s; node {node} is still trying. It may be offline or busy."}
    log_event(f"Node {node} could not connect to {name}", "warn")
    return {"ok": False, "error": f"Node {node} did not connect to {name}: no link after {LINK_WAIT_SEC} s. "
                                  "Check the number; the node may be offline or refusing connections."}


def _set_active(f, r):
    if isinstance(r, dict) and r.get("ok"):
        t = fav_target(f)
        saved = next((x for x in fav_load() if fav_target(x) == t), f)
        _active_gain.update(target=t, rx_gain_db=saved.get("rx_gain_db"), tx_gain_db=saved.get("tx_gain_db"))
    return r


def _clear_active(target, r):
    if isinstance(r, dict) and r.get("ok") and (target is None or _active_gain["target"] == target):
        _active_gain.update(target=None, rx_gain_db=None, tx_gain_db=None)
    return r


def _fav_at(favs, index):
    try:
        i = int(index)
    except (ValueError, TypeError, OverflowError):
        return None
    return favs[i] if 0 <= i < len(favs) else None


def fav_connect(index, net_action=None):
    r = _fav_connect_impl(index, net_action)
    f = _fav_at(fav_load(), index)
    return r if f is None else _set_active(f, r)


def _fav_connect_impl(index, net_action=None):
    f = _fav_at(fav_load(), index)
    if f is None:
        return {"ok": False, "error": "Pick a favorite."}
    node, err = _connect_node()
    if not node:
        return {"ok": False, "error": err}
    if f["mode"] == "SVX":
        return svx_connect(f, node)
    if f["mode"] == "ZELLO":
        return zello_connect(f, node)
    if f["mode"] in DVS_MODES:
        return solo_dvs(f, node, net_action if net_action in ("add", "once") else None)
    if f["mode"] == "M17":
        return m17_connect(f, node)
    return node_connect(f, node)


def node_connect(f, node):
    if node == dashboard_conf()["asl_node"]:
        r = dash_call({"action": "connect", "mode": f["mode"], "node": f["num"], "name": f["label"]})
        if r is not None:
            _lstats_invalidate()
            if not r["ok"]:
                return {"ok": False, "error": f"Node Controller: {r['error']}"}
            log_event(f"Connect {fav_name(f)} through Node Controller", "ok")
            return _link_outcome(f, node, " (through Node Controller)")
    if not _tune_lock.acquire(timeout=1.0):
        return _busy()
    try:
        dropped = teardown(node, {fav_target(f)}, f"Connect {fav_name(f)}")
        if dropped is None:
            return {"ok": False, "error": NO_LINK_LIST}
        _guard["armed"] = True
        if _solo["mode"]:
            _leave(node, "asl")
        _asl_keep["v"] = fav_target(f)
        ok, out = ilink(node, 3, fav_target(f))
    finally:
        _tune_lock.release()
    if not ok:
        return {"ok": False, "error": f"Asterisk refused: {out.strip()[:200] or 'no answer'}"}
    log_event(f"Connect {fav_name(f)} from node {node}", "ok")
    return _link_outcome(f, node, "")


def fav_disconnect(index=None):
    if index is None:
        return _clear_active(None, _fav_disconnect_impl(index))
    f = _fav_at(fav_load(), index)
    if f is None:
        return _fav_disconnect_impl(index)
    return _clear_active(fav_target(f), _fav_disconnect_impl(index))


def _fav_disconnect_impl(index=None):
    node, err = _connect_node()
    if not node:
        return {"ok": False, "error": err}
    favs = fav_load()
    if index is not None:
        f = _fav_at(favs, index)
        if f is None:
            return {"ok": False, "error": "Pick a favorite."}
        if f["mode"] == "SVX":
            return svx_release(node)
        if f["mode"] == "ZELLO":
            return zello_release(node)
        favs = [f]
    targets = {fav_target(f): f for f in favs}
    _, links = rpt_links(node, max_age=0)
    hit = [l["node"] for l in links if l["node"] in targets]
    done = []
    if _solo["target"] and _solo["target"] in targets and not nc_running():
        name = solo_disconnect(node)
        if isinstance(name, dict):
            return name
        done.append(name)
        _lstats_invalidate()
    if not done and _has_dvs(favs) and nc_running():
        tgt = nc_dvs_target(fav_load(), 0)
        if tgt in targets:
            r = dash_call({"action": "dvs-disconnect"}, timeout=60)
            _nc_dvs_status["t"] = -M17_STATUS_TTL
            if r is None or not r["ok"]:
                return {"ok": False, "error": "Node Controller is not answering." if r is None else f"Node Controller: {r['error']}"}
            _lstats_invalidate()
            done.append(fav_name(targets[tgt]))
            log_event(f"Disconnect {done[0]} through Node Controller", "ok")
    m17 = m17_current(0) if _has_m17(favs) and not done else ""
    if m17 in targets:
        r = dash_call({"action": "m17-disconnect"})
        _m17_status["t"] = -M17_STATUS_TTL
        if r is None or not r["ok"]:
            return {"ok": False, "error": _m17_error(r)}
        _lstats_invalidate()
        done.append(fav_name(targets[m17]))
        log_event(f"Disconnect {done[0]} through Node Controller", "ok")
    if not hit:
        return {"ok": True, "message": f"Disconnected {done[0]}." if done else ("That favorite is not linked." if index is not None else "No favorite is linked.")}
    left = drop_peers(node, hit)
    if left:
        return _still_linked(left)
    return {"ok": True, "message": f"Disconnected {', '.join(done + hit)}."}


def disconnect_links(_body=None):
    fav = fav_disconnect(None)
    tune = tune_disconnect(None)
    bad = [r["error"] for r in (fav, tune) if not r["ok"]]
    said = [r["message"] for r in (fav, tune) if r["ok"] and r["message"] not in ("No favorite is linked.", "Nothing is tuned.")]
    node, err = _connect_node()
    if node:
        ok, links = rpt_links(node, max_age=0)
        if not ok:
            bad.append(NO_LINK_LIST)
        else:
            hit = [l["node"] for l in links if l["node"] != TX_NODE]
            if hit:
                left = drop_peers(node, hit)
                gone = [p for p in hit if p not in left]
                if gone:
                    said.append(f"Disconnected {', '.join(gone)}.")
                if left:
                    bad.append(_still_linked(left)["error"])
    if bad:
        return {"ok": False, "error": " ".join(bad)}
    return {"ok": True, "message": " ".join(said) or "Nothing is linked."}


DROP_CHECK_TRIES = 6
DROP_CHECK_STEP_SEC = 0.5


def _still_linked(left):
    return {"ok": False, "error": f"Asterisk still lists {', '.join(left)} as linked. Try Disconnect again."}


def drop_peers(node, hit):
    via = node == dashboard_conf()["asl_node"]
    for peer in hit:
        r = dash_call({"action": "disconnect", "node": peer}) if via else None
        if r is None:
            via = False
            drop_link(node, peer)
    _lstats_invalidate()
    if _asl_keep["v"] in hit:
        _asl_keep["v"] = ""
    left = []
    for _ in range(DROP_CHECK_TRIES):
        ok, links = rpt_links(node, max_age=0)
        if not ok:
            left = []
            break
        now = {l["node"] for l in links}
        left = [p for p in hit if p in now]
        if not left:
            break
        time.sleep(DROP_CHECK_STEP_SEC)
    gone = [p for p in hit if p not in left]
    if gone:
        log_event(f"Disconnect {', '.join(gone)} from node {node}" + (" through Node Controller" if via else ""), "ok")
    if left:
        log_event(f"Disconnect: node {node} still lists {', '.join(left)} as linked", "warn")
    return left


MMDVM_DIR = os.environ.get("NODETALKER_MMDVM_DIR", "/var/lib/mmdvm")
TUNE_LIST_FILES = {
    "YSF": (("YSFHosts.txt", "/opt/YSFGateway"),),
    "P25": (("P25Hosts.txt", "/opt/P25Gateway"),),
    "NXDN": (("NXDNHosts.txt", "/opt/NXDNGateway"),),
    "STFU": (("TGList_BM.txt", ""),),
    "DSTAR": (("DPlus_Hosts.txt", ""), ("DExtra_Hosts.txt", ""), ("DCS_Hosts.txt", "")),
}
TUNE_TEXT_MAX = 64
ASTDB_PATH = os.environ.get("NODETALKER_ASTDB", "/var/lib/asterisk/astdb.txt")
ASL_STATS_URL = "https://stats.allstarlink.org/stats/{}"
SEARCH_MIN = 2
SEARCH_MAX = 200
ECHODB_TTL = 300.0
_echodb = {"t": -1e9, "rows": [], "ok": False}
_echodb_lock = threading.Lock()
_DSTAR_REF_RE = re.compile(r"(REF|XRF|DCS)\d{3}")
_tune_lists = {}
_tune_lists_lock = threading.Lock()


def _host_url(addr):
    addr = str(addr or "").strip()
    if not addr or not re.fullmatch(r"[A-Za-z0-9.:-]{1,253}", addr):
        return ""
    return "http://" + (f"[{addr}]" if ":" in addr else addr) + "/"


def _list_text(value):
    return _CALL_TRIM.sub(" ", str(value or "")).strip()[:TUNE_TEXT_MAX]


def _ysf_rows(lines):
    rows, seen = [], set()
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        p = [_list_text(x) for x in line.split(";")]
        if len(p) < 5 or not re.fullmatch(r"\d{1,5}", p[0]) or not p[1] or not p[4].isdigit():
            continue
        addr = p[3]
        if not addr or any(c.isspace() for c in addr) or not 0 < int(p[4]) < 65536:
            continue
        value = f"{addr}:{int(p[4])}"
        if value.lower() in seen:
            continue
        seen.add(value.lower())
        link = next((x for x in p[6:] if re.fullmatch(r"https?://\S+", x)), "") or _host_url(addr)
        rows.append([value, f"{p[0]} · {p[1]}", link])
    return rows


def _tg_host_rows(lines):
    rows, seen = [], set()
    for raw in lines:
        p = raw.replace("\t", " ").split()
        if len(p) < 3 or p[0].startswith("#") or not p[0].isdigit() or len(p[0]) > 8 or not p[2].isdigit():
            continue
        tg = str(int(p[0]))
        if tg in seen:
            continue
        seen.add(tg)
        rows.append([tg, f"{tg} · {_list_text(p[1])}", _host_url(p[1])])
    return sorted(rows, key=lambda r: int(r[0]))


def _stfu_rows(lines):
    rows, seen = [], set()
    for raw in lines:
        p = [x.strip() for x in raw.split(";")]
        if len(p) < 3 or not p[0].isdigit() or len(p[0]) > 8 or p[1] != "0":
            continue
        tg = str(int(p[0]))
        if tg in seen:
            continue
        seen.add(tg)
        rows.append([tg, f"{tg} · {_list_text(p[2]) or 'TG' + tg}", ""])
    return sorted(rows, key=lambda r: int(r[0]))


def _dstar_rows(lines):
    rows = []
    for raw in lines:
        p = raw.replace("\t", " ").split()
        if len(p) < 2 or not _DSTAR_REF_RE.fullmatch(p[0].upper()):
            continue
        rows.append([p[0].upper(), f"{p[0].upper()} · {_list_text(p[1])}", _host_url(p[1])])
    return rows


def _m17_rows(text):
    try:
        doc = json.loads(text)
    except ValueError:
        return []
    rows, seen = [], set()
    for e in (doc.get("reflectors") if isinstance(doc, dict) else None) or []:
        if not isinstance(e, dict):
            continue
        rid = _list_text(e.get("designator")).upper()
        if not _M17_REF_RE.fullmatch(rid) or rid in seen:
            continue
        if e.get("port") not in (None, "") and str(e.get("port")) != "17000":
            continue
        if not (str(e.get("dns") or "").strip() or str(e.get("ipv4") or "").strip()):
            continue
        seen.add(rid)
        name = _list_text(e.get("name")) or _list_text(e.get("sponsor"))
        url = _list_text(e.get("url")) if str(e.get("url") or "").startswith(("http://", "https://")) else ""
        mods = e.get("modules")
        mods = "".join(sorted({str(x).strip().upper()[:1] for x in mods if str(x).strip()[:1].isalpha()})) \
            if isinstance(mods, list) else re.sub(r"[^A-Z]", "", mods.upper()) if isinstance(mods, str) else ""
        rows.append([rid, rid + (f" · {name}" if name and name.upper() != rid else ""), url, mods])
    return sorted(rows, key=lambda r: r[0])


def _tune_paths(mode):
    if mode == "M17":
        return [M17_HOSTS]
    out = []
    for name, alt in TUNE_LIST_FILES[mode]:
        cands = [os.path.join(MMDVM_DIR, name)] + ([os.path.join(alt, name)] if alt else [])
        out.append(next((p for p in cands if os.path.isfile(p)), ""))
    return [p for p in out if p]


def tune_list(mode):
    try:
        mode = _mode_of(mode)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if mode == "SVX":
        rows = [[tg, f"{tg} · {name}", ""] for name, tg in _svx_saved_rows()]
        found = os.path.isfile(ASL_DVS_CONF)
        return {"ok": True, "mode": mode, "found": found, "rows": rows, "files": [ASL_DVS_CONF] if found else []}
    if mode == "ZELLO":
        rows = [[chan, chan if name == chan else f"{chan} · {name}", ""] for name, chan in _zello_saved_rows()]
        found = os.path.isfile(ASL_DVS_CONF)
        return {"ok": True, "mode": mode, "found": found, "rows": rows, "files": [ASL_DVS_CONF] if found else []}
    if mode not in TUNE_LIST_FILES and mode != "M17":
        return {"ok": True, "mode": mode, "found": False, "rows": [], "files": []}
    paths = _tune_paths(mode)
    key = []
    for p in paths:
        try:
            st = os.stat(p)
            key.append((p, st.st_mtime_ns, st.st_size))
        except OSError:
            pass
    with _tune_lists_lock:
        hit = _tune_lists.get(mode)
        if hit and hit[0] == key:
            return hit[1]
    rows = []
    for p, _m, _s in key:
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as fh:
                if mode == "M17":
                    rows += _m17_rows(fh.read())
                elif mode == "YSF":
                    rows += _ysf_rows(fh)
                elif mode == "STFU":
                    rows += _stfu_rows(fh)
                elif mode == "DSTAR":
                    rows += _dstar_rows(fh)
                else:
                    rows += _tg_host_rows(fh)
        except OSError:
            continue
    out = {"ok": True, "mode": mode, "found": bool(rows), "rows": rows,
           "files": [os.path.basename(p) for p, _m, _s in key]}
    with _tune_lists_lock:
        _tune_lists[mode] = (key, out)
    return out


def _astdb_rows():
    try:
        with open(ASTDB_PATH, "r", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                p = [_list_text(x) for x in raw.strip().split("|")]
                if not p[0].isdigit() or len(p[0]) > 7 or raw.lstrip().startswith(("#", ";")):
                    continue
                num = str(int(p[0]))
                text = " · ".join(x for x in [num] + p[1:4] if x)
                yield num, text, ASL_STATS_URL.format(num)
    except OSError:
        return


def _echodb_rows():
    with _echodb_lock:
        now = time.monotonic()
        if now - _echodb["t"] >= ECHODB_TTL:
            ok, out = ast_cli("echolink dbdump", timeout=10)
            rows, seen = [], set()
            if ok and "no such command" not in out.lower():
                for raw in out.splitlines():
                    p = raw.split("|", 2)
                    if len(p) < 2 or not p[0].strip().isdigit() or len(p[0].strip()) > 6:
                        continue
                    num = str(int(p[0].strip()))
                    if num == "0" or num in seen:
                        continue
                    seen.add(num)
                    rows.append((num, f"{num} · {_list_text(p[1])[:24]}", ""))
                rows.sort(key=lambda r: int(r[0]))
            _echodb.update(t=now, rows=rows, ok=bool(rows))
        return _echodb["rows"], _echodb["ok"]


def tune_search(mode, q):
    try:
        mode = _mode_of(mode)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if mode not in ("ASL", "EchoLink"):
        return {"ok": False, "error": f"{mode} has a list; it is not searched here."}
    q = _CALL_TRIM.sub(" ", str(q or "")).strip().lower()[:40]
    if mode == "ASL":
        found, rows = os.path.isfile(ASTDB_PATH), _astdb_rows()
        what = os.path.basename(ASTDB_PATH)
    else:
        rows, found = _echodb_rows()
        what = "echolink dbdump"
    out = {"ok": True, "mode": mode, "found": found, "file": what, "min": SEARCH_MIN, "count": 0, "rows": []}
    if not found or len(q) < SEARCH_MIN:
        return out
    skip = {v for k, v in bridge_nodes().items() if k in ("digital", "m17") and v} | {TX_NODE}
    words = q.split()
    pre = words[0].lstrip("0") or "0" if len(words) == 1 and words[0].isdigit() else None
    for r in rows:
        if mode == "ASL" and r[0] in skip:
            continue
        if pre is not None:
            if not r[0].startswith(pre):
                continue
        elif not all(w in r[1].lower() for w in words):
            continue
        out["count"] += 1
        if len(out["rows"]) < SEARCH_MAX:
            out["rows"].append(list(r))
    return out


def _tune_fav(b):
    if not isinstance(b, dict):
        raise ValueError("Pick a mode and a station.")
    mode = _mode_of(b.get("mode"))
    num = str(b.get("num", "") or "").strip()
    if not num:
        raise ValueError("Type or pick a node, talkgroup, room or reflector first.")
    if mode == "ASL" and num.isdigit() and str(int(num)) in {v for k, v in bridge_nodes().items() if k in ("digital", "m17") and v}:
        raise ValueError(f"Node {int(num)} is a bridge node; pick a mode to tune it.")
    mod = str(b.get("module", "") or "").strip().upper()
    f = {"mode": mode, "num": num, "net": b.get("net", ""), "label": b.get("label", "")}
    if mode == "DSTAR" and mod and " " not in num and not num.upper().endswith("L"):
        f["num"] = f"{num} {mod}"
    if mode == "M17":
        f["module"] = mod
    return _norm_fav(f, nets_load())


def _tune_connect_impl(b):
    try:
        f = _tune_fav(b)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    node, err = _connect_node()
    if f["mode"] == "SVX":
        return svx_connect(f, node)
    if f["mode"] == "ZELLO":
        return zello_connect(f, node)
    if not node:
        return {"ok": False, "error": err}
    if f["mode"] == "M17":
        return m17_connect(f, node)
    if f["mode"] in ("ASL", "EchoLink"):
        return node_connect(f, node)
    act = b.get("net_action")
    return solo_dvs(f, node, act if act in ("add", "once") else None)


def tune_connect(b):
    r = _tune_connect_impl(b)
    try:
        f = _tune_fav(b)
    except ValueError:
        return r
    return _set_active(f, r)


def _local_same(a, b):
    return " ".join(str(a or "").split()).upper() == " ".join(str(b or "").split()).upper()


def local_find_fav(b):
    mode = _mode_of(b.get("mode"))
    num = str(b.get("num", "") or "").strip()
    net = str(b.get("net", "") or "").strip()
    mod = str(b.get("module", "") or "").strip()
    for i, f in enumerate(fav_load()):
        if f["mode"] != mode:
            continue
        if f["num"].isdigit() and num.isdigit():
            if int(f["num"]) != int(num):
                continue
        elif not _local_same(f["num"], num):
            continue
        if mode == "DMR" and net and not _local_same(f.get("net"), net):
            continue
        if mode == "M17" and mod and not _local_same(f.get("module"), mod):
            continue
        return i
    return None


def local_tune(b):
    rec = recorder_busy()
    if rec:
        return {"ok": False, "error": recording_text(rec)}
    need = rec_confirm_needed("/api/tune", {"mode": b.get("mode")})
    if need:
        return {"ok": False, "error": need["message"] + " Tune it from Node Talker to go ahead."}
    try:
        i = local_find_fav(b)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if i is not None:
        f = fav_load()[i]
        log_event(f"Local tool asks to tune favorite {fav_name(f)}", "info")
        return fav_connect(i)
    log_event(f"Local tool asks to tune {str(b.get('mode'))[:10]} {str(b.get('num'))[:20]}", "info")
    return tune_connect({k: b.get(k) for k in ("mode", "num", "net", "label", "module")})


def keyup_kind(node, bridges):
    if node == "local":
        return "local"
    for kind in ("digital", "m17", "svx", "zello"):
        if node and node == bridges.get(kind):
            return kind
    if len(node) == 7 and node.startswith("3"):
        return "echolink"
    return "private" if is_private(node) else "asl"


def echolink_call(node):
    num = str(int(node[1:]))
    return next((text.split(" \u00b7 ", 1)[1] for n, text, _ in _echodb_rows()[0] if n == num and " \u00b7 " in text), "")


def local_keyups(since):
    bridges = bridge_nodes()
    keyups = KEYLOG.since(since)
    for k in keyups:
        k["kind"] = keyup_kind(k["node"], bridges)
        k["call"] = echolink_call(k["node"]) if k["kind"] == "echolink" else ""
        k["start"], k["end"] = round(k["start"], 2), round(k["end"], 2)
    state = KEYED.state()
    return {"ok": True, "ready": state["ok"], "reason": state["error"], "keyups": keyups}


def local_tune_status():
    node = main_node()
    ok, links = rpt_links(node) if node else (False, [])
    return {"ok": True, "message": json.dumps({
        "mode": _solo["mode"], "target": _solo["target"], "tune": _solo["tune"], "name": _solo["name"],
        "nc": bool(nc_running(cached=True)), "node": node or "",
        "links": [x["node"] for x in links if not str(x.get("state", "")).upper().startswith("CONNECTING")][:50]})}


def local_action(b):
    act = str(b.get("action", ""))
    if act == "fav-tune":
        return local_tune(b)
    if act == "tune-status":
        return local_tune_status()
    if act == "speak-stop":
        return speak_stop()
    return {"ok": False, "error": f"Unknown local action '{act[:40]}'"}


def tune_save(b):
    try:
        f = _tune_fav(b)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    favs = fav_load()
    if any(fav_target(x) == fav_target(f) for x in favs):
        return {"ok": True, "message": f"{fav_name(f)} is already in favorites."}
    if len(favs) >= FAV_MAX:
        return {"ok": False, "error": f"Favorites are full ({FAV_MAX}). Remove one on the Setup tab first."}
    n = len(favs) + 1
    r = fav_save(favs + [f])
    if r.get("ok"):
        log_event(f"Saved {fav_name(f)} to favorites", "ok")
        return {"ok": True, "message": f"Saved {fav_name(f)} to favorites ({n} of {FAV_MAX})."}
    return r


def tune_disconnect(b=None):
    if b is None:
        return _clear_active(None, _tune_disconnect_impl(b))
    try:
        target = fav_target(_tune_fav(b))
    except ValueError:
        return _tune_disconnect_impl(b)
    return _clear_active(target, _tune_disconnect_impl(b))


def _tune_disconnect_impl(b=None):
    node, err = _connect_node()
    if isinstance(b, dict) and _mode_safe(b) == "SVX":
        return svx_release(node)
    if isinstance(b, dict) and _mode_safe(b) == "ZELLO":
        return zello_release(node)
    if not node:
        return {"ok": False, "error": err}
    if isinstance(b, dict) and _mode_safe(b) in ("ASL", "EchoLink") and b.get("num"):
        try:
            f = _tune_fav(b)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        ok, links = rpt_links(node, max_age=0)
        if not ok:
            return {"ok": False, "error": NO_LINK_LIST}
        if not any(l["node"] == fav_target(f) for l in links):
            return {"ok": True, "message": f"{fav_name(f)} is not linked."}
        left = drop_peers(node, [fav_target(f)])
        if left:
            return _still_linked(left)
        return {"ok": True, "message": f"Disconnected {fav_name(f)}."}
    if not nc_running():
        if not _solo["target"]:
            return {"ok": True, "message": "Nothing is tuned."}
        name = solo_disconnect(node)
        if isinstance(name, dict):
            return name
        _lstats_invalidate()
        return {"ok": True, "message": f"Disconnected {name}."}
    done = []
    d = nc_dvs_current(0)
    if d and d.get("fav"):
        r = dash_call({"action": "dvs-disconnect"}, timeout=60)
        _nc_dvs_status["t"] = -M17_STATUS_TTL
        if r is None or not r["ok"]:
            return {"ok": False, "error": "Node Controller is not answering." if r is None else f"Node Controller: {r['error']}"}
        done.append(tuned_text(d))
    m17 = m17_current(0)
    if m17:
        r = dash_call({"action": "m17-disconnect"})
        _m17_status["t"] = -M17_STATUS_TTL
        if r is None or not r["ok"]:
            return {"ok": False, "error": _m17_error(r)}
        done.append(f"M17 {m17}")
    _lstats_invalidate()
    if not done:
        return {"ok": True, "message": "Nothing is tuned."}
    log_event(f"Disconnect {', '.join(done)} through Node Controller", "ok")
    return {"ok": True, "message": f"Disconnected {', '.join(done)}."}


def tuned_text(d):
    if not d or not d.get("fav"):
        return ""
    page = str(d.get("page", "") or "")
    net = f" {d.get('server')}" if page == "DMR" and d.get("server") else ""
    return f"{MODE_LABEL.get(page, page)}{net} {d['fav']}".strip()[:TUNE_TEXT_MAX * 2]


def _dvs_label(d):
    net = str(d.get("server", "") or "") if str(d.get("page", "") or "") == "DMR" else ""
    return f"{net} {d.get('fav', '')}".strip()


_astdb_names = {"key": None, "map": {}}


def astdb_name(num):
    key = _file_key(ASTDB_PATH)
    if _astdb_names["key"] != key:
        m = {}
        for n, text, _ in _astdb_rows():
            m[n] = " · ".join(text.split(" · ")[1:3])
        _astdb_names.update(key=key, map=m)
    return _astdb_names["map"].get(str(int(num)), "") if str(num).isdigit() else ""


_SVX_TAIL_RE = re.compile(r"^(?:\w{3} \w{3}\s+\d+ [\d:]+ \d{4}: )(.*)$")


def svx_events(lines):
    state = ""
    tg = ""
    link = True
    for raw in lines:
        m = _SVX_TAIL_RE.match(raw.rstrip())
        text = m.group(1) if m else raw.strip()
        if text.startswith("ReflectorLogic: Authentication OK"):
            state = "connected"
        elif text.startswith("ReflectorLogic: Disconnected from "):
            state = "down"
        elif text.startswith("ReflectorLogic: Connecting to"):
            state = state or "connecting"
        else:
            mt = re.match(r"ReflectorLogic: Selecting TG #(\d+)", text)
            if mt:
                tg = mt.group(1)
            else:
                ml = re.match(r"(?:(De)a|A)ctivating link '?ReflectorLink'?", text)
                if ml:
                    link = not ml.group(1)
    return {"state": state, "tg": tg, "link": link}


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


def _svx_ready():
    try:
        return os.path.lexists(SVX_CTRL_PTY) and os.path.realpath(SVX_CTRL_PTY).startswith("/dev/pts/")
    except OSError:
        return False


def _svx_send(cmd):
    if not re.fullmatch(r"9[0-9]*#", cmd):
        log_event(f"SVX: refused command {cmd!r}", "warn")
        return False
    try:
        target = os.path.realpath(SVX_CTRL_PTY)
        if not os.path.lexists(SVX_CTRL_PTY) or not target.startswith("/dev/pts/"):
            log_event(f"SVX: {SVX_CTRL_PTY} is not a SvxLink control device", "warn")
            return False
        fd = os.open(target, os.O_WRONLY | os.O_NONBLOCK | os.O_NOCTTY)
        try:
            os.write(fd, cmd.encode("ascii"))
        finally:
            os.close(fd)
        return True
    except OSError as exc:
        log_event(f"SVX: {cmd}: {exc}", "warn")
        return False


def _svx_saved_rows():
    try:
        text = open(ASL_DVS_CONF, encoding="utf-8", errors="replace").read()
    except OSError:
        return []
    rows, section = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and "]" in line:
            section = line[1:line.index("]")].strip().upper()
            continue
        if section != "SVX" or ("=" in line and "|" not in line):
            continue
        parts = line.split("|")
        if len(parts) >= 2:
            name, tg = parts[0].strip(), parts[1].strip()
            if name and tg.isdigit() and 0 < int(tg) < SVX_TG_MAX:
                rows.append((name[:24], str(int(tg))))
    return rows[:50]


_svx_linked = {"node": "", "bridge": ""}


def _svx_link_bridge(node):
    bridge = bridge_nodes(0).get("svx", "")
    if not node or not bridge:
        return "", ""
    ok, links = rpt_links(node, max_age=0)
    if not ok:
        return "", NO_LINK_LIST
    if any(l["node"] == bridge for l in links):
        return "", ""
    if not _tune_lock.acquire(timeout=1.0):
        return "", _busy()["error"]
    try:
        ok, out = ilink(node, 3, bridge)
    finally:
        _tune_lock.release()
    if not ok:
        return "", f"Asterisk refused to link SvxLink bridge node {bridge}: {out.strip()[:160] or 'no answer'}"
    _svx_linked.update(node=node, bridge=bridge)
    _lstats_invalidate()
    log_event(f"SVX: linked bridge node {bridge} to node {node}", "ok")
    return bridge, ""


def svx_connect(f, node=None):
    tg = str(f.get("num", ""))
    if not _svx_ready():
        return {"ok": False, "error": f"SvxLink has no control device ({SVX_CTRL_PTY}). Start SvxLink from the Services tab."}
    linked, err = _svx_link_bridge(node)
    if err:
        return {"ok": False, "error": err}
    if not _svx_send(f"91{tg}#"):
        return {"ok": False, "error": "Could not send the talkgroup to SvxLink. Check that svxlink-usrp is running."}
    _svx_cache["t"] = -1e9
    log_event(f"SVX: tuned talkgroup {tg}", "ok")
    return {"ok": True, "message": f"SvxLink tuned to talkgroup {tg}." + (f" Bridge node {linked} linked." if linked else "")}


def svx_release(node=None):
    if _svx_ready():
        _svx_send("910#")
        _svx_send("9#")
    _svx_cache["t"] = -1e9
    log_event("SVX: released the talkgroup", "info")
    bridge, own = _svx_linked["bridge"], _svx_linked["node"]
    _svx_linked.update(node="", bridge="")
    if bridge and node and own == node and _linked(node, bridge):
        drop_link(node, bridge)
        _lstats_invalidate()
        log_event(f"SVX: unlinked bridge node {bridge}", "info")
        return {"ok": True, "message": f"SvxLink talkgroup released. Bridge node {bridge} unlinked."}
    return {"ok": True, "message": "SvxLink talkgroup released."}


def svx_text():
    if not _svc_active(SVX_SERVICE):
        return "SvxLink stopped"
    ev = svx_log_state(SVX_LOG)
    if ev is None:
        return "talkgroup unknown"
    if not ev["state"]:
        return "talkgroup unknown"
    if ev["state"] != "connected":
        return "reflector not connected"
    if not ev["link"]:
        return "reflector link off"
    if ev["tg"] and ev["tg"] != "0":
        return "TG " + ev["tg"]
    return "no talkgroup"


_svx_cache = {"t": -1e9, "v": ""}


def svx_now():
    now = time.monotonic()
    if now - _svx_cache["t"] < SVX_TTL_SEC or WARM.stale_ok(_svx_cache["t"]):
        return _svx_cache["v"]
    text = svx_text()
    _svx_cache.update(t=now, v=text)
    return text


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


def _zello_saved_rows():
    try:
        with open(ASL_DVS_CONF, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return []
    rows, section = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and "]" in line:
            section = line[1:line.index("]")].strip().upper()
            continue
        if section != "ZELLO" or "|" not in line:
            continue
        name, _, chan = line.partition("|")
        chan = chan.strip()
        if chan and len(chan) <= ZELLO_CHAN_MAX and not _ZELLO_CHAN_BAD.search(chan):
            rows.append(((name.strip() or chan)[:24], chan))
    return rows[:50]


def _zello_sd_quote(value):
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'


def _zello_set_channel(chan):
    try:
        with open(ZELLO_OVERRIDE, "r", encoding="utf-8", errors="replace") as fh:
            old = fh.read()
    except OSError:
        return "The Zello bridge is not set up. Set it up on 44helper's Zello tab first."
    out = []
    for raw in old.splitlines():
        line = raw.strip()
        if line.lower().startswith("environment="):
            words = [w for w in _zello_env_words(line.split("=", 1)[1]) if "=" in w]
            if any(w.split("=", 1)[0] == "ZELLO_CHANNEL" for w in words):
                rest = [w for w in words if w.split("=", 1)[0] != "ZELLO_CHANNEL"]
                if rest:
                    out.append("Environment=" + " ".join(_zello_sd_quote(w) for w in rest))
                continue
        out.append(raw.rstrip())
    idx = next((i for i, x in enumerate(out) if x.strip().lower() == "[service]"), None)
    line = "Environment=ZELLO_CHANNEL=" + _zello_sd_quote(chan)
    if idx is None:
        out += ["[Service]", line]
    else:
        end = next((i for i in range(idx + 1, len(out)) if out[i].strip().startswith("[")), len(out))
        out.insert(end, line)
    try:
        _atomic_write(ZELLO_OVERRIDE, "\n".join(out).rstrip("\n") + "\n", 0o600)
    except OSError as exc:
        return f"Could not write the Zello bridge settings: {exc}"
    _systemctl("daemon-reload", timeout=30)
    res = _systemctl("restart", ZELLO_SERVICE, timeout=60)
    if res.returncode != 0:
        return "The channel was saved, but asl-zello-bridge did not restart: " + ((res.stderr or res.stdout or "").strip()[:160] or "no answer")
    return ""


_zello_linked = {"node": "", "bridge": ""}


def _zello_link_bridge(node):
    bridge = bridge_nodes(0).get("zello", "")
    if not node or not bridge:
        return "", ""
    ok, links = rpt_links(node, max_age=0)
    if not ok:
        return "", NO_LINK_LIST
    if any(l["node"] == bridge for l in links):
        return "", ""
    if not _tune_lock.acquire(timeout=1.0):
        return "", _busy()["error"]
    try:
        ok, out = ilink(node, 3, bridge)
    finally:
        _tune_lock.release()
    if not ok:
        return "", f"Asterisk refused to link Zello bridge node {bridge}: {out.strip()[:160] or 'no answer'}"
    _zello_linked.update(node=node, bridge=bridge)
    _lstats_invalidate()
    log_event(f"Zello: linked bridge node {bridge} to node {node}", "ok")
    return bridge, ""


def zello_connect(f, node=None):
    chan = str(f.get("num", ""))
    if not os.path.isfile(ZELLO_OVERRIDE):
        return {"ok": False, "error": "The Zello bridge is not set up. Set it up on 44helper's Zello tab first."}
    moved = _zello_env().get("ZELLO_CHANNEL", "") != chan
    if moved or not _svc_active(ZELLO_SERVICE):
        err = _zello_set_channel(chan)
        if err:
            return {"ok": False, "error": err}
        log_event(f"Zello: bridge {'moved to' if moved else 'started on'} channel {chan}", "ok")
    linked, err = _zello_link_bridge(node)
    if err:
        return {"ok": False, "error": err}
    _zello_cache["t"] = -1e9
    return {"ok": True, "message": f"Zello bridge on channel {chan}" + (" (restarting, it logs in again in a few seconds)." if moved else ".")
            + (f" Bridge node {linked} linked." if linked else "")}


def zello_release(node=None):
    _zello_cache["t"] = -1e9
    bridge = bridge_nodes(0).get("zello", "") or _zello_linked["bridge"]
    _zello_linked.update(node="", bridge="")
    if bridge and node and _linked(node, bridge):
        drop_link(node, bridge)
        _lstats_invalidate()
        log_event(f"Zello: unlinked bridge node {bridge}", "info")
        return {"ok": True, "message": f"Zello bridge node {bridge} unlinked. The bridge stays on its channel."}
    return {"ok": True, "message": "The Zello bridge node is not linked."}


def zello_text():
    if not _svc_active(ZELLO_SERVICE):
        return "bridge stopped"
    env = _zello_env()
    chan = env.get("ZELLO_CHANNEL", "") or "no channel"
    st = zello_bridge_state(env.get("HEALTH_PORT", ""), 200)
    if st["last_error"]:
        return f"{chan} · {st['last_error'].lower()}"
    if not st["journal_ok"]:
        return chan
    if not st["authenticated"]:
        return f"{chan} · logging in"
    if not st["channel_ready"]:
        return f"{chan} · not ready"
    if st["currently_keyed"] and st["keyed_by"]:
        return f"{chan} · {st['keyed_by']}"
    return chan


_zello_cache = {"t": -1e9, "v": ""}


def zello_now():
    now = time.monotonic()
    if now - _zello_cache["t"] < ZELLO_TTL_SEC or WARM.stale_ok(_zello_cache["t"]):
        return _zello_cache["v"]
    text = zello_text()
    _zello_cache.update(t=now, v=text)
    return text


def _bridge_tune(n, nc, dvs, m17_now, dig, m17):
    if nc:
        if n == m17 and m17_now:
            return "M17", m17_now
        if n == dig and dvs.get("fav"):
            return str(dvs.get("page", "") or ""), _dvs_label(dvs)
        return "", ""
    if _solo["target"] and _solo["bridge"] == n:
        return _solo["mode"], _solo["name"]
    return "", ""


def live_link(links, links_ok, nc, favs, unsure=False):
    if not links_ok:
        return {"state": "unreachable", "mode": "", "label": "", "tag": ""}
    if not links:
        return {"state": "none", "mode": "", "label": "", "tag": ""}
    bridges = bridge_nodes(5.0)
    dig, m17, svx = bridges.get("digital", ""), bridges.get("m17", ""), bridges.get("svx", "")
    zello = bridges.get("zello", "")
    linked = {l["node"] for l in links}
    linked_bridge = bool(linked & {dig, m17, svx, zello} - {""})
    dvs = (nc_dvs_current() or {}) if nc and dig in linked else {}
    m17_now = m17_current() if nc and m17 in linked else ""
    infra = {TX_NODE, dig, m17, svx, zello} - {""}

    bridge = None
    for l in links:
        if svx and l["node"] == svx:
            bridge = ("SVX", svx_now(), "linking" if str(l.get("state", "")).upper().startswith("CONN") else "connected")
            break
        if zello and l["node"] == zello:
            bridge = ("ZELLO", zello_now(), "linking" if str(l.get("state", "")).upper().startswith("CONN") else "connected")
            break
        if l["node"] in (dig, m17):
            mode, label = _bridge_tune(l["node"], nc, dvs, m17_now, dig, m17)
            if label:
                m = MODE_LABEL.get(mode, mode).upper()
                text = label[len(m):].strip() if label.upper().split()[:1] == [m] else label
                if unsure:
                    text += " ?"
                bridge = (m, text, "linking" if str(l.get("state", "")).upper().startswith("CONN") else "connected")
                break

    asl = [l for l in links if l["node"] not in infra]
    if asl:
        num = asl[0]["node"]
        fav = next((f for f in favs if fav_target(f) == num), None)
        name = (fav or {}).get("label") or astdb_name(num) or f"Node {num}"
        mode = ((fav or {}).get("mode") or "ASL").upper()
        mode = {"ECHOLINK": "ECHO"}.get(mode, mode)
        state = "linking" if str(asl[0].get("state", "")).upper().startswith("CONN") else "connected"
        tag = f"{bridge[0]} {bridge[1]}" if bridge else ""
        return {"state": state, "mode": mode, "label": name, "tag": tag}
    if bridge:
        return {"state": bridge[2], "mode": bridge[0], "label": bridge[1], "tag": ""}
    if linked_bridge:
        return {"state": "idle", "mode": "", "label": "Bridge linked, nothing tuned", "tag": ""}
    return {"state": "noasl", "mode": "", "label": "No ASL node linked", "tag": ""}


def _default_tune_mode(nc):
    if nc:
        page = str((nc_dvs_current() or {}).get("page", "") or "")
        if page:
            return page
    return _solo["mode"] or ""


def tune_state_now(nc):
    if not nc:
        return solo_tune_state()
    d = nc_dvs_current() or {}
    v = d.get("m17_state") if m17_current() else d.get("state") if d.get("fav") else ""
    return v if v in TUNE_STATES else ""


def tuned_now(nc):
    if not nc:
        return _solo["name"] if _solo["target"] else ""
    m17 = m17_current()
    return " · ".join(x for x in (tuned_text(nc_dvs_current()), f"M17 {m17}" if m17 else "") if x)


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


_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
WS_MAX_PAYLOAD = 65536


class WebSocket:
    def __init__(self, handler):
        self.r = handler.rfile
        self.w = handler.wfile
        self.lock = threading.Lock()
        self.closed = False
        self.close_code = 0

    def _read(self, n):
        data = self.r.read(n)
        if data is None or len(data) < n:
            raise EOFError("closed")
        return data

    def recv(self):
        msg = bytearray()
        msg_op = None
        while True:
            b1, b2 = self._read(2)
            fin, op = b1 & 0x80, b1 & 0x0F
            masked, n = b2 & 0x80, b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            if n > WS_MAX_PAYLOAD or not masked:
                self.close_code = 1009 if n > WS_MAX_PAYLOAD else 1002
                raise EOFError("bad frame")
            mask = self._read(4)
            raw = self._read(n)
            if n:
                key = (mask * (n // 4 + 1))[:n]
                payload = (int.from_bytes(raw, "little") ^ int.from_bytes(key, "little")).to_bytes(n, "little")
            else:
                payload = b""
            if op >= 8:
                if op == 9:
                    self.send(10, bytes(payload))
                    continue
                if op == 10:
                    continue
                return op, bytes(payload)
            if op != 0:
                msg_op = op
            msg += payload
            if len(msg) > WS_MAX_PAYLOAD:
                self.close_code = 1009
                raise EOFError("message too big")
            if fin:
                return msg_op, bytes(msg)

    def send(self, op, payload=b""):
        n = len(payload)
        if n < 126:
            head = struct.pack(">BB", 0x80 | op, n)
        elif n < 65536:
            head = struct.pack(">BBH", 0x80 | op, 126, n)
        else:
            head = struct.pack(">BBQ", 0x80 | op, 127, n)
        with self.lock:
            if self.closed:
                return
            try:
                self.w.write(head + payload)
                self.w.flush()
            except OSError:
                self.closed = True

    def send_json(self, obj):
        self.send(1, json.dumps(obj).encode("utf-8"))


PHONE_TONE_TYPES = ("sip", "sip_ip", "hoip", "awire", "iax2")
PHONE_STATUS_TTL = 5.0
PHONE_HOLD_MAX_SEC = 5.0
PHONE_QUEUE_MAX = 300
_phone_cache = {"t": -PHONE_STATUS_TTL, "v": None, "busy": False}
_phone_cache_lock = threading.Lock()


def _phone_fetch():
    r = dash_call({"action": "phone-status"}, timeout=3)
    v = {"supported": None, "state": "", "net": "", "type": "", "type_label": "", "node": "", "active": False, "error": ""}
    if r is None:
        v["error"] = "Node Controller is not running"
    elif not r["ok"]:
        if "Unknown local action" in r["error"]:
            v["supported"] = False
            v["error"] = "Node Controller is too old for phone tones (9.3.104-pi02w / 9.3.99 or later)"
        else:
            v["error"] = r["error"]
    else:
        try:
            d = json.loads(r["message"])
        except ValueError:
            d = None
        if isinstance(d, dict):
            v["supported"] = True
            for k in ("state", "net", "type", "type_label", "node"):
                v[k] = _CALL_TRIM.sub(" ", str(d.get(k, "")))[:40]
            v["active"] = v["state"] == "in_call" and v["type"] in PHONE_TONE_TYPES
        else:
            v["error"] = "Node Controller sent a phone status Node Talker can't read"
    with _phone_cache_lock:
        _phone_cache.update(t=time.monotonic(), v=dict(v), busy=False)
    return v


def phone_status_now():
    return _phone_fetch()


def phone_status_cached():
    with _phone_cache_lock:
        v = _phone_cache["v"]
        stale = time.monotonic() - _phone_cache["t"] > PHONE_STATUS_TTL
        start = stale and not _phone_cache["busy"]
        if start:
            _phone_cache["busy"] = True
    if start:
        threading.Thread(target=_phone_fetch, name="phone-status", daemon=True).start()
    return dict(v) if v else None


class PhonePatch:
    def __init__(self):
        self.q = queue.Queue()
        self.opened = {}
        self.thread = None
        self.lock = threading.Lock()

    def _ensure(self):
        with self.lock:
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._run, name="phone-tones", daemon=True)
                self.thread.start()

    def open(self, sid, owner):
        self._ensure()
        self.q.put(("open", sid, owner))

    def close(self, sid):
        self._ensure()
        self.q.put(("close", sid, None))

    def _tell(self, owner, ok, text):
        if owner is not None:
            try:
                owner.send_json({"ev": "phone", "ok": ok, "text": text})
            except (OSError, AttributeError):
                pass

    def _run(self):
        while True:
            what, sid, owner = self.q.get()
            try:
                if what == "open":
                    self._open(sid, owner)
                else:
                    self._close(sid)
            except Exception as exc:
                log_event(f"Phone tones: {exc}", "warn")
                TALKER.phone_release(sid, False)

    def _open(self, sid, owner):
        st = phone_status_now()
        if not st["active"]:
            TALKER.phone_release(sid, False)
            return
        code = _cfg_get("phone_open")
        r = dash_call({"action": "phone-tones", "tones": code}, timeout=12)
        ok = bool(r and r["ok"])
        name = st["net"] or st["type_label"] or "the phone network"
        self.opened[sid] = ok
        while len(self.opened) > 20:
            self.opened.pop(next(iter(self.opened)))
        TALKER.phone_release(sid, ok)
        if ok:
            log_event(f"Phone: sent {code} on the call ({name}) before transmitting", "ok")
            self._tell(owner, True, f"Phone call on {name}: sent {code} to open the far end.")
        else:
            why = (r or {}).get("error") or "Node Controller did not answer"
            log_event(f"Phone: could not send {code} ({why}); transmitting anyway", "warn")
            self._tell(owner, False, f"Phone call on {name}: could not send {code} ({why}). Transmitting anyway.")

    def _close(self, sid):
        if not self.opened.pop(sid, False):
            return
        code = _cfg_get("phone_close")
        r = dash_call({"action": "phone-tones", "tones": code}, timeout=12)
        if r and r["ok"]:
            log_event(f"Phone: sent {code} on the call after transmitting", "ok")
        else:
            log_event(f"Phone: could not send {code} after transmitting ({(r or {}).get('error') or 'Node Controller did not answer'})", "warn")


QK_LEAD_SEC = 2.0
QK_TAIL_SEC = 2.0


class Talker:
    def __init__(self):
        self.lock = threading.Lock()
        self.owner = None
        self.who = ""
        self.keyed = False
        self.sending = False
        self.releasing = False
        self.start = 0.0
        self.last_rx = 0.0
        self.q = deque()
        self.buf = bytearray()
        self.seq = 0
        self.sock = None
        self.send_lock = threading.Lock()
        self.beat = time.monotonic()
        self.last_unkey = 0.0
        self.peak = -120.0
        self.last_peak = None
        self.gaps = 0
        self.last_gaps = None
        self.primed_once = False
        self.key_at = None
        self.first_at = None
        self.last_frame = None
        self.after_gap = False
        self.phone_sid = 0
        self.phone_session = False
        self.phone_until = None
        self.lead_sec = 0.0
        self.tail_sec = 0.0
        self.lead_until = None
        self.tail_until = None

    def phone_release(self, sid, opened):
        with self.lock:
            if not self.keyed or self.phone_sid != sid:
                return
            self.phone_until = time.monotonic() + (_cfg_get("phone_lead_ms") / 1000.0 if opened else 0.0)
            if not opened:
                self.phone_session = False
            else:
                self.lead_sec = self.tail_sec = 0.0
                self.lead_until = None

    def _phone_holding(self, now):
        return (self.phone_session and (self.phone_until is None or now < self.phone_until)
                and now - self.key_at < PHONE_HOLD_MAX_SEC)

    def _socket(self):
        if self.sock is None:
            self.sock = udp_socket()
        return self.sock

    def _packet(self, payload, keyup):
        with self.send_lock:
            self.seq = (self.seq + 1) & 0x7FFFFFFF
            head = USRP_HEADER.pack(b"USRP", self.seq, 0, 1 if keyup else 0, 0, 0, 0, 0)
            packet = head + payload
            sock = self._socket()
            try:
                sock.sendto(packet, ("127.0.0.1", TX_USRP_SEND))
            except OSError:
                pass
            try:
                sock.sendto(packet, ("127.0.0.1", RECORDER_FWD_PORT))
            except OSError:
                pass

    def state(self):
        with self.lock:
            return {"keyed": self.keyed, "who": self.who if self.keyed else "",
                    "secs": round(time.monotonic() - self.start, 1) if self.keyed else 0,
                    "tot": _cfg_get("tot_sec"), "peak_db": round(self.peak, 1) if self.keyed else None,
                    "last_peak_db": self.last_peak, "gaps": self.gaps if self.keyed else None,
                    "last_gaps": self.last_gaps}

    def key(self, owner, who, phone=True, lead=0.0, tail=0.0):
        if PTT_LOCK["on"]:
            return False, "locked"
        st = tx_state()
        if not st["ready"]:
            return False, "not-ready"
        if st["linked"] is False:
            return False, "not-linked"
        KEYED.wake(time.monotonic())
        if (_cfg_get("busy_lockout") and HUB.audio_active()
                and time.monotonic() - self.last_unkey > TX_BUSY_GRACE_SEC):
            with self.lock:
                mine = self.keyed and self.owner is owner
            if not mine:
                return False, "busy"
        with self.lock:
            if PTT_LOCK["on"]:
                return False, "locked"
            if self.keyed and self.owner is not owner:
                return False, "in-use"
            now = time.monotonic()
            self.owner, self.who = owner, who
            self.keyed, self.sending, self.releasing = True, False, False
            self.start = self.last_rx = now
            self.key_at, self.first_at = now, None
            self.q.clear()
            self.buf = bytearray()
            self.peak = -120.0
            self.gaps = 0
            self.primed_once = False
            self.last_frame = None
            self.after_gap = False
            self.phone_sid += 1
            sid = self.phone_sid
            self.phone_session = bool(phone and _cfg_get("phone_tones"))
            self.phone_until = None
            self.lead_sec, self.tail_sec = max(0.0, float(lead)), max(0.0, float(tail))
            self.lead_until = now + self.lead_sec if self.lead_sec else None
            self.tail_until = None
        log_event(f"TX: {who} keyed node {TX_NODE}", "ok")
        if self.phone_session:
            PHONE.open(sid, owner)
        return True, ""

    def audio(self, owner, data):
        with self.lock:
            if not self.keyed or self.owner is not owner or self.releasing:
                return
            self.last_rx = time.monotonic()
            if self.lead_until is not None and self.last_rx < self.lead_until:
                self.buf = bytearray()
                return
            self.buf += data
            gain = tune_value("tx_gain_db")
            while len(self.buf) >= FRAME_BYTES:
                fr = apply_gain(bytes(self.buf[:FRAME_BYTES]), gain)
                del self.buf[:FRAME_BYTES]
                self.peak = max(self.peak, peak_db(fr))
                self.q.append(fr)
            cap = PHONE_QUEUE_MAX if self.phone_session else TX_QUEUE_MAX
            while len(self.q) > cap:
                self.q.popleft()

    def stop_for_lock(self):
        with self.lock:
            busy = self.keyed
        if busy:
            self._unkey("locked")

    def release(self, owner):
        with self.lock:
            if self.keyed and self.owner is owner:
                self.releasing = True

    def drop(self, owner):
        with self.lock:
            mine = self.keyed and self.owner is owner
        if mine:
            self._unkey("closed")

    def _unkey(self, why):
        with self.lock:
            if not self.keyed:
                return
            owner, who = self.owner, self.who
            secs = time.monotonic() - self.start
            audio_ms = (max(0, round((self.first_at - self.key_at - self.lead_sec) * 1000))
                        if (self.first_at and self.key_at) else None)
            self.keyed = self.sending = self.releasing = False
            self.lead_until = self.tail_until = None
            self.owner = None
            self.q.clear()
            self.last_unkey = time.monotonic()
            self.last_peak = round(self.peak, 1)
            self.last_gaps = self.gaps
            gaps = self.gaps
            sid = self.phone_sid
            phone = self.phone_session
            self.phone_session = False
        for _ in range(3):
            self._packet(PCM_SILENCE, False)
        if phone:
            PHONE.close(sid)
        log_event(f"TX: {who} unkeyed after {secs:.1f} s ({why})" + (f", {gaps} audio gap(s)" if gaps else ""),
                  "warn" if why in ("timeout", "deadman") or gaps else "ok")
        if owner is not None:
            owner.send_json({"ev": "unkeyed", "why": why, "secs": round(secs, 1), "audio_ms": audio_ms})

    def pacer_loop(self):
        def step():
            self.beat = time.monotonic()
            self._tick()

        paced_loop(step, "TX pacer")

    def _released(self, now):
        if self.tail_sec > 0:
            self.tail_until = now + self.tail_sec
            self.sending = False
            return None
        return "release"

    def _tick(self):
        now = time.monotonic()
        why = None
        frame = None
        real = False
        with self.lock:
            if not self.keyed:
                return
            target = max(2, tune_value("tx_buffer_ms") // 20)
            holding = self._phone_holding(now)
            if now - self.start > _cfg_get("tot_sec"):
                why = "timeout"
            elif self.tail_until is not None:
                if now >= self.tail_until:
                    why = "release"
                else:
                    frame = PCM_SILENCE
            elif self.lead_until is not None and now < self.lead_until:
                if self.releasing:
                    why = "release"
                elif now - self.last_rx > TX_DEADMAN_SEC:
                    why = "deadman"
                elif not holding:
                    frame = PCM_SILENCE
            elif not self.sending:
                if holding:
                    pass
                elif (len(self.q) >= target or (self.releasing and self.q)
                        or (not self.primed_once and now - (self.lead_until or self.start) > target * FRAME_SEC + 0.3)):
                    self.sending = True
                    self.primed_once = True
                elif self.primed_once or self.lead_sec:
                    frame = PCM_SILENCE
                if self.releasing and not self.q:
                    why = self._released(now)
                    if why is None:
                        frame = PCM_SILENCE
                elif now - self.last_rx > TX_DEADMAN_SEC:
                    why = "deadman"
            if why is None and self.sending:
                if self.q:
                    real = True
                    frame = self.q.popleft()
                    if self.after_gap:
                        frame = fade_in(frame)
                        self.after_gap = False
                    if self.releasing and not self.q:
                        frame = fade_out(frame)
                    self.last_frame = frame
                elif self.releasing:
                    why = self._released(now)
                    if why is None:
                        frame = PCM_SILENCE
                elif now - self.last_rx > TX_DEADMAN_SEC:
                    why = "deadman"
                else:

                    self.gaps += 1
                    self.sending = False
                    self.after_gap = True
                    frame = fade_out(self.last_frame) if self.last_frame else PCM_SILENCE
                    self.last_frame = None
        if why:
            self._unkey(why)
        elif frame is not None:
            with self.lock:
                if self.first_at is None and (real or not self.lead_sec):
                    self.first_at = now
            self._packet(frame, True)


TALKER = Talker()
PHONE = PhonePatch()


SPEAK_BYTES_PER_SEC = 16000
SPEAK_MAX_BYTES = 600 * SPEAK_BYTES_PER_SEC
SPEAK_LOCK = threading.Lock()
SPEAK = {"clip": None}
_SPEAK_REFUSED = {
    "locked": "PTT is locked on Node Talker.",
    "not-ready": "Node Talker's transmit node is not set up (see its TX card).",
    "not-linked": "Node Talker's transmit node is not linked.",
    "busy": "The channel is busy.",
    "in-use": "Someone is already transmitting.",
}


class SpeakClip:
    def __init__(self, audio):
        self.audio = audio
        self.ended = threading.Event()

    def send_json(self, obj):
        if obj.get("ev") == "unkeyed":
            self.ended.set()

    def feed(self):
        lead = min(tune_value("tx_buffer_ms") / 1000.0 + 0.1, 0.8)
        start = time.monotonic()
        try:
            for n in range(len(self.audio) // FRAME_BYTES):
                delay = start + n * FRAME_SEC - lead - time.monotonic()
                if delay > 0 and self.ended.wait(delay):
                    break
                if self.ended.is_set():
                    break
                TALKER.audio(self, self.audio[n * FRAME_BYTES:(n + 1) * FRAME_BYTES])
        finally:
            TALKER.release(self)


def speak_start(audio):
    secs = len(audio) / SPEAK_BYTES_PER_SEC
    tot = _cfg_get("tot_sec")
    if len(audio) < FRAME_BYTES:
        return {"ok": False, "error": "No audio to send."}
    if secs > tot - 2:
        return {"ok": False, "error": f"The clip is {secs:.0f} s; Node Talker's transmit time-out is {tot} s."}
    audio = audio + bytes(-len(audio) % FRAME_BYTES)
    with SPEAK_LOCK:
        cur = SPEAK["clip"]
        if cur is not None and not cur.ended.is_set() and TALKER.owner is cur:
            return {"ok": False, "error": "A clip is already being sent."}
        clip = SpeakClip(audio)
        ok, why = TALKER.key(clip, "Pi-Piper", phone=False)
        if not ok:
            return {"ok": False, "error": _SPEAK_REFUSED.get(why, why)}
        SPEAK["clip"] = clip
    threading.Thread(target=clip.feed, daemon=True).start()
    return {"ok": True, "message": f"Transmitting {secs:.1f} s on node {TX_NODE}.", "seconds": round(secs, 1)}


def speak_stop():
    with SPEAK_LOCK:
        clip = SPEAK["clip"]
    if clip is not None:
        clip.ended.set()
        TALKER.drop(clip)
    return {"ok": True, "message": "Stopped."}


def ptt_lock_state():
    with PTT_LOCK_LOCK:
        return {"locked": PTT_LOCK["on"], "since": PTT_LOCK["since"]}


def _talk_send(ws, obj):
    try:
        ws.send_json(obj)
    except (OSError, ValueError):
        pass


def ptt_lock_set(body):
    if not isinstance(body, dict) or not isinstance(body.get("locked"), bool):
        raise ValueError("locked must be true or false")
    on = body["locked"]
    with PTT_LOCK_LOCK:
        changed = PTT_LOCK["on"] != on
        PTT_LOCK.update(on=on, since=time.time() if on else 0.0)
        socks = list(TALK_SOCKS)
    if on:
        TALKER.stop_for_lock()
    for ws in socks:
        _talk_send(ws, {"ev": "lock", "locked": on})
    if changed:
        log_event("PPT locked: nobody can transmit until it is unlocked" if on else "PPT unlocked: transmit is allowed again",
                  "warn" if on else "ok")
    return {"ok": True, "locked": on,
            "message": "PPT is locked: nobody can transmit until it is unlocked." if on else "PPT is unlocked."}


LOAD_CPU_PCT = 90.0
LOAD_CPU_SEC = 10.0
LOAD_TEMP_C = 80.0
LOAD_MEM_FLOOR_MB = 40.0
LOAD_MEM_FRAC = 0.10


def _read_cpu_times():
    try:
        with open("/proc/stat", encoding="ascii") as fh:
            vals = [int(x) for x in fh.readline().split()[1:9]]
    except (OSError, ValueError):
        return None
    if len(vals) < 5:
        return None
    return sum(vals), vals[3] + vals[4]


def _read_mem_mb():
    found = {}
    try:
        with open("/proc/meminfo", encoding="ascii") as fh:
            for line in fh:
                key, _, rest = line.partition(":")
                if key in ("MemTotal", "MemAvailable"):
                    found[key] = int(rest.split()[0]) / 1024.0
    except (OSError, ValueError, IndexError):
        return None
    if "MemTotal" not in found or "MemAvailable" not in found:
        return None
    return found["MemTotal"], found["MemAvailable"]


class LoadGuard:
    def __init__(self):
        self.lock = threading.Lock()
        self.prev = None
        self.cpu_pct = None
        self.over_since = None
        self.cores = os.cpu_count() or 1

    def _breach(self, now, mem, pi):
        if mem:
            total, avail = mem
            floor = max(LOAD_MEM_FLOOR_MB, LOAD_MEM_FRAC * total)
            if avail < floor:
                return f"memory is down to {avail:.0f} MB free (the limit is {floor:.0f} MB)"
        if pi.get("now"):
            return "the Pi is throttling (" + ", ".join(pi["now"]) + ")"
        if pi.get("temp_c") is not None and pi["temp_c"] >= LOAD_TEMP_C:
            return f"the Pi is at {pi['temp_c']:.0f} C (the limit is {LOAD_TEMP_C:.0f} C)"
        if self.cpu_pct is not None and self.cpu_pct > LOAD_CPU_PCT:
            if self.over_since is None:
                self.over_since = now
            elif now - self.over_since >= LOAD_CPU_SEC:
                return f"the CPU has been above {LOAD_CPU_PCT:.0f} % for {LOAD_CPU_SEC:.0f} s"
        else:
            self.over_since = None
        return ""

    def sample(self):
        now = time.monotonic()
        cpu = _read_cpu_times()
        mem = _read_mem_mb()
        pi = pi_snapshot()
        with self.lock:
            if cpu and self.prev and cpu[0] > self.prev[0]:
                busy = 100.0 * (1.0 - (cpu[1] - self.prev[1]) / float(cpu[0] - self.prev[0]))
                self.cpu_pct = round(min(100.0, max(0.0, busy)), 1)
            if cpu:
                self.prev = cpu
            breach = self._breach(now, mem, pi)
            return {"cpu_pct": self.cpu_pct, "cores": self.cores,
                    "mem_total_mb": round(mem[0]) if mem else None,
                    "mem_avail_mb": round(mem[1]) if mem else None,
                    "mem_floor_mb": round(max(LOAD_MEM_FLOOR_MB, LOAD_MEM_FRAC * mem[0])) if mem else None,
                    "temp_c": pi.get("temp_c"), "cpu_limit_pct": LOAD_CPU_PCT,
                    "breach": breach}


GUARD = LoadGuard()

BALANCE_PATH = os.path.join(DATA_DIR, "nodetalker_balance.json")
BALANCE_KEYS = ("rx_agc", "rx_gain_db", "tx_gain_db", "rx_gate", "rx_hpf", "jitter_ms", "tx_buffer_ms", "tune_enabled")


def _balance_load():
    try:
        with open(BALANCE_PATH, encoding="utf-8") as fh:
            data = json.load(fh)
        settings = data["settings"]
        return {"at": float(data.get("at", 0)), "settings": {k: settings[k] for k in BALANCE_KEYS}}
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"the saved balance settings are unreadable ({exc})")


def balance_get(_body=None):
    try:
        return {"ok": True, "snapshot": _balance_load()}
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}


def balance_snapshot(_body=None):
    if os.path.exists(BALANCE_PATH):
        return {"ok": False, "error": "An earlier balance run is still open. Restore or keep its changes first."}
    with _config_lock:
        settings = {k: _config[k] for k in BALANCE_KEYS}
    try:
        _atomic_write(BALANCE_PATH, json.dumps({"at": time.time(), "settings": settings}) + "\n", 0o644)
    except OSError as exc:
        return {"ok": False, "error": f"could not save {BALANCE_PATH}: {exc}"}
    log_event("Balance run started: the current settings are saved for Restore", "ok")
    return {"ok": True, "message": "Settings saved."}


def balance_restore(_body=None):
    try:
        snap = _balance_load()
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if snap is None:
        return {"ok": True, "message": "Nothing to restore."}
    res = config_update(snap["settings"])
    if not res.get("ok"):
        return res
    _remove_quiet(BALANCE_PATH)
    log_event("Balance run restored: the original settings are back", "ok")
    return {"ok": True, "message": "Original settings put back."}


BALANCE_LEASE_SEC = 420.0
_balance_lease = {"id": "", "until": 0.0}
_balance_lease_lock = threading.Lock()


def balance_lease(body):
    pid = str(body.get("id") or "")
    if not re.fullmatch(r"[0-9A-Za-z_-]{8,40}", pid):
        raise ValueError("id must be 8 to 40 letters, digits, - or _")
    now = time.monotonic()
    with _balance_lease_lock:
        mine = _balance_lease["id"] == pid
        free = not _balance_lease["id"] or _balance_lease["until"] <= now
        if _parse_bool(body.get("release")):
            if mine:
                _balance_lease.update(id="", until=0.0)
            return {"ok": True, "owner": False}
        if mine or free:
            _balance_lease.update(id=pid, until=now + BALANCE_LEASE_SEC)
            return {"ok": True, "owner": True}
    return {"ok": True, "owner": False}


def balance_keep(_body=None):
    _remove_quiet(BALANCE_PATH)
    log_event("Balance run kept: the changed settings stay", "ok")
    return {"ok": True, "message": "Changes kept."}


RXCLIP_KEEP = 40
RXCLIP_NET_SEC = 3600
RXCLIP_NET_HOLD_SEC = 900.0
RXCLIP_MIN_BYTES = SPEAK_BYTES_PER_SEC
RXCLIP_TAIL_BYTES = SPEAK_BYTES_PER_SEC // 4
RXCLIP_CUT_BYTES = 5 * SPEAK_BYTES_PER_SEC // 2
RXCLIP_MAX_BYTES = 8 * SPEAK_BYTES_PER_SEC
RXCLIP_QUIET_LEVEL = 400
RXCLIP_QUIET_PCT = 15
RXCLIP_QUIET_FRAMES = 15
RXCLIP_GAP_SEC = 1.0
RXCLIP_WANTED_SEC = 90.0


class RxClips:
    def __init__(self):
        self.lock = threading.Lock()
        self.buf = bytearray()
        self.clips = deque()
        self.net_until = 0.0
        self.last_id = 0
        self.last_voice = 0.0
        self.started = 0.0
        self.wanted = 0.0
        self.peak = 0
        self.quiet = 0
        self.cont = False
        self.quiet_pct = RXCLIP_QUIET_PCT
        self.floor = RXCLIP_QUIET_LEVEL
        self.levels = deque(maxlen=20)

    def _meter(self, data, now):
        if len(data) != USRP_HEADER.size + FRAME_BYTES:
            return
        magic, _seq, _mem, keyup, _tg, kind, _mpx, _res = USRP_HEADER.unpack(data[:USRP_HEADER.size])
        if magic == b"USRP" and kind == 0 and keyup and not TALKER.keyed:
            self.levels.append((now, sum(map(abs, array.array("h", data[USRP_HEADER.size:]))) // (FRAME_BYTES // 2)))

    def meter(self, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            recent = [v for t, v in self.levels if now - t <= 0.3]
            talking = max((v for t, v in self.levels if now - t <= 2.0), default=0)
            peak = max(self.peak if self.buf else 0, talking)
            return {"ok": True, "keyed": bool(recent), "level": max(recent, default=0),
                    "pause": int(max(self.floor, peak * self.quiet_pct / 100))}

    def set_net(self, on):
        if on is True:
            with self.lock:
                self.net_until = time.monotonic() + RXCLIP_NET_HOLD_SEC

    def _trim(self):
        if time.monotonic() < self.net_until:
            held = sum(len(c[2]) for c in self.clips)
            while held > RXCLIP_NET_SEC * SPEAK_BYTES_PER_SEC:
                held -= len(self.clips.popleft()[2])
        else:
            while len(self.clips) > RXCLIP_KEEP:
                self.clips.popleft()

    def set_quiet(self, pct, floor=None):
        with self.lock:
            if type(pct) is int:
                self.quiet_pct = min(50, max(3, pct))
            if type(floor) is int:
                self.floor = min(3000, max(50, floor))

    def packet(self, data, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            self._meter(data, now)
            if now - self.wanted > RXCLIP_WANTED_SEC:
                self.buf = bytearray()
                self.cont = False
                return
            if len(data) < USRP_HEADER.size:
                return
            magic, _seq, _mem, keyup, _tg, kind, _mpx, _res = USRP_HEADER.unpack(data[:USRP_HEADER.size])
            if magic != b"USRP" or kind != 0:
                return
            if (self.buf or self.cont) and now - self.last_voice > RXCLIP_GAP_SEC:
                self._end()
            payload = data[USRP_HEADER.size:]
            if keyup and len(payload) == FRAME_BYTES and not TALKER.keyed:
                if not self.buf:
                    self.started = time.time()
                    self.peak = self.quiet = 0
                self.buf += payload
                self.last_voice = now
                level = sum(map(abs, array.array("h", payload))) // (FRAME_BYTES // 2)
                self.peak = max(self.peak, level)
                low = level < max(self.floor, self.peak * self.quiet_pct / 100)
                self.quiet = self.quiet + 1 if low else 0
                paused = (self.quiet >= RXCLIP_QUIET_FRAMES and self.peak >= RXCLIP_QUIET_LEVEL
                          and len(self.buf) >= RXCLIP_CUT_BYTES)
                if paused or len(self.buf) >= RXCLIP_MAX_BYTES:
                    self._cut()
                    self.cont = True
            elif not keyup:
                self._end()

    def _end(self):
        self._cut()
        self.cont = False

    def _cut(self):
        enough = len(self.buf) >= RXCLIP_MIN_BYTES
        if self.cont:
            enough = len(self.buf) >= RXCLIP_TAIL_BYTES and self.peak >= RXCLIP_QUIET_LEVEL
        if enough:
            self.last_id = max(self.last_id + 1, int(self.started * 1000))
            self.clips.append((self.last_id, self.started, bytes(self.buf)))
            self._trim()
        self.buf = bytearray()

    def next_after(self, after, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            self.wanted = now
            if (self.buf or self.cont) and now - self.last_voice > RXCLIP_GAP_SEC:
                self._end()
            for clip in self.clips:
                if clip[0] > after:
                    return clip
        return None


RXCLIPS = RxClips()


FEED_MINUTES = (5, 15, 60)
FEED_ROLL_SEC = 0.5
FEED_SKIP_SEC = 0.3
FEED_QUIET_SEC = 1.2
FEED_SPAN_SEC = 60.0
FEED_STEP_SEC = 0.25
FEED_LINK_SEC = 20.0
FEED_POINT = 40
FEED_POINT_SEC = FEED_POINT / 8000.0
FEED_LAG_POINTS = 160
FEED_WINDOW_POINTS = 1600
FEED_EDGE_POINTS = 40
FEED_CHUNK = 4000
FEED_PROBE = 2000
FEED_NEAR = 200
FEED_HOLE_FRAMES = 2
FEED_TAIL_FRAMES = 10
FEED_LOUD_DB = -45.0
FEED_SILENT_DB = -55.0
FEED_ONLY_MS = 100
FEED_SAME_CORR = 0.6
FEED_ROWS = 200
FEED_SHOWN = 50
FEED_CLIPS = 8
FEED_CLIP_SEC = 10
FEED_CLIP_KEEP_SEC = 3600.0
FEED_NAMES = {"digital": "the DVSwitch bridge", "m17": "the M17 bridge", "svx": "the SvxLink bridge", "zello": "the Zello bridge",
              "local": "a radio on this node"}


def _feed_mid(values):
    return sorted(values)[len(values) // 2] if values else None


def feed_grid(frames):
    low = [0.0] * len(frames)
    m = float("inf")
    for i in range(len(frames) - 1, -1, -1):
        m = min(m, frames[i][0] - i * FRAME_SEC)
        low[i] = m
    tail = max(0, len(frames) - FEED_TAIL_FRAMES)
    for i in range(tail, len(frames)):
        if low[i] - low[tail] < FEED_TAIL_FRAMES * FRAME_SEC:
            low[i] = low[tail]
    slots, gaps, shift, base = [], [], 0, (low[0] if low else 0.0)
    for i, frame in enumerate(frames):
        step = int((low[i] - base) / FRAME_SEC + 0.5)
        if step >= FEED_HOLE_FRAMES:
            if not frame[2]:
                gaps.append(int(round(step * FRAME_SEC * 1000)))
            shift, base = shift + step, base + step * FRAME_SEC
        slots.append(i + shift)
    return (low[0] if low else 0.0), slots, gaps


def feed_track(frames, slots):
    track = bytearray((slots[-1] + 1) * FRAME_BYTES if slots else 0)
    for (_t, pcm, _first), slot in zip(frames, slots):
        track[slot * FRAME_BYTES:(slot + 1) * FRAME_BYTES] = pcm
    return _samples(bytes(track))


def feed_points(samples, rest=0.0):
    out = []
    top = FEED_POINT * 32768.0 * 32768.0
    for i in range(0, len(samples), FEED_POINT):
        part = samples[i:i + FEED_POINT]
        e = sum(map(operator.mul, part, part))
        out.append(max(-120.0, 10.0 * math.log10(e / top)) if e else -120.0)
        if rest and i % (FEED_POINT * 256) == 0:
            time.sleep(rest)
    return out


def _feed_corr(x, y):
    n = len(x)
    sx, sy = sum(x), sum(y)
    vx = sum(map(operator.mul, x, x)) - sx * sx / n
    vy = sum(map(operator.mul, y, y)) - sy * sy / n
    if vx <= 1e-6 or vy <= 1e-6:
        return 0.0
    return (sum(map(operator.mul, x, y)) - sx * sy / n) / math.sqrt(vx * vy)


def feed_lag(main, node, skew, missing, rest=0.0):
    heard = [i for i, v in enumerate(node) if v > ACTIVE_DB]
    if not heard or max(main, default=-120.0) <= ACTIVE_DB:
        return None, 0.0
    start = heard[0] - FEED_EDGE_POINTS
    count = min(FEED_WINDOW_POINTS, heard[-1] + FEED_EDGE_POINTS - start)
    pick = operator.itemgetter(*[n for n in range(count) if (start + n) // 4 not in missing])
    known = pick([max(0.0, node[i] + 60.0) if 0 <= i < len(node) else 0.0 for i in range(start, start + count)])
    pad = [0.0] * (FEED_LAG_POINTS + FEED_EDGE_POINTS + 8 + abs(skew) + count)
    y = pad + [max(0.0, v + 60.0) for v in main] + pad

    def score(k):
        if rest:
            time.sleep(rest)
        at = len(pad) + start + skew - k
        part = y[at:at + count] if at >= 0 else []
        return _feed_corr(known, pick(part)) if len(part) == count else 0.0

    best = max((score(k), -abs(k), k) for k in range(-FEED_LAG_POINTS, FEED_LAG_POINTS + 1, 4))
    best = max([best] + [(score(k), -abs(k), k) for k in range(best[2] - 3, best[2] + 4) if k != best[2]])
    return best[2], best[0]


def _feed_match_at(a, b, at, rest):
    probe = a[FEED_CHUNK // 4:FEED_CHUNK // 4 + FEED_PROBE]
    found = []
    for s in range(-FEED_NEAR, FEED_NEAR + 1):
        i = at + s
        if i < 0 or i + len(a) > len(b):
            continue
        i += FEED_CHUNK // 4
        found.append((sum(map(operator.mul, probe, b[i:i + FEED_PROBE])), at + s))
        if rest and s % 16 == 0:
            time.sleep(rest)
    ea, best = sum(map(operator.mul, a, a)), None
    for _dot, i in sorted(found, reverse=True)[:6]:
        part = b[i:i + len(a)]
        dot, eb = sum(map(operator.mul, a, part)), sum(map(operator.mul, part, part))
        left = ea - dot * dot / eb if eb and dot > 0 else ea
        db = 60.0 if left <= ea * 1e-6 else 10.0 * math.log10(ea / left)
        best = db if best is None else max(best, db)
    return best


def feed_match(main, node, shift, points, rest=0.0):
    step = FEED_CHUNK // FEED_POINT
    chunks = []
    for i in range(0, len(points) - step + 1, step):
        part = points[i:i + step]
        chunks.append((sum(1 for v in part if v > FEED_LOUD_DB), max(part), i * FEED_POINT))
    chunks = [c for c in sorted(chunks, reverse=True)[:3] if c[0] >= step // 4]
    got = [_feed_match_at(main[at:at + FEED_CHUNK], node, at + shift, rest) for _n, _peak, at in chunks]
    return _feed_mid([db for db in got if db is not None])


def _feed_only(mine, other, shift, span):
    runs = []
    for i in range(0, len(mine) - 3, 4):
        at = i + shift
        if at < span[0] or at + 4 > span[1] or max(mine[i:i + 4]) <= FEED_LOUD_DB:
            continue
        if max(other[max(0, at - 4):max(0, at + 8)], default=-120.0) >= FEED_SILENT_DB:
            continue
        if runs and i - runs[-1][1] <= 20:
            runs[-1][1] = i + 4
            runs[-1][2] += 20
        else:
            runs.append([i, i + 4, 20])
    return [r for r in runs if r[2] >= FEED_ONLY_MS]


def _feed_where(runs, mine, other, shift):
    heard = [i for i, v in enumerate(other) if v > ACTIVE_DB]
    if not runs or not heard:
        return ""
    first, last = heard[0] - shift, heard[-1] - shift
    spots = {"start" if r[1] <= first + 8 else "end" if r[0] >= last - 8 else "middle" for r in runs}
    return spots.pop() if len(spots) == 1 else "several"


def _feed_wav(samples):
    data = samples.tobytes()
    return (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 16000, 2, 16)
            + b"data" + struct.pack("<I", len(data)) + data)


def _feed_cut(samples, at, count):
    out = array.array("h", bytes(2 * count))
    lo, hi = max(0, at), min(len(samples), at + count)
    if hi > lo:
        out[lo - at:hi - at] = samples[lo:hi]
    return out


def feed_compare(main, node, span, usual=None, rest=0.0):
    ta, sa, gaps_a = feed_grid(main)
    tb, sb, gaps_b = feed_grid(node)
    a, b = feed_track(main, sa), feed_track(node, sb)
    pa, pb = feed_points(a, rest), feed_points(b, rest)
    skew = int(round((tb - ta) / FEED_POINT_SEC)) if main and node else 0
    missing = {v for i in range(1, len(sb)) if not node[i][2] for v in range(sb[i - 1] + 1, sb[i])}
    lag, corr = feed_lag(pa, pb, skew, missing, rest) if main and node else (None, 0.0)
    same = lag is not None and corr >= FEED_SAME_CORR
    if not same:
        lag = int(round((usual or 0.0) / 1000.0 / FEED_POINT_SEC))
    shift = lag - skew
    out = {"main_ms": 5 * sum(1 for v in pa if v > ACTIVE_DB), "node_ms": 5 * sum(1 for v in pb if v > ACTIVE_DB),
           "delay_ms": int(round(lag * FEED_POINT_SEC * 1000)) if same else None, "level_db": None, "match_db": None,
           "gaps_main": gaps_a, "gaps_node": gaps_b}
    t0, t1 = span
    in_b = (int(math.ceil((t0 - tb) / FEED_POINT_SEC)), int((t1 - tb) / FEED_POINT_SEC)) if node else (-10 ** 9, 10 ** 9)
    in_a = (int(math.ceil((t0 - ta) / FEED_POINT_SEC)), int((t1 - ta) / FEED_POINT_SEC)) if main else (-10 ** 9, 10 ** 9)
    only_a, only_b = _feed_only(pa, pb, shift, in_b), _feed_only(pb, pa, -shift, in_a)
    out["only_main_ms"], out["only_node_ms"] = sum(r[2] for r in only_a), sum(r[2] for r in only_b)
    out["only_main_at"], out["only_node_at"] = _feed_where(only_a, pa, pb, shift), _feed_where(only_b, pb, pa, -shift)
    if same:
        diffs = sorted(pb[i + shift] - v for i, v in enumerate(pa)
                       if v > FEED_LOUD_DB and 0 <= i + shift < len(pb) and pb[i + shift] > FEED_LOUD_DB)
        if len(diffs) >= 20:
            out["level_db"] = round(diffs[len(diffs) // 2], 1)
        db = feed_match(a, b, shift * FEED_POINT, pa, rest)
        out["match_db"] = None if db is None else round(db, 1)
    loud = [i for i, v in enumerate(pa) if v > ACTIVE_DB]
    loud_b = [i - shift for i, v in enumerate(pb) if v > ACTIVE_DB]
    first, last = min(loud[:1] + loud_b[:1], default=0), max(loud[-1:] + loud_b[-1:], default=0)
    at = (first - 40) * FEED_POINT
    count = min(FEED_CLIP_SEC * 8000, (last - first + 80) * FEED_POINT)
    clip = {"main": _feed_wav(_feed_cut(a, at, count)), "node": _feed_wav(_feed_cut(b, at + shift * FEED_POINT, count))}
    return out, clip


def feed_who(start, end, own):
    if own:
        return {"kind": "own", "who": "Your own transmission"}
    got = local_keyups(start)
    if not got["ready"]:
        return {"kind": "unknown", "who": "Who keyed is not known (no key-up state from Asterisk)"}
    best = None
    for k in got["keyups"]:
        over = min(k["end"] or end, end) - max(k["start"], start)
        if k["start"] < end + 0.5 and (not k["end"] or k["end"] > start) and (best is None or over > best[0]):
            best = (over, k)
    if best is None:
        return {"kind": "none", "who": "No key-up (an ID, tone or announcement)"}
    k = best[1]
    who = FEED_NAMES.get(k["kind"]) or ("EchoLink " + (k["call"] or k["node"]) if k["kind"] == "echolink" else f"node {k['node']}")
    return {"kind": "key", "who": who[0].upper() + who[1:]}


def _feed_ms(ms):
    return f"{ms} ms" if ms < 1000 else f"{ms / 1000:.1f} s"


def _feed_sound(db):
    return "same sound" if db >= 25 else "small difference in sound" if db >= 12 else "different sound"


def _feed_level(db):
    return "same level" if abs(db) < 0.5 else f"{abs(db):.1f} dB {'louder' if db > 0 else 'quieter'}"


def _feed_delay(ms):
    return "no delay" if abs(ms) < 10 else f"{abs(ms)} ms {'later' if ms > 0 else 'earlier'}"


def _feed_gaps(gaps):
    return f"{len(gaps)} gap{'' if len(gaps) == 1 else 's'} ({_feed_ms(sum(gaps))})"


FEED_AT = {"start": " at the start", "end": " at the end", "middle": " in the middle", "several": "", "": ""}


def feed_row_text(r):
    if r["unlinked"]:
        return f"Node {TX_NODE} was not linked. Not counted."
    if not r["node_ms"]:
        return "Only on the main feed."
    if not r["main_ms"]:
        return f"Only on node {TX_NODE}."
    bits = []
    if r["delay_ms"] is not None:
        bits.append(_feed_delay(r["delay_ms"]))
    if r["level_db"] is not None:
        bits.append(_feed_level(r["level_db"]))
    if r["match_db"] is not None:
        bits.append(_feed_sound(r["match_db"]))
    text = "On both" + (f". Node {TX_NODE}: " + ", ".join(bits) if bits else ", but they could not be lined up") + "."
    if r["only_main_ms"]:
        text += f" {_feed_ms(r['only_main_ms'])}{FEED_AT[r['only_main_at']]} only on the main feed."
    if r["only_node_ms"]:
        text += f" {_feed_ms(r['only_node_ms'])}{FEED_AT[r['only_node_at']]} only on node {TX_NODE}."
    if r["gaps_main"]:
        text += f" Main feed: {_feed_gaps(r['gaps_main'])}."
    if r["gaps_node"]:
        text += f" Node {TX_NODE}: {_feed_gaps(r['gaps_node'])}."
    return text


def _feed_kinds(rows):
    names = (("own", "of your own"), ("none", "without a key-up (an ID, tone or announcement)"),
             ("key", "from other stations"), ("unknown", "where who keyed is not known"))
    return ", ".join(f"{sum(1 for r in rows if r['kind'] == k)} {name}" for k, name in names if any(r["kind"] == k for r in rows))


def feed_verdict(rows):
    rows = [r for r in rows if not r["unlinked"]]
    todo = []
    if not any(r["kind"] == "key" for r in rows):
        todo.append("another station talking")
    if not any(r["kind"] == "own" for r in rows):
        todo.append("a transmission of your own (Talk button)")
    if not any(r["kind"] == "none" for r in rows):
        todo.append("an ID or announcement from your node")
    if not rows:
        return {"cls": "", "head": "Nothing heard yet.", "lines": [], "todo": todo}
    only_a = [r for r in rows if not r["node_ms"]]
    only_b = [r for r in rows if not r["main_ms"]]
    both = [r for r in rows if r["node_ms"] and r["main_ms"]]
    part_a = [r for r in both if r["only_main_ms"]]
    part_b = [r for r in both if r["only_node_ms"]]
    lines = [f"On both feeds: {len(both)} of {len(rows)}."]
    if only_a:
        lines.append(f"Only on the main feed: {len(only_a)}, of which {_feed_kinds(only_a)}.")
    if part_a:
        lines.append(f"Partly missing on node {TX_NODE}: {len(part_a)} ({_feed_ms(sum(r['only_main_ms'] for r in part_a))} in all).")
    if only_b:
        lines.append(f"Only on node {TX_NODE}: {len(only_b)}, of which {_feed_kinds(only_b)}.")
    if part_b:
        lines.append(f"Partly missing on the main feed: {len(part_b)} ({_feed_ms(sum(r['only_node_ms'] for r in part_b))} in all).")
    delays = [r["delay_ms"] for r in both if r["delay_ms"] is not None]
    if delays:
        spread = f" ({min(delays)} to {max(delays)} ms)" if max(delays) - min(delays) >= 10 else ""
        lines.append(f"Delay: node {TX_NODE} is {_feed_delay(_feed_mid(delays))}{spread}.".replace("is no delay", "has no delay"))
    levels = [r["level_db"] for r in both if r["level_db"] is not None]
    if levels:
        lines.append(f"Level: node {TX_NODE} is {_feed_level(_feed_mid(levels)).replace('same level', 'at the same level')}.")
    match = _feed_mid([r["match_db"] for r in both if r["match_db"] is not None])
    if match is not None:
        lines.append(f"Sound: {_feed_sound(match)} (match {match:.0f} dB).")
    for name, key in (("Main feed", "gaps_main"), (f"Node {TX_NODE}", "gaps_node")):
        gaps = [g for r in rows for g in r[key]]
        lines.append(f"{name}: {_feed_gaps(gaps) if gaps else 'no gaps'}.")
    if only_a or part_a:
        cls, head = "warn", f"Node {TX_NODE} misses some of the audio."
    elif match is not None and match < 12:
        cls, head = "warn", f"Node {TX_NODE} has all of the audio, but it sounds different."
    elif not both:
        cls, head = "warn", f"Only node {TX_NODE} was heard; the main feed was silent."
    elif not delays:
        cls, head = "warn", "The two feeds could not be lined up."
    else:
        cls, head = "ok", f"Node {TX_NODE} has all of the audio so far."
    return {"cls": cls, "head": head, "lines": lines, "todo": todo}


class FeedCheck:
    def __init__(self):
        self.lock = threading.Lock()
        self.run_lock = threading.Lock()
        self.on = False
        self.wake = threading.Event()
        self.rows = deque(maxlen=FEED_ROWS)
        self.clips = {}
        self.minutes = 0
        self.began = 0.0
        self.ends = 0.0
        self.ended = ""
        self.linked = None
        self.last_id = 0
        self.run = 0
        self._clear()

    def _clear(self):
        self.q = (deque(), deque())
        self.part = bytearray()
        self.unkeyed = True
        self.open = None
        self.cut_at = None
        self.last = 0.0
        self.loud = self.own = 0
        self.heard = [0.0, 0.0]
        self.skip = 0.0

    def main(self, data, now):
        with self.lock:
            if not self.on:
                return
            self.part += data
            while len(self.part) >= FRAME_BYTES:
                self._add(0, now, bytes(self.part[:FRAME_BYTES]), False)
                del self.part[:FRAME_BYTES]

    def node(self, data, now):
        if len(data) < USRP_HEADER.size:
            return
        magic, _seq, _mem, keyup, _tg, kind, _mpx, _res = USRP_HEADER.unpack(data[:USRP_HEADER.size])
        if magic != b"USRP" or kind != 0:
            return
        with self.lock:
            if not self.on:
                return
            if keyup and len(data) == USRP_HEADER.size + FRAME_BYTES:
                self._add(1, now, data[USRP_HEADER.size:], self.unkeyed)
                self.unkeyed = False
            elif not keyup:
                self.unkeyed = True

    def _add(self, which, now, pcm, first):
        q = self.q[which]
        q.append((now, pcm, first))
        self.heard[which] = now
        if frame_db(pcm) > ACTIVE_DB:
            if self.open is None:
                self.open = now
            self.last = now
            self.loud += 1
            if now < self.skip:
                self.skip = float("inf")
            if TALKER.keyed or now - TALKER.last_unkey < TX_BUSY_GRACE_SEC:
                self.own += 1
            KEYED.wake(now)
        elif self.open is None:
            for old in self.q:
                while old and now - old[0][0] > FEED_ROLL_SEC:
                    old.popleft()

    def _cut(self, now, force=False):
        with self.lock:
            if self.open is None:
                return None
            quiet = now - self.last > FEED_QUIET_SEC
            if not quiet and not force and now - self.open < FEED_SPAN_SEC:
                return None
            t0 = self.open - (0.0 if self.cut_at == self.open else FEED_ROLL_SEC)
            t1 = self.last + FEED_ROLL_SEC if quiet else now
            parts = [[f for f in q if t0 <= f[0] <= t1] for q in self.q]
            for q in self.q:
                while q and q[0][0] <= t1:
                    q.popleft()
            job = {"main": parts[0], "node": parts[1], "span": (t0, t1), "start": self.open, "end": self.last,
                   "own": self.own * 2 >= self.loud, "cont": self.cut_at == self.open}
            self.open = self.cut_at = None if quiet or force else now
            if self.open is not None:
                self.last = now
            self.loud = self.own = 0
            skip, self.skip = self.skip, 0.0
        if skip == float("inf"):
            return None
        if job["cont"] and not any(frame_db(f[1]) > ACTIVE_DB for p in parts for f in p):
            return None
        return job

    def _row(self, job, rest):
        off = time.time() - time.monotonic()
        usual = _feed_mid([r["delay_ms"] for r in self.rows if r["delay_ms"] is not None])
        got, clip = feed_compare(job["main"], job["node"], job["span"], usual, rest)
        who = feed_who(job["start"] + off, job["end"] + off, job["own"])
        row = dict(got, **who, at=round(job["start"] + off, 1), secs=round(job["end"] - job["start"] + FRAME_SEC, 1),
                   cont=job["cont"], unlinked=self.linked is False)
        with self.lock:
            self.last_id += 1
            row["id"] = self.last_id
            row["text"] = feed_row_text(row)
            self.rows.append(row)
            self.clips[row["id"]] = clip
            while len(self.clips) > FEED_CLIPS:
                self.clips.pop(next(iter(self.clips)))
        return row

    def start(self, minutes):
        if minutes not in FEED_MINUTES:
            return {"ok": False, "error": "Choose 5, 15 or 60 minutes."}
        st = tx_state()
        if not st["ready"]:
            return {"ok": False, "error": f"Node {TX_NODE} is not set up yet. Add it on the TX card first."}
        if st["linked"] is False:
            return {"ok": False, "error": f"Node {TX_NODE} is not linked to node {st['main']}. Node Talker links it within 20 s; then try again."}
        if not HUB.last_rx or time.monotonic() - HUB.last_rx > 3.0:
            return {"ok": False, "error": "No audio is arriving on the main feed. Check the RX card first."}
        with self.run_lock:
            if self.on:
                return {"ok": False, "error": "A comparison is already running."}
            with self.lock:
                self._clear()
                self.rows.clear()
                self.clips.clear()
                self.minutes, self.ended, self.linked = minutes, "", st["linked"]
                self.began = time.time()
                self.ends = time.monotonic() + minutes * 60
                self.skip = time.monotonic() + FEED_SKIP_SEC
                self.run += 1
                run = self.run
                self.wake = threading.Event()
                self.on = True
            threading.Thread(target=self._loop, args=(run, self.wake), name="feed-check", daemon=True).start()
        log_event(f"Feed comparison started for {minutes} min (main feed and node {TX_NODE})", "ok")
        return dict(self.status(), message=f"Comparing for {minutes} minutes.")

    def stop(self):
        with self.run_lock:
            if not self.on:
                return {"ok": False, "error": "No comparison is running."}
            self.ended = "stopped"
            self.wake.set()
        return {"ok": True, "message": "Stopping."}

    def _loop(self, run, wake):
        link_at = time.monotonic() + FEED_LINK_SEC
        while not wake.wait(FEED_STEP_SEC) and time.monotonic() < self.ends:
            try:
                now = time.monotonic()
                if now >= link_at:
                    link_at = now + FEED_LINK_SEC
                    self.linked = tx_state(shared=True)["linked"]
                job = self._cut(now)
                if job:
                    self._row(job, 0.001)
            except Exception as exc:
                log_event(f"Feed comparison error: {exc}", "err")
        try:
            job = self._cut(time.monotonic(), force=True)
            if job:
                self._row(job, 0.001)
        except Exception as exc:
            log_event(f"Feed comparison error: {exc}", "err")
        with self.lock:
            self.on = False
            self._clear()
            self.ended = self.ended or "done"
            rows = list(self.rows)
        v = feed_verdict(rows)
        log_event(f"Feed comparison ended: {len(rows)} transmission(s). {v['head']}", "ok" if v["cls"] != "warn" else "warn")
        t = threading.Timer(FEED_CLIP_KEEP_SEC, self._drop_clips, args=(run,))
        t.daemon = True
        t.start()

    def _drop_clips(self, run):
        with self.lock:
            if self.run == run and not self.on:
                self.clips.clear()

    def clip(self, rid, feed):
        with self.lock:
            return (self.clips.get(rid) or {}).get(feed)

    def report(self, rows, v):
        if not self.began:
            return ""
        out = [f"Node Talker {VERSION} feed comparison, {datetime.fromtimestamp(self.began).strftime('%Y-%m-%d %H:%M')}, "
               f"{self.minutes} min{' (still running)' if self.on else ' (stopped early)' if self.ended == 'stopped' else ''}", v["head"]]
        out += v["lines"]
        if v["todo"]:
            out.append("Not heard: " + "; ".join(v["todo"]) + ".")
        out.append("")
        for r in rows:
            out.append(f"{datetime.fromtimestamp(r['at']).strftime('%H:%M:%S')}  {r['secs']:.1f} s  {r['who']}"
                       f"{' (continued)' if r['cont'] else ''}. {r['text']}"
                       + (f" (match {r['match_db']:.0f} dB)" if r["match_db"] is not None else ""))
        return "\n".join(out) + "\n"

    def status(self):
        now = time.monotonic()
        with self.lock:
            rows = [dict(r, clip=r["id"] in self.clips) for r in self.rows]
            on = self.on
            silent = [on and now - (h or self.ends - self.minutes * 60) > 5.0 for h in self.heard]
        v = feed_verdict(rows)
        note = ""
        if silent[0]:
            note = "The main feed has stopped arriving."
        elif on and self.linked is False:
            note = f"Node {TX_NODE} is not linked right now. Node Talker links it again within 20 s."
        return {"ok": True, "on": on, "minutes": self.minutes, "left": max(0, int(self.ends - now)) if on else 0,
                "ended": self.ended, "began": round(self.began, 1), "note": note, "node": TX_NODE, "verdict": v,
                "count": len(rows), "rows": rows[-FEED_SHOWN:][::-1], "report": self.report(rows, v)}


FEEDCHECK = FeedCheck()


def feed_action(body):
    if body.get("op") == "stop":
        return FEEDCHECK.stop()
    if body.get("op") == "start":
        minutes = body.get("minutes")
        return FEEDCHECK.start(minutes if type(minutes) is int else 0)
    return {"ok": False, "error": "Unknown request."}


def usrp_drain_loop():
    fwd = udp_socket()
    dest = ("127.0.0.1", RECORDER_FWD_PORT)
    while True:
        try:
            s = udp_socket(TX_USRP_LISTEN)
        except OSError as exc:
            log_event(f"Can't listen on 127.0.0.1:{TX_USRP_LISTEN} for node {TX_NODE}: {exc}", "warn")
            time.sleep(60)
            continue
        try:
            while True:
                data = s.recv(4096)
                RXCLIPS.packet(data)
                LISTEN.node(data, time.monotonic())
                if FEEDCHECK.on:
                    FEEDCHECK.node(data, time.monotonic())
                try:
                    fwd.sendto(data, dest)
                except OSError:
                    pass
        except OSError:
            pass
        finally:
            s.close()
        time.sleep(1)


def _tx_stanza(lines, stanzas):
    for i, s in enumerate(stanzas):
        if s["name"] == TX_NODE:
            end = stanzas[i + 1]["header"] if i + 1 < len(stanzas) else len(lines)
            return s, end
    return None, None


def _tx_note(lines, s):
    h = s["header"]
    return lines[h - 1].strip() if h > 0 else ""


def _tx_ours(lines, s):
    return _tx_note(lines, s) in TX_NOTES + (RECORDER_NOTE,)


def recorder_installed():
    return os.path.exists(RECORDER_UNIT)


def _has_line(lines, want):
    want = _squash(want)
    return any(_squash(ln.strip()) == want for ln in lines)


def _put_nodes_line(lines, nodes_line):
    new = [ln for ln in lines if not _TX_NODES_LINE_RE.match(ln)]
    _, stanzas = parse_rpt("\n".join(new))
    nodes_st = next((x for x in stanzas if x["name"].lower() == "nodes"), None)
    if nodes_st is not None:
        new.insert(nodes_st["header"] + 1, nodes_line)
    else:
        new += ["[nodes]", nodes_line, ""]
    return new


def tx_state(main=None, shared=False):
    out = {"node": TX_NODE, "main": main_node() if main is None else main, "defined": False, "ours": False, "recorder": False, "nodes_line": False,
           "ready": False, "linked": None, "rxchannel": f"USRP/127.0.0.1:{TX_USRP_LISTEN}:{TX_USRP_SEND}"}
    try:
        lines, stanzas = read_rpt(shared)
    except OSError as exc:
        out["error"] = f"Could not read {RPT_CONF}: {exc}"
        return out
    s, end = _tx_stanza(lines, stanzas)
    if s is not None:
        out["defined"] = True
        out["ours"] = _tx_ours(lines, s)
        out["recorder"] = _tx_note(lines, s) == RECORDER_NOTE
        body = _squash("\n".join(lines[s["header"]:end]))
        out["rx_ok"] = f"rxchannel={out['rxchannel']}" in body
    out["nodes_line"] = _has_line(lines, tx_nodes_line())
    out["nodes_line_other"] = not out["nodes_line"] and any(_TX_NODES_LINE_RE.match(ln) for ln in lines)
    out["ready"] = out["defined"] and out.get("rx_ok", False) and bool(out["main"]) and out["nodes_line"]
    if out["ready"]:
        ok, links = rpt_links(out["main"])
        out["linked"] = any(l["node"] == TX_NODE for l in links) if ok else None
    return out


def tx_enable():
    main = main_node()
    if not main:
        return {"ok": False, "error": "Set the node first (Send its audio here, or the Dashboard's node number)."}
    with _rpt_lock:
        lines, stanzas = read_rpt()
        s, _ = _tx_stanza(lines, stanzas)
        if s is not None:
            if _tx_ours(lines, s):
                want = tx_nodes_line()
                adopt = _tx_note(lines, s) == RECORDER_NOTE
                if _has_line(lines, want) and not adopt:
                    return {"ok": True, "changed": False, "message": f"Node {TX_NODE} is already set up."}
                new = list(lines)
                if adopt:
                    new[s["header"] - 1] = TX_NOTE
                if not _has_line(lines, want):
                    new = _put_nodes_line(new, want)
                try:
                    backup = _write_rpt(new)
                except OSError as exc:
                    return _write_failed(exc)
                if adopt:
                    log_event(f"rpt.conf: took over node {TX_NODE} from Node Recorder (backup {backup})", "ok")
                    return _changed(backup, f"Took over node {TX_NODE} from Node Recorder. It keeps recording from this node.")
                log_event(f"rpt.conf: fixed the [nodes] line for node {TX_NODE}: {want} (backup {backup})", "ok")
                return _changed(backup, f"Fixed the [nodes] line for node {TX_NODE} ({want}). Restart Asterisk.")
            return {"ok": False, "error": f"rpt.conf already has a [{TX_NODE}] node that Node Talker didn't add. Remove it or pick another node."}
        main_st = _find_stanza(stanzas, main)
        if main_st is None:
            return {"ok": False, "error": f"Node {main} is not in {RPT_CONF}."}
        tpl = f"({','.join(main_st['templates'])})" if main_st["templates"] else ""
        block = ["", TX_NOTE, f"[{TX_NODE}]{tpl}", f"rxchannel = USRP/127.0.0.1:{TX_USRP_LISTEN}:{TX_USRP_SEND}",
                 "duplex = 0", "hangtime = 0", "althangtime = 0", "holdofftelem = 1", "telemdefault = 0",
                 "nounkeyct = 1", "idrecording = |t(0,0,10,0)"]
        new = list(lines)
        while new and new[-1].strip() == "":
            new.pop()
        new += block + [""]
        try:
            backup = _write_rpt(_put_nodes_line(new, tx_nodes_line()))
        except OSError as exc:
            return _write_failed(exc)
    log_event(f"rpt.conf: added transmit node {TX_NODE} for node {main} (backup {backup})", "ok")
    return _changed(backup, f"Added node {TX_NODE}. Restart Asterisk, then Node Talker links it to node {main}."
                    + allmon_follow([TX_NODE], [], main))


def tx_unlink(why):
    main = main_node()
    if not main:
        return
    ok, links = rpt_links(main, max_age=0)
    if ok and any(l["node"] == TX_NODE for l in links):
        ilink(main, 1, TX_NODE)
        log_event(f"Unlinked node {TX_NODE} from node {main} ({why})", "ok")


def tx_hand_back():
    with _rpt_lock:
        lines, stanzas = read_rpt()
        s, _ = _tx_stanza(lines, stanzas)
        if s is None or not _tx_ours(lines, s):
            return {"ok": True, "changed": False, "message": f"Node Talker has no node {TX_NODE} in rpt.conf."}
        if _tx_note(lines, s) == RECORDER_NOTE:
            return {"ok": True, "changed": False, "message": f"Node {TX_NODE} already belongs to Node Recorder."}
        new = list(lines)
        new[s["header"] - 1] = RECORDER_NOTE
        try:
            backup = _write_rpt(new)
        except OSError as exc:
            return _write_failed(exc)
    log_event(f"rpt.conf: handed node {TX_NODE} to Node Recorder (backup {backup})", "ok")
    return _changed(backup, f"Node {TX_NODE} stays in rpt.conf for Node Recorder.")


def tx_disable():
    if recorder_installed():
        return tx_hand_back()
    tx_unlink("transmit node removed")
    with _rpt_lock:
        lines, stanzas = read_rpt()
        s, end = _tx_stanza(lines, stanzas)
        drop = set()
        if s is not None and _tx_ours(lines, s):
            drop.update(range(s["header"] - 1, end))
        for i, ln in enumerate(lines):
            if _TX_NODES_LINE_RE.match(ln):
                drop.add(i)
        if not drop:
            return {"ok": True, "changed": False, "message": f"Node Talker has no node {TX_NODE} in rpt.conf."}
        new = [ln for i, ln in enumerate(lines) if i not in drop]
        while len(new) > 1 and new[-1].strip() == "" and new[-2].strip() == "":
            new.pop()
        try:
            backup = _write_rpt(new)
        except OSError as exc:
            return _write_failed(exc)
    log_event(f"rpt.conf: removed transmit node {TX_NODE} (backup {backup})", "ok")
    return _changed(backup, f"Removed node {TX_NODE}. Restart Asterisk for it to take effect."
                    + allmon_follow([], [TX_NODE]))


def link_keeper_loop():
    last = None
    while True:
        time.sleep(20)
        try:
            st = tx_state()
            LISTEN.link(st)
            if not st["ready"] or st["linked"] is None:
                continue
            if st["linked"]:
                if last is False:
                    log_event(f"Node {TX_NODE} is linked to node {st['main']} again", "ok")
                last = True
                continue
            ok, out = ilink(st["main"], 3, TX_NODE)
            if last is not False:
                log_event(f"Node {TX_NODE} was not linked to node {st['main']}; linking it"
                          + ("" if ok else f" failed: {out.strip()[:120]}"), "warn")
            last = False
        except Exception as exc:
            log_event(f"Link keeper error: {exc}", "err")


_CSS = r"""@font-face{font-family:"Readex Pro";font-style:normal;font-weight:400;font-display:swap;src:url(data:font/woff2;base64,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) format("woff2")}
@font-face{font-family:"Readex Pro";font-style:normal;font-weight:700;font-display:swap;src:url(data:font/woff2;base64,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) format("woff2")}
:root{--bg:#0d1117;--card:#161e2e;--card2:#0d1117;--line:#2e4060;--line2:#3a5278;--text:#f0f8ff;--muted:#9fb0bf;
--soft:#c9d4de;--accent:#00ffb0;--accent-ink:#0d1117;--accent-dim:#005538;--amber:#ffd040;--amber-bg:#2a2000;--red:#ff3d5a;--red-line:#ff3d5a}
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:var(--bg);color:var(--text);font:15px/1.45 "Readex Pro",Arial,Helvetica,sans-serif}
body{display:flex;flex-direction:column;height:100vh;height:100dvh;overflow:hidden}
header{flex:none;display:flex;align-items:center;gap:10px;padding:calc(12px + env(safe-area-inset-top)) 16px 12px;border-bottom:2px solid var(--amber);background:linear-gradient(90deg,#0f1a2e,#161e2e 50%,#0f1a2e);z-index:5;box-shadow:0 2px 0 rgba(255,208,64,.25),0 6px 30px rgba(0,0,0,.7)}
header .hdr-left{display:flex;flex-direction:column;min-width:0}
header h1{font-size:1.089rem;margin:0;white-space:nowrap;color:var(--amber);letter-spacing:.1em;text-transform:uppercase;text-shadow:0 0 10px rgba(255,208,64,.9),0 0 30px rgba(255,208,64,.5),0 0 60px rgba(255,208,64,.2)}
header .hdr-pills{display:flex;flex-wrap:wrap;justify-content:flex-end;align-items:center;gap:6px;min-width:0;margin-left:auto}
header .logo-sub{font-size:.715rem;letter-spacing:.22em;text-transform:uppercase;color:var(--amber);margin-top:.1rem}

header .ver{color:var(--muted);font-size:12px}
header .sp{flex:1}
.pill{display:inline-flex;align-items:center;gap:6px;min-height:40px;padding:0 12px;border:1px solid var(--line2);border-radius:999px;color:var(--text);text-decoration:none;background:transparent;cursor:pointer;font:inherit;font-size:10.53px;white-space:nowrap}
.pill:hover{border-color:var(--accent)}
.ql-row{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:10px 0 2px}
.ql-row .ql{display:flex;align-items:center;justify-content:center;min-height:44px;padding:4px;font-size:clamp(10px,3vw,12px);letter-spacing:0;text-align:center;overflow:hidden}
.ql-row .ql.hidden{display:none}
.ql-show{flex:none;border:1px solid var(--line2);border-radius:999px;padding:6px 14px;font-size:13px;font-weight:400}
.ql{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;text-decoration:none;white-space:nowrap;color:var(--amber);border:1px solid rgba(244,192,78,.45);background:rgba(255,61,90,.15);text-shadow:0 0 8px rgba(255,208,64,.4);border-radius:4px;padding:8px 12px;cursor:pointer;transition:all .14s}
.ql:hover{filter:brightness(1.5);box-shadow:0 0 10px currentColor}
.ql:active{transform:scale(.95)}
main{flex:1;min-height:0;overflow-y:auto;-webkit-overflow-scrolling:touch;padding:14px max(16px,calc((100% - 608px) / 2)) 24px;overflow-wrap:anywhere}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin-bottom:14px}
.card h2{font-size:15px;margin:0 0 10px}
.card.fold{padding-top:4px;padding-bottom:4px}
.card.fold h2{margin:0}
.fold-btn{width:100%;min-height:44px;display:flex;align-items:center;gap:8px;padding:0;border:0;background:transparent;color:var(--text);font:inherit;font-size:15px;font-weight:700;text-align:left;cursor:pointer}
.fold-t{flex:none}
.fold-sum{flex:1;min-width:0;color:var(--muted);font-size:13px;font-weight:400;text-align:right;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fold-i{flex:none;width:14px;margin-left:auto;color:var(--muted);text-align:center}
.kc-graph{width:100%;height:120px;display:block;margin:8px 0}
.kc-row{display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:4px 0;border-top:1px solid var(--line)}
.kc-row span{flex:1;min-width:200px}
.fc-row{padding:8px 0;border-top:1px solid var(--line)}
.fc-row b{font-weight:600}
.fc-row .row{margin:6px 0 0}
.fc-row .btn{min-height:40px}
.fc-row .btn.on{border-color:var(--accent);color:var(--accent)}
#fc-lines{margin:6px 0;padding-left:20px}
.kc-actions{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}
.kc-sub{border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin-top:8px}
.kc-sub-head{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:13px;color:var(--muted)}
.fold-body{padding:6px 0 10px}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:8px 0}
button{font:inherit;color:var(--text)}
.btn{min-height:44px;padding:0 16px;border-radius:10px;border:1px solid var(--line2);background:#1b2633;cursor:pointer;font-weight:600}
.btn:hover{border-color:var(--accent)}
.btn.primary{background:var(--accent);border-color:var(--accent);color:var(--accent-ink)}
.btn.danger{background:transparent;border-color:var(--red-line);color:var(--red)}
.btn.connect{background:transparent;border-color:var(--accent-dim);color:var(--accent)}
.btn.connect:hover{border-color:#7fffd0}
.btn.disconnect{background:transparent;border-color:#6b0e20;color:var(--red)}
.btn.disconnect:hover{border-color:#ff8a9a}
.btn:disabled{opacity:.45;cursor:default}
.btn.big{min-height:56px;font-size:17px;min-width:160px}
input,select{background:var(--card2);color:var(--text);border:1px solid var(--line2);border-radius:8px;padding:8px 10px;font:inherit;min-height:40px}
input[type=number]{width:110px}
input[type=range]{accent-color:var(--accent);min-height:28px;padding:0;border:0;background:transparent}
input[type=checkbox]{accent-color:var(--accent);width:20px;height:20px;min-height:0}
label{color:var(--soft)}
.muted{color:var(--muted)}
.small{font-size:13px}
.mono{font-family:ui-monospace,Menlo,Consolas,monospace}
.big-num{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:22px;font-weight:700}
.meter{position:relative;height:12px;flex:1;min-width:140px;background:#1b2530;border-radius:6px;overflow:hidden}
.meter i{position:absolute;left:0;top:0;bottom:0;width:0;background:linear-gradient(90deg,#22c3a6,#22c3a6 70%,#e3a008 90%,#f2545b);transition:width .1s}
.dot{display:inline-block;width:11px;height:11px;border-radius:50%;background:#33404d;vertical-align:middle;margin-right:6px}
.dot.on{background:var(--accent);box-shadow:0 0 8px var(--accent)}
.dot.rx{background:var(--amber);box-shadow:0 0 8px var(--amber)}
.dot.tx{background:var(--red-line);box-shadow:0 0 8px var(--red-line)}
.dot.warn{background:#e3a008}.dot.err{background:var(--red-line)}
.msg{margin-top:8px;font-size:14px;min-height:1em;overflow-wrap:anywhere}
.msg.ok{color:var(--accent)}.msg.err{color:var(--red)}.msg.warn{color:var(--amber)}
table{width:100%;border-collapse:collapse;font-size:14px}
td,th{text-align:left;padding:6px 6px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}
table.links{font-size:calc(clamp(10.5px,3.1vw,14px) + var(--sett-font) - 15px);font-variant-numeric:tabular-nums}
#cd-links .small{font-size:calc(13px + var(--sett-font) - 15px)}
table.links td,table.links th{padding:6px 3px;white-space:nowrap;overflow-wrap:normal}
table.links td:nth-child(2){width:100%;max-width:0;overflow:hidden;text-overflow:ellipsis}
.sv-dot{width:10px;height:10px;border-radius:50%;flex:none;display:inline-block;background:#4a6a88;box-shadow:0 0 4px rgba(74,106,136,.8)}
.sv-dot.sv-on{background:var(--accent);box-shadow:0 0 8px var(--accent),0 0 16px rgba(0,255,176,.5)}
.sv-dot.sv-warn{background:var(--amber);box-shadow:0 0 8px var(--amber),0 0 12px rgba(255,208,64,.4)}
.sv-dot.sv-fail{background:var(--red);box-shadow:0 0 8px var(--red),0 0 12px rgba(255,61,90,.4)}
.sv-reg{display:flex;align-items:center;gap:10px;padding:10px 12px;border:1px solid var(--line2);border-radius:10px;background:var(--card2);margin:0 0 8px}
.sv-reg.sv-b-on{border-color:rgba(0,255,176,.5)}.sv-reg.sv-b-fail{border-color:var(--red)}.sv-reg.sv-b-warn{border-color:var(--amber)}
.sv-row{display:flex;align-items:center;gap:10px;padding:8px 0;border-top:1px solid var(--line)}
.sv-row:first-child{border-top:0}
.sv-name{flex:1;min-width:0}.sv-name b{display:block}
.sv-det{display:block;font-size:.85em;color:var(--muted);overflow-wrap:anywhere}
.sv-det.sv-bad{color:var(--red)}.sv-det.sv-warnt{color:var(--amber)}
.sv-legend{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:.85em;color:var(--muted);margin-top:8px}
.sv-legend span{display:inline-flex;align-items:center;gap:6px}
.sv-src{margin-top:8px;padding-top:8px;border-top:1px solid var(--line)}
.listen-row{flex-wrap:nowrap}
.listen-row .btn.big{min-width:112px;flex:none}
.listen-row input[type=range]{flex:1;min-width:0}
.vol-i{flex:none;width:22px;height:22px;color:var(--muted)}
th{color:var(--muted);font-weight:600;white-space:nowrap;overflow-wrap:normal}
code{background:var(--card2);border:1px solid var(--line);border-radius:4px;padding:1px 5px;font-size:12px;word-break:break-all}
#log{max-height:260px;overflow:auto;font:12px/1.5 ui-monospace,Menlo,Consolas,monospace;background:var(--card2);border:1px solid var(--line);border-radius:8px;padding:8px}
#log .err{color:var(--red)}#log .warn{color:var(--amber)}#log .ok{color:var(--accent)}
.hidden{display:none !important}
.na{opacity:.45}
.na,.na *{cursor:not-allowed}
.why{margin:4px 0 8px}
:root{--tn-gap:2px;--tn-h:40px;--tn-font:14px;--lt-font:15px;--lt-h:64px;--sett-font:15px;--sett-h:44px}
.tn-bar{display:flex;flex-wrap:wrap;gap:var(--tn-gap);align-items:center}
.tn-bar select,.tn-bar input{min-height:var(--tn-h);font-size:var(--tn-font)}
#t-mode{flex:0 0 auto;width:7rem}
#t-net{flex:0 0 auto;width:7rem}
#t-mod{flex:0 0 auto;width:4.6rem}
#t-find{flex:1 1 6rem;min-width:5rem;max-width:10rem}
#t-pick{flex:2 1 7rem;min-width:0}
.tn-bar .btn{min-height:var(--tn-h);padding:0 14px}
.btn-last{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;font-weight:700;letter-spacing:.04em;min-height:var(--tn-h);padding:0 10px;border-radius:6px;border:1px solid rgba(244,192,78,.45);background:rgba(255,208,64,.05);color:var(--amber);cursor:pointer}
.btn-last.lh-off{opacity:.4;color:var(--muted);border-color:var(--muted);background:transparent;cursor:default}
.tn-msg{margin-top:8px;font-size:13px;color:var(--muted);min-height:1em}
.tn-foot{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:10px}
#t-now{flex:1;min-width:0;overflow-wrap:anywhere;text-align:center}
.tn-bar #t-go{flex:1 1 100%;min-height:56px;font-size:17px}
.btn-pair{display:flex;gap:8px;width:100%}
.tn-bar .btn-pair>.btn{flex:1 1 0!important;width:auto!important;min-width:0}
#tab-connect{min-height:100%;display:flex;flex-direction:column}
#tab-connect .card{padding:8px 10px;margin-bottom:8px}
#tab-connect h2{font-size:14px;margin:0 0 4px}
#tab-connect .sel-card{margin-top:4px;padding:6px 8px;gap:3px}
#tab-connect .big-num{font-size:18px}
#tab-connect .btn.big{min-height:40px;font-size:14px;min-width:0}
#tab-connect .tn-bar{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--tn-gap)}
#tab-connect .tn-bar>*{width:100%!important;flex:none!important;max-width:none!important;min-width:0}
#tab-connect #t-find,#tab-connect #t-pick{grid-column:span 2}
#tab-connect .tn-pair{grid-column:1 / -1}
#tab-connect #t-go{min-height:44px;font-size:15px}
#tab-connect .tn-msg,#tab-connect .msg,#tab-connect .small{font-size:12px;margin-top:2px}
#tab-connect .tn-foot{margin-top:2px}
#cd-sys .row{justify-content:center}
#tab-connect .tn-bar .btn-last{min-height:40px}
#tab-connect #cd-tune .tn-msg{min-height:0}
#da-wrap{margin:0 0 8px}
#da-btn{width:100%;min-height:clamp(44px,8vh,64px);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1px;padding:4px 12px;border-width:2px}
#da-btn .da-t{font-size:clamp(14px,calc(1.6vh + 1vw),18px);font-weight:700;letter-spacing:.04em;line-height:1.15}
#da-btn .da-s{font-size:clamp(10px,calc(.9vh + .5vw),12px);font-weight:500;color:var(--muted);line-height:1.2;max-width:100%;overflow-wrap:anywhere}
#da-btn:disabled{opacity:.55;cursor:default}
#da-wrap .msg:empty{display:none}
#tab-listen .lpanel{padding:8px 10px}
@media (max-width:560px){#t-mode,#t-net,#t-mod{flex:1 1 40%;width:auto}#t-find{flex:1 1 100%;max-width:none}#t-pick{flex:1 1 100%}.tn-bar .btn.primary{flex:1 1 auto}}
#login-screen{display:none}
#login-screen.open{display:flex}
nav.tabs{flex:none;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));background:var(--card);border-top:1px solid var(--line);padding:4px 6px calc(8px + env(safe-area-inset-bottom));z-index:5}
nav.tabs button{background:transparent;border:1px solid var(--line2);border-bottom:0;border-radius:5px 5px 0 0;min-height:52px;text-transform:uppercase;letter-spacing:.08em;font-weight:700;color:var(--muted);font-size:13px;cursor:pointer;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px}
nav.tabs button[aria-current=page]{color:#22d4ff;border-color:#22d4ff;background:rgba(34,212,255,.12);box-shadow:0 0 10px rgba(34,212,255,.35)}
nav.tabs svg{width:22px;height:22px}
main.fit{padding-top:10px;padding-bottom:12px}
#tab-listen{min-height:100%;display:flex;flex-direction:column;font-size:var(--lt-font)}
#tab-setup{font-size:var(--sett-font)}
#tab-setup .btn{min-height:var(--sett-h)}
#tab-setup .fav-row button{min-height:40px}
.lpanel{flex:1 0 auto;display:flex;flex-direction:column;gap:8px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px}
.lpanel>*{flex:none}
.lpanel .row{margin:0}
.lpanel .msg{margin-top:0;min-height:0}
.lpanel #listen-msg:empty{display:none}
#listen-msg{display:none}
.lstat{display:flex;align-items:center;justify-content:center;gap:12px;font-size:13px;color:var(--soft);white-space:nowrap;overflow:hidden}
.lstat>span{flex:none;display:inline-flex;align-items:center}
.lstat #st-node{font-weight:700;color:var(--text)}
.lstat #st-feed-w{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis}
.lstat .dot{margin-right:4px}
.spec{flex:1 1 0;min-height:14px;display:flex;flex-direction:column;gap:4px}
.spec-box{position:relative;flex:1;min-height:0;border-radius:8px;overflow:hidden;background:#0a1016;border:1px solid var(--line)}
.spec-box canvas{position:absolute;inset:0;width:100%;height:100%;display:block}
.spec-lo{position:absolute;left:0;top:0;bottom:0;width:7.5%;background:rgba(244,192,78,.10);border-right:1px dashed rgba(244,192,78,.45);pointer-events:none}
.spec-t{position:absolute;bottom:2px;transform:translateX(-50%);font:10px ui-monospace,Menlo,Consolas,monospace;color:var(--muted);pointer-events:none}
.spec.small .spec-box,.spec.off .spec-box{display:none}
.gap-cd{position:absolute;top:0;right:0;width:25%;height:50%;display:flex;align-items:center;justify-content:center;font:700 40px ui-monospace,Menlo,Consolas,monospace;color:#fff;opacity:.25;pointer-events:none;line-height:1}
.spec-meter{display:flex;align-items:center;gap:8px}
.spec-meter.tx #st-level{color:var(--red);font-weight:700}
.spec-meter.tx .meter i{background:linear-gradient(90deg,#f2545b,#f2545b 85%,#ffb3b6)}
.chk{flex:none;padding:0 6px;border-radius:6px;background:var(--amber-bg);color:var(--amber);font:700 11px ui-monospace,Menlo,Consolas,monospace;cursor:pointer}
.sug{display:flex;gap:8px;align-items:flex-start;padding:8px 0;border-bottom:1px solid var(--line);font-size:14px}
.sug .t{flex:1}
.sug .btn{min-height:36px;padding:0 12px;font-size:13px}
.st-ok{color:var(--accent)}.st-warn{color:var(--amber)}.st-bad{color:var(--red)}
.spec-meter .meter{height:6px;min-width:0}
#ptt-card{display:flex;flex-direction:column;gap:4px;margin-bottom:2px}
.ptt-row{display:flex;gap:8px}
.ptt-row #ptt{flex:1;min-width:0}
#ptt{width:100%;height:var(--lt-h);border-radius:16px;border:3px solid var(--line2);background:#1b2633;color:var(--text);font-size:17px;font-weight:700;cursor:pointer;padding:0 20px;
touch-action:none;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none;display:flex;align-items:center;justify-content:space-between;gap:10px;overflow:hidden}
.ptt-wrap{position:relative;flex:1;min-width:0}
.ptt-wrap #ptt{padding-left:80px}
.ptt-slide{position:absolute;top:0;bottom:0;left:0;width:64px;border-radius:14px;background:var(--accent);color:#fff;display:grid;place-items:center;font-size:20px;cursor:grab;z-index:2;touch-action:none;user-select:none;-webkit-user-select:none;transition:left .15s ease,background .2s}
.ptt-slide.dragging{cursor:grabbing;transition:none}
.ptt-slide.armed{box-shadow:inset 0 0 0 3px rgba(255,255,255,.7)}
.ptt-slide.on{left:calc(100% - 64px);background:var(--red)}
.ptt-slide:focus-visible{outline:3px solid var(--text);outline-offset:2px}
#ptt-label{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#ptt.ready{border-color:var(--accent)}
#ptt.busy{border-color:var(--amber)}
#ptt.talking{background:#4a1418;border-color:var(--red-line);box-shadow:0 0 0 6px rgba(242,84,91,.15)}
.ptt-line{font-size:12px;text-align:center;min-height:16px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
#ptt-msg:not(:empty)+#ptt-info{display:none}
.ptt-line.full{display:block;-webkit-line-clamp:unset;overflow:visible;text-align:left;user-select:text;-webkit-user-select:text}
#ptt:disabled{opacity:.45;cursor:default}
#ptt-time{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:15px;color:var(--soft)}
#ptt.guard-warn{border-color:var(--amber);box-shadow:0 0 0 6px rgba(244,192,78,.18)}
#ptt.guard-warn #ptt-time{color:var(--amber);animation:guardblink 1s steps(2,start) infinite}
@keyframes guardblink{to{visibility:hidden}}
.sel-card{display:flex;flex-direction:column;gap:6px;background:var(--card2);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-top:10px}
.tag{display:inline-block;padding:2px 8px;border:1px solid var(--accent);border-radius:7px;color:#7fd8c6;font-size:12px;font-weight:700;font-family:ui-monospace,Menlo,Consolas,monospace}
#listen-btn{line-height:1.05}
#listen-btn .lb{display:inline-block;font-size:.72em;line-height:1.05}
.lk-badge{display:inline-block;padding:0 .4em;border:1px solid var(--accent);border-radius:.3em;color:#7fd8c6;font-size:1em;line-height:1.4;font-weight:700;font-family:ui-monospace,Menlo,Consolas,monospace;letter-spacing:.03em;vertical-align:baseline}
.fav-row{display:grid;grid-template-columns:110px 124px minmax(0,1fr) 44px;gap:6px;margin:6px 0}
.fav-row input,.fav-row select{min-width:0;width:100%}
.fav-row button{min-height:40px;border-radius:8px;border:1px solid var(--line2);background:transparent;color:var(--red);cursor:pointer}
@media (max-width:420px){header{gap:6px;padding:calc(10px + env(safe-area-inset-top)) 12px 10px}header .ver{display:none}.pill{padding:0 10px}}
@media (max-width:480px){.fav-row{grid-template-columns:92px 108px minmax(0,1fr) 40px}}
.fav-row .fav-net{grid-column:2/-1}
.fav-row .fav-gain{grid-column:1/-1;display:flex;gap:6px;align-items:center;font-size:.85em;opacity:.85}
.fav-row .fav-gain span{flex:1 1 auto;min-width:0}
.fav-row .fav-gain input{width:72px;min-width:0}
.net-row{display:grid;grid-template-columns:minmax(0,.8fr) minmax(0,1.3fr) minmax(0,.9fr) 44px;gap:6px;margin:6px 0}
.net-row input{min-width:0;width:100%}
.net-row .net-url{grid-column:1/-1}
.net-row button{min-height:40px;border-radius:8px;border:1px solid var(--line2);background:transparent;color:var(--red);cursor:pointer}
@media (max-width:480px){.net-row{grid-template-columns:minmax(0,1fr) minmax(0,1fr) 40px}.net-row .net-pw{grid-column:1/3}}
table.chk-t{table-layout:fixed}
table.chk-t td,table.chk-t th{padding:5px 3px;font-size:12px;white-space:normal;overflow-wrap:break-word}
table.chk-t thead th:first-child{width:40%}
table.chk-t td{font-family:ui-monospace,Menlo,Consolas,monospace}
"""

_JS = r"""const $ = (id) => document.getElementById(id);
let recBusy = null;
const REC_LOCK_IDS = ['c-connect', 'c-disc', 't-go', 't-disc', 'da-btn', 'nd-enable', 'nd-disable', 'tx-add', 'tx-remove',
  'dig-save'];
const REC_PATHS = ['/api/node/enable', '/api/node/disable', '/api/tx/enable', '/api/tx/disable', '/api/connect', '/api/disconnect',
  '/api/disconnect-links', '/api/disconnect-all', '/api/tune', '/api/tune/disconnect', '/api/digital'];
const REC_ASK_PATHS = ['/api/tune', '/api/tune/disconnect', '/api/asterisk/restart', '/api/system/reboot', '/api/system/shutdown', '/api/setup/apply', '/api/services/restart'];
let recInfo = null;
const REC_CFG_KEYS = ['port', 'udp_port', 'https', 'node'];

function recText(rec) {
  const secs = Number(rec.elapsed) || 0, end = String(rec.end || '').slice(11, 16);
  return 'A recording is in progress: ' + (rec.entry || 'Node Recorder') + ' (' + Math.floor(secs / 60) + ':' + String(secs % 60).padStart(2, '0') + ' so far'
    + (end ? ', until ' + end : '') + '). Links, the receive feed and the settings that restart Node Talker are locked until it ends, so the recording is not interrupted.';
}

function recPopup(text) {
  const dlg = document.getElementById('rec-dlg');
  if (!dlg) return;
  document.getElementById('rec-dlg-text').textContent = text;
  if (!dlg.open) dlg.showModal();
}

function recAsk(j) {
  return new Promise((res) => {
    const dlg = document.getElementById('rec-ask');
    if (!dlg || dlg.open) { res(false); return; }
    document.getElementById('rec-ask-text').textContent = j.message || j.error || '';
    const go = document.getElementById('rec-ask-go'), no = document.getElementById('rec-ask-no');
    go.textContent = j.confirm_kind === 'power' ? 'Go ahead' : 'Tune anyway';
    dlg.returnValue = '';
    dlg.onclose = () => res(dlg.returnValue === 'go');
    go.onclick = () => dlg.close('go');
    no.onclick = () => dlg.close('no');
    dlg.showModal();
  });
}

function recNoteText() {
  if (!recInfo) return '';
  const recs = recInfo.recordings || [], bs = recInfo.bridges || [], nb = recInfo.next_bridge || {};
  if (recs.length) {
    const names = recs.map((r) => (r.name || r.entry || 'Node Recorder') + (r.node ? ' on node ' + r.node : '')).join(', ');
    const hold = bs.map((x) => (x.kind === 'm17' ? 'M17' : 'digital')).join(' and ');
    return 'Recording: ' + names + '.' + (hold ? ' It holds the ' + hold + ' bridge, so tuning that bridge stops it.' : '');
  }
  if (nb.start) return 'A recording starts on the ' + (nb.kind === 'm17' ? 'M17' : 'digital') + ' bridge at ' + String(nb.start).slice(11, 16)
    + ' (' + nb.name + '). A live tune on that bridge then makes it skip.';
  return '';
}

function recApplyNote() {
  const el = document.getElementById('rec-note');
  if (!el) return;
  const n = recNoteText();
  el.textContent = n;
  el.classList.toggle('hidden', !n);
}

function recApplyLocks() {
  REC_LOCK_IDS.forEach((id) => {
    const b = document.getElementById(id);
    if (!b) return;
    if (recBusy) {
      if (!b.classList.contains('rec-locked')) { b.dataset.recTitle = b.getAttribute('title') || ''; b.classList.add('rec-locked'); }
      b.title = 'A recording is in progress. This is locked until it ends.';
    } else if (b.classList.contains('rec-locked')) {
      b.classList.remove('rec-locked');
      if (b.dataset.recTitle) b.title = b.dataset.recTitle; else b.removeAttribute('title');
      delete b.dataset.recTitle;
    }
  });
}

document.addEventListener('click', (ev) => {
  if (!recBusy || !ev.target || !ev.target.closest) return;
  const b = ev.target.closest('button');
  if (!b || !REC_LOCK_IDS.includes(b.id)) return;
  ev.preventDefault();
  ev.stopImmediatePropagation();
  recPopup(recText(recBusy));
}, true);

const _plainFetch = window.fetch.bind(window);
window.fetch = function (url, opts) {
  if (recBusy && opts && String(opts.method || '').toUpperCase() === 'POST') {
    const path = String(url).split('?')[0];
    let blocked = REC_PATHS.includes(path);
    if (path === '/api/config') { try { blocked = Object.keys(JSON.parse(opts.body)).some((k) => REC_CFG_KEYS.includes(k)); } catch (e) { blocked = false; } }
    if (blocked) {
      const text = recText(recBusy);
      recPopup(text);
      return Promise.resolve(new Response(JSON.stringify({ok: false, error: text, message: text}),
        {status: 409, headers: {'Content-Type': 'application/json'}}));
    }
  }
  if (opts && String(opts.method || '').toUpperCase() === 'POST' && REC_ASK_PATHS.includes(String(url).split('?')[0])) {
    return _plainFetch(url, opts).then(async (r) => {
      if (r.status !== 409) return r;
      let j = null;
      try { j = await r.clone().json(); } catch (e) { return r; }
      if (!j || !j.recording_confirm) return r;
      if (!(await recAsk(j))) {
        const text = 'Cancelled: a recording is in progress.';
        return new Response(JSON.stringify({ok: false, error: text, message: text}), {status: 409, headers: {'Content-Type': 'application/json'}});
      }
      let b = {};
      try { b = JSON.parse(opts.body || '{}'); } catch (e) { b = {}; }
      b.confirm_recording = true;
      return _plainFetch(url, Object.assign({}, opts, {body: JSON.stringify(b)}));
    });
  }
  return _plainFetch(url, opts);
};

document.addEventListener('DOMContentLoaded', () => {
  const ok = document.getElementById('rec-dlg-ok');
  if (ok) ok.addEventListener('click', () => document.getElementById('rec-dlg').close());
});
let loginWanted = false;
let authed = false, publicListen = false, dashPort = 8989, tab = 'listen', lastLogId = 0;
let ctx = null, gainNode = null, ctrl = null, playing = false, nextT = 0;
let mediaDest = null, wakeLock = null, nodeLabel = '';
let pend = new Float32Array(1600), pendN = 0, peakLocal = 0, retryTimer = null;
let favs = [], favEdit = [], dashFavs = [], favMax = 15, favNets = [], favModes = ['ASL', 'EchoLink', 'M17'];
let nets = [], netMax = 10;
const FAV_HINT = {ASL: ['Node', 'Node number', 'numeric'], EchoLink: ['Number', 'EchoLink number', 'numeric'],
  DMR: ['TG', 'DMR talkgroup', 'numeric'], STFU: ['TG', 'STFU talkgroup', 'numeric'], YSF: ['Reflector', 'YSF reflector', 'text'],
  P25: ['TG', 'P25 talkgroup', 'numeric'], NXDN: ['TG', 'NXDN talkgroup', 'numeric'],
  DSTAR: ['REF001 C', 'D-STAR reflector and module', 'text'], M17: ['M17-USA A', 'Reflector and module', 'text'],
  SVX: ['TG', 'SvxLink talkgroup', 'numeric'], ZELLO: ['Channel', 'Zello channel', 'text']};
let ws = null, wsReady = false, wsRetry = null, talking = false, keyed = false, keyedAt = 0, totSec = 120;
let micPending = false, jitterSec = 0.25, sysmonPort = null;
let capCtx = null, micStream = null, capSrc = null, capNode = null, capSink = null, workletReady = false, preKey = [], talkTimer = null;
let rs = null, frameSink = null;
const MIC_DEFAULTS = {agc: false, ns: true, ec: false, gain: 0, hp: true, lev: true, gate: 0, eq: false};
let mic = Object.assign({}, MIC_DEFAULTS);
try {
  const st = JSON.parse(localStorage.getItem('nlMic') || '{}');
  if (st && st.agc !== undefined && st.lev === undefined) st.agc = false;
  Object.assign(mic, st);
} catch (e) {}
const PLAY_DEFAULTS = {s16: true, smooth: true, auto: true, spec: true};
let play = Object.assign({}, PLAY_DEFAULTS);
try { Object.assign(play, JSON.parse(localStorage.getItem('nlPlay') || '{}')); } catch (e) {}
let streamPcm = false, oddByte = -1, ups = null, autoWait = null, starting = false;
let listenAt = 0, rxLastDb = -120, chk = null, keyReqAt = 0;
let sessNode = null, draining = false, busNode = null, analyser = null, specBins = null, specRaf = 0, specLast = 0, busyText = '', pttState = 'off', ownUnkeyAt = -1e9;
let hs = {out: '', mic: '', btn: 'listen'};
try { Object.assign(hs, JSON.parse(localStorage.getItem('nlHeadset') || '{}')); } catch (e) {}
let hsTx = false, outLost = 0, devCount = -1, lastDevChange = 0;
const PTT_GUARDS = [30, 60, 90, 120, 180], TAP_IGNORE_MS = 500, GUARD_WARN_SEC = 10;
const RX_GAP_MS = 4000, RX_QUIET_MS = 300, RX_ACTIVE_DB = -50, OWN_TX_IGNORE_MS = 2500, RX_LOCAL_TRUST_MS = 2000, RX_HOLD_MS = 600;
let ptt = {mode: 'hold', guard: 60, gap: true}, pttSrc = '', tapAt = 0, guardWarned = false, guardStop = '';
let rxSeenAt = -1e9, rxLocalAt = -1e9, rxStatusOn = false, gapShown = '';
let qkTail = 0, leadUntil = 0, tailUntil = 0;
try {
  const s = JSON.parse(localStorage.getItem('nlPtt') || 'null');
  if (s && (s.mode === 'hold' || s.mode === 'tap') && PTT_GUARDS.includes(Number(s.guard))) { ptt = {mode: s.mode, guard: Number(s.guard), gap: s.gap === true}; pttSrc = 'phone'; }
} catch (e) {}

function sincKernels(phases, taps, half, fc, tAt, edgeIn) {
  const kern = [];
  for (let p = 0; p <= phases; p++) {
    const k = new Float32Array(taps), off = p / phases;
    let sum = 0;
    for (let i = 0; i < taps; i++) {
      const t = tAt(i, off), at = Math.abs(t);
      const sinc = t === 0 ? 2 * fc : Math.sin(2 * Math.PI * fc * t) / (Math.PI * t);
      const w = (edgeIn ? at > half : at >= half) ? 0 : 0.42 + 0.5 * Math.cos(Math.PI * t / half) + 0.08 * Math.cos(2 * Math.PI * t / half);
      k[i] = sinc * w; sum += k[i];
    }
    for (let i = 0; i < taps; i++) k[i] /= sum;
    kern.push(k);
  }
  return kern;
}

function makeResampler(inRate) {
  // 16 output samples each side: flat to 3 kHz, -3.6 dB at 3.4 kHz, about -40 dB at 4 kHz (less hiss folds back).
  const ratio = inRate / 8000, half = Math.ceil(16 * ratio), taps = 2 * half + 1, phases = 32;
  const kern = sincKernels(phases, taps, half, 3500 / inRate, (i, off) => i - half - off, true);
  return {ratio: ratio, half: half, taps: taps, phases: phases, kern: kern,
    buf: new Float32Array(half), pos: half, out: new Int16Array(160), n: 0, hp: biquad('hp', 250, 0.707, 0), peak: 0, dyn: makeDyn(),
    fss: 0, fpk: 0, flg: 1, fgg: 1};
}
function biquad(type, f0, q, gainDb) {
  const w = 2 * Math.PI * f0 / 8000, cs = Math.cos(w), al = Math.sin(w) / (2 * q), A = Math.pow(10, gainDb / 40);
  let b0, b1, b2, a0, a1, a2;
  if (type === 'hp') { b0 = (1 + cs) / 2; b1 = -(1 + cs); b2 = b0; a0 = 1 + al; a1 = -2 * cs; a2 = 1 - al; }
  else { b0 = 1 + al * A; b1 = -2 * cs; b2 = 1 - al * A; a0 = 1 + al / A; a1 = -2 * cs; a2 = 1 - al / A; }
  return {b0: b0 / a0, b1: b1 / a0, b2: b2 / a0, a1: a1 / a0, a2: a2 / a0, x1: 0, x2: 0, y1: 0, y2: 0};
}

function bq(f, x) {
  const y = f.b0 * x + f.b1 * f.x1 + f.b2 * f.x2 - f.a1 * f.y1 - f.a2 * f.y2;
  f.x2 = f.x1; f.x1 = x; f.y2 = f.y1; f.y1 = y;
  return y;
}

function makeDyn() {
  return {hp: biquad('hp', 300, 0.707, 0), pk: biquad('pk', 2500, 1.0, 4), env: 0, gg: 1, hold: 0, open: false,
    rms: 0, cg: 1, lg: 1, la: new Float32Array(LIM_LA), lp: 0};
}
const LIM_LA = 16;

const GATE = [null, {open: -45, floor: 0.18}, {open: -35, floor: 0.03}];

function dynProcess(d, v) {
  if (mic.eq) v = bq(d.pk, bq(d.hp, v));
  const a = v < 0 ? -v : v;
  const gs = GATE[Number(mic.gate) || 0];
  if (gs) {
    d.env = a > d.env ? d.env + (a - d.env) * 0.7 : d.env * 0.9975;
    const db = d.env > 1e-6 ? 20 * Math.log10(d.env) : -120;
    if (db > gs.open) { d.open = true; d.hold = 2000; }
    else if (db < gs.open - 6) { if (d.hold > 0) d.hold--; else d.open = false; }
    const want = d.open ? 1 : gs.floor;
    d.gg += (want - d.gg) * (want > d.gg ? 0.06 : 0.0016);
    v *= d.gg;
  }
  if (mic.lev) {
    d.rms += (v * v - d.rms) * 0.004;
    const lvl = d.rms > 1e-10 ? 10 * Math.log10(d.rms) : -100;
    const over = lvl + 24;
    const want = Math.pow(10, ((over > 0 ? -over * (2 / 3) : 0) + 9) / 20);
    d.cg += (want - d.cg) * (want < d.cg ? 0.0125 : 0.000625);
    v *= d.cg;
    const ceil = 0.89, old = d.la[d.lp];
    d.la[d.lp] = v; d.lp = (d.lp + 1) % LIM_LA;
    let m = old < 0 ? -old : old;
    for (let i = 0; i < LIM_LA; i++) { const q = d.la[i], w = q < 0 ? -q : q; if (w > m) m = w; }
    const tg = m > ceil ? ceil / m : 1;
    if (tg < d.lg) d.lg += (tg - d.lg) * 0.4;
    else d.lg = Math.min(tg, d.lg + (1 - d.lg) * 0.0025);
    v = old * d.lg;
  }
  return v;
}

function makeUpsampler(outRate) {
  const half = 16, taps = 2 * half, phases = 64;
  const kern = sincKernels(phases, taps, half, 3700 / 8000, (i, off) => off + half - 1 - i, false);
  return {step: 8000 / outRate, half: half, taps: taps, phases: phases, kern: kern, buf: new Float32Array(taps), pos: half - 1};
}

function upsample(u, x) {
  const merged = new Float32Array(u.buf.length + x.length);
  merged.set(u.buf, 0); merged.set(x, u.buf.length);
  const out = [];
  let pos = u.pos;
  while (Math.floor(pos) + u.half < merged.length) {
    const base = Math.floor(pos), k = u.kern[Math.round((pos - base) * u.phases)], start = base - u.half + 1;
    let acc = 0;
    for (let i = 0; i < u.taps; i++) acc += merged[start + i] * k[i];
    out.push(acc);
    pos += u.step;
  }
  const keep = Math.max(0, Math.floor(pos) - u.half + 1);
  u.buf = merged.slice(keep);
  u.pos = pos - keep;
  return Float32Array.from(out);
}

function smoothFor(ac) { return play.smooth && ac.sampleRate !== 8000; }

function makeBuffer(ac, x8k, u) {
  let data = x8k, rate = 8000;
  if (smoothFor(ac)) { data = upsample(u || makeUpsampler(ac.sampleRate), x8k); rate = ac.sampleRate; }
  if (!data.length) return null;
  const ab = ac.createBuffer(1, data.length, rate);
  ab.copyToChannel(data, 0);
  return ab;
}

const AudioCtx = window.AudioContext || window.webkitAudioContext;
function newAudioCtx() { return new AudioCtx(); }
function peakDb(a) { return a > 0 ? 20 * Math.log10(a) : -120; }

const WORKLET_SRC = "class NlTap extends AudioWorkletProcessor{process(inputs){const c=inputs[0]&&inputs[0][0];if(c)this.port.postMessage(c.slice(0));return true}}registerProcessor('nl-tap',NlTap);";
const UL = new Float32Array(256);
for (let i = 0; i < 256; i++) {
  const u = ~i & 0xff, sign = u & 0x80, exp = (u >> 4) & 7, man = u & 0x0f;
  let s = (((man << 3) + 0x84) << exp) - 0x84;
  UL[i] = (sign ? -s : s) / 32768;
}

const NET = {mult: 1, avg: 0, forced: '', active: Date.now(), next: {}};
['pointerdown', 'keydown', 'touchstart'].forEach(function (name) {
  document.addEventListener(name, function () { NET.active = Date.now(); }, true);
});
NET.read = function () {
  let v = '';
  try { const m = document.cookie.match(/(?:^|;\s*)asl_slow=(on|off)(?:;|$)/); if (m) v = m[1]; } catch (e) {}
  NET.forced = v;
};
NET.read();
NET.show = function () {
  const el = document.getElementById('net-note');
  if (el) el.textContent = NET.mult > 1 ? 'polling ' + NET.mult + 'x slower' : '';
  document.querySelectorAll('[data-net-set]').forEach(function (b) {
    const v = b.getAttribute('data-net-set');
    b.setAttribute('aria-pressed', String((v === 'auto' ? '' : v) === NET.forced));
  });
};
NET.sample = function (ms) {
  NET.read();
  NET.avg = NET.avg ? NET.avg * 0.7 + ms * 0.3 : ms;
  let m = Math.max(1, Math.min(8, Math.ceil(NET.avg / 400)));
  if (NET.forced === 'on') m = Math.max(m, 6);
  if (NET.forced === 'off') m = 1;
  NET.mult = m;
  NET.show();
};
NET.set = function (value) {
  NET.forced = value === 'auto' ? '' : value;
  document.cookie = 'asl_slow=' + NET.forced + '; path=/; max-age=' + (NET.forced ? 31536000 : 0) + '; SameSite=Strict';
  if (NET.forced === 'on') NET.mult = Math.max(NET.mult, 6);
  if (NET.forced === 'off') { NET.mult = 1; NET.avg = 0; }
  NET.show();
};
NET.idle = function () { return NET.mult > 1 && Date.now() - NET.active > 120000 ? 2 : 1; };
NET.factor = function () {
  if (typeof pollBusy === 'function' && pollBusy()) return 1;
  if (typeof autoRun !== 'undefined' && autoRun && autoRun.window) return 1;
  const m = typeof playing !== 'undefined' && playing ? Math.min(NET.mult, 4) : NET.mult;
  return m * NET.idle();
};
NET.delay = function (ms) { return ms * NET.factor(); };
NET.gate = function (key, ms) {
  if (document.visibilityState === 'hidden') return true;
  const now = Date.now();
  if (now < (NET.next[key] || 0)) return true;
  NET.next[key] = now + ms * (NET.factor() - 1);
  return false;
};
document.addEventListener('click', function (ev) {
  const b = ev.target && ev.target.closest ? ev.target.closest('[data-net-set]') : null;
  if (b) NET.set(b.getAttribute('data-net-set'));
});
document.addEventListener('DOMContentLoaded', function () { NET.show(); });

const _tags = {};
let lastSrvMs = 0;
function put(id, v) { const e = $(id); if (e && e.textContent !== v) e.textContent = v; }
function putCls(id, v) { const e = $(id); if (e && e.className !== v) e.className = v; }
async function api(url, opts) {
  opts = opts || {};
  const tagged = !!opts.tag && !opts.method;
  delete opts.tag;
  opts.headers = Object.assign({'X-Requested-With': 'XMLHttpRequest'}, opts.headers || {});
  if (tagged && _tags[url]) opts.headers['If-None-Match'] = _tags[url].etag;
  if (opts.body && typeof opts.body !== 'string') {
    opts.body = JSON.stringify(opts.body);
    opts.headers['Content-Type'] = 'application/json';
  }
  let r;
  try { r = await fetch(url, opts); } catch (e) { return {ok: false, error: 'Node Talker is not answering.'}; }
  let d = {}, vol = null;
  if (url.indexOf('/api/status') === 0) { const ms = parseInt(r.headers.get('X-Work-Ms') || '', 10); lastSrvMs = isNaN(ms) ? 0 : ms; }
  try { const v = r.headers.get('X-Volatile'); if (v) vol = JSON.parse(v); } catch (e) {}
  if (tagged && r.status === 304 && _tags[url]) return Object.assign(JSON.parse(_tags[url].text), vol || {});
  try {
    const text = await r.text();
    d = JSON.parse(text);
    const etag = r.headers.get('ETag');
    if (tagged && etag && r.status === 200) _tags[url] = {etag: etag, text: text};
  } catch (e) { d = {ok: false, error: 'HTTP ' + r.status}; }
  if (r.status === 401 && url !== '/api/login' && authed) { authed = false; render(); }
  return d;
}

const post = (url, body) => api(url, {method: 'POST', body: body});
function kcColor(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
async function kcRefresh() {
  const d = await api('/api/kerchunks', {tag: true});
  if (!d.ok) { $('kc-state').textContent = d.error || 'Could not read the burst log.'; return; }
  $('sum-kc').textContent = d.kerchunks_today ? d.kerchunks_today + ' today' : '';
  const how = d.learned ? 'learned from ' + d.labels + ' labeled bursts' : 'default, until ' + d.learn_min + ' labels of each kind';
  const r = d.report;
  const src = d.source === 'keyed' ? 'Source: key-ups from Asterisk. '
    : 'Source: audio' + (d.keyed && d.keyed.error ? ' (key-ups unavailable: ' + d.keyed.error + ')' : '') + '. ';
  const by = Object.entries(r.kerchunks_by_node || {}).map((e) => e[0] + ' ' + e[1]).join(', ');
  $('kc-state').textContent = src + 'Cut-off ' + d.threshold.toFixed(2) + ' s (' + how + '). Kerchunks today: '
    + d.kerchunks_today + '. Logged: ' + d.kerchunks_total + '. Labels: ' + r.labels.kerchunk + ' kerchunk, '
    + r.labels.real + ' real. Longest kerchunk label ' + (r.longest_kerchunk_label == null ? '-' : r.longest_kerchunk_label + ' s')
    + ', shortest real label ' + (r.shortest_real_label == null ? '-' : r.shortest_real_label + ' s')
    + (r.overlap ? ' (they overlap)' : '') + '. Wrong at this cut-off: ' + r.wrong_at_cutoff + '.'
    + (by ? ' Kerchunks by node: ' + by + '.' : '');
  kcDraw(d.bursts, d.threshold, d.source !== 'keyed');
  kcList(d.bursts);
}
async function kcReset() {
  if (!confirm('Reset the kerchunk log?\n\nThis clears the list and your labels, and the cut-off goes back to 0.4 s.')) return;
  const d = await post('/api/kerchunks/reset', {});
  $('kc-state').textContent = d.ok ? d.message : (d.error || 'Could not reset the log.');
  kcRefresh();
}
function kcLen(b) { return b.keyed_secs != null ? b.keyed_secs : b.secs; }
function kcDraw(bursts, thr, showCut) {
  const c = $('kc-graph'), dpr = window.devicePixelRatio || 1;
  const w = c.clientWidth || 300, h = 120;
  c.width = w * dpr; c.height = h * dpr;
  const g = c.getContext('2d');
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  const list = bursts.slice().reverse();
  const top = Math.max(1.5, thr, ...list.map(kcLen));
  const slot = Math.max(3, (w - 4) / Math.max(list.length, 60));
  const y = (s) => h - 4 - (s / top) * (h - 8);
  if (showCut) {
    g.strokeStyle = kcColor('--muted');
    g.setLineDash([4, 4]);
    g.beginPath(); g.moveTo(0, y(thr)); g.lineTo(w, y(thr)); g.stroke();
    g.setLineDash([]);
  }
  list.forEach((b, i) => {
    const kind = b.label || (b.kerchunk ? 'kerchunk' : 'real');
    g.fillStyle = kind === 'kerchunk' ? kcColor('--amber') : kcColor('--accent');
    g.globalAlpha = b.label ? 1 : 0.5;
    g.fillRect(2 + i * slot, y(kcLen(b)), Math.max(1, slot - 1), h - 4 - y(kcLen(b)));
  });
  g.globalAlpha = 1;
}
function kcToggleList() {
  const box = $('kc-list'), open = box.classList.contains('hidden');
  box.classList.toggle('hidden', !open);
  $('kc-show').textContent = open ? 'Hide' : 'Show';
  $('kc-show').setAttribute('aria-expanded', open ? 'true' : 'false');
}
function kcList(bursts) {
  const box = $('kc-list');
  box.textContent = '';
  $('kc-count').textContent = bursts.length;
  if (!bursts.length) {
    const p = document.createElement('p');
    p.className = 'muted small';
    p.textContent = 'No bursts logged yet.';
    box.appendChild(p);
    return;
  }
  bursts.forEach((b) => {
    const row = document.createElement('div');
    row.className = 'kc-row';
    const t = document.createElement('span');
    t.textContent = new Date(Number(b.id)).toLocaleTimeString() + '  '
      + (b.keyed_secs != null ? 'keyed ' + b.keyed_secs.toFixed(2) + ' s by ' + (b.who || '?') + ', audio ' : '')
      + b.secs.toFixed(2) + ' s  ' + b.peak.toFixed(0) + ' dBFS  ' + (b.kerchunk ? 'kerchunk?' : 'speech?');
    row.appendChild(t);
    ['kerchunk', 'real'].forEach((kind) => {
      const btn = document.createElement('button');
      btn.className = 'btn';
      btn.type = 'button';
      btn.textContent = kind === 'kerchunk' ? 'Kerchunk' : 'Real';
      btn.setAttribute('aria-pressed', b.label === kind ? 'true' : 'false');
      btn.addEventListener('click', () => kcLabel(b.id, b.label === kind ? '' : kind));
      row.appendChild(btn);
    });
    box.appendChild(row);
  });
}
async function kcLabel(id, label) {
  const d = await post('/api/kerchunks/label', {id: id, label: label});
  if (!d.ok) { $('kc-state').textContent = d.error || 'Could not save the label.'; return; }
  kcRefresh();
}
const TABS = ['connect', 'listen', 'setup'];

let pttLogKey = '', pttMsgTimer = null;

function msgKey(text) {
  return String(text || '').replace(/[0-9]+/g, '#');
}

function pttLogSend(cls, text) {
  if (!authed) return;
  api('/api/ptt/log', {method: 'POST', body: {text: text, level: cls === 'err' ? 'err' : cls === 'warn' ? 'warn' : 'info'}}).catch(() => {});
}

function note(id, cls, text) {
  const el = $(id);
  el.className = cls ? 'msg ' + cls : 'msg';
  el.textContent = text;
  if (id !== 'ptt-msg') return;
  el.parentNode.classList.toggle('full', text.length > 60);
  if (!text) { clearTimeout(pttMsgTimer); pttLogKey = ''; return; }
  const key = msgKey(text);
  if (key === pttLogKey) return;
  pttLogKey = key;
  pttLogSend(cls, text);
  clearTimeout(pttMsgTimer);
  pttMsgTimer = setTimeout(() => { if (msgKey(el.textContent) === key) note('ptt-msg', '', ''); }, 30000);
}

const msgTimers = {};
function setMsg(id, d) {
  note(id, d.warn ? 'warn' : d.ok ? 'ok' : 'err', d.ok ? (d.message || 'Done.') : (d.error || 'Failed.'));
  clearTimeout(msgTimers[id]);
  const shown = $(id).textContent;
  msgTimers[id] = setTimeout(() => { if ($(id).textContent === shown) note(id, '', ''); }, 30000);
}
function fmtGain(v) { return (v > 0 ? '+' : '') + v + ' dB'; }

function addOption(sel, value, text) {
  const o = document.createElement('option');
  o.value = value; o.textContent = text;
  sel.appendChild(o);
}

function sendOp(op) {
  if (appTalk() && op === 'unkey') { appCall('talkUnkey'); return; }
  if (ws && ws.readyState === 1) ws.send(JSON.stringify({op: op}));
}

const FOLDS = ['svc', 'setup', 'fav', 'dig', 'rx', 'tx', 'chk', 'fc', 'data', 'phone', 'kc', 'log'];

function foldOpen(k) { return !$('cb-' + k).classList.contains('hidden'); }

function foldSet(k, open) {
  const b = $('cd-' + k).querySelector('.fold-btn');
  $('cb-' + k).classList.toggle('hidden', !open);
  b.setAttribute('aria-expanded', open ? 'true' : 'false');
  b.querySelector('.fold-i').textContent = open ? '▾' : '▸';
  if (!open) return;
  if (k === 'fav') loadDashFavs();
  if (k === 'dig') loadDigital();
  if (k === 'log') pollLog();
  if (k === 'hs') hsDevices();
  if (k === 'svc') svcPoll();
  if (k === 'fc') fcPoll();
}

function sum(k, text) { const el = $('sum-' + k); if (el) el.textContent = text; }

function micSummary() {
  const on = [];
  if (mic.lev) on.push('Leveler');
  if (Number(mic.gate)) on.push('Gate');
  sum('mic', on.concat(['gain ' + fmtGain(Number(mic.gain) || 0)]).join(' · '));
}

function playSummary() {
  const on = [];
  if (play.auto) on.push('Auto start');
  if (play.spec) on.push('Spectrum');
  if (!$('awake-row').classList.contains('hidden') && $('keep-awake').checked) on.push('Screen on');
  if (play.s16) on.push('16-bit');
  if (play.smooth) on.push('Smooth');
  sum('play', on.join(' · ') || 'All off');
}

let lhPeer = null, lhOpen = false;
window.ntAppLh = (on) => { lhOpen = !!on; };
function lhOk() {
  try {
    return !!(authed && lhPeer && window.NodeTalkerApp && typeof NodeTalkerApp.lastHeardShow === 'function' &&
      typeof NodeTalkerApp.lastHeardOk === 'function' && NodeTalkerApp.lastHeardOk());
  } catch (e) { return false; }
}
function lhPaint() {
  const b = $('lh-open');
  if (b) b.classList.toggle('hidden', !lhOk());
  if (lhOpen && !lhPeer) lhHide();
}
function lhShow() {
  if (!lhOk() || tab !== 'connect') return false;
  const nav = $('nav');
  const h = nav && !nav.classList.contains('hidden') ? nav.getBoundingClientRect().height : 0;
  try { return !!NodeTalkerApp.lastHeardShow(lhPeer.port, lhPeer.scheme, h); } catch (e) { return false; }
}
function lhHide() {
  if (!lhOpen) return;
  lhOpen = false;
  try { NodeTalkerApp.lastHeardHide(); } catch (e) {}
}
function lhSwipeSetup() {
  const sec = $('tab-connect');
  let x0 = 0, y0 = 0, t0 = 0, ok = false;
  sec.addEventListener('touchstart', (e) => {
    const el = e.target;
    ok = e.touches.length === 1 && lhOk() && !(el && el.closest && el.closest('input,select,textarea,#ptt-card'));
    if (!ok) return;
    x0 = e.touches[0].clientX; y0 = e.touches[0].clientY; t0 = Date.now();
  }, {passive: true});
  sec.addEventListener('touchcancel', () => { ok = false; }, {passive: true});
  sec.addEventListener('touchend', (e) => {
    if (!ok) return;
    ok = false;
    const t = e.changedTouches[0], dx = t.clientX - x0, dy = t.clientY - y0;
    if (dx > 60 && Math.abs(dx) > 2 * Math.abs(dy) && Date.now() - t0 < 800) lhShow();
  }, {passive: true});
  $('lh-open').addEventListener('click', lhShow);
}

function showTab(name) {
  lhHide();
  if ((!authed && name !== 'listen') || TABS.indexOf(name) < 0) name = 'listen';
  tab = name;
  TABS.forEach((t) => {
    $('tab-' + t).classList.toggle('hidden', t !== name || !(authed || (t === 'listen' && publicListen)));
    const b = $('nav-' + t);
    if (t === name) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
  });
  if (name === 'connect') loadFavs();
  if (name === 'setup') { loadNode(); loadTx(); loadConfig(); loadFavEditor(); loadDigital(); micSummary(); playSummary(); }
  if (name === 'listen') openTalk();
  if (name === 'setup') { loadDashFavs(); loadDigital(); svcPoll(); }
  if (name === 'connect') connectTabEnter();
  document.querySelector('main').classList.toggle('fit', name === 'listen' || name === 'connect');
  specKick();
}

function render() {
  const anyView = authed || publicListen;
  const showLogin = !authed && (!publicListen || loginWanted);
  const wasOpen = $('login-screen').classList.contains('open');
  $('login-screen').classList.toggle('open', showLogin);
  $('login-open').classList.toggle('hidden', authed || !publicListen);
  $('login-cancel').classList.toggle('hidden', !publicListen);
  if (showLogin && !wasOpen) $('pw').focus();
  $('nav').classList.toggle('hidden', !authed);
  $('logout').classList.toggle('hidden', !authed);
  $('ptt-card').classList.toggle('hidden', !authed);
  if (!anyView) { TABS.forEach((t) => $('tab-' + t).classList.add('hidden')); return; }
  showTab(authed ? 'connect' : 'listen');
}

function openNamedTab(url, name) {
  let w = null;
  try { w = window.open('', name); } catch (e) {}
  if (!w) { window.open(url, name); return; }
  let blank = false;
  try { blank = w.location.href === 'about:blank'; } catch (e) {}
  if (blank) w.location.href = url;
  try { w.focus(); } catch (e) {}
}

async function whoami() {
  const d = await api('/api/whoami');
  authed = !!d.authed;
  publicListen = !!d.public_listen;
  hostLinks(d);
  sysmonPort = d.sysmon_port || null;
  if (!d.backend) $('login-msg').textContent = 'No root password is set on this Pi, so login cannot work.';
  render();
  autoListen();
  if (authed) { pttFromPi(false); setupCheck(); autoBootCheck(); }
}

function hostLinks(d) {
  if (d.dash_port) dashPort = d.dash_port;
  const a = $('dash-link'), base = 'http://' + location.hostname;
  const nc = !!d.dash_running, im = !nc && !!d.instmon_port;
  a.href = base + ':' + (nc ? dashPort : im ? d.instmon_port : dashPort) + '/';
  a.textContent = im ? 'InstMon' : 'Node Controller';
  a.setAttribute('aria-label', im ? 'Open InstMon' : 'Open Node Controller');
  a.dataset.win = im ? 'asl_dvs_instmon' : 'asl_dvs_dash';
  a.classList.toggle('hidden', !nc && !im);
  const L = d.links || {};
  let any = false;
  document.querySelectorAll('.ql[data-ql]').forEach((q) => {
    q.href = q.dataset.qlPath ? base + q.dataset.qlPath : (q.dataset.qlPort === '7777' || q.dataset.qlPort === '9090' ? 'https://' : 'http://') + location.hostname + ':' + q.dataset.qlPort + '/';
    const on = !!L[q.dataset.ql];
    const at = L[q.dataset.ql];
    if (at && at.port) q.href = (at.scheme === 'https' ? 'https://' : 'http://') + location.hostname + ':' + at.port + '/';
    q.classList.toggle('hidden', !on);
    any = any || on;
  });
  $('ql-row').classList.toggle('hidden', !any);
  $('ql-none').classList.toggle('hidden', any);
}

async function pollHostLinks() {
  if (document.visibilityState !== 'visible' || NET.gate('hl', 30000)) return;
  const d = await api('/api/whoami', {tag: true});
  if (d.ok) hostLinks(d);
}

async function doReboot() {
  if (!confirm('Reboot the system?')) return;
  const d = await post('/api/system/reboot', {});
  if (!d.ok) { note('sys-msg', 'err', d.error || 'Reboot failed'); return; }
  note('sys-msg', 'warn', d.message || 'Rebooting…');
}

async function doShutdown() {
  if (!confirm('Shut down the system?')) return;
  const d = await post('/api/system/shutdown', {});
  if (!d.ok) { note('sys-msg', 'err', d.error || 'Shutdown failed'); return; }
  note('sys-msg', 'warn', d.message || 'Shutting down…');
}

async function login(ev) {
  ev.preventDefault();
  $('login-btn').disabled = true;
  $('login-msg').textContent = '';
  const d = await post('/api/login', {password: $('pw').value});
  $('login-btn').disabled = false;
  $('pw').value = '';
  if (d.ok) { authed = true; loginWanted = false; render(); autoListen(); loadFavs(); pttFromPi(false); pollHostLinks(); setupCheck(); autoBootCheck(); }
  else $('login-msg').textContent = d.error || 'Login failed.';
}

function openLogin() { loginWanted = true; render(); }

function cancelLogin() { loginWanted = false; $('login-msg').textContent = ''; render(); }

async function logout() {
  pttUp();
  if (ws) { try { ws.close(); } catch (e) {} }
  await post('/api/logout');
  authed = false;
  autoSync();
  stopListen('system', 'logout');
  render();
}

function fmtDb(db) { return db <= -119 ? '-inf' : ((Math.round(db) || 0) + ' dBFS'); }
function dbPct(db) { return Math.max(0, Math.min(100, (db + 60) / 60 * 100)); }
function fmtSecs(s) { s = Math.max(0, Math.floor(s)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); }

function favNum(f) {
  if (f.mode === 'M17') return f.num + (f.module ? ' ' + f.module : '');
  if (f.mode === 'DMR') return (f.net ? f.net + ' ' : '') + f.num;
  if (f.mode === 'DSTAR') return f.num.trim().replace(/ +/, ' ');
  return f.num;
}
function modeName(m) { return m === 'DSTAR' ? 'D-STAR' : m === 'ZELLO' ? 'Zello' : m; }
const DVS = ['DMR', 'STFU', 'YSF', 'P25', 'NXDN', 'DSTAR'];

let linkedTargets = new Set();
function linkedFavs(d) {
  const links = (d && d.links) || [];
  const set = new Set(links.map((l) => l.node));
  if (d && d.m17) set.add(d.m17);
  if (d && d.tuned) set.add(d.tuned);
  return favs.filter((f) => set.has(f.target));
}

const rxh = {under: 0, reset: 0, silence: 0};

function rxhCount(silence) {
  if (silence < 0) rxh.reset++;
  else { rxh.under++; rxh.silence += Math.round(silence * 1000); }
}

async function rxhSend() {
  if (!authed || !(rxh.under || rxh.reset)) return;
  const sent = {under: rxh.under, reset: rxh.reset, silence_ms: rxh.silence, client: 'browser'};
  rxh.under = 0; rxh.reset = 0; rxh.silence = 0;
  const r = await post('/api/rxhealth/client', sent);
  if (!r || r.ok === false) { rxh.under += sent.under; rxh.reset += sent.reset; rxh.silence += sent.silence_ms; }
}

setInterval(rxhSend, 30000);

function rxhShow(h) {
  const v = $('rxh-verdict');
  if (!v || !h) return;
  v.className = 'msg ' + (h.state === 'clean' ? 'ok' : h.state === 'idle' ? '' : h.state === 'pi' ? 'err' : 'warn');
  v.textContent = h.text + ' (last ' + h.minutes + ' min)';
  const tb = $('rxh-rows');
  tb.innerHTML = '';
  (h.rows || []).forEach((r) => {
    const tr = document.createElement('tr');
    const th = document.createElement('th'), td = document.createElement('td');
    th.textContent = r.layer; td.textContent = r.text;
    td.className = r.level === 'ok' ? 'st-ok' : r.level === 'bad' ? 'st-bad' : r.level === 'warn' ? 'st-warn' : '';
    tr.appendChild(th); tr.appendChild(td); tb.appendChild(tr);
  });
}

let linksSig = '';
async function pollStatus() {
  if (!(authed || publicListen) || document.visibilityState === 'hidden' && !playing) return;
  const t0 = performance.now();
  const d = await api('/api/status', {tag: true});
  if (!d || d.ok === false) return;
  if (document.visibilityState !== 'hidden') NET.sample(Math.max(0, performance.now() - t0 - lastSrvMs));
  recBusy = d.recording || null;
  recInfo = d.recorder || null;
  lhPeer = d.lastheard && Number(d.lastheard.port) > 0 ? {port: Number(d.lastheard.port), scheme: d.lastheard.scheme === 'https' ? 'https' : 'http'} : null;
  lhPaint();
  recApplyLocks();
  recApplyNote();
  put('st-node', d.node || '(not set)');
  if ((d.node || '') !== nodeLabel) { nodeLabel = d.node || ''; setMediaInfo(); }
  put('st-listeners', d.listeners + ' / ' + d.max_listeners);
  const feedCls = d.receiving ? 'on' : (d.packets ? 'warn' : 'err');
  const feedTxt = d.receiving ? ('receiving, ' + d.packets_per_sec + ' packets/s')
    : (d.last_rx_age != null ? 'no audio for ' + Math.round(d.last_rx_age) + ' s' : 'nothing received yet');
  const lf = d.listen && d.listen.pick === 'node' ? d.listen : null;
  putCls('st-feed', 'dot ' + (lf && lf.note && d.receiving ? 'warn' : feedCls));
  put('st-feed-t', d.receiving ? (lf ? (lf.using === 'node' ? 'node 1921' : 'main feed') : 'feed')
    : (d.last_rx_age != null ? 'no feed ' + Math.round(d.last_rx_age) + ' s' : 'no feed yet'));
  $('st-feed-w').title = 'Feed from Asterisk: ' + feedTxt + (lf ? '. ' + (lf.note || 'Listen plays node 1921.') : '');
  putCls('st-active', 'dot ' + (d.audio_active ? 'rx' : ''));
  if (!talking) put('st-level', fmtDb(d.peak_db));
  if (d.jitter_ms) jitterSec = d.jitter_ms / 1000;
  if (d.jitter_adapt !== undefined) jitAdapt = !!d.jitter_adapt;
  if (d.rx_plc !== undefined) plcOn = !!d.rx_plc;
  if (!playing && !talking) $('meter-bar').style.width = dbPct(d.peak_db) + '%';
  if (chk && chk.running) chkPoll(d);
  if (!authed) return;
  lfShow(d.listen);
  if (d.ptt_lock && !!d.ptt_lock.locked !== pttLocked) applyPttLock(d.ptt_lock.locked);
  const tx = d.tx || {};
  putCls('s-tx', 'dot ' + (tx.keyed ? 'tx' : ''));
  $('s-tx-w').title = tx.keyed ? 'Transmitting: ' + tx.who + ' ' + fmtSecs(tx.secs) : (tx.ready ? 'Nobody is transmitting' : 'Transmit node not set up');
  busyText = tx.keyed && !talking && !keyed && performance.now() - ownUnkeyAt > 2500 ? 'Busy: ' + tx.who + ' ' + fmtSecs(tx.secs) : '';
  rxStatus(!!d.audio_active || !!busyText);
  phoneOn = !!(d.phone && d.phone.active);
  if ($('phone-state')) put('phone-state', phoneText(d.phone));
  pttLabel();
  totSec = tx.tot || totSec;
  $('tune-txpk').textContent = tx.keyed && tx.peak_db != null ? fmtDb(tx.peak_db) + ' (now)'
    : (tx.last_peak_db != null ? fmtDb(tx.last_peak_db) + ' (last transmission)' : 'no transmission yet');
  put('tune-rxpk', fmtDb(d.peak_db));
  if (d.rx_load_pct != null) put('rx-load', d.rx_load_pct + ' % of one CPU core (last 5 s)');
  if (authed) put('rx-notch-auto-v', d.rx_notch_auto_hz != null ? 'Tone found: ' + d.rx_notch_auto_hz.toFixed(1) + ' Hz.' : 'No tone found yet.');
  rxhShow(d.rxh);
  const gaps = tx.keyed ? tx.gaps : tx.last_gaps;
  put('tune-gaps', gaps == null ? '-' : (gaps ? gaps + ' (raise the TX buffer if this keeps happening)' : 'none'));
  const links = d.links || [];
  const linkRows = links.map((l) => {
    const f = favs.find((x) => x.target === l.node);
    return [l.node + (l.node === tx.node ? ' (TX)' : ''), f ? f.label : '', l.dir, l.time, l.state];
  });
  balSeeLinks(links.map((l) => String(l.node)).concat(d.tuned_now ? ['tuned ' + d.tuned_now] : []));
  const linkSig = JSON.stringify(linkRows);
  if (linkSig !== linksSig) {
    linksSig = linkSig;
    const tb = $('s-links');
    tb.innerHTML = '';
    linkRows.forEach((row) => {
      const tr = document.createElement('tr');
      row.forEach((v) => {
        const td = document.createElement('td'); td.textContent = v || ''; td.title = v || ''; tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
  }
  $('s-nolinks').classList.toggle('hidden', links.length > 0);
  $('s-links-err').classList.toggle('hidden', d.links_ok !== false);
  listenLink = d.link || null;
  listenLinkShow();
  linkedTargets = new Set(linkedFavs(d).map((f) => f.target));
  connectLabel();
  const unsure = d.tuned_state === 'unconfirmed';
  put('t-now', d.tuned_now ? 'Tuned: ' + d.tuned_now + (unsure ? ' ?' : '') : '');
  $('t-now').title = d.tuned_now && unsure ? 'Not confirmed by the bridge. Tune it again.' : '';
  tunedNow = d.tuned_now || '';
  defaultMode = d.default_mode || '';
  if (tnLast) {
    if (tnLinkedB(tnLast.b)) tnLast.seen = true;
    else if (tnLast.seen) tnLast = null;
  }
  if (!tnPrimed && authed) tnSetSel(defaultSel());
  tnButtons();
  put('nd-feeder', d.feeder_pids && d.feeder_pids.length ? 'running (pid ' + d.feeder_pids.join(', ') + ')' : 'not running');
  if (d.udp_port) put('nd-udp', d.udp_error ? d.udp_error : '127.0.0.1:' + d.udp_port + ' (listening)');
}

let jitAdapt = true, plcOn = true, plcTail = null, plcU = null;
const JIT = {last: 0, J: 0, n: 0};
const PLC_HIST = 480, PLC_LEN = 480, PLC_MIN_LAG = 40, PLC_MAX_LAG = 120, PLC_WIN = 80;
const plcHist = new Float32Array(PLC_HIST);

function jitNote(nowMs) {
  if (JIT.last) {
    const gap = nowMs - JIT.last;
    if (gap < 1500) { JIT.J += (Math.abs(gap - 100) - JIT.J) / 16; JIT.n++; }
  }
  JIT.last = nowMs;
}

function jitReset() { JIT.last = 0; JIT.J = 0; JIT.n = 0; plcTail = null; plcHist.fill(0); }

function leadSec() {
  if (!jitAdapt || JIT.n < 30) return jitterSec;
  return Math.max(0.12, Math.min(jitterSec, 0.04 + 4 * JIT.J / 1000));
}

function plcHistPush(x) {
  if (x.length >= PLC_HIST) { plcHist.set(x.subarray(x.length - PLC_HIST)); return; }
  plcHist.copyWithin(0, x.length);
  plcHist.set(x, PLC_HIST - x.length);
}

function plcConceal(h, n) {
  const N = h.length;
  if (N < PLC_MAX_LAG + PLC_WIN + 1) return null;
  let e0 = 0;
  for (let i = N - PLC_WIN; i < N; i++) e0 += h[i] * h[i];
  if (e0 / PLC_WIN < 1e-5) return null;
  let best = 0, bestL = 0;
  for (let L = PLC_MIN_LAG; L <= PLC_MAX_LAG; L++) {
    let c = 0, e1 = 0;
    for (let i = N - PLC_WIN; i < N; i++) { c += h[i] * h[i - L]; e1 += h[i - L] * h[i - L]; }
    const r = e1 > 0 ? c / Math.sqrt(e0 * e1) : 0;
    if (r > best) { best = r; bestL = L; }
  }
  if (best < 0.5) return null;
  const out = new Float32Array(n), fadeFrom = 80, g = bestL >= 2 ? 1 : 0;
  for (let i = 0; i < n; i++) {
    const gain = i < fadeFrom ? g : g * Math.max(0, 1 - (i - fadeFrom) / (n - fadeFrom));
    out[i] = h[N - bestL + (i % bestL)] * gain;
  }
  return out;
}

function plcBuffer(x8) {
  if (smoothFor(ctx)) {
    if (!plcU || plcU.rate !== ctx.sampleRate) { plcU = makeUpsampler(ctx.sampleRate); plcU.rate = ctx.sampleRate; }
    plcU.buf = new Float32Array(plcU.taps); plcU.pos = plcU.half - 1;
  }
  return makeBuffer(ctx, x8, plcU);
}

function plcSchedule(at) {
  if (!plcOn) return;
  const t8 = plcConceal(plcHist, PLC_LEN);
  if (!t8) return;
  const tb = plcBuffer(t8);
  if (!tb) return;
  const src = ctx.createBufferSource(), tg = ctx.createGain();
  src.buffer = tb;
  src.connect(tg);
  tg.connect(sessNode || busNode);
  src.start(at);
  plcTail = {src: src, gain: tg, start: at, len: tb.duration};
}

function plcResume(now) {
  const t = plcTail;
  plcTail = null;
  if (!t) return false;
  try {
    if (now < t.start) { t.src.stop(t.start); return false; }
    if (now < t.start + t.len) {
      t.gain.gain.cancelScheduledValues(now);
      t.gain.gain.setTargetAtTime(0, now, 0.004);
      t.src.stop(now + 0.04);
      return true;
    }
  } catch (e) {}
  return false;
}

function flush() {
  if (!pendN || !ctx) return;
  jitNote(performance.now());
  if (smoothFor(ctx) && !ups) ups = makeUpsampler(ctx.sampleRate);
  const x8 = pend.subarray(0, pendN);
  const silent = peakDb(peakLocal) <= RX_ACTIVE_DB;
  if (plcOn) plcHistPush(x8);
  const buf = makeBuffer(ctx, x8, ups);
  pendN = 0;
  if (!buf) return;
  const now = ctx.currentTime;
  const resumed = plcResume(now);
  // Far ahead (a burst after a stall): drop audio until playback is back at the Listen buffer.
  // Rescheduling here would play the new audio on top of what is already queued.
  if (draining || nextT > now + jitterSec + 1.25) {
    if (!draining && playing && performance.now() - listenAt > 3000) rxhCount(-1);
    if (!draining && chk && chk.running && playing && performance.now() - listenAt > 3000) chkDrop(-1);
    draining = nextT > now + jitterSec;
    if (draining) { peakLocal = 0; return; }
  }
  if (nextT < now + 0.05) {
    if (nextT > 0 && playing && performance.now() - listenAt > 3000) rxhCount(Math.max(0, now - nextT));
    if (chk && chk.running && nextT > 0 && playing && performance.now() - listenAt > 3000) chkDrop(Math.max(0, now - nextT));
    nextT = resumed ? now + 0.012 : now + leadSec();
  } else if (jitAdapt && silent && JIT.n >= 30) {
    const want = leadSec(), lead = nextT - now;
    if (lead > want + 0.12) { peakLocal = 0; return; }
    if (lead < want - 0.05) nextT += Math.min(0.1, want - lead);
  }
  const src = ctx.createBufferSource();
  src.buffer = buf;
  src.connect(sessNode || busNode);
  src.start(nextT);
  nextT += buf.duration;
  if (!silent) plcSchedule(nextT);
  if (!talking) $('meter-bar').style.width = dbPct(peakDb(peakLocal)) + '%';
  if (peakDb(peakLocal) > RX_ACTIVE_DB) rxSeen();
  peakLocal = 0;
}

const CLIP_DB = -0.5;
let micTaps = [];

function micFrame(st) {
  micTaps.forEach((f) => f(st));
  if (talking) txMeter(st);
}

function txMeter(st) {
  $('spec-meter').classList.add('tx');
  $('meter-bar').style.width = dbPct(st.pk) + '%';
  $('st-level').textContent = 'TX ' + fmtDb(st.pk);
}

function rxMeterBack() {
  $('spec-meter').classList.remove('tx');
  $('st-level').textContent = '-';
}

function clampStep(x) { return Math.max(1, Math.min(12, Math.round(x))); }

let rfss = 0, rfpk = 0, rfx1 = 0, rfx2 = 0, rfn = 0, rfprev = 0, rfprev2 = 0;

function accNew() { return {n: 0, act: 0, pw: 0, pk: -120, hist: new Array(121).fill(0), lim: 0, limSum: 0, gate: 0, clip: 0}; }

function accAdd(a, st) {
  a.n++;
  a.hist[Math.max(0, Math.min(120, Math.round(st.db) + 120))]++;
  if (st.pk > a.pk) a.pk = st.pk;
  if (st.pk >= CLIP_DB) a.clip++;
  if (st.db > -45) {
    a.act++; a.pw += Math.pow(10, st.db / 10);
    if (st.lim >= 0.5) a.lim++;
    a.limSum += st.lim || 0;
    if (st.gate) a.gate++;
  }
}

function accSum(a) {
  let low = 0, tot = 0, pw = 0;
  for (let i = 30; i <= 120; i++) tot += a.hist[i];
  const want = Math.max(1, Math.floor(tot / 10));
  for (let i = 30; i <= 120 && low < want; i++) {
    const k = Math.min(a.hist[i], want - low);
    low += k; pw += k * Math.pow(10, (i - 120) / 10);
  }
  const speech = a.act ? 10 * Math.log10(a.pw / a.act) : -120, noise = low ? 10 * Math.log10(pw / low) : -120;
  return {secs: a.n * 0.02, actSecs: a.act * 0.02, speech: speech, peak: a.pk, noise: noise,
    snr: a.act && low ? Math.min(60, speech - noise) : null, limPct: a.act ? 100 * a.lim / a.act : 0,
    limAvg: a.act ? (a.limSum || 0) / a.act : 0,
    gatePct: a.act ? 100 * a.gate / a.act : 0, clipPct: a.n ? 100 * a.clip / a.n : 0};
}

function chkNew(mins) {
  return {running: true, v: 2, mins: mins, elapsed: 0, paused: 0, last: Date.now(), rx: accNew(), tx: accNew(), slots: [],
    seg: null, rxTx: [], drops: 0, dropS: 0, dropM: 0, dropL: 0, dropSilSec: 0, resets: 0, tails: 0, noisy: 0, hum: 0, humN: 0, load: 0, loadMax: 0, loadN: 0,
    txN: 0, txSecs: 0, keyedAt: 0, deadman: 0, timeout: 0, denied: 0, pend: false, srv: [], outDrops: 0, hsPtt: 0};
}

// Dropouts split by silence length: short under 0.1 s, mid 0.1-0.5 s, long over 0.5 s.
// A negative silence means the queue overflowed and was reset (not silence), counted apart.
function chkDrop(silence) {
  if (silence < 0) { chk.resets = (chk.resets || 0) + 1; return; }
  chk.drops++;
  chkSlot().dr++;
  chk.dropSilSec = (chk.dropSilSec || 0) + silence;
  if (silence < 0.1) chk.dropS = (chk.dropS || 0) + 1;
  else if (silence <= 0.5) chk.dropM = (chk.dropM || 0) + 1;
  else chk.dropL = (chk.dropL || 0) + 1;
}

// Per-minute slots (v2): one slot per minute of the run, up to 15. Each holds the raw sums needed
// for speech level, noise floor, Pi load and dropouts for that minute. The run totals are kept
// as before, so the existing report and suggestions are unchanged.
const CHK_SLOTS = 15;

function chkSlot() {
  const i = Math.min(CHK_SLOTS - 1, Math.floor(chk.elapsed / 60000));
  if (!chk.slots) chk.slots = [];
  while (chk.slots.length <= i) chk.slots.push(null);
  return chk.slots[i] || (chk.slots[i] = {a: 0, sp: 0, nz: 0, nzN: 0, ld: 0, ldN: 0, ldMax: 0, dr: 0});
}

function chkMed(a) {
  if (!a || !a.length) return null;
  const s = a.slice().sort((x, y) => x - y);
  return Math.round(s[Math.floor(s.length / 2)]);
}

// Node-side keyups between the start and end of a check, from rpt stats, compared with the
// transmissions the phone counted. Never guesses: anything unreadable is reported as such.
function chkNodeCheck(c) {
  const a = c.nodeStart, b = c.nodeEnd;
  if (!a || !b || !a.ok || !b.ok) return {available: false, why: 'Asterisk did not answer, so the keyups could not be read.', raw: []};
  if (a.keyups == null || b.keyups == null) return {available: false, why: 'rpt stats did not show a keyup count Node Talker recognizes.', raw: b.raw || []};
  const delta = b.keyups - a.keyups;
  if (delta < 0) return {available: false, why: 'The keyup count went down during the check, so Asterisk probably restarted.', raw: []};
  const phone = c.txN || 0;
  return {available: true, nodeKeyups: delta, phoneKeyings: phone, match: delta === phone,
    nodeSecs: a.tx_secs != null && b.tx_secs != null ? Math.round(b.tx_secs - a.tx_secs) : null, raw: []};
}

function chkPiSummary(c) {
  const p = c.pi || {};
  return {tempMax: p.tempMax == null ? null : p.tempMax, tempAvg: p.tempN ? p.tempSum / p.tempN : null,
    samples: p.n || 0, throttledSamples: p.thr || 0, flags: p.flags || []};
}

function chkSlotsSummary(slots) {
  return slots.map((x, i) => (x ? {min: i + 1,
    speech: x.a ? 10 * Math.log10(x.sp / x.a) : null,
    noise: x.nzN ? 10 * Math.log10(x.nz / x.nzN) : null,
    load: x.ldN ? x.ld / x.ldN : null, loadMax: x.ldN ? x.ldMax : null,
    drops: x.dr || 0} : null));
}

function chkSave() {
  try {
    if (chk) localStorage.setItem('nlCheck', JSON.stringify(chk));
    else localStorage.removeItem('nlCheck');
  } catch (e) {}
}

function chkRx(st) {
  rxLastDb = st.db;
  const sl = chkSlot();
  if (st.db > -45) { sl.a++; sl.sp += Math.pow(10, st.db / 10); }
  else if (st.db > -100) { sl.nz += Math.pow(10, st.db / 10); sl.nzN++; }
  accAdd(chk.rx, st);
  if (st.db > -24 && Math.abs(st.r1) < 0.3 && Math.abs(st.r2 == null ? 1 : st.r2) < 0.3) {
    if (++chk.noisy === 3) chk.tails++;
  } else chk.noisy = 0;
}

function chkWs(m) {
  if (m.ev === 'keyed') {
    chk.txN++; chk.keyedAt = Date.now();
    if (keyReqAt) { chk.rtt = chk.rtt || []; if (chk.rtt.length < 300) chk.rtt.push(performance.now() - keyReqAt); keyReqAt = 0; }
  }
  else if (m.ev === 'denied') chk.denied++;
  else if (m.ev === 'unkeyed') {
    if (chk.keyedAt) chk.txSecs += (Date.now() - chk.keyedAt) / 1000;
    chk.keyedAt = 0;
    if (m.why === 'deadman') chk.deadman++;
    if (m.why === 'timeout') chk.timeout++;
    chk.pend = true;
    if (m.audio_ms != null) { chk.audioMs = chk.audioMs || []; if (chk.audioMs.length < 300) chk.audioMs.push(m.audio_ms); }
  }
}

function chkMic(st) {
  if (chk && chk.running && talking && keyed) accAdd(chk.tx, st);
}
micTaps.push(chkMic);

function chkPoll(d) {
  if (d.rx_load_pct != null) { chk.load += d.rx_load_pct; chk.loadN++; chk.loadMax = Math.max(chk.loadMax, d.rx_load_pct); }
  if (d.rx_load_pct != null) { const sl = chkSlot(); sl.ld += d.rx_load_pct; sl.ldN++; sl.ldMax = Math.max(sl.ldMax, d.rx_load_pct); }
  if (d.pi) {
    const p = chk.pi || (chk.pi = {n: 0, thr: 0, tempN: 0, tempSum: 0, tempMax: null, flags: []});
    p.n++;
    if (d.pi.temp_c != null) { p.tempN++; p.tempSum += d.pi.temp_c; p.tempMax = p.tempMax == null ? d.pi.temp_c : Math.max(p.tempMax, d.pi.temp_c); }
    if (d.pi.now && d.pi.now.length) p.thr++;
    (d.pi.now || []).concat(d.pi.since_boot || []).forEach((f) => { if (!p.flags.includes(f)) p.flags.push(f); });
  }
  if (playing && d.audio_active) {
    if (!chk.seg) chk.seg = {s: 0, n: 0};
    if (d.level_db > -60) { chk.seg.s += Math.pow(10, d.level_db / 10); chk.seg.n++; }
    if (analyser && ctx && rxLastDb > -40) {
      const f = new Float32Array(analyser.frequencyBinCount);
      analyser.getFloatFrequencyData(f);
      const hz = ctx.sampleRate / 2 / f.length;
      let lo = 0, hi = 0;
      f.forEach((x, i) => { const p = Math.pow(10, x / 10), fq = i * hz; if (fq >= 50 && fq < 300) lo += p; else if (fq >= 300 && fq < 3400) hi += p; });
      if (hi > 1e-7) { chk.hum += Math.max(-60, Math.min(20, 10 * Math.log10(Math.max(lo, hi * 1e-6) / hi))); chk.humN++; }
    }
  }
  if (!(playing && d.audio_active) && chk.seg) {
    if (chk.seg.n >= 2 && chk.rxTx.length < 300) chk.rxTx.push(10 * Math.log10(chk.seg.s / chk.seg.n));
    chk.seg = null;
  }
  const tx = d.tx || {};
  if (chk.pend && !tx.keyed && tx.last_peak_db != null) { chk.srv.push({pk: tx.last_peak_db, gaps: tx.last_gaps || 0}); chk.pend = false; }
}

function chkTick() {
  if (!chk || !chk.running) return;
  const now = Date.now(), dt = now - chk.last;
  if (dt < 5000) chk.elapsed += dt; else chk.paused += dt;
  chk.last = now;
  const left = Math.max(0, chk.mins * 60000 - chk.elapsed);
  if (Math.floor(chk.elapsed / 1000) % 10 === 0) chkSave();
  if (!left) chkStop();
}

document.addEventListener('visibilitychange', () => {
  if (autoRun && autoRun.window && document.visibilityState === 'visible' && !(autoRun.lock && !autoRun.lock.released)) autoWake(autoRun);
  if (document.visibilityState === 'visible') specKick();
});

function chkStart(mins) {
  chk = chkNew(mins);
  chk.nodeStart = null;
  api('/api/node/counters').then((d) => { if (chk) chk.nodeStart = d; });
  chkSave(); chkTick();
  appStats(true);
}

function chkSummary(c) {
  const rx = accSum(c.rx), tx = accSum(c.tx);
  const lv = c.rxTx.slice().sort((a, b) => a - b);
  return {at: Date.now(), mins: Math.round(c.elapsed / 6000) / 10, paused: Math.round(c.paused / 1000),
    minutes: chkSlotsSummary(c.slots || []),
    pttRtt: chkMed(c.rtt || []), piAudio: chkMed(c.audioMs || []), node: chkNodeCheck(c), pi: chkPiSummary(c),
    rx: Object.assign(rx, {nTx: lv.length, spread: lv.length >= 2 ? lv[lv.length - 1] - lv[0] : null,
      quietest: lv.length ? lv[0] : null, loudest: lv.length ? lv[lv.length - 1] : null,
      hum: c.humN ? c.hum / c.humN : null, drops: c.drops, dropsMin: c.elapsed ? c.drops / (c.elapsed / 60000) : 0, tails: c.tails,
      dropS: c.dropS || 0, dropM: c.dropM || 0, dropL: c.dropL || 0, dropSil: Math.round((c.dropSilSec || 0) * 10) / 10, resets: c.resets || 0,
      load: c.loadN ? c.load / c.loadN : null, loadMax: c.loadN ? c.loadMax : null, outDrops: c.outDrops || 0, out: canSink() ? hsLabel('hs-out') : 'phone default'}),
    tx: Object.assign(tx, {nTx: c.txN, txSecs: Math.round(c.txSecs), deadman: c.deadman, timeout: c.timeout, denied: c.denied,
      gapTx: c.srv.filter((x) => x.gaps > 0).length, srvN: c.srv.length, srvPeak: c.srv.length ? Math.max(...c.srv.map((x) => x.pk)) : null, hsPtt: c.hsPtt || 0, mic: hsLabel('hs-mic')})};
}

async function chkStop() {
  if (!chk) return;
  const now = Date.now();
  if (now - chk.last < 5000) chk.elapsed += now - chk.last;
  chk.running = false;
  appStats(false);
  chk.nodeEnd = await api('/api/node/counters');
  const r = chkSummary(chk);
  chk = null; chkSave();
  try {
    const prev = localStorage.getItem('nlCheckLast');
    if (prev) localStorage.setItem('nlCheckPrev', prev);
    localStorage.setItem('nlCheckLast', JSON.stringify(r));
  } catch (e) {}
  if (autoRun && autoRun.wait) { const w = autoRun.wait; autoRun.wait = null; autoRun.window = false; w(r); }
}

const db0 = (x) => (x == null || x <= -119 ? '-' : Math.round(x) + ' dBFS');

const JIT_STEPS = [150, 250, 500, 1000], TXB_STEPS = [60, 120, 200, 300];
const nextStep = (steps, v) => steps.find((x) => x > Number(v)) || null;
const prevStep = (steps, v) => steps.slice().reverse().find((x) => x < Number(v)) || null;

// Suggestions are sorted by tier: 0 loses or distorts audio, 1 level, 2 noise and filters, 3 information.
// At most CHK_MAX_CHANGES changes carry an Apply button; the rest are marked Later, so each change is
// judged on its own in the next check. Levels are judged only after CHK_MIN_SPEECH seconds of speech.
const CHK_MIN_SPEECH = 5, CHK_MAX_CHANGES = 2;

function appBuf() {
  if (!appAudio()) return null;
  const d = appInfo() || {};
  let ok = false;
  try { ok = typeof NodeTalkerApp.setBufferMs === 'function'; } catch (e) {}
  return {ms: Number(d.bufferMs) || 300, ok: ok};
}

function appSet(v) {
  try { return !!NodeTalkerApp.setBufferMs(Number(v.bufferMs)); } catch (e) { return false; }
}

function balGain(cfg, side) {
  const c = cfg || {}, fav = c[side + '_gain_fav'];
  if (fav != null) return Number(fav) || 0;
  return c.tune_enabled ? Number(c[side + '_gain_db']) || 0 : 0;
}

function chkSuggest(r, cfg) {
  const R = r.rx, T = r.tx, c = cfg || {}, mg = Number(mic.gain) || 0;
  const rxFav = c.rx_gain_fav != null, txFav = c.tx_gain_fav != null;
  const rxGain = balGain(c, 'rx'), txGain = balGain(c, 'tx');
  const items = [];
  const add = (tier, text, change) => items.push({tier: tier, text: text, change: change || null});
  const node = (tier, text, change) => add(tier, text, change && Object.assign({node: true}, change));
  const gainChange = (tier, text, change) => {
    const fav = change.rx_gain_db !== undefined ? rxFav : txFav;
    if (fav) add(tier, 'A favorite with its own gain is connected, so the gain in Setup has no effect; make this change in that favorite instead. ' + text);
    else node(tier, text, change);
  };
  const rxOk = (R.actSecs || 0) >= CHK_MIN_SPEECH, txOk = (T.actSecs || 0) >= CHK_MIN_SPEECH;
  const clipping = R.clipPct > 1;
  const agcSuggest = R.spread != null && R.spread >= 10 && c.rx_agc === false;

  // Tier 0: audio that is lost, cut or distorted.
  if (clipping) gainChange(0, 'Received audio hit full scale ' + R.clipPct.toFixed(1) + ' % of the time: lower RX gain by 3 dB'
    + (c.rx_agc ? '' : ' or turn on Automatic level') + '.', {tune_enabled: true, rx_gain_db: Math.max(-12, rxGain - 3)});
  const ab = appBuf();
  if (R.dropsMin >= 0.5) {
    const j = nextStep(JIT_STEPS, ab ? ab.ms : (c.tune_enabled ? c.jitter_ms : 250));
    if (j && ab && ab.ok) add(0, R.drops + ' dropouts: raise the app\'s receive buffer to ' + (j / 1000) + ' s.', {app: {bufferMs: j}});
    else if (j && ab) add(0, R.drops + ' dropouts: raise the receive buffer in the app\'s Audio settings to ' + (j / 1000) + ' s.');
    else if (j) node(0, R.drops + ' dropouts: raise the Listen buffer to ' + (j / 1000) + ' s.', {tune_enabled: true, jitter_ms: j});
    else add(0, R.drops + ' dropouts even with the largest receive buffer: the phone\'s connection is the problem (try Wi-Fi).');
  }
  if (R.drops === 0 && rxOk) {
    const lo = prevStep(JIT_STEPS, ab ? ab.ms : (c.tune_enabled ? c.jitter_ms : 250));
    if (lo && ab && ab.ok) add(2, 'No dropouts this check: lower the app\'s receive buffer to ' + (lo / 1000) + ' s to cut the delay.', {app: {bufferMs: lo}});
    else if (lo && !ab) node(2, 'No dropouts this check: lower the Listen buffer to ' + (lo / 1000) + ' s to cut the delay.', {tune_enabled: true, jitter_ms: lo});
  }
  const N = r.node;
  if (N && !N.available) add(3, 'Node cross-check unavailable: ' + N.why
    + (N.raw && N.raw.length ? ' First lines of rpt stats: ' + N.raw.slice(0, 6).join(' | ') : ''));
  else if (N && !N.match) add(0, 'The node counted ' + N.nodeKeyups + ' keyups but the phone sent ' + N.phoneKeyings + ': '
    + (N.phoneKeyings > N.nodeKeyups ? 'some transmissions did not reach the node. Check the link and the TX node in Setup.'
      : 'the node saw extra keyups from other sources.'));
  if (r.pi && r.pi.flags && r.pi.flags.length) add(0, 'The Pi reported ' + r.pi.flags.join(', ') + ' during the check. Check the power supply and cooling.');

  // Tier 1 and 2: received audio.
  if (agcSuggest) node(1, 'Stations differed by ' + Math.round(R.spread) + ' dB (target under 8 dB): turn on Automatic level.', {rx_agc: true});
  if (rxOk && !clipping && !agcSuggest && R.speech != null && R.speech < -24) {
    const d = clampStep(-19 - R.speech);
    gainChange(1, 'Received speech averaged ' + db0(R.speech) + ' (target -24 to -14 dB): raise RX gain by ' + d + ' dB'
      + (c.rx_agc ? ' (Automatic level is already at its limit)' : '') + '.', {tune_enabled: true, rx_gain_db: Math.min(12, rxGain + d)});
  }
  if (rxOk && !clipping && R.speech != null && R.speech > -14 && rxGain > -12) {
    const d = clampStep(R.speech + 19);
    gainChange(1, 'Received speech averaged ' + db0(R.speech) + ' (target -24 to -14 dB): lower RX gain by ' + d + ' dB.',
      {tune_enabled: true, rx_gain_db: Math.max(-12, rxGain - d)});
  }
  if (R.actSecs > 0 && !rxOk) add(3, 'Only ' + R.actSecs.toFixed(1) + ' s of received speech was measured: too little to judge RX levels.');
  if (R.hum != null && R.hum >= -25 && c.rx_hpf === false) node(2, 'Strong sound below 300 Hz (CTCSS tones or hum): turn on Cut below 300 Hz.', {rx_hpf: true});
  if (R.tails >= 2 && !Number(c.rx_gate)) node(2, R.tails + ' squelch tails got through: set the Squelch-tail gate to Light.', {rx_gate: 1});
  else if (R.tails >= 3 && Number(c.rx_gate) === 1) node(2, R.tails + ' squelch tails got through Light: try Strong.', {rx_gate: 2});
  if (R.loadMax != null && R.loadMax > 40 && c.rx_hpf && !(R.hum != null && R.hum >= -25)) {
    node(2, 'The Pi spent up to ' + Math.round(R.loadMax) + ' % of a core on RX cleanup: turn off Cut below 300 Hz to save the most.', {rx_hpf: false});
  }

  // Transmitted audio.
  if (!T.nTx) add(3, 'You didn\'t transmit during the check, so there is nothing to say about your audio yet.');
  else if (T.actSecs >= 0.4) {
    if (T.limPct >= 20 || T.peak > -1) {
      const d = clampStep(Math.max(T.peak + 4, (T.limAvg || 0) + 3, 3));
      add(0, 'Your audio was limited ' + Math.round(T.limPct) + ' % of the time: lower Mic gain by ' + d + ' dB.', {mic: {gain: Math.max(-12, mg - d)}});
    } else if (txOk && T.speech != null && T.speech < -24) {
      const d = Math.min(clampStep(-18 - T.speech), 24 - mg);
      if (d > 0) add(1, 'Your speech averaged ' + db0(T.speech) + ' (target -24 to -12 dB): raise Mic gain by ' + d + ' dB.', {mic: {gain: mg + d}});
    }
    if (!txOk) add(3, 'Only ' + T.actSecs.toFixed(1) + ' s of your speech was measured: too little to judge your levels. Talk for longer in the next check.');
    if (T.snr != null && T.snr < 15) {
      if (!mic.ns) add(2, 'Your background was only ' + Math.round(T.snr) + ' dB below your voice: turn on Noise suppression.', {mic: {ns: true}});
      else if (!Number(mic.gate)) add(2, 'Your background was only ' + Math.round(T.snr) + ' dB below your voice: set the Noise gate to Light.', {mic: {gate: 1}});
    }
    if (T.gatePct >= 10 && Number(mic.gate)) add(2, 'The noise gate closed ' + Math.round(T.gatePct) + ' % of the time while you talked: set it ' + (Number(mic.gate) === 2 ? 'to Light.' : 'Off.'), {mic: {gate: Number(mic.gate) - 1}});
    if (T.srvPeak != null && T.srvPeak > -1 && txGain > 0) gainChange(0, 'Your audio reached ' + db0(T.srvPeak) + ' at the Pi: lower TX gain by 3 dB.', {tx_gain_db: txGain - 3});
    if (T.srvN && T.gapTx / T.srvN >= 0.25) {
      const b = nextStep(TXB_STEPS, c.tune_enabled ? c.tx_buffer_ms : 120);
      if (b) node(0, T.gapTx + ' of ' + T.srvN + ' transmissions had gaps: raise the TX buffer to ' + b + ' ms.', {tune_enabled: true, tx_buffer_ms: b});
    }
    if (T.deadman >= 2) add(0, T.deadman + ' transmissions stopped because your audio stopped arriving: the phone\'s connection dropped out. Wi-Fi is steadier than mobile data.');
  }
  if (T.denied >= 2) add(3, 'Push-to-talk was refused ' + T.denied + ' times (the node was busy or someone else was transmitting).');

  // Order by tier, then cap the Apply buttons so only the first changes are offered at once.
  items.sort((a, b) => a.tier - b.tier);
  let changes = 0;
  items.forEach((it) => {
    if (!it.change) return;
    if (changes < CHK_MAX_CHANGES) changes++;
    else { it.change = null; it.text = 'Later: ' + it.text; }
  });
  return items.map((it) => ({text: it.text, change: it.change}));
}

async function setupCheck() {
  if ($('setup-dlg').open) return;
  const d = await api('/api/setup');
  if ($('setup-dlg').open) return;
  if (!d.ok || !d.pending || (!d.steps.length && !d.blocked.length)) return;
  const list = $('setup-steps');
  list.innerHTML = '';
  d.steps.forEach((s) => { const li = document.createElement('li'); li.textContent = s.text; list.appendChild(li); });
  $('setup-blocked').textContent = d.blocked.join(' ');
  $('setup-blocked').classList.toggle('hidden', !d.blocked.length);
  $('setup-ok').disabled = d.blocked.length > 0 || !d.steps.length;
  $('setup-ok').classList.remove('hidden');
  $('setup-later').textContent = 'Not now';
  $('setup-dlg-msg').textContent = '';
  $('setup-dlg').showModal();
}

async function setupApply() {
  $('setup-ok').disabled = true;
  note('setup-dlg-msg', '', 'Setting up. Asterisk restarts, so the links on this node drop for a moment...');
  const d = await post('/api/setup/apply', {});
  if (!d.ok) { $('setup-ok').disabled = false; note('setup-dlg-msg', 'err', d.error || 'Setup did not finish.'); return; }
  note('setup-dlg-msg', 'ok', d.message || 'Done.');
  $('setup-ok').classList.add('hidden');
  $('setup-later').textContent = 'Close';
  loadNode(); loadTx(); loadConfig();
}

// ---- Balancer: changes one setting at a time between one-minute measurements and puts it back if the audio gets worse ----
const BAL_LIVE_TARGET = -19, BAL_QUIET_MS = 5000, BAL_QUIET_MAX_MS = 120000, BAL_WATCH_MS = 3000;
let balOff = false, balBoot = false;
const BAL_ID = 'p' + Math.random().toString(36).slice(2, 12) + Date.now().toString(36).slice(-6);
function balAlive() {
  return !!(autoRun && !autoRun.stop);
}

// Each score counts only what its side's settings can change, so a kept or reverted trial reflects the change.
// RX: received level, clipping, dropouts, resets, squelch tails, station spread (Automatic level) and hum (300 Hz cut).
// TX: what TX gain and the TX buffer change, read at the Pi: gaps, peaks over -1 dBFS and the level after TX gain.
const BAL_SPREAD_OK = 8, BAL_HUM_OK = -25, BAL_TX_TARGET = -18;

function balRxScore(r) {
  const R = r.rx;
  let s = R.clipPct * 3 + R.dropsMin * 2 + (R.resets || 0) + (R.tails || 0) * 0.5;
  if (R.actSecs >= CHK_MIN_SPEECH && R.speech != null) s += Math.abs(BAL_LIVE_TARGET - R.speech);
  if (R.spread != null) s += Math.max(0, R.spread - BAL_SPREAD_OK) * 0.5;
  if (R.hum != null) s += Math.max(0, R.hum - BAL_HUM_OK) * 0.3;
  return s;
}

function balTxScore(r, cfg) {
  const T = r.tx;
  let s = T.srvN ? 10 * T.gapTx / T.srvN : 0;
  if (T.srvPeak != null && T.srvPeak > -1) s += (T.srvPeak + 1) * 3;
  if (T.actSecs >= CHK_MIN_SPEECH && T.speech != null) s += Math.abs(BAL_TX_TARGET - (T.speech + balGain(cfg, 'tx'))) * 0.5;
  return s;
}

// A gain change has a known effect on the level, so it is applied without a trial; a one-minute trial would mostly
// measure which stations talked. Filters, the gate, Automatic level and the buffers are put on trial.
const BAL_GAIN_KEYS = ['rx_gain_db', 'tx_gain_db', 'tune_enabled', 'node'];
function balIsGain(change) {
  const k = Object.keys(change || {});
  return k.length > 0 && k.every((x) => BAL_GAIN_KEYS.includes(x)) && (k.includes('rx_gain_db') || k.includes('tx_gain_db'));
}

const AUTO_WINDOW_MIN = 1, AUTO_SETTLE_MS = 300000, AUTO_GAP_MS = 240000, AUTO_CPU_PCT = 70, AUTO_CPU_SEC = 30;
const AUTO_WORSE = 2, AUTO_REJECT_MS = 1800000, AUTO_WATCH_SLOW_MS = 15000, POLL_STALL_MS = 20000;
let autoRun = null;
const autoUndo = {rx: null, tx: null}, autoPre = {rx: null, tx: null}, autoSig = {rx: '', tx: ''}, autoRejected = {rx: {}, tx: {}};

function autoOn(side) { return !balOff; }
function autoWanted() { return authed && !balOff; }
function autoKeys(side) { return side === 'rx' ? BAL_RX_KEYS : BAL_TX_KEYS; }
function autoAwakeNote() {
  if (!autoRun || !autoRun.window) return '';
  if (autoRun && autoRun.lock && !autoRun.lock.released) return '';
  const a = appInfo();
  if (a && a.keepScreenOn) return '';
  return ' The page cannot keep the screen on here (it needs HTTPS, or the app\'s Keep screen on), so the balancer pauses while the screen is off.';
}

function autoStatus(text) { const extra = autoAwakeNote(); ['rx', 'tx'].forEach((s) => { if (autoOn(s)) note(s + '-auto-msg', '', text + extra); }); }
function autoSettled() { return !!autoRun && Date.now() - autoRun.started >= AUTO_SETTLE_MS; }
function pollBusy() { return keyed || talking || !!(chk && chk.running); }

function pollEvery(fn, fast, slow) {
  setTimeout(async () => {
    try { await Promise.race([fn(), sleep(POLL_STALL_MS)]); } catch (e) {}
    pollEvery(fn, fast, slow);
  }, NET.delay(autoSettled() && !pollBusy() ? slow : fast));
}

function autoBlock() {
  if (!authed) return 'log in to Node Talker';
  if (!playing) return 'Listen is off. The balancer measures only while you listen';
  if (keyed || talking) return 'you are transmitting';
  if (appAudio() && !appStatsOk()) return 'this app version cannot report its audio: update Node Talker Mobile, or switch the app to Page audio';
  if (chk && chk.running && !(autoRun && autoRun.window)) return 'a check is running';
  return '';
}

function autoPauseLoad(run, why) {
  if (autoRun !== run || run.pause) return;
  run.pause = why;
  if (run.window && chk && chk.running) chkStop();
}

async function autoWatchTick(run) {
  if (run.window && !playing) { run.cut = true; if (chk && chk.running) chkStop(); return; }
  if (!run.window && !run.pause && (run.rest || !playing)) return;
  if (autoSettled() && !run.window && Date.now() - (run.lastWatch || 0) < AUTO_WATCH_SLOW_MS) return;
  run.lastWatch = Date.now();
  const d = await api('/api/load');
  if (autoRun !== run || !d.ok) return;
  if (d.breach) { autoPauseLoad(run, 'the Pi is under load (' + d.breach + ')'); return; }
  if (d.cpu_pct != null && d.cpu_pct > AUTO_CPU_PCT) {
    run.hot = run.hot || Date.now();
    if (Date.now() - run.hot >= AUTO_CPU_SEC * 1000) autoPauseLoad(run, 'CPU above ' + AUTO_CPU_PCT + ' % for ' + AUTO_CPU_SEC + ' s');
  } else {
    run.hot = 0;
    run.pause = null;
  }
}

async function autoWake(run) {
  if (run.lock && !run.lock.released) return;
  try {
    if ('wakeLock' in navigator && document.visibilityState === 'visible') {
      const l = await navigator.wakeLock.request('screen');
      if (autoRun === run && run.window) run.lock = l; else l.release();
    }
  } catch (e) {}
}

function autoUnwake(run) {
  try { if (run.lock) run.lock.release(); } catch (e) {}
  run.lock = null;
}

function autoRelease(run) {
  if (!run.leased) return;
  run.leased = false;
  post('/api/balance/lease', {id: BAL_ID, release: true});
}

const AUTO_IDLE_MAX = 3, AUTO_REST_MS = 1800000;
const balSeen = {links: null, cfg: null};
function autoNudge() {
  if (!autoRun) return;
  autoRun.idle = 0;
  autoRun.rest = false;
}

function balSeeLinks(nodes) {
  const old = balSeen.links;
  if (old && nodes.every((n) => old.includes(n))) return;
  balSeen.links = nodes.slice();
  if (old) autoNudge();
}

function balSeeCfg(cfg) {
  const sig = JSON.stringify(BAL_RX_KEYS.concat(BAL_TX_KEYS, ['tune_enabled']).map((k) => cfg[k]));
  const old = balSeen.cfg;
  balSeen.cfg = sig;
  if (old !== null && old !== sig) autoNudge();
}

function autoCount(run, got) {
  if (got.includes('change')) run.idle = 0;
  else if (got.includes('none')) run.idle++;
  return run.idle >= AUTO_IDLE_MAX;
}

async function autoRest(run) {
  run.rest = true;
  const end = Date.now() + AUTO_REST_MS;
  while (autoRun === run && run.rest && Date.now() < end) await sleep(1000);
  run.rest = false;
}

function autoWindow(run) {
  return new Promise((resolve) => {
    run.wait = resolve;
    run.window = true;
    run.cut = false;
    autoWake(run).then(() => { if (autoRun === run && run.window) autoStatus('Measuring for ' + AUTO_WINDOW_MIN + ' min...'); });
    chkStart(AUTO_WINDOW_MIN);
    if (chk) chk.guide = false;
    if (!chk || !chk.running) { run.window = false; run.wait = null; resolve(null); }
  });
}

async function autoSleep(run, ms) {
  for (let t = 0; t < ms && autoRun === run; t += 1000) await sleep(1000);
}

function autoSigOf(change) {
  return JSON.stringify(Object.keys(change).filter((k) => k !== 'node').sort().map((k) => [k, change[k]]));
}

async function autoStep(side, r, cfg) {
  const msg = side + '-auto-msg';
  const act = side === 'rx' ? r.rx.actSecs : r.tx.actSecs;
  if (!(act >= CHK_MIN_SPEECH)) { note(msg, '', 'Not enough ' + (side === 'rx' ? 'received' : 'transmitted') + ' speech this minute to judge.'); return 'nodata'; }
  const score = side === 'rx' ? balRxScore(r) : balTxScore(r, cfg);
  if (autoUndo[side]) {
    if (score > autoPre[side] + AUTO_WORSE) {
      await balRevert(autoUndo[side]);
      autoRejected[side][autoSig[side]] = Date.now() + AUTO_REJECT_MS;
      note(msg, 'warn', 'The last change made it worse, so it was put back. It is not tried again for 30 min.');
    } else note(msg, 'ok', 'The last change is kept.');
    autoUndo[side] = null;
    return 'change';
  }
  const hit = balPick(r, cfg, autoKeys(side), autoRejected[side]);
  if (!hit) { note(msg, '', 'Nothing to change this minute.'); return 'none'; }
  if (!(await balQuiet())) return 'change';
  await balEnsureSnap(autoRun);
  const res = await balApply(hit.change);
  if (!res.ok) { note(msg, 'err', res.error || 'Could not save.'); return 'change'; }
  balRefreshSnap();
  if (balIsGain(hit.change)) { note(msg, 'ok', new Date().toLocaleTimeString() + ': ' + hit.text + ' Applied; a gain change is not put on trial.'); return 'change'; }
  autoUndo[side] = res.undo;
  autoPre[side] = score;
  autoSig[side] = autoSigOf(hit.change);
  note(msg, '', new Date().toLocaleTimeString() + ': ' + hit.text + ' On trial until the next check.');
  return 'change';
}

async function autoLoop(run) {
  while (autoRun === run && autoWanted()) {
    if (run.pause) { autoStatus('Paused: ' + run.pause + '. It resumes when the Pi settles.'); await autoSleep(run, 5000); continue; }
    const why = autoBlock();
    if (why) { if (!playing) autoRelease(run); autoStatus('Waiting: ' + why + '.'); await autoSleep(run, 3000); continue; }
    const lease = await post('/api/balance/lease', {id: BAL_ID});
    if (autoRun !== run) return;
    if (lease.ok && !lease.owner) { autoStatus('Waiting: another phone is balancing this node.'); await autoSleep(run, 10000); continue; }
    run.leased = !!lease.owner;
    const r = await autoWindow(run);
    autoUnwake(run);
    if (autoRun !== run || !r || run.pause || run.cut) continue;
    const cur = await api('/api/config');
    if (!cur.config) { autoStatus('Could not read the settings. Trying again.'); await autoSleep(run, 5000); continue; }
    if (cur.config.balancer_off) { balOff = true; autoStop(); return; }
    const got = [];
    if (autoOn('rx')) got.push(await autoStep('rx', r, cur.config));
    if (autoOn('tx') && autoRun === run) got.push(await autoStep('tx', r, cur.config));
    if (autoRun !== run) continue;
    if (autoCount(run, got)) {
      autoRelease(run);
      autoStatus('Nothing to change in ' + AUTO_IDLE_MAX + ' checks: resting for ' + (AUTO_REST_MS / 60000) + ' min, or until you connect to another node or change a setting.');
      await autoRest(run);
    } else if (autoSettled()) {
      autoStatus('Settled: checking every ' + (AUTO_GAP_MS / 60000 + AUTO_WINDOW_MIN) + ' min.');
      await autoSleep(run, AUTO_GAP_MS);
    }
  }
  if (autoRun === run) autoStop();
}

function autoStart() {
  if (autoRun) return;
  const run = {started: Date.now(), stop: false, wait: null, window: false, hot: 0, pause: null, lock: null, watch: null, idle: 0, rest: false, cut: false, leased: false};
  autoRun = run;
  run.watch = setInterval(() => autoWatchTick(run), BAL_WATCH_MS);
  autoStatus('Starting...');
  balEnsureSnap(run);
  autoLoop(run);
}

async function balEnsureSnap(run) {
  const s = await api('/api/balance');
  if ((!run || autoRun === run) && s.ok && !s.snapshot) { const sn = await post('/api/balance/snapshot', {}); if (sn.ok) balAppSave(); }
  balRefreshSnap();
}

function autoSync() {
  if (autoWanted() && !autoRun) autoStart();
  else if (!autoWanted() && autoRun) autoStop();
}

async function autoBootCheck() {
  if (!authed || balBoot) return;
  balBoot = true;
  try {
    const d = await api('/api/config');
    if (d.config) { balOff = !!d.config.balancer_off; balSeeCfg(d.config); autoSync(); }
  } finally { balBoot = false; }
}

async function balRefreshSnap() {
  if (!authed) return;
  const d = await api('/api/balance');
  const open = !!(d.ok && d.snapshot);
  $('exp-open').classList.toggle('hidden', !open);
  if (open) $('exp-open-msg').textContent = 'The balancer changed settings (saved ' + new Date(d.snapshot.at * 1000).toLocaleString() + '). Restore the original settings, or keep the changes.';
}

function balInit() {
  $('cd-chk').querySelector('.fold-btn').addEventListener('click', balRefreshSnap);
  $('exp-restore').addEventListener('click', async () => {
    const d = await post('/api/balance/restore', {});
    if (d.ok) balAppRestore();
    loadConfig();
    note('exp-msg', d.ok ? 'ok' : 'err', d.ok ? (d.message || 'Put back.') : (d.error || 'Could not restore.'));
    balRefreshSnap();
  });
  $('exp-keep').addEventListener('click', async () => {
    await post('/api/balance/keep', {});
    balAppForget();
    note('exp-msg', 'ok', 'Changes kept.');
    balRefreshSnap();
  });
  setInterval(autoBootCheck, 60000);
}

function autoStop() {
  const run = autoRun;
  if (!run) return;
  autoRun = null;
  clearInterval(run.watch);
  autoUnwake(run);
  if (run.window && chk && chk.running) chkStop();
  if (run.wait) { const w = run.wait; run.wait = null; w(null); }
  post('/api/balance/lease', {id: BAL_ID, release: true});
  ['rx', 'tx'].forEach((s) => note(s + '-auto-msg', '', balOff ? 'The balancer is turned off in Setup. Changes are kept; Restore original settings in the Balancer card undoes them.' : 'Stopped. Changes are kept; Restore original settings in the Balancer card undoes them.'));
}

function balPick(r, cfg, keys, rejected) {
  const now = Date.now();
  return chkSuggest(r, cfg || {}).find((x) => x.change && !x.change.mic
    && (!keys || (Object.keys(x.change).every((k) => k === 'node' || k === 'tune_enabled' || keys.includes(k))
      && Object.keys(x.change).some((k) => keys.includes(k))))
    && !(rejected && (rejected[autoSigOf(x.change)] || 0) > now)) || null;
}

async function balRevert(undo) {
  if (!undo) return;
  if (undo.app) appSet(undo.app);
  const cfg = Object.assign({}, undo);
  delete cfg.app;
  if (Object.keys(cfg).length) await post('/api/config', cfg);
  loadConfig();
}

// Turning on Adjust audio levels makes every level setting take effect. The ones the change does not set
// are pinned to the values that were in effect while it was off, so only the change itself is heard.
const BAL_TUNE_OFF = {rx_gain_db: 0, tx_gain_db: 0, jitter_ms: 250, tx_buffer_ms: 120};

function balBody(change, cfg) {
  const body = {};
  if (change.tune_enabled && !cfg.tune_enabled) Object.assign(body, BAL_TUNE_OFF);
  Object.keys(change).filter((k) => k !== 'node').forEach((k) => { body[k] = change[k]; });
  return body;
}

async function balApply(change) {
  if (change.app) {
    const old = (appInfo() || {}).bufferMs;
    if (!appSet(change.app)) return {ok: false, error: 'The app did not take the change.'};
    return {ok: true, undo: {app: {bufferMs: old}}};
  }
  const cur = await api('/api/config');
  if (!cur.config) return {ok: false, error: cur.error || 'Could not read the settings.'};
  const body = balBody(change, cur.config), undo = {};
  Object.keys(body).forEach((k) => { undo[k] = cur.config[k]; });
  const res = await post('/api/config', body);
  if (!res.ok) return {ok: false, error: res.error || 'Could not save.'};
  loadConfig();
  return {ok: true, undo: undo};
}

// Quiet means no audio on the channel and no transmission, read from the Pi, for BAL_QUIET_MS.
async function balQuiet() {
  const start = Date.now();
  let since = start;
  while (balAlive()) {
    const s = await api('/api/status');
    if (keyed || s.ok === false || s.audio_active || (s.tx && s.tx.keyed)) since = Date.now();
    if (Date.now() - since >= BAL_QUIET_MS) return true;
    if (Date.now() - start >= BAL_QUIET_MAX_MS) return false;
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  return false;
}

const BAL_APP_KEY = 'nlBalApp';
function balAppSave() {
  const ab = appBuf();
  if (!ab || !ab.ok) return;
  try { if (localStorage.getItem(BAL_APP_KEY) == null) localStorage.setItem(BAL_APP_KEY, String(ab.ms)); } catch (e) {}
}
function balAppForget() {
  try { localStorage.removeItem(BAL_APP_KEY); } catch (e) {}
}
function balAppRestore() {
  let ms = null;
  try { ms = Number(localStorage.getItem(BAL_APP_KEY)); } catch (e) {}
  balAppForget();
  const ab = appBuf();
  if (ms && ab && ab.ok && ab.ms !== ms) appSet({bufferMs: ms});
}
const BAL_RX_KEYS = ['rx_gain_db', 'rx_hpf', 'rx_agc', 'rx_gate', 'jitter_ms', 'app'], BAL_TX_KEYS = ['tx_gain_db', 'tx_buffer_ms'];

function chkPad(n) { return String(n).padStart(2, '0'); }

// Settings Node Talker Mobile reports, when it provides NodeTalkerApp.audioInfo(). It returns JSON:
// {output: 'earpiece'|'speaker', bufferMs, voiceMic, micRate, volume: {now, max}, batteryFree, keepScreenOn}.
// Any field can be missing; unknown fields are shown as they are.
function appInfo() {
  try {
    if (window.NodeTalkerApp && typeof NodeTalkerApp.audioInfo === 'function') {
      const d = JSON.parse(NodeTalkerApp.audioInfo() || 'null');
      return d && typeof d === 'object' ? d : null;
    }
  } catch (e) {}
  return null;
}

function appRows(add) {
  let ver = '';
  try { ver = typeof NodeTalkerApp.version === 'function' ? String(NodeTalkerApp.version() || '') : ''; } catch (e) {}
  const onOff = (b) => (b ? 'on' : 'off');
  add('App version', ver || 'not reported');
  add('Audio', appAudio() ? 'App audio (keeps playing with the screen locked)' : 'Page audio (as in a browser)', true);
  const d = appInfo();
  if (!d) { add('App settings', 'not reported by this app version (it needs audioInfo)'); return; }
  const known = {
    output: ['Output', (v) => (v === 'earpiece' ? 'Earpiece / call volume' : v === 'speaker' ? 'Speaker / media volume' : String(v)), true],
    bufferMs: ['Receive buffer', (v) => v + ' ms', true],
    voiceMic: ['Phone\'s echo and noise filter', onOff, true],
    rxClean: ['Phone also cleans received audio', onOff, true],
    txClean: ['Sent audio: fixed clean-up instead of the Mic settings', onOff, true],
    micOpts: ['Sent audio follows the Mic settings on this page', (v) => (v ? 'yes' : 'no'), true],
    micRate: ['Microphone rate', (v) => v + ' Hz'],
    volume: ['Phone volume (stream in use)', (v) => (v && typeof v === 'object' ? v.now + ' of ' + v.max : String(v)), true],
    batteryFree: ['Battery saver', (v) => (v ? 'lets the app run in the background' : 'may stop the app when the screen is off'), true],
    keepScreenOn: ['Keep the screen on', onOff, true],
  };
  Object.keys(d).forEach((k) => {
    const f = known[k];
    if (f) add(f[0], f[1](d[k]), f[2]);
    else add(k, typeof d[k] === 'object' ? JSON.stringify(d[k]) : String(d[k]));
  });
}

function btInfo() {
  try {
    if (window.NodeTalkerApp && typeof NodeTalkerApp.bluetoothInfo === 'function') {
      const d = JSON.parse(NodeTalkerApp.bluetoothInfo() || 'null');
      return d && typeof d === 'object' ? d : null;
    }
  } catch (e) {}
  return null;
}

const BT_KINDS = {a2dp: 'music (A2DP)', sco: 'call headset (SCO)', hearing_aid: 'hearing aid', ble_headset: 'LE Audio headset',
  ble_speaker: 'LE Audio speaker', ble_broadcast: 'LE Audio broadcast', other: 'other Bluetooth audio'};
const BT_COMM = {a2dp: 'music (A2DP)', sco: 'call headset (SCO)', ble_headset: 'LE Audio headset', ble_speaker: 'LE Audio speaker', hearing_aid: 'hearing aid'};

function btRows() {
  if (!window.NodeTalkerApp) return null;
  const d = btInfo();
  if (!d) return [['Bluetooth', 'not reported by this app version (it needs bluetoothInfo)']];
  const rows = [];
  const yn = (b) => (b ? 'yes' : 'no');
  rows.push(['Bluetooth hardware', d.bluetooth ? (d.ble ? 'classic and low energy' : 'classic only') : 'none']);
  const devs = Array.isArray(d.devices) ? d.devices : [];
  rows.push(['Bluetooth audio devices', devs.length ? String(devs.length) : 'none connected']);
  devs.forEach((v, i) => {
    const dir = v.out && v.in ? 'output and microphone' : v.in ? 'microphone' : 'output';
    const parts = [BT_KINDS[v.kind] || String(v.kind), dir];
    if (Array.isArray(v.rates) && v.rates.length) parts.push(v.rates.join('/') + ' Hz');
    if (Array.isArray(v.channels) && v.channels.length) parts.push(v.channels.join('/') + ' ch');
    if (Array.isArray(v.encodings) && v.encodings.length) parts.push(v.encodings.join('/'));
    rows.push(['Device ' + (i + 1) + (v.name ? ': ' + v.name : ''), parts.join(', ')]);
  });
  if (d.comm !== undefined) rows.push(['Call audio goes to', d.comm ? (BT_COMM[d.comm] || String(d.comm)) : 'not Bluetooth (or not reported)']);
  rows.push(['Bluetooth call audio (SCO) on', yn(d.sco_on)]);
  rows.push(['Bluetooth music audio (A2DP) on', yn(d.a2dp_on)]);
  rows.push(['Call audio over Bluetooth allowed when idle', yn(d.sco_available)]);
  rows.push(['Phone audio mode', String(d.mode || '')]);
  if (d.media) rows.push(['Media volume', d.media.now + ' of ' + d.media.max]);
  if (d.call) rows.push(['Call volume', d.call.now + ' of ' + d.call.max]);
  if (d.last) rows.push(['Last change since the app opened', (d.last.name || 'a device') + (d.last.connected ? ' connected' : ' disconnected') + ' at ' + new Date(d.last.at).toLocaleTimeString()]);
  else rows.push(['Last change since the app opened', 'none']);
  return rows;
}

function btDetail() {
  try {
    if (window.NodeTalkerApp && typeof NodeTalkerApp.bluetoothDetail === 'function') {
      const d = JSON.parse(NodeTalkerApp.bluetoothDetail() || 'null');
      return d && typeof d === 'object' ? d : null;
    }
  } catch (e) {}
  return null;
}

const BT_FEAT = {supported: 'yes', not_supported: 'no', unknown: 'unknown', not_reported: 'not reported by this Android version'};
const BT_PROF = {headset: 'Call headset (HFP)', a2dp: 'Music (A2DP)', hearing_aid: 'Hearing aid', le_audio: 'LE Audio'};
const BT_CLASS = {audio_video: 'audio', phone: 'phone', computer: 'computer', wearable: 'wearable', health: 'health', peripheral: 'peripheral', networking: 'networking', other: 'other'};
const BT_LINK = {classic: 'classic', le: 'low energy', dual: 'classic and low energy', unknown: 'unknown'};

function btDetailRows(d) {
  const rows = [];
  const a = d.adapter || {};
  rows.push(['Bluetooth is', a.on ? 'on' : (a.state === 'none' ? 'not present' : 'off (' + String(a.state || '').replace(/_/g, ' ') + ')')]);
  if (a.name) rows.push(['Phone\'s Bluetooth name', a.name]);
  rows.push(['LE Audio supported', BT_FEAT[a.le_audio] || String(a.le_audio || '')]);
  rows.push(['LE Audio broadcast supported', BT_FEAT[a.le_broadcast] || String(a.le_broadcast || '')]);
  (Array.isArray(d.profiles) ? d.profiles : []).forEach((p) => {
    const label = (BT_PROF[p.name] || String(p.name)) + ' connected to';
    rows.push([label, p.devices === null ? 'not readable' : (p.devices && p.devices.length ? p.devices.map((x) => x || 'a device').join(', ') : 'nothing')]);
  });
  const b = Array.isArray(d.bonded) ? d.bonded : [];
  rows.push(['Paired devices', b.length ? String(b.length) : 'none']);
  b.forEach((v, i) => rows.push(['Paired ' + (i + 1) + (v.name ? ': ' + v.name : ''), (BT_CLASS[v.class] || String(v.class)) + ', ' + (BT_LINK[v.link] || String(v.link))]));
  return rows;
}

function phoneTable(rows) {
  const t = document.createElement('table'); t.className = 'chk-t';
  rows.forEach(([k, v, star]) => {
    const tr = document.createElement('tr');
    const a = document.createElement('td'); a.textContent = k + (star ? ' *' : '');
    const b = document.createElement('td'); b.textContent = v;
    tr.appendChild(a); tr.appendChild(b); t.appendChild(tr);
  });
  return t;
}

async function phoneRows() {
  const rows = [];
  const app = appAudio(), appT = appTalk();
  const add = (k, v, star, notInApp, notInAppTalk) => rows.push([k, v + ((app && notInApp) || (appT && notInAppTalk) ? ' (not used: app audio)' : ''), !!star]);
  const md = navigator.mediaDevices;
  add('Page is secure (https)', window.isSecureContext ? 'yes' : 'no: microphone and device names are blocked');
  add('Network', navigator.onLine ? 'online' : 'offline');
  add('Sound system rate', ctx ? ctx.sampleRate + ' Hz, ' + ctx.state : 'starts when Listen is pressed', false, true);
  if (ctx && typeof ctx.baseLatency === 'number') add('Playback latency', Math.round(ctx.baseLatency * 1000) + ' ms', false, true);
  add('Output picking', canSink() ? 'supported' : 'not supported: phone default only', false, true);
  add('Output in use', canSink() ? (hsLabel('hs-out') || 'phone default') : 'phone default', true, true);
  let list = [];
  try { list = md && md.enumerateDevices ? await md.enumerateDevices() : []; } catch (e) { list = []; }
  const ins = list.filter((d) => d.kind === 'audioinput');
  const outs = list.filter((d) => d.kind === 'audiooutput');
  add('Microphones found', ins.length ? ins.length + (ins.some((d) => d.label) ? '' : ' (names appear once the mic is allowed)') : 'none', true);
  add('Output devices found', outs.length ? String(outs.length) : 'none', true);
  add('Microphone in use', hsLabel('hs-mic') || 'Default (follows Android)', true, false, true);
  const sup = md && md.getSupportedConstraints ? md.getSupportedConstraints() : {};
  add('Browser can do echo cancel / noise suppress / auto gain', ['echoCancellation', 'noiseSuppression', 'autoGainControl'].map((k) => (sup[k] ? 'yes' : 'no')).join(' / '), false, false, true);
  const micApp = !!(appT && (appInfo() || {}).micOpts), viaOs = micApp ? ' (done by the phone\'s voice microphone, if its echo and noise filter is on)' : '';
  add('Leveler', mic.lev ? 'on' : 'off', true, false, !micApp);
  add('Automatic gain', (mic.agc ? 'on' : 'off') + (mic.agc ? viaOs : ''), true, false, !micApp);
  add('Noise suppression', (mic.ns ? 'on' : 'off') + (mic.ns ? viaOs : ''), true, false, !micApp);
  add('Echo cancellation', (mic.ec ? 'on' : 'off') + (mic.ec ? viaOs : ''), true, false, !micApp);
  add('Voice filter / Radio voice', (mic.hp ? 'filter on' : 'filter off') + ' / ' + (mic.eq ? 'radio voice on' : 'radio voice off'), true, false, !micApp);
  add('Noise gate', ['Off', 'Light', 'Strong'][Number(mic.gate) || 0], true, false, !micApp);
  add('Mic gain (this page)', (mic.gain > 0 ? '+' : '') + mic.gain + ' dB', true);
  const ai = appInfo();
  if (!(ai && ai.volume != null)) add('Phone media volume', 'not readable from a web page', true);
  const ar = [];
  if (window.NodeTalkerApp) appRows((k, v, star) => ar.push([k, v, !!star]));
  return {rows: rows, app: ar, bt: btRows() || [], btd: btDetail()};
}

async function phoneRefresh() {
  const p = await phoneRows();
  const body = $('phone-body');
  body.innerHTML = '';
  body.appendChild(phoneTable(p.rows));
  if (window.NodeTalkerApp) {
    const h = document.createElement('h3'); h.style.margin = '12px 0 4px'; h.textContent = 'Node Talker Mobile';
    body.appendChild(h);
    body.appendChild(phoneTable(p.app));
  }
  if (p.bt.length) {
    const h = document.createElement('h3'); h.style.margin = '12px 0 4px'; h.textContent = 'Bluetooth';
    body.appendChild(h);
    body.appendChild(phoneTable(p.bt));
    if (p.btd && p.btd.granted) {
      const h2 = document.createElement('h3'); h2.style.margin = '12px 0 4px'; h2.textContent = 'Bluetooth detail';
      body.appendChild(h2);
      body.appendChild(phoneTable(btDetailRows(p.btd)));
    } else if (p.btd && typeof NodeTalkerApp.bluetoothDetailAsk === 'function') {
      const row = document.createElement('div'); row.className = 'row';
      const btn = document.createElement('button'); btn.className = 'btn'; btn.type = 'button';
      btn.textContent = 'Show more Bluetooth detail';
      btn.addEventListener('click', () => { try { NodeTalkerApp.bluetoothDetailAsk(); } catch (e) {} });
      row.appendChild(btn);
      body.appendChild(row);
      const note = document.createElement('p'); note.className = 'muted small';
      note.textContent = 'Asks Android for the Bluetooth permission (nearby devices) to read the adapter, the connected profiles and the paired devices. Read-only: nothing is changed or connected.';
      body.appendChild(note);
    }
  }
  sum('phone', (p.rows.length + p.app.length + p.bt.length + (p.btd && p.btd.granted ? btDetailRows(p.btd).length : 0)) + ' items');
}

// The Data card: one file with every number, built here and downloaded. Nothing is shown on the page and
// nothing goes through the clipboard, so nothing is cut short.
async function dataDownload() {
  const btn = $('data-dl');
  btn.disabled = true;
  note('data-msg', '', 'Collecting...');
  const read = (k) => { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } };
  let ver = '';
  try { ver = window.NodeTalkerApp && typeof NodeTalkerApp.version === 'function' ? String(NodeTalkerApp.version() || '') : ''; } catch (e) {}
  const doc = {format: 'nodetalker-data', version: '__VERSION__', saved: new Date().toISOString(), mode: appAudio() ? 'app' : 'page',
    page: {mic: mic, play: play, ptt: ptt, headset: hs, balancer_off: balOff},
    check: {format: 'nodetalker-check', summary: read('nlCheckLast'), previous: read('nlCheckPrev'), running: chk && chk.running ? chk : null},
    app: window.NodeTalkerApp ? {version: ver, info: appInfo()} : null, pi: {}};
  const paths = {config: '/api/config', status: '/api/status', rxhealth: '/api/rxhealth?all=1',
    kerchunks: '/api/kerchunks', balance: '/api/balance', load: '/api/load', tx: '/api/tx', log: '/api/log'};
  for (const k of Object.keys(paths)) {
    try { doc.pi[k] = await api(paths[k]); } catch (e) { doc.pi[k] = {ok: false, error: String((e && e.message) || e)}; }
  }
  const cfg = doc.pi.config && doc.pi.config.config;
  if (doc.check.summary) doc.check.suggestions = chkSuggest(doc.check.summary, cfg).map((x) => ({tier: x.tier, text: x.text, change: x.change}));
  try { doc.phone = await phoneRows(); } catch (e) { doc.phone = {error: String(e)}; }
  const text = JSON.stringify(doc, null, 1);
  const d = new Date(), kb = Math.max(1, Math.round(text.length / 1024));
  const name = 'nodetalker-data-' + d.getFullYear() + chkPad(d.getMonth() + 1) + chkPad(d.getDate()) + '-' + chkPad(d.getHours()) + chkPad(d.getMinutes()) + '.json';
  btn.disabled = false;
  if (window.NodeTalkerApp) {
    let canSave = false;
    try { canSave = typeof NodeTalkerApp.saveFile === 'function'; } catch (e) {}
    if (!canSave) { note('data-msg', 'err', 'This app version can\'t save the file: update Node Talker Mobile, or download it from a browser.'); return; }
    let ok = false;
    try { ok = !!NodeTalkerApp.saveFile(name, 'application/json', text); } catch (e) { ok = false; }
    note('data-msg', ok ? 'ok' : 'err', ok ? 'Pick where to save ' + name + ' (' + kb + ' kB).' : 'The app could not save the file.');
    if (ok) sum('data', 'last ' + d.toLocaleTimeString());
    return;
  }
  const url = URL.createObjectURL(new Blob([text], {type: 'application/json'}));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
  note('data-msg', 'ok', 'Downloaded ' + name + ' (' + kb + ' kB).');
  sum('data', 'last ' + d.toLocaleTimeString());
}

function chkInit() {
  try { localStorage.removeItem('nlCheck'); } catch (e) {}
  chk = null;
  setInterval(chkTick, 1000);
  $('data-dl').addEventListener('click', dataDownload);
  $('log-copy').addEventListener('click', logCopy);
  $('setup-ok').addEventListener('click', setupApply);
  $('setup-later').addEventListener('click', () => $('setup-dlg').close());
  $('fav-save').addEventListener('click', () => feSave());
  $('dig-save').addEventListener('click', async () => { await nwSave(); await dgSave(); });
  balInit();
  autoBootCheck();
}

function pushSample(v) {
  rfss += v * v; if ((v < 0 ? -v : v) > rfpk) rfpk = v < 0 ? -v : v;
  rfx1 += v * rfprev;
  rfx2 += v * rfprev2;
  rfprev2 = rfprev; rfprev = v;
  if (++rfn === 160) {
    if (chk && chk.running) chkRx({db: rfss > 0 ? 10 * Math.log10(rfss / 160) : -120, pk: peakDb(rfpk), r1: rfss > 0 ? rfx1 / rfss : 1, r2: rfss > 0 ? rfx2 / rfss : 1});
    rfss = 0; rfpk = 0; rfx1 = 0; rfx2 = 0; rfn = 0;
  }
  pend[pendN++] = v;
  const a = v < 0 ? -v : v;
  if (a > peakLocal) peakLocal = a;
  if (pendN >= 800) flush();
}

function push(bytes) {
  if (!streamPcm) {
    for (let i = 0; i < bytes.length; i++) pushSample(UL[bytes[i]]);
    return;
  }
  const s16 = (lo, hi) => { const w = lo | (hi << 8); pushSample((w > 32767 ? w - 65536 : w) / 32768); };
  let i = 0;
  if (oddByte >= 0 && bytes.length) { s16(oddByte, bytes[0]); oddByte = -1; i = 1; }
  for (; i + 1 < bytes.length; i += 2) s16(bytes[i], bytes[i + 1]);
  if (i < bytes.length) oddByte = bytes[i];
}

function listenVolume() { return talking ? 0 : $('vol').value / 100; }

const SPEC_HZ = 4000, SPEC_FPS = 25;
const SPEC_PAL = (() => {
  const stops = [[0, 10, 16, 22], [70, 18, 52, 96], [140, 34, 195, 166], [200, 244, 192, 78], [255, 255, 92, 92]];
  const p = new Uint8ClampedArray(256 * 3);
  for (let i = 0; i < 256; i++) {
    let k = 0;
    while (k < stops.length - 2 && i > stops[k + 1][0]) k++;
    const a = stops[k], b = stops[k + 1], t = (i - a[0]) / (b[0] - a[0]);
    for (let c = 0; c < 3; c++) p[i * 3 + c] = a[c + 1] + (b[c + 1] - a[c + 1]) * Math.max(0, Math.min(1, t));
  }
  return p;
})();

let appBins = null, appPeak = -120, appSpecWant = false;

function appSpecOk() {
  try { return appAudio() && typeof NodeTalkerApp.specWanted === 'function'; } catch (e) { return false; }
}

function specOn() { return !!play.spec && (!!analyser || appSpecOk()) && playing && tab === 'listen' && document.visibilityState === 'visible'; }

function appSpecSync() {
  const want = appSpecOk() && specOn();
  if (want === appSpecWant) return;
  appSpecWant = want;
  try { NodeTalkerApp.specWanted(want); } catch (e) {}
  if (!want) appBins = null;
}

window.ntAppSpec = (b64, pk) => {
  try {
    const t = atob(b64);
    if (!appBins || appBins.length !== t.length) appBins = new Uint8Array(t.length);
    for (let i = 0; i < t.length; i++) appBins[i] = t.charCodeAt(i);
    appPeak = Number(pk) || -120;
  } catch (e) {}
};

function specFit() {
  const wrap = $('spec-wrap'), box = $('spec-box');
  wrap.classList.toggle('off', !play.spec);
  if (!play.spec) return false;
  wrap.classList.remove('small');
  if (box.clientHeight < 40) { wrap.classList.add('small'); return false; }
  const cv = $('spec'), r = window.devicePixelRatio || 1;
  const w = Math.max(1, Math.round(box.clientWidth * r)), h = Math.max(1, Math.round(box.clientHeight * r));
  if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; specClear(); }
  return true;
}

function specClear() {
  const cv = $('spec'), g = cv.getContext('2d');
  g.fillStyle = '#0a1016';
  g.fillRect(0, 0, cv.width, cv.height);
}

const SPEC_DB_LO = -100, SPEC_DB_HI = -25;
let specWave = null, specPk = {level: -120, hold: -120, holdAt: 0};

function specMeter(now) {
  if (!analyser) {
    specPk.level = Math.max(appPeak, specPk.level - 1.5);
    if (specPk.level >= specPk.hold || now - specPk.holdAt > 1000) { specPk.hold = specPk.level; specPk.holdAt = now; }
    return;
  }
  if (!specWave) specWave = new Float32Array(analyser.fftSize);
  analyser.getFloatTimeDomainData(specWave);
  let pk = 0;
  for (let i = 0; i < specWave.length; i++) pk = Math.max(pk, Math.abs(specWave[i]));
  const db = pk > 0 ? Math.max(-120, 20 * Math.log10(pk)) : -120;
  specPk.level = Math.max(db, specPk.level - 1.5);
  if (specPk.level >= specPk.hold || now - specPk.holdAt > 1000) { specPk.hold = specPk.level; specPk.holdAt = now; }
}

function specDraw(now) {
  const cv = $('spec'), g = cv.getContext('2d'), w = cv.width, h = cv.height, r = window.devicePixelRatio || 1;
  const gl = Math.round(40 * r), gr = Math.round(52 * r), bx = gl, bw = w - gl - gr;
  let bins = specBins;
  if (analyser) analyser.getByteFrequencyData(specBins); else bins = appBins || new Uint8Array(128);
  specMeter(now || performance.now());
  const top = analyser ? Math.min(bins.length, Math.ceil(SPEC_HZ / (ctx.sampleRate / 2) * bins.length)) : bins.length;
  const at = (x) => bins[Math.min(top - 1, Math.floor((x - bx) / bw * top))];
  const yDb = (db) => h - (db - SPEC_DB_LO) / (SPEC_DB_HI - SPEC_DB_LO) * h;
  g.fillStyle = '#0a1016';
  g.fillRect(0, 0, w, h);
  g.font = Math.round(9 * r) + 'px ui-monospace,Menlo,Consolas,monospace';
  g.textBaseline = 'middle';
  g.fillStyle = '#243140';
  for (let db = -100; db <= -40; db += 10) g.fillRect(bx, Math.round(yDb(db)), bw, Math.max(1, r));
  g.fillStyle = '#9fb0bf';
  g.textAlign = 'right';
  for (let db = -100; db <= -40; db += 10) g.fillText(String(db), bx - 4 * r, yDb(db));
  g.textBaseline = 'top';
  g.fillText('dB', bx - 4 * r, 2 * r);
  const step = Math.max(2, Math.floor(bw / 96));
  for (let x = bx; x < bx + bw; x += step) {
    const v = at(x), bh = v / 255 * h;
    g.fillStyle = 'rgb(' + SPEC_PAL[v * 3] + ',' + SPEC_PAL[v * 3 + 1] + ',' + SPEC_PAL[v * 3 + 2] + ')';
    g.fillRect(x, h - bh, step - 1, bh);
  }
  const mx = w - gr + 10 * r, mw = 16 * r;
  const yF = (db) => (0 - db) / 60 * h;
  g.fillStyle = '#0a1016';
  g.fillRect(mx, 0, mw, h);
  const grad = g.createLinearGradient(0, 0, 0, h);
  grad.addColorStop(0, '#ff5c5c');
  grad.addColorStop(0.1, '#f4c04e');
  grad.addColorStop(0.5, '#22c3a6');
  grad.addColorStop(1, '#123460');
  g.fillStyle = grad;
  g.fillRect(mx, yF(specPk.level), mw, h - yF(specPk.level));
  g.fillStyle = '#f4c04e';
  g.fillRect(mx - 3 * r, Math.round(yF(specPk.hold)), mw + 6 * r, Math.max(2, Math.round(2 * r)));
  g.fillStyle = '#f2545b';
  g.fillRect(mx - 4 * r, Math.max(0, Math.round(yF(CLIP_DB)) - r), mw + 8 * r, 2 * r);
  g.textAlign = 'left';
  g.fillStyle = '#9fb0bf';
  [0, -6, -12, -18, -24, -36, -48, -60].forEach((db) => g.fillText(String(db), mx + mw + 4 * r, Math.max(6 * r, Math.min(h - 6 * r, yF(db)))));
}

function specLoop(t) {
  specRaf = 0;
  if (!specOn() || !specFit()) return;
  if (t - specLast >= 1000 / SPEC_FPS) { specLast = t; specDraw(t); }
  specRaf = requestAnimationFrame(specLoop);
}

function specKick() {
  appSpecSync();
  if (!specFit()) return;
  if (!specOn()) { if (!playing) specClear(); return; }
  if (!specRaf) specRaf = requestAnimationFrame(specLoop);
}


function makeCtx() {
  if (ctx) return true;
  if (!AudioCtx) { $('listen-msg').textContent = 'This browser cannot play live audio.'; return false; }
  ctx = newAudioCtx();
  gainNode = ctx.createGain();
  gainNode.gain.value = listenVolume();
  busNode = ctx.createGain();
  busNode.connect(gainNode);
  if (ctx.createAnalyser) {
    analyser = ctx.createAnalyser();
    analyser.fftSize = 2048;
    analyser.smoothingTimeConstant = 0.5;
    analyser.minDecibels = -100;
    analyser.maxDecibels = -25;
    busNode.connect(analyser);
    specBins = new Uint8Array(analyser.frequencyBinCount);
  }
  const player = $('player');
  if (ctx.createMediaStreamDestination && player && 'srcObject' in player) {
    mediaDest = ctx.createMediaStreamDestination();
    gainNode.connect(mediaDest);
    player.srcObject = mediaDest.stream;
  } else {
    gainNode.connect(ctx.destination);
  }
  hsApplyOut();
  return true;
}

function autoWaitEnd() {
  if (!autoWait) return;
  document.removeEventListener('pointerdown', autoWait, true);
  document.removeEventListener('keydown', autoWait, true);
  autoWait = null;
}

function appAudio() {
  try { return !!(window.NodeTalkerApp && NodeTalkerApp.audioMode() === 'app'); } catch (e) { return false; }
}

function appCall(name, arg) {
  try { if (appAudio() && typeof NodeTalkerApp[name] === 'function') return arg === undefined ? NodeTalkerApp[name]() : NodeTalkerApp[name](arg); } catch (e) {}
  return null;
}

const APP_STATE_TEXT = {connecting: ['', 'Connecting...'], playing: ['ok', 'Listening (in the app; keeps playing with the screen locked).'],
  reconnecting: ['warn', 'Reconnecting...'], paused: ['warn', 'Paused for a call.']};

function appListenUi(on) {
  playing = on;
  listenBtnText(on);
  $('listen-btn').classList.remove('primary');
  $('listen-btn').classList.toggle('connect', !on);
  $('listen-btn').classList.toggle('disconnect', on);
  if (!on) { note('listen-msg', '', ''); if (!talking) $('meter-bar').style.width = '0%'; }
  specKick();
}

window.ntAppEvent = (e) => {
  if (!e || !appAudio()) return;
  if (e.state === 'off') { if (playing) appListenUi(false); if (e.error) note('listen-msg', 'warn', e.error); return; }
  if (!playing) appListenUi(true);
  const t = APP_STATE_TEXT[e.state];
  if (t) note('listen-msg', e.error ? 'warn' : t[0], e.error || t[1]);
  if (typeof e.level === 'number' && !talking) {
    $('meter-bar').style.width = dbPct(e.level) + '%';
    $('st-level').textContent = fmtDb(e.level);
  }
};

function appSync() {
  if (!appAudio()) return false;
  let st = null;
  try { st = JSON.parse(NodeTalkerApp.listenState() || 'null'); } catch (e) {}
  if (st) window.ntAppEvent(st);
  return true;
}

async function autoListen() {
  if (wantGet() === '0') return;
  if (appAudio()) {
    appSync();
    if (!playing && play.auto && (authed || publicListen)) startListen('system', 'auto_open');
    return;
  }
  if (playing || starting || autoWait || !play.auto || !(authed || publicListen) || !makeCtx()) return;
  await Promise.race([ctx.resume().catch(() => {}), sleep(400)]);
  if (playing || starting || autoWait) return;
  if (ctx.state === 'running') { startListen('system', 'auto_open'); return; }
  note('listen-msg', 'warn', 'Tap anywhere to start listening (the browser holds sound until you do).');
  autoWait = (e) => {
    autoWaitEnd();
    if (e.target && e.target.closest && e.target.closest('#listen-btn')) return;
    if (!playing) startListen('system', 'auto_open');
  };
  document.addEventListener('pointerdown', autoWait, true);
  document.addEventListener('keydown', autoWait, true);
}

function listenDetail(extra) {
  return Object.assign({vis: document.visibilityState === 'visible' ? 1 : 0, up: Math.round(performance.now() / 1000)}, extra || {});
}

function listenLog(action, src, why, extra, keep) {
  if (appAudio() || !authed) return;
  api('/api/listen/event', {method: 'POST', keepalive: !!keep, body: {client: 'browser', events: [{action: action, src: src, why: why, t: Date.now(), detail: listenDetail(extra)}]}}).catch(() => {});
}

function wantGet() { try { return localStorage.getItem('nlWant'); } catch (e) { return null; } }
function wantSet(v) { try { localStorage.setItem('nlWant', v); } catch (e) {} }

let hiddenAt = 0, lastDataAt = 0;
const REVIVE_MS = 5000;
function dataGap() { return lastDataAt ? Math.round((performance.now() - lastDataAt) / 1000) : -1; }

function listenPage(why, extra, keep) {
  if (playing) listenLog('page', 'system', why, extra, keep);
}

function listenRevive() {
  if (!playing || appAudio() || starting || !lastDataAt || performance.now() - lastDataAt < REVIVE_MS) return;
  listenLog('connect', 'system', 'resumed_dead', {gap: dataGap()});
  if (retryTimer) { clearTimeout(retryTimer); retryTimer = null; }
  const old = ctrl;
  ctrl = null;
  if (old) old.abort();
  startListen('system', 'retry');
}

function appListenCall(name, src, why) {
  try {
    if (appAudio() && typeof NodeTalkerApp[name + 'Why'] === 'function') return NodeTalkerApp[name + 'Why'](src, why, JSON.stringify(listenDetail()));
  } catch (e) {}
  return appCall(name);
}

let listenErrLogged = false;

async function startListen(src, why) {
  src = src || 'system'; why = why || 'other';
  if (src === 'user') wantSet('1');
  autoWaitEnd();
  if (appAudio()) {
    appCall('setVolume', listenVolume());
    if (appListenCall('listenStart', src, why)) { appListenUi(true); note('listen-msg', '', 'Connecting...'); }
    else note('listen-msg', 'err', 'The app could not start listening.');
    return;
  }
  if (starting) return;
  if (retryTimer) { clearTimeout(retryTimer); retryTimer = null; }
  if (!makeCtx()) return;
  if (why !== 'retry') { listenErrLogged = false; listenLog('connect', src, why); }
  starting = true;
  try {
    await ctx.resume();
    if (mediaDest) {
      try { await $('player').play(); }
      catch (e) { mediaDest = null; gainNode.disconnect(); gainNode.connect(ctx.destination); }
    }
  } finally { starting = false; }
  playing = true;
  listenAt = performance.now();
  specKick();
  setMediaState();
  wakeLockApply();
  nextT = 0; pendN = 0; oddByte = -1; ups = null; draining = false; jitReset();
  listenSession();
  listenBtnText(true);
  $('listen-btn').classList.remove('connect');
  $('listen-btn').classList.add('disconnect');
  note('listen-msg', '', 'Connecting...');
  const myCtrl = ctrl = new AbortController();
  lastDataAt = performance.now();
  try {
    const r = await fetch('/api/listen' + (play.s16 ? '?fmt=s16' : ''), {signal: myCtrl.signal, cache: 'no-store'});
    if (!r.ok) {
      let e = 'HTTP ' + r.status;
      try { const d = await r.json(); e = d.error || e; } catch (x) {}
      throw new Error(e);
    }
    streamPcm = /^s16le/.test(r.headers.get('X-Audio-Format') || '');
    oddByte = -1;
    listenErrLogged = false;
    note('listen-msg', 'ok', 'Listening.' + (streamPcm ? ' (16-bit)' : ''));
    const rd = r.body.getReader();
    for (;;) {
      const {value, done} = await rd.read();
      if (done) break;
      push(value);
      lastDataAt = performance.now();
    }
    if (playing) throw new Error('stream ended');
  } catch (e) {
    if (!playing || ctrl !== myCtrl) return;
    if (!listenErrLogged) { listenErrLogged = true; listenLog('disconnect', 'system', 'stream_ended', {err: String(e.message || e)}); }
    note('listen-msg', 'warn', 'Disconnected (' + e.message + '). Retrying in 3 s...');
    retryTimer = setTimeout(() => { if (playing) startListen('system', 'retry'); }, 3000);
  }
}

function stopListen(src, why) {
  src = src || 'system'; why = why || 'other';
  if (src === 'user') wantSet('0');
  autoWaitEnd();
  if (appAudio()) { appListenCall('listenStop', src, why); appListenUi(false); return; }
  if (playing) listenLog('disconnect', src, why);
  playing = false;
  specKick();
  if (retryTimer) { clearTimeout(retryTimer); retryTimer = null; }
  if (ctrl) { ctrl.abort(); ctrl = null; }
  listenSession(true);
  if (mediaDest) $('player').pause();
  if (ctx) ctx.suspend();
  setMediaState();
  wakeLockApply();
  listenBtnText(false);
  $('listen-btn').classList.remove('disconnect');
  $('listen-btn').classList.add('connect');
  note('listen-msg', '', '');
}

// Each Listen session plays through its own node, so audio still queued when it stops is dropped
// instead of playing at the start of the next session.
function listenSession(end) {
  if (sessNode) { try { sessNode.disconnect(); } catch (e) {} sessNode = null; }
  if (!end && ctx && busNode) { sessNode = ctx.createGain(); sessNode.connect(busNode); }
}

function toggleListen(e) {
  const src = e && e.isTrusted ? 'user' : 'system';
  if (playing) stopListen(src, 'button'); else startListen(src, 'button');
}

function setMediaInfo() {
  if (!('mediaSession' in navigator) || typeof MediaMetadata === 'undefined') return;
  navigator.mediaSession.metadata = new MediaMetadata({
    title: nodeLabel ? 'Node ' + nodeLabel : 'ASL node',
    artist: 'Node Talker',
    album: location.hostname,
  });
}

function setMediaState() {
  if (!('mediaSession' in navigator)) return;
  navigator.mediaSession.playbackState = playing ? 'playing' : 'paused';
}

function setupMediaSession() {
  if (!('mediaSession' in navigator)) return;
  setMediaInfo();
  const on = (action, fn) => { try { navigator.mediaSession.setActionHandler(action, fn); } catch (e) {} };
  on('play', () => hsAct('play'));
  on('pause', () => hsAct('pause'));
  on('stop', () => hsAct('stop'));
}

function hsAct(a) {
  if (hs.btn === 'off') return;
  if (hs.btn !== 'ptt') {
    if (a === 'play') { if (!playing) startListen('user', 'media_button'); } else if (playing) stopListen('user', 'media_button');
    return;
  }
  if (a === 'stop') { if (talking) pttUp(); return; }
  setTimeout(() => {
    if (!playing) { if (talking) pttUp(); return; }
    if (Date.now() - lastDevChange < 1500 || (mediaDest && $('player').paused)) { hsLost(); return; }
    if (talking) pttUp(); else hsPttDown();
  }, 400);
}

async function hsPttDown() {
  if (!authed || pttState === 'off') {
    note('ptt-msg', 'warn', 'Headset button: push-to-talk is not ready (log in, and set up transmit on the Setup tab).');
    return;
  }
  hsTx = true;
  if (chk && chk.running) chk.hsPtt = (chk.hsPtt || 0) + 1;
  await pttDown();
  if (!talking) hsTx = false;
  pttLabel();
}

function canSink() { const p = $('player'); return !!(p && typeof p.setSinkId === 'function'); }

async function hsApplyOut() {
  try {
    if (mediaDest && canSink()) await $('player').setSinkId(hs.out || '');
    else if (ctx && !mediaDest && typeof ctx.setSinkId === 'function') await ctx.setSinkId(hs.out || '');
  } catch (e) {
    note('hs-msg', 'warn', 'Could not switch to the chosen output (' + (e.message || e.name) + '); playing on the phone default.');
  }
}

function hsFill(id, devs, keep, dflt) {
  const sel = $(id);
  sel.innerHTML = '';
  addOption(sel, '', dflt);
  devs.forEach((d, i) => {
    if (d.deviceId && d.deviceId !== 'default' && d.deviceId !== 'communications') addOption(sel, d.deviceId, d.label || (id === 'hs-out' ? 'Output ' : 'Microphone ') + (i + 1));
  });
  if (keep && !Array.from(sel.options).some((o) => o.value === keep)) addOption(sel, keep, 'Saved device (not connected now)');
  sel.value = keep || '';
}

function hsLabel(id) {
  const sel = $(id);
  return sel && sel.selectedIndex >= 0 ? sel.options[sel.selectedIndex].textContent : '';
}

async function hsDevices() {
  const md = navigator.mediaDevices;
  $('hs-out-row').classList.toggle('hidden', !canSink());
  $('hs-out-note').classList.toggle('hidden', canSink());
  if (!md || !md.enumerateDevices) { $('hs-now').textContent = 'This browser does not list audio devices.'; return []; }
  let list = [];
  try { list = await md.enumerateDevices(); } catch (e) { return []; }
  hsFill('hs-out', list.filter((d) => d.kind === 'audiooutput'), hs.out, 'Phone default');
  hsFill('hs-mic', list.filter((d) => d.kind === 'audioinput'), hs.mic, 'Default (follows Android)');
  $('hs-names').classList.toggle('hidden', list.some((d) => d.label));
  $('hs-now').textContent = 'In use: output ' + (canSink() ? hsLabel('hs-out') : 'phone default') + ' · microphone ' + hsLabel('hs-mic');
  return list;
}

async function hsNames() {
  try {
    const st = await navigator.mediaDevices.getUserMedia({audio: true});
    st.getTracks().forEach((t) => t.stop());
  } catch (e) { note('hs-msg', 'warn', 'The browser did not allow the microphone, so it hides the device names.'); }
  hsDevices();
}

function hsSummary() {
  const b = {listen: 'Button: Listen', ptt: 'Button: push to talk', off: 'Button off'}[hs.btn] || 'Button: Listen';
  sum('hs', b + (hs.out ? ' · output chosen' : '') + (hs.mic ? ' · mic chosen' : ''));
}

function apOutInit() {
  const app = appAudio();
  $('ap-out-row').classList.toggle('hidden', !app);
  if (app) $('ap-out').value = appCall('earpiece') ? 'earpiece' : 'speaker';
}

function apOutSave() {
  if (appCall('setEarpiece', $('ap-out').value === 'earpiece')) note('hs-msg', '', 'Saved. Listening restarts in the app with the new output.');
  else note('hs-msg', 'warn', 'The app could not change the output.');
}

function hsSave() {
  hs = {out: $('hs-out').value, mic: $('hs-mic').value, btn: $('hs-btn').value};
  try { localStorage.setItem('nlHeadset', JSON.stringify(hs)); } catch (e) {}
  note('hs-msg', '', '');
  hsSummary();
  hsApplyOut();
  hsDevices();
}

function hsLost() {
  if (talking) pttUp();
  if (chk && chk.running) chk.outDrops = (chk.outDrops || 0) + 1;
  outLost = Date.now();
  stopListen('system', 'headset_lost');
  note('listen-msg', 'warn', 'Headset unplugged or audio output changed. Tap Listen to play again (it restarts on its own when the headset comes back).');
}

async function hsDevChange() {
  lastDevChange = Date.now();
  const list = await hsDevices();
  const n = list.length;
  if (outLost && devCount >= 0 && n > devCount && Date.now() - outLost < 30 * 60000 && !playing) {
    outLost = 0;
    startListen('system', 'headset_back');
  }
  devCount = n;
}

async function wakeLockApply() {
  const want = (playing || talking) && $('keep-awake').checked && document.visibilityState === 'visible';
  if (want && !wakeLock && 'wakeLock' in navigator) {
    try {
      wakeLock = await navigator.wakeLock.request('screen');
      wakeLock.addEventListener('release', () => { wakeLock = null; });
    } catch (e) { wakeLock = null; }
  } else if (!want && wakeLock) {
    try { await wakeLock.release(); } catch (e) {}
    wakeLock = null;
  }
}

let phoneOn = false;

function phoneText(p) {
  if (!p || !p.on) return 'tones off';
  if (!p.known) return 'checking...';
  if (p.supported === false || p.error) return p.error || 'not available';
  if (p.active) return 'in a call on ' + (p.net || p.type_label || 'the phone network') + ' · ' + p.open + ' / ' + p.close + ' when you talk';
  return {idle: 'no call', dialing: 'dialing', incoming: 'ringing'}[p.state] || (p.state || 'no call');
}

function pttLabel() {
  const idle = pttState !== 'talking' && pttState !== 'keying';
  const tap = ptt.mode === 'tap';
  const ph = phoneOn ? ' · PHONE' : '';
  $('ptt-label').textContent = pttState === 'talking' ? (hsTx ? 'TALKING (headset)' : tap ? 'TALKING · tap to stop' : 'TALKING') + ph
    : pttState === 'keying' ? 'Keying...' : pttLocked ? 'PPT locked' : (busyText || (gapLeft() > 0 || qkLeft() > 0 ? 'Wait...' : (tap ? 'Tap to talk' : 'Hold to talk') + ph));
  $('ptt').setAttribute('aria-label', tap ? 'Push to talk: tap to transmit, tap again to stop' : 'Push to talk: hold to transmit');
  $('ptt').classList.toggle('busy', idle && !!busyText);
}

let pttLocked = false;

function pttUi(state, text, cls) {
  const b = $('ptt');
  pttState = state;
  b.classList.toggle('talking', state === 'talking' || state === 'keying');
  b.classList.toggle('ready', state === 'ready');
  b.disabled = state === 'off' || pttLocked;
  pttLabel();
  if (text !== undefined) note('ptt-msg', cls, text);
}

function pttSlideTravel() {
  const s = $('ptt-slide');
  return Math.max(0, s.parentElement.clientWidth - s.offsetWidth);
}

function pttSlidePos(locked) {
  const s = $('ptt-slide');
  s.style.left = '';
  s.classList.toggle('on', !!locked);
  s.setAttribute('aria-valuenow', locked ? '1' : '0');
  s.setAttribute('aria-valuetext', locked ? 'Locked' : 'Unlocked');
  $('ptt-slide-ico').innerHTML = locked ? '&#128274;' : '&#128275;';
}

function applyPttLock(locked) {
  pttLocked = !!locked;
  pttSlidePos(pttLocked);
  pttUi(wsReady ? 'ready' : 'off', '', '');
}

async function setPttLock(locked) {
  const d = await post('/api/ptt/lock', {locked: locked});
  if (d && d.ok) applyPttLock(d.locked);
  else {
    pttSlidePos(pttLocked);
    note('ptt-msg', 'err', (d && (d.error || d.message)) || 'Could not change the PPT lock.');
  }
}

function pttSlideInit() {
  const s = $('ptt-slide');
  let timer = null, dragging = false, startX = 0, startLeft = 0, x = 0;
  const move = (px) => {
    x = Math.max(0, Math.min(pttSlideTravel(), px));
    s.style.left = x + 'px';
  };
  const cancel = () => {
    clearTimeout(timer);
    dragging = false;
    s.classList.remove('armed', 'dragging');
    pttSlidePos(pttLocked);
  };
  s.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    startX = e.clientX;
    startLeft = pttLocked ? pttSlideTravel() : 0;
    x = startLeft;
    dragging = false;
    clearTimeout(timer);
    timer = setTimeout(() => {
      dragging = true;
      s.classList.add('armed', 'dragging');
    }, 300);
    s.setPointerCapture(e.pointerId);
  });
  s.addEventListener('pointermove', (e) => {
    if (dragging) move(startLeft + e.clientX - startX);
  });
  s.addEventListener('pointerup', () => {
    clearTimeout(timer);
    if (!dragging) { pttSlidePos(pttLocked); return; }
    dragging = false;
    s.classList.remove('armed', 'dragging');
    const next = x > pttSlideTravel() / 2;
    if (next === pttLocked) { pttSlidePos(pttLocked); return; }
    pttSlidePos(next);
    setPttLock(next);
  });
  s.addEventListener('pointercancel', cancel);
  s.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowRight' || e.key === 'End') {
      e.preventDefault();
      if (!pttLocked) setPttLock(true);
    } else if (e.key === 'ArrowLeft' || e.key === 'Home') {
      e.preventDefault();
      if (pttLocked) setPttLock(false);
    }
  });
  pttSlidePos(pttLocked);
}

function appTalk() {
  try { return appAudio() && typeof NodeTalkerApp.talkOpen === 'function'; } catch (e) { return false; }
}

function talkMsg(m) {
  if (chk && chk.running) chkWs(m);
  if (m.ev === 'keyed') {
    keyed = true; keyedAt = performance.now(); totSec = m.tot || totSec;
    qkTail = Number(m.tail_ms) || 0;
    const lead = Number(m.lead_ms) || 0;
    if (lead > 0) {
      preKey = [];
      const until = leadUntil = keyedAt + lead;
      pttUi('keying', '');
      setTimeout(() => {
        if (leadUntil !== until || !talking || !keyed) return;
        leadUntil = 0;
        pttUi('talking', '');
        if (navigator.vibrate) navigator.vibrate(30);
      }, lead);
    } else {
      if (ws) preKey.forEach((f) => ws.send(f));
      preKey = [];
      pttUi('talking', '');
      if (navigator.vibrate) navigator.vibrate(30);
    }
  } else if (m.ev === 'lock') {
    applyPttLock(m.locked);
  } else if (m.ev === 'phone') {
    note('ptt-msg', m.ok ? '' : 'warn', m.text || '');
  } else if (m.ev === 'denied') {
    const why = {busy: 'The node is busy (someone is talking). Try again when it is quiet.',
      'in-use': 'Someone else is transmitting from Node Talker.',
      'not-ready': 'Node 1921 is not set up yet (Setup tab).',
      locked: 'PPT is Locked',
      'not-linked': 'Node 1921 is not linked to the node yet. Restart Asterisk once after adding it; Node Talker relinks it within 20 s.'}[m.why] || ('Refused: ' + m.why);
    endTalk(); pttUi('ready', m.why === 'locked' ? '' : why, 'warn');
  } else if (m.ev === 'unkeyed') {
    if (tailUntil) ownUnkeyAt = performance.now();
    tailUntil = 0;
    keyed = false; endTalk();
    if (guardStop) { pttUi('ready', guardStop, 'warn'); guardStop = ''; return; }
    const why = {timeout: 'Time-out: transmission stopped after ' + fmtSecs(m.secs) + '. Release and press again.',
      deadman: 'Audio stopped reaching the node, so it unkeyed.',
      locked: 'PPT was locked, so the transmission stopped.'}[m.why];
    pttUi('ready', why || '', why ? 'warn' : '');
    if (navigator.vibrate) navigator.vibrate([20, 40, 20]);
  }
}

function appTalkClosed(err) {
  wsReady = false;
  if (talking) { keyed = false; endTalk(); }
  pttUi('off', authed ? (err ? 'Talk channel: ' + err + '. Reconnecting...' : 'Talk channel closed. Reconnecting...') : '');
}

window.ntAppTalk = (m) => {
  if (!m || !appTalk()) return;
  if (m.ev === 'open') { appTalkShown = ''; if (!wsReady) { wsReady = true; pttUi('ready', connBusy ? undefined : ''); } return; }
  if (m.ev === 'failed') {
    if (!wsReady) appTalkSay('Talk channel: ' + (m.error || m.why || 'could not open') + '. Retrying...');
    return;
  }
  if (m.ev === 'txfail') {
    wsReady = false;
    if (talking) { keyed = false; endTalk(); }
    pttUi('off', 'Lost the talk channel while transmitting: ' + (m.error || m.why || 'send failed') + '. Reconnecting...', 'err');
    return;
  }
  if (m.ev === 'closed') { appTalkClosed(m.error); return; }
  if (m.ev === 'retry') { openTalk(true); return; }
  if (m.ev === 'level') { if (talking) txMeter({pk: m.db}); return; }
  if (m.ev === 'mic') {
    if (talking && m.f) m.f.forEach((a) => micFrame({db: a[0], pk: a[1], lim: a[2], gate: !!a[3]}));
    return;
  }
  if (m.ev === 'micfail') { keyed = false; endTalk(); pttUi(wsReady ? 'ready' : 'off', 'The app could not open the microphone.', 'err'); return; }
  if (m.ev === 'guard') {
    if (!talking) return;
    guardStop = 'Guard timer: unkeyed after ' + fmtSecs(guardSec()) + '.';
    keyed = false; endTalk();
    pttUi(wsReady ? 'ready' : 'off', guardStop, 'warn');
    return;
  }
  talkMsg(m);
};

window.ntAppRx = (m) => {
  if (!m || !m.f || !chk || !chk.running) return;
  m.f.forEach((a) => chkRx({db: a[0], pk: a[1], r1: a[2], r2: a[3]}));
  if (m.hum != null && rxLastDb > -40) { chk.hum += Math.max(-60, Math.min(20, m.hum)); chk.humN++; }
};

function appStatsOk() {
  try { return appAudio() && typeof NodeTalkerApp.statsWanted === 'function'; } catch (e) { return false; }
}

function appStats(on) {
  try { if (appStatsOk()) NodeTalkerApp.statsWanted(!!on); } catch (e) {}
}

function appTalkSync() {
  if (!appTalk()) return;
  let st = null;
  try { st = JSON.parse(NodeTalkerApp.talkState() || 'null'); } catch (e) {}
  if (!st) return;
  if (st.open && !wsReady) window.ntAppTalk({ev: 'open'});
  else if (!st.open && wsReady) appTalkClosed('');
  if (talking && !st.talking) { keyed = false; endTalk(); pttUi(wsReady ? 'ready' : 'off', ''); }
}

let appTalkTimer = null, appTalkShown = '';

function appTalkSay(text) {
  const key = msgKey(text);
  if (key === appTalkShown) return;
  appTalkShown = key;
  pttUi('off', text, 'warn');
}

function appTalkWatch() {
  if (appTalkTimer) return;
  let n = 0;
  appTalkTimer = setInterval(() => {
    n++;
    if (!appTalk() || !authed || wsReady || n > 40) { clearInterval(appTalkTimer); appTalkTimer = null; return; }
    let st = null;
    try { st = JSON.parse(NodeTalkerApp.talkState() || 'null'); } catch (e) {}
    if (!st) return;
    if (st.open) { window.ntAppTalk({ev: 'open'}); return; }
    if (st.error) appTalkSay('Talk channel: ' + st.error + '. Retrying...');
    else if (n === 8) appTalkSay('Still opening the talk channel. The app has not said why; check that the phone can reach the node.');
  }, 1500);
}

function openTalk(force) {
  if (appTalk()) {
    if (!authed || (tab !== 'listen' && force !== true)) return;
    if (wsReady) { appTalkSync(); return; }
    appTalkShown = '';
    if (!appCall('talkOpen')) pttUi('off', 'Allow the microphone for Node Talker (Android asks), then press again.', 'warn');
    else { pttUi('off', 'Opening the talk channel...'); appTalkWatch(); }
    return;
  }
  if (!authed || (tab !== 'listen' && force !== true) || document.visibilityState === 'hidden') return;
  if (ws && (ws.readyState === 0 || ws.readyState === 1)) return;
  if (wsRetry) { clearTimeout(wsRetry); wsRetry = null; }
  if (!window.isSecureContext) {
    pttUi('off', 'Push-to-talk needs the https:// page (the browser only allows the microphone there).');
    return;
  }
  try { ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/api/talk'); }
  catch (e) { pttUi('off', 'Could not open the talk channel.'); return; }
  ws.binaryType = 'arraybuffer';
  ws.onopen = () => { wsReady = true; pttUi('ready', connBusy ? undefined : ''); };
  ws.onmessage = (ev) => {
    let m = {};
    try { m = JSON.parse(ev.data); } catch (e) { return; }
    talkMsg(m);
  };
  ws.onclose = () => {
    wsReady = false;
    if (talking) { keyed = false; endTalk(); }
    pttUi('off', authed ? 'Talk channel closed. Reconnecting...' : '');
    if (authed && tab === 'listen') wsRetry = setTimeout(openTalk, 3000);
  };
}

function sendFrame(buf) {
  if (keyed && ws && ws.readyState === 1) ws.send(buf);
  else if (talking && preKey.length < 25) preKey.push(buf);
}

function feedMic(f32) {
  const r = rs;
  if (!r) return;
  const g = Math.pow(10, (Number(mic.gain) || 0) / 20);
  const merged = new Float32Array(r.buf.length + f32.length);
  merged.set(r.buf, 0);
  for (let i = 0; i < f32.length; i++) merged[r.buf.length + i] = f32[i] * g;
  let pos = r.pos;
  while (pos + r.half + 1 < merged.length) {
    const base = Math.floor(pos);
    const k = r.kern[Math.round((pos - base) * r.phases)];
    const start = base - r.half;
    let acc = 0;
    for (let i = 0; i < r.taps; i++) acc += merged[start + i] * k[i];
    let v = acc;
    if (mic.hp && !mic.eq) v = bq(r.hp, v);
    v = dynProcess(r.dyn, v);
    const a = v < 0 ? -v : v;
    if (a > r.peak) r.peak = a;
    if (a > r.fpk) r.fpk = a;
    r.fss += v * v;
    if (r.dyn.lg < r.flg) r.flg = r.dyn.lg;
    if (r.dyn.gg < r.fgg) r.fgg = r.dyn.gg;
    v = v > 1 ? 1 : v < -1 ? -1 : v;
    r.out[r.n++] = Math.round(v * 32767);
    if (r.n === 160) {
      if (frameSink) frameSink(r.out.slice(0).buffer);
      micFrame({db: r.fss > 0 ? 10 * Math.log10(r.fss / 160) : -120, pk: peakDb(r.fpk),
        lim: -20 * Math.log10(r.flg), gate: !!GATE[Number(mic.gate) || 0] && r.fgg < 0.5});
      r.n = 0; r.fss = 0; r.fpk = 0; r.flg = 1; r.fgg = 1;
    }
    pos += r.ratio;
  }
  const keepFrom = Math.max(0, Math.floor(pos) - r.half);
  r.buf = merged.slice(keepFrom);
  r.pos = pos - keepFrom;
}

let micSeq = 0;
async function startMic(sink) {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error('This browser blocks the microphone here (use the https:// page).');
  const mine = ++micSeq, live = () => mine === micSeq && talking;
  if (!capCtx) capCtx = newAudioCtx();
  await capCtx.resume();
  const base = {echoCancellation: !!mic.ec, noiseSuppression: !!mic.ns, autoGainControl: !!mic.agc, channelCount: 1};
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({audio: hs.mic ? Object.assign({deviceId: {exact: hs.mic}}, base) : base}); }
  catch (e) {
    if (!hs.mic || !/Overconstrained|NotFound/.test(e.name)) throw e;
    stream = await navigator.mediaDevices.getUserMedia({audio: base});
  }
  if (!live()) { stream.getTracks().forEach((t) => t.stop()); return; }
  const worklet = !!(capCtx.audioWorklet && window.AudioWorkletNode);
  if (worklet && !workletReady) {
    const url = URL.createObjectURL(new Blob([WORKLET_SRC], {type: 'application/javascript'}));
    await capCtx.audioWorklet.addModule(url);
    workletReady = true;
    if (!live()) { stream.getTracks().forEach((t) => t.stop()); return; }
  }
  micStream = stream;
  frameSink = sink;
  rs = makeResampler(capCtx.sampleRate);
  capSrc = capCtx.createMediaStreamSource(stream);
  capSink = capCtx.createGain();
  capSink.gain.value = 0;
  capSink.connect(capCtx.destination);
  if (worklet) {
    capNode = new AudioWorkletNode(capCtx, 'nl-tap');
    capNode.port.onmessage = (e) => feedMic(e.data);
  } else {
    capNode = capCtx.createScriptProcessor(1024, 1, 1);
    capNode.onaudioprocess = (e) => feedMic(e.inputBuffer.getChannelData(0).slice(0));
  }
  capSrc.connect(capNode);
  capNode.connect(capSink);
}

const MIC_CHECKS = ['agc', 'ns', 'ec', 'hp', 'lev', 'eq'];

// ---- What can be used right now --------------------------------------------------------------------
// A setting that can't be used is disabled and grayed out; the reason goes in the note under its section
// (and in the row's tooltip). The saved value is kept, so it comes back when the setting can be used again.
function naSet(id, why, busy) {
  const el = $(id);
  if (!el) return;
  el.disabled = !!why || !!busy;
  const p = el.parentElement;
  const row = p && p.tagName === 'LABEL' ? p.parentElement : p;
  if (row) { row.classList.toggle('na', !!why); row.title = why || ''; }
}

function whyNote(id, list) {
  const u = list.filter((x, i) => x && list.indexOf(x) === i);
  $(id).textContent = u.length ? 'Grayed out: ' + u.join(' ') : '';
  $(id).classList.toggle('hidden', !u.length);
}

function availUi() {
  if (document.visibilityState === 'hidden') return;
  const app = appAudio(), appT = appTalk(), md = navigator.mediaDevices;
  const caps = (app && appInfo()) || {}, appMic = appT && !!caps.micOpts;
  const sup = md && md.getSupportedConstraints ? md.getSupportedConstraints() : {};
  const noMic = !window.isSecureContext ? 'The microphone needs the https:// page.'
    : !(md && md.getUserMedia) ? 'This browser gives the page no microphone.' : '';
  const A_PLAY = 'App audio plays the node itself, so the page\'s playback options aren\'t used.';
  const A_MIC = 'This app version sends the mic with only Mic gain applied: update Node Talker Mobile to use these settings.';
  const A_OS = 'In app audio this is done by Android\'s voice microphone: turn on "Phone\'s echo and noise filter" in the app\'s Audio settings.';
  const playWhy = {
    'play-s16': app ? A_PLAY : '',
    'play-smooth': app ? A_PLAY : (ctx && ctx.sampleRate === 8000 ? 'This phone already plays at 8 kHz, so there is nothing to smooth.' : ''),
    'play-spec': app ? (appSpecOk() ? '' : 'The spectrum in app audio needs a newer app.') : '',
  };
  Object.keys(playWhy).forEach((id) => naSet(id, playWhy[id]));
  whyNote('why-play', Object.values(playWhy));

  const jitWhy = app ? 'App audio uses the app\'s own receive buffer, set in the app\'s Audio settings (the balancer changes it there).' : '';
  naSet('tune-jit', jitWhy, !$('tune-on').checked);
  whyNote('why-lvl', [jitWhy]);

  const browserCan = (k, what) => (sup[k] ? '' : 'This browser can\'t do ' + what + '.');
  const eqCut = $('mic-eq').checked ? 'Radio voice already includes the Voice filter\'s low cut.' : '';
  const viaOs = appMic && caps.voiceMic === false ? A_OS : '';
  const micWhy = {
    'mic-lev': appT ? (appMic ? '' : A_MIC) : noMic,
    'mic-agc': appT ? (appMic ? viaOs : A_MIC) : noMic || browserCan('autoGainControl', 'automatic gain'),
    'mic-ns': appT ? (appMic ? viaOs : A_MIC) : noMic || browserCan('noiseSuppression', 'noise suppression'),
    'mic-ec': appT ? (appMic ? viaOs : A_MIC) : noMic || browserCan('echoCancellation', 'echo cancellation'),
    'mic-hp': appT ? (appMic ? eqCut : A_MIC) : noMic || eqCut,
    'mic-eq': appT ? (appMic ? '' : A_MIC) : noMic,
    'mic-gate': appT ? (appMic ? '' : A_MIC) : noMic,
    'mic-gain': appT ? '' : noMic,
  };
  Object.keys(micWhy).forEach((id) => naSet(id, micWhy[id]));
  whyNote('why-mic', Object.values(micWhy));

  const hsWhy = {
    'hs-out': app ? 'In app audio the app picks the output: use Sound through above.' : '',
    'hs-mic': app ? 'In app audio the app uses Android\'s default microphone.' : noMic,
    'hs-btn': app ? 'The headset button only reaches the page while the page plays the audio (Page audio).' : '',
  };
  Object.keys(hsWhy).forEach((id) => naSet(id, hsWhy[id]));
  naSet('hs-names', hsWhy['hs-mic']);
  whyNote('why-hs', Object.values(hsWhy));

}

function saveMic() {
  mic = {gain: Number($('mic-gain').value), gate: Number($('mic-gate').value)};
  MIC_CHECKS.forEach((k) => { mic[k] = $('mic-' + k).checked; });
  try { localStorage.setItem('nlMic', JSON.stringify(mic)); } catch (e) {}
  $('mic-gain-v').textContent = fmtGain(mic.gain);
  micSummary();
  availUi();
}

function loadMicUi() {
  MIC_CHECKS.forEach((k) => { $('mic-' + k).checked = !!mic[k]; });
  $('mic-gain').value = mic.gain;
  $('mic-gain-v').textContent = fmtGain(mic.gain);
  $('mic-gate').value = String(Number(mic.gate) || 0);
  $('play-s16').checked = !!play.s16; $('play-smooth').checked = !!play.smooth; $('play-auto').checked = !!play.auto; $('play-spec').checked = !!play.spec;
}

function savePlay() {
  const was = play.s16;
  play = {s16: $('play-s16').checked, smooth: $('play-smooth').checked, auto: $('play-auto').checked, spec: $('play-spec').checked};
  specKick();
  try { localStorage.setItem('nlPlay', JSON.stringify(play)); } catch (e) {}
  ups = null;
  playSummary();
  if (playing && was !== play.s16) { stopListen('system', 'format_changed'); startListen('system', 'format_changed'); }
}

const sleep = (ms) => new Promise((res) => setTimeout(res, ms));

function stopMic() {
  micSeq++;
  try { if (capSrc) capSrc.disconnect(); } catch (e) {}
  try { if (capNode) capNode.disconnect(); } catch (e) {}
  try { if (capSink) capSink.disconnect(); } catch (e) {}
  if (micStream) micStream.getTracks().forEach((t) => t.stop());
  capSrc = capNode = capSink = micStream = null;
  frameSink = null;
}

function endTalk() {
  if (talking) ownUnkeyAt = performance.now();
  talking = false;
  leadUntil = 0;
  hsTx = false;
  rxMeterBack();
  preKey = [];
  stopMic();
  if (talkTimer) { clearInterval(talkTimer); talkTimer = null; }
  $('ptt').classList.remove('guard-warn');
  $('ptt-time').textContent = '';
  setTimeout(() => { if (talking) return; if (gainNode) gainNode.gain.value = listenVolume(); appCall('rxMute', false); }, 1000);
  if (playing && mediaDest && $('player').paused) $('player').play().catch(() => {});
  wakeLockApply();
}

async function pttDown(ev) {
  if (ev) ev.preventDefault();
  if (talking) return;
  if (pttLocked) return;
  if (performance.now() < tailUntil) { note('ptt-msg', 'warn', 'Finishing the last transmission...'); return; }
  const wait = gapLeft();
  if (wait > 0) {
    note('ptt-msg', 'warn', 'Waiting after receive: talk in ' + Math.ceil(wait / 1000) + ' s.');
    if (navigator.vibrate) navigator.vibrate(15);
    return;
  }
  if (!wsReady) { openTalk(); return; }
  talking = true; keyed = false; preKey = []; guardWarned = false; guardStop = '';
  if (gainNode) gainNode.gain.value = 0;
  appCall('rxMute', true);
  pttUi('keying', '');
  if (appTalk()) {
    talkTimer = setInterval(talkTick, 250);
    if (!appCall('talkKey', JSON.stringify({guard: guardOn() ? guardSec() : 0, gain: Number(mic.gain) || 0, qk: !!ptt.gap,
      mic: {hp: !!mic.hp, eq: !!mic.eq, gate: Number(mic.gate) || 0, lev: !!mic.lev, ns: !!mic.ns, ec: !!mic.ec, agc: !!mic.agc}}))) {
      keyed = false; endTalk();
      pttUi(wsReady ? 'ready' : 'off', 'The app could not key up (talk channel or microphone).', 'err');
    }
    return;
  }
  keyReqAt = performance.now();
  ws.send(JSON.stringify({op: 'key', qk: !!ptt.gap}));
  talkTimer = setInterval(talkTick, 250);
  wakeLockApply();
  micPending = true;
  try { await startMic(sendFrame); }
  catch (e) {
    sendOp('unkey');
    keyed = false; endTalk();
    pttUi('ready', 'Microphone: ' + (e.message || e.name), 'err');
  }
  micPending = false;
}

function pttUp(ev) {
  if (ev) ev.preventDefault();
  if (!talking) return;
  const tail = keyed && performance.now() >= leadUntil ? qkTail : 0;
  sendOp('unkey');
  keyed = false;
  endTalk();
  tailUntil = tail > 0 ? performance.now() + tail : 0;
  pttUi(wsReady ? 'ready' : 'off');
}

function qkLeft() {
  const now = performance.now();
  return Math.max(0, talking ? leadUntil - now : 0, tailUntil - now);
}

function ownRecent(now) { return talking || keyed || now - ownUnkeyAt < OWN_TX_IGNORE_MS; }

function rxSeen() {
  const now = performance.now();
  if (ownRecent(now)) return;
  rxSeenAt = rxLocalAt = now;
}

function rxStatus(on) {
  const now = performance.now();
  if (on && !ownRecent(now)) { rxStatusOn = true; return; }
  if (!rxStatusOn) return;
  rxStatusOn = false;
  if (now - rxLocalAt > RX_LOCAL_TRUST_MS && !ownRecent(now)) rxSeenAt = Math.max(rxSeenAt, now - RX_HOLD_MS);
}

function rxRef() {
  const now = performance.now();
  return rxStatusOn && now - rxLocalAt > RX_LOCAL_TRUST_MS ? now : rxSeenAt;
}

function gapLeft() { return ptt.gap ? Math.max(0, RX_GAP_MS - (performance.now() - rxRef())) : 0; }

function gapTick() {
  if (document.visibilityState === 'hidden') return;
  const left = gapLeft();
  const since = performance.now() - rxRef();
  const qk = qkLeft();
  if (tailUntil && !qk) tailUntil = 0;
  const txt = qk > 0 ? String(Math.floor(qk / 1000))
    : left > 0 && since >= RX_QUIET_MS ? String(Math.min(3, Math.floor(left / 1000))) : '';
  if (txt === gapShown) return;
  gapShown = txt;
  const el = $('gap-cd'), box = $('spec-box');
  const showBox = !!txt && box.offsetParent !== null && box.clientHeight > 0;
  if (showBox) el.style.fontSize = Math.max(14, Math.round(Math.min(box.clientHeight * 0.5 * 0.8, box.clientWidth * 0.25 / 0.6 * 0.8))) + 'px';
  el.textContent = showBox ? txt : '';
  el.classList.toggle('hidden', !showBox);
  if (!talking || qk > 0) $('ptt-time').textContent = txt && !showBox ? txt : '';
  pttLabel();
}

function guardOn() { return ptt.mode === 'tap' || hsTx; }
function guardSec() { return Math.min(ptt.guard, totSec); }

function guardBeep() {
  try {
    const c = ctx || newAudioCtx();
    const out = ctx ? (mediaDest || ctx.destination) : c.destination;
    const t0 = c.currentTime + 0.02;
    [0, 0.2].forEach((d) => {
      const o = c.createOscillator(), g = c.createGain();
      o.frequency.value = 1000;
      g.gain.setValueAtTime(0, t0 + d);
      g.gain.linearRampToValueAtTime(0.18, t0 + d + 0.005);
      g.gain.setValueAtTime(0.18, t0 + d + 0.075);
      g.gain.linearRampToValueAtTime(0, t0 + d + 0.08);
      o.connect(g); g.connect(out);
      o.start(t0 + d); o.stop(t0 + d + 0.09);
    });
    if (!ctx) setTimeout(() => { c.close().catch(() => {}); }, 700);
  } catch (e) {}
}

function talkTick() {
  if (!keyed || performance.now() < leadUntil) return;
  const secs = (performance.now() - keyedAt) / 1000;
  if (!guardOn()) { $('ptt-time').textContent = fmtSecs(secs) + ' / ' + fmtSecs(totSec); return; }
  const left = guardSec() - secs;
  $('ptt-time').textContent = fmtSecs(Math.max(0, Math.ceil(left)));
  if (left <= GUARD_WARN_SEC && !guardWarned) {
    guardWarned = true;
    $('ptt').classList.add('guard-warn');
    guardBeep();
    if (navigator.vibrate) navigator.vibrate([60, 60, 60]);
  }
  if (left <= 0) {
    guardStop = 'Guard timer: unkeyed after ' + fmtSecs(guardSec()) + '.';
    if (chk && chk.running) chk.timeout++;
    pttUp();
    pttUi(wsReady ? 'ready' : 'off', guardStop, 'warn');
  }
}

function pttPress(e) {
  if (ptt.mode !== 'tap') { try { $('ptt').setPointerCapture(e.pointerId); } catch (x) {} pttDown(e); return; }
  e.preventDefault();
  if (talking) { if (performance.now() - tapAt >= TAP_IGNORE_MS) pttUp(); return; }
  tapAt = performance.now();
  pttDown(e);
}

function pttRelease(e) { if (ptt.mode !== 'tap') pttUp(e); }

function pttKey(e, down) {
  if (e.key !== ' ' && e.key !== 'Enter') return;
  if (ptt.mode !== 'tap') { if (down && !e.repeat) pttDown(e); else if (!down) pttUp(e); return; }
  e.preventDefault();
  if (down && !e.repeat) pttPress(e);
}

function pttSetUi() {
  $('ptt-hold').checked = ptt.mode === 'hold';
  $('ptt-tap').checked = ptt.mode === 'tap';
  $('ptt-guard').value = String(ptt.guard);
  $('ptt-gap').checked = !!ptt.gap;
  const g = Number($('ptt-guard').value);
  $('ptt-guard-note').textContent = g > totSec ? 'The node\'s TX time-out is ' + fmtSecs(totSec) + ', so it stops then.' : '';
  $('ptt-src').textContent = pttSrc === 'phone' ? 'Saved on this phone; a copy is kept on the Pi.'
    : pttSrc === 'pi' ? 'This phone had nothing saved, so these came from the Pi.' : 'Defaults (nothing saved yet).';
  pttLabel();
}

async function pttFromPi(force) {
  if (pttSrc === 'phone' && !force) { pttSetUi(); return null; }
  const d = await api('/api/config');
  if (!d.ok) return d;
  const c = d.config || {};
  if ((c.ptt_mode === 'hold' || c.ptt_mode === 'tap') && PTT_GUARDS.includes(Number(c.ptt_guard_sec))) {
    ptt = {mode: c.ptt_mode, guard: Number(c.ptt_guard_sec), gap: c.ptt_rx_gap === true};
    pttSrc = 'pi';
  }
  if (force) {
    try { localStorage.setItem('nlPtt', JSON.stringify(ptt)); pttSrc = 'phone'; } catch (e) {}
  }
  pttSetUi();
  return d;
}

async function pttSave() {
  if (talking) pttUp();
  ptt = {mode: $('ptt-tap').checked ? 'tap' : 'hold', guard: Number($('ptt-guard').value) || 60, gap: $('ptt-gap').checked};
  let local = true;
  try { localStorage.setItem('nlPtt', JSON.stringify(ptt)); pttSrc = 'phone'; } catch (e) { local = false; }
  const d = await post('/api/config', {ptt_mode: ptt.mode, ptt_guard_sec: ptt.guard, ptt_rx_gap: ptt.gap});
  pttSetUi();
  if (!d.ok) { setMsg('ptt-set-msg', {ok: local, warn: true, message: 'Saved on this phone, but the copy on the Pi failed: ' + (d.error || '?'), error: d.error}); return; }
  setMsg('ptt-set-msg', local ? {ok: true, message: 'Saved on this phone, with a copy on the Pi.'}
    : {ok: true, warn: true, message: 'This browser can\'t keep settings, so they were saved on the Pi only.'});
}

async function pttRestore() {
  if (talking) pttUp();
  const d = await pttFromPi(true);
  setMsg('ptt-set-msg', d && d.ok ? {ok: true, message: 'Restored from the Pi.'} : (d || {ok: false, error: 'Failed.'}));
}

async function loadFavs() {
  const d = await api('/api/favorites');
  if (!d.ok) return;
  favs = d.favs || [];
  favMax = d.max || 10;
  const sel = $('c-fav'), keep = sel.value;
  sel.innerHTML = '';
  favNets = d.nets || [];
  favNetLinks = d.net_links || {};
  favModes = d.modes || favModes;
  favs.forEach((f, i) => addOption(sel, String(i), f.label || (modeName(f.mode) + ' ' + favNum(f))));
  tnNets();
  if (keep && Number(keep) < favs.length) sel.value = keep;
  $('c-empty').classList.toggle('hidden', favs.length > 0);
  $('c-pick').classList.toggle('hidden', favs.length === 0);
  showSelected();
  showSelected();
}

let listenLink = null;  // live link from the status poll: {state, mode, label, tag}
function listenBtnText(on) {
  $('listen-btn').innerHTML = '<span class="lb">' + (on ? 'Disconnect' : 'Connect') + '<br>feed</span>';
}
function listenLinkShow() {
  const el = $('ptt-info');
  el.textContent = '';
  const k = listenLink;
  if (!k) { el.textContent = '-'; return; }
  if (k.state === 'unreachable') { el.textContent = 'Node unreachable'; return; }
  if (k.state === 'none') { el.textContent = 'Not connected'; return; }
  if (k.state === 'idle' || k.state === 'noasl') el.textContent = k.label;
  else {
    if (k.mode) { const b = document.createElement('span'); b.className = 'lk-badge'; b.dataset.mode = k.mode; b.textContent = k.mode; el.append(b, ' '); }
    el.append(k.label + (k.state === 'linking' ? ' (connecting)' : ''));
  }
  if (k.tag) { const t = document.createElement('span'); t.className = 'muted'; t.textContent = ' · ' + k.tag; el.append(t); }
}

function paintModes() {
  const f = favs[Number($('c-fav').value)];
  $('cd-tune').dataset.mode = $('t-mode') ? $('t-mode').value : '';
  $('c-fav').closest('.card').dataset.mode = f ? f.mode : '';
  $('c-mode').dataset.mode = f ? f.mode : '';
}

function showSelected() {
  const f = favs[Number($('c-fav').value)];
  $('c-mode').textContent = f ? modeName(f.mode) : '';
  paintModes();
  $('c-num').textContent = f ? favNum(f) : '';
  $('c-label').textContent = f ? f.label : '';
  connectLabel();
}

function selectedLinked() {
  const f = favs[Number($('c-fav').value)];
  return !!f && linkedTargets.has(f.target);
}

function connectLabel() {
  const b = $('c-connect'), on = selectedLinked();
  b.textContent = 'Connect';
  b.disabled = on || connBusy;
}

async function favConnect() {
  const i = $('c-fav').value;
  if (i === '' || selectedLinked()) return;
  const f = favs[Number(i)];
  netHide();
  const tune = f && (f.mode === 'M17' || DVS.includes(f.mode));
  await connectFlow({index: Number(i)}, (tune ? 'Tuning ' : 'Connecting to ') + (f ? f.label : 'the favorite') + '...',
    tune ? 'Tuning...' : 'Connecting... (checking the link for up to 15 s)');
  if ($('c-msg').classList.contains('ok')) { tuneDone = true; favSel = Number(i); }
}

let connMsgTimer = null, connBusy = false, connBack = false;
async function connectFlow(body, listenText, connectText, url, box) {
  url = url || '/api/connect';
  box = box || {msg: 'c-msg', btn: 'c-connect', ask: 'c-net'};
  $(box.btn).disabled = true;
  connBusy = true;
  note(box.msg, '', connectText);
  showTab('listen');
  if (connMsgTimer) { clearTimeout(connMsgTimer); connMsgTimer = null; }
  note('ptt-msg', '', listenText);
  let d = {};
  try { d = await post(url, body); }
  finally { $(box.btn).disabled = false; connBusy = false; }
  setMsg(box.msg, d);
  if (d.ok) {
    setMsg('ptt-msg', d);
    const shown = $('ptt-msg').textContent;
    connMsgTimer = setTimeout(() => { if ($('ptt-msg').textContent === shown) note('ptt-msg', '', ''); }, 8000);
  } else {
    if ($('ptt-msg').textContent === listenText) note('ptt-msg', '', '');
    if (tab === 'listen') { connBack = true; showTab('connect'); connBack = false; }
    if (d.need_net) { netAsk = {url: url, body: body, box: box, label: listenText}; $(box.ask).classList.remove('hidden'); }
  }
  pollStatus();
  return d;
}

let netAsk = null;
function netHide() {
  $('c-net').classList.add('hidden');
  $('t-ask').classList.add('hidden');
  netAsk = null;
}

async function netAnswer(action) {
  const a = netAsk;
  netHide();
  if (!a) return;
  if (action === '') { note(a.box.msg, '', ''); return; }
  const text = action === 'add' ? 'Adding the network to Node Controller and tuning...' : 'Tuning...';
  await connectFlow(Object.assign({}, a.body, {net_action: action}), a.label, text, a.url, a.box);
}

const TN_MODES = ['ASL', 'EchoLink', 'DMR', 'STFU', 'YSF', 'P25', 'NXDN', 'DSTAR', 'M17', 'SVX', 'ZELLO'];
const TN_SEARCH = ['ASL', 'EchoLink'];
const TN_HINT = {ASL: 'Node #, call or place', EchoLink: 'Node # or call', DMR: 'TG number', STFU: 'TG, ID or name', YSF: 'Name, # or IP:port', P25: 'TG # or host',
  NXDN: 'TG # or host', DSTAR: 'REF001 C or callsign', M17: 'M17-USA A', SVX: 'TG number', ZELLO: 'Channel name'};
const TN_NOUN = {ASL: 'nodes', EchoLink: 'stations', STFU: 'talkgroups', YSF: 'reflectors', P25: 'talkgroups', NXDN: 'talkgroups', DSTAR: 'reflectors', M17: 'reflectors',
  SVX: 'talkgroups', ZELLO: 'channels'};
const TN_LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
const TN_TYPED = {ASL: /^\d{1,7}$/, EchoLink: /^\d{1,6}$/, DMR: /^\d{1,8}$/, STFU: /^\d{1,8}$/, P25: /^\d{1,8}$/, NXDN: /^\d{1,8}$/,
  YSF: /^(\d{1,5}|[A-Za-z0-9.-]+:\d{1,5})$/,
  DSTAR: /^(?:(?:REF|XRF|DCS)\d{3}|[A-Z0-9]{1,3}\d[A-Z]{1,4})(?:\s+[A-Z])?$/i,
  M17: /^[A-Z0-9]+-[A-Z0-9-]{1,14}(?:\s+(?:[A-Z]|@ALL))?$/i, SVX: /^\d{1,9}$/,
  ZELLO: /^[^|\x00-\x1f\x7f]{1,128}$/};
const SIZE_SETS = {
  tn: {store: 'nlTuneSize', def: {h: 40, font: 14}},
  lt: {store: 'nlListenSize', def: {font: 15, h: 64}},
  sett: {store: 'nlSetupSize', def: {font: 15, h: 44}}};
const tnLists = {};
let favNetLinks = {}, tnWin = null, tnTimer = 0, tnState = {};

function tnRemember() {
  tnState = {mode: $('t-mode').value, net: $('t-net').value || tnState.net, mod: $('t-mod').value,
    find: $('t-find').value, pick: $('t-pick').value};
}

function sizeLoad(p) {
  let v = {};
  try { v = JSON.parse(localStorage.getItem(SIZE_SETS[p].store) || '{}') || {}; } catch (e) {}
  const def = SIZE_SETS[p].def;
  Object.keys(def).forEach((k) => {
    const n = Number(v[k]), r = $(p + '-' + k);
    r.value = Number.isFinite(n) && n >= Number(r.min) && n <= Number(r.max) ? n : def[k];
  });
  sizeApply(p, false);
}

function sizeApply(p, save) {
  const v = {};
  Object.keys(SIZE_SETS[p].def).forEach((k) => {
    v[k] = Number($(p + '-' + k).value);
    document.documentElement.style.setProperty('--' + p + '-' + k, v[k] + 'px');
    $(p + '-' + k + '-v').textContent = v[k] + ' px';
  });
  if (save) { try { localStorage.setItem(SIZE_SETS[p].store, JSON.stringify(v)); } catch (e) {} }
}

function sizeReset(p) {
  const def = SIZE_SETS[p].def;
  Object.keys(def).forEach((k) => { $(p + '-' + k).value = def[k]; });
  sizeApply(p, false);
  try { localStorage.removeItem(SIZE_SETS[p].store); } catch (e) {}
}

function sizeInit(p) {
  Object.keys(SIZE_SETS[p].def).forEach((k) => $(p + '-' + k).addEventListener('input', () => sizeApply(p, true)));
  $(p + '-reset').addEventListener('click', () => sizeReset(p));
  sizeLoad(p);
}

function tnInit() {
  const m = $('t-mode');
  TN_MODES.forEach((x) => addOption(m, x, modeName(x)));
  m.value = 'ASL';
  $('t-find').value = tnState.find || '';
  $('t-mode').addEventListener('change', () => { tnMode(false); paintModes(); });
  $('c-fav').addEventListener('change', paintModes);
  $('t-net').addEventListener('change', () => { tnButtons(); tnRemember(); });
  $('t-mod').addEventListener('change', () => { tnButtons(); tnRemember(); });
  $('t-find').addEventListener('input', () => {
    tnButtons();
    clearTimeout(tnTimer);
    const m = $('t-mode').value;
    tnTimer = setTimeout(() => { if (TN_SEARCH.includes(m)) tnSearch(m); else tnFill(); tnRemember(); }, TN_SEARCH.includes(m) ? 300 : 150);
  });
  $('t-find').addEventListener('keydown', (e) => { if (e.key === 'Enter') tnConnect(); });
  $('t-pick').addEventListener('change', () => { tnMods(); tnButtons(); tnRemember(); });
  $('t-go').addEventListener('click', tnConnect);
  $('t-disc').addEventListener('click', () => linksDisconnect('t-msg'));
  $('t-lh').addEventListener('click', tnOpenLink);
  $('t-save').addEventListener('click', tnSaveFav);
  sizeInit('tn');
  tnMode(true);
}

function tnNets() {
  const sel = $('t-net'), keep = sel.value || tnState.net;
  sel.innerHTML = '';
  if (!favNets.length) addOption(sel, '', 'No networks');
  favNets.forEach((n) => addOption(sel, n, n));
  if (keep && favNets.includes(keep)) sel.value = keep;
  const m = $('t-mode').value;
  if (m === 'DMR') tnFill();
  else if (TN_SEARCH.includes(m)) { if (!tnLists[m]) tnSearch(m); }
  else tnLoad(m);
}

function tnMods() {
  const m = $('t-mode').value, sel = $('t-mod'), keep = sel.value || tnState.mod, r = tnRow();
  const list = m === 'M17' ? ['@ALL'].concat((r && r[3] ? r[3] : TN_LETTERS).split('')) : TN_LETTERS.split('');
  sel.innerHTML = '';
  list.forEach((x) => addOption(sel, x, x === '@ALL' ? 'All' : x));
  sel.value = list.includes(keep) ? keep : (m === 'M17' ? '@ALL' : 'C');
}

function tnMode(first) {
  const m = $('t-mode').value;
  netHide();
  note('t-msg', '', '');
  $('t-net').classList.toggle('hidden', m !== 'DMR');
  $('t-mod').classList.toggle('hidden', m !== 'DSTAR' && m !== 'M17');
  $('t-pick').classList.toggle('hidden', m === 'DMR');
  $('t-find').placeholder = TN_HINT[m];
  if (!first) $('t-find').value = '';
  tnMods();
  tnFill(first ? tnState.pick : '');
  if (TN_SEARCH.includes(m)) { if (authed) tnSearch(m, first ? tnState.pick : undefined); }
  else if (m !== 'DMR' && authed) tnLoad(m);
  if (!first) tnRemember();
}

async function tnLoad(m, want) {
  const c = tnLists[m];
  if (c && (c.loading || Date.now() - c.at < 300000)) return;
  const s = tnLists[m] = Object.assign(c || {rows: [], files: [], found: false}, {loading: true, at: Date.now(), err: ''});
  if (!c) tnFill(want);
  const d = await api('/api/tune-list?mode=' + encodeURIComponent(m));
  s.loading = false;
  if (d.ok) {
    s.rows = d.rows || [];
    s.found = !!d.found;
    s.files = d.files || [];
    s.rows.forEach((r) => { r.s = (r[0] + ' ' + r[1]).toLowerCase(); });
  } else {
    s.at = 0;
    s.err = d.error || 'Could not load the list.';
  }
  if ($('t-mode').value === m) tnFill(want);
}

let tnSeq = 0;
async function tnSearch(m, want) {
  const q = $('t-find').value.trim();
  const seq = ++tnSeq;
  if (q.length < 2) {
    tnLists[m] = {search: true, short: true, rows: [], found: true, files: [], count: 0};
    tnFill(want);
    return;
  }
  const d = await api('/api/tune-search?mode=' + encodeURIComponent(m) + '&q=' + encodeURIComponent(q));
  if (seq !== tnSeq || $('t-mode').value !== m) return;
  const s = tnLists[m] = {search: true, rows: d.rows || [], found: !!d.found, files: d.file ? [d.file] : [],
    count: d.count || 0, err: d.ok ? '' : (d.error || 'Search failed.')};
  s.rows.forEach((r) => { r.s = (r[0] + ' ' + r[1]).toLowerCase(); });
  tnFill(want);
}

let tunedNow = '';
function findFavFor(tb) {
  return favs.find((x) => x.mode === tb.mode && x.num === String(tb.num)
    && (tb.mode !== 'DMR' || x.net === tb.net) && (tb.mode !== 'M17' && tb.mode !== 'DSTAR' || x.module === tb.module));
}

function tnLinkedB(tb) {
  if (!tb) return false;
  const fav = findFavFor(tb);
  if (fav) return linkedTargets.has(fav.target);
  return !!tunedNow && tunedNow.includes(String(tb.num));
}

function tnLinked() { return tnLinkedB(tnBody()); }

// Session-only memory (cleared on restart): Tune card link and favorite choice
let tnLast = null, tnPrimed = false, defaultMode = '', tuneDone = false, favSel = null;

function tnSnap() {
  return {mode: $('t-mode').value, net: $('t-net').value, mod: $('t-mod').value,
    find: $('t-find').value, pick: $('t-pick').value};
}

function defaultSel() {
  return {mode: TN_MODES.includes(defaultMode) ? defaultMode : 'ASL', net: '', mod: '', find: '', pick: ''};
}

function tnSetSel(s) {
  tnPrimed = true;
  tnState = {mode: s.mode, net: s.net || '', mod: s.mod || '', find: s.find || '', pick: s.pick || ''};
  $('t-mode').value = s.mode;
  paintModes();
  $('t-find').value = s.find || '';
  tnMode(true);
  if (s.net && favNets.includes(s.net)) $('t-net').value = s.net;
  if (s.mod) $('t-mod').value = s.mod;
  tnButtons();
}

function connectTabEnter() {
  if (connBack) { if (!daPoll) daStatus(); return; }
  if (favs.length) {
    const i = tuneDone && favSel !== null && favSel < favs.length ? favSel : 0;
    $('c-fav').value = String(i);
    showSelected();
  }
  if (tnLast && tnLinkedB(tnLast.b)) tnSetSel(tnLast.snap);
  else tnSetSel(defaultSel());
  if (!daPoll) daStatus();
}

function tnRow() {
  const s = tnLists[$('t-mode').value], v = $('t-pick').value;
  return s && v ? s.rows.find((r) => r[0] === v) || null : null;
}

function tnFill(want) {
  const m = $('t-mode').value, s = tnLists[m], sel = $('t-pick');
  if (m === 'DMR') {
    $('t-list').textContent = favNets.length ? 'Type the talkgroup number.' : 'Add a DMR network on the Setup tab (Digital card) first.';
    tnButtons();
    return;
  }
  const keep = want !== undefined ? want : (sel.value || tnState.pick || '');
  sel.textContent = '';
  if (s && s.search && (s.short || !s.found || s.err)) {
    addOption(sel, '', 'Type to search...');
    sel.disabled = true;
    $('t-list').textContent = s.err ? s.err : s.short ? 'Type 2 or more characters to search, or a ' + (m === 'ASL' ? 'node' : 'station') + ' number.'
      : 'No ' + (m === 'ASL' ? 'AllStar node list (' + (s.files[0] || 'astdb.txt') + ')' : 'EchoLink station list (is EchoLink loaded in Asterisk?)')
        + ' was found. You can still type a number.';
    tnButtons();
    return;
  }
  if (!s || s.loading || !s.found) {
    addOption(sel, '', s && !s.loading ? 'No list' : 'Loading...');
    sel.disabled = true;
    $('t-list').textContent = !s || s.loading ? 'Loading the ' + modeName(m) + ' list...'
      : (s.err || 'No ' + modeName(m) + ' list was found on the Pi.') + ' You can still type one.';
    tnButtons();
    return;
  }
  const words = $('t-find').value.toLowerCase().split(/\s+/).filter(Boolean);
  const list = s.search ? s.rows : s.rows.filter((r) => words.every((w) => r.s.includes(w)));
  addOption(sel, '', list.length ? 'Select... (' + list.length.toLocaleString() + ')' : 'No matches');
  const frag = document.createDocumentFragment();
  list.forEach((r) => { const o = document.createElement('option'); o.value = r[0]; o.textContent = r[1]; frag.appendChild(o); });
  sel.appendChild(frag);
  sel.disabled = list.length === 0;
  if (keep && list.some((r) => r[0] === keep)) sel.value = keep;
  else if (list.length === 1) sel.value = list[0][0];
  const n = list.length, t = s.search ? s.count : s.rows.length, noun = t === 1 ? TN_NOUN[m].slice(0, -1) : TN_NOUN[m];
  $('t-list').textContent = s.search ? (t === 0 ? 'No matches (' + s.files.join(', ') + ').'
      : n < t ? 'Showing ' + n + ' of ' + t.toLocaleString() + ' matches (' + s.files.join(', ') + '). Type more to narrow it down.'
      : t.toLocaleString() + ' ' + (t === 1 ? 'match' : 'matches') + ' (' + s.files.join(', ') + ').')
    : (n === t ? t.toLocaleString() + ' ' + noun
      : 'Showing ' + n.toLocaleString() + ' of ' + t.toLocaleString() + ' ' + noun) + ' (' + s.files.join(', ') + ').';
  if (m === 'M17') tnMods();
  tnButtons();
}

function tnBody() {
  const m = $('t-mode').value, r = tnRow(), t = $('t-find').value.trim(), typed = TN_TYPED[m].test(t) ? t : '';
  const b = {mode: m};
  if (m === 'DMR') {
    b.net = $('t-net').value;
    b.num = typed;
  } else if (r) {
    b.num = r[0];
    if (['YSF', 'STFU', 'ASL', 'EchoLink'].includes(m)) b.label = r[1];
  } else {
    b.num = typed;
  }
  if (m === 'DSTAR' || m === 'M17') b.module = $('t-mod').value;
  return b.num && (m !== 'DMR' || b.net) ? b : null;
}

function tnName(b) {
  return modeName(b.mode) + (b.net ? ' ' + b.net : '') + ' ' + (b.label || b.num) + (b.module && !/\s/.test(b.num) ? ' ' + b.module : '');
}

function tnLink() {
  const m = $('t-mode').value;
  if (m === 'DMR') return favNetLinks[$('t-net').value] || '';
  const r = tnRow();
  return r ? r[2] || '' : '';
}

function tnButtons() {
  const ok = !!tnBody();
  const on = tnLinked(), go = $('t-go');
  go.textContent = 'Connect';
  go.disabled = connBusy || on || !ok;
  $('t-save').disabled = !ok;
  $('t-lh').classList.toggle('lh-off', !tnLink());
  $('t-lh').setAttribute('aria-disabled', tnLink() ? 'false' : 'true');
  $('t-lh').disabled = !tnLink();
}

function lhNamed(u, name) {
  const n = String(name || '').replace(/[^A-Za-z0-9 .+/&_-]/g, '').trim().slice(0, 24);
  if (!u || !n) return u;
  const h = u.indexOf('#');
  const base = h < 0 ? u : u.slice(0, h);
  const frag = h < 0 ? '' : u.slice(h + 1);
  return base + '#' + (frag ? frag + '&' : '') + 'nc-name=' + encodeURIComponent(n);
}

function tnOpenLink() {
  const u = tnLink();
  if (!u) return;
  const m = $('t-mode').value;
  const named = lhNamed(u, m === 'DMR' ? $('t-net').value : m);
  if (tnWin && !tnWin.closed) { tnWin.location.href = named; tnWin.focus(); }
  else tnWin = window.open(named, 'nt_lh');
}

async function tnConnect() {
  const b = tnBody();
  if (!b || connBusy) return;
  netHide();
  tnRemember();
  const link = TN_SEARCH.includes(b.mode);
  await connectFlow(b, (link ? 'Connecting to ' : 'Tuning ') + tnName(b) + '...', link ? 'Connecting... (checking the link for up to 15 s)' : 'Tuning...',
    '/api/tune', {msg: 't-msg', btn: 't-go', ask: 't-ask'});
  if ($('t-msg').classList.contains('ok')) {
    tnLast = {b: b, snap: tnSnap(), seen: false};
    tuneDone = true;
    const fav = findFavFor(b);
    if (fav) favSel = favs.indexOf(fav);
  }
  tnButtons();
}

async function tnSaveFav() {
  const b = tnBody();
  if (!b) return;
  $('t-save').disabled = true;
  try { setMsg('t-msg', await post('/api/tune/save', b)); }
  finally { tnButtons(); }
  loadFavs();
}

let daPoll = null, daMine = false, daList = 'md380-emu, Analog_Bridge, MMDVM_Bridge, USRP2M17 and Asterisk';

function daShow(d) {
  if (!d || !d.ok) return;
  if (d.installed) {
    daList = d.installed.length ? d.installed.join(', ') : '';
  }
  $('da-btn').disabled = !!d.running;
  const steps = d.steps || [];
  if (d.running) {
    const i = steps.findIndex((x) => x.state === 'running');
    note('da-msg', 'warn', i >= 0 ? steps[i].name + '... (' + (i + 1) + ' of ' + steps.length + ')' : 'Working...');
  } else if (daMine && d.message) {
    const bad = steps.filter((x) => x.state === 'failed' || x.state === 'warn').map((x) => x.name + ': ' + x.note);
    note('da-msg', d.level === 'err' ? 'err' : (bad.length ? 'warn' : 'ok'), d.message + (bad.length ? ' ' + bad.join('; ') + '.' : ''));
  }
}

async function daStatus() {
  daPoll = null;
  const d = await api('/api/disconnect-all/status');
  daShow(d);
  if (d.ok && d.running) { daPoll = setTimeout(daStatus, 1000); return; }
  if (d.ok && daMine && d.finished) { tnLast = null; tnButtons(); pollStatus(); }
}

async function daGo() {
  if (!confirm('Disconnect All?\n\nStops any transmission or test, drops every link and restarts ' + (daList || 'the node services') +
               '. The node is off the air until they are back up, up to a minute or two.')) return;
  if (chk && chk.running) await chkStop();
  $('da-btn').disabled = true;
  const d = await post('/api/disconnect-all', {});
  if (!d.ok) { $('da-btn').disabled = false; note('da-msg', 'err', d.error || 'Could not start Disconnect All.'); return; }
  daMine = true;
  tnLast = null;
  note('da-msg', 'warn', d.message || 'Disconnect All started.');
  if (daPoll) clearTimeout(daPoll);
  daStatus();
}

async function linksDisconnect(msgId) {
  tnLast = null;
  note(msgId, '', 'Disconnecting...');
  try { setMsg(msgId, await post('/api/disconnect-links', {})); }
  finally { connectLabel(); tnButtons(); }
  setTimeout(pollStatus, 1000);
}

async function loadNode() {
  const d = await api('/api/node');
  if (!d.ok) { note('nd-msg', 'err', d.error || 'Could not read rpt.conf.'); sum('rx', 'Could not read rpt.conf'); return; }
  $('nd-path').textContent = d.path;
  $('nd-line').textContent = d.hook_line;
  const sel = $('nd-select'), keep = sel.value;
  sel.innerHTML = '';
  const tb = $('nd-rows');
  tb.innerHTML = '';
  d.nodes.forEach((n) => {
    if (n.node === '1921') return;
    addOption(sel, n.node, n.node);
    const tr = document.createElement('tr');
    const a = document.createElement('td'); a.textContent = n.node;
    const b = document.createElement('td');
    if (n.ours) b.textContent = n.ours_port_ok ? 'Sends audio here' : 'Sends audio here, but to another UDP port (press Send again)';
    else if (n.outstream) b.textContent = 'Other outstreamcmd: ' + n.outstream;
    else if (n.inherited) b.textContent = 'Inherits outstreamcmd from [' + n.inherited.template + ']: ' + n.inherited.value;
    else b.textContent = 'Not sending';
    tr.appendChild(a); tr.appendChild(b); tb.appendChild(tr);
  });
  const hooked = d.nodes.find((n) => n.ours);
  sel.value = keep || (hooked ? hooked.node : (d.config_node || (d.nodes[0] ? d.nodes[0].node : '')));
  sum('rx', !hooked ? 'Not set up' : hooked.ours_port_ok ? 'Node ' + hooked.node + ' sends audio here' : 'Node ' + hooked.node + ': wrong UDP port');
}

let lfBusy = false;
function lfShow(l) {
  if (!l || lfBusy) return;
  if (document.activeElement !== $('lf-pick')) $('lf-pick').value = l.pick;
  const last = l.last ? ' Went back to the main feed ' + l.falls + (l.falls === 1 ? ' time' : ' times') + ', last on '
    + new Date(l.last.at * 1000).toLocaleString([], {month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'}) + (l.note ? '' : ': ' + l.last.why) + '.' : '';
  const text = l.pick !== 'node' ? '' : (l.note || 'Listen plays node 1921.') + last, cls = l.pick !== 'node' ? '' : l.note ? 'warn' : 'ok';
  if ($('lf-state').textContent !== text || $('lf-state').className !== (cls ? 'msg ' + cls : 'msg')) note('lf-state', cls, text);
}
async function lfSet() {
  const pick = $('lf-pick').value;
  lfBusy = true;
  $('lf-pick').disabled = true;
  try { setMsg('lf-msg', await post('/api/config', {listen_from: pick})); }
  finally { lfBusy = false; $('lf-pick').disabled = false; }
  $('lf-pick').blur();
  pollStatus();
}

async function nodeEnable() {
  const n = $('nd-select').value;
  if (!n) return;
  setMsg('nd-msg', await post('/api/node/enable', {node: n}));
  loadNode(); loadTx();
}

async function nodeDisable() {
  setMsg('nd-msg', await post('/api/node/disable', {}));
  loadNode();
}

let svcBusy = false, svcLast = null, svcRestarting = {};
const SVC_DOT = {on: 'sv-on', warn: 'sv-warn', fail: 'sv-fail', off: 'sv-off'};
const SVC_REG_LIGHT = {registered: 'on', unregistered: 'fail', unknown: 'warn', private: 'off', none: 'off'};
function svcHm(t) {
  const d = new Date(t * 1000);
  return ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
}
function svcTick() {
  if (!authed || tab !== 'setup' || document.visibilityState !== 'visible' || !foldOpen('svc')) return;
  if (NET.gate('svc', 10000)) return;
  svcPoll();
}
async function svcPoll() {
  if (svcBusy || !authed) return;
  svcBusy = true;
  try { svcRender(await api('/api/services')); } finally { svcBusy = false; }
}
function svcRender(d) {
  svcLast = d;
  if (!d || !d.ok) {
    $('sv-reg-txt').textContent = (d && d.error) || 'Could not read the services.';
    sum('svc', 'unavailable');
    return;
  }
  const r = d.reg || {};
  $('sv-reg-dot').className = 'sv-dot ' + SVC_DOT[SVC_REG_LIGHT[r.state] || 'warn'];
  $('sv-reg').className = 'sv-reg sv-b-' + (SVC_REG_LIGHT[r.state] || 'warn');
  $('sv-reg-txt').textContent = (r.detail || '') + (r.node && r.state !== 'none' ? ' - node ' + r.node : '') + (r.since ? ' - since ' + svcHm(r.since) : '');
  const box = $('sv-list');
  box.innerHTML = '';
  let bad = SVC_REG_LIGHT[r.state] === 'fail' ? 1 : 0, warn = SVC_REG_LIGHT[r.state] === 'warn' ? 1 : 0;
  (d.services || []).forEach((s) => {
    const light = svcRestarting[s.key] ? 'warn' : s.light;
    const detail = svcRestarting[s.key] ? 'Restarting...' : s.detail;
    if (light === 'fail') bad++;
    if (light === 'warn') warn++;
    const row = document.createElement('div');
    row.className = 'sv-row';
    const dot = document.createElement('span');
    dot.className = 'sv-dot ' + SVC_DOT[light];
    const name = document.createElement('div');
    name.className = 'sv-name';
    const b = document.createElement('b');
    b.textContent = s.label;
    const det = document.createElement('span');
    det.className = 'sv-det' + (light === 'fail' ? ' sv-bad' : light === 'warn' ? ' sv-warnt' : '');
    det.textContent = detail;
    name.appendChild(b);
    name.appendChild(det);
    row.appendChild(dot);
    row.appendChild(name);
    if (s.restartable) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn' + (s.key === 'asterisk' ? ' danger' : '');
      btn.textContent = 'Restart';
      btn.disabled = !!svcRestarting[s.key];
      btn.addEventListener('click', () => svcRestart(s.key, s.label));
      row.appendChild(btn);
    }
    if (s.key === 'svxlink') {
      ['start', 'stop'].forEach((act) => {
        const sb = document.createElement('button');
        sb.type = 'button';
        sb.className = 'btn';
        sb.textContent = act === 'start' ? 'Start' : 'Stop';
        sb.disabled = !!svcRestarting[s.key];
        sb.addEventListener('click', () => svcControl(s.key, s.label, act));
        row.appendChild(sb);
      });
    }
    box.appendChild(row);
  });
  sum('svc', bad ? bad + ' need attention' : warn ? warn + ' to check' : 'all good');
  $('sv-src').textContent = d.source === 'nodecontrol' ? 'Node Controller' : d.source === 'nodetalker' ? 'Node Talker' : String(d.source || '');
  $('sv-age').textContent = d.source === 'nodecontrol' && d.age_s != null ? ' (' + Math.round(d.age_s) + ' s old)' : '';
}
async function svcRestart(key, label) {
  const ask = key === 'asterisk' ? 'Restart Asterisk now? Every link on this node drops and reconnects.' : 'Restart ' + label + '?';
  if (!confirm(ask)) return;
  svcRestarting[key] = true;
  svcRender(svcLast);
  note('sv-msg', '', 'Restarting ' + label + '...');
  const d = await post('/api/services/restart', {key: key});
  delete svcRestarting[key];
  setMsg('sv-msg', d);
  svcPoll();
  setTimeout(svcPoll, 4000);
}

async function svcControl(key, label, action) {
  if (!confirm((action === 'start' ? 'Start ' : 'Stop ') + label + '?')) return;
  svcRestarting[key] = true;
  svcRender(svcLast);
  note('sv-msg', '', (action === 'start' ? 'Starting ' : 'Stopping ') + label + '...');
  const d = await post('/api/services/control', {key: key, action: action});
  delete svcRestarting[key];
  setMsg('sv-msg', d);
  svcPoll();
  setTimeout(svcPoll, 4000);
}

async function astRestart(msgId) {
  if (!confirm('Restart Asterisk now? Every link on this node drops and reconnects.')) return;
  note(msgId, '', 'Restarting Asterisk...');
  setMsg(msgId, await post('/api/asterisk/restart', {}));
  setTimeout(loadTx, 4000);
}

async function loadTx() {
  const d = await api('/api/tx');
  if (!d.ok) { $('tx-state').textContent = d.error || 'Could not read rpt.conf.'; sum('tx', 'Could not read rpt.conf'); return; }
  $('tx-node').textContent = d.node;
  $('tx-rxch').textContent = d.rxchannel;
  $('tx-main').textContent = d.main || '(not set)';
  let s;
  if (d.error) s = d.error;
  else if (!d.defined) s = 'Not set up.';
  else if (!d.ours) s = 'rpt.conf has a [' + d.node + '] node that Node Talker did not add.';
  else if (!d.nodes_line) s = 'Its [nodes] line is missing or has the wrong IAX port: press Add node 1921 to fix it.';
  else if (!d.rx_ok) s = 'Set up, but its rxchannel is not ' + d.rxchannel + '.';
  else if (d.linked === null) s = 'Set up. Asterisk does not know it yet: restart Asterisk.';
  else s = d.linked ? 'Set up and linked to node ' + d.main + '.' : 'Set up; linking to node ' + d.main + ' (checked every 20 s).';
  $('tx-state').textContent = s;
  sum('tx', d.error ? 'Could not read rpt.conf' : !d.defined ? 'Not set up' : !(d.ours && d.nodes_line && d.rx_ok) ? 'Needs attention'
    : d.linked === null ? 'Restart Asterisk' : d.linked ? 'Set up and linked' : 'Set up, linking');
  $('tx-add').disabled = d.defined && d.nodes_line;
  $('tx-remove').disabled = !(d.defined && d.ours) && !d.nodes_line;
}

async function txEnable() { setMsg('tx-msg', await post('/api/tx/enable', {})); loadTx(); }
async function txDisable() {
  if (!confirm('Remove node 1921 from rpt.conf? Push-to-talk stops working until it is added again.')) return;
  setMsg('tx-msg', await post('/api/tx/disable', {})); loadTx();
}

function favCopy(f) { return {mode: f.mode, num: f.num, module: f.module, net: f.net, ip: f.ip, label: f.label, rx_gain_db: f.rx_gain_db, tx_gain_db: f.tx_gain_db}; }

async function loadFavEditor() {
  const d = await api('/api/favorites');
  if (!d.ok) return;
  favEdit = (d.favs || []).map(favCopy);
  favMax = d.max || 15;
  favNets = d.nets || [];
  favModes = d.modes || favModes;
  drawFavEditor();
  if (foldOpen('fav')) loadDashFavs();
}

async function loadDashFavs() {
  const dd = await api('/api/dash-favorites');
  dashFavs = dd.ok ? dd.favs : [];
  const sel = $('fe-dash');
  sel.innerHTML = '';
  addOption(sel, '', dashFavs.length ? 'From the Dashboard...' : 'No Dashboard favorites found');
  dashFavs.forEach((f, i) => addOption(sel, String(i), f.label || (modeName(f.mode) + ' ' + favNum(f))));
  feDashUi();
}

function drawFavEditor() {
  const box = $('fe-rows');
  box.innerHTML = '';
  favEdit.forEach((f, i) => {
    const row = document.createElement('div'); row.className = 'fav-row';
    const m = document.createElement('select'); m.setAttribute('aria-label', 'Network ' + (i + 1));
    favModes.forEach((v) => addOption(m, v, modeName(v)));
    const n = document.createElement('input'); n.value = f.mode === 'DMR' ? f.num : favNum(f);
    const net = document.createElement('select'); net.className = 'fav-net'; net.setAttribute('aria-label', 'DMR network ' + (i + 1));
    addOption(net, '', favNets.length ? 'DMR network...' : 'Add a DMR network on the Digital card first');
    favNets.forEach((v) => addOption(net, v, v));
    if (f.net && !favNets.includes(f.net)) addOption(net, f.net, f.net + ' (not in the list)');
    net.value = f.net || '';
    net.onchange = () => { f.net = net.value; };
    const numUi = () => {
      const k = FAV_HINT[f.mode] || FAV_HINT.ASL;
      n.inputMode = k[2]; n.placeholder = k[0];
      n.setAttribute('aria-label', k[1] + ' ' + (i + 1));
      net.classList.toggle('hidden', f.mode !== 'DMR');
    };
    m.value = f.mode; m.onchange = () => { f.mode = m.value; numUi(); };
    numUi();
    n.oninput = () => { f.num = n.value.trim(); f.module = ''; f.ip = ''; };
    const l = document.createElement('input'); l.value = f.label; l.maxLength = 40; l.placeholder = 'Name';
    l.setAttribute('aria-label', 'Name ' + (i + 1)); l.oninput = () => { f.label = l.value; };
    const x = document.createElement('button'); x.type = 'button'; x.textContent = '✕'; x.setAttribute('aria-label', 'Remove favorite ' + (i + 1));
    x.onclick = () => { favEdit.splice(i, 1); drawFavEditor(); };
    const g = document.createElement('div'); g.className = 'fav-gain';
    const gain = (key, lab) => {
      const inp = document.createElement('input'); inp.type = 'text'; inp.inputMode = 'text'; inp.maxLength = 4;
      inp.placeholder = lab; inp.value = f[key] == null ? '' : String(f[key]);
      inp.setAttribute('aria-label', lab + ' gain ' + (i + 1) + ' (blank = global)');
      inp.oninput = () => { const v = inp.value.trim(); if (v === '') delete f[key]; else f[key] = v; };
      return inp;
    };
    const gl = document.createElement('span'); gl.textContent = 'Gain dB (blank = global)';
    g.appendChild(gl); g.appendChild(gain('rx_gain_db', 'RX dB')); g.appendChild(gain('tx_gain_db', 'TX dB'));
    row.appendChild(m); row.appendChild(n); row.appendChild(l); row.appendChild(x); row.appendChild(net); row.appendChild(g);
    box.appendChild(row);
  });
  $('fe-count').textContent = favEdit.length + ' / ' + favMax;
  $('fe-add').disabled = favEdit.length >= favMax;
  feDashUi();
}

function feDashUi() {
  $('fe-dash-add').disabled = favEdit.length >= favMax || !dashFavs.length || $('fe-dash').value === '';
}

function feAdd() { if (favEdit.length < favMax) { favEdit.push({mode: 'ASL', num: '', label: ''}); drawFavEditor(); } }
function feAddDash() {
  const i = $('fe-dash').value;
  if (i === '' || favEdit.length >= favMax) return;
  favEdit.push(favCopy(dashFavs[Number(i)]));
  drawFavEditor();
}
async function setupSave() {
  note('setup-msg', '', 'Saving...');
  await saveConfig();
  note('setup-msg', '', '');
}

async function feSave() {
  const d = await post('/api/favorites', {favs: favEdit});
  setMsg('fe-msg', d);
  if (d.ok) { favEdit = d.favs.map(favCopy); drawFavEditor(); loadFavs(); }
}


const SVC_TXT = {active: 'running', inactive: 'stopped', failed: 'failed', missing: 'not installed', unknown: '?'};

async function loadDigital() {
  const d = await api('/api/digital');
  if (!d.ok) return;
  const nc = d.control === 'nc';
  $('dg-control').textContent = nc ? 'Node Controller is running: Node Talker tunes through it' : 'Solo: Node Talker tunes DVSwitch and M17 itself';
  const found = [];
  found.push(d.dvswitch ? 'dvswitch.sh' : 'no dvswitch.sh');
  if (d.analog_bridge) found.push('Analog_Bridge');
  found.push(d.m17 ? 'USRP2M17' : 'no USRP2M17');
  if (d.m17_hosts) found.push('M17Hosts.json');
  $('dg-found').textContent = found.join(' · ');
  $('dg-svc').textContent = Object.keys(d.services || {}).map((k) => k + ' ' + (SVC_TXT[d.services[k]] || d.services[k])).join(' · ') || '-';
  $('dg-tuned').textContent = d.tuned || 'nothing';
  const b = d.bridges || {};
  $('dg-dbridge').value = d.set.digital_bridge; $('dg-dbridge').placeholder = b.digital || 'none';
  $('dg-mbridge').value = d.set.m17_bridge; $('dg-mbridge').placeholder = b.m17 || 'none';
  $('dg-call').value = d.set.callsign; $('dg-call').placeholder = d.callsign || 'none';
  const src = (v, s) => v ? v + (s && s !== 'set here' ? ' (from ' + s + ')' : '') : 'none found';
  $('dg-auto').textContent = 'In use: digital bridge ' + src(b.digital, b.digital_src) + ', M17 bridge ' + src(b.m17, b.m17_src)
    + ', callsign ' + src(d.callsign, d.callsign_src) + '. Leave a box empty to find it on its own.';
  $('dg-file').textContent = d.file || 'nodetalker_favorites.conf';
  $('nw-import').disabled = !d.dash_nets;
  sum('dig', [nc ? 'Node Controller' : 'Solo', d.tuned || '', (d.nets || []).length ? (d.nets.length + ' DMR network' + (d.nets.length > 1 ? 's' : '')) : ''].filter((x) => x).join(' · '));
  nets = (d.nets || []).map((n) => ({orig: n.name, name: n.name, address: n.address, url: n.url, password: '', has: n.has_password}));
  netMax = d.net_max || 10;
  drawNets();
}

function drawNets() {
  const box = $('nw-rows');
  box.innerHTML = '';
  nets.forEach((n, i) => {
    const row = document.createElement('div'); row.className = 'net-row';
    const mk = (key, ph, aria, cls, type) => {
      const el = document.createElement('input'); el.value = n[key] || ''; el.placeholder = ph;
      el.setAttribute('aria-label', aria + ' ' + (i + 1)); if (cls) el.className = cls; if (type) el.type = type;
      el.autocomplete = 'off'; el.oninput = () => { n[key] = el.value; }; return el;
    };
    const x = document.createElement('button'); x.type = 'button'; x.textContent = '✕'; x.setAttribute('aria-label', 'Remove network ' + (i + 1));
    x.onclick = () => { nets.splice(i, 1); drawNets(); };
    row.appendChild(mk('name', 'Name', 'Network name', '', ''));
    row.appendChild(mk('address', 'host:port', 'Network address', '', ''));
    row.appendChild(mk('password', n.has ? '(saved)' : 'Password', 'Network password', 'net-pw', 'password'));
    row.appendChild(x);
    row.appendChild(mk('url', 'Dashboard link (optional)', 'Network link', 'net-url', ''));
    box.appendChild(row);
  });
  $('nw-add').disabled = nets.length >= netMax;
}

function nwAdd() { if (nets.length < netMax) { nets.push({orig: '', name: '', address: '', url: '', password: '', has: false}); drawNets(); } }

async function nwSave() {
  const d = await post('/api/dmr-networks', {nets: nets.map((n) => ({orig: n.orig, name: n.name.trim(), address: n.address.trim(), url: (n.url || '').trim(), password: n.password}))});
  setMsg('nw-msg', d);
  if (d.ok) { loadDigital(); loadFavEditor(); loadFavs(); }
}

async function nwImport() {
  const d = await post('/api/dmr-networks/import', {});
  setMsg('nw-msg', d);
  if (d.ok) { loadDigital(); loadFavEditor(); }
}

async function dgSave() {
  const d = await post('/api/digital', {digital_bridge: $('dg-dbridge').value.trim(), m17_bridge: $('dg-mbridge').value.trim(), callsign: $('dg-call').value.trim()});
  setMsg('dg-msg', d);
  if (d.ok) loadDigital();
}

async function ffUpload() {
  const file = $('ff-up').files[0];
  $('ff-up').value = '';
  if (!file) return;
  if (file.size > 48 * 1024) { note('ff-msg', 'err', 'The file is too big for a favorites file.'); return; }
  const d = await post('/api/favorites-file', {text: await file.text()});
  setMsg('ff-msg', d);
  if (d.ok) { loadDigital(); loadFavEditor(); loadFavs(); }
}

const CFG_NUM = ['port', 'udp_port'], CFG_BOOL = ['public_listen', 'https', 'balancer_off', 'allow_wan'];
const AUDIO_NUM = ['max_listeners', 'tot_sec', 'kerchunk_delay_ms', 'kerchunk_quiet_sec', 'phone_lead_ms'], AUDIO_BOOL = ['busy_lockout', 'phone_tones', 'jitter_adapt', 'rx_plc'];
const AUDIO_TXT = ['phone_open', 'phone_close'];

async function loadConfig() {
  const d = await api('/api/config');
  if (!d.ok) return;
  CFG_NUM.forEach((k) => { $('cfg-' + k).value = d.config[k]; });
  CFG_BOOL.forEach((k) => { $('cfg-' + k).checked = !!d.config[k]; });
  $('cfg-public_hostname').value = d.config.public_hostname || '';
  loadInternet();
  AUDIO_NUM.forEach((k) => { $('cfg-' + k).value = d.config[k]; });
  AUDIO_BOOL.forEach((k) => { $('cfg-' + k).checked = !!d.config[k]; });
  AUDIO_TXT.forEach((k) => { $('cfg-' + k).value = d.config[k]; });
  sum('cfg', (d.config.https ? 'HTTPS' : 'HTTP') + ' · ' + d.config.max_listeners + ' listeners' + (d.config.public_listen ? ' · public' : '')
    + (ptt.mode === 'tap' ? ' · tap to talk ' + ptt.guard + ' s' : '') + (ptt.gap ? ' · 4 s wait' : ''));
  pttSetUi();
  $('tune-on').checked = !!d.config.tune_enabled;
  $('tune-tx').value = d.config.tx_gain_db;
  $('tune-rx').value = d.config.rx_gain_db;
  $('tune-jit').value = String(d.config.jitter_ms);
  $('tune-txbuf').value = String(d.config.tx_buffer_ms);
  $('rx-hpf').checked = !!d.config.rx_hpf;
  $('rx-agc').checked = !!d.config.rx_agc;
  $('rx-gate').value = String(d.config.rx_gate);
  $('rx-notch').value = String(d.config.rx_notch_hz || 0);
  $('rx-notch-auto').checked = !!d.config.rx_notch_auto;
  balOff = !!d.config.balancer_off;
  balSeeCfg(d.config);
  autoSync();
  tuneUi();
  $('tune-sysmon').classList.toggle('hidden', !sysmonPort);
  if (sysmonPort) $('tune-sysmon-link').href = 'https://' + location.hostname + ':' + sysmonPort + '/';
}

function tuneUi() {
  const on = $('tune-on').checked;
  $('tune-on-rx').checked = on;
  const clean = [];
  if ($('rx-hpf').checked) clean.push('300 Hz cut');
  if ($('rx-agc').checked) clean.push('auto level');
  if ($('rx-gate').value !== '0') clean.push('gate ' + ($('rx-gate').value === '2' ? 'strong' : 'light'));
  if (Number($('rx-notch').value) > 0) clean.push('CTCSS notch ' + Number($('rx-notch').value).toFixed(1) + ' Hz');
  else if ($('rx-notch-auto').checked) clean.push('CTCSS notch automatic');
  sum('lvl', [on ? 'TX ' + fmtGain(Number($('tune-tx').value)) + ' · RX ' + fmtGain(Number($('tune-rx').value)) : '']
    .concat(clean).filter((x) => x).join(' · ') || 'Off (audio unchanged)');
  ['tune-tx', 'tune-rx', 'tune-jit', 'tune-txbuf'].forEach((id) => { $(id).disabled = !on; });
  $('tune-tx-v').textContent = fmtGain(Number($('tune-tx').value));
  $('tune-rx-v').textContent = fmtGain(Number($('tune-rx').value));
  ['tune-body', 'tune-body-rx'].forEach((id) => { $(id).classList.toggle('muted', !on); $(id).classList.toggle('na', !on); });
  $('tune-body').title = $('tune-body-rx').title = on ? '' : 'Turn on Adjust audio levels to use these.';
}

async function saveTune(msgId = 'tune-msg') {
  const body = {tune_enabled: $('tune-on').checked, tx_gain_db: $('tune-tx').value,
    rx_gain_db: $('tune-rx').value, jitter_ms: $('tune-jit').value, tx_buffer_ms: $('tune-txbuf').value,
    rx_hpf: $('rx-hpf').checked, rx_agc: $('rx-agc').checked, rx_gate: $('rx-gate').value, rx_notch_hz: $('rx-notch').value, rx_notch_auto: $('rx-notch-auto').checked};
  AUDIO_NUM.forEach((k) => { body[k] = $('cfg-' + k).value; });
  AUDIO_BOOL.forEach((k) => { body[k] = $('cfg-' + k).checked; });
  AUDIO_TXT.forEach((k) => { body[k] = $('cfg-' + k).value.trim(); });
  const d = await post('/api/config', body);
  setMsg(msgId, d);
  if (d.ok) autoBootCheck();
}

function tuneReset() {
  $('tune-tx').value = 0; $('tune-rx').value = 0; $('tune-jit').value = '250'; $('tune-txbuf').value = '120'; tuneUi();
}

async function saveConfig() {
  const body = {};
  CFG_NUM.forEach((k) => { body[k] = $('cfg-' + k).value; });
  CFG_BOOL.forEach((k) => { body[k] = $('cfg-' + k).checked; });
  body.public_hostname = $('cfg-public_hostname').value;
  const d = await post('/api/config', body);
  setMsg('cfg-msg', d);
  if (d.ok) { publicListen = body.public_listen; balOff = !!body.balancer_off; autoSync(); loadNode(); loadInternet(); }
}

function netAgo(s) {
  if (s == null) return '';
  if (s < 90) return s + ' s ago';
  if (s < 5400) return Math.round(s / 60) + ' min ago';
  return Math.round(s / 3600) + ' h ago';
}

async function loadInternet() {
  const box = $('net-status');
  if (!box) return;
  const d = await api('/api/internet');
  box.replaceChildren();
  if (!d || !d.ok) return;
  const add = (text, cls) => { const p = document.createElement('div'); p.textContent = text; if (cls) p.className = cls; box.appendChild(p); };
  const t = d.tunnel || {};
  add('Tunnel: ' + (t.ready ? 'connected' : t.running ? 'running, not connected yet' : 'not found on this node'), t.ready ? 'st-ok' : 'st-warn');
  add('Address: ' + (d.url ? d.url + (d.url_kind === 'quick' ? ' (quick tunnel)' : '') : 'none yet'));
  if (d.allow_wan) {
    let line = 'Internet logins in the last 24 hours: ' + d.logins_ok + ' ok, ' + d.logins_failed + ' failed.';
    if (d.last_login) line += ' Last ok: ' + d.last_login.ip + ', ' + netAgo(d.last_login.ago) + '.';
    if (d.last_failure) line += ' Last failure: ' + d.last_failure.ip + ', ' + netAgo(d.last_failure.ago) + '.';
    add(line);
  } else {
    add('Internet access is off.');
  }
  (d.warnings || []).forEach((w) => add(w, 'st-warn'));
}

async function copyOut(text) {
  const viaApp = !!(window.NodeTalkerApp && typeof NodeTalkerApp.copyText === 'function');
  let ok = false;
  try {
    if (viaApp) ok = !!NodeTalkerApp.copyText(text);
    else if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); ok = true; }
  } catch (e) { ok = false; }
  if (!ok && !viaApp) {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0';
    document.body.appendChild(ta);
    ta.select();
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    ta.remove();
  }
  return ok ? '' : viaApp ? 'The app could not copy it.'
    : window.NodeTalkerApp ? 'Could not copy. Update Node Talker Mobile.' : 'Could not copy: the browser blocked the clipboard.';
}

async function logCopy() {
  const lines = Array.from($('log').childNodes).map((n) => n.textContent).slice(-200);
  if (!lines.length) { setMsg('log-copy-msg', {ok: true, warn: true, message: 'The log is empty.'}); return; }
  const count = lines.length + (lines.length === 1 ? ' line' : ' lines');
  const err = await copyOut('== Node Talker __VERSION__ · ' + location.hostname + ' · last ' + count + ' · copied ' + new Date().toLocaleString() + ' ==\n' + lines.join('\n') + '\n');
  setMsg('log-copy-msg', err ? {ok: false, error: err} : {ok: true, message: 'Copied ' + count + '.'});
}

let fcLast = null, fcBusy = false, fcAudio = null, fcPlaying = '', fcShown = '';
function fcTick() {
  if (!authed || tab !== 'setup' || document.visibilityState !== 'visible' || !foldOpen('fc')) return;
  if (!fcLast || !fcLast.on || NET.gate('fc', 5000)) return;
  fcPoll();
}
async function fcPoll() {
  if (fcBusy || !authed) return;
  fcBusy = true;
  try { fcRender(await api('/api/feedcheck')); } finally { fcBusy = false; }
}
function fcLeft(s) { return s >= 60 ? Math.ceil(s / 60) + ' min left' : s + ' s left'; }
function fcRender(d) {
  if (!d || !d.ok) { note('fc-head', 'err', (d && d.error) || 'Could not read the comparison.'); return; }
  fcLast = d;
  const v = d.verdict;
  $('fc-go').textContent = d.on ? 'Stop' : 'Start';
  $('fc-go').className = d.on ? 'btn' : 'btn primary';
  $('fc-min').disabled = d.on;
  $('fc-copy').disabled = !d.count;
  sum('fc', d.on ? 'Running, ' + fcLeft(d.left) : d.count ? d.count + ' heard' : '');
  note('fc-state', d.note ? 'warn' : '', d.note || (d.on ? 'Listening to both feeds, ' + fcLeft(d.left) + '. ' + d.count + ' heard.'
    : d.ended ? (d.ended === 'stopped' ? 'Stopped. ' : 'Finished. ') + d.count + ' heard.' : ''));
  note('fc-head', d.ended || d.on ? v.cls : '', d.ended || d.on ? v.head : '');
  const ul = $('fc-lines');
  ul.textContent = '';
  v.lines.forEach((t) => { const li = document.createElement('li'); li.textContent = t; ul.appendChild(li); });
  $('fc-todo').textContent = (d.on || d.ended) && v.todo.length ? 'Not heard yet: ' + v.todo.join('; ') + '.' : '';
  fcRows(d.rows);
}
function fcRows(rows) {
  const sig = fcPlaying + '|' + rows.map((r) => r.id + (r.clip ? 'c' : '') + r.at).join();
  if (sig === fcShown) return;
  fcShown = sig;
  const box = $('fc-list');
  box.textContent = '';
  rows.forEach((r) => {
    const row = document.createElement('div');
    row.className = 'fc-row';
    const b = document.createElement('b');
    b.textContent = new Date(r.at * 1000).toLocaleTimeString() + '  ' + r.who + (r.cont ? ' (continued)' : '') + ', ' + r.secs.toFixed(1) + '\u00a0s';
    const t = document.createElement('div');
    t.className = 'small muted';
    t.textContent = r.text;
    row.append(b, t);
    if (r.clip) {
      const bs = document.createElement('div');
      bs.className = 'row';
      [['main', 'Main feed'], ['node', 'Node 1921']].filter((f) => r[f[0] + '_ms']).forEach((f) => {
        const key = r.id + ':' + f[0], p = document.createElement('button');
        p.type = 'button';
        p.dataset.fc = key;
        p.className = 'btn' + (fcPlaying === key ? ' on' : '');
        p.textContent = (fcPlaying === key ? '\u25a0 ' : '\u25b6 ') + f[1];
        p.addEventListener('click', () => fcPlay(r.id, f[0]));
        bs.appendChild(p);
      });
      row.appendChild(bs);
    }
    box.appendChild(row);
  });
}
function fcMark(key) {
  fcPlaying = key;
  if (fcLast) fcRows(fcLast.rows);
}
function fcSilence() {
  if (!fcAudio) return;
  const a = fcAudio;
  fcAudio = null;
  a.onended = null;
  a.pause();
  URL.revokeObjectURL(a.src);
}
async function fcPlay(id, feed) {
  const key = id + ':' + feed, was = fcPlaying;
  fcSilence();
  fcMark('');
  if (was === key) return;
  const a = new Audio();
  fcAudio = a;
  fcMark(key);
  let why = '';
  try {
    const r = await fetch('/api/feedcheck/audio?id=' + id + '&feed=' + feed, {headers: {'X-Requested-With': 'XMLHttpRequest'}});
    if (!r.ok) why = r.status === 404 ? 'That clip is no longer kept.' : 'Could not load the clip.';
    else {
      const blob = await r.blob();
      if (fcAudio !== a) return;
      a.src = URL.createObjectURL(blob);
      a.onended = () => { if (fcAudio === a) { fcSilence(); fcMark(''); } };
      if (canSink() && hs.out) await a.setSinkId(hs.out).catch(() => {});
      await a.play();
    }
  } catch (e) { why = 'Could not play the clip.'; }
  if (!why || fcAudio !== a) return;
  fcSilence();
  fcMark('');
  setMsg('fc-msg', {ok: false, error: why});
}
async function fcGo() {
  $('fc-go').disabled = true;
  try {
    const on = !!(fcLast && fcLast.on);
    const d = await post('/api/feedcheck', on ? {op: 'stop'} : {op: 'start', minutes: Number($('fc-min').value)});
    setMsg('fc-msg', d);
    if (d.ok && on) await new Promise((done) => setTimeout(done, 1200));
    fcRender(await api('/api/feedcheck'));
  } finally { $('fc-go').disabled = false; }
}
async function fcCopy() {
  const d = await api('/api/feedcheck');
  if (!d.ok || !d.report) { setMsg('fc-msg', {ok: false, error: d.error || 'There is no result yet.'}); return; }
  const err = await copyOut(d.report);
  setMsg('fc-msg', err ? {ok: false, error: err} : {ok: true, message: 'Result copied.'});
}

async function pollLog() {
  if (!authed || tab !== 'setup' || !foldOpen('log')) return;
  const d = await api('/api/log?since=' + lastLogId);
  if (!d.ok) return;
  const box = $('log');
  d.lines.forEach((l) => {
    const div = document.createElement('div');
    div.className = l.level;
    div.textContent = l.ts + '  ' + l.msg;
    box.appendChild(div);
    lastLogId = l.id;
  });
  while (box.childNodes.length > 400) box.removeChild(box.firstChild);
  if (d.lines.length) box.scrollTop = box.scrollHeight;
}

document.addEventListener('DOMContentLoaded', () => {
  $('login-form').addEventListener('submit', login);
  $('logout').addEventListener('click', logout);
  $('login-open').addEventListener('click', openLogin);
  $('login-cancel').addEventListener('click', cancelLogin);
  TABS.forEach((t) => $('nav-' + t).addEventListener('click', () => showTab(t)));
  lhSwipeSetup();
  $('listen-btn').addEventListener('click', toggleListen);
  $('vol').addEventListener('input', () => { if (gainNode) gainNode.gain.value = listenVolume(); appCall('setVolume', listenVolume()); });
  if ('wakeLock' in navigator) {
    $('awake-row').classList.remove('hidden');
    try { $('keep-awake').checked = localStorage.getItem('nlKeepAwake') === '1'; } catch (e) {}
  }
  $('keep-awake').addEventListener('change', () => {
    try { localStorage.setItem('nlKeepAwake', $('keep-awake').checked ? '1' : '0'); } catch (e) {}
    playSummary();
    wakeLockApply();
  });
  const p = $('ptt');
  p.addEventListener('pointerdown', pttPress);
  p.addEventListener('pointerup', pttRelease);
  p.addEventListener('pointercancel', pttRelease);
  p.addEventListener('lostpointercapture', () => { if (ptt.mode !== 'tap') pttUp(); });
  p.addEventListener('contextmenu', (e) => e.preventDefault());
  p.addEventListener('keydown', (e) => pttKey(e, true));
  p.addEventListener('keyup', (e) => pttKey(e, false));
  $('ptt-save').addEventListener('click', pttSave);
  $('ptt-restore').addEventListener('click', pttRestore);
  $('ptt-guard').addEventListener('change', () => { $('ptt-guard-note').textContent = Number($('ptt-guard').value) > totSec ? 'The node\'s TX time-out is ' + fmtSecs(totSec) + ', so it stops then.' : ''; });
  window.addEventListener('blur', () => { if (!micPending && (!appTalk() || (ptt.mode !== 'tap' && !hsTx))) pttUp(); });
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') { if (!appTalk() || (ptt.mode !== 'tap' && !hsTx)) pttUp(); } else { appSync(); appTalkSync(); openTalk(); pollStatus(); }
    specKick();
    wakeLockApply();
  });
  $('c-fav').addEventListener('change', showSelected);
  $('c-fav').addEventListener('change', () => { favSel = Number($('c-fav').value); });
  $('c-connect').addEventListener('click', favConnect);
  $('c-disc').addEventListener('click', () => linksDisconnect('c-msg'));
  $('nd-enable').addEventListener('click', nodeEnable);
  $('lf-pick').addEventListener('change', lfSet);
  $('nd-disable').addEventListener('click', nodeDisable);
  $('nd-refresh').addEventListener('click', loadNode);
  $('tx-add').addEventListener('click', txEnable);
  $('tx-remove').addEventListener('click', txDisable);
  $('fe-add').addEventListener('click', feAdd);
  $('fe-dash-add').addEventListener('click', feAddDash);
  $('fe-dash').addEventListener('change', feDashUi);
  $('nw-add').addEventListener('click', nwAdd);
  ['c', 't'].forEach((p) => {
    $(p + '-net-add').addEventListener('click', () => netAnswer('add'));
    $(p + '-net-once').addEventListener('click', () => netAnswer('once'));
    $(p + '-net-no').addEventListener('click', () => netAnswer(''));
  });
  $('c-fav').addEventListener('change', netHide);
  tnInit();
  sizeInit('lt');
  sizeInit('sett');
  $('nw-import').addEventListener('click', nwImport);
  $('ff-up').addEventListener('change', ffUpload);
  $('setup-save').addEventListener('click', setupSave);
  $('setup-restart').addEventListener('click', () => astRestart('setup-msg'));
  $('rx-save').addEventListener('click', () => saveTune('rx-msg'));
  ['tune-on', 'tune-tx', 'tune-rx', 'rx-hpf', 'rx-agc', 'rx-gate', 'rx-notch', 'rx-notch-auto'].forEach((id) => $(id).addEventListener('input', tuneUi));
  $('tune-on-rx').addEventListener('input', () => { $('tune-on').checked = $('tune-on-rx').checked; tuneUi(); });
  $('tune-save').addEventListener('click', () => saveTune('tune-msg'));
  loadMicUi();
  chkInit();
  $('mic-lev').addEventListener('input', () => { if ($('mic-lev').checked) $('mic-agc').checked = false; });
  $('mic-agc').addEventListener('input', () => { if ($('mic-agc').checked) $('mic-lev').checked = false; });
  MIC_CHECKS.concat(['gain']).forEach((k) => $('mic-' + k).addEventListener('input', saveMic));
  $('mic-gate').addEventListener('change', saveMic);
  ['play-s16', 'play-smooth', 'play-auto', 'play-spec'].forEach((id) => $(id).addEventListener('change', savePlay));
  window.addEventListener('resize', specKick);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') { hiddenAt = Date.now(); listenPage('page_hidden', null, true); return; }
    const hid = hiddenAt ? Math.round((Date.now() - hiddenAt) / 1000) : 0;
    hiddenAt = 0;
    listenPage('page_shown', {hid: hid, gap: dataGap()});
    listenRevive();
  });
  document.addEventListener('freeze', () => listenPage('page_frozen', null, true));
  document.addEventListener('resume', () => { listenPage('page_resumed', {gap: dataGap()}); listenRevive(); });
  window.addEventListener('pagehide', (e) => listenPage('page_unload', {code: e.persisted ? 1 : 0}, true));
  try { window.name = 'asl_dvs_listen'; } catch (e) {}
  $('dash-link').addEventListener('click', (ev) => { ev.preventDefault(); openNamedTab($('dash-link').href, $('dash-link').dataset.win || 'asl_dvs_dash'); });
  $('ql-btn').addEventListener('click', () => {
    const open = $('cb-ql').classList.toggle('hidden') === false;
    $('ql-btn').setAttribute('aria-expanded', open ? 'true' : 'false');
    $('ql-show').textContent = open ? 'Hide' : 'Show';
  });
  $('sys-reboot').addEventListener('click', doReboot);
  $('sys-shutdown').addEventListener('click', doShutdown);
  setInterval(pollHostLinks, 30000);
  setInterval(svcTick, 10000);
  $('tune-reset').addEventListener('click', tuneReset);
  $('da-btn').addEventListener('click', daGo);
  FOLDS.forEach((k) => $('cd-' + k).querySelector('.fold-btn').addEventListener('click', () => {
    foldSet(k, !foldOpen(k));
    if (k === 'phone' && foldOpen('phone')) phoneRefresh();
    if (k === 'kc' && foldOpen('kc')) kcRefresh();
  }));
  $('phone-refresh').addEventListener('click', phoneRefresh);
  window.ntAppBt = () => { if (foldOpen('phone')) phoneRefresh(); };
  if (navigator.mediaDevices && navigator.mediaDevices.addEventListener) {
    navigator.mediaDevices.addEventListener('devicechange', () => { if (foldOpen('phone')) phoneRefresh(); });
  }
  setupMediaSession();
  $('hs-btn').value = hs.btn;
  ['hs-out', 'hs-mic', 'hs-btn'].forEach((id) => $(id).addEventListener('change', hsSave));
  apOutInit();
  $('ap-out').addEventListener('change', apOutSave);
  $('hs-names').addEventListener('click', hsNames);
  $('player').addEventListener('pause', () => { if (playing && mediaDest && $('player').paused) hsLost(); });
  if (navigator.mediaDevices && navigator.mediaDevices.addEventListener) navigator.mediaDevices.addEventListener('devicechange', hsDevChange);
  hsSummary();
  hsDevices().then((l) => { devCount = l.length; });
  pttUi('off', '');
  pttSlideInit();
  whoami().then(() => { if (authed) loadFavs(); pollStatus(); });
  availUi();
  setInterval(availUi, 2000);
  pollEvery(pollStatus, 1000, 2500);
  setInterval(gapTick, 100);
  pollEvery(pollLog, 3000, 10000);
  setInterval(() => { if (authed && foldOpen('kc') && !NET.gate('kc', 10000)) kcRefresh(); }, 10000);
  setInterval(fcTick, 3000);
  $('fc-go').addEventListener('click', fcGo);
  $('fc-copy').addEventListener('click', fcCopy);
  $('kc-reset').addEventListener('click', kcReset);
  $('kc-show').addEventListener('click', kcToggleList);
});
"""

_ICON_CONNECT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 14a4 4 0 0 0 5.66 0l3-3a4 4 0 0 0-5.66-5.66l-1 1"></path><path d="M14 10a4 4 0 0 0-5.66 0l-3 3a4 4 0 0 0 5.66 5.66l1-1"></path></svg>'
_ICON_LISTEN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 14v-2a8 8 0 0 1 16 0v2"></path><rect x="3" y="14" width="4" height="6" rx="1.5"></rect><rect x="17" y="14" width="4" height="6" rx="1.5"></rect></svg>'
_ICON_SETUP = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h10M18 7h2M4 17h4M12 17h8"></path><circle cx="16" cy="7" r="2"></circle><circle cx="10" cy="17" r="2"></circle></svg>'

_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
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
<meta name="theme-color" content="#161e2e">
<title>Node Talker</title>
<style>button.rec-locked{opacity:.45;cursor:not-allowed}#rec-note{margin:0;padding:6px 12px;font-size:13px;text-align:center;background:#1f2a33;color:#b9d4ea;border-bottom:1px solid #4d7fa6}</style>
<style>__CSS__</style>
<style>
/* v0.9.60: mode colours on Connect cards and Listen badge (same palette as Node Controller) */
.card[data-mode="ASL"]{border-color:rgb(0,255,229)!important}
.card[data-mode="ASL"] select,.card[data-mode="ASL"] input{border-color:rgb(0,255,229)!important;color:rgb(0,255,229)!important}
#c-mode[data-mode="ASL"]{color:rgb(0,255,229)!important}
.lk-badge[data-mode="ASL"]{border-color:rgb(0,255,229)!important;color:rgb(0,255,229)!important}
.card[data-mode="ECHO"]{border-color:rgb(255,208,64)!important}
.card[data-mode="ECHO"] select,.card[data-mode="ECHO"] input{border-color:rgb(255,208,64)!important;color:rgb(255,208,64)!important}
#c-mode[data-mode="ECHO"]{color:rgb(255,208,64)!important}
.lk-badge[data-mode="ECHO"]{border-color:rgb(255,208,64)!important;color:rgb(255,208,64)!important}
.card[data-mode="DMR"]{border-color:rgb(34,212,255)!important}
.card[data-mode="DMR"] select,.card[data-mode="DMR"] input{border-color:rgb(34,212,255)!important;color:rgb(34,212,255)!important}
#c-mode[data-mode="DMR"]{color:rgb(34,212,255)!important}
.lk-badge[data-mode="DMR"]{border-color:rgb(34,212,255)!important;color:rgb(34,212,255)!important}
.card[data-mode="STFU"]{border-color:rgb(0,255,176)!important}
.card[data-mode="STFU"] select,.card[data-mode="STFU"] input{border-color:rgb(0,255,176)!important;color:rgb(0,255,176)!important}
#c-mode[data-mode="STFU"]{color:rgb(0,255,176)!important}
.lk-badge[data-mode="STFU"]{border-color:rgb(0,255,176)!important;color:rgb(0,255,176)!important}
.card[data-mode="YSF"]{border-color:rgb(212,102,255)!important}
.card[data-mode="YSF"] select,.card[data-mode="YSF"] input{border-color:rgb(212,102,255)!important;color:rgb(212,102,255)!important}
#c-mode[data-mode="YSF"]{color:rgb(212,102,255)!important}
.lk-badge[data-mode="YSF"]{border-color:rgb(212,102,255)!important;color:rgb(212,102,255)!important}
.card[data-mode="FCS"]{border-color:rgb(0,196,160)!important}
.card[data-mode="FCS"] select,.card[data-mode="FCS"] input{border-color:rgb(0,196,160)!important;color:rgb(0,196,160)!important}
#c-mode[data-mode="FCS"]{color:rgb(0,196,160)!important}
.lk-badge[data-mode="FCS"]{border-color:rgb(0,196,160)!important;color:rgb(0,196,160)!important}
.card[data-mode="P25"]{border-color:rgb(255,170,34)!important}
.card[data-mode="P25"] select,.card[data-mode="P25"] input{border-color:rgb(255,170,34)!important;color:rgb(255,170,34)!important}
#c-mode[data-mode="P25"]{color:rgb(255,170,34)!important}
.lk-badge[data-mode="P25"]{border-color:rgb(255,170,34)!important;color:rgb(255,170,34)!important}
.card[data-mode="NXDN"]{border-color:rgb(212,255,0)!important}
.card[data-mode="NXDN"] select,.card[data-mode="NXDN"] input{border-color:rgb(212,255,0)!important;color:rgb(212,255,0)!important}
#c-mode[data-mode="NXDN"]{color:rgb(212,255,0)!important}
.lk-badge[data-mode="NXDN"]{border-color:rgb(212,255,0)!important;color:rgb(212,255,0)!important}
.card[data-mode="DSTAR"]{border-color:rgb(255,68,204)!important}
.card[data-mode="DSTAR"] select,.card[data-mode="DSTAR"] input{border-color:rgb(255,68,204)!important;color:rgb(255,68,204)!important}
#c-mode[data-mode="DSTAR"]{color:rgb(255,68,204)!important}
.lk-badge[data-mode="DSTAR"]{border-color:rgb(255,68,204)!important;color:rgb(255,68,204)!important}
.card[data-mode="XLX"]{border-color:rgb(0,255,229)!important}
.card[data-mode="XLX"] select,.card[data-mode="XLX"] input{border-color:rgb(0,255,229)!important;color:rgb(0,255,229)!important}
#c-mode[data-mode="XLX"]{color:rgb(0,255,229)!important}
.lk-badge[data-mode="XLX"]{border-color:rgb(0,255,229)!important;color:rgb(0,255,229)!important}
.card[data-mode="M17"]{border-color:rgb(212,102,255)!important}
.card[data-mode="M17"] select,.card[data-mode="M17"] input{border-color:rgb(212,102,255)!important;color:rgb(212,102,255)!important}
#c-mode[data-mode="M17"]{color:rgb(212,102,255)!important}
.lk-badge[data-mode="M17"]{border-color:rgb(212,102,255)!important;color:rgb(212,102,255)!important}
.lk-badge[data-mode="SVX"]{border-color:rgb(212,255,0)!important;color:rgb(212,255,0)!important}
.lk-badge[data-mode="ZELLO"]{border-color:rgb(255,170,34)!important;color:rgb(255,170,34)!important}
/* v0.9.64.1: Connect card Connect/Disconnect buttons match the Tune card pair and fill the row */
#tab-connect .sel-card .btn-pair{gap:var(--tn-gap)}
#tab-connect .sel-card .btn-pair>.btn{flex:1 1 0;width:auto;min-width:0;min-height:var(--tn-h);padding:0 14px}
#tab-connect #c-connect{min-height:44px;font-size:15px}
/* v0.9.62: Connect/Tune card text follows the mode colour (mode tag border, big number); headings unchanged */
.card[data-mode="ASL"] .big-num{color:rgb(0,255,229)!important}
#c-mode[data-mode="ASL"]{border-color:rgb(0,255,229)!important}
.card[data-mode="ECHO"] .big-num{color:rgb(255,208,64)!important}
#c-mode[data-mode="ECHO"]{border-color:rgb(255,208,64)!important}
.card[data-mode="DMR"] .big-num{color:rgb(34,212,255)!important}
#c-mode[data-mode="DMR"]{border-color:rgb(34,212,255)!important}
.card[data-mode="STFU"] .big-num{color:rgb(0,255,176)!important}
#c-mode[data-mode="STFU"]{border-color:rgb(0,255,176)!important}
.card[data-mode="YSF"] .big-num{color:rgb(212,102,255)!important}
#c-mode[data-mode="YSF"]{border-color:rgb(212,102,255)!important}
.card[data-mode="FCS"] .big-num{color:rgb(0,196,160)!important}
#c-mode[data-mode="FCS"]{border-color:rgb(0,196,160)!important}
.card[data-mode="P25"] .big-num{color:rgb(255,170,34)!important}
#c-mode[data-mode="P25"]{border-color:rgb(255,170,34)!important}
.card[data-mode="NXDN"] .big-num{color:rgb(212,255,0)!important}
#c-mode[data-mode="NXDN"]{border-color:rgb(212,255,0)!important}
.card[data-mode="DSTAR"] .big-num{color:rgb(255,68,204)!important}
#c-mode[data-mode="DSTAR"]{border-color:rgb(255,68,204)!important}
.card[data-mode="XLX"] .big-num{color:rgb(0,255,229)!important}
#c-mode[data-mode="XLX"]{border-color:rgb(0,255,229)!important}
.card[data-mode="M17"] .big-num{color:rgb(212,102,255)!important}
#c-mode[data-mode="M17"]{border-color:rgb(212,102,255)!important}
</style>
</head>
<body>
<header><div class="hdr-left"><h1>Node Talker</h1></div><span class="ver">v__VERSION__</span><span class="sp"></span>
<div class="hdr-pills"><a id="dash-link" class="pill hidden" href="#" aria-label="Open Node Controller">Node Controller</a>
<button id="login-open" class="pill hidden" type="button">Log In</button>
<button id="logout" class="pill hidden" type="button">Log Out</button></div></header>
<div id="rec-note" class="hidden" role="status"></div>
<div id="login-screen" class="lg-screen">
<div id="login-card" class="lg-card">
<h2 class="lg-title">Node Talker</h2>
<form id="login-form" class="lg-form">
<input class="lg-in" type="password" id="pw" placeholder="Password" autocomplete="current-password" aria-label="Password" required>
<button class="lg-btn" id="login-btn" type="submit">Log in</button>
</form>
<div id="login-msg" class="lg-msg"></div>
<div id="login-tls" class="lg-note">__TLS_NOTE__</div>
<button id="login-cancel" class="lg-link hidden" type="button">Cancel</button>
</div>
<div class="lg-license">Node Talker · <a href="https://creativecommons.org/licenses/by-nc/4.0/" target="_blank" rel="noopener">CC BY-NC 4.0</a></div>
</div>
<main>

<section id="tab-connect" class="hidden">
<div class="card">
<div style="display:flex;align-items:center;gap:8px;justify-content:space-between"><h2>Connect</h2><button id="lh-open" class="btn hidden" type="button" title="Or swipe right on Connect" style="min-height:36px;padding:4px 12px;font-size:13px">Last Heard</button></div>
<div id="c-empty" class="muted">No favorites yet. Add up to 15 on the Setup tab.</div>
<div id="c-pick">
<select id="c-fav" aria-label="Favorite" style="width:100%;min-height:40px;margin-top:4px;font-size:14px"></select>
<div class="sel-card">
<div class="row" style="margin:0"><span class="tag" id="c-mode"></span><span class="big-num" id="c-num"></span></div>
<div class="muted" id="c-label"></div>
<div class="btn-pair"><button id="c-connect" class="btn primary big" type="button">Connect</button><button id="c-disc" class="btn danger big" type="button">Disconnect</button></div>
</div>
</div>
<div id="c-msg" class="msg"></div>
<div id="c-net" class="hidden">
<div class="row"><button id="c-net-add" class="btn primary" type="button">Add it to Node Controller and tune</button>
<button id="c-net-once" class="btn" type="button">Tune this once</button>
<button id="c-net-no" class="btn" type="button">Cancel</button></div>
</div>
</div>
<div class="card" id="cd-tune">
<h2>Tune</h2>
<div class="tn-bar">
<select id="t-mode" aria-label="Mode"></select>
<select id="t-net" aria-label="DMR network"></select>
<select id="t-mod" aria-label="Module"></select>
<input id="t-find" type="search" maxlength="40" aria-label="Search or type" autocomplete="off" autocapitalize="off" spellcheck="false">
<select id="t-pick" aria-label="Pick from the list"></select>
<button id="t-lh" class="btn-last lh-off" type="button" aria-label="Open Last Heard">LH</button>
<button id="t-save" class="btn" type="button" aria-label="Save to favorites">Save</button>
<div class="btn-pair tn-pair"><button id="t-go" class="btn big primary" type="button">Connect</button><button id="t-disc" class="btn big danger" type="button">Disconnect</button></div>
</div>
<div id="t-list" class="tn-msg"></div>
<div id="t-msg" class="msg"></div>
<div id="t-ask" class="hidden">
<div class="row"><button id="t-net-add" class="btn primary" type="button">Add it to Node Controller and tune</button>
<button id="t-net-once" class="btn" type="button">Tune this once</button>
<button id="t-net-no" class="btn" type="button">Cancel</button></div>
</div>
<div class="tn-foot"><span id="t-now" class="muted small"></span></div>
</div>
<div id="da-wrap">
<button id="da-btn" class="btn danger" type="button"><span class="da-t">Disconnect All</span></button>
<div id="da-msg" class="msg"></div>
</div>
</section>

<section id="tab-listen" class="hidden">
<div class="lpanel">
<div class="row listen-row"><button id="listen-btn" class="btn connect big" type="button"><span class="lb">Connect<br>feed</span></button>
<svg class="vol-i" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9h4l5-4v14l-5-4H4z"></path><path d="M16 9a4 4 0 0 1 0 6"></path></svg>
<input type="range" id="vol" min="0" max="200" value="100" aria-label="Volume"></div>
<div class="lstat"><span class="mono" id="st-node" title="Node">-</span>
<span id="st-feed-w"><span id="st-feed" class="dot"></span><span id="st-feed-t">feed</span></span>
<span title="Lit while the node is passing audio"><span id="st-active" class="dot"></span>RX</span>
<span id="s-tx-w" title="Lit while someone transmits from Node Talker"><span id="s-tx" class="dot"></span>TX</span>
<span id="st-listeners" title="Listeners">-</span></div>
<div class="spec" id="spec-wrap">
<div class="spec-box" id="spec-box"><canvas id="spec" aria-label="Audio spectrum"></canvas>
<span id="gap-cd" class="gap-cd hidden" aria-hidden="true"></span>
<span class="spec-lo" aria-hidden="true"></span><span class="spec-t" style="left:7.5%">300</span><span class="spec-t" style="left:25%">1k</span>
<span class="spec-t" style="left:50%">2k</span><span class="spec-t" style="left:75%">3k</span></div>
<div class="spec-meter" id="spec-meter"><div class="meter"><i id="meter-bar"></i></div><span id="st-level" class="muted small mono">-inf</span></div>
</div>
<audio id="player" playsinline class="hidden"></audio>
<div id="listen-msg" class="msg"></div>
<div id="ptt-card">
<div class="ptt-row">
<div class="ptt-wrap">
<button id="ptt" type="button" disabled aria-label="Push to talk: hold to transmit"><span id="ptt-label">Hold to talk</span><span id="ptt-time"></span></button>
<div id="ptt-slide" class="ptt-slide" role="slider" tabindex="0" aria-label="PPT lock: hold, then slide right to lock or left to unlock" aria-valuemin="0" aria-valuemax="1" aria-valuenow="0" aria-valuetext="Unlocked"><span id="ptt-slide-ico" aria-hidden="true">&#128275;</span></div>
</div>
</div>
<div class="ptt-line"><span id="ptt-msg" class="msg"></span><span id="ptt-info" class="muted">-</span></div>
</div>
</div>
</section>

<section id="tab-setup" class="hidden">
<div class="card" id="cd-sys">
<h2>System</h2>
<div class="row"><button id="sys-reboot" class="btn danger" type="button">Reboot</button>
<button id="sys-shutdown" class="btn" type="button">Shutdown</button></div>
<div id="sys-msg" class="msg"></div>
</div>
<div class="card" id="cd-ql">
<h2><button id="ql-btn" class="fold-btn" type="button" aria-expanded="false" aria-controls="cb-ql"><span class="fold-t">Quick buttons</span><span class="fold-sum"></span><span id="ql-show" class="ql-show">Show</span></button></h2>
<div id="cb-ql" class="hidden">
<div id="ql-row" class="ql-row hidden">
<a class="ql hidden" data-ql="nodemon" data-ql-port="7777" href="#" target="_blank" rel="noopener">Node Mon</a>
<a class="ql hidden" data-ql="dvswitch" data-ql-path="/dvswitch" href="#" target="_blank" rel="noopener">DVSwitch</a>
<a class="ql hidden" data-ql="cockpit" data-ql-port="9090" href="#" target="_blank" rel="noopener">Cockpit</a>
<a class="ql hidden" data-ql="m17" data-ql-path="/m17" href="#" target="_blank" rel="noopener">M17</a>
<a class="ql hidden" data-ql="controller" href="#" target="_blank" rel="noopener">Node Ctrl</a>
<a class="ql hidden" data-ql="sysmon" href="#" target="_blank" rel="noopener">SysMon</a>
<a class="ql hidden" data-ql="instmon" href="#" target="_blank" rel="noopener">InstMon</a>
<a class="ql hidden" data-ql="wifimon" href="#" target="_blank" rel="noopener">WiFiMon</a>
<a class="ql hidden" data-ql="h44" href="#" target="_blank" rel="noopener">44helper</a>
<a class="ql hidden" data-ql="lastheard" href="#" target="_blank" rel="noopener">Last Heard</a>
<a class="ql hidden" data-ql="recorder" href="#" target="_blank" rel="noopener">Recorder</a>
<a class="ql hidden" data-ql="termon" href="#" target="_blank" rel="noopener">Terminal</a>
<a class="ql hidden" data-ql="piper" href="#" target="_blank" rel="noopener">Pi-Piper</a>
<a class="ql hidden" data-ql="pibrary" href="#" target="_blank" rel="noopener">Pibrary</a>
</div>
<div id="ql-none" class="muted small">No other tool page answers on this node.</div>
</div>
</div>
<div class="card" id="cd-links">
<h2>Links</h2>
<table class="links"><thead><tr><th>Node</th><th>Name</th><th>Dir</th><th>Time</th><th>State</th></tr></thead><tbody id="s-links"></tbody></table>
<div id="s-nolinks" class="muted small" style="margin-top:8px">No links.</div>
<div id="s-links-err" class="msg warn hidden">Could not ask Asterisk for the links (rpt lstats).</div>
</div>
<div class="card fold" id="cd-svc">
<h2><button class="fold-btn" type="button" aria-expanded="true" aria-controls="cb-svc"><span class="fold-t">Services</span><span class="fold-sum" id="sum-svc"></span><span class="fold-i" aria-hidden="true">&#9662;</span></button></h2>
<div class="fold-body" id="cb-svc">
<div class="sv-reg sv-b-warn" id="sv-reg"><span class="sv-dot sv-warn" id="sv-reg-dot"></span><div class="sv-name"><b>AllStarLink registration</b><span class="sv-det" id="sv-reg-txt">Checking...</span></div></div>
<div id="sv-list"></div>
<div class="sv-legend"><span><i class="sv-dot sv-on"></i>Running</span><span><i class="sv-dot sv-warn"></i>Starting, restarting or needs a look</span><span><i class="sv-dot sv-fail"></i>Stopped or failed</span><span><i class="sv-dot"></i>Not installed</span></div>
<div id="sv-msg" class="msg"></div>
<div class="sv-src muted small">Source: <b id="sv-src">Node Talker</b><span id="sv-age"></span>. Refreshed every 10 s while this tab is open.</div>
</div>
</div>
<div class="card fold" id="cd-setup">
<h2><button class="fold-btn" type="button" aria-expanded="false" aria-controls="cb-setup"><span class="fold-t">Setup</span><span class="fold-sum" id="sum-setup"></span><span class="fold-i" aria-hidden="true">▸</span></button></h2>
<div class="fold-body hidden" id="cb-setup">
<h3 style="margin:6px 0 4px">1. Node Talker settings</h3>
<div id="cb-cfg">
<div class="row"><label>Web port <input type="number" id="cfg-port" min="1024" max="65535"></label>
<label>UDP port <input type="number" id="cfg-udp_port" min="1024" max="65535"></label></div>
<div class="row"><label><input type="checkbox" id="cfg-https"> HTTPS (needed for the microphone)</label></div>
<div class="row"><label><input type="checkbox" id="cfg-public_listen"> Listen without logging in</label></div>
<div class="row"><label><input type="checkbox" id="cfg-balancer_off"> Turn off the balancer</label></div>
<p class="muted small">The balancer runs by itself while Listen is on in a logged-in Node Talker page and the screen is on, and keeps the RX and TX levels right. Tick this to stop it on every phone.</p>
<p class="muted small">HTTPS uses a certificate made on this Pi, so the browser shows a warning: accept it to continue. Changing a port or HTTPS restarts Node Talker.</p>
<h3 style="margin:14px 0 4px">Internet access</h3>
<div class="row"><label><input type="checkbox" id="cfg-allow_wan"> Allow logins from the internet (through a tunnel)</label></div>
<div class="row"><label>Fixed address <input type="text" id="cfg-public_hostname" placeholder="node.example.com (optional)" maxlength="253" autocapitalize="off" autocomplete="off" spellcheck="false"></label></div>
<p class="muted small">Needs a Cloudflare Tunnel on this node that points at http://localhost:8993 (44helper's Cloudflare tab sets one up). Everyone who reaches the address must log in with this Pi's root password; a few wrong tries make it wait, and the internet as a whole is limited to 20 failures in 10 minutes. Leave the fixed address empty to use a quick tunnel's own address, which changes when it restarts.</p>
<div id="net-status" class="small"></div>
<div id="cfg-msg" class="msg"></div>
<h3 style="margin:14px 0 4px">Tune card on this phone</h3>
<div class="row"><label>Text <input type="range" id="tn-font" min="10" max="18" step="0.5"> <span id="tn-font-v" class="mono small"></span></label></div>
<div class="row"><label>Height <input type="range" id="tn-h" min="32" max="56" step="1"> <span id="tn-h-v" class="mono small"></span></label></div>
<div class="row"><button id="tn-reset" class="btn" type="button">Default spacing</button></div>
<h3>Listen tab on this phone</h3>
<div class="row"><label>Text <input type="range" id="lt-font" min="10" max="20" step="0.5"> <span id="lt-font-v" class="mono small"></span></label></div>
<div class="row"><label>Height (push to talk) <input type="range" id="lt-h" min="48" max="96" step="2"> <span id="lt-h-v" class="mono small"></span></label></div>
<div class="row"><button id="lt-reset" class="btn" type="button">Default size</button></div>
<h3>Setup tab on this phone</h3>
<div class="row"><label>Text <input type="range" id="sett-font" min="10" max="20" step="0.5"> <span id="sett-font-v" class="mono small"></span></label></div>
<div class="row"><label>Height (buttons) <input type="range" id="sett-h" min="36" max="64" step="1"> <span id="sett-h-v" class="mono small"></span></label></div>
<div class="row"><button id="sett-reset" class="btn" type="button">Default size</button></div>
</div>
<div class="row"><button id="setup-save" class="btn primary" type="button">Save</button>
<button id="setup-restart" class="btn danger" type="button">Restart Asterisk</button></div>
<div id="setup-msg" class="msg"></div>
</div>
</div>
<div class="card fold" id="cd-fav">
<h2><button class="fold-btn" type="button" aria-expanded="false" aria-controls="cb-fav"><span class="fold-t">Favorites</span><span class="fold-sum" id="sum-fav"></span><span class="fold-i" aria-hidden="true">▸</span></button></h2>
<div class="fold-body hidden" id="cb-fav">
<p class="muted small">The Connect tab offers only these. EchoLink numbers are the station's own number.
DMR: the talkgroup and its network (Digital card). STFU, YSF, P25 and NXDN: the talkgroup or reflector, as DVSwitch
tunes it. D-STAR: the reflector and module, for example <code>REF001 C</code>. M17: the reflector and module, for example
<code>M17-USA A</code> (or <code>@ALL</code> for every module). Connect sets the mode, tunes and links the bridge node;
while Node Controller runs, it does that instead.</p>
<div id="fe-rows"></div>
<div class="row"><span id="fe-count" class="muted small"></span><button id="fe-add" class="btn" type="button">Add row</button>
<select id="fe-dash" aria-label="Dashboard favorites"></select><button id="fe-dash-add" class="btn" type="button">Add</button></div>
<div id="fe-msg" class="msg"></div>
<h3 style="margin:14px 0 4px">Favorites file</h3>
<p class="muted small"><code id="dg-file">nodetalker_favorites.conf</code> holds the favorites, the DMR networks and these
settings in Node Controller's format. It holds the DMR passwords too.</p>
<div class="row"><a id="ff-down" class="btn" href="/api/favorites-file" download="nodetalker_favorites.conf" style="display:inline-flex;align-items:center;text-decoration:none">Download</a>
<label class="btn" style="display:inline-flex;align-items:center">Upload<input type="file" id="ff-up" accept=".conf,text/plain" class="hidden"></label></div>
<div id="ff-msg" class="msg"></div>
<div class="row"><button id="fav-save" class="btn primary" type="button">Save favorites</button></div>
</div>
</div>
<div class="card fold" id="cd-dig">
<h2><button class="fold-btn" type="button" aria-expanded="false" aria-controls="cb-dig"><span class="fold-t">Digital</span><span class="fold-sum" id="sum-dig"></span><span class="fold-i" aria-hidden="true">▸</span></button></h2>
<div class="fold-body hidden" id="cb-dig">
<p class="muted small">Without Node Controller, Node Talker tunes DVSwitch and M17 itself: it sets the mode, tunes and
links the bridge node to the main node. While Node Controller runs, ASL, EchoLink, DVSwitch and M17 all go through it.
A DMR network Node Controller doesn't have can be added to it, or used for one tune, from the Connect tab.</p>
<table>
<tr><th>Control</th><td id="dg-control">-</td></tr>
<tr><th>Found</th><td id="dg-found">-</td></tr>
<tr><th>Services</th><td id="dg-svc">-</td></tr>
<tr><th>Tuned here</th><td id="dg-tuned">-</td></tr>
</table>
<div class="row"><label>Digital bridge <input type="text" inputmode="numeric" id="dg-dbridge" maxlength="7" style="width:96px"></label>
<label>M17 bridge <input type="text" inputmode="numeric" id="dg-mbridge" maxlength="7" style="width:96px"></label>
<label>Callsign <input type="text" id="dg-call" maxlength="10" style="width:110px;text-transform:uppercase"></label></div>
<p class="muted small" id="dg-auto"></p>
<div id="dg-msg" class="msg"></div>
<h3 style="margin:14px 0 4px">DMR networks</h3>
<p class="muted small">Each DMR favorite joins its network with <code>password@address:port</code> before it tunes the
talkgroup, as Node Controller does. Leave a password empty to keep the saved one.</p>
<div id="nw-rows"></div>
<div class="row"><button id="nw-add" class="btn" type="button">Add network</button>
<button id="nw-import" class="btn" type="button">Copy from Node Controller</button></div>
<div id="nw-msg" class="msg"></div>
<div class="row"><button id="dig-save" class="btn primary" type="button">Save digital and DMR networks</button></div>
</div>
</div>
<div class="card fold" id="cd-rx">
<h2><button class="fold-btn" type="button" aria-expanded="false" aria-controls="cb-rx"><span class="fold-t">RX</span><span class="fold-sum" id="sum-rx"></span><span class="fold-i" aria-hidden="true">▸</span></button></h2>
<div class="fold-body hidden" id="cb-rx">
<h3 style="margin:6px 0 4px">Node receive</h3>
<p class="muted small">Asterisk sends a node's audio here through one <code>outstreamcmd</code> line in <code id="nd-path">rpt.conf</code>.</p>
<table><thead><tr><th>Node</th><th>outstreamcmd</th></tr></thead><tbody id="nd-rows"></tbody></table>
<div class="row"><label>Node <select id="nd-select"></select></label>
<button id="nd-enable" class="btn primary" type="button">Send its audio here</button>
<button id="nd-disable" class="btn" type="button">Remove</button>
<button id="nd-refresh" class="btn" type="button">Refresh</button></div>
<div id="nd-msg" class="msg"></div>
<div class="row"><label>Listen from <select id="lf-pick"><option value="main">Main feed (as now)</option><option value="node">Node 1921</option></select></label></div>
<p class="muted small">Node 1921 is the way Pi-Piper and Node Recorder get their audio. You may not hear your own transmissions or some IDs through it; <b>Compare feeds</b>, below, shows what it carries. If node 1921 drops off or goes silent, Listen goes back to the main feed by itself.</p>
<div id="lf-msg" class="msg"></div>
<div id="lf-state" class="msg" role="status"></div>
<table>
<tr><th>Line added</th><td><code id="nd-line">-</code></td></tr>
<tr><th>Feeder</th><td id="nd-feeder">-</td></tr>
<tr><th>UDP input</th><td id="nd-udp">-</td></tr>
</table>
<h3 style="margin:14px 0 4px">Playback</h3>
<div id="cb-play">
<p class="muted small">Saved in this browser only; each phone keeps its own.</p>
<p class="muted small why hidden" id="why-play"></p>
<div class="row"><label><input type="checkbox" id="play-spec"> Show the spectrum on the Listen tab</label></div>
<div class="row"><label><input type="checkbox" id="play-auto"> Start listening when the page opens (the browser may want one tap first)</label></div>
<div class="row hidden" id="awake-row"><label><input type="checkbox" id="keep-awake"> Keep the screen on while listening or talking</label></div>
<div class="row"><label><input type="checkbox" id="play-s16"> 16-bit audio (cleaner on quiet audio; 128 kbit/s instead of 64)</label></div>
<div class="row"><label><input type="checkbox" id="play-smooth"> Smooth playback (filtered upsampling, no sizzle)</label></div>
</div>
<h3 style="margin:14px 0 4px">Listen</h3>
<div class="row"><label>Max listeners <input type="number" id="cfg-max_listeners" min="1" max="10"></label>
<label>Drop kerchunks from Listen <select id="cfg-kerchunk_delay_ms"><option value="0">Off</option><option value="600">0.6 s</option><option value="700">0.7 s</option><option value="800">0.8 s</option><option value="900">0.9 s</option><option value="1000">1.0 s</option></select></label>
<label>Only after the channel has been quiet for <select id="cfg-kerchunk_quiet_sec"><option value="0">Always</option><option value="10">10 s</option><option value="30">30 s</option><option value="60">1 min</option><option value="300">5 min</option></select></label></div>
<p class="muted small">Listen waits this long before it plays audio, so every delay adds the same lag to Listen. A kerchunk is dropped only if it has ended before its audio would play. A kerchunk needs its length plus 0.6 s to be known to be over, so 1.0 s drops those up to 0.4 s and a shorter wait drops only shorter ones. Off plays everything. With a quiet time set, only the first transmission after that much silence waits and is checked; a reply that follows quickly plays at once, with no added lag.</p>
<div class="row"><label><input type="checkbox" id="cfg-jitter_adapt"> Adapt the Listen buffer to the connection</label></div>
<p class="muted small">The Listen buffer (set under Tuning) is the most it will grow to. It starts there, then settles lower when the connection is steady and rises again when it is not, only between transmissions so nothing is cut. Off keeps it fixed.</p>
<div class="row"><label><input type="checkbox" id="cfg-rx_plc"> Fill short gaps in Listen audio</label></div>
<p class="muted small">When a few milliseconds of audio arrive late, Listen continues the last sound for up to 60 ms, fading out, instead of going silent.</p>
<h3 style="margin:14px 0 4px">Headset / audio output</h3>
<div id="cb-hs-out">
<p class="muted small">For a wired, USB-C or Bluetooth headset. Saved in this browser only; each phone keeps its own.</p>
<p class="muted small why hidden" id="why-hs"></p>
<div id="ap-out-row" class="hidden"><label for="ap-out">Sound through (app audio)</label>
<select id="ap-out" style="width:100%;min-height:44px;margin-top:6px">
<option value="speaker">Speaker / media volume: louder; keep the phone's media volume up</option>
<option value="earpiece">Earpiece / call volume: quieter; the phone's call volume sets it</option>
</select></div>
<div id="hs-out-row"><label for="hs-out">Audio output</label>
<select id="hs-out" style="width:100%;min-height:44px;margin-top:6px"></select></div>
<p class="muted small hidden" id="hs-out-note">This browser plays through whatever Android is using: plug in the headset, or pick the Bluetooth device in Android's sound settings, and Node Talker follows it.</p>
<div class="row"><button id="hs-names" class="btn hidden" type="button">Show device names</button></div>
<div class="muted small" id="hs-now"></div>
<div id="hs-msg" class="msg"></div>
</div>
<h3 style="margin:14px 0 4px">Audio levels</h3>
<p class="muted small why hidden" id="why-lvl"></p>
<div class="row"><label><input type="checkbox" id="tune-on-rx"> Adjust audio levels here</label></div>
<div id="tune-body-rx">
<div class="row"><label for="tune-rx" style="min-width:130px">Node to phone (RX)</label>
<input type="range" id="tune-rx" min="-12" max="12" step="1" style="flex:1"><span id="tune-rx-v" class="mono small">0 dB</span></div>
<div class="row"><label for="tune-jit" style="min-width:130px">Listen buffer</label>
<select id="tune-jit"><option value="150">0.15 s (Wi-Fi, fastest)</option><option value="250">0.25 s (default)</option>
<option value="500">0.5 s</option><option value="1000">1 s (weak signal)</option></select></div>
<table><tr><th>RX level</th><td id="tune-rxpk" class="mono">-</td></tr></table>
</div>
<h3 style="margin:14px 0 4px">RX cleanup: what listeners hear (always applies; not affected by Adjust audio levels)</h3>
<p class="muted small">Done once on the Pi for every listener; the node and other links are not changed.</p>
<div class="row"><label><input type="checkbox" id="rx-hpf"> Cut below 300 Hz (removes CTCSS tones and hum; tone-squelch listeners may lose audio)</label></div>
<div class="row"><label><input type="checkbox" id="rx-agc"> Automatic level (brings quiet stations up, loud ones down a little)</label></div>
<div class="row"><label for="rx-gate" style="min-width:130px">Squelch-tail gate</label>
<select id="rx-gate"><option value="0">Off</option><option value="1">Light</option><option value="2">Strong (can clip hissy speech)</option></select></div>
<div class="row"><label for="rx-notch" style="min-width:130px">CTCSS notch (Hz)</label>
<input type="number" id="rx-notch" min="0" max="300" step="0.1" style="width:90px"> <span class="small muted">0 = off. Enter the tone your radio sends, for example 100.0. Only that tone is removed; voice is kept.</span></div>
<div class="row"><label><input type="checkbox" id="rx-notch-auto"> Find the CTCSS tone automatically (listens to the received audio and notches the steady tone it finds; needs about 4 s of a signal with the tone, and is ignored while a tone is typed above)</label> <span class="small muted" id="rx-notch-auto-v"></span></div>
<table><tr><th>Processing load</th><td id="rx-load" class="mono">-</td></tr></table>
<h3 style="margin:14px 0 4px">Receive health: the network, this Pi or the phone?</h3>
<p class="muted small">Looks at the last few minutes of received audio and says where any loss starts: outside the LAN, on the Pi, or between the Pi and the listener. It only measures; it changes no setting.</p>
<div id="rxh-verdict" class="msg">-</div>
<table class="chk-t"><tbody id="rxh-rows"></tbody></table>
<p class="muted small">The per-minute field data is in the Data card download.</p>
<p id="tune-sysmon" class="small hidden">SysMon is installed: for the node's own levels (radio, DVSwitch and USRP gains)
use <a id="tune-sysmon-link" href="#" target="_blank" rel="noopener">SysMon</a>.</p>
<div class="row"><button id="rx-save" class="btn primary" type="button">Save</button></div>
<div id="rx-msg" class="msg"></div>
</div>
</div>

<div class="card fold" id="cd-tx">
<h2><button class="fold-btn" type="button" aria-expanded="false" aria-controls="cb-tx"><span class="fold-t">TX: node <span id="tx-node">1921</span></span><span class="fold-sum" id="sum-tx"></span><span class="fold-i" aria-hidden="true">▸</span></button></h2>
<div class="fold-body hidden" id="cb-tx">
<h3 style="margin:6px 0 4px">Transmit node</h3>
<p class="muted small">Push-to-talk sends your voice to private node 1921, which stays linked to the main node.
Node Talker adds its stanza and <code>[nodes]</code> line to rpt.conf (with a backup) and relinks it if it drops.</p>
<table>
<tr><th>State</th><td id="tx-state">-</td></tr>
<tr><th>Main node</th><td id="tx-main">-</td></tr>
<tr><th>rxchannel</th><td><code id="tx-rxch">-</code></td></tr>
</table>
<div class="row"><button id="tx-add" class="btn primary" type="button">Add node 1921</button>
<button id="tx-remove" class="btn" type="button">Remove</button>
</div>
<div id="tx-msg" class="msg"></div>
<h3 style="margin:14px 0 4px">Transmit limits</h3>
<div class="row"><label>TX time-out (s) <input type="number" id="cfg-tot_sec" min="30" max="600"></label></div>
<div class="row"><label><input type="checkbox" id="cfg-busy_lockout"> Don't transmit while the node is busy</label></div>
<h3 style="margin:14px 0 4px">Phone patch</h3>
<div class="row"><label><input type="checkbox" id="cfg-phone_tones"> Send keypad tones when I talk on a phone call</label></div>
<p class="muted small">During a Node Controller phone call (SIP or IAX2 network), each time you talk Node Talker
sends the open tones to the far end first, waits, then sends your voice; when you stop it sends the close tones.
Works with tap to talk, hold to talk and a headset button.</p>
<div class="row"><label>Open <input id="cfg-phone_open" style="width:70px" maxlength="8" autocapitalize="off" spellcheck="false"></label>
<label>Close <input id="cfg-phone_close" style="width:70px" maxlength="8" autocapitalize="off" spellcheck="false"></label>
<label>Wait after open (ms) <input type="number" id="cfg-phone_lead_ms" min="0" max="3000" step="100" style="width:80px"></label></div>
<p class="muted small">Phone now: <span id="phone-state">-</span></p>
<h3 style="margin:14px 0 4px">Audio levels</h3>
<div class="row"><label><input type="checkbox" id="tune-on"> Adjust audio levels here</label></div>
<p class="muted small">Off: the gains and buffers below aren't used. These change only this page's path,
not the node, the radio or DVSwitch.</p>
<div id="tune-body">
<div class="row"><label for="tune-tx" style="min-width:130px">Mic to node (TX)</label>
<input type="range" id="tune-tx" min="-12" max="12" step="1" style="flex:1"><span id="tune-tx-v" class="mono small">0 dB</span></div>
<div class="row"><label for="tune-txbuf" style="min-width:130px">TX buffer</label>
<select id="tune-txbuf"><option value="60">60 ms</option><option value="120">120 ms (default)</option>
<option value="200">200 ms</option><option value="300">300 ms (busy Wi-Fi)</option></select></div>
<table>
<tr><th>TX peak</th><td id="tune-txpk" class="mono">-</td></tr>
<tr><th>TX gaps</th><td id="tune-gaps" class="mono">-</td></tr>
</table>
<p class="muted small">Aim for TX peaks around -6 to -3 dBFS on normal speech, without reaching 0.</p>
</div>
<div class="row"><button id="tune-save" class="btn primary" type="button">Save</button>
<button id="tune-reset" class="btn" type="button">Reset gains and buffers to defaults</button></div>
<div id="tune-msg" class="msg"></div>
<h3 style="margin:14px 0 4px">Push-to-talk on this phone</h3>
<div class="row"><label><input type="radio" name="ptt-mode" id="ptt-hold" value="hold"> Hold to talk</label>
<label><input type="radio" name="ptt-mode" id="ptt-tap" value="tap"> Tap to talk, tap to stop</label></div>
<div class="row"><label>Guard timer <select id="ptt-guard"><option value="30">30 s</option><option value="60">60 s</option>
<option value="90">90 s</option><option value="120">120 s</option><option value="180">180 s</option></select></label></div>
<div class="row"><label><input type="checkbox" id="ptt-gap"> Quick Key Guard</label></div>
<p class="muted small">With Quick Key Guard on, push-to-talk is locked while the node receives and for 4 s after, counting
3 to 0 in the corner of the spectrum, so other stations get a chance to answer first. It also keys up silently for 2 s
before your audio is passed, so repeaters and links have time to open, and holds the key for 2 s of silence after you
release. Both count 1, 0 in the same corner: talk after the first 0. Phone calls are not delayed.</p>
<p class="muted small">The guard timer stops a tap-to-talk (or headset) transmission: two short beeps 10 s before, then it
unkeys. It never runs past the node's TX time-out. <span id="ptt-guard-note"></span></p>
<p class="muted small" id="ptt-src"></p>
<div class="row"><button id="ptt-save" class="btn primary" type="button">Save on this phone</button>
<button id="ptt-restore" class="btn" type="button">Restore from the Pi</button></div>
<div id="ptt-set-msg" class="msg"></div>
<h3 style="margin:14px 0 4px">Headset microphone and button</h3>
<div id="cb-hs-tx">
<p class="muted small">For a wired, USB-C or Bluetooth headset. Saved in this browser only; each phone keeps its own.</p>
<div style="margin-top:10px"><label for="hs-mic">Microphone for push-to-talk</label>
<select id="hs-mic" style="width:100%;min-height:44px;margin-top:6px"></select></div>
<p class="muted small">Default follows Android: the headset mic when a headset is plugged in. With Bluetooth, picking the phone's own mic can keep the headset in music quality while you talk, on some phones.</p>
<div style="margin-top:10px"><label for="hs-btn">Headset button</label>
<select id="hs-btn" style="width:100%;min-height:44px;margin-top:6px">
<option value="listen">Listen on / off</option>
<option value="ptt">Push to talk: press to talk, press again to stop</option>
<option value="off">Off</option>
</select></div>
<p class="muted small">The button only reaches the page while Node Talker is playing. Push to talk uses the same transmit as the Talk button, and the same guard timer (set under Push-to-talk on this phone, never past the node's time-out); if the second press doesn't arrive, the guard timer ends the transmission.</p>
<div id="hs-tx-msg" class="msg"></div>
</div>
<h3 style="margin:14px 0 4px">Microphone</h3>
<div id="cb-mic">
<p class="muted small">Saved in this browser only; each phone keeps its own. Browsers can't change the phone's own
mic volume, so the gain here is applied in the page.</p>
<p class="muted small why hidden" id="why-mic"></p>
<div class="row"><label><input type="checkbox" id="mic-lev"> Leveler (keeps an even level and never clips)</label></div>
<div class="row"><label><input type="checkbox" id="mic-agc"> Automatic gain (the browser levels the mic; turns off the leveler)</label></div>
<div class="row"><label><input type="checkbox" id="mic-ns"> Noise suppression</label></div>
<div class="row"><label><input type="checkbox" id="mic-ec"> Echo cancellation (rarely needed: listen audio is muted while you talk)</label></div>
<div class="row"><label><input type="checkbox" id="mic-hp"> Voice filter (cuts rumble below about 250 Hz; Radio voice already cuts below 300 Hz)</label></div>
<div class="row"><label><input type="checkbox" id="mic-eq"> Radio voice (cuts below 300 Hz, lifts 2.5 kHz; includes the Voice filter's low cut; leave off if the radio adds pre-emphasis)</label></div>
<div class="row"><label for="mic-gate" style="min-width:130px">Noise gate</label>
<select id="mic-gate"><option value="0">Off</option><option value="1">Light</option><option value="2">Strong</option></select></div>
<div class="row"><label for="mic-gain" style="min-width:130px">Mic gain</label>
<input type="range" id="mic-gain" min="-12" max="24" step="1" style="flex:1"><span id="mic-gain-v" class="mono small">0 dB</span></div>
<p class="muted small">With automatic gain on, the browser undoes most of the mic gain; turn it off for a fixed level.</p>
</div>
</div>
</div>
</div>

<div class="card fold" id="cd-chk">
<h2><button class="fold-btn" type="button" aria-expanded="false" aria-controls="cb-chk"><span class="fold-t">Balancer</span><span class="fold-sum" id="sum-chk"></span><span class="fold-i" aria-hidden="true">▸</span></button></h2>
<div class="fold-body hidden" id="cb-chk">
<p class="muted small">The balancer runs by itself while Listen is on, and never turns Listen on: every few minutes it measures a minute of audio and changes one setting if that helps (gains and buffers, the 300 Hz cut, Automatic level, the squelch-tail gate). Gain changes are kept; any other change is put back if the audio gets worse. After three measurements in a row with nothing to change it rests for 30 minutes, or until you connect to another node or change a setting. It runs while a logged-in Node Talker page is open and the screen is on, one phone at a time, and pauses while the Pi's CPU is high or you transmit. Turn it off under Setup.</p>
<h3 style="margin:10px 0 4px">Receive</h3>
<p class="muted small">RX gain, cleanup and the receive buffer.</p>
<div id="rx-auto-msg" class="msg"></div>
<h3 style="margin:10px 0 4px">Transmit</h3>
<p class="muted small">TX gain and the TX buffer.</p>
<div id="tx-auto-msg" class="msg"></div>
<div id="exp-open" class="hidden"><div class="msg warn" id="exp-open-msg"></div>
<div class="row"><button id="exp-restore" class="btn" type="button">Restore original settings</button><button id="exp-keep" class="btn" type="button">Keep changes</button></div></div>
<div id="exp-msg" class="msg"></div>
</div>
</div>

<div class="card fold" id="cd-fc">
<h2><button class="fold-btn" type="button" aria-expanded="false" aria-controls="cb-fc"><span class="fold-t">Compare feeds</span><span class="fold-sum" id="sum-fc"></span><span class="fold-i" aria-hidden="true">▸</span></button></h2>
<div class="fold-body hidden" id="cb-fc">
<p class="muted small">Node audio reaches this Pi twice: on the main feed, which Listen plays, and through node 1921, which Pi-Piper and Node Recorder use. This compares the two for each transmission. It only measures: Listen, Talk and recording go on as usual.</p>
<div class="row"><label>Run for <select id="fc-min"><option value="5">5 minutes</option><option value="15" selected>15 minutes</option><option value="60">1 hour</option></select></label>
<button id="fc-go" class="btn primary" type="button">Start</button>
<button id="fc-copy" class="btn" type="button" disabled>&#9112; Copy result</button></div>
<div id="fc-msg" class="msg"></div>
<div id="fc-state" class="msg"></div>
<div id="fc-head" class="msg"></div>
<ul id="fc-lines" class="small"></ul>
<p id="fc-todo" class="muted small"></p>
<div id="fc-list"></div>
<p class="muted small">The last 8 transmissions can be played (10 s at most, kept for an hour in memory only). Both clips start at the same moment, before the RX cleanup, so you can hear the difference.</p>
</div>
</div>

<div class="card fold" id="cd-data">
<h2><button class="fold-btn" type="button" aria-expanded="false" aria-controls="cb-data"><span class="fold-t">Data</span><span class="fold-sum" id="sum-data"></span><span class="fold-i" aria-hidden="true">▸</span></button></h2>
<div class="fold-body hidden" id="cb-data">
<p class="muted small">One file with every number Node Talker and this phone have: nothing is shown here and nothing goes through the clipboard, so nothing is cut short. It holds the last two balancer measurements and what they suggested, the receive health field data (one row per minute), the kerchunk log, the settings on the Pi and on this phone, the phone details, the app details in Node Talker Mobile, the Pi's load and the recent log. It never holds audio or passwords.</p>
<div class="row"><button id="data-dl" class="btn primary" type="button">Download all data</button></div>
<div id="data-msg" class="msg"></div>
</div>
</div>

<div class="card fold" id="cd-phone">
<h2><button class="fold-btn" type="button" aria-expanded="false" aria-controls="cb-phone"><span class="fold-t">Phone</span><span class="fold-sum" id="sum-phone"></span><span class="fold-i" aria-hidden="true">▸</span></button></h2>
<div class="fold-body hidden" id="cb-phone">
<p class="muted small">Audio and Bluetooth details this phone's browser (and Node Talker Mobile, when the page runs in it) can read. Read-only: nothing here changes a setting.</p>
<div id="phone-body"></div>
<div class="row"><button id="phone-refresh" class="btn" type="button">Refresh</button></div>
<p class="muted small">* You can change this on the phone.</p>
</div>
</div>

<div class="card fold" id="cd-kc">
<h2><button class="fold-btn" type="button" aria-expanded="false" aria-controls="cb-kc"><span class="fold-t">Kerchunks</span><span class="fold-sum" id="sum-kc"></span><span class="fold-i" aria-hidden="true">▸</span></button></h2>
<div class="fold-body hidden" id="cb-kc">
<p class="muted small" id="kc-state">Open this card to read the burst log.</p>
<div class="kc-actions">
<button class="btn" type="button" id="kc-reset">Reset</button>
</div>
<canvas id="kc-graph" class="kc-graph" role="img" aria-label="Recent bursts of audio from the node. Height is how long each lasted; the dashed line is the cut-off."></canvas>
<p class="muted small">Each bar is one key-up (when Asterisk reports key-ups) or one burst of audio (when it doesn't), and its height is how long it lasted. Amber bars are kerchunks. With key-ups, a kerchunk is a key-up under 3 s with less audio than the cut-off. A key-up with no audio at all is seen only within 20 s of other audio. With audio only, bars below the dashed cut-off are kerchunks. Label a few (Kerchunk or Real). Once there are six of each kind, the cut-off is learned from them.</p>
<div class="kc-sub">
<div class="kc-sub-head"><span>Bursts (<span id="kc-count">0</span>)</span><button class="btn" type="button" id="kc-show" aria-expanded="false" aria-controls="kc-list">Show</button></div>
<div id="kc-list" class="hidden"></div>
</div>
</div>
</div>

<div class="card fold" id="cd-log">
<h2><button class="fold-btn" type="button" aria-expanded="false" aria-controls="cb-log"><span class="fold-t">Log</span><span class="fold-sum" id="sum-log"></span><span class="fold-i" aria-hidden="true">▸</span></button></h2>
<div class="fold-body hidden" id="cb-log">
<div class="row"><a id="log-down" class="btn" href="/api/log/download" download style="display:inline-flex;align-items:center;text-decoration:none;color:inherit">&#10515; Download log</a><button id="log-copy" class="btn" type="button">&#9112; Copy last 200</button></div>
<div id="log-copy-msg" class="msg"></div>
<div id="log"></div>
</div>
</div>

<div class="theme-row"><span id="net-note" class="theme-lbl"></span><span class="theme-lbl">Slow link</span><span class="theme-sw" role="group" aria-label="Slow link mode"><button type="button" class="theme-opt" data-net-set="auto" aria-pressed="true">Auto</button><button type="button" class="theme-opt" data-net-set="on" aria-pressed="false">On</button><button type="button" class="theme-opt" data-net-set="off" aria-pressed="false">Off</button></span><span class="theme-lbl">Theme</span><span class="theme-sw" role="group" aria-label="Page theme"><button type="button" class="theme-opt" data-theme-set="dark" aria-pressed="true">Dark</button><button type="button" class="theme-opt" data-theme-set="light" aria-pressed="false">Light</button></span></div>
</section>
</main>
<nav class="tabs hidden" id="nav" aria-label="Main">
<button id="nav-connect" type="button">__ICON_CONNECT__Connect</button>
<button id="nav-listen" type="button">__ICON_LISTEN__Listen</button>
<button id="nav-setup" type="button">__ICON_SETUP__Setup</button>
</nav>
<script>__JS__</script>
<dialog id="setup-dlg" class="setup-dlg" aria-labelledby="setup-title">
<h2 id="setup-title">Set up Node Talker</h2>
<p>Node Talker needs these changes to <code>rpt.conf</code> before it can talk and listen through this node:</p>
<ul id="setup-steps"></ul>
<p id="setup-blocked" class="msg warn hidden"></p>
<p class="muted small">Reversible. rpt.conf is backed up before each change, and the backup's path is shown in the result. Remove on the TX card (node 1921) and Remove on the RX card (receive feed) put back what Node Talker added. Asterisk restarts after the changes, so the links on this node drop and come back.</p>
<div class="row"><button id="setup-ok" class="btn primary" type="button">OK, install</button><button id="setup-later" class="btn" type="button">Not now</button></div>
<div id="setup-dlg-msg" class="msg"></div>
</dialog>
<dialog id="rec-dlg" class="setup-dlg" aria-labelledby="rec-dlg-title">
<h2 id="rec-dlg-title">Recording in progress</h2>
<p id="rec-dlg-text"></p>
<div class="row"><button id="rec-dlg-ok" class="btn primary" type="button">OK</button></div>
</dialog>
<dialog id="rec-ask" class="setup-dlg" aria-labelledby="rec-ask-title">
<h2 id="rec-ask-title">Recording in progress</h2>
<p id="rec-ask-text"></p>
<div class="row"><button id="rec-ask-no" class="btn" type="button">Cancel</button><button id="rec-ask-go" class="btn danger" type="button">Go ahead</button></div>
</dialog>
</body>
</html>
"""


_page = None
_TLS_NOTE = ""


_FONT_FACE_RE = re.compile(rb"@font-face\{[^}]*\}\n?")
_page_variants = {}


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


_page_etags = {}


def render_page(lite=False, packed=False):
    global _page
    if _page is None:
        html = _HTML_TEMPLATE
        for key, val in (("__CSS__", _CSS), ("__JS__", _JS), ("__ICON_CONNECT__", _ICON_CONNECT), ("__ICON_LISTEN__", _ICON_LISTEN),
                         ("__ICON_SETUP__", _ICON_SETUP), ("__VERSION__", VERSION), ("__TLS_NOTE__", _TLS_NOTE)):
            html = html.replace(key, val)
        html = login_focus_inject(login_ui_inject(html, "pw"), "pw")
        _page = html.encode("utf-8")
    key = (bool(lite), bool(packed))
    body = _page_variants.get(key)
    if body is None:
        body = _FONT_FACE_RE.sub(b"", _page) if lite else _page
        if packed:
            body = gzip.compress(body, 6, mtime=0)
        _page_variants[key] = body
    return body


_POST_ACTIONS = {
    "/api/config": (config_update, ()),
    "/api/node/enable": (lambda b: hook_enable(b.get("node", "")), (ValueError, OSError)),
    "/api/node/disable": (lambda b: hook_disable(), (OSError,)),
    "/api/tx/enable": (lambda b: tx_enable(), (OSError,)),
    "/api/setup/apply": (lambda b: setup_apply(), (OSError,)),
    "/api/tx/disable": (lambda b: tx_disable(), (OSError,)),
    "/api/favorites": (lambda b: fav_save(b.get("favs")), ()),
    "/api/connect": (lambda b: fav_connect(b.get("index"), b.get("net_action")), ()),
    "/api/disconnect": (lambda b: fav_disconnect(b.get("index")), ()),
    "/api/disconnect-links": (disconnect_links, ()),
    "/api/tune": (tune_connect, ()),
    "/api/tune/save": (tune_save, ()),
    "/api/tune/disconnect": (tune_disconnect, ()),
    "/api/asterisk/restart": (lambda b: restart_asterisk(), ()),
    "/api/services/restart": (svc_restart, ()),
    "/api/services/control": (svc_control, ()),
    "/api/disconnect-all": (disconnect_all, ()),
    "/api/system/reboot": (lambda b: system_power("reboot"), ()),
    "/api/system/shutdown": (lambda b: system_power("shutdown"), ()),
    "/api/digital": (digital_save, ()),
    "/api/dmr-networks": (lambda b: nets_save(b.get("nets")), ()),
    "/api/dmr-networks/import": (lambda b: nets_import(), ()),
    "/api/favorites-file": (lambda b: fav_file_put(b.get("text")), ()),
    "/api/rxhealth/client": (rxh_client, (ValueError,)),
    "/api/listen/event": (listen_event, (ValueError,)),
    "/api/ptt/log": (ptt_log, (ValueError,)),
    "/api/ptt/lock": (ptt_lock_set, (ValueError,)),
    "/api/balance/snapshot": (balance_snapshot, ()),
    "/api/balance/restore": (balance_restore, ()),
    "/api/balance/keep": (balance_keep, ()),
    "/api/balance/lease": (balance_lease, (ValueError,)),
    "/api/feedcheck": (feed_action, (OSError,)),
    "/api/kerchunks/label": (kerchunk_label, ()),
    "/api/kerchunks/reset": (kerchunk_reset, ()),
}
GZIP_MIN_BYTES = 600
_OPEN_GET_PATHS = ("/", "/index.html", "/api/health", "/api/whoami")
_PUBLIC_LISTEN_PATHS = ("/api/status", "/api/listen")


CF_METRICS_PORTS = tuple(range(20241, 20246))
CF_TTL_SEC = 10.0
_QUICK_HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*\.trycloudflare\.com$")
_net_lock = threading.Lock()
_net_events = deque(maxlen=200)
_net_proxy = {"seen": 0.0, "secure": 0.0}
_tunnel_cache = {"t": -1e9, "v": None}
NET_WINDOW_SEC = 24 * 3600


def net_note_login(ok, ip):
    with _net_lock:
        _net_events.append((time.time(), bool(ok), str(ip)[:64]))


def net_note_proxy(secure):
    now = time.time()
    with _net_lock:
        _net_proxy["seen"] = now
        if secure:
            _net_proxy["secure"] = now


def _cf_get(port, path):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=0.4)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, resp.read(2048)
    finally:
        conn.close()


def tunnel_probe(force=False):
    now = time.monotonic()
    with _net_lock:
        hit = _tunnel_cache["v"]
        if not force and hit is not None and now - _tunnel_cache["t"] < CF_TTL_SEC:
            return hit
    out = {"running": False, "ready": False, "quick_host": ""}
    for port in CF_METRICS_PORTS:
        try:
            status, body = _cf_get(port, "/ready")
            info = json.loads(body.decode("utf-8", "replace"))
        except (OSError, ValueError, http.client.HTTPException):
            continue
        if not isinstance(info, dict) or "readyConnections" not in info:
            continue
        out["running"] = True
        out["ready"] = status == 200 and int(info.get("readyConnections") or 0) > 0
        try:
            qs, qbody = _cf_get(port, "/quicktunnel")
            host = str(json.loads(qbody.decode("utf-8", "replace")).get("hostname", "")).strip().lower() if qs == 200 else ""
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            host = ""
        if host and _QUICK_HOST_RE.match(host):
            out["quick_host"] = host
        break
    if not out["running"]:
        try:
            out["running"] = _svc_active("cloudflared.service")
        except (OSError, subprocess.SubprocessError):
            pass
    with _net_lock:
        _tunnel_cache.update(t=now, v=out)
    return out


def node_lan_ips():
    d, _why = read_wifi_link()
    ips = [i for i in (d or {}).get("ips", []) if isinstance(i, str)] if isinstance(d, dict) else []
    if not ips:
        try:
            out = subprocess.run(["ip", "-4", "-o", "addr", "show", "scope", "global"],
                                 capture_output=True, text=True, timeout=3).stdout
        except (OSError, subprocess.SubprocessError):
            out = ""
        for line in out.splitlines():
            m = re.match(r"\d+:\s+(\S+)\s+inet (\d+\.\d+\.\d+\.\d+)/", line)
            if m and not re.match(r"(wg|tun|tap|docker|veth|br-|virbr)", m.group(1)):
                ips.append(m.group(2))
    good = []
    for i in ips:
        try:
            if ipaddress.IPv4Address(i).is_private and i not in good:
                good.append(i)
        except ValueError:
            continue
    return good[:4]


def net_status():
    tun = tunnel_probe()
    host = _cfg_get("public_hostname")
    url, kind = ("https://" + host, "domain") if host else (("https://" + tun["quick_host"], "quick") if tun["quick_host"] else ("", ""))
    now = time.time()
    with _net_lock:
        events = [e for e in _net_events if now - e[0] <= NET_WINDOW_SEC]
        seen, secure = _net_proxy["seen"], _net_proxy["secure"]
    ok = [e for e in events if e[1]]
    bad = [e for e in events if not e[1]]
    warnings = []
    if _cfg_get("allow_wan") and _cfg_get("public_listen"):
        warnings.append("Listen without logging in is on, so anyone who finds the internet address can listen. Turn it off unless you want that.")
    if _cfg_get("allow_wan") and not tun["running"]:
        warnings.append("Internet access is on but no tunnel is running on this node.")
    if _cfg_get("allow_wan") and seen and not secure:
        warnings.append("Internet requests arrived without https. Logins from the internet are refused until they come over https.")
    if kind == "quick":
        warnings.append("This is a quick tunnel: its address changes when the tunnel restarts. Use a domain for a fixed address.")
    return {"allow_wan": _cfg_get("allow_wan"), "public_listen": _cfg_get("public_listen"),
            "tunnel": tun, "url": url, "url_kind": kind, "public_hostname": host,
            "proxy_seen_ago": int(now - seen) if seen else None,
            "proxy_https_ago": int(now - secure) if secure else None,
            "logins_ok": len(ok), "logins_failed": len(bad),
            "last_login": {"ago": int(now - ok[-1][0]), "ip": ok[-1][2]} if ok else None,
            "last_failure": {"ago": int(now - bad[-1][0]), "ip": bad[-1][2]} if bad else None,
            "warnings": warnings, "lan_ips": node_lan_ips()}


@with_work_ms
class Handler(BaseHTTPRequestHandler):
    server_version = "nodetalker/" + VERSION
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 60
    disable_nagle_algorithm = True

    def log_message(self, fmt, *args):
        pass

    def _peer(self):
        return self.client_address[0] if self.client_address else "?"

    def _proxied(self):
        peer = _parse_ip(self._peer())
        return bool(peer is not None and peer.is_loopback and self.headers is not None
                    and any(h in self.headers for h in _PROXY_HEADERS))

    def _ip(self):
        if self._proxied():
            fwd = (self.headers.get("CF-Connecting-IP") or self.headers.get("X-Real-IP")
                   or self.headers.get("X-Forwarded-For", "").split(",")[-1]).strip()
            ip = _parse_ip(fwd)
            return str(ip) if ip is not None else "proxied"
        ip = _parse_ip(self._peer())
        return str(ip) if ip is not None else self._peer()

    def _wan(self):
        return self._proxied() or not _is_lan(self._peer())

    def _secure(self):
        return tls_secure(self.connection, self.headers, self._proxied())

    def _wan_refused(self):
        if self._proxied():
            net_note_proxy(self._secure())
        if _cfg_get("allow_wan") or not self._wan():
            return False
        self.close_connection = True
        self._json(403, {"ok": False, "error": "Node Talker is not open to the internet (allow_wan is off)."})
        return True

    def _tokens(self):
        return sess_tokens_from(self.headers.get("Cookie", ""), _SESSION_COOKIE_NAME)

    def _token(self):
        good = self.__dict__.get("_good_token")
        if good:
            return good
        tokens = self._tokens()
        return tokens[0] if tokens else ""

    def _authed(self):
        self._good_token = ""
        tokens = self._tokens()
        for token in tokens or [""]:
            if _check_session(token):
                self._good_token = token
                if not getattr(_sess_local, "renew", 0) and len(tokens) > 1:
                    _sess_local.renew = _SESS_POLICY["idle"]
                return True
        ip = self._ip()
        if sess_refused_note(_refused_seen, ip, len(tokens), time.time()):
            log_event(f"Auth: refused {len(tokens)} session cookie(s) from {ip} (expired, logged out, or from "
                      f"before a password change)", "warn")
        return False

    def _head(self, code, ctype, headers):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if "Cache-Control" not in headers:
            self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        for k, v in headers.items():
            for item in (v if isinstance(v, list) else [v]):
                self.send_header(k, item)
        age = getattr(_sess_local, "renew", 0)
        if age:
            _sess_local.renew = 0
            if "Set-Cookie" not in headers:
                for cookie in self._cookie(self._token(), age):
                    self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def _accepts_gzip(self):
        for token in self.headers.get("Accept-Encoding", "").split(","):
            name, _, params = token.strip().partition(";")
            if name.strip().lower() in ("gzip", "x-gzip"):
                q = params.strip().replace(" ", "")
                return q not in ("q=0", "q=0.0", "q=0.00", "q=0.000")
        return False

    def _etag_matches(self, etag):
        return etag_match(self.headers.get("If-None-Match", ""), etag)

    def _cookie_is(self, name, value):
        return any(part.strip() == name + "=" + value for part in self.headers.get("Cookie", "").split(";"))

    def _wants_lite(self):
        return self.headers.get("Save-Data", "").strip().lower() == "on" or self._cookie_is("asl_slow", "on")

    def _send(self, code, body, ctype, headers=None, etag_body=None):
        headers = dict(headers or {})
        if ctype.startswith("application/json") and "Content-Encoding" not in headers:
            if self.command == "GET" and code == 200:
                etag = etag_of(body if etag_body is None else etag_body)
                if self._etag_matches(etag):
                    self._head(304, ctype, dict({k: v for k, v in headers.items() if k.startswith("X-")},
                                                ETag=etag, Vary="Accept-Encoding"))
                    return
                headers["ETag"] = etag
            if len(body) >= GZIP_MIN_BYTES and self._accepts_gzip():
                body = gzip.compress(body, 5, mtime=0)
                headers["Content-Encoding"] = "gzip"
            headers["Vary"] = "Accept-Encoding"
        self._head(code, ctype, dict(headers, **{"Content-Length": str(len(body))}))
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_page(self):
        lite = self._wants_lite()
        packed = self._accepts_gzip()
        body = render_page(lite, packed)
        etag = _page_etags.get((bool(lite), bool(packed)))
        if etag is None:
            etag = _page_etags[(bool(lite), bool(packed))] = etag_of(body)
        headers = {"Vary": "Accept-Encoding, Cookie", "Cache-Control": "no-cache", "ETag": etag}
        if self._etag_matches(etag):
            self._head(304, "text/html; charset=utf-8", headers)
            return
        headers["Content-Length"] = str(len(body))
        if packed:
            headers["Content-Encoding"] = "gzip"
        self._head(200, "text/html; charset=utf-8", headers)
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code, obj, headers=None, etag_skip=()):
        if isinstance(obj, dict) and obj.get("error") and "message" not in obj:
            obj = dict(obj, message=obj["error"])
        body = json.dumps(obj).encode("utf-8")
        stable = None
        if etag_skip and isinstance(obj, dict):
            stable = etag_stable(obj, etag_skip)
        self._send(code, body, "application/json", headers, stable)

    def _read_json(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = 0
        if n < 0 or n > MAX_JSON_BYTES:
            self.close_connection = True
            return None
        raw = self.rfile.read(n) if n else b""
        if not raw:
            return {}
        try:
            body = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        return body if isinstance(body, dict) else None

    def _cookie(self, token, max_age, clear=False):
        secure = self._secure()
        return sess_cookies_set(_SESSION_COOKIE_NAME, token, max_age, secure,
                                clear or (secure and not self._wan()))

    def do_GET(self):
        if self._wan_refused():
            return
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        authed = self._authed()
        if path not in _OPEN_GET_PATHS and not authed:
            if not (path in _PUBLIC_LISTEN_PATHS and _cfg_get("public_listen")):
                self._json(401, {"ok": False, "error": "Log in first."})
                return
        try:
            if path in ("/", "/index.html"):
                self._send_page()
            elif path == "/api/health":
                self._json(200, {"ok": True, "version": VERSION})
            elif path == "/api/whoami":
                WARM.asked()
                dport = dashboard_conf()["port"]
                dash = port_open_cached(dport, ttl=5.0)
                self._json(200, {"ok": True, "authed": authed, "public_listen": _cfg_get("public_listen"),
                                 "backend": _root_backend_available(), "dash_port": dport,
                                 "dash_running": dash,
                                 "instmon_port": INSTMON_PORT if not dash and port_open_cached(INSTMON_PORT, ttl=5.0) else None,
                                 "links": dict(tool_links(), **quick_links()) if authed else {},
                                 "sysmon_port": SYSMON_PORT if authed and port_open_cached(SYSMON_PORT) else None})
            elif path == "/api/status":
                WARM.asked()
                st = dict(WARM.fast(build_status, authed), ok=True)
                vol = {k: st[k] for k in STATUS_VOLATILE if k in st}
                self._json(200, st, {"X-Volatile": json.dumps(vol, separators=(",", ":"))}, STATUS_VOLATILE)
            elif path == "/api/internet":
                self._json(200, dict(net_status(), ok=True))
            elif path == "/api/rxhealth":
                if (query.get("all") or [""])[0] == "1":
                    self._json(200, rxh_report())
                else:
                    self._json(200, dict(rxh_status(), ok=True, history=RXH.history(60)))
            elif path == "/api/listen":
                self._stream((query.get("fmt") or [""])[0] == "s16", (query.get("client") or [""])[0])
            elif path == "/api/talk":
                self._talk()
            elif path == "/api/node":
                try:
                    d = rpt_state()
                except OSError as exc:
                    self._json(200, {"ok": False, "error": f"Could not read {RPT_CONF}: {exc}"})
                    return
                d.update(ok=True, config_node=_cfg_get("node") or main_node())
                self._json(200, d)
            elif path == "/api/node/counters":
                self._json(200, node_counters())
            elif path == "/api/disconnect-all/status":
                self._json(200, disconnect_all_status())
            elif path == "/api/services":
                self._json(200, svc_status())
            elif path == "/api/feedcheck":
                self._json(200, FEEDCHECK.status())
            elif path == "/api/feedcheck/audio":
                self._feed_audio((query.get("id") or [""])[0], (query.get("feed") or [""])[0])
            elif path == "/api/kerchunks":
                self._json(200, kerchunk_status())
            elif path == "/api/load":
                self._json(200, dict(GUARD.sample(), ok=True))
            elif path == "/api/balance":
                self._json(200, balance_get())
            elif path == "/api/tx":
                self._json(200, dict(tx_state(), ok=True))
            elif path == "/api/setup":
                self._json(200, dict(setup_plan(), ok=True))
            elif path == "/api/favorites":
                dash = dashboard_conf()
                self._json(200, {"ok": True, "max": FAV_MAX, "main": main_node(),
                                 "dash_node": dash["asl_node"] if port_open_cached(dash["port"]) else "",
                                 "modes": list(FAV_MODES), "nets": [n["name"] for n in nets_load()],
                                 "net_links": {n["name"]: n["url"] for n in nets_load()},
                                 "favs": [dict(f, target=fav_target(f)) for f in fav_load()]})
            elif path == "/api/tune-search":
                self._json(200, tune_search(query.get("mode", [""])[0], query.get("q", [""])[0]))
            elif path == "/api/tune-list":
                self._json(200, tune_list(query.get("mode", [""])[0]))
            elif path == "/api/digital":
                self._json(200, digital_info())
            elif path == "/api/favorites-file":
                self._send(200, fav_file_text().encode("utf-8"), "text/plain; charset=utf-8",
                           {"Content-Disposition": 'attachment; filename="nodetalker_favorites.conf"'})
            elif path == "/api/dash-favorites":
                self._json(200, {"ok": True, "favs": dashboard_conf()["favs"]})
            elif path == "/api/config":
                with _config_lock:
                    cfg = dict(_config)
                cfg["rx_gain_fav"] = _active_gain.get("rx_gain_db")
                cfg["tx_gain_fav"] = _active_gain.get("tx_gain_db")
                self._json(200, {"ok": True, "config": cfg})
            elif path == "/api/log/download":
                with _log_lock:
                    mem = "\n".join(x["ts"] + "  [" + x["level"] + "] " + x["msg"] for x in _log)
                name, data = log_collect("nodetalker", "Node Talker " + VERSION,
                                         [("journal", SERVICE_NAME, "service"), ("fallback", mem, "in memory (last 400 lines)")])
                hdrs = {"Content-Disposition": 'attachment; filename="%s"' % name, "Cache-Control": "no-store"}
                if self._accepts_gzip():
                    data = gzip.compress(data, 5, mtime=0)
                    hdrs["Content-Encoding"] = "gzip"
                self._send(200, data, "text/plain; charset=utf-8", hdrs)
            elif path == "/api/log":
                try:
                    since = int(query.get("since", ["0"])[0])
                except ValueError:
                    since = 0
                with _log_lock:
                    lines = [x for x in _log if x["id"] > since]
                self._json(200, {"ok": True, "lines": lines})
            else:
                self._json(404, {"ok": False, "error": "Not found."})
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _stream(self, pcm=False, client=""):
        client = rxh_client_name(client, self.headers.get("User-Agent", ""))
        lst = HUB.add_listener(self._ip(), pcm)
        if lst is None:
            self.close_connection = True
            self._json(503, {"ok": False, "error": f"All {_cfg_get('max_listeners')} listener slots are in use."})
            return
        lst.client = client
        lst.sock = self.connection
        try:
            self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, LISTENER_SNDBUF)
        except OSError:
            pass
        how = "error"
        listen_note(client, "node", "connect", "other", {})
        try:
            self._head(200, "application/octet-stream", {
                "X-Audio-Format": "s16le; rate=8000; channels=1" if pcm else "mulaw; rate=8000; channels=1",
                "Connection": "close"})
            self.close_connection = True
            self.connection.settimeout(15)
            while True:
                chunk = HUB.wait_chunk(lst)
                if chunk:
                    t0 = time.monotonic()
                    self.wfile.write(chunk)
                    self.wfile.flush()
                    took = time.monotonic() - t0
                    if took >= RXH_WRITE_NOTE_SEC:
                        RXH.note_write(took)
                elif time.monotonic() - HUB.pump_beat > 5.0:
                    how = "pump_stopped"
                    break
        except socket.timeout:
            how = "write_timeout"
        except (BrokenPipeError, ConnectionResetError):
            how = "client_closed"
        except OSError:
            how = "error"
        finally:
            HUB.remove_listener(lst, how)
            listen_note(client, "node", "disconnect", how, {"secs": int(time.time() - lst.since)})

    def _talk(self):
        self.close_connection = True
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin", "")
        key = self.headers.get("Sec-WebSocket-Key", "")
        if (self.headers.get("Upgrade", "").lower() != "websocket"
                or "upgrade" not in self.headers.get("Connection", "").lower() or not key):
            self._json(400, {"ok": False, "error": "WebSocket upgrade required."})
            return
        if origin not in (f"https://{host}", f"http://{host}"):
            self._json(403, {"ok": False, "error": "Wrong origin."})
            return
        accept = base64.b64encode(hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()).decode("ascii")
        self.send_response(101, "Switching Protocols")
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.wfile.flush()
        self.connection.settimeout(60)
        ws = WebSocket(self)
        who = self._ip()
        with PTT_LOCK_LOCK:
            TALK_SOCKS.add(ws)
            locked_now = PTT_LOCK["on"]
        _talk_send(ws, {"ev": "lock", "locked": locked_now})
        stop = threading.Event()

        def pinger():
            while not stop.wait(20):
                ws.send(9, b"nl")

        threading.Thread(target=pinger, name="ws-ping", daemon=True).start()
        try:
            while True:
                op, data = ws.recv()
                if op == 8:
                    break
                if op == 2:
                    TALKER.audio(ws, data)
                elif op == 1:
                    try:
                        msg = json.loads(data.decode("utf-8"))
                    except (ValueError, UnicodeDecodeError):
                        continue
                    if not isinstance(msg, dict):
                        continue
                    if msg.get("op") == "key":
                        qk = msg.get("qk")
                        if not isinstance(qk, bool):
                            qk = bool(_cfg_get("ptt_rx_gap"))
                        ok, why = TALKER.key(ws, who, lead=QK_LEAD_SEC if qk else 0.0, tail=QK_TAIL_SEC if qk else 0.0)
                        ws.send_json({"ev": "keyed", "tot": _cfg_get("tot_sec"), "lead_ms": round(TALKER.lead_sec * 1000),
                                      "tail_ms": round(TALKER.tail_sec * 1000)} if ok else {"ev": "denied", "why": why})
                    elif msg.get("op") == "unkey":
                        TALKER.release(ws)
        except (EOFError, OSError, socket.timeout, ValueError, struct.error):
            pass
        finally:
            stop.set()
            with PTT_LOCK_LOCK:
                TALK_SOCKS.discard(ws)
            TALKER.drop(ws)
            ws.send(8, struct.pack(">H", ws.close_code) if ws.close_code else b"")
            ws.closed = True

    def _local_allowed(self):
        peer = _parse_ip(self._peer())
        sent = self.headers.get("X-ASL-DVS-Local-Key", "")
        key = _read_local_key()
        if peer is None or not peer.is_loopback or self._proxied() or len(key) < 32 or not sent \
                or not secrets.compare_digest(sent.encode("utf-8", "replace"), key.encode("ascii", "replace")):
            self.close_connection = True
            log_event(f"Local API: refused a request from {self._ip()}", "warn")
            self._json(403, {"ok": False, "error": "Forbidden", "message": "Forbidden"})
            return False
        return True

    def _local_speak(self):
        if not self._local_allowed():
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = -1
        if not 0 <= n <= SPEAK_MAX_BYTES:
            self.close_connection = True
            self._json(400, {"ok": False, "error": "Bad length.", "message": "Bad length."})
            return
        r = speak_start(self.rfile.read(n) if n else b"")
        msg = r.get("message") or r.get("error") or ""
        self._json(200 if r["ok"] else 400, dict(r, message=msg))

    def _local_level(self):
        if not self._local_allowed():
            return
        body = self._read_json()
        if isinstance(body, dict):
            RXCLIPS.set_quiet(body.get("quiet"), body.get("floor"))
        self._json(200, RXCLIPS.meter())

    def _local_rx(self):
        if not self._local_allowed():
            return
        body = self._read_json()
        after = body.get("after", 0) if isinstance(body, dict) else 0
        if type(after) is not int:
            after = 0
        if isinstance(body, dict):
            RXCLIPS.set_quiet(body.get("quiet"), body.get("floor"))
            RXCLIPS.set_net(body.get("net"))
        clip = RXCLIPS.next_after(after)
        if clip is None:
            self._json(200, {"ok": True, "clip": False})
            return
        self._send(200, clip[2], "application/octet-stream",
                   {"X-Clip-Id": str(clip[0]), "X-Clip-Time": "%.1f" % clip[1]})

    def _feed_audio(self, rid, feed):
        clip = FEEDCHECK.clip(int(rid), feed) if re.fullmatch(r"\d{1,9}", rid) else None
        if clip is None:
            self._json(404, {"ok": False, "error": "That clip is no longer kept."})
            return
        self._send(200, clip, "audio/wav", {"Cache-Control": "no-store"})

    def _local_keyups(self):
        if not self._local_allowed():
            return
        body = self._read_json()
        since = body.get("since", 0) if isinstance(body, dict) else 0
        self._json(200, local_keyups(since if type(since) in (int, float) else 0))

    def _local_action(self):
        if not self._local_allowed():
            return
        body = self._read_json()
        if not isinstance(body, dict):
            self.close_connection = True
            self._json(400, {"ok": False, "error": "Bad JSON body.", "message": "Bad JSON body."})
            return
        try:
            r = local_action(body)
        except Exception as exc:
            log_event(f"Local API error: {exc}", "err")
            r = {"ok": False, "error": "Node Talker could not do that."}
        ok = bool(isinstance(r, dict) and r.get("ok"))
        msg = str((r or {}).get("message") or (r or {}).get("error") or "")
        self._json(200 if ok else 400, {"ok": ok, "message": msg, **({} if ok else {"error": msg})})

    def do_POST(self):
        if self._wan_refused():
            return
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/local/action":
            self._local_action()
            return
        if path == "/api/local/speak":
            self._local_speak()
            return
        if path == "/api/local/level":
            self._local_level()
            return
        if path == "/api/local/rx":
            self._local_rx()
            return
        if path == "/api/local/keyups":
            self._local_keyups()
            return
        if self.headers.get("X-Requested-With") != "XMLHttpRequest":
            self.close_connection = True
            self._json(403, {"ok": False, "error": "Missing X-Requested-With header."})
            return
        body = self._read_json()
        if body is None:
            self.close_connection = True
            self._json(400, {"ok": False, "error": "Bad JSON body."})
            return
        ip = self._ip()
        if path == "/api/login":
            wan = self._wan()
            if wan and not self._secure():
                self._json(403, {"ok": False, "error": "Log in from the internet only on the https:// page."})
                return
            wait = _auth_lockout_remaining(ip, wan)
            if wait > 0:
                self._json(429, {"ok": False, "error": f"Too many attempts. Try again in {int(wait) + 1} s."})
                return
            where = " (internet)" if wan else ""
            if _verify_root_password(str(body.get("password", ""))):
                _record_auth_success(ip)
                token, age = _issue_session()
                if wan:
                    net_note_login(True, ip)
                log_event(f"Login from {ip}{where}", "warn" if wan else "ok")
                self._json(200, {"ok": True}, {"Set-Cookie": self._cookie(token, age)})
            else:
                _record_auth_failure(ip, wan)
                if wan:
                    net_note_login(False, ip)
                log_event(f"Failed login from {ip}{where}", "warn")
                self._json(401, {"ok": False, "error": "Wrong password."})
            return
        if path == "/api/logout":
            _revoke_all_sessions()
            self._json(200, {"ok": True}, {"Set-Cookie": self._cookie("", 0, True)})
            return
        if not self._authed():
            self._json(401, {"ok": False, "error": "Log in first."})
            return
            return
        if path in _RECORDING_BLOCKED or (path == "/api/config" and _RECORDING_CFG_KEYS & set(body)):
            rec = recorder_busy()
            if rec:
                text = recording_text(rec)
                self._json(409, {"ok": False, "error": text, "message": text, "recording": rec})
                return
        need = rec_confirm_needed(path, body)
        if need:
            if body.get("confirm_recording") is True:
                log_event(f"{path} went ahead during a recording after the question ({need['kind']})", "warn")
            else:
                self._json(409, {"ok": False, "error": need["message"], "message": need["message"],
                                 "recording_confirm": True, "confirm_kind": need["kind"]})
                return
        action = _POST_ACTIONS.get(path)
        try:
            if action is None:
                self._json(404, {"ok": False, "error": "Not found."})
                return
            run, errors = action
            try:
                result = run(body)
            except errors as exc:
                result = {"ok": False, "error": str(exc)}
            self._json(200, result)
        except (BrokenPipeError, ConnectionResetError):
            pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32
    ssl_ctx = None

    def finish_request(self, request, client_address):
        tls_finish_request(self, request, client_address, self.server_address[1])

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, socket.timeout, ssl.SSLError)):
            return
        log_event(f"Request error from {client_address[0] if client_address else '?'}: {exc}", "warn")


def run_server():
    global _TLS_NOTE
    drop_retired()
    load_config()
    port = _cfg_get("port")
    try:
        httpd = Server(("0.0.0.0", port), Handler)
    except OSError as exc:
        log_event(f"Cannot listen on port {port}: {exc}", "err")
        return 1
    tls_dir = (tls_node_dir(NODE_TLS_DIR, (TLS_DIR,), "nodetalker", log_event) if _cfg_get("https") else None) or TLS_DIR
    _TLS_NOTE = tls_start(httpd, _cfg_get("https"), tls_dir, "nodetalker", log_event)
    tool_announce("nodetalker", port, "https" if getattr(httpd, "ssl_ctx", None) is not None else "http", VERSION)
    _solo_load()
    fav_doc()
    _kc_init()
    _kc_refresh()
    threading.Thread(target=KEYED.loop, name="ami-keyed", daemon=True).start()
    threading.Thread(target=WARM.loop, args=(log_event,), name="status-warm", daemon=True).start()
    threading.Thread(target=HUB.pump_loop, name="pump", daemon=True).start()
    threading.Thread(target=rxh_netstats_loop, name="rxh-net", daemon=True).start()
    threading.Thread(target=rxh_outq_loop, name="rxh-outq", daemon=True).start()
    threading.Thread(target=pi_loop, name="pi-health", daemon=True).start()
    threading.Thread(target=udp_loop, args=(_cfg_get("udp_port"),), name="udp", daemon=True).start()
    threading.Thread(target=TALKER.pacer_loop, name="tx-pacer", daemon=True).start()
    threading.Thread(target=usrp_drain_loop, name="tx-drain", daemon=True).start()
    threading.Thread(target=link_keeper_loop, name="link-keeper", daemon=True).start()
    threading.Thread(target=guard_loop, name="link-guard", daemon=True).start()
    threading.Thread(target=link_log_loop, name="link-log", daemon=True).start()
    threading.Thread(target=_sd_watchdog_loop, args=(port, httpd.ssl_ctx is not None), name="watchdog", daemon=True).start()
    scheme = "https" if httpd.ssl_ctx is not None else "http"
    local_key()
    log_event(f"{APP_NAME} v{VERSION} on {scheme} port {port}, node audio on 127.0.0.1:{_cfg_get('udp_port')}/udp, "
              f"transmit to node {TX_NODE} on 127.0.0.1:{TX_USRP_SEND}/udp", "ok")
    _sd_notify("READY=1")

    def _on_term(signum, frame):
        threading.Thread(target=httpd.shutdown, name="shutdown", daemon=True).start()

    signal.signal(signal.SIGTERM, _on_term)
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        _sd_notify("STOPPING=1")
        if TALKER.owner is not None:
            TALKER.drop(TALKER.owner)
        try:
            if tx_state()["ready"]:
                tx_unlink("Node Talker stopped")
        except Exception as exc:
            log_event(f"Could not unlink node {TX_NODE} on stop: {exc}", "warn")
        httpd.server_close()
    return 0


def launcher_write(path, code):
    atomic_write(path, code, 0o755)
    print(f"  [+] Wrote launcher {path}")


def _write_launcher():
    launcher_write(_LAUNCHER_PATH, _LAUNCHER_CODE)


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


def _systemctl(*args, timeout=120):
    try:
        return subprocess.run(["systemctl", *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(["systemctl", *args], 1, "", f"systemctl {' '.join(args)} timed out after {timeout} s")
    except OSError as exc:
        return subprocess.CompletedProcess(["systemctl", *args], 1, "", f"systemctl {' '.join(args)}: {exc}")


def _hook_node_now():
    try:
        _, stanzas = read_rpt()
    except OSError:
        return ""
    return next((s["name"] for s in stanzas if _is_ours(s["outstream"])), "")


def _restore_after_update():
    try:
        with open(RESTORE_PATH, "r", encoding="utf-8") as fh:
            rec = json.load(fh)
    except (OSError, ValueError):
        return
    _remove_quiet(RESTORE_PATH)
    if not isinstance(rec, dict):
        return
    try:
        age = time.time() - float(rec.get("time", 0))
    except (TypeError, ValueError):
        return
    if not 0 <= age <= RESTORE_MAX_AGE_SEC:
        print(f"  [i] Ignored {RESTORE_PATH}: older than {RESTORE_MAX_AGE_SEC // 60} minutes")
        return
    print(f"  [i] The uninstall {int(age)} s ago changed rpt.conf (an update); putting its Node Talker lines back")
    put_back = False
    try:
        node = _norm_node(rec.get("hook_node") or "")
        if node:
            r = hook_enable(node)
            print(f"  [+] Put back the audio feed from node {node}" if r.get("ok") else f"  [!] Audio feed from node {node}: {r.get('error')}")
            put_back = put_back or bool(r.get("changed"))
        if rec.get("tx") is True:
            r = tx_enable()
            print(f"  [+] Put back transmit node {TX_NODE}" if r.get("ok") else f"  [!] Transmit node {TX_NODE}: {r.get('error')}")
            put_back = put_back or bool(r.get("changed"))
    except OSError as exc:
        print(f"  [!] Could not put the rpt.conf lines back: {exc}")
        return
    if put_back:
        print("      Asterisk needs no restart, unless it was restarted while Node Talker was out.")


LEGACY_LINKS = ("nodelisten.conf", "nodelisten_favorites.conf", "nodelisten_favorites.json", "nodelisten_tuned.json",
                "nodelisten_restore.json", "nodelisten_tls", "nodelisten_backups")
RETIRED_FILES = ("nodetalker_favorites.json",)
LEGACY_ASIDE = ".pre-nodetalker"


def drop_retired(say=None):
    for name in LEGACY_LINKS + RETIRED_FILES:
        path = os.path.join(CONFIG_DIR, name)
        try:
            if name in LEGACY_LINKS and not os.path.islink(path):
                continue
            if name in RETIRED_FILES and (os.path.islink(path) or not os.path.isfile(path)):
                continue
            os.unlink(path)
            if say:
                say(f"  [-] Removed {path} (no longer used)")
        except OSError as exc:
            if say:
                say(f"  [!] Could not remove {path}: {exc}")


def _replace_link(path, target):
    tmp = f"{path}.{secrets.token_hex(4)}.tmp"
    os.symlink(target, tmp)
    os.replace(tmp, path)


def _legacy_unit_real():
    return os.path.isfile(LEGACY_SERVICE_PATH) and not os.path.islink(LEGACY_SERVICE_PATH)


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


SETUP_PATH = os.path.join(DATA_DIR, "nodetalker_setup.json")


def setup_pending():
    try:
        with open(SETUP_PATH, "r", encoding="utf-8") as fh:
            return bool(json.load(fh).get("pending"))
    except (OSError, ValueError, AttributeError):
        return False


def setup_mark(pending):
    _atomic_write(SETUP_PATH, json.dumps({"pending": bool(pending), "version": VERSION}) + "\n", 0o644)


def setup_plan(full=False):
    pending = setup_pending()
    if not pending and not full:
        return {"pending": False, "steps": [], "blocked": [], "node": "", "rpt": RPT_CONF}
    main = main_node()
    steps, blocked = [], []
    if not main:
        blocked.append("Pick the node on the Node card first.")
    else:
        tx = tx_state(main)
        if tx.get("defined") and not tx.get("ours"):
            blocked.append(f"rpt.conf already has a node {TX_NODE} that Node Talker didn't add. Remove it or pick another node.")
        elif tx.get("recorder"):
            steps.append({"id": "tx", "text": f"Take over node {TX_NODE} in rpt.conf from Node Recorder. It keeps recording from this node."})
        elif not tx.get("ready"):
            steps.append({"id": "tx", "text": f"Add transmit node {TX_NODE} to rpt.conf: its own stanza, a USRP channel on "
                          f"127.0.0.1 ports {TX_USRP_LISTEN} and {TX_USRP_SEND}, and a [nodes] line. Node Talker then links it to node {main}."})
        try:
            with _rpt_lock:
                _, stanzas = read_rpt()
            target = _find_stanza(stanzas, main)
            if target is None:
                blocked.append(f"Node {main} is not in rpt.conf.")
            elif target["outstream"] and not _is_ours(target["outstream"]):
                blocked.append(f"Node {main} already has an outstreamcmd (a Broadcastify feed?). Remove that line first.")
            elif not _is_ours(target["outstream"]):
                steps.append({"id": "feed", "text": f"Send node {main}'s audio to Node Talker: one outstreamcmd line in its stanza."})
        except OSError as exc:
            blocked.append(f"Could not read rpt.conf: {exc}")
    if pending and not steps and not blocked:
        setup_mark(False)
        pending = False
    return {"pending": pending, "steps": steps, "blocked": blocked, "node": main or "", "rpt": RPT_CONF}


def setup_apply():
    plan = setup_plan(full=True)
    if plan["blocked"]:
        return {"ok": False, "error": " ".join(plan["blocked"])}
    ids = {s["id"] for s in plan["steps"]}
    msgs = []
    if "tx" in ids:
        r = tx_enable()
        if not r.get("ok"):
            return r
        msgs.append(r.get("message", ""))
    if "feed" in ids:
        r = hook_enable(plan["node"])
        if not r.get("ok"):
            return {"ok": False, "error": (" ".join(msgs) + " " + r.get("error", "")).strip() + " Setup is not finished."}
        msgs.append(r.get("message", ""))
    if ids:
        r = restart_asterisk()
        if not r.get("ok"):
            return {"ok": False, "error": " ".join(msgs + [r.get("error", "")]) + " Restart Asterisk by hand."}
        msgs.append(r.get("message", ""))
    setup_mark(False)
    log_event("Node Talker setup finished", "ok")
    return {"ok": True, "message": " ".join(m for m in msgs if m) or "Nothing to change."}


def install_service():
    if os.geteuid() != 0:
        print("Error: installing needs root. Run with sudo.")
        sys.exit(1)
    current = os.path.realpath(__file__)
    print(f"Installing {APP_NAME} v{VERSION}...")
    os.makedirs(INSTALL_DIR, mode=0o755, exist_ok=True)
    os.chmod(INSTALL_DIR, 0o755)
    dest = os.path.join(INSTALL_DIR, os.path.basename(current))
    if current != dest:
        tmp = f"{dest}.{secrets.token_hex(4)}.tmp"
        shutil.copy2(current, tmp)
        os.chmod(tmp, 0o755)
        os.replace(tmp, dest)
        print(f"  [+] Copied {os.path.basename(current)} -> {dest}")
    os.chmod(dest, 0o755)
    _replace_link(INSTALL_BIN_PATH, dest)
    print(f"  [+] Symlinked {INSTALL_BIN_PATH} -> {dest}")
    _write_launcher()
    drop_retired(print)
    if not os.path.exists(CONFIG_PATH):
        save_config(dict(DEFAULT_CONFIG))
        print(f"  [+] Wrote {CONFIG_PATH}")
    load_config()
    save_config(dict(_config))
    fav_doc()
    if not os.path.exists(FAV_CONF_PATH):
        _write_fav_doc([], [], {})
        print(f"  [+] Wrote {FAV_CONF_PATH}")
    _print_digital()
    if not os.path.exists(SETUP_PATH):
        setup_mark(True)
        print("  [i] Node Talker will ask to set up the transmit node and receive feed on first open (rpt.conf is backed up first).")
    legacy = _legacy_unit_real()
    aside = LEGACY_SERVICE_PATH + LEGACY_ASIDE
    if legacy:
        _systemctl("disable", "--now", LEGACY_SERVICE)
        os.replace(LEGACY_SERVICE_PATH, aside)
        print(f"  [-] Stopped Node Listen ({LEGACY_SERVICE}); its unit is kept as {aside} until {SERVICE_NAME} runs")
    run_path, bin_undo = INSTALL_BIN_PATH, None
    if legacy_bin_ours():
        if os.path.islink(LEGACY_BIN_PATH):
            bin_undo = ("link", os.readlink(LEGACY_BIN_PATH))
        elif os.path.lexists(LEGACY_BIN_PATH):
            os.replace(LEGACY_BIN_PATH, LEGACY_BIN_PATH + LEGACY_ASIDE)
            bin_undo = ("file", LEGACY_BIN_PATH + LEGACY_ASIDE)
        else:
            bin_undo = ("none", "")
        _replace_link(LEGACY_BIN_PATH, INSTALL_BIN_PATH)
        run_path = LEGACY_BIN_PATH
        print(f"  [+] Symlinked {LEGACY_BIN_PATH} -> {INSTALL_BIN_PATH} (rpt.conf and older tools use this name)")
    _restore_after_update()
    _atomic_write(SYSTEMD_SERVICE_PATH, service_content(run_path), 0o644)
    print(f"  [+] Wrote {SYSTEMD_SERVICE_PATH}")
    mark, msg = open_firewall_port(_cfg_get("port"))
    print(f"  [{mark}] {msg}")
    
    for args in (("daemon-reload",), ("enable", SERVICE_NAME)):
        r = _systemctl(*args)
        if r.returncode != 0:
            print(f"  [!] systemctl {' '.join(args)} failed: {(r.stderr or r.stdout).strip()}")
    r = _systemctl("restart", SERVICE_NAME)
    if r.returncode != 0:
        print(f"  [!] systemctl restart failed: {(r.stderr or r.stdout).strip()}")
        if bin_undo is not None:
            kind, what = bin_undo
            if kind == "link":
                _replace_link(LEGACY_BIN_PATH, what)
            elif kind == "file":
                os.replace(what, LEGACY_BIN_PATH)
            else:
                _remove_quiet(LEGACY_BIN_PATH)
        if legacy:
            _systemctl("disable", SERVICE_NAME)
            _remove_quiet(SYSTEMD_SERVICE_PATH)
            os.replace(aside, LEGACY_SERVICE_PATH)
            _systemctl("daemon-reload")
            r2 = _systemctl("enable", "--now", LEGACY_SERVICE)
            print(f"  [!] Put Node Listen back ({LEGACY_SERVICE}" + (" running)" if r2.returncode == 0 else ", but it did not start)"))
        else:
            print(f"      The previous version (if any) is still in {INSTALL_DIR}")
        sys.exit(1)
    print(f"  [+] {SERVICE_NAME} enabled and started (also answers to {LEGACY_SERVICE})")
    if bin_undo is not None and bin_undo[0] == "file":
        _remove_quiet(bin_undo[1])
    if legacy:
        _remove_quiet(aside)
    if os.path.isdir(LEGACY_INSTALL_DIR) and not os.path.islink(LEGACY_INSTALL_DIR):
        shutil.rmtree(LEGACY_INSTALL_DIR, ignore_errors=True)
        print(f"  [-] Removed Node Listen's {LEGACY_INSTALL_DIR}")
    for name in os.listdir(INSTALL_DIR):
        old = os.path.join(INSTALL_DIR, name)
        if old != dest and name.endswith(".py") and os.path.isfile(old) and not os.path.islink(old):
            os.remove(old)
            print(f"  [-] Removed the previous version {old}")
    print(f"Open https://<pi-address>:{_cfg_get('port')} , log in, and pick the node on the Node card.")


def _print_digital():
    b = bridge_nodes(0)
    found = [name for name, ok in (("dvswitch.sh", dvs_path()), ("Analog_Bridge", os.path.isfile(AB_INI)),
                                   ("USRP2M17", _m17_present()), ("M17Hosts.json", os.path.isfile(M17_HOSTS))) if ok]
    print(f"  [i] Digital: found {', '.join(found) or 'nothing'}; bridge nodes: digital {b['digital'] or 'none'}, "
          f"M17 {b['m17'] or 'none'}")
    if not dvs_path():
        print("      DMR, STFU, YSF, P25, NXDN and D-STAR favorites need DVSwitch (dvswitch.sh).")


def uninstall_service():
    if os.geteuid() != 0:
        print("Error: uninstalling needs root. Run with sudo.")
        sys.exit(1)
    print(f"Removing {APP_NAME}...")
    load_config()
    try:
        hook_node = _hook_node_now()
        r = hook_disable()
        if r.get("changed"):
            print(f"  [-] Removed the outstreamcmd line from {RPT_CONF} (backup {r.get('backup')})")
        r2 = tx_disable()
        if r2.get("changed"):
            print(f"  [-] Removed transmit node {TX_NODE} from {RPT_CONF} (backup {r2.get('backup')})")
        if r.get("changed") or r2.get("changed"):
            print("      Restart Asterisk to apply: systemctl restart asterisk")
            rec = {"time": time.time(), "version": VERSION,
                   "hook_node": hook_node if r.get("changed") else "", "tx": bool(r2.get("changed"))}
            try:
                _atomic_write(RESTORE_PATH, json.dumps(rec) + "\n", mode=0o600)
                print(f"      An install within {RESTORE_MAX_AGE_SEC // 60} minutes (an update) puts these back.")
            except OSError as exc:
                print(f"  [!] Could not write {RESTORE_PATH}: {exc}")
    except OSError as exc:
        print(f"  [!] Could not check {RPT_CONF}: {exc}")
    _systemctl("disable", "--now", SERVICE_NAME)
    legacy_ours = (os.path.islink(LEGACY_BIN_PATH) and os.path.realpath(LEGACY_BIN_PATH).startswith(
        (os.path.realpath(INSTALL_DIR) + os.sep, os.path.realpath(INSTALL_BIN_PATH)))) or \
        (os.path.isfile(LEGACY_BIN_PATH) and not os.path.islink(LEGACY_BIN_PATH) and legacy_bin_ours())
    gone = [SYSTEMD_SERVICE_PATH, INSTALL_BIN_PATH] + ([LEGACY_BIN_PATH] if legacy_ours else [])
    if os.path.islink(LEGACY_SERVICE_PATH) and os.path.basename(os.readlink(LEGACY_SERVICE_PATH)) == SERVICE_NAME:
        gone.append(LEGACY_SERVICE_PATH)
    for p in gone:
        if os.path.lexists(p):
            os.remove(p)
            print(f"  [-] Removed {p}")
    _systemctl("daemon-reload")
    if os.path.isdir(INSTALL_DIR):
        shutil.rmtree(INSTALL_DIR, ignore_errors=True)
        print(f"  [-] Removed {INSTALL_DIR}")
    _remove_launcher_if_unused()
    print(f"  Settings kept in {CONFIG_PATH}, {FAV_CONF_PATH} and {BACKUP_DIR}")
    cp = configparser.ConfigParser()
    cp.read(CONFIG_PATH)
    sec = CONFIG_SECTION
    mark, msg = close_firewall_port(cp.getint(sec, "port", fallback=DEFAULT_CONFIG["port"]))
    print(f"  [{mark}] {msg}")


def _move_files():
    if os.geteuid() != 0 or DATA_DIR == CONFIG_DIR:
        return
    drop_retired()
    try:
        os.makedirs(DATA_DIR, mode=0o700, exist_ok=True)
    except OSError:
        return
    move_dir(os.path.join(CONFIG_DIR, "nodetalker_backups"), BACKUP_DIR, 0o700)
    for path in (RESTORE_PATH, KERCHUNK_LOG_PATH, TUNED_PATH, BALANCE_PATH, SETUP_PATH):
        move_file(os.path.join(CONFIG_DIR, os.path.basename(path)), path, link=True)


def main():
    parser = argparse.ArgumentParser(description=f"{APP_NAME} v{VERSION}: an ASL node's audio in the browser")
    parser.add_argument("--install", action="store_true", help="Install as a systemd service & start")
    parser.add_argument("--uninstall", action="store_true", help="Stop & remove the systemd service")
    parser.add_argument("--feed", type=int, metavar="UDP_PORT",
                        help="Read node audio on stdin and send it to 127.0.0.1:UDP_PORT (run by Asterisk's outstreamcmd)")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION} ({DATE_STR})")
    args = parser.parse_args()
    if args.feed is not None:
        return run_feed(args.feed)
    _move_files()
    if args.install:
        install_service()
        return 0
    if args.uninstall:
        uninstall_service()
        return 0
    return run_server()


if __name__ == "__main__":
    sys.exit(main())
