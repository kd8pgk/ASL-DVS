#!/usr/bin/env python3
# -*- coding: utf-8 -*-
VERSION = "0.2.11"

import argparse
import atexit
import hashlib
import hmac
import http.client
import ipaddress
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP_NAME = "RouterFlasher"
DEFAULT_PORT = 5555
BIND_HOST = "127.0.0.1"
_SESSION_COOKIE_NAME = "routerflasher_session"
SESS_TIER = "strict"
SESS_STORE = {}
SESS_LOCK = threading.Lock()
LOCK_STATE = {}
AUTH_ACCOUNT = "root"
CSP = ("default-src 'self'; font-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
MAX_JSON = 64 * 1024
USER_AGENT = "RouterFlasher/" + VERSION
HTTP_CONNECT = http.client.HTTPConnection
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
    env = os.environ.get("ROUTERFLASHER_DIR")
    if env:
        return env
    if WINDOWS:
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "RouterFlasher")
    if is_admin():
        return "/var/lib/routerflasher"
    return os.path.join(os.path.expanduser("~"), ".local", "share", "routerflasher")


DATA_DIR = _data_dir()
LIB_DIR = os.path.join(DATA_DIR, "firmware")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
REPORT_DIR = os.path.join(DATA_DIR, "reports")
LIB_INDEX = os.path.join(LIB_DIR, "index.json")

OPENWRT_BASE = os.environ.get("ROUTERFLASHER_OPENWRT_BASE", "https://downloads.openwrt.org").rstrip("/")
GL_PAGES = [u for u in os.environ.get("ROUTERFLASHER_GL_PAGES", "https://dl.gl-inet.com/router/ar300m16").split(",") if u]
GL_FILE_BASE = os.environ.get("ROUTERFLASHER_GL_FILEBASE", "https://fw.gl-inet.com/firmware/ar300m/v1/").rstrip("/") + "/"
ALLOWED_SUFFIXES = ("openwrt.org", "gl-inet.com")
OVERRIDE_HOSTS = set()
for _u in [OPENWRT_BASE, GL_FILE_BASE] + GL_PAGES:
    if os.environ.get("ROUTERFLASHER_OPENWRT_BASE") or os.environ.get("ROUTERFLASHER_GL_PAGES") or os.environ.get("ROUTERFLASHER_GL_FILEBASE"):
        OVERRIDE_HOSTS.add(urllib.parse.urlsplit(_u).hostname or "")
OVERRIDE_HOSTS.discard("")
EXTRA_NICS = {n for n in os.environ.get("ROUTERFLASHER_EXTRA_NICS", "").split(",") if n}
MAX_FW_DOWNLOAD = 24 * 1024 * 1024
WAIT_DOWN_SEC = 90
WAIT_UP_SEC = 480
WAIT_UBOOT_SEC = 120
RECOVERY_SEC = 240
POLL_SEC = 5
MAX_PAGE = 2 * 1024 * 1024

PROFILES = {
    "ar300m16": {
        "title": "GL.iNet GL-AR300M16",
        "flash": "NOR 16 MB (no NAND)",
        "gl_re": r"^openwrt-ar300m16-[A-Za-z0-9._-]+\.bin$",
        "openwrt_re": r"^openwrt-[A-Za-z0-9._-]+-ath79-generic-glinet_gl-ar300m(?:16|-nor)-squashfs-sysupgrade\.bin$",
        "openwrt_ids": ("glinet_gl-ar300m16", "glinet_gl-ar300m-nor"),
        "model_re": r"ar300m",
        "forbid_mtd_re": r"nand",
        "min_size": 2 * 1024 * 1024,
        "max_size": 0xFC0000,
        "stock_ip": "192.168.8.1",
        "openwrt_ip": "192.168.1.1",
        "uboot_ip": "192.168.1.1",
        "pc_ip": "192.168.1.2",
        "pc_prefix": 24,
        "skip_mtd": ("rootfs", "kernel", "rootfs_data"),
        "must_mtd": ("art",),
        "pinned": [{"name": "openwrt-ar300m16-3.216-0321-1679391734.bin", "version": "3.216"}],
    },
}
PROFILE_ID = "ar300m16"

STEP_DEFS = [
    {"id": "preflight", "title": "Check this PC", "only": ""},
    {"id": "locate", "title": "Find the router", "only": ""},
    {"id": "firmware", "title": "Firmware", "only": ""},
    {"id": "network", "title": "Method and network", "only": ""},
    {"id": "backup", "title": "Back up the router", "only": "A"},
    {"id": "stage", "title": "Prepare the router", "only": ""},
    {"id": "flash", "title": "Flash", "only": ""},
    {"id": "wait", "title": "Wait for the router", "only": ""},
    {"id": "verify", "title": "Verify", "only": ""},
    {"id": "restore", "title": "Restore this PC's network", "only": ""},
    {"id": "report", "title": "Report", "only": ""},
]
STEP_IDS = [s["id"] for s in STEP_DEFS]

STATE_LOCK = threading.RLock()
STATE = {}
SECRET = {"password": ""}
JOB_LOCK = threading.Lock()
JOB = {"id": 0, "step": "", "kind": "", "state": "idle", "log": [], "progress": None, "status": "", "started": 0.0, "ended": 0.0}
CANCEL = threading.Event()
LOOKUP_CACHE = {"t": 0.0, "items": [], "errors": {}, "offline": ""}
NET_TIMER = {"timer": None}
NET_KEEP_SEC = 1800
NET_BUSY_SEC = 300
PARTIAL = ".incomplete"


def now():
    return time.time()


def fresh_state():
    return {
        "settings": {"nic": "", "router_ip": "", "method": "", "fw": "", "label_ok": False,
                     "unverified_ok": False, "profile": PROFILE_ID},
        "steps": {s["id"]: {"state": "todo", "tests": [], "at": 0.0, "secs": 0.0} for s in STEP_DEFS},
        "locate": {},
        "net": {},
        "backup": {},
        "flash": {},
        "wait": {},
        "verify": {},
    }


def state_reset():
    with STATE_LOCK:
        STATE.clear()
        STATE.update(fresh_state())
    SECRET["password"] = ""


def profile():
    return PROFILES[PROFILE_ID]


def popen_kw():
    return {"creationflags": 0x08000000} if WINDOWS else {}


LOG_LOCK = threading.Lock()
LOG = {"seq": 0, "lines": [], "max": 5000, "file_max": 2 * 1024 * 1024}


def log_redact(text):
    text = str(text)
    pw = SECRET.get("password") if "SECRET" in globals() else ""
    if pw and len(pw) >= 3:
        text = text.replace(pw, "***")
    return text.replace("\r", "")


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
            path = os.path.join(DATA_DIR, "routerflasher.log")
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
    tests.append({"name": name, "level": level, "detail": str(detail)[:600]})
    jlog("%s: %s%s" % (level.upper(), name, (" - " + str(detail)[:200]) if detail else ""))
    return ok is not False


def ensure_dirs():
    for d in (DATA_DIR, LIB_DIR, BACKUP_DIR, REPORT_DIR):
        os.makedirs(d, mode=0o700, exist_ok=True)


def valid_nic(name):
    if WINDOWS:
        return bool(re.match(r"^\w[\w .()#-]{0,63}$", name or ""))
    return bool(re.match(r"^[A-Za-z0-9_.:-]{1,15}$", name or ""))


def valid_ip(text):
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return False
    return ip.version == 4 and (ip.is_private or ip.is_link_local) and not ip.is_loopback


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


def nic_gateways(name):
    if WINDOWS:
        return list((nic_info(name) or {}).get("gateways", []))
    found = []
    for r in ip_json("route", "show", "dev", name):
        gw = r.get("gateway")
        if gw and gw not in found:
            found.append(gw)
    return found


def nic_subnets(name):
    nets = []
    n = nic_info(name)
    for a in (n["addrs"] if n else []):
        try:
            nets.append(ipaddress.ip_interface(a).network)
        except ValueError:
            pass
    return nets


def neigh_mac(ip, nic=""):
    if WINDOWS:
        rc, out = run(["arp", "-a", ip], 8)
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] == ip and re.match(r"^([0-9a-fA-F]{2}-){5}[0-9a-fA-F]{2}$", parts[1]):
                return parts[1].replace("-", ":").lower()
        return ""
    argv = ["neigh", "show", ip] + (["dev", nic] if nic else [])
    for e in ip_json(*argv):
        if e.get("lladdr"):
            return e["lladdr"].lower()
    return ""


def neighbour_ok(ip, mac):
    if not valid_ip(ip) or ip.endswith(".255") or ip.endswith(".0"):
        return False
    mac = (mac or "").lower().replace("-", ":")
    return bool(re.match(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$", mac)) and mac not in ("00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff")


def nic_neighbours(n):
    out = []
    if WINDOWS:
        idx = n.get("index")
        if not isinstance(idx, int):
            return out
        rows = ps_json("Get-NetNeighbor -InterfaceIndex %d -AddressFamily IPv4 -ErrorAction SilentlyContinue | "
                       "Select-Object IPAddress,LinkLayerAddress,@{n='State';e={[string]$_.State}}" % idx, 15)
        for r in (rows if isinstance(rows, list) else [rows] if isinstance(rows, dict) else []):
            ip, mac, state = str(r.get("IPAddress") or ""), str(r.get("LinkLayerAddress") or ""), str(r.get("State") or "")
            if state not in ("Unreachable", "Incomplete", "Permanent") and neighbour_ok(ip, mac):
                out.append({"ip": ip, "mac": mac.replace("-", ":").lower(), "state": state})
        return out
    for e in ip_json("neigh", "show", "dev", n["name"]):
        ip, mac = str(e.get("dst") or ""), str(e.get("lladdr") or "")
        state = " ".join(e.get("state") or [])
        if not re.search(r"FAILED|INCOMPLETE|NOARP|PERMANENT", state) and neighbour_ok(ip, mac):
            out.append({"ip": ip, "mac": mac.lower(), "state": state})
    return out


def nm_port_state(n):
    if WINDOWS:
        if n.get("dhcp"):
            return True, "Windows asks for an address automatically (DHCP is on) on %s" % n["name"]
        return None, ("%s has a fixed address set; in Settings > Network > Ethernet > IP assignment choose Automatic (DHCP)" % n["name"])
    if not have("nmcli"):
        return None, ""
    rc, out = run(["nmcli", "-t", "-f", "DEVICE,STATE,CONNECTION", "device", "status"], 8)
    row = None
    for line in out.splitlines():
        parts = re.split(r"(?<!\\):", line)
        if len(parts) >= 3 and parts[0] == n["name"]:
            row = (parts[1], parts[2].replace("\\:", ":"))
    if rc != 0 or not row:
        return None, "NetworkManager does not list %s" % n["name"]
    state, conn = row
    if state == "unmanaged":
        return None, ("NetworkManager ignores %s (unmanaged), so nothing asks the router for an address; "
                      "run: sudo nmcli device set %s managed yes" % (n["name"], n["name"]))
    if state.startswith("connecting"):
        return None, "NetworkManager is still asking for an address on %s (%s)" % (n["name"], state)
    if state != "connected" or not conn or conn == "--":
        return None, ("no connection is active on %s (%s); run: sudo nmcli device connect %s"
                      % (n["name"], state or "unknown", n["name"]))
    rc, method = run(["nmcli", "-g", "ipv4.method", "connection", "show", conn], 8)
    method = method.strip()
    if rc == 0 and method == "manual":
        return None, ("connection '%s' on %s uses a fixed address (manual) and does not ask the router; "
                      "set it to Automatic (DHCP) in the network settings" % (conn, n["name"]))
    return True, "connection '%s' on %s, IPv4 method %s" % (conn, n["name"], method or "unknown")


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


def http_conn(ip, port, timeout, nic=None):
    conn = HTTP_CONNECT(ip, port, timeout=timeout)
    n = probe_nic(nic)
    if n and type(conn) is http.client.HTTPConnection:
        conn._create_connection = lambda addr, t=None, src=None: bound_socket(addr, timeout if t is None else t, n)
    return conn


def ping(ip, count=1, wait=1, nic=None):
    n = probe_nic(nic)
    if WINDOWS:
        src = nic_source(n, ip) if n else ""
        rc, out = run(["ping", "-n", str(count), "-w", str(wait * 1000)] + (["-S", src] if src else []) + [ip], wait * count + 6)
        return rc == 0 and "ttl=" in out.lower()
    return run(["ping", "-c", str(count), "-W", str(wait)] + (["-I", n] if n else []) + [ip], wait * count + 4)[0] == 0


def tcp_open(ip, port, timeout=0.8, nic=None):
    try:
        bound_socket((ip, port), timeout, probe_nic(nic)).close()
        return True
    except OSError:
        return False


def http_peek(ip, port=80, path="/", timeout=3.0, limit=16384, nic=None):
    try:
        conn = http_conn(ip, port, timeout, nic)
        conn.request("GET", path, headers={"User-Agent": USER_AGENT, "Connection": "close"})
        resp = conn.getresponse()
        body = resp.read(limit)
        info = {"status": resp.status, "location": resp.getheader("Location") or "",
                "server": resp.getheader("Server") or "", "body": body.decode("utf-8", "replace")}
        conn.close()
        return info
    except (OSError, http.client.HTTPException):
        return None


def classify(probe):
    web = probe.get("web")
    ssh = probe["ports"].get("22", False)
    if web:
        low = (web["body"] + " " + web["location"]).lower()
        flat = low.replace("'", '"').replace(" ", "")
        if 'type="file"' in flat and not ssh and "luci" not in low:
            return "uboot"
        if "gl.inet" in low or "gl-inet" in low or "gl_inet" in low or "glinet" in low:
            return "stock_gl"
        if "luci" in low or "openwrt" in low:
            return "openwrt"
        return "unknown_web"
    if probe["ping"] or any(probe["ports"].values()):
        return "unknown_host"
    return "silent"


def probe_host(ip, nic=None):
    probe = {"ip": ip, "ping": ping(ip, nic=nic), "ports": {}, "web": None}
    for port in (22, 80, 443):
        probe["ports"][str(port)] = tcp_open(ip, port, nic=nic)
    if probe["ports"]["80"]:
        probe["web"] = http_peek(ip, nic=nic)
    probe["state"] = classify(probe)
    return probe


def probe_summary(p):
    return {"ip": p["ip"], "ping": p["ping"], "ports": p["ports"], "state": p["state"],
            "title": re.sub(r"\s+", " ", (re.search(r"<title[^>]*>(.*?)</title>", p["web"]["body"], re.I | re.S).group(1)
                                           if p["web"] and re.search(r"<title[^>]*>(.*?)</title>", p["web"]["body"], re.I | re.S) else ""))[:80]}


_ASKPASS = {"dir": None}
SSH_BASE = ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
            "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=4",
            "-o", "PreferredAuthentications=password,keyboard-interactive", "-o", "NumberOfPasswordPrompts=1"]
SSH_LEGACY = ["-o", "HostKeyAlgorithms=+ssh-rsa", "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
              "-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1"]


def askpass_name():
    return "askpass.cmd" if WINDOWS else "askpass.sh"


def askpass_text():
    if WINDOWS:
        return ('@"%s" -c "import os,sys;sys.stdout.write(os.environ.get(\'RF_PW\',\'\')+chr(10))"\r\n' % sys.executable)
    return "#!/bin/sh\nprintf '%s\\n' \"$RF_PW\"\n"


def askpass_path():
    d = _ASKPASS["dir"]
    if d is None:
        d = tempfile.mkdtemp(prefix="routerflasher-")
        p = os.path.join(d, askpass_name())
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(askpass_text())
        os.chmod(p, 0o700)
        _ASKPASS["dir"] = d
        atexit.register(shutil.rmtree, d, True)
    return os.path.join(d, askpass_name())


def ssh_base():
    return [x.replace("/dev/null", "NUL") for x in SSH_BASE] if WINDOWS else list(SSH_BASE)


def ssh_env(password):
    env = dict(os.environ)
    env["SSH_ASKPASS"] = askpass_path()
    env["SSH_ASKPASS_REQUIRE"] = "force"
    env.setdefault("DISPLAY", "routerflasher:0")
    env["RF_PW"] = password
    return env


def legacy_needed(text):
    return "no matching" in text.lower() or "unable to negotiate" in text.lower()


def ssh_run(host, password, command, timeout=30):
    out = ""
    for extra in ([], SSH_LEGACY):
        argv = ["ssh"] + ssh_base() + extra + ["root@" + host, command]
        try:
            p = subprocess.run(argv, capture_output=True, timeout=timeout, env=ssh_env(password), stdin=subprocess.DEVNULL, **popen_kw())
        except FileNotFoundError:
            return 127, "ssh not found"
        except subprocess.TimeoutExpired:
            return 124, "ssh timed out after %d s" % timeout
        out = (p.stdout + p.stderr).decode("utf-8", "replace")
        if p.returncode != 255 or not legacy_needed(out):
            return p.returncode, out
    return 255, out


def ssh_to_file(host, password, command, path, timeout=180):
    last = ""
    for extra in ([], SSH_LEGACY):
        argv = ["ssh"] + ssh_base() + extra + ["root@" + host, command]
        try:
            with open(path, "wb") as fh:
                p = subprocess.run(argv, stdout=fh, stderr=subprocess.PIPE, timeout=timeout, env=ssh_env(password),
                                   stdin=subprocess.DEVNULL, **popen_kw())
        except FileNotFoundError:
            return 127, "ssh not found"
        except subprocess.TimeoutExpired:
            return 124, "ssh timed out after %d s" % timeout
        last = p.stderr.decode("utf-8", "replace")
        if p.returncode != 255 or not legacy_needed(last):
            return p.returncode, last
    return 255, last


def push_file(host, password, local, remote, timeout=240):
    tried = []
    folder, base = os.path.split(os.path.abspath(local))
    for label, argv, stdin_file in (
        ("scp -O", ["scp", "-O"] + ssh_base() + [base, "root@%s:%s" % (host, remote)], None),
        ("scp", ["scp"] + ssh_base() + [base, "root@%s:%s" % (host, remote)], None),
        ("ssh pipe", ["ssh"] + ssh_base() + ["root@" + host, "cat > " + remote], local),
    ):
        for extra in ([], SSH_LEGACY):
            full = argv[:]
            if extra:
                at = full.index("-o")
                full[at:at] = extra
            try:
                if stdin_file:
                    with open(stdin_file, "rb") as fh:
                        p = subprocess.run(full, stdin=fh, capture_output=True, timeout=timeout, env=ssh_env(password),
                                           cwd=folder, **popen_kw())
                else:
                    p = subprocess.run(full, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, env=ssh_env(password),
                                       cwd=folder, **popen_kw())
            except FileNotFoundError:
                tried.append("%s: not installed" % label)
                break
            except subprocess.TimeoutExpired:
                tried.append("%s: timed out" % label)
                break
            text = (p.stdout + p.stderr).decode("utf-8", "replace").strip()
            if p.returncode == 0:
                return True, label, tried
            if p.returncode == 255 and legacy_needed(text) and not extra:
                continue
            tried.append("%s: %s" % (label, text[:160] or "rc %d" % p.returncode))
            break
    return False, "", tried


def parse_mtd(text):
    parts = []
    for m in re.finditer(r'^mtd(\d+):\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+"([^"]*)"', text, re.M):
        parts.append({"dev": int(m.group(1)), "size": int(m.group(2), 16), "name": m.group(4)})
    return parts


def image_checks(path, name, source):
    prof = profile()
    tests = []
    try:
        size = os.path.getsize(path)
    except OSError:
        tadd(tests, "File is present", False, path)
        return tests
    tadd(tests, "File is present", True, "%s, %d bytes" % (name, size))
    if name.lower().endswith(".img"):
        tadd(tests, "Image type", False, "this is an .img file for the NAND/NOR model; this router needs the .bin")
    else:
        tadd(tests, "Image type", name.lower().endswith(".bin"), ".bin" if name.lower().endswith(".bin") else "a .bin image is required")
    gl_ok = re.match(prof["gl_re"], name) is not None
    ow_ok = re.match(prof["openwrt_re"], name) is not None
    tadd(tests, "File name is for the %s" % prof["title"], gl_ok or ow_ok,
         ("GL.iNet image" if gl_ok else "OpenWrt image") if (gl_ok or ow_ok) else "expected openwrt-ar300m16-....bin (GL.iNet) or ...glinet_gl-ar300m16/nor...sysupgrade.bin (OpenWrt)")
    if "nand" in name.lower() or "lite" in name.lower():
        tadd(tests, "Not a NAND or Lite image", False, "the name says NAND or Lite")
    tadd(tests, "Size fits the 16 MB flash", prof["min_size"] <= size <= prof["max_size"],
         "%d bytes; allowed %d to %d" % (size, prof["min_size"], prof["max_size"]))
    try:
        with open(path, "rb") as fh:
            head = fh.read(4 * 1024 * 1024)
    except OSError as exc:
        tadd(tests, "Header can be read", False, exc)
        return tests
    low = head[:2048].lstrip().lower()
    if low.startswith(b"<!doctype") or low.startswith(b"<html") or low.startswith(b"{"):
        tadd(tests, "Looks like firmware, not a web page", False, "the file starts with text, not an image")
    elif head[:4] == b"\x27\x05\x19\x56" or b"hsqs" in head or b"sqsh" in head:
        tadd(tests, "Recognised image header", True, "uImage or squashfs marker found")
    else:
        tadd(tests, "Recognised image header", None, "no uImage or squashfs marker in the first 4 MB; check the source")
    return tests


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


def fetch_bytes(url, limit=MAX_PAGE, timeout=25):
    with open_url(url, timeout) as resp:
        data = resp.read(limit + 1)
    if len(data) > limit:
        raise ValueError("answer is too large")
    return data


def version_key(text):
    return tuple(int(x) for x in re.findall(r"\d+", text)[:4])


def openwrt_versions():
    found = []
    try:
        data = json.loads(fetch_bytes(OPENWRT_BASE + "/.versions.json").decode("utf-8", "replace"))
        found = [data.get("stable_version", "")] + list(data.get("versions_list", []))
    except (ValueError, OSError, urllib.error.URLError):
        found = []
    if not found:
        text = fetch_bytes(OPENWRT_BASE + "/releases/").decode("utf-8", "replace")
        found = re.findall(r'href="(\d+\.\d+\.\d+)/"', text)
    clean = sorted({v for v in found if re.match(r"^\d+\.\d+\.\d+$", v or "")}, key=version_key, reverse=True)
    return clean[:3]


def lookup_openwrt():
    items = []
    errors = []
    prof = profile()
    for v in openwrt_versions():
        base = "%s/releases/%s/targets/ath79/generic" % (OPENWRT_BASE, v)
        try:
            data = json.loads(fetch_bytes(base + "/profiles.json").decode("utf-8", "replace"))
        except (ValueError, OSError, urllib.error.URLError) as exc:
            errors.append("%s: %s" % (v, exc))
            continue
        for pid, p in (data.get("profiles") or {}).items():
            if pid not in prof["openwrt_ids"]:
                continue
            for img in p.get("images", []):
                name = img.get("name", "")
                if img.get("type") != "sysupgrade" or not re.match(prof["openwrt_re"], name) or not safe_name(name):
                    continue
                sha = str(img.get("sha256", "")).lower()
                sha = sha if re.match(r"^[0-9a-f]{64}$", sha) else ""
                items.append({"id": "openwrt:%s:%s" % (v, name), "source": "OpenWrt", "version": v, "name": name,
                              "url": base + "/" + name, "sha256": sha, "verified": bool(sha),
                              "note": "profile " + pid})
    return items, errors


def lookup_glinet():
    items = []
    seen = set()
    errors = []
    for page in GL_PAGES:
        try:
            text = fetch_bytes(page).decode("utf-8", "replace")
        except (ValueError, OSError, urllib.error.URLError) as exc:
            errors.append("%s: %s" % (page, exc))
            continue
        for m in re.finditer(r"(?:(https?://[^\s\"'<>]*?/))?(openwrt-ar300m16-[A-Za-z0-9._-]+\.bin)", text):
            name = m.group(2)
            if name in seen or not safe_name(name):
                continue
            seen.add(name)
            url = (m.group(1) or GL_FILE_BASE) + name
            if not allowed_url(url):
                continue
            tail = text[m.end(): m.end() + 600]
            sha = re.search(r"\b([0-9a-fA-F]{64})\b", tail)
            ver = re.match(r"^openwrt-ar300m16-(\d+(?:\.\d+)*)", name)
            items.append({"id": "glinet:" + name, "source": "GL.iNet", "version": ver.group(1) if ver else "",
                          "name": name, "url": url, "sha256": sha.group(1).lower() if sha else "",
                          "verified": bool(sha), "note": "from " + page})
    for pin in profile()["pinned"]:
        if pin["name"] in seen:
            continue
        items.append({"id": "glinet:" + pin["name"], "source": "GL.iNet", "version": pin["version"], "name": pin["name"],
                      "url": GL_FILE_BASE + pin["name"], "sha256": "", "verified": False,
                      "note": "known build; the vendor site did not list it, so it is not confirmed"})
    items.sort(key=lambda i: version_key(i["version"] or "0"), reverse=True)
    return items, errors


OFFLINE_RE = re.compile(r"name resolution|Name or service not known|getaddrinfo|Errno -[235]\b|11001|11004|"
                        r"Network is unreachable|No route to host|nodename nor servname", re.I)


def offline_hint(errors):
    if not errors or not all(OFFLINE_RE.search(e) for e in errors.values()):
        return ""
    prof = profile()
    routers = (prof["stock_ip"], prof["openwrt_ip"])
    try:
        nics = nic_list()
    except Exception:
        nics = []
    via = [n["name"] for n in nics if any(g in routers for g in n.get("gateways") or [])]
    if via:
        return ("This PC cannot reach the internet: its internet traffic goes to the router on %s (%s), and the router "
                "has no internet of its own. Unplug the cable from this PC for a moment so it goes back to its other "
                "connection (Wi-Fi), press Look up firmware online again and Download, then plug the cable back in and "
                "run this step. Or plug the router's WAN port into your home network, or use a file from this PC below."
                % (", ".join(via), ", ".join(sorted({g for n in nics if n["name"] in via for g in n["gateways"] if g in routers}))))
    return ("This PC cannot reach the internet (no name lookups). Connect it to your home network (Wi-Fi is fine) and "
            "press Look up firmware online again, or use a file from this PC below.")


def lookup_all(force=False):
    with STATE_LOCK:
        if not force and LOOKUP_CACHE["items"] and not LOOKUP_CACHE["errors"] and now() - LOOKUP_CACHE["t"] < 600:
            return {"items": LOOKUP_CACHE["items"], "errors": LOOKUP_CACHE["errors"], "offline": "", "cached": True}
    items, errors = [], {}
    try:
        ow, ow_err = lookup_openwrt()
        items += ow
        if ow_err and not ow:
            errors["OpenWrt"] = "; ".join(ow_err)[:300]
    except (ValueError, OSError, urllib.error.URLError, KeyError) as exc:
        errors["OpenWrt"] = str(exc)[:200]
    try:
        gl, gl_err = lookup_glinet()
        items += gl
        if gl_err:
            errors["GL.iNet"] = "; ".join(gl_err)[:300]
    except (ValueError, OSError) as exc:
        errors["GL.iNet"] = str(exc)[:200]
    offline = offline_hint(errors)
    if offline:
        items = [i for i in items if i["verified"] or i["source"] != "GL.iNet" or "known build" not in i.get("note", "")]
    with STATE_LOCK:
        LOOKUP_CACHE.update(t=now(), items=items, errors=errors, offline=offline)
    return {"items": items, "errors": errors, "offline": offline, "cached": False}


def lib_store(tmp, name, source, url, sha, expected, confirmed):
    ensure_dirs()
    files = lib_load()
    old = files.get(name)
    if old and old.get("sha256") and old["sha256"] != sha:
        jlog("WARNING: %s changed since it was first downloaded (was %s...)" % (name, old["sha256"][:12]))
    dest = lib_path(name)
    os.replace(tmp, dest)
    os.chmod(dest, 0o600)
    files[name] = {"source": source, "url": url, "sha256": sha, "added": int(now()),
                   "verified": bool(expected and expected == sha), "expected": expected or ""}
    lib_save(files)
    return files[name]


def job_download(item_id):
    with STATE_LOCK:
        item = next((i for i in LOOKUP_CACHE["items"] if i["id"] == item_id), None)
    tests = []
    if not tadd(tests, "Image is in the lookup list", item is not None, item_id):
        return tests
    name = item["name"]
    ensure_dirs()
    tmp = os.path.join(LIB_DIR, ".dl-" + secrets.token_hex(6))
    try:
        jlog("Downloading %s" % item["url"])
        total = 0
        h = hashlib.sha256()
        with open_url(item["url"], 40) as resp, open(tmp, "wb") as out:
            size = int(resp.headers.get("Content-Length") or 0)
            while True:
                if CANCEL.is_set():
                    raise InterruptedError("cancelled")
                chunk = resp.read(1 << 18)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_FW_DOWNLOAD:
                    raise ValueError("download is larger than %d MB" % (MAX_FW_DOWNLOAD >> 20))
                h.update(chunk)
                out.write(chunk)
                jprogress(total, size or total)
        sha = h.hexdigest()
        tadd(tests, "Download finished", True, "%d bytes, sha256 %s" % (total, sha))
        if item["sha256"]:
            tadd(tests, "SHA-256 matches the vendor's value", sha == item["sha256"],
                 "got %s, expected %s" % (sha, item["sha256"]))
        else:
            tadd(tests, "SHA-256 published by the vendor", None, "none found; the hash above is what we computed")
        tests += image_checks(tmp, name, item["source"])
        if not tests_ok(tests):
            return tests
        meta = lib_store(tmp, name, item["source"], item["url"], sha, item["sha256"], False)
        tadd(tests, "Saved to the firmware library", True, "%s (%s)" % (name, "verified" if meta["verified"] else "not verified"))
    except InterruptedError:
        tadd(tests, "Download", False, "cancelled")
    except (ValueError, OSError, urllib.error.URLError, http.client.HTTPException) as exc:
        tadd(tests, "Download", False, exc)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return tests


def job_import(path):
    tests = []
    try:
        real = os.path.realpath(path)
    except (OSError, ValueError):
        real = ""
    name = os.path.basename(real)
    if not tadd(tests, "File name is safe", safe_name(name), name):
        return tests
    if not tadd(tests, "Path is a regular file", os.path.isfile(real), real):
        return tests
    size = os.path.getsize(real)
    if not tadd(tests, "File is not larger than %d MB" % (MAX_FW_DOWNLOAD >> 20), size <= MAX_FW_DOWNLOAD, "%d bytes" % size):
        return tests
    tests += image_checks(real, name, "local file")
    if not tests_ok(tests):
        return tests
    ensure_dirs()
    tmp = os.path.join(LIB_DIR, ".dl-" + secrets.token_hex(6))
    try:
        shutil.copyfile(real, tmp)
        sha = sha256_file(tmp)
        lib_store(tmp, name, "local file", "", sha, "", False)
        tadd(tests, "Copied into the firmware library", True, "sha256 %s; not verified against a vendor value" % sha)
    except OSError as exc:
        tadd(tests, "Copy into the library", False, exc)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return tests


def uboot_form(ip):
    info = http_peek(ip, 80, "/", 4.0)
    if not info:
        return None
    body = info["body"]
    action = re.search(r"<form[^>]*\baction=[\"']?([^\"'\s>]*)", body, re.I)
    field = None
    for tag in re.findall(r"<input[^>]*>", body, re.I):
        if re.search(r"type=[\"']?file", tag, re.I):
            n = re.search(r"name=[\"']?([A-Za-z0-9_.-]+)", tag, re.I)
            if n:
                field = n.group(1)
    path = urllib.parse.urlsplit(action.group(1)).path if action and action.group(1) else "/"
    return (path if path.startswith("/") else "/" + path, field or "firmware")


def uboot_upload(ip, path):
    candidates = []
    form = uboot_form(ip)
    if form:
        candidates.append(form)
    for c in (("/index.html", "firmware"), ("/upload", "firmware"), ("/", "firmware")):
        if c not in candidates:
            candidates.append(c)
    with open(path, "rb") as fh:
        data = fh.read()
    name = os.path.basename(path)
    last = "no answer"
    for action, field in candidates:
        boundary = "----routerflasher" + secrets.token_hex(12)
        pre = ("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\n"
               "Content-Type: application/octet-stream\r\n\r\n" % (boundary, field, name)).encode()
        body = pre + data + ("\r\n--%s--\r\n" % boundary).encode()
        sent = 0
        try:
            conn = http_conn(ip, 80, 300)
            conn.putrequest("POST", action)
            conn.putheader("Content-Type", "multipart/form-data; boundary=" + boundary)
            conn.putheader("Content-Length", str(len(body)))
            conn.endheaders()
            while sent < len(body):
                piece = body[sent: sent + (1 << 16)]
                conn.send(piece)
                sent += len(piece)
                jprogress(sent, len(body))
            resp = conn.getresponse()
            text = resp.read(4096).decode("utf-8", "replace")
            status = resp.status
            conn.close()
        except (OSError, http.client.HTTPException) as exc:
            if sent >= len(body):
                return {"ok": True, "action": action, "field": field,
                        "detail": "upload sent in full; the router closed the connection (%s), which is normal while it flashes" % exc}
            last = "%s %s: %s" % ("POST", action, exc)
            continue
        if status in (404, 405, 400, 501):
            last = "POST %s answered %d" % (action, status)
            continue
        if re.search(r"fail|error|invalid|wrong|not support", text, re.I):
            return {"ok": False, "action": action, "field": field, "detail": "the router refused it: " + re.sub(r"<[^>]+>", " ", text)[:200].strip()}
        said = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text))).strip()
        return {"ok": True, "action": action, "field": field,
                "detail": "answered %d to POST %s%s" % (status, action, ("; the page says: " + said[:160]) if said else "")}
    return {"ok": False, "action": "", "field": "", "detail": last}


def net_before(nic):
    n = nic_info(nic)
    return list(n["addrs"]) if n else []


def renew_dhcp(nic):
    if WINDOWS:
        rc, out = run(["ipconfig", "/renew", nic], 60)
        WIN_NICS["t"] = 0.0
        return "ipconfig /renew" if rc == 0 else ""
    if have("nmcli"):
        rc, out = run(["nmcli", "device", "connect", nic], 25)
        if rc == 0:
            return "nmcli device connect"
    if have("dhcpcd"):
        rc, out = run(["dhcpcd", "-n", "-4", nic], 25)
        if rc != 0:
            rc, out = run(["dhcpcd", "-1", "-4", "-t", "20", nic], 30)
        if rc == 0:
            return "dhcpcd"
    if have("networkctl"):
        rc, out = run(["networkctl", "renew", nic], 15)
        if rc == 0:
            return "networkctl renew"
    if have("dhclient"):
        run(["dhclient", "-r", nic], 15)
        rc, out = run(["dhclient", "-1", nic], 40)
        if rc == 0:
            return "dhclient"
    return ""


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


def net_restore(quick=False):
    tests = []
    with STATE_LOCK:
        net = dict(STATE["net"])
    t = NET_TIMER.get("timer")
    if t:
        t.cancel()
        NET_TIMER["timer"] = None
    if not net.get("added"):
        tadd(tests, "No network change to undo", True, "this PC's network settings were never changed")
        return tests
    nic = net["nic"]
    done, out = addr_del(nic, net["added"], net.get("rec"))
    if WINDOWS:
        known = done or (nic_info(nic) is not None and not (net.get("rec") or {}).get("dhcp_was_on"))
    else:
        known = nic_info(nic) is not None or not os.path.exists("/sys/class/net/" + nic)
    if "Address not found" in out or (not done and known and net["added"] not in net_before(nic)):
        done, out = True, "it was already gone"
    tadd(tests, "Temporary address %s removed from %s" % (net["added"], nic), done,
         out.strip() or ("and the port is set to get its address automatically again" if (net.get("rec") or {}).get("dhcp_was_on") else ""))
    now_addrs = net_before(nic)
    tadd(tests, "Temporary address is gone", known and net["added"] not in now_addrs, (", ".join(now_addrs) or "no addresses") if known else "the port could not be checked; press Restore this PC's network now again")
    if quick:
        if tests_ok(tests):
            with STATE_LOCK:
                STATE["net"] = {}
            net_pending_clear()
        return tests
    method = renew_dhcp(nic)
    tadd(tests, "Address renewed from the network", True if method else None,
         method or "no DHCP client answered; reconnect the cable or restart networking")
    time.sleep(2)
    after = net_before(nic)
    lost = [a for a in net.get("before", []) if a not in after]
    if not lost:
        tadd(tests, "This PC has its own address on the port again", True, "same as before: %s" % (", ".join(after) or "none"))
    elif after:
        tadd(tests, "This PC has its own address on the port again", True,
             "%s now (was %s; the router's network can change with new firmware)" % (", ".join(after), ", ".join(lost)))
    else:
        tadd(tests, "This PC has its own address on the port again", None,
             "no address yet (was %s); it usually comes within a minute; if not, unplug the cable for a few seconds" % ", ".join(lost))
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


def ssh_failure_hint(out):
    low = out.lower()
    if "permission denied" in low:
        return "the router refused the password; use the password you set in its admin page"
    if "connection refused" in low:
        return "ssh is turned off on the router"
    if "timed out" in low or "no route" in low:
        return "the router did not answer on ssh"
    return out.strip()[:200] or "no output"


def ssh_check(host):
    rc, out = ssh_run(host, SECRET["password"], "echo rf-ok", 20)
    return rc == 0 and "rf-ok" in out, ssh_failure_hint(out) if not (rc == 0 and "rf-ok" in out) else "logged in as root"


def cur_settings():
    with STATE_LOCK:
        return dict(STATE["settings"])


def whereami(nic, extra=""):
    prof = profile()
    cands = []
    for ip in nic_gateways(nic) if nic else []:
        cands.append(ip)
    for ip in (extra, prof["stock_ip"], prof["openwrt_ip"], prof["uboot_ip"]):
        if ip and ip not in cands and valid_ip(ip):
            cands.append(ip)
    probes = []
    for ip in cands:
        if CANCEL.is_set():
            break
        probes.append(probe_host(ip, nic or None))
    if nic and is_admin() and not any(p["state"] != "silent" for p in probes):
        for p in list(probes):
            if CANCEL.is_set():
                break
            if any(ipaddress.ip_address(p["ip"]) in net for net in nic_subnets(nic)):
                continue
            temp = p["ip"].rsplit(".", 1)[0] + ".2/24"
            added, out, rec = addr_add(nic, temp)
            if not added:
                continue
            try:
                jlog("no address in %s's network on %s; probing it from %s for a moment" % (p["ip"], nic, temp))
                if WINDOWS:
                    time.sleep(3)
                q = probe_host(p["ip"], nic)
            finally:
                addr_del(nic, temp, rec)
            q["via"] = temp
            probes[probes.index(p)] = q
            if q["state"] != "silent":
                break
    return probes


def preflight_windows(tests):
    try:
        build = sys.getwindowsversion().build
    except AttributeError:
        build = 0
    tadd(tests, "Windows 11", True if build >= 22000 else None,
         "Windows build %d%s" % (build, "" if build >= 22000 else " (made for Windows 11; Windows 10 may work)"))
    tadd(tests, "Running as administrator", is_admin(),
         "" if is_admin() else "close it, open Terminal with Run as administrator and start it again; network changes need it")
    for tool, how in (("ssh", "Settings > System > Optional features > Add: OpenSSH Client"),
                      ("scp", "Settings > System > Optional features > Add: OpenSSH Client"),
                      ("ping", "part of Windows"), ("powershell", "part of Windows"), ("ipconfig", "part of Windows"),
                      ("arp", "part of Windows")):
        tadd(tests, "%s is installed" % tool, have(tool), "" if have(tool) else how)


def preflight_linux(tests):
    osr = {}
    for line in read_sys("/etc/os-release").splitlines():
        k, _, v = line.partition("=")
        osr[k] = v.strip('"')
    is13 = osr.get("ID") == "debian" and osr.get("VERSION_ID") == "13"
    tadd(tests, "Debian 13", True if is13 else None, osr.get("PRETTY_NAME", "unknown system") + ("" if is13 else " (made for Debian 13; other systems may work)"))
    tadd(tests, "Running as root", is_admin(), "start it with sudo; network changes need root" if not is_admin() else "")
    for tool, pkg in DEP_TOOLS:
        tadd(tests, "%s is installed" % tool, have(tool), "" if have(tool) else "package " + pkg)
    tadd(tests, "A DHCP client found (NetworkManager, dhcpcd, systemd-networkd or dhclient)",
         True if have_dhcp() else None,
         "needed only to get an address back after recovery mode" + ("" if have_dhcp() else "; package " + DHCP_PKG))
    miss = missing_packages()
    tadd(tests, "Packages this tool needs", True if not miss else (False if set(miss) - {DHCP_PKG} else None),
         "all installed" if not miss else "missing: %s. Press 'Install missing packages', or run: sudo apt install %s" % (", ".join(miss), " ".join(miss)))


DEP_TOOLS = (("ssh", "openssh-client"), ("scp", "openssh-client"), ("ping", "iputils-ping"), ("ip", "iproute2"))
DHCP_PKG = "dhcpcd-base"
APT_ALLOWED = ("openssh-client", "iputils-ping", "iproute2", DHCP_PKG)


def have_dhcp():
    return any(have(c) for c in ("nmcli", "dhcpcd", "networkctl", "dhclient"))


def ssh_too_old():
    rc, out = run(["ssh", "-V"], 5)
    m = re.search(r"OpenSSH_(?:for_Windows_)?(\d+)\.(\d+)", out)
    return bool(m) and (int(m.group(1)), int(m.group(2))) < (8, 4)


def missing_packages():
    if WINDOWS:
        return []
    out = []
    for tool, pkg in DEP_TOOLS:
        if not have(tool) and pkg not in out:
            out.append(pkg)
    if have("ssh") and "openssh-client" not in out and ssh_too_old():
        out.append("openssh-client")
    if not have_dhcp():
        out.append(DHCP_PKG)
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
        preflight_windows(tests)
    else:
        preflight_linux(tests)
    rc, out = run(["ssh", "-V"], 5)
    m = re.search(r"OpenSSH_(?:for_Windows_)?(\d+)\.(\d+)", out)
    tadd(tests, "ssh can take the password without a terminal (OpenSSH 8.4 or newer)",
         True if (m and (int(m.group(1)), int(m.group(2))) >= (8, 4)) else None, out.strip()[:80])
    try:
        ensure_dirs()
        free = shutil.disk_usage(DATA_DIR).free
        tadd(tests, "Disk space for firmware and backups", free >= 100 * 1024 * 1024, "%d MB free in %s" % (free >> 20, DATA_DIR))
    except OSError as exc:
        tadd(tests, "Data folder is writable", False, "%s: %s" % (DATA_DIR, exc))
    wired = [n for n in nic_list() if not n["wireless"]]
    tadd(tests, "A wired network port exists", True if wired else None,
         ", ".join(n["name"] for n in wired) or "none found; Method A can work over Wi-Fi, Method B needs a cable")
    return tests


def pick_nic(settings, tests):
    nics = nic_list()
    name = settings["nic"]
    if name:
        n = next((x for x in nics if x["name"] == name), None)
        tadd(tests, "Network port %s exists" % name, n is not None, "" if n else "pick one from the list")
        return n
    wired = [n for n in nics if not n["wireless"] and n["carrier"]]
    prof = profile()
    for label, cands in (
        ("its default route points at %s, the router's own address" % prof["stock_ip"],
         [n for n in wired if prof["stock_ip"] in n["gateways"]]),
        ("the only wired port with a cable that does not carry a default route",
         [n for n in wired if not n["default_route"]]),
        ("the only wired port with a cable, and its default route goes to a router address",
         [n for n in wired if all(g in (prof["stock_ip"], prof["openwrt_ip"]) for g in n["gateways"])]),
    ):
        if len(cands) == 1:
            tadd(tests, "Network port chosen automatically", True, "%s (%s)" % (cands[0]["name"], label))
            return cands[0]
        if len(cands) > 1:
            break
    dark = [n["name"] for n in nics if not n["wireless"] and not n["carrier"]]
    hint = "; %s has no link: is the router switched on and wired to it?" % ", ".join(dark) if dark else ""
    tadd(tests, "Network port chosen", False,
         "no wired port has a cable; plug the router's LAN port into this PC and check that the router has power" if not wired else
         "%d wired ports have a cable (%s) and none is clearly the router's; pick the one wired to the router%s"
         % (len(wired), ", ".join(n["name"] for n in wired), hint))
    return None


def internet_check(tests, nic, router_ip, strict):
    gws = nic.get("gateways", [])
    if not nic["default_route"]:
        return tadd(tests, "Not your internet connection", True, "no default route on %s" % nic["name"])
    prof = profile()
    if router_ip and gws and all(g in (router_ip, prof["stock_ip"], prof["openwrt_ip"]) for g in gws):
        return tadd(tests, "Not your internet connection", True,
                    "the default route on %s points at the router itself (%s), which is normal while it is wired to this PC" % (nic["name"], router_ip))
    detail = "%s carries your default route through %s" % (nic["name"], ", ".join(gws) or "a gateway")
    if strict:
        return tadd(tests, "Not your internet connection", False, detail + "; recovery mode would take it over, use a different port for the router")
    return tadd(tests, "Not your internet connection", None, detail + "; make sure this cable goes to the router's LAN port")


def model_from_ssh(host, tests, settings):
    prof = profile()
    ok, why = ssh_check(host)
    tadd(tests, "Logged in to the router over ssh", ok if ok else None, why)
    info = {"ssh": ok, "model": "", "mtd": []}
    if not ok:
        return info
    rc, out = ssh_run(host, SECRET["password"],
                      "cat /tmp/sysinfo/model /tmp/sysinfo/board_name 2>/dev/null; echo ---; cat /proc/mtd", 20)
    head, _, mtd = out.partition("---")
    info["model"] = " ".join(head.split())
    info["mtd"] = parse_mtd(mtd)
    nand = bool(re.search(prof["forbid_mtd_re"], mtd, re.I))
    tadd(tests, "Router reports itself as an AR300M", re.search(prof["model_re"], info["model"], re.I) is not None, info["model"] or "no model text")
    tadd(tests, "Flash is NOR only (no NAND)", not nand, "NAND found in /proc/mtd; this is not the AR300M16" if nand else "%d partitions, none NAND" % len(info["mtd"]))
    return info


def step_locate():
    tests = []
    st = cur_settings()
    prof = profile()
    nic = pick_nic(st, tests)
    if not nic:
        return tests
    with STATE_LOCK:
        STATE["settings"]["nic"] = nic["name"]
    tadd(tests, "Cable is plugged in (link up)", nic["carrier"], "no carrier on %s; check the cable and that the router is on" % nic["name"] if not nic["carrier"] else "link up")
    tadd(tests, "This PC has an address on the port", True if nic["addrs"] else None,
         ", ".join(nic["addrs"]) or "none yet; the router's DHCP may still be starting, or recovery mode will set one")
    probes = whereami(nic["name"], st["router_ip"])
    for p in probes:
        jlog("probe %s: ping=%s ports=%s -> %s" % (p["ip"], p["ping"], p["ports"], p["state"]))
    found = next((p for p in probes if p["state"] != "silent"), None)
    if not nic["addrs"]:
        ok, why = nm_port_state(nic)
        if why:
            tadd(tests, "The port asks the router for an address", ok, why)
    if not found:
        tried = {p["ip"] for p in probes}
        own = {a.split("/")[0] for a in nic["addrs"]}
        seen = [x for x in nic_neighbours(nic) if x["ip"] not in tried and x["ip"] not in own]
        for x in seen[:4]:
            if CANCEL.is_set():
                break
            q = probe_host(x["ip"], nic["name"])
            jlog("neighbour %s (%s): ping=%s ports=%s -> %s" % (x["ip"], x["mac"], q["ping"], q["ports"], q["state"]))
            probes.append(q)
            if q["state"] != "silent" and not found:
                found = q
        listed = ", ".join("%s (%s)" % (x["ip"], x["mac"]) for x in seen[:8])
        if found:
            tadd(tests, "Other devices seen on %s" % nic["name"], True,
                 "%s answered at an address someone set before; it is used from now on" % found["ip"])
        else:
            tadd(tests, "Other devices seen on %s" % nic["name"], None,
                 ("seen: %s, but none answers like a router; if one is the router, type it into Router address and run this step again" % listed)
                 if seen else "no other device has talked on %s; the router may still be starting, or the cable is in its WAN port" % nic["name"])
    if not tadd(tests, "Something answers", found is not None,
                "no answer on %s; check the LAN port (not WAN), power, and try recovery mode" % ", ".join(p["ip"] for p in probes) if not found else "%s is %s" % (found["ip"], LABELS.get(found["state"], found["state"]))):
        with STATE_LOCK:
            STATE["locate"] = {"state": "silent", "probes": [probe_summary(p) for p in probes], "nic": nic["name"], "at": now()}
        return tests
    state = found["state"]
    internet_check(tests, nic, found["ip"] if state in ("stock_gl", "openwrt", "uboot") else "", False)
    if found.get("via") and state in ("stock_gl", "openwrt"):
        jlog("%s was found from a temporary address; asking it for a normal one" % found["ip"])
        how = renew_dhcp(nic["name"])
        reach = any(ipaddress.ip_address(found["ip"]) in net for net in nic_subnets(nic["name"]))
        tadd(tests, "This PC has an address in the router's network", True if reach else None,
             ("renewed with %s" % how) if reach else
             "%s answers only from a temporary address; reconnect the cable or renew the address, then run this step again" % found["ip"])
    labels = {"stock_gl": "GL.iNet stock firmware", "openwrt": "OpenWrt", "uboot": "U-Boot recovery page",
              "unknown_web": "a web server that is not recognised", "unknown_host": "a host with no web page"}
    tadd(tests, "Router state is recognised", state in ("stock_gl", "openwrt", "uboot"), labels.get(state, state))
    info = {"ssh": False, "model": "", "mtd": []}
    if state in ("stock_gl", "openwrt"):
        info = model_from_ssh(found["ip"], tests, st)
    confirmed = (info["ssh"] and re.search(prof["model_re"], info["model"], re.I) is not None) or st["label_ok"]
    wrong = info["ssh"] and (re.search(prof["model_re"], info["model"], re.I) is None or any(re.search(prof["forbid_mtd_re"], p["name"], re.I) for p in info["mtd"]))
    tadd(tests, "Model is confirmed as %s" % prof["title"], bool(confirmed) and not wrong,
         "tick the box once you have read the label under the router" if not confirmed else
         ("the router says it is something else" if wrong else "confirmed"))
    mac = neigh_mac(found["ip"], nic["name"])
    method = "B" if state == "uboot" else ("A" if state in ("stock_gl", "openwrt") else "")
    with STATE_LOCK:
        STATE["locate"] = {"state": state, "ip": found["ip"], "mac": mac, "model": info["model"], "mtd": info["mtd"],
                           "ssh": info["ssh"], "probes": [probe_summary(p) for p in probes], "nic": nic["name"],
                           "suggest": method, "at": now()}
        STATE["settings"]["router_ip"] = found["ip"]
        if method and not STATE["settings"]["method"]:
            STATE["settings"]["method"] = method
    if method:
        jlog("Suggested method: %s" % method)
    return tests


def step_firmware():
    tests = []
    st = cur_settings()
    name = st["fw"]
    if not tadd(tests, "A firmware image is selected", bool(name), name or "download one or choose a file below"):
        return tests
    meta = lib_load().get(name)
    path = lib_path(name) if safe_name(name) else ""
    if not tadd(tests, "Image is in the firmware library", bool(meta) and os.path.isfile(path), name):
        return tests
    sha = sha256_file(path)
    tadd(tests, "File is unchanged since it was saved", sha == meta["sha256"], sha)
    tests += image_checks(path, name, meta.get("source", ""))
    if meta.get("verified"):
        tadd(tests, "Hash matches the vendor's value", True, sha)
    elif st["unverified_ok"]:
        tadd(tests, "Hash matches the vendor's value", None, "no vendor hash exists for this file; accepted as is (sha256 %s)" % sha)
    else:
        tadd(tests, "Hash matches the vendor's value", False, "no vendor hash exists for this file; tick the box to accept it as is")
    return tests


def step_network():
    tests = []
    st = cur_settings()
    prof = profile()
    method = st["method"]
    if not tadd(tests, "A method is chosen", method in ("A", "B"), "A: router boots, ssh and sysupgrade. B: U-Boot recovery"):
        return tests
    nic = pick_nic(st, tests)
    if not nic:
        return tests
    tadd(tests, "Cable is plugged in (link up)", nic["carrier"], nic["name"])
    if method == "A":
        ip = st["router_ip"]
        if not tadd(tests, "Router address is known", valid_ip(ip), ip or "run Find the router first"):
            return tests
        same = any(ipaddress.ip_address(ip) in net for net in nic_subnets(nic["name"]))
        if not same:
            jlog("no address in %s's network on %s; asking the router for one (%s)" % (ip, nic["name"], renew_dhcp(nic["name"]) or "no DHCP client answered"))
            nic = nic_info(nic["name"]) or nic
            same = any(ipaddress.ip_address(ip) in net for net in nic_subnets(nic["name"]))
        tadd(tests, "This PC is on the router's network", same, ", ".join(nic["addrs"]) or "no address on %s" % nic["name"])
        tadd(tests, "Router answers ping", ping(ip, 2), ip)
        port22 = tcp_open(ip, 22, 2)
        tadd(tests, "ssh port is open", port22, "%s:22" % ip if port22 else "turn ssh on in the router's admin page")
        tadd(tests, "No change to this PC's network", True, "Method A leaves the network as it is")
        return tests
    with STATE_LOCK:
        loc = dict(STATE["locate"])
    ours = loc.get("nic") == nic["name"] and loc.get("state") in ("stock_gl", "openwrt", "uboot") and loc.get("ip")
    internet_check(tests, nic, loc.get("ip") if ours else "", True)
    tadd(tests, "Running as %s" % ("administrator" if WINDOWS else "root"), is_admin(), "needed to set an address")
    net = ipaddress.ip_network("%s/%d" % (prof["pc_ip"], prof["pc_prefix"]), strict=False)
    clash = [a for a in nic["addrs"] if ipaddress.ip_interface(a).network == net and a.split("/")[0] != prof["pc_ip"]]
    others = [n["name"] for n in nic_list() if n["name"] != nic["name"]
              and any(ipaddress.ip_interface(a).network == net for a in n["addrs"])]
    if others:
        tadd(tests, "No other port is on %s" % net, None,
             "%s is on %s too; the router is reached through %s only, so that network keeps working" % (", ".join(others), net, nic["name"]))
    if clash and ours and ipaddress.ip_address(loc["ip"]) in net:
        tadd(tests, "No other address in %s on this port" % net, None,
             "%s came from the router found at %s; the temporary address is added beside it" % (", ".join(clash), loc["ip"]))
    else:
        tadd(tests, "No other address in %s on this port" % net, not clash, ", ".join(clash) or "free")
    if not tests_ok(tests):
        return tests
    added = "%s/%d" % (prof["pc_ip"], prof["pc_prefix"])
    before = net_before(nic["name"])
    with STATE_LOCK:
        old = dict(STATE["net"])
    same = old if old.get("nic") == nic["name"] and old.get("added") == added else {}
    if old.get("added") and not same:
        tests += net_restore(quick=True)
        if not tests_ok(tests):
            return tests
    net = {"nic": nic["name"], "added": added, "before": same.get("before") or [a for a in before if a != added], "at": now(),
           "rec": same.get("rec") or {"index": nic.get("index"), "dhcp_was_on": bool(nic.get("dhcp")) and added not in before}}
    if not tadd(tests, "The change is noted, so it can be undone after a crash", net_pending_save(net), NET_PENDING):
        return tests
    with STATE_LOCK:
        STATE["net"] = net
    if added in before:
        tadd(tests, "Temporary address %s" % added, None, "already on %s; it will be removed at the end" % nic["name"])
    else:
        done, out, _rec = addr_add(nic["name"], added)
        if not tadd(tests, "Temporary address %s added to %s" % (added, nic["name"]), done,
                    out.strip() or ("automatic address (DHCP) is off on this port until the network is restored" if net["rec"]["dhcp_was_on"] else "")):
            return tests + net_restore(quick=True)
    after = net_before(nic["name"])
    if not tadd(tests, "Address is on the port", added in after, ", ".join(after)):
        return tests + net_restore(quick=True)
    net_arm_timer()
    jlog("Network will be restored automatically after 30 minutes if you forget")
    return tests


def new_folder(name):
    base = os.path.join(BACKUP_DIR, name)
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


def step_backup():
    tests = []
    st = cur_settings()
    ip = st["router_ip"]
    prof = profile()
    ok, why = ssh_check(ip)
    if not tadd(tests, "Logged in to the router over ssh", ok, why):
        return tests
    rc, out = ssh_run(ip, SECRET["password"], "cat /proc/mtd", 15)
    parts = parse_mtd(out)
    if not tadd(tests, "Partition table read", bool(parts), "%d partitions" % len(parts)):
        return tests
    names = [p["name"] for p in parts]
    for need in prof["must_mtd"]:
        tadd(tests, "Partition '%s' exists" % need, need in names, ", ".join(names))
    if not tests_ok(tests):
        return tests
    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder = new_folder("%s-%s" % (stamp, ip))
    manifest = {"router": ip, "when": stamp, "files": {}}
    for p in parts:
        if CANCEL.is_set():
            tadd(tests, "Backup", False, "cancelled")
            return tests
        if p["name"] in prof["skip_mtd"]:
            jlog("skipping %s (inside the firmware partition)" % p["name"])
            continue
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", p["name"])
        dest = os.path.join(folder, "mtd%d-%s.bin" % (p["dev"], safe))
        jlog("reading mtd%d %s (%d bytes)" % (p["dev"], p["name"], p["size"]))
        rc, err = ssh_to_file(ip, SECRET["password"], "cat /dev/mtd%d" % p["dev"], dest, 240)
        size = os.path.getsize(dest) if os.path.exists(dest) else 0
        if not tadd(tests, "Read %s" % p["name"], rc == 0 and size == p["size"], "%d of %d bytes %s" % (size, p["size"], err.strip()[:120])):
            return tests
        local = sha256_file(dest)
        rc, out = ssh_run(ip, SECRET["password"], "sha256sum /dev/mtd%d" % p["dev"], 120)
        remote = out.split()[0].lower() if rc == 0 and out.split() else ""
        if not tadd(tests, "%s hash matches the router's own" % p["name"], remote == local, "local %s remote %s" % (local[:16], remote[:16] or "none")):
            return tests
        os.chmod(dest, 0o600)
        manifest["files"][os.path.basename(dest)] = {"partition": p["name"], "size": size, "sha256": local}
    rc, out = ssh_run(ip, SECRET["password"], "sysupgrade -b /tmp/rf-config.tar.gz >/dev/null 2>&1; ls -l /tmp/rf-config.tar.gz", 60)
    cfg = os.path.join(folder, "config.tar.gz")
    rc2, err = ssh_to_file(ip, SECRET["password"], "cat /tmp/rf-config.tar.gz", cfg, 60)
    if rc2 == 0 and os.path.getsize(cfg) > 0:
        os.chmod(cfg, 0o600)
        manifest["files"]["config.tar.gz"] = {"partition": "config", "size": os.path.getsize(cfg), "sha256": sha256_file(cfg)}
        tadd(tests, "Settings saved (sysupgrade -b)", True, "%d bytes" % os.path.getsize(cfg))
    else:
        tadd(tests, "Settings saved (sysupgrade -b)", None, "could not save the settings; the partition backups are complete")
    ensure_dirs()
    save_file(os.path.join(folder, "manifest.json"), json.dumps(manifest, indent=1, sort_keys=True))
    folder = keep_folder(folder)
    with STATE_LOCK:
        STATE["backup"] = {"folder": folder, "files": manifest["files"], "at": now()}
    tadd(tests, "Backup written", True, folder)
    return tests


def fw_selected():
    st = cur_settings()
    name = st["fw"]
    meta = lib_load().get(name, {})
    return name, (lib_path(name) if safe_name(name) else ""), meta


def step_stage():
    st = cur_settings()
    if st["method"] == "B":
        return stage_recovery(st)
    return stage_copy(st)


RAM_CMD = ("if [ -f /tmp/fw.bin ]; then rm -f /tmp/fw.bin; echo removed-old; fi; sync; "
           "(echo 3 > /proc/sys/vm/drop_caches) 2>/dev/null; "
           "grep -E '^(MemTotal|MemFree|MemAvailable|Buffers|Cached|Shmem):' /proc/meminfo; echo ---; "
           "find /tmp -xdev -type f -size +1024k -exec ls -l {} \\; 2>/dev/null | head -n 8")


def parse_router_ram(out):
    head, _sep, tail = out.partition("---")
    vals = {k: int(v) * 1024 for k, v in re.findall(r"^(\w+):\s+(\d+)\s*kB", head, re.M)}
    if "MemAvailable" in vals:
        avail = vals["MemAvailable"]
    else:
        avail = vals.get("MemFree", 0) + vals.get("Buffers", 0) + max(0, vals.get("Cached", 0) - vals.get("Shmem", 0))
    big = []
    for line in tail.splitlines():
        parts = line.split()
        if len(parts) >= 9 and parts[4].isdigit():
            big.append((" ".join(parts[8:])[:80], int(parts[4]) // 1024))
    big.sort(key=lambda x: -x[1])
    return {"avail": avail, "total": vals.get("MemTotal", 0), "big": big, "removed_old": "removed-old" in head}


def ram_needed(size):
    return size + max(8 * 1024 * 1024, int(size * 0.3))


def stage_copy(st):
    tests = []
    ip = st["router_ip"]
    name, path, meta = fw_selected()
    ok, why = ssh_check(ip)
    if not tadd(tests, "Logged in to the router over ssh", ok, why):
        return tests
    local = sha256_file(path)
    size = os.path.getsize(path)
    rc, out = ssh_run(ip, SECRET["password"], RAM_CMD, 30)
    mem = parse_router_ram(out)
    need = ram_needed(size)
    enough = mem["avail"] >= need
    big = ", ".join("%s (%d MB)" % (f, kb >> 10) for f, kb in mem["big"][:5])
    detail = "%d MB available of %d MB, image %d MB, needs %d MB" % (mem["avail"] >> 20, mem["total"] >> 20, size >> 20, need >> 20)
    if mem["removed_old"]:
        detail += "; an old copy from an earlier try was removed first"
    if not enough:
        detail += (". Big files in the router's /tmp (they use RAM): %s. " % big if big else ". ") + (
            "Restart the router (unplug its power for 10 s), run Find the router again, then this step; "
            "or use Method B (recovery mode), which needs no free RAM on the router")
    if not mem["total"]:
        tadd(tests, "Router has room in RAM for the image", None, "could not read the router's memory (%s); copying anyway" % out.strip()[:120])
    elif not tadd(tests, "Router has room in RAM for the image", enough, detail):
        return tests
    jlog("copying %s to the router" % name)
    ok, how, tried = push_file(ip, SECRET["password"], path, "/tmp/fw.bin")
    if not tadd(tests, "Image copied to /tmp/fw.bin", ok, how + (" (after: %s)" % "; ".join(tried) if tried and ok else "; ".join(tried))):
        return tests
    rc, out = ssh_run(ip, SECRET["password"], "sha256sum /tmp/fw.bin", 90)
    remote = out.split()[0].lower() if rc == 0 and out.split() else ""
    if not tadd(tests, "Copy on the router is identical", remote == local, "local %s router %s" % (local[:16], remote[:16] or "none")):
        return tests
    rc, out = ssh_run(ip, SECRET["password"], "sysupgrade -T /tmp/fw.bin; echo rc=$?", 60)
    good = "rc=0" in out
    tadd(tests, "Router accepts the image (sysupgrade -T)", good,
         "the router says this image does not fit it: %s; try Method B (recovery mode)" % out.strip()[:160] if not good else "image check passed")
    return tests


def stage_recovery(st):
    tests = []
    prof = profile()
    ip = prof["uboot_ip"]
    tadd(tests, "Temporary address is set", bool(STATE["net"].get("added")), prof["pc_ip"])
    if not tests_ok(tests):
        return tests
    nic = STATE["net"].get("nic", "")
    added = STATE["net"].get("added", "")
    jlog("Unplug the router's power. Hold the reset button. Plug the power in while still holding reset.")
    jlog("Watch the LEDs flash about five times, then stay lit (8 to 10 seconds); release reset.")
    deadline = now() + RECOVERY_SEC
    found = None
    seen = {"down": 0, "up": 0, "readd": 0, "readd_fail": 0, "other": ""}
    last = None
    while now() < deadline:
        if CANCEL.is_set():
            tadd(tests, "Waiting for recovery mode", False, "cancelled")
            return tests
        n = nic_info(nic) if nic else None
        if n is not None:
            if last is not None and n["carrier"] != last:
                seen["up" if n["carrier"] else "down"] += 1
                jlog("link on %s went %s" % (nic, "up" if n["carrier"] else "down"))
            last = n["carrier"]
            if added and n["carrier"] and added not in n["addrs"]:
                jlog("%s is no longer on %s (this PC's network manager removed it when the link changed); putting it back" % (added, nic))
                ok, out, _rec = addr_add(nic, added)
                seen["readd" if ok else "readd_fail"] += 1
                if not ok:
                    jlog("could not put it back: %s" % out.strip()[:200])
        if ping(ip, nic=nic or None):
            p = probe_host(ip, nic or None)
            if p["state"] == "uboot":
                found = p
                break
            seen["other"] = p["state"]
            jlog("%s answers but looks like %s" % (ip, LABELS.get(p["state"], p["state"])))
        time.sleep(2)
    if not tadd(tests, "Recovery page answers at %s" % ip, found is not None, "waited %d s" % RECOVERY_SEC if not found else "U-Boot page found"):
        if seen["other"] in ("openwrt", "stock_gl"):
            tadd(tests, "The router started normally instead", False,
                 "%s answered as %s, so reset was let go too early; hold it until the LED pattern changes (about 10 s), then try again"
                 % (ip, LABELS.get(seen["other"], seen["other"])))
        elif seen["other"]:
            tadd(tests, "Something else answers at %s" % ip, False, LABELS.get(seen["other"], seen["other"]))
        if nic:
            if not seen["down"]:
                tadd(tests, "Link on %s went down while the power was out" % nic, None,
                     "the link never went down: was the router's power unplugged, and is this cable the one to the router?")
            elif not seen["up"] and last is False:
                tadd(tests, "Link on %s came back" % nic, False,
                     "the link stayed down: check the router has power, and try its other network port")
            else:
                tadd(tests, "Link on %s went down and came back" % nic, True, "down %d, up %d" % (seen["down"], seen["up"]))
        if seen["readd"] or seen["readd_fail"]:
            tadd(tests, "%s stayed on %s" % (added, nic), None if not seen["readd_fail"] else False,
                 "removed by this PC's network manager and put back %d time(s)%s" % (seen["readd"], ", %d failed" % seen["readd_fail"] if seen["readd_fail"] else ""))
        return tests
    form = uboot_form(ip)
    tadd(tests, "Upload form found", True if form else None, "%s field '%s'" % form if form else "no form read; the usual paths will be tried")
    mac = neigh_mac(ip, STATE["net"].get("nic", ""))
    with STATE_LOCK:
        STATE["locate"]["recovery_mac"] = mac
        STATE["locate"]["ip"] = ip
        STATE["settings"]["router_ip"] = ip
    return tests


def step_flash():
    tests = []
    st = cur_settings()
    name, path, meta = fw_selected()
    ip = st["router_ip"]
    sha = sha256_file(path)
    tadd(tests, "Image hash is the one that was checked", sha == meta.get("sha256"), sha)
    if not tests_ok(tests):
        return tests
    with STATE_LOCK:
        STATE["flash"] = {"started": now(), "method": st["method"], "image": name, "sha256": sha}
    if st["method"] == "A":
        rc, out = ssh_run(ip, SECRET["password"], "sysupgrade -T /tmp/fw.bin; echo rc=$?", 60)
        if not tadd(tests, "Router still accepts the image", "rc=0" in out, out.strip()[:160]):
            return tests
        jlog("Flashing. Do not unplug the power.")
        rc, out = ssh_run(ip, SECRET["password"], "sysupgrade -n -v /tmp/fw.bin", 90)
        bad = re.search(r"image check failed|invalid image|permission denied|not found|cannot|no such file", out, re.I)
        started = ("Commencing upgrade" in out and not bad) or (rc in (0, 255) and not bad)
        tadd(tests, "Flash command started", started, (out.strip()[-300:] or "the connection closed as the router restarted"))
    else:
        jlog("Uploading to the recovery page. Do not unplug the power.")
        res = uboot_upload(ip, path)
        tadd(tests, "Image uploaded to the recovery page", res["ok"], res["detail"])
    with STATE_LOCK:
        STATE["flash"]["done"] = now()
        STATE["flash"]["ok"] = tests_ok(tests)
    return tests


def step_restore():
    return net_restore()


def listen_candidates(st):
    prof = profile()
    out = []
    for ip in (st["router_ip"], prof["stock_ip"], prof["openwrt_ip"]):
        if ip and valid_ip(ip) and ip not in out:
            out.append(ip)
    return out


def wait_hold_temp(nic, held):
    with STATE_LOCK:
        net = dict(STATE.get("net") or {})
    added = net.get("added", "")
    if not added or not nic or net.get("nic", nic) != nic:
        return ""
    n = nic_info(nic)
    if n and n["carrier"] and added not in n["addrs"]:
        ok, out, _rec = addr_add(nic, added)
        held["readd"] += 1
        jlog("%s was no longer on %s; put it back so the router can be reached at its new address%s"
             % (added, nic, "" if ok else " (failed: %s)" % out.strip()[:160]))
    return added


def step_wait():
    tests = []
    st = cur_settings()
    cands = listen_candidates(st)
    nic = st["nic"]
    first = cands[0]
    jlog("Waiting for %s to go offline" % first)
    with STATE_LOCK:
        before = STATE["locate"].get("state", "")
        flashed = STATE["flash"].get("done", 0.0)
    seen_down = False
    back = ""
    t0 = now()
    while now() - t0 < WAIT_DOWN_SEC:
        if CANCEL.is_set():
            tadd(tests, "Wait", False, "cancelled")
            return tests
        if not ping(first):
            seen_down = True
            break
        if now() - flashed > 20:
            p = probe_host(first)
            if p["state"] in ("stock_gl", "openwrt") and (st["method"] == "B" or p["state"] != before):
                back = p["state"]
                break
        time.sleep(2)
    if back:
        tadd(tests, "Router went offline to reboot", True, "it has already rebooted: %s now answers as %s" % (first, back))
    else:
        tadd(tests, "Router went offline to reboot", True if seen_down else None,
             "seen after %d s" % (now() - t0) if seen_down else "never went offline; it may have been fast or the flash did not start")
    found = None
    t1 = now()
    last_renew = 0.0
    held = {"readd": 0}
    seen = {}
    uboot_since = 0.0
    while now() - t1 < WAIT_UP_SEC:
        if CANCEL.is_set():
            tadd(tests, "Wait", False, "cancelled")
            return tests
        added = wait_hold_temp(nic, held)
        if nic and now() - t1 > 20 and now() - last_renew > 45:
            n = nic_info(nic)
            own = [a for a in (n["addrs"] if n else []) if a != added]
            if not own:
                last_renew = now()
                jlog("not seen yet; %s has %s, asking the router for a new address (%s)"
                     % (nic, ", ".join(n["addrs"]) if n and n["addrs"] else "no address", renew_dhcp(nic) or "no DHCP client answered"))
                wait_hold_temp(nic, held)
        for ip in cands:
            if ping(ip) and (tcp_open(ip, 80, 1.5) or tcp_open(ip, 22, 1.5)):
                p = probe_host(ip)
                if p["state"] in ("stock_gl", "openwrt", "unknown_web"):
                    found = p
                    break
                if seen.get(ip) != p["state"]:
                    seen[ip] = p["state"]
                    jlog("%s answers as %s; still waiting for the new firmware" % (ip, LABELS.get(p["state"], p["state"])))
                if p["state"] == "uboot":
                    uboot_since = uboot_since or now()
                else:
                    uboot_since = 0.0
        if found:
            break
        if uboot_since and now() - uboot_since >= WAIT_UBOOT_SEC:
            tadd(tests, "Router is back and serves a web page", False,
                 "the router came back in recovery mode (the upload page at %s) and stayed there %d s, so the new firmware did not start. "
                 "Make sure reset is not held or stuck, then run Flash again: the recovery page is still waiting for an image"
                 % (cands[0], now() - uboot_since))
            return tests
        jlog("not back yet (%d s)" % (now() - t1))
        time.sleep(POLL_SEC)
    if not tadd(tests, "Router is back and serves a web page", found is not None, "gave up after %d s; check power and LEDs, then press Where am I?" % WAIT_UP_SEC if not found else "%s is %s after %d s" % (found["ip"], found["state"], now() - t1)):
        return tests
    with STATE_LOCK:
        STATE["wait"] = {"ip": found["ip"], "state": found["state"], "secs": int(now() - t1)}
    return tests


def step_verify():
    tests = []
    st = cur_settings()
    name, path, meta = fw_selected()
    with STATE_LOCK:
        wait = dict(STATE["wait"])
        loc = dict(STATE["locate"])
    ip = wait.get("ip", "")
    if not tadd(tests, "Router address is known", bool(ip), ip or "run Wait for the router first"):
        return tests
    p = probe_host(ip)
    want = "stock_gl" if meta.get("source") == "GL.iNet" else ("openwrt" if meta.get("source") == "OpenWrt" else "")
    tadd(tests, "Router answers", p["state"] not in ("silent", "unknown_host"), "%s is %s" % (ip, p["state"]))
    if want:
        tadd(tests, "New firmware is the kind that was flashed (%s)" % want, True if p["state"] == want else None,
             "web page looks like %s" % p["state"])
    old = loc.get("mac") or loc.get("recovery_mac") or ""
    new = neigh_mac(ip, st["nic"])
    if old and new:
        tadd(tests, "MAC address is unchanged", old == new, "%s then, %s now" % (old, new))
    else:
        tadd(tests, "MAC address is unchanged", None, "no earlier or current address on record to compare")
    ok, why = ssh_check(ip)
    if ok:
        rc, out = ssh_run(ip, SECRET["password"], "cat /etc/openwrt_release /etc/glversion 2>/dev/null; ls /sys/class/ieee80211 2>/dev/null", 20)
        ver = (re.match(r"^openwrt-ar300m16-(\d+(?:\.\d+)*)", name) or re.match(r"^openwrt-(\d+\.\d+\.\d+)", name))
        tadd(tests, "Firmware version matches", True if (ver and ver.group(1) in out) else None,
             "looking for %s" % (ver.group(1) if ver else "?"))
        tadd(tests, "Wi-Fi radio is present", "phy" in out, "found: " + " ".join(re.findall(r"phy\d+", out)) if "phy" in out else "no radio listed; the calibration data may be damaged")
    else:
        tadd(tests, "Version and Wi-Fi check over ssh", None, "%s; open the router's page, set a password, then run this step again" % why)
    return tests


def step_report():
    tests = []
    ensure_dirs()
    with STATE_LOCK:
        snap = json.loads(json.dumps(STATE))
    snap["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    snap["version"] = VERSION
    snap["job_log"] = list(JOB["log"])[-200:]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    jpath = os.path.join(REPORT_DIR, "report-%s.json" % stamp)
    tpath = os.path.join(REPORT_DIR, "report-%s.txt" % stamp)
    save_file(jpath, json.dumps(snap, indent=1, sort_keys=True))
    save_file(tpath, report_text(snap))
    tadd(tests, "Report written", True, tpath)
    with STATE_LOCK:
        STATE["report"] = {"txt": tpath, "json": jpath}
    return tests


def report_notes(snap):
    out = []
    for d in STEP_DEFS:
        stp = snap["steps"][d["id"]]
        if d["id"] == "report":
            continue
        if stp["state"] in ("skip", "fail"):
            out.append("%s: %s" % (d["title"], "skipped" if stp["state"] == "skip" else "failed"))
        out += ["%s: %s%s" % (d["title"], t["name"], (" - " + t["detail"]) if t["detail"] else "") for t in stp["tests"] if t["level"] == "warn"]
    return out


def report_text(snap):
    lines = ["RouterFlasher %s report, %s" % (snap.get("version", VERSION), snap.get("finished", "")), ""]
    s = snap["settings"]
    lines += ["Router: %s" % profile()["title"], "Method: %s" % (s.get("method") or "-"), "Router address: %s" % (s.get("router_ip") or "-"),
              "Firmware: %s" % (s.get("fw") or "-"), ""]
    lines += ["Look at these first:"] + (["  - " + x for x in report_notes(snap)] or ["  - nothing: no step failed, was skipped or gave a warning"]) + [""]
    for d in STEP_DEFS:
        stp = snap["steps"][d["id"]]
        lines.append("[%s] %s" % (stp["state"].upper(), d["title"]))
        for t in stp["tests"]:
            lines.append("    %-5s %s%s" % (t["level"], t["name"], (" - " + t["detail"]) if t["detail"] else ""))
    return "\n".join(lines) + "\n"


STEP_FUNCS = {
    "preflight": step_preflight, "locate": step_locate, "firmware": step_firmware, "network": step_network,
    "backup": step_backup, "stage": step_stage, "flash": step_flash, "restore": step_restore,
    "wait": step_wait, "verify": step_verify, "report": step_report,
}


def applicable_ids(method):
    return [d["id"] for d in STEP_DEFS if not d["only"] or d["only"] == method]


def gate(sid):
    with STATE_LOCK:
        method = STATE["settings"]["method"]
        steps = STATE["steps"]
        ids = applicable_ids(method or "A")
        if sid not in STEP_FUNCS or sid not in STEP_IDS:
            return "unknown step"
        if sid not in ids:
            return "this step is not used with Method %s" % method
        if steps["flash"]["state"] == "pass" and STEP_IDS.index(sid) < STEP_IDS.index("flash"):
            return "the router is already flashed; only the steps after Flash can run"
        if sid in ("backup", "stage", "flash", "network") and method not in ("A", "B"):
            return "choose a method first"
        if sid in ("backup", "stage", "flash") and not SECRET["password"] and method == "A" and not STATE["locate"].get("ssh"):
            return "enter the router password first"
        for prev in ids[: ids.index(sid)]:
            if steps[prev]["state"] not in ("pass", "skip"):
                title = next(d["title"] for d in STEP_DEFS if d["id"] == prev)
                return "finish '%s' first" % title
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
    tests = []
    flog("=== start %s %s (RouterFlasher %s)" % (kind, step, VERSION))
    try:
        with STATE_LOCK:
            if kind == "step":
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
            if step in STEP_IDS:
                for later in STEP_IDS[STEP_IDS.index(step) + 1:]:
                    if STATE["steps"][later]["state"] != "running":
                        STATE["steps"][later].update(state="todo", tests=[], secs=0.0)
        JOB.update(state="done" if ok else "failed", ended=now(), tests=tests)


def settings_clean(body):
    cur = cur_settings()
    out = dict(cur)
    if "nic" in body:
        nic = str(body["nic"])
        if nic and not valid_nic(nic):
            raise ValueError("bad port name")
        out["nic"] = nic
    if "router_ip" in body:
        ip = str(body["router_ip"]).strip()
        if ip and not valid_ip(ip):
            raise ValueError("router address must be a private IPv4 address")
        out["router_ip"] = ip
    if "method" in body:
        if body["method"] not in ("", "A", "B"):
            raise ValueError("method must be A or B")
        out["method"] = body["method"]
    if "fw" in body:
        fw = str(body["fw"])
        if fw and (not safe_name(fw) or fw not in lib_load()):
            raise ValueError("that image is not in the library")
        out["fw"] = fw
    for key in ("label_ok", "unverified_ok"):
        if key in body:
            out[key] = bool(body[key])
    if "password" in body:
        pw = str(body["password"])
        if len(pw) > 128 or "\n" in pw or "\r" in pw or "\x00" in pw:
            raise ValueError("password has a character that cannot be used")
        SECRET["password"] = pw
    return out


def state_view():
    with STATE_LOCK:
        view = json.loads(json.dumps({k: STATE[k] for k in ("settings", "steps", "locate", "net", "backup", "flash", "wait", "verify")}))
        view["report"] = STATE.get("report", {})
    view["settings"]["password_set"] = bool(SECRET["password"])
    method = view["settings"]["method"]
    view["order"] = [{"id": d["id"], "title": d["title"], "only": d["only"],
                      "applies": not d["only"] or d["only"] == (method or "A"), "blocked": gate(d["id"])} for d in STEP_DEFS]
    view["profile"] = {"id": PROFILE_ID, "title": profile()["title"], "flash": profile()["flash"]}
    view["version"] = VERSION
    view["windows"] = WINDOWS
    view["missing"] = missing_cached()
    return view


GET_ROUTES = {
    "/api/state": "get_state",
    "/api/nics": "get_nics",
    "/api/firmware/lookup": "get_lookup",
    "/api/firmware/library": "get_library",
    "/api/job": "get_job",
    "/api/log": "get_log",
    "/api/log/download": "get_log_download",
    "/api/report": "get_report",
}
POST_ROUTES = {
    "/api/login": "post_login",
    "/api/logout": "post_logout",
    "/api/settings": "post_settings",
    "/api/whereami": "post_whereami",
    "/api/firmware/lookup": "post_lookup",
    "/api/step/run": "post_step_run",
    "/api/step/skip": "post_step_skip",
    "/api/firmware/download": "post_download",
    "/api/deps/install": "post_deps_install",
    "/api/firmware/import": "post_import",
    "/api/firmware/remove": "post_remove",
    "/api/job/cancel": "post_cancel",
    "/api/net/restore": "post_net_restore",
    "/api/reset": "post_reset",
}
LABELS = {"stock_gl": "GL.iNet stock firmware", "openwrt": "OpenWrt", "uboot": "U-Boot recovery page",
          "unknown_web": "a web server that is not recognised", "unknown_host": "a host with no web page",
          "silent": "no answer"}


def page_text():
    page = PAGE.replace("__VERSION__", VERSION)
    if WINDOWS:
        page = page.replace("Root password of this PC", "Access code shown in the RouterFlasher window")
    else:
        page = page.replace("Root password of this PC", "Access code shown in the terminal, or this PC's root password")
    if WINDOWS:
        page = page.replace("/home/you/glinet_fw/", "C:\\Users\\you\\Downloads\\")
    return page


class Handler(BaseHTTPRequestHandler):
    server_version = "RouterFlasher/" + VERSION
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

    def get_nics(self, q):
        self.send_json(200, {"nics": nic_list()})

    def post_whereami(self, body):
        nic = str(body.get("nic", ""))
        ip = str(body.get("ip", ""))
        if nic and not valid_nic(nic):
            raise ValueError("bad port name")
        if ip and not valid_ip(ip):
            raise ValueError("router address must be a private IPv4 address")
        probes = whereami(nic, ip)
        rows = []
        for p in probes:
            s = probe_summary(p)
            s["label"] = LABELS.get(p["state"], p["state"])
            rows.append(s)
        found = next((r for r in rows if r["state"] != "silent"), None)
        self.send_json(200, {"nic": nic, "probes": rows, "found": found, "nics": nic_list()})

    def get_lookup(self, q):
        with STATE_LOCK:
            self.send_json(200, {"items": list(LOOKUP_CACHE["items"]), "errors": dict(LOOKUP_CACHE["errors"]),
                                 "offline": LOOKUP_CACHE["offline"], "cached": True})

    def post_lookup(self, body):
        self.send_json(200, lookup_all(force=True))

    def get_library(self, q):
        self.send_json(200, {"files": lib_list()})

    def get_log(self, q):
        try:
            since = int((q.get("since") or ["0"])[0])
        except ValueError:
            since = 0
        with LOG_LOCK:
            lines = [l for l in LOG["lines"] if l[0] > since]
            seq = LOG["seq"]
        if (q.get("format") or [""])[0] == "txt":
            head = "RouterFlasher %s log, %s\n" % (VERSION, time.strftime("%Y-%m-%d %H:%M:%S"))
            return self.send_data(200, head + "\n".join(t for _s, t in lines) + "\n", "text/plain; charset=utf-8",
                                  {"Content-Disposition": 'attachment; filename="routerflasher-log.txt"'})
        self.send_json(200, {"seq": seq, "lines": [t for _s, t in lines]})

    def get_log_download(self, q):
        with LOG_LOCK:
            mem = "\n".join(t for _s, t in LOG["lines"])
        sources = [("file", os.path.join(DATA_DIR, "routerflasher.log"), "log file"),
                   ("fallback", mem, "in memory (last 5000 lines)")]
        name, data = log_collect("routerflasher", "RouterFlasher %s" % VERSION, sources)
        return self.send_data(200, data, "text/plain; charset=utf-8",
                              {"Content-Disposition": 'attachment; filename="%s"' % name})

    def get_job(self, q):
        with STATE_LOCK:
            view = {k: JOB.get(k) for k in ("id", "step", "kind", "state", "progress", "status", "started", "ended", "tests")}
            view["log"] = list(JOB["log"])[-300:]
        self.send_json(200, view)

    def get_report(self, q):
        with STATE_LOCK:
            path = STATE.get("report", {}).get("txt", "")
        if not path or not os.path.isfile(path):
            return self.send_json(404, {"message": "no report yet; run the Report step"})
        with open(path, "rb") as fh:
            self.send_data(200, fh.read(), "text/plain; charset=utf-8", {"Content-Disposition": 'attachment; filename="routerflasher-report.txt"'})

    def post_settings(self, body):
        new = settings_clean(body)
        with STATE_LOCK:
            changed = [k for k in new if new[k] != STATE["settings"].get(k)]
            STATE["settings"].update(new)
            if "method" in changed or "fw" in changed or "nic" in changed:
                first = "network" if "method" in changed or "nic" in changed else "stage"
                if "fw" in changed:
                    first = "firmware"
                if STATE["steps"]["flash"]["state"] != "pass":
                    for later in STEP_IDS[STEP_IDS.index(first):]:
                        if STATE["steps"][later]["state"] != "running":
                            STATE["steps"][later].update(state="todo", tests=[], secs=0.0)
        self.send_json(200, state_view())

    def post_step_run(self, body):
        sid = str(body.get("step", ""))
        why = gate(sid)
        if why:
            return self.send_json(409, {"message": why})
        if sid == "flash":
            if str(body.get("confirm", "")) != "FLASH":
                return self.send_json(409, {"message": "type FLASH to confirm"})
            st = cur_settings()
            if not st["fw"]:
                return self.send_json(409, {"message": "choose a firmware image first"})
        ok, msg = start_job("step", sid, STEP_FUNCS[sid])
        if not ok:
            return self.send_json(409, {"message": msg})
        self.send_json(200, {"ok": True, "step": sid})

    def post_step_skip(self, body):
        sid = str(body.get("step", ""))
        if sid != "backup":
            return self.send_json(409, {"message": "only the backup can be skipped"})
        why = gate(sid)
        if why:
            return self.send_json(409, {"message": why})
        if str(body.get("confirm", "")) != "NO BACKUP":
            return self.send_json(409, {"message": "type NO BACKUP to confirm"})
        with STATE_LOCK:
            STATE["steps"]["backup"].update(state="skip", at=now(), tests=[{"name": "Backup skipped by the user", "level": "warn", "detail": "no copy of the router's partitions was made"}])
        self.send_json(200, {"ok": True})

    def post_download(self, body):
        item = str(body.get("id", ""))
        ok, msg = start_job("download", "firmware", lambda: job_download(item))
        if not ok:
            return self.send_json(409, {"message": msg})
        self.send_json(200, {"ok": True})

    def post_deps_install(self, body):
        if WINDOWS:
            raise ValueError("installing packages is for Debian; on Windows follow the hints in the list")
        if not is_admin():
            raise ValueError("start RouterFlasher with sudo to install packages")
        if not have("apt-get"):
            raise ValueError("apt-get was not found; install the packages with this system's own tool")
        ok, msg = start_job("step", "preflight", job_install_deps)
        if not ok:
            return self.send_json(409, {"message": msg})
        self.send_json(200, {"ok": True})

    def post_import(self, body):
        path = str(body.get("path", ""))
        if not path or "\x00" in path or len(path) > 400:
            raise ValueError("give the full path of the file on this PC")
        ok, msg = start_job("import", "firmware", lambda: job_import(path))
        if not ok:
            return self.send_json(409, {"message": msg})
        self.send_json(200, {"ok": True})

    def post_remove(self, body):
        name = str(body.get("name", ""))
        files = lib_load()
        if not safe_name(name) or name not in files:
            raise ValueError("that image is not in the library")
        if cur_settings()["fw"] == name:
            raise ValueError("that image is selected; choose another first")
        try:
            os.unlink(lib_path(name))
        except OSError:
            pass
        del files[name]
        lib_save(files)
        self.send_json(200, {"ok": True})

    def post_cancel(self, body):
        CANCEL.set()
        self.send_json(200, {"ok": True})

    def post_net_restore(self, body):
        with JOB_LOCK:
            busy = JOB["state"] == "running"
        if busy:
            return self.send_json(409, {"message": "a job is running; cancel it first"})
        tests = net_restore()
        self.send_json(200, {"ok": tests_ok(tests), "tests": tests})

    def post_reset(self, body):
        with JOB_LOCK:
            busy = JOB["state"] == "running"
        if busy:
            return self.send_json(409, {"message": "a job is running; cancel it first"})
        if STATE["net"].get("added") and not tests_ok(net_restore()):
            return self.send_json(409, {"message": "this PC's network is not back yet; press Restore this PC's network now first"})
        state_reset()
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
    ap = argparse.ArgumentParser(prog="routerflasher", description="Flash new firmware onto a GL.iNet router, step by step.")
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
    left = net_pending_load()
    if left:
        print("The last run left a temporary address (%s on %s); putting the network back." % (left["added"], left["nic"]), flush=True)
        with STATE_LOCK:
            STATE["net"] = left
        net_restore()
    if not is_admin():
        print("warning: not %s; network changes will fail. %s" % (("administrator", "Open Terminal with Run as administrator.") if WINDOWS else ("root", "Start it with sudo.")), file=sys.stderr)
    flog("RouterFlasher %s started on %s (Python %s), data in %s" % (VERSION, "Windows" if WINDOWS else "Linux",
                                                                      sys.version.split()[0], DATA_DIR))
    atexit.register(net_restore_quiet)
    signal.signal(signal.SIGTERM, shutdown_net)
    signal.signal(signal.SIGINT, shutdown_net)
    ACCESS["code"] = new_access_code()
    if WINDOWS:
        windows_console_guard()
        print("%s %s is running. Open http://%s:%d in your browser." % (APP_NAME, VERSION, BIND_HOST, args.port), flush=True)
        print("Access code: %s   (new each time it starts; keep this window open while you work)" % ACCESS["code"], flush=True)
    else:
        print("%s %s listening on http://%s:%d" % (APP_NAME, VERSION, BIND_HOST, args.port), flush=True)
        print("Access code: %s   (new each time it starts; this PC's root password also works; keep this terminal open while you work)" % ACCESS["code"], flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0



PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RouterFlasher</title>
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
#s-pw{min-width:24rem}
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
    <h2 class="lg-title">RouterFlasher</h2>
    <form class="lg-form" id="login-form">
      <input class="lg-in" id="login-pw" type="password" autocomplete="current-password" placeholder="Root password of this PC" aria-label="Password" required>
      <button class="lg-btn" id="login-btn" type="submit">Log in</button>
    </form>
    <div id="login-err" class="lg-msg"></div>
  </div>
  <div class="lg-license">RouterFlasher · <a href="https://creativecommons.org/licenses/by-nc/4.0/" target="_blank" rel="noopener">CC BY-NC 4.0</a></div>
</div>
<header>
  <div class="hdr-left"><div class="logo">RouterFlasher</div><div class="logo-sub">GL.iNet router firmware</div></div>
  <div class="hdr-right"><div class="hdr-ver">v__VERSION__</div><button id="logout" type="button" hidden>Log out</button></div>
</header>
<div class="wrap" id="app" hidden>
  <div class="card" id="settings">
    <h3>This router</h3>
    <div class="hint" id="profile-line"></div>
    <div class="row"><label for="s-nic">Port on this PC</label><select id="s-nic"></select><button id="b-nics" type="button">Refresh ports</button></div>
    <div class="row"><label for="s-ip">Router address</label><input type="text" id="s-ip" placeholder="found automatically" autocomplete="off"></div>
    <div class="row"><label for="s-pw">Router password</label><input type="password" id="s-pw" placeholder="root password set in the router's admin page" autocomplete="off"><span class="hint" id="pw-note"></span></div>
    <div class="row"><label></label><label style="min-width:0"><input type="checkbox" id="s-label"> I read the label under the router and it says GL-AR300M16</label></div>
    <div class="row"><button id="b-save" class="go" type="button">Save</button><button id="b-where" type="button">Where am I?</button></div>
    <div id="where"></div>
  </div>
  <div id="steps"></div>
  <div class="card" id="logbox">
    <h3>Live log</h3>
    <div id="jobline" class="hint"></div>
    <div class="bar" id="bar" hidden><div id="barfill"></div></div>
    <div class="hint" id="jstat" role="status"></div>
    <pre id="log"></pre>
    <div class="row"><a href="/api/log/download" download style="color:var(--blue)">Download the log</a><button id="b-copylive" type="button">Copy last 200</button><span class="hint" id="copylivenote"></span></div>
    <div class="row"><button id="b-cancel" type="button" disabled>Cancel the running job</button><button id="b-restore" type="button">Restore this PC's network now</button><button id="b-reset" class="warn" type="button">Start over</button></div>
  </div>
  <div class="card" id="fullbox">
    <h3>Full log</h3>
    <div class="hint">Everything this tool did since it started (the last 5000 lines): steps, tests, and each command with its result. The router password is never shown. Copy it into a message when asking for help.</div>
    <pre id="fulllog"></pre>
    <div class="row"><button id="b-copylog" type="button">Copy last 200</button><a id="b-dllog" href="/api/log/download" download style="color:var(--blue)">Download the log</a><span class="hint" id="copynote"></span></div>
  </div>
  <div class="theme-row"><span class="theme-lbl">Theme</span><span class="theme-sw" role="group" aria-label="Page theme"><button type="button" class="theme-opt" data-theme-set="dark" aria-pressed="true">Dark</button><button type="button" class="theme-opt" data-theme-set="light" aria-pressed="false">Light</button></span></div>
</div>
<script>
var S=null,J=null,LOOK=null,LIB=[],NICS=[],UI={flash:'',skip:'',imp:''},last='',timer=null,busy=false;
var DESC={
preflight:'Checks that this PC can do the job: Debian 13 or Windows 11, root or administrator rights, ssh, ping, the network tools, disk space and a wired port.',
locate:'Finds the router. Plug a cable from this PC into the router LAN port (not WAN). It looks for the stock GL.iNet page, OpenWrt or the U-Boot recovery page and checks the model.',
firmware:'Look up, download and check the image. The hash is compared with the vendor value when there is one. The AR300M16 needs the .bin for the ar300m16, never the .img for the NAND model.',
network:'Pick the method. A: the router boots, so the image goes over ssh and sysupgrade. B: recovery mode; this PC takes 192.168.1.2 for a while and sends the image to the U-Boot page.',
backup:'Method A only. Reads each flash partition over ssh, including the Wi-Fi calibration (art), and compares each copy with the router own hash.',
stageA:'Copies the image into the router RAM and has the router check it with sysupgrade -T.',
stageB:'Unplug the router power. Hold the reset button. Plug the power in while still holding reset. The LEDs flash about five times, then stay lit; release reset. This step waits for the U-Boot page.',
flash:'Writes the image to the router. Do not unplug the power until it has restarted. Type FLASH to confirm.',
restore:'Removes the temporary address from this PC and asks for a normal one again.',
wait:'Waits for the router to restart on the new firmware (usually 3 to 5 minutes).',
verify:'Checks that the new firmware answers, the MAC address is unchanged and, over ssh when a password is set, the version and the Wi-Fi radio.',
report:'Saves a report with every test and its result.'};
var CHIP={todo:'To do',running:'Running',pass:'Passed',fail:'Failed',skip:'Skipped'};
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
function fillSettings(){var s=S.settings;$('profile-line').textContent=S.profile.title+' - '+S.profile.flash;
var nic=$('s-nic');if(document.activeElement!==nic){nic.textContent='';nic.appendChild(h('option',{value:'',text:'(choose automatically)'}));NICS.forEach(function(n){nic.appendChild(h('option',{value:n.name,text:n.name+(n.wireless?' (Wi-Fi)':'')+(n.carrier?' - cable':' - no cable')+(n.default_route?(n.gateways&&n.gateways.length?' - default route via '+n.gateways.join(', '):' - default route'):'')}))});nic.value=s.nic}
if(document.activeElement!==$('s-ip'))$('s-ip').value=s.router_ip;
$('s-label').checked=!!s.label_ok;$('pw-note').textContent=s.password_set?'password is held in memory only':'not set'}
async function loadNics(){var j=await api('GET','/api/nics');NICS=j.nics}
function saveBody(){var b={nic:$('s-nic').value,router_ip:$('s-ip').value.trim(),label_ok:$('s-label').checked};var pw=$('s-pw').value;if(pw){b.password=pw}return b}
function settingsDirty(){var s=S.settings;return !!$('s-pw').value||$('s-ip').value.trim()!==(s.router_ip||'')||($('s-nic').value||'')!==(s.nic||'')||$('s-label').checked!==!!s.label_ok}
async function saveIfDirty(){if(settingsDirty()){S=await api('POST','/api/settings',saveBody());$('s-pw').value=''}}
async function saveLabel(){await act(async function(){S=await api('POST','/api/settings',{label_ok:$('s-label').checked})})}
async function saveSettings(){await act(async function(){S=await api('POST','/api/settings',saveBody());$('s-pw').value=''})}
async function where(){await act(async function(){say('Looking for the router...');var j=await api('POST','/api/whereami',{nic:$('s-nic').value,ip:$('s-ip').value.trim()});NICS=j.nics;var box=$('where');box.textContent='';
var t=h('table',{},h('tr',{},h('th',{text:'Address'}),h('th',{text:'Answers ping'}),h('th',{text:'Ports 22 / 80 / 443'}),h('th',{text:'It looks like'})));
j.probes.forEach(function(p){t.appendChild(h('tr',{},h('td',{text:p.ip}),h('td',{text:p.ping?'yes':'no'}),h('td',{text:['22','80','443'].map(function(x){return p.ports[x]?'open':'closed'}).join(' / ')}),h('td',{text:p.label+(p.title?' ('+p.title+')':'')})))});
box.appendChild(t);box.appendChild(h('div',{cls:'hint',text:j.found?('Found: '+j.found.ip+' is '+j.found.label+'.'):'Nothing answered. Check that the cable is in the router LAN port and that the router has power.'}));say('')})}
function testList(tests){if(!tests||!tests.length)return null;var ul=h('ul',{cls:'tests'});tests.forEach(function(t){ul.appendChild(h('li',{},h('span',{cls:'lv '+t.level,text:t.level}),h('span',{},h('span',{text:t.name}),t.detail?h('span',{cls:'dt',text:' - '+t.detail}):null)))});return ul}
function runBtn(id,label,extra){var o=S.order.filter(function(x){return x.id===id})[0],st=S.steps[id].state;var b=h('button',{cls:'go',type:'button',text:label||(st==='pass'?'Run again':'Run this step'),onclick:function(){act(async function(){await saveIfDirty();var body={step:id};if(extra)for(var k in extra)body[k]=extra[k]();await api('POST','/api/step/run',body)})}});
if(o.blocked||(J&&J.state==='running'))b.disabled=true;return b}
function controls(id,o){var st=S.steps[id].state,box=h('div',{cls:'row'});
if(id==='preflight'&&!S.windows&&S.missing&&S.missing.length){var ib=h('button',{type:'button',text:'Install missing packages ('+S.missing.join(', ')+')',onclick:function(){act(function(){return api('POST','/api/deps/install',{})})}});if(J&&J.state==='running')ib.disabled=true;box.appendChild(ib)}
if(id==='network'){var m=S.settings.method;box.appendChild(h('label',{style:'min-width:0'},h('input',{type:'radio',name:'meth',checked:m==='A'?'checked':false,onchange:function(){setMethod('A')}})," Method A: the router boots (ssh + sysupgrade)"));
box.appendChild(h('label',{style:'min-width:0'},h('input',{type:'radio',name:'meth',checked:m==='B'?'checked':false,onchange:function(){setMethod('B')}})," Method B: U-Boot recovery"));
if(S.locate.suggest)box.appendChild(h('span',{cls:'hint',text:'Suggested from what was found: Method '+S.locate.suggest}))}
if(id==='backup'&&!o.blocked&&st!=='pass'){box.appendChild(h('input',{type:'text',placeholder:'type NO BACKUP to skip',value:UI.skip,oninput:function(e){UI.skip=e.target.value}}));box.appendChild(h('button',{type:'button',text:'Skip the backup',onclick:function(){act(function(){return api('POST','/api/step/skip',{step:'backup',confirm:UI.skip})})}}))}
if(id==='flash'){box.appendChild(h('input',{type:'text',placeholder:'type FLASH',value:UI.flash,oninput:function(e){UI.flash=e.target.value}}))}
var label=id==='flash'?'Flash now':null;
box.appendChild(runBtn(id,label,id==='flash'?{confirm:function(){return UI.flash}}:null));return box}
function stepsView(){var box=$('steps');box.textContent='';var n=0;
S.order.forEach(function(o){n++;var s=S.steps[o.id],id=o.id;var dkey=id==='stage'?(S.settings.method==='B'?'stageB':'stageA'):id;
var title=o.title;if(id==='stage')title=S.settings.method==='B'?'Put the router in recovery mode':'Copy the image to the router';
var card=h('div',{cls:'step st-'+s.state+(o.applies?'':' na')});
card.appendChild(h('div',{cls:'shead'},h('span',{cls:'num',text:String(n)}),h('span',{cls:'stitle',text:title}),h('span',{cls:'chip '+s.state,text:CHIP[s.state]||s.state})));
var body=h('div',{cls:'sbody'});body.appendChild(h('div',{cls:'hint',text:DESC[dkey]}));
if(!o.applies){body.appendChild(h('div',{cls:'hint',text:'Not used with Method '+S.settings.method+'.'}))}
else{if(id==='firmware')body.appendChild(firmwareView());
body.appendChild(controls(id,o));
if(o.blocked&&s.state==='todo')body.appendChild(h('div',{cls:'locked',text:'Locked: '+o.blocked}));
if(id==='report'&&S.report&&S.report.txt)body.appendChild(h('a',{href:'/api/report',text:'Download the report',style:'color:var(--blue)'}));
var tl=testList(s.tests);if(tl)body.appendChild(tl)}
card.appendChild(body);box.appendChild(card)})}
async function setMethod(m){await act(async function(){S=await api('POST','/api/settings',{method:m})})}
function firmwareView(){var d=h('div',{});var r=h('div',{cls:'row'});
r.appendChild(h('button',{type:'button',text:'Look up firmware online',onclick:function(){act(async function(){say('Asking the vendor sites...');LOOK=await api('POST','/api/firmware/lookup',{});say('')})}}));
r.appendChild(h('span',{cls:'hint',text:'GL.iNet and OpenWrt; the PC downloads, not the router.'}));d.appendChild(r);
if(LOOK){var errs=Object.keys(LOOK.errors||{});if(LOOK.offline)d.appendChild(h('div',{cls:'err',text:LOOK.offline}));errs.forEach(function(k){d.appendChild(h('div',{cls:'err',text:k+' lookup failed: '+LOOK.errors[k]+'. You can still use a file from this PC below.'}))});
if(LOOK.items.length){var t=h('table',{},h('tr',{},h('th',{text:'Source'}),h('th',{text:'Version'}),h('th',{text:'File'}),h('th',{text:'Hash'}),h('th',{text:''})));
LOOK.items.forEach(function(i){t.appendChild(h('tr',{},h('td',{text:i.source}),h('td',{text:i.version}),h('td',{text:i.name,title:i.note}),h('td',{text:i.verified?'vendor value':'none published'}),h('td',{},h('button',{type:'button',text:'Download',disabled:(J&&J.state==='running')?'disabled':false,onclick:function(){act(function(){return api('POST','/api/firmware/download',{id:i.id})})}}))))});d.appendChild(t)}}
d.appendChild(h('div',{cls:'hint',text:'Firmware library on this PC:'}));
if(!LIB.length)d.appendChild(h('div',{cls:'hint',text:'(empty)'}));
else{var lt=h('table',{},h('tr',{},h('th',{text:'File'}),h('th',{text:'Source'}),h('th',{text:'Verified'}),h('th',{text:''})));
LIB.forEach(function(f){var sel=S.settings.fw===f.name;lt.appendChild(h('tr',{cls:sel?'sel':''},h('td',{text:f.name,title:f.sha256}),h('td',{text:f.source}),h('td',{text:f.verified?'yes':'no'}),h('td',{},h('button',{type:'button',text:sel?'Selected':'Use this',disabled:sel?'disabled':false,onclick:function(){act(async function(){S=await api('POST','/api/settings',{fw:f.name})})}}),' ',h('button',{type:'button',text:'Remove',disabled:sel?'disabled':false,onclick:function(){act(function(){return api('POST','/api/firmware/remove',{name:f.name})})}}))))});d.appendChild(lt)}
var ir=h('div',{cls:'row'});ir.appendChild(h('input',{type:'text',placeholder:'/home/you/glinet_fw/openwrt-ar300m16-....bin',value:UI.imp,oninput:function(e){UI.imp=e.target.value},style:'min-width:24rem'}));
ir.appendChild(h('button',{type:'button',text:'Use a file from this PC',onclick:function(){act(function(){return api('POST','/api/firmware/import',{path:UI.imp})})}}));d.appendChild(ir);
d.appendChild(h('div',{cls:'row'},h('label',{style:'min-width:0'},h('input',{type:'checkbox',checked:S.settings.unverified_ok?'checked':false,onchange:function(e){act(async function(){S=await api('POST','/api/settings',{unverified_ok:e.target.checked})})}})," Accept an image even when the vendor published no hash for it")));return d}
var FULL={seq:0,lines:[]};
async function fullLog(){try{var j=await api('GET','/api/log?since='+FULL.seq);if(j.seq<FULL.seq){FULL={seq:0,lines:[]};return}
if(j.lines.length){FULL.lines=FULL.lines.concat(j.lines);if(FULL.lines.length>5000)FULL.lines=FULL.lines.slice(-5000);var pre=$('fulllog');var atEnd=pre.scrollTop+pre.clientHeight>=pre.scrollHeight-30;pre.textContent=FULL.lines.join('\n');if(atEnd)pre.scrollTop=pre.scrollHeight}FULL.seq=j.seq}catch(e){}}
async function copyLast(all,what,noteId){var lines=all.slice(-200);var note=$(noteId);if(!lines.length){note.textContent='The log is empty.';return}
var text='== RouterFlasher __VERSION__ · '+what+' · '+location.hostname+' · last '+lines.length+(lines.length===1?' line':' lines')+' · copied '+new Date().toLocaleString()+' ==\n'+lines.join('\n')+'\n';
try{await navigator.clipboard.writeText(text);note.textContent='Copied '+lines.length+' lines.'}catch(e){var t=document.createElement('textarea');t.value=text;document.body.appendChild(t);t.select();var ok=false;try{ok=document.execCommand('copy')}catch(e2){}t.remove();note.textContent=ok?'Copied '+lines.length+' lines.':'Copy was blocked; use Download the log.'}}
function copyLog(){return copyLast(FULL.lines,'full log','copynote')}
function copyLive(){return copyLast((J&&J.log)||[],'live log','copylivenote')}
function logView(){var lines=(J&&J.log)||[];var pre=$('log');var atEnd=pre.scrollTop+pre.clientHeight>=pre.scrollHeight-30;pre.textContent=lines.join('\n');if(atEnd)pre.scrollTop=pre.scrollHeight;
var run=J&&J.state==='running';$('b-cancel').disabled=!run;var p=J&&J.progress;$('bar').hidden=!(run&&p&&p.total);if(p&&p.total)$('barfill').style.width=Math.min(100,Math.round(100*p.done/p.total))+'%';$('jstat').textContent=(run&&J.status)||'';
if(run)say('Running: '+(J.step||J.kind)+'...');else if(J&&J.state==='failed')say('The last job failed. Read the tests above.',true);else if(J&&J.state==='done')say('Last job finished.')}
async function refresh(force){if(busy)return;busy=true;try{var a=await Promise.all([api('GET','/api/state'),api('GET','/api/job'),api('GET','/api/firmware/library')]);S=a[0];J=a[1];LIB=a[2].files;
var sig=JSON.stringify([S,J,LIB,LOOK]);showApp();fillSettings();if(sig!==last||force){last=sig;stepsView();logView()}}catch(e){if(e.message!=='login required')say(e.message,true)}busy=false;
if(!$('app').hidden){timer=setTimeout(function(){refresh(false)},(J&&J.state==='running')?1000:4000)}}
async function boot(){try{await loadNics()}catch(e){}await refresh(true)}
$('login-form').addEventListener('submit',doLogin);$('logout').addEventListener('click',doLogout);
$('b-save').addEventListener('click',saveSettings);$('b-copylog').addEventListener('click',copyLog);$('b-copylive').addEventListener('click',copyLive);setInterval(fullLog,2000);$('s-label').addEventListener('change',saveLabel);$('s-pw').addEventListener('keydown',function(e){if(e.key==='Enter')saveSettings()});$('b-where').addEventListener('click',where);
$('b-nics').addEventListener('click',function(){act(loadNics)});
$('b-cancel').addEventListener('click',function(){act(function(){return api('POST','/api/job/cancel',{})})});
$('b-restore').addEventListener('click',function(){act(async function(){var j=await api('POST','/api/net/restore',{});say(j.ok?'Network restored.':'Network could not be fully restored: '+j.tests.filter(function(t){return t.level==='fail'}).map(function(t){return t.name}).join('; '),!j.ok)})});
$('b-reset').addEventListener('click',function(){if(confirm('Forget every step and start again? Downloaded firmware and backups are kept.'))act(function(){return api('POST','/api/reset',{})})});
boot();
</script>
</body></html>
"""


if __name__ == "__main__":
    sys.exit(main())
