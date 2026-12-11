import ast
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = os.path.join(ROOT, "shared", "confio.py")

with open(SHARED, encoding="utf-8") as fh:
    _text = fh.read()
ns = {}
for _n in ast.parse(_text).body:
    if isinstance(_n, ast.FunctionDef) and _n.name in ("move_dir", "move_file"):
        exec(compile(ast.get_source_segment(_text, _n), SHARED, "exec"), ns)
move_dir = ns["move_dir"]
move_file = ns["move_file"]


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


def read(path):
    with open(path) as fh:
        return fh.read()


class MoveDir(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = os.path.join(self.tmp, "etc", "sysmon")
        self.new = os.path.join(self.tmp, "etc", "asl_dvs", "sysmon")

    def test_moves_and_links(self):
        write(os.path.join(self.old, "sysmon.conf"), "a")
        os.chmod(self.old, 0o700)
        self.assertEqual(move_dir(self.old, self.new), self.new)
        self.assertTrue(os.path.islink(self.old))
        self.assertFalse(os.path.islink(self.new))
        self.assertEqual(read(os.path.join(self.new, "sysmon.conf")), "a")
        self.assertEqual(read(os.path.join(self.old, "sysmon.conf")), "a")
        self.assertEqual(os.stat(self.new).st_mode & 0o777, 0o700)

    def test_second_run_changes_nothing(self):
        write(os.path.join(self.old, "x"), "a")
        move_dir(self.old, self.new)
        self.assertEqual(move_dir(self.old, self.new), self.new)
        self.assertEqual(os.readlink(self.old), self.new)

    def test_write_through_old_path_lands_in_new(self):
        write(os.path.join(self.old, "x"), "a")
        move_dir(self.old, self.new)
        write(os.path.join(self.old, "y"), "b")
        self.assertEqual(read(os.path.join(self.new, "y")), "b")

    def test_fresh_install_makes_new_and_link(self):
        self.assertEqual(move_dir(self.old, self.new, 0o700), self.new)
        self.assertTrue(os.path.isdir(self.new))
        self.assertEqual(os.stat(self.new).st_mode & 0o777, 0o700)
        self.assertEqual(os.readlink(self.old), self.new)

    def test_new_exists_old_missing_gets_link(self):
        os.makedirs(self.new)
        self.assertEqual(move_dir(self.old, self.new), self.new)
        self.assertEqual(os.readlink(self.old), self.new)

    def test_both_real_keeps_both(self):
        write(os.path.join(self.old, "x"), "old")
        write(os.path.join(self.new, "x"), "new")
        self.assertEqual(move_dir(self.old, self.new), self.new)
        self.assertFalse(os.path.islink(self.old))
        self.assertEqual(read(os.path.join(self.old, "x")), "old")

    def test_rename_fails_links_new_to_old(self):
        write(os.path.join(self.old, "x"), "a")
        real = os.rename

        def boom(a, b):
            raise OSError(18, "cross-device")
        os.rename = boom
        try:
            self.assertEqual(move_dir(self.old, self.new), self.new)
        finally:
            os.rename = real
        self.assertEqual(os.readlink(self.new), self.old)
        self.assertEqual(read(os.path.join(self.new, "x")), "a")
        self.assertEqual(move_dir(self.old, self.new), self.new)
        self.assertFalse(os.path.islink(self.old))


class MoveFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = os.path.join(self.tmp, "etc", "asl_dvs", "a.json")
        self.new = os.path.join(self.tmp, "var", "lib", "asl_dvs", "t", "a.json")

    def test_moves(self):
        write(self.old, "1")
        self.assertEqual(move_file(self.old, self.new), self.new)
        self.assertFalse(os.path.lexists(self.old))
        self.assertEqual(read(self.new), "1")

    def test_missing_is_fine(self):
        self.assertEqual(move_file(self.old, self.new), self.new)
        self.assertFalse(os.path.lexists(self.new))

    def test_link_for_other_readers(self):
        write(self.old, "1")
        move_file(self.old, self.new, link=True)
        self.assertEqual(os.readlink(self.old), self.new)
        self.assertEqual(read(self.old), "1")
        self.assertEqual(move_file(self.old, self.new, link=True), self.new)

    def test_file_written_by_older_version_wins(self):
        write(self.old, "1")
        move_file(self.old, self.new)
        write(self.old, "2")
        move_file(self.old, self.new)
        self.assertEqual(read(self.new), "2")
        self.assertFalse(os.path.lexists(self.old))

    def test_link_replaced_by_older_version_is_taken_back(self):
        write(self.old, "1")
        move_file(self.old, self.new, link=True)
        os.remove(self.old)
        write(self.old, "2")
        move_file(self.old, self.new, link=True)
        self.assertEqual(read(self.new), "2")
        self.assertTrue(os.path.islink(self.old))

    def test_cross_device_copies(self):
        write(self.old, "1")
        real = os.replace
        calls = []

        def once(a, b):
            if not calls:
                calls.append(1)
                raise OSError(18, "cross-device")
            return real(a, b)
        os.replace = once
        try:
            self.assertEqual(move_file(self.old, self.new), self.new)
        finally:
            os.replace = real
        self.assertEqual(read(self.new), "1")
        self.assertFalse(os.path.lexists(self.old))


if __name__ == "__main__":
    unittest.main()
