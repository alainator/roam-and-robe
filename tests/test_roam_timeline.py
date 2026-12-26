"""The timeline (timeline.py): points from the phone become stays and ways. A made-up day in a made-up town."""
import datetime as dt, os, pathlib, sqlite3, sys, tempfile, unittest
import test_roam_kit as kit  # noqa: F401
ROOT = pathlib.Path(__file__).resolve().parent.parent
os.environ["DB_PATH"] = tempfile.mkdtemp() + "/roam.db"; sys.path[:0] = [str(ROOT / "roam/app")]
import timeline as L, server as T  # noqa: E402
Z = "Asia/Tokyo"; at = lambda h, m=0, d=5: int(dt.datetime(2026, 3, d, h, m, tzinfo=L.zone(Z)).timestamp())
HOTEL, CAFE = (35.0, 135.0), (35.01, 135.01)
def spot(p, a, b, last=True): return [[t, p[0] + (t // 30 % 3) * 1e-5, p[1], 15, int(last and t + 30 > b), Z] for t in range(a, b + 1, 30)]
def way(a, b, t0, n=20): return [[t0 + i * 30, a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n, 12, 0, Z] for i in range(1, n)]
DAY = spot(HOTEL, at(23, 0, 4), at(23, 8, 4)) + way(HOTEL, CAFE, at(9)) + spot(CAFE, at(9, 10), at(9, 18)) + way(CAFE, HOTEL, at(11)) + spot(HOTEL, at(11, 10), at(11, 18))
class Timeline(unittest.TestCase):
    def setUp(self): self.c = sqlite3.connect(":memory:"); L.tables(self.c); self.n = L.add(self.c, DAY, at(12))
    def test_a_day(self):
        d = L.day(self.c, "2026-03-05", [{"name": "Café Um", "lat": 35.01, "lon": 135.0101}], at(12)); s = d["stays"]
        self.assertEqual([(x["name"], x["from"], x["to"]) for x in s], [("", "00:00", s[0]["to"]), ("Café Um", s[1]["from"], s[1]["to"]), ("", s[2]["from"], "12:00")])
        self.assertTrue(s[0]["to"][:2] == "09" and s[1]["to"].startswith("11:0") and s[2]["now"]); self.assertTrue(2.2 < d["km"] < 3.0, d["km"]); self.assertGreater(len(d["line"]), 10)
        self.assertEqual(L.days(self.c), ["2026-03-05", "2026-03-04"])
    def test_their_own_name(self):
        L.name(self.c, {"lat": 35.0, "lon": 135.0, "name": " Our  hotel "}); s = L.day(self.c, "2026-03-05", [], at(12))["stays"]; self.assertEqual([x["name"] for x in s], ["Our hotel", "", "Our hotel"])
        L.name(self.c, {"lat": 35.0, "lon": 135.0, "name": ""}); self.assertEqual(L.day(self.c, "2026-03-05", [], at(12))["stays"][0]["name"], "")
    def test_a_jump_is_no_end(self):
        c = sqlite3.connect(":memory:"); L.tables(c); p = spot(HOTEL, at(9), at(10)); p[50][1] += .02; L.add(c, p, at(12)); self.assertEqual(len(L.day(c, "2026-03-05", [], at(12))["stays"]), 1)
    def test_what_is_refused_and_forgotten(self):
        self.assertEqual(L.add(self.c, [[1, 2, 3, 4, 0], ["x"], [at(9), 95, 0, 1, 0], [at(9), float("nan"), 0, 1, 0], "x"], at(12)), 0); self.assertEqual(L.add(self.c, DAY, at(12)), self.n)
        with self.assertRaises(ValueError): L.add(self.c, {"a": 1}, 0)
        L.forget(self.c, "2026-03-05"); self.assertEqual(L.days(self.c), ["2026-03-04"]); L.forget(self.c, None); self.assertEqual(L.days(self.c), [])
        self.assertEqual(L.day(self.c, "2026-03-05", [], at(12))["stays"], [])
    def test_the_app_has_it(self): T.init(); self.assertFalse(T.state()["timeline"]); self.assertEqual(T.known_places(), [])
if __name__ == "__main__": unittest.main()
