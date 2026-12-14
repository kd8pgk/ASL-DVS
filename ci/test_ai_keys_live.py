import glob
import importlib.util
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="ai_keys_live_")
os.environ.setdefault("NODERECORDER_CONFIG_DIR", os.path.join(WORK, "nr"))
os.environ.setdefault("NODERECORDER_WHISPER_DIR", os.path.join(WORK, "whisper"))
os.makedirs(os.environ["NODERECORDER_CONFIG_DIR"], exist_ok=True)

KEYS = {
    "anthropic": os.environ.get("ANTHROPIC_API_KEY", "").strip(),
    "openai": os.environ.get("OPENAI_API_KEY", "").strip(),
    "gemini": (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip(),
    "mistral": os.environ.get("MISTRAL_API_KEY", "").strip(),
    "xai": os.environ.get("XAI_API_KEY", "").strip(),
}
SEND = os.environ.get("ASL_TEST_AI_SEND") == "1"
NO_CREDIT_RE = re.compile(r"credit balance|no credit|insufficient_quota|exceeded your current quota|billing", re.I)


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


def note(text):
    print(f"\n    {text}", flush=True)


@unittest.skipUnless(KEYS["anthropic"], "set ANTHROPIC_API_KEY to check the Claude key Node Recorder uses")
class NodeRecorderClaudeKey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nr = load("nr_keys_live", "noderecorder_v[0-9]*.py")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(self.nr, "CLAUDE_KEY_PATH", os.path.join(self.tmp.name, "anthropic.key"))
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(self.nr, "CLAUDE_RETRY_SEC", ())
        p.start()
        self.addCleanup(p.stop)

    def test_key_saved_and_tested_for_free(self):
        nr = self.nr
        res = nr.claude_key_set({"key": KEYS["anthropic"]})
        if not KEYS["anthropic"].startswith("sk-ant-"):
            self.assertFalse(res["ok"])
            self.skipTest("the key does not start with sk-ant- (a proxy may add the real one); save step skipped")
        self.assertTrue(res["ok"], res)
        self.assertNotIn(KEYS["anthropic"], str(res))
        for model in nr.CLAUDE_MODELS:
            with mock.patch.object(nr, "_cfg_get", side_effect=lambda k, m=model: m if k == "claude_model" else nr.DEFAULT_CONFIG.get(k)):
                res = nr.claude_test()
            self.assertTrue(res.get("ok"), f"{model}: {res.get('error')}")
            note(f"Node Recorder Test key, {model}: {res['message'][:60]}...")

    def test_cleanup_call(self):
        if not SEND:
            self.skipTest("set ASL_TEST_AI_SEND=1 to send one short cleanup (free with no credit, under a cent with credit)")
        nr = self.nr
        turns = [{"ms": 0, "text": "this is kilo delta eight papa golf kilo checking in"}]
        cleaned, calls, _summary, errors = nr.claude_clean(turns, "Key test", KEYS["anthropic"], "claude-haiku-5-5", False)
        if errors:
            self.assertIn("no credit yet", errors[0], errors[0])
            self.assertEqual(cleaned[0]["text"], turns[0]["text"])
            note("Node Recorder cleanup: the key is accepted; the account has no credit yet, so the speech-to-text text is kept.")
        else:
            self.assertTrue(cleaned[0]["fixed"])
            self.assertIn("KD8PGK", calls)
            note(f"Node Recorder cleanup: {cleaned[0]['text']}")


class SysmonKeys(unittest.TestCase):
    BUILDS = (("pi02w", "sysmon_pi02w_v[0-9]*.py"), ("full", "sysmon_v[0-9]*.py"))
    mods = {}

    @classmethod
    def setUpClass(cls):
        if not any(KEYS.values()):
            raise unittest.SkipTest("set ANTHROPIC_API_KEY, OPENAI_API_KEY, GEMINI_API_KEY, MISTRAL_API_KEY or XAI_API_KEY")
        for build, pattern in cls.BUILDS:
            cls.mods[build] = load(f"sm_keys_live_{build}", pattern)

    def cfg(self, sm, prov, model=""):
        cfg = sm._ai_default_cfg()
        cfg["keys"] = {prov: KEYS[prov]}
        cfg["provider"] = prov
        if model:
            cfg.setdefault("models", {})[prov] = model
        return cfg

    def check_provider(self, prov):
        if not KEYS[prov]:
            self.skipTest(f"no key for {prov}")
        for build, sm in self.mods.items():
            with self.subTest(build=build):
                cfg = self.cfg(sm, prov)
                if not (os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")):
                    reach = sm.ai_reach(cfg, prov)
                    self.assertTrue(reach["ok"], reach)
                try:
                    models = sm.ai_list_models(cfg, prov)
                except sm.AiError as exc:
                    self.fail(f"SysMon {build}, {prov}: the model list failed: {exc}")
                self.assertTrue(models, f"SysMon {build}, {prov}: no models listed")
                want = sm._AI_PROVIDERS[prov]["default_model"]
                if want:
                    self.assertIn(want, models, f"SysMon {build}: the default model {want} is not offered to this key")
                note(f"SysMon {build}, {prov}: the key works (free model list, {len(models)} models)")
                if not SEND:
                    continue
                model = want or models[0]
                cfg = self.cfg(sm, prov, model)
                try:
                    out = sm.ai_complete(cfg, prov, "Reply with the single word OK.", system="Answer in one word.",
                                         max_tokens=16)
                    note(f"SysMon {build}, {prov} {model}: answered {out['answer'][:40]!r}")
                except sm.AiError as exc:
                    self.assertRegex(str(exc), NO_CREDIT_RE, f"SysMon {build}, {prov}: {exc}")
                    note(f"SysMon {build}, {prov}: the key is accepted; the account has no credit yet ({exc})")

    def test_anthropic(self):
        self.check_provider("anthropic")

    def test_openai(self):
        self.check_provider("openai")

    def test_gemini(self):
        self.check_provider("gemini")

    def test_mistral(self):
        self.check_provider("mistral")

    def test_xai(self):
        self.check_provider("xai")


if __name__ == "__main__":
    unittest.main(verbosity=2)
