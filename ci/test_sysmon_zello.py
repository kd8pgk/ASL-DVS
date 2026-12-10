import glob
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="sysmon_zello_")
os.environ.setdefault("SYSMON_CONFIG_DIR", os.path.join(WORK, "cfg"))


def load(pattern, name):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    path = sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


SM = load("sysmon_v[0-9]*.py", "zello_sm")

RPT = """[general]

[node-main](!)
duplex = 1

[652702](node-main)
rxchannel = SimpleUSB/usb

[1920](node-main)
rxchannel = USRP/127.0.0.1:34013:32013
"""


class EnvFormat(unittest.TestCase):
    def test_reads_44helpers_escaped_form(self):
        text = '[Service]\nEnvironment=ZELLO_PASSWORD="p%%\\"\\\\w"\nEnvironment=ZELLO_CHANNEL="My Channel"\n'
        env = SM._zello_parse_env_lines(text)
        self.assertEqual(env["ZELLO_PASSWORD"], 'p%"\\w')
        self.assertEqual(env["ZELLO_CHANNEL"], "My Channel")

    def test_writes_the_same_escaped_form_and_round_trips(self):
        env = {"ZELLO_PASSWORD": '100% "x" \\y', "ZELLO_CHANNEL": "A B", "LOG_LEVEL": "INFO"}
        text = SM._zello_serialize_env(env)
        self.assertIn('Environment=ZELLO_PASSWORD="100%% \\"x\\" \\\\y"', text)
        got = SM._zello_parse_env_lines(text)
        for k, v in env.items():
            self.assertEqual(got[k], v)

    def test_whole_assignment_quotes(self):
        env = SM._zello_parse_env_lines('[Service]\nEnvironment="ZELLO_CHANNEL=Two Words" A=1\n')
        self.assertEqual(env, {"ZELLO_CHANNEL": "Two Words", "A": "1"})

    def test_fork_keys_are_accepted(self):
        clean, err = SM._zello_validate_env_payload({"HEALTH_PORT": "8099", "USRP_PREKEY_MS": "200"})
        self.assertEqual(err, "")
        self.assertIn("G4ZWH fork", SM._zello_serialize_env(dict(clean)))


class NodeByPorts(unittest.TestCase):
    def rpt(self):
        with mock.patch.object(SM, "read_path_file", return_value=(RPT, "")):
            return SM._dvsm_read_rpt_conf()

    def test_node_found_by_its_ports(self):
        n = SM._zello_find_node(self.rpt(), "34013", "32013")
        self.assertEqual(n["id"], "1920")

    def test_falls_back_to_1918(self):
        self.assertIsNone(SM._zello_find_node(self.rpt(), "1", "2"))


class SharedState(unittest.TestCase):
    JOURNAL = "\n".join([
        "2026-12-10T10:00:00+0000 host asl-zello-bridge[1]: INFO:ZelloController:Logging in...",
        "2026-12-10T10:00:01+0000 host asl-zello-bridge[1]: INFO:ZelloController:Logged in!",
        "2026-12-10T10:00:01+0000 host asl-zello-bridge[1]: INFO:ZelloController:Channel is ready",
        "2026-12-10T10:00:05+0000 host asl-zello-bridge[1]: INFO:ZelloController:Keyed:alice",
        "2026-12-10T10:00:09+0000 host asl-zello-bridge[1]: INFO:ZelloController:UnKeyed:alice (4.0s)",
        "2026-12-10T10:00:12+0000 host asl-zello-bridge[1]: INFO:ZelloController:Keyed:USRP",
    ])

    def run_with(self, journal):
        res = subprocess.CompletedProcess([], 0, stdout=journal, stderr="")
        with mock.patch("subprocess.run", return_value=res):
            return SM.zello_bridge_state("", 50)

    def test_reads_login_keys_and_radio_side(self):
        st = self.run_with(self.JOURNAL)
        self.assertTrue(st["authenticated"] and st["channel_ready"])
        self.assertFalse(st["currently_keyed"])
        self.assertTrue(st["radio_keyed"])
        self.assertEqual(st["last_activity"], "Keyed: USRP")

    def test_fork_no_audio_unkey_is_read(self):
        st = self.run_with(self.JOURNAL + "\n2026-12-10T10:00:20+0000 h b[1]: INFO:Z:UnKeyed:bob (no audio for 2.0s, released)")
        self.assertEqual(st["last_activity"], "UnKeyed: bob")

    def test_not_authorized_and_kicked(self):
        st = self.run_with("x: ERROR:Z:Server error: {'seq': 1, 'error': 'not authorized'}")
        self.assertEqual(st["last_error"], "Not authorized")
        st = self.run_with(self.JOURNAL + "\nx: ERROR:Z:Kicked from channel")
        self.assertFalse(st["authenticated"])


if __name__ == "__main__":
    unittest.main()
