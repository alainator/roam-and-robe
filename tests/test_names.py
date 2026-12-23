"""No name twice at the top level of a page or a program: after a merge the second one silently replaces the first."""
import ast, collections, pathlib, re, unittest
ROOT = pathlib.Path(__file__).resolve().parent.parent
twice = lambda names: sorted(k for k, n in collections.Counter(names).items() if n > 1)


class Names(unittest.TestCase):
    def test_pages(self):
        for f in ("roam/app/www/index.html", "robe/app/www/index.html"):
            js = "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", (ROOT / f).read_text(), re.S))
            self.assertEqual(twice(a or b for a, b in re.findall(r"^(?:async )?function\*? (\w+)|^(?:const|let|var|class) (\w+)", js, re.M)), [], f)

    def test_programs(self):
        for f in [*ROOT.glob("*/app/*.py"), *ROOT.glob("runner/*.py")]:
            tree = ast.parse(f.read_text()); defs = lambda b: [x.name for x in b if isinstance(x, (ast.FunctionDef, ast.ClassDef))]
            self.assertEqual(twice(defs(tree.body)), [], f.name)
            for c in tree.body:
                if isinstance(c, ast.ClassDef): self.assertEqual(twice(defs(c.body)), [], f"{f.name}: {c.name}")


if __name__ == "__main__":
    unittest.main()
