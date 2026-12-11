#!/usr/bin/env python3
import ast
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "shared" / "confio.py").read_text()
NS = {}
for node in ast.parse(SRC).body:
    if isinstance(node, ast.FunctionDef) and node.name in ("atomic_write", "tool_announce", "tool_ports"):
        exec(compile(ast.Module([node], []), "confio", "exec"), NS)
announce, ports = NS["tool_announce"], NS["tool_ports"]


class ToolPorts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "run", "tools")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, data):
        os.makedirs(self.dir, exist_ok=True)
        with open(os.path.join(self.dir, name), "w") as fh:
            fh.write(data if isinstance(data, str) else json.dumps(data))

    def test_announce_then_read(self):
        self.assertTrue(announce("sysmon", 9443, "https", "6.13.105-pi02w", self.dir))
        self.assertEqual(ports(self.dir), {"sysmon": {"port": 9443, "scheme": "https", "version": "6.13.105-pi02w"}})
        st = os.stat(os.path.join(self.dir, "sysmon.json"))
        self.assertEqual(stat.S_IMODE(st.st_mode), 0o644)
        self.assertEqual(stat.S_IMODE(os.stat(self.dir).st_mode) & 0o022, 0)

    def test_scheme_is_http_unless_https(self):
        announce("wifimon", 8991, "plain", "5", self.dir)
        self.assertEqual(ports(self.dir)["wifimon"]["scheme"], "http")

    def test_no_folder_gives_empty(self):
        self.assertEqual(ports(self.dir), {})

    def test_announce_fails_quietly(self):
        blocker = os.path.join(self.tmp.name, "file")
        open(blocker, "w").close()
        self.assertFalse(announce("x", 1, "http", "1", os.path.join(blocker, "tools")))
        self.assertFalse(announce("x", "nope", "http", "1", self.dir))

    def test_dead_process_is_ignored(self):
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        self.write("nodemon.json", {"tool": "nodemon", "port": 7777, "scheme": "https", "pid": p.pid})
        self.assertEqual(ports(self.dir), {})

    def test_bad_entries_are_skipped(self):
        me = os.getpid()
        self.write("good.json", {"tool": "good", "port": 1234, "scheme": "http", "pid": me})
        self.write("other.json", {"tool": "notme", "port": 1, "scheme": "http", "pid": me})
        self.write("big.json", {"tool": "big", "port": 70000, "scheme": "http", "pid": me})
        self.write("str.json", {"tool": "str", "port": "80", "scheme": "http", "pid": me})
        self.write("sch.json", {"tool": "sch", "port": 80, "scheme": "ftp", "pid": me})
        self.write("Bad-Name.json", {"tool": "Bad-Name", "port": 80, "scheme": "http", "pid": me})
        self.write("junk.json", "{not json")
        self.write("note.txt", "x")
        os.symlink(os.path.join(self.dir, "good.json"), os.path.join(self.dir, "link.json"))
        self.assertEqual(list(ports(self.dir)), ["good"])


if __name__ == "__main__":
    unittest.main()
