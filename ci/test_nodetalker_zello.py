import glob
import importlib.util
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="nt_zello_")
os.environ["NODETALKER_SUITELOG"] = os.path.join(WORK, "suitelog.jsonl")
os.environ["NODETALKER_SUITELOG_FLAG"] = os.path.join(WORK, "suitelog.on")
os.environ.setdefault("NODETALKER_CONFIG_DIR", os.path.join(WORK, "nt"))
os.environ["NODETALKER_ZELLO_OVERRIDE"] = os.path.join(WORK, "override.conf")
os.environ["NODETALKER_ASL_DVS_CONF"] = os.path.join(WORK, "asl_dvs.conf")


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("nt_zello_under_test", newest("nodetalker_v[0-9]*.py"))
nt = importlib.util.module_from_spec(spec)
sys.modules["nt_zello_under_test"] = nt
spec.loader.exec_module(nt)
with open(spec.origin, encoding="utf-8") as _fh:
    SRC = _fh.read()

OVERRIDE = nt.ZELLO_OVERRIDE
SAMPLE = """[Service]
Environment=ZELLO_USERNAME="kd8pgk" ZELLO_PASSWORD="p%%ss \\"x\\""
Environment=ZELLO_CHANNEL="Old Channel"
Environment=USRP_RXPORT="34100" USRP_TXPORT="32100"
"""


def write_override(text=SAMPLE):
    with open(OVERRIDE, "w") as fh:
        fh.write(text)


class Bridges(unittest.TestCase):
    def setUp(self):
        nt._bridge_cache["v"] = None
        self.usrp = {}
        self.dash = []
        self.patches = [
            mock.patch.object(nt, "_usrp_nodes", lambda: self.usrp),
            mock.patch.object(nt, "dashboard_conf", lambda: {"bridge_list": self.dash}),
            mock.patch.object(nt, "_ini_read", lambda p: {}),
            mock.patch.object(nt, "favcfg", lambda: {}),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        nt._bridge_cache["v"] = None
        if os.path.exists(OVERRIDE):
            os.remove(OVERRIDE)

    def test_found_by_the_bridges_own_ports(self):
        write_override()
        self.usrp = {frozenset((34100, 32100)): "1925", frozenset((34012, 32012)): "1918"}
        b = nt.bridge_nodes(0)
        self.assertEqual((b["zello"], b["zello_src"]), ("1925", "rpt.conf"))

    def test_default_ports_when_the_settings_name_none(self):
        self.usrp = {frozenset((32012, 34012)): "1930"}
        self.assertEqual(nt.bridge_nodes(0)["zello"], "1930")

    def test_node_controller_fifth_field_then_1918(self):
        self.dash = ["1999", "1998", "1960", "1900", "1919"]
        self.assertEqual(nt.bridge_nodes(0)["zello"], "1919")
        nt._bridge_cache["v"] = None
        self.dash = []
        self.usrp = {frozenset((1, 2)): "1918"}
        b = nt.bridge_nodes(0)
        self.assertEqual((b["zello"], b["zello_src"]), ("1918", "default"))
        nt._bridge_cache["v"] = None
        self.usrp = {}
        self.assertEqual(nt.bridge_nodes(0)["zello"], "")

    def test_svx_fallback_is_the_fourth_field_not_phone(self):
        self.dash = ["1999", "1998", "1960", "1900"]
        self.assertEqual(nt.bridge_nodes(0)["svx"], "1900")


class Env(unittest.TestCase):
    def tearDown(self):
        if os.path.exists(OVERRIDE):
            os.remove(OVERRIDE)

    def test_reads_quoted_values_like_systemd(self):
        write_override()
        env = nt._zello_env()
        self.assertEqual(env["ZELLO_PASSWORD"], 'p%ss "x"')
        self.assertEqual(env["ZELLO_CHANNEL"], "Old Channel")
        self.assertEqual(env["USRP_TXPORT"], "32100")

    def test_missing_file_is_empty(self):
        self.assertEqual(nt._zello_env(), {})


class Badge(unittest.TestCase):
    def state(self, **kw):
        st = {"authenticated": True, "channel_ready": True, "currently_keyed": False, "keyed_by": None,
              "radio_keyed": False, "last_activity": None, "last_activity_ts": "", "last_warn": None,
              "last_error": None, "journal_ok": True, "health": None}
        st.update(kw)
        return st

    def text(self, active=True, **kw):
        write_override('[Service]\nEnvironment=ZELLO_CHANNEL="Ham Radio"\n')
        try:
            with mock.patch.object(nt, "_svc_active", lambda s: active), \
                    mock.patch.object(nt, "zello_bridge_state", lambda *a: self.state(**kw)):
                return nt.zello_text()
        finally:
            os.remove(OVERRIDE)

    def test_states(self):
        self.assertEqual(self.text(active=False), "bridge stopped")
        self.assertEqual(self.text(), "Ham Radio")
        self.assertEqual(self.text(currently_keyed=True, keyed_by="W1AW"), "Ham Radio · W1AW")
        self.assertEqual(self.text(authenticated=False), "Ham Radio · logging in")
        self.assertEqual(self.text(channel_ready=False), "Ham Radio · not ready")
        self.assertEqual(self.text(last_error="Not authorized"), "Ham Radio · not authorized")

    def test_live_link_shows_zello_and_counts_it_as_infra(self):
        bridges = {"digital": "1999", "m17": "1998", "svx": "", "zello": "1918"}
        with mock.patch.object(nt, "bridge_nodes", lambda *a: bridges), \
                mock.patch.object(nt, "zello_now", lambda: "Ham Radio"):
            link = nt.live_link([{"node": "1918", "state": "ESTABLISHED"}], True, False, [])
            self.assertEqual((link["state"], link["mode"], link["label"]), ("connected", "ZELLO", "Ham Radio"))
            link = nt.live_link([{"node": "1918", "state": "ESTABLISHED"}, {"node": "2000", "state": "ESTABLISHED"}],
                                True, False, [])
            self.assertEqual((link["mode"], link["tag"]), ("ASL", "ZELLO Ham Radio"))

    def test_badge_colour(self):
        self.assertIn('.lk-badge[data-mode="ZELLO"]{border-color:rgb(255,170,34)', SRC)
        self.assertIn("m === 'ZELLO' ? 'Zello'", SRC)


class Favorites(unittest.TestCase):
    def test_zello_is_a_mode(self):
        self.assertEqual(nt._mode_of("zello"), "ZELLO")
        self.assertIn("ZELLO", nt.FAV_MODES)

    def test_channel_names(self):
        f = nt._norm_fav_core({"mode": "ZELLO", "num": "  My Channel 2 "})
        self.assertEqual(f, {"mode": "ZELLO", "num": "My Channel 2", "label": "Zello My Channel 2"})
        for bad in ("", "a|b", "x" * 129, "tab\there", "rx=5"):
            with self.assertRaises(ValueError, msg=bad):
                nt._norm_fav_core({"mode": "ZELLO", "num": bad})

    def test_target_and_name(self):
        f = {"mode": "ZELLO", "num": "Ham Radio", "label": "HR"}
        self.assertEqual(nt.fav_target(f), "ZELLO|Ham Radio")
        self.assertEqual(nt.fav_name(f), "Zello Ham Radio")

    def test_a_saved_zello_favorite_reads_back(self):
        favs = [{"mode": "ZELLO", "num": "Ham Radio", "label": "HR"}, {"mode": "SVX", "num": "240", "label": "Two forty"}]
        text = nt.render_fav_conf(favs, [], {})
        self.assertIn("[ZELLO]\nHR|Ham Radio", text)
        self.assertEqual(nt.parse_fav_conf(text)["favs"], favs)

    def test_tune_list_reads_node_controllers_channels(self):
        with open(nt.ASL_DVS_CONF, "w") as fh:
            fh.write("[SVX]\nX|240\n[ZELLO]\nHam Radio|Ham Radio\nNets|Weekly Nets\nbad|a\x01b\n[M17]\n")
        try:
            r = nt.tune_list("ZELLO")
        finally:
            os.remove(nt.ASL_DVS_CONF)
        self.assertTrue(r["found"])
        self.assertEqual(r["rows"], [["Ham Radio", "Ham Radio", ""], ["Weekly Nets", "Weekly Nets · Nets", ""]])

    def test_page_offers_zello(self):
        self.assertIn("'SVX', 'ZELLO'];", SRC)
        self.assertIn("ZELLO: 'Channel name'", SRC)
        self.assertIn("ZELLO: ['Channel', 'Zello channel', 'text']", SRC)


class Channel(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.links = []
        nt._bridge_cache["v"] = None

        def systemctl(*args, timeout=120):
            self.calls.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")
        self.patches = [
            mock.patch.object(nt, "_systemctl", systemctl),
            mock.patch.object(nt, "bridge_nodes", lambda *a: {"zello": "1918"}),
            mock.patch.object(nt, "rpt_links", lambda node, max_age=0: (True, list(self.links))),
            mock.patch.object(nt, "ilink", lambda node, cmd, peer: (self.calls.append(("ilink", cmd, peer)), (True, ""))[1]),
            mock.patch.object(nt, "drop_link", lambda node, peer, perms=None: self.calls.append(("drop", peer))),
            mock.patch.object(nt, "_lstats_invalidate", lambda: None),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        if os.path.exists(OVERRIDE):
            os.remove(OVERRIDE)

    def test_not_set_up_says_so(self):
        r = nt.zello_connect({"mode": "ZELLO", "num": "Ham Radio"}, "652701")
        self.assertFalse(r["ok"])
        self.assertIn("44helper", r["error"])
        self.assertEqual(self.calls, [])

    def test_new_channel_rewrites_restarts_and_links(self):
        write_override()
        r = nt.zello_connect({"mode": "ZELLO", "num": 'Net "100%"'}, "652701")
        self.assertTrue(r["ok"], r)
        with open(OVERRIDE) as fh:
            text = fh.read()
        self.assertIn('Environment=ZELLO_CHANNEL="Net \\"100%%\\""', text)
        self.assertNotIn("Old Channel", text)
        self.assertIn('ZELLO_PASSWORD="p%%ss \\"x\\""', text)
        self.assertEqual(stat.S_IMODE(os.stat(OVERRIDE).st_mode), 0o600)
        self.assertEqual(nt._zello_env()["ZELLO_CHANNEL"], 'Net "100%"')
        self.assertEqual(nt._zello_env()["USRP_RXPORT"], "34100")
        self.assertIn(("daemon-reload",), self.calls)
        self.assertIn(("restart", "asl-zello-bridge"), self.calls)
        self.assertIn(("ilink", 3, "1918"), self.calls)

    def test_same_channel_running_bridge_is_not_restarted(self):
        write_override()
        self.links = [{"node": "1918"}]
        with mock.patch.object(nt, "_svc_active", lambda s: True):
            r = nt.zello_connect({"mode": "ZELLO", "num": "Old Channel"}, "652701")
        self.assertTrue(r["ok"])
        self.assertEqual(self.calls, [])

    def test_release_unlinks_the_bridge_node(self):
        self.links = [{"node": "1918"}]
        r = nt.zello_release("652701")
        self.assertTrue(r["ok"])
        self.assertIn(("drop", "1918"), self.calls)
        self.calls.clear()
        self.links = []
        r = nt.zello_release("652701")
        self.assertEqual(self.calls, [])

    def test_tune_routes_zello(self):
        with mock.patch.object(nt, "_connect_node", lambda: ("652701", "")), \
                mock.patch.object(nt, "zello_connect", lambda f, node: {"ok": True, "f": f, "node": node}), \
                mock.patch.object(nt, "zello_release", lambda node: {"ok": True, "released": node}):
            r = nt._tune_connect_impl({"mode": "ZELLO", "num": "Ham Radio"})
            self.assertEqual((r["f"]["num"], r["node"]), ("Ham Radio", "652701"))
            self.assertEqual(nt._tune_disconnect_impl({"mode": "ZELLO", "num": "Ham Radio"})["released"], "652701")


if __name__ == "__main__":
    unittest.main()
