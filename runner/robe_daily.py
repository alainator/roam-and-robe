#!/usr/bin/env python3
"""What the wardrobe gets every day and every week.

  robe_daily.py hourly    (every hour) tells the wardrobe whether they're on a trip, and when it's 7 in the morning where they are (MORNING_HOUR): the morning
  robe_daily.py morning   Claude picks + explains 3 sets of 3 from the app's safe pool, stores them, sends the push (at once). Without Claude: the app's own picks
  robe_daily.py ideas     ask Claude for a few new outfit ideas from the closet + style library (weekly;
                              when that didn't work, the next morning tries again)
  ... --dry                   print instead of pushing/posting

What it says about the person comes from the wardrobe's settings (person.py). Ideas land on the Outfits tab as "New ideas" (Keep/Skip). Style files are guidance only; the user's try-on decides.
robe-memory.json next to this file: the day of the last morning, when they last heard that the ideas wait for them, and whether the last ideas didn't work.
"""
import datetime as dt
import json
import pathlib
import re
import sys
import zoneinfo

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from runner import ENV, HERE as CODE, STATE, ROBE_URL, answer_of, ask_claude, call, claude_ready, cut, installed, load, log, note, notify, outfit_pieces, patiently, person, why  # noqa: E402

STYLE = pathlib.Path(ENV("STYLE_DIR") or CODE.parent / "robe/style")
MORNING = int(ENV("MORNING_HOUR", "7"))
NOTED = STATE / "robe-memory.json"
MAX_PENDING = 50  # stop adding ideas while this many are still waiting for Keep/Skip
PER_RUN = 4
DRY = "--dry" in sys.argv


def app(path: str, body: dict | None = None) -> dict:
    return call("wardrobe", path, body)


def push(title: str, msg: str, tag: str = "shirt", tab: str = "today", picture: bytes | None = None) -> bool:
    if DRY:
        print(title, msg, f"(with a picture, {len(picture) // 1000} KB)" if picture else "(no picture)", sep="\n")
        return True
    return notify(title, msg, tag, f"{ROBE_URL}#{tab}", *([picture] if picture else []))


PICK = {"type": "object", "properties": {
    "candidate": {"type": "integer"}, "name": {"type": "string"},
    "influence": {"type": "string"}, "hybrid": {"type": "boolean"},
    "line": {"type": "string"}, "why": {"type": "string"}, "wear": {"type": "array", "items": {"type": "string"}},
    "pieces": {"type": "array", "items": {"type": "object", "properties": {"id": {"type": "integer"}, "why": {"type": "string"}}, "required": ["id", "why"]}},
    "layers": {"type": "array", "items": {"type": "string"}}, "colors": {"type": "string"}, "tip": {"type": "string"}},
    "required": ["candidate", "name", "influence", "hybrid", "why", "wear", "layers", "colors", "tip"]}
TEXTS = {"name": "", "influence": "", "hybrid": False, "line": "", "why": "", "wear": [], "layers": [], "colors": "", "tip": ""}   # what a pick says, and what it says when nobody wrote it
PICKS_SCHEMA = {"type": "object", "properties": {"sets": {"type": "array", "items": {"type": "array", "items": PICK}}}, "required": ["sets"]}


def packs(who) -> list:
    """The style packs they picked."""
    return who.style_packs(sorted(STYLE.glob("packs/*.md")))


def pack_digest(who) -> str:
    out = []
    for f in packs(who):
        t = f.read_text()
        title = t.splitlines()[0].lstrip("# ").strip()
        g = t.split("## Guidance", 1)[-1].split("\n## ", 1)[0] if "## Guidance" in t else t[:600]
        out.append(f"--- {f.stem}: {title} ---{g[:700]}")
    return "\n".join(out)


def by_the_hour(wx: dict, who) -> str:
    """8 AM 36°, noon 47°, 8 PM 44°"""
    hours = [f"{who.hour(int(h))} {who.temp(t)}°" for h, t in wx.get("hours") or [] if t is not None]
    return f" By the hour: {', '.join(hours)}." if hours else ""


def explain(cands: list, wx: dict, feel: dict | None = None, away: dict | None = None) -> list:
    """Three sets of three from the safe pool, written up. What they saw last night (shown) stays set 1, in that order."""
    ctx, who = app("/api/packing-context"), person("wardrobe")
    lines = {int(l.split("#", 1)[1].split(" ", 1)[0]): l for l in ctx["owned"]}

    def looks(c):   # the outfit a candidate follows, by a stylist or one they saved (the app shows its picture next to the outfit)
        k = c.get("look")
        return "" if not k else f"\n     LOOK: {k['trick']}" + ("; worn there: " + ", ".join(f"#{i} {t}" for i, t in k["worn"]) if k["worn"] else "")
    pool = "\n".join(f"[{n}] " + ("(SHOWN) " if c.get("shown") else "") + ("(EXPERIMENTAL colors) " if c.get("bold") else "") + " | ".join(lines.get(i, f"#{i}") for i in c["item_ids"]) + looks(c)
                     for n, c in enumerate(cands))
    d0, shown, more = wx["days"][0], [n for n, c in enumerate(cands) if c.get("shown")][:3], sum(bool(c.get("shown")) for c in cands) > 3
    more = [f"From what they said about earlier days: {feel['text']}"] if (feel or {}).get("text") else []
    more += [f"They're on a trip: {away.get('name')}, day {away.get('day')}. The candidates are what they have in the suitcase there."] if (away or {}).get("name") and not away.get("all") else []
    more += [f"They don't want these together: {'; '.join(ctx['not_together'])}."] if ctx.get("not_together") else []
    place = wx.get("place") or who.city.split(",")[0]
    rules = ctx.get("rules") or who.rules
    prompt = f"""You are a patient personal stylist teaching one person how to dress themselves, using only their own closet.
{who.who("THIS PERSON")}Today{f" in {place}" if place else ""}: low {who.degrees(d0['low_f'])}, high {who.degrees(d0['high_f'])}, rain {d0.get('rain_pct') or 0}%, gusts {gusts(d0.get('gust_mph') or 0, who)},
now {who.degrees(wx.get('now_f') or d0['low_f'])}.{by_the_hour(wx, who)} {who.clothes()}{"".join(chr(10) + x for x in more)}

CANDIDATE OUTFITS (already checked for today's weather, clean pieces and their own rules; choose ONLY from these by number)
{pool}

{f"THEIR OWN RULES (in their words){chr(10)}{rules}{chr(10)}{chr(10)}" if rules else ""}STYLE LIBRARY (one entry per tradition or place; use these to name influences)
{pack_digest(who)}

Candidates with a LOOK line follow a real outfit, by a stylist or one they saved themselves; the app shows its picture next to yours. Build "wear" and "tip" for
those on what that line says (which hem or collar shows, what is open, tucked or rolled), as far as it suits these pieces. When there are
enough, give each set one or two of them; don't mention "LOOK" or "candidate" in your text.

COLORS: outfits have to go together in color; quiet colors with one accent are the safe way, unless their own rules say otherwise. Candidates marked
(EXPERIMENTAL colors) are bolder mixes: use at most one per set, only as the 3rd outfit, and say plainly in "colors" that
it's an experiment to try on, not a sure thing.

Choose 3 sets of 3 outfits (9 different candidates; set 1 is the best). Within a set use different bottoms or dresses and, when you can,
different influences. At most 2 shorts outfits per set.{" They saw the candidates marked (SHOWN) last night: " + ("the first three of them are set 1, in this order, the others come first in set 2." if more else "these are the first of set 1, in this order.") if shown else ""}
For each outfit write, in plain short sentences for a beginner, addressing them as 'you', without dashes as pauses:
- name: short and plain, e.g. "Navy sweater over white, gray trousers"
- influence: which tradition(s) from the library it draws on, by the name they have there; hybrid=true if it mixes two or more, and say which part comes from where
- line: the one thing to do today with this outfit, at most 14 words, going by the hours above (e.g. "Take the coat off after ten: the sweater is enough.")
- why: two short sentences: why it suits today's weather and day (temperature swing, rain, wind)
- pieces: for every piece its number and one reason or how it's worn, at most 12 words (e.g. "Collar out, a finger of hem showing")
- wear: 2-4 concrete how-to-wear points (tuck or not, cuff or not, sleeves rolled, top button, how the hem should fall,
  socks showing or not)
- layers: the layering order from skin out, and when to take each layer off or put it on during the day
- colors: why these colors work together (contrast, tonal, earth tones, one accent), in 1-3 sentences
- tip: one lesson they can reuse in other outfits
Style rules are guidance; they try things on and decide. If something goes against one of their own rules, say so
gently as an FYI, never as a must."""
    res = answer_of(ask_claude(prompt, json.dumps(PICKS_SCHEMA), browser=False))
    sets, wrote = [], {}   # the numbers of each set, and what's written about each number
    for st in res.get("sets", [])[:3]:
        sets.append([])
        for x in st:
            n = x.get("candidate")
            if isinstance(n, int) and 0 <= n < len(cands) and n not in wrote:
                wrote[n] = x
                sets[-1].append(n)
    if not wrote:
        raise LookupError("no usable answer")   # (then everything stays as it is)
    if shown:
        sets = [shown + [n for n in (sets or [[]])[0] if n not in shown]] + [[n for n in st if n not in shown] for st in sets[1:]]
    return [[write_up(wrote.get(n), cands[n]) for n in st[:3]] for st in sets if st]


def gusts(mph: float, who) -> str:
    return f"{round(mph * 1.609)} km/h" if who.celsius else f"{round(mph)} mph"


def write_up(x: dict | None, c: dict) -> dict:
    """A pick as the app keeps it: candidate c with what Claude wrote about it. x None: it was left out, so it keeps what the app itself said about it (see explained())."""
    said = x or {"why": c["note"]} | c
    out = {k: said[k] if said.get(k) is not None else v for k, v in TEXTS.items()}
    out["name"], out["line"] = out["name"] or c.get("name") or "", cut(out["line"], 110)
    out["pieces"] = [[p["id"], cut(p["why"], 100)] for p in x.get("pieces") or [] if isinstance(p, dict) and p.get("id") in c["item_ids"] and p.get("why")] if x else c.get("pieces") or []
    return out | {"item_ids": c["item_ids"], "note": c["note"]} | ({"look": c["look"]} if c.get("look") else {}) | ({} if x else {"auto": True})


def with_forecast() -> dict:
    t = app("/api/today")
    if not t["weather"].get("days"):
        raise LookupError(t["weather"].get("error") or "no forecast")
    return t


def state() -> dict:
    """The app's data; {} when it can't be had: the push goes out anyway."""
    try:
        return app("/api/state")
    except Exception as e:
        log("wardrobe morning: no state:", why(e))
        return {}


def picture(t: dict, s: dict) -> bytes | None:
    """The first outfit laid out as one picture. None when a piece has no cut-out yet or when something goes wrong: the push goes without."""
    try:
        pieces = outfit_pieces(t["picks"][0]["item_ids"], s) if t.get("picks") and s.get("flat") else []
        if pieces:
            import pictures
            return pictures.outfit(pieces, s["flat"], 900, "#ebe6db")
    except Exception as e:
        log("wardrobe morning: no picture:", why(e))
    return None


def called(p: dict) -> str:
    """What the page calls an outfit. (`name` is the older, longer one of the picks nobody wrote about.)"""
    return p.get("title") or p["name"]


def scarf(t: dict, s: dict) -> str:
    """"+ Dark green scarf until 10 AM", when the first outfit gets one."""
    x = ((t.get("picks") or [{}])[0].get("scarf")) or {}
    i = next((i for i in s.get("items") or [] if i["id"] == x.get("id")), None)
    return f"+ {i['short']} {x['say']}" if i else ""


def at_work() -> str:
    """What they call a day in work clothes."""
    return cut(person("wardrobe").work.get("label"), 40) or "Work clothes"


def words(t: dict, s: dict) -> tuple[str, str]:
    """Title and text of the push: the day in a few words, the hours, the outfits, and what's worth knowing."""
    h, d, away = t["head"], (t["weather"].get("days") or [{}])[0], s.get("away") or {}
    say = h["words"][:1].lower() + h["words"][1:]
    title = f"{h['title']}: {say}" if h.get("title") and h["title"] != h["words"] else f"{at_work()} today: {say}" if t.get("onsite") else f"Today's outfits: {say}"
    lines = [h.get("line") or (f"{person('wardrobe').range(d['low_f'], d['high_f'])}, {d.get('rain_pct') or 0}% rain." if d.get("low_f") is not None else "")]
    lines += [f"{n}. {called(p)}" for n, p in enumerate(t["picks"], 1)] + [scarf(t, s)] + (t.get("low") or [])
    return title, "\n".join(x for x in lines + ["From your suitcase."] * bool(away.get("items") and not away.get("all")) if x)


def morning() -> bool:
    """The push of the morning. It says what the app shows, and also comes when there's nothing to show. True when it was sent."""
    try:
        try:
            t = patiently(with_forecast)
        except LookupError:
            t = app("/api/today")   # (an onsite day has picks without a forecast too)
        if claude_ready() and not t.get("onsite") and not t.get("plan") and t["weather"].get("days"):
            try:
                explained(state().get("away"), t.get("picks") or [])
            except Exception as e:
                log("wardrobe morning: explain failed, plain picks:", why(e))
            t = patiently(lambda: app("/api/today"))
    except Exception as e:
        log("wardrobe morning: no answer:", why(e))
        return push("No outfit picks this morning", "The app with your clothes doesn't answer, so there's nothing to show yet.", "warning")
    s = state() if t.get("picks") else {}
    if t.get("push"):   # a day with plans ("Office, then dinner out"): one outfit for all of it, the app writes the text
        return push(t["push"]["title"], "\n".join(filter(None, [t["push"]["text"], scarf(t, s)])), "office" if t.get("onsite") else "shirt", picture=picture(t, s))
    d = (t["weather"].get("days") or [None])[0]
    head = f"{person('wardrobe').range(d['low_f'], d['high_f'])}, {d.get('rain_pct') or 0}% rain.\n" if d else ""
    if not t.get("picks"):
        log("wardrobe morning: no picks", t.get("note") or "")
        return push("No outfit picks this morning", head + (t.get("note") or "Nothing clean fits today's weather. Is something in the wash?"))
    if t.get("head"):
        return push(*words(t, s), "office" if t.get("onsite") else "shirt", picture=picture(t, s))
    lines = "\n".join(f"{n}. {p['name']}" + (f" ({p['influence']})" if p.get("influence") and not p.get("auto") else "") for n, p in enumerate(t["picks"], 1))
    if t.get("onsite"):   # (a work day: the app's own picks, no write-up needed)
        return push(f"{at_work()} today", head + lines, "office")
    return push("Today's outfit picks", head + lines + "\nTap for how to wear and layer them.")


def hourly(now: dt.datetime | None = None) -> None:
    """At every hour the wardrobe hears whether they're on a trip, and where. And when it's 7 there, it's morning: once a day, by the clock where they are."""
    if not installed("wardrobe"):
        return
    now, trip = now or dt.datetime.now(dt.timezone.utc), None
    try:
        trip = call("travel", "/api/runner/on-trip") if installed("travel") else {}
        if not DRY:
            app("/api/runner/away", trip if trip.get("trip") else {k: trip[k] for k in ("here",) if trip.get(k)})
            if trip:
                try:
                    app("/api/runner/stops", call("travel", "/api/runner/stops"))
                except Exception as e:      # (one of the two is older than this)
                    log("wardrobe hourly: no places of the days:", type(e).__name__)
    except Exception as e:
        log("wardrobe hourly: going on with what's known:", why(e))
    here = now.astimezone(zone((trip if trip is not None else state().get("away") or {}).get("tz")))
    day = here.date().isoformat()
    if here.hour != MORNING or load(NOTED).get("morning") == day:   # (where the clock is half an hour off, it's half past)
        return
    if morning() and not DRY:
        note(NOTED, morning=day)
    if load(NOTED).get("again"):   # last Sunday's ideas didn't work
        ideas()


def zone(name: str | None) -> dt.tzinfo | None:
    """The time zone "Europe/Lisbon"; without one it's the one at home, else the one of this machine."""
    try:
        return zoneinfo.ZoneInfo(name) if name else person("wardrobe").tz
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return person("wardrobe").tz


def explained(away: dict | None = None, picks: list = ()) -> None:
    """Has Claude choose and explain today's picks, and stores them. Nothing to choose from: no need to ask. picks: what the app shows until then, with its
    own short text. One of these that Claude leaves out keeps it, word for word."""
    c = patiently(lambda: app("/api/picks/candidates"))
    if not c["candidates"]:
        return log("wardrobe morning: no candidates")
    own = {tuple(p["item_ids"]): {k: p[k] for k in (*TEXTS, "pieces") if p.get(k)} | {"name": called(p)} for p in picks}
    sets = explain([x | own.get(tuple(x["item_ids"]), {}) for x in c["candidates"]], c["weather"], c.get("feel"), away)
    if DRY:
        return print(json.dumps(sets, indent=1, ensure_ascii=False))
    stored = app("/api/picks/today", {"sets": sets}).get("stored") or []
    log("wardrobe morning: explained", sum(map(len, sets)), "picks, stored", sum(map(len, stored)))


SCHEMA = {"type": "object", "properties": {"outfits": {"type": "array", "items": {"type": "object", "properties": {
    "name": {"type": "string"}, "occasion": {"type": "string"}, "pack": {"type": "string"},
    "min_temp_c": {"type": ["number", "null"]}, "max_temp_c": {"type": ["number", "null"]},
    "item_ids": {"type": "array", "items": {"type": "integer"}}, "notes": {"type": "string"}},
    "required": ["name", "occasion", "pack", "item_ids", "notes"]}}}, "required": ["outfits"]}


def ideas():
    """A few new ideas a week. When it didn't work, the next morning tries again. Without Claude there are none, and nothing is wrong."""
    if not installed("wardrobe") or not claude_ready():
        return
    if not DRY:
        note(NOTED, again=dt.date.today().isoformat())   # (until it worked, also when it's stopped half way)
    try:
        add_ideas()
        if not DRY:
            note(NOTED, again="")
    except Exception as e:
        log("wardrobe ideas: didn't work:", why(e))


def add_ideas() -> None:
    s = patiently(lambda: app("/api/state"))
    pending = [o for o in s["outfits"] if o.get("idea") == 1]
    if len(pending) >= MAX_PENDING:
        log(f"wardrobe ideas: {len(pending)} ideas still pending, skipping this week")
        text = s.get("ideas_paused") or f"{len(pending)} outfit ideas are waiting for you. New ones come when fewer than {MAX_PENDING} are left."
        if load(NOTED).get("waiting", "") <= (dt.date.today() - dt.timedelta(days=14)).isoformat() and push("Outfit ideas are waiting", text, tab="outfits") and not DRY:
            note(NOTED, waiting=dt.date.today().isoformat())   # (said every two weeks at most)
        return
    own = {i["id"]: i for i in s["items"] if i["status"] == "owned" and not i.get("keep_out") and i.get("work") != 2}   # (2: only for work days; 1: for work too)
    if len(own) < 6:
        return log("wardrobe ideas: the closet is still too small")
    ctx, who = app("/api/packing-context"), person("wardrobe")
    rules = ctx.get("rules") or who.rules
    pieces = [l for l in ctx["owned"] if int(l.split("#", 1)[1].split(" ", 1)[0]) in own]
    files = packs(who)
    wk = dt.date.today().isocalendar()[1]
    chosen = list(dict.fromkeys([files[(wk * 2) % len(files)], files[(wk * 2 + 1) % len(files)]])) if files else []
    existing = [f"- {o['name']} ({o['occasion']}): {sorted(x['item_id'] for x in o['items'])}" for o in s["outfits"]]
    tst = s.get("taste") or {}
    nm = lambda i: (f"#{i} {own[i]['color_name']} {own[i]['name']}" if i in own else f"#{i}")
    worn = [f"- {nm(a)} + {nm(b)}: worn together {n}x" for a, b, n in tst.get("top_worn_pairs", [])] or ["- (nothing logged yet)"]
    kept = [f"- {o['name']}: {sorted(o['item_ids'])}" for o in tst.get("kept", [])][-25:] or ["- (none yet)"]
    skipped = [f"- {o['name']}: {sorted(o['item_ids'])}" for o in tst.get("skipped", [])][-25:] or ["- (none yet)"]
    existing += [f"- (skipped) {o['name']}: {sorted(o['item_ids'])}" for o in tst.get("skipped", [])]
    dry = [i for i in own if own[i].get("no_rain")]
    prompt = f"""You suggest outfit combinations for one person's real closet. Use ONLY the owned pieces listed (by #id).
Style files are guidance, not rules: the person tries outfits on and decides. Still follow their own rules unless you say why.

OWNED PIECES
{chr(10).join(pieces)}

{who.who("THIS PERSON")}{who.clothes()}
{f"THEIR OWN RULES (in their words){chr(10)}{rules}{chr(10)}" if rules else ""}
PRINCIPLES (excerpt)
{principles()}

THIS WEEK'S STYLE PACKS (lean on these)
{chr(10).join(f'--- {p.stem} ---{chr(10)}{p.read_text()[:4500]}' for p in chosen)}

ALREADY SAVED OR SUGGESTED (do not repeat these piece sets; vary bottoms, dresses and layers)
{chr(10).join(existing)}

WHAT THEY ACTUALLY DO ({tst.get('wear_days', 0)} days of outfits logged)
Most-worn pairings:
{chr(10).join(worn)}
Ideas they KEPT (liked):
{chr(10).join(kept)}
Ideas they SKIPPED (not for them; avoid these pairings and what they have in common):
{chr(10).join(skipped)}
{f"Pieces they don't want together: {'; '.join(ctx['not_together'])}. Never put these in one outfit.{chr(10)}" if ctx.get("not_together") else ""}Use this as taste, not as a template: build about two thirds of the outfits around pairings and colors they wear and keep,
in new combinations, and make about one third deliberately different (pieces they rarely wear, a new color pairing, a new
style pack) so the closet keeps getting explored. Never repeat an outfit they skipped.

Give {PER_RUN} NEW outfits. Each: a short plain name; occasion (e.g. "Casual, cool" / "Smart casual, mild" / "Rain"); pack = the pack
slug it follows; min_temp_c/max_temp_c for the weather it suits (null if any); item_ids = every piece (a top, or two in layers, with
exactly one bottom; or one dress or jumpsuit in their place; exactly one pair of shoes; socks, belt or bag optional); notes = 1-2 sentences on why it works and how to wear it. Keep formality within 2 points across pieces.
{f"Not in rain outfits: {', '.join(f'#{i}' for i in dry)}.{chr(10)}" if dry else ""}Colors have to go together: neutrals (black, white, gray, navy) and earth tones (olive,
brown, tan, beige) mix freely; one accent color per outfit is the safe way, unless their own rules or what they keep say otherwise. At most one outfit per batch may be a bolder color experiment; put "Experimental colors" in its notes. Spread them across different weather and occasions of their life."""
    res = answer_of(ask_claude(prompt, json.dumps(SCHEMA), browser=False))
    seen = {frozenset(x["item_id"] for x in o["items"]) for o in s["outfits"]} | {frozenset(o["item_ids"]) for o in tst.get("skipped", [])}
    added = []
    for o in res.get("outfits", [])[:PER_RUN]:   # one that's no good doesn't take the others with it
        try:
            ids = list(dict.fromkeys(o["item_ids"]))
            wrong = bad_mix(ids, own, f"{o['name']} {o['occasion']}", s.get("no_pairs") or []) or ("one they have or skipped" if frozenset(ids) in seen else "")
            if wrong:
                log("wardrobe ideas: dropped", o["name"], ids, wrong)
                continue
            seen.add(frozenset(ids))
            body = {"name": o["name"][:80], "occasion": o["occasion"][:80], "min_temp_c": o.get("min_temp_c"), "max_temp_c": o.get("max_temp_c"),
                    "notes": f"Style: {o['pack']}. {o['notes']}"[:600], "items": [{"item_id": i} for i in ids], "idea": 1}
            print(json.dumps(body)) if DRY else app("/api/outfits", body)
            added.append(o["name"])
        except Exception as e:
            log("wardrobe ideas: not taken", o.get("name"), why(e))
    log("wardrobe ideas: added", len(added), "packs", [p.stem for p in chosen])
    if added:
        push(f"{len(added)} new outfit idea" + "s" * (len(added) > 1), "; ".join(added)[:500] + "\nKeep or skip them in the Lookbook, under To try.", tab="outfits/ideas")


def principles() -> str:
    try:
        return (STYLE / "principles.md").read_text()[:5000]
    except OSError:
        return "Balance wide with narrow, let one piece stand out, repeat a color once."


def is_whole(i: dict) -> bool:
    """A dress or a jumpsuit: it takes the place of a top and a bottom. ("Dress shirt" and "dress pants" aren't.)"""
    return bool(re.fullmatch(r"(dress|dresses|one[- ]?piece|full[- ]?body)", str(i.get("category") or ""), re.I)) or \
        bool(re.search(r"(dress|gown|jumpsuit|playsuit|romper)$", str(i.get("subcategory") or "").strip(), re.I))


def bad_mix(ids: list, own: dict, said: str = "", pairs=()) -> str:
    """Why these pieces are no outfit; "" when they are one. pairs: what they don't want together."""
    if not all(i in own for i in ids):
        return "a piece they don't have, or one that isn't for these outfits"
    if any(set(p) <= set(ids) for p in pairs):
        return "two pieces they don't want together"
    count = lambda cat: sum(own[i]["category"] == cat for i in ids)
    whole = sum(is_whole(own[i]) for i in ids)
    if whole > 1 or whole and count("bottom") or not whole and (not count("top") or count("bottom") != 1) or count("shoes") != 1:
        return "needs a top and one bottom, or one dress, and one pair of shoes"
    f = [own[i]["formality"] or 2 for i in ids]
    if max(f) - min(f) > 2:
        return "dressy and casual mixed"
    return "a piece that isn't for the rain" if "rain" in said.lower() and any(own[i].get("no_rain") for i in ids) else ""


if __name__ == "__main__":
    {"hourly": hourly, "morning": morning, "ideas": ideas}[sys.argv[1]]()
    if sys.argv[1] == "morning" and load(NOTED).get("again"):   # last Sunday's ideas didn't work
        ideas()
