#!/usr/bin/env python3
import ast
import collections
import contextlib
import glob
import hashlib
import http.client
import importlib.util
import itertools
import json
import os
import pwd
import re
import select
import shutil
import signal
import socket
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = sorted(glob.glob(os.path.join(ROOT, "dmrgate_v*.py")))[-1]
GATEWAY = os.environ.get("ASL_TEST_DMRGATEWAY", "")
BUILT = {key: os.environ.get(name, "") for key, name in (("ysf", "ASL_TEST_YSFGATEWAY"), ("link", "ASL_TEST_DMR2YSF"), ("nxdn", "ASL_TEST_NXDNGATEWAY"), ("nxlink", "ASL_TEST_DMR2NXDN"),
                                                       ("p25", "ASL_TEST_P25GATEWAY"), ("p25link", "ASL_TEST_DMR2P25"), ("dstar", "ASL_TEST_DSTARGATEWAY"), ("dstarlink", "ASL_TEST_DMR2DSTAR"),
                                                       ("m17", "ASL_TEST_M17GATEWAY"), ("m17link", "ASL_TEST_DMR2M17"))}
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


PORTS = itertools.count()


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
                       "DMRGATE_UNIT_DIR": self.path("units"), "DMRGATE_NODE_CONF": self.path("asl_dvs.conf"),
                       "INSTMON_LIBRARY_DIR": self.path("library"), "INSTMON_CONFIG_DIR": self.path("suite")})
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
        for key in self.m.HOTSPOT_KEYS:
            write(self.m.program_path(key), "x", 0o755)
        for name, text in self.m.hotspot_units().items():
            write(self.path("units", name), text)

    def current(self, key="net"):
        prog = self.m.PROGRAMS[key]
        self.m.job_save(dict(self.m._job_blank(), commits={key: prog["commit"] + self.m.edits_id(prog)}))

    def bridges(self, ysf=False):
        return [self.m.bridge_net(self.m.YSF, ysf), self.m.bridge_net(self.m.NXDN, False), self.m.bridge_net(self.m.P25, False), self.m.bridge_net(self.m.DSTAR, False), self.m.bridge_net(self.m.M17, False)]

    def older(self):
        self.fresh = self.m.default_settings
        self.m.default_settings = lambda: dict(self.fresh(), nets=[self.m.bm_net(), *[self.m.bridge_net(bridge, False) for bridge in self.m.BRIDGES]])

    def fill(self):
        self.m.save_settings({"radio": GOOD_RADIO})
        self.net("BrandMeister", password=WORD)
        self.calls.clear()

    def net(self, name, action="save", was=None, **more):
        old = self.m.find_net(self.m.settings_now()["nets"], name if was is None else was)
        home = "tgif.network" if "tgif" in name.lower() else re.sub("[^a-z0-9]", "", name.lower()) + ".example"
        net = {"name": name, "address": old["address"] if old else home, "prefix": old["prefix"] if old else 5}
        return self.m.save_net({"action": action, "was": old["name"] if old else "", "net": dict(net, **more)})

    def two(self):
        self.fill()
        self.net("TGIF", password="key-of-tgif")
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
        self.assertEqual(self.m.save_settings({"radio": GOOD_RADIO}), (200, "Saved."))
        self.assertEqual(self.net("BrandMeister", address="3102.Master.BrandMeister.network", password=WORD), (200, "Saved."))
        s = self.m.load_settings()
        self.assertEqual(s["radio"], {"freq": "433.550", "cc": 3, "power": 2, "call": "N0CALL", "id": "1234567", "suffix": "07",
                                      "nxid": "", "nxend": "", "m17end": "", "cwid": 15, "limit": 120})
        self.assertEqual(s["nets"], [{"name": "BrandMeister", "address": "3102.master.brandmeister.network:62031", "password": WORD, "url": "",
                                      "prefix": 0, "on": True, "node": "", "level": 0, "help": HELPS_ON},
                                     {"name": "TGIF", "address": "tgif.network:62031", "password": "", "url": "", "prefix": 5, "on": True, "node": "", "level": 0, "help": HELPS_ON}, *self.bridges(True)])
        self.assertEqual(self.m.settings_missing(s), [])
        self.assertEqual(stat.S_IMODE(os.stat(self.m.CONF_PATH).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.m.CONFIG_DIR).st_mode), 0o700)

    def test_bad_values_are_refused_and_nothing_is_written(self):
        for body in ({"address": "x y"}, {"address": "host\nPassword=x"}, {"address": "-bad.example"}, {"address": "a.example:99999"},
                     {"password": "abc"}, {"password": "abc\ndef"}, {"password": " spaced "}, {"password": 12345}, {"password": "x" * 65},
                     {"password": "with|bar"}, {"name": ""}, {"name": "x" * 25}, {"name": "a|b"}, {"name": "[x]"}, {"prefix": 16}, {"prefix": "x"}):
            with self.subTest(body=body):
                with self.assertRaises(self.m.SettingsError):
                    self.net(body.pop("name", "BrandMeister"), was="BrandMeister", **body)
        for part, body in (("radio", {"freq": "500"}), ("radio", {"freq": "433.5\n[x]"}), ("radio", {"freq": "abc"}),
                           ("radio", {"freq": "174.00001"}), ("radio", {"cc": 16}), ("radio", {"cc": True}), ("radio", {"power": 5}),
                           ("radio", {"power": "x"}), ("radio", {"call": "N0 CALL"}), ("radio", {"call": "N0CALL\nId=1"}),
                           ("radio", {"call": "HELLO"}), ("radio", {"id": "123456"}), ("radio", {"id": "123456701"}),
                           ("radio", {"suffix": "00"}), ("radio", {"suffix": "100"}), ("radio", {"cwid": 7}), ("radio", {"limit": 600}),
                           ("other", {})):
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
        write(self.m.CONF_PATH, json.dumps({"radio": {"freq": "999", "cc": 4, "call": 7, "power": float("inf")}, "bm": [], "server": {"https": "no"}, "x": 1,
                                             "nets": [3, {"name": "TGIF", "address": "tgif.network:62031", "password": "word", "prefix": 5},
                                                      {"name": "tgif", "address": "x.example:1", "prefix": 6}, {"name": "ADN", "address": "x.example:1", "prefix": 5}],
                                             "favs": [{"num": "31665", "net": "TGIF"}, {"num": "x", "net": "TGIF"}, {"num": "1", "net": "gone"}, None],
                                             "tunes": [{"net": "TGIF", "tg": "31665", "at": 5}, {"tg": "1"}, 4, {"net": "TGIF", "tg": "1", "at": float("nan")}]}))
        s = self.m.load_settings()
        self.assertEqual([(n["name"], n["on"]) for n in s["nets"]], [("TGIF", True), ("DMR2YSF", False), ("DMR2NXDN", False), ("DMR2P25", False), ("DMR2DSTAR", False), ("DMR2M17", False)])
        self.assertEqual((s["favs"], s["tunes"]), ([{"label": "TG 31665", "num": "31665", "net": "TGIF"}], [{"net": "TGIF", "tg": "31665", "at": 5}]))
        self.assertEqual((s["radio"]["freq"], s["radio"]["cc"], s["radio"]["call"], s["radio"]["power"], s["server"]["https"]), ("438.800", 4, "", 0, True))

    def test_only_the_edit_tab_gets_the_password(self):
        self.fill()
        self.assertNotIn(json.dumps(WORD)[1:-1], json.dumps(self.m.status_view()))
        rows = self.m.settings_view()["nets"]
        self.assertEqual([(row["name"], row["rooms"] and row["rooms"]["mode"], row["ready"], row["on"], row["has_password"]) for row in rows[1:]],
                         [("TGIF", None, True, True, False), ("DMR2YSF", "YSF", False, True, True), ("DMR2NXDN", "NXDN", False, False, True), ("DMR2P25", "P25", False, False, True), ("DMR2DSTAR", "D-Star", False, False, True), ("DMR2M17", "M17", False, False, True)])
        self.assertEqual(rows[:1], [{"name": "BrandMeister", "address": "3104.master.brandmeister.network:62031", "url": "",
                                                           "has_password": True, "password": WORD, "prefix": 0, "on": True, "node": False, "level": 0, "help": HELPS_ON, "rooms": None, "ready": True}])

    def test_empty_password_keeps_the_saved_one_and_forget_drops_it(self):
        self.fill()
        self.net("BrandMeister", address="3103.master.brandmeister.network", password="")
        self.assertEqual(self.m.settings_now()["nets"][0]["password"], WORD)
        self.installed()
        self.m.write_hotspot_files(self.m.settings_now())
        code, said = self.net("BrandMeister", "forget")
        self.assertEqual(code, 200)
        self.assertIn("off until you add your BrandMeister hotspot password", said)
        self.assertIn(("disable", "--now", "mmdvmhost.service", "dmrgateway.service"), self.calls)
        self.assertEqual(sorted(os.listdir(self.m.CONFIG_DIR)), ["dmrgate.json"])
        self.assertNotIn(WORD, read(self.m.CONF_PATH))


    def test_the_first_version_s_password_is_taken_over(self):
        write(self.m.CONF_PATH, json.dumps({"radio": {"call": "N0CALL", "id": "1234567"}, "bm": {"server": "3103.master.brandmeister.network", "password": WORD}}))
        s = self.m.load_settings()
        self.assertEqual((s["nets"][0]["address"], s["nets"][0]["password"], len(s["nets"])), ("3103.master.brandmeister.network:62031", WORD, 6))
        self.assertEqual(self.m.settings_missing(s), [])


QUIET = "TGRewrite=1,1,2,1,16777215"


class Networks(Base):
    def rules(self):
        out = {}
        name = ""
        for line in self.m.gateway_ini(self.m.settings_now()).splitlines():
            key, _, value = line.partition("=")
            if key == "Name" and value != "dmr-gateway":
                name = value
                out[name] = []
            elif name and ("Rewrite" in key or "PassAll" in key):
                out[name].append(line)
        return out

    def test_one_network_without_a_prefix_and_the_others_with_their_own(self):
        self.two()
        self.assertEqual(self.rules(), {"BrandMeister": ["PassAllTG=2", "PassAllPC=2"], "TGIF": ["TGRewrite=2,5000001,2,1,999999"]})
        for more, words in (({"prefix": 0}, "BrandMeister already uses no prefix"), ({"prefix": 5}, "Prefix 5 is kept for TGIF"), ({"prefix": 7}, "Prefix 7 is kept for DMR2YSF"),
                            ({"prefix": 8, "password": ""}, "Type the hotspot password for ADN")):
            with self.assertRaisesRegex(self.m.SettingsError, words):
                self.net("ADN", **dict({"password": "word-of-adn"}, **more))
        with self.assertRaisesRegex(self.m.SettingsError, "tgif is already in the list"):
            self.net("tgif", was="", password="word", prefix=8)
        self.assertEqual(self.m.settings_view()["prefix"], 8)
        for prefix in (8, 4, 6, 3, 10, 11, 12, 13, 14, 2, 1, 9, 15):
            name = "Net%d" % prefix
            self.net(name, password="word", prefix=self.m.settings_view()["prefix"])
            self.assertEqual((self.prefixes()[name], self.rules()[name]), (prefix, ["TGRewrite=2,%d000001,2,1,999999" % prefix]))
        with self.assertRaisesRegex(self.m.SettingsError, "Every prefix is in use.*Prefix 5 is kept for TGIF and 7 is kept for DMR2YSF"):
            self.net("H", password="word")

    def three(self):
        self.two()
        self.net("TGIF 2", password="other-key", prefix=8)
        self.net("BM 2", was="", address="3102.master.brandmeister.network", password=WORD, prefix=9)
        self.calls.clear()

    def prefixes(self):
        return {net["name"]: net["prefix"] for net in self.m.load_settings()["nets"]}

    def test_the_same_server_has_one_prefix_and_one_sign_in(self):
        self.three()
        self.assertEqual(self.prefixes(), {"BrandMeister": 0, "TGIF": 5, "TGIF 2": 5, "BM 2": 0, "DMR2YSF": 7, "DMR2NXDN": 9, "DMR2P25": 1, "DMR2DSTAR": 2, "DMR2M17": 15})
        self.assertEqual(self.rules(), {"BrandMeister": ["PassAllTG=2", "PassAllPC=2"], "TGIF": ["TGRewrite=2,5000001,2,1,999999"]})
        self.assertEqual(self.m.settings_view()["prefix"], 8)
        self.installed()
        self.m.tune({"net": "TGIF 2", "tg": "9050"})
        text = read(self.m.CONFIG_DIR, "DMRGateway.ini")
        self.assertEqual(self.rules(), {"BrandMeister": [QUIET, "PassAllTG=2", "PassAllPC=2"], "TGIF": ["TGRewrite=2,9,2,9050,1", "TGRewrite=2,5000001,2,1,999999"]})
        self.assertEqual((text.count("Address=tgif.network"), 'Password="other-key"' in text, "key-of-tgif" in text), (1, True, False))
        self.m.tune({"net": "BM 2", "tg": "91"})
        text = read(self.m.CONFIG_DIR, "DMRGateway.ini")
        self.assertEqual((text.count("brandmeister.network"), text.count("Address=3102.master.brandmeister.network")), (1, 1))
        self.assertEqual(self.rules()["BrandMeister"], ["TGRewrite=2,9,2,91,1", "PassAllTG=2", "PassAllPC=2"])
        self.assertIn(QUIET, self.rules()["TGIF"])

    def test_a_new_prefix_goes_to_every_network_on_that_server(self):
        self.three()
        self.net("TGIF 2", prefix=8)
        self.assertEqual(self.prefixes(), {"BrandMeister": 0, "TGIF": 8, "TGIF 2": 8, "BM 2": 0, "DMR2YSF": 7, "DMR2NXDN": 9, "DMR2P25": 1, "DMR2DSTAR": 2, "DMR2M17": 15})
        with self.assertRaisesRegex(self.m.SettingsError, "BrandMeister already uses no prefix. Each server needs its own"):
            self.net("TGIF", prefix=0)
        self.net("TGIF 2", address="prime.example")
        self.assertEqual(self.prefixes(), {"BrandMeister": 0, "TGIF": 8, "TGIF 2": 5, "BM 2": 0, "DMR2YSF": 7, "DMR2NXDN": 9, "DMR2P25": 1, "DMR2DSTAR": 2, "DMR2M17": 15})
        self.net("TGIF 2", address="tgif.network:62031")
        self.assertEqual(self.prefixes()["TGIF 2"], 8)
        self.net("TGIF 2", address="tgif.network:62030")
        self.assertNotEqual(self.prefixes()["TGIF 2"], 8)

    def test_an_older_file_gets_matching_prefixes(self):
        nets = [{"name": name, "address": address, "password": "word", "prefix": prefix} for name, address, prefix in (
            ("BM Canada", "3104.master.brandmeister.network:62031", 4), ("TGIF", "tgif.network:62031", 5), ("BrandMeister", "3102.master.brandmeister.network:62031", 0),
            ("TGIF 2", "tgif.network:62031", 8), ("ADN", "adn.example:62031", 7))]
        write(self.m.CONF_PATH, json.dumps({"nets": nets, "favs": [{"num": "9050", "net": "TGIF 2", "label": "ECR"}]}))
        self.assertEqual(self.prefixes(), {"BM Canada": 0, "TGIF": 5, "BrandMeister": 0, "TGIF 2": 5, "ADN": 4, "DMR2YSF": 7, "DMR2NXDN": 9, "DMR2P25": 1, "DMR2DSTAR": 2, "DMR2M17": 15})
        self.assertIn("ADN was moved to prefix 4: prefix 7 is kept for DMR2YSF", self.m.log_view("page"))
        self.assertEqual(self.m.load_settings()["favs"][0]["net"], "TGIF 2")

    def test_every_prefix_and_twenty_networks_fit(self):
        self.fill()
        self.net("TGIF", password="word", prefix=5)
        for n, prefix in enumerate((1, 2, 3, 4, 6, 8, 9, 10, 11, 12, 13, 14, 15)):
            self.net("Net %d" % n, password="word", prefix=prefix)
        with self.assertRaisesRegex(self.m.SettingsError, "Every prefix is in use"):
            self.net("One more", password="word", prefix=0)
        for n in range(5):
            self.net("Copy %d" % n, was="", address="net%d.example" % (n % 6), password="word", prefix=0)
        self.assertEqual(self.prefixes()["Copy 3"], 4)
        with self.assertRaisesRegex(self.m.SettingsError, "holds 20 networks"):
            self.net("Copy 11", was="", address="net1.example", password="word")

    def test_a_server_counts_once_on_the_page(self):
        self.three()
        self.installed()
        self.m.save_favs({"favs": [{"num": "9050", "net": "TGIF", "label": "ECR"}, {"num": "31665", "net": "TGIF 2", "label": "Mothership"}]})
        self.m.tune({"net": "TGIF 2", "tg": "31665"})
        up = {name: {"active": "active"} for name in ("mmdvmhost.service", "dmrgateway.service")}
        self.m.WATCH.feed("dmrgateway.service", time.time(), "M: 2026-12-28 12:00:00.000 TGIF, Logged into the master successfully")
        s = self.m.settings_now()
        rows = {net["name"]: (net["state"], net["quiet"], net["shares"]) for net in self.m.net_states(self.m.look(s), up, self.m.WATCH.refresh(180))}
        self.assertEqual(rows, {"BrandMeister": ("wait", True, ""), "TGIF": ("ok", False, ""), "TGIF 2": ("ok", False, "TGIF"), "BM 2": ("wait", True, "BrandMeister"), "DMR2YSF": ("wait", False, ""), "DMR2NXDN": ("off", False, ""), "DMR2P25": ("off", False, ""), "DMR2DSTAR": ("off", False, ""), "DMR2M17": ("off", False, "")})
        self.assertEqual(self.m.place(self.m.look(s), "TG 5009050", time.time()), {"net": "TGIF 2", "tg": "9050", "name": "ECR"})
        self.assertEqual(self.m.place(self.m.look(s), "TG 91", time.time())["net"], "BrandMeister")
        self.m.tune({"net": "BM 2", "tg": "3100"})
        self.assertEqual(self.m.place(self.m.look(self.m.settings_now()), "TG 91", time.time())["net"], "BM 2")

    def test_a_direct_call_on_the_server_in_use_restarts_nothing(self):
        self.three()
        self.installed()
        self.m.tune({"net": "TGIF 2", "tg": "31665"})
        self.calls.clear()
        self.m.units_state = lambda: {"dmrgateway.service": {"active": "active"}}
        heard = []
        self.m.WATCH.refresh = lambda limit: {"now": None, "calls": list(heard)}
        heard.append({"way": "in", "to": "TG 5009050", "at": time.time() + 1})
        self.assertEqual((self.m.keep_net(), self.calls, self.m.open_net(self.m.settings_now())), (False, [], "TGIF 2"))
        heard.append({"way": "in", "to": "TG 91", "at": time.time() + 2})
        self.assertEqual((self.m.keep_net(), self.calls, self.m.open_net(self.m.settings_now())), (True, [("restart", "dmrgateway.service")], "BrandMeister"))

    def test_names_that_look_alike_stay_apart(self):
        self.fill()
        self.net("System X", password="word", prefix=1)
        self.net("SystemX", was="", address="other.example", password="word", prefix=2)
        self.net("\u00fcber, net", was="", password="word", prefix=3)
        self.assertEqual(list(self.rules()), ["BrandMeister", "SystemX", "SystemXx", "bernet"])

    def test_tune_from_the_page(self):
        self.two()
        self.assertEqual(self.m.tune({"net": "TGIF", "tg": "31665"})[0], 409)
        self.installed()
        self.assertEqual(self.m.tune({"net": "tgif", "tg": "031665"}), (200, "TG 31665 is picked. Press Start, or key up once on TG 9, to start it."))
        self.assertEqual(self.calls, [("restart", "dmrgateway.service")])
        self.assertIn("TGRewrite=2,9,2,31665,1", read(self.m.CONFIG_DIR, "DMRGateway.ini"))
        self.assertEqual(self.rules(), {"BrandMeister": [QUIET, "PassAllTG=2", "PassAllPC=2"], "TGIF": ["TGRewrite=2,9,2,31665,1", "TGRewrite=2,5000001,2,1,999999"]})
        self.assertEqual(self.m.tune({"net": "TGIF", "tg": "31665"})[0], 200)
        self.assertEqual(len(self.calls), 1)
        self.m.tune({"net": "BrandMeister", "tg": "9990#"})
        self.assertEqual(self.rules(), {"BrandMeister": ["TypeRewrite=2,9,2,9990,1", "SrcRewrite=2,9990,2,9,1", "PassAllTG=2", "PassAllPC=2"],
                                        "TGIF": [QUIET, "TGRewrite=2,5000001,2,1,999999"]})
        self.assertEqual(self.m.tune({"off": True}), (200, "This Pi is silent now. Press Start, or key up once on TG 9, to tell BrandMeister too."))
        self.assertEqual(self.rules(), {"BrandMeister": [QUIET, "TGRewrite=2,9,2,4000,1", "PassAllTG=2", "PassAllPC=2"], "TGIF": [QUIET, "TGRewrite=2,5000001,2,1,999999"]})
        self.assertEqual({c[0] for c in self.calls}, {"restart"})
        self.assertEqual({c[1:] for c in self.calls}, {("dmrgateway.service",)})
        self.assertEqual(self.m.load_settings()["tunes"][-1]["tg"], "4000")

    def test_the_handheld_s_number_for_a_talkgroup_is_understood(self):
        self.two()
        self.installed()
        self.assertEqual(self.m.tune({"net": "TGIF", "tg": "5009050"}),
                         (200, "TG 9050 is picked. 5009050 is its number on the handheld. Press Start, or key up once on TG 9, to start it."))
        self.assertEqual(self.rules()["TGIF"][0], "TGRewrite=2,9,2,9050,1")
        self.assertEqual(self.m.tune({"net": "TGIF", "tg": "509050"}),
                         (200, "TG 509050 is picked. If you meant TG 9050, type 9050. Press Start, or key up once on TG 9, to start it."))
        self.assertEqual(self.rules()["TGIF"][0], "TGRewrite=2,9,2,509050,1")
        for net, tg, picked in (("TGIF", "9050", "TG 9050"), ("TGIF", "505", "TG 505"), ("TGIF", "500000", "TG 500000"), ("TGIF", "5000000", "TG 5000000"), ("TGIF", "8009050", "TG 8009050"),
                                ("TGIF", "5050001#", "Private 5050001"), ("BrandMeister", "5009050", "TG 5009050"), ("BrandMeister", "509050", "TG 509050")):
            self.assertEqual(self.m.tune({"net": net, "tg": tg}), (200, picked + " is picked. Press Start, or key up once on TG 9, to start it."))
            self.assertEqual(self.m.tune_now(self.m.load_settings())["tg"], tg)

    def test_a_pick_on_a_two_digit_prefix(self):
        self.two()
        self.net("ADN", password="word", prefix=12)
        self.installed()
        said = " Press Start, or key up once on TG 9, to start it."
        for typed, tg, more in (("12009050", "9050", "12009050 is its number on the handheld."), ("1209050", "1209050", "If you meant TG 9050, type 9050."), ("1209", "1209", ""), ("12000000", "12000000", ""), ("9050", "9050", "")):
            self.assertEqual(self.m.tune({"net": "ADN", "tg": typed}), (200, "TG %s is picked.%s%s" % (tg, more and " " + more, said)))
            self.assertEqual(self.rules()["ADN"], ["TGRewrite=2,9,2,%s,1" % tg, "TGRewrite=2,12000001,2,1,999999"])
        at = lambda to: [self.m.place(self.m.look(self.m.settings_now()), to, time.time())[key] for key in ("net", "tg")]
        self.assertEqual((at("TG 12031665"), at("TG 2031665"), at("TG 9")), (["ADN", "31665"], ["BrandMeister", "2031665"], ["ADN", "9050"]))

    def test_a_typed_favorite_gets_the_talkgroup_s_own_number(self):
        self.two()
        self.m.settings_now()["favs"] = [{"label": "Old", "num": "5000777", "net": "TGIF"}]
        ecr = {"num": "5009050", "net": "tgif", "label": "ECR"}
        rows = [dict(fav) for fav in self.m.settings_now()["favs"]]
        self.assertEqual(self.m.save_favs({"favs": rows + [ecr]}), (200, "Saved as TG 9050. 5009050 is its number on the handheld."))
        kept = [{"label": "Old", "num": "5000777", "net": "TGIF"}, {"label": "ECR", "num": "9050", "net": "TGIF"}]
        self.assertEqual(self.m.load_settings()["favs"], kept)
        self.assertEqual(self.m.save_favs({"favs": kept[::-1]}), (200, "Saved."))
        with self.assertRaisesRegex(self.m.SettingsError, "TG 9050 on TGIF is already a favorite"):
            self.m.save_favs({"favs": kept + [ecr]})
        self.assertEqual(self.m.save_favs({"favs": [{"num": "509050", "net": "TGIF"}, {"num": "5009050", "net": "BrandMeister"}]}),
                         (200, "Saved as TG 509050. If you meant TG 9050, type 9050."))
        self.assertEqual([(fav["num"], fav["label"]) for fav in self.m.load_settings()["favs"]], [("5009050", "TG 5009050"), ("509050", "TG 509050")])
        self.assertEqual(self.m.save_favs({"favs": [{"num": "5009050", "net": "TGIF"}, {"num": "5031665", "net": "TGIF"}]}),
                         (200, "Saved as TG 9050. 5009050 is its number on the handheld. Saved as TG 31665. 5031665 is its number on the handheld."))

    def follow(self, calls=(), now=None, active="active"):
        self.m.WATCH.refresh = lambda limit: {"now": now, "calls": [{"way": way, "from": "1234567", "to": to, "at": at, "secs": 2.0, "loss": None} for way, to, at in calls]}
        self.m.units_state = lambda: {"dmrgateway.service": {"active": active}}
        self.calls.clear()
        return self.m.keep_net()

    def test_the_network_keyed_up_on_last_is_the_one_in_use(self):
        self.two()
        self.installed()
        self.m.write_hotspot_files(self.m.settings_now())
        self.assertEqual((self.m.open_net(self.m.settings_now()), self.follow(), self.calls), ("", False, []))
        self.m.tune({"net": "TGIF", "tg": "9050"})
        self.m.settings_now()["tunes"][-1]["at"] -= 100
        at = self.m.settings_now()["tunes"][-1]["at"]
        self.assertEqual(self.m.open_net(self.m.settings_now()), "TGIF")
        for calls, now in (((("in", "TG 91", at - 5),), None), ((("out", "TG 91", at + 5),), None), ((("in", "TG 9", at + 5),), None),
                           ((("in", "TG 5000777", at + 5),), None), ((("in", "", at + 5),), None), ((("in", "9990", at + 5),), None), ((("in", "TG 91", at + 5),), {"way": "in"})):
            with self.subTest(calls=calls, now=now):
                self.assertEqual((self.follow(calls, now), self.calls), (False, []))
        dialed = (("in", "TG 9", at + 5), ("in", "TG 91", at + 9))
        self.assertTrue(self.follow(dialed, {"way": "out", "to": "TG 9", "at": at + 12}))
        self.assertEqual(self.calls, [("restart", "dmrgateway.service")])
        self.assertEqual(self.rules(), {"BrandMeister": ["PassAllTG=2", "PassAllPC=2"], "TGIF": [QUIET, "TGRewrite=2,9,2,9050,1", "TGRewrite=2,5000001,2,1,999999"]})
        self.assertEqual((self.follow(dialed), self.calls), (False, []))
        self.assertEqual(self.m.load_settings()["open"], "BrandMeister")
        self.assertTrue(self.follow((*dialed, ("in", "TG 9", at + 20))))
        self.assertEqual(self.m.open_net(self.m.settings_now()), "TGIF")
        self.assertTrue(self.follow(dialed))
        self.m.tune({"net": "TGIF", "tg": "9050"})
        self.assertEqual((self.follow(dialed), self.m.open_net(self.m.settings_now())), (False, "TGIF"))

    def test_a_restart_waits_for_the_call_it_would_cut(self):
        self.two()
        self.installed()
        self.m.write_hotspot_files(self.m.settings_now())
        at = time.time()
        dialed = (("in", "TG 91", at + 5),)
        for to in ("TG 91", "1234567"):
            self.assertEqual((self.follow(dialed, {"way": "out", "to": to, "at": at + 9}), self.calls), (False, []), to)
            self.assertEqual(self.m.open_net(self.m.settings_now()), "BrandMeister")
        looks = [None, {"way": "in", "to": "TG 91", "at": at + 12}]
        self.follow(dialed, {"way": "in", "to": "TG 91", "at": at + 11})
        self.m.WATCH.refresh = lambda limit: {"now": looks.pop(0), "calls": []}
        self.assertEqual((self.m.keep_net(), self.calls, looks), (False, [], []))
        self.assertTrue(self.follow(dialed, {"way": "out", "to": "TG 5009050", "at": at + 20}))
        self.assertEqual(self.calls, [("restart", "dmrgateway.service")])
        self.assertEqual((self.follow(dialed), self.calls), (False, []))

    def test_a_pick_made_while_the_log_is_read_stays(self):
        self.two()
        self.installed()
        self.m.tune({"net": "BrandMeister", "tg": "91"})
        self.m.tune({"net": "TGIF", "tg": "9050"})
        self.m.settings_now()["tunes"][-1]["at"] -= 100
        at = self.m.settings_now()["tunes"][-1]["at"]
        self.m.units_state = lambda: {"dmrgateway.service": {"active": "active"}}

        def slow(limit):
            if not picked:
                picked.append(self.m.tune({"net": "TGIF", "tg": "31665"}))
                self.calls.clear()
            return {"now": None, "calls": [{"way": "in", "to": "TG 91", "at": at + 5}]}
        picked = []
        self.m.WATCH.refresh = slow
        self.assertEqual((self.m.keep_net(), self.calls, self.m.open_net(self.m.settings_now())), (False, [], "TGIF"))

    def test_one_program_never_gets_the_others_file(self):
        self.two()
        self.installed()
        self.m.tune({"net": "TGIF", "tg": "9050"})
        self.m.write_host_file(self.m.settings_now())
        net, host = self.path("etc", "DMRGateway.ini"), self.path("etc", "MMDVM-Host.ini")
        for unit, mine, other in (("mmdvmhost.service", host, net), ("dmrgateway.service", net, host)):
            write(net, "old")
            write(host, "old")
            self.assertEqual(self.m.service_action(unit, "restart")[0], 200)
            self.assertEqual((read(mine) == "old", read(other)), (False, "old"), unit)
        write(net, "old")
        self.plug_in()
        self.assertTrue(self.m.keep_port())
        self.assertEqual(read(net), "old")
        self.assertTrue(self.follow())
        self.assertIn(QUIET, read(net))

    def test_an_update_brings_the_running_gateway_to_the_new_rules(self):
        self.two()
        self.installed()
        self.m.tune({"net": "TGIF", "tg": "9050"})
        path = self.path("etc", "DMRGateway.ini")
        new = read(path)
        write(path, new.replace(QUIET + "\n", ""))
        self.assertEqual((self.follow(active="inactive"), self.calls), (False, []))
        for active in ("active", "activating"):
            write(path, new.replace(QUIET + "\n", ""))
            self.assertTrue(self.follow(active=active))
            self.assertEqual((read(path), self.calls), (new, [("restart", "dmrgateway.service")]))
        os.remove(path)
        self.assertEqual((self.follow(), self.calls, os.path.exists(path)), (False, [], False))

    def test_one_network_is_never_quiet_and_never_followed(self):
        self.fill()
        self.installed()
        self.m.tune({"net": "BrandMeister", "tg": "91"})
        self.m.WATCH.refresh = unittest.mock.Mock(side_effect=AssertionError("read"))
        self.assertFalse(self.m.keep_net())
        self.assertNotIn(QUIET, self.m.gateway_ini(self.m.settings_now()))

    def test_the_network_in_use_keeps_its_new_name_and_falls_back_when_it_goes(self):
        self.two()
        self.installed()
        self.m.tune({"net": "TGIF", "tg": "9050"})
        self.net("Mothership", was="TGIF", password="")
        self.assertEqual(self.m.settings_now()["open"], "Mothership")
        self.assertIn(QUIET, self.rules()["BrandMeister"])
        self.net("FreeDMR", was="", address="freedmr.example", password="word", prefix=6)
        self.m.change_settings(lambda new: new.update(open="FreeDMR"))
        self.net("FreeDMR", "remove")
        self.assertEqual(self.m.open_net(self.m.settings_now()), "Mothership")
        self.net("Mothership", on=False)
        self.assertEqual(self.rules(), {"BrandMeister": ["PassAllTG=2", "PassAllPC=2"]})
        self.assertEqual(self.m.open_net(self.m.settings_now()), "")

    def test_bad_picks_are_refused(self):
        self.two()
        self.installed()
        self.net("TGIF", on=False)
        self.calls.clear()
        for body in ({}, {"net": "TGIF", "tg": "1"}, {"net": "x", "tg": "1"}, {"net": "BrandMeister", "tg": "0"}, {"net": "BrandMeister", "tg": "16777216"},
                     {"net": "BrandMeister", "tg": "91\nEnabled=0"}, {"net": "BrandMeister", "tg": "9#0"}, {"net": "BrandMeister", "tg": True}):
            with self.subTest(body=body):
                with self.assertRaises(self.m.SettingsError):
                    self.m.tune(body)
        self.assertEqual((self.calls, self.m.settings_now()["tunes"]), ([], []))

    def test_many_picks_keep_a_short_list(self):
        self.fill()
        self.installed()
        for n in range(self.m.TUNES_KEPT + 5):
            self.m.tune({"net": "BrandMeister", "tg": n + 1})
        self.assertEqual(len(self.m.settings_now()["tunes"]), self.m.TUNES_KEPT)

    def test_only_the_network_program_restarts_and_only_when_it_has_to(self):
        self.two()
        self.installed()
        self.m.write_hotspot_files(self.m.settings_now())
        self.assertEqual(self.net("TGIF"), (200, "Saved."))
        self.m.save_favs({"favs": [{"num": "31665", "net": "TGIF", "label": "Mothership"}]})
        self.assertEqual(self.calls, [])
        self.net("TGIF", on=False)
        self.assertEqual(self.calls, [("restart", "dmrgateway.service")])
        self.assertEqual(list(self.rules()), ["BrandMeister"])
        self.calls.clear()
        self.m.save_settings({"radio": {"cc": 5}})
        self.assertEqual(self.calls, [("enable", "dmrgateway.service", "mmdvmhost.service"), ("restart", "dmrgateway.service", "mmdvmhost.service")])

    def test_the_last_usable_network_stops_the_hotspot(self):
        self.two()
        self.installed()
        self.net("BrandMeister", "remove")
        self.assertEqual(self.calls, [("restart", "dmrgateway.service")])
        self.calls.clear()
        code, said = self.net("TGIF", on=False)
        self.assertEqual((code, said), (200, "Saved. The hotspot is off until you add a DMR network that is turned on."))
        self.assertEqual(self.calls, [("disable", "--now", "mmdvmhost.service", "dmrgateway.service")])
        self.calls.clear()
        self.assertEqual(self.net("TGIF", on=True), (200, "Saved. The hotspot is restarting."))
        self.assertEqual(self.calls[-1], ("restart", "dmrgateway.service", "mmdvmhost.service"))

    def test_a_new_name_and_a_removal_reach_the_favorites(self):
        self.two()
        self.installed()
        self.m.save_favs({"favs": self.m.settings_now()["favs"] + [{"num": "31665", "net": "TGIF"}]})
        self.m.tune({"net": "TGIF", "tg": "31665"})
        self.net("TGIF prime", was="TGIF")
        s = self.m.settings_now()
        self.assertEqual((s["favs"][-1]["net"], self.m.tune_now(s)["net"]), ("TGIF prime", "TGIF prime"))
        self.net("TGIF prime", "remove")
        s = self.m.settings_now()
        self.assertEqual(({f["net"] for f in s["favs"]}, self.m.tune_now(s)["tg"]), ({"BrandMeister"}, ""))
        with self.assertRaisesRegex(self.m.SettingsError, "not in the list any more"):
            self.m.save_net({"action": "remove", "was": "TGIF prime"})
        with self.assertRaises(self.m.SettingsError):
            self.m.save_net({"action": "zap", "was": "BrandMeister"})

    def test_favorites(self):
        self.two()
        rows = [{"num": "0091", "net": "brandmeister", "label": "World|wide"}, {"num": "9990#", "net": "BrandMeister"}, {"num": "91", "net": "TGIF", "label": ""}]
        self.assertEqual(self.m.save_favs({"favs": rows}), (200, "Saved."))
        self.assertEqual(self.m.load_settings()["favs"], [{"label": "World/wide", "num": "91", "net": "BrandMeister"},
                                                          {"label": "Private 9990", "num": "9990#", "net": "BrandMeister"}, {"label": "TG 91", "num": "91", "net": "TGIF"}])
        for bad in (None, [{"num": "91", "net": "x"}], [{"num": "", "net": "TGIF"}], ["x"], [rows[0], rows[0]],
                    [{"num": n + 1, "net": "TGIF"} for n in range(self.m.FAV_MAX + 1)]):
            with self.assertRaises(self.m.SettingsError):
                self.m.save_favs({"favs": bad})
        self.assertEqual(len(self.m.settings_now()["favs"]), 3)
        self.assertEqual(self.m.FAV_MAX, 120)
        full = [{"num": n + 1, "net": ("BrandMeister", "TGIF")[n % 2], "label": "x" * 60} for n in range(120)]
        self.assertLess(len(json.dumps({"favs": full})), self.m.MAX_JSON_BYTES)
        self.assertEqual(self.m.save_favs({"favs": full}), (200, "Saved."))
        self.assertEqual(len(self.m.load_settings()["favs"]), 120)
        with self.assertRaisesRegex(self.m.SettingsError, "120 favorites"):
            self.m.save_favs({"favs": full + [{"num": 500, "net": "TGIF"}]})
        self.m.save_favs({"favs": [{"num": n, "net": net} for n, net in ((7, "TGIF"), (91, "BrandMeister"), (5, "TGIF"), (3100, "BrandMeister"))]})
        self.assertEqual([(fav["net"], fav["num"]) for fav in self.m.load_settings()["favs"]],
                         [("BrandMeister", "91"), ("BrandMeister", "3100"), ("TGIF", "7"), ("TGIF", "5")])
        self.m.load_conf({"text": "[DMR_SERVERS]\nBrandMeister|x|3102.master.brandmeister.network:62031|\n[DMR_BRANDMEISTER]\nTexas|3148\n"})
        self.assertEqual([fav["num"] for fav in self.m.load_settings()["favs"]], ["91", "3100", "3148", "7", "5"])
        self.m.save_favs({"favs": []})
        self.assertEqual(self.m.load_settings()["favs"], [])

    def test_the_file_of_a_node(self):
        self.m.save_settings({"radio": GOOD_RADIO})
        text = "\n".join(("[CONFIG]", "callsign=N0CALL", "[DMR_SERVERS]", "BM USA|node-word|3102.master.brandmeister.network:62031|https://brandmeister.network",
                          "TGIF|tgif-word|tgif.network:62031|", "System X|passw0rd|sysx.example.com:62031|", "ORM|passw0rd|orm.example.com:62031|",
                          "[ASL]", "Hub|2000", "[STFU]", "Texas|3148", "[DMR_BM_USA]", "USA again|3100", "[DMR_TGIF]", "Mothership|31665|rx=3",
                          "[DMR_SYSTEM_X]", "Odd one|notanumber", "Test|7", "[YSF]", "America|1.example.com:42000", ""))
        said = self.m.load_conf({"text": text})
        self.assertEqual(said, (200, "Added 3 favorites and 1 network. 1 was already here. Left out 2 for other modes. 1 line could not be used. The log says why."))
        s = self.m.load_settings()
        self.assertEqual([(n["name"], n["address"], n["password"], n["prefix"], n["on"]) for n in s["nets"]],
                         [("BrandMeister", "3102.master.brandmeister.network:62031", "node-word", 0, True), ("TGIF", "tgif.network:62031", "tgif-word", 5, True),
                          ("System X", "sysx.example.com:62031", "passw0rd", 8, True), ("DMR2YSF", "127.0.0.1:62053", "not-needed", 7, True), ("DMR2NXDN", "127.0.0.1:62058", "not-needed", 9, False), ("DMR2P25", "127.0.0.1:62063", "not-needed", 1, False), ("DMR2DSTAR", "127.0.0.1:62073", "not-needed", 2, False), ("DMR2M17", "127.0.0.1:62068", "not-needed", 15, False)])
        self.assertEqual([(f["label"], f["num"], f["net"]) for f in s["favs"][4:]],
                         [("Texas", "3148", "BrandMeister"), ("Mothership", "31665", "TGIF"), ("Test", "7", "System X")])
        self.net("BrandMeister", password=WORD)
        self.assertIn("Added 0 favorites and 0 networks. 4 were already here.", self.m.load_conf({"text": text})[1])
        self.assertEqual(self.m.settings_now()["nets"][0]["password"], WORD)
        for bad in (None, "", 5, "hello", "[ASL]\nHub|2000\n"):
            with self.assertRaises(self.m.SettingsError):
                self.m.load_conf({"text": bad})


NODE_CONF = """# asl_dvs.conf
[CONFIG]
callsign=N0CALL
[ASL]
Hub|2000
[STFU]
Texas|3148
[DMR_SERVERS]
BM USA|node-word|3102.master.brandmeister.network:62031|https://brandmeister.network
TGIF|tgif-word|tgif.network:62031|
DMR+|passw0rd|87.98.234.22:62030|
AmComm|passw0rd|amcomm.example.com:62031|
[DMR_BM_USA]
USA again|3100
[DMR_TGIF]
Mothership|31665
[DMR_DMRPLUS]
blank|000000
"""


class NewInstall(Base):
    def test_it_starts_with_its_networks_and_nothing_on_the_air(self):
        s = self.m.load_settings()
        self.assertEqual([(net["name"], net["address"], net["password"], net["prefix"], net["on"]) for net in s["nets"]],
                         [("BrandMeister", "3104.master.brandmeister.network:62031", "", 0, True), ("TGIF", "tgif.network:62031", "", 5, True),
                          ("DMR2YSF", "127.0.0.1:62053", "not-needed", 7, True), ("DMR2NXDN", "127.0.0.1:62058", "not-needed", 9, False), ("DMR2P25", "127.0.0.1:62063", "not-needed", 1, False), ("DMR2DSTAR", "127.0.0.1:62073", "not-needed", 2, False), ("DMR2M17", "127.0.0.1:62068", "not-needed", 15, False)])
        self.assertEqual(self.m.settings_missing(s), ["your call sign", "your DMR ID", "your BrandMeister hotspot password"])
        self.installed()
        self.assertEqual(self.m.save_settings({"radio": GOOD_RADIO})[0], 200)
        self.assertNotIn("restart", [call[0] for call in self.calls])
        self.net("TGIF", password="key-of-tgif")
        self.assertEqual(self.m.settings_missing(self.m.settings_now()), [])
        self.assertEqual(self.calls[-1], ("restart", "dmrgateway.service", "mmdvmhost.service"))
        for key in self.m.YSF.keys:
            write(self.m.program_path(key), "x", 0o755)
        for name, text in self.m.bridge_units(self.m.YSF).items():
            write(self.path("units", name), text)
        self.calls.clear()
        self.net("BrandMeister", password=WORD)
        self.assertEqual({name for call in self.calls if call[0] == "restart" for name in call[1:]} & set(self.m.YSF.units), set(self.m.YSF.units))

    def test_a_node_that_is_set_up_keeps_its_own_list(self):
        write(self.m.CONF_PATH, json.dumps({"radio": GOOD_RADIO, "nets": [{"name": "BrandMeister", "address": "3102.master.brandmeister.network:62031", "password": WORD, "prefix": 0}]}))
        self.assertEqual([(net["name"], net["on"]) for net in self.m.load_settings()["nets"]], [("BrandMeister", True), ("DMR2YSF", False), ("DMR2NXDN", False), ("DMR2P25", False), ("DMR2DSTAR", False), ("DMR2M17", False)])

    def test_a_removed_network_stays_away(self):
        self.net("TGIF", "remove")
        self.assertEqual([net["name"] for net in self.m.load_settings()["nets"]], ["BrandMeister", "DMR2YSF", "DMR2NXDN", "DMR2P25", "DMR2DSTAR", "DMR2M17"])


class NodeController(Base):
    def conf(self, *swaps):
        text = NODE_CONF
        for old, new in swaps:
            self.assertIn(old, text)
            text = text.replace(old, new)
        write(self.path("asl_dvs.conf"), text)

    def nets(self):
        nets = self.m.load_settings()["nets"]
        self.assertEqual([nets.pop() for _ in self.m.BRIDGES], self.bridges(True)[::-1])
        return [(n["name"], n["address"], n["password"], n["prefix"], n["on"], n["node"]) for n in nets]

    def test_without_node_controller_nothing_changes(self):
        self.assertFalse(self.m.node_sync())
        self.assertFalse(os.path.exists(self.m.CONF_PATH))
        self.assertFalse(self.m.settings_view()["node"])
        with self.assertRaisesRegex(self.m.SettingsError, "not on this Pi"):
            self.m.load_conf({"node": True})

    def test_its_networks_are_taken_over(self):
        self.conf()
        self.assertTrue(self.m.node_sync())
        self.assertEqual(self.nets(), [
            ("BrandMeister", "3102.master.brandmeister.network:62031", "node-word", 0, True, "BM USA"),
            ("TGIF", "tgif.network:62031", "tgif-word", 5, True, "TGIF"),
            ("DMR+", "87.98.234.22:62030", "passw0rd", 8, False, "DMR+")])
        self.assertTrue(self.m.settings_view()["node"])
        self.assertEqual([n["node"] for n in self.m.settings_view()["nets"]], [True, True, True] + [False] * 5)
        self.assertNotIn("tgif-word", json.dumps(self.m.status_view()))
        self.assertEqual(len(self.m.settings_now()["favs"]), 4)
        self.assertFalse(self.m.node_sync())
        self.assertFalse(self.m.node_sync(force=True))

    def test_a_tgif_network_with_another_name_fills_the_empty_one(self):
        self.conf(("TGIF|tgif-word", "ECR|tgif-word"), ("[DMR_TGIF]", "[DMR_ECR]"))
        self.m.node_sync()
        self.assertEqual(self.nets()[1], ("TGIF", "tgif.network:62031", "tgif-word", 5, True, "ECR"))
        self.assertEqual(len(self.nets()), 3)
        self.m.load_conf({"node": True})
        self.assertEqual([(f["num"], f["net"]) for f in self.m.load_settings()["favs"][4:]], [("3148", "BrandMeister"), ("31665", "TGIF")])
        self.assertFalse(self.m.node_sync(force=True))

    def test_a_change_there_is_followed(self):
        self.conf()
        self.m.node_sync()
        self.net("TGIF", prefix=6)
        self.net("DMR+", on=True)
        self.conf(("tgif-word|tgif.network", "new-word|prime.tgif.network"), ("DMR+|passw0rd|87.98.234.22:62030|\n", ""))
        self.assertTrue(self.m.node_sync())
        self.assertEqual(self.nets()[1:], [("TGIF", "prime.tgif.network:62031", "new-word", 6, True, "TGIF"),
                                           ("DMR+", "87.98.234.22:62030", "passw0rd", 8, True, "DMR+")])

    def test_your_own_networks_and_changes_win(self):
        self.net("TGIF", password="my-own-word")
        self.conf()
        self.m.node_sync()
        self.assertEqual(self.nets()[1], ("TGIF", "tgif.network:62031", "my-own-word", 5, True, ""))
        self.net("BrandMeister", password=WORD)
        self.conf(("node-word", "other-word"))
        self.m.node_sync()
        self.assertEqual(self.nets()[0][2::3], (WORD, ""))

    def test_forgotten_and_removed_networks_stay_away(self):
        self.conf()
        self.m.node_sync()
        self.net("BrandMeister", "forget")
        self.net("TGIF", "remove")
        self.conf(("Hub", "Hub 2"))
        self.assertFalse(self.m.node_sync())
        self.assertEqual([row[0::2] for row in self.nets()], [("BrandMeister", "", True), ("DMR+", "passw0rd", False)])
        self.assertEqual(self.m.load_settings()["node_skip"], ["BM USA", "TGIF"])

    def test_a_new_name_keeps_following(self):
        self.conf()
        self.m.node_sync()
        self.net("My TGIF", was="TGIF")
        self.conf(("tgif-word", "new-word"))
        self.m.node_sync()
        self.assertEqual([row[0::2] for row in self.nets()][1:], [("My TGIF", "new-word", True), ("DMR+", "passw0rd", False)])

    def test_two_brandmeister_networks_are_one(self):
        self.conf(("TGIF|tgif-word", "BM UK|uk-word|2341.master.brandmeister.network:62031|\nTGIF|tgif-word"))
        self.m.node_sync()
        self.assertEqual([row[:4] + row[5:] for row in self.nets() if row[0].startswith("B")], [
            ("BrandMeister", "3102.master.brandmeister.network:62031", "node-word", 0, "BM USA")])
        self.assertFalse(self.m.node_sync(force=True))

    TWO = (("TGIF|tgif-word|tgif.network:62031|\n", "BM UK|uk-word|2341.master.brandmeister.network:62031|\nTGIF|tgif-word|tgif.network:62031|\nTGIF 2|word-2|tgif.network:62031|\n"),
           ("[DMR_DMRPLUS]", "[DMR_TGIF_2]\nECR|9050\nMothership again|31665\n[DMR_BM_UK]\nUK calling|235\n[DMR_DMRPLUS]"))

    def test_a_second_network_on_a_server_is_not_added(self):
        self.net("BrandMeister", password=WORD)
        self.conf(*self.TWO)
        self.m.node_sync()
        self.assertEqual([(row[0], row[2], row[3], row[4]) for row in self.nets()], [("BrandMeister", WORD, 0, True), ("TGIF", "tgif-word", 5, True), ("DMR+", "passw0rd", 8, False)])
        self.assertFalse(self.m.node_sync(force=True))
        self.assertEqual(self.m.load_conf({"node": True}), (200, "Added 4 favorites and 0 networks. BM UK is the same network as BrandMeister, so its talkgroups are under BrandMeister. "
                                                                 "TGIF 2 is the same network as TGIF, so its talkgroups are under TGIF. 1 was already here. 1 was listed twice. Left out 1 for other modes."))
        self.assertEqual([(f["label"], f["num"], f["net"]) for f in self.m.load_settings()["favs"][4:]],
                         [("Texas", "3148", "BrandMeister"), ("UK calling", "235", "BrandMeister"), ("Mothership", "31665", "TGIF"), ("ECR", "9050", "TGIF")])
        self.assertEqual(len(self.nets()), 3)
        write(self.path("asl_dvs.conf"), read(self.path("asl_dvs.conf")).replace("tgif.network", "prime.tgif.network"))
        self.assertTrue(self.m.node_sync(force=True))
        self.assertEqual([row[:4] for row in self.nets() if row[0].startswith("TGIF")], [("TGIF", "prime.tgif.network:62031", "tgif-word", 5)])
        self.assertFalse(self.m.node_sync(force=True))

    def test_the_first_is_on_when_only_the_second_has_talkgroups(self):
        self.net("TGIF", "remove")
        self.conf(*self.TWO, ("[DMR_TGIF]\nMothership|31665\n", ""))
        self.m.load_conf({"node": True})
        self.assertEqual([row for row in self.nets() if row[0].startswith("TGIF")], [("TGIF", "tgif.network:62031", "tgif-word", 5, True, "TGIF")])
        self.assertEqual([f["num"] for f in self.m.load_settings()["favs"] if f["net"] == "TGIF"], ["9050", "31665"])

    def test_a_removed_or_forgotten_network_does_not_return_as_its_twin(self):
        self.conf(*self.TWO)
        self.m.node_sync()
        self.net("TGIF", "remove")
        self.net("BrandMeister", "forget")
        self.assertFalse(self.m.node_sync(force=True))
        self.assertEqual([row[0::2] for row in self.nets()], [("BrandMeister", "", True), ("DMR+", "passw0rd", False)])

    def test_a_network_renamed_there_keeps_following(self):
        self.conf(*self.TWO)
        self.m.node_sync()
        self.conf(*self.TWO, ("TGIF|tgif-word", "TGIF Main|newer-word"), ("[DMR_TGIF]", "[DMR_TGIF_MAIN]"))
        self.assertTrue(self.m.node_sync())
        self.assertEqual([row for row in self.nets() if row[0].startswith("TGIF")], [("TGIF", "tgif.network:62031", "newer-word", 5, True, "TGIF Main")])
        self.assertFalse(self.m.node_sync(force=True))

    def older_cards(self, **more):
        nets = [{"name": "BrandMeister", "address": "3102.master.brandmeister.network:62031", "password": WORD, "prefix": 0},
                {"name": "TGIF", "address": "tgif.network:62031", "password": "", "prefix": 5, "on": False},
                {"name": "System X", "address": "sysx.example.com:62031", "password": "passw0rd", "prefix": 8},
                {"name": "TGIF 2", "address": "tgif.network:62031", "password": "word-2", "prefix": 5, "node": "TGIF 2"},
                {"name": "System Y", "address": "sysx.example.com:62031", "password": "passw0rd", "prefix": 8}, self.bridges(True)[0]]
        favs = [("Mothership", "31665", "TGIF"), ("One", "101", "TGIF"), ("Mine", "31665", "TGIF 2"), ("ECR", "9050", "TGIF 2"), ("Y", "7", "System Y")]
        write(self.m.CONF_PATH, json.dumps(dict({"radio": GOOD_RADIO, "nets": nets, "favs": [dict(zip(("label", "num", "net"), row)) for row in favs],
                                                 "tunes": [{"net": "TGIF 2", "tg": "9050", "at": 5}], "open": "TGIF 2"}, **more)))
        self.m._SETTINGS["now"] = None

    def test_an_import_joins_the_cards_that_are_here(self):
        self.older_cards()
        text = "[DMR_SERVERS]\nTGIF|tgif-word|tgif.network:62031|\nTGIF 2|word-2|tgif.network:62031|\n[DMR_TGIF_2]\nLast|3\n[DMR_TGIF]\nNext|2\nOne|101\n"
        said = self.m.load_conf({"text": text})[1]
        self.assertEqual(said, "Added 2 favorites and 0 networks. TGIF 2 is the same network as TGIF, so its talkgroups are under TGIF. 1 was already here.")
        s = self.m.load_settings()
        self.assertEqual([(n["name"], n["password"], n["prefix"], n["on"], n["node"]) for n in s["nets"] if not self.m.bridge_of(n)],
                         [("BrandMeister", WORD, 0, True, ""), ("TGIF", "word-2", 5, True, "TGIF 2"), ("System X", "passw0rd", 8, True, ""), ("System Y", "passw0rd", 8, True, "")])
        self.assertEqual([(f["label"], f["num"], f["net"]) for f in s["favs"]],
                         [("Mothership", "31665", "TGIF"), ("One", "101", "TGIF"), ("ECR", "9050", "TGIF"), ("Next", "2", "TGIF"), ("Last", "3", "TGIF"), ("Y", "7", "System Y")])
        self.assertEqual((s["open"], s["tunes"]), ("TGIF", [{"net": "TGIF", "tg": "9050", "at": 5}]))
        self.assertEqual((self.m.look(s).tune["tg"], self.m.open_net(s)), ("9050", "TGIF"))
        self.assertEqual(self.m.load_conf({"text": text})[1], "Added 0 favorites and 0 networks. TGIF 2 is the same network as TGIF, so its talkgroups are under TGIF. 3 were already here.")
        self.conf(*self.TWO)
        self.m.node_sync()
        self.assertEqual([row[0] for row in self.nets()], ["BrandMeister", "TGIF", "System X", "System Y", "DMR+"])

    def test_following_alone_removes_no_card(self):
        self.older_cards()
        self.conf(*self.TWO)
        self.assertTrue(self.m.node_sync())
        self.assertEqual([(row[0], row[2], row[5]) for row in self.nets() if row[0].startswith("TGIF")], [("TGIF", "tgif-word", "TGIF"), ("TGIF 2", "word-2", "TGIF 2")])

    def test_a_file_without_talkgroups_joins_nothing(self):
        self.older_cards()
        with self.assertRaisesRegex(self.m.SettingsError, "no DMR favorites"):
            self.m.load_conf({"text": "[DMR_SERVERS]\nTGIF|tgif-word|tgif.network:62031|\n"})
        self.assertEqual(len([n for n in self.m.settings_now()["nets"] if n["name"].startswith("TGIF")]), 2)

    def test_a_full_list_says_what_did_not_fit(self):
        self.older_cards(favs=[{"label": "x", "num": str(n), "net": ("TGIF", "TGIF 2")[n > 60]} for n in range(1, 120)])
        text = "[DMR_SERVERS]\nTGIF|tgif-word|tgif.network:62031|\n[DMR_TGIF]\nA|200\nB|201\nC|202\nD|5\n"
        self.assertEqual(self.m.load_conf({"text": text})[1], "Added 1 favorite and 0 networks. TGIF 2 is the same network as TGIF, so its talkgroups are under TGIF. 1 was already here. "
                                                              "Left out 2: the list holds 120 favorites.")

    def test_its_talkgroups_are_copied_on_request(self):
        self.conf()
        self.m.node_sync()
        self.net("TGIF", "remove")
        self.assertEqual(self.m.load_conf({"node": True}), (200, "Added 2 favorites and 1 network. 1 was already here. Left out 1 for other modes."))
        self.assertEqual([(f["label"], f["num"], f["net"]) for f in self.m.load_settings()["favs"][4:]],
                         [("Texas", "3148", "BrandMeister"), ("Mothership", "31665", "TGIF")])
        self.assertEqual([row[5] for row in self.nets()], ["BM USA", "DMR+", "TGIF"])
        self.assertEqual(self.m.load_settings()["node_skip"], [])

    def test_only_a_change_that_matters_restarts_the_networks(self):
        self.fill()
        self.installed()
        self.m.write_hotspot_files(self.m.settings_now())
        self.conf()
        self.m.node_sync()
        self.assertEqual(self.calls, [("restart", "dmrgateway.service")])
        self.calls.clear()
        self.conf(("Hub", "Another hub"), ("DMR+|passw0rd", "DMR+|other"))
        self.assertTrue(self.m.node_sync())
        self.assertEqual(self.calls, [])

    def test_the_old_ports_are_replaced_without_ending_transmit_off(self):
        self.two()
        self.installed()
        self.m.write_hotspot_files(self.m.settings_now())
        path = os.path.join(self.m.CONFIG_DIR, "MMDVM-Host.ini")
        write(path, read(path).replace("=%d\n" % self.m.HOST_UDP, "=62032\n").replace("=%d\n" % self.m.GATE_UDP, "=62031\n"))
        self.m.tune({"net": "TGIF", "tg": "31665"})
        self.assertEqual(self.calls, [("restart", "dmrgateway.service"), ("try-restart", "mmdvmhost.service")])
        self.assertIn("LocalPort=%d\n" % self.m.HOST_UDP, read(path))

    def test_the_networks_stop_when_every_prefix_is_used(self):
        self.conf(("TGIF|tgif-word", "".join("Net %d|word-%d|n%d.example.org:62031|\n" % (n, n, n) for n in range(14)) + "TGIF|tgif-word"))
        self.m.node_sync()
        self.assertEqual((len(self.nets()), len({row[3] for row in self.nets()} | {7})), (15, 16))
        self.assertFalse(self.m.node_sync(force=True))


class Dvswitch(Base):
    def setUp(self):
        super().setUp()
        self.older()
        self.live = {"analog_bridge.service": "active", "mmdvm_bridge.service": "active", "md380-emu.service": "active", "p25gateway.service": "inactive"}
        for name in self.live:
            write(self.path("units", name), "[Unit]\n")
        os.makedirs(self.path("units", "multi-user.target.wants"))
        for name in ("analog_bridge.service", "mmdvm_bridge.service"):
            os.symlink("../" + name, self.path("units", "multi-user.target.wants", name))
        self.m._run = self.show
        self.m._systemctl = self.systemd

    def show(self, args, timeout=10):
        return "\n\n".join("Id=%s\nActiveState=%s" % (name, self.live.get(name, "inactive")) for name in args[4:])

    def systemd(self, *args, timeout=0):
        self.calls.append(args)
        for name in args[1:]:
            link = self.path("units", "multi-user.target.wants", name)
            if args[0] == "disable" and os.path.lexists(link):
                os.unlink(link)
            if args[0] == "enable" and name in self.live:
                os.symlink("../" + name, link)
            if name in self.live:
                self.live[name] = {"disable": "inactive", "start": "active"}.get(args[0], self.live[name])
        return done()

    def ready(self):
        self.fill()
        self.installed()

    def quiet(self):
        self.assertNotIn("DVSwitch", json.dumps(self.m.status_view()))

    OFF = ("disable", "--now", "analog_bridge.service", "mmdvm_bridge.service", "md380-emu.service")

    def test_it_is_left_alone_until_the_hotspot_starts(self):
        self.fill()
        self.m.save_settings({"radio": {"cc": 2}})
        self.m.save_favs({"favs": []})
        self.quiet()
        self.assertEqual(self.calls, [])
        self.assertFalse(os.path.exists(self.m.DVS_PATH))

    def test_the_start_turns_it_off_and_removing_the_hotspot_turns_it_back_on(self):
        self.ready()
        self.m.save_settings({"radio": {"cc": 2}})
        self.assertEqual(self.calls, [self.OFF, ("enable", "dmrgateway.service", "mmdvmhost.service"), ("restart", "dmrgateway.service", "mmdvmhost.service")])
        self.assertEqual(json.loads(read(self.m.DVS_PATH)), {
            "analog_bridge.service": {"enabled": True, "active": True}, "mmdvm_bridge.service": {"enabled": True, "active": True},
            "md380-emu.service": {"enabled": False, "active": True}})
        self.quiet()
        self.calls.clear()
        self.m.save_settings({"radio": {"cc": 3}})
        self.assertNotIn("disable", [args[0] for args in self.calls])
        self.calls.clear()
        self.m.remove_hotspot(lambda text: None)
        self.assertEqual(self.calls[-2:], [("enable", "analog_bridge.service", "mmdvm_bridge.service"),
                                           ("start", "analog_bridge.service", "mmdvm_bridge.service", "md380-emu.service")])
        self.assertFalse(os.path.exists(self.m.DVS_PATH))
        self.calls.clear()
        self.m.remove_hotspot(lambda text: None)
        self.assertEqual(self.calls, [])

    def test_transmit_on_turns_it_off_too_and_a_pick_does_not(self):
        self.ready()
        self.m.tune({"net": "BrandMeister", "tg": "93"})
        self.assertEqual(self.calls, [("restart", "dmrgateway.service")])
        self.calls.clear()
        self.m.service_action("mmdvmhost.service", "stop")
        self.assertEqual(self.calls, [("stop", "mmdvmhost.service")])
        self.calls.clear()
        self.m.service_action("mmdvmhost.service", "start")
        self.assertEqual(self.calls, [self.OFF, ("start", "mmdvmhost.service")])

    def test_dvswitch_that_runs_again_is_turned_off_by_the_next_start(self):
        self.ready()
        self.m.save_settings({"radio": {"cc": 2}})
        self.live["mmdvm_bridge.service"] = "active"
        up = {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True}
        self.m.units_state = lambda: {name: dict(up) for name in ("mmdvmhost.service", "dmrgateway.service", "dmrgate.service")}
        self.plug_in()
        self.quiet()
        self.calls.clear()
        self.m.service_action("mmdvmhost.service", "restart")
        self.assertEqual(self.calls, [("disable", "--now", "mmdvm_bridge.service"), ("restart", "mmdvmhost.service")])
        self.assertTrue(json.loads(read(self.m.DVS_PATH))["mmdvm_bridge.service"]["enabled"])
        self.assertEqual(self.m.status_view()["next"], "")

    def test_a_failure_is_told_and_the_hotspot_still_starts(self):
        self.ready()
        real = self.m._systemctl
        self.m._systemctl = lambda *args, **more: (self.calls.append(args), done(1, "", "no way"))[1] if args[0] == "disable" else real(*args, **more)
        said = []
        self.assertEqual(self.m.hotspot_start(self.m.settings_now(), said.append), "")
        self.assertIn("could not be turned off", said[0])
        self.assertEqual(self.calls[-1], ("restart", "dmrgateway.service", "mmdvmhost.service"))

    def test_a_damaged_list_is_no_reason_to_fail(self):
        for text in ("{", "[]", '{"analog_bridge.service": 5, "sshd.service": {"enabled": true, "active": true}}'):
            write(self.m.DVS_PATH, text)
            self.assertEqual(self.m.units_kept(self.m.DVSWITCH), {})
            self.m.units_back(self.m.DVSWITCH, lambda text: None)
            self.assertEqual(self.calls, [])

    def test_the_list_is_the_suite_s_own(self):
        newest = sorted(glob.glob(os.path.join(ROOT, "44helper_v*.py")), key=lambda p: [int(n) for n in re.findall(r"\d+", os.path.basename(p))[1:4]])[-1]
        found = re.search(r"^_OV_DVS_UNITS = (\([^)]*\))", read(newest), re.M)
        self.assertEqual(ast.literal_eval(found.group(1)), self.m.DVS_UNITS)
        self.assertNotIn("asterisk.service", self.m.DVS_UNITS)
        self.assertNotIn("mosquitto.service", self.m.DVS_UNITS)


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


class ConfigFiles(Base):
    NET, HOST = "DMRGateway.ini", "MMDVM-Host.ini"

    def setUp(self):
        super().setUp()
        self.older()
        self.two()
        self.installed()
        self.m.write_hotspot_files(self.m.settings_now())

    def text(self, name):
        return self.m.file_view(name)["text"]

    def disk(self, name):
        return ini(read(self.m.CONFIG_DIR, name))

    def save(self, name, change, **more):
        view = self.m.file_view(name)
        text = change(view["text"])
        self.assertNotEqual(text, view["text"])
        return self.m.file_save(dict({"name": name, "text": text, "mark": view["mark"]}, **more))

    def swap(self, name, old, new, count=1):
        self.assertIn(old, self.text(name))
        return self.save(name, lambda text: text.replace(old, new, count))

    def edits(self):
        return [(row["part"], row["key"], row["now"]) for row in self.m.load_settings()["edits"]]

    def test_the_list_and_the_text(self):
        rows = self.m.files_view()["files"]
        self.assertEqual([(row["name"], row["exists"], row["changed"]) for row in rows], [(self.NET, True, 0), (self.HOST, True, 0), ("dmrgate.json", True, 0)])
        for row in rows:
            self.assertEqual(row["path"], os.path.join(self.m.CONFIG_DIR, row["name"]))
            self.assertEqual(self.m.INI_HEAD * row["name"].endswith(".ini") + self.text(row["name"]), read(row["path"]))
        for name in ("", "dvs.json", "../dmrgate.json", "/etc/shadow"):
            with self.assertRaises(self.m.SettingsError):
                self.m.file_view(name)
            with self.assertRaises(self.m.SettingsError):
                self.m.file_save({"name": name, "text": "x", "mark": ""})

    def test_a_changed_line_is_used_and_outlives_picks_and_saves(self):
        code, said = self.swap(self.NET, "RuleTrace=0", "RuleTrace=1")
        self.assertEqual((code, said), (200, "Saved DMRGateway.ini."))
        self.assertEqual(self.calls, [("restart", "dmrgateway.service")])
        self.swap(self.HOST, "TXHang=4", "TXHang=6")
        self.assertEqual(self.calls[1:], [("restart", "dmrgateway.service"), ("try-restart", "mmdvmhost.service")])
        self.m.tune({"net": "TGIF", "tg": "31665"})
        self.net("ADN", password="key-of-adn", prefix=8)
        self.assertIn("DMR networks: Saved ADN.", self.m.log_view("page"))
        self.m.save_settings({"radio": dict(GOOD_RADIO, freq="434.100")})
        self.assertEqual((self.disk(self.NET)["General"]["RuleTrace"], self.disk(self.HOST)["DMR"]["TXHang"], self.disk(self.HOST)["Modem"]["RXFrequency"]), ("1", "6", "434100000"))
        self.assertIn("TGRewrite=2,9,2,31665,1", read(self.m.CONFIG_DIR, self.NET))
        self.assertEqual([row["changed"] for row in self.m.files_view()["files"]], [1, 1, 0])
        self.m._SETTINGS["now"] = None
        self.assertEqual(self.m.gateway_ini(self.m.settings_now()), read(self.m.CONFIG_DIR, self.NET))
        self.assertFalse(self.m.keep_net())

    def test_the_same_setting_on_the_page_wins(self):
        self.swap(self.HOST, "ColorCode=3", "ColorCode=5")
        self.assertEqual(self.disk(self.HOST)["DMR"]["ColorCode"], "5")
        self.m.save_settings({"radio": dict(GOOD_RADIO, limit=180)})
        self.assertEqual((self.disk(self.HOST)["DMR"]["ColorCode"], self.disk(self.HOST)["General"]["Timeout"]), ("5", "180"))
        self.m.save_settings({"radio": dict(GOOD_RADIO, cc=7)})
        self.assertEqual((self.disk(self.HOST)["DMR"]["ColorCode"], self.edits()), ("7", []))
        self.assertIn("MMDVM-Host.ini: your change to ColorCode in [DMR] ended", self.m.log_view("page"))
        self.m.save_settings({"radio": GOOD_RADIO})
        self.assertEqual(self.disk(self.HOST)["DMR"]["ColorCode"], "3")

    def test_added_and_removed_lines(self):
        self.m.tune({"net": "TGIF", "tg": "31665"})
        self.save(self.NET, lambda text: text.replace("TGRewrite=2,9,2,31665,1\n", "TGRewrite=2,9,2,31665,1\nTGRewrite=2,8,2,9050,1\n").replace("Description=DMR_1701_Gateway\n", "") + "\n[Extra Part]\nNew-Key = two words \n")
        self.m.tune({"net": "TGIF", "tg": "777"})
        text = read(self.m.CONFIG_DIR, self.NET)
        self.assertIn("TGRewrite=2,9,2,777,1\nTGRewrite=2,5000001,2,1,999999\nTGRewrite=2,8,2,9050,1\nPassword=", text)
        self.assertNotIn("Description", text)
        self.assertIn("[Extra Part]\nNew-Key=two words\n", text)
        self.assertEqual(text.count("[DMR Network "), 2)
        self.save(self.NET, lambda text: text.replace("TGRewrite=2,8,2,9050,1\n", "").replace("[Extra Part]\nNew-Key=two words\n", ""))
        self.assertEqual(self.edits(), [("Info", "Description", None)])
        self.swap(self.NET, "Debug=0\n", "Debug=0\nDebug=1\n")
        self.assertEqual(self.disk(self.NET)["General"]["Debug"], "1")
        self.assertEqual(read(self.m.CONFIG_DIR, self.NET).split("[Log]")[0].count("Debug="), 1)

    def test_a_line_stays_with_its_network(self):
        self.save(self.NET, lambda text: text.replace("Location=0", "Location=1").replace("Location=1", "Location=0", 1))
        self.assertEqual(self.edits(), [("DMR Network tgif.network:62031", "Location", "1")])
        self.net("ADN", password="key-of-adn", prefix=8)
        self.net("BrandMeister", on=False)
        self.assertEqual([(part["Name"], part["Location"]) for name, part in self.disk(self.NET).items() if name.startswith("DMR Network")], [("TGIF", "1"), ("ADN", "0")])
        self.net("TGIF", on=False)
        self.assertNotIn("Location=1", read(self.m.CONFIG_DIR, self.NET))
        self.net("TGIF", on=True)
        self.assertEqual(self.disk(self.NET)["DMR Network 1"]["Location"], "1")
        self.net("TGIF", "remove")
        self.assertEqual(self.edits(), [])

    def test_a_forgotten_password_is_gone_from_the_changed_lines_too(self):
        for only in (False, True):
            if only:
                self.net("TGIF", "remove")
                self.net("BrandMeister", password=WORD)
            self.swap(self.NET, 'Password="%s"' % WORD, 'Password="typed-by-hand"')
            self.assertIn("typed-by-hand", read(self.m.CONFIG_DIR, self.NET))
            self.net("BrandMeister", "forget")
            self.assertNotIn("typed-by-hand", read(self.m.CONF_PATH))
            self.assertNotIn(WORD, read(self.m.CONF_PATH))
        self.swap_fails("Add your BrandMeister hotspot password first")

    def swap_fails(self, says, name=None, change=lambda text: text):
        before, calls = read(self.m.CONF_PATH), list(self.calls)
        with self.assertRaises(self.m.SettingsError) as told:
            self.save(name or self.NET, lambda text: change(text) if change(text) != text else text + " ")
        self.assertIn(says, str(told.exception))
        self.assertEqual((read(self.m.CONF_PATH), self.calls), (before, calls))

    def test_what_would_break_the_page_is_refused(self):
        net, host = self.NET, self.HOST
        for says, name, change in (
                ("Rename the network on its card", net, lambda t: t.replace("Name=TGIF", "Name=Mine")),
                ("finds the radio's port by itself", host, lambda t: t.replace("UARTPort=/dev/ttyACM0", "UARTPort=/dev/ttyS0")),
                ("[DMR Network 3] is not on this page", net, lambda t: t + "\n[DMR Network 3]\nEnabled=1\n"),
                ("[DMR Network 2] is a network on this page", net, lambda t: t.replace("[DMR Network 2]", "[Other]")),
                ("Line 1 comes before the first [section]", net, lambda t: "Id=5\n" + t),
                ("Line 2 is not a Name=value line", net, lambda t: t.replace("Id=", "Id ", 1)),
                ("Line 1 is not a [section]", net, lambda t: t.replace("[General]", "[General")),
                ("Line 2 is too long", net, lambda t: t.replace("Id=", "Id=" + "9" * 200, 1)),
                ("Line 2 is too long, or holds a character", net, lambda t: t.replace("Id=", "Id=\x07", 1)),
                ("too long for this file", net, lambda t: t + "#" * 48001),
                ("too many lines", net, lambda t: t + "\n[More]\n" + "".join("K%d=1\n" % n for n in range(201)))):
            with self.subTest(says=says):
                self.swap_fails(says, name, change)
        with self.assertRaises(self.m.SettingsError):
            self.m.file_save({"name": net, "text": None, "mark": self.m.file_view(net)["mark"]})

    def test_an_old_copy_is_not_saved_over_a_new_one(self):
        view = self.m.file_view(self.NET)
        self.m.tune({"net": "TGIF", "tg": "31665"})
        with self.assertRaises(self.m.SettingsError) as told:
            self.m.file_save({"name": self.NET, "text": view["text"].replace("RuleTrace=0", "RuleTrace=1"), "mark": view["mark"]})
        self.assertIn("changed after you opened it", str(told.exception))
        self.assertEqual(self.edits(), [])

    def test_undo_and_comments(self):
        self.assertEqual(self.save(self.NET, lambda text: "# mine\n" + text), (200, "Saved DMRGateway.ini. Comments are not kept in it."))
        self.assertEqual((self.edits(), self.calls), ([], []))
        self.swap(self.NET, "RuleTrace=0", "RuleTrace=1")
        self.swap(self.HOST, "TXHang=4", "TXHang=6")
        page = self.m.file_view(self.NET)
        self.assertEqual(self.m.file_save({"name": self.NET, "undo": True, "mark": page["mark"]}), (200, "Your changes in DMRGateway.ini are undone."))
        self.assertEqual((self.disk(self.NET)["General"]["RuleTrace"], self.edits()), ("0", [("DMR", "TXHang", "6")]))
        with self.assertRaises(self.m.SettingsError):
            self.m.file_save({"name": "dmrgate.json", "undo": True, "mark": self.m.file_view("dmrgate.json")["mark"]})

    def test_the_settings_file(self):
        def change(**more):
            def work(text):
                raw = json.loads(text)
                for path, value in more.items():
                    part, _, key = path.partition("__")
                    if key:
                        raw[part][key] = value
                    else:
                        raw[part] = value
                return json.dumps(raw)
            return work
        name = "dmrgate.json"
        self.assertEqual(self.save(name, change(radio__freq="434.2", favs=[{"label": "ECR", "num": "9050", "net": "TGIF"}])), (200, "Saved dmrgate.json."))
        self.assertEqual((self.m.settings_now()["radio"]["freq"], self.m.settings_now()["favs"]), ("434.200", [{"label": "ECR", "num": "9050", "net": "TGIF"}]))
        self.assertEqual(self.disk(self.HOST)["Modem"]["TXFrequency"], "434200000")
        self.assertEqual(self.text(name), read(self.m.CONF_PATH))
        self.assertEqual(self.calls, [("restart", "dmrgateway.service"), ("try-restart", "mmdvmhost.service")])
        lost = json.loads(self.text(name))
        del lost["favs"]
        fav = {"label": "ECR", "num": "9050", "net": "TGIF"}
        for says, work in (("Line 2: ", lambda t: t.replace("\n", "\n,", 1)), ("The file has to be a list of settings", lambda t: "[]"), ("favs is missing", lambda t: json.dumps(lost)),
                           ("colour is not a setting here", change(colour=1)), ("radio.freqq is not a setting here", change(radio__freqq="1")), ("radio has to be", change(radio=5)),
                           ("server.https has to be true or false", change(server__https="yes")), ("nets has to be a list", change(nets={})),
                           ("radio.freq: The DM-1701", change(radio__freq="999.1")), ("one of the favs: TG 9050 on TGIF is already", change(favs=[fav, fav])),
                           ("one of the favs: ", change(favs=[dict(fav, net="gone")])), ("one of the nets: ", change(nets=[{"name": "x", "address": "a b"}])),
                           ("one of the edits: ", change(edits=[{"file": "DMRGateway.ini", "part": "Log", "key": "a b", "was": "", "now": "1"}])),
                           ("one of the edits: The page finds the radio's port", change(edits=[{"file": "MMDVM-Host.ini", "part": "Modem", "key": "UARTPort", "was": "", "now": "1"}])),
                           ("not a settings file", lambda t: "[" * 40000)):
            with self.subTest(says=says):
                self.swap_fails(says, name, work)
        code, said = self.save(name, change(radio__call=""))
        self.assertEqual((code, said), (200, "Saved dmrgate.json. The hotspot is off until you add your call sign."))
        self.assertIn(self.HOST + " (not", " ".join(row["name"] + ("" if row["exists"] else " (not") for row in self.m.files_view()["files"]))

    def test_a_damaged_changed_line_in_the_file_is_left_out(self):
        good = {"file": self.NET, "part": "General", "key": "RuleTrace", "was": self.m.line_mark("0"), "now": "1"}
        raw = json.loads(read(self.m.CONF_PATH))
        raw["edits"] = [good, None, 5, dict(good, file="dmrgate.json"), dict(good, now="1\nId=2"), dict(good, was="", now=None), dict(good, was=["x"]), dict(good, part="[x]"), dict(good, key="Name")]
        write(self.m.CONF_PATH, json.dumps(raw))
        self.assertEqual(self.m.load_settings()["edits"], [good])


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


def link_crc(data):
    value = 0xFFFF
    for byte in data:
        value ^= byte << 8
        for _ in range(8):
            value = ((value << 1) ^ 0x1021) & 0xFFFF if value & 0x8000 else (value << 1) & 0xFFFF
    return bytes((value & 0xFF, value >> 8))


FIRMWARE = "proto=1\nview=10\ngit=0123456789abcdef0123\ngit_time=1766966400\nrelease=v1.9.0\nsource=official\nboard=dm1701\nfeatures=DEBUGLINK,HOSTLINK,USB\nuptime_ms=7200000\npreset=full\noff=\n"
VIEWS = {5: "section=hotspot\nhostlink=idle\nhostlink.left=closed\nhs.starts=4\n",
         7: "section=features\nbattery=low\nbattery_pct=18\nbattery_mv=7300\ncharging=1\n",
         21: "section=crash\ncrash.built=1\ncrash.valid=1\ncrash.kind=5\ncrash.uptime_ms=5400000\ncrash.build=aabbccddeeff0011\n",
         23: "section=reset\nreset.built=1\nreset.cause=watchdog\nreset.why=none\nreset.uptime_ms=5400000\n"}


class UsbRadio(threading.Thread):
    def __init__(self, version=FIRMWARE, views=None, log=("7000000 hotspot closed\n", "7100000 key up\n"), lost=3, noise=b"", answers=True):
        super().__init__(daemon=True)
        self.fd, self.port_fd = os.openpty()
        self.port = os.ttyname(self.port_fd)
        self.version, self.views, self.log, self.lost, self.noise, self.answers = version, VIEWS if views is None else views, list(log), lost, noise, answers
        self.asked, self.bad, self.on = [], [], True

    def say(self, command, seq, payload):
        body = bytes((command, seq)) + len(payload).to_bytes(2, "little") + payload
        os.write(self.fd, self.noise + b"\xa5\x5a" + body + link_crc(body))

    def reply(self, command, seq, payload):
        if command == 0x02 and self.version is not None:
            return b"\0" + self.version.encode()
        if command == 0x09 and payload[0] in self.views:
            return b"\0" + (7200000).to_bytes(4, "little") + b"\xff" + self.views[payload[0]].encode()
        if command == 0x08 and self.log is not None:
            said, lost = self.log.pop(0) if self.log else "", self.lost
            self.lost = 0
            return b"\0" + lost.to_bytes(4, "little") + bytes((bool(self.log),)) + said.encode()
        return b"\x02" if command == 0x09 else b"\x01"

    def run(self):
        buf = b""
        while self.on:
            if not select.select([self.fd], [], [], 0.05)[0]:
                continue
            buf += os.read(self.fd, 4096)
            while len(buf) >= 8 and len(buf) >= 8 + buf[4]:
                size = buf[4] + 256 * buf[5]
                body, tail, head, buf = buf[2:6 + size], buf[6 + size:8 + size], buf[:2], buf[8 + size:]
                if head != b"\xa5\x5a" or link_crc(body) != tail:
                    self.bad.append(body)
                self.asked.append((body[0], body[4:]))
                if self.answers:
                    self.say(body[0] | 0x80, body[1], self.reply(body[0], body[1], body[4:]))

    def stop(self):
        self.on = False
        self.join(2)
        os.close(self.fd)
        os.close(self.port_fd)


class RadioReport(Base):
    def setUp(self):
        super().setUp()
        self.kept, self.m.REPORT_PATH = self.m.REPORT_PATH, self.path("report.json")
        self.m.write_reader()

    def read(self, radio, port=""):
        radio.start()
        self.addCleanup(radio.stop)
        write(self.path("host.ini"), "[Modem]\nUARTPort=%s\n" % (port or radio.port))
        began = time.monotonic()
        said = subprocess.run([self.m.REPORT_TOOL, self.path("host.ini"), self.m.REPORT_PATH], capture_output=True, text=True, timeout=20)
        self.took = time.monotonic() - began
        self.assertEqual(said.stderr, "")
        return said.returncode

    def rows(self):
        return {name: (text, tone) for name, text, tone, _at in self.m.report_rows(self.m.radio_report())}

    def test_the_check_value_of_the_documentation(self):
        reader = {"__name__": "reader"}
        exec(compile(self.m.RADIO_READER, "reader", "exec"), reader)
        self.assertEqual((reader["crc"](b"123456789"), link_crc(b"123456789")), (b"\xb1\x29", b"\xb1\x29"))

    def test_everything_the_radio_can_say(self):
        radio = UsbRadio()
        self.assertEqual(self.read(radio), 0)
        self.assertEqual(radio.bad, [])
        self.assertEqual(radio.asked, [(2, b""), (9, b"\x05"), (9, b"\x07"), (9, b"\x15"), (9, b"\x17"), (8, b""), (8, b"")])
        self.assertEqual(self.rows(), {
            "Firmware build": ("v1.9.0, official build, 0123456789, 2025-12-29", ""),
            "Battery": ("Low, 18%, 7.3 V, charging", "warn"),
            "Hotspot last ended": ("Closed by the Pi, for a stop or a restart", ""),
            "Radio last started": ("Restarted by its watchdog: the firmware had stopped answering", "warn"),
            "Last crash": ("A hang, 90 minutes after a start, build aabbccddee", ""),
            "Radio report": ("Read when the hotspot started", "")})
        at = {name: at for name, _text, _tone, at in self.m.report_rows(self.m.radio_report())}
        self.assertAlmostEqual(at["Radio report"], time.time(), delta=5)
        self.assertAlmostEqual(at["Radio last started"], time.time() - 7200, delta=5)
        log = self.m.report_log(self.m.radio_report())
        self.assertEqual(log[0], "(3 older lines were lost)")
        self.assertEqual([line.partition("  ")[2] for line in log[1:]], ["hotspot closed", "key up"])
        self.assertAlmostEqual(time.mktime(time.strptime(time.strftime("%Y-%m-%d ") + log[2][:8], "%Y-%m-%d %H:%M:%S")) % 86400, (time.time() - 100) % 86400, delta=5)

    def test_only_questions_that_change_nothing_are_in_the_reader(self):
        self.assertEqual(re.findall(r"^VERSION, LOG, VIEW = (.+)$", self.m.RADIO_READER, re.M), ["0x02, 0x08, 0x09"])
        self.assertEqual(sorted(set(re.findall(r"\.ask\((\w+)", self.m.RADIO_READER))), ["LOG", "VERSION", "VIEW"])

    def test_a_radio_that_says_nothing_does_not_hold_up_the_hotspot(self):
        for radio in (UsbRadio(answers=False), UsbRadio(version=None)):
            self.assertEqual(self.read(radio), 0)
            self.assertLess(self.took, 3)
            self.assertEqual({command for command, _payload in radio.asked}, {2})
            self.assertEqual(self.rows(), {"Radio report": ("The radio gave none when the hotspot started. An older RadioFoundry may not have it", "off")})

    def test_a_radio_that_is_unplugged_while_it_is_asked(self):
        radio = UsbRadio()
        radio.reply = lambda command, seq, payload: os.close(radio.fd) or setattr(radio, "on", False)
        radio.say = lambda command, seq, payload: None
        radio.stop = lambda: os.close(radio.port_fd)
        self.assertEqual(self.read(radio), 1)
        self.assertLess(self.took, 0.9)
        self.assertIsNone(self.m.radio_report())

    def test_a_radio_that_talks_without_end_is_left(self):
        radio = UsbRadio(log=["%d line\n" % n for n in range(100000)])
        radio.reply = lambda command, seq, payload, reply=radio.reply: time.sleep(0.45) or reply(command, seq, payload)
        self.assertEqual(self.read(radio), 0)
        self.assertLess(self.took, 6)
        self.assertIn("Firmware build", self.rows())

    def test_noise_on_the_line_is_passed_over(self):
        radio = UsbRadio(noise=b"\xe0\x03\x00\xa5\xa5\x5a\x82\x01\x02\x00\x00\x41\x00\x00")
        self.assertEqual(self.read(radio), 0)
        self.assertEqual(self.rows()["Battery"], ("Low, 18%, 7.3 V, charging", "warn"))

    def test_a_radio_with_less_to_say(self):
        self.read(UsbRadio(version="proto=1\ngit=abc\n", views={7: "section=features\nbattery=none\nbattery_pct=0\nbattery_mv=0\n", 23: "section=reset\nreset.cause=software\nreset.why=crash\n"}, log=()))
        self.assertEqual(self.rows(), {"Firmware build": ("abc", ""), "Radio last started": ("Restarted after a crash", "warn"), "Radio report": ("Read when the hotspot started", "")})
        self.assertNotIn("warn", {tone for text, tone in self.m.WHY_SAYS.values() if "USB" in text})

    def test_lines_the_radio_gave_before_are_kept(self):
        self.read(UsbRadio(log=("1000 first\n",), lost=0))
        self.read(UsbRadio(log=("2000 second\n",), lost=0))
        self.read(UsbRadio(answers=False))
        self.assertEqual([line.partition("  ")[2] for line in self.m.report_log(self.m.radio_report())], ["first", "second"])
        for n in range(4):
            self.read(UsbRadio(log=["%d %s\n" % (n, "x" * 900)] * 8, lost=0))
        with open(self.m.REPORT_PATH, encoding="utf-8") as fh:
            self.assertLess(sum(len(row[3]) for row in json.load(fh)["log"]), 12001)

    def test_no_radio_leaves_the_last_report(self):
        self.read(UsbRadio())
        before = self.rows()
        self.assertEqual(self.read(UsbRadio(), self.path("dev", "gone").replace(self.tmp, "/dev")), 1)
        self.assertEqual(self.rows(), before)

    def test_a_damaged_report_is_no_report(self):
        self.assertIsNone(self.m.radio_report())
        for text in ("", "{", "[]", "{\"mono\": 1}", json.dumps({"mono": "x", "version": "", "views": {}, "log": []}), json.dumps({"mono": 1, "version": "", "views": {}, "log": [[1, 2]]}), " " * 300000,
                     *('{"mono": %s, "version": "git=1", "views": {}, "log": [[%s, %s, 0, "1 x"]]}' % row for row in (("NaN", "1", "1"), ("Infinity", "1", "1"), ("-5", "1", "1"), ("1e300", "1", "1"), ("1", "NaN", "1"), ("1", "1", "1" + "0" * 400)))):
            write(self.m.REPORT_PATH, text)
            self.assertIsNone(self.m.radio_report(), text[:40])
        self.assertEqual(self.m.report_rows(None), [])
        write(self.path("other"), json.dumps({"mono": 1, "version": "git=1", "views": {}, "log": []}))
        os.remove(self.m.REPORT_PATH)
        os.symlink(self.path("other"), self.m.REPORT_PATH)
        self.assertIsNone(self.m.radio_report())

    def test_copy_all_and_the_page_log_have_it(self):
        self.fill()
        self.installed()
        self.m._run = lambda cmd, timeout=0: ""
        self.assertNotIn("DM-1701's own log", self.m.log_view("all"))
        self.read(UsbRadio())
        self.m.status_view()
        self.m.report_told()
        self.m.report_told()
        text = self.m.log_view("all")
        self.assertRegex(text, r"\nBattery: Low, 18%, 7\.3 V, charging, [A-Z][a-z]{2} [0-9]{2} [0-9:]{8}\n")
        self.assertRegex(text, r"\n== The DM-1701's own log ==\n\(3 older lines were lost\)\n[0-9:]{8}  hotspot closed\n[0-9:]{8}  key up\n")
        self.assertEqual(text.count("DM-1701: Firmware build: "), 1)

    def test_an_older_install_gets_the_new_service_once(self):
        self.fill()
        self.installed()
        self.m.WATCH.read = lambda args: None
        unit = self.path("units", "mmdvmhost.service")
        self.assertFalse(self.m.keep_units())
        text = self.m.hotspot_units()["mmdvmhost.service"]
        write(unit, "".join(line for line in text.splitlines(True) if not line.startswith(("ExecStartPre", "RuntimeDirectory"))))
        os.remove(self.m.REPORT_TOOL)
        with unittest.mock.patch.object(self.m, "job_now", lambda: {"running": True}):
            self.assertFalse(self.m.keep_units())
        with unittest.mock.patch.object(self.m.WATCH, "refresh", lambda limit: {"now": {"way": "in"}}):
            self.assertFalse(self.m.keep_units())
        self.assertEqual(self.calls, [])
        self.assertTrue(self.m.keep_units())
        self.assertEqual(self.calls, [("daemon-reload",), ("try-restart", "mmdvmhost.service")])
        with open(unit, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), text)
        self.assertTrue(os.access(self.m.REPORT_TOOL, os.X_OK))
        self.assertFalse(self.m.keep_units())
        self.assertEqual(len(self.calls), 2)

    def test_the_service_reads_the_radio_first_and_starts_without_it(self):
        text = self.m.hotspot_units()["mmdvmhost.service"]
        self.assertIn("RuntimeDirectory=dmrgate-radio\nRuntimeDirectoryPreserve=yes\nExecStartPre=-/usr/bin/timeout 10 %s ${CREDENTIALS_DIRECTORY}/MMDVM-Host.ini %s\nExecStart=" % (self.m.REPORT_TOOL, self.m.REPORT_PATH), text)
        self.assertEqual(self.kept, "/run/dmrgate-radio/report.json")
        self.assertNotIn("ExecStartPre", self.m.hotspot_units()["dmrgateway.service"])
        if shutil.which("systemd-analyze"):
            self.fill()
            self.installed()
            path = self.path("units", "mmdvmhost.service")
            got = subprocess.run(["systemd-analyze", "verify", path], capture_output=True, text=True, timeout=60)
            self.assertEqual([line for line in (got.stderr + got.stdout).splitlines() if path in line], [])


class Units(Base):
    def test_text(self):
        units = self.m.hotspot_units()
        self.assertEqual(list(units), ["dmrgateway.service", "mmdvmhost.service"])
        for name, text in units.items():
            self.assertTrue(text.startswith(self.m.UNIT_MARK + "\n[Unit]\n"))
            self.assertIn("DynamicUser=yes", text)
            self.assertIn("TimeoutStopSec=%d\n" % (3 if "DStarGateway:" in text else 10), text)
            self.assertNotIn(WORD, text)
        self.assertIn("SupplementaryGroups=dialout", units["mmdvmhost.service"])
        self.assertNotIn("SupplementaryGroups", units["dmrgateway.service"])
        self.assertIn("After=network-online.target mosquitto.service dmrgateway.service", units["mmdvmhost.service"])

    def test_a_forced_stop_counts_as_stopped(self):
        self.m._run = lambda cmd, timeout=0: "\n\n".join("Id=%s\nLoadState=loaded\nActiveState=failed\nSubState=failed\nNRestarts=0" % name for name in self.m.shown_units())
        self.assertEqual({name: unit["active"] for name, unit in self.m.units_state().items()},
                         {"mmdvmhost.service": "inactive", "dmrgateway.service": "inactive", "dmrgate.service": "failed"})
        rows = self.m.units_state()
        self.assertEqual([(rows[n]["text"], rows[n]["tone"]) for n in self.m.shown_units()], [("Stopped", "off"), ("Stopped", "off"), ("Failed", "bad")])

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

    def test_a_card_is_read_across_its_whole_size(self):
        self.m._get_boot_disk = lambda: "mmcblk0"
        os.makedirs(self.path("dev"), exist_ok=True)
        for blocks, tone, words in ((20480, "ok", "Read 256 MB across the card with no errors"), (16, "ok", "Read 0 MB"),
                                    (0, "bad", "Reading the card failed: its size is not known"), (None, "bad", "its size is not known")):
            with self.subTest(blocks=blocks), unittest.mock.patch.object(os, "pread", side_effect=os.pread) as pread:
                shutil.rmtree(self.path("sys", "block"), ignore_errors=True)
                if blocks is not None:
                    write(self.path("sys", "block", "mmcblk0", "size"), "%d\n" % blocks)
                with open(self.path("dev", "mmcblk0"), "wb") as fh:
                    fh.truncate((blocks or 0) * 512)
                self.m._sd_test_run("mmcblk0")
                self.assertEqual(self.m._SD_TEST["tone"], tone)
                self.assertIn(words, self.m._SD_TEST["text"])
                for call in pread.call_args_list:
                    _fd, piece, at = call.args
                    self.assertTrue(0 <= at and at + piece <= blocks * 512, call)

    def test_how_a_voice_test_is_judged(self):
        judge, step = self.m.voice_verdict, "%s %d Hz, -20 dB, 0: loudness %s, pitch %s, tone %s\n"
        good = "".join(step % (way, 80 + 20 * n, "+0.4", "-0.2", "1.1") for n in range(13) for way in ("sent", "heard"))
        self.assertEqual(judge("noise\n" + good), (True, "Loudness within 0.4 dB, pitch within 0.2 %, tone within 1.1 dB"))
        self.assertEqual(judge("same: 100 of 100\n"), (True, "Every piece came back unchanged"))
        self.assertEqual(judge("same: 99 of 100\n"), (False, "99 of 100 pieces came back unchanged"))
        self.assertEqual(judge("same: 0 of 0\n"), (False, "0 of 0 pieces came back unchanged"))
        self.assertEqual(judge(""), (False, "The test stopped at step 0 of 26"))
        self.assertEqual(judge("".join(good.splitlines(True)[:7])), (False, "The test stopped at step 7 of 26"))
        for away in (("+3.1", "+0.0", "1.0"), ("-0.5", "-66.0", "1.0"), ("-0.5", "+0.0", "4.1"), ("nan", "+0.0", "1.0"), ("-inf", "+0.0", "1.0"), ("+0.0", "+0.0", "-nan")):
            with self.subTest(away=away):
                fine, text = judge("".join(good.splitlines(True)[:-1]) + step % ("heard", 380, *away))
                self.assertFalse(fine)
                self.assertTrue(text.startswith("1 of 26 steps are off, the first heard at 380 Hz and -20 dB: loudness off by "), text)

    def test_an_echo_call_is_kept(self):
        m, told = self.m, []
        m.log_event = lambda text, kind="": told.append((text, kind))
        self.assertEqual(m.echo_view(), {"running": False, "text": "", "tone": "", "kept": False})
        self.assertEqual(m.log_view("echo"), "No echo call is kept.")
        self.assertEqual(m.echo_start()[0], 409)
        room = [(m.YSF, "GB-Echo")]
        packets = [(m.YSF.back, m.YSF.udp, b"DMRD" + bytes(51)), (m.YSF.link, m.YSF.gate, b"YSFD"), (1, 2, b"else"), (m.YSF.gate, m.YSF.link, b"YSFD2"), (m.YSF.udp, m.YSF.back, b"DMRD" + bytes(50))]

        class Ear:
            def __init__(self, rows):
                self.rows = [bytes([0x45]) + bytes(19) + b"".join(port.to_bytes(2, "big") for port in row[:2]) + bytes(4) + row[2] for row in rows]
            __enter__ = lambda ear: ear
            __exit__ = settimeout = lambda *_: None

            def recv(self, _size):
                if not self.rows:
                    raise socket.timeout
                return self.rows.pop(0)
        with unittest.mock.patch.object(m, "echo_room", lambda _settings: room[0]), unittest.mock.patch.object(m.threading, "Thread") as later:
            self.assertEqual(m.echo_start()[0], 200)
            self.assertEqual(m.echo_start(), (409, "It is waiting for your call."))
            self.assertEqual(m.echo_view()["text"], "Waiting for your call to GB-Echo")
            run = lambda: later.call_args.kwargs["target"](*later.call_args.kwargs["args"])
            for rows, tone, says in (([packets[1]], "warn", "No call was heard in 2 minutes"), (packets[:2], "warn", "Your call was kept, but no echo came back"), (packets, "ok", "Kept at ")):
                m.hand_ear = lambda rows=rows: Ear(rows)
                run()
                self.assertEqual((m.echo_view()["tone"], m.echo_view()["running"]), (tone, False), m.echo_view())
                self.assertTrue(m.echo_view()["text"].startswith(says), m.echo_view())
                self.assertEqual(m.echo_start()[0], 200)
            m.hand_ear = unittest.mock.Mock(side_effect=OSError("no"))
            run()
            self.assertEqual(m.echo_view()["text"], "The call could not be kept: no")
        self.assertEqual(stat.S_IMODE(os.stat(m.ECHO_PATH).st_mode), 0o600)
        rows = m.log_view("echo").splitlines()
        self.assertEqual(rows[1:3], ["Echo call, YSF, GB-Echo", "YSF sliders: your voice as it comes" + HELPED])
        data = m.zlib.decompress(m.base64.b64decode("".join(rows[3:])))
        self.assertEqual([data[0], data[5:9], data[60], data[65:69]], [0, b"DMRD", 2, b"YSFD"])
        self.assertEqual([kind for _text, kind in told], ["info", "info", "info", "err"])

    def test_which_rooms_answer_with_an_echo(self):
        m = self.m
        for bridge, num, label, echo in ((m.YSF, "52", "GB-Echo", True), (m.P25, "22022", "US-PA Parrot", True), (m.P25, "9050", "Echolands", True), (m.P25, "9050", "W2ECR", False), (m.DSTAR, "ECHO", "", True), (m.M17, "1", "", True)):
            tune = {"net": bridge.name, "tg": num, "at": 0}
            use = types.SimpleNamespace(open=bridge.name, tune=tune)
            with unittest.mock.patch.multiple(m, look=lambda _s, use=use: use, spot=lambda *_, label=label: {"name": label}):
                self.assertEqual((m.echo_room({})[0], bool(m.echo_room({})[1])), (bridge, echo), (num, label))
                tune["net"] = "TGIF"
                self.assertEqual(m.echo_room({}), (None, ""))

    def test_the_voice_test_tells_each_network(self):
        m, says = self.m, {"link": "same: 100 of 100\n", "p25link": "same: 98 of 100\n", "m17link": None}
        for key in ("link", "nxlink", "p25link", "m17link"):
            write(m.program_path(key), "x", 0o755)
        job = {"running": False, "commits": {key: m.PROGRAMS[key]["commit"] + m.edits_id(m.PROGRAMS[key]) for key in says}}
        job["commits"]["nxlink"] = m.PROGRAMS["nxlink"]["commit"] + "-01234567"
        m.job_now, asked, told = lambda: job, [], []
        m._run = lambda cmd, timeout=0: asked.append(cmd) or says[next(key for key in says if m.program_path(key) == cmd[0])] if cmd[1:] == ["--test"] else None
        m.log_event = lambda text, kind="": told.append((text, kind))
        self.assertEqual(m.voice_view(), {"running": False, "rows": [], "at": 0})
        with unittest.mock.patch.object(m.threading, "Thread") as later:
            self.assertEqual(m.voice_test_start(), (200, "Testing the voice of each network. Nothing is sent."))
            self.assertEqual(m.voice_test_start(), (409, "The test is running."))
        self.assertTrue(m.system_view()["voice"]["running"])
        later.call_args.kwargs["target"]()
        got = m.voice_view()
        self.assertEqual([(row["name"], row["tone"], row["text"]) for row in got["rows"]], [
            ("YSF", "ok", "Passed. Every piece came back unchanged"), ("NXDN", "warn", "Not tested. Press Update on the Install card first"),
            ("P25", "bad", "Failed. 98 of 100 pieces came back unchanged"), ("D-Star", "", "Not installed"), ("M17", "bad", "Failed. The program stopped or took too long")])
        self.assertEqual((got["running"], got["at"] > 0, asked), (False, True, [[m.program_path(key), "--test"] for key in says]))
        self.assertEqual([kind for _text, kind in told], ["ok", "ok", "err", "ok", "err"])
        self.assertEqual(told[0][0], "Voice test, YSF: Passed. Every piece came back unchanged")
        job["running"] = True
        self.assertEqual(m.voice_test_start(), (409, "Wait until the install is done."))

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

    def test_it_installs_next_to_dvswitch_on_ports_of_its_own(self):
        write(self.path("units", "mmdvm_bridge.service"), "[Unit]\n")
        self.assertEqual(self.m.other_hotspot(), "")
        self.assertFalse({self.m.HOST_UDP, self.m.GATE_UDP} & {62030, 62031, 62032, 31100, 31103, 34001, 32001})
        self.assertNotEqual(self.m.HOST_UDP, self.m.GATE_UDP)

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


class OtherServices(Base):
    UP = {"asterisk.service": True, "allmon3.service": True, "analog_bridge.service": True, "mmdvm_bridge.service": True, "md380-emu.service": False, "p25gateway.service": None,
          "usrp2m17.service": True, "svxlink.service": None, "svxlink-usrp.service": True}

    def setUp(self):
        super().setUp()
        self.live = {}
        for name, at_boot in self.UP.items():
            self.put(name, "inactive" if at_boot is None else "active", at_boot)
        self.m._run = self.show
        self.m._systemctl = self.systemd
        self.broken = ""

    def put(self, name, state="active", at_boot=True):
        write(self.path("units", name), "[Unit]\n")
        self.live[name] = state
        os.makedirs(self.path("units", "multi-user.target.wants"), exist_ok=True)
        if at_boot:
            os.symlink("../" + name, self.path("units", "multi-user.target.wants", name))

    def show(self, args, timeout=10):
        return "\n\n".join("Id=%s\nLoadState=loaded\nActiveState=%s" % (name, self.live.get(name, "inactive")) for name in args[4:])

    def systemd(self, *args, timeout=0):
        self.calls.append(args)
        if args[0] == self.broken:
            return done(1, "", "no way")
        for name in [name for name in args[1:] if name in self.live]:
            link = self.path("units", "multi-user.target.wants", name)
            if args[0] == "disable" and os.path.lexists(link):
                os.unlink(link)
            if args[0] == "enable" and not os.path.lexists(link):
                os.symlink("../" + name, link)
            self.live[name] = {"disable": "inactive", "start": "active"}.get(args[0], self.live[name])
        return done()

    def rows(self, running=False):
        return {row["key"]: (row["on"], row["text"], row["tone"]) for row in self.m.others_view(running)}

    def test_each_one_goes_off_and_comes_back_as_it_was(self):
        want = {"asl3": ["asterisk.service"], "allmon3": ["allmon3.service"], "dvswitch": ["analog_bridge.service", "mmdvm_bridge.service", "md380-emu.service"],
                "usrp2m17": ["usrp2m17.service"], "svxlink": ["svxlink-usrp.service"]}
        self.assertEqual([*self.m.OTHERS], [*want])
        before, rows = dict(self.live), self.rows()
        self.assertEqual({key: row[0] for key, row in rows.items()}, dict.fromkeys(want, True))
        self.assertEqual(rows["dvswitch"][1:], ("3 services running", "ok"))
        for key, units in want.items():
            name = self.m.OTHERS[key].name
            self.calls.clear()
            self.assertEqual(self.m.other_switch(key, False), (200, name + " is off."))
            self.assertEqual(self.calls, [("disable", "--now", *units)])
            self.assertEqual((self.rows()[key], self.rows(True)["dvswitch"][1]), ((False, "Off", "off"), "Off while the hotspot runs" if key in ("dvswitch", "usrp2m17", "svxlink") else "3 services running"))
            self.assertEqual(self.m.other_switch(key, False), (200, name + " is already off."))
        self.assertEqual({name for name, state in self.live.items() if state == "active"}, set())
        for key, units in want.items():
            self.calls.clear()
            self.assertEqual(self.m.other_switch(key, True)[1], self.m.OTHERS[key].name + " is on.")
            self.assertEqual(self.calls, [("enable", *[name for name in units if self.UP[name]]), ("start", *units)])
            self.assertFalse(os.path.exists(self.m.OTHERS[key].path))
        self.assertEqual((self.live, self.rows()), (before, rows))

    def test_one_that_was_stopped_but_starts_with_the_pi(self):
        self.live["asterisk.service"] = "inactive"
        self.assertEqual(self.rows()["asl3"], (True, "Stopped", "bad"))
        self.m.other_switch("asl3", False)
        self.assertEqual(self.rows()["asl3"], (False, "Off", "off"))
        self.m.other_switch("asl3", True)
        self.assertEqual(self.live["asterisk.service"], "active")

    def test_a_failure_shows_which_service_it_is(self):
        self.live["mmdvm_bridge.service"] = "failed"
        self.assertEqual(self.rows()["dvswitch"], (True, "mmdvm_bridge: Failed", "bad"))
        self.live["asterisk.service"] = "failed"
        self.assertEqual(self.rows()["asl3"][1:], ("Failed", "bad"))

    def test_one_that_was_off_already(self):
        for name in ("allmon3.service", "svxlink-usrp.service"):
            self.systemd("disable", "--now", name)
        self.calls.clear()
        self.assertEqual(self.m.other_switch("allmon3", True), (200, "Allmon3 is on."))
        self.assertEqual(self.calls, [("enable", "allmon3.service"), ("start", "allmon3.service")])
        code, said = self.m.other_switch("svxlink", True)
        self.assertEqual((code, len(self.calls)), (409, 2))
        self.assertIn("which of its services to start: svxlink, svxlink-usrp.", said)

    def test_dvswitch_stays_off_beside_the_hotspot(self):
        self.fill()
        self.installed()
        self.m.other_switch("dvswitch", False)
        units, state = self.m.units_state, {"active": "active"}
        self.m.units_state = lambda: {name: dict(row, **state) for name, row in units().items()}
        self.calls.clear()
        self.assertEqual(self.m.other_switch("dvswitch", True), (409, "DVSwitch can't run beside the hotspot. Press Transmit off on the Gateway tab first."))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.m.other_switch("asl3", False)[0], 200)
        state["active"] = "inactive"
        self.assertEqual(self.m.other_switch("dvswitch", True), (200, "DVSwitch is on. Transmit on turns it off again."))
        self.calls.clear()
        self.m.service_action("mmdvmhost.service", "start")
        self.assertEqual(self.calls[0], ("disable", "--now", "analog_bridge.service", "mmdvm_bridge.service", "md380-emu.service"))

    def test_what_systemd_refuses_is_told(self):
        self.broken = "disable"
        self.assertEqual(self.m.other_switch("asl3", False), (500, "ASL3 could not be turned off (asterisk): no way"))
        self.assertTrue(self.rows()["asl3"][0])
        self.broken = ""
        self.m.other_switch("asl3", False)
        self.broken = "start"
        self.assertEqual(self.m.other_switch("asl3", True), (500, "ASL3 could not be turned back on (start asterisk): no way"))

    def test_only_these_and_only_what_is_there(self):
        for key, on in (("ssh", False), ("asterisk.service", False), (None, True), (["asl3"], True), ("asl3", "off"), ("asl3", 0), ("asl3", None)):
            self.assertEqual(self.m.other_switch(key, on)[0], 400)
        for name in self.live:
            if name != "asterisk.service":
                os.unlink(self.path("units", name))
        self.assertEqual({key: row[1] for key, row in self.rows().items()}, {"asl3": "Running", "allmon3": "Not installed", "dvswitch": "Not installed", "usrp2m17": "Not installed", "svxlink": "Not installed"})
        self.assertEqual(self.m.other_switch("allmon3", True), (409, "Allmon3 is not installed on this Pi."))
        self.assertEqual(self.calls, [])
        os.unlink(self.path("units", "asterisk.service"))
        self.assertEqual(self.m.others_view(False), [])
        self.assertNotIn("Other services", self.m.log_all())

    def test_removing_the_page_brings_them_back_and_a_reset_does_not(self):
        for key in self.m.OTHERS:
            self.m.other_switch(key, False)
        self.assertIn("Other services: ASL3 off, Allmon3 off, DVSwitch off", self.m.log_all())
        self.m.remove_hotspot(lambda text: None)
        self.assertEqual({key: row[0] for key, row in self.rows().items()}, {"asl3": False, "allmon3": False, "dvswitch": True, "usrp2m17": False, "svxlink": False})
        self.m.others_back(lambda text: None)
        self.assertEqual({row[0] for row in self.rows().values()}, {True})
        self.calls.clear()
        self.m.others_back(lambda text: None)
        self.assertEqual(self.calls, [])

    def test_the_hotspot_leaves_the_others_alone(self):
        self.fill()
        self.installed()
        self.m.save_settings({"radio": {"cc": 2}})
        off = [name for args in self.calls if args[0] == "disable" for name in args[2:]]
        self.assertEqual(off, ["analog_bridge.service", "mmdvm_bridge.service", "md380-emu.service"])

    def test_the_services_are_the_suite_s_own(self):
        newest = sorted(glob.glob(os.path.join(ROOT, "44helper_v*.py")), key=lambda p: [int(n) for n in re.findall(r"\d+", os.path.basename(p))[1:4]])[-1]
        text = read(newest)
        suite = {key: set(ast.literal_eval("[%s]" % units)) for key, units in re.findall(r'"key": "(\w+)", "name".*?"units": \[([^]]*)\]', text, re.S)}
        mine = {key: set(other.units) for key, other in self.m.OTHERS.items()}
        self.assertEqual(mine["asl3"] | mine["allmon3"], suite["asl3"])
        self.assertEqual((mine["usrp2m17"], mine["svxlink"] - {"svxreflector.service"}), (suite["usrp2m17"], suite["svx"]))
        self.assertTrue(suite["dvs"] <= mine["dvswitch"] and '"svxreflector.service"' in text)
        self.assertFalse(set().union(*mine.values()) & {*self.m.HOTSPOT_UNITS, *self.m.BRIDGE_UNITS, self.m.SERVICE_NAME})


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
        self.older()
        self.units = {}
        self.m.units_state = lambda: self.units
        self.read_log, self.m.Watch.read = self.m.Watch.read, lambda watch, args: None

    def up(self, host="active", net="active"):
        for name, state in (("mmdvmhost.service", host), ("dmrgateway.service", net)):
            self.units[name] = {"found": True, "active": state, "text": state, "tone": "", "enabled": True}

    def feed(self, unit, *lines):
        for i, line in enumerate(lines):
            self.m.WATCH.feed(unit, time.time() + i / 1000, line)

    def test_steps_from_nothing_to_running(self):
        s = self.m.status_view()
        self.assertEqual((s["host"]["text"], s["nets"][0]["text"], s["next"]), ("Not installed", "Needs its password", "Press Install on the Edit tab to build the hotspot programs."))
        self.assertEqual([x["state"] for x in s["install"]["steps"]], ["wait", "", "", "", ""])
        self.assertFalse(s["install"]["reset"])
        self.installed()
        s = self.m.status_view()
        self.assertEqual(s["next"], "Add your call sign, your DMR ID and your BrandMeister hotspot password on the Edit tab to go on the air.")
        self.assertFalse(s["onpath"])
        self.assertEqual([x["state"] for x in s["install"]["steps"]], ["wait", "ok", "ok", "ok", "wait"])
        self.fill()
        s = self.m.status_view()
        self.assertIn("Plug the DM-1701 into the Pi", s["next"])
        self.assertTrue(s["onpath"])
        self.plug_in()
        self.up()
        s = self.m.status_view()
        self.assertFalse(s["onpath"])
        self.assertEqual((s["next"], s["host"]["text"], s["host"]["tone"], s["call"], s["id"]), ("", "Hotspot running", "ok", "N0CALL", "123456707"))

    def test_calls(self):
        self.installed()
        self.fill()
        self.plug_in()
        self.up()
        self.feed("mmdvmhost.service", *HEARD)
        s = self.m.status_view()
        self.assertEqual(s["firmware"], "RadioFoundry DM-1701 1.9.0")
        self.assertEqual((s["now"]["way"], s["now"]["from"], s["now"]["place"]), ("out", "3112345", {"net": "BrandMeister", "tg": "91", "name": "Worldwide"}))
        self.assertEqual((s["last"]["way"], s["last"]["from"], s["last"]["secs"], s["today"]["ber"]), ("in", "N0CALL", 3.6, 0.4))
        self.feed("mmdvmhost.service", ENDED)
        s = self.m.status_view()
        self.assertIsNone(s["now"])
        self.assertEqual((s["today"]["sent"], s["today"]["longest"], s["today"]["calls"], s["last"]["loss"]), (40.0, 40.0, 2, 2.0))
        self.assertEqual([(c["from"], c["way"], c["secs"]) for c in s["calls"]], [("3112345", "out", 40.0), ("N0CALL", "in", 3.6)])

    def test_a_lost_handheld_is_told_until_a_call_ends_well(self):
        self.installed()
        self.two()
        self.plug_in()
        self.up()
        lost = lambda: self.m.status_view()["lost"]
        say = lambda at, words: self.m.WATCH.feed("mmdvmhost.service", at, "M: 2026-12-28 09:29:37.000 DMR Slot 2, " + words)
        now = time.time()
        self.assertIsNone(lost())
        say(now - 60, "received RF voice header from 1234567 to TG 9")
        self.assertIsNone(lost())
        say(now - 58, "RF voice transmission lost from 1234567 to TG 9, 1.1 seconds, BER: 7.0%")
        self.assertEqual(lost(), {"at": now - 60, "secs": 1.1})
        self.assertTrue(self.m.status_view()["last"]["cut"])
        self.assertRegex(self.m.log_view("all"), r"\nHandheld: last keyed up on TG 9 at [0-9:]{8}, signal lost after 1\.1 seconds\n")
        say(now - 56, "received network voice header from 9990 to TG 9")
        say(now - 54, "network watchdog has expired, 2.6 seconds, 55% packet loss, BER: 1.4%")
        self.assertFalse(self.m.status_view()["last"]["cut"])
        self.assertEqual(lost()["secs"], 1.1)
        self.up(host="inactive")
        self.assertIsNone(lost())
        self.up()
        say(now - 30, "received RF voice header from 1234567 to TG 9")
        self.assertRegex(self.m.log_view("all"), r"\nHandheld: last keyed up on TG 9 at [0-9:]{8}\n")
        say(now - 25, "received RF end of voice transmission from 1234567 to TG 9, 4.6 seconds, BER: 0.1%")
        self.assertIsNone(lost())
        say(now - 20, "RF voice transmission lost from 1234567 to TG 9, 2.8 seconds, BER: 6.7%")
        self.assertEqual(lost()["secs"], 2.8)
        self.m.LOST_SEC = 10
        self.assertIsNone(lost())

    def call(self, at, way, who, to):
        head = "M: 2026-12-27 12:00:05.000 DMR Slot 2, received %s " % way
        self.m.WATCH.feed("mmdvmhost.service", at, head + "voice header from %s to %s" % (who, to))
        self.m.WATCH.feed("mmdvmhost.service", at + 0.01, head + "end of voice transmission from %s to %s, 0.1 seconds" % (who, to))

    def test_the_picked_talkgroup_and_the_handheld_s_own(self):
        self.installed()
        self.two()
        self.plug_in()
        self.up()
        tune = lambda: {k: v for k, v in self.m.status_view()["tune"].items() if k in ("net", "tg", "pending", "off", "dial")}
        self.assertEqual(tune(), {"net": "", "tg": "", "pending": False, "off": False, "dial": None})
        self.call(time.time(), "RF", "1234567", "TG 9")
        self.m.tune({"net": "TGIF", "tg": "31665"})
        self.assertEqual(tune(), {"net": "TGIF", "tg": "31665", "pending": True, "off": False, "dial": None})
        self.call(time.time(), "RF", "1234567", "TG 9")
        self.assertFalse(tune()["pending"])
        self.call(time.time(), "RF", "1234567", "TG 5000777")
        self.assertEqual(tune()["dial"], {"net": "TGIF", "tg": "777", "name": ""})
        keyed = lambda: self.m.status_view()["tune"]["keyed"]
        self.assertEqual(keyed()["on"], "TG 5000777")
        self.assertRegex(self.m.log_view("all"), r"\nHandheld: last keyed up on TG 5000777 at [0-9:]{8}\n")
        self.call(time.time(), "RF", "1234567", "9990")
        self.assertEqual(tune()["dial"], {"net": "BrandMeister", "tg": "9990#", "name": "Parrot (echo test)"})
        self.assertEqual(keyed()["on"], "Private 9990")
        self.call(time.time(), "network", "3112345", "TG 9")
        self.m.tune({"net": "BrandMeister", "tg": "3100"})
        self.assertEqual((tune()["pending"], tune()["dial"], keyed()["on"]), (True, None, "Private 9990"))
        self.call(time.time(), "network", "3112345", "TG 9")
        self.assertFalse(tune()["pending"])
        self.assertEqual([(c["place"]["net"], c["place"]["tg"]) for c in self.m.status_view()["calls"]],
                         [("BrandMeister", "3100"), ("TGIF", "31665"), ("BrandMeister", "9990#"), ("TGIF", "777"), ("TGIF", "31665"), ("BrandMeister", "9")])
        self.m.tune({"off": True})
        self.assertEqual(tune(), {"net": "BrandMeister", "tg": "4000", "pending": True, "off": True, "dial": None})

    def test_transmit_off(self):
        self.installed()
        self.fill()
        self.plug_in()
        self.up()
        self.assertTrue(self.m.status_view()["host"]["on"])
        self.assertEqual(self.m.service_action("mmdvmhost.service", "stop"), (200, "Stopped."))
        self.up(host="inactive")
        s = self.m.status_view()
        self.assertEqual((s["host"]["on"], s["nets"][0]["text"], s["next"], s["onpath"]),
                         (False, "Signing in", "Transmit is off. Press Transmit on on the Gateway tab to go back on the air.", True))

    def test_a_call_with_no_end_does_not_stay(self):
        self.up()
        self.m.WATCH.feed("mmdvmhost.service", time.time() - 500, HEARD[3])
        self.assertIsNone(self.m.WATCH.refresh(180)["now"])

    def test_yesterday_does_not_count(self):
        self.m.WATCH.feed("mmdvmhost.service", time.time() - 86400, ENDED)
        self.assertEqual(self.m.WATCH.refresh(180)["today"]["calls"], 0)

    def test_sign_in_state(self):
        self.two()
        self.up()
        stamp = "M: 2026-12-27 12:00:00.000 "
        for line, state in (("DMRGateway-20260101 is starting", "wait"), ("BrandMeister, Opening DMR Network", "wait"),
                            ("BrandMeister, Login to the master has failed, retrying network ...", "bad"),
                            ("BrandMeister, Closing DMR Network", "bad"), ("BrandMeister, Opening DMR Network", "bad"),
                            ("BrandMeister, Logged into the master successfully", "ok"),
                            ("BrandMeister, Connection to the master has timed out, retrying connection", "bad")):
            self.feed("dmrgateway.service", stamp + line)
            nets = self.m.status_view()["nets"]
            self.assertEqual((nets[0]["state"], nets[1]["state"]), (state, "wait"), line)
        self.feed("dmrgateway.service", stamp + "TGIF, Logged into the master successfully", stamp + "Elsewhere, Logged into the master successfully")
        self.assertEqual([(n["name"], n["state"], n["used"]) for n in self.m.status_view()["nets"]], [("BrandMeister", "bad", True), ("TGIF", "ok", True), ("DMR2YSF", "off", False), ("DMR2NXDN", "off", False), ("DMR2P25", "off", False), ("DMR2DSTAR", "off", False), ("DMR2M17", "off", False)])
        self.net("TGIF", on=False)
        self.assertEqual(self.m.status_view()["nets"][1]["text"], "Off")
        self.net("TGIF", on=True)
        self.feed("dmrgateway.service", stamp + "DMRGateway-20260101 is starting")
        self.assertEqual({n["state"] for n in self.m.status_view()["nets"][:2]}, {"wait"})
        self.up(net="inactive")
        self.assertEqual([n["text"] for n in self.m.status_view()["nets"]], ["Stopped", "Stopped", "Off", "Off", "Off", "Off", "Off"])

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

    def test_a_connection_that_keeps_dropping_says_why(self):
        self.two()
        self.m.units_state = lambda: {"dmrgateway.service": {"active": "active"}}
        now = time.time()

        def text(name="TGIF"):
            return next(net["text"] for net in self.m.net_states(self.m.look(self.m.settings_now()), self.m.units_state(), self.m.WATCH.refresh(180)) if net["name"] == name)
        self.m.WATCH.read = lambda args: None
        for n in range(self.m.DROPS_TOLD):
            self.m.WATCH.feed("dmrgateway.service", now - 1000 + n, "M: 2026-12-27 12:00:00.000 TGIF, Logged into the master successfully")
            self.m.WATCH.feed("dmrgateway.service", now - 1000 + n, "W: 2026-12-27 12:00:00.000 TGIF, Login to the master has failed, retrying login ...")
        self.assertIn("refused", text())
        for n in range(self.m.DROPS_TOLD):
            self.m.WATCH.feed("dmrgateway.service", now - 60 + n, "M: 2026-12-27 12:00:00.000 DMRGateway-20260101 is starting")
            self.m.WATCH.feed("dmrgateway.service", now - 60 + n, "M: 2026-12-27 12:00:00.000 TGIF, Logged into the master successfully")
            self.m.WATCH.feed("dmrgateway.service", now - 60 + n, "M: 2026-12-27 12:00:00.000 BrandMeister, Logged into the master successfully")
            self.assertEqual(text(), "Signed in")
            self.m.WATCH.feed("dmrgateway.service", now - 60 + n, "W: 2026-12-27 12:00:00.000 TGIF, Connection to the master has timed out, retrying connection")
        self.assertIn("same DMR ID and hotspot number", text())
        self.assertEqual((text("BrandMeister"), len(self.m.WATCH.drops["TGIF"])), ("Signed in", self.m.DROPS_TOLD))

    def test_a_line_that_drops_is_not_blamed_on_the_dmr_id(self):
        self.two()
        self.m.units_state = lambda: {"dmrgateway.service": {"active": "active"}}
        self.m.WATCH.read = lambda args: None
        now = time.time()
        for n in range(self.m.DROPS_TOLD):
            for late, name in ((0, "TGIF"), (9, "BrandMeister")):
                self.m.WATCH.feed("dmrgateway.service", now - 800 + 200 * n + late, "W: 2026-12-28 13:46:58.000 %s, Connection to the master has timed out, retrying connection" % name)
                self.m.WATCH.feed("dmrgateway.service", now - 800 + 200 * n + late + 10, "M: 2026-12-28 13:47:08.000 %s, Logged into the master successfully" % name)
        for name, at in ((name, now - 100 + late) for late, name in ((0, "TGIF"), (9, "BrandMeister"))):
            self.m.WATCH.feed("dmrgateway.service", at, "W: 2026-12-28 13:46:58.000 %s, Connection to the master has timed out, retrying connection" % name)
            self.m.WATCH.feed("dmrgateway.service", at + 10, "M: 2026-12-28 13:47:08.000 %s, Logged into the master successfully" % name)
        self.assertEqual([len(self.m.WATCH.drops[name]) for name in ("TGIF", "BrandMeister")], [self.m.DROPS_TOLD] * 2)
        self.assertEqual({net["text"] for net in self.m.net_states(self.m.look(self.m.settings_now()), self.m.units_state(), self.m.WATCH.refresh(180)) if net["used"]}, {"Signed in"})

    def test_copy_all_has_the_three_logs_and_the_network_states(self):
        self.two()
        self.installed()
        self.m.tune({"net": "TGIF", "tg": "9050"})
        said = {"mmdvmhost.service": "DMR Slot 2, received RF voice header", "dmrgateway.service": "Password: " + WORD}
        self.m._run = lambda cmd, timeout=0: json.dumps({"MESSAGE": said[cmd[cmd.index("-u") + 1]], "__REALTIME_TIMESTAMP": "1"}) if cmd[0] == "journalctl" else ""
        self.m.units_state = lambda: {name: {"active": "active"} for name in ("mmdvmhost.service", "dmrgateway.service")}
        self.m.WATCH.read = lambda args: None
        self.m.WATCH.feed("dmrgateway.service", time.time(), "M: 2026-12-27 12:00:00.000 BrandMeister, Logged into the master successfully")
        text = self.m.log_view("all")
        heads = [line for line in text.splitlines() if line.startswith("== ")]
        self.assertEqual(heads, ["== Network states ==", "== Last Heard states ==", "== Radio log ==", "== Networks log ==", "== This page's log =="])
        for words in ("DMR_1701_Gateway " + self.m.VERSION, "TG 9 is TG 9050 on TGIF, picked at ", "Handheld: no key-up heard yet", "Network in use: TGIF", "BrandMeister: Signed in since ", ", quiet\n",
                      "TGIF: Signing in\n", "received RF voice header", "Password: (hidden)", "Talkgroup: TG 9050 on TGIF", "Read only while the Last heard list is on the screen."):
            self.assertIn(words, text)
        self.assertNotIn(WORD, text)
        with unittest.mock.patch.object(self.m.CALLERS, "on", lambda: True), unittest.mock.patch.object(self.m, "start_feeds"):
            self.m.heard_step()
            self.assertIn("== Last Heard states ==\nBrandMeister: Connecting\nTGIF: Connecting\n", self.m.log_view("all"))

    def journal(self, answers):
        asked = []

        def run(cmd, timeout=0):
            if cmd[0] != "journalctl":
                return ""
            asked.append(cmd[cmd.index("--output-fields=MESSAGE,_SYSTEMD_UNIT") + 1:])
            return answers(asked[-1])
        self.m._run = run
        self.m.Watch.read = self.read_log
        return asked

    def test_a_name_that_is_not_found_is_told_with_what_it_stops(self):
        self.two()
        self.installed()
        self.up()
        self.feed("dmrgateway.service", "E: 2026-12-28 12:00:00.000 TGIF, Could not lookup the address of the master")

        def text():
            return {n["name"]: n["text"] for n in self.m.status_view()["nets"]}["TGIF"]
        self.assertTrue(text().endswith("It is tried again every 10 seconds. The other networks go on without it."), text())
        self.m.job_save(dict(self.m._job_blank(), commits={"net": self.m.PROGRAMS["net"]["commit"]}))
        self.assertIn("The other networks cannot stay signed in until it is found. Update on the Install card, on the Edit tab", text())
        self.net("BrandMeister", on=False)
        self.feed("dmrgateway.service", "E: 2026-12-28 12:00:00.000 TGIF, Could not lookup the address of the master")
        self.assertTrue(text().endswith("It is tried again every 10 seconds."), text())

    def test_an_empty_log_is_searched_once(self):
        rows = []
        asked = self.journal(lambda args: None if "-g" in args else "\n".join(rows))
        now = [1000000.7]
        with unittest.mock.patch.object(self.m.time, "time", lambda: now[0]):
            watch = self.m.Watch()
            for step in (0, 3, 3, -500):
                now[0] += step
                watch.polled = 0
                watch.refresh(180)
            self.assertEqual([args[0] for args in asked], ["-b", "-b", "-n", "--since=@1000000", "--since=@1000000", "--since=@999506"])
            rows.append(json.dumps({"MESSAGE": STARTING, "_SYSTEMD_UNIT": "mmdvmhost.service", "__REALTIME_TIMESTAMP": "999507000000", "__CURSOR": "s=1"}))
            for want in ("--since=@999506", "--after-cursor=s=1"):
                watch.polled = 0
                watch.refresh(180)
                self.assertEqual(asked[-1], [want])
            self.assertFalse(watch.ready)

    def test_a_log_that_cannot_be_read_is_tried_again(self):
        asked = self.journal(lambda args: None)
        watch = self.m.Watch()
        for _ in range(2):
            watch.polled = 0
            watch.refresh(180)
        self.assertEqual([args[0] for args in asked], ["-b", "-b", "-n"] * 2)
        self.assertEqual(self.m.log_view("radio"), "The system log could not be read.")

    def test_a_line_that_is_not_plain_text_is_shown(self):
        self.journal(lambda args: "\n".join(json.dumps({"MESSAGE": said, "__REALTIME_TIMESTAMP": "1"}) for said in (list(b"caf\xc3\xa9 \xff"), None, "plain")) + "\nnot json")
        self.assertEqual([line[10:] for line in self.m.log_view("radio").splitlines()], ["caf\u00e9 \ufffd", "plain"])

    def test_every_log_hides_the_password(self):
        self.fill()
        self.m.log_event("It broke on " + WORD)
        self.assertIn("It broke on (hidden)", self.m.log_view("page"))
        self.assertNotIn(WORD, self.m.log_view("page"))

    def test_log_hides_the_password(self):
        self.fill()
        self.net("TGIF", password=WORD + "-longer")
        row = json.dumps({"MESSAGE": "I: 2026-12-27 12:00:00.000 Password: " + WORD + "-longer, Password: " + WORD, "__REALTIME_TIMESTAMP": "1"})
        self.m._run = lambda cmd, timeout=0: row
        text = self.m.log_view("networks")
        self.assertIn("Password: (hidden), Password: (hidden)", text)
        self.assertNotIn(WORD, text)
        self.assertIsNone(self.m.log_view("../etc/shadow"))


STUB_MAKE = """#!/bin/sh
all="$*"
while [ $# -gt 0 ]; do case "$1" in -C) cd "$2"; shift;; -n) plan=1;; esac; shift; done
name=$(basename "$PWD")
case "$PWD" in */DMR2DSTAR/DMR2M17) name=DMR2DSTAR;; esac
made=$name
if [ "$name" = DStarGateway ]; then made=DStarGateway/dstargateway; mkdir -p DStarGateway; fi
echo "c++ -O2 -c -o one.o one.cpp"
echo "c++ -O2 -c -o two.o two.cpp"
echo "c++ one.o two.o -o $name"
if [ "$plan" ]; then exit 0; fi
if [ -e "$DG_TMP/wait-$name" ]; then sleep 2.5; fi
if [ -e "$DG_TMP/fail-$name" ]; then echo "error: no"; exit 2; fi
if [ -e "$DG_TMP/oom-$name" ]; then echo "c++: fatal error: Killed signal terminated program cc1plus"; exit 2; fi
if [ -e "$DG_TMP/slow-$name" ]; then sleep 60; fi
[ -e DMRNetwork.cpp ] && cat DMRNetwork.h DMRNetwork.cpp Conf.h Conf.cpp DMRGateway.cpp >> "$DG_TMP/made" 2> /dev/null
printf '#!/bin/sh\\necho "%s version 1"\\n' "$name" > "$made"
chmod +x "$made"
echo "$name $all" >> "$DG_TMP/made"
"""
STUB_DPKG_TOOL = """#!/bin/sh
case "$*" in
  --audit) [ -e "$DG_TMP/cut-off" ] && echo "g++ is half configured";;
  *--configure*) rm -f "$DG_TMP/cut-off"; echo "$*" >> "$DG_TMP/mended";;
esac
exit 0
"""
STUB_DPKG = "#!/bin/sh\nfor p in g++ make git ca-certificates libmosquitto-dev nlohmann-json3-dev mosquitto; do [ -e \"$DG_TMP/no-packages\" ] || echo \"$p ii \"; done\n"

STUB_GIT = """#!/bin/sh
case " $* " in *" fetch "*)
  echo "$*" >> "$DG_TMP/fetched"
  n=$(cat "$DG_TMP/drops" 2>/dev/null || echo 0)
  ok=$(cat "$DG_TMP/let" 2>/dev/null || echo 0)
  if [ "$ok" -gt 0 ]; then echo $((ok - 1)) > "$DG_TMP/let"
  elif [ "$n" -gt 0 ]; then echo $((n - 1)) > "$DG_TMP/drops"; echo "fatal: unable to access 'https://github.com/': Could not resolve host: github.com" >&2; exit 128; fi;;
esac
exec %s "$@"
"""
STUB_APT = """#!/bin/sh
echo "$*" >> "$DG_TMP/apt"
case " $* " in *" --download-only "*)
  if [ -e "$DG_TMP/old-list" ]; then echo "Err:1 http://deb.debian.org trixie/main g++ 404  Not Found [IP: 1.2.3.4 80]"; exit 100; fi
  n=$(cat "$DG_TMP/drops" 2>/dev/null || echo 0)
  if [ "$n" -gt 0 ]; then echo $((n - 1)) > "$DG_TMP/drops"; echo "E: Failed to fetch http://deb.debian.org/g++.deb  Connection timed out"; exit 100; fi;;
 *" update "*) rm -f "$DG_TMP/old-list";;
 *) if [ -e "$DG_TMP/apt-drops" ]; then rm "$DG_TMP/apt-drops"; echo "E: Unable to fetch some archives, maybe run apt-get update"; exit 100; fi;;
esac
"""


class Install(Base):
    def setUp(self):
        super().setUp()
        self.older()
        os.chmod(self.tmp, 0o755)
        for name, text in (("make", STUB_MAKE), ("dpkg-query", STUB_DPKG),
                           ("apt-get", "#!/bin/sh\necho \"$*\" >> \"$DG_TMP/apt\"\n[ ! -e \"$DG_TMP/apt-fails\" ]\n"),
                           ("dpkg", STUB_DPKG_TOOL)):
            write(self.path("bin", name), text, 0o755)
        os.environ["PATH"] = self.path("bin") + ":" + os.environ["PATH"]
        os.environ["DG_TMP"] = self.tmp
        write(self.path("made"), "", 0o666)
        self.commits = {}
        self.git = shutil.which("git")
        for key, prog in self.m.PROGRAMS.items():
            src = self.path("origin", prog["name"])
            home = os.path.join(src, prog.get("folder", ""))
            os.makedirs(home)
            git = self.repo(src)
            write(os.path.join(home, "main.cpp"), "x")
            for name in prog.get("files", ()):
                write(os.path.join(home, name), "theirs")
            for part in prog.get("parts", ()) if not os.path.exists(self.path("origin", "op25")) else ():
                self.beside(part, "lib.cc")
            if "edits" in prog:
                os.makedirs(home, exist_ok=True)
                for name, edits in prog["edits"]:
                    if not name.startswith(self.m.OP25_PATH):
                        write(os.path.join(home, name), "/" + "/ one %s\n%s\n" % (name, "\n".join(old for old, _new in edits)))
            self.commits[key] = self.committed(prog, git, src)
        for key in self.commits:
            self.commits[key] += self.m.edits_id(self.m.PROGRAMS[key])
        self.both = {key: self.commits[key] for key in self.m.HOTSPOT_KEYS}
        self.m.RETRY_SEC, self.m.SLOW_WAITS, self.m.RAM_BUILD_MB, self.m.RAM_DIR = 0, (0,), 10 ** 9, self.path("shm")
        self.m._gh_fetch_impl = lambda url, limit, head=None: ROOM_LIST if url == self.m.YSF.url else b""
        self.signals = [(s, signal.getsignal(s)) for s in (signal.SIGTERM, signal.SIGINT)]
        self.addCleanup(lambda: [signal.signal(s, h) for s, h in self.signals])

    def repo(self, src):
        git = ["git", "-C", src, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run([*git, "init", "-q"], check=True)
        return git

    def committed(self, prog, git, src):
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
        subprocess.run([*git, "config", "uploadpack.allowAnySHA1InWant", "true"], check=True)
        subprocess.run([*git, "config", "uploadpack.allowFilter", "true"], check=True)
        self.assertRegex(prog["commit"], "^[0-9a-f]{40}$")
        prog.update(url="file://" + src, commit=subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip())
        if os.geteuid() == 0:
            who = pwd.getpwnam("nobody")
            for folder, _dirs, files in os.walk(src):
                for name in [folder] + [os.path.join(folder, f) for f in files]:
                    os.chown(name, who.pw_uid, who.pw_gid)
        return prog["commit"]

    def beside(self, part, *names):
        src = self.path("origin", part["name"])
        os.makedirs(os.path.join(src, part["folder"]))
        git = self.repo(src)
        for name in names:
            write(os.path.join(src, part["folder"], name), "x")
        self.op25 = ["\n".join(old for old, _new in edits) + "\n" for name, edits in self.m.DSTARLINK_EDITS if name.startswith(self.m.OP25_PATH)] + ["x"]
        rounding, self.rounded = [edit + "\n" for name, edits in self.m.P25LINK_EDITS if name.endswith("/qnt_sub.cc") for edit in edits[0]]
        os.makedirs(os.path.join(src, part["folder"], "imbe_vocoder"))
        for name, text in zip(("ambe.c", "ambe_encoder.cc", "imbe_vocoder/qnt_sub.cc"), self.op25[:2] + [rounding]):
            write(os.path.join(src, part["folder"], name), text)
        part["only"] = r"/(?:lib|ambe(?:_encoder)?|imbe_vocoder/qnt_sub)\.cc?$"
        self.committed(part, git, src)

    def out(self, step):
        return self.m._job_log(self.m.step_log(step))

    def steps(self):
        return {x["key"]: x["state"] for x in self.m.job_steps(self.m.job_now(), self.m.find_radio(), {})}

    def test_a_new_install_builds_all_four_programs(self):
        self.m.default_settings = self.fresh
        self.assertEqual(self.m.hotspot_job("install"), 0)
        self.assertEqual(self.m.job_now()["commits"], {key: self.commits[key] for key in self.m.HOTSPOT_KEYS + self.m.YSF.keys})
        self.assertEqual(self.steps(), {"radio": "wait", "tools": "ok", "host": "ok", "net": "ok", "ysf": "ok", "link": "ok", "boot": "wait"})
        self.assertTrue(self.m.hotspot_complete() and self.m.bridge_ready(self.m.YSF))
        self.assertEqual(sorted(os.listdir(self.path("units"))), sorted(self.m.HOTSPOT_UNITS + self.m.YSF.units))

    def test_nxdn_turned_on_later_builds_only_its_own_programs(self):
        self.m.default_settings = self.fresh
        self.assertEqual(self.m.hotspot_job("install"), 0)
        made = {key: os.stat(self.m.program_path(key)).st_mtime_ns for key in self.m.HOTSPOT_KEYS + self.m.YSF.keys}
        self.assertIn("DMR2NXDN is on.", self.m.save_net({"action": "save", "was": "DMR2NXDN", "net": {"on": True}})[1])
        self.assertTrue(self.m.status_view()["install"]["update"])
        self.assertEqual(self.m.hotspot_job("update"), 0)
        self.assertEqual(self.m.job_now()["commits"], {key: self.commits[key] for key in self.m.HOTSPOT_KEYS + self.m.YSF.keys + self.m.NXDN.keys})
        self.assertEqual(self.steps(), {"radio": "wait", "tools": "ok", "host": "ok", "net": "ok", "ysf": "ok", "link": "ok", "nxdn": "ok", "nxlink": "ok", "boot": "wait"})
        self.assertEqual({key: os.stat(self.m.program_path(key)).st_mtime_ns for key in made}, made)
        self.assertEqual(sorted(os.listdir(self.path("units"))), sorted(self.m.HOTSPOT_UNITS + self.m.YSF.units + self.m.NXDN.units))
        self.assertTrue(self.m.bridge_ready(self.m.NXDN))
        self.assertFalse(self.m.status_view()["install"]["update"])

    def test_p25_is_built_with_the_voice_coder_beside_it(self):
        self.m.default_settings = self.fresh
        self.assertEqual(self.m.hotspot_job("install"), 0)
        self.assertIn("DMR2P25 is on.", self.m.save_net({"action": "save", "was": "DMR2P25", "net": {"on": True}})[1])
        write(self.path("bin", "make"), STUB_MAKE.replace("#!/bin/sh\n", "#!/bin/sh\nfor a in \"$@\"; do case \"$a\" in */DMR2P25/DMR2P25) cat \"$a/MBEVocoder.h\" > \"$DG_TMP/made\"; cd \"$a/../../op25/op25/gr-op25_repeater/lib\"; cat *.c* imbe_vocoder/* >> \"$DG_TMP/made\"; cd \"$OLDPWD\";; esac; done\n", 1), 0o755)
        for how in ("whole", "pieces"):
            if how == "pieces":
                self.m.slow_set("on")
            write(self.path("made"), "", 0o666)
            os.path.exists(self.m.program_path("p25link")) and os.unlink(self.m.program_path("p25link"))
            self.assertEqual(self.m.hotspot_job("update"), 0, self.out("p25link"))
            self.assertTrue(read(self.path("made")).startswith(self.m.P25_VOICE["MBEVocoder.h"] + "".join(self.op25) + self.rounded + "DMR2P25 "), how)
            self.assertEqual(self.m.job_now()["commits"], {key: self.commits[key] for key in self.m.HOTSPOT_KEYS + self.m.YSF.keys + self.m.P25.keys})
            self.assertIn("Changed CallReport.h, MBEVocoder.h, MBEVocoder.cpp, VoiceLevel.h, DMR2P25.cpp, MMDVMNetwork.cpp, MMDVMNetwork.h, Conf.h, Conf.cpp, ModeConv.cpp, qnt_sub.cc and Makefile: the voice is carried", self.out("p25link"))
            self.assertFalse(os.path.exists(self.m.BUILD_DIR))
        self.assertTrue(self.m.bridge_ready(self.m.P25))
        self.assertFalse(self.m.status_view()["install"]["update"])

    def test_p25_d_star_and_m17_share_the_voice_coder(self):
        self.m.default_settings = self.fresh
        self.assertEqual(self.m.hotspot_job("install"), 0)
        for name in ("DMR2P25", "DMR2DSTAR", "DMR2M17"):
            self.assertIn(name + " is on.", self.m.save_net({"action": "save", "was": name, "net": {"on": True}})[1])
        write(self.path("bin", "make"), STUB_MAKE.replace("#!/bin/sh\n", "#!/bin/sh\nfor a in \"$@\"; do case \"$a\" in */DMR2DSTAR/DMR2M17) cat \"$a/../../op25/op25/gr-op25_repeater/lib\"/* > \"$DG_TMP/star\";; */DMR2M17/DMR2M17) cat \"$a/MBEVocoder.h\" > \"$DG_TMP/made\"; cat \"$a/../../op25/op25/gr-op25_repeater/lib\"/* >> \"$DG_TMP/made\";; esac; done\n", 1), 0o755)
        for name in ("made", "star"):
            write(self.path(name), "", 0o666)
        self.assertEqual(self.m.hotspot_job("update"), 0, self.out("m17link"))
        self.assertTrue(read(self.path("made")).startswith(self.m.M17_VOICE["MBEVocoder.h"] + "".join(self.op25) + "DMR2M17 "))
        self.assertEqual(self.m.job_now()["commits"], {key: self.commits[key] for key in self.m.HOTSPOT_KEYS + self.m.YSF.keys + self.m.P25.keys + self.m.DSTAR.keys + self.m.M17.keys})
        self.assertIn("Changed Reflectors.h, Reflectors.cpp, M17Network.h, M17Network.cpp and M17Gateway.cpp: a room can be picked again", self.out("m17"))
        self.assertIn("Changed CallReport.h, MBEVocoder.h, MBEVocoder.cpp, VoiceLevel.h, DMR2M17.cpp, MMDVMNetwork.cpp, MMDVMNetwork.h, M17Network.cpp, Conf.h, Conf.cpp, ModeConv.h, ModeConv.cpp and Makefile: it works", self.out("m17link"))
        self.assertIn("Changed boost/algorithm/string.hpp, boost/circular_buffer.hpp, boost/container_hash/hash.hpp, boost/lexical_cast.hpp, VersionInfo/GitVersion.h, VersionInfo/Makefile, Common/RepeaterHandler.cpp, Common/CacheManager.h, Common/CacheManager.cpp and Common/HostsFilesManager.cpp: it says which room", self.out("dstar"))
        self.assertIn("Changed CallReport.h, DStarNetwork.h, DStarNetwork.cpp, MBEVocoder.h, MBEVocoder.cpp, VoiceLevel.h, DMR2DSTAR.cpp, ", self.out("dstarlink"))
        self.assertIn(", Makefile, ambe.c and ambe_encoder.cc: ", self.out("dstarlink"))
        star = [new for name, edits in self.m.DSTARLINK_EDITS if name.startswith(self.m.OP25_PATH) for _old, new in edits]
        self.assertEqual((read(self.path("star")).count("0.8F"), "-4.311767578125" in read(self.path("star")), all(new in read(self.path("star")) for new in star)), (3, False, True))
        self.assertNotIn("M17Network", self.out("dstarlink"))
        self.assertTrue(self.m.bridge_ready(self.m.M17) and self.m.bridge_ready(self.m.DSTAR))
        self.assertFalse(self.m.status_view()["install"]["update"] or os.path.exists(self.m.BUILD_DIR))

    def test_builds_and_waits_for_settings(self):
        self.assertEqual(self.m.hotspot_job("install"), 0)
        job = self.m.job_now()
        self.assertEqual((job["ok"], job["running"], job["message"]), (True, False, "Finished. The hotspot programs are installed."))
        self.assertEqual(job["commits"], self.both)
        self.assertEqual(job["versions"]["net"], "DMRGateway version 1")
        self.assertTrue(self.m.hotspot_complete())
        self.assertFalse(os.path.exists(self.m.BUILD_DIR))
        self.assertEqual(self.steps(), {"radio": "wait", "tools": "ok", "host": "ok", "net": "ok", "boot": "wait"})
        self.assertNotIn(("restart", "dmrgateway.service", "mmdvmhost.service"), self.calls)
        self.assertFalse(self.m.job_leftovers(job))
        self.assertEqual(self.m.job_start("install")[0], 409)
        self.assertEqual(self.m.job_start("reset")[0], 409)
        made = read(self.path("made"))
        self.assertIn("--no-print-directory -j%d CFLAGS=-O2" % self.m.build_jobs(), made)
        for step, line in (("radio", "Radio: not found"), ("tools", "Every package is already here."), ("host", "$ "), ("net", "fetch --progress --no-filter --depth 1 origin " + self.m.PROGRAMS["net"]["commit"]),
                           ("boot", "Finished. The hotspot programs are installed.")):
            self.assertIn(line, self.out(step), step)
        self.assertNotIn("DMRGateway", self.out("host"))
        self.assertEqual(self.m._job_log(self.m.PROGRESS_PATH), "")

    def test_progress_bars(self):
        git = self.m.GitProgress()
        self.assertEqual(git.text(0), "")
        self.assertTrue(git.feed("Receiving objects:  42% (42/100), 1.10 MiB | 900.00 KiB/s", 0))
        self.assertRegex(git.text(0), "^\u25b6 Receiving objects \u2588+\u2591+ 42%$")
        self.assertFalse(git.feed("Receiving objects: 100% (100/100), 2.10 MiB | 900.00 KiB/s, done.", 0))
        self.assertFalse(git.feed("From https://github.com/x/y", 0))
        make = self.m.MakeProgress(4)
        self.assertEqual(make.text(0), "")
        for _ in range(3):
            self.assertFalse(make.feed("c++ -O2 -c -o a.o a.cpp", 0))
        self.assertFalse(make.feed("c++ a.o -o prog", 0))
        self.assertRegex(make.text(0), "^\u25b6 Building \u2588+\u2591+ 50%  file 3 of 4$")
        make.feed("c++ -c b.cpp", 0)
        make.feed("c++ -c c.cpp", 0)
        self.assertIn("file 4 of 4", make.text(0))

    def test_progress_reaches_the_page(self):
        write(self.path("wait-MMDVM-Host"), "")
        seen, done = set(), threading.Event()
        self.m._pid_is_job = lambda pid: bool(pid)

        def watch():
            while not done.wait(0.05):
                seen.add(self.m.job_progress(self.m.job_now()))
        eye = threading.Thread(target=watch)
        self.addCleanup(done.set)
        eye.start()
        self.assertEqual(self.m.hotspot_job("install"), 0)
        done.set()
        eye.join()
        self.assertTrue([text for text in seen if "Building" in text and "file 2 of 2" in text], seen)
        self.assertEqual(self.m.job_progress(self.m.job_now()), "")

    def test_a_new_run_starts_with_empty_steps(self):
        write(self.path("fail-DMRGateway"), "")
        self.m.hotspot_job("install")
        self.assertIn("did not build", self.out("net"))
        self.assertEqual(self.out("boot"), "")
        stamps = {x["key"]: x["log"] for x in self.m.job_steps(self.m.job_now(), None, {})}
        self.assertEqual([key for key, stamp in stamps.items() if not stamp], ["boot"])
        self.assertEqual(self.m.hotspot_job("reset"), 0)
        self.assertEqual([self.out(key) for key in self.m.STEPS], [""] * len(self.m.STEPS))
        self.assertIn("Reset done.", self.out("reset"))

    def test_reset_says_what_it_would_remove(self):
        self.assertEqual((self.m.reset_plan()["remove"], self.m.reset_plan()["message"]), ([], self.m.NO_RESET))
        write(self.path("fail-DMRGateway"), "")
        self.m.hotspot_job("install")
        plan = self.m.reset_plan()
        self.assertEqual(plan["remove"], [self.m.PROGRAM_DIR, self.m.BUILD_DIR, self.m.SOURCE_DIR, "The results and output of the last install"])
        self.assertEqual(plan["keep"], ["Your settings, networks and favorites", "The Debian packages"])
        self.m.hotspot_job("reset")
        for path in plan["remove"][:2]:
            self.assertFalse(os.path.exists(path))
        os.remove(self.path("fail-DMRGateway"))
        self.m.hotspot_job("install")
        self.assertEqual(self.m.reset_plan()["remove"], [])
        write(self.path("fail-MMDVM-Host"), "")
        self.m.hotspot_job("rebuild")
        plan = self.m.reset_plan()
        self.assertEqual(plan["remove"], [self.m.BUILD_DIR, self.m.SOURCE_DIR, "The results and output of the last install"])
        self.assertEqual(plan["keep"][0], "The installed programs and their services")

    def test_the_first_sign_in_is_made_quick(self):
        self.assertEqual(self.m.hotspot_job("install"), 0)
        made = read(self.path("made"))
        for _name, edits in self.m.PROGRAMS["net"]["edits"]:
            for old, new in edits:
                self.assertIn(new, made)
                if old not in new:
                    self.assertNotIn(old, made)
        self.assertIn("Changed VoiceLevel.h, DMRNetwork.h, DMRNetwork.cpp, Conf.h, Conf.cpp and DMRGateway.cpp: ", self.out("net"))

    def test_other_source_is_built_as_it_is(self):
        self.m.PROGRAMS["net"]["edits"] = (("DMRNetwork.h", (("// one", "// two"),)), ("DMRNetwork.cpp", (("// one", "// two"), ("not there", "x"))))
        self.assertEqual(self.m.hotspot_job("install"), 0)
        made = read(self.path("made"))
        self.assertIn("// one DMRNetwork.h", made)
        self.assertIn("// one DMRNetwork.cpp", made)
        self.assertNotIn("// two", made)
        self.assertIn("DMRGateway is built as it is", self.out("net"))

    def test_an_older_build_is_offered_an_update_of_that_program_only(self):
        self.fill()
        self.plug_in()
        self.m.units_state = lambda: {}
        self.assertEqual(self.m.hotspot_job("install"), 0)
        self.assertEqual(self.m.job_start("update"), (409, "There is nothing to update."))
        status = self.m.status_view()
        self.assertEqual((status["next"], status["install"]["update"]), ("", False))
        job = self.m.job_now()
        job["commits"]["net"] = self.m.PROGRAMS["net"]["commit"]
        self.m.job_save(job)
        self.assertEqual(self.m.old_programs(job), ["DMRGateway"])
        status = self.m.status_view()
        self.assertEqual((status["next"], status["install"]["update"], status["install"]["complete"]), (self.m.UPDATE_SAYS % "DMRGateway", True, True))
        write(self.path("made"), "", 0o666)
        write(self.path("fail-DMRGateway"), "")
        self.assertEqual(self.m.hotspot_job("update"), 1)
        self.assertTrue(self.m.hotspot_complete() and self.m.status_view()["install"]["update"])
        self.assertEqual(self.m.reset_plan()["keep"][0], "The installed programs and their services")
        os.remove(self.path("fail-DMRGateway"))
        self.m._systemctl = self.systemctl
        self.m.job_spawn = lambda action: self.calls.append(action) or ""
        self.assertEqual(self.m.job_start("update")[0], 200)
        self.assertEqual(self.calls[-1], "update")
        self.assertEqual(self.m.hotspot_job("update"), 0)
        self.assertIn("MMDVM-Host is already built.", self.out("host"))
        self.assertNotIn("MMDVM-Host", read(self.path("made")))
        self.assertEqual((self.m.job_now()["commits"], self.m.status_view()["install"]["update"]), (self.both, False))
        self.assertEqual(self.calls[-1], ("restart", "dmrgateway.service", "mmdvmhost.service"))
        self.assertIn("were left alone", self.m.stop_text("update"))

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

    def slow_line(self, choice="on", drops=0, let=0):
        self.m.change_settings(lambda new: new.update(slow=choice))
        write(self.path("bin", "git"), STUB_GIT % self.git, 0o755)
        write(self.path("bin", "apt-get"), STUB_APT, 0o755)
        self.count("drops", drops)
        self.count("let", let)
        write(self.path("fetched"), "", 0o666)
        self.m.LISTS_DIR = self.path("lists")
        write(self.path("lists", "deb_main_Packages"), "")
        write(self.path("apt"), "")

    def count(self, name, number):
        write(self.path(name), "%d\n" % number, 0o666)

    def origin(self, key, files):
        src = os.path.join(self.path("origin"), self.m.PROGRAMS[key]["name"])
        for name, text in files.items():
            write(os.path.join(src, name), text)
        git = [self.git, "-c", "safe.directory=*", "-C", src, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "more"], check=True)
        self.m.PROGRAMS[key]["commit"] = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        if os.geteuid() == 0:
            who = pwd.getpwnam("nobody")
            for folder, _dirs, names in os.walk(src):
                for name in [folder] + [os.path.join(folder, f) for f in names]:
                    os.chown(name, who.pw_uid, who.pw_gid)

    def forget(self):
        shutil.rmtree(self.m.SOURCE_DIR, ignore_errors=True)
        write(self.path("fetched"), "", 0o666)

    def fetches(self):
        return len(read(self.path("fetched")).splitlines())

    def test_a_slow_line_gets_only_the_files_the_build_needs(self):
        self.slow_line()
        self.origin("host", {"DMRIds.dat": "1234567 N0CALL\n" * 9, "Conf.h": "h", "Makefile": "all:\n", "Audio/en.ambe": "a", "sub/Makefile.inc": "i"})
        seen = {}

        def build(job, key):
            src = os.path.join(self.m.BUILD_DIR, self.m.PROGRAMS[key]["name"])
            subprocess.run(["install", "-d", "-m", "700", *(["-o", "nobody"] if os.geteuid() == 0 else []), self.m.BUILD_DIR, self.m.SOURCE_DIR], check=True)
            self.m.source_get(job, self.m.PROGRAMS[key], src)
            seen[key] = sorted(os.path.relpath(os.path.join(folder, name), src) for folder, _dirs, names in os.walk(src) if ".git" not in folder for name in names if name != ".git")
            seen["lacks"] = job.read(["git", "-C", src, "rev-list", "--objects", "--missing=print", self.m.PROGRAMS[key]["commit"]], builder=True)[1].count("?")
        job = self.m.Job("install")
        self.addCleanup(job.close)
        job.start("host")
        build(job, "host")
        self.assertEqual((seen["host"], seen["lacks"]), (["Conf.h", "Makefile", "main.cpp", "sub/Makefile.inc"], 2))
        self.assertIn("MMDVM-Host needs 4 files, 0 are here.", self.out("host"))
        for key, prog in self.m.PROGRAMS.items():
            for name, _edits in prog.get("edits", ()):
                self.assertRegex(name, self.m.SOURCE_RE, key)

    def test_a_slow_line_builds_the_same_programs(self):
        self.m.default_settings = self.fresh
        self.slow_line(drops=3)
        self.assertEqual((self.m.hotspot_job("install"), self.m.job_now()["message"]), (0, "Finished. The hotspot programs are installed."))
        self.assertEqual(self.m.job_now()["commits"], {key: self.commits[key] for key in self.m.HOTSPOT_KEYS + self.m.YSF.keys})
        self.assertEqual(self.out("host").count("The download broke off. Carrying on in 0 s."), 3)
        self.assertEqual(self.m.job_now()["line"], "")

    def test_what_arrived_is_kept_for_the_next_try(self):
        self.slow_line(drops=99, let=3)
        self.m.SLOW_GROUP = 1
        self.origin("host", {"Conf.h": "h", "Log.h": "l", "Log.cpp": "c"})
        self.assertEqual(self.m.hotspot_job("install"), 1)
        self.assertEqual(self.m.job_now()["message"], "MMDVM-Host could not be downloaded. What has arrived is kept. Press Install to carry on.")
        self.assertEqual(self.fetches(), 3 + self.m.SLOW_TRIES)
        self.count("drops", 0)
        write(self.path("fetched"), "", 0o666)
        self.assertEqual(self.m.hotspot_job("install"), 0)
        self.assertIn("MMDVM-Host needs 4 files, 2 are here.", self.out("host"))
        self.assertEqual(sum("MMDVM-Host" in line for line in read(self.path("fetched")).splitlines()), 2)

    def test_a_kept_folder_of_an_older_version_or_a_damaged_one(self):
        for harm in ("older", "lock", "object"):
            with self.subTest(harm=harm):
                shutil.rmtree(self.m.PROGRAM_DIR, ignore_errors=True)
                self.slow_line(drops=99, let=1 if harm == "lock" else 2)
                self.m.SLOW_GROUP = 1
                self.origin("host", {"Conf.h": harm, "Log.h": harm + "l", "Log.cpp": harm + "c"})
                self.assertEqual(self.m.hotspot_job("rebuild"), 1)
                src = os.path.join(self.m.SOURCE_DIR, "MMDVM-Host")
                if harm == "older":
                    self.origin("host", {"Conf.h": "newer"})
                elif harm == "lock":
                    shutil.rmtree(src)
                    os.makedirs(src)
                else:
                    for path in glob.glob(os.path.join(src, "objects", "??", "*")) + glob.glob(os.path.join(src, "objects", "pack", "*")):
                        os.chmod(path, 0o600)
                        write(path, "")
                self.count("drops", 0)
                self.assertEqual((self.m.hotspot_job("rebuild"), self.m.job_now()["message"]), (0, "Finished. The hotspot programs are installed."), self.out("host"))
                self.assertEqual(self.m.job_now()["commits"]["host"], self.m.PROGRAMS["host"]["commit"])

    def test_auto_tests_the_line_once_and_only_for_a_download(self):
        asked = []

        def test(bps):
            def fetch(url, limit, head=None):
                asked.append((url.rsplit("/", 1)[-1], head))
                if bps is None:
                    raise self.m.GhRejected("no answer")
                self.m._gh_rate["bps"] = bps
                return b""
            return fetch
        for bps, line, pieces in ((12 * 1024, "Auto: on, the line ran at 12.0 KB/s.", True), (900 * 1024, "Auto: off, the line ran at 900.0 KB/s.", False),
                                  (None, "Auto: on, the test of the line did not get through.", True)):
            with self.subTest(bps=bps):
                self.slow_line("auto")
                self.forget()
                self.m._gh_fetch_impl = test(bps)
                asked.clear()
                self.assertEqual(self.m.hotspot_job("rebuild"), 0)
                self.assertEqual((self.m.job_now()["line"], asked), (line, [("README.md", 65536)]))
                self.assertEqual("--filter=blob:none" in read(self.path("fetched")), pieces)
        self.assertEqual(self.m.hotspot_job("install"), 0)
        self.assertEqual((len(asked), self.m.job_now()["line"]), (1, ""))

    def test_auto_turns_on_when_a_download_breaks_off_and_off_never_does(self):
        self.slow_line("auto", drops=2)
        self.assertEqual(self.m.hotspot_job("rebuild"), 0)
        self.assertEqual(self.m.job_now()["line"], "Auto: on, a download broke off.")
        self.slow_line("off", drops=3)
        self.forget()
        self.assertEqual(self.m.hotspot_job("rebuild"), 1)
        self.assertEqual((self.fetches(), self.m.job_now()["line"]), (3, ""))
        self.assertIn("MMDVM-Host could not be downloaded from GitHub. Check the internet", self.m.job_now()["message"])
        self.assertNotIn("--filter", read(self.path("fetched")))

    def test_the_source_code_is_kept_for_the_next_build(self):
        self.slow_line("off")
        self.assertEqual(self.m.hotspot_job("install"), 0)
        self.assertEqual((sorted(os.listdir(self.m.SOURCE_DIR)), os.path.exists(self.m.BUILD_DIR), self.fetches()), (["DMRGateway", "MMDVM-Host"], False, 2))
        built = self.m.job_now()["commits"]
        write(self.path("made"), "", 0o666)
        self.slow_line("auto", drops=99)
        self.m._gh_fetch_impl = lambda *_args, **_more: self.fail("nothing has to be asked")
        self.assertEqual((self.m.hotspot_job("rebuild"), self.m.job_now()["message"]), (0, "Finished. The hotspot programs are installed."))
        self.assertEqual((self.fetches(), self.m.job_now()["line"], self.m.job_now()["commits"]), (0, "", built))
        self.assertIn("MMDVM-Host needs 1 files, all are here.", self.out("host"))
        self.assertIn("MMDVM-Host", read(self.path("made")))

    def test_a_newer_version_downloads_only_what_changed(self):
        for choice in ("off", "on"):
            with self.subTest(slow=choice):
                self.slow_line(choice)
                self.forget()
                self.origin("host", {"big%d.cpp" % at: os.urandom(9000).hex() for at in range(9)})
                self.assertEqual(self.m.hotspot_job("rebuild"), 0)
                size = lambda: sum(os.path.getsize(path) for path in glob.glob(os.path.join(self.m.SOURCE_DIR, "MMDVM-Host", "objects", "pack", "*.pack")))
                before = size()
                self.origin("host", {"Conf.h": "new in " + choice})
                write(self.path("fetched"), "", 0o666)
                self.assertEqual(self.m.hotspot_job("rebuild"), 0)
                self.assertEqual((before > 80000, size() - before < 4000, self.fetches()), (True, True, 1 if choice == "off" else 2))
                self.assertEqual(self.m.job_now()["commits"]["host"], self.m.PROGRAMS["host"]["commit"])

    def test_programs_of_one_project_share_the_download(self):
        self.slow_line("off")
        self.fill()
        for bridge in (self.m.P25, self.m.DSTAR, self.m.M17):
            self.m.bridge_switch(bridge, True)
        write(self.path("fetched"), "", 0o666)
        self.assertEqual(self.m.hotspot_job("update" if self.m.hotspot_complete() else "install"), 0, self.out("dstar"))
        asked = [re.search(r"-C (\S+)", line).group(1).rsplit("/", 1)[-1] for line in read(self.path("fetched")).splitlines()]
        self.assertEqual((asked.count("op25"), len(asked), len(set(asked))), (1, 9, 9))
        self.assertIn("op25 needs 4 files, all are here.", self.out("m17link"))

    def test_a_roomy_computer_builds_in_memory(self):
        self.slow_line("off")
        os.makedirs(self.path("shm", "dmrgate-build-old", "x"))
        os.makedirs(self.path("shm", "other"))
        os.chmod(self.path("shm"), 0o1777)
        self.m.RAM_BUILD_MB = 1
        write(self.path("fail-DMRGateway"), "")
        for code in (1, 0):
            self.assertEqual(self.m.hotspot_job("install"), code, self.out("host"))
            self.assertEqual((os.listdir(self.path("shm")), os.path.exists(self.m.BUILD_DIR)), (["other"], False))
            self.assertIn("The programs are built in memory, to spare the SD card.", self.out("radio"))
            self.assertEqual(self.m.job_leftovers(self.m.job_now()), bool(code))
            if code:
                self.assertRegex(self.out("host"), "make -C %s/dmrgate-build-" % re.escape(self.path("shm")))
                os.remove(self.path("fail-DMRGateway"))
        self.assertEqual(self.fetches(), 2)
        for name, value in (("RAM_BUILD_MB", 10 ** 9), ("RAM_FREE_MB", 10 ** 9), ("RAM_DIR", self.path("none"))):
            with self.subTest(short=name), unittest.mock.patch.object(self.m, name, value):
                self.assertEqual(self.m.hotspot_job("rebuild"), 0)
                self.assertNotIn("in memory", self.out("radio"))
                self.assertIn("make -C " + self.m.BUILD_DIR, self.out("host"))

    def test_a_damaged_kept_download_is_not_used(self):
        self.slow_line("off")
        self.assertEqual(self.m.hotspot_job("install"), 0)
        built = self.m.job_now()["commits"]
        for harm in ("pack", "config", "lock", "empty"):
            with self.subTest(harm=harm):
                kept = os.path.join(self.m.SOURCE_DIR, "MMDVM-Host")
                if harm == "pack":
                    path = glob.glob(os.path.join(kept, "objects", "pack", "*.pack"))[0]
                    os.chmod(path, 0o600)
                    with open(path, "r+b") as fh:
                        fh.seek(-30, 2)
                        fh.write(b"XXXX")
                elif harm == "config":
                    write(os.path.join(kept, "config"), "[core\n")
                elif harm == "lock":
                    for name in ("index.lock", "shallow.lock", os.path.join("objects", "pack", "tmp_pack_x")):
                        write(os.path.join(kept, name), "")
                else:
                    for path in glob.glob(os.path.join(kept, "objects", "pack", "*")):
                        os.remove(path)
                write(self.path("fetched"), "", 0o666)
                self.assertEqual((self.m.hotspot_job("rebuild"), self.m.job_now()["commits"]), (0, built), self.out("host"))
                self.assertEqual((self.fetches(), glob.glob(os.path.join(kept, "*.lock")) + glob.glob(os.path.join(kept, "objects", "pack", "tmp_*"))), (0 if harm == "lock" else 1, []))
                self.assertEqual("The kept source code of MMDVM-Host is damaged. It is downloaded again." in self.out("host"), harm in ("pack", "config"))

    def test_packages_on_a_slow_line(self):
        write(self.path("no-packages"), "")

        def runs(want, code=0, age=0, **more):
            self.slow_line(**more)
            os.utime(self.path("lists"), (time.time() - age, time.time() - age))
            self.assertEqual(self.m.hotspot_job("rebuild"), code)
            told = ["update" if " update" in line else "get" if "--download-only" in line else "install" for line in read(self.path("apt")).splitlines()]
            self.assertEqual(told, want)
        runs(["get", "install"])
        self.assertIn("less than a week old", self.out("tools"))
        self.assertIn("Acquire::Retries=10", read(self.path("apt")))
        runs(["update", "get", "install"], age=8 * 86400)
        runs(["get", "get", "get", "install"], drops=2)
        write(self.path("old-list"), "")
        runs(["get", "update", "get", "install"])
        runs(["get"] * self.m.SLOW_TRIES, code=1, drops=99)
        self.assertEqual(self.m.job_now()["message"], "The packages could not be downloaded. What has arrived is kept. Press Build again to carry on.")
        runs(["update", "install"], choice="off")
        write(self.path("apt-drops"), "")
        runs(["update", "install", "get", "install"], choice="auto")
        self.assertEqual(self.m.job_now()["line"], "Auto: on, a download broke off.")

    def test_the_page_log_says_how_an_install_ended(self):
        told = []
        self.m.log_event = lambda text, *_level: told.append(text)
        self.m.job_told()
        self.slow_line("off", drops=3)
        self.m._pid_is_job = lambda pid: bool(pid)
        self.m.job_save(dict(self.m._job_blank(), action="update", running=True, pid=4, started=5))
        self.m.job_told()
        self.assertEqual(told, [])
        self.assertEqual(self.m.hotspot_job("rebuild"), 1)
        self.m.job_told()
        self.m.job_told()
        self.assertEqual(told, ["Hotspot programs: MMDVM-Host could not be downloaded from GitHub. Check the internet connection."])
        self.slow_line("auto", drops=1)
        self.assertEqual(self.m.hotspot_job("rebuild"), 0)
        self.m.job_told()
        self.assertEqual(told[1:], ["Hotspot programs: Finished. The hotspot programs are installed. Auto: on, a download broke off."])
        self.m.JOB_TOLD.clear()
        self.m.job_told()
        self.assertEqual(len(told), 2)

    def test_the_slow_internet_setting(self):
        self.assertEqual((self.m.load_settings()["slow"], self.m.status_view()["install"]["slow"]), ("auto", "auto"))
        self.assertEqual(self.m.slow_set("on"), (200, "Slow internet: On."))
        self.assertEqual((self.m.load_settings()["slow"], self.m.status_view()["install"]["slow"], json.loads(read(self.m.CONF_PATH))["slow"]), ("on", "on", "on"))
        for bad in ("fast", None, 1, ["on"]):
            self.assertEqual(self.m.slow_set(bad)[0], 400)
        self.assertEqual(self.m.clean_settings({"slow": ["on"]})["slow"], "auto")
        self.m.job_now = lambda: dict(self.m._job_blank(), running=True)
        self.assertEqual(self.m.slow_set("off"), (200, "Slow internet: Off. It counts from the next download on."))

    def test_only_the_built_file_is_put_in_place(self):
        who = os.geteuid()
        secret = write(self.path("secret"), "secret", 0o600)
        made, path = self.path("prog.made"), self.path("bin-out", "prog")
        os.symlink(secret, made)
        with self.assertRaises(OSError):
            self.m.put_program(made, path, who)
        os.remove(made)
        os.mkfifo(made)
        with self.assertRaises(OSError):
            self.m.put_program(made, path, who)
        os.remove(made)
        write(made, "program")
        with self.assertRaises(OSError):
            self.m.put_program(made, path, who + 1)
        self.assertFalse(os.path.exists(path) or os.path.exists(path + ".new"))
        self.m.put_program(made, path, who)
        self.assertEqual((read(path), os.stat(path).st_mode & 0o7777, os.listdir(os.path.dirname(path))), ("program", 0o755, ["prog"]))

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
        self.assertFalse(os.path.exists(self.m.BUILD_DIR) or os.path.exists(self.m.SOURCE_DIR))
        self.assertEqual(self.steps(), {"radio": "wait", "tools": "", "host": "", "net": "", "boot": ""})
        self.assertEqual(self.m.job_now()["message"], "Reset done. Your settings are kept, and so are the Debian packages.")
        self.assertEqual(self.m.load_settings()["nets"][0]["password"], WORD)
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
        self.assertEqual(self.m.job_now()["commits"], self.both)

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
            while time.time() < end and "Building MMDVM-Host" not in self.out("host"):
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


def fake_feed(m):
    class Fake(m.Feed):
        def run(self):
            self.status("live", "Live")
            now = int(time.time())
            for n, (tg, call, ago, secs) in enumerate((("91", "KA1QRM", 3, None), ("31665", "W4QSO", 40, 21), ("26229", "DL9XYZ", 60, 5))):
                self.emit({"k": str(n), "t": now - ago, "call": call, "name": "Pat", "id": 1, "tg": tg, "tgname": "", "dur": secs, "via": "", "live": secs is None})
    m.FEED_CLASSES = dict.fromkeys(m.FEED_CLASSES, Fake)


HEARD_CONSTANTS = ("AIR_KEEP FEED_MAX FEED_MIN KERCHUNK_SEC LIVE_SWEEP_SEC BOARD_TYPES LOW_EVERY ASL_KEYED_EVERY CALLERS_ASK_SEC CALLERS_KEEP CALLERS_NODES "
                   "HTML_MIN_EVERY HU_LIVE_SEC FDMR_LOG_RE FDMR_INFLATE_MAX CALL_KEYS TG_KEYS TIME_KEYS NAME_KEYS ID_KEYS DUR_KEYS STOP_KEYS VIA_KEYS "
                   "TGNAME_KEYS HEAD_MAP HU_WORDS KNOWN_NETS GROUP_FEEDS").split()


class Heard(Base):
    def setUp(self):
        super().setUp()
        import test_lastheard
        self.stand = test_lastheard
        self.two()
        self.addCleanup(self.quiet)

    def quiet(self):
        with self.m.FEEDS_LOCK:
            for feed in self.m.FEEDS.values():
                feed.stop()
                feed.join(5)
            self.m.FEEDS.clear()

    def serve(self, srv):
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return "http://127.0.0.1:%d" % srv.server_address[1]

    def rows(self, whole, count):
        end = time.time() + 8
        view = self.m.heard_view(whole)
        while time.time() < end and len(view["rows"]) < count:
            time.sleep(0.05)
            view = self.m.heard_view(whole)
        self.assertEqual(len(view["rows"]), count, view)
        return view

    def test_the_copied_lists_are_last_heard_s_own(self):
        for name in HEARD_CONSTANTS:
            mine, theirs = getattr(self.m, name), getattr(self.stand.lh, name)
            self.assertEqual(getattr(mine, "pattern", mine), getattr(theirs, "pattern", theirs), name)
        for name, preset in self.m.DEFAULT_NETWORKS.items():
            self.assertEqual(preset, self.stand.lh.DEFAULT_NETWORKS[name], name)
        for kind, cls in self.m.FEED_CLASSES.items():
            self.assertEqual(cls.__name__, self.stand.lh.FEED_CLASSES[kind].__name__)

    def test_calls_of_two_networks(self):
        bm, tgif = self.stand.FakeSocketIO(), self.stand.FakeTgif()
        self.m.DEFAULT_NETWORKS["brandmeister"].update(url=self.serve(bm), tg_names_url="")
        self.m.DEFAULT_NETWORKS["tgif"].update(url=self.serve(tgif), tg_names_url="")
        self.m.save_favs({"favs": self.m.settings_now()["favs"] + [{"num": "31665", "net": "TGIF", "label": "Mothership"}]})
        view = self.rows(False, 5)
        self.assertEqual({ev[1] for ev in bm.joined if ev[0] == "join"},
                         {"dst_" + fav["num"] for fav in self.m.settings_now()["favs"] if fav["net"] == "BrandMeister" and fav["num"].isdigit()})
        self.assertEqual({(row["net"], row["tg"]) for row in view["rows"]}, {("BrandMeister", "91"), ("BrandMeister", "3100"), ("TGIF", "31665")})
        first = next(row for row in view["rows"] if row["net"] == "TGIF")
        self.assertEqual((first["name"], first["can"]), ("Mothership", True))
        self.assertEqual([(net["name"], net["tone"]) for net in view["nets"]], [("BrandMeister", "ok"), ("TGIF", "ok")])
        self.assertNotIn(WORD, json.dumps(view))

    def test_two_cards_on_one_server_read_its_list_once(self):
        fake_feed(self.m)
        self.net("TGIF 2", password="key-of-tgif")
        self.m.save_favs({"favs": [{"num": "31665", "net": "TGIF 2", "label": "Mothership"}, {"num": "9050", "net": "TGIF", "label": "ECR"}]})
        view = self.rows(False, 1)
        self.assertEqual(set(self.m.FEEDS), {"TGIF"})
        self.assertEqual([(row["net"], row["name"], row["can"]) for row in view["rows"]], [("TGIF 2", "Mothership", True)])
        self.assertEqual([net["name"] for net in view["nets"]], ["BrandMeister", "TGIF"])
        self.assertEqual({fav["num"] for fav in self.m.HUB.settings["networks"]["TGIF"]["favs"]}, {"31665", "9050"})

    def test_everything_joins_the_whole_network(self):
        bm = self.stand.FakeSocketIO()
        self.m.DEFAULT_NETWORKS["brandmeister"].update(url=self.serve(bm), tg_names_url="")
        self.net("TGIF", on=False)
        self.m.save_favs({"favs": [{"num": "777", "net": "BrandMeister", "label": "Quiet"}]})
        self.assertEqual({row["from"] for row in self.rows(True, 2)["rows"]}, {"K1OLD", "W8NEW"})
        self.assertIn(["join", "everything"], bm.joined)
        self.assertEqual(self.m.heard_view(False)["rows"], [])
        self.assertTrue(self.m.HUB.settings["active"]["all"])

    def test_which_list_each_network_has(self):
        s = self.m.settings_now()
        nets = {name: self.m.heard_net(dict(s["nets"][1], name=name, address=address), ["91"], False) for name, address in (
            ("My BM", "3102.master.brandmeister.network"), ("T", "tgif.network"), ("Star", "dmr.freestar.network"), ("Free", "dmr.freedmr.example.com"),
            ("HU", "hamunited.com"), ("DMR+", "ipsc2.example.com"), ("Home", "192.168.1.5"))}
        self.assertEqual({name: nd["type"] for name, nd in nets.items() if nd["enabled"]},
                         {"My BM": "bm", "T": "tgif", "Star": "fdmr", "Free": "html", "HU": self.m.DEFAULT_NETWORKS["hamsunited"]["type"]})
        self.assertEqual((nets["Star"]["tz"], nets["Free"]["tz"], nets["HU"]["tz"]), ("", "", self.m.DEFAULT_NETWORKS["hamsunited"]["tz"]))
        self.assertFalse(self.m.heard_net(s["nets"][1], [], False)["enabled"])
        self.assertTrue(self.m.heard_net(s["nets"][1], [], True)["enabled"])

    def test_a_dashboard_whose_clock_is_utc(self):
        fdmr = self.stand.FakeFdmr()
        self.m.GROUP_FEEDS["freestar"] = ("fdmr", self.serve(fdmr) + "/dashboard")
        self.net("TGIF", on=False)
        self.net("FreeSTAR", was="", address="dmr.freestar.network", password="key-of-star", prefix=6)
        self.m.save_favs({"favs": [{"num": "31777", "net": "FreeSTAR", "label": "DX"}]})
        self.addCleanup(fdmr.out.put, None)
        day, clock = self.stand.site_clock(0, 60)
        fdmr.out.put(self.stand.fdmr_classic([(day, clock, "K2HZE", "3136665", "Tom", "31777", "DX-LINK", "3")]))
        row = self.rows(False, 1)["rows"][0]
        self.assertEqual((row["from"], row["who"], row["name"], row["secs"]), ("K2HZE", "Tom", "DX", 3))
        self.assertAlmostEqual(row["at"], time.time() - 60, delta=6)

    def test_lists_are_read_only_while_somebody_looks(self):
        fake_feed(self.m)
        self.assertEqual(self.m.FEEDS, {})
        self.m.heard_step()
        self.assertEqual(self.m.FEEDS, {})
        self.rows(False, 1)
        self.assertEqual(set(self.m.FEEDS), {"BrandMeister"})
        self.assertEqual(len(self.rows(True, 6)["rows"]), 6)
        self.assertEqual(set(self.m.FEEDS), {"BrandMeister", "TGIF"})
        self.m.CALLERS.until = self.m.HEARD_ALL["until"] = -1e9
        self.m.heard_step()
        self.assertEqual(self.m.FEEDS, {})

    def test_networks_with_nothing_to_show_say_why(self):
        fake_feed(self.m)
        self.net("Home", was="", address="192.168.1.5", password="key-of-home", prefix=8)
        texts = {net["name"]: net["text"] for net in self.m.heard_view(False)["nets"]}
        self.assertEqual(texts["TGIF"], "None of its talkgroups are in your favorites.")
        self.assertEqual(texts["Home"], "This network has no public list this page can read.")

    def test_a_site_that_does_not_answer_is_told_in_plain_words(self):
        said = []
        self.m.log_event = said.append

        def late(self):
            raise ssl.SSLError("_ssl.c:975: The handshake operation timed out")
        with unittest.mock.patch.object(self.m.WSClient, "connect", late), unittest.mock.patch.object(self.m.Feed, "retry_wait", lambda feed: feed.stopping.set()):
            self.m.SocketIOFeed("BrandMeister", {"url": "wss://feed.example/"}).run()
        self.assertEqual(said, ["Last Heard: BrandMeister: No answer from the feed address"])
        self.m.log("A dashboard page could not be read to the end (%s)", "x")
        self.assertEqual(said[-1], "Last Heard: A dashboard page could not be read to the end (x)")

    def test_no_call_sign_is_sent_to_the_sites(self):
        self.assertEqual(self.m.USER_AGENT, "dmrgate/" + self.m.VERSION)


class Copies(Base):
    def theirs(self, tool, name):
        text = read(max(glob.glob(os.path.join(ROOT, tool + "_v*.py")), key=lambda p: [int(n) for n in re.findall(r"_v(\d+)_(\d+)_(\d+)_", os.path.basename(p))[0]]))
        i = text.index("\nfunction %s(" % name) + 1
        return text[i:text.index("\n}\n", i) + 2]

    def test_the_copy_buttons_are_44helper_s_own(self):
        for name in ("askText", "copyTextToClipboard", "pasteCmd"):
            self.assertIn("\n" + self.theirs("44helper", name).encode("ascii").decode("unicode_escape") + "\n", self.m.PAGE, name)

    def test_every_program_is_credited_with_its_license(self):
        page = self.m.PAGE
        card = page[page.index('<section class="card" id="crcard">'):]
        card = card[:card.index("</section>")]
        self.assertLess(page.index('id="incard"'), page.index('id="crcard"'))
        self.assertEqual(re.findall(r"<section[^>]*>", page[page.index('id="crcard"'):page.index("</main>")]), [])
        said = dict(re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", card))
        self.assertEqual(len(said), card.count("<dt>"))
        for prog in self.m.PROGRAMS.values():
            words, home = said[prog["name"]], prog["url"][:-len(".git")]
            self.assertIn('href="%s"' % home, words, prog["name"])
            self.assertRegex(words, 'GNU GPL version 2(?: or later)?: <a href="' + re.escape(home) + r"/blob/master/(%s/)?LICEN[CS]E" % re.escape(prog.get("folder", prog["name"])), prog["name"])
            self.assertIn("&copy;", words, prog["name"])
            self.assertEqual("Changed here." in words, "edits" in prog, prog["name"])
        for name, words in (("RadioFoundry", "MIT"), ("DM32-nxdn-p25", "XE1POC"), ("DM32-nxdn-p25", "GNU GPL version 3"), ("Claude AI", "Anthropic"), ("Eclipse Mosquitto", "EPL 2.0"), ("JSON for Modern C++", "MIT"), ("Readex Pro", "SIL OFL 1.1"),
                            ("DMR_1701_Gateway", "CC BY-NC 4.0"), ("Pi-Star host files", "No license is stated"), ("radioid.net", "No license was found"), ("DVRef", "https://dvref.com/aup/"), ("OP25", "GNU GPL version 3 or later"), ("OP25", "ISC license"), ("OP25", "in DMR2P25, DMR2DSTAR and DMR2M17"), ("Codec 2", "GNU LGPL version 2.1"), ("DMR2P25", "under version 2 only"), ("DMR2DSTAR", "made here from DMR2M17"), ("DMR2DSTAR", "under version 2 only"), ("DMR2M17", "under version 2 only")):
            self.assertIn(words, said[name], name)
        links = re.findall("<a [^>]*>", card)
        self.assertGreater(len(links), 20)
        for link in links:
            self.assertRegex(link, r'^<a href="https://[^"]+" target="_blank" rel="noopener noreferrer">$')

    def test_hide_and_show_are_node_controller_s_own(self):
        for name in ("toggleEdSection", "applyEdCollapsed"):
            self.assertIn("\n" + self.theirs("nodecontrol_pi02w", name) + "\n", self.m.PAGE, name)


    def test_find_in_the_file_editor_is_sysmon_s_own(self):
        for name in ("findHits", "findShow", "findScrollTo", "findStart", "findStep", "findKey", "findReset"):
            self.assertIn("\n" + self.theirs("sysmon_pi02w", name) + "\n", self.m.PAGE, name)


def version(number, extra=""):
    return ("#!/usr/bin/env python3\nVERSION = \"%s\"\nSERVICE_NAME = \"dmrgate.service\"\n\n\ndef install_service():\n    pass\n\n\n"
            "def options(parser):\n    parser.add_argument(\"--install\")\n%s" % (number, extra)).encode()


class Updated(Base):
    def setUp(self):
        super().setUp()
        self.folder = self.m.LIB_SUBDIRS["dmrgate"]
        self.asked = []
        self.git = {}
        self.stable = {}
        self.runs = write(self.path("prog", "dmrgate_v0_9_0_20261228.py"), version("0.9.0").decode())
        self.m.COMP["install_link"] = self.runs
        self.m._gh_fetch_impl = self.fetch
        self.real_units, self.m.units_state = self.m.units_state, lambda: {}
        self.offer("0.8.0", "0.9.0", "1.0.0")

    def offer(self, *numbers):
        self.git = {self.name(number): version(number) for number in numbers}

    @staticmethod
    def name(number):
        return "dmrgate_v%s_20261228.py" % number.replace(".", "_")

    def fetch(self, url, _limit, head=None):
        self.asked.append(url.rsplit("/", 1)[-1] + (" head" if head else ""))
        if url == self.m.GITHUB_API_LIST_URL:
            return json.dumps([{"type": "file", "name": name, "size": len(data), "sha": self.m._git_blob_id(data)} for name, data in self.git.items()] +
                              [{"type": "file", "name": "instmon_v2_133_0_20261227.py", "size": 5, "sha": "a" * 40}]).encode()
        if url == self.m.GITHUB_STABLE_URL:
            return json.dumps({"tools": self.stable}).encode()
        data = self.git[url.rsplit("/", 1)[-1]]
        return data[:head] if head else data

    def do(self, action, **more):
        code, said = self.m.update_do(dict(more, action=action))
        end = time.time() + 10
        while self.m.UPDATE["busy"] and time.time() < end:
            time.sleep(0.01)
        return code, self.m.UPDATE["said"] if action in ("check", "update") and code == 200 else said

    def names(self):
        return [row["name"] for row in self.m.lib_files()]

    def testing(self):
        self.assertEqual(self.m.update_do({"action": "channel", "channel": "testing"}), (200, "Channel: Testing. Press Check GitHub."))


HELPED = ", automatic level on, quieter pauses on, loud word control on"
HELPS_ON = {"auto": True, "pauses": True, "peaks": True}
CARE_CPP = r"""
#include "VoiceLevel.h"
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <vector>

static float gamma(float loud) { return (loud + 74.7F) / 6.0206F; }

static std::vector<float> talk(CVoiceCare& care, float loud, float noise, int pieces)
{
	std::vector<float> said;
	for (int n = 0; n < pieces; n++) {
		int at = n % 60;
		float now = at < 30 ? loud + (at % 5) - 2.0F : noise + (at % 3) - 1.0F;
		said.push_back(care.next(gamma(now), true));
	}
	return said;
}

int main(int, char** args)
{
	unsigned int level = atoi(args[1]), help = atoi(args[2]);
	CVoiceCare care;
	care.set(level, help);
	std::vector<float> said = talk(care, atof(args[3]), atof(args[4]), 600);
	printf("%.1f %.1f %.1f\n", said[0], said[555], said[595]);
	const CVoiceCare::SDone& done = CVoiceCare::done();
	printf("%u %u %.1f\n", done.pieces, done.held, done.pieces ? 10.0 * log10(done.power / done.pieces) : 0.0);

	std::this_thread::sleep_for(std::chrono::milliseconds(1100));
	talk(care, -44.0F, -58.0F, 480);
	printf("%.1f\n", care.next(gamma(-44.0F), true));

	printf("%.1f %.1f %.1f\n", CVoiceCare::still(3.0F, gamma(-2.0F), true), CVoiceCare::still(3.0F, gamma(-70.0F), true), CVoiceCare::still(3.0F, gamma(-2.0F), false));
	unsigned char bits[7] = { 0x29, 0x5B, 0x11, 0x22, 0x37, 0x44, 0x80 }, was[7];
	memcpy(was, bits, 7);
	CVoiceLevel voice;
	voice.set(level, help);
	voice.start();
	for (int n = 0; n < 50; n++)
		voice.raise(bits, 0U);
	printf("%d\n", memcmp(bits, was, 7) == 0 ? 1 : 0);
	return 0;
}
"""


@unittest.skipUnless(shutil.which("g++"), "g++ not installed")
class VoiceCare(Base):
    def setUp(self):
        super().setUp()
        write(self.path("VoiceLevel.h"), self.m.VOICE_LEVEL["VoiceLevel.h"])
        made = subprocess.run(["g++", "-std=c++0x", "-Wall", "-Wextra", "-Werror", "-O1", "-o", self.path("care"), write(self.path("care.cpp"), CARE_CPP)], capture_output=True, text=True)
        self.assertEqual(made.returncode, 0, made.stderr[:2000])

    def care(self, level, helps, loud, noise):
        said = subprocess.run([self.path("care"), str(level), str(helps), str(loud), str(noise)], check=True, capture_output=True, text=True).stdout.splitlines()
        return [float(value) for value in said[0].split()], [float(value) for value in said[1].split()], said[4] == "1", float(said[2])

    def test_all_off_changes_nothing(self):
        self.assertEqual(self.care(0, 0, -30, -45)[0::2], ([0.0, 0.0, 0.0], True))
        self.assertEqual(self.care(0, 0, -30, -45)[3], 0.0)
        self.assertEqual(self.care(9, 0, -30, -45)[0], [9.0, 9.0, 9.0])

    def test_the_automatic_level(self):
        for loud in (-35, -30, -22, -14):
            (_first, talks, pause), (_pieces, _held, room), _same, after = self.care(0, 1, loud, loud - 20)
            self.assertAlmostEqual(loud + talks, -22, delta=1.5)
            self.assertAlmostEqual(talks, pause, delta=0.1)
            self.assertLess(abs(room + 22), 4)
            self.assertGreater(after, 17)
        self.assertEqual(self.care(6, 1, -45, -58)[0][0], 6.0)
        self.assertAlmostEqual(self.care(0, 1, -48, -58)[0][1], 20, delta=0.1)
        self.assertEqual(self.care(0, 1, -40, -40)[0], [0.0, 0.0, 0.0])

    def test_quieter_pauses(self):
        (_first, talks, pause), _done, _same, _after = self.care(3, 2, -22, -38)
        self.assertEqual((talks, pause), (3.0, -7.0))
        self.assertEqual(self.care(3, 0, -22, -38)[0], [3.0, 3.0, 3.0])
        self.assertEqual(self.care(0, 2, -42, -56)[0], [0.0, 0.0, 0.0])

    def test_silence_stays_silent(self):
        said = subprocess.run([self.path("care"), "3", "0", "-22", "-38"], check=True, capture_output=True, text=True).stdout.splitlines()
        self.assertEqual(said[3], "-58.0 3.0 3.0")
        for voice in (self.m.P25_VOICE, self.m.DSTAR_VOICE, self.m.M17_VOICE):
            self.assertIn("CVoiceCare::still(m_parts->care.next(from.gamma, b[0] < 120), from.gamma, b[0] == 124 || b[0] == 125)", voice["MBEVocoder.cpp"])

    def test_loud_words(self):
        (_first, talks, _pause), (_pieces, held, _room), _same, _after = self.care(9, 4, -14, -40)
        self.assertLess(talks, 6)
        self.assertGreater(held, 100)
        self.assertEqual(self.care(0, 4, -22, -40)[1][1], 0)


class Rolled(Updated):
    def setUp(self):
        super().setUp()
        self.fill()
        self.installed()
        self.jobs = []
        self.m.job_spawn = lambda action, tool="": self.jobs.append((action, os.path.basename(tool))) or ""
        os.remove(self.runs)

    def run_version(self, number, programs="", freq=""):
        write(os.path.join(self.folder, self.name(number)), version(number).decode())
        self.start(number)
        if programs:
            self.program(programs)
        if freq:
            self.m.change_settings(lambda new: new["radio"].update(freq=freq))

    def start(self, number):
        self.runs = write(self.path("prog", self.name(number)), version(number).decode())
        self.m.COMP["install_link"] = self.runs
        self.m.VERSION = number
        self.m.roll_start()

    def program(self, text):
        commits = {}
        for key in self.m.HOTSPOT_KEYS:
            write(self.m.program_path(key), "%s %s" % (key, text), 0o755)
            commits[key] = "made-" + text
        self.m.job_save(dict(self.m.job_load(), commits=commits, versions=dict.fromkeys(commits, "version " + text)))

    def rows(self):
        return [(row["version"], bool(row["back"]), row["installed"]) for row in self.m.lib_files()]

    def back(self, number, settings="keep", works=True):
        self.m.unit_spawn = lambda *_args: ""
        self.assertEqual(self.do("rollback", name=self.name(number), settings=settings), (200, "Going back to version %s. This page restarts." % number))
        self.m._pid_is_job = lambda _pid, _word=b"": True

        def swap_in(path, _say):
            self.start(re.search(r"_v(\d+_\d+_\d+)_", path)[1].replace("_", "."))
            return "" if works or path.startswith(self.folder) and not path.endswith(self.name(number)) else "the page stopped again"
        self.m.swap_in = swap_in
        code = self.m.swap_job(os.path.join(self.folder, self.name(number)))
        self.m._pid_is_job = lambda _pid, _word=b"": False
        for thread in [thread for thread in threading.enumerate() if thread.name == "rollback"]:
            thread.join(10)
        self.running = self.m.job_load()["running"]
        self.m.job_save(dict(self.m.job_load(), running=False))
        return code, self.m.swap_now()["message"]

    def state(self):
        job = self.m.job_load()
        return [read(self.m.program_path(key)) for key in self.m.HOTSPOT_KEYS], job["commits"], self.m.load_settings()["radio"]["freq"]

    def used(self, text, freq):
        return ["%s %s" % (key, text) for key in self.m.HOTSPOT_KEYS], dict.fromkeys(self.m.HOTSPOT_KEYS, "made-" + text), freq

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_roll_back_button(self):
        self.m._check_session = lambda token, touch=True: True
        self.m.save_favs({"favs": [{"num": "91", "net": "BrandMeister", "label": "World"}]})
        self.run_version("1.1.0", "A")
        was = self.m.VERSION
        self.run_version("1.2.0", "B")
        asked = []
        self.m.update_install = lambda name, back="": asked.append((name, back)) or (200, "Going back to version 1.1.0. This page restarts.")
        self.m.units_state = self.real_units
        fake_feed(self.m)
        self.httpd = self.m.Server(("127.0.0.1", 0), self.m.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        out = Page.browse(self, ROLL_JS, file=self.name(was), shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["rows"], ["Version 1.2.0Installed|Reinstall|false", "Version 1.1.0|Roll back|true"])
        for title, text, buttons in out["asks"]:
            self.assertEqual((title, buttons), ("Roll back to version 1.1.0?", ["Cancel", "Settings from then", "Keep my settings"]))
            self.assertRegex(text, r"or go back to the settings from \w+ \d+, .+, when you last used that version\.$")
        self.assertEqual((asked, out["wide"], out["plain"]), ([(self.name(was), "keep"), (self.name(was), "then")], [True, True], True))

    def test_the_last_three_stay(self):
        self.testing()
        for number in ("1.1.0", "1.2.0", "1.3.0", "1.4.0", "1.5.0"):
            self.run_version(number, "A" if number < "1.3.0" else "B")
        self.assertEqual(self.rows(), [("1.5.0", False, True), ("1.4.0", True, False), ("1.3.0", True, False), ("1.2.0", True, False), ("1.1.0", False, False)])
        write(os.path.join(self.folder, self.name("1.4.5")), version("1.4.5").decode())
        self.offer("1.6.0")
        self.assertEqual(self.do("update")[1].count("Deleted the old copy"), 1)
        self.assertEqual([row[0] for row in self.rows()], ["1.6.0", "1.5.0", "1.4.0", "1.3.0", "1.2.0"])
        kept = os.listdir(self.m.ROLL_DIR)
        self.assertEqual(len([name for name in kept if re.fullmatch("[0-9a-f]{64}", name)]), 4)
        self.assertEqual((os.stat(self.m.ROLL_DIR).st_mode & 0o777, os.stat(self.m.ROLL_PATH).st_mode & 0o777), (0o700, 0o600))
        self.assertEqual({os.stat(os.path.join(self.m.ROLL_DIR, name)).st_mode & 0o777 for name in kept if name.startswith("settings")}, {0o600})

    def test_a_locked_one_takes_no_place(self):
        for number in ("1.1.0", "1.2.0"):
            self.run_version(number, "A")
        self.do("lock", name=self.name("1.1.0"), locked=True)
        for number in ("1.3.0", "1.4.0", "1.5.0", "1.6.0"):
            self.run_version(number, "A")
        self.assertEqual([row[0] for row in self.rows() if row[1]], ["1.5.0", "1.4.0", "1.3.0", "1.1.0"])
        os.remove(os.path.join(self.folder, self.name("1.4.0")))
        self.run_version("1.7.0")
        self.assertEqual([row[0] for row in self.rows() if row[1]], ["1.6.0", "1.5.0", "1.3.0", "1.1.0"])

    def test_the_first_time_older_copies_stay(self):
        self.testing()
        for number in ("0.8.0", "0.9.0", "0.9.5", "1.0.0"):
            write(os.path.join(self.folder, self.name(number)), version(number).decode())
        self.run_version("1.1.0")
        self.offer("1.2.0")
        self.do("update")
        self.assertEqual(self.rows(), [("1.2.0", False, False), ("1.1.0", False, True), ("1.0.0", False, False), ("0.9.5", False, False), ("0.9.0", False, False)])
        self.assertEqual(self.m.update_do({"action": "rollback", "name": self.name("1.0.0")})[0], 409)
        self.assertEqual(self.m.update_do({"action": "rollback", "name": "../x"})[0], 404)

    def test_a_roll_back_with_the_settings_of_now(self):
        self.run_version("1.1.0", "A", "433.500")
        self.run_version("1.2.0", "B", "434.500")
        self.assertEqual(self.back("1.1.0"), (0, "Version 1.1.0 is back. The hotspot restarts with the programs of that version."))
        self.assertEqual(self.state(), self.used("A", "434.500"))
        self.assertEqual((self.jobs, self.running), ([("update", self.name("1.1.0"))], True))
        self.assertTrue(os.access(self.m.program_path("net"), os.X_OK))
        self.assertEqual(self.rows(), [("1.2.0", True, False), ("1.1.0", False, True)])
        self.assertTrue(self.m.lib_files()[0]["back"]["newer"])
        self.assertEqual(self.back("1.2.0")[0], 0)
        self.assertEqual(self.state(), self.used("B", "434.500"))

    def test_a_roll_back_with_the_settings_from_then(self):
        self.run_version("1.1.0", "A", "433.500")
        self.run_version("1.2.0", "B", "434.500")
        self.assertEqual(self.back("1.1.0", "then")[0], 0)
        self.assertEqual(self.state(), self.used("A", "433.500"))
        self.assertEqual(self.back("1.2.0", "then")[0], 0)
        self.assertEqual(self.state(), self.used("B", "434.500"))

    def test_a_roll_back_that_does_not_run(self):
        self.run_version("1.1.0", "A", "433.500")
        self.run_version("1.2.0", "B", "434.500")
        for settings in ("keep", "then"):
            code, said = self.back("1.1.0", settings, works=False)
            self.assertEqual((code, said), (1, "Version 1.1.0 did not work: the page stopped again. The old version is back."))
            self.assertEqual((self.state(), self.jobs), (self.used("B", "434.500"), []))
            self.assertEqual(self.rows(), [("1.2.0", False, True), ("1.1.0", True, False)])
        self.assertEqual(self.back("1.1.0")[0], 0)

    def test_a_damaged_program_is_built_again(self):
        self.run_version("1.1.0", "A")
        self.run_version("1.2.0", "B")
        kept = next(row for row in self.m.roll_rows() if row["version"] == "1.1.0")["programs"]
        write(os.path.join(self.m.ROLL_DIR, kept["net"]["sha"]), "broken")
        self.assertEqual(self.back("1.1.0")[0], 0)
        made, commits, _freq = self.state()
        self.assertEqual((made, commits), (["host A", "net B"], {"host": "made-A", "net": "damaged"}))
        self.assertIn("The kept copy of DMRGateway is damaged. It is built again.", read(self.m.step_log("update")))
        self.assertEqual(self.jobs, [("update", self.name("1.1.0"))])

    def test_a_kept_list_that_is_damaged(self):
        self.run_version("1.1.0", "A")
        for text in ("{", "[]", '{"rows": 5, "keep": 5}', '{"rows": [5, {"name": 5}], "keep": [5]}'):
            write(self.m.ROLL_PATH, text)
            self.assertEqual(self.m.roll_keep(), [])
            self.assertEqual(len(self.m.lib_files()), 1)
        self.start("1.1.0")
        self.assertEqual(self.m.roll_keep(), [self.name("1.1.0")])
        os.remove(self.m.CONF_PATH)
        self.run_version("1.2.0")
        self.assertEqual(self.m.roll_rows()[0]["version"], "1.1.0")

    @unittest.skipUnless(shutil.which("git"), "git not installed")
    def test_the_sources_of_a_kept_version_stay(self):
        m, far = self.m, self.path("far")
        git = lambda *args: subprocess.run(["git", "-C", far, "-c", "user.name=x", "-c", "user.email=x@example.invalid", *args], check=True, capture_output=True, text=True).stdout.strip()
        os.makedirs(far)
        git("init", "-q")
        git("config", "uploadpack.allowAnySHA1InWant", "true")
        git("config", "uploadpack.allowFilter", "true")
        commits = []
        for number in range(3):
            write(os.path.join(far, "Makefile"), "all:\n\t@echo %d\n" % number)
            git("add", "-A")
            git("commit", "-q", "--no-gpg-sign", "-m", str(number))
            commits.append(git("rev-parse", "HEAD"))
        if os.geteuid() == 0:
            subprocess.run(["chown", "-R", "nobody", far], check=True)
        m.RETRY_SEC = 0
        prog = {"name": "One", "url": "file://" + far, "make": ()}
        os.makedirs(m.SOURCE_DIR)
        os.chmod(self.path(), 0o755)
        m.change_settings(lambda new: new.update(slow="off"))

        def get(commit):
            job = m.Job("update")
            job.build = tempfile.mkdtemp(dir=self.path())
            if os.geteuid() == 0:
                who = m.pwd.getpwnam("nobody")
                for path in (job.build, m.SOURCE_DIR):
                    os.chown(path, who.pw_uid, who.pw_gid)
            job.start("net")
            m.PROGRAMS = {"net": dict(prog, commit=commit)}
            src, got = m.source_ready(job, m.PROGRAMS["net"])
            m.sources_tidy(job)
            job.close()
            return got, read(os.path.join(src, "Makefile"))
        rows = lambda *wanted: write(m.ROLL_PATH, json.dumps({"rows": [{"name": "x", "sources": [["far", commit]]} for commit in wanted]}))
        for number, commit in enumerate(commits):
            rows(*commits[max(0, number - 1):number])
            self.assertEqual(get(commit), (commit, "all:\n\t@echo %d\n" % number))
        os.rename(far, far + "-gone")
        self.assertEqual(get(commits[1])[0], commits[1])
        kept = subprocess.run(["git", "-c", "safe.directory=*", "--git-dir=" + os.path.join(m.SOURCE_DIR, "far"), "for-each-ref", "--format=%(refname:lstrip=2)"], capture_output=True, text=True).stdout.split()
        self.assertEqual(sorted(kept), sorted(["source", commits[1]]))


ID_LIST = ("RADIO_ID,CALLSIGN,FIRST_NAME,LAST_NAME,CITY,STATE,COUNTRY\n"
           "3112345,ka1qrm,Dana,Doe,Hartford,Connecticut,United States\n"
           "1023007,VA3BOC,Hans,,Cornwall,Ontario,Canada\n"
           "2221234,IK2XYZ,\"Maria, Rosa\",,,,Italy\n"
           "3112345,W1AW,Again,,,,\n"
           "0,BAD,,,,,\nabc,BAD1,,,,,\n3112346,<b>x</b>,,,,,\n3112347,W1AB\n"
           "16777000,ZL9ZZ,\tKiri \u00c4  Q,,Bluff,,New Zealand\n").encode()


HOST_LIST = ("#\tDMR_Hosts.txt\n# Name\tDMR-ID\tIP/Hostname\tPassword\tPort #\n"
             "DMRGateway\t\t\t0000\t127.0.0.1\t\t\t\tnone\t\t62031\nXLX_307\t0000\t72.21.76.154\tpassw0rd\t62030\n"
             "BM_3102_United_States\t3102\t3102.master.brandmeister.network\tpassw0rd\t62031\nBM_2022_Greece\t2022\t2022.master.brandmeister.network\tpassw0rd\t62031\n"
             "TGIF_Network\t0000\ttgif.network\tpassw0rd\t62031\nFreeDMR_EU\t2349\tFreeDMReu.gb7fr.org.uk\tpassw0rd\t62031\n"
             "FD_AmComm_Arkansas       \t31051\t31051.amcomm.network\tPassw0rd\t62031\nHB_IT_ARI-RE_FVG_75\t0000\thblink.arifvg.it\tPASSWORD\t55575\n"
             "DMR+_IPSC2-SWISS\t335555\t195.225.116.246\tabc\t55555\n"
             "FD_BAD_PORT\t0\tx.example\tpassw0rd\t99999\nFD_BAD_HOST\t0\t<b>\tpassw0rd\t1\nFD_SHORT\t0\tx.example\n").encode()
HOST_ROWS = [["3102.master.brandmeister.network:62031", "BrandMeister", "3102 United States", ""], ["2022.master.brandmeister.network:62031", "BrandMeister", "2022 Greece", ""],
             ["tgif.network:62031", "TGIF", "Network", ""], ["freedmreu.gb7fr.org.uk:62031", "FreeDMR", "EU", "passw0rd"], ["31051.amcomm.network:62031", "AmComm", "Arkansas", "Passw0rd"],
             ["hblink.arifvg.it:55575", "ARI-RE FVG", "IT ARI-RE FVG 75", "PASSWORD"], ["195.225.116.246:55555", "DMR+", "SWISS", ""]]


class Ids(Updated):
    def setUp(self):
        super().setUp()
        self.older()
        self.m.IDS_LEAST = self.m.HOSTS_LEAST = 3
        self.data, self.hosts = ID_LIST, HOST_LIST
        self.m._gh_fetch_impl = lambda url, limit, head=None: self.asked.append(url) or (self.hosts if url == self.m.HOSTS_URL else self.data)
        self.m.Watch.read = lambda watch, args: None

    def ids(self, **body):
        said = self.m.ids_do(body)
        end = time.time() + 10
        while self.m.IDS["busy"] and time.time() < end:
            time.sleep(0.01)
        return said

    def test_the_list_is_sorted_and_every_id_is_found(self):
        self.assertEqual((self.m.ids_find(3112345), self.m.ids_view()["count"], self.m.ids_view()["at"]), (None, 0, 0))
        self.assertEqual(self.ids(action="get"), (200, "Getting the lists from pistar.uk and radioid.net."))
        self.assertEqual((self.m.ids_view()["said"], self.m.ids_view()["count"], self.asked), ("7 servers and 4 user IDs are here.", 4, ["https://www.pistar.uk/downloads/DMR_Hosts.txt", "https://radioid.net/static/user.csv"]))
        self.assertEqual([self.m.ids_find(number) for number in (1023007, 2221234, 3112345, 16777000, 1, 3112346, 16777215)],
                         [("VA3BOC", "Hans", "Cornwall, Ontario"), ("IK2XYZ", "Maria, Rosa", "Italy"), ("KA1QRM", "Dana", "Hartford, Connecticut"), ("ZL9ZZ", "Kiri \u00c4 Q", "Bluff"), None, None, None])
        self.data = b"RADIO_ID,CALLSIGN,FIRST_NAME,CITY,STATE,COUNTRY\n" + b"".join(b"%d,W%dAB,N%d,,,\n" % (n * 7, n % 10, n) for n in range(100, 1500))
        self.ids(action="get")
        self.assertEqual([n for n in range(100, 1500) if self.m.ids_find(n * 7) != ("W%dAB" % (n % 10), "N%d" % n, "") or self.m.ids_find(n * 7 + 1)], [])
        self.assertEqual(os.stat(self.m.IDS_PATH).st_mode & 0o777, 0o644)

    def test_a_wrong_answer_leaves_the_old_list(self):
        self.ids(action="get")
        for data in (b"", b"<html>busy</html>", ID_LIST.replace(b"CALLSIGN", b"NAME"), ID_LIST[:120], b"\x00" * 50):
            self.data = data
            self.ids(action="get")
            self.assertEqual((self.m.ids_view()["said"], self.m.ids_view()["tone"], self.m.ids_view()["count"]), ("7 servers are here. Not updated, radioid.net: what arrived is not the list of user IDs.", "bad", 4))

        self.hosts = b"<html>busy</html>"
        self.data = ID_LIST
        self.ids(action="get")
        self.assertEqual((self.m.ids_view()["said"], self.m.hosts_now()), ("4 user IDs are here. Not updated, pistar.uk: what arrived is not the list of servers.", HOST_ROWS))

        def fail(url, _limit, head=None):
            raise self.m.GhRejected("%s was not found on GitHub (HTTP 404) -- check the repo name and branch" % url.rsplit("/", 1)[-1])
        self.m._gh_fetch_impl = fail
        self.ids(action="get")
        self.assertEqual(self.m.ids_view()["said"], "Not updated, pistar.uk: DMR_Hosts.txt was not found on pistar.uk (HTTP 404). Not updated, radioid.net: user.csv was not found on radioid.net (HTTP 404).")
        self.assertEqual(self.m.ids_find(1023007)[0], "VA3BOC")

    def test_the_small_networks_get_their_name_from_their_servers(self):
        names = {"IT SICILIA DMO 70": "SICILIA", "IT SICILIA AG 71": "SICILIA", "US NC4ES Simplex": "NC4ES", "US NC4ES Duplex": "NC4ES", "US NE DMR": "NE DMR",
                 "CH IT ARAS SICILY": "ARAS SICILY", "CH IT ARAS SICILY 1": "ARAS SICILY", "GB UK CQ-NORTH": "CQ-NORTH", "RE LaReunion DMO70": "LaReunion",
                 "RE LaReunion DUP80": "LaReunion", "IT RADIOSCOUT-DMO": "RADIOSCOUT", "IT RADIOSCOUT-DUP": "RADIOSCOUT", "US Black Swamp WA8SRV": "Black Swamp WA8SRV",
                 "EA ADN DMR Hotspot": "ADN", "US FB Network": "FB Network", "DE A name[1]; that is=much|too long#": "A name1 that ismuchtoo l", "US": "US"}
        self.assertEqual(dict(zip(names, self.m.host_groups(list(names)))), names)
        line = "HB_XX_%s\t0\t%s\tpassw0rd\t62031\n"
        self.assertEqual([row[1:3] for row in self.m.hosts_read(line % ("One", "a.example") + line % ("Two", "A.example") + line % ("Three", "b.example"))], [["One", "XX One"], ["Three", "XX Three"]])

    def test_one_list_comes_when_it_is_wanted(self):
        self.assertEqual(self.ids(action="want", name="hosts"), (200, "Getting the lists from pistar.uk."))
        self.assertEqual((self.asked, self.m.lists_here()), ([self.m.HOSTS_URL], ["hosts"]))
        self.assertEqual(self.ids(action="want", name="hosts"), (200, "The list is here."))
        self.m.IDS["busy"] = True
        self.assertEqual(self.m.ids_do({"action": "want", "name": "rooms"}), (200, "The lists are on their way already."))
        self.m.IDS["busy"] = False
        for name in ("ids", "x", None):
            self.assertEqual(self.m.ids_do({"action": "want", "name": name})[0], 400)
        self.assertEqual(len(self.asked), 1)

    def test_the_servers_of_each_network(self):
        self.fill()
        mark = self.m.lists_mark(self.m.settings_now())
        self.assertEqual((self.m.settings_view()["hosts"], self.m.ids_view()["hosts"], self.m.ids_view()["nets"]), ([], 0, []))
        self.ids(action="get")
        self.assertEqual(self.m.settings_view()["hosts"], HOST_ROWS)
        self.assertEqual((self.m.ids_view()["hosts"], self.m.ids_view()["nets"]), (7, [("BrandMeister", 2), ("AmComm", 1), ("DMR+", 1), ("FreeDMR", 1), ("TGIF", 1), ("Others", 1)]))
        self.assertNotEqual(self.m.lists_mark(self.m.settings_now()), mark)
        for address, _net, label, word in HOST_ROWS[3:6]:
            self.assertEqual(self.m.save_net({"action": "save", "net": {"name": label[:24], "address": address, "password": word, "prefix": self.m.free_prefix(self.m.settings_now()["nets"])}})[0], 200)
        self.ids(action="remove")
        self.assertEqual((self.m.settings_view()["hosts"], self.m.lists_mark(dict(self.m.settings_now(), nets=[])) != mark), ([], True))

    def test_calls_show_their_call_sign_and_name(self):
        self.fill()
        self.ids(action="get")
        self.m.units_state = lambda: {"mmdvmhost.service": {"active": "active", "found": True, "text": "Running", "tone": "ok"}}
        self.m.WATCH.feed("mmdvmhost.service", time.time(), HEARD[3])
        now = self.m.status_view()["now"]
        self.assertEqual((now["from"], now["id"], now["name"], now["where"]), ("KA1QRM", "3112345", "Dana", "Hartford, Connecticut"))
        self.assertEqual([self.m.ids_who(text) for text in ("311234501", "W1AW", "12", "", "999999999")], [("KA1QRM", "Dana", "Hartford, Connecticut"), None, None, None, None])
        self.assertEqual(self.ids(action="remove"), (200, "The lists are removed."))
        now = self.m.status_view()["now"]
        self.assertEqual((now["from"], "id" in now, self.m.ids_view()["count"]), ("3112345", False, 0))
        self.assertEqual(self.ids(action="remove")[0], 200)

    def test_the_daily_update_waits_for_the_night_and_for_quiet(self):
        due, hour = self.m.ids_due, [3]
        self.fill()
        self.m.time = unittest.mock.Mock(wraps=time, localtime=lambda now=None: time.struct_time((2026, 12, 28, hour[0], 0, 0, 0, 1, 0)))
        self.assertFalse(due())
        self.ids(action="get")
        self.assertFalse(due())
        self.m.IDS["tried"] = float("-inf")
        aged = lambda hours: os.utime(self.m.IDS_PATH, (time.time() - hours * 3600,) * 2)
        self.assertFalse(due())
        aged(21)
        self.assertTrue(due())
        hour[0] = 14
        self.assertFalse(due())
        aged(37)
        self.assertTrue(due())
        self.m.WATCH.feed("mmdvmhost.service", time.time(), HEARD[3])
        self.assertFalse(due())
        self.m.WATCH.feed("mmdvmhost.service", time.time(), ENDED)
        self.assertFalse(due())
        self.m.IDS_QUIET_SEC = 0
        self.assertTrue(due())
        self.assertEqual(self.ids(action="daily", on=False), (200, "The lists stay as they are until you press Update."))
        self.assertEqual((due(), json.loads(read(self.m.CONF_PATH))["ids_daily"], self.m.ids_view()["daily"]), (False, False, False))
        self.ids(action="daily", on=True)
        self.asked.clear()
        self.m.ids_keep()
        self.assertEqual((bool(self.asked) or self.m.IDS["busy"], due()), (True, False))
        for body in ({}, {"action": "daily"}, {"action": "daily", "on": 1}, {"action": "x"}):
            self.assertEqual(self.m.ids_do(body), (400, "Unknown action."))

    def test_one_download_at_a_time(self):
        self.m.IDS["busy"] = True
        try:
            self.assertEqual([self.m.ids_do({"action": what})[0] for what in ("get", "remove")], [409, 409])
        finally:
            self.m.IDS["busy"] = False


class Updates(Updated):
    def test_stable_is_the_start_and_says_when_there_is_nothing(self):
        view = self.m.update_view()
        self.assertEqual((view["channel"], view["follows"], view["found"], view["files"], view["bar"], view["swap"]["running"]), ("stable", False, None, [], None, False))
        self.assertEqual(self.do("check"), (200, "No stable version on GitHub yet. The Testing channel has the newest one."))
        self.assertEqual(self.do("update")[1], "No stable version on GitHub yet. The Testing channel has the newest one.")
        self.assertEqual((self.names(), set(self.asked)), ([], {"stable.json"}))
        data = self.git[self.name("0.8.0")]
        self.stable = {"dmrgate": {"file": self.name("0.8.0"), "blob": self.m._git_blob_id(data), "commit": "b" * 40}}
        self.assertEqual(self.do("update"), (200, "Downloaded version 0.8.0. Press Install on it to use it."))

    def test_the_channel_is_install_monitor_s_when_it_is_here(self):
        self.testing()
        self.assertIn("channel", read(self.m.INSTMON_CONF))
        self.assertEqual(self.m.update_do({"action": "channel", "channel": "nightly"})[0], 400)
        write(self.path("units", "instmon.service"), "")
        self.assertEqual(self.m.update_view()["follows"], True)
        self.assertEqual(self.m.update_do({"action": "channel", "channel": "stable"}), (409, "Install Monitor is on this Pi. Change the channel there."))
        self.assertEqual(self.m.channel_get(), "testing")

    def test_update_gets_the_newest_and_clears_old_copies(self):
        self.testing()
        for number in ("0.6.0", "0.7.0", "0.9.0"):
            write(os.path.join(self.folder, self.name(number)), version(number).decode())
        self.assertEqual(self.m.update_do({"action": "lock", "name": self.name("0.6.0"), "locked": True})[0], 200)
        self.assertEqual(self.do("check"), (200, "Version 1.0.0 is the newest on GitHub."))
        self.assertEqual(self.m.update_view()["found"], {"version": "1.0.0", "text": "Update available", "tone": "warn"})
        self.asked.clear()
        self.assertEqual(self.do("update"), (200, "Downloaded version 1.0.0. Press Install on it to use it. Deleted the old copy %s." % self.name("0.7.0")))
        self.assertEqual(self.asked, [self.name("1.0.0")])
        self.assertEqual([(row["version"], row["installed"], row["locked"], row["old"]) for row in self.m.lib_files()],
                         [("1.0.0", False, False, False), ("0.9.0", True, False, False), ("0.6.0", False, True, True)])
        self.assertEqual(self.m.update_view()["found"], {"version": "1.0.0", "text": "In the library, not installed", "tone": "warn"})
        self.assertEqual(self.do("update"), (200, "Version 1.0.0 is in the library already. Press Install on it to use it."))
        self.assertEqual(len(self.asked), 1)
        self.m.UPDATE["fresh"] -= self.m.GH_FRESH_SEC
        self.do("update")
        self.assertEqual(self.asked[1], self.m.GITHUB_API_LIST_URL.rsplit("/", 1)[-1])
        os.rename(os.path.join(self.folder, self.name("1.0.0")), os.path.join(self.folder, self.name("1.1.0")))
        write(os.path.join(self.folder, self.name("1.1.0")), version("1.1.0").decode())
        self.assertEqual(self.do("update"), (200, "The library has version 1.1.0, newer than GitHub's 1.0.0. Nothing was replaced."))

    def test_a_wrong_download_is_not_kept(self):
        self.testing()
        name = self.name("1.0.0")
        for data, why in ((version("1.0.0", "print(\n"), r"line 12: SyntaxError: .* was never closed\.$"), (version("1.0.0").replace(b"dmrgate.service", b"instmon.service"), "it is not a version of DMR_1701_Gateway")):
            self.git[name] = data
            self.assertRegex(self.do("update")[1], "^Not updated: .*" + why)
            self.assertEqual((self.names(), self.m.UPDATE["tone"]), ([], "bad"))
        for data, why in ((b"\xff" + version("1.0.0"), "it is not a text file"), (version("1.1.0"), "it says it is version 1.1.0")):
            with self.assertRaisesRegex(self.m.GhRejected, why):
                self.m.file_checked(name, data, {"blob": self.m._git_blob_id(data), "version": "1.0.0"})
        self.git[name] = version("1.0.0")
        self.do("check")
        real, self.fetch = self.fetch, None
        self.m._gh_fetch_impl = lambda url, limit, head=None: real(url, limit, head) + b"#"
        self.assertEqual(self.do("update"), (200, "Not updated: the download does not match the file GitHub listed. Press Check GitHub again."))

        def down(_url, _limit, head=None):
            raise self.m.GhRejected("could not reach GitHub")
        self.m._gh_fetch_impl = down
        self.assertEqual(self.do("check"), (200, "Not updated: could not reach GitHub."))
        self.assertEqual(self.names(), [])

    def test_only_one_thing_at_a_time(self):
        self.m.UPDATE["busy"] = "check"
        try:
            for body in ({"action": "check"}, {"action": "update"}, {"action": "channel", "channel": "testing"}):
                self.assertEqual(self.m.update_do(body), (409, "GitHub is being read already."))
        finally:
            self.m.UPDATE["busy"] = ""
        self.assertEqual(self.m.update_do({"action": "x"}), (400, "Unknown action."))

    def test_lock_and_delete(self):
        name = self.name("0.7.0")
        write(os.path.join(self.folder, name), version("0.7.0").decode())
        self.assertEqual(self.do("lock", name=name, locked=True)[0], 200)
        self.assertEqual(self.do("delete", name=name), (409, "%s is locked." % name))
        self.assertEqual(self.do("lock", name=name, locked=False)[0], 400)
        self.assertEqual(self.do("lock", name=name, locked=False, confirm=True)[0], 200)
        for bad in ("../" + name + "x", "", None, 5, "/etc/passwd", "dmrgate.json"):
            self.assertEqual(self.do("delete", name=bad), (404, self.m.NO_FILE))
        self.assertEqual(self.do("delete", name=name), (200, "Deleted %s." % name))
        self.assertEqual(self.names(), [])

    def test_a_file_is_changed_by_hand(self):
        name = self.name("0.7.0")
        path = write(os.path.join(self.folder, name), version("0.7.0").decode())
        seen = self.m.lib_view(name)
        self.assertEqual((seen["text"], seen["path"], seen["exists"]), (version("0.7.0").decode(), path, True))
        new = version("0.7.0", "    pass\n")
        self.assertEqual(self.m.lib_save(name, new, seen["mark"])[0], 200)
        for data, mark, why in ((new, seen["mark"], "changed after you opened it"), (new + b"(", self.m.lib_view(name)["mark"], r"^Line \d+: SyntaxError: .*\. Nothing was saved\.$")):
            with self.assertRaisesRegex(self.m.SettingsError, why):
                self.m.lib_save(name, data, mark)
        self.do("lock", name=name, locked=True)
        with self.assertRaisesRegex(self.m.SettingsError, "is locked"):
            self.m.lib_save(name, version("0.7.0"), self.m.lib_view(name)["mark"])
        self.assertEqual(read(path), new.decode())
        self.assertEqual(self.m.lib_save("notes.py", b"x", "")[0], 400)
        self.assertEqual(self.m.lib_save(name, b"x", "")[0], 409)
        self.assertEqual(self.m.lib_save(self.name("0.5.0"), version("0.5.0"), "")[0], 200)

    def test_an_install_is_a_job_of_its_own(self):
        name = self.name("1.0.0")
        path = write(os.path.join(self.folder, name), version("1.0.0").decode())
        write(os.path.join(self.folder, self.name("0.2.0")), "VERSION = \"0.2.0\"\n")
        asked = []
        self.m.unit_spawn = lambda *args: asked.append(args) or ""
        self.assertEqual(self.do("install", name="nothing.py"), (404, self.m.NO_FILE))
        self.assertEqual(self.do("install", name=self.name("0.2.0")), (409, "%s was not installed: it is not a version of DMR_1701_Gateway." % self.name("0.2.0")))
        self.m.job_save(dict(self.m._job_blank(), running=True, pid=os.getpid(), started=time.time()))
        real, self.m._pid_is_job = self.m._pid_is_job, lambda _pid, _word=b"": True
        self.assertIn("being built", self.do("install", name=name)[1])
        self.m.job_save(self.m._job_blank())
        self.assertEqual(asked, [])
        self.assertEqual(self.do("install", name=name), (200, "Installing version 1.0.0. This page restarts."))
        self.assertEqual(asked, [("dmrgate-update", "--swap", path)])
        self.assertEqual(self.do("install", name=name), (409, "An install is running."))
        self.assertEqual(self.m.job_start("install"), (409, "This page is being updated. Try again in a minute or two."))
        self.m._pid_is_job = real
        self.m.swap_save(dict(self.m.swap_now(), running=True, pid=1))
        self.assertEqual((self.m.swap_now()["running"], self.m.swap_now()["message"]), (False, "The install stopped before it finished."))
        self.m.unit_spawn = lambda *args: "no systemd-run"
        self.assertEqual((self.do("install", name=name), self.m.swap_now()["running"]), ((500, "no systemd-run"), False))

    def swap(self, *results):
        path = write(os.path.join(self.folder, self.name("1.0.0")), version("1.0.0").decode())
        self.m.swap_save(dict(self.m.swap_blank(), running=True, version="1.0.0"))
        ran, left = [], list(results)
        self.m.stream_job = lambda argv, say, _status, timeout=0: ran.append(argv[1:]) or say("installer output") or left[0][0]
        self.m.page_steady = lambda: left.pop(0)[1]
        if results[0][0]:
            self.m.page_steady = lambda: ""
            self.m.stream_job = lambda argv, say, _status, timeout=0: ran.append(argv[1:]) or left.pop(0)[0]
        code = self.m.swap_job(path)
        return code, [os.path.basename(argv[0]) + " " + argv[1] for argv in ran], self.m.swap_now()

    def test_a_good_version_stays(self):
        code, ran, now = self.swap((0, ""))
        self.assertEqual((code, ran, now["ok"], now["running"], now["message"]), (0, [self.name("1.0.0") + " --install"], True, False, "Version 1.0.0 is installed and running."))
        self.assertIn(self.name("0.9.0"), self.names())
        self.assertIn("installer output", read(self.m.step_log("update")))

    def test_a_bad_version_is_put_back(self):
        both = [self.name("1.0.0") + " --install", self.name("0.9.0") + " --install"]
        code, ran, now = self.swap((0, "the page stopped again"), (0, ""))
        self.assertEqual((code, ran, now["message"]), (1, both, "Version 1.0.0 did not work: the page stopped again. The old version is back."))
        code, ran, now = self.swap((3, ""), (0, ""))
        self.assertEqual((code, ran, now["message"]), (1, both, "Version 1.0.0 did not work: its installer ended with error 3. The old version is back."))
        code, ran, now = self.swap((0, "the page did not come up"), (0, "the page did not come up"))
        self.assertIn("the old version did not come back either", now["message"])

    def test_steady_means_the_same_program_goes_on_answering(self):
        clock = [0]
        self.m.time = unittest.mock.Mock(wraps=time, monotonic=lambda: clock[0], sleep=lambda secs: clock.__setitem__(0, clock[0] + secs))
        pids, answers = ["7"], [True]
        self.m.service_pid = lambda: pids[0] if len(pids) == 1 else pids.pop(0)
        self.m.page_answers = lambda: answers[0]
        self.assertEqual((self.m.page_steady(), clock[0]), ("", self.m.SWAP_STEADY_SEC))
        pids[:] = ["7", "7", "7", "8"]
        self.assertEqual(self.m.page_steady(), "the page stopped again")
        answers[0] = False
        self.assertEqual(self.m.page_steady(), "the page did not come up")
        self.assertEqual(self.m._systemctl("show", "x").returncode, 0)


class Web(Base):
    def setUp(self):
        super().setUp()
        fake_feed(self.m)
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

    def test_the_library_routes(self):
        name = Updated.name("0.7.0")
        up = "/api/library/upload?name=" + name
        self.assertEqual(self.call("POST", up, version("0.7.0"), auth=False)[0], 401)
        self.assertEqual(self.call("POST", up, version("0.7.0"), xhr=False)[0], 403)
        self.assertEqual(self.call("POST", up, b"")[0], 400)
        with contextlib.closing(http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=20)) as conn:
            conn.putrequest("POST", up)
            for key, value in (("Cookie", "asl_dvs_session=good"), ("X-Requested-With", "XMLHttpRequest"), ("Content-Length", str(self.m.MAX_UPLOAD_BYTES + 1))):
                conn.putheader(key, value)
            conn.endheaders()
            self.assertEqual(conn.getresponse().status, 400)
        self.assertEqual(self.m.lib_files(), [])
        self.assertEqual(self.call("POST", up, version("0.7.0"))[1]["ok"], True)
        self.assertEqual(self.call("GET", "/api/library/download?name=" + name), (200, version("0.7.0")))
        self.assertEqual(self.call("GET", "/api/library/file?name=" + name)[1]["text"], version("0.7.0").decode())
        for bad in ("", "../../etc/passwd", "x.py", "%00"):
            self.assertEqual(self.call("GET", "/api/library/download?name=" + bad)[0], 404)
            self.assertEqual(self.call("GET", "/api/library/file?name=" + bad)[0], 400)
        self.assertEqual(self.call("POST", "/api/update", {"action": "delete", "name": name})[1], {"ok": True, "message": "Deleted %s." % name})
        self.assertEqual(self.call("GET", "/api/install/log?step=update")[0], 200)

    def test_views_answer(self):
        for path in ("/api/status", "/api/settings", "/api/system", "/api/log?which=page", "/api/install/log?step=host", "/api/install/plan", "/api/heard", "/api/heard?all=1", "/api/files", "/api/ids", "/api/file?name=dmrgate.json"):
            code, reply = self.call("GET", path)
            self.assertEqual((code, reply["ok"]), (200, True), path)
        self.assertEqual(self.call("GET", "/api/log?which=zz")[0], 400)
        for step in ("", "../install", "zz"):
            self.assertEqual(self.call("GET", "/api/install/log?step=" + step)[0], 400)
        self.assertFalse([ip for ip in self.call("GET", "/api/system")[1]["net"]["ips"] if ip.startswith("127.")])

    def test_settings_errors_have_a_message(self):
        code, reply = self.call("POST", "/api/settings", {"radio": {"freq": "1"}})
        self.assertEqual((code, reply), (400, {"ok": False, "message": "Type the frequency in MHz, for example 438.800."}))
        self.assertEqual(self.call("POST", "/api/settings", "[1]")[0], 400)
        self.assertEqual(self.call("POST", "/api/settings", "x" * 70000)[0], 400)
        for path, body in (("/api/net", {"action": "save", "net": 5}), ("/api/net", {}), ("/api/favs", {}), ("/api/favs", {"favs": [{}]}),
                           ("/api/favorites-file", {}), ("/api/favorites-file", {"text": "x"})):
            code, reply = self.call("POST", path, body)
            self.assertEqual((code, reply["ok"], bool(reply["message"])), (400, False, True), path)
        self.assertEqual(self.call("POST", "/api/tune", {"net": "BrandMeister", "tg": "91"})[0], 409)

    def test_the_file_editor_s_errors_have_a_message(self):
        for code, reply in (self.call("GET", "/api/file?name=DMRGateway.ini"), self.call("GET", "/api/file"), self.call("GET", "/api/file?name=../../shadow"),
                            self.call("POST", "/api/file", {"name": ["x"]}), self.call("POST", "/api/file", {"name": "dmrgate.json", "text": "{", "mark": "old"})):
            self.assertEqual((code, reply["ok"], bool(reply["message"])), (400, False, True))
        self.assertFalse(os.path.exists(self.m.CONF_PATH))
        view = self.call("GET", "/api/file?name=dmrgate.json")[1]
        self.assertEqual(self.call("POST", "/api/file", {"name": "dmrgate.json", "text": view["text"].replace("438.800", "433.500"), "mark": view["mark"]})[0], 200)
        self.assertEqual(self.m.load_settings()["radio"]["freq"], "433.500")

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
  const out = { errors: [], spill: {}, wide: {}, dialog: {}, folds: [], row: {}, toast: null };
  const spill = () => [...document.querySelectorAll("button")].filter((b) => b.offsetParent && b.scrollWidth > b.clientWidth + 1).map((b) => b.textContent)
    .concat([...document.querySelectorAll(".card")].filter((c) => c.offsetParent && c.scrollWidth > c.clientWidth + 1).map((c) => "card " + c.textContent.slice(0, 30)))
    .concat([...document.querySelectorAll(".slot")].filter((x) => x.offsetParent && x.scrollWidth > x.clientWidth + 1).map(() => "row"));
  const box = (sel) => { const r = document.querySelector(sel).getBoundingClientRect(); return [r.left, r.top, innerWidth - r.right, innerHeight - r.bottom].map(Math.round); };
  for (const [w, h] of [[320, 300], [390, 844], [768, 900], [1280, 900]]) {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    page.setDefaultTimeout(8000);
    page.on("pageerror", (e) => out.errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error" && !/status of 400/.test(m.text()) && !(/status of 409/.test(m.text()) && /tune$/.test(m.location().url))) out.errors.push(m.text()); });
    await page.goto(input.url);
    await page.waitForSelector("#favs .fav");
    out.first = await page.evaluate(() => document.querySelector("nav [aria-selected=true]").id);
    for (const tab of ["gateway", "edit", "system"]) {
      await page.click("#tab-" + tab);
      if (tab === "edit") {
        const folds = () => page.$$eval("#p-edit [data-fold]", (x) => x.filter((b) => b.getClientRects().length).map((b) => [b.textContent, b.getAttribute("aria-expanded"), document.getElementById(b.dataset.fold).getBoundingClientRect().height > 0]));
        out.folds.push(await folds());
        for (const b of await page.$$("#p-edit [data-fold]")) if (await b.isVisible()) await b.click();
        await page.waitForSelector("[data-file]");
        out.folds.push(await folds());
        out.lines = [await page.textContent("#hotline"), await page.textContent("#dmline")];
        await page.evaluate(() => Object.defineProperty(navigator, "clipboard", { value: { writeText: async (text) => { window.copied = text; } } }));
        await page.click("#dmcopy");
        await page.waitForFunction(() => document.querySelector("#dmcopy").textContent === "Copied!");
        out.lines.push(await page.evaluate(() => window.copied), await page.$$eval("#facts div", (x) => x.length));
        await page.click("#insteps summary");
        await page.waitForFunction(() => /Building/.test(document.querySelectorAll("#steps pre")[2].textContent));
        await page.click("[data-net=TGIF]");
      }
      if (tab === "system") { for (const b of await page.$$("#p-system [data-fold]")) if (await b.isVisible()) await b.click(); await page.waitForSelector(".svc"); }
      if (tab === "gateway") await page.waitForSelector("#heard .tgb");
      if (tab === "gateway") out.row[w] = await page.$$eval("#trow button", (x) => { const wide = x.map((b) => b.getBoundingClientRect().width); return [x.map((b) => b.textContent), Math.max(...wide) - Math.min(...wide) < 1, x.every((b) => b.scrollWidth <= b.clientWidth)]; });
      out.spill[w + tab] = await page.evaluate(spill);
      out.wide[w + tab] = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    }
    await page.click("#p-system [data-pwr] .red");
    out.dialog[w] = await page.evaluate(box, "#ask");
    await page.click("#askno");
    if (w === 320) {
      await page.click("#tab-edit");
      for (const b of await page.$$("#p-edit [data-fold]")) if (await b.isVisible() && await b.getAttribute("aria-expanded") === "false") await b.click();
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
      await page.click("#tab-edit");
      await page.fill("[aria-label='BrandMeister favorite 5, name']", "No number");
      await page.click("#esave");
      await page.waitForFunction(() => /needs its talkgroup number/.test(document.getElementById("toast").textContent));
      out.over = await page.evaluate(box, "#toast");
      out.gap = await page.evaluate(() => { const bar = document.getElementById("savebar").getBoundingClientRect(); return [bar.bottom <= innerHeight, bar.top - document.getElementById("toast").getBoundingClientRect().bottom]; });
      await page.click("[aria-label='Clear BrandMeister favorite 5']");
      await page.click("#tab-edit");
      for (const b of await page.$$("#p-edit [data-fold]")) if (await b.isVisible() && await b.getAttribute("aria-expanded") === "false") await b.click();
      await page.click("#rundo");
      out.undone = await page.inputValue("#freq");
      await page.click("#power button:nth-child(1)");
      await page.click("#rsave");
      await page.waitForFunction(() => /^Saved/.test(document.getElementById("toast").textContent));
      out.saved = await page.evaluate(async () => (await (await fetch("/api/settings")).json()).radio.power);
    }
    if (w === 1280) {
      const said = async (work) => { await page.evaluate(() => { document.getElementById("toast").hidden = true; }); await work(); await page.waitForFunction(() => { const t = document.getElementById("toast"); return !t.hidden && !/^(Tuning|Disconnecting)/.test(t.textContent); }); return page.textContent("#toast"); };
      const card = (name) => page.locator("#nets .card", { has: page.locator("[data-net='" + name + "']") });
      const names = (name) => card(name).locator(".slot:not(.blank)").evaluateAll((x) => x.map((r) => [...r.querySelectorAll("input")].map((n) => n.value).join(" ")));
      const field = (what) => page.getByLabel(what, { exact: true });
      await page.click("#tab-gateway");
      out.air = await page.textContent("#air");
      out.under = await page.evaluate(() => [...document.querySelectorAll("#picks .card")].filter((n) => n.getClientRects().length).every((n) => n.getBoundingClientRect().bottom < document.getElementById("path").getBoundingClientRect().top) && [...document.getElementById("picks").children].map((n) => n.id).join() === "favcard,duo,notes" && document.getElementById("picks").nextElementSibling.id === "path");
      out.path = await page.$$eval(".stop", (x) => x.map((n) => n.textContent));
      const list = async () => [await page.inputValue("#tnet"), ...await page.$$eval("#favs > :not(.blank)", (x) => x.map((n) => n.className === "fav" ? n.textContent : "(" + n.textContent + ")"))];
      out.lists = [await list()];
      out.favrows = await page.evaluate(() => {
        const box = document.getElementById("favs"), cards = [...document.querySelectorAll("#picks > .card")].map((n) => n.getBoundingClientRect()), rows = [...box.children].map((n) => n.getBoundingClientRect());
        return [rows.length, new Set(rows.map((r) => r.width + "x" + r.height)).size, cards.length, Math.abs(cards[0].width - document.getElementById("air").getBoundingClientRect().width) < 1, box.scrollHeight > box.clientHeight, getComputedStyle(box).overflowY];
      });
      await page.selectOption("#tnet", "TGIF");
      out.lists.push(await list());
      await page.waitForTimeout(3500);
      out.lists.push(await list());
      out.tuned = await said(() => page.click("#favs .fav:nth-child(1)"));
      await page.waitForSelector("#favs .fav:nth-child(1)[aria-pressed=true]");
      out.pend = await page.isHidden("#pend");
      out.quiet = await page.textContent("#path");
      await page.selectOption("#tnet", "BrandMeister");
      await page.evaluate(() => { scrollTo(0, 40); document.getElementById("favs").firstChild.id = "olddrawing"; });
      await page.type("#tnum", "31x48");
      out.typedtg = await said(() => page.press("#tnum", "Enter"));
      await page.waitForSelector("#olddrawing", { state: "detached" });
      out.favstay = await page.evaluate(() => scrollY);
      out.start = [await said(() => page.click("#tstart")), await page.textContent("#tstart"), await page.isHidden("#pend")];
      const size = page.viewportSize();
      await page.setViewportSize({ width: size.width, height: await page.evaluate(() => Math.ceil(document.getElementById("tstart").getBoundingClientRect().bottom + scrollY) + 20) });
      await page.evaluate(() => scrollTo(0, 0));
      await said(() => page.click("#tstart"));
      await page.waitForTimeout(100);
      out.clear = await page.evaluate(() => { const at = (id) => document.getElementById(id).getBoundingClientRect(), t = at("toastnote"), b = at("tstart"); return [t.top >= 0 && t.bottom <= innerHeight, t.top >= at("favs").top, b.bottom <= t.top]; });
      await page.setViewportSize(size);
      out.above = await page.evaluate(() => { const at = (id) => document.getElementById(id).getBoundingClientRect(); const row = ["tstart", "toff", "txoff"].map(at), net = at("tnet"), end = at("tsave"); return [row.every((b) => b.top >= net.bottom && b.top - net.bottom < 12 && b.bottom <= at("favs").top), row[0].right < row[1].left && row[1].right < row[2].left, Math.abs(row[0].left - net.left) < 1 && Math.abs(row[2].right - end.right) < 1]; });
      const off = (is) => page.waitForFunction((want) => document.getElementById("toff").disabled === want, is);
      await page.click("#tnet");
      await off(true);
      await page.waitForTimeout(1200);
      out.listopen = await page.$$eval("#trow button", (x) => x.every((b) => b.disabled));
      await page.keyboard.press("Escape");
      await off(false);
      await page.focus("#tnet");
      await page.keyboard.press("Space");
      await off(true);
      await page.keyboard.press("Enter");
      await off(false);
      await page.click("#toff");
      await page.waitForFunction(() => document.querySelector("#toast").textContent === "Keyed up." && /^Disconnected/.test(document.querySelector("#pend").textContent));
      out.off = [await page.textContent("#pend"), await page.textContent("#path")];
      out.tx = await said(() => page.click("#txoff"));
      await page.fill("#tnum", "3148");
      await page.click("#tsave");
      out.name = [await page.textContent("#toast"), await page.evaluate(() => document.activeElement.getAttribute("aria-label"))];
      await page.keyboard.type("Texas");
      out.dirty = [await page.textContent("#enote"), await page.isDisabled("#esave"), await page.evaluate(() => getComputedStyle(document.getElementById("savebar")).position)];
      out.shut = await page.$$eval("#p-edit [data-fold]", (x) => x.filter((b) => b.getAttribute("aria-expanded") === "true").map((b) => b.dataset.fold));
      for (const b of await page.$$("#p-edit [data-fold]")) if (await b.isVisible() && await b.getAttribute("aria-expanded") === "false") await b.click();
      await field("Move BrandMeister favorite 5 up").click();
      out.moved = await page.evaluate(() => document.activeElement.getAttribute("aria-label"));
      await field("Clear BrandMeister favorite 1").click();
      await field("TGIF favorite 2, talkgroup number").fill("50x09050");
      await field("TGIF favorite 3, name").fill("No number");
      out.nonum = await said(() => page.click("#esave"));
      out.spot = await page.evaluate(() => document.activeElement.getAttribute("aria-label"));
      await field("Clear TGIF favorite 3").click();
      await page.waitForTimeout(3500);
      out.kept = [await names("BrandMeister"), await names("TGIF")];
      out.held = [await said(() => page.click("#ffile")), await said(() => page.click("#fnode"))];
      const saves = () => page.$$eval("[data-save]", (all) => all.map((b) => [b.dataset.save, b.disabled, b.getBoundingClientRect().top >= b.closest(".card").querySelector(".slots").getBoundingClientRect().bottom]));
      out.saves = [await saves()];
      out.esaid = await said(() => page.click("[data-save=TGIF]"));
      await page.waitForFunction(() => !document.querySelector("#savebar.dirty"));
      out.names = [await names("BrandMeister"), await names("TGIF"), await page.textContent("#enote")];
      out.saves.push(await saves());
      out.flat = await page.evaluate(async () => (await (await fetch("/api/settings")).json()).favs.map((f) => f.net + " " + f.label));
      await field("TGIF favorite 1, name").fill("Mothership now");
      await page.click("#ereload");
      await page.click("#askno");
      out.stays = await field("TGIF favorite 1, name").inputValue();
      out.open = [await page.isVisible("#nform")];
      await page.click("[data-net=TGIF]");
      out.open.push(await page.isVisible("#nform"));
      await page.selectOption("#nnet", "|");
      await page.fill("#nname", "TGIF two");
      await said(() => page.click("#nsave"));
      out.renamed = [await names("TGIF two"), await page.textContent("#enote"), await page.isHidden("#nform")];
      await page.click("[data-net='TGIF two']");
      await page.fill("#nname", "TGIF");
      await said(() => page.click("#nsave"));
      await page.click("#ereload");
      await page.click("#askyes");
      await page.waitForFunction(() => !document.querySelector("#savebar.dirty"));
      out.reloaded = await names("TGIF");
      await card("TGIF").getByRole("button", { name: "Hide" }).click();
      out.hid = [await field("TGIF favorite 1, name").isVisible(), await page.getAttribute("[data-fold=eds-TGS-TGIF]", "aria-expanded"), await page.textContent("[data-fold=eds-TGS-TGIF]")];
      await page.click("[data-fold=eds-TGS-TGIF]");
      for (let n = 3; n <= 10; n++) await field("TGIF favorite " + n + ", talkgroup number").fill(String(700 + n));
      await card("TGIF").getByRole("button", { name: "10 more rows" }).click();
      out.rows = [await card("TGIF").locator(".slot").count(), await page.evaluate(() => document.activeElement.getAttribute("aria-label")), (await names("TGIF")).length];
      await page.click("#ereload");
      await page.click("#askyes");
      await page.waitForFunction(() => !document.querySelector("#savebar.dirty"));
      await page.click("#nadd");
      out.prefix = await page.inputValue("#npre");
      await page.selectOption("#nnet", "|");
      const offered = async () => [await page.$$eval("#npre option", (x) => x.map((o) => o.value).join("")), await page.inputValue("#npre"), (await page.textContent("#prenote")).split("plain number.")[1]];
      await page.fill("#naddr", "tgif.network");
      out.same = [await offered()];
      await page.fill("#naddr", "3102.master.brandmeister.network");
      out.same.push((await offered()).slice(0, 2));
      await page.fill("#naddr", "78.129.135.58:55555");
      out.same.push(await offered());
      await page.fill("#nname", "TGIF 2");
      await page.fill("#naddr", "TGIF.network:62031");
      await page.fill("#nword", "key-of-tgif");
      out.same.push(await said(() => page.click("#nsave")));
      await page.waitForFunction(() => document.querySelectorAll("#nets .card").length === 8);
      out.twin = await card("TGIF 2").locator("small").textContent();
      await page.click("[data-net='TGIF 2']");
      await page.selectOption("#npre", "8");
      await said(() => page.click("#nsave"));
      await page.waitForFunction(() => /prefix 8/.test(document.querySelector("#nets .card:nth-child(2) small").textContent));
      await page.click("[data-net=TGIF]");
      out.same.push(await offered());
      await page.selectOption("#npre", "5");
      await said(() => page.click("#nsave"));
      await page.click("[data-net='TGIF 2']");
      await page.click("#ndrop");
      await page.click("#askyes");
      await page.waitForFunction(() => document.querySelectorAll("#nets .card").length === 7);
      await page.click("#nadd");
      await page.selectOption("#nnet", "FreeDMR");
      await page.fill("#naddr", "freedmr.example.com");
      out.most = await page.inputValue("#nword");
      await page.fill("#nword", "");
      out.nopass = await said(() => page.click("#nsave"));
      await page.fill("#nword", "secret-word");
      await said(() => page.click("#nsave"));
      await page.click("[data-net=FreeDMR]");
      out.pw = [await page.inputValue("#nword"), await page.getAttribute("#nword", "type"), await page.getAttribute("#nword", "autocomplete"), await page.$$eval("#p-edit input[type=password]", (x) => x.length)];
      await page.fill("#nword", "");
      out.pw.push(await said(() => page.click("#nsave")));
      await page.click("#ndrop");
      await page.click("#askyes");
      await page.waitForFunction(() => document.querySelectorAll("#nets .card").length === 7);
      out.from = [await page.isVisible("#fnode"), await card("TGIF").locator("small").textContent()];
      out.file = await said(() => page.setInputFiles("#ffin", { name: "nodetalker_favorites.conf", mimeType: "text/plain", buffer: Buffer.from("[DMR_SERVERS]\nTGIF|x|tgif.network:62031|\n[DMR_TGIF]\nNew one|77\n") }));
      await page.waitForFunction(() => document.querySelectorAll("#nets .slot:not(.blank)").length === 7);
      out.copied = await said(() => page.click("#fnode"));
      await page.click("#tab-gateway");
      await page.selectOption("#tnet", "BrandMeister");
      out.shown = [await page.inputValue("#tnet")];
      const heard = () => page.$$eval("#heard tr", (x) => x.map((n) => [...n.children].slice(1).map((c) => c.innerText.replace(/\s+/g, " ").trim()).join(" | ")));
      await page.waitForSelector("#heard tr.on");
      out.mine = await heard();
      await page.click("#hpick button:nth-child(2)");
      await page.waitForFunction(() => document.querySelectorAll("#heard tr").length === 6);
      out.all = await heard();
      await page.click("#heard tr:nth-child(1) .tgb");
      out.asked = await page.textContent("#ask");
      out.connected = await said(() => page.click("#askyes"));
      await page.click("#tab-gateway");
      out.shown.push(await page.inputValue("#tnet"), await page.evaluate(async () => { const all = (await (await fetch("/api/settings")).json()).favs, name = document.querySelector("#favs .fav b").textContent; return all.find((f) => f.label === name).net; }));
      const tune = (net) => page.evaluate(async (n) => (await fetch("/api/tune", { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest" }, body: JSON.stringify({ net: n, tg: "91" }) })).status, net);
      const drawn = async () => { for (let n = 0; n < 2; n++) await page.waitForResponse((r) => r.url().endsWith("/api/status")); await page.waitForTimeout(200); };
      await tune("BrandMeister");
      await drawn();
      out.shown.push(await page.inputValue("#tnet"));
      await page.click("#tab-system");
      await tune("TGIF");
      await drawn();
      await tune("BrandMeister");
      await drawn();
      await page.click("#tab-gateway");
      out.shown.push(await page.inputValue("#tnet"));
      await page.click("#tab-edit");
      for (const b of await page.$$("#p-edit [data-fold]")) if (await b.isVisible() && await b.getAttribute("aria-expanded") === "false") await b.click();
      out.nothing = await said(() => page.click("#in-reset"));
    }
    await page.close();
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


UPDATE_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [] };
  const context = await browser.newContext({ viewport: { width: 320, height: 420 }, permissions: ["clipboard-read", "clipboard-write"] });
  const page = await context.newPage();
  page.setDefaultTimeout(8000);
  page.on("pageerror", (e) => out.errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
  await page.goto(input.url);
  await page.waitForFunction(() => /There is a fix/.test(document.getElementById("next").textContent));
  out.next = await page.textContent("#next");
  await page.click("#tab-edit");
  out.name = await page.textContent("#in-go");
  out.top = await page.evaluate(() => document.getElementById("incard").previousElementSibling.matches(".pwrbar"));
  await page.click("#in-go");
  out.ask = await page.textContent("#ask");
  out.askbox = await page.$eval("#ask", (d) => { const r = d.getBoundingClientRect(); return [r.left, r.top, innerWidth - r.right, innerHeight - r.bottom]; });
  await page.click("#askyes");
  await page.waitForFunction(() => document.getElementById("in-go").hidden && !document.getElementById("in-stop").hidden);
  await page.click("#in-stop");
  out.stop = await page.textContent("#ask");
  await page.click("#askyes");
  await page.waitForFunction(() => !document.getElementById("in-go").hidden);
  console.log(JSON.stringify(out));
  await browser.close();
})();
"""


ASTRAY_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], seen: [], list: [], phone: [] };
  await Promise.all(input.states.map(async (state, i) => {
    const open = async (more) => {
      const page = await (await browser.newContext({ viewport: { width: 320, height: 420 }, ...more })).newPage();
      page.setDefaultTimeout(8000);
      page.on("pageerror", (e) => out.errors.push(String(e)));
      page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
      await page.route("**/api/status", (r) => r.fulfill({ json: state }));
      await page.goto(input.url);
      return page;
    };
    const app = await open({ userAgent: "Mozilla/5.0 (Linux; Android 15) GatewayApp/0.1.0" });
    await app.waitForSelector("#pend:not([hidden])");
    out.phone[i] = await app.evaluate(() => { const p = document.getElementById("pend"); return [p.textContent, p.className]; });
    const page = await open({});
    await page.waitForSelector(".stop");
    out.list[i] = [await page.inputValue("#tnet"), await page.textContent("#favs")];
    out.seen[i] = await page.evaluate(() => { const p = document.getElementById("pend"), h = document.querySelector(".stop");
      return [p.hidden ? "" : p.className + ": " + p.textContent, h.querySelector("div").textContent, h.querySelector("small").textContent, h.querySelector(".dot").className, document.documentElement.scrollWidth - innerWidth]; });
  }));
  console.log(JSON.stringify(out));
  await browser.close();
})();
"""


LOST_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], seen: [], next: [] };
  await Promise.all(input.states.map(async (state, i) => {
    const page = await (await browser.newContext({ viewport: { width: 320, height: 420 } })).newPage();
    page.setDefaultTimeout(8000);
    page.on("pageerror", (e) => out.errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
    await page.route("**/api/status", (r) => r.fulfill({ json: state }));
    await page.goto(input.url);
    await page.waitForSelector(".stop");
    out.seen[i] = await page.evaluate(() => { const h = document.querySelector(".stop"), rows = [...document.querySelectorAll("#facts > div")], row = rows.find((d) => d.textContent.startsWith("Last call"));
      const told = [...document.querySelectorAll("#next, #p-gateway .say")].filter((n) => n.getClientRects().length).map((n) => n.textContent);
      return [rows.filter((d) => d.textContent.startsWith("Signal lost")).map((d) => d.querySelector("dd").textContent).join(), told, h.querySelector("small").textContent, h.querySelector(".dot").className, !!row && row.textContent.endsWith("signal lost"), document.documentElement.scrollWidth - innerWidth]; });
    await page.click("#tab-system");
    await page.waitForSelector("#next:not([hidden])");
    out.next[i] = await page.textContent("#next");
  }));
  console.log(JSON.stringify(out));
  await browser.close();
})();
"""


INSTALL_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [] };
  const context = await browser.newContext({ viewport: { width: 320, height: 420 }, permissions: ["clipboard-read", "clipboard-write"] });
  const page = await context.newPage();
  page.setDefaultTimeout(8000);
  page.on("pageerror", (e) => out.errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
  const pre = (n) => page.textContent("#steps .step-card:nth-child(" + n + ") pre");
  const button = (n, name) => page.locator("#steps .step-card:nth-child(" + n + ")").getByRole("button", { name, exact: true });
  const clip = async (n, name) => { await button(n, name).click(); await page.waitForTimeout(150); return page.evaluate(() => navigator.clipboard.readText()); };
  await page.goto(input.url);
  await page.waitForFunction(() => /file 31/.test(document.getElementById("steps").textContent) && /File59/.test(document.getElementById("steps").textContent));
  out.tab = await page.evaluate(() => document.querySelector("nav [aria-selected=true]").id);
  out.top = await page.evaluate(() => document.getElementById("incard").previousElementSibling.matches(".pwrbar"));
  out.pills = await page.$$eval("#steps .step-pill", (x) => x.map((n) => n.textContent));
  out.bar = await pre(3);
  const spot = () => page.$eval("#steps .step-card:nth-child(3) pre", (p) => p.scrollHeight - p.scrollTop - p.clientHeight);
  out.end = await spot();
  await page.$eval("#steps .step-card:nth-child(3) pre", (p) => { p.scrollTop = 0; });
  await page.waitForTimeout(2600);
  out.stays = await page.$eval("#steps .step-card:nth-child(3) pre", (p) => p.scrollTop === 0);
  out.msg = await page.textContent("#inmsg");
  out.resetoff = await page.isDisabled("#in-reset");
  out.emptyoff = [await button(4, "Copy").isDisabled(), await button(4, "Copy command").isDisabled()];
  out.copy = await clip(2, "Copy");
  out.cmd = await clip(2, "Copy command");
  const slow = async () => [await page.textContent("#in-slow [aria-pressed=true]"), await page.textContent("#slownote")];
  out.slow = await slow();
  await page.click("#in-slow button:nth-child(2)");
  await page.waitForFunction(() => document.querySelector("#in-slow [aria-pressed=true]").textContent === "On");
  out.slow.push(...await slow(), await page.textContent("#toast"), await page.evaluate(() => document.activeElement.textContent));
  await page.click("#in-stop");
  if (await page.$eval("#ask", (d) => d.open)) await page.click("#askyes");
  await page.waitForFunction(() => /Stopped\./.test(document.querySelector("#steps .step-card:nth-child(3) pre").textContent));
  out.stopped = [await page.textContent("#steps .step-card:nth-child(3) .step-pill"), await pre(3)];
  await page.waitForSelector("#in-reset:not([disabled])");
  await page.click("#in-reset");
  await page.waitForSelector("#ask[open]");
  out.ask = await page.textContent("#ask");
  out.askbox = await page.evaluate(() => { const r = document.getElementById("ask").getBoundingClientRect(); return [r.left, r.top, innerWidth - r.right, innerHeight - r.bottom].map(Math.round); });
  await page.click("#askyes");
  await page.waitForSelector("#resetout:not([hidden])");
  out.done = [await page.textContent("#inmsg"), await page.textContent("#resetout")];
  const copied = async (id) => { await page.click(id); await page.waitForFunction((i) => document.querySelector(i).textContent === "Copied!", id); return page.evaluate(() => navigator.clipboard.readText()); };
  const terminal = (id) => page.$eval(id, (p) => p.classList.contains("asl3-console") && getComputedStyle(p).backgroundColor === "rgb(5, 8, 15)");
  out.resetcopy = await copied("#resetcopy");
  await page.click("#tab-system");
  await page.click("[data-fold=lgbody]");
  await page.waitForFunction(() => /Hotspot allowed/.test(document.getElementById("logtext").textContent));
  out.logcopy = [await copied("#logcopy")];
  out.modes = await page.isVisible("#logmodes");
  await page.click("#logpick button:nth-child(2)");
  await page.waitForFunction(() => document.getElementById("logtext").textContent === "No lines yet.");
  out.empty = await page.$eval("#logtext", (p) => p.classList.contains("placeholder"));
  out.logall = await copied("#logall");
  out.terminals = [await terminal("#resetout"), await terminal("#logtext")];
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


SIZE_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], wide: [] };
  const opened = async (options) => {
    const page = await (await browser.newContext(options)).newPage();
    page.setDefaultTimeout(9000);
    page.on("pageerror", (e) => out.errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
    await page.goto(input.url);
    await page.waitForSelector("#tab-edit");
    return page;
  };
  const tabs = ["gateway", "system", "edit"], all = ["gateway", "favs", "heard", "calls", "system", "edit"], most = { favs: 150, heard: 150, calls: 150 };
  const page = await opened({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: input.shots ? 2 : 1 });
  const shown = (name) => page.click("#tab-" + name).then(() => page.waitForSelector("#p-" + name + ":not([hidden])"));
  const title = async (name) => { await shown(name); return page.$eval(name === "gateway" ? "#p-gateway [data-pwr] h2" : "#p-" + name + " .card h2", (n) => Math.round(n.getBoundingClientRect().height * 10) / 10); };
  const titles = async () => { const got = []; for (const name of tabs) got.push(await title(name)); return got; };
  const slide = (name, v) => page.$eval("#ts-" + name, (n, x) => { n.value = x; n.dispatchEvent(new Event("input", { bubbles: true })); }, v);
  const rows = () => page.$$eval("#tsrows input", (x) => x.map((n) => [document.querySelector("label[for=" + n.id + "]").textContent, n.value, n.nextElementSibling.textContent]));
  const card = () => page.$eval("#tscard", (n) => { const r = n.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.height), Math.round(r.width)]; });
  out.full = await titles();
  out.folded = !(await page.isVisible("#tsrows"));
  await page.click("[data-fold=tsbody]");
  out.open = await page.isVisible("#ts-edit");
  out.first = await rows();
  out.limits = await page.$$eval("#ts-gateway, #ts-favs", (x) => x.map((n) => [n.min, n.max, n.step].join()));
  await page.locator("#tscard").scrollIntoViewIfNeeded();
  const before = await card();
  if (input.shots) await page.locator("#tscard").screenshot({ path: input.shots + "/size-card.png" });
  await slide("edit", 50);
  const after = await card();
  out.card = [Math.abs(after[1] - before[1]) < 3, Math.abs(after[2] - before[2]) < 34, after[0] >= 0 && after[0] + after[1] <= 900];
  await slide("gateway", 25);
  const high = () => page.evaluate(() => ["favcard", "hcard", "callcard"].map((id) => Number(document.getElementById(id).style.zoom || 1) * Number(document.getElementById(id).parentNode.closest("[style*=zoom]")?.style.zoom || 1)));
  out.alone = [await high()];
  await slide("heard", 75);
  await slide("favs", 150);
  await slide("calls", 125);
  out.alone.push(await high());
  await slide("system", 60);
  await page.focus("#ts-system");
  await page.keyboard.press("ArrowLeft");
  out.set = await rows();
  out.small = await titles();
  await page.reload();
  await page.waitForSelector("#tab-edit");
  out.again = [await rows(), await titles()];
  await shown("edit");
  await page.click("[data-fold=tsbody]");
  await page.waitForSelector("#ts-edit", { state: "visible" });
  for (const v of [25, 50, 75, 100, 150]) {
    for (const name of all) await slide(name, Math.min(v, most[name] || 100));
    for (const [width, height] of [[320, 480], [768, 900], [1280, 900]]) {
      await page.setViewportSize({ width, height });
      for (const name of tabs) {
        await shown(name);
        const over = await page.evaluate((id) => document.documentElement.scrollWidth - innerWidth > 0 || [...document.querySelectorAll("#" + id + " .card")].some((n) => n.offsetParent && n.scrollWidth > n.clientWidth + 1), "p-" + name);
        if (over) out.wide.push([v, width, name]);
        if (input.shots && width === 1280 && v === 50) await page.screenshot({ path: input.shots + "/size-" + name + ".png" });
      }
    }
  }
  await page.evaluate(() => localStorage.setItem("dmrgate-text-size", '{"gateway": 5, "heard": "big", "system": 400}'));
  await page.reload();
  await page.waitForSelector("#tab-edit");
  out.odd = (await rows()).map((x) => x[1]);
  await page.evaluate(() => localStorage.setItem("dmrgate-text-size", "{"));
  await page.reload();
  await page.waitForSelector("#tab-edit");
  out.damaged = (await rows()).map((x) => x[1]);
  await page.evaluate(() => localStorage.setItem("dmrgate-text-size", '{"gateway": 50, "heard": 75}'));
  await page.reload();
  await page.waitForSelector("#tab-edit");
  out.older = (await rows()).map((x) => x[1]);
  const phone = await opened({ viewport: { width: 390, height: 844 }, userAgent: "Mozilla/5.0 Chrome/140.0 Mobile GatewayApp/0.1.0" });
  await phone.click("#tab-edit");
  await phone.click("[data-fold=tsbody]");
  await phone.locator("#tscard").scrollIntoViewIfNeeded();
  const at = () => phone.$eval("#tscard", (n) => Math.round(n.getBoundingClientRect().top));
  const was = await at();
  await phone.$eval("#ts-edit", (n) => { n.value = 50; n.dispatchEvent(new Event("input", { bubbles: true })); });
  out.phone = [await phone.$$eval("#tsrows label", (x) => x.map((n) => n.textContent)), Math.abs(await at() - was) < 6, await phone.evaluate(() => document.documentElement.scrollWidth - innerWidth)];
  if (input.shots) await phone.screenshot({ path: input.shots + "/size-phone.png" });
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e.stack || e); process.exit(1); });
"""

POWER_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], sent: [], last: {}, asked: [], wide: [], phone: {} };
  const opened = async (options) => {
    const page = await (await browser.newContext(options)).newPage();
    page.setDefaultTimeout(9000);
    page.on("pageerror", (e) => out.errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
    await page.route("**/api/power", (route) => { out.sent.push(JSON.parse(route.request().postData()).action); return route.fulfill({ json: { ok: true, message: "Sent" } }); });
    await page.goto(input.url);
    await page.waitForSelector("#tab-edit");
    return page;
  };
  const page = await opened({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: input.shots ? 2 : 1 });
  const cards = (p, name) => p.$$eval("#p-" + name + " .card", (x) => x.filter((n) => n.offsetParent).sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top).map((n) => (n.querySelector("h2") || n).textContent));
  for (const name of ["gateway", "system", "edit"]) {
    await page.click("#tab-" + name);
    out.last[name] = (await cards(page, name)).filter((x) => x === "Power").length + " " + await page.$eval("#p-" + name, (n) => { const all = [...n.querySelectorAll(".card,#path")].filter((x) => x.offsetParent), pwr = n.querySelector("[data-pwr]"); return [pwr === all[0], pwr === all[all.length - 1], pwr.getBoundingClientRect().height < 60].join(); });
    for (const [button, title] of [["Restart Pi", "Restart the Pi?"], ["Shut down", "Shut the Pi down?"]]) {
      const b = page.locator("#p-" + name + " [data-pwr] button", { hasText: button });
      await b.click();
      await page.waitForSelector("#ask[open]");
      out.asked.push(await page.$eval("#askt", (n) => n.textContent) === title);
      await page.click("#askno");
      await page.waitForSelector("#ask[open]", { state: "hidden" });
      const before = out.sent.length;
      await b.click();
      await Promise.all([page.waitForResponse("**/api/power"), page.click("#askyes")]);
      await page.waitForFunction((x) => !document.querySelector("#ask").open && !x.disabled, await b.elementHandle());
      out.asked.push(out.sent.length === before + 1);
    }
    for (const [width, height] of [[320, 480], [768, 900], [1280, 900]]) {
      await page.setViewportSize({ width, height });
      if (await page.evaluate(() => document.documentElement.scrollWidth - innerWidth) > 0) out.wide.push([name, width]);
      if (input.shots) { await page.locator("#p-" + name + " [data-pwr]").scrollIntoViewIfNeeded(); await page.screenshot({ path: input.shots + "/power-" + name + "-" + width + ".png" }); }
    }
  }
  const phone = await opened({ viewport: { width: 390, height: 844 }, userAgent: "Mozilla/5.0 Chrome/140.0 Mobile GatewayApp/0.1.0" });
  out.phone.gateway = (await cards(phone, "gateway")).pop();
  out.phone.over = [];
  for (const [width, height] of [[390, 844], [360, 640], [320, 480], [844, 390], [667, 375], [1024, 700]]) {
    await phone.setViewportSize({ width, height });
    const pwr = phone.locator("#p-gateway [data-pwr]");
    await pwr.evaluate((n) => n.scrollIntoView({ block: "end" }));
    if (await phone.evaluate(() => { const at = (q) => document.querySelector(q).getBoundingClientRect(), a = at("#p-gateway [data-pwr]"), nav = at("nav"); return a.bottom > nav.top + 1 || ["#air", "#picks", "#pend"].map(at).some((n) => n.height && a.top < n.bottom - 1 && a.bottom > n.top + 1 && a.left < n.right - 1 && a.right > n.left + 1); })) out.phone.over.push([width, height]);
    if (input.shots) await phone.screenshot({ path: input.shots + "/pwrphone-" + width + ".png" });
  }
  await phone.setViewportSize({ width: 390, height: 844 });
  await phone.locator("#p-gateway [data-pwr] button").first().click();
  await phone.waitForSelector("#ask[open]");
  out.phone.asked = await phone.$eval("#askt", (n) => n.textContent);
  await phone.click("#askno");
  await phone.click("#tab-edit");
  out.phone.edit = (await cards(phone, "edit"))[0];
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e.stack || e); process.exit(1); });
"""

OTHERS_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], wide: [], shut: [] };
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: input.shots ? 2 : 1 })).newPage();
  page.setDefaultTimeout(9000);
  page.on("pageerror", (e) => out.errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
  await page.goto(input.url);
  await page.waitForSelector("#tab-edit");
  await page.click("#tab-edit");
  await page.waitForFunction(() => document.querySelectorAll("#svcs .svc").length);
  if (input.none) { out.hidden = !(await page.isVisible("#others")); console.log(JSON.stringify(out)); await browser.close(); return; }
  const at = (name) => page.getByRole("switch", { name, exact: true });
  const rows = () => page.$$eval("#osvcs .svc", (x) => x.map((n) => [n.querySelector("b").textContent, n.children[1].textContent, n.children[1].className, n.querySelector("button").getAttribute("aria-checked"), n.querySelector("button").disabled]));
  const row = (name, state) => page.waitForFunction((x) => [...document.querySelectorAll("#osvcs .svc")].some((n) => n.querySelector("b").textContent === x[0] && n.querySelector("button").getAttribute("aria-checked") === x[1]), [name, String(state)]);
  await page.waitForSelector("#others:not([hidden])");
  out.sum = await page.textContent("#ossum");
  await page.click("[data-fold=osbody]");
  out.first = await rows();
  out.place = await page.evaluate(() => { const names = (q) => [...document.querySelectorAll(q)].map((n) => n.querySelector("h2").textContent); return [names("#p-system .card"), names("#fcard ~ .card").slice(0, 5)]; });
  for (const [width, height] of [[320, 480], [390, 844], [768, 900], [1280, 900]]) {
    await page.setViewportSize({ width, height });
    out.wide.push([width, await page.evaluate(() => Math.max(0, document.documentElement.scrollWidth - innerWidth)), await page.$$eval("#others, #osvcs .svc", (x) => x.filter((n) => n.scrollWidth > n.clientWidth + 1).length),
      await page.$$eval("#osvcs .switch", (x) => x.every((n) => { const r = n.getBoundingClientRect(); return r.width >= 60 && r.height >= 32 && r.right <= innerWidth; }))]);
    if (input.shots) await page.locator("#others").screenshot({ path: input.shots + "/others" + width + ".png" });
  }
  await at("ASL3").click();
  await page.waitForSelector("#ask[open]");
  out.ask = [await page.textContent("#askt"), await page.textContent("#askp"), await page.textContent("#askyes")];
  await page.click("#askno");
  out.kept = (await rows())[0];
  for (const name of ["ASL3", "DVSwitch"]) {
    await at(name).click();
    await page.waitForSelector("#ask[open]");
    await page.click("#askyes");
    await row(name, false);
    out.shut.push(await page.textContent("#toast"));
  }
  out.off = await rows();
  if (input.shots) await page.locator("#others").screenshot({ path: input.shots + "/others-off.png" });
  await at("ASL3").focus();
  await page.keyboard.press("Space");
  await row("ASL3", true);
  out.on = [await page.isVisible("#ask"), await page.textContent("#toast"), (await rows())[0], await page.evaluate(() => document.activeElement.getAttribute("aria-label"))];
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e.stack || e); process.exit(1); });
"""

VOICE_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], wide: [] };
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: input.shots ? 2 : 1 })).newPage();
  page.setDefaultTimeout(9000);
  page.on("pageerror", (e) => out.errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
  await page.goto(input.url);
  await page.waitForSelector("#tab-edit");
  await page.click("#tab-edit");
  await page.waitForFunction(() => document.querySelectorAll("#svcs .svc").length);
  const rows = () => page.$$eval("#vtfacts div", (x) => x.map((n) => [n.children[0].textContent, n.children[1].textContent, n.children[1].className]));
  const show = page.locator("#vtcard [data-fold]");
  out.shut = [await page.isVisible("#vtbody"), await show.textContent(), await show.getAttribute("aria-expanded")];
  await show.click();
  out.open = [await page.isVisible("#vtbody"), await show.textContent(), await show.getAttribute("aria-expanded"), await rows(), await page.isVisible("#vtcopy")];
  await page.click("#vtest");
  await page.waitForFunction(() => [...document.querySelectorAll("#vtfacts dd")].some((n) => n.textContent === "Testing"));
  out.busy = [await page.isDisabled("#vtest"), await page.textContent("#toast")];
  await page.waitForFunction(() => [...document.querySelectorAll("#vtfacts dt")].some((n) => n.textContent === "Tested"));
  out.done = [await page.isDisabled("#vtest"), (await rows()).slice(0, 5)];
  out.bare = await page.isVisible("#logecho");
  await page.evaluate(() => Object.defineProperty(navigator, "clipboard", { value: { writeText: async (text) => { window.copied = text; } } }));
  await page.click("#vtcopy");
  await page.waitForFunction(() => document.querySelector("#vtcopy").textContent === "Copied!");
  out.results = await page.evaluate(() => window.copied);
  await page.click("#ekeep");
  await page.waitForFunction(() => [...document.querySelectorAll("#vtfacts dt")].some((n) => n.textContent === "Echo call"));
  out.waits = [(await rows()).pop(), await page.textContent("#toast"), await page.isVisible("#logecho")];
  await page.waitForSelector("#logecho:visible");
  out.kept = [(await rows()).pop(), await page.isDisabled("#ekeep")];
  await page.click("#logecho");
  await page.waitForFunction(() => document.querySelector("#logecho").textContent === "Copied!");
  out.copied = await page.evaluate(() => window.copied);
  for (const [width, height] of [[320, 480], [390, 844], [768, 900], [1280, 900]]) {
    await page.setViewportSize({ width, height });
    out.wide.push([width, await page.evaluate(() => Math.max(0, document.documentElement.scrollWidth - innerWidth)), await page.$$eval("#vtcard, #vtcard dl > div", (x) => x.filter((n) => n.scrollWidth > n.clientWidth + 1).length)]);
    if (input.shots) await page.locator("#vtcard").screenshot({ path: input.shots + "/voice" + width + ".png" });
  }
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e.stack || e); process.exit(1); });
"""


MODES_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], wide: [] };
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: input.shots ? 2 : 1 });
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const page = await context.newPage();
  page.setDefaultTimeout(9000);
  page.on("pageerror", (e) => out.errors.push(String(e)));
  await page.goto(input.url);
  await page.waitForSelector("#tab-system");
  await page.click("#tab-system");
  for (const id of ["lgbody", "ntbody"]) await page.click("[data-fold=" + id + "]");
  const copied = async (id) => { await page.click(id); await page.waitForFunction((i) => document.querySelector(i).textContent === "Copied!", id); return page.evaluate(() => navigator.clipboard.readText()); };
  const pick = async (name) => { await page.locator("#logpick button", { hasText: new RegExp("^" + name + "$") }).click(); await page.waitForFunction((n) => document.getElementById("logtext").textContent.includes(n), "said by " + name); };
  await pick("P25");
  out.one = await copied("#logcopy");
  await pick("YSF");
  out.plain = await copied("#logcopy");
  out.label = await page.textContent("#logmodes");
  out.modes = await copied("#logmodes");
  out.all = await copied("#logall");
  await page.waitForFunction(() => !document.getElementById("logmodes").textContent.includes("Copied"));
  await page.waitForFunction(() => document.getElementById("netfacts").textContent.includes("M17"));
  out.net = await page.$$eval("#netfacts dt", (x) => x.map((n) => [n.textContent, n.nextElementSibling.textContent]));
  for (const [width, height] of [[320, 480], [390, 844], [768, 900], [1280, 900]]) {
    await page.setViewportSize({ width, height });
    out.wide.push([width, await page.evaluate(() => Math.max(0, document.documentElement.scrollWidth - innerWidth)), await page.$$eval("#logcopy, #logmodes, #logall", (x) => x.filter((n) => { const r = n.getBoundingClientRect(); return r.left < 8 || r.right > innerWidth - 8; }).length)]);
    if (input.shots) await page.locator("section:has(#logtext)").screenshot({ path: input.shots + "/modes" + width + ".png" });
    if (input.shots) await page.locator("section:has(#netfacts)").screenshot({ path: input.shots + "/net" + width + ".png" });
  }
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e.stack || e); process.exit(1); });
"""


HOLD_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], wide: [] };
  for (const w of [320, 1280]) {
    const page = await browser.newPage({ viewport: { width: w, height: 800 } });
    page.setDefaultTimeout(8000);
    page.on("pageerror", (e) => out.errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
    const now = Math.floor(Date.now() / 1000), call = (from, at) => ({ net: "TGIF", at: now - at, from: from, who: "", tg: "9050", secs: 4, live: false, name: "ECR", can: true });
    let rows = [call("KA1QRM", 90)], nets = [{ name: "TGIF", tone: "ok", text: "Live" }], asked = 0;
    await page.route("**/api/heard**", (r) => { asked++; r.fulfill({ json: { ok: true, nets: nets, rows: rows } }); });
    const list = () => page.$$eval("#heard th", (x) => x.map((n) => n.textContent));
    const button = async () => [await page.textContent("#hhold"), await page.getAttribute("#hhold", "aria-pressed"), await page.getAttribute("#hhold", "aria-label"), await page.isVisible("#hnew") ? await page.textContent("#hnew") : ""];
    const fits = () => page.evaluate(() => { const h = document.querySelector("#hhold").closest(".cardhead"); return [document.documentElement.scrollWidth - innerWidth, h.scrollWidth - h.clientWidth]; });
    await page.goto(input.url);
    await page.waitForSelector("#favs .fav");
    await page.waitForSelector("#heard .tgb");
    const line = async () => await page.isVisible("#hbad") ? await page.textContent("#hbad") : "";
    out.live = await button();
    out.line = [await line()];
    out.cards = [];
    for (const which of ["calls", "heard"]) {
      await page.click("#lt-" + which);
      out.cards.push(await page.evaluate(() => { const at = (q) => document.querySelector(q).getBoundingClientRect(), lists = at("#lists"), favs = at("#favlist"); return [["hcard", "callcard"].filter((id) => document.getElementById(id).getClientRects().length).join(), innerWidth < 760 ? lists.top > favs.bottom : lists.left > favs.right && Math.abs(lists.top - favs.top) < 1 && Math.abs(lists.width - favs.width) < 1]; }));
    }
    await page.click("#hhold");
    out.held = await button();
    rows = [call("W4QSO", 5), call("KA1QRM", 90)];
    nets = [{ name: "TGIF", tone: "bad", text: "No answer" }, { name: "Mine", tone: "off", text: "No list" }];
    await page.waitForFunction(() => document.querySelector("#hnew").textContent === "1 new" && !document.querySelector("#hbad").hidden);
    const at = asked;
    while (asked < at + 2) await page.waitForTimeout(100);
    out.wide.push(await fits());
    out.counted = [await button(), await list()];
    await page.click("#hhold");
    out.resumed = [await button(), await list()];
    rows = [call("DL9XYZ", 1), ...rows];
    await page.waitForFunction(() => document.querySelectorAll("#heard tr").length === 3);
    await page.click("#hhold");
    rows = rows.slice(1);
    await page.click("#hpick button:nth-child(2)");
    await page.waitForFunction(() => document.querySelectorAll("#heard tr").length === 2);
    out.other = await button();
    out.line.push(await line());
    rows = [];
    await page.waitForFunction(() => /Mine/.test(document.querySelector("#hbad").textContent));
    out.line.push(await line());
    nets = [];
    await page.waitForFunction(() => /No network/.test(document.querySelector("#hbad").textContent));
    out.line.push(await line());
    rows = Array.from({ length: 80 }, (_, i) => call("K" + (i % 10) + "ABC", i));
    await page.waitForFunction(() => document.querySelectorAll("#heard tr").length === 80);
    out.long = await page.evaluate(() => { const box = document.getElementById("hlist"); return [box.scrollHeight <= box.clientHeight + 1, document.documentElement.scrollHeight > 3000]; });
    out.wide.push(await fits());
    await page.close();
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


LAYOUT_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], pinned: {}, heard: {} };
  const opened = async (width, height, more) => {
    const page = await (await browser.newContext({ viewport: { width, height }, ...more })).newPage();
    page.setDefaultTimeout(9000);
    page.on("pageerror", (e) => out.errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error" && !/status of 40[09]/.test(m.text())) out.errors.push(m.text()); });
    await page.goto(input.url);
    await page.waitForSelector("#favs .fav");
    return page;
  };
  const shot = (page, name) => input.shots ? page.screenshot({ path: input.shots + "/layout-" + name + ".png" }) : null;
  const tops = (page) => page.evaluate(() => ["#top", "nav", "#air", "#tform"].map((q) => Math.round(document.querySelector(q).getBoundingClientRect().top)));
  await Promise.all([[1280, 900], [800, 1000], [390, 844], [320, 300]].map(async ([width, height]) => {
    const page = await opened(width, height), got = { typed: null };
    await page.selectOption("#tnet", "TGIF");
    await page.waitForSelector("#favs .fav:not(.blank) >> nth=9");
    got.list = await page.$eval("#favs", (n) => [n.children.length, n.scrollHeight <= n.clientHeight + 1, document.documentElement.scrollHeight > innerHeight + 500]);
    const before = await tops(page);
    await page.evaluate(() => scrollTo(0, 600));
    await page.waitForTimeout(150);
    const after = await tops(page);
    got.stay = after.map((y, i) => i && height > 500 ? y >= 0 && y <= before[i] : y >= -1);
    got.order = height > 500 && await page.evaluate(() => { const at = (q) => document.querySelector(q).getBoundingClientRect(); return at("#top").bottom <= at("nav").top + 2 && at("nav").bottom <= at("#air").top && at("#air").bottom <= at("#tform").top && ["#top", "nav button", "#air", "#tstart"].every((q) => { const b = at(q); return document.querySelector(q).contains(document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2)); }); });
    await shot(page, "gateway-" + width);
    const row = page.locator("#favs .fav:not(.blank)").nth(9), y = () => page.evaluate(() => scrollY);
    await row.scrollIntoViewIfNeeded();
    const was = await y();
    await row.click();
    await page.waitForSelector("#toast:not([hidden])");
    await page.waitForTimeout(150);
    got.jump = Math.abs(await y() - was) < 2;
    got.told = await page.$eval("#toastnote", (n) => { const r = n.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; });
    await page.evaluate(() => scrollTo(0, 600));
    const field = await page.locator("#tnum").boundingBox(), from = await y();
    if (field.y >= 0 && field.y + field.height < await page.evaluate(() => innerHeight)) {
      await page.mouse.click(field.x + 20, field.y + 10);
      await page.keyboard.type("31");
      await page.waitForTimeout(150);
      got.typed = [from > 100, await y() - from];
      await page.fill("#tnum", "");
    }
    await page.click("#tab-system");
    got.top = await y();
    out.pinned[width] = got;
    await page.click("#tab-gateway");
    const seen = () => page.evaluate(() => [["hcard", "callcard", "hhint", "chint"].filter((id) => document.getElementById(id).getClientRects().length).join(), document.querySelector("#listbar [aria-selected=true]").textContent, document.documentElement.scrollWidth - innerWidth, document.querySelector("#listbar").getBoundingClientRect().height < 60]), steps = [await seen()];
    for (const id of ["#ltip", "#lt-calls", "#ltip"]) { await page.click(id); steps.push(await seen()); }
    await page.focus("#lt-calls");
    await page.keyboard.press("ArrowLeft");
    steps.push(await seen());
    out.heard[width] = steps;
    out.bars = out.bars || {};
    out.bars[width] = [];
    for (const name of ["system", "edit"]) {
      await page.click("#tab-" + name);
      await page.evaluate(() => { document.querySelector(".panel:not([hidden])").style.minHeight = "3000px"; scrollTo(0, 700); });
      await page.waitForTimeout(150);
      out.bars[width].push(await page.evaluate((n) => { const b = document.querySelector("#p-" + n + " .pwrbar").getBoundingClientRect(), nav = document.querySelector("nav").getBoundingClientRect(); return [Math.abs(b.top - nav.bottom) < 9, b.height < 60, [...document.querySelectorAll("#p-" + n + " .pwrbar button")].every((e) => e.scrollWidth <= e.clientWidth + 1)]; }, name));
      await shot(page, name + "-" + width);
    }
    await shot(page, "heard-" + width);
  }));
  const page = await opened(1280, 900);
  await page.click("#tab-system");
  await page.waitForFunction(() => document.querySelector("#svsum").textContent);
  const folds = (tab) => page.$$eval("#p-" + tab + " [data-fold]", (x) => x.filter((b) => b.getAttribute("aria-expanded") === "true" || document.getElementById(b.dataset.fold).getClientRects().length).map((b) => b.dataset.fold));
  out.shut = [await page.$$eval("#p-system .card:not(.pwrbar)", (x) => x.filter((n) => n.getClientRects().length).every((n) => n.querySelector("[data-fold]").textContent === "Show")), await folds("system")];
  await page.click("#tab-edit");
  await page.waitForFunction(() => document.querySelector("#upsum").textContent);
  out.moved = await folds("edit");
  out.sums = await page.$$eval(".sum", (x) => Object.fromEntries(x.map((n) => [n.id, n.textContent])));
  await page.click("#tab-system");
  await shot(page, "system");
  for (const b of await page.$$("#p-system [data-fold]")) if (await b.isVisible()) await b.click();
  out.opened = (await folds("system")).length;
  await shot(page, "system-open");
  await page.click("#tab-gateway");
  await page.click("#tab-system");
  out.stayed = (await folds("system")).length;
  await page.click("#tab-edit");
  for (const b of await page.$$("#p-edit [data-fold]")) if (await b.isVisible() && await b.getAttribute("aria-expanded") === "false") await b.click();
  await page.fill("[aria-label='TGIF favorite 1, name']", "Not saved");
  await page.click("[data-net=TGIF]");
  out.edit = [(await folds("edit")).length > 13];
  await page.click("#tab-gateway");
  await page.click("#tab-edit");
  out.edit.push(await folds("edit"), await page.isVisible("#nform"), await page.inputValue("[aria-label='TGIF favorite 1, name']"), await page.textContent("#savebar p"));
  await page.click("[data-net=TGIF]");
  await page.fill("#nword", "half typed");
  await page.click("#tab-gateway");
  await page.click("#tab-edit");
  out.edit.push(await page.isVisible("#nform"), await page.inputValue("#nword"));
  const phone = await opened(390, 844, { userAgent: "Mozilla/5.0 Chrome/140.0 Mobile GatewayApp/0.1.0" });
  await phone.click("#lt-heard");
  out.phone = await phone.evaluate(() => [getComputedStyle(document.querySelector("#top")).position, getComputedStyle(document.querySelector("#air")).position, getComputedStyle(document.querySelector("#hcard")).overflowY, [...document.querySelectorAll("#ltip, #keyhint, #favlist, #callcard")].filter((n) => n.getClientRects().length).length, document.querySelector("#hcard").getClientRects().length]);
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e.stack || e); process.exit(1); });
"""


ROLL_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [] };
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  page.setDefaultTimeout(9000);
  page.on("pageerror", (e) => out.errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
  await page.goto(input.url);
  await page.waitForSelector("#favs .fav");
  await page.click("#tab-edit");
  await page.click("[data-fold=uplib]");
  const rows = () => page.$$eval("#uprows .lib", (x) => x.map((n) => [n.querySelector("b").textContent, n.querySelector(".step-actions button").textContent, /Last used/.test(n.textContent)].join("|")));
  const said = (text) => page.waitForFunction((t) => document.querySelector("#toast").textContent.includes(t), text);
  await page.waitForSelector("#uprows .lib");
  out.rows = await rows();
  out.asks = [];
  for (const press of ["#askno", "#askyes", "#askalt"]) {
    await page.click("[data-lib='Roll back " + input.file + "']");
    out.asks.push([await page.textContent("#askt"), await page.textContent("#askp"), await page.$$eval("#ask button:not([hidden])", (x) => x.map((n) => n.textContent))]);
    if (press === "#askalt") {
      out.wide = [];
      for (const width of [1280, 320]) {
        await page.setViewportSize({ width, height: 640 });
        out.wide.push(await page.evaluate(() => { const b = document.querySelector("#ask").getBoundingClientRect(); return b.left >= 8 && b.right <= innerWidth - 8 && b.top >= 0 && b.bottom <= innerHeight; }));
        if (input.shots) await page.screenshot({ path: input.shots + "/roll_" + width + ".png" });
      }
    }
    await page.click(press);
    if (press !== "#askno") { await said("Going back to version"); await page.waitForTimeout(3500); }
  }
  await page.click("[data-lib='Delete " + input.file + "']");
  out.plain = await page.isHidden("#askalt");
  await browser.close();
  console.log(JSON.stringify(out));
})();
"""


NET_VOICE_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [] };
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  page.setDefaultTimeout(9000);
  page.on("pageerror", (e) => out.errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
  await page.goto(input.url);
  await page.waitForSelector("#favs .fav");
  await page.click("#tab-edit");
  await page.click("[data-fold=eds-TGS-TGIF]");
  const box = page.locator("#eds-TGS-TGIF .pick.four"), now = () => box.locator("[aria-pressed=true]").textContent();
  out.label = await box.evaluate((x) => document.getElementById(x.getAttribute("aria-labelledby")).textContent);
  out.level = [await box.locator("button").allTextContents(), await now()];
  await box.getByRole("button", { name: "+6 dB" }).click();
  await page.waitForFunction(() => document.body.innerText.includes("Your voice goes to TGIF 6 dB louder."));
  out.level.push(await now(), await page.evaluate(() => document.activeElement.textContent));
  const helps = page.locator("#eds-TGS-TGIF .pick.helps"), marks = () => helps.locator("button").evaluateAll((x) => x.map((n) => n.textContent + " " + n.getAttribute("aria-pressed")));
  out.helps = [await marks()];
  await helps.getByRole("button", { name: "Quieter pauses" }).click();
  await page.waitForFunction(() => document.body.innerText.includes("Quieter pauses is off."));
  await page.waitForTimeout(2500);
  out.focus = await page.evaluate(() => document.activeElement.textContent);
  out.helps.push(await marks());
  out.wide = [];
  for (const width of [1280, 320]) {
    await page.setViewportSize({ width, height: 800 });
    out.wide.push(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth));
    if (input.shots) await page.locator("#eds-TGS-TGIF").screenshot({ path: input.shots + "/net_voice_" + width + ".png" });
  }
  await page.reload();
  await page.waitForSelector("#favs .fav");
  out.level.push(await now());
  await browser.close();
  console.log(JSON.stringify(out));
})();
"""


FOLLOW_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [] };
  const open = async () => {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    page.setDefaultTimeout(9000);
    page.on("pageerror", (e) => out.errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
    await page.goto(input.url);
    await page.waitForSelector("#favs .fav");
    return page;
  };
  const one = await open(), two = await open(), three = await open();
  const first = (page) => page.textContent("#favs .fav:nth-child(1) b");
  const field = "#nets .card:nth-child(1) .slot:nth-child(1) .n", second = "#nets .card:nth-child(1) .slot:nth-child(2) .n";
  out.before = [await first(one), await first(two)];
  await three.click("#tab-edit");
  await three.click("[data-fold=eds-TGS-TGIF]");
  await three.fill("#nets .card:nth-child(2) .slot:nth-child(1) .n", "Mine");
  await three.focus("#nets .card:nth-child(2) .slot:nth-child(1) .t");
  await one.click("#tab-edit");
  await one.click("[data-fold=eds-TGS-BrandMeister]");
  await one.fill(field, "Renamed");
  await one.click("#esave");
  await one.waitForFunction(() => document.querySelector("#favs .fav b").textContent === "Renamed");
  await two.waitForFunction(() => document.querySelector("#favs .fav b").textContent === "Renamed");
  await three.waitForTimeout(3500);
  out.typing = await three.evaluate(() => [document.activeElement.className, document.querySelector("#nets .card:nth-child(1) .slot .n").value === "Renamed"]);
  await three.click("#tab-gateway");
  await three.waitForFunction(() => document.querySelector("#favs .fav b").textContent === "Renamed");
  out.kept = await three.inputValue("#nets .card:nth-child(2) .slot:nth-child(1) .n");
  const look = () => two.$eval("#favs .fav[aria-pressed=true]", (n) => { const s = getComputedStyle(n); return [s.backgroundColor, s.borderLeft, getComputedStyle(n.querySelector("b")).color]; });
  out.selected = await look();
  let talk = null;
  await two.route("**/api/status", async (r) => { const got = await r.fetch(), d = await got.json(); if (talk) d.now = { way: "out", from: "W4QSO", at: d.time, to: "TG 9", place: { net: d.tune.net, tg: talk, name: "" } }; await r.fulfill({ json: d }); });
  talk = "12345";
  await two.waitForFunction(() => document.querySelector("#airwho").textContent === "W4QSO");
  out.elsewhere = await two.$$eval("#favs .live", (x) => x.length);
  talk = await two.evaluate(async () => (await (await fetch("/api/settings")).json()).favs.find((f) => f.label === "Renamed").num);
  await two.waitForSelector("#favs .fav.live[aria-pressed=true]");
  out.talking = await look();
  talk = null;
  await two.waitForFunction(() => !document.querySelector("#favs .live"));
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


IDS_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], spill: {} };
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.setDefaultTimeout(9000);
  page.on("pageerror", (e) => out.errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
  await page.goto(input.url);
  await page.waitForFunction(() => document.querySelector("#airwho").textContent === "3112345");
  await page.click("#tab-edit");
  await page.waitForSelector("#idfacts dd", { state: "attached" });
  const card = async () => [await page.isVisible("#idbody"), await page.getAttribute("[data-fold=idbody]", "aria-expanded"), await page.$$eval("#idcard .cardhead button", (x) => x.map((n) => n.textContent))];
  out.fold = [await card()];
  const facts = () => page.$$eval("#idfacts div", (x) => x.map((n) => n.children[0].textContent + ": " + n.children[1].textContent));
  const saidIs = (text) => page.waitForFunction((t) => document.querySelector("#idsaid").textContent.includes(t), text);
  out.start = [await facts(), await page.textContent("#idget"), await page.isDisabled("#iddrop")];
  out.order = await page.$$eval("#p-edit > section h2", (x) => x.map((n) => n.textContent));
  await page.click("#idget");
  await page.waitForSelector("#idbar:not([hidden])");
  out.bar = [await page.textContent("#idbar p"), await page.isDisabled("#idget")];
  await saidIs("7 servers and 4 user IDs are here.");
  out.have = [(await facts()).slice(0, 3).join("; "), await page.textContent("#idget"), await page.isDisabled("#iddrop")];
  for (const width of [320, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    out.spill[width] = await page.evaluate(() => { const c = document.querySelector("#idcard").getBoundingClientRect(); return [document.documentElement.scrollWidth - innerWidth, [...document.querySelectorAll("#idcard *")].filter((n) => { const b = n.getBoundingClientRect(); return b.width && (b.right > c.right + 1 || b.left < c.left - 1); }).length]; });
  }
  out.fold.push(await card());
  await page.click("[data-fold=idbody]");
  out.fold.push(await card());
  await page.click("[data-fold=idbody]");
  out.fold.push(await card());
  await page.click("#iddaily button:nth-child(2)");
  await page.waitForSelector("#iddaily button:nth-child(2)[aria-pressed=true]");
  out.daily = await page.textContent("#toast");
  await page.click("#tab-gateway");
  await page.waitForFunction(() => document.querySelector("#airwho").textContent === "KA1QRM");
  out.air = [await page.textContent("#airname"), await page.textContent("#calls tr th")];
  await page.click("#tab-edit");
  await page.click("#iddrop");
  await page.click("#askyes");
  await page.waitForFunction(() => /No list yet/.test(document.querySelector("#idfacts").textContent));
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


NET_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], forms: {}, wide: {} };
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.setDefaultTimeout(9000);
  page.on("pageerror", (e) => out.errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
  const form = () => page.evaluate(() => {
    const box = (id) => { const n = document.getElementById(id); return n.hidden ? null : n.value; }, note = document.getElementById("wordnote").textContent;
    return [box("nnet"), box("nname"), box("nsrv"), box("naddr"), box("nword"), box("npre"), /came with the server list/.test(note) ? "list" : /Most networks/.test(note) ? "most" : /SelfCare/.test(note) ? "bm" : /tgif.network/.test(note) ? "tgif" : ""];
  });
  const at = () => page.evaluate(() => document.activeElement.id);
  const options = (id) => page.$$eval(id + " option", (x) => x.map((o) => o.textContent));
  const note = (text) => page.waitForFunction((x) => x ? document.querySelector("#srvnote").textContent.includes(x) : document.querySelector("#srvnote").hidden, text);
  const saved = async () => { await page.click("#nsave"); await page.waitForSelector("#nform", { state: "hidden" }); };
  const pick = async (id, value) => { await page.selectOption(id, value); return form(); };
  await page.goto(input.url);
  await page.click("#tab-edit");
  await page.waitForSelector("#nets .card, #nets h2");
  out.need = [await page.isVisible("#rform"), await page.textContent("[data-fold=rform]"), await page.textContent("#hotline"), await page.isVisible("#dmbody")];
  out.start = await page.$$eval("#nets h2", (x) => x.map((n) => n.textContent + ": " + n.nextElementSibling.textContent));
  await page.click("#nadd");
  await note("Type the name and the address");
  out.failed = [await page.textContent("#srvnote"), await form(), await options("#nnet"), await page.isDisabled("#nsrv")];
  out.nolist = [await pick("#nnet", "TGIF"), await pick("#nnet", "FreeDMR"), await pick("#nnet", "BrandMeister"), await options("#nsrv")];
  await page.click("#nclose");
  await page.click("[data-net=TGIF]");
  out.tgif = [await at()];
  await note("");
  out.tgif.push(await form());
  await page.fill("#nword", "key-of-tgif");
  await saved();
  await page.click("#nadd");
  out.names = [await at(), await options("#nnet"), await page.$$eval("#nnet optgroup", (x) => x.map((g) => g.label + ": " + [...g.children].map((o) => o.value).join(", ")))];
  for (const net of ["FreeDMR", "TGIF", "BrandMeister", "ARI-RE FVG", "DMR+"]) out.forms[net] = await pick("#nnet", net);
  await pick("#nnet", "BrandMeister");
  out.bm = [await options("#nsrv"), await pick("#nsrv", "2022.master.brandmeister.network")];
  for (const width of [320, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    out.wide[width] = await page.evaluate(() => { const c = document.querySelector("#nform").getBoundingClientRect(); return [document.documentElement.scrollWidth - innerWidth, [...document.querySelectorAll("#nform *")].filter((n) => { const b = n.getBoundingClientRect(); return b.width && !n.closest("select option") && n.tagName !== "OPTION" && n.tagName !== "OPTGROUP" && (b.right > c.right + 1 || b.left < c.left - 1); }).length]; });
  }
  await pick("#nnet", "ARI-RE FVG");
  await page.fill("#nword", "my own word");
  out.kept = await pick("#nnet", "FreeDMR");
  await page.fill("#nword", "");
  await pick("#nnet", "|");
  out.own = [await at(), await form()];
  await page.fill("#nname", "DVSPh-M");
  await pick("#nsrv", "|");
  out.own.push(await at());
  await page.fill("#naddr", "78.129.135.58:55555");
  out.own.push(await form());
  await page.fill("#nword", "PASSWORD");
  await saved();
  await page.click("[data-net='DVSPh-M']");
  out.again = [await form()];
  await page.click("#nclose");
  await page.click("[data-net=TGIF]");
  await pick("#nnet", "|");
  await page.fill("#nname", "My key");
  out.renamed = await form();
  await saved();
  await page.click("[data-net='My key']");
  out.again.push(await form());
  await page.click("#nclose");
  await page.click("#nadd");
  await pick("#nnet", "|");
  await page.fill("#nname", "AmComm club");
  out.typed = [await form(), await pick("#nsrv", "31051.amcomm.network")];
  await saved();
  out.nets = await page.evaluate(async () => (await (await fetch("/api/settings")).json()).nets.map((n) => [n.name, n.address, n.password, n.prefix, n.on]));
  await page.click("[data-fold=eds-TGS-DMR2YSF]");
  await page.focus("#rq-YSF");
  await page.waitForFunction(() => /^[0-9]+ rooms/.test(document.querySelector("#rq-YSF-note").textContent));
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


ROOMS_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
const B = input.name, Q = "#rq-" + input.mode, L = `#eds-TGS-${B} .rlist button`;
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], sizes: {} };
  const open = async (width, height, app) => {
    const page = await (await browser.newContext({ viewport: { width, height }, userAgent: "Mozilla/5.0 (Linux; Android 15)" + (app ? " GatewayApp/0.1.0" : "") })).newPage();
    page.setDefaultTimeout(9000);
    page.on("pageerror", (e) => out.errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
    await page.goto(input.url);
    await page.waitForSelector("#favs > *");
    return page;
  };
  const page = await open(1280, 900, false);
  const card = page.locator("#nets .card", { has: page.locator(`#eds-TGS-${B}`) });
  const said = (text) => page.waitForFunction((x) => { const n = document.querySelector("#toast"); return !n.hidden && n.textContent.includes(x); }, text).then(() => page.textContent("#toast"));
  const note = (text) => page.waitForFunction((x) => document.querySelector(x[0] + "-note").textContent.includes(x[1]), [Q, text]).then(() => page.textContent(Q + "-note"));
  const logs = () => page.$$eval("#logpick button", (x) => x.map((n) => n.textContent));
  await page.click("#tab-edit");
  await page.waitForSelector("#idfacts dd", { state: "attached" });
  out.before = [await card.locator(".acts").first().locator("button").allTextContents(), await page.isVisible(`#eds-TGS-${B}`), await page.isVisible(Q), await page.$$eval("#tnet option", (x) => x.map((n) => n.value))];
  await page.click("[data-fold=rform]");
  out.nx = [await page.isVisible("#nxid")];
  await card.getByRole("button", { name: "Turn on" }).click();
  out.on = await said(B + " is on.");
  await note(input.count + " rooms.");
  out.after = [await card.locator(".acts").first().locator("button").allTextContents(), await page.isVisible(`#eds-TGS-${B}`), await page.textContent(Q + "-note"), await page.$$eval("#tnet option", (x) => x.map((n) => n.value))];
  out.hint = await card.locator(".hint.under").textContent();
  out.nx.push(await page.isVisible("#nxid"));
  if (out.nx[1]) {
    out.nx.push(await page.getAttribute("#nxid", "placeholder"));
    await page.fill("#nxid", "7x7");
    await page.fill("#nxend", "b-");
    out.nx.push(await page.inputValue("#nxid"), await page.inputValue("#nxend"), await page.textContent("#nxnote"));
    await page.click("#rsave");
    await said("Saved.");
    await page.waitForFunction((x) => document.querySelector(x + " .hint.under").textContent.includes("you typed"), `#eds-TGS-${B}`);
    out.nx.push(await card.locator(".hint.under").textContent());
  }
  out.level = [];
  if (await page.isVisible("#lv-" + input.mode)) {
    const now = () => card.locator(".pick.four [aria-pressed=true]").textContent();
    out.level.push(await card.locator(".pick.four button").allTextContents(), await now());
    await card.getByRole("button", { name: "+6 dB" }).click();
    out.level.push(await said("6 dB louder"), await now(), await page.evaluate(() => document.activeElement.textContent));
  }
  out.rooms = await page.$$eval("#idfacts div", (x) => x.map((n) => n.textContent));
  await page.fill(Q, "zzz");
  out.notes = [await note("No room")];
  await page.fill(Q, "PARROT");
  out.notes.push(await note("2 rooms."));
  out.found = await page.$$eval(L, (x) => x.map((n) => n.textContent));
  await page.click(L + ":nth-child(1)");
  out.added = [await page.textContent("#toast"), await page.evaluate(() => document.activeElement.dataset.save), await page.inputValue(`[aria-label='${B} favorite 1, name']`), await page.inputValue(`[aria-label='${B} favorite 1, room number']`), await page.inputValue(Q)];
  await page.click(L + ":nth-child(1)");
  out.twice = await said("already");
  await page.click(`[data-save=${B}]`);
  await said("Saved.");
  await page.fill(`[aria-label='${B} favorite 2, name']`, "Echo");
  await page.fill(`[aria-label='${B} favorite 2, room number']`, input.dial);
  await page.click(`[data-save=${B}]`);
  out.number = await said(input.dialled);
  await page.click("#nadd");
  out.pre = await page.$$eval("#npre option", (x) => x.map((n) => n.value).join(""));
  await page.selectOption("#npre", "12");
  out.long = (await page.textContent("#prenote")).replace(/ \d+ is kept for [^.]*\./, "");
  await page.click("#nclose");
  for (const [width, height] of [[320, 480], [390, 844], [768, 900], [1280, 900]]) {
    await page.setViewportSize({ width, height });
    out.sizes[width] = await page.evaluate((B) => [document.documentElement.scrollWidth - innerWidth, [...document.querySelectorAll(`#eds-TGS-${B} *`)].filter((n) => { const b = n.getBoundingClientRect(); return b.width && (b.left < 0 || b.right > innerWidth + 0.5); }).length], B);
  }
  await page.click("#tab-gateway");
  await page.selectOption("#tnet", B);
  out.favs = await page.$$eval("#favs .fav", (x) => x.map((n) => n.textContent));
  out.hold = await page.getAttribute("#tnum", "placeholder");
  await page.click("#favs .fav:nth-child(1)");
  out.tuned = await said("Keyed up");
  await page.waitForSelector("#favs .fav:nth-child(1)[aria-pressed=true]");
  await page.fill("#tnum", input.wrong);
  await page.press("#tnum", "Enter");
  out.refused = await said("not in the room list").catch(() => page.textContent("#toast"));
  await page.selectOption("#tnet", "TGIF");
  out.hold += "/" + await page.getAttribute("#tnum", "placeholder");
  await page.click("#tab-edit");
  await page.click("[data-fold=inbody]");
  await page.waitForSelector("#steps > *", { state: "attached" });
  out.steps = await page.$$eval("#steps .step-title", (x) => x.map((n) => n.textContent));
  await page.click("#tab-system");
  await page.click("[data-fold=lgbody]");
  await page.waitForSelector("#logpick button");
  out.logs = await logs();
  await page.click("#logpick button:nth-child(3)");
  await page.waitForSelector("#logpick button:nth-child(3)[aria-pressed=true]");
  const phone = async (width, height) => {
    const at = await open(width, height, true);
    await at.click("#tab-edit");
    await at.waitForSelector(Q, { state: "attached" });
    if (!await at.isVisible(Q)) await at.click(`[data-fold=eds-TGS-${B}]`);
    await at.fill(Q, "us");
    await at.waitForSelector(L);
    out.sizes["app" + width] = await at.evaluate((B) => { const nav = document.querySelector("nav").getBoundingClientRect(), panel = document.querySelector(".panel:not([hidden])").getBoundingClientRect(); return [document.documentElement.scrollWidth - innerWidth, [...document.querySelectorAll(`#eds-TGS-${B} *`)].filter((n) => { const b = n.getBoundingClientRect(); return b.width && (b.left < 0 || b.right > innerWidth + 0.5); }).length + Number(panel.bottom > nav.top + 1)]; }, B);
    const row = at.locator(L).last();
    await row.scrollIntoViewIfNeeded();
    await row.click();
    await at.waitForFunction(() => /is in the list/.test(document.querySelector("#toast").textContent));
    out.sizes["added" + width] = await at.evaluate((B) => { const n = document.activeElement, b = n.getBoundingClientRect(), nav = document.querySelector("nav").getBoundingClientRect(); return [n.dataset.save === B ? 0 : 1, b.top >= 0 && b.bottom <= nav.top + 1 ? 0 : 1]; }, B);
  };
  await Promise.all([phone(390, 844), phone(320, 480)]);
  await page.click("#tab-edit");
  await card.getByRole("button", { name: "Turn off" }).click();
  out.off = [await said(B + " is off."), await page.isVisible(`#eds-TGS-${B}`), await page.$$eval("#tnet option", (x) => x.map((n) => n.value))];
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


PHONE_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], sizes: {}, back: [] };
  const open = async (width, height, app, state) => {
    const page = await (await browser.newContext({ viewport: { width, height }, userAgent: "Mozilla/5.0 (Linux; Android 15)" + (app ? " GatewayApp/0.1.0" : "") })).newPage();
    page.setDefaultTimeout(9000);
    page.on("pageerror", (e) => out.errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
    if (state) await page.route("**/api/status", (r) => r.fulfill({ json: state }));
    await page.goto(input.url);
    await page.waitForSelector("#favs .fav");
    return page;
  };
  const shown = (page) => page.evaluate(() => {
    const seen = (q) => [...document.querySelectorAll(q)].filter((n) => n.getClientRects().length);
    return { tabs: seen("nav button").map((n) => n.textContent), cards: seen("main section h2, #air").map((n) => n.id === "air" ? "air" : n.textContent), buttons: seen("#p-gateway button:not(.fav)").map((n) => n.textContent) };
  });
  const fits = (page) => page.evaluate(() => {
    const nav = document.querySelector("nav").getBoundingClientRect(), panel = document.querySelector(".panel:not([hidden])"), at = panel.getBoundingClientRect(), wide = [...panel.querySelectorAll("button,input,select")].filter((n) => { const b = n.getBoundingClientRect(); return b.width && (b.left < -0.5 || b.right > innerWidth + 0.5); }).length;
    if ([...panel.children].some((n) => getComputedStyle(n).overflowY === "hidden" && n.scrollHeight > n.clientHeight + 1)) return "cut off: " + panel.id;
    return [document.documentElement.scrollWidth - innerWidth, document.documentElement.scrollHeight - innerHeight, wide, Math.round(innerHeight - nav.bottom), at.bottom <= nav.top + 1];
  });
  const back = (page) => page.evaluate(() => window.gatewayBack());
  const title = (page, large, name) => page.evaluate((big) => {
    document.querySelector("#up").textContent = "Up 23 h 59 min";
    for (const [q, px] of big ? [["header h1", 22], ["#who", 17], [".up", 16]] : []) document.querySelector(q).style.fontSize = px + "px";
    const parts = [...document.querySelectorAll("header h1, #who, #up, #up + div, #logout")].filter((n) => n.getClientRects().length).map((n) => { const r = document.createRange(); r.selectNodeContents(n); return n.id === "logout" ? n.getBoundingClientRect() : r.getBoundingClientRect(); });
    const hit = parts.filter((a, i) => parts.some((b, j) => j > i && a.left < b.right + 4 && b.left < a.right + 4 && a.top < b.bottom - 1 && b.top < a.bottom - 1)).length;
    return [parts.length, hit, parts.filter((r) => r.left < 0 || r.right > innerWidth).length];
  }, large).then(async (got) => { if (input.shots) await page.locator("header").screenshot({ path: input.shots + "/title-" + name + (large ? "-large" : "") + ".png" }); return got; });
  const plain = async () => {
    const page = await open(390, 844, false);
    out.plainTitle = [];
    for (const width of [320, 360, 390, 412, 600, 768, 1280]) { await page.setViewportSize({ width, height: 844 }); out.plainTitle.push(await title(page, false, "browser-" + width)); }
    await page.setViewportSize({ width: 390, height: 844 });
    out.plain = await shown(page);
    out.plainBack = await page.evaluate(() => [typeof window.gatewayBack, document.documentElement.className]);
  };
  const size = async (width, height, state) => {
    const page = await open(width, height, true, state), got = [];
    for (const tab of ["gateway", "system", "edit"]) { await page.click("#tab-" + tab); if (tab === "edit") for (const b of await page.$$("#p-edit [data-fold]")) if (await b.isVisible()) await b.click(); await page.waitForTimeout(120); got.push(await fits(page)); }
    await page.click("#tab-gateway");
    const last = page.locator("#favs .fav").nth(9);
    await last.scrollIntoViewIfNeeded();
    got.push(await last.evaluate((n) => { const b = n.getBoundingClientRect(), nav = document.querySelector("nav").getBoundingClientRect(); return b.top >= 0 && b.bottom <= nav.top + 1; }));
    await page.click("#toff", { trial: true });
    await page.click("#txoff", { trial: true });
    got.push(await page.evaluate(() => {
      const at = (q) => document.querySelector(q).getBoundingClientRect(), row = [...document.querySelectorAll("#trow button")].filter((b) => b.getClientRects().length), wide = row.map((b) => b.getBoundingClientRect().width), air = at("#air");
      const over = ["#pend"].map(at).some((n) => n.height && n.top < air.bottom && n.bottom > air.top && n.left < air.right && n.right > air.left);
      return [row.length, Math.abs(wide[0] - wide[1]) < 1, row.every((b) => b.scrollWidth <= b.clientWidth), over];
    }));
    got.push(await title(page, false, "app-" + width), await title(page, true, "app-" + width));
    out.sizes[width + "x" + height + (state ? " with a warning" : "")] = got;
  };
  const phone = async () => {
    const page = await open(390, 844, true);
    out.gateway = await shown(page);
    out.off = await page.evaluate(() => document.querySelector("#trow #txoff").textContent);
    out.back.push(await back(page));
    out.lists = [];
    for (const name of ["favs", "calls", "heard"]) {
      await page.click("#lt-" + name);
      out.lists.push(await page.evaluate(() => { const at = (id) => document.getElementById(id).getBoundingClientRect(), on = ["favlist", "hcard", "callcard"].filter((id) => document.getElementById(id).getClientRects().length); return [on.join(), Math.abs(at(on[0]).top - at("listbar").bottom) < 1, at(on[0]).height > 200, at(on[0]).bottom <= document.querySelector("nav").getBoundingClientRect().top]; }));
    }
    await page.click("#tab-system");
    await page.waitForSelector("#p-system .svc", { state: "attached" });
    out.system = await shown(page);
    out.back.push(await back(page), await page.getAttribute("#tab-gateway", "aria-selected"));
    await page.click("#tab-edit");
    await page.waitForSelector("#idfacts dd", { state: "attached" });
    out.edit = (await shown(page)).cards;
    await page.setViewportSize({ width: 390, height: 500 });
    await page.waitForSelector("nav", { state: "hidden" });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForSelector("nav", { state: "visible" });
    await page.locator("#nets [data-fold]").first().click();
    await page.locator("#nets .slot .n").nth(1).fill("Not saved");
    await page.click("#ereload");
    await page.waitForSelector("#ask[open]");
    out.back.push(await back(page), await page.evaluate(() => document.querySelector("#ask").open));
    await page.click('[data-fold="fbody"]');
    await page.locator("[data-file]").first().click();
    await page.waitForSelector("#uf-overlay:not([hidden])");
    out.back.push(await back(page));
    await page.waitForSelector("#uf-overlay", { state: "hidden" });
    out.back.push(await back(page), await back(page), await page.textContent("#toast"), await back(page));
  };
  const words = async (state, i) => {
    const page = await open(390, 844, true, state);
    await page.waitForFunction(() => document.querySelector("#next").textContent || document.querySelector("#pend").textContent);
    out.words[i] = await page.evaluate(() => [document.querySelector("#next").textContent, document.querySelector("#pend").textContent]);
  };
  out.words = [];
  const sizes = [[390, 844], [360, 640], [320, 480], [844, 390], [1024, 700], [320, 480, input.states[5]], [844, 390, input.states[5]], [667, 375, input.states[3]]];
  const jobs = [plain, phone, ...sizes.map((x) => () => size(...x)), ...input.states.map((state, i) => () => words(state, i))];
  await Promise.all(Array.from({ length: 4 }, async () => { while (jobs.length) await jobs.shift()(); }));
  console.log(JSON.stringify(out));
  await browser.close();
})();
"""
UPDATES_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], spill: {} };
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, acceptDownloads: true });
  page.setDefaultTimeout(9000);
  page.on("pageerror", (e) => out.errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error" && !/status of 40[09]/.test(m.text())) out.errors.push(m.text()); });
  await page.goto(input.url);
  await page.waitForSelector("#favs > *");
  await page.click("#tab-edit");
  out.sum = [await page.waitForFunction(() => document.querySelector("#upsum").textContent).then((x) => x.jsonValue())];
  await page.click("[data-fold=upall]");
  await page.waitForSelector("#upfacts dd");
  const lib = (what) => page.locator("[data-lib='" + what + "']");
  const facts = () => page.$$eval("#upfacts div", (x) => x.map((n) => n.children[0].textContent + ": " + n.children[1].textContent));
  const saidIs = (text) => page.waitForFunction((t) => document.querySelector("#upsaid").textContent.includes(t), text);
  out.order = await page.$$eval("#p-system h2", (x) => x.map((n) => n.textContent));
  out.start = [await facts(), await page.isVisible("#uplib"), await page.$$eval("#upchan button", (x) => x.map((n) => n.textContent + " " + n.getAttribute("aria-pressed")))];
  await page.click("#upchan button:nth-child(2)");
  await page.click("#askyes");
  await page.waitForSelector("#upchan button:nth-child(2)[aria-pressed=true]");
  await page.click("#upcheck");
  await saidIs("Version 1.0.0 is the newest on GitHub.");
  out.found = (await facts()).slice(0, 3);
  out.sum.push(await page.textContent("#upsum"));
  await page.click("#upget");
  await saidIs("Downloaded version 1.0.0");
  await page.waitForSelector("#uplib", { state: "visible" });
  const rows = () => page.$$eval("#uprows .lib", (x) => x.map((n) => [...n.querySelectorAll("b, .step-actions > *")].map((b) => b.textContent + (b.disabled ? " off" : "")).join("|")));
  out.rows = [await rows()];
  await lib("Lock " + input.file).click();
  await page.waitForSelector("[data-lib='Unlock " + input.file + "']");
  out.rows.push(await rows());
  await lib("Unlock " + input.file).click();
  await page.click("#askyes");
  await page.waitForSelector("[data-lib='Lock " + input.file + "']");
  const [got] = await Promise.all([page.waitForEvent("download"), page.click("a[download='" + input.file + "']")]);
  out.got = [got.suggestedFilename(), require("fs").statSync(await got.path()).size];
  await lib("Edit " + input.file).click();
  await page.waitForSelector("#uf-overlay:not([hidden])");
  const text = await page.inputValue("#uf-textarea");
  await page.fill("#uf-textarea", text + "print(\n");
  await page.click("#uf-save");
  await page.click("#askyes");
  await page.waitForSelector("#uf-status.bad");
  out.edit = [await page.textContent("#uf-status"), await page.evaluate(() => document.activeElement.id)];
  await page.fill("#uf-textarea", text + "    pass\n");
  await page.click("#uf-save");
  out.ask = await page.textContent("#askp");
  await page.click("#askyes");
  await page.waitForFunction(() => /^Saved dmrgate/.test(document.querySelector("#toast").textContent));
  await page.click("#uf-close");
  out.back = await page.evaluate(() => document.activeElement.dataset.lib);
  await page.setInputFiles("#upfin", { name: "dmrgate_v0_2_0_20261228.py", mimeType: "text/x-python", buffer: Buffer.from("VERSION = \"0.2.0\"\n") });
  await page.waitForSelector("[data-lib='Delete dmrgate_v0_2_0_20261228.py']");
  await page.setInputFiles("#upfin", { name: "notes.py", mimeType: "text/x-python", buffer: Buffer.from("x") }).catch((e) => out.errors.push(String(e)));
  await page.waitForFunction(() => /look like a dmrgate file/.test(document.querySelector("#toast").textContent));
  await lib("Delete dmrgate_v0_2_0_20261228.py").click();
  await page.click("#askyes");
  await page.waitForFunction(() => document.querySelectorAll("#uprows .lib").length === 1);
  for (const width of [320, 390, 768, 1024, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    out.spill[width] = await page.evaluate(() => [document.documentElement.scrollWidth - innerWidth, [...document.querySelectorAll("#upcard *")].filter((n) => { const b = n.getBoundingClientRect(), c = document.querySelector("#upcard").getBoundingClientRect(); return b.width && (b.right > c.right + 1 || b.left < c.left - 1); }).length]);
  }
  await lib("Install " + input.file).click();
  out.warn = await page.textContent("#askp");
  await page.click("#askyes");
  await saidIs("Installing version 1.0.0.");
  await page.waitForFunction(() => /installer output/.test(document.querySelector("#upout").textContent));
  out.busy = [await page.isDisabled("#upget"), (await rows())[0]];
  await page.waitForFunction(() => /Version 1\.0\.0 is installed and running\./.test(document.querySelector("#upsaid").textContent));
  out.path = await page.evaluate(() => [location.pathname + location.hash, document.querySelector("#p-edit").hidden, performance.getEntriesByType("navigation")[0].type]);
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


FILES_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], sizes: {} };
  for (const [w, h] of [[320, 300], [390, 844], [1280, 900]]) {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    page.setDefaultTimeout(8000);
    page.on("pageerror", (e) => out.errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error" && !/status of 400/.test(m.text())) out.errors.push(m.text()); });
    await page.addInitScript(() => Object.defineProperty(navigator, "clipboard", { value: { writeText: async (t) => { window.copied = t; }, readText: async () => window.copied } }));
    await page.goto(input.url);
    await page.waitForSelector("#favs .fav");
    await page.click("#tab-edit");
    const last = await page.evaluate(() => [...document.querySelectorAll("#p-edit .card")].slice(-5).map((x) => x.id || x.textContent.slice(0, 5)).join());
    const shut = await page.isVisible("#files");
    await page.click("[data-fold=fbody]");
    await page.waitForSelector("[data-file]");
    out.list = [last, shut, await page.$$eval(".ast-name", (all) => all.map((x) => x.firstChild.textContent))];
    await page.click("[data-file='DMRGateway.ini']");
    await page.waitForSelector("#uf-overlay:not([hidden])");
    await page.fill("#uf-textarea", (await page.inputValue("#uf-textarea")) + "X=1\n");
    out.sizes[w] = await page.evaluate(() => { const b = document.querySelector("#uf-box"), t = document.querySelector("#uf-textarea").getBoundingClientRect(), r = b.getBoundingClientRect();
      return { box: [r.left, r.top, innerWidth - r.right, innerHeight - r.bottom].map(Math.round), wide: b.scrollWidth - b.clientWidth, high: Math.round(t.height), page: document.documentElement.scrollWidth - innerWidth,
        spill: [...b.querySelectorAll("button")].filter((x) => x.offsetParent && x.scrollWidth > x.clientWidth + 1).map((x) => x.textContent), taps: Math.min(...[...b.querySelectorAll("button")].filter((x) => x.offsetParent).map((x) => x.getBoundingClientRect().height)) }; });
    await page.keyboard.press("Escape");
    await page.waitForSelector("#ask[open]");
    if (w < 1280) { await page.click("#askyes"); await page.waitForSelector("#uf-overlay", { state: "hidden" }); await page.close(); continue; }
    await page.click("#askno");
    out.kept = /X=1\n$/.test(await page.inputValue("#uf-textarea"));
    const status = () => page.textContent("#uf-status"), said = (re) => page.waitForFunction((r) => new RegExp(r).test(document.querySelector("#uf-status").textContent), re), text = () => page.inputValue("#uf-textarea");
    await page.click("#uf-reload"); await page.click("#askyes");
    await page.waitForFunction(() => !/X=1/.test(document.querySelector("#uf-textarea").value));
    out.start = [await page.isDisabled("#uf-save"), await page.isVisible("#uf-undo"), await page.evaluate(() => document.querySelector("#app").inert)];
    await page.fill("#uf-find-inp", "debug=");
    out.find = [await page.textContent("#uf-find-count")];
    await page.click("#uf-find-next"); out.find.push(await page.textContent("#uf-find-count"));
    out.find.push(await page.evaluate(() => { const t = document.querySelector("#uf-textarea"); return t.value.slice(t.selectionStart, t.selectionEnd); }));
    await page.press("#uf-find-inp", "Escape");
    await page.click("#uf-copy"); out.copy = (await page.evaluate(() => window.copied)) === await text();
    await page.evaluate(() => { document.querySelector("#call").value = "TYPED"; });
    const good = await text();
    await page.fill("#uf-textarea", good.replace("RuleTrace=0", "RuleTrace 1"));
    await page.click("#uf-save"); await page.click("#askyes"); await said("^Line");
    out.bad = [await status(), await page.evaluate(() => { const t = document.querySelector("#uf-textarea"); return t.value.slice(t.selectionStart, t.selectionEnd); }), await page.isDisabled("#uf-save")];
    await page.fill("#uf-textarea", good.replace("RuleTrace=0", "RuleTrace=1"));
    out.typed = [await status(), await page.isDisabled("#uf-save")];
    await page.click("#uf-save"); out.ask = await page.textContent("#ask"); await page.click("#askyes"); await said("by hand");
    out.saved = [await status(), await page.isDisabled("#uf-save"), await page.isVisible("#uf-undo"), /RuleTrace=1/.test(await text())];
    await page.click("#uf-close"); await page.waitForSelector(".ast-name .warn");
    out.row = [await page.textContent(".ast-name .warn"), await page.evaluate(() => document.activeElement.dataset.file || ""), await page.evaluate(() => document.querySelector("#app").inert)];
    await page.click("[data-file='DMRGateway.ini']"); await page.click("#uf-undo"); await page.click("#askyes");
    await page.waitForFunction(() => /RuleTrace=0/.test(document.querySelector("#uf-textarea").value));
    out.radio = await page.inputValue("#call");
    out.undone = [await status(), await page.isVisible("#uf-undo")];
    await page.click("#uf-close");
    await page.click("[data-file='dmrgate.json']"); await page.waitForSelector("#uf-overlay:not([hidden])");
    await page.fill("#uf-textarea", (await text()).replace("433.550", "433.600"));
    await page.click("#uf-save"); await page.click("#askyes");
    await page.waitForFunction(() => document.querySelector("#freq").value === "433.600");
    await page.fill("#uf-textarea", (await text()) + " ");
    await page.route("**/api/status", (r) => r.fulfill({ status: 401, contentType: "application/json", body: "{}" }));
    await page.waitForSelector("#login:not([hidden])");
    out.login = [await page.isVisible("#uf-overlay"), await text(), await page.isVisible("#pw")];
    await page.close();
  }
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
"""


ROOM_LIST = b"""# YSF rooms
00052;GB-CQ-UK-ECHO;Echo;192.0.2.52;42000;000;
00074;ES-PARROT-QB;Parrot;192.0.2.74;42001;003;
03100;US-Kings of Dig;Kings;192.0.2.31;42000;010;
32888;US-FireSideRadio;FiresideRadio;rooms.example;42000;000;
99999;DE-Parrot;Parrot;192.0.2.99;42000;000;
04000;US-Not a room;Unlink;192.0.2.40;42000;000;
00053;XX-No port;x;192.0.2.53;99999;000;
00054;XX-Bad host;x;a b;42000;000;
"""


class Rooms(Base):
    def setUp(self):
        super().setUp()
        self.b = self.m.YSF
        self.older()
        self.m.YSF.least = 5
        run = self.m._run
        self.m._run = lambda cmd, *more: "" if cmd[0] == "systemctl" else run(cmd, *more)
        self.asked = []
        self.m._gh_fetch_impl = lambda url, limit, head=None: self.asked.append(url) or ROOM_LIST
        self.m.Watch.read = lambda watch, args: None
        self.m.find_radio = lambda: {"dev": "ttyACM0", "port": "/dev/ttyACM0", "product": "x"}

    def switch(self, on=True, name="DMR2YSF"):
        said = self.m.save_net({"action": "save", "was": name, "net": {"on": on}})
        end = time.time() + 10
        while self.m.IDS["busy"] and time.time() < end:
            time.sleep(0.01)
        return said

    def built(self, bridge):
        for key in bridge.keys:
            write(self.m.program_path(key), "x", 0o755)
        for name, text in self.m.bridge_units(bridge).items():
            write(self.path("units", name), text)

    def ready(self, *rooms, bridge=None):
        bridge = bridge or self.b
        self.two()
        self.installed()
        self.built(bridge)
        self.switch(name=bridge.name)
        self.m.save_favs({"favs": [{"num": num, "net": bridge.name, "label": label} for num, label in rooms]})
        self.calls.clear()

    def about(self, name):
        return next(net["rooms"] for net in self.m.settings_view()["nets"] if net["name"] == name)

    def row(self, name="DMR2YSF"):
        return next(net for net in self.m.status_view()["nets"] if net["name"] == name)

    def say(self, unit, text, at=None):
        self.m.WATCH.feed(unit, at or time.time(), "M: 2026-12-28 12:00:00.000 " + text)


class Ysf(Rooms):
    def test_it_is_there_off_and_changes_nothing(self):
        self.two()
        self.installed()
        s = self.m.settings_now()
        self.assertEqual((s["nets"][-5], self.m.bridge_ready(self.m.YSF), self.m.hotspot_complete()), (self.m.bridge_net(self.m.YSF, False), False, True))
        self.assertEqual([net["name"] for net in self.m.used_nets(s)], ["BrandMeister", "TGIF"])
        self.assertNotIn("YSF", self.m.gateway_ini(s))
        view = self.m.status_view()
        self.assertEqual((view["install"]["update"], view["next"], [step["key"] for step in view["install"]["steps"]]), (False, "", ["radio", "tools", "host", "net", "boot"]))
        self.assertEqual((self.row()["state"], self.row()["text"]), ("off", "Off"))
        self.assertNotIn("YSFGateway.ini", [row["name"] for row in self.m.files_view()["files"]])
        self.assertEqual(self.m.reset_plan()["remove"], [])

    def test_a_refresh_reads_as_little_with_many_calls_as_with_none(self):
        self.two()
        self.installed()
        for bridge in self.m.BRIDGES:
            self.built(bridge)
            self.switch(name=bridge.name)
        now, seen, real, opened = time.time(), self.m.WATCH.refresh(180), open, []
        calls = [{"way": "in" if n % 2 else "out", "from": "3101234", "to": to, "secs": 2.0, "at": now - 60 + n, "loss": None, "cut": False}
                 for n, to in enumerate(["TG 9", "TG 91", "TG 5009050", "TG 7044444", "TG 9022022", "TG 1009050", "TG 2010312", "TG 15000001"] * 3)]

        def spy(path, *more, **kinds):
            opened.append(str(path))
            return real(path, *more, **kinds)

        def reads(rows):
            self.m.WATCH.refresh = lambda limit: dict(seen, calls=[dict(row) for row in rows], last=None)
            opened.clear()
            with unittest.mock.patch("builtins.open", spy):
                view = self.m.status_view()
            return sorted(path for path in opened if path.startswith(self.path("units"))), [call["place"]["net"] for call in view["calls"]]
        idle, _none = reads([])
        busy, places = reads(calls)
        self.assertEqual(busy, idle)
        self.assertLess(max(collections.Counter(busy).values()), 10)
        self.assertEqual(set(places), {"BrandMeister", "TGIF", "DMR2YSF", "DMR2NXDN", "DMR2P25", "DMR2DSTAR", "DMR2M17"})

    def test_a_number_that_is_no_room_in_a_settings_file_changed_by_hand(self):
        self.ready(("44444", "ECR"))
        s = json.loads(json.dumps(self.m.settings_now()))
        good = self.m.rooms_json(s, self.b)
        s["tunes"].append({"net": "DMR2YSF", "tg": "9990#", "at": 1.0})
        self.assertEqual(self.m.rooms_json(self.m.clean_settings(s), self.b), good)

    def test_its_row_is_kept_as_it_is(self):
        self.fill()
        with self.assertRaisesRegex(self.m.SettingsError, "The name DMR2YSF is kept for the YSF rooms"):
            self.net("dmr2ysf", was="", address="x.example", password="word", prefix=8)
        for body in ({"action": "remove", "was": "DMR2YSF"}, {"action": "forget", "was": "DMR2YSF"}, {"action": "save", "was": "DMR2YSF"},
                     {"action": "save", "was": "DMR2YSF", "net": {"name": "x"}}, {"action": "save", "was": "DMR2YSF", "net": {"on": "yes"}}):
            with self.assertRaises(self.m.SettingsError):
                self.m.save_net(body)
        self.switch()
        raw = json.loads(read(self.m.CONF_PATH))
        raw["nets"][-5].update(name="Other", password="x", prefix=3, url="http://x")
        raw["nets"].insert(0, raw["nets"].pop())
        write(self.m.CONF_PATH, json.dumps(raw))
        self.assertEqual([(net["name"], net["prefix"], net["on"]) for net in self.m.load_settings()["nets"]], [("BrandMeister", 0, True), ("DMR2YSF", 7, True), ("DMR2NXDN", 9, False), ("DMR2P25", 1, False), ("DMR2DSTAR", 2, False), ("DMR2M17", 15, False)])
        self.assertEqual(self.m.load_settings()["nets"][-5:], self.bridges(True))
        self.net("TGIF", password="key-of-tgif")
        self.assertEqual([net["name"] for net in self.m.settings_now()["nets"]], ["BrandMeister", "TGIF", "DMR2YSF", "DMR2NXDN", "DMR2P25", "DMR2DSTAR", "DMR2M17"])

    def test_an_older_network_makes_room_for_it(self):
        nets = [{"name": name, "address": address, "password": "word", "prefix": prefix} for name, address, prefix in (
            ("BrandMeister", "3102.master.brandmeister.network:62031", 0), ("TGIF", "tgif.network:62031", 7), ("ADN", "adn.example:62031", 5))]
        write(self.m.CONF_PATH, json.dumps({"nets": nets, "favs": [{"num": "9050", "net": "TGIF", "label": "ECR"}, {"num": "7", "net": "ADN", "label": "Seven"}]}))
        s = self.m.load_settings()
        self.assertEqual({net["name"]: net["prefix"] for net in s["nets"]}, {"BrandMeister": 0, "TGIF": 5, "ADN": 8, "DMR2YSF": 7, "DMR2NXDN": 9, "DMR2P25": 1, "DMR2DSTAR": 2, "DMR2M17": 15})
        self.assertEqual([fav["label"] for fav in s["favs"]], ["ECR", "Seven"])
        write(self.m.CONF_PATH, json.dumps({"nets": nets[:2]}))
        self.assertEqual({net["name"]: net["prefix"] for net in self.m.load_settings()["nets"]}, {"BrandMeister": 0, "TGIF": 5, "DMR2YSF": 7, "DMR2NXDN": 9, "DMR2P25": 1, "DMR2DSTAR": 2, "DMR2M17": 15})

    def test_turned_on_it_asks_for_its_programs_and_the_rooms(self):
        self.two()
        self.installed()
        self.assertEqual(self.switch(), (200, "DMR2YSF is on. The room list is on its way. " + self.m.BRIDGE_BUILD))
        self.assertEqual((self.asked, self.m.ids_view()["said"], self.m.ids_view()["rooms"]), ([self.m.YSF.url], "5 YSF rooms are here.", [["YSF", 5]]))
        view = self.m.status_view()
        self.assertEqual((view["install"]["complete"], view["install"]["update"], view["next"]), (True, True, "DMR2YSF: " + self.m.BRIDGE_BUILD))
        self.assertEqual([(step["key"], step["state"]) for step in view["install"]["steps"]][4:6], [("ysf", ""), ("link", "")])
        self.assertEqual((self.row()["state"], self.row()["text"], self.row()["used"]), ("wait", self.m.BRIDGE_BUILD, False))
        self.assertNotIn("DMR2YSF", self.m.gateway_ini(self.m.settings_now()))
        with self.assertRaisesRegex(self.m.SettingsError, "Its two programs are not built yet"):
            self.m.tune({"net": "DMR2YSF", "tg": "52"})
        self.assertEqual(self.calls, [])
        self.m.job_spawn = lambda action: ""
        self.assertEqual(self.m.job_start("update")[0], 200)
        self.assertEqual(self.switch(False), (200, "DMR2YSF is off."))

    def test_the_files_it_writes(self):
        self.ready(("52", "UK echo"), ("32888", "Fireside"))
        self.m.tune({"net": "DMR2YSF", "tg": "99999"})
        s = self.m.settings_now()
        net = read(os.path.join(self.m.CONFIG_DIR, "DMRGateway.ini"))
        part = next(part for part in net.split("\n\n") if "\nName=DMR2YSF\n" in part)
        for line in ("Address=127.0.0.1", "Port=62053", "Local=62054", "TGRewrite=2,9,2,99999,1", "TGRewrite=2,7000001,2,1,999999", "TGRewrite=2,7000000,2,4000,1"):
            self.assertIn("\n" + line + "\n", part + "\n")
        self.assertNotIn("PassAll", part)
        ysf, link = (read(os.path.join(self.m.CONFIG_DIR, name)) for name in ("YSFGateway.ini", "DMR2YSF.ini"))
        for line in ("Callsign=N0CALL", "RptPort=62055", "LocalPort=62056", "Port=62057", "Hosts=" + self.m.YSF.run, "InactivityTimeout=0"):
            self.assertIn("\n" + line + "\n", ysf)
        for line in ("GatewayPort=62056", "LocalPort=62055", "RptPort=62054", "LocalPort=62053", "TGUnlink=4000", "Id=1234567", "File=" + self.m.OWN_ID_PATH):
            self.assertIn("\n" + line + "\n", link)
        self.assertEqual(read(self.m.OWN_ID_PATH), "1234567\tN0CALL\n")
        rooms = json.loads(read(self.m.YSF.json))["reflectors"]
        self.assertEqual([(r["designator"], r["country"] + "-" + r["name"], r["ipv4"], r["port"]) for r in rooms],
                         [("00052", "GB-CQ-UK-ECHO", "192.0.2.52", 42000), ("32888", "US-FireSideRadio", "rooms.example", 42000), ("99999", "DE-Parrot", "192.0.2.99", 42000)])
        self.assertEqual([oct(os.stat(path).st_mode & 0o777) for path in (self.m.YSF.json, self.m.OWN_ID_PATH, os.path.join(self.m.CONFIG_DIR, "DMR2YSF.ini"))], ["0o644", "0o644", "0o600"])
        self.assertEqual([call for call in self.calls if "dmrgate-ysf.service" in call], [("enable", "dmrgate-ysf.service", "dmrgate-dmr2ysf.service"), ("restart", "dmrgate-ysf.service", "dmrgate-dmr2ysf.service")])
        self.assertLess(self.calls.index(("restart", "dmrgate-ysf.service", "dmrgate-dmr2ysf.service")), self.calls.index(("restart", "dmrgateway.service")))
        self.calls.clear()
        self.m.tune({"net": "DMR2YSF", "tg": "52"})
        self.assertEqual(self.calls, [("restart", "dmrgateway.service")])
        self.assertEqual([row["name"] for row in self.m.files_view()["files"]], ["DMRGateway.ini", "MMDVM-Host.ini", "YSFGateway.ini", "DMR2YSF.ini", "dmrgate.json"])
        text = self.m.file_text("YSFGateway.ini", s)
        self.assertEqual(self.m.file_save({"name": "YSFGateway.ini", "mark": self.m.line_mark(text), "text": text.replace("Description=DMR_1701_Gateway", "Description=Home")}), (200, "Saved YSFGateway.ini."))
        self.assertIn("\nDescription=Home\n", read(os.path.join(self.m.CONFIG_DIR, "YSFGateway.ini")))

    def test_the_units(self):
        units = self.m.bridge_units(self.m.YSF)
        self.assertEqual(list(units), ["dmrgate-ysf.service", "dmrgate-dmr2ysf.service"])
        for text in units.values():
            self.assertTrue(text.startswith(self.m.UNIT_MARK + "\n[Unit]\n"))
            self.assertIn("DynamicUser=yes", text)
        self.assertIn("\nPartOf=dmrgate-ysf.service\n", units["dmrgate-dmr2ysf.service"])
        self.assertNotIn("PartOf", units["dmrgate-ysf.service"])
        self.assertIn("\nLoadCredential=ysf_rooms.json:%s\nRuntimeDirectory=dmrgate-ysf\nExecStartPre=/usr/bin/install -m 600 ${CREDENTIALS_DIRECTORY}/ysf_rooms.json /run/dmrgate-ysf/rooms.json\nExecStart=" % self.m.YSF.json, units["dmrgate-ysf.service"])
        self.assertNotIn("ExecStartPre", units["dmrgate-dmr2ysf.service"] + self.m.hotspot_units()["dmrgateway.service"])
        self.assertEqual(self.m.hotspot_units()["mmdvmhost.service"].count("ExecStartPre"), 1)
        self.assertFalse(set(units) & set(self.m.DVS_UNITS))
        self.assertEqual(len({self.m.HOST_UDP, self.m.GATE_UDP, *[getattr(bridge, port) for bridge in self.m.BRIDGES for port in ("udp", "back", "link", "gate", "out")]}), 27)
        if shutil.which("systemd-analyze"):
            self.installed()
            self.built(self.b)
            for name in units:
                got = subprocess.run(["systemd-analyze", "verify", self.path("units", name)], capture_output=True, text=True, timeout=60)
                self.assertEqual([line for line in (got.stderr + got.stdout).splitlines() if self.path("units", name) in line], [])

    def test_the_room_list(self):
        self.assertEqual(self.m.rooms_view("echo", self.m.YSF), {"ok": True, "total": 0, "found": 0, "rooms": []})
        write(self.m.YSF.path, ROOM_LIST.decode())
        self.assertEqual(list(self.m.rooms_now(self.m.YSF)), ["52", "74", "3100", "32888", "99999"])
        find = lambda text: [row[0] for row in self.m.rooms_view(text, self.m.YSF)["rooms"]]
        self.assertEqual([find(text) for text in ("parrot", "PARROT de", "us", "52", "3100", "00052", "", "  ", "nothing", ";")], [["74", "99999"], ["99999"], ["3100", "32888"], ["52"], ["3100"], ["52"], [], [], [], []])
        self.assertEqual(self.m.rooms_view("echo", self.m.YSF)["rooms"], [["52", "GB-CQ-UK-ECHO", "Echo"]])
        self.m.ROOMS_SHOWN = 1
        self.assertEqual((self.m.rooms_view("us", self.m.YSF)["found"], len(self.m.rooms_view("us", self.m.YSF)["rooms"])), (2, 1))
        self.m._gh_fetch_impl = lambda url, limit, head=None: b"<html>busy</html>"
        self.assertRaisesRegex(self.m.GhRejected, "not the list of YSF rooms", self.m.rooms_get, self.m.YSF)
        self.assertEqual(len(self.m.rooms_now(self.m.YSF)), 5)

    def test_picking_a_room(self):
        self.ready(("52", ""))
        self.assertEqual(self.m.settings_now()["favs"], [{"label": "Room 00052", "num": "52", "net": "DMR2YSF"}])
        self.assertIn("Room 00052 is picked.", self.m.tune({"net": "DMR2YSF", "tg": "7000052"})[1])
        self.assertEqual(self.m.status_view()["tune"]["tg"], "52")
        for num, words in (("53", "Room 00053 is not in the room list"), ("310000", "up to 5 digits"), ("52#", "up to 5 digits")):
            with self.assertRaisesRegex(self.m.SettingsError, words):
                self.m.tune({"net": "DMR2YSF", "tg": num})
        self.assertEqual(self.m.save_favs({"favs": [{"num": "7000123", "net": "DMR2YSF", "label": "Later"}]}), (200, "Saved as Room 00123. 7000123 is its number on the handheld."))
        self.assertEqual(self.m.save_favs({"favs": [{"num": "124", "net": "DMR2YSF", "label": "Later"}]}), (200, "Saved as Room 00124. It is not in the room list."))
        for num in ("123456", "4000", "52#"):
            with self.assertRaisesRegex(self.m.SettingsError, "up to 5 digits"):
                self.m.save_favs({"favs": [{"num": num, "net": "DMR2YSF", "label": "x"}]})
        os.remove(self.m.YSF.path)
        with self.assertRaisesRegex(self.m.SettingsError, "The room list is not on this Pi yet"):
            self.m.tune({"net": "DMR2YSF", "tg": "52"})
        s = self.m.settings_now()
        self.assertEqual([self.m.place(self.m.look(s), to, time.time())["tg"] for to in ("TG 9", "TG 7000099", "TG 7000000")], ["52", "99", "4000"])
        self.assertEqual(self.m.place(self.m.look(s), "TG 7000000", time.time())["net"], "DMR2YSF")
        self.assertIn("This Pi is silent now", self.m.tune({"off": True})[1])
        self.assertEqual(self.m.tune_now(self.m.settings_now())["net"], "DMR2YSF")

    def test_a_room_without_a_favorite_shows_its_name(self):
        self.ready()
        self.m.tune({"net": "DMR2YSF", "tg": "3100"})
        self.assertEqual(self.m.status_view()["tune"]["name"], "US-Kings of Dig")

    def test_the_state_of_the_room(self):
        self.ready()
        up = {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True}
        self.m.units_state = lambda: {name: dict(up) for name in self.m.shown_units()}
        self.assertEqual(self.m.shown_units(), ("mmdvmhost.service", "dmrgateway.service", "dmrgate-ysf.service", "dmrgate-dmr2ysf.service", "dmrgate.service"))
        self.assertEqual(self.row()["state"], "wait")
        self.say("dmrgateway.service", "DMR2YSF, Logged into the master successfully")
        self.assertEqual((self.row()["state"], self.row()["text"]), ("ok", "Ready, no room linked"))
        for said, state, text in (('Connect to 00052 - "GB-CQ-UK-ECHO   " has been requested by N0CALL    ', "warn", "Calling GB-CQ-UK-ECHO"), ("Linked to GB-CQ-UK-ECHO   ", "ok", "Linked to GB-CQ-UK-ECHO"),
                                  ("Link has failed, polls lost", "warn", "The room does not answer. It is called again every 2 minutes."),
                                  ('(re-)connection to 00052 - "GB-CQ-UK-ECHO   "', "warn", "Calling GB-CQ-UK-ECHO"), ("Linked to GB-CQ-UK-ECHO   ", "ok", "Linked to GB-CQ-UK-ECHO"),
                                  ("Disconnect has been requested by N0CALL    ", "ok", "Ready, no room linked"),
                                  ('Connect to 03100 - "US-KINGS OF DIG " has been requested by N0CALL    ', "warn", "Calling US-Kings of Dig"), ("Linked to US-KINGS OF DIG ", "ok", "Linked to US-Kings of Dig"),
                                  ("Linked to DE-ELSEWHERE    ", "ok", "Linked to DE-ELSEWHERE"),
                                  ("Trying to find non existent YSF reflector with an id of 00074", "warn", "Room 00074 is not loaded. Pick it on the Gateway tab.")):
            self.say("dmrgate-ysf.service", said)
            self.assertEqual((self.row()["state"], self.row()["text"]), (state, text))
            self.assertTrue(self.m.signed_in(self.m.settings_now(), "DMR2YSF"))
        self.say("dmrgate-ysf.service", "YSFGateway-20261028 exited on receipt of SIGTERM")
        self.assertEqual(self.row()["text"], "Ready, no room linked")
        self.say("dmrgate-ysf.service", "Unable to load/parse JSON file /var/lib/asl_dvs/dmrgate/ysf_rooms.json")
        self.say("dmrgate-ysf.service", "YSFGateway-20261028 is starting")
        self.assertEqual((self.row()["state"], self.row()["text"]), ("warn", self.m.ROOMS_UNREAD % ("YSFGateway", "YSF")))
        self.say("dmrgate-ysf.service", "YSFGateway-20261028 exited on receipt of SIGTERM")
        self.say("dmrgate-ysf.service", "YSFGateway-20261028 is starting")
        self.assertEqual(self.row()["text"], "Ready, no room linked")
        self.m.units_state = lambda: {name: dict(up, active="failed" if name == "dmrgate-ysf.service" else "active") for name in self.m.shown_units()}
        self.assertEqual((self.row()["state"], self.row()["text"]), ("bad", "YSFGateway is not running. Restart it on the System tab."))
        self.assertFalse(self.m.signed_in(self.m.settings_now(), "DMR2YSF"))

    def test_a_caller_without_a_dmr_id_shows_a_call_sign(self):
        self.ready()
        self.m.tune({"net": "DMR2YSF", "tg": "52"})
        self.m.units_state = lambda: {"mmdvmhost.service": {"active": "active", "found": True, "text": "Running", "tone": "ok"}}
        now = time.time()
        call = lambda src, to, at: self.say("mmdvmhost.service", "DMR Slot 2, received network voice header from %s to TG %s" % (src, to), at)
        self.say("dmrgate-dmr2ysf.service", "Received YSF Header: Src: W9NOID     Dst: ALL       ", now)
        call("52", "9", now + 0.4)
        self.assertEqual([self.m.status_view()["now"][key] for key in ("from", "place")], ["W9NOID", {"net": "DMR2YSF", "tg": "52", "name": "GB-CQ-UK-ECHO"}])
        self.assertNotIn("ysf", self.m.status_view()["now"])
        self.say("mmdvmhost.service", "DMR Slot 2, received network end of voice transmission from 52 to TG 9, 3.0 seconds, 0% packet loss, BER: 0.0%", now + 3)
        self.assertEqual((self.m.status_view()["last"]["from"], self.m.status_view()["calls"][0]["from"]), ("W9NOID", "W9NOID"))
        call("52", "9", now + 9)
        self.assertEqual(self.m.status_view()["now"]["from"], "52")
        self.say("dmrgate-dmr2ysf.service", "Received YSF Header: Src: K1TEST     Dst: ALL       ", now + 20)
        call("3112345", "9", now + 20.3)
        self.assertEqual(self.m.status_view()["now"]["from"], "3112345")
        call("91", "5000091", now + 21)
        self.assertEqual(self.m.status_view()["now"]["from"], "91")

    def test_the_list_of_ids_fits_the_memory(self):
        self.ready()
        write(self.m.IDS_PATH, "0\t2\n1234567\tN0CALL\tA\tB\n3112345\tK1TEST\tC\tD\n")
        for mb, path in ((512, self.m.OWN_ID_PATH), (1024, self.m.IDS_PATH), (0, self.m.OWN_ID_PATH)):
            self.m._hc_meminfo = lambda mb=mb: {"MemTotal": mb} if mb else {}
            self.assertEqual(self.m.link_ids(self.m.settings_now()), path)
        self.m._hc_meminfo = lambda: {"MemTotal": 4000}
        write(self.m.IDS_PATH, "0\t2\n1234567\tN0OTHER\tA\tB\n3112345\tK1TEST\tC\tD\n")
        os.utime(self.m.IDS_PATH, (1, 1))
        self.assertEqual(self.m.link_ids(self.m.settings_now()), self.m.OWN_ID_PATH)

    def test_new_rooms_wait_until_no_room_is_linked(self):
        self.ready(("52", "UK echo"))
        self.assertTrue(self.m.keep_rooms())
        self.calls.clear()
        self.assertFalse(self.m.keep_rooms())
        self.m.save_favs({"favs": [{"num": "74", "net": "DMR2YSF", "label": "Spain"}]})
        self.say("dmrgate-ysf.service", "Linked to GB-CQ-UK-ECHO   ")
        self.assertFalse(self.m.keep_rooms())
        self.assertEqual(self.calls, [])
        self.say("dmrgate-ysf.service", "Disconnect has been requested by N0CALL    ")
        self.assertTrue(self.m.keep_rooms())
        self.assertEqual(self.calls, [("enable", *self.m.YSF.units), ("restart", *self.m.YSF.units)])
        self.assertEqual([room["designator"] for room in json.loads(read(self.m.YSF.json))["reflectors"]], ["00074"])

    def test_services_of_an_older_version_are_updated(self):
        self.ready(("52", "UK echo"))
        self.m.keep_rooms()
        unit, told = self.path("units", "dmrgate-ysf.service"), []
        self.m.log_event = lambda text, *_level: told.append(text)
        new = read(unit)
        write(unit, re.sub(r"LoadCredential=ysf_rooms.*?(?=ExecStart=)", "", new, flags=re.S))
        self.assertNotIn("rooms", read(unit).split("[Service]")[1])
        self.calls.clear()
        self.say("dmrgate-ysf.service", "Linked to GB-CQ-UK-ECHO   ")
        self.assertFalse(self.m.keep_rooms())
        self.say("dmrgate-ysf.service", "Trying to find non existent YSF reflector with an id of 00052")
        self.assertTrue(self.m.keep_rooms())
        self.assertEqual((read(unit), told), (new, ["The YSF services are updated."]))
        self.assertEqual(self.calls, [("daemon-reload",), ("enable", *self.m.YSF.units), ("restart", *self.m.YSF.units)])
        self.assertFalse(self.m.keep_rooms())
        write(unit, "[Unit]\nDescription=not ours\n")
        self.assertFalse(self.m.keep_rooms())
        self.assertEqual(read(unit), "[Unit]\nDescription=not ours\n")

    def test_turned_off_it_stops(self):
        self.ready(("52", "UK echo"))
        self.m.tune({"net": "DMR2YSF", "tg": "52"})
        self.calls.clear()
        self.assertEqual(self.switch(False), (200, "DMR2YSF is off."))
        self.assertEqual(self.calls, [("disable", "--now", *self.m.YSF.units), ("restart", "dmrgateway.service")])
        self.assertFalse(os.path.exists(os.path.join(self.m.CONFIG_DIR, "DMR2YSF.ini")))
        self.assertNotIn("DMR2YSF", read(os.path.join(self.m.CONFIG_DIR, "DMRGateway.ini")))
        self.assertEqual([fav["num"] for fav in self.m.settings_now()["favs"]], ["52"])
        self.assertEqual(self.m.service_action("dmrgate-ysf.service", "start"), (409, "Turn DMR2YSF on first, on the Edit tab."))
        self.calls.clear()
        self.switch()
        self.assertEqual([call[0] for call in self.calls], ["enable", "restart", "restart"])
        self.assertEqual(self.m.service_action("dmrgate-ysf.service", "restart"), (200, "Restarting."))

    def test_the_other_tabs(self):
        self.ready(("52", "UK echo"))
        self.m.reach_state = lambda host: {"text": host, "tone": "ok"}
        view = self.m.system_view()
        self.assertEqual([row["name"] for row in view["services"]], ["mmdvmhost", "dmrgateway", "dmrgate-ysf", "dmrgate-dmr2ysf", "dmrgate"])
        self.assertEqual([row["name"] for row in view["net"]["reach"]], ["BrandMeister", "TGIF"])
        self.assertEqual(view["net"]["modes"], [{"name": "DMR2YSF", "mode": "YSF"}])
        self.assertEqual(list(self.m.heard_settings(self.m.settings_now(), True)["networks"]), ["BrandMeister", "TGIF"])
        self.m.journal_rows = lambda units, args: [(units[0], time.time(), "M: 2026-12-28 12:00:00.000 %s, a password is not-needed" % " ".join(units), "")]
        self.assertIn("dmrgate-ysf.service dmrgate-dmr2ysf.service, a password is not-needed", self.m.log_view("ysf"))
        self.assertIn("== YSF log ==", self.m.log_view("all"))
        head = r"^DMR_1701_Gateway %s, \d{4}-\d\d-\d\d [0-9:]{8}, system up \d+ minutes\nYSF sliders: your voice as it comes%s\n" % (re.escape(self.m.VERSION), HELPED)
        self.assertRegex(self.m.log_view("modes"), head + r"\n== YSF log ==\n[0-9:]{8}  dmrgate-ysf\.service dmrgate-dmr2ysf\.service, a password is not-needed$")
        self.switch(False)
        self.assertEqual(self.m.system_view()["net"]["modes"], [])
        self.assertNotIn("== YSF log ==", self.m.log_view("all"))
        self.assertEqual(self.m.log_view("modes"), "No mode is on. Switch one on on the Edit tab.")

    def test_reset_and_removal(self):
        self.ready(("52", "UK echo"))
        self.m.hotspot_start(self.m.settings_now())
        os.remove(self.m.program_path("host"))
        gone = self.m.reset_plan()["remove"]
        for path in (*[self.path("units", name) for name in self.m.YSF.units], os.path.join(self.m.CONFIG_DIR, "DMR2YSF.ini"), self.m.YSF.json):
            self.assertIn(path, gone)
        self.calls.clear()
        self.m.remove_hotspot(lambda text: None)
        self.assertEqual([path for path in gone if os.path.exists(path)], [])
        self.assertIn(("disable", "--now", "mmdvmhost.service", "dmrgateway.service", *self.m.YSF.units), self.calls)
        self.assertTrue(os.path.exists(self.m.YSF.path))

    def test_the_lists_are_kept_fresh(self):
        self.ready()
        self.m.HOSTS_LEAST = self.m.IDS_LEAST = 3
        self.m._gh_fetch_impl = lambda url, limit, head=None: self.asked.append(url) or {self.m.YSF.url: ROOM_LIST, self.m.HOSTS_URL: HOST_LIST}.get(url, ID_LIST)
        done = lambda: [time.sleep(0.01) for _ in range(1000) if self.m.IDS["busy"]]
        self.assertFalse(self.m.ids_due())
        self.m.IDS["tried"] = float("-inf")
        os.utime(self.m.YSF.path, (time.time() - 40 * 3600,) * 2)
        self.assertTrue(self.m.ids_due())
        self.asked.clear()
        self.m.ids_keep()
        done()
        self.assertEqual(self.asked, [self.m.YSF.url])
        self.asked.clear()
        self.m.ids_do({"action": "get"})
        done()
        self.assertEqual((len(self.asked), self.m.ids_view()["said"]), (3, "7 servers, 5 YSF rooms and 4 user IDs are here."))
        self.m.ids_do({"action": "remove"})
        self.assertEqual(self.m.lists_here(), ["rooms"])
        self.switch(False)
        self.m.ids_do({"action": "remove"})
        self.assertEqual(self.m.lists_here(), [])


NXDN_LIST = {"reflectors": [
    {"designator": 22022, "name": "PA Parrot - Echo", "ipv4": "192.0.2.22", "ipv6": None, "port": 41400, "sponsor": "W3TEST", "country": "US"},
    {"designator": 10200, "name": "NXDN North America", "ipv4": "192.0.2.10", "ipv6": "2001:db8::1", "port": 42400, "sponsor": "Net", "country": "US"},
    {"designator": 137, "name": None, "ipv4": "192.0.2.37", "ipv6": None, "port": 41400, "sponsor": "W3TEST", "country": "US"},
    {"designator": 28600, "name": "NXDN T\u00dcRK\u0130YE | [x]", "ipv4": "192.0.2.86", "ipv6": None, "port": 41400, "sponsor": None, "country": "TR"},
    {"designator": 46001, "name": None, "ipv4": "192.0.2.46", "ipv6": None, "port": 41400, "sponsor": None, "country": "CN"},
    {"designator": 4000, "name": "Unlink", "ipv4": "192.0.2.40", "ipv6": None, "port": 41400, "sponsor": None, "country": "US"},
    {"designator": 70000, "name": "Too high", "ipv4": "192.0.2.70", "ipv6": None, "port": 41400, "sponsor": None, "country": "US"},
    {"designator": 11, "name": "No address", "ipv4": None, "ipv6": "2001:db8::2", "port": 41400, "sponsor": None, "country": "US"},
    {"designator": 12, "name": "Odd address", "ipv4": "x; y", "ipv6": None, "port": 41400}, {"designator": "13", "port": 1}, "text"]}
NXDN_IDS = "RADIO_ID,CALLSIGN,FIRST_NAME,LAST_NAME,CITY,STATE,COUNTRY\n11738,N0CALL,A,,B,C,D\n77,W9NOID,A,,B,C,D\n70000000,K1BAD,A,,B,C,D\n"


class Nxdn(Rooms):
    def setUp(self):
        super().setUp()
        self.b = self.m.NXDN
        self.b.least = 5
        self.m.NXIDS_LEAST = 2
        self.m._gh_fetch_impl = lambda url, limit, head=None: self.asked.append(url) or {self.b.url: json.dumps(NXDN_LIST).encode(), self.m.NXIDS_URL: NXDN_IDS.encode()}.get(url, ROOM_LIST)

    def ini(self, name):
        return read(os.path.join(self.m.CONFIG_DIR, name))

    def test_nxdn_turned_on_asks_for_its_programs_and_lists(self):
        self.two()
        self.installed()
        self.assertEqual((self.row("DMR2NXDN")["state"], self.about("DMR2NXDN")["count"]), ("off", 0))
        self.assertEqual(self.switch(name="DMR2NXDN"), (200, "DMR2NXDN is on. The room list is on its way. " + self.m.BRIDGE_BUILD))
        self.assertEqual((self.asked, self.m.ids_view()["said"], self.m.ids_view()["rooms"]), ([self.b.url, self.m.NXIDS_URL], "5 NXDN rooms and 2 NXDN IDs are here.", [["NXDN", 5]]))
        view = self.m.status_view()
        self.assertEqual((view["install"]["update"], view["next"]), (True, "DMR2NXDN: " + self.m.BRIDGE_BUILD))
        self.assertEqual([step["key"] for step in view["install"]["steps"]], ["radio", "tools", "host", "net", "nxdn", "nxlink", "boot"])
        with self.assertRaisesRegex(self.m.SettingsError, "DMR2NXDN: Its two programs are not built yet"):
            self.m.tune({"net": "DMR2NXDN", "tg": "22022"})
        self.assertEqual(self.calls, [])
        about = self.about("DMR2NXDN")
        self.assertEqual((about["mode"], about["count"], about["list"], about["own"]), ("NXDN", 5, "nxrooms", {"id": 11738, "listed": True, "typed": False, "name": "N0CALL", "taken": ""}))
        own = lambda **radio: self.m.nx_own(dict({"call": "K1TEST", "nxid": "", "nxend": ""}, **radio))
        self.assertEqual(own(id="3134567"), {"id": 34567, "listed": False, "typed": False, "name": "K1TEST", "taken": ""})
        self.assertEqual([own(id=did)["id"] for did in ("3165520", "3100000")], [65519, 65519])
        self.assertEqual([own(id="3134567", nxid=num, nxend="2") for num in ("500", "77")],
                         [{"id": num, "listed": False, "typed": True, "name": "K1TEST-2", "taken": who} for num, who in ((500, ""), (77, "W9NOID"))])
        self.assertIsNone(own(call="", id=""))
        self.assertEqual(self.m.ids_do({"action": "want", "name": "nxrooms"}), (200, "The list is here."))
        self.m.ids_do({"action": "remove"})
        self.assertEqual(self.m.lists_here(), ["nxrooms", "nxids"])
        self.switch(False, "DMR2NXDN")
        self.m.ids_do({"action": "remove"})
        self.assertEqual((self.m.lists_here(), self.m.ids_view()["rooms"]), ([], []))

    def test_the_nxdn_room_list(self):
        write(self.b.path, json.dumps(NXDN_LIST))
        self.assertEqual(self.m.rooms_now(self.b), {
            "22022": ("22022", "PA Parrot - Echo", "W3TEST, US", "192.0.2.22", 41400, "us"), "10200": ("10200", "NXDN North America", "Net, US", "192.0.2.10", 42400, "us"),
            "137": ("137", "W3TEST", "US", "192.0.2.37", 41400, "us"), "28600": ("28600", "NXDN TURKIYE x", "TR", "192.0.2.86", 41400, "tr"),
            "46001": ("46001", "Room 46001", "CN", "192.0.2.46", 41400, "cn")})
        find = lambda text: [row[0] for row in self.m.rooms_view(text, self.b)["rooms"]]
        self.assertEqual([find(text) for text in ("parrot", "north america", "w3test", "tr", "22022", "137", "nothing")], [["22022"], ["10200"], ["22022", "137"], ["28600"], ["22022"], ["137"], []])
        for text in ("[]", "{", '{"reflectors": 5}', '{"reflectors": {}}', "<html>"):
            self.assertEqual(self.m.json_rooms(text), {})
            self.m._gh_fetch_impl = lambda url, limit, head=None, text=text: text.encode()
            self.assertRaisesRegex(self.m.GhRejected, "not the list of NXDN rooms", self.m.rooms_get, self.b)
            self.assertRaisesRegex(self.m.GhRejected, "not the list of NXDN IDs", self.m.nxids_get)
        self.assertEqual(len(self.m.rooms_now(self.b)), 5)

    def test_picking_an_nxdn_room(self):
        self.ready(("22022", ""), ("137", "Mine"))
        self.assertEqual([fav["label"] for fav in self.m.settings_now()["favs"]], ["Room 22022", "Mine"])
        self.assertIn("Room 137 is picked.", self.m.tune({"net": "DMR2NXDN", "tg": "9000137"})[1])
        for num, words in (("138", "Room 138 is not in the room list"), ("65536", "from 1 to 65535"), ("22022#", "from 1 to 65535")):
            with self.assertRaisesRegex(self.m.SettingsError, words):
                self.m.tune({"net": "DMR2NXDN", "tg": num})
        s = self.m.settings_now()
        self.assertEqual([self.m.place(self.m.look(s), to, time.time())["tg"] for to in ("TG 9", "TG 9022022", "TG 9000000")], ["137", "22022", "4000"])
        self.assertEqual(self.m.spot(self.m.look(s), "DMR2NXDN", "10200")["name"], "NXDN North America")

    def test_the_files_nxdn_writes(self):
        self.ready(("22022", "Parrot"))
        self.m.tune({"net": "DMR2NXDN", "tg": "10200"})
        part = next(part for part in self.ini("DMRGateway.ini").split("\n\n") if "\nName=DMR2NXDN\n" in part)
        for line in ("Address=127.0.0.1", "Port=62058", "Local=62059", "TGRewrite=2,9,2,10200,1", "TGRewrite=2,9000001,2,1,999999", "TGRewrite=2,9000000,2,4000,1"):
            self.assertIn("\n" + line + "\n", part + "\n")
        gate, link = self.ini("NXDNGateway.ini"), self.ini("DMR2NXDN.ini")
        for line in ("Callsign=N0CALL", "RptProtocol=Icom", "RptPort=62060", "LocalPort=62061", "Port=62062", "HostsFile1=" + self.b.run, "RFHangTime=0", "Name=" + self.m.NXIDS_PATH):
            self.assertIn("\n" + line + "\n", gate)
        for line in ("GatewayPort=62061", "LocalPort=62060", "RptPort=62059", "LocalPort=62058", "Id=1234567", "File=" + self.m.OWN_ID_PATH, "File=" + self.m.NXIDS_PATH):
            self.assertIn("\n" + line + "\n", link)
        self.assertEqual(json.loads(read(self.b.json))["reflectors"], [{"designator": 10200, "name": "NXDN North America", "port": 42400, "ipv4": "192.0.2.10", "ipv6": None},
                                                                       {"designator": 22022, "name": "PA Parrot - Echo", "port": 41400, "ipv4": "192.0.2.22", "ipv6": None}])
        self.assertEqual([oct(os.stat(path).st_mode & 0o777) for path in (self.b.json, self.m.NXIDS_PATH, self.m.ini_path("DMR2NXDN.ini"))], ["0o644", "0o644", "0o600"])
        self.assertEqual([call for call in self.calls if self.b.units[0] in call], [("enable", *self.b.units), ("restart", *self.b.units)])
        self.assertFalse(any(self.m.YSF.units[0] in call for call in self.calls))
        self.assertFalse(os.path.exists(self.m.ini_path("YSFGateway.ini")))
        self.assertEqual([row["name"] for row in self.m.files_view()["files"]], ["DMRGateway.ini", "MMDVM-Host.ini", "NXDNGateway.ini", "DMR2NXDN.ini", "dmrgate.json"])
        self.calls.clear()
        self.m.tune({"net": "DMR2NXDN", "tg": "22022"})
        self.assertEqual(self.calls, [("restart", "dmrgateway.service")])

    def test_a_typed_nxdn_id_and_name_ending_reach_the_programs(self):
        self.ready(("22022", "Parrot"))
        self.m.tune({"net": "DMR2NXDN", "tg": "22022"})
        for body, words in (({"nxid": "0"}, "from 1 to 65519"), ({"nxid": "65520"}, "from 1 to 65519"), ({"nxid": "11738-2"}, "from 1 to 65519"), ({"nxend": "TOOBIG"}, "up to 3 letters"),
                            ({"nxend": "2\nId=1"}, "up to 3 letters"), ({"nxend": "ABC", "call": "KD8XYZ/P"}, "KD8XYZ/P-ABC is too long for an NXDN room")):
            with self.assertRaisesRegex(self.m.SettingsError, words):
                self.m.save_settings({"radio": body})
        self.calls.clear()
        self.m.save_settings({"radio": {"nxid": "04242", "nxend": "-b"}})
        self.assertIn(("restart", *self.b.units), self.calls)
        self.assertEqual([self.m.load_settings()["radio"][key] for key in ("nxid", "nxend")], ["4242", "B"])
        gate, link = self.ini("NXDNGateway.ini"), self.ini("DMR2NXDN.ini")
        self.assertIn("\nCallsign=N0CALL-B\n", gate)
        self.assertIn("\nName=%s\n" % self.m.NX_OWN_PATH, gate)
        self.assertIn("\nDefaultID=4242\n", link)
        self.assertIn("\nFile=%s\n" % self.m.NX_OWN_PATH, link)
        self.assertEqual((read(self.m.NX_OWN_PATH), oct(os.stat(self.m.NX_OWN_PATH).st_mode & 0o777)), (NXDN_IDS + "4242,N0CALL,\n", "0o644"))
        self.assertFalse(self.m.keep_rooms())
        self.m._gh_fetch_impl = lambda url, limit, head=None: (NXDN_IDS + "78,K1NEW,A,,B,C,D\n").encode()
        self.m.nxids_get()
        self.assertEqual(read(self.m.NX_OWN_PATH), NXDN_IDS + "78,K1NEW,A,,B,C,D\n4242,N0CALL,\n")
        self.assertFalse(self.m.keep_rooms())
        os.remove(self.m.NX_OWN_PATH)
        os.remove(self.m.NXIDS_PATH)
        self.assertTrue(self.m.keep_rooms())
        self.assertEqual((read(self.m.NX_OWN_PATH), self.about("DMR2NXDN")["own"]["id"]), ("4242,N0CALL,\n", 4242))
        self.m.save_settings({"radio": {"nxid": "", "nxend": ""}})
        self.assertFalse(os.path.exists(self.m.NX_OWN_PATH))
        self.assertIn("\nFile=/dev/null\n", self.ini("DMR2NXDN.ini"))
        self.assertIn("\nCallsign=N0CALL\n", self.ini("NXDNGateway.ini"))

    def test_room_changes_are_not_blamed_on_another_node(self):
        self.ready(("22022", "Parrot"))
        self.m.units_state = lambda: {name: {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True} for name in self.m.shown_units()}
        for _ in range(self.m.DROPS_TOLD + 1):
            self.say("dmrgateway.service", "DMR2NXDN, Logged into the master successfully")
            self.say("dmrgateway.service", "DMR2NXDN, Master is closing down")
        self.assertEqual(len(self.m.WATCH.drops["DMR2NXDN"]), self.m.DROPS_TOLD)
        self.assertEqual(self.row("DMR2NXDN")["text"], "The server closed the connection. Trying again.")
        self.say("dmrgateway.service", "DMR2NXDN, Logged into the master successfully")
        self.assertEqual(self.row("DMR2NXDN")["text"], "Ready, no room linked")

    def test_the_nxdn_ids_that_come_later_are_used(self):
        self.ready(("22022", "Parrot"))
        os.remove(self.m.NXIDS_PATH)
        self.assertTrue(self.m.keep_rooms())
        self.assertIn("\nFile=/dev/null\n", self.ini("DMR2NXDN.ini"))
        write(self.m.NXIDS_PATH, NXDN_IDS)
        self.say(self.b.units[0], "Linked to reflector 22022")
        self.assertFalse(self.m.keep_rooms())
        self.say(self.b.units[0], "Unlinking from reflector 22022 by N0CALL")
        self.calls.clear()
        self.assertTrue(self.m.keep_rooms())
        self.assertIn("\nFile=%s\n" % self.m.NXIDS_PATH, self.ini("DMR2NXDN.ini"))
        self.assertEqual(self.calls, [("enable", *self.b.units), ("restart", *self.b.units)])

    def test_the_nxdn_units(self):
        units = self.m.bridge_units(self.b)
        self.assertEqual(list(units), ["dmrgate-nxdn.service", "dmrgate-dmr2nxdn.service"])
        self.assertIn("\nPartOf=dmrgate-nxdn.service\n", units["dmrgate-dmr2nxdn.service"])
        self.assertIn("\nLoadCredential=nxdn_rooms.json:%s\nRuntimeDirectory=dmrgate-nxdn\nExecStartPre=/usr/bin/install -m 600 ${CREDENTIALS_DIRECTORY}/nxdn_rooms.json /run/dmrgate-nxdn/rooms.json\nExecStart=" % self.b.json, units["dmrgate-nxdn.service"])
        self.assertFalse(set(units) & set(self.m.DVS_UNITS))
        self.assertIn("After=network-online.target mosquitto.service dmrgate-dmr2ysf.service dmrgate-dmr2nxdn.service dmrgate-dmr2p25.service dmrgate-dmr2dstar.service dmrgate-dmr2m17.service\n", self.m.hotspot_units()["dmrgateway.service"])
        if shutil.which("systemd-analyze"):
            self.installed()
            self.built(self.b)
            for name in units:
                got = subprocess.run(["systemd-analyze", "verify", self.path("units", name)], capture_output=True, text=True, timeout=60)
                self.assertEqual([line for line in (got.stderr + got.stdout).splitlines() if self.path("units", name) in line], [])

    def test_the_state_of_the_nxdn_room(self):
        self.ready()
        up = {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True}
        self.m.units_state = lambda: {name: dict(up) for name in self.m.shown_units()}
        self.say("dmrgateway.service", "DMR2NXDN, Logged into the master successfully")
        self.assertEqual((self.row("DMR2NXDN")["state"], self.row("DMR2NXDN")["text"]), ("ok", "Ready, no room linked"))
        for said, state, text in (("Switched to reflector 22022 due to RF activity from N0CALL", "warn", "Calling PA Parrot - Echo"), ("Linked to reflector 22022", "ok", "Linked to PA Parrot - Echo"),
                                  ("No answer from reflector 22022", "warn", "The room does not answer. It is called again every 5 seconds."), ("Linked to reflector 22022", "ok", "Linked to PA Parrot - Echo"),
                                  ("Unlinking from reflector 22022 by N0CALL", "ok", "Ready, no room linked"), ("Unable to find reflector 4000 requested by RF activity", "ok", "Ready, no room linked"),
                                  ("Linked to reflector 10200", "ok", "Linked to NXDN North America"), ("Linked to reflector 55", "ok", "Linked to Room 55"),
                                  ("Switched to reflector 56 due to RF activity from N0CALL", "warn", "Calling Room 56"),
                                  ("Unable to find reflector 137 requested by RF activity", "warn", "Room 137 is not loaded. Pick it on the Gateway tab.")):
            self.say(self.b.units[0], said)
            self.assertEqual((self.row("DMR2NXDN")["state"], self.row("DMR2NXDN")["text"]), (state, text))
        self.say(self.b.units[0], "Switched to reflector 22022 due to RF activity from N0CALL", time.time() - 70)
        self.assertEqual((self.row("DMR2NXDN")["state"], self.row("DMR2NXDN")["text"]), ("warn", "The room does not answer. It is called again every 5 seconds."))
        self.say(self.b.units[0], "Unable to load/parse JSON file /run/x")
        self.say(self.b.units[0], "NXDNGateway-20261223 is starting")
        self.assertEqual(self.row("DMR2NXDN")["text"], "No room can be linked: NXDNGateway could not read its room list. Copy the NXDN log on the System tab.")
        self.say(self.b.units[0], "NXDNGateway-20261223 exited on receipt of SIGTERM")
        self.say(self.b.units[0], "NXDNGateway-20261223 is starting")
        self.assertEqual(self.row("DMR2NXDN")["text"], "Ready, no room linked")
        self.m.units_state = lambda: {name: dict(up, active="failed" if name == self.b.units[0] else "active") for name in self.m.shown_units()}
        self.assertEqual((self.row("DMR2NXDN")["state"], self.row("DMR2NXDN")["text"]), ("bad", "NXDNGateway is not running. Restart it on the System tab."))

    def test_an_nxdn_caller_without_a_dmr_id_shows_a_call_sign(self):
        self.ready()
        self.m.tune({"net": "DMR2NXDN", "tg": "22022"})
        self.m.units_state = lambda: {"mmdvmhost.service": {"active": "active", "found": True, "text": "Running", "tone": "ok"}}
        now = time.time()
        call = lambda src, at: self.say("mmdvmhost.service", "DMR Slot 2, received network voice header from %s to TG 9" % src, at)
        for n, (said, src, shown) in enumerate((("Received NXDN header from W9NOID to TG 22022", "22022", "W9NOID"), ("Received NXDN late entry from 34567 to TG 22022", "22022", "34567"),
                                                ("Received NXDN header from K1TEST to TG 22022", "3112345", "3112345"), ("NXDN ID of N0CALL: 11738", "22022", "22022"))):
            self.say(self.b.units[1], said, now + 20 * n)
            call(src, now + 20 * n + 0.3)
            self.assertEqual([self.m.status_view()["now"][key] for key in ("from", "place")], [shown, {"net": "DMR2NXDN", "tg": "22022", "name": "PA Parrot - Echo"}])
        self.say(self.m.YSF.units[1], "Received YSF Header: Src: W9NOID     Dst: ALL       ", now + 100)
        call("22022", now + 100.3)
        self.assertEqual(self.m.status_view()["now"]["from"], "22022")

    def test_both_bridges_are_on_together(self):
        self.ready(("52", "UK echo"), bridge=self.m.YSF)
        self.m.keep_rooms()
        self.built(self.b)
        self.calls.clear()
        self.assertEqual(self.switch(name="DMR2NXDN"), (200, "DMR2NXDN is on. The room list is on its way."))
        self.assertEqual(self.calls, [("enable", *self.b.units), ("restart", *self.b.units), ("restart", "dmrgateway.service")])
        s = self.m.settings_now()
        self.assertEqual([net["name"] for net in self.m.used_nets(s)], ["BrandMeister", "TGIF", "DMR2YSF", "DMR2NXDN"])
        self.assertEqual(self.m.shown_units()[2:6], self.m.YSF.units + self.b.units)
        self.calls.clear()
        self.m.tune({"net": "DMR2NXDN", "tg": "22022"})
        self.assertEqual(self.calls, [("enable", *self.b.units), ("restart", *self.b.units), ("restart", "dmrgateway.service")])
        rules = lambda name: [line for line in next(part for part in self.ini("DMRGateway.ini").split("\n\n") if "\nName=%s\n" % name in part).splitlines() if "Rewrite" in line]
        self.assertEqual(rules("DMR2YSF"), ["TGRewrite=1,1,2,1,16777215", "TGRewrite=2,7000001,2,1,999999", "TGRewrite=2,7000000,2,4000,1"])
        self.assertEqual(rules("DMR2NXDN"), ["TGRewrite=2,9,2,22022,1", "TGRewrite=2,9000001,2,1,999999", "TGRewrite=2,9000000,2,4000,1"])
        self.m.tune({"net": "DMR2YSF", "tg": "52"})
        self.assertEqual((rules("DMR2YSF")[0], rules("DMR2NXDN")[0]), ("TGRewrite=2,9,2,52,1", "TGRewrite=1,1,2,1,16777215"))
        self.say(self.m.YSF.units[0], "Linked to GB-CQ-UK-ECHO   ")
        self.m.save_favs({"favs": [{"num": "10200", "net": "DMR2NXDN", "label": "NA"}, {"num": "74", "net": "DMR2YSF", "label": "Spain"}]})
        self.calls.clear()
        self.assertTrue(self.m.keep_rooms())
        self.assertEqual(self.calls, [("enable", *self.b.units), ("restart", *self.b.units)])
        self.m.job_spawn = lambda action: ""
        self.m.reach_state = lambda host: {"text": host, "tone": "ok"}
        self.assertEqual([row["about"] for row in self.m.system_view()["services"]][2:6], ["Joins the YSF rooms", "Turns DMR into YSF and back", "Joins the NXDN rooms", "Turns DMR into NXDN and back"])
        self.m.journal_rows = lambda units, args: [(units[0], time.time(), "M: 2026-12-28 12:00:00.000 %s" % " ".join(units), "")]
        self.assertIn("== YSF log ==", self.m.log_view("all"))
        self.assertIn("== NXDN log ==", self.m.log_view("all"))
        self.assertIn("\nNXDN sliders: your voice as it comes%s\n" % HELPED, self.m.log_view("all"))
        self.m.bridge_level(self.m.NXDN, 9)
        text = self.m.log_view("modes")
        self.assertRegex(text, r"^DMR_1701_Gateway .* minutes\nYSF sliders: your voice as it comes%s\nNXDN sliders: your voice \+9 dB%s\n\n== YSF log ==\n.*\n\n== NXDN log ==\n.*$" % (HELPED, HELPED))
        self.assertNotIn("Radio log", text)
        self.assertIn("dmrgate-nxdn.service dmrgate-dmr2nxdn.service", self.m.log_view("nxdn"))
        self.calls.clear()
        self.assertEqual(self.switch(False), (200, "DMR2YSF is off."))
        self.assertEqual(self.calls, [("disable", "--now", *self.m.YSF.units), ("restart", "dmrgateway.service")])
        self.assertTrue(os.path.exists(self.m.ini_path("DMR2NXDN.ini")) and os.path.exists(self.m.OWN_ID_PATH))
        self.assertEqual(self.m.service_action("dmrgate-ysf.service", "start"), (409, "Turn DMR2YSF on first, on the Edit tab."))
        self.assertEqual(self.m.service_action("dmrgate-nxdn.service", "restart"), (200, "Restarting."))

    def full(self, *more):
        self.fill()
        self.net("TGIF", password="word", prefix=5)
        for n, prefix in enumerate((1, 2, 3, 4, 6, 8, *more)):
            self.net("Net %d" % n, password="word", prefix=prefix)
        raw = json.loads(read(self.m.CONF_PATH))
        raw["nets"] = [net for net in raw["nets"] if net["name"] != "DMR2NXDN"]
        return raw

    def test_a_network_on_its_prefix_moves_when_it_is_turned_on(self):
        raw = self.full()
        raw["nets"] = [net for net in raw["nets"] if net["name"] != "Net 0"]
        next(net for net in raw["nets"] if net["name"] == "Net 5")["prefix"] = 9
        prefix = lambda: {net["name"]: net["prefix"] for net in self.m.settings_now()["nets"]}["Net 5"]
        write(self.m.CONF_PATH, json.dumps(raw))
        self.m._SETTINGS["now"] = None
        view = self.m.settings_view()
        self.assertEqual((prefix(), view["prefix"], view["kept"], view["lent"]), (9, 8, [(5, "TGIF"), (7, "DMR2YSF")], [(9, "DMR2NXDN"), (1, "DMR2P25"), (2, "DMR2DSTAR"), (15, "DMR2M17")]))
        self.assertIn("DMR2NXDN is on. Net 5 was moved to prefix 8, so dial that first on the handheld now.", self.switch(name="DMR2NXDN")[1])
        view = self.m.settings_view()
        self.assertEqual((prefix(), view["prefix"], view["kept"], view["lent"]), (8, 10, [(5, "TGIF"), (7, "DMR2YSF"), (9, "DMR2NXDN")], [(1, "DMR2P25"), (2, "DMR2DSTAR"), (15, "DMR2M17")]))
        self.assertIn("Net 5 was moved to prefix 8: prefix 9 is kept for DMR2NXDN", self.m.log_view("page"))
        self.switch(False, "DMR2NXDN")
        self.assertEqual(prefix(), 8)
        raw["nets"].append(self.m.bridge_net(self.b, True))
        write(self.m.CONF_PATH, json.dumps(raw))
        self.assertEqual(self.m.find_net(self.m.load_settings()["nets"], "Net 5")["prefix"], 8)

    def test_with_every_prefix_in_use_no_network_is_lost(self):
        raw = self.full(10, 11, 12, 13, 14, 15)
        raw["nets"].insert(2, {"name": "Last", "address": "last.example:62031", "password": "word", "prefix": 9})
        raw["favs"] = [{"num": "77", "net": "Last", "label": "Mine"}]
        write(self.m.CONF_PATH, json.dumps(raw))
        self.m._SETTINGS["now"] = None
        s = self.m.settings_now()
        self.assertEqual(({net["name"]: net["prefix"] for net in s["nets"]}["Last"], s["favs"][0]["net"], self.m.bridge_row(s, self.b)["on"]), (9, "Last", False))
        self.assertIn("Name=Last", self.m.gateway_ini(s))
        with self.assertRaisesRegex(self.m.SettingsError, "DMR2NXDN stays off: Last uses its prefix, 9, and no other prefix is free. Remove a network first."):
            self.switch(name="DMR2NXDN")
        self.net("Last", password="other", address="last.example:62031")
        self.assertEqual((self.m.find_net(self.m.settings_now()["nets"], "Last")["prefix"], self.m.find_net(self.m.load_settings()["nets"], "Last")["password"]), (9, "other"))
        raw["nets"].append(self.m.bridge_net(self.b, True))
        write(self.m.CONF_PATH, json.dumps(raw))
        self.assertFalse(self.m.bridge_row(self.m.load_settings(), self.b)["on"])
        self.net("Net 0", "remove")
        self.m._SETTINGS["now"] = self.m.load_settings()
        self.assertIn("Last was moved to prefix 1", self.switch(name="DMR2NXDN")[1])
        self.assertEqual(self.m.find_net(self.m.settings_now()["nets"], "Last")["prefix"], 1)
        with self.assertRaisesRegex(self.m.SettingsError, "DMR2P25 stays off: Last uses its prefix, 1, and no other prefix is free. Remove a network first."):
            self.switch(name="DMR2P25")


P25_LIST = {"reflectors": [
    {"designator": 22022, "name": "US-PA Parrot", "ipv4": "192.0.2.22", "ipv6": None, "port": 41000, "sponsor": "W3TEST", "country": "US"},
    {"designator": 9050, "name": "W2ECR - East Coast Reflector", "ipv4": "192.0.2.50", "ipv6": None, "port": 41001, "sponsor": None, "country": "US"},
    {"designator": 70000, "name": "Too high", "ipv4": "192.0.2.70", "ipv6": None, "port": 41000, "sponsor": None, "country": "US"}]}


class P25(Rooms):
    def setUp(self):
        super().setUp()
        self.b = self.m.P25
        self.b.least = 2
        self.m._gh_fetch_impl = lambda url, limit, head=None: self.asked.append(url) or json.dumps(P25_LIST).encode()

    def ini(self, name):
        return ini(read(os.path.join(self.m.CONFIG_DIR, name)))

    def on(self):
        self.two()
        self.installed()
        self.built(self.b)
        self.assertEqual(self.switch(name="DMR2P25"), (200, "DMR2P25 is on. The room list is on its way."))
        self.calls.clear()

    def test_turned_on_it_asks_for_its_programs_and_the_rooms(self):
        self.two()
        self.installed()
        self.assertEqual((self.row("DMR2P25")["state"], self.about("DMR2P25")["count"]), ("off", 0))
        self.assertEqual(self.switch(name="DMR2P25"), (200, "DMR2P25 is on. The room list is on its way. " + self.m.BRIDGE_BUILD))
        self.assertEqual((self.asked, self.m.ids_view()["said"], self.m.ids_view()["rooms"]), ([self.b.url], "2 P25 rooms are here.", [["P25", 2]]))
        self.assertEqual([step["key"] for step in self.m.status_view()["install"]["steps"]], ["radio", "tools", "host", "net", "p25", "p25link", "boot"])
        about = self.about("DMR2P25")
        self.assertEqual((about["mode"], about["count"], about["list"], about["own"], about["level"]), ("P25", 2, "p25rooms", None, 0))
        self.assertEqual([self.about(name)["level"] for name in ("DMR2YSF", "DMR2NXDN")], [0, 0])

    def test_picking_a_room_and_the_files(self):
        self.on()
        for num in ("65536", "70000", "1065536"):
            with self.assertRaisesRegex(self.m.SettingsError, "A P25 room has a number from 1 to 65535"):
                self.m.tune({"net": "DMR2P25", "tg": num})
        self.m.save_favs({"favs": [{"num": "1009050", "net": "DMR2P25", "label": "W2ECR - East Coast Reflector"}]})
        self.assertIn("Room 22022 is picked.", self.m.tune({"net": "DMR2P25", "tg": "1022022"})[1])
        s = self.m.settings_now()
        self.assertEqual((self.m.spot(self.m.look(s), "DMR2P25", "9050")["name"], self.m.place(self.m.look(s), "TG 1009050", time.time())), ("W2ECR - East Coast Reflector", {"net": "DMR2P25", "tg": "9050", "name": "W2ECR - East Coast Reflector"}))
        part = next(part for part in read(self.m.ini_path("DMRGateway.ini")).split("\n\n") if "\nName=DMR2P25\n" in part)
        self.assertEqual([line for line in part.splitlines() if "Rewrite" in line], ["TGRewrite=2,9,2,22022,1", "TGRewrite=2,1000001,2,1,65535", "TGRewrite=2,1000000,2,4000,1"])
        gate, link = self.ini("P25Gateway.ini"), self.ini("DMR2P25.ini")
        self.assertEqual((gate["General"]["RptPort"], gate["General"]["LocalPort"], gate["Network"]["HostsFile1"], gate["Id Lookup"]["Name"], gate["MQTT"]["Name"]), ("62065", "62066", "/run/dmrgate-p25/rooms.json", self.m.OWN_ID_PATH, "p25-gateway"))
        self.assertEqual((link["P25 Network"]["LocalPort"], link["P25 Network"]["DstPort"], link["DMR Network"]["LocalPort"], link["DMR Network"]["RptPort"], link["DMR Network"]["Id"]), ("62065", "62066", "62063", "62064", "1234567"))
        self.assertNotIn("VoiceLevel", link["DMR Network"])
        self.assertEqual([row["designator"] for row in json.loads(read(self.b.json))["reflectors"]], [9050, 22022])
        self.assertEqual([row["name"] for row in self.m.files_view()["files"]], ["DMRGateway.ini", "MMDVM-Host.ini", "P25Gateway.ini", "DMR2P25.ini", "dmrgate.json"])

    def test_the_units(self):
        units = self.m.bridge_units(self.b)
        self.assertEqual(list(units), ["dmrgate-p25.service", "dmrgate-dmr2p25.service"])
        self.assertIn("\nLoadCredential=p25_rooms.json:%s\nRuntimeDirectory=dmrgate-p25\n" % self.b.json, units["dmrgate-p25.service"])
        self.assertIn("\nPartOf=dmrgate-p25.service\n", units["dmrgate-dmr2p25.service"])
        self.assertFalse(set(units) & set(self.m.DVS_UNITS))

    def test_the_state_of_the_room(self):
        self.on()
        self.m.tune({"net": "DMR2P25", "tg": "9050"})
        up = {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True}
        self.m.units_state = lambda: {name: dict(up) for name in self.m.shown_units()}
        self.say("dmrgateway.service", "DMR2P25, Logged into the master successfully")
        for said, state, text in (("Switched to reflector 9050 due to RF activity from N0CALL", "warn", "Calling W2ECR - East Coast Reflector"), ("Linked to reflector 9050", "ok", "Linked to W2ECR - East Coast Reflector"),
                                  ("No answer from reflector 9050", "warn", "The room does not answer. It is called again every 5 seconds."), ("Unlinking from reflector 9050 by N0CALL", "ok", "Ready, no room linked")):
            self.say(self.b.units[0], said)
            self.assertEqual((self.row("DMR2P25")["state"], self.row("DMR2P25")["text"]), (state, text))
        self.say(self.b.units[0], "Unable to load/parse file /run/dmrgate-p25/rooms.json")
        self.assertEqual(self.row("DMR2P25")["text"], "No room can be linked: P25Gateway could not read its room list. Copy the P25 log on the System tab.")

    def test_the_help_for_your_voice(self):
        self.on()
        change = lambda raw, name="DMR2P25": self.m.save_net({"action": "save", "was": name, "net": {"help": raw}})
        part = lambda name: self.ini(name)["DMR Network"]
        self.assertEqual(self.about("DMR2P25")["help"], HELPS_ON)
        self.assertEqual(self.m.ini_text("DMRGateway.ini", self.m.load_settings(), None).count("\nVoiceHelp="), sum(net["on"] and not self.m.bridge_of(net) and bool(net["password"]) for net in self.m.load_settings()["nets"]))
        self.assertEqual(change({"pauses": False}), (200, "Quieter pauses is off. Wait 15 seconds before you talk."))
        self.assertEqual((part("DMR2P25.ini")["VoiceHelp"], self.calls), ("5", [("try-restart", "dmrgate-dmr2p25.service")]))
        self.assertEqual(change({"auto": False, "peaks": False})[0], 200)
        self.assertNotIn("VoiceHelp", part("DMR2P25.ini"))
        self.assertEqual(self.about("DMR2P25")["help"], {"auto": False, "pauses": False, "peaks": False})
        self.assertEqual(self.about("DMR2NXDN")["help"], HELPS_ON)
        self.assertEqual(change({"auto": True})[1], "Automatic level is on. Wait 15 seconds before you talk.")
        self.assertEqual(part("DMR2P25.ini")["VoiceHelp"], "1")
        for bad in (None, [], {"auto": 1}, {"peaks": "no"}):
            with self.assertRaises(self.m.SettingsError):
                change(bad)
        raw = json.loads(read(self.m.CONF_PATH))
        raw["helps"] = {"DMR2NXDN": {"auto": False}, "DMR2P25": 7}
        write(self.m.CONF_PATH, json.dumps(raw))
        self.assertEqual({name: self.m.help_sum(helps) for name, helps in self.m.load_settings()["helps"].items()}, {"DMR2YSF": 7, "DMR2NXDN": 6, "DMR2P25": 7, "DMR2DSTAR": 7, "DMR2M17": 7})
        self.m.old_programs = lambda job: ["DMR2P25"]
        self.assertEqual(change({"auto": False})[1], "Saved. It works once DMR2P25 is built again: press Update on the Install card, on the Edit tab.")

    def test_a_louder_voice(self):
        self.on()
        level = lambda value, name="DMR2P25": self.m.save_net({"action": "save", "was": name, "net": {"level": value}})
        self.assertEqual(level(6), (200, "Your voice goes to the P25 rooms 6 dB louder. Wait 15 seconds before you talk."))
        self.assertEqual((self.ini("DMR2P25.ini")["DMR Network"]["VoiceLevel"], self.calls), ("6", [("try-restart", "dmrgate-dmr2p25.service")]))
        self.assertEqual((self.m.load_settings()["levels"], self.about("DMR2P25")["level"]), ({"DMR2YSF": 0, "DMR2NXDN": 0, "DMR2P25": 6, "DMR2DSTAR": 0, "DMR2M17": 0}, 6))
        self.assertEqual(level(0), (200, "Your voice goes to the P25 rooms as it comes. Wait 15 seconds before you talk."))
        self.assertNotIn("VoiceLevel", self.ini("DMR2P25.ini")["DMR Network"])
        old = self.m.old_programs
        self.m.old_programs = lambda job: ["DMR2P25"]
        self.assertEqual(level(3), (200, "Saved. It works once DMR2P25 is built again: press Update on the Install card, on the Edit tab."))
        self.m.old_programs = old
        for bad in (1, 12, True, "loud", None, -3):
            with self.assertRaises(self.m.SettingsError):
                level(bad)
        self.calls.clear()
        self.assertEqual((level(3, "DMR2YSF"), self.calls), ((200, "Your voice goes to the YSF rooms 3 dB louder."), []))
        self.assertIn("\nVoiceLevel=3\n", self.m.ini_text("DMR2YSF.ini", self.m.load_settings(), None))
        self.assertEqual((level(9, "DMR2NXDN"), self.calls), ((200, "Your voice goes to the NXDN rooms 9 dB louder."), []))
        raw = json.loads(read(self.m.CONF_PATH))
        raw["levels"] = {"DMR2NXDN": 9, "DMR2P25": 7, "Other": 3}
        write(self.m.CONF_PATH, json.dumps(raw))
        self.assertEqual(self.m.load_settings()["levels"], {"DMR2YSF": 0, "DMR2NXDN": 9, "DMR2P25": 0, "DMR2DSTAR": 0, "DMR2M17": 0})
        self.assertIn("\nVoiceLevel=9\n", self.m.ini_text("DMR2NXDN.ini", self.m.load_settings(), None))
        self.m._systemctl = lambda *args, timeout=0: done(1, err="no such unit")
        self.assertEqual(level(3)[0], 500)


REPORT_JS = r"""
const fs = require("fs"), input = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } }), out = { errors: [], wide: {} };
  page.setDefaultTimeout(9000);
  page.on("pageerror", (e) => out.errors.push(String(e)));
  const names = ["Firmware build", "Battery", "Hotspot last ended", "Radio last started", "Last crash", "Radio report"];
  const read = () => page.evaluate((names) => [[...document.querySelectorAll("#facts > div")].map((d) => [d.querySelector("dt").textContent, d.querySelector("dd").textContent, d.querySelector("dd").className]).filter((x) => names.includes(x[0])), document.querySelector("#dmhint").textContent], names);
  await page.goto(input.url);
  await page.waitForSelector("#favs .fav");
  await page.click("#tab-edit");
  await page.click("[data-fold=dmbody]");
  await page.waitForFunction(() => document.querySelectorAll("#facts > div").length > 3);
  out.none = await read();
  fs.writeFileSync(input.path, input.full);
  await page.waitForFunction(() => /Battery/.test(document.querySelector("#facts").textContent));
  out.full = await read();
  await page.evaluate(() => Object.defineProperty(navigator, "clipboard", { value: { writeText: async (text) => { window.copied = text; } } }));
  await page.click("#dmcopy");
  await page.waitForFunction(() => window.copied);
  out.copied = await page.evaluate(() => window.copied);
  for (const w of [1280, 390, 320]) {
    await page.setViewportSize({ width: w, height: 900 });
    out.wide[w] = await page.evaluate(() => Math.max(document.documentElement.scrollWidth - innerWidth, document.querySelector("#facts").scrollWidth - document.querySelector("#facts").clientWidth));
    if (input.shots) await (await page.$("section:has(#dmhead)")).screenshot({ path: input.shots + "/report" + w + ".png" });
  }
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
"""


NOTES_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], under: {}, seen: {}, after: {}, other: {} };
  const app = "Mozilla/5.0 (Linux; Android 15) GatewayApp/0.1.0";
  const sizes = [[1280, 900], [1280, 640], [390, 844], [320, 300], [390, 844, app], [360, 640, app], [844, 390, app]];
  const one = async ([width, height, userAgent]) => {
    const name = width + "x" + height + (userAgent ? " app" : "");
    const page = await (await browser.newContext({ viewport: { width, height }, ...(userAgent ? { userAgent } : {}) })).newPage();
    page.setDefaultTimeout(9000);
    page.on("pageerror", (e) => out.errors.push(name + ": " + e));
    let words = "The first notice.", down = false;
    await page.route("**/api/status", async (r) => {
      if (down) return r.fulfill({ status: 500, json: { ok: false, message: "The gateway did not answer." } });
      const d = await (await r.fetch()).json();
      d.next = words; d.onpath = false; d.tune.dial = { net: "TGIF", tg: "31665", name: "" }; d.tune.keyed = { on: "TG 5031665", at: d.time }; d.tune.silent = false;
      return r.fulfill({ json: d });
    });
    await page.goto(input.url);
    await page.waitForSelector("#notes #next:not([hidden])");
    await page.waitForSelector("#notes #pend:not([hidden])");
    const top = () => page.evaluate(() => document.querySelector("#favs").getBoundingClientRect().top + (document.scrollingElement.scrollTop || document.querySelector("#p-gateway").scrollTop));
    const where = () => page.evaluate(() => {
      const list = document.querySelector("#favs").closest(".card").getBoundingClientRect(), notes = [...document.querySelectorAll("#notes .note:not([hidden])")];
      return [notes.map((n) => n.firstElementChild.id), notes.every((n) => n.getBoundingClientRect().top >= list.bottom || !document.documentElement.classList.contains("phone") && (Math.abs(n.parentNode.getBoundingClientRect().bottom - innerHeight + 10) < 2 || innerHeight < 400 && Math.abs(n.parentNode.getBoundingClientRect().top - document.querySelector("#picks").getBoundingClientRect().top) < 1)), notes.every((n) => { const b = n.querySelector("button").getBoundingClientRect(), r = n.getBoundingClientRect(); return b.width > 20 && b.right <= r.right && b.left >= r.left && n.scrollWidth <= n.clientWidth; }), document.documentElement.scrollWidth - innerWidth];
    });
    const first = await top();
    await page.click("#tform button[type=submit]");
    await page.waitForSelector("#notes #toast:not([hidden])");
    await page.waitForTimeout(100);
    out.under[name] = await where();
    out.seen[name] = await page.evaluate(() => { const r = document.querySelector("#toastnote").getBoundingClientRect(), nav = document.querySelector("nav").getBoundingClientRect(), end = nav.top > 100 && document.documentElement.classList.contains("phone") ? nav.top : innerHeight; return r.top >= 0 && r.bottom <= end + 1; });
    const same = Math.abs(await top() - first) < 1;
    if (input.shots) await page.screenshot({ path: input.shots + "/notes-" + name.replace(" ", "-") + ".png" });
    await page.click("#toastnote button");
    await page.click("#nextnote #next");
    const asked = page.waitForResponse("**/api/status"); await asked; await page.waitForResponse("**/api/status"); await page.waitForTimeout(150);
    const left = (await where())[0];
    await page.focus("#pendnote button");
    await page.keyboard.press("Enter");
    const none = [await page.isHidden("#notes"), await page.evaluate(() => document.activeElement.id)];
    words = "Another notice.";
    await page.waitForSelector("#notes #next:not([hidden])");
    const again = await page.textContent("#next");
    await page.click("#nextnote button");
    down = true;
    await page.waitForFunction(() => /Trying again/.test(document.querySelector("#next").textContent) && !document.querySelector("#nextnote").hidden);
    await page.click("#nextnote button");
    down = false;
    await page.waitForFunction(() => document.querySelector("#next").textContent === "Another notice.");
    out.after[name] = [same, left, none, again, (await where())[0]];
    await page.click("#tab-edit");
    await page.waitForSelector("#next:not([hidden])");
    out.other[name] = await page.evaluate(() => { const n = document.querySelector("#nextnote"), nav = document.querySelector("nav"); return [n.nextElementSibling === nav, getComputedStyle(n.querySelector("button")).display, !!document.querySelector("#notes #toast")]; });
    await page.click("#tab-gateway");
    await page.waitForResponse("**/api/status"); await page.waitForTimeout(150);
    out.after[name].push((await where())[0]);
    await page.context().close();
  };
  await Promise.all([1, 2, 3].map(async () => { while (sizes.length) await one(sizes.shift()); }));
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


JOIN_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], wide: {} };
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.setDefaultTimeout(9000);
  page.on("pageerror", (e) => out.errors.push(String(e)));
  let hold = false, old = null;
  await page.route("**/api/status", async (r) => { if (!hold || !old) old = await (await r.fetch()).json(); await r.fulfill({ json: old }); });
  await page.goto(input.url);
  await page.waitForSelector("#favs .fav");
  const cards = () => page.$$eval("#nets [id^=eds-TGS-]:not([id$=-name])", (x) => x.filter((n) => /TGIF/.test(n.id)).map((n) => [n.id.slice(8), n.querySelectorAll(".slot").length, n.querySelectorAll(".slot:not(.blank)").length]));
  const pick = () => page.evaluate(() => [document.querySelector("#tnet").value, [...document.querySelector("#tnet").options].map((o) => o.value).filter((v) => /TGIF/.test(v)), document.querySelectorAll("#favs .fav:not(.blank)").length]);
  out.before = [await cards(), await pick()];
  await page.click("#tab-edit");
  await page.click("[data-fold=eds-TGS-TGIF]");
  await page.click("[data-fold='eds-TGS-TGIF 2']");
  await page.click("[data-net='TGIF 2']");
  out.open = await page.isVisible("#nform");
  await page.click("[data-fold=cpbody]");
  hold = true;
  await page.setInputFiles("#ffin", { name: "nodetalker_favorites.conf", mimeType: "text/plain", buffer: Buffer.from(input.text) });
  await page.waitForFunction(() => !document.getElementById("eds-TGS-TGIF 2"));
  out.after = [await cards(), await page.isVisible("#nform"), await page.isDisabled("#esave")];
  out.said = await page.$$eval(".toast, #toast", (x) => x.map((n) => n.textContent).join(" "));
  out.rows = await page.$$eval("#eds-TGS-TGIF .slot", (x) => x.map((n) => n.querySelector("span").textContent + " " + n.querySelector("input.n").value + " " + n.querySelector("input.t").value));
  if (input.shots) await page.screenshot({ path: input.shots + "/join-edit.png", fullPage: true });
  for (const width of [1280, 390, 320]) { await page.setViewportSize({ width, height: 800 }); out.wide[width] = await page.evaluate(() => Math.max(0, document.documentElement.scrollWidth - innerWidth)); }
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.click("#tab-gateway");
  hold = false;
  await page.waitForSelector("#favs .fav[aria-pressed=true]");
  out.shown = await pick();
  out.tuned = await page.$eval("#favs .fav[aria-pressed=true]", (n) => n.textContent);
  if (input.shots) await page.screenshot({ path: input.shots + "/join-gateway.png" });
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


FAVS_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], rows: {}, titles: {}, looks: {}, menu: {}, sizes: {}, cut: [] };
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.setDefaultTimeout(9000);
  page.on("pageerror", (e) => out.errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
  let on = null, talk = false;
  await page.route("**/api/status", async (r) => {
    const got = await r.fetch(), d = await got.json();
    if (on) { d.tune.net = on; d.tune.tg = input.nets[on]; delete d.tune.dial; d.now = talk ? { way: "out", from: "W4QSO", at: d.time, to: "TG 9", place: { net: on, tg: input.nets[on], name: "" } } : null; }
    await r.fulfill({ json: d });
  });
  await page.route("**/api/rooms?*", (r) => r.fulfill({ json: { ok: true, total: 2, found: 2, rooms: [["74", "ES-PARROT-QB", "Parrot"], ["99999", "DE-Parrot", ""]] } }));
  await page.goto(input.url);
  await page.waitForSelector("#favs .fav");
  const look = () => page.$eval("#favs .fav[aria-pressed=true]", (n) => { const s = getComputedStyle(n), dot = n.querySelector(".dot.ok"); return [n.firstChild.textContent, s.backgroundColor, s.borderLeft, getComputedStyle(n.querySelector("b")).color, getComputedStyle(dot).boxShadow.split("rgb").length - 1]; });
  const pick = async (net) => { await page.selectOption("#tnet", net); await page.waitForFunction((x) => document.querySelector("#tnet").value === x, net); };
  for (const net of Object.keys(input.nets)) {
    on = net;
    await pick(net);
    await page.waitForSelector("#favs .fav:nth-child(2)[aria-pressed=true]");
    out.rows[net] = await page.$$eval("#favs .fav:not(.blank)", (x) => x.map((n) => n.textContent));
    out.titles[net] = await page.$$eval("#favs .fav:not(.blank)", (x) => x.map((n) => n.title));
    out.looks[net] = await look();
    out.menu[net] = await page.$eval("#tnet", (n) => [getComputedStyle(n).color, getComputedStyle(n.selectedOptions[0]).color, getComputedStyle(n.selectedOptions[0]).backgroundColor]);
    if (input.shots) await (await page.$("#picks")).screenshot({ path: input.shots + "/favs-" + net + ".png" });
  }
  for (const net of ["TGIF", "DMR2NXDN", "DMR2P25"]) delete out.titles[net];
  talk = true;
  await page.waitForSelector("#favs .fav.live[aria-pressed=true]");
  out.talking = await look();
  if (input.shots) await (await page.$("#picks")).screenshot({ path: input.shots + "/favs-talking.png" });
  talk = false;
  for (const [width, height] of [[320, 568], [390, 844], [768, 900], [1280, 900]]) {
    await page.setViewportSize({ width, height });
    for (const net of Object.keys(input.nets)) {
      await pick(net);
      out.sizes[width + " " + net] = await page.evaluate(() => {
        const rows = [...document.querySelectorAll("#favs .fav")], real = rows.filter((n) => !n.classList.contains("blank")), high = new Set(rows.map((n) => Math.round(n.getBoundingClientRect().height))), dots = new Set(real.map((n) => Math.round(n.querySelector(".dot").getBoundingClientRect().left)));
        const lines = real.filter((n) => [...n.children].some((x) => x.getBoundingClientRect().height > 28)).length, wide = real.filter((n) => n.firstChild.scrollWidth > n.firstChild.clientWidth).length;
        return [Math.max(0, document.documentElement.scrollWidth - innerWidth), high.size, dots.size, lines, wide];
      });
      if (net === "BrandMeister") out.cut.push(await page.$eval("#favs .fav:nth-child(5) b", (n) => { const r = n.getBoundingClientRect(), box = document.querySelector("#favs").getBoundingClientRect(); return r.right <= box.right && getComputedStyle(n).textOverflow === "ellipsis" && (innerWidth > 390 || n.scrollWidth > n.clientWidth); }));
      if (input.shots && width === 390) await (await page.$("#picks")).screenshot({ path: input.shots + "/favs-phone-" + net + ".png" });
    }
  }
  await page.click("#tab-edit");
  await page.click("[data-fold=eds-TGS-DMR2YSF]");
  await page.fill("#rq-YSF", "parrot").catch(() => {});
  await page.waitForSelector("#eds-TGS-DMR2YSF button.fav");
  out.names = await page.$$eval("#tnet option", (x) => x.map((n) => n.value + " " + getComputedStyle(n).color));
  out.search = await page.$$eval("#eds-TGS-DMR2YSF button.fav", (x) => x.map((n) => n.firstChild.textContent));
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


M17_JS = r"""
const input = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
const Q = "#rq-M17", L = "#eds-TGS-DMR2M17 .rlist button";
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({ skip: "no playwright" })); process.exit(0); }
(async () => {
  let browser;
  try { browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] }); } catch (e) { console.log(JSON.stringify({ skip: "no browser" })); return; }
  const out = { errors: [], sizes: {} };
  const open = async (width, height, app) => {
    const page = await (await browser.newContext({ viewport: { width, height }, userAgent: "Mozilla/5.0 (Linux; Android 15)" + (app ? " GatewayApp/0.1.0" : "") })).newPage();
    page.setDefaultTimeout(9000);
    page.on("pageerror", (e) => out.errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
    await page.goto(input.url);
    await page.waitForSelector("#favs > *");
    return page;
  };
  const wide = (page) => page.evaluate(() => [document.documentElement.scrollWidth - innerWidth, [...document.querySelectorAll("#eds-TGS-DMR2M17 *, #favs *, #path *, #tform *, #calls *")].filter((n) => { const b = n.getBoundingClientRect(); return b.width && (b.left < 0 || b.right > innerWidth + 0.5); }).length, [...document.querySelectorAll("#eds-TGS-DMR2M17 .slot .t, #tnum")].filter((n) => n.offsetWidth && n.scrollWidth > n.clientWidth).length + [...document.querySelectorAll("#eds-TGS-DMR2M17 .slot")].filter((n) => n.offsetParent && (n.scrollWidth > n.clientWidth + 1 || n.querySelector(".n").offsetWidth < 110)).length]);
  const page = await open(1280, 900, false);
  const card = page.locator("#nets .card", { has: page.locator("#eds-TGS-DMR2M17") });
  const said = (text) => page.waitForFunction((x) => { const n = document.querySelector("#toast"); return !n.hidden && n.textContent.includes(x); }, text).then(() => page.textContent("#toast"));
  const note = (text) => page.waitForFunction((x) => document.querySelector("#rq-M17-note").textContent.includes(x), text).then(() => page.textContent("#rq-M17-note"));
  const field = (n, what) => `[aria-label='DMR2M17 favorite ${n}, ${what}']`;
  await page.click("#tab-edit");
  await card.getByRole("button", { name: "Turn on" }).click();
  out.on = await said("DMR2M17 is on.");
  out.empty = await note("4 reflectors.");
  out.hint = await card.locator(".hint.under").textContent();
  await page.fill(Q, "usa");
  out.notes = [await note("1 reflector.")];
  out.found = await page.$$eval(L, (x) => x.map((n) => n.textContent));
  await page.click(L);
  out.pick = [await said("Pick the module"), await page.evaluate(() => [document.activeElement.getAttribute("aria-label"), document.activeElement.className]), await page.$$eval(`[aria-label='DMR2M17 favorite 1, module'] option`, (x) => [x.length, x[0].textContent, x[1].textContent, x[26].textContent])];
  await page.click("[data-save=DMR2M17]");
  out.unpicked = await said("Pick the module of M17-USA.");
  await page.selectOption(field(1, "module"), "C");
  out.added = [await page.inputValue(field(1, "name")), await page.inputValue(field(1, "reflector")), await page.getAttribute(field(1, "module"), "class")];
  await page.fill(Q, "m17 c");
  out.notes.push(await note("Press one to add it."));
  await page.click(L);
  out.added.push(await said("M17-M17 C is in the list"), await page.evaluate(() => document.activeElement.dataset.save), await page.inputValue(field(2, "reflector")), await page.inputValue(field(2, "module")));
  await page.fill(Q, "m17-usa c");
  await page.waitForFunction((x) => { const n = document.querySelector(x); return n && n.textContent.includes("USA C"); }, L);
  await page.click(L);
  out.twice = await said("already");
  await page.fill(Q, "echo");
  await page.waitForFunction((x) => { const n = document.querySelector(x); return n && n.textContent.includes("ECHO"); }, L);
  out.notes.push(await note("add it"));
  await page.click(L);
  out.echo = await said("ECHO is in the list");
  await page.fill(field(4, "name"), "Typed");
  await page.fill(field(4, "reflector"), "par b!");
  await page.click("[data-save=DMR2M17]");
  await said("Saved");
  await page.fill(field(9, "name"), "Widest");
  await page.fill(field(9, "reflector"), "www");
  await page.selectOption(field(9, "module"), "W");
  await page.click("[data-save=DMR2M17]");
  await said("M17-WWW W");
  out.rows = await page.$$eval("#eds-TGS-DMR2M17 .slot .t", (x) => x.slice(0, 5).map((n) => n.value + "/" + n.nextSibling.value + (n.nextSibling.disabled ? "-" : "")));
  out.clean = await page.evaluate(() => document.querySelector("#savebar").className);
  await page.fill(field(6, "name"), "Handheld number");
  await page.fill(field(6, "reflector"), "15440485");
  await page.click("[data-save=DMR2M17]");
  out.number = await said("15440485 is its number");
  out.row5 = [await page.inputValue(field(6, "reflector")), await page.inputValue(field(6, "module"))];
  await page.fill(field(7, "name"), "Wrong");
  await page.fill(field(7, "reflector"), "US");
  await page.click("[data-save=DMR2M17]");
  out.wrong = await said("An M17 room");
  await page.click("#ereload");
  await page.click("#askyes");
  await page.waitForFunction((x) => document.querySelector(x).value === "", field(7, "name"));
  for (const [width, height] of [[320, 480], [390, 844], [768, 900], [1050, 800], [1060, 800], [1280, 900]]) { await page.setViewportSize({ width, height }); out.sizes["edit" + width] = await wide(page); }
  await page.click("#tab-gateway");
  await page.selectOption("#tnet", "TGIF");
  await page.fill("#tnum", "31665");
  await page.selectOption("#tnet", "DMR2M17");
  out.hold = [await page.getAttribute("#tnum", "placeholder"), await page.getAttribute("#tnum", "inputmode"), await page.getAttribute("#tnum", "aria-label")];
  out.favs = await page.$$eval("#favs .fav:not(.blank)", (x) => x.map((n) => n.textContent));
  await page.click("#favs .fav:nth-child(1)");
  out.tuned = await said("Keyed up");
  await page.waitForSelector("#favs .fav:nth-child(1)[aria-pressed=true]");
  out.path = await page.textContent("#path");
  await page.fill("#tnum", "usa d");
  out.typed = await page.inputValue("#tnum");
  await page.press("#tnum", "Tab");
  out.split = [await page.inputValue("#tnum"), await page.inputValue("#tmod")];
  await page.fill("#tnum", "par");
  await page.selectOption("#tmod", "");
  await page.click("#tgo");
  out.nomod = await said("Pick the module of PAR.");
  await page.fill("#tnum", "usa");
  await page.selectOption("#tmod", "D");
  await page.click("#tgo");
  await page.waitForFunction(() => document.querySelector("#toast").textContent.includes("M17-USA D"));
  out.tuned2 = await said("Keyed up");
  await page.waitForFunction(() => document.querySelector("#path").textContent.includes("M17-USA D"));
  out.path2 = await page.textContent("#path");
  await page.fill("#tnum", "zzz");
  await page.selectOption("#tmod", "A");
  await page.press("#tnum", "Enter");
  out.refused = await said("not in the room list");
  await page.selectOption("#tnet", "TGIF");
  out.back = [await page.inputValue("#tnum"), await page.getAttribute("#tnum", "placeholder"), await page.getAttribute("#tnum", "inputmode"), await page.isVisible("#tmod")];
  out.order = await page.$$eval("#tnet option", (x) => x.map((n) => n.value));
  await page.selectOption("#tnet", "DMR2M17");
  out.back.push(await page.isVisible("#tmod"));
  for (const [width, height] of [[320, 480], [390, 844], [768, 900], [1280, 900]]) { await page.setViewportSize({ width, height }); out.sizes["gate" + width] = await wide(page); }
  if (input.shots) await page.screenshot({ path: input.shots + "/gate.png" });
  await page.click("#lt-calls");
  await page.waitForSelector("#calls td");
  out.calls = await page.$$eval("#calls tr", (x) => x.map((n) => [...n.children].map((c) => c.textContent).slice(1, 4).join("|")));
  await page.click("#tab-edit");
  out.cards = await page.$$eval("#nets .card h2", (x) => x.map((n) => n.textContent));
  if (input.shots) { if (!await page.isVisible(Q)) await page.click("[data-fold=eds-TGS-DMR2M17]"); await page.fill(Q, "usa"); await note("pick its module"); await card.screenshot({ path: input.shots + "/edit.png" }); }
  if (!await page.isVisible("#m17end")) await page.click("[data-fold=rform]");
  await page.fill("#m17end", "a1");
  out.end = [await page.inputValue("#m17end"), await page.textContent("#m17note"), await page.isVisible("#nxend")];
  await page.fill("#m17end", "xb");
  out.end.push(await page.inputValue("#m17end"), await page.textContent("#m17note"));
  await page.click("#rsave");
  await said("Saved.");
  for (const [width, height] of [[320, 480], [1280, 900]]) { await page.setViewportSize({ width, height }); out.sizes["radio" + width] = await wide(page); }
  await page.click("[data-fold=inbody]");
  await page.waitForSelector("#steps > *", { state: "attached" });
  out.steps = await page.$$eval("#steps .step-title", (x) => x.map((n) => n.textContent));
  await page.click("#tab-system");
  await page.click("[data-fold=lgbody]");
  await page.waitForSelector("#logpick button");
  out.logs = await page.$$eval("#logpick button", (x) => x.map((n) => n.textContent));
  const phone = async (width, height) => {
    const at = await open(width, height, true);
    await at.click("#tab-edit");
    await at.waitForSelector(Q, { state: "attached" });
    if (!await at.isVisible(Q)) await at.click("[data-fold=eds-TGS-DMR2M17]");
    await at.fill(Q, "002");
    await at.waitForSelector(L);
    await at.click(L);
    await at.waitForFunction(() => /Pick the module of M17-002/.test(document.querySelector("#toast").textContent));
    await at.selectOption("select.want", "Z");
    out.sizes["app" + width] = await wide(at);
    if (input.shots) { await at.locator("#eds-TGS-DMR2M17 .slot").nth(1).scrollIntoViewIfNeeded(); await at.waitForTimeout(6000); await at.screenshot({ path: input.shots + "/phone" + width + ".png" }); await at.click("#tab-gateway"); await at.selectOption("#tnet", "DMR2M17"); await at.screenshot({ path: input.shots + "/phonegate" + width + ".png" }); }
    await at.click("#tab-gateway");
    await at.selectOption("#tnet", "DMR2M17");
    out.sizes["appgate" + width] = await wide(at);
  };
  await Promise.all([phone(390, 844), phone(320, 480)]);
  await page.click("#tab-edit");
  await card.getByRole("button", { name: "Turn off" }).click();
  out.off = await said("DMR2M17 is off.");
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""
M17_LIST = b"""# M17_Hosts.txt
# Source:    https://dvref.com/api/v2/mrefd/reflectors/
#
M17-002\turf001.example.com\t17000
M17-IP6\t2001:db8::1\t17000
M17-M17\t192.0.2.17\t17000
M17-PAR\tparrot.example.net\t17001
M17-USA\tm17-usa.example.org\t17000
M17-USA\t192.0.2.99\t17000
M17-TOOLONG\t192.0.2.98\t17000
M17-BAD\t192.0.2.97\t99999
"""


class M17(Rooms):
    def setUp(self):
        super().setUp()
        self.b = self.m.M17
        self.b.least = 2
        self.m._gh_fetch_impl = lambda url, limit, head=None: self.asked.append(url) or M17_LIST

    ini = P25.ini

    def on(self):
        self.two()
        self.installed()
        self.built(self.b)
        self.assertEqual(self.switch(name="DMR2M17"), (200, "DMR2M17 is on. The room list is on its way."))
        self.calls.clear()

    def test_names_and_numbers(self):
        m = self.m
        self.assertEqual([m.room_num(m.M17, text) for text in ("M17-M17 C", "usa c", "USA-C", "m17usac", "Echo", "M17-AAA A", "M17-999 Z", "440484", "US", "M17-USA 3", "")],
                         ["440484", "700770", "700770", "700770", "1", "10000", "1223055", "440484", "US", "M17-USA 3", ""])
        self.assertEqual([m.room_text(m.M17, num) for num in ("440484", "1", "10000", "1223055", "1223056", "9999", "4000", "9990#", "")],
                         ["M17-M17 C", "ECHO", "M17-AAA A", "M17-999 Z", "1223056", "9999", "4000", "9990#", ""])
        self.assertEqual([m.room_num(m.M17, m.room_text(m.M17, str(num))) for num in range(10000, 1223056, 997)], [str(num) for num in range(10000, 1223056, 997)])
        self.assertEqual((m.room_num(m.P25, "USA C"), m.room_text(m.YSF, "52"), m.room_text(m.P25, "10200")), ("USA C", "00052", "10200"))
        self.assertLessEqual(m.M17.prefix * 1000000 + m.M17.last, m.TG_LAST)
        self.assertEqual(m.M17.prefix * 1000000 + m.M17.span, m.TG_LAST)

    def test_the_programs_know_the_same_names(self):
        code = self.m.M17_NAMES
        for words in ("ROOM_CHARS = \"%s\"" % self.m.ROOM_CHARS, "id < 10000U || id > 1223055U", "id == 4000U", "id == 1U", "id / 33696U", "id / 936U % 36U", "id / 26U % 36U", "return 10000U + id * 26U"):
            self.assertIn(words, code)

    def test_turned_on_it_asks_for_its_programs_and_the_rooms(self):
        self.two()
        self.installed()
        self.assertEqual((self.row("DMR2M17")["state"], self.about("DMR2M17")["count"]), ("off", 0))
        self.assertEqual(self.switch(name="DMR2M17"), (200, "DMR2M17 is on. The room list is on its way. " + self.m.BRIDGE_BUILD))
        self.assertEqual((self.asked, self.m.ids_view()["said"], self.m.ids_view()["rooms"]), ([self.b.url], "4 M17 rooms are here.", [["M17", 4]]))
        self.assertEqual([step["key"] for step in self.m.status_view()["install"]["steps"]], ["radio", "tools", "host", "net", "m17", "m17link", "boot"])
        about = self.about("DMR2M17")
        self.assertEqual((about["mode"], about["count"], about["list"], about["names"], about["level"]), ("M17", 4, "m17rooms", True, 0))
        self.assertEqual([self.about(name)["names"] for name in ("DMR2YSF", "DMR2NXDN", "DMR2P25")], [False] * 3)

    def test_picking_a_room_and_the_files(self):
        self.on()
        for num in ("9050", "5000", "2", "1223056", "16777215", "US", "USA 3", "9990#", ""):
            with self.assertRaisesRegex(self.m.SettingsError, "An M17 room is a reflector and a module, for example M17-M17 C."):
                self.m.tune({"net": "DMR2M17", "tg": num})
        for num in ("M17-USA", "usa", "002"):
            with self.assertRaisesRegex(self.m.SettingsError, "Pick the module of M17-%s\\." % num[-3:].upper()):
                self.m.tune({"net": "DMR2M17", "tg": num})
        with self.assertRaisesRegex(self.m.SettingsError, "Room M17-ZZZ C is not in the room list."):
            self.m.tune({"net": "DMR2M17", "tg": "zzz c"})
        with self.assertRaisesRegex(self.m.SettingsError, "Type the talkgroup's number"):
            self.m.tune({"net": "TGIF", "tg": "USA C"})
        said = self.m.save_favs({"favs": [{"num": "15440484", "net": "DMR2M17", "label": "The main room"}, {"num": "M17-USA C", "net": "DMR2M17", "label": "M17-USA C"}, {"num": "echo", "net": "DMR2M17", "label": ""}, {"num": "ZZZ A", "net": "DMR2M17", "label": "x"}]})[1]
        self.assertIn("Saved as Room M17-M17 C. 15440484 is its number on the handheld.", said)
        self.assertIn("It is not in the room list.", said)
        self.assertEqual([(fav["num"], fav["label"]) for fav in self.m.settings_now()["favs"] if fav["net"] == "DMR2M17"], [("440484", "The main room"), ("700770", "M17-USA C"), ("1", "Room ECHO"), ("876450", "x")])
        with self.assertRaisesRegex(self.m.SettingsError, "Room M17-USA C on DMR2M17 is already a favorite"):
            self.m.save_favs({"favs": [{"num": "USA C", "net": "DMR2M17", "label": "a"}, {"num": "700770", "net": "DMR2M17", "label": "b"}]})
        self.assertIn("Room M17-USA B is picked.", self.m.tune({"net": "DMR2M17", "tg": "15700769"})[1])
        self.assertIn("Room M17-USA C is picked.", self.m.tune({"net": "DMR2M17", "tg": "usa c"})[1])
        s = self.m.settings_now()
        for num, tg, name in (("440484", "440484", "The main room"), ("700770", "700770", ""), ("700769", "700769", ""), ("0", "4000", ""), ("1", "1", "Room ECHO"), ("1223055", "1223055", "")):
            self.assertEqual(self.m.place(self.m.look(s), "TG %d" % (15000000 + int(num)), time.time()), {"net": "DMR2M17", "tg": tg, "name": name})
        self.assertEqual(self.m.place(self.m.look(s), "TG 14999999", time.time())["net"], "BrandMeister")
        part = next(part for part in read(self.m.ini_path("DMRGateway.ini")).split("\n\n") if "\nName=DMR2M17\n" in part)
        self.assertEqual([line for line in part.splitlines() if "Rewrite" in line], ["TGRewrite=2,9,2,700770,1", "TGRewrite=2,15000001,2,1,1777215", "TGRewrite=2,15000000,2,4000,1"])
        gate, link = self.ini("M17Gateway.ini"), self.ini("DMR2M17.ini")
        self.assertEqual([gate["General"][key] for key in ("Callsign", "Suffix", "RptPort", "LocalPort")] + [gate["Network"][key] for key in ("Port", "HostsFile1", "ReloadTime")], ["N0CALL", "H", "62070", "62071", "62072", "/run/dmrgate-m17/rooms.txt", "0"])
        self.assertEqual((link["M17 Network"]["LocalPort"], link["M17 Network"]["DstPort"], link["DMR Network"]["LocalPort"], link["DMR Network"]["RptPort"], link["DMR Network"]["Id"], link["DMR Id Lookup"]["File"]), ("62070", "62071", "62068", "62069", "1234567", self.m.OWN_ID_PATH))
        self.assertNotIn("VoiceLevel", link["DMR Network"])
        self.assertEqual(read(self.b.json), "M17-002 urf001.example.com 17000\nM17-M17 192.0.2.17 17000\nM17-PAR parrot.example.net 17001\nM17-USA m17-usa.example.org 17000\n")
        self.assertEqual([row["name"] for row in self.m.files_view()["files"]], ["DMRGateway.ini", "MMDVM-Host.ini", "M17Gateway.ini", "DMR2M17.ini", "dmrgate.json"])

    def test_finding_a_room(self):
        self.on()
        find = lambda text: self.m.rooms_view(text, self.b)
        self.assertEqual((find("")["rooms"], find("")["total"]), ([], 4))
        self.assertEqual((find("usa")["rooms"], find("usa")["letters"]), ([["700768", "M17-USA", "m17-usa.example.org"]], True))
        for text in ("usa c", "M17-USA C"):
            self.assertEqual((find(text)["rooms"], find(text)["letters"]), ([["700770", "M17-USA C", "m17-usa.example.org"]], False))
        self.assertEqual([row[1] for row in find("m17")["rooms"]][:2], ["M17-M17", "M17-002"])
        self.assertEqual((find("echo")["rooms"], find("echo")["letters"]), ([["1", "ECHO", "This Pi plays back what you say"]], False))
        self.assertEqual(find("zzz")["found"], 0)

    def test_the_units(self):
        units = self.m.bridge_units(self.b)
        self.assertEqual(list(units), ["dmrgate-m17.service", "dmrgate-dmr2m17.service"])
        self.assertIn("\nLoadCredential=m17_rooms.txt:%s\nRuntimeDirectory=dmrgate-m17\nExecStartPre=/usr/bin/install -m 600 ${CREDENTIALS_DIRECTORY}/m17_rooms.txt /run/dmrgate-m17/rooms.txt\n" % self.b.json, units["dmrgate-m17.service"])
        self.assertIn("\nPartOf=dmrgate-m17.service\n", units["dmrgate-dmr2m17.service"])
        self.assertFalse(set(units) & set(self.m.DVS_UNITS))

    def test_the_state_of_the_room(self):
        self.on()
        self.m.tune({"net": "DMR2M17", "tg": "USA C"})
        up = {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True}
        self.m.units_state = lambda: {name: dict(up) for name in self.m.shown_units()}
        self.say("dmrgateway.service", "DMR2M17, Logged into the master successfully")
        silent, no_link = "The room does not answer. It is called again every 3 seconds.", "Ready, no room linked"
        for said, state, text in (("Linking to reflector M17-USA C triggered by N0CALL D", "warn", "Calling M17-USA C"), ("Linked to M17-USA C", "ok", "Linked to M17-USA C"),
                                  ("Link lost to reflector M17-USA C", "warn", silent), ("Relinking to reflector M17-USA C", "warn", silent), ("Linking failed with M17-USA C, trying again", "warn", silent), ("Linked to M17-USA C", "ok", "Linked to M17-USA C"),
                                  ("Unlinking from reflector M17-USA C triggered by N0CALL D", "ok", no_link), ("Linking rejected by M17-USA C", "warn", self.m.ROOM_REFUSED), ("Linked to ECHO", "ok", "Linked to ECHO"), ("Unlinking from ECHO", "ok", no_link),
                                  ("Unable to find reflector M17-ZZZ C", "warn", "Room M17-ZZZ C is not in the room list of this Pi."), ("Unable to resolve the address of m17-usa.example.org", "warn", self.m.ROOM_NO_NAME)):
            self.say(self.b.units[0], said)
            self.assertEqual((self.row("DMR2M17")["state"], self.row("DMR2M17")["text"]), (state, text))
        self.say(self.b.units[0], "Loaded 0 M17 reflectors")
        self.assertEqual(self.row("DMR2M17")["text"], "No room can be linked: M17Gateway could not read its room list. Copy the M17 log on the System tab.")

    def test_who_talks_in_the_room(self):
        self.on()
        self.m.tune({"net": "DMR2M17", "tg": "USA C"})
        now = time.time()
        for heard, src in (("W9NOID M", "700770"), ("N0ROOM", "N0ROOM"), ("K1ID", "WRONG1")):
            self.say(self.b.units[1], "Received M17 audio: Src: %s (700770) Dst: 700770" % heard, now)
            self.say("mmdvmhost.service", "DMR Slot 2, received network voice header from %s to TG 9" % src, now + 0.1)
            self.say("mmdvmhost.service", "DMR Slot 2, received network end of voice transmission from %s to TG 9, 1.0 seconds, 0%% packet loss, BER: 0.0%%" % src, now + 1)
            self.assertEqual(self.m.status_view()["last"]["from"], heard.split()[0])

    def test_a_louder_voice(self):
        self.on()
        self.assertEqual(self.m.save_net({"action": "save", "was": "DMR2M17", "net": {"level": 6}}), (200, "Your voice goes to the M17 rooms 6 dB louder. Wait 15 seconds before you talk."))
        self.assertEqual((self.ini("DMR2M17.ini")["DMR Network"]["VoiceLevel"], self.calls), ("6", [("try-restart", "dmrgate-dmr2m17.service")]))

    def test_a_call_sign_ending_of_two_letters(self):
        self.on()
        call = lambda: [self.ini(name)[part]["Callsign"] for name, part in (("M17Gateway.ini", "General"), ("DMR2M17.ini", "M17 Network"))]
        self.assertEqual(call(), ["N0CALL", "N0CALL"])
        for wrong in ("A", "A1", "12", "ABC", "A-"):
            with self.assertRaisesRegex(self.m.SettingsError, "The M17 call sign ending is two letters. Leave the box empty for none."):
                self.m.save_settings({"radio": {"m17end": wrong}})
        self.calls.clear()
        self.m.save_settings({"radio": {"m17end": "-ab"}})
        self.assertEqual((call(), self.m.load_settings()["radio"]["m17end"]), (["N0CALL-AB"] * 2, "AB"))
        self.assertEqual({name for verb, *names in self.calls if "restart" in verb for name in names} & set(self.b.units), set(self.b.units))
        self.assertEqual([self.m.room_name(self.m.settings_now()["radio"], key) for key in ("nxend", "m17end")], ["N0CALL", "N0CALL-AB"])
        with self.assertRaisesRegex(self.m.SettingsError, "K1TESTS-AB is too long for an M17 room. Your call sign and the ending have room for 9 characters, the dash included."):
            self.m.save_settings({"radio": {"call": "K1TESTS"}})
        self.m.save_settings({"radio": {"m17end": ""}})
        self.assertEqual(call(), ["N0CALL", "N0CALL"])

    def test_the_five_kinds_of_rooms_are_always_last(self):
        last = ["DMR2YSF", "DMR2NXDN", "DMR2P25", "DMR2DSTAR", "DMR2M17"]
        names = lambda: [net["name"] for net in self.m.load_settings()["nets"]]
        self.on()
        for step in (lambda: self.net("Club", address="club.example.com:62031", password="passw0rd", prefix=8), lambda: self.switch(name="DMR2YSF"), lambda: self.net("Another", address="other.example.com:62031", password="passw0rd", prefix=4),
                     lambda: self.m.save_net({"action": "remove", "was": "Club"}), lambda: self.switch(False, name="DMR2M17"), lambda: self.switch(name="DMR2M17")):
            step()
            self.assertEqual((names()[-5:], [net["name"] for net in self.m.settings_view()["nets"]][-5:], [net["name"] for net in self.m.status_view()["nets"]][-5:]), (last,) * 3)
        raw = json.loads(read(self.m.CONF_PATH))
        raw["nets"].reverse()
        write(self.m.CONF_PATH, json.dumps(raw))
        self.assertEqual((names()[-5:], len(names())), (last, 8))

    def test_a_network_that_uses_its_prefix_gets_another(self):
        self.two()
        self.installed()
        self.built(self.b)
        self.net("Club", address="club.example.com:62031", password="passw0rd", prefix=15)
        self.assertEqual(self.switch(name="DMR2M17")[0], 200)
        prefixes = {net["name"]: net["prefix"] for net in self.m.load_settings()["nets"]}
        self.assertEqual((prefixes["DMR2M17"], prefixes["Club"] in (0, 5, 7, 15)), (15, False))


DSTAR_JS = M17_JS[:M17_JS.index('  await page.click("#tab-edit");')].replace("DMR2M17", "DMR2DSTAR").replace("rq-M17", "rq-D-Star") + r"""
  await page.click("#tab-edit");
  await card.getByRole("button", { name: "Turn on" }).click();
  out.on = await said("DMR2DSTAR is on.");
  out.empty = await note("6 reflectors.");
  out.hint = await card.locator(".hint.under").textContent();
  await page.fill(Q, "012");
  out.notes = [await note("2 reflectors.")];
  out.found = await page.$$eval(L, (x) => x.map((n) => n.textContent));
  await page.click(L);
  out.pick = [await said("Pick the module"), await page.evaluate(() => document.activeElement.getAttribute("aria-label"))];
  await page.click("[data-save=DMR2DSTAR]");
  out.unpicked = await said("Pick the module of XRF012.");
  await page.selectOption(field(1, "module"), "A");
  out.added = [await page.inputValue(field(1, "name")), await page.inputValue(field(1, "reflector"))];
  await page.fill(Q, "ref001 c");
  out.notes.push(await note("Press one to add it."));
  await page.click(L);
  out.added.push(await said("REF001 C is in the list"), await page.inputValue(field(2, "reflector")), await page.inputValue(field(2, "module")));
  await page.fill(field(3, "name"), "Widest");
  await page.fill(field(3, "reflector"), "dcs-012 w");
  await page.press(field(3, "reflector"), "Tab");
  out.split = [await page.inputValue(field(3, "reflector")), await page.inputValue(field(3, "module"))];
  await page.click("[data-save=DMR2DSTAR]");
  await said("Saved");
  await page.fill(field(4, "name"), "Handheld number");
  await page.fill(field(4, "reflector"), "2036027");
  await page.click("[data-save=DMR2DSTAR]");
  out.number = await said("2036027 is its number");
  out.rows = await page.$$eval("#eds-TGS-DMR2DSTAR .slot .t", (x) => x.slice(0, 5).map((n) => n.value + "/" + n.nextSibling.value));
  await page.fill(field(5, "name"), "Wrong");
  await page.fill(field(5, "reflector"), "XLX012 A");
  await page.click("[data-save=DMR2DSTAR]");
  out.wrong = await said("A D-Star room");
  await page.click("#ereload");
  await page.click("#askyes");
  await page.waitForFunction((x) => document.querySelector(x).value === "", field(5, "name"));
  const tones = () => page.$$eval(".toneset output", (x) => x.map((n) => n.textContent).join(" ")), zero = card.getByRole("button", { name: "Back to 0" });
  const sent = () => page.waitForResponse((x) => x.url().endsWith("/api/net"));
  out.tone = [await page.$$eval(".toneset h3, .toneset label", (x) => x.map((n) => n.textContent)), await tones(), await zero.isDisabled()];
  await page.route("**/api/net", (route) => setTimeout(() => route.continue(), 700));
  let first = page.waitForRequest("**/api/net"), answer = sent();
  await page.fill("#tone-hear-bass", "4");
  await first;
  await page.fill("#tone-send-treble", "-3");
  await answer;
  out.tone.push((await (await sent()).json()).message, await tones());
  await page.unroute("**/api/net");
  await page.waitForFunction(() => !document.querySelector(".tone").disabled);
  out.tone.push((await page.evaluate(() => fetch("/api/settings").then((r) => r.json()))).nets.find((n) => n.name === "DMR2DSTAR").rooms.tone);
  await page.route("**/api/net", (route) => route.fulfill({ status: 400, contentType: "application/json", body: '{"message":"Not now."}' }));
  await page.fill("#tone-hear-bass", "9");
  out.tone.push(await said("Not now."), await tones());
  await page.unroute("**/api/net");
  if (input.shots) await page.locator(".toneset").screenshot({ path: input.shots + "/dstar_tone.png" });
  await zero.click();
  out.tone.push(await said("back at 0"), await tones(), await zero.isDisabled());
  const add = card.getByRole("button", { name: "Save repeater" });
  const reps = () => page.$$eval(".rep", (x) => x.map((n) => n.firstChild.textContent));
  await add.click();
  out.rep = [await said("call sign, for example W1AW")];
  await page.fill("#rpcall", "w9rpt b");
  await page.press("#rpcall", "Tab");
  out.rep.push(await page.inputValue("#rpcall") + "/" + await page.inputValue("#rpmod"));
  await page.fill("#rphost", "https://w9rpt.example.org/");
  await add.click();
  out.rep.push(await said("W9RPT B is in your favorites"), await reps(), await page.inputValue(field(5, "reflector")) + "/" + await page.inputValue(field(5, "module")), await page.inputValue("#rpcall") + await page.inputValue("#rphost"));
  await page.fill("#rpcall", "W1AW");
  await page.press("#rpcall", "Tab");
  out.rep.push(await page.inputValue("#rpcall"));
  await add.click();
  out.rep.push(await said("Pick the module of W1AW."));
  await page.selectOption("#rpmod", "C");
  await add.click();
  await said("W1AW C is in your favorites");
  await card.getByRole("button", { name: "Change W9RPT" }).click();
  out.change = [await page.inputValue("#rpcall"), await page.inputValue("#rplink"), await page.inputValue("#rphost"), await page.evaluate(() => document.activeElement.id)];
  await page.selectOption("#rplink", "XRF");
  await page.fill("#rphost", "192.0.2.5");
  await add.click();
  out.change.push(await said("W9RPT is saved."), await reps());
  await page.fill(field(7, "name"), "By hand");
  await page.fill(field(7, "reflector"), "w9rpt c");
  await page.press(field(7, "reflector"), "Tab");
  await page.click("[data-save=DMR2DSTAR]");
  await said("Saved");
  out.byhand = await page.inputValue(field(7, "reflector")) + "/" + await page.inputValue(field(7, "module"));
  for (const [width, height] of [[320, 480], [390, 844], [768, 900], [1280, 900]]) { await page.setViewportSize({ width, height }); out.sizes["edit" + width] = await wide(page); }
  if (input.shots) { if (!await page.isVisible(Q)) await page.click("[data-fold=eds-TGS-DMR2DSTAR]"); await page.fill(Q, "012"); await note("pick its module"); await card.screenshot({ path: input.shots + "/dstar_edit.png" }); }
  await page.click("#tab-gateway");
  await page.selectOption("#tnet", "DMR2DSTAR");
  out.hold = [await page.getAttribute("#tnum", "placeholder"), await page.getAttribute("#tnum", "inputmode"), await page.isVisible("#tmod")];
  out.favs = await page.$$eval("#favs .fav:not(.blank)", (x) => x.map((n) => n.textContent));
  out.color = await page.evaluate(() => ["#tnet", "#tnet option[data-mode=D-Star]"].map((x) => getComputedStyle(document.querySelector(x)).color));
  await page.click("#favs .fav:nth-child(1)");
  out.tuned = await said("Keyed up");
  await page.waitForSelector("#favs .fav:nth-child(1)[aria-pressed=true]");
  out.path = await page.textContent("#path");
  await page.fill("#tnum", "xrf13d");
  await page.press("#tnum", "Tab");
  out.typed = [await page.inputValue("#tnum"), await page.inputValue("#tmod")];
  await page.click("#tgo");
  await page.waitForFunction(() => document.querySelector("#toast").textContent.includes("XRF013 D"));
  out.tuned2 = await said("Keyed up");
  for (const [width, height] of [[320, 480], [390, 844], [768, 900], [1280, 900]]) { await page.setViewportSize({ width, height }); out.sizes["gate" + width] = await wide(page); }
  if (input.shots) await page.screenshot({ path: input.shots + "/dstar_gate.png" });
  out.order = await page.$$eval("#tnet option", (x) => x.map((n) => n.value));
  await page.click("#tab-edit");
  out.cards = await page.$$eval("#nets .card h2", (x) => x.map((n) => n.textContent));
  await page.click("[data-fold=inbody]");
  await page.waitForSelector("#steps > *", { state: "attached" });
  out.steps = await page.$$eval("#steps .step-title", (x) => x.map((n) => n.textContent));
  await page.click("#tab-system");
  await page.click("[data-fold=lgbody]");
  await page.waitForSelector("#logpick button");
  out.logs = await page.$$eval("#logpick button", (x) => x.map((n) => n.textContent));
  const asked = page.waitForResponse((x) => x.url().includes("which=dstar"));
  await page.click("#logpick button:nth-child(3)");
  out.log = (await asked).status();
  await page.click("#tab-edit");
  for (const b of await page.$$("#p-edit [data-fold]")) if (await b.isVisible() && await b.getAttribute("aria-expanded") === "false") await b.click();
  await page.fill(field(7, "name"), "Changed, not saved");
  await card.getByRole("button", { name: "Remove W9RPT" }).click();
  out.drop = [await page.textContent("#ask"), ];
  await page.click("#askyes");
  out.drop.push(await said("Removed W9RPT"), await reps(), await page.$$eval("#eds-TGS-DMR2DSTAR .slot .t", (x) => x.slice(0, 7).map((n) => n.value)));
  await card.getByRole("button", { name: "Turn off" }).click();
  out.off = await said("DMR2DSTAR is off.");
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""
DSTAR_LIST = {"DExtra": b"""# DExtra_Hosts.txt
XRF012\t192.0.2.12
XRF013\t192.0.2.13\tL
XRF012\t192.0.2.99
XRF00B\t192.0.2.98
XRF014\tnot.an.address
XRF015\t192.0.2.999
""", "DCS": b"DCS001\t192.0.2.1\nDCS012\t192.0.2.12\nXLX012\t192.0.2.12\n", "DPlus": b"REF001\t192.0.2.31\nREF030\t192.0.2.30\tL\nW9NOID\t192.0.2.77\n"}


class DStar(Rooms):
    def setUp(self):
        super().setUp()
        self.b = self.m.DSTAR
        self.b.least = 2
        self.m._gh_fetch_impl = lambda url, limit, head=None: self.asked.append(url) or DSTAR_LIST[url.split("/")[-1].split("_")[0]]

    ini = P25.ini

    def on(self):
        self.two()
        self.installed()
        self.built(self.b)
        self.assertEqual(self.switch(name="DMR2DSTAR"), (200, "DMR2DSTAR is on. The room list is on its way."))
        self.calls.clear()

    def test_names_and_numbers(self):
        m = self.m
        self.assertEqual([m.room_num(m.DSTAR, text) for text in ("XRF012 A", "xrf12a", "DCS-001 B", "ref001c", "Echo", "XRF000 A", "REF999 Z", "10312", "XRF012", "XLX012 A", "M17-USA C", "XRF1234 A", "")],
                         ["10312", "10312", "36027", "62028", "1", "10000", "87999", "10312", "XRF012", "XLX012 A", "M17-USA C", "XRF1234 A", ""])
        self.assertEqual([m.room_text(m.DSTAR, num) for num in ("10312", "1", "10000", "87999", "88000", "9999", "4000", "9990#", "")],
                         ["XRF012 A", "ECHO", "XRF000 A", "REF999 Z", "88000", "9999", "4000", "9990#", ""])
        self.assertEqual([m.room_num(m.DSTAR, m.room_text(m.DSTAR, str(num))) for num in range(10000, 88000, 97)], [str(num) for num in range(10000, 88000, 97)])
        self.assertLessEqual(m.DSTAR.prefix * 1000000 + m.DSTAR.span, 2999999)

    def test_the_program_knows_the_same_names(self):
        code = self.m.DSTAR_NAMES
        for words in ("KINDS[] = {%s}" % ", ".join('"%s"' % kind for kind in self.m.STAR_KINDS), "id < 10000U || id > %dU" % (self.m.ROOM_FIRST + self.m.STAR_OWN * 26 - 1), "id >= %dU" % (self.m.ROOM_FIRST + self.m.STAR_OWN * 26), "id == 4000U", "id == 1U", "id / 26000U", "id / 26U % 1000U"):
            self.assertIn(words, code)

    def test_turned_on_it_asks_for_its_programs_and_the_three_lists(self):
        self.two()
        self.installed()
        self.assertEqual((self.row("DMR2DSTAR")["state"], self.about("DMR2DSTAR")["count"]), ("off", 0))
        self.assertEqual(self.switch(name="DMR2DSTAR"), (200, "DMR2DSTAR is on. The room list is on its way. " + self.m.BRIDGE_BUILD))
        self.assertEqual(self.asked, ["https://www.pistar.uk/downloads/%s_Hosts.txt" % name for name in ("DExtra", "DCS", "DPlus")])
        self.assertEqual((self.m.ids_view()["said"], self.m.ids_view()["rooms"]), ("6 D-Star rooms are here.", [["D-Star", 6]]))
        self.assertEqual([step["key"] for step in self.m.status_view()["install"]["steps"]], ["radio", "tools", "host", "net", "dstar", "dstarlink", "boot"])
        about = self.about("DMR2DSTAR")
        self.assertEqual((about["mode"], about["count"], about["list"], about["names"], about["level"]), ("D-Star", 6, "dstarrooms", True, 0))

    def test_one_bad_list_leaves_the_rooms_as_they_are(self):
        self.on()
        was, good = read(self.b.path), self.m._gh_fetch_impl
        self.m._gh_fetch_impl = lambda url, limit, head=None: b"<html>busy</html>" if "DPlus" in url else good(url, limit)
        with self.assertRaisesRegex(self.m.GhRejected, "what arrived is not the list of D-Star rooms"):
            self.m.rooms_get(self.b)
        self.assertEqual((read(self.b.path), len(self.m.rooms_now(self.b))), (was, 6))

    def test_picking_a_room_and_the_files(self):
        self.on()
        for num in ("9050", "2", "88000", "US", "XLX012 A", "M17-USA A", "XRF012 3", "9990#", ""):
            with self.assertRaisesRegex(self.m.SettingsError, "A D-Star room is a reflector and a module, for example XRF012 A."):
                self.m.tune({"net": "DMR2DSTAR", "tg": num})
        for num, name in (("XRF012", "XRF012"), ("dcs1", "DCS001")):
            with self.assertRaisesRegex(self.m.SettingsError, "Pick the module of %s\\." % name):
                self.m.tune({"net": "DMR2DSTAR", "tg": num})
        with self.assertRaisesRegex(self.m.SettingsError, "Room XRF999 C is not in the room list."):
            self.m.tune({"net": "DMR2DSTAR", "tg": "xrf999 c"})
        said = self.m.save_favs({"favs": [{"num": "2010312", "net": "DMR2DSTAR", "label": "The main room"}, {"num": "REF001 C", "net": "DMR2DSTAR", "label": "REF001 C"}, {"num": "echo", "net": "DMR2DSTAR", "label": ""}]})[1]
        self.assertIn("Saved as Room XRF012 A. 2010312 is its number on the handheld.", said)
        self.assertEqual([(fav["num"], fav["label"]) for fav in self.m.settings_now()["favs"] if fav["net"] == "DMR2DSTAR"], [("10312", "The main room"), ("62028", "REF001 C"), ("1", "Room ECHO")])
        self.assertIn("Room DCS001 B is picked.", self.m.tune({"net": "DMR2DSTAR", "tg": "2036027"})[1])
        self.assertIn("Room REF001 C is picked.", self.m.tune({"net": "DMR2DSTAR", "tg": "ref1c"})[1])
        s = self.m.settings_now()
        for num, tg, name in (("10312", "10312", "The main room"), ("62028", "62028", ""), ("0", "4000", ""), ("1", "1", "Room ECHO"), ("87999", "87999", "")):
            self.assertEqual(self.m.place(self.m.look(s), "TG %d" % (2000000 + int(num)), time.time()), {"net": "DMR2DSTAR", "tg": tg, "name": name})
        part = next(part for part in read(self.m.ini_path("DMRGateway.ini")).split("\n\n") if "\nName=DMR2DSTAR\n" in part)
        self.assertEqual([line for line in part.splitlines() if "Rewrite" in line], ["TGRewrite=2,9,2,62028,1", "TGRewrite=2,2000001,2,1,88519", "TGRewrite=2,2000000,2,4000,1"])
        gate, link = self.ini("DStarGateway.ini"), self.ini("DMR2DSTAR.ini")
        self.assertEqual([gate["General"][key] for key in ("Callsign", "HBAddress", "HBPort", "Voice")] + [gate["Repeater 1"][key] for key in ("Band", "Address", "Port")], ["N0CALL", "127.0.0.1", "62076", "0", "B", "127.0.0.1", "62075"])
        self.assertEqual([gate[part]["Enabled"] for part in ("IRCDDB 1", "APRS", "XLX", "Remote Commands", "Dextra", "D-Plus", "DCS")], ["0", "0", "0", "0", "1", "1", "1"])
        self.assertEqual((gate["D-Plus"]["Login"], gate["Hosts Files"]["HostsFiles"], gate["Hosts Files"]["CustomHostsfiles"]), ("N0CALL", "/run/dmrgate-dstar", "/run/dmrgate-dstar"))
        self.assertEqual((link["D-Star Network"]["Callsign"], link["D-Star Network"]["Module"], link["D-Star Network"]["LocalPort"], link["D-Star Network"]["GatewayPort"], link["DMR Network"]["LocalPort"], link["DMR Network"]["RptPort"], link["DMR Network"]["Id"]), ("N0CALL", "B", "62075", "62076", "62073", "62074", "1234567"))
        self.assertEqual([tuple(row.values()) for row in json.loads(read(self.b.json))["reflectors"]], [("XRF012", "XRF", "192.0.2.12"), ("XRF013", "XRF", "192.0.2.13"), ("DCS001", "DCS", "192.0.2.1"), ("DCS012", "DCS", "192.0.2.12"), ("REF001", "REF", "192.0.2.31"), ("REF030", "REF", "192.0.2.30")])
        self.assertEqual([row["name"] for row in self.m.files_view()["files"]], ["DMRGateway.ini", "MMDVM-Host.ini", "DStarGateway.ini", "DMR2DSTAR.ini", "dmrgate.json"])

    def test_finding_a_room(self):
        self.on()
        find = lambda text: self.m.rooms_view(text, self.b)
        self.assertEqual((find("")["rooms"], find("")["total"]), ([], 6))
        self.assertEqual((find("xrf012")["rooms"], find("xrf012")["letters"]), ([["10312", "XRF012", "192.0.2.12"]], True))
        self.assertEqual((find("xrf012 c")["rooms"], find("xrf012 c")["letters"]), ([["10314", "XRF012 C", "192.0.2.12"]], False))
        self.assertEqual(sorted(row[1] for row in find("012")["rooms"]), ["DCS012", "XRF012"])
        self.assertEqual((find("echo")["rooms"], find("zzz")["found"]), ([["1", "ECHO", "This Pi plays back what you say"]], 0))

    def test_the_units(self):
        units = self.m.bridge_units(self.b)
        self.assertEqual(list(units), ["dmrgate-dstar.service", "dmrgate-dmr2dstar.service"])
        self.assertIn("\nLoadCredential=dstar_rooms.json:%s\nRuntimeDirectory=dmrgate-dstar\nExecStartPre=/usr/bin/install -m 600 ${CREDENTIALS_DIRECTORY}/dstar_rooms.json /run/dmrgate-dstar/DStar_Hosts.json\n" % self.b.json, units["dmrgate-dstar.service"])
        self.assertIn("\nPartOf=dmrgate-dstar.service\n", units["dmrgate-dmr2dstar.service"])
        self.assertFalse(set(units) & set(self.m.DVS_UNITS))

    def test_the_state_of_the_room(self):
        self.on()
        self.m.tune({"net": "DMR2DSTAR", "tg": "XRF012 A"})
        up = {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True}
        self.m.units_state = lambda: {name: dict(up) for name in self.m.shown_units()}
        self.say("dmrgateway.service", "DMR2DSTAR, Logged into the master successfully")
        silent, no_link = "The room does not answer. It is called again by itself.", "Ready, no room linked"
        call = lambda room: "Link command from N0CALL B to %s issued via UR Call by N0CALL" % room
        for said, state, text in (("DExtra enabled: 1, max. dongles: 0", "ok", no_link), (call("XRF012 A"), "warn", "Calling XRF012 A"), ("DExtra link to XRF012 A established", "ok", "Linked to XRF012 A"),
                                  ("DExtra link to XRF012 A has failed (poll inactivity)", "ok", "Linked to XRF012 A"), ("DExtra link to XRF012 A has failed, relinking", "warn", silent), ("DExtra link to XRF012 A established", "ok", "Linked to XRF012 A"),
                                  (call("DCS001 B"), "warn", "Calling DCS001 B"), ("Unlinking from DExtra reflector XRF012 A", "warn", "Calling DCS001 B"), ("DExtra link to XRF012 A has failed", "warn", "Calling DCS001 B"), ("DCS link to DCS001 B established", "ok", "Linked to DCS001 B"),
                                  ("DCS link to DCS001 B has failed", "warn", self.m.ROOM_CLOSED), (call("REF001 C"), "warn", "Calling REF001 C"), ("D-Plus link to REF001 C was refused", "warn", self.m.REF_REFUSED), ("D-Plus link to REF001 C has failed", "warn", self.m.REF_REFUSED),
                                  (call("XRF013 Z"), "warn", "Calling XRF013 Z"), ("DExtra link to XRF013 Z was refused", "warn", self.m.ROOM_REFUSED), (call("XRF999 A"), "warn", "Calling Room XRF999 A"), ("XRF999 A is unknown, ignoring link request", "warn", "Room XRF999 A is not in the room list of this Pi."),
                                  ("Unlink command issued via UR Call by N0CALL", "ok", no_link), ("DExtra link to XRF999 A has failed", "ok", no_link)):
            self.say(self.b.units[0], said)
            self.assertEqual((self.row("DMR2DSTAR")["state"], self.row("DMR2DSTAR")["text"]), (state, text), said)
        self.say(self.b.units[1], "Linked to XRF012 A")
        self.assertEqual(self.row("DMR2DSTAR")["text"], no_link)

    def test_who_talks_in_the_room(self):
        self.on()
        self.m.tune({"net": "DMR2DSTAR", "tg": "XRF012 A"})
        now = time.time()
        for heard, src in (("W9NOID", "10312"), ("N0ROOM", "N0ROOM")):
            self.say(self.b.units[1], "Received D-Star audio: Src: %s (10312) Dst: 10312" % heard, now)
            self.say("mmdvmhost.service", "DMR Slot 2, received network voice header from %s to TG 9" % src, now + 0.1)
            self.say("mmdvmhost.service", "DMR Slot 2, received network end of voice transmission from %s to TG 9, 1.0 seconds, 0%% packet loss, BER: 0.0%%" % src, now + 1)
            self.assertEqual(self.m.status_view()["last"]["from"], heard)

    def repeater(self, **raw):
        return self.m.save_net({"action": "save", "was": "DMR2DSTAR", "net": {"repeater": raw}})

    def test_a_repeater_is_saved_with_its_number_and_a_favorite(self):
        self.on()
        self.assertEqual(self.repeater(call="w9rpt", module="b", link="REF", host="https://W9RPT.example.org/"), (200, "W9RPT is saved, and W9RPT B is in your favorites. Wait 15 seconds before you use a D-Star room."))
        self.assertEqual(self.m.load_settings()["repeaters"], [{"call": "W9RPT", "link": "REF", "host": "w9rpt.example.org", "at": 0}])
        self.assertEqual(self.m.settings_now()["favs"][-1], {"label": "W9RPT B", "num": "88001", "net": "DMR2DSTAR"})
        self.assertEqual(self.ini("DMR2DSTAR.ini")["D-Star Network"]["Repeaters"], "W9RPT")
        self.assertEqual(json.loads(read(self.b.json))["reflectors"][-1], {"name": "W9RPT", "reflector_type": "REF", "ipv4": None, "host": "w9rpt.example.org"})
        self.assertIn(("restart", *self.b.units), self.calls)
        self.calls.clear()
        self.assertEqual(self.repeater(call="W9RPT", module="C", link="REF", host="w9rpt.example.org"), (200, "W9RPT is saved, and W9RPT C is in your favorites."))
        self.assertEqual(self.repeater(call="W9RPT", module="C", link="REF", host="w9rpt.example.org"), (200, "W9RPT is saved."))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.repeater(call="KB9XYZ", module="A", link="REF")[0], 200)
        self.assertEqual((len(json.loads(read(self.b.json))["reflectors"]), self.ini("DMR2DSTAR.ini")["D-Star Network"]["Repeaters"]), (7, "W9RPT,KB9XYZ"))
        self.assertEqual([(fav["num"], fav["label"]) for fav in self.m.settings_now()["favs"] if fav["net"] == "DMR2DSTAR"], [("88001", "W9RPT B"), ("88002", "W9RPT C"), ("88026", "KB9XYZ A")])
        self.assertEqual([row["call"] for row in self.about("DMR2DSTAR")["repeaters"]], ["W9RPT", "KB9XYZ"])
        self.assertIsNone(self.about("DMR2M17")["repeaters"])
        for text, num in (("w9rpt b", "88001"), ("W9RPT-C", "88002"), ("2088001", "88001"), ("kb9xyz z", "88051")):
            self.assertIn("Room %s is picked." % self.m.room_text(self.b, num), self.m.tune({"net": "DMR2DSTAR", "tg": text})[1])
            self.assertEqual(self.m.settings_now()["tunes"][-1]["tg"], num)
        self.assertEqual(self.m.rooms_view("w9rpt", self.b)["rooms"], [["88000", "W9RPT", "your repeater"]])
        self.assertEqual(self.m.rooms_view("w9rpt c", self.b)["rooms"], [["88002", "W9RPT C", "your repeater"]])

    def test_a_repeater_that_can_not_be_saved(self):
        self.on()
        for raw, why in (({"call": "XRF012"}, "Type the repeater's call sign"), ({"call": "XLX012"}, "Type the repeater's call sign"), ({"call": "ECHO"}, "Type the repeater's call sign"), ({"call": "W9RPT,X"}, "Type the repeater's call sign"),
                         ({"call": "W9RPT"}, "Pick the module of W9RPT\\."), ({"module": "3"}, "A D-Star room is a reflector"), ({"link": "DCS"}, "Pick D-Plus or DExtra\\."), ({"link": "XRF"}, "Type the address of W9RPT\\. Only D-Plus"),
                         ({"host": "w9rpt.example.org:20001"}, "without a port"), ({"host": "w9rpt"}, "as a name or an IP address"), ({"host": 'a.b"c'}, "as a name or an IP address"), ({"host": "a.b\nc.d"}, "as a name or an IP address")):
            with self.assertRaisesRegex(self.m.SettingsError, why):
                self.repeater(**dict({"call": "W9RPT", "module": "" if raw == {"call": "W9RPT"} else "B", "link": "REF", "host": ""}, **raw))
        for bad in (None, [], "W9RPT", {"drop": True}, {"call": "W9RPT", "drop": True}):
            with self.assertRaises(self.m.SettingsError):
                self.m.save_net({"action": "save", "was": "DMR2DSTAR", "net": {"repeater": bad}})
        self.assertEqual((self.m.settings_now()["repeaters"], self.calls), ([], []))
        with self.assertRaisesRegex(self.m.SettingsError, "W9RPT is not one of your repeaters\\. Add it under Repeaters, on the DMR2DSTAR card\\."):
            self.m.tune({"net": "DMR2DSTAR", "tg": "W9RPT B"})
        with self.assertRaisesRegex(self.m.SettingsError, "KB9XYZ is not one of your repeaters"):
            self.m.save_favs({"favs": [{"num": "KB9XYZ", "net": "DMR2DSTAR", "label": "No module"}]})
        for at in range(self.m.REPEATERS_MAX):
            self.repeater(call="W9R%s" % self.m.ROOM_CHARS[at], module="A", link="REF")
        with self.assertRaisesRegex(self.m.SettingsError, "The list holds 20 repeaters\\."):
            self.repeater(call="W9RPT", module="B", link="REF")
        self.assertEqual(max(int(fav["num"]) for fav in self.m.settings_now()["favs"] if fav["num"].isdigit()), 88000 + 19 * 26)
        self.assertLessEqual(88000 + self.m.REPEATERS_MAX * 26 - 1, self.b.last)

    def test_a_repeater_is_removed_with_its_favorites(self):
        self.on()
        for call in ("W9RPT", "KB9XYZ"):
            self.repeater(call=call, module="B", link="REF")
        self.m.tune({"net": "DMR2DSTAR", "tg": "W9RPT B"})
        with self.assertRaisesRegex(self.m.SettingsError, "TG 9 is on W9RPT now\\. Pick another room or press Disconnect first\\."):
            self.repeater(call="W9RPT", drop=True)
        self.m.tune({"net": "DMR2DSTAR", "tg": "KB9XYZ B"})
        self.assertEqual(self.repeater(call="W9RPT", drop=True), (200, "Removed W9RPT and its favorites. Wait 15 seconds before you use a D-Star room."))
        s = self.m.settings_now()
        self.assertEqual(([row["call"] for row in s["repeaters"]], [fav["num"] for fav in s["favs"] if fav["net"] == "DMR2DSTAR"], [tune["tg"] for tune in s["tunes"] if tune["net"] == "DMR2DSTAR"]), (["KB9XYZ"], ["88027"], ["88027"]))
        self.assertEqual(self.ini("DMR2DSTAR.ini")["D-Star Network"]["Repeaters"], ",KB9XYZ")
        self.repeater(call="W9NEW", module="A", link="XRF", host="192.0.2.5")
        self.assertEqual((self.m.settings_now()["repeaters"][-1]["at"], self.ini("DMR2DSTAR.ini")["D-Star Network"]["Repeaters"]), (0, "W9NEW,KB9XYZ"))
        self.m.tune({"net": "DMR2DSTAR", "tg": "4000"})
        self.assertEqual(self.repeater(call="KB9XYZ", drop=True)[0], 200)

    def test_repeaters_are_read_back_with_care(self):
        self.on()
        self.repeater(call="W9RPT", module="B", link="REF", host="192.0.2.5")
        raw = json.loads(read(self.m.CONF_PATH))
        raw["repeaters"] += [{"call": "W9RPT2X", "link": "REF", "host": "", "at": 1}, {"call": "KB9XYZ", "link": "REF", "host": "", "at": 0}, {"call": "KB9XYA", "link": "REF", "host": "", "at": True}, 7]
        raw["favs"].append({"label": "Gone", "num": "%d" % (88000 + 9 * 26), "net": "DMR2DSTAR"})
        write(self.m.CONF_PATH, json.dumps(raw))
        self.m._SETTINGS["now"] = None
        s = self.m.settings_now()
        self.assertEqual([(row["call"], row["at"]) for row in s["repeaters"]], [("W9RPT", 0), ("KB9XYZ", 1), ("KB9XYA", 2)])
        self.assertEqual([fav["label"] for fav in s["favs"] if fav["net"] == "DMR2DSTAR"], ["W9RPT B"])
        del raw["repeaters"]
        self.assertEqual(self.m.clean_settings(raw, lambda *_: None)["repeaters"], [])
        self.assertEqual(self.m.room_text(self.b, "88001"), "W9RPT B")
        self.assertEqual(json.loads(self.m.file_view("dmrgate.json")["text"])["repeaters"][0]["call"], "W9RPT")

    def test_the_state_of_a_repeater(self):
        self.on()
        self.repeater(call="W9RPT", module="B", link="REF")
        self.repeater(call="KB9XYZ", module="C", link="XRF", host="192.0.2.5")
        self.repeater(call="9A1RPT", module="A", link="REF")
        self.m.tune({"net": "DMR2DSTAR", "tg": "W9RPT B"})
        up = {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True}
        self.m.units_state = lambda: {name: dict(up) for name in self.m.shown_units()}
        self.say("dmrgateway.service", "DMR2DSTAR, Logged into the master successfully")
        call = lambda room: "Link command from N0CALL B to %s issued via UR Call by N0CALL" % room
        for said, state, text in ((call("W9RPT  B"), "warn", "Calling W9RPT B"), ("D-Plus link to W9RPT  B established", "ok", "Linked to W9RPT B"), ("D-Plus link to W9RPT  B has failed", "warn", "The repeater closed the link. Press Start to call it again."),
                                  (call("W9RPT  B"), "warn", "Calling W9RPT B"), ("D-Plus link to W9RPT  B was refused", "warn", self.m.REP_REFUSED), (call("KB9XYZ C"), "warn", "Calling KB9XYZ C"),
                                  ("DExtra link to KB9XYZ C was refused", "warn", "The repeater turned this Pi away. It may not have that module."), (call("W9RPT  B"), "warn", "Calling W9RPT B"),
                                  ("W9RPT  B is unknown, ignoring link request", "warn", self.m.REP_UNKNOWN % "W9RPT B"), ("D-Plus link to W9GONE B established", "warn", self.m.REP_UNKNOWN % "W9RPT B"), (call("9A1RPT A"), "warn", "Calling 9A1RPT A"), ("D-Plus link to 9A1RPT A established", "ok", "Linked to 9A1RPT A"),
                                  ("Unlink command issued via UR Call by N0CALL", "ok", "Ready, no room linked")):
            self.assertRegex(said, "^(?:%s)" % self.b.tells)
            self.say(self.b.units[0], said)
            self.assertEqual((self.row("DMR2DSTAR")["state"], self.row("DMR2DSTAR")["text"]), (state, text), said)

    def test_a_louder_voice(self):
        self.on()
        self.assertEqual(self.m.save_net({"action": "save", "was": "DMR2DSTAR", "net": {"level": 6}}), (200, "Your voice goes to the D-Star rooms 6 dB louder. Wait 15 seconds before you talk."))
        self.assertEqual((self.ini("DMR2DSTAR.ini")["DMR Network"]["VoiceLevel"], self.calls), ("6", [("try-restart", "dmrgate-dmr2dstar.service")]))

    def test_the_reflector_list_is_left_out_of_the_log(self):
        said = ["D-Plus: REF%03d\t192.0.2.%d" % (number, number) for number in range(1, 100)] * 3 + ["D-Plus: REF006", "D-Plus link to REF030 C established", "Not linked"]
        asked = []
        self.m.journal_rows = lambda units, args: asked.append(args) or [("", time.time(), "I: 2026-12-28 12:00:00.000 " + text, "") for text in said]
        self.assertEqual([line[10:] for line in self.m.log_view("dstar").splitlines()], said[-2:])
        self.assertEqual(len(self.m.log_view("m17").splitlines()), 2)
        said[:] = ["line %d" % number for number in range(600)]
        self.assertEqual([line[10:] for line in self.m.log_view("dstar").splitlines()], said[-200:])
        self.assertEqual(asked, [["-n", "600"], ["-n", "200"], ["-n", "600"]])

    def test_bass_and_treble(self):
        self.on()
        tone = lambda value, name="DMR2DSTAR": self.m.save_net({"action": "save", "was": name, "net": {"tone": value}})
        flat = {"hear_bass": 0, "hear_treble": 0, "send_bass": 0, "send_treble": 0}
        self.assertEqual((self.about("DMR2DSTAR")["tone"], self.about("DMR2P25")["tone"]), (flat, None))
        self.assertEqual(tone({"hear_bass": 4, "send_treble": -3, "other": 9}), (200, "Bass and treble are saved. Wait 15 seconds before you talk."))
        self.assertEqual((self.about("DMR2DSTAR")["tone"], self.calls), (dict(flat, hear_bass=4, send_treble=-3), [("try-restart", "dmrgate-dmr2dstar.service")]))
        self.m.journal_rows = lambda units, args: []
        self.assertIn("minutes\nD-Star sliders: your voice as it comes" + HELPED + ", bass you hear +4 dB, treble you hear 0 dB, bass you send 0 dB, treble you send -3 dB\n\n== D-Star log ==\n", self.m.log_view("modes"))
        part = self.ini("DMR2DSTAR.ini")["DMR Network"]
        self.assertEqual([part.get(key) for key in self.m.TONES.values()], ["4", None, None, "-3"])
        for name in ("DMR2P25.ini", "DMR2M17.ini"):
            self.assertNotIn("Bass", self.m.ini_text(name, self.m.load_settings(), None))
        for bad in ({"hear_bass": 13}, {"send_bass": -13}, {"hear_treble": 1.5}, {"hear_bass": True}, {"hear_bass": "3"}, None, [1]):
            with self.assertRaisesRegex(self.m.SettingsError, "from -12 to [+]12 dB"):
                tone(bad)
        with self.assertRaisesRegex(self.m.SettingsError, "Turn DMR2P25 on or off"):
            tone(flat, "DMR2P25")
        self.assertEqual(tone(flat)[1], "Bass and treble are back at 0. Wait 15 seconds before you talk.")
        self.assertNotIn("HearBass", self.ini("DMR2DSTAR.ini")["DMR Network"])
        for kept, want in (({"hear_bass": -12, "send_bass": 12}, dict(flat, hear_bass=-12, send_bass=12)), ({"hear_bass": 40, "send_bass": 2}, flat), ("loud", flat)):
            raw = json.loads(read(self.m.CONF_PATH))
            raw["tone"] = kept
            write(self.m.CONF_PATH, json.dumps(raw))
            self.assertEqual(self.m.load_settings()["tone"], want)
        self.m.old_programs = lambda job: ["DMR2DSTAR"]
        self.assertEqual(tone(flat), (200, "Saved. It works once DMR2DSTAR is built again: press Update on the Install card, on the Edit tab."))
        self.m._systemctl = lambda *args, timeout=0: done(1, err="no such unit")
        self.assertEqual(tone(flat)[0], 500)


class Page(Web):
    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_user_ids_card(self):
        self.m._check_session = lambda token, touch=True: True
        self.older()
        self.installed()
        self.two()
        self.m.IDS_LEAST = self.m.HOSTS_LEAST = 3
        self.m.units_state = lambda: {name: {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True} for name in ("mmdvmhost.service", "dmrgateway.service", "dmrgate.service")}
        self.m.Watch.read = lambda watch, args: None
        self.m.WATCH.feed("mmdvmhost.service", time.time(), HEARD[3])

        def fetch(url, _limit, head=None):
            if url == self.m.HOSTS_URL:
                return HOST_LIST
            self.m._xfer_begin("ids", "user.csv", "downloading")
            for part in (1, 2):
                self.m._xfer_bytes(part * 4000000, 17000000)
                time.sleep(1)
            self.m._xfer_finish("ids", True)
            return ID_LIST
        self.m._gh_fetch_impl = fetch
        out = self.browse(IDS_JS)
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["start"], [["User IDs: No list yet", "Servers: No list yet", "Updated: Never"], "Download", True])
        self.assertEqual(out["order"][:2] + out["order"][-4:], ["Power", "Hotspot settings", "Library", "Text size", "Install", "Credits"])
        self.assertEqual(out["fold"], [[False, "false", ["Show", "Download", "Remove"]], [True, "true", ["Hide", "Update", "Remove"]],
                                       [False, "false", ["Show", "Update", "Remove"]], [True, "true", ["Hide", "Update", "Remove"]]])
        self.assertRegex(out["bar"][0], r"^[0-9.]+ MB of 16\.2 MB")
        self.assertEqual((out["bar"][1], out["have"]), (True, ["User IDs: 4; Servers: 7; Networks: BrandMeister 2, AmComm 1, DMR+ 1, FreeDMR 1, TGIF 1, Others 1", "Update", False]))
        self.assertEqual({width: got for width, got in out["spill"].items() if got[0] > 0 or got[1]}, {})
        self.assertEqual(out["daily"], "The lists stay as they are until you press Update.")
        self.assertEqual(out["air"], ["Dana, Hartford, Connecticut", "KA1QRMDana, Hartford, Connecticut"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_networks_of_a_new_install(self):
        self.m._check_session = lambda token, touch=True: True
        self.m.HOSTS_LEAST, self.m.YSF.least = 3, 5
        self.m.Watch.read = lambda watch, args: None
        asked = []

        def fetch(url, _limit, head=None):
            asked.append(url)
            time.sleep(0.5)
            if len(asked) == 1:
                raise self.m.GhRejected("no answer")
            return HOST_LIST if url == self.m.HOSTS_URL else ROOM_LIST
        self.m._gh_fetch_impl = fetch
        out = self.browse(NET_JS)
        self.assertEqual(out["errors"], [])
        self.assertEqual([row.split(",")[0] for row in out["start"]], ["BrandMeister: Needs its password", "TGIF: Needs its password", "DMR2YSF: Not installed yet", "DMR2NXDN: Off", "DMR2P25: Off", "DMR2DSTAR: Off", "DMR2M17: Off"])
        self.assertEqual(out["need"], [True, "Hide", "438.800 MHz, color code 1, needs your call sign and DMR ID", False])
        self.assertIn("pistar.uk: no answer", out["failed"][0])
        main = ["BrandMeister", "TGIF", "FreeDMR", "FreeSTAR", "ADN", "AmComm", "Ham United", "QuadNet", "DMR+"]
        self.assertEqual(out["failed"][1:], [["", None, "", None, "", "8", ""], ["Pick a network", *main, "Type my own\u2026"], True])
        self.assertEqual(out["nolist"], [["TGIF", "TGIF 2", "tgif.network", None, "", "5", "tgif"], ["FreeDMR", None, None, "", "", "8", ""],
                                         ["BrandMeister", "BrandMeister 2", "3104.master.brandmeister.network", None, "", "0", "bm"],
                                         ["Pick a server", *["%d.master.brandmeister.network" % n for n in (3104, 3103, 3102)], "Type my own\u2026"]])
        self.assertEqual(out["tgif"], ["nword", ["TGIF", None, "tgif.network", None, "", "5", "tgif"]])
        self.assertEqual(out["names"], ["nnet", ["Pick a network", *main, "ARI-RE FVG", "Type my own\u2026"], ["Smaller networks: ARI-RE FVG"]])
        self.assertEqual(out["forms"], {"FreeDMR": ["FreeDMR", None, "freedmreu.gb7fr.org.uk", None, "passw0rd", "8", "list"], "TGIF": ["TGIF", "TGIF 2", "tgif.network", None, "", "5", "tgif"],
                                        "BrandMeister": ["BrandMeister", "BrandMeister 2", "", None, "", "8", "bm"],
                                        "ARI-RE FVG": ["ARI-RE FVG", None, "hblink.arifvg.it:55575", None, "PASSWORD", "8", "list"], "DMR+": ["DMR+", None, "195.225.116.246:55555", None, "passw0rd", "8", "list"]})
        self.assertEqual(out["bm"], [["Pick a server", "3102 United States, 3102.master.brandmeister.network", "2022 Greece, 2022.master.brandmeister.network", "Type my own\u2026"],
                                     ["BrandMeister", "BrandMeister 2", "2022.master.brandmeister.network", None, "", "0", "bm"]])
        self.assertEqual({width: got for width, got in out["wide"].items() if got[0] > 0 or got[1]}, {})
        self.assertEqual(out["kept"], ["FreeDMR", None, "freedmreu.gb7fr.org.uk", None, "my own word", "8", ""])
        self.assertEqual(out["own"], ["nname", ["|", "FreeDMR", "freedmreu.gb7fr.org.uk", None, "passw0rd", "8", "list"], "naddr", ["|", "DVSPh-M", None, "78.129.135.58:55555", "passw0rd", "8", "most"]])
        self.assertEqual(out["renamed"], ["|", "My key", "tgif.network", None, "key-of-tgif", "5", "tgif"])
        self.assertEqual(out["again"], [["|", "DVSPh-M", None, "78.129.135.58:55555", "PASSWORD", "8", ""], ["TGIF", "My key", "tgif.network", None, "key-of-tgif", "5", "tgif"]])
        self.assertEqual(out["typed"], [["|", "AmComm club", "", None, "", "4", ""], ["|", "AmComm club", "31051.amcomm.network", None, "Passw0rd", "4", "list"]])
        self.assertEqual(out["nets"], [["BrandMeister", "3104.master.brandmeister.network:62031", "", 0, True], ["My key", "tgif.network:62031", "key-of-tgif", 5, True],
                                       ["DVSPh-M", "78.129.135.58:55555", "PASSWORD", 8, True], ["AmComm club", "31051.amcomm.network:62031", "Passw0rd", 4, True], ["DMR2YSF", "127.0.0.1:62053", "not-needed", 7, True], ["DMR2NXDN", "127.0.0.1:62058", "not-needed", 9, False], ["DMR2P25", "127.0.0.1:62063", "not-needed", 1, False], ["DMR2DSTAR", "127.0.0.1:62073", "not-needed", 2, False], ["DMR2M17", "127.0.0.1:62068", "not-needed", 15, False]])
        self.assertEqual(asked, [self.m.HOSTS_URL, self.m.HOSTS_URL, self.m.YSF.url])

    def room_programs(self):
        self.m._check_session = lambda token, touch=True: True
        self.older()
        self.m.YSF.least = self.m.NXDN.least = self.m.P25.least = 3
        self.m.NXIDS_LEAST = 2
        self.m.Watch.read = lambda watch, args: None
        self.m.key_pick = lambda pick: (200, "Keyed up on %s." % self.m.pick_text(pick["tg"], pick["net"]))
        self.m.send_off = lambda settings, net: True
        self.m.hand_quiet, self.m.hand_ear = lambda secs: True, lambda: None
        self.two()
        self.installed()
        for one in self.m.BRIDGES:
            for key in one.keys:
                write(self.m.program_path(key), "x", 0o755)
            for name, text in self.m.bridge_units(one).items():
                write(self.path("units", name), text)
        self.m.units_state = lambda: {name: {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True} for name in self.m.shown_units()}

    def rooms(self, bridge, lists, pre="12346", **more):
        self.room_programs()
        self.m._gh_fetch_impl = lambda url, limit, head=None: lists[url]
        out = self.browse(more.pop("script", ROOMS_JS), name=bridge.name, mode=bridge.mode, **more)
        self.assertEqual(set(out["errors"]), {"Failed to load resource: the server responded with a status of 400 (Bad Request)"})
        self.assertEqual({size: got for size, got in out["sizes"].items() if got[0] > 0 or any(got[1:])}, {})
        if bridge.words:
            return out
        self.assertEqual((len(out["sizes"]), out["notes"], out["hold"], out["pre"]), (8, ["No room matches.", "2 rooms. Press one to add it."], "Room number/TG number", pre + "101112131415"))
        self.assertEqual(out["long"], "On the handheld, 12 goes in front: 12031665 reaches TG 31665 on this network. Calls from it show the same way. On this page you type the plain number."
                         " To dial it, the handheld has to take talkgroup numbers of 8 digits. Tuning on this page works with any handheld.")
        return out

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_ysf_rooms(self):
        out = self.rooms(self.m.YSF, {self.m.YSF.url: ROOM_LIST}, dial="7000052", dialled="52 is its number", wrong="53", count=5, pre="1234689")
        self.assertEqual(out["before"], [["Show", "Turn on"], False, False, ["BrandMeister", "TGIF"]])
        self.assertEqual(out["on"], "DMR2YSF is on. The room list is on its way.")
        self.assertEqual(out["after"], [["Hide", "Turn off"], True, "5 rooms. Type a name, a number, or a country such as US.", ["BrandMeister", "TGIF", "DMR2YSF"]])
        self.assertIn("On the handheld it is 7000052, and 7000000 leaves the room.", out["hint"])
        self.assertEqual(out["nx"], [False, False])
        self.assertEqual(out["level"], [["As it comes", "+3 dB", "+6 dB", "+9 dB"], "As it comes", "Your voice goes to the YSF rooms 6 dB louder. Wait 15 seconds before you talk.", "+6 dB", "+6 dB"])
        self.assertIn("YSF rooms5", out["rooms"])
        self.assertEqual(out["found"], ["00074ES-PARROT-QB, Parrot", "99999DE-Parrot"])
        self.assertEqual(out["added"], ["ES-PARROT-QB is in the list. Press Save to keep it.", "DMR2YSF", "ES-PARROT-QB", "74", "PARROT"])
        self.assertEqual((out["twice"], out["number"]), ("Room 00074 is already under DMR2YSF.", "Saved as Room 00052. 7000052 is its number on the handheld."))
        self.assertEqual(out["favs"][:3], ["1ES-PARROT-QB", "2Echo", ""])
        self.assertEqual((out["tuned"], out["refused"]), ("Keyed up on Room 00074.", "Room 00053 is not in the room list."))
        self.assertEqual(out["logs"], ["Radio", "Networks", "YSF", "This page"])
        self.assertEqual(out["steps"][-3:], ["5Build YSFGateway", "6Build DMR2YSF", "7Start at boot"])
        self.assertEqual(out["off"], ["DMR2YSF is off.", False, ["BrandMeister", "TGIF"]])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_nxdn_rooms_beside_ysf(self):
        more = dict(NXDN_LIST, reflectors=NXDN_LIST["reflectors"] + [{"designator": 65000, "name": "A room with a long name | Parrot of the whole world", "ipv4": "192.0.2.65", "port": 41400, "sponsor": "x", "country": "US"}])
        lists = {self.m.YSF.url: ROOM_LIST, self.m.NXDN.url: json.dumps(more).encode(), self.m.NXIDS_URL: NXDN_IDS.encode()}
        bridge_net = self.m.bridge_net
        self.m.bridge_net = lambda bridge, on=True: bridge_net(bridge, on or bridge is self.m.YSF)
        write(self.m.YSF.path, ROOM_LIST.decode())
        out = self.rooms(self.m.NXDN, lists, dial="9010200", dialled="10200 is its number", wrong="55", count=6, pre="123468")
        self.assertEqual(out["before"], [["Show", "Turn on"], False, False, ["BrandMeister", "TGIF", "DMR2YSF"]])
        self.assertEqual((out["on"], out["off"]), ("DMR2NXDN is on. The room list is on its way.", ["DMR2NXDN is off.", False, ["BrandMeister", "TGIF", "DMR2YSF"]]))
        self.assertEqual(out["after"], [["Hide", "Turn off"], True, "6 rooms. Type a name, a number, or a country such as US.", ["BrandMeister", "TGIF", "DMR2YSF", "DMR2NXDN"]])
        self.assertIn("Type the room's number, 10200. On the handheld it is 9010200, and 9000000 leaves the room. The rooms see your NXDN ID, 11738, found by your call sign. To change it, use the Hotspot settings card.", out["hint"])
        self.assertEqual(out["nx"][:5], [False, True, "11738", "77", "B"])
        self.assertIn("The rooms list this gateway as N0CALL-B.", out["nx"][5])
        self.assertIn("The rooms see the NXDN ID you typed, 77. The list gives that number to W9NOID, so check it.", out["nx"][6])
        self.assertEqual([self.m.load_settings()["radio"][key] for key in ("nxid", "nxend")], ["77", "B"])
        self.assertEqual(out["rooms"][2:4], ["YSF rooms5", "NXDN rooms6"])
        self.assertEqual(out["found"], ["22022PA Parrot - Echo, W3TEST, US", "65000A room with a long name Parrot of the whole world, x, US"])
        self.assertEqual(out["added"], ["PA Parrot - Echo is in the list. Press Save to keep it.", "DMR2NXDN", "PA Parrot - Echo", "22022", "PARROT"])
        self.assertEqual((out["twice"], out["number"]), ("Room 22022 is already under DMR2NXDN.", "Saved as Room 10200. 9010200 is its number on the handheld."))
        self.assertEqual((out["favs"][:3], out["tuned"], out["refused"]), (["1PA Parrot - Echo", "2Echo", ""], "Keyed up on Room 22022.", "Room 55 is not in the room list."))
        self.assertEqual(out["logs"], ["Radio", "Networks", "YSF", "NXDN", "This page"])
        self.assertEqual(out["steps"][-5:], ["5Build YSFGateway", "6Build DMR2YSF", "7Build NXDNGateway", "8Build DMR2NXDN", "9Start at boot"])
        self.assertEqual(out["level"], [["As it comes", "+3 dB", "+6 dB", "+9 dB"], "As it comes", "Your voice goes to the NXDN rooms 6 dB louder. Wait 15 seconds before you talk.", "+6 dB", "+6 dB"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_favorites_look_like_node_controller_s(self):
        self.room_programs()
        self.m._gh_fetch_impl = lambda url, limit, head=None: ROOM_LIST if url == self.m.YSF.url else b""
        for net in self.m.settings_now()["nets"]:
            net["on"] = True
        long = "A talkgroup with a very long name, 40 of"
        favs = {"BrandMeister": [("3100", "USA"), ("91", "TG 91"), ("9990#", "Parrot"), ("51", "Area 512"), ("93", long)],
                "TGIF": [(str(9000 + n), "Number %d" % n) for n in range(1, 101)],
                "DMR2YSF": [("52", "Room 00052"), ("22022", "PA Parrot")], "DMR2NXDN": [("10200", "Echo"), ("65000", "World")],
                "DMR2P25": [("10201", "North America"), ("9050", "ECR")], "DMR2DSTAR": [("1", "ECHO"), ("10312", "XRF012 A")], "DMR2M17": [("1", "ECHO"), ("349404", "M17-KCW A"), ("440484", "The main room")]}
        self.m.settings_now()["favs"] = [{"label": label, "num": num, "net": net} for net, rows in favs.items() for num, label in rows]
        out = self.browse(FAVS_JS, nets={net: rows[1][0] for net, rows in favs.items()}, shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual(out["errors"], [])
        for net, rows in favs.items():
            self.assertEqual(out["rows"][net], ["%d%s" % (n, label) for n, (num, label) in enumerate(rows, 1)])
        self.assertEqual(out["titles"], {"BrandMeister": ["USA, TG 3100", "TG 91", "Parrot, Private 9990", "Area 512, TG 51", long + ", TG 93"], "DMR2YSF": ["Room 00052", "PA Parrot, Room 22022"],
                                         "DMR2DSTAR": ["ECHO", "XRF012 A"], "DMR2M17": ["ECHO", "M17-KCW A", "The main room, Room M17-M17 C"]})
        with open(glob.glob(os.path.join(ROOT, "nodecontrol_pi02w_v*.py"))[0], encoding="utf-8") as f:
            theirs = f.read()
        for net, mode in (("BrandMeister", "dmr"), ("TGIF", "dmr"), ("DMR2YSF", "ysf"), ("DMR2NXDN", "nxdn"), ("DMR2P25", "p25"), ("DMR2DSTAR", "dstar"), ("DMR2M17", "m17")):
            name, rgb = re.search(r"\.(?:row-grid|ref-row)\.active-%s\{--mc:var\((--\w+)\);--mc-rgb:([\d,]+)\}" % mode, theirs).groups()
            solid = re.search(r"%s:#(\w{6});" % name, theirs.split(":root", 1)[1]).group(1)
            self.assertEqual(rgb, ",".join(str(int(solid[at:at + 2], 16)) for at in (0, 2, 4)))
            rgb = rgb.replace(",", ", ")
            self.assertEqual(out["looks"][net], ["2", "rgba(%s, 0.1)" % rgb, "3px solid rgb(%s)" % rgb, "rgb(255, 255, 255)", 2], net)
            self.assertEqual(out["menu"][net], ["rgb(%s)" % rgb, "rgb(%s)" % rgb, "rgb(30, 42, 63)"], net)
            self.assertIn(".tab.t-%s{--mc:var(%s);" % (mode, name), theirs)
        self.assertEqual(out["talking"], ["2", "rgba(255, 208, 64, 0.1)", "3px solid rgb(255, 208, 64)", "rgb(255, 215, 0)", 2])
        self.assertEqual(len(out["sizes"]), 28)
        self.assertEqual({size: got for size, got in out["sizes"].items() if got != [0, 1, 1, 0, 0]}, {})
        self.assertEqual(out["cut"], [True, True, True, True])
        self.assertEqual(out["search"], ["00074", "99999"])
        self.assertEqual(out["names"], [net + " " + out["menu"][net][1] for net in favs])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_d_star_rooms(self):
        self.m.DSTAR.least = 2
        lists = dict(zip(self.m.DSTAR.url.split(), (DSTAR_LIST[name] for name in ("DExtra", "DCS", "DPlus"))))
        out = self.rooms(self.m.DSTAR, lists, script=DSTAR_JS, shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual((out["on"], out["off"]), ("DMR2DSTAR is on. The room list is on its way.", "DMR2DSTAR is off."))
        self.assertIn("These are D-Star rooms, heard on your DMR handheld. Type the reflector's name and pick its module, XRF012 and Mod-A. Each module is a room of its own, and you are in one at a time. REF reflectors only take call signs that are registered for D-Star. A repeater works the same way once it is under Repeaters below. On the handheld it is 2010312, and 2000000 leaves the room.", out["hint"])
        self.assertEqual((sorted(out["found"]), out["notes"]), (["DCS012DCS012, 192.0.2.12", "XRF012XRF012, 192.0.2.12"], ["2 reflectors. Press one, then pick its module.", "1 room. Press one to add it."]))
        self.assertEqual((out["pick"], out["unpicked"]), (["Pick the module of XRF012, then press Save.", "DMR2DSTAR favorite 1, module"], "Pick the module of XRF012."))
        self.assertEqual((out["added"], out["split"]), (["XRF012 A", "XRF012", "REF001 C is in the list. Press Save to keep it.", "REF001", "C"], ["DCS-012", "W"]))
        self.assertEqual((out["number"], out["rows"], out["wrong"]), ("Saved as Room DCS001 B. 2036027 is its number on the handheld.", ["XRF012/A", "REF001/C", "DCS012/W", "DCS001/B", "/"], self.m.DSTAR.rule))
        self.assertEqual(out["tone"], [["The voice you hear", "Bass", "Treble", "Your voice in the D-Star rooms", "Bass", "Treble"], "0 dB 0 dB 0 dB 0 dB", True, "Bass and treble are saved. Wait 15 seconds before you talk.", "+4 dB 0 dB 0 dB -3 dB",
                                       {"hear_bass": 4, "hear_treble": 0, "send_bass": 0, "send_treble": -3}, "Not now.", "+4 dB 0 dB 0 dB -3 dB", "Bass and treble are back at 0. Wait 15 seconds before you talk.", "0 dB 0 dB 0 dB 0 dB", True])
        self.assertEqual((out["hold"], out["favs"], out["color"]), (["XRF012", "text", True], ["1XRF012 A", "2REF001 C", "3Widest", "4Handheld number", "5W9RPT B", "6W1AW C", "7By hand"], ["rgb(255, 68, 204)"] * 2))
        wait = " Wait 15 seconds before you use a D-Star room."
        self.assertEqual(out["rep"], ["Type the repeater's call sign, for example W1AW.", "W9RPT/B", "W9RPT is saved, and W9RPT B is in your favorites." + wait, ["W9RPTD-Plus, w9rpt.example.org"], "W9RPT/B", "", "W1AW", "Pick the module of W1AW."])
        self.assertEqual(out["change"], ["W9RPT", "REF", "w9rpt.example.org", "rphost", "W9RPT is saved." + wait, ["W9RPTDExtra, 192.0.2.5", "W1AWD-Plus, address from the D-Plus sign-in"]])
        self.assertEqual((out["byhand"], out["drop"][1:]), ("W9RPT/C", ["Removed W9RPT and its favorites." + wait, ["W1AWD-Plus, address from the D-Plus sign-in"], ["XRF012", "REF001", "DCS012", "DCS001", "", "W1AW", ""]]))
        self.assertIn("Remove W9RPT?This Pi forgets the repeater and its 2 favorites.", out["drop"][0])
        self.assertEqual((out["tuned"], out["typed"], out["tuned2"]), ("Keyed up on Room XRF012 A.", ["XRF13", "D"], "Keyed up on Room XRF013 D."))
        self.assertIn("TG 9 is room XRF012 AA D-Star room", out["path"])
        self.assertEqual((out["order"][-1], out["cards"][-5:]), ("DMR2DSTAR", ["DMR2YSF", "DMR2NXDN", "DMR2P25", "DMR2DSTAR", "DMR2M17"]))
        self.assertEqual((out["logs"], out["log"], out["steps"][-3:]), (["Radio", "Networks", "D-Star", "This page"], 200, ["5Build DStarGateway", "6Build DMR2DSTAR", "7Start at boot"]))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_m17_rooms(self):
        self.m.M17.least = 2
        out = self.rooms(self.m.M17, {self.m.M17.url: M17_LIST}, script=M17_JS, shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual((out["on"], out["off"]), ("DMR2M17 is on. The room list is on its way.", "DMR2M17 is off."))
        self.assertEqual(out["empty"], "4 reflectors. Type a name such as USA. ECHO plays back what you say.")
        self.assertIn("These are M17 rooms, heard on your DMR handheld. Type the reflector's name and pick its module, M17-M17 and Mod-C. Each module is a room of its own, and you are in one at a time. On the handheld it is 15440484, and 15000000 leaves the room.", out["hint"])
        self.assertEqual(out["notes"], ["1 reflector. Press one, then pick its module.", "4 rooms. Press one to add it.", "1 room. Press one to add it."])
        self.assertEqual(out["found"], ["USAM17-USA, m17-usa.example.org"])
        self.assertEqual(out["pick"], ["Pick the module of M17-USA, then press Save.", ["DMR2M17 favorite 1, module", "want"], [27, "Module", "Mod-A", "Mod-Z"]])
        self.assertEqual((out["unpicked"], out["added"]), ("Pick the module of M17-USA.", ["M17-USA C", "M17-USA", "", "M17-M17 C is in the list. Press Save to keep it.", "DMR2M17", "M17-M17", "C"]))
        self.assertEqual((out["twice"], out["echo"]), ("Room M17-USA C is already under DMR2M17.", "ECHO is in the list. Press Save to keep it."))
        self.assertEqual((out["rows"], "dirty" in out["clean"], out["row5"]), (["M17-USA/C", "M17-M17/C", "ECHO/-", "M17-PAR/B", "M17-WWW/W"], False, ["M17-M17", "D"]))
        self.assertEqual((out["number"], out["wrong"]), ("Saved as Room M17-M17 D. 15440485 is its number on the handheld.", self.m.M17.rule))
        self.assertEqual((out["hold"], out["typed"], out["split"], out["nomod"], out["back"]), (["M17-USA", "text", "Reflector name"], "USA D", ["USA", "D"], "Pick the module of PAR.", ["", "TG number", "numeric", False, True]))
        self.assertEqual(out["favs"], ["1M17-USA C", "2M17-M17 C", "3ECHO", "4Typed", "5Widest", "6Handheld number"])
        self.assertEqual((out["tuned"], out["tuned2"], out["refused"]), ("Keyed up on Room M17-USA C.", "Keyed up on Room M17-USA D.", "Room M17-ZZZ A is not in the room list."))
        self.assertIn("TG 9 is room M17-USA CAn M17 room", out["path"])
        self.assertIn("TG 9 is room M17-USA DAn M17 room", out["path2"])
        self.assertEqual((out["order"][-1], out["cards"][-5:]), ("DMR2M17", ["DMR2YSF", "DMR2NXDN", "DMR2P25", "DMR2DSTAR", "DMR2M17"]))
        self.assertEqual(out["end"], ["A", "The rooms see you as N0CALL-A. An ending such as AB tells this gateway apart from your other node there.", False, "XB", "The rooms see you as N0CALL-XB. An ending such as AB tells this gateway apart from your other node there."])
        self.assertEqual((out["logs"], out["steps"][-3:]), (["Radio", "Networks", "M17", "This page"], ["5Build M17Gateway", "6Build DMR2M17", "7Start at boot"]))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_p25_rooms(self):
        rows = P25_LIST["reflectors"] + [{"designator": 65000, "name": "A room with a long name | Parrot of the whole world", "ipv4": "192.0.2.65", "port": 41400, "sponsor": "x", "country": "US"}]
        out = self.rooms(self.m.P25, {self.m.P25.url: json.dumps({"reflectors": rows}).encode()}, dial="1009050", dialled="9050 is its number", wrong="55", count=3, pre="234689")
        self.assertEqual(out["before"], [["Show", "Turn on"], False, False, ["BrandMeister", "TGIF"]])
        self.assertEqual((out["on"], out["off"]), ("DMR2P25 is on. The room list is on its way.", ["DMR2P25 is off.", False, ["BrandMeister", "TGIF"]]))
        self.assertIn("These are P25 rooms, heard on your DMR handheld. Type the room's number, 10200. On the handheld it is 1010200, and 1000000 leaves the room.", out["hint"])
        self.assertEqual((out["nx"], "P25 rooms3" in out["rooms"]), ([False, False], True))
        self.assertEqual(out["found"], ["22022US-PA Parrot, W3TEST, US", "65000A room with a long name Parrot of the whole world, x, US"])
        self.assertEqual((out["number"], out["favs"][:3]), ("Saved as Room 9050. 1009050 is its number on the handheld.", ["1US-PA Parrot", "2Echo", ""]))
        self.assertEqual((out["tuned"], out["refused"]), ("Keyed up on Room 22022.", "Room 55 is not in the room list."))
        self.assertEqual((out["logs"], out["steps"][-3:]), (["Radio", "Networks", "P25", "This page"], ["5Build P25Gateway", "6Build DMR2P25", "7Start at boot"]))
        self.assertEqual(out["level"], [["As it comes", "+3 dB", "+6 dB", "+9 dB"], "As it comes", "Your voice goes to the P25 rooms 6 dB louder. Wait 15 seconds before you talk.", "+6 dB", "+6 dB"])
        self.assertEqual(self.m.load_settings()["levels"], {"DMR2YSF": 0, "DMR2NXDN": 0, "DMR2P25": 6, "DMR2DSTAR": 0, "DMR2M17": 0})

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_phone_app(self):
        self.m._check_session = lambda token, touch=True: True
        self.older()
        self.installed()
        self.two()
        self.m.save_favs({"favs": [{"num": "91", "net": "BrandMeister", "label": "Worldwide"}]})
        running = {name: {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True} for name in ("mmdvmhost.service", "dmrgateway.service", "dmrgate.service")}
        self.m.units_state = lambda: running
        self.m.Watch.read = lambda watch, args: None
        self.m.find_radio = lambda: {"dev": "ttyACM0", "port": "/dev/ttyACM0", "product": "x"}
        fine = self.m.status_view()
        self.assertEqual(fine["next"], "")
        bad = dict(fine, nets=[dict(net, state="bad", text=self.m.DROPS_SAYS) if net["name"] == "TGIF" else net for net in fine["nets"]])
        missing = dict(fine, next=self.m.next_step(dict(self.m.settings_now(), radio=dict(self.m.settings_now()["radio"], call="")), {"running": False}, True, True, {}, ""))
        empty = dict(fine, next=self.m.next_step(self.m.settings_now(), {"running": False}, False, True, {}, ""))
        self.m.tune({"net": "TGIF", "tg": "9050"})
        picked = self.m.status_view()
        self.m.tune({"off": True})
        off = self.m.status_view()
        self.assertEqual([bool(state["next"]) for state in (bad, missing, empty, picked, off)], [False, True, True, False, False])
        self.assertEqual([state["tune"]["pending"] for state in (picked, off)], [True, True])
        lost = dict(fine, lost={"at": time.time() - 9, "secs": 1.1})
        system = self.m.ROOMS_UNREAD % ("YSFGateway", "YSF")
        out = self.browse(PHONE_JS, states=[bad, missing, empty, picked, off, lost, dict(fine, next=system)], shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["plain"]["tabs"], ["Gateway", "System", "Edit"])
        self.assertEqual(out["plain"]["cards"], ["air", "Favorites", "Power"])
        self.assertEqual(out["plain"]["buttons"], ["Connect", "Save", "Start", "Disconnect", "Transmit off", "Last heard", "Through this gateway", "Help", "Pause", "My talkgroups", "Everything", "WorldwideTG 91, BrandMeister", "OK", "Restart Pi", "Shut down"])
        self.assertEqual(out["plainBack"], ["undefined", ""])
        self.assertEqual(out["gateway"], {"tabs": ["Gateway", "System", "Edit"], "cards": ["air", "Power"], "buttons": ["Connect", "Disconnect", "Transmit off", "Favorites", "Last heard", "Through this gateway", "OK", "Restart Pi", "Shut down"]})
        self.assertEqual((out["system"]["cards"], out["off"]), (["Power", "Services", "Network", "Logs"], "Transmit off"))
        self.assertEqual(out["lists"], [["favlist", True, True, True], ["callcard", True, True, True], ["hcard", True, True, True]])
        self.assertEqual(out["edit"], ["Power", "Hotspot settings", "DM-1701", "BrandMeister", "TGIF", "DMR2YSF", "DMR2NXDN", "DMR2P25", "DMR2DSTAR", "DMR2M17", "Copy from your node", "User IDs and servers", "Config files", "SD card", "Voice test", "Updates", "Library", "Text size", "Install", "Credits"])
        self.assertEqual(out["back"], [False, True, "true", True, False, True, True, True, "The favorites on the Edit tab are not saved yet. Go back once more to leave without saving.", False])
        for size, got in out["sizes"].items():
            self.assertEqual(got, [[0, 0, 0, 0, True]] * 3 + [True, [2, True, True, False]] + [[4, 0, 0]] * 2, size)
        self.assertEqual(out["plainTitle"], [[3, 0, 0]] * 2 + [[5, 0, 0]] * 5)
        self.assertEqual(out["words"][0][0], "TGIF: " + self.m.DROPS_SAYS)
        self.assertEqual(out["words"][1][0], "Add your call sign on the Edit tab to go on the air.")
        self.assertEqual(out["words"][2][0], "Press Install on the Edit tab to build the hotspot programs.")
        self.assertEqual(out["words"][6][0], system)
        self.assertEqual(out["words"][3][1], "TG 9050 on TGIF is picked. Connect again, or key up once on TG 9, to start it.")
        self.assertRegex(out["words"][4][1], r"Press Disconnect again, or key up once on TG 9, to tell TGIF to disconnect")
        self.assertRegex(out["words"][5][0], r"^The DM-1701 lost your handheld's signal at [0-9: APM]+, after 1\.1 seconds\. If it is near the DM-1701, use its lowest power or move it farther away\.$")
        self.assertEqual((out["words"][5][1:], len(out["sizes"])), ([""], 8))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_logs_of_all_modes_in_one_copy(self):
        self.m._check_session = lambda token, touch=True: True
        self.installed()
        self.two()
        self.m.Watch.read = lambda watch, args: None
        self.m.change_settings(lambda new: (new["levels"].update(DMR2P25=9), new["tone"].update(hear_bass=6), [net.update(on=True) for net in new["nets"] if self.m.bridge_of(net)]))
        mode = {bridge.units: bridge.mode for bridge in self.m.BRIDGES}
        self.m.journal_rows = lambda units, args: [("", 1.0, "said by " + mode.get(units, "a DMR program"), "")]
        out = self.browse(MODES_JS, shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual((out["errors"], out["label"]), ([], "Copy all modes"))
        self.assertEqual([row[0] for row in out["net"]][-5:], ["YSF", "NXDN", "P25", "D-Star", "M17"])
        self.assertEqual([row[1] for row in out["net"]][-5:], [net["text"] for name in [bridge.name for bridge in self.m.BRIDGES] for net in self.m.status_view()["nets"] if net["name"] == name])
        name = "DMR_1701_Gateway " + self.m.VERSION
        self.assertRegex(out["one"], "^%s, P25 log\nP25 sliders: your voice \\+9 dB%s\n[0-9:]{8}  said by P25$" % (re.escape(name), HELPED))
        self.assertRegex(out["plain"], "^%s, YSF log\nYSF sliders: your voice as it comes%s\n[0-9:]{8}  said by YSF$" % (re.escape(name), HELPED))
        sliders = ("\nYSF sliders: your voice as it comes%s\nNXDN sliders: your voice as it comes%s\nP25 sliders: your voice +9 dB%s\nD-Star sliders: your voice as it comes%s, bass you hear +6 dB, treble you hear 0 dB, bass you send 0 dB, treble you send 0 dB\n"
                   "M17 sliders: your voice as it comes%s\n" % ((HELPED,) * 5))
        self.assertEqual(re.findall(r"== (.*) log ==\n[0-9:]{8}  said by (.*)", out["modes"]), [(bridge.mode, bridge.mode) for bridge in self.m.BRIDGES])
        self.assertTrue(out["modes"].startswith(name))
        self.assertIn(sliders, out["modes"])
        self.assertNotIn("Radio log", out["modes"])
        for words in (sliders, "== Radio log ==", *["== %s log ==" % bridge.mode for bridge in self.m.BRIDGES]):
            self.assertIn(words, out["all"])
        self.assertEqual(out["wide"], [[width, 0, 0] for width in (320, 390, 768, 1280)])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_voice_test_card(self):
        self.m._check_session = lambda token, touch=True: True
        self.installed()
        self.two()
        wait = threading.Event()
        self.addCleanup(wait.set)
        rows = {"YSF": ("ok", "Passed. Every piece came back unchanged"), "NXDN": ("", "Not installed"), "P25": ("bad", "Failed. 3 of 26 steps are off, the first heard at 380 Hz and -20 dB: loudness off by 8.0 dB, pitch by 66.0 %, tone by 1.2 dB"),
                "D-Star": ("warn", "Not tested. Press Update on the Install card first"), "M17": ("ok", "Passed. Loudness within 1.9 dB, pitch within 1.0 %, tone within 2.5 dB")}

        def row(bridge, _job):
            if bridge is self.m.P25:
                wait.wait(5)
            return dict(zip(("tone", "text"), rows[bridge.mode]), name=bridge.mode)
        self.m.voice_row = row
        self.m.echo_room = lambda _settings: (self.m.YSF, "GB-Echo")
        self.m.echo_listen = lambda _bridge: time.sleep(4) or (b"voice", True)
        threading.Timer(6, wait.set).start()
        out = self.browse(VOICE_JS, shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["shut"], [False, "Show", "false"])
        self.assertEqual(out["open"], [True, "Hide", "true", [], False])
        self.assertRegex(out["results"], "^DMR_1701_Gateway %s, Voice test\n%s\nTested: [^\n]+$" % (re.escape(self.m.VERSION), "\n".join(re.escape("%s: %s" % (name, text)) for name, (_tone, text) in rows.items())))
        self.assertEqual(out["busy"], [True, "Testing the voice of each network. Nothing is sent."])
        self.assertEqual(out["done"], [False, [[name, text, tone] for name, (tone, text) in rows.items()]])
        self.assertEqual(out["wide"], [[width, 0, 0] for width in (320, 390, 768, 1280)])
        self.assertFalse(out["bare"])
        self.assertEqual(out["waits"], [["Echo call", "Waiting for your call to GB-Echo", ""], "Key up on TG 9 within 2 minutes and say one short sentence. It is kept until the echo has ended.", False])
        self.assertRegex(out["kept"][0][1], r"^Kept at \d\d:\d\d:\d\d, GB-Echo\. Press Copy the echo call$")
        self.assertEqual((out["kept"][0][2], out["kept"][1]), ("ok", False))
        self.assertIn("\nEcho call, YSF, GB-Echo\n", out["copied"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_updates_card(self):
        self.m._check_session = lambda token, touch=True: True
        self.installed()
        self.two()
        self.m._gh_fetch_impl = Updated.fetch.__get__(self)
        self.asked, self.stable, name = [], {}, Updated.name("1.0.0")
        self.git = {name: version("1.0.0")}
        real, was = self.m.status_view, self.m.VERSION

        def spawn(_unit, _option, _path):
            write(self.m.step_log("update"), "installer output\n")
            threading.Thread(target=swap, daemon=True).start()
            return ""

        def swap():
            time.sleep(3)
            self.m._page_cache.clear()
            self.m.VERSION = "1.0.0"
            time.sleep(2)
            self.m.swap_save(dict(self.m.swap_now(), running=False, ok=True, ended=int(time.time()), message="Version 1.0.0 is installed and running."))
        self.m.unit_spawn = spawn
        self.m._pid_is_job = lambda pid, word=b"": True
        self.m.status_view = lambda: dict(real(), version=self.m.VERSION)
        out = self.browse(UPDATES_JS, file=name)
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["order"], ["Power", "Services", "Network", "Logs"])
        self.assertEqual(out["sum"], ["Not checked yet", "1.0.0 is ready"])
        self.assertEqual(out["start"], [["This page: Version " + was, "On GitHub: Not checked yet", "Channel: Stable"], False, ["Stable true", "Testing false"]])
        self.assertEqual(out["found"][1:], ["On GitHub: Version 1.0.0. Not in the library", "Channel: Testing"])
        self.assertEqual(out["rows"], [["Version 1.0.0|Install|Edit|Download|Delete|Lock"], ["Version 1.0.0Locked|Install|Edit|Download|Delete off|Unlock"]])
        self.assertEqual(out["got"], [name, len(version("1.0.0"))])
        self.assertRegex(out["edit"][0], r"^Line \d+: SyntaxError")
        self.assertEqual((out["edit"][1], out["back"]), ("uf-textarea", "Edit " + name))
        self.assertIn("does not change until you press Install", out["ask"])
        self.assertEqual({width: got for width, got in out["spill"].items() if got[0] > 0 or got[1]}, {})
        self.assertIn("The hotspot stays on the air.", out["warn"])
        self.assertEqual(out["busy"], [True, "Version 1.0.0|Install off|Edit off|Download|Delete off|Lock off"])
        self.assertEqual(out["path"], ["/", False, "reload"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_every_open_page_follows_a_change_and_shows_node_controller_s_colors(self):
        self.m._check_session = lambda token, touch=True: True
        self.installed()
        self.two()
        self.m.save_favs({"favs": [{"num": "91", "net": "BrandMeister", "label": "World"}, {"num": "31665", "net": "TGIF", "label": "Mothership"}]})
        self.m.tune({"net": "BrandMeister", "tg": "91"})
        out = self.browse(FOLLOW_JS)
        self.assertEqual((out["errors"], out["before"], out["typing"], out["kept"]), ([], ["World", "World"], ["t", False], "Mine"))
        self.assertEqual(out["selected"], ["rgba(34, 212, 255, 0.1)", "3px solid rgb(34, 212, 255)", "rgb(255, 255, 255)"])
        self.assertEqual((out["elsewhere"], out["talking"]), (0, ["rgba(255, 208, 64, 0.1)", "3px solid rgb(255, 208, 64)", "rgb(255, 215, 0)"]))

    def test_the_mark_of_the_lists_moves_only_with_the_lists(self):
        self.two()
        self.assertEqual(self.m.status_view()["lists"], self.m.settings_view()["lists"])
        old = self.m.status_view()["lists"]
        self.m.tune({"net": "TGIF", "tg": "31665"})
        self.assertEqual(self.m.status_view()["lists"], old)
        self.m.save_favs({"favs": [{"num": "9050", "net": "TGIF", "label": "ECR"}]})
        now = self.m.status_view()["lists"]
        self.assertNotEqual(now, old)
        self.net("TGIF", password="another")
        self.assertNotEqual(self.m.status_view()["lists"], now)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_last_heard_list_can_be_held(self):
        self.m._check_session = lambda token, touch=True: True
        self.two()
        self.installed()
        out = self.browse(HOLD_JS)
        live = ["Pause", "false", "Pause: stop new entries moving the list", ""]
        self.assertEqual((out["errors"], out["wide"]), ([], [[0, 0]] * 4))
        self.assertEqual(out["cards"], [["callcard", True], ["hcard", True]])
        self.assertEqual(out["line"], ["", "TGIF: No answer", "TGIF: No answer\nMine: No list", "No network is on. Turn one on, on the Edit tab."])
        self.assertEqual(out["long"], [True, True])
        self.assertEqual((out["live"], out["held"]), (live, ["Resume", "true", "Resume", "paused"]))
        self.assertEqual(out["counted"], [["Resume", "true", "Resume (1 new)", "1 new"], ["KA1QRM"]])
        self.assertEqual((out["resumed"], out["other"]), ([live, ["W4QSO", "KA1QRM"]], live))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_what_stays_in_place(self):
        self.m._check_session = lambda token, touch=True: True
        self.two()
        self.installed()
        self.m.save_favs({"favs": [{"num": str(9000 + n), "net": "TGIF", "label": "Room %d" % n} for n in range(30)]})
        out = self.browse(LAYOUT_JS, shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual(out["errors"], [])
        for width in ("1280", "800", "390", "320"):
            short = width == "320"
            self.assertEqual(out["pinned"][width], {"list": [30, True, True], "stay": [not short, True, not short, not short], "order": not short, "jump": True, "told": True, "top": 0, "typed": None if short else [True, 0]}, width)
            self.assertEqual(out["heard"][width], [["hcard", "Last heard", 0, True], ["hcard,hhint", "Last heard", 0, True], ["callcard,chint", "Through this gateway", 0, True], ["callcard", "Through this gateway", 0, True], ["hcard", "Last heard", 0, True]], width)
            self.assertEqual(out["bars"][width], [[not short, True, True]] * 2, width)
        self.assertEqual(out["shut"], [True, []])
        self.assertEqual({key: bool(text) for key, text in out["sums"].items()}, dict.fromkeys(("svsum", "sdsum", "upsum", "ossum", "ntsum", "vtsum", "libsum"), True))
        self.assertEqual((out["opened"], out["moved"]), (3, ["inbody"]))
        self.assertEqual(out["stayed"], out["opened"])
        self.assertEqual(out["edit"], [True, [], False, "Not saved", out["edit"][4], True, "half typed"])
        self.assertIn("not saved", out["edit"][4])
        self.assertEqual(out["phone"], ["static", "static", "auto", 0, 1])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_power_cards(self):
        self.m._check_session = lambda token, touch=True: True
        self.two()
        self.installed()
        out = self.browse(POWER_JS, shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual((out["errors"], out["wide"]), ([], []))
        self.assertEqual(out["last"], {"gateway": "1 false,true,false", "system": "1 true,false,true", "edit": "1 true,false,true"})
        self.assertEqual((out["asked"], out["sent"]), ([True] * 12, ["reboot", "shutdown"] * 3))
        self.assertEqual(out["phone"], {"gateway": "Power", "edit": "Power", "over": [], "asked": "Restart the Pi?"})

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_text_size_of_each_tab(self):
        self.m._check_session = lambda token, touch=True: True
        self.two()
        self.installed()
        self.m.save_favs({"favs": [{"num": str(9000 + n), "net": "TGIF", "label": "Room %d" % n} for n in range(30)]})
        out = self.browse(SIZE_JS, shots=os.environ.get("ASL_TEST_SHOTS", ""))
        names = ["Gateway", "Favorites", "Last heard", "Through this gateway", "System", "Edit"]
        rows = lambda *sizes: [[name, str(size), "%d %%" % size] for name, size in zip(names, sizes)]
        self.assertEqual((out["errors"], out["wide"], out["folded"], out["open"], out["limits"]), ([], [], True, True, ["25,100,5", "25,150,5"]))
        self.assertEqual(out["alone"], [[1, 1, 1], [1.5, .75, 1.25]])
        self.assertEqual((out["first"], out["set"], out["again"][0]), (rows(*[100] * 6), rows(25, 150, 75, 125, 55, 50), rows(25, 150, 75, 125, 55, 50)))
        self.assertEqual(out["card"], [True, True, True])
        for got in (out["small"], out["again"][1]):
            for full, small, size in zip(out["full"], got, (.25, .55, .5)):
                self.assertAlmostEqual(small / full, size, delta=.05)
        self.assertEqual((out["odd"], out["damaged"]), (["100"] * 6, ["100"] * 6))
        self.assertEqual(out["older"], ["50", "50", "75", "75", "100", "100"])
        self.assertEqual(out["phone"], [["Gateway", "Favorites", "Last heard", "Through this gateway", "System", "Edit"], True, 0])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_other_services_in_a_browser(self):
        self.m._check_session = lambda token, touch=True: True
        self.assertEqual(self.browse(OTHERS_JS, none=True), {"errors": [], "wide": [], "shut": [], "hidden": True})
        node = OtherServices("setUp")
        node.m, node.live, node.calls, node.broken, node.path = self.m, {}, [], "", self.path
        for name, at_boot in node.UP.items():
            if name != "allmon3.service":
                node.put(name, "inactive" if at_boot is None else "active", at_boot)
        self.m._run, self.m._systemctl = node.show, node.systemd
        out = self.browse(OTHERS_JS, shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual((out["errors"], out["wide"]), ([], [[width, 0, 0, True] for width in (320, 390, 768, 1280)]))
        self.assertEqual(out["place"], [["Power", "Services", "Network", "Logs"], ["SD card", "Other services on this Pi", "Voice test", "Updates", "Library"]])
        rest = [["USRP2M17", "Running", "ok", "true", False], ["SvxLink", "Running", "ok", "true", False]]
        missing = ["Allmon3", "Not installed", "off", "false", True]
        self.assertEqual(out["first"], [["ASL3", "Running", "ok", "true", False], missing, ["DVSwitch", "3 services running", "ok", "true", False], *rest])
        self.assertEqual(out["ask"], ["Turn off ASL3?", "The AllStar node stops, with its links and the sound in Node Talker and Node Recorder. It stays off, also after a restart, until you turn it back on here.", "Turn off"])
        self.assertEqual((out["kept"], out["shut"]), (out["first"][0], ["ASL3 is off.", "DVSwitch is off."]))
        self.assertEqual(out["off"], [["ASL3", "Off", "off", "false", False], missing, ["DVSwitch", "Off", "off", "false", False], *rest])
        self.assertEqual(out["on"], [False, "ASL3 is on.", out["first"][0], "ASL3"])
        self.assertEqual([args[0] for args in node.calls], ["disable", "disable", "enable", "start"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_config_files_in_a_browser(self):
        self.m._check_session = lambda token, touch=True: True
        self.older()
        self.two()
        self.installed()
        self.m.write_hotspot_files(self.m.settings_now())
        up = {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True}
        self.m.units_state = lambda: {name: dict(up) for name in self.m.shown_units()}
        self.m._run = lambda cmd, timeout=0: ""
        out = self.browse(FILES_JS)
        self.assertEqual(out["errors"], [("Failed to load resource: the server responded with a status of 401 (Unauthorized)")] * len(out["errors"]))
        self.assertEqual(out["list"], ["upcard,libcard,tscard,incard,crcard", False, ["DMRGateway.ini", "MMDVM-Host.ini", "dmrgate.json"]])
        for size, got in out["sizes"].items():
            self.assertEqual((got["box"], got["wide"], got["page"], got["spill"]), ([0, 0, 0, 0], 0, 0, []), size)
            self.assertGreaterEqual(got["high"], 220, size)
            self.assertGreaterEqual(got["taps"], 44, size)
        self.assertEqual((out["kept"], out["start"], out["copy"]), (True, [True, False, True], True))
        self.assertEqual(out["find"], ["1 of 3", "2 of 3", "Debug="])
        self.assertEqual(out["bad"], ["Line 10 is not a Name=value line.", "RuleTrace 1", False])
        self.assertEqual(out["typed"], ["Not saved yet.", False])
        self.assertIn("off the air for a few seconds", out["ask"])
        self.assertEqual(out["saved"], ["1 line changed by hand.", True, True, True])
        self.assertEqual(out["row"], ["1 line changed by hand", "DMRGateway.ini", False])
        self.assertEqual(out["undone"], ["", False])
        self.assertEqual(out["radio"], "TYPED")
        self.assertEqual(out["login"], [False, "", True])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_install_card_in_a_browser(self):
        self.m._check_session = lambda token, touch=True: True
        self.older()
        self.m._pid_is_job = lambda pid: bool(pid)
        off = {"found": False, "active": "", "text": "Not installed", "tone": "off", "enabled": False}
        self.m.units_state = lambda: {name: dict(off) for name in self.m.shown_units()}
        self.m._run = lambda cmd, timeout=0: json.dumps({"MESSAGE": "Hotspot allowed", "__REALTIME_TIMESTAMP": "1"}) if cmd[0] == "journalctl" and "mmdvmhost.service" in cmd else ""
        self.m.reach_state = lambda host: {"text": "Reachable, 38 ms", "tone": "ok"}
        write(self.m.step_log("tools"), "== 12:00:00  Get the build tools\n$ apt-get update\n$ apt-get install -y g++\nSetting up g++\n")
        write(self.m.step_log("host"), "".join("c++ -c File%d.cpp\n" % n for n in range(60)))
        write(self.m.PROGRESS_PATH, "\u25b6 Building " + self.m._apt_bar(0.35) + "  file 31 of 85")
        write(os.path.join(self.m.BUILD_DIR, "x"), "")
        job = dict(self.m._job_blank(), action="install", running=True, pid=4, line="Auto: on, the line ran at 12.0 KB/s.", started=time.time() - 60, steps={"radio": "wait", "tools": "ok", "host": "run"})
        self.m.job_save(job)

        def stop():
            write(self.m.step_log("host"), "== 12:09:00  Stopped.\n")
            self.m.job_save(dict(job, running=False, pid=0, message="Stopped.", steps=dict(job["steps"], host="stop")))
            return 200, "Stopped."

        def spawn(action):
            shutil.rmtree(self.m.BUILD_DIR)
            write(self.m.step_log("reset"), "Removed the build folder\n")
            self.m.job_save(dict(self.m._job_blank(), action=action, ok=True, message="Reset done."))
        self.m.job_stop, self.m.job_spawn = stop, spawn
        out = self.browse(INSTALL_JS)
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["tab"], "tab-edit")
        self.assertEqual((out["slow"][0], out["slow"][2], out["slow"][5]), ("Auto", "On", "On"))
        self.assertTrue(out["slow"][1].endswith("it works as On. This time: on, the line ran at 12.0 KB/s."), out["slow"][1])
        self.assertTrue(out["slow"][3].startswith("Downloads only the files the build needs"), out["slow"][3])
        self.assertEqual((out["slow"][4], self.m.load_settings()["slow"]), ("Slow internet: On. It counts from the next download on.", "on"))
        self.assertTrue(out["top"])
        self.assertEqual(out["pills"], ["Waiting", "OK", "Running\u2026", "Not run", "Not run"])
        self.assertRegex(out["bar"], "File59.cpp\n\u25b6 Building \u2588+\u2591+ 35%  file 31 of 85$")
        self.assertLess(out["end"], 3)
        self.assertTrue(out["stays"])
        self.assertIn("Step 3 of 5.", out["msg"])
        self.assertEqual((out["resetoff"], out["emptyoff"]), (True, [True, True]))
        self.assertEqual(out["copy"], "DMR_1701_Gateway %s, step 2: Get the build tools, OK\n%s" % (self.m.VERSION, read(self.m.step_log("tools")).strip()))
        self.assertEqual(out["cmd"], "sudo sh -c 'apt-get update\napt-get install -y g++'")
        self.assertEqual(out["stopped"], ["Stopped", "== 12:09:00  Stopped."])
        self.assertIn(self.m.BUILD_DIR, out["ask"])
        self.assertIn("It keeps:\n\u2022 Your settings, networks and favorites", out["ask"])
        self.assertGreaterEqual(min(out["askbox"]), 8, out["askbox"])
        self.assertEqual(out["done"], ["Reset done.", "Removed the build folder"])
        name = "DMR_1701_Gateway " + self.m.VERSION
        self.assertEqual(out["resetcopy"], name + ", Reset\nRemoved the build folder")
        self.assertRegex(out["logcopy"][0], "^" + re.escape(name) + r", Radio log\n\d\d:\d\d:\d\d  Hotspot allowed$")
        self.assertEqual((out["empty"], out["terminals"], out["modes"]), (True, [True, True], False))
        for words in ("== Network states ==\nBrandMeister: Needs its password", "== Radio log ==\n", "Hotspot allowed", "== Networks log ==\nNo lines yet.", "== This page's log ==\n"):
            self.assertIn(words, out["logall"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_update_button_in_a_browser(self):
        self.m._check_session = lambda token, touch=True: True
        self.m._pid_is_job = lambda pid: bool(pid)
        self.fill()
        self.plug_in()
        self.installed()
        up = {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True}
        self.m.units_state = lambda: {name: dict(up) for name in self.m.shown_units()}
        self.m._run = lambda cmd, timeout=0: ""
        idle = dict(self.m._job_blank(), action="install", ok=True, commits={"net": self.m.PROGRAMS["net"]["commit"]})
        self.m.job_save(idle)
        asked = []

        def spawn(action):
            asked.append(action)
            self.m.job_save(dict(idle, action=action, ok=False, running=True, pid=4, started=time.time(), steps={"net": "run"}))

        def stop():
            self.m.job_save(dict(idle, action="update", ok=False))
            return 200, self.m.stop_text("update")
        self.m.job_spawn, self.m.job_stop = spawn, stop
        out = self.browse(UPDATE_JS)
        self.assertEqual((out["errors"], asked), ([], ["update"]))
        self.assertEqual((out["next"], out["name"]), (self.m.UPDATE_SAYS % "DMRGateway", "Update"))
        self.assertTrue(out["top"])
        self.assertIn("builds only what has a fix", out["ask"])
        self.assertGreaterEqual(min(out["askbox"]), 8, out["askbox"])
        self.assertIn("The programs that are installed now stay as they are.", out["stop"])

    def browse(self, script, **more):
        js = write(self.path("page.js"), script)
        arg = write(self.path("page.json"), json.dumps(dict(more, url="http://127.0.0.1:%d/" % self.httpd.server_address[1],
                                                            mod=os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or "")))
        r = subprocess.run(["node", js, arg], capture_output=True, text=True, timeout=100)
        self.assertEqual(r.returncode, 0, r.stderr[:2000])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        if out.get("skip"):
            self.skipTest(out["skip"])
        return out

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_notices_are_under_the_favorites(self):
        self.m._check_session = lambda token, touch=True: True
        self.installed()
        self.two()
        self.m.Watch.read = lambda watch, args: None
        self.m._gh_fetch_impl = lambda url, _limit, head=None: HOST_LIST
        self.m.save_favs({"favs": [{"num": "9050", "net": "TGIF", "label": "ECR"}, {"num": "31665", "net": "TGIF", "label": ""}]})
        out = self.browse(NOTES_JS, shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual(out["errors"], [])
        self.assertEqual(len(out["under"]), 7)
        for size in out["under"]:
            self.assertEqual(out["under"][size], [["toast", "next", "pend"], True, True, 0], size)
            self.assertEqual((size, out["seen"][size]), (size, True))
            self.assertEqual(out["after"][size], [True, ["pend"], [True, "tab-gateway"], "Another notice.", [], []], size)
            self.assertEqual(out["other"][size], [True, "none", False], size)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_radio_report_on_its_card(self):
        self.m._check_session = lambda token, touch=True: True
        self.installed()
        self.two()
        self.plug_in()
        self.m.Watch.read = lambda watch, args: None
        self.m._gh_fetch_impl = lambda url, _limit, head=None: HOST_LIST
        self.m.REPORT_PATH = self.path("report.json")
        views = {str(section): text for section, text in VIEWS.items()}
        full = json.dumps({"mono": time.monotonic(), "version": FIRMWARE, "views": views, "log": []})
        out = self.browse(REPORT_JS, full=full, path=self.m.REPORT_PATH, shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual(out["errors"], [])
        self.assertEqual((out["none"][0], out["none"][1]), ([], "The hotspot connection doesn't report battery or temperature. Check those on the radio."))
        self.assertEqual([row[0] for row in out["full"][0]], ["Firmware build", "Battery", "Hotspot last ended", "Radio last started", "Last crash", "Radio report"])
        self.assertRegex(out["full"][0][1][1], r"^Low, 18%, 7\.3 V, charging, [A-Z][a-z]{2} [0-9]{1,2}, [0-9]{2}:[0-9]{2}")
        self.assertEqual([row[2] for row in out["full"][0]], ["", "warn", "", "warn", "", ""])
        self.assertEqual(out["full"][1], "The battery is as it was when the hotspot started. To see it now, look on the radio.")
        self.assertIn("\nBattery: Low, 18%", out["copied"])
        self.assertEqual(out["wide"], {"1280": 0, "390": 0, "320": 0})

    def test_a_louder_voice_on_a_network(self):
        self.installed()
        self.two()
        self.current()
        self.net("TGIF 2", was="", address="tgif.network:62031", password="key-of-tgif")
        self.m.hotspot_apply(self.m.default_settings(), whole=True)
        self.calls.clear()
        level = lambda name, value: self.m.save_net({"action": "save", "was": name, "net": {"level": value}})
        levels = lambda: {net["name"]: net["level"] for net in self.m.load_settings()["nets"] if not self.m.bridge_of(net)}
        text = lambda: read(self.m.CONFIG_DIR, "DMRGateway.ini")
        self.assertNotIn("VoiceLevel", text())
        self.assertEqual(level("TGIF 2", 6), (200, "Your voice goes to TGIF 2 6 dB louder."))
        self.assertEqual((levels(), text().count("\nVoiceLevel=6\n")), ({"BrandMeister": 0, "TGIF": 6, "TGIF 2": 6}, 1))
        self.assertIn(("restart", "dmrgateway.service"), self.calls)
        self.net("TGIF 3", was="TGIF 2", address="tgif.network:62031", password="")
        self.net("TGIF 4", was="", address="tgif.network:62031", password="key-of-tgif")
        self.assertEqual(levels(), {"BrandMeister": 0, "TGIF": 6, "TGIF 3": 6, "TGIF 4": 6})
        for bad in (1, 12, "x", None, True):
            with self.assertRaises(self.m.SettingsError):
                level("BrandMeister", bad)
        with self.assertRaises(self.m.SettingsError):
            level("Gone", 3)
        self.assertEqual(level("TGIF", 0), (200, "Your voice goes to TGIF as it comes."))
        self.assertNotIn("VoiceLevel", text())
        change = lambda name, raw: self.m.save_net({"action": "save", "was": name, "net": {"help": raw}})
        helps = lambda: {net["name"]: self.m.help_sum(net["help"]) for net in self.m.load_settings()["nets"] if not self.m.bridge_of(net)}
        self.assertEqual(text().count("\nVoiceHelp=7\n"), 2)
        self.assertEqual(change("TGIF 3", {"auto": False}), (200, "Automatic level is off."))
        self.assertEqual((helps(), text().count("\nVoiceHelp=6\n")), ({"BrandMeister": 7, "TGIF": 6, "TGIF 3": 6, "TGIF 4": 6}, 1))
        self.net("TGIF 5", was="TGIF 4", address="tgif.network:62031", password="")
        self.assertEqual(helps()["TGIF 5"], 6)
        with self.assertRaises(self.m.SettingsError):
            change("Gone", {"auto": True})
        self.m.job_save(dict(self.m._job_blank(), commits={"net": "old"}))
        self.assertEqual(change("TGIF", {"auto": True})[1], "Saved. It works once DMRGateway is built again: press Update on the Install card, on the Edit tab.")
        self.assertEqual(level("BrandMeister", 9), (200, "Saved. It works once DMRGateway is built again: press Update on the Install card, on the Edit tab."))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_voice_slider_of_a_network(self):
        self.m._check_session = lambda token, touch=True: True
        self.installed()
        self.two()
        self.current()
        self.m.save_favs({"favs": [{"num": "91", "net": "BrandMeister", "label": "World"}]})
        out = self.browse(NET_VOICE_JS, shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["label"], "Your voice on TGIF")
        self.assertEqual(out["focus"], "Quieter pauses: Off")
        self.assertEqual(out["helps"], [["Automatic level: On true", "Quieter pauses: On true", "Loud word control: On true"], ["Automatic level: On true", "Quieter pauses: Off false", "Loud word control: On true"]])
        self.assertEqual(out["level"], [["As it comes", "+3 dB", "+6 dB", "+9 dB"], "As it comes", "+6 dB", "+6 dB", "+6 dB"])
        self.assertEqual(out["wide"], [0, 0])
        self.assertEqual([net["level"] for net in self.m.load_settings()["nets"][:2]], [0, 6])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_an_import_makes_one_card_of_two(self):
        self.m._check_session = lambda token, touch=True: True
        self.installed()
        self.two()
        self.net("TGIF 2", was="", address="tgif.network:62031", password="key-of-tgif")
        self.m.Watch.read = lambda watch, args: None
        self.m.HOSTS_LEAST = 3
        self.m._gh_fetch_impl = lambda url, _limit, head=None: HOST_LIST
        self.m.save_favs({"favs": [{"num": str(100 * n + i), "net": net, "label": "%s %d" % (net, i)} for n, net in ((1, "TGIF"), (2, "TGIF 2")) for i in range(1, 10)]})
        self.m.tune({"net": "TGIF 2", "tg": "203"})
        text = "[DMR_SERVERS]\nTGIF|x|tgif.network:62031|\nTGIF 2|x|tgif.network:62031|\n[DMR_TGIF]\nNew 1|110\n[DMR_TGIF_2]\nNew 2|210\nTGIF 1|101\n"
        out = self.browse(JOIN_JS, text=text, shots=os.environ.get("ASL_TEST_SHOTS", ""))
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["before"], [[["TGIF", 10, 9], ["TGIF 2", 10, 9]], ["TGIF 2", ["TGIF", "TGIF 2"], 9]])
        self.assertTrue(out["open"])
        self.assertEqual(out["after"], [[["TGIF", 20, 20]], False, True])
        self.assertEqual(out["shown"], ["TGIF", ["TGIF"], 20])
        self.assertIn("Added 2 favorites and 0 networks. TGIF 2 is the same network as TGIF, so its talkgroups are under TGIF. 1 was already here.", out["said"])
        self.assertEqual(out["rows"], ["%d %s" % (i + 1, row) for i, row in enumerate(
            ["TGIF %d %d" % (i, 100 + i) for i in range(1, 10)] + ["TGIF 2 %d %d" % (i, 200 + i) for i in range(1, 10)] + ["New 1 110", "New 2 210"])])
        self.assertEqual(out["wide"], {"1280": 0, "390": 0, "320": 0})
        self.assertIn("TGIF 2 3", out["tuned"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_a_handheld_that_is_not_on_tg_9_is_told(self):
        self.m._check_session = lambda token, touch=True: True
        self.installed()
        self.two()
        self.m.save_favs({"favs": [{"num": "9050", "net": "TGIF", "label": "ECR"}]})
        self.m.Watch.read = lambda watch, args: None
        states = []

        def key(to):
            for words in ("voice header from 1234567 to " + to, "end of voice transmission from 1234567 to %s, 0.1 seconds" % to):
                self.m.WATCH.feed("mmdvmhost.service", time.time(), "M: 2026-12-28 02:34:13.000 DMR Slot 2, received RF " + words)
        key("TG 5009050")
        for tg in ("23426", "9050"):
            self.m.tune({"net": "TGIF", "tg": tg})
            states.append(self.m.status_view())
            key("TG 5009050")
            states.append(self.m.status_view())
        key("TG 9")
        key("TG 5000777")
        states.append(self.m.status_view())
        key("TG 9")
        for pick in ({"net": "TGIF", "tg": "23426"}, {"off": True}):
            self.m.tune(pick)
            states.append(self.m.status_view())
        out = self.browse(ASTRAY_JS, states=states)
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["list"], [["TGIF", "1ECR"]] * 7)
        first = "Your handheld was last on TG 5009050. Change it to TG 9, then connect again or key up once."
        again = "Your handheld keyed up on TG 5009050, not on TG 9. %s Change the handheld to TG 9, then connect again or key up once."
        ready, stray = ["TG 9, slot 2", "Change it to TG 9", "dot ", 0], ["TG 5009050", "Change it to TG 9", "dot warn", 0]
        dialed = "say soft: The handheld last keyed TG 9050 ECR on TGIF. Go back to TG 9 for %s."
        self.assertEqual(out["seen"], [
            ["", *ready], [dialed % "TG 23426 on TGIF", *stray], ["", *ready], [dialed % "TG 9050 ECR on TGIF", *stray],
            ["say soft: The handheld last keyed TG 777 on TGIF. Go back to TG 9 for TG 9050 ECR on TGIF.", "TG 5000777", "Last keyed there", "dot ", 0],
            ["", "TG 9, slot 2", "Press Start, or key up once", "dot ", 0],
            ["say soft: Disconnected. This Pi plays nothing from the networks until you pick a talkgroup, or key up on one.", "TG 9, slot 2", "Press Start to tell TGIF to disconnect", "dot ", 0]])
        self.assertEqual(out["phone"], [
            ["TG 23426 on TGIF is picked. " + first, "say"], [again % "TG 23426 on TGIF has not started.", "say"], ["TG 9050 ECR on TGIF is picked. " + first, "say"],
            [again % "TG 9050 ECR on TGIF now comes out on TG 9, so the handheld may stay silent.", "say"],
            ["The handheld last keyed TG 777 on TGIF. Go back to TG 9 for TG 9050 ECR on TGIF.", "say soft"],
            ["TG 23426 on TGIF is picked. Connect again, or key up once on TG 9, to start it.", "say"],
            ["This Pi is silent now. Press Disconnect again, or key up once on TG 9, to tell TGIF to disconnect too.", "say"]])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_a_lost_handheld_shows_on_the_page(self):
        self.m._check_session = lambda token, touch=True: True
        self.installed()
        self.two()
        self.m.Watch.read = lambda watch, args: None
        up = {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True}
        self.m.units_state = lambda: {name: dict(up) for name in ("mmdvmhost.service", "dmrgateway.service", "dmrgate.service")}
        states = []

        def say(words):
            self.m.WATCH.feed("mmdvmhost.service", time.time(), "M: 2026-12-28 09:29:37.000 DMR Slot 2, " + words)
            states.append(self.m.status_view())
        say("received RF voice header from 1234567 to TG 9")
        say("RF voice transmission lost from 1234567 to TG 9, 1.1 seconds, BER: 7.0%")
        say("received network voice header from 9990 to TG 9")
        say("network watchdog has expired, 2.6 seconds, 55% packet loss, BER: 1.4%")
        say("received RF voice header from 1234567 to TG 9")
        say("received RF end of voice transmission from 1234567 to TG 9, 4.6 seconds, BER: 0.1%")
        out = self.browse(LOST_JS, states=states)
        text = ("If the handheld is near the DM-1701, its signal may be too strong: set it to its lowest power, move it farther away, or update RadioFoundry "
                "(a fix came on December 26, 2026). If it is far away, its signal may be too weak.")
        self.assertEqual((out["errors"], out["seen"]), ([], [
            ["", [], "Talking", "dot ok", False, 0],
            [text, [], "Signal lost", "dot warn", True, 0],
            [text, [], "Hears this call", "dot ok", True, 0],
            [text, [], "Signal lost", "dot warn", False, 0],
            [text, [], "Talking", "dot ok", False, 0],
            ["", [], "Leave it on this talkgroup", "dot ", False, 0]]))
        self.assertEqual(out["next"], [self.m.PLUG_SAYS] * 6)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_in_a_browser(self):
        self.m.hand_quiet, self.m.hand_ear = lambda secs: True, lambda: None
        self.m.Watch.restarted = lambda watch, began: None
        self.m._check_session = lambda token, touch=True: True
        self.older()
        self.m._gh_fetch_impl = unittest.mock.Mock(side_effect=self.m.GhRejected("no answer"))
        self.installed()
        write(self.m.step_log("host"), "$ make\n" + "Building one long line " * 30 + "\n")
        self.two()
        self.m.save_favs({"favs": self.m.settings_now()["favs"] + [{"num": "31665", "net": "TGIF", "label": "Mothership"}]})
        write(self.path("asl_dvs.conf"), "[DMR_SERVERS]\nTGIF|key-of-tgif|tgif.network:62031|\n[DMR_TGIF]\nFrom the node|4242\n")
        self.m.settings_now()["nets"][1]["node"] = "TGIF"
        up = {"found": True, "active": "active", "text": "Running 3 d 4 h", "tone": "ok", "enabled": True}
        self.m.units_state = lambda: {name: dict(up) for name in ("mmdvmhost.service", "dmrgateway.service", "dmrgate.service")}
        self.m.Watch.read = lambda watch, args: None
        self.m.WATCH.feed("mmdvmhost.service", time.time(), HEARD[3])
        self.m.WATCH.feed("dmrgateway.service", time.time(), "M: 2026-12-28 12:00:00.000 BrandMeister, Logged into the master successfully")
        self.m.reach_state = lambda host: {"text": "Reachable, 38 ms", "tone": "ok"}
        self.m.key_up = lambda _settings, number=9, whole=False, cut=False: sent.append(number) or True
        self.m.key_pick = lambda pick: (409, "Nothing was sent: TGIF is not signed in yet.") if pick["net"] == "TGIF" else self.m.KEYED.update(at=time.time()) or (200, "Keyed up.")
        sent = []
        out = self.browse(PAGE_JS)
        self.assertEqual(out["errors"], [])
        self.assertEqual({k: v for k, v in out["spill"].items() if v}, {})
        self.assertEqual({k: v for k, v in out["wide"].items() if v > 0}, {})
        for size, edges in list(out["dialog"].items()) + [("toast", out["toast"]), ("over", out["over"])]:
            self.assertGreaterEqual(min(edges), 8, (size, edges))
        self.assertIn("satellite segment", out["sat"])
        self.assertIn("Outside the satellite segments", out["fine"])
        self.assertEqual((out["typed"], out["undone"], out["saved"]), ("146.550", "433.550", 0))
        self.assertEqual(out["first"], "tab-gateway")
        self.assertIn("3112345", out["air"])
        self.assertEqual([text.split("TG 9")[0] for text in out["path"][:1]], ["Your handheld"])
        self.assertEqual((out["tuned"], out["typedtg"], sent), ("Nothing was sent: TGIF is not signed in yet.", "Keyed up.", []))
        self.assertTrue(out["pend"])
        self.assertEqual(out["off"][0], "Disconnected. This Pi plays nothing from the networks until you pick a talkgroup, or key up on one.")
        self.assertIn("1 of 2 networks signed in, silent until you pick a talkgroup", out["off"][1])
        self.assertIn("Transmit is off", out["tx"])
        self.assertIn("1 of 2 networks signed in, BrandMeister is quiet", out["quiet"])
        self.assertTrue(out["gap"][0] and out["gap"][1] >= 0, out["gap"])
        self.assertEqual(out["lists"], [["BrandMeister", "1USA", "2North America", "3Worldwide", "4Parrot (echo test)"], ["TGIF", "1Mothership"], ["TGIF", "1Mothership"]])
        self.assertEqual((out["favrows"], out["favstay"]), ([10, 1, 1, True, False, "visible"], 40))
        self.assertEqual(out["clear"], [True, True, True])
        self.assertEqual((out["start"], out["above"], out["listopen"]), (["Keyed up.", "Start", True], [True, True, True], True))
        self.assertEqual(out["name"], ["Give it a name, then press Save.", "BrandMeister favorite 5, name"])
        self.assertEqual(out["dirty"], ["Favorites not saved yet.", False, "sticky"])
        self.assertEqual(out["moved"], "Move BrandMeister favorite 4 up")
        self.assertEqual(out["shut"], ["eds-TGS-BrandMeister"])
        self.assertEqual((out["nonum"], out["spot"]), ("No number on TGIF needs its talkgroup number.", "TGIF favorite 3, talkgroup number"))
        bm = ["North America 93", "Worldwide 91", "Texas 3148", "Parrot (echo test) 9990#"]
        self.assertEqual(out["kept"], [bm, ["Mothership 31665", " 5009050"]])
        self.assertTrue(out["under"])
        self.assertEqual(out["row"], {width: [["Start", "Disconnect", "Transmit off"], True, True] for width in ("320", "390", "768", "1280")})
        self.assertEqual(out["folds"], [[["Show", "false", False]] * 19, [["Hide", "true", True]] * 19] * 4)
        self.assertEqual(out["lines"][:2], ["433.550 MHz, color code 3, N0CALL, 1234567-07", "Not plugged in"])
        copied = out["lines"][2].split("\n")
        self.assertEqual((copied[:1], len(copied) - 1), (["DMR_1701_Gateway %s, DM-1701" % self.m.VERSION], out["lines"][3]))
        self.assertIn("Connection: Not plugged in", copied)
        self.assertEqual(out["held"], ["Save your favorites first, or press Reload to drop the changes."] * 2)
        self.assertEqual(out["saves"], [[[name, done, True] for name in ("BrandMeister", "TGIF", "DMR2YSF", "DMR2NXDN", "DMR2P25", "DMR2DSTAR", "DMR2M17")] for done in (False, True)])
        self.assertEqual(out["esaid"], "Saved as TG 9050. 5009050 is its number on the handheld.")
        self.assertEqual(out["names"], [bm, ["Mothership 31665", "TG 9050 9050"], "7 networks, 6 favorites: 4 on BrandMeister, 2 on TGIF."])
        self.assertEqual(out["flat"], ["BrandMeister North America", "BrandMeister Worldwide", "BrandMeister Texas", "BrandMeister Parrot (echo test)", "TGIF Mothership", "TGIF TG 9050"])
        self.assertEqual((out["stays"], out["open"]), ("Mothership now", [False, True]))
        self.assertEqual(out["renamed"], [["Mothership now 31665", "TG 9050 9050"], "Favorites not saved yet.", True])
        self.assertEqual(out["reloaded"], ["Mothership 31665", "TG 9050 9050"])
        self.assertEqual(out["hid"], [False, "false", "Show"])
        self.assertEqual(out["rows"], [20, "TGIF favorite 11, name", 10])
        shared = " %s is on the same server, so they share this prefix and one sign-in."
        self.assertEqual(out["same"], [["5", "5", shared % "TGIF"], ["0", "0"], ["1234689101112131415", "8", " 5 is kept for TGIF and 7 for DMR2YSF."], "Saved.", ["12345689101112131415", "8", shared % "TGIF 2"]])
        self.assertEqual(out["twin"], "Signing in, prefix 5, 0 favorites, shares TGIF's sign-in")
        self.assertEqual((out["prefix"], out["most"], out["nopass"]), ("8", "passw0rd", "Type the hotspot password for FreeDMR."))
        self.assertEqual(out["pw"], ["secret-word", "text", "off", 0, "Type the password, or press Forget password."])
        self.assertEqual(out["file"], "Added 1 favorite and 0 networks.")
        self.assertEqual(out["from"], [True, "Signing in, prefix 5, 2 favorites, from Node Controller"])
        self.assertEqual(out["copied"], "Added 1 favorite and 0 networks.")
        self.assertEqual(out["said"], "The DM-1701 covers 136-174 and 400-480 MHz.")
        self.assertEqual(out["mine"], ["KA1QRM Pat | Worldwide TG 91, BrandMeister | Now", "W4QSO Pat | Mothership TG 31665, TGIF | 0:21"])
        self.assertEqual(len(out["all"]), 6)
        self.assertIn("DL9XYZ Pat | TG 26229 BrandMeister | 0:05", out["all"])
        self.assertIn("Connect to TG 91?", out["asked"])
        self.assertEqual(out["connected"], "Nothing was sent: TGIF is not signed in yet.")
        self.assertEqual(out["shown"], ["BrandMeister", "TGIF", "TGIF", "TGIF", "BrandMeister"])
        self.assertEqual(out["nothing"], self.m.NO_RESET)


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
        self.peers = set()
        self.logins = 0
        self.on = True

    def run(self):
        while self.on:
            try:
                data, peer = self.sock.recvfrom(2048)
            except (socket.timeout, OSError):
                continue
            self.peer = peer
            self.peers.add(peer)
            if data.startswith(b"RPTL"):
                self.logins += 1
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


class Start(Base):
    def setUp(self):
        super().setUp()
        self.two()
        self.m.Watch.read = lambda watch, args: None
        self.quiet = []
        self.m.hand_quiet = lambda secs: self.quiet.pop(0) if self.quiet else True
        self.m.hand_ear = lambda: None
        self.restarted, self.m.Watch.restarted = self.m.Watch.restarted, lambda watch, began: None
        self.m.time = unittest.mock.Mock(wraps=time, sleep=lambda secs: None)
        self.m.KEY_WAIT = -1
        self.sent = []
        self.on = "active"
        self.m.units_state = lambda: {name: {"active": self.on} for name in ("mmdvmhost.service", "dmrgateway.service")}
        restart = self.m.networks_restart
        self.m.networks_restart = lambda rooms=True: setattr(self.m.WATCH, "net_since", time.time() + 1) or restart(rooms)

    def pick(self, net="TGIF", tg="9050"):
        self.installed()
        self.m.tune({"net": net, "tg": tg})
        self.m.key_up = lambda _settings, number=9, whole=False, cut=False: self.sent.append(number) or True

    def says(self, unit, words):
        self.m.WATCH.feed(unit, time.time(), "M: 2026-12-28 12:00:00.000 " + words)

    def signed_in(self):
        for net in ("BrandMeister", "TGIF"):
            self.says("dmrgateway.service", net + ", Logged into the master successfully")

    def key(self, to, kind="received RF", end=True):
        for words in ("voice header from 1234567 to " + to, "end of voice transmission from 1234567 to %s, 0.1 seconds" % to)[:1 + end]:
            self.says("mmdvmhost.service", "DMR Slot 2, %s %s" % (kind, words))

    def refused(self, why, code=409):
        got = self.m.start({})
        self.assertEqual(got[0], code, got)
        self.assertIn(why, got[1])
        self.assertEqual(self.sent, [])

    def test_it_says_why_it_does_not_send(self):
        self.refused("Install the hotspot programs first")
        self.installed()
        self.refused("Pick a talkgroup first.")
        self.pick(tg="9")
        self.refused("TG 9 itself")
        self.pick()
        self.refused("TGIF is not signed in yet")
        self.signed_in()
        self.on = "inactive"
        self.refused("Transmit is off")
        self.on = "active"
        with self.m.KEY_LOCK:
            self.refused("already on its way")
        self.assertTrue(self.m.status_view()["tune"]["pending"])
        self.key("TG 9", "received network", end=False)
        self.refused("Someone is talking")
        self.key("TG 777", end=False)
        self.m.tune({"off": True})
        self.refused("Someone is talking")

    def test_a_call_on_another_talkgroup_does_not_hold_you(self):
        self.pick()
        self.signed_in()
        self.key("TG 9", "received network", end=False)
        for body, said in (({"off": True}, "The disconnect is sent to TGIF."), ({"net": "TGIF", "tg": "31665"}, "Keyed up on TG 31665 on TGIF for you. Leave the handheld on TG 9 to hear it.")):
            self.m.tune(body)
            self.assertEqual(self.m.start({}), (200, said))

    def cycle(self, **body):
        self.sent.clear()
        self.calls.clear()
        self.m._systemctl = lambda *args, timeout=0: self.sent.append(args[0]) or done()
        code, said = self.m.tune_cycle(dict(body, key=True))
        return code, said, [step for step in self.sent if step != "show"]

    def test_a_tune_is_disconnect_switch_and_key_up_in_one_press(self):
        self.pick()
        self.signed_in()
        self.assertEqual(self.cycle(net="TGIF", tg="9050"), (200, "Keyed up on TG 9050 on TGIF for you. Leave the handheld on TG 9 to hear it.", [5004000, 9]))
        self.assertEqual(self.cycle(net="BrandMeister", tg="91"), (200, "Keyed up on TG 91 on BrandMeister for you. Leave the handheld on TG 9 to hear it.", [5004000, "restart", 4000, 9]))
        self.assertEqual(self.cycle(net="BrandMeister", tg="3100")[2], ["restart", 4000, 9])
        self.assertEqual(self.cycle(net="TGIF", tg="31665")[2], [4000, "restart", 5004000, 9])
        self.assertEqual(self.cycle(off=True), (200, "The disconnect is sent to TGIF.", ["restart", 9]))
        self.assertEqual(self.cycle(net="BrandMeister", tg="91")[2], ["restart", 4000, 9])
        self.assertFalse(self.m.status_view()["tune"]["pending"])

    def test_a_network_the_handheld_used_is_left_too(self):
        self.pick()
        self.net("FreeDMR", password=WORD, prefix=8)
        self.signed_in()
        self.says("dmrgateway.service", "FreeDMR, Logged into the master successfully")
        self.cycle(net="TGIF", tg="9050")
        self.key("TG 91")
        self.assertTrue(self.m.keep_net())
        self.assertEqual(self.cycle(net="FreeDMR", tg="777")[2], [4000, "restart", 5004000, 8004000, 9])
        self.assertEqual(self.cycle(net="FreeDMR", tg="778")[2], ["restart", 8004000, 9])

    def test_a_tune_that_can_t_key_up_is_still_a_pick(self):
        self.pick()
        self.signed_in()
        for body in ({"net": "TGIF", "tg": "x"}, {"net": "No such", "tg": "91"}, {"net": None, "tg": "91"}, {"net": ["TGIF"], "tg": "91"}):
            with self.assertRaises(self.m.SettingsError):
                self.cycle(**body)
            self.assertEqual(self.sent, [])
        with self.m.KEY_LOCK:
            self.assertEqual(self.cycle(net="TGIF", tg="91"), (409, "A start is already on its way.", []))
        self.on = "inactive"
        self.assertEqual(self.cycle(net="TGIF", tg="91"), (200, "TG 91 is picked. Press Start, or key up once on TG 9, to start it.", ["restart"]))
        self.on = "active"
        self.m.WATCH.nets.clear()
        self.assertEqual(self.cycle(net="BrandMeister", tg="91")[::2], (409, ["restart"]))
        self.assertEqual(self.m.tune_now(self.m.settings_now())["tg"], "91")
        self.sent.clear()
        self.assertEqual((self.m.tune_cycle({"net": "TGIF", "tg": "9050"})[0], self.sent), (200, ["restart"]))

    def test_a_talkgroup_that_is_busy_already_is_connected(self):
        self.pick()
        self.signed_in()
        self.m.networks_restart = lambda: self.key("TG 9", "received network", end=False) or ""
        self.assertEqual(self.cycle(net="TGIF", tg="31665")[:2], (200, "TG 31665 on TGIF is connected. Someone is talking on it now."))

    def test_a_disconnect_silences_this_pi_until_a_talkgroup_is_used(self):
        self.pick()
        self.signed_in()
        self.m.tune({"off": True})
        quiet = lambda: [net["quiet"] for net in self.m.status_view()["nets"] if not self.m.bridge_named(net["name"])]
        self.assertEqual((quiet(), self.m.status_view()["tune"]["silent"]), ([True, True], True))
        self.assertTrue(self.m.look(self.m.load_settings()).silent)
        self.assertIn("\nNetwork in use: none, disconnected\n", self.m.log_view("all"))
        self.key("TG 9")
        self.assertFalse(self.m.keep_net())
        self.assertEqual(self.m.start({}), (200, "The disconnect is sent to TGIF."))
        self.assertEqual((quiet(), self.m.status_view()["tune"]["pending"]), ([True, True], False))
        self.key("TG 5000777")
        self.assertTrue(self.m.keep_net())
        self.assertEqual((quiet(), self.m.status_view()["tune"]["silent"]), ([True, False], False))
        self.m.tune({"off": True})
        self.m.tune({"net": "TGIF", "tg": "31665"})
        self.assertEqual(quiet(), [True, False])

    def test_one_network_alone_is_silenced_and_brought_back_too(self):
        self.pick("BrandMeister", "91")
        self.net("TGIF", on=False)
        self.m.tune({"off": True})
        self.assertEqual(self.m.net_rules(*self.m.look(self.m.settings_now()).links[0], self.m.tune_now(self.m.settings_now()), True)[0], ("TGRewrite", QUIET.partition("=")[2]))
        self.assertIn(QUIET, read(self.m.CONFIG_DIR, "DMRGateway.ini"))
        self.key("TG 3100")
        self.assertTrue(self.m.keep_net())
        self.assertNotIn(QUIET, read(self.m.CONFIG_DIR, "DMRGateway.ini"))

    def test_a_pick_is_started(self):
        self.pick()
        self.signed_in()
        self.calls.clear()
        self.assertTrue(self.m.status_view()["tune"]["pending"])
        self.assertEqual(self.m.start({}), (200, "Keyed up on TG 9050 on TGIF for you. Leave the handheld on TG 9 to hear it."))
        self.assertEqual((self.sent, self.calls, self.m.status_view()["tune"]["pending"]), ([5004000, 9], [], False))
        self.pick(tg="31665")
        self.assertTrue(self.m.status_view()["tune"]["pending"])
        self.pick("BrandMeister", "91")
        self.m.start({})
        self.pick("BrandMeister", "9990#")
        self.m.start({})
        self.assertEqual(self.sent, [5004000, 9, 4000, 9, 9])
        self.m.tune({"net": "TGIF", "tg": "31665"})
        self.m.tune({"off": True})
        self.assertEqual(self.m.start({}), (200, "The disconnect is sent to TGIF."))

    def test_the_pick_s_network_is_brought_back_first(self):
        self.pick()
        self.signed_in()
        self.key("TG 91")
        self.assertTrue(self.m.keep_net())
        self.assertEqual(self.m.open_net(self.m.settings_now()), "BrandMeister")
        self.calls.clear()
        self.assertEqual(self.m.start({})[0], 200)
        self.assertEqual((self.m.open_net(self.m.settings_now()), self.calls), ("TGIF", [("restart", "dmrgateway.service")]))
        self.assertFalse(self.m.keep_net())
        self.assertEqual([call["tg"] for call in (self.m.status_view()["tune"],)], ["9050"])

    def test_it_waits_for_the_sign_in_and_drops_an_old_pick(self):
        self.pick()
        self.m.KEY_WAIT = 20
        naps = []

        def nap(_secs):
            naps.append(1)
            if len(naps) == 3:
                self.signed_in()
        self.m.time.sleep = nap
        self.assertEqual(self.m.start({})[0], 200)
        self.assertEqual((naps[:3], self.sent), ([1, 1, 1], [5004000, 9]))
        self.sent.clear()
        self.pick(tg="31665")
        self.m.WATCH.nets.clear()
        self.m.time.sleep = lambda _secs: self.m.tune({"net": "BrandMeister", "tg": "91"})
        self.refused("The pick changed")

    def test_a_call_to_another_network_is_waited_out(self):
        self.pick()
        self.signed_in()
        self.m.KEY_WAIT = 20
        late = [0]
        self.m.time = unittest.mock.Mock(wraps=time, sleep=lambda secs: late.append(late.pop() + secs), time=lambda: time.time() + late[0])

        def waited(send, sent):
            late[0] = self.m.WATCH.net_since = 0
            self.sent.clear()
            self.assertEqual(send()[0], 200)
            self.assertEqual(self.sent, sent)
            return late[0]
        self.assertLess(waited(lambda: self.m.start({}), [5004000, 9]), 1)
        self.key("TG 4000")
        self.assertTrue(10.4 < waited(lambda: self.m.start({}), [5004000, 9]) < 12)
        self.key("TG 5031665")
        self.assertLess(waited(lambda: self.m.start({}), [5004000, 9]), 1)
        self.key("TG 4000")
        self.assertTrue(10.4 < waited(lambda: self.m.tune_cycle({"net": "BrandMeister", "tg": "91", "key": True}), [5004000, 4000, 9]) < 13)
        self.m.WATCH.net_since = late[0] = 0
        self.key("TG 5004000")
        self.m.KEY_WAIT = -1
        self.assertEqual(self.m.start({}), (409, "Nothing was sent: another network was in use until just now. Press Start again."))
        self.m.WATCH.net_since = time.time() + 1
        self.assertEqual(self.m.start({})[0], 200)

    def test_a_send_that_fails_is_told(self):
        self.pick()
        self.signed_in()

        def no(_settings, _number=9, _whole=False, _cut=False):
            raise PermissionError(1, "Operation not permitted")
        self.m.key_up = no
        self.refused("could not be sent", 500)
        self.assertTrue(self.m.status_view()["tune"]["pending"])

    def test_a_handheld_that_keys_up_ends_the_page_s_own_key_up(self):
        self.pick()
        self.signed_in()
        self.m.KEYS.clear()
        hits = []
        self.m.key_up = lambda _settings, number=9, whole=False, cut=False: hits.append((number, whole))
        self.assertEqual(self.m.start({}), (200, "Your handheld keyed up, so this page stopped its own key-up. On TG 9 the handheld connects TG 9050 on TGIF by itself."))
        self.assertEqual((hits, list(self.m.KEYS), self.m.OFFS), ([(5004000, False)], ["TGIF"], {}))
        self.assertTrue(self.m.status_view()["tune"]["pending"])
        self.assertIn("Start: the handheld keyed up, so this page stopped its own key-up on TGIF", self.m.log_view("page"))
        self.assertNotIn("Disconnect sent", self.m.log_view("page"))
        self.m.tune({"off": True})
        self.signed_in()
        self.assertEqual(self.m.start({}), (200, "Your handheld keyed up, so this page stopped its own key-up. On TG 9 the handheld sends the disconnect by itself."))
        self.assertEqual((hits[1:], self.m.OFFS), ([(9, False)], {}))

    def ends(self):
        gate, host = (socket.socket(socket.AF_INET, socket.SOCK_DGRAM) for _ in range(2))
        for sock in (gate, host):
            self.addCleanup(sock.close)
            sock.bind(("127.0.0.1", 0))
            sock.settimeout(3)
        self.m.HOST_UDP, self.m.GATE_UDP = host.getsockname()[1], gate.getsockname()[1]
        return gate, host

    def test_the_disconnect_waits_for_the_handheld(self):
        self.pick()
        self.signed_in()
        self.m.start({})
        self.sent.clear()
        busy = [3]

        def key_up(_settings, number=9, cut=False):
            if number == 5004000 and busy[0]:
                busy[0] -= 1
                return False
            self.sent.append(number)
            return True
        self.m.key_up = key_up
        self.current()
        self.quiet[:] = [False, False]
        self.assertEqual(self.m.tune_cycle({"net": "BrandMeister", "tg": "91", "key": True})[0], 200)
        self.assertIn("Your handheld keyed up. The disconnect to TGIF waits until it stops.", self.m.log_view("page"))
        end = time.time() + 10
        while 5004000 not in self.sent and time.time() < end:
            time.sleep(0.02)
        self.assertEqual((sorted(self.sent), busy), ([9, 4000, 5004000], [0]))
        while self.m.KEY_LOCK.locked() and time.time() < end:
            time.sleep(0.02)
        self.assertIn("TGIF", self.m.OFFS)
        self.assertFalse(self.m.LATE.is_set())
        for late, turn in ((False, False), (True, True)):
            self.m.KEY_LOCK.acquire()
            (self.m.LATE.set if late else self.m.LATE.clear)()
            threading.Timer(0.3, self.m.KEY_LOCK.release).start()
            self.assertIs(self.m.key_turn(), turn)
            time.sleep(0 if turn else 0.5)
        self.m.LATE.clear()
        self.m.KEY_LOCK.release()
        self.sent.clear()
        nets = {net["name"]: net for net in self.m.settings_now()["nets"]}
        self.m.leave_late([nets["BrandMeister"]])
        self.assertEqual(self.sent, [])
        self.m.leave_late([dict(nets["TGIF"], name="Gone"), nets["TGIF"]])
        self.assertEqual(self.sent, [5004000])

    def test_an_old_gateway_program_gets_no_late_disconnect(self):
        self.pick()
        self.signed_in()
        self.m.start({})
        self.sent.clear()
        self.assertFalse(self.m.slot_opens())
        self.m.key_up = lambda _settings, number=9, cut=False: self.sent.append(number) or number != 5004000
        self.m.hand_keyed = lambda *_: b"DMRD"
        with unittest.mock.patch.object(self.m, "leave_late") as late:
            self.assertEqual(self.m.tune_cycle({"net": "BrandMeister", "tg": "91", "key": True})[0], 200)
            self.assertEqual(self.sent.count(5004000), 1)
            net = self.m.find_net(self.m.settings_now()["nets"], "TGIF")
            with unittest.mock.patch.object(self.m, "leave_net", lambda *_: ([net], [])):
                self.assertEqual(self.m.tune_cycle({"net": "BrandMeister", "tg": "91", "key": True})[0], 200)
            late.assert_not_called()
        self.assertIn("Your handheld keyed up, so the disconnect to TGIF was not sent. Press Update on the Install card", self.m.log_view("page"))

    def test_a_current_gateway_program_needs_no_long_wait_after_a_disconnect(self):
        now, naps = time.time(), []
        seen = {"now": None, "net_since": now - 100, "calls": [{"way": "in", "to": "TG 5004000", "at": now - 2, "secs": 1}]}
        use = self.m.look(self.m.settings_now())
        for current, waits in ((False, self.m.RF_HOLD - 1), (True, 0)):
            if current:
                self.current()
            self.assertIs(self.m.slot_opens(), current)
            self.assertAlmostEqual(self.m.slot_held(use, "BrandMeister", seen), waits, delta=0.5)
            self.assertAlmostEqual(self.m.slot_held(use, "BrandMeister", seen, False), self.m.RF_HOLD - 1, delta=0.5)
            nap = types.SimpleNamespace(time=time.time, sleep=naps.append)
            with unittest.mock.patch.multiple(self.m, time=nap, signed_in=lambda *_: True, send_off=lambda *_: True):
                self.assertEqual(self.m.leave_rest([{"name": "TGIF"}]), [])
        self.assertEqual(naps, [self.m.RF_HOLD, 0.4])
        self.sent.clear()
        nets = {net["name"]: net for net in self.m.settings_now()["nets"]}
        asked = []
        self.m.hand_quiet = lambda secs: asked.append(secs) or self.m.OFFS.update(TGIF=time.time() + 1) or True
        self.m.leave_late([nets["TGIF"]])
        self.assertEqual((asked, self.sent), ([2], []))

    def test_a_handheld_between_the_disconnect_and_the_switch(self):
        ears = []

        def ear():
            ears.append(unittest.mock.MagicMock())
            ears[-1].__bool__.return_value = True
            return ears[-1]
        self.m.hand_ear = ear
        self.current()
        for quiet, heard, offs in (([False], b"", 2), ([], b"DMRD", 2), ([], b"", 1)):
            self.m.hand_keyed = lambda sock, ours, wait, heard=heard: heard
            self.m.OFFS.clear()
            self.m.KEYS.clear()
            self.pick()
            self.signed_in()
            self.m.start({})
            self.sent.clear()
            self.quiet[:] = quiet
            self.assertEqual(self.m.tune_cycle({"net": "BrandMeister", "tg": "91", "key": True})[0], 200)
            self.assertEqual((self.sent.count(5004000), self.quiet), (offs, []), (quiet, heard))
            self.assertTrue(all(ear.__exit__.called for ear in ears))
        self.assertEqual(len(ears), 2)

    def test_a_restart_waits_for_the_new_sign_in(self):
        self.pick()
        self.m.Watch.restarted = self.restarted
        signed = lambda: self.m.signed_in(self.m.settings_now(), "TGIF")
        self.signed_in()
        self.assertTrue(signed())
        self.m.WATCH.net_since = 0
        self.assertEqual(self.m.networks_restart(), "")
        self.assertTrue(signed())
        self.m.WATCH.net_since = 0
        self.m.WATCH.restarted(time.time())
        self.assertFalse(signed())
        self.signed_in()
        self.assertTrue(signed())
        self.m.WATCH.restarted(self.m.WATCH.net_since - 1)
        self.assertTrue(signed())

    @unittest.skipUnless(os.geteuid() == 0, "needs root")
    def test_a_handheld_that_was_first_is_handed_over(self):
        gate, host = self.ends()
        gate.settimeout(0.4)
        self.m.time = time
        for kind, cut, sent in ((0x03, True, [0x03, 0x04, 0x22, 0x21]), (0x05, True, [0x05, 0x10, 0x22, 0x21]), (0x03, False, [0x03, 0x21]), (0x21, True, [0x21])):
            hand = threading.Timer(0.04, host.sendto, (dmrd(3101234, 5000777, kind=kind, count=77, voice=RF_HEAD), ("127.0.0.1", self.m.GATE_UDP)))
            hand.start()
            self.assertIs(self.m.key_up(self.m.settings_now(), cut=cut), False)
            got = []
            with contextlib.suppress(OSError):
                while True:
                    got.append(gate.recv(2048))
            self.assertEqual([data[15] & 0x3F for data in got], sent)
            self.assertEqual({(data[5:8], data[16:20]) for data in got}, {((3101234).to_bytes(3, "big"), b"\x11\x22\x33\x44")})

    @unittest.skipUnless(os.geteuid() == 0, "needs root")
    def test_the_key_up_listens_for_the_handheld(self):
        gate, host = self.ends()
        ours, hand, theirs = [], [], b"\x11\x22\x33\x44"
        self.m.time = time

        def follow(kind, after, back=False):
            ours.clear()
            hand.clear()
            while True:
                try:
                    data = gate.recv(2048)
                except OSError:
                    return
                if data[16:20] == theirs:
                    hand.append(data)
                else:
                    ours.append((data[4], data[15] & 0x3F))
                    if len(ours) == after:
                        (gate if back else host).sendto(dmrd(3101234, 5000777, kind=kind, count=77, voice=RF_HEAD), ("127.0.0.1", host.getsockname()[1] if back else self.m.GATE_UDP))
        gate.settimeout(0.4)
        for kind, after, back, done, count in ((0x21, 5, False, False, 6), (0x03, 1, False, False, 2), (0x10, 19, False, False, 20), (0x21, 20, False, True, 20), (0x23, 5, False, True, 20),
                                               (0x22, 5, False, True, 20), (0x21, 5, True, True, 20)):
            run = threading.Thread(target=follow, args=(kind, after, back))
            run.start()
            began = time.time()
            self.assertIs(self.m.key_up(self.m.settings_now()), done, (kind, after, back))
            self.assertGreater(time.time() - began, 0.06 * after - 0.05 if not done else 1.2)
            run.join()
            self.assertEqual((ours[0], ours[-1], [number for number, _kind in ours]), ((0, 0x21), (count - 1, 0x22), list(range(count))), (kind, after, back))
            self.assertEqual(hand[1:], [] if done else [dmrd(3101234, 5000777, count=77, voice=RF_HEAD if kind == 0x21 else bytes.fromhex(self.m.KEY_HEAD))])
        over = threading.Event()

        def hold():
            while not over.wait(0.06):
                host.sendto(dmrd(1234567, 9, kind=0x02), ("127.0.0.1", self.m.GATE_UDP))
        talk = threading.Thread(target=hold, daemon=True)
        talk.start()
        run = threading.Thread(target=follow, args=(0x23, 99))
        run.start()
        self.assertIs(self.m.key_up(self.m.settings_now()), False)
        over.set()
        run.join()
        self.assertEqual(ours, [])

    @unittest.skipUnless(os.geteuid() == 0, "needs root")
    def test_the_key_up_comes_from_the_hotspot_s_own_port(self):
        gate, _host = self.ends()
        self.m.key_up(self.m.settings_now())
        got = [gate.recvfrom(2048) for _ in range(20)]
        self.assertEqual({peer for _data, peer in got}, {("127.0.0.1", self.m.HOST_UDP)})
        self.assertEqual({(len(data), data[:4], data[5:15]) for data, _peer in got},
                         {(55, b"DMRD", (1234567).to_bytes(3, "big") + (9).to_bytes(3, "big") + (123456707).to_bytes(4, "big"))})
        self.assertEqual([data[4] for data, _peer in got], list(range(20)))
        self.assertEqual([data[15] for data, _peer in got], [0xA1] + [0x90, 0x81, 0x82, 0x83, 0x84, 0x85] * 3 + [0xA2])
        self.assertEqual(len({data[16:20] for data, _peer in got}), 1)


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
    def program(self, unit, *cmd, **more):
        run = subprocess.Popen(cmd, **more, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(run.stdout.close)
        self.addCleanup(run.wait)
        self.addCleanup(run.kill)
        threading.Thread(target=self.follow, args=(unit, run.stdout), daemon=True).start()
        return run

    def ports(self, count):
        out = []
        while len(out) < count:
            port = 10000 + (os.getpid() * 100 + next(PORTS)) % 22000
            with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp, socket.socket(socket.AF_INET, socket.SOCK_STREAM) as tcp:
                udp.bind(("0.0.0.0", port))
                tcp.bind(("0.0.0.0", port))
                out.append(port)
        return out

    def server(self, word):
        master = Master(word)
        master.start()
        self.addCleanup(master.sock.close)
        self.addCleanup(master.join)
        self.addCleanup(setattr, master, "on", False)
        return master

    def gateway(self, word, host_port=0, pick=None, dialed="", lost=False, twin="", typed=None, more=(), level=0):
        self.two()
        self.current()
        self.master, self.second = self.server(word), self.server("key-of-tgif")
        host = None
        if not host_port:
            host = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.addCleanup(host.close)
            host.bind(("127.0.0.1", 0))
            host.settimeout(10)
            host_port = host.getsockname()[1]
        gate = self.ports(1)[0]
        self.m.HOST_UDP, self.m.GATE_UDP = host_port, gate
        s = self.m.settings_now()
        for net, master in zip(s["nets"], (self.master, self.second)):
            net["address"] = "localhost:%d" % master.port
        s["nets"][0]["level"] = level
        if twin:
            s["nets"].append(dict(s["nets"][1], name=twin))
        s["nets"][2:2] = [dict(s["nets"][1], name="Net %d" % prefix, address="localhost:%d" % master.port, prefix=prefix) for prefix, master in more]
        if lost:
            s["nets"][1]["address"] = "not-there.invalid:62031"
        if pick:
            s["tunes"] = [dict(zip(("net", "tg"), pick), at=time.time())]
            s["open"] = dialed
        if typed:
            s["edits"] = self.m.ini_diff("DMRGateway.ini", self.m.ini_page("DMRGateway.ini", s), typed(self.m.file_text("DMRGateway.ini", s)))
        self.m.write_hotspot_files(s)
        path = os.path.join(self.m.CONFIG_DIR, "DMRGateway.ini")
        text = read(path)
        for name in ("Timeout=10", "RFTimeout=10", "NetTimeout=7"):
            self.assertIn("\n" + name + "\n", text)
        write(path, text.replace("RFTimeout=10", "RFTimeout=1").replace("NetTimeout=7", "NetTimeout=1"))
        self.began = time.time()
        self.gate_run = self.program("dmrgateway.service", GATEWAY, path)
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
        end, done = time.time() + limit, what()
        while time.time() < end and not done:
            time.sleep(0.05)
            done = what()
        self.assertTrue(done, "\n".join(self.lines[-25:]))

    def wait_net(self, state):
        end = time.time() + 30
        nets = self.m.WATCH.nets
        while time.time() < end and (nets.get("BrandMeister", {}).get("state") != state or "TGIF" not in nets):
            time.sleep(0.05)
            nets = self.m.WATCH.nets
        self.assertEqual((nets["BrandMeister"]["state"], nets["TGIF"]["state"]), (state, "ok"), nets)

    def heard(self, master, src=1234567, private=False):
        end = time.time() + 3
        while time.time() < end:
            for data in list(master.seen):
                if int.from_bytes(data[5:8], "big") == src and bool(data[15] & 0x40) == private:
                    master.seen.clear()
                    return int.from_bytes(data[8:11], "big")
            time.sleep(0.02)
        return None

    def arrives(self, host, data, master):
        master.sock.sendto(data, master.peer)
        end = time.time() + 3
        while time.time() < end:
            got = host.recv(2048)
            if got.startswith(b"DMRD") and got[15] & 0x80:
                time.sleep(1.3)
                return int.from_bytes(got[5:8], "big"), int.from_bytes(got[8:11], "big"), bool(got[15] & 0x40)
        return None

    def test_a_pick_on_a_network_with_a_prefix(self):
        host, gate = self.gateway(WORD, pick=("TGIF", "31665"))
        self.wait_net("ok")
        if self.changed():
            self.assertLess(time.time() - self.began, 3)
        for dial, master, number in ((9, self.second, 31665), (5000777, self.second, 777), (91, self.master, 91), (31665, self.master, 31665)):
            host.sendto(dmrd(1234567, dial), gate)
            self.assertEqual(self.heard(master), number, dial)
            time.sleep(1.3)
        self.assertEqual((self.master.seen, self.second.seen), ([], []))
        self.assertEqual(self.arrives(host, dmrd(3112345, 31665), self.second), (3112345, 9, False))
        self.assertEqual(self.arrives(host, dmrd(3112345, 777), self.second), (3112345, 5000777, False))

    def test_the_two_digit_prefixes(self):
        more = [(prefix, self.server("key-of-tgif")) for prefix in self.m.PREFIXES if prefix > 9]
        host, gate = self.gateway(WORD, more=more)
        self.until(lambda: sum("Logged into the master successfully" in line for line in self.lines) == 8)
        for prefix, master in more:
            host.sendto(dmrd(1234567, prefix * 1000000 + 31665), gate)
            self.assertEqual(self.heard(master), 31665, prefix)
            time.sleep(1.3)
        self.assertEqual([master.seen for master in (self.master, self.second, *[master for _prefix, master in more])], [[]] * 8)
        self.assertEqual(self.arrives(host, dmrd(3112345, 777), more[-1][1]), (3112345, 15000777, False))

    def changed(self):
        for name, edits in self.m.PROGRAMS["net"]["edits"]:
            source = os.path.join(os.path.dirname(GATEWAY), name)
            if not os.path.isfile(source) or any(new and new not in read(source) for _old, new in edits):
                return False
        return True

    def test_a_line_changed_by_hand_is_read_by_the_program(self):
        host, gate = self.gateway(WORD, pick=("TGIF", "31665"), typed=lambda text: text.replace("TGRewrite=2,5000001", "TGRewrite=2,8,2,9050,1\nTGRewrite=2,5000001").replace("RuleTrace=0", "RuleTrace = 1"))
        self.wait_net("ok")
        for dial, number in ((8, 9050), (9, 31665)):
            host.sendto(dmrd(1234567, dial), gate)
            self.assertEqual(self.heard(self.second), number)
            time.sleep(1.3)
        self.assertTrue(any("Rule trace: yes" in line for line in self.lines), self.lines[:20])

    def test_a_name_that_is_not_found_leaves_the_other_networks_alone(self):
        if not self.changed():
            self.skipTest("this DMRGateway was built without the tool's changes")
        host, gate = self.gateway(WORD, lost=True)
        lost = "TGIF, Could not lookup the address of the master"
        self.until(lambda: any(lost in line for line in self.lines) and self.m.WATCH.nets.get("BrandMeister", {}).get("state") == "ok")
        self.assertEqual(self.m.WATCH.nets["TGIF"]["text"], self.m.NAME_SAYS)
        for number in (91, 3100):
            host.sendto(dmrd(1234567, number), gate)
            self.assertEqual(self.heard(self.master), number)
            time.sleep(1.3)
            self.assertEqual(self.arrives(host, dmrd(3112345, number), self.master), (3112345, number, False))
        self.until(lambda: sum(lost in line for line in self.lines) == 2)
        self.assertIsNone(self.gate_run.poll())
        self.gate_run.terminate()
        self.assertEqual(self.gate_run.wait(10), 0)

    def test_a_busy_network_that_is_not_in_use_takes_nothing_from_the_one_that_is(self):
        host, gate = self.gateway(WORD, pick=("TGIF", "9050"))
        self.wait_net("ok")
        busy = threading.Event()

        def chat():
            for n in range(1000):
                if busy.wait(0.02):
                    return
                self.master.sock.sendto(dmrd(3112345, 91, count=n % 256), self.master.peer)
        talk = threading.Thread(target=chat, daemon=True)
        talk.start()
        self.addCleanup(talk.join)
        self.addCleanup(busy.set)
        time.sleep(0.5)
        for n in range(10):
            host.sendto(dmrd(1234567, 9, count=n), gate)
            time.sleep(0.03)
        self.until(lambda: len(self.second.seen) == 10, 3)
        self.assertEqual({int.from_bytes(data[8:11], "big") for data in self.second.seen}, {9050})
        time.sleep(1.3)
        self.assertEqual(self.arrives(host, dmrd(3222222, 9050), self.second), (3222222, 9, False))
        self.second.seen.clear()
        for dial, master, number in ((91, self.master, 91), (5000777, self.second, 777)):
            host.sendto(dmrd(1234567, dial), gate)
            self.assertEqual(self.heard(master), number)
            time.sleep(1.3)
        busy.set()
        talk.join()
        self.assertEqual(self.arrives(host, dmrd(3112345, 1234567, kind=0x61), self.master), (3112345, 1234567, True))

    def test_the_network_keyed_up_on_last_answers_and_the_pick_goes_quiet(self):
        host, gate = self.gateway(WORD, pick=("TGIF", "9050"), dialed="BrandMeister")
        self.wait_net("ok")
        self.second.sock.sendto(dmrd(3222222, 9050), self.second.peer)
        self.assertEqual(self.arrives(host, dmrd(3112345, 91), self.master), (3112345, 91, False))
        host.sendto(dmrd(1234567, 9), gate)
        self.assertEqual(self.heard(self.second), 9050)

    def test_a_louder_voice_on_one_network(self):
        if not self.changed():
            self.skipTest("this DMRGateway was built without the tool's changes")
        order = [n * 4 % 71 for n in range(71)] + [71]

        def pieces(voice):
            bits = "".join(format(byte, "08b") for byte in voice)
            for start in (0, 72, 144):
                yield "".join(bits[at if at < 108 else at + 48] for at in (start + n for n in order))

        def golay(word):
            code = word << 11
            for n in range(22, 10, -1):
                if code >> n & 1:
                    code ^= 0xC75 << n - 11
            code |= word << 11
            return code << 1 | bin(code).count("1") & 1

        def read(piece):
            first, noise, mask = int(piece[:12], 2), int(piece[:12], 2) << 4, 0
            self.assertEqual(int(piece[:24], 2), golay(first))
            for _n in range(23):
                noise = noise * 173 + 13849 & 0xFFFF
                mask = mask << 1 | noise >> 15
            second = format(int(piece[24:47], 2) ^ mask, "023b") + piece[47:]
            return first >> 8, second[:35] + second[36:], (first & 15) << 1 | int(piece[59])

        host, gate = self.gateway(WORD, level=9)
        self.wait_net("ok")
        got = []
        for dial, master in ((91, self.master), (5000777, self.second)):
            self.until(lambda: master.peer is not None)
            master.seen.clear()
            sent = [(0x21, RF_HEAD)] + [(0x10 if n % 6 == 0 else n % 6, VOICE[n % 6]) for n in range(18)] + [(0x22, RF_TAIL)]
            for n, (kind, voice) in enumerate(sent):
                host.sendto(dmrd(1234567, dial, kind=kind, count=n, voice=voice), gate)
                time.sleep(0.03)
            self.until(lambda: len(master.seen) == 20, 5)
            got.append([data[20:53] for data in master.seen if not data[15] & 0x20])
            time.sleep(1.3)
        plain = [VOICE[n % 6] for n in range(18)]
        same = lambda burst: (burst[13] & 15, burst[14:19], burst[19] >> 4)
        self.assertEqual(list(map(same, got[0])), list(map(same, plain)))
        was, now, other = ([read(piece) for burst in part for piece in pieces(burst)] for part in (plain, *got))
        self.assertEqual(other, was)
        self.assertEqual([row[:2] for row in now], [row[:2] for row in was])
        steps = [float(value) for value in re.findall(r"-?\d+\.\d+(?=F)", self.m.GAIN_ROWS)]
        loud, ends = [0.0, 0.0], [[], []]
        for pair in zip(was, now):
            loud = [steps[row[2]] + level / 2 for row, level in zip(pair, loud)]
            for end, level in zip(ends, loud):
                end.append(level * 6.0206)
        gained = [b - a for a, b in zip(*ends)]
        print("Louder by %.1f to %.1f dB" % (min(gained[6:]), max(gained[6:])))
        self.assertAlmostEqual(sum(gained[6:]) / len(gained[6:]), 9, delta=1)

    def test_two_cards_on_one_server_sign_in_once(self):
        host, gate = self.gateway(WORD, pick=("TGIF 2", "9050"), dialed="TGIF 2", twin="TGIF 2")
        self.wait_net("ok")
        time.sleep(1)
        self.assertEqual((len(self.second.peers), self.second.logins), (1, 1))
        for dial, number in ((9, 9050), (5000777, 777)):
            host.sendto(dmrd(1234567, dial), gate)
            self.assertEqual(self.heard(self.second), number, dial)
            time.sleep(1.3)
        self.assertEqual(self.arrives(host, dmrd(3222222, 9050), self.second), (3222222, 9, False))

    def test_a_private_pick_answers_on_the_same_channel(self):
        host, gate = self.gateway(WORD, pick=("BrandMeister", "9990#"))
        self.wait_net("ok")
        host.sendto(dmrd(1234567, 9), gate)
        self.assertEqual(self.heard(self.master, private=True), 9990)
        time.sleep(1.3)
        self.assertEqual(self.arrives(host, dmrd(9990, 1234567, kind=0x61), self.master), (9990, 9, False))
        self.assertEqual(self.arrives(host, dmrd(3112345, 1234567, kind=0x61), self.master), (3112345, 1234567, True))
        host.sendto(dmrd(1234567, 3112345, kind=0x61), gate)
        self.assertEqual(self.heard(self.master, private=True), 3112345)

    def test_a_pick_on_the_main_network(self):
        host, gate = self.gateway(WORD, pick=("BrandMeister", "3100"))
        self.wait_net("ok")
        host.sendto(dmrd(1234567, 9), gate)
        self.assertEqual(self.heard(self.master), 3100)
        time.sleep(1.3)
        self.assertEqual(self.arrives(host, dmrd(3112345, 3100), self.master), (3112345, 9, False))
        self.assertEqual(self.arrives(host, dmrd(3112345, 3101), self.master), (3112345, 3101, False))

    @unittest.skipUnless(os.geteuid() == 0, "needs root")
    def test_a_disconnect_in_the_middle_of_a_call_goes_out_and_silences_this_pi(self):
        host, _gate = self.gateway(WORD, pick=("BrandMeister", "4000"))
        self.wait_net("ok")
        over = threading.Event()

        def chat():
            for n in range(1000):
                if over.wait(0.06):
                    return
                self.master.sock.sendto(dmrd(3112345, 91, count=n % 256), self.master.peer)
        talk = threading.Thread(target=chat, daemon=True)
        talk.start()
        self.addCleanup(talk.join)
        self.addCleanup(over.set)
        time.sleep(0.5)
        self.m.key_up(self.m.settings_now())
        self.until(lambda: len(self.master.seen) == 20, 3)
        self.assertEqual({(int.from_bytes(data[8:11], "big"), data[15] & 0xC0) for data in self.master.seen}, {(4000, 0x80)})
        host.settimeout(0.5)
        slots, end = set(), time.time() + 1
        while time.time() < end:
            with contextlib.suppress(TimeoutError):
                data = host.recv(2048)
                if data.startswith(b"DMRD"):
                    slots.add(data[15] & 0x80)
        self.assertEqual(slots, {0})

    @unittest.skipUnless(os.geteuid() == 0, "needs root")
    def test_one_press_is_disconnect_switch_and_key_up_during_a_call(self):
        host, _gate = self.gateway(WORD, pick=("BrandMeister", "91"))
        self.wait_net("ok")
        self.installed()
        up = {"found": True, "active": "active", "text": "Running", "tone": "ok", "enabled": True}
        self.m.units_state = lambda: {name: dict(up) for name in ("mmdvmhost.service", "dmrgateway.service", "dmrgate.service")}
        over = threading.Event()

        def chat():
            for n in range(1000):
                if over.wait(0.06):
                    return
                self.master.sock.sendto(dmrd(3112345, 91, count=n % 256), self.master.peer)

        def restart(*args, timeout=0):
            self.calls.append(args)
            if args == ("restart", "dmrgateway.service"):
                self.gate_run.kill()
                self.gate_run.wait()
                self.gate_run = self.program("dmrgateway.service", GATEWAY, os.path.join(self.m.CONFIG_DIR, "DMRGateway.ini"))
            return done()
        self.m._systemctl = restart
        self.calls.clear()
        talk = threading.Thread(target=chat, daemon=True)
        talk.start()
        self.addCleanup(talk.join)
        self.addCleanup(over.set)
        time.sleep(0.5)
        self.assertEqual(self.m.tune_cycle({"net": "TGIF", "tg": "9050", "key": True}), (200, "Keyed up on TG 9050 on TGIF for you. Leave the handheld on TG 9 to hear it."))
        self.until(lambda: len(self.second.seen) == 40, 3)
        said = [[(int.from_bytes(data[8:11], "big"), data[15] & 0xC0) for data in master.seen] for master in (self.master, self.second)]
        self.assertEqual(said, [[(4000, 0x80)] * 20, [(4000, 0x80)] * 20 + [(9050, 0x80)] * 20])
        self.assertEqual([args for args in self.calls if args[0] == "restart"], [("restart", "dmrgateway.service")])
        time.sleep(1)
        host.settimeout(0.3)
        with contextlib.suppress(TimeoutError):
            while True:
                host.recv(2048)
                if over.is_set():
                    continue
                over.set()
        self.assertEqual(self.arrives(host, dmrd(3222222, 9050), self.second), (3222222, 9, False))

    @unittest.skipUnless(os.geteuid() == 0, "needs root")
    def test_every_network_gets_its_own_disconnect(self):
        self.gateway(WORD, pick=("TGIF", "9050"))
        self.wait_net("ok")
        nets = self.m.settings_now()["nets"]
        for net, master, other in ((nets[1], self.second, self.master), (nets[0], self.master, self.second)):
            self.m.send_off(self.m.settings_now(), net)
            self.until(lambda master=master: len(master.seen) == 20, 3)
            self.assertEqual(({(int.from_bytes(data[8:11], "big"), data[15] & 0xC0) for data in master.seen}, other.seen), ({(4000, 0x80)}, []))
            master.seen.clear()
            time.sleep(1.5)

    @unittest.skipUnless(os.geteuid() == 0, "needs root")
    def test_start_ends_its_call_when_the_handheld_keys_up(self):
        host, _gate = self.gateway(WORD, pick=("TGIF", "9050"))
        self.wait_net("ok")
        done = []
        press = threading.Thread(target=lambda: done.append(self.m.key_up(self.m.settings_now())))
        press.start()
        time.sleep(0.5)
        for n in range(10):
            host.sendto(dmrd(1234567, 9, kind=0x10 if n % 6 == 1 else (n - 1) % 6 if n else 0x21, count=n, voice=SILENCE if n else RF_HEAD), ("127.0.0.1", self.m.GATE_UDP))
            time.sleep(0.06)
        press.join()
        self.until(lambda: self.second.seen and self.second.seen[-1][4] == 9, 3)
        self.assertEqual((done, self.master.seen, {int.from_bytes(data[8:11], "big") for data in self.second.seen}), ([False], [], {9050}))
        runs = [(ours, [data[15] & 0x3F for data in calls]) for ours, calls in itertools.groupby(self.second.seen, lambda data: data[16:20] != b"\x11\x22\x33\x44")]
        self.assertEqual([ours for ours, _kinds in runs], [True, False, True, False])
        self.assertEqual((runs[0][1][0], runs[1][1], runs[2][1], runs[3][1]), (0x21, [0x21], [0x22], [0x21, 0x10, 1, 2, 3, 4, 5, 0x10, 1, 2]))

    @unittest.skipUnless(os.geteuid() == 0, "needs root")
    def test_start_is_a_whole_call_on_the_picked_talkgroup(self):
        host, _gate = self.gateway(WORD, pick=("TGIF", "9050"))
        self.wait_net("ok")
        self.m.key_up(self.m.settings_now())
        self.until(lambda: len(self.second.seen) == 20, 3)
        if os.environ.get("ASL_TEST_FRAMES"):
            write(os.environ["ASL_TEST_FRAMES"], "".join("%02x %s\n" % (data[15], data[20:53].hex()) for data in self.second.seen))
        self.assertEqual({(int.from_bytes(data[5:8], "big"), int.from_bytes(data[8:11], "big")) for data in self.second.seen}, {(1234567, 9050)})
        self.assertEqual([data[15] for data in self.second.seen], [0xA1] + [0x90, 0x81, 0x82, 0x83, 0x84, 0x85] * 3 + [0xA2])
        self.assertEqual(self.master.seen, [])
        time.sleep(1.3)
        self.assertEqual(self.arrives(host, dmrd(3222222, 9050), self.second), (3222222, 9, False))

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
        self.assertIn("sign-in was refused", self.m.WATCH.nets["BrandMeister"]["text"])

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
        time.sleep(1.5)
        radio.sends.clear()
        for n in range(20):
            self.master.sock.sendto(dmrd(3112345, 3100, kind=0x21 if n == 0 else (n - 1) % 6 or 0x10, count=n, slot=1, voice=NET_HEAD if n == 0 else SILENCE), self.master.peer)
            time.sleep(0.03)
        self.assertEqual((len(radio.sends), watch.now), (0, None))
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


YSF_FRAMES = [b"YSFDN0ROOM    W9NOID    ALL       " + bytes([n]) + bytes.fromhex("d471c9634d" + tail) for n, tail in (
    (0, "213f78de52312c2f3303cf84f2797c4bba8089544fd160a074f72354c816a07f3c6cdf2363c017607f1c88ba185a815e931c149eb9a85aba46921014be19ad0b7f8671108ec675a8f77fb81110f2c6052f0f702514b99fb83def0e84251e499464135a063dbbd58921bb1373f60dfbd5890193"),
    (2, "11cb849077f2b46f74e08e78b19f340749626f24c503835b08eba3636ebc0000000000000000000000000097ecfa06670000000000000000000000000027b91574050000000000000000000000000021c117e097000000000000000000000000003000f1d97400000000000000000000000000"),
    (4, "11dbfc01d4f2a76001688e5a200fca0779900bd2c5c0200f5fceb0c36ea40000000000000000000000000098f85a0640000000000000000000000000001d7d05743200000000000000000000000000df8ff7e0be00000000000000000000000000537d01d9af00000000000000000000000000"),
    (6, "103b84e18cfea46fd4888408b207160449638cb6cbc3823013f893636e4e000000000000000000000000006a2cfa06e80000000000000000000000000097791574d5000000000000000000000000003f0117e0e700000000000000000000000000dc40f1d92c00000000000000000000000000"),
    (9, "e29b84a5f770c46c338583b8b0ed87c1c96070448c038303b0f72354c816a07f3c6cdf2363c017607f1c88ba185a815e931c149eb9a85aba46921014be19ad0b7f8671108ec675a8f77fb81110f2c6052f0f702514b99fb83def0e84251e499464135a063dbbd58921bb1373f60dfbd5890193"))]


M17_ABC = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-/."
M17_QUIET = bytes.fromhex("010009439ce42108") * 2


def m17_call(text):
    num = 0
    for letter in reversed(text):
        num = num * 40 + M17_ABC.index(letter)
    return num.to_bytes(6, "big")


def m17_name(data):
    num, text = int.from_bytes(data, "big"), ""
    while num:
        num, at = divmod(num, 40)
        text += M17_ABC[at]
    return text.rstrip()


def m17_sum(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = (crc << 1 ^ (0x5935 if crc & 0x8000 else 0)) & 0xFFFF
    return crc.to_bytes(2, "big")


def m17_frames(call, stream, count=48, last=True):
    frames = [b"M17 " + stream.to_bytes(2, "big") + b"\xff" * 6 + m17_call(call) + b"\x00\x05" + bytes(14) + (at | (0x8000 if last and at == count - 1 else 0)).to_bytes(2, "big") + M17_QUIET for at in range(count)]
    return [data + m17_sum(data) for data in frames]


class Room(threading.Thread):
    def __init__(self, at=("127.0.0.1", 0)):
        super().__init__(daemon=True)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(at)
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self.on = self.answers = self.welcome = True
        self.peer, self.heard, self.gone, self.called, self.ping = None, [], 0, 0, 0

    def run(self):
        while self.on:
            try:
                data, peer = self.sock.recvfrom(400)
            except OSError:
                data, peer = b"", None
            if self.answers and self.ping and time.time() - self.ping > 1:
                self.sock.sendto(b"PING" + m17_call("M17-M17"), self.peer)
                self.ping = time.time()
            if not self.answers or not data:
                continue
            if data[:4] == b"YSFU" or data[:5] == b"NXDNU" or data[:1] == b"\xf1" or data[:4] == b"DISC":
                self.gone += 1
            if data[:4] == b"CONN":
                self.peer, self.asked, self.ping = peer, data, time.time() if self.welcome else 0
                self.called += 1
                self.sock.sendto(b"ACKN" if self.welcome else b"NACK", peer)
            if data[:4] == b"DISC":
                self.ping = 0
                self.sock.sendto(b"DISC", peer)
            if data[:4] == b"YSFP" or data[:5] == b"NXDNP" or data[:1] == b"\xf0":
                self.peer, self.asked = peer, data
                self.sock.sendto(b"YSFPROOM      " if data[:1] == b"Y" else data, peer)
            if data[:4] == b"YSFD" or data[:5] == b"NXDND" or 0x60 < data[0] < 0x74 or data[:1] == b"\x80" or data[:4] == b"M17 ":
                self.heard.append(data)

    def say(self, frames, wait=0.09):
        for data in frames:
            self.sock.sendto(data, self.peer)
            time.sleep(wait)


def star_sum(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = crc >> 1 ^ (0x8408 if crc & 1 else 0)
    return (crc ^ 0xFFFF).to_bytes(2, "little")


STAR_QUIET, STAR_END = bytes.fromhex("b9e881526173002a6b"), bytes.fromhex("9e8d3288261a3f61e8")


def star_frames(call, stream, room, count=48, last=True, voice=(STAR_QUIET,)):
    lead = lambda kind: b"DSVT" + bytes([kind]) + b"\0\0\0\x20\0\x01\x02" + stream.to_bytes(2, "big")
    who = bytes(3) + ("%-7sG%sCQCQCQ  %-8s    " % (room[:6], room, call)).encode()
    said = [lead(0x20) + bytes([at % 21]) + voice[at % len(voice)] + (b"\x55\x2d\x16" if at % 21 == 0 else b"\x16\x29\xf5") for at in range(count)]
    return [lead(0x10) + b"\x80" + who + star_sum(who)] + said + [lead(0x20) + bytes([count % 21 | 0x40]) + STAR_END + b"\x55\x55\x55"] * last


class StarRoom(Room):
    def __init__(self, name, host, port=0):
        super().__init__((host, port or (30001 if name[:3] == "XRF" else 30051)))
        self.name8, self.module, self.calls = "%-8s" % name, "", []

    def run(self):
        while self.on:
            try:
                data, peer = self.sock.recvfrom(800)
            except OSError:
                data, peer = b"", None
            if self.answers and self.module and time.time() - self.ping > 2:
                self.ping = time.time()
                self.sock.sendto(self.name8.encode() + b"\0" if self.port == 30001 else (self.name8[:7] + self.module + "\0" + self.asked[:7].decode() + self.asked[8:9].decode() + self.module).encode() + b"\x0a\0  ", self.peer)
            if not self.answers or not data:
                continue
            if len(data) == 19 or (len(data) == 11 and data[9:10] == b" "):
                self.gone += 1
                self.module = ""
            elif len(data) in (11, 519):
                self.peer, self.asked, self.module, self.ping = peer, data[:10], chr(data[9]) if self.welcome else "", time.time()
                self.called += 1
                self.sock.sendto(data[:10] + (b"ACK\0" if self.welcome else b"NAK\0"), peer)
            elif data[:5] == b"DSVT\x10":
                self.calls.append(data[18:54].decode())
            elif data[:5] == b"DSVT\x20" or data[:4] == b"0001":
                self.heard.append(data[14:24] if data[:1] == b"D" else data[45:55])
                if data[:1] == b"0":
                    self.calls.append(data[7:43].decode())

    def hang_up(self):
        self.sock.sendto((self.name8 + self.module + " \0").encode(), self.peer)
        self.module = ""


class PlusRoom(StarRoom):
    def run(self):
        while self.on:
            try:
                data, peer = self.sock.recvfrom(800)
            except OSError:
                data, peer = b"", None
            if self.answers and self.module and time.time() - self.ping > 2:
                self.ping = time.time()
                self.sock.sendto(b"\x03\x60\0", self.peer)
            if not self.answers or not data:
                continue
            if data == b"\x05\0\x18\0\x01":
                self.peer = peer
                self.sock.sendto(data, peer)
            elif data == b"\x05\0\x18\0\0":
                self.gone += 1
                self.module = ""
                self.sock.sendto(data, peer)
            elif len(data) == 28:
                self.asked, self.module, self.ping = data[4:12], "?" if self.welcome else "", time.time()
                self.called += 1
                self.sock.sendto(b"\x08\xc0\x04\0" + (b"OKRW" if self.welcome else b"BUSY"), peer)
            elif data[2:7] == b"DSVT\x10":
                self.calls.append(data[20:56].decode())
            elif data[2:7] == b"DSVT\x20":
                self.heard.append(data[16:26])


class RealRooms(Base):
    program, ports, server, follow, until = (RealGateway.__dict__[name] for name in ("program", "ports", "server", "follow", "until"))
    names = ("YSF",)
    plus = 0

    def setUp(self):
        super().setUp()
        self.lines, self.runs, self.heard, self.told = [], {}, [], ""
        m = self.m
        self.on = [getattr(m, name) for name in self.names]
        self.b = self.on[0]
        self.host = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(self.host.close)
        self.host.bind(("127.0.0.1", 0))
        self.host.settimeout(0.2)
        m.HOST_UDP = self.host.getsockname()[1]
        m.GATE_UDP, broker, *more = self.ports(27)
        for bridge in m.BRIDGES:
            bridge.udp, bridge.back, bridge.link, bridge.gate, bridge.out, *more = more
            bridge.least = 1
            bridge.run = self.path("run", bridge.mode, os.path.basename(bridge.run))
        m.NXIDS_LEAST = 1
        self.older()
        self.two()
        self.masters = [self.server(word) for word in (WORD, "key-of-tgif")]
        stars = [("XRF012", "127.0.0.21"), ("DCS001", "127.0.0.22")]
        self.rooms = [Room() for _ in range(8)] + ([StarRoom(*star) for star in stars] + [StarRoom("W9RPT", "127.0.0.23", 30001), PlusRoom("KB9XYZ", "127.0.0.24", 20001)] if m.DSTAR in self.on else [])
        for room in self.rooms:
            room.start()
            self.addCleanup(room.sock.close)
            self.addCleanup(room.join)
            self.addCleanup(setattr, room, "on", False)
        for name, master in zip(("BrandMeister", "TGIF"), self.masters):
            self.net(name, address="127.0.0.1:%d" % master.port)
        write(m.YSF.path, "".join("%05d;%s;%s;127.0.0.1;%d;000;\n" % (num, name, name, room.port) for num, name, room in zip((52, 74), ("GB-Echo", "ES-Parrot"), self.rooms)))
        write(m.NXDN.path, json.dumps({"reflectors": [{"designator": num, "name": name, "ipv4": "127.0.0.1", "ipv6": None, "port": room.port, "sponsor": None, "country": "US"}
                                                      for num, name, room in zip((22022, 10200), ("PA Parrot", "NXDN NA"), self.rooms[2:])]}))
        write(m.P25.path, json.dumps({"reflectors": [{"designator": num, "name": name, "ipv4": "127.0.0.1", "ipv6": None, "port": room.port, "sponsor": None, "country": "US"}
                                                     for num, name, room in zip((22022, 9050), ("US-PA Parrot", "W2ECR"), self.rooms[4:])]}))
        write(m.M17.path, "".join("%s\t%s\t%d\n" % row for row in (("M17-M17", "127.0.0.1", self.rooms[6].port), ("M17-USA", "127.0.0.1", self.rooms[7].port), ("M17-OFF", "nowhere.invalid", 17000))))
        write(m.DSTAR.path, "".join("%s\t%s\n" % row for row in (*stars, ("XRF777", "127.0.0.99"))))
        write(m.NXIDS_PATH, "RADIO_ID,CALLSIGN,FIRST_NAME,LAST_NAME,CITY,STATE,COUNTRY\n11738,N0CALL,A,,B,C,D\n77,W9NOID,A,,B,C,D\n")
        write(self.path("mosquitto.conf"), "listener %d 127.0.0.1\nallow_anonymous true\n" % broker)
        self.program("broker", shutil.which("mosquitto") or "/usr/sbin/mosquitto", "-c", self.path("mosquitto.conf"))
        self.installed()
        self.current()
        for bridge in self.on:
            for key in bridge.keys:
                write(m.program_path(key), "x", 0o755)
            for name, text in m.bridge_units(bridge).items():
                write(self.path("units", name), text)
        plain = m.ini_text
        m.ini_text = lambda *args: plain(*args).replace("\nPort=1883\n", "\nPort=%d\n" % broker).replace("\nHBAddress=", "\nAddress=127.0.0.20\nHBAddress=").replace("\n[D-Plus]\nEnabled=1\n", "\n[D-Plus]\nEnabled=%d\n" % self.plus)
        m.units_state = lambda: {name: {"found": True, "active": "active" if name not in self.runs or self.runs[name].poll() is None else "failed", "text": "Running", "tone": "ok", "enabled": True} for name in m.shown_units()}
        m.Watch.read = lambda watch, args: None
        m._systemctl = self.unit
        threading.Thread(target=self.handheld, daemon=True).start()
        self.addCleanup(setattr, self, "host", None)
        for bridge in self.on:
            self.assertIn(bridge.name + " is on.", self.m.save_net({"action": "save", "was": bridge.name, "net": {"on": True}})[1])
        self.until(lambda: all(self.row(bridge)["text"] == "Ready, no room linked" for bridge in self.on))

    def unit(self, verb, *names, timeout=0):
        cmds = {"dmrgateway.service": (GATEWAY, "DMRGateway.ini")}
        for bridge in self.m.BRIDGES:
            cmds.update({unit: (BUILT[key], ini) for unit, key, ini in zip(bridge.units, bridge.keys, bridge.inis)})
        for name in names if verb in ("restart", "try-restart", "disable") else ():
            if name not in cmds or (verb == "try-restart" and name not in self.runs):
                continue
            run = self.runs.pop(name, None)
            if run:
                run.terminate()
                run.wait(10)
            if verb != "disable":
                self.runs[name] = self.service(name, *cmds[name])
        return done()

    def service(self, name, built, ini):
        text, keys = read(self.path("units", name)), self.path("run", name)
        run = os.path.dirname(next((bridge.run for bridge in self.m.BRIDGES if name in bridge.units), self.m.YSF.run))
        who = {"user": 65534, "group": 65534, "extra_groups": []} if os.geteuid() == 0 else {}
        shutil.rmtree(keys, True)
        for folder in (keys, run):
            os.makedirs(folder, exist_ok=True)
        for key, path in re.findall(r"^LoadCredential=([^:]+):(.+)$", text, re.M):
            shutil.copy(path, os.path.join(keys, key))
            os.chmod(os.path.join(keys, key), 0o400)
        if who:
            os.chmod(self.tmp, 0o711)
            for path in (keys, run, *(os.path.join(keys, key) for key in os.listdir(keys))):
                os.chown(path, 65534, 65534)
        shutil.copy(built, os.path.join(keys, "program"))
        for cmd in re.findall(r"^ExecStartPre=(.+)$", text, re.M):
            subprocess.run(cmd.replace("${CREDENTIALS_DIRECTORY}", keys).split(), check=True, **who)
        return self.program(name, os.path.join(keys, "program"), os.path.join(keys, ini), **who)

    def handheld(self):
        while self.host:
            try:
                data = self.host.recv(2048)
            except (OSError, AttributeError):
                continue
            src, dst = (int.from_bytes(data[at:at + 3], "big") for at in (5, 8))
            if data[:4] != b"DMRD":
                continue
            if data[15] & 0x3F == 0x21 and not self.told:
                self.told = "from %d to TG %d" % (src, dst)
                self.m.WATCH.feed("mmdvmhost.service", time.time(), "M: 2026-12-28 12:00:00.000 DMR Slot 2, received network voice header " + self.told)
                self.heard.append([src, dst, 0])
            elif data[15] & 0x3F == 0x22 and self.told:
                self.m.WATCH.feed("mmdvmhost.service", time.time(), "M: 2026-12-28 12:00:00.000 DMR Slot 2, received network end of voice transmission %s, 0.5 seconds, 0%% packet loss, BER: 0.0%%" % self.told)
                self.told = ""
            elif not data[15] & 0x20 and self.heard:
                self.heard[-1][2] += 1

    def row(self, bridge=None):
        return next(net for net in self.m.status_view()["nets"] if net["name"] == (bridge or self.b).name)

    def talk(self, dial, count=18, voice=SILENCE):
        gate = ("127.0.0.1", self.m.GATE_UDP)
        for n in range(3):
            self.host.sendto(dmrd(1234567, dial, count=n, voice=RF_HEAD), gate)
        voices = voice if isinstance(voice, tuple) else (voice,)
        for n in range(count):
            self.host.sendto(dmrd(1234567, dial, kind=0x10 if n % 6 == 0 else n % 6, count=n + 3, voice=voices[n % len(voices)]), gate)
            time.sleep(0.06)
        self.host.sendto(dmrd(1234567, dial, kind=0x22, count=count + 3, voice=RF_TAIL), gate)

    def pick(self, net, tg):
        self.m.KEY_WAIT = 20
        return self.m.tune_cycle({"net": net, "tg": tg, "key": True})

    def back_alone(self, room):
        self.unit("restart", self.b.units[1])
        began = time.time()
        time.sleep(1)
        while time.time() - began < 40:
            room.heard.clear()
            self.talk(9)
            time.sleep(0.5)
            if len(room.heard) >= 10:
                break
        print("Back %.1f s after a restart of %s alone" % (time.time() - began, self.b.name))
        self.assertGreaterEqual(len(room.heard), 10, "\n".join(self.lines[-20:]))

    def cut_in(self, room, first, second, wait, least):
        time.sleep(4)
        self.heard.clear()
        room.say(first + second, wait)
        self.until(lambda: len(self.heard) == 2 and not self.told)
        print("Bursts heard of two calls in a row: %s" % [call[2] for call in self.heard])
        self.assertGreaterEqual(min(call[2] for call in self.heard), least, self.heard)

    def summed_up(self, room, frames, wait, seconds, bits="", replay=list, who="W9NOID", me="N0CALL", pieces=1, jumps=""):
        def told(way, what):
            before = len(self.lines)
            what()
            self.until(lambda: any(way in line for line in self.lines[before:]))
            return next(line for line in self.lines[before:] if way in line).split(way + " ")[1]

        def rough():
            gate, bad = ("127.0.0.1", self.m.GATE_UDP), bytes([SPEECH[0] ^ 0x88]) + SPEECH[1:]
            self.host.sendto(dmrd(1234567, 9, voice=RF_HEAD), gate)
            for n in range(24):
                if n != 9:
                    self.host.sendto(dmrd(1234567, 9, kind=0x10 if n % 6 == 0 else n % 6, count=n + 1, voice=bad), gate)
                time.sleep(0.4 if n == 15 else 0.06)

        def halting():
            part = len(frames) * 2 // 5
            room.say(frames[:part] + frames[part + 1:part * 2], wait)
            time.sleep(0.35)
            room.say(frames[part * 2:], wait)
        time.sleep(4)
        room.heard.clear()
        clean = told("Call out from", lambda: self.talk(9, 24, SPEECH))
        time.sleep(1)
        sent = replay(room.heard)
        broken = told("Call out from", rough)
        time.sleep(1)
        back = told("Call in from", lambda: room.say(sent, wait))
        time.sleep(1)
        halted = told("Call in from", halting)
        print("\n".join((clean, broken, back, halted)))
        self.assertRegex(clean, r"^N0CALL, 1\.4 seconds, 72 voice frames, 0 lost, 0\.0%% wrong bits, loudness -4\d dB \(quiet\)%s$" % jumps)
        self.assertRegex(broken, r"^N0CALL, 1\.4 seconds, 69 voice frames, 3 lost, 1 pause \(longest 0\.\d\d seconds\), 1\.4%% wrong bits, loudness -4\d dB \(quiet\)%s, broke off$" % jumps)
        self.assertRegex(back, r"^%s, 1\.[4-6] seconds, \d+ voice frames, 0 lost(?:, \d pauses? \(longest 0\.\d\d seconds\))?%s, loudness -[345]\d dB \(quiet\)%s$" % (me, bits and ", 0\\.0% wrong bits", jumps))
        self.assertRegex(halted, r"^%s, %s seconds, \d+ voice frames, %d lost(?:, \d+ repeated)?, 1 pause \(longest 0\.\d\d seconds\)%s, (?:only silence|loudness .*)$" % (who, seconds, pieces, bits))

    def echo_kept(self, num, shown, room=None, wait=0.02, worked=True):
        self.assertEqual(self.pick(self.b.name, num)[0], 200)
        self.until(lambda: self.row()["text"] == shown)
        time.sleep(4)
        start = len(self.lines)
        told = lambda way: next((line.split("Voice %s the room, " % way)[1] for line in self.lines[start:] if "Voice %s the room, " % way in line), "")
        self.assertEqual(self.m.echo_start()[0], 200)
        self.assertEqual(self.m.echo_start(), (409, "It is waiting for your call."))
        if room:
            room.heard.clear()
        self.talk(9, 36, VOICE)
        if room:
            time.sleep(1)
            room.say(list(room.heard), wait)
        self.until(lambda: told("from") and not self.m.echo_view()["running"], 30)
        lines = told("to"), told("from")
        print("\n".join((*lines, str(self.m.echo_view()))))
        shape = r", bass ([+-]\d+) dB \(([+-]\d+) before\), treble ([+-]\d+) dB \(([+-]\d+) before\), buzz (\d+)% \((\d+)% before\)" if worked else ""
        levels, rooms = [], []
        for line, helped in zip(lines, (True, False)):
            room_level = r", (-\d+) dB in the room" + r", automatic [+-]\d+ dB(?:, loud words held \d+% of the time)?" * helped if worked or helped else ""
            got = re.match(r"\S+: (-\d+) dB%s%s, (?:no noise between words|noise -[45]\d dB)\.(?: Lower the mic gain or speak from further away\.)?$" % (room_level, shape), line)
            self.assertTrue(got, line)
            levels += map(int, got.groups()[:2 if room_level else 1])
            rooms.append(levels[-1])
        self.assertTrue(all(-28 <= level <= -11 for level in levels), lines)
        self.assertLessEqual(max(levels) - min(levels), 10, lines)
        self.assertLessEqual(abs(rooms[0] - rooms[1]), 3, lines)
        self.assertRegex(self.m.echo_view()["text"], r"^Kept at \d\d:\d\d:\d\d, .+\. Press Copy the echo call$")
        text = self.m.log_view("echo")
        head = [line for line in text.splitlines() if " " in line]
        self.assertTrue(head[1].startswith("Echo call, %s, " % self.b.mode), head)
        code = "".join(text.splitlines()[len(head):])
        data, rows = self.m.zlib.decompress(self.m.base64.b64decode(code)), []
        while data:
            way, gap, size = data[0], int.from_bytes(data[1:3], "big"), int.from_bytes(data[3:5], "big")
            rows.append((way, gap, data[5:5 + size]))
            data = data[5 + size:]
        only = lambda burst: (burst[:13], burst[13] & 0xF0, burst[19] & 0x0F, burst[20:])
        voices = [[only(row[20:53]) for at, _gap, row in rows if at == way and row[:4] == b"DMRD" and not row[15] & 0x20] for way in (0, 1)]
        between = [sum(at == way for at, _gap, _row in rows) for way in (2, 3)]
        print("Kept %d packets, %d and %d voice bursts, %s between the programs, %d letters" % (len(rows), *map(len, voices), between, len(code)))
        self.assertEqual(voices[0], [only(VOICE[n % 6]) for n in range(36)])
        self.assertGreaterEqual(len(voices[1]), 32)
        self.assertGreater(min(between), 15)

    def louder(self, room, linked, read_voice, num="22022", again=False):
        self.assertEqual(self.pick(self.b.name, num)[0], 200)
        self.until(lambda: self.row()["text"] == linked)
        time.sleep(1)
        sent = []
        for level in (0, 9):
            if level:
                room.gone = 0
                self.assertEqual(self.m.save_net({"action": "save", "was": self.b.name, "net": {"level": level}})[0], 200)
            began = time.time()
            room.heard.clear()
            while len(room.heard) < 12 and time.time() - began < 40:
                room.heard.clear()
                self.talk(9, voice=SPEECH)
                time.sleep(1)
            print("Heard after %.1f s at +%d dB" % (time.time() - began, level))
            sent.append([voice for voice in map(read_voice, room.heard) if voice][1:])
        pitch, gain = [{voice[0] for voice in calls} for calls in sent], [sum(voice[1] for voice in calls) / len(calls) for calls in sent]
        print("Gain steps %.1f and %.1f" % tuple(gain))
        self.assertEqual(pitch[0], pitch[1])
        if again:
            self.until(lambda: self.row()["text"] == linked)
        else:
            self.assertEqual(room.gone, 0)
        self.assertGreater(gain[1], gain[0])

    def keyed_over(self, room, num, linked):
        self.assertEqual(self.pick(self.b.name, num)[0], 200)
        self.until(lambda: self.row()["text"] == linked)
        for wait in (0.5, 2.1):
            time.sleep(5)
            room.heard.clear()
            before, said = len(self.lines), []
            press = threading.Thread(target=lambda said=said: said.append(self.m.start({})))
            press.start()
            time.sleep(wait)
            self.talk(9, 60, SPEECH)
            press.join()
            told = lambda before=before: [line.split("Call out from ")[1] for line in self.lines[before:] if "Call out from " in line]
            with contextlib.suppress(AssertionError):
                self.until(lambda told=told: any("loudness" in line for line in told()), 6)
            print("Keyed up after %.1f s, %d packets reached the room\n  %s" % (wait, len(room.heard), "\n  ".join(told())))
            self.assertEqual(said[0][0], 200)
            self.assertIn("this page stopped its own key-up", said[0][1])
            self.assertRegex(told()[-1], r"^N0CALL, 3\.[56] seconds, 1(?:77|80) voice frames, 0 lost,")
            self.assertFalse([line for line in told() if ", 0 lost," not in line])
            self.assertGreater(len(room.heard), 15, "\n".join(self.lines[before - 5:]))
            self.assertEqual(self.row()["text"], linked)

    def keyed_early(self, *rooms):
        self.assertEqual(self.pick(self.b.name, rooms[1][0])[0], 200)
        self.until(lambda: self.row()["text"] == rooms[1][1])
        for turn, wait in enumerate((0, 0.2, 0.4, 0.8)):
            time.sleep(4)
            num, linked = rooms[turn % 2]
            said = []
            press = threading.Thread(target=lambda said=said, num=num: said.append(self.pick(self.b.name, num)))
            press.start()
            time.sleep(wait)
            self.talk(9, 60, SPEECH)
            press.join()
            self.assertEqual(said[0][0], 200)
            self.until(lambda linked=linked: self.row()["text"] == linked)
        time.sleep(4)
        press = threading.Thread(target=self.pick, args=("TGIF", "9050"))
        press.start()
        time.sleep(0.5)
        self.talk(9, 60, SPEECH)
        press.join()
        self.until(lambda: self.row()["text"] == "Ready, no room linked", 45)
        self.assertEqual(self.pick(self.b.name, rooms[0][0])[0], 200)
        self.until(lambda: self.row()["text"] == rooms[0][1])
        time.sleep(4)
        press = threading.Thread(target=self.pick, args=("TGIF", "9050"))
        press.start()
        time.sleep(1.5)
        self.talk(9, 40, SPEECH)
        press.join()
        time.sleep(3)
        self.until(lambda: self.row()["text"] == "Ready, no room linked", 45)

    def leave_and_come_back(self, room, num, linked):
        dial, off = int("%d%06d" % (self.b.prefix, num)), self.b.prefix * 1000000
        self.until(lambda: self.row()["text"] == linked)
        self.host.sendto(dmrd(1234567, dial, voice=RF_HEAD), ("127.0.0.1", self.m.GATE_UDP))
        time.sleep(0.5)
        self.talk(off, 6)
        self.until(lambda: self.row()["text"] == "Ready, no room linked" and room.gone)
        self.talk(dial, 6)
        self.until(lambda: self.row()["text"] == linked)
        room.gone = 0
        time.sleep(3)
        self.talk(off, 6)
        self.until(lambda: self.row()["text"] == "Ready, no room linked" and room.gone)
        self.talk(dial, 6)
        self.until(lambda: self.row()["text"] == linked)

    def goes_and_comes(self, room, linked):
        self.until(lambda: self.row()["text"] == linked)
        room.answers = False
        began = time.time()
        self.until(lambda: self.row()["state"] == "warn", 150)
        print("Told after %.0f s: %s" % (time.time() - began, self.row()["text"]))
        room.answers = True
        self.until(lambda: self.row()["text"] == linked, 180)
        print("Linked again after %.0f s" % (time.time() - began))


@unittest.skipUnless(GATEWAY and BUILT["ysf"] and BUILT["link"], "set ASL_TEST_DMRGATEWAY, ASL_TEST_YSFGATEWAY and ASL_TEST_DMR2YSF to built programs to run")
class RealYsf(RealRooms):
    def test_a_louder_voice_keeps_the_room(self):
        white = bytes.fromhex("93d751219c2f6cd0ef0ff83df1")

        def voice(data):
            if len(data) != 155 or data[:4] != b"YSFD" or data[34] < 2 or data[34] & 1:
                return None
            sent = "".join(format(byte, "08b") for byte in data[35:])[280:384]
            bits = "".join(str(int(sent[n]) ^ (white[at // 8] >> (7 - at % 8) & 1)) for at, n in enumerate(n for row in range(4) for n in range(row, 104, 4)))
            first = bits[1:36:3]
            return first[:4] + bits[91:94], int(first[8:] + bits[90], 2)
        self.louder(self.rooms[0], "Linked to GB-Echo", voice, "52", True)

    def test_a_handheld_that_keys_up_early_gets_the_new_room(self):
        self.keyed_early(("52", "Linked to GB-Echo"), ("74", "Linked to ES-Parrot"))

    def test_the_handheld_can_key_up_during_the_page_s_own_key_up(self):
        self.keyed_over(self.rooms[0], "52", "Linked to GB-Echo")

    def test_an_echo_call_is_kept_and_its_voice_told(self):
        self.echo_kept("52", "Linked to GB-Echo", self.rooms[0], 0.1, False)

    def test_a_line_for_each_call(self):
        self.assertEqual(self.pick("DMR2YSF", "52")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to GB-Echo")
        self.summed_up(self.rooms[0], YSF_FRAMES[:1] + YSF_FRAMES[1:4] * 6 + YSF_FRAMES[4:], 0.1, "1.8", r", [\d.]+% wrong bits", pieces=5)

    def test_the_tune_cycle_through_two_rooms_and_tgif(self):
        one, two = self.rooms[:2]
        began = time.time()
        self.assertEqual(self.pick("DMR2YSF", "52"), (200, "Keyed up on Room 00052 on DMR2YSF for you. Leave the handheld on TG 9 to hear it."))
        self.until(lambda: self.row()["text"] == "Linked to GB-Echo")
        print("Linked after %.1f s" % (time.time() - began))
        self.until(lambda: one.peer)
        time.sleep(4)
        self.heard.clear()
        one.say(YSF_FRAMES)
        self.until(lambda: self.m.status_view()["last"])
        self.assertEqual((self.heard, [self.m.status_view()["last"][key] for key in ("from", "place")]), ([[52, 9, 6]], ["W9NOID", {"net": "DMR2YSF", "tg": "52", "name": "GB-Echo"}]))
        one.heard.clear()
        self.talk(9)
        self.until(lambda: len(one.heard) >= 10)
        self.assertEqual({data[14:24] for data in one.heard}, {b"N0CALL    "})
        for _ in range(2):
            one.gone = 0
            self.assertEqual(self.pick("DMR2YSF", "52")[0], 200)
            self.until(lambda: one.gone and self.row()["text"] == "Linked to GB-Echo")
        one.gone = 0
        self.assertEqual(self.pick("DMR2YSF", "74")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to ES-Parrot")
        self.assertGreater(one.gone, 0)
        self.assertEqual(self.pick("TGIF", "9050")[0], 200)
        self.until(lambda: self.row()["text"] == "Ready, no room linked" and two.gone)
        self.until(lambda: any(int.from_bytes(data[8:11], "big") == 9050 for data in self.masters[1].seen))
        self.assertFalse([data for data in self.masters[0].seen if int.from_bytes(data[8:11], "big") > 999999])

    def test_a_restart_alone_signs_in_again(self):
        self.assertEqual(self.pick("DMR2YSF", "52")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to GB-Echo")
        self.back_alone(self.rooms[0])

    def test_the_handheld_can_leave_and_come_back(self):
        self.assertEqual(self.pick("DMR2YSF", "52")[0], 200)
        self.leave_and_come_back(self.rooms[0], 52, "Linked to GB-Echo")

    @unittest.skipUnless(os.environ.get("ASL_TEST_SLOW"), "set ASL_TEST_SLOW=1 for the test that takes 4 minutes")
    def test_a_room_that_goes_away_is_called_again(self):
        self.assertEqual(self.pick("DMR2YSF", "52")[0], 200)
        self.goes_and_comes(self.rooms[0], "Linked to GB-Echo")


def nxdn_frames(src, room, count=8):
    ids = src.to_bytes(2, "big") + room.to_bytes(2, "big")
    ends = [b"NXDND" + ids + bytes.fromhex(flag + "0f%s0020" % kind) + ids + bytes(7) + bytes.fromhex(kind + "0020") + ids + bytes(7) for flag, kind in (("0581011000", "01"), ("0981011000", "08"))]
    speech = [b"NXDND" + ids + bytes.fromhex("01ac" + part + "00042c000000000216000000000000042c0000000002160000000000") for part in ("c101002e", "8180b745", "41a56066", "01800000")]
    return ends[:1] + [speech[n % 4] for n in range(count)] + ends[1:]


@unittest.skipUnless(GATEWAY and BUILT["nxdn"] and BUILT["nxlink"], "set ASL_TEST_DMRGATEWAY, ASL_TEST_NXDNGATEWAY and ASL_TEST_DMR2NXDN to built programs to run")
class RealNxdn(RealRooms):
    names = ("NXDN",)

    def test_a_handheld_that_keys_up_early_gets_the_new_room(self):
        self.keyed_early(("22022", "Linked to PA Parrot"), ("10200", "Linked to NXDN NA"))

    def test_the_handheld_can_key_up_during_the_page_s_own_key_up(self):
        self.keyed_over(self.rooms[2], "22022", "Linked to PA Parrot")

    def test_an_echo_call_is_kept_and_its_voice_told(self):
        self.echo_kept("22022", "Linked to PA Parrot", self.rooms[2], 0.08, False)

    def test_a_line_for_each_call(self):
        self.assertEqual(self.pick("DMR2NXDN", "22022")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to PA Parrot")
        self.summed_up(self.rooms[2], nxdn_frames(77, 22022, 24), 0.08, "1.9", pieces=4)

    def test_a_typed_id_and_name_ending_reach_the_room(self):
        self.assertEqual(self.m.save_settings({"radio": {"nxid": "4242", "nxend": "2"}})[0], 200)
        self.until(lambda: self.row()["text"] == "Ready, no room linked")
        one = self.rooms[2]
        self.assertEqual(self.pick("DMR2NXDN", "22022")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to PA Parrot")
        self.assertEqual(one.asked, b"NXDNPN0CALL-2  \x56\x06")
        time.sleep(1)
        one.heard.clear()
        self.talk(9)
        self.until(lambda: len(one.heard) >= 10)
        self.assertEqual({data[5:9] for data in one.heard}, {b"\x10\x92\x56\x06"})

    def test_a_louder_voice_keeps_the_room(self):
        def voice(data):
            bits = "".join(format(byte, "08b") for byte in data[15:22])
            return len(data) == 43 and data[9:10] == b"\x01" and (bits[:4] + bits[37:40], int(bits[8:12] + bits[36], 2))
        self.louder(self.rooms[2], "Linked to PA Parrot", voice)

    def test_a_pick_right_after_a_call_to_another_network(self):
        def call(number):
            time.sleep(self.m.RF_HOLD)
            got = len(self.masters[0].seen)
            for words in ("voice header from 1234567 to TG %d", "end of voice transmission from 1234567 to TG %d, 1.1 seconds, BER: 0.0%%"):
                self.m.WATCH.feed("mmdvmhost.service", time.time(), "M: 2026-12-28 12:00:00.000 DMR Slot 2, received RF " + words % number)
                if words.startswith("voice"):
                    self.talk(number)
            self.assertGreater(len(self.masters[0].seen), got)
            one.gone = 0
        one = self.rooms[2]
        self.assertEqual(self.pick("DMR2NXDN", "22022")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to PA Parrot")
        for number in (4000, 3100):
            call(number)
            self.assertEqual(self.pick("DMR2NXDN", "22022")[0], 200)
            self.until(lambda: one.gone and self.row()["text"] == "Linked to PA Parrot")

    def test_the_tune_cycle_through_two_rooms_and_tgif(self):
        one, two = self.rooms[2:4]
        self.assertEqual(self.pick("DMR2NXDN", "22022"), (200, "Keyed up on Room 22022 on DMR2NXDN for you. Leave the handheld on TG 9 to hear it."))
        self.until(lambda: self.row()["text"] == "Linked to PA Parrot")
        self.assertEqual(one.asked, b"NXDNPN0CALL    \x56\x06")
        for src, heard, shown in ((11738, 1234567, "N0CALL"), (77, 22022, "W9NOID"), (34567, 22022, "34567")):
            time.sleep(4)
            self.heard.clear()
            one.say(nxdn_frames(src, 22022))
            self.until(lambda: self.heard and not self.told)
            self.assertEqual((self.heard[0][:2], len(self.heard), self.heard[0][2] >= 6), ([heard, 9], 1, True))
            self.assertEqual([self.m.status_view()["last"][key] for key in ("from", "place")], [shown, {"net": "DMR2NXDN", "tg": "22022", "name": "PA Parrot"}])
        one.heard.clear()
        self.talk(9)
        self.until(lambda: len(one.heard) >= 10)
        self.assertEqual({data[5:9] for data in one.heard}, {b"\x2d\xda\x56\x06"})
        one.gone = 0
        self.assertEqual(self.pick("DMR2NXDN", "10200")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to NXDN NA")
        self.assertGreater(one.gone, 0)
        self.assertEqual(self.pick("TGIF", "9050")[0], 200)
        self.until(lambda: self.row()["text"] == "Ready, no room linked" and two.gone)
        self.until(lambda: any(int.from_bytes(data[8:11], "big") == 9050 for data in self.masters[1].seen))
        self.assertFalse([data for data in self.masters[0].seen if int.from_bytes(data[8:11], "big") > 999999])

    def test_a_restart_alone_signs_in_again(self):
        self.assertEqual(self.pick("DMR2NXDN", "22022")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to PA Parrot")
        self.back_alone(self.rooms[2])

    def test_the_handheld_can_leave_and_come_back(self):
        self.assertEqual(self.pick("DMR2NXDN", "10200")[0], 200)
        self.leave_and_come_back(self.rooms[3], 10200, "Linked to NXDN NA")

    @unittest.skipUnless(os.environ.get("ASL_TEST_SLOW"), "set ASL_TEST_SLOW=1 for the test that takes 4 minutes")
    def test_a_room_that_goes_away_is_called_again(self):
        self.assertEqual(self.pick("DMR2NXDN", "22022")[0], 200)
        self.goes_and_comes(self.rooms[2], "Linked to PA Parrot")


P25_CALL = [bytes.fromhex(row) for row in """
6202020c0b126400008000dc0e1a1910fb8b62f4cd00
6300a6e4cfb549e40384a4ab0002
640000000000d91817342cf12dc6664b02
6500235a0000bf83030121f803a828ab02
6612d6870000b5ab515352fa9d851c0b02
67f09d6a0000c274ede7f3ed055067a302
6819d4260000dc0e1a5838f52a5629f302
69e0eb7b0000a1fbf2b150facf4e8f4302
6a00000200d13a727151ff01090a8b00
6b02020c0b126400008000df0a024100e308010a8b00
6c00a5ebd192e3f18c9a97130002
6d0000000000d91a323030fa0709909b02
6e0000000038e5f881c405ffa620019402
6f000000004dde2222f67d0025457ff302
708000000066eed5eaa925c0133b63b702
71acb8a4005ef5cd203fb9f7fbcebffd02
729bdc7500637c2a7d3aadf7f4ec7ff802
73000002636dda0edb60f7f15ee37c00""".split()]
WORKED = r"(?:, [\d.]+ dB jumps)?(?:, \d+% at the top)?"
SPEECH = bytes.fromhex("ac5cc10273b059ce6393dc4fdd60000000000007eebe681ac59a74b44b66e636e8")
VOICE = tuple(map(bytes.fromhex, (
    "92a00905c899f27716b3a32b0480000000000009dfd34511e2086911ff5dc75d8b",
    "e61d6e35aed3d70573d3284b54b00000000000091fc34d9cc43f6c76efd7c70637",
    "f72e4e059ed1c70001f61f4e43a0000000000009f5c42637d70e4c40bcf3c71111",
    "c40f6e44ccd5f50111a0106c73f000000000000a87c8efe380204e15ebe5fdcff2",
    "3388e233fdaffd4bc562d88731b000000000000bf55a0a6f40fba7139bd4696e6b",
    "75cb823716f175e63353cee7355000000000000995a167e351cec5157bb0e122e7",
)))


def p25_frames(src, room, rounds=3):
    ids = {0x65: room.to_bytes(3, "big"), 0x66: src.to_bytes(3, "big")}
    return [data[:1] + ids.get(data[0], data[1:4]) + data[4:] for data in P25_CALL] * rounds + [b"\x80" + bytes(16)]


@unittest.skipUnless(GATEWAY and BUILT["p25"] and BUILT["p25link"], "set ASL_TEST_DMRGATEWAY, ASL_TEST_P25GATEWAY and ASL_TEST_DMR2P25 to built programs to run")
class RealP25(RealRooms):
    names = ("P25",)

    def test_a_handheld_that_keys_up_early_gets_the_new_room(self):
        self.keyed_early(("22022", "Linked to US-PA Parrot"), ("9050", "Linked to W2ECR"))

    def test_the_handheld_can_key_up_during_the_page_s_own_key_up(self):
        self.keyed_over(self.rooms[4], "22022", "Linked to US-PA Parrot")

    def test_an_echo_call_is_kept_and_its_voice_told(self):
        self.echo_kept("22022", "Linked to US-PA Parrot", self.rooms[4])

    def test_a_line_for_each_call(self):
        self.assertEqual(self.pick("DMR2P25", "22022")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to US-PA Parrot")
        self.summed_up(self.rooms[4], p25_frames(3101234, 22022, 5), 0.02, "1.8", who="3101234", jumps=WORKED)

    def test_the_tune_cycle_through_two_rooms_and_tgif(self):
        one, two = self.rooms[4:6]
        self.assertEqual(self.pick("DMR2P25", "22022"), (200, "Keyed up on Room 22022 on DMR2P25 for you. Leave the handheld on TG 9 to hear it."))
        self.until(lambda: self.row()["text"] == "Linked to US-PA Parrot")
        self.assertEqual(one.asked, b"\xf0N0CALL    ")
        for src in (3101234, 1234567, 3101235):
            time.sleep(4)
            self.heard.clear()
            one.say(p25_frames(src, 22022)[:-1 if src == 3101234 else None], 0.02)
            self.until(lambda: self.heard and not self.told)
            self.assertEqual((self.heard[0][:2], len(self.heard), self.heard[0][2] >= 17), ([src, 9], 1, True), self.heard)
            self.assertEqual([self.m.status_view()["last"][key] for key in ("from", "place")], [str(src) if src != 1234567 else "N0CALL", {"net": "DMR2P25", "tg": "22022", "name": "US-PA Parrot"}])
        self.assertTrue(any("P25 call broke off" in line for line in self.lines))
        one.heard.clear()
        self.talk(9)
        self.until(lambda: one.heard and one.heard[-1][0] == 0x80)
        self.assertEqual([{data[1:4] for data in one.heard if data[0] == kind} for kind in (0x65, 0x66)], [{(22022).to_bytes(3, "big")}, {(1234567).to_bytes(3, "big")}])
        self.assertGreater(len(one.heard), 50)
        one.gone = 0
        self.assertEqual(self.pick("DMR2P25", "9050")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to W2ECR")
        self.assertGreater(one.gone, 0)
        self.assertEqual(self.pick("TGIF", "9050")[0], 200)
        self.until(lambda: self.row()["text"] == "Ready, no room linked" and two.gone)
        self.until(lambda: any(int.from_bytes(data[8:11], "big") == 9050 for data in self.masters[1].seen))
        self.assertFalse([data for data in self.masters[0].seen if int.from_bytes(data[8:11], "big") > 999999])

    def test_a_caller_right_after_another_is_heard_whole(self):
        self.assertEqual(self.pick("DMR2P25", "22022")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to US-PA Parrot")
        self.cut_in(self.rooms[4], p25_frames(3101234, 22022), p25_frames(3101235, 22022), 0.02, 24)

    def test_a_louder_voice_keeps_the_room(self):
        self.louder(self.rooms[4], "Linked to US-PA Parrot", lambda data: data[0] == 0x68 and (data[5] >> 2, (data[5] & 3) << 1 | data[6] >> 7))

    def test_a_restart_alone_signs_in_again(self):
        self.assertEqual(self.pick("DMR2P25", "22022")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to US-PA Parrot")
        self.back_alone(self.rooms[4])

    def test_the_handheld_can_leave_and_come_back(self):
        self.assertEqual(self.pick("DMR2P25", "9050")[0], 200)
        self.leave_and_come_back(self.rooms[5], 9050, "Linked to W2ECR")

    @unittest.skipUnless(os.environ.get("ASL_TEST_SLOW"), "set ASL_TEST_SLOW=1 for the test that takes 4 minutes")
    def test_a_room_that_goes_away_is_called_again(self):
        self.assertEqual(self.pick("DMR2P25", "22022")[0], 200)
        self.goes_and_comes(self.rooms[4], "Linked to US-PA Parrot")


@unittest.skipUnless(GATEWAY and BUILT["dstar"] and BUILT["dstarlink"], "set ASL_TEST_DMRGATEWAY, ASL_TEST_DSTARGATEWAY and ASL_TEST_DMR2DSTAR to built programs to run")
class RealDStar(RealRooms):
    names = ("DSTAR",)

    def shows(self, text, wait=20):
        self.until(lambda: self.row()["text"] == text, wait)

    def test_a_handheld_that_keys_up_early_gets_the_new_room(self):
        self.keyed_early(("XRF012 A", "Linked to XRF012 A"), ("XRF012 C", "Linked to XRF012 C"))

    def test_the_handheld_can_key_up_during_the_page_s_own_key_up(self):
        self.keyed_over(self.rooms[8], "10312", "Linked to XRF012 A")

    def test_an_echo_call_is_kept_and_its_voice_told(self):
        self.echo_kept("ECHO", "Ready, no room linked")

    def test_a_line_for_each_call(self):
        self.assertEqual(self.pick("DMR2DSTAR", "XRF012 A")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to XRF012 A")
        self.summed_up(self.rooms[8], star_frames("W9NOID", 1, "XRF012 A", 90), 0.02, "1.8", r", [\d.]+% wrong bits",
                       lambda heard: star_frames("N0CALL", 2, "XRF012 A", len(heard) - 1, voice=[data[1:] for data in heard]), jumps=WORKED)

    def test_the_tune_cycle_through_rooms_and_tgif(self):
        one, two = self.rooms[8:10]
        self.assertEqual(self.pick("DMR2DSTAR", "XRF012 A"), (200, "Keyed up on Room XRF012 A on DMR2DSTAR for you. Leave the handheld on TG 9 to hear it."))
        self.shows("Linked to XRF012 A")
        self.assertEqual(one.asked, b"N0CALL  BA")
        for at, (call, src, whole) in enumerate((("W9NOID", 10312, True), ("N0ROOM", 10312, False), ("N0CALL", 1234567, True))):
            time.sleep(4)
            self.heard.clear()
            one.say(star_frames(call, at + 1, "XRF012 A", last=whole), 0.02)
            self.until(lambda: self.heard and not self.told)
            self.assertEqual((self.heard[0][:2], len(self.heard), self.heard[0][2] >= 15), ([src, 9], 1, True), self.heard)
            self.assertEqual([self.m.status_view()["last"][key] for key in ("from", "place")], [call, {"net": "DMR2DSTAR", "tg": "10312", "name": ""}])
        one.heard.clear(), one.calls.clear()
        self.talk(9, 30)
        self.until(lambda: one.heard and one.heard[-1][0] & 0x40)
        self.assertEqual((set(one.calls), len(one.heard)), ({"XRF012 AXRF012 GCQCQCQ  N0CALL  DMR "}, 91))
        for room, num, name, asked in ((one, "10314", "XRF012 C", b"N0CALL  BC"), (two, "dcs1 b", "DCS001 B", b"N0CALL  BB"), (one, "XRF012A", "XRF012 A", b"N0CALL  BA")):
            left = next(x for x in (one, two) if x.module)
            left.gone = 0
            self.assertEqual(self.pick("DMR2DSTAR", num)[0], 200)
            self.shows("Linked to " + name)
            self.until(lambda left=left: left.gone)
            self.assertEqual((left.gone > 0, room.asked), (True, asked))
        self.pick("DMR2DSTAR", "DCS001 B")
        self.shows("Linked to DCS001 B")
        time.sleep(3)
        two.heard.clear(), two.calls.clear()
        self.talk(9, 30)
        self.until(lambda: two.heard and two.heard[-1][0] & 0x40)
        self.assertEqual((set(two.calls), len(two.heard)), ({"DCS001 BN0CALL BCQCQCQ  N0CALL  DMR "}, 91))
        two.gone = 0
        self.assertEqual(self.pick("TGIF", "9050")[0], 200)
        self.until(lambda: self.row()["text"] == "Ready, no room linked" and two.gone)
        self.until(lambda: any(int.from_bytes(data[8:11], "big") == 9050 for data in self.masters[1].seen))
        self.assertFalse([data for data in self.masters[0].seen if int.from_bytes(data[8:11], "big") > 999999])

    def test_a_caller_right_after_another_is_heard_whole(self):
        self.assertEqual(self.pick("DMR2DSTAR", "10312")[0], 200)
        self.shows("Linked to XRF012 A")
        self.cut_in(self.rooms[8], star_frames("W9NOID", 40, "XRF012 A"), star_frames("N0ROOM", 50, "XRF012 A"), 0.02, 18)

    def test_echo_and_out_of_it(self):
        one = self.rooms[8]
        self.assertEqual(self.pick("DMR2DSTAR", "10312")[0], 200)
        self.shows("Linked to XRF012 A")
        self.assertEqual(self.pick("DMR2DSTAR", "ECHO")[0], 200)
        self.until(lambda: self.row()["text"] == "Ready, no room linked" and one.gone)
        time.sleep(4)
        self.heard.clear()
        one.heard.clear()
        self.talk(9, 30, SPEECH)
        self.until(lambda: self.heard and not self.told)
        self.assertEqual((self.heard[0][1], self.heard[0][2] >= 24, one.heard), (9, True, []), self.heard)
        self.assertEqual(self.m.status_view()["last"]["place"], {"net": "DMR2DSTAR", "tg": "1", "name": ""})
        self.assertEqual(self.pick("DMR2DSTAR", "10312")[0], 200)
        self.shows("Linked to XRF012 A")

    def test_a_room_that_refuses_and_one_that_is_not_listed(self):
        one = self.rooms[8]
        one.welcome = False
        self.pick("DMR2DSTAR", "10312")
        self.shows(self.m.ROOM_REFUSED)
        time.sleep(8)
        self.assertEqual(self.row()["text"], self.m.ROOM_REFUSED)
        one.welcome = True
        self.assertEqual(self.pick("DMR2DSTAR", "10312")[0], 200)
        self.shows("Linked to XRF012 A")
        time.sleep(self.m.RF_HOLD)
        self.talk(int("2%06d" % (10000 + 500 * 26)), 6)
        self.shows("Room XRF500 A is not in the room list of this Pi.")
        self.assertEqual(self.pick("DMR2DSTAR", "10312")[0], 200)
        self.shows("Linked to XRF012 A")

    def test_a_room_that_hangs_up_waits_for_start(self):
        one = self.rooms[8]
        self.assertEqual(self.pick("DMR2DSTAR", "10312")[0], 200)
        self.shows("Linked to XRF012 A")
        time.sleep(3)
        one.hang_up()
        self.shows(self.m.ROOM_CLOSED)
        self.assertEqual(self.pick("DMR2DSTAR", "10312")[0], 200)
        self.shows("Linked to XRF012 A")

    def test_a_room_that_never_answers_is_told(self):
        self.pick("DMR2DSTAR", "XRF777 B")
        self.shows("The room does not answer. It is called again by itself.", 80)

    def test_a_louder_voice_keeps_the_room(self):
        order = (7, 1, 11, 21, 31, 25, 35, 45, 55, 49, 59, 69)

        def pitch_and_gain(data):
            bits = [data[1 + (at >> 3)] >> (at & 7) & 1 for at in order]
            return not data[0] & 0x40 and [int("".join(map(str, part)), 2) for part in (bits[:6], bits[6:10])]
        self.louder(self.rooms[8], "Linked to XRF012 A", pitch_and_gain, "10312")

    def test_a_restart_alone_signs_in_again(self):
        self.assertEqual(self.pick("DMR2DSTAR", "10312")[0], 200)
        self.shows("Linked to XRF012 A")
        self.back_alone(self.rooms[8])

    def repeater(self, room, link, host, seen):
        name = room.name8.strip() + " B"
        self.assertEqual(self.m.save_net({"action": "save", "was": "DMR2DSTAR", "net": {"repeater": {"call": name[:-2], "module": "B", "link": link, "host": host}}})[0], 200)
        for _again in range(2):
            self.assertEqual(self.pick("DMR2DSTAR", name)[0], 200)
            self.shows("Linked to " + name, 30)
            time.sleep(1.5)
        self.assertEqual((room.calls, room.gone > 0), ([], True))
        room.heard.clear()
        self.talk(9, 30)
        self.until(lambda: room.heard and room.heard[-1][0] & 0x40)
        self.assertEqual((set(room.calls), len(room.heard)), ({seen}, 91))
        time.sleep(2)
        self.heard.clear()
        room.say([(b"" if link == "XRF" else b"\x3a\x80" if data[4] == 0x10 else b"\x20\x80" if data[14] & 0x40 else b"\x1d\x80") + data for data in star_frames("W9NOID", 7, "%-7sB" % name[:-2])], 0.02)
        self.until(lambda: self.heard and not self.told)
        self.assertEqual((self.heard[0][:2], len(self.heard), self.heard[0][2] >= 15), ([88001, 9], 1, True), self.heard)
        self.assertEqual([self.m.status_view()["last"][key] for key in ("from", "place")], ["W9NOID", {"net": "DMR2DSTAR", "tg": "88001", "name": ""}])

    def test_a_repeater_over_dextra(self):
        self.repeater(self.rooms[10], "XRF", "127.0.0.23", "W9RPT  BW9RPT  GCQCQCQ  N0CALL  DMR ")
        self.assertEqual(self.pick("DMR2DSTAR", "10312")[0], 200)
        self.shows("Linked to XRF012 A")

    def test_a_repeater_nobody_can_find(self):
        self.m.save_net({"action": "save", "was": "DMR2DSTAR", "net": {"repeater": {"call": "W9LST", "module": "B", "link": "XRF", "host": "nowhere.invalid"}}})
        self.pick("DMR2DSTAR", "W9LST B")
        self.shows(self.m.REP_UNKNOWN % "W9LST B", 30)

    def test_the_handheld_can_leave_and_come_back(self):
        self.assertEqual(self.pick("DMR2DSTAR", "10312")[0], 200)
        self.leave_and_come_back(self.rooms[8], 10312, "Linked to XRF012 A")

    @unittest.skipUnless(os.environ.get("ASL_TEST_SLOW"), "set ASL_TEST_SLOW=1 for the test that takes 4 minutes")
    def test_a_room_that_goes_away_is_called_again(self):
        self.assertEqual(self.pick("DMR2DSTAR", "10312")[0], 200)
        self.goes_and_comes(self.rooms[8], "Linked to XRF012 A")


@unittest.skipUnless(GATEWAY and BUILT["dstar"] and BUILT["dstarlink"], "set ASL_TEST_DMRGATEWAY, ASL_TEST_DSTARGATEWAY and ASL_TEST_DMR2DSTAR to built programs to run")
@unittest.skipUnless(read("/proc/net/dev").count(":") == 1, "D-Plus signs in to a public server, so this runs only where there is no network")
class RealDPlus(RealRooms):
    names, plus = ("DSTAR",), 1
    shows, repeater = RealDStar.shows, RealDStar.repeater

    def test_a_repeater_over_d_plus(self):
        room = self.rooms[11]
        self.repeater(room, "REF", "127.0.0.24", "KB9XYZ BN0CALL BCQCQCQ  N0CALL  DMR ")
        room.welcome = False
        self.pick("DMR2DSTAR", "KB9XYZ B")
        self.shows(self.m.REP_REFUSED, 30)


@unittest.skipUnless(GATEWAY and BUILT["m17"] and BUILT["m17link"], "set ASL_TEST_DMRGATEWAY, ASL_TEST_M17GATEWAY and ASL_TEST_DMR2M17 to built programs to run")
class RealM17(RealRooms):
    names = ("M17",)

    def shows(self, text, wait=20):
        self.until(lambda: self.row()["text"] == text, wait)

    def test_a_handheld_that_keys_up_early_gets_the_new_room(self):
        self.keyed_early(("440484", "Linked to M17-M17 C"), ("M17-USA A", "Linked to M17-USA A"))

    def test_the_handheld_can_key_up_during_the_page_s_own_key_up(self):
        self.keyed_over(self.rooms[6], "440484", "Linked to M17-M17 C")

    def test_an_echo_call_is_kept_and_its_voice_told(self):
        self.echo_kept("ECHO", "Linked to ECHO")

    def test_a_line_for_each_call(self):
        self.assertEqual(self.pick("DMR2M17", "440484")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to M17-M17 C")
        self.summed_up(self.rooms[6], m17_frames("W9NOID M", 40), 0.04, "1.9", pieces=2, jumps=WORKED)

    def test_the_tune_cycle_through_rooms_and_tgif(self):
        one, two = self.rooms[6:]
        self.assertEqual(self.pick("DMR2M17", "M17-M17 C"), (200, "Keyed up on Room M17-M17 C on DMR2M17 for you. Leave the handheld on TG 9 to hear it."))
        self.shows("Linked to M17-M17 C")
        self.assertEqual((one.asked[:4], m17_name(one.asked[4:10]), one.asked[10:]), (b"CONN", "N0CALL  H", b"C"))
        for at, (call, src, whole) in enumerate((("W9NOID M", 440484, True), ("N0ROOM", 440484, False), ("N0CALL", 1234567, True))):
            time.sleep(4)
            self.heard.clear()
            one.say(m17_frames(call, at + 1, last=whole), 0.04)
            self.until(lambda: self.heard and not self.told)
            self.assertEqual((self.heard[0][:2], len(self.heard), self.heard[0][2] >= 30), ([src, 9], 1, True), self.heard)
            self.assertEqual([self.m.status_view()["last"][key] for key in ("from", "place")], [call.split()[0], {"net": "DMR2M17", "tg": "440484", "name": ""}])
        one.heard.clear()
        self.talk(9, 30)
        self.until(lambda: one.heard and one.heard[-1][34] & 0x80)
        self.assertEqual(({m17_name(data[12:18]) for data in one.heard}, len({data[4:6] for data in one.heard}), len(one.heard) >= 40), ({"N0CALL D"}, 1, True), len(one.heard))
        self.assertTrue(all(m17_sum(data[:52]) == data[52:] for data in one.heard))
        for room, num, name, asked in ((one, "440485", "M17-M17 D", b"D"), (two, "usa a", "M17-USA A", b"A"), (one, "M17 C", "M17-M17 C", b"C")):
            left = next((x for x in (one, two) if x.ping), None)
            left.gone = 0
            self.assertEqual(self.pick("DMR2M17", num)[0], 200)
            self.shows("Linked to " + name)
            self.assertEqual((left.gone > 0, room.asked[10:]), (True, asked))
        one.gone = 0
        self.assertEqual(self.pick("TGIF", "9050")[0], 200)
        self.until(lambda: self.row()["text"] == "Ready, no room linked" and one.gone)
        self.until(lambda: any(int.from_bytes(data[8:11], "big") == 9050 for data in self.masters[1].seen))
        self.assertFalse([data for data in self.masters[0].seen if int.from_bytes(data[8:11], "big") > 999999])

    def test_a_caller_right_after_another_is_heard_whole(self):
        self.assertEqual(self.pick("DMR2M17", "440484")[0], 200)
        self.shows("Linked to M17-M17 C")
        for at, last in enumerate((True, False)):
            self.cut_in(self.rooms[6], m17_frames("W9NOID", 40 + at, last=last), m17_frames("N0ROOM", 50 + at), 0.04, 36)

    def test_a_call_sign_ending_reaches_the_room(self):
        one = self.rooms[6]
        self.assertEqual(self.m.save_settings({"radio": {"m17end": "AB"}})[0], 200)
        self.assertEqual(self.pick("DMR2M17", "440484")[0], 200)
        self.shows("Linked to M17-M17 C")
        self.assertEqual(m17_name(one.asked[4:10]), "N0CALL-AB")
        time.sleep(2)
        one.heard.clear()
        self.talk(9, 30)
        self.until(lambda: one.heard and one.heard[-1][34] & 0x80)
        self.assertEqual({m17_name(data[12:18]) for data in one.heard}, {"N0CALL-AB"})
        time.sleep(3)
        self.heard.clear()
        one.say(m17_frames("N0CALL-XY", 9), 0.04)
        self.until(lambda: self.heard and not self.told)
        self.assertEqual((self.heard[0][:2], self.m.status_view()["last"]["from"]), ([1234567, 9], "N0CALL-XY"))

    def test_echo_and_out_of_it(self):
        one = self.rooms[6]
        self.assertEqual(self.pick("DMR2M17", "440484")[0], 200)
        self.shows("Linked to M17-M17 C")
        self.assertEqual(self.pick("DMR2M17", "ECHO")[0], 200)
        self.until(lambda: self.row()["text"] == "Linked to ECHO" and one.gone)
        time.sleep(4)
        self.heard.clear()
        one.heard.clear()
        self.talk(9, 30, SPEECH)
        self.until(lambda: self.heard and not self.told)
        self.assertEqual((self.heard[0][1], self.heard[0][2] >= 24, one.heard), (9, True, []), self.heard)
        self.assertEqual(self.m.status_view()["last"]["place"], {"net": "DMR2M17", "tg": "1", "name": ""})
        self.assertEqual(self.pick("DMR2M17", "440484")[0], 200)
        self.shows("Linked to M17-M17 C")

    def test_a_room_that_refuses_and_one_without_an_address(self):
        one = self.rooms[6]
        one.welcome = False
        self.pick("DMR2M17", "440484")
        self.shows(self.m.ROOM_REFUSED)
        time.sleep(8)
        self.assertEqual((one.called, self.row()["text"]), (2, self.m.ROOM_REFUSED))
        one.welcome = True
        self.assertEqual(self.pick("DMR2M17", "440484")[0], 200)
        self.shows("Linked to M17-M17 C")
        self.pick("DMR2M17", "M17-OFF A")
        self.shows(self.m.ROOM_NO_NAME)
        self.assertEqual(self.pick("DMR2M17", "440484")[0], 200)
        self.shows("Linked to M17-M17 C")

    def test_a_room_that_hangs_up_is_called_again(self):
        one = self.rooms[6]
        self.assertEqual(self.pick("DMR2M17", "440484")[0], 200)
        self.shows("Linked to M17-M17 C")
        one.welcome, one.ping, called, began = None, 0, one.called, time.time()
        one.sock.sendto(b"DISC", one.peer)
        self.until(lambda: self.row()["state"] == "warn")
        time.sleep(3)
        one.welcome = True
        self.shows("Linked to M17-M17 C")
        print("Linked again after %.1f s and %d calls" % (time.time() - began, one.called - called))
        self.assertLessEqual(one.called - called, 4)

    def test_a_louder_voice_keeps_the_room(self):
        def pitch_and_gain(data):
            bits, part = int.from_bytes(data[36:44], "big"), []
            for at, size in ((55, 7), (50, 5)):
                num = gray = bits >> at & (1 << size) - 1
                while gray:
                    gray >>= 1
                    num ^= gray
                part.append(num)
            return part
        self.louder(self.rooms[6], "Linked to M17-M17 C", pitch_and_gain, "440484")

    def test_a_restart_alone_signs_in_again(self):
        self.assertEqual(self.pick("DMR2M17", "440484")[0], 200)
        self.shows("Linked to M17-M17 C")
        self.back_alone(self.rooms[6])

    def test_the_handheld_can_leave_and_come_back(self):
        self.assertEqual(self.pick("DMR2M17", "440484")[0], 200)
        self.leave_and_come_back(self.rooms[6], 440484, "Linked to M17-M17 C")

    @unittest.skipUnless(os.environ.get("ASL_TEST_SLOW"), "set ASL_TEST_SLOW=1 for the test that takes 4 minutes")
    def test_a_room_that_goes_away_is_called_again(self):
        self.assertEqual(self.pick("DMR2M17", "440484")[0], 200)
        self.goes_and_comes(self.rooms[6], "Linked to M17-M17 C")


@unittest.skipUnless(GATEWAY and all(BUILT.values()), "set ASL_TEST_DMRGATEWAY and the names of all ten room programs to built programs to run")
class RealAll(RealRooms):
    names = ("YSF", "NXDN", "P25", "DSTAR", "M17")

    def test_the_voice_test_passes_for_each_network(self):
        m = self.m
        job = {"running": False, "commits": {bridge.keys[1]: m.PROGRAMS[bridge.keys[1]]["commit"] + m.edits_id(m.PROGRAMS[bridge.keys[1]]) for bridge in m.BRIDGES}}
        m.program_path = lambda key: BUILT[key]
        rows = [m.voice_row(bridge, job) for bridge in m.BRIDGES]
        print("\n".join("%(name)s: %(text)s" % row for row in rows))
        self.assertEqual([(row["name"], row["tone"]) for row in rows], [(name, "ok") for name in ("YSF", "NXDN", "P25", "D-Star", "M17")])

    def test_from_ysf_to_nxdn_to_p25_to_m17_to_d_star_and_back(self):
        ysf, nxdn, p25, m17, dstar = every = self.rooms[:10:2]
        for net, tg, name, room, other, left in (("DMR2YSF", "52", "GB-Echo", ysf, "NXDN", None), ("DMR2NXDN", "22022", "PA Parrot", nxdn, "YSF", ysf), ("DMR2P25", "22022", "US-PA Parrot", p25, "NXDN", nxdn), ("DMR2M17", "440484", "M17-M17 C", m17, "P25", p25), ("DMR2DSTAR", "10312", "XRF012 A", dstar, "M17", m17), ("DMR2YSF", "52", "GB-Echo", ysf, "DSTAR", dstar)):
            for one in every:
                one.gone = 0
            self.assertEqual(self.pick(net, tg)[0], 200)
            self.until(lambda net=net, name=name: self.row(self.m.bridge_named(net))["text"] == "Linked to " + name)
            self.until(lambda other=other, left=left: self.row(getattr(self.m, other))["text"] == "Ready, no room linked" and (left is None or left.gone))
            time.sleep(4)
            for one in every:
                one.heard.clear()
            self.heard.clear()
            self.talk(9)
            self.until(lambda room=room: len(room.heard) >= 10)
            self.assertEqual([len(one.heard) for one in every if one is not room], [0, 0, 0, 0])
            time.sleep(3)
            room.say(*((YSF_FRAMES,) if room is ysf else (nxdn_frames(77, 22022),) if room is nxdn else (m17_frames("W9NOID", 7), 0.04) if room is m17 else (star_frames("W9NOID", 7, "XRF012 A"), 0.02) if room is dstar else (p25_frames(3101234, 22022), 0.02)))
            self.until(lambda: self.heard and not self.told)
            self.assertEqual([self.m.status_view()["last"][key] for key in ("from", "place")], ["3101234" if room is p25 else "W9NOID", {"net": net, "tg": tg, "name": "" if room in (m17, dstar) else name}])


if __name__ == "__main__":
    unittest.main(verbosity=1 if "-v" not in sys.argv else 2)
