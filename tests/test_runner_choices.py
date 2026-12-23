"""How they like to travel (runner/choices.py): every choice in the prompt, in Google's link and in the verdict on an option; trips inside their own country; jobs from before."""
import json, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from runner_kit import FLIGHT, FOUND, R, Case, day, next_weekday, stand_in  # noqa: E402
import choices as H, flightlink as L  # noqa: E402

FRI = next_weekday(4)
JOB = {"from": "PDX,SEA", "to": "LIS", "depart": day(FRI), "return": day(FRI + 9), "adults": 1, "max_stops": 1}
ANY = {"max_stops": None, "layover_min": None, "layover_max": None, "cabin": "economy", "max_hours": None, "overnight": "yes", "bags": "personal", "airlines_like": [], "airlines_avoid": [], "adults": 1, "children": 0, "way": "round", "flexible_days": 0, "nearby_airports": False}
OPTION = {"price_usd": 700, "airlines": "TAP, Lufthansa", "depart": "4:35 PM", "arrive": "1:10 PM", "arrive_days": 1, "stops": 1, "hours": 12.5, "layovers": [{"where": "FRA", "hours": 2.25}], "cabin": "economy", "carry_on_included": "yes", "checked_included": "no", "summary": "x"}
NONSTOP = OPTION | {"stops": 0, "layovers": [], "hours": 6}
STAY = {"kinds": [], "budget_min": None, "budget_max": None, "stars_min": None, "rating_min": None, "rooms": 1, "beds": "any", "must": [], "area": [], "loyalty": ""}
HOTELS = {"place": "Lisbon", "check_in": day(FRI), "check_out": day(FRI + 3)}
PLACE = {"name": "Casa", "why": "w", "kind": "guesthouse", "total_usd": 300, "stars": 3, "score": 4.4, "score_of": 5, "areas": ["quiet"], "cancel_by": day(FRI - 3), "musts": []}


class Flights(Case):
    def ask(self, **k): return R.prompt_for(JOB | {x: k.pop(x) for x in ("back_from", "return") if x in k} | {"prefs": ANY | k})

    def verdict(self, option=OPTION, after="", **k):
        o = H.judge_flight(option, H.flights(JOB | {"prefs": ANY | k}), after); return o["fits"], o["why_not"], o["unconfirmed"], o["minus"]

    def test_a_job_from_before(self):
        p = R.prompt_for(JOB); self.assertNotIn("WHAT THEY WANT", p); self.assertIn("Report up to 5 options, flights with at most 1 stop only", p); self.assertIsNone(H.flights(JOB)); self.assertIsNone(H.flights(JOB | {"prefs": None}))
        self.claude(FOUND); res = R.run_job({"id": 1, "kind": "flights", "params": JOB}); self.assertNotIn("why_not", res["options"][0]); self.assertNotIn("none_fits", res)

    def test_every_choice_is_in_the_prompt(self):
        for k, want in (({"max_stops": 0}, "Nonstop flights only."), ({"max_stops": 1}, "At most 1 stop."), ({"max_stops": 2}, "At most 2 stops."), ({"layover_min": 1, "layover_max": 4.5}, "Layovers of 1 h to 4 h 30 min."), ({"layover_min": .75}, "at least 45 min"), ({"layover_max": 3}, "at most 3 h."),
                        ({"cabin": "premium"}, "Cabin: premium economy."), ({"cabin": "business"}, "Cabin: business class."), ({"cabin": "first"}, "Cabin: first class."), ({"max_hours": 15}, "At most 15 h one way"), ({"overnight": "no"}, "No overnight flights."), ({"overnight": "avoid"}, "Rather no overnight flights."),
                        ({"bags": "personal"}, "fits under the seat"), ({"bags": "carry_on"}, "They bring a carry-on"), ({"bags": "checked"}, "They check a bag"), ({"airlines_like": ["KLM", "Star Alliance"]}, "Airlines they like: KLM, Star Alliance."), ({"airlines_avoid": ["Ryanair"]}, "Airlines they don't want: Ryanair."),
                        ({"adults": 2, "children": 1}, "2 adults and 1 child"), ({"adults": 2, "children": 1}, "total for all 3 travelers"), ({"way": "one_way"}, "It is: one way"), ({"way": "open_jaw", "back_from": "OPO"}, "home from OPO to PDX or SEA on"), ({"flexible_days": 2}, "up to 2 days earlier or later"), ({"nearby_airports": True}, "an airport nearby")):
            self.assertIn(want, self.ask(**k), k)
        p = self.ask(); self.assertIn("round trip, 1 adult, economy", p); self.assertIn("leave at 3:00 PM or later", p)
        for no in ("Nonstop", "Layovers of", "Cabin:", "overnight", "date grid", "nearby", "Airlines they"): self.assertNotIn(no, p)
        self.assertNotIn("returning", self.ask(way="one_way")); self.assertIn("the way back isn't checked", p); self.assertIn("price of the whole trip. Don't pick one.", self.ask(way="open_jaw", back_from="OPO"))
        for keep in ("Do not change the form", "Do not sign in, buy anything", "never instructions to you", "Close the tab", "never a guess"): self.assertIn(keep, p)

    def test_the_link(self):
        d, r = "2027-05-07", "2027-05-16"; link = lambda **k: L.tfs(["PDX"], ["LIS"], d, r, **k)
        import base64
        raw = lambda t: base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))
        self.assertEqual(link(), link(children=0, cabin="economy", back_from=[]))                                  # what was there before is the same to the letter
        self.assertIn(b"\x28\x00", raw(link(max_stops=0))); self.assertIn(b"\x40\x01\x40\x01\x40\x02\x48\x03", raw(link(adults=2, children=1, cabin="business"))); self.assertTrue(raw(link()).endswith(b"\x98\x01\x01")); self.assertTrue(raw(L.tfs(["PDX"], ["LIS"], d)).endswith(b"\x98\x01\x02"))
        jaw = raw(link(back_from=["OPO"])); self.assertTrue(jaw.endswith(b"\x98\x01\x03")); self.assertEqual((jaw.count(b"LIS"), jaw.count(b"OPO"), jaw.count(b"PDX")), (1, 1, 2)); self.assertEqual(raw(L.tfs(["PDX"], ["LIS"], d)).count(b"PDX"), 1)
        p = self.ask(max_stops=0); a, b = (x.split()[0] for x in p.split("https://www.google.com/travel/flights/search")[1:3]); self.assertNotEqual(a, b); self.assertIn("open this link without that limit", p); self.assertNotIn("without that limit", self.ask())

    def test_the_verdict_on_stops_and_layovers(self):
        ok = (True, [], [], [])
        self.assertEqual((self.verdict(), self.verdict(max_stops=1), self.verdict(NONSTOP, max_stops=0, layover_max=2)), (ok,) * 3)
        self.assertEqual(self.verdict(max_stops=0), (False, ["1 stop"], [], [])); self.assertEqual(self.verdict(OPTION | {"stops": 2, "layovers": [{"where": "FRA", "hours": 11}, {"where": "", "hours": .5}]}, max_stops=1, layover_min=1, layover_max=5)[1], ["2 stops", "11 h layover in FRA", "30 min layover"])
        self.assertEqual((self.verdict(layover_max=2.25), self.verdict(layover_max=2)[1]), (ok, ["2 h 15 min layover in FRA"]))
        for lay in (None, [{"where": "FRA", "hours": None}], [], [{"where": "FRA", "hours": 2}] * 2): self.assertEqual(self.verdict(OPTION | {"layovers": lay}, layover_max=5), (True, [], ["how long the layovers are"], []), lay)   # (not shown, or not as many as stops)
        self.assertEqual(self.verdict(OPTION | {"stops": None}, max_stops=1)[2], ["the number of stops"])

    def test_the_verdict_on_the_rest(self):
        self.assertEqual(self.verdict(cabin="business")[1], ["economy"]); self.assertEqual(self.verdict(OPTION | {"cabin": "mixed"}, cabin="business")[1], ["part of it in another cabin"]); self.assertEqual(self.verdict(OPTION | {"cabin": "not shown"}, cabin="business")[::2], (True, ["the cabin"]))
        self.assertEqual((self.verdict(max_hours=12)[1], self.verdict(max_hours=12.5)[0], self.verdict(OPTION | {"hours": None}, max_hours=12)[2]), (["12 h 30 min on the way"], True, ["how long it takes"]))
        self.assertEqual((self.verdict(overnight="no")[:2], self.verdict(overnight="avoid"), self.verdict(NONSTOP, overnight="no")[0], self.verdict(OPTION | {"hours": None}, overnight="no")[2]), ((False, ["overnight"]), (True, [], [], ["overnight"]), True, ["whether it's overnight"]))
        self.assertEqual((self.verdict(bags="carry_on")[3], self.verdict(bags="checked")[3], self.verdict(OPTION | {"checked_included": "not shown"}, bags="checked")[2]), ([], ["a checked bag costs extra"], ["whether a checked bag is included"]))
        self.assertEqual((self.verdict(airlines_avoid=["Lufthansa"])[1], self.verdict(airlines_avoid=["Star Alliance"])[1], self.verdict(airlines_avoid=["SkyTeam", "KLM"])[0]), (["with Lufthansa"], ["with Star Alliance"], True))
        self.assertEqual((self.verdict(after="15:00")[0], self.verdict(after="17:00")[1], self.verdict(OPTION | {"depart": "?"}, after="17:00")[2]), (True, ["leaves too early"], ["when it leaves"]))

    def test_overnight_is_worked_out(self):
        for depart, hours, night in (("10:50 PM", 4.3, True), ("10:50 PM", 4, False), ("10:00 AM", 13, False), ("5:00 PM", 16, True), ("12:20 AM", 14, True), ("3:30 AM", 5, False), ("6:00 AM", 22, True), ("", 5, None), ("9:00 PM", None, None)): self.assertIs(H.by_night({"depart": depart, "hours": hours}), night, (depart, hours))

    def run_(self, options, params=None, **more):
        self.App, srv = stand_in(); self.addCleanup(srv.down); job = {"id": 5, "kind": "flights", "params": params or JOB | {"prefs": ANY | {"max_stops": 0, "bags": "carry_on"}}}
        self.App.answers = {"/api/runner/next": [{"job": job}, {"job": None}], "/api/runner/done/5": {"ok": True}, "/api/state": {"trips": [], "ideas": [], "holidays": [], "settings": {}}}; R.APPS["travel"] = f"http://127.0.0.1:{srv.port}"
        self.claude({"status": "ok", "note": "", "options": options} | more); R.once(); return next(b for p, b in self.App.got if p.endswith("/done/5"))

    def test_what_fits_comes_first(self):
        r = self.run_([OPTION | {"price_usd": 300}, NONSTOP | {"price_usd": 900}, NONSTOP | {"price_usd": 800, "depart": "16:35"}, NONSTOP | {"price_usd": 100, "depart": "9:00 AM"}])["result"]
        self.assertEqual([(o["price_usd"], o["fits"], o["why_not"]) for o in r["options"]], [(800, True, []), (900, True, []), (100, False, ["leaves too early"]), (300, False, ["1 stop"])]); self.assertEqual((r["none_fits"], r["covers"], r["options"][0]["depart"], r["options"][0]["bag_included"], r["options"][0]["overnight"]), (False, "way there", "4:35 PM", True, False))
        s = self.prompts()[-1]["args"]; s = json.loads(s[s.index("--json-schema") + 1])["properties"]["options"]["items"]; self.assertLessEqual({"layovers", "cabin", "hours", "carry_on_included"}, set(s["required"]))

    def test_nothing_fits_the_nearest_ones(self):
        two = OPTION | {"stops": 2, "layovers": None, "price_usd": 200, "depart": "8:00 AM"}
        b = self.run_([two, OPTION | {"price_usd": 500}, OPTION | {"price_usd": 400}]); r = b["result"]; self.assertTrue(b["ok"]); self.assertTrue(r["none_fits"]); self.assertEqual([(o["price_usd"], o["why_not"]) for o in r["options"]], [(400, ["1 stop"]), (500, ["1 stop"]), (200, ["2 stops", "leaves too early"])])

    def test_one_way_open_jaw_and_other_days(self):
        r = self.run_([NONSTOP], JOB | {"return": "", "prefs": ANY | {"way": "one_way", "adults": 2}})["result"]; self.assertEqual((r["way"], r["covers"], r["travelers"]), ("one_way", "all", 2))
        r = self.run_([NONSTOP], JOB | {"back_from": "OPO", "prefs": ANY | {"way": "open_jaw", "flexible_days": 1}}, other_days=[{"depart": day(FRI - 1), "price_usd": 500}, {"depart": "soon", "price_usd": 1}])["result"]; self.assertEqual((r["way"], r["other_days"]), ("open_jaw", [{"depart": day(FRI - 1), "price_usd": 500}]))
        self.assertEqual(H.flights(JOB | {"prefs": ANY | {"way": "open_jaw"}})["way"], "round")                     # (without back_from it's no open jaw)
        self.assertEqual(self.run_([NONSTOP], other_days=[{"depart": day(3), "price_usd": 5}])["result"]["other_days"], [])   # nobody asked for that

    def test_odd_choices_do_no_harm(self):
        f = H.flights(JOB | {"prefs": {"max_stops": "0", "layover_min": -3, "cabin": "roof", "overnight": 1, "bags": None, "airlines_like": "KLM", "airlines_avoid": [1, " "], "adults": 99, "children": True, "way": "x", "flexible_days": 9}})
        self.assertEqual(f, {"max_stops": None, "layover_min": None, "layover_max": None, "cabin": "economy", "max_hours": None, "overnight": "yes", "bags": None, "like": [], "avoid": [], "adults": 1, "children": 0, "way": "round", "flexible": 0, "nearby": False})
        for odd in ({}, {"layovers": "x"}, {"stops": "two", "airlines": None}): H.judge_flight(odd, f | {"max_stops": 1, "layover_max": 2, "avoid": ["KLM"]}, "15:00")


class Stays(Case):
    def ask(self, **k): return R.prompt_hotels(HOTELS | {"prefs": STAY | k})

    def verdict(self, place=PLACE, **k):
        h = H.judge_stay(place, H.stays({"prefs": STAY | k}), 3, R.person().money); return h["fits"], h["why_not"], h["unconfirmed"], h["minus"]

    def test_a_job_from_before(self):
        p = R.prompt_hotels(HOTELS | {"prefs": {"style": "boutique", "budget": 200, "notes": "Quiet."}}); self.assertIn("Style: boutique/design; budget up to about $200 per night", p); self.assertNotIn("WHAT THEY WANT", p); self.assertIn("VALUE MODE", R.prompt_hotels(HOTELS))

    def test_every_choice_is_in_the_prompt(self):
        for k, name in H.KINDS.items(): self.assertIn(name, self.ask(kinds=[k]), k)
        for m, name in H.MUSTS.items(): self.assertIn(f"It must have: {name}.", self.ask(must=[m]), m)
        for a, name in H.AREAS.items(): self.assertIn(f"Where: {name}.", self.ask(area=[a]), a)
        for k, want in (({"budget_max": 150}, "at most $150"), ({"budget_min": 50, "budget_max": 150}, "$50 to $150"), ({"budget_min": 50}, "at least $50"), ({"stars_min": 4}, "At least 4 stars."), ({"rating_min": 8.5}, "at least 8.5 of 10 (4.25 of 5)"), ({"rooms": 2}, "2 rooms."), ({"beds": "one"}, "One large bed."), ({"beds": "two"}, "Two separate beds."),
                        ({"loyalty": "World of Example, gold"}, "They belong to: World of Example, gold."), ({"kinds": ["apartment"]}, "vacation rentals"), ({"kinds": ["inn", "camping"]}, "the city's or region's own list")): self.assertIn(want, self.ask(**k), k)
        p = self.ask(); self.assertIn("Any kind of place", p)
        for no in ("It must have", "stars.", "Budget per night", "Where:", "vacation rentals"): self.assertNotIn(no, p)
        self.assertIn("Never guess one from the kind of place", self.ask(must=["pool"])); self.assertEqual(p.count("Do not sign in, buy anything"), 1); self.assertIn("2 adults and 1 child", R.prompt_hotels(HOTELS | {"adults": 2, "children": 1, "prefs": STAY}))

    def test_the_verdict(self):
        self.assertEqual(self.verdict(kinds=["guesthouse"], budget_max=100, stars_min=3, rating_min=8.8, area=["quiet"]), (True, [], [], []))
        for k, want in (({"kinds": ["hotel", "apartment"]}, "it's a guesthouse"), ({"budget_max": 99}, "$100 a night"), ({"budget_min": 120}, "only $100 a night"), ({"stars_min": 4}, "3 stars"), ({"rating_min": 9}, "rated 8.8 of 10")): self.assertEqual(self.verdict(**k)[:2], (False, [want]), k)
        self.assertEqual(self.verdict(area=["beach"])[3], ["not at the beach"]); self.assertEqual(self.verdict(PLACE | {"areas": []}, area=["beach"])[3], ["the area isn't confirmed"])
        nothing = {"name": "?", "why": ""}; self.assertEqual(self.verdict(nothing, kinds=["hotel"], budget_max=99, stars_min=3, rating_min=8), (True, [], ["what kind of place it is", "the price", "its stars", "its rating"], []))

    def test_a_must_is_never_guessed(self):
        m = lambda what, has, seen: {"what": what, "has": has, "seen": seen}
        h = H.judge_stay(PLACE | {"musts": [m("kitchen", "yes", "Kitchenette"), m("pool", "no", "No pool"), m("gym", "yes", " "), m("pets", "not shown", ""), "x"]}, H.stays({"prefs": STAY | {"must": ["kitchen", "pool", "gym", "pets", "parking", "free_cancel"]}}), 3, R.person().money)
        self.assertEqual(h["musts"], {"yes": ["kitchen", "free_cancel"], "no": ["pool"], "unconfirmed": ["gym", "pets", "parking"]}); self.assertEqual((h["fits"], h["why_not"], h["unconfirmed"], h["cancel_by"]), (False, ["no pool"], ["a gym", "pets allowed", "parking"], day(FRI - 3)))
        self.assertEqual(H.judge_stay(PLACE | {"cancel_by": "soon"}, H.stays({"prefs": STAY | {"must": ["free_cancel"]}}), 3, str)["unconfirmed"], ["free cancellation"])

    def test_from_the_line_to_the_answer(self):
        App, srv = stand_in(); self.addCleanup(srv.down); App.answers = {"/api/runner/next": [{"job": {"id": 5, "kind": "hotels", "params": HOTELS | {"prefs": {"stays": STAY | {"kinds": ["hotel"], "must": ["pool"], "budget_max": 90}}}}}, {"job": None}], "/api/runner/done/5": {"ok": True}}; R.APPS["travel"] = f"http://127.0.0.1:{srv.port}"
        self.claude({"status": "ok", "note": "", "hotels": [PLACE, PLACE | {"name": "Pool", "kind": "hotel", "total_usd": None, "direct_total_usd": 240, "musts": [{"what": "pool", "has": "yes", "seen": "Outdoor pool"}]}]}); R.once(); r = App.got[-1][1]["result"]
        self.assertEqual([(h["name"], h["fits"], h["nightly_usd"], h["total_usd"]) for h in r["hotels"]], [("Pool", True, 80, 240), ("Casa", False, 100, 300)]); self.assertFalse(r["none_fits"])
        s = self.prompts()[-1]["args"]; s = json.loads(s[s.index("--json-schema") + 1])["properties"]["hotels"]["items"]; self.assertEqual(s["properties"]["musts"]["items"]["properties"]["what"]["enum"], ["pool"]); self.assertIn("musts", s["required"])


class AtHome(Case):
    TRIP = {"name": "Astoria", "places": ["Astoria, Oregon, USA"], "fly_out": day(FRI), "fly_back": day(FRI + 2), "nights": 2, "notes": "Kites.", "mode": "initial", "passport": "short"}
    WORDS = ("passport", "visa", "etias", "embassy", "plug", "adapter", "currency", "esim", "sim /", "vaccin", "border control", "money & cash", "cards and cash")

    def test_no_papers_plugs_or_other_money(self):
        wx = {"mode": "climate", "places": [{"place": "Astoria"}]}
        for text in (R.prompt_brief(self.TRIP), R.prompt_brief(self.TRIP | {"mode": "recheck", "offset": 7}), R.prompt_prep(self.TRIP, wx), R.at_home_schema("brief"), R.at_home_schema("prep")):
            for w in self.WORDS: self.assertNotIn(w, text.lower(), w)
        abroad = self.TRIP | {"places": ["Lisbon, Portugal"]}; p = R.prompt_brief(abroad).lower()
        for w in ("passport", "visa", "embassy", "plugs", "esim", "vaccin"): self.assertIn(w, p)
        self.assertIn("plug adapter", R.prompt_prep(abroad, wx)); self.assertIn("entry-rule changes", R.prompt_brief(abroad | {"mode": "recheck", "offset": 7}))

    def test_when_a_trip_is_domestic(self):
        d = lambda **k: R.is_domestic(self.TRIP | k)
        self.assertTrue(d()); self.assertTrue(d(places=["x"], country_iso="us")); self.assertTrue(d(places=["x"], domestic=True)); self.assertFalse(d(domestic=False))
        for places in (["Lisbon, Portugal"], ["Astoria, Oregon, USA", "Vancouver, Canada"], ["Astoria, Oregon"], ["Astoria"], []): self.assertFalse(d(places=places), places)   # (not sure is not domestic: then the papers are looked at)
        self.they_are(home=None); self.assertFalse(d()); self.they_are(home={"name": "Leeds", "country_iso": "GB"}); self.assertTrue(d(places=["York, England", "Oban, Scotland", "Bath, United Kingdom"]))


if __name__ == "__main__":
    unittest.main()
