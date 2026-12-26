"""What the travel app tells Robe: about where they are now (the weather), and the places of a day (what did I wear there)."""
import json, os, pathlib, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parent.parent
os.environ["DB_PATH"] = tempfile.mkdtemp() + "/robe.db"; sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "robe/app")]
import robe_kit as kit  # noqa: E402,F401
import server as W  # noqa: E402
class Places(unittest.TestCase):
    @classmethod
    def setUpClass(cls): W.init()
    def test_here_is_about_and_ends(self):
        with W.db() as c:
            W.set_settings(c, {"home": {"name": "Hometown", "country_iso": "US", "lat": 42.0, "lon": -88.0, "tz": "America/Chicago"}})
            W.set_away(c, {"here": {"lat": 40.7128, "lon": -74.006, "tz": "America/New_York"}}); t = W.there(c); self.assertEqual((t["lat"], t["lon"], t["name"], t["away"]), (40.7, -74.0, "Where you are", None))
            W.set_pref(c, "here", W.pref(c, "here") | {"until": 1}); self.assertEqual(W.there(c)["lat"], 42.0)
            for bad in ({"lat": 400, "lon": 1, "tz": "America/New_York"}, {"lat": 1, "lon": 1, "tz": "Mars"}, "x", None): W.set_away(c, {"here": bad}); self.assertIsNone(W.pref(c, "here"))
    def test_places_of_a_day(self):
        with W.db() as c:
            c.execute("INSERT INTO items (id, category, name) VALUES (900, 'top', 'shirt')"); c.execute("INSERT INTO wear_log (date, item_id) VALUES ('2026-03-05', 900)")
            W.set_stops(c, {"timeline": {"2026-03-05": ["Home", "Casa Um"], "2026-03-06": ["Elsewhere"], "x": ["no"]}, "places": {"2026-03-05": ["casa um", "Fado House", 5]}})
            self.assertEqual(W.stops_of(c), {"2026-03-05": ["casa um", "Fado House"]}); W.set_stops(c, {"timeline": {}, "places": {}}); self.assertEqual(W.stops_of(c), {"2026-03-05": ["Casa Um"]})
if __name__ == "__main__": unittest.main()
