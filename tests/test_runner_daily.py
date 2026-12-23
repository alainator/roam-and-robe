"""The daily script: which checks are due and what they're reminded of (runner/recheck.py), against the real travel server."""
import datetime as dt, json, os, sys, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from runner_kit import C, FOUND, LINK, R, Case, day  # noqa: E402
import flightlink  # noqa: E402  (runner/, on the path since runner_kit)

TODAY = dt.date.today()
at = lambda h, m=0, n=0: dt.datetime.combine(TODAY + dt.timedelta(days=n), dt.time(h, m))
IDEA = {"title": "Quito: Semana Santa", "place": "Quito", "fly_into": "UIO", "fly_out": day(90), "fly_back": day(97), "window_start": day(91), "window_end": day(96)}
GOOD = {"status": "ok", "entry": [{"item": "Visa"}], "note": ""}


class Due(Case):
    def idea(self, **k): return max(i["id"] for i in self.app("/api/ideas", IDEA | k)["ideas"])

    def due(self, today=TODAY):
        s = self.state()
        return [" ".join(str(j[k]) for k in ("kind", "mode", "offset") if k in j) for t in s["trips"] for j in C.trip_checks(t, today)]

    def ideas_due(self): return [i["id"] for i in self.state()["ideas"] if C.idea_check(i, TODAY)]

    def flown(self, iid, days, status="done", **o):   # a price check of an idea in the past
        i = next(i for i in self.state()["ideas"] if i["id"] == iid)
        res = {"status": "ok", "options": [{"price_usd": 700, "depart": "4:35 PM", "stops": 1} | o]} if status == "done" else None
        return self.job("flights", status, res, {"depart": i["fly_out"], "return": i["fly_back"]}, days, idea=iid)

    # ---- ideas
    def test_both_dates_have_to_be_on_sale(self):
        a, b, c = self.idea(fly_out=day(320), fly_back=day(328)), self.idea(fly_out=day(320), fly_back=day(329)), self.idea(fly_out="", fly_back="")
        self.assertEqual(self.ideas_due(), [a, c])   # (without days to fly: the days off)
        self.assertEqual([self.idea(**k) in self.ideas_due() for k in ({"status": "skip"}, {"fly_into": ""}, {"fly_out": day(0)})], [False] * 3)

    def test_the_days_between_checks_hold_however_many_checks_there_are(self):
        new, liked, failed, early = self.idea(), self.idea(status="liked"), self.idea(), self.idea()
        self.flown(new, 60); self.flown(liked, 13); self.flown(failed, 2, "error"); self.flown(early, 13, depart="9:00 AM"); self.edit("UPDATE ideas SET fly_out=? WHERE id=?", day(90), early)
        for _ in range(45): self.job("flights", "done", FOUND)   # more than the page's list holds
        self.assertEqual(self.ideas_due(), [])
        self.edit("UPDATE jobs SET finished=datetime(finished, '-1 day'), created=datetime(created, '-1 day')")
        wd = (TODAY + dt.timedelta(days=90)).weekday() < 5
        self.assertEqual(self.ideas_due(), [liked, failed] + [early] * wd)   # (9 AM on a workday is no price they could take)
        self.app("/api/jobs", C.idea_check(next(i for i in self.state()["ideas"] if i["id"] == liked), TODAY))
        self.assertNotIn(liked, self.ideas_due())   # waiting already

    def test_an_idea_that_became_a_trip_is_priced_as_the_trip(self):
        i = self.idea(status="planned"); self.app("/api/trips", {"name": IDEA["title"], "start": day(91), "end": day(96), "city": "Quito", "idea_id": i, "fly_out": day(90), "fly_back": day(98)})
        self.assertIn("flights", self.due()); C.queue(self.state(), TODAY)
        with self.T.db() as c: rows = [(r[0], json.loads(r[1])["return"]) for r in c.execute("SELECT trip_id, params FROM jobs WHERE kind='flights'")]
        self.assertEqual([r[1] for r in rows], [day(98)]); self.assertTrue(rows[0][0])   # the trip's days, once
        self.edit("UPDATE jobs SET status='error', finished=datetime('now') WHERE kind='flights'"); self.assertNotIn("flights", self.due())
        self.edit("UPDATE jobs SET finished=datetime('now', '-3 days') WHERE kind='flights'"); self.assertIn("flights", self.due())
        t = self.state()["trips"][0]["id"]; self.app(f"/api/trips/{t}/bookings", {"kind": "flight", "title": "CM 387"}); self.assertNotIn("flights", self.due())   # booked: no more looking

    def test_a_refused_idea_doesnt_stop_the_others_and_trips_go_first(self):
        far, near, bad, good = self.trip(start=day(100), end=day(103), fly_out=day(99), fly_back=day(104)), self.trip(), self.idea(fly_into="Narita"), self.idea()
        self.app("/api/jobs", {"kind": "flights", "to": "NRT", "depart": day(50)})   # one of their own
        self.assertEqual(C.queue(self.state(), TODAY), 5)
        with self.T.db() as c: rows = [tuple(r) for r in c.execute("SELECT kind, trip_id, idea_id, auto FROM jobs ORDER BY auto, id")]
        self.assertEqual(rows, [("flights", None, None, 0), ("prep", near, None, 1), ("brief", near, None, 1), ("prep", far, None, 1), ("brief", far, None, 1), ("flights", None, good, 1)])
        self.assertEqual(C.queue(self.state(), TODAY), 0)   # a second time the same day

    # ---- trips
    def test_the_checks_7_days_and_1_day_before(self):
        tid = self.trip(); self.job("brief", result=GOOD, params={"mode": "initial"}, trip=tid); self.job("prep", result={"status": "ok", "packing": [{}]}, trip=tid)
        self.job("brief", result=GOOD, params={"mode": "recheck", "offset": 180}, trip=tid, days=1)   # asked for long before: it doesn't count
        for off, want in ((8, []), (7, ["brief recheck 7"]), (5, ["brief recheck 7"]), (1, ["brief recheck 1"]), (0, ["brief recheck 1"]), (-1, [])):
            self.assertEqual([j for j in self.due(TODAY + dt.timedelta(days=39 - off)) if "recheck" in j], want, off)
        self.edit("UPDATE trips SET start=?, end=?, fly_out=?, fly_back=?", day(8), day(12), day(7), day(13)); self.job("brief", result=GOOD, params={"mode": "recheck", "offset": 7}, trip=tid)
        self.assertNotIn("brief recheck 7", self.due())
        self.assertIn("brief recheck 1", self.due(TODAY + dt.timedelta(days=6)))

    def test_their_exact_flights(self):
        tid = self.trip(); self.edit("UPDATE trips SET itinerary_url=?", LINK); ok, p = {"status": "ok", "lowest_usd": 639}, {"url": LINK}
        self.assertIn("itinerary", self.due())
        for days, want in ((6, False), (7, True)):
            self.edit("DELETE FROM jobs"); self.job("itinerary", result=ok, params=p, trip=tid, days=days); self.assertEqual("itinerary" in self.due(), want)
        self.job("itinerary", "error", params=p, trip=tid, days=0); self.assertNotIn("itinerary", self.due()); self.assertIn("itinerary", self.due(TODAY + dt.timedelta(days=1)))   # the next day
        self.edit("DELETE FROM jobs"); link = "https://www.google.com/travel/flights/booking?tfs=" + flightlink.tfs(["PDX"], ["LIS"], day(39), day(51)) + "&hl=en&gl=us&curr=USD"; self.edit("UPDATE trips SET itinerary_url=?", link)
        self.job("itinerary", result=ok, params={"url": link}, trip=tid, days=7); self.assertIn("itinerary", self.due())
        self.app(f"/api/trips/{tid}", {"start": day(47), "end": day(57), "fly_out": day(46), "fly_back": day(58)}, "PUT"); self.assertNotIn("itinerary", self.due())   # the trip was moved: nobody needs the price of its old days
        self.app(f"/api/trips/{tid}", {"start": day(40), "end": day(50), "fly_out": day(39), "fly_back": day(51)}, "PUT"); self.assertIn("itinerary", self.due()); self.edit("UPDATE trips SET itinerary_url=?", LINK)
        self.edit("DELETE FROM jobs WHERE status='error'"); self.job("itinerary", result={"status": "gone"}, params=p, trip=tid); self.assertNotIn("itinerary", self.due(TODAY + dt.timedelta(days=20)))

    def test_packing(self):
        tid = self.trip(start=day(11), end=day(20), fly_out=day(10), fly_back=day(21)); p = lambda **k: {"fly_out": day(10), "fly_back": day(21)} | k
        wx = lambda mode: {"status": "ok", "packing": [{"category": "x", "items": []}], "weather": {"mode": mode, "places": []}}
        for days, res, params, want in ((0, wx("climate"), p(), False), (1, wx("climate"), p(), True), (2, wx("forecast"), p(), False), (3, wx("forecast"), p(), True), (1, wx("forecast"), p(fly_back=day(19)), True)):
            self.edit("DELETE FROM jobs"); self.job("prep", result=res, params=params, trip=tid, days=days); self.assertEqual("prep" in self.due(), want, (days, params))
        self.edit("UPDATE trips SET start=?, end=?, fly_out=?, fly_back=?", day(61), day(70), day(60), day(71)); self.assertNotIn("prep", self.due())   # far away: once
        self.edit("DELETE FROM jobs"); self.job("prep", "error", trip=tid, days=2); self.assertNotIn("prep", self.due()); self.assertIn("prep", self.due(TODAY + dt.timedelta(days=1)))
        self.edit("UPDATE trips SET start=?, end=?, fly_out=?, fly_back=?", day(361), day(370), day(360), day(371)); self.edit("DELETE FROM jobs"); self.assertEqual(self.due(), ["prep"])

    def test_hotels_they_can_cancel(self):
        tid = self.trip(); b = {"kind": "hotel", "title": "Hotel", "start": day(39), "end": day(51), "total_usd": 600, "cancel_by": day(20)}
        self.app(f"/api/trips/{tid}/bookings", b); bid = self.the_trip(tid)["bookings"][0]["id"]
        w = lambda **k: self.edit("UPDATE bookings SET watch=?", json.dumps(k))
        self.assertIn("hotelwatch", self.due()); self.assertNotIn("hotelwatch", self.due(TODAY + dt.timedelta(days=21)))   # too late to cancel
        w(checked=day(-6), tried=day(-6)); self.assertNotIn("hotelwatch", self.due()); w(checked=day(-7), tried=day(-7)); self.assertIn("hotelwatch", self.due())
        w(checked=day(-9), tried=day(-2)); self.assertNotIn("hotelwatch", self.due())   # looked two days ago, no price then
        w(checked=day(-9), tried=day(-9)); self.job("hotelwatch", "error", params={"booking_id": bid}, trip=tid, days=2); self.assertNotIn("hotelwatch", self.due())
        self.assertIn("hotelwatch", self.due(TODAY + dt.timedelta(days=1)))


class Reminders(Case):
    def say(self, now=at(9, 30)):
        self.pushes.clear(); fine = C.remind(self.state(), now)
        self.assertEqual(fine, self.push_works); return list(self.pushes)

    def test_free_cancellation(self):
        tid = self.trip(name="Santo António in Lisbon: sardines and marches")
        self.app(f"/api/trips/{tid}/bookings", {"kind": "hotel", "title": "Hôtel Lisboa", "start": day(39), "end": day(51), "cancel_by": day(8)})
        self.assertEqual(self.say(), [])
        heard = {n: self.say(at(9, 30, n)) for n in range(1, 10)}
        self.assertEqual({n: p[0][0] for n, p in heard.items() if p}, {1: "Free cancellation ends in 7 days", 6: "Free cancellation ends in 2 days", 8: "Free cancellation ends today"})   # 7, 2 and 0 days before
        C.SENT.unlink()
        (title, msg, click), = self.say(at(9, 30, 3)); self.assertEqual(title, "Free cancellation ends in 5 days")   # the days before were missed
        self.assertEqual((msg, click), (f"Santo António in Lisbon\nIn 5 days, {R.day(day(8))}: last day to cancel Hôtel Lisboa for free", f"{R.ROAM_URL}#trip/{tid}/overview"))
        self.assertTrue(title.isascii()); self.assertEqual(self.say(at(18, 0, 3)), [])   # once

    def test_reminders_and_to_dos(self):
        tid = self.trip(); self.app(f"/api/trips/{tid}/reminders", {"date": day(3), "item": "Buy the train ticket"}); self.app(f"/api/trips/{tid}/reminders", {"date": day(0), "item": "Call the hotel"})
        self.job("brief", result=GOOD | {"deadlines": [{"date": day(3), "item": "Book the ferry"}, {"date": day(1), "item": "Apply for the visa"}, {"date": day(9), "item": "Later"}]}, params={"mode": "initial"}, trip=tid)
        tick = next(d["key"] for d in self.the_trip(tid)["deadlines"] if "visa" in d["item"]); self.app(f"/api/trips/{tid}/ticks", {"list": "deadline", "items": [{"item": tick, "done": True}]}, "PUT")
        self.app(f"/api/trips/{tid}/bookings", {"kind": "car", "title": "Car", "start": day(39), "cancel_by": day(2)})
        (title, msg, _), = self.say()                                               # one message with everything
        self.assertEqual(title, "Trip reminder and 3 more")
        self.assertEqual(msg.split("\n"), ["Lisbon", "Today: Call the hotel", f"In 2 days, {R.day(day(2))}: last day to cancel Car for free", f"In 3 days, {R.day(day(3))}: Book the ferry", f"In 3 days, {R.day(day(3))}: Buy the train ticket"])
        self.assertEqual(self.say(at(9, 30, 1)), [])
        (title, msg, _), = self.say(at(9, 30, 3)); self.assertEqual((title, msg.count("Today:")), ("Trip reminder and 1 more", 2))

    def test_the_day_before_flying(self):
        tid = self.trip(start=day(2), end=day(9), fly_out=day(1), fly_back=day(10)); fly = R.day(day(1))
        (title, msg, _), = self.say(); self.assertEqual((title, msg), ("You fly out tomorrow", f"Lisbon\nYou fly out tomorrow, {fly}: check in now."))
        C.SENT.unlink(); self.app(f"/api/trips/{tid}/bookings", {"kind": "flight", "title": "TAP TP936 PDX-LIS", "start": day(1) + "T16:35", "confirmation": "ABC123"})
        (_, msg, _), = self.say(); self.assertEqual(msg, f"Lisbon\nYou fly out tomorrow, {fly}, 4:35 PM from PDX: check in now (or from 4:35 PM today, if it isn't open yet). Confirmation ABC123.")
        self.assertEqual(self.say(at(17)), [])
        C.SENT.unlink(); (_, msg, _), = self.say(at(17)); self.assertIn("from PDX: check in now. Confirmation", msg)   # it's open by then
        C.SENT.unlink(); (title, msg, _), = self.say(at(9, 30, 1)); self.assertEqual(title, "You fly out today"); self.assertIn("You fly out today", msg)

    def test_a_flight_just_after_midnight(self):
        tid = self.trip(start=day(3), end=day(9), fly_out=day(2), fly_back=day(10)); self.app(f"/api/trips/{tid}/bookings", {"kind": "flight", "title": "PAL from PDX", "start": day(3) + "T00:20"})
        self.assertEqual(self.say(at(9, 30, 1)), [])
        self.assertIn(f"tomorrow, {R.day(day(3))}, 12:20 AM from PDX: check in now.", self.say(at(9, 30, 2))[0][1])

    def test_a_push_that_didnt_go_out_is_sent_later(self):
        tid = self.trip(); self.app(f"/api/trips/{tid}/reminders", {"date": day(0), "item": "Call the hotel"})
        self.push_works = False; self.assertEqual(len(self.say()), 1); self.assertFalse(C.SENT.exists())
        with mock.patch.object(R.time, "sleep", lambda s: (self.slept.append(s), setattr(self, "push_works", len(self.slept) > 1))): self.pushes.clear(); C.main()
        self.assertEqual((len(self.pushes), self.slept), (3, [600, 600]))
        self.assertEqual(self.say(), [])

    def test_the_app_is_away_for_a_moment(self):
        self.trip(); self.travel.down(); up = lambda s: (self.slept.append(s), len(self.slept) == 2 and self.travel.up())
        with mock.patch.object(R.time, "sleep", up): C.main()
        self.assertEqual(([j["kind"] for j in self.jobs()], self.slept), (["brief", "prep"], [600, 600]))

    def test_many_things_at_once_fit_in_a_push(self):
        tid = self.trip()
        for n in range(12): self.app(f"/api/trips/{tid}/reminders", {"date": day(2), "item": f"Thing number {n} " + "with a long story " * 25})
        (_, msg, _), = self.say(); self.assertEqual(len(msg.split("\n")), 13); self.assertLess(len(msg), 1000)


if __name__ == "__main__":
    unittest.main()
