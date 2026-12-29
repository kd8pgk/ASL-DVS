#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import argparse
import hashlib
import http.client
import ipaddress
import json
import os
import queue
import re
import secrets
import select
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
import base64
import datetime as _dt
from collections import OrderedDict, deque
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "0.85.0"
DATE_STR = "2026-12-29"
APP_NAME = "Last Heard"
PORT = 8992

INSTALL_BIN_PATH = "/usr/local/bin/lastheard.py"
INSTALL_DIR = "/usr/local/lib/asl_dvs/lastheard"
SERVICE_NAME = "lastheard.service"
SYSTEMD_SERVICE_PATH = "/etc/systemd/system/lastheard.service"
_SYSTEMD_UNIT_DIR = "/etc/systemd/system"

CONFIG_DIR = os.environ.get("LASTHEARD_CONFIG_DIR", "/etc/asl_dvs")
CONF_PATH = os.path.join(CONFIG_DIR, "lastheard.json")
OLD_CONF_PATH = "/etc/lastheard/lastheard.json"
RUN_DIR = os.environ.get("LASTHEARD_RUN_DIR", "/run/asl_dvs/lastheard")
NODE_TLS_DIR = os.environ.get("ASL_DVS_NODE_TLS", "/etc/asl_dvs/tls/node")
TLS_SOURCES = ("/etc/asl_dvs/nodetalker_tls",)
TLS_DIR = os.path.join(CONFIG_DIR, "lastheard_tls")
NC_CONF = os.environ.get("LASTHEARD_NC_CONF", "/etc/asl_dvs/asl_dvs.conf")
MAX_CONN_GLOBAL = 48
MAX_CONN_PER_IP = 16
SSE_QUEUE_MAX = 600
SSE_KEEPALIVE_SEC = 15
SSE_PEEK_SEC = 3
VIEW_GRACE_SEC = 10
VIEW_KINDS = ("all", "act", "favs", "nets", "none")
ZIP_MIN = 1024
MAX_JSON_BYTES = 65536
LIVE_SWEEP_SEC = 300
USER_AGENT = "lastheard/" + VERSION + " (KD8PGK Node Management Suite)"
_OPEN_GET_PATHS = ("/", "/index.html", "/api/health", "/api/ping", "/api/whoami")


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


DEFAULT_NETWORKS = OrderedDict([
    ("brandmeister", {
        "name": "STFU", "type": "bm", "enabled": True,
        "url": "https://api.brandmeister.network", "path": "/lh",
        "join": "everything",
        "tg_names_url": "https://api.brandmeister.network/v2/talkgroup",
        "tgs": "", "nc_lists": ["STFU"],
    }),
    ("tgif", {
        "name": "TGIF", "type": "tgif", "enabled": True,
        "url": "https://prime.tgif.network", "poll": 15, "utc": True,
        "path": "/socket.io", "join": "", "event": "",
        "tg_names_url": "https://api.tgif.network/dmr/talkgroups/json",
        "tgs": "", "nc_lists": ["NET_TGIF", "DMR"],
    }),
    ("hamsunited", {
        "name": "Ham United", "type": "hu", "enabled": True,
        "url": "https://hamunited.com/pages/home_live_data.php", "poll": 10, "utc": True, "tz": "America/Chicago",
        "path": "/socket.io", "join": "", "event": "", "tg_names_url": "",
        "tgs": "",
    }),
    ("svxlink", {
        "name": "SvxLink NA", "type": "svx", "enabled": True,
        "url": "https://north.america.svxlink.net", "poll": 5,
        "tgs": "",
    }),
    ("m17", {
        "name": "M17", "type": "m17", "enabled": True, "poll": 30,
        "tgs": "",
    }),
    ("ysf", {
        "name": "YSF", "type": "ysf", "enabled": True, "poll": 30,
        "tgs": "",
    }),
    ("dstar", {
        "name": "D-STAR", "type": "dstar", "enabled": True, "poll": 30,
        "tgs": "",
    }),
    ("p25", {
        "name": "P25", "type": "p25", "enabled": True, "poll": 30,
        "tgs": "",
    }),
    ("nxdn", {
        "name": "NXDN", "type": "nxdn", "enabled": True, "poll": 30,
        "tgs": "",
    }),
    ("fcs", {
        "name": "FCS", "type": "fcs", "enabled": True, "poll": 30,
        "tgs": "",
    }),
    ("aslfav", {
        "name": "AllStar Favorites", "type": "aslnodes", "enabled": True,
        "url": "https://stats.allstarlink.org", "poll": 15,
        "tgs": "", "nc_lists": ["ASL"],
    }),
])
DEFAULT_SLOTS = ["aslfav", "brandmeister", "tgif", "ysf"]
OLD_DEFAULTS = {
    "tgif": ({"type": "html", "url": "https://prime.tgif.network/lastheard.php"}, ("type", "url")),
    "hamsunited": ({"type": "json", "url": ""}, ("type", "url", "tz")),
}


def move_old_default(nid, nd):
    old = OLD_DEFAULTS.get(nid)
    if not old or any(nd.get(k) != v for k, v in old[0].items()):
        return False
    for k in old[1]:
        nd[k] = DEFAULT_NETWORKS[nid][k]
    if nid == "hamsunited" and nd.get("name") == "Hams United":
        nd["name"] = DEFAULT_NETWORKS[nid]["name"]
    return True


def rename_old_default(nid, nd):
    if nid == "brandmeister" and nd.get("name") == "BrandMeister":
        nd["name"] = "STFU"
        return True
    return False
DEFAULT_SERVER = {"https": True, "allow_wan": False}


def _deepcopy(o):
    return json.loads(json.dumps(o))


def default_settings():
    nets = _deepcopy(DEFAULT_NETWORKS)
    s = {"slots": list(DEFAULT_SLOTS), "networks": nets, "view_open": False, "nc_skip": [],
         "active": check_active(None, nets), "favs": check_favs(None), "feeds": check_feeds(None),
         "server": dict(DEFAULT_SERVER), "favs_filled": False, "seeded": False, "favs_more": [], "dropped": [],
         "follow": False, "feeds_set": True, "filter": check_filter(None, nets)}
    tidy_all(s)
    return s


AIR_KEEP = 30
FEED_MAX = 200
FEED_MIN = 5
KERCHUNK_SEC = 2
DEFAULT_FAVS = {"column": True}
BOARD_TYPES = ("m17", "ysf", "dstar", "p25", "nxdn", "fcs")
DEFAULT_FEEDS = {"poll": 3, "history": 100, "keep": 50, "low": False, "pause": True}
OLD_FEEDS = {"history": 10, "keep": 10}
LOW_EVERY = {"timer": 30, "svx": 15, "asl": 15, "board": 60}
SVX_MIN_EVERY = 5
ASL_RECORD_LOW = 180


def low_bw(nd):
    return nd.get("low") is True


def pace(nd, every, kind):
    return max(every, LOW_EVERY[kind]) if low_bw(nd) else every
FEEDS_SPEC = {"poll": (1, 600), "history": (0, 500), "keep": (5, 1000)}
NET_GONE = ("calls", "all_tgs", "webview", "page_url", "reload", "page_w", "crop_x", "crop_y", "crop_w",
            "keep10", "hist10", "poll2")


def check_feeds(v, strict=False):
    v = v if isinstance(v, dict) else {}
    out = {}
    for k, (lo, hi) in FEEDS_SPEC.items():
        x = v.get(k)
        if isinstance(x, (int, float)) and not isinstance(x, bool) and lo <= x <= hi:
            out[k] = int(x)
        elif strict and k in v:
            raise SettingsError("All networks: %s must be %d to %d" % (k, lo, hi))
        else:
            out[k] = DEFAULT_FEEDS[k]
    low = v.get("low")
    if strict and "low" in v and not isinstance(low, bool):
        raise SettingsError("All networks: Low bandwidth must be on or off")
    out["low"] = low is True
    pause = v.get("pause")
    if strict and "pause" in v and not isinstance(pause, bool):
        raise SettingsError("All networks: Pause what is not on screen must be on or off")
    out["pause"] = pause is not False
    return out


def check_view(v):
    if not isinstance(v, dict) or v.get("view") not in VIEW_KINDS:
        return None
    kind = v["view"]
    if kind == "all":
        return None
    ids = ()
    if kind == "nets":
        raw = v.get("ids")
        if not isinstance(raw, list):
            return None
        ids = tuple(sorted({x for x in raw[:MAX_NETWORKS] if isinstance(x, str) and 0 < len(x) <= 64}))
    return (kind, ids)


FILTER_MAX = 50
FILTER_TEXT = 60
FILTER_ROOMS = 40


def filter_key(nid, nd):
    return "*" + nd["type"] if nd.get("type") in BOARD_TYPES else nid


def check_filter(v, nets, strict=False):
    v = v if isinstance(v, dict) else {}
    on, raw = v.get("on", False), v.get("lines", [])
    if strict and not (isinstance(on, bool) and isinstance(raw, list)):
        raise SettingsError("Filter: bad request")
    raw = raw if isinstance(raw, list) else []
    if strict and len(raw) > FILTER_MAX:
        raise SettingsError("Filter: at most %d lines" % FILTER_MAX)
    known = {filter_key(nid, nd) for nid, nd in nets.items()}
    lines, seen = [], set()
    for one in raw[:FILTER_MAX]:
        one = one if isinstance(one, dict) else {}
        text = _clean_text(" ".join(str(one.get("text") or "").split()), FILTER_TEXT)
        text = text.lstrip("0") if text.isdigit() else text
        if not text or not text.isdigit() and len(text) < 3:
            if strict:
                raise SettingsError("Filter: type a talkgroup number, or at least 3 letters of a name")
            continue
        key = (text.casefold(), one.get("net"))
        if one.get("net") in known and key not in seen:
            seen.add(key)
            lines.append({"text": text, "net": one["net"]})
    return {"on": on is True and bool(lines), "lines": lines}


def switch_filter(cur, on):
    new = dict(cur, filter=check_filter(dict(cur.get("filter") or {}, on=on), cur["networks"], strict=True))
    if on and not new["filter"]["on"]:
        raise SettingsError("The filter list is empty. Add a line in Settings.")
    return new


def filter_nets(settings):
    flt = settings.get("filter") or {}
    if flt.get("on") is not True:
        return None
    want = {line["net"] for line in flt["lines"]}
    return {nid for nid, nd in settings["networks"].items() if filter_key(nid, nd) in want}


def filter_hit(settings, nid, row):
    flt, nd = settings.get("filter") or {}, settings["networks"].get(nid)
    if flt.get("on") is not True or not nd:
        return False
    key, tg, names = filter_key(nid, nd), str(row.get("tg") or "").strip().upper(), None
    for line in flt["lines"]:
        text = line["text"]
        if line["net"] != key:
            continue
        if text.isdigit():
            if tg.lstrip("0") == text:
                return True
            continue
        if names is None:
            board = nd.get("type") in BOARD_TYPES
            names = [(tg + " " + str(row.get("mod") or "")).strip(), row.get("ref"), row.get("tgname")]
            names += [row.get("name"), nd.get("name")] if board else [
                f.get("label") for f in nd.get("favs") or []
                if tg == (echo_node(f.get("num")) if f.get("mode") == "EchoLink" else str(f.get("num") or "").upper())]
            names = [str(name).casefold() for name in names if name]
        if any(text.casefold() in name for name in names):
            return True
    return False


def filter_tgs(settings, names, nid, nd):
    flt = settings.get("filter") or {}
    if flt.get("on") is not True or nd.get("type") != "bm":
        return nd
    tgs = split_list(nd.get("tgs"))
    for line in flt["lines"]:
        if line["net"] == nid:
            text = line["text"]
            tgs += [text] if text.isdigit() else [
                num for num, name in names.items() if text.casefold() in str(name).casefold()][:FILTER_ROOMS]
    return dict(nd, tgs=", ".join(OrderedDict.fromkeys(tgs)))


def view_wants(settings, view):
    only = filter_nets(settings)
    if view is None:
        return only
    kind, ids = view
    nets = settings.get("networks") or {}
    if kind == "none":
        return set()
    if kind == "act" and only is not None:
        return only
    if kind == "act":
        off = set(check_active(settings.get("active"), nets)["off"])
        return {n for n in nets if n not in off}
    if kind == "favs":
        return {n for n, nd in nets.items() if nd.get("favs")}
    return {n for n in ids if n in nets}


def view_demand(settings, views):
    if (settings.get("feeds") or {}).get("pause") is False:
        return None
    out = set()
    for v in views:
        w = view_wants(settings, v)
        if w is None:
            return None
        out |= w
    return out


def own_tgs(nd):
    if nd.get("type") in BOARD_TYPES:
        return ""
    out = []
    for f in nd.get("favs") or []:
        x = str(f.get("num") or "").strip().upper()
        if f.get("mode") == "EchoLink":
            x = echo_node(x)
        if x and x not in out:
            out.append(x)
    return ", ".join(out)


def tidy_net(nd, feeds):
    before = json.dumps(nd, sort_keys=True)
    for k in NET_GONE:
        nd.pop(k, None)
    nd.update(feeds)
    nd["tgs"] = own_tgs(nd)
    return json.dumps(nd, sort_keys=True) != before


def tidy_all(s):
    feeds = check_feeds(s.get("feeds"))
    s["feeds"] = feeds
    changed = False
    for nd in s["networks"].values():
        if tidy_net(nd, feeds):
            changed = True
    return changed


COL_W = (140, 480)
COL_FS = (70, 150)


def check_look(v):
    v = v if isinstance(v, dict) else {}
    w = v.get("w")
    w = int(w) if isinstance(w, (int, float)) and not isinstance(w, bool) else 0
    w = 0 if w <= 0 else max(COL_W[0], min(COL_W[1], w))
    fs = v.get("fs")
    fs = int(fs) if isinstance(fs, (int, float)) and not isinstance(fs, bool) else 100
    return {"w": w, "fs": max(COL_FS[0], min(COL_FS[1], fs))}


def check_favs(v):
    if not isinstance(v, dict):
        return dict(DEFAULT_FAVS, **check_look(None))
    return dict({"column": v.get("column") is not False}, **check_look(v))


ACT_MODES = ("asl", "echo", "svx", "dmr", "stfu", "ysf", "fcs", "p25", "nxdn", "xlx", "dstar", "m17")


def act_modes(nid, nd):
    k = net_kind(nid, nd)
    if k == "ASL":
        return ("asl", "echo")
    if k == "DSTAR":
        return ("xlx",) if str(nd.get("reflector") or "").upper().startswith("XLX") else ("dstar",)
    return (k.lower(),)


def act_off_nets(modes, nets):
    return [n for n, nd in nets.items() if isinstance(nd, dict) and all(m in modes for m in act_modes(n, nd))]


ACT_ROWS = (1.0, 3.0)


def act_rows(v):
    r = v.get("rows")
    if isinstance(r, (int, float)) and not isinstance(r, bool):
        r = float(r)
    else:
        fs = check_look(v)["fs"]
        r = 1 + max(0, fs - 100) * (ACT_ROWS[1] - ACT_ROWS[0]) / float(COL_FS[1] - 100)
    r = round(max(ACT_ROWS[0], min(ACT_ROWS[1], r)) * 4) / 4.0
    return int(r) if r == int(r) else r


def check_active(v, nets):
    if not isinstance(v, dict):
        return dict({"off": [], "modes": [], "all": False, "hide": False, "rows": 1}, **check_look(None))
    if isinstance(v.get("modes"), list):
        modes = [m for m in ACT_MODES if m in v["modes"]]
    else:
        off = v.get("off") if isinstance(v.get("off"), list) else []
        by = {}
        for n, nd in nets.items():
            if isinstance(nd, dict):
                for m in act_modes(n, nd):
                    by.setdefault(m, []).append(n)
        modes = [m for m in ACT_MODES if by.get(m) and all(n in off for n in by[m])]
    return dict({"off": act_off_nets(modes, nets)[:MAX_NETWORKS], "modes": modes, "all": v.get("all") is True,
                 "hide": v.get("hide") is True, "rows": act_rows(v)}, **check_look(v))


def settings_set_aside(path):
    kept = "%s.damaged-%s" % (path, time.strftime("%Y%m%d-%H%M%S"))
    try:
        os.replace(path, kept)
    except OSError as e:
        log_event("Settings: could not keep the damaged file: %s" % e, "err")
        return
    log_event("Settings: the damaged file is kept as %s" % kept, "warn")


def load_settings():
    s = default_settings()
    disk = None
    for path in (CONF_PATH, OLD_CONF_PATH):
        try:
            with open(path, "r", encoding="utf-8") as f:
                disk = json.load(f)
            if path != CONF_PATH:
                log_event("Settings: read %s from an older version; Save writes %s" % (path, CONF_PATH), "warn")
        except FileNotFoundError:
            continue
        except Exception as e:
            log_event("Settings: could not read %s (%s); using defaults" % (path, e), "warn")
            settings_set_aside(path)
            return s
        if not isinstance(disk, dict):
            log_event("Settings: %s does not hold settings; using defaults" % path, "warn")
            settings_set_aside(path)
            return s
        break
    if disk is None:
        return s
    nets = disk.get("networks")
    if isinstance(nets, dict):
        for nid, nd in nets.items():
            if not isinstance(nd, dict) or not _good_id(nid):
                continue
            if nd.get("type", "asl3" if nid == "asl3" else "") == "asl3":
                log_event("Settings: the ASL3 feed is gone; %s was dropped" % (nd.get("name") or nid))
                continue
            if nid == "aslkeyed" and nd.get("type", "aslnodes") == "aslnodes":
                log_event("Settings: the AllStar Keyed tab is gone")
                continue
            merged = dict(s["networks"].get(nid, {}))
            base_picks = merged.get("nc_lists")
            merged.update(nd)
            if nd.get("nc_lists") == []:
                merged["nc_lists"] = list(base_picks or [])
            if move_old_default(nid, merged):
                log_event("Settings: %s moved from the old default feed to the %s feed" % (nid, merged["type"]))
            if rename_old_default(nid, merged):
                log_event("Settings: the BrandMeister tab fed by STFU is now named STFU")
            s["networks"][nid] = merged
    extra = len(s["networks"]) - MAX_NETWORKS
    if extra > 0:
        cut = [n for n, nd in reversed(list(s["networks"].items())) if nd.get("auto")][:extra]
        for nid in cut:
            del s["networks"][nid]
        log_event("Settings: %d networks found, at most %d kept; %s dropped (Node Controller adds them again "
                  "while there is room)" % (MAX_NETWORKS + extra, MAX_NETWORKS, ", ".join(cut) or "none"), "warn")
    if isinstance(disk.get("view_open"), bool):
        s["view_open"] = disk["view_open"]
    if isinstance(disk.get("follow"), bool):
        s["follow"] = disk["follow"]
    skip = disk.get("nc_skip")
    if isinstance(skip, list):
        s["nc_skip"] = [x for x in skip if isinstance(x, str) and _good_id(x)][:40]
    if "active" in disk:
        s["active"] = check_active(disk.get("active"), s["networks"])
    if "favs" in disk:
        s["favs"] = check_favs(disk.get("favs"))
    s["feeds"] = check_feeds(disk.get("feeds"))
    if disk.get("feeds_set") is not True:
        s["feeds"].update({k: DEFAULT_FEEDS[k] for k, old in OLD_FEEDS.items() if s["feeds"][k] == old})
    dropped = disk.get("dropped")
    if isinstance(dropped, list):
        s["dropped"] = [x for x in dropped if isinstance(x, str) and x in DEFAULT_NETWORKS]
        for nid in s["dropped"]:
            if not isinstance(nets, dict) or nid not in nets:
                s["networks"].pop(nid, None)
        s["slots"] = [x if x in s["networks"] else next(
            (n for n, d in s["networks"].items() if x in DEFAULT_NETWORKS and n not in s["slots"]
             and d.get("type") == DEFAULT_NETWORKS[x]["type"]), "") for x in s["slots"]]
        if not any(s["slots"]):
            s["slots"] = ([x for x in DEFAULT_SLOTS if x in s["networks"]] + [""] * 4)[:4]
    s["favs_filled"] = disk.get("favs_filled") is True
    s["seeded"] = disk.get("seeded") is True
    more = disk.get("favs_more")
    s["favs_more"] = [m for m in FILL_LATER if isinstance(more, list) and m in more]
    if not s["favs_filled"] and isinstance(disk.get("lh_from"), dict):
        s["lh_from"] = {k: v for k, v in disk["lh_from"].items() if isinstance(k, str) and isinstance(v, str)}
    srv = disk.get("server")
    if isinstance(srv, dict):
        for k in DEFAULT_SERVER:
            if isinstance(srv.get(k), bool):
                s["server"][k] = srv[k]
    s["filter"] = check_filter(disk.get("filter"), s["networks"])
    tidy_all(s)
    return s


def public_settings(s):
    out = _deepcopy(s)
    out.pop("server", None)
    return out


MAX_NETWORKS = 120
FIELD_SPEC = {
    "name": ("text", 24), "type": ("type", None), "enabled": ("bool", None),
    "url": ("url", 300), "tg_names_url": ("url", 300), "path": ("path", 60),
    "join": ("text", 120), "event": ("text", 40), "utc": ("bool", None), "tz": ("tz", 64),
    "nc_lists": ("picks", 20), "fs": ("int", (70, 150)), "reflector": ("text", 64), "favs": ("favs", 200),
}


class SettingsError(Exception):
    pass


def _clean_text(v, n):
    s = "".join(ch for ch in str(v if v is not None else "") if ch >= " " and ch != "\x7f")
    return s.strip()[:n]


_SKIP = object()


def _f_text(k, v, lim, label, old):
    return _clean_text(v, lim)


def _f_bool(k, v, lim, label, old):
    return v is True


def _f_type(k, v, lim, label, old):
    if v not in FEED_CLASSES:
        raise SettingsError("%s: unknown feed type" % label)
    return v


def _f_url(k, v, lim, label, old):
    s = _clean_text(v, lim)
    if s and not (s.startswith("https://") or s.startswith("http://")):
        raise SettingsError("%s: addresses must start with http:// or https://" % label)
    if any(ch in s for ch in " <>\"'`\\"):
        raise SettingsError("%s: the address has characters it cannot have" % label)
    if s and not urllib.parse.urlsplit(s).hostname:
        raise SettingsError("%s: the address has no host name" % label)
    return s


def _f_path(k, v, lim, label, old):
    s = _clean_text(v, lim)
    if s and (not s.startswith("/") or any(ch in s for ch in " ?#<>\"'")):
        raise SettingsError("%s: path must start with / and have no spaces" % label)
    return s


def _f_number(k, v, lim, label, old, whole):
    if v in (None, "") or isinstance(v, bool):
        return old[k] if k in old else _SKIP
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise SettingsError("%s: %s must be a number" % (label, k))
    lo, hi = lim
    if not lo <= x <= hi:
        raise SettingsError("%s: %s must be %s to %s" % (label, k, lo, hi))
    return int(x) if whole else round(x, 1)


def _f_list(k, v, lim, label, old):
    s = _clean_text(v, lim).upper()
    if any(not (ch.isalnum() or ch in ",;* /-") for ch in s):
        raise SettingsError("%s: lists may only hold letters, digits, commas, / - and *" % label)
    return ", ".join(split_list(s))


def _f_picks(k, v, lim, label, old):
    if not isinstance(v, list) or len(v) > lim:
        raise SettingsError("%s: bad Node Controller list choice" % label)
    out = []
    for x in v:
        x = str(x).strip().upper()
        if not x or len(x) > 44 or any(not (ch.isalnum() or ch == "_") for ch in x):
            raise SettingsError("%s: bad Node Controller list choice" % label)
        x = "NET_TGIF" if x == "TGIF" else x
        if x not in out:
            out.append(x)
    return out


def _f_tz(k, v, lim, label, old):
    s = _clean_text(v, lim)
    if s and (any(not (ch.isalnum() or ch in "/_+-") for ch in s) or ".." in s or s.startswith("/")):
        raise SettingsError("%s: time zone must look like America/Chicago" % label)
    return s


FIELD_KINDS = {"text": _f_text, "bool": _f_bool, "type": _f_type, "url": _f_url, "path": _f_path,
               "int": lambda *a: _f_number(*a, whole=True), "num": lambda *a: _f_number(*a, whole=False),
               "list": _f_list, "picks": _f_picks, "tz": _f_tz,
               "favs": lambda k, v, lim, label, old: check_net_favs(v, label)}


def check_network(nid, nd, old):
    if not isinstance(nd, dict):
        raise SettingsError("%s: not an object" % nid)
    out = {}
    label = old.get("name") or nid
    for k, v in nd.items():
        spec = FIELD_SPEC.get(k)
        if not spec:
            continue
        x = FIELD_KINDS[spec[0]](k, v, spec[1], label, old)
        if x is not _SKIP:
            out[k] = x
    if not out.get("name"):
        out["name"] = old.get("name") or nid
    if out.get("type") not in FEED_CLASSES:
        out["type"] = old.get("type") if old.get("type") in FEED_CLASSES else "json"
    return out


def check_settings(new, cur):
    if not isinstance(new, dict):
        raise SettingsError("bad request")
    nets_in = new.get("networks")
    if not isinstance(nets_in, dict) or not nets_in:
        raise SettingsError("no networks given")
    if len(nets_in) > MAX_NETWORKS:
        raise SettingsError("at most %d networks (%d given)" % (MAX_NETWORKS, len(nets_in)))
    feeds = check_feeds(new["feeds"], strict=True) if "feeds" in new else check_feeds(cur.get("feeds"))
    nets = OrderedDict()
    for nid, nd in nets_in.items():
        if not _good_id(nid):
            raise SettingsError("bad network id")
        old = cur["networks"].get(nid) or DEFAULT_NETWORKS.get(nid) or {}
        merged = dict(old)
        merged.update(check_network(nid, nd, old))
        tidy_net(merged, feeds)
        nets[nid] = merged
    dropped = [x for x in (cur.get("dropped") or []) if x in DEFAULT_NETWORKS]
    for nid in DEFAULT_NETWORKS:
        if nid in nets or nid in dropped:
            continue
        if DEFAULT_NETWORKS[nid]["type"] in BOARD_TYPES:
            dropped.append(nid)
            continue
        raise SettingsError("the built-in networks cannot be removed (turn them off instead)")
    dropped = [x for x in dropped if x not in nets]
    slots = new.get("slots")
    if not (isinstance(slots, list) and len(slots) == 4 and all(isinstance(x, str) and (x in nets or x == "")
                                                                 for x in slots)):
        raise SettingsError("the 4 Overview slots must each name a network or be empty")
    if not any(slots):
        raise SettingsError("pick at least one network for the Overview")
    view_open = new.get("view_open", cur.get("view_open", False))
    follow = new.get("follow", cur.get("follow", False))
    if "follow" in new and not isinstance(follow, bool):
        raise SettingsError("All networks: Follow Node Controller must be on or off")
    skip = [x for x in (cur.get("nc_skip") or []) if _good_id(x)]
    if new.get("nc_skip") == []:
        skip = []
    removed = new.get("removed") if isinstance(new.get("removed"), list) else []
    for nid, od in cur["networks"].items():
        if nid in nets or not od.get("nc_group"):
            continue
        if nid in removed:
            if od["nc_group"] not in skip:
                skip.append(od["nc_group"])
        elif len(nets) < MAX_NETWORKS:
            nets[nid] = _deepcopy(od)
    for nid, nd in nets.items():
        od = cur["networks"].get(nid) or {}
        if od.get("auto") and any(od.get(k) != nd.get(k) for k in nd if k not in ("tgs", "auto", "nc_group")):
            nd["auto"] = False
    active = check_active(new["active"] if "active" in new else cur.get("active"), nets)
    favs = check_favs(new["favs"] if "favs" in new else cur.get("favs"))
    out = {"slots": list(slots), "networks": nets, "view_open": view_open is True, "nc_skip": skip[:40],
           "active": active, "favs": favs, "feeds": feeds, "server": dict(cur.get("server") or DEFAULT_SERVER),
           "favs_filled": cur.get("favs_filled") is True, "seeded": cur.get("seeded") is True,
           "favs_more": [m for m in FILL_LATER if m in (cur.get("favs_more") or [])], "dropped": dropped,
           "follow": follow is True, "feeds_set": True,
           "filter": check_filter(new["filter"], nets, strict=True) if "filter" in new else check_filter(cur.get("filter"), nets)}
    if not out["favs_filled"] and cur.get("lh_from"):
        out["lh_from"] = dict(cur["lh_from"])
    return out


def reset_settings(cur):
    s = default_settings()
    s["server"] = dict(cur.get("server") or DEFAULT_SERVER)
    s["favs"] = check_favs(cur.get("favs"))
    s["feeds"] = check_feeds(cur.get("feeds"))
    s["follow"] = cur.get("follow") is True
    nc_fill(s)
    s["filter"] = check_filter(cur.get("filter"), s["networks"])
    return s


def write_settings(s):
    body = json.dumps(s, indent=2, sort_keys=True) + "\n"
    os.makedirs(CONFIG_DIR, exist_ok=True)
    return atomic_write(CONF_PATH, body, mode=0o600, skip_same=True)


SETTINGS_LOCK = threading.Lock()


def apply_settings(new):
    with HUB.lock:
        old = HUB.settings
        HUB.settings = new
        for nid, nd in new["networks"].items():
            od = old["networks"].get(nid, {})
            store = HUB.rows.get(nid)
            if any(od.get(k) != nd.get(k) for k in ("type", "url", "path", "event", "join", "node")):
                HUB.rows.pop(nid, None)
                HUB.last.pop(nid, None)
                HUB.active.drop(lambda n: n == nid)
                continue
            last = HUB.last.get(nid)
            if last and any(od.get(k) != nd.get(k) for k in ("tgs", "favs")):
                for k in [k for k, r in last.items() if not HUB._passes(nid, r)]:
                    del last[k]
            if store and any(od.get(k) != nd.get(k) for k in ("tgs", "favs", "keep")):
                for k in [k for k, r in store.items() if not HUB._passes(nid, r)]:
                    del store[k]
                keep = HUB._keep(nid)
                while len(store) > keep:
                    store.popitem(last=False)
        for nid in list(HUB.rows):
            if nid not in new["networks"]:
                HUB.rows.pop(nid, None)
        for nid in list(HUB.last):
            if nid not in new["networks"]:
                HUB.last.pop(nid, None)
        HUB.active.drop(lambda n: n not in new["networks"])
        for nid in list(HUB.air):
            nd, od = new["networks"].get(nid), old["networks"].get(nid, {})
            if not nd or not HUB.wants_air(nid) or any(od.get(k) != nd.get(k) for k in ("type", "url", "tgs")):
                HUB.air.pop(nid, None)
        for nid in list(HUB.status):
            if nid not in new["networks"]:
                HUB.status.pop(nid, None)
        for nid in new["networks"]:
            HUB.status.setdefault(nid, {"state": "off", "msg": "", "since": 0})
    start_feeds()
    HUB.broadcast({"e": "cfg"})


def change_settings(change):
    try:
        with SETTINGS_LOCK:
            with HUB.lock:
                cur = _deepcopy(HUB.settings)
            new = change(cur)
            nc_fill(new)
            wrote = write_settings(new)
            HUB.forget(new)
            apply_settings(new)
        return 200, {"ok": True, "saved": wrote}
    except SettingsError as e:
        return 400, {"ok": False, "error": str(e)}
    except OSError as e:
        log_event("Settings: write failed: %s" % e, "err")
        return 500, {"ok": False, "error": "Could not write the settings file."}


def settings_info():
    fav = fav_nc()
    items = fav_items(NC_CONF) or []
    with HUB.lock:
        cur = _deepcopy(HUB.settings)
    nets = cur.get("networks", {})
    offer = {nid: nc_offer(nid, nd, items, fav) for nid, nd in nets.items()} if fav else {}
    return {"ok": True, "types": sorted(FEED_CLASSES), "defaults": list(DEFAULT_NETWORKS), "feeds_spec": FEEDS_SPEC,
            "max_networks": MAX_NETWORKS, "removable": [x for x in DEFAULT_NETWORKS
                                                        if DEFAULT_NETWORKS[x]["type"] in BOARD_TYPES],
            "nc_favs": offer, "auto_links": auto_links(nets), "fav_max": NET_FAV_MAX, "links_max": FAV_LINKS_MAX,
            "nc": {"found": fav is not None, "lists": nc_choices(fav)}}


def split_list(text):
    return [x.strip().upper() for x in str(text or "").replace(";", ",").split(",") if x.strip()]


def _good_id(nid):
    return isinstance(nid, str) and 1 <= len(nid) <= 24 and all(ch.isalnum() or ch in "_-" for ch in nid)


def kerchunk(row):
    d = row.get("dur")
    return not row.get("live") and isinstance(d, (int, float)) and d < KERCHUNK_SEC


class ActiveFeed:
    def __init__(self):
        self.items = {}
        self.prev = {}

    def drop(self, gone):
        for fk in [fk for fk, (n, r) in self.items.items() if gone(n)]:
            del self.items[fk]
            self.prev.pop(fk, None)

    def put(self, nid, row):
        call = str(row.get("call") or "").strip().upper()
        if not call or not row.get("t") or row.get("wait"):
            return None
        fk = "|".join((nid, call, str(row.get("tg", "")).upper(), str(row.get("mod") or "")))
        cur = self.items.get(fk)
        if kerchunk(row):
            if cur is None or cur[1].get("k") != row.get("k"):
                return None
            prev = self.prev.pop(fk, None)
            if prev is None:
                del self.items[fk]
                return {"e": "fd", "n": nid, "f": fk, "r": None}
            self.items[fk] = prev
            return {"e": "fd", "n": nid, "f": fk, "r": dict(prev[1])}
        if cur is not None:
            old = cur[1]
            if old.get("k") != row.get("k") and (row.get("t") or 0) < (old.get("t") or 0):
                return None
            if all(old.get(f) == row.get(f) for f in ("k", "t", "live", "dur", "name", "tgname")):
                return None
        if cur is not None and cur[1].get("k") != row.get("k"):
            self.prev[fk] = cur
        self.items[fk] = (nid, dict(row))
        while len(self.items) > FEED_MAX:
            self._evict()
        if fk not in self.items:
            return None
        return {"e": "fd", "n": nid, "f": fk, "r": dict(row)}

    def _evict(self):
        count = {}
        for n, r in self.items.values():
            count[n] = count.get(n, 0) + 1
        pool = [fk for fk, (n, r) in self.items.items() if count[n] > FEED_MIN] or list(self.items)
        fk = min(pool, key=lambda x: self.items[x][1].get("t") or 0)
        del self.items[fk]
        self.prev.pop(fk, None)

    def list(self):
        return [{"n": n, "f": fk, "r": dict(r)} for fk, (n, r) in
                sorted(self.items.items(), key=lambda x: x[1][1].get("t") or 0, reverse=True)]

    def sweep(self, now, seen=None):
        seen = seen or {}
        out = []
        for fk, (nid, r) in list(self.items.items()):
            if r.get("live") and now - max(r.get("t", now), seen.get((nid, r.get("k")), 0)) > LIVE_SWEEP_SEC:
                r["live"] = False
                out.append({"e": "fd", "n": nid, "f": fk, "r": dict(r)})
        return out


CALLERS_ASK_SEC = 45
CALLERS_STEP_SEC = 3
CALLERS_KEEP = 200
CALLERS_NODES = 50


class Callers:
    def __init__(self):
        self.lock = threading.Lock()
        self.rows = OrderedDict()
        self.want = {}
        self.nodes = frozenset()
        self.until = -1e9
        self.asked = threading.Event()

    def on(self, now=None):
        return (time.monotonic() if now is None else now) < self.until

    def ask(self, nodes, now=None):
        nodes = nodes if isinstance(nodes, list) else []
        nodes = frozenset(n for n in nodes[:CALLERS_NODES] if isinstance(n, str) and n.isdigit() and len(n) <= 7)
        was = self.on(now)
        self.until = (time.monotonic() if now is None else now) + CALLERS_ASK_SEC
        if not was or nodes != self.nodes:
            self.nodes = nodes
            self.asked.set()

    def set_want(self, want):
        with self.lock:
            changed, self.want = want != self.want, want
        return changed

    def nets(self):
        with self.lock:
            return set(self.want)

    def feed(self, nid, nd, shown):
        with self.lock:
            nodes = self.want.get(nid)
        if not nodes or nd.get("type") != "aslnodes":
            return nd
        return dict(nd, poll=ASL_KEYED_EVERY, tgs=nd.get("tgs") if shown else ", ".join(sorted(nodes)))

    def note(self, nid, row):
        call, tg = str(row.get("call") or "").strip().upper(), str(row.get("tg", "")).strip().upper()
        with self.lock:
            if not call or not row.get("t") or row.get("wait") or tg not in self.want.get(nid, ()):
                return
            key = (nid, row.get("k"))
            old = self.rows.get(key, {})
            live, dur = bool(row.get("live")), row.get("dur")
            end = row["t"] + dur if dur is not None else 0 if live else old.get("end") or (time.time() if old else row["t"])
            self.rows[key] = {"n": nid, "tg": tg, "call": call, "name": str(row.get("name") or "") or old.get("name", ""),
                              "start": row["t"], "end": 0 if live else end, "src": str(row.get("src") or "")}
            while len(self.rows) > CALLERS_KEEP:
                self.rows.popitem(last=False)

    def since(self, when):
        with self.lock:
            return [dict(r) for r in self.rows.values() if (r["end"] or r["start"] + LIVE_SWEEP_SEC) >= when]


class Readers(Callers):
    def feed(self, nid, nd, shown):
        with HUB.lock:
            settings, names = HUB.settings, HUB.tgnames.get(nid) or {}
        return super().feed(nid, filter_tgs(settings, names, nid, nd) if shown else nd, shown)


CALLERS = Readers()
LINGER_SEC = 900
LINGER_TYPES = ("bm", "tgif")


class Hub:
    def __init__(self):
        self.lock = threading.RLock()
        self.rows = {}
        self.air = {}
        self.last = {}
        self.active = ActiveFeed()
        self.seen = {}
        self.status = {}
        self.boards = {}
        self.tgnames = {}
        self.clients = []
        self.views = {}
        self.leaving = {}
        self.lately = {}
        self.settings = default_settings()

    def _keep(self, nid):
        try:
            return max(5, min(1000, int(self.settings["networks"][nid].get("keep", 10))))
        except Exception:
            return 200

    def _passes(self, nid, row):
        nd = self.settings["networks"].get(nid, {})
        if nd.get("type") in BOARD_TYPES or nd.get("type") == "aslnodes":
            return True
        return str(row.get("tg", "")).strip().upper() in split_list(own_tgs(nd))

    def wants_air(self, nid):
        only = filter_nets(self.settings)
        if only is not None:
            return nid in only
        act = self.settings.get("active") or {}
        return act.get("all") is True and nid not in (act.get("off") or [])

    def ingest_air(self, nid, row):
        if filter_nets(self.settings) is not None and not filter_hit(self.settings, nid, row):
            return None
        air = self.air.setdefault(nid, OrderedDict())
        old = air.get(row["k"])
        if old is not None:
            if all(old.get(f) == row.get(f) for f in ("dur", "live", "name", "tgname")):
                return None
            old.update({f: row[f] for f in ("dur", "live", "name", "tgname", "via") if row.get(f) not in (None, "")})
            old["live"] = bool(row.get("live"))
            return dict(old)
        air[row["k"]] = dict(row)
        while len(air) > AIR_KEEP:
            air.popitem(last=False)
        return dict(row)

    def ingest(self, nid, row):
        CALLERS.note(nid, row)
        if not row.get("tgname"):
            n = self.tgnames.get(nid, {}).get(str(row.get("tg", "")))
            if n:
                row["tgname"] = n
        with self.lock:
            store = self.rows.setdefault(nid, OrderedDict())
            key = row["k"]
            self._mark(nid, row)
            if key not in store and (key in self.air.get(nid, {}) or not self._passes(nid, row)):
                out = self.ingest_air(nid, row) if self.wants_air(nid) else None
                if out is None:
                    return
                fd = self.active.put(nid, out)
                self.broadcast({"e": "air", "n": nid, "r": out})
                if fd:
                    self.broadcast(fd)
                return
            if key in store:
                old = store[key]
                changed = False
                for f in ("dur", "live", "name", "tgname", "via"):
                    v = row.get(f)
                    if v not in (None, "") and old.get(f) != v:
                        old[f] = v
                        changed = True
                if changed:
                    fd = self.active.put(nid, old)
                    self.broadcast({"e": "upd", "n": nid, "r": dict(old)})
                    if fd:
                        self.broadcast(fd)
                return
            if not self._passes(nid, row):
                return
            keep = self._keep(nid)
            if len(store) >= keep and (row.get("t") or 0) < min((r.get("t") or 0) for r in store.values()):
                return
            store[key] = row
            tg = str(row.get("tg", "")).upper()
            if tg:
                self.last.setdefault(nid, {})[tg] = row
            while len(store) > keep:
                store.popitem(last=False)
            out = dict(row)
            fd = self.active.put(nid, row)
        self.broadcast({"e": "add", "n": nid, "r": out})
        if fd:
            self.broadcast(fd)

    def ingest_many(self, nid, rows):
        for r in sorted(rows, key=lambda r: r.get("t", 0)):
            self.ingest(nid, r)

    def row(self, nid, key):
        with self.lock:
            r = self.rows.get(nid, {}).get(key)
            return dict(r) if r is not None else None

    def _mark(self, nid, row):
        if row.get("live"):
            self.seen[(nid, row.get("k"))] = time.time()
        else:
            self.seen.pop((nid, row.get("k")), None)

    def _stale(self, nid, r, now):
        return now - max(r.get("t", now), self.seen.get((nid, r.get("k")), 0)) > LIVE_SWEEP_SEC

    def sweep_live(self):
        now = time.time()
        stale = []
        with self.lock:
            for nid in set(self.rows) | set(self.last):
                seen = set()
                for r in list(self.rows.get(nid, {}).values()) + list(self.last.get(nid, {}).values()):
                    if id(r) in seen:
                        continue
                    seen.add(id(r))
                    if r.get("live") and self._stale(nid, r, now):
                        r["live"] = False
                        stale.append(("upd", nid, dict(r)))
            for nid, air in self.air.items():
                for r in air.values():
                    if r.get("live") and self._stale(nid, r, now):
                        r["live"] = False
                        stale.append(("air", nid, dict(r)))
            fds = [fd for fd in (self.active.put(nid, r) for _, nid, r in stale) if fd]
            fds += self.active.sweep(now, self.seen)
            for sk in [sk for sk, t in self.seen.items() if now - t > LIVE_SWEEP_SEC]:
                del self.seen[sk]
        for ev, nid, r in stale:
            self.broadcast({"e": ev, "n": nid, "r": r})
        for fd in fds:
            self.broadcast(fd)

    def set_status(self, nid, state, msg=""):
        with self.lock:
            cur = self.status.get(nid)
            if cur and cur["state"] == state and cur["msg"] == msg:
                return
            now = int(time.time())
            self.status[nid] = {"state": state, "msg": msg, "since": now}
            if state in ("error", "connecting"):
                self.status[nid]["down"] = (cur or {}).get("down") or now
            st = dict(self.status[nid])
        self.broadcast({"e": "st", "n": nid, "s": st})

    def set_board(self, nid, rows):
        for r in rows:
            CALLERS.note(nid, r)
        with self.lock:
            for r in rows:
                if r.get("live"):
                    self.seen[(nid, r.get("k"))] = time.time()
            if self.boards.get(nid) == rows:
                return
            self.boards[nid] = [dict(r) for r in rows]
            fds = [fd for fd in (self.active.put(nid, r) for r in rows) if fd]
        self.broadcast({"e": "bd", "n": nid, "rows": rows})
        for fd in fds:
            self.broadcast(fd)

    def snapshot(self):
        with self.lock:
            nets = {}
            for nid in self.settings["networks"]:
                nets[nid] = {
                    "rows": [dict(r) for r in self.boards[nid]] if nid in self.boards else
                    [dict(r) for r in list(self.rows.get(nid, {}).values())[::-1]],
                    "air": [dict(r) for r in list(self.air.get(nid, {}).values())[::-1]],
                    "last": [] if nid in self.boards else [dict(r) for r in self.last.get(nid, {}).values()],
                    "status": dict(self.status.get(nid, {"state": "off", "msg": "", "since": 0})),
                }
            feed = [dict(x, m=1) if filter_hit(self.settings, x["n"], x["r"]) else x for x in self.active.list()]
            return {"version": VERSION, "settings": public_settings(self.settings), "nets": nets, "feed": feed}

    def forget(self, new):
        with self.lock:
            if (new.get("filter") or {}) == (self.settings.get("filter") or {}):
                return
            whole = (new.get("active") or {}).get("all") is True
            for fk, (nid, r) in list(self.active.items.items()):
                if not whole and not self._passes(nid, r) and not filter_hit(new, nid, r):
                    del self.active.items[fk]
                    self.active.prev.pop(fk, None)

    def _lingers(self):
        feeds, only = self.settings.get("feeds") or {}, filter_nets(self.settings)
        if feeds.get("low") or feeds.get("pause") is False:
            return set()
        return {nid for nid, nd in self.settings["networks"].items() if nd.get("enabled") and
                nd.get("type") in LINGER_TYPES and (nd.get("favs") if only is None else nid in only)}

    def _left(self, view):
        want, until = view_wants(self.settings, view), time.monotonic() + LINGER_SEC
        self.lately.update({nid: until for nid in self._lingers() if want is None or nid in want})

    def lapsed(self):
        with self.lock:
            gone = [nid for nid, until in self.lately.items() if until <= time.monotonic()]
            for nid in gone:
                del self.lately[nid]
            return bool(gone)

    def add_client(self, view=None):
        q = queue.Queue(maxsize=SSE_QUEUE_MAX)
        q.sid = secrets.token_hex(8)
        with self.lock:
            self.clients.append(q)
            self.views[q.sid] = view
        return q

    def drop_client(self, q):
        with self.lock:
            if q in self.clients:
                self.clients.remove(q)
            sid = getattr(q, "sid", None)
            if sid in self.views:
                self._left(self.views[sid])
                self.leaving[sid] = (self.views.pop(sid), time.monotonic() + VIEW_GRACE_SEC)

    def set_view(self, sid, view):
        with self.lock:
            if sid not in self.views:
                return None
            if self.views[sid] == view:
                return False
            self._left(self.views[sid])
            self.views[sid] = view
            return True

    def demand(self):
        with self.lock:
            now = time.monotonic()
            for sid in [k for k, (_, until) in self.leaving.items() if until <= now]:
                del self.leaving[sid]
            views = list(self.views.values()) + [v for v, _ in self.leaving.values()]
            want = view_demand(self.settings, views)
            return want if want is None else want | {nid for nid in self._lingers() if self.lately.get(nid, 0) > now}

    def close_clients(self):
        with self.lock:
            clients = list(self.clients)
        for q in clients:
            self.drop_client(q)
            try:
                q.put_nowait(None)
            except queue.Full:
                pass

    def broadcast(self, msg):
        if msg["e"] == "fd" and msg["r"] and filter_hit(self.settings, msg["n"], msg["r"]):
            msg = dict(msg, m=1)
        data = json.dumps(msg, separators=(",", ":"))
        with self.lock:
            clients = list(self.clients)
        for q in clients:
            try:
                q.put_nowait(data)
            except queue.Full:
                self.drop_client(q)
                try:
                    q.get_nowait()
                    q.put_nowait(None)
                except (queue.Empty, queue.Full):
                    pass


HUB = Hub()


def unzip_body(raw, limit):
    z = zlib.decompressobj(16 + zlib.MAX_WBITS)
    out = z.decompress(raw, limit)
    if len(out) < limit and not z.unconsumed_tail:
        out += z.flush()
    return out[:limit]


def http_get_text(url, accept, timeout=15, limit=4 * 1024 * 1024):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        charset = r.headers.get_content_charset() or "utf-8"
        raw = r.read(limit)
        if (r.headers.get("Content-Encoding") or "").strip().lower() == "gzip":
            raw = unzip_body(raw, limit)
    try:
        return raw.decode(charset, "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


def http_get_json(url, timeout=20):
    return json.loads(http_get_text(url, "application/json", timeout))


class WSClosed(Exception):
    pass


class WSClient:
    GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

    def __init__(self, url, timeout=30):
        self.url = url
        self.timeout = timeout
        self.sock = None
        self.buf = b""
        self.send_lock = threading.Lock()

    def connect(self):
        u = urllib.parse.urlsplit(self.url)
        secure = u.scheme in ("wss", "https")
        host = u.hostname
        port = u.port or (443 if secure else 80)
        path = (u.path or "/") + ("?" + u.query if u.query else "")
        raw = socket.create_connection((host, port), timeout=self.timeout)
        if secure:
            raw = ssl.create_default_context().wrap_socket(raw, server_hostname=host)
        self.sock = raw
        key = base64.b64encode(os.urandom(16)).decode()
        req = ("GET %s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n"
               "Origin: https://%s\r\nUser-Agent: %s\r\n\r\n") % (path, host, key, host, USER_AGENT)
        self.sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise WSClosed("closed during handshake")
            head += chunk
            if len(head) > 65536:
                raise WSClosed("handshake too large")
        head, _, rest = head.partition(b"\r\n\r\n")
        self.buf = rest
        lines = head.decode("latin-1").split("\r\n")
        if " 101 " not in lines[0] + " ":
            raise WSClosed("handshake refused: " + lines[0][:80])
        hdrs = {}
        for ln in lines[1:]:
            k, _, v = ln.partition(":")
            hdrs[k.strip().lower()] = v.strip()
        want = base64.b64encode(hashlib.sha1((key + self.GUID).encode()).digest()).decode()
        if hdrs.get("sec-websocket-accept") != want:
            raise WSClosed("bad handshake accept")

    def _exact(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(max(4096, n - len(self.buf)))
            if not chunk:
                raise WSClosed("connection closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _frame(self, op, data):
        hdr = bytearray([0x80 | op])
        n = len(data)
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr += n.to_bytes(2, "big")
        else:
            hdr.append(0x80 | 127)
            hdr += n.to_bytes(8, "big")
        mask = os.urandom(4)
        hdr += mask
        body = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        with self.send_lock:
            self.sock.sendall(bytes(hdr) + body)

    def send_text(self, text):
        self._frame(0x1, text.encode("utf-8"))

    def recv_text(self):
        return self.recv_message()[1].decode("utf-8", "replace")

    def recv_message(self):
        parts = []
        first = None
        size = 0
        while True:
            b1, b2 = self._exact(2)
            fin, op = b1 & 0x80, b1 & 0x0F
            n = b2 & 0x7F
            if n == 126:
                n = int.from_bytes(self._exact(2), "big")
            elif n == 127:
                n = int.from_bytes(self._exact(8), "big")
            size += n
            if size > 8 * 1024 * 1024:
                raise WSClosed("message too large")
            mask = self._exact(4) if b2 & 0x80 else None
            data = self._exact(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if op == 0x9:
                self._frame(0xA, data)
                size -= n
                continue
            if op == 0xA:
                size -= n
                continue
            if op == 0x8:
                raise WSClosed("server closed")
            if op in (0x1, 0x2, 0x0):
                if first is None:
                    first = op
                parts.append(data)
                if fin:
                    return first, b"".join(parts)

    def abort(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except (OSError, AttributeError):
            pass

    def close(self):
        try:
            self._frame(0x8, b"")
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


class Feed(threading.Thread):
    def __init__(self, nid, nd):
        super().__init__(daemon=True, name="feed-" + nid)
        self.nid = nid
        self.nd = nd
        self.stopping = threading.Event()
        self.fails = 0
        self.conn = None

    def stop(self):
        self.stopping.set()
        conn = self.conn
        if conn is not None:
            try:
                conn.abort() if hasattr(conn, "abort") else conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def status(self, state, msg=""):
        if not self.stopping.is_set():
            HUB.set_status(self.nid, state, msg)

    def emit(self, row):
        if not self.stopping.is_set():
            HUB.ingest(self.nid, row)

    def emit_many(self, rows):
        if not self.stopping.is_set():
            HUB.ingest_many(self.nid, rows)

    def retry_wait(self):
        self.fails += 1
        self.stopping.wait(min(120, 10 * 2 ** min(6, max(0, self.fails - 1))))


def _int(v, default=0):
    try:
        return int(float(v))
    except Exception:
        return default


def _ct(p):
    ct = p.get("CallTypes")
    if isinstance(ct, list):
        return [str(x).lower() for x in ct]
    if isinstance(ct, str):
        return [ct.lower()]
    return []


def bm_row(p):
    ct = _ct(p)
    if any(k in t for t in ct for k in ("data", "text", "sms", "message")):
        return None
    if ct and "group" not in ct:
        return None
    if not ct and _int(p.get("DataCount")) > 0:
        return None
    sid = p.get("SourceID")
    tg = p.get("DestinationID")
    if tg in (None, "") or not _int(tg):
        return None
    start = _int(p.get("Start")) or int(time.time())
    stop = _int(p.get("Stop"))
    call = str(p.get("SourceCall") or "").strip()
    if not call and p.get("TalkerAlias"):
        call = (str(p["TalkerAlias"]).split() or [""])[0]
    if not call:
        call = str(sid or "?")
    live = not stop and p.get("Event") != "Session-Stop"
    return {
        "k": "%s:%s:%s" % (sid, tg, start),
        "t": start,
        "call": call.upper()[:16],
        "name": str(p.get("SourceName") or "").strip()[:40],
        "id": _int(sid) or None,
        "tg": str(_int(tg)),
        "tgname": str(p.get("DestinationName") or "").strip()[:60],
        "dur": (stop - start) if stop and stop >= start else None,
        "via": str(p.get("LinkCall") or p.get("LinkName") or "").strip()[:24],
        "live": bool(live),
    }


def decode_payload(msg):
    if isinstance(msg, (list, tuple)) and msg:
        msg = msg[0]
    payload = msg.get("payload", msg) if isinstance(msg, dict) else msg
    if isinstance(payload, (bytes, bytearray)):
        payload = payload.decode("utf-8", "replace")
    if isinstance(payload, str):
        payload = json.loads(payload)
    return payload if isinstance(payload, dict) else None


class SocketIOFeed(Feed):
    EIO = 4

    def ws_url(self):
        base = self.nd.get("url", "").rstrip("/")
        u = urllib.parse.urlsplit(base)
        scheme = "wss" if u.scheme in ("https", "wss") else "ws"
        path = (self.nd.get("path") or "/socket.io").rstrip("/") + "/"
        return "%s://%s%s?EIO=%d&transport=websocket" % (scheme, u.netloc, path, self.EIO)

    def rooms(self):
        if self.nd.get("type") != "bm":
            return [x.strip() for x in str(self.nd.get("join") or "").split(",") if x.strip()]
        tgs = [t for t in split_list(self.nd.get("tgs")) if t.isdigit()]
        if tgs:
            return ["dst_" + t for t in tgs]
        return [self.nd.get("join") or "everything"]

    def to_row(self, p):
        if self.nd.get("type") == "bm" or "DestinationID" in p:
            return bm_row(p)
        return generic_row(p, self.nd.get("utc", True))

    def run(self):
        if not self.nd.get("url"):
            self.status("setup", "Feed address needed - set it in Settings")
            return
        while not self.stopping.is_set():
            ws = None
            try:
                self.status("connecting", "Connecting")
                ws = WSClient(self.ws_url(), timeout=20)
                self.conn = ws
                ws.connect()
                opened = ws.recv_text()
                if not opened.startswith("0"):
                    raise WSClosed("unexpected open packet")
                info = json.loads(opened[1:] or "{}")
                ping_every = (_int(info.get("pingInterval"), 25000) + _int(info.get("pingTimeout"), 20000)) / 1000.0
                ws.sock.settimeout(ping_every + 10)
                self.opened(ws, info)
                self.session(ws)
            except Exception as e:
                if self.stopping.is_set():
                    break
                self.status("error", "Retrying: " + friendly(e))
                log("%s: %s", self.nid, e)
            finally:
                self.conn = None
                if ws:
                    ws.close()
            if not self.stopping.is_set():
                self.retry_wait()

    def opened(self, ws, info):
        ws.send_text("40")

    def session(self, ws):
        history = []
        in_history = False
        while not self.stopping.is_set():
            msg = ws.recv_text()
            if msg == "2":
                ws.send_text("3")
                continue
            if msg.startswith("40"):
                self.fails = 0
                self.status("live", "Live")
                for room in self.rooms():
                    ws.send_text("42" + json.dumps(["join", room]))
                amount = _int(self.nd.get("history"), 0) if self.nd.get("type") == "bm" else 0
                if amount > 0:
                    in_history = True
                    ws.send_text("42" + json.dumps(["searchHouse", {"query": None, "amount": min(amount, 500)}]))
                continue
            if msg.startswith("41"):
                raise WSClosed("server disconnected")
            if msg.startswith("44"):
                raise WSClosed("server refused: " + msg[2:120])
            if not msg.startswith("42"):
                continue
            try:
                ev = json.loads(msg[2:])
            except ValueError:
                continue
            if not isinstance(ev, list) or not ev:
                continue
            name, data = ev[0], (ev[1] if len(ev) > 1 else None)
            if name == "searchHouseComplete":
                self.emit_many([r for r in (bm_row(p) for p in history) if r])
                history = []
                in_history = False
                continue
            if name != (self.nd.get("event") or "mqtt"):
                continue
            try:
                p = decode_payload(data)
            except Exception:
                continue
            if not p:
                continue
            if isinstance(data, dict) and data.get("topic") == "LH-Startup":
                if in_history and len(history) < 600:
                    history.append(p)
                continue
            row = self.to_row(p)
            if row:
                self.emit(row)


def no_unknown(name):
    return "" if name.lower() == "unknown" else name


def tgif_row(p, now=None):
    if not isinstance(p, dict):
        return None
    tg = _int(p.get("talkgroup"))
    sid = _int(p.get("streamid"), -1)
    if tg <= 0 or sid < 0:
        return None
    rid = _int(p.get("radio_id")) or None
    call = " ".join(str(p.get("callsign") or "").split()).upper()[:16] or str(rid or "?")
    t = parse_time(p.get("timestamp"), True) or int(now or time.time())
    return {
        "k": "tgif:%d:%s:%d" % (sid, rid or call, t),
        "t": t,
        "call": call,
        "name": no_unknown(" ".join(str(p.get("shortname") or p.get("name") or "").split()))[:40],
        "id": rid,
        "tg": str(tg),
        "tgname": " ".join(str(p.get("talkgroup_name") or "").split())[:60],
        "dur": None,
        "via": " ".join(str(p.get("rptcallsign") or "").split()).upper()[:24],
        "live": True,
    }


class TgifFeed(SocketIOFeed):
    EIO = 3
    MAX_STREAMS = 200

    def opened(self, ws, info):
        every = max(5.0, _int(info.get("pingInterval"), 25000) / 1000.0)
        threading.Thread(target=self.pinger, args=(ws, every), daemon=True, name="ping-" + self.nid).start()

    def pinger(self, ws, every):
        while not self.stopping.wait(every):
            if self.conn is not ws:
                return
            try:
                ws.send_text("2")
            except Exception:
                ws.abort()
                return

    def end_stream(self, sid, t):
        row = self.streams.pop(sid, None)
        if row is None:
            return
        row = dict(row)
        row["live"] = False
        row["dur"] = max(0, min(86400, t - row["t"]))
        self.emit(row)

    def on_record(self, p):
        if not isinstance(p, dict):
            return
        sid = _int(p.get("streamid"), -1)
        if sid < 0:
            return
        if _int(p.get("repeater_id")) == 0:
            self.end_stream(sid, parse_time(p.get("timestamp"), True) or int(time.time()))
            return
        row = tgif_row(p)
        if row is None:
            return
        cur = self.streams.get(sid)
        if cur is not None and (cur["id"], cur["call"]) != (row["id"], row["call"]):
            self.end_stream(sid, row["t"])
            cur = None
        if cur is None:
            if abs(row["t"] - time.time()) > 600:
                row["t"] = int(time.time())
                row["k"] = row["k"].rsplit(":", 1)[0] + ":%d" % row["t"]
            self.streams[sid] = row
            while len(self.streams) > self.MAX_STREAMS:
                self.streams.pop(next(iter(self.streams)))
        else:
            row["t"], row["k"] = cur["t"], cur["k"]
        self.emit(dict(row))

    def session(self, ws):
        self.streams = OrderedDict()
        while not self.stopping.is_set():
            msg = ws.recv_text()
            if msg == "2":
                ws.send_text("3")
                continue
            if msg.startswith("40"):
                self.status("connecting", "Signing in")
                ws.send_text("42" + json.dumps(["handshake", ""]))
                continue
            if msg.startswith("41"):
                raise WSClosed("server disconnected")
            if msg.startswith("44"):
                raise WSClosed("server refused: " + msg[2:120])
            if not msg.startswith("42"):
                continue
            try:
                ev = json.loads(msg[2:])
            except ValueError:
                continue
            if not isinstance(ev, list) or not ev:
                continue
            name, data = ev[0], (ev[1] if len(ev) > 1 else None)
            if name == "status":
                if data != 200:
                    raise WSClosed("TGIF did not let us in (status %s)" % str(data)[:20])
                self.fails = 0
                self.status("live", "Live")
                if _int(self.nd.get("history"), 10) > 0:
                    ws.send_text("42" + json.dumps(["cli-state", {"scope": "*", "page": "lastheard",
                                                                  "action": "lh-backlog"}]))
            elif name == "lastheard_backlog" and isinstance(data, list):
                amount = max(0, min(500, _int(self.nd.get("history"), 10)))
                rows = []
                for p in data[-amount:] if amount else []:
                    if isinstance(p, dict) and _int(p.get("repeater_id")) != 0:
                        r = tgif_row(p)
                        if r:
                            r["live"] = False
                            rows.append(r)
                self.emit_many(rows)
            elif name == "lastheard":
                self.on_record(data)


CALL_KEYS = ("sourcecall", "callsign", "call", "src_call", "source_call", "csign", "src_callsign", "user")
TG_KEYS = ("destinationid", "talkgroup", "tg", "tgid", "tg_id", "dst", "dst_id", "destination", "dest", "group")
TIME_KEYS = ("start", "timestamp", "time", "ts", "started", "start_time", "date", "datetime", "created_at",
             "last_heard", "lastheard", "heard")
NAME_KEYS = ("sourcename", "name", "fname", "first_name", "firstname", "src_name")
ID_KEYS = ("sourceid", "dmrid", "dmr_id", "src_id", "radio_id", "radioid", "source_id", "subscriber_id", "rid")
DUR_KEYS = ("duration", "dur", "tx_time", "txtime", "length", "seconds", "tx")
STOP_KEYS = ("stop", "end", "stop_time", "end_time")
VIA_KEYS = ("linkcall", "via", "repeater", "hotspot", "source_peer", "peer", "linkname", "rptr", "client")
TGNAME_KEYS = ("destinationname", "tg_name", "talkgroup_name", "tgname", "tg_label")
LIST_KEYS = ("data", "rows", "lastheard", "last_heard", "results", "items", "calls", "records",
             "aadata", "list", "entries", "activity")


def _strip_tags(v):
    out, depth = [], 0
    for ch in str(v):
        if ch == "<":
            depth += 1
        elif ch == ">" and depth:
            depth -= 1
        elif not depth:
            out.append(ch)
    return "".join(out).strip()


def _first_digits(s):
    out = ""
    for ch in str(s):
        if ch.isdigit():
            out += ch
        elif out:
            break
    return out


def _pick(low, keys):
    for k in keys:
        v = low.get(k)
        if v not in (None, ""):
            return v
    return None


def parse_time(v, utc=True):
    if v in (None, "") or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)) or (isinstance(v, str) and v.strip().replace(".", "", 1).isdigit()):
        x = float(v)
        if x > 1e12:
            x /= 1000.0
        return int(x) if 1e9 <= x <= 4e9 else None
    s = _strip_tags(v).replace("/", "-").strip()
    hm = s.split(":")
    if 2 <= len(hm) <= 3 and all(x.isdigit() and len(x) <= 2 for x in hm):
        h, m = int(hm[0]), int(hm[1])
        sec = int(hm[2]) if len(hm) == 3 else 0
        if h > 23 or m > 59 or sec > 59:
            return None
        now = _dt.datetime.now(_dt.timezone.utc if utc else None)
        d = now.replace(hour=h, minute=m, second=sec, microsecond=0)
        if d > now + _dt.timedelta(minutes=5):
            d -= _dt.timedelta(days=1)
        return int(d.timestamp())
    for cand in (s, s.replace(" ", "T", 1)):
        try:
            d = _dt.datetime.fromisoformat(cand.replace("Z", "+00:00"))
        except ValueError:
            continue
        if d.tzinfo is None:
            if not utc:
                return int(time.mktime(d.timetuple()))
            d = d.replace(tzinfo=_dt.timezone.utc)
        return int(d.timestamp())
    for fmt in ("%m-%d-%Y %H:%M:%S", "%m-%d-%Y %H:%M", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M"):
        try:
            d = _dt.datetime.strptime(s, fmt)
        except ValueError:
            continue
        if utc:
            return int(d.replace(tzinfo=_dt.timezone.utc).timestamp())
        return int(time.mktime(d.timetuple()))
    return None


def generic_row(rec, utc=True):
    if not isinstance(rec, dict):
        return None
    low = {str(k).lower(): v for k, v in rec.items()}
    call = _pick(low, CALL_KEYS)
    tg = _pick(low, TG_KEYS)
    if call is None or tg is None:
        return None
    words = _strip_tags(call).split()
    call = words[0].upper()[:16] if words else ""
    tg = _strip_tags(tg)
    run = _first_digits(tg)
    tg_rest = ""
    if run:
        if tg.strip().startswith(run):
            tg_rest = tg.strip()[len(run):].strip(" #:-")
        tg = run
    if not call or not tg:
        return None
    t = parse_time(_pick(low, TIME_KEYS), utc) or int(time.time())
    dur = _pick(low, DUR_KEYS)
    if isinstance(dur, str):
        dur = dur.strip().rstrip("sS").strip()
    dur = _int(dur, None) if dur not in (None, "") else None
    if dur is not None and not 0 <= dur <= 86400:
        dur = None
    stop = parse_time(_pick(low, STOP_KEYS), utc)
    if dur is None and stop and stop >= t:
        dur = stop - t
    rid = _first_digits(_strip_tags(_pick(low, ID_KEYS) or ""))
    return {
        "k": "%s:%s:%s" % (rid or call, tg, t),
        "t": t,
        "call": call,
        "name": _strip_tags(_pick(low, NAME_KEYS) or "")[:40],
        "id": _int(rid) or None,
        "tg": tg[:12],
        "tgname": (_strip_tags(_pick(low, TGNAME_KEYS) or "") or tg_rest)[:60],
        "dur": dur,
        "via": _strip_tags(_pick(low, VIA_KEYS) or "")[:24],
        "live": False,
    }


def find_records(data, depth=0):
    if depth > 6:
        return []
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        low = {str(k).lower(): v for k, v in data.items()}
        for k in LIST_KEYS:
            v = low.get(k)
            if isinstance(v, list):
                return v
            if isinstance(v, dict):
                inner = find_records(v, depth + 1)
                if inner:
                    return inner
        for v in data.values():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return v
        for v in data.values():
            if isinstance(v, dict):
                inner = find_records(v, depth + 1)
                if inner:
                    return inner
    return []


def has_list(data, depth=0):
    if isinstance(data, list):
        return True
    return isinstance(data, dict) and depth <= 6 and any(has_list(v, depth + 1) for v in data.values())


class JsonPollFeed(Feed):
    def run(self):
        url = self.nd.get("url") or ""
        if not url:
            self.status("setup", "Feed address needed - set it in Settings")
            return
        every = pace(self.nd, max(3, _int(self.nd.get("poll"), 10)), "timer")
        utc = self.nd.get("utc", True)
        while not self.stopping.is_set():
            try:
                data = http_get_json(url, timeout=15)
                recs = find_records(data)
                rows = [r for r in (generic_row(x, utc) for x in recs) if r]
                if recs and not rows:
                    self.status("error", "Data found, but no callsign / talkgroup fields in it")
                elif data and not has_list(data):
                    self.status("error", "The answer has no list of key-ups in it")
                else:
                    self.status("live", "Live (every %ds)" % every)
                    self.emit_many(rows)
                    self.fails = 0
            except Exception as e:
                self.status("error", "Retrying: " + friendly(e))
                log("%s: %s", self.nid, e)
                self.retry_wait()
                continue
            self.stopping.wait(every)


HEAD_MAP = (
    (("tg name", "talkgroup name", "tg label"), "tgname"),
    (("subscriber id", "sub id"), "dmrid"),
    (("source server",), "server"),
    (("callsign", "call sign", "call", "source call", "subscriber"), "callsign"),
    (("talkgroup", "talk group", "tg", "destination", "dst"), "talkgroup"),
    (("dmr id", "dmrid", "radio id", "source id"), "dmrid"),
    (("name",), "name"),
    (("duration", "dur", "tx (s)", "tx", "length", "seconds"), "duration"),
    (("timestamp", "time", "heard", "last heard", "start"), "time"),
    (("date",), "date"),
    (("repeater", "hotspot", "source", "via", "peer"), "via"),
)


class _Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.row, self.cell, self.depth = [], None, None, 0

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.depth += 1
            if self.depth == 1 and len(self.tables) < 50:
                self.tables.append([])
        elif self.depth == 1 and tag == "tr":
            self._end_row()
            self.row = []
        elif self.depth == 1 and tag in ("td", "th") and self.row is not None:
            self._end_cell()
            self.cell = []
        elif tag == "br" and self.cell is not None:
            self.cell.append(" ")

    def _end_cell(self):
        if self.cell is not None and self.row is not None:
            self.row.append(" ".join("".join(self.cell).split()))
        self.cell = None

    def _end_row(self):
        self._end_cell()
        if self.row and self.tables and len(self.tables[-1]) < 2000:
            self.tables[-1].append(self.row)
        self.row = None

    def handle_endtag(self, tag):
        if tag == "table":
            if self.depth == 1:
                self._end_row()
            self.depth = max(0, self.depth - 1)
        elif self.depth == 1 and tag in ("td", "th"):
            self._end_cell()
        elif self.depth == 1 and tag == "tr":
            self._end_row()

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


def head_field(h):
    h = " ".join(h.lower().replace("#", " ").split())
    for words, field in HEAD_MAP:
        for w in words:
            if h == w or h.startswith(w + " ") or h.startswith(w + "(") or (len(w) > 4 and w in h):
                return field
    return None


_HTML_TROUBLE = set()


def parse_html(p, html):
    try:
        p.feed(html)
        p.close()
    except Exception as e:
        what = "%s: %s" % (type(e).__name__, str(e)[:120])
        if what not in _HTML_TROUBLE and len(_HTML_TROUBLE) < 20:
            _HTML_TROUBLE.add(what)
            log("A dashboard page could not be read to the end (%s)", what)
    return p


def table_records(html):
    for tbl in parse_html(_Tables(), html).tables:
        if len(tbl) < 2:
            continue
        for hi in range(min(3, len(tbl))):
            fields = [head_field(h) for h in tbl[hi]]
            if "callsign" in fields and "talkgroup" in fields:
                recs = []
                for row in tbl[hi + 1:]:
                    rec = {}
                    for f, v in zip(fields, row):
                        if f and v and f not in rec:
                            rec[f] = v
                    tm = rec.get("time", "")
                    if rec.get("date") and ":" in tm and not any(c in tm for c in "-./"):
                        rec["time"] = rec["date"] + " " + tm
                    recs.append(rec)
                return recs
    return None


HTML_MIN_EVERY = 15


class HtmlTableFeed(Feed):
    def run(self):
        url = self.nd.get("url") or ""
        if not url:
            self.status("setup", "Feed address needed - set it in Settings")
            return
        every = pace(self.nd, max(HTML_MIN_EVERY, _int(self.nd.get("poll"), 15)), "timer")
        utc = self.nd.get("utc", True)
        while not self.stopping.is_set():
            try:
                recs = table_records(http_get_text(url, "text/html", 15))
                if recs is None:
                    self.status("error", "Page read, but it has no Callsign / Talkgroup table "
                                "(the site may build it in the browser) - try another address")
                else:
                    self.status("live", "Live (every %ds)" % every)
                    self.emit_many([r for r in (generic_row(x, utc) for x in recs) if r])
                    self.fails = 0
            except Exception as e:
                self.status("error", "Retrying: " + friendly(e))
                log("%s: %s", self.nid, e)
                self.retry_wait()
                continue
            self.stopping.wait(every)


class _Rows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.text, self.stack = [], [], []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.stack.append([None, []])
        elif tag in ("td", "th") and self.stack:
            self._end_cell()
            self.stack[-1][0] = []
        else:
            self.handle_data(" ")

    def _end_cell(self):
        top = self.stack[-1]
        if top[0] is not None:
            top[1].append(" ".join("".join(top[0]).split()))
            top[0] = None

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.stack:
            self._end_cell()
        elif tag == "tr" and self.stack:
            self._end_cell()
            cells = self.stack.pop()[1]
            if cells and len(self.rows) < 2000:
                self.rows.append(cells)
        else:
            self.handle_data(" ")

    def handle_data(self, data):
        self.text.append(data)
        for top in self.stack:
            if top[0] is not None:
                top[0].append(data)


def fdmr_parse(html):
    p = parse_html(_Rows(), html[:4 * 1024 * 1024])
    return p.rows, " ".join(" ".join(p.text).split())


def _is_date(s):
    return len(s) == 10 and s[4] == "-" and s[7] == "-" and s.replace("-", "").isdigit()


def _is_clock(s):
    hm = s.split(":")
    return len(hm) == 3 and all(len(x) == 2 and x.isdigit() for x in hm)


def fdmr_rows(cells_list):
    out = []
    for c in cells_list:
        if len(c) < 6 or not _is_date(c[0]) or not _is_clock(c[1]):
            continue
        words = c[2].replace("(", " ").replace(")", " ").split()
        if not words:
            continue
        call = words[0].upper()[:16]
        rid = next((w for w in words[1:] if w.isdigit()), "") or (call if call.isdigit() else "")
        tg = _first_digits(c[4])
        if not tg:
            continue
        tx = c[6] if len(c) > 6 else ""
        if tx.upper().startswith("DATA"):
            continue
        try:
            naive = _dt.datetime.strptime(c[0] + " " + c[1], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        out.append({"naive": naive, "call": call, "id": _int(rid) or None, "name": c[3][:40],
                    "tg": tg[:12], "tgname": c[5][:60], "dur": _int(tx, None) if tx.isdigit() else None})
    return out


def fdmr_active(text):
    out = {}
    words = text.split()
    for i, w in enumerate(words):
        call = tg = None
        if w == "RX" and i + 4 < len(words) and words[i + 1] == "|" and words[i + 3] == "TG":
            call, tg = words[i + 2], words[i + 4]
        elif w == ">>" and i >= 3 and i + 2 < len(words) and words[i - 2] == ":" and words[i + 1] == "TG":
            call, tg = words[i - 1], words[i + 2]
        tg = _first_digits(tg or "")
        if call and tg and len(out) < 100:
            out[call.upper()[:16]] = tg[:12]
    return out


FDMR_LOG_RE = re.compile(r"^\s*(\d\d):(\d\d):(\d\d)\s+VOICE\s+(START|END)\b.*?\bTGID:\s*(\d+)\s*(.*?)\s*"
                         r"\bSUB:\s*(\d+)\s*;?\s*([^,]*?)\s*(?:,\s*(.*?))?\s*(?:Time:\s*(\d+)\s*s)?\s*$")
FDMR_INFLATE_MAX = 2 * 1024 * 1024


def fdmr_log_line(line):
    m = FDMR_LOG_RE.match(line or "")
    if not m:
        return None
    h, mi, se = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if h > 23 or mi > 59 or se > 59:
        return None
    words = (m.group(8) or "").split()
    call = words[0].upper()[:16] if words else ""
    sub = m.group(7)
    sm = re.search(r"\bSYS:\s*(\S+)", line)
    return {"sys": sm.group(1)[:32] if sm else "", "sec": h * 3600 + mi * 60 + se, "start": m.group(4) == "START", "tg": m.group(5)[:12],
            "tgname": " ".join((m.group(6) or "").split())[:60], "sub": sub[:12], "call": call or sub[:12],
            "name": " ".join((m.group(9) or "").split())[:40],
            "dur": int(m.group(10)) if m.group(10) else None}


def fdmr_inflate(data):
    d = zlib.decompressobj()
    out = d.decompress(data, FDMR_INFLATE_MAX)
    if d.unconsumed_tail:
        raise ValueError("compressed message too large")
    return out.decode("utf-8", "replace")


def fdmr_ws_urls(nd):
    page = nd.get("url") or ""
    u = urllib.parse.urlsplit(page)
    if not u.hostname:
        return []
    secure = u.scheme in ("https", "wss")
    ws = "wss" if secure else "ws"
    host = u.hostname if ":" not in u.hostname else "[%s]" % u.hostname
    if u.path in ("/ws", "/wss", "/wss/"):
        hp = host + (":%d" % u.port if u.port else "")
        return ["%s://%s%s" % (ws, hp, u.path + ("?z=1" if u.path == "/ws" else ""))]
    if u.port and u.port not in (80, 443):
        return ["%s://%s:%d/" % (ws, host, u.port)]
    proxied = "%s://%s/wss/" % (ws, host)
    direct = "%s://%s:9000/" % (ws, host)
    return [proxied, direct] if secure else [direct, proxied]


class FdmrFeed(Feed):
    SAME_SEC = 90
    QUIET_SEC = 180
    STALE_SEC = 300
    DUP_SEC = 5
    SUBSCRIBE = "conf,log"

    def offset_of(self, naive):
        tz = zone_of(self.nd.get("tz")) if self.nd.get("tz") else None
        if tz is not None:
            return int(naive.replace(tzinfo=tz).utcoffset().total_seconds())
        return self.offset

    def learn(self, naive, now):
        off = round((naive.replace(tzinfo=_dt.timezone.utc).timestamp() - now) / 900.0) * 900
        if abs(off) <= 14 * 3600:
            self.offset = int(off)

    def stamp(self, r):
        return int(r["naive"].replace(tzinfo=_dt.timezone.utc).timestamp()) - self.offset_of(r["naive"])

    def take_rows(self, rows, now):
        fresh = [r for r in rows if (r["call"], r["tg"], r["naive"]) not in self.seen]
        if not fresh:
            return
        newest = max(fresh, key=lambda r: r["naive"])
        if not self.nd.get("tz") and (self.offset is None or not self.first):
            self.learn(newest["naive"], now)
        self.first = False
        if self.offset is None:
            self.offset = 0
        out = []
        for r in fresh:
            self.seen.add((r["call"], r["tg"], r["naive"]))
            t = self.stamp(r)
            if t > now + 600:
                continue
            row = {"k": "fdmr:%s:%s:%s" % (r["id"] or r["call"], r["tg"], r["naive"].strftime("%Y%m%d%H%M%S")),
                   "t": t, "call": r["call"], "name": r["name"], "id": r["id"], "tg": r["tg"],
                   "tgname": r["tgname"], "dur": r["dur"], "via": "", "live": False}
            for d in self.done:
                if d["call"] == r["call"] and d["tg"] == r["tg"] and \
                        d["t"] - self.SAME_SEC <= t <= d["t"] + (d.get("dur") or 0) + self.SAME_SEC:
                    row.update(k=d["k"], t=d["t"])
                    break
            out.append(row)
        if len(self.seen) > 4000:
            self.seen = set(list(self.seen)[-2000:])
        self.emit_many(out)

    def take_active(self, talk, now):
        for call, row in list(self.live.items()):
            if talk.get(call) == row["tg"]:
                continue
            row = dict(row, live=False, dur=max(1, int(now - row["t"])))
            self.emit(row)
            self.done.append(row)
            del self.live[call]
        for call, tg in talk.items():
            if call in self.live:
                continue
            row = {"k": "fdmr:live:%s:%s:%d" % (call, tg, int(now)), "t": int(now), "call": call,
                   "name": "", "id": _int(call) if call.isdigit() else None, "tg": tg,
                   "tgname": "", "dur": None, "via": "", "live": True}
            self.live[call] = row
            self.emit(row)
        del self.done[:-200]

    def end_live(self, now):
        for call, row in list(self.live.items()):
            self.emit(dict(row, live=False, dur=max(1, int(now - row["t"]))))
        self.live = {}
        for key, row in list(self.live_log.items()):
            self.emit(dict(row, live=False, dur=max(1, int(now - row["t"]))))
        self.live_log = {}

    def server_secs(self, now):
        tz = zone_of(self.nd.get("tz")) if self.nd.get("tz") else None
        if tz is not None:
            off = int(_dt.datetime.fromtimestamp(now, tz).utcoffset().total_seconds())
        else:
            off = self.offset or 0
        return int(now + off) % 86400

    def log_time(self, sec, now):
        if not self.nd.get("tz") and self.offset is None:
            utc_sec = int(now) % 86400
            diff = (sec - utc_sec + 43200) % 86400 - 43200
            off = int(round(diff / 900.0) * 900)
            self.offset = off if abs(off) <= 14 * 3600 else 0
        age = (self.server_secs(now) - sec) % 86400
        if age > 86400 - 600:
            age = 0
        return int(now - age)

    def take_log(self, r, now):
        t = self.log_time(r["sec"], now)
        key = (r["sub"], r["tg"])
        self.got_log = True
        if r["start"]:
            if key in self.live_log:
                return
            row = {"k": "fdmr:%s:%s:%d" % (r["sub"], r["tg"], t), "t": t, "call": r["call"], "name": r["name"],
                   "id": _int(r["sub"]) or None, "tg": r["tg"], "tgname": r["tgname"], "dur": None,
                   "via": "", "live": True}
            self.live_log[key] = row
            self.live_sys[key] = r["sys"]
            self.emit(row)
            return
        if key in self.live_log and self.live_sys.get(key) != r["sys"]:
            return
        row = self.live_log.pop(key, None)
        self.live_sys.pop(key, None)
        dur = r["dur"]
        if row is None:
            start = t - (dur or 0)
            if self.seen_end(r, t):
                return
            row = {"k": "fdmr:%s:%s:%d" % (r["sub"], r["tg"], start), "t": start, "call": r["call"],
                   "name": r["name"], "id": _int(r["sub"]) or None, "tg": r["tg"], "tgname": r["tgname"],
                   "dur": None, "via": "", "live": False}
        row = dict(row, live=False, dur=dur if dur else max(1, t - row["t"]))
        if not row.get("tgname"):
            row["tgname"] = r["tgname"]
        self.emit(row)
        self.done.append(row)
        del self.done[:-200]

    def seen_end(self, r, t):
        sub = _int(r["sub"])
        return any(d["id"] == sub and d["tg"] == r["tg"] and abs(d["t"] + (d.get("dur") or 0) - t) <= self.DUP_SEC
                   for d in self.done[-50:])

    def end_stale(self, now):
        for key, row in list(self.live_log.items()):
            if now - row["t"] > self.STALE_SEC:
                del self.live_log[key]
                self.emit(dict(row, live=False, dur=max(1, int(now - row["t"]))))

    def handle(self, msg, now):
        op, body = msg[:1], msg[1:]
        if op == "v":
            return True
        if op == "l":
            for line in body[:1024 * 1024].splitlines():
                r = fdmr_log_line(line)
                if r and r["tg"] and r["sub"]:
                    self.take_log(r, now)
            self.end_stale(now)
            return True
        if op not in ("i", "3", "4", "h") or "<" not in body:
            return False
        if op == "3":
            text = " ".join(" ".join(x.split(">", 1)[-1] for x in body[:1024 * 1024].split("<")).split())
            if text != self.last_active:
                self.last_active = text
                self.take_active(fdmr_active(text), now)
            return True
        cells, text = fdmr_parse(body)
        if op == "i":
            self.last_active = None
            self.take_active(fdmr_active(text), now)
        if op in ("i", "4", "h"):
            rows = fdmr_rows(cells)
            if rows:
                self.take_rows(rows, now)
        return True

    def run(self):
        urls = fdmr_ws_urls(self.nd)
        if not urls:
            self.status("setup", "Dashboard address needed - set it in Settings")
            return
        self.offset, self.seen, self.live, self.done, self.first = None, set(), {}, [], True
        self.last_active = None
        self.live_log, self.live_sys, self.got_log = {}, {}, False
        pick = 0
        while not self.stopping.is_set():
            ws = None
            worked = False
            url = urls[pick % len(urls)]
            try:
                self.status("connecting", "Connecting")
                ws = WSClient(url, timeout=20)
                self.conn = ws
                ws.connect()
                ws.sock.settimeout(self.QUIET_SEC)
                ws.send_text(self.SUBSCRIBE)
                got = False
                while not self.stopping.is_set():
                    op, data = ws.recv_message()
                    msg = fdmr_inflate(data) if op == 0x2 else data.decode("utf-8", "replace")
                    if self.handle(msg, time.time()) and not got:
                        got = worked = True
                        self.fails = 0
                        self.status("live", "Live")
            except Exception as e:
                if self.stopping.is_set():
                    break
                if not worked:
                    pick += 1
                self.status("error", "Retrying: " + friendly(e))
                log("%s: %s: %s", self.nid, url, e)
            finally:
                self.conn = None
                if ws:
                    ws.close()
                self.end_live(time.time())
            if not self.stopping.is_set():
                self.retry_wait()


def zone_of(name):
    try:
        import zoneinfo
        return zoneinfo.ZoneInfo(str(name or "UTC"))
    except Exception:
        return None


HU_LIVE_SEC = 90


def hu_records(text, tz, now=None):
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("the reply is not a Ham United dashboard")
    rows_html = data.get("lastheard")
    if not isinstance(rows_html, str):
        raise ValueError("the reply has no lastheard rows")
    p = _Tables()
    try:
        p.feed("<table>" + rows_html[:2 * 1024 * 1024] + "</table>")
        p.close()
    except Exception:
        pass
    out = []
    now = now or time.time()
    for cells in (p.tables[0] if p.tables else []):
        if len(cells) < 6:
            continue
        date, tm, call, name, tg, tgname = cells[:6]
        tg = _first_digits(tg)
        call = (call.split() or [""])[0].upper()[:16]
        if not tg or not call:
            continue
        try:
            d = _dt.datetime.strptime(date.strip() + " " + tm.strip(), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        if tz is not None:
            t = int(d.replace(tzinfo=tz).timestamp())
        else:
            t = int(time.mktime(d.timetuple()))
        if t > now + 600:
            continue
        row = {
            "k": "hu:%s:%s:%d" % (call, tg, t),
            "t": t,
            "call": call,
            "name": no_unknown(name.strip())[:40],
            "id": None,
            "tg": tg[:12],
            "tgname": tgname.strip()[:60],
            "dur": None,
            "via": "",
            "live": False,
        }
        out.append((row, (cells[6].strip().upper() if len(cells) > 6 else "")))
    rows, pending = [], {}
    for row, ev in sorted(out, key=lambda x: (x[0]["t"], x[1] != "TX")):
        pk = (row["call"], row["tg"])
        if ev == "TX":
            if pk in pending:
                rows.append(pending[pk])
            pending[pk] = row
        elif ev == "RX" and pk in pending and pending[pk]["t"] <= row["t"]:
            tx = pending.pop(pk)
            tx["dur"] = row["t"] - tx["t"]
            rows.append(tx)
        else:
            rows.append(row)
    for row in pending.values():
        if now - row["t"] <= HU_LIVE_SEC:
            row["live"] = True
        rows.append(row)
    rows.sort(key=lambda r: -r["t"])
    return rows


class HamUnitedFeed(Feed):
    def run(self):
        url = self.nd.get("url") or ""
        if not url:
            self.status("setup", "Feed address needed - set it in Settings")
            return
        every = pace(self.nd, max(5, _int(self.nd.get("poll"), 10)), "timer")
        tz = zone_of(self.nd.get("tz") or "America/Chicago")
        note = "" if tz is not None else " - time zone not found, using this node's"
        while not self.stopping.is_set():
            try:
                rows = hu_records(http_get_text(url, "application/json", 15), tz)
                self.status("live", "Live (every %ds)%s" % (every, note))
                self.emit_many(rows)
                self.fails = 0
            except Exception as e:
                self.status("error", "Retrying: " + friendly(e))
                log("%s: %s", self.nid, e)
                self.retry_wait()
                continue
            self.stopping.wait(every)


def svx_name(v):
    return " ".join(str(v or "").split()).upper()[:24]


def svx_history(data, now=None):
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ValueError("the reply is not an SvxLink last heard list")
    now = now or time.time()
    out = []
    for e in data["entries"][:500]:
        if not isinstance(e, dict):
            continue
        call = svx_name(e.get("node_name"))
        tg = _int(e.get("tg"))
        if not call or tg <= 0:
            continue
        try:
            d = _dt.datetime.strptime(str(e.get("started_at") or "").strip(), "%H:%M %d/%m/%Y")
        except ValueError:
            continue
        t = int(d.replace(tzinfo=_dt.timezone.utc).timestamp())
        if t > now + 600:
            continue
        dur = e.get("duration_seconds")
        out.append({
            "k": "svx:%s:%d:%d" % (call, tg, t),
            "t": t,
            "call": call,
            "name": "",
            "id": None,
            "tg": str(tg),
            "tgname": "",
            "dur": max(0, _int(dur)) if dur is not None else None,
            "via": "",
            "live": False,
        })
    return out


def svx_talkers(data, now=None):
    if not isinstance(data, dict) or not isinstance(data.get("nodes"), dict):
        raise ValueError("the reply is not an SvxLink status")
    now = now or time.time()
    out = {}
    for name, nd in list(data["nodes"].items())[:2000]:
        if not isinstance(nd, dict) or nd.get("isTalker") is not True:
            continue
        call = svx_name(name)
        tg = _int(nd.get("tg"))
        if not call or tg <= 0:
            continue
        el = max(0, _int(nd.get("talkingElapsedSeconds")))
        out[call] = {"tg": str(tg), "start": int(now - el), "dur": el}
    return out


class SvxFeed(Feed):
    SAME_SEC = 90
    HIST_SEC = 30
    BACK_SEC = 15

    def run(self):
        base = (self.nd.get("url") or "").rstrip("/")
        if not base:
            self.status("setup", "Dashboard address needed - set it in Settings")
            return
        try:
            every = max(float(SVX_MIN_EVERY), min(600.0, float(self.nd.get("poll") or SVX_MIN_EVERY)))
        except (TypeError, ValueError):
            every = float(SVX_MIN_EVERY)
        every = pace(self.nd, every, "svx")
        back = max(self.BACK_SEC, every * 2 + 1)
        live = {}
        done = []
        ended = {}
        hist_at = 0.0
        while not self.stopping.is_set():
            try:
                now = time.time()
                for call in [c for c, (_, at) in ended.items() if now - at > back]:
                    del ended[call]
                talk = svx_talkers(http_get_json(base + "/api/status", timeout=15), now)
                for call, row in list(live.items()):
                    cur = talk.get(call)
                    if cur and cur["tg"] == row["tg"] and abs(cur["start"] - row["t"]) <= 5:
                        continue
                    dur = max(1, row.get("dur") or 0)
                    if cur:
                        dur = max(1, min(dur, cur["start"] - row["t"]))
                    row = dict(row, live=False, dur=dur)
                    self.emit(row)
                    done.append((call, row["tg"], row["t"]))
                    ended[call] = (row, now)
                    del live[call]
                    hist_at = min(hist_at, now - self.HIST_SEC + 5)
                for call, cur in talk.items():
                    if call in live:
                        live[call] = dict(live[call], dur=max(cur["dur"], int(now - live[call]["t"])))
                        continue
                    old, at = ended.pop(call, (None, 0))
                    if old and old["tg"] == cur["tg"] and abs(cur["start"] - old["t"]) <= 5 and now - at <= back:
                        live[call] = dict(old, live=True, dur=max(cur["dur"], int(now - old["t"])))
                        self.emit(dict(old, live=True, dur=None))
                        continue
                    row = {"k": "svx:%s:%s:%d" % (call, cur["tg"], cur["start"]), "t": cur["start"],
                           "call": call, "name": "", "id": None, "tg": cur["tg"], "tgname": "",
                           "dur": None, "via": "", "live": True}
                    live[call] = dict(row, dur=cur["dur"])
                    self.emit(row)
                del done[:-200]
                if now - hist_at >= self.HIST_SEC:
                    hist_at = now
                    hist = svx_history(http_get_json(base + "/lastheard_data", timeout=15), now)
                    keep = []
                    for r in hist:
                        if any(c == r["call"] and g == r["tg"] and abs(t - r["t"]) <= self.SAME_SEC for c, g, t in done):
                            continue
                        if r["call"] in live and live[r["call"]]["tg"] == r["tg"] and abs(live[r["call"]]["t"] - r["t"]) <= self.SAME_SEC:
                            continue
                        keep.append(r)
                    self.emit_many(keep)
                self.status("live", "Live (every %gs)" % every)
                self.fails = 0
            except Exception as e:
                self.status("error", "Retrying: " + friendly(e))
                log("%s: %s", self.nid, e)
                self.retry_wait()
                continue
            self.stopping.wait(every)


ASL_STATS_MAX_NODES = 30
ASL_KEYED_EVERY = 5
ASL_RECORD_EVERY = 60
ASL_RECORDS_PER_TICK = 2
ASL_KEYED_PATH = "/stats/keyed"


def echo_node(num):
    s = str(num or "").strip()
    return "3%06d" % int(s) if s.isdigit() and 0 < int(s) < 1000000 else ""


def is_echo_node(node):
    return len(node) == 7 and node.startswith("3")


def asl_stats_node(data):
    if not isinstance(data, dict) or not isinstance(data.get("stats"), dict):
        raise ValueError("the reply is not an AllStarLink node record")
    st = data["stats"]
    d = st.get("data") if isinstance(st.get("data"), dict) else {}
    un = st.get("user_node") if isinstance(st.get("user_node"), dict) else (
        data.get("node") if isinstance(data.get("node"), dict) else {})
    srv = un.get("server") if isinstance(un.get("server"), dict) else {}
    links = d.get("links") if isinstance(d.get("links"), list) else []
    return {
        "keyed": d.get("keyed") is True,
        "keyups": _int(d.get("totalkeyups"), -1),
        "call": " ".join(str(un.get("callsign") or un.get("User_ID") or "").split()).upper()[:16],
        "where": " ".join(str(srv.get("Location") or "").split())[:60],
        "links": len(links),
        "linked": [str(x) for x in links if str(x).isdigit()][:500],
    }


ASL_TH = re.compile(r"<th[^>]*>(.*?)</th>", re.S | re.I)


def asl_keyed(html):
    loose = [" ".join(re.sub(r"<[^>]+>", " ", h).split()).lower() for h in ASL_TH.findall(html)]
    for tbl in parse_html(_Tables(), html).tables:
        if not tbl:
            continue
        head = [h.strip().lower() for h in tbl[0]]
        body = tbl[1:]
        if "connected nodes" not in head:
            head, body = loose, tbl
        if "node" not in head or "connected nodes" not in head:
            continue
        col = {k: head.index(k) for k in ("node", "callsign", "location", "connected nodes") if k in head}
        out = []
        for row in body:
            cell = lambda k: row[col[k]] if k in col and col[k] < len(row) else ""
            node = cell("node").strip()
            if not node.isdigit():
                continue
            out.append({"node": node, "call": " ".join(cell("callsign").split()).upper()[:16],
                        "where": " ".join(cell("location").split())[:60],
                        "links": [x for x in cell("connected nodes").split() if x.isdigit()][:200]})
        return out
    if "node" in loose and "connected nodes" in loose:
        return []
    raise ValueError("the reply is not the AllStarLink keyed list")


class AslStatsFeed(Feed):
    def nodes(self):
        out = []
        for x in split_list(self.nd.get("tgs")):
            x = x.strip()
            if x.isdigit() and int(x) and str(int(x)) not in out:
                out.append(str(int(x)))
        return out[:ASL_STATS_MAX_NODES]

    def labels(self):
        out = {}
        for f in self.nd.get("favs") or []:
            num = str(f.get("num") or "")
            key = echo_node(num) if f.get("mode") == "EchoLink" else num.lstrip("0")
            if key and f.get("label"):
                out.setdefault(key, str(f["label"])[:40])
        return out

    def row(self, node, info, t, live, dur=None, note=""):
        return {"k": "asln:%s:%d" % (node, t), "t": t, "call": info["call"] or node,
                "name": note, "id": None, "tg": node, "tgname": info["where"], "dur": dur,
                "via": "%d linked" % info["links"] if info["links"] else "", "live": live}

    def hits(self, keyed, watch, recs):
        bridge = {}
        for hub, info in recs.items():
            for x in info.get("linked") or []:
                if x in watch and x != hub:
                    bridge.setdefault(hub, set()).add(x)
        out = {}
        for k in keyed:
            near = [k["node"]] + k["links"]
            for x in near:
                if x in watch:
                    out.setdefault((x, k["node"]), (k, "" if x == k["node"] else "node " + k["node"]))
                for e in sorted(bridge.get(x, ())):
                    if e not in near:
                        out.setdefault((e, k["node"]), (k, "through AllStar %s" % x))
        return out

    def talk_row(self, w, k, via, t, live, dur, names):
        return {"k": "asln:%s:%s:%d" % (w, k["node"], t), "t": t, "call": k["call"] or k["node"],
                "name": k["where"], "id": None, "tg": w, "tgname": names.get(w, ""), "dur": dur,
                "via": via, "live": live, "src": k["node"]}

    def run(self):
        base = (self.nd.get("url") or "").rstrip("/")
        nodes = self.nodes()
        if not base:
            self.status("setup", "Stats address needed - set it in Settings")
            return
        if not nodes:
            self.status("setup", "No nodes to watch - tick AllStar favorites or type node numbers in Settings")
            return
        watch = set(nodes)
        hubs = [n for n in nodes if not is_echo_node(n)]
        every = pace(self.nd, max(ASL_KEYED_EVERY, _int(self.nd.get("poll"), ASL_KEYED_EVERY)), "asl")
        rec_every = ASL_RECORD_LOW if low_bw(self.nd) else ASL_RECORD_EVERY
        labels = self.labels()
        recs, rec_at, heard, live = {}, {}, set(), {}
        fails = 0
        while not self.stopping.is_set():
            now = time.time()
            due = sorted((n for n in hubs if now - rec_at.get(n, 0) >= rec_every), key=lambda n: rec_at.get(n, 0))
            for node in due[:ASL_RECORDS_PER_TICK]:
                rec_at[node] = now
                try:
                    info = asl_stats_node(http_get_json(base + "/api/stats/" + node, timeout=30))
                except Exception as e:
                    log("%s: node %s: %s", self.nid, node, e)
                    continue
                old = recs.get(node)
                if old and old["keyups"] >= 0 and info["keyups"] > old["keyups"] and node not in heard:
                    n = info["keyups"] - old["keyups"]
                    self.emit(dict(self.row(node, info, int(now), False, None,
                                            "%d key-up%s between checks" % (n, "" if n == 1 else "s")),
                                   tgname=labels.get(node) or info["where"]))
                heard.discard(node)
                recs[node] = info
            names = dict((n, labels.get(n) or (recs[n]["where"] if n in recs else "")) for n in nodes)
            try:
                keyed = asl_keyed(http_get_text(base + ASL_KEYED_PATH, "text/html", timeout=30))
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    self.status("error", "AllStarLink asked us to slow down - waiting")
                    self.stopping.wait(120)
                    continue
                keyed = None
                log("%s: keyed list: %s", self.nid, e)
            except Exception as e:
                keyed = None
                log("%s: keyed list: %s", self.nid, e)
            if keyed is None:
                fails += 1
                self.status("error", "Retrying: AllStarLink stats did not answer")
                self.stopping.wait(min(60, every * fails))
                continue
            fails = 0
            now = int(time.time())
            cur = self.hits(keyed, watch, recs)
            for key in [x for x in live if x not in cur]:
                k, via, t0 = live.pop(key)
                self.emit(self.talk_row(key[0], k, via, t0, False, max(1, now - t0), names))
            for key, (k, via) in cur.items():
                heard.add(key[0])
                for x in [k["node"]] + k["links"]:
                    if x in watch:
                        heard.add(x)
                if key not in live:
                    live[key] = (k, via, now)
                    self.emit(self.talk_row(key[0], k, via, now, True, None, names))
            self.status("live", "Watching %d node%s (keyed list every %ds)" % (
                len(nodes), "" if len(nodes) == 1 else "s", every))
            self.stopping.wait(every)


M17_HOSTS = os.environ.get("LASTHEARD_M17_HOSTS", "/var/lib/mmdvm/M17Hosts.json")
M17_MAX_WATCH = 24
M17_GAP = 2.0
M17_TX = "\u2058tx\u2058"
M17_UNITS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800, "month": 2592000,
             "year": 31536000}
M17_ABS = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})[ T,]+(\d{1,2}):(\d{2})(?::(\d{2}))?"
                     r"|(\d{1,2})[./](\d{1,2})[./](\d{4})[ ,]+(\d{1,2}):(\d{2})(?::(\d{2}))?")
M17_AGO = re.compile(r"(\d+)\s+(second|minute|hour|day|week|month|year)s?\s+ago", re.I)
M17_HEAD = (
    (("source", "callsign", "call", "indicativo"), "call"),
    (("last heard", "lastheard", "\u00faltima atividade", "ultima atividade"), "time"),
    (("module", "mod", "m\u00f3dulo"), "mod"),
    (("via / peer", "via/peer", "via", "gateway"), "via"),
    (("destination", "dest"), "dest"),
)


def m17_hosts(path=None):
    try:
        with open(path or M17_HOSTS, "r", encoding="utf-8", errors="replace") as f:
            doc = json.loads(f.read(4 * 1024 * 1024))
    except (OSError, ValueError):
        return {}
    refs = doc.get("reflectors") if isinstance(doc, dict) else None
    out = {}
    for e in refs if isinstance(refs, list) else []:
        if not isinstance(e, dict):
            continue
        rid = str(e.get("designator") or "").strip().upper()
        url = str(e.get("url") or "").strip()
        if rid and rid not in out and m17_good_url(url):
            out[rid] = url[:300]
    return out


def m17_good_url(url):
    if not isinstance(url, str) or not url.startswith(("http://", "https://")) or len(url) > 300:
        return False
    if any(ch in url for ch in " <>\"'`\\"):
        return False
    try:
        return bool(urllib.parse.urlsplit(url).hostname)
    except ValueError:
        return False


def m17_call(v):
    words = _strip_tags(v).replace(M17_TX, " ").split()
    c = words[0].upper() if words else ""
    return c[:16] if c and all(ch.isalnum() or ch in "-/" for ch in c) else ""


def m17_mod(v):
    v = " ".join(str(v or "").replace(M17_TX, " ").split()).upper()
    return v if len(v) == 1 and "A" <= v <= "Z" else ""


def m17_clock(text):
    m = M17_ABS.search(text or "")
    if not m:
        return None, ""
    g = m.groups()
    y, mo, d, h, mi, sec = g[0:6] if g[0] else (g[8], g[7], g[6], g[9], g[10], g[11])
    try:
        naive = _dt.datetime(int(y), int(mo), int(d), int(h), int(mi), int(sec or 0), tzinfo=_dt.timezone.utc)
    except ValueError:
        return None, ""
    return int(naive.timestamp()), m.group(0)


def m17_ago(text):
    m = M17_AGO.search(text or "")
    if not m:
        return None, None
    unit = M17_UNITS[m.group(2).lower()]
    return int(m.group(1)) * unit, unit


def m17_head(h):
    h = " ".join(str(h).replace(M17_TX, " ").lower().split())
    for words, field in M17_HEAD:
        if h in words:
            return field
    return None


class _DashTables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.stack = [], []

    def _top(self):
        return self.stack[-1] if self.stack else None

    def handle_starttag(self, tag, attrs):
        top = self._top()
        if tag == "table":
            if len(self.stack) < 12 and len(self.tables) < 80:
                t = {"rows": [], "row": None, "cell": None}
                self.tables.append(t["rows"])
                self.stack.append(t)
            return
        if top is None:
            return
        if tag == "tr":
            self._end_row(top)
            top["row"] = []
        elif tag in ("td", "th") and top["row"] is not None:
            self._end_cell(top)
            top["cell"] = []
        elif tag == "br" and top["cell"] is not None:
            top["cell"].append(" ")
        elif tag == "img" and top["cell"] is not None:
            src = str(dict(attrs).get("src") or "").lower().split("?")[0]
            if src.endswith("tx.gif"):
                top["cell"].append(" " + M17_TX + " ")

    def _end_cell(self, t):
        if t["cell"] is not None and t["row"] is not None:
            t["row"].append(" ".join("".join(t["cell"]).split()))
        t["cell"] = None

    def _end_row(self, t):
        self._end_cell(t)
        if t["row"] and len(t["rows"]) < 400:
            t["rows"].append(t["row"])
        t["row"] = None

    def handle_endtag(self, tag):
        top = self._top()
        if top is None:
            return
        if tag == "table":
            self._end_row(top)
            self.stack.pop()
        elif tag in ("td", "th"):
            self._end_cell(top)
        elif tag == "tr":
            self._end_row(top)

    def handle_data(self, data):
        top = self._top()
        if top is not None and top["cell"] is not None:
            top["cell"].append(data)


def m17_table(html):
    for tbl in parse_html(_DashTables(), html).tables:
        for hi in range(min(4, len(tbl))):
            fields = [m17_head(h) for h in tbl[hi]]
            if "call" not in fields or "time" not in fields:
                continue
            body = [r for r in tbl[hi + 1:] if len(r) >= len(fields) - 1]
            last = len(fields) - 1
            if "mod" not in fields and body and all(m17_mod(r[last]) for r in body if len(r) > last):
                fields[last] = "mod"
            rows, tx = [], False
            for i, r in enumerate(body[:60]):
                rec = {}
                for f, v in zip(fields, r):
                    if f and f not in rec:
                        rec[f] = v
                call = m17_call(rec.get("call"))
                if not call:
                    continue
                if i == 0 and any(M17_TX in c for c in r):
                    tx = True
                naive, clock = m17_clock(rec.get("time"))
                ago, unit = m17_ago(rec.get("time"))
                mod = m17_mod(rec.get("mod"))
                if not mod:
                    dest = str(rec.get("dest") or "").split()
                    mod = m17_mod(dest[-1]) if len(dest) >= 2 else ""
                rows.append({"call": call, "mod": mod, "via": " ".join(_strip_tags(rec.get("via") or "").split())[:24],
                             "naive": naive, "clock": clock, "ago": ago, "unit": unit, "first": i == 0})
            return {"tx": tx, "rows": rows}
    return None


def m17_is_lim(html):
    return "lastHeardDiv" in html or "assets/js/david.js" in html


def m17_lim(heard, active, now):
    rows = []
    for e in (heard if isinstance(heard, list) else [])[-200:]:
        if not isinstance(e, dict):
            continue
        call = m17_call(e.get("call"))
        t = parse_time(e.get("lastseen"))
        if call and t and t <= now + 600:
            rows.append({"call": call, "mod": m17_mod(e.get("room")), "t": t, "tzq": False, "clock": "",
                         "via": " ".join(str(e.get("via") or "").split())[:24], "live": False})
    for e in (active if isinstance(active, list) else [])[:50]:
        if not isinstance(e, dict):
            continue
        call = m17_call(e.get("Call") or e.get("call"))
        if call:
            t = parse_time(e.get("startPTT2") or e.get("startPTT")) or int(now)
            rows.append({"call": call, "mod": m17_mod(e.get("room")), "t": min(t, int(now)), "tzq": False,
                         "clock": "", "via": " ".join(str(e.get("suffix") or "").split())[:24], "live": True})
    rows.sort(key=lambda r: (r["live"], r["t"]), reverse=True)
    return rows


def m17_round(x):
    return int(round(x / 900.0)) * 900


def m17_times(page, mem, now):
    rows, off = page["rows"], mem.get("off")
    if off is None:
        for r in rows:
            if r["naive"] is not None and r["ago"] is not None and r["unit"] <= 60:
                off = m17_round(r["naive"] - (now - r["ago"]))
                break
    if off is None and rows and rows[0]["naive"] is not None:
        sig = (rows[0]["call"], rows[0]["naive"])
        if page["tx"] or (mem.get("sig") is not None and mem["sig"] != sig):
            off = m17_round(rows[0]["naive"] - now)
        mem["sig"] = sig
    if off is not None and abs(off) <= 14 * 3600:
        mem["off"] = off
    else:
        off = None
    out = []
    for r in rows:
        if r["naive"] is not None and off is not None:
            t, tzq = min(int(now), r["naive"] - off), False
        elif r["ago"] is not None:
            t, tzq = int(now - r["ago"]), False
        elif r["naive"] is not None:
            t, tzq = r["naive"], True
        else:
            continue
        out.append({"call": r["call"], "mod": r["mod"], "t": t, "tzq": tzq, "clock": r["clock"] if tzq else "",
                    "via": r["via"], "live": bool(page["tx"] and r["first"])})
    return out


def board_watch(items, mode, keyf=lambda it: (it["num"],), more=lambda it: {}):
    out = OrderedDict()
    for it in items or []:
        if it.get("mode") != mode:
            continue
        key = keyf(it)
        if key and key not in out:
            out[key] = dict({"label": it.get("label") or it["num"], "url": it.get("url") or "", "urls": list(it.get("urls") or [])}, **more(it))
    return list(out.items())[:M17_MAX_WATCH]


def board_more(out, extra, parse):
    out = OrderedDict(out)
    for x in extra:
        got = parse(x)
        if got and got[0] not in out:
            out[got[0]] = dict({"url": "", "extra": True}, **got[1])
    return list(out.items())[:M17_MAX_WATCH]


def board_base(k, tg, name, r, err, mod="@ALL", tgname="", **more):
    row = {"k": k, "t": r["t"] if r else 0, "call": r["call"] if r else "", "name": name, "id": None, "tg": tg,
           "mod": mod, "tgname": tgname, "dur": None, "via": r["via"] if r else "", "live": bool(r and r["live"]),
           "tzq": bool(r and r["tzq"]), "clock": r["clock"] if r else "", "err": err}
    row.update(more)
    return row


def module_row(k, tg, mod, name, got, err, **more):
    want = "" if mod == "@ALL" else mod
    r = next((x for x in got if not want or x["mod"] == want), None) if got else None
    return board_base(k, tg, name, r, err, mod, "All modules" if mod == "@ALL" else "Module " + mod, **more)


def dash_read(html, mem, now):
    page = m17_table(html)
    if page is None:
        raise ValueError("no last heard table on the dashboard")
    return m17_times(page, mem, now)


class BoardFeed(Feed):
    MODE = ""
    EMPTY = "Nothing to watch"
    NO_URL = "No dashboard address"

    @classmethod
    def watch_list(cls, items, extra=()):
        return board_watch(items, cls.MODE)

    @classmethod
    def board_row(cls, key, info, got, err=""):
        raise NotImplementedError

    def watched(self):
        return self.watch_list([fav_full(f) for f in self.nd.get("favs") or []], [])

    def hosts(self):
        return {}

    def guess_url(self, ref, info, hosts):
        return ""

    def base_url(self, ref, info, hosts):
        return (self.candidates(ref, info, hosts) or [""])[0]

    def candidates(self, ref, info, hosts):
        out = []
        for u in fav_dash_urls(info.get("url")) + list(info.get("urls") or []):
            if m17_good_url(u) and u not in out:
                out.append(u)
        g = self.guess_url(ref, info, hosts)
        if g and g not in out:
            out.append(g)
        for u in list(out):
            plain = "http://" + u[8:] if u.startswith("https://") else ""
            if plain and plain not in out:
                out.append(plain)
        return out

    def read(self, url, mem, now):
        return dash_read(http_get_text(url, "text/html", 15, 2 * 1024 * 1024), mem, now)

    def publish(self, watch, got, errs, since):
        now = int(time.time())
        board = []
        for key, w in watch:
            row = self.board_row(key, w, got.get(key[0]), errs.get(key[0], ""))
            if key[0] not in errs:
                row["wait"] = True
            if w.get("extra"):
                row["extra"] = True
            k = row["k"]
            if row["live"]:
                start = since.get(k)
                if not start or start[0] != row["call"]:
                    since[k] = start = (row["call"], now if row.get("tzq") else min(row["t"], now))
                row["t"], row["tzq"], row["clock"] = start[1], False, ""
                row["live"] = now - start[1] <= LIVE_SWEEP_SEC
                row["dur"] = max(0, now - start[1]) if row["live"] else None
            else:
                since.pop(k, None)
            board.append(row)
        HUB.set_board(self.nid, board)

    def run(self):
        every = pace(self.nd, max(10, _int(self.nd.get("poll"), 30)), "board")
        mem, got, errs, since = {}, {}, {}, {}
        self.good = {}
        first = True
        while not self.stopping.is_set():
            watch = self.watched()
            if not watch:
                first = True
                self.status("setup", self.EMPTY)
                HUB.set_board(self.nid, [])
                self.stopping.wait(60)
                continue
            hosts = self.hosts()
            urls = OrderedDict()
            for key, w in watch:
                if not urls.get(key[0]):
                    urls[key[0]] = self.candidates(key[0], w, hosts)
            n = len(urls)
            began = time.monotonic()
            self.publish(watch, got, errs, since)
            if first:
                self.status("connecting", "Checking %d reflector%s" % (n, "" if n == 1 else "s"))
            good = 0
            for i, (ref, url) in enumerate(urls.items()):
                if self.stopping.is_set():
                    return
                if not url:
                    errs[ref] = self.NO_URL
                    continue
                if self.good.get(ref) in url:
                    url = [self.good[ref]] + [u for u in url if u != self.good[ref]]
                if i and self.stopping.wait(M17_GAP):
                    return
                now = time.time()
                for u in url:
                    try:
                        got[ref] = self.read(u, mem.setdefault(ref, {}), now)
                        errs[ref] = ""
                        self.good[ref] = u
                        good += 1
                        break
                    except Exception as e:
                        errs[ref] = "Dashboard: " + friendly(e)
                        log("%s: %s: %s: %s", self.nid, ref, u, e)
                if first:
                    self.publish(watch, got, errs, since)
            first = False
            self.publish(watch, got, errs, since)
            took = time.monotonic() - began
            if good:
                self.status("live", "Watching %d reflector%s (every %ds)" % (
                    n, "" if n == 1 else "s", max(every, int(round(took)))))
            else:
                self.status("error", "Retrying: no dashboard answered")
            self.stopping.wait(max(1.0, every - took))


def m17_extra(x):
    ref, _, mod = x.replace(" ", "/").partition("/")
    ref, mod = ref.strip().upper(), mod.strip().upper() or "@ALL"
    if ref and len(ref) <= 24 and (mod == "@ALL" or m17_mod(mod)):
        return (ref, mod), {"label": ref + ("" if mod == "@ALL" else " " + mod)}
    return None


M17_DASH = {
    "M17-M17": "https://m17.openquad.net", "M17-DMR": "https://m17.freestar.network",
    "M17-LIM": "https://m17.pa7lim.nl", "M17-KCW": "http://m17.kansascitywide.com",
    "M17-NET": "http://netoholicsnetwork.net", "M17-DHN": "https://doghousenet.com/m17",
    "M17-PNW": "https://m17pnw.net", "M17-177": "https://k2hzem17.duckdns.org",
}


class M17Feed(BoardFeed):
    MODE = "M17"
    EMPTY = "No M17 favorites to watch - add some on its card in Settings"
    NO_URL = "No dashboard address (not in the favorite or %s)" % os.path.basename(M17_HOSTS)

    def __init__(self, nid, nd):
        super().__init__(nid, nd)
        self._hosts, self._stamp = {}, None

    @classmethod
    def watch_list(cls, items, extra=()):
        return board_more(board_watch(items, "M17", lambda it: (it["num"].upper(), it.get("module") or "@ALL")),
                          extra, m17_extra)

    @classmethod
    def board_row(cls, key, info, got, err=""):
        return module_row("m17:%s:%s" % key, key[0], key[1], info["label"], got, err)

    def hosts(self):
        try:
            st = os.stat(M17_HOSTS)
        except OSError:
            self._hosts, self._stamp = {}, None
            return {}
        if (st.st_mtime_ns, st.st_size) != self._stamp:
            self._stamp, self._hosts = (st.st_mtime_ns, st.st_size), m17_hosts()
        return self._hosts

    def guess_url(self, ref, info, hosts):
        return hosts.get(ref, "") or M17_DASH.get(ref, "")

    def read(self, url, mem, now):
        html = http_get_text(url, "text/html", 15, 2 * 1024 * 1024)
        if m17_is_lim(html):
            p = urllib.parse.urlsplit(url)
            base = "%s://%s" % (p.scheme, p.netloc)
            heard = http_get_json(base + "/api/lastheard.json", timeout=15)
            try:
                active = http_get_json(base + "/api/active.json", timeout=15)
            except Exception:
                active = []
            return m17_lim(heard, active, now)
        return dash_read(html, mem, now)


YSF_HEAD = (
    (("callsign", "call", "source"), "call"),
    (("gateway", "via", "via / peer"), "via"),
    (("status", "dur (s)", "dur", "duration", "tx-time"), "state"),
    (("target",), "target"),
)
YSF_CLOCK = re.compile(r"(\d{4})[-:](\d{1,2})[-:](\d{1,2})[ T]+(\d{1,2}):(\d{2})(?::(\d{2}))?")


def ysf_head(h):
    h = " ".join(str(h).lower().split())
    if h.startswith(("time", "utc_time", "utc time")) or h in ("last heard", "date"):
        return "time"
    for words, field in YSF_HEAD:
        if h in words:
            return field
    return None


def ysf_zone(h):
    h = " ".join(str(h).split())
    m = re.search(r"\(([^)]*)\)", h)
    name = m.group(1).strip() if m else ""
    if h.lower().startswith("utc") or name.upper() in ("UTC", "GMT", "Z"):
        return _dt.timezone.utc
    if name and all(ch.isalnum() or ch in "/_+-" for ch in name) and "/" in name:
        return zone_of(name)
    return None


def ysf_call(v):
    words = _strip_tags(v).replace("\u00d8", "0").replace("\u00f8", "0").split()
    c = words[0].upper() if words else ""
    return c[:16] if c and all(ch.isalnum() or ch in "-/*" for ch in c) else ""


def ysf_clock(text, zone, now):
    m = YSF_CLOCK.search(text or "")
    if m:
        y, mo, d, h, mi, sec = m.groups()
        try:
            naive = _dt.datetime(int(y), int(mo), int(d), int(h), int(mi), int(sec or 0))
        except ValueError:
            return None, ""
        return naive, m.group(0)
    if zone is _dt.timezone.utc:
        t = parse_time(_strip_tags(text or "").split(".")[0], True)
        if t:
            return _dt.datetime.fromtimestamp(t, _dt.timezone.utc).replace(tzinfo=None), _strip_tags(text)[:20]
    return None, ""


def ysf_live(state):
    s = " ".join(str(state or "").lower().split())
    return s.startswith("tx") or s == "transmitting"


def ysf_table(html, now=None):
    now = now or time.time()
    empty = None
    for tbl in parse_html(_DashTables(), html).tables:
        for hi in range(min(4, len(tbl))):
            heads = tbl[hi]
            fields = [ysf_head(h) for h in heads]
            if "call" not in fields or "time" not in fields:
                continue
            zone = ysf_zone(heads[fields.index("time")])
            rows = []
            for r in tbl[hi + 1:][:60]:
                rec = {}
                for f, v in zip(fields, r):
                    if f and f not in rec:
                        rec[f] = v
                call = ysf_call(rec.get("call"))
                if not call:
                    continue
                naive, clock = ysf_clock(rec.get("time"), zone, now)
                rows.append({"call": call, "mod": "", "naive": naive, "clock": clock,
                             "via": " ".join(_strip_tags(rec.get("via") or "").replace("\u00d8", "0").split())[:24],
                             "live": ysf_live(rec.get("state"))})
            if rows:
                return {"zone": zone, "rows": rows}
            empty = empty or {"zone": zone, "rows": []}
            break
    return empty


def ysf_times(page, mem, now):
    zone, out = page["zone"], []
    rows = page["rows"]
    if zone is not None:
        for r in rows:
            if r["naive"] is None:
                continue
            try:
                t = int(r["naive"].replace(tzinfo=zone).timestamp())
            except (OverflowError, ValueError):
                continue
            out.append({"call": r["call"], "mod": "", "t": min(int(now), t), "tzq": False, "clock": "",
                        "via": r["via"], "live": r["live"]})
        return out
    flat = [{"call": r["call"], "mod": "", "via": r["via"], "clock": r["clock"], "ago": None, "unit": None,
             "first": i == 0,
             "naive": int(r["naive"].replace(tzinfo=_dt.timezone.utc).timestamp()) if r["naive"] else None}
            for i, r in enumerate(rows)]
    return m17_times({"tx": bool(rows and rows[0]["live"]), "rows": flat}, mem, now)


def ysf_ref(label):
    m = re.match(r"\s*(\d{5})\b", str(label or ""))
    return m.group(1) if m else ""


def ysf_guess_url(addr):
    a = str(addr or "").strip()
    if ":" not in a or a.count(":") > 1 and not a.startswith("["):
        return ""
    try:
        host = urllib.parse.urlsplit("http://" + a).hostname
    except ValueError:
        return ""
    if not host or not all(ch.isalnum() or ch in ".-:" for ch in host):
        return ""
    url = "http://" + ("[%s]" % host if ":" in host else host)
    return url if m17_good_url(url) else ""


YSF_HOSTS = ("/var/lib/mmdvm/YSFHosts.txt", "/opt/YSFGateway/YSFHosts.txt", "/usr/local/etc/YSFHosts.txt")
GW_INI = {"YSF": ("/opt/YSFGateway/YSFGateway.ini", "/opt/YSFGateway"),
          "P25": ("/opt/P25Gateway/P25Gateway.ini", "/opt/P25Gateway"),
          "NXDN": ("/opt/NXDNGateway/NXDNGateway.ini", "/opt/NXDNGateway")}


def gw_path(val, base):
    val = "".join(ch for ch in str(val or "") if ord(ch) >= 32).strip().strip('"').strip("'")
    if not val:
        return ""
    return os.path.normpath(val if os.path.isabs(val) else os.path.join(base, val))


def gw_ini_hosts(mode, text):
    base = GW_INI[mode][1]
    section, main, priv, alt = "", "", "", ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
            continue
        if "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip().lower()
        if mode == "YSF":
            if "network" in section and key in ("hosts", "ysfhosts") and not main:
                main = gw_path(val, base)
        elif key == "hostsfile1" and not main:
            main = gw_path(val, base)
        elif key == "hostsfile2" and not priv:
            priv = gw_path(val, base)
        elif key in ("hosts", "hostsfile") and not alt:
            alt = gw_path(val, base)
    return main or alt, priv


def hosts_files(mode, fallback):
    ini, base = GW_INI[mode]
    try:
        with open(ini, "r", encoding="utf-8", errors="replace") as f:
            main, priv = gw_ini_hosts(mode, f.read(256 * 1024))
    except OSError:
        main, priv = "", ""
    out = []
    first = main or fallback[0]
    for p in (priv, main, os.path.join(base, os.path.basename(first))) + tuple(fallback):
        if p and p not in out:
            out.append(p)
    return out
_ysf_hosts_cache = {"stamp": None, "map": {}}


def ysf_hosts_parse(text):
    out = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [x.strip() for x in line.split(";")]
        if len(parts) < 7 or not (parts[0].isdigit() and len(parts[0]) <= 7):
            continue
        link = next((x for x in parts[6:] if re.match(r"(?i)^https?://\S+$", x)), "")
        if not link or not m17_good_url(link[:300]):
            continue
        link = link[:300]
        out.setdefault(parts[0], link)
        addr, port = parts[3], parts[4]
        if addr and port.isdigit() and not any(ch.isspace() for ch in addr):
            out.setdefault(("%s:%s" % (addr, port)).lower(), link)
    return out


def ysf_hosts():
    for path in hosts_files("YSF", YSF_HOSTS):
        try:
            st = os.stat(path)
        except OSError:
            continue
        stamp = (path, st.st_mtime_ns, st.st_size)
        if stamp != _ysf_hosts_cache["stamp"]:
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    found = ysf_hosts_parse(f.read(4 * 1024 * 1024))
            except OSError:
                continue
            _ysf_hosts_cache.update(stamp=stamp, map=found)
        return _ysf_hosts_cache["map"]
    _ysf_hosts_cache.update(stamp=None, map={})
    return {}


def ysf_dash(num, ref, hosts):
    for k in (str(num or "").lower(), ref or ""):
        if k and hosts.get(k):
            return hosts[k]
    return ysf_guess_url(num)


def ysf_extra(x):
    x = x.strip()
    if x and len(x) <= 40 and all(ch.isalnum() or ch in ".:-_" for ch in x):
        return (x,), {"label": x, "ref": ""}
    return None


class YsfFeed(BoardFeed):
    MODE = "YSF"
    EMPTY = "No YSF favorites to watch - add some on its card in Settings"
    NO_URL = "No dashboard address in the favorite"

    @classmethod
    def watch_list(cls, items, extra=()):
        return board_more(board_watch(items, "YSF", more=lambda it: {"ref": it.get("ref") or ""}), extra, ysf_extra)

    @classmethod
    def board_row(cls, key, info, got, err=""):
        ref = info.get("ref") or ""
        return board_base("ysf:%s" % key[0], key[0], info["label"], got[0] if got else None, err,
                          tgname=key[0] if ref else "", ref=ref)

    def hosts(self):
        return ysf_hosts()

    def guess_url(self, ref, info, hosts):
        return ysf_dash(ref, info.get("ref"), hosts)

    def read(self, url, mem, now):
        return tg_read(url, mem, now)


TG_HOSTS = {
    "P25": ("/opt/P25Gateway/P25Hosts.txt", "/var/lib/mmdvm/P25Hosts.txt", "/usr/local/etc/P25Hosts.txt",
            "/var/lib/mmdvm/P25Hosts.json", "/opt/P25Gateway/P25Hosts.json", "/usr/local/etc/P25Hosts.json"),
    "NXDN": ("/opt/NXDNGateway/NXDNHosts.txt", "/var/lib/mmdvm/NXDNHosts.txt", "/usr/local/etc/NXDNHosts.txt",
             "/var/lib/mmdvm/NXDNHosts.json", "/opt/NXDNGateway/NXDNHosts.json", "/usr/local/etc/NXDNHosts.json"),
}


def tg_hosts_json(text, out):
    try:
        doc = json.loads(text)
    except ValueError:
        return
    refs = doc.get("reflectors") if isinstance(doc, dict) else None
    for e in refs if isinstance(refs, list) else []:
        if not isinstance(e, dict):
            continue
        tg = str(e.get("designator") or "").strip()
        if not (tg.isdigit() and len(tg) <= 9 and int(tg)) or str(int(tg)) in out:
            continue
        url = str(e.get("url") or "").strip()[:300]
        host = url if m17_good_url(url) else str(e.get("ipv4") or e.get("host") or "").strip()[:253]
        if host:
            out[str(int(tg))] = host


def tg_hosts(paths):
    out = {}
    for path in paths:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read(4 * 1024 * 1024)
                if text.lstrip().startswith("{"):
                    tg_hosts_json(text, out)
                    continue
                for raw in text.splitlines():
                    parts = raw.split("#", 1)[0].split()
                    if len(parts) >= 2 and parts[0].isdigit() and len(parts[0]) <= 9:
                        tg = str(int(parts[0]))
                        if tg not in out:
                            out[tg] = parts[1][:253]
        except OSError:
            continue
    return out


def tg_guess_url(host):
    if str(host or "").startswith(("http://", "https://")):
        return host if m17_good_url(host) else ""
    h = str(host or "").strip().lower()
    if not h or not all(ch.isalnum() or ch in ".-" for ch in h) or h.startswith(("-", ".")):
        return ""
    url = "http://" + h
    return url if m17_good_url(url) else ""


def modern_api(url, html):
    if "fetch('api.php?'" not in html or "last-heard-body" not in html:
        return ""
    parts = urllib.parse.urlsplit(url)
    path = parts.path if parts.path.endswith("/") else parts.path.rsplit("/", 1)[0] + "/"
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path + "api.php", parts.query, ""))


def modern_rows(data, now):
    if not isinstance(data, dict) or not isinstance(data.get("heard"), list):
        raise ValueError("no last heard list in the dashboard's answer")
    out = []
    tx = data.get("transmitting")
    if isinstance(tx, dict):
        call = dstar_call(str(tx.get("callsign") or ""))
        if call:
            out.append({"call": call, "mod": "", "t": int(now), "tzq": False, "clock": "",
                        "via": " ".join(str(tx.get("gateway") or "").split())[:24], "live": True})
    for e in data["heard"][:60]:
        if not isinstance(e, dict):
            continue
        call = dstar_call(str(e.get("callsign") or ""))
        naive, _ = m17_clock(str(e.get("time") or ""))
        if call and naive:
            out.append({"call": call, "mod": "", "t": min(int(now), naive), "tzq": False, "clock": "",
                        "via": " ".join(str(e.get("gateway") or "").split())[:24], "live": False})
    return out


def tg_read(url, mem, now):
    html = http_get_text(url, "text/html", 15, 2 * 1024 * 1024)
    api = modern_api(url, html)
    if api:
        return modern_rows(http_get_json(api, timeout=15), now)
    page = ysf_table(html, now)
    if page is None or (page["rows"] and all(r["naive"] is None for r in page["rows"])):
        other = m17_table(html)
        if other is not None:
            return m17_times(other, mem, now)
    if page is None:
        raise ValueError("no last heard table on the dashboard")
    return ysf_times(page, mem, now)


def tg_extra(x):
    x = x.strip()
    if x.isdigit() and len(x) <= 8 and int(x):
        return (str(int(x)),), {"label": str(int(x))}
    return None


class TgBoardFeed(BoardFeed):
    MODE = "P25"
    EMPTY = "No P25 favorites to watch - add some on its card in Settings"
    NO_URL = "No dashboard address (not in the favorite or the hosts file)"

    @classmethod
    def watch_list(cls, items, extra=()):
        return board_more(board_watch(items, cls.MODE), extra, tg_extra)

    @classmethod
    def board_row(cls, key, info, got, err=""):
        return board_base("%s:%s" % (cls.MODE.lower(), key[0]), key[0], info["label"], got[0] if got else None, err)

    def hosts(self):
        return tg_hosts(hosts_files(self.MODE, TG_HOSTS[self.MODE]))

    def guess_url(self, ref, info, hosts):
        return tg_guess_url(hosts.get(ref))

    def read(self, url, mem, now):
        return tg_read(url, mem, now)


class P25Feed(TgBoardFeed):
    MODE = "P25"


class NxdnFeed(TgBoardFeed):
    MODE = "NXDN"
    EMPTY = "No NXDN favorites to watch - add some on its card in Settings"


DSTAR_REF = re.compile(r"^(REF|XRF|DCS|XLX)[0-9A-Z]{3}$")


def dstar_split(tune):
    s = "".join(str(tune or "").upper().split())
    if len(s) >= 4 and s.endswith("L") and "A" <= s[-2] <= "Z":
        return s[:-2], s[-2]
    return s, ""


def dstar_guess_url(base):
    if not DSTAR_REF.match(base or ""):
        return ""
    if base.startswith("REF"):
        return "http://%s.dstargateway.org" % base.lower()
    if base.startswith("DCS"):
        return "https://%s.xreflector.net" % base.lower()
    return ""


DSTAR_TIME = re.compile(r"(\d{4})/(\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{2}):(\d{2})"
                        r"|(\d{1,2})/(\d{1,2})/(\d{2})\s+(\d{1,2}):(\d{2}):(\d{2})")
DSTARUSERS = "https://dstarusers.org/viewrepeater.php?system="
DSTARUSERS_EVERY = 120


def dstar_time(text):
    m = DSTAR_TIME.search(text or "")
    if not m:
        return None
    g = m.groups()
    y, mo, d, h, mi, sec = g[0:6] if g[0] else ("20" + g[8], g[6], g[7], g[9], g[10], g[11])
    try:
        return int(_dt.datetime(int(y), int(mo), int(d), int(h), int(mi), int(sec),
                                tzinfo=_dt.timezone.utc).timestamp())
    except ValueError:
        return None


def dstar_call(v):
    words = _strip_tags(v).upper().split()
    m = re.match(r"[A-Z0-9/-]+", words[0]) if words else None
    return m.group(0)[:16] if m else ""


def dstar_heads(html, want, at, now):
    for tbl in parse_html(_DashTables(), html).tables:
        for hi in range(min(4, len(tbl))):
            heads = [" ".join(h.lower().split()) for h in tbl[hi]]
            if all(w in heads for w in want):
                idx = [heads.index(w) for w in want]
                out = []
                for r in tbl[hi + 1:][:60]:
                    if len(r) <= max(idx):
                        continue
                    call, t = dstar_call(r[idx[0]]), dstar_time(r[idx[1]])
                    if call and t:
                        out.append({"call": call, "mod": at(r[idx[2]]), "t": min(int(now), t),
                                    "tzq": False, "clock": "", "via": "", "live": False})
                out.sort(key=lambda x: x["t"], reverse=True)
                return out
    return None


def dstar_plus(html, now):
    return dstar_heads(html, ("callsign", "time", "last tx on"), m17_mod, now)


def dstar_users(html, now):
    def node_mod(v):
        w = v.split()
        return m17_mod(w[1]) if len(w) >= 2 else ""
    return dstar_heads(html, ("callsign", "time heard", "reporting node"), node_mod, now)


def dstarusers_url(base):
    name = (base or "").split(".")[0]
    if base.startswith(("XLX", "XRF")) or not (3 <= len(name) <= 8 and name.isalnum()):
        return ""
    return DSTARUSERS + name


def dstar_is_dcs(html):
    return "_user.html" in html and "DCS" in html


def dstar_dcs(html, now):
    p = parse_html(_DashTables(), html)
    clock = None
    for tbl in p.tables:
        for row in tbl[:1]:
            if row:
                clock, _ = m17_clock(row[0])
        if clock is not None:
            break
    for tbl in p.tables:
        for hi in range(min(4, len(tbl))):
            heads = [" ".join(h.lower().split()) for h in tbl[hi]]
            if "mycall" not in heads or "last heard" not in heads:
                continue
            ci, ti = heads.index("mycall"), heads.index("last heard")
            ri = heads.index("myref") if "myref" in heads else None
            off = m17_round(clock - now) if clock is not None else None
            if off is not None and abs(off) > 14 * 3600:
                off = None
            out = []
            for r in tbl[hi + 1:][:60]:
                if len(r) <= max(ci, ti):
                    continue
                call = m17_call(r[ci])
                naive, text = m17_clock(r[ti])
                if not call or naive is None:
                    continue
                ref = r[ri].split() if ri is not None and len(r) > ri else []
                mod = m17_mod(ref[-1]) if len(ref) >= 2 else ""
                live = bool(not out and clock is not None and 0 <= clock - naive <= 15)
                if off is None:
                    out.append({"call": call, "mod": mod, "t": naive, "tzq": True, "clock": text, "via": "",
                                "live": live})
                else:
                    out.append({"call": call, "mod": mod, "t": min(int(now), naive - off), "tzq": False,
                                "clock": "", "via": "", "live": live})
            return out
    raise ValueError("no user list on the DCS dashboard")


def dstar_key(it):
    base, mod = dstar_split(it["num"])
    return (base, mod or "@ALL", it["num"]) if base else None


def dstar_extra(x):
    ref, _, mod = x.replace(" ", "/").partition("/")
    ref, mod = ref.strip().upper(), mod.strip().upper()
    if not mod and len(ref) == 7 and DSTAR_REF.match(ref[:6]) and "A" <= ref[6] <= "Z":
        ref, mod = ref[:6], ref[6]
    if not DSTAR_REF.match(ref) or (mod and not (len(mod) == 1 and "A" <= mod <= "Z")):
        return None
    return (ref, mod or "@ALL", ref + mod + ("L" if mod else "")), {"label": ref + (" " + mod if mod else "")}


class DstarFeed(BoardFeed):
    MODE = "DSTAR"
    EMPTY = "No D-STAR favorites to watch - add some on its card in Settings"
    NO_URL = "No dashboard address in the favorite"

    @classmethod
    def watch_list(cls, items, extra=()):
        return board_more(board_watch(items, "DSTAR", dstar_key), extra, dstar_extra)

    @classmethod
    def board_row(cls, key, info, got, err=""):
        base, mod, num = key
        return module_row("dstar:%s" % num, num, mod, info["label"], got, err, ref=base)

    def guess_url(self, ref, info, hosts):
        return dstar_guess_url(ref)

    def candidates(self, ref, info, hosts):
        out = []
        for u in super().candidates(ref, info, hosts) + [dstarusers_url(ref)]:
            if u.lower().startswith(("http://www.dstarusers.org/", "https://www.dstarusers.org/")):
                u = DSTARUSERS[:8] + u.split("://www.", 1)[1]
            if u and u not in out:
                out.append(u)
        return out

    def read(self, url, mem, now):
        users = urllib.parse.urlsplit(url).hostname in ("dstarusers.org", "www.dstarusers.org")
        if users:
            last = mem.get("users")
            if last and last[0] == url and now - last[1] < DSTARUSERS_EVERY:
                if last[2] is None:
                    raise ValueError(last[3])
                return last[2]
            mem["users"] = (url, now, None, "D-StarUsers did not answer (next try within 2 minutes)")
        html = http_get_text(url, "text/html", 15, 2 * 1024 * 1024)
        if dstar_is_dcs(html):
            return dstar_dcs(http_get_text(url.rstrip("/") + "/_user.html", "text/html", 15, 2 * 1024 * 1024), now)
        for read in (dstar_plus, dstar_users):
            rows = read(html, now)
            if rows is not None:
                if users:
                    mem["users"] = (url, now, rows, "")
                return rows
        if users:
            raise ValueError("no station list on the D-StarUsers page")
        return dash_read(html, mem, now)


FCS_SCHEMES = {"001": "http", "002": "https", "003": "http", "004": "http"}
FCS_ZONE = "Europe/Berlin"


def fcs_num(v):
    t = "".join(str(v or "").upper().split()).replace("-", "")
    if t.startswith("FCS"):
        t = t[3:]
    if not t.isdigit():
        return ""
    if len(t) == 6 and t.startswith("9"):
        t = t[1:]
    if len(t) > 5:
        return ""
    t = t.zfill(5)
    return "9" + t if int(t[:3]) and int(t[3:]) else ""


def fcs_ref(num):
    return "FCS" + num[1:4] if len(num) == 6 else ""


def fcs_room(num):
    return "FCS" + num[1:6] if len(num) == 6 else ""


def fcs_guess_url(num):
    sid = num[1:4] if len(num) == 6 else ""
    return "%s://fcs%s.xreflector.net" % (FCS_SCHEMES.get(sid, "http"), sid) if sid else ""


def fcs_monitor(html, now):
    p = parse_html(_DashTables(), html)
    m = re.search(r"\(Version[^)]*\)\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", html)
    clock = m17_clock(m.group(1))[0] if m else None
    off = m17_round(clock - now) if clock is not None else None
    if off is None or abs(off) > 14 * 3600:
        tz = zone_of(FCS_ZONE)
        off = int(_dt.datetime.fromtimestamp(now, tz).utcoffset().total_seconds()) if tz else 0
    found, out = 0, []
    for tbl in p.tables:
        idx = None
        for r in tbl[:200]:
            heads = [" ".join(h.upper().split()) for h in r]
            if all(w in heads for w in ("TIME", "CALL", "RPTR")):
                found += 1
                idx = (heads.index("TIME"), heads.index("CALL"), heads.index("RPTR"),
                       heads.index("DG-ID") if "DG-ID" in heads else None)
                continue
            if idx is None or len(r) <= max(idx[:3]) or len(out) >= 80:
                continue
            ti, ci, ri, gi = idx
            call, naive = dstar_call(r[ci]), m17_clock(r[ti])[0]
            room = "".join(r[ri].upper().split())
            if not call or naive is None or not re.match(r"^FCS\d{5}$", room):
                continue
            out.append({"call": call, "mod": room, "t": min(int(now), naive - off), "tzq": False, "clock": "",
                        "via": (r[gi] if gi is not None and len(r) > gi else "")[:24], "live": found == 1})
    if not found:
        raise ValueError("no activity list on the FCS dashboard")
    out.sort(key=lambda x: (x["live"], x["t"]), reverse=True)
    return out


class FcsFeed(BoardFeed):
    MODE = "FCS"
    EMPTY = "No FCS favorites to watch - add some on its card in Settings"
    NO_URL = "No dashboard address for this FCS server"
    PAGE_SEC = 8

    @classmethod
    def watch_list(cls, items, extra=()):
        return board_watch(items, "FCS")

    @classmethod
    def board_row(cls, key, info, got, err=""):
        num = key[0]
        room = fcs_room(num)
        r = next((x for x in got if x["mod"] == room), None) if got else None
        return board_base("fcs:%s" % num, num, info["label"], r, err, ref=fcs_ref(num))

    def guess_url(self, ref, info, hosts):
        return fcs_guess_url(ref)

    def read(self, url, mem, now):
        pages = getattr(self, "_pages", None)
        if pages is None:
            pages = self._pages = {}
        last = pages.get(url)
        if last and now - last[0] < self.PAGE_SEC:
            return last[1]
        base = url.rstrip("/")
        err = None
        for page in (base + "/_monitor.html", base + "/ycs/_monitor.html"):
            try:
                rows = fcs_monitor(http_get_text(page, "text/html", 15, 2 * 1024 * 1024), now)
            except Exception as e:
                err = err or e
                continue
            pages[url] = (now, rows)
            return rows
        raise err


BOARD_FEEDS = {"M17": M17Feed, "YSF": YsfFeed, "DSTAR": DstarFeed, "P25": P25Feed, "NXDN": NxdnFeed, "FCS": FcsFeed}
FEED_CLASSES = {"bm": SocketIOFeed, "socketio": SocketIOFeed, "json": JsonPollFeed,
                "html": HtmlTableFeed, "fdmr": FdmrFeed, "tgif": TgifFeed, "hu": HamUnitedFeed,
                "svx": SvxFeed, "aslnodes": AslStatsFeed, "m17": M17Feed, "ysf": YsfFeed, "dstar": DstarFeed,
                "p25": P25Feed, "nxdn": NxdnFeed, "fcs": FcsFeed}


def parse_tgnames(data):
    out = {}
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, str):
                out[str(k)] = v[:60]
            elif isinstance(v, dict) and v.get("name"):
                out[str(k)] = str(v["name"])[:60]
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                tid = item.get("id", item.get("tg", item.get("talkgroup")))
                nm = item.get("name") or item.get("Name")
                if tid is not None and nm:
                    out[str(tid)] = str(nm)[:60]
    return out


def friendly(e):
    code = getattr(e, "code", None)
    if isinstance(code, int):
        return "The site answered %s%s" % (code, " (address not found)" if code == 404 else
                                          " (refused)" if code in (401, 403) else
                                          " (too many requests - slow down)" if code == 429 else "")
    t = str(e)
    low = t.lower()
    if "refused" in low:
        return "Can't reach the feed address (connection refused)"
    if "timed out" in low or "timeout" in low:
        return "No answer from the feed address"
    if "name or service" in low or "nodename" in low or "getaddrinfo" in low or "name resolution" in low:
        return "Unknown host name in the feed address"
    if "certificate" in low:
        return "The site's certificate is not valid"
    if "expecting value" in low or "json" in low:
        return "The reply is not JSON - check the address or feed type"
    return t[:120]


def tgnames_loop():
    done = {}
    while True:
        with HUB.lock:
            nets = {k: dict(v) for k, v in HUB.settings["networks"].items()}
        for nid, nd in nets.items():
            url = nd.get("tg_names_url") or ""
            if not url or not nd.get("enabled"):
                continue
            if done.get(nid) == url:
                continue
            tag = hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
            cache = os.path.join(RUN_DIR, "tg_%s_%s.json" % (nid, tag))
            names = {}
            try:
                if os.path.exists(cache) and time.time() - os.path.getmtime(cache) < 86400:
                    with open(cache, "r", encoding="utf-8") as f:
                        names = json.load(f)
                else:
                    names = parse_tgnames(http_get_json(url))
                    if names:
                        os.makedirs(RUN_DIR, exist_ok=True)
                        atomic_write(cache, json.dumps(names), new_mode=0o644)
            except Exception as e:
                log("%s: talkgroup names: %s", nid, e)
            if isinstance(names, dict) and names:
                with HUB.lock:
                    HUB.tgnames[nid] = names
                done[nid] = url
                views_changed()
        time.sleep(3600 if all(done.get(n) == (d.get("tg_names_url") or "") for n, d in nets.items()
                               if d.get("tg_names_url") and d.get("enabled")) else 300)


FEEDS = {}
FEEDS_LOCK = threading.Lock()


def start_feeds():
    with FEEDS_LOCK:
        with HUB.lock:
            s = HUB.settings
            wanted = [x for x in s["slots"] if x]
            for nid in s["networks"]:
                if nid not in wanted:
                    wanted.append(nid)
            wanted = list(OrderedDict.fromkeys(wanted))
            nets = {nid: dict(s["networks"].get(nid, {})) for nid in wanted}
            dem = HUB.demand()
        nets = {nid: CALLERS.feed(nid, nd, dem is None or nid in dem) for nid, nd in nets.items()}
        if dem is not None:
            dem = dem | CALLERS.nets()
        for nid in list(FEEDS):
            if nid not in wanted or FEEDS[nid].nd != nets.get(nid) or (dem is not None and nid not in dem):
                FEEDS.pop(nid).stop()
        for nid in wanted:
            nd = nets[nid]
            if nid in FEEDS:
                continue
            if not nd.get("enabled"):
                HUB.set_status(nid, "off", "Turned off in Settings")
                continue
            if dem is not None and nid not in dem:
                HUB.set_status(nid, "paused", "Paused - not on screen")
                continue
            cls = FEED_CLASSES.get(nd.get("type"))
            if not cls:
                HUB.set_status(nid, "setup", "Unknown feed type - pick one in Settings")
                continue
            f = cls(nid, dict(nd))
            FEEDS[nid] = f
            f.start()


FEEDS_LIVE = threading.Event()


def views_changed():
    if FEEDS_LIVE.is_set():
        start_feeds()


_LATER = {"at": 0.0, "on": False}
_LATER_LOCK = threading.Lock()


def _later_run():
    while True:
        with _LATER_LOCK:
            wait = _LATER["at"] - time.monotonic()
            if wait <= 0:
                _LATER["on"] = False
                break
        time.sleep(wait)
    start_feeds()


def views_changed_later():
    if not FEEDS_LIVE.is_set():
        return
    with _LATER_LOCK:
        _LATER["at"] = time.monotonic() + VIEW_GRACE_SEC + 0.5
        if _LATER["on"]:
            return
        _LATER["on"] = True
    threading.Thread(target=_later_run, daemon=True, name="views-later").start()


def housekeeping_loop():
    while True:
        time.sleep(30)
        try:
            HUB.sweep_live()
            if HUB.lapsed():
                views_changed()
        except Exception as e:
            log("sweep: %s", e)


def callers_want(settings, fav, status, nodes=()):
    out = {nid: {tg.upper()} for nid, tg in tune_now(settings, fav, status).items()}
    for nid, nd in settings["networks"].items():
        if nd.get("type") == "aslnodes" and nd.get("enabled"):
            hit = {n for n in split_list(nd.get("tgs")) if n in nodes}
            if hit:
                out[nid] = hit
    return out


def callers_step():
    want = {}
    if CALLERS.on():
        with HUB.lock:
            settings = _deepcopy(HUB.settings)
        status = cached_status()
        want = callers_want(settings, fav_nc(settings), status, CALLERS.nodes)
        if not status and not want:
            return
    if CALLERS.set_want(want):
        views_changed()


def callers_loop():
    while True:
        CALLERS.asked.wait()
        while True:
            CALLERS.asked.clear()
            try:
                callers_step()
            except Exception as e:
                log("callers: %s", e)
            if not CALLERS.on() and not CALLERS.nets():
                break
            CALLERS.asked.wait(CALLERS_STEP_SEC)


NC_SKIP_TGS = {"4000"}
NC_SYNC_SEC = 60


def nc_key(name):
    return str(name).upper().replace(" ", "_").replace("+", "PLUS")


def tuner_name(src="nc"):
    return "Node Talker" if src == "nt" else "Node Controller"


def fav_lines(path):
    path = path or NC_CONF
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read(1024 * 1024)
    except OSError:
        return None
    out, section = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and "]" in line:
            section = line[1:line.index("]")].strip().upper()
            continue
        if section and "|" in line:
            out.append((section, [x.strip() for x in line.split("|")]))
    return out


def read_nc_favorites(path=None):
    lines = fav_lines(path)
    if lines is None:
        return None
    lists, servers = OrderedDict(), []
    for section, parts in lines:
        if section == "DMR_SERVERS":
            if len(parts) >= 3 and parts[0]:
                servers.append({"name": parts[0][:40], "address": parts[2][:120],
                                "url": parts[3][:300] if len(parts) > 3 else ""})
            continue
        if section not in ("STFU", "DMR", "ASL", "SVX") and not section.startswith("DMR_"):
            continue
        tg = parts[1] if len(parts) > 1 else ""
        if not tg.isdigit() or not int(tg):
            continue
        tg = str(int(tg))
        if tg in NC_SKIP_TGS and section not in ("ASL", "SVX"):
            continue
        got = lists.setdefault(section, [])
        if tg not in got:
            got.append(tg)
    return {"lists": lists, "servers": servers}


def fav_nc(settings=None):
    return read_nc_favorites(NC_CONF)


FAV_MAX = 200
FAV_SECTIONS = {"STFU": "STFU", "DMR": "DMR", "ASL": "ASL", "ECHO": "EchoLink", "SVX": "SVX", "YSF": "YSF",
                "P25": "P25", "NXDN": "NXDN", "DSTAR": "DSTAR", "XLX": "DSTAR", "M17": "M17", "ZELLO": "ZELLO",
                "FCS": "FCS"}
FAV_DVS = ("STFU", "DMR", "YSF", "P25", "NXDN", "DSTAR")


def _fav_num(mode, val):
    v = str(val or "").strip()
    if mode in ("ASL", "EchoLink", "SVX", "STFU", "DMR", "P25", "NXDN"):
        return str(int(v)) if v.isdigit() and len(v) <= 9 and int(v) else ""
    if mode == "ZELLO":
        return v[:60]
    if mode == "FCS":
        return fcs_num(v)
    if mode == "YSF" and ":" in v:
        return v[:64] if all(ch.isalnum() or ch in "-_.:[]" for ch in v) else ""
    v = v.upper()
    return v[:24] if v and all(ch.isalnum() or ch in " -_#." for ch in v) else ""


def fav_dash_urls(*vals):
    out = []
    for v in vals:
        for piece in re.split(r"[,;\s]+", str(v or "")):
            u = fav_dash_url(piece)
            if u and u not in out:
                out.append(u)
    return out


def fav_dash_url(v):
    v = str(v or "").strip()
    if v.startswith(("http://", "https://")):
        return v[:300]
    host = v.rstrip("/")
    name = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    if "." in name and len(host) <= 253 and all(ch.isalnum() or ch in ".-:" for ch in host) and \
            not name.startswith((".", "-")) and (host == name or host.rsplit(":", 1)[1].isdigit()):
        return "http://" + host
    return ""


def fav_items(path=None):
    lines = fav_lines(path)
    if lines is None:
        return None
    servers, rows = {}, []
    for section, parts in lines:
        if section == "DMR_SERVERS":
            if len(parts) >= 3 and parts[0]:
                servers.setdefault(nc_key(parts[0]), parts[0][:40])
            continue
        parts = [x for x in parts if "=" not in x or x.lower().startswith(("http://", "https://"))]
        if len(parts) < 2:
            continue
        rows.append((section, parts))
    out, seen = [], set()
    for section, parts in rows:
        name, val, module, net = parts[0], parts[1], "", ""
        if section.startswith("DMR_") and section != "DMR_SERVERS":
            net = servers.get(section[4:])
            if not net:
                continue
            mode = "DMR"
        else:
            mode = FAV_SECTIONS.get(section)
        if not mode or not name or name.lower() == "blank" or val in ("", "000000"):
            continue
        ref = ""
        if mode == "YSF":
            ref = ysf_ref(name)
        urls = []
        if mode in ("YSF", "DSTAR", "P25", "NXDN", "FCS") and len(parts) >= 3:
            urls = fav_dash_urls(*parts[2:])
        if mode == "M17":
            if len(parts) >= 4:
                module = parts[2].upper()[:4] or "@ALL"
                if len(parts) >= 5:
                    urls = fav_dash_urls(*parts[4:])
                if any(ch.isalpha() for ch in parts[3]):
                    urls += [u for u in fav_dash_urls(parts[3])
                             if urllib.parse.urlsplit(u).netloc not in [urllib.parse.urlsplit(x).netloc for x in urls]]
            else:
                val, module = name, "@ALL"
        num = _fav_num(mode, val)
        if not num or (mode in FAV_DVS and num in NC_SKIP_TGS):
            continue
        key = (mode, num.upper(), net.lower(), module)
        if key in seen:
            continue
        seen.add(key)
        item = {"mode": mode, "num": num, "label": _clean_text(name, 40) or num, "net": net, "module": module}
        if urls:
            item["url"] = urls[0]
            item["urls"] = urls
        if ref:
            item["ref"] = ref
        if mode == "DSTAR":
            item["ref"], item["dmod"] = dstar_split(num)
        out.append(item)
        if len(out) >= FAV_MAX:
            break
    return out


REF_MODES = ("M17", "YSF", "DSTAR", "P25", "NXDN", "FCS")
FILL_LATER = ("FCS", "EchoLink")
LIST_LATER = {"EchoLink": "aslnodes"}
FAV_NET_TYPES = {"ASL": "aslnodes", "SVX": "svx", "M17": "m17", "YSF": "ysf", "DSTAR": "dstar", "P25": "p25",
                 "NXDN": "nxdn", "FCS": "fcs"}
NET_FAV_MODES = ("STFU", "DMR", "ASL", "EchoLink", "SVX", "YSF", "P25", "NXDN", "DSTAR", "M17", "FCS")
NET_FAV_MAX = 200
FAV_LINKS_MAX = 6
FAV_INDEX_MAX = MAX_NETWORKS * NET_FAV_MAX


def fav_key(it):
    return "%s|%s|%s" % (it["mode"], it["num"].upper(), it.get("module") or "")


def fav_links(v, label):
    pieces = v if isinstance(v, list) else [v]
    out = []
    for x in pieces[:FAV_LINKS_MAX * 2]:
        if not isinstance(x, str):
            continue
        for piece in re.split(r"[,;\s]+", x):
            if not piece:
                continue
            u = fav_dash_url(piece)
            if not u or not m17_good_url(u):
                raise SettingsError("%s: %s is not a web address" % (label, piece[:60]))
            if u not in out:
                out.append(u)
    if len(out) > FAV_LINKS_MAX:
        raise SettingsError("%s: at most %d links" % (label, FAV_LINKS_MAX))
    return out


def m17_module(v):
    m = str(v or "").strip().upper()
    if m in ("", "ALL", "@ALL"):
        return "@ALL"
    return m if len(m) == 1 and "A" <= m <= "Z" else ""


def check_fav(x, label):
    if not isinstance(x, dict):
        raise SettingsError("%s: a favorite is not an object" % label)
    mode = x.get("mode")
    if mode not in NET_FAV_MODES:
        raise SettingsError("%s: unknown favorite mode" % label)
    num = _fav_num(mode, x.get("num"))
    if not num:
        raise SettingsError("%s: %s is not a valid %s number" % (label, _clean_text(x.get("num"), 24) or "(empty)",
                                                                 FAV_MODE_NAMES.get(mode, mode)))
    module = ""
    if mode == "M17":
        module = m17_module(x.get("module"))
        if not module:
            raise SettingsError("%s: an M17 module is a letter A-Z or @ALL" % label)
    net = _clean_text(x.get("net"), 40) if mode == "DMR" else ""
    name = _clean_text(x.get("label"), 40) or (num if not module or module == "@ALL" else num + " " + module)
    return {"mode": mode, "num": num, "module": module, "net": net, "label": name,
            "links": fav_links(x.get("links"), "%s, %s" % (label, name))}


FAV_MODE_NAMES = {"STFU": "talkgroup", "DMR": "talkgroup", "ASL": "node", "EchoLink": "node", "SVX": "talkgroup", "YSF": "reflector",
                  "P25": "talkgroup", "NXDN": "talkgroup", "DSTAR": "reflector", "M17": "reflector",
                  "FCS": "room"}


def check_net_favs(v, label):
    if v in (None, ""):
        return []
    if not isinstance(v, list):
        raise SettingsError("%s: favorites must be a list" % label)
    if len(v) > NET_FAV_MAX:
        raise SettingsError("%s: at most %d favorites" % (label, NET_FAV_MAX))
    out, seen = [], set()
    for x in v:
        f = check_fav(x, label)
        key = (f["mode"], f["num"].upper(), f["net"].lower(), f["module"])
        if key in seen:
            continue
        seen.add(key)
        out.append(f)
    return out


def fav_full(f):
    it = {"mode": f["mode"], "num": f["num"], "label": f.get("label") or f["num"], "net": f.get("net") or "",
          "module": f.get("module") or ""}
    links = list(f.get("links") or [])
    if links:
        it["url"] = links[0]
        it["urls"] = links
    if it["mode"] == "YSF":
        r = ysf_ref(it["label"])
        if r:
            it["ref"] = r
    if it["mode"] == "DSTAR":
        it["ref"], it["dmod"] = dstar_split(it["num"])
    if it["mode"] == "FCS":
        it["ref"] = fcs_ref(it["num"])
    return it


def ref_key(it):
    if it["mode"] == "DSTAR":
        return dstar_split(it["num"])[0]
    if it["mode"] == "FCS":
        return fcs_ref(it["num"])
    return it["num"].upper()


def net_kind(nid, nd):
    t = nd.get("type")
    if nid == "brandmeister" or (t == "bm" and not nd.get("nc_group")):
        return "STFU"
    if t == "aslnodes":
        return "ASL"
    if t == "svx":
        return "SVX"
    if t in BOARD_TYPES:
        return t.upper()
    return "DMR"


def stored_fav(it, net=None):
    links = list(it.get("urls") or [])
    if not links and it["mode"] == "M17" and M17_DASH.get(it["num"].upper()):
        links = [M17_DASH[it["num"].upper()]]
    return {"mode": it["mode"], "num": it["num"], "module": it.get("module") or "",
            "net": it.get("net") or "" if net is None else net, "label": it["label"], "links": links[:FAV_LINKS_MAX]}


def nc_offer(nid, nd, items, fav):
    kind = net_kind(nid, nd)
    out = []
    names = None
    for it in items or []:
        if it["mode"] != kind and not (kind == "ASL" and it["mode"] == "EchoLink"):
            continue
        if kind == "DMR":
            if names is None:
                names = [x.get("name", "").strip() for x in tune_servers(nid, nd, fav)]
            if it["net"]:
                if it["net"].strip().lower() not in [n.lower() for n in names]:
                    continue
                f = stored_fav(it)
            else:
                f = dict(stored_fav(it, names[0] if names else ""), general=True)
        else:
            if kind in REF_MODES and nd.get("reflector") and ref_key(it) != nd["reflector"].upper():
                continue
            f = stored_fav(it)
        out.append(f)
    return out[:NET_FAV_MAX]


def net_fav_items(settings):
    out = []
    for nid, nd in settings["networks"].items():
        if not nd.get("enabled"):
            continue
        for f in nd.get("favs") or []:
            it = fav_full(f)
            it["nets"] = [nid]
            tg = echo_node(it["num"]) if it["mode"] == "EchoLink" else it["num"]
            if filter_hit(settings, nid, {"tg": tg, "mod": it.get("module"), "name": it["label"], "tgname": it["label"]}):
                it["m"] = 1
            out.append(it)
    return out


def reflector_id(mode, ref, nets):
    base = "".join(ch if ch.isalnum() else "-" for ch in ref.lower()).strip("-")
    pre = FAV_NET_TYPES[mode] + "-"
    if base.startswith(pre):
        base = base[len(pre):]
    root = (pre + base)[:21].strip("-") or pre.strip("-")
    nid, n = root, 2
    while nid in nets or nid in DEFAULT_NETWORKS:
        nid = "%s-%d" % (root, n)
        n += 1
    return nid


def reflector_name(mode, ref, its):
    if len(its) == 1 and mode in ("YSF", "P25", "NXDN"):
        return its[0]["label"][:24]
    if mode in ("DSTAR", "FCS"):
        return ref[:24]
    if mode == "M17":
        return ref[:24]
    return (its[0]["label"] or ref)[:24]


def reflector_network(mode, ref, its):
    nd = _deepcopy(DEFAULT_NETWORKS[FAV_NET_TYPES[mode]])
    nd.update({"name": reflector_name(mode, ref, its), "reflector": ref, "tgs": "", "enabled": True,
               "favs": [stored_fav(it) for it in its][:NET_FAV_MAX]})
    return nd


def apply_old_from(favs, over):
    for f in favs:
        v = over.get(fav_key(f))
        if v and f["mode"] in REF_MODES:
            u = fav_dash_url(v)
            if u and m17_good_url(u) and u not in f["links"]:
                f["links"] = ([u] + f["links"])[:FAV_LINKS_MAX]


def fill_favs_once(settings, fav=None):
    if settings.get("favs_filled"):
        return fill_later(settings)
    items = fav_items(NC_CONF)
    if items is None:
        return False
    fav = fav if fav is not None else read_nc_favorites(NC_CONF)
    nets = settings["networks"]
    over = settings.pop("lh_from", None) or {}
    make_reflectors(settings, items, REF_MODES)
    for nid, nd in nets.items():
        if nd.get("reflector") or (net_kind(nid, nd) in REF_MODES and nid in DEFAULT_NETWORKS):
            continue
        nd["favs"] = [f for f in nc_offer(nid, nd, items, fav) if not f.get("general")]
    for nd in nets.values():
        apply_old_from(nd.get("favs") or [], over)
    settings["favs_filled"] = True
    settings["favs_more"] = list(FILL_LATER)
    log_event("Favorites: filled once from Node Controller (%d reflector entries made)" % sum(
        1 for nd in nets.values() if nd.get("reflector")))
    return True


def fill_later(settings):
    todo = [m for m in FILL_LATER if m not in (settings.get("favs_more") or [])]
    if not todo:
        return False
    items = fav_items(NC_CONF)
    if items is None:
        return False
    made = make_reflectors(settings, items, [m for m in todo if m not in LIST_LATER])
    settings["favs_more"] = [m for m in FILL_LATER if m in (settings.get("favs_more") or []) or m in todo]
    for mode in [m for m in todo if m in LIST_LATER]:
        n = add_list_favs(settings, items, mode)
        log_event("Favorites: %s filled once from Node Controller (%d added)" % (mode, n) if n else
                  "Favorites: no %s favorites in Node Controller" % mode)
    for mode in [m for m in todo if m not in LIST_LATER]:
        n = sum(1 for nd in settings["networks"].values() if nd.get("reflector") and nd.get("type") == FAV_NET_TYPES[mode])
        log_event("Favorites: %s filled once from Node Controller (%d entr%s made)" % (
            mode, n, "y" if n == 1 else "ies") if mode in made or n else
            "Favorites: no %s favorites in Node Controller" % mode)
    return True


def add_list_favs(settings, items, mode):
    add = [stored_fav(it) for it in items if it["mode"] == mode]
    n = 0
    for nd in settings["networks"].values():
        if nd.get("type") != LIST_LATER[mode] or nd.get("reflector"):
            continue
        favs = nd.setdefault("favs", [])
        have = {(f.get("mode"), str(f.get("num"))) for f in favs}
        for f in add:
            if (f["mode"], f["num"]) not in have and len(favs) < NET_FAV_MAX:
                favs.append(dict(f))
                have.add((f["mode"], f["num"]))
                n += 1
        nd["tgs"] = own_tgs(nd)
    return n


def make_reflectors(settings, items, modes):
    nets = settings["networks"]
    groups = OrderedDict()
    for it in items:
        if it["mode"] in modes:
            groups.setdefault((it["mode"], ref_key(it)), []).append(it)
    made = OrderedDict()
    have = {(net_kind(n, d), str(d.get("reflector") or "").upper()) for n, d in nets.items() if d.get("reflector")}
    for (mode, ref), its in groups.items():
        if (mode, ref) in have or len(nets) >= MAX_NETWORKS:
            continue
        nid = reflector_id(mode, ref, nets)
        nets[nid] = reflector_network(mode, ref, its)
        made.setdefault(mode, nid)
    dropped = settings.setdefault("dropped", [])
    for mode, first in made.items():
        old = FAV_NET_TYPES[mode]
        od = nets.get(old)
        if od is None or od.get("reflector") or split_list(od.get("tgs")) or od.get("favs"):
            continue
        del nets[old]
        if old not in dropped:
            dropped.append(old)
        settings["slots"] = [first if x == old else x for x in settings["slots"]]
    return made


def fav_auto_from(it, feed=None, hosts=None):
    if m17_good_url(it.get("url")):
        return it["url"]
    cls = BOARD_FEEDS.get(it["mode"])
    watch = cls.watch_list([it]) if cls else []
    if not watch:
        return ""
    feed = feed or cls("fav", {})
    key, info = watch[0]
    return feed.guess_url(key[0], info, feed.hosts() if hosts is None else hosts)


AUTO_LINK_SEC = 600
_AUTO_LINKS = {}
_AUTO_LOCK = threading.Lock()


def auto_links(nets, now=None):
    now = time.monotonic() if now is None else now
    out, feeds = {}, {}
    with _AUTO_LOCK:
        for k in [k for k, v in _AUTO_LINKS.items() if now - v[0] > AUTO_LINK_SEC]:
            del _AUTO_LINKS[k]
        for nid, nd in nets.items():
            if net_kind(nid, nd) not in REF_MODES:
                continue
            row = []
            for f in nd.get("favs") or []:
                if f.get("links"):
                    row.append("")
                    continue
                key = (f["mode"], f["num"].upper(), f.get("module") or "")
                hit = _AUTO_LINKS.get(key)
                if hit is None:
                    try:
                        if f["mode"] not in feeds:
                            cls = BOARD_FEEDS.get(f["mode"])
                            fd = cls("fav", {}) if cls else None
                            feeds[f["mode"]] = (fd, fd.hosts() if fd else {})
                        fd, hosts = feeds[f["mode"]]
                        url = fav_auto_from(fav_full(f), fd, hosts) if fd else ""
                    except Exception:
                        url = ""
                    hit = _AUTO_LINKS[key] = (now, url)
                row.append(hit[1])
            out[nid] = row
    return out


def fav_snapshot(settings):
    favs = settings.get("favs") or DEFAULT_FAVS
    return {"column": favs.get("column", True) is not False, "tuner": current_tuner(),
            "found": os.path.exists(NC_CONF), "items": net_fav_items(settings)}


HU_WORDS = ("hamunited", "hams united", "ham united", "hamsunited")
KNOWN_NETS = (
    ("brandmeister", "BrandMeister", ("brandmeister",), "https://brandmeister.network/?page=lh"),
    ("tgif", "TGIF", ("tgif",), "https://prime.tgif.network/lastheard-v3.php"),
    ("freedmr", "FreeDMR", ("freedmr",), "https://freedmr.uk/global-last-heard/"),
    ("dmrplus", "DMR+", ("dmr+", "dmrplus", "dmr-plus", "dmr_plus"), ""),
    ("amcomm", "AmComm", ("amcomm",), "https://amcomm.network/dashboards"),
    ("qrm", "QRM", ("qrm",), "https://kc3ol.net/last_heard"),
    ("freestar", "FreeSTAR", ("freestar", "system x", "systemx"), "https://dmr.freestar.network/dashboard"),
    ("quadnet", "QuadNet", ("quadnet", "openquad"), "https://openquad.net/last.php"),
    ("hamunited", "Ham United", HU_WORDS, "http://hamunited.com/"),
)
PLACEHOLDER_HOSTS = ("example.com", "example.org", "example.net", "example", "invalid", "localhost")


def _srv_host(address):
    a = str(address or "").strip().lower()
    if a.startswith("["):
        return a[1:].split("]", 1)[0]
    return a.rsplit(":", 1)[0] if a.count(":") == 1 else a


def is_placeholder(srv):
    h = _srv_host(srv.get("address"))
    return not h or any(h == x or h.endswith("." + x) for x in PLACEHOLDER_HOSTS)


def net_group(srv):
    text = (srv.get("name", "") + " " + srv.get("address", "")).lower()
    for gid, label, words, _url in KNOWN_NETS:
        if any(w in text for w in words):
            return gid, label
    h = _srv_host(srv.get("address"))
    try:
        ipaddress.ip_address(h)
        h = ""
    except ValueError:
        pass
    if h and "." in h:
        base = ".".join(h.split(".")[-2:])
        gid = "".join(ch for ch in base.split(".")[0] if ch.isalnum())[:16]
        if gid:
            return gid, srv.get("name") or base
    gid = "".join(ch for ch in srv.get("name", "").lower() if ch.isalnum())[:16]
    return (gid or "dmr"), srv.get("name") or "DMR"


def nc_groups(fav):
    out = OrderedDict()
    hosts = {}
    for srv in (fav or {}).get("servers", []):
        if is_placeholder(srv):
            continue
        h = _srv_host(srv.get("address"))
        gid, label = hosts.get(h) or net_group(srv)
        hosts.setdefault(h, (gid, label))
        g = out.setdefault(gid, {"id": gid, "label": label, "servers": [], "url": ""})
        g["servers"].append(srv)
        if not g["url"] and srv.get("url", "").startswith(("https://", "http://")):
            g["url"] = srv["url"]
    for gid, label, _w, url in KNOWN_NETS:
        if gid in out and not out[gid]["url"]:
            out[gid]["url"] = url
    return out


def group_net_id(gid):
    if gid == "tgif":
        return "tgif"
    if any(w.replace(" ", "") == gid for w in HU_WORDS):
        return "hamsunited"
    return ("dmr-" + gid)[:24]


def nc_choices(fav):
    out = [{"id": "STFU", "label": "STFU (BrandMeister)"}, {"id": "DMR", "label": "DMR (general list)"},
           {"id": "ASL", "label": "AllStar favorites"}]
    for gid, g in nc_groups(fav).items():
        out.append({"id": "NET_" + gid.upper(), "label": "Every %s server" % g["label"]})
    for srv in (fav or {}).get("servers", []):
        if is_placeholder(srv):
            continue
        out.append({"id": "DMR_" + nc_key(srv["name"]), "label": "DMR server " + srv["name"]})
    for c in out:
        c["tgs"] = nc_numbers(fav, [c["id"]]) if fav else []
    return out


def nc_numbers(fav, picks):
    if not fav:
        return []
    want = []
    groups = None
    for pk in picks or []:
        if pk == "TGIF" or pk.startswith("NET_"):
            groups = groups if groups is not None else nc_groups(fav)
            g = groups.get("tgif" if pk == "TGIF" else pk[4:].lower())
            for srv in (g or {}).get("servers", []):
                want.append("DMR_" + nc_key(srv["name"]))
        else:
            want.append(pk)
    out = []
    for key in want:
        for tg in fav["lists"].get(key, []):
            if tg not in out:
                out.append(tg)
    return out


GROUP_FEEDS = {"freestar": ("fdmr", "https://dmr.freestar.network/dashboard"),
               "quadnet": ("fdmr", "https://%s/dashboard/"),
               "amcomm": ("fdmr", "http://%s/"),
               "adn": ("fdmr", "https://%s/ws"),
               "freedmr": ("html", "https://freedmr-lh.gb7fr.org.uk/?limit=25")}


def group_feed(g):
    typ, url = GROUP_FEEDS.get(g["id"], ("", ""))
    if "%s" in url:
        host = next((h for h in (_srv_host(x.get("address")) for x in g.get("servers", []))
                     if h and "." in h and all(ch.isalnum() or ch in ".-" for ch in h)), "")
        url = url % host if host else ""
    return (typ, url) if url else None


def nc_network(g, base):
    nd = _deepcopy(base)
    nd.update({"name": g["label"][:24], "enabled": True, "auto": True, "nc_group": g["id"],
               "nc_lists": ["NET_" + g["id"].upper()], "tgs": ""})
    if g["id"] != "brandmeister":
        nd.update({"type": "json", "url": "", "tg_names_url": ""})
        if g["id"] not in HU_WORDS:
            nd["tz"] = ""
        feed = group_feed(g)
        if feed:
            nd.update({"type": feed[0], "url": feed[1]})
    return nd


def nc_networks(settings, fav):
    groups = nc_groups(fav)
    nets = settings["networks"]
    skip = settings.get("nc_skip") or []
    changed = False
    for gid, g in groups.items():
        nid = group_net_id(gid)
        old = nets.get(nid)
        feed = group_feed(g)
        if old and old.get("auto") and old.get("type") == "json" and not old.get("url") and feed:
            old.update({"type": feed[0], "url": feed[1]})
            log_event("%s: reads %s" % (old.get("name") or nid, feed[1]))
            changed = True
        if nid in nets or gid in skip or len(nets) >= MAX_NETWORKS:
            continue
        base = DEFAULT_NETWORKS["brandmeister"] if gid == "brandmeister" else DEFAULT_NETWORKS["hamsunited"]
        nets[nid] = nc_network(g, base)
        changed = True
    for nid in [n for n, nd in nets.items() if nd.get("auto") and (nd.get("nc_group") not in groups
                                                                     or group_net_id(nd.get("nc_group")) != n)]:
        del nets[nid]
        settings["slots"] = [x if x != nid else "" for x in settings["slots"]]
        if not any(settings["slots"]):
            settings["slots"] = list(DEFAULT_SLOTS)
        changed = True
    return changed


START_FAVS = {"tgif": (("31665", "TGIF The Mothership"),),
              "hamsunited": (("1", "HU-DMR Main"), ("3100", "USA"), ("91", "Worldwide"))}


def seed_favs(settings, fav):
    if settings.get("seeded"):
        return False
    settings["seeded"] = True
    for nid, tgs in START_FAVS.items():
        nd = settings["networks"].get(nid)
        if not nd or nd.get("favs"):
            continue
        names = [x.get("name", "") for x in tune_servers(nid, nd, fav)] if fav else []
        nd["favs"] = [{"mode": "DMR", "num": n, "module": "", "net": names[0] if names else "", "label": label,
                       "links": []} for n, label in tgs]
        log_event("Favorites: %s starts with %s" % (nd.get("name") or nid, ", ".join(n for n, _ in tgs)))
    return True


def clear_old_zones(settings):
    changed = False
    for nid, nd in settings["networks"].items():
        if nd.get("auto") and nd.get("nc_group") not in HU_WORDS and nd.get("tz") == DEFAULT_NETWORKS["hamsunited"]["tz"]:
            nd["tz"] = ""
            log_event("Settings: %s had Ham United's time zone; cleared" % (nd.get("name") or nid))
            changed = True
    return changed


def nc_fill(settings, fav=None):
    changed = clear_old_zones(settings)
    fav = fav if fav is not None else fav_nc(settings)
    if fav is None:
        changed = seed_favs(settings, None) or changed
        return tidy_all(settings) or changed
    changed = nc_networks(settings, fav) or changed
    if fill_favs_once(settings, fav):
        changed = True
    if seed_favs(settings, fav):
        changed = True
    if tidy_all(settings):
        changed = True
    return changed



def nc_sync_step(mem):
    try:
        st = os.stat(NC_CONF)
        stamp = (NC_CONF, st.st_mtime_ns, st.st_size)
    except OSError:
        return
    seen, failed = mem.get("seen"), mem.get("failed", False)
    if stamp == seen and not failed:
        return
    mem["seen"] = stamp
    if seen is not None and stamp != seen:
        HUB.broadcast({"e": "cfg"})
    try:
        with SETTINGS_LOCK:
            with HUB.lock:
                s = _deepcopy(HUB.settings)
            if nc_fill(s):
                write_settings(s)
                apply_settings(s)
                log_event("Settings: talkgroups updated from Node Controller's favorites")
        mem["failed"] = False
    except Exception as e:
        if not failed or stamp != seen:
            log("nc sync: %s; trying again every minute", e)
        mem["failed"] = True


def nc_sync_loop():
    mem = {}
    while True:
        time.sleep(NC_SYNC_SEC)
        nc_sync_step(mem)


NC_KEY_PATH = os.environ.get("LASTHEARD_NC_KEY", "/etc/asl_dvs/local_api.key")
NT_CONF = os.environ.get("LASTHEARD_NT_CONF", "/etc/asl_dvs/nodetalker.conf")
NT_FAV_CONF = os.environ.get("LASTHEARD_NT_FAV", "/etc/asl_dvs/nodetalker_favorites.conf")
TUNER_PROBE_SEC = 1.0
NC_TUNE_TIMEOUT = 220
NC_TUNE_GAP = 2.0
_TUNE_LOCK = threading.Lock()
_TUNE_LAST = [-1e9]
TUNE_STATUS_SEC = 10
_TUNE_STATUS = {"at": -1e9, "v": {}, "src": "nc"}
_TUNE_STATUS_LOCK = threading.Lock()


def nc_port(path=None):
    env = os.environ.get("LASTHEARD_NC_PORT", "")
    if env.isdigit() and 0 < int(env) < 65536:
        return int(env)
    try:
        with open(path or NC_CONF, "r", encoding="utf-8", errors="replace") as f:
            text = f.read(1024 * 1024)
    except OSError:
        return 8989
    section = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and "]" in line:
            section = line[1:line.index("]")].strip().upper()
            continue
        if section == "CONFIG" and "=" in line:
            k, v = line.split("=", 1)
            if k.strip().lower() == "port" and v.strip().isdigit() and 0 < int(v.strip()) < 65536:
                return int(v.strip())
    return 8989


def _read_nc_key():
    try:
        with open(NC_KEY_PATH, "r", encoding="ascii", errors="replace") as f:
            return f.read(256).strip()
    except OSError:
        return ""


def nc_local_key():
    key = _read_nc_key()
    if len(key) >= 32:
        return key
    key = secrets.token_hex(32)
    try:
        os.makedirs(os.path.dirname(NC_KEY_PATH), exist_ok=True)
        fd = os.open(NC_KEY_PATH, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(key + "\n")
        return key
    except FileExistsError:
        return _read_nc_key()
    except OSError:
        return ""


def nc_call(body, timeout=25):
    key = nc_local_key()
    if not key:
        return None
    try:
        conn = http.client.HTTPConnection("127.0.0.1", nc_port(), timeout=timeout)
        try:
            conn.request("POST", "/api/local/action", json.dumps(body),
                         {"Content-Type": "application/json", "X-ASL-DVS-Local-Key": key})
            resp = conn.getresponse()
            raw = resp.read(65536)
        finally:
            conn.close()
    except (OSError, http.client.HTTPException):
        return None
    if resp.status in (404, 405):
        return {"ok": False, "old": True, "message": "This Node Controller is too old to take tune requests"}
    try:
        d = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        d = None
    if not isinstance(d, dict):
        return {"ok": False, "message": "Node Controller answered HTTP %d" % resp.status}
    return {"ok": bool(d.get("ok")), "message": str(d.get("message", ""))[:400]
            or "Node Controller answered HTTP %d" % resp.status}


def nt_port(path=None):
    port, https = 8993, True
    env = os.environ.get("LASTHEARD_NT_PORT", "")
    if env.isdigit() and 0 < int(env) < 65536:
        port = int(env)
    try:
        with open(path or NT_CONF, "r", encoding="utf-8", errors="replace") as f:
            text = f.read(256 * 1024)
    except OSError:
        return port, https
    section = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and "]" in line:
            section = line[1:line.index("]")].strip().lower()
            continue
        if section != "nodetalker" or "=" not in line or line.startswith(("#", ";")):
            continue
        k, v = [x.strip() for x in line.split("=", 1)]
        k = k.lower()
        if k == "port" and v.isdigit() and 0 < int(v) < 65536 and not env:
            port = int(v)
        elif k == "https":
            https = v.lower() not in ("0", "no", "false", "off")
    return port, https


def nt_call(body, timeout=25):
    key = nc_local_key()
    if not key:
        return None
    port, https = nt_port()
    try:
        if https:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            conn = http.client.HTTPSConnection("127.0.0.1", port, timeout=timeout, context=ctx)
        else:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        try:
            conn.request("POST", "/api/local/action", json.dumps(body),
                         {"Content-Type": "application/json", "X-ASL-DVS-Local-Key": key})
            resp = conn.getresponse()
            raw = resp.read(65536)
        finally:
            conn.close()
    except (OSError, http.client.HTTPException, ssl.SSLError):
        return None
    if resp.status in (404, 405):
        return {"ok": False, "old": True,
                "message": "This Node Talker is too old to take tune requests (it needs 0.17.11 or later)"}
    try:
        d = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        d = None
    if not isinstance(d, dict):
        return {"ok": False, "message": "Node Talker answered HTTP %d" % resp.status}
    return {"ok": bool(d.get("ok")), "message": str(d.get("message") or d.get("error") or "")[:400]
            or "Node Talker answered HTTP %d" % resp.status}


def port_up(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=TUNER_PROBE_SEC).close()
        return True
    except OSError:
        return False


def pick_tuner():
    if port_up(nc_port()):
        return "nc"
    if port_up(nt_port()[0]):
        return "nt"
    return ""


def nt_dmr_nets(path=None):
    try:
        with open(path or NT_FAV_CONF, "r", encoding="utf-8", errors="replace") as f:
            text = f.read(1024 * 1024)
    except OSError:
        return []
    out, section = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and "]" in line and "|" not in line:
            section = line[1:line.index("]")].strip().upper()
            continue
        if section == "DMR_SERVERS" and "|" in line:
            parts = [x.strip() for x in line.split("|")]
            if len(parts) >= 3 and parts[0]:
                out.append({"name": parts[0][:40], "address": parts[2][:120]})
    return out


def _addr_key(a):
    return " ".join(str(a or "").split()).lower().rstrip("/")


def nt_body(body, nets=None):
    a = body.get("action")
    label = body.get("name") or ""
    if a == "connect":
        out = {"mode": body.get("mode") or "ASL", "num": body.get("node")}
    elif a == "svx-tune":
        out = {"mode": "SVX", "num": body.get("tg")}
    elif a == "m17-connect":
        out = {"mode": "M17", "num": body.get("reflector"), "module": body.get("module") or "@ALL"}
    elif a == "dvs-tune":
        out = {"mode": body.get("mode"), "num": body.get("tg")}
        net = body.get("net")
        if out["mode"] == "DMR" and isinstance(net, dict):
            nets = nt_dmr_nets() if nets is None else nets
            want = _addr_key(net.get("address"))
            hit = next((x for x in nets if want and _addr_key(x["address"]) == want), None) or next(
                (x for x in nets if x["name"].strip().lower() == str(net.get("name") or "").strip().lower()), None)
            if hit is None:
                return None, ("Node Talker has no DMR network for %s (%s) - add it to Node Talker's DMR networks."
                              % (net.get("name") or "?", net.get("address") or "?"))
            out["net"] = hit["name"]
    else:
        return None, "Node Talker cannot do that tune."
    out.update(action="fav-tune", label=label)
    return out, ""


def nt_status():
    r = nt_call({"action": "tune-status"}, timeout=10)
    if not r or not r.get("ok"):
        return {}
    try:
        d = json.loads(r["message"])
    except ValueError:
        return {}
    if not isinstance(d, dict):
        return {}
    mode = str(d.get("mode") or "").upper()
    target = str(d.get("target") or "")
    tune = str(d.get("tune") or "").strip()
    out = {"tuner": "nt", "mode": mode, "page": mode, "target": target, "links": d.get("links") or []}
    parts = target.split("|")
    if mode in ("STFU", "DMR", "YSF", "P25", "NXDN", "DSTAR"):
        out["fav"] = tune or (parts[-1] if len(parts) > 1 else "")
    if mode == "DMR" and len(parts) >= 3:
        out["server"] = parts[1]
    if mode == "SVX":
        out["svx_tg"] = tune or (parts[-1] if len(parts) > 1 else "")
    if mode in ("ASL", "ECHOLINK", "M17", "ZELLO"):
        out["num"] = parts[-1] if len(parts) > 1 else tune
    return out


def tuner_call(src, body, timeout=25):
    return nt_call(body, timeout) if src == "nt" else nc_call(body, timeout)


def tune_servers(nid, nd, fav):
    if nid == "hamsunited":
        return [s for s in (fav or {}).get("servers", []) if not is_placeholder(s)
                and any(w in (s.get("name", "") + " " + s.get("address", "")).lower() for w in HU_WORDS)]
    gid = nd.get("nc_group") or ("tgif" if nid == "tgif" else "")
    if not gid:
        return []
    g = nc_groups(fav).get(gid)
    return list(g["servers"]) if g else []


def tune_plan(nid, nd, fav):
    if not isinstance(nd, dict) or not nd.get("enabled"):
        return None
    t = nd.get("type")
    if fav is None:
        return None
    if t == "aslnodes":
        nodes = list(fav["lists"].get("ASL", []))
        return {"kind": "asl", "label": "AllStar", "only": nodes} if nodes else None
    if t == "svx":
        tgs = list(fav["lists"].get("SVX", []))
        return {"kind": "svx", "label": "SvxLink", "only": tgs} if tgs else None
    if nid == "brandmeister":
        return {"kind": "stfu", "label": "STFU"}
    servers = tune_servers(nid, nd, fav)
    if not servers:
        return None
    return {"kind": "dmr", "label": nd.get("name") or nid, "servers": servers}


def tune_info(settings, fav=None):
    fav = fav if fav is not None else fav_nc(settings)
    out = {}
    for nid, nd in settings["networks"].items():
        p = tune_plan(nid, nd, fav)
        if p:
            out[nid] = {"kind": p["kind"], "label": p["label"]}
            if "only" in p:
                out[nid]["only"] = p["only"]
    return out


def cached_status(src="nc"):
    with _TUNE_STATUS_LOCK:
        if time.monotonic() - _TUNE_STATUS["at"] < TUNE_STATUS_SEC:
            return _TUNE_STATUS["v"]
        who = pick_tuner()
        v = nt_status() if who == "nt" else dvs_status() if who == "nc" else {}
        _TUNE_STATUS.update(at=time.monotonic(), v=v, src=who or "nc")
        return v


def current_tuner():
    return tuner_name(_TUNE_STATUS.get("src") or "nc")


def tune_now(settings, fav, status):
    page = str((status or {}).get("page") or "").upper()
    tg = str((status or {}).get("fav") or "").strip()
    svx = str((status or {}).get("svx_tg") or "").strip()
    out = {}
    tg = str(int(tg)) if tg.isdigit() and page in ("STFU", "DMR") else ""
    svx = str(int(svx)) if svx.isdigit() and page == "SVX" else ""
    if not tg and not svx:
        return out
    cur = str(status.get("server") or "").strip().lower()
    for nid, nd in settings["networks"].items():
        p = tune_plan(nid, nd, fav)
        if not p:
            continue
        if p["kind"] == "svx" and svx:
            out[nid] = svx
        elif not tg:
            continue
        elif p["kind"] == "stfu" and page == "STFU":
            out[nid] = tg
        elif p["kind"] == "dmr" and page == "DMR" and cur and \
                any(x.get("name", "").strip().lower() == cur for x in p["servers"]):
            out[nid] = tg
    return out


def fav_on(items, status):
    st = status or {}
    page = str(st.get("page") or "").upper()
    fav = str(st.get("fav") or st.get("svx_tg") or st.get("num") or "").strip()
    links = {str(x) for x in (st.get("links") or []) if str(x).isdigit()}
    server = str(st.get("server") or "").strip().lower()
    out = []
    for i, it in enumerate(items or []):
        m = it["mode"].upper()
        if m == "ASL" and it["num"] in links:
            out.append(i)
        elif m == page and fav and fav.upper() == it["num"].upper():
            if m == "DMR" and it["net"] and server and it["net"].lower() != server:
                continue
            out.append(i)
    return out


def tune_status(settings):
    fav = fav_nc(settings)
    status = cached_status()
    items = net_fav_items(settings)
    return {"ok": True, "tune": tune_info(settings, fav), "on": tune_now(settings, fav, status),
            "favs_on": fav_on(items, status), "tuner": current_tuner()}


def pick_server(servers, status):
    cur = str((status or {}).get("server") or "").strip().lower()
    addr = str((status or {}).get("address") or "").strip().lower()
    for s in servers:
        if cur and s.get("name", "").strip().lower() == cur:
            return s
    for s in servers:
        if addr and s.get("address", "").strip().lower() == addr:
            return s
    return servers[0]


FOLLOW_SEC = 2
FOLLOW_MODES = {"DSTAR": "dstar", "XLX": "dstar", "YSF": "ysf", "P25": "p25", "NXDN": "nxdn", "M17": "m17",
                "FCS": "fcs"}


def follow_state(status):
    st = status if isinstance(status, dict) else {}
    return {"page": str(st.get("page") or "").upper()[:16], "server": str(st.get("server") or "").strip()[:64],
            "fav": str(st.get("fav") or "").strip()[:16]}


def follow_tab(settings, cur, last, fav=None):
    if not last:
        return ""
    page = cur["page"]
    nets = settings.get("networks") or {}
    if page == "DMR":
        if last["page"] != "DMR" or not cur["server"]:
            return ""
        if cur["server"] == last["server"] and (not cur["fav"] or cur["fav"] == last["fav"]):
            return ""
        fav = fav if fav is not None else fav_nc(settings)
        want = cur["server"].lower()
        for nid, nd in nets.items():
            p = tune_plan(nid, nd, fav) if fav is not None else None
            if p and p["kind"] == "dmr" and any(x.get("name", "").strip().lower() == want for x in p["servers"]):
                return "net-" + nid
        return ""
    if page == last["page"]:
        return ""
    if page in FOLLOW_MODES:
        return "mode-" + FOLLOW_MODES[page]
    if page == "STFU":
        return "net-brandmeister" if "brandmeister" in nets else ""
    if page in ("ASL", "ECHO"):
        ids = [n for n, nd in nets.items() if nd.get("type") == "aslnodes"]
        ids.sort(key=lambda n: not nets[n].get("enabled"))
        return "net-" + ids[0] if ids else ""
    if page == "PHONE":
        return "page-favs"
    return ""


def follow_step(last):
    with HUB.lock:
        settings = HUB.settings
        watched = bool(HUB.clients)
    if settings.get("follow") is not True or not watched:
        return None
    status = dvs_status()
    if not status:
        return last
    cur = follow_state(status)
    tab = follow_tab(settings, cur, last)
    if tab:
        HUB.broadcast({"e": "follow", "tab": tab})
    return cur


def follow_loop():
    last = None
    while True:
        time.sleep(FOLLOW_SEC)
        try:
            last = follow_step(last)
        except Exception as e:
            log("follow: %s", e)


def dvs_status():
    r = nc_call({"action": "dvs-status"}, timeout=10)
    if not r or not r.get("ok"):
        return {}
    try:
        d = json.loads(r["message"])
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


def _tune_begin():
    if not _TUNE_LOCK.acquire(blocking=False):
        return "A tune is already running - wait for it."
    if time.monotonic() - _TUNE_LAST[0] < NC_TUNE_GAP:
        _TUNE_LOCK.release()
        return "Wait a moment between tunes."
    return ""


def _tune_end():
    _TUNE_LAST[0] = time.monotonic()
    _TUNE_STATUS["at"] = -1e9
    _TUNE_LOCK.release()


def _tune_send(body, what, kind=""):
    src = pick_tuner()
    if not src:
        log_event("Tune %s: neither Node Controller nor Node Talker is running" % what, "warn")
        return 503, {"ok": False, "error": "Neither Node Controller nor Node Talker is running - start one to tune."}
    _TUNE_STATUS["src"] = src
    if src == "nt":
        body, err = nt_body(body)
        if body is None:
            log_event("Tune %s: %s" % (what, err), "warn")
            return 409, {"ok": False, "error": err}
    who = tuner_name(src)
    r = tuner_call(src, body, timeout=NC_TUNE_TIMEOUT)
    if r is None:
        log_event("Tune %s: %s did not answer" % (what, who), "warn")
        return 503, {"ok": False, "error": "%s did not answer - is it running?" % who}
    if not r["ok"] and src == "nc" and kind == "svx" and r["message"].startswith("Unknown local action"):
        r["message"] = "This Node Controller is too old for SvxLink tunes (it needs 9.3.129 or later)."
    if not r["ok"]:
        log_event("Tune %s: %s" % (what, r["message"]), "warn")
        return 409, {"ok": False, "error": r["message"]}
    log_event("Tuned %s through %s" % (what, who), "ok")
    msg = r["message"] or ("Tuned " + what)
    return 200, {"ok": True, "message": msg + (" (through Node Talker - Node Controller is not running)" if src == "nt" else "")}


def do_tune(nid, num, name=""):
    with HUB.lock:
        nd = _deepcopy(HUB.settings["networks"].get(nid))
    if not nd:
        return 404, {"ok": False, "error": "No such network."}
    plan = tune_plan(nid, nd, fav_nc())
    if not plan:
        return 400, {"ok": False, "error": "%s cannot tune from here." % (nd.get("name") or nid)}
    if "only" in plan and num not in plan["only"]:
        return 400, {"ok": False, "error": "Node %s is not in your AllStar favorites." % num}
    busy = _tune_begin()
    if busy:
        return 429, {"ok": False, "error": busy}
    try:
        kind = plan["kind"]
        label = name or (("Node " if kind == "asl" else "TG ") + num)
        if kind == "asl":
            body = {"action": "connect", "mode": "ASL", "node": num, "name": label}
            what = "AllStar node %s" % num
        elif kind == "svx":
            body = {"action": "svx-tune", "tg": num, "name": label}
            what = "SvxLink TG %s" % num
        elif kind == "stfu":
            body = {"action": "dvs-tune", "mode": "STFU", "tg": num, "name": label}
            what = "STFU TG %s" % num
        else:
            srv = pick_server(plan["servers"], dvs_status())
            body = {"action": "dvs-tune", "mode": "DMR", "tg": num, "name": label,
                    "net": {"name": srv["name"], "address": srv["address"], "password": "", "url": ""}}
            what = "DMR TG %s on %s" % (num, srv["name"])
        return _tune_send(body, what, kind)
    finally:
        _tune_end()


def fav_body(it, fav, status):
    m, num, label = it["mode"], it["num"], it["label"]
    if m in ("ASL", "EchoLink"):
        return {"action": "connect", "mode": m, "node": num, "name": label}, ""
    if m == "SVX":
        return {"action": "svx-tune", "tg": num, "name": label}, ""
    if m == "M17":
        return {"action": "m17-connect", "reflector": num, "module": it["module"] or "@ALL", "name": label}, ""
    if m == "ZELLO":
        return None, "Zello channels tune from Node Controller's own page."
    if m == "FCS":
        return {"action": "dvs-tune", "mode": "YSF", "tg": num, "name": label}, ""
    body = {"action": "dvs-tune", "mode": m, "tg": num, "name": label}
    if m == "DMR":
        servers = [x for x in (fav or {}).get("servers", []) if not is_placeholder(x)]
        want = it["net"].strip().lower()
        srv = next((x for x in servers if x["name"].strip().lower() == want), None) if want else None
        if srv is None and not want:
            cur = str((status or {}).get("server") or "").strip().lower()
            srv = next((x for x in servers if x["name"].strip().lower() == cur), None)
        if srv is None:
            return None, ("No DMR network %s in Node Controller's favorites." % it["net"]) if want \
                else "Pick a DMR network in Node Controller first."
        body["net"] = {"name": srv["name"], "address": srv["address"], "password": "", "url": ""}
    return body, ""


def fav_what(it):
    m = {"STFU": "STFU TG", "DMR": "DMR TG", "ASL": "AllStar node", "EchoLink": "EchoLink node", "SVX": "SvxLink TG",
         "M17": "M17", "ZELLO": "Zello"}.get(it["mode"], it["mode"])
    out = "%s %s" % (m, it["num"])
    if it["module"] and it["module"] != "@ALL":
        out += " " + it["module"]
    if it["net"]:
        out += " on " + it["net"]
    return out


def fav_find(items, key):
    want = (key.get("n"), key.get("mode"), str(key.get("num") or "").upper(), str(key.get("net") or "").lower(),
            key.get("module") or "")
    for it in items:
        if (it["nets"][0], it["mode"], it["num"].upper(), it["net"].lower(), it["module"]) == want:
            return it
    return None


def do_fav_tune(index, key=None):
    with HUB.lock:
        cur = _deepcopy(HUB.settings)
    items = net_fav_items(cur)
    if key is not None:
        it = fav_find(items, key)
        if it is None:
            return 404, {"ok": False, "error": "That favorite is gone - the list changed."}
    elif not 0 <= index < len(items):
        return 404, {"ok": False, "error": "That favorite is gone - the list changed."}
    else:
        it = items[index]
    status = dvs_status() if it["mode"] == "DMR" and not it["net"] else {}
    body, err = fav_body(it, fav_nc(), status)
    if body is None:
        return 400, {"ok": False, "error": err}
    busy = _tune_begin()
    if busy:
        return 429, {"ok": False, "error": busy}
    try:
        return _tune_send(body, fav_what(it), "svx" if it["mode"] == "SVX" else "")
    finally:
        _tune_end()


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


def _csp(nonce):
    return ("default-src 'self'; script-src 'self' 'nonce-" + nonce + "'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; font-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
            "frame-src 'none'; "
            "base-uri 'none'; object-src 'none'; form-action 'self'")


_page_cache = {}
_TLS_NOTE = ""


def render_page(nonce):
    html = _page_cache.get("html")
    if html is None:
        html = PAGE.replace("__FONTS__", _FONTS).replace("__VERSION__", VERSION).replace("__TLS_NOTE__", _TLS_NOTE)
        html = login_ui_inject(html, "pw", "__NONCE__")
        html = login_focus_inject(html, "pw", "__NONCE__")
        _page_cache["html"] = html
    return html.replace("__NONCE__", nonce).encode("utf-8")


GET_ROUTES = {"/": ("open", "get_page"), "/index.html": ("open", "get_page"),
              "/api/health": ("open", "get_health"), "/api/ping": ("open", "get_health"),
              "/api/whoami": ("open", "get_whoami"), "/api/snapshot": ("view", "get_snapshot"),
              "/api/stream": ("view", "stream"), "/api/settings-info": ("auth", "get_settings_info"),
              "/api/tune-status": ("auth", "get_tune_status")}
POST_ROUTES = {"/api/login": ("open", "post_login"), "/api/logout": ("open", "post_logout"),
               "/api/tune": ("auth", "post_tune"), "/api/settings": ("auth", "post_settings"),
               "/api/filter": ("auth", "post_filter"), "/api/settings/reset": ("auth", "post_settings_reset"), "/api/view": ("view", "post_view")}


class Handler(BaseHTTPRequestHandler):
    server_version = "lastheard/" + VERSION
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
        with HUB.lock:
            allow = bool(HUB.settings.get("server", {}).get("allow_wan"))
        if allow or not self._wan():
            return False
        self._json(403, {"ok": False, "error": "Last Heard is not open to the internet (allow_wan is off)."})
        return True

    def _tokens(self):
        return sess_tokens_from(self.headers.get("Cookie", ""), _SESSION_COOKIE_NAME)

    def _token(self):
        good = self.__dict__.get("_good_token")
        if good:
            return good
        tokens = self._tokens()
        return tokens[0] if tokens else ""

    def _cookie(self, token, max_age, clear=False):
        secure = self._secure()
        return sess_cookies_set(_SESSION_COOKIE_NAME, token, max_age, secure,
                                clear or (secure and not self._wan()))

    def _authed(self, touch=True):
        self._good_token = ""
        tokens = self._tokens()
        for token in tokens or [""]:
            if _check_session(token, touch):
                self._good_token = token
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
        if isinstance(obj, dict) and obj.get("error") and "message" not in obj:
            obj = dict(obj, message=obj["error"])
        body, extra = self._zipped(json.dumps(obj, separators=(",", ":")).encode("utf-8"), extra)
        self._head(code, "application/json", len(body), extra)
        self.wfile.write(body)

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
            self._json(500, {"ok": False, "error": "Last Heard hit an internal error. The log has details."})
        except OSError:
            pass

    def do_GET(self):
        try:
            self._do_get()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            self._fail(exc)

    def _view_open(self):
        with HUB.lock:
            return bool(HUB.settings.get("view_open"))

    def _guard(self, need):
        if need == "open":
            return True
        authed = self._authed()
        if authed or (need == "view" and self._view_open()):
            self._is_authed = authed
            return True
        self._json(401, {"ok": False, "error": "Log in first."})
        return False

    def _do_get(self):
        if self._wan_refused():
            return
        path = urllib.parse.urlsplit(self.path).path
        need, name = GET_ROUTES.get(path, ("auth", ""))
        if self._guard(need):
            getattr(self, name)() if name else self._json(404, {"ok": False, "error": "Not found."})

    def get_page(self):
        nonce = secrets.token_urlsafe(18)
        body, extra = self._zipped(render_page(nonce), {"Content-Security-Policy": _csp(nonce)})
        self._head(200, "text/html; charset=utf-8", len(body), extra)
        self.wfile.write(body)

    def get_health(self):
        self._json(200, {"ok": True})

    def get_whoami(self):
        authed = self._authed(touch=False)
        view_open = self._view_open()
        self._json(200, {"ok": True, "auth": authed, "view_open": view_open,
                         "version": VERSION if authed or view_open else ""})

    def get_snapshot(self):
        authed = self._is_authed
        snap = HUB.snapshot()
        snap["ok"] = True
        snap["auth"] = authed
        with HUB.lock:
            cur = _deepcopy(HUB.settings)
        if authed:
            snap["tune"] = tune_info(cur, fav_nc(cur))
        snap["favs"] = fav_snapshot(cur)
        self._json(200, snap)

    def get_settings_info(self):
        self._json(200, settings_info())

    def get_tune_status(self):
        with HUB.lock:
            cur = _deepcopy(HUB.settings)
        self._json(200, tune_status(cur))

    def do_POST(self):
        try:
            self._do_post()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            self._fail(exc)

    def _do_post(self):
        if self._wan_refused():
            return
        path = urllib.parse.urlsplit(self.path).path
        body = self._read_json()
        if path == "/api/local/callers":
            self.local_callers(body or {})
            return
        if self.headers.get("X-Requested-With") != "XMLHttpRequest":
            self._json(403, {"ok": False, "error": "Missing X-Requested-With header."})
            return
        if body is None:
            self._json(400, {"ok": False, "error": "Bad JSON body."})
            return
        need, name = POST_ROUTES.get(path, ("auth", ""))
        if self._guard(need):
            getattr(self, name)(body) if name else self._json(404, {"ok": False, "error": "Not found."})

    def _local_allowed(self):
        peer = _parse_ip(self._peer())
        sent = self.headers.get("X-ASL-DVS-Local-Key", "")
        key = _read_nc_key()
        if peer is None or not peer.is_loopback or self._proxied() or len(key) < 32 or not sent \
                or not secrets.compare_digest(sent.encode("utf-8", "replace"), key.encode("ascii", "replace")):
            log_event("Local API: refused a request from %s" % self._ip(), "warn")
            self._json(403, {"ok": False, "error": "Forbidden"})
            return False
        return True

    def local_callers(self, body):
        if not self._local_allowed():
            return
        since = body.get("since")
        CALLERS.ask(body.get("nodes"))
        with HUB.lock:
            nets = {nid: nd.get("name") or nid for nid, nd in HUB.settings["networks"].items()}
            types = {nid: nd.get("type") for nid, nd in HUB.settings["networks"].items()}
        rows = CALLERS.since(since if type(since) in (int, float) else 0)
        for r in rows:
            nid = r.pop("n")
            r.update(net=nets.get(nid, nid), type=types.get(nid) or "")
        self._json(200, {"ok": True, "watching": sorted(nets.get(n, n) for n in CALLERS.nets()), "callers": rows})

    def post_login(self, body):
        ip = self._ip()
        wan = self._wan()
        wait = _lockout_remaining(ip, wan)
        if wait > 0:
            self._json(429, {"ok": False, "error": "Too many attempts. Try again in %d s." % (int(wait) + 1)})
            return
        pw = body.get("password", "")
        if not isinstance(pw, str) or not pw or len(pw) > 512:
            self._json(400, {"ok": False, "error": "Type the root password."})
            return
        if _verify_root_password(pw):
            _record_success(ip)
            token, age = _issue_session()
            log_event("Login from %s" % ip, "ok")
            self._json(200, {"ok": True},
                       {"Set-Cookie": self._cookie(token, age)})
        else:
            _record_failure(ip, wan)
            log_event("Failed login from %s" % ip, "warn")
            self._json(401, {"ok": False, "error": "Wrong password."})

    def post_logout(self, body):
        _revoke_all_sessions()
        HUB.close_clients()
        self._json(200, {"ok": True},
                   {"Set-Cookie": self._cookie("", 0, True)})

    def post_tune(self, body):
        if "fav" in body:
            i = body.get("fav")
            if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < FAV_INDEX_MAX:
                self._json(400, {"ok": False, "error": "Bad favorite."})
                return
            key = body.get("key")
            if key is not None and not (isinstance(key, dict) and _good_id(key.get("n")) and
                                        key.get("mode") in NET_FAV_MODES and
                                        all(isinstance(key.get(k, ""), str) and len(key.get(k, "")) <= 40
                                            for k in ("num", "net", "module"))):
                self._json(400, {"ok": False, "error": "Bad favorite."})
                return
            code, reply = do_fav_tune(i, key)
            self._json(code, reply)
            return
        nid, num = body.get("n"), body.get("num")
        if not isinstance(nid, str) or not _good_id(nid):
            self._json(400, {"ok": False, "error": "Bad network."})
            return
        num = str(num) if isinstance(num, (str, int)) and not isinstance(num, bool) else ""
        if not num.isdigit() or len(num) > 9 or not int(num):
            self._json(400, {"ok": False, "error": "Bad talkgroup or node number."})
            return
        code, reply = do_tune(nid, str(int(num)), _clean_text(body.get("name"), 40))
        self._json(code, reply)

    def post_filter(self, body):
        self._json(*change_settings(lambda cur: switch_filter(cur, body.get("on"))))

    def post_settings(self, body):
        self._json(*change_settings(lambda cur: check_settings(body, cur)))

    def post_settings_reset(self, body):
        self._json(*change_settings(reset_settings))

    def _still_allowed(self, token):
        with HUB.lock:
            if HUB.settings.get("view_open"):
                return True
        return _check_session(token, False)

    def stream(self):
        token = self._token()
        raw = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("v", [""])[0]
        try:
            view = check_view(json.loads(raw)) if raw else None
        except ValueError:
            view = None
        q = HUB.add_client(view)
        views_changed()
        try:
            self._head(200, "text/event-stream", None, {"X-Accel-Buffering": "no"})
            self.wfile.write(b"retry: 3000\n\n")
            self.wfile.write(b"data: " + json.dumps({"e": "hi", "sid": q.sid}).encode("utf-8") + b"\n\n")
            self.wfile.flush()
            checked = wrote = time.monotonic()
            while True:
                try:
                    data = q.get(timeout=SSE_PEEK_SEC)
                except queue.Empty:
                    data = ""
                if time.monotonic() - checked >= SSE_KEEPALIVE_SEC:
                    checked = time.monotonic()
                    if not self._still_allowed(token):
                        break
                if data == "":
                    if self._gone():
                        break
                    if time.monotonic() - wrote < SSE_KEEPALIVE_SEC:
                        continue
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    wrote = time.monotonic()
                    continue
                if data is None:
                    break
                self.wfile.write(b"data: " + data.encode("utf-8") + b"\n\n")
                self.wfile.flush()
                wrote = time.monotonic()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            HUB.drop_client(q)
            views_changed_later()

    def _gone(self):
        try:
            return bool(select.select([self.connection.fileno()], [], [], 0)[0])
        except (OSError, ValueError):
            return True

    def post_view(self, body):
        sid = body.get("sid")
        changed = HUB.set_view(sid, check_view(body)) if isinstance(sid, str) else None
        if changed is None:
            self._json(404, {"ok": False, "error": "That live connection has closed - the page reconnects by itself."})
            return
        if changed:
            views_changed()
        self._json(200, {"ok": True})


_FONTS = r"""@font-face{font-family:"Readex Pro";font-style:normal;font-weight:400;font-display:swap;src:url(data:font/woff2;base64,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) format("woff2")}
@font-face{font-family:"Readex Pro";font-style:normal;font-weight:700;font-display:swap;src:url(data:font/woff2;base64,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) format("woff2")}"""


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Last Heard</title>
<style nonce="__NONCE__">__FONTS__
:root{
  --bg:#0d1117;--surface:#161e2e;--surface2:#1e2a3f;
  --border:#2e4060;--border2:#3a5278;
  --amber:#ffd040;--amber-dim:#6b4800;
  --green:#00ffb0;--green-dim:#005538;
  --red:#ff3d5a;--red-dim:#6b0e20;
  --blue:#22d4ff;--blue-dim:#083a58;
  --text:#ffffff;--text-bright:#f0f8ff;--muted:#ffffff;
  --sans:"Readex Pro",Arial,Helvetica,sans-serif;
  --mono:ui-monospace,Menlo,Consolas,"DejaVu Sans Mono",monospace;
  --fs-xs:.66rem;--fs-sm:.72rem;--fs-base:.8rem;--fs-md:.9rem;--fs-lg:1rem;--fs-logo:1.21rem;
  --panel:var(--surface);--line:var(--border);--ink:var(--text);--soft:#a9bbd0;--cyan:var(--blue);
}
button,input,select{font-family:var(--sans)}
textarea,pre,code{font-family:var(--mono)!important}
*{box-sizing:border-box;min-width:0}
html,body{height:100%}
body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--sans);font-size:var(--fs-md);line-height:1.5;display:flex;flex-direction:column}
button,select,input{font-size:inherit;color:inherit}
::-webkit-scrollbar{width:8px;height:8px}
::-webkit-scrollbar-thumb{background:var(--border2);border-radius:2px}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
header{background:linear-gradient(90deg,#0f1a2e,#161e2e 50%,#0f1a2e);border-bottom:2px solid var(--amber);padding:.45rem max(1rem,calc(env(safe-area-inset-right) + 12px)) .45rem max(1rem,calc(env(safe-area-inset-left) + 12px));display:flex;align-items:center;gap:.6rem;position:relative;z-index:100;box-shadow:0 2px 0 rgba(255,208,64,.25),0 6px 30px rgba(0,0,0,.7)}
header h1{margin:0;font-family:var(--sans);font-size:var(--fs-logo);font-weight:700;color:var(--amber);letter-spacing:.1em;text-shadow:0 0 10px rgba(255,208,64,.9),0 0 30px rgba(255,208,64,.5),0 0 60px rgba(255,208,64,.2)}
header .ver{color:var(--amber);font-size:var(--fs-xs);letter-spacing:.04em}
header .sp{flex:1}
#pause,#logout,.btn{font-family:var(--sans);font-size:var(--fs-base);font-weight:700;letter-spacing:.04em;text-transform:uppercase;background:transparent;color:var(--blue);border:1px solid var(--blue-dim);border-radius:4px;padding:.32rem .85rem;min-height:36px;cursor:pointer;transition:all .14s}
#pause:hover,#logout:hover,.btn:hover{filter:brightness(1.5);box-shadow:0 0 10px currentColor}
#logout{color:var(--red);border-color:var(--red-dim)}
.loginbox{background:var(--surface);border:1px solid var(--border2);border-radius:6px;padding:22px;width:min(360px,92vw);display:flex;flex-direction:column;gap:12px}
.loginbox h3{margin:0;color:var(--amber);font:700 18px var(--sans)}
.loginbox input{min-height:44px;padding:8px 10px;background:var(--bg);border:1px solid var(--line);border-radius:8px;font-size:16px;color:var(--ink)}
.loginbox button{min-height:44px;border-radius:4px;border:0;background:var(--amber);color:#1b1300;font-weight:700;cursor:pointer}
.lerr{color:var(--red);font-size:14px;min-height:1.2em}
#pause[aria-pressed=true]{border-color:var(--amber-dim);color:var(--amber);background:rgba(255,208,64,.08)}
nav{display:flex;gap:4px;padding:6px max(12px,calc(env(safe-area-inset-right) + 12px)) 0 max(12px,calc(env(safe-area-inset-left) + 12px));overflow-x:auto;border-bottom:1px solid var(--line);background:var(--panel)}
nav button{flex:none;background:transparent;border:0;border-bottom:3px solid transparent;padding:8px 12px;min-height:40px;cursor:pointer;color:var(--soft);white-space:nowrap;font-size:var(--fs-sm);font-weight:700;letter-spacing:.12em;text-transform:uppercase}
nav button[aria-selected=true]{color:var(--amber);border-bottom-color:var(--amber);text-shadow:0 0 8px rgba(255,208,64,.5)}
nav button:focus-visible,#pause:focus-visible{outline:2px solid var(--cyan);outline-offset:2px}
main{flex:1;min-height:0;display:flex;padding:0 max(12px,calc(env(safe-area-inset-right) + 12px)) 0 max(12px,calc(env(safe-area-inset-left) + 12px))}
section{flex:1;min-height:0;display:none}
section.on{display:flex}
</style>
</head>
<body>
<header><h1>Last Heard</h1><span class="ver">v__VERSION__</span><span class="sp"></span><span id="newcount" class="ver"></span><button id="pause" aria-pressed="false">Pause</button><button id="logout" hidden>Log out</button></header>
<nav id="tabs" role="tablist"></nav>
<div id="login" class="lg-screen" hidden><div class="lg-card"><h2 class="lg-title">Last Heard</h2><form id="loginform" class="lg-form"><input class="lg-in" type="password" id="pw" placeholder="Root password" autocomplete="current-password" aria-label="Root password"><button class="lg-btn" type="submit">Log in</button></form><div class="lg-msg" id="lerr" role="alert"></div><div class="lg-note" id="tlsnote">__TLS_NOTE__</div></div><div class="lg-license">Last Heard · <a href="https://creativecommons.org/licenses/by-nc/4.0/" target="_blank" rel="noopener">CC BY-NC 4.0</a></div></div>
<main>

<style>
#ov{flex-direction:row}
#act{flex:1 1 0;min-width:0;container-type:inline-size;display:flex;flex-direction:column;gap:6px;padding:0 8px 8px;overflow-y:auto;overscroll-behavior:contain;background:var(--panel);border-right:1px solid var(--line);scrollbar-width:thin}
#act:empty{display:none}
.actdown{padding:4px 4px 0;font-size:var(--fs-sm,12px);color:var(--amber,#e0a030)}.actdown[hidden]{display:none}
#act .lab>*{flex:none}
#act .lab{display:flex;align-items:center;gap:8px;position:sticky;top:0;z-index:1;margin:0 -8px;padding:12px 12px 10px;background:var(--panel);border-bottom:1px solid var(--line);font-size:var(--fs-xs);font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--soft)}
.af{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:1px 10px;align-items:baseline;padding:6px 10px;border-bottom:1px solid #18283d;font-size:clamp(12px,min(calc(18px * var(--big,1)),calc(100cqi * var(--big,1) / (var(--need,34) * .6)),calc(100cqi / (var(--min,26) * .6))),40px)}
.af .r1{display:flex;gap:.6em;min-width:0;align-items:baseline;white-space:nowrap}
.af .t{flex:none;color:var(--soft);font-family:var(--mono);font-size:.82em}
.af .afn{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding:0;border:0;background:none;color:var(--soft);font:inherit;font-size:.82em;text-align:left;cursor:pointer}
.af .afn:hover{color:var(--text);text-decoration:underline}.af .afn:focus-visible{outline:2px solid var(--cyan);outline-offset:2px}
.af .c{flex:0 1 auto;min-width:0;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.af .c a{color:inherit;text-decoration:none}.af .c a:hover{text-decoration:underline}
.af .g{grid-column:2;grid-row:1;justify-self:end;min-width:0;max-width:min(16em,100%);overflow:hidden;text-overflow:ellipsis;color:var(--cyan);font-family:var(--mono);font-size:.82em;white-space:nowrap}.af .g .tgb{display:block;max-width:100%;overflow:hidden;text-overflow:ellipsis}
.af.live{background:rgba(0,255,176,.08);box-shadow:inset 3px 0 var(--green)}.af.live .c{color:var(--green)}
.actp{min-height:26px;padding:.1rem .55rem;letter-spacing:.06em}.actp[aria-pressed=true]{color:var(--amber);border-color:var(--amber)}.actn,.actt .actn{color:var(--amber);font-size:var(--fs-xs);letter-spacing:.04em;text-transform:none;white-space:nowrap}.actt{display:inline-flex;align-items:center;gap:8px}
.af .r1 .afn{flex:0 99999 auto}
.af .anm{grid-column:1/-1;grid-row:2;contain:inline-size;min-width:0;min-height:1.4em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--soft);font-size:.85em}.af .anm .afn{display:none;font-size:1em}.af .nn{display:none}
@container (max-width:340px){#act .af{grid-template-columns:minmax(max-content,1fr) minmax(0,auto);padding:6px 8px;column-gap:6px;font-size:clamp(12px,min(calc(18px * var(--big,1)),calc(100cqi / (var(--minc,20) * .6))),40px)}#act .af .r1{gap:.45em;min-width:max-content}#act .af .r1 .afn,#act .af .sec,#act .af .fp{display:none}#act .af .anm .afn,#act .af .nn{display:inline}#act .af .c{flex:none;max-width:8em}#act .af .g{max-width:min(8.4em,100%)}}
@container (max-width:180px){#act .af{padding:6px 2px 6px 6px;column-gap:4px;font-size:11px}#act .af .r1{gap:.3em}#act .af .g .tgb{padding:0 2px}}
.colt{min-width:0;display:inline-flex;align-items:center;gap:6px;padding:2px 4px;margin:-2px -4px;background:none;border:0;border-radius:4px;color:var(--text);font:inherit;font-size:var(--fs-md);font-weight:700;letter-spacing:.06em;cursor:pointer;text-align:left}
.colt span:first-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.colt:hover,.colt[aria-expanded=true]{background:rgba(255,255,255,.07)}
.colt .cv,#netsbtn .cv{color:var(--amber);font-size:var(--fs-xs)}
.colt:focus-visible{outline:2px solid var(--cyan);outline-offset:2px}
#menu{position:fixed;box-sizing:border-box;z-index:2147482000;min-width:200px;overflow-y:auto;overscroll-behavior:contain;padding:4px 0;background:var(--surface);border:1px solid var(--border2);border-radius:6px;box-shadow:0 8px 30px rgba(0,0,0,.6)}
#menu .mh{padding:8px 12px 4px;font-size:var(--fs-xs);font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--soft)}
#menu .mi{display:flex;align-items:center;gap:8px;width:100%;min-height:38px;padding:6px 14px;background:none;border:0;color:var(--text);font:inherit;font-size:var(--fs-sm);text-align:left;cursor:pointer;white-space:nowrap}
#menu .mi:hover,#menu .mi:focus{background:rgba(255,255,255,.07);outline:none}
#menu .mi.cur{color:var(--amber)}#menu .mi .ck{margin-left:auto;padding-left:12px}
#menu .dot.none{visibility:hidden}
.refg>.refgin{display:flex;flex-direction:column;gap:10px;margin-top:8px}.refg .card{margin:0}.refg>.refgin[hidden]{display:none}
.fved{display:flex;flex-direction:column;gap:6px;margin-top:6px}.fved .lhh{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.fvr{display:grid;grid-template-columns:minmax(110px,1fr) minmax(120px,1.2fr) minmax(140px,2fr) auto;gap:6px;align-items:center}
.fvr .fvn{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.fvadd{grid-template-columns:repeat(auto-fit,minmax(110px,1fr));border-top:1px dashed var(--border2);padding-top:6px}
.fvimp{display:flex;flex-direction:column;gap:4px;max-height:320px;overflow-y:auto;padding:6px;border:1px solid var(--border2);border-radius:6px}
@media (max-width:640px){.fvr{grid-template-columns:1fr auto}.fvr .fvn{grid-column:1/-1}}
.fvr.fltr{grid-template-columns:minmax(0,1fr) minmax(0,1fr) 64px}.fvr.fltr .fvn{grid-column:auto}.flt{overflow-wrap:anywhere}
.fltr input,.fltr select{width:100%;min-width:0;min-height:40px;padding:8px 10px;background:var(--bg);color:inherit;border:1px solid var(--border2);border-radius:4px;font-size:16px}.fltr .btn{padding:.2rem 0}.fvadd.fltr .btn{min-height:40px}
@media (max-width:640px){.fvadd.fltr input{grid-column:1/-1}.fvadd.fltr select{grid-column:1/3}}
#cols{flex:1;min-width:0;min-height:0;display:flex;gap:1px;background:var(--line)}
.col{flex:1;display:flex;flex-direction:column;background:var(--bg);min-width:0;container-type:inline-size}
#act,.col,.pgl{--fit:clamp(13px,calc(100cqi / (var(--need,25) * .58)),18px)}
.colh{display:flex;align-items:center;gap:8px;padding:10px 12px;background:var(--panel);border-bottom:1px solid var(--line)}
.colh .n{margin-left:auto;color:var(--soft);font-size:var(--fs-xs)}
.dot{width:9px;height:9px;border-radius:50%;background:var(--soft);flex:none}
.dot.live{background:var(--green);box-shadow:0 0 8px var(--green)}.dot.connecting{background:var(--amber)}.dot.error{background:var(--red)}.dot.setup,.dot.off{background:#56677d}.dot.paused{background:transparent;box-shadow:inset 0 0 0 2px #56677d}
.msg{padding:10px 12px;color:var(--soft);font-size:var(--fs-sm);border-bottom:1px solid var(--line)}
.msg:empty{display:none}
.list{flex:1;overflow-y:auto;overscroll-behavior:contain}
#act[hidden]{display:none}.cardh:has(+[hidden]){margin-bottom:0}
@keyframes p{to{opacity:.55}}
.col.favcol{flex:1 1 0}
#cols:empty{display:none}
#favl{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,350px),1fr));align-content:start;column-gap:12px}
.fv{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 10px;align-items:center;padding:6px 12px;border-bottom:1px solid #18283d;font-size:var(--fit)}
.fv .fl{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:700;line-height:1.25}
.fv .fr{grid-column:1;display:flex;gap:.7em;min-width:0;color:var(--soft);font-size:.75em;white-space:nowrap}
.fv .fm{flex:0 99999 auto;min-width:0;overflow:hidden;text-overflow:ellipsis}
.fv .fw{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;color:var(--text)}
.fv .fn{grid-column:2;grid-row:1/3;justify-self:end;font-family:var(--mono);font-size:.82em;color:var(--cyan)}
.fv .fn.tgb{min-height:30px;max-width:9.5em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.fv.live{background:rgba(0,255,176,.08);box-shadow:inset 4px 0 var(--green)}
.fv.live .fn{color:var(--green);border-color:var(--green-dim)}
.fv.live .fw{color:var(--green)}
@container (max-width:340px){.favcol .fv .fn{grid-row:1}.favcol .fv .fr{grid-column:1/-1}.favcol .fv .fp{display:none}}
.fv .fn.here{border-color:var(--green);color:var(--green)}
@media (max-width:760px){#act,#act.w{flex:1 1 0;min-width:0;max-width:none;padding:0 6px 6px}#cols{flex:1 1 0}.col.favcol.w{flex:0 0 100%}#act .lab{margin:0 -6px;padding:12px 8px 10px}#act .lab:has([data-actf]:not([hidden])){flex-wrap:wrap}#act .lab:has([data-actf]:not([hidden]))>span:first-child{flex:1 0 100%}#cols{overflow-x:auto;scroll-snap-type:x mandatory}.col,.col.favcol{flex:0 0 100%;min-width:0;max-width:none;scroll-snap-align:start}}
</style>
<section id="ov" role="tabpanel"><div id="act" role="status" aria-live="off" aria-label="Active now"></div><div id="cols"></div></section>

<style>
.solo{flex-direction:column}
.solo .wrap{flex:1;overflow:auto}
#solobody{container-type:inline-size;padding:6px 0}.af span.afn,.af span.afn:hover{cursor:default;text-decoration:none;color:var(--soft)}
.pgl{container-type:inline-size;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr));gap:8px;padding:10px 0;align-content:start}
#pg.act .pgl{display:block;padding:6px 0}#pg.favs .pgl{gap:0 12px}#pg.favs .pgl .fv{border:1px solid #18283d;border-width:0 0 1px}
</style>
<section id="pg" class="solo" role="tabpanel">
<div class="colh"><span class="dot live"></span><b id="pgname"></b><span id="pgtools" class="actt"><button type="button" class="btn small actp" data-actf aria-pressed="false" hidden>Filter</button><button type="button" class="btn small actp" data-actp aria-pressed="false" title="Pause: stop new entries moving the lists" aria-label="Pause: stop new entries moving the lists">Pause</button><span class="actn" hidden></span></span><span class="n" id="pgcount"></span></div>
<div class="msg" id="pgmsg"></div>
<div class="actdown" hidden></div>
<div class="wrap"><div class="pgl" id="pgl"></div></div>
</section>
<section id="solo" class="solo" role="tabpanel">
<div class="colh"><span class="dot" id="solodot"></span><b id="soloname"></b><span class="actt"><button type="button" class="btn small actp" data-actp aria-pressed="false" title="Pause: stop new entries moving the lists" aria-label="Pause: stop new entries moving the lists">Pause</button><span class="actn" hidden></span></span><span class="n" id="solocount"></span></div>
<div class="msg" id="solomsg"></div>
<div class="wrap" id="solowrap"><div id="solobody"></div></div>
</section>

<style>
#set{flex-direction:column;overflow:auto;padding:16px;gap:14px;max-width:980px}
#set h2{margin:0;font-size:var(--fs-sm);font-weight:700;letter-spacing:.24em;text-transform:uppercase;padding-bottom:.25rem;border-bottom:1px solid var(--border)}
.card{background:var(--surface);border:1px solid var(--border2);border-radius:0 6px 6px 6px;padding:.7rem .9rem;box-shadow:0 4px 20px rgba(0,0,0,.35)}
.card h3{margin:0 0 8px;font-size:var(--fs-md);color:var(--amber);letter-spacing:.06em}
.kv{display:grid;grid-template-columns:10em minmax(0,1fr);gap:4px 12px;font-size:var(--fs-md)}
.kv span:nth-child(odd){color:var(--soft)}
.note{color:var(--soft);font-size:var(--fs-sm)}
.grid2[hidden]{display:none}.cardh:has(+.grid2[hidden]){margin-bottom:0}.cardh{display:flex;align-items:center;gap:10px;margin-bottom:10px;flex-wrap:wrap}.cardh h3{margin:0}.cardh .note{flex:1}
.grid2{display:grid;grid-template-columns:minmax(9em,14em) minmax(0,1fr);gap:8px 12px;align-items:center}
.sl{display:flex;align-items:center;gap:10px;min-width:0}.sl input[type=range]{flex:1;min-width:0;min-height:32px;accent-color:var(--amber)}.sl output{flex:0 0 9em;color:var(--soft);font-size:var(--fs-sm);font-variant-numeric:tabular-nums}
#act.w{flex:0 0 var(--w);min-width:0;max-width:none}
#ov>#act{flex:0 0 50%;max-width:50%}#ov:has(>#cols:empty)>#act{flex:1 1 0;max-width:none}
.col.favcol.w{flex:0 0 var(--w);min-width:0;max-width:none}
.lhh{grid-column:1/-1;margin:8px 0 0;padding-top:8px;border-top:1px solid var(--line);font-size:var(--fs-sm);color:var(--amber);letter-spacing:.06em}.lhh .note{font-weight:400;letter-spacing:0}.lhn{min-width:0;overflow-wrap:anywhere}.lhn small{display:block;color:var(--soft);font-size:var(--fs-xs)}
.grid2 input[type=text],.grid2 input[type=number],.grid2 input[type=password],.grid2 select,.row input{width:100%;min-height:40px;padding:8px 10px;background:var(--bg);border:1px solid var(--border2);border-radius:4px;font-size:16px}
.chk{display:inline-flex;align-items:center;gap:8px;min-height:40px}.chk input{width:20px;height:20px}
.row{display:flex;gap:10px}
.acts{display:flex;flex-wrap:wrap;gap:0 18px}.actg h4{margin:10px 0 2px;font-size:.8rem;letter-spacing:.06em;text-transform:uppercase;color:var(--soft)}.chk.none{opacity:.55}.nclists{display:flex;flex-direction:column;gap:2px}.nclists .chk{min-height:32px}.grid2 input[readonly]{opacity:.7}
.btn.small{min-height:30px;padding:.2rem .6rem;font-size:var(--fs-xs)}.btn.primary{color:var(--green);border-color:var(--green-dim);background:rgba(0,255,176,.07);text-shadow:0 0 8px rgba(0,255,176,.4)}
.bar{position:sticky;bottom:0;display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:12px 0;background:var(--bg)}
input:focus-visible,select:focus-visible,.btn:focus-visible,summary:focus-visible{outline:2px solid var(--cyan);outline-offset:2px}
summary{cursor:pointer;font-weight:600}
.tgb{font:inherit;color:inherit;background:transparent;border:1px solid var(--blue-dim);border-radius:4px;padding:0 5px;min-height:24px;cursor:pointer}
.tgb:hover{border-color:var(--cyan);box-shadow:0 0 8px rgba(0,190,255,.35)}.tgb:focus-visible{outline:2px solid var(--cyan);outline-offset:2px}
#tunemsg{position:fixed;left:50%;bottom:128px;transform:translateX(-50%);z-index:2147483000;box-sizing:border-box;max-width:calc(100vw - 16px);max-height:calc(100vh - 16px);overflow:auto;padding:9px 14px;border:1px solid var(--border2);border-radius:6px;background:var(--surface);color:var(--text);font-size:var(--fs-sm);box-shadow:0 4px 18px rgba(0,0,0,.5);pointer-events:none}
#tunemsg.good{border-color:var(--green-dim);color:var(--green)}#tunemsg.bad{border-color:var(--red-dim);color:var(--red)}
.tgb.busy{opacity:.6;cursor:progress}
@media (max-width:600px){.grid2{grid-template-columns:1fr}}
#pg.favs .pgl{grid-template-columns:minmax(0,1fr)}
.favmore{padding:6px 8px}.favmore a{color:var(--cyan)}
</style>
<section id="set" role="tabpanel"></section>

</main>
<script nonce="__NONCE__">
{
const S={nets:{},settings:null,tab:'overview',paused:false,buf:[],es:null,newKeys:new Set()};
const $=id=>document.getElementById(id);
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pad=n=>String(n).padStart(2,'0');
const tfmt=t=>{const d=new Date(t*1000);return pad(d.getHours())+':'+pad(d.getMinutes())+':'+pad(d.getSeconds());};
const dfmt=s=>s==null?'':(s<60?s+'s':Math.floor(s/60)+'m'+pad(s%60));
const STATE={live:'Live',connecting:'Connecting',error:'Error',setup:'Needs setup',off:'Off',paused:'Paused'};
function net(n){return (S.settings&&S.settings.networks[n])||{name:n};}
const FEED_MAX=200,FEED_MIN=5,KERCHUNK=2;
function favOrder(){
  const it=(S.favs&&S.favs.items)||[],ix=it.map((x,i)=>i);
  const sc=i=>{const h=favHeard(it[i]);return h?(h.r.live?2e12:0)+(h.r.t||0):-1;};
  return ix.sort((a,b)=>sc(b)-sc(a)||a-b);
}
function keep(n){return Math.max(5,Math.min(1000,+(net(n).keep)||50));}
function link(n,r){
  const nd=net(n);
  if(nd.type==='aslnodes'){const node=String(r.src||r.tg||'').replace(/\D/g,'');return node?'https://stats.allstarlink.org/stats/'+node:'';}
  return /^[A-Z0-9]{3,8}$/.test(r.call)?'https://radioid.net/database/view?callsign='+encodeURIComponent(r.call):'';
}
function callHtml(n,r){const u=link(n,r),c=esc(r.call);return u?'<a href="'+esc(u)+'" target="_blank" rel="noopener">'+c+'</a>':c;}
function isNodes(n){return net(n).type==='aslnodes';}
function isEcho(tg){return /^3\d{6}$/.test(String(tg||''));}
function echoN(num){return /^\d{1,6}$/.test(String(num))&&+num>0?'3'+String(+num).padStart(6,'0'):'';}
function isM17T(t){return ['m17','ysf','dstar','p25','nxdn','fcs'].includes(t);}
function isM17(n){return isM17T(net(n).type);}
function tgText(n,r){
  return net(n).type==='ysf'?(r.ref||r.tg):net(n).type==='fcs'?(r.ref&&/^9\d{5}$/.test(String(r.tg))?r.ref+'-'+String(r.tg).slice(4):r.tg):net(n).type==='dstar'?((r.ref||r.tg)+(r.mod&&r.mod!=='@ALL'?' '+r.mod:'')):net(n).type==='p25'||net(n).type==='nxdn'?
      ('TG '+r.tg):isM17(n)?(r.tg+(r.mod&&r.mod!=='@ALL'?' '+r.mod:'')):isNodes(n)?(isEcho(r.tg)?'EchoLink '+(+String(r.tg).slice(1)):'Node '+r.tg):('TG '+r.tg);
}
function tCell(n,r){return r.fx&&!r.t?'\u2014':!isM17(n)?tfmt(r.t):r.tzq&&r.clock?esc(r.clock):r.t?tfmt(r.t):'\u2014';}
function cCell(n,r){
  return r.fx&&!r.call?'<span class="note">not heard</span>':isM17(n)&&!r.call?'<span class="note">'+(r.wait?'checking':r.err?'no answer':'not heard')+
      '</span>':callHtml(n,r);
}
function rTitle(r){return (r.name||'')+(r.tgname?' \u00b7 '+r.tgname:'')+(r.tzq&&r.clock?' \u00b7 reflector clock':'')+(r.err?' \u00b7 '+r.err:'');}
function canTune(n,r){
  const p=S.auth&&S.tune&&S.tune[n];
  if(!p||!/^[0-9]{1,9}$/.test(String(r.tg))||!(+r.tg>0))return false;
  return !p.only||p.only.includes(String(+r.tg));
}
function isOn(n,num){return !!(S.on&&S.on[n]===String(num));}
function tunerName(){return (S.favs&&S.favs.tuner)||'Node Controller';}
const FAV_RECENT=300;
function favCols(){const f=S.favs;return !!(f&&f.column&&f.items&&f.items.length);}
const FAVMODE={STFU:'STFU',DMR:'DMR',ASL:'AllStar',EchoLink:'EchoLink',SVX:'SvxLink',YSF:'YSF',P25:'P25',NXDN:'NXDN',DSTAR:'D-STAR',M17:'M17',ZELLO:'Zello',FCS:'FCS'};
function favNum(it){
  return it.mode==='FCS'&&/^9\d{5}$/.test(it.num)?'FCS'+it.num.slice(1,4)+'-'+it.num.slice(4):it.mode==='YSF'&&it.ref?it.ref:it.mode==='DSTAR'&&it.ref?it.ref+(it.dmod?' '+it.dmod:''):it.mode==='ASL'||it.mode==='EchoLink'?'Node '+it.num:
      it.mode==='M17'?it.num+(it.module&&it.module!=='@ALL'?' '+it.module:''):it.mode==='ZELLO'||it.mode==='YSF'||it.mode==='DSTAR'?it.num:'TG '+it.num;
}
function favHeard(it){
  let best=null;
  (it.nets||[]).forEach(n=>{
    const st=S.nets[n];
    if(!st)return;
    (st.rows||[]).concat(st.air||[]).forEach(r=>{
      if(shortR(r))return;
      if(it.mode==='M17'?(String(r.tg)!==it.num||(r.mod||'@ALL')!==(it.module||'@ALL')||!r.call):it.mode==='YSF'||it.mode==='DSTAR'||it.mode==='P25'||it.mode==='FCS'||it.mode===
          'NXDN'?(String(r.tg)!==it.num||!r.call):it.mode==='EchoLink'?String(r.tg)!==echoN(it.num):String(+r.tg)!==it.num)return;
      if(!best||(r.live&&!best.r.live)||(!!r.live===!!best.r.live&&(r.t||0)>(best.r.t||0)))best={n,r};
    });
  });
  return best;
}
function favHtml(it,i,now){
  const h=favHeard(it),live=!!(h&&h.r.live),here=!!(S.favOn&&S.favOn.includes(i));
  const where=(FAVMODE[it.mode]||it.mode)+(it.net?' \u00b7 '+it.net:'');
  let w='';
  if(live)w=(h.r.call||'on air')+' '+dfmt(Math.max(0,Math.round(now-h.r.t)));
  else if(h)w=(h.r.call?h.r.call+' ':'')+(h.r.tzq&&h.r.clock?h.r.clock:ago(Math.max(0,Math.round(now-(h.r.t||0)))));
  const num=esc(favNum(it)).replace(/^(?:TG|Node) /,'<span class="fp">$&</span>'),q=here?tunerName()+' is on '+it.label+' now':'Tune '+it.label+' ('+where+', '+favNum(it)+')';
  const btn=S.auth?'<button type="button" class="tgb fn'+(here?' here':'')+'" data-fav="'+i+'" title="'+esc(q)+
      '" aria-label="'+esc(q)+'">'+num+(here?' \u2713':'')+'</button>':'<span class="fn">'+num+'</span>';
  return '<div class="fv'+(live?' live':'')+'"><span class="fl" title="'+esc(it.label)+'">'+esc(it.label)+'</span>'+btn+'<span class="fr"><span class="fm" title="'+esc(where)+'">'+
      esc(where)+'</span>'+(w?' <span class="fw">'+esc(w)+'</span>':'')+'</span></div>';
}
function paintFavs(){
  if(pageOf(S.tab)==='favs')paintPage();
  const l=$('favl');if(!l||!favCols())return;const now=Date.now()/1000,all=S.favs.items,only=filterOn();
  const show=favOrder().filter(i=>{const h=(!only||all[i].m)&&favHeard(all[i]);return !!h&&(h.r.live||now-(h.r.t||0)<=FAV_RECENT);}),more=all.length-show.length;
  l.innerHTML=show.map(i=>favHtml(all[i],i,now)).join('')+'<div class="note favmore">'+(show.length?'':'None of your favorites'+(only?' on the filter list':'')+' heard in the last 5 minutes. ')+
      (more?'<a href="#page-favs">'+more+(show.length?' more':(more===1?' favorite':' favorites'))+' on the Favorites page</a>':'')+'</div>';
  const c=$('favc');if(c)c.textContent=show.length+' / '+all.length;
}
const TUNE_WAIT=240;
function tuneStop(){const c=new AbortController();setTimeout(()=>c.abort(),TUNE_WAIT*1000);return c.signal;}
function tuneLost(x){tuneMsg(x&&x.name==='AbortError'?'No answer after '+TUNE_WAIT/60+' minutes. Check what '+tunerName()+' is on before you tune again.':'No answer from Last Heard','bad',9000);}
function favTune(btn,i){
  const it=S.favs&&S.favs.items[i];if(!it)return;
  if(S.favOn&&S.favOn.includes(i)){tuneMsg(tunerName()+' is already on '+it.label+'.','good',4000);return;}
  if(S.tuning){tuneMsg('A tune is already running - wait for it.','bad',4000);return;}
  S.tuning=true;btn.classList.add('busy');btn.setAttribute('aria-busy','true');
  tuneMsg('Tuning '+it.label+' ('+favNum(it)+')...'+(it.mode==='DMR'?' A DMR network change can take a while.':''),'',0);
  const done=()=>{S.tuning=false;document.querySelectorAll('.tgb.busy').forEach(x=>{x.classList.remove('busy');x.removeAttribute('aria-busy');});};
  followTune((it.nets||[])[0]||'');
  fetch('api/tune',{method:'POST',signal:tuneStop(),headers:{'Content-Type':'application/json','X-Requested-With':'XMLHttpRequest'},body:JSON.stringify({fav:i,key:{n:(it.nets||[])[0]||'',mode:it.mode,num:it.num,net:it.net||'',module:it.module||''}})})
   .then(r=>{if(r.status===401){done();expired();throw 0;}return r.json().then(j=>({ok:r.ok,j}));}).then(({ok,j})=>{
     done();const good=ok&&j.ok;tuneMsg(good?(j.message||'Done'):(j.error||j.message||'Not tuned'),good?'good':'bad',good?5000:9000);
     if(good){S.tuneKey='';pollTune();}
   }).catch(x=>{if(x===0)return;done();tuneLost(x);});
}
function favMatch(it,n,r){
  if(!(it.nets||[]).includes(n)||!r||!r.tg)return false;
  return it.mode==='M17'?String(r.tg)===it.num&&(r.mod||'@ALL')===(it.module||'@ALL'):['YSF','DSTAR','P25','NXDN','FCS'].includes(it.mode)?String(r.tg)===it.num:
      it.mode==='EchoLink'?String(r.tg)===echoN(it.num):false;
}
function boardFav(n,r){const items=(S.favs&&S.favs.items)||[];for(let i=0;i<items.length;i++)if(favMatch(items[i],n,r))return i;return -1;}
function boardTune(n,r,t){
  const i=S.auth?boardFav(n,r):-1;
  if(i<0)return t;
  const it=S.favs.items[i],here=!!(S.favOn&&S.favOn.includes(i)),q=here?tunerName()+' is on '+it.label+' now':'Tune '+it.label+' ('+(FAVMODE[it.mode]||it.mode)+
      ', '+favNum(it)+')';
  return '<button type="button" class="tgb'+(here?' here':'')+'" data-fav="'+i+'" title="'+esc(q)+'" aria-label="'+esc(q)+'">'+t+(here?' \u2713':'')+
      '</button>';
}
function tgCell(n,r,pre){
  const t=esc((pre||'')+tgText(n,r));
  if(isM17(n)||isNodes(n)&&isEcho(r.tg))return boardTune(n,r,t);
  if(!canTune(n,r))return t;
  const num=String(+r.tg),here=isOn(n,num),q=here?tunerName()+' is on '+tgText(n,r)+' now':tuneQ(n,num);
  return '<button type="button" class="tgb'+(here?' here':'')+'" data-tune="'+esc(n)+'" data-num="'+esc(num)+'" data-nm="'+esc(r.tgname||'')+'" title="'+esc(q)+
      '" aria-label="'+esc(q)+'">'+t+(here?' \u2713':'')+'</button>';
}
function tuneQ(n,num){
  const p=S.tune[n];
  return p.kind==='asl'?'Connect to AllStar node '+num:p.kind==='stfu'?'Tune STFU to TG '+num:p.kind==='svx'?'Tune SvxLink to TG '+num:'Tune DMR to TG '+num+
      ' on '+p.label;
}
function tuneMsg(t,cls,ms){
  let m=$('tunemsg');
  if(!m){m=document.createElement('div');m.id='tunemsg';m.setAttribute('role','status');m.setAttribute('aria-live','polite');document.body.appendChild(m);}
  m.className=cls||'';
  m.textContent=t;
  clearTimeout(S.tuneMsgT);
  if(ms)S.tuneMsgT=setTimeout(()=>{const x=$('tunemsg');if(x)x.remove();},ms);
}
function openTune(btn,n,num,nm){
  closeMenu();
  const p=S.tune&&S.tune[n];if(!p)return;
  if(isOn(n,num)){tuneMsg(tunerName()+' is already on '+(p.kind==='asl'?'node ':'TG ')+num+'.','good',4000);return;}
  if(S.tuning){tuneMsg('A tune is already running - wait for it.','bad',4000);return;}
  S.tuning=true;btn.classList.add('busy');btn.setAttribute('aria-busy','true');
  tuneMsg((p.kind==='asl'?'Connecting to AllStar node '+num:tuneQ(n,num).replace(/^Tune/,'Tuning'))+'...'+(p.kind==='dmr'?
      ' A DMR network change can take a while.':''),'',0);
  const done=()=>{S.tuning=false;document.querySelectorAll('.tgb.busy').forEach(x=>{x.classList.remove('busy');x.removeAttribute('aria-busy');});};
  followTune(n);
  fetch('api/tune',{method:'POST',signal:tuneStop(),headers:{'Content-Type':'application/json','X-Requested-With':'XMLHttpRequest'},body:JSON.stringify({n:n,num:num,name:nm})})
   .then(r=>{if(r.status===401){done();expired();throw 0;}return r.json().then(j=>({ok:r.ok,j}));}).then(({ok,j})=>{
     done();const good=ok&&j.ok;tuneMsg(good?(j.message||'Done'):(j.error||j.message||'Not tuned'),good?'good':'bad',good?5000:9000);
     if(good){S.tuneKey='';pollTune();}
   }).catch(x=>{if(x===0)return;done();tuneLost(x);});
}

function buildTabs(){
  $('tabs').innerHTML='<button role="tab" data-tab="overview" aria-selected="false">Overview</button><button role="tab" id="netsbtn" aria-haspopup="menu" aria-expanded="false" aria-selected="false"><span id="netslab">Networks</span> <span class="cv" aria-hidden="true">\u25BE</span></button><button role="tab" data-tab="settings" aria-selected="false">Settings</button>';
}
const GRP=['AllStar','SvxLink','DMR','YSF','D-STAR','P25','NXDN','M17','FCS'];
function stOf(n){return net(n).enabled?(((S.nets[n]&&S.nets[n].status)||{}).state||'off'):'off';}
const PAGES=[['act','Active now'],['favs','Favorites']];
function pageOf(tab){return tab&&tab.startsWith('page-')?tab.slice(5):null;}
const MODES={ysf:'YSF',fcs:'FCS',dstar:'D-STAR',p25:'P25',nxdn:'NXDN',m17:'M17'};
function modeOf(tab){return tab&&tab.startsWith('mode-')&&MODES[tab.slice(5)]?tab.slice(5):null;}
function modeIds(t){const nets=(S.settings&&S.settings.networks)||{};return ncOrder(nets).filter(n=>nets[n].type===t);}
function soloIds(){const t=modeOf(S.tab);return t?modeIds(t):S.tab.startsWith('net-')?[S.tab.slice(4)]:[];}
function inSolo(n){return soloIds().includes(n);}
function bestSt(ids){const a=ids.map(stOf);return ['live','connecting','error','setup'].find(x=>a.includes(x))||'off';}
function netItems(pages){
  const out=[];
  let g=-1;
  if(pages){out.push({head:'Pages'});PAGES.forEach(([k,l])=>out.push({v:'p:'+k,label:l,st:'live',cur:S.tab==='page-'+k}));}
  const seen={};
  netOrder().forEach(n=>{
    const k=grpOf(net(n)),t=net(n).type;
    if(MODES[t]){
      if(seen[t])return;
      seen[t]=1;
      if(g<3){out.push({head:'Reflectors'});g=3;}
      const ids=modeIds(t);
      out.push({v:'m:'+t,label:MODES[t]+(ids.length>1?' ('+ids.length+')':''),st:bestSt(ids),cur:S.tab==='mode-'+t});
      return;
    }
    if(k!==g){g=k;out.push({head:GRP[k]});}
    out.push({v:'n:'+n,label:net(n).name||n,st:stOf(n),cur:S.tab==='net-'+n});
  });
  return out;
}
function closeMenu(){
  const m=$('menu');if(m)m.remove();
  document.removeEventListener('keydown',menuKey,true);document.removeEventListener('pointerdown',menuOut,true);window.removeEventListener('resize',closeMenu);
  if(S.menuBtn){S.menuBtn.setAttribute('aria-expanded','false');S.menuBtn=null;}
}
function menuOut(e){const m=$('menu');if(m&&!m.contains(e.target)&&!(S.menuBtn&&S.menuBtn.contains(e.target)))closeMenu();}
function menuKey(e){
  const m=$('menu');if(!m)return;
  if(e.key==='Escape'||e.key==='Tab'){if(e.key==='Escape')e.preventDefault();const b=S.menuBtn;closeMenu();if(b&&e.key==='Escape')b.focus();return;}
  if(e.key==='ArrowDown'||e.key==='ArrowUp'||e.key==='Home'||e.key==='End'){
    e.preventDefault();const it=[...m.querySelectorAll('.mi:not([hidden])')];if(!it.length)return;let i=it.indexOf(document.activeElement);
    i=e.key==='Home'?0:e.key==='End'?it.length-1:e.key==='ArrowDown'?(i+1)%it.length:(i<=0?it.length-1:i-1);it[i].focus();
  }
}
function placeMenu(m,btn){
  const P=8,W=document.documentElement.clientWidth,H=document.documentElement.clientHeight,r=btn.getBoundingClientRect();
  m.style.maxWidth=(W-2*P)+'px';m.style.maxHeight=(H-2*P)+'px';m.style.left='0px';m.style.top='0px';
  const mw=m.offsetWidth;let x=r.left;
  if(x+mw>W-P)x=r.right-mw;
  x=Math.max(P,Math.min(x,W-P-mw));
  const below=Math.floor(H-P-(r.bottom+4)),above=Math.floor(r.top-4-P);let y;
  if(m.scrollHeight<=below||below>=above){m.style.maxHeight=Math.max(60,Math.min(H-2*P,below))+'px';y=r.bottom+4;}
  else{m.style.maxHeight=Math.max(60,Math.min(H-2*P,above))+'px';y=r.top-4-m.offsetHeight;}
  y=Math.max(P,Math.min(y,H-P-m.offsetHeight));y=Math.floor(y);x=Math.floor(x);
  m.style.left=Math.round(x)+'px';m.style.top=Math.round(y)+'px';
}
function openMenu(btn,items,pick,label){
  if(S.menuBtn===btn){closeMenu();return;}
  closeMenu();
  const m=document.createElement('div');m.id='menu';m.setAttribute('role','menu');m.setAttribute('aria-label',label||'Networks');
  m.innerHTML=items.map(x=>x.head?'<div class="mh" role="presentation">'+esc(x.head)+'</div>':
      '<button type="button" role="menuitem" class="mi'+(x.cur?' cur':'')+'" data-v="'+esc(x.v)+'"><span class="dot '+esc(x.st||'none')+'"></span><span>'+esc(x.label)+'</span>'+(x.cur?
      '<span class="ck" aria-hidden="true">\u2713</span>':'')+'</button>').join('');
  document.body.appendChild(m);
  S.menuBtn=btn;btn.setAttribute('aria-expanded','true');
  placeMenu(m,btn);
  m.addEventListener('click',e=>{
    const b=e.target.closest('button[data-v]');
    if(!b)return;
    const f=S.menuBtn;
    closeMenu();
    pick(b.dataset.v);
    if(f&&document.body.contains(f))f.focus();
  });
  document.addEventListener('keydown',menuKey,true);document.addEventListener('pointerdown',menuOut,true);window.addEventListener('resize',closeMenu);
  const first=m.querySelector('.mi.cur')||m.querySelector('.mi');if(first)first.focus({preventScroll:false});
}
function grpOf(nd){const t=(nd||{}).type;return t==='aslnodes'?0:t==='svx'?1:t==='ysf'?3:t==='dstar'?4:t==='p25'?5:t==='nxdn'?6:t==='m17'?7:t==='fcs'?8:2;}
function ncRank(nd){
  nd=nd||{};
  const t=nd.type,l=nd.nc_lists||[];
  return t==='aslnodes'?0:l.includes('STFU')?3:t==='ysf'?4:t==='dstar'?5:t==='p25'?6:t==='nxdn'?7:t==='m17'?10:t==='fcs'?11:nd.nc_group||
      l.some(x=>x==='DMR'||x.startsWith('NET_'))||['bm','tgif','hu','svx'].includes(t)?2:20;
}
function ncOrder(nets){return Object.keys(nets).map((n,i)=>[n,i,ncRank(nets[n])]).sort((a,b)=>a[2]-b[2]||a[1]-b[1]).map(x=>x[0]);}
function netOrder(nets){
  nets=nets||(S.settings&&S.settings.networks)||{};
  return Object.keys(nets).map((n,i)=>[n,i,grpOf(nets[n])]).sort((a,b)=>a[2]-b[2]||a[1]-b[1]).map(x=>x[0]);
}
function buildOverview(){
  const a=S.settings&&S.settings.active||{};
  $('cols').innerHTML=favCols()?
      '<div class="col favcol" aria-label="Favorites"><div class="colh"><span class="dot live"></span><span class="colt" style="cursor:default">Favorites</span><span class="n" id="favc"></span></div><div class="msg">'+
      esc('Tunes go to '+tunerName())+'</div><div class="list" id="favl"></div></div>':(a.hide?
      '<div class="col"><div class="msg">Active now and Favorites are both hidden. Turn either one on in Settings, or open a network from the Networks menu.</div></div>':
      '');
  applyLook();paintActive();
}
function lookOn(el,o){
  if(!el)return;
  const w=+(o&&o.w)||0,fs=+(o&&o.fs)||100;
  el.classList.toggle('w',w>0);
  if(w>0)el.style.setProperty('--w',Math.round(w*100/fs)+'px');else el.style.removeProperty('--w');
  el.style.zoom=fs===100?'':String(fs/100);
}
function actLook(el,a){
  el.classList.remove('w');el.style.removeProperty('--w');el.style.zoom='';
  setFit(el,{big:.5+Math.max(1,Math.min(3,+(a&&a.rows)||1))/2});
}
function applyLook(){
  const st=S.settings||{},a=st.active||{},a2=$('act');
  if(a2){a2.hidden=!!a.hide;actLook(a2,a);}
  const pl=$('pgl');if(pl)actLook(pl,a);
  lookOn(document.querySelector('.col.favcol'),st.favs||{});
  const sn=soloIds()[0];if(sn&&$('solobody'))soloSize(sn);
}
function ago(s){return s<60?'just now':s<3600?Math.floor(s/60)+'m ago':s<86400?Math.floor(s/3600)+'h ago':'over a day ago';}
function avgLen(a,def,lo,hi){
  const v=a.map(x=>String(x||'').length).filter(x=>x>0);
  const m=v.length>=3?v.reduce((t,x)=>t+x,0)/v.length:def;
  return Math.max(lo,Math.min(hi,Math.round(m)));
}
function setFit(el,o){if(!el)return;for(const k in o){const v=String(o[k]);if(el.style.getPropertyValue('--'+k)!==v)el.style.setProperty('--'+k,v);}}
function favFit(){
  const it=(S.favs&&S.favs.items)||[],al=avgLen(it.map(x=>x.label),13,6,20),an=avgLen(it.map(x=>favNum(x)),6,3,12)+1;
  return {an,need:al+1+an+3};
}
function actFit(F){
  const an=avgLen(F.map(x=>net(x.n).name||x.n),6,3,10),ac=avgLen(F.map(x=>x.r.call),6,4,10),ag=avgLen(F.map(x=>tgText(x.n,x.r)),8,4,14)+1;
  const row=Math.max(8,...F.map(x=>String(x.r.call||'').length+String(tgText(x.n,x.r)||'').length));
  return {need:8+an+1+ac+2+ag+3,min:14+Math.min(row,22),minc:5+ac+2+Math.min(ag,8)+2};
}
function filterOf(){return (S.settings&&S.settings.filter)||{};}
function filterOn(){return filterOf().on===true;}
function filterNet(k){return k.startsWith('*')?(MODES[k.slice(1)]||k.slice(1))+' reflectors':net(k).name||k;}
function filterRuns(){return filterOf().lines.some(x=>Object.entries(S.settings.networks).some(([n,nd])=>nd.enabled&&(x.net===n||x.net==='*'+nd.type)));}
function nothingYet(){return !filterOn()?'Nothing heard yet.':filterRuns()?'Nothing heard on your filter list yet.':'Every network on your filter list is off. Turn one on in Settings.';}
function syncFilter(){
  const on=filterOn(),q=(on?'Show everything again':'Show only your filter list')+(S.auth?'':' (log in first)');
  if(S.filterWas!==on){S.filterWas=on;['actl','pgl'].forEach(i=>{if($(i))$(i).rowOrder='';});}
  document.querySelectorAll('button[data-actf]').forEach(b=>{
    setIf(b,'hidden',!on&&!(S.auth&&(filterOf().lines||[]).length)||b.closest('#pg')&&pageOf(S.tab)!=='act');setIf(b,'disabled',!S.auth);
    if(b.getAttribute('aria-pressed')!==String(on))b.setAttribute('aria-pressed',String(on));setIf(b,'title',q);if(b.getAttribute('aria-label')!=='Filter: '+q)b.setAttribute('aria-label','Filter: '+q);
  });
}
function switchFilter(){
  fetch('api/filter',{method:'POST',headers:{'Content-Type':'application/json','X-Requested-With':'XMLHttpRequest'},body:JSON.stringify({on:!filterOn()})})
   .then(r=>{if(r.status===401){expired();throw 0;}return r.json();}).then(j=>{if(!j.ok)tuneMsg(j.error||'Not changed','bad',6000);}).catch(x=>{if(x!==0)tuneMsg('No answer from Last Heard','bad',6000);});
}
function shortR(r){return !r.live&&typeof r.dur==='number'&&r.dur<KERCHUNK;}
function feedEvict(F){const c={};F.forEach(x=>{c[x.n]=(c[x.n]||0)+1;});for(let i=F.length-1;i>=0;i--)if(c[F[i].n]>FEED_MIN){F.splice(i,1);return;}F.pop();}
const ACTG=[['VoIP',[['asl','AllStar Link'],['echo','EchoLink'],['svx','SvxLink']]],
  ['Digital Voice',[['dmr','DMR'],['stfu','STFU'],['ysf','YSF'],['fcs','FCS'],['p25','P25'],['nxdn','NXDN'],['xlx','XLX'],['dstar','D-Star'],['m17','M17']]]];
function actModes(id,nd){
  const k=netKind(id,nd);
  return k==='ASL'?['asl','echo']:k==='DSTAR'?[/^XLX/i.test(String(nd.reflector||''))?'xlx':'dstar']:[k.toLowerCase()];
}
function actMode(n,r){const m=actModes(n,net(n));return m.length>1?(isEcho(r&&r.tg)?'echo':'asl'):m[0];}
function actRows(){
  const act=(S.settings&&S.settings.active)||{},mo=act.modes||[],off=act.modes?[]:act.off||[],only=filterOn();
  return (S.feed||[]).filter(x=>S.settings.networks[x.n]&&net(x.n).enabled&&(only?x.m:!off.includes(x.n)&&!mo.includes(actMode(x.n,x.r)))&&
      !shortR(x.r)).slice(0,FEED_MAX);
}
function fullName(n,r){
  const v=isM17(n)?r.name:isNodes(n)?(r.tgname||r.name):r.tgname;
  if(String(v||'').trim())return String(v).trim();
  const num=String(r.tg||'').replace(/^0+(?=\d)/,''),it=((S.favs&&S.favs.items)||[]).find(x=>(x.nets||[]).includes(n)&&String(x.num)===num);
  return it?String(it.label||''):'';
}
const FILTER_BTN='<button type="button" class="btn small actp" data-actf aria-pressed="false" hidden>Filter</button>';
const PAUSE_BTN='<button type="button" class="btn small actp" data-actp aria-pressed="false" title="Pause: stop new entries moving the lists" aria-label="Pause: stop new entries moving the lists">Pause</button><span class="actn" hidden></span>';
function setIf(el,k,v){if(el[k]!==v)el[k]=v;}
function syncPause(){
  const p=S.paused,k=S.newKeys.size,q=p?'Resume'+(k?' ('+k+' new)':''):'Pause: stop new entries moving the lists',t=p?(k?k+' new':'paused'):'';
  document.querySelectorAll('button[data-actp],#pause').forEach(b=>{
    if(b.getAttribute('aria-pressed')!==String(p))b.setAttribute('aria-pressed',String(p));setIf(b,'textContent',p?'Resume':'Pause');
    if(b.hasAttribute('data-actp')){setIf(b,'title',q);if(b.getAttribute('aria-label')!==q)b.setAttribute('aria-label',q);}
  });
  document.querySelectorAll('[data-actp]+.actn').forEach(x=>{setIf(x,'textContent',t);setIf(x,'hidden',!p);});
  setIf($('newcount'),'textContent',p&&k?k+' new':'');
}
function togglePause(){
  if(S.paused){
    S.paused=false;const b=S.buf;S.buf=[];S.bulk=true;
    try{b.forEach(apply);}finally{S.bulk=false;}
    S.newKeys=new Set();Object.keys(S.nets).forEach(paintStatus);repaintTune();
  }else{S.paused=true;S.newKeys=new Set();}
  syncPause();
}
function afRow(n,r,at,net1,line){
  const tt=tCell(n,r);
  return '<div class="af'+(r.live?' live':'')+'" '+at+' title="'+esc(rTitle(r))+'"><span class="r1"><span class="t" title="'+tt+'">'+
      tt.split(' ').pop().replace(/^(\d+:\d\d)(:\d\d)$/,'$1<span class="sec">$2</span>')+'</span>'+net1+'<span class="c">'+cCell(n,r)+'</span></span><span class="g">'+
      tgCell(n,r).replace(/(^|>)((?:TG|Node|EchoLink) )/,'$1<span class="fp">$2</span>')+'</span>'+line+'</div>';
}
function afHtml(x){
  const n=x.n,r=x.r,nm=net(n).name||n,fn=fullName(n,r);
  const go='<button type="button" class="afn" data-go="'+esc(n)+'" title="'+esc('Open '+nm)+'">'+esc(nm)+'</button>';
  return afRow(n,r,'data-f="'+esc(x.f)+'"',go,'<span class="anm" title="'+esc(fn)+'">'+go+(fn?'<span class="nn"> \u00b7 </span>':'')+esc(fn)+'</span>');
}
function fitCols(){setFit(document.querySelector('.col.favcol'),favFit());}
const DWELL=1000,TOUCHED=4000;
function rowOrder(h){return (h.match(/ data-f="[^"]*"/g)||[]).join('');}
function dwellPaint(el,h){
  const o=rowOrder(h),now=Date.now();
  if(S.pressAt&&now-S.pressAt<10000)return false;
  if(el.rowOrder&&o!==el.rowOrder){
    const wait=Math.max((el.movedAt||0)+DWELL,(S.holdAt||0)+TOUCHED)-now;
    if(wait>0){if(!S.dwellT)S.dwellT=setTimeout(()=>{S.dwellT=0;paintActive();},wait+20);return false;}
  }
  if(o!==el.rowOrder){el.rowOrder=o;el.movedAt=now;}
  el.innerHTML=h;return true;
}
function holdRows(e){if(e.target&&e.target.closest&&e.target.closest('#actl,#pgl'))S.holdAt=Date.now();}
function pressRows(e){if(e.target&&e.target.closest&&e.target.closest('#actl,#pgl'))S.pressAt=Date.now();}
function pressEnd(){if(S.pressAt)setTimeout(()=>{S.pressAt=0;paintActive();},100);}
function scrollRows(e){if(['actl','pgl'].some(i=>$(i)&&e.target.contains($(i))))S.holdAt=Date.now();}
['pointerdown','pointermove','wheel','touchmove'].forEach(t=>document.addEventListener(t,holdRows,{capture:true,passive:true}));
document.addEventListener('pointerdown',pressRows,true);
['pointerup','pointercancel'].forEach(t=>document.addEventListener(t,pressEnd,true));
document.addEventListener('scroll',scrollRows,{capture:true,passive:true});
function paintActive(){
  if(S.bulk||S.paintQ)return;
  S.paintQ=requestAnimationFrame(()=>{S.paintQ=0;paintActiveNow();});
}
const DOWN_SEC=60;
function downNets(){
  const now=Date.now()/1000,by={};
  Object.keys(S.nets).forEach(n=>{
    const st=(S.nets[n]||{}).status||{},t=net(n).type;
    if(!net(n).enabled||st.state!=='error'||!st.down||now-st.down<DOWN_SEC)return;
    const k=MODES[t]?MODES[t]+' reflectors':net(n).name||n;by[k]=Math.min(by[k]||st.down,st.down);
  });
  return Object.keys(by).map(k=>[k,by[k]]).sort((a,b)=>a[1]-b[1]);
}
function downText(){
  const d=downNets();if(!d.length)return '';
  return 'Not answering: '+d.slice(0,3).map(([k,t])=>k+' since '+new Date(t*1000).toTimeString().slice(0,5)).join(', ')+(d.length>3?' and '+(d.length-3)+' more':'');
}
function paintDown(){const t=downText();document.querySelectorAll('.actdown').forEach(e=>{if(e.textContent!==t)e.textContent=t;e.hidden=!t;});}
setInterval(()=>{if(S.settings)paintDown();},30000);
function paintActiveNow(){
  fitCols();
  paintFavs();
  const a=$('act');if(!a||!S.settings)return;
  if(!$('actl')){a.innerHTML='<div class="lab"><span>Active now</span>'+FILTER_BTN+PAUSE_BTN+'</div><div class="actdown" hidden></div><div id="actl"></div>';syncPause();}
  paintDown();syncFilter();
  const l=$('actl'),F=actRows();
  S.actHtml=F.map(x=>afHtml(x)).join('');
  if(S.menuBtn&&l.contains(S.menuBtn)){paintPage();return;}
  S.actFit=actFit(F);setFit(a,S.actFit);
  const h=S.actHtml||'<div class="msg">'+esc(nothingYet())+'</div>';
  if(S.actLast!==h&&dwellPaint(l,h))S.actLast=h;
  paintPage();
}
function paintPage(){
  const pk=pageOf(S.tab),l=$('pgl');if(!pk||!l)return;
  syncFilter();
  if(pk==='act'){
    if(S.menuBtn&&l.contains(S.menuBtn))return;
    const F=actRows();setFit(l,S.actFit||{});
    $('pgname').textContent='Active now';
    const h=F.map(x=>afHtml(x)).join('');
    if(S.pgLast!==h&&dwellPaint(l,h))S.pgLast=h;
    $('pgcount').textContent=(l.querySelectorAll('.af').length||'')+'';
    $('pgmsg').textContent=h?(filterOn()?'Only your filter list':'Last heard on every network')+', newest first, up to 200. Tap a network name to open it, a number to tune it.':
        filterOn()?nothingYet():'Nothing heard yet - no network is running, or all are off in Settings, Active now.';
    return;
  }
  setFit(l,favFit());$('pgname').textContent='Favorites';const items=(S.favs&&S.favs.items)||[],now=Date.now()/1000;
  const h=favOrder().map(i=>favHtml(items[i],i,now)).join('');if(S.pgLast!==h){S.pgLast=h;l.innerHTML=h;l.rowOrder='';}$('pgcount').textContent=items.length||'';
  $('pgmsg').textContent=items.length?'Tunes go to '+tunerName():'No favorites yet - add them on the network cards in Settings, or import them from Node Controller there.';
}
function repaintTune(){
  if(S.bulk)return;
  paintSoloBody();
  paintActive();
}
function pollTune(){
  if(!S.auth||document.hidden)return;
  fetch('api/tune-status',{cache:'no-store'}).then(r=>{if(r.status===401){expired();throw 0;}return r.json();}).then(j=>{
    if(!j||!j.ok)return;const k=JSON.stringify([j.tune,j.on,j.favs_on,j.tuner]);if(k===S.tuneKey||S.tuning)return;
    S.tuneKey=k;S.tune=j.tune||null;S.on=j.on||{};S.favOn=j.favs_on||[];if(S.favs&&j.tuner)S.favs.tuner=j.tuner;repaintTune();
  }).catch(()=>{});
}
function soloHtml(n,r){
  const m=isM17(n),st=r.live?'on air':m?(r.err?'no answer':r.t?'quiet':''):dfmt(r.dur);
  const line=[fullName(n,r),st,r.name,r.tgname,r.via].map(x=>String(x==null?'':x).trim()).filter((x,i,a)=>x&&a.indexOf(x)===i).join(' \u00b7 ');
  return afRow(n,r,'data-n="'+esc(n)+'" data-k="'+esc(r.k)+'"','<span class="afn">'+esc(net(n).name||n)+'</span>','<span class="anm" title="'+esc(line)+'">'+esc(line)+'</span>');
}
function soloSize(n){
  const rows=soloIds().flatMap(i=>(S.nets[i]?S.nets[i].rows:[]).map(r=>({n:i,r})));
  setFit($('solobody'),Object.assign(actFit(rows),{big:Math.max(70,Math.min(150,+(net(n)||{}).fs||100))/100}));
}
function paintSoloBody(){
  const b=$('solobody');if(!b||!soloIds().length)return;
  soloSize(soloIds()[0]);
  b.innerHTML=soloIds().map(n=>(S.nets[n]?S.nets[n].rows:[]).map(r=>soloHtml(n,r)).join('')).join('');
}
function buildSolo(){
  const ids=soloIds(),n=ids[0],t=modeOf(S.tab);
  if(!n&&!t)return;
  $('soloname').textContent=t?MODES[t]+' reflectors':net(n).name||n;
  paintSoloBody();
  paintStatus(n);
}
const TYPES={
  bm:'BrandMeister live feed',
  tgif:'TGIF Live Watch',
  hu:'Ham United dashboard, checked on a timer',
  svx:'SvxLink reflector dashboard, checked on a timer',
  aslnodes:'AllStar and EchoLink nodes, through AllStarLink stats',
  m17:'M17 reflector dashboards, for your M17 favorites',
  ysf:'YSF reflector dashboards, for your YSF favorites',
  dstar:'D-STAR reflector dashboards, for your D-STAR favorites',
  p25:'P25 reflector dashboards, for your P25 favorites',
  nxdn:'NXDN reflector dashboards, for your NXDN favorites',
  fcs:'FCS server dashboards, for your FCS rooms',
  socketio:'socket.io feed',
  json:'JSON address, checked on a timer',
  html:'Web page table, checked on a timer',
  fdmr:'FDMR-Monitor dashboard, live'
};
const FIELDS={
 bm:['url','path','join','tgs','tg_names_url'],
 tgif:['url','tgs','tg_names_url'],
 hu:['url','tz','tgs'],
 svx:['url','tgs'],
 aslnodes:['tgs','url'],
 m17:['tgs'],
 ysf:['tgs'],
 dstar:['tgs'],
 p25:['tgs'],
 nxdn:['tgs'],
 fcs:['tgs'],
 socketio:['url','path','event','join','tgs','tg_names_url'],
 json:['url','utc','tgs','tg_names_url'],
 html:['url','utc','tgs','tg_names_url'],
 fdmr:['url','tz','tgs','tg_names_url']};
const LABEL={
  url:['Feed address','https://...'],
  path:['socket.io path','/socket.io'],
  join:['Rooms to join','comma list'],
  event:['Event name','mqtt'],
  utc:['Times on the site are UTC',''],
  tz:['Site time zone','America/Chicago'],
  tg_names_url:['Talkgroup names address','optional']
};
const FEEDF=[['poll','Check every (seconds)','Feeds checked on a timer: Ham United, SvxLink, AllStar, JSON and web page feeds. Some keep a longer gap: Ham United and web page tables 5 seconds, reflector dashboards 10 seconds, SvxLink and AllStar 5 seconds (the AllStar keyed list also shows EchoLink nodes linked to AllStar). BrandMeister, TGIF and FDMR are live.'],
 ['history','Past key-ups loaded on connect','BrandMeister and TGIF, when the feed connects.'],['keep','Rows kept','Rows each network table keeps.']];
function draft(){if(!S.draft||!S.dirty)S.draft=JSON.parse(JSON.stringify(S.settings));return S.draft;}
function fieldHtml(id,nd,f){
  const lab=LABEL[f]||[f,''];let label=lab[0],ph=lab[1];
  const fid='f-'+id+'-'+f,v=nd[f]==null?'':nd[f];
  if(f==='tgs'){
    const w=[...new Set((nd.favs||[]).map(favNum))];
    return '<span>'+(nd.type==='aslnodes'?'Nodes watched':isM17T(nd.type)?'Watched':'Talkgroups')+'</span><span class="note">'+(w.length?'Your favorites: '+esc(w.join(', ')):
        'No favorites yet, so its table stays empty - add some below')+'</span>';
  }
  if(f==='utc')return '<label class="chk"><input type="checkbox" id="'+fid+'" data-n="'+esc(id)+
      '" data-f="'+f+'"'+(v?' checked':'')+'> '+esc(label)+'</label>';
  return '<label for="'+fid+'">'+esc(label)+'</label><input id="'+fid+'" type="text" data-n="'+
      esc(id)+'" data-f="'+f+'" placeholder="'+esc(ph)+'" value="'+esc(v)+'">';
}
function loginBox(where){
  return '<div class="loginbox"><h3>Log in</h3><p class="note">'+esc(where)+
      '</p><input type="password" id="pw2" autocomplete="current-password" aria-label="Root password" placeholder="Root password"><button id="login2">Log in</button><div class="lerr" id="lerr2" role="alert"></div></div>';
}
const REFK=['YSF','P25','NXDN','DSTAR','M17','FCS'];
function netKind(id,nd){const t=(nd||{}).type;return id==='brandmeister'||t==='bm'?'STFU':t==='aslnodes'?'ASL':t==='svx'?'SVX':isM17T(t)?t.toUpperCase():'DMR';}
function favKey(f){return [f.mode,String(f.num).toUpperCase(),String(f.net||'').toLowerCase(),f.module||''].join('|');}
function favWhat(f){return (FAVMODE[f.mode]||f.mode)+' \u00b7 '+favNum(f)+(f.net?' \u00b7 '+f.net:'');}
function favEditor(id,nd){
  const k=netKind(id,nd),ref=REFK.includes(k),fs=nd.favs||[],info=S.info||{},offer=(info.nc_favs||{})[id]||[],have=new Set(fs.map(favKey)),mx=info.fav_max||200;
  const auto=(info.auto_links||{})[id]||[],lim=info.links_max||6,lk=ref?'Last heard links (comma between, '+lim+' at most)':'';
  let h='<div class="fved" style="grid-column:1/-1"><h4 class="lhh">Favorites <span class="note">('+fs.length+' of '+mx+')</span>';
  if(offer.length)h+=' <button type="button" class="btn small" data-favimp="'+esc(id)+'" aria-expanded="'+(S.imp===id)+'">Import from Node Controller\u2026</button>';
  h+='</h4>';
  if(S.imp===id){
    h+='<div class="fvimp"><p class="note">Tick the Node Controller favorites to add to '+esc(nd.name||id)+'. Greyed ones are already here.</p>';
    offer.forEach((f,j)=>{const on=have.has(favKey(f));
      h+='<label class="chk"><input type="checkbox" data-impx="'+j+'"'+(on?' checked disabled':'')+'> '+esc(f.label)+' <small class="note">'+esc(favWhat(f)+(f.general?' (Node Controller general DMR list)':''))+'</small></label>';});
    h+='<div class="row"><button type="button" class="btn small" data-impgo="'+esc(id)+'">Add ticked</button><button type="button" class="btn small" data-impall="'+esc(id)+'">Add all</button><button type="button" class="btn small" data-favimp="'+esc(id)+'">Close</button></div></div>';
  }
  if(!fs.length)h+='<p class="note">None yet. '+(offer.length?'Import them from Node Controller, or add one below.':'Add one below.')+'</p>';
  fs.forEach((f,i)=>{const at=esc(id)+':'+i;
    h+='<div class="fvr"><input type="text" maxlength="40" data-favlabel="'+at+'" value="'+esc(f.label)+'" aria-label="Name of '+esc(f.label)+'"><span class="note fvn">'+esc(favWhat(f))+'</span>'+
        (ref?'<input type="text" maxlength="300" data-favlinks="'+at+'" value="'+esc((f.links||[]).join(', '))+'" placeholder="'+esc(auto[i]?auto[i]+' (found by itself)':'Last heard link, e.g. https://dashboard.example/')+'" title="'+esc(lk)+'" aria-label="'+esc(lk)+' for '+esc(f.label)+'">':'<span></span>')+
        '<button type="button" class="btn small" data-favdel="'+at+'" title="Remove '+esc(f.label)+'" aria-label="Remove '+esc(f.label)+'">\u2715</button></div>';});
  const np=k==='ASL'?'Node number':ref?(k==='M17'?'Reflector, e.g. M17-KCW':k==='DSTAR'?'Reflector, e.g. XLX020 A':k==='FCS'?'Room, e.g. FCS002-90':k==='YSF'?'Reflector number':'Talkgroup'):'Talkgroup';
  h+='<div class="fvr fvadd"><input type="text" maxlength="24" id="fa-'+esc(id)+'-num" placeholder="'+esc(np)+'" aria-label="'+esc(np)+'">'+
      (k==='M17'?'<input type="text" maxlength="4" id="fa-'+esc(id)+'-mod" placeholder="Module A-Z" aria-label="Module">':'')+
      '<input type="text" maxlength="40" id="fa-'+esc(id)+'-label" placeholder="Name (optional)" aria-label="Name">'+
      (ref?'<input type="text" maxlength="300" id="fa-'+esc(id)+'-links" placeholder="Last heard link(s)" aria-label="'+esc(lk)+'">':'')+
      '<button type="button" class="btn small" data-favadd="'+esc(id)+'">Add</button></div></div>';
  return h;
}
function filterCard(d,ids){
  const f=d.filter||(d.filter={on:false,lines:[]}),nets=d.networks,keys=[...new Set(ids.map(n=>MODES[nets[n].type]?'*'+nets[n].type:n))];
  const nm=k=>k.startsWith('*')||!nets[k]?filterNet(k):nets[k].name||k;
  let h='<div class="card"><div class="cardh"><h3>Filter</h3><span class="note">'+(f.lines.length?(f.on?'On, ':'Off, ')+f.lines.length+(f.lines.length===1?' line':' lines'):'No lines yet')+'</span>'+foldBtn('_flt')+
      '</div><div id="g-_flt"'+(folded('_flt')?' hidden':'')+'><p class="note">While it is on, Overview and Active now show only the calls on this list and read only its networks. The same number on another network does not get through. A line is a talkgroup number, or part of a talkgroup\'s name. A number is safer, because a call can come without its name. On AllStar and the reflectors only your favorites are read, so add those there too.</p>'+
      '<label class="chk"><input type="checkbox" id="flton"'+(f.on?' checked':'')+(f.lines.length?'':' disabled')+'> Show only this list</label><div class="fved">';
  f.lines.forEach((x,i)=>{h+='<div class="fvr fltr"><span class="flt">'+esc(x.text)+'</span><span class="note fvn">'+esc(nm(x.net))+'</span><button type="button" class="btn small" data-fltdel="'+i+'" title="Remove '+esc(x.text)+'" aria-label="Remove '+esc(x.text)+' on '+esc(nm(x.net))+'">\u2715</button></div>';});
  return h+'<div class="fvr fvadd fltr"><input type="text" maxlength="60" id="flt-text" placeholder="Number or name" aria-label="Talkgroup number or part of its name"><select id="flt-net" aria-label="Network">'+
      keys.map(k=>'<option value="'+esc(k)+'"'+(k===(S.fltNet||'tgif')?' selected':'')+'>'+esc(nm(k))+'</option>').join('')+'</select><button type="button" class="btn small" id="fltadd">Add</button></div></div></div></div>';
}
function buildSettings(){
  if(!S.settings)return;
  if(!S.auth){$('set').innerHTML='<h2>Settings</h2>'+loginBox('Settings need the node\'s root password.');return;}
  const d=draft(),nets=d.networks,ids=ncOrder(nets),info=S.info||{},defs=info.defaults||
      ['brandmeister','tgif','hamsunited','svxlink','m17','ysf','dstar','aslfav'];
  let h='<h2>Settings</h2>';
  const act=d.active||(d.active={off:[],modes:[],all:false});
  if(!act.modes)act.modes=[];
  h+='<div class="card"><div class="cardh"><h3>Active now</h3><span class="note">'+(act.hide?'Column hidden on Overview':'')+'</span>'+foldBtn('_act')+
      '</div><div id="g-_act"'+(folded('_act')?' hidden':'')+
      '><p class="note">Active now lists the last heard on these modes, newest first, up to 200 (each network keeps at least its newest 5). DMR covers every DMR network; each reflector mode covers all its reflectors.</p>';
  const cnt={};
  ids.forEach(x=>{const nd=nets[x];if(!nd.enabled)return;actModes(x,nd).forEach(m=>{
    const fs=nd.favs||[],has=m==='echo'?fs.some(f=>f.mode==='EchoLink'):m==='asl'?fs.some(f=>f.mode!=='EchoLink'):fs.length>0;
    if(has)cnt[m]=(cnt[m]||0)+1;});});
  ACTG.forEach(([g,ms])=>{
    h+='<div class="actg"><h4>'+esc(g)+'</h4><div class="acts">';
    ms.forEach(([m,l])=>{const none=!cnt[m];
      h+='<label class="chk'+(none?' none':'')+'"><input type="checkbox" data-actm="'+m+'"'+(none||act.modes.includes(m)?'':' checked')+(none?' disabled':'')+'> '+
          esc(l)+(none?' (none)':'')+'</label>';});
    h+='</div></div>';
  });
  h+='<label class="chk"><input type="checkbox" id="actall"'+(act.all?' checked':'')+
      '> All traffic on these networks, not only the favorites each one keeps</label>';
  h+='<label class="chk"><input type="checkbox" id="acthide"'+(act.hide?' checked':'')+'> Hide the Active now column on Overview</label><div class="grid2">'+
      lookRows('active',act)+'</div></div></div>';
  h+=filterCard(d,ids);
  const fv=d.favs||(d.favs={column:true}),nc=info.nc||{};
  h+='<div class="card"><div class="cardh"><h3>Favorites</h3><span class="note">'+(fv.column===false?'Column hidden on Overview':'')+'</span>'+foldBtn('_favs')+
      '</div><div id="g-_favs"'+(folded('_favs')?' hidden':'')+
      '><p class="note">One list of the favorites of every network that is running, by name. Each network and reflector keeps its own list on its card below: import them from Node Controller, add your own, remove the ones you do not want, and give a reflector the address of its last heard page. A number lights up when it is on the air, with the callsign where the network gives one. Tap a number to tune it with Node Controller.</p><div class="grid2">';
  h+='<span>Column</span><label class="chk"><input type="checkbox" id="favcol"'+(fv.column===false?' checked':'')+
      '> Hide the Favorites column on Overview</label>'+lookRows('favs',fv);
  h+='</div><p class="note">'+(nc.found===false?'Node Controller\'s favorites were not found on this node.':'Node Controller\'s favorites found.')+'</p></div></div>';
  const fd=d.feeds||(d.feeds={poll:3,history:100,keep:50});
  h+='<div class="card"><div class="cardh"><h3>All networks</h3><span class="note">Every '+esc(fd.poll)+' s, '+esc(fd.keep)+' rows'+(fd.low?', low bandwidth':'')+(fd.pause===false?'':', paused off screen')+(d.follow===true?', follows Node Controller':'')+'</span>'+foldBtn('_feeds')+
      '</div><div id="g-_feeds"'+(folded('_feeds')?' hidden':'')+'><p class="note">These apply to every network and reflector. Each network\'s table shows only its own favorites.</p><div class="grid2">';
  FEEDF.forEach(([k,l,nt])=>{h+='<label for="fe-'+k+'">'+esc(l)+'</label><span><input id="fe-'+k+'" type="number" step="1" inputmode="numeric" data-feed="'+k+
      '" value="'+esc(fd[k])+'"><span class="note"> '+esc(nt)+'</span></span>';});
  h+='<span>Off screen</span><span><label class="chk"><input type="checkbox" id="fepause"'+(fd.pause===false?'':' checked')+
      '> Pause what is not on screen</label><span class="note"> Only the networks an open page shows are checked: Overview all of them, Active now the ones it watches, Favorites the ones with favorites, a network or reflector page just that one, and Settings whatever the last page showed. With no page open, or the page hidden, nothing is checked, except that BrandMeister and TGIF favorites are read for 15 more minutes (not with Low bandwidth on). Coming back later, BrandMeister and TGIF load their last key-ups again and the rest catch up, but key-ups while paused can be missed.</span></span>';
  h+='<span>Follow</span><span><label class="chk"><input type="checkbox" id="fefollow"'+(d.follow===true?' checked':'')+
      '> Follow Node Controller</label><span class="note"> When Node Controller changes tabs, Last Heard opens that network\'s page: a reflector mode\'s page (XLX opens D-STAR), STFU, AllStar Favorites for AllStar and EchoLink, and the Favorites page for Phone. On DMR it waits until a network is picked. A tune from Overview, Active now or Favorites opens that network\'s page too. It never leaves this Settings tab. Off, Last Heard stays where you put it.</span></span>';
  h+='<span>Low bandwidth</span><span><label class="chk"><input type="checkbox" id="felow"'+(fd.low?' checked':'')+
      '> Check less often</label><span class="note"> For a node on a slow or metered line. Checks are spread out: AllStar and SvxLink every 15 seconds, timed feeds every 30, reflector dashboards every 60, and each AllStar hub record every 3 minutes. Talkers show a little later and very short key-ups can be missed. BrandMeister and TGIF stay live.</span></span>';
  h+='</div></div></div>';
  const REFG=MODES,seenG={};
  for(const gid of ids){const gt=(nets[gid]||{}).type;
   let grp=[gid];
   if(REFG[gt]){
    if(seenG[gt])continue;
    seenG[gt]=1;grp=ids.filter(x=>nets[x].type===gt);const gk='_r-'+gt,on=grp.filter(x=>nets[x].enabled).length;
    h+='<div class="card refg"><div class="cardh"><h3>'+esc(REFG[gt])+' reflectors</h3><span class="note">'+grp.length+(grp.length===1?' reflector':' reflectors')+
        ', '+on+' running</span><label class="chk grun"><input type="checkbox" data-grun="'+esc(gt)+'"'+(on===grp.length?' checked':'')+
        '> Running</label>'+foldBtn(gk)+'</div><div class="refgin" id="g-'+gk+'"'+(folded(gk)?' hidden':'')+'>';
   }
   for(const id of grp){const nd=nets[id],st=(S.nets[id]&&S.nets[id].status)||{state:'off',msg:''};
    const custom=!defs.includes(id)||(info.removable||[]).includes(id),auto=!!nd.auto;
    h+='<div class="card"><div class="cardh"><span class="dot '+esc(st.state)+'"></span><h3>'+esc(nd.name||id)+'</h3><span class="note">'+
        esc((st.msg||st.state)+(nd.nc_group?' - from Node Controller':''))+'</span><label class="chk grun"><input type="checkbox" data-n="'+esc(id)+
        '" data-f="enabled"'+(nd.enabled?' checked':'')+'> Running</label>'+(custom?'<button class="btn small" data-del="'+esc(id)+'">Remove</button>':
        '')+foldBtn(id)+'</div><div class="grid2" id="g-'+esc(id)+'"'+(folded(id)?' hidden':'')+'>';
    h+='<label for="f-'+id+'-name">Name</label><input id="f-'+id+'-name" type="text" data-n="'+esc(id)+'" data-f="name" value="'+esc(nd.name||'')+'">';
    h+=slider('f-'+id+'-fs','fs',nd.fs,'Text size','data-n="'+esc(id)+'" data-f="fs"');
    h+='<label for="f-'+id+'-type">Feed type</label><select id="f-'+id+'-type" data-n="'+esc(id)+'" data-f="type">'+
        Object.keys(TYPES).map(t=>'<option value="'+t+'"'+(t===nd.type?' selected':'')+'>'+esc(TYPES[t])+'</option>').join('')+'</select>';
    (FIELDS[nd.type]||[]).forEach(f=>{h+=fieldHtml(id,nd,f);});
    h+=favEditor(id,nd);
    h+='</div></div>';
   }
   if(REFG[gt])h+='</div></div>';
  }
  h+='<div class="card"><h3>Access</h3><label class="chk"><input type="checkbox" id="viewopen"'+(d.view_open?' checked':'')+
      '> View without login (Overview and network tabs only - Settings always need the password)</label></div>';
  if((d.nc_skip||[]).length)h+='<div class="card"><h3>Hidden DMR networks</h3><div class="row"><span class="note">Removed here, still in Node Controller: '+
      esc(d.nc_skip.join(', '))+'</span><button class="btn small" id="ncshow">Show again</button></div></div>';
  h+='<div class="card"><h3>Add a network</h3><div class="row"><input id="newname" type="text" placeholder="Name, e.g. FreeDMR" maxlength="24"><button class="btn" id="addnet">Add</button></div></div>';
  h+='<details class="card"><summary>How to find a feed address</summary><ol class="note"><li>On a computer, open the network\'s live Last Heard page in Chrome.</li><li>Press F12, open the Network tab, and pick Fetch/XHR (or WS).</li><li>Wait for a key-up, then click the request whose Preview lists callsigns.</li><li>Copy its address (right-click, Copy, Copy URL) into Feed address.</li><li>Choose "JSON address" for Fetch/XHR, or "socket.io feed" for WS, then Save.</li></ol></details>';
  h+='<div class="bar"><button class="btn primary" id="save">Save</button><button class="btn" id="revert">Undo changes</button><button class="btn" id="reset">Reset to defaults</button><span id="savemsg" class="note" role="status"></span></div>';
  $('set').innerHTML=h;
  document.querySelectorAll('input[data-grun]').forEach(x=>grunSync(x.dataset.grun));
  const lm=S.lastMsg;if(lm&&(S.dirty||Date.now()<lm.until)){$('savemsg').textContent=lm.t;$('savemsg').style.color=lm.bad?'var(--red)':'';}
}
function keepScroll(fn){const y=window.scrollY;fn();window.scrollTo(0,y);}
function openSet(){
  if(!S.open){
    let a=[];
    try{a=JSON.parse(localStorage.getItem('lh-open')||'[]');}catch(e){a=[];}
    S.open=new Set(Array.isArray(a)?a.filter(x=>typeof x==='string'):[]);
  }
  return S.open;
}
function folded(id){return !openSet().has(id);}
function setFold(id,hide){const f=openSet();if(hide)f.delete(id);else f.add(id);try{localStorage.setItem('lh-open',JSON.stringify([...f]));}catch(e){}}
function foldBtn(id){
  return '<button class="btn small" data-fold="'+esc(id)+'" aria-expanded="'+(folded(id)?'false':'true')+'" aria-controls="g-'+esc(id)+'">'+(folded(id)?'Show':
      'Hide')+'</button>';
}
const SLIDE={w:[130,480,10,'Auto',' px'],fs:[70,150,5,'',' %'],rows:[1,3,.25,'',' rows']};
function slideOut(k,v){const z=SLIDE[k];return k==='rows'?(v===1?'1 row':v+' rows'):(k==='w'?v<=z[0]:!v&&z[3])?z[3]:v+z[4];}
function slider(id,k,v,label,attrs){
  const z=SLIDE[k],x=k==='w'?Math.max(z[0],v||0):k==='fs'?(v||100):k==='rows'?(v||1):(v||0);
  return '<label for="'+id+'">'+esc(label)+'</label><span class="sl"><input id="'+id+'" type="range" min="'+z[0]+'" max="'+z[1]+'" step="'+z[2]+'" value="'+x+
      '" data-sl="'+k+'" '+attrs+'><output for="'+id+'">'+esc(slideOut(k,x))+'</output></span>';
}
function lookRows(key,o){
  if(key==='active')return slider('lk-active-rows','rows',o.rows,'Text size','data-look="active" data-k="rows"')+
      '<span></span><span class="note">From normal to twice the size, as far as the time, the caller and the number still fit on one row. Active now takes half of Overview, and all of its own page.</span>';
  return slider('lk-'+key+'-w','w',o.w,'Column width','data-look="'+key+'" data-k="w"')+
      slider('lk-'+key+'-fs','fs',o.fs,'Text size','data-look="'+key+'" data-k="fs"');
}
function setMsg(t,bad,keep){S.lastMsg={t,bad,until:keep?0:Date.now()+8000};const m=$('savemsg');if(m){m.textContent=t;m.style.color=bad?'var(--red)':'';}}
function onSetInput(e){
  const el=e.target,d=draft();
  if(el.id==='viewopen'){d.view_open=el.checked;S.dirty=true;setMsg('Not saved yet');return;}
  if(el.dataset.sl){const o=el.nextElementSibling;if(o)o.textContent=slideOut(el.dataset.sl,+el.value);}
  if(el.dataset.look){
    const o=el.dataset.look==='active'?(d.active||(d.active={off:[],all:false})):(d.favs||(d.favs={column:true}));
    let v=+el.value;
    if(el.dataset.k==='w'&&v<=SLIDE.w[0])v=0;
    o[el.dataset.k]=v;
    S.dirty=true;
    setMsg('Not saved yet');
    return;
  }
  if(el.id==='acthide'){(d.active||(d.active={off:[],all:false})).hide=el.checked;S.dirty=true;setMsg('Not saved yet');return;}
  if(el.id==='favcol'){
    const f=d.favs||(d.favs={column:true});
    f.column=!el.checked;
    S.dirty=true;
    setMsg('Not saved yet');
    return;
  }
  if(el.id==='flton'){d.filter.on=el.checked;S.dirty=true;setMsg('Not saved yet');return;}
  if(el.id==='flt-net'){S.fltNet=el.value;return;}
  if(el.id==='flt-text')return;
  if(el.id==='fefollow'){d.follow=el.checked;S.dirty=true;setMsg('Not saved yet');return;}
  if(el.id==='felow'||el.id==='fepause'){const fd=d.feeds||(d.feeds={poll:3,history:100,keep:50});fd[el.id==='felow'?'low':'pause']=el.checked;S.dirty=true;setMsg('Not saved yet');return;}
  if(el.dataset.feed){const fd=d.feeds||(d.feeds={poll:3,history:100,keep:50});fd[el.dataset.feed]=el.value===''?'':Number(el.value);S.dirty=true;setMsg('Not saved yet');return;}
  if(el.id==='pw2')return;
  if(el.dataset.favlabel||el.dataset.favlinks){
    const a=(el.dataset.favlabel||el.dataset.favlinks).split(':'),fv=((d.networks[a[0]]||{}).favs||[])[+a[1]];if(!fv)return;
    if(el.dataset.favlabel)fv.label=el.value.slice(0,40);else fv.links=el.value.split(/[\s,;]+/).filter(Boolean);
    S.dirty=true;setMsg('Not saved yet');return;
  }
  if(el.id&&el.id.startsWith('fa-'))return;
  if(el.dataset.impx!==undefined)return;
  if(el.id==='actall'||el.dataset.actm){const a=d.active||(d.active={off:[],modes:[],all:false});if(!a.modes)a.modes=[];
    if(el.id==='actall')a.all=el.checked;else{a.modes=a.modes.filter(x=>x!==el.dataset.actm);if(!el.checked)a.modes.push(el.dataset.actm);}
    S.dirty=true;setMsg('Not saved yet');return;}
  if(el.dataset.grun){const gt=el.dataset.grun;
    Object.keys(d.networks).forEach(x=>{const nd=d.networks[x];if(nd.type!==gt)return;nd.enabled=el.checked;
      document.querySelectorAll('input[data-f="enabled"]').forEach(i=>{if(i.dataset.n===x)i.checked=el.checked;});});
    S.dirty=true;grunSync(gt);setMsg('Not saved yet');return;}
  const n=el.dataset.n,f=el.dataset.f;if(!n||!f)return;
  const nd=d.networks[n];
  nd[f]=el.type==='checkbox'?el.checked:f==='fs'?Number(el.value):el.value;
  S.dirty=true;setMsg('Not saved yet');
  if(f==='enabled'&&nd.type)grunSync(nd.type);
  if(f==='type'){buildSettings();setMsg('Not saved yet');}
}
function grunSync(gt){
  const box=[...document.querySelectorAll('input[data-grun]')].find(x=>x.dataset.grun===gt);if(!box)return;
  const l=Object.values(draft().networks).filter(nd=>nd.type===gt),on=l.filter(nd=>nd.enabled).length;
  box.checked=!!l.length&&on===l.length;box.indeterminate=on>0&&on<l.length;
  const nt=box.closest('.cardh')&&box.closest('.cardh').querySelector('.note');
  if(nt)nt.textContent=l.length+(l.length===1?' reflector':' reflectors')+', '+on+' running';
}
function slug(t){
  let b=String(t).toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,20)||'net',x=b,i=2;
  while(draft().networks[x])x=b+'-'+(i++);
  return x;
}
function onSetClick(e){
  const b=e.target.closest('button');if(!b)return;
  if(b.id==='login2'){doLogin($('pw2').value,$('lerr2'));return;}
  if(b.dataset.fold){
    const id=b.dataset.fold,g=$('g-'+id),hide=!folded(id);
    setFold(id,hide);
    if(g)g.hidden=hide;
    b.textContent=hide?'Show':'Hide';
    b.setAttribute('aria-expanded',hide?'false':'true');
    return;
  }
  const d=draft();
  if(b.id==='addnet'){const nm=$('newname').value.trim();if(!nm){$('newname').focus();return;}
    const mx=(S.info&&S.info.max_networks)||40;if(Object.keys(d.networks).length>=mx){setMsg('At most '+mx+' networks',true);return;}
    d.networks[slug(nm)]={name:nm.slice(0,24),type:'json',enabled:true,url:'',utc:true,tg_names_url:'',favs:[]};
    S.dirty=true;buildSettings();setMsg('Added - fill in its feed, then Save');return;}
  if(b.dataset.favimp){S.imp=S.imp===b.dataset.favimp?'':b.dataset.favimp;keepScroll(buildSettings);return;}
  if(b.dataset.impgo||b.dataset.impall){
    const id=b.dataset.impgo||b.dataset.impall,nd=d.networks[id];if(!nd)return;
    const offer=((S.info||{}).nc_favs||{})[id]||[],fs=nd.favs||(nd.favs=[]),have=new Set(fs.map(favKey)),mx=(S.info||{}).fav_max||200;
    const box=b.closest('.fvimp'),pick=b.dataset.impall?offer.map((x,j)=>j):[...box.querySelectorAll('input[data-impx]:checked:not(:disabled)')].map(x=>+x.dataset.impx);
    let n=0;pick.forEach(j=>{const f=offer[j];if(!f||have.has(favKey(f))||fs.length>=mx)return;const c=Object.assign({},f);delete c.general;fs.push(c);have.add(favKey(c));n++;});
    S.imp='';S.dirty=true;keepScroll(buildSettings);setMsg(n?n+' added - Save to keep them':'Nothing new to add');return;
  }
  if(b.dataset.favdel){
    const a=b.dataset.favdel.split(':'),nd=d.networks[a[0]];if(!nd||!nd.favs)return;
    nd.favs.splice(+a[1],1);S.dirty=true;keepScroll(buildSettings);setMsg('Removed - Save to keep this');return;
  }
  if(b.dataset.favadd){
    const id=b.dataset.favadd,nd=d.networks[id];if(!nd)return;
    const g=x=>{const e=$('fa-'+id+'-'+x);return e?e.value.trim():'';},num=g('num');
    if(!num){const e=$('fa-'+id+'-num');if(e)e.focus();setMsg('Type a number or reflector first',true);return;}
    const k=netKind(id,nd),fs=nd.favs||(nd.favs=[]),other=fs.find(x=>x.net)||(((S.info||{}).nc_favs||{})[id]||[]).find(x=>x.net)||{};
    let n=num.toUpperCase(),mod='';
    if(k==='M17'){mod=g('mod').toUpperCase()||'@ALL';}
    if(k==='DSTAR'){n=n.replace(/\s+/g,' ');}
    const f={mode:k,num:k==='DSTAR'||k==='YSF'||k==='M17'?n:num,module:mod,net:k==='DMR'?(other.net||''):'',label:g('label')||(n+(mod&&mod!=='@ALL'?' '+mod:'')),
             links:k==='DMR'||k==='STFU'||k==='ASL'||k==='SVX'?[]:g('links').split(/[\s,;]+/).filter(Boolean)};
    if(fs.some(x=>favKey(x)===favKey(f))){setMsg('Already in the list',true);return;}
    if(fs.length>=((S.info||{}).fav_max||200)){setMsg('The list is full',true);return;}
    fs.push(f);S.dirty=true;keepScroll(buildSettings);setMsg('Added - Save to keep it');return;
  }
  if(b.id==='fltadd'){
    const t=$('flt-text').value.trim().replace(/\s+/g,' '),k=$('flt-net').value,l=d.filter.lines,num=/^\d+$/.test(t);
    if(num?!+t:t.length<3){$('flt-text').focus();setMsg('Type a talkgroup number, or at least 3 letters of a name',true);return;}
    const x={text:num?String(+t):t,net:k};
    if(l.some(y=>y.net===k&&y.text.toLowerCase()===x.text.toLowerCase())){setMsg('Already in the list',true);return;}
    if(l.length>=50){setMsg('The list is full',true);return;}
    if(!l.length)d.filter.on=true;
    l.push(x);S.fltNet=k;S.dirty=true;keepScroll(buildSettings);$('flt-text').focus();setMsg('Added - Save to keep it');return;
  }
  if(b.dataset.fltdel){
    d.filter.lines.splice(+b.dataset.fltdel,1);if(!d.filter.lines.length)d.filter.on=false;
    S.dirty=true;keepScroll(buildSettings);setMsg('Removed - Save to keep this');return;
  }
  if(b.dataset.del){
    if(d.networks[b.dataset.del]&&d.networks[b.dataset.del].nc_group){d.removed=(d.removed||[]).concat([b.dataset.del]);}
    delete d.networks[b.dataset.del];
    d.slots=(d.slots||[]).map(x=>x===b.dataset.del?'':x);
    if(!d.slots.some(Boolean)){const f=Object.keys(d.networks)[0];if(f)d.slots[0]=f;}
    S.dirty=true;
    buildSettings();
    setMsg('Removed - Save to keep this');
    return;
  }
  if(b.id==='revert'){S.dirty=false;S.draft=null;buildSettings();setMsg('Changes undone');return;}
  if(b.id==='reset'){if(b.dataset.armed!=='1'){b.dataset.armed='1';b.textContent='Click again to reset';return;}
    post('api/settings/reset',{});return;}
  if(b.id==='ncshow'){
    d.nc_skip=[];
    S.dirty=true;
    post('api/settings',{slots:d.slots,networks:d.networks,view_open:!!d.view_open,active:d.active,favs:d.favs,filter:d.filter,feeds:d.feeds,follow:d.follow===true,nc_skip:[]});
    return;
  }
  if(b.id==='save'){
    post('api/settings',{slots:d.slots,networks:d.networks,view_open:!!d.view_open,active:d.active,favs:d.favs,filter:d.filter,feeds:d.feeds,follow:d.follow===true,removed:d.removed||[]});
  }
}
function post(url,body){
  const sent=JSON.stringify(S.draft);
  setMsg('Saving...');
  fetch(url,{method:'POST',headers:{'Content-Type':'application/json','X-Requested-With':'XMLHttpRequest'},body:JSON.stringify(body)})
   .then(r=>{if(r.status===401){expired();throw 0;}return r.json().then(j=>({ok:r.ok,j}));}).then(({ok,j})=>{
     if(!ok||!j.ok){setMsg(j.error||'Not saved',true);return;}
     if(url==='api/settings'&&S.draft&&JSON.stringify(S.draft)!==sent){S.draft.removed=[];setMsg('Saved. What you changed since then is not saved yet');return;}
     S.dirty=false;S.draft=null;S.pendingMsg=j.saved?'Saved':'No changes to save';setMsg(S.pendingMsg);
   }).catch(x=>{if(x!==0)setMsg('Not saved - no answer from the server',true);});
}
function loadInfo(){
  if(!S.auth)return;
  fetch('api/settings-info',{cache:'no-store'}).then(r=>{if(r.status===401){expired();throw 0;}return r.json();}).then(i=>{
    S.info=i;
    if(S.tab==='settings'&&!S.dirty)buildSettings();
  }).catch(()=>{});
}
function paintStatus(n){
  if(S.bulk)return;
  const ids=soloIds();
  if(!(n===undefined?ids.length||modeOf(S.tab):ids.includes(n)))return;
  const one=ids.length===1,cnt=ids.reduce((a,x)=>a+(S.nets[x]?S.nets[x].rows.length:0),0),msgs=[];
  ids.forEach(x=>{const st=(S.nets[x]&&S.nets[x].status)||{state:'off',msg:''};if(st.state!=='live'){const m=st.msg||STATE[st.state]||'';if(m)msgs.push(one?m:(net(x).name||x)+': '+m);}});
  if(!ids.some(x=>(net(x).favs||[]).length))msgs.unshift(ids.length?'No favorites yet, so nothing is shown - add some on '+(one?'its card':'the cards')+' in Settings.':'No reflectors of this mode - add favorites in Settings.');
  $('solodot').className='dot '+bestSt(ids);$('solocount').textContent=cnt+' rows';$('solomsg').textContent=msgs.join(' \u00b7 ');
}
function show(tab){
  tab=tab||'';
  if(tab.startsWith('net-')&&MODES[net(tab.slice(4)).type])tab='mode-'+net(tab.slice(4)).type;
  if(!['overview','settings','page-act','page-favs'].includes(tab)&&!(tab.startsWith('net-')&&S.settings&&S.settings.networks[tab.slice(4)])&&!(modeOf(tab)&&modeIds(modeOf(tab)).length))tab='overview';
  S.tab=tab;
  closeMenu();
  document.querySelectorAll('#tabs button[data-tab]').forEach(b=>b.setAttribute('aria-selected',String(b.dataset.tab===tab)));
  const nb=$('netsbtn'),pk=pageOf(tab);
  if(nb){
    const solo=tab.startsWith('net-'),md=modeOf(tab);
    nb.setAttribute('aria-selected',String(solo||!!md||!!pk));
    $('netslab').textContent=solo?'Networks: '+(net(tab.slice(4)).name||tab.slice(4)):md?'Networks: '+MODES[md]:pk?'Networks: '+PAGES.find(x=>x[0]===pk)[1]:'Networks';
  }
  $('pg').classList.toggle('on',!!pk);
  if(pk){$('pg').classList.toggle('act',pk==='act');$('pg').classList.toggle('favs',pk==='favs');paintPage();}
  $('ov').classList.toggle('on',tab==='overview');
  $('solo').classList.toggle('on',soloIds().length>0);
  $('set').classList.toggle('on',tab==='settings');
  if(soloIds().length)buildSolo();
  sendView();
  if(tab==='settings'){buildSettings();loadInfo();if(S.pendingMsg){setMsg(S.pendingMsg);S.pendingMsg='';}}
  if(location.hash!=='#'+tab)history.replaceState(null,'','#'+tab);
  try{localStorage.setItem('lh_tab',tab);}catch(e){}
}
function followOn(){return !!(S.settings&&S.settings.follow===true);}
function followGo(tab){
  if(!followOn()||!tab||S.tab==='settings'||S.tab===tab)return;
  const nets=(S.settings&&S.settings.networks)||{},md=modeOf(tab);
  const ok=tab==='page-favs'||tab==='page-act'||(tab.startsWith('net-')&&!!nets[tab.slice(4)])||(!!md&&modeIds(md).length>0);
  if(!ok)return;
  if(tab.startsWith('net-')&&MODES[net(tab.slice(4)).type]&&S.tab==='mode-'+net(tab.slice(4)).type)return;
  show(tab);
}
function followTune(n){if(n&&['overview','page-act','page-favs'].includes(S.tab))followGo('net-'+n);}
function apply(m){
  const n=m.n;
  if(m.e==='cfg'){load();return;}
  if(m.e==='follow'){followGo(String(m.tab||''));return;}
  const st=S.nets[n]||(S.nets[n]={rows:[],status:{state:'off',msg:''}});
  if(m.e==='st'){st.status=m.s;paintStatus(n);if(!S.paused)paintActive();return;}
  if(m.e==='bd'){st.rows=Array.isArray(m.rows)?m.rows:[];repaintTune();paintStatus(n);return;}
  if(m.e==='fd'){
    const F=S.feed||(S.feed=[]),k=F.findIndex(x=>x.f===m.f);
    if(k>=0)F.splice(k,1);
    if(!m.r){paintActive();return;}
    const t=m.r.t||0,nw={n,f:m.f,r:m.r,m:m.m};
    let j=F.findIndex(x=>(x.r.t||0)<=t);
    if(j<0)j=F.length;
    F.splice(j,0,nw);
    while(F.length>FEED_MAX)feedEvict(F);
    paintActive();
    return;
  }
  const r=m.r;
  if(m.e==='air'){
    const a=st.air||(st.air=[]),i=a.findIndex(x=>x.k===r.k);if(i>=0)a[i]=r;else{a.unshift(r);if(a.length>30)a.length=30;}
    paintActive();return;
  }
  if(m.e==='upd'){
    const i=st.rows.findIndex(x=>x.k===r.k);if(i>=0)st.rows[i]=r;
    paintActive();
    if(!S.bulk)document.querySelectorAll('#solobody [data-k="'+CSS.escape(r.k)+'"]').forEach(el=>{
      if(el.dataset.n!==n)return;
      const tmp=document.createElement('div');tmp.innerHTML=soloHtml(n,r);el.replaceWith(tmp.firstChild);
    });
    return;
  }
  if(m.e==='add'){
    st.rows.unshift(r);const k=keep(n);if(st.rows.length>k)st.rows.length=k;
    if(!S.bulk&&inSolo(n)){if(soloIds().length>1)paintSoloBody();else{const b=$('solobody');b.insertAdjacentHTML('afterbegin',soloHtml(n,r));while(b.children.length>k)b.lastElementChild.remove();soloSize(n);}}
    paintStatus(n);paintActive();
  }
}
const HOLD={add:1,upd:1,fd:1,air:1,bd:1},PAUSE_MAX=3000;
function onMsg(e){
  let m;try{m=JSON.parse(e.data);}catch(x){return;}
  if(m.e==='hi'){S.sid=String(m.sid||'');sendView(true);return;}
  if(S.paused&&HOLD[m.e]){
    S.buf.push(m);if(m.r&&(m.e!=='upd'))S.newKeys.add(m.n+'|'+m.r.k);
    if(m.e==='bd')(m.rows||[]).forEach(r=>{if(r&&r.call&&r.t&&!(S.nets[m.n]&&S.nets[m.n].rows.some(x=>x.k===r.k&&x.t===r.t&&x.call===r.call)))S.newKeys.add(m.n+'|'+r.k+'|'+r.t);});
    if(S.buf.length>=PAUSE_MAX)togglePause();else syncPause();
    return;
  }
  apply(m);
}
function viewOf(){
  if(document.hidden)return {view:'none'};
  const t=S.tab||'overview';
  if(t==='settings')return S.lastView||{view:'all'};
  let v={view:'all'};
  if(t==='page-act')v={view:'act'};else if(t==='page-favs')v={view:'favs'};else if(soloIds().length)v={view:'nets',ids:soloIds()};
  S.lastView=v;return v;
}
function sendView(force,over){
  const v=over||viewOf(),k=JSON.stringify(v);
  if(!S.sid||(!force&&k===S.viewKey))return;
  S.viewKey=k;
  fetch('api/view',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json','X-Requested-With':'XMLHttpRequest'},
    body:JSON.stringify(Object.assign({sid:S.sid},v))}).catch(()=>{});
}
addEventListener('visibilitychange',()=>sendView());
addEventListener('pagehide',()=>{if(S.sid)sendView(true,{view:'none'});});
function stream(){
  if(S.es)S.es.close();
  S.sid='';S.viewKey='';
  S.es=new EventSource('api/stream?v='+encodeURIComponent(JSON.stringify(viewOf())));
  S.es.onmessage=onMsg;
  S.es.onerror=()=>{
    fetch('api/whoami',{cache:'no-store'}).then(r=>r.json()).then(w=>{
      if(!w.auth&&!w.view_open)expired();else if(!w.auth&&S.auth){S.auth=false;$('logout').hidden=true;}
    }).catch(()=>{});
  };
  S.es.onopen=()=>{if(S.opened)load(true);S.opened=true;};
}
function expired(){
  let again=false;try{again=sessionStorage.getItem('lh_reloaded')==='1';}catch(e){}
  if(!again){try{sessionStorage.setItem('lh_expired','1');sessionStorage.setItem('lh_reloaded','1');}catch(e){}location.reload();return;}
  showLogin('Session expired - please log in again');
}
function showLogin(msg){if(S.es){S.es.close();S.es=null;}$('login').hidden=false;$('lerr').textContent=msg||'';$('pw').focus();}
function doLogin(pw,errEl){
  if(!pw){errEl.textContent='Type the root password';return;}
  errEl.textContent='Checking...';
  fetch('api/login',{method:'POST',headers:{'Content-Type':'application/json','X-Requested-With':'XMLHttpRequest'},body:JSON.stringify({password:pw})})
   .then(r=>r.json().then(j=>({ok:r.ok,j}))).then(({ok,j})=>{
     if(!ok||!j.ok){errEl.textContent=j.error||'Not logged in';return;}
     try{sessionStorage.removeItem('lh_reloaded');}catch(e){}
     location.reload();
   }).catch(()=>{errEl.textContent='No answer from the server';});
}
function boot(){
  let msg='';try{if(sessionStorage.getItem('lh_expired')==='1'){msg='Session expired - please log in again';sessionStorage.removeItem('lh_expired');}}catch(e){}
  fetch('api/whoami',{cache:'no-store'}).then(r=>r.json()).then(w=>{
    if(w.auth){try{sessionStorage.removeItem('lh_reloaded');}catch(e){}}
    if(!w.auth&&!w.view_open){showLogin(msg);return;}
    load();
  }).catch(()=>setTimeout(boot,3000));
}
function load(keepStream){
  fetch('api/snapshot',{cache:'no-store'}).then(r=>{if(r.status===401){expired();throw 0;}return r.json();}).then(d=>{
    const wk=JSON.stringify([...new Set(Object.values((d.settings||{}).networks||{}).map(x=>{
      try{return new URL(x.page_url).origin;}catch(e){return '';}
    }).filter(Boolean))].sort());
    if(S.webKey!=null&&S.webKey!==wk){location.reload();return;}
    S.webKey=wk;
    S.settings=d.settings;
    S.nets=d.nets;
    S.feed=Array.isArray(d.feed)?d.feed:[];
    S.tune=d.tune||null;
    S.favs=d.favs||null;
    S.tuneKey='';
    S.loadedOnce=true;
    S.auth=!!d.auth;
    $('logout').hidden=!S.auth;
    buildTabs();
    buildOverview();
    paintStatus();
    let want=location.hash.slice(1);
    if(!want){try{want=localStorage.getItem('lh_tab')||'';}catch(e){}}
    show(want||'overview');
    if(!keepStream&&!S.es)stream();
    pollTune();
  }).catch(x=>{if(x!==0)setTimeout(()=>load(keepStream),3000);});
}
$('tabs').addEventListener('click',e=>{
  const nb=e.target.closest('#netsbtn');
  if(nb){openMenu(nb,netItems(true),v=>show((v.startsWith('p:')?'page-':v.startsWith('m:')?'mode-':'net-')+v.slice(2)),'Networks');return;}
  const b=e.target.closest('button[data-tab]');
  if(b)show(b.dataset.tab);
});
const TAP_MORE=.12;
let tapBtn=null;
function nearTune(e){
  const t=e.target;
  if(!t||!t.closest||t.closest('a,button,input,select,textarea,.c,.afn,.t'))return null;
  const row=t.closest('.af,.fv'),b=row&&row.querySelector('button.tgb');if(!b)return null;
  const q=b.getBoundingClientRect(),x=q.width*TAP_MORE,y=q.height*TAP_MORE;
  return e.clientX>=q.left-x&&e.clientX<=q.right+x&&e.clientY>=q.top-y&&e.clientY<=q.bottom+y?b:null;
}
document.addEventListener('pointerdown',e=>{tapBtn=e.isPrimary&&!e.button?nearTune(e):null;},true);
document.addEventListener('click',e=>{
  if(e.target.closest('button[data-actp]')){e.preventDefault();togglePause();return;}
  if(e.target.closest('button[data-actf]')){e.preventDefault();switchFilter();return;}
  const near=tapBtn;tapBtn=null;
  const on=near&&near.isConnected&&nearTune(e)===near?near:e.target;
  const f=on.closest('button[data-fav]');
  if(f){e.preventDefault();favTune(f,+f.dataset.fav);return;}
  const b=on.closest('button[data-tune]');
  if(b){e.preventDefault();openTune(b,b.dataset.tune,b.dataset.num,b.dataset.nm||'');}
});
['act','pg'].forEach(id=>$(id).addEventListener('click',e=>{
  const b=e.target.closest('button[data-go]');
  if(b)show('net-'+b.dataset.go);
}));
setInterval(()=>{if(S.tab==='overview'&&!document.hidden&&!S.paused)paintActive();},5000);
setInterval(pollTune,20000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)pollTune();});
$('set').addEventListener('input',onSetInput);
$('set').addEventListener('change',e=>{if(e.target.tagName==='SELECT'||e.target.type==='checkbox')onSetInput(e);});
$('set').addEventListener('click',onSetClick);
window.addEventListener('hashchange',()=>show(location.hash.slice(1)));
$('pause').addEventListener('click',togglePause);
$('loginform').addEventListener('submit',e=>{e.preventDefault();doLogin($('pw').value,$('lerr'));});
$('set').addEventListener('keydown',e=>{if(e.target.id==='pw2'&&e.key==='Enter')doLogin(e.target.value,$('lerr2'));});
$('logout').addEventListener('click',()=>{
  fetch('api/logout',{method:'POST',headers:{'X-Requested-With':'XMLHttpRequest'}}).finally(()=>{
    try{sessionStorage.removeItem('lh_reloaded');}catch(e){}
    location.reload();
  });
});
boot();
}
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
Description=Last Heard: live key-ups from BrandMeister, TGIF, this ASL3 node and more
After=network-online.target asterisk.service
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
    _systemctl("disable", "--now", SERVICE_NAME)
    for p in (SYSTEMD_SERVICE_PATH, INSTALL_BIN_PATH):
        if os.path.lexists(p):
            os.remove(p)
            print("  [-] Removed %s" % p)
    _systemctl("daemon-reload")
    if os.path.isdir(INSTALL_DIR):
        shutil.rmtree(INSTALL_DIR, ignore_errors=True)
        print("  [-] Removed %s" % INSTALL_DIR)
    if os.path.isdir(RUN_DIR):
        shutil.rmtree(RUN_DIR, ignore_errors=True)
    launcher_remove(_LAUNCHER_PATH, _SYSTEMD_UNIT_DIR)
    print("  Settings kept in %s" % CONF_PATH)
    try:
        mark, msg = close_firewall_port(PORT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        mark, msg = "!", "could not close the firewall port: %s" % exc
    print("  [%s] %s" % (mark, msg))


def run_server(port):
    global _TLS_NOTE
    HUB.settings = load_settings()
    try:
        os.makedirs(RUN_DIR, mode=0o755, exist_ok=True)
    except OSError as exc:
        log_event("Can't create %s: %s" % (RUN_DIR, exc), "warn")
    for nid in HUB.settings["networks"]:
        HUB.status.setdefault(nid, {"state": "off", "msg": "", "since": 0})
    try:
        httpd = Server(("0.0.0.0", port), Handler)
    except OSError as exc:
        log_event("Cannot listen on port %d: %s" % (port, exc), "err")
        return 1
    https = bool(HUB.settings["server"].get("https", True))
    tls_dir = (tls_node_dir(NODE_TLS_DIR, TLS_SOURCES, "lastheard", log_event) if https else None) or TLS_DIR
    _TLS_NOTE = tls_start(httpd, https, tls_dir, "lastheard", log_event)
    if _TLS_NOTE:
        log_event(_TLS_NOTE, "warn")
    scheme = "https" if httpd.ssl_ctx is not None else "http"
    tool_announce("lastheard", port, scheme, VERSION)
    try:
        with HUB.lock:
            s = _deepcopy(HUB.settings)
        if nc_fill(s):
            write_settings(s)
            with HUB.lock:
                HUB.settings = s
    except Exception as e:
        log("nc sync: %s", e)
    FEEDS_LIVE.set()
    start_feeds()
    threading.Thread(target=tgnames_loop, daemon=True, name="tgnames").start()
    threading.Thread(target=nc_sync_loop, daemon=True, name="ncsync").start()
    threading.Thread(target=follow_loop, daemon=True, name="follow").start()
    threading.Thread(target=callers_loop, daemon=True, name="callers").start()
    threading.Thread(target=housekeeping_loop, daemon=True, name="housekeeping").start()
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
        HUB.close_clients()
        httpd.server_close()
    return 0


def main():
    parser = argparse.ArgumentParser(description="%s v%s: live key-ups from several networks" % (APP_NAME, VERSION))
    parser.add_argument("--install", action="store_true", help="Install as a systemd service & start")
    parser.add_argument("--uninstall", action="store_true", help="Stop & remove the systemd service")
    parser.add_argument("--port", type=int, default=PORT, help="Port to listen on (default %d)" % PORT)
    parser.add_argument("--version", action="version", version="%s %s (%s)" % (APP_NAME, VERSION, DATE_STR))
    args = parser.parse_args()
    if args.install:
        install_service()
        return 0
    if args.uninstall:
        uninstall_service()
        return 0
    if not 1 <= args.port <= 65535:
        parser.error("--port must be 1 to 65535")
    return run_server(args.port)


if __name__ == "__main__":
    sys.exit(main())
