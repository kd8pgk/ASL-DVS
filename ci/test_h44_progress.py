#!/usr/bin/env python3
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[1:4]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("h44_progress_under_test", newest("44helper_v[0-9]*.py"))
h44 = importlib.util.module_from_spec(spec)
sys.modules["h44_progress_under_test"] = h44
spec.loader.exec_module(h44)


class Apt(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dirs = tuple(os.path.join(tmp.name, d) for d in ("a", "a/partial", "lists"))
        for d in self.dirs:
            os.makedirs(d, exist_ok=True)
        self.put(0, "old_1_arm64.deb", 500_000)
        self.p = h44._AptProgress(self.dirs, now=0.0)

    def put(self, where, name, size):
        with open(os.path.join(self.dirs[where], name), "wb") as fh:
            fh.truncate(size)

    def test_a_download_shows_share_speed_and_time_left(self):
        self.p.feed("0 upgraded, 3 newly installed, 0 to remove and 5 not upgraded.", 0)
        self.p.feed("Need to get 4,000 kB of archives.", 0)
        self.assertIn(" 0%  0 kB of 4.0 MB", self.p.text(1))
        self.put(1, "bluez_5.82_arm64.deb", 1_000_000)
        t = self.p.text(6)
        self.assertIn(" 25%  1.0 MB of 4.0 MB  200 kB/s  15 s left", t)
        self.assertIn("\nbluez", t)

    def test_a_finished_file_still_counts(self):
        self.p.feed("Need to get 2,000 kB of archives.", 0)
        self.put(0, "bluez_5.82_arm64.deb", 1_000_000)
        self.assertIn(" 50%", self.p.text(3))

    def test_a_stall_is_reported_and_clears(self):
        self.p.feed("Need to get 2,000 kB of archives.", 0)
        self.assertNotIn("No data", self.p.text(19))
        self.assertIn("No data for 25 s", self.p.text(25))
        self.put(1, "bluez_5.82_arm64.deb", 10_000)
        self.assertNotIn("No data", self.p.text(26))

    def test_lists_then_install_steps(self):
        self.p.feed("Get:8 http://deb.debian.org/debian trixie/main arm64 Packages [9 MB]", 0)
        self.assertIn("package lists: item 8", self.p.text(1))
        self.p.feed("Fetched 9,000 kB in 5s (1,800 kB/s)", 2)
        self.assertEqual(self.p.text(3), "")
        self.p.feed("1 upgraded, 1 newly installed, 0 to remove and 0 not upgraded.", 3)
        self.p.feed("Unpacking bluez (5.82) ...", 4)
        self.assertIn(" 25%  step 1 of 4", self.p.text(5))

    def test_the_wordings_of_need(self):
        for line, want in (("Need to get 0 B/12.3 MB of archives.", 0), ("Need to get 5,432 kB/12.3 MB of archives.", 5_432_000),
                           ("  Download size: 12.3 MB / 15.0 MB", 12_300_000), ("Need to get 812 B of archives.", 812)):
            self.p.feed(line, 0)
            self.assertAlmostEqual(self.p.need, want, msg=line)

    def test_missing_folders_are_fine(self):
        self.assertEqual(h44._AptProgress(("/no/a", "/no/b", "/no/c"), now=0.0).text(1), "")


class Delivery(unittest.TestCase):
    def test_status_and_live_updates_carry_it_but_the_log_does_not(self):
        job = {"status": "running", "output": "Get:1 x\n", "started_at": 1}
        with mock.patch.dict(h44._JOBS, {"k": job}, clear=True):
            sent = {}
            h44._ev_job_diffs(sent)
            h44._job_set_progress("k", "\u25b6 Downloading")
            self.assertEqual(h44._ev_job_diffs(sent)[0]["progress"], "\u25b6 Downloading")
            self.assertEqual(h44._ev_job_diffs(sent), [])
            self.assertEqual(h44._job_status("k")["output"], "Get:1 x\n")
            body = json.loads(h44._route_action_status({"job_key": ["k"]})[2])
            self.assertEqual(body["output"], "Get:1 x\n\n\u25b6 Downloading")
            job.update(status="done", finished_at=h44.time.time())
            self.assertEqual(json.loads(h44._route_action_status({"job_key": ["k"]})[2])["output"], "Get:1 x\n")


class CopyCommand(unittest.TestCase):
    def test_the_command_reaches_the_page_and_is_sent_once(self):
        with mock.patch.dict(h44._JOBS, {"k": {"status": "running", "output": "", "started_at": 1, "cmd": "apt-get update"}}, clear=True):
            sent = {}
            self.assertEqual(h44._ev_job_diffs(sent)[0]["cmd"], "apt-get update")
            h44._job_append_output("k", "x\n")
            self.assertNotIn("cmd", h44._ev_job_diffs(sent)[0])
            h44._job_set_cmd("k", "apt-get install -y bluez")
            self.assertEqual(h44._ev_job_diffs(sent)[0]["cmd"], "apt-get install -y bluez")
            h44._job_set_cmd("k", "")
            self.assertEqual(h44._job_status("k")["cmd"], "apt-get install -y bluez")

    def test_the_command_is_found_again_after_a_restart(self):
        cmd = "a='x y'; echo \"$a\" \u2014 done\nexit 1"
        env = h44._unit_cmd_env(cmd)[0].split("=", 1)[1]
        out = subprocess.CompletedProcess([], 0, f"DEBIAN_FRONTEND=noninteractive {env} PATH=/bin\n", "")
        with mock.patch.object(h44.subprocess, "run", lambda *a, **k: out):
            self.assertEqual(h44._unit_cmd_read("44helper-job-x"), cmd)
        self.assertEqual(h44._unit_cmd_env("x" * 200_000), [])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_a_pasted_command_runs_as_the_helper_runs_it(self):
        src = next(v for k, v in vars(h44).items() if k.startswith("_JS") and isinstance(v, str) and "function pasteCmd(" in v)
        fn = src[src.index("function pasteCmd("):src.index("function cmdOnly(")]
        cmds = ["sudo apt update", "apt-get update", "echo 'a b' \"c\" $((1+2)) \\\\n!; exit 3", "x=1\necho \"$x\"",
                "sudo echo a && echo \"it's\"", ""]
        js = fn + ";console.log(JSON.stringify(" + json.dumps(cmds) + ".map(pasteCmd)))"
        got = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual((got[0], got[1], got[5]), ("sudo apt update", "sudo sh -c 'apt-get update'", ""))
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "sudo"), "w") as fh:
                fh.write('#!/bin/sh\nexec "$@"\n')
            os.chmod(fh.name, 0o755)
            env = dict(os.environ, PATH=tmp + ":" + os.environ["PATH"])
            for cmd, paste in list(zip(cmds, got))[2:5]:
                a = subprocess.run(["/bin/sh", "-c", cmd], capture_output=True, text=True, env=env)
                b = subprocess.run(["bash", "-c", paste], capture_output=True, text=True, env=env)
                self.assertEqual((a.returncode, a.stdout), (b.returncode, b.stdout), cmd)

    def test_every_step_card_uses_the_step_text_and_the_field_rules(self):
        page = h44._JS
        self.assertNotIn("inputEl.value : (step ? step.cmd : '')", page)
        self.assertEqual(page.count("step && step.cmd ? step.cmd : (inputEl ? inputEl.value : '')"), 11)
        self.assertEqual(page.count("if (!v && !stepBlankOk(f.id)) missing = true;"), 9)
        rules = json.loads(re.search(r"var _STEP_RULES = (\{.*?\});\n", page).group(1))
        self.assertEqual(rules.keys(), h44._STEP_FIELD_RULES.keys())
        self.assertEqual(h44.action_bt_status()["install_cmd"], h44._bt_install_cmd())


if __name__ == "__main__":
    unittest.main()
