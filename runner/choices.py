"""How they like to travel: stops, layovers, cabin, bags, kinds of places to stay, budget, musts. The travel app resolves what counts for one search and hands it over as `prefs`; here that becomes
sentences for the prompt, extra fields for the answer, and the verdict on each option (`fits`, `why_not`). The verdict is worked out here, from the fields. What a page didn't
show is said (`unconfirmed`), never guessed. A job without `prefs` is searched as it always was."""
from __future__ import annotations

import datetime as dt
import re

CABINS = {"economy": "economy", "premium": "premium economy", "business": "business class", "first": "first class"}
BAGS = {"personal": "personal item", "carry_on": "carry-on", "checked": "checked bag"}
KINDS = {"hotel": "a hotel", "boutique": "a boutique or design hotel", "apartment": "an apartment", "guesthouse": "a guesthouse (B&B, pension)", "hostel_private": "a private room in a hostel", "hostel_dorm": "a bed in a hostel dorm",
         "inn": "a traditional inn (ryokan, riad, parador and the like)", "resort": "a resort", "capsule": "a capsule hotel", "camping": "a campsite"}
MUSTS = {"private_bath": "a private bathroom", "breakfast": "breakfast", "kitchen": "a kitchen", "air_con": "air conditioning", "laundry": "laundry in the house", "gym": "a gym", "pool": "a pool", "parking": "parking", "workspace": "a place to work",
         "pets": "pets allowed", "step_free": "step-free access", "free_cancel": "free cancellation"}
AREAS = {"center": "in the center", "nightlife": "near the nightlife", "quiet": "in a quiet area", "transit": "close to public transport", "beach": "at the beach", "nature": "close to nature"}
ALLIANCES = {  # (who belongs to it, as Google writes the names)
    "star alliance": "aegean|air canada|air china|air india|air new zealand|\\bana\\b|all nippon|asiana|austrian|avianca|brussels airlines|copa|croatia airlines|egyptair|ethiopian|eva air|lot\\b|lufthansa|shenzhen|singapore airlines|south african airways|swiss|\\btap\\b|thai airways|turkish|united",
    "oneworld": "alaska|american|british airways|cathay|finnair|iberia|japan airlines|\\bjal\\b|malaysia airlines|qantas|qatar|royal air maroc|royal jordanian|srilankan|fiji airways|oman air",
    "skyteam": "aerolineas argentinas|aerolíneas argentinas|aeromexico|aeroméxico|air europa|air france|china airlines|china eastern|delta|garuda|kenya airways|\\bklm\\b|korean air|middle east airlines|saudia|\\bsas\\b|scandinavian|tarom|vietnam airlines|virgin atlantic|xiamen"}


def num(v, lo: float, hi: float) -> float | None:
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi else None


def whole(v, lo: int, hi: int, standard: int) -> int:
    return int(v) if num(v, lo, hi) is not None else standard


def several(v, allowed=None, most: int = 12) -> list[str]:
    rows = [" ".join(x.split())[:40] for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []
    return list(dict.fromkeys(x for x in rows if allowed is None or x in allowed))[:most]


def one(v, allowed, standard):
    return v if isinstance(v, str) and v in allowed else standard


def flights(p: dict) -> dict | None:
    """The choices for the flights of a job, every field with a value or None (it doesn't matter); None when the job has no `prefs` (from before)."""
    f = p.get("prefs")
    f = f.get("flights") if isinstance(f, dict) and isinstance(f.get("flights"), dict) else f
    if not isinstance(f, dict):
        return None
    way = one(f.get("way"), ("round", "one_way", "open_jaw"), "round" if p.get("return") else "one_way")
    return {"max_stops": whole(f.get("max_stops"), 0, 2, -1) if num(f.get("max_stops"), 0, 2) is not None else None, "layover_min": num(f.get("layover_min"), 0, 72), "layover_max": num(f.get("layover_max"), 0, 72), "cabin": one(f.get("cabin"), CABINS, "economy"),
            "max_hours": num(f.get("max_hours"), 1, 80), "overnight": one(f.get("overnight"), ("yes", "avoid", "no"), "yes"), "bags": one(f.get("bags"), BAGS, None), "like": several(f.get("airlines_like")), "avoid": several(f.get("airlines_avoid")),
            "adults": whole(f.get("adults"), 1, 9, whole(p.get("adults"), 1, 9, 1)), "children": whole(f.get("children"), 0, 8, 0), "way": way if way != "open_jaw" or p.get("back_from") and p.get("return") else "round" if p.get("return") else "one_way",
            "flexible": whole(f.get("flexible_days"), 0, 3, 0), "nearby": f.get("nearby_airports") is True}


STAYS = ("kinds", "budget_min", "budget_max", "stars_min", "rating_min", "rooms", "beds", "must", "area", "loyalty")


def stays(p: dict) -> dict | None:
    """The same for the places to stay; None for a job from before ({style, budget, notes})."""
    s = p.get("prefs")
    s = s.get("stays") if isinstance(s, dict) and isinstance(s.get("stays"), dict) else s
    if not isinstance(s, dict) or not set(s) & set(STAYS):
        return None
    return {"kinds": several(s.get("kinds"), KINDS), "budget_min": num(s.get("budget_min"), 1, 1e7), "budget_max": num(s.get("budget_max"), 1, 1e7), "stars_min": num(s.get("stars_min"), 1, 5), "rating_min": num(s.get("rating_min"), 1, 10), "rooms": whole(s.get("rooms"), 1, 5, 1),
            "beds": one(s.get("beds"), ("one", "two"), None), "must": several(s.get("must"), MUSTS), "area": several(s.get("area"), AREAS), "loyalty": " ".join(str(s.get("loyalty") or "").split())[:200]}


def span(h: float) -> str:
    """1.5 -> "1 h 30 min", .75 -> "45 min\""""
    m = round(h * 60)
    return f"{m // 60} h" + (f" {m % 60} min" if m % 60 else "") if m >= 60 else f"{m} min"


def people(n: int, k: int) -> str:
    return f"{n} adult" + "s" * (n > 1) + (f" and {k} child" + "ren" * (k > 1) if k else "")


# ---- flights

def flight_wishes(f: dict) -> list[str]:
    """What they want, one short sentence each; what is left at "any" isn't mentioned."""
    lo, hi = f["layover_min"], f["layover_max"]
    return [x for x in (
        {0: "Nonstop flights only.", 1: "At most 1 stop.", 2: "At most 2 stops."}.get(f["max_stops"], ""),
        f"Layovers of {span(lo)} to {span(hi)}." if lo and hi else f"Layovers of at least {span(lo)}." if lo else f"Layovers of at most {span(hi)}." if hi else "",
        f"Cabin: {CABINS[f['cabin']]}." if f["cabin"] != "economy" else "", f"At most {span(f['max_hours'])} one way, from the first take-off to the last landing." if f["max_hours"] else "",
        {"no": "No overnight flights.", "avoid": "Rather no overnight flights."}.get(f["overnight"], ""),
        {"personal": "They bring only a small bag that fits under the seat.", "carry_on": "They bring a carry-on: say for each option whether the fare includes one.", "checked": "They check a bag: say for each option whether the fare includes one."}.get(f["bags"], ""),
        f"Airlines they like: {', '.join(f['like'])}." if f["like"] else "", f"Airlines they don't want: {', '.join(f['avoid'])}." if f["avoid"] else "") if x]


def flight_fields(base: dict) -> dict:
    """The form of the answer with the fields the verdict is worked out from."""
    o = base["properties"]["options"]
    o["maxItems"] = 8
    o["items"]["properties"] |= {
        "arrive": {"type": "string", "description": "local time the last flight lands, like '7:10 AM'"}, "arrive_days": {"type": "integer", "minimum": 0, "maximum": 3, "description": "the small +1 behind the arrival time as a number, else 0"},
        "hours": {"type": ["number", "null"], "description": "total duration of the way there in hours: 7 hr 30 min = 7.5; null when it isn't shown"},
        "layovers": {"type": ["array", "null"], "description": "one entry for each stop, in order; [] for a nonstop flight; null when the page doesn't show them", "items": {"type": "object", "required": ["where", "hours"], "properties": {
            "where": {"type": "string", "description": "3-letter code or city"}, "hours": {"type": ["number", "null"], "description": "2 hr 15 min = 2.25; null when it isn't shown"}}}},
        "cabin": {"type": "string", "enum": [*CABINS, "mixed", "not shown"]}, "carry_on_included": {"type": "string", "enum": ["yes", "no", "not shown"]}, "checked_included": {"type": "string", "enum": ["yes", "no", "not shown"]}}
    o["items"]["required"] = [*o["items"]["required"], "arrive", "hours", "layovers", "cabin", "carry_on_included", "checked_included"]
    base["properties"]["other_days"] = {"type": "array", "maxItems": 4, "description": "only when asked for: days near these that are clearly cheaper", "items": {"type": "object", "required": ["depart", "price_usd"], "properties": {
        "depart": {"type": "string", "description": "YYYY-MM-DD"}, "return": {"type": "string"}, "price_usd": {"type": "number"}}}}
    return base


def minutes(t) -> int | None:
    m = re.search(r"(?<!\d)(\d{1,2}):(\d\d)\s*([AP])\.?M", str(t or ""), re.I)
    return (int(m[1]) % 12 + 12 * (m[3].upper() == "P")) * 60 + int(m[2]) if m and 1 <= int(m[1]) <= 12 and int(m[2]) < 60 else None


def by_night(o: dict) -> bool | None:
    """Are they on the way at 3 in the morning, by the clock where they left? None when that can't be told."""
    start, hours = minutes(o.get("depart")), num(o.get("hours"), 0, 90)
    return None if start is None or hours is None else (180 - start) % 1440 <= hours * 60


def same_airline(name: str, airlines: str) -> bool:
    """Whether one of the airlines of an option is this one, or belongs to this alliance."""
    plain = " ".join(re.findall(r"\w+", name.lower()))
    members = ALLIANCES.get(plain) or ALLIANCES.get(plain + " alliance")
    return bool(re.search(members or r"\b" + re.escape(name.lower()) + r"\b", airlines.lower()))


def judge_flight(o: dict, f: dict, after: str = "") -> dict:
    """What an option is like, in fields the page can show: + fits, why_not (what's wrong), unconfirmed (what the page didn't show), minus (what they'd rather not have). after: "15:00", they can't leave earlier."""
    stops, hours, wrong, open_, minus = num(o.get("stops"), 0, 9), num(o.get("hours"), 0, 90), [], [], []
    lay = [{"where": str(x.get("where") or "")[:40], "hours": num(x.get("hours"), 0, 72)} for x in o["layovers"] if isinstance(x, dict)] if isinstance(o.get("layovers"), list) else None
    if stops is not None and lay is not None and len(lay) != stops:   # (it says two things: then neither is known for sure)
        lay = None
    lay = [] if stops == 0 else lay
    if f["max_stops"] is not None:
        if stops is None:
            open_.append("the number of stops")
        elif stops > f["max_stops"]:
            wrong.append(f"{stops:g} stop" + "s" * (stops != 1))
    if stops != 0 and (f["layover_min"] or f["layover_max"]):
        if lay is None or any(x["hours"] is None for x in lay):
            open_.append("how long the layovers are")
        for x in [x for x in lay or [] if x["hours"] is not None]:
            at = f" in {x['where']}" if x["where"] else ""
            if f["layover_min"] and x["hours"] < f["layover_min"] or f["layover_max"] and x["hours"] > f["layover_max"]:
                wrong.append(f"{span(x['hours'])} layover{at}")
    cabin = o.get("cabin") if o.get("cabin") in (*CABINS, "mixed") else None
    if cabin is None:
        open_.append("the cabin")
    elif cabin != f["cabin"]:
        wrong.append("part of it in another cabin" if cabin == "mixed" else CABINS[cabin])
    if f["max_hours"]:
        if hours is None:
            open_.append("how long it takes")
        elif hours > f["max_hours"]:
            wrong.append(f"{span(hours)} on the way")
    night = by_night(o)
    if f["overnight"] != "yes":
        if night is None:
            open_.append("whether it's overnight")
        elif night:
            (wrong if f["overnight"] == "no" else minus).append("overnight")
    bag = {"personal": "yes", "carry_on": o.get("carry_on_included"), "checked": o.get("checked_included")}.get(f["bags"])
    bag = bag if bag in ("yes", "no") else None
    if f["bags"] and bag is None:
        open_.append(f"whether a {BAGS[f['bags']]} is included")
    elif bag == "no":
        minus.append(f"a {BAGS[f['bags']]} costs extra")
    wrong += [f"with {x}" for x in f["avoid"] if same_airline(x, str(o.get("airlines") or ""))]
    leaves = minutes(o.get("depart"))
    if after:
        if leaves is None:
            open_.append("when it leaves")
        elif leaves < int(after[:2]) * 60 + int(after[3:]):
            wrong.append("leaves too early")
    return o | {"stops": stops, "layovers": lay, "cabin": cabin or "", "hours": hours, "overnight": night, "bag_included": {"yes": True, "no": False}.get(bag), "liked": any(same_airline(x, str(o.get("airlines") or "")) for x in f["like"]),
                "fits": not wrong, "why_not": wrong, "unconfirmed": open_, "minus": minus}


def judge_flights(res: dict, f: dict, after: str = "") -> dict:
    """All options, what fits first, else the nearest: with the fewest things wrong. Only the way there is in Google's list; the way back is picked after it."""
    rows = [judge_flight(o, f, after) for o in res.get("options") or [] if isinstance(o, dict)]
    rows.sort(key=lambda o: (len(o["why_not"]), not num(o.get("price_usd"), .01, 1e9), len(o["minus"]) + len(o["unconfirmed"]) / 2 - o["liked"] if not o["fits"] else 0, num(o.get("price_usd"), .01, 1e9) or 0))
    days = [d for d in res.get("other_days") or [] if isinstance(d, dict) and re.fullmatch(r"20\d\d-\d\d-\d\d", str(d.get("depart") or "")) and num(d.get("price_usd"), .01, 1e9)] if f["flexible"] else []
    return res | {"options": rows, "none_fits": bool(rows) and not any(o["fits"] for o in rows), "covers": "all" if f["way"] == "one_way" else "way there", "travelers": f["adults"] + f["children"], "way": f["way"], "other_days": days}


# ---- places to stay

def stay_wishes(s: dict, money) -> list[str]:
    lo, hi = s["budget_min"], s["budget_max"]
    return [x for x in (
        f"Kind of place: {', or '.join(KINDS[k] for k in s['kinds'])}." if s["kinds"] else "Any kind of place: judge what's the best value there.",
        f"Budget per night for all of them together, incl. taxes: {f'{money(lo)} to {money(hi)}' if lo and hi else f'at most {money(hi)}' if hi else f'at least {money(lo)}'}." if lo or hi else "",
        f"At least {s['stars_min']:g} stars." if s["stars_min"] else "", f"Guest rating of at least {s['rating_min']:g} of 10 ({s['rating_min'] / 2:g} of 5)." if s["rating_min"] else "",
        f"{s['rooms']} rooms." if s["rooms"] > 1 else "", {"one": "One large bed.", "two": "Two separate beds."}.get(s["beds"], ""), f"It must have: {', '.join(MUSTS[m] for m in s['must'])}." if s["must"] else "",
        f"Where: {', or '.join(AREAS[a] for a in s['area'])}." if s["area"] else "", f"They belong to: {s['loyalty']}. Say when a place counts for that." if s["loyalty"] else "") if x]


def stay_fields(base: dict, s: dict) -> dict:
    h = base["properties"]["hotels"]["items"]
    h["properties"] |= {
        "kind": {"type": "string", "enum": [*KINDS, "other"]}, "total_usd": {"type": ["number", "null"], "description": "what the whole stay costs for everybody and all rooms, incl. taxes and fees; null when it isn't shown"},
        "stars": {"type": ["number", "null"], "description": "official stars; null when it has none or they aren't shown"}, "score": {"type": ["number", "null"], "description": "the guest rating as a number"}, "score_of": {"type": ["integer", "null"], "enum": [5, 10, None], "description": "the best possible rating there"},
        "areas": {"type": "array", "items": {"type": "string", "enum": list(AREAS)}, "description": "only what the map or a page shows"}, "cancel_by": {"type": "string", "description": "YYYY-MM-DD: the last day to cancel that rate for free; empty when it can't be cancelled or isn't shown"},
        "beds": {"type": "string", "description": "the beds of the room with that price, as shown"}}
    h["required"] = [*h["required"], "kind", "total_usd", "score", "score_of", "cancel_by"]
    if s["must"]:
        h["properties"]["musts"] = {"type": "array", "description": "one entry for each thing it must have", "items": {"type": "object", "required": ["what", "has", "seen"], "properties": {
            "what": {"type": "string", "enum": s["must"]}, "has": {"type": "string", "enum": ["yes", "no", "not shown"], "description": "yes and no only when a page says so"}, "seen": {"type": "string", "description": "the words on the page that say so, short; empty for 'not shown'"}}}}
        h["required"].append("musts")
    return base


def judge_stay(h: dict, s: dict, nights: int, money) -> dict:
    """+ total_usd, nightly_usd, rating10, has / has_not / unconfirmed musts, fits, why_not, minus."""
    wrong, open_, minus = [], [], []
    total = num(h.get("total_usd"), .01, 1e9) or num(h.get("direct_total_usd"), .01, 1e9)
    nightly = round(total / max(1, nights), 2) if total else num(h.get("direct_nightly_usd"), .01, 1e9)
    kind = h.get("kind") if h.get("kind") in KINDS else ""
    if s["kinds"] and not kind:
        open_.append("what kind of place it is")
    elif s["kinds"] and kind not in s["kinds"]:
        wrong.append(f"it's {KINDS[kind].split(' (')[0]}")
    if s["budget_max"] or s["budget_min"]:
        if not nightly:
            open_.append("the price")
        elif s["budget_max"] and nightly > s["budget_max"]:
            wrong.append(f"{money(nightly)} a night")
        elif s["budget_min"] and nightly < s["budget_min"]:
            wrong.append(f"only {money(nightly)} a night")
    stars, top = num(h.get("stars"), 1, 5), h.get("score_of") if h.get("score_of") in (5, 10) and not isinstance(h.get("score_of"), bool) else None
    score = num(h.get("score"), 0, top) if top else None
    score = round(score * 10 / top, 1) if score is not None else None
    for least, got, what, say in ((s["stars_min"], stars, "its stars", lambda v: f"{v:g} star" + "s" * (v != 1)), (s["rating_min"], score, "its rating", lambda v: f"rated {v:g} of 10")):
        if least and got is None:
            open_.append(what)
        elif least and got < least:
            wrong.append(say(got))
    cancel = str(h.get("cancel_by") or "")
    try:
        cancel = dt.date.fromisoformat(cancel).isoformat()
    except ValueError:
        cancel = ""
    said = {str(m.get("what")): m.get("has") for m in h.get("musts") or [] if isinstance(m, dict) and m.get("has") in ("yes", "no") and str(m.get("seen") or "").strip()}   # (a yes without the words of a page is a guess)
    if cancel:
        said["free_cancel"] = "yes"
    has, not_ = [m for m in s["must"] if said.get(m) == "yes"], [m for m in s["must"] if said.get(m) == "no"]
    unsure = [m for m in s["must"] if m not in has and m not in not_]
    wrong += [f"no {re.sub(r'^an? ', '', MUSTS[m])}" for m in not_]
    areas = [a for a in h.get("areas") or [] if a in AREAS]
    if s["area"] and not set(areas) & set(s["area"]):
        minus.append("not " + " or ".join(AREAS[a] for a in s["area"]) if areas else "the area isn't confirmed")
    return h | {"kind": kind, "total_usd": total, "nightly_usd": nightly, "stars": stars, "rating10": score, "areas": areas, "cancel_by": cancel, "musts": {"yes": has, "no": not_, "unconfirmed": unsure},
                "fits": not wrong, "why_not": wrong, "unconfirmed": open_ + [MUSTS[m] for m in unsure], "minus": minus}


def judge_stays(res: dict, s: dict, nights: int, money) -> dict:
    """What fits first, in the order it came (the best value first); else the nearest ones."""
    rows = [judge_stay(h, s, nights, money) for h in res.get("hotels") or [] if isinstance(h, dict)]
    rows.sort(key=lambda h: (len(h["why_not"]), len(h["unconfirmed"])))
    return res | {"hotels": rows, "none_fits": bool(rows) and not any(h["fits"] for h in rows)}
