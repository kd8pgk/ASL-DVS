#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import argparse
import configparser
import glob
import gzip
import http.client
import ipaddress
import json
import os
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
import urllib.parse
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


VERSION = "0.12.1"
DATE_STR = "2026-12-27"
APP_NAME = "Node Monitor"
PORT = 7777

INSTALL_BIN_PATH = "/usr/local/bin/nodemon.py"
INSTALL_DIR = "/usr/local/lib/asl_dvs/nodemon"
SERVICE_NAME = "nodemon.service"
SYSTEMD_SERVICE_PATH = "/etc/systemd/system/nodemon.service"
_SYSTEMD_UNIT_DIR = "/etc/systemd/system"

CONFIG_DIR = os.environ.get("NODEMON_CONFIG_DIR", "/etc/asl_dvs")
CONFIG_PATH = os.path.join(CONFIG_DIR, "nodemon.conf")
NODE_TLS_DIR = os.environ.get("ASL_DVS_NODE_TLS", os.path.join(CONFIG_DIR, "tls", "node"))
TALKER_TLS_DIR = os.path.join(CONFIG_DIR, "nodetalker_tls")
CONFIG_SECTION = "nodemon"
RPT_CONF = os.environ.get("NODEMON_RPT_CONF", "/etc/asterisk/rpt.conf")
AMI_CONF = os.environ.get("NODEMON_AMI_CONF", "/etc/asterisk/manager.conf")
AMI_HOST = "127.0.0.1"
AMI_PORT = int(os.environ.get("NODEMON_AMI_PORT", "5038"))
AMI_RETRY_SEC = 10.0
AMI_REPLY_SEC = 5.0
AMI_MAX_BYTES = 1000000
ABINFO_GLOB = os.environ.get("NODEMON_ABINFO_GLOB", "/tmp/ABInfo_*.json")
PHONE_CONF = os.environ.get("NODEMON_PHONE_CONF", "/etc/asl_dvs/phone.json")
AB_INI = os.environ.get("NODEMON_AB_INI", "/opt/Analog_Bridge/Analog_Bridge.ini")
DVS_SH = os.environ.get("NODEMON_DVS_SH", "")
DVS_SH_PATHS = ("/opt/MMDVM_Bridge/dvswitch.sh", "/usr/local/sbin/dvswitch.sh", "/var/lib/dvswitch/dvswitch.sh")
DVS_USRP_PORTS = frozenset((32001, 34001))
DVS_TUNE_SEC = 20
DSTAR_UNLINK = "       U"
YSF_HOSTS = os.environ.get("NODEMON_YSF_HOSTS", "/var/lib/mmdvm/YSFHosts.txt")
M17_INI = os.environ.get("NODEMON_M17_INI", "/opt/USRP2M17/USRP2M17.ini")
SVX_CONF = os.environ.get("NODEMON_SVX_CONF", "/usr/local/etc/svxlink/svxlink.conf")
SVX_USRP_CONF = os.environ.get("NODEMON_SVX_USRP_CONF", "/usr/local/etc/svxlink/svxlink.d/UsrpLogic.conf")
SVX_LOG = os.environ.get("NODEMON_SVX_LOG", "/var/log/svxlink")
UNIT_AB = "analog_bridge"
UNIT_M17 = "usrp2m17"
UNIT_SVX = "svxlink-usrp"

MAX_JSON_BYTES = 64 * 1024
GZIP_MIN_BYTES = 600
POLL_MIN_SEC = 1
EXIT_NO_TLS = 78
POLL_MAX_SEC = 30
LONGPOLL_SEC = 20.0
PAGE_CLOSED = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, ssl.SSLEOFError, ssl.SSLZeroReturnError)
PARK_SEC = 900.0
FRESH_WAIT_SEC = 0.6
WARM_SEC = 1.0
KICK_DELAYS = (0.35, 1.5)
PRIVATE_MIN = 1000
PRIVATE_MAX = 1999
_START_TIME = time.time()
_OPEN_GET_PATHS = ("/", "/index.html", "/api/health", "/api/whoami")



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

def _atomic_write(path, data, mode=0o644, like=None):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if like is not None:
        atomic_write(path, data, new_mode=like.st_mode & 0o7777)
    else:
        atomic_write(path, data, mode=mode)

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
    return verify_password(password, _AUTH_ACCOUNT, _crypt, lambda text: log_event(text, "warn"), fallback=False)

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

SESS_PER_IP_MAX = 10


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

_sess_local = threading.local()

_stamp_cache = [0.0, ""]
_refused_seen = {}

_ip_bind = {}

_ip_bind_lock = threading.Lock()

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

def _issue_session(ip=""):
    token, age = auth_issue(_SESS_POLICY, _pw_stamp() or "", _auth_warn)
    if ip:
        digest = sess_digest(token)
        with _ip_bind_lock:
            _ip_bind[digest] = ip
            mine = [k for k, v in _ip_bind.items() if v == ip]
            extra = mine[:max(0, len(mine) - SESS_PER_IP_MAX)]
            for k in extra:
                del _ip_bind[k]
            while len(_ip_bind) > 500:
                del _ip_bind[next(iter(_ip_bind))]
        if extra:
            auth_drop(extra, _auth_warn)
    return token, age

def _check_session(token, ip=None):
    _sess_local.renew = 0
    if not token:
        return False
    if ip:
        digest = sess_digest(token)
        with _ip_bind_lock:
            bound = _ip_bind.get(digest)
        if bound and bound != ip:
            with _ip_bind_lock:
                _ip_bind.pop(digest, None)
            auth_drop([digest], _auth_warn)
            return False
    ok, age = auth_check(token, _SESS_POLICY, _pw_stamp(), True, _auth_warn)
    if ok and age:
        _sess_local.renew = age
    return ok

def _revoke_all_sessions():
    with _ip_bind_lock:
        _ip_bind.clear()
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

def _http_responsive(port, tls=False, host="127.0.0.1"):
    try:
        if tls:
            conn = http.client.HTTPSConnection(host, port, timeout=5, context=ssl._create_unverified_context())
        else:
            conn = http.client.HTTPConnection(host, port, timeout=5)
        try:
            conn.request("GET", "/api/health")
            resp = conn.getresponse()
            resp.read()
            return resp.status == 200
        finally:
            conn.close()
    except Exception:
        return False

class AmiRefused(Exception):
    pass

def _ami_sections(text):
    out = []
    cur = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith((";", "#")):
            continue
        if line.startswith("[") and "]" in line:
            cur = {"name": line[1:line.index("]")].strip(), "secret": "", "write": ""}
            out.append(cur)
            continue
        if cur is not None and "=" in line:
            k, _, v = line.partition("=")
            k = k.strip().lower()
            v = v.strip()
            if " ;" in v:
                v = v.split(" ;", 1)[0].strip()
            if k == "secret":
                cur["secret"] = v
            elif k == "write":
                cur["write"] = v.lower()
    return out


_ami_pick_logged = set()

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

def _replace_link(path, target):
    tmp = f"{path}.{secrets.token_hex(4)}.tmp"
    os.symlink(target, tmp)
    os.replace(tmp, path)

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

def launcher_write(path, code):
    atomic_write(path, code, 0o755)
    print(f"  [+] Wrote launcher {path}")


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



_SESSION_COOKIE_NAME = "asl_dvs_session"
_SESS_POLICY = sess_policy("standard")
_FONTS = r"""@font-face{font-family:"Readex Pro";font-style:normal;font-weight:400;font-display:swap;src:url(data:font/woff2;base64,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) format("woff2")}
@font-face{font-family:"Readex Pro";font-style:normal;font-weight:700;font-display:swap;src:url(data:font/woff2;base64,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) format("woff2")}"""


DEFAULT_CONFIG = {"port": PORT, "poll_sec": 3, "allow_wan": False, "main_node": "",
                  "bind_addr": "0.0.0.0", "cert_file": "", "key_file": "", "https": False,
                  "session_bind_ip": True, "trusted_proxies": [],
                  "bridge_nodes": "1999:34001,1917:34008,1900:34000,1921:34018", "bridge_map": {}}
_config = dict(DEFAULT_CONFIG)
_config_lock = threading.Lock()


def _parse_bool(value):
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _clamp_int(value, lo, hi, default):
    try:
        n = int(str(value).strip())
    except ValueError:
        return default
    return n if lo <= n <= hi else default


def _cfg_get(key):
    with _config_lock:
        return _config[key]


def _clean_bind(text):
    text = str(text).strip() or "0.0.0.0"
    try:
        return text if ipaddress.ip_address(text).version == 4 else "0.0.0.0"
    except ValueError:
        return "0.0.0.0"


def _tls_on():
    return bool(_cfg_get("cert_file") and _cfg_get("key_file"))


def _secure_cookies():
    return bool(_cfg_get("https") or _tls_on())


def _health_host():
    bind = _cfg_get("bind_addr")
    return "127.0.0.1" if bind == "0.0.0.0" else bind


def _parse_nets(text):
    out = []
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        try:
            out.append(ipaddress.ip_network(part, strict=False))
        except ValueError:
            log_event(f"Config: ignoring trusted_proxies entry {part!r}", "warn")
    return out


def _parse_bridges(text):
    out = {}
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        node, _, port = part.partition(":")
        if node.strip().isdigit() and port.strip().isdigit():
            out[node.strip()] = int(port.strip())
        else:
            log_event(f"Config: ignoring bridge_nodes entry {part!r}", "warn")
    return out


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    cfg["bridge_map"] = _parse_bridges(cfg["bridge_nodes"])
    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read(CONFIG_PATH, encoding="utf-8")
    except (configparser.Error, OSError) as exc:
        log_event(f"Config: {CONFIG_PATH} could not be read ({exc}); using defaults", "warn")
    if cp.has_section(CONFIG_SECTION):
        sec = cp[CONFIG_SECTION]
        cfg["port"] = _clamp_int(sec.get("port", ""), 1024, 65535, PORT)
        cfg["poll_sec"] = _clamp_int(sec.get("poll_sec", ""), POLL_MIN_SEC, POLL_MAX_SEC, 3)
        cfg["allow_wan"] = _parse_bool(sec.get("allow_wan", "off"))
        node = sec.get("main_node", "").strip()
        cfg["main_node"] = node if node.isdigit() else ""
        cfg["bind_addr"] = _clean_bind(sec.get("bind_addr", "0.0.0.0"))
        cfg["cert_file"] = sec.get("cert_file", "").strip()
        cfg["key_file"] = sec.get("key_file", "").strip()
        cfg["https"] = _parse_bool(sec.get("https", "off"))
        cfg["session_bind_ip"] = _parse_bool(sec.get("session_bind_ip", "on"))
        cfg["trusted_proxies"] = _parse_nets(sec.get("trusted_proxies", ""))
        cfg["bridge_nodes"] = str(sec.get("bridge_nodes", DEFAULT_CONFIG["bridge_nodes"]))
        cfg["bridge_map"] = _parse_bridges(cfg["bridge_nodes"])
    with _config_lock:
        _config.clear()
        _config.update(cfg)


_CONFIG_KEYS = ("port", "poll_sec", "allow_wan", "main_node", "bind_addr", "cert_file", "key_file",
                "https", "session_bind_ip", "trusted_proxies", "bridge_nodes")


def _cfg_text(key, value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return ",".join(str(x) for x in value)
    return str(value)


def save_config(cfg):
    main = str(cfg.get("main_node", ""))
    if main and not main.isdigit():
        raise ValueError("main_node must be a node number")
    if not 1024 <= int(cfg.get("port", PORT)) <= 65535:
        raise ValueError("port must be between 1024 and 65535")
    bind = str(cfg.get("bind_addr", "0.0.0.0"))
    if _clean_bind(bind) != bind:
        raise ValueError("bind_addr must be an IPv4 address")
    vals = {key: _cfg_text(key, cfg.get(key, DEFAULT_CONFIG[key])) for key in _CONFIG_KEYS}
    os.makedirs(CONFIG_DIR, exist_ok=True)
    try:
        with open(CONFIG_PATH, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        text = ""
    _atomic_write(CONFIG_PATH, ini_update(text, CONFIG_SECTION, vals), 0o644)


def _is_private_node(name):
    return name.isdigit() and PRIVATE_MIN <= int(name) <= PRIVATE_MAX


_BRIDGE_KINDS = {34001: ("dvswitch", "DVSwitch bridge"), 34008: ("m17", "M17 bridge"),
                 34000: ("svx", "SvxLink bridge"), 34018: ("nodetalker", "Node Talker transmit")}
_USRP_RX_RE = re.compile(r"USRP/[^:\s]+:(\d+):(\d+)", re.I)


def _svx_usrp_ports():
    ini = _ini_read(SVX_USRP_CONF) or {}
    for sec in ini.values():
        try:
            return frozenset((int(sec["usrp_tx_port"]), int(sec["usrp_rx_port"])))
        except (KeyError, ValueError):
            continue
    return None


def _dvs_usrp_ports():
    usrp = (_ini_read(AB_INI) or {}).get("usrp", {})
    try:
        return frozenset(int(re.split(r"[;#]", usrp[k])[0]) for k in ("txport", "rxport"))
    except (KeyError, ValueError):
        return DVS_USRP_PORTS


_plan_cache = ["", None]


def node_plan():
    try:
        with open(RPT_CONF, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError as exc:
        return {"ok": False, "error": f"{RPT_CONF}: {exc.strerror or exc}", "public": [], "private": [], "kind": {}}
    cached = _plan_cache
    if cached[0] == text:
        scan = cached[1]
    else:
        scan = rpt_scan(text)
        _plan_cache[:] = [text, scan]
    names = []
    for s in scan["secs"]:
        n = s["name"]
        if n.isdigit() and n not in names:
            names.append(n)
    public = [n for n in names if not _is_private_node(n)]
    private = [n for n in names if _is_private_node(n)]
    kind = {}
    svx_ports = _svx_usrp_ports()
    dvs_ports = _dvs_usrp_ports()
    for n in names:
        m = _USRP_RX_RE.match(scan["rx"].get(n, ""))
        if m and svx_ports and frozenset((int(m.group(1)), int(m.group(2)))) == svx_ports:
            kind[n] = _BRIDGE_KINDS[34000]
            continue
        if m and frozenset((int(m.group(1)), int(m.group(2)))) == dvs_ports:
            kind[n] = _BRIDGE_KINDS[34001]
            continue
        port = int(m.group(1)) if m else _cfg_get("bridge_map").get(n)
        if port not in _BRIDGE_KINDS and _cfg_get("bridge_map").get(n) == 34001:
            port = 34001
        if port in _BRIDGE_KINDS:
            kind[n] = _BRIDGE_KINDS[port]
    phones = phone_sections(scan)
    for n in names:
        if n in phones:
            kind[n] = _PHONE_KIND
    want = _cfg_get("main_node")
    main = want if want in public else (public[0] if public else "")
    return {"ok": True, "error": "", "main": main, "public": public, "private": private, "kind": kind,
            "phones": {n: phones[n] for n in names if n in phones}}


_PHONE_KIND = ("phone", "Phone node")
_PHONE_CTX_RE = re.compile(r"^\s*context\s*=>?\s*(?:dvs-node-([A-Za-z0-9_-]+)|(dvs-phone-out))\s*(?:;.*)?$")
_PHONE_LOCAL_RE = re.compile(r"^Local/([0-9+*#]+)@dvs-node-([A-Za-z0-9_-]+?)-[0-9a-f]+;")
_PHONE_TRUNK_RE = re.compile(r"^(IAX2|PJSIP)/dvs")


def phone_sections(scan):
    out = {}
    for s in scan["secs"]:
        for i in range(s["start"] + 1, s["end"]):
            m = _PHONE_CTX_RE.match(scan["lines"][i])
            if m and s["name"].isdigit():
                out[s["name"]] = m.group(1) or ""
    return out


def phone_names():
    try:
        with open(PHONE_CONF, encoding="utf-8", errors="replace") as fh:
            nets = json.load(fh).get("networks", [])
        return {str(n["id"]): str(n["name"])[:32] for n in nets if n.get("id") and n.get("name")}
    except (OSError, ValueError, AttributeError, TypeError, KeyError):
        return {}


def parse_channels(lines):
    out = []
    for ln in lines:
        if ln.startswith("Output: "):
            p = ln[8:].split("!")
            if len(p) >= 8:
                out.append([p[0], p[1], p[4], p[5], p[6], p[7]])
    return out


def _clean_caller(text):
    text = "".join(c for c in str(text) if c.isprintable()).strip()[:32]
    return "" if text in ("<unknown>", "unknown") else text


def phone_call(node, net, rows, names):
    answered = any(r[3].lower() == "appdial" and r[2] == "Up" and _PHONE_TRUNK_RE.match(r[0]) for r in rows)
    for chan, ctx, state, app, data, cid in rows:
        if app.lower() != "rpt" or data.split(",")[0] != node:
            continue
        who = _clean_caller(cid)
        if ctx.startswith("dvs-in-"):
            return (names.get(ctx[7:]) or "Phone") + ": in call" + (" from " + who if who else "")
        m = _PHONE_LOCAL_RE.match(chan)
        name = names.get(m.group(2) if m else net) or "Phone"
        num = m.group(1) if m else ""
        word = "in call" if answered else "dialing"
        return name + ": " + word + (", " + num if num else "")
    for chan, ctx, state, app, data, cid in rows:
        if net and ctx == "dvs-in-" + net and app.lower() != "rpt":
            who = _clean_caller(cid)
            return (names.get(net) or "Phone") + ": incoming call" + (" from " + who if who else "")
    return ""


_MODE_NAMES = {"T": "Transceive", "R": "Monitor (receive only)", "C": "Connecting"}


def _int0(text):
    try:
        return int(text)
    except ValueError:
        return 0


def parse_xstat(lines):
    conns = []
    linked = {}
    alinks = {}
    vars_ = {}
    for ln in lines:
        if ln.startswith("Conn: "):
            parts = ln[6:].split()
            if len(parts) >= 6:
                conns.append({"node": parts[0], "peer": parts[1], "reconnects": _int0(parts[2]),
                              "direction": parts[3], "since": parts[4], "state": " ".join(parts[5:])})
        elif ln.startswith("LinkedNodes: "):
            for item in ln[13:].split(","):
                item = item.strip()
                if item and item != "<NONE>":
                    mode, num = (item[0], item[1:]) if not item[0].isdigit() else ("", item)
                    linked[num] = mode
        elif ln.startswith("Var: ") and "=" in ln:
            k, v = ln[5:].split("=", 1)
            vars_[k.strip()] = v.strip()
    for item in vars_.get("RPT_ALINKS", "").split(",")[1:]:
        item = item.strip()
        if len(item) >= 3 and item[-1] in "KU" and item[-2] in "TRC":
            alinks[item[:-2]] = (item[-2], item[-1])
    links = []
    seen = set()
    for c in conns:
        num = c["node"]
        seen.add(num)
        mode = linked.get(num) or (alinks.get(num) or ("", ""))[0]
        links.append(dict(c, mode=mode, mode_name=_MODE_NAMES.get(mode, ""),
                          keyed=(alinks.get(num) or ("", "U"))[1] == "K"))
    others = []
    for num, mode in linked.items():
        if num in seen:
            continue
        if mode == "C":
            links.append({"node": num, "peer": "", "reconnects": 0, "direction": "", "since": "",
                          "state": "CONNECTING", "mode": mode,
                          "mode_name": _MODE_NAMES.get(mode, ""), "keyed": False})
        else:
            others.append(num)
    return {"links": links, "others": others, "txkeyed": vars_.get("RPT_TXKEYED") == "1",
            "rxkeyed": vars_.get("RPT_RXKEYED") == "1", "autopatch": vars_.get("RPT_AUTOPATCHUP") == "1"}


_REG_ROW_RE = re.compile(r"^\s*(\S+)\s+(\d{4,7})\s+(\S+)\s+(\d+)\s+(.+?)\s*$")


def parse_registrations(lines):
    out = {}
    for ln in lines:
        if not ln.startswith("Output: "):
            continue
        m = _REG_ROW_RE.match(ln[8:])
        if m:
            out[m.group(2)] = {"host": m.group(1), "perceived": m.group(3), "refresh": _int0(m.group(4)),
                               "state": m.group(5)}
    return out


def parse_localnodes(lines):
    out = []
    for ln in lines:
        if ln.startswith("Output: "):
            tok = ln[8:].strip()
            if tok.isdigit() and tok not in out:
                out.append(tok)
    return out


IDLE_AFTER_SEC = 30.0
WAKE_WAIT_SEC = 4.0
WARM_WAKE = threading.Event()


class Hub:
    def __init__(self):
        self.cond = threading.Condition()
        self.seq = 0

    def bump(self):
        with self.cond:
            self.seq += 1
            self.cond.notify_all()

    def wait(self, since, seconds):
        end = time.monotonic() + seconds
        with self.cond:
            while self.seq == since:
                left = end - time.monotonic()
                if left <= 0:
                    break
                self.cond.wait(left)
            return self.seq


HUB = Hub()


class AmiParked(Exception):
    pass


class Monitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.fresh = threading.Condition(self.lock)
        self.snap = {"ok": False, "error": "starting", "at": 0.0, "banner": "", "loaded": [], "regs": {},
                     "nodes": {}, "idle": False}
        self.refused = None
        self.wake_event = threading.Event()
        self.kick_event = threading.Event()
        self.last_ask = -1e9
        self.waiters = 0

    def touch(self):
        self.last_ask = time.monotonic()
        self.wake_event.set()
        WARM_WAKE.set()

    def hold(self):
        with self.lock:
            self.waiters += 1
        self.touch()

    def release(self):
        with self.lock:
            self.waiters -= 1
        self.last_ask = time.monotonic()

    def kick(self):
        self.touch()
        self.kick_event.set()

    def kick_later(self, delays=None):
        self.kick()
        for sec in (KICK_DELAYS if delays is None else delays):
            t = threading.Timer(sec, self.kick_event.set)
            t.daemon = True
            t.start()

    def _wanted(self):
        return self.waiters > 0 or time.monotonic() - self.last_ask < IDLE_AFTER_SEC

    def waiting(self):
        with self.lock:
            return self.snap["idle"] or self.snap["error"] == "starting"

    def wait_fresh(self):
        with self.fresh:
            seconds = FRESH_WAIT_SEC if self.snap["at"] else WAKE_WAIT_SEC
            self.fresh.wait_for(lambda: not (self.snap["idle"] or self.snap["error"] == "starting"), seconds)

    def state(self):
        with self.lock:
            return dict(self.snap)

    def _put(self, **kw):
        with self.lock:
            self.snap.update(kw)
            self.fresh.notify_all()

    def _down(self, error):
        with self.lock:
            was = self.snap["ok"]
            changed = was or self.snap["error"] != error
            self.snap.update(ok=False, error=error, nodes={}, regs={}, loaded=[], idle=False)
            self.fresh.notify_all()
        if was:
            log_event(f"Asterisk link lost ({error})", "warn")
        if changed:
            HUB.bump()

    def _poll_once(self, sock, fh, banner):
        plan = node_plan()
        nodes = plan["public"] + plan["private"]
        batch = [("nmlocal", {"Action": "Command", "Command": "rpt localnodes"}),
                 ("nmregs", {"Action": "Command", "Command": "rpt show registrations"})]
        for node in nodes:
            batch.append(("nmx" + node, {"Action": "RptStatus", "Command": "XStat", "Node": node}))
        if plan.get("phones"):
            batch.append(("nmchans", {"Action": "Command", "Command": "core show channels concise"}))
        self.kick_event.clear()
        guard = _cap_time(sock, AMI_REPLY_SEC * 2)
        try:
            for aid, fields in batch:
                sock.sendall(ami_msg(ActionID=aid, **fields))
            got = ami_read_many(fh, [aid for aid, _ in batch])
        finally:
            guard.cancel()
        loaded = parse_localnodes(got["nmlocal"])
        regs = parse_registrations(got["nmregs"])
        out = {}
        for node in nodes:
            reply = got["nmx" + node]
            if "Response: Success" in reply:
                out[node] = dict(parse_xstat(reply), ok=True, error="")
            else:
                msg = next((x[9:] for x in reply if x.startswith("Message: ")), "no answer")
                out[node] = {"links": [], "others": [], "txkeyed": False, "rxkeyed": False, "ok": False, "error": msg}
        new = {"ok": True, "error": "", "banner": banner, "loaded": loaded, "regs": regs, "nodes": out,
               "chans": parse_channels(got.get("nmchans", []))}
        with self.lock:
            first = not self.snap["ok"]
            changed = first or self.snap["idle"] or any(self.snap.get(k) != v for k, v in new.items())
            self.snap.update(new, at=time.time(), idle=False)
            self.fresh.notify_all()
        if first:
            log_event(f"Link state from Asterisk (AMI {AMI_HOST}:{AMI_PORT}): {banner}", "ok")
        if changed:
            HUB.bump()

    def _park(self, sock, fh):
        self._put(idle=True)
        log_event("No page is open: Asterisk is not polled until one is", "info")
        while not self._wanted():
            self.wake_event.clear()
            if self._wanted():
                break
            if not self.wake_event.wait(PARK_SEC) and not self._wanted():
                return False
        log_event("A page is open again: polling Asterisk again", "info")
        guard = _cap_time(sock, AMI_REPLY_SEC)
        try:
            sock.sendall(ami_msg(Action="Ping", ActionID="nmping"))
            ami_read_for(fh, "nmping")
        except (OSError, ValueError):
            raise AmiParked()
        finally:
            guard.cancel()
        return True

    def _session(self, user, secret):
        sock = socket.create_connection((AMI_HOST, AMI_PORT), timeout=5)
        try:
            fh = sock.makefile("rb")
            banner = fh.readline(256).decode("utf-8", "replace").strip()
            if not banner.startswith("Asterisk Call Manager"):
                raise ValueError("that port is not the Asterisk manager")
            sock.sendall(ami_msg(Action="Login", Username=user, Secret=secret, Events="off", ActionID="nmlogin"))
            reply = ami_read_for(fh, "nmlogin")
            if "Response: Success" not in reply:
                if "Response: Error" in reply:
                    raise AmiRefused("Asterisk refused the AMI login")
                raise ValueError("the manager gave no answer to the login")
            if self.snap["idle"]:
                log_event("A page is open again: polling Asterisk again", "info")
            while True:
                self._poll_once(sock, fh, banner)
                end = time.monotonic() + _cfg_get("poll_sec")
                while self._wanted() and not self.kick_event.is_set() and time.monotonic() < end:
                    self.kick_event.wait(min(0.5, max(0.0, end - time.monotonic())))
                if not self._wanted():
                    if not self._park(sock, fh):
                        return
        finally:
            sock.close()

    def loop(self):
        while True:
            if not self._wanted():
                self.wake_event.clear()
                if not self._wanted():
                    self.wake_event.wait()
                continue
            user, secret = _nm_ami_credentials(AMI_CONF)
            if not user or not secret:
                self._down(f"no AMI login found in {AMI_CONF}")
            elif self.refused == (user, secret):
                self._down(f"Asterisk refused the AMI login for {user} in {AMI_CONF}")
            else:
                try:
                    self._session(user, secret)
                    continue
                except AmiParked:
                    continue
                except AmiRefused as exc:
                    self.refused = (user, secret)
                    self._down(f"{exc} for {user} in {AMI_CONF}")
                except (OSError, ValueError) as exc:
                    self._down(f"AMI {AMI_HOST}:{AMI_PORT}: {exc}")
            time.sleep(AMI_RETRY_SEC)


MON = Monitor()

_unit_cache = {}


def unit_active(name):
    now = time.monotonic()
    hit = _unit_cache.get(name)
    if hit and now - hit[0] < 5.0:
        return hit[1]
    try:
        r = subprocess.run(["systemctl", "is-active", name], capture_output=True, text=True, timeout=5)
        val = r.stdout.strip() == "active"
    except (OSError, subprocess.TimeoutExpired):
        val = None
    _unit_cache[name] = (now, val)
    return val


def _gateway(kind, state, text, detail="", source=""):
    return {"kind": kind, "state": state, "text": text, "detail": detail, "source": source}


def _root_owned(path):
    try:
        return os.stat(path).st_uid == 0
    except OSError:
        return False


_AMBE_NAMES = {"DMR": "DMR", "YSFN": "YSF", "YSFW": "YSF", "YSF": "YSF", "P25": "P25", "NXDN": "NXDN",
               "DSTAR": "D-Star", "DSTR": "D-Star", "STFU": "STFU"}


def read_dvswitch():
    last = None
    mode = ""
    tg = ""
    try:
        files = [f for f in glob.glob(ABINFO_GLOB) if _root_owned(f)]
        if files:
            with open(max(files, key=os.path.getmtime), encoding="utf-8", errors="replace") as fh:
                d = json.load(fh)
            if isinstance(d, dict):
                last = str(d.get("last_tune", "")).strip()
                tlv = d.get("tlv") if isinstance(d.get("tlv"), dict) else {}
                dig = d.get("digital") if isinstance(d.get("digital"), dict) else {}
                raw = str(tlv.get("ambe_mode", "")).strip().upper()
                mode = _AMBE_NAMES.get(raw, raw)
                tg = str(dig.get("tg", "")).strip()
            else:
                last = ""
    except (OSError, ValueError):
        last = None
    network = ""
    if last and "@" in last:
        network = re.split(r"[!;]", last.rsplit("@", 1)[1])[0].strip()
    safe = network if last and "@" in last else last
    active = unit_active(UNIT_AB)
    src = "Analog_Bridge status file"
    if active is False and last is None:
        return _gateway("dvswitch", "unknown", "DVSwitch is not running", source=src)
    if last is None:
        return _gateway("dvswitch", "unknown", "no Analog_Bridge status file", source=src)
    if active is False:
        return _gateway("dvswitch", "down", "Analog_Bridge is stopped", safe, src)
    tune = safe
    if last in ("", "0") or "@" in last:
        tune = tg if tg not in ("", "0") else network
    if tune.lower() in ("", "0", "4000", "disconnect", "*88") or (mode == "D-Star" and tune == "U"):
        return _gateway("dvswitch", "idle", "nothing tuned", safe, src)
    text = _tune_text(mode, tune)
    detail = tg if tg not in ("", "0") and tg not in text else ""
    return _gateway("dvswitch", "connected", text, detail, src)


def _ysf_name(key):
    try:
        with open(YSF_HOSTS, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                p = [x.strip() for x in line.split(";")]
                if len(p) > 1 and not p[0].startswith("#") and p[1]:
                    if p[0] == key or (len(p) > 4 and p[3] + ":" + p[4] == key):
                        return "".join(c for c in p[1] if c.isprintable())[:32]
    except OSError:
        pass
    return ""


def _tune_text(mode, tune):
    if mode == "YSF":
        name = _ysf_name(tune)
        if name:
            return "YSF " + name
        if len(tune) == 6 and tune.isdigit() and tune.startswith("9"):
            return "YSF FCS " + tune[1:]
        if tune.isdigit():
            return "YSF " + tune
    if tune.isdigit():
        return (mode + " " if mode else "") + "TG " + tune
    return tune if not mode or tune.upper().startswith(mode.upper()) else mode + " " + tune


def _ini_read(path):
    out = {}
    sec = ""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                line = raw.strip()
                if line.startswith("[") and line.endswith("]"):
                    sec = line[1:-1].strip().lower()
                elif "=" in line and not line.startswith((";", "#")):
                    k, _, v = line.partition("=")
                    out.setdefault(sec, {})[k.strip().lower()] = v.strip()
    except OSError:
        return None
    return out


def read_m17():
    src = "USRP2M17 settings"
    ini = _ini_read(M17_INI)
    if ini is None:
        return _gateway("m17", "unknown", "M17 is not installed", source=src)
    net = ini.get("m17 network", {})
    name = net.get("name", "")
    addr = net.get("address", "")
    active = unit_active(UNIT_M17)
    if active is False:
        return _gateway("m17", "down", "USRP2M17 is stopped", name, src)
    if not name:
        return _gateway("m17", "idle", "no reflector set", "", src)
    return _gateway("m17", "connected", name, addr, src)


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


_svx_cache = [None, None]


def read_svx():
    src = "SvxLink log"
    conf = _ini_read(SVX_CONF)
    if conf is None:
        return _gateway("svx", "unknown", "SvxLink is not installed", source=src)
    rl = conf.get("reflectorlogic", {})
    where = rl.get("hosts", "")
    if where and rl.get("host_port"):
        where += ":" + rl["host_port"]
    active = unit_active(UNIT_SVX)
    if active is False:
        return _gateway("svx", "down", "SvxLink is stopped", where, src)
    try:
        st = os.stat(SVX_LOG)
        sig = (SVX_LOG, st.st_ino, st.st_size, st.st_mtime_ns)
        if _svx_cache[0] == sig:
            ev = _svx_cache[1]
        else:
            ev = svx_log_state(SVX_LOG)
            _svx_cache[:] = [sig, ev]
    except OSError:
        ev = None
    if ev is None:
        return _gateway("svx", "unknown", "SvxLink log not readable", where, src)
    if not ev["state"]:
        return _gateway("svx", "unknown", "no reflector login in the log yet", where, src)
    if ev["state"] != "connected":
        return _gateway("svx", ev["state"], "not logged in to the reflector", ev["host"] or where, src)
    if not ev["link"]:
        return _gateway("svx", "idle", "reflector link is off", where, src)
    tg = ev["tg"]
    text = ("TG " + tg) if tg and tg != "0" else "no talkgroup selected"
    return _gateway("svx", "connected" if tg and tg != "0" else "idle", text, where, src)


_READERS = {"dvswitch": read_dvswitch, "m17": read_m17, "svx": read_svx}


def gateway_for(kind):
    fn = _READERS.get(kind)
    if fn is None:
        return None
    try:
        return fn()
    except Exception as exc:
        return _gateway(kind, "unknown", f"could not read the status ({exc.__class__.__name__})")


def _link_view(link, kinds, gateways):
    row = dict(link)
    kind = kinds.get(link["node"])
    row["gateway"] = gateways.get(kind[0]) if kind else None
    row["bridge"] = kind[1] if kind else ""
    return row


TOOL_LINKS = (
    ("nodecontrol", "Node Controller", 8989, "http", "/"),
    ("sysmon", "SysMon", 9999, "https", "/"),
    ("instmon", "instmon", 8990, "http", "/"),
    ("wifimon", "wifimon", 8991, "http", "/"),
    ("44helper", "44helper", 9997, "http", "/"),
    ("nodetalker", "Node Talker", 8993, "https", "/"),
    ("noderecorder", "Node Recorder", 8995, "https", "/"),
    ("pibrary", "Pibrary", 9000, "http", "/"),
    ("termon", "Terminal Monitor", 7878, "https", "/"),
    ("cockpit", "Cockpit", 9090, "https", "/"),
)
WEB_PAGES = (("dvswitch", "DVSwitch", "/dvswitch/"),)
LINK_TTL_SEC = 15.0
_links_cache = {"t": -1e9, "v": []}


def port_open(port, timeout=0.3):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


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


def quick_links():
    now = time.monotonic()
    if now - _links_cache["t"] < LINK_TTL_SEC:
        return _links_cache["v"]
    own = _cfg_get("port")
    out = []
    reg = tool_ports()
    for key, label, port, scheme, path in TOOL_LINKS:
        if key in reg:
            port, scheme = reg[key]["port"], reg[key]["scheme"]
        if port != own and port_open(port):
            out.append({"key": key, "label": label, "port": port, "scheme": scheme, "path": path})
    for key, label, path in WEB_PAGES:
        if page_answers(path):
            out.append({"key": key, "label": label, "port": 80, "scheme": "http", "path": path})
    _links_cache.update(t=now, v=out)
    return out


_WARM = {"on": False}
_gw_cache = {}
GW_MAX_AGE_SEC = 3.0


def gateway_view(kind):
    if _WARM["on"]:
        hit = _gw_cache.get(kind)
        if hit and time.monotonic() - hit[0] < GW_MAX_AGE_SEC:
            return hit[1]
    return gateway_for(kind)


def links_view():
    if _WARM["on"] and _links_cache["t"] > -1e8:
        return _links_cache["v"]
    return quick_links()


def _warm_once(last):
    plan = node_plan()
    now = time.monotonic()
    seen = {"plan": (plan["ok"], plan["error"], plan.get("main"), tuple(plan["public"]), tuple(plan["private"]),
                     tuple(sorted(plan["kind"].items())))}
    for kind in {k for k, _label in plan["kind"].values()}:
        g = gateway_for(kind)
        if g is not None:
            _gw_cache[kind] = (now, g)
            seen["gw:" + kind] = g
    seen["links"] = quick_links()
    if seen != last:
        HUB.bump()
    return seen


def _warm_loop():
    _WARM["on"] = True
    last = None
    while True:
        if not MON._wanted():
            WARM_WAKE.clear()
            if not MON._wanted():
                WARM_WAKE.wait(5.0)
            continue
        try:
            last = _warm_once(last)
        except Exception as exc:
            log_event(f"Background refresh failed: {exc.__class__.__name__}", "warn")
        time.sleep(WARM_SEC)


def build_status(authed=True):
    if authed and MON._wanted():
        MON.wait_fresh()
    plan = node_plan()
    snap = MON.state()
    kinds = plan["kind"]
    gateways = {}
    for _node, (kind, _label) in kinds.items():
        if kind not in gateways:
            g = gateway_view(kind)
            if g is not None:
                gateways[kind] = g
    loaded = set(snap["loaded"])
    phones = plan.get("phones", {})
    names = phone_names() if phones else {}
    out = {"version": VERSION, "ami": {"ok": snap["ok"], "error": snap["error"], "banner": snap["banner"],
                                        "age": (time.time() - snap["at"]) if snap["at"] else None},
           "plan": {"ok": plan["ok"], "error": plan["error"]}, "main": None, "private": [],
           "gateways": gateways, "poll_sec": _cfg_get("poll_sec"), "links": links_view() if authed else []}
    if not plan["ok"]:
        return out

    def node_view(node, role):
        st = snap["nodes"].get(node)
        kind = kinds.get(node)
        view = {"node": node, "role": role, "bridge": kind[1] if kind else "", "kind": kind[0] if kind else "",
                "loaded": (node in loaded) if snap["ok"] else None,
                "ok": bool(st and st["ok"]), "error": (st or {}).get("error", "") if snap["ok"] else snap["error"],
                "txkeyed": bool(st and st["txkeyed"]), "rxkeyed": bool(st and st["rxkeyed"]),
                "links": [_link_view(link, kinds, gateways) for link in (st or {}).get("links", [])],
                "others": list((st or {}).get("others", []))}
        if kind and kind[0] in gateways:
            view["gateway"] = gateways[kind[0]]
        call = phone_call(node, phones[node], snap.get("chans", []), names) if node in phones else ""
        if not call and (st or {}).get("autopatch"):
            call = "autopatch call"
        if call:
            view["phone"] = call
        return view

    if plan["main"]:
        main = node_view(plan["main"], "main")
        reg = snap["regs"].get(plan["main"])
        main["registration"] = reg if reg else ({"state": "not listed"} if snap["ok"] else None)
        out["main"] = main
    out["private"] = [node_view(n, "private") for n in plan["private"]]
    return out


_cmd_lock = threading.Lock()
_NODE_RE = re.compile(r"^\d{1,7}$")
_TEXT_RE = re.compile(r"^[A-Za-z0-9 .,:;!?_@#()/+=-]{1,100}$")

COMMANDS = (
    {"op": 3, "label": "Connect: transceive", "group": "Connect", "target": "node"},
    {"op": 2, "label": "Connect: monitor only", "group": "Connect", "target": "node"},
    {"op": 8, "label": "Connect: local monitor only", "group": "Connect", "target": "node"},
    {"op": 1, "label": "Disconnect a link", "group": "Disconnect", "target": "node"},
    {"op": 6, "label": "Disconnect all links", "group": "Disconnect", "target": "none",
     "confirm": "Disconnect every link on this node?"},
    {"op": 16, "label": "Reconnect the links dropped by Disconnect all", "group": "Disconnect", "target": "none"},
    {"op": 13, "label": "Permanent link: transceive", "group": "Permanent links", "target": "node",
     "confirm": "Make this link permanent? It comes back after a restart."},
    {"op": 12, "label": "Permanent link: monitor only", "group": "Permanent links", "target": "node",
     "confirm": "Make this link permanent? It comes back after a restart."},
    {"op": 18, "label": "Permanent link: local monitor only", "group": "Permanent links", "target": "node",
     "confirm": "Make this link permanent? It comes back after a restart."},
    {"op": 11, "label": "Disconnect a permanent link", "group": "Permanent links", "target": "node",
     "confirm": "Disconnect this permanent link?"},
    {"op": 4, "label": "Enter command mode on a link", "group": "Other", "target": "node"},
    {"op": 9, "label": "Send a text message (node, or 0 for all links)", "group": "Other", "target": "node0",
     "text": True},
    {"op": 5, "label": "System status (announced on the air)", "group": "Announce on the air", "target": "none",
     "confirm": "This makes the node transmit its status on the air. Continue?"},
    {"op": 7, "label": "Last node to key up (announced on the air)", "group": "Announce on the air",
     "target": "none", "confirm": "This makes the node transmit on the air. Continue?"},
    {"op": 15, "label": "Full system status (announced on the air)", "group": "Announce on the air",
     "target": "none", "confirm": "This makes the node transmit on the air. Continue?"},
    {"op": 17, "label": "MDC test (announced on the air)", "group": "Announce on the air", "target": "none",
     "confirm": "This makes the node transmit a test on the air. Continue?"},
)
_COMMAND_BY_OP = {c["op"]: c for c in COMMANDS}


def _safe_shutdown(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass

def _cap_time(sock, seconds):
    timer = threading.Timer(seconds, _safe_shutdown, args=(sock,))
    timer.daemon = True
    timer.start()
    return timer


def ami_command(line):
    user, secret = _nm_ami_credentials(AMI_CONF)
    if not user or not secret:
        raise OSError(f"no AMI login found in {AMI_CONF}")
    with _cmd_lock:
        sock = socket.create_connection((AMI_HOST, AMI_PORT), timeout=5)
        guard = _cap_time(sock, 15.0)
        try:
            fh = sock.makefile("rb")
            if not fh.readline(256).startswith(b"Asterisk Call Manager"):
                raise OSError("that port is not the Asterisk manager")
            sock.sendall(ami_msg(Action="Login", Username=user, Secret=secret, Events="off", ActionID="nclogin"))
            if "Response: Success" not in ami_read_for(fh, "nclogin"):
                raise OSError("Asterisk refused the AMI login")
            sock.sendall(ami_msg(Action="Command", Command=line, ActionID="nccmd"))
            reply = ami_read_for(fh, "nccmd")
            try:
                sock.sendall(ami_msg(Action="Logoff", ActionID="nclogoff"))
            except OSError:
                pass
            return reply
        finally:
            guard.cancel()
            sock.close()


def command_line(body):
    plan = node_plan()
    if not plan["ok"]:
        return None, plan["error"]
    node = str(body.get("node", "")).strip()
    if node not in plan["public"] + plan["private"]:
        return None, f"Node {node[:12] or '?'} is not a node on this server."
    try:
        op = int(body.get("op"))
    except (TypeError, ValueError):
        return None, "Pick a command."
    cmd = _COMMAND_BY_OP.get(op)
    if cmd is None:
        return None, "Unknown command."
    parts = ["rpt", "cmd", node, "ilink", str(op)]
    target = str(body.get("target", "")).strip()
    if cmd["target"] in ("node", "node0"):
        if not _NODE_RE.match(target) or (target == "0" and cmd["target"] != "node0"):
            return None, "Type or pick the node number to use."
        if target == node:
            return None, "A node cannot be linked to itself."
        parts.append(target)
    elif target:
        return None, "This command takes no node."
    if cmd.get("text"):
        text = str(body.get("text", "")).strip()
        if not _TEXT_RE.match(text):
            return None, "Type a message of up to 100 letters, digits and simple punctuation."
        parts.append(text)
    return " ".join(parts), cmd


def run_command(body, who="?"):
    line, cmd = command_line(body)
    if line is None:
        return {"ok": False, "error": cmd}
    try:
        reply = ami_command(line)
    except (OSError, ValueError) as exc:
        log_event(f"Command from {who} failed ({line}): {exc}", "err")
        return {"ok": False, "error": f"Asterisk could not be reached: {exc}"}
    out = [x[8:].strip() for x in reply if x.startswith("Output: ")]
    out = [x for x in out if x]
    if "Response: Success" not in reply or out:
        msg = " ".join(out) or next((x[9:] for x in reply if x.startswith("Message: ")), "Asterisk refused it.")
        log_event(f"Command from {who}: {line}: {msg}", "warn")
        return {"ok": False, "error": msg}
    log_event(f"Command from {who}: {line}", "ok")
    return {"ok": True, "message": f"Sent: {cmd['label']}. The link table shows what happened.", "line": line}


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


def _dvs_script():
    for path in ((DVS_SH,) if DVS_SH else DVS_SH_PATHS):
        if os.path.isfile(path):
            return path
    return ""


def dvs_clear_tune():
    script = _dvs_script()
    if not script:
        return None
    dstar = False
    try:
        files = [f for f in glob.glob(ABINFO_GLOB) if _root_owned(f)]
        with open(max(files, key=os.path.getmtime), encoding="utf-8", errors="replace") as fh:
            dstar = str(json.load(fh)["tlv"]["ambe_mode"]).strip().upper() in ("DSTAR", "DSTR")
    except (OSError, ValueError, KeyError, TypeError):
        pass
    ok = True
    for tune in ([DSTAR_UNLINK] if dstar else []) + ["disconnect"]:
        try:
            r = subprocess.run(["bash", script, "tune", tune], capture_output=True, timeout=DVS_TUNE_SEC)
            ok = r.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
    _gw_cache.pop("dvswitch", None)
    return ok


def _discon_one(plan, node, who):
    kind = (plan["kind"].get(node) or ("", ""))[0]
    r = run_command({"node": node, "op": 6}, who)
    if not r["ok"]:
        return False, "links not dropped: " + r["error"]
    text = "links dropped"
    if kind == "dvswitch":
        cleared = dvs_clear_tune()
        if cleared is False:
            return False, "links dropped, but the DVSwitch tune was not cleared"
        if cleared:
            text += "; DVSwitch tune cleared"
    if kind == "nodetalker":
        text += "; Node Talker's transmit link stays down until Node Talker links it again"
    return True, text


def discon_all(plan, who):
    main = plan["main"]
    snap = MON.state()
    keep = []
    for link in (snap["nodes"].get(main) or {}).get("links", []):
        kind = plan["kind"].get(link["node"])
        if kind and kind[0] == "nodetalker" and link["node"] not in keep:
            keep.append(link["node"])
    parts = []
    bad = False
    for node in plan["private"]:
        kind = (plan["kind"].get(node) or ("", ""))[0]
        if kind == "nodetalker" or (snap["ok"] and node not in snap["loaded"]):
            continue
        ok, text = _discon_one(plan, node, who)
        bad = bad or not ok
        parts.append(f"{node}: {text}")
    r = run_command({"node": main, "op": 6}, who)
    if r["ok"]:
        parts.append(f"{main}: links dropped")
    else:
        bad = True
        parts.append(f"{main}: links not dropped: {r['error']}")
    if keep and r["ok"]:
        time.sleep(1.0)
        again = [n for n in keep if run_command({"node": main, "op": 3, "target": n}, who)["ok"]]
        if again:
            parts.append("Node Talker's transmit node " + ", ".join(again) + " linked again")
    return not bad, "; ".join(parts)


def node_discon(node, who="?"):
    plan = node_plan()
    if not plan["ok"]:
        return {"ok": False, "error": plan["error"]}
    node = str(node or "").strip()
    if node not in plan["public"] + plan["private"]:
        return {"ok": False, "error": f"Node {node[:12] or '?'} is not a node on this server."}
    if node == plan["main"]:
        ok, text = discon_all(plan, who)
        log_event(f"Disconnect all from {who}: {text}", "warn")
        return {"ok": True, "message": "Everything disconnected. " + text + "."} if ok else \
            {"ok": False, "error": "Not everything could be disconnected. " + text + "."}
    ok, text = _discon_one(plan, node, who)
    log_event(f"Disconnect node {node} from {who}: {text}", "warn")
    return {"ok": True, "message": f"Node {node}: {text}."} if ok else \
        {"ok": False, "error": f"Node {node}: {text}."}


_CSS = r""":root{--bg:#0d1117;--surface:#161e2e;--surface2:#1e2a3f;--border:#2e4060;--border2:#3a5278;--amber:#ffd040;--amber-dim:#6b4800;--green:#00ffb0;--green-dim:#005538;--red:#ff3d5a;--red-dim:#6b0e20;--blue:#22d4ff;--blue-dim:#083a58;--purple:#d466ff;--purple-dim:#52087a;--teal:#00ffe5;--teal-dim:#004840;--orange:#ffaa22;--orange-dim:#703800;--lime:#d4ff00;--lime-dim:#425200;--pink:#ff44cc;--pink-dim:#700050;--fcs:#00c4a0;--fcs-dim:#004840;--text:#ffffff;--text-bright:#f0f8ff;--muted:#ffffff;--sans:"Readex Pro",Arial,Helvetica,sans-serif;--mono:ui-monospace,Menlo,Consolas,"DejaVu Sans Mono",monospace;--fs-xs:.66rem;--fs-sm:.72rem;--fs-base:.8rem;--fs-md:.9rem;--fs-lg:1rem}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:var(--sans);font-size:var(--fs-base);min-height:100vh;padding-bottom:3rem}
button,input,select{font-family:var(--sans)}
header{background:linear-gradient(90deg,#0f1a2e,#161e2e 50%,#0f1a2e);border-bottom:2px solid var(--amber);padding:.45rem 1rem;display:flex;align-items:center;justify-content:space-between;gap:.5rem;position:sticky;top:0;z-index:100;box-shadow:0 2px 0 rgba(255,208,64,.25),0 6px 30px rgba(0,0,0,.7)}
.logo{font-size:1.21rem;color:var(--amber);letter-spacing:.1em;text-shadow:0 0 10px rgba(255,208,64,.9),0 0 30px rgba(255,208,64,.5)}
.logo-sub{font-size:.715rem;letter-spacing:.22em;text-transform:uppercase;color:var(--amber);margin-top:.1rem}
.hdr-right{display:flex;flex-direction:column;align-items:flex-end;white-space:nowrap;line-height:1.4;gap:.2rem}
.ver{font-size:var(--fs-sm);color:var(--text)}
.pill{font-size:var(--fs-sm);padding:.15rem .6rem;border-radius:999px;border:1px solid var(--border2);background:var(--surface2);color:var(--text);cursor:pointer}
.hidden{display:none!important}
main{padding:.6rem 1rem;max-width:1100px;margin:0 auto}
.tabs{display:flex;flex-wrap:nowrap;overflow-x:auto;gap:.3rem;padding:.6rem 0 1px;scrollbar-width:none;border-bottom:1px solid var(--border)}
.tabs::-webkit-scrollbar{display:none}
.tab{font-size:.9rem;font-weight:bold;letter-spacing:.08em;text-transform:uppercase;padding:.52rem 1.1rem;border-radius:5px 5px 0 0;border:1px solid var(--border2);border-bottom:none;background:var(--surface2);color:#fff;cursor:pointer;flex-shrink:0;user-select:none}
.tab:hover{background:#253550;border-color:#5a7898}
.tab.active{color:var(--mc);border-color:var(--mc);background:rgba(var(--mc-rgb),.18);box-shadow:0 -2px 18px rgba(var(--mc-rgb),.35);text-shadow:0 0 14px rgba(var(--mc-rgb),1)}
.t-ov{--mc:var(--orange);--mc-rgb:255,170,34}
.t-main{--mc:var(--teal);--mc-rgb:0,255,229}
.t-priv{--mc:var(--lime);--mc-rgb:212,255,0}
.t-linked{--mc:var(--pink);--mc-rgb:255,68,204}
.t-log{--mc:var(--blue);--mc-rgb:34,212,255}
.card{background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:.7rem .8rem;margin-top:.7rem}
.card h2{font-size:var(--fs-md);color:var(--amber);letter-spacing:.06em;margin-bottom:.45rem;display:flex;gap:.6rem;align-items:center;flex-wrap:wrap}
.row{display:flex;flex-wrap:wrap;gap:.35rem 1.1rem;align-items:center;margin:.25rem 0}
.k{color:#9db4d0;font-size:var(--fs-sm)}
.mono{font-family:var(--mono)}
.badge{display:inline-block;font-size:var(--fs-xs);font-weight:bold;letter-spacing:.06em;text-transform:uppercase;padding:.12rem .5rem;border-radius:4px;border:1px solid currentColor}
.s-connected,.s-ok,.s-ESTABLISHED,.s-registered{color:var(--green)}
.s-connecting,.s-CONNECTING,.s-warn{color:var(--amber)}
.s-down,.s-err{color:var(--red)}
.s-idle{color:var(--blue)}
.s-unknown{color:#aab8cc}
.banner{margin-top:.7rem;padding:.45rem .7rem;border-radius:6px;border:1px solid;font-size:var(--fs-base)}
.banner.ok{color:var(--green);border-color:rgba(0,255,176,.4);background:rgba(0,255,176,.07)}
.banner.warn{color:var(--amber);border-color:rgba(255,208,64,.4);background:rgba(255,208,64,.07)}
.banner.err{color:var(--red);border-color:rgba(255,61,90,.45);background:rgba(255,61,90,.08)}
.scroll{overflow-x:auto;margin-top:.3rem}
table{border-collapse:collapse;width:100%;min-width:560px}
th,td{text-align:left;padding:.35rem .55rem;border-bottom:1px solid var(--border);font-size:var(--fs-base);white-space:nowrap}
th{color:var(--amber);font-size:var(--fs-sm);letter-spacing:.06em;text-transform:uppercase}
td.mono{font-family:var(--mono)}
.empty{color:#aab8cc;padding:.4rem 0}
details.others{margin-top:.35rem;white-space:normal;max-width:30rem}
details.others summary{cursor:pointer;color:var(--blue);font-size:var(--fs-xs);letter-spacing:.06em}
.others-list{margin-top:.3rem;max-height:9rem;overflow:auto;color:#aab8cc;word-break:break-word;line-height:1.5}
.others-list.full{max-height:none}
.keyed{color:var(--lime)}
.r{text-align:right}
.btn.discon{padding:.3rem .8rem;font-size:var(--fs-sm)}
@media (max-width:600px) and (orientation:portrait){.nodes-tbl{min-width:0;width:100%}.nodes-tbl th,.nodes-tbl td{padding:.35rem .3rem}.nodes-tbl td:nth-child(2){white-space:normal}.nodes-tbl .btn.discon{padding:.3rem .5rem;font-size:.7rem}.nodes-tbl th:nth-child(3),.nodes-tbl td:nth-child(3),.nodes-tbl th:nth-child(5),.nodes-tbl td:nth-child(5){display:none}}
.sec-lbl{font-size:.66rem;letter-spacing:.28em;text-transform:uppercase;color:#fff;margin:1rem 0 .3rem}
.btn{padding:.48rem 1rem;border-radius:4px;border:1px solid;background:transparent;cursor:pointer;transition:all .14s;white-space:nowrap;font-size:var(--fs-base)}
.btn:hover{filter:brightness(1.6);box-shadow:0 0 12px currentColor}
.btn:active{transform:scale(.95)}
.btn:disabled{opacity:.5;cursor:default}
.btn-red{color:var(--red);border-color:#6b0e20}
.btn-muted{color:#fff;border-color:var(--border2)}
.act-bar{padding:.65rem .9rem;display:flex;flex-wrap:wrap;gap:.4rem;border-top:1px solid var(--border);background:#131c2d;position:sticky;bottom:0;border-radius:6px}
.act-bar .btn{flex:1;min-width:8rem;text-align:center}
.sysmsg{font-size:var(--fs-sm);min-height:1.2em;margin-top:.3rem}
.sysmsg.ok{color:var(--green)}
#ask{position:fixed;inset:0;margin:auto;box-sizing:border-box;width:min(24rem,calc(100vw - 16px));height:fit-content;max-width:none;max-height:calc(100vh - 16px);overflow:auto;padding:1rem 1.1rem;background:var(--surface);color:#fff;border:1px solid var(--border2);border-radius:8px;overflow-wrap:anywhere}
#ask::backdrop{background:rgba(0,0,0,.6)}
#ask h2{font-size:var(--fs-md);color:var(--amber);margin-bottom:.4rem}
#ask p{margin-bottom:.6rem}
#ask-pw{width:100%;box-sizing:border-box;padding:.5rem .6rem;background:var(--bg);color:#fff;border:1px solid var(--border2);border-radius:4px;font:inherit}
.ask-row{display:flex;justify-content:flex-end;flex-wrap:wrap;gap:.6rem;margin-top:.8rem}
.sysmsg.err{color:var(--red)}
@media (max-width:560px){.act-bar{flex-direction:column}.act-bar .btn{min-width:0}}
.ql-row{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 2px}
.ql{font-family:var(--mono);font-size:12px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;text-decoration:none;white-space:nowrap;color:var(--amber);border:1px solid rgba(244,192,78,.45);background:rgba(255,61,90,.15);text-shadow:0 0 8px rgba(255,208,64,.4);border-radius:4px;padding:8px 12px;cursor:pointer;transition:all .14s}
.ql:hover{filter:brightness(1.5);box-shadow:0 0 10px currentColor}
.ql:active{transform:scale(.95)}
.sum{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:.5rem;margin-top:.3rem}
.sum .box{background:var(--surface2);border:1px solid var(--border);border-radius:6px;padding:.45rem .6rem}
.sum .box .n{font-size:1.15rem;font-weight:bold;color:var(--text-bright)}
.sum .box.lit{border-color:#b8860b;background:rgba(255,208,64,.12);box-shadow:0 0 18px rgba(255,208,64,.22)}
.sum .box.lit .n{color:var(--amber);text-shadow:0 0 14px rgba(255,208,64,1)}
tr.lit td{background:rgba(255,208,64,.10)}
tr.lit td:first-child{border-left:3px solid #b8860b;color:var(--amber);font-weight:bold;text-shadow:0 0 14px rgba(255,208,64,1)}
tr.hot td{background:rgba(255,61,90,.7);color:var(--amber);text-shadow:0 0 8px rgba(255,208,64,.4)}
tr.hot td:first-child{border-left-color:var(--amber)}
tr.hot .badge,tr.hot .btn{text-shadow:none}
.sum .box .t{font-size:var(--fs-xs);letter-spacing:.08em;text-transform:uppercase;color:#9db4d0}
.cmdbar{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center}
.cmdbar select,.cmdbar input{background:var(--surface2);color:var(--text);border:1px solid var(--border2);border-radius:5px;padding:.3rem .5rem;font-size:var(--fs-base);max-width:100%}
.cmdbar input{width:9rem}
.cmdbar input.msg{width:15rem}
.cmdbar select:focus,.cmdbar input:focus{outline:2px solid var(--amber);outline-offset:1px}
.cmdbar .go{background:rgba(255,208,64,.16);border-color:var(--amber);color:var(--amber);font-weight:bold}
.cmdbar .go:disabled{opacity:.5;cursor:default}
.cmdres{font-size:var(--fs-sm)}
.cmdres.ok{color:var(--green)}
.cmdres.err{color:var(--red)}
.logbox{background:#080c12;border:1px solid var(--border);border-radius:6px;padding:.5rem;font-family:var(--mono);font-size:var(--fs-sm);max-height:60vh;overflow:auto;white-space:pre-wrap;word-break:break-word}
.logbox .l-warn{color:var(--amber)}
.logbox .l-err{color:var(--red)}
.logbox .l-ok{color:var(--green)}
#login-screen{display:none}
#login-screen.open{display:flex}
@media (max-width:600px){main{padding:.5rem 16px}header{padding:.45rem 16px}.tab{padding:.45rem .8rem;font-size:.82rem}}
"""

_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Node Monitor</title>
<style nonce="__NONCE__">__FONTS__
__CSS__</style>
</head>
<body>
<header><div class="hdr-left"><div class="logo">Node Monitor</div><div class="logo-sub" id="hdr-node"></div></div>
<div class="hdr-right"><span class="ver">v__VERSION__</span><button id="logout" class="pill hidden" type="button">Log Out</button></div></header>
<div id="login-screen" class="lg-screen">
<div id="login-card" class="lg-card">
<h2 class="lg-title">Node Monitor</h2>
<form id="login-form" class="lg-form">
<input class="lg-in" type="password" id="pw" placeholder="Password" autocomplete="current-password" aria-label="Password" required>
<button class="lg-btn" id="login-btn" type="submit">Log in</button>
</form>
<div id="login-msg" class="lg-msg"></div>
</div>
<div class="lg-license">Node Monitor · <a href="https://creativecommons.org/licenses/by-nc/4.0/" target="_blank" rel="noopener">CC BY-NC 4.0</a></div>
</div>
<main id="app" class="hidden">
<div class="tabs" id="tabs" role="tablist">
<div class="tab t-ov active" id="tab-ov" data-tab="ov" role="tab">Overview</div>
<div class="tab t-main" id="tab-main" data-tab="main" role="tab">Main node</div>
<div class="tab t-linked" id="tab-linked" data-tab="linked" role="tab">Linked Nodes</div>
<div class="tab t-priv" id="tab-priv" data-tab="priv" role="tab">Private nodes</div>
<div class="tab t-log" id="tab-log" data-tab="log" role="tab">Log</div>
</div>
<div id="status-banner"></div>
<section id="pg-ov"></section>
<section id="pg-main" class="hidden"></section>
<section id="pg-linked" class="hidden"></section>
<section id="pg-priv" class="hidden"></section>
<section id="pg-log" class="hidden"><div class="card"><h2>Node Monitor log</h2><div class="row"><a class="btn btn-muted" id="log-down" href="/api/log/download" download style="text-decoration:none;display:inline-block">&#10515; Download log</a><button class="btn btn-muted" id="log-copy" type="button">&#9112; Copy last 200</button><span id="log-copy-msg" style="color:var(--muted);font-size:var(--fs-sm)"></span></div><div class="logbox" id="logbox"></div></div></section>
<div id="sysbar">
<div class="sec-lbl">System</div>
<div class="act-bar">
<button class="btn btn-muted" id="sys-disc" type="button">Disconnect All</button>
<button class="btn btn-red" id="sys-reboot" type="button">Reboot</button>
<button class="btn btn-muted" id="sys-shutdown" type="button">Shutdown</button>
</div>
<div class="sysmsg" id="sysmsg" role="status"></div>
</div>
</main>
<dialog id="ask" aria-labelledby="ask-title">
<form id="ask-form">
<h2 id="ask-title"></h2>
<p id="ask-text"></p>
<input type="password" id="ask-pw" autocomplete="current-password" aria-labelledby="ask-text" required>
<div class="ask-row"><button class="btn btn-muted" id="ask-cancel" type="button">Cancel</button><button class="btn btn-red" id="ask-go" type="submit"></button></div>
</form>
</dialog>
<script nonce="__NONCE__">__JS__</script>
</body>
</html>
"""

_JS = r"""const $ = (id) => document.getElementById(id);
let authed = false, current = 'ov', status = null, logSince = 0, COMMANDS = [];
let seq = -1, seqSeen = -1, pollGen = 0, pollCtl = null, lastSig = '', pendingPaint = false;
const stale = {ov: true, main: true, linked: true, priv: true};
let isRoot = false;
const bars = {};
const discoBusy = {};
let disconMsg = null;
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}
function badge(state, text) { return el('span', 'badge s-' + state, text || state); }
async function api(path, opts) {
  const o = opts || {};
  const init = {method: o.method || 'GET', headers: {'X-Requested-With': 'XMLHttpRequest'}};
  if (o.body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(o.body); }
  if (o.signal) init.signal = o.signal;
  try {
    const r = await fetch(path, init);
    let d = {};
    try { d = await r.json(); } catch (e) { d = {}; }
    if (r.status === 401 && path !== '/api/login' && authed) { authed = false; render(); }
    return d;
  } catch (e) { return {ok: false, error: e && e.name === 'AbortError' ? 'Cancelled.' : 'Server unreachable.'}; }
}
function render() {
  const wasOpen = $('login-screen').classList.contains('open');
  $('login-screen').classList.toggle('open', !authed);
  $('app').classList.toggle('hidden', !authed);
  $('logout').classList.toggle('hidden', !authed);
  if (!authed && $('ask').open) $('ask').close('');
  if (!authed && !wasOpen) $('pw').focus();
  if (authed) poll(); else stopPoll();
}
async function login(ev) {
  ev.preventDefault();
  $('login-btn').disabled = true;
  $('login-msg').textContent = '';
  const d = await api('/api/login', {method: 'POST', body: {password: $('pw').value}});
  $('login-btn').disabled = false;
  $('pw').value = '';
  if (d.ok) { authed = true; await refreshWho(); await loadCommands(); render(); } else $('login-msg').textContent = d.error || 'Login failed.';
}
async function logout() { await api('/api/logout', {method: 'POST', body: {}}); authed = false; render(); }
function showTab(name) {
  current = name;
  document.querySelectorAll('.tab').forEach((t) => t.classList.toggle('active', t.dataset.tab === name));
  ['ov', 'main', 'linked', 'priv', 'log'].forEach((n) => $('pg-' + n).classList.toggle('hidden', n !== name));
  if (name === 'log') pollLog();
  paintTab(name);
}
function kv(label, node) {
  const r = el('div', 'row');
  r.appendChild(el('span', 'k', label));
  if (typeof node === 'string') r.appendChild(el('span', '', node)); else r.appendChild(node);
  return r;
}
function stateOf(n) {
  if (n.loaded === false) return ['err', 'not loaded in Asterisk'];
  if (!n.ok) return ['err', n.error || 'no status'];
  return ['ok', 'up'];
}
function table(cols, rows, empty, right) {
  const rt = right || [];
  if (!rows.length) return el('div', 'empty', empty);
  const wrap = el('div', 'scroll');
  const t = el('table');
  const hr = el('tr');
  cols.forEach((c, i) => hr.appendChild(el('th', rt.includes(i) ? 'r' : '', c)));
  t.appendChild(hr);
  rows.forEach((cells) => {
    const tr = el('tr');
    cells.forEach((c, i) => {
      const td = el('td', (c && c.mono ? 'mono' : '') + (rt.includes(i) ? ' r' : ''));
      if (c && c.node) td.appendChild(c.node); else td.textContent = c && c.text !== undefined ? c.text : (c === null ? '' : c);
      tr.appendChild(td);
    });
    t.appendChild(tr);
  });
  wrap.appendChild(t);
  return wrap;
}
function linkRows(n) {
  return n.links.map((l) => {
    const gw = l.gateway;
    const type = l.bridge ? l.bridge : 'AllStar node';
    const st = String(l.state || '').toUpperCase();
    return [{text: l.node, mono: true}, type, gw ? {node: el('span', '', gw.text)} : '',
            {node: badge(st === 'ESTABLISHED' ? 'connected' : st === 'CONNECTING' ? 'connecting' : 'unknown', l.state || '?')},
            l.mode_name || '-', l.direction || '-', {text: l.since || '-', mono: true},
            {node: el('span', l.keyed ? 'keyed' : '', l.keyed ? 'keyed' : '')}];
  });
}
const LINK_COLS = ['Node', 'Type', 'Tuned to', 'State', 'Mode', 'Direction', 'Connected', 'Audio'];
function byOp(op) { return COMMANDS.find((c) => String(c.op) === String(op)); }
function buildBar(node) {
  const bar = el('div', 'cmdbar');
  const sel = el('select');
  sel.setAttribute('aria-label', 'Command for node ' + node);
  const groups = {};
  COMMANDS.forEach((c) => {
    let g = groups[c.group];
    if (!g) { g = document.createElement('optgroup'); g.label = c.group; groups[c.group] = g; sel.appendChild(g); }
    const o = el('option', '', c.label);
    o.value = c.op;
    g.appendChild(o);
  });
  const tgt = el('input');
  tgt.type = 'text'; tgt.placeholder = 'Node'; tgt.maxLength = 7; tgt.autocomplete = 'off'; tgt.inputMode = 'numeric';
  tgt.setAttribute('list', 'dl-' + node);
  tgt.setAttribute('aria-label', 'Node to use');
  const dl = document.createElement('datalist');
  dl.id = 'dl-' + node;
  const txt = el('input', 'msg');
  txt.type = 'text'; txt.placeholder = 'Message'; txt.maxLength = 100; txt.autocomplete = 'off';
  txt.setAttribute('aria-label', 'Message');
  const go = el('button', 'pill go', 'Send');
  go.type = 'button';
  const res = el('span', 'cmdres');
  res.setAttribute('role', 'status');
  const sync = () => {
    const c = byOp(sel.value);
    tgt.classList.toggle('hidden', !c || c.target === 'none');
    txt.classList.toggle('hidden', !(c && c.text));
    tgt.placeholder = c && c.target === 'node0' ? 'Node, or 0 for all' : 'Node';
  };
  sel.addEventListener('change', () => { sync(); res.textContent = ''; });
  sync();
  go.addEventListener('click', async () => {
    const c = byOp(sel.value);
    if (!c) return;
    if (c.confirm && !window.confirm('Node ' + node + ': ' + c.confirm)) return;
    go.disabled = true;
    res.className = 'cmdres';
    res.textContent = 'Sending...';
    const d = await api('/api/command', {method: 'POST', body: {node: node, op: c.op, target: c.target === 'none' ? '' : tgt.value.trim(), text: c.text ? txt.value.trim() : ''}});
    go.disabled = false;
    res.className = 'cmdres ' + (d.ok ? 'ok' : 'err');
    res.textContent = d.ok ? d.message : (d.error || 'It failed.');
    if (document.activeElement && bar.contains(document.activeElement)) document.activeElement.blur();
    fetchNow();
  });
  [sel, tgt, txt, go, res, dl].forEach((x) => bar.appendChild(x));
  bar._dl = dl;
  return bar;
}
function cmdBar(n) {
  if (!bars[n.node]) bars[n.node] = buildBar(n.node);
  const bar = bars[n.node];
  const seen = {};
  const pick = [];
  n.links.forEach((l) => { if (!seen[l.node]) { seen[l.node] = 1; pick.push(l.node); } });
  const others = [];
  if (status) {
    if (status.main) others.push(status.main.node);
    status.private.forEach((p) => others.push(p.node));
  }
  others.forEach((x) => { if (x !== n.node && !seen[x]) { seen[x] = 1; pick.push(x); } });
  bar._dl.textContent = '';
  pick.forEach((x) => { const o = document.createElement('option'); o.value = x; bar._dl.appendChild(o); });
  return bar;
}
function nodeCard(n, title) {
  const card = el('div', 'card');
  const h = el('h2');
  h.appendChild(el('span', '', title + ' ' + n.node));
  const st = stateOf(n);
  h.appendChild(badge(st[0], st[1]));
  if (n.txkeyed) h.appendChild(badge('warn', 'transmitting'));
  if (n.rxkeyed) h.appendChild(badge('ok', 'receiving'));
  card.appendChild(h);
  if (n.bridge) card.appendChild(kv('Bridge', n.bridge));
  if (n.gateway) {
    const g = n.gateway;
    const box = el('span');
    box.appendChild(badge(g.state, g.state));
    box.appendChild(el('span', '', ' ' + g.text + (g.detail ? ' (' + g.detail + ')' : '')));
    card.appendChild(kv('Gateway', box));
  }
  if (n.ok && COMMANDS.length) card.appendChild(kv('Command', cmdBar(n)));
  card.appendChild(table(LINK_COLS, linkRows(n), 'No links.'));
  const oth = othersBox(n);
  if (oth) card.appendChild(oth);
  return card;
}
async function disconNode(node) {
  if (discoBusy[node]) return;
  discoBusy[node] = true;
  if (status) renderOv(status);
  const d = await api('/api/node-discon', {method: 'POST', body: {node: node}});
  delete discoBusy[node];
  disconMsg = {text: d.ok ? d.message : (d.error || 'It failed.'), cls: d.ok ? 'ok' : 'err', at: Date.now()};
  if (current !== 'ov') { const sm = $('sysmsg'); sm.className = 'sysmsg ' + disconMsg.cls; sm.textContent = disconMsg.text; }
  if (status) renderOv(status);
  fetchNow();
}
function disconCell(n) {
  if (!n.ok || n.loaded === false) return '';
  const b = el('button', 'btn btn-muted discon', n.role === 'main' ? 'Disconnect All' : 'Disconnect');
  b.type = 'button';
  b.disabled = !!discoBusy[n.node];
  b.setAttribute('aria-label', (n.role === 'main' ? 'Disconnect everything: node ' : 'Disconnect node ') + n.node);
  b.addEventListener('click', () => disconNode(n.node));
  return {node: b};
}
function othersBox(n) {
  const list = n.others || [];
  if (!list.length) return null;
  const d = el('details', 'others');
  d.appendChild(el('summary', '', 'Other nodes on the links (' + list.length + ')'));
  d.appendChild(el('div', 'others-list mono', list.join(', ')));
  return d;
}
function linkedCell(n) {
  const direct = n.links.map((l) => l.node);
  return direct.length ? direct.length + ': ' + direct.join(', ') : 'none';
}
function primaryLink(n, privNodes) {
  const up = n.links.filter((l) => String(l.state || '').toUpperCase() === 'ESTABLISHED');
  const outside = up.filter((l) => privNodes.indexOf(l.node) === -1);
  const l = outside[0] || up[0];
  return l ? l.node : '';
}
function nodeSummary(n, privNodes) {
  const st = stateOf(n);
  const down = st[0] !== 'ok';
  const cells = [{text: n.node, mono: true}, n.role === 'main' ? 'Main node' : (n.bridge || 'Private node'),
                 {node: badge(st[0], down ? 'down: ' + st[1] : 'up')},
                 linkedCell(n)];
  const note = [];
  if (n.phone) note.push(n.phone);
  if (n.gateway && n.gateway.state === 'connected' && (n.kind !== 'dvswitch' || n.links.length)) note.push(n.gateway.text);
  const pl = primaryLink(n, privNodes);
  if (pl) note.push('primary link ' + pl);
  cells.push(note.join('; ') || '-');
  cells.push(disconCell(n));
  return cells;
}
function renderOv(d) {
  const root = $('pg-ov');
  root.textContent = '';
  const nodes = (d.main ? [d.main] : []).concat(d.private);
  const up = nodes.filter((n) => n.ok && n.loaded !== false).length;
  const links = nodes.reduce((a, n) => a + n.links.length, 0);
  const gws = Object.keys(d.gateways || {});
  const gwOn = gws.filter((k) => d.gateways[k].state === 'connected').length;
  const reg = d.main && d.main.registration ? d.main.registration.state : 'unknown';
  const c1 = el('div', 'card');
  const h = el('h2');
  h.appendChild(el('span', '', 'Status'));
  h.appendChild(badge(d.ami.ok ? 'ok' : 'err', d.ami.ok ? 'Asterisk connected' : 'No Asterisk'));
  c1.appendChild(h);
  const sum = el('div', 'sum');
  [[up + ' of ' + nodes.length, 'Nodes up', up > 0], [String(links), 'Links on the nodes', links > 0],
   [gwOn + ' of ' + gws.length, 'Gateways tuned', gwOn > 0], [reg, 'ASL3 registration', /^registered$/i.test(reg)]].forEach((x) => {
    const b = el('div', 'box' + (x[2] ? ' lit' : ''));
    b.appendChild(el('div', 'n', x[0]));
    b.appendChild(el('div', 't', x[1]));
    sum.appendChild(b);
  });
  c1.appendChild(sum);
  root.appendChild(c1);
  const c2 = el('div', 'card');
  c2.appendChild(el('h2', '', 'Nodes'));
  const tbl = table(['Node', 'What', 'State', 'Linked to', 'Notes', 'DisCon'], nodes.map((n) => nodeSummary(n, d.private.map((p) => p.node))), 'No nodes were found in rpt.conf.', [5]);
  const tb = tbl.querySelector('table');
  if (tb) tb.classList.add('nodes-tbl');
  const trs = tbl.querySelectorAll('tr');
  nodes.forEach((n, i) => {
    if (!trs[i + 1] || !n.ok || n.loaded === false) return;
    trs[i + 1].classList.add('lit');
    if (n.txkeyed || n.rxkeyed) trs[i + 1].classList.add('hot');
  });
  c2.appendChild(tbl);
  if (disconMsg && Date.now() - disconMsg.at < 15000) c2.appendChild(el('div', 'sysmsg ' + disconMsg.cls, disconMsg.text));
  root.appendChild(c2);
  const c3 = el('div', 'card');
  c3.appendChild(el('h2', '', 'Links'));
  const row = el('div', 'ql-row');
  (d.links || []).forEach((l) => {
    const a = el('a', 'ql', l.label);
    a.href = l.scheme + '://' + location.hostname + (l.port === 80 ? '' : ':' + l.port) + l.path;
    a.target = '_blank';
    a.rel = 'noopener';
    row.appendChild(a);
  });
  if (!row.children.length) row.appendChild(el('span', 'empty', 'No other tool pages are answering on this node.'));
  c3.appendChild(row);
  root.appendChild(c3);
}
function renderMain(d) {
  const root = $('pg-main');
  root.textContent = '';
  if (!d.main) { root.appendChild(el('div', 'banner warn', 'No node was found in rpt.conf.')); return; }
  const n = d.main;
  const card = nodeCard(n, 'Node');
  const reg = n.registration;
  const rbox = el('span');
  if (!reg) rbox.appendChild(badge('unknown', 'unknown'));
  else {
    const ok = /^registered$/i.test(reg.state);
    rbox.appendChild(badge(ok ? 'registered' : (reg.state === 'not listed' ? 'unknown' : 'warn'), reg.state));
    if (reg.host && reg.host !== '(null)') rbox.appendChild(el('span', 'mono', ' ' + reg.host));
    if (reg.perceived && !/^</.test(reg.perceived)) rbox.appendChild(el('span', 'mono', ' seen as ' + reg.perceived));
    if (reg.refresh) rbox.appendChild(el('span', '', ' refresh ' + reg.refresh + ' s'));
  }
  card.insertBefore(kv('ASL3 registration', rbox), card.children[1]);
  root.appendChild(card);
  const gws = Object.keys(d.gateways || {});
  if (gws.length) {
    const c2 = el('div', 'card');
    c2.appendChild(el('h2', '', 'Gateways'));
    c2.appendChild(gatewayTable(d));
    root.appendChild(c2);
  }
}
const GW_NAMES = {dvswitch: 'DVSwitch', m17: 'M17', svx: 'SvxLink'};
function gatewayTable(d) {
  const rows = Object.keys(d.gateways).map((k) => {
    const g = d.gateways[k];
    return [GW_NAMES[k] || k, {node: badge(g.state, g.state)}, g.text, g.detail || '', g.source || ''];
  });
  return table(['Gateway', 'State', 'Tuned to', 'Detail', 'Source'], rows, 'No gateways.');
}
function renderLinked(d) {
  const root = $('pg-linked');
  root.textContent = '';
  if (!d.main) { root.appendChild(el('div', 'banner warn', 'No node was found in rpt.conf.')); return; }
  const n = d.main;
  const card = el('div', 'card');
  const h = el('h2');
  h.appendChild(el('span', '', 'Linked Nodes from node ' + n.node));
  const st = stateOf(n);
  h.appendChild(badge(st[0], st[1]));
  card.appendChild(h);
  if (!n.ok && n.error) card.appendChild(el('div', 'banner warn', n.error));
  const privNodes = (d.private || []).map((p) => p.node);
  const rows = linkRows(n).map((r, i) => {
    const l = n.links[i];
    const local = privNodes.indexOf(l.node) !== -1;
    r[0] = {text: l.node + (local ? ' (local)' : ''), mono: true};
    return r;
  });
  card.appendChild(table(LINK_COLS, rows, 'No links.'));
  root.appendChild(card);
  const others = n.others || [];
  const c2 = el('div', 'card');
  const h2 = el('h2');
  h2.appendChild(el('span', '', 'Other nodes on the links (' + others.length + ')'));
  c2.appendChild(h2);
  if (others.length) c2.appendChild(el('div', 'others-list full mono', others.join(', ')));
  else c2.appendChild(el('div', 'empty', 'No other nodes are linked beyond the direct links.'));
  root.appendChild(c2);
}
function renderPriv(d) {
  const root = $('pg-priv');
  root.textContent = '';
  if (!d.private.length) { root.appendChild(el('div', 'banner warn', 'No private nodes (1000 to 1999) in rpt.conf.')); return; }
  d.private.forEach((n) => root.appendChild(nodeCard(n, 'Private node')));
}
function renderBanner(d) {
  const b = $('status-banner');
  b.textContent = '';
  let cls = 'ok', text = 'Connected to Asterisk (' + d.ami.banner + '), refreshed every ' + d.poll_sec + ' s.';
  if (!d.plan.ok) { cls = 'err'; text = d.plan.error; }
  else if (!d.ami.ok) { cls = 'err'; text = 'No link state from Asterisk: ' + d.ami.error; }
  else if (d.ami.age !== null && d.ami.age > d.poll_sec * 4 + 10) { cls = 'warn'; text = 'The link state is ' + Math.round(d.ami.age) + ' s old.'; }
  b.appendChild(el('div', 'banner ' + cls, text));
}
const RENDERERS = {ov: renderOv, main: renderMain, linked: renderLinked, priv: renderPriv};
function paintTab(name) {
  if (!status || !stale[name] || !RENDERERS[name]) return;
  stale[name] = false;
  RENDERERS[name](status);
}
function paintAll() {
  Object.keys(stale).forEach((k) => { stale[k] = true; });
  paintTab(current);
}
function isBusy() {
  return !!(document.activeElement && document.activeElement.closest && document.activeElement.closest('.cmdbar'));
}
function renderAll(d) {
  status = d;
  $('hdr-node').textContent = d.main ? 'Node ' + d.main.node : '';
  renderBanner(d);
  const sig = JSON.stringify(Object.assign({}, d, {seq: 0, ami: Object.assign({}, d.ami, {age: 0})}));
  if (sig === lastSig && !pendingPaint) return;
  lastSig = sig;
  if (isBusy()) { pendingPaint = true; return; }
  pendingPaint = false;
  paintAll();
}
function takeStatus(d) {
  if (typeof d.seq === 'number') { if (d.seq < seqSeen) return; seqSeen = d.seq; seq = d.seq; }
  if (d.unchanged) {
    if (status && status.ami) { status.ami.age = d.age; renderBanner(status); }
    return;
  }
  renderAll(d);
}
function stopPoll() {
  pollGen++;
  if (pollCtl) pollCtl.abort();
  pollCtl = null;
}
function pause(ms) { return new Promise((r) => setTimeout(r, ms)); }
async function pollLoop(gen) {
  let first = true;
  while (authed && gen === pollGen && document.visibilityState !== 'hidden') {
    const ctl = new AbortController();
    pollCtl = ctl;
    const d = await api('/api/status?since=' + (first ? -1 : seq), {signal: ctl.signal});
    first = false;
    if (gen !== pollGen) return;
    if (d && d.ok !== false && (d.ami || d.unchanged)) { takeStatus(d); continue; }
    if (d && d.error === 'Server unreachable.') {
      $('status-banner').textContent = '';
      $('status-banner').appendChild(el('div', 'banner err', 'Node Monitor is not answering. Retrying every few seconds.'));
    }
    await pause(3000);
  }
}
function poll() {
  if (!authed) return;
  stopPoll();
  seqSeen = -1;
  pollLoop(pollGen);
}
async function fetchNow() {
  const d = await api('/api/status?since=-1');
  if (d && d.ok !== false && d.ami) takeStatus(d);
}
async function logCopy() {
  const msg = $('log-copy-msg');
  const lines = Array.from($('logbox').children).map((n) => n.textContent).slice(-200);
  if (!lines.length) { msg.textContent = 'The log is empty.'; return; }
  const count = lines.length + (lines.length === 1 ? ' line' : ' lines');
  const text = '== Node Monitor __VERSION__ · ' + location.hostname + ' · last ' + count + ' · copied ' + new Date().toLocaleString() + ' ==\n' + lines.join('\n') + '\n';
  let ok = false;
  try {
    if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); ok = true; }
  } catch (e) { ok = false; }
  if (!ok) {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0';
    document.body.appendChild(ta);
    ta.select();
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    ta.remove();
  }
  msg.textContent = ok ? 'Copied ' + count + '.' : 'Could not copy: the browser blocked the clipboard.';
}
async function pollLog() {
  const d = await api('/api/log?since=' + logSince);
  if (!d || !d.lines) return;
  const box = $('logbox');
  d.lines.forEach((x) => {
    logSince = Math.max(logSince, x.id);
    const line = el('div', 'l-' + (x.level || 'info'), x.ts + '  ' + x.msg);
    box.appendChild(line);
  });
  while (box.children.length > 400) box.removeChild(box.firstChild);
  if (d.lines.length) box.scrollTop = box.scrollHeight;
}
document.querySelectorAll('.tab').forEach((t) => t.addEventListener('click', () => showTab(t.dataset.tab)));
$('login-form').addEventListener('submit', login);
$('logout').addEventListener('click', logout);
$('log-copy').addEventListener('click', logCopy);
$('sys-disc').addEventListener('click', () => sysAction('disc'));
$('sys-reboot').addEventListener('click', () => sysAction('reboot'));
$('sys-shutdown').addEventListener('click', () => sysAction('shutdown'));
$('ask-form').addEventListener('submit', (ev) => { ev.preventDefault(); $('ask').close('go'); });
$('ask-cancel').addEventListener('click', () => $('ask').close(''));
document.addEventListener('visibilitychange', () => { if (document.visibilityState !== 'hidden') poll(); else stopPoll(); });
document.addEventListener('focusout', () => setTimeout(() => { if (pendingPaint && !isBusy()) { pendingPaint = false; paintAll(); } }, 0));
setInterval(() => {
  if (!authed || document.visibilityState === 'hidden') return;
  if (current === 'log') pollLog();
  if (disconMsg && Date.now() - disconMsg.at >= 15000) { disconMsg = null; stale.ov = true; paintTab(current); }
}, 2000);
function askPassword(kind) {
  const box = $('ask');
  if (box.open) return Promise.resolve('');
  if (box.onclose) box.onclose();
  const what = kind === 'reboot' ? 'reboot' : 'shut down';
  $('ask-title').textContent = kind === 'reboot' ? 'Reboot the system?' : 'Shut down the system?';
  $('ask-text').textContent = 'Type the root password to ' + what + ' the node.';
  $('ask-go').textContent = kind === 'reboot' ? 'Reboot' : 'Shut down';
  $('ask-pw').value = '';
  box.returnValue = '';
  return new Promise((done) => {
    box.onclose = () => {
      if (box.open) return;
      box.onclose = null;
      const pw = box.returnValue === 'go' ? $('ask-pw').value : '';
      $('ask-pw').value = '';
      done(pw);
    };
    box.showModal();
    $('ask-pw').focus();
  });
}
async function sysAction(kind) {
  const node = status && status.main ? status.main.node : '';
  if (kind === 'disc') { disconNode(node); return; }
  const path = {reboot: '/api/system/reboot', shutdown: '/api/system/shutdown'};
  const pw = await askPassword(kind);
  if (!pw) return;
  const msg = $('sysmsg');
  ['sys-disc', 'sys-reboot', 'sys-shutdown'].forEach((id) => { $(id).disabled = true; });
  msg.className = 'sysmsg';
  msg.textContent = 'Sending...';
  const d = await api(path[kind], {method: 'POST', body: {password: pw}});
  ['sys-disc', 'sys-reboot', 'sys-shutdown'].forEach((id) => { $(id).disabled = false; });
  msg.className = 'sysmsg ' + (d.ok ? 'ok' : 'err');
  msg.textContent = d.ok ? d.message : (d.error || 'It failed.');
}
async function refreshWho() {
  const w = await api('/api/whoami');
  isRoot = !!w.root;
  $('sys-reboot').classList.toggle('hidden', !isRoot);
  $('sys-shutdown').classList.toggle('hidden', !isRoot);
}
async function loadCommands() {
  const d = await api('/api/commands');
  COMMANDS = d.commands || [];
}
(async () => {
  const d = await api('/api/whoami');
  authed = !!d.authed;
  if (authed) { await refreshWho(); await loadCommands(); }
  render();
})();
"""


_page_cache = {}


def _csp(nonce):
    return ("default-src 'self'; script-src 'self' 'nonce-" + nonce + "'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; font-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'none'; object-src 'none'; form-action 'self'")


def render_page(nonce, packed):
    html = _page_cache.get("html")
    if html is None:
        html = _HTML_TEMPLATE
        for key, val in (("__FONTS__", _FONTS), ("__CSS__", _CSS), ("__JS__", _JS), ("__VERSION__", VERSION)):
            html = html.replace(key, val)
        html = login_focus_inject(login_ui_inject(html, "pw", "__NONCE__"), "pw", "__NONCE__")
        _page_cache["html"] = html
    body = html.replace("__NONCE__", nonce).encode("utf-8")
    return gzip.compress(body, 4, mtime=0) if packed else body


def _status_view(authed):
    seq = HUB.seq
    return dict(build_status(authed), ok=True, seq=seq)


@with_work_ms
class Handler(BaseHTTPRequestHandler):
    server_version = "nodemon/" + VERSION
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 60
    disable_nagle_algorithm = True

    def log_message(self, fmt, *args):
        pass

    def _peer(self):
        return self.client_address[0] if self.client_address else "?"

    def _proxied(self):
        return bool(self.headers is not None and any(h in self.headers for h in _PROXY_HEADERS))

    def _from_trusted_proxy(self):
        peer = _parse_ip(self._peer())
        return bool(peer is not None and any(peer in net for net in _cfg_get("trusted_proxies")))

    def _ip(self):
        if self._proxied() and self._from_trusted_proxy():
            fwd = (self.headers.get("CF-Connecting-IP") or self.headers.get("X-Real-IP")
                   or self.headers.get("X-Forwarded-For", "").split(",")[-1]).strip()
            ip = _parse_ip(fwd)
            return str(ip) if ip is not None else "proxied"
        ip = _parse_ip(self._peer())
        return str(ip) if ip is not None else self._peer()

    def _session_ip(self):
        return self._ip() if _cfg_get("session_bind_ip") else None

    def _wan(self):
        return self._proxied() or not _is_lan(self._peer())

    def _wan_refused(self):
        if _cfg_get("allow_wan") or not self._wan():
            return False
        self.close_connection = True
        self._json(403, {"ok": False, "error": "Node Monitor is not open to the internet (allow_wan is off)."})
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
        bind = self._session_ip()
        for token in tokens or [""]:
            if _check_session(token, bind):
                self._good_token = token
                if not getattr(_sess_local, "renew", 0) and len(tokens) > 1:
                    _sess_local.renew = _SESS_POLICY["idle"]
                return True
        ip = self._ip()
        if sess_refused_note(_refused_seen, ip, len(tokens), time.time()):
            log_event(f"Auth: refused {len(tokens)} session cookie(s) from {ip} (expired, logged out, or from "
                      f"before a password change)", "warn")
        return False

    def _cookie(self, token, max_age, clear=False):
        secure = _secure_cookies()
        return sess_cookies_set(_SESSION_COOKIE_NAME, token, max_age, secure,
                                clear or (secure and not self._wan()))

    def _head(self, code, ctype, headers):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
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
                return params.strip().replace(" ", "") not in ("q=0", "q=0.0", "q=0.00", "q=0.000")
        return False

    def _send(self, code, body, ctype, headers=None):
        headers = dict(headers or {})
        if ctype.startswith("application/json") and len(body) >= GZIP_MIN_BYTES and self._accepts_gzip():
            body = gzip.compress(body, 5, mtime=0)
            headers["Content-Encoding"] = "gzip"
            headers["Vary"] = "Accept-Encoding"
        self._head(code, ctype, dict(headers, **{"Content-Length": str(len(body))}))
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_page(self):
        nonce = secrets.token_urlsafe(18)
        packed = self._accepts_gzip()
        body = render_page(nonce, packed)
        headers = {"Content-Length": str(len(body)), "Vary": "Accept-Encoding",
                   "Content-Security-Policy": _csp(nonce)}
        if packed:
            headers["Content-Encoding"] = "gzip"
        self._head(200, "text/html; charset=utf-8", headers)
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code, obj, headers=None):
        if isinstance(obj, dict) and obj.get("error") and "message" not in obj:
            obj = dict(obj, message=obj["error"])
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json", headers)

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

    def _reauth(self, body, ip):
        wan = self._wan()
        wait = _auth_lockout_remaining(ip, wan)
        if wait > 0:
            self._json(429, {"ok": False, "error": f"Too many attempts. Try again in {int(wait) + 1} s."})
            return False
        if _verify_root_password(str(body.get("password", ""))):
            _record_auth_success(ip)
            return True
        _record_auth_failure(ip, wan)
        log_event(f"Failed root password for a power action from {ip}", "warn")
        self._json(403, {"ok": False, "error": "Wrong root password."})
        return False

    def _client_gone(self):
        sock = self.connection
        try:
            if not select.select([sock], [], [], 0)[0]:
                return False
            old = sock.gettimeout()
            sock.settimeout(0.2)
            try:
                return sock.recv(1) == b""
            finally:
                sock.settimeout(old)
        except (socket.timeout, ssl.SSLWantReadError):
            return False
        except (OSError, ValueError):
            return True

    def _long_status(self, since):
        MON.hold()
        try:
            end = time.monotonic() + LONGPOLL_SEC
            cur = HUB.seq
            while since == cur and time.monotonic() < end and not self._client_gone():
                cur = HUB.wait(since, 1.0)
            if since == cur:
                snap = MON.state()
                return {"ok": True, "unchanged": True, "seq": cur,
                        "age": (time.time() - snap["at"]) if snap["at"] else None}
            return _status_view(True)
        finally:
            MON.release()

    def do_HEAD(self):
        self.do_GET()

    def _fail(self, exc):
        import traceback
        if isinstance(exc, PAGE_CLOSED):
            self.close_connection = True
            return
        frame = traceback.extract_tb(exc.__traceback__)[-1] if exc.__traceback__ else None
        where = "%s:%s" % (os.path.basename(frame.filename), frame.lineno) if frame else "?"
        log_event("Request %s %s failed: %s: %s (%s)" % (self.command, self.path, type(exc).__name__, exc, where), "err")
        try:
            self.close_connection = True
            self._json(500, {"ok": False, "error": "Node Monitor hit an internal error. The log has details."})
        except OSError:
            pass

    def do_GET(self):
        try:
            self._do_get()
        except Exception as exc:
            self._fail(exc)

    def _do_get(self):
        if self._wan_refused():
            return
        path = urllib.parse.urlsplit(self.path).path
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        authed = self._authed()
        if path not in _OPEN_GET_PATHS and not authed:
            self._json(401, {"ok": False, "error": "Log in first."})
            return
        try:
            if path in ("/", "/index.html"):
                self._send_page()
            elif path == "/api/health":
                self._json(200, {"ok": True, "version": VERSION} if authed else {"ok": True})
            elif path == "/api/whoami":
                if authed:
                    self._json(200, {"ok": True, "authed": True, "version": VERSION,
                                     "backend": _root_backend_available(), "root": os.geteuid() == 0})
                else:
                    self._json(200, {"ok": True, "authed": False})
            elif path == "/api/commands":
                self._json(200, {"ok": True, "commands": list(COMMANDS)})
            elif path == "/api/status":
                if "since" in query:
                    try:
                        since = int(query["since"][0])
                    except ValueError:
                        since = -1
                    self._json(200, self._long_status(since))
                else:
                    self._json(200, _status_view(authed))
            elif path == "/api/log/download":
                with _log_lock:
                    mem = "\n".join(x["ts"] + "  [" + x["level"] + "] " + x["msg"] for x in _log)
                name, data = log_collect("nodemon", "Node Monitor " + VERSION,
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

    def do_POST(self):
        try:
            self._do_post()
        except Exception as exc:
            self._fail(exc)

    def _do_post(self):
        if self._wan_refused():
            return
        path = urllib.parse.urlsplit(self.path).path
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
            wait = _auth_lockout_remaining(ip, wan)
            if wait > 0:
                self._json(429, {"ok": False, "error": f"Too many attempts. Try again in {int(wait) + 1} s."})
                return
            where = " (internet)" if wan else ""
            if _verify_root_password(str(body.get("password", ""))):
                _record_auth_success(ip)
                token, age = _issue_session(self._session_ip() or "")
                log_event(f"Login from {ip}{where}", "warn" if wan else "ok")
                self._json(200, {"ok": True}, {"Set-Cookie": self._cookie(token, age)})
            else:
                _record_auth_failure(ip, wan)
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
        if path == "/api/wake":
            MON.touch()
            self._json(200, {"ok": True})
            return
        if path == "/api/command":
            reply = run_command(body, ip)
            if reply.get("ok"):
                MON.kick_later()
            self._json(200, reply)
            return
        if path == "/api/node-discon":
            reply = node_discon(body.get("node"), ip)
            MON.kick_later()
            self._json(200, reply)
            return
        if path in ("/api/system/reboot", "/api/system/shutdown"):
            what = path.rsplit("/", 1)[1]
            if os.geteuid() == 0 and not self._reauth(body, ip):
                return
            self._json(200, system_power(what, ip))
            return
        self._json(404, {"ok": False, "error": "Not found."})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32
    max_threads = 32

    def __init__(self, *args, **kwargs):
        self._slots = threading.BoundedSemaphore(self.max_threads)
        super().__init__(*args, **kwargs)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            log_event(f"Refused connection from {client_address[0]}: too many open connections", "warn")
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, PAGE_CLOSED + (socket.timeout,)):
            return
        who = client_address[0] if client_address else "?"
        plain = tls_refusal_text(exc)
        if plain:
            log_event(f"{who} {plain}", "info")
            return
        log_event(f"Request error from {who}: {exc}", "warn")


def _watchdog_loop(port):
    if not os.environ.get("NOTIFY_SOCKET"):
        return
    try:
        interval_usec = int(os.environ.get("WATCHDOG_USEC", "0"))
    except ValueError:
        interval_usec = 0
    period = (interval_usec / 1e6 / 2.0) if interval_usec > 0 else 30.0
    period = max(5.0, min(period, 300.0))
    while True:
        try:
            if _http_responsive(port, _tls_on(), _health_host()):
                _sd_notify("WATCHDOG=1")
        except Exception:
            pass
        time.sleep(period)


def _transport_error():
    if _tls_on():
        return None
    if _cfg_get("https") and _cfg_get("bind_addr") in ("127.0.0.1", "::1"):
        return None
    if _cfg_get("https"):
        return ("https = on but bind_addr is not 127.0.0.1: a TLS proxy must be the only way in. "
                "Set bind_addr = 127.0.0.1 or configure cert_file and key_file.")
    return ("TLS is required: set cert_file and key_file in nodemon.conf, or set https = on with "
            "bind_addr = 127.0.0.1 behind a TLS proxy. Not starting.")


def run_server():
    load_config()
    err = _transport_error()
    if err:
        log_event(err, "err")
        return EXIT_NO_TLS
    port = _cfg_get("port")
    try:
        httpd = Server((_cfg_get("bind_addr"), port), Handler)
    except OSError as exc:
        log_event(f"Cannot listen on port {port}: {exc}", "err")
        return 1
    if _tls_on():
        try:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            ctx.load_cert_chain(_cfg_get("cert_file"), _cfg_get("key_file"))
            httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True, do_handshake_on_connect=False)
        except (OSError, ssl.SSLError) as exc:
            log_event(f"TLS setup failed, not starting: {exc}", "err")
            httpd.server_close()
            return 1
    threading.Thread(target=MON.loop, name="ami-poll", daemon=True).start()
    threading.Thread(target=_warm_loop, name="warm", daemon=True).start()
    threading.Thread(target=_watchdog_loop, args=(port,), name="watchdog", daemon=True).start()
    scheme = "https" if _tls_on() else "http"
    tool_announce("nodemon", port, scheme, VERSION)
    log_event(f"{APP_NAME} v{VERSION} on {scheme} {_cfg_get('bind_addr')}:{port}", "ok")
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
        httpd.server_close()
    return 0


def service_content(run_path):
    return f"""[Unit]
Description=Node Monitor: link and registration status for the ASL node
After=network.target asterisk.service

[Service]
Type=notify
NotifyAccess=main
ExecStart=/usr/bin/python3 {_LAUNCHER_PATH} {run_path}
Restart=always
RestartSec=3s
RestartPreventExitStatus=78
TimeoutStartSec=60
WatchdogSec=60s
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
"""


def _ensure_tls():
    auto = (os.path.join(CONFIG_DIR, "tls", "nodemon.crt"), os.path.join(CONFIG_DIR, "tls", "nodemon.key"))
    if _cfg_get("https") or (_tls_on() and (_cfg_get("cert_file"), _cfg_get("key_file")) != auto):
        return
    node = tls_node_dir(NODE_TLS_DIR, (TALKER_TLS_DIR,), "nodemon", lambda msg, level="info": print("  [i] " + msg))
    if node:
        save_config(dict(_config, cert_file=os.path.join(node, "cert.pem"), key_file=os.path.join(node, "key.pem")))
        load_config()
        print(f"  [+] Node Monitor uses the node's HTTPS certificate in {node}")
        return
    if _tls_on():
        return
    tls_dir = os.path.join(CONFIG_DIR, "tls")
    os.makedirs(tls_dir, mode=0o700, exist_ok=True)
    cert = os.path.join(tls_dir, "nodemon.crt")
    key = os.path.join(tls_dir, "nodemon.key")
    host = socket.gethostname() or "localhost"
    san = f"subjectAltName=DNS:{host},DNS:localhost,IP:127.0.0.1"
    r = subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650",
                        "-keyout", key, "-out", cert, "-subj", "/CN=" + host, "-addext", san],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise SystemExit("Could not create a TLS certificate with openssl: " + (r.stderr or r.stdout).strip())
    os.chmod(key, 0o600)
    os.chmod(cert, 0o644)
    save_config(dict(_config, cert_file=cert, key_file=key))
    load_config()
    print(f"  [+] Created a self-signed TLS certificate in {tls_dir} (replace it with a CA-signed one if you have one)")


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
    load_config()
    if not os.path.exists(CONFIG_PATH):
        save_config(dict(_config))
        print(f"  [+] Wrote {CONFIG_PATH}")
    _ensure_tls()
    err = _transport_error()
    if err:
        print("Error: " + err)
        sys.exit(1)
    _atomic_write(SYSTEMD_SERVICE_PATH, service_content(INSTALL_BIN_PATH), 0o644)
    print(f"  [+] Wrote {SYSTEMD_SERVICE_PATH}")
    try:
        mark, msg = _nm_open_firewall_port(_cfg_get("port"))
    except (OSError, subprocess.TimeoutExpired) as exc:
        mark, msg = "!", f"could not open the firewall port: {exc}"
    print(f"  [{mark}] {msg}")
    for args in (("daemon-reload",), ("enable", SERVICE_NAME)):
        r = _systemctl(*args)
        if r.returncode != 0:
            print(f"  [!] systemctl {' '.join(args)} failed: {(r.stderr or r.stdout).strip()}")
    r = _systemctl("restart", SERVICE_NAME)
    if r.returncode != 0:
        print(f"  [!] systemctl restart failed: {(r.stderr or r.stdout).strip()}")
        print(f"      The previous version (if any) is still in {INSTALL_DIR}")
        sys.exit(1)
    print(f"  [+] {SERVICE_NAME} enabled and started")
    for name in os.listdir(INSTALL_DIR):
        old = os.path.join(INSTALL_DIR, name)
        if old != dest and name.endswith(".py") and os.path.isfile(old) and not os.path.islink(old):
            os.remove(old)
            print(f"  [-] Removed the previous version {old}")
    print(f"Open https://<node-address>:{_cfg_get('port')} and log in with the root password.")


def uninstall_service():
    if os.geteuid() != 0:
        print("Error: uninstalling needs root. Run with sudo.")
        sys.exit(1)
    print(f"Removing {APP_NAME}...")
    load_config()
    _systemctl("disable", "--now", SERVICE_NAME)
    for p in (SYSTEMD_SERVICE_PATH, INSTALL_BIN_PATH):
        if os.path.lexists(p):
            os.remove(p)
            print(f"  [-] Removed {p}")
    _systemctl("daemon-reload")
    if os.path.isdir(INSTALL_DIR):
        shutil.rmtree(INSTALL_DIR, ignore_errors=True)
        print(f"  [-] Removed {INSTALL_DIR}")
    _remove_launcher_if_unused()
    print(f"  Settings kept in {CONFIG_PATH}")
    try:
        mark, msg = _nm_close_firewall_port(_cfg_get("port"))
    except (OSError, subprocess.TimeoutExpired) as exc:
        mark, msg = "!", f"could not close the firewall port: {exc}"
    print(f"  [{mark}] {msg}")


def main():
    parser = argparse.ArgumentParser(description=f"{APP_NAME} v{VERSION}: link and registration status for an ASL node")
    parser.add_argument("--install", action="store_true", help="Install as a systemd service & start")
    parser.add_argument("--uninstall", action="store_true", help="Stop & remove the systemd service")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION} ({DATE_STR})")
    args = parser.parse_args()
    if args.install:
        install_service()
        return 0
    if args.uninstall:
        uninstall_service()
        return 0
    return run_server()
def _nm_ami_credentials(conf_path, user="", secret=""):
    if user and secret:
        return user, secret
    try:
        with open(conf_path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return "", ""
    cands = [s for s in _ami_sections(text) if s["name"].lower() != "general" and s["secret"]]
    if not cands:
        return "", ""
    pick = next((s for s in cands if {t.strip() for t in s["write"].split(",")} & {"all", "system"}), None)
    if pick is None:
        pick = cands[0]
        if conf_path not in _ami_pick_logged:
            _ami_pick_logged.add(conf_path)
            log_event(f"AMI: no account in {conf_path} has write rights; using {pick['name']}, Asterisk may refuse commands", "warn")
    return pick["name"], pick["secret"]


def _nm_open_firewall_port(port, proto="tcp"):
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
        allow = r"^%d/%s(\s+\(v6\))?\s+ALLOW" % (port, proto)
        status = subprocess.run(["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout
        if "Default: allow (incoming)" in status or re.search(allow, status, re.M):
            return "=", "%s is already open in ufw" % spec
        subprocess.run(["ufw", "allow", spec], capture_output=True, text=True, timeout=10)
        status = subprocess.run(["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout
        if re.search(allow, status, re.M):
            return "+", "opened %s in ufw" % spec
        return "!", "could not open %s in ufw" % spec
    return "=", "no active firewall (ufw or firewalld), so %s is not blocked" % spec


def _nm_close_firewall_port(port, proto="tcp"):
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
        allow = r"^%d/%s(\s+\(v6\))?\s+ALLOW" % (port, proto)
        status = subprocess.run(["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout
        if not re.search(allow, status, re.M):
            return "=", "%s was not open in ufw" % spec
        status = ""
        for _ in range(4):
            subprocess.run(["ufw", "--force", "delete", "allow", spec], capture_output=True, text=True, timeout=10)
            status = subprocess.run(["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout
            if not re.search(allow, status, re.M):
                break
        if re.search(allow, status, re.M):
            return "!", "could not close %s in ufw" % spec
        if "Default: allow (incoming)" in status:
            return "!", "closed %s in ufw, but ufw's default allows incoming traffic, so it stays reachable" % spec
        return "-", "closed %s in ufw" % spec
    return "=", "no active firewall (ufw or firewalld), so there is no %s rule to close" % spec


if __name__ == "__main__":
    sys.exit(main())
