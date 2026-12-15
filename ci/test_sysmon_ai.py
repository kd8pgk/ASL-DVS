import glob
import http.server
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="sysmon_ai_")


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


BUILD = os.environ.get("ASL_TEST_SYSMON_BUILD", "full")
PATTERN = "sysmon_pi02w_v[0-9]*.py" if BUILD == "pi02w" else "sysmon_v[0-9]*.py"
SM = load("ai_sm", PATTERN)

WG_KEY = "yAnz5TF+lXXJte14tji3zlMNq+hd2rYUIgJBgB3fBmk="
API_KEY = "sk-ant-api03-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


class FakeHandler:
    def __init__(self, path="/"):
        self.path = path
        self.headers = {}
        self.client_address = ("127.0.0.1", 1)
        self.sent = []

    def send_json(self, data, status=200, extra_headers=None):
        self.sent.append((status, data))

    @property
    def last(self):
        return self.sent[-1]


class AiFileCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=WORK)
        self.p_file = mock.patch.object(SM, "_AI_FILE", Path(self.dir) / "ai.json")
        self.p_file.start()
        self.p_root = mock.patch.object(SM.os, "geteuid", return_value=0)
        self.p_root.start()
        SM._ai_calls.clear()

    def tearDown(self):
        mock.patch.stopall()
        shutil.rmtree(self.dir, ignore_errors=True)


class RedactText(unittest.TestCase):
    def test_secrets_in_config_lines_are_hidden(self):
        cases = {
            "secret = hunter22": "hunter22",
            "AUTH_KEY=abcdef123": "abcdef123",
            "ZELLO_PASSWORD: s3cr3tpw": "s3cr3tpw",
            "api_key = 'quoted value'": "quoted value",
            "register => 652701:mypass@register.allstarlink.org": "mypass",
            "url https://kd8pgk:pw1234@example.org/x": "pw1234",
            "Authorization: Bearer abcdefghijklmnop": "abcdefghijklmnop",
            "key " + API_KEY: API_KEY,
            "gemini AIzaSyA1234567890abcdefghijklmnopqrstuv": "AIzaSyA1234567890abcdefghijklmnopqrstuv",
            "PrivateKey = " + WG_KEY: WG_KEY,
            "peer " + WG_KEY + " ok": WG_KEY,
        }
        for line, secret in cases.items():
            out = SM.ai_redact_text(line, hide_ips=False)
            self.assertNotIn(secret, out, line)
            self.assertIn("[hidden]", out, line)

    def test_private_key_block_is_hidden(self):
        pem = "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkq\nabc\n-----END PRIVATE KEY-----\nafter"
        out = SM.ai_redact_text(pem)
        self.assertNotIn("MIIEvQ", out)
        self.assertIn("after", out)

    def test_ordinary_words_stay(self):
        for line in ("Keyed:KD8PGK", "UnKeyed:KD8PGK (4.2s)", "passed: 12", "monkey business",
                     "keyed_by: KD8PGK", "Private key private and valid", "Status: active (running)"):
            self.assertEqual(SM.ai_redact_text(line, hide_ips=False), line)

    def test_public_ips_hidden_private_kept(self):
        text = ("wan 8.8.8.8 lan 192.168.1.5 lo 127.0.0.1 ampr 44.31.2.3 cgnat 100.64.1.1 "
                "v6 2001:4860:4860::8888 ll fe80::1 time 12:30:45 mac b8:27:eb:01:02:03 ver 1.2.3.4.5")
        out = SM.ai_redact_text(text, hide_ips=True)
        for gone in ("8.8.8.8", "44.31.2.3", "2001:4860:4860::8888"):
            self.assertNotIn(gone, out)
        for kept in ("192.168.1.5", "127.0.0.1", "100.64.1.1", "fe80::1", "12:30:45", "b8:27:eb:01:02:03",
                     "1.2.3.4.5"):
            self.assertIn(kept, out)
        self.assertEqual(SM.ai_redact_text("wan 8.8.8.8", hide_ips=False), "wan 8.8.8.8")


class RedactObj(unittest.TestCase):
    def test_fields(self):
        obj = {
            "rows": [{"key": "BMPassword set", "status": "ok"}, {"pass": "pass"}],
            "passwords": {"652701": "abc"},
            "bm_password": "xyz",
            "has_password": True,
            "fields": [{"label": "BM Password", "value": "plain", "masked": True, "secret": "plain"},
                       {"label": "BM Port", "value": "54006", "masked": False, "secret": None}],
            "log": "line\nsecret=topsecret\n",
            "empty_token": "",
        }
        out = SM.ai_redact_obj(obj)
        flat = json.dumps(out)
        for gone in ("abc", "xyz", "plain", "topsecret"):
            self.assertNotIn('"' + gone, flat)
            self.assertNotIn(gone + '"', flat)
        self.assertEqual(out["rows"][0]["key"], "BMPassword set")
        self.assertEqual(out["rows"][1]["pass"], "pass")
        self.assertIs(out["has_password"], True)
        self.assertEqual(out["fields"][1]["value"], "54006")
        self.assertEqual(out["passwords"], "[hidden]")
        self.assertEqual(out["empty_token"], "")

    def test_render_is_readable(self):
        lines = SM.ai_render({"ok": True, "name": "x", "units": ["a", "b"], "n": {"m": 1.5, "flag": False},
                              "list": [{"a": 1, "b": 2}], "text": "l1\nl2", "none": []})
        text = "\n".join(lines)
        self.assertNotIn("ok:", text)
        self.assertIn("units: a, b", text)
        self.assertIn("  m: 1.5", text)
        self.assertIn("  flag: no", text)
        self.assertIn("- a: 1", text)
        self.assertIn("text: |\n  l1\n  l2", text)
        self.assertIn("none: (none)", text)


class Snapshot(unittest.TestCase):
    def setUp(self):
        def overview(h):
            h.send_json({"ok": True, "host": {"wan_ip": "8.8.8.8", "lan": "192.168.1.9"},
                         "zello": {"password": "zpw", "user": "kd8pgk"}, "note": "secret=abc123"})

        def status(h):
            h.send_json({"ok": True, "uptime": "3 days"})

        def broken(h):
            raise RuntimeError("boom")

        def big(h):
            h.send_json({"ok": True, "rows": ["row %05d " % i + "x" * 80 for i in range(2000)]})
        self.routes = {"/api/overview": overview, "/api/status": status, "/api/services": broken,
                       "/api/sdcard": big, "/api/sdcard/test": status}
        mock.patch.object(SM, "_GET_ROUTES", self.routes).start()
        mock.patch.object(SM, "get_hostname", return_value="node1").start()

    def tearDown(self):
        mock.patch.stopall()

    def test_overview_hides_secrets_and_ips(self):
        d = SM.ai_snapshot("overview", hide_ips=True)
        self.assertTrue(d["ok"])
        t = d["text"]
        self.assertIn("Overview tab", t)
        self.assertIn("== /api/overview ==", t)
        self.assertIn("uptime: 3 days", t)
        self.assertIn("192.168.1.9", t)
        self.assertIn("user: kd8pgk", t)
        for gone in ("8.8.8.8", "zpw", "abc123"):
            self.assertNotIn(gone, t)
        self.assertIn("Public IP addresses are hidden", t)
        d2 = SM.ai_snapshot("overview", hide_ips=False)
        self.assertIn("8.8.8.8", d2["text"])
        self.assertNotIn("zpw", d2["text"])

    def test_route_errors_are_reported_not_raised(self):
        d = SM.ai_snapshot("services")
        self.assertTrue(d["ok"])
        self.assertIn("could not read: boom", d["text"])

    def test_cut_to_limit(self):
        d = SM.ai_snapshot("sdcard")
        self.assertTrue(d["cut"])
        self.assertLessEqual(d["bytes"], SM._AI_SNAPSHOT_MAX)
        self.assertIn("row 00000", d["text"])
        self.assertIn("[cut to 48 KB]", d["text"])

    def test_journal_keeps_newest(self):
        lines = "\n".join("2026-12-14T10:%02d:%02d node x[1]: warning %05d secret=pw%d" % (i // 60 % 60, i % 60, i, i)
                          for i in range(4000))
        with mock.patch.object(SM, "_run", return_value=lines) as run:
            d = SM.ai_snapshot("journal")
        self.assertIn("journalctl", run.call_args[0][0])
        self.assertTrue(d["cut"])
        self.assertIn("warning 03999", d["text"])
        self.assertNotIn("warning 00000", d["text"])
        self.assertNotIn("pw3999", d["text"])
        self.assertLessEqual(d["bytes"], SM._AI_SNAPSHOT_MAX)

    def test_unknown_tab(self):
        self.assertFalse(SM.ai_snapshot("edit")["ok"])
        h = FakeHandler("/api/ai/snapshot?tab=../etc")
        SM._route_ai_snapshot_get(h)
        self.assertEqual(h.last[0], 400)
        self.assertIn("message", h.last[1])

    def test_every_tab_maps_to_real_routes(self):
        mock.patch.stopall()
        for tab, (_label, paths) in SM._AI_TABS.items():
            self.assertIn(tab, SM._ALL_TABS)
            for p in paths:
                self.assertIn(p.split("?")[0], SM._GET_ROUTES, f"{tab}: {p}")
        for tab in SM._ALL_TABS:
            if tab not in ("ai", "edit"):
                self.assertIn(tab, SM._AI_TABS)


class Config(AiFileCase):
    def test_defaults(self):
        cfg = SM._ai_load()
        self.assertEqual(cfg["provider"], "anthropic")
        self.assertTrue(cfg["hide_ips"])
        self.assertEqual([x["name"] for x in cfg["links"]], ["Claude", "ChatGPT", "Gemini"])
        self.assertEqual(SM._ai_model(cfg, "anthropic"), "claude-sonnet-5-5")

    def test_links_validated(self):
        h = FakeHandler()
        for bad in ([{"name": "x", "url": "http://a.example"}], [{"name": "x", "url": "javascript:alert(1)"}],
                    [{"name": "", "url": "https://a.example"}], [{"name": "x", "url": "https://u:p@a.example"}],
                    [{"name": "x", "url": "https://a.example/\"><b>"}],
                    [{"name": "n%d" % i, "url": "https://a.example"} for i in range(7)]):
            SM._route_ai_config_post(h, {"links": bad})
            self.assertEqual(h.last[0], 400, bad)
            self.assertIn("message", h.last[1])
        SM._route_ai_config_post(h, {"links": [{"name": "Mine", "url": "https://ai.example/chat"}], "link": 5,
                                     "hide_ips": False})
        self.assertEqual(h.last[0], 200)
        d = h.last[1]
        self.assertEqual(d["links"], [{"name": "Mine", "url": "https://ai.example/chat"}])
        self.assertEqual(d["link"], 0)
        self.assertFalse(d["hide_ips"])
        self.assertEqual(oct(os.stat(SM._AI_FILE).st_mode & 0o777), "0o600")

    def test_key_never_returned(self):
        h = FakeHandler()
        SM._route_ai_key_post(h, {"provider": "anthropic", "key": "short"})
        self.assertEqual(h.last[0], 400)
        SM._route_ai_key_post(h, {"provider": "anthropic", "key": API_KEY})
        self.assertEqual(h.last[0], 200)
        self.assertNotIn(API_KEY, json.dumps(h.last[1]))
        self.assertEqual(h.last[1]["providers"]["anthropic"]["key_hint"], "…" + API_KEY[-4:])
        self.assertTrue(h.last[1]["providers"]["anthropic"]["checks"]["key_made"])
        g = FakeHandler()
        SM._route_ai_config_get(g)
        self.assertNotIn(API_KEY, json.dumps(g.last[1]))
        self.assertIn(API_KEY, SM._AI_FILE.read_text())
        SM._route_ai_key_forget_post(h, {"provider": "anthropic"})
        self.assertEqual(h.last[1]["providers"]["anthropic"]["key_hint"], "")
        self.assertNotIn(API_KEY, SM._AI_FILE.read_text())

    def test_not_root_refused(self):
        with mock.patch.object(SM.os, "geteuid", return_value=1000):
            for fn in (SM._route_ai_config_post, SM._route_ai_key_post, SM._route_ai_key_forget_post,
                       SM._route_ai_reach_post, SM._route_ai_test_post, SM._route_ai_ask_post):
                h = FakeHandler()
                fn(h, {"provider": "anthropic", "key": API_KEY})
                self.assertFalse(h.last[1]["ok"])
                self.assertIn("message", h.last[1])

    def test_manual_checks_and_model(self):
        h = FakeHandler()
        SM._route_ai_config_post(h, {"provider": "openai", "checks": {"account": True, "limit": True, "x": True}})
        p = h.last[1]["providers"]["openai"]
        self.assertEqual(p["checks"], {"account": True, "limit": True, "key_made": False})
        self.assertFalse(p["state"]["model"])
        SM._route_ai_config_post(h, {"model": "bad model!"})
        self.assertEqual(h.last[0], 400)
        SM._route_ai_config_post(h, {"model": "gpt-test-1"})
        self.assertEqual(h.last[1]["providers"]["openai"]["model"], "gpt-test-1")
        self.assertEqual(h.last[1]["provider"], "openai")

    def test_custom_url(self):
        h = FakeHandler()
        SM._route_ai_config_post(h, {"provider": "custom", "custom_url": "ftp://x"})
        self.assertEqual(h.last[0], 400)
        SM._route_ai_config_post(h, {"provider": "custom", "custom_url": "http://192.168.1.20:11434/v1/"})
        d = h.last[1]
        self.assertEqual(d["custom_url"], "http://192.168.1.20:11434/v1")
        self.assertEqual(d["providers"]["custom"]["host"], "192.168.1.20")
        self.assertTrue(d["providers"]["custom"]["state"]["key"])

    def test_damaged_file(self):
        SM._AI_FILE.write_text("{not json")
        self.assertEqual(SM._ai_load()["provider"], "anthropic")
        SM._AI_FILE.write_text(json.dumps({"provider": "evil", "links": [{"name": "a", "url": "javascript:x"}],
                                           "keys": {"anthropic": "has space in it"}, "models": {"x": "y"}}))
        cfg = SM._ai_load()
        self.assertEqual(cfg["provider"], "anthropic")
        self.assertEqual(cfg["links"], [])
        self.assertEqual(cfg["keys"], {})


class Providers(AiFileCase):
    def ready(self, prov, model=None):
        cfg = SM._ai_load()
        cfg["provider"] = prov
        cfg["keys"][prov] = API_KEY
        if model:
            cfg["models"][prov] = model
        return cfg

    def test_anthropic_request(self):
        cfg = self.ready("anthropic")
        seen = {}

        def fake(method, url, headers, body=None, timeout=60):
            seen.update(method=method, url=url, headers=headers, body=body)
            return 200, {"model": "claude-sonnet-5-5", "stop_reason": "end_turn",
                         "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": "All good."}]}
        with mock.patch.object(SM, "_ai_http", fake):
            r = SM.ai_complete(cfg, "anthropic", "report")
        self.assertEqual(r["answer"], "All good.")
        self.assertEqual(seen["url"], "https://api.anthropic.com/v1/messages")
        self.assertEqual(seen["headers"]["x-api-key"], API_KEY)
        self.assertEqual(seen["headers"]["anthropic-version"], "2026-10-21")
        self.assertEqual(seen["headers"]["anthropic-beta"], "server-side-fallback-2026-07-01")
        self.assertEqual(seen["body"]["model"], "claude-sonnet-5-5")
        self.assertEqual(seen["body"]["fallbacks"], "default")
        self.assertEqual(seen["body"]["messages"], [{"role": "user", "content": "report"}])
        self.assertNotIn("thinking", seen["body"])
        self.assertNotIn("temperature", seen["body"])

    def test_anthropic_other_model_plain(self):
        cfg = self.ready("anthropic", "claude-haiku-4-5")
        seen = {}

        def fake(method, url, headers, body=None, timeout=60):
            seen.update(headers=headers, body=body)
            return 200, {"content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn"}
        with mock.patch.object(SM, "_ai_http", fake):
            SM.ai_complete(cfg, "anthropic", "x")
        self.assertNotIn("fallbacks", seen["body"])
        self.assertNotIn("output_config", seen["body"])
        self.assertNotIn("anthropic-beta", seen["headers"])

    def test_anthropic_refusal_and_errors(self):
        cfg = self.ready("anthropic")
        with mock.patch.object(SM, "_ai_http", return_value=(200, {"content": [], "stop_reason": "refusal",
                                                                   "stop_details": {"category": "cyber"}})):
            with self.assertRaisesRegex(SM.AiError, "declined.*cyber"):
                SM.ai_complete(cfg, "anthropic", "x")
        with mock.patch.object(SM, "_ai_http", return_value=(401, {"type": "error", "error": {
                "type": "authentication_error", "message": "invalid x-api-key"}})):
            with self.assertRaisesRegex(SM.AiError, "HTTP 401: the key was refused \\(invalid x-api-key\\)"):
                SM.ai_complete(cfg, "anthropic", "x")

    def test_openai_style(self):
        cfg = self.ready("openai", "gpt-test")
        seen = {}

        def fake(method, url, headers, body=None, timeout=60):
            seen.update(url=url, headers=headers, body=body)
            return 200, {"model": "gpt-test", "choices": [{"message": {"content": "Fine."}, "finish_reason": "length"}]}
        with mock.patch.object(SM, "_ai_http", fake):
            r = SM.ai_complete(cfg, "openai", "q")
        self.assertEqual(seen["url"], "https://api.openai.com/v1/chat/completions")
        self.assertEqual(seen["headers"], {"Authorization": "Bearer " + API_KEY})
        self.assertEqual(seen["body"]["messages"][0]["role"], "system")
        self.assertEqual(r, {"answer": "Fine.", "model": "gpt-test", "cut": True})

    def test_gemini(self):
        cfg = self.ready("gemini", "gemini-test")
        seen = {}

        def fake(method, url, headers, body=None, timeout=60):
            seen.update(url=url, headers=headers, body=body)
            return 200, {"candidates": [{"content": {"parts": [{"text": "A"}, {"text": "B"}]}, "finishReason": "STOP"}]}
        with mock.patch.object(SM, "_ai_http", fake):
            r = SM.ai_complete(cfg, "gemini", "q")
        self.assertEqual(seen["url"], "https://generativelanguage.googleapis.com/v1beta/models/gemini-test:generateContent")
        self.assertEqual(seen["headers"], {"x-goog-api-key": API_KEY})
        self.assertEqual(r["answer"], "A\nB")
        with mock.patch.object(SM, "_ai_http", return_value=(200, {"promptFeedback": {"blockReason": "SAFETY"}})):
            with self.assertRaisesRegex(SM.AiError, "blocked: SAFETY"):
                SM.ai_complete(cfg, "gemini", "q")

    def test_model_lists(self):
        cfg = self.ready("gemini")
        with mock.patch.object(SM, "_ai_http", return_value=(200, {"models": [
                {"name": "models/gemini-a", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/embed-b", "supportedGenerationMethods": ["embedContent"]}]})):
            self.assertEqual(SM.ai_list_models(cfg, "gemini"), ["gemini-a"])
        cfg = self.ready("anthropic")
        with mock.patch.object(SM, "_ai_http", return_value=(200, {"data": [{"id": "claude-sonnet-5-5"},
                                                                           {"id": "claude-opus-5-5"}]})):
            self.assertEqual(SM.ai_list_models(cfg, "anthropic"), ["claude-opus-5-5", "claude-sonnet-5-5"])

    def test_needs_key_model_base(self):
        cfg = SM._ai_load()
        with self.assertRaisesRegex(SM.AiError, "API key"):
            SM.ai_complete(cfg, "anthropic", "x")
        with self.assertRaisesRegex(SM.AiError, "model"):
            SM.ai_complete(self.ready("openai"), "openai", "x")
        with self.assertRaisesRegex(SM.AiError, "address"):
            SM.ai_complete(cfg, "custom", "x")


class Routes(AiFileCase):
    def make_ready(self):
        cfg = SM._ai_load()
        cfg["keys"]["anthropic"] = API_KEY
        SM._ai_checks(cfg, "anthropic")["test"] = 1
        SM._ai_save(cfg)

    def test_ask_needs_ready(self):
        h = FakeHandler()
        SM._route_ai_ask_post(h, {"tab": "overview"})
        self.assertFalse(h.last[1]["ok"])
        self.assertIn("test call", h.last[1]["message"])

    def test_ask_builds_report_on_node(self):
        self.make_ready()
        seen = {}

        def fake_complete(cfg, prov, prompt, **kw):
            seen["prompt"] = prompt
            return {"answer": "Looks fine.", "model": "claude-sonnet-5-5", "cut": False}
        snap = {"ok": True, "tab": "overview", "label": "Overview", "text": "REPORT", "bytes": 6, "cut": False}
        with mock.patch.object(SM, "ai_complete", fake_complete), \
                mock.patch.object(SM, "ai_snapshot", return_value=snap) as ms:
            h = FakeHandler()
            SM._route_ai_ask_post(h, {"tab": "overview", "question": "Is it ok?", "text": "INJECTED"})
        self.assertTrue(h.last[1]["ok"], h.last)
        self.assertEqual(h.last[1]["answer"], "Looks fine.")
        ms.assert_called_once_with("overview", True)
        self.assertIn("Is it ok?", seen["prompt"])
        self.assertIn("REPORT", seen["prompt"])
        self.assertNotIn("INJECTED", seen["prompt"])
        h = FakeHandler()
        SM._route_ai_ask_post(h, {"tab": "overview", "question": "x" * 2001})
        self.assertEqual(h.last[0], 400)
        SM._route_ai_ask_post(h, {"tab": "edit"})
        self.assertEqual(h.last[0], 400)

    def test_rate_limit_and_one_at_a_time(self):
        self.make_ready()
        with mock.patch.object(SM, "ai_complete", return_value={"answer": "OK", "model": "m", "cut": False}):
            codes = []
            for _ in range(SM._AI_RATE_MAX + 1):
                h = FakeHandler()
                SM._route_ai_test_post(h, {})
                codes.append(h.last[0])
        self.assertEqual(codes[:-1], [200] * SM._AI_RATE_MAX)
        self.assertEqual(codes[-1], 429)
        SM._ai_calls.clear()
        self.assertTrue(SM._ai_call_lock.acquire(blocking=False))
        try:
            h = FakeHandler()
            SM._route_ai_test_post(h, {})
            self.assertEqual(h.last[0], 409)
        finally:
            SM._ai_call_lock.release()

    def test_test_call_marks_ready_and_errors_pass_through(self):
        cfg = SM._ai_load()
        cfg["keys"]["anthropic"] = API_KEY
        SM._ai_save(cfg)
        with mock.patch.object(SM, "_ai_http", return_value=(429, {"error": {"message": "no credit"}})):
            h = FakeHandler()
            SM._route_ai_test_post(h, {})
        self.assertFalse(h.last[1]["ok"])
        self.assertIn("no credit", h.last[1]["message"])
        with mock.patch.object(SM, "_ai_http", return_value=(200, {"content": [{"type": "text", "text": "OK"}],
                                                                   "stop_reason": "end_turn"})):
            h = FakeHandler()
            SM._route_ai_test_post(h, {})
        self.assertTrue(h.last[1]["ok"])
        self.assertTrue(h.last[1]["config"]["providers"]["anthropic"]["state"]["ready"])
        h = FakeHandler()
        SM._route_ai_key_post(h, {"key": API_KEY + "X"})
        self.assertFalse(h.last[1]["providers"]["anthropic"]["state"]["ready"])

    @unittest.skipUnless(BUILD == "pi02w", "the no-credit message is in the pi02w build")
    def test_no_credit_message(self):
        cases = [
            (400, {"type": "error", "error": {"type": "invalid_request_error",
                   "message": "Your credit balance is too low to access the Anthropic API. "
                              "Please go to Plans & Billing to upgrade or purchase credits."}}),
            (429, {"error": {"message": "You exceeded your current quota, please check your plan and billing details.",
                   "type": "insufficient_quota", "code": "insufficient_quota"}}),
            (402, {"error": {"message": "Insufficient credits", "code": 402}}),
        ]
        for status, doc in cases:
            text = SM._ai_err_text(status, doc)
            self.assertIn("no credit yet", text)
            self.assertIn("key was accepted", text)
        self.assertNotIn("no credit yet", SM._ai_err_text(429, {"error": {"message": "Rate limited, slow down"}}))
        self.assertNotIn("no credit yet", SM._ai_err_text(400, {"error": {"message": "max_tokens too large"}}))
        self.assertIn("refused", SM._ai_err_text(401, {"error": {"message": "invalid x-api-key"}}))
        cfg = SM._ai_load()
        cfg["keys"]["anthropic"] = API_KEY
        SM._ai_save(cfg)
        with mock.patch.object(SM, "_ai_http", return_value=cases[0]):
            h = FakeHandler()
            SM._route_ai_test_post(h, {})
        self.assertFalse(h.last[1]["ok"])
        self.assertIn("no credit yet", h.last[1]["message"])

    def test_models_route_needs_key(self):
        h = FakeHandler("/api/ai/models?provider=anthropic")
        SM._route_ai_models_get(h)
        self.assertIn("API key", h.last[1]["message"])


class FakeAi(http.server.BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *a):
        pass

    def _send(self, code, obj, extra=None):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        FakeAi.seen.append(("GET", self.path, dict(self.headers), None))
        if self.path == "/v1/models":
            self._send(200, {"data": [{"id": "llama-test"}, {"id": "../bad"}]})
        else:
            self._send(404, {"error": {"message": "nope"}})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n))
        FakeAi.seen.append(("POST", self.path, dict(self.headers), body))
        if self.path == "/redir/chat/completions":
            self._send(302, {}, {"Location": "http://example.invalid/steal"})
        elif self.path == "/v1/chat/completions":
            self._send(200, {"model": body["model"], "choices": [{"message": {"content": "OK"}}]})
        else:
            self._send(500, {"error": "server broke"})


class RealHttp(AiFileCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeAi)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def cfg(self, path="/v1"):
        cfg = SM._ai_load()
        cfg["provider"] = "custom"
        cfg["custom_url"] = f"http://127.0.0.1:{self.port}{path}"
        cfg["models"]["custom"] = "llama-test"
        return cfg

    def test_custom_server_end_to_end(self):
        FakeAi.seen.clear()
        cfg = self.cfg()
        self.assertEqual(SM.ai_list_models(cfg, "custom"), ["llama-test"])
        r = SM.ai_complete(cfg, "custom", "hello")
        self.assertEqual(r["answer"], "OK")
        post = [s for s in FakeAi.seen if s[0] == "POST"][0]
        self.assertNotIn("Authorization", post[2])
        self.assertEqual(post[3]["model"], "llama-test")
        reach = SM.ai_reach(cfg, "custom")
        self.assertTrue(reach["ok"], reach)

    def test_redirect_not_followed_and_errors(self):
        cfg = self.cfg("/redir")
        with self.assertRaisesRegex(SM.AiError, "HTTP 302: the server sent a redirect"):
            SM.ai_complete(cfg, "custom", "x")
        cfg = self.cfg("/broken")
        with self.assertRaisesRegex(SM.AiError, "HTTP 500 \\(server broke\\)"):
            SM.ai_complete(cfg, "custom", "x")

    def test_unreachable(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        cfg = SM._ai_load()
        cfg["custom_url"] = f"http://127.0.0.1:{port}/v1"
        cfg["models"]["custom"] = "m"
        with self.assertRaisesRegex(SM.AiError, "Could not reach 127.0.0.1"):
            SM.ai_complete(cfg, "custom", "x")
        r = SM.ai_reach(cfg, "custom")
        self.assertFalse(r["ok"])
        self.assertIn("Firewall tab", r["steps"][-1]["detail"])


class BuildTabs(unittest.TestCase):
    def test_send_buttons_match_the_build(self):
        dropped = {"net", "zello", "svx"}
        if BUILD == "pi02w":
            self.assertFalse(dropped & set(SM._AI_TABS))
            self.assertFalse(dropped & set(SM._ALL_TABS))
            self.assertTrue(SM.VERSION.endswith("-pi02w"))
        else:
            self.assertEqual(dropped & set(SM._AI_TABS), dropped)

    def test_pi02w_loads_urllib_only_when_used(self):
        if BUILD != "pi02w":
            self.skipTest("full build")
        code = ("import importlib.util, sys\n"
                "s = importlib.util.spec_from_file_location('m', sys.argv[1])\n"
                "m = importlib.util.module_from_spec(s)\n"
                "s.loader.exec_module(m)\n"
                "print('urllib.request' in sys.modules)\n")
        p = subprocess.run([sys.executable, "-c", code, newest(PATTERN)], capture_output=True, text=True,
                           timeout=120, cwd=WORK)
        self.assertEqual(p.stdout.strip().splitlines()[-1:], ["False"], p.stdout + p.stderr)
        self.assertIsNotNone(SM._ai_opener())


class PageStatic(unittest.TestCase):
    def test_tab_wiring(self):
        html = SM._HTML_BYTES.decode()
        self.assertIn('id="tbtn-ai"', html)
        self.assertIn('id="panel-ai"', html)
        self.assertIn('id="tabchk-ai"', html)
        self.assertIn('"sdcard","ai","edit"]', html)
        self.assertIn('payload["ui.ai_tab"] = "1";', html)
        self.assertNotIn("ASL-DVS", re.search(r"<title>(.*?)</title>", html).group(1))

    def test_enabled_tabs_migration(self):
        cfg = SM.configparser.ConfigParser()
        cfg.read_dict({"ui": {"enabled_tabs": "overview,services,edit"}})
        with mock.patch.object(SM, "_cfg", cfg):
            self.assertIn("ai", SM._get_enabled_tabs())
            cfg.set("ui", "ai_tab", "1")
            self.assertNotIn("ai", SM._get_enabled_tabs())


PAGE_JS = r"""
import { createRequire } from "module";
import { readFileSync } from "fs";
const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const require = createRequire(import.meta.url);
let chromium;
try { ({ chromium } = require(input.mod || "playwright")); } catch (e) { console.log(JSON.stringify({skip: "no playwright"})); process.exit(0); }
const launch = { headless: true, args: ["--no-sandbox"] };
let browser;
try { browser = await chromium.launch(launch); } catch (e) { console.log(JSON.stringify({skip: "no browser: " + e.message.slice(0, 200)})); process.exit(0); }
const out = { sizes: {}, errors: [] };
const cfg = input.cfg;
const snap = { ok: true, tab: "overview", label: "Overview", text: "SysMon report\n" + "line of text that is fairly long and will need wrapping in a small window\n".repeat(400), bytes: 30000, cut: false };
for (const [w, h] of input.sizes) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h } });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => out.errors.push(String(e.message || e)));
  await page.route("**/*", async (route) => {
    const u = new URL(route.request().url());
    if (u.pathname === "/") return route.fulfill({ status: 200, contentType: "text/html", body: input.html });
    if (u.pathname === "/api/ai/config") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(cfg) });
    if (u.pathname === "/api/ai/snapshot") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(snap) });
    if (u.pathname === "/api/config") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, ui: { enabled_tabs: input.tabs } }) });
    if (u.pathname.startsWith("/api/")) return route.fulfill({ status: 200, contentType: "application/json", body: '{"ok":true}' });
    return route.fulfill({ status: 404, body: "" });
  });
  await page.goto("http://node.test/");
  await page.waitForTimeout(800);
  await page.evaluate(() => switchTab("ai", "94,234,212"));
  await page.waitForSelector("#ai-send-overview", { timeout: 5000 });
  const r = { buttons: await page.$$eval("#ai-send-grid button", (b) => b.map((x) => x.id)) };
  r.steps = await page.$$eval("#ai-steps > li", (l) => l.length);
  r.links = await page.$$eval("#ai-link-sel option", (o) => o.map((x) => x.textContent));
  await page.click("#ai-send-overview");
  await page.waitForSelector("#ai-overlay.open", { timeout: 5000 });
  await page.waitForTimeout(150);
  const rect = async (sel) => page.$eval(sel, (el) => { const b = el.getBoundingClientRect(); return { l: b.left, t: b.top, r: window.innerWidth - b.right, b: window.innerHeight - b.bottom, w: b.width, h: b.height }; });
  r.ai = await rect("#ai-box");
  r.preview = await page.$eval("#ai-preview", (e) => e.value.slice(0, 13));
  r.sendShown = await page.$eval("#ai-send-btn", (e) => e.style.display !== "none");
  await page.click("#ai-box-btns .btn-muted");
  r.closed = await page.$eval("#ai-overlay", (e) => !e.classList.contains("open"));
  await page.evaluate(() => { confirm("A long question ".repeat(60)); });
  await page.waitForTimeout(150);
  r.modal = await rect("#modal-box");
  await page.evaluate(() => modalCancel());
  await page.evaluate(() => { const o = document.getElementById("radio-dialog-overlay"); o.style.display = "flex"; });
  await page.waitForTimeout(150);
  r.radio = await rect("#radio-dialog-box");
  await page.evaluate(() => { document.getElementById("radio-dialog-overlay").style.display = "none"; showWfmShutdown({ trigger: "low_voltage", reason: "x ".repeat(400) }); });
  await page.waitForTimeout(150);
  r.wfm = await rect("#wfm-shutdown-box");
  await page.evaluate(() => document.getElementById("wfm-shutdown-overlay").classList.remove("open"));
  await page.evaluate(() => { document.getElementById("dpanel").classList.add("open"); document.getElementById("dpanel-overlay").classList.add("open"); });
  await page.waitForTimeout(150);
  r.dpanel = await rect("#dpanel");
  await page.evaluate(() => { document.getElementById("dpanel").classList.remove("open"); document.getElementById("jp-overlay").classList.add("open"); });
  await page.waitForTimeout(150);
  r.jp = await rect("#jp-box");
  await page.evaluate(() => { document.getElementById("jp-overlay").classList.remove("open"); document.getElementById("allconf-overlay").classList.add("open"); });
  await page.waitForTimeout(150);
  r.allconf = await rect("#allconf-box");
  out.sizes[w + "x" + h] = r;
  await ctx.close();
}
await browser.close();
console.log(JSON.stringify(out));
"""


class PageInBrowser(AiFileCase):
    def test_ai_tab_and_popups_stay_on_screen(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        cfg = SM._ai_load()
        cfg["keys"]["anthropic"] = API_KEY
        SM._ai_checks(cfg, "anthropic")["test"] = 1
        pub = SM._ai_public_cfg(cfg)
        script = os.path.join(self.dir, "page.mjs")
        with open(script, "w") as f:
            f.write(PAGE_JS)
        tabs = [t for t in SM._ALL_TABS if t != "zello"]
        arg = json.dumps({"mod": os.environ.get("ASL_TEST_PLAYWRIGHT_MODULE") or "", "cfg": pub,
                          "html": SM._HTML_BYTES.decode(), "tabs": tabs,
                          "sizes": [[320, 480], [900, 560], [1280, 800]]})
        arg_file = os.path.join(self.dir, "page.json")
        with open(arg_file, "w") as f:
            f.write(arg)
        p = subprocess.run([node, script, arg_file], capture_output=True, text=True, timeout=180, cwd=self.dir)
        lines = [ln for ln in p.stdout.splitlines() if ln.startswith("{")]
        self.assertTrue(lines, p.stdout + p.stderr)
        res = json.loads(lines[-1])
        if "skip" in res:
            self.skipTest(res["skip"])
        self.assertEqual(res["errors"], [])
        for size, r in res["sizes"].items():
            self.assertIn("ai-send-overview", r["buttons"], size)
            self.assertIn("ai-send-journal", r["buttons"], size)
            self.assertNotIn("ai-send-edit", r["buttons"], size)
            self.assertNotIn("ai-send-zello", r["buttons"], size)
            self.assertEqual(r["links"], ["Claude", "ChatGPT", "Gemini"], size)
            self.assertGreaterEqual(r["steps"], 9, size)
            self.assertEqual(r["preview"], "SysMon report", size)
            self.assertTrue(r["sendShown"], size)
            self.assertTrue(r["closed"], size)
            for box in ("ai", "modal", "radio", "wfm", "dpanel", "jp", "allconf"):
                b = r[box]
                for edge in ("l", "t", "r", "b"):
                    self.assertGreaterEqual(round(b[edge]), 8, f"{size} {box} {edge}: {b}")


def tearDownModule():
    shutil.rmtree(WORK, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
