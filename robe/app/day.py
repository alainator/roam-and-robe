"""What a day is like: from the hours of the forecast to the few words above the picks, and when a jacket can come off. Plain functions without a
database or a clock: server.py hands in the numbers. A day of the forecast: {"date", "high_f", "low_f", "rain_pct", "gust_mph", "hours": [[hour, °F, chance of rain]]};
without hours (an old forecast) the high and the low of the day stand in for them.
Inside it's always °F and mph. What's said is in their units: `say`, filled in by server.py from the settings."""
from __future__ import annotations

OUT = range(8, 22)   # a day is judged by 8 AM to 9 PM: nobody dresses for the coldest hour of the night
DAYS = ((84, "Hot"), (74, "Warm"), (62, "Mild"), (50, "Cool"), (-99, "Cold"))   # the word for a day, by its high ...
STARTS = ((67, "Warm"), (56, "Mild"), (46, "Cool"), (-99, "Cold"))              # ... and for its morning
WORDS = ["midnight", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "noon"]


say = {"temp": "F", "clock": "12", "wind": "mph"}


def deg(f: float) -> int:
    """A temperature as they read it."""
    return round(f if say["temp"] == "F" else (f - 32) * 5 / 9)


def step(f: float) -> int:
    """A difference of temperatures."""
    return round(f if say["temp"] == "F" else f * 5 / 9)


def wind(mph: float) -> str:
    return f"{round(mph)} mph" if say["wind"] == "mph" else f"{round(mph * 1.609)} km/h"


def clock(h: int) -> str:
    """14 -> "two": the hour in a sentence about the day. "14:00" for whoever counts to 24."""
    if say["clock"] == "24":
        return f"{h}:00"
    return WORDS[h] if h <= 12 else WORDS[h - 12]


THERE = range(8, 17)   # a day with the work somewhere else: from 8 to 5 its weather counts, before and after that the one at home


def elsewhere(d: dict, there: dict, name: str, home: str) -> dict:
    """A day at home spent working at another place: the hours there, the morning and the evening at home. d, there: the same day of both forecasts, with hours.
    Only the rain there makes it a rainy day (that's where they walk around); the rain at home is said, for the way to the door."""
    mine, h_ = {h: (t, r) for h, t, r in d.get("hours") or []}, {h: (t, r) for h, t, r in there.get("hours") or []}
    part = lambda x: {k: x.get(k) for k in ("high_f", "low_f", "rain_pct")}
    work = [h_[h] for h in THERE if h in h_]
    if len(work) < len(THERE) or not mine:   # (without hours: all of it there)
        return there | {"date": d["date"], "site": part(there) | {"name": name}, "base": part(d) | {"name": home, "wet": []}}
    wet = [r for _, r in work if r is not None]
    hours = [[h, *(h_[h] if h in THERE else (t, None))] for h, (t, _) in sorted(mine.items())]
    all_day = [r for h, (_, r) in mine.items() if r is not None and 5 <= h < 22]
    soaked = lambda a, b: any((mine.get(h) or (0, 0))[1] is not None and mine[h][1] >= 50 for h in range(a, b) if h in mine)
    temps = [t for _, t, _ in hours]
    return d | {"hours": hours, "high_f": max(temps), "low_f": min(temps), "rain_pct": max(wet, default=there.get("rain_pct") or 0), "gust_mph": there.get("gust_mph"),
                "site": {"name": name, "high_f": max(t for t, _ in work), "low_f": min(t for t, _ in work), "rain_pct": max(wet, default=None)},
                "base": {"name": home, "high_f": d["high_f"], "low_f": d["low_f"], "rain_pct": max(all_day, default=None),
                         "wet": [x for x, a, b in (("before you leave", 5, 8), ("when you're back", 17, 22)) if soaked(a, b)]}}


def two_places(d: dict) -> str:
    """"Bradford 44\u201358\u00b0 and dry. In Leeds it rains before you leave: ...": what a day with the work somewhere else is like, in both places."""
    a, b = d["site"], d["base"]
    rain = lambda x: "rain" if (x.get("rain_pct") or 0) >= 50 else "dry"
    line = f"{a['name']} from 8 to 5: {deg(a['low_f'])}\u2013{deg(a['high_f'])}\u00b0, {rain(a)}." if say["clock"] == "12" else f"{a['name']} from 8:00 to 17:00: {deg(a['low_f'])}\u2013{deg(a['high_f'])}\u00b0, {rain(a)}."
    if b["wet"]:
        return line + f" Rain in {b['name']} {' and '.join(b['wet'])}" + ("." if rain(a) == "rain" else ": keep an umbrella in reach.")
    return line + (f" {b['name']} stays dry." if rain(a) == "rain" and b.get("rain_pct") is not None and b["rain_pct"] < 30 else "")


def word(t: float, of: tuple = DAYS) -> str:
    """One word for one day, whoever says it (the headline, a card, the text about an outfit), by the whole degrees that stand next to it."""
    return next(w for least, w in of if round(t) >= least)


def digits(h: int) -> str:
    """14 -> "2"; the evening gets its PM where "8" would be the morning."""
    if say["clock"] == "24":
        return f"{h}:00"
    return "noon" if h == 12 else f"{h - 12} PM" if h >= 20 else str((h - 1) % 12 + 1)


def with_hours(d: dict, hours: dict, rain: dict) -> dict:
    """A day of the forecast with its hours. hours: {"2026-12-24T08:00": [°F, feels like]}, rain: {same: chance}."""
    at = [(h, f"{d['date']}T{h:02d}:00") for h in range(24)]
    return d | {"hours": [[h, hours[k][0], rain.get(k)] for h, k in at if k in hours and hours[k][0] is not None]}


def temp(d: dict, h: int) -> float | None:
    return next((t for x, t, _ in d.get("hours") or [] if x == h), None)


def judged(d: dict) -> dict:
    """The day as somebody lives it: high, low and rain between 8 AM and 9 PM."""
    out = [(t, r) for h, t, r in d.get("hours") or [] if h in OUT]
    if len(out) < 8:
        return d
    wet = [r for _, r in out if r is not None]
    return d | {"high_f": max(t for t, _ in out), "low_f": min(t for t, _ in out)} | ({"rain_pct": max(wet)} if wet else {})


def felt(d: dict, shift: float) -> dict:
    """The day the clothes are chosen for: a few degrees warmer or colder for somebody who said so. The words keep the real one."""
    return d | {"high_f": d["high_f"] + shift, "low_f": d["low_f"] + shift, "hours": [[h, t + shift, r] for h, t, r in d.get("hours") or []], "real": d} if shift else d


def rain_from(d: dict) -> int | None:
    """The first hour from 8 AM with a chance of 50% or more."""
    return next((h for h, _, r in d.get("hours") or [] if h >= 8 and (r or 0) >= 50), None)


def public(d: dict) -> dict:
    """A day of the strip, in whole degrees. home: the trip is over by then, so it's the weather at home."""
    j, r = judged(d), lambda x: None if x is None else round(x)
    wet = [p for h, _, p in d.get("hours") or [] if h >= 8 and p is not None]   # (what falls before they're up is no umbrella)
    return {k: d.get(k) for k in ("date", "high_f", "low_f", "rain_pct", "gust_mph")} | ({"rain_pct": max(wet)} if wet else {}) \
        | {f"at{h}_f": r(temp(d, h)) for h in (8, 14, 20)} | {"day_low_f": r(j["low_f"]), "day_high_f": r(j["high_f"]), "rain_from": rain_from(d)} | ({"home": True} if d.get("home") else {}) | {k: d[k] for k in ("site", "base") if k in d}


def every_two(d: dict) -> list:
    """[[8, 38], [10, 43], ...]: the hours for the page and for whoever writes about the day."""
    return [[h, round(t)] for h, t, _ in d.get("hours") or [] if 8 <= h <= 20 and h % 2 == 0]


def head(d: dict, today: bool = True) -> dict:
    """{"words": "Cold start, dry day", "line": "38° at 8, 51° at 2, 44° by 8 tonight."}: the day in five seconds."""
    j = judged(d)
    at8, hi = temp(d, 8), j["high_f"]
    start = j["low_f"] if at8 is None else at8
    steady = hi - start <= 8
    first, most = word(hi) if steady else word(start, STARTS), word(hi)
    wet, more = rain_from(d), "dry day"
    if wet is not None:
        more = f"rain from {digits(wet)}"
    elif (j.get("rain_pct") or 0) >= 50:
        more = "rain likely"
    elif (d.get("gust_mph") or 0) >= 30:
        more = "windy"
    elif most in ("Hot", "Warm") and most != first:   # (with the hour it gets there)
        more = f"{most.lower()} by {digits(next((h for h, x, _ in d.get('hours') or [] if h in OUT and word(x) == most), 14))}"
    words = f"{first} and dry" if steady and more == "dry day" else f"{first} {'all day' if steady else 'start'}, {more}"
    three = [temp(d, h) for h in (8, 14, 20)]
    line = "" if None in three else ("{}\u00b0 at 8, {}\u00b0 at 2, {}\u00b0 by 8{}." if say["clock"] == "12" else "{}\u00b0 at 8:00, {}\u00b0 at 14:00, {}\u00b0 by 20:00{}.").format(*map(deg, three), " tonight" if today else "")
    if d.get("site"):
        line = two_places(d)
    return {"words": words, "line": line}


def off_from(d: dict, low_f: float) -> int | None:
    """The hour from which it's warm enough for clothes that are good from low_f on: between 9 and 4, and for three hours at least. Else None: not today."""
    h_ = {h: t for h, t, _ in d.get("hours") or []}
    return next((h for h in range(9, 17) if all(h_.get(x, -99) >= low_f for x in range(h, h + 3))), None)


def spell(d: dict, lo_f: float, hi_f: float) -> tuple | None:
    """(first hour, last hour) of the longest stretch between 8 AM and 9 PM with these temperatures; None when it's under four hours."""
    best, run = [], []
    for h, t, _ in [x for x in d.get("hours") or [] if x[0] in OUT] + [[99, -999, 0]]:
        if lo_f <= t <= hi_f:
            run.append(h)
        else:
            best, run = max(best, run, key=len), []
    return (best[0], best[-1]) if len(best) >= 4 else None
