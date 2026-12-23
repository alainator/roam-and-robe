"""Trip ideas for days the app worked out (the job kind `ideas`, runner/research.py): by plane, train or car, with and without a browser. The travel app is a stand-in that follows the contract."""
import copy, json, os, sys, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from runner_kit import R, Case, stand_in  # noqa: E402
import research as Q  # noqa: E402

WEEKEND = {"id": "weekend", "name": "Weekend", "on": True, "nights_min": 1, "nights_max": 2, "max_leave": 0, "only_holidays": False, "start_days": [4, 5], "reach": {"max_hours": 3, "where": "any"}, "by": ["plane", "train", "car"], "per_year": 6}
WINDOWS = [{"start": "2027-05-08", "end": "2027-05-09", "fly_out": "2027-05-07", "fly_back": "2027-05-09", "leave_days": 0}, {"start": "2027-05-15", "end": "2027-05-16", "fly_out": "2027-05-15", "fly_back": "2027-05-16", "leave_days": 0}]
PARAMS = {"type": WEEKEND, "windows": WINDOWS, "how_many": 3, "where": "", "by": "", "visited": ["Lisbon"], "countries": ["PRT"], "existing": ["Oaxaca: radishes"], "taste": "Ideas they skipped, so nothing much like these: a cruise.\n"}
IDEA = {"window": 0, "by": "train", "hours": 2.5, "title": "Kite days", "place": "Astoria, Oregon", "country_iso": "USA", "fly_into": "", "getting_there": "The 5:10 PM bus from Union Station.", "cost_note": "About $40.", "event_name": "Kite days",
        "event_summary": "Kites.", "event_from": "2027-05-08", "event_to": "2027-05-09", "date_status": "official", "official_url": "https://kites.example/", "why": "Wind.", "sources": [{"title": "Kites", "url": "https://kites.example/"}, {"title": "x", "url": "javascript:x"}]}
ANSWER = {"status": "ok", "note": "", "ideas": [IDEA]}
PREFS = {"flights": {"max_stops": 0, "cabin": "premium", "max_hours": 5, "adults": 2, "children": 1}, "stays": {"kinds": ["apartment"], "budget_max": 150, "must": ["kitchen"], "area": ["quiet"]}}


class Ideas(Case):
    def setUp(self):
        super().setUp(); self.queue = []; self.App, srv = stand_in(); self.addCleanup(srv.down)
        self.App.answers = {"/api/runner/reset": {"reset": 0}, "/api/runner/next": lambda b: {"job": self.queue.pop(0) if self.queue else None}, "/api/runner/done/5": {"ok": True}, "/healthz": {"ok": True}}
        R.APPS["travel"] = f"http://127.0.0.1:{srv.port}"

    def run_(self, answer=ANSWER, **p):
        self.App.got.clear(); self.claude(answer); self.queue.append({"id": 5, "kind": "ideas", "params": copy.deepcopy(PARAMS) | p}); self.assertTrue(R.once())
        return next(b for path, b in self.App.got if path == "/api/runner/done/5")

    def test_from_the_line_to_the_answer(self):
        b = self.run_(); self.assertTrue(b["ok"], b); i, = b["result"]["ideas"]
        self.assertEqual((i["window"], i["window_start"], i["window_end"], i["fly_out"], i["fly_back"], i["by"], i["hours"], i["fly_into"], i["date_status"], i["cost_note"]), (0, "2027-05-08", "2027-05-09", "2027-05-07", "2027-05-09", "train", 2.5, "", "official", "About $40."))
        self.assertEqual(i["sources"], [{"title": "Kites", "url": "https://kites.example/"}]); self.assertEqual(self.pushes, [("1 new trip idea", "Kite days.", R.ROAM_URL + "#ideas")]); self.assertEqual(R.checks_today(), 1); self.assertNotIn("fits", i)
        a = self.prompts()[0]; self.assertEqual((a["args"][a["args"].index("--tools") + 1], a["args"][a["args"].index("--allowedTools") + 1]), ("", "mcp__browser")); self.assertEqual(a["args"][a["args"].index("--max-budget-usd") + 1], "6")
        for x in ("THE TRIP: Weekend, 1 to 2 nights, from Portland. At most about 3 hours one way.", "WINDOW 0: leave Fri May 7, 2027 after work (15:00), back Sun May 9, 2027, 2 nights", "WINDOW 1: leave Sat May 15, 2027, back Sun May 16, 2027, 1 night;", "plane from PDX or SEA", "train from Portland", "car from Portland",
                  "up to 3 ideas, each for another place", "been to (suggest one of these only when something special is on there on exactly these days): Lisbon.", "Oaxaca: radishes", "nothing much like these: a cruise"): self.assertIn(x, a["prompt"])

    def test_what_isnt_what_was_asked_for_stays_out(self):
        bad = [{"window": 7}, {"window": True}, {"window": None}, {"by": "plane"}, {"hours": 9}, {"title": " "}, {"country_iso": "CAN"}]
        for change in bad:
            b = self.run_(ANSWER | {"ideas": [IDEA | change]}, by="train", type=WEEKEND | {"reach": {"max_hours": 3, "where": "home_country"}}); self.assertEqual((b["ok"], b["error"]), (False, "Nothing that fits was found for these days."), change)
        b = self.run_(ANSWER | {"ideas": [IDEA | bad[0], IDEA, "x"]}); self.assertEqual(len(b["result"]["ideas"]), 1)
        self.assertEqual(self.run_({"status": "none", "note": "Everything is closed in May.", "ideas": []})["error"], "Everything is closed in May.")

    def test_domestic_or_international(self):
        ask = lambda where: Q.prompt(PARAMS | {"type": WEEKEND | {"reach": {"where": where}}}, R.person())
        self.assertIn("It is inside their own country (the United States).", ask("home_country")); self.assertIn("It is in another country than their own (the United States).", ask("abroad")); self.assertIn("It is at home or abroad.", ask("any"))
        self.assertFalse(self.run_(type=WEEKEND | {"reach": {"where": "abroad"}})["ok"]); self.assertTrue(self.run_(ANSWER | {"ideas": [IDEA | {"country_iso": "CAN"}]}, type=WEEKEND | {"reach": {"where": "abroad"}})["ok"])

    def test_by_plane(self):
        i, = self.run_(ANSWER | {"ideas": [IDEA | {"by": "plane", "fly_into": "yvr, YXX yvr Vancouver", "country_iso": "ca"}]})["result"]["ideas"]; self.assertEqual((i["fly_into"], i["country_iso"]), ("YVR,YXX", "CAN"))
        self.assertNotIn("WINDOW 1", Q.prompt(PARAMS | {"windows": WINDOWS[:1]}, R.person())); self.assertIn("in their words: “the coast”", Q.prompt(PARAMS | {"where": "the coast"}, R.person()))

    def test_how_they_like_to_travel(self):
        p = Q.prompt(PARAMS | {"prefs": PREFS}, R.person())
        for x in ("When they fly: Nonstop flights only. Cabin: premium economy. At most 5 h one way", "Where they stay: Kind of place: an apartment. Budget per night for all of them together, incl. taxes: at most $150. It must have: a kitchen. Where: in a quiet area.", "2 adults and 1 child travel together.", "don't guess"): self.assertIn(x, p)
        self.assertNotIn("When they fly", Q.prompt(PARAMS | {"prefs": PREFS, "by": "car"}, R.person())); self.assertNotIn("When they fly", Q.prompt(PARAMS, R.person()))
        fly = IDEA | {"by": "plane", "fly_into": "YVR"}
        for stops, hours, want in ((0, 1, (True, [], [])), (1, 1, (False, ["1 stop"], [])), (None, 1, (True, [], ["the number of stops"]))):
            i, = self.run_(ANSWER | {"ideas": [fly | {"stops": stops, "hours": hours}]}, prefs=PREFS)["result"]["ideas"]; self.assertEqual((i["fits"], i["why_not"], i["unconfirmed"]), want)
        i, = self.run_(ANSWER | {"ideas": [fly | {"stops": 0, "hours": 6}]}, prefs=PREFS, type=WEEKEND | {"reach": {}})["result"]["ideas"]; self.assertEqual(i["why_not"], ["6 h on the way"])
        self.assertNotIn("fits", self.run_(prefs=PREFS)["result"]["ideas"][0])                                     # (by train)

    def test_last_years_date_and_an_official_one_without_a_page(self):
        i, = self.run_(ANSWER | {"ideas": [IDEA | {"event_from": "2026-05-09", "event_to": "2026-05-10"}]})["result"]["ideas"]; self.assertEqual((i["date_status"], i["event_from"]), ("open", "")); self.assertIn("Only for 2026 so far", i["date_note"])
        i, = self.run_(ANSWER | {"ideas": [IDEA | {"official_url": "http://x"}]})["result"]["ideas"]; self.assertEqual((i["date_status"], i["official_url"]), ("rule", ""))

    def test_without_a_browser_nothing_is_looked_up(self):
        with mock.patch.object(R, "BROWSER", ""), mock.patch.object(R, "WEB_SEARCH", False): b = self.run_()
        i, = b["result"]["ideas"]; self.assertEqual((i["date_status"], i["official_url"], i["sources"]), ("rule", "", [])); self.assertIn("nobody looked these up", b["result"]["note"])
        a = self.prompts()[0]; self.assertNotIn("--allowedTools", a["args"]); self.assertEqual(a["args"][a["args"].index("--tools") + 1], ""); self.assertIn("You have no browser", a["prompt"]); self.assertNotIn("official only when", a["prompt"])

    def test_only_a_web_search(self):
        """Without a browser: Claude's own search and nothing that opens an address; nothing found that way counts as official or as a must that's met."""
        with mock.patch.object(R, "BROWSER", ""): b = self.run_()
        i, = b["result"]["ideas"]; self.assertEqual((i["date_status"], i["official_url"]), ("rule", "")); self.assertIn("nobody opened the pages", b["result"]["note"])
        a = self.prompts()[0]; self.assertEqual([a["args"][a["args"].index(k) + 1] for k in ("--tools", "--allowedTools")], ["WebSearch", "WebSearch"]); self.assertNotIn("mcp__browser", " ".join(a["args"][3:])); self.assertIn("never put anything about the traveler into a search", a["prompt"]); self.assertNotIn("official only when", a["prompt"])

    def test_no_home_and_no_days(self):
        self.they_are(home=None, airports=[]); self.assertIn("where you live", self.run_()["error"]); self.they_are(); self.assertEqual(self.run_(windows=[])["error"], "There are no days to look at."); self.assertEqual(self.prompts(), [])

    def test_the_form_of_the_answer(self):
        s = json.loads(Q.schema(PARAMS | {"by": ["train", "car"]})); i = s["properties"]["ideas"]; self.assertEqual((i["maxItems"], i["items"]["properties"]["by"]["enum"], i["items"]["properties"]["window"]["maximum"]), (3, ["train", "car"], 1))
        self.assertLessEqual({"window", "by", "hours", "cost_note", "getting_there"}, set(i["items"]["required"])); self.assertNotIn("window_start", i["items"]["properties"])
        self.assertLessEqual(set(i["items"]["required"]), set(i["items"]["properties"])); off = json.loads(Q.schema(PARAMS, False))["properties"]["ideas"]["items"]; self.assertNotIn("sources", off["required"]); self.assertNotIn("official", off["properties"]["date_status"]["enum"])
        for n, want in ((None, 2), (9, 4), (1, 1), (0, 2), ("x", 2)): self.assertEqual(Q.how_many({"how_many": n}), want)


if __name__ == "__main__":
    unittest.main()
