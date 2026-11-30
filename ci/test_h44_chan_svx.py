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
    "dpkg-query": "#!/bin/bash\n[ -n \"$FAKE_ASL3\" ] && printf 'install ok installed' || exit 1\n",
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

    def test_an_apt_failure_is_passed_on(self):
        data = b"pretend package"
        with open(self.src, "wb") as f:
            f.write(data)
        rc, out, _ = self.run_cmd("trixie", "amd64", pin=hashlib.sha256(data).hexdigest(), FAKE_APT_RC="100")
        self.assertEqual(rc, 100)
        self.assertNotIn("not loaded yet", out)


class ChanSvxCheckCommand(unittest.TestCase):
    def test_check_changes_nothing_and_always_succeeds(self):
        r = subprocess.run(["bash", "-c", h._SVX_CHAN_CHECK_CMD], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Verdict:", r.stdout)
        for word in ("sudo ", "apt install", "dpkg -i", "wget", "tee ", " > /etc"):
            self.assertNotIn(word, h._SVX_CHAN_CHECK_CMD)


if __name__ == "__main__":
    unittest.main()
