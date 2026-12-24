"""The look book (robe/app/server.py: book): days they called good, their own photos, chapters. An invented closet, no network."""
import unittest
import robe_kit as P
from robe_kit import W, day
from test_robe_looks import JPEG


class Book(P.Base):
    def setUp(self):
        super().setUp(); self.sql("DELETE FROM book"); self.ids = [self.id[k] for k in ("White Cotton Tee", "Blue Straight Jeans", "Brown Rain Boots")]; W.shutil.rmtree(W.BOOK_DIR, ignore_errors=True)

    def pages(self): return W.state()["book"]
    def wear(self, d=-1, said=""):
        self.do(W.log_wear, {"date": day(d), "item_ids": self.ids})
        if said: self.do(W.verdict, {"date": day(d), "said": said})
    def files(self): return sorted(f.name for f in W.BOOK_DIR.glob("*")) if W.BOOK_DIR.exists() else []

    def test_a_good_day_is_a_page(self):
        self.wear(); self.assertEqual(self.pages(), []); self.wear(-2, "good"); self.wear(-3, "warm"); p, = self.pages()
        self.assertEqual((p["id"], p["date"], p["photo"], sorted(p["item_ids"])), ("d" + day(-2), day(-2), None, sorted(self.ids))); self.do(W.verdict, {"date": day(-2), "said": ""}); self.assertEqual(self.pages(), [])

    def test_what_they_write_stays_whatever_they_say_later(self):
        self.wear(-2, "good"); self.do(W.change_page, "d" + day(-2), {"name": "First snow", "note": "Warm enough"}); p, = self.pages(); self.assertEqual((p["name"], p["id"].isdigit()), ("First snow", True)); self.do(W.verdict, {"date": day(-2), "said": ""}); self.assertEqual(len(self.pages()), 1)

    def test_out_and_back(self):
        self.wear(-2, "good"); self.do(W.change_page, "d" + day(-2), {"removed": True}); self.assertEqual(self.pages(), []); self.do(W.change_page, "d" + day(-2), {"removed": False}); self.assertEqual(len(self.pages()), 1)

    def test_photos(self):
        self.wear(-2, "good"); self.do(W.book_photo, JPEG, day(-2), ""); p, = self.pages(); self.assertTrue(p["photo"].startswith("/book/")); self.assertEqual(sorted(p["item_ids"]), sorted(self.ids)); self.assertEqual(len(self.files()), 1)
        self.do(W.book_photo, JPEG, day(-2), ""); self.assertEqual(len(self.pages()), 2)                      # a second photo of a day is a page of its own
        a = self.files(); self.do(W.book_photo, JPEG, "", p["id"]); self.assertEqual((len(self.pages()), len(self.files())), (2, 2)); self.assertNotEqual(a, self.files())     # another photo on a page: the old one is really gone
        self.do(W.change_page, p["id"], {"photo": False}); self.assertEqual((len(self.files()), len(self.pages())), (1, 2)); self.assertEqual(oct(W.BOOK_DIR.stat().st_mode & 0o777), "0o700")

    def test_a_photo_from_years_ago(self):
        self.do(W.book_photo, JPEG, "2019-07-04", ""); p, = self.pages(); self.assertEqual((p["date"], p["item_ids"], p["low_f"]), ("2019-07-04", [], None)); self.do(W.change_page, p["id"], {"item_ids": self.ids[:2], "place": "The harbor"}); p, = self.pages()
        self.assertEqual((sorted(p["item_ids"]), p["place"]), (sorted(self.ids[:2]), "The harbor")); self.assertEqual(W.state()["history"], [])      # the log isn't touched: that's what they wore since they have the app

    def test_a_removed_page_gives_its_photo_back_for_a_month(self):
        self.do(W.book_photo, JPEG, day(-1), ""); n = self.pages()[0]["id"]; self.do(W.change_page, n, {"removed": True}); self.assertEqual(len(self.files()), 1)
        self.sql("UPDATE book SET removed=?", day(-40)); self.do(W.change_page, "new", {"note": "x"}); self.assertEqual(self.files(), [])

    def test_a_trip_is_a_chapter(self):
        with W.change() as c: W.set_pref(c, "away", {"trip": 1, "name": "Porto", "lat": 41.1, "lon": -8.6, "tz": "Europe/London", "from": day(-3), "to": day(-1), "left": day(-3), "days": 3, "items": [], "note": ""})
        self.wear(-2, "good"); self.assertEqual(self.pages()[0]["trip"], "Porto")
        with W.change() as c: W.set_pref(c, "away", None)
        self.assertEqual(self.pages()[0]["trip"], "Porto"); self.do(W.verdict, {"date": day(-2), "said": "good"}); self.assertEqual(self.pages()[0]["trip"], "Porto")

    def test_what_cant_be(self):
        for bad in (lambda: self.do(W.change_page, "new", {}), lambda: self.do(W.book_photo, JPEG, day(9), ""), lambda: self.do(W.change_page, "new", {"note": "x" * 2001})): self.assertRaises(ValueError, bad)
        self.assertRaises(W.Gone, lambda: self.do(W.change_page, "77", {"name": "x"})); self.assertEqual((self.pages(), self.sql("SELECT * FROM book")), ([], []))

    def test_no_job_hears_of_the_photos(self):
        self.do(W.book_photo, JPEG, day(-1), ""); self.assertNotIn("/book/", W.json.dumps([W.packing_context(), W.profile(), W.todo()])); self.assertEqual(self.sql("SELECT COUNT(*) FROM jobs")[0][0], 0)


if __name__ == "__main__": unittest.main()
