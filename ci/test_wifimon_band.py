import copy
import glob
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load():
    path = max(glob.glob(os.path.join(ROOT, "wifimon_v[0-9]*.py")),
               key=lambda f: [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]])
    spec = importlib.util.spec_from_file_location("wm_band", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["wm_band"] = mod
    spec.loader.exec_module(mod)
    return mod


wm = load()
MAC = "02:11:22:33:44:55"
HOME = "11111111-2222-3333-4444-555555555555"
OTHER = "99999999-2222-3333-4444-555555555555"


class World:
    def __init__(self):
        self.now = 1000.0
        self.profiles = {HOME: {"name": "Home", "ssid": "Home", "band": "", "auto": "yes", "mac": "", "temp": False}}
        self.aps = [{"ssid": "Home", "bssid": "aa:aa:aa:aa:aa:24", "freq": 2437, "dbm": -72, "speed": 65.0, "joins": True, "answers": True},
                    {"ssid": "Home", "bssid": "aa:aa:aa:aa:aa:50", "freq": 5180, "dbm": -64, "speed": 300.0, "joins": True, "answers": True}]
        self.active, self.ap = HOME, self.aps[0]
        self.rx = self.tx = 0
        self.pps = 1
        self.log = []
        self.ups = []
        self.made = 0
        self.seen_iw = True

    def pass_time(self, secs):
        self.now += max(0.0, float(secs or 0))
        self.rx += int(self.pps * secs)
        self.tx += int(self.pps * secs)
        return False

    def listed(self):
        return [a for a in self.aps if a["dbm"] > -90 and not a.get("gone")]

    def join(self, uid):
        p = self.profiles[uid]
        lo, hi = {"a": (4900, 5925), "bg": (2400, 2500)}.get(p["band"], (2400, 5925))
        fits = [a for a in self.listed() if a["ssid"] == p["ssid"] and lo <= a["freq"] <= hi and a["joins"]]
        self.ups.append((p["name"], p["band"]))
        if not fits:
            self.active, self.ap = None, None
            return False, "the network could not be found"
        self.active, self.ap = uid, max(fits, key=lambda a: a["dbm"])
        return True, ""

    def nmcli(self, args, timeout=30):
        self.log.append(list(args))
        a = [x for x in args if x != "--temporary"]
        if a[:2] == ["device", "wifi"]:
            return True, ""
        if a[:2] == ["connection", "clone"]:
            self.made += 1
            uid = "%08d-0000-0000-0000-000000000000" % self.made
            self.profiles[uid] = dict(self.profiles[a[3]], name=a[4], temp="--temporary" in args)
            return True, ""
        if a[:2] == ["connection", "modify"]:
            p = self.profiles[a[3]]
            for k, v in zip(a[4::2], a[5::2]):
                key = {"connection.autoconnect": "auto", "802-11-wireless.band": "band",
                       "802-11-wireless.cloned-mac-address": "mac"}.get(k)
                if key:
                    p[key] = v
            return True, ""
        if a[:2] == ["connection", "delete"]:
            if self.active == a[3]:
                self.active, self.ap = None, None
            del self.profiles[a[3]]
            return True, ""
        if "up" in a:
            return self.join(a[a.index("uuid") + 1])
        raise AssertionError(args)

    def text(self, cmd, timeout=5):
        if cmd[:3] == ["iw", "dev", "wlan0"]:
            if not self.seen_iw:
                return ""
            if cmd[3] == "link":
                if not self.ap:
                    return "Not connected.\n"
                a = self.ap
                return ("Connected to %s (on wlan0)\n\tSSID: %s\n\tfreq: %d\n\tsignal: %d dBm\n\trx bitrate: %s MBit/s\n\ttx bitrate: 6.0 MBit/s\n"
                        % (a["bssid"], a["ssid"], a["freq"], a["dbm"], a["speed"]))
            return "".join("BSS %s(on wlan0)\n\tfreq: %d\n\tsignal: %d.00 dBm\n\tSSID: %s\n"
                           % (a["bssid"], a["freq"], a["dbm"], a["ssid"]) for a in self.listed())
        if cmd[0] == "ping":
            return ""
        joined = " ".join(cmd)
        if "UUID,NAME,TYPE,ACTIVE" in joined:
            return "".join("%s:%s:802-11-wireless:%s\n" % (u, p["name"], "yes" if u == self.active else "no")
                           for u, p in self.profiles.items())
        if "UUID,DEVICE,NAME" in joined:
            return "%s:wlan0:%s\n" % (self.active, self.profiles[self.active]["name"]) if self.active else ""
        if "UUID,TYPE" in joined:
            return "".join("%s:802-11-wireless\n" % u for u in self.profiles)
        if "connection.id,connection.uuid" in joined:
            return "".join("connection.id:%s\nconnection.uuid:%s\n802-11-wireless.ssid:%s\nconnection.autoconnect:%s\n"
                           "802-11-wireless.band:%s\n802-11-wireless.mode:infrastructure\n"
                           % (p["name"], u, p["ssid"], p["auto"], p["band"]) for u, p in self.profiles.items())
        if "IN-USE,SSID,BSSID" in joined:
            return "".join("%s:%s:%s:1:%d MHz:%d:WPA2\n" % ("*" if a is self.ap else " ", a["ssid"], a["bssid"].replace(":", "\\:"),
                                                          a["freq"], max(0, min(100, round(100 - (-40 - a["dbm"]) / 0.6))))
                           for a in self.aps)
        raise AssertionError(cmd)

    def sys(self, name):
        return {"address": MAC, "statistics/rx_packets": str(self.rx), "statistics/tx_packets": str(self.tx),
                "statistics/multicast": "0", "carrier": "1"}.get(name)


class Base(unittest.TestCase):
    def setUp(self):
        self.w = w = World()
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        stop = mock.Mock()
        stop.is_set.return_value = False
        stop.wait.side_effect = w.pass_time
        patches = {
            "CONFIG_DIR": d, "CONFIG_FILE": os.path.join(d, "wifimon.conf"), "STATE_FILE": os.path.join(d, "state.json"),
            "_run_text": w.text, "_nmcli_ok": w.nmcli, "_read_sys": w.sys, "_shutdown_event": stop,
            "_nm_on": lambda: True, "_wifi_backend": lambda: "nmcli", "_has_5ghz": lambda: True,
            "_has_5ghz_cache": {"wlan0": True}, "_current_ssid": lambda: w.ap["ssid"] if w.ap else None,
            "_has_carrier": lambda: w.ap is not None, "_get_gateway": lambda: "192.168.1.1", "_read_text": self.read_text,
            "_ping_once": lambda host: (bool(w.ap and w.ap["answers"]), 5.0),
            "_band": copy.deepcopy(wm._band), "_band_cfg": dict(wm._band_cfg), "_band_traffic": dict(wm._band_traffic),
            "_aim_at": dict(wm._aim_at), "_grace_until": None, "_pending": None, "_job": None, "_hotspot": {},
        }
        for name, value in patches.items():
            p = mock.patch.object(wm, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(wm.time, "monotonic", lambda: w.now)
        p.start()
        self.addCleanup(p.stop)
        wm._band_ask.clear()
        wm._wd_update(connected=True, last_good_ssid="Home")
        self.addCleanup(self.nothing_left_behind)

    def read_text(self, path):
        if path.startswith("/proc"):
            return None
        try:
            with open(path, encoding="utf-8") as f:
                return f.read()
        except OSError:
            return None

    def nothing_left_behind(self):
        self.assertTrue(wm._action_lock.acquire(blocking=False), "the action lock was left held")
        wm._action_lock.release()

    def run_for(self, secs, until=None):
        end = self.w.now + secs
        while self.w.now < end:
            wm._wd_update(connected=bool(self.w.ap and self.w.ap["answers"]))
            wm._band_tick()
            if until and until():
                return True
            self.w.pass_time(5)
        return False

    def on5(self):
        return wm._band["state"] == "on"

    def turn_on(self, **more):
        wm._band_cfg.update(on=True, **more)


class Band(Base):
    def test_off_runs_nothing(self):
        self.run_for(1200)
        self.assertEqual((self.w.log, wm._band["note"]), ([], ""))

    def test_check_now_only_listens(self):
        for on in (False, True):
            wm._band_cfg["on"] = on
            for _ in range(6):
                wm._band_ask.set()
                wm._band_tick()
                self.assertFalse(wm._band_ask.is_set())
                self.w.pass_time(1)
        self.assertEqual(wm._band["heard"], -64)
        self.assertIn("-64 dBm: strong enough", wm._band["note"])
        self.assertEqual((self.w.ups, wm._band["hits"]), ([], 0))

    def test_moves_after_three_good_checks_and_leaves_the_saved_profile_alone(self):
        before = dict(self.w.profiles[HOME])
        self.turn_on()
        start = self.w.now
        self.assertTrue(self.run_for(900, self.on5))
        self.assertGreaterEqual(self.w.now - start, 120)
        self.assertEqual(self.w.ap["freq"], 5180)
        self.assertEqual(self.w.profiles[HOME], before)
        mine = self.w.profiles[self.w.active]
        self.assertEqual((mine["name"], mine["band"], mine["auto"], mine["mac"], mine["temp"]), ("WifiMon 5 GHz", "a", "no", MAC, True))
        self.assertIn("300 Mbit/s, it was 65 on 2.4 GHz", wm._band["note"])
        self.assertEqual(wm._grace_remaining(), 0)
        self.assertEqual([p["ssid"] for p in wm._nm_wifi_profiles()], ["Home"])
        self.assertEqual(wm._nm_active_uuid(), HOME)
        self.assertEqual(json.loads(wm._section_text("settings", wm.STATE_FILE))["band5"]["back"], "Home")
        for args in self.w.log:
            if args[:2] == ["connection", "modify"]:
                self.assertIn("--temporary", args)
                self.assertNotIn(HOME, args)

    def test_waits_while_audio_is_passing(self):
        self.turn_on()
        self.w.pps = 50
        self.assertFalse(self.run_for(3600, self.on5))
        self.assertEqual(self.w.log, [])
        self.w.pps = 1
        wm._band["hits"] = 3
        self.assertTrue(self.run_for(900, self.on5))

    def test_slow_voice_modes_count_as_traffic(self):
        self.turn_on()
        self.w.pps = 10
        self.assertFalse(self.run_for(1800, self.on5))
        self.assertEqual(self.w.ups, [])

    def test_goes_back_when_slower_and_waits_longer_each_time(self):
        self.w.aps[1]["speed"] = 12.0
        self.turn_on()
        waits = []
        for _ in range(5):
            self.assertTrue(self.run_for(5 * 3600, lambda: "Back on" in wm._band["note"]))
            self.assertIn("5 GHz was slower, 12 Mbit/s against 65", wm._band["note"])
            self.assertEqual((wm._band["state"], self.w.ap["freq"], self.w.ups[-1]), ("idle", 2437, ("WifiMon 2.4 GHz", "bg")))
            waits.append(round((wm._band["retry"] - self.w.now) / 60))
            wm._band["note"] = ""
            self.assertEqual(wm._grace_remaining(), 0)
        self.assertEqual(waits, [30, 60, 120, 240, 240])
        self.assertEqual(sum(1 for p in self.w.profiles.values() if p["name"] in wm._BAND_COPIES.values()), 1)

    def test_goes_back_when_it_does_not_join(self):
        self.w.aps[1]["joins"] = False
        self.turn_on()
        self.assertTrue(self.run_for(1800, lambda: "Back on" in wm._band["note"]))
        self.assertIn("it did not join", wm._band["note"])
        self.assertEqual(self.w.ap["freq"], 2437)

    def test_goes_back_when_checks_are_lost(self):
        self.w.aps[1]["answers"] = False
        self.turn_on()
        self.assertTrue(self.run_for(1800, lambda: "Back on" in wm._band["note"]))
        self.assertIn("checks were lost", wm._band["note"])

    def test_goes_back_when_it_fades_or_drops(self):
        for change, words in (({"dbm": -82}, "faded to -82"), ({"answers": False}, "the connection was lost")):
            with self.subTest(words):
                self.w.aps[1].update(dbm=-64, answers=True)
                wm._band.update(state="idle", retry=0.0, due=0.0, hits=0)
                self.turn_on()
                self.assertTrue(self.run_for(1800, self.on5))
                self.assertFalse(self.run_for(600, lambda: not self.on5()))
                self.w.aps[1].update(change)
                start = self.w.now
                self.assertTrue(self.run_for(120, lambda: not self.on5()))
                self.assertLess(self.w.now - start, 60)
                self.assertIn(words, wm._band["note"])
                self.assertEqual(self.w.ap["freq"], 2437)

    def test_short_fade_is_ignored(self):
        self.turn_on()
        self.assertTrue(self.run_for(1800, self.on5))
        for _ in range(10):
            self.w.aps[1]["dbm"] = -82
            self.run_for(20)
            self.w.aps[1]["dbm"] = -64
            self.run_for(10)
        self.assertTrue(self.on5())

    def test_uses_the_saved_profile_when_the_copy_fails_on_the_way_back(self):
        self.turn_on()
        self.assertTrue(self.run_for(1800, self.on5))
        real = self.w.nmcli
        with mock.patch.object(wm, "_nmcli_ok", lambda a, timeout=30: (False, "no") if "clone" in a else real(a)):
            self.w.aps[1]["dbm"] = -85
            self.assertTrue(self.run_for(120, lambda: not self.on5()))
        self.assertEqual(self.w.ups[-1], ("Home", ""))
        self.assertEqual(self.w.ap["freq"], 2437)

    def test_does_not_keep_dropping_the_link_when_24_does_not_join(self):
        self.turn_on()
        self.assertTrue(self.run_for(1800, self.on5))
        self.w.aps[0]["joins"] = False
        self.w.aps[1]["dbm"] = -85
        self.assertTrue(self.run_for(120, lambda: not self.on5()))
        self.assertIn("Still on", wm._band["note"])
        self.assertEqual(self.w.ap["freq"], 5180)
        ups = len(self.w.ups)
        self.run_for(1500)
        self.assertEqual(len(self.w.ups), ups)
        self.w.aps[0]["joins"] = True
        self.assertTrue(self.run_for(900, lambda: bool(self.w.ap) and self.w.ap["freq"] == 2437))

    def test_notices_when_networkmanager_goes_back(self):
        self.turn_on()
        self.assertTrue(self.run_for(1800, self.on5))
        self.w.active, self.w.ap = HOME, self.w.aps[0]
        self.run_for(10)
        self.assertEqual(wm._band["state"], "idle")
        self.assertIn("by itself", wm._band["note"])
        self.assertEqual(list(self.w.profiles), [HOME])
        self.assertGreater(wm._band["retry"], self.w.now)

    def test_picks_up_after_a_restart(self):
        self.w.profiles["x"] = {"name": "WifiMon 5 GHz", "ssid": "Home", "band": "a", "auto": "no", "mac": MAC, "temp": True}
        self.w.active, self.w.ap = "x", self.w.aps[1]
        self.turn_on(back="Home")
        wm._band_tidy()
        self.assertIn("x", self.w.profiles)
        self.run_for(10)
        self.assertTrue(self.on5())
        self.w.aps[1]["dbm"] = -85
        self.assertTrue(self.run_for(120, lambda: not self.on5()))
        self.assertEqual(self.w.ap["freq"], 2437)

    def test_turning_it_off_leaves_the_link_where_it_is(self):
        self.turn_on()
        self.assertTrue(self.run_for(1800, self.on5))
        ups = list(self.w.ups)
        wm._band_cfg["on"] = False
        self.run_for(600)
        self.assertEqual((self.w.ups, self.w.ap["freq"], wm._band["state"]), (ups, 5180, "idle"))

    def test_another_saved_network_on_5(self):
        self.w.profiles[OTHER] = {"name": "Far", "ssid": "Far-5G", "band": "", "auto": "yes", "mac": "", "temp": False}
        self.w.aps[1]["ssid"] = "Far-5G"
        self.turn_on(net="Far-5G")
        self.assertTrue(self.run_for(1800, self.on5))
        self.assertEqual((self.w.ap["ssid"], self.w.profiles[self.w.active]["mac"]), ("Far-5G", ""))
        self.w.aps[1]["dbm"] = -85
        self.assertTrue(self.run_for(120, lambda: not self.on5()))
        self.assertEqual((self.w.ap["ssid"], self.w.ap["freq"]), ("Home", 2437))

    def test_a_network_set_to_24_only_is_not_moved(self):
        self.w.profiles[HOME]["band"] = "bg"
        self.turn_on()
        self.run_for(1800)
        self.assertEqual(self.w.ups, [])
        self.assertIn("2.4 GHz only in its Options", wm._band["note"])

    def test_an_access_point_that_is_gone_does_not_count(self):
        self.w.aps[1]["gone"] = True
        self.turn_on()
        self.run_for(900)
        self.assertEqual((self.w.ups, wm._band["heard"]), ([], None))

    def test_check_now_while_something_else_runs(self):
        h = mock.Mock()
        wm._aim_public()
        wm._Handler._handle_band_check(h)
        self.assertEqual((h._json.call_args[0][0], wm._band_ask.is_set()), (409, False))
        self.w.pass_time(60)
        wm._Handler._handle_band_check(h)
        self.assertEqual((h._json.call_args[0][0], wm._band_ask.is_set()), (200, True))

    def test_says_what_is_heard(self):
        self.turn_on()
        self.w.aps[1]["dbm"] = -78
        self.run_for(60)
        self.assertIn("-78 dBm. It moves at -70 or better", wm._band["note"])
        self.w.aps[1].update(ssid="Neighbour")
        wm._band["due"] = 0
        self.run_for(10)
        self.assertIn('"Home" is not heard on 5 GHz. 1 other', wm._band["note"])
        del self.w.aps[1]
        wm._band["due"] = 0
        self.run_for(10)
        self.assertIn("No 5 GHz signal is heard at all", wm._band["note"])
        self.assertEqual(self.w.ups, [])

    def test_keeps_out_of_the_way(self):
        self.turn_on()
        for name, value in (("_pending", {"id": "x"}), ("_job", {"state": "running", "steps": []}), ("_hotspot", {"active": True}),
                            ("_grace_until", 1e9), ("_reconnecting", True)):
            with self.subTest(name), mock.patch.object(wm, name, value):
                self.run_for(900)
                self.assertEqual(self.w.log, [])
                if name == "_grace_until":
                    self.assertEqual(wm._grace_until, 1e9)
        end = self.w.now + 900
        while self.w.now < end:
            wm._aim_public()
            wm._band_tick()
            self.w.pass_time(1)
        self.assertEqual(self.w.log, [])

    def test_an_error_does_not_leave_it_stuck(self):
        self.turn_on()
        with mock.patch.object(wm, "_band_copy", side_effect=RuntimeError("x")), mock.patch.object(wm.log, "exception"):
            self.assertTrue(self.run_for(1800, lambda: "unexpected error" in wm._band["note"]))
        self.assertEqual((wm._band["state"], wm._grace_remaining()), ("idle", 0))

    def test_settings_are_kept_and_checked(self):
        wm._save_state({"settings": {"check_interval": 17}})
        h = mock.Mock()
        h.client_address = ("127.0.0.1", 1)
        for bad in ({}, {"on": 1}, {"at": -71}, {"at": True}, {"net": 5}):
            wm._Handler._handle_band(h, dict(bad, confirm=True))
            self.assertEqual(h._json.call_args[0][0], 400, bad)
        wm._Handler._handle_band(h, {"on": True})
        self.assertEqual(h._json.call_args[0][0], 400)
        wm._Handler._handle_band(h, {"confirm": True, "net": "Nowhere"})
        self.assertEqual(h._json.call_args[0][0], 409)
        self.assertFalse(wm._band_cfg["on"])
        wm._Handler._handle_band(h, {"confirm": True, "on": True, "at": -75, "net": "Home"})
        self.assertEqual(h._json.call_args[0][0], 200)
        wm._band_cfg.update(on=False, at=-70, net="", back="")
        wm._band_load()
        self.assertEqual(wm._band_cfg, {"on": True, "at": -75, "net": "Home", "back": ""})
        self.assertEqual(json.loads(wm._section_text("settings", wm.STATE_FILE))["settings"], {"check_interval": 17})
        wm._save_state({"band5": {"on": "yes", "at": -20, "net": 5}})
        wm._band_cfg.update(on=False, at=-70, net="", back="")
        wm._band_load()
        self.assertEqual(wm._band_cfg, {"on": False, "at": -70, "net": "", "back": ""})

    def test_a_24_only_adapter(self):
        h = mock.Mock()
        h.client_address = ("127.0.0.1", 1)
        with mock.patch.object(wm, "_has_5ghz_cache", {"wlan0": False}), mock.patch.object(wm, "_has_5ghz", lambda: False):
            self.assertIn("2.4 GHz only", wm._band_public()["why"])
            wm._Handler._handle_band(h, {"confirm": True, "on": True})
            self.assertEqual(h._json.call_args[0][0], 409)
            wm._Handler._handle_band_check(h)
            self.assertEqual(h._json.call_args[0][0], 409)
            self.turn_on()
            self.run_for(900)
        self.assertEqual(self.w.log, [])


class Aim(Base):
    def test_connected(self):
        a = wm._aim_public()
        self.assertEqual((a["ok"], a["joined"], a["signal"], a["band"], a["channel"], a["ssid"], a["rx"]),
                         (True, True, -72, "2.4 GHz", 6, "Home", 65.0))
        self.assertEqual(self.w.log, [])

    def test_not_connected_uses_the_last_network(self):
        self.w.active = self.w.ap = None
        self.w.aps.append({"ssid": "Stranger", "bssid": "bb:aa:aa:aa:aa:24", "freq": 2412, "dbm": -40, "speed": 1, "joins": True, "answers": True})
        for _ in range(9):
            a = wm._aim_public()
            self.w.pass_time(1)
        self.assertEqual((a["ok"], a["joined"], a["ssid"], a["signal"]), (True, False, "Home", -64))
        self.assertEqual(len(self.w.log), 2)
        self.w.aps[:2] = []
        self.assertIn("no saved network is heard", wm._aim_public()["message"])

    def test_without_iw(self):
        self.w.seen_iw = False
        with mock.patch.object(wm, "_read_text", lambda p: "wlan0: 0000   50.  -61.  -256        0      0      0      0      0        0\n"):
            a = wm._aim_public()
        self.assertEqual((a["ok"], a["signal"], a["band"]), (True, -61, None))
        self.assertEqual([x["signal"] for x in wm._air_list()], [-64, -72])
        self.turn_on()
        self.run_for(20)
        self.assertIn("needs iw", wm._band["note"])

    def test_percent_to_dbm(self):
        self.assertEqual([wm._pct_to_dbm(p) for p in (100, 50, 0, 130)], [-40, -70, -100, -40])


if __name__ == "__main__":
    unittest.main()
