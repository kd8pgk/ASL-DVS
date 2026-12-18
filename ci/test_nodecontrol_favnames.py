import glob
import importlib.util
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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


HOSTS = """# P25Hosts.txt
# Last Update: 2026-12-01

# 10100 World Wide
10100\tp25.world.example\t41000

# Parrot
10\t127.0.0.1\t42011

31665\tnoname.example\t41000
"""


class FavNames:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = {k: getattr(self.nc, k) for k in ("_load_tg_hosts", "_add_favorite", "_TGIF_TG_PATHS",
                                                         "get_state", "action_save_dmr_server_tgs", "_seed_dmr_tgs")}
        self.added = []
        self.nc._add_favorite = lambda field, entry, *a, **k: (self.added.append(entry), (True, "ok"))[1]

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(self.nc, k, v)
        self.tmp.cleanup()

    def test_hosts_file_comments_give_names(self):
        part = self.nc._parse_tg_hosts(HOSTS.splitlines(True))
        self.assertEqual(part["names"], {"10100": "World Wide", "10": "Parrot"})
        self.assertEqual(part["updated"], "2026-12-01")
        self.assertEqual([r[0] for r in part["rows"]], ["10100", "10", "31665"])

    def test_p25_favorite_saves_the_name(self):
        part = self.nc._parse_tg_hosts(HOSTS.splitlines(True))
        self.nc._load_tg_hosts = lambda mode: {"found": True, "reflectors": part["rows"], "names": part["names"]}
        self.nc.action_save_tg_favorite("P25", "10100")
        self.nc.action_save_tg_favorite("P25", "31665")
        self.assertEqual([e[1] for e in self.added], ["10100 World Wide", "31665 noname.example"])

    def test_tgif_favorite_saves_the_name(self):
        path = os.path.join(self.tmp.name, "TGList_TGIF.txt")
        with open(path, "w") as f:
            f.write("# TGIF\n31665;0;TGIF The Guild;Chat\n9990,Parrot\n")
        self.nc._TGIF_TG_PATHS = (path,)
        self.assertEqual(self.nc._tgif_tg_name("31665"), "TGIF The Guild")
        self.assertEqual(self.nc._tgif_tg_name("9990"), "Parrot")
        self.assertEqual(self.nc._tgif_tg_name("1"), "")
        saved = []
        srv = {"name": "TGIF", "address": "tgif.network:62031", "password": "x"}
        self.nc.get_state = lambda: type("S", (), {"dmr_servers": [srv], "dmr_server_tgs": {},
                                                   "active_dmr_server": "TGIF"})()
        self.nc.action_save_dmr_server_tgs = lambda tgs: (saved.append(tgs), (True, ""))[1]
        self.nc._seed_dmr_tgs = lambda: None
        ok, msg = self.nc.action_save_dmr_favorite("TGIF", "31665")
        self.assertTrue(ok, msg)
        self.assertIn("31665 TGIF The Guild", msg)


class FullBuild(FavNames, unittest.TestCase):
    nc = load("nc_favnames_full", newest("nodecontrol_v[0-9]*.py"))


class Pi02wBuild(FavNames, unittest.TestCase):
    nc = load("nc_favnames_pi02w", newest("nodecontrol_pi02w_v[0-9]*.py"))


if __name__ == "__main__":
    unittest.main()
