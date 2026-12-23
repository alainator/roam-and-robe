"""How they like to travel: flights and places to stay. Three levels, the nearer one wins: the settings, the trip type (only what differs), this trip or this search.
Here is what may be chosen, how the levels come together (resolve), and what of a found flight or place doesn't suit them, in words (flight_misfit, stay_misfit)."""
from __future__ import annotations

import json
import re

CABINS = ("economy", "premium", "business", "first")
KINDS = ("hotel", "boutique", "apartment", "guesthouse", "hostel_private", "hostel_dorm", "inn", "resort", "capsule", "camping")
MUSTS = ("private_bath", "breakfast", "kitchen", "air_con", "laundry", "gym", "pool", "parking", "workspace", "pets", "step_free", "free_cancel")
AREAS = ("center", "nightlife", "quiet", "transit", "beach", "nature")
FLIGHTS = {"max_stops": None, "layover_min": None, "layover_max": None, "cabin": "economy", "max_hours": None, "overnight": "yes", "bags": "carry_on", "airlines_like": [], "airlines_avoid": [],
           "adults": 1, "children": 0, "way": "round", "flexible_days": 0, "nearby_airports": False}
STAYS = {"kinds": [], "budget_min": None, "budget_max": None, "stars_min": None, "rating_min": None, "rooms": 1, "beds": "any", "must": [], "area": [], "loyalty": ""}
PICK = {"cabin": CABINS, "overnight": ("yes", "avoid", "no"), "bags": ("personal", "carry_on", "checked"), "way": ("round", "one_way", "open_jaw"), "beds": ("any", "one", "two")}
MANY = {"kinds": KINDS, "must": MUSTS, "area": AREAS}
WHOLE = {"max_stops": (0, 2, "Stops"), "adults": (1, 9, "Adults"), "children": (0, 8, "Children"), "flexible_days": (0, 3, "Days earlier or later"), "rooms": (1, 5, "Rooms"), "stars_min": (1, 5, "Stars")}
NUMBER = {"layover_min": (0, 48, "Shortest layover"), "layover_max": (0, 72, "Longest layover"), "max_hours": (1, 60, "Hours on the way"), "budget_min": (0, 1e6, "From, a night"), "budget_max": (0, 1e6, "At most a night"),
          "rating_min": (0, 10, "Rating")}
EMPTY = {"max_stops", "stars_min", *NUMBER}     # may be left open


def clean(kind: str, v, whole: bool = False) -> dict:
    """What they chose of "flights" or "stays". whole: everything, with the standard for what's missing; else only what's in it (a trip type, a trip, a search)."""
    base = FLIGHTS if kind == "flights" else STAYS
    v = v if isinstance(v, dict) else {}
    out = dict(base) if whole else {}
    for k in base:
        if k not in v:
            continue
        x = v[k]
        if k in EMPTY and x in (None, ""):
            out[k] = None
        elif k in WHOLE or k in NUMBER:
            lo, hi, name = (WHOLE.get(k) or NUMBER.get(k))
            try:
                n = float(re.sub(r"[$€£¥,\s]", "", str(x)))
            except ValueError:
                raise ValueError(f"{name}: type a number.") from None
            if not lo <= n <= hi or k in WHOLE and n != int(n):
                raise ValueError(f"{name}: a number from {lo:g} to {hi:g}.")
            out[k] = int(n) if n == int(n) else n
        elif k in PICK:
            if x not in PICK[k]:
                raise ValueError("Pick one of the list.")
            out[k] = x
        elif k in MANY:
            out[k] = [y for y in MANY[k] if y in (x if isinstance(x, list) else [])]
        elif k in ("airlines_like", "airlines_avoid"):
            l = x if isinstance(x, list) else str(x or "").split(",")
            out[k] = list(dict.fromkeys(" ".join(str(y).split())[:60] for y in l if str(y).strip()))[:12]
        elif k == "nearby_airports":
            out[k] = x is True
        else:
            out[k] = " ".join(str(x or "").split())[:200]
    for lo, hi in (("layover_min", "layover_max"), ("budget_min", "budget_max")):
        if out.get(lo) is not None and out.get(hi) is not None and out[lo] > out[hi]:
            raise ValueError(f"{NUMBER[lo][2]}: that's more than {NUMBER[hi][2][0].lower() + NUMBER[hi][2][1:]}.")
    return out


def resolve(kind: str, *levels) -> dict:
    """The levels put together: the settings first, then what's nearer. Always the whole shape."""
    out = dict(FLIGHTS if kind == "flights" else STAYS)
    for v in levels:
        out |= {k: x for k, x in (v or {}).items() if k in out}
    return out


def from_old(prefs: dict) -> dict:
    """What a trip had before there was this: a budget and a style."""
    out = {}
    if prefs.get("budget"):
        out["budget_max"] = prefs["budget"]
    style = prefs.get("style")
    if style == "boutique":
        out["kinds"] = ["boutique"]
    if style in ("midrange", "upscale", "luxury"):
        out["stars_min"] = {"midrange": 3, "upscale": 4, "luxury": 5}[style]
    return out


# ---- a found flight

def number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def minutes(v, unit: int = 1) -> int | None:
    """95, "1 hr 35 min", "1h35", "2.5 h" -> minutes. unit: what a bare number counts (60 for hours)."""
    if number(v):
        return round(v * unit)
    t = str(v or "").lower()
    h, m = re.search(r"(\d+(?:\.\d+)?)\s*h", t), re.search(r"(?:h\w*\s*|^|[^\d.])(\d+)\s*(?:m|$)", t)
    return round((float(h[1]) if h else 0) * 60 + (int(m[1]) if m else 0)) if h or m and "m" in t else None


def long(n: int) -> str:
    return f"{n} min" if n < 90 else f"{n // 60} h" + (f" {n % 60} min" if n % 60 and n < 600 else "")


def yes(v) -> bool | None:
    """True, "yes", "included" -> True; False, "no", "not included" -> False; anything else isn't known."""
    if isinstance(v, bool):
        return v
    t = str(v or "").strip().lower()
    return True if t in ("yes", "true", "included") else False if t in ("no", "false", "none", "not included") else None


def flight(o: dict) -> dict:
    """An option of a flight check with its new fields in one shape, whatever the worker called them: `layovers` [{at, minutes}], `cabin`, `bag` and `overnight`
    (true, false, null = not known). An older result has none of them."""
    rows = o.get("layovers") if isinstance(o.get("layovers"), list) else []
    stops = []
    for x in rows[:4]:
        if isinstance(x, dict):
            at = next((str(x[k]) for k in ("at", "airport", "city", "place", "where") if x.get(k)), "")
            n = next((m for k, u in (("minutes", 1), ("min", 1), ("hours", 60), ("duration", 1), ("long", 1)) if (m := minutes(x.get(k), u)) is not None), None)
        else:
            at, n = " ".join(re.findall(r"\b[A-Z]{3}\b", str(x))[:1]) or str(x)[:40], minutes(x)
        stops.append({"at": at[:40], "minutes": n})
    bag = next((yes(o[k]) for k in ("bag", "bag_included", "bags_included") if k in o), None)
    return {"layovers": stops, "cabin": str(o.get("cabin") or "").strip().lower()[:30], "bag": bag, "overnight": yes(o.get("overnight"))} | {k: [" ".join(str(y).split())[:80] for y in o[k]][:6] if isinstance(o.get(k), list) else [] for k in ("unconfirmed", "minus")}


def said(o: dict) -> list[str]:
    """What the worker itself says doesn't fit."""
    f = o.get("fits")
    for x in (f if isinstance(f, (list, dict)) else None, o.get("why_not"), o.get("reasons"), o.get("why"), o.get("misfits")):
        x = next((x[k] for k in ("reasons", "why", "misfits") if isinstance(x.get(k), list)), []) if isinstance(x, dict) else x
        if isinstance(x, list) and x:
            return [" ".join(str(y).split())[:80] for y in x if str(y).strip()][:5]
    return ["not what you asked for"] if f is False or isinstance(f, dict) and f.get("ok") is False else []


def bag_extra(o: dict, p: dict) -> str:
    """A bag that costs extra is worth knowing next to the price, but no reason against a flight: the cheapest one may still be the best."""
    return "" if p["bags"] == "personal" or o.get("bag") is not False else "a checked bag costs extra" if p["bags"] == "checked" else "a carry-on costs extra"


def flight_misfit(o: dict, p: dict) -> list[str]:
    """What of this flight isn't as they like it, only from what's known. o: with flight() in it; p: resolved."""
    out, stops = [], o.get("stops")
    if p["max_stops"] is not None and number(stops) and stops > p["max_stops"]:
        out.append(f"{stops:g} stop{'' if stops == 1 else 's'}")
    for x in o["layovers"]:
        n = x["minutes"]
        if n is not None and (p["layover_max"] is not None and n > p["layover_max"] * 60 or p["layover_min"] is not None and n < p["layover_min"] * 60):
            out.append(f"{long(n)} layover" + (f" in {x['at']}" if x["at"] else ""))
    if p["max_hours"] is not None and (n := minutes(o.get("duration"))) and n > p["max_hours"] * 60:
        out.append(f"{long(n)} on the way")
    if p["overnight"] == "no" and o["overnight"]:
        out.append("overnight")
    if o["cabin"] and o["cabin"].split()[0] in CABINS and p["cabin"] != "economy" and CABINS.index(o["cabin"].split()[0]) < CABINS.index(p["cabin"]):
        out.append(f"{o['cabin']}, not {p['cabin']}")
    line = str(o.get("airlines") or "").lower()
    out += [f"with {a}" for a in p["airlines_avoid"] if a.lower() in line]
    return out


# ---- a found place to stay

def musts(h: dict, asked: list[str]) -> dict:
    """{"has": [...], "unsure": [...], "missing": [...]} of what they need. What nobody confirmed is said, not guessed."""
    m = next((h[k] for k in ("musts", "must") if h.get(k)), None)
    has, no = set(), set()
    if isinstance(m, dict):
        groups = {k: v for k, v in m.items() if isinstance(v, list)}
        for k, v in groups.items():
            (has if k in ("has", "yes", "confirmed") else no if k in ("missing", "no") else set()).update(str(x) for x in v)
        for k, v in m.items():
            if k in MUSTS and yes(v) is not None:
                (has if yes(v) else no).add(k)
    elif isinstance(m, list):
        for x in m:
            if isinstance(x, dict):
                k = str(x.get("must") or x.get("name") or x.get("what") or "")
                state = next((x[y] for y in ("state", "status", "has", "ok", "confirmed") if y in x), None)
                (has if yes(state) or state == "confirmed" else no if yes(state) is False else set()).add(k)
            else:
                has.add(str(x))
    has |= {str(x) for k in ("has", "musts_has", "musts_confirmed") for x in (h.get(k) if isinstance(h.get(k), list) else [])}
    no |= {str(x) for k in ("missing", "musts_missing") for x in (h.get(k) if isinstance(h.get(k), list) else [])}
    want = [x for x in MUSTS if x in set(asked) | has | no]
    return {"has": [x for x in want if x in has and x not in no], "missing": [x for x in want if x in no], "unsure": [x for x in want if x in asked and x not in has | no]}


WORDS = {"private_bath": "private bathroom", "air_con": "air conditioning", "step_free": "step-free access", "free_cancel": "free cancellation", "pets": "pets allowed", "workspace": "place to work"}


def stored_musts(text: str, asked: list[str]) -> dict:
    """The musts of a place as they were stored, for what the settings ask for now and what its own search asked for."""
    m = json.loads(text or "{}")
    return musts({"musts": {k: v for k, v in m.items() if k != "asked"}}, [*asked, *(m.get("asked") or [])])


def stay_misfit(h: dict, p: dict) -> list[str]:
    """What of this place isn't as they like it. h: a row of the hotels, with `musts`; p: resolved."""
    out, n = [], h.get("direct_nightly")
    if number(n) and p["budget_max"] is not None and n > p["budget_max"]:
        out.append("over your budget")
    if p["kinds"] and h.get("kind") and h["kind"] not in p["kinds"]:
        out.append("another kind of place")
    m = re.search(r"\d+(?:\.\d+)?", str(h.get("rating") or ""))
    if m and p["rating_min"] is not None:
        r = float(m[0]) * (2 if float(m[0]) <= 5 and "/10" not in h["rating"].replace(" ", "") else 1)
        if r < p["rating_min"]:
            out.append(f"rated {m[0]}")
    return out + [f"no {WORDS.get(x, x)}" for x in h["musts"]["missing"] if x in p["must"]]
