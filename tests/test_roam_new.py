"""For anyone: the settings, trip types, choices on three levels, the travel style, holidays, cities, the login and what a worker says about itself."""
import datetime as dt, http.client, json, os, pathlib, sqlite3, sys, tempfile, threading, time, unittest
from unittest import mock

import test_roam_kit as kit   # (first: it sets how the login works)
ROOT = pathlib.Path(__file__).resolve().parent.parent; DATA = ROOT / "tests/data_roam"
TMP = tempfile.mkdtemp(); os.environ["DB_PATH"] = TMP + "/roam.db"
sys.path.insert(0, str(ROOT / "roam/app"))
import gate, likes, outside, person, planner, server as T, style  # noqa: E402

D = dt.date
day = lambda n: (dt.date.today() + dt.timedelta(days=n)).isoformat()
SAT = next(n for n in range(30, 37) if (dt.date.today() + dt.timedelta(days=n)).weekday() == 5)
HOL = planner.Holidays({D(2027, 2, 15), D(2027, 5, 31)})
S = {"time_off": "yearly", "after_work": "17:00", "land_and_work": False, "pto_per_year": 200, "pto_balance": 80, "carry_over": 40, "balance_as_of": "2027-01-04", "sick": False}


class Planner(unittest.TestCase):
    def find(self, types=None, a=D(2027, 1, 5), z=D(2027, 6, 30), hol=HOL, onsite=(), **s):
        l = planner.standard_types()
        return planner.windows(S | s, hol, a, z, set(onsite), [t | {"on": True} for t in l if not types or t["id"] in types])

    def test_every_weekend_is_found_not_only_those_with_a_holiday(self):
        w = self.find(["weekend"]); self.assertGreaterEqual(len(w), 25); self.assertTrue(all(x["workdays"] == 0 and x["nights_away"] in (1, 2) and D.fromisoformat(x["fly_out"]).weekday() in (4, 5) for x in w))
        self.assertEqual([(x["fly_out"], x["start"], x["end"], x["fly_back"], x["wfh_out"]) for x in w][0], ("2027-01-08", "2027-01-09", "2027-01-10", "2027-01-10", True))   # Friday after work to Sunday
        w = self.find(["weekend"], after_work=""); self.assertEqual({D.fromisoformat(x["fly_out"]).weekday() for x in w}, {5})   # who can't leave after work: Saturday
        w = self.find(["weekend"], onsite=[D(2027, 1, 8)]); self.assertEqual(w[0]["fly_out"], "2027-01-09")                      # in person on Friday: Saturday too

    def test_each_type_keeps_to_its_own_rules(self):
        for t in planner.standard_types():
            for x in self.find([t["id"]]):
                self.assertTrue(t["nights_min"] <= x["nights_away"] <= t["nights_max"] and x["workdays"] <= t["max_leave"] and x["type"] == t["id"], x); self.assertEqual(x["days_off"], (D.fromisoformat(x["end"]) - D.fromisoformat(x["start"])).days + 1)
        self.assertEqual({x["type"] for x in self.find()}, {t["id"] for t in planner.standard_types()})

    def test_the_same_days_belong_to_one_type(self):
        k = [(x["fly_out"], x["fly_back"]) for x in self.find()]; self.assertEqual(len(k), len(set(k)))

    def test_taking_more_days_around_a_holiday_has_to_bring_more(self):
        w = [x for x in self.find(["long-weekend"]) if any(h["date"] == "2027-02-15" for h in x["holidays"])]; got = sorted((x["workdays"], x["days_off"]) for x in w)
        self.assertEqual(got[0][0], 0); self.assertTrue(all(a[1] < b[1] for a, b in zip(got, got[1:])), got)

    def test_only_around_holidays_and_days_to_avoid(self):
        t = [t | {"on": True, "only_holidays": True} for t in planner.standard_types() if t["id"] == "long-weekend"]
        self.assertTrue(all(x["holidays"] for x in planner.windows(S, HOL, D(2027, 1, 5), D(2027, 6, 30), set(), t)))
        w = self.find(avoid=[{"from": "05-01", "to": "05-31", "why": ""}, {"from": "2027-01-08", "to": "2027-01-10"}]); self.assertFalse([x for x in w if x["fly_back"] >= "2027-05-01" and x["fly_out"] <= "2027-05-31"]); self.assertNotIn("2027-01-08", [x["fly_out"] for x in w])
        self.assertTrue(planner.avoided({"avoid": [{"from": "12-20", "to": "01-05"}]}, D(2027, 1, 2), D(2027, 1, 3)))   # over New Year

    def test_other_workdays(self):
        types = planner.standard_types([6, 0, 1, 2, 3]); self.assertEqual(types[1]["start_days"], [3, 4])   # Sunday to Thursday
        w = planner.windows(S | {"workdays": [6, 0, 1, 2, 3]}, planner.Holidays((), [6, 0, 1, 2, 3]), D(2027, 1, 5), D(2027, 2, 5), set(), [types[1]]); self.assertEqual({D.fromisoformat(x["start"]).weekday() for x in w}, {4})

    def test_who_counts_no_days_has_no_costs(self):
        w = self.find(time_off="none"); self.assertEqual({(x["workdays"], x["hours"], len(x["take"])) for x in w}, {(0, 0, 0)}); trip = {"id": 1, "start": "2027-03-01", "end": "2027-03-05"}
        led = planner.ledger(S | {"time_off": "none"}, HOL, [trip], D(2027, 12, 31), D(2027, 1, 5)); self.assertEqual((led["per_trip"][1], led["warnings"], led["taken_year"]["hours"]), ({"pto": 0, "sick": 0, "taken": 0}, [], 0))

    def test_unlimited_is_only_counted(self):
        led = planner.ledger(S | {"time_off": "unlimited"}, HOL, [{"id": 1, "start": "2027-03-01", "end": "2027-03-05"}], D(2027, 12, 31), D(2027, 1, 5)); self.assertEqual((led["per_trip"][1]["pto"], led["warnings"], led["taken_year"]["hours"]), (40, [], 40))

    def test_all_of_it_once_a_year(self):
        led = planner.ledger(S | {"leave_reset": "04-01", "leave_unit": "days"}, HOL, [{"id": 1, "start": "2027-03-01", "end": "2027-03-02"}], D(2027, 12, 31), D(2027, 1, 5))
        self.assertEqual((planner.balance_on(led["points"], D(2027, 4, 1))["pto"], planner.balance_on(led["points"], D(2027, 4, 2))["pto"], led["next_leave_reset"]), (64, 240, "2027-04-01"))   # 80 less 16, 40 go along, 200 are new
        self.assertEqual(led["warnings"], ["3 days of time off expire unused on 2027-04-01."]); all_ = planner.ledger(S | {"leave_reset": "04-01", "carry_over": None}, HOL, [], D(2027, 12, 31), D(2027, 1, 5)); self.assertEqual((all_["end"]["pto"], all_["warnings"]), (280, []))

    def test_paydays_once_and_twice_a_month(self):
        p = lambda every, anchor: [x.isoformat() for x in planner.paydays({"payday_anchor": anchor, "payday_every": every}, D(2027, 1, 1), D(2027, 3, 31))]
        self.assertEqual((p("month", "2026-01-31"), p("halfmonth", "2026-01-15")), (["2027-01-31", "2027-02-28", "2027-03-31"], ["2027-01-15", "2027-01-30", "2027-02-15", "2027-02-28", "2027-03-15", "2027-03-30"]))

    def test_the_year_as_they_wish(self):
        types = [t | {"per_year": {"weekend": 5, "week": 2}.get(t["id"])} for t in planner.standard_types()]
        plans = planner.year_plan(S | {"trip_types": types, "avoid": [{"from": "05-01", "to": "05-31"}]}, HOL, [], set(), D(2027, 1, 5), 2027); self.assertEqual(len(plans), 2)
        for p in plans:
            n = [b["type"] for b in p["breaks"]]; self.assertEqual((n.count("weekend"), n.count("week")), (5, 2), p["name"]); self.assertFalse([b for b in p["breaks"] if "-05-" in b["start"] + b["end"]])
            self.assertTrue(all(a["end"] < b["start"] for a, b in zip(p["breaks"], p["breaks"][1:]))); self.assertGreaterEqual(p["pto_low"], 0)
        one = [t | {"per_year": 1 if t["id"] == "week" else None} for t in planner.standard_types()]; self.assertEqual(planner.year_plan(S | {"trip_types": one}, HOL, [{"id": 1, "type": "week", "start": "2027-03-06", "end": "2027-03-14"}], set(), D(2027, 1, 5), 2027), [])   # they have it already

    def test_a_length_has_a_type(self):
        l = planner.standard_types(); self.assertEqual([planner.fit_type(l, n, k) for n, k in ((2, 0), (2, 1), (0, 0), (8, 5), (14, 9), (30, 20), (99, 60))], ["weekend", "long-weekend", "day", "week", "two-weeks", "longer", "other"])


class Likes(unittest.TestCase):
    def test_the_nearer_one_wins(self):
        p = likes.resolve("flights", {"max_stops": 1, "cabin": "economy"}, {"max_stops": 0}, {}, {"bags": "checked"}); self.assertEqual((p["max_stops"], p["cabin"], p["bags"], set(p)), (0, "economy", "checked", set(likes.FLIGHTS)))
        self.assertEqual(likes.resolve("flights", {"max_stops": 1}, {"max_stops": None})["max_stops"], None)   # "any" is a choice too

    def test_only_what_can_be_chosen(self):
        self.assertEqual(likes.clean("flights", {"max_stops": "", "airlines_avoid": "A, B,, A", "bad": 1, "layover_max": "4.5"}), {"max_stops": None, "layover_max": 4.5, "airlines_avoid": ["A", "B"]})
        for kind, bad in (("flights", {"max_stops": 3}), ("flights", {"cabin": "sofa"}), ("flights", {"adults": 0}), ("flights", {"layover_min": 5, "layover_max": 2}), ("stays", {"budget_max": "much"}), ("stays", {"rooms": 9})):
            with self.assertRaises(ValueError, msg=bad): likes.clean(kind, bad)
        self.assertEqual(likes.clean("stays", {"kinds": ["inn", "castle"], "must": ["pool", "pool"], "budget_max": "€150"}), {"kinds": ["inn"], "must": ["pool"], "budget_max": 150})

    def test_what_doesnt_suit_a_flight_in_words(self):
        ask = lambda o, **p: likes.flight_misfit(o | likes.flight(o), likes.resolve("flights", p))
        o = {"stops": 2, "airlines": "Example Air", "duration": "19 hr", "layovers": [{"where": "AMS", "hours": 11}, {"where": "MAD", "hours": None}], "cabin": "economy", "bag_included": False, "overnight": True}
        self.assertEqual(ask(o, max_stops=1, layover_max=4, overnight="no", max_hours=12, airlines_avoid=["example"]), ["2 stops", "11 h layover in AMS", "19 h on the way", "overnight", "with example"])
        b = lambda **p: likes.bag_extra(likes.flight(o), likes.resolve("flights", p)); self.assertEqual((b(), b(bags="checked"), b(bags="personal")), ("a carry-on costs extra", "a checked bag costs extra", ""))   # said beside the price, no reason against it
        self.assertEqual((ask(o, bags="personal"), ask({"stops": 1, "airlines": "X"}, max_stops=1, layover_max=1, overnight="no")), ([], []))   # an older result has none of it: nothing is made up

    def test_what_a_place_has_and_what_nobody_confirmed(self):
        for m in ({"yes": ["breakfast"], "no": ["pool"], "unconfirmed": ["gym"]}, {"breakfast": "yes", "pool": False, "gym": "unknown"}): self.assertEqual(likes.musts({"musts": m}, ["breakfast", "gym", "pool"]), {"has": ["breakfast"], "missing": ["pool"], "unsure": ["gym"]})
        h = {"direct_nightly": 180, "kind": "hostel_dorm", "rating": "4.0 Google", "musts": {"missing": ["pool"]}}; self.assertEqual(likes.stay_misfit(h, likes.resolve("stays", {"budget_max": 150, "kinds": ["hotel"], "rating_min": 8.5, "must": ["pool"]})), ["over your budget", "another kind of place", "rated 4.0", "no pool"])
        self.assertEqual(likes.stay_misfit({"musts": {"missing": []}}, likes.resolve("stays", {"budget_max": 1})), [])


class Kit(unittest.TestCase):
    """A server with an empty database."""
    LOGIN = "proxy"

    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp(dir=TMP)); p = [mock.patch.object(T, "DB_PATH", str(self.dir / "roam.db")), mock.patch.dict(os.environ, {"DB_PATH": str(self.dir / "roam.db"), "LOGIN": self.LOGIN}), mock.patch.object(T.H, "log_message", lambda *a: None), mock.patch("builtins.print")]
        for x in p: x.start(); self.addCleanup(x.stop)
        T.RUNNER.clear(); T.RUNNER["seen"] = time.time(); outside.SEEN.clear(); T.STATE.update(key=None, watch=None); self.before(); T.init(); T.CHANGES += 1
        self.srv = T.Server(("127.0.0.1", 0), T.H); threading.Thread(target=self.srv.serve_forever, daemon=True).start(); self.addCleanup(self.srv.server_close); self.addCleanup(self.srv.shutdown)

    def before(self): pass

    def call(self, m, p, b=None, **head):
        k = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=20); k.request(m, p, None if b is None else b if isinstance(b, str) else json.dumps(b), {a.replace("_", "-"): v for a, v in head.items()}); r = k.getresponse(); d = r.read(); k.close()
        self.head = r.headers
        try: return r.status, json.loads(d)
        except ValueError: return r.status, d

    def ok(self, *a, **k): code, d = self.call(*a, **k); self.assertEqual(code, 200, d); return d
    def no(self, *a, code=400, **k): got, d = self.call(*a, **k); self.assertEqual(got, code, d); return d["error"]
    def put(self, **s): return self.ok("PUT", "/api/settings", s)
    def hello(self, **k): self.ok("POST", "/api/runner/hello", {"claude": True, "browser": True, "push": True, "version": "1"} | k)


class New(Kit):
    def test_a_new_install_is_empty_and_works(self):
        s = self.ok("GET", "/api/state"); self.assertEqual([len(s[k]) for k in ("trips", "ideas", "holidays", "visited", "onsite", "jobs", "learned")], [0] * 7); self.assertFalse(s["settings"]["setup_done"]); self.assertEqual((s["settings"]["home"], s["settings"]["time_off"], s["ledger"]["warnings"], s["runner_away"]), (None, "none", [], False))
        self.assertEqual({k for k, v in s["features"].items() if v}, set()); self.assertEqual([t["name"] for t in s["settings"]["trip_types"]], ["Day trip", "Weekend", "Long weekend", "One week", "Two weeks", "Longer"]); self.assertTrue([w for w in s["windows"] if w["type"] == "weekend"])

    def test_the_settings_say_what_is_wrong(self):
        for bad, say in (({"home": {"name": "Leeds", "tz": "Mars"}}, "Time zone"), ({"home": {"name": ""}}, "city"), ({"currency": "euro"}, "Currency"), ({"after_work": "5 pm"}, "17:30"), ({"home_airports": "Leeds"}, "Airports"), ({"workdays": [9]}, "days you work"), ({"avoid": [{"from": "2027-05-02", "to": "2027-05-01"}]}, "avoid"), ({"about": "x" * 3001}, "too long"),
                         ({"trip_types": []}, "at least one"), ({"trip_types": [{"name": "A", "nights_min": 3, "nights_max": 1, "max_leave": 0, "by": ["car"]}]}, "longest"), ({"style": {"pace": "wild"}}, "Pick one")): self.assertIn(say, self.no("PUT", "/api/settings", bad), bad)
        s = self.put(home={"name": "Leeds", "lat": "53.8", "lon": -1.55, "tz": "Europe/London", "country_iso": "GB"}, home_airports="lba, man", leave_reset="02-29")["settings"]; self.assertEqual((s["home"], s["home_airports"]), ({"name": "Leeds", "lat": 53.8, "lon": -1.55, "tz": "Europe/London", "country_iso": "GBR"}, ["LBA", "MAN"])); self.assertEqual(T.HOME_TZ, "Europe/London")

    def test_trip_types_of_their_own(self):
        own = {"name": "Hütte & Wein", "nights_min": 1, "nights_max": 3, "max_leave": 1, "by": ["car"], "reach": {"max_hours": 2, "where": "home_country"}, "flights": {"max_stops": 0}, "per_year": 3}
        l = self.put(trip_types=[own, own | {"name": "Hütte + Wein"}])["settings"]["trip_types"]; self.assertEqual([t["id"] for t in l], ["h-tte-wein", "h-tte-wein-2"]); self.assertEqual((l[0]["flights"], l[0]["stays"], l[0]["reach"], l[0]["start_days"]), ({"max_stops": 0}, {}, {"max_hours": 2, "where": "home_country"}, []))
        t = self.ok("POST", "/api/trips", {"name": "Hut", "start": day(SAT), "end": day(SAT + 1), "type": "h-tte-wein-2"})["trips"][0]; self.assertEqual((t["type"], t["own_type"]), ("h-tte-wein-2",) * 2)
        self.assertEqual(self.put(trip_types=[l[0]])["trips"][0]["type"], "h-tte-wein")          # its type was deleted: the one that fits its length
        self.assertEqual(self.ok("PUT", "/api/trips/1", {"type": "other"})["trips"][0]["type"], "other")

    def test_cities_and_holidays_from_outside(self):
        with mock.patch.object(outside, "ask", return_value=json.loads((DATA / "cities-leeds.json").read_text())) as a:
            l = self.ok("GET", "/api/places/search?q=Leeds%2C%20UK")["places"]; self.assertEqual((l[0]["name"], l[0]["country_iso"], l[0]["tz"]), ("Leeds", "GBR", "Europe/London")); self.assertTrue(all(x["country_iso"] == "GBR" for x in l)); self.ok("GET", "/api/places/search?q=leeds,%20uk"); self.assertIn("name=Leeds&", a.call_args_list[0][0][0])
        with mock.patch.object(outside, "ask", return_value=json.loads((DATA / "holidays-GB-2027.json").read_text())) as a:
            h = self.ok("GET", "/api/holidays/suggest?country=GB&year=2027"); self.assertEqual({r["code"] for r in h["regions"]}, {"GB-ENG", "GB-NIR", "GB-SCT", "GB-WLS"}); self.ok("GET", "/api/holidays/suggest?country=GB&year=2027"); self.assertEqual(a.call_count, 1)   # asked once
        two = [{"date": x["date"], "name": x["name"]} for x in h["holidays"][:2]]; self.assertEqual(len(self.ok("POST", "/api/holidays/many", {"add": two})["holidays"]), 2); self.assertEqual(sum(x["have"] for x in self.ok("GET", "/api/holidays/suggest?country=GB&year=2027")["holidays"]), 2)
        self.assertEqual(len(self.ok("POST", "/api/holidays/many", {"add": [], "remove": [two[0]["date"]]})["holidays"]), 1)
        with mock.patch.object(outside, "ask", side_effect=OSError): self.assertIn("by hand", self.no("GET", "/api/places/search?q=Osaka")); self.assertIn("can't be reached", self.no("GET", "/api/holidays/suggest?country=JP&year=2027")); self.ok("GET", "/api/holidays/suggest?country=GB&year=2027")
        with mock.patch.object(outside, "ask", return_value=None): self.assertIn("no list", self.no("GET", "/api/holidays/suggest?country=IN&year=2027"))   # what they answer for a country they don't have
        self.no("GET", "/api/holidays/suggest?country=../x&year=2027")

    def test_what_the_worker_can(self):
        self.put(home={"name": "Leeds", "tz": "Europe/London", "country_iso": "GBR"}, home_airports=["LBA"]); f = lambda: self.ok("GET", "/api/state")["features"]; self.hello(); self.assertTrue(f()["claude"] and f()["browser"] and f()["push"]); self.hello(claude=False); self.assertFalse(f()["claude"] or f()["browser"])   # (Claude works the browser)
        self.assertIn("Claude", self.no("POST", "/api/jobs", {"kind": "ideas", "type": "weekend"})); self.hello(browser=False); ask = {"kind": "flights", "to": "LIS", "depart": day(30)}; self.assertIn("browser", self.no("POST", "/api/jobs", ask)); self.ok("POST", "/api/jobs", {"kind": "ideas", "type": "weekend"})
        T.RUNNER.pop("can"); self.assertTrue(f()["claude"]); self.assertFalse(self.ok("GET", "/api/state")["runner_away"]); T.RUNNER["seen"] -= 1000; self.assertTrue(self.ok("GET", "/api/state")["runner_away"])   # it's remembered, also after a restart

    def ideas(self, **k):
        self.hello(); self.put(home={"name": "Leeds", "tz": "Europe/London", "country_iso": "GBR"}, home_airports=["LBA"], flights={"max_stops": 1}, style={"styles": ["food"]}); s = self.ok("POST", "/api/jobs", {"kind": "ideas", "type": "weekend", "how_many": 3, "where": " by the  sea "} | k); return next(j for j in s["jobs"] if j["kind"] == "ideas")

    def test_looking_for_ideas(self):
        for bad, say in (({"type": "nope"}, "Which kind"), ({"how_many": 9}, "One to four"), ({"from": day(5), "to": day(5)}, "No days")): self.assertIn(say, (self.hello(), self.no("POST", "/api/jobs", {"kind": "ideas", "type": "weekend"} | bad))[1])
        self.ok("POST", "/api/visited", {"place": "Porto", "country_iso": "PRT"}); self.ok("POST", "/api/trips", {"name": "Taken", "start": day(SAT), "end": day(SAT + 1)}); self.ideas(land="abroad", prefs={"flights": {"max_stops": 0}}, this_time={"company": "friends", "styles": ["music", "x"], "text": "slow"})
        p = self.ok("POST", "/api/runner/next", {})["job"]["params"]; self.assertEqual((p["type"]["id"], p["type"]["reach"]["where"], p["how_many"], p["where"], p["visited"], p["countries"], p["prefs"]["flights"]["max_stops"], set(p["prefs"]["stays"]) == set(likes.STAYS)), ("weekend", "abroad", 3, "by the sea", ["Porto"], ["PRT"], 0, True))
        self.assertEqual(p["this_time"], {"company": "friends", "styles": ["music"], "text": "slow"}); self.assertTrue(1 <= len(p["windows"]) <= 12); self.assertNotIn(day(SAT), [w["start"] for w in p["windows"]]); self.assertEqual({*p["windows"][0]}, {"start", "end", "fly_out", "fly_back", "leave_days"})
        self.assertIn("already", self.no("POST", "/api/jobs", {"kind": "ideas", "type": "weekend", "land": "abroad", "where": "by the sea"}))

    def test_what_comes_back_becomes_ideas(self):
        j = self.ideas(); w = self.ok("POST", "/api/runner/next", {})["job"]["params"]["windows"]; base = {"country_iso": "PRT", "why": "Food first, as you said.", "sources": [], "window_start": "2001-01-01"}
        got = [base | {"title": "Lisbon", "place": "Lisbon", "fly_into": "LIS", "window": 0, "by": "plane", "hours": 2.8, "but": "Hilly.", "why_not": ["1 stop"]}, base | {"title": "Whitby", "place": "Whitby", "country_iso": "GBR", "fly_into": "XXX", "window": 1, "by": "car", "hours": 2, "cost_note": "petrol"}, base | {"title": "Nowhere", "place": "x", "window": 99, "by": "plane"}, "rubbish"]
        self.ok("POST", f"/api/runner/done/{j['id']}", {"ok": True, "result": {"status": "ok", "note": "", "ideas": got}}); s = self.ok("GET", "/api/state"); i = {x["title"]: x for x in s["ideas"]}; self.assertEqual(set(i), {"Lisbon", "Whitby"})
        self.assertEqual([i["Lisbon"][k] for k in ("window_start", "fly_out", "type", "by", "way_hours", "but")], [w[0]["start"], w[0]["fly_out"], "weekend", "plane", 2.8, "Hilly. Flights: 1 stop."]); self.assertEqual([i["Whitby"][k] for k in ("by", "fly_into", "cost_note", "gflights_url")], ["car", "", "petrol", ""])
        f = [x for x in s["jobs"] if x["kind"] == "flights"]; self.assertEqual([(x["idea_id"], x["params"]["to"], x["params"]["max_stops"], x["auto"]) for x in f], [(i["Lisbon"]["id"], "LIS", 1, 1)])   # a price only for who flies
        self.ok("POST", f"/api/runner/done/{j['id']}", {"ok": True, "result": {"status": "ok", "ideas": got}}); self.assertEqual(len(self.ok("GET", "/api/state")["ideas"]), 2)   # the same once more

    def test_a_search_takes_the_three_levels(self):
        self.hello(); types = planner.standard_types(); types[1]["flights"] = {"max_stops": 0}; self.put(home={"name": "Leeds", "tz": "Europe/London", "country_iso": "GBR"}, home_airports=["LBA"], trip_types=types, flights={"max_stops": 2, "adults": 2}, stays={"budget_max": 150})
        t = self.ok("POST", "/api/trips", {"name": "Porto", "start": day(SAT), "end": day(SAT + 1), "city": "Porto", "country_iso": "PRT"})["trips"][0]; self.assertEqual((t["type"], t["likes"]["flights"]["max_stops"], t["likes"]["flights"]["adults"], t["domestic"]), ("weekend", 0, 2, False))
        ask = {"kind": "flights", "trip_id": 1, "to": "OPO", "depart": day(SAT), "return": day(SAT + 1)}; n = lambda: self.ok("POST", "/api/runner/next", {})["job"]["params"]
        self.ok("POST", "/api/jobs", ask); p = n(); self.assertEqual((p["prefs"]["max_stops"], p["max_stops"], p["adults"], p["return"]), (0, 0, 2, day(SAT + 1)))
        self.assertEqual(self.ok("PUT", "/api/trips/1/prefs", {"flights": {"max_stops": 1}, "stays": {"kinds": ["inn"]}, "notes": "quiet"})["trips"][0]["prefs"], {"flights": {"max_stops": 1}, "stays": {"kinds": ["inn"]}}); self.ok("POST", "/api/jobs", ask | {"depart": day(SAT - 1)}); self.assertEqual(n()["prefs"]["max_stops"], 1)
        self.ok("POST", "/api/jobs", ask | {"prefs": {"max_stops": None, "way": "one_way"}}); p = n(); self.assertEqual((p["prefs"]["max_stops"], p["max_stops"], p["return"]), (None, 2, "")); self.assertIn("somewhere else", self.no("POST", "/api/jobs", ask | {"prefs": {"way": "open_jaw"}}))
        self.ok("POST", "/api/jobs", ask | {"prefs": {"way": "open_jaw"}, "back_from": "lis"}); self.assertEqual(n()["back_from"], "LIS")
        self.ok("PUT", "/api/trips/1/stays", {"stays": [{"place": "Porto, Portugal", "check_in": day(SAT), "check_out": day(SAT + 1)}]}); self.ok("POST", "/api/jobs", {"kind": "hotels", "trip_id": 1, "stay": 0}); p = n(); self.assertEqual((p["prefs"]["kinds"], p["prefs"]["budget_max"], p["notes"], p["adults"], set(p["prefs"])), (["inn"], 150, "quiet", 2, set(likes.STAYS)))
        self.assertIn("camping", self.no("POST", "/api/jobs", {"kind": "hotels", "trip_id": 1, "stay": 0, "prefs": {"kinds": ["camping"]}})); t = self.ok("PUT", "/api/trips/1/stays", {"stays": [{"id": 0, "place": "Porto, Portugal", "check_in": day(SAT), "check_out": day(SAT + 1), "own": True}]})["trips"][0]; self.assertEqual([b["on"] for b in t["beds"] if b["date"] == day(SAT)], ["own"]); self.assertIn("your own", self.no("POST", "/api/jobs", {"kind": "hotels", "trip_id": 1, "stay": 0}))

    def test_a_must_of_this_search_only_is_said_too(self):   # laundry was asked for in one search, nobody could confirm it for a hotel, and the hotel didn't say so
        self.hello(); self.put(home={"name": "Leeds", "tz": "Europe/London", "country_iso": "GBR"}, home_airports=["LBA"]); self.ok("POST", "/api/trips", {"name": "Porto", "start": day(SAT), "end": day(SAT + 1)}); self.ok("PUT", "/api/trips/1/stays", {"stays": [{"place": "Porto, Portugal", "check_in": day(SAT), "check_out": day(SAT + 1)}]})
        s = self.ok("POST", "/api/jobs", {"kind": "hotels", "trip_id": 1, "stay": 0, "prefs": {"must": ["private_bath", "laundry"]}}); jid = max(j["id"] for j in s["jobs"])
        self.ok("POST", f"/api/runner/done/{jid}", {"ok": True, "result": {"status": "ok", "hotels": [{"name": "Casa", "official_url": "https://casa.example/", "musts": {"yes": ["private_bath"], "no": [], "unconfirmed": ["laundry"]}}]}})
        self.assertEqual(self.ok("GET", "/api/state")["trips"][0]["hotels"][0]["musts"], {"has": ["private_bath"], "missing": [], "unsure": ["laundry"]})

    def test_flights_say_why_they_dont_fit(self):
        self.hello(); self.put(home={"name": "Leeds", "tz": "Europe/London", "country_iso": "GBR"}, home_airports=["LBA"], flights={"max_stops": 0}); self.ok("POST", "/api/trips", {"name": "Porto", "start": day(SAT), "end": day(SAT + 8), "fly_out": day(SAT), "fly_back": day(SAT + 8)}); self.ok("POST", "/api/jobs", {"kind": "flights", "trip_id": 1, "to": "OPO", "depart": day(SAT), "return": day(SAT + 8)})
        O = [{"price_usd": 90, "airlines": "B", "stops": 2, "layovers": [{"where": "MAD", "hours": 1.5}]}, {"price_usd": 120, "airlines": "A", "stops": 1}, {"price_usd": 100, "airlines": "C", "stops": 0, "fits": False, "why_not": ["no bag"]}]; self.ok("POST", "/api/runner/done/1", {"ok": True, "result": {"status": "ok", "options": O}})
        f = self.ok("GET", "/api/state")["trips"][0]["fares"]; self.assertEqual((f["fits"], [(o["airlines"], o["reasons"]) for o in f["options"]]), (False, [("B", ["2 stops"]), ("C", ["no bag"]), ("A", ["1 stop"])])); self.assertEqual(f["options"][0]["layovers"], [{"at": "MAD", "minutes": 90}])   # none fits: all are there, with what's wrong

    def test_a_bag_that_costs_extra_doesnt_hide_the_cheapest(self):   # a cheap fare without a carry-on was hidden behind a dearer one, where nobody knew
        self.hello(); self.put(home={"name": "Leeds", "tz": "Europe/London", "country_iso": "GBR"}, home_airports=["LBA"], flights={"bags": "carry_on"}); self.ok("POST", "/api/trips", {"name": "Porto", "start": day(SAT), "end": day(SAT + 8), "fly_out": day(SAT), "fly_back": day(SAT + 8)}); self.ok("POST", "/api/jobs", {"kind": "flights", "trip_id": 1, "to": "OPO", "depart": day(SAT), "return": day(SAT + 8)})
        self.ok("POST", "/api/runner/done/1", {"ok": True, "result": {"status": "ok", "options": [{"price_usd": 639, "airlines": "B", "stops": 0, "bag_included": False}, {"price_usd": 816, "airlines": "A", "stops": 0, "bag_included": None}]}})
        f = self.ok("GET", "/api/state")["trips"][0]["fares"]; self.assertEqual((f["from_usd"], f["fits"], f["extra"], [o["reasons"] for o in f["options"]]), (639, True, "a carry-on costs extra", [[], []]))

    def test_a_price_they_found_themselves(self):
        self.ok("POST", "/api/trips", {"name": "Porto", "start": day(40), "end": day(44)}); s = self.ok("POST", "/api/prices", {"trip_id": 1, "price_usd": "£123.50", "stops": 1}); self.assertEqual((s["trips"][0]["fares"]["from_usd"], s["trips"][0]["fares"]["fits"]), (123.5, True)); self.no("POST", "/api/prices", {"trip_id": 1, "price_usd": ""})
        self.ok("POST", "/api/ideas", {"title": "Lisbon", "window_start": day(50), "window_end": day(53), "fly_into": "LIS"}); self.assertEqual(self.ok("POST", "/api/prices", {"idea_id": 1, "price_usd": 80})["ideas"][0]["flight"]["from_usd"], 80); self.no("POST", "/api/prices", {"idea_id": 9, "price_usd": 80}, code=404)

    def test_by_car_or_by_train(self):
        s = self.ok("POST", "/api/trips", {"name": "Whitby", "start": day(20), "end": day(21), "way": "car"}); t = s["trips"][0]; self.assertEqual((t["by"], [g["kind"] for g in t["gaps"] if g["kind"] == "flights"], t["say"][:6]), ("car", [], "By car")); self.assertNotEqual((t["next"] or {}).get("go"), "flights")
        t = self.ok("PUT", "/api/trips/1", {"way": "train"})["trips"][0]; self.assertEqual([(g["text"], g["do"]["kind"]) for g in t["gaps"] if g["kind"] == "flights"], [("No train tickets yet", "train")])
        self.ok("POST", "/api/trips/1/bookings", {"kind": "train", "title": "There", "start": t["away"]["fly_out"]}); t = self.ok("POST", "/api/trips/1/bookings", {"kind": "train", "title": "Back", "start": t["away"]["fly_back"]})["trips"][0]; self.assertFalse([g for g in t["gaps"] if g["kind"] == "flights"])

    def test_nothing_about_borders_at_home(self):
        self.put(home={"name": "Leeds", "tz": "Europe/London", "country_iso": "GBR"}, passport_expires=day(60)); self.ok("POST", "/api/trips", {"name": "York", "start": day(40), "end": day(41), "city": "York", "country_iso": "GBR"}); self.ok("POST", "/api/jobs", {"kind": "brief", "trip_id": 1}); self.assertTrue(self.ok("POST", "/api/runner/next", {})["job"]["params"]["domestic"])
        self.ok("POST", "/api/runner/done/1", {"ok": True, "result": {"status": "ok", "deadlines": [{"date": day(20), "item": "Apply for the visa"}, {"date": day(21), "item": "Book the minster tour"}], "checklist": [{"item": "Check your passport"}, {"item": "Tell a neighbour"}]}}); t = self.ok("GET", "/api/state")["trips"][0]
        self.assertEqual(([d["item"] for d in t["deadlines"] if d["kind"] == "brief"], [c["item"] for c in t["brief"]["checklist"]], [g for g in t["gaps"] if g["kind"] == "passport"]), (["Book the minster tour"], ["Tell a neighbour"], [])); self.assertEqual([g["kind"] for g in self.ok("PUT", "/api/trips/1", {"country_iso": "PRT"})["trips"][0]["gaps"] if g["kind"] == "passport"], ["passport"])

    def test_the_travel_style(self):
        s = self.put(style={"styles": ["hiking", "food", "nope"], "pace": "relaxed", "diet": "vegetarian, nut allergy", "access": " step-free "}, about="We like <b>markets</b>.", loves="Porto")["settings"]; self.assertEqual((s["style"]["styles"], s["style"]["diet"], s["style"]["access"], s["style"]["company"]), (["hiking", "food"], ["vegetarian", "nut allergy"], "step-free", ""))
        for t, st in (("Loved one", "liked"), ("Not that", "skip")): self.ok("POST", "/api/ideas", {"title": t, "status": st})
        with T.db() as c: c.execute("INSERT INTO marks (trip_id, list, item, value, at, city) VALUES (1, 'place', 'Bar Azul', 'loved', '2026-01-01', 'Porto'), (1, 'place', 'Bar Gris', 'no', '2026-01-01', 'Porto'), (1, 'place', 'Been', 'been', '2026-01-01', 'Porto')")
        p = self.ok("GET", "/api/runner/profile"); self.assertEqual(p["learned"], {"loved": ["Bar Azul (Porto)", "Loved one"], "not_again": ["Bar Gris (Porto)"], "skipped": ["Not that"]}); text = self.ok("GET", "/api/about-them")["text"]
        self.assertIn(person.Person(p).who().strip(), text); self.assertTrue(all(x in text for x in ("vegetarian", "step-free", "markets", "Bar Azul", "Not that")) and "<b>" not in text and "Been" not in text, text)
        T.CHANGES += 1; key = next(x["key"] for x in self.ok("GET", "/api/state")["learned"] if x["text"].startswith("Bar Azul")); s = self.put(unlearned=[key]); self.assertNotIn(key, [x["key"] for x in s["learned"]]); self.assertNotIn("Bar Azul", self.ok("GET", "/api/about-them")["text"]); self.assertEqual(s["settings"]["loves"], "Porto")   # their own words are never touched

    def test_the_profile_has_what_the_worker_asks_for(self):
        self.assertLessEqual({"home", "airports", "currency", "temp", "clock", "about", "languages", "booking", "points", "avoid", "earliest_departure", "latest_arrival", "after_work", "trip_types", "features", "app_name", "style", "loves", "dislikes", "wish_list", "learned", "flights", "stays", "luggage"}, set(self.ok("GET", "/api/runner/profile"))); self.assertEqual(self.call("GET", "/api/runner/profile", X_Forwarded_For="203.0.113.5")[0], 403)

    def test_both_have_the_same_words_about_them(self):
        f = ROOT / "runner/person.py"
        if not f.exists(): self.skipTest("the worker's person.py isn't here yet")
        for n in ("person.py", "countries.json"): self.assertEqual((ROOT / "runner" / n).read_bytes(), (ROOT / "roam/app" / n).read_bytes(), n)

    def test_countries_without_a_key(self):
        l = self.ok("GET", "/api/risk/countries")["data"]; self.assertGreater(len(l), 240); self.assertEqual(next((x["name"], x["iso2"], x["currency"]) for x in l if x["iso"] == "PRT"), ("Portugal", "PT", "EUR"))

    def test_its_name_everywhere(self):
        with mock.patch.object(T, "APP_NAME", 'Wander "&" co'):
            self.assertEqual({k: self.ok("GET", "/manifest.webmanifest")[k] for k in ("name", "short_name")}, dict.fromkeys(("name", "short_name"), 'Wander "&" co')); page = self.call("GET", "/")[1].decode(); self.assertIn("<title>Wander &quot;&amp;&quot; co</title>", page); self.assertNotIn("%APP%\">", page)

    def test_the_key_is_made_once_for_its_owner_only(self):
        f = self.dir / "runner.key"; T.make_key(); k = f.read_text(); self.assertEqual((f.stat().st_mode & 0o777, len(k.strip())), (0o600, 64)); T.make_key(); self.assertEqual(f.read_text(), k)


class Login(Kit):
    LOGIN = "password"

    def test_nobody_gets_in_without(self):
        T.make_key(); gate.start("Roam"); self.assertEqual(self.call("GET", "/api/state")[0], 401); self.assertEqual(self.call("GET", "/", Accept="text/html")[0], 303); self.assertEqual(self.head["Location"], "/login")
        for m, p in (("PUT", "/api/settings"), ("POST", "/api/trips"), ("DELETE", "/api/trips/1"), ("POST", "/api/runner/hello"), ("GET", "/api/runner/profile")): self.assertEqual(self.call(m, p, {} if m != "GET" else None)[0], 401, p)
        for p in ("/healthz", "/manifest.webmanifest", "/icon.svg", "/icons/icon-192.png"): self.assertEqual(self.call("GET", p)[0], 200, p)
        self.assertEqual(self.call("GET", "/api/runner/profile", X_Runner_Key=(self.dir / "runner.key").read_text().strip())[0], 200)

    def test_who_signed_in_can_do_everything(self):
        T.make_key(); gate.start("Roam"); code = (self.dir / "setup-code").read_text(); form = {"Content_Type": "application/x-www-form-urlencoded"}
        self.assertEqual(self.call("POST", "/login", f"code={code}&password=made-up-pass&again=made-up-pass", **form)[0], 303); me = {"Cookie": self.head["Set-Cookie"].split(";")[0], "X_Page": "2", "Origin": f"http://127.0.0.1:{self.srv.server_address[1]}"}
        s = self.ok("GET", "/api/state", **me); self.assertTrue(s["features"]["login"]); self.ok("POST", "/api/trips", {"name": "York", "start": day(9), "end": day(10)}, **me); self.assertEqual(self.call("POST", "/logout", "", **me)[0], 303); self.assertEqual(self.call("GET", "/api/state", **me)[0], 401)


class Old(Kit):
    """A database made by the server from before any of this (the schema and settings of branch `pages`), with made-up data."""
    def before(self):
        c = sqlite3.connect(T.DB_PATH); c.executescript((DATA / "old-database.sql").read_text()); c.commit()
        c.row_factory = sqlite3.Row; self.was = {t: [dict(r) for r in c.execute(f"SELECT * FROM {t}")] for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite%'").fetchall()}; c.close()

    def test_nothing_is_lost_or_changed(self):
        T.init(); c = sqlite3.connect(T.DB_PATH); c.row_factory = sqlite3.Row   # (a second start changes nothing either)
        self.assertGreaterEqual(sum(bool(v) for v in self.was.values()), 14, "the old database has something in nearly every table")
        for t, rows in self.was.items():
            now = [dict(r) for r in c.execute(f"SELECT * FROM {t}")]
            if t == "settings": now = [r for r in now if r["key"] in {x["key"] for x in rows}]
            self.assertEqual([{k: r[k] for k in w} for r, w in zip(now, rows)], rows, t); self.assertEqual(len(now), len(rows), t)
        c.close()

    def test_it_goes_on_as_before(self):
        s = self.ok("GET", "/api/state"); x = s["settings"]; old = {r["key"]: json.loads(r["value"]) for r in self.was["settings"]}
        self.assertEqual((x["setup_done"], x["time_off"], x["leave_unit"], x["sick"], x["onsite"], x["land_and_work"], x["wfh_travel"]), (True, "accrual", "hours", True, True, True, True)); self.assertEqual([x[k] for k in ("pto_balance", "sick_balance", "pto_per_year", "sick_reset_date", "home_airports", "passport_expires")], [old[k] for k in ("pto_balance", "sick_balance", "pto_per_year", "sick_reset_date", "home_airports", "passport_expires")])
        self.assertEqual((x["home"], x["currency"], x["leave_name"], x["points"]["balance"], x["points"]["program"]), (None, "USD", "Time off", 41000, ""))      # neutral, until somebody says more; what was typed in is kept
        t = {t["name"]: t for t in s["trips"]}; a = t["Lisbon: spring"]; self.assertEqual((a["type"], a["own_type"], a["hotels"][0]["portal_cash"], a["hotels"][0]["portal_note"], a["portal_flight"]["cash"]), ("week", "", 310, "with breakfast", 420)); self.assertEqual((a["likes"]["stays"]["budget_max"], a["likes"]["stays"]["stars_min"]), (180, 4))
        self.assertEqual((a["notes"], len(a["bookings"]), a["pack"]["done"], a["prep"]["packing"][0]["items"][0]["item"], a["brief"]["places"][0]["name"]), ("Bring a hat.", 1, 1, "Socks", "Bar Azul")); self.assertEqual({i["title"]: i["type"] for i in s["ideas"]}, {"Short one": "long-weekend", "Long one": "week", "Very long one": "two-weeks"})
        self.assertEqual((a["fares"], a["itinerary"]["direct_usd"], len(s["visited"]), len(s["onsite"])), (a["fares"], 402, 1, 1)); self.ok("PUT", f"/api/trips/{a['id']}", {"notes": "Bring two."}); self.ok("PUT", f"/api/hotels/{a['hotels'][0]['id']}", {[r for r in self.was["hotels"][0] if r.endswith("_cash")][0]: 300}); self.assertEqual(self.ok("GET", "/api/state")["trips"][0]["hotels"][0]["portal_cash"], 300)   # a phone from before still says the old name


if __name__ == "__main__":
    unittest.main()
