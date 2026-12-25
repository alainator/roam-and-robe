"""The runner's loop: no check gets stuck, no finished answer is lost, one that can't run now waits, and they hear what matters (runner/runner.py)."""
import json, os, socket, sys, time, unittest, urllib.error
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import runner_kit as K  # noqa: E402
from runner_kit import FLIGHT, FOUND, LINK, R, TMP, Case, Wardrobe, day  # noqa: E402

LIMIT = {"exit": 1, "said": "You've hit your usage limit · resets 3pm (America/Los_Angeles)"}


class Loop(Case):
    def restart(self):   # the runner starts again
        R.KNOWS.clear(); R.PAUSE.update(until=0.0, cap=0.0)

    def later(self):   # the pause is over
        R.PAUSE["until"] = 0.0

    # ---- nothing gets stuck, nothing is lost
    def test_a_check_works(self):
        self.claude(FOUND); j = self.flights()
        self.assertTrue(R.once())
        j, call = self.jobs()[0], self.prompts()[0]
        self.assertEqual((j["status"], j["result"]["options"][0]["price_usd"], j["error"]), ("done", 700, ""))
        self.assertIn("checked_at", j["result"]["_meta"])
        self.assertEqual((call["args"][call["args"].index("--tools") + 1], call["args"][call["args"].index("--allowedTools") + 1], call["cwd"]), ("", "mcp__browser", str(TMP / "work")))
        self.assertFalse(R.once()); self.assertEqual((R.checks_today(), list((TMP / "outbox").iterdir())), (1, []))

    def test_an_interrupted_check_is_done_after_a_restart(self):
        self.claude(FOUND); self.flights(); Wardrobe.jobs = [{"id": 7, "kind": "find", "params": {"query": "olive pants"}, "status": "running"}]
        R.take("travel")                                      # ... and the power goes
        self.assertEqual(self.jobs()[0]["status"], "running")
        self.restart(); self.assertTrue(R.once())
        self.assertEqual(self.jobs()[0]["status"], "done")
        R.take("wardrobe"); self.assertEqual(Wardrobe.jobs[0]["status"], "running")   # handed out again, too

    def test_a_check_that_was_interrupted_twice_stops(self):
        self.flights(); R.take("travel"); self.restart(); R.take("travel"); self.restart()
        self.assertFalse(R.once())
        self.assertIn("interrupted twice", self.jobs()[0]["error"])

    def test_the_app_goes_away_while_claude_works(self):
        tid = self.trip(); self.edit("UPDATE trips SET itinerary_url=? WHERE id=?", LINK, tid)
        self.job("itinerary", result={"status": "ok", "lowest_usd": 639, "direct_usd": 639}, params={"url": LINK}, trip=tid, days=7)
        self.app("/api/jobs", {"kind": "itinerary", "trip_id": tid})
        self.claude({"status": "ok", "lowest_usd": 560, "direct_usd": 560, "direct_seller": "United", "note": ""}, {"status": "ok", "picks": [], "note": ""})
        real = R.run_job
        with mock.patch.object(R, "run_job", lambda j: (real(j), self.travel.down())[0]):
            self.assertTrue(R.once())
        self.assertEqual((len(list((TMP / "outbox").iterdir())), self.pushes), (1, []))                      # kept, and no push before the app has it
        Wardrobe.jobs = [{"id": 1, "kind": "find", "params": {"query": "a belt"}, "status": "queued"}]
        self.assertTrue(R.once()); self.assertEqual(Wardrobe.jobs[0]["status"], "done")                      # the other app isn't held up
        self.pushes.clear(); self.restart()                                                                  # (even after a restart of the runner)
        self.travel.up(); self.assertFalse(R.once())
        self.assertEqual((self.jobs()[0]["status"], self.jobs()[0]["result"]["lowest_usd"], list((TMP / "outbox").iterdir())), ("done", 560, []))
        self.assertEqual([p[0] for p in self.pushes], ["Your flights got cheaper"])

    def test_a_check_that_got_lost_on_the_way_to_the_runner(self):
        self.claude(FOUND); self.flights(); real = R.call; R.take("wardrobe")
        lost = lambda app, path, body=None: (real(app, path, body), (_ for _ in ()).throw(TimeoutError("timed out")))[0] if path.endswith("/next") and app == "travel" else real(app, path, body)
        with mock.patch.object(R, "call", lost): self.assertFalse(R.once())
        self.assertEqual(self.jobs()[0]["status"], "running")
        self.assertTrue(R.once()); self.assertEqual(self.jobs()[0]["status"], "done")

    def test_an_answer_the_app_refuses_doesnt_hold_up_the_rest(self):
        self.claude({"status": "ok", "note": "", "options": [FLIGHT | {"summary": "x" * 150_000}]}, FOUND); a = self.flights(); b = self.flights(depart=day(38))
        with mock.patch.object(self.T.H, "body", lambda s, real=self.T.H.body: (s.rfile.read(int(s.headers["Content-Length"])), (_ for _ in ()).throw(ValueError("That's too much text.")))
                               if int(s.headers["Content-Length"]) > 100_000 else real(s)):
            R.once(); R.once()
        got = {j["id"]: j for j in self.jobs()}
        self.assertEqual((got[a]["status"], got[b]["status"]), ("error", "done")); self.assertIn("too much text", got[a]["error"])
        self.assertEqual([f.suffix for f in (TMP / "outbox").iterdir()], [".refused"])                       # still there to look at

    def test_an_answer_that_never_gets_through(self):   # no word from the app about this one, though it's there: after an hour it stops waiting for it
        self.claude(FOUND); self.flights(); real = R.call
        broken = lambda app, path, body=None: real(app, path, body) if "/done/" not in path or not (body or {}).get("ok") else (_ for _ in ()).throw(ConnectionResetError())
        with mock.patch.object(R, "call", broken):
            R.once(); f = next((TMP / "outbox").iterdir())
            R.once(); self.assertTrue(f.exists())
            os.utime(f, (time.time() - 4000,) * 2); R.once()
        self.assertEqual((f.exists(), self.jobs()[0]["status"]), (False, "error"))

    # ---- Claude is out
    def test_out_of_claude_the_checks_wait(self):
        for n in range(5): self.flights(depart=day(30 + n))
        self.claude(LIMIT)
        waits = []
        for n in range(5):
            self.assertTrue(R.once()); self.assertFalse(R.once())                                             # (nothing starts during the pause)
            waits.append(round((R.PAUSE["until"] - time.time()) / 60)); self.later()
        self.assertEqual(waits, [15, 30, 60, 120, 120])
        self.assertEqual(({j["status"] for j in self.jobs()}, R.checks_today()), ({"queued"}, 0))             # none failed, none counted
        self.assertEqual([p[0] for p in self.pushes], ["The checks aren't running"])
        self.assertEqual(self.pushes[0][1], "Claude's usage limit is reached (until 3pm). Nothing is lost, they go on by themselves when it works again.")
        self.claude(FOUND); self.assertTrue(R.once())
        self.assertEqual(([p[0] for p in self.pushes][1:], self.jobs()[-1]["status"]), (["The checks work again"], "done"))
        while R.once(): pass
        self.assertEqual((len(self.pushes), {j["status"] for j in self.jobs()}, R.checks_today()), (2, {"done"}, 5))

    def test_a_short_outage_says_nothing(self):
        self.flights(); self.claude(LIMIT, LIMIT, FOUND)
        for _ in range(3): R.once(); self.later()
        self.assertEqual((self.jobs()[0]["status"], self.pushes), ("done", []))

    def test_what_is_out(self):
        for said, say, sure in (("Invalid API key · Please run /login", "signed out", True), ("OAuth token has expired", "signed out", True), ("API Error: 529 {\"type\":\"overloaded_error\"}", "outage", True),
                                ("API Error: Unable to connect to API (ENOTFOUND)", "internet", True), ("You've hit your limit · resets Mar 3, 10am", "until Mar 3, 10am", True), ("segfault", "error", False)):
            e = R.trouble(said); self.assertIsInstance(e, R.Out, said); self.assertIn(say, str(e)); self.assertEqual(e.sure, sure)
        self.assertIsInstance(R.trouble("Prompt is too long"), R.Failed)

    def test_no_claude_no_browser(self):
        self.flights()
        with mock.patch.object(R, "CLAUDE", str(TMP / "gone")): self.assertFalse(R.once()); self.later()
        with socket.socket() as s:   # a port nobody listens on
            s.bind(("127.0.0.1", 0))
            with mock.patch.object(R, "BROWSER", f"http://127.0.0.1:{s.getsockname()[1]}/mcp"): R.READY.clear(); R.once()
        self.assertEqual((self.jobs()[0]["status"], self.prompts(), R.load(R.MEMORY)["out"]["times"]), ("queued", [], 1))

    def test_a_chrome_that_was_closed(self):
        """The connector is there, the Chrome behind it isn't: its container starts it again within a minute, else they hear about it."""
        self.flights(); self.claude(FOUND); K.Connector.up = False
        with mock.patch.object(R.time, "sleep", lambda s: setattr(K.Connector, "up", K.Connector.asked > 1)): self.assertTrue(R.once())
        self.assertEqual((self.jobs()[0]["status"], self.pushes), ("done", []))

    def test_a_chrome_that_stays_closed_is_named(self):
        self.flights(); self.claude(FOUND); K.Connector.up = False
        with mock.patch.dict(os.environ, {"CHROME_URL": "https://chrome.example"}):
            for _ in range(4): R.once(); self.later()
        self.assertEqual((self.jobs()[0]["status"], self.prompts(), len(self.pushes)), ("queued", [], 1))     # Claude isn't even asked
        self.assertEqual(self.pushes[0][1], "The Chrome for the checks is closed. Open https://chrome.example/ and start it there, or start its container again. Nothing is lost, they go on by themselves when it works again.")

    # ---- what isn't set up is off, not broken
    def test_nobody_signed_in_yet(self):
        self.flights(); (TMP / "signed-out").touch()
        for _ in range(3): self.assertFalse(R.once()); self.later(); R.PAUSE["cap"] = 0
        self.assertEqual((self.jobs()[0]["status"], self.pushes, self.prompts()), ("queued", [], []))
        (TMP / "signed-out").unlink(); R.READY.clear(); self.claude(FOUND); self.assertTrue(R.once()); self.assertEqual(self.jobs()[0]["status"], "done")

    def test_signed_out_after_it_worked(self):
        self.claude(FOUND); self.flights(); R.once(); (TMP / "signed-out").touch(); R.READY.clear(); self.flights(depart=day(38))
        for _ in range(3): self.assertFalse(R.once()); self.later(); R.PAUSE["cap"] = 0
        self.assertEqual([p[0] for p in self.pushes], ["The checks aren't running"]); self.assertIn("claude auth login", self.pushes[0][1])
        (TMP / "signed-out").unlink(); R.READY.clear(); self.assertTrue(R.once()); self.assertEqual([p[0] for p in self.pushes][1:], ["The checks work again"])

    def test_without_a_browser(self):
        self.flights(); self.claude(FOUND)
        with mock.patch.object(R, "BROWSER", ""):
            self.assertTrue(R.once()); self.assertEqual((R.able("flights"), R.able("ideas"), R.able("describe")), (False, True, True))
        self.assertEqual((self.jobs()[0]["status"], self.jobs()[0]["error"], self.prompts(), R.checks_today()), ("error", "This needs the browser for the checks, and none is set up.", [], 0))

    def test_a_size_chart_waits_and_needs_the_browser_like_the_others(self):
        chart = {"id": 3, "kind": "chart", "params": {"brand": "Northfold", "who": "men", "type": "tops", "name": "", "url": ""}}; said = []
        Wardrobe.jobs = [chart | {"status": "queued"}]; self.claude(LIMIT)
        with mock.patch.object(R, "log", lambda *a: said.append(" ".join(map(str, a)))): R.once()
        self.assertEqual((Wardrobe.jobs[0]["status"], R.checks_today()), ("queued", 0)); self.assertIn("job wardrobe 3 chart Northfold", said); self.later()
        with mock.patch.object(R, "BROWSER", ""): R.once(); self.assertFalse(R.able("chart"))
        self.assertEqual((Wardrobe.jobs[0]["status"], Wardrobe.jobs[0]["error"]), ("error", "This needs the browser for the checks, and none is set up."))
        Wardrobe.jobs = [chart | {"status": "queued"}]
        with mock.patch.object(R.subprocess, "run", side_effect=R.subprocess.TimeoutExpired(["claude"], 600)): self.assertTrue(R.claude_ready()); R.once()
        self.assertEqual(Wardrobe.jobs[0]["error"], "It took longer than 10 minutes, so it was stopped.")

    def test_an_api_key_is_a_sign_in(self):
        (TMP / "signed-out").touch(); self.assertFalse(R.signed_in())
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x", "NTFY_TOKEN": "t", "RUNNER_KEY_FILE": "/x", "EMPTY": ""}):
            self.assertTrue(R.signed_in()); e = R.claude_env(); self.assertEqual(("ANTHROPIC_API_KEY" in e, "NTFY_TOKEN" in e, "RUNNER_KEY_FILE" in e, "EMPTY" in e), (True, False, False, False))

    def test_a_kind_from_a_newer_app(self):
        with self.assertRaisesRegex(R.Failed, "older than the app"): R.run_job({"id": 1, "kind": "teleport", "params": {}})

    def test_one_check_that_always_crashes_doesnt_hold_up_the_others(self):
        a, b = self.flights(), self.flights(depart=day(38)); crash = {"exit": 1, "raw": "Segmentation fault"}
        self.claude(crash, crash, crash, FOUND)
        for _ in range(3): R.once(); self.later()
        self.assertTrue(R.once())
        got = {j["id"]: j for j in self.jobs()}
        self.assertEqual((got[a]["status"], got[b]["status"], self.pushes), ("error", "done", [])); self.assertIn("three times", got[a]["error"])

    def test_signed_out_is_no_reason_to_give_a_check_up(self):
        self.flights(); self.claude({"exit": 1, "said": "Not logged in · Please run /login"})
        for _ in range(8): R.once(); self.later()
        self.assertEqual((self.jobs()[0]["status"], len(self.pushes)), ("queued", 1)); self.assertIn("Sign in", self.pushes[0][1])

    def test_uniqlo_goes_on_without_claude(self):
        import uniqlo as U
        pants = lambda n, brand="Uniqlo": {"id": n, "kind": "prices", "status": "queued", "params": {"items": [{"id": 25, "brand": brand, "name": "Wide Pants", "retailer": ""}]}}
        self.flights(); self.claude(LIMIT); rows = lambda items, sizes: [{"id": 25, "price_usd": 29.9, "note": ""}]
        with mock.patch.object(U, "check_items", rows):
            Wardrobe.jobs = [pants(1)]; R.once(); self.assertEqual((Wardrobe.jobs[0]["status"], self.jobs()[0]["status"]), ("done", "queued"))
            Wardrobe.jobs = [pants(2, "Barbour")]; self.later(); R.once(); self.assertEqual(Wardrobe.jobs[0]["status"], "queued")   # that one needs the browser
            Wardrobe.jobs = [pants(3)]; R.save(R.COUNT_FILE, {day(0): 40}); self.later(); self.assertFalse(R.once())                  # and at the daily cap
            self.assertEqual((Wardrobe.jobs[0]["status"], self.pushes[-1][0]), ("done", "Enough checks for today"))

    # ---- errors they can read
    def test_errors_in_plain_words(self):
        self.flights()
        self.assertTrue(R.claude_ready())
        with mock.patch.object(R.subprocess, "run", side_effect=R.subprocess.TimeoutExpired(["claude", "-p", "the whole prompt"], 900)): R.once()
        self.assertEqual(self.jobs()[0]["error"], "It took longer than 15 minutes, so it was stopped.")
        self.flights(); self.claude({"said": "I could not open the page."}); R.once()
        self.assertEqual(self.jobs()[0]["error"], "Claude gave no usable answer. It said: I could not open the page.")
        self.flights(); self.claude({"status": "error", "options": [], "note": "\"Requested flight date is too far in the future.\""}); R.once()
        self.assertIn("11 months ahead", self.jobs()[0]["error"])
        self.flights(); self.claude(FOUND | {"options": 5}); R.once()                                        # (not what the schema says)
        self.assertEqual((self.jobs()[0]["status"], self.jobs()[0]["error"]), ("error", "Something went wrong with this check."))

    # ---- the daily cap
    def test_the_cap_is_named_once(self):
        self.claude(FOUND); R.save(R.COUNT_FILE, {day(0): 39}); self.flights(); self.flights(depart=day(38)); self.flights(depart=day(37))
        self.assertTrue(R.once()); self.assertFalse(R.once())
        self.assertEqual(self.pushes, [("Enough checks for today", "Today's 40 checks are used up. The 2 still waiting start after midnight.", R.ROAM_URL)])
        R.PAUSE["cap"] = 0; R.once(); self.assertEqual(len(self.pushes), 1)
        R.save(R.COUNT_FILE, {day(-1): 40}); self.assertTrue(R.once()); self.assertEqual(R.checks_today(), 1)   # the next day

    # ---- pushes
    def test_a_push_that_goes_wrong_leaves_the_answer_alone(self):
        tid = self.trip(); self.app("/api/jobs", {"kind": "brief", "trip_id": tid, "mode": "recheck", "offset": 7})
        self.claude({"status": "ok", "entry": [{"item": "Visa"}], "changes": [{"severity": "important", "what": "Strike"}]})
        with mock.patch.object(R, "notify", side_effect=ValueError("no")): R.once()
        self.assertEqual((self.jobs()[0]["status"], self.the_trip(tid)["rechecks"][0]["changes"][0]["what"]), ("done", "Strike"))

    def test_the_push_itself(self):
        sent = []
        def urlopen(req, timeout):
            sent.append(req)
            if len(sent) == 1: raise urllib.error.HTTPError(req.full_url, 502, "Bad gateway", {}, None)
            return mock.MagicMock()
        real = R.__dict__["notify"]; self.assertIsNot(real, None)
        import importlib.util
        spec = importlib.util.spec_from_file_location("runner_alone", R.__file__); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
        said = []
        with mock.patch.multiple(A, PUSH_URL="https://push.example", push_topic=lambda: "test-topic", log=lambda *a: said.append(" ".join(map(str, a)))), mock.patch.object(A.urllib.request, "urlopen", urlopen):
            self.assertTrue(A.notify("Hôtel Đà Nẵng\nLisboa", "Nẵng € " + "x" * 3000))
        r = sent[1]
        self.assertEqual(len(sent), 2); self.assertIn("502", said[0]); self.assertNotIn("test-topic", " ".join(said))
        self.assertTrue(r.get_header("Title").isascii()); self.assertNotIn("\n", r.get_header("Title"))
        import email.header
        self.assertEqual(str(email.header.make_header(email.header.decode_header(r.get_header("Title")))), "Hôtel Đà Nẵng Lisboa")
        self.assertEqual(len(r.data.decode()), 1000); self.assertTrue(r.data.decode().startswith("Nẵng €"))
        self.assertEqual(A.header("Hotel price dropped"), "Hotel price dropped")


if __name__ == "__main__":
    unittest.main()
