#!/usr/bin/env python3
import ast
import gzip
import os
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = os.path.join(ROOT, "shared", "confio.py")

with open(SHARED, encoding="utf-8") as fh:
    _text = fh.read()
ns = {}
for _n in ast.parse(_text).body:
    if isinstance(_n, ast.FunctionDef) and _n.name == "log_collect":
        exec(compile(ast.get_source_segment(_text, _n), SHARED, "exec"), ns)
log_collect = ns["log_collect"]


class FakeProc:
    def __init__(self, data):
        import io
        self.stdout = io.BytesIO(data)

    def kill(self):
        pass

    def wait(self):
        return 0


class LogCollect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, data, gz=False):
        path = os.path.join(self.dir, name)
        if gz:
            with gzip.open(path, "wb") as fh:
                fh.write(data)
        else:
            with open(path, "wb") as fh:
                fh.write(data)
        return path

    def test_name_and_header(self):
        with mock.patch("socket.gethostname", return_value="node1"):
            name, data = log_collect("nodetalker", "Node Talker 1.2.3", [("text", "a\nb\n", "in memory")])
        self.assertRegex(name, r"^nodetalker-node1-\d{8}-\d{4}\.log$")
        first = data.decode().splitlines()[0]
        self.assertTrue(first.startswith("== Node Talker 1.2.3 · node1 · whole log · saved "))
        self.assertIn("== in memory ==\na\nb\n", data.decode())

    def test_rotations_oldest_first(self):
        base = self.write("x.log", b"newest\n")
        self.write("x.log.1", b"middle\n")
        self.write("x.log.2.gz", b"oldest\n", gz=True)
        self.write("x.log.bak", b"ignored\n")
        _, data = log_collect("t", "T", [("file", base, "file")])
        text = data.decode()
        self.assertLess(text.index("oldest"), text.index("middle"))
        self.assertLess(text.index("middle"), text.index("newest"))
        self.assertNotIn("ignored", text)

    def test_missing_file_and_empty(self):
        _, data = log_collect("t", "T", [("file", os.path.join(self.dir, "none.log"), "file"), ("text", "", "mem")])
        self.assertIn(b"(the log is empty)", data)

    def test_journal(self):
        with mock.patch("subprocess.Popen", return_value=FakeProc(b"2026-12-15T10:00:00 one\n")) as p:
            _, data = log_collect("t", "T", [("journal", "nodetalker.service", "service")])
        self.assertEqual(p.call_args[0][0][:3], ["journalctl", "-u", "nodetalker.service"])
        self.assertIn(b"== service: journal nodetalker.service (local time) ==\n2026-12-15T10:00:00 one\n", data)

    def test_journal_with_arguments(self):
        with mock.patch("subprocess.Popen", return_value=FakeProc(b"kern\n")) as p:
            _, data = log_collect("t", "T", [("journal", ("-k",), "kernel")])
        self.assertEqual(p.call_args[0][0][:2], ["journalctl", "-k"])
        self.assertIn(b"== kernel: journal -k (local time) ==\nkern\n", data)

    def test_journal_missing_or_empty(self):
        with mock.patch("subprocess.Popen", side_effect=FileNotFoundError):
            _, data = log_collect("t", "T", [("journal", "u", "s"), ("text", "kept\n", "mem")])
        self.assertIn(b"kept", data)
        with mock.patch("subprocess.Popen", return_value=FakeProc(b"-- No entries --\n")):
            _, data = log_collect("t", "T", [("journal", "u", "s")])
        self.assertIn(b"(the log is empty)", data)

    def test_fallback_only_when_nothing_else(self):
        with mock.patch("subprocess.Popen", return_value=FakeProc(b"from journal\n")):
            _, data = log_collect("t", "T", [("journal", "u", "s"), ("fallback", "from memory\n", "mem")])
        self.assertIn(b"from journal", data)
        self.assertNotIn(b"from memory", data)
        with mock.patch("subprocess.Popen", side_effect=FileNotFoundError):
            _, data = log_collect("t", "T", [("journal", "u", "s"), ("fallback", "from memory\n", "mem")])
        self.assertIn(b"== mem ==\nfrom memory\n", data)

    def test_cap_keeps_newest(self):
        lines = b"".join(b"line %06d\n" % i for i in range(20000))
        base = self.write("big.log", lines)
        _, data = log_collect("t", "T", [("file", base, "file")], cap=50000)
        text = data.decode()
        self.assertIn("cut to the newest", text)
        self.assertIn("line 019999", text)
        self.assertNotIn("line 000001\n", text)
        body = text.split("\n\n", 1)[1]
        self.assertLessEqual(len(body.encode()), 50000)
        self.assertTrue(body.startswith("line "))


if __name__ == "__main__":
    unittest.main()
