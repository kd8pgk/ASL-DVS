#!/usr/bin/env python3
# -*- coding: utf-8 -*-
VERSION = "0.1.1"

import argparse
import atexit
import hashlib
import hmac
import http.client
import io
import ipaddress
import json
import os
import re
import secrets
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
    if busy:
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
    return view


GET_ROUTES = {
    "/api/state": "get_state",
    "/api/devices": "get_devices",
    "/api/library": "get_library",
    "/api/job": "get_job",
    "/api/log": "get_log",
    "/api/log/download": "get_log_download",
    "/api/report": "get_report",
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

    def authed(self):
        token = sess_token_from(self.headers.get("Cookie"), _SESSION_COOKIE_NAME)
        with SESS_LOCK:
            ok, renew, _left = sess_check(SESS_STORE, token, sess_policy(SESS_TIER), now(), stamp=auth_stamp())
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
        if not self.authed():
            return self.send_json(401, {"message": "login required", "login": True})
        try:
            getattr(self, name)(urllib.parse.parse_qs(parsed.query))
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
        net_restore_quiet()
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
<div class="wrap" id="app" hidden>
  <div class="card" id="settings">
    <h3>This Kindle</h3>
    <div class="hint" id="model-line"></div>
    <div class="err" style="margin:.4rem 0">Do not reset or deregister the Kindle. Amazon no longer lets this model register again.</div>
    <div class="row"><label for="s-version">Version line</label><input type="text" id="s-version" placeholder="3.3 (611680021)" autocomplete="off"><span class="hint">Home, Menu, Settings: at the bottom of the page</span></div>
    <div class="row"><label for="s-prefix">Serial starts with</label><input type="text" id="s-prefix" placeholder="B008" maxlength="4" autocomplete="off"><span class="hint">first four characters only</span></div>
    <div class="row"><label for="s-nic">Network port</label><select id="s-nic"></select><span class="hint">leave on automatic; used only at Connect over USB</span></div>
    <div class="row"><button id="b-save" class="go" type="button">Save</button><button id="b-look" type="button">Look for the Kindle</button><button id="b-eject" type="button">Eject the Kindle</button></div>
    <div class="hint" id="look" role="status"></div>
  </div>
  <div class="card" id="library">
    <h3>Files on this PC</h3>
    <div id="libview"></div>
  </div>
  <div id="steps" style="display:flex;flex-direction:column;gap:.7rem"></div>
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
async function doLogout(){try{await api('POST','/api/logout',{})}catch(e){}showLogin()}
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
function stepsView(){var box=$('steps'),f=document.activeElement&&document.activeElement.id,n=0;box.textContent='';
S.order.forEach(function(o){n++;var s=S.steps[o.id],id=o.id,card=h('div',{cls:'step st-'+s.state,id:'step-'+id});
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
var sig=JSON.stringify([S,LIB,J.id,J.state]);showApp();fillSettings();if(sig!==last||force){last=sig;stepsView();libView()}logView()}catch(e){if(e.message!=='login required')say(e.message,true)}busy=false;
if(!$('app').hidden){if(timer)clearTimeout(timer);timer=setTimeout(function(){refresh(false)},running()?1000:4000)}}
async function boot(){await refresh(true);try{await look(true)}catch(e){}}
$('login-form').addEventListener('submit',doLogin);$('logout').addEventListener('click',doLogout);
$('b-save').addEventListener('click',saveSettings);$('b-copylog').addEventListener('click',copyLog);$('b-copylive').addEventListener('click',copyLive);
setInterval(function(){if(!$('app').hidden)fullLog()},2000);
['s-version','s-prefix'].forEach(function(id){$(id).addEventListener('keydown',function(e){if(e.key==='Enter')saveSettings()})});
$('b-look').addEventListener('click',function(){act(function(){return look(false)})});
$('b-eject').addEventListener('click',function(){act(function(){return api('POST','/api/eject',{})})});
$('b-cancel').addEventListener('click',function(){act(function(){return api('POST','/api/job/cancel',{})})});
$('b-restore').addEventListener('click',function(){act(async function(){var j=await api('POST','/api/net/restore',{});$('look').textContent=j.ok?'This PC\'s network is back to normal.':'Not fully restored: '+j.tests.filter(function(t){return t.level==='fail'}).map(function(t){return t.name}).join('; ')})});
$('b-reset').addEventListener('click',function(){if(confirm('Forget every step and start again? Files and backups on this PC are kept.'))act(function(){return api('POST','/api/reset',{})})});
boot();
</script>
</body></html>
"""


if __name__ == "__main__":
    sys.exit(main())
