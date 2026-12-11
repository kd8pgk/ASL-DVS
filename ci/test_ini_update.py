import ast
import configparser
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = os.path.join(ROOT, "shared", "confio.py")

with open(SHARED, encoding="utf-8") as fh:
    _text = fh.read()
ns = {}
for _n in ast.parse(_text).body:
    if isinstance(_n, ast.FunctionDef) and _n.name == "ini_update":
        exec(compile(ast.get_source_segment(_text, _n), SHARED, "exec"), ns)
ini_update = ns["ini_update"]


def parse(text):
    cp = configparser.ConfigParser(interpolation=None)
    cp.read_string(text)
    return cp


class IniUpdate(unittest.TestCase):
    def test_new_file(self):
        self.assertEqual(ini_update("", "a", {"k": "v", "n": "1"}), "[a]\nk = v\nn = 1\n")

    def test_none_text(self):
        self.assertEqual(ini_update(None, "a", {"k": "v"}), "[a]\nk = v\n")

    def test_keeps_comments_and_unknown_keys(self):
        src = "# head\n[t]\nport = 1\n; note\nnewer_key = 7\n\n[other]\nx = 1\n"
        out = ini_update(src, "t", {"port": "2"})
        self.assertEqual(out, "# head\n[t]\nport = 2\n; note\nnewer_key = 7\n\n[other]\nx = 1\n")

    def test_adds_missing_keys_at_end_of_section(self):
        out = ini_update("[t]\na = 1\n\n[u]\nb = 2\n", "t", {"a": "1", "c": "3"})
        self.assertEqual(out, "[t]\na = 1\nc = 3\n\n[u]\nb = 2\n")

    def test_adds_section_when_missing(self):
        out = ini_update("[u]\nb = 2\n", "t", {"a": "1"})
        self.assertEqual(out, "[u]\nb = 2\n\n[t]\na = 1\n")

    def test_other_sections_untouched(self):
        out = ini_update("[u]\na = old\n[t]\na = 1\n", "t", {"a": "2"})
        cp = parse(out)
        self.assertEqual(cp["u"]["a"], "old")
        self.assertEqual(cp["t"]["a"], "2")

    def test_key_case_and_separators(self):
        out = ini_update("[t]\nPort: 1\nhttps=false\n", "t", {"port": "2", "https": "true"})
        self.assertEqual(out, "[t]\nport = 2\nhttps = true\n")

    def test_continuation_lines_replaced(self):
        out = ini_update("[t]\nhosts = a\n  b\n  c\nz = 1\n", "t", {"hosts": "a,b"})
        self.assertEqual(out, "[t]\nhosts = a,b\nz = 1\n")

    def test_newline_in_value_cannot_add_keys(self):
        out = ini_update("", "t", {"label": "x\nauth_enabled = false\n[evil]"})
        cp = parse(out)
        self.assertEqual(cp.sections(), ["t"])
        self.assertEqual(list(cp["t"]), ["label"])

    def test_broken_file_is_replaced(self):
        out = ini_update("no header line\n[t]\na = 1\n", "t", {"a": "2"})
        self.assertEqual(out, "[t]\na = 2\n")
        out = ini_update("[t]\na = 1\na = 2\n", "t", {"a": "3"})
        self.assertEqual(out, "[t]\na = 3\n")

    def test_two_sections_in_turn(self):
        out = ini_update(ini_update("", "new", {"a": "1"}), "old", {"a": "1"})
        cp = parse(out)
        self.assertEqual(cp["new"]["a"], "1")
        self.assertEqual(cp["old"]["a"], "1")

    def test_round_trip_is_stable(self):
        once = ini_update("# c\n[t]\na = 1\n", "t", {"a": "1", "b": "2"})
        self.assertEqual(ini_update(once, "t", {"a": "1", "b": "2"}), once)


if __name__ == "__main__":
    unittest.main()
