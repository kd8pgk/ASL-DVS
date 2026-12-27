#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import argparse
import glob
import ipaddress
import json
import os
import pwd
import re
import secrets
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.parse
import zlib
from collections import OrderedDict, deque
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = "0.1.0"
DATE_STR = "2026-12-27"
APP_NAME = "DMR_1701_Gateway"
PORT = 8988

INSTALL_BIN_PATH = "/usr/local/bin/dmrgate.py"
INSTALL_DIR = "/usr/local/lib/asl_dvs/dmrgate"
SERVICE_NAME = "dmrgate.service"
SYSTEMD_SERVICE_PATH = "/etc/systemd/system/dmrgate.service"
_SYSTEMD_UNIT_DIR = "/etc/systemd/system"

CONFIG_DIR = os.environ.get("DMRGATE_CONFIG_DIR", "/etc/asl_dvs/dmrgate")
CONF_PATH = os.path.join(CONFIG_DIR, "dmrgate.json")
HOST_INI = "MMDVM-Host.ini"
NET_INI = "DMRGateway.ini"
RUN_DIR = os.environ.get("DMRGATE_RUN_DIR", "/run/asl_dvs/dmrgate")
STATE_DIR = os.environ.get("DMRGATE_STATE_DIR", "/var/lib/asl_dvs/dmrgate")
PROGRAM_DIR = os.environ.get("DMRGATE_PROGRAM_DIR", "/usr/local/lib/asl_dvs/dmrgate/hotspot")
UNIT_DIR = os.environ.get("DMRGATE_UNIT_DIR", _SYSTEMD_UNIT_DIR)
UNIT_DIRS = (UNIT_DIR, "/lib/systemd/system", "/usr/lib/systemd/system")
JOB_PATH = os.path.join(STATE_DIR, "install.json")
JOB_LOG = os.path.join(STATE_DIR, "install.log")
BUILD_DIR = os.path.join(STATE_DIR, "build")
NODE_TLS_DIR = os.environ.get("ASL_DVS_NODE_TLS", "/etc/asl_dvs/tls/node")
TLS_SOURCES = ("/etc/asl_dvs/nodetalker_tls",)
TLS_DIR = os.path.join(CONFIG_DIR, "tls")
SYS_DIR = "/sys"
DEV_DIR = "/dev"
MAX_CONN_GLOBAL = 32
MAX_CONN_PER_IP = 12
ZIP_MIN = 1024
MAX_JSON_BYTES = 16384

RADIO_USB = ("1fc9", "0094")
HOST_UNIT = "mmdvmhost.service"
NET_UNIT = "dmrgateway.service"
UNITS = (HOST_UNIT, NET_UNIT, SERVICE_NAME)
UNIT_MARK = "# Written by DMR_1701_Gateway. Changes here are replaced."
JOB_UNIT = "dmrgate-install"
NET_NAME = "BrandMeister"
NET_PORT = 62031
HOST_UDP = 62032
GATE_UDP = 62031
BM_SERVERS = ("3102.master.brandmeister.network", "3103.master.brandmeister.network", "3104.master.brandmeister.network")
POWERS = ("250 mW", "500 mW", "1 W", "2.5 W", "5 W")
RF_LEVELS = (0, 26, 51, 76, 99)
CW_MINUTES = (0, 5, 10, 15, 30)
LIMITS = (60, 120, 180)
BANDS = ((Decimal(136), Decimal(174)), (Decimal(400), Decimal(480)))

PROGRAMS = OrderedDict([
    ("host", {"name": "MMDVM-Host", "url": "https://github.com/g4klx/MMDVM-Host.git",
              "commit": "c0fde1d4252dfd75b849b92e86dd7d6a7e265b13",
              "make": ("CFLAGS=-O2 -Wall -std=c++17 -Wno-psabi -pthread -MMD -MD", "LDFLAGS=")}),
    ("net", {"name": "DMRGateway", "url": "https://github.com/g4klx/DMRGateway.git",
             "commit": "45135141068e2f3581806c5c1600237841daa93e",
             "make": ("CFLAGS=-O2 -Wall -std=c++0x -MMD -MD -pthread", "LDFLAGS=")}),
])
PACKAGES = ("g++", "make", "git", "ca-certificates", "libmosquitto-dev", "nlohmann-json3-dev", "mosquitto")
STEPS = OrderedDict([
    ("radio", ("Find the radio", "USB ID 1FC9:0094")),
    ("tools", ("Get the build tools", "Debian packages, and the local message broker")),
    ("host", ("Build MMDVM-Host", "Runs the radio")),
    ("net", ("Build DMRGateway", "Joins the DMR networks")),
    ("boot", ("Start at boot", "Both services on")),
])
BUILD_FREE_MB = 500
RETRY_SEC = 10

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


_log = deque(maxlen=400)
_log_lock = threading.Lock()


def log_event(message, level="info"):
    msg = "".join(ch if ch >= " " or ch == "\t" else " " for ch in str(message))
    with _log_lock:
        _log.append((time.strftime("%Y-%m-%d %H:%M:%S"), level, msg))
    try:
        print("[%s] %s" % (level, msg), flush=True)
    except Exception:
        pass


def log(msg, *args):
    log_event(msg % args if args else msg)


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


def sess_cookie_name(name, secure):
    return ("__Host-" if secure else "") + name


def sess_cookie(name, token, max_age, secure):
    parts = [sess_cookie_name(name, secure) + "=" + token, "Path=/", "HttpOnly", "SameSite=Strict",
             "Max-Age=%d" % max(0, int(max_age))]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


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


def _parse_ip(text):
    import ipaddress
    try:
        ip = ipaddress.ip_address(str(text).strip().strip("[]"))
    except ValueError:
        return None
    return ip.ipv4_mapped or ip if ip.version == 6 else ip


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


_AUTH_ACCOUNT = "root"
_crypt = CryptCheck(lambda text: log_event(text, "warn"))
_SESSION_COOKIE_NAME = "asl_dvs_session"
_SESS_POLICY = sess_policy("standard")
_SHARED_AUTH_DIR = "/run/asl_dvs"
_sess_local = threading.local()
_stamp_cache = [0.0, ""]
_TAILNET = ipaddress.ip_network("100.64.0.0/10")
_PROXY_HEADERS = ("Forwarded", "X-Forwarded-For", "X-Real-IP", "CF-Connecting-IP", "Tailscale-Funnel-Request")


def _verify_root_password(password):
    return verify_password(password, _AUTH_ACCOUNT, _crypt, lambda text: log_event(text, "warn"), fallback=False)


def _pw_stamp():
    now = time.time()
    if now - _stamp_cache[0] > 5:
        try:
            hashed = read_shadow_hash(_AUTH_ACCOUNT)
        except Exception:
            hashed = None
        if hashed is not None:
            _stamp_cache[0] = now
            _stamp_cache[1] = sess_stamp(hashed)
    return _stamp_cache[1] or None


def _auth_warn(message):
    log_event(message, "warn")


def _issue_session():
    return auth_issue(_SESS_POLICY, _pw_stamp() or "", _auth_warn)


def _check_session(token, touch=True):
    _sess_local.renew = 0
    ok, age = auth_check(token, _SESS_POLICY, _pw_stamp(), touch, _auth_warn)
    if ok and age:
        _sess_local.renew = age
    return ok


def _revoke_all_sessions():
    return auth_revoke_all(_auth_warn)


def _lockout_remaining(ip, wan=False):
    return auth_lock_wait(ip, wan, _auth_warn)


def _record_failure(ip, wan=False):
    wait, _n = auth_lock_fail(ip, wan, _auth_warn)
    if wait > 0:
        log_event("Auth: %s locked out for %ds after repeated failed attempts" % (ip, int(wait)), "warn")


def _record_success(ip):
    auth_lock_ok(ip, _auth_warn)


def _is_lan(text):
    ip = _parse_ip(text)
    if ip is None:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or (ip.version == 4 and ip in _TAILNET)


class SettingsError(Exception):
    pass


SETTINGS_LOCK = threading.Lock()
_SETTINGS = {"now": None}
CALL_RE = re.compile(r"^(?=.*[A-Z])(?=.*[0-9])[A-Z0-9]{3,8}(?:/[A-Z0-9]{1,3})?$")
HOST_RE = re.compile(r"^(?=.{4,120}$)[a-z0-9](?:[a-z0-9-]{0,62})(?:\.[a-z0-9][a-z0-9-]{0,62})+$")


def default_settings():
    return {"server": {"https": True, "allow_wan": False},
            "radio": {"freq": "438.800", "cc": 1, "power": 0, "call": "", "id": "", "suffix": "01", "cwid": 10, "limit": 180},
            "bm": {"server": "3104.master.brandmeister.network", "password": ""}}


def _text(value, limit=200):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return ""
    return str(value).strip()[:limit]


def _pick(value, allowed, what):
    if isinstance(value, bool):
        raise SettingsError("Pick %s from the list." % what)
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise SettingsError("Pick %s from the list." % what)
    if value not in allowed:
        raise SettingsError("Pick %s from the list." % what)
    return value


def check_freq(value):
    text = _text(value, 20)
    if not re.match(r"^\d{3}(?:\.\d{1,5})?$", text):
        raise SettingsError("Type the frequency in MHz, for example 438.800.")
    try:
        mhz = Decimal(text)
    except InvalidOperation:
        raise SettingsError("Type the frequency in MHz, for example 438.800.")
    if not any(low <= mhz <= high for low, high in BANDS):
        raise SettingsError("The DM-1701 covers 136-174 and 400-480 MHz.")
    whole, _, part = text.partition(".")
    return whole + "." + part.ljust(3, "0")


def check_radio(body, cur):
    new = dict(cur)
    if "freq" in body:
        new["freq"] = check_freq(body["freq"])
    if "cc" in body:
        new["cc"] = _pick(body["cc"], range(16), "the color code")
    if "power" in body:
        new["power"] = _pick(body["power"], range(len(POWERS)), "the transmit power")
    if "cwid" in body:
        new["cwid"] = _pick(body["cwid"], CW_MINUTES, "how often the call sign is sent")
    if "limit" in body:
        new["limit"] = _pick(body["limit"], LIMITS, "the longest transmission")
    if "call" in body:
        call = _text(body["call"], 20).upper()
        if not CALL_RE.match(call):
            raise SettingsError("Type your call sign, letters and numbers only.")
        new["call"] = call
    if "id" in body:
        did = _text(body["id"], 20)
        if not re.match(r"^[1-9][0-9]{6}$", did):
            raise SettingsError("Your DMR ID has 7 digits. Put the hotspot number in its own box.")
        new["id"] = did
    if "suffix" in body:
        suffix = _text(body["suffix"], 4)
        if not re.match(r"^[0-9]{1,2}$", suffix) or not int(suffix):
            raise SettingsError("The hotspot number is 01 to 99.")
        new["suffix"] = suffix.zfill(2)
    return new


def check_bm(body, cur):
    new = dict(cur)
    if "server" in body:
        host = _text(body["server"], 200).lower().rstrip(".")
        if not HOST_RE.match(host):
            raise SettingsError("Type the BrandMeister server's name, for example 3104.master.brandmeister.network.")
        new["server"] = host
    if body.get("forget") is True:
        new["password"] = ""
    elif body.get("password"):
        word = body["password"]
        if not isinstance(word, str) or not 4 <= len(word) <= 64 or any(not " " <= ch <= "~" for ch in word) or word != word.strip():
            raise SettingsError("The hotspot password is 4 to 64 plain characters, with no space at either end.")
        new["password"] = word
    return new


def clean_settings(raw):
    out = default_settings()
    if not isinstance(raw, dict):
        return out
    server = raw.get("server") if isinstance(raw.get("server"), dict) else {}
    for key in out["server"]:
        if isinstance(server.get(key), bool):
            out["server"][key] = server[key]
    for part, check in (("radio", check_radio), ("bm", check_bm)):
        have = raw.get(part) if isinstance(raw.get(part), dict) else {}
        for key in out[part]:
            if have.get(key) in (None, ""):
                continue
            try:
                out[part] = check({key: have[key]}, out[part])
            except SettingsError as exc:
                log_event("Settings: %s.%s was left at its default: %s" % (part, key, exc), "warn")
    return out


def load_settings():
    try:
        with open(CONF_PATH, encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, dict):
            raise ValueError("it does not hold settings")
    except FileNotFoundError:
        raw = None
    except (OSError, ValueError) as exc:
        log_event("Settings: could not read %s (%s); using defaults" % (CONF_PATH, exc), "warn")
        settings_set_aside(CONF_PATH)
        raw = None
    return clean_settings(raw)


def make_config_dir():
    os.makedirs(CONFIG_DIR, mode=0o700, exist_ok=True)
    os.chmod(CONFIG_DIR, 0o700)


def settings_set_aside(path):
    kept = "%s.damaged-%s" % (path, time.strftime("%Y%m%d-%H%M%S"))
    try:
        os.replace(path, kept)
    except OSError as e:
        log_event("Settings: could not keep the damaged file: %s" % e, "err")
        return
    log_event("Settings: the damaged file is kept as %s" % kept, "warn")


def write_settings(s):
    body = json.dumps(s, indent=2, sort_keys=True) + "\n"
    os.makedirs(CONFIG_DIR, exist_ok=True)
    return atomic_write(CONF_PATH, body, mode=0o600, skip_same=True)


def settings_now():
    if _SETTINGS["now"] is None:
        _SETTINGS["now"] = load_settings()
    return _SETTINGS["now"]


def settings_missing(settings):
    out = []
    if not settings["radio"]["call"]:
        out.append("your call sign")
    if not settings["radio"]["id"]:
        out.append("your DMR ID")
    if not settings["bm"]["password"]:
        out.append("your BrandMeister hotspot password")
    return out


def hotspot_id(settings):
    return settings["radio"]["id"] + settings["radio"]["suffix"] if settings["radio"]["id"] else ""


def read_sys(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def find_radio():
    for pattern in ("ttyACM*", "ttyUSB*"):
        for tty in sorted(glob.glob(os.path.join(SYS_DIR, "class", "tty", pattern))):
            here = os.path.realpath(os.path.join(tty, "device"))
            for _ in range(5):
                if (read_sys(os.path.join(here, "idVendor")).lower(), read_sys(os.path.join(here, "idProduct")).lower()) == RADIO_USB:
                    dev = os.path.basename(tty)
                    port = os.path.join(DEV_DIR, dev)
                    for link in sorted(glob.glob(os.path.join(DEV_DIR, "serial", "by-id", "*"))):
                        if os.path.realpath(link) == os.path.realpath(port):
                            port = link
                            break
                    return {"dev": dev, "port": port, "product": read_sys(os.path.join(here, "product"))[:60]}
                here = os.path.dirname(here)
    return None


def _ini(sections):
    out = []
    for name, rows in sections:
        out.append("[%s]" % name)
        out.extend("%s=%s" % (key, value) for key, value in rows)
        out.append("")
    return "\n".join(out)


def freq_hz(settings):
    return int(Decimal(settings["radio"]["freq"]) * 1000000)


def mmdvm_ini(settings, port):
    r = settings["radio"]
    hz = freq_hz(settings)
    off = [(name, [("Enable", 0)]) for name in ("Transparent Data", "D-Star", "DMR Trunking", "System Fusion", "P25", "NXDN",
                                                 "POCSAG", "FM", "D-Star Network", "System Fusion Network", "P25 Network",
                                                 "NXDN Network", "POCSAG Network", "FM Network", "Lock File", "Remote Control")]
    return "# Written by DMR_1701_Gateway from its settings page. Changes here are replaced.\n" + _ini([
        ("General", [("Callsign", r["call"]), ("Id", hotspot_id(settings)), ("Timeout", r["limit"]), ("Duplex", 0),
                     ("RFModeHang", 10), ("NetModeHang", 3), ("Daemon", 0)]),
        ("Log", [("DisplayLevel", 2), ("MQTTLevel", 0)]),
        ("MQTT", [("Host", "127.0.0.1"), ("Port", 1883), ("Keepalive", 60), ("Auth", 0), ("Name", "mmdvm")]),
        ("CW Id", [("Enable", 1 if r["cwid"] else 0), ("Time", r["cwid"] or 10), ("Callsign", r["call"])]),
        ("Modem", [("Protocol", "uart"), ("UARTPort", port), ("UARTSpeed", 115200), ("RXFrequency", hz),
                   ("TXFrequency", hz), ("RFLevel", RF_LEVELS[r["power"]]), ("Trace", 0), ("Debug", 0)]),
        ("DMR", [("Enable", 1), ("Beacons", 0), ("ColorCode", r["cc"]), ("SelfOnly", 0), ("EmbeddedLCOnly", 0),
                 ("DumpTAData", 0), ("CallHang", 3), ("TXHang", 4)]),
        ("DMR Network", [("Enable", 1), ("LocalAddress", "127.0.0.1"), ("LocalPort", HOST_UDP),
                         ("GatewayAddress", "127.0.0.1"), ("GatewayPort", GATE_UDP), ("Jitter", 360), ("Slot1", 0), ("Slot2", 1), ("ModeHang", 3), ("Debug", 0)]),
    ] + off)


def gateway_ini(settings):
    r, bm = settings["radio"], settings["bm"]
    hz = freq_hz(settings)
    return "# Written by DMR_1701_Gateway from its settings page. Changes here are replaced.\n" + _ini([
        ("General", [("Id", hotspot_id(settings)), ("Timeout", 10), ("RFTimeout", 10), ("NetTimeout", 7),
                     ("RptAddress", "127.0.0.1"), ("RptPort", HOST_UDP), ("LocalAddress", "127.0.0.1"),
                     ("LocalPort", GATE_UDP), ("RuleTrace", 0), ("Daemon", 0), ("Debug", 0)]),
        ("Log", [("DisplayLevel", 2), ("MQTTLevel", 0)]),
        ("Voice", [("Enabled", 0)]),
        ("Info", [("Callsign", r["call"]), ("TXFrequency", hz), ("RXFrequency", hz), ("Power", 1), ("ColorCode", r["cc"]),
                  ("Duplex", 0), ("Slot1", 0), ("Slot2", 1), ("Latitude", "0.0"), ("Longitude", "0.0"), ("Height", 0),
                  ("Location", "Hotspot"), ("Description", "DMR_1701_Gateway")]),
        ("XLX Network", [("Enabled", 0)]),
        ("DMR Network 1", [("Enabled", 1), ("Name", NET_NAME), ("Address", bm["server"]), ("Port", NET_PORT),
                           ("PassAllTG", 2), ("PassAllPC", 2), ("Password", '"%s"' % bm["password"]),
                           ("Location", 0), ("Debug", 0)]),
        ("GPSD", [("Enable", 0)]),
        ("APRS", [("Enable", 0)]),
        ("MQTT", [("Address", "127.0.0.1"), ("Port", 1883), ("Keepalive", 60), ("Auth", 0), ("Name", "dmr-gateway")]),
        ("Dynamic TG Control", [("Enable", 0)]),
        ("Remote Commands", [("Enable", 0)]),
    ])


def program_path(key):
    return os.path.join(PROGRAM_DIR, "bin", PROGRAMS[key]["name"])


def hotspot_units():
    def unit(text, after, key, ini):
        path = os.path.join(CONFIG_DIR, ini)
        return """%s
[Unit]
Description=%s
After=network-online.target mosquitto.service%s
Wants=network-online.target%s
ConditionPathExists=%s
StartLimitIntervalSec=0

[Service]
Type=simple
DynamicUser=yes
%sLoadCredential=%s:%s
ExecStart=%s ${CREDENTIALS_DIRECTORY}/%s
Restart=always
RestartSec=10
TimeoutStopSec=10
NoNewPrivileges=yes
ProtectHome=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
""" % (UNIT_MARK, text, after, after, path, "SupplementaryGroups=dialout\n" if key == "host" else "", ini, path,
            program_path(key), ini)
    return OrderedDict([
        (NET_UNIT, unit("DMRGateway: joins the DMR networks (DMR_1701_Gateway)", "", "net", NET_INI)),
        (HOST_UNIT, unit("MMDVM-Host: runs the DM-1701 hotspot (DMR_1701_Gateway)", " " + NET_UNIT, "host", HOST_INI)),
    ])


def unit_owner(name):
    for folder in UNIT_DIRS:
        path = os.path.join(folder, name)
        if not os.path.lexists(path):
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                return "ours" if fh.readline().strip() == UNIT_MARK else "other"
        except OSError:
            return "other"
    return ""


def other_hotspot():
    for name in (HOST_UNIT, NET_UNIT):
        if unit_owner(name) == "other":
            return "Another program on this Pi already has a service called %s. DMR_1701_Gateway needs a Pi of its own." % name
    if any(os.path.lexists(os.path.join(folder, "mmdvm_bridge.service")) for folder in UNIT_DIRS):
        return "DVSwitch is on this Pi and uses the same ports. DMR_1701_Gateway needs a Pi of its own."
    return ""


def write_hotspot_files(settings, port=None):
    if port is None:
        radio = find_radio()
        port = radio["port"] if radio else _last_port()
    make_config_dir()
    atomic_write(os.path.join(CONFIG_DIR, HOST_INI), mmdvm_ini(settings, port), mode=0o600, skip_same=True)
    atomic_write(os.path.join(CONFIG_DIR, NET_INI), gateway_ini(settings), mode=0o600, skip_same=True)


def drop_hotspot_files():
    gone = []
    for name in (HOST_INI, NET_INI):
        path = os.path.join(CONFIG_DIR, name)
        try:
            os.remove(path)
            gone.append(path)
        except FileNotFoundError:
            pass
    return gone


def _last_port():
    try:
        with open(os.path.join(CONFIG_DIR, HOST_INI), encoding="utf-8") as fh:
            found = re.search(r"^UARTPort=(/dev/\S+)$", fh.read(), re.M)
        if found:
            return found.group(1)
    except OSError:
        pass
    return "/dev/ttyACM0"


def programs_ready():
    return all(os.path.isfile(program_path(key)) for key in PROGRAMS)


def hotspot_complete():
    return programs_ready() and all(unit_owner(name) == "ours" for name in (HOST_UNIT, NET_UNIT))


def hotspot_start(settings):
    write_hotspot_files(settings)
    for args in (("enable", NET_UNIT, HOST_UNIT), ("restart", NET_UNIT, HOST_UNIT)):
        done = _systemctl(*args)
        if done.returncode != 0:
            return (done.stderr or done.stdout).strip()[-300:] or "systemctl %s failed" % args[0]
    return ""


def _job_blank():
    return {"action": "", "pid": 0, "running": False, "started": 0, "ended": 0, "ok": False, "message": "",
            "steps": {}, "commits": {}, "versions": {}}


def job_load():
    job = _job_blank()
    try:
        with open(JOB_PATH, encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return job
    if isinstance(raw, dict):
        for key, blank in job.items():
            if type(raw.get(key)) in ((int, float) if type(blank) is int else (type(blank),)):
                job[key] = raw[key]
    return job


def job_save(job):
    os.makedirs(STATE_DIR, mode=0o711, exist_ok=True)
    atomic_write(JOB_PATH, json.dumps(job, sort_keys=True), mode=0o600)


def _pid_is_job(pid):
    if not pid:
        return False
    try:
        with open("/proc/%d/cmdline" % pid, "rb") as fh:
            return b"--hotspot" in fh.read()
    except OSError:
        return False


def job_now():
    job = job_load()
    if job["running"] and not _pid_is_job(job["pid"]):
        if time.time() - job["started"] > 20 or job["pid"]:
            job["running"] = False
            job["ok"] = False
            job["message"] = "It stopped before it finished."
            for key, state in job["steps"].items():
                if state == "run":
                    job["steps"][key] = "stop"
    return job


def job_leftovers(job):
    if job["running"]:
        return False
    pieces = os.path.isdir(BUILD_DIR) or (bool(job["action"]) and not job["ok"])
    if hotspot_complete():
        return pieces
    return pieces or os.path.isdir(PROGRAM_DIR) or any(unit_owner(name) == "ours" for name in (HOST_UNIT, NET_UNIT))


def job_steps(job, radio, units):
    out = []
    for key, (name, note) in STEPS.items():
        state = job["steps"].get(key, "")
        if job["running"] and state == "run":
            pass
        elif key == "radio":
            state = "ok" if radio else "wait"
            note = radio["dev"] + ", USB ID 1FC9:0094" if radio else "Plug the DM-1701 in and switch it on"
        elif key in PROGRAMS:
            if os.path.isfile(program_path(key)) and state not in ("fail", "stop"):
                state = "ok"
            if state == "ok" and job["commits"].get(key):
                note = "%s, version %s" % (note, job["commits"][key][:7])
        elif key == "tools" and hotspot_complete() and state not in ("fail", "stop"):
            state = "ok"
        elif key == "boot":
            on = [units.get(name, {}).get("enabled") for name in (HOST_UNIT, NET_UNIT)]
            if hotspot_complete() and all(on):
                state = "ok"
            elif hotspot_complete() and state not in ("fail", "stop"):
                state = "wait"
                note = "Starts when your settings are saved"
        out.append({"key": key, "name": name, "note": note, "state": state})
    return out


def _job_log(path: str) -> str:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 65536))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def job_spawn(action):
    if not shutil.which("systemd-run"):
        return "This system has no systemd-run, so the job can't be started."
    _systemctl("reset-failed", JOB_UNIT + ".service")
    cmd = ["systemd-run", "--unit=" + JOB_UNIT, "--collect", "-p", "Nice=10", "-p", "IOSchedulingClass=idle",
           "-p", "OOMScoreAdjust=500", "-p", "KillMode=mixed", "/usr/bin/python3", os.path.realpath(__file__), "--hotspot", action]
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "The job could not be started: %s" % exc
    return "" if done.returncode == 0 else "The job could not be started: " + (done.stderr or done.stdout).strip()[-300:]


_JOB_START = threading.Lock()


def job_start(action):
    with _JOB_START:
        job = job_now()
        if job["running"]:
            return 409, "The install is running."
        if action == "reset":
            if not job_leftovers(job):
                return 409, "There is nothing to reset. A working install is never touched."
        else:
            why = other_hotspot()
            if why:
                return 409, why
            if action == "install" and hotspot_complete():
                return 409, "The hotspot programs are already installed."
        new = dict(_job_blank(), action=action, running=True, started=time.time(),
                   commits=job["commits"], versions=job["versions"])
        job_save(new)
        bad = job_spawn(action)
        if bad:
            job_save(dict(new, running=False, message=bad))
            return 500, bad
    log_event("Hotspot programs: %s started" % action)
    return 200, "Resetting." if action == "reset" else "Started. This takes a while on a Pi Zero 2 W. You can close this page."


def stop_text(action):
    if action == "rebuild":
        return "Stopped. The installed programs were left alone. Reset clears what the build left."
    return "Stopped. Install carries on from the last finished step. Reset clears it."


def job_stop():
    job = job_now()
    if not job["running"]:
        return 409, "Nothing is running."
    done = _systemctl("stop", JOB_UNIT + ".service", timeout=60)
    if done.returncode != 0:
        return 500, "It could not be stopped: " + (done.stderr or done.stdout).strip()[-300:]
    log_event("Hotspot programs: stopped from the page")
    return 200, stop_text(job["action"])


class JobError(Exception):
    pass


class JobStopped(JobError):
    pass


class Job:
    def __init__(self, action):
        old = job_load()
        self.state = dict(_job_blank(), action=action, running=True, pid=os.getpid(), started=old["started"] or time.time(),
                          commits=old["commits"], versions=old["versions"])
        os.makedirs(STATE_DIR, mode=0o711, exist_ok=True)
        os.chmod(STATE_DIR, 0o711)
        self.child = None
        self.log = open(JOB_LOG, "w", encoding="utf-8")
        os.chmod(JOB_LOG, 0o600)
        self.save()

    def save(self):
        job_save(self.state)

    def say(self, text):
        self.log.write("== %s  %s\n" % (time.strftime("%H:%M:%S"), text))
        self.log.flush()

    def mark(self, step, state):
        self.state["steps"][step] = state
        self.save()

    def run(self, cmd, cwd=None, builder=False, timeout=3600, quiet=False):
        self.log.write("$ %s\n" % " ".join(cmd))
        self.log.flush()
        env = dict(os.environ, DEBIAN_FRONTEND="noninteractive", GIT_TERMINAL_PROMPT="0", LC_ALL="C.UTF-8")
        extra = {}
        if builder:
            env["HOME"] = BUILD_DIR
            if os.geteuid() == 0:
                who = pwd.getpwnam("nobody")
                extra = {"user": who.pw_uid, "group": who.pw_gid, "extra_groups": []}
        out = subprocess.PIPE if quiet else self.log
        self.child = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                      stderr=self.log if quiet else subprocess.STDOUT, text=True, start_new_session=True, **extra)
        try:
            said, _ = self.child.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.kill()
            raise JobError("%s took too long and was stopped." % os.path.basename(cmd[0]))
        code = self.child.returncode
        self.child = None
        return code, said or ""

    def kill(self):
        child = self.child
        if child is None or child.poll() is not None:
            return
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(child.pid, sig)
            except OSError:
                return
            try:
                child.wait(5)
                return
            except subprocess.TimeoutExpired:
                continue

    def close(self):
        self.log.close()

    def finish(self, ok, message, left="fail"):
        for key, state in self.state["steps"].items():
            if state == "run":
                self.state["steps"][key] = "ok" if ok else left
        self.say(message)
        self.state.update(running=False, ok=ok, ended=time.time(), message=message, pid=0)
        self.save()


def _hc_meminfo() -> dict:
    out = {}
    try:
        for ln in Path("/proc/meminfo").read_text().splitlines():
            k, _, v = ln.partition(":")
            parts = v.split()
            if parts and parts[0].isdigit():
                out[k.strip()] = int(parts[0]) // 1024
    except OSError:
        pass
    return out


def build_jobs():
    total = _hc_meminfo().get("MemTotal", 0)
    return max(1, min(4, os.cpu_count() or 1, total // 900))


def packages_missing(job):
    code, out = job.run(["dpkg-query", "-W", "-f=${Package} ${db:Status-Abbrev}\n", *PACKAGES], quiet=True)
    have = {line.split()[0].split(":")[0] for line in out.splitlines() if line.endswith(" ii ") or line.rstrip().endswith(" ii")}
    return [name for name in PACKAGES if name not in have]


def packages_mend(job):
    if not shutil.which("dpkg"):
        return
    if job.run(["dpkg", "--audit"], quiet=True)[1].strip():
        job.say("An earlier package install was cut off. Finishing it.")
        job.run(["dpkg", "--force-confdef", "--force-confold", "--configure", "-a"], timeout=1800)


def step_tools(job):
    packages_mend(job)
    missing = packages_missing(job)
    if not missing:
        job.say("Every package is already here.")
        return
    lock = ["-o", "DPkg::Lock::Timeout=300"]
    code, _ = job.run(["apt-get", *lock, "update"], timeout=1200)
    if code != 0:
        job.say("The package list could not be refreshed. Trying with the one that is here.")
    code, _ = job.run(["apt-get", *lock, "install", "-y", "--no-install-recommends", *missing], timeout=3600)
    if code != 0:
        raise JobError("The packages could not be installed. The output says why.")


def step_build(job, key):
    prog = PROGRAMS[key]
    if job.state["action"] != "rebuild" and os.path.isfile(program_path(key)) and job.state["commits"].get(key):
        job.say("%s is already built." % prog["name"])
        return
    os.makedirs(BUILD_DIR, mode=0o700, exist_ok=True)
    free = os.statvfs(BUILD_DIR)
    if free.f_bavail * free.f_frsize < BUILD_FREE_MB * 1048576:
        raise JobError("Building needs %d MB free on the SD card." % BUILD_FREE_MB)
    src = os.path.join(BUILD_DIR, prog["name"])
    shutil.rmtree(src, ignore_errors=True)
    os.mkdir(src, 0o700)
    if os.geteuid() == 0:
        who = pwd.getpwnam("nobody")
        for path in (BUILD_DIR, src):
            os.chown(path, who.pw_uid, who.pw_gid)
    for cmd in (["git", "init", "-q", "."], ["git", "remote", "add", "origin", prog["url"]]):
        if job.run(cmd, cwd=src, builder=True)[0] != 0:
            raise JobError("git could not make the build folder.")
    for tries in range(3):
        code, _ = job.run(["git", "-c", "http.lowSpeedLimit=500", "-c", "http.lowSpeedTime=90", "fetch", "-q", "--depth", "1",
                           "origin", prog["commit"] or "HEAD"], cwd=src, builder=True, timeout=1800)
        if code == 0:
            break
        time.sleep(RETRY_SEC * tries)
    else:
        raise JobError("%s could not be downloaded from GitHub. Check the internet connection." % prog["name"])
    job.run(["git", "checkout", "-q", "FETCH_HEAD"], cwd=src, builder=True)
    commit = job.run(["git", "rev-parse", "HEAD"], cwd=src, builder=True, quiet=True)[1].strip()
    if not re.match(r"^[0-9a-f]{40}$", commit) or (prog["commit"] and commit != prog["commit"]):
        raise JobError("The download of %s is not the version that was asked for." % prog["name"])
    jobs = build_jobs()
    job.say("Building %s %s, %d at a time." % (prog["name"], commit[:7], jobs))
    code, _ = job.run(["make", "-j%d" % jobs, *prog["make"]], cwd=src, builder=True, timeout=4 * 3600)
    if code != 0:
        job.log.flush()
        if re.search(r"\bKilled\b|out of memory|virtual memory exhausted", _job_log(JOB_LOG)[-6000:]):
            raise JobError("The Pi ran out of memory while building %s. Stop other programs, then try again." % prog["name"])
        raise JobError("%s did not build. The output says why." % prog["name"])
    made = os.path.join(src, prog["name"])
    if os.path.islink(made) or not os.path.isfile(made):
        raise JobError("The build of %s made no program." % prog["name"])
    code, said = job.run([made, "-v"], cwd=src, builder=True, timeout=30, quiet=True)
    if code < 0 or code in (126, 127):
        raise JobError("%s was built but does not run on this Pi." % prog["name"])
    folder = os.path.dirname(program_path(key))
    os.makedirs(folder, mode=0o755, exist_ok=True)
    os.chmod(PROGRAM_DIR, 0o755)
    os.chmod(folder, 0o755)
    tmp = program_path(key) + ".new"
    shutil.copyfile(made, tmp)
    os.chmod(tmp, 0o755)
    os.replace(tmp, program_path(key))
    job.state["commits"][key] = commit
    job.state["versions"][key] = " ".join(said.split())[:120] if code == 0 else ""
    shutil.rmtree(src, ignore_errors=True)


def step_boot(job):
    why = other_hotspot()
    if why:
        raise JobError(why)
    for name, text in hotspot_units().items():
        atomic_write(os.path.join(UNIT_DIR, name), text, mode=0o644)
        job.say("Wrote %s" % os.path.join(UNIT_DIR, name))
    done = _systemctl("daemon-reload")
    if done.returncode != 0:
        raise JobError("systemd could not read the new services: " + (done.stderr or done.stdout).strip()[-200:])
    settings = load_settings()
    if settings_missing(settings):
        job.mark("boot", "wait")
        return
    bad = hotspot_start(settings)
    if bad:
        raise JobError("The hotspot could not be started: " + bad)


def hotspot_job(action):
    if os.geteuid() != 0 and UNIT_DIR == _SYSTEMD_UNIT_DIR:
        print("Error: this needs root. Run with sudo.")
        return 1
    job = Job(action)

    def _on_stop(signum, frame):
        raise JobStopped(stop_text(action))

    signal.signal(signal.SIGTERM, _on_stop)
    signal.signal(signal.SIGINT, _on_stop)
    try:
        if action == "reset":
            return hotspot_reset(job)
        radio = find_radio()
        job.mark("radio", "ok" if radio else "wait")
        job.say("Radio: %s" % (radio["port"] if radio else "not found. It can be plugged in later."))
        for key, step in (("tools", step_tools), ("host", lambda j: step_build(j, "host")),
                          ("net", lambda j: step_build(j, "net")), ("boot", step_boot)):
            job.mark(key, "run")
            job.say(STEPS[key][0])
            step(job)
            if job.state["steps"][key] == "run":
                job.mark(key, "ok")
        shutil.rmtree(BUILD_DIR, ignore_errors=True)
        job.finish(True, "Finished. The hotspot programs are installed.")
        return 0
    except JobError as exc:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        job.kill()
        job.finish(False, str(exc), "stop" if isinstance(exc, JobStopped) else "fail")
        return 1
    except Exception as exc:
        job.kill()
        job.finish(False, "It failed: %s: %s" % (type(exc).__name__, exc))
        return 1
    finally:
        job.close()


def remove_hotspot(say):
    ours = [name for name in (HOST_UNIT, NET_UNIT) if unit_owner(name) == "ours"]
    if ours:
        _systemctl("disable", "--now", *ours)
        for name in ours:
            os.remove(os.path.join(UNIT_DIR, name))
            say("Removed %s" % os.path.join(UNIT_DIR, name))
        _systemctl("daemon-reload")
    for path in (PROGRAM_DIR, BUILD_DIR):
        if os.path.isdir(path):
            shutil.rmtree(path)
            say("Removed %s" % path)
    for path in drop_hotspot_files():
        say("Removed %s" % path)


def hotspot_reset(job):
    if hotspot_complete():
        if os.path.isdir(BUILD_DIR):
            shutil.rmtree(BUILD_DIR)
            job.say("Removed %s" % BUILD_DIR)
        job.say("The installed programs were left alone.")
    else:
        remove_hotspot(job.say)
        job.state["commits"] = {}
        job.state["versions"] = {}
    packages_mend(job)
    commits, versions = job.state["commits"], job.state["versions"]
    said = "Reset done. Your settings are kept, and so are the Debian packages."
    job.finish(True, said)
    job_save(dict(_job_blank(), ok=True, message=said, commits=commits, versions=versions))
    return 0


def _run(cmd, timeout=10):
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace",
                              env=dict(os.environ, LC_ALL="C.UTF-8", SYSTEMD_COLORS="0"))
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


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


SVC_TONES = {"on": "ok", "warn": "warn", "fail": "bad", "off": "off"}


def units_state():
    out = {}
    info = svc_unit_info(UNITS, lambda args: _run(["systemctl", *args]))
    now = time.clock_gettime(time.CLOCK_MONOTONIC)
    for name in UNITS:
        kv = info.get(name, {})
        if kv.get("ActiveState") == "failed" and name in (HOST_UNIT, NET_UNIT):
            kv = dict(kv, ActiveState="inactive")
        state, text, found = svc_classify(kv, now)
        active = kv.get("ActiveState", "")
        out[name] = {"found": found, "active": active, "text": text, "tone": "off" if active == "inactive" else SVC_TONES[state],
                     "enabled": os.path.islink(os.path.join(UNIT_DIR, "multi-user.target.wants", name))}
    return out


STAMP_RE = re.compile(r"^([DMIWEF]): \d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3} ")
CALL_START_RE = re.compile(r"DMR Slot \d, received (RF|network) (?:voice header|late entry) from (\S+) to (TG )?(\w+)")
CALL_END_RE = re.compile(r"DMR Slot \d, (?:received )?(RF|network) (?:end of voice transmission|voice transmission lost|"
                         r"watchdog has expired)(.*)")
SECONDS_RE = re.compile(r"([\d.]+) seconds")
BER_RE = re.compile(r"BER: ([\d.]+)%")
LOSS_RE = re.compile(r"([\d.]+)% packet loss")
FIRMWARE_RE = re.compile(r"protocol version: *\d+, description: *(.+)")
NET_SAYS = (
    ("Logged into the master successfully", "ok", "Signed in"),
    ("Login to the master has failed", "bad", "The sign-in was refused. Check the hotspot password and your DMR ID."),
    ("Could not lookup the address of the master", "bad", "The server's name was not found. Check the internet connection and the server name."),
    ("Connection to the master has timed out", "bad", "The server does not answer. Trying again."),
    ("Master is closing down", "bad", "The server closed the connection. Trying again."),
    ("Socket has failed", "bad", "The connection broke. Trying again."),
)
HOST_SAYS = (
    ("Unable to read the firmware version", "The radio does not answer. On the radio, turn on Settings > Connections > Hotspot allowed."),
    ("No reply from the modem", "The radio stopped answering. Trying again."),
    ("Cannot open device", "The radio's USB port could not be opened."),
    ("Received a NAK to the SET_FREQ command", "The radio refused the frequency."),
    ("Received a NAK to the SET_CONFIG command", "The radio refused the hotspot settings."),
)


def _day(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


class Watch:
    def __init__(self):
        self.lock = threading.Lock()
        self.cursor = ""
        self.polled = 0.0
        self.firmware = ""
        self.ready = True
        self.now = None
        self.last = None
        self.error = None
        self.net = {"state": "", "text": "", "since": 0}
        self.day = ""
        self.today = self._blank()

    @staticmethod
    def _blank():
        return {"calls": 0, "sent": 0.0, "longest": 0.0, "ber": None}

    def roll(self, ts):
        day = _day(ts)
        if day > self.day:
            self.day = day
            self.today = self._blank()

    def feed(self, unit, ts, text):
        self.roll(ts)
        found = STAMP_RE.match(text)
        level = found.group(1) if found else ""
        said = text[found.end():] if found else text
        if unit == NET_UNIT:
            self.feed_net(ts, said)
        elif unit == HOST_UNIT:
            self.feed_host(ts, level, said)

    def feed_net(self, ts, said):
        if said.startswith("DMRGateway-") and said.endswith("is starting"):
            self.net = {"state": "wait", "text": "Signing in", "since": ts}
            return
        name, _, rest = said.partition(", ")
        if name != NET_NAME:
            return
        for words, state, shown in NET_SAYS:
            if rest.startswith(words):
                if state != self.net["state"] or shown != self.net["text"]:
                    self.net = {"state": state, "text": shown, "since": ts}
                return

    def feed_host(self, ts, level, said):
        if level in ("E", "F"):
            self.error = {"text": next((text for words, text in HOST_SAYS if said.startswith(words)), said[:300]), "at": ts}
        if said.startswith("No reply from the modem") or (said.startswith("MMDVM-Host-") and said.endswith("is starting")):
            self.ready = False
            self.now = None
            return
        found = FIRMWARE_RE.search(said)
        if found:
            self.firmware = found.group(1).strip()[:80]
            self.ready = True
            self.error = None
            self.now = None
            return
        found = CALL_START_RE.search(said)
        if found:
            self.now = {"way": "in" if found.group(1) == "RF" else "out", "from": found.group(2)[:20],
                        "to": ("TG " if found.group(3) else "") + found.group(4), "at": ts}
            return
        found = CALL_END_RE.search(said)
        if not found:
            return
        way = "in" if found.group(1) == "RF" else "out"
        rest = found.group(2)
        number = SECONDS_RE.search(rest)
        secs = float(number.group(1)) if number else 0.0
        if _day(ts) == self.day:
            self.today["calls"] += 1
            if way == "out":
                self.today["sent"] += secs
                self.today["longest"] = max(self.today["longest"], secs)
            elif BER_RE.search(rest):
                self.today["ber"] = float(BER_RE.search(rest).group(1))
        was = self.now if self.now and self.now["way"] == way else None
        loss = LOSS_RE.search(rest)
        self.last = {"way": way, "from": was["from"] if was else "", "to": was["to"] if was else "", "secs": secs, "at": ts,
                     "loss": float(loss.group(1)) if loss else None}
        if self.now and self.now["way"] == way:
            self.now = None

    def read(self, args):
        text = _run(["journalctl", "-q", "-u", HOST_UNIT, "-u", NET_UNIT, "-o", "json",
                     "--output-fields=MESSAGE,_SYSTEMD_UNIT", *args], timeout=20)
        for line in (text or "").splitlines():
            try:
                row = json.loads(line)
                ts = int(row["__REALTIME_TIMESTAMP"]) / 1e6
            except (ValueError, KeyError, TypeError):
                continue
            self.cursor = row.get("__CURSOR") or self.cursor
            said = row.get("MESSAGE")
            if isinstance(said, list):
                said = bytes(n for n in said if isinstance(n, int) and 0 <= n < 256).decode("utf-8", "replace")
            if isinstance(said, str):
                self.feed(row.get("_SYSTEMD_UNIT"), ts, said)

    def refresh(self, limit):
        with self.lock:
            now = time.time()
            if now - self.polled >= 2:
                self.polled = now
                if self.cursor:
                    self.read(["--after-cursor=" + self.cursor])
                else:
                    for words in ("protocol version:", "Logged into the master"):
                        self.read(["-b", "-n", "1", "-g", words])
                    self.cursor = ""
                    self.read(["-n", "4000"])
            self.roll(now)
            if self.now and now - self.now["at"] > limit + 15:
                self.now = None
            return {"firmware": self.firmware, "ready": self.ready, "now": dict(self.now) if self.now else None,
                    "last": dict(self.last) if self.last else None, "error": dict(self.error) if self.error else None,
                    "net": dict(self.net), "today": dict(self.today)}


WATCH = Watch()


def _spell(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def next_step(settings, job, complete, radio, units, blocked):
    if blocked and not complete:
        return blocked
    if job["running"]:
        return "The install is running. You can close this page." if job["action"] != "reset" else "Resetting."
    if not complete:
        return "Press Install to build the two hotspot programs."
    missing = settings_missing(settings)
    if missing:
        return "Add %s to go on the air." % _spell(missing)
    if not radio:
        return "Plug the DM-1701 into the Pi with its USB cable and switch it on."
    if units.get(HOST_UNIT, {}).get("active") == "inactive":
        return "The hotspot is stopped. Start it on the System tab."
    return ""


def host_state(complete, radio, units, seen):
    unit = units.get(HOST_UNIT, {})
    note = (seen["error"] or {}).get("text", "")
    if not complete:
        return {"tone": "off", "text": "Not installed"}
    if unit.get("active") == "active" and radio:
        if seen["ready"]:
            return {"tone": "ok", "text": "Hotspot running"}
        return {"tone": "warn", "text": "Waiting for the radio", "note": note}
    if unit.get("active") in ("inactive", "", None):
        return {"tone": "off", "text": "Stopped"}
    if not radio:
        return {"tone": "bad", "text": "Radio not found"}
    return {"tone": "bad", "text": "Not running, trying again", "note": note}


def status_view():
    settings = settings_now()
    units = units_state()
    radio = find_radio()
    job = job_now()
    complete = hotspot_complete()
    seen = WATCH.refresh(settings["radio"]["limit"])
    for call in (seen["now"], seen["last"]):
        if call and settings["radio"]["call"] and call["from"] == settings["radio"]["id"]:
            call["from"] = settings["radio"]["call"]
    net = seen["net"]
    active = units.get(NET_UNIT, {}).get("active")
    if active in (None, "", "inactive") or (active != "active" and net["state"] != "bad"):
        net = {"state": "off", "text": "Off", "since": 0}
    elif not net["state"]:
        net = {"state": "wait", "text": "Signing in", "since": 0}
    host = host_state(complete, radio, units, seen)
    running = units.get(HOST_UNIT, {}).get("active") == "active"
    return {
        "ok": True, "version": VERSION, "time": time.time(), "up": int(_bt_uptime()),
        "call": settings["radio"]["call"], "id": hotspot_id(settings),
        "next": next_step(settings, job, complete, radio, units, other_hotspot()),
        "radio": radio, "host": host, "net": net, "firmware": seen["firmware"] if running else "",
        "now": seen["now"] if running else None, "last": seen["last"], "today": seen["today"],
        "power": POWERS[settings["radio"]["power"]],
        "install": {"running": job["running"], "action": job["action"], "ok": job["ok"], "message": job["message"],
                    "started": job["started"], "ended": job["ended"], "complete": complete, "reset": job_leftovers(job),
                    "steps": job_steps(job, radio, units)},
    }


def settings_view():
    settings = settings_now()
    return {"ok": True, "radio": dict(settings["radio"]),
            "bm": {"server": settings["bm"]["server"], "has_password": bool(settings["bm"]["password"])},
            "powers": list(POWERS), "cwid": list(CW_MINUTES), "limits": list(LIMITS), "servers": list(BM_SERVERS),
            "installed": hotspot_complete()}


def save_settings(body):
    with SETTINGS_LOCK:
        cur = settings_now()
        new = json.loads(json.dumps(cur))
        radio, bm = body.get("radio"), body.get("bm")
        if not isinstance(radio, dict) and not isinstance(bm, dict):
            raise SettingsError("Nothing to save.")
        if isinstance(radio, dict):
            new["radio"] = check_radio(radio, new["radio"])
        if isinstance(bm, dict):
            new["bm"] = check_bm(bm, new["bm"])
        make_config_dir()
        write_settings(new)
        _SETTINGS["now"] = new
    log_event("Settings saved")
    if not hotspot_complete():
        return 200, "Saved."
    if job_now()["running"]:
        return 200, "Saved. The running install uses the new settings."
    missing = settings_missing(new)
    if missing:
        done = _systemctl("disable", "--now", HOST_UNIT, NET_UNIT)
        drop_hotspot_files()
        if done.returncode != 0:
            return 500, "Saved, but the hotspot could not be stopped: " + (done.stderr or done.stdout).strip()[-200:]
        return 200, "Saved. The hotspot is off until you add %s." % _spell(missing)
    bad = hotspot_start(new)
    if bad:
        log_event("The hotspot could not be restarted: %s" % bad, "err")
        return 500, "Saved, but the hotspot could not be restarted: %s" % bad
    return 200, "Saved. The hotspot is restarting."


def keep_port():
    settings = settings_now()
    if not hotspot_complete() or settings_missing(settings) or job_now()["running"]:
        return False
    radio = find_radio()
    if not radio or os.path.realpath(radio["port"]) == os.path.realpath(_last_port()):
        return False
    log_event("The radio is on another port now: %s" % radio["port"])
    with SETTINGS_LOCK:
        write_hotspot_files(settings, radio["port"])
    _systemctl("try-restart", HOST_UNIT)
    return True


def keeper_loop():
    while True:
        time.sleep(30)
        try:
            keep_port()
        except Exception as exc:
            log_event("Port check: %s" % exc, "warn")


SERVICE_ACTIONS = {HOST_UNIT: ("start", "restart", "stop"), NET_UNIT: ("start", "restart", "stop"), SERVICE_NAME: ("restart",)}


def service_action(unit, action):
    if action not in SERVICE_ACTIONS.get(unit, ()):
        return 400, "That service can't do that."
    if unit == SERVICE_NAME:
        log_event("Restart of this page asked for")
        threading.Timer(0.5, _systemctl, ("--no-block", "restart", unit)).start()
        return 200, "This page is restarting."
    if unit_owner(unit) != "ours":
        return 409, "That service is not installed yet."
    if action != "stop":
        missing = settings_missing(settings_now())
        if missing:
            return 409, "Add %s first." % _spell(missing)
        write_hotspot_files(settings_now())
    done = _systemctl(action, unit)
    log_event("%s: %s" % (unit, action))
    if done.returncode != 0:
        return 500, "systemctl %s failed: %s" % (action, (done.stderr or done.stdout).strip()[-200:])
    return 200, {"start": "Started.", "restart": "Restarting.", "stop": "Stopped."}[action]


POWER_CMDS = {"reboot": (["reboot"], "Rebooting..."), "shutdown": (["shutdown", "-h", "now"], "Shutting down...")}


def system_power(what, who="?"):
    if what not in POWER_CMDS:
        return {"ok": False, "error": "Unknown action."}
    cmd, message = POWER_CMDS[what]
    if os.geteuid() != 0:
        return {"ok": False, "error": f"root required for {what}"}
    log_event(f"System {what} requested from {who}", "warn")

    def go():
        time.sleep(1)
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            log_event(f"System {what} failed: {exc}", "err")

    threading.Thread(target=go, daemon=True).start()
    return {"ok": True, "message": message}


def _bt_uptime() -> float:
    try:
        with open("/proc/uptime", "r") as f:
            return float(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        return 0.0


_cpu_last = [0.0, 0, 0, None]
_cpu_lock = threading.Lock()


def _read_cpu_times():
    try:
        with open("/proc/stat", encoding="ascii") as fh:
            vals = [int(x) for x in fh.readline().split()[1:9]]
    except (OSError, ValueError):
        return None
    if len(vals) < 5:
        return None
    return sum(vals), vals[3] + vals[4]


def cpu_percent():
    with _cpu_lock:
        now = time.monotonic()
        if now - _cpu_last[0] > 30:
            _cpu_last[1], _cpu_last[2] = _read_cpu_times() or (0, 0)
            time.sleep(0.25)
        elif now - _cpu_last[0] < 1:
            return _cpu_last[3]
        total, idle = _read_cpu_times() or (0, 0)
        spent = total - _cpu_last[1]
        busy = round(100 * (1 - (idle - _cpu_last[2]) / spent)) if spent > 0 else _cpu_last[3]
        _cpu_last[:] = [time.monotonic(), total, idle, busy]
        return busy


PI_THROTTLE_NOW = {0: "under-voltage", 1: "frequency capped", 2: "throttled", 3: "soft temperature limit"}
PI_THROTTLE_SINCE = {16: "under-voltage", 17: "frequency capped", 18: "throttled", 19: "soft temperature limit"}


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


def supply_note():
    now, since = pi_flags(pi_read_throttled())
    if "under-voltage" in now:
        return "The supply voltage is low now. Use a better power supply."
    if "under-voltage" in since:
        return "The supply voltage has been low since the last start."
    if "throttled" in now:
        return "The Pi has slowed down because it is hot."
    return ""


def wifi_state():
    iface = ""
    for line in read_sys("/proc/net/route").splitlines()[1:]:
        part = line.split()
        if len(part) > 3 and part[1] == "00000000":
            iface = part[0]
            break
    for line in read_sys("/proc/net/wireless").splitlines()[2:]:
        name, _, rest = line.partition(":")
        name = name.strip()
        if iface and name != iface:
            continue
        try:
            strength = max(0, min(100, round(float(rest.split()[1].rstrip(".")) / 70 * 100)))
        except (IndexError, ValueError):
            strength = None
        ssid = (_run(["iwgetid", "-r", name], 5) or "").strip()
        if not ssid:
            found = re.search(r"^\s*SSID: (.+)$", _run(["iw", "dev", name, "link"], 5) or "", re.M)
            ssid = found.group(1).strip() if found else "connected"
        return {"label": "Wi-Fi", "text": "%s, %d%%" % (ssid[:40], strength) if strength is not None else ssid[:40],
                "tone": "ok" if strength is None or strength >= 40 else "warn"}
    if iface:
        return {"label": "Network", "text": "Wired, " + iface, "tone": "ok"}
    return {"label": "Network", "text": "Not connected", "tone": "bad"}


_REACH = {"at": 0.0, "busy": False, "text": "Checking", "tone": "", "host": ""}
_reach_lock = threading.Lock()


def _reach_run(host):
    text, tone = "The server's name was not found", "bad"
    try:
        socket.getaddrinfo(host, NET_PORT, type=socket.SOCK_DGRAM)
        out = _run(["ping", "-n", "-q", "-c", "1", "-W", "3", host], 8) or ""
        found = re.search(r"= [\d.]+/([\d.]+)/", out)
        text, tone = ("Reachable, %d ms" % round(float(found.group(1))), "ok") if found else ("Reachable, no ping answer", "ok")
    except OSError:
        pass
    with _reach_lock:
        _REACH.update(at=time.monotonic(), busy=False, text=text, tone=tone, host=host)


def reach_state(host):
    with _reach_lock:
        if not _REACH["busy"] and (host != _REACH["host"] or time.monotonic() - _REACH["at"] > 60):
            _REACH["busy"] = True
            threading.Thread(target=_reach_run, args=(host,), daemon=True, name="reach").start()
        return {"text": _REACH["text"], "tone": _REACH["tone"]}


SD_BAD_RE = re.compile(r"(mmcblk|mmc\d|EXT4-fs).*(error|timeout|timed out|failed|remount)|I/O error", re.I)
_SD = {"at": 0.0, "health": None, "disk": ""}
_SD_TEST = {"running": False, "text": "", "tone": "", "at": 0}
_sd_lock = threading.Lock()


def _get_boot_disk():
    try:
        result = subprocess.run(
            ["findmnt", "-no", "SOURCE", "/"],
            capture_output=True, text=True, timeout=5,
        )
        root_src = result.stdout.strip() if result.returncode == 0 else ""
        if not root_src:
            return None
        result2 = subprocess.run(
            ["lsblk", "-no", "PKNAME", root_src],
            capture_output=True, text=True, timeout=5,
        )
        pkname = result2.stdout.strip() if result2.returncode == 0 else ""
        return pkname or None
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        log_event(f"_get_boot_disk: could not resolve boot disk: {exc}", "warn")
        return None


def sd_state():
    with _sd_lock:
        if _SD["health"] is None or time.monotonic() - _SD["at"] > 600:
            text = _run(["journalctl", "-q", "-k", "-b", "-p", "4", "-o", "cat", "-n", "3000"], 20)
            bad = [line for line in (text or "").splitlines() if SD_BAD_RE.search(line)]
            _SD.update(at=time.monotonic(), disk=_get_boot_disk() or "", health={"text": "Not known" if text is None else "No errors since the start" if not bad else
                                                    "%d error lines since the start" % len(bad),
                                                    "tone": "" if text is None else "bad" if bad else "ok"})
        health = dict(_SD["health"])
        test = dict(_SD_TEST)
        disk = _SD["disk"]
    for line in read_sys("/proc/mounts").splitlines():
        part = line.split()
        if len(part) > 3 and part[1] == "/" and "ro" in part[3].split(","):
            health = {"text": "Read-only: the Pi can't save anything", "tone": "bad"}
    stat = read_sys(os.path.join(SYS_DIR, "block", disk, "stat")).split() if disk else []
    kept = os.path.isdir("/var/log/journal")
    return {"health": health, "written": int(stat[6]) * 512 if len(stat) > 6 and stat[6].isdigit() else None,
            "logs": "No, on the card" if kept else "Yes", "test": test, "can_test": bool(disk)}


def _sd_test_run(disk):
    tone, text = "bad", ""
    try:
        size = int(read_sys(os.path.join(SYS_DIR, "block", disk, "size"))) * 512
        fd = os.open(os.path.join(DEV_DIR, disk), os.O_RDONLY)
        try:
            piece, count, got = 4 * 1048576, 64, 0
            began = time.monotonic()
            for i in range(count):
                at = (size - piece) * i // max(1, count - 1) // 4096 * 4096
                os.posix_fadvise(fd, at, piece, os.POSIX_FADV_DONTNEED)
                got += len(os.pread(fd, piece, max(0, at)))
            secs = max(0.01, time.monotonic() - began)
        finally:
            os.close(fd)
        text = "Read %d MB across the card with no errors, %.0f MB/s" % (got // 1048576, got / 1048576 / secs)
        tone = "ok"
    except (OSError, ValueError) as exc:
        text = "Reading the card failed: %s" % exc
    log_event("SD card test: %s" % text, "ok" if tone == "ok" else "err")
    with _sd_lock:
        _SD_TEST.update(running=False, text=text, tone=tone, at=time.time())


def sd_test_start():
    disk = _get_boot_disk()
    if not disk:
        return 409, "The card could not be found."
    with _sd_lock:
        if _SD_TEST["running"]:
            return 409, "The test is running."
        _SD_TEST.update(running=True, text="Reading", tone="")
    threading.Thread(target=_sd_test_run, args=(disk,), daemon=True, name="sdtest").start()
    return 200, "Reading parts of the whole card. Nothing is written."


def system_view():
    settings = settings_now()
    mem = _hc_meminfo()
    disk = shutil.disk_usage("/")
    units = units_state()
    about = {HOST_UNIT: "Runs the radio", NET_UNIT: "Joins the DMR networks", SERVICE_NAME: "This page"}
    rows = []
    for name in UNITS:
        rows.append(dict(units[name], unit=name, name=name.split(".")[0], about=about[name], actions=list(SERVICE_ACTIONS[name])))
    load = read_sys("/proc/loadavg").split()
    return {"ok": True, "cpu": cpu_percent(), "load": load[0] if load else "", "temp": pi_read_temp(), "supply": supply_note(),
            "mem": {"total": mem.get("MemTotal", 0), "used": max(0, mem.get("MemTotal", 0) - mem.get("MemAvailable", 0)),
                    "swap": max(0, mem.get("SwapTotal", 0) - mem.get("SwapFree", 0))},
            "disk": {"total": disk.total, "used": disk.used},
            "services": rows, "net": {"link": wifi_state(), "ips": [str(ip) for ip in tls_lan_ips() if not ipaddress.ip_address(str(ip)).is_loopback][:4],
                                      "reach": reach_state(settings["bm"]["server"])},
            "sd": sd_state()}


LOG_VIEWS = {"radio": HOST_UNIT, "networks": NET_UNIT}


def log_view(which):
    if which == "page":
        with _log_lock:
            rows = [(stamp[11:], text) for stamp, _level, text in list(_log)[-200:]]
        return "\n".join("%s  %s" % row for row in rows)
    unit = LOG_VIEWS.get(which)
    if unit is None:
        return None
    text = _run(["journalctl", "-q", "-u", unit, "-n", "200", "-o", "json", "--output-fields=MESSAGE"], 20)
    if text is None:
        return "The system log could not be read."
    out = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
            said, ts = row["MESSAGE"], int(row["__REALTIME_TIMESTAMP"]) / 1e6
        except (ValueError, KeyError, TypeError):
            continue
        if isinstance(said, str):
            out.append("%s  %s" % (time.strftime("%H:%M:%S", time.localtime(ts)), STAMP_RE.sub("", said)))
    word = settings_now()["bm"]["password"]
    text = "\n".join(out)
    return text.replace(word, "(hidden)") if word else text


_page_cache = {}
_TLS_NOTE = ""


def _csp(nonce):
    return ("default-src 'self'; script-src 'nonce-" + nonce + "'; style-src 'unsafe-inline'; "
            "img-src 'self' data:; font-src data:; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'none'; object-src 'none'; form-action 'self'")


def render_page(nonce):
    html = _page_cache.get("html")
    if html is None:
        html = PAGE.replace("__FONTS__", _FONTS).replace("__VERSION__", VERSION).replace("__TLS_NOTE__", _TLS_NOTE)
        html = login_ui_inject(html, "pw", "__NONCE__")
        html = login_focus_inject(html, "pw", "__NONCE__")
        _page_cache["html"] = html
    return html.replace("__NONCE__", nonce).encode("utf-8")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32
    ssl_ctx = None

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._lock = threading.Lock()
        self._total = 0
        self._per_ip = {}

    def process_request(self, request, client_address):
        ip = client_address[0]
        with self._lock:
            if self._total >= MAX_CONN_GLOBAL or self._per_ip.get(ip, 0) >= MAX_CONN_PER_IP:
                self.shutdown_request(request)
                return
            self._total += 1
            self._per_ip[ip] = self._per_ip.get(ip, 0) + 1
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._release(ip)
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._release(client_address[0])

    def finish_request(self, request, client_address):
        tls_finish_request(self, request, client_address, self.server_address[1])

    def _release(self, ip):
        with self._lock:
            self._total = max(0, self._total - 1)
            n = self._per_ip.get(ip, 0) - 1
            if n > 0:
                self._per_ip[ip] = n
            else:
                self._per_ip.pop(ip, None)

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, socket.timeout, ssl.SSLError)):
            return
        log_event("Request error from %s: %s" % (client_address[0] if client_address else "?", exc), "warn")


GET_ROUTES = {"/": ("open", "get_page"), "/index.html": ("open", "get_page"),
              "/api/health": ("open", "get_health"), "/api/ping": ("open", "get_health"),
              "/api/whoami": ("open", "get_whoami"), "/api/status": ("auth", "get_status"),
              "/api/settings": ("auth", "get_settings"), "/api/system": ("auth", "get_system"),
              "/api/log": ("auth", "get_log"), "/api/install/log": ("auth", "get_install_log")}
POST_ROUTES = {"/api/login": ("open", "post_login"), "/api/logout": ("open", "post_logout"),
               "/api/settings": ("auth", "post_settings"), "/api/install": ("auth", "post_install"),
               "/api/service": ("auth", "post_service"), "/api/power": ("auth", "post_power"),
               "/api/sdtest": ("auth", "post_sdtest")}


class Handler(BaseHTTPRequestHandler):
    server_version = "dmrgate/" + VERSION
    sys_version = ""
    protocol_version = "HTTP/1.0"
    timeout = 60

    def log_message(self, fmt, *args):
        pass

    def _peer(self):
        return self.client_address[0] if self.client_address else "?"

    def _proxied(self):
        return bool(self.headers is not None and any(h in self.headers for h in _PROXY_HEADERS))

    def _wan(self):
        return self._proxied() or not _is_lan(self._peer())

    def _ip(self):
        ip = _parse_ip(self._peer())
        return str(ip) if ip is not None else self._peer()

    def _secure(self):
        return tls_secure(self.connection, self.headers, self._proxied())

    def _wan_refused(self):
        if settings_now()["server"]["allow_wan"] or not self._wan():
            return False
        self._json(403, {"ok": False, "message": "DMR_1701_Gateway is not open to the internet (allow_wan is off)."})
        return True

    def _tokens(self):
        return sess_tokens_from(self.headers.get("Cookie", ""), _SESSION_COOKIE_NAME)

    def _cookie(self, token, max_age, clear=False):
        secure = self._secure()
        return sess_cookies_set(_SESSION_COOKIE_NAME, token, max_age, secure,
                                clear or (secure and not self._wan()))

    def _authed(self, touch=True):
        tokens = self._tokens()
        for token in tokens or [""]:
            if _check_session(token, touch):
                renew = getattr(_sess_local, "renew", 0)
                if touch and not renew and len(tokens) > 1:
                    renew = _SESS_POLICY["idle"]
                if renew:
                    self._renew = self._cookie(token, renew)
                return True
        return False

    def _head(self, code, ctype, length=None, extra=None):
        self.send_response(code)
        extra = dict(extra or {})
        renew = self.__dict__.pop("_renew", None)
        if renew and "Set-Cookie" not in extra:
            extra["Set-Cookie"] = renew
        self.send_header("Content-Type", ctype)
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in extra.items():
            for item in (v if isinstance(v, list) else [v]):
                self.send_header(k, item)
        self.end_headers()

    def _zipped(self, body, extra):
        if len(body) < ZIP_MIN or "gzip" not in (self.headers.get("Accept-Encoding") or "").lower():
            return body, extra
        z = zlib.compressobj(6, zlib.DEFLATED, 16 + zlib.MAX_WBITS)
        return z.compress(body) + z.flush(), dict(extra or {}, **{"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})

    def _json(self, code, obj, extra=None):
        body, extra = self._zipped(json.dumps(obj, separators=(",", ":")).encode("utf-8"), extra)
        self._head(code, "application/json", len(body), extra)
        self.wfile.write(body)

    def _say(self, code, message):
        self._json(code, {"ok": code == 200, "message": message})

    def _read_json(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if n < 0 or n > MAX_JSON_BYTES:
            return None
        raw = self.rfile.read(n) if n else b""
        if not raw:
            return {}
        try:
            body = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        return body if isinstance(body, dict) else None

    def _fail(self, exc):
        log_event("Request %s %s failed: %s: %s" % (self.command, self.path, type(exc).__name__, exc), "err")
        try:
            self._say(500, "DMR_1701_Gateway hit an internal error. The log has details.")
        except OSError:
            pass

    def do_GET(self):
        try:
            self._do_get()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            self._fail(exc)

    def do_POST(self):
        try:
            self._do_post()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            self._fail(exc)

    def _guard(self, need):
        if need == "open" or self._authed():
            return True
        self._say(401, "Log in first.")
        return False

    def _do_get(self):
        if self._wan_refused():
            return
        path = urllib.parse.urlsplit(self.path).path
        need, name = GET_ROUTES.get(path, ("auth", ""))
        if self._guard(need):
            getattr(self, name)() if name else self._say(404, "Not found.")

    def _do_post(self):
        if self._wan_refused():
            return
        path = urllib.parse.urlsplit(self.path).path
        body = self._read_json()
        if self.headers.get("X-Requested-With") != "XMLHttpRequest":
            self._say(403, "Missing X-Requested-With header.")
            return
        if body is None:
            self._say(400, "Bad JSON body.")
            return
        need, name = POST_ROUTES.get(path, ("auth", ""))
        if self._guard(need):
            getattr(self, name)(body) if name else self._say(404, "Not found.")

    def get_page(self):
        nonce = secrets.token_urlsafe(18)
        body, extra = self._zipped(render_page(nonce), {"Content-Security-Policy": _csp(nonce)})
        self._head(200, "text/html; charset=utf-8", len(body), extra)
        self.wfile.write(body)

    def get_health(self):
        self._json(200, {"ok": True})

    def get_whoami(self):
        authed = self._authed(touch=False)
        self._json(200, {"ok": True, "auth": authed, "version": VERSION if authed else ""})

    def get_status(self):
        self._json(200, status_view())

    def get_settings(self):
        self._json(200, settings_view())

    def get_system(self):
        self._json(200, system_view())

    def get_log(self):
        which = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("which", [""])[0]
        text = log_view(which)
        if text is None:
            self._say(400, "Pick Radio, Networks or This page.")
        else:
            self._json(200, {"ok": True, "text": text})

    def get_install_log(self):
        self._json(200, {"ok": True, "text": _job_log(JOB_LOG)[-24000:]})

    def post_login(self, body):
        ip = self._ip()
        wan = self._wan()
        wait = _lockout_remaining(ip, wan)
        if wait > 0:
            self._say(429, "Too many attempts. Try again in %d s." % (int(wait) + 1))
            return
        pw = body.get("password", "")
        if not isinstance(pw, str) or not pw or len(pw) > 512:
            self._say(400, "Type the root password.")
            return
        if _verify_root_password(pw):
            _record_success(ip)
            token, age = _issue_session()
            log_event("Login from %s" % ip, "ok")
            self._json(200, {"ok": True}, {"Set-Cookie": self._cookie(token, age)})
        else:
            _record_failure(ip, wan)
            log_event("Failed login from %s" % ip, "warn")
            self._say(401, "Wrong password.")

    def post_logout(self, body):
        _revoke_all_sessions()
        self._json(200, {"ok": True}, {"Set-Cookie": self._cookie("", 0, True)})

    def post_settings(self, body):
        try:
            code, message = save_settings(body)
        except SettingsError as exc:
            code, message = 400, str(exc)
        except OSError as exc:
            log_event("Settings: write failed: %s" % exc, "err")
            code, message = 500, "The settings could not be written."
        self._say(code, message)

    def post_install(self, body):
        action = body.get("action")
        if action == "stop":
            self._say(*job_stop())
        elif action in ("install", "rebuild", "reset"):
            self._say(*job_start(action))
        else:
            self._say(400, "Pick Install, Stop or Reset.")

    def post_service(self, body):
        self._say(*service_action(str(body.get("unit", "")), str(body.get("action", ""))))

    def post_power(self, body):
        if body.get("confirm") is not True:
            self._say(400, "Confirm it first.")
            return
        done = system_power(str(body.get("action", "")), self._ip())
        self._say(200 if done["ok"] else 400, done.get("message") or done["error"])

    def post_sdtest(self, body):
        self._say(*sd_test_start())


_FONTS = r"""@font-face{font-family:"Readex Pro";font-style:normal;font-weight:400;font-display:swap;src:url(data:font/woff2;base64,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) format("woff2")}
@font-face{font-family:"Readex Pro";font-style:normal;font-weight:700;font-display:swap;src:url(data:font/woff2;base64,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) format("woff2")}"""


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>DMR_1701_Gateway</title>
<style nonce="__NONCE__">__FONTS__
:root{
  --bg:#0d1117;--surface:#161e2e;--surface2:#1e2a3f;
  --border:#2e4060;--border2:#3a5278;
  --amber:#ffd040;--amber-dim:#6b4800;
  --green:#00ffb0;--green-dim:#005538;
  --red:#ff5c74;--red-dim:#8a1a30;
  --blue:#22d4ff;--blue-dim:#0f5a86;
  --text:#ffffff;--soft:#a9bbd0;--head:#131c2d;
  --sans:"Readex Pro",Arial,Helvetica,sans-serif;
  --mono:ui-monospace,Menlo,Consolas,"DejaVu Sans Mono",monospace;
  --fs-xs:.66rem;--fs-sm:.72rem;--fs-base:.8rem;--fs-md:.9rem;--fs-lg:1rem;--fs-logo:1.21rem;
  color-scheme:dark;
}
button,input,select{font-family:var(--sans)}
textarea,pre,code{font-family:var(--mono)!important}
*{box-sizing:border-box;min-width:0}
[hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--text);font-family:var(--sans);font-size:15px;line-height:1.45;min-height:100vh}
::-webkit-scrollbar{width:8px;height:8px}
::-webkit-scrollbar-thumb{background:var(--border2);border-radius:2px}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
button:focus-visible,input:focus-visible,select:focus-visible,pre:focus-visible,summary:focus-visible{outline:2px solid var(--amber);outline-offset:2px}
header{display:flex;align-items:center;gap:12px;padding:10px max(16px,env(safe-area-inset-right)) 10px max(16px,env(safe-area-inset-left));background:linear-gradient(90deg,#0f1a2e,#161e2e 50%,#0f1a2e);border-bottom:2px solid var(--amber)}
header .id{flex:1 1 auto}
header h1{margin:0;font-size:var(--fs-logo);font-weight:400;letter-spacing:.06em;white-space:nowrap;color:var(--amber);text-shadow:0 0 10px rgba(255,208,64,.6)}
header .who{font-size:13px;color:var(--amber);white-space:nowrap;min-height:1.4em}
header .up{text-align:right;white-space:nowrap;font-size:13px;line-height:1.5}
header .up div:first-child{color:var(--amber)}
.btn{font-size:14px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:var(--text);background:transparent;border:1px solid var(--border2);border-radius:4px;padding:0 16px;min-height:44px;min-width:max-content;cursor:pointer;white-space:nowrap}
.btn:hover:not(:disabled){filter:brightness(1.35);background:rgba(255,255,255,.05)}
.btn:disabled{opacity:.45;cursor:default}
.btn.blue{color:var(--blue);border-color:var(--blue-dim)}
.btn.red{color:var(--red);border-color:var(--red-dim)}
.btn.amber{color:var(--amber);border-color:var(--amber-dim)}
.btn.green{color:var(--green);border-color:#00704a}
.btn.small{font-size:13px;padding:0 12px}
#logout{text-transform:none;letter-spacing:0;font-weight:400;padding:0 12px}
main{max-width:1180px;margin:0 auto;padding:14px 16px 72px}
nav{display:flex;gap:5px}
nav button{min-height:44px;padding:0 18px;font-size:15px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--text);background:var(--surface2);border:1px solid var(--border2);border-bottom:0;border-radius:5px 5px 0 0;cursor:pointer}
nav button[aria-selected=true]{color:var(--blue);border-color:var(--blue);background:rgba(34,212,255,.16)}
.panel{background:var(--surface);border:1px solid var(--border2);border-radius:0 5px 5px 5px;padding:16px;display:flex;flex-direction:column;gap:16px}
.cols{display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start}
.col{display:flex;flex-direction:column;gap:16px}
.col.wide{flex:3 1 460px}
.col.side{flex:2 1 340px}
.card{background:var(--bg);border:1px solid var(--border);border-radius:5px;overflow:hidden}
.card h2,.cardhead{margin:0;padding:12px 16px;font-size:15px;font-weight:700;color:var(--blue);border-bottom:1px solid var(--border);background:var(--head)}
.cardhead{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:8px 16px}
.cardhead h2{flex:1 1 90px;padding:0;border:0;background:none}
.body{padding:16px;display:flex;flex-direction:column;gap:14px}
.row{display:flex;flex-wrap:wrap;gap:14px}
.row>*{flex:1 1 190px}
.acts{display:flex;flex-wrap:wrap;gap:8px}
.acts .btn{flex:1 1 130px}
label,.lab{display:block;margin-bottom:4px;font-size:14px}
input,select{width:100%;font-size:16px;color:var(--text);background:var(--bg);border:1px solid var(--border2);border-radius:4px;min-height:44px;padding:0 12px}
.hint{margin:0;font-size:14px;color:var(--soft)}
.ok{color:var(--green)}.bad{color:var(--red)}.warn{color:var(--amber)}.off{color:var(--soft)}
.pick{display:flex;flex-wrap:wrap;gap:6px}
.pick button{flex:1 1 80px;font-size:15px;font-weight:700;min-height:44px;border-radius:4px;cursor:pointer;color:var(--text);background:var(--surface2);border:1px solid var(--border2)}
.pick button[aria-pressed=true]{color:#1b1300;background:var(--amber);border-color:var(--amber)}
.cardhead .pick button{flex:0 0 auto;font-size:13px;padding:0 12px}
dl{margin:0}
dl>div{display:flex;justify-content:space-between;gap:12px;padding:9px 16px;border-bottom:1px solid var(--border)}
dt{color:var(--soft);flex:none}
dd{margin:0;text-align:right;overflow-wrap:anywhere}
dl:last-child>div:last-child{border-bottom:0}
ol{margin:0;padding:0;list-style:none}
ol li{display:flex;align-items:center;gap:12px;padding:9px 16px;border-bottom:1px solid var(--border)}
ol .num{flex:none;width:24px;height:24px;border-radius:50%;display:grid;place-items:center;font-size:13px;background:var(--surface2);border:1px solid var(--border2)}
ol .what{flex:1 1 auto}
ol .what small{display:block;font-size:13px;color:var(--soft);overflow-wrap:anywhere}
ol .st{flex:none;font-size:14px;white-space:nowrap}
#next{border:1px solid var(--amber-dim);border-radius:5px;padding:11px 14px;color:var(--amber);background:rgba(255,208,64,.07)}
pre{margin:0;padding:14px 16px;overflow:auto;font-size:13px;line-height:1.6;color:#e8f0fa;white-space:pre-wrap;overflow-wrap:anywhere}
#logtext{min-height:176px;max-height:420px}
#injob{max-height:320px;border-top:1px solid var(--border)}
summary{cursor:pointer;padding:12px 16px;border-top:1px solid var(--border);font-size:14px;color:var(--soft)}
.meters{display:flex;flex-wrap:wrap;gap:12px}
.meter{flex:1 1 200px;background:var(--surface2);border:1px solid var(--border2);border-radius:5px;padding:12px 14px}
.meter b{display:block;font-size:28px;line-height:1.2}
.meter .bar{height:6px;margin:8px 0 6px;border-radius:3px;background:var(--bg);overflow:hidden}
.meter .bar i{display:block;height:6px;border-radius:3px;background:var(--green)}
.meter small{font-size:13px;color:var(--soft)}
.svc{display:grid;grid-template-columns:minmax(150px,1.4fr) minmax(150px,1.6fr) 176px;gap:6px 12px;align-items:center;padding:10px 16px;border-bottom:1px solid var(--border)}
.svc:last-child{border-bottom:0}
.svc .acts{flex-wrap:nowrap}.svc .acts .btn{flex:1 1 auto}
.svc b{display:block}.svc small{font-size:13px;color:var(--soft)}
#toast{position:fixed;left:8px;right:8px;bottom:8px;margin:0 auto;width:fit-content;max-width:min(560px,calc(100vw - 16px));max-height:calc(100vh - 16px);overflow:auto;padding:11px 16px;border-radius:5px;background:var(--surface2);border:1px solid var(--border2);box-shadow:0 6px 30px rgba(0,0,0,.7);z-index:50}
dialog{margin:auto;width:min(420px,calc(100vw - 16px));max-width:none;max-height:calc(100vh - 16px);overflow:auto;padding:20px;color:var(--text);background:var(--surface);border:1px solid var(--border2);border-radius:6px}
dialog::backdrop{background:rgba(3,6,12,.72)}
dialog h2{margin:0 0 8px;font-size:18px;color:var(--amber)}
dialog p{margin:0 0 16px}
@media (max-width:620px){
  header{gap:8px;padding-left:12px;padding-right:12px}
  header h1{font-size:17px;letter-spacing:.02em}
  header .up{font-size:12px}
  main{padding:10px 8px 72px}
  .panel{padding:10px}
  nav button{flex:1 1 0;padding:0 8px}
  .meters{gap:8px}.meter{flex:1 1 130px;padding:10px 12px}.meter b{font-size:22px}
  .svc{grid-template-columns:1fr auto}
  .svc .acts{grid-column:1/-1}
}
@media (max-width:360px){header .up{display:none}.btn{padding:0 10px;letter-spacing:.02em}}
</style>
</head>
<body>
<header hidden id="top"><div class="id"><h1>DMR_1701_Gateway</h1><div class="who" id="who"></div></div>
<div class="up"><div id="up"></div><div>v__VERSION__</div></div><button class="btn" type="button" id="logout">Log out</button></header>
<div id="login" class="lg-screen" hidden><div class="lg-card"><h2 class="lg-title">DMR_1701_Gateway</h2><form id="loginform" class="lg-form"><input class="lg-in" type="password" id="pw" placeholder="Root password" autocomplete="current-password" aria-label="Root password"><button class="lg-btn" type="submit" id="login-btn">Log in</button></form><div class="lg-msg" id="lerr" role="alert"></div><div class="lg-note">__TLS_NOTE__</div></div><div class="lg-license">DMR_1701_Gateway · <a href="https://creativecommons.org/licenses/by-nc/4.0/" target="_blank" rel="noopener">CC BY-NC 4.0</a></div></div>
<main id="app" hidden>
<nav role="tablist" aria-label="Pages"><button type="button" role="tab" id="tab-radio" aria-controls="p-radio" aria-selected="true">Radio</button><button type="button" role="tab" id="tab-system" aria-controls="p-system" aria-selected="false">System</button></nav>
<div class="panel" id="p-radio" role="tabpanel" aria-labelledby="tab-radio">
<div id="next" role="status" hidden></div>
<div class="cols">
<div class="col wide">
<section class="card"><h2>Hotspot settings</h2><form class="body" id="rform" autocomplete="off">
<div class="row"><div><label for="freq">Frequency, MHz (send and receive)</label><input id="freq" inputmode="decimal" maxlength="9" aria-describedby="freqnote"></div>
<div><label for="cc">Color code</label><select id="cc"></select></div></div>
<p class="hint" id="freqnote" role="status"></p>
<div><div class="lab" id="powlab">Transmit power</div><div class="pick" id="power" role="group" aria-labelledby="powlab"></div><p class="hint" id="pownote" style="margin-top:6px"></p></div>
<div class="row"><div><label for="call">Call sign</label><input id="call" maxlength="12" autocapitalize="characters" spellcheck="false"></div>
<div><label for="did">DMR ID (7 digits)</label><input id="did" inputmode="numeric" maxlength="7"></div>
<div><label for="suffix">Hotspot number (01 to 99)</label><input id="suffix" inputmode="numeric" maxlength="2"></div></div>
<div class="row"><div><label for="cwid">Send call sign in Morse</label><select id="cwid"></select></div>
<div><label for="limit">Longest transmission</label><select id="limit"></select></div></div>
<div class="acts"><button class="btn green" type="submit" id="rsave" style="flex-grow:2">Save</button><button class="btn" type="button" id="rundo">Undo</button></div>
</form></section>
<section class="card"><h2>BrandMeister</h2><form class="body" id="bform" autocomplete="off">
<div class="row"><div style="flex:2 1 270px"><label for="server">Server</label><input id="server" list="servers" maxlength="120" autocapitalize="none" spellcheck="false"><datalist id="servers"></datalist></div>
<div><label for="bmpw">Hotspot password</label><input id="bmpw" type="password" maxlength="64" autocomplete="new-password" spellcheck="false"></div></div>
<p class="hint">You set this password in BrandMeister SelfCare, under Hotspot Security. It is not your SelfCare login password. It is kept on this Pi and is never shown again.</p>
<div class="acts"><button class="btn green" type="submit" id="bsave" style="flex-grow:2">Save</button><button class="btn" type="button" id="bforget" hidden>Forget password</button></div>
</form></section>
</div>
<div class="col side">
<section class="card"><h2>DM-1701</h2><dl id="facts"></dl><p class="hint" style="padding:12px 16px;border-top:1px solid var(--border)">The hotspot connection doesn't report battery or temperature. Check those on the radio.</p></section>
<section class="card"><h2>Install</h2><ol id="steps"></ol><div class="body"><p class="hint" id="inmsg" role="status" hidden></p><div class="acts" id="inacts"><button class="btn green" type="button" id="in-go">Install</button><button class="btn amber" type="button" id="in-stop">Stop</button><button class="btn blue" type="button" id="in-check">Check again</button><button class="btn" type="button" id="in-again">Build again</button><button class="btn red" type="button" id="in-reset">Reset</button></div></div>
<details id="inout"><summary>Output</summary><pre id="injob" tabindex="0" aria-label="Install output"></pre></details></section>
</div></div></div>
<div class="panel" id="p-system" role="tabpanel" aria-labelledby="tab-system" hidden>
<p class="warn" id="supply" role="status" style="margin:0" hidden></p>
<section class="meters" id="meters" aria-label="Readings"></section>
<div class="cols">
<div class="col wide">
<section class="card"><h2>Services</h2><div id="svcs"></div></section>
<section class="card"><div class="cardhead"><h2>Logs</h2><div class="pick" id="logpick" role="group" aria-label="Log"></div></div><pre id="logtext" tabindex="0" aria-label="Log lines"></pre></section>
</div>
<div class="col side">
<section class="card"><h2>Network</h2><dl id="netfacts"></dl></section>
<section class="card"><h2>SD card</h2><dl id="sdfacts"></dl><div class="body" style="border-top:1px solid var(--border)"><p class="hint" id="sdnote" role="status" hidden></p><button class="btn blue" type="button" id="sdtest">Test the card</button></div></section>
<section class="card"><h2>Power</h2><div class="body"><div class="acts"><button class="btn amber" type="button" id="p-reboot">Restart Pi</button><button class="btn red" type="button" id="p-off">Shut down</button></div><p class="hint">Each one asks first. The radio leaves hotspot mode about 20 seconds after the Pi stops.</p></div></section>
</div></div></div>
</main>
<div id="toast" role="status" hidden></div>
<dialog id="ask" aria-labelledby="askt"><h2 id="askt"></h2><p id="askp"></p><div class="acts"><button class="btn" type="button" id="askno">Cancel</button><button class="btn amber" type="button" id="askyes">OK</button></div></dialog>
<script nonce="__NONCE__">
(function(){
"use strict";
const $=(id)=>document.getElementById(id);
let tab="radio",drawn="",saved=null,power=0,status=null,timer=0,logWhich="radio",busy=false,outOpen=false,skew=0;
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;}
function put(node,kids){node.replaceChildren(...kids);}
let toastTimer=0;
function toast(text,bad){const t=$("toast");t.textContent=text;t.className=bad?"bad":"";t.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>{t.hidden=true;},bad?9000:5000);}
async function api(path,body){
  const opt=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json","X-Requested-With":"XMLHttpRequest"},body:JSON.stringify(body)};
  let r,d;
  try{r=await fetch(path,opt);d=await r.json();}catch(e){throw new Error("This Pi does not answer.");}
  if(r.status===401&&path!=="/api/login"){showLogin();throw new Error("Log in first.");}
  if(!r.ok)throw new Error(d.message||"It failed.");
  return d;
}
function showLogin(){clearTimeout(timer);status=null;$("app").hidden=true;$("top").hidden=true;$("login").hidden=false;}
async function showApp(){$("login").hidden=true;$("top").hidden=false;$("app").hidden=false;await loadSettings();tick();}
function ask(title,text,yes,cls){
  return new Promise((done)=>{const d=$("ask");$("askt").textContent=title;$("askp").textContent=text;const b=$("askyes");b.textContent=yes;b.className="btn "+(cls||"amber");
    let said=false;b.onclick=()=>{said=true;d.close();};$("askno").onclick=()=>d.close();d.onclose=()=>done(said);d.showModal();$("askno").focus();});
}
const pad=(n)=>String(n).padStart(2,"0");
function span(s){s=Math.max(0,Math.floor(s));const d=Math.floor(s/86400),h=Math.floor(s%86400/3600),m=Math.floor(s%3600/60);return d?d+" d "+pad(h)+":"+pad(m):h?h+" h "+m+" min":m?m+" min":s+" s";}
function talk(s){s=Math.round(s);const h=Math.floor(s/3600),m=Math.floor(s%3600/60);return h?h+" h "+m+" min":m?m+" min "+s%60+" s":s+" s";}
function clock(t){return new Date(t*1000).toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"});}
function facts(node,rows){put(node,rows.map(([k,v,c])=>{const d=el("div");d.append(el("dt","",k),el("dd",c||"",v));return d;}));}
function fill(sel,rows){put(sel,rows.map(([v,t])=>{const o=el("option","",t);o.value=v;return o;}));}
function pickRow(node,names,now,onpick){put(node,names.map(([v,t])=>{const b=el("button","",t);b.type="button";b.setAttribute("aria-pressed",String(v===now));b.addEventListener("click",()=>{onpick(v);const p=node.querySelector("[aria-pressed=true]");if(p)p.focus();});return b;}));}
function freqNote(){
  const n=$("freqnote"),raw=$("freq").value.trim(),f=parseFloat(raw);
  let text="Outside the satellite segments. Check your local band plan too.",cls="hint ok";
  if(!/^\d{3}(\.\d{1,5})?$/.test(raw)||!((f>=136&&f<=174)||(f>=400&&f<=480))){text="The DM-1701 covers 136-174 and 400-480 MHz.";cls="hint bad";}
  else if((f>=145.8&&f<=146)||(f>=435&&f<=438)){text="This is in a satellite segment. BrandMeister asks hotspots to stay out of it.";cls="hint warn";}
  else if(!((f>=144&&f<=148)||(f>=420&&f<=450))){text="This is outside the US amateur bands (144-148 and 420-450 MHz). Check that your license covers it.";cls="hint warn";}
  n.textContent=text;n.className=cls;
}
function drawPower(){
  pickRow($("power"),saved.powers.map((t,i)=>[i,t]),power,(v)=>{power=v;drawPower();});
  const hot=power>1,n=$("pownote");n.textContent=hot?"More heat and battery use on long calls. A hotspot in the same room rarely needs it.":"Enough for a handheld in or near the house.";n.className=hot?"hint warn":"hint";
}
function showRadio(){const r=saved.radio;$("freq").value=r.freq;$("cc").value=r.cc;$("call").value=r.call;$("did").value=r.id;$("suffix").value=r.suffix;$("cwid").value=r.cwid;$("limit").value=r.limit;power=r.power;drawPower();freqNote();}
function showBm(){$("server").value=saved.bm.server;$("bmpw").value="";$("bmpw").placeholder=saved.bm.has_password?"Saved. Type to change it":"";$("bforget").hidden=!saved.bm.has_password;}
function saveNames(){const t=saved.installed?"Save and restart hotspot":"Save";$("rsave").textContent=t;$("bsave").textContent=t;}
async function loadSettings(){
  saved=await api("/api/settings");
  fill($("cc"),Array.from({length:16},(_,i)=>[i,String(i)]));
  fill($("cwid"),saved.cwid.map((m)=>[m,m?"Every "+m+" minutes":"Off"]));
  fill($("limit"),saved.limits.map((s)=>[s,s/60+(s===60?" minute":" minutes")]));
  put($("servers"),saved.servers.map((s)=>{const o=el("option");o.value=s;return o;}));
  showRadio();showBm();saveNames();
}
async function act(button,work){
  if(busy)return;busy=true;button.disabled=true;
  try{const d=await work();if(d&&d.message)toast(d.message);}catch(e){toast(e.message,true);}
  busy=false;button.disabled=false;tick();
}
function nowText(s){
  if(s.now)return s.now.way==="in"?["Receiving "+s.now.from+" on "+s.now.to,"warn"]:["Sending, "+s.power+": "+s.now.from+" on "+s.now.to,"warn"];
  if(s.host.tone!=="ok")return["-","off"];
  return["Idle",""];
}
const STEP={"":["Not run","off"],run:["Working","warn"],ok:["Done","ok"],fail:["Failed","bad"],stop:["Stopped","warn"],wait:["Waiting","warn"]};
function drawStatus(s){
  status=s;skew=s.time-Date.now()/1000;
  $("who").textContent=s.call?s.call+(s.id?" · "+s.id.slice(0,7)+"-"+s.id.slice(7):""):"";
  $("up").textContent="Up "+span(s.up);
  $("next").textContent=s.next;$("next").hidden=!s.next;
  const rows=[["State",s.host.text,s.host.tone]];
  if(s.host.note)rows.push(["Last message",s.host.note,"bad"]);
  rows.push(["Connection",s.radio?"USB serial, "+s.radio.dev:"Not plugged in",s.radio?"":"bad"]);
  rows.push(["Firmware",s.firmware||"Not known yet",s.firmware?"":"off"]);
  const n=nowText(s);rows.push(["Now",n[0],n[1]]);
  if(s.last)rows.push(["Last call",[(s.last.way==="in"?"From ":"Sent ")+(s.last.from||"unknown"),s.last.to].filter(Boolean).join(", ")+", "+talk(s.last.secs)+", "+clock(s.last.at),""]);
  rows.push(["BrandMeister",s.net.text+(s.net.state==="ok"&&s.net.since?" since "+clock(s.net.since):""),s.net.state==="wait"?"warn":s.net.state]);
  rows.push(["Sent today",talk(s.today.sent),""],["Longest call sent",talk(s.today.longest),""]);
  rows.push(["Handheld error rate",s.today.ber===null?"No call yet today":s.today.ber+"%",s.today.ber===null?"off":s.today.ber<3?"ok":"warn"]);
  facts($("facts"),rows);
  drawInstall(s.install);
  if(saved&&saved.installed!==s.install.complete){saved.installed=s.install.complete;saveNames();}
}
function drawInstall(j){
  put($("steps"),j.steps.map((x,i)=>{const li=el("li"),w=el("span","what",x.name),st=STEP[x.state]||STEP[""];w.append(el("small","",x.note));li.append(el("span","num",String(i+1)),w,el("span","st "+st[1],st[0]));return li;}));
  const m=$("inmsg"),t=j.running?"Running for "+span(Date.now()/1000+skew-j.started)+".":j.message;
  m.textContent=t;m.hidden=!t;m.className="hint "+(j.running?"warn":j.ok?"ok":"bad");
  $("in-go").hidden=j.running||j.complete;$("in-stop").hidden=!j.running||j.action==="reset";$("in-check").hidden=j.running;$("in-again").hidden=j.running||!j.complete;$("in-reset").hidden=!j.reset;
  if($("inout").open)loadOut();
}
async function loadOut(){try{const p=$("injob"),end=p.scrollHeight-p.scrollTop-p.clientHeight<30,d=await api("/api/install/log");p.textContent=d.text||"Nothing yet.";if(end||!outOpen)p.scrollTop=p.scrollHeight;outOpen=true;}catch(e){}}
const gb=(n)=>(n/1e9).toFixed(1)+" GB";
function meter(name,value,sub,pct,cls){const m=el("div","meter"),b=el("div","bar"),i=el("i");i.style.width=Math.max(0,Math.min(100,pct||0))+"%";if(cls)i.style.background="var(--"+cls+")";b.append(i);m.append(el("div","",name),el("b","",value),b,el("small","",sub));return m;}
const heat=(p,a,b)=>p>=b?"red":p>=a?"amber":"";
function drawSystem(s){
  $("supply").textContent=s.supply;$("supply").hidden=!s.supply;
  const mp=s.mem.total?100*s.mem.used/s.mem.total:0,dp=100*s.disk.used/s.disk.total;
  put($("meters"),[meter("Processor",s.cpu===null?"-":s.cpu+"%","Load "+(s.load||"-"),s.cpu,heat(s.cpu,75,92)),
    meter("Temperature",s.temp===null?"-":s.temp+" °C",s.temp===null?"No sensor":"Slows down at 80 °C",s.temp===null?0:s.temp/0.8,heat(s.temp,70,80)),
    meter("Memory",s.mem.used+" MB","of "+s.mem.total+" MB, swap "+s.mem.swap+" MB",mp,heat(mp,80,92)),
    meter("SD card",gb(s.disk.used),"of "+gb(s.disk.total)+" used",dp,heat(dp,80,92))]);
  const now=JSON.stringify(s.services.map((x)=>[x.name,x.found,x.active,x.actions,x.text,x.tone]));if(now!==drawn){drawn=now;put($("svcs"),s.services.map(drawService));}
  const n=s.net;facts($("netfacts"),[[n.link.label,n.link.text,n.link.tone],["Address",n.ips.join(", ")||"None",""],["BrandMeister server",n.reach.text,n.reach.tone],["Sign-in",status?status.net.text:"-",status?(status.net.state==="wait"?"warn":status.net.state):"off"]]);
  const sd=s.sd;facts($("sdfacts"),[["Health",sd.health.text,sd.health.tone],["Written since the start",sd.written===null?"Not known":sd.written<1e9?Math.round(sd.written/1e6)+" MB":gb(sd.written),""],["Logs kept in memory",sd.logs,""]]);
  $("sdnote").textContent=sd.test.text;$("sdnote").hidden=!sd.test.text;$("sdnote").className="hint "+sd.test.tone;$("sdtest").disabled=sd.test.running||!sd.can_test;
}
function drawService(x){
  const row=el("div","svc"),name=el("div"),acts=el("div","acts");
  name.append(el("b","",x.name),el("small","",x.about));
  const list=x.found?x.actions.filter((a)=>x.active==="inactive"||x.active==="failed"?a==="start"||x.name==="dmrgate":a!=="start"):[];
  for(const a of list){const b=el("button","btn small"+(a==="stop"?" red":""),a);b.type="button";b.setAttribute("aria-label",a+" "+x.name);b.addEventListener("click",()=>service(b,x,a));acts.append(b);}
  row.append(name,el("div",x.tone,x.text),acts);return row;
}
async function service(b,x,a){
  if(a==="stop"&&!await ask("Stop "+x.name+"?","The hotspot goes off the air until you start it again.","Stop","red"))return;
  act(b,()=>api("/api/service",{unit:x.unit,action:a}));
}
const LOGS=[["radio","Radio"],["networks","Networks"],["page","This page"]];
function drawLogPick(){pickRow($("logpick"),LOGS,logWhich,(v)=>{logWhich=v;drawLogPick();loadLog(true);});}
async function loadLog(jump){try{const which=logWhich,p=$("logtext"),end=jump||p.scrollHeight-p.scrollTop-p.clientHeight<30,d=await api("/api/log?which="+which);if(which!==logWhich)return;p.textContent=d.text||"No lines yet.";if(end)p.scrollTop=p.scrollHeight;}catch(e){}}
async function tick(){
  clearTimeout(timer);
  if($("app").hidden)return;
  if(!document.hidden){
    try{drawStatus(await api("/api/status"));if(tab==="system"){drawSystem(await api("/api/system"));await loadLog(false);}}
    catch(e){if($("app").hidden)return;$("next").textContent=e.message+" Trying again.";$("next").hidden=false;}
  }
  clearTimeout(timer);timer=setTimeout(tick,tab==="system"?5000:3000);
}
function show(name){tab=name;for(const n of ["radio","system"]){$("p-"+n).hidden=n!==name;$("tab-"+n).setAttribute("aria-selected",String(n===name));$("tab-"+n).tabIndex=n===name?0:-1;}if(name==="system"){drawLogPick();$("logtext").textContent="";}tick();}
for(const n of ["radio","system"]){$("tab-"+n).addEventListener("click",()=>show(n));$("tab-"+n).addEventListener("keydown",(e)=>{if(e.key==="ArrowLeft"||e.key==="ArrowRight"){const o=n==="radio"?"system":"radio";show(o);$("tab-"+o).focus();}});}
$("freq").addEventListener("input",()=>{$("freq").value=$("freq").value.replace(/[^0-9.]/g,"");freqNote();});
for(const i of ["did","suffix"])$(i).addEventListener("input",()=>{$(i).value=$(i).value.replace(/\D/g,"");});
$("rform").addEventListener("submit",(e)=>{e.preventDefault();act($("rsave"),async()=>{
  const d=await api("/api/settings",{radio:{freq:$("freq").value,cc:$("cc").value,power:power,call:$("call").value,id:$("did").value,suffix:$("suffix").value,cwid:$("cwid").value,limit:$("limit").value}});
  saved=await api("/api/settings");showRadio();return d;});});
$("rundo").addEventListener("click",()=>{if(saved)showRadio();});
$("bform").addEventListener("submit",(e)=>{e.preventDefault();act($("bsave"),async()=>{const d=await api("/api/settings",{bm:{server:$("server").value,password:$("bmpw").value}});saved=await api("/api/settings");showBm();return d;});});
$("bforget").addEventListener("click",async()=>{if(!await ask("Forget the password?","The hotspot stops, and this Pi deletes the BrandMeister hotspot password.","Forget","red"))return;act($("bforget"),async()=>{const d=await api("/api/settings",{bm:{forget:true}});saved=await api("/api/settings");showBm();return d;});});
const job=(b,action)=>act(b,()=>api("/api/install",{action:action}));
$("in-go").addEventListener("click",()=>job($("in-go"),"install"));
$("in-check").addEventListener("click",()=>act($("in-check"),async()=>{drawStatus(await api("/api/status"));return{message:status.radio?"Checked. The radio is there.":"Checked. No radio found."};}));
$("in-stop").addEventListener("click",async()=>{const again=status&&status.install.action==="rebuild";if(await ask(again?"Stop the build?":"Stop the install?",again?"The programs that are installed now stay as they are.":"The finished steps are kept. Install carries on from there.","Stop"))job($("in-stop"),"stop");});
$("in-again").addEventListener("click",async()=>{if(await ask("Build the programs again?","It downloads and builds both programs from the start. It takes a while. The hotspot keeps running until the new build is ready.","Build again"))job($("in-again"),"rebuild");});
$("in-reset").addEventListener("click",async()=>{const whole=status&&status.install.complete;if(await ask("Reset the install?",whole?"It removes what the last build left behind. The installed programs and your settings stay.":"It removes the half-built programs and their services, and sets the steps back to Not run. Your settings stay.","Reset","red"))job($("in-reset"),"reset");});
$("inout").addEventListener("toggle",()=>{outOpen=false;if($("inout").open)loadOut();});
$("sdtest").addEventListener("click",()=>act($("sdtest"),()=>api("/api/sdtest",{})));
$("p-reboot").addEventListener("click",async()=>{if(await ask("Restart the Pi?","The hotspot and this page are off for a minute or two.","Restart"))act($("p-reboot"),()=>api("/api/power",{action:"reboot",confirm:true}));});
$("p-off").addEventListener("click",async()=>{if(await ask("Shut the Pi down?","Wait for its light to stop before you pull the plug. To start it again, plug it back in.","Shut down","red"))act($("p-off"),()=>api("/api/power",{action:"shutdown",confirm:true}));});
$("logout").addEventListener("click",async()=>{try{await api("/api/logout",{});}catch(e){}showLogin();});
$("loginform").addEventListener("submit",async(e)=>{e.preventDefault();const b=$("login-btn");b.disabled=true;$("lerr").textContent="";try{await api("/api/login",{password:$("pw").value});$("pw").value="";await showApp();}catch(x){$("lerr").textContent=x.message;}b.disabled=false;});
document.addEventListener("visibilitychange",()=>{if(!document.hidden)tick();});
(async()=>{try{const d=await api("/api/whoami");if(d.auth)await showApp();else showLogin();}catch(e){showLogin();$("lerr").textContent=e.message;}})();
})();
</script>
</body>
</html>
"""


def _write_launcher():
    launcher_write(_LAUNCHER_PATH, _LAUNCHER_CODE)


def _systemctl(*args, timeout=120):
    try:
        return subprocess.run(["systemctl", *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(["systemctl", *args], 1, "", "systemctl %s timed out" % " ".join(args))
    except OSError as exc:
        return subprocess.CompletedProcess(["systemctl", *args], 1, "", "systemctl %s: %s" % (" ".join(args), exc))


def _replace_link(path, target):
    tmp = "%s.%s.tmp" % (path, secrets.token_hex(4))
    os.symlink(target, tmp)
    os.replace(tmp, path)


def service_content(run_path):
    return """[Unit]
Description=DMR_1701_Gateway: the page that runs a DM-1701 DMR hotspot
After=network-online.target
Wants=network-online.target

[Service]
Type=notify
NotifyAccess=main
ExecStart=/usr/bin/python3 %s %s
Restart=always
RestartSec=3s
TimeoutStartSec=60
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
""" % (_LAUNCHER_PATH, run_path)


def install_service():
    if os.geteuid() != 0:
        print("Error: installing needs root. Run with sudo.")
        sys.exit(1)
    current = os.path.realpath(__file__)
    print("Installing %s v%s..." % (APP_NAME, VERSION))
    os.makedirs(INSTALL_DIR, mode=0o755, exist_ok=True)
    os.chmod(INSTALL_DIR, 0o755)
    dest = os.path.join(INSTALL_DIR, os.path.basename(current))
    if current != dest:
        tmp = "%s.%s.tmp" % (dest, secrets.token_hex(4))
        shutil.copy2(current, tmp)
        os.chmod(tmp, 0o755)
        os.replace(tmp, dest)
        print("  [+] Copied %s -> %s" % (os.path.basename(current), dest))
    os.chmod(dest, 0o755)
    _replace_link(INSTALL_BIN_PATH, dest)
    print("  [+] Symlinked %s -> %s" % (INSTALL_BIN_PATH, dest))
    _write_launcher()
    s = load_settings()
    if not os.path.exists(CONF_PATH):
        write_settings(s)
        print("  [+] Wrote %s" % CONF_PATH)
    atomic_write(SYSTEMD_SERVICE_PATH, service_content(INSTALL_BIN_PATH), mode=0o644)
    print("  [+] Wrote %s" % SYSTEMD_SERVICE_PATH)
    try:
        mark, msg = open_firewall_port(PORT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        mark, msg = "!", "could not open the firewall port: %s" % exc
    print("  [%s] %s" % (mark, msg))
    for args in (("daemon-reload",), ("enable", SERVICE_NAME)):
        r = _systemctl(*args)
        if r.returncode != 0:
            print("  [!] systemctl %s failed: %s" % (" ".join(args), (r.stderr or r.stdout).strip()))
    r = _systemctl("restart", SERVICE_NAME)
    if r.returncode != 0:
        print("  [!] systemctl restart failed: %s" % (r.stderr or r.stdout).strip())
        sys.exit(1)
    print("  [+] %s enabled and started" % SERVICE_NAME)
    for name in os.listdir(INSTALL_DIR):
        old = os.path.join(INSTALL_DIR, name)
        if old != dest and name.endswith(".py") and os.path.isfile(old) and not os.path.islink(old):
            os.remove(old)
            print("  [-] Removed the previous version %s" % old)
    scheme = "https" if s["server"].get("https", True) else "http"
    print("Open %s://<node-address>:%d and log in with the root password." % (scheme, PORT))


def uninstall_service():
    if os.geteuid() != 0:
        print("Error: uninstalling needs root. Run with sudo.")
        sys.exit(1)
    print("Removing %s..." % APP_NAME)
    if job_now()["running"]:
        _systemctl("stop", JOB_UNIT + ".service")
    _systemctl("disable", "--now", SERVICE_NAME)
    for p in (SYSTEMD_SERVICE_PATH, INSTALL_BIN_PATH):
        if os.path.lexists(p):
            os.remove(p)
            print("  [-] Removed %s" % p)
    _systemctl("daemon-reload")
    remove_hotspot(lambda text: print("  [-] %s" % text))
    for path in (INSTALL_DIR, STATE_DIR, RUN_DIR):
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
            print("  [-] Removed %s" % path)
    launcher_remove(_LAUNCHER_PATH, _SYSTEMD_UNIT_DIR)
    print("  Settings kept in %s, with the BrandMeister hotspot password. Delete the file if you don't need it." % CONF_PATH)
    print("  Debian packages the hotspot used are kept: %s" % ", ".join(PACKAGES))
    try:
        mark, msg = close_firewall_port(PORT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        mark, msg = "!", "could not close the firewall port: %s" % exc
    print("  [%s] %s" % (mark, msg))


def run_server(port):
    global _TLS_NOTE
    settings = settings_now()
    try:
        make_config_dir()
        os.makedirs(RUN_DIR, mode=0o755, exist_ok=True)
    except OSError as exc:
        log_event("Can't create a folder: %s" % exc, "warn")
    try:
        httpd = Server(("0.0.0.0", port), Handler)
    except OSError as exc:
        log_event("Cannot listen on port %d: %s" % (port, exc), "err")
        return 1
    https = settings["server"]["https"]
    tls_dir = (tls_node_dir(NODE_TLS_DIR, TLS_SOURCES, "dmrgate", log_event) if https else None) or TLS_DIR
    _TLS_NOTE = tls_start(httpd, https, tls_dir, "dmrgate", log_event)
    if _TLS_NOTE:
        log_event(_TLS_NOTE, "warn")
    scheme = "https" if httpd.ssl_ctx is not None else "http"
    tool_announce("dmrgate", port, scheme, VERSION)
    threading.Thread(target=keeper_loop, daemon=True, name="keeper").start()
    log_event("%s v%s on %s port %d" % (APP_NAME, VERSION, scheme, port), "ok")
    sd_notify("READY=1")

    def _on_term(signum, frame):
        threading.Thread(target=httpd.shutdown, name="shutdown", daemon=True).start()

    signal.signal(signal.SIGTERM, _on_term)
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        sd_notify("STOPPING=1")
        httpd.server_close()
    return 0


def main():
    parser = argparse.ArgumentParser(description="%s v%s: a DMR hotspot on a DM-1701 with RadioFoundry" % (APP_NAME, VERSION))
    parser.add_argument("--install", action="store_true", help="Install as a systemd service & start")
    parser.add_argument("--uninstall", action="store_true", help="Stop & remove the services and the hotspot programs")
    parser.add_argument("--hotspot", choices=("install", "rebuild", "reset"),
                        help="Build, build again or reset the hotspot programs (what the page's Install card runs)")
    parser.add_argument("--port", type=int, default=PORT, help="Port to listen on (default %d)" % PORT)
    parser.add_argument("--version", action="version", version="%s %s (%s)" % (APP_NAME, VERSION, DATE_STR))
    args = parser.parse_args()
    if args.install:
        install_service()
        print("The page's Install card then builds the hotspot programs.")
        return 0
    if args.uninstall:
        uninstall_service()
        return 0
    if args.hotspot:
        return hotspot_job(args.hotspot)
    if not 1 <= args.port <= 65535:
        parser.error("--port must be 1 to 65535")
    return run_server(args.port)


if __name__ == "__main__":
    sys.exit(main())
