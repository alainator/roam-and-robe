"""Roam tells Robe about where they are and which places a day had: names, and for the weather only a rough spot. Made-up places."""
import json, os, pathlib, sqlite3, sys, tempfile, time, unittest
import test_roam_kit as kit  # noqa: F401
ROOT = pathlib.Path(__file__).resolve().parent.parent
os.environ["DB_PATH"] = tempfile.mkdtemp() + "/roam.db"; sys.path[:0] = [str(ROOT / "roam/app")]
import timeline as L  # noqa: E402
HOME = {"lat": 42.0, "lon": -88.0, "tz": "America/Chicago"}
class Roam(unittest.TestCase):
    def setUp(self): self.c = sqlite3.connect(":memory:"); L.tables(self.c); self.now = time.time()
    def at(self, la, lo, ago, still=0): L.add(self.c, [[int(self.now - ago), la, lo, 10, still, "America/Chicago"]], self.now)
    def test_only_away_from_home_and_only_about(self):
        self.assertIsNone(L.rough(self.c, HOME, self.now)); self.at(42.05, -88.02, 600); self.assertIsNone(L.rough(self.c, HOME, self.now))
        self.at(43.0389, -87.9065, 300); h = L.rough(self.c, HOME, self.now); self.assertEqual((h["lat"], h["lon"]), (43.0, -87.9)); self.assertIsNone(L.rough(self.c, None, self.now))
    def test_an_old_place_doesnt_count(self):
        self.at(43.0389, -87.9065, 3 * 3600); self.assertIsNone(L.rough(self.c, HOME, self.now)); self.at(43.0389, -87.9065, 3 * 3600 - 9, 1); self.assertTrue(L.rough(self.c, HOME, self.now))
    def test_names_only(self):
        d = int(self.now) // 86400 * 86400 - 86400 + 20 * 3600; L.add(self.c, [[d + i * 30, 42.5, -88.5, 10, int(i == 60), "America/Chicago"] for i in range(61)], self.now)
        self.assertEqual(list(L.stops(self.c, [], self.now).values()), [[]] if len(L.days(self.c)) == 1 else [[], []]); L.name(self.c, {"lat": 42.5, "lon": -88.5, "name": "Casa Um"}); self.assertIn(["Casa Um"], L.stops(self.c, [], self.now).values()); self.assertNotIn("42.5", json.dumps(L.stops(self.c, [], self.now)))
if __name__ == "__main__": unittest.main()
