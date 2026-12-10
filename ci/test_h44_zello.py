import configparser
import glob
import importlib.util
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newest(pattern):
    def key(f):
        return [int(x) for x in re.findall(r"\d+", os.path.basename(f))[:3]]
    return sorted(glob.glob(os.path.join(ROOT, pattern)), key=key)[-1]


spec = importlib.util.spec_from_file_location("h44_zello_under_test", newest("44helper_v[0-9]*.py"))
h44 = importlib.util.module_from_spec(spec)
sys.modules["h44_zello_under_test"] = h44
spec.loader.exec_module(h44)


def make_key():
    out = subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:1024"],
                         capture_output=True, text=True, check=True)
    return out.stdout


class ZelloBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.saved = {}
        for name, val in (("_ZL_DROPIN_DIR", os.path.join(d, "dropin")),
                          ("_ZL_OVERRIDE", os.path.join(d, "dropin", "override.conf")),
                          ("_ZL_KEY_DIR", os.path.join(d, "keydir")),
                          ("_ZL_KEY", os.path.join(d, "keydir", "zello.key")),
                          ("_ZL_UNIT", os.path.join(d, "none.service"))):
            self.saved[name] = getattr(h44, name)
            setattr(h44, name, val)
        self.saved["_require_root"] = h44._require_root
        self.saved["save_config"] = h44.save_config
        self.saved["_cfg"] = getattr(h44, "_cfg", None)
        h44._require_root = lambda: None
        h44.save_config = lambda cfg: None
        h44._cfg = configparser.ConfigParser()

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(h44, k, v)
        self.tmp.cleanup()


class Escaping(unittest.TestCase):
    def test_tricky_values_survive_a_round_trip(self):
        for v in ['p%w', 'a"b', 'back\\slash', "it's", 'My Test Channel', '100% "quoted" \\ mix', '=equals=', '$HOME']:
            line = "Environment=K=" + h44._zl_sd_quote(v)
            self.assertEqual(h44._zl_env_parse(line)["K"], v, v)

    def test_percent_is_doubled_for_systemd(self):
        self.assertEqual(h44._zl_sd_quote("50%"), '"50%%"')

    def test_reads_every_legal_form(self):
        text = ('[Service]\nEnvironment=A=1\nEnvironment="B=two words"\nEnvironment=C="x y" D=4\n'
                '# Environment=E=no\nEnvironment=F=a%%b\n')
        env = h44._zl_env_parse(text)
        self.assertEqual(env, {"A": "1", "B": "two words", "C": "x y", "D": "4", "F": "a%b"})


class Override(unittest.TestCase):
    def test_keeps_other_lines_and_replaces_managed_keys(self):
        old = "[Unit]\nDescription=x\n\n[Service]\nEnvironment=ZELLO_USERNAME=old OTHER=keep\nNice=5\n"
        new = h44._zl_override_render(old, {"ZELLO_USERNAME": "new", "ZELLO_ISSUER": None})
        env = h44._zl_env_parse(new)
        self.assertEqual(env["ZELLO_USERNAME"], "new")
        self.assertEqual(env["OTHER"], "keep")
        self.assertIn("Nice=5", new)
        self.assertIn("[Unit]\nDescription=x", new)
        self.assertNotIn("ZELLO_ISSUER", new)

    def test_creates_a_service_section(self):
        new = h44._zl_override_render(None, {"A": "1"})
        self.assertTrue(new.startswith("[Service]\n"))
        self.assertEqual(h44._zl_env_parse(new), {"A": "1"})


class Key(unittest.TestCase):
    def test_sample_token_is_refused(self):
        _t, why = h44._zl_key_clean("eyJhbGciOiJSUzI1NiJ9.eyJpc3MiOiJ4In0.c2lnbmF0dXJl")
        self.assertIn("Sample Development Token", why)

    def test_joined_lines_are_refused(self):
        _t, why = h44._zl_key_clean("-----BEGIN PRIVATE KEY----- MIIB abc -----END PRIVATE KEY-----")
        self.assertIn("incomplete", why)

    def test_windows_line_endings_and_spaces_are_cleaned(self):
        k = make_key()
        text, why = h44._zl_key_clean("  " + k.replace("\n", "\r\n") + "\r\n\r\n")
        self.assertEqual(why, "")
        self.assertEqual(text, k)


class Account(ZelloBase):
    def form(self, **kw):
        base = {"action": "save", "mode": "free", "username": "BridgeUser", "password": 'p%"\\w', "channel": "My Channel",
                "issuer": "Wlc6bWVzaDox.XEMJKRXHmlunNhsyUswNBG/Kh1GZ7qxChIWyHWGgehc=", "key": make_key()}
        base.update(kw)
        return base

    def test_save_writes_private_files_and_values_the_bridge_reads(self):
        r = h44._dispatch_zello_account(self.form())
        self.assertTrue(r["success"], r)
        self.assertEqual(stat.S_IMODE(os.stat(h44._ZL_OVERRIDE).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(h44._ZL_KEY).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(h44._ZL_KEY_DIR).st_mode), 0o700)
        env = h44._zl_env_parse(open(h44._ZL_OVERRIDE).read())
        self.assertEqual(env["ZELLO_PASSWORD"], 'p%"\\w')
        self.assertEqual(env["ZELLO_CHANNEL"], "My Channel")
        self.assertEqual(env["ZELLO_PRIVATE_KEY"], h44._ZL_KEY)
        self.assertEqual(env["USRP_RXPORT"], "34012")
        self.assertEqual(env["USRP_TXPORT"], "32012")
        self.assertEqual(env["ZELLO_WS_ENDPOINT"], "wss://zello.io/ws")
        self.assertNotIn("p%", r["output"])

    def test_blank_password_and_key_keep_what_is_saved(self):
        self.assertTrue(h44._dispatch_zello_account(self.form())["success"])
        r = h44._dispatch_zello_account(self.form(password="", key="", channel="Other"))
        self.assertTrue(r["success"], r)
        env = h44._zl_env_parse(open(h44._ZL_OVERRIDE).read())
        self.assertEqual(env["ZELLO_PASSWORD"], 'p%"\\w')
        self.assertEqual(env["ZELLO_CHANNEL"], "Other")

    def test_status_never_returns_the_password_or_key(self):
        h44._dispatch_zello_account(self.form())
        a = h44._zl_account()
        self.assertTrue(a["password_set"] and a["key_set"])
        flat = repr(a)
        self.assertNotIn('p%"', flat)
        self.assertNotIn("BEGIN", flat)

    def test_bad_key_saves_nothing(self):
        r = h44._dispatch_zello_account(self.form(key="-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n"))
        self.assertFalse(r["success"])
        self.assertFalse(os.path.exists(h44._ZL_OVERRIDE))
        self.assertFalse(os.path.exists(h44._ZL_KEY))

    def test_issuer_that_is_a_token_is_refused(self):
        r = h44._dispatch_zello_account(self.form(issuer="eyJhbGciOiJSUzI1NiJ9.eyJpc3MiOiJ4In0.c2lnbmF0dXJl"))
        self.assertFalse(r["success"])
        self.assertIn("Sample Development Token", r["output"])

    def test_work_mode_writes_endpoints_and_drops_free_keys(self):
        h44._dispatch_zello_account(self.form())
        r = h44._dispatch_zello_account(self.form(mode="work", network="mynet", key=""))
        self.assertTrue(r["success"], r)
        env = h44._zl_env_parse(open(h44._ZL_OVERRIDE).read())
        self.assertEqual(env["ZELLO_API_ENDPOINT"], "https://mynet.zellowork.com")
        self.assertEqual(env["ZELLO_WS_ENDPOINT"], "wss://zellowork.io/ws/mynet")
        self.assertNotIn("ZELLO_PRIVATE_KEY", env)
        self.assertNotIn("ZELLO_ISSUER", env)

    def test_complete_needs_the_checklist_too(self):
        h44._dispatch_zello_account(self.form())
        a = h44._zl_account()
        self.assertFalse(a["complete"])
        self.assertIn("6 checklist items", a["missing"])
        ids = [i for i, _s in h44._ZL_TICKS["free"]]
        self.assertTrue(h44._dispatch_zello_account({"action": "ticks", "ticks": ids})["success"])
        self.assertTrue(h44._zl_account()["complete"])

    def test_unknown_tick_is_refused(self):
        self.assertFalse(h44._dispatch_zello_account({"action": "ticks", "ticks": ["nope"]})["success"])

    def test_fork_settings_only_with_the_fork(self):
        h44._dispatch_zello_account(self.form())
        self.assertNotIn("HEALTH_PORT", h44._zl_env_parse(open(h44._ZL_OVERRIDE).read()))
        h44._dispatch_zello_settings({"source": "g4zwh"})
        h44._dispatch_zello_account(self.form(key="", prekey="200"))
        env = h44._zl_env_parse(open(h44._ZL_OVERRIDE).read())
        self.assertEqual(env["HEALTH_BIND"], "127.0.0.1")
        self.assertEqual(env["HEALTH_PORT"], "8099")
        self.assertEqual(env["USRP_PREKEY_MS"], "200")

    def test_forget_removes_both_files(self):
        h44._dispatch_zello_account(self.form())
        r = h44._dispatch_zello_account({"action": "forget"})
        self.assertTrue(r["success"])
        self.assertFalse(os.path.exists(h44._ZL_OVERRIDE) or os.path.exists(h44._ZL_KEY))


class AccountTest(unittest.TestCase):
    def test_token_is_rs256_signed_by_the_key(self):
        import base64, json
        with tempfile.TemporaryDirectory() as d:
            kp = os.path.join(d, "k.pem")
            open(kp, "w").write(make_key())
            tok, why = h44._zl_jwt("ISSUER.x=", kp)
            self.assertEqual(why, "")
            head, body, sig = tok.split(".")
            pad = lambda s: s + "=" * (-len(s) % 4)
            self.assertEqual(json.loads(base64.urlsafe_b64decode(pad(head))), {"alg": "RS256", "typ": "JWT"})
            claims = json.loads(base64.urlsafe_b64decode(pad(body)))
            self.assertEqual(claims["iss"], "ISSUER.x=")
            pub = os.path.join(d, "p.pem")
            subprocess.run(["openssl", "pkey", "-in", kp, "-pubout", "-out", pub], check=True)
            sf = os.path.join(d, "s.bin")
            open(sf, "wb").write(base64.urlsafe_b64decode(pad(sig)))
            r = subprocess.run(["openssl", "dgst", "-sha256", "-verify", pub, "-signature", sf],
                               input=(head + "." + body).encode(), capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def fake_server(self, replies):
        import base64, hashlib, json, socket, threading
        a, b = socket.socketpair()
        seen = {}

        def serve():
            head = b""
            while b"\r\n\r\n" not in head:
                head += b.recv(1024)
            key = [l.split(":", 1)[1].strip() for l in head.decode().split("\r\n") if l.lower().startswith("sec-websocket-key")][0]
            acc = base64.b64encode(hashlib.sha1((key + h44._ZL_WS_GUID).encode()).digest()).decode()
            b.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                       f"Sec-WebSocket-Accept: {acc}\r\n\r\n").encode())
            b.sendall(h44._ws_frame(0x9, b"hi"))
            for _i in range(2):
                op, data = h44._zl_ws_read_frame(b)
                if op == 0xA:
                    seen["pong"] = (op, data)
                else:
                    seen["logon"] = json.loads(data)
            for r in replies:
                b.sendall(h44._ws_frame(0x1, json.dumps(r).encode()))

        th = threading.Thread(target=serve, daemon=True)
        th.start()
        return a, b, th, seen

    def test_handshake_logon_and_channel_status(self):
        import time
        a, b, th, seen = self.fake_server([{"seq": 1, "success": True, "refresh_token": "x"},
                                           {"command": "on_channel_status", "status": "online", "users_online": 3}])
        self.assertEqual(h44._zl_ws_handshake(a, "zello.io", "/ws"), "")
        payload = {"command": "logon", "seq": 1, "username": "u", "password": "p", "channels": ["c"], "auth_token": "t"}
        res = h44._zl_logon_exchange(a, payload, time.monotonic() + 5)
        th.join(2)
        self.assertEqual(seen["pong"], (0xA, b"hi"))
        self.assertEqual(seen["logon"], payload)
        ok, text = h44._zl_explain(res, "free")
        self.assertTrue(ok)
        self.assertIn("online", text)
        a.close(); b.close()

    def test_not_authorized_explains_what_to_check(self):
        import time
        a, b, th, seen = self.fake_server([{"seq": 1, "error": "not authorized"}])
        h44._zl_ws_handshake(a, "zello.io", "/ws")
        res = h44._zl_logon_exchange(a, {"command": "logon", "seq": 1}, time.monotonic() + 5)
        ok, text = h44._zl_explain(res, "free")
        self.assertFalse(ok)
        self.assertIn("same Add Key", text)
        self.assertIn("clock", text)
        a.close(); b.close()

    def test_no_answer_is_reported(self):
        ok, text = h44._zl_explain({"answer": None}, "work")
        self.assertFalse(ok)
        self.assertIn("did not answer", text)

    def test_bad_handshake_answer_is_refused(self):
        import socket, threading
        a, b = socket.socketpair()
        def serve():
            b.recv(4096)
            b.sendall(b"HTTP/1.1 101 OK\r\nSec-WebSocket-Accept: wrong\r\n\r\n")
        threading.Thread(target=serve, daemon=True).start()
        self.assertIn("did not match", h44._zl_ws_handshake(a, "zello.io", "/ws"))
        a.close(); b.close()


class InstallGate(unittest.TestCase):
    def setUp(self):
        self.orig = (h44._zl_status, h44._dispatch_tab_action)
        self.calls = []
        h44._dispatch_tab_action = lambda p, fn, pfx, valid_distros=(): self.calls.append((p, pfx, valid_distros)) or {"success": True}

    def tearDown(self):
        h44._zl_status, h44._dispatch_tab_action = self.orig

    def status(self, pf_ok, complete):
        return lambda force=False: {"preflight_ok": pf_ok, "preflight": [{"title": "Clock synced", "status": "pass" if pf_ok else "fail"}],
                                    "account": {"complete": complete, "missing": [] if complete else ["issuer"]}}

    def test_install_refused_until_preflight_passes(self):
        h44._zl_status = self.status(False, True)
        r = h44._dispatch_zello_action({"mode": "install", "distro": "upstream", "step_id": "zl_pkgs"})
        self.assertFalse(r["success"])
        self.assertIn("Clock synced", r["output"])
        self.assertEqual(self.calls, [])

    def test_install_refused_until_account_complete(self):
        h44._zl_status = self.status(True, False)
        r = h44._dispatch_zello_action({"mode": "install", "distro": "upstream", "step_id": "zl_pkgs"})
        self.assertFalse(r["success"])
        self.assertIn("issuer", r["output"])

    def test_ready_install_and_any_purge_go_through(self):
        h44._zl_status = self.status(True, True)
        h44._dispatch_zello_action({"mode": "install", "distro": "g4zwh", "step_id": "zl_get"})
        h44._zl_status = self.status(False, False)
        h44._dispatch_zello_action({"mode": "purge", "distro": "upstream", "step_id": "x"})
        self.assertEqual([c[1] for c in self.calls], ["zl", "zl"])
        self.assertEqual(self.calls[0][2], ("upstream", "g4zwh"))

    def test_steps_are_pinned_and_single_line(self):
        for src, s in h44._ZL_SOURCES.items():
            steps = h44._ZL_SCRIPTS["install"][src]
            self.assertIn(s["commit"], [x for x in steps if x["id"] == "zl_get"][0]["cmd"])
            for st in steps:
                self.assertNotIn("\n", st["cmd"], st["id"])


RPT = """[general]

[nodes]
652702 = radio@127.0.0.1/652702,NONE

[node-main](!)
rxchannel = SimpleUSB/usb
duplex = 1

[652702](node-main)
rxchannel = SimpleUSB/usb
"""


class BridgeNode(ZelloBase):
    def setUp(self):
        super().setUp()
        self.files = {h44._CFGR_RPT: RPT.encode(), h44._CFGR_EXT: b"[radio-secure]\nexten => 652702,1,rpt,652702\n"}
        self.written = {}
        real = self.saved["_cfgr_read_real"] = h44._cfgr_read
        for name in ("_cfgr_write_file", "_cfgr_auto_point", "_cfgr_meta_of", "_cfgr_installed", "_cfgr_bindport"):
            self.saved[name] = getattr(h44, name)
        h44._cfgr_read = lambda path: self.files.get(path) if path in self.files else (real(path) if path == h44._ZL_OVERRIDE else None)
        def write(path, data, uid, gid, mode):
            self.files[path] = data
            self.written[path] = data
            return "written"
        h44._cfgr_write_file = write
        h44._cfgr_auto_point = lambda reason, groups: ("auto1", [])
        h44._cfgr_meta_of = lambda path: (None, None, 0o644)
        h44._cfgr_installed = lambda: {}
        h44._cfgr_bindport = lambda: "4569"

    def tearDown(self):
        h44._cfgr_read = self.saved.pop("_cfgr_read_real")
        super().tearDown()

    def save_account(self):
        h44._dispatch_zello_account({"action": "save", "mode": "work", "username": "u", "password": "SECRETPW",
                                     "channel": "c", "network": "net"})

    def test_preview_changes_nothing_and_never_shows_the_password(self):
        self.save_account()
        r = h44._dispatch_zello_node({"action": "bridge_preview"})
        self.assertTrue(r["success"], r)
        self.assertIn("[1918]", r["output"])
        self.assertIn("USRP/127.0.0.1:34012:32012", r["output"])
        self.assertNotIn("SECRETPW", r["output"])
        self.assertEqual(self.written, {})

    def test_add_wires_the_node_and_sets_the_bridge_ports(self):
        self.save_account()
        h44._zl_override_write({"USRP_RXPORT": "1", "USRP_TXPORT": "2"})
        r = h44._dispatch_zello_node({"action": "bridge"})
        self.assertTrue(r["success"], r)
        self.assertNotIn("SECRETPW", r["output"])
        rpt = self.files[h44._CFGR_RPT].decode()
        self.assertIn("[1918](node-main)", rpt)
        self.assertIn("rxchannel = USRP/127.0.0.1:34012:32012", rpt)
        env = h44._zl_env_parse(open(h44._ZL_OVERRIDE).read())
        self.assertEqual((env["USRP_RXPORT"], env["USRP_TXPORT"]), ("34012", "32012"))
        self.assertEqual(env["ZELLO_PASSWORD"], "SECRETPW")
        self.assertEqual(stat.S_IMODE(os.stat(h44._ZL_OVERRIDE).st_mode), 0o600)
        self.assertNotIn(h44._ZL_OVERRIDE, self.written)
        w = h44._zl_wiring()
        self.assertTrue(w["wired"])
        self.assertEqual(w["node"], "1918")
        again = h44._dispatch_zello_node({"action": "bridge"})
        self.assertIn("already wired", again["output"])

    def test_taken_node_and_ports_move_to_the_next_free(self):
        self.files[h44._CFGR_RPT] = (RPT + "\n[1918]\nrxchannel = USRP/127.0.0.1:34012:32012\n").encode()
        pick = h44._zl_bridge_pick("")
        self.assertNotEqual(pick[0], "1918")
        self.assertEqual(pick[1:3], (34013, 32013))

    def test_remove_takes_out_the_node_44helper_added(self):
        self.save_account()
        h44._dispatch_zello_node({"action": "bridge"})
        r = h44._dispatch_zello_node({"action": "remove"})
        self.assertTrue(r["success"], r)
        self.assertNotIn("[1918]", self.files[h44._CFGR_RPT].decode())


class Verify(ZelloBase):
    def test_log_lines_map_to_plain_answers(self):
        ok = h44._zl_login_state("INFO:ZelloController:Logging in...\nINFO:ZelloController:Logged in!\nINFO:ZelloController:Channel is ready\n")
        self.assertTrue(ok["logged_in"] and ok["ready"])
        bad = h44._zl_login_state("ERROR:ZelloController:Server error: {'seq': 1, 'error': 'not authorized'}\nERROR:ZelloController:Authentication failed\n")
        self.assertFalse(bad["logged_in"])
        self.assertIn("not authorized", bad["problem"])
        kicked = h44._zl_login_state("Logged in!\nChannel is ready\nERROR:ZelloController:Kicked from channel\n")
        self.assertFalse(kicked["ready"])
        self.assertIn("signed in somewhere else", kicked["fix"])

    def test_running_bridge_values_are_compared_by_name_only(self):
        h44._dispatch_zello_account({"action": "save", "mode": "work", "username": "u", "password": "TOPSECRET",
                                     "channel": "c", "network": "net"})
        want = h44._zl_env_parse(open(h44._ZL_OVERRIDE).read())
        got = dict(want, ZELLO_PASSWORD="wrong")
        answers = {("systemctl", "is-active"): "active", ("systemctl", "is-enabled"): "enabled",
                   ("systemctl", "show"): "RestartUSec=2s\nStartLimitIntervalUSec=0\nMainPID=4242"}
        orig = (h44._zl_cmd, h44._zl_proc_env, h44._zl_wiring_safe, h44._zl_journal)
        try:
            h44._zl_cmd = lambda argv, timeout=5: (0, answers.get(tuple(argv[:2]), ""))
            h44._zl_proc_env = lambda pid: got if pid == "4242" else None
            h44._zl_wiring_safe = lambda: {"wired": True, "node": "1918", "a": "34012", "b": "32012"}
            h44._zl_journal = lambda lines=300: "Logged in!\nChannel is ready\n"
            v = h44._zl_verify()
        finally:
            h44._zl_cmd, h44._zl_proc_env, h44._zl_wiring_safe, h44._zl_journal = orig
        byid = {c["id"]: c for c in v["checks"]}
        self.assertEqual(byid["values"]["status"], "fail")
        self.assertIn("ZELLO_PASSWORD", byid["values"]["detail"])
        self.assertNotIn("TOPSECRET", repr(v))
        self.assertNotIn("wrong", repr(v))
        self.assertEqual(byid["login"]["status"], "pass")
        self.assertEqual(byid["restart"]["status"], "pass")
        self.assertFalse(v["ok"])

    def test_start_needs_a_wired_node(self):
        orig = h44._zl_status
        try:
            h44._zl_status = lambda force=False: {"preflight_ok": True, "preflight": [], "wiring": {"wired": False},
                                                  "account": {"complete": True, "missing": []}}
            self.assertIn("Wire the bridge node", h44._zl_install_gate("zl_start"))
            self.assertEqual(h44._zl_install_gate("zl_pkgs"), "")
        finally:
            h44._zl_status = orig

    def test_start_command_is_valid_shell(self):
        r = subprocess.run(["bash", "-n", "-c", h44._ZL_START_CMD], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_optional_account_purge_is_not_automatic(self):
        steps = h44._ZL_SCRIPTS["purge"]["upstream"]
        self.assertEqual([s["id"] for s in steps if s.get("auto") is False], ["zl_purge_account"])


class OverviewNotes(ZelloBase):
    def notes(self, running, journal, wiring):
        orig = (h44._zl_journal, h44._zl_wiring_safe)
        try:
            h44._zl_journal = lambda lines=300: journal
            h44._zl_wiring_safe = lambda: wiring
            return h44._zl_overview_notes(running)
        finally:
            h44._zl_journal, h44._zl_wiring_safe = orig

    def test_running_bridge_shows_source_channel_login_and_node(self):
        h44._dispatch_zello_account({"action": "save", "mode": "work", "username": "u", "password": "TOPSECRET",
                                     "channel": "Ohio Hams", "network": "net"})
        n = self.notes(True, "Logged in!\nChannel is ready\n", {"wired": True, "node": "1918", "a": 34012, "b": 32012})
        self.assertIn("Channel: Ohio Hams", n)
        self.assertIn("Login: logged in, channel ready", n)
        self.assertIn("Bridge node 1918: wired, USRP 34012/32012", n)
        self.assertTrue(n[0].startswith("Bridge: Upstream"))
        self.assertNotIn("TOPSECRET", repr(n))

    def test_problems_and_missing_parts_are_named(self):
        n = self.notes(True, "Authentication failed: not authorized\n", {"wired": False})
        self.assertIn("No channel set yet (account card on the Zello tab)", n)
        self.assertIn("Login: Zello said: not authorized.", n)
        self.assertIn("No bridge node in rpt.conf yet (Zello tab, card 7)", n)
        n = self.notes(False, "Logged in!\n", {"wired": False, "node": "1918", "a": 34012, "b": 32012, "state": "port"})
        self.assertFalse(any(x.startswith("Login:") for x in n))
        self.assertIn("Bridge node 1918: needs a look (Zello tab, card 7)", n)

    def test_a_failure_is_a_note_not_an_error(self):
        orig = h44._zl_override_text
        try:
            h44._zl_override_text = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
            n = self.notes(True, "", {})
        finally:
            h44._zl_override_text = orig
        self.assertTrue(any("Zello details unavailable: boom" in x for x in n), n)


if __name__ == "__main__":
    unittest.main()
