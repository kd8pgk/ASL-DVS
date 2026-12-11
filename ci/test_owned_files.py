#!/usr/bin/env python3
import ast
import json
import multiprocessing
import os
import pathlib
import stat
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "shared" / "confio.py").read_text()
NS = {}
for node in ast.parse(SRC).body:
    if isinstance(node, ast.FunctionDef) and node.name in ("atomic_write", "owned_record"):
        exec(compile(ast.Module([node], []), "confio", "exec"), NS)
record = NS["owned_record"]


def _worker(args):
    name, pats, path = args
    return record(name, pats, path)


class OwnedFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.list = os.path.join(self.tmp.name, "lib", "owned_files.json")

    def tearDown(self):
        self.tmp.cleanup()

    def load(self):
        with open(self.list) as fh:
            return json.load(fh)

    def test_records_existing_files_only(self):
        d = tempfile.mkdtemp(dir="/etc") if os.access("/etc", os.W_OK) else None
        if d is None:
            self.skipTest("needs a writable /etc")
        try:
            a = os.path.join(d, "90-x-a.conf")
            open(a, "w").close()
            self.assertTrue(record("wifimon", [d + "/90-x-*.conf", d + "/missing.conf"], self.list))
            doc = self.load()
            self.assertEqual(doc["v"], 1)
            self.assertEqual(doc["tools"]["wifimon"]["files"], [a])
            self.assertEqual(sorted(doc["tools"]["wifimon"]["patterns"]), sorted([d + "/90-x-*.conf", d + "/missing.conf"]))
            self.assertEqual(stat.S_IMODE(os.stat(self.list).st_mode), 0o644)
            os.unlink(a)
            record("wifimon", [d + "/90-x-*.conf"], self.list)
            self.assertEqual(self.load()["tools"]["wifimon"]["files"], [])
        finally:
            os.rmdir(d)

    def test_only_etc_patterns(self):
        record("x", ["/tmp/*", "/etc/../tmp/a", "relative", 5, "/etc/nothing-here-*.conf"], self.list)
        self.assertEqual(self.load()["tools"]["x"]["patterns"], ["/etc/nothing-here-*.conf"])

    def test_tools_kept_apart_and_damaged_file_replaced(self):
        os.makedirs(os.path.dirname(self.list))
        with open(self.list, "w") as fh:
            fh.write("{broken")
        record("a", ["/etc/a-none"], self.list)
        record("b", ["/etc/b-none"], self.list)
        record("a", ["/etc/a2-none"], self.list)
        tools = self.load()["tools"]
        self.assertEqual(tools["a"]["patterns"], ["/etc/a2-none"])
        self.assertEqual(tools["b"]["patterns"], ["/etc/b-none"])

    def test_many_at_once(self):
        jobs = [("t%d" % i, ["/etc/t%d-none" % i], self.list) for i in range(8)]
        with multiprocessing.Pool(8) as pool:
            self.assertTrue(all(pool.map(_worker, jobs)))
        self.assertEqual(sorted(self.load()["tools"]), sorted("t%d" % i for i in range(8)))

    def test_unwritable_place(self):
        blocker = os.path.join(self.tmp.name, "f")
        open(blocker, "w").close()
        self.assertFalse(record("x", [], os.path.join(blocker, "owned.json")))


if __name__ == "__main__":
    unittest.main()
