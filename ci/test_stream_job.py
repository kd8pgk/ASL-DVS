#!/usr/bin/env python3
import ast
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = os.path.join(ROOT, "shared", "confio.py")

with open(SHARED, encoding="utf-8") as fh:
    _text = fh.read()
ns = {}
for _n in ast.parse(_text).body:
    if isinstance(_n, ast.FunctionDef) and _n.name == "stream_job":
        exec(compile(ast.get_source_segment(_text, _n), SHARED, "exec"), ns)
stream_job = ns["stream_job"]


def go(code, **kw):
    lines, status = [], []
    rc = stream_job([sys.executable, "-u", "-c", code], lines.append, lambda t, p: status.append((t, p)), **kw)
    return rc, lines, status


class StreamJob(unittest.TestCase):
    def test_lines_and_apt_status_become_a_bar(self):
        rc, lines, status = go("import time\nprint('Get:1 x')\nprint('dlstatus:1:45.5:f')\ntime.sleep(1.5)")
        self.assertEqual((rc, lines), (0, ["Get:1 x"]))
        self.assertTrue(any("45%" in t and p == 45 for t, p in status), status)
        self.assertEqual(status[-1], ("", None))

    def test_silence_is_reported_as_a_stall(self):
        rc, _lines, status = go("import time\ntime.sleep(3.5)", stall=2)
        self.assertEqual(rc, 0)
        self.assertTrue(any("may have stalled" in t for t, _p in status), status)

    def test_the_exit_code_and_a_last_line_without_a_newline_are_kept(self):
        rc, lines, _status = go("import sys\nsys.stdout.write('half')\nsys.exit(3)")
        self.assertEqual((rc, lines), (3, ["half"]))

    def test_the_time_limit_stops_the_whole_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            mark = os.path.join(tmp, "late")
            child = f"import time; time.sleep(4); open({mark!r}, 'w')"
            code = ("import subprocess, sys, time\n"
                    f"subprocess.Popen([sys.executable, '-c', {child!r}])\n"
                    "time.sleep(30)")
            rc, lines, _status = go(code, timeout=1)
            self.assertEqual(rc, 124)
            self.assertIn("timed out", lines[-1])
            import time
            time.sleep(4.5)
            self.assertFalse(os.path.exists(mark))

    def test_a_missing_program(self):
        lines = []
        self.assertEqual(stream_job(["/no/such/program"], lines.append, lambda t, p: None), 127)
        self.assertIn("could not run", lines[0])


if __name__ == "__main__":
    unittest.main()
