import glob
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load():
    path = max(glob.glob(os.path.join(ROOT, "wifimon_v[0-9]*.py")),
               key=lambda f: [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]])
    spec = importlib.util.spec_from_file_location("wm_reset", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["wm_reset"] = mod
    spec.loader.exec_module(mod)
    return mod


wm = load()
FAKE_DPKG = """#!/bin/sh
echo "dpkg $*" >> "$FAKE/calls"
case "$*" in
  *--configure*) [ -e "$FAKE/stuck" ] || for p in "$FAKE"/pkg/*; do [ -e "$p" ] && grep -q bad "$p" || echo "install ok installed" > "$p"; done;;
  "-s "*) shift; [ -e "$FAKE/pkg/$1" ] && echo "Status: $(sed 's/ bad//' "$FAKE/pkg/$1")";;
  *--remove*) for p; do :; done; rm -f "$FAKE/pkg/$p";;
  --audit) grep -lE "unpacked|half" "$FAKE"/pkg/* 2>/dev/null | xargs -r -n1 basename;;
esac
exit 0
"""


class Reset(unittest.TestCase):
    def setUp(self):
        self.d = d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        for sub in ("bin", "pkg", "run", "archives", "lists"):
            os.mkdir(os.path.join(d, sub))
        for name, text in (("dpkg", FAKE_DPKG), ("apt-get", "#!/bin/sh\necho \"apt-get $*\" >> \"$FAKE/calls\"\nexit ${APT_RC:-0}\n")):
            with open(os.path.join(d, "bin", name), "w", encoding="utf-8") as f:
                f.write(text)
            os.chmod(os.path.join(d, "bin", name), 0o755)
        self.sub, self.spawned, self.real, self.now = "exited", [], subprocess.run, 1000.0
        jobs = {k: dict(v, log=os.path.join(d, "run", k + ".log")) for k, v in wm._JOBS.items()}
        for name, value in {"_INSTALL_DIR": os.path.join(d, "run"), "_JOBS": jobs, "_install_blocker": lambda: "",
                            "_apt_locked": lambda: False, "_volt_flag": lambda: False, "_pending": None, "_grace_until": None,
                            "_grace_start": mock.Mock(), "_run_text": lambda c, timeout=5: self.sub + "\n",
                            "_tool_present": lambda spec: False, "_firewall_name": lambda: "none"}.items():
            p = mock.patch.object(wm, name, value)
            p.start()
            self.addCleanup(p.stop)
        for target, name, value in ((wm.subprocess, "run", self.run_cmd), (wm.time, "sleep", self.nap), (wm.time, "time", lambda: self.now), (wm.threading, "Thread", self.thread)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.apt_rc = "0"
        self.cut = False
        for job in jobs.values():
            job["state"].update(running=False, rc=None, message="")
        self.addCleanup(self.free)

    def nap(self, secs):
        self.now += secs

    def free(self):
        self.assertTrue(wm._action_lock.acquire(blocking=False), "the action lock was left held")
        wm._action_lock.release()

    def thread(self, target=None, args=(), **kw):
        t = mock.Mock()
        t.start = lambda: target(*args)
        return t

    def run_cmd(self, cmd, **kw):
        if cmd[0] == "systemctl":
            return mock.Mock(returncode=0, stdout="failed\n", stderr="")
        if cmd[:2] == ["dpkg", "--audit"]:
            return mock.Mock(returncode=0, stdout="", stderr="")
        self.assertEqual(cmd[0], "systemd-run")
        script = cmd[-1]
        self.assertNotRegex(script.replace("$?", ""), r"\$")
        self.spawned.append(script)
        log = next(x.split("append:", 1)[1] for x in cmd if x.startswith("StandardOutput=append:"))
        if self.cut:
            script = "echo Unpacking"
        script = script.replace("/var/cache/apt/archives/partial", self.d + "/archives").replace("/var/lib/apt/lists/partial", self.d + "/lists")
        with open(log, "a", encoding="utf-8") as f:
            self.real(["/bin/sh", "-c", script], stdout=f, stderr=f, check=False,
                      env={"PATH": self.d + "/bin:/usr/bin:/bin", "FAKE": self.d, "APT_RC": self.apt_rc})
        return mock.Mock(returncode=0, stdout="", stderr="")

    def pkg(self, name, status=None):
        path = os.path.join(self.d, "pkg", name)
        if status:
            with open(path, "w", encoding="utf-8") as f:
                f.write(status + "\n")
        elif os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return f.read().strip()
        return None

    def test_a_good_install_offers_no_reset(self):
        self.assertFalse(wm._install_status()["can_reset"])
        self.assertTrue(wm._install_start(["iw"])[0])
        st = wm._install_status()
        self.assertEqual((st["job"]["message"], st["can_reset"]), ("Finished OK.", False))
        self.assertEqual(wm._job_reset("install")[0], 409)
        self.assertEqual(len(self.spawned), 1)

    def test_a_failed_install_is_cleaned_up(self):
        self.apt_rc = "100"
        self.assertTrue(wm._install_start(["iw", "rfkill"])[0])
        st = wm._install_status()
        self.assertEqual((st["job"]["message"], st["can_reset"]), ("Failed (exit 100). See the output.", True))
        self.pkg("iw", "install ok half-configured bad")
        self.pkg("rfkill", "install ok unpacked")
        self.pkg("openssl", "install ok installed")
        for sub in ("archives", "lists"):
            open(os.path.join(self.d, sub, "part"), "w").close()
        self.assertEqual(wm._job_reset("install")[0], 200)
        st = wm._install_status()
        self.assertEqual((st["job"]["message"], st["can_reset"], st["output"]), ("Reset done. You can start again.", False, ""))
        self.assertEqual((self.pkg("iw"), self.pkg("rfkill"), self.pkg("openssl")), (None, "install ok installed", "install ok installed"))
        self.assertEqual(os.listdir(self.d + "/archives") + os.listdir(self.d + "/lists"), [])

    def test_an_install_that_was_cut_off_can_be_reset_after_a_restart(self):
        self.cut = True
        self.assertTrue(wm._install_start(["iw"])[0])
        self.cut = False
        wm._JOBS["install"]["state"].update(message="", rc=None)
        self.assertTrue(wm._install_status()["can_reset"])
        self.pkg("iw", "install reinstreq half-installed bad")
        self.assertEqual(wm._job_reset("install")[0], 200)
        self.assertIsNone(self.pkg("iw"))

    def test_only_what_the_install_added_is_removed(self):
        self.apt_rc = "100"
        self.assertTrue(wm._install_start(["iw"])[0])
        self.pkg("openssl", "install ok half-configured bad")
        self.assertEqual(wm._job_reset("install")[0], 200)
        st = wm._install_status()
        self.assertIn("could not finish", st["job"]["message"])
        self.assertIn("openssl", st["output"])
        self.assertTrue(st["can_reset"])
        self.assertEqual(self.pkg("openssl"), "install ok half-configured bad")
        self.pkg("openssl", "install ok unpacked")
        self.pkg("iw", "install ok half-configured bad")
        self.assertEqual(wm._job_reset("install")[0], 200)
        self.assertIsNone(self.pkg("iw"))
        self.assertFalse(wm._install_status()["can_reset"])

    def test_a_driver_update_never_removes_firmware(self):
        self.apt_rc = "100"
        self.assertEqual(wm._drvj_start("refresh", None, False)[0], 200)
        self.assertTrue(wm._drvj_status()["can_reset"])
        self.assertFalse(wm._install_status()["can_reset"])
        self.pkg("firmware-realtek", "install ok half-configured bad")
        self.assertEqual(wm._job_reset("drivers")[0], 200)
        self.assertEqual(self.pkg("firmware-realtek"), "install ok half-configured bad")
        self.assertNotIn("--remove", self.spawned[-1])

    def test_refused_while_a_package_job_runs(self):
        self.apt_rc = "100"
        self.assertTrue(wm._install_start(["iw"])[0])
        for change in ({"_apt_locked": lambda: True}, {"_volt_flag": lambda: True}, {"_run_text": lambda c, timeout=5: "running\n"},
                       {"_pending": {"id": "x"}}):
            with self.subTest(list(change)[0]), mock.patch.multiple(wm, **change):
                self.assertEqual(wm._job_reset("install")[0], 409)
                self.free()
        wm._JOBS["install"]["state"]["running"] = True
        self.assertEqual((wm._job_reset("install")[0], wm._install_status()["can_reset"]), (409, False))
        self.assertEqual(len(self.spawned), 1)

    def test_it_asks_first(self):
        h = mock.Mock()
        wm._handle_job_reset(h, {}, "install")
        self.assertEqual(h._json.call_args[0][0], 400)
        for path in ("/api/install/reset", "/api/drivers/reset"):
            self.assertIn(path, wm._CONTROL_PATHS)
            self.assertIn('"%s", { confirm: true }' % path, wm._PAGE_HTML)


if __name__ == "__main__":
    unittest.main()
