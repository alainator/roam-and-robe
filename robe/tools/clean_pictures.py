#!/usr/bin/env python3
"""Gives every piece its clean picture: cut out of its photo, drawn in its color when there's no photo, and a product picture as an offer for the ones a person
wears on the photo. The helper (runner/helper.py) does this for every new photo; this is for all of them at once, the first time, and for looking at them.

  python3 clean_pictures.py              only looks: pictures and sheets go to --out, the app stays as it is
  python3 clean_pictures.py --go         hands them in as well, the same way the helper does. Once more changes nothing
  python3 clean_pictures.py --check      what the app shows now, and what's still missing

  --app http://127.0.0.1:5932   a private copy (default: ROBE_API, or port 8080 of this machine)
  --out DIR                     default ~/clean-pictures
  --only 12,58                  only these pieces
  --again                       cut anew instead of taking the pictures that were looked at one by one (cuts/ and made/ next to pictures.py, or out/ in the workshop)

Photos stay as they are; a made picture is only ever offered beside the old one. Needs what runner/pictures.py needs, on the host, not in the container."""
import argparse
import io
import json
import re
import sys
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE.parent.parent / "runner", HERE.parent / "app") if p.is_dir()]
import looks as K  # noqa: E402
import pictures as X  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

LIGHT, DARK = ("#f6f3ec", "#ebe6db", "#1d1c1a", "#68635a"), ("#131210", "#cfc8bb", "#ece7de", "#a8a196")   # page, tile, ink, quiet: the app's own


def key() -> dict:
    """The apps at home take changes only from who has the key of the jobs."""
    f = Path(os.environ.get("RUNNER_KEY_FILE", "runner.key"))
    return {"X-Runner-Key": f.read_text().strip()} if f.is_file() else {}


def call(app: str, path: str, body=None):
    data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(app + path, data=data, method="POST" if data else "GET", headers={"Content-Type": "application/octet-stream" if isinstance(body, bytes) else "application/json"} | key())
    with urllib.request.urlopen(r, timeout=60) as a:
        out = a.read()
        return json.loads(out) if "json" in (a.headers.get("Content-Type") or "") else out


def ending(d: bytes) -> str:
    return "png" if d.startswith(b"\x89PNG") else "jpg" if d.startswith(b"\xff\xd8") else "webp"


def tasks(app: str, items: list) -> list:
    """What there is to do for these pieces, as the app would ask for it: [(task, piece, picture)]"""
    out = []

    def add(t: dict, i: dict, r: dict) -> None:
        out.append((t, i, r))
        how = "" if r["sure"] else "the photo stays: " + r["why"] if not r["webp"] else "an offer, " + r["why"]
        print(f"{i['id']:4} {t['kind']:5} {name_of(i):34.34} {str(r['w']) + ' x ' + str(r['h']) if r['webp'] else '-':10} {how}", flush=True)
    for i in items:
        if i["image"]:
            name = Path(i["image"]).name
            add({"kind": "cut", "item": i["id"], "photo": name}, i, X.cut(call(app, i["image"]), name))
            if made := X._ready("made", name):   # (one is only made when they ask for it; these lie ready)
                add({"kind": "make", "item": i["id"], "photo": name}, i, made)
        elif i["status"] in ("owned", "ordered") and i["category"] != "keepsake" and (shape := K.SHAPES.get(K.type_of(i))) and (color := K.hex_of(i["color_name"])):
            add({"kind": "draw", "item": i["id"], "as": shape, "hex": color}, i, X.draw(shape, color))
    return out


def hand_in(app: str, task: dict, r: dict) -> None:
    res = {"pic": ""}
    if r["webp"]:
        res = {"pic": call(app, f"/api/runner/file?{urllib.parse.urlencode({'item': task['item'], 'ext': ending(r['webp'])})}", r["webp"])["name"], "w": r["w"], "h": r["h"],
               "sure": bool(r["sure"]) and task["kind"] != "make", "made": {"draw": "drawn", "make": "made"}.get(task["kind"], "")}
    call(app, "/api/runner/did", {"task": task, "ok": True, "result": res})


def name_of(i: dict) -> str:
    return i.get("short") or " ".join(re.sub(r"\(.*?\)", " ", f"{i['color_name'].split(',')[0]} {i['name']}").split())


def tile(out: Image.Image, x: int, y: int, w: int, h: int, color: str, r: int = 16) -> None:
    m = Image.new("L", (w * 4, h * 4))
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), r * 4, fill=255)
    out.paste(color, (x, y), m.resize((w, h), Image.LANCZOS))


def font(size: int):
    for f in ("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(f).is_file():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def sheet(cells: list, title: str, colors: tuple, cols: int = 12, w: int = 170) -> Image.Image:
    """The closet as the app shows it. cells: [(name, small text, picture)]"""
    page, back, ink, quiet = colors
    h, gap, foot, top = round(w * 1.25), 16, 46, 74
    rows = -(-len(cells) // cols)
    out = Image.new("RGB", (cols * (w + gap) + gap, top + rows * (h + foot + gap) + 8), page)
    d, big, mid, low = ImageDraw.Draw(out), font(30), font(14), font(12)
    d.text((gap, 20), title, fill=ink, font=big)
    for n, (name, note, data) in enumerate(cells):
        x, y = gap + n % cols * (w + gap), top + n // cols * (h + foot + gap)
        tile(out, x, y, w, h, back)
        im = Image.open(io.BytesIO(data)).convert("RGBA")
        k = min(w * .82 / im.width, h * .84 / im.height)
        im = X._fit(im, im.width * k, im.height * k)
        out.paste(im, (x + (w - im.width) // 2, y + (h - im.height) // 2), im)
        while d.textlength(name, font=mid) > w and len(name) > 4:
            name = name[:-2].rstrip(" …") + "…"
        d.text((x, y + h + 5), name, fill=ink, font=mid)
        d.text((x, y + h + 25), note, fill=quiet, font=low)
    return out


def side_by_side(rows: list, colors: tuple, w: int = 210) -> Image.Image:
    """Each offer beside its photo. rows: [(name, photo, made picture)]"""
    page, back, ink, _ = colors
    h, gap, cols = round(w * 1.25), 18, min(4, len(rows))
    out = Image.new("RGB", (cols * (2 * w + 2 * gap) + gap, 74 + -(-len(rows) // cols) * (h + 56)), page)
    d = ImageDraw.Draw(out)
    d.text((gap, 20), "Made from the photo: use it, or keep the old one", fill=ink, font=font(30))
    for n, (name, photo, made) in enumerate(rows):
        x, y = gap + n % cols * (2 * w + 2 * gap), 74 + n // cols * (h + 56)
        p = Image.open(io.BytesIO(photo)).convert("RGB")
        k = min(w / p.width, h / p.height)
        p = X._fit(p, p.width * k, p.height * k)
        out.paste(p, (x + (w - p.width) // 2, y + (h - p.height) // 2))
        tile(out, x + w + 8, y, w, h, back)
        m = Image.open(io.BytesIO(made)).convert("RGBA")
        k = min(w * .82 / m.width, h * .84 / m.height)
        m = X._fit(m, m.width * k, m.height * k)
        out.paste(m, (x + w + 8 + (w - m.width) // 2, y + (h - m.height) // 2), m)
        d.text((x, y + h + 6), name, fill=ink, font=font(14))
    return out


KINDS = {"top": 0, "outer": 1, "bottom": 2, "shoes": 3, "accessory": 4}


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--app", default=os.environ.get("ROBE_API", "http://127.0.0.1:8080"))
    a.add_argument("--out", type=Path, default=Path.home() / "clean-pictures")
    a.add_argument("--only", default="")
    for k in ("--go", "--check", "--again"):
        a.add_argument(k, action="store_true")
    o = a.parse_args()
    app, only = o.app.rstrip("/"), {int(x) for x in o.only.split(",") if x.strip()}
    items = [i for i in call(app, "/api/state")["items"] if not only or i["id"] in only]
    items.sort(key=lambda i: (i["status"] not in ("owned", "ordered"), KINDS.get(i["category"], 5), K.type_of(i), i["id"]))
    o.out.mkdir(parents=True, exist_ok=True)
    if o.check:
        return check(app, items, o.out)
    if o.go and "cut" not in items[0]:
        sys.exit("This app doesn't know clean pictures yet: the new server goes live first.")
    if o.again:
        X._ready = lambda folder, name: None
    done = tasks(app, items)
    for t, i, r in done:
        if r["webp"]:
            f = o.out / {"cut": "cuts", "make": "made", "draw": "drawn"}[t["kind"]] / (Path(t["photo"]).stem if "photo" in t else str(i["id"]))
            f.parent.mkdir(exist_ok=True)
            f.with_suffix(".webp").write_bytes(r["webp"])
    shown = [(name_of(i), {"cut": "", "draw": "drawn"}[t["kind"]], r["webp"]) for t, i, r in done if t["kind"] != "make" and r["webp"]]
    for n, colors in (("light", LIGHT), ("dark", DARK)):
        sheet(shown, f"{len(shown)} pieces", colors).save(o.out / f"sheet-{n}.png")
    offers = [(name_of(i), call(app, i["image"]), r["webp"]) for t, i, r in done if t["kind"] == "make" and r["webp"]]
    if offers:
        side_by_side(offers, LIGHT).save(o.out / "offers.png")
    left = [name_of(i) for t, i, r in done if t["kind"] == "cut" and not r["webp"]]
    print(f"\n{len(shown)} pictures ({sum(len(x[2]) for x in shown) // 1000} KB), {len(offers)} offers, the photo stays for {len(left)}: {', '.join(left) or 'none'}. Look at {o.out}/sheet-light.png and sheet-dark.png.")
    if not o.go:
        return print("Nothing was changed. --go hands them in.")
    for t, i, r in done:
        try:
            hand_in(app, t, r)
        except urllib.error.HTTPError as e:
            print("not handed in:", i["id"], name_of(i), e.code, e.read()[:200])
    check(app, [i for i in call(app, "/api/state")["items"] if not only or i["id"] in only], o.out)


def outfits(app: str, items: list) -> list:
    """Their outfits as one picture each, as far as every piece has a clean one (or one that's offered): [(name, picture)]"""
    s, pic, own = call(app, "/api/state"), {}, {i["id"]: i for i in items}
    out = []
    for o in s["outfits"]:
        ps = [own[x["item_id"]] for x in o["items"] if x["item_id"] in own and own[x["item_id"]].get("rank", 9) != 9]
        if o.get("idea") or o.get("removed") or not ps or not all(i.get("cut") or i.get("offer") for i in ps):
            continue
        for i in ps:
            if i["id"] not in pic:
                pic[i["id"]] = call(app, (i.get("cut") or i["offer"])["src"])
        out.append((o["name"], X.outfit([{"id": i["id"], "rank": i["rank"], "kind": K.type_of(i), "warmth": i.get("warmth"), "webp": pic[i["id"]]} for i in ps], s["flat"], 900, None)))
    return out


def check(app: str, items: list, out: Path) -> None:
    """What the app shows now."""
    cells = [(name_of(i), {"made": "made", "drawn": "drawn"}.get(i["cut"]["made"], ""), call(app, i["cut"]["src"])) for i in items if i.get("cut")]
    if cells:
        sheet(cells, f"{len(cells)} pieces in the app", LIGHT).save(out / "in-the-app.png")
    if laid := outfits(app, items):
        page = Image.new("RGB", (4 * 376 + 16, -(-len(laid) // 4) * 432 + 16), LIGHT[0])
        for n, (name, data) in enumerate(laid):
            x, y, im = 16 + n % 4 * 376, 16 + n // 4 * 432, Image.open(io.BytesIO(data))
            tile(page, x, y, 360, 389, LIGHT[1], 24)
            im = X._fit(im, 360, 389)
            page.paste(im, (x, y), im)
            ImageDraw.Draw(page).text((x + 4, y + 393), name, fill=LIGHT[2], font=font(15))
        page.save(out / "outfits.png")
    print(f"In the app: {len(cells)} clean pictures, {sum(bool(i.get('offer')) for i in items)} offers waiting. Without one:",
          ", ".join(f"{i['id']} {name_of(i)}{'' if i['image'] else ' (no photo)'}" for i in items if not i.get("cut") and i["status"] in ("owned", "ordered")) or "none")


if __name__ == "__main__":
    main()
