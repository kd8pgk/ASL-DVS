#!/usr/bin/env python3
import glob
import importlib.util
import json
import os
import socket
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = sorted(glob.glob(os.path.join(ROOT, "nodemon_v*.py")))[-1]
spec = importlib.util.spec_from_file_location("nodemon_under_test", PATH)
nm = importlib.util.module_from_spec(spec)
sys.modules["nodemon_under_test"] = nm
spec.loader.exec_module(nm)

XSTAT = """Response: Success
Node: 654321
Conn: 1900      127.0.0.1           0           OUT        00:00:04            ESTABLISHED         
Conn: 45192     203.0.113.9         2           IN         00:12:30            ESTABLISHED         
LinkedNodes: T1900, R45192
Var: RPT_NUMLINKS=2
Var: RPT_LINKS=2,T1900,R45192
Var: RPT_NUMALINKS=2
Var: RPT_ALINKS=2,1900TU,45192RK
Var: RPT_ETXKEYED=1
Var: RPT_TXKEYED=1
Var: RPT_AUTOPATCHUP=0
Var: RPT_RXKEYED=0
parrot_ena: 0""".split("\n")

NO_LINKS = """Response: Success
Node: 654321
LinkedNodes: <NONE>
Var: RPT_ALINKS=0
Var: RPT_LINKS=0
Var: RPT_TXKEYED=0
Var: RPT_RXKEYED=0""".split("\n")

REGS = ["Response: Success", "Message: Command output follows",
        "Output: Host                                           Username    Perceived                            Refresh  State",
        "Output: register.allstarlink.org:443                   654321      203.0.113.9:4569                         179  Registered",
        "Output: (null)                                         1999        <Unregistered>                             0  Not Registered",
        "Output: 2 HTTP registrations."]

LOCAL = ["Response: Success", "Output:                          ", "Output: Node", "Output: ----", "Output: 654321", "Output: 1900"]

RPT = """[general]
x = 1

[nodes]
654321 = radio@127.0.0.1/654321,NONE
1900 = radio@127.0.0.1/1900,NONE

[node-main](!)
duplex = 0

[654321](node-main)
rxchannel = SimpleUSB/654321

[1999](node-main)
rxchannel = USRP/127.0.0.1:34001:32001

[1900](node-main)
rxchannel = USRP/127.0.0.1:34000:32000

[1921](node-main)
rxchannel = USRP/127.0.0.1:34018:32018
"""


class EntryPoint(unittest.TestCase):
    def path(self):
        return sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "nodemon_v*.py")))[-1]

    def test_entry_point_is_the_last_statement(self):
        import ast
        with open(self.path(), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        guard = [i for i, n in enumerate(tree.body) if isinstance(n, ast.If)
                 and isinstance(n.test, ast.Compare) and getattr(n.test.left, "id", "") == "__name__"]
        self.assertEqual(len(guard), 1)
        self.assertEqual(guard[0], len(tree.body) - 1, "a definition after the entry point is not defined when run as a script")

    def test_runs_as_a_script(self):
        import subprocess
        r = subprocess.run([sys.executable, "-I", self.path(), "--version"], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Node Monitor", r.stdout)


class Parsers(unittest.TestCase):
    def test_xstat_links_modes_and_keying(self):
        r = nm.parse_xstat(XSTAT)
        by = {x["node"]: x for x in r["links"]}
        self.assertEqual(set(by), {"1900", "45192"})
        self.assertEqual(by["1900"]["mode"], "T")
        self.assertEqual(by["1900"]["mode_name"], "Transceive")
        self.assertEqual(by["1900"]["direction"], "OUT")
        self.assertEqual(by["1900"]["since"], "00:00:04")
        self.assertEqual(by["1900"]["state"], "ESTABLISHED")
        self.assertFalse(by["1900"]["keyed"])
        self.assertEqual(by["45192"]["mode_name"], "Monitor (receive only)")
        self.assertTrue(by["45192"]["keyed"])
        self.assertEqual(by["45192"]["reconnects"], 2)
        self.assertTrue(r["txkeyed"])
        self.assertFalse(r["rxkeyed"])

    def test_xstat_no_links(self):
        r = nm.parse_xstat(NO_LINKS)
        self.assertEqual(r["links"], [])
        self.assertFalse(r["txkeyed"])

    def test_the_nodes_behind_a_hub_are_others_not_links(self):
        hub = ["Response: Success", "Node: 654321",
               "Conn: 45192     203.0.113.9         0           OUT        00:10:00            ESTABLISHED",
               "Conn: 1921      127.0.0.1           0           IN         00:09:00            ESTABLISHED",
               "LinkedNodes: T1921, T45192, R27339, T27715, R1452251, T0CKV",
               "Var: RPT_ALINKS=2,1921TU,45192TU"]
        r = nm.parse_xstat(hub)
        self.assertEqual([x["node"] for x in r["links"]], ["45192", "1921"])
        self.assertEqual(r["others"], ["27339", "27715", "1452251", "0CKV"])
        self.assertTrue(all(x["state"] == "ESTABLISHED" for x in r["links"]))

    def test_a_node_with_no_links_has_no_others(self):
        self.assertEqual(nm.parse_xstat(NO_LINKS)["others"], [])
        self.assertEqual(nm.parse_xstat(XSTAT)["others"], [])

    def test_a_connecting_node_stays_a_link_beside_the_others(self):
        r = nm.parse_xstat(["Response: Success", "Conn: 45192 1.2.3.4 0 OUT 00:00:10 ESTABLISHED",
                            "LinkedNodes: T45192, C1234, R27339", "Var: RPT_ALINKS=1,45192TU"])
        self.assertEqual([(x["node"], x["state"]) for x in r["links"]], [("45192", "ESTABLISHED"), ("1234", "CONNECTING")])
        self.assertEqual(r["others"], ["27339"])

    def test_a_node_still_connecting_is_listed(self):
        r = nm.parse_xstat(["Response: Success", "LinkedNodes: C1234", "Var: RPT_ALINKS=0"])
        self.assertEqual(len(r["links"]), 1)
        self.assertEqual(r["links"][0]["state"], "CONNECTING")
        self.assertEqual(r["links"][0]["mode_name"], "Connecting")

    def test_registrations(self):
        r = nm.parse_registrations(REGS)
        self.assertEqual(r["654321"]["state"], "Registered")
        self.assertEqual(r["654321"]["refresh"], 179)
        self.assertEqual(r["1999"]["state"], "Not Registered")
        self.assertEqual(r["1999"]["host"], "(null)")

    def test_localnodes(self):
        self.assertEqual(nm.parse_localnodes(LOCAL), ["654321", "1900"])


class Plan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rpt = os.path.join(self.tmp.name, "rpt.conf")
        with open(self.rpt, "w") as f:
            f.write(RPT)
        self.old = nm.RPT_CONF
        nm.RPT_CONF = self.rpt
        nm._config["main_node"] = ""

    def tearDown(self):
        nm.RPT_CONF = self.old
        self.tmp.cleanup()

    def test_public_private_and_bridge_kinds(self):
        p = nm.node_plan()
        self.assertTrue(p["ok"])
        self.assertEqual(p["main"], "654321")
        self.assertEqual(p["private"], ["1999", "1900", "1921"])
        self.assertEqual(p["kind"]["1900"][0], "svx")
        self.assertEqual(p["kind"]["1999"][0], "dvswitch")
        self.assertEqual(p["kind"]["1921"][0], "nodetalker")
        self.assertNotIn("654321", p["kind"])

    def test_missing_rpt_conf_is_reported(self):
        nm.RPT_CONF = os.path.join(self.tmp.name, "none.conf")
        p = nm.node_plan()
        self.assertFalse(p["ok"])
        self.assertIn("none.conf", p["error"])

    def test_main_node_setting_picks_another_public_node(self):
        with open(self.rpt, "a") as f:
            f.write("\n[777777](node-main)\nrxchannel = SimpleUSB/777777\n")
        nm._config["main_node"] = "777777"
        self.assertEqual(nm.node_plan()["main"], "777777")
        nm._config["main_node"] = "123"
        self.assertEqual(nm.node_plan()["main"], "654321")


LOG = """Mon Nov 16 10:52:16 2026: Activating link 'ReflectorLink' due to DEFAULT_ACTIVE
Mon Nov 16 10:52:16 2026: ReflectorLogic: Connecting to service 
Mon Nov 16 10:52:16 2026: NOTICE[ReflectorLogic]: Connected to 127.0.0.1:5300 (primary)
Mon Nov 16 10:52:16 2026: ReflectorLogic: Authentication OK
Mon Nov 16 10:54:44 2026: ReflectorLogic: Selecting TG #240
Mon Nov 16 10:54:46 2026: ReflectorLogic: Selecting TG #0
Mon Nov 16 10:54:48 2026: Deactivating link ReflectorLink
Mon Nov 16 10:58:54 2026: Activating link 'ReflectorLink' due to DTMF command
Mon Nov 16 10:58:54 2026: ReflectorLogic: Selecting TG #240
Mon Nov 16 10:58:54 2026: *** WARNING[ReflectorLogic]: Could not find audio clip 'talk_group' in context 'Core'
""".splitlines()


class Gateways(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (nm.SVX_CONF, nm.SVX_LOG, nm.M17_INI, nm.ABINFO_GLOB, dict(nm._unit_cache))
        nm._unit_cache.clear()

    def tearDown(self):
        nm.SVX_CONF, nm.SVX_LOG, nm.M17_INI, nm.ABINFO_GLOB = self.saved[:4]
        nm._unit_cache.clear()
        nm._unit_cache.update(self.saved[4])
        self.tmp.cleanup()

    def path(self, name, text):
        p = os.path.join(self.tmp.name, name)
        with open(p, "w") as f:
            f.write(text)
        return p

    def active(self, value):
        nm._unit_cache.update({n: (time.monotonic(), value) for n in (nm.UNIT_AB, nm.UNIT_M17, nm.UNIT_SVX)})

    def state_of(self, lines):
        return nm.svx_log_state(self.path("svx_state_log", "\n".join(lines) + "\n"))

    def test_svx_events_follow_the_last_line_of_each_kind(self):
        ev = self.state_of(LOG)
        self.assertEqual(ev, {"state": "connected", "tg": "240", "host": "127.0.0.1:5300", "link": True})

    def test_svx_link_turned_off_and_tg_zero(self):
        self.assertFalse(self.state_of(LOG[:7])["link"])
        self.assertEqual(self.state_of(LOG[:6])["tg"], "0")

    def test_svx_disconnect_after_login_is_down(self):
        lines = LOG + ["Mon Nov 16 11:00:00 2026: ReflectorLogic: Disconnected from 127.0.0.1:5300: Connection refused"]
        ev = self.state_of(lines)
        self.assertEqual(ev["state"], "down")
        self.assertEqual(ev["host"], "127.0.0.1:5300")

    def test_svx_talkgroup_survives_a_busy_log(self):
        busy = ["Mon Nov 16 10:59:%02d 2026: ReflectorLogic: Talker start on TG #240: N%d" % (i % 60, i) for i in range(30000)]
        path = self.path("busy", "\n".join(LOG + busy) + "\n")
        self.assertGreater(os.path.getsize(path), 1500000)
        ev = nm.svx_log_state(path)
        self.assertEqual((ev["state"], ev["tg"]), ("connected", "240"))

    def test_svx_talkgroup_is_found_in_the_rotated_log(self):
        path = self.path("svxlink", "Mon Nov 16 11:30:00 2026: ReflectorLogic: Talker start on TG #240: N0CALL\n")
        self.path("svxlink.1", "\n".join(LOG) + "\n")
        ev = nm.svx_log_state(path)
        self.assertEqual((ev["state"], ev["tg"]), ("connected", "240"))

    def test_svx_log_state_is_none_without_a_log(self):
        self.assertIsNone(nm.svx_log_state(os.path.join(self.tmp.name, "nolog")))

    def test_read_svx_connected_on_a_talkgroup(self):
        nm.SVX_CONF = self.path("svxlink.conf", "[ReflectorLogic]\nHOSTS=north.america.svxlink.net\nHOST_PORT=35300\n")
        nm.SVX_LOG = self.path("svxlink", "\n".join(LOG) + "\n")
        self.active(True)
        g = nm.read_svx()
        self.assertEqual((g["state"], g["text"], g["detail"]), ("connected", "TG 240", "north.america.svxlink.net:35300"))

    def test_read_svx_unknown_without_log_and_down_when_stopped(self):
        nm.SVX_CONF = self.path("svxlink.conf", "[ReflectorLogic]\nHOSTS=h\n")
        nm.SVX_LOG = os.path.join(self.tmp.name, "nolog")
        self.active(True)
        self.assertEqual(nm.read_svx()["state"], "unknown")
        self.active(False)
        self.assertEqual(nm.read_svx()["state"], "down")
        nm.SVX_CONF = os.path.join(self.tmp.name, "none")
        self.assertEqual(nm.read_svx()["state"], "unknown")

    def test_read_svx_idle_on_tg_zero(self):
        nm.SVX_CONF = self.path("svxlink.conf", "[ReflectorLogic]\nHOSTS=h\n")
        nm.SVX_LOG = self.path("svxlink", "\n".join(LOG[:6]) + "\n")
        self.active(True)
        self.assertEqual(nm.read_svx()["state"], "idle")

    def test_only_root_owned_status_files_are_trusted(self):
        nm.ABINFO_GLOB = os.path.join(self.tmp.name, "ABInfo_*.json")
        self.path("ABInfo_34001.json", json.dumps({"last_tune": "3100@bm_server"}))
        self.active(True)
        with unittest.mock.patch.object(nm, "_root_owned", lambda path: False):
            self.assertEqual(nm.read_dvswitch()["state"], "unknown")
        self.assertEqual(nm._root_owned(os.path.join(self.tmp.name, "none")), False)

    def test_read_dvswitch_shows_the_mode_with_the_tune(self):
        nm.ABINFO_GLOB = os.path.join(self.tmp.name, "ABInfo_*.json")
        owner = unittest.mock.patch.object(nm, "_root_owned", lambda path: True)
        owner.start()
        self.addCleanup(owner.stop)
        self.active(True)
        self.path("ABInfo_34001.json", json.dumps({"last_tune": "US-Kansas", "tlv": {"ambe_mode": "YSFN"}, "digital": {"tg": "12345"}}))
        g = nm.read_dvswitch()
        self.assertEqual((g["state"], g["text"], g["detail"]), ("connected", "YSF US-Kansas", "12345"))
        self.path("ABInfo_34001.json", json.dumps({"last_tune": "3100", "tlv": {"ambe_mode": "DMR"}, "digital": {"tg": "3100"}}))
        g = nm.read_dvswitch()
        self.assertEqual((g["text"], g["detail"]), ("DMR TG 3100", ""))
        self.path("ABInfo_34001.json", json.dumps({"last_tune": "4000", "tlv": {"ambe_mode": "DMR"}}))
        self.assertEqual(nm.read_dvswitch()["state"], "idle")

    def test_the_svx_node_is_found_on_custom_usrp_ports(self):
        rpt = self.path("rpt.conf", "[1999]\nrxchannel = USRP/127.0.0.1:34001:32001\n[1900]\nrxchannel = USRP/127.0.0.1:41233:41234\n")
        saved = (nm.RPT_CONF, nm.SVX_USRP_CONF, list(nm._plan_cache))
        self.addCleanup(lambda: (setattr(nm, "RPT_CONF", saved[0]), setattr(nm, "SVX_USRP_CONF", saved[1]),
                                 nm._plan_cache.__setitem__(slice(None), saved[2])))
        nm.RPT_CONF = rpt
        nm._plan_cache[:] = ["", None]
        nm.SVX_USRP_CONF = os.path.join(self.tmp.name, "none")
        self.assertEqual({n: k[0] for n, k in nm.node_plan()["kind"].items()}, {"1999": "dvswitch"})
        nm.SVX_USRP_CONF = self.path("UsrpLogic.conf", "[UsrpLogic]\nUSRP_HOST=127.0.0.1\nUSRP_TX_PORT=41234\nUSRP_RX_PORT=41233\n")
        self.assertEqual({n: k[0] for n, k in nm.node_plan()["kind"].items()}, {"1999": "dvswitch", "1900": "svx"})

    def test_read_m17(self):
        nm.M17_INI = self.path("m.ini", "[M17 Network]\nAddress=m17.freestar.network\nName=M17-DMR C\n")
        self.active(True)
        g = nm.read_m17()
        self.assertEqual((g["state"], g["text"], g["detail"]), ("connected", "M17-DMR C", "m17.freestar.network"))
        self.active(False)
        self.assertEqual(nm.read_m17()["state"], "down")
        nm.M17_INI = os.path.join(self.tmp.name, "none")
        self.assertEqual(nm.read_m17()["state"], "unknown")

    def test_read_dvswitch(self):
        nm.ABINFO_GLOB = os.path.join(self.tmp.name, "ABInfo_*.json")
        owner = unittest.mock.patch.object(nm, "_root_owned", lambda path: True)
        owner.start()
        self.addCleanup(owner.stop)
        self.active(True)
        self.assertEqual(nm.read_dvswitch()["state"], "unknown")
        self.path("ABInfo_34001.json", json.dumps({"last_tune": "3100@bm_server"}))
        g = nm.read_dvswitch()
        self.assertEqual((g["state"], g["text"]), ("connected", "bm_server"))
        self.active(False)
        self.assertEqual(nm.read_dvswitch()["state"], "down")


class DvswitchTunes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for name, value in (("ABINFO_GLOB", os.path.join(self.tmp.name, "ABInfo_*.json")),
                            ("YSF_HOSTS", os.path.join(self.tmp.name, "YSFHosts.txt")),
                            ("_root_owned", lambda path: True), ("unit_active", lambda unit: True)):
            patch = unittest.mock.patch.object(nm, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        with open(nm.YSF_HOSTS, "w") as f:
            f.write("# list\n12345;US-Kansas;d;ysf.example;42000;0\n")

    def read(self, last, mode="DMR", tg=""):
        with open(os.path.join(self.tmp.name, "ABInfo_34001.json"), "w") as f:
            json.dump({"last_tune": last, "tlv": {"ambe_mode": mode}, "digital": {"tg": tg}}, f)
        return nm.read_dvswitch()

    def test_a_network_tune_shows_the_talkgroup_and_never_the_password(self):
        g = self.read("s3cret@pass@tgif.network:62031!opt=1", tg="3100")
        self.assertEqual(g["text"], "DMR TG 3100")
        self.assertNotIn("s3cret", json.dumps(g))
        g = self.read("s3cret@tgif.network:62031")
        self.assertEqual(g["text"], "DMR tgif.network:62031")
        self.assertNotIn("s3cret", json.dumps(g))

    def test_a_talkgroup_without_a_tune_and_reflector_names(self):
        self.assertEqual(self.read("", tg="91")["text"], "DMR TG 91")
        self.assertEqual(self.read("", tg="0")["state"], "idle")
        self.assertEqual(self.read("12345", "YSFN")["text"], "YSF US-Kansas")
        self.assertEqual(self.read("ysf.example:42000", "YSFN")["text"], "YSF US-Kansas")
        self.assertEqual(self.read("900390", "YSFN")["text"], "YSF FCS 00390")
        self.assertEqual(self.read("REF030CL", "DSTAR")["text"], "D-Star REF030CL")
        self.assertEqual(self.read("10200", "P25")["text"], "P25 TG 10200")


    def test_a_disconnected_or_zero_tune(self):
        for last in ("disconnect", "4000", "*88"):
            self.assertEqual(self.read(last, tg="3100")["state"], "idle")
        self.assertEqual(self.read("U", "DSTAR")["state"], "idle")
        self.assertEqual(self.read("0", tg="3100")["text"], "DMR TG 3100")


class DvswitchNode(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.rpt = os.path.join(self.tmp.name, "rpt.conf")
        self.ini = os.path.join(self.tmp.name, "Analog_Bridge.ini")
        for name, value in (("RPT_CONF", self.rpt), ("AB_INI", self.ini), ("_plan_cache", ["", None])):
            patch = unittest.mock.patch.object(nm, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def kinds(self, ports, node="1999"):
        with open(self.rpt, "w") as f:
            f.write(f"[{node}]\nrxchannel = USRP/127.0.0.1:{ports}\n")
        return {n: k[0] for n, k in nm.node_plan()["kind"].items()}

    def test_the_ports_match_in_either_order_without_the_ini(self):
        self.assertEqual(self.kinds("34001:32001"), {"1999": "dvswitch"})
        self.assertEqual(self.kinds("32001:34001"), {"1999": "dvswitch"})

    def test_the_ports_come_from_analog_bridge_ini(self):
        with open(self.ini, "w") as f:
            f.write("[USRP]\ntxPort = 41001 ; to Asterisk\nrxPort = 41002 ; from Asterisk\n")
        self.assertEqual(self.kinds("41002:41001", "1998"), {"1998": "dvswitch"})

    def test_the_configured_bridge_node_is_kept_on_unknown_ports(self):
        with unittest.mock.patch.dict(nm._config, {"bridge_map": {"1999": 34001}}):
            self.assertEqual(self.kinds("5000:5001"), {"1999": "dvswitch"})


class PhoneNodes(unittest.TestCase):
    NAMES = {"a": "HamsOverIP"}

    def rows(self, *lines):
        return nm.parse_channels(["Output: " + "!".join(x) for x in lines])

    def chan(self, name, ctx, state, app, data="", cid=""):
        return [name, ctx, "s", "1", state, app, data, cid, "", "", "3", "12", "b1"]

    def test_phone_sections_come_from_the_context_line(self):
        scan = nm.rpt_scan("[1001](node-main)\ncontext = dvs-node-a\n[1002]\ncontext = dvs-phone-out\n"
                           "[1999]\ncontext = radio\n")
        self.assertEqual(nm.phone_sections(scan), {"1001": "a", "1002": ""})

    def test_a_dialed_call(self):
        local = self.chan("Local/15551234567@dvs-node-a-0001;1", "dvs-node-a", "Up", "Rpt", "1001,Pv")
        self.assertEqual(nm.phone_call("1001", "a", self.rows(local), self.NAMES),
                         "HamsOverIP: dialing, 15551234567")
        trunk = self.chan("PJSIP/dvs-a-0002", "dvs-net-a", "Up", "AppDial")
        self.assertEqual(nm.phone_call("1001", "a", self.rows(local, trunk), self.NAMES),
                         "HamsOverIP: in call, 15551234567")
        self.assertEqual(nm.phone_call("1002", "", self.rows(local, trunk), self.NAMES), "")

    def test_an_incoming_call(self):
        ring = self.chan("PJSIP/dvs-a-0003", "dvs-in-a", "Ring", "Read", cid="5551234")
        self.assertEqual(nm.phone_call("1001", "a", self.rows(ring), self.NAMES),
                         "HamsOverIP: incoming call from 5551234")
        joined = self.chan("PJSIP/dvs-a-0003", "dvs-in-a", "Up", "Rpt", "1001,Pv", "<unknown>")
        self.assertEqual(nm.phone_call("1001", "a", self.rows(joined), self.NAMES), "HamsOverIP: in call")

    def test_only_the_network_names_are_read_from_the_phone_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "phone.json")
            with open(path, "w") as f:
                json.dump({"networks": [{"id": "a", "name": "HamsOverIP", "password": "s3cret"}]}, f)
            with unittest.mock.patch.object(nm, "PHONE_CONF", path):
                self.assertEqual(nm.phone_names(), self.NAMES)
            with unittest.mock.patch.object(nm, "PHONE_CONF", path + ".none"):
                self.assertEqual(nm.phone_names(), {})

    def test_autopatch_is_read_from_the_node_variables(self):
        self.assertTrue(nm.parse_xstat(["Var: RPT_AUTOPATCHUP=1"])["autopatch"])
        self.assertFalse(nm.parse_xstat(XSTAT)["autopatch"])


class FakeAmi(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, **kw):
        self.replies = kw
        self.seen = []
        self.cmds = []
        self.fail = set()
        super().__init__(("127.0.0.1", 0), FakeAmiHandler)


class FakeAmiHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"Asterisk Call Manager/11.0.0\r\n")
        while True:
            block = []
            while True:
                raw = self.rfile.readline()
                if not raw:
                    return
                line = raw.decode().rstrip("\r\n")
                if not line:
                    break
                block.append(line)
            msg = dict(x.split(": ", 1) for x in block if ": " in x)
            aid = msg.get("ActionID", "")
            self.server.seen.append(msg)
            if msg.get("Action") == "Login":
                ok = msg.get("Username") == "admin" and msg.get("Secret") == "pw"
                body = ["Response: " + ("Success" if ok else "Error"), "ActionID: " + aid,
                        "Message: " + ("Authentication accepted" if ok else "Authentication failed")]
            elif msg.get("Command") == "rpt localnodes":
                body = LOCAL[:1] + ["ActionID: " + aid] + LOCAL[1:]
            elif msg.get("Command") == "rpt show registrations":
                body = REGS[:1] + ["ActionID: " + aid] + REGS[1:]
            elif msg.get("Command", "").startswith("rpt cmd "):
                self.server.cmds.append(msg["Command"])
                body = ["Response: Success", "ActionID: " + aid, "Message: Command output follows"]
                if msg["Command"].endswith(" 777") or msg["Command"] in self.server.fail:
                    body.append("Output: Unknown node number 777.")
            elif msg.get("Command") == "XStat":
                lines = self.server.replies.get(msg.get("Node"))
                body = (lines[:1] + ["ActionID: " + aid] + lines[1:]) if lines else \
                    ["Response: Error", "ActionID: " + aid, "Message: Node not found"]
            else:
                body = ["Response: Error", "ActionID: " + aid, "Message: Unknown"]
            self.wfile.write(("\r\n".join(body) + "\r\n\r\n").encode())


class LivePoll(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (nm.RPT_CONF, nm.AMI_CONF, nm.AMI_PORT, nm.SVX_CONF, nm.SVX_LOG, nm.M17_INI, nm.ABINFO_GLOB,
                      dict(nm._config), dict(nm._unit_cache))
        self.ami = FakeAmi(**{"654321": XSTAT, "1900": NO_LINKS})
        threading.Thread(target=self.ami.serve_forever, daemon=True).start()
        self.write("rpt.conf", RPT)
        self.write("manager.conf", "[general]\nenabled = yes\n[admin]\nsecret = pw\n")
        nm.RPT_CONF = os.path.join(self.tmp.name, "rpt.conf")
        nm.AMI_CONF = os.path.join(self.tmp.name, "manager.conf")
        nm.AMI_PORT = self.ami.server_address[1]
        nm.SVX_CONF = os.path.join(self.tmp.name, "svxlink.conf")
        nm.SVX_LOG = os.path.join(self.tmp.name, "svxlink")
        nm.M17_INI = os.path.join(self.tmp.name, "none.ini")
        nm.ABINFO_GLOB = os.path.join(self.tmp.name, "ABInfo_*.json")
        nm._config.update(poll_sec=1, main_node="")
        nm._unit_cache.update({n: (time.monotonic() + 1000, True) for n in (nm.UNIT_AB, nm.UNIT_M17, nm.UNIT_SVX)})
        self.write("svxlink.conf", "[ReflectorLogic]\nHOSTS=h\nHOST_PORT=5300\n")
        self.write("svxlink", "\n".join(LOG) + "\n")

    def tearDown(self):
        self.ami.shutdown()
        self.ami.server_close()
        (nm.RPT_CONF, nm.AMI_CONF, nm.AMI_PORT, nm.SVX_CONF, nm.SVX_LOG, nm.M17_INI, nm.ABINFO_GLOB) = self.saved[:7]
        nm._config.clear()
        nm._config.update(self.saved[7])
        nm._unit_cache.clear()
        nm._unit_cache.update(self.saved[8])
        self.tmp.cleanup()

    def write(self, name, text):
        with open(os.path.join(self.tmp.name, name), "w") as f:
            f.write(text)

    def run_monitor(self):
        mon = nm.Monitor()
        mon.touch()
        old = nm.MON
        nm.MON = mon
        self.addCleanup(setattr, nm, "MON", old)
        self.addCleanup(setattr, mon, "_wanted", lambda: False)
        threading.Thread(target=mon.loop, daemon=True).start()
        end = time.time() + 10
        while time.time() < end and not mon.state()["ok"] and mon.state()["error"] in ("starting", ""):
            time.sleep(0.05)
        return mon

    def test_status_joins_ami_registration_gateways_and_not_loaded(self):
        self.run_monitor()
        d = nm.build_status()
        self.assertTrue(d["ami"]["ok"], d["ami"])
        self.assertEqual(d["main"]["node"], "654321")
        self.assertTrue(d["main"]["loaded"])
        self.assertEqual(d["main"]["registration"]["state"], "Registered")
        links = {x["node"]: x for x in d["main"]["links"]}
        self.assertEqual(links["1900"]["bridge"], "SvxLink bridge")
        self.assertEqual(links["1900"]["gateway"]["text"], "TG 240")
        self.assertIsNone(links["45192"]["gateway"])
        priv = {x["node"]: x for x in d["private"]}
        self.assertTrue(priv["1900"]["loaded"])
        self.assertEqual(priv["1900"]["gateway"]["state"], "connected")
        self.assertFalse(priv["1999"]["loaded"])
        self.assertFalse(priv["1999"]["ok"])
        self.assertIn("not found", priv["1999"]["error"].lower())
        self.assertFalse(priv["1921"]["loaded"])
        self.assertNotIn("gateway", priv["1921"])

    def xstats(self):
        return sum(1 for m in self.ami.seen if m.get("Command") == "XStat")

    def until(self, test, seconds=8.0):
        end = time.time() + seconds
        while time.time() < end and not test():
            time.sleep(0.05)
        return test()

    def test_polling_stops_when_no_page_asks_and_wakes_on_the_next_request(self):
        with unittest.mock.patch.object(nm, "IDLE_AFTER_SEC", 1.5):
            mon = self.run_monitor()
            self.assertTrue(self.until(lambda: self.xstats() > 0))
            self.assertTrue(self.until(lambda: mon.state()["idle"], 10), "it never went idle")
            n = self.xstats()
            time.sleep(2.5)
            self.assertEqual(self.xstats(), n, "Asterisk was still polled with no page open")
            mon.touch()
            d = nm.build_status(True)
            self.assertTrue(d["ami"]["ok"], d["ami"])
            self.assertLess(d["ami"]["age"], 3.0, "the first request after idle must get fresh data")
            self.assertGreater(self.xstats(), n)
            self.assertFalse(mon.state()["idle"])

    def test_a_request_with_no_login_does_not_wake_the_polling(self):
        with unittest.mock.patch.object(nm, "IDLE_AFTER_SEC", 1.5):
            mon = self.run_monitor()
            self.assertTrue(self.until(lambda: mon.state()["idle"], 10))
            n = self.xstats()
            nm.build_status(False)
            time.sleep(1.5)
            self.assertEqual(self.xstats(), n)
            self.assertTrue(mon.state()["idle"])

    def test_nothing_is_polled_before_the_first_request(self):
        mon = nm.Monitor()
        old = nm.MON
        nm.MON = mon
        self.addCleanup(setattr, nm, "MON", old)
        threading.Thread(target=mon.loop, daemon=True).start()
        time.sleep(1.0)
        self.assertEqual(self.ami.seen, [])
        mon.touch()
        d = nm.build_status(True)
        self.assertTrue(d["ami"]["ok"], d["ami"])
        self.assertGreater(self.xstats(), 0)

    def test_a_refused_login_shows_no_links(self):
        self.write("manager.conf", "[admin]\nsecret = wrong\n")
        mon = self.run_monitor()
        d = nm.build_status()
        self.assertFalse(mon.state()["ok"])
        self.assertIn("refused", d["ami"]["error"])
        self.assertEqual(d["main"]["links"], [])
        self.assertIsNone(d["main"]["registration"])
        self.assertFalse(d["main"]["ok"])

    def test_no_manager_login_is_reported(self):
        self.write("manager.conf", "[general]\nenabled = yes\n")
        self.run_monitor()
        self.assertIn("no AMI login", nm.build_status()["ami"]["error"])

    def test_asterisk_not_running_is_reported(self):
        port = nm.AMI_PORT
        self.ami.shutdown()
        self.ami.server_close()
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        nm.AMI_PORT = s.getsockname()[1]
        s.close()
        self.assertNotEqual(port, nm.AMI_PORT)
        mon = self.run_monitor()
        self.assertFalse(mon.state()["ok"])
        self.assertIn("AMI", nm.build_status()["ami"]["error"])
        self.ami = FakeAmi()
        threading.Thread(target=self.ami.serve_forever, daemon=True).start()


class AmiCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (nm.RPT_CONF, nm.AMI_CONF, nm.AMI_PORT)
        self.ami = FakeAmi()
        threading.Thread(target=self.ami.serve_forever, daemon=True).start()
        for name, text in (("rpt.conf", RPT), ("manager.conf", "[admin]\nsecret = pw\n")):
            with open(os.path.join(self.tmp.name, name), "w") as f:
                f.write(text)
        nm.RPT_CONF = os.path.join(self.tmp.name, "rpt.conf")
        nm.AMI_CONF = os.path.join(self.tmp.name, "manager.conf")
        nm.AMI_PORT = self.ami.server_address[1]
        nm._config["main_node"] = ""

    def tearDown(self):
        self.ami.shutdown()
        self.ami.server_close()
        nm.RPT_CONF, nm.AMI_CONF, nm.AMI_PORT = self.saved
        self.tmp.cleanup()


class Commands(AmiCase):
    def line(self, **body):
        return nm.command_line(body)[0]

    def err(self, **body):
        line, why = nm.command_line(body)
        self.assertIsNone(line, line)
        return why

    def test_every_ilink_operation_of_rpt_conf_is_offered_except_the_unused_one(self):
        self.assertEqual(sorted(c["op"] for c in nm.COMMANDS), [1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 15, 16, 17, 18])
        for c in nm.COMMANDS:
            self.assertIn(c["target"], ("node", "node0", "none"))
            self.assertTrue(c["label"] and c["group"])

    def test_lines_are_built_from_validated_parts(self):
        self.assertEqual(self.line(node="654321", op=3, target="1900"), "rpt cmd 654321 ilink 3 1900")
        self.assertEqual(self.line(node="654321", op="1", target="45192"), "rpt cmd 654321 ilink 1 45192")
        self.assertEqual(self.line(node="654321", op=6), "rpt cmd 654321 ilink 6")
        self.assertEqual(self.line(node="1900", op=16), "rpt cmd 1900 ilink 16")
        self.assertEqual(self.line(node="654321", op=9, target="0", text="Net starts at 8"),
                         "rpt cmd 654321 ilink 9 0 Net starts at 8")

    def test_bad_input_is_refused_before_asterisk_sees_it(self):
        self.assertIn("not a node", self.err(node="999", op=3, target="1900"))
        self.assertIn("not a node", self.err(node="654321; rpt", op=3, target="1900"))
        self.assertIn("Unknown command", self.err(node="654321", op=10, target="1"))
        self.assertIn("Unknown command", self.err(node="654321", op=99))
        self.assertIn("Pick a command", self.err(node="654321", op="x"))
        self.assertIn("Type or pick", self.err(node="654321", op=3, target=""))
        self.assertIn("Type or pick", self.err(node="654321", op=3, target="19 00"))
        self.assertIn("Type or pick", self.err(node="654321", op=3, target="0"))
        self.assertIn("itself", self.err(node="654321", op=3, target="654321"))
        self.assertIn("takes no node", self.err(node="654321", op=6, target="1900"))
        self.assertIn("message", self.err(node="654321", op=9, target="0", text=""))
        self.assertIn("message", self.err(node="654321", op=9, target="0", text='hi"; core stop now'))
        self.assertIn("message", self.err(node="654321", op=9, target="0", text="x" * 101))

    def test_a_command_goes_to_asterisk_and_is_logged(self):
        r = nm.run_command({"node": "654321", "op": 3, "target": "1900"}, "192.0.2.5")
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.ami.cmds, ["rpt cmd 654321 ilink 3 1900"])
        self.assertIn("Connect: transceive", r["message"])
        with nm._log_lock:
            last = list(nm._log)[-1]
        self.assertIn("192.0.2.5", last["msg"])
        self.assertIn("rpt cmd 654321 ilink 3 1900", last["msg"])

    def test_asterisk_answering_with_text_is_an_error(self):
        with open(nm.RPT_CONF, "a") as f:
            f.write("\n[777](node-main)\nrxchannel = SimpleUSB/777\n")
        r = nm.run_command({"node": "654321", "op": 3, "target": "777"})
        self.assertFalse(r["ok"])
        self.assertIn("Unknown node number 777", r["error"])

    def test_no_manager_login_and_asterisk_down(self):
        with open(nm.AMI_CONF, "w") as f:
            f.write("[general]\nenabled = yes\n")
        r = nm.run_command({"node": "654321", "op": 6})
        self.assertFalse(r["ok"])
        self.assertIn("no AMI login", r["error"])
        with open(nm.AMI_CONF, "w") as f:
            f.write("[admin]\nsecret = pw\n")
        nm.AMI_PORT = 1
        r = nm.run_command({"node": "654321", "op": 6})
        self.assertFalse(r["ok"])
        self.assertIn("could not be reached", r["error"])


class SystemBar(AmiCase):
    def test_reboot_and_shutdown_start_the_right_command_after_a_pause(self):
        started = []
        done = threading.Event()

        class FakePopen:
            def __init__(self, cmd, **kw):
                started.append(cmd)
                done.set()

        with unittest.mock.patch.object(nm.subprocess, "Popen", FakePopen), \
                unittest.mock.patch.object(nm.time, "sleep", lambda s: None), \
                unittest.mock.patch.object(nm.os, "geteuid", lambda: 0):
            r = nm.system_power("reboot", "192.0.2.5")
            self.assertTrue(done.wait(3))
            self.assertEqual((r["ok"], r["message"]), (True, "Rebooting..."))
            done.clear()
            r = nm.system_power("shutdown", "192.0.2.5")
            self.assertTrue(done.wait(3))
            self.assertEqual(r["message"], "Shutting down...")
        self.assertEqual(started, [["reboot"], ["shutdown", "-h", "now"]])
        with nm._log_lock:
            lines = [x["msg"] for x in nm._log]
        self.assertTrue(any("System reboot requested from 192.0.2.5" in x for x in lines))

    def test_power_needs_root_and_a_known_action(self):
        with unittest.mock.patch.object(nm.os, "geteuid", lambda: 1000), \
                unittest.mock.patch.object(nm.subprocess, "Popen") as popen:
            self.assertFalse(nm.system_power("reboot")["ok"])
            self.assertIn("root", nm.system_power("reboot")["error"])
            self.assertFalse(nm.system_power("halt")["ok"])
            popen.assert_not_called()

    def test_the_page_has_the_system_bar_and_its_routes_are_guarded(self):
        self.assertIn('id="sys-disc"', nm._HTML_TEMPLATE)
        self.assertIn('id="sys-reboot"', nm._HTML_TEMPLATE)
        self.assertIn('id="sys-shutdown"', nm._HTML_TEMPLATE)
        with open(PATH, encoding="utf-8") as fh:
            src = fh.read()
        post = src.split("    def do_POST(self):", 1)[1].split("class Server", 1)[0]
        self.assertLess(post.index("if not self._authed():"), post.index('"/api/system/reboot"'))
        self.assertLess(post.index("if not self._authed():"), post.index('"/api/node-discon"'))


class NodeDiscon(AmiCase):
    def setUp(self):
        super().setUp()
        with open(nm.RPT_CONF, "a") as fh:
            fh.write("\n[1917](node-main)\nrxchannel = USRP/127.0.0.1:34008:32008\n")
        nm._config["main_node"] = ""

    def state(self, loaded=("654321", "1999", "1900", "1917", "1921"), links=("1900", "1921", "45192")):
        nodes = {n: {"ok": True, "links": [], "txkeyed": False, "rxkeyed": False} for n in loaded}
        nodes["654321"]["links"] = [{"node": x} for x in links]
        snap = {"ok": True, "error": "", "at": time.time(), "banner": "", "loaded": list(loaded), "regs": {},
                "nodes": nodes, "idle": False}
        return unittest.mock.patch.object(nm.MON, "state", lambda: snap)

    def test_a_private_node_drops_all_its_links_and_nothing_else(self):
        for node in ("1900", "1999", "1917"):
            self.ami.cmds.clear()
            r = nm.node_discon(node, "192.0.2.5")
            self.assertTrue(r["ok"], r)
            self.assertEqual(self.ami.cmds, [f"rpt cmd {node} ilink 6"])
            self.assertEqual(r["message"], f"Node {node}: links dropped.")

    def dvs(self, code=0):
        script = os.path.join(os.path.dirname(nm.RPT_CONF), "dvswitch.sh")
        with open(script, "w") as fh:
            fh.write(f'echo "$@" >> "{script}.log"\nexit {code}\n')
        patch = unittest.mock.patch.object(nm, "DVS_SH", script)
        patch.start()
        self.addCleanup(patch.stop)
        return script + ".log"

    def test_the_dvswitch_node_also_clears_its_tune(self):
        log = self.dvs()
        r = nm.node_discon("1999")
        self.assertEqual(r["message"], "Node 1999: links dropped; DVSwitch tune cleared.")
        with open(log) as fh:
            self.assertEqual(fh.read(), "tune disconnect\n")
        os.remove(log)
        nm.node_discon("1900")
        self.assertFalse(os.path.exists(log))
        with self.state(), unittest.mock.patch.object(nm.time, "sleep", lambda s: None):
            nm.node_discon("654321")
        self.assertTrue(os.path.exists(log))

    def test_a_tune_that_does_not_clear_is_reported(self):
        self.dvs(1)
        r = nm.node_discon("1999")
        self.assertFalse(r["ok"])
        self.assertIn("tune was not cleared", r["error"])

    def test_no_tune_is_cleared_when_the_links_stay(self):
        log = self.dvs()
        self.ami.fail.add("rpt cmd 1999 ilink 6")
        self.assertFalse(nm.node_discon("1999")["ok"])
        self.assertFalse(os.path.exists(log))

    def test_node_talkers_transmit_node_only_drops_its_links_and_says_so(self):
        r = nm.node_discon("1921")
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.ami.cmds, ["rpt cmd 1921 ilink 6"])
        self.assertIn("transmit link stays down until Node Talker links it again", r["message"])

    def test_the_main_node_does_all_in_order_and_links_the_transmit_node_again(self):
        with self.state(), unittest.mock.patch.object(nm.time, "sleep", lambda s: None):
            r = nm.node_discon("654321", "192.0.2.5")
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.ami.cmds, ["rpt cmd 1999 ilink 6", "rpt cmd 1900 ilink 6", "rpt cmd 1917 ilink 6",
                                         "rpt cmd 654321 ilink 6", "rpt cmd 654321 ilink 3 1921"])
        self.assertIn("Everything disconnected.", r["message"])
        self.assertIn("1900: links dropped", r["message"])
        self.assertIn("654321: links dropped", r["message"])
        self.assertIn("Node Talker's transmit node 1921 linked again", r["message"])

    def test_a_node_that_is_not_loaded_is_skipped_by_the_main_node(self):
        with self.state(loaded=("654321", "1900"), links=("1900",)), \
                unittest.mock.patch.object(nm.time, "sleep", lambda s: None):
            r = nm.node_discon("654321")
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.ami.cmds, ["rpt cmd 1900 ilink 6", "rpt cmd 654321 ilink 6"])

    def test_the_main_node_keeps_going_when_one_step_fails_and_reports_it(self):
        self.ami.fail.add("rpt cmd 1900 ilink 6")
        with self.state(), unittest.mock.patch.object(nm.time, "sleep", lambda s: None):
            r = nm.node_discon("654321")
        self.assertFalse(r["ok"])
        self.assertIn("Not everything could be disconnected.", r["error"])
        self.assertIn("1900: links not dropped", r["error"])
        self.assertIn("rpt cmd 654321 ilink 6", self.ami.cmds)
        self.assertIn("rpt cmd 654321 ilink 3 1921", self.ami.cmds)

    def test_a_refused_single_node_is_reported(self):
        self.ami.fail.add("rpt cmd 1999 ilink 6")
        r = nm.node_discon("1999")
        self.assertFalse(r["ok"])
        self.assertIn("Node 1999: links not dropped", r["error"])

    def test_unknown_node_and_asterisk_down(self):
        self.assertIn("not a node", nm.node_discon("999")["error"])
        self.assertIn("not a node", nm.node_discon("654321; rpt")["error"])
        self.assertIn("not a node", nm.node_discon(None)["error"])
        nm.AMI_PORT = 1
        r = nm.node_discon("1900")
        self.assertFalse(r["ok"])
        self.assertIn("could not be reached", r["error"])

    def test_the_overview_has_the_discon_column_and_the_button_never_asks(self):
        js = nm._JS
        self.assertIn("'DisCon'", js)
        self.assertIn("[5]", js)
        body = js.split("async function disconNode(node) {", 1)[1].split("\n}\n", 1)[0]
        self.assertNotIn("confirm", body)
        self.assertIn("/api/node-discon", body)
        self.assertIn("'Disconnect All'", js)
        bar = js.split("async function sysAction(kind) {", 1)[1].split("\n}\n", 1)[0]
        self.assertLess(bar.index("disconNode(node)"), bar.index("askPassword(kind)"))
        self.assertNotIn("confirm(", bar)
        self.assertIn(".r{text-align:right}", nm._CSS)

    def test_the_reason_is_in_the_state_and_notes_show_only_outside_connections(self):
        js = nm._JS
        body = js.split("function nodeSummary(n, privNodes) {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("badge(st[0], down ? 'down: ' + st[1] : 'up')", body)
        self.assertNotIn("transmitting", body)
        self.assertNotIn("receiving", body)
        self.assertIn("n.gateway.state === 'connected'", body)
        self.assertIn("note.push(n.phone)", body)
        card = js.split("function nodeCard(n, title) {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("badge(st[0], st[1])", card)

    def test_the_rows_are_marked_by_state(self):
        body = nm._JS.split("const tbl = table(['Node', 'What', 'State'", 1)[1].split("c2.appendChild(tbl);", 1)[0]
        self.assertIn("if (!trs[i + 1] || !n.ok || n.loaded === false) return;", body)
        self.assertIn("classList.add('lit')", body)
        self.assertIn("if (n.txkeyed || n.rxkeyed) trs[i + 1].classList.add('hot')", body)

    def test_on_a_portrait_phone_links_replace_state_and_the_button_remains(self):
        css = nm._CSS
        self.assertIn("@media (max-width:600px) and (orientation:portrait)", css)
        rule = css.split("@media (max-width:600px) and (orientation:portrait){", 1)[1].split("}}", 1)[0]
        self.assertIn(".nodes-tbl th:nth-child(3)", rule)
        self.assertIn(".nodes-tbl td:nth-child(5)", rule)
        self.assertNotIn(".nodes-tbl th:nth-child(4)", rule)
        self.assertIn("display:none", rule)
        self.assertNotIn("nth-child(6)", rule)

    def test_the_connections_tab_is_gone(self):
        self.assertNotIn("tab-conn", nm._HTML_TEMPLATE)
        self.assertNotIn("pg-conn", nm._JS)
        self.assertNotIn("renderConn", nm._JS)
        self.assertNotIn(".t-conn", nm._CSS)
        self.assertNotIn("'conn'", nm._JS)

    def test_the_others_are_collapsed_and_the_counts_are_direct_links_only(self):
        js = nm._JS
        box = js.split("function othersBox(n) {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("el('details', 'others')", box)
        self.assertIn("'Other nodes on the links ('", box)
        cell = js.split("function linkedCell(n) {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("n.links.map((l) => l.node)", cell)
        self.assertNotIn("n.others", cell)
        self.assertNotIn("othersBox", cell)
        linked = js.split("function renderLinked(d) {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("n.others", linked)
        self.assertIn("'Other nodes on the links ('", linked)
        summ = js.split("function nodeSummary(n, privNodes) {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("primary link", summ)
        self.assertNotIn("ASL3", summ)
        ov = js.split("function renderOv(d) {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("a + n.links.length", ov)
        self.assertNotIn("others", ov)
        card = js.split("function nodeCard(n, title) {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("othersBox(n)", card)
        self.assertIn("details.others", nm._CSS)

    def test_the_status_carries_the_others_for_every_node(self):
        snap = {"ok": True, "error": "", "at": time.time(), "banner": "", "loaded": ["654321", "1900"], "regs": {},
                "nodes": {"654321": {"ok": True, "links": [{"node": "45192", "state": "ESTABLISHED"}],
                                     "others": ["27339", "27715"], "txkeyed": False, "rxkeyed": False},
                          "1900": {"ok": True, "links": [], "txkeyed": False, "rxkeyed": False}}, "idle": False}
        with unittest.mock.patch.object(nm.MON, "state", lambda: snap), unittest.mock.patch.object(nm.MON, "touch", lambda: None):
            d = nm.build_status(False)
        self.assertEqual(d["main"]["others"], ["27339", "27715"])
        self.assertEqual([x["node"] for x in d["main"]["links"]], ["45192"])
        self.assertEqual({x["node"]: x["others"] for x in d["private"]}["1900"], [])

    def test_allmon3_is_no_longer_offered(self):
        self.assertNotIn("allmon3", [x[0] for x in nm.WEB_PAGES])
        self.assertNotIn("Allmon3", nm._JS)


class QuickLinks(unittest.TestCase):
    def setUp(self):
        self.saved = (dict(nm._links_cache), nm._config["port"])
        nm._links_cache.update(t=-1e9, v=[])

    def tearDown(self):
        nm._links_cache.clear()
        nm._links_cache.update(self.saved[0])
        nm._config["port"] = self.saved[1]

    def test_only_tools_that_answer_are_listed_in_a_fixed_order_and_never_itself(self):
        nm._config["port"] = 7777
        up = {8989, 8993, 7878, 9090, 7777}
        with unittest.mock.patch.object(nm, "port_open", lambda port, timeout=0.3: port in up), \
                unittest.mock.patch.object(nm, "page_answers", lambda path, port=80, timeout=0.5: path in ("/allmon3/", "/dvswitch/")):
            got = nm.quick_links()
        self.assertEqual([x["key"] for x in got], ["nodecontrol", "nodetalker", "termon", "cockpit", "dvswitch"])
        self.assertNotIn("allmon3", [x["key"] for x in got])
        by = {x["key"]: x for x in got}
        self.assertEqual((by["termon"]["scheme"], by["termon"]["port"]), ("https", 7878))
        self.assertEqual((by["nodecontrol"]["scheme"], by["nodecontrol"]["port"], by["nodecontrol"]["path"]), ("http", 8989, "/"))
        self.assertEqual((by["dvswitch"]["port"], by["dvswitch"]["path"]), (80, "/dvswitch/"))

    def test_the_answer_is_kept_for_a_short_while(self):
        calls = []
        with unittest.mock.patch.object(nm, "port_open", lambda port, timeout=0.3: calls.append(port) or False), \
                unittest.mock.patch.object(nm, "page_answers", lambda path, port=80, timeout=0.5: False):
            self.assertEqual(nm.quick_links(), [])
            n = len(calls)
            self.assertEqual(nm.quick_links(), [])
            self.assertEqual(len(calls), n)

    def test_nothing_listening_means_an_empty_list(self):
        with unittest.mock.patch.object(nm, "port_open", lambda port, timeout=0.3: False), \
                unittest.mock.patch.object(nm, "page_answers", lambda path, port=80, timeout=0.5: False):
            self.assertEqual(nm.quick_links(), [])

    def test_the_status_carries_the_links_only_when_logged_in(self):
        with unittest.mock.patch.object(nm, "quick_links", lambda: [{"key": "x"}]):
            self.assertEqual(nm.build_status(True)["links"], [{"key": "x"}])
            self.assertEqual(nm.build_status(False)["links"], [])

    def test_the_linked_nodes_tab_sits_after_main_and_is_wired(self):
        html = nm._HTML_TEMPLATE
        self.assertLess(html.index('id="tab-main"'), html.index('id="tab-linked"'))
        self.assertLess(html.index('id="tab-linked"'), html.index('id="tab-priv"'))
        self.assertIn('<section id="pg-linked" class="hidden">', html)
        self.assertIn("'linked'", nm._JS)
        self.assertIn("renderLinked(d)", nm._JS)

    def test_the_page_opens_on_the_overview_tab(self):
        html = nm._HTML_TEMPLATE
        self.assertLess(html.index('id="tab-ov"'), html.index('id="tab-main"'))
        self.assertIn('class="tab t-ov active"', html)
        self.assertIn("current = 'ov'", nm._JS)
        self.assertIn('<section id="pg-main" class="hidden">', html)
    def test_active_nodes_are_lit_in_the_overview(self):
        self.assertIn("tr.lit td{background:rgba(255,208,64,.10)}", nm._CSS)
        self.assertIn("tr.lit td:first-child{border-left:3px solid #b8860b;color:var(--amber)", nm._CSS)
        self.assertIn("tr.hot td{background:rgba(255,61,90,.7);color:var(--amber)", nm._CSS)
        self.assertIn("tr.hot td:first-child{border-left-color:var(--amber)}", nm._CSS)
        self.assertNotIn("tr.lit td{background:rgba(255,61,90", nm._CSS)
        self.assertIn("classList.add('lit')", nm._JS)
        self.assertIn("classList.add('hot')", nm._JS)


class RecHub(nm.Hub):
    def __init__(self):
        super().__init__()
        self.by = []

    def bump(self):
        self.by.append(threading.current_thread().name)
        super().bump()

    def count(self, name):
        return sum(1 for x in self.by if x == name)


class Speed(LivePoll):
    def logins(self):
        return sum(1 for m in self.ami.seen if m.get("Action") == "Login")

    def test_replies_may_arrive_in_any_order(self):
        import io
        raw = b"Response: Success\r\nActionID: b\r\n\r\nResponse: Success\r\nActionID: a\r\n\r\n"
        got = nm.ami_read_many(io.BytesIO(raw), ["a", "b"])
        self.assertEqual(set(got), {"a", "b"})
        self.assertIn("ActionID: a", got["a"])

    def test_one_pass_asks_everything_with_the_same_login(self):
        nm._config.update(poll_sec=1)
        self.run_monitor()
        self.assertTrue(self.until(lambda: self.xstats() >= 8))
        self.assertEqual(self.logins(), 1)

    def test_a_parked_session_keeps_its_login_and_wakes_at_once(self):
        nm._config.update(poll_sec=30)
        with unittest.mock.patch.object(nm, "IDLE_AFTER_SEC", 1.0):
            mon = self.run_monitor()
            self.assertTrue(self.until(lambda: mon.state()["idle"], 10))
            n = self.xstats()
            mon.touch()
            self.assertTrue(self.until(lambda: self.xstats() > n, 3))
            self.assertEqual(self.logins(), 1)
            self.assertFalse(mon.state()["idle"])

    def test_the_first_request_after_idle_does_not_wait_for_a_reconnect(self):
        nm._config.update(poll_sec=30)
        with unittest.mock.patch.object(nm, "IDLE_AFTER_SEC", 1.0):
            mon = self.run_monitor()
            self.assertTrue(self.until(lambda: mon.state()["idle"], 10))
            mon.touch()
            t = time.monotonic()
            d = nm.build_status(True)
            self.assertLess(time.monotonic() - t, 1.5)
            self.assertTrue(d["ami"]["ok"])

    def test_a_kick_polls_again_before_the_next_interval(self):
        nm._config.update(poll_sec=30)
        mon = self.run_monitor()
        n = self.xstats()
        mon.kick()
        self.assertTrue(self.until(lambda: self.xstats() > n, 3))

    def test_the_change_counter_moves_only_when_the_state_changes(self):
        nm._config.update(poll_sec=1)
        hub = RecHub()
        patch = unittest.mock.patch.object(nm, "HUB", hub)
        patch.start()
        self.addCleanup(patch.stop)
        mon = nm.Monitor()
        mon.touch()
        old = nm.MON
        nm.MON = mon
        self.addCleanup(setattr, nm, "MON", old)
        threading.Thread(target=mon.loop, name="speed-mon", daemon=True).start()
        self.assertTrue(self.until(lambda: mon.state()["ok"], 10))
        time.sleep(0.3)
        base = hub.count("speed-mon")
        n = self.xstats()
        self.assertTrue(self.until(lambda: self.xstats() >= n + 4, 6))
        self.assertEqual(hub.count("speed-mon"), base)
        self.ami.replies["654321"] = NO_LINKS
        self.assertTrue(self.until(lambda: hub.count("speed-mon") > base, 5))

    def test_a_waiting_request_is_woken_by_a_change(self):
        hub = nm.Hub()
        threading.Timer(0.2, hub.bump).start()
        t = time.monotonic()
        self.assertEqual(hub.wait(0, 5.0), 1)
        self.assertLess(time.monotonic() - t, 2.0)
        self.assertEqual(hub.wait(1, 0.2), 1)

    def test_a_held_request_keeps_the_polling_awake(self):
        with unittest.mock.patch.object(nm, "IDLE_AFTER_SEC", 0.1):
            mon = nm.Monitor()
            mon.hold()
            time.sleep(0.3)
            self.assertTrue(mon._wanted())
            mon.release()
            self.assertTrue(mon._wanted())
            time.sleep(0.3)
            self.assertFalse(mon._wanted())


for _name in dir(LivePoll):
    if _name.startswith("test_") and _name not in Speed.__dict__:
        setattr(Speed, _name, None)


class Caches(unittest.TestCase):
    def test_a_warm_status_reads_the_kept_gateways_and_links(self):
        calls = []
        old = (nm._WARM["on"], dict(nm._gw_cache), dict(nm._links_cache))
        self.addCleanup(lambda: (nm._WARM.update(on=old[0]), nm._gw_cache.clear(), nm._gw_cache.update(old[1]),
                                 nm._links_cache.clear(), nm._links_cache.update(old[2])))
        nm._WARM["on"] = True
        nm._gw_cache["svx"] = (time.monotonic(), {"kind": "svx", "state": "idle", "text": "kept"})
        nm._links_cache.update(t=time.monotonic(), v=[{"key": "kept"}])
        with unittest.mock.patch.object(nm, "gateway_for", lambda k: calls.append(k)), \
                unittest.mock.patch.object(nm, "port_open", lambda *a, **k: calls.append("port") or False):
            self.assertEqual(nm.gateway_view("svx")["text"], "kept")
            self.assertEqual(nm.links_view(), [{"key": "kept"}])
        self.assertEqual(calls, [])

    def test_a_cold_or_old_entry_is_read_on_the_spot(self):
        old = (nm._WARM["on"], dict(nm._gw_cache))
        self.addCleanup(lambda: (nm._WARM.update(on=old[0]), nm._gw_cache.clear(), nm._gw_cache.update(old[1])))
        nm._WARM["on"] = True
        nm._gw_cache["svx"] = (time.monotonic() - 60, {"text": "old"})
        with unittest.mock.patch.object(nm, "gateway_for", lambda k: {"text": "new"}):
            self.assertEqual(nm.gateway_view("svx")["text"], "new")

    def test_the_background_pass_flags_a_change_once(self):
        old = dict(nm._gw_cache)
        self.addCleanup(lambda: (nm._gw_cache.clear(), nm._gw_cache.update(old)))
        plan = {"ok": True, "error": "", "main": "1", "public": ["1"], "private": [], "kind": {"1": ("svx", "SvxLink bridge")}}
        state = {"text": "a"}
        with unittest.mock.patch.object(nm, "node_plan", lambda: plan), \
                unittest.mock.patch.object(nm, "gateway_for", lambda k: dict(state)), \
                unittest.mock.patch.object(nm, "quick_links", lambda: []):
            hub = RecHub()
            with unittest.mock.patch.object(nm, "HUB", hub):
                last = nm._warm_once(None)
                self.assertEqual(hub.count("MainThread"), 1)
                last = nm._warm_once(last)
                self.assertEqual(hub.count("MainThread"), 1)
                state["text"] = "b"
                nm._warm_once(last)
                self.assertEqual(hub.count("MainThread"), 2)

    def test_rpt_conf_is_parsed_once_while_its_text_is_the_same(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "rpt.conf")
        with open(path, "w") as f:
            f.write(RPT)
        old = (nm.RPT_CONF, list(nm._plan_cache))
        self.addCleanup(lambda: (setattr(nm, "RPT_CONF", old[0]), nm._plan_cache.__setitem__(slice(None), old[1])))
        nm.RPT_CONF = path
        nm._plan_cache[:] = ["", None]
        with unittest.mock.patch.object(nm, "rpt_scan", wraps=nm.rpt_scan) as scan:
            a = nm.node_plan()
            b = nm.node_plan()
            self.assertEqual(scan.call_count, 1)
            self.assertEqual(a, b)
            with open(path, "a") as f:
                f.write("\n[777]\nrxchannel = SimpleUSB/x\n")
            nm.node_plan()
            self.assertEqual(scan.call_count, 2)

    def test_the_svxlink_log_is_read_again_only_when_it_changes(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conf = os.path.join(tmp.name, "svxlink.conf")
        log = os.path.join(tmp.name, "svxlink")
        with open(conf, "w") as f:
            f.write("[ReflectorLogic]\nHOSTS=h\nHOST_PORT=5300\n")
        with open(log, "w") as f:
            f.write("\n".join(LOG) + "\n")
        saved = (nm.SVX_CONF, nm.SVX_LOG, list(nm._svx_cache), dict(nm._unit_cache))
        self.addCleanup(lambda: (setattr(nm, "SVX_CONF", saved[0]), setattr(nm, "SVX_LOG", saved[1]),
                                 nm._svx_cache.__setitem__(slice(None), saved[2]), nm._unit_cache.update(saved[3])))
        nm.SVX_CONF, nm.SVX_LOG = conf, log
        nm._svx_cache[:] = [None, None]
        nm._unit_cache[nm.UNIT_SVX] = (time.monotonic() + 100, True)
        with unittest.mock.patch.object(nm, "svx_log_state", wraps=nm.svx_log_state) as ev:
            first = nm.read_svx()
            self.assertEqual(nm.read_svx(), first)
            self.assertEqual(ev.call_count, 1)
            with open(log, "a") as f:
                f.write("Mon Nov 16 10:52:30 2026: ReflectorLogic: Selecting TG #9\n")
            self.assertEqual(nm.read_svx()["text"], "TG 9")
            self.assertEqual(ev.call_count, 2)

    def test_the_snapshot_copy_is_shallow_and_never_edited_in_place(self):
        mon = nm.Monitor()
        a = mon.state()
        mon._put(loaded=["1"])
        self.assertEqual(a["loaded"], [])
        self.assertEqual(mon.state()["loaded"], ["1"])


class QuietLog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cert, key = os.path.join(cls.tmp.name, "c.crt"), os.path.join(cls.tmp.name, "c.key")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-keyout", key, "-out", cert, "-subj", "/CN=localhost"],
                       check=True, capture_output=True)
        cls.httpd = nm.Server(("127.0.0.1", 0), nm.Handler)
        cls.port = cls.httpd.server_address[1]
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert, key)
        cls.httpd.socket = ctx.wrap_socket(cls.httpd.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.tmp.cleanup()

    def setUp(self):
        self.lines = []
        for target, value in ((nm, {"log_event": lambda m, level="info": self.lines.append((level, m))}),
                              (nm.Handler, {"_authed": lambda h: True, "log_message": lambda *a: None}),
                              (nm.MON, {"hold": lambda: None, "release": lambda: None})):
            p = unittest.mock.patch.multiple(target, **value)
            p.start()
            self.addCleanup(p.stop)

    def connect(self, verify=False):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        if not verify:
            ctx.verify_mode = ssl.CERT_NONE
        return ctx.wrap_socket(socket.create_connection(("127.0.0.1", self.port), timeout=5))

    def wait_for(self, done, what):
        end = time.monotonic() + 8
        while not done():
            self.assertLess(time.monotonic(), end, what)
            time.sleep(0.02)

    def close_while_waiting(self):
        served = threading.Event()
        real = nm.Handler._do_get

        def run(handler):
            try:
                real(handler)
            finally:
                served.set()

        with unittest.mock.patch.object(nm.Handler, "_do_get", run):
            s = self.connect()
            s.sendall(b"GET /api/status?since=%d HTTP/1.1\r\nHost: x\r\n\r\n" % nm.HUB.seq)
            s.settimeout(0.6)
            with self.assertRaises(TimeoutError):
                s.recv(100)
            s.close()
            self.assertTrue(served.wait(8), "the request is over")
            time.sleep(0.2)

    def test_a_page_closed_while_it_waits_is_not_logged(self):
        self.close_while_waiting()
        self.assertEqual(self.lines, [])

    def test_every_way_a_page_can_go_away_is_quiet(self):
        for exc in (ssl.SSLEOFError(8, "EOF occurred in violation of protocol"), ssl.SSLZeroReturnError(6, "closed"), BrokenPipeError(32, "x"), ConnectionResetError(104, "x")):
            for name in ("_do_get", "_do_post"):
                with unittest.mock.patch.object(nm.Handler, name, side_effect=exc):
                    handler = nm.Handler.__new__(nm.Handler)
                    handler.close_connection, handler.command, handler.path = False, "GET", "/api/status"
                    getattr(handler, name.replace("_do_get", "do_GET").replace("_do_post", "do_POST"))()
                    self.assertTrue(handler.close_connection)
        self.assertEqual(self.lines, [])

    def test_a_real_error_is_still_logged(self):
        with unittest.mock.patch.object(nm, "_status_view", side_effect=RuntimeError("boom")):
            s = self.connect()
            s.sendall(b"GET /api/status HTTP/1.1\r\nHost: x\r\n\r\n")
            self.assertIn(b" 500 ", s.recv(4000))
            s.close()
        self.assertEqual([(lv, m.split(" (")[0]) for lv, m in self.lines], [("err", "Request GET /api/status failed: RuntimeError: boom")])

    def test_a_certificate_that_is_not_known_yet_is_said_in_plain_words(self):
        with self.assertRaises(ssl.SSLCertVerificationError):
            self.connect(verify=True)
        self.wait_for(lambda: self.lines, "the line")
        self.assertEqual(len(self.lines), 1)
        level, text = self.lines[0]
        self.assertEqual(level, "info")
        self.assertTrue(text.startswith("127.0.0.1 did not know this page's certificate at first. This is normal"), text)
        self.assertNotIn("SSL", text)

    def test_http_on_the_https_port_is_said_in_plain_words(self):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        s.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
        self.wait_for(lambda: self.lines, "the line")
        s.close()
        self.assertEqual(self.lines, [("info", "127.0.0.1 asked with http, and this page answers only https")])

    def test_any_other_connection_error_keeps_its_words(self):
        for exc in (ssl.SSLError(1, "[SSL: NO_SHARED_CIPHER] no shared cipher"), ValueError("odd")):
            self.lines.clear()
            try:
                raise exc
            except Exception:
                self.httpd.handle_error(None, ("192.0.2.7", 1))
            self.assertEqual(self.lines, [("warn", "Request error from 192.0.2.7: %s" % exc)])


class PageSpeed(unittest.TestCase):
    def test_the_page_waits_on_the_server_instead_of_a_timer(self):
        js = nm._JS
        self.assertIn("/api/status?since=", js)
        self.assertNotIn("setTimeout(poll", js)
        self.assertNotIn("'/api/wake'", js)
        self.assertIn("AbortController", js)

    def test_only_the_open_tab_is_drawn_and_an_unchanged_status_is_not_redrawn(self):
        js = nm._JS
        self.assertIn("paintTab(current)", js)
        self.assertIn("sig === lastSig", js)
        self.assertIn("d.unchanged", js)

    def test_a_command_refreshes_the_page_once_and_the_server_follows_up(self):
        src = open(PATH).read()
        post = src.split("    def _do_post(self):", 1)[1].split("class Server", 1)[0]
        self.assertEqual(post.count("MON.kick_later()"), 2)
        self.assertEqual(nm._JS.count("fetchNow();"), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
