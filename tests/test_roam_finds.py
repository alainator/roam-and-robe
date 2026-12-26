"""What their photos show (finds.py): suggestions that become theirs once they say yes, and what the rest of the app does with them. Made-up finds."""
import json, os, pathlib, sqlite3, sys, tempfile, unittest
from unittest import mock

import test_roam_kit as kit  # noqa: F401  (first: it sets how the login works)
ROOT = pathlib.Path(__file__).resolve().parent.parent
os.environ["DB_PATH"] = tempfile.mkdtemp() + "/roam.db"
sys.path[:0] = [str(ROOT / "roam/app"), str(ROOT / "runner")]
import finds as F, server as T  # noqa: E402

LANDS = {"JPN": "Japan", "PRT": "Portugal"}
A = {"key": "dish|JPN|udon", "kind": "dish", "name": "udon", "note": "thick noodles", "country_iso": "jpn", "city": "Takamatsu", "first": "2021-02-01", "last": "2021-02-04", "times": 2, "pic": "0123456789abcdef.jpg"}
B = {"key": "eat|1", "kind": "eat", "name": "", "country_iso": "PRT", "city": "Porto", "first": "2025-05-01", "choices": ["Casa Um", "Casa Dois"]}


class Finds(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:"); self.c.row_factory = sqlite3.Row; F.tables(self.c); self.assertEqual(F.add(self.c, [A, B]), 2)
        self.w = {x["kind"]: x for x in F.waiting(self.c)}

    def say(self, *rows): return F.answer(self.c, list(rows), "2026-01-01 10:00", LANDS)

    def test_a_suggestion_is_nothing_until_they_say_yes(self):
        f = F.facts(self.c); self.assertEqual((f["open"], f["taste"], f["places"]), (2, [], [])); self.assertEqual(F.before(f, "Udon"), "")
        self.assertEqual(self.say({"id": self.w["dish"]["id"], "yes": True}), 1); f = F.facts(self.c)
        self.assertEqual([(x["name"], x["country_iso"], x["times"], x["pic"]) for x in f["taste"]], [("udon", "JPN", 2, "/pic/0123456789abcdef.jpg")])
        self.assertEqual((F.before(f, "Udon (noodle soup)"), F.before(f, "ramen")), ("2021", "")); self.assertEqual(F.for_prompt(f, "JPN"), {"had": ["udon"], "been": []})

    def test_no_and_taking_it_back(self):
        i = self.w["dish"]["id"]; self.say({"id": i, "yes": False}); self.assertEqual((F.facts(self.c)["taste"], len(F.waiting(self.c))), ([], 1))
        self.assertEqual(self.say({"id": i, "yes": None}), 2); self.assertEqual(self.say({"id": 999, "yes": True}), 2)

    def test_changing_what_and_where_is_no_answer(self):
        i = self.w["dish"]["id"]; self.assertEqual(self.say({"id": i, "keep": True, "name": "soba", "city": "Lisbon", "country_iso": "PRT"}), 2)
        x = next(x for x in F.waiting(self.c) if x["id"] == i); self.assertEqual((x["name"], x["city"], x["country_iso"]), ("soba", "Lisbon", "PRT"))
        self.say({"id": i, "yes": True}); self.say({"id": i, "keep": True, "city": "", "country_iso": ""}); x = F.facts(self.c)["taste"][0]
        self.assertEqual((x["name"], x["city"], x["country_iso"], x["ids"]), ("soba", "", "", [i]))
        with self.assertRaisesRegex(ValueError, "country"): self.say({"id": i, "keep": True, "country_iso": "XXX"})

    def test_the_large_view(self):
        sh = lambda n, d: {"pic": str(n) * 24 + ".jpg", "day": d, "place": "Takamatsu, Japan"}
        F.add(self.c, [A | {"key": "dish|JPN|u2", "name": "Udon", "shots": [sh(1, "2025-01-01"), {"pic": "../x"}, sh(2, "bad")]}]); i = next(x["id"] for x in F.waiting(self.c) if x["name"] == "Udon")
        self.assertEqual([(x["pic"], x["day"]) for x in F.more(self.c, i)["shots"]], [("/pic/" + "1" * 24 + ".jpg", "2025-01-01"), ("/pic/" + "2" * 24 + ".jpg", "")])
        self.assertNotIn("shots", F.waiting(self.c)[0]); self.assertIsNone(F.more(self.c, 999))
        F.add(self.c, [A | {"shots": [sh(3, "2021-02-04")]}]); self.say(*({"id": x["id"], "yes": True} for x in F.waiting(self.c) if x["kind"] == "dish"))
        self.assertEqual(len(F.more(self.c, self.w["dish"]["id"])["shots"]), 3)      # the same dish, said yes to twice: one, with the photos of both

    def test_the_photo_they_tapped_opens_first(self):
        p = lambda n: str(n) * 24 + ".jpg"
        F.add(self.c, [{"key": "see|XXX|old bridge", "kind": "see", "name": "Old Bridge", "country_iso": "", "city": "", "first": "2024-05-01", "last": "2025-06-01", "times": 3, "pic": p(7),
                        "shots": [{"pic": p(7), "day": "2024-05-01", "place": ""}, {"pic": p(8), "day": "2025-06-01", "place": ""}, {"pic": p(9), "day": "2025-01-01", "place": ""}]}])
        i = self.c.execute("SELECT id FROM finds WHERE key='see|XXX|old bridge'").fetchone()[0]
        self.assertEqual([x["pic"][6] for x in F.more(self.c, i)["shots"]], ["7", "8", "9"])

    def test_what_else_it_could_be(self):
        m = [{"name": "Soba", "what": "thin buckwheat noodles", "pic": "a" * 24 + ".jpg", "by": "Someone, CC BY 4.0"}, {"name": " soba "}, {"name": ""}, "x", {"name": "Somen", "pic": "../x"}]
        F.add(self.c, [A | {"key": "dish|JPN|m", "maybe": m}]); x = next(x for x in F.waiting(self.c) if x["maybe"]); self.assertEqual([(y["name"], y["pic"]) for y in x["maybe"]], [("Soba", "/pic/" + "a" * 24 + ".jpg"), ("Somen", "")])
        self.say({"id": x["id"], "yes": True, "name": "Soba"}); y = F.facts(self.c)["taste"][0]; self.assertEqual((y["name"], y["note"]), ("Soba", "thin buckwheat noodles")); self.assertNotIn("maybe", y)

    def test_a_place_needs_its_name(self):
        i = self.w["eat"]["id"]; self.assertEqual(self.w["eat"]["choices"], ["Casa Um", "Casa Dois"])
        with self.assertRaisesRegex(ValueError, "called"): self.say({"id": i, "yes": True})
        with self.assertRaisesRegex(ValueError, "country"): self.say({"id": i, "yes": True, "name": "Casa Um", "country_iso": "XXX"})
        self.say({"id": i, "yes": True, "name": "  Casa   Um "}); self.assertEqual(F.facts(self.c)["places"][0]["name"], "Casa Um")

    def test_looking_again_asks_nothing_twice(self):
        i = self.w["dish"]["id"]; self.say({"id": i, "yes": True, "name": "sanuki udon"}); self.assertEqual(F.add(self.c, [A | {"last": "2025-01-02", "times": 3}]), 0)
        x = F.facts(self.c)["taste"][0]; self.assertEqual((x["name"], x["last"], x["times"]), ("sanuki udon", "2025-01-02", 3)); self.assertEqual(len(F.waiting(self.c)), 1)

    def test_the_same_place_twice_is_one(self):
        F.add(self.c, [B | {"key": "eat|2", "name": "Casa Um", "first": "2023-01-01"}, B | {"key": "eat|3", "name": "casa um", "first": "2025-06-01"}])
        self.say(*({"id": x["id"], "yes": True} for x in F.waiting(self.c) if x["name"].lower() == "casa um")); p = F.facts(self.c)["places"]; self.assertEqual((len(p), p[0]["times"], p[0]["first"]), (1, 2, "2023-01-01"))

    def test_what_a_program_brings_is_checked(self):
        for bad in ({"kind": "x"}, {"key": ""}, {"first": "yesterday"}, {"name": ""}):
            with self.assertRaises(ValueError): F.clean(A | bad)
        self.assertEqual((F.clean(A | {"pic": "../../etc/passwd"})["pic"], F.clean(A | {"country_iso": "Japan"})["country_iso"]), ("", ""))


class InTheApp(unittest.TestCase):
    def test_state_and_prompt(self):
        T.init()
        with T.db() as c:
            F.add(c, [A]); i = F.waiting(c)[0]["id"]; F.answer(c, [{"id": i, "yes": True}], "2026-01-01 10:00", T.countries(c))
        s = T.state(); self.assertEqual((s["found"]["open"], s["found"]["taste"][0]["name"]), (0, "udon"))
        import runner as R
        with mock.patch.object(R, "liked_places", lambda p: ""):
            t = R.liked({"found": {"had": ["udon"], "been": ["Ritsurin (Takamatsu)"]}}); self.assertIn("haven't had first", t); self.assertIn("Ritsurin", t); self.assertEqual(R.liked({}), "")


if __name__ == "__main__":
    unittest.main()
