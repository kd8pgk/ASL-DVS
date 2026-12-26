#!/usr/bin/env python3
import base64
import contextlib
import glob
import hashlib
import http.client
import http.server
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = sorted(glob.glob(os.path.join(ROOT, "kindleflasher_v*.py")))[-1]
sys.path.insert(0, os.path.join(ROOT, "kindlelab"))
import lab

SSH_STUB = """#!/bin/sh
for last in "$@"; do :; done
echo "$@" >> "$KF_ROOT/ssh.args"
printf '%s' "$last" | sed "s|/dev/mmcblk0|$KF_ROOT/inside/disk/mmcblk0|g; s|/sys/block/|$KF_ROOT/sys/|g; s|/proc/partitions|$KF_ROOT/partitions|g; s|/proc/mounts|$KF_ROOT/mounts|g; s|/proc/usid|$KF_ROOT/usid|g; s|/mnt/us|$KF_ROOT/drive/Kindle|g; s|/etc/prettyversion|$KF_ROOT/prettyversion|g; s|id -u|echo 0|" > "$KF_ROOT/cmd.sh"
exec sh "$KF_ROOT/cmd.sh"
"""


def load(env):
    os.environ.update(env)
    spec = importlib.util.spec_from_file_location("kindleflasher_under_test", FILE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write(path, data):
    with open(path, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else data.encode())
    return path


class Base(unittest.TestCase):
    serial = "B008000000000TST"

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="kf-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.kindle = lab.Kindle(self.tmp, self.serial)
        self.env = {"KINDLEFLASHER_DIR": os.path.join(self.tmp, "data"), "KINDLEFLASHER_MR_BASE": "http://127.0.0.1:9/forums/",
                    "KINDLEFLASHER_EXTRA_DRIVES": "%s|%s" % (self.kindle.drive, self.serial)}
        old = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(old)))
        self.m = load(self.env)
        self.m.state_reset()
        self.m.ensure_dirs()
        self.packs = lab.packages(self.m.MR_BASE)
        self.m.PACKAGES.clear()
        self.m.PACKAGES.update({k: {n: v for n, v in p.items() if n not in ("archive", "data")} for k, p in self.packs.items()})

    def settings(self, **kw):
        self.m.STATE["settings"].update(self.m.settings_clean(kw))

    def level(self, tests, name):
        got = [t for t in tests if t["name"].startswith(name)]
        self.assertTrue(got, "%s not in %s" % (name, [t["name"] for t in tests]))
        return got[-1]["level"]

    def add_firmware(self, version, name=None, data=None):
        name = name or "Update_kindle_%s_B008.bin" % version
        return self.m.job_import(write(os.path.join(self.tmp, name), data or lab.firmware(version)))


class Files(Base):
    def test_real_pins(self):
        m = load(self.env)
        self.assertEqual({k: p["sha256"][:12] for k, p in m.PACKAGES.items()}, {"jailbreak": "d69d012be0bd", "usbnet": "eb2d808b6bbc"})
        self.assertEqual({k: p["zip_sha256"][:12] for k, p in m.PACKAGES.items()}, {"jailbreak": "9a569e5e514b", "usbnet": "7d210bc41619"})

    def test_header(self):
        info = self.m.ota_info(lab.firmware("3.4.2"))
        self.assertEqual((info["low"], info["high"], info["device"]), (2004500001, 2687240004, 8))
        self.assertTrue(info["md5_ok"] and info["gzip"])
        broken = bytearray(lab.firmware("3.4"))
        broken[-5] ^= 1
        self.assertFalse(self.m.ota_info(bytes(broken))["md5_ok"])
        self.assertIsNone(self.m.ota_info(b"<html>" + b"x" * 200))

    def test_firmware_is_warned_not_verified(self):
        tests = self.add_firmware("3.4")
        self.assertTrue(self.m.tests_ok(tests))
        self.assertEqual(self.level(tests, "Hash published by Amazon"), "warn")
        self.assertFalse(self.m.lib_list()[0]["verified"])

    def test_refusals(self):
        low, high = lab.RANGES["3.4"]
        self.assertFalse(self.m.tests_ok(self.add_firmware("3.4", data=lab.ota("firmware 3.4", low, high, device=6))))
        self.assertFalse(self.m.tests_ok(self.add_firmware("3.4", name="Update_kindle_3.4_B006.bin")))
        self.assertFalse(self.m.tests_ok(self.add_firmware("3.4", name="something.bin")))
        self.assertFalse(self.m.tests_ok(self.add_firmware("3.4", data=b"<html>" + b"x" * 500)))
        self.assertFalse(self.m.tests_ok(self.add_firmware("3.4", name=self.m.PACKAGES["jailbreak"]["file"])))
        self.assertFalse(self.m.tests_ok(self.m.job_import(write(os.path.join(self.tmp, "x.zip"), lab.zipped("a.bin", b"1")))))
        self.assertEqual(self.m.lib_list(), [])

    def test_import_known_zip(self):
        path = write(os.path.join(self.tmp, "jb.zip"), self.packs["jailbreak"]["archive"])
        self.assertTrue(self.m.tests_ok(self.m.job_import(path)))
        self.assertTrue(self.m.lib_list()[0]["verified"])

    def test_download(self):
        packs, bad = self.packs, []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = b"<html>log in</html>" if bad else packs["usbnet"]["archive"]
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.m.PACKAGES["usbnet"]["url"] = "http://127.0.0.1:%d/a" % srv.server_port
        self.assertTrue(self.m.tests_ok(self.m.job_download("usbnet")))
        bad.append(1)
        self.assertEqual(self.level(self.m.job_download("usbnet"), "SHA-256 matches"), "fail")
        self.assertFalse(self.m.allowed_url("https://example.com/x"))
        self.assertFalse(self.m.allowed_url("https://mobileread.com.example.org/x"))
        self.assertTrue(self.m.allowed_url("https://www.mobileread.com/forums/x"))


class Order(Base):
    def test_versions(self):
        for text, want in (("3.3 (611680021)", ("3.3", 611680021)), ("Version: Kindle 3.4.2 (2687240004)", ("3.4.2", 2687240004)),
                           ("611680021", ("", 611680021)), ("3.3", ("3.3", 0)), ("", ("", 0))):
            self.assertEqual(self.m.parse_version(text), want)
        with self.assertRaises(ValueError):
            self.m.settings_clean({"version": "3.3"})
        with self.assertRaises(ValueError):
            self.m.settings_clean({"prefix": "B008123"})

    def test_next_is_by_build(self):
        self.settings(version="3.3 (611680021)", unverified_ok=True)
        self.add_firmware("3.4.3")
        self.add_firmware("3.4.2")
        row, why = self.m.next_update()
        self.assertIsNone(row)
        self.assertIn("add the one for 3.4", why)
        self.assertFalse(self.m.tests_ok(self.m.job_place("firmware")))
        self.add_firmware("3.4")
        self.assertEqual(self.m.next_update()[0]["version"], "3.4")

    def test_whole_update(self):
        self.settings(version="3.3 (611680021)")
        for v in ("3.4", "3.4.2", "3.4.3"):
            self.add_firmware(v)
        self.assertEqual(self.level(self.m.job_place("firmware"), "You accept"), "fail")
        self.settings(unverified_ok=True)
        for v in ("3.4", "3.4.2", "3.4.3"):
            self.assertTrue(self.m.tests_ok(self.m.job_place("firmware")))
            self.assertFalse([n for n in os.listdir(self.kindle.drive) if n.endswith(".part")])
            self.assertIn("Update successful, %s (" % v, self.kindle.update())
            self.assertFalse(self.m.tests_ok(self.m.step_firmware()))
            self.settings(version="%s (%d)" % (v, lab.BUILDS[v]))
        self.assertTrue(self.m.tests_ok(self.m.step_firmware()))

    def test_place_refuses(self):
        self.settings(version="3.3 (611680021)", unverified_ok=True)
        self.add_firmware("3.4")
        other = write(os.path.join(self.kindle.drive, "Update_other.bin"), b"x")
        self.assertEqual(self.level(self.m.job_place("firmware"), "No other update"), "fail")
        os.unlink(other)
        write(self.m.lib_path("Update_kindle_3.4_B008.bin"), b"changed")
        self.assertEqual(self.level(self.m.job_place("firmware"), "The copy on this PC"), "fail")
        self.assertEqual(self.m.waiting_bins(self.kindle.drive), [])

    def test_jailbreak(self):
        self.settings(version="3.4.3 (3543620001)")
        self.m.job_import(write(os.path.join(self.tmp, "a.zip"), self.packs["jailbreak"]["archive"]))
        self.assertFalse(self.m.tests_ok(self.m.step_jailbreak()))
        self.settings(jb_ok=True)
        self.assertTrue(self.m.tests_ok(self.m.job_place("jailbreak")))
        self.assertFalse(self.m.cur_settings()["jb_ok"])
        self.assertEqual(self.level(self.m.step_jailbreak(), "The update file is gone"), "fail")
        self.kindle.version = "3.4.3"
        self.assertIn("successful", self.kindle.update())
        self.settings(jb_ok=True)
        self.assertTrue(self.m.tests_ok(self.m.step_jailbreak()))


class WrongKindle(Base):
    serial = "B006000000000TST"

    def test_refused(self):
        self.settings(version="3.3 (611680021)", unverified_ok=True, prefix="B008")
        self.assertEqual(self.level(self.m.step_kindle(), "Serial number"), "fail")
        self.add_firmware("3.4")
        self.assertEqual(self.level(self.m.job_place("firmware"), "It is the right Kindle"), "fail")
        self.assertEqual(self.m.waiting_bins(self.kindle.drive), [])


class Steps(Base):
    def test_find_and_copy(self):
        self.assertFalse(self.m.tests_ok(self.m.step_kindle()))
        self.settings(version="3.3 (611680021)")
        self.assertTrue(self.m.tests_ok(self.m.step_kindle()))
        self.assertTrue(self.m.tests_ok(self.m.step_files()))
        folder = self.m.STATE["files"]["folder"]
        with open(folder + ".json") as fh:
            man = json.load(fh)
        self.assertEqual(len(man), 5)
        for rel, rec in man.items():
            with open(os.path.join(folder, rel), "rb") as fh:
                self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), rec["sha256"])
        os.rename(self.kindle.drive, self.kindle.drive + "x")
        self.assertFalse(self.m.tests_ok(self.m.step_kindle()))

    def test_gate(self):
        self.assertIn("Check this PC", self.m.gate("backup"))
        self.assertEqual(self.m.gate("report"), "")
        for sid in self.m.STEP_IDS[:self.m.STEP_IDS.index("backup")]:
            self.m.STATE["steps"][sid]["state"] = "pass"
        self.assertEqual(self.m.gate("backup"), "")
        self.m.STATE["steps"]["firmware"]["state"] = "fail"
        self.assertIn("Update to 3.4.3", self.m.gate("jailbreak"))

    def usbnet_ready(self):
        etc = os.path.join(self.kindle.drive, "usbnet", "etc")
        os.makedirs(etc)
        write(os.path.join(etc, "config"), lab.CONFIG)
        return etc

    @unittest.skipUnless(shutil.which("ssh-keygen"), "needs ssh-keygen")
    def test_usbnet_key_and_address(self):
        self.assertFalse(self.m.tests_ok(self.m.step_usbnet()))
        etc = self.usbnet_ready()
        write(os.path.join(etc, "authorized_keys"), "ssh-rsa AAAA other\n")
        self.m.nic_list = lambda: [{"name": "eth0", "mac": "aa:bb:cc:00:00:01", "addrs": ["192.168.2.50/24"], "default_route": True}]
        self.assertTrue(self.m.tests_ok(self.m.step_usbnet()))
        self.assertTrue(self.m.tests_ok(self.m.step_usbnet()))
        with open(os.path.join(etc, "authorized_keys"), "rb") as fh:
            keys = fh.read()
        self.assertEqual(keys.count(b"kindleflasher"), 1)
        self.assertIn(b"other", keys)
        self.assertNotIn(b"\r", keys)
        with open(os.path.join(etc, "config"), "rb") as fh:
            conf = fh.read()
        self.assertNotIn(b"\r", conf)
        self.assertIn(b"KINDLE_IP=192.168.115.2\n", conf)
        self.assertIn(b'K3_WIFI="false"\n', conf)
        self.assertEqual(self.m.STATE["usbnet"], {"host": "192.168.115.1", "kindle": "192.168.115.2"})
        self.assertEqual(os.stat(self.m.KEY_FILE).st_mode & 0o77, 0)

    def test_connect_guards(self):
        self.m.WAIT_NET_SEC = 0
        self.m.nic_list = lambda: []
        self.assertEqual(self.level(self.m.step_connect(), "The Kindle's network port"), "fail")
        port = {"name": "usb0", "mac": "EE:49:00:00:00:00", "addrs": [], "default_route": True, "wireless": False}
        self.m.nic_list = lambda: [port]
        self.assertEqual(self.level(self.m.step_connect(), "It is not this PC's internet"), "fail")
        self.assertEqual(self.m.STATE["net"], {})

    def ssh_kindle(self):
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir)
        os.chmod(write(os.path.join(bin_dir, "ssh"), SSH_STUB), 0o755)
        os.chmod(write(os.path.join(bin_dir, "gasgauge-info"), "#!/bin/sh\necho 87%\n"), 0o755)
        os.chmod(write(os.path.join(bin_dir, "dropbearkey"), '#!/bin/sh\necho "new $2" > "$4"\n'), 0o755)
        os.environ.update(KF_ROOT=self.tmp, PATH=bin_dir + ":" + os.environ["PATH"])
        os.makedirs(os.path.join(self.tmp, "sys", "mmcblk0", "mmcblk0p1"))
        write(os.path.join(self.tmp, "sys", "mmcblk0", "mmcblk0p1", "start"), "64\n")
        rows = [" 179 0 12000 mmcblk0"] + [" 179 %d %d mmcblk0p%d" % (n, s // 1024, n) for n, s in lab.SIZES.items()]
        write(os.path.join(self.tmp, "partitions"), "major minor #blocks name\n\n" + "\n".join(rows) + "\n")
        write(os.path.join(self.tmp, "mounts"), "/dev/root / ext3 ro 0 0\n/dev/mmcblk0p3 /var/local ext3 rw 0 0\n")
        write(os.path.join(self.tmp, "usid"), self.serial)
        write(os.path.join(self.tmp, "prettyversion.txt"), "Kindle 3.4.3 (3543620001)\n")
        self.m.net_hold = lambda: (True, "stub")

    def test_inside(self):
        etc = self.usbnet_ready()
        for kind in ("rsa", "ecdsa"):
            write(os.path.join(etc, "dropbear_%s_host_key" % kind), "shared")
        self.ssh_kindle()
        self.settings(version="3.4.3 (3543620001)")
        for _ in range(2):
            tests = self.m.step_inside()
            self.assertEqual([t for t in tests if t["level"] != "pass"], [])
        for kind in ("rsa", "ecdsa"):
            with open(os.path.join(etc, "dropbear_%s_host_key" % kind)) as fh:
                self.assertEqual(fh.read(), "new %s\n" % kind)
            with open(os.path.join(etc, "dropbear_%s_host_key.orig" % kind)) as fh:
                self.assertEqual(fh.read(), "shared")
        with open(os.path.join(self.tmp, "data", "kindleflasher.log")) as fh:
            self.assertNotIn(self.serial, fh.read())

    def test_host_keys_kept_when_making_fails(self):
        etc = self.usbnet_ready()
        write(os.path.join(etc, "dropbear_rsa_host_key"), "shared")
        self.ssh_kindle()
        write(os.path.join(self.tmp, "bin", "dropbearkey"), "#!/bin/sh\nexit 1\n")
        tests = self.m.step_inside()
        self.assertEqual(self.level(tests, "The Kindle has its own host keys"), "warn")
        with open(os.path.join(etc, "dropbear_rsa_host_key")) as fh:
            self.assertEqual(fh.read(), "shared")

    def test_backup(self):
        self.ssh_kindle()
        self.assertEqual([t for t in self.m.step_backup() if t["level"] != "pass"], [])
        folder = self.m.STATE["backup"]["folder"]
        self.assertEqual(sorted(os.listdir(folder)), ["boot-area.img", "manifest.json", "p1.img", "p2.img", "p3.img"])
        with open(os.path.join(folder, "manifest.json")) as fh:
            man = json.load(fh)
        self.assertEqual((man["differs"], man["left_out"], man["restore_tested"], man["serial_prefix"]), ([], ["p4"], False, "B008"))
        for num in (1, 2, 3):
            with open(os.path.join(folder, "p%d.img" % num), "rb") as a, open(os.path.join(self.kindle.disk, "mmcblk0p%d" % num), "rb") as b:
                self.assertEqual(a.read(), b.read())
            self.assertEqual(os.stat(os.path.join(folder, "p%d.img" % num)).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(folder).st_mode & 0o777, 0o700)
        self.settings(with_store=True)
        self.m.step_backup()
        self.assertIn("p4.img", os.listdir(self.m.STATE["backup"]["folder"]))

    def test_backup_catches_a_bad_copy(self):
        self.ssh_kindle()
        real = self.m.remote_md5
        self.m.remote_md5 = lambda c: "0" * 32 if "p3" in c else real(c)
        self.assertEqual(self.level(self.m.step_backup(), "p3 copied"), "warn")
        self.m.STATE["backup"] = {}
        self.m.remote_md5 = lambda c: "0" * 32 if "p1" in c else real(c)
        self.assertEqual(self.level(self.m.step_backup(), "p1 copied"), "fail")
        self.assertEqual(self.m.STATE["backup"], {})

    def test_backup_short_read(self):
        self.ssh_kindle()
        with open(os.path.join(self.kindle.disk, "mmcblk0p2"), "r+b") as fh:
            fh.truncate(1000)
        self.assertEqual(self.level(self.m.step_backup(), "Read p2"), "fail")

    def test_report_and_state(self):
        self.settings(version="3.3 (611680021)")
        self.m.STATE["steps"]["kindle"].update(state="pass", tests=[{"name": "x", "level": "pass", "detail": ""}])
        self.m.STATE["steps"]["connect"].update(state="pass")
        self.assertTrue(self.m.tests_ok(self.m.step_report()))
        with open(self.m.STATE["report"]["txt"]) as fh:
            self.assertIn("[PASS] Find the Kindle", fh.read())
        self.m.state_save()
        self.m.state_reset()
        self.assertTrue(self.m.state_load())
        self.assertEqual(self.m.STATE["settings"]["version"], "3.3 (611680021)")
        self.assertEqual(self.m.STATE["steps"]["kindle"]["state"], "pass")
        self.assertEqual(self.m.STATE["steps"]["connect"]["state"], "todo")

    def test_windows_drives(self):
        data = {"v": {"L": "E"}, "p": [{"InstanceId": "USB\\VID_1949&PID_0004\\B008000000000TST"}, {"InstanceId": "USB\\VID_1949&PID_0004\\7&1a&0&1"}]}
        self.assertEqual(self.m.drives_windows(data), [{"path": "E:\\", "dev": "", "serial": "B008000000000TST", "name": "Kindle"}])
        self.assertEqual(self.m.drives_windows(None), [])


class Audit(Base):
    def port(self, **kw):
        port = dict({"name": "kfusb0", "mac": "ee:49:00:00:00:00", "addrs": [], "default_route": False, "wireless": False}, **kw)
        self.m.nic_list = lambda: [port]
        self.m.have = lambda tool: True
        self.calls = []

        def run(argv, timeout=0):
            self.calls.append(" ".join(argv))
            if "GENERAL.STATE" in argv:
                return 0, "100 (connected)"
            return 0, ""
        self.m.run = run
        return port

    def test_failed_connect_gives_the_port_back(self):
        self.port()
        seen = []

        def refuse(nic, cidr):
            seen.append(self.m.net_pending_load())
            return False, "refused", {}
        self.m.addr_add = refuse
        with unittest.mock.patch.object(self.m.os.path, "exists", lambda p: True):
            tests = self.m.step_connect()
        self.assertEqual(self.level(tests, "This PC took the address"), "fail")
        self.assertEqual(seen[0]["added"], "192.168.2.1/24")
        self.assertIn("nmcli device set kfusb0 managed yes", self.calls)
        self.assertEqual(self.m.STATE["net"], {})
        self.assertEqual(self.m.net_pending_load(), {})

    def test_no_change_without_a_note(self):
        self.port()
        self.m.net_pending_save = lambda net: False
        self.m.addr_add = lambda *a: self.fail("the address was added")
        self.assertEqual(self.level(self.m.step_connect(), "The change is noted"), "fail")
        self.assertFalse([c for c in self.calls if "managed no" in c])

    def test_port_that_was_unmanaged_stays_so(self):
        self.port()
        self.m.run = lambda argv, timeout=0: (0, "10 (unmanaged)")
        self.assertFalse(self.m.nm_manages("kfusb0"))

    def test_restore_does_not_guess(self):
        net = {"nic": "kfusb0", "added": "192.168.2.1/24"}
        self.m.STATE["net"] = dict(net)
        self.m.nic_list = lambda: []
        self.m.addr_del = lambda *a: (False, "ip did not answer")
        with unittest.mock.patch.object(self.m.os.path, "exists", lambda p: True):
            self.assertFalse(self.m.tests_ok(self.m.net_restore()))
        self.assertEqual(self.m.STATE["net"], net)
        self.port(addrs=["192.168.2.1/24"])
        self.m.addr_del = lambda *a: (True, "")
        with unittest.mock.patch.object(self.m.os.path, "exists", lambda p: True):
            self.assertFalse(self.m.tests_ok(self.m.net_restore()))

    def test_timer_waits_for_a_running_job(self):
        armed, undone = [], []
        self.m.net_arm_timer = lambda *a: armed.append(a)
        self.m.net_restore_quiet = lambda: undone.append(1)
        self.m.JOB["state"] = "running"
        self.m.net_timer_fire()
        self.assertEqual((armed, undone), ([(self.m.NET_BUSY_SEC,)], []))
        self.m.JOB["state"] = "done"
        self.m.net_timer_fire()
        self.assertEqual(undone, [1])

    def test_unfinished_copy_is_marked(self):
        self.m.CANCEL.set()
        self.assertFalse(self.m.tests_ok(self.m.step_files()))
        self.m.CANCEL.clear()
        self.assertTrue(all(n.endswith(".incomplete") for n in os.listdir(self.m.BACKUP_DIR)))
        self.assertEqual(self.m.STATE["files"], {})
        self.assertTrue(self.m.tests_ok(self.m.step_files()))
        self.assertFalse(self.m.STATE["files"]["folder"].endswith(".incomplete"))

    def test_empty_result_fails(self):
        self.m.job_main("step", "kindle", lambda: [])
        self.assertEqual(self.m.STATE["steps"]["kindle"]["state"], "fail")

    def test_damaged_state(self):
        for text in ('{"steps": {"kindle": {"state": "pass", "tests": [], "at": "soon"}}}', "[]", "{", '{"steps": {"kindle": {"state": "pass", "tests": [], "at": [1]}}}'):
            write(self.m.STATE_FILE, text)
            self.assertFalse(self.m.state_load())
            self.assertFalse(os.path.exists(self.m.STATE_FILE))
            self.assertTrue(os.path.exists(self.m.STATE_FILE + ".damaged"))
        write(self.m.STATE_FILE, '{"usbnet": {"host": "-oProxyCommand=x", "kindle": "y"}}')
        self.assertTrue(self.m.state_load())
        self.assertEqual(self.m.STATE["usbnet"], {})

    def test_config_is_kept_and_bad_addresses_replaced(self):
        etc = os.path.join(self.kindle.drive, "usbnet", "etc")
        os.makedirs(etc)
        bad = "HOST_IP=8.8.8.8\nKINDLE_IP=-oProxyCommand=x\n"
        write(os.path.join(etc, "config"), bad)
        self.m.nic_list = lambda: []
        self.m.ssh_keygen_key = lambda: (write(self.m.KEY_FILE + ".pub", "ssh-x AAAA kindleflasher\n") and True, "stub")
        self.assertTrue(self.m.tests_ok(self.m.step_usbnet()))
        self.assertEqual(self.m.STATE["usbnet"]["kindle"], "192.168.115.2")
        with open(os.path.join(etc, "config.orig")) as fh:
            self.assertEqual(fh.read(), bad)
        self.assertEqual([n for n in os.listdir(etc) if n.endswith(".kf")], [])

    def test_redirect_is_checked_before_it_is_followed(self):
        hits = []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                hits.append(self.path)
                self.send_response(302)
                self.send_header("Location", "http://localhost:%d/other" % self.server.server_port)
                self.send_header("Content-Length", "0")
                self.end_headers()

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        with self.assertRaises(ValueError):
            self.m.open_url("http://127.0.0.1:%d/first" % srv.server_port)
        self.assertEqual(hits, ["/first"])

    def test_report_names_what_was_not_verified(self):
        self.m.STATE["steps"]["firmware"].update(state="skip", tests=[])
        self.settings(unverified_ok=True, jb_ok=True)
        text = "\n".join(self.m.report_notes(self.m.STATE))
        for want in ("Update to 3.4.3: skipped by you", "no published hash", "confirmed by you", "System backup: not done"):
            self.assertIn(want, text)


TERM_STUB = """#!/bin/sh
echo "$@" >> "$KF_ROOT/term.args"
exec env PS1='kf> ' ENV= sh -i
"""


class Terminal(Base):
    def setUp(self):
        super().setUp()
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir)
        os.chmod(write(os.path.join(bin_dir, "ssh"), TERM_STUB), 0o755)
        os.environ.update(KF_ROOT=self.tmp, PATH=bin_dir + ":" + os.environ["PATH"])
        self.m.net_hold = lambda: (True, "stub")
        self.addCleanup(self.m.term_close, "the test ended")

    def until(self, t, want, pos=0):
        out = b""
        end = time.monotonic() + 10
        while want not in out and time.monotonic() < end:
            j = t.read(pos, 1)
            pos = j["pos"]
            out += base64.b64decode(j["data"])
            if not j["alive"]:
                break
        self.assertIn(want, out)
        return pos

    def gone(self, t):
        end = time.monotonic() + 10
        while t.alive and time.monotonic() < end:
            time.sleep(0.05)
        self.assertFalse(t.alive)

    def test_shell_size_and_close(self):
        t = self.m.term_get(self.m.term_open(30, 100))
        t.write(b"echo kf-$((40+2)); stty size\n")
        pos = self.until(t, b"kf-42")
        self.until(t, b"30 100")
        t.resize(20, 60)
        t.write(b"stty size\n")
        self.until(t, b"20 60", pos)
        t.write(b"~.\n")
        t.write(b"echo still-$((1+1))\n")
        self.until(t, b"still-2", pos)
        with open(os.path.join(self.tmp, "term.args")) as fh:
            self.assertIn("-tt -e none", fh.read())
        t.close("you closed it")
        self.gone(t)
        self.assertEqual((t.read(10 ** 9, 0)["alive"], t.read(10 ** 9, 0)["why"]), (False, "you closed it"))
        with self.assertRaises(ValueError):
            t.write(b"x")
        with open(os.path.join(self.tmp, "data", "kindleflasher.log")) as fh:
            self.assertNotIn("still-", fh.read())

    def test_exit_and_one_at_a_time(self):
        first = self.m.term_get(self.m.term_open(24, 80))
        second = self.m.term_get(self.m.term_open(24, 80))
        self.gone(first)
        with self.assertRaises(ValueError):
            self.m.term_get(first.id)
        second.write(b"exit\n")
        self.gone(second)
        self.assertFalse(self.m.term_alive())

    def test_a_lost_kindle_is_named(self):
        t = self.m.term_get(self.m.term_open(24, 80))
        t.write(b"exit 255\n")
        self.gone(t)
        self.assertIn("ssh lost the Kindle", t.why)

    def test_old_output_is_dropped(self):
        self.m.TERM_KEEP = 2000
        t = self.m.term_get(self.m.term_open(24, 80))
        t.write(b"i=0; while [ $i -lt 400 ]; do echo line-$i; i=$((i+1)); done; echo en''d-all\n")
        self.until(t, b"end-all")
        self.assertLessEqual(len(t.buf), 2000)
        self.assertGreater(t.base, 0)

    def test_it_closes_with_the_link_and_when_alone(self):
        t = self.m.term_get(self.m.term_open(24, 80))
        self.m.net_restore()
        self.gone(t)
        self.m.TERM_ALONE_SEC = 0
        t = self.m.term_get(self.m.term_open(24, 80))
        self.gone(t)
        self.assertEqual(t.why, "no page was showing it")

    def test_refused_without_the_link(self):
        self.m.net_hold = lambda: (False, "run Connect over USB first")
        with self.assertRaises(ValueError):
            self.m.term_open(24, 80)
        with self.assertRaises(ValueError):
            self.m.term_size("x", 1)
        self.assertEqual(self.m.term_size(1, 99999), (5, 400))

    def test_timer_waits_for_an_open_terminal(self):
        self.m.term_open(24, 80)
        armed = []
        self.m.net_arm_timer = lambda *a: armed.append(a)
        self.m.net_timer_fire()
        self.assertEqual(armed, [(self.m.NET_BUSY_SEC,)])


class Web(Base):
    def setUp(self):
        super().setUp()
        self.m.ACCESS["code"] = "ABCD-EFGH-JKLM"
        self.srv = self.m.Server(("127.0.0.1", 0), self.m.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.cookie = ""

    def req(self, method, path, body=None):
        with contextlib.closing(http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=10)) as c:
            head = {"X-Requested-With": "XMLHttpRequest", "Content-Type": "application/json", "Cookie": self.cookie}
            c.request(method, path, json.dumps(body) if body is not None else None, head)
            r = c.getresponse()
            data = r.read()
            if r.getheader("Set-Cookie"):
                self.cookie = r.getheader("Set-Cookie").split(";")[0]
            return r.status, data

    def wait(self):
        for _ in range(100):
            job = json.loads(self.req("GET", "/api/job")[1])
            if job["state"] != "running":
                return job
            time.sleep(0.05)
        self.fail("the job did not end")

    def test_routes(self):
        for path in self.m.GET_ROUTES:
            self.assertEqual(self.req("GET", path)[0], 401, path)
        self.assertEqual(self.req("POST", "/api/login", {"password": "ABCD-EFGH-JKLM"})[0], 200)
        code, body = self.req("GET", "/api/devices")
        self.assertEqual(json.loads(body)["drives"][0]["prefix"], "B008")
        self.assertNotIn(self.serial.encode(), body)
        self.assertEqual(self.req("POST", "/api/step/run", {"step": "backup"})[0], 409)
        self.assertEqual(self.req("POST", "/api/file/place", {"kind": "jailbreak"})[0], 409)
        self.assertEqual(self.req("POST", "/api/file/place", {"kind": "x"})[0], 400)
        self.assertEqual(self.req("POST", "/api/settings", {"drive": "/etc"})[0], 400)
        self.assertEqual(self.req("POST", "/api/settings", {"version": "3.3 (611680021)"})[0], 200)
        path = write(os.path.join(self.tmp, "Update_kindle_3.4_B008.bin"), lab.firmware("3.4"))
        self.assertEqual(self.req("POST", "/api/file/import", {"path": path})[0], 200)
        self.assertEqual(self.wait()["state"], "done")
        self.assertEqual(json.loads(self.req("GET", "/api/state")[1])["next"]["name"], "Update_kindle_3.4_B008.bin")
        self.assertEqual(self.req("POST", "/api/file/remove", {"name": "../state.json"})[0], 400)
        self.assertEqual(self.req("POST", "/api/file/remove", {"name": "Update_kindle_3.4_B008.bin"})[0], 200)
        for sid in ("preflight", "kindle", "files"):
            self.m.STATE["steps"][sid]["state"] = "pass"
        self.assertEqual(self.req("POST", "/api/step/skip", {"step": "files", "confirm": "SKIP UPDATE"})[0], 409)
        self.assertEqual(self.req("POST", "/api/step/skip", {"step": "firmware", "confirm": "no"})[0], 409)
        self.assertEqual(self.req("POST", "/api/step/skip", {"step": "firmware", "confirm": "SKIP UPDATE"})[0], 200)
        self.assertEqual(self.m.gate("jailbreak"), "")
        self.assertEqual(self.req("POST", "/api/settings", {"version": "3.4 (2004500001)"})[0], 200)
        self.assertNotEqual(self.m.gate("jailbreak"), "")

    def test_terminal_routes(self):
        for path in ("/api/term/open", "/api/term/input", "/api/term/resize", "/api/term/close"):
            self.assertEqual(self.req("POST", path, {})[0], 401, path)
        self.req("POST", "/api/login", {"password": "ABCD-EFGH-JKLM"})
        code, js = self.req("GET", "/static/xterm.js")
        self.assertEqual((code, b"Terminal" in js), (200, True))
        self.assertEqual(self.req("POST", "/api/term/open", {"rows": 24, "cols": 80})[0], 400)
        self.assertEqual(self.req("GET", "/api/term/read?id=x&after=0")[0], 400)
        self.assertEqual(self.req("POST", "/api/term/input", {"id": "x", "data": 5})[0], 400)
        rec = next(iter(self.m.SESS_STORE.values()))
        rec["idle"] -= 600
        idle = rec["idle"]
        self.req("GET", "/api/term/read?id=x&after=0")
        self.assertEqual(rec["idle"], idle)

    def test_bad_requests(self):
        port = self.srv.server_port
        for extra, want in ((("Content-Length", "-1"), 400), (("Content-Length", "x"), 400), (("Origin", "http://127.0.0.1:1"), 400),
                            (("Origin", "https://127.0.0.1:%d" % port), 400), (("Origin", "http://127.0.0.1:%d" % port), 401)):
            with contextlib.closing(http.client.HTTPConnection("127.0.0.1", port, timeout=5)) as c:
                c.putrequest("POST", "/api/reset")
                c.putheader("X-Requested-With", "XMLHttpRequest")
                c.putheader(*extra)
                c.endheaders()
                self.assertEqual(c.getresponse().status, want, extra)

    def test_page_script(self):
        page = self.m.page_text()
        self.assertNotIn("__VERSION__", page)
        self.assertNotIn("RouterFlasher", page)
        if shutil.which("node"):
            js = write(os.path.join(self.tmp, "p.js"), page.split("<script>")[-1].split("</script>")[0])
            self.assertEqual(subprocess.run(["node", "--check", js]).returncode, 0)


if __name__ == "__main__":
    unittest.main()
