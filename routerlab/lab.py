#!/usr/bin/env python3
import hashlib
import http.server
import json
import os
import re
import shutil
import signal
import socket
import socketserver
import subprocess
import sys
import threading
import time

BASE = "/tmp/rfl"
ROOT = BASE + "/rootfs"
STATE = BASE + "/state.json"
CTL_SOCK = BASE + "/ctl.sock"
NS_PC, NS_RT, NS_ISP = "rfl-pc", "rfl-rt", "rfl-isp"
ROUTER_PW = "goodpass"
REBOOT_S = float(os.environ.get("LAB_REBOOT_S", "8"))
FLASH_S = float(os.environ.get("LAB_FLASH_S", "25"))
MTD = [("u-boot", 0x40000), ("u-boot-env", 0x10000), ("firmware", 0xF90000), ("kernel", 0x1E0000),
       ("rootfs", 0xDB0000), ("art", 0x10000)]
BUSYBOX_APPLETS = ("sh ash cat grep ls echo sha256sum tar gzip sleep rm mkdir printf head dd wc kill test [ cp mv "
                   "touch date sync true false tr cut sed awk").split()
LOCK = threading.RLock()


def sh(cmd, check=True, ns=None, quiet=False):
    if ns:
        cmd = "ip netns exec %s %s" % (ns, cmd)
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError("%s -> %d %s" % (cmd, p.returncode, p.stderr.strip()))
    if not quiet and p.returncode != 0:
        print("[lab] (rc %d) %s: %s" % (p.returncode, cmd, p.stderr.strip()), flush=True)
    return p.stdout


def log(msg):
    print("[lab %s] %s" % (time.strftime("%H:%M:%S"), msg), flush=True)


def read_state():
    with LOCK:
        with open(STATE) as fh:
            return json.load(fh)


def write_state(st):
    with LOCK:
        tmp = STATE + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(st, fh, indent=1)
        os.replace(tmp, STATE)


def copy_bin(path):
    dest = ROOT + path
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copy2(path, dest)
    for line in sh("ldd %s" % path, check=False).splitlines():
        m = re.search(r"(/\S+)", line)
        if m and os.path.exists(m.group(1)):
            lib = os.path.realpath(m.group(1))
            for target in {m.group(1), lib}:
                d = ROOT + target
                os.makedirs(os.path.dirname(d), exist_ok=True)
                if not os.path.exists(d):
                    shutil.copy2(lib, d)


def build_rootfs():
    if os.path.exists(ROOT):
        shutil.rmtree(ROOT)
    for d in ("bin", "sbin", "usr/bin", "usr/sbin", "etc/dropbear", "etc/config", "dev", "proc", "tmp/sysinfo",
              "sys/class/ieee80211/phy0", "lab/ctl", "root"):
        os.makedirs(os.path.join(ROOT, d), exist_ok=True)
    shutil.copy2("/usr/bin/busybox", ROOT + "/bin/busybox")
    for a in BUSYBOX_APPLETS:
        os.symlink("busybox", ROOT + "/bin/" + a)
    copy_bin("/usr/sbin/dropbear")
    copy_bin("/usr/bin/scp")
    sh("dropbearkey -t ed25519 -f %s/etc/dropbear/dropbear_ed25519_host_key" % ROOT, quiet=True)
    sh("dropbearkey -t rsa -s 2048 -f %s/etc/dropbear/dropbear_rsa_host_key" % ROOT, quiet=True)
    for name, major, minor in (("null", 1, 3), ("zero", 1, 5), ("random", 1, 8), ("urandom", 1, 9), ("tty", 5, 0)):
        os.mknod(ROOT + "/dev/" + name, 0o666 | 0o020000, os.makedev(major, minor))
    lines = ["dev:    size   erasesize  name"]
    for i, (name, size) in enumerate(MTD):
        lines.append('mtd%d: %08x 00010000 "%s"' % (i, size, name))
        with open(ROOT + "/dev/mtd%d" % i, "wb") as fh:
            seed = hashlib.sha256(name.encode()).digest()
            block = (seed * 2048)[:65536]
            for _ in range(size // 65536):
                fh.write(block)
    with open(ROOT + "/proc/mtd", "w") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(ROOT + "/proc/meminfo", "w") as fh:
        fh.write("MemTotal:         124000 kB\nMemFree:           52000 kB\nMemAvailable:      60000 kB\nCached:            12000 kB\n")
    with open(ROOT + "/etc/group", "w") as fh:
        fh.write("root:x:0:\n")
    with open(ROOT + "/etc/shells", "w") as fh:
        fh.write("/bin/ash\n/bin/sh\n")
    with open(ROOT + "/etc/config/network", "w") as fh:
        fh.write("config interface 'lan'\n\toption ipaddr '192.168.8.1'\n")
    with open(ROOT + "/sbin/sysupgrade", "w") as fh:
        fh.write(SYSUPGRADE)
    os.chmod(ROOT + "/sbin/sysupgrade", 0o755)
    os.chmod(ROOT + "/tmp", 0o1777)


SYSUPGRADE = r"""#!/bin/sh
check() {
  [ -f "$1" ] || { echo "Image not found: $1"; return 1; }
  [ -f /lab/flags/reject ] && { echo "Image metadata not found"; echo "Image check failed."; return 1; }
  grep -q "RFLAB-FW" "$1" || { echo "Invalid image type."; echo "Image check failed."; return 1; }
  grep -q "board=ar300m16" "$1" || { echo "Device glinet,gl-ar300m16 not supported by this image"; echo "Image check failed."; return 1; }
  return 0
}
case "$1" in
  -b) tar -czf "$2" /etc/config 2>/dev/null; exit $? ;;
  -T) check "$2"; exit $? ;;
esac
keep=1
while [ $# -gt 1 ]; do
  case "$1" in -n) keep=0 ;; -v) ;; esac
  shift
done
check "$1" || exit 1
echo "Commencing upgrade. Closing all shell sessions."
cp "$1" /lab/ctl/flash.bin
echo "keep=$keep" > /lab/ctl/request
sleep 60
"""


def set_shadow(pw):
    if pw:
        h = sh("openssl passwd -6 %s" % pw).strip()
    else:
        h = ""
    with open(ROOT + "/etc/passwd", "w") as fh:
        fh.write("root:x:0:0:root:/root:/bin/ash\n")
    with open(ROOT + "/etc/shadow", "w") as fh:
        fh.write("root:%s:19000:0:99999:7:::\n" % h)
    os.chmod(ROOT + "/etc/shadow", 0o600)


def write_fw_files(kind, version):
    for p in ("/etc/openwrt_release", "/etc/glversion"):
        if os.path.exists(ROOT + p):
            os.unlink(ROOT + p)
    if kind == "stock":
        with open(ROOT + "/etc/glversion", "w") as fh:
            fh.write(version + "\n")
        with open(ROOT + "/etc/openwrt_release", "w") as fh:
            fh.write("DISTRIB_ID='OpenWrt'\nDISTRIB_RELEASE='22.03.4'\nDISTRIB_DESCRIPTION='OpenWrt 22.03.4 (GL.iNet %s)'\n" % version)
    else:
        with open(ROOT + "/etc/openwrt_release", "w") as fh:
            fh.write("DISTRIB_ID='OpenWrt'\nDISTRIB_RELEASE='%s'\nDISTRIB_DESCRIPTION='OpenWrt %s'\n" % (version, version))
    with open(ROOT + "/tmp/sysinfo/model", "w") as fh:
        fh.write("GL.iNet GL-AR300M16\n" if not FLAGS().get("nand") else "GL.iNet GL-AR300M (NAND)\n")
    with open(ROOT + "/tmp/sysinfo/board_name", "w") as fh:
        fh.write("glinet,gl-ar300m16\n")


def FLAGS():
    try:
        return read_state().get("flags", {})
    except (OSError, ValueError):
        return {}


def apply_flags(flags):
    fd = ROOT + "/lab/flags"
    os.makedirs(fd, exist_ok=True)
    for name in ("reject",):
        p = os.path.join(fd, name)
        if flags.get(name):
            open(p, "w").close()
        elif os.path.exists(p):
            os.unlink(p)
    scp = ROOT + "/usr/bin/scp"
    if flags.get("no_scp") and os.path.exists(scp):
        os.rename(scp, scp + ".off")
    if not flags.get("no_scp") and os.path.exists(scp + ".off"):
        os.rename(scp + ".off", scp)
    mtd = ROOT + "/proc/mtd"
    with open(mtd) as fh:
        text = fh.read()
    if flags.get("nand") and "nand" not in text:
        with open(mtd, "a") as fh:
            fh.write('mtd6: 08000000 00020000 "nand-ubi"\n')
    if not flags.get("nand") and "nand" in text:
        with open(mtd, "w") as fh:
            fh.write("\n".join(l for l in text.splitlines() if "nand" not in l) + "\n")


PROCS = {}


def stop(name):
    p = PROCS.pop(name, None)
    if p and p.poll() is None:
        p.terminate()
        try:
            p.wait(3)
        except subprocess.TimeoutExpired:
            p.kill()


def start(name, argv):
    stop(name)
    PROCS[name] = subprocess.Popen(argv, stdout=open(BASE + "/%s.log" % name, "ab"), stderr=subprocess.STDOUT)


def router_ip(mode):
    return {"stock": "192.168.8.1", "openwrt": "192.168.1.1", "uboot": "192.168.1.1"}.get(mode, "")


def go_down():
    stop("dropbear")
    sh("pkill -9 -f 'chroot %s'" % ROOT, check=False, quiet=True)
    sh("pkill -9 -f 'dropbear -F -E'", check=False, quiet=True)
    stop("dnsmasq")
    sh("ip addr flush dev rflan", ns=NS_RT, check=False)
    sh("ip link set rflan down", ns=NS_RT, check=False)


def go_up(mode):
    st = read_state()
    flags = st.get("flags", {})
    ip = router_ip(mode)
    sh("ip link set rflan up", ns=NS_RT)
    sh("ip addr add %s/24 dev rflan" % ip, ns=NS_RT)
    if mode in ("stock", "openwrt"):
        net = ip.rsplit(".", 1)[0]
        opts = ["--dhcp-option=6"]
        if flags.get("no_gateway"):
            opts.append("--dhcp-option=3")
        start("dnsmasq", ["ip", "netns", "exec", NS_RT, "dnsmasq", "--keep-in-foreground", "--port=0", "--interface=rflan",
                          "--bind-interfaces", "--dhcp-range=%s.100,%s.150,255.255.255.0,12h" % (net, net),
                          "--dhcp-leasefile=%s/dnsmasq-%s.leases" % (BASE, mode), "--log-dhcp"] + opts)
        if not flags.get("ssh_off"):
            args = ["ip", "netns", "exec", NS_RT, "chroot", ROOT, "/usr/sbin/dropbear", "-F", "-E", "-p", "22",
                    "-r", "/etc/dropbear/dropbear_ed25519_host_key", "-r", "/etc/dropbear/dropbear_rsa_host_key"]
            if mode == "openwrt" and not st.get("password"):
                args.append("-B")
            start("dropbear", args)
    st["mode"] = mode
    write_state(st)
    log("router up as %s at %s" % (mode, ip))


def boot(kind, version, password, flashing=0.0):
    st = read_state()
    st.update(mode="flashing" if flashing else "rebooting", fw={"kind": kind, "version": version}, password=password)
    write_state(st)
    go_down()
    time.sleep(REBOOT_S + flashing)
    set_shadow(password)
    write_fw_files(kind, version)
    apply_flags(st.get("flags", {}))
    go_up("stock" if kind == "stock" else "openwrt")


def parse_fw(path):
    with open(path, "rb") as fh:
        head = fh.read(4096)
    m = re.search(rb"RFLAB-FW kind=(\w+) version=([\w.]+)", head)
    if not m:
        return None
    return m.group(1).decode(), m.group(2).decode()


def watch_flash():
    while True:
        time.sleep(0.3)
        for req, img in ((ROOT + "/lab/ctl/request", ROOT + "/lab/ctl/flash.bin"), (BASE + "/uboot_request", BASE + "/uboot.bin")):
            if not os.path.exists(req):
                continue
            with open(req) as fh:
                info = fh.read()
            os.unlink(req)
            fw = parse_fw(img)
            st = read_state()
            st.setdefault("flashes", []).append({"via": "sysupgrade" if "rootfs" in req else "uboot", "fw": fw,
                                                 "sha256": hashlib.sha256(open(img, "rb").read()).hexdigest(),
                                                 "keep": "keep=1" in info, "at": time.time()})
            write_state(st)
            os.unlink(img)
            log("flash request %s -> %s" % (req, fw))
            if fw:
                kind = "stock" if fw[0] == "glinet" else "openwrt"
                pw = st.get("password") if "keep=1" in info else ""
                threading.Thread(target=boot, args=(kind, fw[1], pw, FLASH_S), daemon=True).start()


def ctl_reset():
    st = read_state()
    st["mode"] = "rebooting"
    write_state(st)
    go_down()
    time.sleep(3)
    go_up("uboot")


def ctl_power(on):
    st = read_state()
    if on:
        fw = st.get("fw", {"kind": "stock", "version": "3.216"})
        threading.Thread(target=boot, args=(fw["kind"], fw["version"], st.get("password", "")), daemon=True).start()
    else:
        go_down()
        st["mode"] = "off"
        write_state(st)


class Ctl(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


class CtlHandler(socketserver.StreamRequestHandler):
    def handle(self):
        line = self.rfile.readline().decode()
        try:
            req = json.loads(line)
            out = control(req)
        except Exception as exc:
            out = {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
        self.wfile.write((json.dumps(out) + "\n").encode())


def control(req):
    op = req.get("op")
    if op == "state":
        return {"ok": True, "state": read_state()}
    if op == "boot":
        boot(req.get("kind", "stock"), req.get("version", "3.216"), req.get("password", ROUTER_PW))
        return {"ok": True}
    if op == "flags":
        st = read_state()
        st["flags"] = req.get("flags", {})
        write_state(st)
        apply_flags(st["flags"])
        if st.get("fw"):
            write_fw_files(st["fw"]["kind"], st["fw"]["version"])
        return {"ok": True}
    if op == "reset":
        threading.Thread(target=ctl_reset, daemon=True).start()
        return {"ok": True}
    if op == "power":
        ctl_power(bool(req.get("on")))
        return {"ok": True}
    if op == "uboot_variant":
        st = read_state()
        st["uboot_variant"] = req.get("variant", "")
        write_state(st)
        return {"ok": True}
    return {"ok": False, "error": "unknown op"}


def netns_up():
    netns_down()
    for ns in (NS_PC, NS_RT, NS_ISP):
        sh("ip netns add " + ns)
        sh("ip link set lo up", ns=ns)
    sh("ip link add rfpc0 type veth peer name rflan")
    sh("ip link set rfpc0 netns %s" % NS_PC)
    sh("ip link set rflan netns %s" % NS_RT)
    sh("ip link add rfwan0 type veth peer name rfisp")
    sh("ip link set rfwan0 netns %s" % NS_PC)
    sh("ip link set rfisp netns %s" % NS_ISP)
    sh("ip link set rfisp up", ns=NS_ISP)
    sh("ip addr add 10.99.0.1/24 dev rfisp", ns=NS_ISP)
    sh("ip link set rfwan0 up", ns=NS_PC)
    sh("ip addr add 10.99.0.2/24 dev rfwan0", ns=NS_PC)
    sh("ip route add default via 10.99.0.1 dev rfwan0 metric 600", ns=NS_PC)
    sh("ip link set rfpc0 up", ns=NS_PC)


def netns_down():
    for ns in (NS_PC, NS_RT, NS_ISP):
        sh("ip netns del " + ns, check=False, quiet=True)
    sh("pkill -f 'dnsmasq.*rflan'", check=False, quiet=True)
    sh("pkill -f 'chroot %s'" % ROOT, check=False, quiet=True)


def router_web():
    PAGES = {
        "stock": ("<!DOCTYPE html><html><head><meta charset=utf-8><title>GL.iNet Admin Panel</title>"
                  "<link rel=stylesheet href=/css/app.css></head><body><div id=app></div>"
                  "<script src=/js/app.js></script></body></html>"),
        "openwrt": ('<?xml version="1.0" encoding="utf-8"?><!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml">'
                    '<head><meta http-equiv="Cache-Control" content="no-cache" /><meta http-equiv="refresh" content="0; URL=cgi-bin/luci/" />'
                    '</head><body style="background-color: white"><a style="color: black; font-family: arial, helvetica, sans-serif;" '
                    'href="cgi-bin/luci/">LuCI - Lua Configuration Interface</a></body></html>'),
    }
    UBOOT = {
        "": ('<html><head><title>Firmware update</title></head><body><h1>FIRMWARE UPDATE</h1>'
             '<form method="post" enctype="multipart/form-data" action="/upload">'
             '<input type="file" name="firmware"><input type="submit" value="Update firmware"></form></body></html>'),
        "noaction": ('<html><head><title>U-Boot web failsafe</title></head><body>'
                     "<form method='post' enctype='multipart/form-data'><input type='file' name='firmware'>"
                     "<input type='submit' value='Upload'></form></body></html>"),
        "jsonly": ('<html><head><title>U-Boot</title></head><body><div id="up"></div>'
                   '<script>document.getElementById("up").innerHTML=\'<input type="file" id="f">\'</script></body></html>'),
    }

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def log_message(self, *a):
            pass

        def reply(self, code, body, ctype="text/html", extra=None):
            data = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            st = read_state()
            mode = st.get("mode")
            if mode == "uboot":
                return self.reply(200, UBOOT.get(st.get("uboot_variant", ""), UBOOT[""]))
            if mode in PAGES and self.path in ("/", "/index.html"):
                return self.reply(200, PAGES[mode])
            self.reply(404, "not found")

        def do_POST(self):
            st = read_state()
            n = int(self.headers.get("Content-Length") or 0)
            body = b""
            while len(body) < n:
                chunk = self.rfile.read(min(1 << 16, n - len(body)))
                if not chunk:
                    break
                body += chunk
            if st.get("mode") != "uboot":
                return self.reply(404, "not found")
            variant = st.get("uboot_variant", "")
            want = "/upload" if variant == "" else "/"
            if self.path != want:
                return self.reply(404, "not found")
            ctype = self.headers.get("Content-Type", "")
            m = re.search(r"boundary=(\S+)", ctype)
            if not m:
                return self.reply(400, "bad upload")
            b = m.group(1).encode()
            parts = body.split(b"--" + b)
            data = None
            for part in parts:
                if b'name="firmware"' in part[:400]:
                    data = part.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0]
            if data is None:
                return self.reply(200, "<html>Update failed: no file</html>")
            if b"RFLAB-FW" not in data[:4096] or b"board=ar300m16" not in data[:4096]:
                return self.reply(200, "<html><h1>Update failed!</h1>Invalid firmware image</html>")
            with open(BASE + "/uboot.bin", "wb") as fh:
                fh.write(data)
            with open(BASE + "/uboot_request", "w") as fh:
                fh.write("keep=0")
            self.reply(200, "<html><h1>Update in progress</h1>Do not power off the device. It will reboot.</html>")

    srv = http.server.ThreadingHTTPServer(("0.0.0.0", 80), H)
    srv.serve_forever()


def serve():
    os.makedirs(BASE, exist_ok=True)
    for f in ("uboot_request", "uboot.bin"):
        if os.path.exists(BASE + "/" + f):
            os.unlink(BASE + "/" + f)
    build_rootfs()
    write_state({"mode": "off", "flags": {}, "fw": {"kind": "stock", "version": "3.216"}, "password": ROUTER_PW, "flashes": []})
    netns_up()
    start("web", ["ip", "netns", "exec", NS_RT, sys.executable, os.path.abspath(__file__), "web"])
    threading.Thread(target=watch_flash, daemon=True).start()
    if os.path.exists(CTL_SOCK):
        os.unlink(CTL_SOCK)
    ctl = Ctl(CTL_SOCK, CtlHandler)
    threading.Thread(target=ctl.serve_forever, daemon=True).start()
    boot("stock", "3.216", ROUTER_PW)
    log("lab ready")

    def bye(*_a):
        for n in list(PROCS):
            stop(n)
        netns_down()
        os._exit(0)
    signal.signal(signal.SIGTERM, bye)
    signal.signal(signal.SIGINT, bye)
    while True:
        time.sleep(1)


def call(op, **kw):
    s = socket.socket(socket.AF_UNIX)
    s.connect(CTL_SOCK)
    s.sendall((json.dumps(dict(kw, op=op)) + "\n").encode())
    data = b""
    while not data.endswith(b"\n"):
        chunk = s.recv(65536)
        if not chunk:
            break
        data += chunk
    s.close()
    return json.loads(data)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if cmd == "serve":
        serve()
    elif cmd == "web":
        router_web()
    elif cmd == "down":
        netns_down()
    else:
        print(json.dumps(call(cmd, **json.loads(sys.argv[2] if len(sys.argv) > 2 else "{}")), indent=1))
