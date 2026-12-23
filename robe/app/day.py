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
        | {f"at{h}_f": r(temp(d, h)) for h in (8, 14, 20)} | {"day_low_f": r(j["low_f"]), "day_high_f": r(j["high_f"]), "rain_from": rain_from(d)} | ({"home": True} if d.get("home") else {})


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
