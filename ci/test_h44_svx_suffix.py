import glob
import importlib.util
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="h44_suffix_")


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


h44 = load("h44_suffix_under_test", newest("44helper_v[0-9]*.py"))


class BuildForm(unittest.TestCase):
    def form(self, **kw):
        return h44._bld_form_clean(dict({"callsign": "kd8pgk"}, **kw))

    def test_blank_suffix_is_the_default(self):
        f = self.form()
        self.assertEqual(f["svx_suffix"], "")
        self.assertNotIn("svx_suffix", h44._bld_svx_errors(f))
        self.assertEqual(h44._bld_step_fields("svx", "usrp_logic_conf", f)["callsign"], "KD8PGK")

    def test_suffix_goes_to_step_8(self):
        for raw in ("m", "-M", " M "):
            f = self.form(svx_suffix=raw)
            self.assertEqual(f["svx_suffix"], "M")
            self.assertEqual(h44._bld_svx_errors(f), {})
            self.assertEqual(h44._bld_step_fields("svx", "usrp_logic_conf", f)["callsign"], "KD8PGK-M")

    def test_bad_suffix(self):
        for raw in ("TOOLONG", "M!", "A B"):
            self.assertIn("svx_suffix", h44._bld_svx_errors(self.form(svx_suffix=raw)), raw)

    def test_step_8_accepts_what_the_form_makes(self):
        rx, _msg = h44._STEP_FIELD_RULES["callsign"]
        call = h44._bld_svx_call(self.form(svx_suffix="ABC"))
        self.assertEqual(call, "KD8PGK-ABC")
        self.assertTrue(rx.fullmatch(call))

    def test_magic_profile_only(self):
        self.assertIn("svx_suffix", h44._BLD_FIELDS_MAGIC)
        self.assertNotIn("svx_suffix", h44._BLD_FIELDS_TRAVEL)
        self.assertIn('id="mbx-svx_suffix"', h44._render_magic_panel())
        self.assertNotIn("svx_suffix", h44._render_build_panel())


class SetEverywhere(unittest.TestCase):
    def test_svx_fields_keep_a_suffix(self):
        forms = {f["fid"]: f["form"] for f in h44._CFGR_ID_FIELDS if f["fid"].startswith("svx_")}
        for fid in ("svx_simplex_call", "svx_repeater_call", "svx_reflector_call", "svx_usrp_call", "svx_usrp_call_d"):
            self.assertEqual(forms[fid], "svx", fid)
        self.assertEqual(forms["svx_el_call"], "echolink")
        self.assertEqual(h44._cfgr_id_render("svx", "KD8ABC", "KD8PGK-M"), "KD8ABC-M")
        self.assertEqual(h44._cfgr_id_render("svx", "KD8ABC", "KD8PGK"), "KD8ABC")
        self.assertEqual(h44._cfgr_id_parse("svx", "KD8PGK-M"), "KD8PGK")


class ReflectorStage(unittest.TestCase):
    def stage(self, call, suffix):
        g = {"installed": True, "conf": True,
             "reflector": {"host": "north.america.svxlink.net", "port": "5300", "key_set": True, "callsign": call}}
        form = {"callsign": "KD8PGK", "svx_suffix": suffix, "svx_host": "north.america.svxlink.net",
                "svx_port": "5300"}
        return h44._bld_svx_stage("svx_reflector", g, form, {})

    def test_compares_with_the_full_call(self):
        self.assertEqual(self.stage("KD8PGK-M", "M")[0], "done")
        self.assertEqual(self.stage("KD8PGK", "")[0], "done")
        self.assertEqual(self.stage("KD8PGK", "M")[0], "warn")
        self.assertEqual(self.stage("KD8PGK-M", "")[0], "warn")


if __name__ == "__main__":
    unittest.main(verbosity=1)
