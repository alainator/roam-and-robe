#!/usr/bin/env python3
"""Puts design/base/ into both pages, between its marks (tests/test_base.py checks that it's the same everywhere). Run it after a change there: python3 tools/base.py"""
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; part = lambda *f: "\n".join((ROOT / "design/base" / n).read_text("utf8").strip("\n") for n in f)
PARTS = (("/* BASE */", "/* /BASE */", part("serif.css", "base.css")), ("/* DESK */", "/* /DESK */", part("desk.css")), ("<!-- BASE -->", "<!-- /BASE -->", part("icons.svg")), ("// BASE", "// /BASE", part("base.js")))
for app in ("robe", "roam"):
    f = ROOT / app / "app/www/index.html"; was = page = f.read_text("utf8")
    for a, b, text in PARTS:
        page, n = re.subn(rf"^({re.escape(a)})\n.*?^({re.escape(b)})$", lambda m: f"{m[1]}\n{text}\n{m[2]}", page, count=1, flags=re.M | re.S)
        if n != 1: raise SystemExit(f"{app}: {a} isn't there")
    if page != was: f.write_text(page, "utf8")
    print(app, "changed" if page != was else "as it was")
