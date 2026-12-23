"""What a trip's page works out from what's stored: the flights, a bed for every night, what's still missing, whether a price is good, the packing
list, opening hours and walking distances. Plain functions over plain dicts, no database (tests/test_roam_feat_trips.py).

Days are texts like "2027-03-05" and local times "2027-03-05T21:15", so they can be compared as they are. What isn't known is None."""
from __future__ import annotations

import calendar
import datetime as dt
import math
import re
import statistics
import unicodedata
import zoneinfo

import gflights

ON_SALE = 328   # days: airlines sell about 11 months ahead (the same as in the runner's recheck.py)


# ---- words, days, times

def plain(s) -> str:
    """"Đà Nẵng" -> "da nang", so that a name is found however it's spelled."""
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d").replace("ł", "l").replace("ø", "o"))
    return " ".join(re.findall(r"\w+", "".join(c for c in s if not unicodedata.combining(c))))


def words(text) -> set:
    return set(plain(re.sub(r"\(.*?\)", " ", str(text))).split())


def closet_ids(i: dict) -> list[int]:
    """The numbers of their clothes on a line of the packing list: its own field, else every "#5" in the text."""
    if isinstance(i.get("ids"), list) and i["ids"]:
        return [int(x) for x in i["ids"] if str(x).isdigit()]
    return [int(x) for x in re.findall(r"#(\d{1,5})\b", str(i.get("item") or ""))]


def same_thing(a: dict, b: dict) -> bool:
    """Is this the same item on a list that was written anew? Closet pieces carry their number ("#5 Uniqlo ...", or in `ids`)."""
    x, y = (set(closet_ids(i)) if i.get("ids") else {int(n) for n in re.findall(r"^#(\d+)\b", str(i.get("item") or "").strip())} for i in (a, b))
    if x or y:
        return bool(x & y)
    p, q = words(a.get("item")), words(b.get("item"))
    return bool(p and q) and len(p & q) / len(p | q) >= .6


def about(line) -> str:
    """What a line of the packing list is about, without the details behind it. Not cut at a comma: "Tailored shorts, navy" and "Tailored shorts, olive" are two."""
    return plain(re.split(r"\(|:|\b(?:with|if)\b", str(line or ""), maxsplit=1, flags=re.I)[0])


def same_line(a: dict, b: dict) -> bool:
    """The same thing on two packing lists. There only the details may be worded anew: "Insect repellent (DEET or picaridin), lotion" and "Insect repellent
    with DEET". (Clothes are told apart by their numbers.)"""
    x, y = about(a.get("item")), about(b.get("item"))
    return same_thing(a, b) or x == y and len(x.split()) > 1 and not closet_ids(a) and not closet_ids(b)


def how_many(i: dict) -> int:
    m = re.search(r"\d+", str(i.get("qty") or ""))
    return int(m[0]) if m else 1


def mark_done(items: list[dict], ticks: list[dict], same=same_thing) -> list[dict]:
    """Ticks stay when a list is built again; not where more of something is needed now. same: same_line for a packing list."""
    for i in items:
        exact = [x for x in ticks if x.get("item") == i.get("item")]
        hit = exact or [x for x in ticks if same(x, i)]
        i["done"] = any(how_many(x) >= how_many(i) for x in hit)
    return items


def number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def date(d: str) -> dt.date:
    return dt.date.fromisoformat(d[:10])


def later(d: str, n: int) -> str:
    return (date(d) + dt.timedelta(days=n)).isoformat()


def apart(a: str, b: str) -> int:
    return (date(b) - date(a)).days


def md(d: str) -> str:
    """Mar 6"""
    return f"{date(d):%b} {date(d).day}"


def span(a: str, b: str) -> str:
    """Mar 6 to 9, Apr 28 to May 5, or only Mar 6"""
    return md(a) if a == b else f"{md(a)} to {date(b).day if a[:7] == b[:7] else md(b)}"


def year(d: str, than: str) -> str:
    """", 2028" when it's another year than the other day's."""
    return "" if d[:4] == than[:4] else f", {d[:4]}"


def weekday(d: str) -> str:
    return f"{date(d):%A}"


def twelve(t: str) -> str:
    """2027-03-06T06:20 -> 6:20 AM"""
    h, m = int(t[11:13]), t[14:16]
    return f"{h % 12 or 12}:{m} {'PM' if h > 11 else 'AM'}"


def many(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def is_day(d) -> bool:
    try:
        return isinstance(d, str) and bool(re.match(r"\d{4}-\d\d-\d\d", d)) and bool(date(d))
    except ValueError:
        return False


def moment(v) -> str | None:
    """"2027-03-05T21:15" when it's a day and a time, else None."""
    m = re.match(r"(\d{4}-\d\d-\d\d)[T ]([01]\d|2[0-3]):([0-5]\d)", str(v or ""))
    return f"{m[1]}T{m[2]}:{m[3]}" if m and is_day(m[1]) else None


def zone(name) -> zoneinfo.ZoneInfo | None:
    try:
        return zoneinfo.ZoneInfo(name) if name else None
    except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError):
        return None


def there(t: str | None, tz: str | None) -> str | None:
    """A local time with the offset of its place: "2027-03-05T21:15" in Seattle -> "2027-03-05T21:15-08:00"."""
    z = zone(tz)
    return dt.datetime.fromisoformat(t).replace(tzinfo=z).isoformat(timespec="minutes") if t and z else None


def lands_after(z: str, a: str, tz2, tz, clock: bool = True) -> bool:
    """Is a landing at z (its place's time) after leaving at a (the other place's)? With a time zone that isn't known the clock on the wall has to do, or it's believed."""
    x, y = there(z, tz2), there(a, tz)
    return dt.datetime.fromisoformat(x) > dt.datetime.fromisoformat(y) if x and y else z > a or not clock


def city(place) -> str:
    """"Helsinki, Finland" -> "Helsinki"; "San Juan Quiriguacán (State of Guatemala)" -> "San Juan Quiriguacán"; "Pärnu area" -> "Pärnu"."""
    return re.sub(r"\s+(?:area|region)$", "", re.sub(r"\s*\(.*?\)", "", str(place or "")).split(",")[0].strip(), flags=re.I)


# ---- where they are

def bases(t: dict, names: list[str], known: dict) -> list[dict]:
    """The places they stay at, in order: the stays, or the trip's own place when none is set. known: what the helper found, {"Helsinki, Finland": {lat, lon, tz, cc}}."""
    rows = [{"stay": s["id"], "place": s["place"], "start": s["check_in"], "end": s["check_out"]} for s in sorted(t.get("stays") or [], key=lambda s: (s["check_in"], s["check_out"]))]
    rows = rows or [{"stay": None, "place": p, "start": t["away"]["fly_out"], "end": t["away"]["fly_back"]} for p in names[:1]]
    return [r | {"city": city(r["place"])} | {k: (known.get(r["place"]) or {}).get(k) or None for k in ("lat", "lon", "tz", "cc")} for r in rows]


def base_on(where: list[dict], d: str, leaving: bool = False) -> dict:
    """The place they're at on a day; leaving: the one they wake up in."""
    if not where:
        return {}
    if leaving:
        return next((x for x in reversed(where) if x["start"] < d <= x["end"]), None) or next((x for x in reversed(where) if x["start"] <= d), where[0])
    return next((x for x in reversed(where) if x["start"] <= d < x["end"]), None) or next((x for x in where if x["start"] >= d), where[-1])


# ---- flights

HOME: set = set()    # the airports of home and its time zone, for who doesn't say them: a trip brings its own (`_air`), and the server gives both
HOME_TZ = "UTC"


def airports(t: dict, home=None) -> set:
    return set(home) if home is not None else set(t.get("_air") or HOME)


def abroad(t: dict) -> bool:
    """Is the trip to another country than home (`_home`)? Not known counts as abroad: rather too early at the airport."""
    return t.get("country_iso") != (t.get("_home") or "-")


MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
TIME = re.compile(r"\b([A-Z]{3})\s+(\d{1,2}):(\d{2})(?:\s*(?i:([AP])\.?M\b\.?))?(?:\s*\(?([+\u2212-]\d)\b(?!:))?")
DAY = re.compile(r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
                 r"\s+(\d{1,2})\b(?!:\d)(?:,?\s+(\d{4})\b)?")
NUMBER = re.compile(r"\b(?!AM |PM )((?:[A-Z][A-Z0-9]|\d[A-Z])) (\d{1,4})\b(?!:)")        # UA 100, 5J 814; not A320, "PM 1 stop" or "T2 8:30"
NUMBER_CLOSE = re.compile(r"\b(?!(?:AT|MD|DC|CS|CR|ER)\d\d\b)([A-Z]{2})(\d{2,4})\b")     # SK936; not the planes AT72 and MD80
LASTS = re.compile(r"(\d{1,2})\s*h(?:rs?|ours?)?\b(?:\s*(\d{1,2})\s*m(?:in)?\b)?")
CHAIN = re.compile(r"\b[A-Z]{3}(?:\s*(?:->|[-\u2010-\u2015\u2192>]|\bto\b)\s*[A-Z]{3})+\b")


def flight_numbers(text: str) -> list[str]:
    hits = NUMBER.findall(text or "") or NUMBER_CLOSE.findall(text or "")
    return list(dict.fromkeys(f"{a} {n}" for a, n in hits))


def ports(text: str) -> list[tuple[str, str]]:
    """The airports in a title, one pair per way: "UA 100 SEA → GUA" -> [("SEA", "GUA")]. There and back ("SEA-GUA-SEA", "SEA-HEL / TLL-SEA") are two."""
    out = []
    for m in CHAIN.finditer(text or ""):
        c = re.findall(r"\b[A-Z]{3}\b", m[0])
        out += [(c[0], c[len(c) // 2]), (c[len(c) // 2], c[-1])] if c[0] == c[-1] else [(c[0], c[-1])]
    return out


def the_day(m, near: str) -> str | None:
    """The day a text names; without a year the one closest to `near`."""
    try:
        y, mo, d = int(m[3] or 0), MONTHS.index(m[1][:3]) + 1, int(m[2])
        years = [y] if y else [date(near).year + n for n in (-1, 0, 1)]
        return min((dt.date(y, mo, d) for y in years), key=lambda x: abs((x - date(near)).days)).isoformat()
    except (ValueError, TypeError):
        return None


def read_flight(text: str, near: str) -> dict:
    """What a sentence like "United UA 100, Fri Mar 5 2027, SEA 9:15 PM – GUA 6:20 AM+1, nonstop, 5 hr 5 min" says; only what's really in it.
    When it doesn't say on which day it lands, that's the day it leaves; whole_leg() moves it on when that can't be."""
    text, out = str(text or ""), {}
    hits, first = list(TIME.finditer(text)), DAY.search(text)
    behind = lambda m: re.match(r"[\s,(]*(?:[A-Z][a-z]{2,8},?\s+)?" + DAY.pattern, text[m.end():])   # "SEA 9:15 PM Fri Mar 12"
    clock = lambda m: f"{int(m[2]) % 12 + 12 * (m[4].upper() == 'P') if m[4] else int(m[2]):02d}:{m[3]}"
    if hits:
        a, z = hits[0], hits[-1]
        own = behind(a) or first
        d = the_day(own, near) if own else near
        if d and moment(f"{d}T{clock(a)}"):
            out |= {"from": a[1], "date": d, "depart": f"{d}T{clock(a)}"}
            if z is not a and moment(f"{d}T{clock(z)}"):
                said = behind(z)
                on = the_day(said, d) if said else later(d, int(z[5].replace("\u2212", "-"))) if z[5] else None
                out |= {"to": z[1], "arrive": f"{on or d}T{clock(z)}"}
    elif first and the_day(first, near):
        out["date"] = the_day(first, near)
    stops = re.search(r"\b(\d)\s+stops?\b", text)
    if re.search(r"\bnon-?\s?stop\b", text, re.I) or stops or len(hits) > 1:
        out["stops"] = int(stops[1]) if stops else 0 if re.search(r"\bnon-?\s?stop\b", text, re.I) else max(0, len(hits) // 2 - 1)
    total = re.search(r"\btotal\b[^.;]{0,20}?" + LASTS.pattern, text, re.I) or (LASTS.search(text) if out.get("stops") == 0 else None)
    if total:
        out["minutes"] = int(total[1]) * 60 + int(total[2] or 0)
    return out | ({"flights": flight_numbers(text)} if flight_numbers(text) else {})


def picked_flight(x: dict | None, way: str, near: str, day: str | None = None) -> dict | None:
    """One way ("out" or "back") of the flights they picked, as the last check saw them: from its own fields, else from its sentence. None when nothing was read.
    day: the one in the link they picked. It's right whatever was read on the page (last year's date, day and month swapped)."""
    x = x or {}
    text = str(x.get("outbound" if way == "out" else "return") or "")
    leg, said = read_flight(text, day or near), DAY.search(text)
    own = {"from": x.get(f"{way}_from"), "to": x.get(f"{way}_to")}
    own = {k: v.strip().upper() for k, v in own.items() if isinstance(v, str) and re.fullmatch(r"[A-Za-z]{3}", v.strip())}
    a, z, sure = moment(x.get(f"{way}_leaves")), moment(x.get(f"{way}_lands")), day or (leg.get("date") if said else None)
    if a and (not z or -(way == "back") <= apart(a, z) <= 3) and (not sure or near_day(a, sure)):   # (over the date line it can be the day before)
        own |= {"depart": a, "date": a[:10]} | ({"arrive": z} if z else {})
    numbers = [n for v in (x.get(f"{way}_flights") if isinstance(x.get(f"{way}_flights"), list) else []) for n in flight_numbers(str(v).upper())]
    leg |= own | ({"flights": numbers} if numbers else {})
    if not leg.get("date") and not text:
        return None
    if day:
        by = apart(leg.get("date") or day, day)
        leg |= {"date": day} | {k: later(leg[k], by) + leg[k][10:] for k in ("depart", "arrive") if by and leg.get(k)}
    return leg | {"text": text}


def home_on(x: dict, where, home, home_tz: str) -> dict:
    """A flight home that lands "before" it leaves, by the clock: the next morning, or it crossed the date line. The time zones tell (then `exact`)."""
    a, z, tz = x.get("depart"), x.get("arrive"), base_on(where, x.get("date") or "", True).get("tz")
    if not a or not z or z > a or x.get("to") not in home or not zone(tz):
        return x
    while not lands_after(z, a, home_tz, tz):
        z = later(z, 1) + z[10:]
    return x | {"arrive": z, "exact": True}


def picked_ways(t: dict, picked: dict | None, home=None, where=(), home_tz: str | None = None) -> dict:
    """Both ways of the flights they picked, {"out": ..., "back": ...}. What nobody read yet has only the day of the link; None: nothing is known of it."""
    home, home_tz = airports(t, home), home_tz or HOME_TZ
    days, there_on = gflights.days(t.get("itinerary_url") or ""), lambda x: home_on(x, where, home, home_tz) if x else x
    if len(days) == 1:   # a ticket for one way: the way home when it goes there, or when only that day fits
        x = there_on(picked_flight(picked, "out", days[0], days[0])) or {"date": days[0]}
        a, z = x.get("from") in home, x.get("to") in home
        back = z and not a or a == z and not fits(x, "out", t) and fits(x, "back", t)
        return {"out": None, "back": x} if back else {"out": x, "back": None}
    link = {"out": days[0], "back": days[-1]} if days else {}
    near = {"out": t["away"]["fly_out"], "back": t["away"]["fly_back"]}
    return {way: there_on(picked_flight(picked, way, near[way], link.get(way))) or ({"date": link[way]} if link else None) for way in near}


def around(d: str, step: int) -> set[str]:
    """The days they can fly on when they didn't say: the first day off, a free weekend before it, and the evening of the workday before that. step 1: the same after the last one."""
    days = {d, later(d, step)}
    while date(later(d, step)).weekday() > 4:
        d = later(d, step)
        days.add(later(d, step))
    return days


def fits(x: dict, way: str, t: dict) -> bool:
    """Is this flight on the trip's days? The one rule for picked and for booked flights. One that leaves just after midnight belongs to the evening before, and
    one that goes home overnight may land on the last day. When they typed no days for flying, any will do that suits their days off."""
    d, a, z, go, back = x["date"], x.get("depart") or "", x.get("arrive") or "", t["away"]["fly_out"], t["away"]["fly_back"]
    if way == "on":   # in between
        return go <= d <= back
    if way == "out":
        days = {d} | ({later(d, -1)} if a and a[11:] < "04:00" else set())
        good = around(t["start"], -1) if t.get("start") and not t.get("fly_out") else set()
    else:   # (it may land the next morning: when it does so "before" it leaves, by the clock, or when only the last day of a ticket for both ways is known)
        night = a and z and z <= a and not x.get("exact") or x.get("ends") and not a and not x.get("lands")
        days = {d, (z or x.get("lands") or d)[:10]} | ({later(d, 1)} if night else set())
        good = around(t["end"], 1) if t.get("end") and not t.get("fly_back") else set()
    return bool(days & (good | {go if way == "out" else back}))


def other_days(t: dict, picked: dict | None, home=None, where=(), home_tz: str | None = None) -> list[str] | None:
    """The days the picked flights are for, when these aren't the trip's days (any more)."""
    if "flights_for" in t:   # worked out already
        return t["flights_for"]
    known = {way: x for way, x in picked_ways(t, picked, home, where, home_tz).items() if x and x.get("date")}
    if all(fits(x, way, t) for way, x in known.items()):
        return None
    days = [x["date"] for x in known.values()]
    return [days[0], days[-1]]


def near_day(a: str | None, b: str, n: int = 1) -> bool:
    return bool(a) and abs(apart(a, b)) <= n


def on_the_way(flights: list[dict], way: str) -> list[dict]:
    """The planes of one way, on the trip's days: more than one when they change."""
    return [x for x in flights if x["dir"] == way and not x["other_days"]]


def way_there(flights: list[dict]) -> dict:
    """The flight that brings them there: the last one out, when they change planes. {} when none is known for the trip's days."""
    return next(reversed(on_the_way(flights, "out")), {})


def way_home(flights: list[dict]) -> dict:
    """The flight they leave with: the first one back."""
    return next(iter(on_the_way(flights, "back")), {})


def hours(a: str, z: str) -> float:
    """From one local time to another, by the clock on the wall."""
    return (dt.datetime.fromisoformat(z) - dt.datetime.fromisoformat(a)).total_seconds() / 3600


def connects(a: dict, b: dict) -> bool:
    """Is b the next plane after a, so that they don't leave the airport? Less than 8 hours in between; without times: the same airport on the same day."""
    z = a.get("arrive")
    if z and b.get("depart"):   # (also when the landing was typed with the day before)
        return 0 <= hours(z, b["depart"]) < 8 or z <= (a.get("depart") or "") and 0 <= hours(z, b["depart"]) - 24 < 8
    return bool(a.get("to")) and a["to"] == b.get("from") and (a.get("lands") or a["date"]) == b["date"]


def same_flight(a: dict, b: dict, home) -> bool:
    """Are these two entries one flight? On the same day, nothing they both say differs, and something says that it's this one: the number, the time, both
    airports, or that it's a way of a ticket for both (its last day can also be the day it lands; without airports only a flight from or to home will do)."""
    lands = lambda x, y: x.get("ends") and not x.get("depart") and (y.get("arrive") or y.get("lands") or "")[:10] == x["date"]
    other = lambda x, y: x.get("way") and not x.get("from") and y.get("from" if x["way"] == "out" else "to") not in {None, *home}
    both = lambda k: a.get(k) and b.get(k)
    if a["date"] != b["date"] and not lands(a, b) and not lands(b, a) or any(both(k) and a[k] != b[k] for k in ("way", "from", "to")) or other(a, b) or other(b, a):
        return False
    if both("flights") and set(a["flights"]) & set(b["flights"]):   # (another time then: the airline moved it)
        return True
    if both("depart"):
        return a["depart"] == b["depart"]
    return not both("flights") and bool(both("from") and both("to") or a.get("way") or b.get("way"))


def joined(a: dict, b: dict) -> dict:
    """Two entries of one flight as one. Where they differ the ticket counts, that's the one with a confirmation number, else the first; the other one fills in."""
    a, b = (b, a) if b.get("ticket") and not a.get("ticket") else (a, b)
    day, numbers = b if b.get("depart") and not a.get("depart") else a, [n for n in a["flights"] if n in (b.get("flights") or [])]
    return b | {k: v for k, v in a.items() if v} | {"date": day["date"], "flights": numbers or a["flights"] or b.get("flights") or []}


def each_once(rows: list[dict], home) -> list[dict]:
    """The same flight can be in two bookings: the ticket for both ways and the way home by itself, or typed in and once more from the email."""
    out: list[dict] = []
    for r in rows:
        n = next((n for n, x in enumerate(out) if same_flight(x, r, home)), None)
        if n is None:
            out.append(r)
        else:
            out[n] = joined(out[n], r)
    return out


def both_ways(s: str, e: str, pair: list, t: dict) -> bool:
    """Is a booking from s to e a ticket for both ways? When its title says so, and when it takes longer than a flight: more than two days, or on a short
    trip from the first day to the last (a weekend; the flight to Tokyo over the date line also ends two days later, but that's the start of the trip)."""
    nights, back = apart(s, e), t["away"]["fly_back"]
    if len(pair) > 1 or nights > 2:
        return True
    if nights < 1 or not fits({"date": s[:10], "depart": moment(s)}, "out", t):
        return False
    return e[:10] >= later(back, -1) if nights == 2 else e[:10] == back and bool(moment(s) and moment(e)) and hours(moment(s), moment(e)) > 16


def legs(t: dict, picked: dict | None, where: list[dict], home=None, home_tz: str | None = None, ride: int | None = None) -> list[dict]:
    """The flights in order; `dir` is out, back, or on (in between). Changing planes stays on the same way, also when each plane has its own booking.
    What they booked comes first, with what's missing there from the picked flights of the same day; a way that isn't booked is the picked one.
    A booked flight that isn't on the trip's days (any more) stays in the list, with `other_days`: it isn't their way there or home on this trip.
    picked: the last check of the picked flights that can be read; with status "gone" (not sold any more) only good for filling in.
    ride: minutes from the city to the airport over there, as the guide says."""
    home, home_tz, go, back = airports(t, home), home_tz or HOME_TZ, t["away"]["fly_out"], t["away"]["fly_back"]
    want = [x | {"way": way} for way, x in picked_ways(t, picked, home, where, home_tz).items() if x and "text" in x]
    rows, when = [], lambda r: r.get("depart") or r["date"] + "T12:00"
    for b in t.get("bookings") or []:
        if b["kind"] != "flight" or not is_day(b.get("start")):
            continue
        s, e, title = b["start"], b.get("end") or "", b["title"]
        pair, numbers = ports(title) or ports(b.get("place")) or ports(b.get("notes")), flight_numbers(title)
        one = {"booking_id": b["id"], "ticket": bool(b.get("confirmation")), "text": title, "flights": numbers}
        a = {"from": pair[0][0], "to": pair[0][1]} if pair else {}
        if not is_day(e) or not both_ways(s, e, pair, t):
            rows.append(one | a | {"date": s[:10], "depart": moment(s), "arrive": moment(e), "lands": e[:10] or None})
        else:   # there and back in one booking. Its last day is the day home, the time there could be the departure or the landing
            z = {"from": pair[1][0], "to": pair[1][1]} if len(pair) > 1 else {"from": a["to"], "to": a["from"]} if a else {}
            first, last = (numbers[:1], numbers[1:]) if len(numbers) < 3 else (numbers, numbers)   # (two numbers are one for each way)
            rows += [one | a | {"date": s[:10], "depart": moment(s), "way": "out", "flights": first}, one | z | {"date": e[:10], "ends": e, "way": "back", "flights": last}]
    rows = each_once(rows, home)
    for n, r in enumerate(rows):   # what isn't in a booking is known from the picked flight, when it's the same one
        for w in want:
            if w.get("date") and same_flight(r, w, home):
                other = bool(r.get("depart") and r["depart"] != w.get("depart"))   # (they moved it since: it takes as long as the new times say)
                r = joined(r, {k: v for k, v in w.items() if k != "minutes" or not other})
        rows[n] = r
    rows = sorted((home_on(r, where, home, home_tz) for r in each_once(rows, home)), key=when)
    for r in rows:
        a, z = r.get("from") in home, r.get("to") in home
        early, late, slack = abs(apart(r["date"], go)), abs(apart(r["date"], back)), 0 if r.get("from") and r.get("to") else 1   # (neither end is home: only on the very day)
        r["dir"] = r.pop("way", None) or ("out" if a and not z else "back" if z and not a else "out" if early <= slack and early <= late else "back" if late <= slack else "on")
    for way, n in (("out", 0), ("back", -1)):   # one flight takes them there and one home, on the trip's days if there is one; the others are in between
        some = [r for r in rows if r["dir"] == way]
        one = ([r for r in some if fits(r, way, t)] or some or [None])[n]
        for r in some:
            r["dir"] = way if r is one else "on"
    for a, b in zip(rows, rows[1:]):
        if a["dir"] == "out" and b["dir"] == "on" and connects(a, b):
            b["dir"] = "out"
    for a, b in reversed(list(zip(rows, rows[1:]))):
        if b["dir"] == "back" and a["dir"] == "on" and connects(a, b):
            a["dir"] = "back"
    for way in ("out", "on", "back"):
        some = [r for r in rows if r["dir"] == way]
        for r in some:   # (changing planes is one way: it fits when one of the planes does)
            r["other_days"] = not (fits(r, way, t) if way == "on" else any(fits(x, way, t) for x in some))
    for r in rows:   # the same way booked anew, for the trip's days: the old one is still in the list, but it needs no reminders
        r["replaced"] = r["other_days"] and any(not x["other_days"] and x.get("from") and (x["from"], x.get("to")) == (r.get("from"), r.get("to")) for x in rows)
    if (picked or {}).get("status") != "gone" and not other_days(t, picked, home, where, home_tz):
        for w in want:
            if not on_the_way(rows, w["way"]) and not any(w.get("date") and same_flight(r, w, home) for r in rows):
                rows.append({"date": go if w["way"] == "out" else back} | w | {"dir": w["way"], "source": "picked", "other_days": False})
    rows.sort(key=when)
    return [whole_leg(t, r, rows, n, where, home, home_tz, ride) for n, r in enumerate(rows)]


def whole_leg(t: dict, r: dict, rows: list[dict], n: int, where: list[dict], home: set, home_tz: str, ride: int | None) -> dict:
    """A flight with everything the page and the reminders need: the time zones, how long it takes and when to leave for it."""
    way, a, z = r["dir"], r.get("depart"), r.get("arrive")
    before, after = rows[n - 1] if n else {}, rows[n + 1] if n + 1 < len(rows) else {}
    second, first = bool(before) and connects(before, r), bool(after) and connects(r, after)   # the time zone where they only change planes isn't known
    from_home = r.get("from") in home or way == "out" and not r.get("from") and not second
    to_home = r.get("to") in home or way == "back" and not r.get("to") and not first
    tz = home_tz if from_home else None if way == "out" or second else base_on(where, r["date"], True).get("tz")
    tz2 = lambda z: home_tz if to_home else None if way == "back" or first else base_on(where, z[:10]).get("tz")
    while a and z and not lands_after(z, a, tz2(z), tz, clock=way != "back"):   # it can't land before it leaves, whoever wrote that (the day not moved on for a night
        z = later(z, 1) + z[10:]                                                 # flight, a "+1" that was lost): it's the next day. Only the way home can cross the date line
    a_at, z_at = there(a, tz), there(z, tz2(z)) if z else None
    if r.get("replaced"):
        a_at = tz = None
    minutes = r.get("minutes")
    if not minutes and a_at and z_at:
        minutes = round((dt.datetime.fromisoformat(z_at) - dt.datetime.fromisoformat(a_at)).total_seconds() / 60)
        minutes = minutes if 0 < minutes < 4320 else None
    leave = None
    if a and not second and not r.get("replaced"):
        own = t.get("rides") or {}
        if from_home or way == "out":
            wait = (120 if abroad(t) else 90) + (own.get("out") or ride_home(t, r.get("from")))
        else:
            wait = (150 if abroad(t) else 90) + (way == "back" and own.get("back") or ride or 45)
        x = dt.datetime.fromisoformat(a) - dt.timedelta(minutes=wait)
        leave = x.replace(minute=x.minute - x.minute % 15).isoformat(timespec="minutes")
    return {"dir": way, "date": r["date"], "from": r.get("from"), "to": r.get("to"), "depart": a, "arrive": z, "lands": (z or "")[:10] or r.get("lands"),
            "depart_at": a_at, "arrive_at": z_at, "leave_by": leave, "leave_at": there(leave, tz), "flights": r.get("flights") or [], "stops": r.get("stops"),
            "minutes": minutes, "source": r.get("source") or "booking", "booking_id": r.get("booking_id"), "text": r.get("text") or "", "other_days": r["other_days"]}


def ride_home(t: dict, port: str | None) -> int:
    """Minutes from home to the airport: what they said for it in the settings (`_ports`), else an hour."""
    return (t.get("_ports") or {}).get(port) or 60


def rides(t: dict, flights: list[dict], ride: int | None) -> dict:
    """The minutes to the airport that count, and which of them they typed themselves."""
    own, out = t.get("rides") or {}, next((x["from"] for x in flights if x["dir"] == "out"), None)
    return {"out": own.get("out") or ride_home(t, out), "back": own.get("back") or ride or 45, "own": [k for k in ("out", "back") if own.get(k)]}


# ---- a bed for every night

def covers(b: dict, night: str) -> bool:
    """A hotel booking with dates: is this night in it?"""
    s, e = (b.get("start") or "")[:10], (b.get("end") or "")[:10]
    return is_day(s) and s <= night < (e if is_day(e) and e > s else later(s, 1))


def beds(t: dict, flights: list[dict], where: list[dict]) -> list[dict]:
    """Where they sleep, one entry per night (its evening): a hotel they booked, else a night on board, else a hotel they marked as booked.
    on "" = nothing yet. The first and the last night, when no stay is set for them and that flight isn't known, count as nights on the plane (`sure` false).
    A night before they fly out or after they're back (the suggested days were a day longer) isn't one: they sleep at home."""
    stays, hotels = [x for x in where if x["stay"] is not None], [b for b in t.get("bookings") or [] if b["kind"] == "hotel"]
    names = {(h["stay"], h["name"]) for h in t.get("hotels") or []}
    dated, loose = [b for b in hotels if is_day(b.get("start"))], [b for b in hotels if not is_day(b.get("start"))]

    def noted(st):
        """A hotel they wrote down without dates: it's for the whole stay it belongs to."""
        return next((b for b in loose if not stays or st and (len(stays) == 1 or (st["stay"], b["title"]) in names or city(b.get("place")) == st["city"])), None)

    rides_ = [(x["depart"] or x["date"], x["lands"], "plane", x["booking_id"]) for x in flights if not x["other_days"]]
    rides_ += [(moment(b["start"]) or b["start"][:10], (b.get("end") or "")[:10], b["kind"], b["id"]) for b in t.get("bookings") or [] if b["kind"] in ("train", "bus") and is_day(b.get("start"))]
    in_stay = lambda night: next((x for x in reversed(stays) if x["start"] <= night < x["end"]), None)
    has = {x["stay"] for x in stays if noted(x) or any(covers(b, later(x["start"], n)) for b in dated for n in range(apart(x["start"], x["end"])))}
    marked = {h["stay"] for h in t.get("hotels") or [] if h["status"] == "booked"} - has
    first, out, all_ = t["away"]["fly_out"], [], max(0, apart(t["away"]["fly_out"], t["away"]["fly_back"]))
    there_, back_ = on_the_way(flights, "out"), on_the_way(flights, "back")
    leave, home_again = there_[0]["date"] if there_ else first, back_ and back_[-1]["lands"] or "9999"
    for n in range(all_):
        night = later(first, n)
        st, row = in_stay(night), {"date": night, "on": "", "city": "", "stay": None, "booking_id": None}
        row |= {"city": st["city"], "stay": st["stay"]} if st else {"city": where[0]["city"]} if where and not stays else {}
        b, up = next((b for b in dated if covers(b, night)), None), later(night, 1)
        # on board: it leaves by that evening, or not long after midnight, and lands the next day or later
        ride = next((x for x in rides_ if x[1] and x[1] > night and (x[0][:10] <= night or x[0][:10] == up and x[0][11:] and x[0][11:] < "04:00")), None)
        if b:
            row |= {"on": "hotel", "booking_id": b["id"]} | ({} if row["city"] else {"city": city(b.get("place"))})
        elif ride:
            row |= {"on": ride[2], "booking_id": ride[3]}
        elif noted(st):
            row |= {"on": "hotel", "booking_id": noted(st)["id"]}
        elif st and st["stay"] in marked:
            row["on"] = "hotel"
        elif st and any(x["id"] == st["stay"] and x.get("own") for x in t.get("stays") or []):   # at a friend's: nothing to book
            row["on"] = "own"
        elif stays and not st and (n == 0 and not way_there(flights).get("lands") or n == all_ - 1 and not way_home(flights).get("lands")):
            row |= {"on": {"car": "car", "train": "train"}.get(t.get("way") or "", "plane"), "sure": False}
        if row["on"] or leave <= night < home_again:
            out.append(row)
    return out


# ---- what's still missing

def changes(t: dict, where: list[dict], flights: list[dict]) -> list[dict]:
    """Each change of city between two stays: {"from", "to", "date", "ticket": how they get there is booked}."""
    out, ground = [], [b for b in t.get("bookings") or [] if b["kind"] in ("train", "bus", "car") and is_day(b.get("start"))]
    for n, b in enumerate(where[1:], 1):
        if any(x["start"] <= b["start"] and b["end"] <= x["end"] for x in where[:n]):   # inside another stay: a night in the country, and back
            continue
        a = max(where[:n], key=lambda x: x["end"])
        if plain(a["city"]) == plain(b["city"]):
            continue
        if a["lat"] and b["lat"] and distance(a, b) < 40:   # the next town: no ticket to think of
            continue
        d = b["start"]
        ticket = any(near_day(x["start"][:10], d) or x["kind"] == "car" and x["start"][:10] <= d <= (x.get("end") or x["start"])[:10] for x in ground) \
            or any(x["dir"] == "on" and near_day(x["date"], d) for x in flights)
        out.append({"from": a["city"], "to": b["city"], "date": d, "ticket": ticket})
    return out


def ways(t: dict, flights: list[dict]) -> dict:
    """How they get there and back on the trip's days: {"out": "booked" | "picked" | "", "back": ...}."""
    rows, it = t.get("bookings") or [], t.get("itinerary") or {}
    go, back = t["away"]["fly_out"], t["away"]["fly_back"]
    if any(b["kind"] == "flight" and not is_day(b.get("start")) for b in rows):
        return {"out": "booked", "back": "booked"}   # a flight without a day: they booked, more we don't know
    if t.get("way") == "car" and not flights:   # their own car: nothing to book
        return {"out": "booked", "back": "booked"}
    chosen = bool(t.get("itinerary_url")) and it.get("status") != "gone" and not other_days(t, it)   # also when they weren't looked up yet
    if not flights and not chosen and (t.get("way") == "train" or not t.get("country_iso") or not abroad(t)):   # no flights at all: a car, bus or train on the first day is the way there
        ground = [b for b in rows if b["kind"] in ("train", "bus", "car") and is_day(b.get("start"))]
        ends = lambda d: any(near_day(b["start"], d) or b["kind"] == "car" and near_day(b.get("end") if is_day(b.get("end")) else b["start"], d) for b in ground)
        return {"out": "booked" if ends(go) else "", "back": "booked" if ends(back) else ""}
    out = {}
    for way in ("out", "back"):
        leg = next(iter(on_the_way(flights, way)), None)
        out[way] = "booked" if leg and leg["source"] == "booking" else "picked" if leg or chosen else ""
    return out


def elsewhen(flights: list[dict]) -> list[dict]:
    """The flights they booked for other days than the trip's: it was moved, or it says a wrong day."""
    return [x for x in flights if x["other_days"] and x["source"] == "booking"]


def off_text(off: list[dict]) -> str:
    """Your flights are for other days. off: elsewhen(), or those of one way."""
    way = {x["dir"] for x in off}
    return "Your flight out is for another day" if way == {"out"} else "Your flight home is for another day" if way == {"back"} else "Your flight is for another day" if len(off) == 1 else "Your flights are for other days"


def flights_gap(t: dict, flights: list[dict], where: list[dict], picked: dict | None, today: str) -> tuple | None:
    """What's missing about the flights: (key, text, sub, do), or None."""
    go, back, way = t["away"]["fly_out"], t["away"]["fly_back"], ways(t, flights)
    if all(way.values()) or go < today and (way["back"] or not way["out"]):
        return None
    if t.get("way") == "train" and not flights:
        if apart(today, back) > 180:
            return None   # trains are on sale later than flights
        d = back if way["out"] else go
        return f"train|{d}", "No train ticket back yet" if way["out"] else "No train tickets yet", f"{span(go, back)}: add them when you have them", {"go": "booking", "kind": "train", "date": d, "title": ""}
    none, lost, d = not any(way.values()), "home" if way["out"] else "out", back if way["out"] else go
    this_way = lambda x: x["dir"] == ("back" if way["out"] else "out") or x["dir"] == "on" and (x["date"] > back if way["out"] else x["date"] < go)
    the_trip_is = lambda than: f"the trip is {span(go, back)}{year(go, than)} now"
    off = [x for x in elsewhen(flights) if none or this_way(x)]
    if off:   # booked, only not for these days: worth saying whatever is on sale. The button opens that booking
        a, z, home, out = min(x["date"] for x in off), max(x["date"] for x in off), [x["date"] for x in off if x["dir"] == "back"], [x["date"] for x in off if x["dir"] == "out"]
        do = {"go": "booking", "id": off[0]["booking_id"], "kind": "flight", "date": back if off[0]["dir"] == "back" else go, "title": off[0]["text"]}
        if home and out and max(home) < min(out):
            return f"other|{go}|{back}", "Your flights look the wrong way round", f"Home on {md(a)} and out on {md(z)}: check the airports in these bookings", do
        return f"other|{go}|{back}" if none else f"other|{lost}|{d}", off_text(off), f"Booked for {span(a, z)}{year(a, go)}, {the_trip_is(a)}", do
    if apart(today, back) > ON_SALE:
        return None   # not on sale yet: nothing to do
    if not none:
        leg = flights[0] if flights else {}
        return (f"{lost}|{d}", f"No flight {lost} yet", f"On the same ticket? Then add {'the day home' if lost == 'home' else 'its day'} to that booking",
                {"go": "booking", "kind": "flight", "date": d, "title": f"{leg['to']} to {leg['from']}" if leg.get("from") and leg.get("to") else ""})
    other = other_days(t, picked, where=where)
    if (picked or {}).get("status") == "gone":
        return f"{go}|{back}", "Your flights aren't sold any more", "Pick new ones for these days", {"go": "flights"}
    if other:
        return (f"other|{go}|{back}", "Your flights are for other days" if other[0] != other[1] else "Your flight is for another day",
                f"Picked for {span(*other)}{year(other[0], go)}, {the_trip_is(other[0])}", {"go": "flights"})
    return f"{go}|{back}", "No flights yet", f"{span(go, back)}: they're on sale now", {"go": "flights"}


def gaps(t: dict, flights: list[dict], nights: list[dict], where: list[dict], picked: dict | None, today: str, passport: str = "") -> list[dict]:
    """What the plan still misses, each with where to fix it. Only from stored facts: a false alarm is worse than a missed one."""
    go, back, out = t["away"]["fly_out"], t["away"]["fly_back"], []
    if back < today:
        return []

    def add(kind, key, tone, text, sub, do=None):
        out.append({"key": f"{kind}|{key}", "kind": kind, "tone": tone, "text": text, "sub": sub, "do": do})

    line = flights_gap(t, flights, where, picked, today)
    if line:
        add("flights", line[0], "warn", *line[1:])
    row = []
    for x in [*nights, None]:   # nights in a row in one city are one line
        if row and (not x or x["on"] or (x["city"], x["stay"]) != (row[0]["city"], row[0]["stay"])):
            a, z, left = row[0]["date"], later(row[-1]["date"], 1), [x["date"] for x in row if x["date"] >= today]
            if left:   # (the line keeps its key while the days go by, so that what they hid stays hidden)
                add("bed", f"{a}|{z}", "warn", f"{many(len(left), 'night')} without a bed", span(left[0], z) + (f", {row[0]['city']}" if row[0]["city"] else ""),
                    {"go": "hotels", "stay": row[0]["stay"]} if row[0]["stay"] is not None else {"go": "stays"})
            row = []
        if x and not x["on"]:
            row.append(x)
    for x in changes(t, where, flights):
        if not x["ticket"] and x["date"] >= today:
            add("ticket", f"{plain(x['from'])}|{plain(x['to'])}|{x['date']}", "warn", f"No ticket from {x['from']} to {x['to']}", f"You change cities on {weekday(x['date'])[:3]} {md(x['date'])}",
                {"go": "booking", "kind": "train", "date": x["date"], "title": f"{x['from']} to {x['to']}"})
    lands = way_there(flights).get("arrive")
    stay = next((x for x in where if x["stay"] is not None and lands and x["start"] == lands[:10]), None)
    if stay and lands[:10] >= today and not any(x["on"] == "hotel" and x["date"] == later(lands, -1) for x in nights):
        when, eve = f"You land at {twelve(lands)} on {weekday(lands)}", weekday(later(lands, -1))
        if lands[11:] < "04:00":
            add("night", lands, "warn", f"{when}: your first night is {eve}", f"The stay in {stay['city']} starts a day too late, book it from {eve} on", {"go": "stays", "stay": stay["stay"]})
        elif lands[11:] < "12:00":
            add("early", lands, "info", when, f"Rooms open around 3 PM: drop the bag, or book {eve} night too", {"go": "stays", "stay": stay["stay"]})
    if is_day(passport) and t.get("country_iso") and abroad(t) and passport < six_months(back):
        add("passport", passport, "warn", f"Your passport expires on {md(passport)}, {passport[:4]}", "That's before you're back: renew it first" if passport <= back
            else "Many countries want 6 more months after the trip: check the entry rules, or renew it", {"go": "settings"})
    return out


def six_months(d: str) -> str:
    """The same day six months later, or the last one of a shorter month."""
    y, m = date(d).year + (date(d).month > 6), (date(d).month + 5) % 12 + 1
    return dt.date(y, m, min(date(d).day, calendar.monthrange(y, m)[1])).isoformat()


def booked(t: dict, flights: list[dict], nights: list[dict], where: list[dict]) -> dict:
    """{"done": 0, "of": 3}: the way there, the way back, each stay (one when none is set) and each change of city. A stay counts when every night has a bed."""
    beds_ = {x["date"]: x["on"] for x in nights}
    inside = lambda x: [beds_[d] for d in (later(x["start"], n) for n in range(apart(x["start"], x["end"]))) if d in beds_]
    stays = [bool(inside(x)) and all(inside(x)) for x in where if x["stay"] is not None]
    rows = ([] if t.get("way") == "car" and not flights else [v == "booked" for v in ways(t, flights).values()]) + (stays or ([all(beds_.values())] if beds_ else [])) + [x["ticket"] for x in changes(t, where, flights)]
    return {"done": sum(rows), "of": len(rows)}


def say(t: dict, flights: list[dict], nights: list[dict], where: list[dict], hidden=()) -> str:
    """Flights picked, hotel still open. hidden: the keys of the lines they don't want to hear about; the nights of these aren't mentioned here either."""
    way, stays = list(ways(t, flights).values()), {x["stay"] for x in where if x["stay"] is not None}
    ground = {"car": "car", "train": "train"}.get(t.get("way") or "") if not flights else None
    done, some, off = way.count("booked"), sum(bool(v) for v in way), elsewhen(flights)
    if ground == "car":
        a = "By car"
    elif ground == "train" and done != 2:
        a = "Train there booked, not back" if done else "No train tickets yet"
    elif done and not flights and not any(b["kind"] == "flight" for b in t.get("bookings") or []):
        a = "Way there and back booked" if done == 2 else "One way booked"   # by car or train
    elif not some and (off or t.get("itinerary_url") and (t.get("itinerary") or {}).get("status") != "gone"):   # (the same words as in gaps)
        a = off_text(off)
    else:
        a = "Flights booked" if done == 2 else "1 of 2 flights booked" if done else "Flights picked" if some == 2 else "1 of 2 flights picked" if some else "No flights yet"
    quiet = [k.split("|")[1:] for k in hidden if re.fullmatch(r"bed\|[^|]+\|[^|]+", k)]
    free = [x for x in nights if not x["on"] and not any(first <= x["date"] < last for first, last in quiet)]
    open_ = {x["stay"] for x in free} & stays
    if free:
        b = "no stays yet" if not stays else "hotel still open" if len(stays) == 1 else f"{len(open_)} of {len(stays)} stays still open" if open_ else f"{'a night' if len(free) == 1 else many(len(free), 'night')} still open"
    elif any(x["on"] == "hotel" for x in nights):
        b = "hotels booked" if len({x["stay"] for x in nights if x["on"] == "hotel"} & stays) > 1 else "hotel booked"
    else:   # a day trip, nights on board, or they sleep at a friend's
        return f"{a}."
    return f"{a}, {b}."


def next_step(t: dict, flights: list[dict], lines: list[dict], hidden, pack: dict | None, today: str) -> dict | None:
    """The one thing to do next, for the button on the trip's card. lines: gaps(); hidden: the keys of those they don't want to hear about."""
    go, back = t["away"]["fly_out"], t["away"]["fly_back"]
    if back < today:
        return None
    find = lambda kind: next((x for x in lines if x["kind"] == kind), None)
    line, way = find("flights"), ways(t, flights)
    if go >= today and not any(way.values()):
        if not line:
            return None   # not on sale yet: nothing to do
        if line["key"] not in hidden and line["do"].get("kind") == "train":
            return {"label": "Add your train tickets"} | line["do"]
        if line["key"] not in hidden:
            return {"label": "Check your flights"} | line["do"] if line["do"]["go"] == "booking" else {"label": "Choose flights", "go": "flights"}
    shown = [x for x in lines if x["key"] not in hidden]
    bed, ticket = (next((x["do"] for x in shown if x["kind"] == kind), None) for kind in ("bed", "ticket"))
    if bed:
        liked = any(h["status"] == "liked" and h["stay"] == bed.get("stay") for h in t.get("hotels") or [])
        return {"label": "Book a hotel" if liked else "Choose a hotel"} | bed
    if ticket:
        return {"label": f"Get the ticket to {ticket['title'].split(' to ')[-1]}"} | ticket
    leg = next((x for x in flights if x["source"] == "picked"), None)
    if leg and go >= today and "booked" not in way.values():
        title = ", ".join(x for x in (f"{leg['from']} to {leg['to']}" if leg["from"] and leg["to"] else "", " / ".join(leg["flights"])) if x)
        return {"label": "Add your flight booking", "go": "booking", "kind": "flight", "date": leg["depart"] or leg["date"], "title": title}
    if pack and pack["done"] < pack["n"] and 0 <= apart(today, go) <= 14:
        return {"label": "Pack", "go": "packing"}
    return None


# ---- is that a good price?

def usual_range(res: dict) -> list | None:
    """What Google calls usual for these days: its own fields, else "usual range $300–700" in the label."""
    a, z = res.get("usual_low_usd"), res.get("usual_high_usd")
    if not (number(a) and number(z)):
        m = re.search(r"usual\D{0,30}\$\s?([\d,]+)\s*(?:[-\u2010-\u2015]|to|and)\s*\$?\s?([\d,]+)", str(res.get("price_label") or ""), re.I)
        a, z = (float(x.replace(",", "") or 0) for x in m.groups()) if m else (0, 0)
    return [round(a), round(z)] if 0 < a < z else None


THAN = dict.fromkeys(("cheaper", "lower", "less", "below", "under"), "low") | dict.fromkeys(("higher", "more", "above", "over"), "high")   # "$210 cheaper than usual" is low,
SAYS = {"low": "low", "typical": "usual", "usual": "usual", "high": "high"} | THAN                                                         # "typical for Economy" is usual
LABEL = re.compile(r"\b(?:(<>)\b(?:(?!\b(?:<>)\b)[^.;,]){0,24}\b(?:usual|typical|average|normal)|(low|typical|usual|high))\b".replace("<>", "|".join(THAN)), re.I)


def judged(price, cheapest=None, label: str = "", usual: list | None = None, readings=(), saves=None, fits: bool = True) -> dict | None:
    """Is this price low, usual or high for these days? readings: what they cost at the checks of the same days, this one included.
    Google's word counts when it's about this price (its label is for the cheapest in the list), then the usual range, then what we saw ourselves."""
    if not number(price) or price <= 0:
        return None
    seen = [x for x in readings if number(x) and x > 0]
    middle = statistics.median(seen) if len(seen) >= 5 else None
    word = LABEL.search(re.sub(r"(?i)usual(?:ly)? range.*", "", str(label or "")))
    if word and price <= 1.15 * (cheapest if number(cheapest) and cheapest > 0 else price):
        verdict = SAYS[(word[1] or word[2]).lower()]
    elif usual:
        verdict = "low" if price < usual[0] else "high" if price > usual[1] else "usual"
    else:
        verdict = "low" if middle and price <= .75 * middle else ""
    less = max(0, *(round(x) for x in ((sum(usual) / 2 - price) if usual else 0, middle - price if middle else 0, saves if number(saves) else 0)))
    return {"usual": usual, "verdict": verdict, "cheap": bool(fits and verdict == "low" and less >= 60), "saves": less, "seen": len(seen)}


# ---- the packing list

NEEDED = re.compile(r"passport|authori[sz]ation|\bvisas?\b|insurance|\b(?:credit|debit|bank|contactless|travel) (?:\w+ ){0,3}cards?\b|prescription|medicine|\bmeds\b", re.I)


def counts(nights: int, laundry: str = "auto", every=None) -> dict:
    """How many tees, socks and underwear a trip needs: one for each day, or for each day between two washes, and one spare of what's worn underneath.
    every: days between washes as the last list says; without one a week, from 8 nights on."""
    days = max(0, nights) + 1
    every = None if laundry == "no" else int(every) if number(every) and every >= 2 else 7 if nights >= 8 else None
    n = min(days, every) if every else days
    return {"days": days, "underwear": n + 1, "socks": n + 1, "tops": n, "every": every if n < days else None,
            "why": (f"{many(n, 'day')} between washes" if n < days else f"{many(n, 'day')} without a wash") + ", one spare"}


NUMBERS = r"#\d+\b(?:\s*(?:,|/|\+|&|and\b|or\b)?\s*#\d+\b)*"


def in_words(item: str) -> str:
    """"Socks #48 Navy, #49 Smoke" -> "Socks Navy, Smoke": the numbers of the closet are for the app, the commas for them."""
    text = re.sub(NUMBERS, " ", re.sub(rf"[(\[]\s*{NUMBERS}\s*[)\]]", " ", item))
    return re.sub(r"\s+([,;:)])|(?<=\()\s+", r"\1", " ".join(text.split())).strip(" ,;:/+&")


def pack_list(prep: dict | None, own: dict, ticks: list[dict], closet: dict, much: dict) -> dict | None:
    """The packing list as it's shown: what Claude wrote, with what they added, hid and changed on top (that survives every new list), in groups:
    what they mustn't forget, clothes, the rest, and what's packed on the last morning. closet: {id: {"short", "pic"}}; much: counts()."""
    rows, theirs = [], [dict(x) for x in own.get("add") or []]
    lines = [(str(c.get("category") or "Other"), i) for c in (prep or {}).get("packing") or [] for i in c.get("items") or [] if str(i.get("item") or "").strip()]
    if not lines and not theirs:
        return None
    flags, left = any(i.get("must") for _, i in lines), 6
    for cat, i in lines:
        ids, text = closet_ids(i), str(i["item"]).strip()
        clothes = bool(ids) or re.match(r"(?i)clothe?s?|clothing|shoes", cat) is not None
        must = bool(i.get("must")) if flags else not clothes and NEEDED.search(text) is not None
        kind = "must" if must and left > 0 else "last" if i.get("last") else "clothes" if clothes else "other"
        left -= kind == "must"
        daily = i.get("daily") if i.get("daily") in ("underwear", "socks") else None
        qty = f"{much[daily]} pairs" if daily == "socks" else str(much[daily]) if daily else str(i.get("qty") or "")
        rows.append({"kind": kind, "group": {"must": "Don't forget", "clothes": "Clothes", "last": "Last thing"}.get(kind, cat),
                     "item": text, "qty": qty, "why": much["why"] if daily else str(i.get("why") or ""), "ids": ids, "own": False})
    for x in theirs:   # their own lines. When a new list has the same thing, it's one line, with their number
        line = {"item": x["item"], "ids": [x["id"]] if x.get("id") else []}
        hit = next((r for r in rows if set(r["ids"]) & set(line["ids"]) or same_line(r, line)), None)
        if hit:
            hit |= {"own": True} | ({"qty": x["qty"]} if x.get("qty") else {})
        else:
            rows.append(line | {"kind": "clothes" if line["ids"] else "other", "group": "Clothes" if line["ids"] else "Added by you", "qty": x.get("qty") or "", "why": "", "own": True})
    hide, qty = own.get("hide") or [], own.get("qty") or {}
    means = lambda text, r: text == r["item"] or same_line({"item": text, "ids": closet_ids({"item": text})}, r)
    hidden = [r["item"] for r in rows if not r["own"] and any(means(h, r) for h in hide)]
    gone = [h for h in hide if not any(means(h, r) for r in rows)]   # not even on the list this time: they can have it back all the same
    rows = [r for r in rows if r["own"] or r["item"] not in hidden]
    for r in rows:
        mine = qty.get(r["item"]) or next((v for k, v in qty.items() if means(k, r)), None)
        if mine and mine != r["qty"]:
            r |= {"was": r["qty"], "qty": mine}
        piece = closet.get(r["ids"][0]) if r["ids"] else None
        r |= {"short": None if not r["ids"] else piece["short"] if piece and len(r["ids"]) == 1 else in_words(r["item"]) or r["item"],
              "pic": f"/pic/{piece['pic']}" if piece and piece.get("pic") else None}
    mark_done(rows, ticks, same_line)
    groups: dict = {}
    for r in sorted(rows, key=lambda r: ("must", "clothes", "other", "last").index(r["kind"])):
        groups.setdefault((r.pop("group"), r["kind"]), []).append({k: v for k, v in r.items() if k != "kind"})
    return {"n": len(rows), "done": sum(r["done"] for r in rows), "bags": bags(prep or {}),
            "groups": [{"name": n, "kind": k, "items": v} for (n, k), v in groups.items()], "hidden": hidden + gone}


def told(pack: dict | None) -> dict | None:
    """The list as they see it, for the one that's written next: the same thing keeps its words, so it's found again and stays ticked, changed or hidden.
    packed: ticked already; own: added by them; hidden: they don't want these; lines: all the others."""
    if not pack:
        return None
    rows = [i for g in pack["groups"] for i in g["items"]]
    some = lambda own, done: [i["item"][:300] for i in rows if i["own"] == own and i["done"] in done][:150]
    return {"lines": some(False, (False,)), "packed": some(False, (True,)), "own": some(True, (False, True)), "hidden": [x[:300] for x in pack["hidden"]][:150]}


def change_pack(own: dict, b: dict, lines: list[dict], closet: dict) -> dict:
    """One change of theirs to the packing list. do: add, drop (their own lines), hide, show (the list's), qty ("" = as the list says).
    Doing the same twice changes nothing. lines: the list as it is, [{"item", "ids"}]; closet: {id: short name}.
    A piece of theirs is remembered with its number ("#5 ..."), so it's found again in a new list that words it differently."""
    do, piece = b.get("do"), b.get("id") if isinstance(b.get("id"), int) and not isinstance(b.get("id"), bool) else None
    item, qty = " ".join(str(b.get("item") or closet.get(piece) or "").split())[:200], " ".join(str(b.get("qty") or "").split())[:40]
    if do not in ("add", "drop", "hide", "show", "qty"):
        raise ValueError("What should happen with it?")
    if not item:
        raise ValueError("What do you want to pack?")
    ids = next((x["ids"] for x in lines if x["item"] == item), [])
    key = item if not ids or closet_ids({"item": item}) else f"#{ids[0]} {item}"
    same = lambda text: text in (item, key) or same_line({"item": text}, {"item": key})
    mine = lambda x: x["item"] == item or piece is not None and x.get("id") == piece
    add, hide, much = [dict(x) for x in own.get("add") or []], list(own.get("hide") or []), dict(own.get("qty") or {})
    if do == "add":
        hit = next((x for x in add if mine(x)), None)
        if hit:
            hit["qty"] = qty or hit.get("qty") or ""
        elif len(add) >= 100:
            raise ValueError("100 things of your own are the most.")
        else:
            add.append({"item": item, "qty": qty, "id": piece})
        hide = [x for x in hide if not (same(x) or piece is not None and piece in closet_ids({"item": x}))]   # it's wanted after all
    elif do == "drop":
        add = [x for x in add if not mine(x)]
    elif do == "hide":
        hide = hide if any(map(same, hide)) else [*hide, key][-200:]
    elif do == "show":
        if any(map(same, hide)) and not any(same(x["item"]) or set(x["ids"]) & set(closet_ids({"item": item})) for x in lines):   # the newest list left it out, as they wished: now it's theirs
            n = closet_ids({"item": item})
            add.append({"item": in_words(item) if n else item, "qty": qty, "id": n[0] if n else None})
        hide = [x for x in hide if not same(x)]
    elif any(map(mine, add)):
        add = [x | {"qty": qty} if mine(x) else x for x in add]
    else:
        much = {k: v for k, v in much.items() if not same(k)} | ({key: qty} if qty else {})
    return {"add": add, "hide": hide, "qty": much}


def bags(prep: dict) -> str:
    """45 L bag + 15 L pack: the new lists say it in a few words, from the old ones only what's short."""
    if prep.get("bags"):
        return str(prep["bags"])[:60]
    text = re.split(r"(?<!\d)\.\s|\.$", re.sub(r"\s*\([^)]*\)", "", str(prep.get("bag_choice") or "")))[0].strip()
    liters = re.findall(r"\b(\d\d) ?L\b", text)
    return text if len(text) <= 40 else " + ".join(f"{n} L" for n in liters) if liters else ""


def wear(prep: dict | None, closet: dict, pics: dict) -> list[dict]:
    """The outfits the bag makes. pics: {"5-7-18-54": file}, drawn by the helper."""
    out = []
    for o in (prep or {}).get("outfits") or []:
        ids = [i for i in dict.fromkeys(closet_ids({"ids": o.get("ids") or []})) if not closet or i in closet]
        if ids:
            name = pics.get("-".join(map(str, ids)))
            out.append({"for": str(o.get("for") or "")[:60], "ids": ids, "pic": f"/pic/{name}" if name else None})
    return out[:8]


# ---- weather

def weather_days(t: dict, where: list[dict], fc: dict) -> dict | None:
    """The newest forecast, day by day, for the place they're at then. fc: {"at": "2027-02-01 05:03", "places": [{"place", "forecast": [...]}]}."""
    rows = {(p["place"], d["date"]): d for p in fc.get("places") or [] for d in p.get("forecast") or []}
    days = []
    for n in range(max(0, apart(t["away"]["fly_out"], t["away"]["fly_back"])) + 1):
        d = later(t["away"]["fly_out"], n)
        x = base_on(where, d)
        f = rows.get((x.get("place"), d))
        if f:
            days.append({"date": d, "city": x["city"], "high_f": f.get("high_f"), "low_f": f.get("low_f"), "rain_chance": f.get("rain_chance")})
    return {"checked": fc["at"], "days": days} if days else None


def newer_weather(prep: dict, fc: dict, temp: str = "F") -> dict:
    """The weather of the packing list with a newer forecast in it, and how far that is from the one the list was made with (`moved`, from 8 °F on)."""
    old, new = prep.get("weather") or {}, {p["place"]: p.get("forecast") or [] for p in fc.get("places") or []}
    if not old.get("places") or not any(new.values()) or (fc.get("at") or "")[:10] < (prep.get("checked") or ""):
        return old
    places, diff = [], []
    for p in old["places"]:
        was = {d["date"]: d.get("high_f") for d in p.get("forecast") or []}
        rows = new.get(p["place"]) or []
        diff += [d["high_f"] - b for d in rows for b in [was.get(d["date"]) or (p.get("climate") or {}).get("avg_high_f")] if number(b) and number(d.get("high_f"))]
        places.append(p | ({"forecast": rows} if rows else {}))
    by = statistics.mean(diff) if diff else 0
    much, by = abs(round(by)) >= 8, round(by if temp == "F" else by * 5 / 9)
    return old | {"mode": "forecast", "places": places} | ({"moved": f"{abs(by)}° {'warmer' if by > 0 else 'colder'} than when this list was made"} if much else {})


# ---- opening hours, as OpenStreetMap writes them

OSM_DAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
OSM_TIME = r"\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}"
OSM_RULE = re.compile(rf"\s*((?:Mo|Tu|We|Th|Fr|Sa|Su|PH)(?:\s*[-,]\s*(?:Mo|Tu|We|Th|Fr|Sa|Su|PH))*)?:?\s*(off|closed|{OSM_TIME}(?:\s*,\s*{OSM_TIME})*)\s*")


def open_hours(text) -> list | None:
    """"Mo-Fr 18:00-02:00; Sa,Su 12:00-23:00; Tu off" -> for each day from Monday on the minutes it's open: [[1080, 1560]], past 1440 = after midnight.
    None for everything that isn't exactly understood (months, sunset, "PH off"): better not known than wrong."""
    text = re.sub(r"[\u2010-\u2015]", "-", str(text or "")).strip().rstrip(";")
    if not text or '"' in text:
        return None
    if text == "24/7":
        return [[[0, 1440]] for _ in range(7)]
    week, known = [[] for _ in range(7)], False
    for rule in text.split(";"):
        m = OSM_RULE.fullmatch(rule)
        if not m:
            return None
        days, shut = [], m[2] in ("off", "closed")
        for part in re.split(r"\s*,\s*", m[1] or "Mo-Su"):
            a, _, z = part.replace(" ", "").partition("-")
            if a == "PH" and not z and not shut and m[1] != "PH":
                continue   # "Mo-Su,PH 10:00-22:00": holidays are like any other day
            if a not in OSM_DAYS or z and z not in OSM_DAYS:
                return None
            i, j = OSM_DAYS.index(a), OSM_DAYS.index(z or a)
            days += [(i + n) % 7 for n in range((j - i) % 7 + 1)]
        times = []
        for a, b, c, d in re.findall(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})", "" if shut else m[2]):
            s, e = int(a) * 60 + int(b), int(c) * 60 + int(d)
            if s > 1440 or e > 2880 or int(b) > 59 or int(d) > 59:
                return None
            times.append([s, e if e > s else e + 1440])
        for n in days:
            week[n] = [list(x) for x in times]   # a later rule wins
        known = known or bool(times)
    return week if known else None


# ---- how far

def distance(a: dict, b: dict) -> float:
    """Kilometers as the crow flies."""
    p, q, x, y = (math.radians(float(v)) for v in (a["lat"], b["lat"], a["lon"], b["lon"]))
    h = math.sin((q - p) / 2) ** 2 + math.cos(p) * math.cos(q) * math.sin((y - x) / 2) ** 2
    return 12742 * math.asin(math.sqrt(min(1, h)))


def walk(a: dict, b: dict) -> int:
    """Minutes on foot: streets are about 1.3 times as long, at 4.5 km/h."""
    return round(distance(a, b) * 1.3 / 4.5 * 60)


def near(hotel: dict, places: list[dict]) -> dict | None:
    """"11 of 16 places within 15 min": the ones of its city whose position is known, from 5 on."""
    known = [p for p in places if number(p.get("lat")) and number(p.get("lon"))]
    if len(known) < 5 or not number(hotel.get("lat")):
        return None
    return {"n": sum(walk(hotel, p) <= 15 for p in known), "of": len(known)}


# ---- the guide

STILL_OFF = re.compile(r"(?i)^\W*cancel|\bstill\b[^.]{0,30}\b(?:cancel|called off|off\b|not?\b|nothing)|\b(?:remains?|stays?) (?:cancel|called off)|\bnothing (?:new|yet)\b"
                       r"|\b(?:won.?t|will not) (?:take place|happen|be held)|(?:\bnot|n.t) (?:yet |been )*(?:announced|published)")


def news(places: list[dict], rechecks: list[dict]) -> None:
    """What the re-checks after the guide say about its dated things, oldest first: a changed day replaces the one in the guide, `now` says what's new.
    What was cancelled or not announced and is "same" as in the guide at a later look takes place: the line goes."""
    for r in rechecks:
        for d in r.get("dated") or []:
            p = next((p for p in places if p.get("name") == d.get("name")), None) or next((p for p in places if same_thing({"item": p.get("name")}, {"item": d.get("name")})), None)
            status, what = str(d.get("status") or ""), str(d.get("what") or "")
            if p and status == "same" and (p.get("now") or {}).get("status") in ("cancelled", "not announced") and not STILL_OFF.search(what):   # ("same" could mean: still cancelled)
                del p["now"]
            if not p or status not in ("changed", "cancelled", "not announced"):
                continue
            p["now"] = {"status": status, "what": what[:400], "url": str(d.get("source_url") or "")[:500], "checked": r.get("checked")}
            if status == "changed":
                if d.get("starts") and not d.get("ends") and clock(d["starts"]) != clock(p.get("starts")):
                    p["ends"] = ""   # the old end belongs to the old start
                p |= {k: d[k] for k in ("on", "starts", "ends") if d.get(k)}


def known_dates(places: list[dict], idea: dict | None) -> list[dict]:
    """The dated things a re-check answers for: [{"name", "on", "status"}]."""
    out = [{"name": p["name"], "on": only_days(p.get("on")), "status": (p.get("now") or {}).get("status") or ""} for p in places
           if p.get("name") and (only_days(p.get("on")) or p.get("kind") == "event")]
    if idea and idea.get("event_name"):
        out.insert(0, {"name": idea["event_name"][:160], "on": [d for d in dict.fromkeys((idea.get("event_from"), idea.get("event_to"))) if d], "status": idea.get("date_status") or ""})
    return out[:40]


def only_days(v) -> list[str]:
    return [x[:10] for x in v if is_day(x)] if isinstance(v, list) else []


def clock(v) -> str | None:
    """"19:30", or None."""
    m = re.fullmatch(r"\s*([01]?\d|2[0-3]):([0-5]\d)\s*", str(v or ""))
    return f"{int(m[1]):02d}:{m[2]}" if m else None
