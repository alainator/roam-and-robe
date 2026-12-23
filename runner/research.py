"""Trip ideas (the job kind `ideas`): somewhere to go for one kind of trip, on days the travel app has worked out. Claude gets a list of windows and picks from it;
nothing it answers can move a trip to other days, to a way of traveling they didn't ask for, or farther than they want to go. deals.py asks the same way."""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import choices  # noqa: E402
from person import Person, iso3  # noqa: E402

WAYS = ("plane", "train", "car")
MOST, WINDOWS = 4, 12      # ideas and windows in one job
LONGER = 1.25              # a way that takes a little longer than they said is worth a look, a lot longer isn't
WHERE = {"home_country": "inside their own country", "abroad": "in another country than their own", "any": "at home or abroad"}


def nice(d: str) -> str:
    return dt.date.fromisoformat(d).strftime("%a %b %-d, %Y")


def number(v) -> float | None:
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else None


def ways(p: dict) -> list[str]:
    """How they'd go: what they asked for, else what this kind of trip allows."""
    for v in (p.get("by"), (p.get("type") or {}).get("by")):
        out = [w for w in WAYS if w in ([v] if isinstance(v, str) else v or [])]
        if out:
            return out
    return ["plane"]


def windows(p: dict) -> list[dict]:
    return [w for w in p.get("windows") or [] if isinstance(w, dict) and w.get("start") and w.get("end")][:WINDOWS]


def wishes(p: dict) -> tuple[dict | None, dict | None]:
    """(the choices for flights, for places to stay), each None when the job says nothing about them."""
    pr = p["prefs"] if isinstance(p.get("prefs"), dict) else {k: p[k] for k in ("flights", "stays") if isinstance(p.get(k), dict)}
    return (choices.flights({"prefs": pr, "return": True}) if isinstance(pr.get("flights"), dict) else None), (choices.stays({"prefs": pr}) if isinstance(pr.get("stays"), dict) else None)


def how_many(p: dict) -> int:
    return max(1, min(MOST, int(number(p.get("how_many")) or 2)))


def schema(p: dict, look: bool = True, needs: list = ()) -> str:
    """The form of the answer. look: True = pages can be read, "search" = only a web search, False = nothing. needs: their musts (diet, access)."""
    base = json.loads((HERE / "ideas.schema.json").read_text())["properties"]["ideas"]["items"]
    for k in ("window_start", "window_end"):       # (the window's own days, filled in here)
        base["properties"].pop(k)
    base["properties"] |= {
        "window": {"type": "integer", "minimum": 0, "maximum": max(0, len(windows(p)) - 1), "description": "the number of the window it is for"},
        "by": {"type": "string", "enum": ways(p), "description": "how they get there"},
        "hours": {"type": "number", "description": "hours one way: the flight time, or the train ride or drive from their home"},
        "stops": {"type": ["integer", "null"], "minimum": 0, "description": "by plane: the fewest stops from their airports on such days; null when you couldn't confirm it, and by train or car"},
        "cost_note": {"type": "string", "description": "one short sentence: roughly what getting there and a night there cost, and how sure that is"}}
    if needs:
        base["properties"]["needs"] = {"type": "array", "description": "one entry for each must", "items": {"type": "object", "required": ["need", "met", "seen"], "properties": {"need": {"type": "string", "enum": list(needs)},
                                       "met": {"type": "string", "enum": ["yes", "no", "not confirmed"], "description": "yes and no only when a page says so"}, "seen": {"type": "string", "description": "what the page says, short; empty for 'not confirmed'"}}}}
    if look is not True:       # (official is what somebody read on the page itself)
        base["properties"]["date_status"]["enum"] = ["fixed", "rule", "open"]
        base["properties"].pop("official_url")
    base["required"] = [k for k in base["required"] if k in base["properties"] and (look or k != "sources")] + ["window", "by", "hours", "stops", "getting_there", "cost_note", "but", *(["needs"] if needs else [])]
    return json.dumps({"type": "object", "required": ["status", "note", "ideas"], "properties": {
        "status": {"type": "string", "enum": ["ok", "none", "error"], "description": "none = nothing that fits was found"},
        "note": {"type": "string", "description": "what is uncertain, or why there are fewer ideas than asked for"},
        "ideas": {"type": "array", "maxItems": how_many(p), "items": base}}})


def window_line(n: int, w: dict, who: Person) -> str:
    leave = number(w.get("leave_days"))
    go, back = w.get("fly_out") or w["start"], w.get("fly_back") or w["end"]
    nights = (dt.date.fromisoformat(back) - dt.date.fromisoformat(go)).days
    evening = go < w["start"]
    return (f"WINDOW {n}: leave {nice(go)}" + (f" after work ({who.after_work})" if evening and who.after_work else " in the evening" if evening else "") + f", back {nice(back)}, "
            + (f"{nights} night" + "s" * (nights != 1) if nights else "no night away") + f"; the free days are {nice(w['start'])} to {nice(w['end'])}"
            + (f"; takes {leave:g} day" + "s" * (leave != 1) + " off" if leave else ""))


def prompt(p: dict, who: Person, look: bool = True, more: str = "") -> str:
    """p: the params of the job. look: True with the browser, "search" with Claude's own web search, False: only what Claude knows. more: what else this is about (a cheap flight)."""
    from runner import OFFLINE, RULES, SAFE, SEARCHING
    t, by, n = p.get("type") or {}, ways(p), how_many(p)
    reach = t.get("reach") if isinstance(t.get("reach"), dict) else {}
    lo, hi, hours = number(t.get("nights_min")), number(t.get("nights_max")), number(reach.get("max_hours"))
    length = f"{lo:g} to {hi:g} nights" if lo is not None and hi is not None and lo != hi else "no night away" if hi == 0 else f"{hi:g} night" + "s" * (hi != 1) if hi is not None else ""
    names = lambda k, most: "; ".join(str(x)[:120] for x in p.get(k) or [])[:most] or "none"
    lands = "; ".join(str(x)[:60] for x in p.get("countries") or [])[:1500]
    home = who.city.split(",")[0].strip() or "their home"
    f, s = wishes(p)
    like = (["When they fly: " + " ".join(choices.flight_wishes(f))] if f and "plane" in by and choices.flight_wishes(f) else []) + (["Where they stay: " + " ".join(choices.stay_wishes(s, who.money))] if s else [])
    like += [f"{choices.people(f['adults'], f['children'])} travel together."] if f and f["adults"] + f["children"] > 1 else []
    rows = "\n".join(window_line(k, w, who) for k, w in enumerate(windows(p)))
    way = {"plane": f"plane from {' or '.join(who.airports) or f'the airports near {home}'} (fly_into: the airports served nonstop or with one stop)",
           "train": f"train from {home} (getting_there: which trains or buses, where to change, how long, how often they run on these days)", "car": f"car from {home} (getting_there: the way, the drive in hours, parking there)"}
    return f"""{"Use only the browser tools. " + RULES + SAFE + " Submit no forms other than search boxes. Search engines may block repeated searches; then use another one or the local sites directly, and keep the number of searches modest." if look is True else SEARCHING if look else OFFLINE}

{who.who(this_time=p.get("this_time"))}{who.money_rules()}{str(p.get("taste") or "")[:4000] or who.learned_text()}
Places they have been to (suggest one of these only when something special is on there on exactly these days): {names("visited", 6000)}.
{f"Countries they have been to: {lands}. " if lands else ""}Ideas they have already (nothing like these again): {names("existing", 6000)}.

THE TRIP: {str(t.get("name") or "a trip")[:60]}{f", {length}" if length else ""}, from {home}. {f"At most about {hours:g} hours one way. " if hours else ""}It is {WHERE.get(reach.get("where"), WHERE["any"])}{f" ({who.country})" if who.country and reach.get("where") in ("home_country", "abroad") else ""}.
How to get there: {"; or by ".join(way[w] for w in by)}.
{chr(10).join(like) + " If one of these can't be met or confirmed for a place, say so in cost_note or getting_there, don't guess." + chr(10) if like else ""}{f"Where they'd like to go, in their words: “{str(p['where'])[:120]}”. Stay with that." if str(p.get("where") or "").strip() else "Where is open: surprise them within these limits."}
{rows}
{more}
Give {"one idea" if n == 1 else f"up to {n} ideas, each for another place"}, only for the windows above, each with the number of its window; the same window may be used more than once. The trip has to be worth it for its length: for one or two nights somewhere close and easy, with little time on the way;
for a longer trip one place or two that go well together. Best is something that is only on during these days (a local festival, a season, a market, a concert or a game, a tradition visitors rarely know) and suits what they say about themselves.
If nothing is on, pick a place that fits them and say plainly that there is no special event. {"Research in the local language of each place, on the pages of the city, the region and the organisers; no travel blogs, no top 10 lists." if look else "Only name an event you are sure about, and say that its date has to be checked."}
Never invent dates: if the date for that year isn't published, write "usually held ..." with the last known one; work out "first Friday of July" or a lunar date only when you say how.

For each idea fill: window, by, hours, stops, title, place, country_iso (ISO 3166, three letters), fly_into (IATA codes, comma separated; empty when it isn't by plane), getting_there, cost_note (in {who.currency}), event_name (local name and English), event_dates, event_from and event_to (YYYY-MM-DD, also when you worked them out),
date_status ({"official only when the organiser's or the city's own page gives the date for that year; " if look is True else ""}fixed = the same calendar day every year; rule = worked out; open = not announced), {"official_url (that page), " if look is True else ""}look_again (when the date will be announced, if that is known), event_url, event_lang, event_summary (2-3 sentences), neighborhood (where to stay),
food, drinks (what this place is known for, as far as it suits them), why (one sentence why it fits them, naming their choice or their words it comes from; when nothing is known about them, why it is worth it), but (one sentence on what might not fit them, empty when there is nothing){", needs (one entry for each of their musts)" if who.needs else ""}{", sources (pages you really read)" if look is True else ", sources (what your searches found and you used)" if look else ""}. In note, say anything uncertain."""


def tidy(res: dict, p: dict, look: bool = True, home: str = "", needs: list = ()) -> dict:
    """Only ideas that are what was asked for, with the days of their window. What Claude says about dates counts only as far as it can know them.
    home: their own country (three letters). needs: their musts; an idea that can't meet one stays out, and what no page confirmed is said."""
    from runner import drop_other_year, log
    wins, by, reach = windows(p), ways(p), (p.get("type") or {}).get("reach")
    reach = reach if isinstance(reach, dict) else {}
    f, hours, out = wishes(p)[0], number(reach.get("max_hours")), []
    for i in (res.get("ideas") or [])[:how_many(p)]:
        if not isinstance(i, dict):
            continue
        k, land, takes = i.get("window"), iso3(i.get("country_iso")), number(i.get("hours"))
        no = "no such window" if not isinstance(k, int) or isinstance(k, bool) or not 0 <= k < len(wins) else "another way of traveling" if i.get("by") not in by else \
            "no name" if not str(i.get("title") or "").strip() or not str(i.get("place") or "").strip() else \
            "too far" if hours and takes and takes > hours * LONGER else \
            "abroad" if reach.get("where") == "home_country" and home and land and land != home else "not abroad" if reach.get("where") == "abroad" and home and land == home else \
            "a must it can't meet" if any(m.get("met") == "no" and m.get("need") in needs for m in i.get("needs") or [] if isinstance(m, dict)) else ""
        if no:
            log("ideas: left out,", str(i.get("title"))[:80], "|", no)
            continue
        w = wins[k]
        i |= {"country_iso": land, "window_start": w["start"], "window_end": w["end"], "fly_out": w.get("fly_out") or w["start"], "fly_back": w.get("fly_back") or w["end"],
              "fly_into": ",".join(dict.fromkeys(re.findall(r"\b[A-Z]{3}\b", str(i.get("fly_into") or "").upper()))) if i["by"] == "plane" else ""}
        if f and i["by"] == "plane":       # (kept, with what's wrong: the nearest ones are worth knowing)
            i |= {k: v for k, v in choices.judge_flight({"stops": i.get("stops"), "hours": takes, "cabin": f["cabin"]}, f | {"layover_min": None, "layover_max": None, "overnight": "yes", "bags": None, "avoid": [], "like": []}).items() if k in ("stops", "fits", "why_not", "unconfirmed")}
        sure = {m.get("need") for m in i.pop("needs", None) or [] if isinstance(m, dict) and m.get("met") == "yes" and str(m.get("seen") or "").strip() and look is True}
        open_ = [n for n in needs if n not in sure]
        i["but"] = " ".join(x for x in (str(i.get("but") or "").strip()[:300], f"Not confirmed: {'; '.join(open_)}." if open_ else "") if x)
        i["sources"] = [s for s in i.get("sources") or [] if isinstance(s, dict) and str(s.get("url") or "").startswith("https://")] if look else []
        if look is not True or i.get("date_status") == "official" and not str(i.get("official_url") or "").startswith("https://"):
            i["official_url"] = ""
            i["date_status"] = i.get("date_status") if i.get("date_status") in ("fixed", "rule", "open") else "rule" if i.get("event_from") else "open"
        drop_other_year(i, w["start"])
        i["date_note"] = i.pop("what", "")
        out.append(i)
    note = str(res.get("note") or "")
    if out and look is not True:
        note = (("These come from a web search, nobody opened the pages: check dates and prices yourself. " if look else "There is no browser for research, so nobody looked these up: check dates and prices yourself. ") + note).strip()
    return res | {"ideas": out, "note": note}


def known_taste(st: dict) -> str:
    """What they loved, what wasn't for them, and the ideas they skipped, from the state of the travel app. (For a job the app says it itself: `taste`.)"""
    from runner import liked
    mark = lambda v: [{"name": m["item"], "kind": m.get("kind"), "city": m.get("city")} for m in st.get("marks") or [] if m.get("list") == "place" and m.get("value") == v][-40:]
    skipped = "; ".join(f"{i['title'][:90]} ({i['place'][:40]})" for i in st["ideas"] if i["status"] == "skip")[:3000]
    return liked({"loved": mark("loved"), "not_again": mark("no")}) + (f"Ideas they skipped, so nothing much like these: {skipped}.\n" if skipped else "")
