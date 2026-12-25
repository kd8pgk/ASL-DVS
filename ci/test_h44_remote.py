#!/usr/bin/env python3
import glob
import importlib.util
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("h44_remote_under_test", newest("44helper_v[0-9]*.py"))
h44 = importlib.util.module_from_spec(spec)
sys.modules["h44_remote_under_test"] = h44
spec.loader.exec_module(h44)

XRDP = """[Globals]
ini_version=1
port=3389
security_layer=negotiate
certificate=
key_file=
#tls_ciphers=HIGH

[Logging]
LogLevel=INFO

[Channels]
rdpsnd=true

[Xorg]
name=Xorg
port=-1

[Xvnc]
name=Xvnc
port=-1

[vnc-any]
ip=ask
port=ask5900
"""
SESMAN = """[Globals]
DefaultWindowManager=startwm.sh

[Security]
AllowRootLogin=true

[Xorg]
param=/usr/lib/xorg/Xorg
param=-config
"""


def steps(mode="install"):
    return {s["id"]: s for s in h44._RA_SCRIPTS[mode]["xrdp"]}


def patched(case, **kw):
    p = mock.patch.multiple(h44, **kw)
    p.start()
    case.addCleanup(p.stop)


class Steps(unittest.TestCase):
    def test_the_order_and_the_shell(self):
        self.assertEqual(list(steps()), ["ra_deps", "ra_lan", "ra_install", "ra_settings", "ra_start", "ra_stop"])
        for mode in ("install", "purge"):
            for s in steps(mode).values():
                r = subprocess.run(["bash", "-n", "-c", s["cmd"]], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, s["id"] + r.stderr)

    def test_nothing_is_installed_or_started_before_the_lan_limit(self):
        for sid in ("ra_install", "ra_settings", "ra_start"):
            self.assertTrue(steps()[sid]["cmd"].startswith(h44._RA_NEED_LAN), sid)

    def test_the_limit_allows_only_private_addresses(self):
        allow = re.search(r"IPAddressAllow=([^']*)'", h44._RA_LAN_CMD).group(1).split()
        self.assertEqual(allow, ["localhost", "link-local", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7"])
        self.assertIn("'IPAddressDeny=any'", h44._RA_LAN_CMD)
        self.assertLess(h44._RA_LAN_CMD.index("systemd-run"), h44._RA_LAN_CMD.index("tee "))

    def test_the_limit_stops_an_xrdp_that_ran_without_it(self):
        for running, limited, enforced in ((True, False, True), (True, True, True), (False, False, True), (True, False, False)):
            with self.subTest(running=running, limited=limited, enforced=enforced), tempfile.TemporaryDirectory() as d:
                bins, units = os.path.join(d, "bin"), os.path.join(d, "units")
                drop = os.path.join(units, "xrdp.service.d", "44helper-lan-only.conf")
                os.mkdir(bins)
                if limited:
                    os.makedirs(os.path.dirname(drop))
                    open(drop, "w").close()
                stubs = {"sudo": 'exec "$@"', "python3": "exit %d" % (0 if enforced else 3),
                         "systemctl": 'echo "$*" >> %s/log; [ "$1" != is-active ] || exit %d' % (d, 0 if running else 3)}
                for name, body in stubs.items():
                    with open(os.path.join(bins, name), "w") as f:
                        f.write("#!/bin/sh\n" + body + "\n")
                    os.chmod(os.path.join(bins, name), 0o755)
                r = subprocess.run(["bash", "-c", h44._RA_LAN_CMD.replace("/etc/systemd/system", units)],
                                   env={"PATH": bins + ":/usr/bin:/bin"}, capture_output=True, text=True, timeout=20)
                log = open(os.path.join(d, "log")).read() if os.path.exists(os.path.join(d, "log")) else ""
                self.assertEqual(r.returncode, 0 if enforced else 1, r.stdout + r.stderr)
                self.assertEqual("stop xrdp" in log, running and not limited and enforced)
                self.assertEqual(os.path.exists(drop), limited or enforced)

    def test_a_slow_systemd_is_never_taken_for_a_limit(self):
        for plain, limited, want in ((0, 7, 0), (0, 0, 3), (0, 1, 4), (1, 1, 4), (7, 7, 4), (1, 7, 4)):
            with self.subTest(plain=plain, limited=limited), tempfile.TemporaryDirectory() as d:
                stub = os.path.join(d, "systemd-run")
                with open(stub, "w") as f:
                    f.write('#!/bin/sh\ncase "$*" in *IPAddressDeny=any*) exit %d;; esac\nexit %d\n' % (limited, plain))
                os.chmod(stub, 0o755)
                r = subprocess.run([sys.executable, "-c", h44._RA_FILTER_PY], env={"PATH": d + ":/usr/bin:/bin"},
                                   capture_output=True, text=True, timeout=20)
                self.assertEqual(r.returncode, want, r.stderr)

    def test_one_slow_answer_is_tried_again(self):
        with tempfile.TemporaryDirectory() as d:
            stub = os.path.join(d, "systemd-run")
            with open(stub, "w") as f:
                f.write('#!/bin/sh\n[ -e %s/once ] || { touch %s/once; exit 1; }\ncase "$*" in *IPAddressDeny=any*) exit 7;; esac\n' % (d, d))
            os.chmod(stub, 0o755)
            r = subprocess.run([sys.executable, "-c", h44._RA_FILTER_PY], env={"PATH": d + ":/usr/bin:/bin"},
                               capture_output=True, text=True, timeout=20)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_the_step_says_which_it_was(self):
        for rc, word in ((3, "cannot limit"), (4, "did not answer in time"), (1, "did not answer in time")):
            with self.subTest(rc=rc), tempfile.TemporaryDirectory() as d:
                stub = os.path.join(d, "sudo")
                with open(stub, "w") as f:
                    f.write("#!/bin/sh\nexit %d\n" % rc)
                os.chmod(stub, 0o755)
                r = subprocess.run(["bash", "-c", h44._RA_LAN_CMD], env={"PATH": d + ":/usr/bin:/bin"},
                                   capture_output=True, text=True, timeout=20)
                self.assertEqual(r.returncode, 1)
                self.assertIn(word, r.stdout)

    def test_apt_steps_run_as_system_jobs(self):
        for sid in ("ra_deps", "ra_install"):
            self.assertTrue(h44._is_apt_mutating(steps()[sid]["cmd"]), sid)

    def test_uninstall_ends_with_the_shared_clean_up(self):
        self.assertEqual(list(steps("purge"))[-4:], ["ra_cleanup_rc", "ra_cleanup_unmask", "ra_cleanup_links", "ra_cleanup_report"])

    def test_the_port_is_a_lan_port(self):
        self.assertEqual(h44._port_role("3389", "tcp")[1], "mgmt-LAN")

    def test_only_a_listed_step_can_run(self):
        for p in ({"mode": "install", "distro": "xrdp", "step_id": "nope", "command_text": "id"},
                  {"mode": "install", "distro": "claude", "step_id": "ra_deps", "command_text": "id"},
                  {"mode": "install", "distro": "xrdp", "step_id": "ra_deps", "command_text": "id"}):
            self.assertFalse(h44._dispatch_ra_action(p)["success"])


@unittest.skipUnless(shutil.which("openssl"), "openssl not installed")
class Settings(unittest.TestCase):
    def run_step(self, d):
        cmd = h44._RA_SETTINGS_CMD.replace("/etc/xrdp/", d + "/").replace(h44._RA_DROPIN, d + "/dropin")
        env = dict(os.environ, PATH=d + "/bin:" + os.environ["PATH"])
        return subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, env=env)

    def folder(self, xrdp=XRDP, sesman=SESMAN):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        os.mkdir(d + "/bin")
        for name, body in (("sudo", 'exec "$@"'), ("chown", "exit 0")):
            with open(f"{d}/bin/{name}", "w") as f:
                f.write("#!/bin/sh\n" + body + "\n")
            os.chmod(f"{d}/bin/{name}", 0o755)
        for name, text in (("dropin", ""), ("xrdp.ini", xrdp), ("sesman.ini", sesman)):
            with open(f"{d}/{name}", "w") as f:
                f.write(text)
        return d

    def read(self, d, name):
        with open(f"{d}/{name}") as f:
            return f.read()

    def test_settings_twice(self):
        d = self.folder()
        first = self.run_step(d)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        ini, key = self.read(d, "xrdp.ini"), self.read(d, "44helper-key.pem")
        self.assertIn("security_layer=tls\n", ini)
        self.assertIn("[Xorg]\nname=Xorg\nport=-1\n", ini)
        self.assertIn("#44helper# [vnc-any]\n", ini)
        ses = self.read(d, "sesman.ini")
        self.assertIn("AllowRootLogin=false\n", ses)
        self.assertIn(f"DefaultWindowManager={d}/44helper-startwm.sh\n", ses)
        self.assertIn("param=/usr/lib/xorg/Xorg\nparam=-config\n", ses)
        self.assertEqual(self.run_step(d).returncode, 0)
        self.assertEqual((self.read(d, "xrdp.ini"), self.read(d, "44helper-key.pem")), (ini, key))
        self.assertEqual(self.read(d, "xrdp.ini.44helper-orig"), XRDP)
        self.assertEqual(os.stat(d + "/44helper-key.pem").st_mode & 0o777, 0o640)
        self.assertEqual(subprocess.run(["sh", "-n", d + "/44helper-startwm.sh"]).returncode, 0)

    def test_an_unknown_settings_file_stops_before_the_certificate(self):
        d = self.folder(sesman="[Globals]\n")
        r = self.run_step(d)
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAIL", r.stdout)
        self.assertFalse(os.path.exists(d + "/44helper-cert.pem"))

    def test_it_waits_for_step_2(self):
        d = self.folder()
        os.unlink(d + "/dropin")
        self.assertIn("Run step 2", self.run_step(d).stdout)
        self.assertEqual(self.read(d, "xrdp.ini"), XRDP)


class Probe(unittest.TestCase):
    def serve(self, chosen, other_cert=False):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        for n in ("a", "b"):
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=" + n, "-keyout", f"{d}/{n}.key",
                            "-out", f"{d}/{n}.pem"], check=True, capture_output=True)
        srv = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(srv.close)
        used = "b" if other_cert else "a"
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(f"{d}/{used}.pem", f"{d}/{used}.key")

        def one():
            c, _ = srv.accept()
            c.recv(19)
            c.sendall(bytes.fromhex("030000130ed00000123400") + bytes([2, 0, 8, 0, chosen, 0, 0, 0]))
            try:
                ctx.wrap_socket(c, server_side=True).close()
            except OSError:
                pass
            c.close()
        t = threading.Thread(target=one, daemon=True)
        t.start()
        patched(self, _RA_PORT=srv.getsockname()[1], _RA_CERT=d + "/a.pem")
        got = h44._ra_rdp_probe("127.0.0.1")
        t.join(5)
        return got

    def test_encrypted_with_our_certificate(self):
        self.assertTrue(self.serve(1)[0])

    def test_plain_or_another_certificate_fails(self):
        self.assertFalse(self.serve(0)[0])
        ok, text = self.serve(1, other_cert=True)
        self.assertFalse(ok)
        self.assertIn("another certificate", text)

    def test_nothing_there(self):
        patched(self, _RA_CERT="/nonexistent/x")
        self.assertFalse(h44._ra_rdp_probe("127.0.0.1")[0])


class Checks(unittest.TestCase):
    def test_lan_addresses_only(self):
        text = ("2: eth0    inet 192.168.1.5/24 scope global eth0\n3: wg0    inet 10.9.0.2/24 scope global wg0\n"
                "4: eth1    inet 44.1.2.3/24 scope global eth1\n5: wlan0    inet 10.0.0.7/24 scope global wlan0\n")
        patched(self, _half_q=lambda argv, **k: (0, text))
        self.assertEqual(h44._ra_lan_ips(), ["192.168.1.5", "10.0.0.7"])

    def test_the_limit_must_be_loaded_and_enforced(self):
        good = "IPAddressDeny=::/0 0.0.0.0/0\nIPAddressAllow=127.0.0.0/8 192.168.0.0/16\nNeedDaemonReload=no"
        for text, works, want in ((good, 0, "ok"), (good, 3, "fail"), (good, 4, "fail"), (good, -1, "fail"), (good.replace("=no", "=yes"), 0, "fail"),
                                  (good.replace("192.168.0.0/16", "0.0.0.0/0"), 0, "fail"), ("IPAddressDeny=\nIPAddressAllow=", 0, "fail")):
            with mock.patch.multiple(h44, _half_q=lambda argv, t=text, **k: (0, t), _ra_filter_rc=lambda w=works: w):
                self.assertEqual(h44._ra_test_lan()["status"], want, text)

    def test_users(self):
        self.assertEqual(h44._ra_user_chk([])["status"], "fail")
        self.assertIn("sudo passwd pi", h44._ra_user_chk([{"name": "pi", "password": False}])["detail"])
        self.assertEqual(h44._ra_user_chk([{"name": "pi", "password": True}])["status"], "ok")

    def test_the_test_card_runs_on_a_node_without_xrdp(self):
        res = h44.action_ra_test()
        self.assertFalse(res["ok"])
        self.assertEqual([c["title"] for c in res["checks"]], ["Services", "Connection", "Desktop and login settings", "Login user", "Firewall", "Local network only", "Phone desktop"])


class Page(unittest.TestCase):
    def test_no_name_of_the_tab_it_is_made_from_is_left(self):
        self.assertEqual(re.findall(r"\bcr[A-Z]\w*|\b_cr[A-Z]\w*|['\"]cr['_-]|/api/cr|Ampersand", h44._JS_REMOTE), [])

    def test_every_element_the_page_uses_is_there(self):
        html = h44._render_remote_panel()
        ids = set(re.findall(r"getElementById\('(ra-[a-z-]+)'\)", h44._JS_REMOTE)) | set(re.findall(r"ra(?:Pill|Rows)\('(ra-[a-z-]+)'", h44._JS_REMOTE))
        for i in ids - {"ra-purge-summary"}:
            self.assertIn(f'id="{i}"', html)


class InstallerMemory(unittest.TestCase):
    def test_the_installer_is_gone_before_the_service_starts(self):
        for rc, want in ((0, "Installation complete!"), (1, "failed: no luck")):
            with self.subTest(rc=rc), tempfile.TemporaryDirectory() as d:
                stub = os.path.join(d, "systemctl")
                with open(stub, "w") as f:
                    f.write("#!/bin/sh\necho \"$*\" > %s/args\ngrep VmRSS /proc/$PPID/status > %s/mem\necho no luck >&2\nexit %d\n" % (d, d, rc))
                os.chmod(stub, 0o755)
                r = subprocess.run([sys.executable, "-c", h44._INSTALL_RESTART_CODE],
                                   env={"PATH": d + ":/usr/bin:/bin"}, capture_output=True, text=True, timeout=20)
                self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
                self.assertIn(want, r.stdout)
                self.assertEqual(open(os.path.join(d, "args")).read().strip(), "restart 44helper.service")
                self.assertLess(int(open(os.path.join(d, "mem")).read().split()[1]), 40000)

    def test_the_last_thing_the_installer_does_is_replace_itself(self):
        import inspect
        body = inspect.getsource(h44.install_service)
        self.assertNotIn('"restart"', body)
        self.assertLess(body.index('"enable"'), body.index("os.execv("))


if __name__ == "__main__":
    unittest.main()
