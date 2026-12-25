"""What measurements say about a size (robe/app/fit.py): lengths as people type them, the size charts of shops as they're copied from a website, which size to take, and the sentences that say why.
fit_formats.json has real layouts with invented brands and numbers; the bodies are invented too. No network, and the day is handed in (TODAY)."""
import ast, json, random, re, sys, time, unittest
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT / "robe/app"))
import fit as F, looks as K  # noqa: E402

IN, TODAY = F.IN, "2026-12-24"
FORMATS = json.loads((ROOT / "tests/fit_formats.json").read_text("utf8"))
REFUSED = {e["id"] for e in FORMATS if "cells" not in e["want"]}
TOPS = "Size\tChest (in)\tWaist (in)\nS\t35-37\t29-31\nM\t38-40\t32-34\nL\t41-43\t35-37\nXL\t44-46\t38-40"
DRESS = "Size\tBust\tWaist\tHip\nXS\t31-32\t24-25\t34-35\nS\t33-34\t26-27\t36-37\nM\t35-36\t28-29\t38-39\nL\t37.5-39\t30.5-32\t40.5-42"
PANTS = "Size\tWaist\tHip\tThigh\tInseam\n" + "\n".join(f"{w}\t{w}\t{w + 6}\t{w / 2 + 7:g}\t32" for w in (30, 31, 32, 33, 34, 36))
SHOES = "UK\tEU\tUS\tFoot length (cm)\n7\t41\t8\t26\n7.5\t42\t8.5\t26.5\n8\t42.5\t9\t27\n8.5\t43\t9.5\t27.5"
PAGE = """Skip to content\nCart (2)\nHome / Men / Shirts\nNorthfold Garment-Dyed Overshirt\n4.6\n(312 reviews)\n$89.50\nColor: Olive\nSize: M\nXS\nS\nM\nL\nXL\nSize guide\nAdd to bag\nOur heaviest cotton twill, washed twice. Our model is 6'1" / 185 cm and wears a size M.\n100% cotton. Machine wash 30\u00b0.
Product number 482913-02\nBody measurements in inches. Between sizes? Size up.\nSize\tChest\tWaist\tSleeve\nS\t35-37\t29-31\t33\nM\t38-40\t32-34\t33.5\nL\t41-43\t35-37\t34.5\nXL\t44-46\t38-40\t35.5\nHow to measure\nChest: measure around the fullest part, under the arms.
Waist: measure around your natural waistline.\nReviews\nAlma R. Bought size L, usually a 42 chest. Fits well.\n5 stars 210\nYou may also like\nNorthfold Beanie $24\n\u00a9 2026 Northfold"""
TEE = "Size\tShoulder\tChest\tSleeve\tLength\nS\t17\t38\t24\t27\nM\t17.5\t41\t24.5\t28\nL\t18.5\t44\t25\t29\nXL\t19.5\t47\t25.5\t30"          # the clothes themselves


def chart(text, type="tops", who="men", **k):
    """A chart as the server keeps it."""
    c = F.read_chart(text, type=type)
    assert c["rows"], c["problems"]
    return {"id": 1, "brand": "Northfold", "who": who, "name": "", "at": "2026-12-01", "removed": 0} | c | {"type": type} | k


def body(at="2026-11-01", **inches):
    """Measurements in inches, the foot in cm."""
    return {k: {"cm": v if k == "foot" else round(v * IN, 2), "at": at} for k, v in inches.items()}


def inches(v):
    return v and [x if x is None else round(x / IN, 2) for x in v]


def close(a, b, by=.02):
    return a is b or bool(a and b) and all(p is q or None not in (p, q) and abs(p - q) <= by for p, q in zip(a, b))


class Lengths(unittest.TestCase):
    def test_the_list(self):
        self.assertEqual([m["key"] for m in F.MEASURES], "height chest shoulders neck arm sleeve waist low_waist hips thigh inseam foot".split())
        self.assertEqual({m["key"] for m in F.MEASURES if m["kind"] == "girth"}, {"chest", "neck", "waist", "low_waist", "hips", "thigh"}); self.assertTrue(all(m["hint"] and m["name"] for m in F.MEASURES))
        self.assertEqual([F.measures(s)[1]["name"] for s in ("women", "men", "")], ["Bust", "Chest", "Chest"]); self.assertEqual(F.MEASURES[1]["name"], "Chest")

    def test_as_people_type_them(self):
        for text in ("28 3/4", "28¾", "28 ¾", "28-3/4", '28 3/4"', "28.75", "28,75", "28.75 in", "28,75 inches", "73.03 cm", " 28.75” "):
            self.assertAlmostEqual(F.length(text, "in", "waist"), 28.75 * IN, delta=.011, msg=text)
        for text in ("72.5", "72,5", "72.5 cm", "72,5 centimeters", "725 mm"):
            self.assertEqual(F.length(text, "cm", "waist"), 72.5, text)
        self.assertAlmostEqual(F.length("29 in", "cm", "waist"), 29 * IN, delta=.011)

    def test_heights(self):
        for text in ("5'9\"", "5′ 9″", "5’9”", "5'9", "5' 9", "5 ft 9", "5ft9in", "5 feet 9 inches", "5 9", "69", '69"', "175.26 cm"):
            self.assertAlmostEqual(F.length(text, "in", "height"), 69 * IN, delta=.011, msg=text)
        self.assertAlmostEqual(F.length("5'9½\"", "in", "height"), 69.5 * IN, delta=.011); self.assertAlmostEqual(F.length("6'", "in", "height"), 72 * IN, delta=.011)
        for text in ("175", "175 cm", "1,75 m", "1.75 m", "1,75"):
            self.assertEqual(F.length(text, "cm", "height"), 175, text)

    def test_a_foot_is_in_centimeters_for_everybody(self):
        for text, unit in (("26.5", "in"), ("26,5", "cm"), ("26.5 cm", "in"), ("265 mm", "in")): self.assertEqual(F.length(text, unit, "foot"), 26.5, (text, unit))
        self.assertAlmostEqual(F.length("10.5", "in", "foot"), 10.5 * IN, delta=.011); self.assertAlmostEqual(F.length("10.5 in", "cm", "foot"), 10.5 * IN, delta=.011)      # (no foot is 10.5 cm long)
        self.assertEqual((F.say(26.7, "in", "foot"), F.say(26.7, "cm", "foot")), ("26.7 cm", "26.7 cm"))

    def test_what_cant_be_is_refused_with_what_can(self):
        for text, unit, key, *want in (("12", "in", "chest", "Chest: 12 in can't be right.", "20 to 79 in"), ("200 cm", "in", "inseam", "Inseam: 200 cm can't be right.", "40 to 120 cm"), ("97", "in", "chest", "Is that in centimeters?"), ("38", "cm", "chest", "Is that in inches?"),
                                       ("9'2\"", "in", "height", "Height: 9′ 2″ can't be right.", "3′ 3.5″ to 7′ 10.5″"), ("8", "cm", "foot", "Foot: 8 cm"), ("38-40", "in", "chest", "isn't a length", "28.5 or 28 3/4"), ("tall", "in", "height", "5'9\" or 175 cm"),
                                       ("", "cm", "waist", "Waist: type it like 72.5."), (None, "in", "waist", "Waist: type it like 28.5 or 28 3/4."), ("38 kg", "in", "chest", "isn't a length"), ("1e2", "cm", "chest", "isn't a length"), ("38 1/0", "in", "chest", "isn't a length")):
            with self.subTest(text=text, key=key), self.assertRaises(ValueError) as e: F.length(text, unit, key)
            for w in want: self.assertIn(w, str(e.exception))
            self.assertRegex(str(e.exception), r"[.?]$")

    def test_as_they_are_said(self):
        for cm, unit, key, want in ((97.79, "in", "chest", "38.5 in"), (96.52, "in", "chest", "38 in"), (97.79, "cm", "chest", "97.8 cm"), (98, "cm", "chest", "98 cm"), (175.26, "in", "height", "5′ 9″"), (176.53, "in", "height", "5′ 9.5″"),
                                    (182.88, "in", "height", "6′ 0″"), (182.7, "in", "height", "6′ 0″"), (175.26, "cm", "height", "175.3 cm")): self.assertEqual(F.say(cm, unit, key), want)
        for x, unit, key, want in (([96.52, 101.6], "in", "", "38 to 40 in"), ([None, 91.44], "in", "", "up to 36 in"), ([116.84, None], "in", "", "46 in or more"), ([76.2, 76.2], "in", "", "30 in"), ([88, 92], "cm", "", "88 to 92 cm"), ([None, None], "in", "", ""),
                                   ([175.26, 177.8], "in", "height", "5′ 9″ to 5′ 10″")): self.assertEqual(F.span(x, unit, key), want)

    def test_there_and_back(self):
        """What's shown can be typed again: it means the same, and looks the same afterwards."""
        r = random.Random(1)
        for m in F.MEASURES:
            lo, hi = F.CAN[m["key"]]
            for unit in ("in", "cm"):
                by = (.05 if unit == "cm" or m["key"] == "foot" else .05 * IN if m["key"] != "height" else .25 * IN) + .006
                for _ in range(120):
                    cm = round(r.uniform(lo + 1, hi - 1), 2); text = F.say(cm, unit, m["key"]); back = F.length(text, unit, m["key"])
                    self.assertAlmostEqual(back, cm, delta=by, msg=(m["key"], text)); self.assertEqual(F.say(back, unit, m["key"]), text)
                    n = r.randint(int(lo / F.FACTOR[unit]) + 1, int(hi / F.FACTOR[unit]) - 1) + r.randint(0, 9) / 10
                    if m["key"] not in ("height", "foot"): self.assertEqual(F.say(F.length(f"{n:g}", unit, m["key"]), unit, m["key"]), f"{n:g} {unit}")

    def test_what_ages(self):
        """The girth of a year ago counts still, one day more and it's time to measure again. The lengths of a grown-up stay."""
        self.assertEqual([F.old("chest", at, TODAY) for at in ("2025-12-24", "2025-12-23", "2024-03-12", "2026-12-24", "", None)], [False, True, True, False, False, False])
        self.assertEqual({k for k in F.KIND if F.old(k, "2019-05-01", TODAY)}, {"chest", "neck", "waist", "low_waist", "hips", "thigh"}); self.assertFalse(F.old("chest", "2019-05-01", ""))


class Cells(unittest.TestCase):
    """rng(): one cell of a chart."""

    def test_a_number_or_two(self):
        for want, texts in {(36, 36): ("36", "36.0", "36\"", "36\u201d", "36''", "36 in", "36in.", "36 inches", "(36)", "about 36", "36*", "~36"), (36.5, 36.5): ("36.5", "36,5", "36 1/2", "36\u00bd", "36 \u00bd", "36-1/2", "36 1/2\""),
                            (34, 36): ("34-36", "34 - 36", "34\u201336", "34\u201436", "34 ~ 36", "34 to 36", "34\"-36\"", "34\u201d \u2013 36\u201d", "34 in - 36 in", "34/36", "34 / 36", "34\n36", "34, 35, 36", "from 34 to 36"), (34, 36.5): ("34-36 1/2", "34 \u2013 36\u00bd", "34 to 36,5"),
                            (None, 34): ("under 34", "up to 34", "Up To 34\"", "< 34", "<34", "\u2264 34", "max. 34", "34 and under", "34 or less", "34 max", "to 34"), (46, None): ("46+", "46 +", "46\"+", "over 46", "> 46", "\u2265 46", "46 and up", "46 & up", "46 or more", "from 46", "46 plus")}.items():
            for t in texts:
                with self.subTest(text=t): self.assertEqual(inches(F.rng(t, "in")), list(want))

    def test_both_units_in_one_cell(self):
        for t in ("36-38 in / 91-97 cm", "36-38 (91-97)", "36-38\" (91-97cm)", "36 - 38 in (91 - 97 cm)", "91-97 cm / 36-38 in", "36\u201338\n91\u201397"):
            with self.subTest(text=t): self.assertEqual((inches(F.rng(t, "in")), F.rng(t, "cm")), ([36, 38], [91, 97]))
        self.assertEqual((F.rng("38 (97)", "cm"), inches(F.rng("38 (97)", "in"))), ([97, 97], [38, 38]))

    def test_the_unit(self):
        self.assertEqual((F.rng("91-97 cm", "in"), F.rng("91-97", "cm"), inches(F.rng("36", "in"))), ([91, 97], [91, 97], [36, 36]))
        self.assertEqual((F.rng("965 mm"), F.rng("97", "", "chest"), inches(F.rng("38", "", "chest"))), ([96.5, 96.5], [97, 97], [38, 38]))         # (nobody said: a chest of 97 in there isn't)
        self.assertEqual(inches(F.rng("5'9\" - 5'10\"", "cm", "height")), [69, 70]); self.assertEqual(inches(F.rng("5ft 9in", "in", "height")), [69, 69])

    def test_nothing_and_nonsense(self):
        for t in (None, "", " ", "-", "\u2013", "n/a", "N/A", "TBC", "/"): self.assertIsNone(F.rng(t, "in"), t)
        for t in ("regular", "see below", "282930", "3435", "36x34", "100%", "12 to", "1O6", "36-38 kg", "S", "36 1/29"): self.assertIsNone(F.rng(t, "in"), t)


class Charts(unittest.TestCase):
    def rows(self, text, type="tops", unit=""):
        return F.read_chart(text, unit, type)["rows"]

    def test_every_layout(self):
        """What real shops have, copied as a browser copies it."""
        self.assertGreater(len(FORMATS), 60); self.assertEqual(len({e["id"] for e in FORMATS}), len(FORMATS))
        for e in FORMATS:
            with self.subTest(layout=e["id"]):
                c, w = F.read_chart(e["text"], type=e["type"]), e["want"]
                if e["id"] in REFUSED:
                    self.assertEqual((c["rows"], c["measures"], w["rows"]), ([], [], 0)); self.assertTrue(c["problems"]); continue
                self.assertEqual((c["unit"], c["kind"], [r["size"] for r in c["rows"]]), (w["unit"], w["kind"], w["sizes"]))
                by = {r["size"]: r for r in c["rows"]}
                for size, key, lo, hi in w["cells"]: self.assertTrue(close(by[size].get(key), [lo, hi]), (size, key, by[size].get(key), [lo, hi]))
                self.assertEqual(set(c["measures"]), {k for r in c["rows"] for k in r} - {"size", "also", *F.SIZES_OF})

    def test_why_it_cant_be_read(self):
        """No rows, and a sentence with what's wrong and what to do."""
        why = {e["id"]: F.read_chart(e["text"], type=e["type"])["problems"] for e in FORMATS if e["id"] in REFUSED}
        self.assertEqual({k: len(v) for k, v in why.items()}, dict.fromkeys(REFUSED, 1))
        for k, want in {"no-a-paragraph": F.NO_TABLE, "no-numbers-without-sizes": F.NO_SIZES, "no-empty-cells": F.NO_NUMBERS, "no-conversions-only": F.ONLY_NAMES}.items(): self.assertEqual(why[k], [want])
        self.assertIn("This table only has \u201cHead girth (cm)\u201d.", why["no-hats"][0]); self.assertEqual(why["no-columns-out-of-step"][0], f"The sizes and the numbers don't line up: 6 sizes, but 14 numbers next to \u201cNeck\u201d. {F.BY_HAND}")
        for text, type, want in (("", "tops", F.NO_TABLE), ("Lovely jacket, true to size. Our model is 6'1\" and wears M.", "tops", F.NO_TABLE), ("S\t35-37\t29-31\nM\t38-40\t32-34\nL\t41-43\t35-37", "tops", F.NO_HEADINGS), ("Size\tAge\tChest\n4T\t4 years\t23\n5T\t5 years\t24", "tops", F.CHILDREN),
                                 ("Size\tHeight (cm)\tChest (cm)\n110\t104-110\t56\n116\t110-116\t58\n122\t116-122\t60", "tops", F.CHILDREN), ("US\tUK\tEU\n8\t7\t41\n9\t8\t42", "shoes", F.NO_FOOT), ("Size\tHeight (cm)\nS\t160-168\nM\t168-176\nL\t176-184", "tops", F.ONLY_HEIGHTS),
                                 ("Size\tChest (in)\tWaist (in)\nS\t29\t36\nM\t31\t38\nL\t33\t40\nXL\t35\t42", "tops", F.MIXED), ("Size\tChest (cm)\nS\t106\nM\t88\nL\t112\nXL\t94\nXXL\t106", "tops", F.APART),
                                 ("Size\n\nChest\n\nWaist\n\n34\n\n88\n\n72\n\n36\n\n92\n\n38\n\n96\n\n80", "tops", F.BREAKS)):
            with self.subTest(text=text): self.assertEqual([F.read_chart(text, type=type)[k] for k in ("rows", "problems")], [[], [want]])
        self.assertIn("\u201c282930\u201d under \u201cWaist\u201d", F.read_chart("Size\tWaist\tHip\nS\t282930\t363738\nM\t313233\t394041", type="pants")["problems"][0])

    def test_what_is_left_out_is_named(self):
        """The rest is read, and what isn't in it is said."""
        for text, sizes, want in (("Size\tChest\tWaist\nS\t35-37\t29-31\nM\t38-40\nL\t41-43\t35-37", ["S", "L"], "This line doesn't match the headings, so it's left out: \u201cM 38-40\u201d."), ("Size\tChest\tWaist\nS\t35\t29\nM\t38\t32\t44\nL\t41\t35", ["S", "L"], "\u201cM 38 32 44\u201d"),
                                  ("Size\tChest\tWaist\nS\t35\t29\n\t38\t32\nL\t41\t35\nXL\t44\t38", ["S", "L", "XL"], "This line has no size, so it's left out: \u201c38 32\u201d."), ("Size\tS\tM\tL\nChest\t35\t38\t41\nWaist\t29\t32", ["S", "M", "L"], "\u201cWaist\u201d has 2 numbers for 3 sizes, so it's left out."),
                                  ("Size\tS\tM\tL\nChest\t35\t38\t41\n\t29\t32\t36", ["S", "M", "L"], "This line has no heading, so it's left out: \u201c29 32 36\u201d."), ("Size\tChest\tWaist\nS\t35-37\t29-31\nM\t38-40\t3-34\nL\t41-43\t35-37", ["S", "M", "L"], "M: \u201c3-34\u201d under \u201cWaist\u201d can't be right, so it's left out."),
                                  ("Size\n\nChest\n\nWaist\n\nS\n\n35\n\n29\n\nM\n\n38\n\nL\n\n41\n\n35", ["S", "L"], "\u201cM 38\u201d"), ("Size\tChest\nS\t35\nM\nL\t41", ["S", "L"], "M has no numbers"), ("Size\tChest\tWaist\tHip\nS\t35\t29\t36\nM\t38\t32\t39\nL\t41\t35", ["S", "M", "L"], "there's nothing for L under \u201cHip\u201d"),
                                  ("Size\tWaist\tInseam\nS\t28\tShort 28 / Regular 30\nM\t30\tShort 28 / Regular 30", ["S", "M"], "The cells under \u201cInseam\u201d can't be read, so they're left out.")):
            with self.subTest(text=text):
                c = F.read_chart(text, type="tops"); self.assertEqual([r["size"] for r in c["rows"]], sizes); self.assertIn(want, " ".join(c["problems"]))
        many = lambda *short: F.read_chart("\n".join(["Size\tChest\tWaist\tHip", *(f"{n}\t{n / 2 + 32:g}\t{n / 2 + 25:g}" + f"\t{n / 2 + 34:g}" * (n not in short) for n in range(0, 30, 2))]), type="tops")
        c = many(4, 12, 14, 16, 20); self.assertEqual((len(c["rows"]), len(c["problems"]), c["problems"][-1]), (10, 3, "3 more lines are left out as well.")); self.assertIn("\u201c4 34 27\u201d", c["problems"][0])
        self.assertEqual([many(*range(4, 28, 2))[k] for k in ("rows", "problems")], [[], [F.BREAKS]])                                       # (most of them: then nothing can be trusted)

    def test_more_than_one_table(self):
        c = F.read_chart(TOPS + "\n\nWomen\nSize\tBust\tWaist\nXS\t31\t24\nS\t33\t26\nM\t35\t28"); self.assertEqual([r["size"] for r in c["rows"]], ["S", "M", "L", "XL"]); self.assertIn("There's another table below. Only the first one was read", c["problems"][0])
        c = F.read_chart("Size\tChest\tWaist\nSlim Fit\nS\t35-37\t29-31\nM\t38-40\t32-34\nRegular Fit\nS\t36-38\t30-32\nM\t39-41\t33-35", type="tops"); self.assertEqual(([inches(r["chest"]) for r in c["rows"]], c["problems"]), ([[35, 37], [38, 40]], ["There's more than one cut in this table. Only the first one was read."]))
        c = F.read_chart("Size\tS\tM\tL\nChest\t35-37\t38-40\t41-43\n\nSize\tS\tM\tL\nSleeve\t33\t34\t35", type="tops"); self.assertEqual((sorted(c["measures"]), c["problems"]), (["chest", "sleeve"], []))              # (the same sizes with another measure belong together)
        c = F.read_chart(TOPS + "\n" + "Free returns within 30 days. " * 3000, type="tops"); self.assertEqual((len(c["rows"]), c["problems"]), (4, [F.TOO_LONG]))

    def test_the_unit_they_asked_for(self):
        """A chart with both: the numbers of the unit that was asked for. Without a word about it, what the numbers can be."""
        both = "Size\tChest (in)\tChest (cm)\tWaist (in)\tWaist (cm)\nS\t35-37\t89-94\t29-31\t74-79\nM\t38-40\t97-102\t32-34\t81-86"
        self.assertEqual([(c["unit"], c["rows"][1]["chest"]) for u in ("", "in", "cm") for c in [F.read_chart(both, u, "tops")]], [("in", [96.52, 101.6]), ("in", [96.52, 101.6]), ("cm", [97, 102])])
        bare = "Size\tChest\tWaist\nS\t{}\t{}\nM\t{}\t{}"
        self.assertEqual([F.read_chart(bare.format(*n), type="tops")["unit"] for n in ((36, 30, 39, 33), (92, 76, 99, 84))], ["in", "cm"]); self.assertEqual(F.read_chart(bare.format(36, 30, 39, 33) + "\nAll measurements in inches", type="tops")["unit"], "in")
        self.assertEqual(F.read_chart("Size\tChest\nS\t36\nM\t39", "cm", "tops")["unit"], "cm")

    def test_flat_ones_count_double(self):
        """Clothes that were measured lying flat: a garment chart, all the way around."""
        for text in ("Size\tBody width\tLength\nS\t52\t68\nM\t55\t70", "Size\tChest (flat)\tLength\nS\t52\t68\nM\t55\t70", "\tS\tM\nPit to pit\t52\t55\nLength\t68\t70", "Size\t1/2 chest\tLength\nS\t52\t68\nM\t55\t70", "\u30b5\u30a4\u30ba\t\u7740\u4e08\t\u8eab\u5e45\nS\t68\t52\nM\t70\t55"):
            with self.subTest(text=text):
                c = F.read_chart(text, type="tops"); self.assertEqual((c["kind"], c["unit"], c["rows"][1]["g_chest"], c["rows"][0]["g_length"]), ("garment", "cm", [110, 110], [68, 68]))
        self.assertEqual(inches(self.rows("Size\tPit to pit\nS\t20.5\nM\t21.5")[0]["g_chest"]), [41, 41])
        c = F.read_chart("Size\tChest\tGarment chest\nS\t35-37\t42\nM\t38-40\t45", type="tops"); self.assertEqual((c["kind"], inches(c["rows"][1]["chest"]), inches(c["rows"][1]["g_chest"])), ("body", [38, 40], [45, 45]))

    def test_sizes_of_all_kinds(self):
        for names in (["30x30", "30x32", "32x30", "32x32"], ["W30 L32", "W32 L32"], ["US 6", "US 8", "US 10"], ["XS/S", "M/L"], ["36", "38", "40"], ["2XL", "3XL"], ["40R", "42R", "44L"], ["16W", "18W"], ["One Size"], ["P/S", "P/M"], ["EU 36", "EU 38"], ["XX-Small", "X-Small"]):
            with self.subTest(names=names): self.assertEqual([r["size"] for r in self.rows("Size\tWaist\tHip\n" + "\n".join(f"{x}\t{28 + n}\t{38 + n}" for n, x in enumerate(names)), "pants")], names)
        r = self.rows("Size\tUS\tEU\tBust (in)\nXS (0-2)\t0-2\t32-34\t32-33\nS (4-6)\t4-6\t36-38\t34-35"); self.assertEqual([(x["size"], x["also"]) for x in r], [("XS", "0-2, US 0-2, EU 32-34"), ("S", "4-6, US 4-6, EU 36-38")])
        r = self.rows("US\tEU\tUK\tCM\n8\t41 1/3\t7.5\t26\n8.5\t42\t8\t26.5", "shoes"); self.assertEqual([r[0][k] for k in ("us", "eu", "uk", "foot")], [[8, 8], [41.33, 41.33], [7.5, 7.5], [26, 26]])
        for text in ("CM\t26\t26.5\nUS\t8\t8.5\nEU\t41\t42", "US size  EU size  Foot (cm)\n8   41   26\n8.5  42   26.5", "US 8 8.5\nEU 41 42\nFoot length (mm) 260 265"): r = self.rows(text, "shoes"); self.assertEqual([[x[k][0] for k in ("us", "eu", "foot")] for x in r], [[8, 41, 26], [8.5, 42, 26.5]], text)

    def test_headings(self):
        """Many words for one measure, also in other languages."""
        for key, words in {"chest": "Chest, Bust, CHEST CIRCUMFERENCE, Chest (in), To fit chest, Brustumfang, Tour de poitrine, Pecho", "waist": "Waist, Natural waist, WAIST (CM), Taille (cm), Tour de taille, Cintura", "hips": "Hip, Hips, Seat, Low hip, H\u00fcfte, Tour de hanches, Cadera", "neck": "Neck, Collar, Kragenweite",
                           "sleeve": "CB sleeve, Center back sleeve length, Neck to cuff", "inseam": "Inseam, Inside leg, In seam, Schrittl\u00e4nge", "thigh": "Thigh, Oberschenkel", "foot": "Foot length, Heel to toe, Fu\u00dfl\u00e4nge", "height": "Height, Body height, K\u00f6rpergr\u00f6\u00dfe", "arm": "Arm length from shoulder, Shoulder to wrist",
                           "": "Underbust, High hip, Upper arm, Cuff, Back rise, Weight", None: "Size, Brand, US, Color, Choose waist size"}.items():
            for w in words.split(", "):
                h = F.head(w); self.assertEqual(h.key if h else None, key, w)
        for text, want in (("Size\tBrustumfang\tTaille\nS\t88-92\t76-80\nM\t96-100\t84-88", ["chest", "waist"]), ("Taille\tTour de poitrine\tTour de taille\nS\t88-92\t76-80\nM\t96-100\t84-88", ["chest", "waist"])): self.assertEqual(F.read_chart(text, type="tops")["measures"], want)

    def test_typed_by_hand(self):
        """Every way somebody would type a small chart gives the same rows."""
        want = [("S", [35, 37], [29, 31]), ("M", [38, 40], [32, 34]), ("L", [41, 43], [35, 37])]
        for text in ("Size Chest Waist\nS 35-37 29-31\nM 38-40 32-34\nL 41-43 35-37", "Size   Chest   Waist\nS   35 - 37   29 - 31\nM   38 - 40   32 - 34\nL   41 - 43   35 - 37", "size,chest,waist\nS,35-37,29-31\nM,38-40,32-34\nL,41-43,35-37", "Size; Chest; Waist\nS; 35-37; 29-31\nM; 38-40; 32-34\nL; 41-43; 35-37",
                     "| Size | Chest | Waist |\n|---|:---:|---|\n| S | 35-37 | 29-31 |\n| M | 38-40 | 32-34 |\n| L | 41-43 | 35-37 |", "S: chest 35-37, waist 29-31\nM: chest 38-40, waist 32-34\nL: chest 41-43, waist 35-37", "Chest: S 35-37, M 38-40, L 41-43\nWaist: S 29-31, M 32-34, L 35-37",
                     "Size S M L\nChest 35-37 38-40 41-43\nWaist 29-31 32-34 35-37", "S M L\nChest 35 to 37 38 to 40 41 to 43\nWaist 29 to 31 32 to 34 35 to 37", "Size\nChest\nWaist\nS\n35-37\n29-31\nM\n38-40\n32-34\nL\n41-43\n35-37", "Size / Chest / Waist\nS / 35-37 / 29-31\nM / 38-40 / 32-34\nL / 41-43 / 35-37"):
            with self.subTest(text=text):
                c = F.read_chart(text, type="tops"); self.assertEqual([(r["size"], inches(r["chest"]), inches(r["waist"])) for r in c["rows"]], want); self.assertEqual((c["unit"], c["kind"], c["problems"]), ("in", "body", []))
        r = self.rows("Size Chest\nS up to 36\nM 36 1/2 to 40\nL 40 1/2 and up"); self.assertEqual([inches(x["chest"]) for x in r], [[None, 36], [36.5, 40], [40.5, None]])

    def test_a_whole_page(self):
        """Everything selected and copied: with its table, with every cell on a line of its own, and with an empty line between them."""
        for text in (PAGE, PAGE.replace("\t", "\n"), PAGE.replace("\t", "\n").replace("\n", "\n\n")):
            c = F.read_chart(text, type="tops"); self.assertEqual([(r["size"], inches(r["chest"]), inches(r["waist"]), inches(r["sleeve"])[0]) for r in c["rows"]], [("S", [35, 37], [29, 31], 33), ("M", [38, 40], [32, 34], 33.5), ("L", [41, 43], [35, 37], 34.5), ("XL", [44, 46], [38, 40], 35.5)]); self.assertEqual(c["problems"], [])
        c = F.read_chart("Tops (in inches)\nSize XS S M L\nChest 33-35 35-37 38-40 41-43\nWaist 26-28 29-31 32-34 35-37\n\nHow to measure\nChest: Measure around the fullest part of your chest, keeping the tape level.\nWaist: Measure around the narrowest part.", type="tops"); self.assertEqual((len(c["rows"]), c["problems"]), (4, []))

    def test_the_text_of_a_chart(self):
        """as_text(): what they can change by hand, read back as it was."""
        for e in (e for e in FORMATS if e["id"] not in REFUSED):
            with self.subTest(layout=e["id"]):
                a = F.read_chart(e["text"], type=e["type"]); b = F.read_chart(F.as_text(a), a["unit"], a["type"])
                self.assertEqual([a[k] for k in ("unit", "kind", "type")], [b[k] for k in ("unit", "kind", "type")]); self.assertEqual(len(a["rows"]), len(b["rows"]))
                for x, y in zip(a["rows"], b["rows"]): self.assertTrue(x.keys() == y.keys() and x["size"] == y["size"] and x["also"] == y["also"] and all(close(x[k], y[k]) for k in x if k not in ("size", "also")), (x, y))
        self.assertEqual(F.as_text(chart(TOPS)).split("\n")[:3], ["Body measurements", "Size\tChest, around (in)\tWaist, around (in)", "S\t35 - 37\t29 - 31"]); self.assertEqual(F.as_text(chart(TOPS, rows=json.dumps(chart(TOPS)["rows"]))), F.as_text(chart(TOPS)))


# ---------------- made-up charts, a different one for every number ----------------
WORDS = {"chest": ("Chest", "Bust", "CHEST CIRCUMFERENCE", "Bust size"), "waist": ("Waist", "Natural waist"), "hips": ("Hips", "Seat", "Low hip"), "neck": ("Neck", "Collar"), "thigh": ("Thigh",), "inseam": ("Inseam", "Inside leg"), "sleeve": ("CB sleeve",),
         "g_chest": ("Garment chest",), "g_length": ("Length", "Body length"), "g_shoulders": ("Shoulder", "Shoulder width"), "g_hips": ("Garment hips",), "g_waist": ("Garment waist",)}
FROM = {"chest": (84, 4.5), "waist": (66, 4.5), "hips": (88, 4.5), "neck": (35.5, 1.2), "thigh": (50, 2.2), "inseam": (78, .6), "sleeve": (80, 1.2), "g_chest": (96, 5), "g_length": (66, 2), "g_shoulders": (41, 1.5), "g_hips": (98, 5), "g_waist": (78, 5)}          # the smallest size, a step
NAMES = (["XS", "S", "M", "L", "XL", "XXL"], ["Small", "Medium", "Large", "X-Large"], ["34", "36", "38", "40", "42", "44"], ["0", "2", "4", "6", "8", "10", "12"], ["XS/S", "M/L", "XL/XXL"], ["XS (0-2)", "S (4-6)", "M (8-10)", "L (12-14)"], ["1X", "2X", "3X"], ["EU 36", "EU 38", "EU 40", "EU 42"])
HOW = {"tab": lambda r: "\t".join(r), "pipe": lambda r: f"| {' | '.join(r)} |", "spaces": "   ".join, "semicolon": ";".join, "lines": "\n\n".join}


def made_up(r):
    """(its unit, the rows as they should be read, the headings, the cells of each size)"""
    unit, names, flat = r.choice(("in", "cm")), r.choice(NAMES), r.random() < .3
    keys = ["g_chest", "g_length", *r.sample(["g_shoulders", "g_waist", "g_hips"], r.randint(0, 2))] if flat else [*r.sample(["chest", "waist", "hips"], r.randint(1, 3)), *r.sample(["neck", "inseam", "sleeve"], r.randint(0, 2))]
    span, mark, shift = not flat and r.random() < .6, r.choice(("heading", "cells", "")), r.uniform(-2, 5)
    said = lambda x: f"{x:g}" if unit == "cm" or r.random() < .7 else f"{int(x)}{ {0: '', .25: ' 1/4', .5: ' 1/2', .75: ' 3/4'}[x % 1]}"
    rows, cells = [], []
    for n, name in enumerate(names):
        row, line = {"size": name.split(" (")[0]}, [name]
        for k in keys:
            at, step = FROM[k]; at += shift * (k.removeprefix("g_") in F.HALF)
            lo, hi = (round((at + step * x) / F.FACTOR[unit] * 4) / 4 for x in (n, n + .7 * (span and k != "inseam")))
            row[k] = [round(x * F.FACTOR[unit], 2) for x in (lo, hi)]; sign = {"in": '"', "cm": " cm"}[unit] * (mark == "cells")
            line.append(said(lo) + sign + (r.choice(("-", " - ", "–", " to ")) + said(hi) + sign) * (hi != lo))
        rows.append(row); cells.append(line)
    return unit, rows, ["Size", *(r.choice(WORDS[k]) + f" ({unit})" * (mark == "heading") for k in keys)], cells


class AnyChart(unittest.TestCase):
    """What has to be true for every chart, on made-up ones."""

    def same(self, c, rows):
        return len(c["rows"]) == len(rows) and all(x["size"] == y["size"] and x.keys() - {"also"} == y.keys() and all(close(x[k], y[k]) for k in y if k != "size") for x, y in zip(c["rows"], rows))

    def test_turned_around_shuffled_and_in_any_layout(self):
        """Sizes down the side or across the top, the columns in any order, with tabs, bars, spaces, semicolons or a cell a line: the same rows."""
        for seed in range(70):
            r = random.Random(seed); unit, rows, heads, cells = made_up(r)
            for how, line in HOW.items():
                order = [0, *r.sample(range(1, len(heads)), len(heads) - 1)]; grid = [[x[i] for i in order] for x in (heads, *cells)]
                for turned, g in ((False, grid), (True, [list(x) for x in zip(*grid)])):
                    text = ("\n\n" if how == "lines" else "\n").join(map(line, g)); c = F.read_chart(text, type="all")
                    self.assertTrue(c["unit"] == unit and self.same(c, rows), (seed, how, turned, text, c)); self.assertEqual(c["problems"], [], text)

    def test_the_corner_gets_lost(self):
        """A browser leaves no trace of an empty first cell."""
        for seed in range(40):
            r = random.Random(seed); unit, rows, heads, cells = made_up(r); grid = [heads, *cells]
            for g in (grid, [list(x) for x in zip(*grid)]):
                text = "\n".join("\t".join(x[1:] if n == 0 else x) for n, x in enumerate(g)); c = F.read_chart(text, type="all"); self.assertTrue(c["unit"] == unit and self.same(c, rows), (seed, text, c))

    def test_a_broken_line_is_never_read_wrongly(self):
        """A cell too few or too many, a heading or a size that's missing, a slip in a number: what comes out is right, and what doesn't is said."""
        seen = Counter()
        for seed in range(45):
            r = random.Random(seed); unit, rows, heads, cells = made_up(r); by = {x["size"]: x for x in rows}
            for how, line in HOW.items():
                for turned in (False, True):
                    for harm in ("missing", "extra", "slip", "words", "heading", "headings", "size"):
                        g = [list(x) for x in (zip(*[heads, *cells]) if turned else [heads, *cells])]; y, x = r.randrange(1, len(g)), r.randrange(1, len(g[0]))
                        if harm == "missing": del g[y][x]
                        elif harm == "extra": g[y].insert(x, r.choice(g[y][1:]))
                        elif harm == "slip": g[y][x] = r.choice(("3", "999", "0", "777-12"))
                        elif harm == "words": g[y][x] = r.choice(("see below", "???", "1O6"))
                        elif harm == "heading": del g[0][x]
                        elif harm == "headings": del g[0]
                        elif how in ("spaces", "lines"): del g[y][0]
                        else: g[y][0] = ""
                        text = ("\n\n" if how == "lines" else "\n").join(map(line, g)); c = F.read_chart(text, type="all"); got = {x["size"]: x for x in c["rows"]}; said = " ".join(c["problems"])
                        wrong = [(s, k) for s, x in got.items() for k, v in x.items() if k not in ("size", "also") and not close(v, by.get(s, {}).get(k))]; gone = [(s, k) for s, x in by.items() for k in x if k not in got.get(s, {})]
                        seen["wrong"] += bool(wrong) and "shorter than the others" not in said; seen["silent"] += bool(gone) and not said; seen["read"] += bool(got); seen["all"] += 1
        self.assertEqual(seen["wrong"], 0, seen); self.assertLessEqual(seen["silent"], 4, seen); self.assertGreater(seen["read"], seen["all"] * .6, seen)            # (silent: numbers that by chance look like the line above in the other unit)

    def test_nonsense(self):
        """Whatever is pasted: an answer in the same form, never a crash, and never nothing without a reason."""
        bits = "size S M L XL chest waist (in) cm 34-36 38 40 42 1/2 36½ \" ' – / ( ) up to < + 0 00 US 8 inseam length width flat 5'9\" 100% cotton , ; | - n/a 282930 胸囲 36\"x32 W30 / L32 one size and".split(" ")
        for seed in range(240):
            r = random.Random(seed); text = "".join(r.choice(bits) + r.choice((" ", "\t", "\n", "\t", "  ", "", "\n\n")) for _ in range(r.randint(1, 160)))
            if seed % 3:
                text = list(r.choice(FORMATS)["text"])
                for _ in range(r.randint(1, 16)): text[r.randrange(len(text))] = r.choice(("", "\t", "\n", " ", "-", "/", '"', "9", "x", "M"))
                text = "".join(text)
            c = F.read_chart(text, r.choice(("", "in", "cm")), r.choice(("tops", "pants", "shoes", "all", "", "dresses"))); self.assertEqual(set(c), {"unit", "kind", "type", "rows", "measures", "problems"}); self.assertTrue(c["rows"] or c["problems"], text)
            for x in c["rows"]:
                self.assertTrue(x["size"] and isinstance(x["also"], str)); v = [x[k] for k in x if k not in ("size", "also")]; self.assertTrue(all(len(q) == 2 and q != [None, None] and (None in q or q[0] <= q[1]) for q in v), (text, x))
            if c["rows"]:
                a = F.by_chart(c, body(chest=38, waist=32, low_waist=33, hips=39, thigh=23, foot=26.5, shoulders=18, arm=24, sleeve=33, neck=15, inseam=31, height=70), r.choice(("", "boxy", ("pants", "slim"))), TODAY, "in"); self.assertIn(a["size"], ["", *(x["size"] for x in F.for_who(c)["rows"])]); F.read_chart(F.as_text(c), c["unit"], c["type"])
        for text in ("1" * 20000, "\t" * 20000, "S\n" * 9000, "\n".join(str(n % 90) for n in range(6000)), "chest " * 3000, "(" * 9000, "36-" * 6000): self.assertEqual(F.read_chart(text)["rows"], [], text[:20])


class Answers(unittest.TestCase):
    """by_chart(): the size, and why."""

    def ask(self, text, b, cut="", unit="in", type="tops", who="men"):
        return F.by_chart(chart(text, type, who) if isinstance(text, str) else text, b, cut, TODAY, unit)

    def check(self, a, size, also, sure, *lines):
        self.assertEqual((a["size"], a["also"], a["sure"], a["lines"]), (size, also, sure, list(lines)))

    def test_a_chest_and_a_waist(self):
        a = self.ask(TOPS, body(chest=38.5, waist=32.5)); self.check(a, "M", ["S", "L"], "yes", "Your chest, 38.5 in, is M (38 to 40 in) on the chart.", "Your waist says the same."); self.assertEqual(a["why"], {"chest": "M", "waist": "M"})
        a = self.ask(TOPS, body(chest=38.5, waist=36)); self.check(a, "M", ["S", "L"], "yes", "Your chest, 38.5 in, is M (38 to 40 in) on the chart.", "Your waist, 36 in, would take L, so it may be tight there."); self.assertEqual(a["why"], {"chest": "M", "waist": "L"})
        self.check(self.ask(TOPS, body(chest=42, waist=30)), "L", ["M", "XL"], "yes", "Your chest, 42 in, is L (41 to 43 in) on the chart.", "Your waist, 30 in, would take S, so it will be loose there.")
        self.check(self.ask(TOPS, body(chest=38.5), unit="cm"), "M", ["S", "L"], "yes", "Your chest, 97.8 cm, is M (96.5 to 101.6 cm) on the chart.")
        self.check(self.ask(chart(TOPS, rows=json.dumps(chart(TOPS)["rows"])), {"chest": 97.79}), "M", ["S", "L"], "yes", "Your chest, 38.5 in, is M (38 to 40 in) on the chart.")                    # (as it lies in the table, and a bare number)

    def test_between_two_rows(self):
        """Within a centimeter of the border it's both, the nearer one first. Another measurement that's sure says which to try."""
        for n, size, also in ((40.4, "M", "L"), (40.6, "L", "M")):
            self.check(self.ask(TOPS, body(chest=n)), size, [also], "between", f"Your chest, {n} in, is between M (38 to 40 in) and L (41 to 43 in).", "M if you like it snug, L for more room.")
        for waist, size, also in ((33, "M", "L"), (36, "L", "M")):
            for n in (40.4, 40.6): self.check(self.ask(TOPS, body(chest=n, waist=waist)), size, [also], "between", f"Your chest, {n} in, is between M (38 to 40 in) and L (41 to 43 in).", "M if you like it snug, L for more room.", f"Your waist says {size}, so try that first.")
        self.assertEqual(self.ask(TOPS, body(chest=40.4, waist=34.5))["lines"][-1], "Your waist is between them too."); self.assertEqual([self.ask(TOPS, body(chest=n))["sure"] for n in (39.9, 40.05, 40.95, 41.05)], ["yes", "yes", "yes", "yes"])
        wide = "Size\tChest\nS\t34-36\nM\t40-42\nL\t46-48"; self.assertEqual([(a["size"], a["sure"]) for n in (37.2, 37.9, 38.1, 38.8) for a in [self.ask(wide, body(chest=n))]], [("S", "yes"), ("S", "between"), ("M", "between"), ("M", "yes")])          # (a gap: the nearer row)
        self.assertEqual(self.ask(wide, body(chest=37.2))["lines"], ["Your chest, 37.2 in, is nearest to S (34 to 36 in)."])

    def test_off_the_chart(self):
        self.check(self.ask(TOPS, body(chest=52)), "XL", ["L"], "off", "Your chest, 52 in, is over the largest size: XL ends at 46 in."); self.check(self.ask(TOPS, body(chest=31)), "S", ["M"], "off", "Your chest, 31 in, is under the smallest size: S starts at 35 in.")
        self.assertEqual([self.ask(TOPS, body(chest=n))["sure"] for n in (34.7, 46.3)], ["yes", "yes"])                                                                             # (a hair over: that's what a tape can tell)
        open_ = "Size\tChest\nS\tup to 36\nM\t36.5-40\nL\t40.5+"; self.assertEqual([(a["size"], a["sure"]) for n in (28, 52) for a in [self.ask(open_, body(chest=n))]], [("S", "yes"), ("L", "yes")]); self.assertEqual(self.ask(open_, body(chest=52))["lines"], ["Your chest, 52 in, is L (40.5 in or more) on the chart."])
        self.assertEqual(self.ask(PANTS, body(low_waist=32, hips=47), type="pants")["lines"], ["Your hips, 47 in, are over the largest size: 36 is for 42 in."])

    def test_a_size_without_a_number(self):
        """One in the middle is where it has to be; about one at the end nobody knows anything."""
        text = "Size\tChest\tWaist\nS\t35-37\t29-31\nM\t1O8\t32-34\nL\t41-43\t35-37\nXL\t-\t-"; self.assertEqual(F.read_chart(text, type="tops")["problems"], ["M: \u201c1O8\u201d under \u201cChest\u201d can't be right, so it's left out."])
        self.check(self.ask(text, body(chest=39, waist=33)), "M", ["S", "L"], "yes", "Your chest, 39 in, is between S (35 to 37 in) and L (41 to 43 in): that has to be M, which has no number there.", "Your waist says the same.")
        self.check(self.ask(text, body(chest=37.4)), "S", ["M"], "between", "Your chest, 37.4 in, is between S (35 to 37 in) and M.", "S if you like it snug, M for more room."); self.check(self.ask(text, body(chest=48)), "L", ["M", "XL"], "off", "Your chest, 48 in, is over the largest size with a number: L ends at 43 in.")
        flat = "Size\tChest\tLength\nS\t38\t27\nM\t40\t28\nL\t42\t29\nXL\t-\t-"; self.check(self.ask(flat, body(chest=46)), "L", ["M", "XL"], "off", "Even L, the largest with a number, is 4 in too small at your chest, 46 in."); self.assertEqual(self.ask(flat, body(chest=42))["lines"], ["Even L, the largest with a number, is no wider than your chest, 42 in."])

    def test_not_enough_to_say(self):
        """Then there's no size, and the line says what to add."""
        for text, type, b, want in ((TOPS, "tops", {}, "Add your chest: this chart goes by it."), (TOPS, "tops", body(foot=27, height=70), "Add your chest: this chart goes by it."), (PANTS, "pants", body(chest=38), "Add your pants waist: this chart goes by it."), (SHOES, "shoes", body(chest=38), "Add your foot length: this chart goes by it."),
                                    ("Size\tHip\nS\t36\nM\t38", "tops", body(chest=38, hips=38), "This chart has no chest, so it can't tell your size.")):
            with self.subTest(text=text): self.assertEqual(self.ask(text, b, type=type), {"size": "", "also": [], "sure": "", "lines": [want], "why": {}})
        self.assertEqual(self.ask(DRESS, {}, type="dresses", who="women")["lines"], ["Add your bust: this chart goes by it."])

    def test_only_one_measurement(self):
        self.check(self.ask(TOPS, body(waist=33)), "M", ["S", "L"], "yes", "Your waist, 33 in, is M (32 to 34 in) on the chart.", "Add your chest: for a top it says the most.")
        self.check(self.ask("Size\tWaist\nS\t28-30\nM\t31-33\nL\t34-36", body(chest=38, waist=32)), "M", ["S", "L"], "yes", "Your waist, 32 in, is M (31 to 33 in) on the chart.", "There's no chest on this chart, and for a top the waist alone says little.")
        self.check(self.ask(PANTS, body(waist=31), type="pants"), "31", ["30", "32"], "yes", "Your waist, 31 in, is 31 (31 in) on the chart.", "That's your waist. Pants sit lower, so add your pants waist to be sure."); self.assertEqual(self.ask(PANTS, body(hips=39), type="pants")["size"], "33")

    def test_an_old_girth(self):
        """Every sentence that uses one says from when it is."""
        a = self.ask(TOPS, body(chest=38.5) | body("2024-03-12", waist=36)); self.assertEqual(a["lines"], ["Your chest, 38.5 in, is M (38 to 40 in) on the chart.", "Your waist from March 2024, 36 in, would take L, so it may be tight there: measure again to be sure."])
        a = self.ask(TOPS, body("2024-03-12", chest=38.5, waist=32.5)); self.assertEqual(a["lines"], ["Your chest from March 2024, 38.5 in, is M (38 to 40 in) on the chart: measure again to be sure.", "Your waist from March 2024 says the same."])
        a = self.ask(PANTS, body("2019-05-01", inseam=29) | body(low_waist=32), type="pants"); self.assertEqual(a["lines"], ["Your pants waist, 32 in, is 32 (32 in) on the chart.", "The legs are about 3 in longer than yours: expect to hem."])           # (legs don't change)
        self.assertIn("at your chest from March 2024, 37 in: regular. Measure again to be sure.", self.ask(TEE, body("2024-03-12", chest=37))["lines"][0]); self.assertNotIn("from", " ".join(F.by_chart(chart(TOPS), body("2024-03-12", chest=38.5), "", "2025-03-12", "in")["lines"]))

    def test_a_dress_has_to_fit_everywhere(self):
        ask = lambda **b: self.ask(DRESS, body(**b), type="dresses", who="women")
        self.check(ask(chest=35.5, waist=28.5, hips=38.5), "M", ["S", "L"], "yes", "Your bust, 35.5 in, is M (35 to 36 in) on the chart.", "Your waist and hips say the same.")
        self.check(ask(chest=33.5, waist=26.5, hips=41), "L", ["M"], "yes", "Your hips, 41 in, are L (40.5 to 42 in) on the chart.", "Your bust and waist would take S, so it will be loose there.")
        self.check(ask(chest=34.5, waist=26.5, hips=36.5), "S", ["M"], "between", "Your bust, 34.5 in, is between S (33 to 34 in) and M (35 to 36 in).", "S if you like it snug, M for more room.", "Your waist and hips say S, so try that first.")
        self.assertIn("Your chest, 33.5 in", F.by_chart(chart(DRESS, "dresses", "unisex"), body(chest=33.5), "", TODAY, "in")["lines"][0])

    def test_pants(self):
        ask = lambda **b: self.ask(PANTS, body(**b), type="pants")
        self.check(ask(low_waist=32, hips=38, thigh=22.8, inseam=29), "32", ["31", "33"], "yes", "Your pants waist, 32 in, is 32 (32 in) on the chart.", "Your hips and thighs say the same.", "The legs are about 3 in longer than yours: expect to hem.")
        self.check(ask(low_waist=32, hips=38, thigh=24.1, inseam=32.2), "34", ["33", "36"], "yes", "Your thighs, 24.1 in, would take 34 (24 in), so that's the size.", "Your pants waist and hips would take 32, so it will be loose there and need a belt.", "The length is right.")
        self.check(ask(low_waist=32.4, hips=39, inseam=34), "33", ["32", "34"], "yes", "Your pants waist, 32.4 in, is between 32 (32 in) and 33 (33 in), and your hips settle it: 33.", "The legs are about 2 in shorter than yours.")
        self.assertEqual(ask(low_waist=34, hips=36, thigh=22)["size"], "34"); self.assertEqual(ask(low_waist=33, waist=30)["why"], {"low_waist": "33"})                      # (small hips don't make them smaller, and the waist where they sit counts)
        self.assertEqual([ask(low_waist=32, inseam=n)["lines"][-1] for n in (31.5, 32.5, 31.2, 28.1)], ["The length is right.", "The length is right.", "The legs are about 1 in longer than yours: expect to hem.", "The legs are about 4 in longer than yours: expect to hem."])
        self.assertEqual(self.ask(PANTS, body(low_waist=32, inseam=29), type="pants", unit="cm")["lines"][-1], "The legs are about 8 cm longer than yours: expect to hem.")

    def test_a_width_in_several_lengths(self):
        jeans = "Size\tWaist\tInseam\n" + "\n".join(f"{w}x{l}\t{w}\t{l}" for w in (30, 32, 34) for l in (30, 32, 34)); ask = lambda **b: self.ask(jeans, body(**b), type="pants")
        a = ask(low_waist=32, inseam=31.6); self.assertEqual((a["size"], a["sure"], a["lines"][-1]), ("32x32", "yes", "The length is right.")); a = ask(low_waist=32, inseam=29.6); self.assertEqual((a["size"], a["sure"]), ("32x30", "yes"))
        a = ask(low_waist=32); self.assertEqual((a["size"], a["also"], a["sure"], a["lines"][-1]), ("32x32", ["32x34"], "between", "It comes in 3 lengths: add your inseam to know which."))
        self.assertEqual([self.ask("Size\tChest\n40S\t40\n40R\t40\n40L\t40\n42S\t42\n42R\t42\n42L\t42", body(chest=40, height=h), type="jackets")["size"] for h in (66, 70, 74)], ["40S", "40R", "40L"])

    def test_shoes(self):
        ask = lambda foot: self.ask(SHOES, body(foot=foot), type="shoes")
        self.check(ask(26.5), "7.5", ["7", "8"], "yes", "Your foot, 26.5 cm, is 7.5 (26.5 cm) on the chart.", "That's US 8.5, UK 7.5, EU 42.")
        self.check(ask(26.74), "8", ["7.5"], "between", "Your foot, 26.7 cm, is between 7.5 (26.5 cm) and 8 (27 cm).", "Take 8: a shoe that's too short hurts.", "That's US 9, UK 8, EU 42.5."); self.assertEqual([ask(n)["sure"] for n in (31, 22)], ["off", "off"])
        c = F.read_chart("US\tUK\tEU\n8\t7\t41\n9\t8\t42", type="shoes"); self.assertEqual((c["rows"], c["problems"]), ([], [F.NO_FOOT]))
        rows = [{"size": "42", "also": "", "eu": [42, 42]}, {"size": "43", "also": "", "eu": [43, 43]}]; self.assertEqual(F.by_chart({"rows": rows, "type": "shoes"}, body(foot=26), "", TODAY, "in")["lines"], ["This chart has no length of the foot, only the names of the sizes."])

    def test_clothes_that_were_measured(self):
        """The room between them and the body, in words, and the size whose room suits the cut."""
        b = body(chest=37, shoulders=17.5, arm=23); ask = lambda how: self.ask(TEE, b, ("tops", how))
        self.check(ask("regular"), "M", ["S", "L"], "yes", "M leaves 4 in of room at your chest, 37 in: regular.", "S would leave 1 in (tight), L 7 in (loose).", "The sleeves are 1.5 in longer than your arms."); self.assertEqual(ask("fitted")["size"], "M")
        self.check(ask("boxy"), "L", ["M", "XL"], "yes", "L leaves 7 in of room at your chest, 37 in: loose.", "M would leave 4 in (regular), XL 10 in (oversized).", "The sleeves are 2 in longer than your arms.")
        self.check(ask("oversized"), "XL", ["L"], "yes", "XL leaves 10 in of room at your chest, 37 in: oversized.", "L would leave 7 in (loose).", "The shoulders are 2 in wider than yours, as this cut wants them.", "The sleeves are 2.5 in longer than your arms.")
        fine = "Size\tChest\tLength\n" + "\n".join(f"{n}\t{n}\t{n / 2 + 8:g}" for n in range(36, 50)); self.assertEqual([self.ask(fine, body(chest=36), ("tops", how))["size"] for how in ("fitted", "regular", "boxy", "oversized")], ["39", "41", "43", "46"])
        self.check(self.ask(TEE, body(chest=46)), "XL", ["L"], "off", "Even XL, the largest, leaves only 1 in of room at your chest, 46 in."); self.check(self.ask(TEE, body(chest=30)), "S", ["M"], "off", "Even S, the smallest, leaves 8 in of room at your chest, 30 in: it's made very wide.")
        self.check(self.ask(TEE, body(chest=37, shoulders=20.5)), "L", ["M", "XL"], "yes", "Your shoulders, 20.5 in, need L: M would be too tight there.", "L leaves 7 in of room at your chest, 37 in: loose.", "The shoulders are 2 in narrower than yours.")
        words = [self.ask("Size\tChest\tLength\nM\t{}\t28".format(36 + n), body(chest=36), ("tops", "oversized"))["lines"][0].split(": ")[1] for n in (2, 3.5, 4, 6, 6.5, 9, 9.5)]; self.assertEqual(words, ["fitted.", "fitted.", "regular.", "regular.", "loose.", "loose.", "oversized."])
        self.assertIn("(tight)", self.ask("Size\tChest\tLength\nS\t37.5\t27\nM\t39\t28\nL\t41\t29", body(chest=36), ("tops", "fitted"))["lines"][1])

    def test_pants_that_were_measured(self):
        flat = "SIZE\tWaist\tHip\tFront Rise\tThigh\tInseam\n30\t40\t52\t28\t30\t81\n32\t42.5\t54.5\t28.5\t31.5\t81\n34\t45\t57\t29\t33\t81"; ask = lambda **b: F.by_chart(chart(flat, "pants"), {k: {"cm": v, "at": "2026-11-01"} for k, v in b.items()}, ("pants", "straight"), TODAY, "cm")
        self.check(ask(low_waist=83, hips=99, thigh=57, inseam=79), "32", ["30", "34"], "yes", "32 leaves 2 cm of room at your pants waist, 83 cm: right.", "There's 10 cm at the hips (regular) and 6 cm at the thighs (slim).", "The legs are about 2 cm longer than yours: expect to hem.")
        self.check(ask(low_waist=79, hips=95, thigh=61.5), "34", ["32"], "yes", "Your thighs, 61.5 cm, need 34: 32 would be too tight there.", "34 leaves 11 cm at the pants waist (you'd need a belt), 19 cm at the hips (wide) and 5 cm at the thighs (slim).")
        self.assertEqual(ask(low_waist=95)["lines"], ["Even 34, the largest, is 5 cm too small at your pants waist, 95 cm."])

    def test_a_wide_cut(self):
        """The size of the chart is still the one to start from."""
        for how in ("boxy", "oversized"): self.check(self.ask(TOPS, body(chest=38.5), ("tops", how)), "M", ["S", "L"], "yes", "Your chest, 38.5 in, is M (38 to 40 in) on the chart.", f"It's cut {how} on purpose, so M is the size to start from.")
        self.check(self.ask(TOPS, body(chest=40.7, waist=36), "boxy"), "M", ["L"], "between", "Your chest, 40.7 in, is between M (38 to 40 in) and L (41 to 43 in).", "M if you like it snug, L for more room.", "Your waist says L.", "It's cut boxy on purpose, so M is the size to start from.")
        self.assertEqual(len(self.ask(TOPS, body(chest=52), "boxy")["lines"]), 1)

    def test_shirts_by_the_collar(self):
        text = "YOUR NECK\tBUY SHIRT SIZE\tYOUR CHEST (up to)\tSHIRT CHEST\n15.5\t15.5\t40\t45.5\n16\t16\t42\t47.5\n16.5\t16.5\t44\t49.5\n17\t17\t46\t51.5"
        self.check(self.ask(text, body(neck=16, chest=41)), "16", ["15.5", "16.5"], "yes", "Your neck, 16 in, is 16 (16 in) on the chart.", "Your chest says the same.", "The piece itself leaves 6.5 in of room at your chest: loose.")
        self.check(self.ask(text, body(neck=15.5, chest=43)), "16.5", ["16", "17"], "yes", "Your chest, 43 in, would take 16.5 (up to 44 in), so that's the size.", "Your neck, 15.5 in, would take 15.5, so it will be loose there.", "The piece itself leaves 6.5 in of room at your chest: loose.")


class AnyBody(unittest.TestCase):
    """What has to be true for every body and every chart."""
    CAN = {"chest": (70, 140), "waist": (55, 130), "low_waist": (58, 130), "hips": (75, 150), "thigh": (42, 80), "neck": (32, 50), "shoulders": (36, 56), "arm": (52, 70), "sleeve": (72, 95), "inseam": (66, 92), "foot": (21, 32), "height": (150, 205)}
    CUTS = [("tops", "fitted"), ("tops", "regular"), ("tops", "boxy"), ("tops", "oversized"), ("jackets", "regular"), ("pants", "wide"), ("pants", "slim"), ("dresses", ""), ""]

    def some_chart(self, r):
        """(a chart, {size: its place from small to large})"""
        kind = r.random()
        if kind < .25:              # widths in several lengths
            g, widths, lengths = r.choice(("", "g_")), sorted(r.sample(range(27, 42), r.randint(2, 6))), sorted(r.sample((28, 30, 32, 34), r.randint(1, 3)))
            rows = [{"size": f"{w}x{n}", "also": "", f"{g}waist": [round(w * IN, 2)] * 2, f"{g}inseam": [round(n * IN, 2)] * 2} for w in widths for n in lengths]
            return {"rows": rows, "type": "pants", "who": "men"}, {x["size"]: widths.index(int(x["size"][:2])) for x in rows}
        if kind < .4:
            at = r.uniform(21, 24); rows = [{"size": f"{36 + n}", "also": "", "eu": [36.0 + n] * 2, "foot": [round(at + n * .6, 1)] * 2} for n in range(r.randint(1, 9))]; return {"rows": rows, "type": "shoes", "who": "women"}, {x["size"]: n for n, x in enumerate(rows)}
        rows = made_up(r)[1]; at = {x["size"]: n for n, x in enumerate(rows)}
        for x in rows: x["also"] = ""
        if r.random() < .2: x = rows[0]; x.update({k: [None, v[1]] for k, v in x.items() if isinstance(v, list)})         # ("up to")
        if r.random() < .2 and len(rows[1]) > 3: del rows[1][r.choice([k for k in rows[1] if k not in ("size", "also")])]
        return {"rows": rows[::r.choice((1, 1, 1, -1))], "type": r.choice(("tops", "pants", "dresses", "jackets", "all")), "who": r.choice(("men", "women", "unisex"))}, at

    def some_body(self, r):
        return {k: {"cm": round(r.uniform(*v), 1), "at": r.choice(("2026-11-01", "2024-03-12"))} for k, v in self.CAN.items() if r.random() < .6}

    def test_an_answer_is_one_of_the_sizes_and_has_its_reason(self):
        for seed in range(400):
            r = random.Random(seed); c, at = self.some_chart(r); b = self.some_body(r)
            for unit in ("in", "cm"):
                a = F.by_chart(c, b, r.choice(self.CUTS), TODAY, unit); t = (seed, a)
                self.assertIn(a["sure"], ("yes", "between", "off", ""), t); self.assertEqual(bool(a["size"]), bool(a["sure"]), t); self.assertTrue(a["lines"], t)
                self.assertTrue({a["size"] or "S", *a["also"], *a["why"].values()} <= {*at, "S"} if a["size"] else not a["also"] and not a["why"], t); self.assertNotIn(a["size"], a["also"], t); self.assertTrue(a["why"].keys() <= b.keys(), t)
                if a["sure"] == "between": self.assertEqual(len(a["also"]), 1, t)
                for x in a["lines"]:
                    self.assertRegex(x, r"^[A-Z0-9].*\.$", t); self.assertNotRegex(x, r"None|  | [,.]|\.\.|\bnan\b|{|}", t); self.assertLess(len(x), 190, t); self.assertLess(x.count("measure again"), 2, t)
                    self.assertNotIn({"in": " cm", "cm": " in,"}[unit], x.replace("Your foot", "") if "foot" not in x and c["type"] != "shoes" else "", t)
                    for k, v in b.items():          # an old girth isn't used without its date
                        name = "bust" if k == "chest" and c["who"] == "women" else F.CALLED.get(k, k)
                        if F.old(k, v["at"], TODAY) and not (k == "waist" and "pants waist" in x): self.assertNotRegex(x, rf"(?i)\byour (?:[\w ]+(?:, | and ))?{name}(?! from)\b(?!: this| to be| says|:)", t)

    def test_growing_never_makes_it_smaller(self):
        for seed in range(130):
            r = random.Random(seed); c, at = self.some_chart(r); b = self.some_body(r); cut = r.choice(self.CUTS)
            for k in r.sample(list(self.CAN), 5):
                lo, hi = self.CAN[k]; was = -1
                for n in range(-3, 34):
                    a = F.by_chart(c, b | {k: {"cm": lo + (hi - lo) * n / 30, "at": "2026-11-01"}}, cut, TODAY, "in")
                    if a["size"]: self.assertGreaterEqual(at[a["size"]], was, (seed, k, n, a)); was = at[a["size"]]


class Which(unittest.TestCase):
    """which(): what they wrote down, then their own pieces, then the chart; and habit()."""

    @classmethod
    def setUpClass(cls):
        cls.men, cls.women, cls.shoes = chart(TOPS), chart(TOPS.replace("Chest", "Bust"), who="women", id=2), chart(SHOES, "shoes", id=5, brand="Harbor Row")
        cls.every = chart("Size\tChest (in)\tWaist (in)\tHips (in)\nS\t35-37\t29-31\t35-37\nM\t38-40\t32-34\t38-40\nL\t41-43\t35-37\t41-43", "all", id=3, brand="Mill & Mason")
        cls.line = chart("Size\tChest (in)\nS\t33-34\nM\t35-36\nL\t37-38\nXL\t39-40", name="Slim Oxford", id=4); cls.charts = [cls.men, cls.women, cls.every, cls.line, cls.shoes]
        cls.body = body(chest=41, waist=34, hips=40, foot=26.5, inseam=31); cls.own = K.sizes([cls.mine(f"Tee {n}", "S") for n in range(14)] + [cls.mine("Oxford Shirt", "M", "Mill & Mason"), cls.mine("Sweater", "L", "Mill & Mason")], TODAY)

    @staticmethod
    def mine(name, size, brand="Northfold", category="top"):
        return {"id": 1, "status": "owned", "brand": brand, "name": name, "category": category, "subcategory": "", "fit": "", "size": size, "purchase_date": "", "fits": ""}

    def ask(self, name="Crew T-Shirt", brand="Northfold", category="top", profile=None, learned=(), charts=None, b=None, unit="in", **more):
        return F.which({"name": name, "brand": brand, "category": category, **more}, {"sizing": "men"} | (profile or {}), list(learned), self.charts if charts is None else charts, self.body if b is None else b, TODAY, unit)

    def test_their_own_pieces_beat_the_chart(self):
        """Both are said when they disagree."""
        self.assertEqual(self.ask(learned=self.own), {"size": "S", "also": [], "from": "pieces", "lines": ["From 14 pieces of yours.", "The chart says L for a 41 in chest."], "chart": 1, "sure": "yes"})
        for n, line in ((36, "The chart says the same for a 36 in chest."), (40.5, "The chart says between M and L for a 40.5 in chest."), (55, "The chart has nothing for a 55 in chest.")): self.assertEqual(self.ask(learned=self.own, b=body(chest=n))["lines"][1], line)
        self.assertEqual(self.ask(learned=self.own, b=body("2024-03-12", chest=41))["lines"][1], "The chart says L for a 41 in chest from March 2024: measure again to be sure."); self.assertEqual(self.ask(learned=self.own, unit="cm")["lines"][1], "The chart says L for a 104.1 cm chest.")
        for charts, b in (([], None), (None, {})): self.assertEqual(self.ask(learned=self.own, charts=charts, b=b)["lines"], ["From 14 pieces of yours."])                                      # (no chart, or nothing measured: the pieces are enough)
        a = self.ask("Wool Crew Sweater", "Mill & Mason", learned=self.own); self.assertEqual((a["size"], a["from"], a["sure"], a["lines"][0]), ("M", "pieces", "between", "From 2 pieces of yours, which aren't all one size."))

    def test_what_they_wrote_down_beats_both(self):
        a = self.ask(profile={"top_regular": "M (crew neck)"}, learned=self.own); self.assertEqual((a["size"], a["from"], a["sure"], a["lines"]), ("M", "rule", "yes", ["You wrote it down for regular tops.", "But what you have of theirs is S (14 pieces).", "The chart says L for a 41 in chest."]))
        a = self.ask(profile={"top_regular": "S"}, learned=self.own, charts=[]); self.assertEqual((a["size"], a["chart"], a["lines"]), ("S", None, ["You wrote it down for regular tops.", "The 14 pieces of theirs you have say the same."]))
        a = self.ask("Court Sneakers", "Harbor Row", "shoes", {"shoe_us": "9"}); self.assertEqual((a["size"], a["lines"]), ("9", ["You wrote it down for shoes.", "The chart says 8.5 for a 26.5 cm foot."]))
        self.assertEqual(self.ask(profile={"top_regular": "M"}, learned=[]).keys(), {"size", "also", "from", "lines", "chart", "sure"}); self.assertEqual(self.ask("Boxy Tee", profile={"top_regular": "M", "top_boxy_cropped": "S"}, charts=[])["size"], "S")               # (each cut has its own)

    def test_only_a_chart(self):
        a = self.ask(); self.assertEqual((a["size"], a["also"], a["from"], a["chart"], a["sure"]), ("L", ["M", "XL"], "chart", 1, "yes")); self.assertEqual(a["lines"], F.by_chart(self.men, self.body, ("tops", "regular"), TODAY, "in")["lines"])
        self.assertIn("It's cut boxy on purpose, so L is the size to start from.", self.ask("Boxy Tee")["lines"]); self.assertEqual(self.ask(b={}), {"size": "", "also": [], "from": "", "lines": ["Add your chest: this chart goes by it."], "chart": 1, "sure": ""})
        nothing = {"size": "", "also": [], "from": "", "lines": [], "chart": None, "sure": ""}; self.assertEqual([self.ask(brand="Fennel Row"), self.ask(brand=""), self.ask("Silk Scarf", category="accessory"), self.ask(category="")], [nothing] * 4)

    def test_the_right_chart(self):
        """The one of this very product, then one for this kind of clothes, then the brand's for everything; men's, women's or everybody's."""
        self.assertEqual([self.ask(brand=b)["chart"] for b in ("northfold", "The Northfold Co.", "NORTHFOLD\u00ae", "North-fold Inc", "N\u00f3rthfold")], [1] * 5); self.assertEqual([self.ask(brand=b)["chart"] for b in ("Northfold Kids", "North", "Mill and Mason")], [None, None, 3])
        a = self.ask("Slim Oxford Shirt", b=body(chest=35.5)); self.assertEqual((a["chart"], a["size"]), (4, "M")); self.assertEqual(self.ask("Linen Shirt")["chart"], 1)
        self.assertEqual([self.ask(profile={"sizing": s})["chart"] for s in ("women", "men")], [2, 1]); self.assertIn("Your bust, 41 in,", self.ask(profile={"sizing": "women"})["lines"][0]); self.assertEqual(self.ask("Women's Crew T-Shirt")["chart"], 2)
        a = self.ask(profile={"sizing": ""}, charts=[self.women]); self.assertEqual((a["size"], a["lines"][-1]), ("L", "That's their women's chart.")); self.assertIsNone(self.ask(charts=[self.women])["chart"])
        self.assertEqual(self.ask(charts=[self.men | {"who": "unisex", "id": 9}])["chart"], 9); self.assertIsNone(self.ask(charts=[self.men | {"removed": 1}])["chart"]); self.assertEqual(self.ask(charts=[self.men, self.men | {"id": 8, "at": "2026-12-20"}])["chart"], 8)                    # (the newer one)
        a = self.ask("Wool Coat", category="outer"); self.assertEqual((a["size"], a["lines"][-1]), ("L", "That's their chart for tops.")); a = self.ask("Pleated Pants", "Mill & Mason", "bottom"); self.assertEqual((a["chart"], a["size"]), (3, "M")); self.assertIsNone(self.ask("Pleated Pants", category="bottom")["chart"])
        self.assertIsNone(self.ask("Crew T-Shirt", "Harbor Row")["chart"]); self.assertIsNone(self.ask("Canvas Sneakers", "Mill & Mason", "shoes")["chart"])                                                                                                                              # (a shoe chart is for shoes)

    def test_sizes_with_other_names(self):
        """Their 32 is the 32x34 of a chart, their M a Medium, their 12 the M of a chart that says so."""
        jeans = chart("Size\tWaist\tInseam\n" + "\n".join(f"{w}x{n}\t{w}\t{n}" for w in (30, 32, 34) for n in (30, 32, 34)), "pants"); own = lambda size, name="Straight Jeans", category="bottom": K.sizes([self.mine(f"{name} {n}", size, category=category) for n in range(3)], TODAY)
        a = self.ask("Straight Jeans", category="bottom", learned=own("32"), charts=[jeans], b=body(low_waist=32, inseam=34)); self.assertEqual((a["size"], a["lines"]), ("32", ["From 3 pieces of yours.", "The chart says the same for a 32 in pants waist."]))
        a = self.ask("Straight Jeans", category="bottom", charts=[jeans], b=body(low_waist=32, inseam=34)); self.assertEqual((a["size"], a["from"]), ("32x34", "chart"))
        for size, text in (("M", "Size\tChest\nSmall\t36\nMedium\t39\nLarge\t42"), ("12", "Size\tUS\tChest\nS\t8\t36\nM\t12\t39\nL\t16\t42"), ("3XL", "Size\tChest\n2X\t36\n3X\t39\n4X\t42")):
            self.assertEqual(self.ask("Tee", learned=own(size, "Tee", "top"), charts=[chart(text)], b=body(chest=39))["lines"], ["From 3 pieces of yours.", "The chart says the same for a 39 in chest."], size)

    def test_shoes_in_the_numbers_they_know(self):
        ask = lambda **p: self.ask("Court Sneakers", "Harbor Row", "shoes", p, b=body(foot=26.8)); a = ask(); self.assertEqual((a["size"], a["also"], a["sure"]), ("9", ["8.5"], "between")); self.assertIn("Take 8: a shoe that's too short hurts.", a["lines"])
        a = ask(size_system="EU"); self.assertEqual((a["size"], a["also"]), ("42.5 EU", ["42 EU"])); self.assertEqual(ask(size_system="UK")["size"], "8 UK")

    def test_what_the_shop_has(self):
        self.assertEqual(self.ask(sizes=["XS", "S"])["lines"][-1], "They don't have it in that size now, only in XS, S."); self.assertNotIn("They don't have it", " ".join(self.ask(sizes=["S", "M", "Large"])["lines"])); self.assertNotIn("They don't have it", " ".join(self.ask(sizes=[])["lines"]))

    def test_on_the_border_the_marked_size_is_the_reason(self):
        a = F.by_chart(chart("EU\tWaist (cm)\tHips (cm)\n46\t81.3\t94\n48\t85.3\t98\n50\t89.3\t102", "pants"), body(low_waist=33.25, hips=39.5), ("pants", "straight"), TODAY, "in")   # (hips of 100.3 cm are nearer to 50, but only just)
        self.assertEqual((a["size"], a["why"]), ("48", {"low_waist": "48", "hips": "48"})); self.assertIn("Your hips say the same.", a["lines"])

    def test_a_habit(self):
        """From two brands on, and only when most agree. A hint, it changes no size."""
        mens = [c for c in self.charts if c["who"] == "men"]; self.assertEqual(F.habit(self.own, self.charts, self.body, TODAY), ""); self.assertEqual(F.habit(self.own, mens, self.body, TODAY), "At 2 of 2 brands you wear one or two sizes smaller than the chart says.")
        two = [chart(TOPS), chart(TOPS, brand="Fennel Row", id=2), chart(TOPS, brand="Harbor Row", id=3)]; own = lambda *s: K.sizes([self.mine(f"Tee {n}", x, b) for b, x in zip(("Northfold", "Fennel Row", "Harbor Row"), s) for n in range(3)], TODAY); say = lambda *s, b=body(chest=42): F.habit(own(*s), two, b, TODAY)
        self.assertEqual(say("M", "M", "M"), "At 3 of 3 brands you wear one size smaller than the chart says."); self.assertEqual(say("XL", "XL"), "At 2 of 2 brands you wear one size larger than the chart says."); self.assertEqual(say("M", "S", "L"), "At 2 of 3 brands you wear one or two sizes smaller than the chart says.")
        self.assertEqual(say("L", "L"), "At 2 of 2 brands you wear what the chart says."); self.assertEqual([say("M"), say("M", "XL"), say("M", "M", b={}), F.habit([], two, self.body, TODAY)], [""] * 4); self.assertEqual(self.ask(learned=[])["size"], "L")


MENS, WOMENS = TOPS.replace(" (in)", ""), "Size\tBust\tWaist\tHip\nXS\t31-32\t24-25\t34-35\nS\t33-34\t26-27\t36-37\nM\t35-36\t28-29\t38-39\nL\t37-39\t30-32\t40-42\nXL\t40-42\t33-35\t43-45"
LEGS = "Size\tWaist\tHip\tInseam\nS\t29-31\t35-37\t31\nM\t32-34\t38-40\t32\nL\t35-37\t41-43\t33"
BOTH = "US Men\tUS Women\tUK\tEU\tCM\n6.5\t8\t6\t39\t24.5\n7\t8.5\t6.5\t40\t25\n7.5\t9\t7\t40.5\t25.5\n8\t9.5\t7.5\t41\t26"


class Mixed(unittest.TestCase):
    """What shops put side by side: men's and women's tables, sizes that overlap, several lengths, elastic waists."""

    def ask(self, text, b, type="tops", who="men", cut="", unit="in"):
        return F.by_chart(chart(text, type, who), b, cut, TODAY, unit)

    def test_the_table_for_them(self):
        """With several tables in a text the one that was asked for is read, and the others are always said."""
        there = "There's another table {}. Only {} was read: add the other one as a chart of its own, if you need it."
        for titles in (("Men's tops\n", "\n\nWomen's tops\n"), ("Men\n\n", "\n\nWomen\n\n"), ("", "\n\n"), ("Men\n", "\n\nHow to measure\nPut the tape around.\n\nWomen\n"), ("Men's sizes\n", "\n")):
            text = titles[0] + MENS + titles[1] + WOMENS
            for who, size, measures, said in (("men", "S", ["chest", "waist"], there.format("below", "the first one")), ("women", "XS", ["chest", "waist", "hips"], there.format("above", "the one for women"))):
                with self.subTest(titles=titles, who=who): c = F.read_chart(text, type="tops", who=who); self.assertEqual((c["rows"][0]["size"], c["measures"], c["problems"][:1]), (size, measures, [said] if titles[0] or who == "men" else [there.format("above", "the one for women")]))
        c = chart("Men's tops\n" + MENS + "\n\nWomen's tops\n" + WOMENS); self.assertEqual([F.by_chart(c, body(chest=n), "", TODAY, "in")["size"] for n in (36, 39, 42)], ["S", "M", "L"])
        same = WOMENS.replace("Bust", "Chest").replace("\tHip", "\tSeat"); c = F.read_chart(MENS + "\n\n" + same, type="tops", who="men"); self.assertEqual(c["rows"][0]["size"], "S"); self.assertIn("Nothing here says which of the tables is for men. Check that the right one was read.", c["problems"])

    def test_the_table_for_these_clothes(self):
        for a, b in (("Tops\n" + MENS, "Pants\n" + LEGS), ("Pants\n" + LEGS, "Tops\n" + MENS), (MENS, LEGS)):
            for type, want in (("tops", "chest"), ("pants", "inseam")):
                with self.subTest(first=a[:5], type=type): c = F.read_chart(a + "\n\n" + b, type=type); self.assertIn(want, c["measures"]); self.assertIn("another table", c["problems"][0])

    def test_sizes_that_overlap_are_no_steps_between(self):
        """S/M, M/L and One Size behind the others: nobody is told to buy an S/M because it stands between XL and 1X in the list."""
        costume = next(e["text"] for e in FORMATS if e["id"] == "us-costumes-one-size"); own = "Size\tBust\tWaist\tHip\nXS\t32-33\t25-26\t35-36\nS\t34-35\t27-28\t37-38\nM\t36-37\t29-30\t39-40\nL\t38-40\t31-33\t41-43\nXL\t41-43\t34-36\t44-46\nXS/S\t32-35\t25-28\t35-38\nM/L\t36-40\t29-33\t39-43\n2X\t48-50\t42-44\t51-53"
        for text, b, size in ((costume, body(hips=42.5), "XL"), (costume, body(hips=44), "XL"), (costume, body(hips=45), "1X"), (costume, body(chest=41), "XL"), (costume, body(hips=35), "S"), (own, body(chest=45, waist=38, hips=48), "XL"), (own, body(chest=49, waist=43, hips=52), "2X")):
            a = self.ask(text, b, "dresses", "women"); self.assertEqual(a["size"], size, a); self.assertFalse({"S/M", "M/L", "One Size", "XS/S"} & {*a["also"], *a["why"].values()}, a); self.assertNotIn("no number", " ".join(a["lines"]))
        self.assertEqual(self.ask(costume, body(hips=44), "dresses", "women")["lines"][0], "Your hips, 44 in, are between XL (40 to 42 in) and 1X (46 to 48 in).")
        first = "Size\tChest\nOne Size\t34-44\nS\t35-37\nM\t38-40\nL\t41-43"; self.assertEqual([self.ask(first, body(chest=n))["size"] for n in (36, 39, 42)], ["S", "M", "L"])          # (wherever it stands)

    def test_shoes_for_men_and_for_women(self):
        """Two columns for the US are two sizes: theirs is the one of whoever the chart is for, else of the sizes they buy, else both are said."""
        shoe = {"name": "Trail Runner", "brand": "Northfold", "category": "shoes"}; b = body(foot=25.5)
        for text in (BOTH, BOTH.replace("US Men\tUS Women", "US M\tUS W"), BOTH.replace("US Men\tUS Women", "Men's US\tWomen's US"), BOTH.replace("US Men\tUS Women", "Men\tWomen"), "\n".join("\t".join([x[1], x[0], *x[2:]]) for x in (line.split("\t") for line in BOTH.split("\n")))):
            c = chart(text, "shoes", "unisex"); self.assertEqual((c["rows"][2]["us_men"], c["rows"][2]["us_women"], "us" in c["rows"][2]), ([7.5, 7.5], [9, 9], False), text)
            for who, sizing, size in (("women", "", "9"), ("men", "", "7.5"), ("unisex", "women", "9"), ("unisex", "men", "7.5"), ("unisex", "", "M 7.5 / W 9")):
                a = F.which(shoe, {"sizing": sizing}, [], [c | {"who": who}], b, TODAY, "in"); self.assertEqual((a["size"], a["sure"]), (size, "yes"), (text, who, sizing))
            self.assertEqual(self.ask(text, b, "shoes", "women")["lines"], ["Your foot, 25.5 cm, is 9 (25.5 cm) on the chart.", "That's US 9, UK 7, EU 40.5."]); self.assertIn("That's US men's 7.5, US women's 9, UK 7, EU 40.5.", self.ask(text, b, "shoes", "unisex")["lines"])
            again = F.read_chart(F.as_text(c), c["unit"], "shoes"); self.assertEqual([[r[k] for k in ("size", "us_men", "us_women", "uk", "eu", "foot")] for r in again["rows"]], [[r[k] for k in ("size", "us_men", "us_women", "uk", "eu", "foot")] for r in c["rows"]])
        own = K.sizes([Which.mine(f"Runner {n}", "US 9", category="shoes") for n in range(2)], TODAY); self.assertIn("The chart says the same for a 25.5 cm foot.", F.which(shoe, {"sizing": "women"}, own, [chart(BOTH, "shoes", "women")], b, TODAY, "in")["lines"])
        only = chart("US Men\tEU\tCM\n7\t40\t25\n7.5\t40.5\t25.5", "shoes", "women"); a = F.which(shoe, {"sizing": "women"}, [], [only], b, TODAY, "in"); self.assertEqual((a["size"], a["lines"][-1]), ("40.5 EU", "That's US men's 7.5, EU 40.5."))          # (no women's number there: the men's isn't passed off as one)
        c = chart(SHOES, "shoes"); self.assertIs(F.for_who(c, "women"), c)

    def test_a_jacket_for_a_chest_of_40(self):
        """The number in 40R says whom it's for, whatever the jacket itself measures."""
        spec = "Suit jacket measurements (garment), inches\nSize\tChest\tShoulder\tLength\n" + "\n".join(f"{n}R\t{n + 3.5}\t{17 + (n - 36) / 4}\t{28.5 + (n - 36) / 4}" for n in range(36, 50, 2)); blazer = next(e["text"] for e in FORMATS if e["id"] == "us-blazer-lengths-in-the-size")
        for text in (spec, blazer): self.assertEqual([self.ask(text, body(chest=n, height=70), "jackets", cut=("jackets", "regular"))["size"] for n in (38, 40, 42)], ["38R", "40R", "42R"])
        a = self.ask(spec, body(chest=40), "jackets"); self.assertEqual((a["sure"], a["lines"]), ("yes", ["Your chest, 40 in, is what 40R is made for.", "40R leaves 3.5 in of room there: fitted.", "38R would leave 1.5 in (tight), 42R 5.5 in (regular)."]))
        a = self.ask(spec, body(chest=41), "jackets"); self.assertEqual((a["sure"], a["lines"][0]), ("between", "Your chest, 41 in, is between 40R and 42R: they're made for 40 and 42 in.")); self.assertEqual(self.ask(spec, body(chest=52), "jackets")["lines"][0], "Your chest, 52 in, is over the largest size: 48R is for 48 in.")
        eu = "Size\tChest\tLength\n" + "\n".join(f"{n}\t{n * 2 + 28}\t70" for n in (36, 38, 40, 42)); self.assertEqual(self.ask(eu, body(chest=36), "jackets", "women", ("jackets", "regular"))["lines"][0].split(" leaves")[0], "38")          # (an EU 38 isn't made for 38 in)

    def test_one_size_in_several_lengths(self):
        """Short, regular and long legs in columns of their own: which one to take, and hemming only when none is right."""
        text = "Size\tWaist\tHip\tShort inseam\tRegular inseam\tLong inseam\nS\t29-31\t35-37\t30\t32\t34\nM\t32-34\t38-40\t30\t32\t34\nL\t35-37\t41-43\t30\t32\t34"; last = lambda t, **b: self.ask(t, body(low_waist=33, **b), "pants")["lines"][-1]
        self.assertEqual([last(text, inseam=n) for n in (34, 32.2, 30, 36, 28)], ["Take the Long: its legs are 34 in, the right length.", "Take the Regular: its legs are 32 in, the right length.", "Take the Short: its legs are 30 in, the right length.", "Take the Long, it comes nearest: its legs are 34 in, 2 in shorter than yours.", "Take the Short, it comes nearest: its legs are 30 in, 2 in longer than yours, so expect to hem."])
        self.assertEqual(last(text), "It comes in short, regular and long: add your inseam to know which."); across = "Size\tS\tM\tL\nWaist\t29-31\t32-34\t35-37\nInseam - petite\t28\t28\t28\nInseam - regular\t30\t30\t30\nInseam - tall\t33\t33\t33"; self.assertEqual(last(across, inseam=33.2), "Take the Tall: its legs are 33 in, the right length.")
        c = chart(text, "pants"); self.assertEqual(c["measures"], ["waist", "hips", "inseam_short", "inseam", "inseam_long"]); again = F.read_chart(F.as_text(c), c["unit"], "pants"); self.assertEqual((again["rows"], again["problems"]), (c["rows"], []))

    def test_the_right_length_in_the_next_width(self):
        """W33 only comes too long, and W34 has their length: that one first, and the trade is said."""
        text = "Size\tWaist\tInseam\nW30/L30\t31\t30\nW31/L30\t32\t30\nW32/L30\t33\t30\nW33/L30\t34\t30\nW30/L32\t31\t32\nW32/L32\t33\t32\nW34/L32\t35\t32\nW33/L34\t34\t34\nW34/L34\t35\t34"; a = self.ask(text, body(low_waist=34, inseam=32), "pants")
        self.assertEqual((a["size"], a["also"], a["sure"], a["lines"]), ("W34/L32", ["W33/L34"], "between", ["Your pants waist, 34 in, is W33/L34 (34 in) on the chart.", "But the legs of W33/L34 are 2 in longer than yours. W34/L32 has your length and is 1 in wider at the waist, so try that first."]))
        self.assertEqual([self.ask(text, body(low_waist=34, inseam=n), "pants")["size"] for n in (30, 34)], ["W33/L30", "W33/L34"]); work = next(e["text"] for e in FORMATS if e["id"] == "dk-work-pants-w-l"); a = self.ask(work, body(low_waist=35, inseam=32), "pants", cut=("pants", "straight")); self.assertEqual((a["size"], a["lines"]), ("W34 / L32", ["W34 / L32 leaves 1 in of room at your pants waist, 35 in: right.", "The length is right."]))

    def test_large_sizes_that_lay_flat(self):
        """Nobody said that it's half the way around, but 28 in is no chest of a 1X."""
        plus = "Size\tChest\tLength\tSleeve\n1X\t28\t29\t9\n2X\t30\t30\t9.5\n3X\t32\t31\t10\n4X\t34\t32\t10.5"; self.assertEqual([inches(r["g_chest"])[0] for r in chart(plus)["rows"]], [56, 60, 64, 68]); a = self.ask(plus, body(chest=51), who="women"); self.assertEqual((a["size"], a["sure"]), ("1X", "yes"))
        for text, around in (("Size\tChest\tLength\nS\t71\t70\nM\t73\t72\nL\t75\t74", 142), ("Size\tChest\tLength\nS\t92\t66\nM\t97\t68", 92), ("Size\tBust\tLength\nS\t76\t58\nM\t80\t60", 76), ("Size\tBust\tInseam\n1X\t88\t78\n2X\t93\t78", 88)): c = F.read_chart(text, "cm", "tops"); self.assertEqual((c["rows"][0].get("g_chest") or c["rows"][0]["chest"])[0], around, text)
        self.assertEqual(F.read_chart("Size\tBust\tLength\nS\t82\t95\nM\t86\t96", "cm", "dresses")["rows"][0].get("g_chest", [82])[0], 82)

    def test_an_elastic_waist(self):
        """From relaxed to stretched is one range of the pants, and right is inside of it."""
        text = "Size\tWaist (relaxed)\tWaist (stretched)\tHip\tInseam\nS\t26\t34\t40\t28\nM\t28\t36\t42\t28.5\nL\t30\t38\t44\t29\nXL\t32\t40\t46\t29.5"; c = chart(text, "pants", "women"); self.assertEqual((c["kind"], inches(c["rows"][0]["g_waist"]), "waist" in c["rows"][0]), ("garment", [26, 34], False))
        a = self.ask(text, body(low_waist=32, hips=39.5), "pants", "women"); self.assertEqual((a["size"], a["also"], a["sure"]), ("M", ["L"], "between")); self.assertEqual(a["lines"][:2], ["The waist of M stretches from 28 to 36 in, and yours is 32 in.", "L would go around you as well."])
        self.assertEqual([self.ask(text, body(low_waist=n), "pants", "women")["size"] for n in (28, 31, 34, 37)], ["S", "M", "L", "XL"]); self.assertEqual(self.ask(text, body(low_waist=44), "pants", "women")["lines"], ["Your pants waist, 44 in, is over the largest size: XL stretches to 40 in."]); self.assertEqual(self.ask(text, body(low_waist=22), "pants", "women")["sure"], "off")
        self.assertEqual(F.read_chart(F.as_text(c), c["unit"], "pants")["rows"], c["rows"]); flat = "Size\tWaist relaxed\tWaist stretched\tHip\nS\t14\t20.5\t20\nM\t15\t21.5\t21"; self.assertEqual(inches(chart(flat, "pants")["rows"][0]["g_waist"]), [28, 41])

    def test_legs_only_where_there_are_some(self):
        every = chart("Size\tBust\tWaist\tHip\tInseam\nXS\t31-32\t24-25\t34-35\t30\nS\t33-34\t26-27\t36-37\t30.5\nM\t35-36\t28-29\t38-39\t31", "all", "women"); b = body(chest=32, waist=25, low_waist=27, hips=34.5, inseam=27)
        ask = lambda **i: " ".join(F.which({"brand": "Northfold", **i}, {"sizing": "women"}, [], [every], b, TODAY, "in")["lines"])
        self.assertNotIn("legs", ask(name="Midi Dress", category="dress")); self.assertNotIn("legs", ask(name="Linen Shorts", category="bottom", subcategory="shorts")); self.assertIn("The legs are about 3.5 in longer than yours: expect to hem.", ask(name="Wide Pants", category="bottom")); self.assertNotIn("legs", " ".join(F.by_chart(every, b, "", TODAY, "in")["lines"]))

    def test_the_sentences(self):
        """Names with a space, a neck that decides, two that are between, and one word for one number."""
        shirts = next(e["text"] for e in FORMATS if e["id"] == "us-dress-shirts-neck-and-sleeve"); a = self.ask(shirts, body(chest=39), cut=("tops", "regular")); self.assertIn("16 - 34/35 would leave 7 in (loose).", a["lines"]); a = self.ask(shirts, body(chest=44), cut=("tops", "regular")); self.assertIn("16 - 34/35 would leave 2 in (fitted), 17 - 34/35 6 in (regular).", a["lines"])
        a = self.ask(shirts, body(neck=16.5, chest=43), cut=("tops", "regular")); self.assertNotIn("loose", " ".join(a["lines"])); self.assertIn("The piece itself leaves 5 in of room at your chest: regular.", a["lines"])
        dress = "Size\tBust\tWaist\tHips\nS\t34-35\t26-27\t36-37\nM\t36-37\t28-29\t38-39\nL\t38-40\t30-32\t40-42"; a = self.ask(dress, body(chest=36, waist=29, hips=39.5), "dresses", "women"); self.assertEqual((a["sure"], a["lines"][1]), ("between", "Your hips, 39.5 in, are between M (38 to 39 in) and L (40 to 42 in)."))
        half = next(e["text"] for e in FORMATS if e["id"] == "se-tee-half-chest"); seen = {}
        for n in range(340, 480):
            for size, room, word in re.findall(r"(\S+) (?:would leave |leaves )?([\d.]+) in \((\w+)\)", " ".join(self.ask(half, body(chest=n / 10), cut=("tops", "regular"))["lines"])): seen.setdefault(room, set()).add(word)
        self.assertGreater(len(seen), 8); self.assertEqual({k: v for k, v in seen.items() if len(v) > 1}, {})
        a = F.by_chart(chart("Size\tBust (cm)\tWaist (cm)\tHips (cm)\n34\t80\t60\t86\n36\t84\t64\t90\n38\t88\t68\t94", "dresses", "women"), body(chest=32, waist=25.2, hips=35.4), "", TODAY, "cm"); self.assertEqual(a["lines"], ["Your bust, 81.3 cm, is between 34 (80 cm) and 36 (84 cm), and your waist settles it: 36.", "Your hips say the same."])

    def test_a_habit_needs_to_know_whose_charts(self):
        both = [chart(MENS, brand=b, id=n) for n, b in enumerate(("Northfold", "Fennel Row"))]; own = K.sizes([Which.mine(f"Tee {n}", "M", b) for b in ("Northfold", "Fennel Row") for n in range(2)], TODAY); more = [chart(WOMENS, who="women", brand=c["brand"], id=9 + c["id"], at="2026-12-20") for c in both]
        self.assertEqual((F.habit(own, both, body(chest=39), TODAY), F.habit(own, both + more, body(chest=39), TODAY)), ("At 2 of 2 brands you wear what the chart says.", ""))

    def test_a_long_text_takes_no_long_time(self):
        """One that repeats sizes, or headings, kept the server busy for a quarter of a minute."""
        for text in ("Size\tChest\n" + "S\t36\n" * 20000, ("Chest\nWaist\nHips\nInches\nCM\n" * 14 + "Size\tA\nS\t36\n") * 600, "Size\tChest\n" + "\n".join(f"{20 + n % 60}\t{30 + n % 60 / 2}" for n in range(20000))):
            at = time.process_time(); F.read_chart(text); self.assertLess(time.process_time() - at, 5, text[:20])


class Alone(unittest.TestCase):
    def test_it_only_calculates(self):
        """No clock, no file, no connection, no database, and nothing printed: what's known about a body goes nowhere but into the answer."""
        tree = ast.parse((ROOT / "robe/app/fit.py").read_text("utf8")); used = {a.name for x in ast.walk(tree) if isinstance(x, ast.Import) for a in x.names} | {x.module for x in ast.walk(tree) if isinstance(x, ast.ImportFrom)}
        self.assertEqual(used, {"__future__", "json", "math", "re", "unicodedata", "collections", "functools", "typing", "looks"}); self.assertFalse({x.func.id for x in ast.walk(tree) if isinstance(x, ast.Call) and isinstance(x.func, ast.Name)} & {"open", "print", "exec", "eval", "input", "__import__"})
        for x in ast.walk(tree):            # what's kept for the next time is about words of charts, never about a body
            if isinstance(x, ast.FunctionDef) and any("cache" in ast.unparse(d) for d in x.decorator_list): self.assertEqual(ast.unparse(x.args).split(":")[0], {"values": "cell", "size_name": "cell", "head": "text", "naming": "text", "wordy": "cell", "_plain": "size"}[x.name])



class OddShoes(unittest.TestCase):
    """Tables for women, or invented ones, that are called men's (they'd say US 11 to somebody who wears 8.5)."""
    A = {7: 23.5, 8: 24.1, 8.5: 24.6, 9: 25.1, 9.5: 25.4, 10: 25.9, 11: 26.7}
    B = {7: 23.5, 8: 24.1, 9: 24.8, 10: 25.4, 11: 26.0, 11.5: 26.4, 12: 26.7, 13: 27.3, 14: 27.9}
    FINE = {"On": {8: 26, 8.5: 26.5, 9: 27}, "Converse": {3: 22, 7: 25.5, 8: 26.5, 9: 27.5, 12: 30.5}, "the measuring board": {8: 25.4, 9: 26.2, 10: 27.1, 11: 27.9}}

    def chart(self, rows, who="men"):
        return {"brand": "Northfold", "who": who, "type": "shoes", "name": "", "kind": "body", "unit": "cm", "rows": [{"size": str(k), "us": [k, k], "foot": [v, v]} for k, v in rows.items()]}

    def test_not_used_and_it_says_why(self):
        for rows in (self.A, self.B):
            x = F.by_chart(self.chart(rows), {"foot": {"cm": 26.4, "at": "2026-12-24"}}, "", "2026-12-24", "in")
            self.assertEqual((x["size"], x["sure"]), ("", "")); self.assertIn("can't be a men's chart", x["lines"][0]); self.assertIn("women's table", x["lines"][0])

    def test_the_usual_ones_stay(self):
        for name, rows in self.FINE.items():
            with self.subTest(name):
                self.assertEqual(F.odd_shoes(self.chart(rows)), "")
        self.assertEqual(F.odd_shoes(self.chart(self.A, "women")), "")
        self.assertIn("men's table", F.odd_shoes(self.chart(self.FINE["On"], "women") | {"rows": [{"size": str(k), "us": [k, k], "foot": [v + .5, v + .5]} for k, v in self.FINE["On"].items()]}))

    def test_said_when_it_is_pasted(self):
        x = F.read_chart("US size\tFoot length (cm)\n" + "\n".join(f"{k}\t{v}" for k, v in self.A.items()), "cm", "shoes", "men")
        self.assertTrue(x["rows"]); self.assertIn("can't be a men's chart", x["problems"][0])
        self.assertFalse(any("can't be a" in p for p in F.read_chart("US size\tFoot length (cm)\n" + "\n".join(f"{k}\t{v}" for k, v in self.A.items()), "cm", "shoes", "women")["problems"]))


if __name__ == "__main__": unittest.main()
