"""Time-off planner: day calendar, the ledger of time off and sick time, trip types and the days that suit them.

Pure functions over plain dicts, so they are easy to test. `holidays` is a set of days; as Holidays() it also knows which weekdays are worked.
Four ways to count time off (settings.time_off): "accrual" (some every payday), "yearly" (all of it on one day of the year), "unlimited" (only counted) and
"none" (nobody counts: no costs anywhere). Everything in here is in hours; the page shows days or hours.
"""
from __future__ import annotations

import datetime as dt

D = dt.date
ONE = dt.timedelta(days=1)
WEEK = (0, 1, 2, 3, 4)   # Monday to Friday


class Holidays(set):
    """The public and company holidays, together with the weekdays they work on (Monday is 0)."""
    def __init__(self, days=(), workdays=WEEK):
        super().__init__(days)
        self.workdays = frozenset(workdays)


def counts(settings: dict) -> str:
    """How time off is counted. Settings from before this was a choice have paydays."""
    return settings.get("time_off") or "accrual"


def has_sick(settings: dict) -> bool:
    return bool(settings.get("sick", True)) and counts(settings) != "none"


def leave_name(settings: dict) -> str:
    return settings.get("leave_name") or "Time off"


def amount(settings: dict, hours: float) -> str:
    """16 -> "2 days" or "16 h", as they count."""
    if settings.get("leave_unit") != "days":
        return f"{round(hours, 1):g} h"
    n = round(hours / float(settings.get("hours_per_day") or 8), 1)
    return f"{n:g} day{'' if n == 1 else 's'}"


def leaves_after_work(settings: dict) -> bool:
    """Can they set off on a workday, after work? `after_work` says from when ("" = no). (wfh_travel: the switch for it before there was a time.)"""
    return bool(settings["after_work"]) if "after_work" in settings else bool(settings.get("wfh_travel", True))


def parse(s: str) -> D:
    return D.fromisoformat(s)


def paydays(settings: dict, start: D, end: D) -> list[D]:
    """The paydays: every so many days from the anchor, or once or twice a month on its day; with per-date overrides (holiday moves)."""
    anchor = parse(settings["payday_anchor"])
    if settings.get("payday_every") in ("month", "halfmonth"):
        on = {anchor.day} | ({anchor.day + 15 if anchor.day <= 15 else anchor.day - 15} if settings["payday_every"] == "halfmonth" else set())
        out = set()
        for m in range(start.year * 12 + start.month - 1, end.year * 12 + end.month):
            last = ((D(m // 12, m % 12 + 1, 28) + dt.timedelta(days=4)).replace(day=1) - ONE).day
            out |= {D(m // 12, m % 12 + 1, min(d, last)) for d in on}
        return sorted(d for d in out if start <= d <= end)
    step = dt.timedelta(days=int(settings.get("payday_every_days", 14)))
    moves = {parse(k): parse(v) for k, v in settings.get("payday_overrides", {}).items()}
    d = anchor
    while d > start - step:
        d -= step
    out = []
    while d <= end + step:
        real = moves.get(d, d)
        if start <= real <= end:
            out.append(real)
        d += step
    return sorted(out)


def sick_resets(settings: dict, start: D, end: D) -> list[D]:
    """The yearly sick-hours resets after `start`, up to and including `end`.

    sick_reset_date is the reset as given for its own year. Where it follows the employer's rule (the first
    2-week pay period that starts after `sick_after`, their hire day) the other years follow the rule too:
    the day moves a little every year. Otherwise it's the same day every year."""
    if not has_sick(settings) or not settings.get("sick_reset_date"):
        return []
    r = parse(settings["sick_reset_date"])
    step = dt.timedelta(days=int(settings.get("payday_every_days", 14)))
    after = str(settings.get("sick_after") or "")
    m, d = (int(x) for x in (after or "01-01").split("-"))
    rule = lambda y: on_day(y, m, d)
    follows = bool(after) and rule(r.year) < r <= rule(r.year) + step
    out = []
    for y in range(start.year, end.year + 1):
        if y == r.year:
            day = r
        elif follows:
            day = r + ((rule(y) - r) // step + 1) * step   # the first period start after that day
        else:
            day = on_day(y, r.month, r.day)
        if start < day <= end:
            out.append(day)
    return out


def on_day(y: int, m: int, d: int) -> D:
    return dt.date(y, m, 28 if (m, d) == (2, 29) else d)


def leave_resets(settings: dict, start: D, end: D) -> list[D]:
    """The days after `start`, up to and including `end`, on which the year's time off is there again ("yearly")."""
    m, d = (int(x) for x in str(settings.get("leave_reset") or "01-01").split("-"))
    return [day for y in range(start.year, end.year + 1) if start < (day := on_day(y, m, d)) <= end]


def is_free(d: D, holidays: set[D]) -> bool:
    return d.weekday() not in getattr(holidays, "workdays", WEEK) or d in holidays


def trip_workdays(trip: dict, holidays: set[D]) -> list[D]:
    a, b = parse(trip["start"]), parse(trip["end"])
    out, d = [], a
    while d <= b:
        if not is_free(d, holidays):
            out.append(d)
        d += ONE
    return out


def ledger(settings: dict, holidays: set[D], trips: list[dict], end: D, today: D | None = None) -> dict:
    """Simulate PTO and sick balances from the as-of date to `end`, and always as far as the next sick reset: only there it shows
    which sick hours aren't planned.

    Order on a given day: sick reset, then what comes in (a payday, or the new year's time off), then time taken.
    Sick hours go first on a trip that allows them, but only before the next reset.
    A day two trips share is taken once (by the one that starts first). What a trip took up to the as-of
    date is already in the balance: it's counted as `taken`, not subtracted again.
    `now` is the balance today; the lowest PTO and the next reset are the ones still to come.
    `off`: every workday off, whose it is and what it takes ("sick", "pto", or "taken" when it's in the balance already).
    """
    mode, with_sick, unit = counts(settings), has_sick(settings), lambda n: amount(settings, n)
    hpd = 0.0 if mode == "none" else float(settings.get("hours_per_day", 8))
    a_year = float(settings.get("pto_per_year") or 0)
    cap = float("inf") if mode != "accrual" or settings.get("pto_cap") in (None, "") else float(settings["pto_cap"])
    acc = a_year / float(settings.get("paydays_per_year", 26))
    grant = float(settings.get("sick_per_year") or 0)
    asof = parse(settings["balance_as_of"])
    today = max(today or asof, asof)
    nxt = next(iter(sick_resets(settings, today, dt.date(today.year + 2, 12, 31))), None)
    end = max(end, nxt or end)
    pto = float(settings.get("pto_balance") or 0) if mode in ("accrual", "yearly") else 0.0
    sick = float(settings.get("sick_balance") or 0) if with_sick else 0.0

    events: list[tuple[D, int, str, dict]] = []
    for d in sick_resets(settings, asof, end):
        events.append((d, 0, "sick_reset", {}))
    if mode == "accrual":
        events += [(d, 1, "payday", {}) for d in paydays(settings, asof + ONE, end)]
    if mode == "yearly":
        events += [(d, 1, "leave_reset", {}) for d in leave_resets(settings, asof, end)]
    per_trip: dict[int, dict] = {t["id"]: {"pto": 0.0, "sick": 0.0, "taken": 0.0} for t in trips}
    whose: dict[D, dict] = {}
    off = []
    for t in sorted(trips, key=lambda t: (t["start"], t["id"])):
        for d in trip_workdays(t, holidays):
            if d in whose:
                continue
            whose[d] = t
            if d <= asof:
                per_trip[t["id"]]["taken"] += hpd
                off.append({"date": d.isoformat(), "trip": t["id"], "use": "taken"})
            elif d <= end:
                events.append((d, 2, "day_off", t))
    events.sort(key=lambda e: (e[0], e[1]))

    points = [{"date": asof.isoformat(), "pto": round(pto, 2), "sick": round(sick, 2), "kind": "start"}]
    lost_to_cap = 0.0
    lost_sick, lost_leave = [], []
    warnings = []
    now = min_pto = (pto, sick, asof)
    for d, _, kind, t in events:
        if kind == "sick_reset":
            if sick > 0:
                lost_sick.append({"date": d.isoformat(), "hours": round(sick, 2)})
            sick = grant
        elif kind == "payday":
            room = max(0.0, cap - pto)
            gain = min(acc, room)
            lost_to_cap += acc - gain
            pto += gain
        elif kind == "leave_reset":
            over = None if settings.get("carry_over") in (None, "") else max(0.0, pto - float(settings["carry_over"]))
            if over:
                lost_leave.append({"date": d.isoformat(), "hours": round(over, 2)})
            pto += a_year - (over or 0)
        else:
            use, was = per_trip[t["id"]], sick
            if with_sick and t.get("use_sick", True) and sick >= hpd:
                sick -= hpd
                use["sick"] += hpd
            else:
                pto -= hpd
                use["pto"] += hpd
            off.append({"date": d.isoformat(), "trip": t["id"], "use": "sick" if sick < was else "pto"})
        if d <= today:
            now = min_pto = (pto, sick, d)
        elif pto < min_pto[0]:
            min_pto = (pto, sick, d)
        points.append({"date": d.isoformat(), "pto": round(pto, 2), "sick": round(sick, 2), "kind": kind})

    name = leave_name(settings)
    if min_pto[0] < 0 and mode in ("accrual", "yearly"):
        warnings.append(f"{name} goes negative ({unit(min_pto[0])}) on {min_pto[2].isoformat()}.")
    if lost_to_cap > 0.01:
        warnings.append(f"{unit(lost_to_cap)} of {in_sentence(name)} not earned because the balance sat at its limit of {unit(cap)}.")
    for ls in lost_leave[:1]:
        if today.isoformat() < ls["date"] <= (today + dt.timedelta(days=180)).isoformat():   # (in January nobody has planned the whole year)
            warnings.append(f"{unit(ls['hours'])} of {in_sentence(name)} expire unused on {ls['date']}.")
    for ls in lost_sick:
        if ls["date"] > today.isoformat():
            warnings.append(f"{unit(ls['hours'])} of sick time expire unused on {ls['date']}.")
    use_by = nxt - ONE if nxt else None   # the last workday the old sick hours are good for
    while use_by and is_free(use_by, holidays):
        use_by -= ONE
    return {
        "points": points,
        "now": {"pto": round(now[0], 2), "sick": round(now[1], 2), "date": today.isoformat()},
        "per_trip": {k: {x: round(n, 2) for x, n in v.items()} for k, v in per_trip.items()},
        "end": {"pto": round(pto, 2), "sick": round(sick, 2)},
        "min_pto": {"hours": round(min_pto[0], 2), "date": max(min_pto[2], today).isoformat()},
        "lost_to_cap": round(lost_to_cap, 2),
        "next_sick_reset": nxt.isoformat() if nxt else None,
        "sick_use_by": use_by.isoformat() if use_by else None,
        "sick_unplanned": next((x["hours"] for x in lost_sick if nxt and x["date"] == nxt.isoformat()), 0),
        "warnings": warnings,
        "off": sorted(off, key=lambda x: x["date"]),
        "mode": mode,
        "next_leave_reset": next((d.isoformat() for d in leave_resets(settings, today, dt.date(today.year + 2, 12, 31))), None) if mode == "yearly" else None,
        "taken_year": {"hours": round(hpd * len({x["date"] for x in off if x["date"][:4] == str(today.year)}), 2), "year": today.year},
    }


def in_sentence(name: str) -> str:
    """"Time off" -> "time off"; "PTO" stays."""
    return name if name.isupper() else name[:1].lower() + name[1:]


def overlap(a: dict, b: dict) -> bool:
    return not (a["end"] < b["start"] or b["end"] < a["start"])


def sick_hours(settings: dict, points: list[dict], take: list[str]) -> float:
    """How many hours of these workdays sick time could cover, as the plan stands."""
    if not take:
        return 0.0
    if not has_sick(settings):
        return 0.0
    hpd, grant = float(settings.get("hours_per_day", 8)), float(settings["sick_per_year"])
    sick, day = balance_on(points, parse(take[0]))["sick"], parse(take[0]) - ONE
    got = 0.0
    for x in map(parse, take):
        if sick_resets(settings, day, x):
            sick = grant
        if sick >= hpd:
            sick -= hpd
            got += hpd
        day = x
    return got


def balance_on(points: list[dict], d: D) -> dict:
    """Balances at the start of day d (before anything on d)."""
    last = points[0]
    for p in points:
        if parse(p["date"]) < d:
            last = p
        else:
            break
    return {"pto": last["pto"], "sick": last["sick"]}


def balances_as_of(settings: dict, holidays: set[D], trips: list[dict], d: D) -> dict:
    """Both balances at the end of day d, as the stored ones say. For a day before theirs: without what came in and what was taken since."""
    asof = parse(settings["balance_as_of"])
    settings = settings | {k: settings.get(k) or 0 for k in ("pto_balance", "sick_balance")}
    if d >= asof:
        return ledger(settings, holidays, trips, d, d)["now"]
    later = ledger(settings | {"balance_as_of": d.isoformat()}, holidays, trips, asof, asof)["now"]
    pto, sick = (round(2 * float(settings[k + "_balance"]) - later[k], 2) for k in ("pto", "sick"))
    return {"pto": pto, "sick": max(0.0, sick)}


def cost(settings: dict, holidays: set[D], trips: list[dict], start: str, end: str, until: D, today: D | None = None, kept: dict | None = None) -> dict:
    """What these days off would cost as the plan stands: their own hours, and `others_pto`, the PTO the other trips need more then,
    because sick hours go to the trip that comes first. A trip on the same days is left out: it would be instead of that one.
    `before`: the balances when these days start. kept: the plans without them that were worked out already, for who asks about many days."""
    new = {"id": 0, "start": start, "end": end, "use_sick": True}
    rest = [t for t in trips if not overlap(t, new)]
    until, kept = max(until, parse(end)), {} if kept is None else kept
    key = (until, *(t["id"] for t in rest))
    if key not in kept:
        kept[key] = ledger(settings, holidays, rest, until, today)
    was, now = kept[key], ledger(settings, holidays, [*rest, new], until, today)
    total, sick = sum(now["per_trip"][0].values()), now["per_trip"][0]["sick"]
    return {"total": total, "sick": sick, "pto": total - sick, "before": balance_on(was["points"], parse(start)),
            "others_pto": round(sum(now["per_trip"][t["id"]]["pto"] - was["per_trip"][t["id"]]["pto"] for t in rest), 2)}


def travel_days(settings: dict, holidays: set[D], onsite: set[D], first_off: D, last_off: D) -> dict:
    """When you can actually be away around a block of days off.

    Out: if they can leave after work, the evening before counts too: the trip starts a day early at no cost (not on a day they
    have to be at work in person).
    Back: if landing early on the next workday is allowed (catch-up day, remote) and it isn't an onsite
    day, you can fly home overnight and land that morning.
    """
    before, after = first_off - ONE, last_off + ONE
    while is_free(before, holidays):
        before -= ONE
    while is_free(after, holidays):
        after += ONE
    wfh_out = leaves_after_work(settings) and before not in onsite and before == first_off - ONE
    back_work = bool(settings.get("land_and_work", True)) and after not in onsite and after == last_off + ONE
    out_day = before if wfh_out else first_off
    back_day = after if back_work else last_off
    return {
        "fly_out": out_day.isoformat(), "fly_back": back_day.isoformat(),
        "wfh_out": wfh_out, "land_and_work": back_work,
        "nights_away": (back_day - out_day).days,
        "blocked_by_onsite": [d.isoformat() for d in (before, after) if d in onsite],
    }


# ---- trip types: how long, how much time off, when. They're the user's: this is only what a new list starts with

def standard_types(workdays=WEEK) -> list[dict]:
    """A weekend starts on the evening of the last workday before the days off, or on the first of them."""
    free = [d for d in range(7) if d not in workdays]
    first = next((d for d in free if (d - 1) % 7 not in free), None)
    start = [] if first is None else sorted({(first - 1) % 7, first})
    row = lambda id, name, on, a, z, leave, hours, start=(), by=("plane", "train", "car"): {
        "id": id, "name": name, "on": on, "nights_min": a, "nights_max": z, "max_leave": leave, "only_holidays": False, "start_days": list(start),
        "reach": {"max_hours": hours, "where": "any"}, "by": list(by), "per_year": None}
    return [row("day", "Day trip", False, 0, 0, 0, 2, by=("train", "car")), row("weekend", "Weekend", True, 1, 2, 0, 3, start),
            row("long-weekend", "Long weekend", True, 2, 4, 2, 6), row("week", "One week", True, 5, 9, 5, None),
            row("two-weeks", "Two weeks", True, 10, 16, 10, None), row("longer", "Longer", False, 17, 60, 40, None)]


def types_of(settings: dict) -> list[dict]:
    l = settings.get("trip_types")
    return l if isinstance(l, list) else standard_types(settings.get("workdays") or WEEK)


def fit_type(types: list[dict], nights: int, leave: int | None = None) -> str:
    """The id of the type a trip of that length is, "other" when none is. Types that are on come first, then those whose time off is enough."""
    fits = [t for t in types if t["nights_min"] <= nights <= t["nights_max"]]
    best = min(fits, key=lambda t: (not t["on"], leave is not None and leave > t["max_leave"]), default=None)
    return best["id"] if best else "other"


def avoided(settings: dict, a: D, b: D) -> dict | None:
    """The first of their days to avoid that's between a and b. "05-01" to "05-31" is every year, also over New Year ("12-20" to "01-05")."""
    for x in settings.get("avoid") or []:
        f, t = str(x.get("from") or ""), str(x.get("to") or x.get("from") or "")
        if len(f) == 10 and len(t) == 10:
            spans = [(parse(f), parse(t))]
        elif len(f) == 5 and len(t) == 5:
            day = lambda y, md: on_day(y, int(md[:2]), int(md[3:]))
            spans = [(day(y, f), day(y + (t < f), t)) for y in range(a.year - 1, b.year + 1)]
        else:
            continue
        if any(s <= b and a <= e for s, e in spans):
            return x
    return None


def windows(settings: dict, holidays: set[D], start: D, end: D, onsite: set[D] | None = None, types: list[dict] | None = None) -> list[dict]:
    """Days that suit the trip types that are on, first by date: ordinary weekends as well as what a holiday makes longer.

    Every day to set off (on or after `start`, up to `end`) with every number of nights is tried: a workday they leave after work, or land on and work, costs
    nothing, any other one in between costs a day off. What two types allow belongs to the first of them. Kept is, for each type:
    - in an ordinary week the one that gives the most days off for each day taken (then the most days, the most nights),
    - around a holiday the best for each number of days taken, as long as taking more brings more days off.
    Not kept: what touches a day to avoid. Settings may carry `_holiday_names`."""
    hpd, names, none = float(settings.get("hours_per_day", 8)), settings.get("_holiday_names", {}), counts(settings) == "none"
    onsite, resets = onsite or set(), sick_resets(settings, start, D(end.year + 1, 12, 31))
    types = [t for t in (types_of(settings) if types is None else types) if t.get("on")]
    evening, morning = leaves_after_work(settings), bool(settings.get("land_and_work", True))
    longest = max((t["nights_max"] for t in types), default=0)
    days = [start + dt.timedelta(days=n) for n in range((end - start).days + longest + 3)] if types and end >= start else []
    free, work_until, hol_until = [is_free(d, holidays) for d in days], [0], [0]   # how many workdays and holidays there are before day n
    for d, f in zip(days, free):
        work_until.append(work_until[-1] + (not f))
        hol_until.append(hol_until[-1] + (d in holidays))
    not_until = [0]                                                                 # ... and days to avoid
    for d in days:
        not_until.append(not_until[-1] + bool(settings.get("avoid") and avoided(settings, d, d)))
    best: dict[tuple, dict] = {}
    for o in range(max(0, (end - start).days + 1) if days else 0):
        late = not free[o] and evening and days[o] not in onsite                    # they set off after work
        for nights in sorted({n for t in types for n in range(t["nights_min"], t["nights_max"] + 1)}):
            z = o + nights
            early = nights > 0 and not free[z] and morning and days[z] not in onsite   # they land in the morning, and work
            a, b = o + (late and nights > 0), z - early
            if b < a or late and not nights or not_until[z + 1] > not_until[o]:
                continue
            leave = work_until[b + 1] - work_until[a]
            hol = hol_until[b + 1] - hol_until[a]
            t = next((t for t in types if t["nights_min"] <= nights <= t["nights_max"] and leave <= t["max_leave"] and (hol or not t["only_holidays"])
                      and (not t["start_days"] or days[o].weekday() in t["start_days"])), None)
            if not t:
                continue
            n = b - a + 1
            first = next(k for k in range(a, b + 1) if days[k] in holidays) if hol else None
            key = (t["id"], "h", first, leave) if hol else (t["id"], "w", days[o] - dt.timedelta(days=days[o].weekday()))
            rank = (n / leave if leave else 99, n, nights, -o)
            if key not in best or rank > best[key]["rank"]:
                best[key] = {"rank": rank, "type": t["id"], "o": o, "z": z, "a": a, "b": b, "leave": leave, "late": late, "early": early, "n": n}
    picked, top = [], {}
    for key in sorted(best, key=lambda k: (k[0], k[1], k[2], k[3] if len(k) > 3 else 0)):
        x = best[key]
        if key[1] == "h":
            if x["n"] <= top.get(key[:3], 0):
                continue
            top[key[:3]] = x["n"]
        picked.append(x)
    out = []
    for x in sorted(picked, key=lambda x: (x["a"], x["b"], x["o"])):
        a, b, inside = days[x["a"]], days[x["b"]], range(x["a"], x["b"] + 1)
        take = [] if none else [days[k] for k in inside if not free[k]]
        reset = next((r for r in resets if r > take[0]), None) if take else None
        out.append({
            "type": x["type"], "start": a.isoformat(), "end": b.isoformat(), "days_off": x["n"], "workdays": len(take), "hours": len(take) * hpd,
            "per_day_taken": round(x["n"] / len(take), 2) if take else None,
            "take": [d.isoformat() for d in take],
            "holidays": [{"date": days[k].isoformat(), "name": names.get(days[k].isoformat(), "Holiday")} for k in inside if days[k] in holidays],
            "sick_days_allowed": sum(reset is None or d < reset for d in take) if has_sick(settings) else 0,
            "onsite_conflicts": [d.isoformat() for d in take if d in onsite],
            "fly_out": days[x["o"]].isoformat(), "fly_back": days[x["z"]].isoformat(), "wfh_out": bool(x["late"]), "land_and_work": bool(x["early"]),
            "nights_away": x["z"] - x["o"],
            "blocked_by_onsite": [d.isoformat() for d in (a - ONE, b + ONE) if d in onsite and not is_free(d, holidays)],
        })
    return out


def by_worth(w: dict) -> tuple:
    """The best of the windows first: no trip and no day at work in the way, no time off, the most days off for each one taken, then the longest."""
    return (bool(w.get("overlaps")), bool(w["onsite_conflicts"]), bool(w["workdays"]), -(w["per_day_taken"] or 0), -w["days_off"], -w["nights_away"], w["start"])


APART, SOON, MOST = dt.timedelta(days=28), dt.timedelta(days=21), 10   # between two breaks; until the first one can start; workdays taken in all


def year_plan(settings: dict, holidays: set[D], trips: list[dict], onsite: set[D], today: D, year: int) -> list[dict]:
    """Up to three suggestions for the rest of the year, besides the trips there are. Who said how many trips of a type they'd like gets those: wished().
    Else one long break (9 to 19 days off, at least 1.8 for each one taken) and short ones around holidays (at most 2 taken), 10 days taken in all.
    A break starts after a workday and ends before one, four weeks from the next one and from every trip, none on days to avoid and none over an onsite
    day; the balance never goes below what they want to keep. Settings may carry `_holiday_names`."""
    if any(t.get("on") and t.get("per_year") for t in types_of(settings)):
        return wished(settings, holidays, trips, onsite, today, year)
    names, none = settings.get("_holiday_names", {}), counts(settings) == "none"
    fixed = [(parse(t["start"]), parse(t["end"])) for t in trips]
    clear = lambda a, b, c, d: a - d >= APART or c - b >= APART
    # every break that's possible; of the same kind, around the same holiday (or in the same month) and with as many days taken only the longest, then the earliest
    best: dict[tuple, dict] = {}
    a, last = max(D(year, 1, 1), today + SOON), D(year, 12, 31)
    while a <= last:
        if not is_free(a - ONE, holidays) and all(a - z >= APART or z >= a for _, z in fixed):
            take, hol, b = [], [], a
            while (b - a).days < 19 and len(take) <= MOST and b not in onsite and not (settings.get("avoid") and avoided(settings, b, b)):
                if is_free(b, holidays):
                    hol += [b] * (b in holidays)
                else:
                    take.append(b)
                n = (b - a).days + 1
                if n >= 4 and len(take) <= MOST and not is_free(b + ONE, holidays) and all(clear(a, b, s, e) for s, e in fixed):
                    long = n >= 9 and len(take) and n / len(take) >= 1.8
                    if long or hol and len(take) <= 2:
                        key = (bool(long), hol[0] if hol else a.month, len(take))
                        if key not in best or n > best[key]["n"]:
                            best[key] = {"a": a, "b": b, "n": n, "take": list(take), "hol": list(hol), "long": bool(long)}
                b += ONE
        a += ONE
    short = sorted((x for x in best.values() if not x["long"]), key=lambda x: x["a"])

    def fill(chosen, start, left):
        """Every set of short breaks that fits around what's chosen already."""
        yield chosen
        for n in range(start, len(short)):
            x = short[n]
            if len(x["take"]) <= left and all(clear(x["a"], x["b"], y["a"], y["b"]) for y in chosen):
                yield from fill([*chosen, x], n + 1, left - len(x["take"]))

    named = lambda x: next((h for h in x["hol"] if "floating" not in names.get(h.isoformat(), "").lower()), None)
    size = lambda s: (-sum(x["n"] for x in s), sum(len(x["take"]) for x in s))

    def balance(s):
        """The balance with these breaks on top of the trips; None when it isn't enough."""
        extra = [{"id": -n, "name": "", "start": x["a"].isoformat(), "end": x["b"].isoformat(), "use_sick": True} for n, x in enumerate(s, 1)]
        led = ledger(settings, holidays, [*trips, *extra], D(year + 1, 1, 31), today)
        return led if enough(settings, led) else None

    out: dict = {}
    for long in [*sorted((x for x in best.values() if x["long"]), key=lambda x: (-x["n"], x["a"])), None]:
        if not long and out or long and not balance([long]):
            continue   # (short ones alone only when no long one is possible)
        what, tried = named(long) if long else "", {}
        for s in sorted(fill([long] if long else [], 0, MOST - (len(long["take"]) if long else 0)), key=size):   # the biggest first; the first one the balance allows
            if not s or what in out and size(s) >= out[what]["size"]:
                break
            tried[size(s)[1]] = tried.get(size(s)[1], 0) + 1
            s = sorted(s, key=lambda x: x["a"])
            led = balance(s) if tried[size(s)[1]] <= 4 else None   # four with as many days taken were too much: fewer then
            if not led:
                continue
            label = short_name(names.get(what.isoformat(), "a holiday")) if isinstance(what, D) else ""
            out[what] = {"size": size(s), "long": long["n"] if long else 0, "first": s[0]["a"], "plan": {
                "name": f"Long trip at {label}" if label else f"A week in {long['a']:%B}" if long and long["n"] < 12 else f"Two weeks in {long['a']:%B}" if long else "Long weekends",
                "days_off": -size(s)[0], "taken": 0 if none else size(s)[1], "pto_low": led["min_pto"]["hours"],
                "breaks": [{"start": x["a"].isoformat(), "end": x["b"].isoformat(), "days_off": x["n"], "take": [] if none else [d.isoformat() for d in x["take"]], "type": fit_type(types_of(settings), (x["b"] - parse(travel_days(settings, holidays, onsite, x["a"], x["b"])["fly_out"])).days, len(x["take"])),
                            "sick": led["per_trip"][-n]["sick"], "pto": led["per_trip"][-n]["pto"],
                            "holidays": [names.get(h.isoformat(), "Holiday") for h in x["hol"]]} for n, x in enumerate(s, 1)]}}
            break
    return [x["plan"] for x in sorted(out.values(), key=lambda x: (x["size"][0], -x["long"], x["size"][1], x["first"]))[:3]]


def enough(settings: dict, led: dict) -> bool:
    """Does the balance stay above what they want to keep? Who has none always has enough."""
    return led["mode"] not in ("accrual", "yearly") or led["min_pto"]["hours"] >= max(0, float(settings.get("reserve_hours") or 0))


def wished(settings: dict, holidays: set[D], trips: list[dict], onsite: set[D], today: D, year: int) -> list[dict]:
    """The rest of the year with as many trips of each type as they'd like (`per_year`; the trips there are count too), the longest types first. Two ways:
    the days that cost the least, and spread over the year. A trip that doesn't fit any more, or that the balance doesn't allow, is left out."""
    types, names, none = types_of(settings), settings.get("_holiday_names", {}), counts(settings) == "none"
    have = [(t.get("type") or fit_type(types, (parse(t["end"]) - parse(t["start"])).days), t) for t in trips if t["start"][:4] == str(year)]
    wish = [t | {"n": int(t["per_year"]) - sum(k == t["id"] for k, _ in have)} for t in types if t.get("on") and t.get("per_year")]
    wish = sorted((t for t in wish if t["n"] > 0), key=lambda t: -t["nights_max"])
    first, last = max(D(year, 1, 1), today + SOON), D(year, 12, 31)
    if not wish or first > last:
        return []
    many = sum(t["n"] for t in wish) + len(have)
    apart = min(APART, dt.timedelta(days=max(2, (last - first).days // (2 * many))))   # twelve weekends can't be four weeks apart
    days = {t["id"]: [w for w in windows(settings | {"_holiday_names": names}, holidays, first, last, onsite, [t]) if w["end"] <= last.isoformat() and not w["onsite_conflicts"]] for t in wish}

    worth = lambda w: (1.2 * w["workdays"] - w["days_off"], w["start"])   # (nine days off for four taken is a better week than five for two)

    def plan(name: str, spread: bool) -> dict | None:
        taken = [(parse(t["start"]), parse(t["end"])) for t in trips]
        chosen: list[dict] = []
        led = None
        for t in wish:
            left = days[t["id"]]
            for n in range(t["n"]):
                clear = lambda w: all(parse(w["start"]) - z >= apart or a - parse(w["end"]) >= apart for a, z in taken)
                far = lambda w: min((min(abs((parse(w["start"]) - z).days), abs((a - parse(w["end"])).days)) for a, z in taken), default=0)
                left = sorted((w for w in left if clear(w)), key=lambda w: (-far(w), worth(w)) if spread and taken else worth(w))
                for w in left[:12]:   # the first one the balance allows
                    extra = [{"id": -k, "name": "", "start": x["start"], "end": x["end"], "use_sick": True} for k, x in enumerate([*chosen, w], 1)]
                    now = ledger(settings, holidays, [*trips, *extra], D(year + 1, 1, 31), today)
                    if enough(settings, now):
                        chosen.append(w | {"id": -len(extra)})
                        taken.append((parse(w["start"]), parse(w["end"])))
                        led = now
                        break
                else:
                    break
        if not chosen:
            return None
        cost = lambda w: led["per_trip"][w["id"]]
        return {"name": name, "days_off": sum(w["days_off"] for w in chosen), "taken": sum(w["workdays"] for w in chosen), "pto_low": led["min_pto"]["hours"],
                "breaks": [{"start": w["start"], "end": w["end"], "days_off": w["days_off"], "take": w["take"], "type": w["type"], "sick": cost(w)["sick"], "pto": cost(w)["pto"],
                            "holidays": [h["name"] for h in w["holidays"]]} for w in sorted(chosen, key=lambda w: w["start"])]}

    out = [p for p in (plan("The best days" if not none else "Around the holidays", False), plan("Spread over the year", True)) if p]
    return out[:1] if len(out) > 1 and out[0]["breaks"] == out[1]["breaks"] else out


def short_name(holiday: str) -> str:
    """"Thanksgiving Day" -> "Thanksgiving", "New Year's Day (2028, observed)" -> "New Year", "Independence Day" -> "July 4th"."""
    name = holiday.split(" (")[0].strip()
    return {"Independence Day": "July 4th", "New Year's Day": "New Year", "Thanksgiving Day": "Thanksgiving", "Day after Thanksgiving": "Thanksgiving", "Christmas Day": "Christmas"}.get(name, name)
