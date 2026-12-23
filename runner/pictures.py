"""Pictures for both apps: a piece cut out of its photo, drawn or made for it, an outfit laid out as one picture, photos of trips and
dishes, page 1 of a ticket. The servers only store and serve them (they have no image library).

numpy, scipy and Pillow; onnxruntime for the model (optional: without it only photos on an even background are cut out well); ComfyUI for made pictures (optional); Ghostscript for tickets. Nothing here opens a connection:
photos() and dish() ask through the `get` they are given, make() asks ComfyUI.

Next to this file: shapes/ (the light gray clothes that draw() paints). In the worker's own folder (STATE_DIR), all optional: cuts.json, what a person decided about
single photos, by file name (no: leave the photo, and why. sure: use the cut although it runs over the edge. only/not: the person on it is cut away, what's nearer to the
color "only" than to those in "not" stays. in: only what lies inside this outline counts. off: outlines that don't belong to the piece. fill: light spots where the old
background shines through. tol: for the way without the model), and cuts/ and made/: pictures somebody looked at, by the name of the photo. They win over a new try."""
from __future__ import annotations

import html
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, unquote, urlencode

import numpy as np
from PIL import Image, ImageDraw, ImageOps
from scipy import ndimage as nd

HERE = Path(__file__).resolve().parent
OWN = Path(os.environ.get("STATE_DIR") or HERE)
MODELS = [os.environ.get("CUT_MODEL") or HERE / "models/birefnet-general.onnx"]   # BiRefNet general, MIT, 973 MB
SIDE, QUALITY = 900, 78      # the longest side of a cut-out (never enlarged), and its WebP quality
MEMORY_GB = 12               # the model needs 8 for ten seconds; with less than this free, it waits


class Busy(Exception):
    """Not now: ComfyUI doesn't answer, the server is short of memory, or a search is too busy. Try again later."""


# ---------------- small tools
def _open(data: bytes) -> Image.Image:
    """A photo the right way up, RGB; RGBA when it has see-through parts of its own."""
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
        im = im.convert("RGBA")
        if np.asarray(im.getchannel("A")).min() < 250:
            return im
    return im.convert("RGB")


def _webp(im: Image.Image, quality: int = QUALITY) -> bytes:
    out = io.BytesIO()
    im.save(out, "WEBP", quality=quality, method=5)   # (6 takes thirty times as long for one percent)
    return out.getvalue()


def _fit(im: Image.Image, w: float, h: float) -> Image.Image:
    """Another size, without the see-through parts bleeding into the edge."""
    size = max(1, round(w)), max(1, round(h))
    if im.size == size:
        return im
    return im.convert("RGBa").resize(size, Image.LANCZOS).convert("RGBA") if im.mode == "RGBA" else im.resize(size, Image.LANCZOS)


def _lab(rgb) -> np.ndarray:
    a = np.asarray(rgb, np.float32) / 255
    a = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
    x, y, z = a @ [.4124, .3576, .1805] / .9505, a @ [.2126, .7152, .0722], a @ [.0193, .1192, .9505] / 1.089
    x, y, z = (np.where(t > .008856, np.cbrt(t), 7.787 * t + 16 / 116) for t in (x, y, z))
    return np.stack([116 * y - 16, 500 * (x - y), 200 * (y - z)], -1)


def _rgb(lab: np.ndarray) -> np.ndarray:
    y = (lab[..., 0] + 16) / 116
    x, z = y + lab[..., 1] / 500, y - lab[..., 2] / 200
    x, y, z = (np.where(t > .206893, t ** 3, (t - 16 / 116) / 7.787) for t in (x, y, z))
    a = np.stack([x * .9505, y, z * 1.089], -1) @ np.array([[3.2406, -.9689, .0557], [-1.5372, 1.8758, -.2040], [-.4986, .0415, 1.0570]])
    return np.where(a <= .0031308, a * 12.92, 1.055 * np.clip(a, 0, None) ** (1 / 2.4) - .055).clip(0, 1) * 255


def _parts(fg: np.ndarray, least: float) -> np.ndarray:
    """Without the small bits (a logo in the corner of the photo, crumbs): parts of at least this share of the biggest stay."""
    lab, n = nd.label(fg)
    size = nd.sum(fg, lab, range(1, n + 1))
    return np.isin(lab, [k + 1 for k, s in enumerate(size) if s >= max(size) * least]) if n else fg


def _none(why: str) -> dict:
    return {"webp": None, "w": 0, "h": 0, "sure": False, "why": why}


def _done(im: Image.Image, sure: bool, why: str = "") -> dict:
    return {"webp": _webp(im), "w": im.width, "h": im.height, "sure": sure, "why": why}


def _ready(folder: str, name: str) -> dict | None:
    """The picture somebody looked at already, for exactly this photo."""
    if not re.fullmatch(r"\d+-\d+\.\w+", name or ""):
        return None
    f = OWN / folder / f"{Path(name).stem}.webp"
    if not f.is_file():
        return None
    data = f.read_bytes()
    w, h = Image.open(io.BytesIO(data)).size
    return {"webp": data, "w": w, "h": h, "sure": folder == "cuts", "why": "looked at"}


# ---------------- where the piece is in its photo
def model() -> Path | None:
    return next((Path(m) for m in MODELS if Path(m).is_file()), None)


def _memory() -> float:
    """GB that are free for a new program."""
    try:
        return int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1]) / 1e6
    except (OSError, TypeError):
        return 99.0


def _seen(im: Image.Image) -> np.ndarray:
    """The model's mask of a photo, 0 to 1. It runs in a program of its own, so the 8 GB are free again right after (about 20 seconds)."""
    with tempfile.TemporaryDirectory(prefix="cut-") as d:
        im.convert("RGB").save(f"{d}/photo.png", compress_level=1)
        p = subprocess.run(["nice", "-n", "10", sys.executable, "-W", "ignore", str(Path(__file__).resolve()), "mask", str(model()), d], capture_output=True, text=True, timeout=600)
        if p.returncode:
            raise Busy(f"The model stopped: {(p.stderr or '').strip()[-300:]}")
        return np.asarray(Image.open(f"{d}/mask.png"), np.float32) / 255


def _mask(path: str, d: str) -> None:
    """The program behind _seen(): photo.png in, mask.png out. Once for all of the photo, then once more for the piece alone, larger (seams, laces, the gap between two legs)."""
    import onnxruntime as ort
    o = ort.SessionOptions()
    o.enable_cpu_mem_arena = o.enable_mem_pattern = False   # (less memory, a little slower)
    o.intra_op_num_threads, o.log_severity_level = max(2, min(12, (os.cpu_count() or 4) // 2)), 3
    s = ort.InferenceSession(path, o, providers=["CPUExecutionProvider"])

    def look(im: Image.Image) -> np.ndarray:
        a = (np.asarray(im.resize((1024, 1024), Image.BICUBIC), np.float32) / 255 - [.485, .456, .406]) / [.229, .224, .225]
        y = s.run(None, {s.get_inputs()[0].name: a.transpose(2, 0, 1)[None].astype(np.float32)})[0][0, 0]
        if y.min() < 0 or y.max() > 1:
            y = 1 / (1 + np.exp(-y))
        return np.asarray(Image.fromarray((y * 255).clip(0, 255).astype(np.uint8)).resize(im.size, Image.BICUBIC))
    im = Image.open(f"{d}/photo.png").convert("RGB")
    m = look(im)
    ys, xs = np.where(m > 127)
    if len(ys):
        g = int(max(np.ptp(xs), np.ptp(ys)) * .08)
        x0, y0, x1, y1 = (int(v) for v in (max(0, xs.min() - g), max(0, ys.min() - g), min(im.width, xs.max() + g), min(im.height, ys.max() + g)))
        if (x1 - x0) * (y1 - y0) < .8 * im.width * im.height:
            m = np.zeros_like(m)
            m[y0:y1, x0:x1] = look(im.crop((x0, y0, x1, y1)))
    Image.fromarray(m).save(f"{d}/mask.png", compress_level=1)


def _studio(im: Image.Image, tol: float | None = None) -> tuple[np.ndarray, bool, str]:
    """The same without the model, for a photo on an even background: (mask, whether to trust it, why not)."""
    k = min(1, SIDE / max(im.size))
    a = np.asarray(im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS), np.float32)
    h, w, _ = a.shape
    b, rim = max(4, int(min(h, w) * .02)), np.zeros((h, w), bool)
    rim[:b] = rim[-b:] = rim[:, :b] = rim[:, -b:] = True
    ok = rim & (np.abs(a - np.median(a[rim], 0)).max(2) < 12)   # the background, a plane per color through the rim (light falls off a little to one side)
    even = ok.sum() / rim.sum()
    if even < .2:
        return np.zeros((im.height, im.width), np.float32), False, "a background that isn't even"
    yy, xx = np.mgrid[0:h, 0:w] / np.array([h, w]).reshape(2, 1, 1)
    grid = np.stack([np.ones((h, w)), xx, yy], 2)
    diff = a - grid @ np.linalg.lstsq(grid[ok], a[ok], rcond=None)[0]
    d, tone = nd.gaussian_filter(np.abs(diff).max(2), .7), diff.mean(2)
    soft = (tone < 0) & (tone > -46) & (np.abs(diff - tone[..., None]).max(2) < 5) & (nd.gaussian_gradient_magnitude(a.mean(2), 1.2) < 7)   # a shadow: darker, without a color of its own, no edge
    edges = nd.gaussian_gradient_magnitude(a.mean(2), 1.0) > 6

    def piece(t: float, shadows: bool) -> tuple:
        lab, _ = nd.label((d < t) | (soft & shadows))
        out = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
        fg = _parts(nd.binary_closing(nd.binary_opening(~np.isin(lab, list(out)), iterations=2), iterations=3), .12)
        if not fg.any():
            return fg, 1.0, 1.0, 1.0
        faint = (d[fg & ~nd.binary_erosion(fg, iterations=4)] < 10).mean()                       # an outline that hardly differs from the background
        p = np.pad(fg, 30)
        bites = ((nd.distance_transform_edt(nd.distance_transform_edt(~p) <= 22) > 22) & ~p).sum() / p.sum()   # what a closing by 22 px adds
        away, size = nd.distance_transform_edt(~fg), max(np.ptp(np.where(fg)[0]), np.ptp(np.where(fg)[1]))
        left = (edges & (away > 5) & (away < size * .12)).sum() / fg.sum()                       # edges that stay behind next to it: a white sole on white
        return fg, faint, bites, left
    fg, faint, bites, left = piece(tol or 4.0, True)
    good = faint <= .35 and bites <= .045 and left <= .004
    if not (good or tol):   # (white tees: their folds look like shadows)
        fg, faint, bites, left = min((piece(t, False) for t in (4.0, 3.2, 2.6)), key=lambda x: x[2] + x[3])
        good = bites <= .02 and left <= .004
    al = nd.gaussian_filter(nd.binary_erosion(fg, iterations=1).astype(np.float32), .8)
    mask = np.asarray(Image.fromarray((al * 255).astype(np.uint8)).resize(im.size, Image.BICUBIC), np.float32) / 255
    return mask, bool(good and even >= .85 and fg.any()), "" if good and even >= .85 else "an outline that isn't clear"


def _off_the_edge(m: np.ndarray) -> float:
    """How much of one side of the photo the piece runs over (the biggest share): legs, arms and a neck always do, a product photo never does."""
    fg = m > .5
    return max(fg[:2].any(0).mean(), fg[-2:].any(0).mean(), fg[:, :2].any(1).mean(), fg[:, -2:].any(1).mean())


def _skin(a: np.ndarray) -> np.ndarray:
    """What has the color of skin."""
    a = np.asarray(a, np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return (r > 90) & (r - g > 8) & (r - g < 75) & (g > b) & (r - b > 25) & (r - b < 130)


def _area(im: Image.Image, shapes: list) -> np.ndarray:
    """Outlines drawn by hand on a photo ([[x, y], ...], in shares of it) as a mask."""
    out = Image.new("1", im.size)
    for points in shapes:
        ImageDraw.Draw(out).polygon([(x * im.width, y * im.height) for x, y in points], fill=1)
    return np.asarray(out)


def _bigger(im: Image.Image, m: np.ndarray) -> tuple[Image.Image, np.ndarray]:
    """A small photo enlarged (up to three times) before a person's outlines are cut into it: plain cloth stays plain, and the edges get smooth."""
    ys, xs = np.where(m > .5)
    k = min(3, 1.15 * SIDE / max(1, np.ptp(ys), np.ptp(xs))) if len(ys) else 1
    if k <= 1:
        return im, m
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    return im, np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize(im.size, Image.BICUBIC), np.float32) / 255


def _only(im: Image.Image, m: np.ndarray, rule: dict) -> np.ndarray:
    """The person cut away: what's nearer to the piece's own color ("only") than to those of skin, hair and other clothes ("not") stays."""
    k = max(im.size) / 600
    lab = _lab(nd.gaussian_filter(np.asarray(im, np.float32), (k, k, 0)))
    far = [np.sqrt((((lab - _lab([int(c[n:n + 2], 16) for n in (1, 3, 5)])) * [.5, 1, 1]) ** 2).sum(-1)) for c in (rule["only"], *rule["not"])]
    ok = (nd.gaussian_filter((np.minimum.reduce(far[1:]) - far[0]).clip(-25, 25), 1.2 * k) > 0) & (m > .5)
    ok = nd.binary_fill_holes(_parts(nd.binary_opening(ok, iterations=round(2 * k)), .2))
    return np.minimum(m, nd.gaussian_filter(nd.binary_erosion(ok, iterations=max(1, round(.6 * k)), border_value=1).astype(np.float32), .8))


def _filled(im: Image.Image, m: np.ndarray, where: np.ndarray) -> Image.Image:
    """Light spots in a dark piece where the old background shines through get the color of the cloth next to them."""
    a = np.asarray(im, np.float32)
    spot = nd.binary_dilation(where & (_lab(a)[..., 0] > _main_color(im, m)[0][0] + 4), iterations=3)
    _, (iy, ix) = nd.distance_transform_edt(spot | (m < .97), return_indices=True)
    soft = nd.gaussian_filter(spot.astype(np.float32), 1.5)[..., None]
    return Image.fromarray((a * (1 - soft) + nd.gaussian_filter(a[iy, ix], (3, 3, 0)) * soft).round().astype(np.uint8))


def _finish(im: Image.Image, m: np.ndarray) -> Image.Image:
    """The piece alone, trimmed, at most SIDE px. The outermost pixels are a mix with the old background: they get the piece's own color, or a light rim shows on a dark tile."""
    al = ((m - .06) / .88).clip(0, 1)
    al[~_parts(al > .02, .01)] = 0
    ys, xs = np.where(al > .1)
    y0, y1, x0, x1 = max(0, ys.min() - 1), ys.max() + 2, max(0, xs.min() - 1), xs.max() + 2
    a, al = np.asarray(im, np.float32)[y0:y1, x0:x1], al[y0:y1, x0:x1]
    solid = nd.binary_erosion(al > .97, iterations=2, border_value=1)
    if solid.any():
        far, (iy, ix) = nd.distance_transform_edt(~solid, return_indices=True)
        inner = nd.gaussian_filter(a[iy, ix], (1, 1, 0))
        mix = ((far > 0) & (far <= 7) & (al < .99)) * (1 - al) ** .5   # (only what's half see-through; thin things such as laces, far from anything solid, keep theirs)
        a = a * (1 - mix[..., None]) + inner * mix[..., None]
    out = Image.fromarray(np.dstack([a, al * 255]).round().clip(0, 255).astype(np.uint8), "RGBA")
    k = min(1, SIDE / max(out.size))
    return _fit(out, out.width * k, out.height * k)


@lru_cache(1)
def _rules() -> dict:
    f = OWN / "cuts.json"
    return {k: v for k, v in json.loads(f.read_text()).items() if isinstance(v, dict)} if f.is_file() else {}


def cut(photo: bytes, name: str = "") -> dict:
    """The piece cut out of its photo: {"webp", "w", "h", "sure", "why"}. webp None: leave the photo as it is (a person is on it). sure False: only an offer.
    name: the photo's file name, for what was decided about it in cuts.json."""
    rule = _rules().get(name, {})
    if rule.get("no"):
        return _none(rule["no"])
    if got := _ready("cuts", name):
        return got
    im = _open(photo)
    if im.mode == "RGBA":   # somebody cut it out already
        m, sure, why = np.asarray(im.getchannel("A"), np.float32) / 255, True, ""
        im = im.convert("RGB")
    elif model() and "tol" not in rule:
        if _memory() < MEMORY_GB:
            raise Busy("Not enough free memory for the model just now.")
        m, sure, why = _seen(im), True, ""
    else:
        m, sure, why = _studio(im, rule.get("tol"))
    if rule.get("only") or rule.get("in"):
        im, m = _bigger(im, m)
    if rule.get("only"):
        m = _only(im, m, rule)
    soft = lambda outlines: nd.gaussian_filter(_area(im, outlines).astype(np.float32), max(im.size) / 1400)
    if rule.get("in"):
        m = m * soft(rule["in"])
    if rule.get("off"):
        m = m * (1 - soft(rule["off"]))
    share = float((m > .5).mean())
    if share < .01:
        return _none("nothing to cut out")
    if share > .97:
        return _none("no background around it")
    if not (rule.get("only") or rule.get("in") or rule.get("sure")) and _off_the_edge(m) >= .12:
        if (_skin(im) & (m > .5)).sum() >= .06 * (m > .5).sum():
            return _none("a person")
        sure, why = False, "it runs over the edge of the photo"
    if ((m > .1) & (m < .9)).sum() > .12 * (m > .5).sum():
        sure, why = False, "an outline that isn't clear"
    if rule.get("fill"):
        im = _filled(im, m, _area(im, rule["fill"]))
    return _done(_finish(im, m), bool(any(rule.get(k) for k in ("sure", "only", "in", "tol")) or sure), why)


# ---------------- drawn: a piece without a photo
def shapes() -> list:
    return sorted(f.stem for f in (HERE / "shapes").glob("*.webp"))


def draw(shape: str, hex: str) -> dict:
    """A drawn stand-in ("tee", "#1d4650"): the light gray one from shapes/ in that color. Folds and seams stay visible, also on black."""
    if shape not in shapes() or not re.fullmatch(r"#[0-9a-fA-F]{6}", hex or ""):
        return _none(f"no drawing for {shape} {hex}")
    a = np.asarray(Image.open(HERE / "shapes" / f"{shape}.webp").convert("RGBA"), np.float32)
    s = a[..., :3].mean(2) / 224                       # 1 = the plain cloth (the shapes are stored so that it is 224), less in a fold, a little more where light falls on it
    c = np.array([int(hex[n:n + 2], 16) for n in (1, 3, 5)], np.float32)
    dark = 1 - float(c @ [.299, .587, .114]) / 255     # 1 black, 0 white
    fold = (1 - (1 - s) * (1 + .9 * dark)).clip(0, 1.12)                       # dark cloth: deeper folds ...
    out = c * fold[..., None] + ((s - 1) * 120 * dark ** 3).clip(-6, 24)[..., None]   # ... and more light on top, or black would be a flat patch
    return _done(Image.fromarray(np.dstack([out.clip(0, 255), a[..., 3]]).astype(np.uint8), "RGBA"), True)


# ---------------- made: a product picture from a photo with a person on it
def _main_color(im: Image.Image, m: np.ndarray) -> tuple[np.ndarray, float]:
    """(the piece's main color in Lab, the share of it that's another color: a print, a check), from the middle of it"""
    fg = m > .9
    ys, xs = np.where(fg)
    if not len(ys):
        return np.zeros(3), 1.0
    y0, y1, x0, x1 = (int(v) for v in (*np.percentile(ys, (22, 78)), *np.percentile(xs, (22, 78))))
    a = nd.gaussian_filter(np.asarray(im, np.float32)[y0:y1 + 1, x0:x1 + 1], (1, 1, 0))[fg[y0:y1 + 1, x0:x1 + 1]]
    lab = _lab(a)
    bins = np.round(lab / [12, 8, 8]).astype(int)
    keys, n = np.unique(bins, axis=0, return_counts=True)
    main = np.median(lab[(np.abs(bins - keys[n.argmax()]) <= 1).all(1)], 0)
    return main, float((np.sqrt((((lab - main) * [.5, 1, 1]) ** 2).sum(1)) > 22).mean())


def _edit(photo: bytes, words: str, seed: int) -> bytes:
    """One try of the local image editor (FLUX.2 klein in ComfyUI, through comfy-gen)."""
    with tempfile.TemporaryDirectory(prefix="made-") as d:
        Path(d, "photo.jpg").write_bytes(photo)
        try:
            p = subprocess.run([os.environ.get("COMFY_GEN") or str(HERE.parent / "worker/comfy.py"), "edit", words, "--image", f"{d}/photo.jpg", "--seed", str(seed), "--out", d, "--name", "made", "--timeout", "240"],
                               capture_output=True, text=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Busy(f"ComfyUI: {type(e).__name__}") from None
        out = next(iter(Path(d).glob("made-*.png")), None)
        if p.returncode or not out:
            raise Busy(f"ComfyUI: {(p.stderr or p.stdout or 'no picture').strip()[:200]}")
        return out.read_bytes()


SHOP_WORDS = r"\b(night|forest|ocean|view|warm|ash|chalk|berry|crimson|coral|midnight|washed|smoke|royal|natural|heather|sunset|desert)\b"   # how shops call colors (the editor would print the words on the chest)


def make(photo: bytes, what: str, name: str = "", seeds=(840, 841, 842)) -> dict:
    """A product picture of the piece somebody wears on the photo, as an offer beside it (sure is always False). what: "dark gray down parka".
    webp None: none of the tries came out well. Raises Busy when ComfyUI doesn't answer. name: the photo's file name, for one that lies ready."""
    if got := _ready("made", name):
        return got
    im = _open(photo).convert("RGB")
    if min(im.size) < 40:
        return _none("the photo is too small")
    if model() and _memory() < MEMORY_GB:
        raise Busy("Not enough free memory for the model just now.")
    mask = _seen if model() else lambda x: _studio(x)[0]
    m = mask(im)
    skin = nd.binary_opening(_skin(im), iterations=2)   # (never the color of an arm; on a tan jacket there's nothing else to go by)
    color, busy = _main_color(im, m * ~skin if (skin & (m > .5)).sum() < .6 * (m > .5).sum() else m)
    what = " ".join(re.sub(SHOP_WORDS, " ", what or "", flags=re.I).split()) or "piece of clothing"
    look = "Same color, same details, same print." if busy > .06 else "Same color, same details. Plain, without any print or text." if re.search(r"\b(tees?|(sweat|under)?shirt|polo|top)\b", what) else "Same color, same details."
    flat = "laid flat like in a shop catalog, both sleeves straight down close beside the body," if re.search(r"\b(\w*coat|\w*jacket|parka|blazer|blouson|sweater|sweatshirt|hoodie|cardigan|jumper|flannel|oxford|overshirt|shirt|blouse|dress)\b", what, re.I) else "laid flat,"
    words = f"The same {what}, alone, {flat} seen from above on a plain light gray background. {look} No person, no hanger."   # (naming a hood or a pocket here puts one on everything)
    jpeg, why = io.BytesIO(), ""
    im.save(jpeg, "JPEG", quality=94)
    for seed in seeds:
        got = _open(_edit(jpeg.getvalue(), words, seed)).convert("RGB")
        m = mask(got)
        c, other = _main_color(got, m)
        off = float(np.linalg.norm((c - color) * [.6, 1, 1]))
        if not .04 < (m > .5).mean() < .9 or _off_the_edge(m) > .02:
            why = "it runs over the edge"
        elif off > 12:
            why = f"another color ({off:.0f})"
        elif abs(other - busy) > .05:
            why = "a print that isn't there" if other > busy else "the print is missing"
        else:
            lab = _lab(np.asarray(got, np.float32)) + (color - c) * [.6, 1, 1]   # (the color of the photo, not nearly)
            return _done(_finish(Image.fromarray(_rgb(lab).round().astype(np.uint8)), m), False, f"seed {seed}")
    return _none(why)


# ---------------- an outfit as one picture
def places(pieces: list, flat: dict, width: float) -> list:
    """Where each piece lies: [(piece, x, y, w, h)] in px, from the back to the front. flat: the table of the wardrobe app (`flat` in its state), x, r, w in percent
    of the width, y, b, h, max of the height. pieces: {"id", "cat", "rank" (0 base, 1 base or mid, 2 mid, 3 jacket, 4 bottom, 5 shoes, 9 not in it), "kind", "warmth", "w", "h"}.
    The page does the same, so a push looks like the app."""
    W, H = width, width * flat["ratio"]
    if one := next((p for p in pieces if p.get("cat") == "dress"), None):
        return _with_dress(one, pieces, W, H)
    tops = sorted((p for p in pieces if p["rank"] <= 3), key=lambda p: (p["rank"], p.get("warmth") or 0, p["id"]))[-3:]   # the outermost three
    first = lambda rank: next((p for p in pieces if p["rank"] == rank), None)
    wide = lambda p: p["w"] / p["h"] if p.get("w") and p.get("h") else .8
    t, out = flat[str(max(1, len(tops)))], []
    if b := first(4):
        s = t["shorts" if b.get("kind") == "shorts" else "bottom"]
        h = s["h"] / 100 * H
        w = h * wide(b)
        out.append((b, W - s["r"] / 100 * W - w, H - s["b"] / 100 * H - h, w, h))
    for n, p in enumerate(tops, 1):
        s = t[f"t{n}"]
        h = min(s["w"] / 100 * W / wide(p), s["max"] / 100 * H)
        w = h * wide(p)
        out.append((p, s["x"] / 100 * W + (s["w"] / 100 * W - w) / 2, s["y"] / 100 * H, w, h))   # (a long one gets smaller and stays in the middle of its place)
    if x := first(5):
        s = t["shoes"]
        w = s["w"] / 100 * W
        out.append((x, s["x"] / 100 * W, H - s["b"] / 100 * H - w / wide(x), w, w / wide(x)))
    return out


def _with_dress(one: dict, pieces: list, W: float, H: float) -> list:
    """A dress or a jumpsuit has the place of a top and a bottom: next to the shoes; what's worn over it lies in front of it, at the left (placed() in the page)."""
    tops = sorted((p for p in pieces if p["rank"] <= 3), key=lambda p: (p["rank"], p.get("warmth") or 0, p["id"]))[-2:]
    shoes, out = next((p for p in pieces if p["rank"] == 5), None), []
    wide = lambda p: (p["w"] / p["h"] if p.get("w") and p.get("h") else .58 if p is one else .8) * H / W   # percent of the width for one percent of the height
    px = lambda p, x, y, w, h: out.append((p, x / 100 * W, y / 100 * H, w / 100 * W, h / 100 * H))

    def fit(p, x, y, w, most):
        h = min(w / wide(p), most)
        px(p, x + (w - h * wide(p)) / 2, y, h * wide(p), h)
    if tops:
        fit(one, 47, 4, 50, 86)
        for n, p in enumerate(tops):
            behind = len(tops) > 1 and not n
            fit(p, 25 if behind else 3, 4 if behind else 13, 47, 54)
    else:
        fit(one, 5 if shoes else 15, 5, 58 if shoes else 70, 90)
    if shoes:
        h = min((38 if tops else 34) / wide(shoes), 30)
        px(shoes, 6 if tops else 62, 95 - h, h * wide(shoes), h)
    return out


def outfit(pieces: list, flat: dict, width: int = 900, tile: str | None = "#ebe6db") -> bytes:
    """The outfit laid out as in the app. pieces: as in places(), with "webp", their cut-outs. tile: a JPEG on that color (for the push); None: a see-through WebP."""
    ims = {id(p): Image.open(io.BytesIO(p["webp"])).convert("RGBA") for p in pieces}
    at = places([p | {"im": ims[id(p)], "w": ims[id(p)].width, "h": ims[id(p)].height} for p in pieces], flat, width)
    k = width / 330   # the page's shadow, drop-shadow(0 4px 6px rgba(50, 38, 20, .18)) on a picture of 330 px (6px is how far it spreads, not half of it as in box-shadow)
    out = Image.new("RGBA", (width, round(width * flat["ratio"])), (0, 0, 0, 0))
    for p, x, y, w, h in at:
        im, pad = _fit(p["im"], w, h), round(18 * k)
        al = np.pad(np.asarray(im.getchannel("A"), np.float32), pad)
        shade = Image.new("RGBA", (al.shape[1], al.shape[0]), (50, 38, 20, 0))
        shade.putalpha(Image.fromarray((nd.gaussian_filter(al, 6 * k) * .18).round().astype(np.uint8)))
        _over(out, shade, round(x) - pad, round(y + 4 * k) - pad)
        _over(out, im, round(x), round(y))
    if tile is None:
        return _webp(out)
    base = Image.new("RGBA", out.size, tile)
    base.alpha_composite(out)
    buf = io.BytesIO()
    base.convert("RGB").save(buf, "JPEG", quality=86, optimize=True, progressive=True)
    return buf.getvalue()


def _over(out: Image.Image, im: Image.Image, x: int, y: int) -> None:
    """im on top of out, also when it sticks out at an edge."""
    x0, y0 = max(0, x), max(0, y)
    im = im.crop((x0 - x, y0 - y, min(im.width, out.width - x), min(im.height, out.height - y)))
    if im.width > 0 and im.height > 0:
        out.alpha_composite(im, (x0, y0))


def small(webp: bytes, side: int = 320) -> dict:
    """The copy for another app (packing lists): {"webp", "w", "h"}."""
    im = Image.open(io.BytesIO(webp)).convert("RGBA")
    k = min(1, side / max(im.size))
    im = _fit(im, im.width * k, im.height * k)
    return {"webp": _webp(im, 80), "w": im.width, "h": im.height}


# ---------------- photos of trips and dishes, from Wikipedia and Wikimedia Commons: only names are asked for, through `get`
WIDTH = 1280   # (Commons serves pictures only in a few widths: 330, 500, 960, 1280, 1920; anything else is refused)
FREE = re.compile(r"^(cc0|cc[ -]by(-sa)?([ -][\d.]+.*)?|gfdl.*|public domain.*|pd([ -].*)?|no restrictions)$", re.I)   # not the ones with -nc or -nd
NO_PHOTO = re.compile(r"\b(maps?|mapa|karte|carte|locator|flags?|bandera|flagge|logo|coat of arms|escudo|wappen|blason|armoiries|seal|emblem|icon|diagram|chart|graph|poster|affiche|cartel|plakat|plan|plano|"
                      r"stamp|signature|book|page|newspaper|program(me)?|leaflet|brochure|montage|collage|atlas|engraving|painting|drawing|manuscript|specimen|MHNT)\b|地図|旗|紋|ポスター|\.(svg|gif|pdf|djvu|tiff?)$", re.I)
PARTY = set("festival festivals fest feast fiesta fiestas festa carnival carnivals carnaval carnavales matsuri parade procession procesion".split())
COMMON = PARTY | set("national international internacional city town village night noche noite eve year years winter summer spring autumn traditional tradition grand great saint santo santa street "
                     "with from historic world annual edition christmas natal nochebuena honor".split())   # words that don't say which one
FOOD = re.compile(r"\b(food|dish|dishes|soup|stew|broth|bread|cheese|meats?|sausages?|ham|fish|seafood|noodles?|rice|dumplings?|pancakes?|sauce|salad|snacks?|street food|desserts?|sweets?|cakes?|pastry|pastries|pies?|"
                  r"confectionery|candy|cuisine|delicacy|cooked|baked|boiled|steamed|smoked|roasted|fried|grilled|fermented|pickled|edible|eaten|drinks?|beverages?|beers?|ales?|lagers?|wines?|liqueurs?|liquors?|spirits?|brandy|"
                  r"vodka|rum|whiske?y|tequila|mezcal|cocktails?|ciders?|mead|teas?|coffee|brew(ed|ery)?|distill(ed|ate)|alcoholic|kvass|bitters?|cheeses?|yogh?urt|curd|porridge|potato(es)?|tacos?|tortillas?|omelette)\b", re.I)


def _plain(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d").replace("ł", "l").replace("ø", "o").replace("ı", "i"))
    return " ".join(re.findall(r"\w+", "".join(c for c in s if not unicodedata.combining(c))))


NO_SPACES = "\\u0e00-\\u0eff\\u1000-\\u109f\\u1780-\\u17ff\\u3040-\\u30ff\\u3400-\\u9fff"   # Thai, Lao, Burmese, Khmer, Japanese, Chinese
SMALL = set("the and for with from des del della delle dos das los las les der die das dem und von von the no na ne de la le el al di da do du en em et y e o a i u in on at of to by".split())


def _about(name: str, title: str) -> bool:
    """Whether a page or a file with this title is about it: one of the two says all that the other one says ("Gion Matsuri" is in "Kyoto Gion Matsuri
    2024"). A shorter title has to say more than half of it, or half and begin or end like it: "Mummers Parade" is the "Philadelphia Mummers Parade", but "Polar bear" isn't the
    "Vancouver Polar Bear Swim", nor the town of Lewes its "Bonfire Night". At least one word of it says more than "festival"."""
    far = lambda t: "".join(re.findall(f"[{NO_SPACES}]", unicodedata.normalize("NFC", str(t or ""))))
    x, y = far(name), far(title)
    if len(x) >= 3 and len(y) >= 3:
        return x in y or y in x
    words = lambda t: [w for w in _plain(t).split() if w not in SMALL]
    a, b = words(name), words(title)
    strong = lambda t: {w for w in t if len(w) >= 4 and w not in COMMON}
    if not strong(a) & strong(b):
        return False
    share = len(strong(b)) / len(strong(a))
    return set(a) - COMMON <= set(b) or set(b) - COMMON <= set(a) and (share > .5 or share == .5 and (a[0] == b[0] or a[-1] == b[-1]))


def _names(event: str) -> tuple[list, list]:
    """(its names in the local language, the English ones), as they stand in "天神祭 (Tenjin Matsuri, the 'River Festival'), ..."."""
    tidy = lambda t: " ".join(re.sub(r"\b(19|20)\d\d\b|[\u2018\u2019\u201c\u201d'\"]+(?=\s|$)|(?<!\w)[\u2018\u2019\u201c\u201d'\"]+", " ", t).split()).strip(" .-\u2013\u2014&")
    first = lambda t: re.split(r"\s*[;,/+:]\s*|\s[\u2013\u2014-]\s|\s&\s|\s(?:plus|with|and the|also)\s", t)
    local = [tidy(x) for x in first(re.sub(r"\(.*?\)|\(.*$", " ; ", event))]
    said = [tidy(y) for x in re.findall(r"\((.+?)\)", event) for y in first(x)[:2]]
    def proper(x: str) -> bool:   # a name, not a description ("neighborhood carnivals")
        w = [y for y in re.findall(r"[^\W\d_]+", x) if len(y) > 3]
        return len(re.findall(r"[\u0530-\uffff]", x)) >= 3 or bool(w) and sum(y[0].isupper() for y in w) >= .6 * len(w)

    def core(x: str) -> str:   # "Phi Ta Khon ghost festival" -> "Phi Ta Khon"
        w = x.split()
        n = next((k for k, y in enumerate(w) if y[0].islower() and _plain(y) not in SMALL), len(w))
        return " ".join(w[:n]) if 2 <= n < len(w) and not proper(x) else x
    good = lambda v: [x for x in dict.fromkeys(map(core, v)) if len(x) >= 3 and proper(x) and not re.search(r"\bedition\b|^\d|^(plus|with|and|the)\b", x)]
    return good(local)[:2], good(said)[:2]


def _wiki(host: str, get, **q) -> list:
    """Pages of a wiki, the best hit first."""
    d = json.loads(get(f"https://{host}/w/api.php?" + urlencode({"action": "query", "format": "json", "formatversion": 2} | q)))
    if code := (d.get("error") or {}).get("code"):   # (says so with a friendly 200: "Search is currently too busy")
        raise Busy(f"{host}: {code}")
    return sorted((d.get("query") or {}).get("pages") or [], key=lambda p: p.get("index") or 0)


def _page(name: str, lang: str, get) -> tuple[str, str]:
    """(title of Wikipedia's page about it, the file name of its lead picture); ("", "") when there's none."""
    for p in _wiki(f"{lang}.wikipedia.org", get, generator="search", gsrsearch=name, gsrlimit=3, prop="pageimages|pageterms", piprop="original|name"):
        if any(_about(name, t) for t in (p["title"], *(p.get("terms") or {}).get("alias", []))):
            return p["title"], p.get("pageimage") or ""
    return "", ""


INFO = {"prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiextmetadatafilter": "Artist|LicenseShortName|LicenseUrl|Categories|ImageDescription|DateTimeOriginal"}
PEOPLE = re.compile(r"\b(politicians|ministers?|presidents?|portraits?|births|deaths|police|military|soldiers|demonstrations?|protests?|accidents?|disasters?|railway stations|buses|automobiles|vehicles)\b", re.I)


def _files(get, host: str = "commons.wikimedia.org", width: int = WIDTH, **q) -> list:
    """Files on Commons as [{"url", "w", "h", "title", "author", "license", "license_url", "page_url", "cats", "taken"}]: free photos only, no old ones, whatever else is found stays out. host: also a
    Wikipedia, for the pictures on one of its pages (only the ones that lie on Commons)."""
    out = []
    for p in _wiki(host, get, **INFO, iiurlwidth=width, **q):
        if host != "commons.wikimedia.org" and p.get("imagerepository") != "shared":
            continue
        i = (p.get("imageinfo") or [{}])[0]
        meta = {k: " ".join(html.unescape(re.sub(r"<[^>]*>", " ", str(v.get("value") or ""))).split()) for k, v in (i.get("extmetadata") or {}).items()}
        name = re.sub(r"^[^:]{2,20}:|\.\w{3,4}$", "", p.get("title") or "").replace("_", " ")   # ("File:", "Attēls:")
        if i.get("mime") not in ("image/jpeg", "image/png", "image/webp") or not FREE.match(meta.get("LicenseShortName") or "") or NO_PHOTO.search(p.get("title") or ""):
            continue
        url = i.get("thumburl") or i.get("url") or ""
        if re.match(r"https://([\w-]+\.)*wikimedia\.org/", url):
            out.append({"url": url, "w": i.get("width") or 0, "h": i.get("height") or 0, "title": name[:120], "author": (meta.get("Artist") or "")[:120], "license": meta["LicenseShortName"][:40],
                        "license_url": (meta.get("LicenseUrl") or "")[:200], "page_url": i.get("descriptionurl") or "", "cats": (meta.get("Categories") or "").split("|"), "says": (meta.get("ImageDescription") or "")[:600], "taken": (meta.get("DateTimeOriginal") or "")[:40]})
    return [f for f in out if not PEOPLE.search(f["title"] + " | " + " | ".join(f["cats"])) and not re.search(r"\b(1[0-8]\d\d|19[0-7]\d)\b", f["title"] + " " + f["taken"])]


def _middle(im: Image.Image, w: int, h: int) -> bytes:
    """The middle of a picture in another shape, WebP."""
    return _webp(ImageOps.fit(im.convert("RGB"), (w, h), Image.LANCZOS), 78)


SIGHTS = re.compile(r"\b(skyline|panorama|panoramic|aerial|views?|vista|old town|altstadt|centro|historic|downtown|streets?|square|plaza|pla[cç]a|piazza|z[oó]calo|cathedral|church|mosque|basilica|castle|fort|palace|palacio|"
                    r"temple|shrine|harbou?r|port|river|canal|bridge|beach|bay|market|night|sunset|sunrise|evening|lights?)\b", re.I)


OTHER_WORDS = {"Thailand": "thai", "Turkey": "turk türk", "Italy": "italia", "Spain": "españ spanish galici", "Germany": "deutsch german", "Austria": "österr steier", "Netherlands": "dutch nederl", "Switzerland": "swiss schweiz", "Greece": "greek hellen",
               "Georgia": "sakartv tbilis საქართ", "Philippines": "filip pilip", "Brazil": "brasil", "South Korea": "korea", "Latvia": "latvij latviešu", "Lithuania": "lietuv", "Poland": "polsk polska", "Finland": "suomi finnish", "Sweden": "sverige svensk",
               "Norway": "norge norsk", "Denmark": "danm dansk danish", "France": "franc", "Vietnam": "viet", "Cambodia": "khmer kampuch", "United Kingdom": "scotland england wales britain", "Ireland": "irish éire", "Iceland": "ísland", "Czechia": "česk czech",
               "Mexico": "méxic", "Taiwan": "taiwan 台灣 臺灣", "Japan": "日本", "China": "chinese 中国", "Hungary": "magyar", "Croatia": "hrvat", "United States": "usa american"}
NO_TOWN = set("city town village area region province prefecture district county former base with plus side trips from north south east west central state island islands coast".split())
NOT_THERE = re.compile(r"\b(insects?|birds?|species|fauna|flora|butterfl\w+|fungi|bombus|macro photo\w*|satellite|from space)\b", re.I)
NOT_THERE_TITLE = re.compile(r"\([A-Z][a-z]{3,} [a-z]{4,}")   # "Vancouver bumblebee (Bombus vancouverensis)"


def _namesake(town: str, country: str, get) -> bool:
    """Is the well-known place of this name in another country? (Valladolid in Mexico, Paris in Texas.) Then its name alone doesn't say that a photo is from the right one."""
    if not town or not country:
        return False
    try:
        says = str(json.loads(get("https://en.wikipedia.org/api/rest_v1/page/summary/" + quote(town.replace(" ", "_"), safe=""))).get("description") or "")
    except (OSError, ValueError):
        return False
    lands = {v[1] for v in json.loads((Path(__file__).parent / "countries.json").read_text()).values()}
    named = {l for l in lands if re.search(rf"\b{re.escape(_plain(l))}\b", _plain(says))}
    return bool(named) and _plain(country) not in {_plain(l) for l in named} and _plain(country) not in _plain(says)


def _there(place: str, country: str, names: list, namesake: bool = False):
    """Whether a file on Commons is from there: its title, description or categories say the town, the region, the country or its people. A page about "Khmer New Year" also shows
    a holy mountain in Tibet, one about Saint Peter the bridge in Rome. A name in the local script says it as well."""
    squeeze = lambda t: _plain(t).replace(" ", "")
    land = squeeze(country)
    here = {squeeze(w) for w in re.findall(r"[^\W\d_]{4,}", place or "") if w[0].isupper() and _plain(w) not in NO_TOWN} | {land[:6]} | {squeeze(w) for w in OTHER_WORDS.get(country, "").split()}
    if namesake:       # (the town's own name says nothing here: the region or the country has to be in it)
        here -= {squeeze(w) for w in re.findall(r"[^\W\d_]{4,}", re.split(r"[,(/;]", place or "")[0])}
    here = {w for w in here if len(w) >= 4 or re.search(f"[{NO_SPACES}\u10a0-\u10ff]", w)}
    own = [n for n in names if len(re.findall(f"[{NO_SPACES}\u10a0-\u10ff\u0530-\u058f]", n)) >= 3]

    def there(f: dict) -> bool:
        if NOT_THERE_TITLE.search(f["title"]) or NOT_THERE.search(" | ".join(f["cats"])) or re.search(r"\bISS\d", f["title"]):
            return False
        text = " ".join((f["title"], f.get("says") or "", *f["cats"]))
        return not here or any(w in squeeze(text) for w in here) or any(n in text for n in own)
    return there


def photos(event: str, lang: str, place: str, country: str, get, most: int = 5) -> list:
    """Up to five different photos for a trip or an idea, the event before the city: [{"big", "small" (WebP), "w", "h", "title", "author", "license", "license_url", "page_url"}].
    lang: the event's language ("ja"); place: the city. get(url) -> bytes is the polite way out of the house. When that is closed or a search is too busy, three photos are enough;
    with fewer, Busy, or what the way out raised, goes on to whoever asked: later.
    Wikipedia's page about the event, in its own language or else in English: its lead picture, others of the same category on Commons, files that carry the event's name; then the
    city's best ones. Five to eight questions and up to five pictures."""
    out: list = []
    closed: list = []
    busy: list = []

    def ask(url: str) -> bytes:
        try:
            return get(url)
        except Exception as e:
            closed.append(e)
            raise
    try:
        _collect(out, event or "", lang or "", place or "", country or "", ask, most, busy)
        if busy and len(out) < 3:
            raise busy[0]
    except Exception as e:
        if len(out) < 3 or not (isinstance(e, Busy) or e in closed):
            raise
    out.sort(key=lambda p: p.pop("rank"))   # the lead picture, then the event, the liveliest first, then the city
    return out


def _collect(out: list, event: str, lang: str, place: str, country: str, get, most: int, busy: list) -> None:
    local, english = _names(event)
    town = " ".join(re.split(r"[,(/;]", place)[0].split())
    if country in ("Japan", "China", "Taiwan", "South Korea", "Philippines", "Vietnam", "Thailand") and town != "Ho Chi Minh City":
        town = re.sub(r"\s+(City|Town|Village|Prefecture|Province)$", "", town)   # ("Nagano City" is called Nagano there)
    local, english = ([n for n in names if _plain(n) not in (_plain(town), _plain(country))] for names in (local, english))
    lang = lang if re.fullmatch(r"[a-z]{2,3}", lang) else "en"
    tried, prints, there = set(), [], _there(place, country, local, _namesake(town, country, get))

    def take(found: list, group: int, up_to: int = most) -> None:
        """Downloads what has the right shape and is new, until there are enough. group: 0 the lead picture, 1 the event, 2 the city, 3 the country."""
        for f in found:
            if len(out) >= up_to:
                return
            if f["page_url"] in tried or f["w"] < 1200 or not 1.2 <= f["w"] / max(1, f["h"]) <= 2.2 or not there(f):
                continue
            tried.add(f["page_url"])
            try:
                data = get(f["url"])
            except OSError as e:
                if getattr(e, "code", 0) in (400, 404, 410):   # (just this one is gone)
                    continue
                raise
            try:
                im = _open(data).convert("RGB")
            except Exception:   # (a broken picture)
                continue
            tiny = np.asarray(im.convert("L").resize((9, 8), Image.BOX), np.int16)
            print_ = (tiny[:, 1:] > tiny[:, :-1]).ravel()
            if any((print_ != x).sum() <= 12 for x in prints) or np.ptp(np.asarray(im.resize((48, 32), Image.BOX), np.int16), axis=2).mean() < 9:   # nearly the same picture again, or one in black and white
                continue
            prints.append(print_)
            im = _fit(im, WIDTH, im.height * WIDTH / im.width) if im.width > WIDTH else im
            c = np.asarray(im.resize((96, 64), Image.BOX), np.float32)   # how much is going on in it, in colors (a parade more than a plaque)
            rg, yb = c[..., 0] - c[..., 1], c[..., :2].mean(2) - c[..., 2]
            lively = float(np.hypot(rg.std(), yb.std()) + .3 * np.hypot(rg.mean(), yb.mean())) * (.5 if c.mean() < 45 else 1)
            out.append({"big": _webp(im, 78), "small": _middle(im, 264, 264), "w": im.width, "h": im.height, "rank": (group, -lively)} | {k: f[k] for k in ("title", "author", "license", "license_url", "page_url")})

    def search(words: str) -> list:
        """Files on Commons with these words. Its search is often too busy: then the other ways go on without it."""
        try:
            return _files(get, generator="search", gsrnamespace=6, gsrlimit=20, gsrsearch=words)
        except Busy as e:
            busy.append(e)
            return []
    title, lead, l = next(((t, f, l) for n, l in dict.fromkeys([(n, lang) for n in local] + [(n, "en") for n in (*english, *local)]) for t, f in [_page(n, l, get)] if t), ("", "", ""))
    enough = most - 1   # (one of the city belongs to it)
    if lead:
        first = _files(get, titles=f"File:{lead}")
        take(first, 0, enough)
        # the category that says it best: its own ("Tenjin Matsuri"), else a festival ("Festivals in Osaka"), else one of the place ("Summer in Portugal")
        where = {w for w in _plain(f"{town} {country}").split() if len(w) >= 4}
        rank = lambda c: 0 if any(_about(n, c) for n in (title, *local, *english)) else 1 if set(_plain(c).split()) & PARTY else 2 if set(_plain(c).split()) & where else 3
        cats = [c for f in first for c in f["cats"] if not re.search(r"\b(with|by|files|images|pictures|photographs|uploaded|work|media)\b", c, re.I)]
        cat = min(cats, key=rank, default="")
        cat = cat if cat and rank(cat) < 3 else ""
        if cat and len(out) < enough:
            take(_files(get, generator="categorymembers", gcmtitle=f"Category:{cat}", gcmtype="file", gcmlimit=30), 1, enough)
    for n in dict.fromkeys(x for x in (*local[:1], title, *english[:1]) if x):
        if len(out) < enough:
            take([f for f in search(f'"{n}"') if _about(n, f["title"]) or any(_about(n, c) for c in f["cats"])], 1, enough)
    if title and len(out) < 3:
        take(_files(get, f"{l}.wikipedia.org", generator="images", gimlimit=50, titles=title), 1, 3)
    if town:
        best = lambda found: sorted((f for f in found if SIGHTS.search(f["title"])), key=lambda f: not re.search(r"skyline|panorama|aerial|views?|old town", f["title"], re.I))
        take(best(search(f'intitle:"{town}" hastemplate:"Quality image"')), 2)
        if len(out) < 3:
            take(best(_files(get, "en.wikipedia.org", generator="images", gimlimit=50, titles=town)), 2)
    if not out and country:   # a small place nobody wrote about: at least the country, celebrating
        take([f for f in search(f'"{country}" festival hastemplate:"Quality image"') if set(_plain(f["title"]).split()) & PARTY], 3, 3)


def dish(name: str, wiki: str, country: str, get) -> dict | None:
    """The picture of a dish or a drink: {"small" (WebP, 480 x 360), "w", "h", "title", "author", ...}; None when Wikipedia has no page about it, or the page isn't about something to
    eat or drink ("Pulque" is, "Tepache (band)" isn't). wiki: the title of the page as far as it's known."""
    title = (wiki or "").strip()
    if not title:
        hits = _wiki("en.wikipedia.org", get, generator="search", gsrlimit=3, gsrsearch=f"{name} {country} food OR drink".strip(), prop="pageterms")
        title = next((p["title"] for p in hits if any(_plain(name) == _plain(t) or _about(name, t) for t in (p["title"], *(p.get("terms") or {}).get("alias", [])))), name)   # (its own name often leads on to the right page)
    try:
        page = json.loads(get("https://en.wikipedia.org/api/rest_v1/page/summary/" + quote(title.replace(" ", "_"), safe="")))
    except OSError as e:
        if getattr(e, "code", 0) in (404, 400):
            return None
        raise
    says = f"{page.get('description') or ''}. {re.split(r'(?<=[a-z)])[.]\s', page.get('extract') or '')[0]}"
    src = (page.get("originalimage") or page.get("thumbnail") or {}).get("source") or ""
    m = re.search(r"/wikipedia/commons/(?:thumb/)?\w/\w\w/([^/?]+)", src)
    if page.get("type") == "disambiguation" or not FOOD.search(says) or not m:
        return None
    found = _files(get, width=960, titles="File:" + unquote(m[1]))
    if not found:
        return None
    im = _open(get(found[0]["url"]))
    return {"small": _middle(im, 480, 360), "w": 480, "h": 360} | {k: found[0][k] for k in ("title", "author", "license", "license_url", "page_url")}


# ---------------- tickets
def pdf_page(pdf: bytes) -> bytes:
    """Page 1 of a PDF as a PNG, sharp enough for its codes. ValueError when it can't be read."""
    if b"%PDF-" not in pdf[:1024]:
        raise ValueError("not a PDF")
    with tempfile.TemporaryDirectory(prefix="ticket-") as d:
        Path(d, "in.pdf").write_bytes(pdf)
        try:
            subprocess.run(["gs", "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dNOPROMPT", "-sDEVICE=png16m", "-r200", "-dTextAlphaBits=4", "-dGraphicsAlphaBits=1", "-dFirstPage=1", "-dLastPage=1", "-dUseCropBox",
                            f"-sOutputFile={d}/out.png", f"{d}/in.pdf"], capture_output=True, timeout=20, check=True, stdin=subprocess.DEVNULL)
            im = Image.open(f"{d}/out.png").convert("RGB")
        except (OSError, subprocess.SubprocessError, Image.DecompressionBombError) as e:
            raise ValueError(f"page 1 can't be read ({type(e).__name__})") from None
    k = min(1, 2400 / max(im.size))
    im = _fit(im, im.width * k, im.height * k)
    for im in (im, im.quantize(256), im.convert("L").quantize(16)):   # (a page full of photos: fewer colors, so it fits through the door)
        out = io.BytesIO()
        im.save(out, "PNG", optimize=True)
        if len(out.getvalue()) < 3_800_000:
            break
    return out.getvalue()


if __name__ == "__main__" and sys.argv[1:2] == ["mask"]:
    _mask(sys.argv[2], sys.argv[3])
