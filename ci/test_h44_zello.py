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


if __name__ == "__main__":
    unittest.main()
