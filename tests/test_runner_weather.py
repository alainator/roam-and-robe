"""The weather for a trip: the right place, and no crash on what the weather service doesn't know (runner/weather.py)."""
import datetime as dt, os, sys, unittest, urllib.error
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "runner"))
import weather as W  # noqa: E402

TODAY = dt.date.today()
day = lambda n: (TODAY + dt.timedelta(days=n)).isoformat()
place = lambda name, code, country, admin="", people=None, kind="PPL": {"name": name, "country_code": code, "country": country, "admin1": admin, "population": people, "feature_code": kind, "latitude": len(name), "longitude": 1}
MAP = {  # as Open-Meteo answered on 2026-12-22
    "cordoba": [place("Córdoba", "AR", "Argentina", "Cordoba", 1428214), place("Córdoba", "ES", "Spain", "", 328326)],
    "nagano": [place("Nagano", "JP", "Japan", "Nagano", 372760)], "oaxaca": [place("Oaxaca City", "MX", "Mexico", "Oaxaca", 255029), place("Oaxaca", "MX", "Mexico", "Sonora", 11)],
    "santiago": [place("Santiago", "CL", "Chile", "", 4837295), place("Santiago de Compostela", "ES", "Spain", "Galicia", 99536)],
    "istanbul": [place("Istanbul", "TR", "Republic of Türkiye", "", 15701602)], "hong kong": [place("Hong Kong", "HK", None, None, 7396076)], "ho chi minh city": [place("Ho Chi Minh City", "VN", "Vietnam", "", 14002598)],
    "sur": [place("Sur", "RO", "Romania", "", 900)], "goa": [place("Goa Muwara", "IN", "India", "Gujarat"), place("Goa Airport", "IN", "India", "", None, "AIRP")],
    "portland": [place("Portland", "US", "United States", "Maine", 68000), place("Portland", "US", "United States", "Oregon", 652503)]}


class Places(unittest.TestCase):
    def find(self, p):
        with mock.patch.object(W, "get", lambda u, name, **q: {"results": MAP.get(W.plain(name))}):
            g = W.geocode(p)
        return g and (g["name"], g["country_code"], g["admin1"])

    def test_the_place_in_that_country_or_none(self):
        for p, want in (("Córdoba, Spain", ("Córdoba", "ES", "")), ("Córdoba", ("Córdoba", "AR", "Cordoba")), ("Córdoba, ESP", None), ("Santiago, Spain", ("Santiago de Compostela", "ES", "Galicia")),
                        ("Istanbul, Turkey", ("Istanbul", "TR", "")), ("Hong Kong, Hong Kong", ("Hong Kong", "HK", None)), ("Sur, Oman", None), ("Goa, India", None)):
            self.assertEqual(self.find(p), want, p)

    def test_how_a_city_is_written(self):
        for p in ("Nagano City, Japan", "Nagano (city), Japan", "Nagano and Matsumoto, Japan", "Former Nagano Prefecture, JP"): self.assertEqual(self.find(p), ("Nagano", "JP", "Nagano"), p)
        self.assertEqual(self.find("Oaxaca de Juárez, Mexico"), ("Oaxaca City", "MX", "Oaxaca")); self.assertEqual(self.find("Sài Gòn, Vietnam")[0], "Ho Chi Minh City")
        self.assertEqual(self.find("Portland, Oregon, USA")[2], "Oregon"); self.assertEqual(self.find("Portland, Maine")[2], "Maine")


class Trip(unittest.TestCase):
    def trip(self, places=("Nagano, Japan",), out=13, back=30, **broken):
        self.asked = []
        def get(url, **q):
            kind = url.split("//")[1].split("-")[0] if "geocoding" in url or "archive" in url else "forecast"; self.asked.append((kind, q))
            if isinstance(broken.get(kind), Exception): raise broken[kind]
            if kind == "geocoding": return {"results": MAP.get(W.plain(q["name"]))}
            a = [TODAY + dt.timedelta(days=n) for n in range(16)] if kind == "forecast" else [q["start_date"] + dt.timedelta(days=n) for n in range((q["end_date"] - q["start_date"]).days + 1)]
            if kind == "archive" and q["end_date"] >= TODAY: raise urllib.error.HTTPError(url, 400, "end_date is out of range", {}, None)
            hi = [20.0] * len(a)
            if kind == "forecast": hi[-1] = None   # the 16th day is often still empty
            return {"daily": {"time": [d.isoformat() for d in a], "temperature_2m_max": hi, "temperature_2m_min": [None if h is None else 10.0 for h in hi], "precipitation_sum": [2.0] * len(a),
                              "precipitation_probability_max": [None if h is None else 30 for h in hi], "daylight_duration": [36000.0] * len(a)}}
        with mock.patch.object(W, "get", get):
            return W.for_trip(list(places), day(out), day(back))

    def test_days_without_data_are_left_out(self):
        r = self.trip(); p, = r["places"]
        self.assertEqual((r["mode"], [f["date"] for f in p["forecast"]], p["climate"]["avg_high_f"], p["climate"]["rainy_day_pct"]), ("forecast", [day(13), day(14)], 68, 100))
        self.assertEqual(self.trip(out=15)["mode"], "climate")

    def test_one_bad_place_doesnt_stop_the_others(self):
        a, b = self.trip(("Nowhereville, Japan", "Nagano, Japan"))["places"]
        self.assertEqual((a["error"], b["climate"]["avg_low_f"]), ("not found", 50))
        with self.assertRaisesRegex(W.NotFound, "Nowhereville.*nearest city"): self.trip(("Nowhereville, Japan",))

    def test_half_of_the_service_is_down(self):
        p, = self.trip(forecast=TimeoutError())["places"]; self.assertEqual((p["climate"]["avg_high_f"], "no forecast" in p["error"]), (68, True))
        r = self.trip(archive=TimeoutError()); self.assertEqual((r["mode"], len(r["places"][0]["forecast"])), ("forecast", 2))
        with self.assertRaises(TimeoutError): self.trip(archive=TimeoutError(), forecast=TimeoutError())
        with self.assertRaises(OSError): self.trip(geocoding=urllib.error.URLError("x"))
        n = []
        with mock.patch.object(W, "get", lambda u, **q: (n.append(1), (_ for _ in ()).throw(TimeoutError()) if len(n) == 2 else {"daily": {"temperature_2m_max": [20.0], "temperature_2m_min": [10.0]}})[1]):
            self.assertEqual((W.climate(1, 1, TODAY, TODAY)["avg_high_f"], len(n)), (68, 5))   # one year that doesn't come

    def test_five_years_that_are_over(self):
        self.trip(out=2, back=12); years = [q["start_date"].year for k, q in self.asked if k == "archive"]
        self.assertEqual(len(years), 5); self.assertTrue(all(q["end_date"] < TODAY for k, q in self.asked if k == "archive"))
        self.asked.clear(); s = dt.date(TODAY.year + 1, 12, 28); self.trip(out=(s - TODAY).days, back=(s - TODAY).days + 8)   # over New Year
        self.assertEqual(len([1 for k, _ in self.asked if k == "archive"]), 5)
        leap = next(y for y in range(TODAY.year + 1, TODAY.year + 5) if y % 4 == 0); n = (dt.date(leap, 2, 29) - TODAY).days
        self.assertEqual(self.trip(out=n, back=n + 3)["places"][0]["climate"]["avg_high_f"], 68)


if __name__ == "__main__":
    unittest.main()
