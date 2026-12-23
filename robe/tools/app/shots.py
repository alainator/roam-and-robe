#!/usr/bin/env python3
"""The pictures of the app in its manifest (icons/shot-*.png: what the phone shows before installing). Again after a change of the look:  python3 robe/tools/app/shots.py  (needs Playwright)
Everything in them is MADE UP: a closet that isn't theirs, in a database of its own in a temporary folder, drawn clothes, a city and a forecast that aren't real. The real data is never opened."""
import datetime as dt, os, shutil, sys, tempfile, threading
from pathlib import Path
sys.dont_write_bytecode = True
TMP = tempfile.mkdtemp(prefix="wardrobe-shots-"); os.environ["DB_PATH"] = TMP + "/robe.db"; os.environ["LOGIN"] = "proxy"
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "app")]
import server as W  # noqa: E402
from icons import EXE, WWW  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

# ---- drawn clothes: {shape: svg of a 300 x 400 picture}, C = the color, D = a darker one for the seams
BODY = "M104 78 132 62c10 14 26 14 36 0l28 16"
DRAW = {
    "tee": f'<path fill="C" d="{BODY} 62 46-32 40-22-16v172c-36 8-72 8-108 0V148l-22 16-32-40z"/><path fill="none" stroke="D" stroke-width="3" d="M128 66c12 18 32 18 44 0M96 150v-22M204 150v-22M97 312c36 8 70 8 106 0"/>',
    "shirt": f'<path fill="C" d="{BODY} 34 22 30 176-26 8-24-116v156c-36 8-72 8-108 0V184L82 300l-26-8 30-176z"/><path fill="D" d="M130 62l20 24 20-24 6 6-14 34-12-14-12 14-14-34z"/><path fill="none" stroke="D" stroke-width="3" d="M150 88v258M96 184v-40M204 184v-40"/><g fill="D"><circle cx="156" cy="130" r="3"/><circle cx="156" cy="176" r="3"/><circle cx="156" cy="222" r="3"/><circle cx="156" cy="268" r="3"/></g>',
    "sweater": f'<path fill="C" d="{BODY} 36 24 28 180-30 8-22-112v128c-36 8-72 8-108 0V180l-22 112-30-8 28-180z"/><path fill="none" stroke="D" stroke-width="3" d="M126 66c14 20 36 20 48 0M96 180v-36M204 180v-36M97 294c36 8 70 8 106 0M48 270l30 8M252 270l-30 8"/><path stroke="D" stroke-width="2" d="M112 300v12M128 302v12M144 303v12M160 303v12M176 302v12M192 300v12"/>',
    "jacket": f'<path fill="C" d="{BODY} 38 24 30 172-32 10-22-106v142c-36 8-72 8-108 0V180l-22 106-32-10 30-172z"/><path fill="D" d="M126 60l24 20 24-20 8 12-22 26h-20l-22-26z"/><path fill="none" stroke="D" stroke-width="4" d="M150 96v230M96 180v-36M204 180v-36M108 238h28M164 238h28"/>',
    "jeans": '<path fill="C" d="M98 58h104l16 290h-52l-16-190-16 190H82z"/><path fill="none" stroke="D" stroke-width="3" d="M98 78h104M150 78v44M104 82c4 22 14 28 24 28M196 82c-4 22-14 28-24 28M84 332h50M166 332h50"/>',
    "shorts": '<path fill="C" d="M92 118h116l18 142h-66l-10-60-10 60H74z"/><path fill="none" stroke="D" stroke-width="3" d="M92 138h116M150 138v46M77 246h62M161 246h62"/>',
    "shoes": '<path fill="C" d="M52 214c26 4 40-14 48-30l34 6c10 20 34 32 66 36 30 4 50 10 52 34H50c-6-16-4-32 2-46z"/><path fill="D" d="M46 258h210c2 12-4 18-14 18H62c-10 0-16-6-16-18z"/><path fill="none" stroke="D" stroke-width="4" d="M136 196l-12 16M152 206l-12 16M170 214l-12 16"/>',
    "boots": '<path fill="C" d="M92 118h68c-4 40 0 62 20 76 20 12 66 12 72 48v16H86c-4-50 8-90 6-140z"/><path fill="D" d="M82 254h174c2 14-4 20-14 20H96c-10 0-14-6-14-20z"/><path fill="none" stroke="D" stroke-width="4" d="M156 150l-18 6M158 168l-18 8M166 184l-16 12"/>',
    "belt": '<path fill="none" stroke="C" stroke-width="26" d="M150 130a72 72 0 1 1-1 0z"/><rect x="128" y="108" width="46" height="44" rx="6" fill="none" stroke="#b9b4a8" stroke-width="8"/>'}
SHADES = {"White": "#f3f2ec", "Off white": "#ece4d2", "Light blue": "#a9c4de", "Navy": "#26345a", "Gray": "#9a9da2", "Charcoal": "#4b4e54", "Olive": "#6d7048", "Rust": "#a4552f", "Green": "#3c6b52", "Sand": "#cdb691", "Indigo": "#39497a", "Brown": "#6f4d35", "Black": "#2a2a2d"}
def photo(shape, color):
    c = SHADES[color]; d = "#" + "".join(f"{int(int(c[k:k + 2], 16) * .72):02x}" for k in (1, 3, 5))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 400" width="450" height="600"><rect width="300" height="400" fill="#ecebe8"/><ellipse cx="150" cy="{ {"shoes": 282, "boots": 280, "shorts": 270, "belt": 282}.get(shape, 352) }" rx="96" ry="9" fill="#d8d6d1"/>{DRAW[shape].replace("C" + chr(34), c + chr(34)).replace("D" + chr(34), d + chr(34))}</svg>'

# ---- a closet nobody has: (brand, name, color, shape, category, type, layer, warmth, formality, size, price)
T, B, O, S, A = "top", "bottom", "outer", "shoes", "accessory"
PIECES = [("Northfold", "Everyday Tee", "White", "tee", T, "tee", "base", 1, 1, "M", 24), ("Northfold", "Everyday Tee", "Navy", "tee", T, "tee", "base", 1, 1, "M", 24), ("Northfold", "Heavy Pocket Tee", "Green", "tee", T, "tee", "base", 1, 1, "M", 32), ("Pine & Loom", "Oxford Shirt", "Light blue", "shirt", T, "shirt", "base or mid", 2, 3, "M", 68),
          ("Pine & Loom", "Linen Shirt", "Off white", "shirt", T, "shirt", "base or mid", 1, 3, "M", 74), ("Tidewater", "Field Overshirt", "Olive", "jacket", T, "overshirt", "mid", 3, 2, "M", 98), ("Pine & Loom", "Lambswool Sweater", "Rust", "sweater", T, "sweater", "mid", 3, 3, "M", 89), ("Pine & Loom", "Fisherman Sweater", "Off white", "sweater", T, "sweater", "mid", 3, 3, "M", 120),
          ("Tidewater", "Zip Blouson", "Navy", "jacket", O, "jacket", "outer", 3, 2, "M", 140), ("Tidewater", "Rain Shell", "Charcoal", "jacket", O, "shell", "outer", 2, 2, "M", 165), ("Harbor Denim", "Straight Jeans", "Indigo", "jeans", B, "jeans", "", 2, 1, "32", 95), ("Harbor Denim", "Wide Chinos", "Sand", "jeans", B, "chinos", "", 2, 2, "32", 78),
          ("Harbor Denim", "Pleated Trousers", "Charcoal", "jeans", B, "trousers", "", 2, 3, "32", 88), ("Harbor Denim", "Easy Shorts", "Olive", "shorts", B, "shorts", "", 1, 2, "32", 45), ("Alder Shoe Co.", "Court Sneakers", "White", "shoes", S, "sneakers", "", 1, 1, "9", 85), ("Alder Shoe Co.", "Trail Boots", "Brown", "boots", S, "boots", "", 3, 2, "9", 190), ("Alder Shoe Co.", "Suede Loafers", "Sand", "shoes", S, "loafers", "", 2, 3, "9", 130), ("Alder Shoe Co.", "Leather Belt", "Brown", "belt", A, "belt", "", 1, 3, "M", 40)]
PICKS = [("Olive overshirt, white tee, indigo jeans", (5, 0, 10, 14), "Easy layers", "It starts cool and warms up by noon. The overshirt comes off and the outfit still works.", ["Leave the overshirt open", "Roll the jeans once"], ["Base: white tee", "Layer: olive overshirt"], "Olive and indigo are both quiet, the white tee keeps it fresh.", "One layer you can take off is all a day like this needs."),
         ("Rust sweater over a blue oxford, charcoal trousers", (6, 3, 12, 16), "Smart, not stiff", "The collar and a bit of the hem show, so the sweater looks put together without a jacket.", ["Let the shirt hem show a little", "Push the sleeves up indoors"], ["Base: light blue oxford", "Layer: rust sweater"], "One warm color, the rest is calm.", "A warm color looks best with calm neighbors."),
         ("Cream fisherman sweater, sand chinos, boots", (7, 1, 11, 15), "Tone on tone", "Cream and sand are close to each other, and the brown boots give the outfit some weight.", ["Keep the sweater untucked", "Let the chinos touch the boots"], ["Base: navy tee", "Layer: fisherman sweater"], "Light on top, darker toward the shoes.", "Two shades of one color always go together.")]
OUTFITS = [("Saturday market", "Errands, dry", 9, 19, "Sleeves rolled, tote bag.", (5, 0, 10, 14)), ("Gallery opening", "Evening out", 10, 22, "The loafers make it.", (4, 12, 16, 17)), ("Rain and errands", "Wet and windy", 6, 15, "Boots, and the shell on top.", (9, 7, 10, 15)), ("Office Friday", "Work", 12, 24, "Belt matches the boots.", (3, 11, 15, 17)), ("Warm afternoon", "Casual, warm", 21, 32, "", (2, 13, 14)), ("Cabin weekend", "Travel: the cabin", 2, 12, "Everything goes with everything.", (6, 8, 10, 15))]

def fill(page):
    """The made-up closet, through the server's own functions."""
    W.init(); day = lambda n: (dt.date.today() + dt.timedelta(days=n)).isoformat()
    with W.change() as c: W.set_settings(c, {"home": {"name": "Sample City", "lat": 41.9, "lon": -87.6, "tz": "", "country_iso": "US"}, "setup_done": True})
    W.ask_weather = lambda *a: {"now": [57, 56], "hours": {}, "where": [41.9, -87.6], "days": [{"date": day(n), "high_f": 68, "low_f": 49, "rain_pct": 10, "gust_mph": 9} for n in range(7)]}
    ids = []
    for brand, name, color, shape, cat, kind, layer, warmth, formality, size, price in PIECES:
        page.set_viewport_size({"width": 450, "height": 600}); page.set_content(f"<style>*{{margin:0}}svg{{display:block}}</style>{photo(shape, color)}"); jpg = page.screenshot(type="jpeg", quality=88)
        with W.change() as c:
            ids.append(W.insert_item(c, W.clean_item({"brand": brand, "name": name, "color_name": color, "category": cat, "subcategory": kind, "layer_role": layer, "warmth": warmth, "formality": formality, "size": size, "price": price, "purchase_date": "2026-03"})))
            W.new_photo(c, ids[-1], jpg, "")
    with W.change() as c:
        for name, occ, lo, hi, notes, p in OUTFITS:
            W.save_outfit(c, {"name": name, "occasion": occ, "min_temp_c": lo, "max_temp_c": hi, "notes": notes, "items": [{"item_id": ids[k]} for k in p]})
        for n, p in ((-1, 0), (-2, 1), (-3, 3), (-5, 2), (-6, 0), (-8, 1)):
            W.log_wear(c, {"date": day(n), "item_ids": [ids[k] for k in OUTFITS[p][5]]})
    W.store_picks([[{"name": n, "item_ids": [ids[k] for k in p], "influence": style, "why": why, "wear": wear, "layers": layers, "colors": colors, "tip": tip} for n, p, style, why, wear, layers, colors, tip in PICKS]])

if __name__ == "__main__":
    W.H.log_message = lambda *a: None
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=EXE); fill(b.new_page())
        srv = W.Server(("127.0.0.1", 0), W.H); threading.Thread(target=srv.serve_forever, daemon=True).start(); url = f"http://127.0.0.1:{srv.server_address[1]}/"
        for name, (w, h), scale, tab in (("shot-narrow-1", (360, 780), 3, "today"), ("shot-narrow-2", (360, 780), 3, "closet"), ("shot-wide-1", (1480, 924), 1, "today"), ("shot-wide-2", (1480, 924), 1, "outfits")):
            c = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=scale, is_mobile=w < 700, has_touch=True, locale="en-US", service_workers="block"); p = c.new_page(); p.goto(url + "#" + tab); p.wait_for_function("typeof S !== 'undefined' && S && T")
            p.add_style_tag(content="#tab-today>[data-id=onsite],.badge{display:none!important}#tab-today>[data-id=wx]{grid-column:1/-1!important}")   # (that panel speaks of their work)
            p.wait_for_timeout(700); p.screenshot(path=WWW / "icons" / f"{name}.png"); print(name, (WWW / "icons" / f"{name}.png").stat().st_size); c.close()
        b.close(); srv.shutdown()
    shutil.rmtree(TMP, ignore_errors=True)
