"""What the helper on the host does for this app (runner/helper.py): it looks places up on the map, fetches pictures and the forecast, reads tickets.
Here is what's missing (todo) and where its answers go (did). The server itself never asks the outside. Every function gets the database connection.

What leaves the house with a task: names of cities, countries, events, dishes, places and hotels. Never dates, notes, bookings, people or addresses."""
from __future__ import annotations

import json
import os
import re
import secrets
import time
from pathlib import Path

import finds
import trips as tp

ASK_AGAIN = 60                  # days until something that wasn't found is asked for once more
NAME = re.compile(r"[0-9a-f]{24}\.(?:webp|png|jpg|pdf)")   # the files here have names nobody can guess
TYPES = {"webp": "image/webp", "png": "image/png", "jpg": "image/jpeg", "pdf": "application/pdf"}
KEPT = 30                       # days a deleted ticket can still come back
REST: dict[str, float] = {}     # tasks that can't be done right now -> when to ask for them again


def tables(c) -> None:
    for q in """
        CREATE TABLE IF NOT EXISTS booking_files (id INTEGER PRIMARY KEY AUTOINCREMENT, booking_id INTEGER NOT NULL, name TEXT NOT NULL DEFAULT '',
            kind TEXT NOT NULL DEFAULT '', file TEXT NOT NULL, pic TEXT NOT NULL DEFAULT '', size INTEGER NOT NULL DEFAULT 0,
            added TEXT NOT NULL DEFAULT '', gone TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS places (name TEXT NOT NULL, city TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT 'place', lat REAL, lon REAL,
            cc TEXT NOT NULL DEFAULT '', tz TEXT NOT NULL DEFAULT '', address TEXT NOT NULL DEFAULT '', local_name TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '', hours TEXT NOT NULL DEFAULT '', osm TEXT NOT NULL DEFAULT '', state TEXT NOT NULL DEFAULT 'unknown',
            checked TEXT NOT NULL DEFAULT '', PRIMARY KEY (name, city));
        CREATE TABLE IF NOT EXISTS pics (id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, big TEXT NOT NULL DEFAULT '',
            small TEXT NOT NULL DEFAULT '', w INTEGER, h INTEGER, title TEXT NOT NULL DEFAULT '', author TEXT NOT NULL DEFAULT '', license TEXT NOT NULL DEFAULT '',
            license_url TEXT NOT NULL DEFAULT '', page_url TEXT NOT NULL DEFAULT '', shown INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS closet (id INTEGER PRIMARY KEY, short TEXT NOT NULL DEFAULT '', name TEXT NOT NULL DEFAULT '', color TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT '', pic TEXT NOT NULL DEFAULT '', w INTEGER, h INTEGER, src TEXT NOT NULL DEFAULT '',
            gone TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS marks (trip_id INTEGER NOT NULL, list TEXT NOT NULL, item TEXT NOT NULL, value TEXT NOT NULL, at TEXT NOT NULL DEFAULT '',
            kind TEXT NOT NULL DEFAULT '', local TEXT NOT NULL DEFAULT '', city TEXT NOT NULL DEFAULT '', country_iso TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (trip_id, list, item));
        CREATE INDEX IF NOT EXISTS files_booking ON booking_files (booking_id); CREATE INDEX IF NOT EXISTS pics_key ON pics (key)
    """.split(";"):   # (executescript() would end the transaction this is part of)
        c.execute(q)


# ---- files

def kind_of(d: bytes) -> str:
    """What a file is, by its first bytes, never by its name: webp, png, jpg, pdf or ""."""
    if d[:3] == b"\xff\xd8\xff":
        return "jpg"
    if d[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if d[:4] == b"RIFF" and d[8:12] == b"WEBP":
        return "webp"
    return "pdf" if d[:16].lstrip(b"\xef\xbb\xbf \r\n\t").startswith(b"%PDF-") else ""


def other_picture(d: bytes) -> bool:
    """A picture, but none a browser or the helper is sure to read: HEIC as phones take it, AVIF, GIF, TIFF, BMP."""
    return d[4:8] == b"ftyp" and d[8:12] in (b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"mif1", b"msf1", b"avif", b"avis") or d[:4] in (b"GIF8", b"II*\0", b"MM\0*") or d[:2] == b"BM"


def keep(folder: Path, data: bytes) -> str:
    """Puts a file away under a random name: all of it or nothing."""
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{secrets.token_hex(12)}.{kind_of(data)}"
    aside = folder / f".{name}"
    aside.write_bytes(data)
    aside.replace(folder / name)
    return name


def there_is(folder: Path, name) -> bool:
    return isinstance(name, str) and bool(NAME.fullmatch(name)) and (folder / name).is_file()


# ---- what the pages need of it

def on_the_map(c) -> set[str]:
    """The cities that were found: "Tartu, Estonia"."""
    return {r[0] for r in c.execute("SELECT name FROM places WHERE kind='city' AND state='found'")}


def facts(c) -> dict:
    """Everything the helper brought, once for a whole state."""
    rows = lambda q: [dict(r) for r in c.execute(q)]
    places = rows("SELECT * FROM places")
    out = {"cities": {p["name"]: p for p in places if p["kind"] == "city" and p["state"] == "found"},
           "places": {(p["name"], p["city"]): p for p in places if p["kind"] != "city" and p["state"] == "found"},
           "pics": {r["key"]: r for r in rows("SELECT * FROM pics WHERE shown=1 ORDER BY id")},
           "closet": {r["id"]: r for r in rows("SELECT * FROM closet")}, "marks": rows("SELECT * FROM marks ORDER BY at, item"), "files": {}}
    out["found"] = finds.facts(c)
    out["timeline"] = bool(c.execute("SELECT 1 FROM track LIMIT 1").fetchone())
    for f in rows("SELECT * FROM booking_files WHERE gone='' ORDER BY id"):
        out["files"].setdefault(f["booking_id"], []).append(file_out(f))
    for m in out["marks"]:
        r = out["pics"].get(dish_key(m["item"])) if m["list"] == "taste" else None
        m["pic"] = f"/pic/{r['small']}" if r else None
    return out


def file_out(f: dict) -> dict:
    src = f"/file/{f['file']}"
    return {"id": f["id"], "name": f["name"], "kind": f["kind"], "src": src, "pic": src if f["kind"] == "picture" else f"/file/{f['pic']}" if NAME.fullmatch(f["pic"]) else None,
            "size": f["size"], "added": f["added"]}


def photo_out(r) -> dict | None:
    """A photo with what has to be said about it: who made it, and the license."""
    if not r:
        return None
    return {"id": r["id"], "of": r["key"], "src": f"/pic/{r['big'] or r['small']}", "small": f"/pic/{r['small'] or r['big']}", "w": r["w"], "h": r["h"]} | credit(r)


def credit(r) -> dict:
    return {k: r[k] for k in ("title", "author", "license", "license_url", "page_url")}


def dish_key(name) -> str:
    return "dish:" + " ".join(str(name or "").lower().split())[:120]


# ---- what's missing

def in_land(city: str, names: list[str]) -> list[str]:
    """The full names a place's city can have: "Tartu" on a trip to Helsinki and Tallinn is "Tartu, Finland" or "Tartu, Estonia", one of them is on the map."""
    c = tp.city(city) or (tp.city(names[0]) if names else "")
    known = [n for n in names if tp.plain(tp.city(n)) == tp.plain(c)]
    lands = dict.fromkeys(n.split(",")[-1].strip() for n in names if "," in n)
    return known[:1] or [f"{c}, {land}" for land in lands] or [c]


def at_city(city: str, names: list[str], cities: dict) -> dict | None:
    """Where that city is, as far as it's known."""
    return next((cities[n] for n in in_land(city, names) if n in cities), None)


def land_name(city: str, names: list[str], cities) -> str:
    """The country a city is in: "Tallinn, Estonia" is a stay that says it, "Tartu" is where the map found it. "" when nobody knows. cities: the names that were found."""
    return next((n.split(",")[-1].strip() for n in in_land(city, names) if "," in n and (n in names or n in cities)), "") if city else ""


def dish_city(d: dict, places: list[dict], names: list[str]) -> str:
    """Where a dish is from, on a trip to more than one city: the first city that `where` names, else the city of the guide's place that's named there."""
    where = f" {tp.plain(d.get('where'))} "

    def first_named(rows) -> str:
        """rows: [(name, city)] -> the city whose name comes first in the text."""
        found = [(where.index(f" {tp.plain(name)} "), city) for name, city in rows if tp.plain(name) and city and f" {tp.plain(name)} " in where]
        return min(found)[1] if found else ""

    spots = []
    for p in places:   # "Halės Market (Halės turgus)" is called all of that, and each of the two
        name = str(p.get("name") or "")
        spots += [(x, str(p.get("city") or "")) for x in (name, re.sub(r"\(.*?\)", " ", name), *re.findall(r"\((.*?)\)", name))]
    return first_named([(tp.city(n), tp.city(n)) for n in names]) or first_named(spots)


def place_key(p: dict, first: str) -> tuple[str, str]:
    """Under which name and city a place of the guide is looked up. first: the city when it has none of its own."""
    return str(p.get("name") or "").strip()[:120], str(p.get("city") or first).strip()[:80]


LODGING = set("hotel hotels hotell hotelli aparthotel hostel hostels hostal motel inn suite suites resort lodge ryokan minshuku guesthouse gasthof gasthaus pension pensione posada pousada parador riad "
              "albergo albergue hospedaje backpackers viesnica viesbutis".split())
NO_NAME = LODGING | set("the a el la le by and of at in room rooms stay".split())
BEHIND = re.compile(r"(?i)\s+[-\u2013\u2014|]\s+|[,;:(#]|\s(?=(?:for|under|with|confirm\w*|conf|booked|booking|reserv\w*|ref|\d+ (?:nights?|rooms?|guests?))\b)")   # from here on it's about the booking
CODE = re.compile(r"(?=[A-Z-]*\d)[A-Z\d-]{5,}|\S*\d{5,}\S*")   # "88213377", "HMQ8ZK"; not "1898" or "25hours"
PRIVATE = re.compile(r"(?i)\b(?:my|our|mom|dad|mother|father|parents?|aunt\w*|uncle|cousin|grand(?:ma|pa|mother|father|parents)|sister|brother|niece|nephew|in-laws?|friends?|family|roommate|house|home|flat|couch"
                     r"|apartment|place|airbnb|with)\b|[\u2019']s\b")   # "Sam's place" is nobody's business


def hotel_name(b: dict, hotels: list[dict]) -> str:
    """The name of a booked hotel to look for on the map, "" when it could be somebody's: what's asked for leaves the house, so only a hotel's own name will do.
    That's one of the trip's hotels when the title begins like it, else the title when it says hotel, inn, hostel, without numbers and what stands behind."""
    title, skip = str(b.get("title") or ""), NO_NAME | tp.words(tp.city(b.get("place")))
    name = " ".join(w for w in BEHIND.split(title)[0].split() if not CODE.fullmatch(w))[:80]
    own = lambda text: [w for w in tp.plain(re.sub(r"\(.*?\)", " ", text)).split() if w not in skip]
    mine, same = own(name), {h["name"]: own(h["name"]) for h in hotels}
    like = [n for n, w in same.items() if w and w == mine] or [n for n, w in same.items() if w and mine and w[:len(mine)] == mine[:len(w)]]
    if len(like) == 1:
        return like[0]
    return name if mine and tp.words(name) & LODGING and not PRIVATE.search(title) else ""


def stay_city(t: dict, b: dict) -> str:
    """The city of a hotel booking: the one they typed when it's a city of the trip (it could be a street), else the stay on its first night."""
    stays, d, own = t.get("stays") or [], (b.get("start") or "")[:10], tp.city(b.get("place"))
    s = next((s for s in stays if tp.plain(tp.city(s["place"])) == tp.plain(own)), None) or next((s for s in stays if d and s["check_in"] <= d < s["check_out"]), None) or next(iter(stays), None)
    return tp.city(s["place"]) if s else first_city(t.get("city"))


def main_city(t: dict, names: list[str]) -> str:
    """The city of what has none of its own."""
    return tp.city(names[0]) if names else first_city(t.get("city"))


def map_names(t: dict, names: list[str]) -> list[dict]:
    """What to look up on the map for a trip: the places of its guide, its hotels, and the ones they booked."""
    first = main_city(t, names)
    out = [dict(zip(("name", "city"), place_key(p, first)), of="place") for p in (t.get("brief") or {}).get("places") or [] if str(p.get("name") or "").strip()]
    stays = {s["id"]: tp.city(s["place"]) for s in t.get("stays") or []}
    out += [{"name": h["name"], "city": stays.get(h["stay"], first), "of": "hotel"} for h in t.get("hotels") or [] if h["status"] != "skip"]
    out += [{"name": hotel_name(b, t.get("hotels") or []), "city": stay_city(t, b), "of": "hotel"} for b in t.get("bookings") or [] if b["kind"] == "hotel"]
    return list({(x["name"], x["city"]): x for x in out if len(x["name"]) > 2}.values())


def first_city(place: str) -> str:
    """The city an idea is about: "Cuenca (La Floresta), Ecuador, with side trips to ..." -> "Cuenca"."""
    return re.split(r"\s*[(/;:,+→]|\s[\u2013\u2014-]\s|\s(?:with|via|plus|or|and|then)\s", str(place or "").strip())[0].strip()


def language(lang: str) -> str:
    """"zh-TW" -> "zh", "en/tl" -> "en", "Konkani / Marathi" -> ""."""
    m = re.match(r"([a-z]{2})(?![a-z])", str(lang or "").strip().lower())
    return m[1] if m else ""


def todo(c, trips: list[dict], ideas: list[dict], names_of, country_of, now) -> list[dict]:
    """The helper's list, the most urgent first, worked out from what isn't there: at most 30, a city always before its places.
    trips and ideas as the page gets them; names_of(trip): ["Helsinki, Finland", ...]; country_of(iso) -> name; now: the time at home."""
    today = now.date().isoformat()
    ahead = sorted((t for t in trips if t["away"]["fly_back"] >= today), key=lambda t: t["away"]["fly_out"])
    names = {t["id"]: names_of(t) for t in ahead}
    rows = [dict(r) for r in c.execute("SELECT * FROM places")]
    asked = {(r["name"], r["city"]) for r in rows if r["state"] == "found" or r["checked"] and tp.apart(r["checked"], today) < ASK_AGAIN}
    cities = {r["name"]: r for r in rows if r["kind"] == "city" and r["state"] == "found"}

    tickets = [{"kind": "pdf", "id": r["id"], "file": r["file"]} for r in c.execute("SELECT id, file FROM booking_files WHERE kind='pdf' AND pic='' AND gone='' ORDER BY id")]
    skies, towns, spots, outfits = [], [], [], []
    last = {r["id"]: (json.loads(r["forecast"] or "{}").get("at") or "")[:10] for r in c.execute("SELECT id, forecast FROM trips")}
    for t in ahead:
        a, z, mine = t["away"]["fly_out"], t["away"]["fly_back"], names[t["id"]]
        known = [{"place": n, "lat": cities[n]["lat"], "lon": cities[n]["lon"]} for n in mine if n in cities]
        if known and tp.later(a, -14) <= today and now.hour >= 4 and last.get(t["id"], "") < today:   # the forecast, once a day
            skies.append({"kind": "weather", "trip": t["id"], "places": known, "from": a, "to": z})
        towns += [{"kind": "city", "name": n} for n in mine if (n, "") not in asked]
        for x in map_names(t, mine):
            if (x["name"], x["city"]) in asked:
                continue
            at, ask = at_city(x["city"], mine, cities), next((n for n in in_land(x["city"], mine) if (n, "") not in asked), None)
            if not at and ask:
                towns.append({"kind": "city", "name": ask})   # the city first
                continue
            near = at or next((cities[n] for n in mine if n in cities), None)
            if near:   # wide: its own town isn't on the map, so it's looked for around where they stay
                spots.append({"kind": "place", "name": x["name"], "city": x["city"], "cc": near["cc"], "near": [near["lat"], near["lon"]], "of": x["of"]} | ({} if at else {"wide": True}))
        outfits += [{"kind": "wear", "trip": t["id"], "ids": o["ids"]} for o in t.get("wear") or [] if not o["pic"]]

    out, seen = [], set()
    for x in tickets + skies + towns + spots + outfits + no_picture(c, ahead, ideas, names, country_of, today):
        k = task_key(x)
        if k not in seen and REST.get(k, 0) < time.time():
            out.append(x)
        seen.add(k)
    return out[:30]


def no_picture(c, trips: list[dict], ideas: list[dict], names: dict, country_of, today: str) -> list[dict]:
    """The photos that are missing (trips, liked ideas, then the others that are still ahead), then the dishes."""
    have = {r["key"] for r in c.execute("SELECT key, n, created FROM pics") if r["n"] >= 0 or tp.is_day(r["created"]) and tp.apart(r["created"], today) < ASK_AGAIN}
    by_id, found = {i["id"]: i for i in ideas}, on_the_map(c)
    rest = [i for i in ideas if i["status"] != "skip" and (i["fly_back"] or i["window_end"] or today) >= today]
    photos, dishes = {}, {}
    for t in trips:
        i = by_id.get(t.get("idea_id"))
        if i:
            photos[f"idea:{i['id']}"] = idea_photo(i)
        else:   # made by hand: only its city, the name is their own text
            photos[f"trip:{t['id']}"] = {"event": "", "lang": "", "place": main_city(t, names[t["id"]]), "country": t.get("country_iso")}
        places = (t.get("brief") or {}).get("places") or []
        for d in (t.get("brief") or {}).get("tastes") or []:
            if d.get("name"):
                dishes.setdefault(dish_key(d["name"]), {"name": str(d["name"])[:120], "wiki": str(d.get("wiki") or "")[:200],
                                                        "country": land_name(dish_city(d, places, names[t["id"]]), names[t["id"]], found) or country_of(t.get("country_iso"))})
    for i in sorted(rest, key=lambda i: i["status"] != "liked"):
        photos.setdefault(f"idea:{i['id']}", idea_photo(i))
    return [{"kind": "photo", "key": k} | x | {"country": country_of(x["country"])} for k, x in photos.items() if k not in have and (x["event"] or x["place"])] \
        + [{"kind": "dish", "key": k} | x for k, x in dishes.items() if k not in have]


def idea_photo(i: dict) -> dict:
    return {"event": i["event_name"][:200], "lang": language(i["event_lang"]), "place": first_city(i["place"]), "country": i["country_iso"]}


def task_key(task: dict) -> str:
    """The same task again? (Not the dates and positions in it.)"""
    return json.dumps([task.get(k) for k in ("kind", "id", "trip", "key", "name", "city", "ids")], ensure_ascii=False)


# ---- the helper's answers

def text(v, n: int) -> str:
    return " ".join(str(v if v is not None else "").split())[:n]


def link(v) -> str:
    v = str(v or "")[:500]
    return v if re.match(r"https?://[^\s\"'<>]+$", v) else ""


def did(c, b: dict, pics: Path, files: Path, now) -> None:
    """Puts an answer where it belongs. A task that no longer applies, or an answer nobody can read, is dropped."""
    task, today = b.get("task") if isinstance(b.get("task"), dict) else {}, now.date().isoformat()
    res = b.get("result") if isinstance(b.get("result"), dict) else {}
    kind = task.get("kind")
    if not b.get("ok"):
        again = b.get("again") if tp.number(b.get("again")) else 0
        if again > 0 or kind in ("weather", "wear"):   # not now
            REST[task_key(task)] = time.time() + (min(max(again, 60), 7 * 86400) if again > 0 else 7 * 86400)
            return
        res = {"found": False, "pics": [], "pic": ""}   # it won't work, also not later: as good as "there is none"
    REST.pop(task_key(task), None)
    if kind in ("city", "place"):
        place_in(c, task, res, today)
    elif kind == "pdf":
        name = res.get("pic")
        c.execute("UPDATE booking_files SET pic=? WHERE id=? AND kind='pdf'", (name if there_is(files, name) else "-", task.get("id")))   # "-": it can't be shown as a picture
    elif kind == "weather":
        day = lambda d: isinstance(d, dict) and tp.is_day(d.get("date")) and tp.number(d.get("high_f")) and tp.number(d.get("low_f"))
        row = lambda d: {"date": d["date"][:10]} | {k: d.get(k) for k in ("high_f", "low_f", "rain_chance", "rain_mm")}
        places = [{"place": str(p.get("place") or "")[:80], "forecast": [row(d) for d in p.get("forecast") or [] if day(d)][:40]} for p in res.get("places") or [] if isinstance(p, dict)][:12]
        c.execute("UPDATE trips SET forecast=? WHERE id=?", (json.dumps({"at": now.strftime("%Y-%m-%d %H:%M"), "places": places}), task.get("trip")))
    elif kind == "wear":
        row = c.execute("SELECT wear_pics FROM trips WHERE id=?", (task.get("trip"),)).fetchone()
        if row and there_is(pics, res.get("pic")) and isinstance(task.get("ids"), list):
            c.execute("UPDATE trips SET wear_pics=? WHERE id=?", (json.dumps(json.loads(row[0] or "{}") | {"-".join(map(str, task["ids"])): res["pic"]}), task["trip"]))
    elif kind in ("photo", "dish"):
        photos_in(c, task, res, pics, today)


def place_in(c, task: dict, res: dict, today: str) -> None:
    """Where a city, a place or a hotel is, or that it isn't on the map."""
    lat, lon, kind = res.get("lat"), res.get("lon"), task.get("kind")
    found = res.get("found") is not False and tp.number(lat) and tp.number(lon) and abs(lat) <= 90 and abs(lon) <= 180
    name, city = str(task.get("name") or "")[:120], "" if kind == "city" else str(task.get("city") or "")[:80]
    if not name or c.execute("SELECT 1 FROM places WHERE name=? AND city=? AND state='found'", (name, city)).fetchone():
        return
    tz = str(res.get("tz") or "")
    v = {"name": name, "city": city, "kind": "city" if kind == "city" else "hotel" if task.get("of") == "hotel" else "place", "lat": lat if found else None, "lon": lon if found else None,
         "cc": text(res.get("cc") or task.get("cc"), 2).upper(), "tz": tz if tp.zone(tz) else "", "state": "found" if found else "unknown", "checked": today}
    v |= {k: text(res.get(k), n) for k, n in (("address", 200), ("local_name", 160), ("phone", 40), ("hours", 300), ("osm", 40))}
    c.execute(f"INSERT OR REPLACE INTO places ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", list(v.values()))


def photos_in(c, task: dict, res: dict, pics: Path, today: str) -> None:
    """The photos of a trip or an idea (the first one is shown), or the one of a dish. That there is none is worth knowing too: n is -1 then."""
    kind, key = task["kind"], str(task.get("key") or "")[:140]
    if not re.match(r"(?:idea|trip):\d+$|dish:.", key) or not task.get("replace") and c.execute("SELECT 1 FROM pics WHERE key=? AND n>=0", (key,)).fetchone():
        return   # (replace: somebody looked at them, and these are better)
    got = res.get("pics") if kind == "photo" else [res.get("pic")]
    fine = lambda p: isinstance(p, dict) and there_is(pics, p.get("small")) and (kind == "dish" or there_is(pics, p.get("big")))
    found = [p for p in got if fine(p)][:5] if isinstance(got, list) else []
    if task.get("replace") and not found:
        return
    c.execute("DELETE FROM pics WHERE key=?", (key,))
    for n, p in enumerate(found or [{}], 0 if found else -1):
        v = {"key": key, "n": n, "big": p["big"] if there_is(pics, p.get("big")) else "", "small": p.get("small") or "", "shown": int(n == 0), "created": today}
        v |= {k: int(p[k]) if tp.number(p.get(k)) else None for k in ("w", "h")} | {"title": text(p.get("title"), 200), "author": text(p.get("author"), 160), "license": text(p.get("license"), 60)}
        v |= {k: link(p.get(k)) for k in ("license_url", "page_url")}
        c.execute(f"INSERT INTO pics ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", list(v.values()))


def closet_in(c, b: dict, pics: Path, today: str) -> int:
    """The helper's copy of the clothes they own: what's new or changed, and the numbers of all of them."""
    n = 0
    for p in b.get("pieces") or []:
        if not isinstance(p, dict) or not isinstance(p.get("id"), int):
            continue
        v = {"id": p["id"]} | {k: text(p.get(k), 120) for k in ("short", "name", "color", "category", "kind")}
        v |= {"pic": p["pic"] if there_is(pics, p.get("pic")) else "", "src": str(p.get("src") or "")[:200], "gone": ""} | {k: p[k] if tp.number(p.get(k)) else None for k in ("w", "h")}
        c.execute(f"INSERT OR REPLACE INTO closet ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", list(v.values()))
        n += 1
    if n:   # new pictures of their clothes: an outfit that couldn't be drawn without them is worth another try now
        for k in [k for k in REST if "wear" in str(k)]:
            REST.pop(k, None)
    every = {i for i in b.get("all") or [] if isinstance(i, int)}
    if every:   # (an empty list is a mistake somewhere, not an empty closet)
        for r in c.execute("SELECT id, gone FROM closet").fetchall():
            if (r["id"] in every) == bool(r["gone"]):
                c.execute("UPDATE closet SET gone=? WHERE id=?", ("" if r["id"] in every else today, r["id"]))
    return n


# ---- housekeeping, once an hour

def tidy_up(c, pics: Path, files: Path, copies: Path, today: str) -> None:
    """Tickets are copied to the backups; a deleted one goes for good after 30 days, there too. Pictures nobody shows any more go."""
    copies.mkdir(parents=True, exist_ok=True)
    for r in c.execute("SELECT * FROM booking_files WHERE gone!=''").fetchall():
        if tp.is_day(r["gone"]) and tp.apart(r["gone"], today) >= KEPT:
            for f in (r["file"], r["pic"]):
                if NAME.fullmatch(f or ""):
                    (files / f).unlink(missing_ok=True)
                    (copies / f).unlink(missing_ok=True)
            c.execute("DELETE FROM booking_files WHERE id=?", (r["id"],))
    for kind in ("idea", "trip"):
        c.execute(f"DELETE FROM pics WHERE key LIKE '{kind}:%' AND CAST(substr(key, 6) AS INTEGER) NOT IN (SELECT id FROM {kind}s)")
    closet = {r["id"]: r for r in c.execute("SELECT id FROM closet")}
    for r in c.execute("SELECT id, wear_pics FROM trips WHERE wear_pics!='{}'").fetchall():   # drawn outfits that aren't in the newest list any more
        p = c.execute("SELECT result FROM jobs WHERE trip_id=? AND kind='prep' AND status='done' AND result!='' ORDER BY id DESC LIMIT 1", (r["id"],)).fetchone()
        now = {"-".join(map(str, o["ids"])) for o in tp.wear(json.loads(p[0]) if p else {}, closet, {})}
        c.execute("UPDATE trips SET wear_pics=? WHERE id=?", (json.dumps({k: v for k, v in json.loads(r["wear_pics"]).items() if k in now}), r["id"]))
    used = {f for r in c.execute("SELECT file, pic FROM booking_files") for f in r}
    shown = {f for r in c.execute("SELECT big, small FROM pics") for f in r} | {r[0] for r in c.execute("SELECT pic FROM closet")}
    shown |= {f for r in c.execute("SELECT wear_pics FROM trips") for f in json.loads(r[0] or "{}").values()}
    for folder, wanted in ((files, used), (pics, shown)):
        for f in folder.iterdir() if folder.is_dir() else []:
            if f.name not in wanted and time.time() - f.stat().st_mtime > 2 * 86400:   # (a new one may still be waiting for its row)
                f.unlink(missing_ok=True)
    for f in files.iterdir() if files.is_dir() else []:
        t = copies / f.name
        if NAME.fullmatch(f.name) and (not t.exists() or t.stat().st_size != f.stat().st_size):
            aside = copies / f".{f.name}"
            aside.write_bytes(f.read_bytes())
            os.replace(aside, t)
