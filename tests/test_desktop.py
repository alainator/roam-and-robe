"""The pages on a computer: what's only for a wide window can't touch the phone. (The look both apps share: design/base/desk.css)"""
import re, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
PAGES = {n: (ROOT / n / "app/www/index.html").read_text("utf8") for n in ("robe", "roam")}


def outside(css: str) -> str:
    """What of a style stands in no @media."""
    css, out, deep, at = re.sub(r"/\*.*?\*/", "", css, flags=re.S), "", 0, 0
    for m in re.finditer(r"@media[^{]*\{", css):
        if m.start() < at: continue
        out += css[at:m.start()]; deep, n = 1, m.end()
        while deep: deep += {"{": 1, "}": -1}.get(css[n], 0); n += 1
        at = n
    return out + css[at:]


class Phone(unittest.TestCase):
    def test_what_is_for_a_computer_needs_the_width(self):
        """Everything after DESK is in a @media from 840 px on; what isn't only takes something off the page."""
        for name, page in PAGES.items():
            css = page[page.index("/* DESK */"):page.index("</style>\n</head>")]; free = outside(css)
            for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", free):
                with self.subTest(page=name, rule=sel.strip()): self.assertTrue(body == "display:none" or sel.strip().startswith(".dropping"), body[:80])
            for m in re.findall(r"@media([^{]*)\{", css): self.assertRegex(m, r"min-width:(8[4-9]\d|9\d\d|\d{4})px", name)


if __name__ == "__main__": unittest.main()
