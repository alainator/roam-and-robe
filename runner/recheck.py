#!/usr/bin/env python3
"""Daily (9:30): asks for the checks that are due and sends the day's reminders.
  recheck.py hourly   (at :05) the pushes that belong to an hour: flight home, "Leave by", "Welcome back"

Checks, for the soonest trip first, then for ideas (the runner's daily cap still applies):
Only what is set up is asked for: without Claude or without the browser for the checks the kinds that need them are left out. A trip by car or train has no flights.
 - trips: a re-check of the plan 7 days and 1 day before flying; the brief once; their exact flights weekly, until they're gone or the trip
   moved to other days; weather and packing once, and every 3 days in the last two weeks; the price of a hotel they can still cancel weekly
 - ideas: once both dates are on sale; every 14 days when liked or planned, or when no flight left at a time they can take
 - what failed is tried again after 3 days, for a trip in the next two weeks the next day
 - no new packing list in the last 3 days: they're packing by then
 - after those: is the date of a planned or liked festival official by now (2 a day), and what do ideas nobody decided on cost now (monthly, 2 a day)
Reminders, one push per trip and everything once (sent.json knows what was sent): the last day to cancel a booking for free (7, 2 and 0 days
before), their own reminders and dated to-dos that aren't ticked (3 days before and on the day), and the day before they fly."""
import datetime as dt
import pathlib
import re
import sys
import time
import traceback
import urllib.error

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from runner import STATE, ROAM_URL, able, call, clock, cut, day, installed, load, log, moment, note, notify, patiently, person, pushes_on, short, town, why  # noqa: E402

OPEN_DAYS = 328                       # Google shows flights about 11 months ahead, and needs both dates
RETRY_DAYS, RECHECK_DAYS = 3, 14
WEEK, NEAR, REFRESH = 7, 14, 3        # days between checks of exact flights and hotels; "soon"; days between packing lists then
PACKING = 3                           # so many days before they fly the packing list stays as it is
MONTH, LAST_LOOKS = 30, 60            # days between looks at a festival's date and at the price of an open idea; weekly when they fly within so many days
A_DAY, BUSY = 2, 20                   # so many of each of these a day; no prices of open ideas while so many checks wait
REMIND = {"cancel": (0, 2, 7), "mine": (0, 3), "brief": (0, 3)}   # deadline kind -> how many days before
SENT = STATE / "sent.json"

date = dt.date.fromisoformat


def by_air(x: dict) -> bool:
    """Not a trip or an idea reached by car or train."""
    return x.get("by") not in ("car", "train")


def ago(today: dt.date, *days) -> int:
    """Days since the latest of these; 999 when it never happened."""
    days = [d[:10] for d in days if d]
    return (today - date(max(days))).days if days else 999


# ---- checks

def trip_checks(t: dict, today: dt.date) -> list[dict]:
    """What is due for a trip, the most urgent first."""
    away, wait = t["away"], t["pending"]
    out = date(away["fly_out"])
    left, jobs = (out - today).days, []
    failed = {(f["kind"], f["part"]): f["date"] for f in t.get("failed") or []}
    if left < 0:
        return []

    def due(kind, part, every, *checked, again=1 if left <= NEAR else RETRY_DAYS):
        """Every so many days, or `again` days after it failed."""
        f = failed.get((kind, part))
        return ago(today, f) >= again if f else ago(today, *checked) >= every

    for off in (7, 1):   # done when one was made from that day on, also one they asked for themselves
        if left <= off and (off == 1 or left > 1) and not any(r["checked"] >= (out - dt.timedelta(days=off)).isoformat() for r in t.get("rechecks") or []):
            jobs.append({"kind": "brief", "mode": "recheck", "offset": off})
    it = t.get("itinerary") or {}
    other = it and t.get("flights_for")   # the trip was moved: these flights are for its old days
    if left and by_air(t) and t.get("itinerary_url") and "itinerary" not in wait and it.get("status") != "gone" and not other:
        last = ago(today, it.get("checked"))
        if due("itinerary", None, WEEK, it.get("checked"), again=1 if last <= WEEK + 3 else RETRY_DAYS):   # not there this time: they look again the next day
            jobs.append({"kind": "itinerary"})
    # flights not picked yet: what they cost on the trip's own days
    if left and by_air(t) and not t.get("itinerary_url") and t.get("fly_into") and "flights" not in wait and not any(b["kind"] == "flight" for b in t.get("bookings") or []) \
            and (date(away["fly_back"]) - today).days <= OPEN_DAYS and ago(today, t.get("fares_tried")) >= (RECHECK_DAYS if t.get("fares") else RETRY_DAYS):
        jobs.append({"kind": "flights"})
    pr = t.get("prep") or {}
    if left and "prep" not in wait:
        was = pr.get("made_for") or away
        moved = any(was[k] != away[k] for k in ("fly_out", "fly_back"))
        stale = (pr.get("weather") or {}).get("mode") != "forecast" or moved
        if (not pr or (moved if left <= PACKING else left <= NEAR)) and due("prep", None, 1 if stale else REFRESH, pr.get("checked")):
            jobs.append({"kind": "prep"})
    if left <= OPEN_DAYS and not t.get("brief") and "brief" not in wait and due("brief", "initial", 1):
        jobs.append({"kind": "brief"})
    for b in t.get("bookings") or []:
        if b["kind"] == "hotel" and b["refundable"] and b.get("total_usd") and left <= OPEN_DAYS \
                and (b.get("cancel_by") or "") >= today.isoformat() < (b.get("start") or "")[:10]:
            w = b.get("watch") or {}
            if due("hotelwatch", b["id"], WEEK, w.get("checked"), w.get("tried"), again=RETRY_DAYS):
                jobs.append({"kind": "hotelwatch", "booking_id": b["id"]})
    return [j | {"trip_id": t["id"]} for j in jobs]


def flight_search(i: dict, today: dt.date) -> dict | None:
    """The flight search for an idea, when both of its dates are on sale."""
    go, back, home = i["fly_out"] or i["window_start"], i["fly_back"] or i["window_end"], person().airports
    if not home or not by_air(i) or i["status"] == "skip" or not i["fly_into"] or not go or date(go) <= today or (date(back or go) - today).days > OPEN_DAYS:
        return None
    return {"kind": "flights", "from": ",".join(home), "to": i["fly_into"].replace(" ", ""), "depart": go, "return": back,   # (how many people, stops and all that: the app's own choices)
            "idea_id": i["id"]}


def idea_check(i: dict, today: dt.date) -> dict | None:
    """The flight search for an idea, when it's due."""
    last, price = i.get("last_check") or {}, i.get("flight")
    if not price:
        every = RETRY_DAYS
    elif i["status"] in ("liked", "planned") or price.get("fits") is False:
        every = RECHECK_DAYS
    else:
        return None
    if last.get("status") in ("queued", "running") or ago(today, last.get("date")) < every:
        return None
    return flight_search(i, today)


def event_checks(s: dict, today: dt.date) -> list[tuple]:
    """[(check, name)]: whether the date of a festival is official by now, for planned trips, then for ideas they like. Not when it's the same day every year
    or official already, and not in the last week: the re-check of the trip looks at it then."""
    trips = {t.get("idea_id"): t for t in s["trips"] if t.get("idea_id")}
    out = []
    for i in s["ideas"]:
        t = trips.get(i["id"])
        go = t["away"]["fly_out"] if t else i.get("fly_out") or i.get("window_start")
        if not (t or i["status"] == "liked") or not i.get("event_name") or not go or "date_status" not in i or i["date_status"] in ("official", "fixed"):
            continue
        left = (date(go) - today).days
        looks = [j for j in s["jobs"] if j["kind"] == "eventdate" and j.get("idea_id") == i["id"]]
        if left < WEEK or any(j["status"] in ("queued", "running") for j in looks):
            continue
        last = ago(today, i.get("dates_checked"), *(j["finished"] for j in looks if j["status"] == "done"))
        failed, soon = ago(today, *(j["finished"] for j in looks if j["status"] == "error")), i.get("look_again") or ""
        if failed < min(last, RETRY_DAYS) or not (last >= (WEEK if left <= LAST_LOOKS else MONTH) or soon and soon <= today.isoformat() and last > (today - date(soon)).days):
            continue
        out.append((not t, left, {"kind": "eventdate", "idea_id": i["id"]}, i["title"]))
    return [x[2:] for x in sorted(out, key=lambda x: x[:2])][:A_DAY]


def old_prices(s: dict, today: dt.date, waiting: int) -> list[tuple]:
    """[(check, name)]: ideas nobody decided on yet whose price is a month old, the oldest first."""
    trips, out = {t.get("idea_id") for t in s["trips"]}, []
    for i in s["ideas"]:
        last = i.get("last_check") or {}
        if i["status"] == "new" and i["id"] not in trips and i.get("flight") and last.get("status") not in ("queued", "running") \
                and ago(today, last.get("date")) >= MONTH and (j := flight_search(i, today)):
            out.append((last["date"], j, i["title"]))
    return [x[1:] for x in sorted(out, key=lambda x: x[0])][:A_DAY] if waiting < BUSY else []


def ask(body: dict, name: str) -> int:
    """Puts a check in line (auto: theirs go before it). One that's refused doesn't stop the others."""
    what = " ".join(str(body[k]) for k in ("kind", "mode", "offset") if k in body)
    try:
        call("travel", "/api/jobs", body | {"auto": True})
        log("asked for:", what, "|", short(name))
        return 1
    except Exception as e:
        log("not taken:", what, "|", short(name), "|", why(e))
        return 0


def queue(s: dict, today: dt.date) -> int:
    todo = []
    for t in sorted(s["trips"], key=lambda t: t["away"]["fly_out"]):
        try:
            todo += [(j, t["name"]) for j in trip_checks(t, today)]
        except Exception:
            log("trip", t.get("id"), traceback.format_exc())
    trips = {t.get("idea_id") for t in s["trips"]}
    for i in s["ideas"]:
        try:
            if i["id"] in trips:
                continue   # it's a trip now: that one is priced, for its own days
            todo.append((idea_check(i, today), i["title"]))
        except Exception:
            log("idea", i.get("id"), traceback.format_exc())
    n = sum(ask(j, name) for j, name in todo if j and able(j["kind"]))
    for more in (event_checks, lambda s, today: old_prices(s, today, n + sum(j["status"] == "queued" for j in s["jobs"]))):   # the ones that can wait
        try:
            n += sum(ask(j, name) for j, name in more(s, today) if able(j["kind"]))
        except Exception:
            log("later checks", traceback.format_exc())
    return n


# ---- reminders

def when(d: str, today: dt.date) -> str:
    left = (date(d) - today).days
    return "Today" if left == 0 else f"Tomorrow, {day(d)}" if left == 1 else f"In {left} days, {day(d)}"


def leaving(t: dict, now: dt.datetime, home: list[str]) -> tuple | None:
    """(key, title, line) when they fly tomorrow, or today when yesterday's push didn't go out. The time comes from the flight they booked."""
    out = t["away"]["fly_out"]
    if not by_air(t):
        left = (date(out) - now.date()).days
        word = {0: "today", 1: "tomorrow"}.get(left)
        return word and (f"{t['id']}|fly|{out}", f"Your trip starts {word}", f"Your trip starts {word}, {day(out)}, by {t['by']}.")
    mine = [b for b in t.get("bookings") or [] if b["kind"] == "flight" and b.get("start") and 0 <= (date(b["start"][:10]) - date(out)).days <= 1]
    b = min(mine, key=lambda b: b["start"], default={})   # (a flight just after midnight is booked for the day after)
    d, time_ = (b.get("start") or out)[:10], (b.get("start") or "")[11:16]
    left = (date(d) - now.date()).days
    if left not in (0, 1):
        return None
    at = clock(dt.time.fromisoformat(time_)) if re.fullmatch(r"\d\d:\d\d", time_) else ""
    port = home and re.search(r"\b(" + "|".join(map(re.escape, home)) + r")\b", f"{b.get('place')} {b.get('title')} {b.get('notes')}")
    early = left and at and time_ > now.strftime("%H:%M")   # most airlines open check-in 24 hours before
    word = "tomorrow" if left else "today"
    line = (f"You fly out {word}, {day(d)}" + (f", {at}" if at else "") + (f" from {port[1]}" if port else "") + ": check in now"
            + (f" (or from {at} today, if it isn't open yet)" if early else "") + "." + (f" Confirmation {b['confirmation']}." if b.get("confirmation") else ""))
    return f"{t['id']}|fly|{d}", f"You fly out {word}", line


def reminders(t: dict, now: dt.datetime, home: list[str]) -> list[tuple]:
    """[(key, title, line)]: what there is to say about a trip today, the most urgent first. What a missed day should have said comes the next."""
    today, out = now.date(), []
    for d in t.get("deadlines") or []:
        left = (date(d["date"]) - today).days
        step = next((n for n in REMIND.get(d["kind"], ()) if 0 <= left <= n), None)
        if step is None or d.get("done"):
            continue
        title, item = "Trip reminder", d["item"]
        if d["kind"] == "cancel":
            title = "Free cancellation ends " + ("today" if not left else "tomorrow" if left == 1 else f"in {left} days")
            item = item[:1].lower() + item[1:]
        out.append((left, title == "Trip reminder", f"{t['id']}|{d['key']}|{step}", title, f"{when(d['date'], today)}: {item}"))
    fly = leaving(t, now, home)
    return ([fly] if fly else []) + [x[2:] for x in sorted(out)]


def remind(s: dict, now: dt.datetime) -> bool:
    """One push per trip with everything that wasn't said yet. False when one couldn't be sent: it isn't marked as sent then."""
    if not pushes_on():
        return True   # (nowhere to send them: the app shows the same things)
    fine, today, home = True, now.date().isoformat(), person().airports or s["settings"].get("home_airports") or []
    for t in s["trips"]:
        try:
            sent = load(SENT)
            due = [r for r in reminders(t, now, home) if r[0] not in sent]
            if not due:
                continue
            lines = "\n".join(cut(line, max(40, 900 // len(due))) for _, _, line in due)
            if notify(due[0][1] + (f" and {len(due) - 1} more" if len(due) > 1 else ""), f"{short(t['name'])}\n{lines}", "alarm_clock",
                      f"{ROAM_URL}#trip/{t['id']}/overview"):
                old = (now.date() - dt.timedelta(days=400)).isoformat()
                note(SENT, **{k: "" for k, v in sent.items() if v <= old} | {r[0]: today for r in due})
                log("reminded:", short(t["name"]), "|", "; ".join(r[1] for r in due))
            else:
                fine = False
        except Exception:
            log("trip", t.get("id"), traceback.format_exc())
    return fine


# ---- every hour: pushes that belong to the hour of a flight, by the clock where it leaves

def night(m: dt.datetime) -> bool:
    """Between 11 PM and 8 AM nothing wakes them up."""
    return m.hour >= 23 or m.hour < 8


def where(t: dict) -> str:
    return town(t.get("city")) or short(t["name"])


def last_things(t: dict, first_way: bool) -> str:
    """What's packed on the last morning. On the way there only what isn't ticked; on the way back all of it, it has to come home too."""
    items = [x for g in (t.get("pack") or {}).get("groups") or [] if g.get("kind") == "last" for x in g.get("items") or [] if not (first_way and x.get("done"))]
    names = [cut(re.sub(r"\s*\(.*?\)", "", str(x.get("item") or "")), 40).rstrip(".") for x in items[:4]]
    names = [n if n[1:2].isupper() else n[:1].lower() + n[1:] for n in names if n]
    return f"\nLast things: {', '.join(names)}." if names else ""


def flight_pushes(t: dict, now: dt.datetime) -> list[tuple]:
    """[(key, title, text)] at an hourly run for the flights of a trip whose time is known: check in, a day before (the flight out has its push in the morning
    instead, see leaving()), and when to leave, 4 hours before that. Each in the hour before it's due; not at night: then at 8, or the evening before."""
    out, hours = [], lambda n: dt.timedelta(hours=n)
    for x in t.get("legs") or []:
        go, leave = moment(x.get("depart_at")), moment(x.get("leave_at"))
        if not go or not go.tzinfo or now >= go:
            continue
        here, a, z, numbers = now.astimezone(go.tzinfo), x.get("from"), x.get("to"), x.get("flights") or []   # (a booking in plain words, "Flight to Lisbon", has no airports)
        if x.get("dir") != "out" and now >= go - hours(25) and not night(here):
            b = next((b for b in t.get("bookings") or [] if b["id"] == x.get("booking_id")), {})
            by = f" Leave by {clock(leave)}{'' if leave.date() == go.date() else leave.strftime(' on %A')}." if leave else ""
            out.append((f"{t['id']}|checkin|{go.date()}|{a or ''}", f"You fly {'home' if x.get('dir') == 'back' else 'on'} {'tomorrow' if go.date() > here.date() else 'today'}",
                        f"{where(t)}\n{day(go.date().isoformat())}, {clock(go)}" + (f" from {a}" if a else "") + (f", {numbers[0]}" if numbers else "") + "."
                        + (" Check in now." if now >= go - hours(24) else f" Check in from {clock(go)} today.") + by
                        + (f" Confirmation {b['confirmation']}." if b.get("confirmation") else "")))
        if leave and leave.tzinfo and now < leave:
            due = leave - hours(4)
            if night(due):
                due = due.replace(hour=21, minute=0) - dt.timedelta(days=due.hour < 8)
            if now >= due - hours(1) and (not night(here) or now >= leave - hours(4)):   # (at night only when it can't wait: the evening's run was missed)
                to, change = f" to {z}" if z else "", bool(numbers[1:])   # (with a change of planes the first one doesn't go all the way)
                flight = f"{numbers[0] if numbers else 'Your flight'}{'' if change else to} leaves{f' {a}' if a else ''} at {clock(go)}{', on the way' + to if change and to else ''}."
                out.append((f"{t['id']}|leave|{leave.strftime('%Y-%m-%dT%H:%M')}", f"Leave by {clock(leave)}", flight + last_things(t, x.get("dir") == "out")))
    return out


def went(t: dict) -> bool:
    """A sign that they really went: flights, a booking, a hotel marked as booked, something ticked or tapped. A trip that stayed a plan isn't asked about."""
    return bool(t.get("legs") or t.get("bookings") or any(h.get("status") == "booked" for h in t.get("hotels") or [])
                or any((t.get("ticks") or {}).values()) or any((t.get("marks") or {}).values()))


def welcome(t: dict, now: dt.datetime) -> tuple | None:
    """(key, title, text) on the day after they flew back, from 10 AM at home, or on one of the next two. Not while a flight is still ahead: the trip got longer."""
    home, back = now.astimezone(person().tz), t["away"]["fly_back"]
    ahead = any(go and go.tzinfo and go > now for go in (moment(x.get("depart_at")) for x in t.get("legs") or []))
    if not 1 <= (home.date() - date(back)).days <= 3 or not 10 <= home.hour < 22 or ahead or not went(t):
        return None
    return (f"{t['id']}|home|{back}", f"Welcome back from {where(t)}",
            "What was great? Tap the places you'd go back to. It takes a minute, and the next ideas start from there.")


def say(t: dict, key: str, title: str, text: str, tag: str, page: str) -> None:
    """A push about a trip, once. One that couldn't be sent comes with the next run, as long as it still helps."""
    if pushes_on() and key not in load(SENT) and notify(title, text, tag, f"{ROAM_URL}#trip/{t['id']}/{page}"):
        note(SENT, **{key: dt.date.today().isoformat()})
        log("said:", title, "|", short(t["name"]))


def hourly(s: dict, now: dt.datetime) -> None:
    for t in s["trips"]:
        try:
            for push in flight_pushes(t, now):
                say(t, *push, "airplane" if "|checkin|" in push[0] else "alarm_clock", "today")
            back = welcome(t, now)
            if back and back[0] not in load(SENT):
                been_there(t)
                say(t, *back, "wave", "guide/great")
                if not pushes_on():
                    note(SENT, **{back[0]: dt.date.today().isoformat()})   # (the app was told, once is enough)
        except OSError as e:   # the app doesn't answer, or says no: the next run tries again
            log("trip", t.get("id"), "|", why(e))
        except Exception:
            log("trip", t.get("id"), traceback.format_exc())


def been_there(t: dict) -> None:
    """The app puts the cities of the trip on the list of places they've been to, once."""
    try:
        log("been there:", short(t["name"]), call("travel", f"/api/runner/trips/{t['id']}/home", {}).get("added"))
    except urllib.error.HTTPError as e:
        if e.code != 404:   # (an app that doesn't know this yet: only the push)
            raise


def main():
    if not installed("travel"):
        return
    if "hourly" in sys.argv:
        return hourly(patiently(lambda: call("travel", "/api/state")), dt.datetime.now(dt.timezone.utc))
    s = patiently(lambda: call("travel", "/api/state"), 6, 10)
    log(queue(s, dt.date.today()), "checks asked for")
    for _ in range(4):   # a push that can't be sent now: again in 10 minutes
        if remind(s, dt.datetime.now()):
            break
        time.sleep(600)


if __name__ == "__main__":
    main()
