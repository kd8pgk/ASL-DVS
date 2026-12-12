import glob
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="sysmon_pn_")
os.environ.setdefault("SYSMON_CONFIG_DIR", os.path.join(WORK, "cfg"))


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


def load(name, pattern):
    spec = importlib.util.spec_from_file_location(name, newest(pattern))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


SM = load("pn_sm", "sysmon_v[0-9]*.py")

MODEL = """[1900](node-main)
rxchannel = USRP/127.0.0.1:34000:32000
duplex = 0
hangtime = 0
althangtime = 0
holdofftelem = 1
telemdefault = 0
telemdynamic = 0
linktolink = no
nounkeyct = 1
tx_timeout = 170000
"""

RPT_652703 = """[nodes]
652703 = radio@127.0.0.1:4569/652703,NONE
1900 = radio@127.0.0.1:4569/1900,NONE

[node-main](!)
rxchannel = SimpleUSB/usb
duplex = 1
hangtime = 1000
linktolink = no

[652703](node-main)
rxchannel = SimpleUSB/usb_652703

""" + MODEL

IAX_652703 = "[general]\nbindport = 4569\n\n[radio]\ntype = user\ncontext = radio-secure\n"
EXT = "[radio-secure]\nexten => 652703,1,Rpt(652703)\nexten => 1900,1,Rpt(1900)\n\n[other]\nexten => s,1,Hangup\n"
MODS = "[modules]\nautoload = yes\nload  = chan_usrp.so                   ; USRP Channel Module\n"


def rpt_magicbox():
    return (RPT_652703.replace("4569", "4571").replace("652703", "64209")
            .replace("[1900](node-main)\n", "[1900](node-main) SVXLink\n"))


class Base(unittest.TestCase):
    rpt = RPT_652703
    iax = IAX_652703
    ext = EXT
    mods = MODS

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="pn_", dir=WORK))
        self.files = {"rpt": self.dir / "rpt.conf", "ext": self.dir / "extensions.conf",
                      "iax": self.dir / "iax.conf", "mods": self.dir / "modules.conf"}
        self.files["rpt"].write_text(self.rpt)
        self.files["ext"].write_text(self.ext)
        self.files["iax"].write_text(self.iax)
        self.files["mods"].write_text(self.mods)
        bind = re.search(r"bindport\s*=\s*(\d+)", self.iax).group(1)
        self.ran = []
        self.live = {"module show like chan_usrp": "chan_usrp.so USRP Channel Module 0 Running",
                     "rpt localnodes": "Node\n----\n652703\n1900\n64209\n"}
        p = [mock.patch.object(SM, "_RPT_CONF", self.files["rpt"]),
             mock.patch.object(SM, "_PN_EXT", self.files["ext"]),
             mock.patch.object(SM, "_PN_IAX", self.files["iax"]),
             mock.patch.object(SM, "_PN_MODULES", self.files["mods"]),
             mock.patch.object(SM, "_PN_NODEMON", self.dir / "nodemon.conf"),
             mock.patch.object(SM, "_svx_iax_bindport", lambda: bind),
             mock.patch.object(SM, "_run", self.fake_run),
             mock.patch.object(SM.shutil, "which", lambda name: "/usr/sbin/" + name)]
        for x in p:
            x.start()
            self.addCleanup(x.stop)
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def fake_run(self, cmd, timeout=5):
        self.ran.append(cmd)
        if cmd[:2] == ["asterisk", "-rx"]:
            if cmd[2].startswith("rpt lstats"):
                return self.live.get("lstats", "")
            return self.live.get(cmd[2], "")
        return ""

    def rows(self):
        out = []

        def row(value, key, status, fix=None, act=None):
            out.append({"value": value, "key": key, "status": status, "fix": fix, "act": act})
        SM._pn_rows(row, "34000", "32000")
        return out

    def bad(self):
        return [r for r in self.rows() if r["status"] in ("fail", "warn")]

    def fix(self, item):
        ok, msg, restart = SM._pn_fix(item, "34000", "32000")
        self.assertTrue(ok, msg)
        return msg, restart


class Model652703(Base):
    def test_every_row_passes_or_is_info(self):
        rows = self.rows()
        self.assertEqual(self.bad(), [], rows)
        keys = [r["key"] for r in rows]
        for want in ("Private node 1900 in rpt.conf", "USRP channel mirrors SvxLink", "Node line in [nodes]",
                     "Dialplan line for the private node", "USRP channel module in modules.conf",
                     "USRP channel module running", "Private node running in Asterisk"):
            self.assertIn(want, keys)

    def test_model_matches_44helper_magic_box_preset(self):
        h44 = open(newest("44helper_v[0-9]*.py")).read()
        raw = re.search(r"_CFGR_DEFAULT_PRESETS_JSON = '''(.*?)'''", h44, re.S).group(1)
        nodes = json.loads(raw)["magic_box"]["rpt"]["nodes"]
        lines = next(n for n in nodes if n["node"] == "1900")["stanzas"][0]["lines"]
        want = [f"{k} = {v}" for k, v in SM._PN_MODEL]
        self.assertEqual([ln for ln in lines if not ln.startswith(("[", "rxchannel"))], want)
        self.assertEqual(MODEL.strip().split("\n"), lines)

    def test_linked_and_not_linked(self):
        self.live["lstats"] = "NODE  PEER\n1900  127.0.0.1\n"
        row = next(r for r in self.rows() if r["key"].startswith("Private node linked"))
        self.assertEqual(row["status"], "pass")
        self.live["lstats"] = ""
        row = next(r for r in self.rows() if r["key"].startswith("Private node linked"))
        self.assertEqual((row["status"], row["act"]["id"]), ("info", "link"))
        self.fix("link")
        self.assertIn(["asterisk", "-rx", "rpt cmd 652703 ilink 3 1900"], self.ran)


class Magicbox(Base):
    rpt = rpt_magicbox()
    iax = IAX_652703.replace("4569", "4571")

    def test_only_the_header_note(self):
        self.assertEqual(self.bad(), [])
        info = [r for r in self.rows() if r["key"] == "Node header has nothing after it"]
        self.assertEqual(len(info), 1)
        self.assertEqual((info[0]["status"], info[0]["act"]["id"]), ("info", "header"))

    def test_header_tidy_keeps_the_text_as_a_comment(self):
        self.fix("header")
        text = self.files["rpt"].read_text()
        self.assertIn("[1900](node-main) ; SVXLink\n", text)
        self.assertEqual([r for r in self.rows() if r["key"] == "Node header has nothing after it"], [])
        self.assertTrue(os.path.isfile(str(self.files["rpt"]) + SM._SVX_BAK_EXT))


class Broken(Base):
    def put(self, old, new, which="rpt"):
        text = self.files[which].read_text()
        self.assertIn(old, text)
        self.files[which].write_text(text.replace(old, new, 1))

    def only(self, key):
        bad = self.bad()
        self.assertTrue(bad, "nothing reported")
        self.assertTrue(all(r["key"] == key or r["key"].startswith("Node settings like") for r in bad), bad)
        return bad[0]

    def test_each_model_key_is_its_own_row_and_fix(self):
        for k, want in SM._PN_MODEL:
            with self.subTest(key=k):
                self.files["rpt"].write_text(RPT_652703.replace(MODEL, MODEL.replace(f"\n{k} = {want}\n",
                                                                                     f"\n{k} = 99\n")))
                row = self.only(f"{k} like 652703 ({want})")
                self.assertEqual((row["status"], row["act"]["id"]), ("warn", k))
                summary = [r for r in self.bad() if r["key"].startswith("Node settings like")]
                self.assertEqual(summary[0]["act"]["id"], "all")
                _msg, restart = self.fix(k)
                self.assertTrue(restart)
                self.assertEqual(self.bad(), [])
                self.assertEqual(self.files["rpt"].read_text(), RPT_652703)

    def test_missing_key_is_added_and_template_value_is_shown(self):
        self.put("nounkeyct = 1\n", "")
        self.only("nounkeyct like 652703 (1)")
        self.put("hangtime = 0\n", "")
        row = next(r for r in self.bad() if r["key"].startswith("hangtime"))
        self.assertIn("from node-main", row["value"])
        self.fix("all")
        self.assertEqual(self.bad(), [])
        sec = SM._pn_parse(self.files["rpt"].read_text())["1900"]
        self.assertEqual({k: v[0] for k, v in sec["kv"].items() if k != "rxchannel"}, dict(SM._PN_MODEL))

    def test_rxchannel(self):
        self.put("USRP/127.0.0.1:34000:32000", "USRP/127.0.0.1:34001:32001")
        row = next(r for r in self.bad() if r["key"] == "USRP channel mirrors SvxLink")
        self.assertEqual((row["status"], row["act"]["id"]), ("fail", "rxchannel"))
        self.fix("rxchannel")
        self.assertEqual(self.bad(), [])

    def test_nodes_line_on_the_wrong_port(self):
        self.put("1900 = radio@127.0.0.1:4569/1900,NONE", "1900 = radio@127.0.0.1:4574/1900,NONE")
        row = self.only("Node line in [nodes]")
        self.assertEqual(row["act"]["id"], "nodes")
        self.fix("nodes")
        self.assertIn("1900 = radio@127.0.0.1:4569/1900,NONE", self.files["rpt"].read_text())
        self.assertEqual(self.bad(), [])

    def test_nodes_line_missing(self):
        self.put("1900 = radio@127.0.0.1:4569/1900,NONE\n", "")
        self.only("Node line in [nodes]")
        self.fix("nodes")
        self.assertEqual(self.bad(), [])

    def test_section_missing(self):
        self.files["rpt"].write_text(RPT_652703.replace(MODEL, ""))
        row = self.only("Private node 1900 in rpt.conf")
        self.assertEqual(row["act"]["id"], "section")
        _msg, restart = self.fix("section")
        self.assertTrue(restart)
        self.assertIn(MODEL.strip(), self.files["rpt"].read_text())
        self.assertEqual(self.bad(), [])

    def test_dialplan_line(self):
        self.put("exten => 1900,1,Rpt(1900)\n", "", "ext")
        row = self.only("Dialplan line for the private node")
        self.assertEqual(row["act"]["id"], "exten")
        self.fix("exten")
        self.assertIn(["asterisk", "-rx", "dialplan reload"], self.ran)
        self.assertEqual(self.bad(), [])
        block = self.files["ext"].read_text().split("[other]")[0]
        self.assertIn("exten => 1900,1,Rpt(1900)", block)

    def test_dialplan_line_in_the_wrong_context(self):
        self.put("exten => 1900,1,Rpt(1900)\n", "", "ext")
        self.put("[other]\n", "[other]\nexten => 1900,1,Rpt(1900)\n", "ext")
        self.only("Dialplan line for the private node")

    def test_dialplan_follows_iax_context(self):
        self.put("context = radio-secure", "context = radio", "iax")
        row = self.only("Dialplan line for the private node")
        self.assertIn("[radio]", row["fix"])
        self.assertIsNone(row["act"])

    def test_module_noload(self):
        self.put("load  = chan_usrp.so", "noload  = chan_usrp.so", "mods")
        row = self.only("USRP channel module in modules.conf")
        self.assertEqual(row["act"]["id"], "module")
        self.fix("module")
        self.assertEqual(self.bad(), [])

    def test_module_not_running(self):
        self.live["module show like chan_usrp"] = ""
        row = self.only("USRP channel module running")
        self.assertEqual(row["act"]["id"], "modload")
        self.fix("modload")
        self.assertIn(["asterisk", "-rx", "module load chan_usrp.so"], self.ran)

    def test_node_not_running(self):
        self.live["rpt localnodes"] = "652703\n"
        row = self.only("Private node running in Asterisk")
        self.assertEqual(row["act"]["id"], "restart")
        self.fix("restart")
        self.assertIn(["systemctl", "restart", "asterisk"], self.ran)

    def test_unknown_fix_is_refused(self):
        self.assertFalse(SM._pn_fix("rm -rf", "34000", "32000")[0])

    def test_comment_after_a_key_is_kept(self):
        self.put("duplex = 0\n", "duplex = 2 ; changed by hand\n")
        self.fix("duplex")
        self.assertIn("duplex = 0 ; changed by hand\n", self.files["rpt"].read_text())


class BridgeByPorts(Base):
    rpt = RPT_652703.replace("1900", "1950")
    ext = EXT.replace("1900", "1950")

    def test_bridge_found_by_its_usrp_channel(self):
        self.live["rpt localnodes"] = "652703\n1950\n"
        self.assertEqual(self.bad(), [])
        self.assertIn("Private node 1950 in rpt.conf", [r["key"] for r in self.rows()])


class Suffix(unittest.TestCase):
    def test_split(self):
        ok = {"KD8PGK": ("KD8PGK", ""), "kd8pgk-m": ("KD8PGK", "-M"), "KD8PGK-12": ("KD8PGK", "-12"),
              "KD8PGK-": ("KD8PGK", ""), " KD8PGK-M ": ("KD8PGK", "-M")}
        for raw, want in ok.items():
            base, suffix, why = SM._svx_call_split(raw)
            self.assertEqual((base, suffix), want, (raw, why))
        for raw in ("KD8PGK-TOOLONG", "-M", "", "KD8PGK-M!"):
            self.assertIsNone(SM._svx_call_split(raw)[0], raw)

    def test_id_render_keeps_a_suffix(self):
        self.assertEqual(SM._cfgr_id_render("svx", "KD8ABC", "KD8PGK-M"), "KD8ABC-M")
        self.assertEqual(SM._cfgr_id_render("svx", "KD8ABC", "KD8PGK"), "KD8ABC")
        self.assertEqual(SM._cfgr_id_render("svx", "KD8ABC-X", "KD8PGK-M"), "KD8ABC-X")
        self.assertEqual(SM._cfgr_id_parse("svx", "KD8PGK-M"), "KD8PGK")

    def test_svx_card_writes_the_suffix_and_echolink_gets_the_base(self):
        d = Path(tempfile.mkdtemp(prefix="sfx_", dir=WORK))
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        conf, el = d / "svxlink.conf", d / "ModuleEchoLink.conf"
        conf.write_text("[GLOBAL]\nLOGICS=ReflectorLogic\n\n[ReflectorLogic]\nCALLSIGN=KD8PGK\n")
        el.write_text("[ModuleEchoLink]\nCALLSIGN=KD8PGK-L\n")
        fields = [{"label": "Reflector", "file": str(conf), "section": "reflectorlogic", "key": "CALLSIGN",
                   "form": "plain", "src": "ini"},
                  {"label": "EchoLink", "file": str(el), "section": "moduleecholink", "key": "CALLSIGN",
                   "form": "echolink", "src": "ini"}]
        with mock.patch.object(SM, "_run", lambda *a, **k: ""):
            r = SM._callsign_set(fields, {"callsign": "kd8pgk-m"}, True, "svxlink-usrp", True, [], suffix_ok=True)
        self.assertTrue(r.get("ok"), r)
        self.assertIn("CALLSIGN=KD8PGK-M", conf.read_text())
        self.assertIn("CALLSIGN=KD8PGK-L", el.read_text())
        with mock.patch.object(SM, "_run", lambda *a, **k: ""):
            r = SM._callsign_set(fields, {"callsign": "KD8PGK"}, True, "svxlink-usrp", True, [], suffix_ok=True)
        self.assertIn("CALLSIGN=KD8PGK\n", conf.read_text())
        bad = SM._callsign_set(fields, {"callsign": "KD8PGK-TOOLONG"}, True, "svxlink-usrp", True, [],
                               suffix_ok=True)
        self.assertFalse(bad["ok"])


class Login(unittest.TestCase):
    LOG = [
        "Sat Dec 12 07:40:01 2026: ReflectorLogic: Connecting to north.america.svxlink.net:5300",
        "Sat Dec 12 07:40:01 2026: ReflectorLogic: Connection established to 1.2.3.4:5300",
        "Sat Dec 12 07:40:02 2026: ReflectorLogic: Encrypted connection established",
        "Sat Dec 12 07:40:02 2026: ReflectorLogic: Sending Certificate Signing Request",
    ]

    def test_steps(self):
        a = SM._svx_attempt(self.LOG + ["Sat Dec 12 07:40:03 2026: ReflectorLogic: Server error: Access denied"])
        self.assertTrue(a["seen"] and a["tls"] and a["csr"])
        self.assertIn("Access denied", a["denied"])
        self.assertFalse(a["ok"])

    def test_magicbox_rows(self):
        refl = {"CALLSIGN": "KD8PGK-M", "AUTH_KEY": "x", "HOSTS": "north.america.svxlink.net", "HOST_PORT": "5300",
                "CERT_PKI_DIR": WORK + "/nopki"}
        out = []
        log = self.LOG + ["Sat Dec 12 07:40:03 2026: ReflectorLogic: Server error: Access denied"]
        with mock.patch.object(SM._socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("192.0.2.1", 5300))]), \
                mock.patch.object(SM._socket, "create_connection", return_value=mock.MagicMock()), \
                mock.patch.object(SM, "_svx_cert_state", return_value=(False, False)), \
                mock.patch.object(SM._cfg, "get", return_value="KD8PGK"):
            SM._svx_reflector_rows(lambda v, k, st, fix=None, act=None: out.append((k, st, fix or "")), refl, log)
        got = {k: (st, fix) for k, st, fix in out}
        self.assertEqual(got["Reflector callsign"][0], "pass")
        self.assertEqual(got["Encrypted link to the reflector"][0], "pass")
        st, fix = got["Logged in to the reflector"]
        self.assertEqual(st, "fail")
        self.assertIn("KD8PGK-M has no account there", fix)
        self.assertIn("a login of its own", fix)

    def test_old_dns_error_is_seen(self):
        a = SM._svx_attempt(['Sat: ReflectorLogic: Could not look up host "north.america.svxlink"'])
        self.assertEqual(a["dns_bad"], "north.america.svxlink")
        self.assertFalse(a["seen"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
