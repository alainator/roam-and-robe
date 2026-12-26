"""What they had, where they ate and what they saw, found in their own photos: suggestions first, theirs once they said yes.
A find is kept by its key, so looking through the same photos again asks nothing twice. The pictures are small copies in data/pics; the photos stay where they are."""
from __future__ import annotations

import json
import re

import trips as tp

KINDS = ("dish", "drink", "eat", "see")
MOST_SHOTS = 6
KEY = re.compile(r"[^\x00-\x1f]{1,200}")
PIC = re.compile(r"[0-9a-f]{16,32}\.(?:jpg|png|webp)")


def tables(c) -> None:
    c.execute("""CREATE TABLE IF NOT EXISTS finds (id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, name TEXT NOT NULL,
        note TEXT NOT NULL DEFAULT '', country_iso TEXT NOT NULL DEFAULT '', city TEXT NOT NULL DEFAULT '', first TEXT NOT NULL DEFAULT '', last TEXT NOT NULL DEFAULT '',
        times INTEGER NOT NULL DEFAULT 1, pic TEXT NOT NULL DEFAULT '', choices TEXT NOT NULL DEFAULT '[]', state TEXT NOT NULL DEFAULT 'new', answered TEXT NOT NULL DEFAULT '', src TEXT NOT NULL DEFAULT 'photos')""")
    if "src" not in {r[1] for r in c.execute("PRAGMA table_info(finds)")}:
        c.execute("ALTER TABLE finds ADD COLUMN src TEXT NOT NULL DEFAULT 'photos'")     # "immich": brought by the look at a trip's photos
    if "shots" not in {r[1] for r in c.execute("PRAGMA table_info(finds)")}:
        c.execute("ALTER TABLE finds ADD COLUMN shots TEXT NOT NULL DEFAULT '[]'")      # the photos of it, large: [{"pic", "day", "place"}]
    if "maybe" not in {r[1] for r in c.execute("PRAGMA table_info(finds)")}:
        c.execute("ALTER TABLE finds ADD COLUMN maybe TEXT NOT NULL DEFAULT '[]'")      # what else it could be, to jog their memory: [{"name", "what", "pic", "by"}]
    c.execute("CREATE INDEX IF NOT EXISTS finds_state ON finds (state, country_iso)")


def words(v, most: int) -> str:
    return " ".join(str(v or "").split())[:most]


def clean(f: dict) -> dict:
    """A find as a program brings it. What isn't right is refused with a reason."""
    key, kind, name = str(f.get("key") or ""), f.get("kind"), words(f.get("name"), 120)
    if not KEY.fullmatch(key) or kind not in KINDS:
        raise ValueError("A find needs a key and a kind.")
    first, last = (str(f.get(k) or "")[:10] for k in ("first", "last"))
    if any(d and not tp.is_day(d) for d in (first, last)):
        raise ValueError("A find's days are written 2026-12-25.")
    iso, pic = str(f.get("country_iso") or "").upper(), str(f.get("pic") or "")
    choices = [words(x, 120) for x in f.get("choices") or [] if words(x, 120)][:5]
    if not name and not choices and kind in ("dish", "drink", "see"):
        raise ValueError("A find needs a name.")
    return {"key": key, "kind": kind, "name": name, "note": words(f.get("note"), 200), "country_iso": iso if re.fullmatch("[A-Z]{3}", iso) else "", "city": words(f.get("city"), 80),
            "first": first, "last": last or first, "times": max(1, min(int(f.get("times") or 1), 9999)), "pic": pic if PIC.fullmatch(pic) else "", "choices": json.dumps(choices, ensure_ascii=False),
            "shots": json.dumps(shots(f.get("shots")), ensure_ascii=False), "maybe": json.dumps(maybe(f.get("maybe")), ensure_ascii=False)}


def maybe(l) -> list[dict]:
    """What a dish could be: its name, what that is in a sentence, and a picture of it from Wikimedia with who took it. Each name once."""
    seen: dict = {}
    for x in l if isinstance(l, list) else []:
        name = words(x.get("name"), 120) if isinstance(x, dict) else ""
        if name and tp.plain(name) not in seen:
            pic = str(x.get("pic") or "")
            seen[tp.plain(name)] = {"name": name, "what": words(x.get("what"), 200), "pic": pic if PIC.fullmatch(pic) else "", "by": words(x.get("by"), 120)}
    return list(seen.values())[:6]


def shots(l) -> list[dict]:
    return [{"pic": x["pic"], "day": x["day"] if tp.is_day(x.get("day")) else "", "place": words(x.get("place"), 120)} for x in l or [] if isinstance(x, dict) and PIC.fullmatch(str(x.get("pic") or ""))][:MOST_SHOTS]


def more(c, i: int) -> dict | None:
    """One of them with all its photos, for the large view. Those of the same thing on other days come along."""
    r = c.execute("SELECT * FROM finds WHERE id=?", (i,)).fetchone()
    if not r:
        return None
    same = next((x["ids"] for k in ("taste", "places") for x in facts(c)[k] if i in x["ids"]), [i])
    l = [x | {"pic": f"/pic/{x['pic']}"} for j in same for x in json.loads(c.execute("SELECT shots FROM finds WHERE id=?", (j,)).fetchone()[0])]
    own = json.loads(r["shots"])[:1]        # the photo they tapped is the first one, whatever day it's from; then the newest
    return out(r) | {"shots": sorted(l, key=lambda x: (bool(own) and x["pic"] == f"/pic/{own[0]['pic']}", x["day"]), reverse=True)[:MOST_SHOTS * 2]}


def add(c, rows: list[dict], src: str = "photos") -> int:
    """New finds; one that's known gets its newer days, but keeps what they said and the name they gave it. How many are new."""
    n = 0
    for f in map(clean, rows):
        f["src"] = src
        old = c.execute("SELECT shots FROM finds WHERE key=?", (f["key"],)).fetchone()
        if old:
            have = json.loads(old[0])
            c.execute("UPDATE finds SET shots=? WHERE key=?", (json.dumps([*[x for x in json.loads(f["shots"]) if x["day"] not in {h["day"] for h in have}], *have][:MOST_SHOTS], ensure_ascii=False), f["key"]))
            c.execute("UPDATE finds SET last=max(last, ?), first=CASE WHEN first='' THEN ? ELSE min(first, ?) END, times=max(times, ?) WHERE key=?", (f["last"], f["first"], f["first"] or "9999", f["times"], f["key"]))
        else:
            c.execute(f"INSERT INTO finds ({', '.join(f)}) VALUES ({', '.join('?' * len(f))})", list(f.values()))
            n += 1
    return n


def out(r) -> dict:
    d = {k: r[k] for k in ("id", "src", "kind", "name", "note", "country_iso", "city", "first", "last", "times")}
    return d | {"pic": f"/pic/{r['pic']}" if r["pic"] else None}


def waiting(c) -> list[dict]:
    """What they haven't answered: the countries with most of it last visited first, dishes before places."""
    return [out(r) | {"choices": json.loads(r["choices"]), "maybe": [x | {"pic": f"/pic/{x['pic']}" if x["pic"] else ""} for x in json.loads(r["maybe"])]} for r in c.execute("SELECT * FROM finds WHERE state='new' ORDER BY src='immich' DESC, country_iso='', last DESC, id")]


def answer(c, rows, now: str, lands) -> int:
    """[{"id", "yes": true | false | null (take it back), "name"?, "city"?, "country_iso"?}]; "keep": only what it says is changed, not the answer. "" as the country: not known. How many wait now."""
    if not isinstance(rows, list) or not rows or len(rows) > 1000:
        raise ValueError("Nothing to save.")
    for a in rows:
        r = c.execute("SELECT * FROM finds WHERE id=?", (a.get("id") if isinstance(a, dict) else None,)).fetchone()
        if not r:
            continue
        name, iso = words(a["name"], 120) if a.get("name") else r["name"], str(r["country_iso"] if a.get("country_iso") is None else a["country_iso"]).upper()
        city = r["city"] if a.get("city") is None else words(a["city"], 80)
        if iso and iso not in lands:
            raise ValueError("Which country?")
        if a.get("yes") is True and not name:
            raise ValueError("What was it called?")
        state = r["state"] if a.get("keep") is True else {True: "yes", False: "no"}.get(a.get("yes"), "new")
        if state == "yes" and not name:
            raise ValueError("What was it called?")
        if name != r["name"] and (what := next((x["what"] for x in json.loads(r["maybe"]) if x["name"] == name), "")):       # one of the suggestions: what it is comes with it
            c.execute("UPDATE finds SET note=? WHERE id=?", (what, r["id"]))
        c.execute("UPDATE finds SET state=?, name=?, city=?, country_iso=?, answered=? WHERE id=?", (state, name, city, iso, (r["answered"] if a.get("keep") is True else now) if state != "new" else "", r["id"]))
    return c.execute("SELECT count(*) FROM finds WHERE state='new'").fetchone()[0]


def facts(c) -> dict:
    """For the whole app: how many wait, what they had, where they ate and what they saw."""
    yes = [out(r) for r in c.execute("SELECT * FROM finds WHERE state='yes' ORDER BY last DESC, name")]
    seen: dict = {}
    for x in yes:       # the same place on another day, the same dish in another country: a place is one place, a dish is one per country
        k = (x["kind"] in ("dish", "drink"), tp.plain(x["name"]), x["country_iso"], "" if x["kind"] in ("dish", "drink") else tp.plain(x["city"]))
        if k in seen:
            a = seen[k]
            a["ids"].append(x["id"])
            a["times"], a["first"], a["pic"] = a["times"] + x["times"], min(a["first"] or x["first"], x["first"] or a["first"]), a["pic"] or x["pic"]
        else:
            seen[k] = x | {"ids": [x["id"]]}
    l = list(seen.values())
    return {"open": c.execute("SELECT count(*) FROM finds WHERE state='new'").fetchone()[0], "fresh": c.execute("SELECT count(*) FROM finds WHERE state='new' AND src='immich'").fetchone()[0], "taste": [x for x in l if x["kind"] in ("dish", "drink")], "places": [x for x in l if x["kind"] in ("eat", "see")]}


def before(found: dict, name: str, iso: str = "") -> str:
    """The year they last had this dish, "" when they never did: by its name, in any country (a ramen in Lyon was a ramen)."""
    k = tp.plain(re.sub(r"\s*\(.*?\)", "", str(name or "")))
    hit = [x for x in found["taste"] if k and tp.plain(re.sub(r"\s*\(.*?\)", "", x["name"])) == k]
    return max((x["last"][:4] for x in hit), default="")


def for_prompt(found: dict, iso: str) -> dict:
    """What a new guide for this country should know: names only."""
    here = [x for x in found["taste"] if x["country_iso"] == iso]
    return {"had": [x["name"] for x in here][:60], "been": [f"{x['name']} ({x['city']})" if x["city"] else x["name"] for x in found["places"] if x["country_iso"] == iso][:60]}
