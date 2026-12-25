"""The look both pages share: design/base/ stands in each of them unchanged, between the marks BASE and /BASE (style, icons, script). Change it there, then in both.
A page that doesn't have the marks yet still has its look of before; it is left out until it gets them."""
import re, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
BASE = {f: (ROOT / "design/base" / f).read_text("utf8").strip("\n") for f in ("serif.css", "base.css", "desk.css", "icons.svg", "base.js", "flat.js")}
PAGES = {n: (ROOT / n / "app/www/index.html").read_text("utf8") for n in ("robe", "roam")}
NEW = {n: p for n, p in PAGES.items() if "/* BASE */" in p}
marks_in = lambda page, m: len(re.findall(rf"^{re.escape(m)}$", page, re.M))   # (a line of its own: base.js speaks about its marks)


def between(page: str, a: str, b: str) -> str:
    at = re.search(rf"^{re.escape(a)}$", page, re.M).end()
    return page[at:at + re.search(rf"^{re.escape(b)}$", page[at:], re.M).start()].strip("\n")


STYLE, DESK, ICONS, SCRIPT = ("/* BASE */", "/* /BASE */"), ("/* DESK */", "/* /DESK */"), ("<!-- BASE -->", "<!-- /BASE -->"), ("// BASE", "// /BASE")


class Base(unittest.TestCase):
    def test_the_wardrobe_has_it(self):
        self.assertIn("robe", NEW)

    def test_each_part_stands_there_once_and_unchanged(self):
        for name, page in NEW.items():
            for marks, want in ((STYLE, BASE["serif.css"] + "\n" + BASE["base.css"]), (DESK, BASE["desk.css"]), (ICONS, BASE["icons.svg"]), (SCRIPT, BASE["base.js"])):
                with self.subTest(page=name, part=marks[0]):
                    self.assertEqual([marks_in(page, m) for m in marks], [1, 1]); self.assertEqual(between(page, *marks), want, f"differs from design/base: {name}, {marks[0]}")

    def test_both_pages_have_the_same(self):
        for marks in (STYLE, DESK, ICONS, SCRIPT):
            self.assertEqual(len({between(p, *marks) for p in NEW.values()}), 1, marks[0])

    def test_the_outfit_picture_is_the_wardrobes(self):
        self.assertEqual(between(PAGES["robe"], "// FLAT", "// /FLAT"), BASE["flat.js"])

    def test_every_icon_is_there(self):
        have = set(re.findall(r'<symbol id="i-([\w-]+)"', BASE["icons.svg"]))
        for name, page in NEW.items():
            used = set(re.findall(r"icon\('([\w-]+)'", page)) | set(re.findall(r'href="#i-([\w-]+)"', page))
            self.assertEqual(used - have, set(), name)

    def test_nothing_is_loaded_from_elsewhere(self):
        for name, page in NEW.items():
            self.assertNotRegex(page, r"<script[^>]+src=|<link[^>]+stylesheet|@import|url\((?!data:|#)[\"']?https?:", name)

    def test_the_page_colors_of_the_phone(self):
        for name, page in NEW.items():
            for color, scheme in (("#f6f3ec", "light"), ("#131210", "dark")): self.assertIn(f'<meta name="theme-color" content="{color}" media="(prefers-color-scheme: {scheme})">', page, name)


if __name__ == "__main__":
    unittest.main()
