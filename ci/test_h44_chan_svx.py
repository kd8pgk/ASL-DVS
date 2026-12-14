import glob
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("h44_chan_svx_under_test", newest("44helper_v[0-9]*.py"))
h = importlib.util.module_from_spec(spec)
sys.modules["h44_chan_svx_under_test"] = h
spec.loader.exec_module(h)

STUBS = {
    "dpkg-query": "#!/bin/bash\n[ -n \"$FAKE_ASL3\" ] || exit 1\n"
                  "case \"$*\" in *Version*) printf '%s' \"$FAKE_ASL3_VERSION\";; *) printf 'install ok installed';; esac\n",
    "wget": "#!/bin/bash\nout=; while [ $# -gt 0 ]; do [ \"$1\" = -O ] && out=$2; url=$1; shift; done\n"
            "echo \"$url\" >> \"$FAKE_LOG\"; [ -n \"$FAKE_WGET_FAIL\" ] && exit 4; cp \"$FAKE_SRC\" \"$out\"\n",
    "sudo": "#!/bin/bash\necho \"$*\" >> \"$FAKE_LOG\"; exit \"${FAKE_APT_RC:-0}\"\n",
    "dpkg": "#!/bin/bash\necho \"$FAKE_ARCH\"\n",
}


def steps(mode, distro):
    return {s["id"]: s for s in h._ASL3_SCRIPTS[mode][distro]}


class ChanSvxSteps(unittest.TestCase):
    def test_both_distros_list_the_steps_in_order(self):
        for distro in ("bookworm", "trixie"):
            ids = [s["id"] for s in h._ASL3_SCRIPTS["install"][distro]]
            self.assertLess(ids.index("install_node_utils"), ids.index("svx_chan_check"))
            self.assertEqual(ids.index("svx_chan_install"), ids.index("svx_chan_check") + 1)
            self.assertLess(ids.index("svx_chan_install"), ids.index("install_appliance"))
            nums = [s["num"] for s in h._ASL3_SCRIPTS["install"][distro]]
            self.assertEqual(nums, list(range(1, len(nums) + 1)))

    def test_install_step_asks_first_and_names_the_source(self):
        st = steps("install", "bookworm")["svx_chan_install"]
        self.assertIn("third-party", st["confirm_text"])
        self.assertNotIn("manual", st)
        self.assertIn("raw.githubusercontent.com/f5vmr/asl-chan-svx/", st["cmd"])

    def test_not_in_the_bundle_install_plan(self):
        for ids in h._BLD_INSTALL_STEPS.values():
            self.assertFalse([i for i in ids if i.startswith("svx_chan")])

    def test_purge_removes_the_package(self):
        cmd = steps("purge", "trixie")["purge_packages"]["cmd"]
        self.assertIn("asl3-chan-svx", cmd)

    def test_purge_can_remove_the_connection_file_but_never_by_itself(self):
        st = steps("purge", "trixie")["purge_svx_conf"]
        self.assertIs(st["auto"], False)
        self.assertEqual(st["cmd"].split(" && ")[0], "sudo rm -f /etc/asterisk/svx.conf /etc/asterisk/svx.conf.44h-*")
        ids = [x["id"] for x in h._ASL3_SCRIPTS["purge"]["trixie"]]
        self.assertLess(ids.index("asl3_cleanup_report"), ids.index("purge_svx_conf"))
        self.assertLess(ids.index("purge_svx_conf"), ids.index("purge_config"))

    def test_download_is_pinned_to_a_commit_and_every_build_has_a_hash(self):
        self.assertRegex(h._SVX_CHAN_COMMIT, r"^[0-9a-f]{40}$")
        self.assertEqual(sorted(h._SVX_CHAN_SHA256),
                         [("bookworm", "amd64"), ("bookworm", "arm64"), ("trixie", "amd64"), ("trixie", "arm64")])
        for (cn, ar), sha in h._SVX_CHAN_SHA256.items():
            self.assertRegex(sha, r"^[0-9a-f]{64}$")
            self.assertIn(f"{cn}-{ar}) sha={sha};;", h._SVX_CHAN_INSTALL_CMD)
        self.assertEqual(len(set(h._SVX_CHAN_SHA256.values())), 4)


@unittest.skipUnless(shutil.which("bash"), "bash not installed")
class ChanSvxInstallCommand(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = os.path.join(self.tmp.name, "bin")
        os.makedirs(self.bin)
        for name, body in STUBS.items():
            with open(os.path.join(self.bin, name), "w") as f:
                f.write(body)
            os.chmod(os.path.join(self.bin, name), 0o755)
        self.log = os.path.join(self.tmp.name, "log")
        self.src = os.path.join(self.tmp.name, "src.deb")
        with open(self.src, "wb") as f:
            f.write(b"not the pinned package")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cmd(self, codename, arch, asl3=True, pin=None, **extra):
        osr = os.path.join(self.tmp.name, "os-release")
        with open(osr, "w") as f:
            f.write(f"VERSION_CODENAME={codename}\n")
        script = h._SVX_CHAN_INSTALL_CMD.replace("/etc/os-release", osr)
        if pin:
            script = script.replace(h._SVX_CHAN_SHA256[(codename, arch)], pin)
        env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"], FAKE_ARCH=arch,
                   FAKE_LOG=self.log, FAKE_SRC=self.src, **extra)
        if asl3:
            env["FAKE_ASL3"] = "1"
        r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=env, timeout=60)
        logged = ""
        if os.path.exists(self.log):
            with open(self.log) as f:
                logged = f.read()
        return r.returncode, r.stdout + r.stderr, logged

    def test_syntax(self):
        for cmd in (h._SVX_CHAN_INSTALL_CMD, h._SVX_CHAN_CHECK_CMD):
            self.assertEqual(subprocess.run(["bash", "-n", "-c", cmd]).returncode, 0)

    def test_refuses_other_systems_without_downloading(self):
        for codename, arch in (("noble", "amd64"), ("bookworm", "armhf"), ("trixie", "i386")):
            rc, out, logged = self.run_cmd(codename, arch)
            self.assertEqual(rc, 1, (codename, arch))
            self.assertIn("Nothing was changed", out)
            self.assertEqual(logged, "")
        rc, out, _ = self.run_cmd("bookworm", "armhf")
        self.assertIn("64-bit", out)

    def test_needs_asl3_first(self):
        rc, out, logged = self.run_cmd("trixie", "arm64", asl3=False)
        self.assertEqual(rc, 1)
        self.assertIn("asl3-asterisk is not installed", out)
        self.assertEqual(logged, "")

    def test_failed_download_installs_nothing(self):
        rc, out, logged = self.run_cmd("bookworm", "arm64", FAKE_WGET_FAIL="1")
        self.assertEqual(rc, 1)
        self.assertIn("Download failed", out)
        self.assertNotIn("apt install", logged)

    def test_wrong_hash_is_not_installed(self):
        rc, out, logged = self.run_cmd("bookworm", "arm64")
        self.assertEqual(rc, 1)
        self.assertIn("does not match the SHA-256", out)
        self.assertNotIn("apt install", logged)

    def test_matching_file_goes_to_apt_and_the_temp_folder_is_removed(self):
        data = b"pretend package"
        with open(self.src, "wb") as f:
            f.write(data)
        pin = hashlib.sha256(data).hexdigest()
        rc, out, logged = self.run_cmd("bookworm", "arm64", pin=pin)
        self.assertEqual(rc, 0, out)
        self.assertIn("apt install -y", logged)
        self.assertIn("asl3-chan-svx_" + h._SVX_CHAN_VERSION + "~bookworm_arm64.deb", logged)
        self.assertIn("%7Ebookworm_arm64.deb", logged)
        folder = re.search(r"(/\S+)/asl3-chan-svx_", logged).group(1)
        self.assertFalse(os.path.exists(folder))
        self.assertIn("not loaded yet", out)

    def test_an_old_asl3_warns_and_still_installs(self):
        data = b"pretend package"
        with open(self.src, "wb") as f:
            f.write(data)
        rc, out, logged = self.run_cmd("bookworm", "arm64", pin=hashlib.sha256(data).hexdigest(),
                                       FAKE_ASL3_VERSION="2:20.11.0+asl3-3.2.0-2.deb12")
        self.assertEqual(rc, 0, out)
        self.assertIn("WARNING: this node runs AllStarLink 3.2.0 on Asterisk 20", out)
        self.assertIn("apt install -y", logged)

    def test_an_apt_failure_is_passed_on(self):
        data = b"pretend package"
        with open(self.src, "wb") as f:
            f.write(data)
        rc, out, _ = self.run_cmd("trixie", "amd64", pin=hashlib.sha256(data).hexdigest(), FAKE_APT_RC="100")
        self.assertEqual(rc, 100)
        self.assertNotIn("not loaded yet", out)


@unittest.skipUnless(shutil.which("bash"), "bash not installed")
class ChanSvxOldAsl(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = os.path.join(self.tmp.name, "bin")
        os.makedirs(self.bin)
        with open(os.path.join(self.bin, "dpkg-query"), "w") as f:
            f.write(STUBS["dpkg-query"])
        os.chmod(os.path.join(self.bin, "dpkg-query"), 0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def warn(self, version):
        env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"], FAKE_ASL3="1",
                   FAKE_ASL3_VERSION=version)
        r = subprocess.run(["bash", "-c", h._SVX_CHAN_OLD_ASL + "true"], capture_output=True, text=True,
                           env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_asterisk_20_releases_get_the_warning(self):
        for version, rel in (("2:20.11.0+asl3-3.2.0-2.deb12", "3.2.0"), ("2:20.8.1+asl3-3.0.0-1.deb12", "3.0.0")):
            out = self.warn(version)
            self.assertIn("WARNING", out, version)
            self.assertIn("AllStarLink " + rel + " on Asterisk 20", out)
            self.assertIn("3.3", out)

    def test_asterisk_22_releases_and_odd_versions_get_none(self):
        for version in ("2:22.2.0+asl3-3.3.0-2.deb12", "2:22.10.1+asl3-3.10.9-1.deb13", "", "weird"):
            self.assertEqual(self.warn(version), "", version)

    def test_both_steps_carry_the_warning_and_install_still_goes_on(self):
        self.assertIn(h._SVX_CHAN_OLD_ASL, h._SVX_CHAN_CHECK_CMD)
        self.assertIn(h._SVX_CHAN_OLD_ASL, h._SVX_CHAN_INSTALL_CMD)
        self.assertNotIn("exit", h._SVX_CHAN_OLD_ASL)


class ChanSvxCheckCommand(unittest.TestCase):
    def test_check_changes_nothing_and_always_succeeds(self):
        r = subprocess.run(["bash", "-c", h._SVX_CHAN_CHECK_CMD], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Verdict:", r.stdout)
        for word in ("sudo ", "apt install", "dpkg -i", "wget", "tee ", " > /etc"):
            self.assertNotIn(word, h._SVX_CHAN_CHECK_CMD)


SAMPLE_CONF = "[1999]\nhost = old.example.org\nport = 5300\nlogin = OLD-N\npassword = oldpw12\ncallsign = OLD\ntg = 1\nrx_gain = 3\n"


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.ast = os.path.join(self.root, "asterisk")
        os.makedirs(self.ast)
        self.lib = os.path.join(self.root, "lib")
        self.svxdir = os.path.join(self.root, "svxlink")

    def tearDown(self):
        self.tmp.cleanup()

    def path(self, name):
        return os.path.join(self.ast, name)

    def put(self, name, text):
        with open(self.path(name), "w") as f:
            f.write(text)

    def get(self, name):
        with open(self.path(name)) as f:
            return f.read()

    def adapt(self, text):
        return (text.replace("/etc/asterisk", self.ast).replace("/usr/lib", self.lib)
                .replace("/usr/local/etc/svxlink", self.svxdir)
                .replace('pwd.getpwnam("asterisk")', "pwd.getpwuid(os.getuid())"))

    def backups(self, name):
        return [x for x in os.listdir(self.ast) if x.startswith(name + ".44h-")]


class ChanSvxConfScript(Sandbox):
    VALUES = dict(SECTION="1999", HOST="reflector.example.org", PORT="5300", LOGIN="mycall-n", KEY="Secret-Key9",
                  CALL="mycall", TG="24016", MON="")

    def run_py(self, **over):
        env = dict(os.environ, **dict(self.VALUES, **over))
        return subprocess.run([sys.executable, "-I", "-c", self.adapt(h._SVX_CHAN_CONF_PY)], capture_output=True,
                              text=True, env=env, timeout=60)

    def test_new_file_from_nothing(self):
        self.put("svx.conf.sample", "; sample\n")
        r = self.run_py()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = self.get("svx.conf")
        for line in ("[1999]", "host     = reflector.example.org", "port     = 5300", "login    = MYCALL-N",
                     "password = Secret-Key9", "callsign = MYCALL", "tg       = 24016"):
            self.assertIn(line, text.splitlines())
        self.assertNotIn("monitor", text)
        self.assertEqual(os.stat(self.path("svx.conf")).st_mode & 0o777, 0o640)
        self.assertNotIn("Secret-Key9", r.stdout + r.stderr)
        self.assertIn("Password: set (11 characters, not shown)", r.stdout)
        self.assertEqual(self.backups("svx.conf"), [])
        self.assertIn("no [1999] node stanza", r.stdout)

    def test_existing_section_keeps_tuning_and_other_sections(self):
        self.put("svx.conf", SAMPLE_CONF + "\n[1998]\nhost = a.example.org\nlogin = OTHER-N\ntg = 7\n")
        self.put("rpt.conf", "[1999]\nrxchannel = SVX/1999\n")
        r = self.run_py(MON="24020,9990")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = self.get("svx.conf")
        self.assertIn("rx_gain = 3", text)
        self.assertIn("host     = reflector.example.org", text)
        self.assertIn("monitor  = 24020, 9990", text)
        self.assertNotIn("old.example.org", text)
        self.assertIn("[1998]\nhost = a.example.org\nlogin = OTHER-N\ntg = 7", text)
        self.assertEqual(len(self.backups("svx.conf")), 1)
        with open(self.path(self.backups("svx.conf")[0])) as f:
            self.assertEqual(f.read(), SAMPLE_CONF + "\n[1998]\nhost = a.example.org\nlogin = OTHER-N\ntg = 7\n")
        self.assertNotIn("no [1999] node stanza", r.stdout)
        self.assertNotIn("Secret-Key9", r.stdout + r.stderr)

    def test_blank_monitor_removes_the_line_and_rerun_is_stable(self):
        self.put("svx.conf", SAMPLE_CONF + "monitor = 5, 6\n")
        self.assertEqual(self.run_py().returncode, 0)
        first = self.get("svx.conf")
        self.assertNotIn("monitor", first)
        self.assertEqual(self.run_py().returncode, 0)
        self.assertEqual(self.get("svx.conf"), first)

    def test_a_second_section_is_added(self):
        self.put("svx.conf", SAMPLE_CONF)
        r = self.run_py(SECTION="1998", LOGIN="second-n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = self.get("svx.conf")
        self.assertIn("[1999]", text)
        self.assertIn("[1998]\nhost     = reflector.example.org", text)
        self.assertIn("Added section to", r.stdout)

    def test_a_login_used_elsewhere_is_refused(self):
        self.put("svx.conf", SAMPLE_CONF)
        r = self.run_py(SECTION="1998", LOGIN="old-n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("already used by section [1999]", r.stdout)
        self.assertEqual(self.get("svx.conf"), SAMPLE_CONF)
        self.assertEqual(self.backups("svx.conf"), [])

    def test_two_runs_in_one_second_keep_both_backups(self):
        self.put("svx.conf.sample", "; sample\n")
        self.put("svx.conf", SAMPLE_CONF)
        for _ in range(3):
            self.assertEqual(ChanSvxConfScript.run_py(self, TG="5").returncode, 0)
        self.assertEqual(len(self.backups("svx.conf")), 3)

    def test_needs_the_package(self):
        r = self.run_py()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Run the chan_svx install step first", r.stdout)
        self.assertFalse(os.path.exists(self.path("svx.conf")))

    def test_whole_step_through_its_own_command(self):
        self.put("svx.conf.sample", "; sample\n")
        step = steps("install", "trixie")["svx_chan_conf"]
        fields = {"node": "1999", "svx_host": "reflector.example.org", "refl_port": "5300", "svx_login": "mycall-n",
                  "refl_key": "Secret-Key9", "callsign": "mycall", "refl_tg": "24016", "svx_monitor": "24020,9990"}
        cmd, why = h._step_command(step, fields)
        self.assertEqual(why, "")
        bin_dir = os.path.join(self.root, "bin")
        os.makedirs(bin_dir)
        with open(os.path.join(bin_dir, "sudo"), "w") as f:
            f.write("#!/bin/bash\nexec \"$@\"\n")
        os.chmod(os.path.join(bin_dir, "sudo"), 0o755)
        env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ["PATH"])
        r = subprocess.run(["bash", "-c", self.adapt(cmd)], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("monitor  = 24020, 9990", self.get("svx.conf"))
        self.assertIn("login    = MYCALL-N", self.get("svx.conf"))

    def test_the_form_refuses_what_could_break_the_command(self):
        step = steps("install", "bookworm")["svx_chan_conf"]
        good = {"node": "1999", "svx_host": "reflector.example.org", "refl_port": "5300", "svx_login": "MYCALL-N",
                "refl_key": "Secret-Key9", "callsign": "MYCALL", "refl_tg": "24016", "svx_monitor": ""}
        for field, bad in (("svx_host", "a.org; reboot"), ("svx_host", "host:5300"), ("svx_login", "A B"),
                           ("refl_key", "it's-a-key"), ("refl_key", "short"), ("svx_monitor", "24020, 9990"),
                           ("svx_monitor", "1;2"), ("node", "19 99")):
            cmd, why = h._step_command(step, dict(good, **{field: bad}))
            self.assertEqual(cmd, "", (field, bad))
            self.assertTrue(why, (field, bad))

    def test_password_field_is_hidden_and_not_prefilled_from_svxlink(self):
        step = steps("install", "bookworm")["svx_chan_conf"]
        pw = [f for f in step["fields"] if f["id"] == "refl_key"][0]
        self.assertEqual(pw["type"], "password")
        self.assertNotIn(("svx_chan_conf", "refl_key"), h._BLD_PREFILL_STEP)


class ChanSvxEnableScript(Sandbox):
    def setUp(self):
        super().setUp()
        d = os.path.join(self.lib, "aarch64-linux-gnu", "asterisk", "modules")
        os.makedirs(d)
        with open(os.path.join(d, "chan_svx.so"), "wb") as f:
            f.write(b"x")

    def run_py(self):
        return subprocess.run([sys.executable, "-I", "-c", self.adapt(h._SVX_CHAN_ENABLE_PY)], capture_output=True,
                              text=True, timeout=60)

    def test_uncomments_the_packages_line_in_place(self):
        self.put("modules.conf", "[modules]\nautoload = no\n\n; --- chan_svx (added by asl3-chan-svx; uncomment) ---\n"
                                 "; load = chan_svx.so\nload = app_rpt.so\n")
        r = self.run_py()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.get("modules.conf").splitlines().count("load = chan_svx.so"), 1)
        self.assertNotIn("; load = chan_svx.so", self.get("modules.conf"))
        self.assertEqual(len(self.backups("modules.conf")), 1)
        again = self.run_py()
        self.assertEqual(again.returncode, 0)
        self.assertIn("Nothing to change", again.stdout)
        self.assertEqual(len(self.backups("modules.conf")), 1)

    def test_line_disabled_by_removal_comes_back_clean(self):
        self.put("modules.conf", "[modules]\n; load = chan_svx.so   ; disabled: asl3-chan-svx removed\n")
        self.assertEqual(self.run_py().returncode, 0)
        self.assertEqual(self.get("modules.conf"), "[modules]\nload = chan_svx.so\n")

    def test_adds_the_line_inside_modules_when_there_is_none(self):
        self.put("modules.conf", "[global]\nx = 1\n[modules]\nautoload = no\n")
        self.assertEqual(self.run_py().returncode, 0)
        self.assertEqual(self.get("modules.conf"), "[global]\nx = 1\n[modules]\nload = chan_svx.so\nautoload = no\n")

    def test_a_noload_line_is_turned_off(self):
        self.put("modules.conf", "[modules]\nnoload = chan_svx.so\n")
        self.assertEqual(self.run_py().returncode, 0)
        text = self.get("modules.conf")
        self.assertIn("; noload = chan_svx.so", text)
        self.assertIn("\nload = chan_svx.so\n", text)

    def test_already_loading_changes_nothing(self):
        self.put("modules.conf", "[modules]\nload => chan_svx.so\n")
        r = self.run_py()
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.get("modules.conf"), "[modules]\nload => chan_svx.so\n")
        self.assertEqual(self.backups("modules.conf"), [])

    def test_refuses_without_the_module_or_a_modules_section(self):
        self.put("modules.conf", "[global]\n")
        r = self.run_py()
        self.assertEqual(r.returncode, 1)
        self.assertIn("no [modules] section", r.stdout)
        shutil.rmtree(self.lib)
        r = self.run_py()
        self.assertEqual(r.returncode, 1)
        self.assertIn("not installed", r.stdout)
        self.assertEqual(self.get("modules.conf"), "[global]\n")

    def test_the_step_is_listed_after_the_config_step(self):
        ids = [s["id"] for s in h._ASL3_SCRIPTS["install"]["trixie"]]
        self.assertEqual(ids[ids.index("svx_chan_install") + 1:ids.index("svx_chan_install") + 3],
                         ["svx_chan_conf", "svx_chan_enable"])
        self.assertLess(ids.index("svx_chan_enable"), ids.index("install_appliance"))


RPT_CONF = ("[general]\nx = 1\n\n[1999](node-main)\nrxchannel = USRP/127.0.0.1:34001:32001   ; bridge\nduplex = 0\n\n"
            "[1998](node-main)\nrxchannel = SimpleUSB/usb\nhangtime = 100\n\n[19990]\nrxchannel = Local/pseudo\n"
            "\n[2000](node-main)\nduplex = 1\n\n[nodes]\n1999 = radio@127.0.0.1/1999,NONE\n")


class Wired(Sandbox):
    def setUp(self):
        super().setUp()
        self.put("svx.conf", SAMPLE_CONF + "\n[1998]\nhost = b.example.org\nlogin = B-N\n\n[2000]\nhost = c.example.org\nlogin = C-N\n")
        self.put("modules.conf", "[modules]\nautoload = no\nload = chan_svx.so\n")
        self.put("rpt.conf", RPT_CONF)

        self.sbin = os.path.join(self.root, "sbin")
        os.makedirs(self.sbin)
        with open(os.path.join(self.sbin, "systemctl"), "w") as f:
            f.write("#!/bin/bash\n[ \"$1 $3\" = \"is-active svxlink-usrp\" ] && [ -n \"$FAKE_USRP_ACTIVE\" ] && exit 0\nexit 3\n")
        os.chmod(os.path.join(self.sbin, "systemctl"), 0o755)

    def run_py(self, source, node, active=False):
        env = dict(os.environ, NODE=node, PATH=self.sbin + os.pathsep + os.environ["PATH"])
        if active:
            env["FAKE_USRP_ACTIVE"] = "1"
        return subprocess.run([sys.executable, "-I", "-c", self.adapt(source)], capture_output=True, text=True,
                              env=env, timeout=60)


class ChanSvxRptScript(Wired):
    def go(self, node="1999"):
        return self.run_py(h._SVX_CHAN_RPT_PY, node)

    def test_replaces_the_rxchannel_and_keeps_the_old_one_as_a_marked_comment(self):
        before = os.stat(self.path("rpt.conf")).st_mode
        r = self.go()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = self.get("rpt.conf")
        self.assertIn("[1999](node-main)\n; rxchannel = USRP/127.0.0.1:34001:32001   ; bridge   "
                      + h._SVX_CHAN_MARK + "\nrxchannel = SVX/1999\nduplex = 0\n", text)
        self.assertIn("[1998](node-main)\nrxchannel = SimpleUSB/usb\n", text)
        self.assertIn("[19990]\nrxchannel = Local/pseudo\n", text)
        self.assertEqual(text.count("SVX/"), 1)
        self.assertEqual(len(self.backups("rpt.conf")), 1)
        self.assertEqual(os.stat(self.path("rpt.conf")).st_mode, before)
        self.assertIn("applies at its next restart", r.stdout)

    def test_warns_when_the_usrp_bridge_is_replaced_while_svxlink_usrp_runs(self):
        r = self.run_py(h._SVX_CHAN_RPT_PY, "1999", active=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Warning: this node used the USRP bridge (USRP/127.0.0.1:34001:32001)", r.stdout)
        self.assertIn("sudo systemctl disable --now svxlink-usrp", r.stdout)
        self.assertIn("rxchannel = SVX/1999", self.get("rpt.conf"))

    def test_no_warning_when_svxlink_usrp_is_not_running(self):
        r = self.run_py(h._SVX_CHAN_RPT_PY, "1999", active=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Warning", r.stdout)

    def test_no_stop_warning_for_a_node_that_was_not_on_the_bridge(self):
        r = self.run_py(h._SVX_CHAN_RPT_PY, "1998", active=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("USRP bridge", r.stdout)

    def test_warns_when_both_log_in_with_the_same_reflector_login(self):
        os.makedirs(self.svxdir)
        with open(os.path.join(self.svxdir, "svxlink.conf"), "w") as f:
            f.write('[ReflectorLogic]\nCALLSIGN="old-n"\nHOSTS=r.example.org\n')
        r = self.run_py(h._SVX_CHAN_RPT_PY, "1998", active=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("same login", r.stdout)
        r = self.run_py(h._SVX_CHAN_RPT_PY, "1999", active=True)
        self.assertIn("logs in to its reflector as OLD-N, the same login", r.stdout)
        os.remove(os.path.join(self.svxdir, "svxlink.conf"))
        self.put("svx.conf", self.get("svx.conf").replace("login = OLD-N", "login = NEW-N"))
        self.put("rpt.conf", RPT_CONF)
        self.assertNotIn("same login", self.run_py(h._SVX_CHAN_RPT_PY, "1999", active=True).stdout)

    def test_a_node_with_a_radio_interface_is_told_what_it_loses(self):
        r = self.go("1998")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SimpleUSB/usb", r.stdout)
        self.assertIn("no longer listens to or keys", r.stdout)

    def test_a_stanza_without_rxchannel_gets_one_at_its_end(self):
        r = self.go("2000")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("[2000](node-main)\nduplex = 1\nrxchannel = SVX/2000\n\n[nodes]", self.get("rpt.conf"))

    def test_running_it_again_changes_nothing(self):
        self.go()
        first = self.get("rpt.conf")
        r = self.go()
        self.assertEqual(r.returncode, 0)
        self.assertIn("Nothing to change", r.stdout)
        self.assertEqual(self.get("rpt.conf"), first)
        self.assertEqual(len(self.backups("rpt.conf")), 1)

    def test_refuses_and_changes_nothing_when_something_is_missing(self):
        self.put("svx.conf", SAMPLE_CONF + "[1997]\nhost = x\n")
        r = self.go("1997")
        self.assertEqual(r.returncode, 1)
        self.assertIn("has no [1997] node stanza", r.stdout)
        self.put("svx.conf", "[1500]\nhost = x\n")
        r = self.go("1999")
        self.assertEqual(r.returncode, 1)
        self.assertIn("svx.conf has no [1999] section", r.stdout)
        self.put("svx.conf", SAMPLE_CONF)
        self.put("modules.conf", "[modules]\n; load = chan_svx.so\n")
        r = self.go("1999")
        self.assertEqual(r.returncode, 1)
        self.assertIn("does not load chan_svx", r.stdout)
        self.assertEqual(self.get("rpt.conf"), RPT_CONF)
        self.assertEqual(self.backups("rpt.conf"), [])

    def test_the_form_step_runs_through_its_own_command(self):
        step = steps("install", "bookworm")["svx_chan_rpt"]
        cmd, why = h._step_command(step, {"node": "1999"})
        self.assertEqual(why, "")
        bin_dir = os.path.join(self.root, "bin")
        os.makedirs(bin_dir)
        with open(os.path.join(bin_dir, "sudo"), "w") as f:
            f.write("#!/bin/bash\nexec \"$@\"\n")
        os.chmod(os.path.join(bin_dir, "sudo"), 0o755)
        env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ["PATH"])
        r = subprocess.run(["bash", "-c", self.adapt(cmd)], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("rxchannel = SVX/1999", self.get("rpt.conf"))
        for bad in ("19 99", "1999; reboot", "", "abc"):
            self.assertEqual(h._step_command(step, {"node": bad})[0], "", bad)
        self.assertIn("Nothing changes until Asterisk is restarted", step["confirm_text"])


class ChanSvxBackScript(Wired):
    def test_round_trip_gives_back_the_original_text(self):
        self.assertEqual(self.run_py(h._SVX_CHAN_RPT_PY, "1999").returncode, 0)
        self.assertEqual(self.run_py(h._SVX_CHAN_RPT_PY, "1998").returncode, 0)
        r = self.run_py(h._SVX_CHAN_BACK_PY, "1999")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = self.get("rpt.conf")
        self.assertIn("[1999](node-main)\nrxchannel = USRP/127.0.0.1:34001:32001   ; bridge\nduplex = 0\n", text)
        self.assertNotIn("SVX/1999", text)
        self.assertIn("SVX/1998", text)
        r = self.run_py(h._SVX_CHAN_BACK_PY, "")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.get("rpt.conf"), RPT_CONF)

    def test_nothing_saved_means_nothing_changed(self):
        r = self.run_py(h._SVX_CHAN_BACK_PY, "")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Nothing to switch back", r.stdout)
        self.assertEqual(self.get("rpt.conf"), RPT_CONF)
        self.assertEqual(self.backups("rpt.conf"), [])
        self.put("rpt.conf", "[1999]\nrxchannel = SVX/1999\n")
        r = self.run_py(h._SVX_CHAN_BACK_PY, "1999")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.get("rpt.conf"), "[1999]\nrxchannel = SVX/1999\n")

    def test_no_rpt_conf_is_not_an_error(self):
        os.remove(self.path("rpt.conf"))
        r = self.run_py(h._SVX_CHAN_BACK_PY, "")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Nothing to switch back", r.stdout)

    def test_uninstall_switches_back_first_and_by_itself(self):
        first = h._ASL3_SCRIPTS["purge"]["trixie"][0]
        self.assertEqual(first["id"], "purge_svx_back")
        self.assertNotIn("fields", first)
        self.assertNotIn("auto", first)
        self.assertEqual(first["cmd"], h._svx_chan_back_cmd(""))
        self.assertIn("NODE=''", first["cmd"])


class ChanSvxVerifyCommand(Sandbox):
    ASTERISK = (
        "#!/bin/bash\ncase \"$2\" in\n"
        "'core show version') printf '%s\\n' \"$FAKE_VERSION\";;\n"
        "'module show like chan_svx') printf '%s\\n' \"$FAKE_MODULE\";;\n"
        "'svx show') printf '%s\\n' \"$FAKE_SVX\";;\nesac\n")
    UP = "Module  Description  Use Count  Status\nchan_svx.so  SVX  1  Running\n1 modules loaded"
    DOWN = "Module  Description  Use Count  Status\n0 modules loaded"

    def setUp(self):
        super().setUp()
        self.bin = os.path.join(self.root, "bin")
        os.makedirs(self.bin)
        for name, body in (("sudo", "#!/bin/bash\nexec \"$@\"\n"), ("asterisk", self.ASTERISK)):
            with open(os.path.join(self.bin, name), "w") as f:
                f.write(body)
            os.chmod(os.path.join(self.bin, name), 0o755)

    def run_cmd(self, version="Asterisk 22.9.0 built by x", module=None, svx=""):
        env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"], FAKE_VERSION=version,
                   FAKE_MODULE=module or self.UP, FAKE_SVX=svx)
        r = subprocess.run(["bash", "-c", h._SVX_CHAN_VERIFY_CMD], capture_output=True, text=True, env=env, timeout=60)
        return r.returncode, r.stdout + r.stderr

    def test_connected(self):
        rc, out = self.run_cmd(svx="SVX/1999: r.example.org:5300 TG 24016 login 'W1ABC-N' — CONNECTED, tx idle")
        self.assertEqual(rc, 0, out)
        self.assertIn("Verdict: 1 of 1 connection(s) CONNECTED.", out)

    def test_one_of_two_is_enough_to_pass_but_is_counted(self):
        rc, out = self.run_cmd(svx="SVX/1999: a TG 1 — CONNECTED, tx idle\nSVX/1998: b TG 2 — DISCONNECTED")
        self.assertEqual(rc, 0, out)
        self.assertIn("1 of 2", out)

    def test_not_connected_yet(self):
        rc, out = self.run_cmd(svx="SVX/1999: r.example.org:5300 TG 24016 — DISCONNECTED")
        self.assertEqual(rc, 1)
        self.assertIn("none CONNECTED yet", out)

    def test_loaded_but_unused(self):
        rc, out = self.run_cmd(svx="")
        self.assertEqual(rc, 1)
        self.assertIn("no node uses it", out)

    def test_module_not_loaded(self):
        rc, out = self.run_cmd(module=self.DOWN)
        self.assertEqual(rc, 1)
        self.assertIn("chan_svx is NOT loaded", out)
        self.assertIn("compile-time options", out)

    def test_asterisk_not_answering(self):
        rc, out = self.run_cmd(version="Unable to connect to remote asterisk")
        self.assertEqual(rc, 1)
        self.assertIn("Asterisk is not answering", out)

    def test_it_only_reads_and_the_restart_is_valid_shell(self):
        for word in ("systemctl", "astres.sh", "core restart", " rm ", "tee ", "sed -i", "dpkg", "apt install"):
            self.assertNotIn(word, h._SVX_CHAN_VERIFY_CMD)
        self.assertEqual(subprocess.run(["bash", "-n", "-c", h._SVX_CHAN_RESTART_CMD]).returncode, 0)

    def test_the_new_steps_are_in_order_and_the_restart_asks_first(self):
        ids = [x["id"] for x in h._ASL3_SCRIPTS["install"]["bookworm"]]
        i = ids.index("svx_chan_enable")
        self.assertEqual(ids[i + 1:i + 5], ["svx_chan_rpt", "svx_chan_restart", "svx_chan_verify", "svx_chan_back"])
        self.assertLess(ids.index("svx_chan_back"), ids.index("install_appliance"))
        st = steps("install", "bookworm")
        self.assertIn("drop", st["svx_chan_restart"]["confirm_text"])
        self.assertNotIn("confirm_text", st["svx_chan_verify"])
        self.assertIn("astres.sh", st["svx_chan_restart"]["cmd"])


class ChanSvxExperimentalLabel(unittest.TestCase):
    def test_every_chan_svx_step_says_optional_and_experimental(self):
        for distro in ("bookworm", "trixie"):
            wanted = [x for x in h._ASL3_SCRIPTS["install"][distro] if x["id"].startswith("svx_chan_")]
            self.assertEqual(len(wanted), 8)
            for st in wanted:
                self.assertTrue(st["title"].startswith("(Optional, experimental) chan_svx:"), st["id"])
                self.assertTrue(st["note"].startswith("Experimental:"), st["id"])
                self.assertIn("spare node", st["note"], st["id"])
        purge = {x["id"]: x for x in h._ASL3_SCRIPTS["purge"]["trixie"]}
        self.assertTrue(purge["purge_svx_conf"]["title"].startswith("(Optional, experimental)"))

    def test_the_steps_that_change_the_node_say_experimental_when_they_ask(self):
        st = {x["id"]: x for x in h._ASL3_SCRIPTS["install"]["trixie"]}
        for sid in ("svx_chan_install", "svx_chan_rpt"):
            self.assertIn("Experimental.", st[sid]["confirm_text"], sid)

    def test_none_is_in_the_bundle_install_plan(self):
        for ids in h._BLD_INSTALL_STEPS.values():
            self.assertFalse([i for i in ids if "svx_chan" in i])


if __name__ == "__main__":
    unittest.main()
