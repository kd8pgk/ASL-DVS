import ast
import multiprocessing
import os
import ssl
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = os.path.join(ROOT, "shared", "confio.py")

with open(SHARED, encoding="utf-8") as fh:
    _text = fh.read()
ns = {}
for _n in ast.parse(_text).body:
    if isinstance(_n, ast.FunctionDef) and _n.name.startswith("tls_"):
        exec(compile(ast.get_source_segment(_text, _n), SHARED, "exec"), ns)
tls_node_dir = ns["tls_node_dir"]


def make_pair(folder, cn):
    os.makedirs(folder, exist_ok=True)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                    "-nodes", "-keyout", os.path.join(folder, "key.pem"), "-out", os.path.join(folder, "cert.pem"),
                    "-days", "2", "-subj", "/CN=%s" % cn], check=True, capture_output=True)


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


def pair_ok(folder):
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(os.path.join(folder, "cert.pem"),
                                                           os.path.join(folder, "key.pem"))
    return True


def worker(args):
    node, sources = args
    return tls_node_dir(node, sources, "node")


class NodeCert(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.node = os.path.join(self.tmp, "tls", "node")
        self.talker = os.path.join(self.tmp, "nodetalker_tls")
        self.own = os.path.join(self.tmp, "sysmon_tls")

    def test_adopts_first_source(self):
        make_pair(self.talker, "talker")
        make_pair(self.own, "own")
        self.assertEqual(tls_node_dir(self.node, (self.talker, self.own), "node"), self.node)
        self.assertEqual(read(os.path.join(self.node, "cert.pem")), read(os.path.join(self.talker, "cert.pem")))
        self.assertEqual(read(os.path.join(self.node, "key.pem")), read(os.path.join(self.talker, "key.pem")))
        self.assertEqual(os.stat(os.path.join(self.node, "key.pem")).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.node).st_mode & 0o777, 0o700)
        self.assertTrue(pair_ok(self.node))

    def test_skips_missing_and_broken_sources(self):
        os.makedirs(self.talker)
        with open(os.path.join(self.talker, "cert.pem"), "w") as fh:
            fh.write("not a cert")
        with open(os.path.join(self.talker, "key.pem"), "w") as fh:
            fh.write("not a key")
        make_pair(self.own, "own")
        tls_node_dir(self.node, (os.path.join(self.tmp, "none"), self.talker, self.own), "node")
        self.assertEqual(read(os.path.join(self.node, "cert.pem")), read(os.path.join(self.own, "cert.pem")))

    def test_mismatched_pair_is_skipped(self):
        make_pair(self.talker, "a")
        make_pair(self.own, "b")
        with open(os.path.join(self.talker, "key.pem"), "wb") as fh:
            fh.write(read(os.path.join(self.own, "key.pem")))
        tls_node_dir(self.node, (self.talker, self.own), "node")
        self.assertEqual(read(os.path.join(self.node, "cert.pem")), read(os.path.join(self.own, "cert.pem")))

    def test_makes_one_when_no_source(self):
        self.assertEqual(tls_node_dir(self.node, (self.talker,), "node"), self.node)
        self.assertTrue(pair_ok(self.node))

    def test_existing_is_kept(self):
        make_pair(self.node, "kept")
        before = read(os.path.join(self.node, "cert.pem"))
        make_pair(self.talker, "talker")
        tls_node_dir(self.node, (self.talker,), "node")
        self.assertEqual(read(os.path.join(self.node, "cert.pem")), before)

    def test_many_at_once_give_one_matching_pair(self):
        with multiprocessing.Pool(6) as pool:
            got = pool.map(worker, [(self.node, ())] * 6)
        self.assertEqual(set(got), {self.node})
        self.assertTrue(pair_ok(self.node))
        self.assertEqual([n for n in os.listdir(self.node) if n not in ("cert.pem", "key.pem")], [])

    def test_unwritable_place_returns_none(self):
        blocker = os.path.join(self.tmp, "file")
        with open(blocker, "w") as fh:
            fh.write("x")
        self.assertIsNone(tls_node_dir(os.path.join(blocker, "tls", "node"), (), "node"))


if __name__ == "__main__":
    unittest.main()
