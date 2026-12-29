import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="instmon_quiet_")
for key, sub in (("INSTMON_CONFIG_DIR", "config"), ("INSTMON_LIBRARY_DIR", "library"), ("INSTMON_SUITELOG", "run/suitelog.jsonl"),
                 ("INSTMON_SUITELOG_FLAG", "run/suitelog.on")):
    os.environ[key] = os.path.join(WORK, sub)
os.environ["INSTMON_RECORDER_STATUS_URL"] = "http://127.0.0.1:9/x"


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("instmon_quiet_under_test", newest("instmon_v[0-9]*.py"))
im = importlib.util.module_from_spec(spec)
sys.modules["instmon_quiet_under_test"] = im
spec.loader.exec_module(im)

COMP = next(c for c in im.COMPONENTS if c["category"] == "44helper")


class Systemd:
    def __init__(self, units, timers=(), transient=(), stuck=(), along=None):
        self.units = dict(units)
        self.timers = set(timers)
        self.transient = set(transient)
        self.stuck = set(stuck)
        self.along = along or {}
        self.gone, self.broken, self.disabled = set(), set(), set()
        self.calls = []

    def active(self, unit):
        unit = unit if "." in unit else unit + ".service"
        return "active" if unit in self.units or unit in self.timers else "inactive"

    def run(self, cmd, **kw):
        out, rc = "", 0
        if cmd[:2] == ["systemctl", "list-units"]:
            if "--type=timer" in cmd:
                out = "".join(f"{u} loaded active waiting x\n" for u in sorted(self.timers))
            else:
                out = "".join(f"{u} loaded active {s} x\n" for u, s in sorted(self.units.items()))
        elif cmd[:4] == ["systemctl", "show", "-p", "LoadState"]:
            out = "not-found\n" if cmd[-1] in self.gone else "loaded\n"
        elif cmd[:2] == ["systemctl", "is-enabled"]:
            out = "disabled\n" if cmd[2] in self.disabled else "enabled\n"
        elif cmd[:2] == ["systemctl", "show"]:
            out = "\n".join(f"Id={u}\nTransient={'yes' if u in self.transient else 'no'}\nRefuseManualStop=no\n" for u in cmd[2:] if "." in u)
        elif cmd[:2] == ["systemctl", "stop"]:
            self.calls.append(("stop", cmd[2]))
            if cmd[2] not in self.stuck:
                for u in (cmd[2],) + tuple(self.along.get(cmd[2], ())):
                    self.units.pop(u, None)
                    self.timers.discard(u)
        elif cmd[:2] == ["systemctl", "start"]:
            unit = cmd[-1]
            self.calls.append(("start", unit))
            if unit in self.gone or unit in self.broken:
                rc = 5
            else:
                self.timers.add(unit) if unit.endswith(".timer") else self.units.setdefault(unit, "running")
        return subprocess.CompletedProcess(cmd, rc, out, "")

    def did(self, verb):
        return [u for v, u in self.calls if v == verb]


ESSENTIAL = ("instmon.service", "ssh.service", "NetworkManager.service", "wpa_supplicant.service", "systemd-journald.service",
             "dbus.service", "tailscaled.service", "firewalld.service", "chrony.service", "user@0.service", "getty@tty1.service",
             "watchdog.service", "docker.service", "lightdm.service", "unattended-upgrades.service", "44helper-netready.service")
EXTRA = ("apache2.service", "cron.service", "cups.service", "allmon3.service", "asterisk.service", "analog_bridge.service",
         "sysmon.service", "wifimon.service", "nodetalker.service", "bluetooth.service")
TIMERS = ("asl_dvs_watchdog_x.timer", "man-db.timer", "apt-daily.timer")


class Base(unittest.TestCase):
    def setUp(self):
        im._quiesce_state_clear()
        self.addCleanup(im._quiesce_state_clear)
        self.events, self.log = [], []
        self.sd = Systemd({u: "running" for u in ESSENTIAL + EXTRA} | {"nftables.service": "exited", "keyboard-setup.service": "exited"},
                          TIMERS + ("mine.timer",))
        self.drop = os.path.join(WORK, "drop_caches")
        for name, fn in (("systemctl_is_active", lambda u: self.sd.active(u)), ("_DROP_CACHES_PATH", self.drop), ("_MEM_SETTLE_SEC", 0),
                         ("_quiet_arm_timer", lambda d: None), ("_QUIESCE_STOP_RECHECK_DELAY", 0),
                         ("_gh_event", lambda m, lvl: self.events.append((m, lvl))),
                         ("log_event", lambda m, lvl="info": self.log.append(m))):
            self.patch(im, name, fn)
        self.patch(im.subprocess, "run", self.sd.run)

    def patch(self, *a):
        p = mock.patch.object(*a)
        p.start()
        self.addCleanup(p.stop)


class FullQuiet(Base):
    def test_everything_but_the_essentials_stops_and_comes_back(self):
        before = dict(self.sd.units), set(self.sd.timers)
        self.assertEqual(im.full_quiet_start(), (True, ""))
        self.assertEqual(set(self.sd.did("stop")), set(EXTRA) | set(TIMERS))
        self.assertTrue(set(ESSENTIAL) <= set(self.sd.units))
        self.assertIn("mine.timer", self.sd.timers)
        with open(self.drop) as fh:
            self.assertEqual(fh.read(), "3\n")
        self.assertTrue(im.quiet_status()["full"])
        self.assertTrue(im._held_by_quiet("asterisk"))
        self.assertTrue(im.full_quiet_end())
        self.assertEqual((self.sd.units, self.sd.timers), before)
        self.assertFalse(im._quiesce_is_active())

    def test_no_swap_command_is_run(self):
        with open(im.__file__, encoding="utf-8") as fh:
            src = fh.read()
        part = src[src.index("def clear_ram"):src.index("_USER_STOPPED_PATH =")]
        self.assertNotIn("swap", part.lower())

    def test_what_was_not_running_stays_stopped(self):
        del self.sd.units["asterisk.service"]
        im.full_quiet_start()
        im.full_quiet_end()
        self.assertNotIn("asterisk.service", self.sd.units)

    def test_a_passing_unit_is_left_alone(self):
        self.sd.units["run-r1.service"] = "running"
        self.sd.transient.add("run-r1.service")
        im.full_quiet_start()
        self.assertIn("run-r1.service", self.sd.units)

    def test_a_service_that_will_not_stop_does_not_block_the_install(self):
        self.sd.stuck.add("cups.service")
        self.assertTrue(im.full_quiet_start()[0])
        self.assertNotIn("asterisk.service", self.sd.units)
        self.assertTrue(im.full_quiet_end())
        self.assertIn("asterisk.service", self.sd.units)

    def test_an_essential_that_fell_with_another_is_started_at_once(self):
        self.sd.along["apache2.service"] = ("NetworkManager.service", "keyboard-setup.service")
        im.full_quiet_start()
        self.assertEqual(self.sd.did("start"), ["NetworkManager.service"])
        im.full_quiet_end()
        self.assertIn("keyboard-setup.service", self.sd.units)

    def test_the_plan_is_on_disk_before_anything_stops(self):
        seen = []
        real = im._quiesce_stop_one

        def stop(unit):
            seen.append(len(im._quiesce_state_read()["stopped"]))
            return real(unit)
        with mock.patch.object(im, "_quiesce_stop_one", stop):
            im.full_quiet_start()
        self.assertEqual(seen[0], len(EXTRA) + len(TIMERS))

    def test_a_quiet_you_started_stays_on(self):
        self.assertTrue(im.quiet_start()[0])
        self.assertIn("asterisk.service", self.sd.units)
        self.assertNotIn("sysmon.service", self.sd.units)
        im.full_quiet_start()
        self.assertNotIn("asterisk.service", self.sd.units)
        im.full_quiet_start()
        im.full_quiet_end()
        self.assertIn("asterisk.service", self.sd.units)
        self.assertNotIn("sysmon.service", self.sd.units)
        st = im.quiet_status()
        self.assertTrue(st["on"] and not st["full"])
        im.quiet_restore()
        self.assertIn("sysmon.service", self.sd.units)

    def test_the_next_tool_is_quieted_again(self):
        im.full_quiet_start()
        self.sd.units["pibrary.service"] = "running"
        im.full_quiet_start()
        self.assertNotIn("pibrary.service", self.sd.units)
        im.full_quiet_end()
        self.assertIn("pibrary.service", self.sd.units)

    def kept(self):
        state = im._quiesce_state_read()
        return None if state is None else [e[2] for e in state["stopped"]]

    def test_a_service_that_is_gone_does_not_leave_the_pause_on(self):
        im.full_quiet_start()
        self.sd.gone.add("bluetooth.service")
        self.assertTrue(im.full_quiet_end())
        self.assertFalse(im._quiesce_is_active())
        self.assertIn("asterisk.service", self.sd.units)
        self.assertTrue(any("bluetooth.service" in line and "not installed any more" in line for line in self.log))
        self.assertFalse(any("Reboot recommended" in line for line in self.log))

    def test_what_you_turned_off_stays_off_after_a_service_failed(self):
        im.full_quiet_start()
        self.sd.broken.add("cups.service")
        self.assertFalse(im.full_quiet_end())
        self.assertEqual(self.kept(), ["cups.service"])
        for unit in ("asterisk.service", "analog_bridge.service"):
            del self.sd.units[unit]
        self.sd.broken.clear()
        self.sd.calls.clear()
        im.full_quiet_start()
        self.assertNotIn("asterisk.service", self.kept())
        self.assertTrue(im.full_quiet_end())
        self.assertIsNone(self.kept())
        self.assertFalse({"asterisk.service", "analog_bridge.service", "cups.service"} & set(self.sd.did("start")))
        self.assertIn("sysmon.service", self.sd.units)

    def test_restore_tries_only_what_failed_again(self):
        im.full_quiet_start()
        self.sd.broken.add("cups.service")
        im.full_quiet_end()
        self.assertTrue(im.quiet_status()["on"])
        self.sd.broken.clear()
        self.sd.calls.clear()
        self.assertTrue(im.quiet_restore()[0])
        self.assertEqual(self.sd.did("start"), ["cups.service"])
        self.assertFalse(im._quiesce_is_active())

    def test_a_quiet_you_started_keeps_its_own_list_when_a_service_fails(self):
        im.quiet_start()
        mine = set(self.kept())
        im.full_quiet_start()
        self.sd.broken.add("cups.service")
        self.assertFalse(im.full_quiet_end())
        self.assertEqual(set(self.kept()), mine | {"cups.service"})
        self.sd.broken.clear()
        self.assertTrue(im.quiet_restore()[0])
        self.assertTrue(mine | {"cups.service"} <= set(self.sd.units) | self.sd.timers)

    def test_a_failed_disk_image_list_does_not_block_an_install(self):
        im._quiesce_state_write("job1", [(1, "SysMon", "sysmon.service")])
        self.assertFalse(im.full_quiet_start()[0])
        im._quiesce_state_write("job1", [(1, "SysMon", "sysmon.service")], failed=True)
        self.assertEqual(im.full_quiet_start(), (True, ""))

    def test_a_restart_of_instmon_starts_only_what_should_run(self):
        self.sd.units = {"instmon.service": "running"}
        self.sd.gone, self.sd.disabled = {"mmdvmhost.service"}, {"asterisk.service"}
        rows = [(2, "Hotspot", "mmdvmhost.service"), (3, "Asterisk", "asterisk.service"), (2, "cups", "cups.service")]
        with mock.patch.object(im.threading, "Thread"):
            im._quiesce_state_write(im.QUIET_JOB_ID, rows, failed=True)
            im._quiesce_startup_sweep()
            self.assertEqual(set(self.sd.units), {"instmon.service", "cups.service"})
            self.assertIsNone(self.kept())
            del self.sd.units["cups.service"]
            im._quiesce_state_write(im.QUIET_JOB_ID, rows)
            im._quiesce_startup_sweep()
            self.assertEqual(set(self.sd.units), {"instmon.service", "cups.service", "asterisk.service"})
            self.assertIsNone(self.kept())

    def test_uninstalled_tools_are_forgotten_and_the_rest_come_back(self):
        im.full_quiet_start()
        im.quiet_forget("sysmon")
        self.assertTrue(im.quiet_status()["full"])
        im.full_quiet_end()
        self.assertNotIn("sysmon.service", self.sd.units)
        self.assertIn("asterisk.service", self.sd.units)

    def test_a_disk_image_job_is_not_touched(self):
        im._quiesce_state_write("job1", [(1, "SysMon", "sysmon.service")])
        self.assertFalse(im.full_quiet_start()[0])
        self.assertEqual(self.sd.calls, [])
        im.full_quiet_end()
        self.assertEqual(self.sd.calls, [])

    def test_a_restart_of_instmon_brings_everything_back(self):
        im.full_quiet_start()
        with mock.patch.object(im, "_systemd_queued_jobs", lambda: set()), mock.patch.object(im.threading, "Thread"):
            with mock.patch.object(im.subprocess, "run", lambda cmd, **k: self.sd.run([c for c in cmd if c != "--no-block"], **k)):
                im._quiesce_startup_sweep()
        self.assertTrue(set(EXTRA) <= set(self.sd.units))


class Flow(Base):
    def setUp(self):
        super().setUp()
        self.did = []

        def install(src, name, comp):
            self.did.append(("install", "asterisk.service" in self.sd.units))
            im._running_installs.discard(comp["service"])

        def check(path):
            self.did.append(("check", "asterisk.service" in self.sd.units))
        self.patch(im, "run_self_install_bg", install)
        self.patch(im, "check_script_syntax", check)

    def go(self):
        im._running_installs.add(COMP["service"])
        im.install_quietly("/x/44helper.py", "44helper.py", COMP)
        self.assertNotIn(COMP["service"], im._running_installs)
        self.assertFalse(im._install_gate.locked())

    def test_quiet_check_install_restore(self):
        self.go()
        self.assertEqual(self.did, [("check", False), ("install", False)])
        self.assertIn("asterisk.service", self.sd.units)

    def test_nothing_is_installed_when_the_quiet_fails(self):
        im._quiesce_state_write("job1", [])
        self.go()
        self.assertEqual(self.did, [])
        self.assertIn("disk-image job", self.events[0][0])

    def test_a_bad_file_brings_the_services_back(self):
        with mock.patch.object(im, "check_script_syntax", lambda p: "bad line 3"):
            self.go()
        self.assertEqual(self.did, [])
        self.assertIn("asterisk.service", self.sd.units)
        self.assertIn("bad line 3", self.events[0][0])

    def test_a_crash_in_the_install_brings_the_services_back(self):
        def boom(*a):
            im._running_installs.discard(COMP["service"])
            raise RuntimeError("x")
        with mock.patch.object(im, "run_self_install_bg", boom), self.assertRaises(RuntimeError):
            self.go()
        self.assertIn("asterisk.service", self.sd.units)

    def test_install_selected_quiets_before_every_tool(self):
        comps = [c for c in im.COMPONENTS if c["category"] in ("pibrary", "termon")]

        def install(src, name, comp):
            self.did.append((name, sorted(u for u in self.sd.units if u in ("pibrary.service", "termon.service", "asterisk.service"))))
            self.sd.units[comp["service"] + ".service"] = "running"
            im._running_installs.discard(comp["service"])
        with mock.patch.object(im, "run_self_install_bg", install), mock.patch.object(im, "recorder_busy", lambda: None):
            im.suite_quietly([(c, "/x/" + c["category"], c["category"]) for c in comps])
        self.assertEqual([d[1] for d in self.did if d[0] != "check"], [[], []])
        self.assertEqual([d[0] for d in self.did], ["check", "check"] + [c["category"] for c in comps])
        self.assertTrue({"pibrary.service", "termon.service", "asterisk.service"} <= set(self.sd.units))

    def test_install_selected_runs_nothing_when_one_file_is_bad(self):
        comps = [c for c in im.COMPONENTS if c["category"] in ("pibrary", "termon")]
        im._suite_state.update(running=True)
        with mock.patch.object(im, "check_script_syntax", lambda p: "bad" if "termon" in p else ""):
            im.suite_quietly([(c, "/x/" + c["category"], c["category"]) for c in comps])
        self.assertEqual(self.did, [])
        self.assertIn("bad", self.events[0][0])
        self.assertFalse(im._suite_state["running"])
        self.assertIn("asterisk.service", self.sd.units)

    def test_a_large_new_tool_is_restarted_before_the_rest_comes_back(self):
        def install(src, name, comp):
            self.sd.units["44helper.service"] = "running"
            im._running_installs.discard(comp["service"])
        real = self.sd.run

        def run(cmd, **kw):
            if cmd[:2] == ["systemctl", "restart"]:
                self.did.append((cmd[2], "asterisk.service" in self.sd.units))
            return real(cmd, **kw)
        for size, want in ((101, [("44helper", False)]), (30, [])):
            self.did.clear()
            with mock.patch.object(im, "run_self_install_bg", install), mock.patch.object(im, "_unit_rss_mb", lambda u, s=size: s), \
                    mock.patch.object(im.subprocess, "run", run), mock.patch.object(im, "check_script_syntax", lambda p: ""):
                self.go()
            self.assertEqual([(u.replace(".service", ""), on) for u, on in self.did], want)

    def test_low_memory_afterwards_is_said(self):
        with mock.patch.object(im, "_mem_free_mb", lambda: 22):
            self.go()
        self.assertIn("22 MB", self.events[-1][0])

    def test_two_installs_take_turns(self):
        order = []

        def install(src, name, comp):
            order.append("in " + name)
            time.sleep(0.1)
            order.append("out " + name)
            im._running_installs.discard(comp["service"])
        with mock.patch.object(im, "run_self_install_bg", install):
            ts = [im.threading.Thread(target=im.install_quietly, args=("/x/" + n, n, COMP)) for n in ("a", "b")]
            for t in ts:
                t.start()
            for t in ts:
                t.join(10)
        self.assertEqual([o.split()[0] for o in order], ["in", "out", "in", "out"])
        self.assertIn("asterisk.service", self.sd.units)

    def test_the_installer_script_is_quieted_too(self):
        with mock.patch.object(im, "run_script_bg", lambda t, n, e: self.did.append("asterisk.service" in self.sd.units)):
            im.installer_quietly("/x/install_all_v1.sh", "install_all_v1.sh")
        self.assertEqual(self.did, [False])
        self.assertIn("asterisk.service", self.sd.units)

    def test_the_half_hour_restore_waits_for_an_install(self):
        with mock.patch.object(im, "_quiet_arm_timer", lambda d: self.did.append(d)):
            with im._install_gate:
                im._quiet_auto_restore()
        self.assertEqual(self.did, [60])

    def test_restore_is_refused_while_an_install_runs(self):
        h = mock.Mock()
        with im._install_gate:
            im.InstmonHandler._action_restore(h, {})
        self.assertEqual(h._send_json.call_args[0][0], 409)

    def test_the_button_always_quiets(self):
        path = os.path.join(im.LIB_SUBDIRS["44helper"], "44helper_v9_9_9.py")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write('def install_service():\n    pass\np.add_argument("--install")\n')
        for quiet in (True, None, False):
            self.did.clear()
            h = mock.Mock()
            im.InstmonHandler._action_install(h, {"confirm": True, "category": "44helper", "name": "44helper_v9_9_9.py", "quiet": quiet})
            end = time.time() + 5
            while (len(self.did) < 2 or im._install_gate.locked()) and time.time() < end:
                time.sleep(0.01)
            self.assertEqual(h._send_json.call_args[0][0], 200)
            self.assertEqual(self.did, [("check", False), ("install", False)])


class CheckLater(Base):
    def verify(self, free):
        data = b'#!/usr/bin/env python3\nVERSION = "1.2.3"\np.add_argument("--install")\ndef install_service():\n    pass\n'
        entry = {"name": "pibrary_v1_2_3.py", "category": "pibrary", "version": "1.2.3", "blob": im._git_blob_id(data)}
        ran = []
        im._gh_unchecked.clear()
        with mock.patch.object(im, "_mem_free_mb", lambda: free), mock.patch.object(im, "check_script_syntax", lambda p: ran.append(p)):
            im._gh_verify_content(entry, data)
        return entry, ran

    def test_a_download_is_checked_later_when_memory_is_short(self):
        entry, ran = self.verify(5)
        self.assertEqual(ran, [])
        with mock.patch.object(im, "check_script_syntax", lambda p: "bad"):
            self.assertIn("bad", im._late_check({"entry": entry}, "/x"))
        with mock.patch.object(im, "check_script_syntax", lambda p: None):
            self.assertEqual(im._late_check({"entry": entry}, "/x"), "")
        with mock.patch.object(im, "check_script_syntax", side_effect=AssertionError):
            self.assertEqual(im._late_check({"entry": entry}, "/x"), "")

    def test_a_download_is_checked_at_once_when_there_is_room(self):
        entry, ran = self.verify(300)
        self.assertEqual(len(ran), 1)
        self.assertNotIn(entry["blob"], im._gh_unchecked)


class UpdateChecksFirst(Base):
    def setUp(self):
        super().setUp()
        im._gh_waiting.clear()
        with im._gh_lock:
            saved = dict(im._gh_state)
            im._gh_state.update(phase="idle", error=None, entries=[], busy=set(), done_at=None)
        self.addCleanup(lambda: im._gh_state.update(saved))
        self.started = []
        self.patch(im, "_gh_start_group_now", lambda c: (self.started.append(c), (200, "x", "info"))[1])

    def check(self, phase="done", error=None):
        def start(auto=False):
            self.started.append("check")
            with im._gh_lock:
                im._gh_state.update(phase=phase, error=error, done_at=time.monotonic(),
                                    entries=[{"name": "pibrary_v2_0_0.py", "category": "pibrary", "version": "2.0.0", "status": "update"}])
            return True, ""
        return mock.patch.object(im, "gh_start_check", start)

    def wait(self):
        end = time.time() + 5
        while im._gh_waiting and time.time() < end:
            time.sleep(0.01)

    def test_a_check_runs_first_when_there_is_none_or_it_is_old(self):
        for done in (None, time.monotonic() - im.GH_FRESH_SEC - 5):
            self.started.clear()
            with im._gh_lock:
                im._gh_state.update(phase="done" if done else "idle", done_at=done)
            with self.check():
                self.assertEqual(im.gh_start_group_update("pibrary")[0], 200)
                self.wait()
            self.assertEqual(self.started, ["check", "pibrary"])

    def test_no_second_check_when_the_last_is_current(self):
        with im._gh_lock:
            im._gh_state.update(phase="done", done_at=time.monotonic())
        with self.check():
            im.gh_start_group_update("pibrary")
        self.assertEqual(self.started, ["pibrary"])

    def test_it_waits_for_a_check_that_is_running(self):
        with im._gh_lock:
            im._gh_state.update(phase="checking")
        with self.check():
            self.assertEqual(im.gh_start_group_update("pibrary")[0], 200)
            self.assertEqual(im.gh_start_group_update("pibrary")[0], 409)
            with im._gh_lock:
                im._gh_state.update(phase="done", done_at=time.monotonic())
            self.wait()
        self.assertEqual(self.started, ["pibrary"])

    def test_a_failed_check_updates_nothing_and_says_so(self):
        with self.check("error", "no route"):
            im.gh_start_group_update("pibrary")
            self.wait()
        self.assertEqual(self.started, ["check"])
        self.assertIn("no route", self.events[0][0])

    def test_a_row_update_takes_the_newer_file_the_check_found(self):
        got = []
        with self.check(), mock.patch.object(im, "_gh_start_update_now", lambda n, a=False: (got.append(n), (200, "", ""))[1]), \
                mock.patch.object(im, "_gh_other_build", lambda e: False):
            self.assertEqual(im.gh_start_update("pibrary_v1_0_0.py")[0], 200)
            self.wait()
        self.assertEqual(got, ["pibrary_v2_0_0.py"])
        with im._gh_lock:
            im._gh_state.update(done_at=None)
        self.assertEqual(im.gh_start_update("../etc/passwd")[0], 400)


class Check(unittest.TestCase):
    def check(self, text):
        with tempfile.NamedTemporaryFile("w", suffix=".py") as fh:
            fh.write(text)
            fh.flush()
            return im.check_python_syntax(fh.name)

    def test_good_bad_and_out_of_memory(self):
        self.assertIsNone(self.check("x = '\\d'\n"))
        self.assertIn("SyntaxError", self.check("def f(:\n"))
        self.assertTrue(self.check("x = 1\0\n"))
        for rc in (4, -9):
            with mock.patch.object(im.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, rc, "", "")):
                self.assertIn("ran out of free memory", self.check("x = 1\n"))

    def test_the_check_does_not_grow_this_process(self):
        def rss():
            with open("/proc/self/statm") as fh:
                return int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") // 1048576
        before = rss()
        self.assertIsNone(im.check_python_syntax(newest("44helper_v[0-9]*.py")))
        self.assertLess(rss() - before, 15)


PAGE_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({skip: "no playwright"})); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({skip: "no browser"})); return; }
  const out = { sizes: [], posts: [], errors: [] };
  for (const [w, h] of [[1280, 800], [360, 640], [320, 300]]) {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    page.on("pageerror", (e) => out.errors.push(String(e.message)));
    await page.route("**/*", (r) => {
      const u = new URL(r.request().url());
      if (u.pathname === "/") return r.fulfill({ contentType: "text/html", body: input.html });
      if (u.pathname === "/api/action") { out.posts.push(JSON.parse(r.request().postData())); return r.fulfill({ contentType: "application/json", body: '{"message":"ok","level":"info"}' }); }
      return r.fulfill({ status: 503, contentType: "application/json", body: "{}" });
    });
    await page.goto("http://node.test/");
    await page.waitForTimeout(200);
    page.on("dialog", (d) => { out.errors.push("dialog " + d.message()); d.dismiss(); });
    const open = () => page.evaluate(() => {
      const b = document.createElement("button");
      b.dataset.action = "install"; b.dataset.category = "44helper"; b.dataset.name = "44helper_v0_1_103_20261222.py";
      document.getElementById("components").appendChild(b); wireButtons(); b.click();
    });
    await open();
    await page.waitForSelector("#ask-box[open]", { timeout: 4000 }).catch((e) => { console.error(JSON.stringify(out)); throw e; });
    out.sizes.push(await page.evaluate(() => {
      const box = document.getElementById("ask-box"), b = box.getBoundingClientRect(), last = document.getElementById("ask-actions").lastChild;
      last.scrollIntoView();
      const l = last.getBoundingClientRect();
      return { left: b.left, top: b.top, right: innerWidth - b.right, bottom: innerHeight - b.bottom, reach: l.bottom <= b.bottom && l.top >= b.top,
               labels: [...document.querySelectorAll("#ask-actions button")].map((x) => x.textContent) };
    }));
    if (input.shot && w !== 320) await page.screenshot({ path: input.shot + w + ".png" });
    if (w === 1280) {
      await page.click("#ask-actions button:nth-child(1)"); await page.waitForTimeout(150);
      await open(); await page.click("#ask-actions button:nth-child(2)"); await page.waitForTimeout(150);
      await open(); await page.keyboard.press("Escape"); await page.waitForTimeout(150);
      out.text = [];
      for (const q of [null, { on: true, full: false }]) {
        await page.evaluate((x) => { _quietNow = x; }, q);
        await open();
        out.text.push(await page.evaluate(() => document.getElementById("ask-text").textContent));
        await page.keyboard.press("Escape"); await page.waitForTimeout(100);
      }
    }
    await page.close();
  }
  console.log(JSON.stringify(out));
  await browser.close();
})();
"""


class Popup(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_question_in_a_browser(self):
        with tempfile.TemporaryDirectory() as d:
            js, arg = os.path.join(d, "t.js"), os.path.join(d, "a.json")
            with open(js, "w") as fh:
                fh.write(PAGE_JS)
            with open(arg, "w") as fh:
                json.dump({"html": im.render_page(), "mod": os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or "",
                           "shot": os.environ.get("INSTMON_SHOT") or ""}, fh)
            r = subprocess.run(["node", js, arg], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[:1500])
        out = json.loads(r.stdout)
        if out.get("skip"):
            self.skipTest(out["skip"])
        self.assertEqual(out["errors"], [])
        for s in out["sizes"]:
            self.assertGreaterEqual(min(s["left"], s["top"], s["right"], s["bottom"]), 7.5, s)
            self.assertTrue(s["reach"], s)
            self.assertEqual(s["labels"], ["Install", "Cancel"])
        self.assertEqual(len([p for p in out["posts"] if p["action"] == "install"]), 1)
        self.assertIn("off the air", out["text"][0])
        self.assertIn("start again by itself", out["text"][0].replace("starts", "start"))
        self.assertIn("stay paused", out["text"][1])


if __name__ == "__main__":
    unittest.main()
