"""The way over between the two apps: only with a name and an address, and the same in both."""
import os, sys, unittest
from pathlib import Path
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "roam/app"))
import gate

class Partner(unittest.TestCase):
    def said(self, **env):
        with mock.patch.dict(os.environ, env):
            for k in ("PARTNER_NAME", "PARTNER_URL"):
                if k not in env: os.environ.pop(k, None)
            return gate.partner()
    def test_only_when_it_is_there(self):
        self.assertIsNone(self.said()); self.assertIsNone(self.said(PARTNER_NAME="Robe")); self.assertIsNone(self.said(PARTNER_NAME="Robe", PARTNER_URL="")); self.assertIsNone(self.said(PARTNER_URL="https://robe.example"))
        self.assertEqual(self.said(PARTNER_NAME=" Robe ", PARTNER_URL="http://192.168.1.10:8081"), {"name": "Robe", "url": "http://192.168.1.10:8081"})
    def test_nothing_but_a_web_address(self):
        for u in ("javascript:alert(1)", 'https://a.example/" onclick="x', "robe.example", "https://a b"): self.assertIsNone(self.said(PARTNER_NAME="Robe", PARTNER_URL=u), u)
    def test_both_have_the_same(self):
        self.assertEqual((ROOT / "roam/app/gate.py").read_bytes(), (ROOT / "robe/app/gate.py").read_bytes())
class Name(unittest.TestCase):
    def test_the_script_never_compares_with_the_placeholder(self):
        """The server fills in every %APP%, so a comparison with it is true for any name."""
        s = (ROOT / "roam/app/www/index.html").read_text(); self.assertNotIn("%APP%", s[s.index("<script"):])
if __name__ == "__main__": unittest.main()
