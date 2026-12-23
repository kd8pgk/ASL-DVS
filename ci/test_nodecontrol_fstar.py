#!/usr/bin/env python3
import glob
import importlib.util
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = sorted(glob.glob(os.path.join(ROOT, "nodecontrol_pi02w_v*.py")))[-1]
spec = importlib.util.spec_from_file_location("nc_fstar", PATH)
nc = importlib.util.module_from_spec(spec)
sys.modules["nc_fstar"] = nc
spec.loader.exec_module(nc)

RAW = {"name": "FreeSTAR Everywhere", "type": "fstar", "host": "sip.example.net", "extension": "12345",
       "password": "s3cret", "voicemail_access": "*97"}


class FreeStar(unittest.TestCase):
    def test_a_network_saves_with_the_extension_as_login(self):
        net, err = nc._phone_validate_net(dict(RAW), None)
        self.assertIsNone(err)
        self.assertEqual((net["username"], net["auth_id"], net["caller_id"], net["dialing"], net["port"]),
                         ("12345", "12345", "12345", "ext", ""))
        self.assertTrue(net["register"])
        self.assertEqual(net["voicemail_access"], "")

    def test_there_is_no_default_server(self):
        net, err = nc._phone_validate_net(dict(RAW, host=""), None)
        self.assertIsNone(net)
        self.assertIn("server", err)

    def test_the_page_offers_it_after_amateurwire(self):
        with open(PATH, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("['awire','AmateurWire'],['fstar','FreeSTAR Everywhere']", text)


if __name__ == "__main__":
    unittest.main()
