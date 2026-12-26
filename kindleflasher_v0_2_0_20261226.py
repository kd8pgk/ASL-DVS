#!/usr/bin/env python3
# -*- coding: utf-8 -*-
VERSION = "0.2.0"

import argparse
import atexit
import base64
import gzip
import hashlib
import hmac
import http.client
import io
import ipaddress
import json
import os
import re
import secrets
import select
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import fcntl
    import pty
    import termios
except ImportError:
    fcntl = pty = termios = None

APP_NAME = "KindleFlasher"
DEFAULT_PORT = 5556
BIND_HOST = "127.0.0.1"
_SESSION_COOKIE_NAME = "kindleflasher_session"
SESS_TIER = "strict"
SESS_STORE = {}
SESS_LOCK = threading.Lock()
LOCK_STATE = {}
AUTH_ACCOUNT = "root"
CSP = ("default-src 'self'; font-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
MAX_JSON = 64 * 1024
USER_AGENT = "KindleFlasher/" + VERSION
WINDOWS = os.name == "nt"
ACCESS = {"code": ""}
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def is_admin():
    if WINDOWS:
        try:
            import ctypes
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (OSError, AttributeError):
            return False
    return os.geteuid() == 0


def _data_dir():
    env = os.environ.get("KINDLEFLASHER_DIR")
    if env:
        return env
    if WINDOWS:
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "KindleFlasher")
    if is_admin():
        return "/var/lib/kindleflasher"
    return os.path.join(os.path.expanduser("~"), ".local", "share", "kindleflasher")


DATA_DIR = _data_dir()
LIB_DIR = os.path.join(DATA_DIR, "files")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
REPORT_DIR = os.path.join(DATA_DIR, "reports")
KEY_DIR = os.path.join(DATA_DIR, "keys")
LIB_INDEX = os.path.join(LIB_DIR, "index.json")
KEY_FILE = os.path.join(KEY_DIR, "kindle_ecdsa")
STATE_FILE = os.path.join(DATA_DIR, "state.json")

MR_BASE = os.environ.get("KINDLEFLASHER_MR_BASE", "https://www.mobileread.com/forums/").rstrip("/") + "/"
ALLOWED_SUFFIXES = ("mobileread.com",)
OVERRIDE_HOSTS = set()
if os.environ.get("KINDLEFLASHER_MR_BASE"):
    OVERRIDE_HOSTS.add(urllib.parse.urlsplit(MR_BASE).hostname or "")
OVERRIDE_HOSTS.discard("")
EXTRA_NICS = {n for n in os.environ.get("KINDLEFLASHER_EXTRA_NICS", "").split(",") if n}
EXTRA_DRIVES = [d for d in os.environ.get("KINDLEFLASHER_EXTRA_DRIVES", "").split(",") if d]
MAX_FW_DOWNLOAD = 64 * 1024 * 1024
WAIT_NET_SEC = 180
STALL_SEC = 90
POLL_SEC = 2
NET_KEEP_SEC = 6 * 3600
NET_BUSY_SEC = 900

MODEL = {
    "title": "Kindle Keyboard (3rd generation), Wi-Fi only, D00901",
    "code": 8,
    "prefix": "B008",
    "host_mac": "ee:49:00:00:00:00",
    "host_ip": "192.168.2.1",
    "kindle_ip": "192.168.2.2",
    "alt_host_ip": "192.168.115.1",
    "alt_kindle_ip": "192.168.115.2",
    "disk": "mmcblk0",
    "store_part": 4,
}
PARTIAL = ".incomplete"
LAST_VERSION = (3, 4, 3)
FIRST_JB_VERSION = (3, 3)
UPDATE_ORDER = ("3.1", "3.3", "3.4", "3.4.2", "3.4.3")
DEVICE_NAMES = {1: "Kindle 1", 2: "Kindle 2 (US)", 3: "Kindle 2 (international)", 4: "Kindle DX (US)", 5: "Kindle DX (international)",
                6: "Kindle Keyboard 3G (B006)", 8: "Kindle Keyboard Wi-Fi (B008)", 9: "Kindle DX Graphite",
                10: "Kindle Keyboard 3G (B00A)", 14: "Kindle 4 (B00E)"}
FW_NAME_RE = re.compile(r"^update_kindle_(3(?:\.\d+){1,3})_b008\.bin$", re.I)
PACKAGES = {
    "jailbreak": {
        "title": "Jailbreak 0.13.N",
        "url": MR_BASE + "attachment.php?attachmentid=141327&d=1440341398",
        "zip": "kindle-jailbreak-0.13.N.zip",
        "zip_sha256": "9a569e5e514bc8ce05f15ccf5bcc31e852be18446ce0ca8f06fdff529dd4df0a",
        "file": "Update_jailbreak_0.13.N_k3w_install.bin",
        "sha256": "d69d012be0bd85b9b20f3067e00f9610daaf7b0f247cec4edb346df5323b6161",
    },
    "usbnet": {
        "title": "USBNetwork 0.57.N",
        "url": MR_BASE + "attachment.php?attachmentid=141340&d=1440341473",
        "zip": "kindle-usbnetwork-0.57.N-k3.zip",
        "zip_sha256": "7d210bc416193bf1ee0c45a59a133d78ac9b0b257dc3d1533ecd9e4ab17649f6",
        "file": "Update_usbnetwork_0.57.N_k3w_install.bin",
        "sha256": "eb2d808b6bbc38b3ac737feba9bcaf112bd34491cb464a2f16e189c0ac1bf529",
    },
}

STEP_DEFS = [
    {"id": "preflight", "title": "Check this PC"},
    {"id": "kindle", "title": "Find the Kindle"},
    {"id": "files", "title": "Copy your files"},
    {"id": "firmware", "title": "Update to 3.4.3"},
    {"id": "jailbreak", "title": "Jailbreak"},
    {"id": "usbnet", "title": "Install USB network"},
    {"id": "connect", "title": "Connect over USB"},
    {"id": "inside", "title": "Look inside"},
    {"id": "backup", "title": "System backup"},
    {"id": "finish", "title": "Disconnect"},
    {"id": "report", "title": "Report"},
]
STEP_IDS = [s["id"] for s in STEP_DEFS]
KEEP_LATER = ("preflight", "kindle", "files", "connect")

STATE_LOCK = threading.RLock()
STATE = {}
JOB_LOCK = threading.Lock()
JOB = {"id": 0, "step": "", "kind": "", "state": "idle", "log": [], "progress": None, "status": "", "started": 0.0, "ended": 0.0}
CANCEL = threading.Event()
NET_TIMER = {"timer": None}
SAVED_KEYS = ("placed", "files", "usbnet", "inside", "backup", "report")


def now():
    return time.time()


def fresh_state():
    return {
        "settings": {"drive": "", "nic": "", "prefix": "", "version": "", "jb_ok": False, "unverified_ok": False, "with_store": False},
        "steps": {s["id"]: {"state": "todo", "tests": [], "at": 0.0, "secs": 0.0} for s in STEP_DEFS},
        "placed": {},
        "files": {},
        "usbnet": {},
        "net": {},
        "inside": {},
        "backup": {},
        "report": {},
    }


def state_reset():
    with STATE_LOCK:
        STATE.clear()
        STATE.update(fresh_state())


def state_save():
    with STATE_LOCK:
        snap = {k: STATE[k] for k in ("settings", "steps") + SAVED_KEYS}
        text = json.dumps(snap, indent=1, sort_keys=True)
    try:
        ensure_dirs()
        save_file(STATE_FILE, text)
    except OSError as exc:
        flog("could not save the progress: %s" % exc)


def state_load():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as fh:
            return state_take(json.load(fh))
    except OSError:
        return False
    except (ValueError, TypeError, AttributeError):
        try:
            os.replace(STATE_FILE, STATE_FILE + ".damaged")
        except OSError:
            pass
        flog("the saved progress was damaged; it was set aside and the steps start again")
        return False


def state_take(snap):
    if not isinstance(snap, dict):
        raise ValueError("not a saved state")
    fresh = fresh_state()
    old = snap.get("settings") if isinstance(snap.get("settings"), dict) else {}
    for key, val in fresh["settings"].items():
        if type(old.get(key)) is type(val):
            fresh["settings"][key] = old[key]
    steps = snap.get("steps") if isinstance(snap.get("steps"), dict) else {}
    for sid, rec in fresh["steps"].items():
        got = steps.get(sid)
        if isinstance(got, dict) and got.get("state") in ("pass", "fail", "skip") and isinstance(got.get("tests"), list):
            rec.update(state=got["state"], tests=[t for t in got["tests"] if isinstance(t, dict) and {"name", "level", "detail"} <= set(t)],
                       at=float(got.get("at") or 0), secs=float(got.get("secs") or 0))
    for sid in ("connect", "inside"):
        if fresh["steps"][sid]["state"] == "pass" and fresh["steps"]["backup"]["state"] != "pass":
            fresh["steps"][sid].update(state="todo", tests=[])
    for key in SAVED_KEYS:
        if isinstance(snap.get(key), dict) and all(isinstance(snap[key].get(k, ""), str) for k in ("folder", "host", "kindle", "txt", "name", "kind", "version")):
            fresh[key] = snap[key]
    if fresh["usbnet"] and not link_ok(fresh["usbnet"].get("host", ""), fresh["usbnet"].get("kindle", "")):
        fresh["usbnet"] = {}
    with STATE_LOCK:
        STATE.clear()
        STATE.update(fresh)
    return True


def popen_kw():
    return {"creationflags": 0x08000000} if WINDOWS else {}


LOG_LOCK = threading.Lock()
LOG = {"seq": 0, "lines": [], "max": 5000, "file_max": 2 * 1024 * 1024}


def log_redact(text):
    return re.sub(r"\b(B0[0-9A-F]{2})[0-9A-Z]{12}\b", r"\1************", str(text)).replace("\r", "")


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


def flog(text):
    line = "%s  %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), log_redact(text))
    with LOG_LOCK:
        LOG["seq"] += 1
        LOG["lines"].append((LOG["seq"], line))
        if len(LOG["lines"]) > LOG["max"]:
            del LOG["lines"][: len(LOG["lines"]) - LOG["max"]]
        try:
            path = os.path.join(DATA_DIR, "kindleflasher.log")
            if os.path.isfile(path) and os.path.getsize(path) > LOG["file_max"]:
                os.replace(path, path + ".1")
            fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except (OSError, NameError):
            pass


def log_wanted():
    try:
        return JOB.get("state") == "running"
    except NameError:
        return False


def run(argv, timeout=20, env=None, inp=None):
    t0 = time.time()
    try:
        p = subprocess.run(argv, input=inp, capture_output=True, timeout=timeout, env=env, **popen_kw())
    except FileNotFoundError:
        rc, out = 127, "not found: " + str(argv[0])
    except subprocess.TimeoutExpired:
        rc, out = 124, "timed out after %d s" % timeout
    except OSError as exc:
        rc, out = 126, str(exc)
    else:
        rc, out = p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")
    quiet = rc == 0 and [str(a) for a in argv[:2]] in (["ip", "-j"], ["ssh", "-V"])
    if (log_wanted() and not quiet) or rc != 0:
        tail = " | ".join(x.strip() for x in out.strip().splitlines()[-4:] if x.strip())
        flog("$ %s  -> rc %d in %.1f s%s" % (" ".join(str(a) for a in argv)[:400], rc, time.time() - t0,
                                              (": " + tail[:400]) if tail else ""))
    return rc, out


def have(cmd):
    return shutil.which(cmd) is not None


def ps_json(script, timeout=25):
    argv = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
            "& {" + script + "} | ConvertTo-Json -Depth 4 -Compress"]
    try:
        p = subprocess.run(argv, capture_output=True, timeout=timeout, **popen_kw())
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = p.stdout.decode("utf-8", "replace").strip()
    if p.returncode != 0 or not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def ps_run(script, timeout=40):
    return run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script], timeout)


def save_file(path, data):
    if not WINDOWS:
        return atomic_write(path, data)
    if isinstance(data, str):
        data = data.encode("utf-8")
    tmp = "%s.%s.tmp" % (path, secrets.token_hex(4))
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)
    return True


def jlog(text):
    flog("[%s] %s" % (JOB.get("step") or JOB.get("kind") or "-", text))
    with STATE_LOCK:
        JOB["log"].append("%s  %s" % (time.strftime("%H:%M:%S"), text))
        if len(JOB["log"]) > 600:
            del JOB["log"][:100]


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


def jstatus(text, pct):
    with STATE_LOCK:
        JOB["status"] = text
    if pct is not None:
        jprogress(pct, 100)


def japt(argv, env):
    out = []

    def line(text):
        out.append(text)
        jlog(text[:200])

    rc = stream_job(argv, line, jstatus, 900, env)
    return rc, "\n".join(out)


def jprogress(done, total):
    JOB["progress"] = {"done": int(done), "total": int(total)}


def sha256_file(path, step=None):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
            if step:
                step(len(chunk))
    return h.hexdigest()


def tadd(tests, name, ok, detail=""):
    level = "warn" if ok is None else ("pass" if ok else "fail")
    detail = log_redact(detail)
    tests.append({"name": name, "level": level, "detail": detail[:600]})
    jlog("%s: %s%s" % (level.upper(), name, (" - " + detail[:200]) if detail else ""))
    return ok is not False


def ensure_dirs():
    for d in (DATA_DIR, LIB_DIR, BACKUP_DIR, REPORT_DIR, KEY_DIR):
        os.makedirs(d, mode=0o700, exist_ok=True)


def valid_nic(name):
    if WINDOWS:
        return bool(re.match(r"^\w[\w .()#-]{0,63}$", name or ""))
    return bool(re.match(r"^[A-Za-z0-9_.:-]{1,15}$", name or ""))


def ip_json(*args):
    rc, out = run(["ip", "-j"] + list(args), 8)
    if rc != 0:
        return []
    try:
        data = json.loads(out)
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def read_sys(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def default_routes():
    out = {}
    for r in ip_json("route", "show", "default"):
        out.setdefault(r.get("dev", ""), []).append(r.get("gateway", ""))
    return out


WIN_NICS = {"t": 0.0, "list": []}
WIN_NIC_SCRIPT = (
    "$a=@(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | Select-Object Name,InterfaceDescription,ifIndex,"
    "@{n='Status';e={[string]$_.Status}},MacAddress,MediaType,PhysicalMediaType);"
    "$i=@(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object InterfaceIndex,IPAddress,PrefixLength);"
    "$r=@(Get-NetRoute -AddressFamily IPv4 -DestinationPrefix 0.0.0.0/0 -ErrorAction SilentlyContinue | Select-Object InterfaceIndex,NextHop);"
    "$d=@(Get-NetIPInterface -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object InterfaceIndex,@{n='Dhcp';e={[string]$_.Dhcp}});"
    "@{a=$a;i=$i;r=$r;d=$d}")


def win_rows(data, key):
    v = (data or {}).get(key) or []
    return [x for x in (v if isinstance(v, list) else [v]) if isinstance(x, dict)]


def win_parse_nics(data):
    out = []
    for a in win_rows(data, "a"):
        try:
            idx = int(a.get("ifIndex") or 0)
        except (TypeError, ValueError):
            continue
        name = str(a.get("Name") or "")
        if not idx or not valid_nic(name):
            continue
        media = " ".join(str(a.get(k) or "") for k in ("MediaType", "PhysicalMediaType", "InterfaceDescription"))
        addrs = []
        for x in win_rows(data, "i"):
            ip = str(x.get("IPAddress") or "")
            if str(x.get("InterfaceIndex")) == str(idx) and ip and not ip.startswith("169.254."):
                addrs.append("%s/%s" % (ip, x.get("PrefixLength")))
        routes = [r for r in win_rows(data, "r") if str(r.get("InterfaceIndex")) == str(idx)]
        gws = []
        for r in routes:
            g = str(r.get("NextHop") or "")
            if g and g != "0.0.0.0" and g not in gws:
                gws.append(g)
        dhcp = any(str(d.get("InterfaceIndex")) == str(idx) and str(d.get("Dhcp")) == "Enabled" for d in win_rows(data, "d"))
        out.append({
            "name": name,
            "index": idx,
            "wireless": bool(re.search(r"802\.11|wireless|wi-?fi|wlan", media, re.I)),
            "carrier": str(a.get("Status") or "") == "Up",
            "state": str(a.get("Status") or ""),
            "mac": str(a.get("MacAddress") or "").replace("-", ":").lower(),
            "addrs": addrs,
            "default_route": bool(routes),
            "gateways": gws,
            "dhcp": dhcp,
        })
    return out


def win_nic_list(fresh=False):
    with STATE_LOCK:
        if not fresh and now() - WIN_NICS["t"] < 3:
            return json.loads(json.dumps(WIN_NICS["list"]))
    found = win_parse_nics(ps_json(WIN_NIC_SCRIPT))
    with STATE_LOCK:
        WIN_NICS.update(t=now(), list=found)
    return json.loads(json.dumps(found))


def nic_source(nic, ip):
    n = nic_info(nic)
    if not n or not n["addrs"]:
        return ""
    try:
        target = ipaddress.ip_address(ip)
        for a in n["addrs"]:
            if target in ipaddress.ip_interface(a).network:
                return a.split("/")[0]
    except ValueError:
        pass
    return n["addrs"][0].split("/")[0]


def addr_add(nic, cidr, metric=1024):
    try:
        iface = ipaddress.ip_interface(cidr)
    except ValueError:
        return False, "bad address", {}
    if not WINDOWS:
        rc, out = run(["ip", "addr", "add", cidr, "dev", nic, "metric", str(metric)], 8)
        return rc == 0, out, {}
    n = nic_info(nic)
    if not n:
        return False, "no port named %s" % nic, {}
    idx = int(n["index"])
    script = ""
    if n.get("dhcp"):
        script += "Set-NetIPInterface -InterfaceIndex %d -AddressFamily IPv4 -Dhcp Disabled -ErrorAction Stop; " % idx
    script += ("New-NetIPAddress -InterfaceIndex %d -IPAddress %s -PrefixLength %d -PolicyStore ActiveStore -ErrorAction Stop | Out-Null"
               % (idx, iface.ip, iface.network.prefixlen))
    rc, out = ps_run(script, 40)
    WIN_NICS["t"] = 0.0
    if rc != 0 and n.get("dhcp"):
        ps_run("Set-NetIPInterface -InterfaceIndex %d -AddressFamily IPv4 -Dhcp Enabled" % idx, 30)
    return rc == 0, out, {"index": idx, "dhcp_was_on": bool(n.get("dhcp"))}


def addr_del(nic, cidr, rec=None):
    rec = rec or {}
    try:
        iface = ipaddress.ip_interface(cidr)
    except ValueError:
        return False, "bad address"
    if not WINDOWS:
        rc, out = run(["ip", "addr", "del", cidr, "dev", nic], 8)
        return rc == 0 or "Cannot assign" in out or "Address not found" in out, out
    idx = rec.get("index") or (nic_info(nic) or {}).get("index")
    if not idx:
        return False, "no port named %s" % nic
    script = ("Remove-NetIPAddress -InterfaceIndex %d -IPAddress %s -Confirm:$false -ErrorAction SilentlyContinue; "
              % (int(idx), iface.ip))
    if rec.get("dhcp_was_on"):
        script += "Set-NetIPInterface -InterfaceIndex %d -AddressFamily IPv4 -Dhcp Enabled -ErrorAction Stop" % int(idx)
    rc, out = ps_run(script, 40)
    WIN_NICS["t"] = 0.0
    return rc == 0, out


def nic_list():
    if WINDOWS:
        return win_nic_list()
    out = []
    defaults = default_routes()
    for a in ip_json("addr"):
        name = a.get("ifname", "")
        if name == "lo" or not valid_nic(name) or a.get("link_type") != "ether":
            continue
        if os.path.exists("/sys/devices/virtual/net/" + name) and name not in EXTRA_NICS:
            continue
        base = "/sys/class/net/" + name
        addrs = ["%s/%s" % (i.get("local"), i.get("prefixlen")) for i in a.get("addr_info", []) if i.get("family") == "inet"]
        out.append({
            "name": name,
            "wireless": os.path.isdir(base + "/wireless") or os.path.isdir(base + "/phy80211"),
            "carrier": read_sys(base + "/carrier") == "1",
            "state": a.get("operstate", ""),
            "mac": a.get("address", ""),
            "addrs": addrs,
            "default_route": name in defaults,
            "gateways": [g for g in defaults.get(name, []) if g],
        })
    return out


def nic_info(name):
    for n in nic_list():
        if n["name"] == name:
            return n
    return None


def probe_nic(nic=None):
    if nic is None:
        with STATE_LOCK:
            nic = (STATE.get("settings") or {}).get("nic", "")
    return nic if nic and valid_nic(nic) else ""


def bound_socket(addr, timeout, nic):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        if nic and WINDOWS:
            src = nic_source(nic, addr[0])
            if src:
                sock.bind((src, 0))
        elif nic:
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, nic.encode())
            except OSError:
                pass
        sock.connect(addr)
    except OSError:
        sock.close()
        raise
    return sock


def tcp_open(ip, port, timeout=0.8, nic=None):
    try:
        bound_socket((ip, port), timeout, probe_nic(nic)).close()
        return True
    except OSError:
        return False


def net_before(nic):
    n = nic_info(nic)
    return list(n["addrs"]) if n else []


NET_PENDING = os.path.join(DATA_DIR, "network-change.json")


def net_pending_save(net):
    try:
        ensure_dirs()
        save_file(NET_PENDING, json.dumps(net))
        return True
    except OSError as exc:
        jlog("could not note the network change: %s" % exc)
        return False


def net_pending_load():
    try:
        with open(NET_PENDING, "r", encoding="utf-8") as fh:
            net = json.load(fh)
        return net if isinstance(net, dict) and net.get("added") and net.get("nic") else {}
    except (OSError, ValueError):
        return {}


def net_pending_clear():
    try:
        os.unlink(NET_PENDING)
    except OSError:
        pass


def tests_ok(tests):
    return not any(t["level"] == "fail" for t in tests)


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


_crypt = CryptCheck(lambda text: print(text, file=sys.stderr, flush=True))


def login_ok(password):
    code = ACCESS["code"]
    if code:
        typed = re.sub(r"[\s-]", "", password or "").upper().encode()
        if hmac.compare_digest(typed, code.replace("-", "").encode()):
            return True
    if WINDOWS:
        return False
    return verify_root_password(password)


def new_access_code():
    raw = "".join(secrets.choice(CODE_LETTERS) for _ in range(12))
    return "-".join(raw[i:i + 4] for i in range(0, 12, 4))


def verify_root_password(password):
    return verify_password(password, AUTH_ACCOUNT, _crypt, lambda text: print(text, file=sys.stderr, flush=True))


def auth_stamp():
    return sess_stamp(read_shadow_hash(AUTH_ACCOUNT) or "")


def lib_load():
    try:
        with open(LIB_INDEX, "r", encoding="utf-8") as fh:
            files = json.load(fh).get("files", {})
        return files if isinstance(files, dict) else {}
    except (OSError, ValueError, AttributeError):
        return {}


def lib_save(files):
    ensure_dirs()
    save_file(LIB_INDEX, json.dumps({"files": files}, indent=1, sort_keys=True))


def safe_name(name):
    return bool(re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,159}$", name or "")) and ".." not in name


def lib_path(name):
    return os.path.join(LIB_DIR, name)


def lib_list():
    rows = []
    for name, meta in sorted(lib_load().items()):
        p = lib_path(name)
        if not os.path.isfile(p):
            continue
        rows.append(dict(meta, name=name, size=os.path.getsize(p)))
    return rows


def allowed_url(url):
    p = urllib.parse.urlsplit(url)
    host = (p.hostname or "").lower()
    if host in OVERRIDE_HOSTS:
        return p.scheme in ("http", "https")
    return p.scheme == "https" and any(host == s or host.endswith("." + s) for s in ALLOWED_SUFFIXES)


class CheckedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_url(newurl):
            raise ValueError("the server redirected to a host that is not allowed")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_url(url, timeout=25):
    if not allowed_url(url):
        raise ValueError("this host is not allowed: %s" % (urllib.parse.urlsplit(url).hostname or url))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.build_opener(CheckedRedirect()).open(req, timeout=timeout)


def legacy_needed(text):
    return "no matching" in text.lower() or "unable to negotiate" in text.lower()


def cur_settings():
    with STATE_LOCK:
        return dict(STATE["settings"])


def ssh_too_old():
    rc, out = run(["ssh", "-V"], 5)
    m = re.search(r"OpenSSH_(?:for_Windows_)?(\d+)\.(\d+)", out)
    return bool(m) and (int(m.group(1)), int(m.group(2))) < (8, 4)


UNMUNGE = bytes(((b ^ 0x7A) >> 4) | (((b ^ 0x7A) << 4) & 0xFF) for b in range(256))


def ota_info(data):
    if len(data) < 128 or data[:4] != b"FC02":
        return None
    low, high, device = struct.unpack("<IIH", data[4:14])
    want = data[16:48].translate(UNMUNGE).decode("ascii", "replace").lower()
    body = data[64:].translate(UNMUNGE)
    return {"low": low, "high": high, "device": device, "gzip": body[:2] == b"\x1f\x8b",
            "md5_ok": hashlib.md5(body).hexdigest() == want}


def version_tuple(text):
    return tuple(int(x) for x in text.split("."))


def parse_version(text):
    text = str(text or "")
    ver = re.search(r"(?<![\d.])(\d(?:\.\d{1,2}){1,3})(?![\d.])", text)
    build = re.search(r"(?<!\d)(\d{8,10})(?!\d)", text)
    return (ver.group(1) if ver else ""), (int(build.group(1)) if build else 0)


def package_checks(path, name):
    tests = []
    try:
        size = os.path.getsize(path)
        if size > MAX_FW_DOWNLOAD:
            tadd(tests, "File size", False, "%d bytes is too large for a Kindle update" % size)
            return tests, {}
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as exc:
        tadd(tests, "File can be read", False, exc)
        return tests, {}
    sha = hashlib.sha256(data).hexdigest()
    info = ota_info(data)
    if not tadd(tests, "It is a Kindle 3 update file", info is not None,
                "%s, %d bytes" % (name, len(data)) if info else "the file does not start with the Kindle update mark; it may be a web page or a broken download"):
        return tests, {}
    tadd(tests, "It is for this model", info["device"] == MODEL["code"],
         "made for the %s" % DEVICE_NAMES.get(info["device"], "device code %d" % info["device"]))
    tadd(tests, "Its built-in checksum matches", info["gzip"] and info["md5_ok"],
         "the contents are whole" if info["md5_ok"] else "the file is damaged; download it again")
    kind, version = "", ""
    for key, pack in PACKAGES.items():
        if sha == pack["sha256"]:
            kind = key
        elif name == pack["file"]:
            tadd(tests, "SHA-256 matches the known %s file" % pack["title"], False, "got %s" % sha)
            return tests, {}
    if kind:
        tadd(tests, "SHA-256 matches the known %s file" % PACKAGES[kind]["title"], True, sha)
    else:
        m = FW_NAME_RE.match(name)
        if not tadd(tests, "File name is an Amazon update for B008", m is not None,
                    name if m else "%s: expected a name like Update_kindle_3.4_B008.bin, exactly as Amazon names it" % name):
            return tests, {}
        kind, version = "firmware", m.group(1)
        tadd(tests, "Hash published by Amazon", None, "none is known, so only the built-in checksum was checked; sha256 %s" % sha)
        jlog("made for builds %d to %d" % (info["low"], info["high"]))
    return tests, {"kind": kind, "version": version, "low": info["low"], "high": info["high"], "sha256": sha}


def lib_put(data, name, source, meta):
    ensure_dirs()
    tmp = os.path.join(LIB_DIR, ".dl-" + secrets.token_hex(6))
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, 0o600)
        os.replace(tmp, lib_path(name))
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    files = lib_load()
    files[name] = dict(meta, source=source, added=int(now()), verified=meta["kind"] in PACKAGES)
    lib_save(files)


def lib_add(data, name, source):
    ensure_dirs()
    tmp = os.path.join(LIB_DIR, ".in-" + secrets.token_hex(6))
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
        tests, meta = package_checks(tmp, name)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    if meta and tests_ok(tests):
        lib_put(data, name, source, meta)
        tadd(tests, "Added to the files on this PC", True, name)
    return tests


def unpack_known(data, key):
    pack = PACKAGES[key]
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        info = zf.getinfo(pack["file"])
        if info.file_size > MAX_FW_DOWNLOAD:
            raise ValueError("the file in the archive is too large")
        return zf.read(info)


def job_download(key):
    pack = PACKAGES[key]
    tests = []
    try:
        jlog("Downloading %s from MobileRead" % pack["zip"])
        data = bytearray()
        with open_url(pack["url"], 40) as resp:
            size = int(resp.headers.get("Content-Length") or 0)
            while True:
                if CANCEL.is_set():
                    raise ValueError("cancelled")
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                data += chunk
                if len(data) > MAX_FW_DOWNLOAD:
                    raise ValueError("the download is larger than %d MB" % (MAX_FW_DOWNLOAD >> 20))
                jprogress(len(data), size or len(data))
        sha = hashlib.sha256(data).hexdigest()
        tadd(tests, "Download finished", True, "%d bytes" % len(data))
        if not tadd(tests, "SHA-256 matches the known archive", sha == pack["zip_sha256"],
                    sha if sha == pack["zip_sha256"] else "got %s, expected %s" % (sha, pack["zip_sha256"])):
            return tests
        tests += lib_add(unpack_known(bytes(data), key), pack["file"], "MobileRead")
    except (ValueError, KeyError, OSError, urllib.error.URLError, http.client.HTTPException, zipfile.BadZipFile) as exc:
        tadd(tests, "Download", False, "%s. You can also download %s in your browser and use Add a file" % (exc, pack["zip"]))
    return tests


def job_import(path):
    tests = []
    real = os.path.realpath(os.path.expanduser(path))
    name = os.path.basename(real)
    if not tadd(tests, "The file is there", os.path.isfile(real), real):
        return tests
    if not tadd(tests, "File name is usable", safe_name(name), name if safe_name(name) else
                "%s: rename it to the exact name it had on the web site (no spaces or brackets)" % name):
        return tests
    size = os.path.getsize(real)
    if not tadd(tests, "File is not larger than %d MB" % (MAX_FW_DOWNLOAD >> 20), size <= MAX_FW_DOWNLOAD, "%d bytes" % size):
        return tests
    try:
        with open(real, "rb") as fh:
            data = fh.read()
        if data[:2] == b"PK":
            sha = hashlib.sha256(data).hexdigest()
            key = next((k for k, p in PACKAGES.items() if p["zip_sha256"] == sha), "")
            if not tadd(tests, "It is one of the two known archives", bool(key), PACKAGES[key]["title"] if key else
                        "unknown .zip; unpack Amazon's files first and add the .bin"):
                return tests
            data, name = unpack_known(data, key), PACKAGES[key]["file"]
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        tadd(tests, "File can be read", False, exc)
        return tests
    return tests + lib_add(data, name, "this PC")


def mounts():
    out = []
    for line in read_sys("/proc/mounts").splitlines():
        parts = line.split()
        if len(parts) >= 3:
            out.append((parts[0], re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), parts[1])))
    return out


def usb_serial(block):
    path = os.path.realpath("/sys/block/%s/device" % block)
    for _ in range(8):
        text = read_sys(os.path.join(path, "serial"))
        if text and os.path.exists(os.path.join(path, "idVendor")):
            return text
        path = os.path.dirname(path)
        if len(path) < 6:
            break
    return ""


def drives_linux():
    out = []
    try:
        blocks = sorted(os.listdir("/sys/block"))
    except OSError:
        blocks = []
    table = mounts()
    for block in blocks:
        if not re.match(r"^sd[a-z]+$", block):
            continue
        name = (read_sys("/sys/block/%s/device/vendor" % block) + " " + read_sys("/sys/block/%s/device/model" % block)).strip()
        if "kindle" not in name.lower():
            continue
        path = next((m for d, m in table if re.match(r"^/dev/%s\d*$" % block, d)), "")
        out.append({"path": path, "dev": "/dev/" + block, "serial": usb_serial(block), "name": name})
    return out


WIN_DRIVE_SCRIPT = (
    "$v=@(Get-Volume -ErrorAction SilentlyContinue | Where-Object { $_.DriveLetter -and $_.DriveType -eq 'Removable' -and "
    "$_.FileSystemLabel -eq 'Kindle' } | Select-Object @{n='L';e={[string]$_.DriveLetter}});"
    "$p=@(Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -like 'USB\\VID_1949*' } | Select-Object InstanceId);"
    "@{v=$v;p=$p}")


def drives_windows(data):
    ids = [str(x.get("InstanceId") or "").split("\\") for x in win_rows(data, "p")]
    serial = next((x[2] for x in ids if len(x) == 3 and "&" not in x[2]), "")
    return [{"path": str(x["L"])[:1] + ":\\", "dev": "", "serial": serial, "name": "Kindle"}
            for x in win_rows(data, "v") if re.match(r"^[A-Za-z]$", str(x.get("L") or ""))]


def kindle_drives():
    found = drives_windows(ps_json(WIN_DRIVE_SCRIPT)) if WINDOWS else drives_linux()
    for item in EXTRA_DRIVES:
        path, _, serial = item.partition("|")
        if os.path.isdir(path):
            found.append({"path": path, "dev": "", "serial": serial, "name": "Kindle (test)"})
    return found


def drive_view(d):
    free = 0
    try:
        free = shutil.disk_usage(d["path"]).free if d["path"] else 0
    except OSError:
        pass
    serial = d["serial"].strip().upper()
    return {"path": d["path"], "name": d["name"], "prefix": serial[:4] if re.match(r"^B0[0-9A-F]{2}", serial) else "", "free": free}


def the_drive(tests, quiet=False):
    found = kindle_drives()
    want = cur_settings()["drive"]
    if want:
        found = [d for d in found if d["path"] == want] or found
    detail = ""
    if not found:
        detail = "not found; use a USB cable that carries data and plug it into this PC. If the Kindle is in USB network mode, type ~usbNetwork on it first"
    elif len(found) > 1:
        detail = "%d Kindles are connected; leave only one" % len(found)
    elif not found[0]["path"]:
        detail = "the Kindle is connected (%s) but its drive is not open; click it once in the file manager" % found[0]["dev"]
    ok = not detail
    if not quiet:
        tadd(tests, "The Kindle's drive is open on this PC", ok, detail or found[0]["path"])
    return found[0] if ok else None


def waiting_bins(root):
    out = []
    for name in sorted(os.listdir(root)):
        low = name.lower()
        if low.endswith(".bin") or low.startswith("update.bin"):
            out.append(name)
    return out


def next_update():
    ver, build = parse_version(cur_settings()["version"])
    if not ver or not build:
        return None, "enter the version line from the Kindle's Settings page first, for example 3.3 (611680021)"
    if version_tuple(ver) >= LAST_VERSION:
        return None, "the Kindle already has the last version"
    later = [f for f in lib_list() if f.get("kind") == "firmware" and version_tuple(f["version"]) > version_tuple(ver)]
    later.sort(key=lambda f: version_tuple(f["version"]))
    fits = [f for f in later if f["low"] <= build <= f["high"]]
    if fits:
        return fits[0], ""
    todo = [v for v in UPDATE_ORDER if version_tuple(v) > version_tuple(ver)]
    if later:
        return None, "none of the files you added is made for build %d (%s); add the one for %s" % (
            build, ", ".join("%s takes builds %d to %d" % (f["version"], f["low"], f["high"]) for f in later), todo[0])
    return None, "add Update_kindle_%s_B008.bin from Amazon's page first" % todo[0]


def fsync_path(path):
    try:
        fd = os.open(path, os.O_RDWR | getattr(os, "O_BINARY", 0))
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def file_for(kind):
    if kind == "firmware":
        return next_update()
    row = next((f for f in lib_list() if f.get("kind") == kind), None)
    return row, "" if row else "get %s first, with the Download button" % PACKAGES[kind]["title"]


def job_place(kind):
    tests = []
    row, why = file_for(kind)
    if not tadd(tests, "The right file is ready", row is not None, row["name"] if row else why):
        return tests
    ver, build = parse_version(cur_settings()["version"])
    with STATE_LOCK:
        placed = dict(STATE["placed"])
    if kind == "firmware":
        if not cur_settings()["unverified_ok"]:
            tadd(tests, "You accept a file with no published hash", False, "tick the box in this step; the file came from the page you downloaded it from")
            return tests
        if placed.get("kind") == "firmware" and placed.get("build") == build and placed.get("name") != row["name"]:
            tadd(tests, "The last update is confirmed", False, "%s was copied before; install it and enter the new version first" % placed.get("name"))
            return tests
    elif not tadd(tests, "The Kindle's version can take it", bool(ver) and FIRST_JB_VERSION <= version_tuple(ver) <= LAST_VERSION, ver or "no version entered"):
        return tests
    drive = the_drive(tests)
    if not drive:
        return tests
    root = drive["path"]
    got = drive_view(drive)["prefix"]
    if got and got != MODEL["prefix"]:
        tadd(tests, "It is the right Kindle", False, "its serial number starts with %s, not %s" % (got, MODEL["prefix"]))
        return tests
    others = [n for n in waiting_bins(root) if n != row["name"]]
    if not tadd(tests, "No other update file is on the Kindle", not others,
                "" if not others else "move or delete these from the top folder of the Kindle: %s" % ", ".join(others)[:300]):
        return tests
    src, dest = lib_path(row["name"]), os.path.join(root, row["name"])
    size = os.path.getsize(src)
    free = shutil.disk_usage(root).free
    if not tadd(tests, "There is room on the Kindle", free >= size + 20 * 1024 * 1024, "%d MB free" % (free >> 20)):
        return tests
    if not tadd(tests, "The copy on this PC is still the checked one", sha256_file(src) == row["sha256"], row["sha256"]):
        return tests
    tmp = os.path.join(root, "kindleflasher.part")
    try:
        shutil.copyfile(src, tmp)
        fsync_path(tmp)
        if sha256_file(tmp) != row["sha256"]:
            raise OSError("the copy on the Kindle does not match")
        os.replace(tmp, dest)
        fsync_path(dest)
        good = sha256_file(dest) == row["sha256"]
    except OSError as exc:
        tadd(tests, "Copied to the Kindle", False, exc)
        return tests
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    tadd(tests, "Copied to the Kindle and read back", good, row["name"])
    with STATE_LOCK:
        STATE["placed"] = {"kind": kind, "name": row["name"], "build": build, "version": row.get("version", ""), "at": now()}
        if kind == "jailbreak":
            STATE["settings"]["jb_ok"] = False
    state_save()
    if tests_ok(tests):
        tests += eject_drive(drive)
        jlog("NEXT, on the Kindle: unplug the cable, press Home, Menu, Settings, Menu, Update Your Kindle.")
    return tests


def eject_drive(drive):
    tests = []
    if WINDOWS:
        tadd(tests, "Ready to unplug", None, "use Safely Remove Hardware in the taskbar, then unplug the cable")
        return tests
    os.sync()
    if not drive["dev"]:
        tadd(tests, "Ready to unplug", True, "everything is written")
        return tests
    rc, out = run(["umount", drive["path"]], 60)
    if rc != 0:
        tadd(tests, "The drive was closed", None, "%s; close any window that shows the Kindle and eject it there" % (out.strip()[:200] or "umount failed"))
        return tests
    if have("eject"):
        run(["eject", drive["dev"]], 20)
    tadd(tests, "The drive was closed", True, "you can unplug the cable")
    return tests


def job_eject():
    tests = []
    drive = the_drive(tests)
    return tests + eject_drive(drive) if drive else tests


def ssh_keygen_key():
    if os.path.isfile(KEY_FILE) and os.path.isfile(KEY_FILE + ".pub"):
        return True, "already made"
    ensure_dirs()
    for p in (KEY_FILE, KEY_FILE + ".pub"):
        if os.path.exists(p):
            os.unlink(p)
    rc, out = run(["ssh-keygen", "-q", "-t", "ecdsa", "-b", "256", "-N", "", "-C", "kindleflasher", "-f", KEY_FILE], 30)
    return rc == 0 and os.path.isfile(KEY_FILE + ".pub"), out.strip()[:200] or "made"


def conf_get(text, key):
    m = re.findall(r'^\s*%s=["\']?([^"\'\r\n#]*)' % re.escape(key), text, re.M)
    return m[-1].strip() if m else ""


def conf_set(text, key, value):
    line = "%s=%s" % (key, value)
    text = text.replace("\r\n", "\n")
    new, n = re.subn(r"^\s*%s=.*$" % re.escape(key), lambda m: line, text, flags=re.M)
    return new if n else text.rstrip("\n") + "\n" + line + "\n"


def link_ok(host, kindle):
    try:
        a, b = ipaddress.IPv4Address(host), ipaddress.IPv4Address(kindle)
    except ValueError:
        return False
    return a != b and a.is_private and b.is_private and b in ipaddress.ip_network(host + "/24", strict=False)


def replace_text(path, text):
    tmp = path + ".kf"
    data = text.encode("utf-8", "surrogateescape")
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
        fsync_path(tmp)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    fsync_path(path)
    with open(path, "rb") as fh:
        if fh.read() != data:
            raise OSError("%s does not read back as written" % os.path.basename(path))


def subnet_clash(ip, skip=""):
    net = ipaddress.ip_network(ip + "/24", strict=False)
    for n in nic_list():
        if n["name"] == skip or n["mac"].lower() == MODEL["host_mac"]:
            continue
        for a in n["addrs"]:
            try:
                if ipaddress.ip_interface(a).network.overlaps(net):
                    return "%s has %s" % (n["name"], a)
            except ValueError:
                pass
    return ""


_ASKPASS = {"dir": None}
SSH_BASE = ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
            "-o", "ConnectTimeout=30", "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=6",
            "-o", "NumberOfPasswordPrompts=1", "-o", "IdentitiesOnly=yes"]
SSH_LEGACY = ["-o", "HostKeyAlgorithms=+ssh-rsa", "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
              "-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1"]


def askpass_path():
    name = "askpass.cmd" if WINDOWS else "askpass.sh"
    if _ASKPASS["dir"] is None:
        d = tempfile.mkdtemp(prefix="kindleflasher-")
        p = os.path.join(d, name)
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write("@echo.\r\n" if WINDOWS else "#!/bin/sh\necho\n")
        os.chmod(p, 0o700)
        _ASKPASS["dir"] = d
        atexit.register(shutil.rmtree, d, True)
    return os.path.join(_ASKPASS["dir"], name)


def ssh_argv(command, key_only=False, legacy=False):
    with STATE_LOCK:
        host = STATE["net"].get("kindle") or MODEL["kindle_ip"]
    base = [x.replace("/dev/null", "NUL") for x in SSH_BASE] if WINDOWS else list(SSH_BASE)
    how = "publickey" if key_only else "publickey,password,keyboard-interactive"
    return ["ssh"] + base + (SSH_LEGACY if legacy else []) + ["-o", "PreferredAuthentications=" + how, "-i", KEY_FILE, "root@" + host, command]


def ssh_env():
    env = dict(os.environ)
    env["SSH_ASKPASS"] = askpass_path()
    env["SSH_ASKPASS_REQUIRE"] = "force"
    env.setdefault("DISPLAY", "kindleflasher:0")
    return env


def ssh_run(command, timeout=60, key_only=False):
    out = err = ""
    for legacy in (False, True):
        try:
            p = subprocess.run(ssh_argv(command, key_only, legacy), capture_output=True, timeout=timeout, env=ssh_env(),
                               stdin=subprocess.DEVNULL, **popen_kw())
        except FileNotFoundError:
            return 127, "", "ssh not found"
        except subprocess.TimeoutExpired:
            return 124, "", "no answer in %d s" % timeout
        out, err = p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
        if p.returncode != 255 or not legacy_needed(err):
            flog("$ ssh kindle: %s  -> rc %d%s" % (command.replace("\n", "; ")[:200], p.returncode, (": " + err.strip()[:200]) if err.strip() else ""))
            if p.returncode != 255:
                SSH_MODE["legacy"] = legacy
            return p.returncode, out, err
    return 255, out, err


SSH_MODE = {"legacy": False}


def ssh_to_file(command, path, size, done, total):
    err_file = tempfile.TemporaryFile()
    h = hashlib.md5()
    sha = hashlib.sha256()
    got = 0
    why = ""
    proc = subprocess.Popen(ssh_argv(command, legacy=SSH_MODE["legacy"]), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err_file,
                            env=ssh_env(), **popen_kw())
    moved = [time.monotonic()]
    stop = threading.Event()

    def guard():
        while not stop.wait(1):
            if CANCEL.is_set() or time.monotonic() - moved[0] > STALL_SEC:
                proc.kill()
                return

    threading.Thread(target=guard, daemon=True).start()
    try:
        with open(path, "wb") as fh:
            os.chmod(path, 0o600)
            while True:
                chunk = proc.stdout.read(1 << 16)
                if not chunk:
                    break
                moved[0] = time.monotonic()
                got += len(chunk)
                if got > size:
                    why = "more data than expected"
                    proc.kill()
                    break
                fh.write(chunk)
                h.update(chunk)
                sha.update(chunk)
                jprogress(done + got, total)
    finally:
        stop.set()
        proc.stdout.close()
        rc = proc.wait()
    err_file.seek(0)
    err = err_file.read(2000).decode("utf-8", "replace").strip()
    err_file.close()
    if CANCEL.is_set():
        why = "cancelled"
    elif not why and got != size:
        why = "%d of %d bytes%s" % (got, size, "; the transfer stalled" if rc < 0 else (" (" + err[:160] + ")" if err else ""))
    elif not why and rc != 0:
        why = err[:200] or "ssh ended with code %d" % rc
    return why, h.hexdigest(), sha.hexdigest()


def nm_manages(nic):
    if WINDOWS or not have("nmcli"):
        return False
    rc, out = run(["nmcli", "-g", "GENERAL.STATE", "device", "show", nic], 10)
    return rc == 0 and bool(out.strip()) and "unmanaged" not in out


def port_take(net):
    if not WINDOWS:
        if net.get("unmanaged"):
            run(["nmcli", "device", "set", net["nic"], "managed", "no"], 10)
        run(["ip", "link", "set", net["nic"], "up"], 8)
    if net["added"] in net_before(net["nic"]):
        return True, ""
    ok, out, _rec = addr_add(net["nic"], net["added"])
    return ok, out.strip()[:200]


def net_restore(quick=False):
    tests = []
    term_close("the USB link was closed")
    with STATE_LOCK:
        net = dict(STATE["net"])
    t = NET_TIMER.get("timer")
    if t:
        t.cancel()
        NET_TIMER["timer"] = None
    if not net.get("added"):
        tadd(tests, "No network change to undo", True, "this PC's network settings are as they were")
        return tests
    nic = net["nic"]
    if not WINDOWS and not os.path.exists("/sys/class/net/" + nic):
        tadd(tests, "Temporary address removed", True, "the Kindle's port is gone, and the address with it")
    else:
        done, out = addr_del(nic, net["added"], net.get("rec"))
        seen = nic_info(nic) is not None
        gone = net["added"] not in net_before(nic) and (done or seen) and (done or not WINDOWS)
        tadd(tests, "Temporary address %s removed from %s" % (net["added"], nic), gone,
             "" if gone else (out.strip()[:200] or "it is still there") + "; unplug the Kindle, and press Restore this PC's network now")
        if net.get("unmanaged"):
            back = run(["nmcli", "device", "set", nic, "managed", "yes"], 10)[0] == 0
            tadd(tests, "NetworkManager has the port back", True if back else None, nic if back else "it takes it back when the Kindle is plugged in again")
    if tests_ok(tests):
        with STATE_LOCK:
            STATE["net"] = {}
        net_pending_clear()
    return tests


def net_restore_quiet():
    with STATE_LOCK:
        pending = bool(STATE.get("net", {}).get("added"))
    if pending:
        net_restore(quick=True)


def net_timer_fire():
    with JOB_LOCK:
        busy = JOB["state"] == "running"
    if busy or term_alive():
        return net_arm_timer(NET_BUSY_SEC)
    return net_restore_quiet()


def net_arm_timer(seconds=NET_KEEP_SEC):
    t = NET_TIMER.get("timer")
    if t:
        t.cancel()
    t = threading.Timer(seconds, net_timer_fire)
    t.daemon = True
    NET_TIMER["timer"] = t
    t.start()


def net_hold():
    with STATE_LOCK:
        net = dict(STATE["net"])
    if not net.get("added"):
        return False, "run Connect over USB first"
    n = nic_info(net["nic"])
    if n is None:
        return False, "the Kindle's network port is gone; plug it in, type ~usbNetwork on it if needed and run Connect over USB again"
    if net["added"] not in n["addrs"]:
        jlog("putting %s back on %s" % (net["added"], net["nic"]))
        ok, why = port_take(net)
        if not ok:
            return False, why
    return True, "%s on %s" % (net["added"], net["nic"])


TERM_LOCK = threading.Lock()
TERM = {"now": None}
TERM_KEEP = 512 * 1024
TERM_CHUNK = 128 * 1024
TERM_WAIT_SEC = 20
TERM_ALONE_SEC = 600
TERM_IDLE_SEC = 2 * 3600


def term_size(rows, cols):
    try:
        rows, cols = int(rows), int(cols)
    except (TypeError, ValueError):
        raise ValueError("bad terminal size")
    return max(5, min(rows, 200)), max(20, min(cols, 400))


def term_argv(rows, cols):
    argv = ssh_argv("", legacy=SSH_MODE["legacy"])[:-1]
    argv[1:1] = ["-tt", "-e", "none"]
    if pty is None:
        argv.append("stty rows %d cols %d 2>/dev/null; exec /bin/sh -l" % (rows, cols))
    return argv


class KindleTerm:
    def __init__(self, rows, cols):
        self.id = secrets.token_hex(8)
        self.cond = threading.Condition()
        self.write_lock = threading.Lock()
        self.buf = bytearray()
        self.base = 0
        self.alive = True
        self.code = None
        self.why = ""
        self.used = self.seen = time.monotonic()
        self.master = None
        env = dict(ssh_env(), TERM="xterm")
        argv = term_argv(rows, cols)
        if pty is None:
            self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0, env=env, **popen_kw())
        else:
            self.master, slave = pty.openpty()
            try:
                self.set_size(rows, cols)
                self.proc = subprocess.Popen(argv, stdin=slave, stdout=slave, stderr=slave, env=env, start_new_session=True)
            except OSError:
                os.close(self.master)
                raise
            finally:
                os.close(slave)
        threading.Thread(target=self.pump, daemon=True).start()
        threading.Thread(target=self.watch, daemon=True).start()

    def set_size(self, rows, cols):
        fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def take(self):
        if self.master is None:
            return os.read(self.proc.stdout.fileno(), 65536)
        while True:
            if select.select([self.master], [], [], 1)[0]:
                return os.read(self.master, 65536)
            if self.proc.poll() is not None:
                return b""

    def pump(self):
        try:
            while True:
                data = self.take()
                if not data:
                    break
                with self.cond:
                    self.buf += data
                    extra = len(self.buf) - TERM_KEEP
                    if extra > 0:
                        del self.buf[:extra]
                        self.base += extra
                    self.cond.notify_all()
        except OSError:
            pass
        try:
            code = self.proc.wait(3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            code = self.proc.wait()
        with self.cond:
            self.alive = False
            self.code = code
            if code == 255 and not self.why:
                self.why = "ssh lost the Kindle; is it awake and plugged in?"
            self.cond.notify_all()
        with self.write_lock:
            if self.master is not None:
                os.close(self.master)
                self.master = None
            else:
                self.proc.stdin.close()
                self.proc.stdout.close()
        flog("terminal closed (ssh code %s)%s" % (code, ": " + self.why if self.why else ""))

    def watch(self):
        while self.alive:
            time.sleep(2)
            t = time.monotonic()
            if t - self.seen > TERM_ALONE_SEC:
                return self.close("no page was showing it")
            if t - self.used > TERM_IDLE_SEC:
                return self.close("nothing was typed for 2 hours")
        return None

    def write(self, data):
        self.used = time.monotonic()
        with self.write_lock:
            if not self.alive:
                raise ValueError("the terminal is closed")
            try:
                while data:
                    n = os.write(self.proc.stdin.fileno() if self.master is None else self.master, data)
                    data = data[n:]
            except (OSError, ValueError):
                raise ValueError("the terminal is closed")

    def resize(self, rows, cols):
        with self.write_lock:
            if self.alive and self.master is not None:
                self.set_size(rows, cols)
                try:
                    os.kill(self.proc.pid, signal.SIGWINCH)
                except OSError:
                    pass

    def read(self, after, wait):
        end = time.monotonic() + wait
        with self.cond:
            self.seen = time.monotonic()
            while self.alive and self.base + len(self.buf) <= after:
                left = end - time.monotonic()
                if left <= 0:
                    break
                self.cond.wait(left)
            self.seen = time.monotonic()
            start = min(max(after, self.base), self.base + len(self.buf))
            data = bytes(self.buf[start - self.base:start - self.base + TERM_CHUNK])
            pos = start + len(data)
            done = not self.alive and pos >= self.base + len(self.buf)
            return {"pos": pos, "data": base64.b64encode(data).decode("ascii"), "alive": not done, "why": self.why if done else ""}

    def close(self, why):
        with self.cond:
            if not self.alive or self.why:
                return
            self.why = why
        try:
            self.proc.kill()
        except OSError:
            pass


def term_now():
    with TERM_LOCK:
        return TERM["now"]


def term_alive():
    t = term_now()
    return bool(t and t.alive)


def term_close(why):
    t = term_now()
    if t:
        t.close(why)


def term_open(rows, cols):
    rows, cols = term_size(rows, cols)
    if not have("ssh"):
        raise ValueError("ssh is not installed; run Check this PC")
    ok, why = net_hold()
    if not ok:
        raise ValueError(why)
    with TERM_LOCK:
        if TERM["now"] and TERM["now"].alive:
            TERM["now"].close("a new one was opened")
        try:
            TERM["now"] = KindleTerm(rows, cols)
        except OSError as exc:
            raise ValueError("ssh could not start: %s" % exc)
        flog("terminal opened to the Kindle")
        return TERM["now"].id


def term_get(tid):
    t = term_now()
    if t is None or not hmac.compare_digest(t.id, str(tid)):
        raise ValueError("this terminal is no longer open")
    return t


def asset(name):
    if name not in ASSET_CACHE:
        ctype, sha, b64 = _ASSET_RAW[name]
        raw = gzip.decompress(base64.b64decode("".join(b64.split())))
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError("%s failed its checksum" % name)
        ASSET_CACHE[name] = (ctype, raw)
    return ASSET_CACHE[name]


ASSET_CACHE = {}
_ASSET_RAW = {
    "xterm.js": ("application/javascript; charset=utf-8", "f0aea0f75f48559013ae6643c2479dd737d26da42d5524e6d2b70915ae6523c7", """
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
+YyIWykrSTkuQJoVJOg+hf+FRg1cmG+T61qY7sj7SSKlGJwCxj3NFbq1lcp3NzxFW2m9wQUq/QbpQif2Oq/MdZ42F3jZQv9G3FV8
0VKWNidt1TVfvc9uHMMW0aTPz2gV76swcFcovRV21m1hd0kLfOrDmprNmEEVqQnN1tZmurU1MCIjB3Rxw56FUuVhFfTDcB8ZNNvz
KNXIJINITZ/K0wPjaWg8xUbXoRd9JnwCHxhB+0GxHXeeIzPiv19zRZIwYqKUyUIzUs2PlEUzNRaEU97FAwYFfu0oIyjVcGkQO8pX
AUrpQtLPaq1sQ1ayUV+dyrB7Vkz/glwDdwt2oQ9pj/kwfWSp7HYwOTVeDX9fQM6Tl387OXt+ePzyzeufX+KF8Ou3Z+/eHx69Pvk7
PLkPWc2QnY8Hg0dwoPSV39l7Epmge3uNtlGaf5UW5CL/dneHD2/IZTK+fTm5JAcd5pnUGXbSCckvi+R6Cvy6jvBa2xnVVsrZe0/2
+j/uY3Rush/Dw96P94kT6w43BAhacqSCEmn5gaAOFGS2yfv8huk3/zS7vZ7Sj41XNJnt64tXyay8VQKR8VYZJrBgsqSZAZf2fuNq
jiYELAvuBVZVdqqkjhzNp1Frh/WGFX53+hp+d54g4GVocQDCSdNtLuSHp4+e7IgGnj7eHdTozuCfEwlBAFjAiWy4YJ7pwwUVk9B8
mojM2mhf5HhfRyzoxD2qRsjwmu9F5m50fQP4uH4f7T3+HtFZHsjw0DRT1GK9bxGhzThtfAfFrAUI4HA2o3lslVWEecgTeaqZVKBO
hxy4ZQ0hemd8QosI/cPaTaPF5IWylhTfrfw5DbAHn/qRMDnXO8N1fWZj/GVSKPMPGq4aFgq9RZiIU7wOaegA5OjtS5ozRThyNPoZ
igjY6wR1E04T1DzRb0V5OhLNmr0MVRIHfUBcD9iGBUuhY4LF6NXemRyp+MCekR6Q//B9iuP+wRIMWV0ZnG7rcXG9cWBCwNLwk7/l
7wOOoD0QTmv33LwRGSfs2WEaDTewf+u0/DuxIw15SZNtUIsZFxpOa33l6x/ruo1425AkbMnd2izm+oR3r9D8s4qqmAifEKYVEs5B
wqELTau0Lc7JcwI39roxcYy7UZzhwlfYVXa/fxAoQV/j5jTvSeDni40uMlNu5ydUuKNhOO59Oz/+Yen6e0mdZ0WPbdq4UjvWXEbo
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
/w/8/bD5DFMEAA==
"""),
    "xterm.css": ("text/css; charset=utf-8", "832f3f2c603b43ad4351ff04970150cc7a873014276db126a6065c6dd81e4872", """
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
AAA=
"""),
    "addon-fit.js": ("application/javascript; charset=utf-8", "10f3194c5f17c1786fb7d5db865c1ec8539b6736a318063fd38bdaaf7c46848f", """
H4sIAAAAAAACA5VU247TMBB95yvaIFW2SN3CYyNTcZWQ2AWxAh4QqrzxZOvFiSN7elmS/Dt20m636YJKHmJ75sycM6Oxh9mqSFGZ
gkCMtIrM9S2kGHGOdyWYbADb0lh0o9GJJzdypWHeLWyH40joLNrnPIAlZKqA0ahbmcjlvNuSHz897+xvvPPdyt4rfCWlKVoCODo2
xIHOYkIof9n+qmjlYODQKp8xWQs7AF41iQVc2aJDBCNySD61tKzT8tmaEizeEYyjxQLcRVtaFHu0XsFsOG1ojAfqtVFyMH1oSbVw
rhK+9rVAIEArXCrHFgg2V4XQHBqpXGkcEFo1mfLiq9QUDr3AFll6Bd77VuVQON9AR2iiMjKEuh4ep6pr5S7FJQGWGu3o4WjNxlHa
1Zp0yZEfx7JFaiwkPWMI5Jx3GUajnjewtN6wqWuCbGGhkGCvwK5V6u0ahCW+Qb2s4NRv2MmM9/KaRwqtQqHH0fsyTj0MNPhQPOnL
3sFK4fXhu+503A94tB+xn4d+UfJeX9Aw9Q1AljrHUtCabZTEZV33rEtQN8seoeUt6JjUlOGKOOZSa7S+Fumv+dRP9lrBJoz8zv5a
2O+BJ1Z8owppNuwG8I3JyxWCvMI7DeSsBsSGe4ODDwUSFXLsh/1bmG0SdbIjSmPHLwQuWS62ZBr/M6ZtgA+hcfGf4misuRmT++zF
I9lLIaUqbsZoSs/x7CzstUE0eStJcHcmgd1Vfh6FhiyA6djuHpQqTPbsvmcv4nabaWMsEZP+vHhl4Qoc8M8f4vXkdJJo4z/qbxaE
P6XJk8nk6cCZlU3hQpSlF/X1y0e+DT0ei/AOjf3Lwm6dT1/+Af32InrfBQAA
"""),
}


DEP_TOOLS = (("ssh", "openssh-client"), ("ssh-keygen", "openssh-client"), ("ip", "iproute2"))
APT_ALLOWED = ("openssh-client", "iproute2")


def missing_packages():
    if WINDOWS:
        return []
    out = []
    for tool, pkg in DEP_TOOLS:
        if not have(tool) and pkg not in out:
            out.append(pkg)
    if have("ssh") and "openssh-client" not in out and ssh_too_old():
        out.append("openssh-client")
    return out


MISSING_CACHE = {"at": 0.0, "list": []}


def missing_cached():
    if now() - MISSING_CACHE["at"] > 10:
        MISSING_CACHE.update(at=now(), list=missing_packages())
    return list(MISSING_CACHE["list"])


def job_install_deps():
    miss = [p for p in missing_packages() if p in APT_ALLOWED]
    tests = []
    if not miss:
        tadd(tests, "Nothing to install", True, "every package is already here")
        return tests + step_preflight()
    jlog("Installing: " + " ".join(miss))
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    argv = ["apt-get", "install", "-y", "--no-install-recommends"] + miss
    rc, out = japt(argv, env)
    if rc != 0 and re.search(r"Unable to locate package|has no installation candidate|404", out):
        jlog("Package lists look old; running apt-get update")
        japt(["apt-get", "update"], env)
        rc, out = japt(argv, env)
    JOB["progress"] = None
    MISSING_CACHE["at"] = 0.0
    tadd(tests, "apt-get install " + " ".join(miss), rc == 0,
         "finished" if rc == 0 else "failed (exit %d): %s" % (rc, out.strip().splitlines()[-1][:200] if out.strip() else "no output"))
    return tests + step_preflight()


def step_preflight():
    tests = []
    if WINDOWS:
        try:
            build = sys.getwindowsversion().build
        except AttributeError:
            build = 0
        tadd(tests, "Windows 11", True if build >= 22000 else None, "Windows build %d" % build)
        tadd(tests, "Running as administrator", is_admin(), "" if is_admin() else "open Terminal with Run as administrator and start it again")
        for tool in ("ssh", "ssh-keygen"):
            tadd(tests, "%s is installed" % tool, have(tool), "" if have(tool) else "Settings > System > Optional features > Add: OpenSSH Client")
        tadd(tests, "Kindle network driver", None, "Windows may need an RNDIS driver at Connect over USB; Linux does not, so use the Linux laptop if you can")
    else:
        osr = dict(line.partition("=")[::2] for line in read_sys("/etc/os-release").splitlines() if "=" in line)
        tadd(tests, "Linux", True, osr.get("PRETTY_NAME", "unknown").strip('"'))
        tadd(tests, "Running as root", is_admin(), "" if is_admin() else "start it with sudo; the USB network needs root")
        miss = missing_packages()
        tadd(tests, "Packages this tool needs", not miss, "all installed" if not miss else
             "missing: %s. Press Install missing packages, or run: sudo apt install %s" % (", ".join(miss), " ".join(miss)))
    try:
        ensure_dirs()
        free = shutil.disk_usage(DATA_DIR).free
        tadd(tests, "Disk space for the backups", free >= 5 * 1024 ** 3 or (None if free >= 2 * 1024 ** 3 else False),
             "%.1f GB free in %s; about 5 GB is comfortable" % (free / 1024 ** 3, DATA_DIR))
    except OSError as exc:
        tadd(tests, "Data folder can be written", False, "%s: %s" % (DATA_DIR, exc))
    return tests


def step_kindle():
    tests = []
    drive = the_drive(tests)
    if not drive:
        return tests
    root = drive["path"]
    tadd(tests, "It has the Kindle's folders", os.path.isdir(os.path.join(root, "documents")), "documents" if os.path.isdir(os.path.join(root, "documents")) else "no documents folder in %s" % root)
    st = cur_settings()
    seen, typed = drive_view(drive)["prefix"], st["prefix"]
    got = seen or typed
    tadd(tests, "Serial number starts with %s (Kindle Keyboard, Wi-Fi)" % MODEL["prefix"], (True if seen else None) if got == MODEL["prefix"] else False,
         ("%s, read over USB" % seen if seen else "%s, as you typed it; it could not be read over USB" % typed) if got else
         "type the first four characters from the label on the back or the Settings page")
    ver, build = parse_version(st["version"])
    if tadd(tests, "The version line is entered", bool(ver and build), "%s, build %d" % (ver, build) if ver and build else
            "on the Kindle press Home, Menu, Settings; type the version at the bottom, for example 3.3 (611680021)"):
        tadd(tests, "It is a version 3", ver.startswith("3."), ver)
    bins = waiting_bins(root)
    tadd(tests, "No update files are waiting on it", True if not bins else None, "" if not bins else ", ".join(bins)[:300])
    return tests


def new_folder(kind):
    base = os.path.join(BACKUP_DIR, kind + time.strftime("-%Y%m%d-%H%M%S"))
    path, n = base, 1
    while os.path.exists(path) or os.path.exists(path + PARTIAL):
        n += 1
        path = "%s-%d" % (base, n)
    os.makedirs(path + PARTIAL, mode=0o700)
    return path + PARTIAL


def keep_folder(path):
    done = path[: -len(PARTIAL)]
    os.rename(path, done)
    return done


def step_files():
    tests = []
    drive = the_drive(tests)
    if not drive:
        return tests
    root = drive["path"]
    todo, total, links = [], 0, 0
    bad = []
    for folder, dirs, names in os.walk(root, onerror=lambda e: bad.append(str(e))):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(folder, d))]
        for name in names:
            full = os.path.join(folder, name)
            if os.path.islink(full) or not os.path.isfile(full):
                links += 1
                continue
            size = os.path.getsize(full)
            todo.append((full, os.path.relpath(full, root), size))
            total += size
    if not tadd(tests, "Every folder could be read", not bad, "; ".join(bad)[:300] or "%d files, %d MB" % (len(todo), total >> 20)):
        return tests
    ensure_dirs()
    free = shutil.disk_usage(BACKUP_DIR).free
    if not tadd(tests, "There is room on this PC", free > total + 200 * 1024 * 1024, "%d MB needed, %d MB free" % (total >> 20, free >> 20)):
        return tests
    dest = new_folder("files")
    manifest, done, wrong = {}, 0, []
    for full, rel, size in todo:
        if CANCEL.is_set():
            tadd(tests, "Copy", False, "cancelled")
            return tests
        out = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        h = hashlib.sha256()
        try:
            with open(full, "rb") as src, open(out, "wb") as dst:
                while True:
                    chunk = src.read(1 << 20)
                    if not chunk:
                        break
                    h.update(chunk)
                    dst.write(chunk)
                    done += len(chunk)
                    jprogress(done, total or 1)
            if sha256_file(out) != h.hexdigest():
                wrong.append(rel)
        except OSError as exc:
            wrong.append("%s (%s)" % (rel, exc))
        manifest[rel] = {"size": size, "sha256": h.hexdigest()}
    if not tadd(tests, "Every file was copied and its hash matches", not wrong, "%d files" % len(todo) if not wrong else "problems with: " + ", ".join(wrong)[:400]):
        return tests
    dest = keep_folder(dest)
    save_file(dest + ".json", json.dumps(manifest, indent=1, sort_keys=True))
    with STATE_LOCK:
        STATE["files"] = {"folder": dest, "count": len(todo), "bytes": total, "at": now()}
    tadd(tests, "Your files are in", True, dest)
    return tests


def step_firmware():
    tests = []
    ver, build = parse_version(cur_settings()["version"])
    if not tadd(tests, "The version line is entered", bool(ver and build), cur_settings()["version"] or "type it under This Kindle and press Save"):
        return tests
    if version_tuple(ver) >= LAST_VERSION:
        tadd(tests, "The Kindle has the last version", version_tuple(ver) == LAST_VERSION, "%s, build %d" % (ver, build))
        return tests
    row, why = next_update()
    tadd(tests, "The Kindle has the last version", False, "it has %s. Next: %s" % (ver, "copy %s to the Kindle, install it there, then type the new version" % row["name"] if row else why))
    return tests


def still_waiting(tests, name):
    drive = the_drive([], quiet=True)
    if drive is None:
        tadd(tests, "The update file is gone from the Kindle", None, "not checked; the Kindle is not connected")
        return
    left = name in waiting_bins(drive["path"])
    tadd(tests, "The update file is gone from the Kindle", not left,
         "%s is still there, so the Kindle has not installed it: unplug it, then Home, Menu, Settings, Menu, Update Your Kindle" % name if left else "the Kindle used it")


def step_jailbreak():
    tests = []
    with STATE_LOCK:
        placed = dict(STATE["placed"])
    name = PACKAGES["jailbreak"]["file"]
    if not tadd(tests, "The jailbreak file was copied to the Kindle", placed.get("kind") == "jailbreak", name if placed.get("kind") == "jailbreak" else
                "press Copy it to the Kindle first"):
        return tests
    still_waiting(tests, name)
    tadd(tests, "The Kindle said the update was successful", cur_settings()["jb_ok"],
         "as you ticked. The proof is the next step: USBNetwork installs only on a jailbroken Kindle" if cur_settings()["jb_ok"] else "tick the box when it did. Error U007 means the Kindle refused the file: check that it has 3.4.3")
    return tests


def step_usbnet():
    tests = []
    drive = the_drive(tests)
    if not drive:
        return tests
    base = os.path.join(drive["path"], "usbnet")
    conf = os.path.join(base, "etc", "config")
    if not tadd(tests, "USBNetwork is on the Kindle, so the jailbreak works", os.path.isfile(conf), "usbnet/etc/config" if os.path.isfile(conf) else
                "no usbnet folder yet: copy the file, install it with Update Your Kindle, then plug the Kindle in again"):
        return tests
    still_waiting(tests, PACKAGES["usbnet"]["file"])
    auto = os.path.exists(os.path.join(base, "auto"))
    tadd(tests, "It does not start by itself", None if auto else True, "usbnet/auto exists, so the Kindle starts in network mode; rename it to DISABLED_auto until everything works" if auto else
         "USB drive mode stays the normal mode")
    ok, why = ssh_keygen_key()
    if not tadd(tests, "This PC has its own login key", ok, why):
        return tests
    with open(conf, "rb") as fh:
        text = fh.read(200000).decode("utf-8", "surrogateescape")
    host, kindle = conf_get(text, "HOST_IP") or MODEL["host_ip"], conf_get(text, "KINDLE_IP") or MODEL["kindle_ip"]
    new = text.replace("\r\n", "\n")
    clash = subnet_clash(kindle) if link_ok(host, kindle) else "the addresses in usbnet/etc/config cannot be used"
    if clash:
        host, kindle = MODEL["alt_host_ip"], MODEL["alt_kindle_ip"]
        again = subnet_clash(kindle)
        if not tadd(tests, "A free address for the USB link", not again, "%s; the Kindle will use %s instead" % (clash, kindle) if not again else again):
            return tests
        new = conf_set(conf_set(new, "HOST_IP", host), "KINDLE_IP", kindle)
    tadd(tests, "SSH over Wi-Fi is off", True if conf_get(new, "K3_WIFI") != "true" else None,
         "only the USB cable can log in" if conf_get(new, "K3_WIFI") != "true" else "K3_WIFI is on in usbnet/etc/config")
    with open(KEY_FILE + ".pub", "r", encoding="utf-8") as fh:
        pub = fh.read().strip()
    keys = os.path.join(base, "etc", "authorized_keys")
    try:
        have_keys = ""
        if os.path.isfile(keys):
            with open(keys, "r", encoding="utf-8", errors="surrogateescape") as fh:
                have_keys = fh.read(200000).replace("\r\n", "\n")
        if pub not in have_keys.split("\n"):
            replace_text(keys, (have_keys.rstrip("\n") + "\n" if have_keys.strip() else "") + pub + "\n")
        if new != text:
            if not os.path.exists(conf + ".orig"):
                replace_text(conf + ".orig", text)
            replace_text(conf, new)
        with open(keys, "r", encoding="utf-8", errors="surrogateescape") as fh:
            tadd(tests, "The login key is on the Kindle", pub in fh.read().split("\n"), "usbnet/etc/authorized_keys")
    except OSError as exc:
        tadd(tests, "The login key is on the Kindle", False, exc)
        return tests
    with STATE_LOCK:
        STATE["usbnet"] = {"host": host, "kindle": kindle}
    tests += eject_drive(drive)
    return tests


def usb_nic():
    want = cur_settings()["nic"]
    for n in nic_list():
        if (want and n["name"] == want) or (not want and n["mac"].lower() == MODEL["host_mac"]):
            return n
    return None


def step_connect():
    tests = connect_kindle()
    if not tests_ok(tests):
        with STATE_LOCK:
            pending = bool(STATE["net"].get("added"))
        if pending:
            tests += net_restore()
    return tests


def connect_kindle():
    tests = []
    with STATE_LOCK:
        link = dict(STATE["usbnet"])
        old = dict(STATE["net"])
    host, kindle = link.get("host") or MODEL["host_ip"], link.get("kindle") or MODEL["kindle_ip"]
    end = now() + WAIT_NET_SEC
    n = usb_nic()
    if n is None:
        jlog("Waiting for the Kindle's network port. On the Kindle's Home page type ;debugOn and Enter, then ~usbNetwork and Enter, then plug the cable in.")
    while n is None and now() < end and not CANCEL.is_set():
        jstatus("Waiting for the Kindle's network port, %d s left" % (end - now()), None)
        time.sleep(POLL_SEC)
        n = usb_nic()
    jstatus("", None)
    drive_there = n is None and any(d["path"] or d["dev"] for d in kindle_drives())
    if not tadd(tests, "The Kindle's network port appeared", n is not None, "%s (%s)" % (n["name"], n["mac"]) if n else
                ("cancelled" if CANCEL.is_set() else "the Kindle is still a USB drive: eject it, unplug it, type ;debugOn then ~usbNetwork, and plug it in" if drive_there else
                 "nothing appeared; type ;debugOn, Enter, ~usbNetwork, Enter on the Kindle's Home page, and check the cable"
                 + (". On Windows, Device Manager may show an RNDIS/Ethernet Gadget without a driver" if WINDOWS else ""))):
        return tests
    if not tadd(tests, "It is not this PC's internet connection", not n["default_route"], n["name"]):
        return tests
    clash = subnet_clash(kindle, n["name"])
    if not tadd(tests, "No other port uses the same network", not clash, clash + "; unplug that network while you work, or run Install USB network again to move the Kindle to another address" if clash else kindle):
        return tests
    if old.get("added") and (old.get("nic") != n["name"] or old["added"] != host + "/24"):
        tests += net_restore(quick=True)
        if not tests_ok(tests):
            return tests
        old = {}
    same = old if old.get("nic") == n["name"] else {}
    net = {"nic": n["name"], "added": host + "/24", "kindle": kindle, "host": host,
           "rec": same.get("rec") or {"index": n.get("index"), "dhcp_was_on": bool(n.get("dhcp"))},
           "unmanaged": bool(same.get("unmanaged")) or nm_manages(n["name"])}
    if not tadd(tests, "The change is noted, so it can be undone after a crash", net_pending_save(net), NET_PENDING):
        return tests
    with STATE_LOCK:
        STATE["net"] = net
    ok, why = port_take(net)
    if not tadd(tests, "This PC took the address %s" % host, ok, why or n["name"]):
        return tests
    net_arm_timer()
    end = now() + min(60, WAIT_NET_SEC)
    up = False
    while not up and now() < end and not CANCEL.is_set():
        net_hold()
        up = tcp_open(kindle, 22, 3, n["name"])
        if not up:
            time.sleep(POLL_SEC)
    if not tadd(tests, "The Kindle answers at %s" % kindle, up, "ssh is open" if up else "no answer on the ssh port; type ~usbNetwork twice on the Kindle (off, then on) and try again"):
        return tests
    jlog("Logging in. The Kindle is slow, so this can take half a minute.")
    rc, out, err = ssh_run("echo kf-ok", 90)
    tadd(tests, "Logged in as root", rc == 0 and "kf-ok" in out, "" if rc == 0 else err.strip()[:300] or "no output")
    return tests


INSIDE_CMD = "\n".join([
    "echo '==uid'; id -u",
    "echo '==kernel'; uname -r",
    "echo '==version'; cat /etc/prettyversion.txt 2>/dev/null",
    "echo '==serial'; dd if=/proc/usid bs=1 count=4 2>/dev/null; echo",
    "echo '==battery'; gasgauge-info -c 2>/dev/null",
    "echo '==memory'; grep MemTotal /proc/meminfo",
    "echo '==store'; df -k /mnt/us 2>/dev/null | tail -n 1",
    "echo '==parts'; cat /proc/partitions",
    "echo '==mounts'; cat /proc/mounts",
    "echo '==start'; cat /sys/block/mmcblk0/mmcblk0p1/start",
    "echo '==end'",
])
HOSTKEY_CMD = "\n".join([
    "cd /mnt/us/usbnet/etc || exit 1",
    "if [ -f kindleflasher.hostkeys ]; then echo kf-already; exit 0; fi",
    "K=$(which dropbearkey 2>/dev/null)",
    "[ -n \"$K\" ] || K=/usr/bin/dropbearkey",
    "for t in rsa dss ecdsa; do",
    "f=dropbear_${t}_host_key",
    "[ -f $f ] || continue",
    "rm -f $f.kf",
    "$K -t $t -f $f.kf >/dev/null 2>&1 || { rm -f *.kf; exit 2; }",
    "[ -s $f.kf ] || { rm -f *.kf; exit 3; }",
    "done",
    "for t in rsa dss ecdsa; do",
    "f=dropbear_${t}_host_key",
    "[ -f $f.kf ] || continue",
    "[ -f $f.orig ] || cp -f $f $f.orig",
    "mv -f $f.kf $f || exit 4",
    "done",
    "date > kindleflasher.hostkeys",
    "sync",
    "echo kf-made",
])


def sections(text):
    out, name = {}, ""
    for line in text.splitlines():
        if line.startswith("=="):
            name = line[2:].strip()
            out[name] = []
        elif name:
            out[name].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def parse_parts(text):
    parts = {}
    for line in text.splitlines():
        f = line.split()
        if len(f) == 4 and f[2].isdigit():
            m = re.match(r"^(?:.*/)?(%s)(?:p(\d+))?$" % MODEL["disk"], f[3])
            if m:
                parts[int(m.group(2) or 0)] = int(f[2]) * 1024
    return parts


def step_inside():
    tests = []
    ok, why = net_hold()
    if not tadd(tests, "The USB link is up", ok, why):
        return tests
    rc, out, err = ssh_run(INSIDE_CMD, 120)
    got = sections(out)
    if not tadd(tests, "The Kindle answered", rc == 0 and "end" in got, err.strip()[:300] or "all questions answered"):
        return tests
    tadd(tests, "Logged in as root", got.get("uid") == "0", "uid " + got.get("uid", "?"))
    prefix = got.get("serial", "")[:4]
    tadd(tests, "It is the right Kindle", (prefix == MODEL["prefix"]) if prefix else None, prefix or "the serial number could not be read")
    ver, build = parse_version(got.get("version", ""))
    want = parse_version(cur_settings()["version"])
    tadd(tests, "Version", True if ver and ver == want[0] else None, (got.get("version") or "could not be read") + ("" if ver and ver == want[0] else
         "; you entered %s. If that is wrong, correct it under This Kindle" % (cur_settings()["version"] or "nothing")))
    tadd(tests, "Kernel", True, got.get("kernel", "") or "unknown")
    pct = re.search(r"(\d+)\s*%?", got.get("battery", ""))
    tadd(tests, "Battery is above 30%", None if not pct else True if int(pct.group(1)) >= 30 else None, "%s%%" % pct.group(1) if pct else "could not be read")
    parts = parse_parts(got.get("parts", ""))
    start = got.get("start", "")
    tadd(tests, "The storage has the expected partitions", {0, 1, 2, 3} <= set(parts) and start.isdigit(),
         ", ".join("%s %d MB" % ("whole disk" if k == 0 else "p%d" % k, v >> 20) for k, v in sorted(parts.items())) or "none found")
    with STATE_LOCK:
        STATE["inside"] = {"version": got.get("version", "")[:120], "kernel": got.get("kernel", "")[:80], "battery": pct.group(1) if pct else "",
                           "memory": got.get("memory", "")[:80], "store": got.get("store", "")[:160]}
    rc, out, err = ssh_run("echo kf-key", 90, key_only=True)
    tadd(tests, "The login key works without a password", True if rc == 0 and "kf-key" in out else None,
         "Wi-Fi login can use it later" if rc == 0 else "the blank USB login still works; " + err.strip()[:160])
    jlog("Making the Kindle its own host keys. This can take a few minutes.")
    rc, out, err = ssh_run(HOSTKEY_CMD, 600)
    fine = rc == 0 and ("kf-made" in out or "kf-already" in out)
    tadd(tests, "The Kindle has its own host keys", True if fine else None,
         ("made already" if "kf-already" in out else "made; the shared ones are kept as .orig. Used from the next time ~usbNetwork is turned on") if fine else
         "not changed (code %d %s); it still has the keys every copy of USBNetwork shares, which matters only over Wi-Fi" % (rc, err.strip()[:120]))
    return tests


def remote_md5(command):
    rc, out, err = ssh_run(command + " | md5sum", 1800)
    m = re.match(r"^([0-9a-f]{32})\b", out.strip())
    return m.group(1) if rc == 0 and m else ""


def rw_parts(text):
    out = set()
    for line in text.splitlines():
        f = line.split()
        if len(f) >= 4 and "rw" in f[3].split(","):
            m = re.match(r"^/dev/(?:.*/)?%sp(\d+)$" % MODEL["disk"], f[0])
            if m:
                out.add(int(m.group(1)))
    return out


def step_backup():
    tests = []
    ok, why = net_hold()
    if not tadd(tests, "The USB link is up", ok, why):
        return tests
    rc, out, err = ssh_run("sync\n" + INSIDE_CMD, 120)
    got = sections(out)
    parts = parse_parts(got.get("parts", ""))
    start = int(got["start"]) if got.get("start", "").isdigit() else 0
    if not tadd(tests, "Partition list read", rc == 0 and {0, 1, 2, 3} <= set(parts) and start > 0, err.strip()[:200] or "%d partitions" % (len(parts) - 1)):
        return tests
    writable = rw_parts(got.get("mounts", ""))
    disk = "/dev/" + MODEL["disk"]
    plan = [("boot-area", "dd if=%s bs=512 count=%d 2>/dev/null" % (disk, start), start * 512, False)]
    for num in sorted(k for k in parts if k):
        if num == MODEL["store_part"] and not cur_settings()["with_store"]:
            continue
        plan.append(("p%d" % num, "dd if=%sp%d bs=65536 2>/dev/null" % (disk, num), parts[num], num in writable or num == MODEL["store_part"]))
    total = sum(x[2] for x in plan)
    ensure_dirs()
    free = shutil.disk_usage(BACKUP_DIR).free
    if not tadd(tests, "There is room on this PC", free > total + 200 * 1024 * 1024, "%d MB needed, %d MB free" % (total >> 20, free >> 20)):
        return tests
    folder = new_folder("system")
    manifest = {"when": time.strftime("%Y-%m-%d %H:%M:%S"), "tool": VERSION, "version": got.get("version", ""), "serial_prefix": got.get("serial", "")[:4],
                "disk_bytes": parts[0], "partitions": {"p%d" % k: v for k, v in parts.items() if k}, "files": {}, "differs": [],
                "left_out": ["p%d" % k for k in sorted(parts) if k and "p%d" % k not in [x[0] for x in plan]], "restore_tested": False}
    done = 0
    for name, command, size, moving in plan:
        path = os.path.join(folder, name + ".img")
        matched, why = False, ""
        for attempt in (1, 2):
            jlog("Reading %s (%d MB)%s" % (name, size >> 20, ", second try" if attempt == 2 else ""))
            why, md5, sha = ssh_to_file(command, path, size, done, total)
            if why:
                if CANCEL.is_set():
                    break
                net_hold()
                continue
            jstatus("Checking %s on the Kindle" % name, None)
            matched = remote_md5(command) == md5
            jstatus("", None)
            if matched or CANCEL.is_set():
                break
        done += size
        if why:
            tadd(tests, "Read %s" % name, False, why)
            return tests
        if not tadd(tests, "%s copied, and its hash matches the Kindle's" % name, True if matched else (None if moving else False),
                    "%d MB" % (size >> 20) if matched else "the Kindle writes to this one while it runs, so the two readings differ" if moving else "the two readings differ; run the backup again"):
            return tests
        if not matched:
            manifest["differs"].append(name)
        manifest["files"][name + ".img"] = {"size": size, "sha256": sha, "md5": md5, "matched": matched}
    with open(os.path.join(folder, "p1.img"), "rb") as fh:
        fh.seek(1080)
        tadd(tests, "The system partition is a real file system", fh.read(2) == b"\x53\xef", "ext3 mark found")
    if tests_ok(tests):
        save_file(os.path.join(folder, "manifest.json"), json.dumps(manifest, indent=1, sort_keys=True))
        folder = keep_folder(folder)
        with STATE_LOCK:
            STATE["backup"] = {"folder": folder, "at": now(), "bytes": total, "differs": manifest["differs"], "left_out": manifest["left_out"]}
        tadd(tests, "The backup is in", True, "%s. It can hold your Wi-Fi password and Amazon login: keep it private" % folder)
    return tests


def step_finish():
    tests = net_restore()
    jlog("On the Kindle: type ~usbNetwork and Enter to go back to USB drive mode, then ;debugOff and Enter.")
    return tests


def step_report():
    tests = []
    ensure_dirs()
    with STATE_LOCK:
        snap = json.loads(json.dumps(STATE))
    snap["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    path = os.path.join(REPORT_DIR, "report-%s.txt" % time.strftime("%Y%m%d-%H%M%S"))
    save_file(path, report_text(snap))
    with STATE_LOCK:
        STATE["report"] = {"txt": path}
    tadd(tests, "Report written", True, path)
    return tests


def report_notes(snap):
    out = []
    for d in STEP_DEFS:
        stp = snap["steps"][d["id"]]
        if d["id"] == "report":
            continue
        if stp["state"] != "pass":
            out.append("%s: %s" % (d["title"], {"skip": "skipped by you", "fail": "failed"}.get(stp["state"], "not done")))
        out += ["%s: %s%s" % (d["title"], t["name"], (" - " + t["detail"]) if t["detail"] else "") for t in stp["tests"] if t["level"] == "warn"]
    if snap["settings"].get("unverified_ok"):
        out.append("Amazon's update files: no published hash; you accepted the source")
    if snap["settings"].get("jb_ok"):
        out.append("Jailbreak: its success message was confirmed by you, not read by the tool")
    if snap["backup"].get("folder"):
        out.append("System backup: putting it back has not been tested%s" % (
            "; left out: " + ", ".join(snap["backup"].get("left_out") or []) if snap["backup"].get("left_out") else ""))
    return out


def report_text(snap):
    s = snap["settings"]
    lines = ["KindleFlasher %s report, %s" % (VERSION, snap.get("finished", "")), "", "Kindle: %s" % MODEL["title"],
             "Version: %s" % (s.get("version") or "-"), "Your files: %s" % (snap["files"].get("folder") or "-"),
             "System backup: %s" % (snap["backup"].get("folder") or "-"), ""]
    lines += ["Look at these first:"] + (["  - " + x for x in report_notes(snap)] or ["  - nothing: every step passed without a warning"]) + [""]
    for d in STEP_DEFS:
        stp = snap["steps"][d["id"]]
        lines.append("[%s] %s" % (stp["state"].upper(), d["title"]))
        for t in stp["tests"]:
            lines.append("    %-5s %s%s" % (t["level"], t["name"], (" - " + t["detail"]) if t["detail"] else ""))
    return "\n".join(lines) + "\n"


STEP_FUNCS = {
    "preflight": step_preflight, "kindle": step_kindle, "files": step_files, "firmware": step_firmware,
    "jailbreak": step_jailbreak, "usbnet": step_usbnet, "connect": step_connect, "inside": step_inside,
    "backup": step_backup, "finish": step_finish, "report": step_report,
}
PLACE_STEP = {"firmware": "firmware", "jailbreak": "jailbreak", "usbnet": "usbnet"}


def gate(sid):
    with STATE_LOCK:
        if sid not in STEP_IDS:
            return "unknown step"
        if sid in ("finish", "report"):
            return ""
        for d in STEP_DEFS[: STEP_IDS.index(sid)]:
            if STATE["steps"][d["id"]]["state"] not in ("pass", "skip"):
                return "finish '%s' first" % d["title"]
    return ""


def start_job(kind, step, fn):
    with JOB_LOCK:
        if JOB["state"] == "running":
            return False, "another job is running; wait or cancel it"
        JOB.update(id=JOB["id"] + 1, step=step, kind=kind, state="running", log=[], progress=None, status="",
                   started=now(), ended=0.0, tests=[])
        CANCEL.clear()
    threading.Thread(target=job_main, args=(kind, step, fn), daemon=True).start()
    return True, ""


def job_main(kind, step, fn):
    t0 = now()
    flog("=== start %s %s (KindleFlasher %s)" % (kind, step, VERSION))
    try:
        if kind == "step":
            with STATE_LOCK:
                STATE["steps"][step].update(state="running", tests=[], at=t0)
        tests = fn() or []
    except Exception as exc:
        tests = [{"name": "Unexpected error", "level": "fail", "detail": "%s: %s" % (type(exc).__name__, str(exc)[:300])}]
        jlog("ERROR: %s: %s" % (type(exc).__name__, exc))
    if not tests:
        tadd(tests, "The job reported a result", False, "it ended without checking anything")
    ok = tests_ok(tests)
    flog("=== end %s %s: %s in %.1f s" % (kind, step, "passed" if ok else "FAILED", now() - t0))
    with STATE_LOCK:
        if kind == "step":
            STATE["steps"][step].update(state="pass" if ok else "fail", tests=tests, at=now(), secs=round(now() - t0, 1))
            if not (ok and step in KEEP_LATER):
                clear_after(step)
    state_save()
    with STATE_LOCK:
        JOB.update(state="done" if ok else "failed", ended=now(), tests=tests, status="", progress=None)


def clear_after(step):
    for later in STEP_IDS[STEP_IDS.index(step) + 1:]:
        if STATE["steps"][later]["state"] != "running":
            STATE["steps"][later].update(state="todo", tests=[], secs=0.0)


def settings_clean(body):
    out = cur_settings()
    if "nic" in body:
        nic = str(body["nic"])
        if nic and not valid_nic(nic):
            raise ValueError("bad port name")
        out["nic"] = nic
    if "drive" in body:
        drive = str(body["drive"])
        if drive and drive not in [d["path"] for d in kindle_drives()]:
            raise ValueError("that is not a connected Kindle")
        out["drive"] = drive
    if "prefix" in body:
        prefix = str(body["prefix"]).strip().upper()
        if prefix and not re.match(r"^B[0-9A-F]{3}$", prefix):
            raise ValueError("give only the first four characters of the serial number, for example B008")
        out["prefix"] = prefix
    if "version" in body:
        text = re.sub(r"\s+", " ", str(body["version"])).strip()
        ver, build = parse_version(text)
        if text and not (ver and build):
            raise ValueError("type the version and the long number after it, for example 3.3 (611680021)")
        out["version"] = "%s (%d)" % (ver, build) if text else ""
    for key in ("jb_ok", "unverified_ok", "with_store"):
        if key in body:
            out[key] = bool(body[key])
    return out


def state_view():
    with STATE_LOCK:
        view = json.loads(json.dumps(STATE))
    view["order"] = [dict(d, blocked=gate(d["id"])) for d in STEP_DEFS]
    row, why = next_update()
    view["next"] = {"name": row["name"] if row else "", "why": why}
    view["packages"] = {k: {"title": p["title"], "file": p["file"], "zip": p["zip"]} for k, p in PACKAGES.items()}
    view["model"] = MODEL["title"]
    view["version"] = VERSION
    view["windows"] = WINDOWS
    view["missing"] = missing_cached()
    t = term_now()
    view["term"] = {"id": t.id if t and t.alive else ""}
    return view


GET_ROUTES = {
    "/api/state": "get_state",
    "/api/devices": "get_devices",
    "/api/library": "get_library",
    "/api/job": "get_job",
    "/api/log": "get_log",
    "/api/log/download": "get_log_download",
    "/api/report": "get_report",
    "/api/term/read": "get_term_read",
    "/static/xterm.js": "get_static",
    "/static/xterm.css": "get_static",
    "/static/addon-fit.js": "get_static",
}
POST_ROUTES = {
    "/api/login": "post_login",
    "/api/logout": "post_logout",
    "/api/settings": "post_settings",
    "/api/step/run": "post_step_run",
    "/api/step/skip": "post_step_skip",
    "/api/file/download": "post_download",
    "/api/file/import": "post_import",
    "/api/file/remove": "post_remove",
    "/api/file/place": "post_place",
    "/api/eject": "post_eject",
    "/api/deps/install": "post_deps_install",
    "/api/job/cancel": "post_cancel",
    "/api/net/restore": "post_net_restore",
    "/api/term/open": "post_term_open",
    "/api/term/input": "post_term_input",
    "/api/term/resize": "post_term_resize",
    "/api/term/close": "post_term_close",
    "/api/reset": "post_reset",
}


def page_text():
    page = PAGE.replace("__VERSION__", VERSION)
    if WINDOWS:
        page = page.replace("Root password of this PC", "Access code shown in the KindleFlasher window")
        page = page.replace("/home/you/Downloads/", "C:\\Users\\you\\Downloads\\")
    else:
        page = page.replace("Root password of this PC", "Access code shown in the terminal, or this PC's root password")
    return page


class Handler(BaseHTTPRequestHandler):
    server_version = "KindleFlasher/" + VERSION
    _renew_token = None

    def log_message(self, fmt, *args):
        pass

    def host_ok(self):
        host = (self.headers.get("Host") or "").lower().rsplit(":", 1)[0] if not (self.headers.get("Host") or "").startswith("[") else "[::1]"
        if host not in ("127.0.0.1", "localhost", "[::1]"):
            return False
        origin = self.headers.get("Origin")
        if origin:
            return origin.lower() == "http://" + (self.headers.get("Host") or "").lower()
        return True

    def sec_headers(self):
        return {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer", "Content-Security-Policy": CSP}

    def authed(self, touch=True):
        token = sess_token_from(self.headers.get("Cookie"), _SESSION_COOKIE_NAME)
        with SESS_LOCK:
            ok, renew, _left = sess_check(SESS_STORE, token, sess_policy(SESS_TIER), now(), stamp=auth_stamp(), touch=touch)
        if ok and renew:
            self._renew_token = token
        return ok

    def send_data(self, code, body, ctype="application/json", extra=None):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in self.sec_headers().items():
            self.send_header(k, v)
        if self._renew_token:
            self.send_header("Set-Cookie", sess_cookie(_SESSION_COOKIE_NAME, self._renew_token, sess_policy(SESS_TIER)["idle"], False))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, code, obj):
        self.send_data(code, json.dumps(obj))

    def do_GET(self):
        if not self.host_ok():
            return self.send_json(400, {"message": "bad host"})
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        if path == "/":
            return self.send_data(200, login_focus_inject(login_ui_inject(page_text(), "login-pw"), "login-pw"), "text/html; charset=utf-8")
        if path in ("/healthz", "/api/ping"):
            return self.send_json(200, {"ok": True, "version": VERSION})
        name = GET_ROUTES.get(path)
        if not name:
            return self.send_json(404, {"message": "not found"})
        if not self.authed(touch=path != "/api/term/read"):
            return self.send_json(401, {"message": "login required", "login": True})
        try:
            getattr(self, name)(urllib.parse.parse_qs(parsed.query))
        except ValueError as exc:
            self.send_json(400, {"message": str(exc)})
        except ConnectionError:
            self.close_connection = True
        except Exception as exc:
            self.send_json(500, {"message": "%s: %s" % (type(exc).__name__, str(exc)[:200])})

    def do_POST(self):
        if not self.host_ok():
            return self.send_json(400, {"message": "bad host"})
        path = urllib.parse.urlsplit(self.path).path
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0:
            self.close_connection = True
            return self.send_json(400, {"message": "bad length"})
        if length > MAX_JSON:
            self.close_connection = True
            return self.send_json(413, {"message": "request too large"})
        raw = self.rfile.read(length)
        if self.headers.get("X-Requested-With") != "XMLHttpRequest":
            return self.send_json(403, {"message": "forbidden"})
        name = POST_ROUTES.get(path)
        if not name:
            return self.send_json(404, {"message": "not found"})
        if path != "/api/login" and not self.authed():
            return self.send_json(401, {"message": "login required", "login": True})
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
            if not isinstance(body, dict):
                raise ValueError("body must be an object")
        except ValueError:
            return self.send_json(400, {"message": "bad request"})
        try:
            getattr(self, name)(body)
        except ValueError as exc:
            self.send_json(400, {"message": str(exc)})
        except ConnectionError:
            self.close_connection = True
        except Exception as exc:
            self.send_json(500, {"message": "%s: %s" % (type(exc).__name__, str(exc)[:200])})

    def post_login(self, body):
        ip = self.client_address[0]
        t = now()
        with SESS_LOCK:
            wait = lock_wait(LOCK_STATE, ip, t)
        if wait > 0:
            return self.send_json(429, {"message": "too many attempts; wait %d s" % int(wait + 0.5)})
        if not login_ok(str(body.get("password", ""))):
            with SESS_LOCK:
                wait = lock_fail(LOCK_STATE, ip, t)
            return self.send_json(401, {"message": "wrong password" + ("; wait %d s" % int(wait + 0.5) if wait > 0 else "")})
        with SESS_LOCK:
            lock_ok(LOCK_STATE, ip)
            token, max_age = sess_new(SESS_STORE, sess_policy(SESS_TIER), t, stamp=auth_stamp())
        self.send_data(200, json.dumps({"ok": True}), extra={"Set-Cookie": sess_cookie(_SESSION_COOKIE_NAME, token, max_age, False)})

    def post_logout(self, body):
        term_close("you logged out")
        with SESS_LOCK:
            sess_drop_all(SESS_STORE)
        self.send_data(200, json.dumps({"ok": True}), extra={"Set-Cookie": sess_cookie_clear(_SESSION_COOKIE_NAME, False)})

    def get_state(self, q):
        self.send_json(200, state_view())

    def get_devices(self, q):
        self.send_json(200, {"drives": [drive_view(d) for d in kindle_drives()], "nics": nic_list(), "usb_nic": (usb_nic() or {}).get("name", "")})

    def get_library(self, q):
        self.send_json(200, {"files": lib_list()})

    def get_log(self, q):
        try:
            since = int((q.get("since") or ["0"])[0])
        except ValueError:
            since = 0
        with LOG_LOCK:
            self.send_json(200, {"seq": LOG["seq"], "lines": [t for s, t in LOG["lines"] if s > since]})

    def get_log_download(self, q):
        with LOG_LOCK:
            mem = "\n".join(t for _s, t in LOG["lines"])
        sources = [("file", os.path.join(DATA_DIR, "kindleflasher.log"), "log file"),
                   ("fallback", mem, "in memory (last 5000 lines)")]
        name, data = log_collect("kindleflasher", "KindleFlasher %s" % VERSION, sources)
        return self.send_data(200, data, "text/plain; charset=utf-8",
                              {"Content-Disposition": 'attachment; filename="%s"' % name})

    def get_job(self, q):
        with STATE_LOCK:
            view = {k: JOB.get(k) for k in ("id", "step", "kind", "state", "progress", "status", "started", "ended", "tests")}
            view["log"] = list(JOB["log"])[-300:]
        self.send_json(200, view)

    def get_static(self, q):
        ctype, raw = asset(urllib.parse.urlsplit(self.path).path.rsplit("/", 1)[1])
        self.send_data(200, raw, ctype)

    def get_term_read(self, q):
        t = term_get((q.get("id") or [""])[0])
        after = (q.get("after") or ["0"])[0]
        if not re.match(r"^\d{1,15}$", after):
            raise ValueError("bad position")
        self.send_json(200, t.read(int(after), TERM_WAIT_SEC))

    def post_term_open(self, body):
        self.send_json(200, {"id": term_open(body.get("rows"), body.get("cols"))})

    def post_term_input(self, body):
        data = body.get("data")
        if not isinstance(data, str) or len(data) > 8192:
            raise ValueError("bad input")
        term_get(body.get("id")).write(data.encode("utf-8", "replace"))
        self.send_json(200, {"ok": True})

    def post_term_resize(self, body):
        term_get(body.get("id")).resize(*term_size(body.get("rows"), body.get("cols")))
        self.send_json(200, {"ok": True})

    def post_term_close(self, body):
        term_get(body.get("id")).close("you closed it")
        self.send_json(200, {"ok": True})

    def get_report(self, q):
        with STATE_LOCK:
            path = STATE["report"].get("txt", "")
        if not path or os.path.dirname(path) != REPORT_DIR or not os.path.isfile(path):
            return self.send_json(404, {"message": "no report yet; run the Report step"})
        with open(path, "rb") as fh:
            self.send_data(200, fh.read(), "text/plain; charset=utf-8", {"Content-Disposition": 'attachment; filename="kindleflasher-report.txt"'})

    def begin(self, kind, step, fn):
        ok, msg = start_job(kind, step, fn)
        self.send_json(200 if ok else 409, {"ok": True} if ok else {"message": msg})

    def idle(self):
        with JOB_LOCK:
            busy = JOB["state"] == "running"
        if busy:
            self.send_json(409, {"message": "a job is running; cancel it first"})
        return not busy

    def post_settings(self, body):
        if not self.idle():
            return
        new = settings_clean(body)
        with STATE_LOCK:
            old = STATE["settings"]
            if new["version"] != old["version"] and STATE["steps"]["firmware"]["state"] != "todo":
                STATE["steps"]["firmware"].update(state="todo", tests=[], secs=0.0)
                clear_after("firmware")
            STATE["settings"] = new
        state_save()
        self.send_json(200, state_view())

    def post_step_run(self, body):
        sid = str(body.get("step", ""))
        why = gate(sid)
        if why:
            return self.send_json(409, {"message": why})
        self.begin("step", sid, STEP_FUNCS[sid])

    def post_step_skip(self, body):
        if not self.idle():
            return
        sid = str(body.get("step", ""))
        why = gate(sid) if sid == "firmware" else "only the firmware update can be skipped"
        ver = parse_version(cur_settings()["version"])[0]
        if not why and not (ver and FIRST_JB_VERSION <= version_tuple(ver) <= LAST_VERSION):
            why = "the jailbreak needs version 3.3 or newer"
        if not why and str(body.get("confirm", "")) != "SKIP UPDATE":
            why = "type SKIP UPDATE to confirm"
        if why:
            return self.send_json(409, {"message": why})
        with STATE_LOCK:
            STATE["steps"][sid].update(state="skip", at=now(), tests=[{"name": "Update skipped", "level": "warn",
                                       "detail": "the Kindle stays on %s; other owners had the jailbreak refused below 3.4.3" % ver}])
        state_save()
        self.send_json(200, {"ok": True})

    def post_download(self, body):
        key = str(body.get("kind", ""))
        if key not in PACKAGES:
            raise ValueError("unknown file")
        self.begin("download", key, lambda: job_download(key))

    def post_import(self, body):
        path = str(body.get("path", "")).strip()
        if not path or "\x00" in path or len(path) > 400:
            raise ValueError("give the full path of the file on this PC")
        self.begin("import", "files", lambda: job_import(path))

    def post_remove(self, body):
        if not self.idle():
            return
        name = str(body.get("name", ""))
        files = lib_load()
        if not safe_name(name) or name not in files:
            raise ValueError("that file is not in the list")
        try:
            os.unlink(lib_path(name))
        except OSError:
            pass
        del files[name]
        lib_save(files)
        self.send_json(200, {"ok": True})

    def post_place(self, body):
        kind = str(body.get("kind", ""))
        if kind not in PLACE_STEP:
            raise ValueError("unknown file")
        why = gate(PLACE_STEP[kind])
        if why:
            return self.send_json(409, {"message": why})
        self.begin("copy", kind, lambda: job_place(kind))

    def post_eject(self, body):
        self.begin("eject", "kindle", job_eject)

    def post_deps_install(self, body):
        if WINDOWS:
            raise ValueError("installing packages is for Linux; on Windows follow the hints in the list")
        if not is_admin():
            raise ValueError("start KindleFlasher with sudo to install packages")
        if not have("apt-get"):
            raise ValueError("apt-get was not found; install the packages with this system's own tool")
        self.begin("step", "preflight", job_install_deps)

    def post_cancel(self, body):
        CANCEL.set()
        self.send_json(200, {"ok": True})

    def post_net_restore(self, body):
        if not self.idle():
            return
        tests = net_restore()
        self.send_json(200, {"ok": tests_ok(tests), "tests": tests})

    def post_reset(self, body):
        if not self.idle():
            return
        term_close("you started over")
        with STATE_LOCK:
            pending = bool(STATE["net"].get("added"))
        if pending and not tests_ok(net_restore()):
            return self.send_json(409, {"message": "this PC's network is not back yet; press Restore this PC's network now first"})
        state_reset()
        state_save()
        with JOB_LOCK:
            JOB.update(state="idle", log=[], progress=None, step="", kind="", tests=[])
        self.send_json(200, {"ok": True})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = not WINDOWS


CONSOLE = {"handler": None}


def windows_console_guard():
    try:
        import ctypes
        from ctypes import wintypes
        kind = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

        def handler(event):
            net_restore_quiet()
            return False
        CONSOLE["handler"] = kind(handler)
        ctypes.windll.kernel32.SetConsoleCtrlHandler(CONSOLE["handler"], True)
    except (OSError, AttributeError, ImportError):
        pass


def shutdown_net(*_args):
    try:
        term_close("KindleFlasher stopped")
        net_restore_quiet()
    finally:
        if _args:
            os._exit(0)


def main():
    ap = argparse.ArgumentParser(prog="kindleflasher", description="Update, jailbreak, open and back up a Kindle Keyboard (D00901), step by step.")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--version", action="store_true")
    args = ap.parse_args()
    if args.version:
        print(VERSION)
        return 0
    if not 1024 <= args.port <= 65535:
        print("port must be 1024 to 65535", file=sys.stderr)
        return 2
    state_reset()
    try:
        ensure_dirs()
    except OSError as exc:
        print("cannot use the data folder %s: %s" % (DATA_DIR, exc), file=sys.stderr)
        return 1
    try:
        srv = Server((BIND_HOST, args.port), Handler)
    except OSError as exc:
        print("cannot listen on %s:%d: %s" % (BIND_HOST, args.port, exc), file=sys.stderr)
        return 1
    state_load()
    left = net_pending_load()
    if left:
        print("The last run left a temporary address (%s on %s); putting the network back." % (left["added"], left["nic"]), flush=True)
        with STATE_LOCK:
            STATE["net"] = left
        net_restore()
    if not is_admin():
        print("warning: start it %s; the USB network will fail without it." % ("from Terminal opened as administrator" if WINDOWS else "with sudo"), file=sys.stderr)
    flog("KindleFlasher %s started on %s (Python %s), data in %s" % (VERSION, "Windows" if WINDOWS else "Linux", sys.version.split()[0], DATA_DIR))
    atexit.register(net_restore_quiet)
    signal.signal(signal.SIGTERM, shutdown_net)
    signal.signal(signal.SIGINT, shutdown_net)
    if WINDOWS:
        windows_console_guard()
    ACCESS["code"] = new_access_code()
    print("%s %s is running. Open http://%s:%d in your browser." % (APP_NAME, VERSION, BIND_HOST, args.port), flush=True)
    print("Access code: %s   (new each time it starts%s; keep this window open while you work)"
          % (ACCESS["code"], "" if WINDOWS else "; this PC's root password also works"), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>KindleFlasher</title>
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
  --cloudflare:#f38020;
  --cloudflare-dim:#5c2d00;
}
button,input,select{font-family:var(--sans)}
textarea,pre,code{font-family:var(--mono)!important}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:var(--sans);min-height:100vh;padding-bottom:3rem;font-size:var(--fs-base)}
header{background:linear-gradient(90deg,#0f1a2e,#161e2e 50%,#0f1a2e);border-bottom:2px solid var(--amber);padding:.45rem 1rem;display:flex;align-items:center;justify-content:space-between;gap:.5rem;position:sticky;top:0;z-index:100;box-shadow:0 2px 0 rgba(255,208,64,.25),0 6px 30px rgba(0,0,0,.7)}
.hdr-left{display:flex;flex-direction:column;min-width:0}
.hdr-right{display:flex;flex-direction:column;align-items:flex-end;white-space:nowrap;line-height:1.4;gap:.2rem}
.logo{font-size:var(--fs-logo);color:var(--amber);letter-spacing:.1em;text-shadow:0 0 10px rgba(255,208,64,.9),0 0 30px rgba(255,208,64,.5)}
.logo-sub{font-size:var(--fs-sm);letter-spacing:.22em;text-transform:uppercase;color:var(--amber);margin-top:.1rem}
.hdr-ver{font-size:var(--fs-base);color:var(--amber);letter-spacing:.08em}
.wrap{max-width:900px;margin:0 auto;padding:1rem;display:flex;flex-direction:column;gap:.7rem}
.card{background:var(--surface);border:1px solid var(--border);border-radius:6px;padding:.8rem 1rem}
.card h3{font-size:var(--fs-md);color:var(--amber);letter-spacing:.06em;text-transform:uppercase;margin-bottom:.5rem}
.row{display:flex;flex-wrap:wrap;gap:.6rem;align-items:center;margin:.35rem 0}
.row label{font-size:var(--fs-sm);color:#aab8cc;min-width:7rem}
input[type=text],input[type=password],select{background:#0a1020;color:#fff;border:1px solid var(--border2);border-radius:4px;padding:.35rem .5rem;font-size:var(--fs-base);min-width:14rem}
input:focus,select:focus{outline:none;border-color:var(--amber)}
button{background:var(--surface2);color:#fff;border:1px solid var(--border2);border-radius:4px;padding:.38rem .85rem;font-size:var(--fs-base);cursor:pointer}
button:hover:not(:disabled){border-color:#fff;background:#253550}
button:disabled{opacity:.45;cursor:default}
button.go{background:var(--amber);color:#1a1300;border-color:var(--amber);font-weight:700}
button.go:hover:not(:disabled){filter:brightness(1.08);background:var(--amber)}
button.warn{border-color:var(--red);color:var(--red)}
.hint{font-size:var(--fs-sm);color:#aab8cc;line-height:1.5}
.step{background:var(--surface);border:1px solid var(--border);border-left:4px solid var(--border2);border-radius:6px;padding:.7rem 1rem}
.step.st-pass{border-left-color:var(--green)}
.step.st-fail{border-left-color:var(--red)}
.step.st-running{border-left-color:var(--blue)}
.step.st-skip{border-left-color:var(--orange)}
.step.na{opacity:.5}
.shead{display:flex;align-items:center;gap:.6rem}
.num{width:1.6rem;height:1.6rem;border-radius:50%;background:var(--surface2);border:1px solid var(--border2);display:flex;align-items:center;justify-content:center;font-size:var(--fs-sm)}
.stitle{font-size:var(--fs-lg);font-weight:700;flex:1}
.chip{font-size:var(--fs-xs);letter-spacing:.08em;text-transform:uppercase;border:1px solid var(--border2);border-radius:999px;padding:.12rem .6rem}
.chip.pass{color:var(--green);border-color:var(--green)}
.chip.fail{color:var(--red);border-color:var(--red)}
.chip.running{color:var(--blue);border-color:var(--blue)}
.chip.skip{color:var(--orange);border-color:var(--orange)}
.sbody{margin-top:.5rem}
.tests{list-style:none;margin-top:.5rem;display:flex;flex-direction:column;gap:.15rem}
.tests li{font-size:var(--fs-sm);line-height:1.45;display:flex;gap:.5rem}
.tests .lv{flex:none;width:2.6rem;font-weight:700;text-transform:uppercase;font-size:var(--fs-xs);padding-top:.1rem}
.lv.pass{color:var(--green)}.lv.fail{color:var(--red)}.lv.warn{color:var(--amber)}
.tests .dt{color:#aab8cc}
table{border-collapse:collapse;width:100%;font-size:var(--fs-sm)}
th,td{text-align:left;padding:.3rem .5rem;border-bottom:1px solid var(--border)}
th{color:var(--amber);font-weight:400;letter-spacing:.06em;text-transform:uppercase;font-size:var(--fs-xs)}
tr.sel td{background:rgba(255,208,64,.1)}
pre#log,pre#fulllog{background:#0a1020;border:1px solid var(--border);border-radius:4px;padding:.6rem;max-height:18rem;overflow:auto;font-size:var(--fs-sm);white-space:pre-wrap;word-break:break-word}pre#fulllog{max-height:26rem;font-size:.78rem}
.bar{height:.5rem;background:#0a1020;border:1px solid var(--border);border-radius:4px;overflow:hidden;margin:.4rem 0}
.bar>div{height:100%;background:var(--blue);width:0}
.locked{font-size:var(--fs-sm);color:var(--orange)}
.err{color:var(--red)}
#toolbar{display:flex;flex-wrap:wrap;gap:.5rem}
#libview{overflow-x:auto}
@media(max-width:600px){.row label{min-width:100%}input[type=text],select{min-width:0;width:100%}}
.tabs{display:flex;gap:.4rem;border-bottom:1px solid var(--border)}
.tabs button{border-radius:4px 4px 0 0;border-bottom:none;padding:.45rem 1.1rem}
.tabs button[aria-selected=true]{background:var(--amber);color:#1a1300;border-color:var(--amber);font-weight:700}
#app[data-tab=ssh] .only-steps,#app[data-tab=steps] .only-ssh{display:none}
.term-host{background:#000;border:1px solid var(--border);border-radius:4px;padding:6px;height:24rem;overflow:hidden;margin:.4rem 0}
.term-big{position:fixed;inset:8px;z-index:200;display:flex;flex-direction:column;margin:0!important;max-width:none!important;overflow:auto}
.term-big .term-host{flex:1 1 auto;height:auto;min-height:8rem}
</style>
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
</head><body>
<div id="login-screen" class="lg-screen" hidden>
  <div id="login-card" class="lg-card">
    <h2 class="lg-title">KindleFlasher</h2>
    <form class="lg-form" id="login-form">
      <input class="lg-in" id="login-pw" type="password" autocomplete="current-password" placeholder="Root password of this PC" aria-label="Password" required>
      <button class="lg-btn" id="login-btn" type="submit">Log in</button>
    </form>
    <div id="login-err" class="lg-msg"></div>
  </div>
  <div class="lg-license">KindleFlasher · <a href="https://creativecommons.org/licenses/by-nc/4.0/" target="_blank" rel="noopener">CC BY-NC 4.0</a></div>
</div>
<header>
  <div class="hdr-left"><div class="logo">KindleFlasher</div><div class="logo-sub">Kindle Keyboard D00901</div></div>
  <div class="hdr-right"><div class="hdr-ver">v__VERSION__</div><button id="logout" type="button" hidden>Log out</button></div>
</header>
<div class="wrap" id="app" data-tab="steps" hidden>
  <div class="tabs" role="tablist"><button type="button" role="tab" id="tab-steps" aria-selected="true">Steps</button><button type="button" role="tab" id="tab-ssh" aria-selected="false">SSH</button></div>
  <div class="card only-ssh" id="sshbox">
    <h3>Get SSH running</h3>
    <div class="hint">SSH is how this PC logs in to the Kindle. These come first, on the Steps tab:</div>
    <div class="row" id="sshfirst"></div>
    <div class="hint" id="sshnext"></div>
  </div>
  <div class="card only-steps" id="settings">
    <h3>This Kindle</h3>
    <div class="hint" id="model-line"></div>
    <div class="err" style="margin:.4rem 0">Do not reset or deregister the Kindle. Amazon no longer lets this model register again.</div>
    <div class="row"><label for="s-version">Version line</label><input type="text" id="s-version" placeholder="3.3 (611680021)" autocomplete="off"><span class="hint">Home, Menu, Settings: at the bottom of the page</span></div>
    <div class="row"><label for="s-prefix">Serial starts with</label><input type="text" id="s-prefix" placeholder="B008" maxlength="4" autocomplete="off"><span class="hint">first four characters only</span></div>
    <div class="row"><label for="s-nic">Network port</label><select id="s-nic"></select><span class="hint">leave on automatic; used only at Connect over USB</span></div>
    <div class="row"><button id="b-save" class="go" type="button">Save</button><button id="b-look" type="button">Look for the Kindle</button><button id="b-eject" type="button">Eject the Kindle</button></div>
    <div class="hint" id="look" role="status"></div>
  </div>
  <div class="card only-steps" id="library">
    <h3>Files on this PC</h3>
    <div id="libview"></div>
  </div>
  <div id="steps" style="display:flex;flex-direction:column;gap:.7rem"></div>
  <div class="card only-ssh" id="termbox">
    <h3>Kindle terminal</h3>
    <div class="hint" id="termhint"></div>
    <div class="row"><button id="t-open" class="go" type="button" disabled>Open the terminal</button><button id="t-close" type="button" disabled>Close</button><button id="t-size" type="button" disabled>Fill the window</button><button id="t-copy" type="button" disabled>Copy</button><span class="hint" id="termnote" role="status"></span></div>
    <div class="term-host" id="termhost" hidden></div>
  </div>
  <div class="card" id="logbox">
    <h3>Live log</h3>
    <div id="jobline" class="hint"></div>
    <div class="bar" id="bar" hidden><div id="barfill"></div></div>
    <div class="hint" id="jstat" role="status"></div>
    <ul class="tests" id="jobtests"></ul>
    <pre id="log"></pre>
    <div class="row"><a href="/api/log/download" download style="color:var(--blue)">Download the log</a><button id="b-copylive" type="button">Copy last 200</button><span class="hint" id="copylivenote"></span></div>
    <div class="row"><button id="b-cancel" type="button" disabled>Cancel the running job</button><button id="b-restore" type="button">Restore this PC's network now</button><button id="b-reset" class="warn" type="button">Start over</button></div>
  </div>
  <div class="card" id="fullbox">
    <h3>Full log</h3>
    <div class="hint">Everything this tool did since it started (the last 5000 lines). The serial number is shortened. Copy it into a message when asking for help.</div>
    <pre id="fulllog"></pre>
    <div class="row"><button id="b-copylog" type="button">Copy last 200</button><a id="b-dllog" href="/api/log/download" download style="color:var(--blue)">Download the log</a><span class="hint" id="copynote"></span></div>
  </div>
  <div class="theme-row"><span class="theme-lbl">Theme</span><span class="theme-sw" role="group" aria-label="Page theme"><button type="button" class="theme-opt" data-theme-set="dark" aria-pressed="true">Dark</button><button type="button" class="theme-opt" data-theme-set="light" aria-pressed="false">Light</button></span></div>
</div>
<script>
var S=null,J=null,LIB=[],NICS=[],UI={skip:'',imp:''},last='',timer=null,busy=false;
var DESC={
preflight:'Checks that this PC can do the job: administrator rights, ssh, the network tools and disk space.',
kindle:'Plug the Kindle in with a USB cable that carries data, and open its drive once in the file manager. This checks that it is the right model and changes nothing.',
files:'Copies everything on the Kindle drive (books, documents, notes) to this PC and compares every file.',
firmware:'The jailbreak needs the last version, 3.4.3. Updates go in order: 3.3, 3.4, 3.4.2, 3.4.3. For each one: add the B008 file under Files on this PC, copy it to the Kindle, install it, then type the new version above and press Save. Charge the battery first.',
jailbreak:'Lets the Kindle accept files that Amazon did not make. Your books and the normal screens stay as they are.',
usbnet:'Adds SSH over the USB cable. After it is installed, plug the Kindle in again and run this step: it puts this PC\'s login key on the Kindle and closes the drive.',
connect:'Press Run, then on the Kindle Home page: type ;debugOn and press Enter, type ~usbNetwork and press Enter, then plug the cable in. The step waits 3 minutes for it.',
inside:'Logs in and reads the version, battery and storage, and gives the Kindle its own host keys instead of the ones every copy of USBNetwork shares.',
backup:'Reads the start-up area and the system partitions over the cable and compares each copy with the Kindle. This can take an hour. Keep the Kindle awake and do not unplug it. Nothing else should be installed before this passes. It is a checked copy; putting it back onto a Kindle is not part of this tool and has not been tested.',
finish:'Removes the temporary address from this PC. Then on the Kindle type ~usbNetwork to go back to USB drive mode, and ;debugOff.',
report:'Saves a report with every test and its result.'};
var CHIP={todo:'To do',running:'Running',pass:'Passed',fail:'Failed',skip:'Skipped'};
var HOWTO='After copying: unplug the cable, then on the Kindle press Home, Menu, Settings, Menu, Update Your Kindle. Leave it unplugged while it restarts.';
function $(id){return document.getElementById(id)}
function h(tag,props){var e=document.createElement(tag);props=props||{};for(var k in props){if(k==='text')e.textContent=props[k];else if(k==='cls')e.className=props[k];else if(k.slice(0,2)==='on')e.addEventListener(k.slice(2),props[k]);else if(props[k]!==false&&props[k]!==undefined)e.setAttribute(k,props[k])}
for(var i=2;i<arguments.length;i++){var c=arguments[i];if(c===null||c===undefined||c===false)continue;e.appendChild(typeof c==='string'?document.createTextNode(c):c)}return e}
async function api(method,url,body){var o={method:method,headers:{'X-Requested-With':'XMLHttpRequest'}};if(body!==undefined){o.headers['Content-Type']='application/json';o.body=JSON.stringify(body)}
var r=await fetch(url,o),j={};try{j=await r.json()}catch(e){}
if(r.status===401){showLogin();throw new Error('login required')}
if(!r.ok)throw new Error(j.message||r.statusText);return j}
function showLogin(){$('login-screen').hidden=false;$('app').hidden=true;$('logout').hidden=true;if(timer){clearTimeout(timer);timer=null}$('login-pw').focus()}
function showApp(){$('login-screen').hidden=true;$('app').hidden=false;$('logout').hidden=false}
async function doLogin(ev){ev.preventDefault();$('login-err').textContent='';$('login-btn').disabled=true;
try{await api('POST','/api/login',{password:$('login-pw').value});$('login-pw').value='';showApp();await boot()}catch(e){$('login-err').textContent=e.message}$('login-btn').disabled=false}
async function doLogout(){try{await api('POST','/api/logout',{})}catch(e){}if(TM.id){TM.alive=false;TM.id='';if(TM.term)TM.term.reset()}termBig(false);showLogin()}
function say(text,bad){$('jobline').textContent=text;$('jobline').className=bad?'err':'hint'}
async function act(fn){try{await fn();await refresh(true)}catch(e){say(e.message,true)}}
function fillSettings(){var s=S.settings;$('model-line').textContent=S.model;
var nic=$('s-nic');if(document.activeElement!==nic){nic.textContent='';nic.appendChild(h('option',{value:'',text:'(automatic)'}));NICS.forEach(function(n){nic.appendChild(h('option',{value:n.name,text:n.name+(n.wireless?' (Wi-Fi)':'')+(n.default_route?' - internet':'')}))});if(s.nic&&!NICS.some(function(n){return n.name===s.nic}))nic.appendChild(h('option',{value:s.nic,text:s.nic}));nic.value=s.nic}
[['s-version',s.version],['s-prefix',s.prefix]].forEach(function(p){var e=$(p[0]);if(document.activeElement!==e&&(e.value===''||e.value===e.dataset.saved)){e.value=p[1]}e.dataset.saved=p[1]})}
async function look(quiet){var j=await api('GET','/api/devices');NICS=j.nics;if(S)fillSettings();var t='';if(j.drives.length)t=j.drives.map(function(d){return d.path?('Kindle drive at '+d.path+(d.prefix?', serial starts with '+d.prefix:'')+', '+Math.round(d.free/1048576)+' MB free'):'The Kindle is connected, but its drive is not open. Click it once in the file manager.'}).join(' ');else if(j.usb_nic)t='The Kindle is in network mode, on port '+j.usb_nic+'.';else if(!quiet)t='No Kindle found. Check the cable, and wake the Kindle.';$('look').textContent=t}
function saveBody(){return{nic:$('s-nic').value,version:$('s-version').value.trim(),prefix:$('s-prefix').value.trim()}}
function settingsDirty(){var s=S.settings,b=saveBody();return b.nic!==s.nic||b.version!==s.version||b.prefix.toUpperCase()!==s.prefix}
function accept(r){S=r;[['s-version',S.settings.version],['s-prefix',S.settings.prefix]].forEach(function(p){$(p[0]).value=p[1];$(p[0]).dataset.saved=p[1]})}
async function saveIfDirty(){if(settingsDirty())accept(await api('POST','/api/settings',saveBody()))}
async function saveSettings(){await act(async function(){accept(await api('POST','/api/settings',saveBody()));say('Saved.')})}
function testItems(ul,tests){(tests||[]).forEach(function(t){ul.appendChild(h('li',{},h('span',{cls:'lv '+t.level,text:t.level}),h('span',{},h('span',{text:t.name}),t.detail?h('span',{cls:'dt',text:' - '+t.detail}):null)))});return ul}
function running(){return !!(J&&J.state==='running')}
function btn(label,fn,off,cls){return h('button',{type:'button',cls:cls||'',text:label,disabled:off||running()?'disabled':false,onclick:function(){act(async function(){await saveIfDirty();await fn()})}})}
function tick(key,label){return h('div',{cls:'row'},h('label',{style:'min-width:0'},h('input',{type:'checkbox',checked:S.settings[key]?'checked':false,onchange:function(e){var b={};b[key]=e.target.checked;act(async function(){S=await api('POST','/api/settings',b)})}}),' '+label))}
function inLib(kind){return LIB.some(function(f){return f.kind===kind})}
function placeRow(kind,o){var row=h('div',{cls:'row'}),p=S.placed;
if(kind!=='firmware'&&!inLib(kind))row.appendChild(btn('1. Download '+S.packages[kind].title,function(){return api('POST','/api/file/download',{kind:kind})}));
var ready=kind==='firmware'?!!S.next.name:inLib(kind);
row.appendChild(btn((kind==='firmware'?'Copy '+(S.next.name||'the next update'):'2. Copy it')+' to the Kindle',function(){return api('POST','/api/file/place',{kind:kind})},!ready||!!o.blocked));
if(p.kind===kind&&p.at)row.appendChild(h('span',{cls:'hint',text:p.name+' was copied '+new Date(p.at*1000).toLocaleString()}));return row}
function link(href,text){return h('a',{href:href,target:'_blank',rel:'noopener noreferrer',style:'color:var(--blue)',text:text})}
function extras(id,o,box){var st=S.steps[id].state;
if(id==='preflight'&&!S.windows&&S.missing.length)box.appendChild(h('div',{cls:'row'},btn('Install missing packages ('+S.missing.join(', ')+')',function(){return api('POST','/api/deps/install',{})})));
if(id==='firmware'){box.appendChild(h('div',{cls:'row'},link('https://www.amazon.com/gp/help/customer/display.html?nodeId=GX3VVAQS4DYDE5KE','Amazon: older updates'),link('https://www.amazon.com/gp/help/customer/display.html?nodeId=GKMQC26VQQMM8XSW','Amazon: 3.4.3')));
if(S.next.why&&st!=='pass')box.appendChild(h('div',{cls:'hint',text:'Next: '+S.next.why}));
box.appendChild(tick('unverified_ok','I downloaded the update files from Amazon, or accept the source I used'));box.appendChild(placeRow('firmware',o));box.appendChild(h('div',{cls:'hint',text:HOWTO}));
if(!o.blocked&&st!=='pass'&&st!=='skip')box.appendChild(h('div',{cls:'row'},h('input',{type:'text',id:'skipbox',placeholder:'type SKIP UPDATE to stay on this version',value:UI.skip,oninput:function(e){UI.skip=e.target.value}}),btn('Skip the update',function(){return api('POST','/api/step/skip',{step:'firmware',confirm:UI.skip})})))}
if(id==='jailbreak'||id==='usbnet'){box.appendChild(placeRow(id,o));box.appendChild(h('div',{cls:'hint',text:HOWTO}))}
if(id==='jailbreak')box.appendChild(tick('jb_ok','The Kindle said the update was successful'));
if(id==='backup')box.appendChild(tick('with_store','Also copy the 3 GB book partition (much slower; your files are already copied)'))}
var TAB=location.hash==='#ssh'?'ssh':'steps',SSH_STEPS=['jailbreak','usbnet','connect'],SSH_FIRST=['preflight','kindle','files','firmware'];
function done(id){var t=S.steps[id].state;return t==='pass'||t==='skip'}
function stepTitle(id){return S.order.filter(function(o){return o.id===id})[0].title}
function goTab(t,id){TAB=t;$('app').dataset.tab=t;['steps','ssh'].forEach(function(x){$('tab-'+x).setAttribute('aria-selected',String(x===t))});history.replaceState(null,'',t==='ssh'?'#ssh':location.pathname);if(S){stepsView();termView()}if(id&&$('step-'+id))$('step-'+id).scrollIntoView({block:'center'});termFit()}
function sshView(){var box=$('sshfirst');box.textContent='';SSH_FIRST.forEach(function(id){var t=S.steps[id].state;box.appendChild(h('button',{type:'button',onclick:function(){goTab('steps',id)}},stepTitle(id)+' ',h('span',{cls:'chip '+t,text:CHIP[t]||t})))});
var left=SSH_FIRST.concat(SSH_STEPS).filter(function(id){return !done(id)})[0],link=!!S.net.added;
$('sshnext').textContent=left?'Next: '+stepTitle(left)+(SSH_FIRST.indexOf(left)>=0?', on the Steps tab.':', below.'):link?'SSH is running. Open the terminal below.':'SSH is installed, but the Kindle is not connected now. Run '+stepTitle('connect')+' again.'}
function stepsView(){sshView();var box=$('steps'),f=document.activeElement&&document.activeElement.id,n=0;box.textContent='';
S.order.forEach(function(o){n++;if(TAB==='ssh'&&SSH_STEPS.indexOf(o.id)<0)return;var s=S.steps[o.id],id=o.id,card=h('div',{cls:'step st-'+s.state,id:'step-'+id});
card.appendChild(h('div',{cls:'shead'},h('span',{cls:'num',text:String(n)}),h('span',{cls:'stitle',text:o.title}),h('span',{cls:'chip '+s.state,text:CHIP[s.state]||s.state})));
var body=h('div',{cls:'sbody'},h('div',{cls:'hint',text:DESC[id]}));extras(id,o,body);
body.appendChild(h('div',{cls:'row'},btn(s.state==='pass'?'Run again':'Run this step',function(){return api('POST','/api/step/run',{step:id})},!!o.blocked,'go')));
if(o.blocked&&s.state==='todo')body.appendChild(h('div',{cls:'locked',text:'Locked: '+o.blocked}));
if(id==='report'&&S.report.txt)body.appendChild(h('a',{href:'/api/report',text:'Download the report',style:'color:var(--blue)'}));
if(s.tests.length)body.appendChild(testItems(h('ul',{cls:'tests'}),s.tests));
card.appendChild(body);box.appendChild(card)});
if(f==='skipbox'&&$(f))$(f).focus()}
function libView(){var d=$('libview'),f=document.activeElement&&document.activeElement.id;d.textContent='';
if(!LIB.length)d.appendChild(h('div',{cls:'hint',text:'None yet. The jailbreak and USBNetwork files are downloaded in their steps; Amazon\'s update files you download in your browser and add here.'}));
else{var t=h('table',{},h('tr',{},h('th',{text:'File'}),h('th',{text:'From'}),h('th',{text:'Known hash'}),h('th',{text:''})));LIB.forEach(function(x){t.appendChild(h('tr',{},h('td',{text:x.name,title:x.sha256,style:'word-break:break-all'}),h('td',{text:x.source}),h('td',{text:x.verified?'matches':'none published'}),h('td',{},btn('Remove',function(){return api('POST','/api/file/remove',{name:x.name})}))))});d.appendChild(t)}
d.appendChild(h('div',{cls:'row'},h('input',{type:'text',id:'impbox','aria-label':'Path of a file on this PC',placeholder:'/home/you/Downloads/Update_kindle_3.4_B008.bin',value:UI.imp,oninput:function(e){UI.imp=e.target.value},style:'flex:1 1 14rem'}),btn('Add a file',function(){return api('POST','/api/file/import',{path:UI.imp})})));
if(f==='impbox'&&$(f))$(f).focus()}
var FULL={seq:0,lines:[]};
async function fullLog(){try{var j=await api('GET','/api/log?since='+FULL.seq);if(j.seq<FULL.seq){FULL={seq:0,lines:[]};return}
if(j.lines.length){FULL.lines=FULL.lines.concat(j.lines);if(FULL.lines.length>5000)FULL.lines=FULL.lines.slice(-5000);var pre=$('fulllog');var atEnd=pre.scrollTop+pre.clientHeight>=pre.scrollHeight-30;pre.textContent=FULL.lines.join('\n');if(atEnd)pre.scrollTop=pre.scrollHeight}FULL.seq=j.seq}catch(e){}}
async function copyLast(all,what,noteId){var lines=all.slice(-200);var note=$(noteId);if(!lines.length){note.textContent='The log is empty.';return}
var text='== KindleFlasher __VERSION__ · '+what+' · '+location.hostname+' · last '+lines.length+(lines.length===1?' line':' lines')+' · copied '+new Date().toLocaleString()+' ==\n'+lines.join('\n')+'\n';
try{await navigator.clipboard.writeText(text);note.textContent='Copied '+lines.length+' lines.'}catch(e){var t=document.createElement('textarea');t.value=text;document.body.appendChild(t);t.select();var ok=false;try{ok=document.execCommand('copy')}catch(e2){}t.remove();note.textContent=ok?'Copied '+lines.length+' lines.':'Copy was blocked; use Download the log.'}}
function copyLog(){return copyLast(FULL.lines,'full log','copynote')}
function copyLive(){return copyLast((J&&J.log)||[],'live log','copylivenote')}
function logView(){var lines=(J&&J.log)||[];var pre=$('log');var atEnd=pre.scrollTop+pre.clientHeight>=pre.scrollHeight-30;pre.textContent=lines.join('\n');if(atEnd)pre.scrollTop=pre.scrollHeight;
var run=running();$('b-cancel').disabled=!run;$('b-restore').disabled=run;$('b-reset').disabled=run;var p=J&&J.progress;$('bar').hidden=!(run&&p&&p.total);if(p&&p.total)$('barfill').style.width=Math.min(100,Math.round(100*p.done/p.total))+'%';
$('jstat').textContent=run?(J.status||(p&&p.total>1048576?Math.round(p.done/1048576)+' of '+Math.round(p.total/1048576)+' MB':'')):'';
var jt=$('jobtests');jt.textContent='';if(J&&!run&&J.kind!=='step')testItems(jt,J.tests);
if(run)say('Running: '+(J.step||J.kind)+'...');else if(J&&J.state==='failed')say('The last job failed. The red lines say why.',true);else if(J&&J.state==='done')say('Last job finished.')}
async function refresh(force){if(busy)return;busy=true;if(timer){clearTimeout(timer);timer=null}try{var a=await Promise.all([api('GET','/api/state'),api('GET','/api/job'),api('GET','/api/library')]);S=a[0];J=a[1];LIB=a[2].files;
var sig=JSON.stringify([S,LIB,J.id,J.state]);showApp();fillSettings();if(sig!==last||force){last=sig;stepsView();libView()}termView();logView()}catch(e){if(e.message!=='login required')say(e.message,true)}busy=false;
if(!$('app').hidden){if(timer)clearTimeout(timer);timer=setTimeout(function(){refresh(false)},running()?1000:4000)}}
var TM={id:'',pos:0,term:null,fit:null,alive:false,queue:Promise.resolve(),size:'',lib:null};
function termNote(t){$('termnote').textContent=t}
function termLib(){if(TM.lib)return TM.lib;TM.lib=new Promise(function(ok,bad){document.head.appendChild(h('link',{rel:'stylesheet',href:'/static/xterm.css'}));
function get(src,next){var e=h('script',{src:src});e.onload=next;e.onerror=function(){TM.lib=null;bad(new Error('the terminal page part did not load; try again'))};document.head.appendChild(e)}
get('/static/xterm.js',function(){get('/static/addon-fit.js',ok)})});return TM.lib}
function termView(){var link=!!(S&&S.net&&S.net.added);$('t-open').disabled=!link||TM.alive;$('t-close').disabled=!TM.alive;$('t-size').disabled=!TM.term;$('t-copy').disabled=!TM.term;
$('termhint').textContent=!link?'Run Connect over USB first. Then this opens a root shell on the Kindle, over ssh.':S.backup&&S.backup.folder?'A root shell on the Kindle. The system is read-only until you type mntroot rw; type mntroot ro when you are done.':'A root shell on the Kindle. There is no system backup yet: look around, but change nothing until that step passes.'}
function termFit(){if(!TM.fit||$('termhost').hidden||!$('termhost').offsetParent)return;try{TM.fit.fit()}catch(e){return}var z=TM.term.rows+'x'+TM.term.cols;if(TM.alive&&z!==TM.size){TM.size=z;api('POST','/api/term/resize',{id:TM.id,rows:TM.term.rows,cols:TM.term.cols}).catch(function(){})}}
function termSend(d){var id=TM.id;if(!TM.alive)return;for(var i=0;i<d.length;i+=2000)(function(part){TM.queue=TM.queue.then(function(){return api('POST','/api/term/input',{id:id,data:part})}).catch(function(e){if(TM.id===id)termNote(e.message)})})(d.slice(i,i+2000))}
async function termShow(){await termLib();$('termhost').hidden=false;if(!TM.term){TM.term=new Terminal({cursorBlink:true,fontSize:14,scrollback:3000,fontFamily:'ui-monospace,Menlo,Consolas,"DejaVu Sans Mono",monospace',theme:{background:'#000000',foreground:'#e6edf3',cursor:'#ffd040'}});TM.fit=new FitAddon.FitAddon();TM.term.loadAddon(TM.fit);TM.term.open($('termhost'));TM.term.onData(termSend)}try{TM.fit.fit()}catch(e){}}
function termStart(id){TM.id=id;TM.pos=0;TM.alive=true;TM.size='';TM.queue=Promise.resolve();TM.term.reset();termNote('Connected. The Kindle is slow: the first line can take half a minute.');termView();termFit();termRead(id);TM.term.focus()}
async function termOpen(){termNote('Opening...');$('t-open').disabled=true;try{await termShow();var j=await api('POST','/api/term/open',{rows:TM.term.rows,cols:TM.term.cols});termStart(j.id)}catch(e){termNote(e.message);termView()}}
function termEnd(why){TM.alive=false;TM.id='';termNote('Closed'+(why?': '+why:'')+'.');if(TM.term)TM.term.write('\r\n[closed'+(why?': '+why:'')+']\r\n');termView()}
async function termRead(id){var fails=0;while(TM.id===id){try{var j=await api('GET','/api/term/read?id='+id+'&after='+TM.pos);if(TM.id!==id)return;fails=0;if(j.data){TM.term.write(Uint8Array.from(atob(j.data),function(c){return c.charCodeAt(0)}));termNote('Connected.')}TM.pos=j.pos;if(!j.alive)return termEnd(j.why)}catch(e){if(TM.id!==id)return;if(e.message==='login required'||e.message.indexOf('no longer open')>=0||++fails>5)return termEnd(e.message);await new Promise(function(ok){setTimeout(ok,1500)})}}}
function termBig(on){$('termbox').classList.toggle('term-big',on);document.body.style.overflow=on?'hidden':'';$('t-size').textContent=on?'Back to the page':'Fill the window';termFit();if(TM.term&&on)TM.term.focus()}
async function termCopy(){var t=TM.term.getSelection(),what='the selection';if(!t){what='the last 200 lines';var b=TM.term.buffer.active,out=[];for(var i=Math.max(0,b.length-400);i<b.length;i++){var l=b.getLine(i);if(l.isWrapped&&out.length)out[out.length-1]+=l.translateToString(true);else out.push(l.translateToString(true))}t=out.join('\n').replace(/\s+$/,'').split('\n').slice(-200).join('\n')}try{await navigator.clipboard.writeText(t);termNote('Copied '+what+'.')}catch(e){termNote('The browser did not allow copying.')}}
async function termAgain(){if(S&&S.term&&S.term.id&&!TM.alive){try{await termShow();termStart(S.term.id)}catch(e){termNote(e.message)}}}
async function boot(){goTab(TAB);await refresh(true);termAgain();try{await look(true)}catch(e){}}
$('login-form').addEventListener('submit',doLogin);$('logout').addEventListener('click',doLogout);
$('b-save').addEventListener('click',saveSettings);$('b-copylog').addEventListener('click',copyLog);$('b-copylive').addEventListener('click',copyLive);
setInterval(function(){if(!$('app').hidden)fullLog()},2000);
['s-version','s-prefix'].forEach(function(id){$(id).addEventListener('keydown',function(e){if(e.key==='Enter')saveSettings()})});
$('b-look').addEventListener('click',function(){act(function(){return look(false)})});
$('b-eject').addEventListener('click',function(){act(function(){return api('POST','/api/eject',{})})});
$('b-cancel').addEventListener('click',function(){act(function(){return api('POST','/api/job/cancel',{})})});
$('b-restore').addEventListener('click',function(){act(async function(){var j=await api('POST','/api/net/restore',{});$('look').textContent=j.ok?'This PC\'s network is back to normal.':'Not fully restored: '+j.tests.filter(function(t){return t.level==='fail'}).map(function(t){return t.name}).join('; ')})});
$('tab-steps').addEventListener('click',function(){goTab('steps')});$('tab-ssh').addEventListener('click',function(){goTab('ssh')});
$('t-open').addEventListener('click',termOpen);$('t-close').addEventListener('click',function(){api('POST','/api/term/close',{id:TM.id}).catch(function(e){termNote(e.message)})});
$('t-size').addEventListener('click',function(){termBig(!$('termbox').classList.contains('term-big'))});$('t-copy').addEventListener('click',termCopy);window.addEventListener('resize',termFit);
$('b-reset').addEventListener('click',function(){if(confirm('Forget every step and start again? Files and backups on this PC are kept.'))act(function(){return api('POST','/api/reset',{})})});
boot();
</script>
</body></html>
"""


if __name__ == "__main__":
    sys.exit(main())
