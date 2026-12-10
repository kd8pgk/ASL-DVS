import glob
import importlib.util
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="nr_svx_")
os.environ["NODERECORDER_CONFIG_DIR"] = os.path.join(WORK, "conf")
os.environ["NODERECORDER_RPT_CONF"] = os.path.join(WORK, "rpt.conf")
os.makedirs(os.environ["NODERECORDER_CONFIG_DIR"], exist_ok=True)
with open(os.environ["NODERECORDER_RPT_CONF"], "w") as fh:
    fh.write("[general]\n")


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("nr_svx_under_test", newest("noderecorder_v[0-9]*.py"))
nt = importlib.util.module_from_spec(spec)
sys.modules["nr_svx_under_test"] = nt
spec.loader.exec_module(nt)

LOG = """Mon Nov 16 10:52:16 2026: Activating link 'ReflectorLink' due to DEFAULT_ACTIVE
Mon Nov 16 10:52:16 2026: ReflectorLogic: Connecting to service 
Mon Nov 16 10:52:16 2026: ReflectorLogic: Authentication OK
Mon Nov 16 10:54:44 2026: ReflectorLogic: Selecting TG #240
Mon Nov 16 10:54:46 2026: ReflectorLogic: Selecting TG #0
Mon Nov 16 10:54:48 2026: Deactivating link ReflectorLink
Mon Nov 16 10:58:54 2026: Activating link 'ReflectorLink' due to DTMF command
Mon Nov 16 10:58:54 2026: ReflectorLogic: Selecting TG #240
Mon Nov 16 10:58:54 2026: *** WARNING[ReflectorLogic]: Could not find audio clip 'talk_group' in context 'Core'
""".splitlines()


class SvxReader(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = os.path.join(self.tmp.name, "svxlink")
        self.saved = (nt.SVX_LOG, dict(nt._svx_cache))
        nt.SVX_LOG = self.log
        nt._svx_cache.update(t=-1e9, v="")

    def tearDown(self):
        nt.SVX_LOG = self.saved[0]
        nt._svx_cache.clear()
        nt._svx_cache.update(self.saved[1])
        self.tmp.cleanup()

    def write(self, lines):
        with open(self.log, "w") as fh:
            fh.write("\n".join(lines) + "\n")

    def text(self, active=True):
        with mock.patch.object(nt, "_svc_active", lambda svc: active):
            return nt.svx_text()

    def test_events_follow_the_last_line_of_each_kind(self):
        self.assertEqual(nt.svx_events(LOG), {"state": "connected", "tg": "240", "link": True})
        self.assertFalse(nt.svx_events(LOG[:6])["link"])
        self.assertEqual(nt.svx_events(LOG[:5])["tg"], "0")
        down = LOG + ["Mon Nov 16 11:00:00 2026: ReflectorLogic: Disconnected from 127.0.0.1:5300: Connection refused"]
        self.assertEqual(nt.svx_events(down)["state"], "down")

    def test_every_situation_has_its_own_text(self):
        self.write(LOG)
        self.assertEqual(self.text(), "TG 240")
        self.write(LOG[:5])
        self.assertEqual(self.text(), "no talkgroup")
        self.write(LOG[:6])
        self.assertEqual(self.text(), "reflector link off")
        self.write(LOG + ["Mon Nov 16 11:00:00 2026: ReflectorLogic: Disconnected from h:5300: refused"])
        self.assertEqual(self.text(), "reflector not connected")
        self.write(["Mon Nov 16 11:00:00 2026: nothing about reflectors"])
        self.assertEqual(self.text(), "talkgroup unknown")
        os.unlink(self.log)
        self.assertEqual(self.text(), "talkgroup unknown")
        self.assertEqual(self.text(active=False), "SvxLink stopped")

    def test_the_answer_is_kept_for_a_few_seconds(self):
        self.write(LOG)
        with mock.patch.object(nt, "_svc_active", lambda svc: True):
            self.assertEqual(nt.svx_now(), "TG 240")
            self.write(LOG[:5])
            self.assertEqual(nt.svx_now(), "TG 240")
            nt._svx_cache["t"] = -1e9
            self.assertEqual(nt.svx_now(), "no talkgroup")


class BridgeFinder(unittest.TestCase):
    def find(self, usrp, dash=("", "", "")):
        nt._bridge_cache.update(t=-60.0, v=None)
        with mock.patch.object(nt, "_usrp_nodes", lambda: usrp), \
                mock.patch.object(nt, "favcfg", lambda: {}), \
                mock.patch.object(nt, "_ini_read", lambda path: {}), \
                mock.patch.object(nt, "dashboard_conf", lambda: {"bridge_list": list(dash), "asl_node": "", "port": 8989,
                                                                  "callsign": "", "bridges": set(), "favs": [], "nets": []}):
            got = nt.bridge_nodes(0)
        nt._bridge_cache.update(t=-60.0, v=None)
        return got

    def test_the_svx_bridge_is_the_node_on_ports_34000_and_32000(self):
        got = self.find({frozenset((34000, 32000)): "1900", frozenset((34001, 32001)): "1999"})
        self.assertEqual((got["svx"], got["svx_src"]), ("1900", "rpt.conf"))
        self.assertEqual(got["digital"], "1999")

    def test_the_node_is_found_on_other_numbers_too(self):
        got = self.find({frozenset((34000, 32000)): "1555"})
        self.assertEqual(got["svx"], "1555")

    def test_node_controllers_fourth_slot_is_used_when_rpt_conf_has_no_match(self):
        got = self.find({}, ("1999", "1917", "1960", "1801"))
        self.assertEqual((got["svx"], got["svx_src"]), ("1801", "Node Controller"))

    def test_node_controllers_third_slot_is_the_phone_bridge_not_svx(self):
        got = self.find({}, ("1999", "1917", "1801"))
        self.assertEqual((got["svx"], got["svx_src"]), ("", ""))

    def test_the_default_applies_only_when_that_node_exists_and_otherwise_nothing(self):
        got = self.find({frozenset((40000, 40001)): "1900"})
        self.assertEqual((got["svx"], got["svx_src"]), ("1900", "default"))
        got = self.find({})
        self.assertEqual((got["svx"], got["svx_src"]), ("", ""))


class Badge(unittest.TestCase):
    def live(self, links, svx="1900", text="TG 240"):
        bridges = {"digital": "1999", "m17": "1917", "svx": svx}
        with mock.patch.object(nt, "bridge_nodes", lambda max_age=30.0: bridges), \
                mock.patch.object(nt, "svx_now", lambda: text), \
                mock.patch.object(nt, "astdb_name", lambda n: ""):
            return nt.live_link(links, True, False, [])

    def test_linked_to_the_svx_bridge_alone_shows_svx_and_the_talkgroup(self):
        got = self.live([{"node": "1900", "state": "ESTABLISHED"}])
        self.assertEqual(got, {"state": "connected", "mode": "SVX", "label": "TG 240", "tag": ""})

    def test_each_situation_text_is_the_label(self):
        for text in ("no talkgroup", "reflector not connected", "reflector link off", "talkgroup unknown", "SvxLink stopped"):
            got = self.live([{"node": "1900", "state": "ESTABLISHED"}], text=text)
            self.assertEqual((got["mode"], got["label"]), ("SVX", text))

    def test_connecting_is_shown(self):
        got = self.live([{"node": "1900", "state": "CONNECTING"}])
        self.assertEqual((got["state"], got["mode"]), ("linking", "SVX"))

    def test_an_allstar_node_stays_the_main_badge_and_svx_goes_in_the_tag(self):
        got = self.live([{"node": "45192", "state": "ESTABLISHED"}, {"node": "1900", "state": "ESTABLISHED"}])
        self.assertEqual((got["mode"], got["label"], got["tag"]), ("ASL", "Node 45192", "SVX TG 240"))

    def test_without_an_svx_bridge_1900_is_an_ordinary_node_as_before(self):
        got = self.live([{"node": "1900", "state": "ESTABLISHED"}], svx="")
        self.assertEqual((got["mode"], got["label"]), ("ASL", "Node 1900"))

    def test_the_svx_bridge_is_not_listed_as_an_allstar_node(self):
        got = self.live([{"node": "45192", "state": "ESTABLISHED"}, {"node": "1900", "state": "ESTABLISHED"}])
        self.assertNotIn("1900", got["label"])

    def test_the_other_bridges_still_work(self):
        bridges = {"digital": "1999", "m17": "1917", "svx": "1900"}
        with mock.patch.object(nt, "bridge_nodes", lambda max_age=30.0: bridges), \
                mock.patch.object(nt, "astdb_name", lambda n: ""):
            got = nt.live_link([{"node": "1999", "state": "ESTABLISHED"}], True, False, [])
        self.assertNotEqual(got["mode"], "SVX")

    def test_the_badge_is_lime_like_node_controllers_svx_tab(self):
        with open(newest("noderecorder_v[0-9]*.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('.lk-badge[data-mode="SVX"]{border-color:rgb(212,255,0)!important;color:rgb(212,255,0)!important}', src)



class SvxFavorites(unittest.TestCase):
    def test_svx_is_a_mode(self):
        self.assertEqual(nt._mode_of("svx"), "SVX")
        self.assertIn("SVX", nt.FAV_MODES)

    def test_talkgroup_is_digits_from_1_to_9_digits(self):
        self.assertEqual(nt._norm_fav_core({"mode": "SVX", "num": "1234"})["num"], "1234")
        for bad in ("0", "abc", "1000000000", ""):
            with self.assertRaises(ValueError, msg=bad):
                nt._norm_fav_core({"mode": "SVX", "num": bad})

    def test_target_is_mode_and_talkgroup(self):
        self.assertEqual(nt.fav_target({"mode": "SVX", "num": "1234"}), "SVX|1234")

    def test_a_saved_svx_favorite_reads_back(self):
        favs = [{"mode": "SVX", "num": "240", "label": "Two forty"}, {"mode": "ASL", "num": "2000", "label": "Hub"}]
        text = nt.render_fav_conf(favs, [], {})
        self.assertIn("[SVX]\nTwo forty|240", text)
        self.assertEqual(nt.parse_fav_conf(text)["favs"], favs)


class SvxControl(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.patches = [
            mock.patch.object(nt, "_svx_ready", lambda: True),
            mock.patch.object(nt, "_svx_send", lambda cmd: (self.sent.append(cmd), True)[1]),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_connect_sends_the_talkgroup_like_node_controller(self):
        r = nt.svx_connect({"mode": "SVX", "num": "1234"})
        self.assertTrue(r["ok"])
        self.assertEqual(self.sent, ["911234#"])

    def test_release_sends_910_then_9(self):
        r = nt.svx_release()
        self.assertTrue(r["ok"])
        self.assertEqual(self.sent, ["910#", "9#"])

    def test_connect_without_control_device_says_so(self):
        with mock.patch.object(nt, "_svx_ready", lambda: False):
            r = nt.svx_connect({"mode": "SVX", "num": "1234"})
        self.assertFalse(r["ok"])
        self.assertIn("control device", r["error"])
        self.assertEqual(self.sent, [])

    def test_tune_connect_routes_svx_to_the_control_device(self):
        r = nt._tune_connect_impl({"mode": "SVX", "num": "1234"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sent, ["911234#"])

    def test_tune_disconnect_routes_svx_to_release(self):
        nt._tune_disconnect_impl({"mode": "SVX", "num": "1234"})
        self.assertEqual(self.sent, ["910#", "9#"])


class SendRefusesAnythingElse(unittest.TestCase):
    def test_only_9_commands_leave_the_process(self):
        with mock.patch.object(nt.os, "open") as opened:
            for cmd in ("8#", "91x#", "91234", "rm -rf /"):
                self.assertFalse(nt._svx_send(cmd), cmd)
            opened.assert_not_called()


class SavedList(unittest.TestCase):
    def test_reads_the_svx_section_of_asl_dvs_conf(self):
        path = os.path.join(WORK, "asl_dvs.conf")
        with open(path, "w") as fh:
            fh.write("[general]\nname=x|1\n\n[SVX]\nnetwork_url=https://x\n# comment\n"
                     "Local Chat|1234\nWorld|999999999\nBad|0\nNoNumber|abc\n")
        with mock.patch.object(nt, "ASL_DVS_CONF", path):
            self.assertEqual(nt._svx_saved_rows(), [("Local Chat", "1234"), ("World", "999999999")])
            rows = nt.tune_list("SVX")
        self.assertTrue(rows["ok"])
        self.assertEqual(rows["rows"], [["1234", "1234 · Local Chat", ""], ["999999999", "999999999 · World", ""]])

    def test_missing_file_is_an_empty_list(self):
        with mock.patch.object(nt, "ASL_DVS_CONF", os.path.join(WORK, "none.conf")):
            rows = nt.tune_list("SVX")
        self.assertEqual((rows["ok"], rows["found"], rows["rows"]), (True, False, []))


class SvxBridgeAndFavorites(unittest.TestCase):
    def setUp(self):
        self.sent, self.cli, self.links = [], [], []
        nt._svx_linked.update(node="", bridge="")
        self.patches = [
            mock.patch.object(nt, "_svx_ready", lambda: True),
            mock.patch.object(nt, "_svx_send", lambda cmd: (self.sent.append(cmd), True)[1]),
            mock.patch.object(nt, "bridge_nodes", lambda *a: {"digital": "1999", "m17": "1917", "svx": "1900"}),
            mock.patch.object(nt, "rpt_links", lambda *a, **k: (True, [{"node": n, "state": "ESTABLISHED"} for n in self.links])),
            mock.patch.object(nt, "ilink", self.ilink),
            mock.patch.object(nt, "perm_links", lambda node: frozenset()),
            mock.patch.object(nt, "_connect_node", lambda: ("12345", "")),
            mock.patch.object(nt, "fav_load", lambda: [{"mode": "SVX", "num": "240", "label": "TG 240"}]),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        nt._svx_linked.update(node="", bridge="")

    def ilink(self, node, op, peer):
        self.cli.append((node, op, peer))
        if op == 3:
            self.links.append(peer)
        elif peer in self.links:
            self.links.remove(peer)
        return True, ""

    def test_connect_links_the_bridge_node_first(self):
        r = nt._tune_connect_impl({"mode": "SVX", "num": "240"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.cli, [("12345", 3, "1900")])
        self.assertEqual(self.sent, ["91240#"])
        self.assertIn("1900", r["message"])

    def test_a_linked_bridge_is_left_alone(self):
        self.links = ["1900"]
        nt._tune_connect_impl({"mode": "SVX", "num": "240"})
        self.assertEqual(self.cli, [])
        self.assertEqual(self.sent, ["91240#"])

    def test_release_unlinks_only_a_bridge_it_linked(self):
        nt._tune_connect_impl({"mode": "SVX", "num": "240"})
        nt._tune_disconnect_impl({"mode": "SVX", "num": "240"})
        self.assertEqual(self.cli, [("12345", 3, "1900"), ("12345", 1, "1900")])
        self.cli = []
        self.links = ["1900"]
        nt._tune_connect_impl({"mode": "SVX", "num": "240"})
        nt._tune_disconnect_impl({"mode": "SVX", "num": "240"})
        self.assertEqual(self.cli, [])
        self.assertEqual(self.links, ["1900"])

    def test_a_svx_favorite_disconnect_releases_the_talkgroup(self):
        r = nt._fav_disconnect_impl(0)
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sent, ["910#", "9#"])

    def test_no_node_still_tunes_the_talkgroup(self):
        with mock.patch.object(nt, "_connect_node", lambda: ("", "Set the node on the Setup tab first.")):
            r = nt._tune_connect_impl({"mode": "SVX", "num": "240"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.cli, [])
        self.assertEqual(self.sent, ["91240#"])


class SvxPageTables(unittest.TestCase):
    def test_every_tune_mode_has_a_hint_a_noun_and_a_pattern(self):
        js = nt._JS
        modes = re.search(r"const TN_MODES = \[([^\]]*)\]", js).group(1)
        for m in re.findall(r"'(\w+)'", modes):
            for table in ("TN_HINT", "TN_TYPED"):
                body = re.search(table + r" = \{(.*?)\};", js, re.S).group(1)
                self.assertRegex(body, r"(?:^|[\s,{])" + m + r":", f"{table} has no {m}")
            if m != "DMR":
                body = re.search(r"TN_NOUN = \{(.*?)\};", js, re.S).group(1)
                self.assertRegex(body, r"(?:^|[\s,{])" + m + r":", f"TN_NOUN has no {m}")


class SvxSchedule(unittest.TestCase):
    def test_a_schedule_entry_is_linked_while_the_svx_bridge_is(self):
        with mock.patch.object(nt, "_connect_node", lambda: ("12345", "")), \
                mock.patch.object(nt, "bridge_nodes", lambda *a: {"digital": "1999", "m17": "1917", "svx": "1900"}), \
                mock.patch.object(nt, "rpt_links", lambda *a, **k: (True, [{"node": "1900", "state": "ESTABLISHED"}])):
            self.assertTrue(nt._entry_linked({"mode": "SVX", "num": "240"}))
        with mock.patch.object(nt, "_connect_node", lambda: ("12345", "")), \
                mock.patch.object(nt, "bridge_nodes", lambda *a: {"digital": "1999", "m17": "1917", "svx": "1900"}), \
                mock.patch.object(nt, "rpt_links", lambda *a, **k: (True, [{"node": "1999", "state": "ESTABLISHED"}])):
            self.assertFalse(nt._entry_linked({"mode": "SVX", "num": "240"}))

    def test_svx_is_a_schedule_mode(self):
        self.assertIn("SVX: {num: 'Talkgroup'}", nt._JS)
        entry = nt.schedule_norm_entry({"name": "Net", "enabled": True, "days": [0], "start": "20:00", "end": "21:00",
                                        "target": {"mode": "SVX", "num": "240"}, "format": "ulaw"}, check_target=True)
        self.assertEqual((entry["target"]["mode"], entry["target"]["num"]), ("SVX", "240"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
