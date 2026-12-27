#!/usr/bin/env python3
import contextlib
import glob
import hashlib
import http.client
import importlib.util
import json
import os
import pwd
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = sorted(glob.glob(os.path.join(ROOT, "dmrgate_v*.py")))[-1]
GATEWAY = os.environ.get("ASL_TEST_DMRGATEWAY", "")
HOST = os.environ.get("ASL_TEST_MMDVMHOST", "")
GOOD_RADIO = {"freq": "433.550", "cc": 3, "power": 2, "call": "n0call", "id": "1234567", "suffix": "7", "cwid": 15, "limit": 120}
WORD = 'pa"ss #1;=x'


def load(env):
    os.environ.update(env)
    spec = importlib.util.spec_from_file_location("dmrgate_under_test", FILE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write(path, data, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(data)
    os.chmod(path, mode)
    return path


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


def ini(text):
    out = {}
    name = ""
    for line in text.splitlines():
        if line.startswith("["):
            name = line.strip("[]")
            out[name] = {}
        elif "=" in line and not line.startswith("#"):
            key, _, value = line.partition("=")
            if len(value) > 1 and value[0] == '"' == value[-1]:
                value = value[1:-1]
            out[name][key] = value
    return out


def done(code=0, out="", err=""):
    return subprocess.CompletedProcess([], code, out, err)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="dmrgate-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        old = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(old)))
        self.m = load({"DMRGATE_CONFIG_DIR": self.path("etc"), "DMRGATE_RUN_DIR": self.path("run"),
                       "DMRGATE_STATE_DIR": self.path("state"), "DMRGATE_PROGRAM_DIR": self.path("prog"),
                       "DMRGATE_UNIT_DIR": self.path("units")})
        self.m.UNIT_DIRS = (self.path("units"),)
        self.m.SYS_DIR = self.path("sys")
        self.m.DEV_DIR = self.path("dev")
        os.makedirs(self.path("units"))
        self.calls = []
        self.m._systemctl = self.systemctl
        self.power = dict(self.m.POWER_CMDS)
        self.m.POWER_CMDS = {what: (["touch", self.path("power-" + what)], said) for what, (_cmd, said) in self.power.items()}

    def path(self, *parts):
        return os.path.join(self.tmp, *parts)

    def systemctl(self, *args, timeout=0):
        self.calls.append(args)
        return done()

    def plug_in(self, dev="ttyACM0", vid="1FC9", pid="0094", by_id=True):
        usb = self.path("sys", "devices", "usb1", "1-1")
        write(os.path.join(usb, "idVendor"), vid + "\n")
        write(os.path.join(usb, "idProduct"), pid + "\n")
        write(os.path.join(usb, "product"), "RadioFoundry DM-1701\n")
        os.makedirs(os.path.join(usb, "1-1:1.0", "tty", dev), exist_ok=True)
        os.makedirs(self.path("sys", "class", "tty"), exist_ok=True)
        os.makedirs(self.path("sys", "class", "tty", dev))
        os.symlink(os.path.join(usb, "1-1:1.0"), self.path("sys", "class", "tty", dev, "device"))
        write(self.path("dev", dev), "")
        if by_id:
            os.makedirs(self.path("dev", "serial", "by-id"), exist_ok=True)
            os.symlink("../../" + dev, self.path("dev", "serial", "by-id", "usb-RadioFoundry_DM-1701-if00"))

    def installed(self):
        for key in self.m.PROGRAMS:
            write(self.m.program_path(key), "x", 0o755)
        for name, text in self.m.hotspot_units().items():
            write(self.path("units", name), text)

    def fill(self):
        self.m.save_settings({"radio": GOOD_RADIO, "bm": {"password": WORD}})
        self.calls.clear()


class Places(unittest.TestCase):
    def test_everything_is_in_the_folders_of_this_tool(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("DMRGATE_")}
        with unittest.mock.patch.dict(os.environ, env, clear=True):
            m = load({})
        self.assertEqual(m.CONF_PATH, "/etc/asl_dvs/dmrgate/dmrgate.json")
        self.assertEqual(m.TLS_DIR, "/etc/asl_dvs/dmrgate/tls")
        self.assertEqual((m.STATE_DIR, m.RUN_DIR), ("/var/lib/asl_dvs/dmrgate", "/run/asl_dvs/dmrgate"))
        self.assertEqual((m.INSTALL_DIR, m.PROGRAM_DIR), ("/usr/local/lib/asl_dvs/dmrgate", "/usr/local/lib/asl_dvs/dmrgate/hotspot"))
        units = m.hotspot_units()
        self.assertIn("LoadCredential=MMDVM-Host.ini:/etc/asl_dvs/dmrgate/MMDVM-Host.ini\n", units["mmdvmhost.service"])
        self.assertIn("LoadCredential=DMRGateway.ini:/etc/asl_dvs/dmrgate/DMRGateway.ini\n", units["dmrgateway.service"])


class Settings(Base):
    def test_defaults_are_not_ready(self):
        s = self.m.load_settings()
        self.assertEqual(s, self.m.default_settings())
        self.assertEqual(self.m.settings_missing(s), ["your call sign", "your DMR ID", "your BrandMeister hotspot password"])

    def test_save_and_read_back(self):
        code, said = self.m.save_settings({"radio": GOOD_RADIO, "bm": {"server": "3102.Master.BrandMeister.network.", "password": WORD}})
        self.assertEqual((code, said), (200, "Saved."))
        s = self.m.load_settings()
        self.assertEqual(s["radio"], {"freq": "433.550", "cc": 3, "power": 2, "call": "N0CALL", "id": "1234567", "suffix": "07",
                                      "cwid": 15, "limit": 120})
        self.assertEqual(s["bm"], {"server": "3102.master.brandmeister.network", "password": WORD})
        self.assertEqual(self.m.settings_missing(s), [])
        self.assertEqual(stat.S_IMODE(os.stat(self.m.CONF_PATH).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.m.CONFIG_DIR).st_mode), 0o700)

    def test_bad_values_are_refused_and_nothing_is_written(self):
        for part, body in (("radio", {"freq": "500"}), ("radio", {"freq": "433.5\n[x]"}), ("radio", {"freq": "abc"}),
                           ("radio", {"freq": "174.00001"}), ("radio", {"cc": 16}), ("radio", {"cc": True}), ("radio", {"power": 5}),
                           ("radio", {"power": "x"}), ("radio", {"call": "N0 CALL"}), ("radio", {"call": "N0CALL\nId=1"}),
                           ("radio", {"call": "HELLO"}), ("radio", {"id": "123456"}), ("radio", {"id": "123456701"}),
                           ("radio", {"suffix": "00"}), ("radio", {"suffix": "100"}), ("radio", {"cwid": 7}), ("radio", {"limit": 600}),
                           ("bm", {"server": "x y"}), ("bm", {"server": "host\nPassword=x"}), ("bm", {"server": "-bad.example"}),
                           ("bm", {"password": "abc"}), ("bm", {"password": "abc\ndef"}), ("bm", {"password": " spaced "}),
                           ("bm", {"password": 12345}), ("bm", {"password": "x" * 65}), ("other", {})):
            with self.subTest(body=body):
                with self.assertRaises(self.m.SettingsError):
                    self.m.save_settings({part: body})
        self.assertFalse(os.path.exists(self.m.CONF_PATH))

    def test_a_damaged_or_odd_file_falls_back(self):
        write(self.m.CONF_PATH, "{not json")
        self.assertEqual(self.m.load_settings(), self.m.default_settings())
        self.assertEqual(len(glob.glob(self.m.CONF_PATH + ".damaged-*")), 1)
        write(self.m.CONF_PATH, "[1]")
        self.assertEqual(self.m.load_settings(), self.m.default_settings())
        self.assertFalse(os.path.exists(self.m.CONF_PATH))
        write(self.m.CONF_PATH, json.dumps({"radio": {"freq": "999", "cc": 4, "call": 7}, "bm": [], "server": {"https": "no"}, "x": 1}))
        s = self.m.load_settings()
        self.assertEqual((s["radio"]["freq"], s["radio"]["cc"], s["radio"]["call"], s["server"]["https"]), ("438.800", 4, "", True))

    def test_the_page_never_gets_the_password(self):
        self.fill()
        view = json.dumps(self.m.settings_view())
        self.assertNotIn("pa", json.loads(view)["bm"])
        self.assertNotIn(json.dumps(WORD)[1:-1], view)
        self.assertTrue(json.loads(view)["bm"]["has_password"])

    def test_empty_password_keeps_the_saved_one_and_forget_drops_it(self):
        self.fill()
        self.m.save_settings({"bm": {"server": "3103.master.brandmeister.network", "password": ""}})
        self.assertEqual(self.m.settings_now()["bm"]["password"], WORD)
        self.installed()
        self.m.write_hotspot_files(self.m.settings_now())
        code, said = self.m.save_settings({"bm": {"forget": True}})
        self.assertEqual(code, 200)
        self.assertIn("off until you add your BrandMeister hotspot password", said)
        self.assertIn(("disable", "--now", "mmdvmhost.service", "dmrgateway.service"), self.calls)
        self.assertEqual(sorted(os.listdir(self.m.CONFIG_DIR)), ["dmrgate.json"])
        self.assertNotIn(WORD, read(self.m.CONF_PATH))


class IniFiles(Base):
    def test_both_files_agree(self):
        self.fill()
        self.plug_in()
        self.m.write_hotspot_files(self.m.settings_now())
        for name in ("MMDVM-Host.ini", "DMRGateway.ini"):
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.m.CONFIG_DIR, name)).st_mode), 0o600)
        host = ini(read(self.m.CONFIG_DIR, "MMDVM-Host.ini"))
        gate = ini(read(self.m.CONFIG_DIR, "DMRGateway.ini"))
        self.assertEqual((host["General"]["Callsign"], host["General"]["Id"], host["General"]["Timeout"], host["General"]["Duplex"]),
                         ("N0CALL", "123456707", "120", "0"))
        self.assertEqual((host["Modem"]["RXFrequency"], host["Modem"]["TXFrequency"]), ("433550000", "433550000"))
        self.assertEqual((host["Modem"]["Protocol"], host["Modem"]["UARTSpeed"], host["Modem"]["RFLevel"]), ("uart", "115200", "51"))
        self.assertEqual(host["Modem"]["UARTPort"], self.path("dev", "serial", "by-id", "usb-RadioFoundry_DM-1701-if00"))
        self.assertEqual((host["DMR"]["Enable"], host["DMR"]["ColorCode"]), ("1", "3"))
        self.assertEqual((host["DMR Network"]["Slot1"], host["DMR Network"]["Slot2"]), ("0", "1"))
        self.assertEqual((host["CW Id"]["Enable"], host["CW Id"]["Time"]), ("1", "15"))
        for mode in ("D-Star", "System Fusion", "P25", "NXDN", "POCSAG", "FM"):
            self.assertEqual(host[mode], {"Enable": "0"})
            self.assertEqual(host[mode + " Network"], {"Enable": "0"})
        self.assertEqual((host["MQTT"]["Host"], host["Log"]), ("127.0.0.1", {"DisplayLevel": "2", "MQTTLevel": "0"}))
        self.assertEqual((host["DMR Network"]["LocalPort"], host["DMR Network"]["GatewayPort"]),
                         (gate["General"]["RptPort"], gate["General"]["LocalPort"]))
        self.assertEqual(gate["General"]["Id"], host["General"]["Id"])
        self.assertEqual((gate["DMR Network 1"]["Password"], gate["DMR Network 1"]["Port"]), (WORD, "62031"))
        self.assertNotIn(WORD, str(host))

    def test_every_power_step_lands_in_its_own_fifth(self):
        for spread in (lambda n: n * 5 // 100, lambda n: n * 4 // 99, lambda n: round(n * 4 / 99)):
            self.assertEqual([spread(n) for n in self.m.RF_LEVELS], [0, 1, 2, 3, 4])

    def test_morse_can_be_off(self):
        self.fill()
        self.m.save_settings({"radio": {"cwid": 0}})
        self.assertEqual(ini(self.m.mmdvm_ini(self.m.settings_now(), "/dev/ttyACM0"))["CW Id"]["Enable"], "0")


class Radio(Base):
    def test_not_there(self):
        self.assertIsNone(self.m.find_radio())

    def test_found_by_its_usb_id(self):
        self.plug_in()
        self.assertEqual(self.m.find_radio()["dev"], "ttyACM0")
        self.assertEqual(self.m.find_radio()["product"], "RadioFoundry DM-1701")

    def test_other_usb_serial_devices_are_ignored(self):
        self.plug_in(vid="1a86", pid="7523")
        self.assertIsNone(self.m.find_radio())

    def test_without_a_by_id_link(self):
        self.plug_in("ttyACM3", by_id=False)
        self.assertEqual(self.m.find_radio()["port"], self.path("dev", "ttyACM3"))

    def test_a_moved_radio_is_followed(self):
        self.fill()
        self.installed()
        self.m.write_hotspot_files(self.m.settings_now(), "/dev/ttyACM0")
        self.plug_in("ttyACM1", by_id=False)
        self.assertTrue(self.m.keep_port())
        self.assertEqual(self.calls, [("try-restart", "mmdvmhost.service")])
        with unittest.mock.patch.object(self.m, "_last_port", lambda: self.path("dev", "ttyACM1")):
            self.assertFalse(self.m.keep_port())


class Units(Base):
    def test_text(self):
        units = self.m.hotspot_units()
        self.assertEqual(list(units), ["dmrgateway.service", "mmdvmhost.service"])
        for name, text in units.items():
            self.assertTrue(text.startswith(self.m.UNIT_MARK + "\n[Unit]\n"))
            self.assertIn("DynamicUser=yes", text)
            self.assertIn("TimeoutStopSec=10\n", text)
            self.assertNotIn(WORD, text)
        self.assertIn("SupplementaryGroups=dialout", units["mmdvmhost.service"])
        self.assertNotIn("SupplementaryGroups", units["dmrgateway.service"])
        self.assertIn("After=network-online.target mosquitto.service dmrgateway.service", units["mmdvmhost.service"])

    def test_a_forced_stop_counts_as_stopped(self):
        self.m._run = lambda cmd, timeout=0: "\n\n".join("Id=%s\nLoadState=loaded\nActiveState=failed\nSubState=failed\nNRestarts=0" % name for name in self.m.UNITS)
        self.assertEqual({name: unit["active"] for name, unit in self.m.units_state().items()},
                         {"mmdvmhost.service": "inactive", "dmrgateway.service": "inactive", "dmrgate.service": "failed"})
        rows = self.m.units_state()
        self.assertEqual([(rows[n]["text"], rows[n]["tone"]) for n in self.m.UNITS], [("Stopped", "off"), ("Stopped", "off"), ("Failed", "bad")])

    def test_unit_rows(self):
        os.makedirs(self.path("units", "multi-user.target.wants"))
        os.symlink("../mmdvmhost.service", self.path("units", "multi-user.target.wants", "mmdvmhost.service"))
        began = int((time.clock_gettime(time.CLOCK_MONOTONIC) - 5) * 1e6)
        self.m._run = lambda cmd, timeout=0: ("Id=mmdvmhost.service\nLoadState=loaded\nActiveState=active\nSubState=running\nNRestarts=0\n"
                                              "ActiveEnterTimestampMonotonic=%d\n\nId=dmrgateway.service\nLoadState=not-found\nActiveState=inactive\n" % began)
        rows = self.m.units_state()
        self.assertEqual(rows["mmdvmhost.service"], {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True})
        self.assertEqual(rows["dmrgateway.service"], {"found": False, "active": "inactive", "text": "Not installed", "tone": "off", "enabled": False})
        self.assertEqual(rows["dmrgate.service"]["text"], "Could not read the service state")

    def test_supply_note(self):
        for bits, word in ((None, ""), (0, ""), (0x50005, "is low now"), (0x50000, "has been low"), (0x4, "it is hot"), (0x40000, "")):
            self.m.pi_read_throttled = lambda bits=bits: bits
            note = self.m.supply_note()
            self.assertEqual(bool(note), bool(word))
            self.assertIn(word, note)

    @unittest.skipUnless(shutil.which("systemd-analyze"), "no systemd-analyze")
    def test_systemd_accepts_them(self):
        self.installed()
        for name in self.m.hotspot_units():
            got = subprocess.run(["systemd-analyze", "verify", self.path("units", name)], capture_output=True, text=True, timeout=60)
            bad = [line for line in (got.stderr + got.stdout).splitlines() if self.path("units", name) in line]
            self.assertEqual(bad, [])

    def test_foreign_services_are_left_alone(self):
        write(self.path("units", "mmdvmhost.service"), "[Unit]\nDescription=someone else\n")
        self.assertIn("already has a service called mmdvmhost.service", self.m.other_hotspot())
        self.assertEqual(self.m.job_start("install")[0], 409)
        self.m.remove_hotspot(lambda text: None)
        self.assertTrue(os.path.exists(self.path("units", "mmdvmhost.service")))
        self.assertEqual(self.m.service_action("mmdvmhost.service", "stop")[0], 409)

    def test_dvswitch_is_refused(self):
        write(self.path("units", "mmdvm_bridge.service"), "[Unit]\n")
        self.assertIn("DVSwitch", self.m.other_hotspot())

    def test_service_actions(self):
        self.installed()
        self.assertEqual(self.m.service_action("mmdvmhost.service", "start")[0], 409)
        self.fill()
        self.assertEqual(self.m.service_action("mmdvmhost.service", "start"), (200, "Started."))
        self.assertEqual(self.calls, [("start", "mmdvmhost.service")])
        self.assertEqual(self.m.service_action("dmrgate.service", "stop")[0], 400)
        self.calls.clear()
        self.assertEqual(self.m.service_action("dmrgate.service", "restart"), (200, "This page is restarting."))
        self.assertEqual(self.calls, [])
        end = time.time() + 5
        while time.time() < end and not self.calls:
            time.sleep(0.05)
        self.assertEqual(self.calls, [("--no-block", "restart", "dmrgate.service")])
        self.assertEqual(self.m.service_action("ssh.service", "restart")[0], 400)
        self.assertFalse(self.m.system_power("halt")["ok"])
        self.assertEqual({what: cmd for what, (cmd, _said) in self.power.items()}, {"reboot": ["reboot"], "shutdown": ["shutdown", "-h", "now"]})


HEARD = [
    "I: 2026-12-27 12:00:00.000 MMDVM protocol version: 1, description: RadioFoundry DM-1701 1.9.0",
    "M: 2026-12-27 12:00:05.000 DMR Slot 2, received RF voice header from 1234567 to TG 91",
    "M: 2026-12-27 12:00:09.000 DMR Slot 2, received RF end of voice transmission from 1234567 to TG 91, 3.6 seconds, BER: 0.4%",
    "M: 2026-12-27 12:00:12.000 DMR Slot 2, received network voice header from 3112345 to TG 91",
]
ENDED = "M: 2026-12-27 12:00:52.000 DMR Slot 2, received network end of voice transmission from 3112345 to TG 91, 40.0 seconds, 2% packet loss, BER: 0.0%"
STARTING = "I: 2026-12-27 12:00:00.000 MMDVM-Host-20261028 is starting"


class Status(Base):
    def setUp(self):
        super().setUp()
        self.units = {}
        self.m.units_state = lambda: self.units
        self.m.Watch.read = lambda watch, args: None

    def up(self, host="active", net="active"):
        for name, state in (("mmdvmhost.service", host), ("dmrgateway.service", net)):
            self.units[name] = {"found": True, "active": state, "text": state, "tone": "", "enabled": True}

    def feed(self, unit, *lines):
        for i, line in enumerate(lines):
            self.m.WATCH.feed(unit, time.time() + i / 1000, line)

    def test_steps_from_nothing_to_running(self):
        s = self.m.status_view()
        self.assertEqual((s["host"]["text"], s["net"]["state"], s["next"]), ("Not installed", "off", "Press Install to build the two hotspot programs."))
        self.assertEqual([x["state"] for x in s["install"]["steps"]], ["wait", "", "", "", ""])
        self.assertFalse(s["install"]["reset"])
        self.installed()
        s = self.m.status_view()
        self.assertEqual(s["next"], "Add your call sign, your DMR ID and your BrandMeister hotspot password to go on the air.")
        self.assertEqual([x["state"] for x in s["install"]["steps"]], ["wait", "ok", "ok", "ok", "wait"])
        self.fill()
        self.assertIn("Plug the DM-1701 into the Pi", self.m.status_view()["next"])
        self.plug_in()
        self.up()
        s = self.m.status_view()
        self.assertEqual((s["next"], s["host"]["text"], s["host"]["tone"], s["call"], s["id"]), ("", "Hotspot running", "ok", "N0CALL", "123456707"))

    def test_calls(self):
        self.installed()
        self.fill()
        self.plug_in()
        self.up()
        self.feed("mmdvmhost.service", *HEARD)
        s = self.m.status_view()
        self.assertEqual(s["firmware"], "RadioFoundry DM-1701 1.9.0")
        self.assertEqual((s["now"]["way"], s["now"]["from"], s["now"]["to"]), ("out", "3112345", "TG 91"))
        self.assertEqual((s["last"]["way"], s["last"]["from"], s["last"]["secs"], s["today"]["ber"]), ("in", "N0CALL", 3.6, 0.4))
        self.feed("mmdvmhost.service", ENDED)
        s = self.m.status_view()
        self.assertIsNone(s["now"])
        self.assertEqual((s["today"]["sent"], s["today"]["longest"], s["today"]["calls"], s["last"]["loss"]), (40.0, 40.0, 2, 2.0))

    def test_a_call_with_no_end_does_not_stay(self):
        self.up()
        self.m.WATCH.feed("mmdvmhost.service", time.time() - 500, HEARD[3])
        self.assertIsNone(self.m.WATCH.refresh(180)["now"])

    def test_yesterday_does_not_count(self):
        self.m.WATCH.feed("mmdvmhost.service", time.time() - 86400, ENDED)
        self.assertEqual(self.m.WATCH.refresh(180)["today"]["calls"], 0)

    def test_sign_in_state(self):
        self.up()
        stamp = "M: 2026-12-27 12:00:00.000 "
        for line, state in (("DMRGateway-20260101 is starting", "wait"), ("BrandMeister, Opening DMR Network", "wait"),
                            ("BrandMeister, Login to the master has failed, retrying network ...", "bad"),
                            ("BrandMeister, Closing DMR Network", "bad"), ("BrandMeister, Opening DMR Network", "bad"),
                            ("BrandMeister, Logged into the master successfully", "ok"),
                            ("BrandMeister, Connection to the master has timed out, retrying connection", "bad")):
            self.feed("dmrgateway.service", stamp + line)
            self.assertEqual(self.m.status_view()["net"]["state"], state, line)
        self.up(net="inactive")
        self.assertEqual(self.m.status_view()["net"]["text"], "Off")

    def test_radio_unplugged_and_crashing(self):
        self.installed()
        self.fill()
        self.up(host="activating")
        self.assertEqual(self.m.status_view()["host"]["text"], "Radio not found")
        self.plug_in()
        self.feed("mmdvmhost.service", "E: 2026-12-27 12:00:00.000 Cannot open device - /dev/ttyACM0")
        host = self.m.status_view()["host"]
        self.assertEqual((host["text"], host["note"]), ("Not running, trying again", "The radio's USB port could not be opened."))
        self.feed("mmdvmhost.service", "E: 2026-12-27 12:00:00.000 Something new")
        self.assertEqual(self.m.status_view()["host"]["note"], "Something new")

    def test_running_only_once_the_radio_answers(self):
        self.installed()
        self.fill()
        self.plug_in()
        self.up()
        stamp = "E: 2026-12-27 12:00:00.000 "
        for line, text, note in ((STARTING, "Waiting for the radio", ""), (HEARD[0], "Hotspot running", None), (HEARD[1], "Hotspot running", None),
                                 (stamp + "No reply from the modem for some time, resetting it", "Waiting for the radio", "stopped answering"),
                                 (HEARD[0], "Hotspot running", None), (STARTING, "Waiting for the radio", ""),
                                 (stamp + "Unable to read the firmware version after six attempts", "Waiting for the radio", "Hotspot allowed"),
                                 (STARTING, "Waiting for the radio", "Hotspot allowed"), (HEARD[0], "Hotspot running", None)):
            self.feed("mmdvmhost.service", line)
            s = self.m.status_view()
            self.assertEqual(s["host"]["text"], text, line)
            self.assertIn(note or "", s["host"].get("note", ""))
            self.assertEqual("note" in s["host"], note is not None)
            self.assertEqual(bool(s["now"]), line == HEARD[1])

    def test_journal_lines_that_are_not_text(self):
        del self.m.Watch.read
        self.m = load(dict(os.environ))
        rows = [{"MESSAGE": list(HEARD[1].encode()), "_SYSTEMD_UNIT": "mmdvmhost.service", "__REALTIME_TIMESTAMP": str(int(time.time() * 1e6)), "__CURSOR": "c1"},
                {"MESSAGE": None, "__REALTIME_TIMESTAMP": "x"}]
        asked = []
        self.m._run = lambda cmd, timeout=0: asked.append(cmd) or "\n".join([json.dumps(r) for r in rows] + ["{broken"])
        self.assertEqual(self.m.WATCH.refresh(180)["now"]["from"], "1234567")
        self.m.WATCH.polled = 0
        self.m.WATCH.refresh(180)
        self.assertIn("--after-cursor=c1", asked[-1])

    def test_log_hides_the_password(self):
        self.fill()
        row = json.dumps({"MESSAGE": "I: 2026-12-27 12:00:00.000 Password: " + WORD, "__REALTIME_TIMESTAMP": "1"})
        self.m._run = lambda cmd, timeout=0: row
        text = self.m.log_view("networks")
        self.assertIn("Password: (hidden)", text)
        self.assertNotIn(WORD, text)
        self.assertIsNone(self.m.log_view("../etc/shadow"))


STUB_MAKE = """#!/bin/sh
name=$(basename "$PWD")
if [ -e "$DG_TMP/fail-$name" ]; then echo "error: no"; exit 2; fi
if [ -e "$DG_TMP/oom-$name" ]; then echo "c++: fatal error: Killed signal terminated program cc1plus"; exit 2; fi
if [ -e "$DG_TMP/slow-$name" ]; then sleep 60; fi
printf '#!/bin/sh\\necho "%s version 1"\\n' "$name" > "$name"
chmod +x "$name"
echo "$name $*" >> "$DG_TMP/made"
"""
STUB_DPKG_TOOL = """#!/bin/sh
case "$*" in
  --audit) [ -e "$DG_TMP/cut-off" ] && echo "g++ is half configured";;
  *--configure*) rm -f "$DG_TMP/cut-off"; echo "$*" >> "$DG_TMP/mended";;
esac
exit 0
"""
STUB_DPKG = "#!/bin/sh\nfor p in g++ make git ca-certificates libmosquitto-dev nlohmann-json3-dev mosquitto; do [ -e \"$DG_TMP/no-packages\" ] || echo \"$p ii \"; done\n"


class Install(Base):
    def setUp(self):
        super().setUp()
        os.chmod(self.tmp, 0o755)
        for name, text in (("make", STUB_MAKE), ("dpkg-query", STUB_DPKG),
                           ("apt-get", "#!/bin/sh\necho \"$*\" >> \"$DG_TMP/apt\"\n[ ! -e \"$DG_TMP/apt-fails\" ]\n"),
                           ("dpkg", STUB_DPKG_TOOL)):
            write(self.path("bin", name), text, 0o755)
        os.environ["PATH"] = self.path("bin") + ":" + os.environ["PATH"]
        os.environ["DG_TMP"] = self.tmp
        write(self.path("made"), "", 0o666)
        self.commits = {}
        for key, prog in self.m.PROGRAMS.items():
            src = self.path("origin", prog["name"])
            os.makedirs(src)
            git = ["git", "-C", src, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
            subprocess.run([*git, "init", "-q"], check=True)
            write(os.path.join(src, "main.cpp"), "x")
            subprocess.run([*git, "add", "."], check=True)
            subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
            subprocess.run([*git, "config", "uploadpack.allowAnySHA1InWant", "true"], check=True)
            self.commits[key] = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            prog["url"] = "file://" + src
            if os.geteuid() == 0:
                who = pwd.getpwnam("nobody")
                for folder, _dirs, files in os.walk(src):
                    for name in [folder] + [os.path.join(folder, f) for f in files]:
                        os.chown(name, who.pw_uid, who.pw_gid)
            self.assertRegex(prog["commit"], "^[0-9a-f]{40}$")
            prog["commit"] = self.commits[key]
        self.m.RETRY_SEC = 0
        self.signals = [(s, signal.getsignal(s)) for s in (signal.SIGTERM, signal.SIGINT)]
        self.addCleanup(lambda: [signal.signal(s, h) for s, h in self.signals])

    def steps(self):
        return {x["key"]: x["state"] for x in self.m.job_steps(self.m.job_now(), self.m.find_radio(), {})}

    def test_builds_and_waits_for_settings(self):
        self.assertEqual(self.m.hotspot_job("install"), 0)
        job = self.m.job_now()
        self.assertEqual((job["ok"], job["running"], job["message"]), (True, False, "Finished. The hotspot programs are installed."))
        self.assertEqual(job["commits"], self.commits)
        self.assertEqual(job["versions"]["net"], "DMRGateway version 1")
        self.assertTrue(self.m.hotspot_complete())
        self.assertFalse(os.path.exists(self.m.BUILD_DIR))
        self.assertEqual(self.steps(), {"radio": "wait", "tools": "ok", "host": "ok", "net": "ok", "boot": "wait"})
        self.assertNotIn(("restart", "dmrgateway.service", "mmdvmhost.service"), self.calls)
        self.assertFalse(self.m.job_leftovers(job))
        self.assertEqual(self.m.job_start("install")[0], 409)
        self.assertEqual(self.m.job_start("reset")[0], 409)
        made = read(self.path("made"))
        self.assertIn("DMRGateway -j%d CFLAGS=-O2" % self.m.build_jobs(), made)

    def test_starts_when_the_settings_are_there(self):
        self.fill()
        self.plug_in()
        self.assertEqual(self.m.hotspot_job("install"), 0)
        self.assertEqual(self.calls[-2:], [("enable", "dmrgateway.service", "mmdvmhost.service"), ("restart", "dmrgateway.service", "mmdvmhost.service")])
        self.assertTrue(os.path.exists(os.path.join(self.m.CONFIG_DIR, "MMDVM-Host.ini")))

    def test_missing_packages_are_installed(self):
        write(self.path("no-packages"), "")
        self.assertEqual(self.m.hotspot_job("install"), 0)
        apt = read(self.path("apt"))
        self.assertIn("install -y --no-install-recommends g++ make git ca-certificates libmosquitto-dev nlohmann-json3-dev mosquitto", apt)

    def test_a_cut_off_package_install_is_finished_first(self):
        for action in ("install", "reset"):
            with self.subTest(action=action):
                write(self.path("cut-off"), "")
                self.assertEqual(self.m.hotspot_job(action), 0)
                self.assertFalse(os.path.exists(self.path("cut-off")))
        self.assertEqual(len(read(self.path("mended")).splitlines()), 2)

    def test_apt_failure(self):
        write(self.path("no-packages"), "")
        write(self.path("apt-fails"), "")
        self.assertEqual(self.m.hotspot_job("install"), 1)
        self.assertEqual(self.steps()["tools"], "fail")
        self.assertIn("packages could not be installed", self.m.job_now()["message"])

    def test_failed_build_carries_on_and_resets(self):
        write(self.path("fail-DMRGateway"), "")
        self.assertEqual(self.m.hotspot_job("install"), 1)
        self.assertEqual((self.steps()["host"], self.steps()["net"]), ("ok", "fail"))
        self.assertTrue(self.m.job_leftovers(self.m.job_now()))
        os.remove(self.path("fail-DMRGateway"))
        write(self.path("made"), "", 0o666)
        self.assertEqual(self.m.hotspot_job("install"), 0)
        self.assertNotIn("MMDVM-Host", read(self.path("made")))

    def test_reset_clears_a_failed_install_only(self):
        self.fill()
        write(self.path("fail-DMRGateway"), "")
        self.m.hotspot_job("install")
        self.assertEqual(self.m.hotspot_job("reset"), 0)
        self.assertFalse(os.path.exists(self.m.PROGRAM_DIR))
        self.assertFalse(os.path.exists(self.m.BUILD_DIR))
        self.assertEqual(self.steps(), {"radio": "wait", "tools": "", "host": "", "net": "", "boot": ""})
        self.assertEqual(self.m.job_now()["message"], "Reset done. Your settings are kept, and so are the Debian packages.")
        self.assertEqual(self.m.load_settings()["bm"]["password"], WORD)
        self.assertFalse(self.m.job_leftovers(self.m.job_now()))

    def test_reset_after_a_failed_rebuild_keeps_the_working_programs(self):
        self.assertEqual(self.m.hotspot_job("install"), 0)
        before = os.stat(self.m.program_path("net")).st_mtime_ns
        write(self.path("fail-MMDVM-Host"), "")
        self.assertEqual(self.m.hotspot_job("rebuild"), 1)
        self.assertTrue(self.m.hotspot_complete())
        self.assertTrue(self.m.job_leftovers(self.m.job_now()))
        self.assertEqual(self.m.hotspot_job("reset"), 0)
        self.assertTrue(self.m.hotspot_complete())
        self.assertEqual(os.stat(self.m.program_path("net")).st_mtime_ns, before)
        self.assertEqual(self.m.job_now()["commits"], self.commits)

    def test_out_of_memory_is_named(self):
        write(self.path("oom-MMDVM-Host"), "")
        self.assertEqual(self.m.hotspot_job("install"), 1)
        self.assertIn("ran out of memory while building MMDVM-Host", self.m.job_now()["message"])

    def test_wrong_version_is_refused(self):
        self.m.PROGRAMS["net"]["commit"] = "0" * 40
        self.assertEqual(self.m.hotspot_job("install"), 1)
        self.assertIn("DMRGateway could not be downloaded", self.m.job_now()["message"])
        self.assertFalse(os.path.exists(self.m.program_path("net")))

    def test_no_room(self):
        self.m.BUILD_FREE_MB = 10 ** 9
        self.assertEqual(self.m.hotspot_job("install"), 1)
        self.assertIn("MB free on the SD card", self.m.job_now()["message"])

    def test_stop_in_the_middle(self):
        write(self.path("slow-MMDVM-Host"), "")
        main = os.getpid()

        def later():
            end = time.time() + 20
            while time.time() < end and "Building MMDVM-Host" not in self.m._job_log(self.m.JOB_LOG):
                time.sleep(0.05)
            time.sleep(0.3)
            os.kill(main, signal.SIGTERM)
        threading.Thread(target=later, daemon=True).start()
        began = time.time()
        self.assertEqual(self.m.hotspot_job("install"), 1)
        self.assertLess(time.time() - began, 30)
        self.assertEqual(self.steps()["host"], "stop")
        self.assertIn("Stopped.", self.m.job_now()["message"])

    def test_a_job_that_died_is_noticed(self):
        self.m.job_save(dict(self.m._job_blank(), action="install", running=True, pid=2 ** 22 + 5, started=time.time(), steps={"host": "run"}))
        job = self.m.job_now()
        self.assertEqual((job["running"], job["steps"]["host"], job["message"]), (False, "stop", "It stopped before it finished."))
        self.assertTrue(self.m.job_leftovers(job))

    def test_two_jobs_never_run_together(self):
        self.m._pid_is_job = lambda pid: True
        self.m.job_save(dict(self.m._job_blank(), action="install", running=True, pid=4, started=time.time()))
        self.assertEqual(self.m.job_start("install"), (409, "The install is running."))
        self.assertEqual(self.m.job_start("reset")[0], 409)

    def test_spawn_failure_is_told(self):
        self.m.job_spawn = lambda action: "The job could not be started: nope"
        self.assertEqual(self.m.job_start("install"), (500, "The job could not be started: nope"))
        self.assertEqual(self.m.job_now()["message"], "The job could not be started: nope")


class Web(Base):
    def setUp(self):
        super().setUp()
        self.m._check_session = lambda token, touch=True: token == "good"
        self.httpd = self.m.Server(("127.0.0.1", 0), self.m.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def call(self, method, path, body=None, auth=True, xhr=True):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=20)
        head = {}
        if auth:
            head["Cookie"] = "asl_dvs_session=good"
        if xhr:
            head["X-Requested-With"] = "XMLHttpRequest"
        conn.request(method, path, json.dumps(body) if isinstance(body, dict) else body, head)
        r = conn.getresponse()
        data = r.read()
        conn.close()
        return r.status, json.loads(data) if r.getheader("Content-Type") == "application/json" else data

    def test_every_page_route_needs_a_login(self):
        for path, (need, _name) in self.m.GET_ROUTES.items():
            if need == "auth":
                self.assertEqual(self.call("GET", path, auth=False)[0], 401, path)
        for path, (need, _name) in self.m.POST_ROUTES.items():
            if need == "auth":
                self.assertEqual(self.call("POST", path, {}, auth=False)[0], 401, path)
            self.assertEqual(self.call("POST", path, {}, xhr=False)[0], 403, path)

    def test_views_answer(self):
        for path in ("/api/status", "/api/settings", "/api/system", "/api/log?which=page", "/api/install/log"):
            code, reply = self.call("GET", path)
            self.assertEqual((code, reply["ok"]), (200, True), path)
        self.assertEqual(self.call("GET", "/api/log?which=zz")[0], 400)
        self.assertFalse([ip for ip in self.call("GET", "/api/system")[1]["net"]["ips"] if ip.startswith("127.")])

    def test_settings_errors_have_a_message(self):
        code, reply = self.call("POST", "/api/settings", {"radio": {"freq": "1"}})
        self.assertEqual((code, reply), (400, {"ok": False, "message": "Type the frequency in MHz, for example 438.800."}))
        self.assertEqual(self.call("POST", "/api/settings", "[1]")[0], 400)
        self.assertEqual(self.call("POST", "/api/settings", "x" * 20000)[0], 400)

    def test_power_needs_a_yes(self):
        self.assertEqual(self.call("POST", "/api/power", {"action": "reboot"})[0], 400)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.call("POST", "/api/power", {"action": ["reboot"], "confirm": True})[0], 400)
        with unittest.mock.patch("os.geteuid", return_value=0):
            self.assertEqual(self.call("POST", "/api/power", {"action": "shutdown", "confirm": True}), (200, {"ok": True, "message": "Shutting down..."}))
        end = time.time() + 5
        while time.time() < end and not os.path.exists(self.path("power-shutdown")):
            time.sleep(0.05)
        self.assertTrue(os.path.exists(self.path("power-shutdown")))
        self.assertFalse(os.path.exists(self.path("power-reboot")))

    def test_page(self):
        code, page = self.call("GET", "/", auth=False)
        self.assertEqual(code, 200)
        self.assertIn(b"<title>DMR_1701_Gateway</title>", page)
        self.assertNotIn(b"__NONCE__", page)


PAGE_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], spill: {}, wide: {}, dialog: {}, toast: null };
  const spill = () => [...document.querySelectorAll("button")].filter((b) => b.offsetParent && b.scrollWidth > b.clientWidth + 1).map((b) => b.textContent)
    .concat([...document.querySelectorAll(".card")].filter((c) => c.offsetParent && c.scrollWidth > c.clientWidth + 1).map((c) => "card " + c.querySelector("h2").textContent));
  const box = (sel) => { const r = document.querySelector(sel).getBoundingClientRect(); return [r.left, r.top, innerWidth - r.right, innerHeight - r.bottom].map(Math.round); };
  for (const [w, h] of [[320, 300], [390, 844], [768, 900], [1280, 900]]) {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    page.on("pageerror", (e) => out.errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error" && !/status of 400/.test(m.text())) out.errors.push(m.text()); });
    await page.goto(input.url);
    await page.waitForSelector("#steps li");
    for (const tab of ["radio", "system"]) {
      await page.click("#tab-" + tab);
      if (tab === "system") await page.waitForSelector(".svc");
      out.spill[w + tab] = await page.evaluate(spill);
      out.wide[w + tab] = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    }
    await page.click("#p-off");
    out.dialog[w] = await page.evaluate(box, "#ask");
    await page.click("#askno");
    if (w === 320) {
      await page.click("#tab-radio");
      await page.fill("#freq", "145.900");
      out.sat = await page.textContent("#freqnote");
      await page.fill("#freq", "146.550");
      out.fine = await page.textContent("#freqnote");
      await page.waitForTimeout(3500);
      out.typed = await page.inputValue("#freq");
      await page.fill("#freq", "500");
      await page.click("#rsave");
      await page.waitForSelector("#toast:not([hidden])");
      out.said = await page.textContent("#toast");
      out.toast = await page.evaluate(box, "#toast");
      await page.click("#rundo");
      out.undone = await page.inputValue("#freq");
      await page.click("#power button:nth-child(1)");
      await page.click("#rsave");
      await page.waitForFunction(() => /^Saved/.test(document.getElementById("toast").textContent));
      out.saved = await page.evaluate(async () => (await (await fetch("/api/settings")).json()).radio.power);
      out.pw = await page.inputValue("#bmpw");
    }
    await page.close();
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


class Page(Web):
    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_in_a_browser(self):
        self.m._check_session = lambda token, touch=True: True
        self.installed()
        self.fill()
        up = {"found": True, "active": "active", "text": "Running 3 d 4 h", "tone": "ok", "enabled": True}
        self.m.units_state = lambda: {name: dict(up) for name in ("mmdvmhost.service", "dmrgateway.service", "dmrgate.service")}
        self.m.Watch.read = lambda watch, args: None
        self.m.WATCH.feed("mmdvmhost.service", time.time(), HEARD[3])
        self.m.reach_state = lambda host: {"text": "Reachable, 38 ms", "tone": "ok"}
        js = write(self.path("page.js"), PAGE_JS)
        arg = write(self.path("page.json"), json.dumps({"url": "http://127.0.0.1:%d/" % self.httpd.server_address[1],
                                                        "mod": os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or ""}))
        r = subprocess.run(["node", js, arg], capture_output=True, text=True, timeout=100)
        self.assertEqual(r.returncode, 0, r.stderr[:2000])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        if out.get("skip"):
            self.skipTest(out["skip"])
        self.assertEqual(out["errors"], [])
        self.assertEqual({k: v for k, v in out["spill"].items() if v}, {})
        self.assertEqual({k: v for k, v in out["wide"].items() if v > 0}, {})
        for size, edges in list(out["dialog"].items()) + [("toast", out["toast"])]:
            self.assertGreaterEqual(min(edges), 8, (size, edges))
        self.assertIn("satellite segment", out["sat"])
        self.assertIn("Outside the satellite segments", out["fine"])
        self.assertEqual((out["typed"], out["undone"], out["saved"], out["pw"]), ("146.550", "433.550", 0, ""))
        self.assertEqual(out["said"], "The DM-1701 covers 136-174 and 400-480 MHz.")


class Master(threading.Thread):
    def __init__(self, word):
        super().__init__(daemon=True)
        self.word = word.encode()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.sock.settimeout(0.2)
        self.salt = b"\x01\x02\x03\x04"
        self.seen = []
        self.config = b""
        self.peer = None
        self.ids = set()
        self.on = True

    def run(self):
        while self.on:
            try:
                data, peer = self.sock.recvfrom(2048)
            except (socket.timeout, OSError):
                continue
            self.peer = peer
            if data.startswith(b"RPTL"):
                self.ids.add(int.from_bytes(data[4:8], "big"))
                self.sock.sendto(b"RPTACK" + self.salt, peer)
            elif data.startswith(b"RPTK"):
                good = data[8:40] == hashlib.sha256(self.salt + self.word).digest()
                self.sock.sendto(b"RPTACK" + data[4:8] if good else b"MSTNAK" + data[4:8], peer)
            elif data.startswith(b"RPTC"):
                self.config = data
                self.sock.sendto(b"RPTACK" + data[4:8], peer)
            elif data.startswith(b"RPTPING"):
                self.sock.sendto(b"MSTPONG" + data[7:11], peer)
            elif data.startswith(b"DMRD"):
                self.seen.append(data)


def dmrd(src, dst, slot=2, kind=0x21, count=0, voice=bytes(33)):
    return (b"DMRD" + bytes([count]) + src.to_bytes(3, "big") + dst.to_bytes(3, "big") + (123456707).to_bytes(4, "big") +
            bytes([0x80 | kind if slot == 2 else kind]) + b"\x11\x22\x33\x44" + voice + b"\x00\x00")


RF_HEAD = bytes.fromhex("0222096c13e40e98500077c0446d5d7f77fd757e334c1530121008805401968289")
RF_TAIL = bytes.fromhex("024d09b813540ee05070776044ad5d7f77fd757966581608157004c05c018f82ba")
NET_HEAD = bytes.fromhex("0f830f9e1c2c058811001a81446d5d7f77fd757e31bc2b58782038a05740248587")
NET_TAIL = bytes.fromhex("0fec0f4a1c9c05f011701a2144ad5d7f77fd757964a828607f4034e05f403d85b4")
SILENCE = bytes.fromhex("b9e881526173002a6bb9e881526000000000000173002a6bb9e881526173002a6b")


class Dm1701(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self.host = None
        self.set = {}
        self.sends = []
        self.on = True
        self.answers = True

    def say(self, kind, body=b""):
        self.sock.sendto(bytes([0xE0, 3 + len(body), kind]) + body, self.host)

    def run(self):
        while self.on:
            try:
                data, self.host = self.sock.recvfrom(2048)
            except (socket.timeout, OSError):
                continue
            if data[0] != 0xE0 or not self.answers:
                continue
            kind, body = data[2], data[3:]
            if kind == 0x00:
                self.say(0x00, b"\x01RadioFoundry DM-1701 1.9.0")
            elif kind == 0x01:
                self.say(0x01, b"\x02\x00\x00\x00\x00\x0a\x00\x00\x00")
            elif kind == 0x1A:
                self.sends.append(body)
            else:
                self.set[kind] = body
                self.say(0x70, bytes([kind]))

    def talk(self, frames):
        self.say(0x1A, b"\x41" + RF_HEAD)
        for n in range(frames):
            time.sleep(0.03)
            self.say(0x1A, bytes([n % 6 or 0x20]) + SILENCE)
        self.say(0x1A, b"\x42" + RF_TAIL)


@unittest.skipUnless(GATEWAY, "set ASL_TEST_DMRGATEWAY to a built DMRGateway to run")
class RealGateway(Base):
    def program(self, unit, *cmd):
        run = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(run.stdout.close)
        self.addCleanup(run.wait)
        self.addCleanup(run.kill)
        threading.Thread(target=self.follow, args=(unit, run.stdout), daemon=True).start()
        return run

    def ports(self, count):
        with contextlib.ExitStack() as stack:
            socks = [stack.enter_context(contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))) for _ in range(count)]
            for sock in socks:
                sock.bind(("127.0.0.1", 0))
            return [sock.getsockname()[1] for sock in socks]

    def gateway(self, word, host_port=0):
        self.fill()
        self.master = Master(word)
        self.master.start()
        self.addCleanup(self.master.sock.close)
        self.addCleanup(self.master.join)
        self.addCleanup(setattr, self.master, "on", False)
        host = None
        if not host_port:
            host = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.addCleanup(host.close)
            host.bind(("127.0.0.1", 0))
            host.settimeout(10)
            host_port = host.getsockname()[1]
        gate = self.ports(1)[0]
        self.m.HOST_UDP, self.m.GATE_UDP, self.m.NET_PORT = host_port, gate, self.master.port
        s = json.loads(json.dumps(self.m.settings_now()))
        s["bm"]["server"] = "localhost"
        self.m.write_hotspot_files(s)
        self.program("dmrgateway.service", GATEWAY, os.path.join(self.m.CONFIG_DIR, "DMRGateway.ini"))
        return host, ("127.0.0.1", gate)

    def follow(self, unit, out):
        with contextlib.suppress(ValueError):
            for line in out:
                self.lines.append(line.rstrip("\n"))
                self.m.WATCH.feed(unit, time.time(), line.rstrip("\n"))

    def setUp(self):
        super().setUp()
        self.lines = []

    def until(self, what, limit=15):
        end = time.time() + limit
        while time.time() < end and not what():
            time.sleep(0.05)
        self.assertTrue(what(), "\n".join(self.lines[-25:]))

    def wait_net(self, state):
        end = time.time() + 30
        while time.time() < end and self.m.WATCH.net["state"] != state:
            time.sleep(0.1)
        self.assertEqual(self.m.WATCH.net["state"], state, self.m.WATCH.net)

    def test_signs_in_and_passes_calls_both_ways(self):
        host, gate = self.gateway(WORD)
        self.wait_net("ok")
        self.assertEqual(self.master.ids, {123456707})
        self.assertIn(b"N0CALL", self.master.config)
        self.assertIn(b"433550000433550000", self.master.config)
        host.sendto(dmrd(1234567, 91), gate)
        end = time.time() + 10
        while time.time() < end and not self.master.seen:
            time.sleep(0.05)
        self.assertEqual((int.from_bytes(self.master.seen[0][5:8], "big"), int.from_bytes(self.master.seen[0][8:11], "big")), (1234567, 91))
        self.master.sock.sendto(dmrd(3112345, 3100), self.master.peer)
        end = time.time() + 10
        got = b""
        while time.time() < end and not got.startswith(b"DMRD"):
            got = host.recv(2048)
        self.assertEqual((int.from_bytes(got[5:8], "big"), int.from_bytes(got[8:11], "big"), got[15] & 0x80), (3112345, 3100, 0x80))

    def test_a_refused_password_is_told(self):
        self.gateway("something else")
        self.wait_net("bad")
        self.assertIn("sign-in was refused", self.m.WATCH.net["text"])

    @unittest.skipUnless(HOST, "set ASL_TEST_MMDVMHOST to a built MMDVM-Host to run")
    def test_calls_from_the_radio_to_the_server_and_back(self):
        radio = Dm1701()
        radio.start()
        self.addCleanup(radio.sock.close)
        self.addCleanup(radio.join)
        self.addCleanup(setattr, radio, "on", False)
        udp, modem = self.ports(2)
        self.gateway(WORD, udp)
        ini_file = os.path.join(self.m.CONFIG_DIR, "MMDVM-Host.ini")
        text = read(ini_file)
        self.assertIn("Protocol=uart\n", text)
        write(ini_file, text.replace("Protocol=uart\n", "Protocol=udp\nModemAddress=127.0.0.1\nModemPort=%d\nLocalAddress=127.0.0.1\nLocalPort=%d\n"
                                     % (radio.port, modem)))
        run = self.program("mmdvmhost.service", HOST, ini_file)
        watch = self.m.WATCH
        self.until(lambda: any(line.endswith("is starting") and "MMDVM-Host-" in line for line in self.lines))
        self.until(lambda: watch.ready and watch.firmware)
        self.assertEqual(watch.firmware, "RadioFoundry DM-1701 1.9.0")
        self.until(lambda: any("Starting protocol handlers" in line for line in self.lines))
        freq, conf = radio.set[0x04], radio.set[0x02]
        self.assertEqual((int.from_bytes(freq[1:5], "little"), int.from_bytes(freq[5:9], "little"), freq[9]), (433550000, 433550000, 130))
        self.assertEqual((conf[0] & 0x80, conf[1], conf[6]), (0x80, 0x02, 3))
        said = "\n".join(self.lines)
        for line in ("Callsign: N0CALL", "Id: 123456707", "Timeout: 120s", "Color Code: 3", "Slot 1: disabled", "Slot 2: enabled", "Time: 15 mins"):
            self.assertIn("    " + line, said)
        for mode in ("D-Star", "YSF", "P25", "NXDN", "POCSAG", "FM"):
            self.assertIn("    %s: disabled" % mode, said)
        self.wait_net("ok")
        radio.talk(24)
        self.until(lambda: watch.last)
        self.assertEqual((watch.last["way"], watch.last["from"], watch.last["to"]), ("in", "1234567", "TG 91"))
        self.assertAlmostEqual(watch.last["secs"], 25 / 16.667, delta=0.2)
        self.assertIsNotNone(watch.today["ber"])
        self.until(lambda: any(data[15] == 0xA2 for data in self.master.seen))
        self.assertEqual({(int.from_bytes(d[5:8], "big"), int.from_bytes(d[8:11], "big"), d[15] & 0x80) for d in self.master.seen}, {(1234567, 91, 0x80)})
        self.assertGreater(len(self.master.seen), 20)
        radio.sends.clear()
        for n in range(32):
            kind, voice = (0x21, NET_HEAD) if n == 0 else (0x22, NET_TAIL) if n == 31 else ((n - 1) % 6 or 0x10, SILENCE)
            self.master.sock.sendto(dmrd(3112345, 3100, kind=kind, count=n, voice=voice), self.master.peer)
            time.sleep(0.05)
            if n == 10:
                self.assertEqual((watch.now["way"], watch.now["from"], watch.now["to"]), ("out", "3112345", "TG 3100"))
        self.until(lambda: watch.last["way"] == "out")
        self.assertEqual((watch.last["from"], watch.last["to"]), ("3112345", "TG 3100"))
        self.assertGreater(watch.today["sent"], 1)
        self.assertIsNotNone(watch.last["loss"])
        self.assertIsNone(watch.now)
        self.until(lambda: len(radio.sends) > 20)
        radio.answers = False
        self.until(lambda: not watch.ready)
        self.assertIn("stopped answering", watch.error["text"])
        radio.answers = True
        self.until(lambda: watch.ready, 25)
        run.terminate()
        self.assertEqual(run.wait(15), 0)

    @unittest.skipUnless(HOST, "set ASL_TEST_MMDVMHOST to a built MMDVM-Host to run")
    def test_a_missing_radio_is_told(self):
        self.fill()
        path = write(self.path("MMDVM-Host.ini"), self.m.mmdvm_ini(self.m.settings_now(), self.path("dev", "ttyACM0")))
        self.assertEqual(self.program("mmdvmhost.service", HOST, path).wait(20), 1)
        self.until(lambda: self.m.WATCH.error)
        self.assertEqual(self.m.WATCH.error["text"], "The radio's USB port could not be opened.")
        self.assertFalse(self.m.WATCH.ready)


if __name__ == "__main__":
    unittest.main(verbosity=1 if "-v" not in sys.argv else 2)
