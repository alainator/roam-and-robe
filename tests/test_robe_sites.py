"""A work day somewhere else (robe/app/day.py: elsewhere; server.py: sites): the weather there dresses them, the one at home is said. Made-up people and weather, no network."""
import datetime as dt, unittest
from unittest import mock
import robe_kit as P
from robe_kit import W, day
D = W.D


def week(f, rain=lambda h: 0, gust=8):   # the answer of ask_weather: f(hour) -> °F, rain(hour) -> %
    at = [(day(n), h, f"{day(n)}T{h:02d}:00") for n in range(7) for h in range(24)]
    return {"now": [f(9), f(9)], "hours": {k: [f(h), f(h)] for _, h, k in at}, "rain": {k: rain(h) for _, h, k in at}, "where": [53.8, -1.55],
            "days": [{"date": day(n), "high_f": max(map(f, range(24))), "low_f": min(map(f, range(24))), "rain_pct": max(map(rain, range(24))), "gust_mph": gust} for n in range(7)]}


HOME, FAR = week(lambda h: 50, lambda h: 90), week(lambda h: 40 if h < 9 else 66)   # it pours at home all day; there it's dry and gets mild


class Sites(P.Base):
    def setUp(self):
        super().setUp(); W._SITES.clear(); self.asked = []
        W._WX.update(at=P.time.time(), tried=0, v=HOME); self.far = FAR
        def ask(here, days=7):
            self.asked.append(here)
            if isinstance(self.far, Exception): raise self.far
            return self.far
        m = mock.patch.object(W, "ask_weather", ask); m.start(); self.addCleanup(m.stop)

    def go(self, d=0, name="York"): self.do(W.set_site, {"name": name, "lat": 53.96, "lon": -1.08, "date": day(d)}); return W.state()["work_sites"][day(d)]

    def test_the_weather_there_dresses_them(self):
        self.do(W.mark_onsite, day(0), True); a = W.today(); self.assertTrue(a["wet"])
        self.go(); b = W.today(); w = b["weather"]["week"][0]
        self.assertFalse(b["wet"]); self.assertEqual((w["at14_f"], w["at20_f"], w["rain_pct"], w["site"]["name"], w["base"]["name"]), (66, 50, 0, "York", "Leeds"))
        self.assertEqual((b["head"]["title"], len(b["picks"]) > 1), ("Clinic: York", True)); self.assertIn("Rain in Leeds before you leave and when you're back: keep an umbrella in reach.", b["head"]["line"])
        self.assertFalse(any("umbrella" in p["line"] for p in b["picks"])); self.assertIn("take the yellow parka along", b["note"])
        self.assertNotIn("site", b["weather"]["week"][1]); self.assertEqual(b["weather"]["place"], "Leeds, UK")

    def test_rain_there_and_dry_at_home(self):
        W._WX["v"], self.far = FAR, HOME; self.go(); t = W.today(); self.assertTrue(t["wet"]); self.assertIn("Leeds stays dry.", t["head"]["line"])
        self.assertTrue(all("umbrella" in p["line"] for p in t["picks"]))

    def test_the_picks_follow_a_change_and_another_day_keeps_its_own(self):
        n = self.go(); self.go(1); W.today(); kept = lambda: self.sql("SELECT COUNT(*) FROM daily_picks WHERE date=?", day(0))[0][0]
        self.assertEqual(kept(), 1); self.do(W.mark_onsite, day(0), True); self.assertEqual((kept(), W.state()["work_sites"][day(0)]), (1, n))   # (said once more: nothing changes)
        self.do(W.mark_onsite, day(0), True, None); self.assertEqual((kept(), day(0) in W.state()["work_sites"], day(1) in W.state()["work_sites"]), (0, False, True)); self.assertTrue(W.today()["wet"])
        self.do(W.mark_onsite, day(0), True, n); self.do(W.mark_onsite, day(0), False); self.assertNotIn(day(0), W.state()["work_sites"]); self.assertNotIn("York", W.today()["head"]["title"])

    def test_plans_after_work_and_a_day_ahead(self):
        self.go(0); self.sql("INSERT INTO day_plans VALUES (?, ?, ?)", day(0), "Dinner at Nico's", "nice"); t = W.today(); self.assertTrue(t["picks"] and "Clinic, then" in t["title"] and t["weather"]["week"][0]["site"])
        self.go(4); self.assertEqual(W.today(day=day(4))["head"]["title"], "Clinic: York")

    def test_no_forecast_there(self):
        self.far = OSError("down"); self.go(); t = W.today(); self.assertTrue(t["wet"] and t["picks"]); self.assertIn("no forecast for York right now, so this goes by the weather in Leeds", t["note"]); n = len(self.asked); W.today(); self.assertEqual(len(self.asked), n)

    def test_only_the_position_is_asked_and_once(self):
        self.go(name="Secret customer"); W.today(); W.today(); self.assertEqual(self.asked, [{"lat": 53.96, "lon": -1.08, "tz": "Europe/London"}])

    def test_the_list(self):
        a = self.go(); self.assertEqual(self.go(1), a); self.do(W.set_site, {"id": a, "removed": True}); s = W.state(); self.assertEqual((s["sites"][0]["removed"], s["work_sites"][day(0)]), (1, a)); self.go(2); self.assertEqual(W.state()["sites"][0]["removed"], 0)
        for bad in ({"name": "", "lat": 1, "lon": 1}, {"name": "x"}, {"name": "x", "lat": 91, "lon": 0}):
            with self.assertRaises(ValueError): self.do(W.set_site, bad)
        with self.assertRaises(W.Gone): self.do(W.mark_onsite, day(0), True, 999)
        self.do(W.set_settings, {"work": {"on": False}}); self.assertEqual(W.state()["work_sites"], {}); self.assertNotIn("site", W.today()["weather"]["week"][0])


class Words(unittest.TestCase):
    def test_without_hours_all_of_it_is_there(self):
        x = D.elsewhere({"date": "2026-12-24", "high_f": 50, "low_f": 40, "rain_pct": 90}, {"date": "2026-12-24", "high_f": 60, "low_f": 45, "rain_pct": 0}, "York", "Leeds"); self.assertEqual((x["high_f"], D.head(x)["line"]), (60, "York from 8 to 5: 45–60°, dry."))


