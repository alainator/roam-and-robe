"""Looks of their own (robe/app/server.py: own_looks; looks.py: slots): a photo or a list of pieces becomes a look like any other. Made up, no network."""
import base64, unittest
import robe_kit as P
from robe_kit import W, K
JPEG = base64.b64decode("/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AVN//2Q==")
NAVY = [{"type": "sweater", "color": "navy"}, {"type": "trousers", "color": "gray"}, {"type": "boots", "color": "brown"}]


class Own(P.Base):
    def mine(self): return W.state()["own_looks"]
    def add(self, *p, **k): self.do(W.new_look, None, {"pieces": list(p) or NAVY} | k); return int(self.mine()[0]["id"])

    def test_slots(self):
        s = lambda *t: K.slots(list(t)); self.assertEqual(s("tee", "shirt", "coat", "jeans", "boots", "belt", "bag"), ["inner", "mid", "outer", "bottom", "shoes", "extra", "extra"])
        self.assertEqual((s("dress", "cardigan"), s("coat", "parka")), (["bottom", "inner"], ["outer", "extra"])); self.assertTrue(K.TOPS <= {t for v in K.OF_LOOKS.values() for t in v})

    def test_without_a_photo(self):
        n = self.add(trick="Navy over gray", warmth=4, dressy=3, url="https://example.com/a"); v = W.looks_view(); x = next(l for l in v["looks"] if l["id"] == str(n))
        self.assertTrue(x["own"] and not x["pic"] and x["can"], x); self.assertEqual((x["colors"], x["scene"], v["total"]), ("navy, gray, brown", "outfit", len(P.LOOKS)))
        self.assertIn(self.id["Navy Wool Sweater"], [y["id"] for y in x["yours"]]); self.assertEqual(self.mine()[0]["state"], "")
        self.do(W.save_outfit, {"name": "Mine", "look": str(n), "items": [{"item_id": y["id"]} for y in x["yours"]]}); self.do(W.change_look, n, {"removed": True})
        self.assertEqual((self.mine(), any(l["id"] == str(n) for l in W.looks_view()["looks"]), str(n) in W.looks()["by"]), ([], False, True)); self.do(W.change_look, n, {"removed": False}); self.assertEqual(len(self.mine()), 1)

    def test_a_dress_is_a_whole_look(self):
        n = self.add({"type": "dress", "color": "black"}, {"type": "leather shoes", "color": "black"}); m = lambda: next(l for l in W.looks_view()["looks"] if l["id"] == str(n)); self.assertFalse(m()["can"])
        with W.change() as c: i = W.insert_item(c, W.clean_item({"name": "Slip Dress", "color_name": "Black", "category": "dress", "subcategory": "dress"}))
        self.assertTrue(m()["can"]); self.assertEqual([y["id"] for y in m()["yours"]][0], i)

    def test_a_photo_and_what_claude_says(self):
        self.do(W.new_look, JPEG); self.assertEqual((self.sql("SELECT COUNT(*) FROM jobs")[0][0], self.mine()[0]["state"], self.mine()[0]["pic"]), (0, "", True))   # (no worker: they fill it in)
        with W.change() as c: W.set_pref(c, "worker", {"claude": True})
        self.do(W.new_look, JPEG); a, b = self.mine(); self.assertEqual((a["state"], int(a["id"]) - int(b["id"])), ("looking", 1)); self.assertTrue((W.LOOK_DIR / f"{a['id']}.jpg").is_file())
        p = W.json.loads(self.sql("SELECT params FROM jobs")[0][0]); self.assertEqual((p["look"], W.still_adding(p)), ({"id": int(a["id"]), "src": f"/looks/{a['id']}.jpg"}, False))
        self.do(W.add_draft, JPEG, "navy"); self.assertEqual(self.sql("SELECT COUNT(*) FROM jobs")[0][0], 2)       # a new piece doesn't join the job of a look
        self.do(W.described, {"look": {"id": int(a["id"]), "trick": "All quiet", "warmth": 4, "dressy": 99, "pieces": [*NAVY, {"type": "cape", "color": "navy"}, "x", {"type": "belt", "color": "neon"}]}})
        x = self.mine()[0]; self.assertEqual(([q["type"] for q in x["pieces"]], x["trick"], x["warmth"], x["dressy"], x["state"]), (["sweater", "trousers", "boots"], "All quiet", 4, 2, ""))
        self.do(W.change_look, int(a["id"]), {"trick": "My words", "pieces": NAVY[:2]}); self.do(W.described, {"look": {"id": int(a["id"]), "trick": "Other", "pieces": NAVY}}); x = self.mine()[0]; self.assertEqual((x["trick"], len(x["pieces"])), ("My words", 2))
        self.do(W.change_look, int(a["id"]), {"describe": True}); self.assertEqual((self.mine()[0]["state"], self.mine()[0]["pieces"]), ("looking", []))
        self.sql("UPDATE jobs SET status='error'"); self.assertEqual(self.mine()[0]["state"], "error"); j = self.sql("SELECT MAX(id) FROM jobs WHERE params LIKE '%\"look\"%'")[0][0]; self.do(W.retry_job, j, {}); self.assertEqual(self.mine()[0]["state"], "looking")

    def test_what_cant_be_saved(self):
        for bad in ({}, {"pieces": []}, {"pieces": [{"type": "cape", "color": "navy"}]}, {"pieces": [{"type": "tee", "color": "neon"}]}, {"pieces": NAVY * 5}, {"pieces": NAVY, "url": "javascript:alert(1)"}, {"pieces": NAVY, "warmth": 9}):
            with self.assertRaises(ValueError, msg=bad): self.do(W.new_look, None, bad)
        with self.assertRaises(W.Gone): self.do(W.change_look, 95999999, {"removed": True})

    def test_picks_can_follow_it(self):
        n = str(self.add({"type": "tee", "color": "white"}, {"type": "light jacket", "color": "olive"}, {"type": "jeans", "color": "mid-wash denim"}, {"type": "boots", "color": "brown"}, trick="Olive over white"))
        got = [p["look"]["id"] for k in range(6) for p in W.today(k)["picks"] if p.get("look")]; self.assertIn(n, got)

    def test_without_any_shop_looks(self):
        (W.LOOK_DIR.parent / "looks.json").unlink(); self.assertEqual(W.looks()["looks"], []); self.add(); self.assertEqual(len(W.looks_view()["looks"]), 1); self.assertTrue(W.today()["picks"])


if __name__ == "__main__": unittest.main()
