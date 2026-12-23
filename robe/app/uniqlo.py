"""Uniqlo US prices/sizes from the public product search the uniqlo.com site itself loads.

Used instead of the shared Chrome, because uniqlo.com refuses the automated browser (403). Only when it is switched on in the wardrobe's settings.
One search request per item, and one (at most two) for the stock of the color and size they want, about 4 s apart. Read-only: no cart, no account.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request

SEARCH = "https://www.uniqlo.com/us/api/commerce/v5/en/products?q={q}&limit={n}&offset=0"
STOCK = "https://www.uniqlo.com/us/api/commerce/v5/en/products/{pid}/price-groups/{group}/l2s?withPrices=true&withStocks=true&httpFailure=true"
SIZE_CODE = {"XXS": "001", "XS": "002", "S": "003", "M": "004", "L": "005", "XL": "006", "XXL": "007", "3XL": "008"}
PACE_S = 4


def _get(url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
        return json.loads(r.read())


def search(q: str, n: int = 12) -> list[dict]:
    d = _get(SEARCH.format(q=urllib.parse.quote(q), n=n))
    return (d.get("result") or {}).get("items") or []


def stock(product: str, colors: list[str], sizes: list[str], group: str = "00") -> int | None:
    """How many are left online in these colors (display codes) and sizes (Uniqlo says at most 11, meaning more than 10), the regular length;
    None when it can't be told. product: the full id, E462197-000. group: colors and sizes on sale are a price group of their own (01)."""
    want = {SIZE_CODE.get(s.upper(), s.zfill(3)) for s in sizes}
    try:
        r = _get(STOCK.format(pid=urllib.parse.quote(product), group=group))["result"]
        rows = [(x["color"]["displayCode"], x["size"]["displayCode"], (x.get("pld") or {}).get("displayCode") or "", r["stocks"][x["l2Id"]].get("quantity") or 0) for x in r["l2s"]]
    except Exception:
        return None
    mine = [x for x in rows if x[0] in colors and (not sizes or x[1] in want)]
    if not mine:
        return None if sizes and not any(x[1] in want for x in rows) else 0   # (sizes named another way here: not known)
    regular = [x for x in mine if x[2] in ("000", "020")]   # (020 regular, 030 tall)
    return sum(x[3] for x in regular or mine)


def _norm(s: str) -> str:
    s = re.sub(r"\buniqlo( u)?\b", " ", re.sub(r"\(.*?\)", " ", s.lower()))
    return " ".join(re.findall(r"[a-z0-9]+", s))


def _pid(p) -> str:
    """The six digits, from "E462197-000" or "462197"."""
    m = re.search(r"\d{6}", str(p.get("productId") if isinstance(p, dict) else p or ""))
    return m[0] if m else ""


def _for_them(p: dict, sizing: str = "") -> bool:
    """What they'd wear: unisex, and women's or men's as their sizes say ("women", "men", "": both). Those of the other one and kids' come under the same names, at other prices."""
    who = str(p.get("genderName") or "")
    return not re.search(r"kid|girl|boy|baby|toddler" + {"women": r"|\bmen", "men": "|women"}.get(sizing, ""), who, re.I)


def _size(s: str) -> str:
    """"30inch", "30x32" and "30" are one size, and so are "Men's S" and "s"."""
    s = re.sub(r"\(.*?\)|['\u2019]s\b", " ", str(s or "").lower())
    for word, letter in ("extra ", "x"), ("x-", "x"), ("small", "s"), ("medium", "m"), ("large", "l"):
        s = s.replace(word, letter)
    m = re.search(r"(?<![a-z0-9.])(?:(\d{2}(?:\.\d)?|\d\.\d)(?![\d.])|(x{0,3}s|m|x{0,4}l|[2-5]xl)(?![a-z0-9]))", s)
    if not m:
        return ""
    return m[1] or {"2XL": "XXL", "XXXL": "3XL", "XXXXL": "4XL"}.get(m[2].upper(), m[2].upper())


def summary(p: dict) -> dict:
    """One product: price, sale, colors, sizes offered (sizes missing from the list are usually sold out)."""
    base = ((p.get("prices") or {}).get("base") or {}).get("value")
    promo = ((p.get("prices") or {}).get("promo") or {}).get("value")
    on_sale = isinstance(promo, (int, float))   # (there's only a promo price while it's on sale; the base price is then often the same, not the old one)
    price = promo if on_sale else base
    cols = [{"name": c.get("name", "").title(), "code": c.get("displayCode", "")} for c in p.get("colors") or []]
    pid, group = _pid(p), p.get("priceGroup") or "00"
    return {"product_id": pid, "full_id": p.get("productId") or "", "group": group, "name": p.get("name", ""), "gender": p.get("genderName", ""),
            "price_usd": price, "regular_usd": None if on_sale and base == promo else base, "on_sale": on_sale,
            "colors": cols, "sizes": [s.get("name", "") for s in p.get("sizes") or []],
            "url": f"https://www.uniqlo.com/us/en/products/{p.get('productId')}/{group}" + (f"?colorDisplayCode={cols[0]['code']}" if cols else ""),
            # flat product-alone shot (the 'us' main images are model photos)
            "image_url": f"https://image.uniqlo.com/UQ/ST3/AsianCommon/imagesgoods/{pid}/item/goods_{cols[0]['code']}_{pid}_3x4.jpg" if cols and pid else ""}


def _wanted_colors(s: str) -> list[str]:
    """"Off-white or 38 DARK BROWN" -> ["off white", "dark brown"]"""
    parts = re.split(r",| or |/|;", re.sub(r"\(.*?\)", " ", (s or "").lower()))
    return [w for w in (_color(x) for x in parts) if w]


def _color(s: str) -> str:
    return " ".join(re.findall(r"[a-z]+", s.lower().replace("grey", "gray")))


def _sizes_to_check(item: dict, profile: dict) -> list[str]:
    own = _size(item.get("size"))
    if own:
        return [own]
    if item.get("category") == "bottom" or re.search(r"pants|jeans|chino|shorts", item.get("name", ""), re.I):
        alpha = re.match(r"\s*usually\s+([A-Z]{1,3})", str(profile.get("pants_wide_alpha") or ""), re.I)
        waist = re.match(r"\s*(\d{2})", str(profile.get("pants_waist") or ""))
        return [x for x in (alpha and alpha.group(1).upper(), waist and waist.group(1)) if x]
    return []


def _matches(item: dict, hits: list[dict], sizing: str = "") -> tuple[list[dict], str]:
    """The products that are this wishlist piece, or none and why. A price for another product is worse than no price."""
    number = _pid(item.get("product_id"))
    if number:
        same = [p for p in hits if _pid(p) == number]
        return same, "" if same else f"Uniqlo US doesn't list #{number} right now."
    want, theirs = _norm(item["name"]), [p for p in hits if _for_them(p, sizing)]
    exact = [p for p in theirs if _norm(p.get("name", "")) == want]
    # "Cotton Oversized T-Shirt | Half-Sleeve" is that shirt too, when there's none by just that name; the tall version isn't theirs
    exact = exact or [p for p in theirs if _norm(p.get("name", "").split("|")[0]) == want and "tall" not in _norm(p["name"]).split()]
    if exact:
        return exact, ""
    near = next((p for p in theirs if set(want.split()) <= set(_norm(p.get("name", "")).split())), None)
    if near:
        r = summary(near)
        return [], f"Not found on Uniqlo US by that name. The closest is {r['name']} (#{r['product_id']}" + (f", ${r['price_usd']:.2f}" if r["price_usd"] else "") + ")."
    names = ", ".join(sorted({p.get("name", "") for p in theirs[:5]}))
    return [], "Not found on Uniqlo US by that name" + (f" (search showed: {names})" if names else "") + "."


def check_item(item: dict, profile: dict) -> dict:
    """Result row in the runner's prices schema for one wishlist item."""
    try:
        hits = search(_pid(item.get("product_id")) or _norm(item["name"]) or item["name"], 24)
    except Exception as e:
        return {"id": item["id"], "price_usd": None, "failed": True, "note": f"Uniqlo's search didn't answer this time ({type(e).__name__})."}
    close, nothing = _matches(item, hits, str(profile.get("sizing") or ""))
    if not close:
        return {"id": item["id"], "price_usd": None, "note": nothing}
    wcols, sizes = _wanted_colors(item.get("color_name", "")), _sizes_to_check(item, profile)
    rows = [summary(p) for p in close]
    for r in rows:
        r["color_hits"] = list(dict.fromkeys(c["name"] for c in r["colors"] if any(f" {w} " in f" {_color(c['name'])} " for w in wcols)))
        r["have"] = [s for s in sizes if s in map(_size, r["sizes"])]
    rows.sort(key=lambda r: (bool(wcols) and not r["color_hits"], bool(sizes) and not r["have"], r["price_usd"] or 1e9))
    best, found = rows[0], []
    for r in [r for r in rows if r["color_hits"] and r["full_id"]][:2]:   # how many of theirs are left: the search lists the sizes of all colors together
        time.sleep(PACE_S)
        found.append(stock(r["full_id"], [c["code"] for c in r["colors"] if c["name"] in r["color_hits"]], sizes, r["group"]))
        if found[-1]:
            best = r
            break   # (else the same color can still be in the other price group)
    in_stock = (bool(best["have"]) if sizes else None) if best["sizes"] else None
    bits = [f"colors now: {', '.join(c['name'] for c in best['colors'])}" if best["colors"] else ""]
    if wcols:
        bits.append(f"your color{'s' if len(wcols) > 1 else ''} {'available: ' + ', '.join(best['color_hits']) if best['color_hits'] else 'not offered right now'}")
    if sizes:
        bits.append(f"size {'/'.join(sizes)} {'listed' if best['have'] else 'not listed (likely sold out)'}; sizes listed: {', '.join(best['sizes'])}")
    others = [f"${r['price_usd']:.2f}{' sale' if r['on_sale'] else ''} in {', '.join(c['name'] for c in r['colors'])}" for r in rows if r is not best and r["price_usd"]][:2]
    if others:
        bits.append("also: " + "; ".join(others))
    bits.append("size list is for all colors combined (checked via Uniqlo's product search, not the browser)")
    color_ok = bool(best["color_hits"]) if wcols else None
    left = max((n for n in found if n is not None), default=None)
    if left is not None:
        in_stock = left > 0
        bits[-1] = f"{'/'.join(sizes) or 'any size'} in {', '.join(best['color_hits'])}: " + ("sold out" if not left else "in stock" if left > 10 else f"{left} left") + " online"
    if best["color_hits"]:
        code = next(c["code"] for c in best["colors"] if c["name"] in best["color_hits"])
        best["url"] = re.sub(r"\?colorDisplayCode=\w+", "", best["url"]) + f"?colorDisplayCode={code}"
    return {"id": item["id"], "price_usd": best["price_usd"], "regular_usd": best["regular_usd"], "on_sale": best["on_sale"],
            "in_stock_my_size": in_stock, "color_ok": color_ok, "stock_note": "", "url": best["url"],
            "note": f"Uniqlo #{best['product_id']}: " + "; ".join(b for b in bits if b) + "."}


def check_items(items: list[dict], profile: dict) -> list[dict]:
    out = []
    for n, it in enumerate(items):
        if n:
            time.sleep(PACE_S)
        out.append(check_item(it, profile))
    return out


def for_find(query: str, sizing: str = "", n: int = 8) -> list[dict]:
    """Uniqlo matches for a Find request, as data for the browser agent."""
    try:
        return [summary(p) for p in search(query, 3 * n) if _for_them(p, sizing)][:n]   # (one request, what isn't for them left out)
    except Exception:
        return []


def is_uniqlo(item: dict) -> bool:
    return "uniqlo" in f"{item.get('brand', '')} {item.get('retailer', '')}".lower()
