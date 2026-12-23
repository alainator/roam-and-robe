#!/usr/bin/env python3
"""Draws the app's icons and renders them with the test browser (Playwright; no other library). Again after a change:  python3 robe/tools/app/icons.py [picture.png]
The same recipe as the travel app's, so that the two look like siblings: a 512 grid, a two-tone background from top left to bottom right, a soft disc behind (r 196, white at 14%) and one white glyph
with round corners inside the middle 80%. any: a rounded square. maskable: the background goes to the edge, the phone cuts its own shape. mono: only the glyph, the phone colors it. picture.png: all of them, to look at."""
import os, sys
sys.dont_write_bytecode = True
from pathlib import Path
from playwright.sync_api import sync_playwright
EXE = os.environ.get("CHROME") or next(map(str, sorted(Path.home().glob(".cache/ms-playwright/chromium*/*/chrome-headless-shell"), reverse=True)), "chromium")
WWW = Path(__file__).resolve().parents[2] / "app/www"
TOP, LOW = "#b99a63", "#5a4a2e"
line = lambda d, w=30: f'<g fill="none" stroke="#fff" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round">{d}</g>'
SUN = line('<circle cx="256" cy="256" r="66"/><path d="M256 104v30M256 378v30M104 256h30M378 256h30M148.500 148.500l21.200 21.200M342.300 342.300l21.200 21.200M148.500 363.500l21.200-21.200M342.300 169.700l21.200-21.200"/>')
LOG = line('<path d="M196 116 104 168l30 82 40-14v156h164V236l40 14 30-82-92-52c-10 26-32 40-60 40s-50-14-60-40z"/><path d="M216 290l30 30 54-58"/>')
CLOSET = line('<rect x="132" y="104" width="248" height="280" rx="30"/><path d="M256 104v280M168 384v24M344 384v24M218 236v32M294 236v32"/>')
WISH = line('<path d="M256 392C150 318 108 262 108 206c0-46 34-82 78-82 30 0 56 16 70 44 14-28 40-44 70-44 44 0 78 36 78 82 0 56-42 112-148 186z"/>')
def svg(glyph, shape="any", scale=1):
    if glyph is None: return main_icon(shape)
    grad = f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{TOP}"/><stop offset="1" stop-color="{LOW}"/></linearGradient></defs>'
    back = "" if shape == "mono" else grad + f'<rect width="512" height="512"{" rx=" + chr(34) + "112" + chr(34) if shape == "any" else ""} fill="url(#g)"/><circle cx="256" cy="256" r="196" fill="#fff" fill-opacity=".14"/>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">{back}{glyph if scale == 1 else f"<g transform={chr(34)}translate(256 256) scale({scale}) translate(-256 -256){chr(34)}>{glyph}</g>"}</svg>'
THREAD = '<path d="M-240 392H376c30 0 42-34 18-52L256 240c0-18 10-28 24-37a48 48 0 1 0-72-42M256 240 118 340c-24 18-12 52 18 52"/>'   # the pair: the line that leaves the pin in one icon is the hanger's in the other. It always runs to the edge
def main_icon(shape):
    m = line(THREAD, 34)
    if shape in ("maskable", "mono"): m = '<g transform="translate(256 256) scale(.8) translate(-256 -246)">' + m + "</g>"
    s = svg(m, shape).replace('<circle cx="256" cy="256" r="196" fill="#fff" fill-opacity=".14"/>', "")
    return s if shape != "any" else s.replace("<rect ", '<clipPath id="c"><rect width="512" height="512" rx="112"/></clipPath><g clip-path="url(#c)"><rect ', 1).replace("</svg>", "</g></svg>")
FILES = {"icon-192": (None, "any", 192, 1), "icon-512": (None, "any", 512, 1), "maskable-512": (None, "maskable", 512, 1), "mono-512": (None, "mono", 512, 1), "apple-180": (None, "maskable", 180, 1),
         "today-192": (SUN, "any", 192, .8), "log-192": (LOG, "any", 192, .8), "closet-192": (CLOSET, "any", 192, .8), "wishlist-192": (WISH, "any", 192, .8)}
def png(page, markup, size, path):
    page.set_viewport_size({"width": size, "height": size})
    page.set_content(f"<style>html,body{{margin:0;background:transparent}}svg{{display:block;width:{size}px;height:{size}px}}</style>{markup}")
    page.screenshot(path=path, omit_background=True)
if __name__ == "__main__":
    (WWW / "icons").mkdir(exist_ok=True)
    (WWW / "icon.svg").write_text(main_icon("any") + "\n")
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=EXE); page = b.new_page(device_scale_factor=1)
        for name, (glyph, shape, size, scale) in FILES.items():
            png(page, svg(glyph, shape, scale), size, WWW / "icons" / f"{name}.png")
        if len(sys.argv) > 1:   # as a phone shows them: cut to a circle, only the middle 80%, in one color, small
            show = lambda g, s, w, css="", k=1: f'<div style="display:inline-block;margin:10px;width:{w}px;height:{w}px;overflow:hidden;{css}">{svg(g, s, k)}</div>'
            page.set_viewport_size({"width": 1500, "height": 240})
            page.set_content("<style>svg{width:100%;height:100%}</style><body style='margin:0;background:linear-gradient(90deg,#fff 50%,#222 50%)'>" + "".join([show(None, "any", 192), show(None, "maskable", 192, "border-radius:50%"), show(None, "maskable", 192, "clip-path:circle(40%)"),
                show(None, "mono", 192, "background:#445;border-radius:50%"), show(None, "any", 48), show(None, "maskable", 48, "border-radius:50%")] + [show(g, "any", 96, "", .8) for g in (SUN, LOG, CLOSET, WISH)] + [show(LOG, "any", 48, "", .8)]))
            page.screenshot(path=sys.argv[1])
        b.close()
    print({f.name: f.stat().st_size for f in sorted((WWW / "icons").iterdir())})
