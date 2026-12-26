#!/usr/bin/env python3
import gzip
import hashlib
import io
import os
import shutil
import struct
import subprocess
import tarfile
import time
import zipfile

NS = "kfkindle"
HOST_IF = "kfusb"
DISK = "mmcblk0"
START = 64
SIZES = {1: 6 * 1024 * 1024, 2: 1024 * 1024, 3: 512 * 1024, 4: 4 * 1024 * 1024}
BUILDS = {"3.3": 611680021, "3.4": 2004500001, "3.4.2": 2687240004, "3.4.3": 3543620001}
RANGES = {"3.4": (611680021, 2004500001), "3.4.2": (2004500001, 2687240004), "3.4.3": (2687240004, 3543620001)}
CONFIG = 'HOST_IP=192.168.2.1\r\nKINDLE_IP=192.168.2.2\r\nK3_WIFI="false"\r\nUSE_VOLUMD="false"\r\n'


def munge(data):
    return bytes((((b >> 4) | (b << 4)) & 0xFF) ^ 0x7A for b in data)


def unmunge(data):
    return bytes((((b ^ 0x7A) >> 4) | ((b ^ 0x7A) << 4)) & 0xFF for b in data)


def ota(label, low=0, high=4294967295, device=8, pad=60000):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        body = label.encode() + b"\n" + hashlib.sha256(label.encode()).digest() * (pad // 32)
        info = tarfile.TarInfo("label")
        info.size = len(body)
        tar.addfile(info, io.BytesIO(body))
    payload = gzip.compress(buf.getvalue(), mtime=0)
    head = b"FC02" + struct.pack("<IIHBB", low, high, device, 0, 0) + munge(hashlib.md5(payload).hexdigest().encode())
    return head + b"\0" * (64 - len(head)) + munge(payload)


def ota_label(data):
    if data[:4] != b"FC02":
        return "", 0, 0, 0
    low, high, device = struct.unpack("<IIH", data[4:14])
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(unmunge(data[64:])))) as tar:
        return tar.extractfile("label").read().split(b"\n")[0].decode(), low, high, device


def firmware(version):
    low, high = RANGES[version]
    return ota("firmware " + version, low, high)


def zipped(name, data):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(zipfile.ZipInfo(name), data)
    return buf.getvalue()


def packages(base):
    out = {}
    for key, title, zname, fname, num in (
            ("jailbreak", "Jailbreak 0.13.N", "kindle-jailbreak-0.13.N.zip", "Update_jailbreak_0.13.N_k3w_install.bin", 141327),
            ("usbnet", "USBNetwork 0.57.N", "kindle-usbnetwork-0.57.N-k3.zip", "Update_usbnetwork_0.57.N_k3w_install.bin", 141340)):
        data = ota(key)
        arc = zipped(fname, data)
        out[key] = {"title": title, "url": "%sattachment.php?attachmentid=%d" % (base, num), "zip": zname, "zip_sha256": hashlib.sha256(arc).hexdigest(),
                    "file": fname, "sha256": hashlib.sha256(data).hexdigest(), "archive": arc, "data": data}
    return out


class Kindle:
    def __init__(self, base, serial="B008000000000TST"):
        self.base = base
        self.drive = os.path.join(base, "drive", "Kindle")
        self.away = os.path.join(base, "inside", "us")
        self.disk = os.path.join(base, "inside", "disk")
        self.serial = serial
        self.version = "3.3"
        self.jailbroken = False
        self.networked = False
        self.net = False
        self.proc = None
        self.notes = []
        os.makedirs(os.path.join(self.drive, "documents"))
        os.makedirs(os.path.join(base, "inside"))
        for i in range(5):
            with open(os.path.join(self.drive, "documents", "book %d.azw" % i), "wb") as fh:
                fh.write(hashlib.sha256(b"book%d" % i).digest() * 4000)
        os.makedirs(self.disk)
        blob = b"\0" * (START * 512)
        for num, size in SIZES.items():
            part = bytearray(hashlib.sha256(b"part%d" % num).digest() * (size // 32))
            part[1080:1082] = b"\x53\xef"
            with open(os.path.join(self.disk, "%sp%d" % (DISK, num)), "wb") as fh:
                fh.write(part)
            blob += bytes(part)
        with open(os.path.join(self.disk, DISK), "wb") as fh:
            fh.write(b"\x33\xc0boot" + blob[6:])

    def update(self):
        bins = [n for n in os.listdir(self.drive) if n.lower().endswith(".bin")]
        if self.net or len(bins) != 1:
            return "no single update file"
        path = os.path.join(self.drive, bins[0])
        with open(path, "rb") as fh:
            label, low, high, device = ota_label(fh.read())
        os.unlink(path)
        if device != 8 or not low <= BUILDS[self.version] <= high:
            return "U004"
        kind, _, version = label.partition(" ")
        if kind == "firmware":
            self.version = version
        elif kind == "jailbreak":
            if self.version != "3.4.3":
                return "U007"
            self.jailbroken = True
        elif kind == "usbnet":
            if not self.jailbroken:
                return "U007"
            self.install_usbnet()
        return "Update successful, %s (%d)" % (self.version, BUILDS[self.version])

    def install_usbnet(self):
        etc = os.path.join(self.drive, "usbnet", "etc")
        os.makedirs(etc, exist_ok=True)
        with open(os.path.join(etc, "config"), "w", newline="") as fh:
            fh.write(CONFIG)
        if shutil.which("dropbearkey"):
            for kind in ("rsa", "ecdsa"):
                subprocess.run(["dropbearkey", "-t", kind, "-f", os.path.join(etc, "dropbear_%s_host_key" % kind)], capture_output=True, check=True)
        self.networked = True

    def conf(self, key):
        with open(os.path.join(self.away if self.net else self.drive, "usbnet", "etc", "config")) as fh:
            for line in fh:
                if line.startswith(key + "="):
                    return line.split("=", 1)[1].strip().strip('"')
        return ""

    def toggle(self):
        if not self.networked:
            return "nothing happens"
        if self.net:
            self.net_off()
            os.rename(self.away, self.drive)
            self.net = False
            return "USB drive mode"
        os.rename(self.drive, self.away)
        self.net = True
        self.net_on()
        return "USB network mode"

    def net_on(self):
        run = lambda *a: subprocess.run(a, check=True, capture_output=True)
        subprocess.run(["ip", "netns", "add", NS], capture_output=True)
        run("ip", "link", "add", HOST_IF, "address", "ee:49:00:00:00:00", "type", "veth", "peer", "name", "usb0", "address", "ee:19:00:00:00:00", "netns", NS)
        run("ip", "-n", NS, "addr", "add", self.conf("KINDLE_IP") + "/24", "dev", "usb0")
        run("ip", "-n", NS, "link", "set", "usb0", "up")
        files = os.path.join(self.base, "inside")
        with open(os.path.join(files, "partitions"), "w") as fh:
            fh.write("major minor  #blocks  name\n\n 179 0 %d %s\n" % (os.path.getsize(os.path.join(self.disk, DISK)) // 1024, DISK))
            for num, size in SIZES.items():
                fh.write(" 179 %d %d %sp%d\n" % (num, size // 1024, DISK, num))
        with open(os.path.join(files, "prettyversion.txt"), "w") as fh:
            fh.write("Kindle %s (%d)\n" % (self.version, BUILDS[self.version]))
        with open(os.path.join(files, "gasgauge-info"), "w") as fh:
            fh.write("#!/bin/sh\necho 87%\n")
        os.chmod(os.path.join(files, "gasgauge-info"), 0o755)
        setup = [
            "set -e", "mount --make-rprivate /", "F=%s" % files, "mkdir -p /mnt/us",
            "mount -t tmpfs none /mnt", "mkdir -p /mnt/us", "mount --bind $F/us /mnt/us",
            "mount -t tmpfs none /root", "chmod 700 /root", "mkdir -m 700 /root/.ssh",
            "cp /mnt/us/usbnet/etc/authorized_keys /root/.ssh/authorized_keys", "chmod 600 /root/.ssh/authorized_keys",
            "mount -t tmpfs none /sys/block", "mkdir -p /sys/block/%s/%sp1" % (DISK, DISK), "echo %d > /sys/block/%s/%sp1/start" % (START, DISK, DISK),
            "mount --bind $F/partitions /proc/partitions",
            "D=$(mktemp -d)", "mount -t tmpfs none $D",
            "for n in null zero random urandom tty; do touch $D/$n; mount --bind /dev/$n $D/$n; done",
            "mkdir $D/pts", "mount -t devpts -o newinstance,ptmxmode=0666,mode=0620 none $D/pts", "ln -s pts/ptmx $D/ptmx",
            "cp $F/disk/* $D/", "mount --rbind $D /dev",
            "mkdir /run/kf-etc 2>/dev/null || true", "mount -t tmpfs none /run/kf-etc", "cp $F/prettyversion.txt /run/kf-etc/",
            "cp -a /etc /run/kf-etc/etc", "cp $F/prettyversion.txt /run/kf-etc/etc/", "sed -i 's|^root:.*|root:x:0:0:root:/root:/bin/sh|' /run/kf-etc/etc/passwd",
            "mount --bind /run/kf-etc/etc /etc",
            "mkdir /run/kf-etc/bin", "cp $F/gasgauge-info /run/kf-etc/bin/", "mount --bind /run/kf-etc/bin /usr/local/bin",
            "exec dropbear -F -E -s -r /mnt/us/usbnet/etc/dropbear_rsa_host_key -r /mnt/us/usbnet/etc/dropbear_ecdsa_host_key -p 22",
        ]
        script = os.path.join(files, "start.sh")
        with open(script, "w") as fh:
            fh.write("\n".join(setup) + "\n")
        self.log = open(os.path.join(files, "dropbear.log"), "ab")
        self.proc = subprocess.Popen(["ip", "netns", "exec", NS, "unshare", "-m", "sh", script], stdout=self.log, stderr=self.log)
        time.sleep(1)

    def net_off(self):
        if self.proc:
            self.proc.terminate()
            self.proc.wait(10)
            self.proc = None
        subprocess.run(["ip", "link", "del", HOST_IF], capture_output=True)
        subprocess.run(["ip", "netns", "del", NS], capture_output=True)
