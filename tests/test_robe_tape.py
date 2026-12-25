"""Their Bluetooth tape measure: the page's part for it, against a pretend tape (tape_test.js)."""
import os
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "no node")
class Tape(unittest.TestCase):
    def test_the_part_that_listens_to_it(self):
        r = subprocess.run(["node", os.path.join(os.path.dirname(os.path.abspath(__file__)), "tape_test.js")], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
