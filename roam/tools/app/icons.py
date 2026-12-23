#!/usr/bin/env python3
"""Draws the app's icons and renders them with the test browser (Playwright; no other library). Again after a change:  python3 roam/tools/app/icons.py [picture.png]
The same recipe as the wardrobe app's, so that the two look like siblings: a 512 grid, a two-tone background from top left to bottom right, a soft disc behind (r 196, white at 14%) and one white glyph
with round corners inside the middle 80%. any: a rounded square. maskable: the background goes to the edge, the phone cuts its own shape. mono: only the glyph, the phone colors it. picture.png: all of them, to look at."""
import os, sys
sys.dont_write_bytecode = True
from pathlib import Path
from playwright.sync_api import sync_playwright
EXE = os.environ.get("CHROME") or next((str(x) for x in sorted(Path.home().glob(".cache/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell"))), None)
WWW = Path(__file__).resolve().parents[2] / "app/www"
TOP, LOW = "#4d8bff", "#1d4ed8"
line = lambda d, w=30: f'<g fill="none" stroke="#fff" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round">{d}</g>'
CASE = line('<rect x="112" y="176" width="288" height="216" rx="34"/><path d="M200 176v-34a26 26 0 0 1 26-26h60a26 26 0 0 1 26 26v34M190 176v216M322 176v216"/>')
BULB = line('<path d="M206 322c0-34-54-58-54-122a104 104 0 0 1 208 0c0 64-54 88-54 122zM212 372h88M230 416h52"/>')
DAYS = line('<rect x="112" y="128" width="288" height="264" rx="34"/><path d="M112 212h288M186 92v64M326 92v64M200 298l40 40 76-76"/>')
def svg(glyph, shape="any", scale=1):
    if glyph is None: return main_icon(shape)
    grad = f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{TOP}"/><stop offset="1" stop-color="{LOW}"/></linearGradient></defs>'
    back = "" if shape == "mono" else grad + f'<rect width="512" height="512"{" rx=" + chr(34) + "112" + chr(34) if shape == "any" else ""} fill="url(#g)"/><circle cx="256" cy="256" r="196" fill="#fff" fill-opacity=".14"/>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">{back}{glyph if scale == 1 else f"<g transform={chr(34)}translate(256 256) scale({scale}) translate(-256 -256){chr(34)}>{glyph}</g>"}</svg>'
THREAD = '<path d="M760 392H256C256 392 134 268 134 200a122 122 0 0 1 244 0C378 268 256 392 256 392"/>'   # the pair: the line that leaves the pin in one icon is the hanger's in the other. It always runs to the edge
def main_icon(shape):
    m = line(THREAD, 34) + '<circle cx="256" cy="200" r="42" fill="#fff"/>'
    if shape in ("maskable", "mono"): m = '<g transform="translate(256 256) scale(.8) translate(-256 -246)">' + m + "</g>"
    s = svg(m, shape).replace('<circle cx="256" cy="256" r="196" fill="#fff" fill-opacity=".14"/>', "")
    return s if shape != "any" else s.replace("<rect ", '<clipPath id="c"><rect width="512" height="512" rx="112"/></clipPath><g clip-path="url(#c)"><rect ', 1).replace("</svg>", "</g></svg>")
FILES = {"icon-192": (None, "any", 192, 1), "icon-512": (None, "any", 512, 1), "maskable-512": (None, "maskable", 512, 1), "mono-512": (None, "mono", 512, 1), "apple-180": (None, "maskable", 180, 1),
         "packing-192": (CASE, "any", 192, .8), "ideas-192": (BULB, "any", 192, .8), "time-192": (DAYS, "any", 192, .8)}
def png(page, markup, size, path):
    page.set_viewport_size({"width": size, "height": size})
    page.set_content(f"<style>html,body{{margin:0;background:transparent}}svg{{display:block;width:{size}px;height:{size}px}}</style>{markup}")
    page.screenshot(path=path, omit_background=True)
if __name__ == "__main__":
    (WWW / "icons").mkdir(exist_ok=True)
    (WWW / "icon.svg").write_text(main_icon("any") + "\n")
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=EXE); pg = b.new_page(device_scale_factor=1)
        for name, (glyph, shape, size, scale) in FILES.items(): png(pg, svg(glyph, shape, scale), size, WWW / f"icons/{name}.png")
        if len(sys.argv) > 1:   # next to each other: as they are, cut to a circle, only the glyph, and small
            show = [(None, "any", 1, 180, ""), (None, "maskable", 1, 180, "clip-path:circle(50%)"), (None, "maskable", 1, 180, "clip-path:circle(40%)"), (None, "mono", 1, 180, "background:#444;border-radius:50%"), (None, "any", 1, 48, ""), (CASE, "any", .8, 96, ""), (BULB, "any", .8, 96, ""), (DAYS, "any", .8, 96, "")]
            pg.set_viewport_size({"width": 1240, "height": 210}); pg.set_content("<body style='margin:0;display:flex;align-items:center;background:#e9ecf1'>" + "".join(f'<div style="width:{w}px;height:{w}px;margin:10px;{css}">{svg(g, s, k)}</div>' for g, s, k, w, css in show)); pg.screenshot(path=sys.argv[1])
        b.close()
    print({f.name: f.stat().st_size for f in sorted((WWW / "icons").glob("*-*.png")) if not f.name.startswith("shot")})
