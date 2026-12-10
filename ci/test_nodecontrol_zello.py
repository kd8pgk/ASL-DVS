import glob
import importlib.util
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="nc_zello_")


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


nc = load("nc_zello_under_test", newest("nodecontrol_v[0-9]*.py"))


class Slot(unittest.TestCase):
    def setUp(self):
        self.saved = (list(nc._cfg.bridge_nodes), nc._detect_zello)

    def tearDown(self):
        nc._cfg.bridge_nodes, nc._detect_zello = self.saved

    def test_fifth_slot(self):
        self.assertEqual(nc.BRIDGE_SLOT_ZELLO, 4)
        self.assertEqual(nc.BRIDGE_SLOT_COUNT, 5)
        self.assertEqual(nc.BRIDGE_SLOT_LABELS[4], "Zello Bridge")
        self.assertEqual(len(nc.DEFAULT_BRIDGE_NODES), 5)

    def test_blank_slot_means_1918(self):
        nc._cfg.bridge_nodes = ["1999", "1917", "1001", "", ""]
        self.assertEqual(nc._slot_node(nc.BRIDGE_SLOT_ZELLO), "1918")
        nc._cfg.bridge_nodes[4] = "1925"
        self.assertEqual(nc._slot_node(nc.BRIDGE_SLOT_ZELLO), "1925")

    def test_1918_counts_as_a_bridge_only_when_the_bridge_is_installed(self):
        nc._cfg.bridge_nodes = ["1999", "1917", "1001", "", ""]
        nc._detect_zello = lambda: True
        self.assertIn("1918", nc._bridge_set())
        self.assertIn("1918", nc._phone_reserved_nodes())
        self.assertEqual(nc._bridge_slot_of("1918"), nc.BRIDGE_SLOT_ZELLO)
        nc._detect_zello = lambda: False
        self.assertNotIn("1918", nc._bridge_set())
        self.assertIsNone(nc._bridge_slot_of("1918"))

    def test_an_older_four_slot_list_is_padded(self):
        items, err = nc._validate_bridge_nodes(["1999", "1917", "1001", "1900"])
        self.assertIsNone(err)
        self.assertEqual(items, ["1999", "1917", "1001", "1900", ""])
        items, err = nc._validate_bridge_nodes("1999,1917,1001,,abc")
        self.assertIn("Zello Bridge", err)


class Base(unittest.TestCase):
    def setUp(self):
        m = nc
        self.calls = []
        self.saved = {}
        fakes = {
            "_dvs": lambda sub, arg=None: (self.calls.append((sub, arg)), (True, ""))[1],
            "_asterisk": lambda cmd: self.calls.append(("ast", cmd)),
            "_query_linked_nodes": lambda timeout=3: [],
            "_link_wait": lambda node: "linked",
            "_nodelisten_skip_set": lambda: set(),
            "_nodelisten_keep_set": lambda: set(),
            "_nodelisten_tx_relink": lambda: None,
            "_gateway_svc_enter": lambda page: True,
            "_gateway_svc_leave": lambda prev, nxt: None,
            "_cpuweight_apply_for_page": lambda page: None,
            "_phone_all_nodes": lambda: set(),
            "_phone_on": lambda: False,
            "_phone_hangup_all": lambda: None,
            "_log_teardown_survivors_async": lambda what: None,
            "_read_perm_links": lambda: frozenset(),
            "_detect_zello": lambda: True,
        }
        for name, fake in fakes.items():
            self.saved[name] = getattr(m, name)
            setattr(m, name, fake)
        self.saved_sleep = m.time.sleep
        m.time.sleep = lambda s: None
        self.saved_bridges = list(m._cfg.bridge_nodes)
        m._cfg.bridge_nodes = ["1999", "1917", "1001", "", ""]
        m.set_state(has_asl=True, has_dvs=True, has_m17=False, has_svx=False, has_zello=True, page="ASL", status="",
                    current_fav=None, current_fav_node=None, echo_fav=None, svx_tg=None,
                    linked_node=None, linked_nodes=frozenset(), link_known=True)

    def tearDown(self):
        for name, real in self.saved.items():
            setattr(nc, name, real)
        nc.time.sleep = self.saved_sleep
        nc._cfg.bridge_nodes = self.saved_bridges

    def links(self):
        return [c[1] for c in self.calls if c[0] == "ast" and " ilink 3 " in c[1]]


class Tab(Base):
    def test_shape(self):
        self.assertEqual(nc.ALL_PAGES[:4], ("ASL", "ECHO", "SVX", "ZELLO"))
        self.assertEqual(nc.BRIDGE_SLOT_PAGES[nc.BRIDGE_SLOT_ZELLO], {"ZELLO"})
        self.assertIn("ZELLO", nc._PAGE_ENTER)
        self.assertIn(nc.BRIDGE_SLOT_ZELLO, nc._bridge_slot_down_polls)

    def test_entering_the_tab_links_the_bridge(self):
        self.assertEqual(nc._enter_page("ZELLO"), "")
        self.assertTrue(any(l.endswith(" 1918") for l in self.links()), self.calls)

    def test_watchdog_relinks_a_dropped_bridge(self):
        nc._enter_page("ZELLO")
        self.calls.clear()
        saved = (nc._BRIDGE_DOWN_THRESHOLD, nc._BRIDGE_RECONNECT_COOLDOWN)
        try:
            nc._BRIDGE_DOWN_THRESHOLD, nc._BRIDGE_RECONNECT_COOLDOWN = 1, 0
            nc._bridge_slot_last_reconnect[nc.BRIDGE_SLOT_ZELLO] = 0.0
            nc._bridge_watchdog(frozenset())
        finally:
            nc._BRIDGE_DOWN_THRESHOLD, nc._BRIDGE_RECONNECT_COOLDOWN = saved
        self.assertTrue(any(l.endswith(" 1918") for l in self.links()), self.calls)

    def test_no_bridge_installed_no_link(self):
        nc.set_state(has_zello=False)
        nc._enter_page("ZELLO")
        self.assertFalse(any(l.endswith(" 1918") for l in self.links()))

    def test_tab_setting_is_written_to_the_conf(self):
        path = os.path.join(WORK, "asl_dvs.conf")
        saved = (nc.ASL_DVS_CONF, set(nc._cfg.enabled_tabs))
        try:
            nc.ASL_DVS_CONF = path
            nc._cfg.enabled_tabs = set(nc._cfg.enabled_tabs) - {"ZELLO"}
            st = nc.get_state()
            nc._write_conf(list(st.asl_nodes), list(st.talkgroups), list(st.echo_nodes))
            text = open(path).read()
            self.assertIn("zello_tab=off", text)
            self.assertIn("bridge_nodes=1999,1917,1001,,", text)
        finally:
            nc.ASL_DVS_CONF, nc._cfg.enabled_tabs = saved[0], saved[1]


class Status(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(WORK, "override.conf")
        with open(self.path, "w") as fh:
            fh.write('[Service]\nEnvironment=ZELLO_CHANNEL="My %%Chan"\nEnvironment="HEALTH_PORT=8099"\n')
        self.saved = (nc.ZELLO_OVERRIDE, nc.run, nc.zello_bridge_state)
        nc.ZELLO_OVERRIDE = self.path
        nc._zello_live_cache.update(t=-1e9, v=None)
        self.reads = []

    def tearDown(self):
        nc.ZELLO_OVERRIDE, nc.run, nc.zello_bridge_state = self.saved
        nc._zello_live_cache.update(t=-1e9, v=None)

    def test_running_bridge(self):
        nc.run = lambda argv, timeout=3: ("active", 0)
        def state(port, lines):
            self.reads.append(port)
            return {"authenticated": True, "channel_ready": True, "currently_keyed": True, "keyed_by": "alice",
                    "radio_keyed": False, "last_activity": "Keyed: alice", "last_warn": None, "last_error": None}
        nc.zello_bridge_state = state
        z = nc._zello_live()
        self.assertEqual(z["channel"], "My %Chan")
        self.assertTrue(z["logged_in"] and z["ready"])
        self.assertEqual(z["keyed_by"], "alice")
        self.assertEqual(self.reads, ["8099"])
        nc._zello_live()
        self.assertEqual(self.reads, ["8099"], "cached for 3 s")

    def test_stopped_bridge_does_not_read_the_log(self):
        nc.run = lambda argv, timeout=3: ("inactive", 3)
        nc.zello_bridge_state = lambda port, lines: self.fail("log read")
        z = nc._zello_live()
        self.assertFalse(z["running"])
        self.assertEqual(z["channel"], "My %Chan")


class Favorites(Base):
    def setUp(self):
        super().setUp()
        self.ovr = os.path.join(WORK, "override-fav.conf")
        with open(self.ovr, "w") as fh:
            fh.write('[Service]\nEnvironment=ZELLO_USERNAME="u" ZELLO_CHANNEL="Old"\nEnvironment=ZELLO_PASSWORD="p%%w"\n')
        os.chmod(self.ovr, 0o600)
        self.saved["ZELLO_OVERRIDE"] = nc.ZELLO_OVERRIDE
        self.saved["run"] = nc.run
        nc.ZELLO_OVERRIDE = self.ovr
        self.runs = []
        nc.run = lambda argv, timeout=10: (self.runs.append(argv), ("", 0))[1]

    def test_connect_sets_the_channel_restarts_and_links(self):
        ok, msg = nc.action_zello_connect("New Chan", "New")
        self.assertTrue(ok, msg)
        env = nc._zello_env()
        self.assertEqual(env["ZELLO_CHANNEL"], "New Chan")
        self.assertEqual(env["ZELLO_USERNAME"], "u")
        self.assertEqual(env["ZELLO_PASSWORD"], "p%w")
        self.assertEqual(oct(os.stat(self.ovr).st_mode & 0o777), "0o600")
        self.assertIn(["systemctl", "restart", "asl-zello-bridge"], self.runs)
        self.assertTrue(any(l.endswith(" 1918") for l in self.links()))
        self.assertEqual(nc.get_state().page, "ZELLO")

    def test_same_channel_does_not_restart(self):
        nc.action_zello_connect("Old", "Old")
        self.assertNotIn(["systemctl", "restart", "asl-zello-bridge"], self.runs)

    def test_bad_channel_is_refused(self):
        ok, msg = nc.action_zello_connect("a|b", "")
        self.assertFalse(ok)

    def test_disconnect_holds_until_connect_or_reentry(self):
        nc._enter_page("ZELLO")
        ok, _msg = nc.action_zello_disconnect()
        self.assertTrue(ok)
        self.assertTrue(any(c[1].endswith("ilink 1 1918") for c in self.calls if c[0] == "ast"))
        self.calls.clear()
        saved = (nc._BRIDGE_DOWN_THRESHOLD, nc._BRIDGE_RECONNECT_COOLDOWN)
        try:
            nc._BRIDGE_DOWN_THRESHOLD, nc._BRIDGE_RECONNECT_COOLDOWN = 1, 0
            nc._bridge_slot_last_reconnect[nc.BRIDGE_SLOT_ZELLO] = 0.0
            nc._bridge_watchdog(frozenset())
        finally:
            nc._BRIDGE_DOWN_THRESHOLD, nc._BRIDGE_RECONNECT_COOLDOWN = saved
        self.assertEqual(self.links(), [], "the watchdog leaves it off")
        nc._enter_page("ZELLO")
        self.assertFalse(nc.get_state().zello_off)

    def test_favorites_round_trip_through_the_conf(self):
        path = os.path.join(WORK, "asl_dvs_fav.conf")
        saved = nc.ASL_DVS_CONF
        try:
            nc.ASL_DVS_CONF = path
            ok, msg = nc.action_save_zello([{"name": "Net", "channel": "My Net"}, {"name": "", "channel": ""}])
            self.assertTrue(ok, msg)
            self.assertIn("[ZELLO]\n", open(path).read())
            self.assertEqual(nc._zello_parse(path), [("Net", "My Net")])
            self.assertFalse(nc.action_save_zello([{"name": "x", "channel": "a|b"}])[0])
            ok, msg = nc.action_save_zello_favorite("Other", "")
            self.assertTrue(ok, msg)
            self.assertEqual(nc._zello_parse(path), [("Net", "My Net"), ("Other", "Other")])
        finally:
            nc.ASL_DVS_CONF = saved


if __name__ == "__main__":
    unittest.main()
