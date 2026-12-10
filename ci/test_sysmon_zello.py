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


class ExtraChecks(unittest.TestCase):
    def run_checks(self, show, sync, key_mode, links, log_text):
        d = tempfile.mkdtemp(dir=WORK)
        kp = os.path.join(d, "zello.key")
        key = subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:1024"],
                             capture_output=True, text=True, check=True).stdout
        with open(kp, "w") as fh:
            fh.write(key)
        os.chmod(kp, key_mode)
        def fake_run(argv, timeout=5):
            if argv[0] == "systemctl":
                return show
            if argv[0] == "timedatectl":
                return sync
            return ""
        cfg = {"env": {"ZELLO_PRIVATE_KEY": kp}, "mode": "free"}
        with mock.patch.object(SM, "_run", fake_run), \
             mock.patch.object(SM, "_nl_main_node", lambda cfg: "652702"), \
             mock.patch.object(SM, "_nl_lstats", lambda node: (True, links)), \
             mock.patch.object(SM, "_ph_tail", lambda p: log_text):
            rows = SM._zello_extra_checks(cfg, {"service_installed": True}, {"id": "1918"})
        return {r["key"].split(" ")[0] + (" " + r["key"].split(" ")[1] if r["key"].startswith("Node") else ""): r for r in rows}

    def test_all_good(self):
        r = self.run_checks("RestartUSec=2s\nStartLimitIntervalUSec=0", "yes", 0o600, ["1918"], "nothing\n")
        self.assertTrue(all(x["status"] == "pass" for x in r.values()), r)

    def test_problems_are_named(self):
        r = self.run_checks("RestartUSec=100ms\nStartLimitIntervalUSec=10s", "no", 0o644, [],
                            "x WARNING chan_usrp.c: Receive queue exceeds the threshold of 25\n" * 3)
        self.assertEqual(r["Restarts"]["status"], "warn")
        self.assertEqual(r["Clock"]["status"], "fail")
        self.assertEqual(r["Private"]["status"], "fail")
        self.assertIn("chmod 600", r["Private"]["fix"])
        self.assertEqual(r["Node 1918"]["status"], "info")
        self.assertEqual(r["chan_usrp"]["status"], "warn")
        self.assertIn("#1223", r["chan_usrp"]["fix"])
        self.assertIn("3 ", r["chan_usrp"]["value"])


class LogCard(unittest.TestCase):
    def test_log_action_reads_the_journal_with_a_safe_count(self):
        seen = []
        class H:
            def send_json(self, d, code=200):
                self.d = d
        h = H()
        j = "-- Journal begins --\n2026-12-10T10:00:00+0000 h b[1]: INFO:Z:Logged in!\n"
        def fake_run(argv, timeout=5):
            seen.append(argv)
            return j
        with mock.patch.object(SM, "_run", fake_run), mock.patch("os.geteuid", lambda: 0):
            SM._route_zello_post(h, {"action": "log", "lines": "999"})
        self.assertTrue(h.d["ok"])
        self.assertEqual(h.d["lines"], ["2026-12-10T10:00:00+0000 h b[1]: INFO:Z:Logged in!"])
        self.assertIn("200", seen[0])
        self.assertEqual(seen[0][:3], ["journalctl", "-u", "asl-zello-bridge"])


class NoPasswordToPage(unittest.TestCase):
    PW = 'Sup3r%"secret\\'

    def setUp(self):
        d = tempfile.mkdtemp(dir=WORK)
        from pathlib import Path
        self.path = Path(d) / "override.conf"
        self.path.write_text(SM._zello_serialize_env({"ZELLO_USERNAME": "bridge", "ZELLO_PASSWORD": self.PW,
                                                       "ZELLO_CHANNEL": "Chan One", "USRP_RXPORT": "34012"}))
        self.p = mock.patch.object(SM, "_ZELLO_OVERRIDE_PATH", self.path)
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def post(self, data):
        class H:
            def send_json(self, d, code=200):
                self.d = (code, d)
        h = H()
        with mock.patch("os.geteuid", lambda: 0), mock.patch.object(SM, "_run", lambda argv, timeout=5: ""):
            SM._route_zello_post(h, data)
        return h.d

    def test_payload_never_carries_the_password(self):
        import json
        d = SM._build_zello_payload()
        blob = json.dumps(d)
        self.assertNotIn("Sup3r", blob)
        self.assertIn("<redacted:", d["editable_content"])
        pw = [f for f in d["config"]["fields"] if f.get("label") == "Password"][0]
        self.assertTrue(pw["set"])
        self.assertIsNone(pw["secret"])
        self.assertIn("<hidden>", d["sample_override"])

    def test_saving_the_redacted_editor_text_keeps_the_password(self):
        text = SM._build_zello_payload()["editable_content"].replace("Chan One", "Chan Two")
        code, d = self.post({"action": "save_override_raw", "content": text})
        self.assertTrue(d["ok"], d)
        env = SM._zello_parse_env_lines(self.path.read_text())
        self.assertEqual(env["ZELLO_PASSWORD"], self.PW)
        self.assertEqual(env["ZELLO_CHANNEL"], "Chan Two")

    def test_a_typed_password_replaces_it(self):
        text = SM._zello_redact(self.path.read_text())
        text = re.sub(r'"ZELLO_PASSWORD=<redacted:[0-9a-f]{8}>"', '"ZELLO_PASSWORD=newpw"', text)
        code, d = self.post({"action": "save_override_raw", "content": text})
        self.assertTrue(d["ok"], d)
        self.assertEqual(SM._zello_parse_env_lines(self.path.read_text())["ZELLO_PASSWORD"], "newpw")

    def test_placeholder_without_a_saved_password_is_refused(self):
        self.path.write_text(SM._zello_serialize_env({"ZELLO_USERNAME": "bridge"}))
        code, d = self.post({"action": "save_override_raw",
                             "content": '[Service]\nEnvironment="ZELLO_PASSWORD=<redacted:0000abcd>"\n'})
        self.assertFalse(d["ok"])
        self.assertIn("type the password", d["message"])


class LogFilterTests(unittest.TestCase):
    def run_filter(self, lines):
        import json
        import shutil
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        with open(SM.__file__, encoding="utf-8") as fh:
            src = fh.read()
        m = re.search(r"function _svxHideLog\(line\) \{\n.*?\n\}", src, re.S)
        self.assertIsNotNone(m, "the page has no _svxHideLog")
        js = m.group(0) + "\nconsole.log(JSON.stringify(" + json.dumps(lines) + ".map(_svxHideLog)));"
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_key_up_lines_keep_the_callsign(self):
        lines = ["2026-12-10T12:00:00 n asl-zello-bridge[1]: Keyed:W8XYZ",
                 "2026-12-10T12:00:04 n asl-zello-bridge[1]: UnKeyed:W8XYZ (4.2s)",
                 "Keyed:USRP", "passed: 3 checks"]
        self.assertEqual(self.run_filter(lines), lines)

    def test_secrets_are_still_hidden(self):
        got = self.run_filter(["ZELLO_PASSWORD=abc", "x: password: hunter2", "AUTH_KEY=abc", "api_key: abc",
                               "apiKey=abc", "SECRET_TOKEN=abc", "secrets: abc", "PASSWORD = abc"])
        for line in got:
            self.assertTrue(line.endswith("<hidden>"), line)
            self.assertNotIn("abc", line)
            self.assertNotIn("hunter2", line)


if __name__ == "__main__":
    unittest.main()
