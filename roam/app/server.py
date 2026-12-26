"""Travel planner web server (stdlib only). JSON API + static page.

GET  /api/state                       everything the page shows
PUT  /api/settings                    only the fields that changed
POST /api/holidays | /api/onsite      {"date", "name" | "note"}; DELETE .../<date>  (PUT replaces the whole list)
POST /api/visited                     {"place", "country_iso", "visits", "last_visit", "notes"}; DELETE /api/visited/<id>
POST /api/trips                       {"name","start","end","use_sick","city","country_iso","fly_out","fly_back","idea_id"}
PUT  /api/trips/<id>                  only the fields that changed; DELETE removes its bookings and hotels too
PUT  /api/bookings/<id>               only the fields that changed; POST /api/trips/<id>/bookings; DELETE /api/bookings/<id>
PUT  /api/trips/<id>/ticks            {"list": "pack" | "todo" | "deadline", "items": [{"item", "qty", "done"}]}
POST /api/trips/<id>/reminders        {"date", "item", "url"}; PUT .../reminders {"key", "remove": true}
POST /api/jobs                        a check for the runner; POST /api/jobs/<id>/retry; DELETE /api/jobs/<id> while it waits
GET  /healthz
GET  /api/places/search?q=            cities by name (Open-Meteo); GET /api/holidays/suggest?country=US&year=2027 (date.nager.at); POST /api/holidays/many
POST /api/prices                      a flight price they found themselves
and for the new pages (docs/api-roam.md has them all): PUT /api/trips/<id>/pack-list | gaps | rides | move, POST /api/bookings/<id>/files, PUT | DELETE /api/files/<id>,
GET /api/timeline?day=, POST /api/timeline   where they were, from the Roam app on the phone; POST /api/timeline/name, DELETE /api/timeline[/<day>]
GET /api/finds, POST /api/finds           what their photos show, for them to say yes or no: {"answers": [{"id", "yes", "name", "country_iso"}]}
GET /pic/<name> | /file/<name>, GET /api/photos | /api/closet, PUT /api/photos/<id>; for the worker /api/runner/hello | profile | todo | file | did | closet | on-trip
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import traceback
import urllib.parse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
import finds  # noqa: E402
import gate  # noqa: E402
import immich  # noqa: E402
import likes  # noqa: E402
import outside  # noqa: E402
import person  # noqa: E402
import planner  # noqa: E402
import risk  # noqa: E402
import style  # noqa: E402
import gflights  # noqa: E402
import tasks  # noqa: E402
import timeline  # noqa: E402
import trips as tp  # noqa: E402
from trips import mark_done, same_thing  # noqa: E402

DB_PATH = os.environ.get("DB_PATH", "/data/roam.db")
APP_NAME = " ".join((os.environ.get("APP_NAME") or "Roam").split())[:40] or "Roam"
os.environ.setdefault("APP", "roam")             # (the login's cookie is called after it)
os.environ["APP_NAME"] = APP_NAME
PORT = int(os.environ.get("PORT", "8080"))
WWW = Path(__file__).parent / "www"
PICS = Path(DB_PATH).parent / "pics"     # photos, clothes, dishes: can always be fetched again
FILES = Path(DB_PATH).parent / "files"   # their tickets: copied to the backups
STARTED_TZ = os.environ.get("TZ") if tp.zone(os.environ.get("TZ")) else "UTC"   # until they say where home is
HOME_TZ = STARTED_TZ
LOCK = threading.Lock()         # one write at a time
STATE_LOCK = threading.Lock()   # one builds the page's data, the others wait for it
STATE: dict = {"key": None}     # ... which is kept until something changes
BEFORE: dict[str, bytes] = {}   # ... and the last few before it by their tag: a page that has one of them only gets what changed since
CHANGES = 0                     # goes up with every write
JOB_MINUTES = 45                # the runner gives up on a check after 25: older than this, nobody is working on it any more
RUNNER_AWAY = 900               # seconds without a word from the worker, that says hello every 10 minutes
RUNNER = {"seen": time.time()}
CAN_DO = ("claude", "browser", "push", "cutout", "comfy", "deals", "vision")   # what a worker says it can
COUNTRIES = [dict(zip(("iso", "iso2", "name", "currency", "week_start", "clock", "temp"), x)) for x in json.loads((Path(__file__).parent / "lands.json").read_text("utf-8"))]
ISO3 = {x["iso2"]: x["iso"] for x in COUNTRIES} | {x["iso"]: x["iso"] for x in COUNTRIES}


class Gone(Exception):
    """What they're changing isn't there any more (deleted on another device)."""


class Changed(Exception):
    """Another device changed it, and this page doesn't know that yet: it loads the data and sends both changes together."""


# What a new install starts with, and what an existing database gets for a setting it doesn't have yet. Nothing in here is about a person
DEFAULT_SETTINGS = {
    "home": None,               # {name, lat, lon, tz, country_iso}
    "home_airports": [], "airport_minutes": {},   # {"ORD": 50}: how long the ride there takes, else 60
    "currency": "USD", "temp": "C", "clock": "24", "week_start": "mon",
    "style": style.EMPTY, "about": "", "loves": "", "dislikes": "", "wish_list": "", "unlearned": [], "languages": "", "luggage": "", "booking": "", "setup_done": False,
    "passport_country": "", "passport_expires": "",   # only the day, may be empty
    "points": {"program": "", "card": "", "balance": None, "credits": ""},
    "where": "any", "flights": likes.FLIGHTS, "stays": likes.STAYS,   # how they like to travel; a trip type, a trip and a search can say otherwise
    # time off. The amounts are in hours, whatever they're shown in
    "time_off": "none", "leave_unit": "days", "leave_name": "Time off", "hours_per_day": 8, "workdays": [0, 1, 2, 3, 4],
    "pto_per_year": 0, "pto_balance": 0, "pto_cap": None, "balance_as_of": "", "reserve_hours": 0,
    "payday_every": "", "paydays_per_year": 26, "payday_every_days": 14, "payday_anchor": "2026-01-02", "payday_overrides": {},
    "leave_reset": "01-01", "carry_over": 0,
    "sick": False, "sick_per_year": 0, "sick_balance": 0, "sick_reset_date": "", "sick_after": "",   # sick_after: when given, sick hours renew with the first pay period that starts after that day of the year
    "onsite": False, "onsite_label": "On-site days", "avoid": [],
    "after_work": "17:00",      # from when they can set off on a workday, "" = not at all
    "earliest_departure": "", "latest_arrival": "",
    "land_and_work": False,     # land early on a workday and work that day
    "holiday_country": "", "holiday_region": "",
    "plan_year": None,          # None: this year
}
PAYDAYS = {"week": (7, 52), "2weeks": (14, 26), "halfmonth": (15, 24), "month": (30, 12)}   # payday_every -> payday_every_days, paydays_per_year


@contextmanager
def db():
    """A connection for one piece of work: saved at the end, or not at all."""
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def init() -> None:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    new = not Path(DB_PATH).exists() or not Path(DB_PATH).stat().st_size
    if new:
        print(f"NEW DATABASE: nothing was found at {DB_PATH}, starting empty", flush=True)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")   # (all of the changes to an older database, or none)
        migrate(c, new)
    set_clock(load()[0])


def script(c, text: str) -> None:
    """Several statements in the same transaction (executescript() would end it first)."""
    for q in text.split(";"):
        if q.strip():
            c.execute(q)


def migrate(c, new: bool) -> None:
    """The tables as this version needs them. Only adds: whatever is in an older database stays as it is."""
    script(c, """
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS holidays (date TEXT PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS trips (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
            use_sick INTEGER NOT NULL DEFAULT 1, notes TEXT NOT NULL DEFAULT '',
            created TEXT NOT NULL DEFAULT (datetime('now')));
        """
    )
    cols = {r[1] for r in c.execute("PRAGMA table_info(trips)")}
    if "country_iso" not in cols:
        c.execute("ALTER TABLE trips ADD COLUMN country_iso TEXT NOT NULL DEFAULT ''")
        c.execute("ALTER TABLE trips ADD COLUMN city TEXT NOT NULL DEFAULT ''")
    if "fly_out" not in {r[1] for r in c.execute("PRAGMA table_info(trips)")}:
        c.execute("ALTER TABLE trips ADD COLUMN fly_out TEXT NOT NULL DEFAULT ''")
        c.execute("ALTER TABLE trips ADD COLUMN fly_back TEXT NOT NULL DEFAULT ''")
    script(c, """
        CREATE TABLE IF NOT EXISTS onsite_days (date TEXT PRIMARY KEY, note TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS visited (id INTEGER PRIMARY KEY AUTOINCREMENT, place TEXT NOT NULL,
            country_iso TEXT NOT NULL DEFAULT '', visits INTEGER NOT NULL DEFAULT 1,
            last_visit TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '');
    """)
    script(c, """
        CREATE TABLE IF NOT EXISTS ideas (id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL, place TEXT NOT NULL DEFAULT '', country_iso TEXT NOT NULL DEFAULT '',
            window_start TEXT NOT NULL DEFAULT '', window_end TEXT NOT NULL DEFAULT '',
            fly_into TEXT NOT NULL DEFAULT '', getting_there TEXT NOT NULL DEFAULT '',
            event_name TEXT NOT NULL DEFAULT '', event_dates TEXT NOT NULL DEFAULT '',
            event_url TEXT NOT NULL DEFAULT '', event_lang TEXT NOT NULL DEFAULT '',
            event_summary TEXT NOT NULL DEFAULT '', neighborhood TEXT NOT NULL DEFAULT '',
            food TEXT NOT NULL DEFAULT '', drinks TEXT NOT NULL DEFAULT '', why TEXT NOT NULL DEFAULT '',
            sources TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'new',
            created TEXT NOT NULL DEFAULT (datetime('now')));
        CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,
            idea_id INTEGER, trip_id INTEGER, params TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
            result TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '',
            created TEXT NOT NULL DEFAULT (datetime('now')), started TEXT, finished TEXT);
    """)
    if "cal_event" not in {r[1] for r in c.execute("PRAGMA table_info(trips)")}:
        c.execute("ALTER TABLE trips ADD COLUMN cal_event TEXT NOT NULL DEFAULT ''")  # Google Calendar event id(s), set by Claude
    tcols = {r[1] for r in c.execute("PRAGMA table_info(trips)")}
    if "itinerary_url" not in tcols:  # exact Google Flights booking link, rechecked weekly by the runner
        c.execute("ALTER TABLE trips ADD COLUMN itinerary_url TEXT NOT NULL DEFAULT ''")
        c.execute("ALTER TABLE trips ADD COLUMN itinerary_label TEXT NOT NULL DEFAULT ''")
        c.execute("ALTER TABLE trips ADD COLUMN prep_places TEXT NOT NULL DEFAULT ''")
    if "my_deadlines" not in {r[1] for r in c.execute("PRAGMA table_info(trips)")}:  # [{date, item, url}] added by hand/Claude
        c.execute("ALTER TABLE trips ADD COLUMN my_deadlines TEXT NOT NULL DEFAULT '[]'")
    if "pack_prefs" not in {r[1] for r in c.execute("PRAGMA table_info(trips)")}:  # per-trip packing strategy
        c.execute("ALTER TABLE trips ADD COLUMN pack_prefs TEXT NOT NULL DEFAULT '{}'")
    if "stays" not in {r[1] for r in c.execute("PRAGMA table_info(trips)")}:
        c.execute("ALTER TABLE trips ADD COLUMN stays TEXT NOT NULL DEFAULT '[]'")          # [{place, check_in, check_out}]
        c.execute("ALTER TABLE trips ADD COLUMN hotel_prefs TEXT NOT NULL DEFAULT '{}'")    # {budget, style, notes}
    c.execute("""CREATE TABLE IF NOT EXISTS hotels (id INTEGER PRIMARY KEY AUTOINCREMENT, trip_id INTEGER NOT NULL,
        stay INTEGER NOT NULL DEFAULT 0, name TEXT NOT NULL, area TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '',
        direct_total REAL, direct_nightly REAL, cancel TEXT NOT NULL DEFAULT '', rating TEXT NOT NULL DEFAULT '',
        edit TEXT NOT NULL DEFAULT 'unknown', portal_brand TEXT NOT NULL DEFAULT '', why TEXT NOT NULL DEFAULT '',
        notes TEXT NOT NULL DEFAULT '', sources TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'new',
        portal_cash REAL, portal_points INTEGER, portal_checked TEXT NOT NULL DEFAULT '', portal_note TEXT NOT NULL DEFAULT '',
        deals TEXT NOT NULL DEFAULT '', job_id INTEGER, created TEXT NOT NULL DEFAULT (datetime('now')))""")
    portal_columns(c)
    c.execute("""CREATE TABLE IF NOT EXISTS bookings (id INTEGER PRIMARY KEY AUTOINCREMENT, trip_id INTEGER NOT NULL,
        kind TEXT NOT NULL DEFAULT 'other', title TEXT NOT NULL DEFAULT '', provider TEXT NOT NULL DEFAULT '',
        place TEXT NOT NULL DEFAULT '', start TEXT NOT NULL DEFAULT '', end TEXT NOT NULL DEFAULT '',
        confirmation TEXT NOT NULL DEFAULT '', total_usd REAL, cancel_by TEXT NOT NULL DEFAULT '',
        refundable INTEGER NOT NULL DEFAULT 0, url TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'manual',
        notes TEXT NOT NULL DEFAULT '', watch TEXT NOT NULL DEFAULT '{}', created TEXT NOT NULL DEFAULT (datetime('now')))""")
    icols = {r[1] for r in c.execute("PRAGMA table_info(ideas)")}
    if "kind" not in icols:
        c.execute("ALTER TABLE ideas ADD COLUMN kind TEXT NOT NULL DEFAULT ''")
        c.execute("ALTER TABLE ideas ADD COLUMN holiday TEXT NOT NULL DEFAULT ''")
        c.execute("ALTER TABLE ideas ADD COLUMN fly_out TEXT NOT NULL DEFAULT ''")
        c.execute("ALTER TABLE ideas ADD COLUMN fly_back TEXT NOT NULL DEFAULT ''")
    if "tracked" not in {r[1] for r in c.execute("PRAGMA table_info(ideas)")}:
        c.execute("ALTER TABLE ideas ADD COLUMN tracked INTEGER NOT NULL DEFAULT 0")  # user turned on Google price tracking
    tcols = {r[1] for r in c.execute("PRAGMA table_info(trips)")}
    if "ticks" not in tcols:      # {"pack": [{item, qty}], "todo": [{item}], "deadline": [{item}]}: what's done, on every device
        c.execute("ALTER TABLE trips ADD COLUMN ticks TEXT NOT NULL DEFAULT '{}'")
    if "idea_id" not in tcols:    # the idea a trip came from (it used to be found by its title)
        c.execute("ALTER TABLE trips ADD COLUMN idea_id INTEGER")
        c.execute("UPDATE trips SET idea_id=(SELECT id FROM ideas WHERE title=trips.name ORDER BY id LIMIT 1)")
    for t in c.execute("SELECT id, stays FROM trips").fetchall():  # hotels.stay is the id of a stay; it used to be its place in the list
        st = json.loads(t["stays"] or "[]")
        if any("id" not in x for x in st):
            c.execute("UPDATE trips SET stays=? WHERE id=?", (json.dumps([x | {"id": n} for n, x in enumerate(st)]), t["id"]))
    if "auto" not in {r[1] for r in c.execute("PRAGMA table_info(jobs)")}:
        c.execute("ALTER TABLE jobs ADD COLUMN auto INTEGER NOT NULL DEFAULT 0")   # queued by the daily re-check: theirs go first
        c.execute("ALTER TABLE jobs ADD COLUMN tries INTEGER NOT NULL DEFAULT 0")  # how often it was interrupted
    def add(table, **cols):
        have = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
        for k, v in cols.items():
            if k not in have:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {k} {v}")

    empty = "TEXT NOT NULL DEFAULT ''"
    add("trips", pack_own="TEXT NOT NULL DEFAULT '{}'",        # {"add": [{item, qty, id}], "hide": [item], "qty": {item: qty}}: their changes to the packing list
        gaps_hidden="TEXT NOT NULL DEFAULT '[]'",              # what they don't want to be told again
        rides="TEXT NOT NULL DEFAULT '{}'",                    # {"out": minutes, "back": minutes} to the airport, typed by them
        forecast="TEXT NOT NULL DEFAULT '{}'", wear_pics="TEXT NOT NULL DEFAULT '{}'",   # both from the helper
        home_done="INTEGER NOT NULL DEFAULT 0")                # they're back: "been there" is filled in
    add("ideas", event_from=empty, event_to=empty, date_status=empty, official_url=empty, look_again=empty, date_note=empty, dates_checked=empty)   # is the date official?
    add("ideas", but=empty, styles="TEXT NOT NULL DEFAULT '[]'")            # what might not suit them; which of their styles it's for
    add("ideas", type=empty, way=empty, way_hours="REAL", cost_note=empty)   # a trip type; plane, train or car, how many hours one way, what it costs
    add("trips", prefs="TEXT NOT NULL DEFAULT '{}'")                      # {"flights": {...}, "stays": {...}}: only what this trip wants differently
    add("hotels", kind=empty, musts="TEXT NOT NULL DEFAULT '{}'", cancel_by=empty)
    add("trips", type=empty, way=empty)                                    # "" = the type that fits its length; how they get there, "" = by plane as far as anybody knows
    add("bookings", address=empty, address_local=empty, phone=empty)
    tasks.tables(c)
    finds.tables(c); timeline.tables(c)
    script(c, """
        CREATE INDEX IF NOT EXISTS jobs_trip ON jobs (trip_id, kind, id); CREATE INDEX IF NOT EXISTS jobs_idea ON jobs (idea_id, id);
        CREATE INDEX IF NOT EXISTS jobs_status ON jobs (status); CREATE INDEX IF NOT EXISTS hotels_trip ON hotels (trip_id, stay);
        CREATE INDEX IF NOT EXISTS bookings_trip ON bookings (trip_id)
    """)
    risk.init(c)
    script(c, "CREATE TABLE IF NOT EXISTS fetched (key TEXT PRIMARY KEY, at REAL NOT NULL, body TEXT NOT NULL)")   # answers of other services: holidays
    had = {r[0]: json.loads(r[1]) for r in c.execute("SELECT key, value FROM settings")}
    put = lambda **v: c.executemany("INSERT OR IGNORE INTO settings VALUES (?, ?)", [(k, json.dumps(x)) for k, x in v.items()])
    if had and "setup_done" not in had:      # from before there was a setup: time off came every payday, with sick hours and onsite days. It goes on like that
        balance = next((v for k, v in had.items() if k.endswith("_points")), None)
        put(setup_done=True, time_off="accrual", leave_unit="hours", sick=True, onsite=True, after_work="17:00" if had.get("wfh_travel", True) else "", land_and_work=True,
            points=DEFAULT_SETTINGS["points"] | {"balance": balance if tp.number(balance) else None})
    elif not had:
        used = any(c.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone() for t in ("trips", "ideas"))
        put(setup_done=used, balance_as_of=dt.date.today().isoformat(), **({"land_and_work": True} if used else {}))   # (trips without any settings: a very old one)
    if new:
        put(new_since=dt.date.today().isoformat())


def portal_columns(c) -> None:
    """What they typed in from the travel site of their points programme. These columns used to be called after one bank's: they're found by their endings, and copied
    once. The old ones stay as they are."""
    text = "TEXT NOT NULL DEFAULT "
    for table, cols in (("trips", {"portal_flight": text + "'{}'"}),       # {cash, points, checked, url: for these flights}
                        ("hotels", {"portal_brand": text + "''", "portal_cash": "REAL", "portal_points": "INTEGER", "portal_checked": text + "''", "portal_note": text + "''",
                                    "portal_for": text + "''"})):           # portal_for: "2027-03-06 2027-03-09", the stay's dates that price is for
        have = [r[1] for r in c.execute(f"PRAGMA table_info({table})")]
        for k, v in cols.items():
            if k in have:
                continue
            c.execute(f"ALTER TABLE {table} ADD COLUMN {k} {v}")
            old = next((x for x in have if x.endswith(k[6:])), None)
            if old:
                c.execute(f"UPDATE {table} SET {k}={old} WHERE {old} IS NOT NULL")


def load() -> tuple[dict, list[dict], list[dict]]:
    with db() as c:
        s = {r["key"]: json.loads(r["value"]) for r in c.execute("SELECT * FROM settings")}
        h = [dict(r) for r in c.execute("SELECT * FROM holidays ORDER BY date")]
        t = [dict(r) | {"use_sick": bool(r["use_sick"])} for r in c.execute("SELECT * FROM trips ORDER BY start")]
    return sane(s), h, t


def sane(s: dict) -> dict:
    """The settings, with the standard value where a stored one can't be right: the app must always open. What isn't a setting (any more) isn't in it."""
    out = {}
    for k, v in DEFAULT_SETTINGS.items():
        out[k] = v
        try:
            if k in s:
                out |= {k: clean_settings({k: s[k]})[k]}
        except (ValueError, TypeError, AttributeError, KeyError):
            pass
    out["balance_as_of"] = out["balance_as_of"] or dt.date.today().isoformat()
    out["wfh_travel"] = bool(out["after_work"])
    out["trip_types"] = safely(None, lambda: clean_types(s["trip_types"])) if s.get("trip_types") else None
    out["trip_types"] = out["trip_types"] or planner.standard_types(out["workdays"])
    return out


def set_clock(s: dict) -> None:
    """Home's time zone is the one of the whole app: today, and the times of the checks."""
    global HOME_TZ
    HOME_TZ = (s.get("home") or {}).get("tz") or STARTED_TZ
    if os.environ.get("TZ") != HOME_TZ and (s.get("home") or os.environ.get("TZ")):
        os.environ["TZ"] = HOME_TZ
        time.tzset()


def ai_text() -> str:
    """What the prompts of the worker say about them, made by the worker's own module (person.py is the same file in both)."""
    p = person.Person(profile())
    return "\n".join(x.strip() for x in (p.who(), p.learned_text(), p.money_rules()) if x.strip())


def off_days(s: dict, rows: list[dict]) -> planner.Holidays:
    return planner.Holidays((planner.parse(x["date"]) for x in rows), s["workdays"])


def features(s: dict, got: dict | None = None) -> dict:
    """What's set up. The page only shows what is."""
    w = worker()
    return {k: bool(w.get(k)) for k in CAN_DO if k not in ("cutout", "comfy")} | {"browser": bool(w.get("browser") and w.get("claude")),   # (Claude works the browser)
        "time_off": s["time_off"] != "none", "balance": s["time_off"] in ("accrual", "yearly"), "sick": planner.has_sick(s), "onsite": s["onsite"],
        "points": bool(s["points"]["program"]), "risk": bool(risk.KEY), "closet": any(not x["gone"] for x in (got or {}).get("closet", {}).values()), "login": not gate.by_proxy()}


def worker() -> dict:
    """What the worker said about itself the last time, {} when there never was one."""
    if "can" not in RUNNER:
        with db() as c:
            r = c.execute("SELECT body FROM fetched WHERE key='worker'").fetchone()
        RUNNER["can"] = json.loads(r[0]) if r else {}
    return RUNNER["can"]


def hello(b: dict) -> bool:
    """The worker tells what it can do. Is anything about it new?"""
    can = {k: b.get(k) is True for k in CAN_DO} | {"version": str(b.get("version") or "")[:40]}
    was, away = worker(), runner_away()
    RUNNER["seen"] = time.time()
    if can != was:
        with LOCK, db() as c:
            c.execute("INSERT OR REPLACE INTO fetched VALUES ('worker', ?, ?)", (time.time(), json.dumps(can)))
        RUNNER["can"] = can
    return can != was or away


def profile() -> dict:
    """Everything a prompt may say about them (person() in the worker), and what a push needs to look right."""
    s = load()[0]
    keys = ("home", "currency", "temp", "clock", "week_start", "style", "about", "loves", "dislikes", "wish_list", "languages", "luggage", "booking", "points", "avoid", "earliest_departure", "latest_arrival", "after_work", "trip_types",
            "passport_country", "where", "flights", "stays", "time_off", "leave_unit", "leave_name", "hours_per_day")
    with db() as c:
        know = style.lists(style.learned(c, s["unlearned"]))
    return {"learned": know, "airports": s["home_airports"], "app_name": APP_NAME, "features": features(s)} | {k: s[k] for k in keys}


def load_extra() -> tuple[list[dict], list[dict]]:
    with db() as c:
        o = [dict(r) for r in c.execute("SELECT * FROM onsite_days ORDER BY date")]
        v = [dict(r) for r in c.execute("SELECT * FROM visited ORDER BY place")]
    return o, v


def state() -> dict:
    s, h, trips = load()
    today = dt.date.today()
    onsite_rows, visited = load_extra()
    onsite = {planner.parse(x["date"]) for x in onsite_rows}
    onsite = onsite if s["onsite"] else set()
    hol = off_days(s, h)
    s2 = dict(s, _holiday_names={x["date"]: x["name"] for x in h})
    asof = planner.parse(s["balance_as_of"])
    year = max(int(s["plan_year"] or 0), (today + dt.timedelta(days=45)).year, asof.year)   # (in December nobody plans the old one)
    start = today + planner.ONE                                                     # the next weekend counts too
    end = max(dt.date(year, 12, 31), planner.parse(tp.later(today.isoformat(), 365)))   # a whole year ahead, also in December
    until = max([dt.date(year + 1, 1, 31)] + [planner.parse(t["end"]) for t in trips])   # as far as they plan
    led = planner.ledger(s, hol, trips, until, today)
    types = s["trip_types"]
    for t in trips:
        t["own_type"] = t["type"]
        t["type"] = trip_type(t, s, hol, onsite)
    wins, kept = planner.windows(s2, hol, start, end, onsite=onsite), {}
    for w in wins:
        if s["time_off"] == "none" or not w["workdays"]:   # costs nothing
            w["balance_before"], w["sick_hours"], w["others_pto"] = planner.balance_on(led["points"], planner.parse(w["start"])), 0.0, 0.0
        else:
            x = planner.cost(s, hol, trips, w["start"], w["end"], until, today, kept)
            w["balance_before"], w["sick_hours"], w["others_pto"] = x["before"], x["sick"], x["others_pto"]
        w["overlaps"] = [t["name"] for t in trips if planner.overlap(w, t)]
        w["overlaps_trip"] = bool(w["overlaps"])
    with db() as c:
        got, know = tasks.facts(c), style.learned(c, s["unlearned"])
    plans = safely([], lambda: planner.year_plan(s2, hol, trips, onsite, today, year))
    whole = []
    for t in trips:
        try:
            whole.append(trip_out(dict(t), trips, s, hol, onsite, led, trip_jobs(t["id"], t.get("itinerary_url") or ""), got))
        except Exception:   # one odd result of a check can't keep the whole app from opening
            traceback.print_exc()
            none = NO_JOBS() | {"failed": [{"kind": "brief", "part": "initial", "error": "Something in this trip's results can't be read. Build the guide and the packing list again.", "date": today.isoformat(), "job_id": None}]}
            whole.append(trip_out(dict(t), trips, s, hol, onsite, led, none, got))
    trips = whole
    pays = planner.paydays(s, max(asof, today) + planner.ONE, dt.date(year, 12, 31)) if s["time_off"] == "accrual" else []
    ideas = ideas_list(hol, s)
    for i in ideas:   # what an idea costs in hours, the trips on the same days, and onsite days in the way
        i["type"] = idea_type(i, types)
        i["hours"], i["onsite"], i["overlaps"] = None, [], []
        days = {"start": i["window_start"], "end": i["window_end"]}
        if not trip_days(**days):
            continue
        plan = [t for t in trips if t["idea_id"] != i["id"]]   # (without the trip it became already)
        x = planner.cost(s, hol, plan, i["window_start"], i["window_end"], until, today)
        i["hours"] = {k: x[k] for k in ("total", "sick", "pto", "others_pto")} | {"left": round(x["before"]["pto"] - x["pto"], 2)}
        i["overlaps"] = [t["name"] for t in plan if planner.overlap(days, t)]
        a, z = i["fly_out"] or i["window_start"], i["fly_back"] or i["window_end"]
        i["onsite"] = [x["date"] for x in onsite_rows if s["onsite"] and a <= x["date"] <= z]
    return {
        "settings": s, "features": features(s, got), "app_name": APP_NAME, "partner": gate.partner(), "holidays": h, "trips": trips, "onsite": onsite_rows, "visited": visited, "ledger": led, "windows": wins,
        "paydays": [p.isoformat() for p in pays], "year": year,
        "today": today.isoformat(),
        "risk": risk_status(),
        "ideas": [i | {"photo": tasks.photo_out(got["pics"].get(f"idea:{i['id']}"))} for i in ideas],
        "jobs": jobs_list(also={i["flight"]["job_id"] for i in ideas if i["flight"]}),
        "runner_away": runner_away(),
        "new_database": s.get("new_since") if not trips else None,   # started empty: a lost disk shouldn't look like a fresh app
        "learned": know, "year_plan": plans, "marks": got["marks"], "found": got["found"], "immich": safely(None, immich.out), "timeline": got["timeline"],
    }


def domestic(iso: str, s: dict) -> bool:
    """In their own country: no passport, no entry rules, the same plugs and money."""
    return bool(iso) and iso == (s["home"] or {}).get("country_iso")


def trip_prefs(t) -> dict:
    """What a trip wants differently. A budget and a style from before there was this still count."""
    own, old = json.loads(t["prefs"] or "{}") if isinstance(t["prefs"], str) else t["prefs"], t["hotel_prefs"]
    old = likes.from_old(json.loads(old or "{}") if isinstance(old, str) else old)
    return {"flights": own.get("flights") or {}, "stays": old | (own.get("stays") or {})}


BORDER = re.compile(r"\b(?:passports?|visas?|entry (?:rules?|form|card)|e-?gates?|ESTA|ETIAS|K-ETA|eTA|vaccin\w+|customs form|(?:plug|power|travel|socket) adapters?|exchange money|foreign (?:cash|currency))\b", re.I)


def trip_type(t: dict, s: dict, hol: set, onsite: set) -> str:
    """The type they chose for a trip, else the one that fits its length: "other" when none does."""
    if t["type"] == "other" or any(x["id"] == t["type"] for x in s["trip_types"]):
        return t["type"]
    a, z = planner.parse(t["start"]), planner.parse(t["end"])
    td = planner.travel_days(s, hol, onsite, a, z)
    nights = (planner.parse(t["fly_back"] or t["end"]) - planner.parse(t["fly_out"] or td["fly_out"])).days   # (a morning they land on and work isn't one more night of the trip)
    return planner.fit_type(s["trip_types"], nights, len(planner.trip_workdays(t, hol)))


def idea_type(i: dict, types: list[dict]) -> str:
    """The type of an idea. One from before there were types was only "short" or "long"."""
    if any(x["id"] == i["type"] for x in types):
        return i["type"]
    a, z = i["fly_out"] or i["window_start"], i["fly_back"] or i["window_end"]
    if i["kind"] == "short" and any(x["id"] == "long-weekend" for x in types):
        return "long-weekend"
    if not trip_days(a, z):
        return "other"
    nights = (planner.parse(z) - planner.parse(a)).days
    if i["kind"] == "long" and nights < 17:   # (what they called long is never a weekend)
        longer = [t for t in types if t["nights_max"] > 4]
        return planner.fit_type(longer, max(5, nights))
    return planner.fit_type(types, nights)


def safely(none, fn):
    """What can't be worked out from an odd result costs its own line on the page, not the whole trip."""
    try:
        return fn()
    except Exception:
        traceback.print_exc()
        return none


def trip_out(t: dict, trips: list, s: dict, hol: set, onsite: set, led: dict, jobs: dict, got: dict) -> dict:
    """A trip as the page needs it. jobs: trip_jobs(); got: what the helper brought, tasks.facts()."""
    t["hours"] = led["per_trip"][t["id"]]
    t["days_off"] = (planner.parse(t["end"]) - planner.parse(t["start"])).days + 1
    td = planner.travel_days(s, hol, onsite, planner.parse(t["start"]), planner.parse(t["end"]))
    t["suggested"] = td
    out, back = t.get("fly_out") or td["fly_out"], t.get("fly_back") or td["fly_back"]
    t["away"] = {"fly_out": out, "fly_back": back,
                 "nights": (planner.parse(back) - planner.parse(out)).days}
    notes = []
    for x in trips:
        if x["id"] != t["id"] and planner.overlap(x, t):
            notes.append(f"Overlaps your trip \u201c{x['name'].split(': ')[0]}\u201d. Days in both only count once.")
    for d in planner.trip_workdays(t, hol):
        if d in onsite:
            notes.append(f"{d.isoformat()} is an onsite day but you'd be off.")
    o = planner.parse(out)
    if o < planner.parse(t["start"]) and not planner.is_free(o, hol):
        notes.append(f"Out on {o.isoformat()}, a workday: leave after work" + (" (it's marked onsite!)" if o in onsite else "") + ".")
    b = planner.parse(back)
    if b > planner.parse(t["end"]) and not planner.is_free(b, hol):
        notes.append(f"Back {b.isoformat()}: land early and work" + (" (it's marked onsite!)" if b in onsite else "") + ".")
    t["notes_auto"] = notes
    t.update(jobs)
    t["pack_prefs"] = clean_pack(json.loads(t.get("pack_prefs") or "{}"))
    t["stays"] = json.loads(t.get("stays") or "[]")
    t["hotel_prefs"] = json.loads(t.get("hotel_prefs") or "{}")
    t["prefs"] = trip_prefs(t)
    type_ = next((x for x in s["trip_types"] if x["id"] == t["type"]), {})
    t["likes"] = {k: likes.resolve(k, s[k], type_.get(k), t["prefs"].get(k)) for k in ("flights", "stays")}
    t["domestic"], t["by"] = domestic(t["country_iso"], s), t["way"]
    cf = t["portal_flight"] = json.loads(t.get("portal_flight") or "{}")
    cf["old"] = bool(cf.get("url")) and cf["url"].split("&")[0] != (t.get("itinerary_url") or "").split("&")[0]   # typed in for flights they had before
    with db() as c:
        to = c.execute("SELECT fly_into FROM ideas WHERE id=? AND fly_into!=''", (t["idea_id"],)).fetchone() or c.execute(   # made by hand: where they looked last
            "SELECT json_extract(params, '$.to') FROM jobs WHERE trip_id=? AND kind='flights' AND status!='error' ORDER BY id DESC", (t["id"],)).fetchone()
        t["fly_into"] = (to and to[0] or "").replace(" ", "")
        t["gflights_url"] = gf_link(t["fly_into"], out, back, s, t["likes"]["flights"])
        t["fares"], t["fares_tried"] = trip_fares(c, t, hol, s)
        if c.execute("SELECT 1 FROM jobs WHERE trip_id=? AND kind='flights' AND status IN ('queued','running')", (t["id"],)).fetchone():
            t["pending"].append("flights")
        t["bookings"] = [booking_out(r) for r in c.execute("SELECT * FROM bookings WHERE trip_id=? ORDER BY start, id", (t["id"],))]
        t["hotels"] = [dict(r) | {"sources": json.loads(r["sources"] or "[]"), "musts": likes.stored_musts(r["musts"], t["likes"]["stays"]["must"])} for r in
                       c.execute("SELECT * FROM hotels WHERE trip_id=? ORDER BY stay, status='skip', direct_total IS NULL, direct_total", (t["id"],))]
        for x in t["hotels"]:
            x["misfits"] = likes.stay_misfit(x, t["likes"]["stays"])
        stay_days = {x["id"]: [x["check_in"], x["check_out"]] for x in t["stays"]}
        searched = {r["id"]: json.loads(r["params"]) for r in c.execute("SELECT id, params FROM jobs WHERE trip_id=? AND kind='hotels'", (t["id"],))}
        for x in t["hotels"]:   # a price for other dates than the stay has now says for which
            now, p = stay_days.get(x["stay"]), searched.get(x["job_id"])
            for k, days in (("price_for", [p.get("check_in"), p.get("check_out")] if p else None), ("portal_for", x["portal_for"].split())):
                x[k] = days if days and now and days != now else None
        for st in t["stays"]:
            newest = max((x for x in t["hotels"] if x["stay"] == st["id"]), key=lambda x: x["job_id"] or 0, default=None)
            st["old_prices"] = bool(newest and newest["price_for"])
    if t["domestic"]:   # nothing about borders in what was made before it said so
        br = t.get("brief") or {}
        for k in ("deadlines", "checklist"):
            if isinstance(br.get(k), list):
                br[k] = [x for x in br[k] if not BORDER.search(str(x.get("item") if isinstance(x, dict) else x))]
        for cat in (t.get("prep") or {}).get("packing") or []:
            cat["items"] = [i for i in cat.get("items") or [] if not BORDER.search(str(i.get("item")))]
    ticks = t["ticks"] = json.loads(t.get("ticks") or "{}")
    t["deadlines"] = trip_deadlines(t)
    for cat in (t.get("prep") or {}).get("packing") or []:
        mark_done(cat.get("items") or [], ticks.get("pack") or [], tp.same_line)
    if t.get("brief"):
        t["brief"]["checklist"] = mark_done([x if isinstance(x, dict) else {"item": str(x)} for x in t["brief"].get("checklist") or []],
                                            ticks.get("todo") or [])
    city = (t.get("city") or "").strip()
    for pl in ((t.get("brief") or {}).get("places") or []):
        pl["maps"] = maps_link(pl.get("name", ""), pl.get("city") or city)
    trip_more(t, s, got)
    return t


def runner_away() -> bool:
    """There is a worker, but it hasn't been heard for a while."""
    return time.time() - RUNNER["seen"] > RUNNER_AWAY and bool(worker() or RUNNER.get("asked"))


def state_json() -> tuple[bytes, bytes, str]:
    """The page's data, plain and zipped, and its tag. Built once after a change (or a new day), however many ask for it at the same time."""
    with STATE_LOCK:
        file = os.stat(DB_PATH).st_ino if os.path.exists(DB_PATH) else 0   # (a copy that was put back while the app runs is another one)
        if STATE.get("watch") is None or STATE["file"] != file:   # stays open: SQLite tells it when another connection changed something, also from outside the app
            STATE.update(file=file, watch=sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False))
        key = (file, CHANGES, STATE["watch"].execute("PRAGMA data_version").fetchone()[0], dt.date.today(), runner_away())
        if STATE["key"] != key:
            try:
                plain = json.dumps(state()).encode()
            except Exception as e:   # something stored is odd: that's not what they just typed, so it's an error of the server
                raise RuntimeError("the page's data can't be put together") from e
            STATE.update(key=key, plain=plain, zipped=gzip.compress(plain, 5), tag=tag_of(plain))
            BEFORE.pop(STATE["tag"], None)
            BEFORE[STATE["tag"]] = plain
            while len(BEFORE) > 12:
                del BEFORE[next(iter(BEFORE))]
        return STATE["plain"], STATE["zipped"], STATE["tag"]


def mark(text: str) -> int:
    """A number for a text; mark() in index.html gives the same one."""
    n = 0
    for c in text:
        n = (n * 31 + ord(c)) % 4294967291
    return n


def tag_of(data: bytes) -> str:
    """The same content has the same tag, also after a restart."""
    return hashlib.sha1(data).hexdigest()[:16]


def patch(a, b):
    """What turns a into b, for a page that has a (patched() in index.html): [a new value], {"set": {key: patch}, "del": [keys]} for a dict,
    {"list": [...]} for a list: the number of a row of a that stays as it is, [number, patch] for one that changed, [value] for a new one."""
    same = lambda x, y: x == y and repr(x) == repr(y)   # (here True == 1, on the page it isn't)
    if isinstance(a, dict) and isinstance(b, dict):
        return {"set": {k: patch(a[k], v) if k in a else [v] for k, v in b.items() if k not in a or not same(a[k], v)}, "del": [k for k in a if k not in b]}
    if isinstance(a, list) and isinstance(b, list):
        name = lambda x, n: (str(x.get("id") or x["key"]),) if isinstance(x, dict) and (x.get("id") or x.get("key")) else n   # (rows without a name are known by their place)
        at = {name(x, n): n for n, x in enumerate(a)}
        rows = [(at.get(name(x, n)), x) for n, x in enumerate(b)]
        return {"list": [[x] if n is None else n if same(a[n], x) else [n, patch(a[n], x)] for n, x in rows]}
    return [b]


def page_version() -> str:
    """Changes with every new page: an app that stays open for days sees from it that there's a newer one."""
    try:
        f = (WWW / "index.html").stat()
        return f"{f.st_mtime_ns:x}-{f.st_size:x}"
    except OSError:
        return ""


def at_home(ts) -> str:
    """The database keeps UTC: "2026-11-03 01:33:00" was Nov 2, 5:33 PM here -> "2026-11-03 17:33"."""
    try:
        return dt.datetime.fromisoformat(str(ts)).replace(tzinfo=dt.timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return ""


def city_names(t: dict, c=None) -> list[str]:
    """The cities of a trip with their country: its stays, then the ones the guide is about. t: as the page gets it, or its row in the database (then with c)."""
    if c is None:
        with db() as c:
            return city_names(t, c)
    names = [st["place"] for st in (json.loads(t["stays"] or "[]") if isinstance(t["stays"], str) else t["stays"])]
    try:
        names += trip_places(c, t)
    except ValueError:   # (no city typed in yet)
        pass
    return list(dict.fromkeys(names))


def trip_more(t: dict, s: dict, got: dict) -> None:
    """What the pages show besides: flights, a bed for every night, what's missing, the packing list, the forecast, the map. Each part by itself."""
    today, a, z = dt.date.today().isoformat(), t["away"]["fly_out"], t["away"]["fly_back"]
    own, pics, fc = (json.loads(t.pop(k, None) or "{}") for k in ("pack_own", "wear_pics", "forecast"))
    seen, usual, it, brief, prep = t.pop("_flights", None) or {}, t.pop("_usual", None), t.get("itinerary") or {}, t.get("brief") or {}, t.get("prep") or {}
    picked = seen | {"status": "gone"} if it.get("status") == "gone" else seen or it
    hidden, t["rides"] = json.loads(t.get("gaps_hidden") or "[]"), json.loads(t.get("rides") or "{}")
    names = safely([], lambda: city_names(t))
    t |= {"_home": (s["home"] or {}).get("country_iso") or "", "_ports": s["airport_minutes"], "_air": s["home_airports"]}
    where = safely([], lambda: tp.bases(t, names, got["cities"]))
    t["flights_for"] = safely(None, lambda: tp.other_days(t, picked, s["home_airports"], where, HOME_TZ))   # the days the picked flights are for, when these aren't the trip's (any more)
    now = safely({}, lambda: tp.base_on(where, min(max(today, a), z)))   # where they are, or arrive first
    ride = brief.get("airport_ride_min") if tp.number(brief.get("airport_ride_min")) and 5 <= brief["airport_ride_min"] <= 300 else None
    fly = t["legs"] = safely([], lambda: tp.legs(t, picked, where, s["home_airports"], HOME_TZ, ride))
    t["rides"] = safely({"out": 60, "back": 45, "own": []}, lambda: tp.rides(t, fly, ride))
    t["beds"] = safely([], lambda: tp.beds(t, fly, where))
    lines = safely([], lambda: tp.gaps(t, fly, t["beds"], where, picked, today, s.get("passport_expires") or ""))
    t["gaps"], t["gaps_off"] = [g for g in lines if g["key"] not in hidden], [g for g in lines if g["key"] in hidden]
    t["gaps_hidden"] = len(t["gaps_off"])
    t["booked"] = safely(None, lambda: tp.booked(t, fly, t["beds"], where))
    much = tp.counts(t["away"]["nights"], t["pack_prefs"]["laundry"], prep.get("laundry_every"))
    t["pack"] = safely(None, lambda: tp.pack_list(prep, own, t["ticks"].get("pack") or [], got["closet"], much))
    t["wear"] = safely([], lambda: tp.wear(prep, got["closet"], pics))
    t["say"] = safely("", lambda: tp.say(t, fly, t["beds"], where, hidden) if z >= today else "")
    t["next"] = safely(None, lambda: tp.next_step(t, fly, lines, hidden, t["pack"], today))
    t["weather"] = safely(None, lambda: tp.weather_days(t, where, fc))
    if prep:
        prep["weather"] = safely(prep.get("weather"), lambda: tp.newer_weather(prep, fc, s["temp"]))
    if it:
        price = next((it[k] for k in ("direct_usd", "lowest_usd") if tp.number(it.get(k)) and it[k] > 0), None)
        it["judged"] = safely(None, lambda: tp.judged(price, it.get("lowest_usd"), it.get("price_label"), usual,
                                                      [h.get("direct_usd") or h["lowest_usd"] for h in t["itinerary_history"]], it.get("saves_usd")))
    if t.get("points"):   # paying cash costs what it costs now, as long as they're for these days
        t["points"]["fits_usd"] = safely(None, lambda: cash_price(t) if t["points"]["made_for"] == {"fly_out": a, "fly_back": z} else None) or t["points"]["fits_usd"]
    for k in ("_home", "_ports", "_air"):
        del t[k]
    t["photo"] = tasks.photo_out(got["pics"].get(f"trip:{t['id']}") or got["pics"].get(f"idea:{t['idea_id']}"))
    t["tz"], t["near_ok"], t["near_cities"] = now.get("tz"), False, []
    t["marks"] = safely({"place": {}, "taste": {}}, lambda: trip_marks(t, got["marks"], brief))
    first = tasks.main_city(t, names)
    towns = safely({}, lambda: guide_out(t, brief, got, where, now, first))
    safely(None, lambda: beds_out(t, got, towns, first))


def trip_marks(t: dict, marks: list[dict], brief: dict) -> dict:
    """{"place": {"El Farolito": "loved"}, "taste": {"Pulque": "had"}}, by the names the guide has now (a new guide may spell them a little differently)."""
    out: dict = {"place": {}, "taste": {}}
    for m in marks:
        if m["trip_id"] == t["id"] and m["list"] in out:
            names = [str(p.get("name")) for p in brief.get("places" if m["list"] == "place" else "tastes") or [] if isinstance(p, dict)]
            name = m["item"] if m["item"] in names else next((n for n in names if same_thing({"item": n}, {"item": m["item"]})), m["item"])
            out[m["list"]].setdefault(name, m["value"])
    return out


def guide_out(t: dict, brief: dict, got: dict, where: list[dict], now: dict, first: str) -> dict[str, list]:
    """The guide with positions, addresses, opening hours and pictures. Returns its places by city: {"guatemala city": [...]}."""
    places, towns = brief.get("places") or [], {}
    tp.news(places, [r for r in reversed(t["rechecks"]) if r["job_id"] > brief["job_id"]] if brief else [])
    for p in places:
        m = got["places"].get(tasks.place_key(p, first)) or {}
        hours = tp.open_hours(p.get("hours")) or tp.open_hours(m.get("hours"))
        shut = [n for n, d in enumerate(hours) if not d] if hours else [n for n in p.get("closed") or [] if n in range(7)]
        p |= {"lat": m.get("lat"), "lon": m.get("lon"), "address": p.get("address") or m.get("address") or "", "area": p.get("area") or "", "have": p.get("have") or "",
              "on": tp.only_days(p.get("on")), "starts": tp.clock(p.get("starts")), "ends": tp.clock(p.get("ends")), "open": hours, "closed": shut}
        towns.setdefault(tp.plain(tp.city(p.get("city") or first)), []).append(p)
    enough = lambda l: bool(l) and sum(p["lat"] is not None for p in l) >= .6 * len(l)   # "near you" with half of them missing would mislead
    t["near_cities"] = [c for c in dict.fromkeys(w["city"] for w in where) if enough(towns.get(tp.plain(c)))]
    t["near_ok"] = now.get("city") in t["near_cities"]
    for d in brief.get("tastes") or []:
        r = got["pics"].get(tasks.dish_key(d.get("name")))
        d |= {"pic": f"/pic/{r['small']}" if r else None, "credit": tasks.credit(r) if r else None, "done": str(d.get("name")) in t["marks"]["taste"],
              "before": finds.before(got["found"], d.get("name"))}   # had it somewhere already, their photos say
    if brief:
        sos = brief.get("emergency")
        brief["emergency"] = sos if isinstance(sos, dict) and sos.get("number") else None
    return towns


def beds_out(t: dict, got: dict, towns: dict, first: str) -> None:
    """The hotels with their position and how many of the guide's places are near; the bookings with what the map knows, and their tickets."""
    stays = {st["id"]: tp.city(st["place"]) for st in t["stays"]}
    for h in t["hotels"]:
        town = stays.get(h["stay"], first)
        m = got["places"].get((h["name"], town)) or {}
        h |= {"lat": m.get("lat"), "lon": m.get("lon"), "address": m.get("address") or "", "near": tp.near(m, towns.get(tp.plain(town)) or [])}
    for b in t["bookings"]:
        m = got["places"].get((tasks.hotel_name(b, t["hotels"]), tasks.stay_city(t, b))) if b["kind"] == "hotel" else None
        b |= {"found": {k: m[k] for k in ("address", "local_name", "phone", "lat", "lon")} if m else None, "files": got["files"].get(b["id"]) or []}


def state_trip(tid: int) -> dict:
    t = next((t for t in state()["trips"] if t["id"] == tid), None)
    if not t:
        raise Gone("That trip isn't there any more.")
    return t


def booking_out(r) -> dict:
    """A cancel-by date means it can be cancelled, also when the box wasn't ticked."""
    return dict(r) | {"cancel_by": (r["cancel_by"] or "")[:10], "refundable": bool(r["refundable"] or r["cancel_by"]),
                      "watch": json.loads(r["watch"] or "{}")}


def maps_link(name: str, city: str) -> str:
    q = ", ".join(x for x in (str(name).strip(), str(city).strip()) if x)
    return "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(q) if q else ""


def trip_deadlines(t: dict) -> list[dict]:
    """Dated to-dos for a trip: free-cancellation cutoffs of bookings, dated items from the trip brief and their own.
    A to-do that isn't ticked when its day has passed stays (overdue) until the trip is over."""
    today = dt.date.today().isoformat()
    ticks = [str(x.get("item") or "").split("|", 2) for x in (t.get("ticks") or {}).get("deadline") or []]
    over = bool(t.get("away")) and t["away"]["fly_back"] < today
    out = []

    def add(kind, date, item, url=""):
        item = str(item or "").strip()[:1000]
        key = f"{kind}|{date}|{item[:80]}"
        late = date < today
        if valid_date(date) and (not late or kind in ("brief", "mine") and not over):
            done = any(x[:2] == [kind, date] and same_thing({"item": x[-1]}, {"item": item[:80]}) for x in ticks)
            out.append({"key": key, "kind": kind, "date": date, "item": item, "url": str(url or "")[:2000], "done": done, "overdue": late and not done})

    for b in t.get("bookings") or []:
        if b.get("cancel_by"):
            add("cancel", b["cancel_by"], f"Last day to cancel {b['title'] or b['kind']} for free")
    for d in (t.get("brief") or {}).get("deadlines") or []:
        add("brief", d.get("date") or "", d.get("item"), d.get("url"))
    mine = t.get("my_deadlines") or []
    for d in json.loads(mine) if isinstance(mine, str) else mine:
        add("mine", d.get("date") or "", d.get("item"), d.get("url"))
    if t.get("away"):
        add("trip", t["away"]["fly_out"], "Fly out")
    return sorted(out, key=lambda x: x["date"])


def text(v, most: int, what: str) -> str:
    """What they typed, all of it. Cutting it off would lose the end without a word."""
    s = str(v or "")
    if len(s) > most:
        raise ValueError(f"{what}: that's too long, at most {most:,} characters.")
    return s


BOOKING_KINDS = {"flight", "hotel", "train", "bus", "tour", "event", "car", "other"}


def clean_booking_row(b: dict) -> dict:
    kind = b.get("kind") if b.get("kind") in BOOKING_KINDS else "other"
    title = text(b.get("title"), 300, "What").strip()
    if not title:
        raise ValueError("Give the booking a name.")
    v = {"kind": kind, "title": title}
    for k, n, name in (("provider", 200, "Booked with"), ("place", 200, "City"), ("confirmation", 100, "Confirmation #"), ("notes", 5000, "Notes")):
        v[k] = text(b.get(k), n, name).strip()
    for k in ("start", "end", "cancel_by"):
        x = str(b.get(k) or "").strip()[:16]
        if x and not valid_date(x[:10]):
            raise ValueError(f"{ {'start': 'Start', 'end': 'End', 'cancel_by': 'Free cancellation until'}[k]}: pick a date.")
        v[k] = x
    v["cancel_by"] = v["cancel_by"][:10]   # a day; the time of day isn't kept
    if v["start"] and v["end"] and v["end"][:10] < v["start"][:10]:
        raise ValueError("The end is before the start.")
    v["total_usd"] = money(b.get("total_usd"), "Total paid")
    v["refundable"] = 1 if b.get("refundable") or v["cancel_by"] else 0
    url = text(b.get("url"), 2000, "Link").strip()
    v["url"] = url if re.match(r"^https://", url) else ""
    v["source"] = "gmail" if b.get("source") == "gmail" else "manual"
    return v | {k: " ".join(str(b.get(k) or "").split())[:n] for k, n in NEW_ON_BOOKINGS.items()}


NEW_ON_BOOKINGS = {"address": 200, "address_local": 200, "phone": 40}   # a page that doesn't know them yet leaves them as they are


def places_csv(t: dict) -> str:
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Name", "Address", "Type", "Description", "Latitude", "Longitude"])
    city = (t.get("city") or "").strip()
    for pl in ((t.get("brief") or {}).get("places") or []):
        w.writerow([pl.get("name", ""), ", ".join(x for x in (pl.get("name", ""), pl.get("city") or city) if x),
                    pl.get("kind", ""), pl.get("note", ""), *("" if pl.get(k) is None else pl[k] for k in ("lat", "lon"))])
    return buf.getvalue()


IDEA_TEXT = ["holiday", "title", "place", "fly_into", "getting_there", "event_name", "event_dates", "event_url",
             "event_lang", "event_summary", "neighborhood", "food", "drinks", "why"]
IDEA_STATUS = {"new", "liked", "skip", "planned"}


CLOCK_RE = re.compile(r"\b(\d{1,2}):(\d{2})\s*([AP])\.?M", re.I)


def clock_of(text) -> int | None:
    """"4:35 PM" or "16:35" somewhere in a text, in minutes."""
    m = CLOCK_RE.search(str(text or ""))
    if m:
        return (int(m[1]) % 12 + (12 if m[3].upper() == "P" else 0)) * 60 + int(m[2])
    m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", str(text or ""))
    return int(m[1]) * 60 + int(m[2]) if m else None


def bearable(o: dict, workday: bool, s: dict) -> bool:
    """Could they take this flight? After work on a workday they don't take off, else not before their earliest hour; and not one that lands after their latest. No time known: yes."""
    leaves = clock_of(o.get("depart"))
    leaves = clock_of(o.get("summary")) if leaves is None else leaves
    lands, latest = clock_of(o.get("arrive")), clock_of(s.get("latest_arrival"))
    if latest is not None and lands is not None and (lands > latest or leaves is not None and lands < leaves):
        return False
    from_ = clock_of(s["after_work"]) if workday and s["after_work"] else clock_of(s["earliest_departure"])
    return leaves is None or from_ is None or leaves >= from_


def suits(o: dict, workday: bool, s: dict, p: dict) -> dict:
    """An option of a flight check with its new fields, whether it `fits` them, and the `reasons` when it doesn't. An older one only says what it knows."""
    o = o | likes.flight(o)
    why = [] if bearable(o, workday, s) else ["leaves during work" if workday and s["after_work"] else "at a bad time"]
    mine = why + likes.flight_misfit(o, p)
    return o | {"fits": not mine and not likes.said(o), "reasons": list(dict.fromkeys(mine or likes.said(o)))}


def leaves_working(go: str, first_off: str, hol: set) -> bool:
    """Is the day they leave a workday they don't take off?"""
    return valid_date(go) and not planner.is_free(planner.parse(go), hol) and not (valid_date(first_off) and first_off <= go)


def trip_fares(c, t: dict, hol: set, s: dict) -> tuple[dict | None, str]:
    """What flights for the trip's own dates cost at the last look, while they haven't picked theirs (a search for the trip, or for its idea),
    and the day of the last try."""
    go, back, tried = t["away"]["fly_out"], t["away"]["fly_back"], ""
    same = []   # (job, result) of the searches for these days that found something, newest first
    for j in c.execute("SELECT id, status, params, result, created, finished FROM jobs WHERE kind='flights' AND status IN ('done', 'error') AND (trip_id=? OR idea_id=?) "
                       "ORDER BY id DESC", (t["id"], t["idea_id"])):
        p, res = json.loads(j["params"]), json.loads(j["result"] or "{}") if j["status"] == "done" else {}
        if (p.get("depart"), p.get("return") or "") != (go, back):
            continue
        tried = tried or at_home(j["finished"] or j["created"])[:10]
        if priced(res):
            same.append((j, res))
    if not same:
        return None, tried
    (j, res), work = same[0], leaves_working(go, t["start"], hol)
    opts = [suits(o, work, s, t["likes"]["flights"]) for o in priced(res)]
    fit = [o["price_usd"] for o in opts if o["fits"]]
    price = min(fit or [o["price_usd"] for o in opts])
    return {"job_id": j["id"], "checked": at_home(j["finished"])[:10], "from_usd": price, "fits": bool(fit), "extra": extra_of(opts, price, t["likes"]["flights"]),
            "label": res.get("price_label") or "", "source_url": res.get("source_url") or "", "options": sorted(opts, key=lambda o: (not o["fits"], len(o["reasons"]), o["price_usd"])),
            "judged": safely(None, lambda: judge_search(price, bool(fit), same, work, s, t["likes"]["flights"]))}, tried


def extra_of(opts: list, price: float, p: dict) -> str:
    """What isn't in the price that's shown big: "a carry-on costs extra", "" when a flight for that price has it, or nobody knows."""
    said = [likes.bag_extra(o, p) for o in sorted(opts, key=lambda o: not o["fits"]) if o["price_usd"] == price]
    return said[0] if said and all(said) else ""


def judge_search(price: float, fits: bool, same: list[tuple], work: bool, s: dict, p: dict) -> dict | None:
    """Is that a good price? same: (job, result) of the searches for these days that found something, newest first, the one with this price included.
    work: they leave after work."""
    today, seen, usual = dt.date.today().isoformat(), [], None
    for j, res in same:
        seen.append(min([o["price_usd"] for o in priced(res) if suits(o, work, s, p)["fits"]] or [o["price_usd"] for o in priced(res)]))
        usual = usual or (tp.usual_range(res) if tp.apart(at_home(j["finished"])[:10] or today, today) <= 60 else None)
    res = same[0][1]
    return tp.judged(price, min(o["price_usd"] for o in priced(res)), res.get("price_label"), usual, seen, res.get("saves_usd"), fits)


def priced(res: dict) -> list[dict]:
    """The flights of a search that have a price."""
    return [o for o in res.get("options") or [] if isinstance(o, dict) and isinstance(o.get("price_usd"), (int, float)) and o["price_usd"] > 0]


def ideas_list(hol: set, s: dict) -> list[dict]:
    with db() as c:
        checks: dict[int, list] = {}
        for j in c.execute("SELECT id, idea_id, status, params, result, created, finished FROM jobs WHERE kind='flights' AND idea_id IS NOT NULL ORDER BY id DESC"):
            checks.setdefault(j["idea_id"], []).append((j, json.loads(j["params"] or "{}")))
        out = []
        for r in c.execute("SELECT * FROM ideas ORDER BY window_start, id"):
            d = dict(r)
            d["styles"] = json.loads(d["styles"] or "[]")
            d["sources"], d["by"] = json.loads(d["sources"] or "[]"), d.pop("way")
            d["flight"] = d["last_check"] = None
            type_ = next((x for x in s["trip_types"] if x["id"] == idea_type(d, s["trip_types"])), {})
            p_ = likes.resolve("flights", s["flights"], type_.get("flights"))
            go, back = d["fly_out"] or d["window_start"], d["fly_back"] or d["window_end"]
            d["gflights_url"] = "" if d["by"] in ("train", "car") else gf_link(d["fly_into"], go, back, s, p_)
            work = leaves_working(go, d["window_start"], hol)
            for j, p in checks.get(d["id"], []):   # newest first; a price only counts for the dates the idea has
                if (p.get("depart"), p.get("return") or "") != (go, back):
                    continue
                d["last_check"] = d["last_check"] or {"job_id": j["id"], "status": j["status"], "date": at_home(j["finished"] or j["created"])[:10]}
                res = json.loads(j["result"]) if j["status"] == "done" and j["result"] else {}
                opts = priced(res)
                if opts:   # the price of a flight they could take; a cheaper one that leaves during work or at night is `any_usd`
                    opts = [suits(o, work, s, p_) for o in opts]
                    fit = [o for o in opts if o["fits"]]
                    non, early = ([o["price_usd"] for o in x if o.get("stops") == 0] for x in (fit or opts, opts))
                    low, best = min(o["price_usd"] for o in opts), min(o["price_usd"] for o in fit or opts)
                    d["flight"] = {"job_id": j["id"], "from_usd": best, "any_usd": low if low < best else None, "fits": bool(fit), "extra": extra_of(opts, best, p_),
                                   "label": res.get("price_label") or "", "reasons": [] if fit else min(opts, key=lambda o: o["price_usd"])["reasons"], "nonstop_usd": min(non) if non else None,
                                   "nonstop_any_usd": min(early) if early and not non else None, "checked": at_home(j["finished"])[:10]}
                    break
            if d["flight"]:
                d["flight"]["judged"] = safely(None, lambda: judge_idea(d["flight"], checks[d["id"]], go, back, work, s, p_))
            out.append(d)
        return out


def judge_idea(flight: dict, checks: list[tuple], go: str, back: str, work: bool, s: dict, p: dict) -> dict | None:
    same = [(j, json.loads(j["result"])) for j, p in checks if j["status"] == "done" and j["result"] and (p.get("depart"), p.get("return") or "") == (go, back)]
    return judge_search(flight["from_usd"], flight["fits"], [(j, r) for j, r in same if priced(r)], work, s, p)


def NO_JOBS() -> dict:
    return {"itinerary": None, "itinerary_history": [], "prep": None, "pending": [], "brief": None, "rechecks": [], "points": None, "failed": []}


def trip_jobs(tid: int, url: str = "") -> dict:
    """Latest results of the trip's own jobs: price checks of its exact flights, prep (weather/packing), brief, re-checks, points.
    A check that failed doesn't hide the last one that worked: it's in `failed`, until one works again."""
    out = NO_JOBS()
    with db() as c:
        for kind, limit in (("itinerary", 60), ("prep", 12), ("brief", 40), ("points", 12), ("hotels", 40), ("hotelwatch", 20)):
            worked = set()
            for r in c.execute("SELECT id, kind, status, result, error, created, finished, params FROM jobs WHERE trip_id=? AND kind=? "
                               "AND (kind!='itinerary' OR coalesce(json_extract(params, '$.url'), ?)=?) "   # an older flight pick isn't these flights
                               "ORDER BY id DESC LIMIT ?", (tid, kind, url, url, limit)):
                p = json.loads(r["params"] or "{}")
                part = p.get("stay") if kind == "hotels" else p.get("booking_id") if kind == "hotelwatch" else p.get("mode") if kind == "brief" else None
                if r["status"] in ("queued", "running"):
                    out["pending"].append(kind + (f":{part}" if kind == "hotels" else ""))
                    worked.add(part)   # being tried again: what failed before doesn't matter now
                    continue
                day = at_home(r["finished"] or r["created"])[:10]
                if r["status"] != "done":
                    if part not in worked and not any((f["kind"], f["part"]) == (kind, part) for f in out["failed"]):
                        out["failed"].append({"kind": kind, "part": part, "error": (r["error"] or "It didn't work.")[:300], "date": day, "job_id": r["id"]})
                    continue
                res = json.loads(r["result"]) if r["result"] else None
                if not res:
                    continue
                stamp = {"checked": day, "job_id": r["id"]}
                if kind == "itinerary":
                    out["itinerary"] = out["itinerary"] or res | stamp | {"ok": True}
                    if not out.get("_flights") and res.get("status") != "gone" and (res.get("outbound") or res.get("out_leaves")):
                        out["_flights"] = res | stamp   # the last time the flights themselves could be read
                    if not out.get("_usual") and tp.apart(day, dt.date.today().isoformat()) <= 60:
                        out["_usual"] = tp.usual_range(res)
                    if isinstance(res.get("lowest_usd"), (int, float)) and len(out["itinerary_history"]) < 12:
                        out["itinerary_history"].append({"date": day, "lowest_usd": res["lowest_usd"], "direct_usd": res.get("direct_usd")})
                elif kind == "brief" and p.get("mode") == "recheck":
                    if len(out["rechecks"]) < 4:
                        out["rechecks"].append(res | stamp | {"offset": p.get("offset")})
                elif kind in ("prep", "brief", "points"):
                    if kind == "points":
                        res |= {k: p.get(k) for k in ("cash_usd", "fits_usd")}   # what it was compared with
                    out[kind] = out[kind] or res | stamp | {"made_for": {"fly_out": p.get("fly_out") or p.get("depart") or "", "fly_back": p.get("fly_back") or p.get("return") or ""}}
                worked.add(part)
    return out


def brief_params(c, t, sv: dict, b: dict) -> dict:
    stays = [{k: x[k] for k in ("place", "check_in", "check_out")} for x in json.loads(t["stays"] or "[]")]
    places = [x["place"] for x in stays][:4] or trip_places(c, t)
    seen = []
    [seen.append(x) for x in places if x not in seen]
    mode = "recheck" if b.get("mode") == "recheck" else "initial"
    bks = []
    for r in c.execute("SELECT * FROM bookings WHERE trip_id=? ORDER BY start", (t["id"],)):   # never the confirmation numbers
        fly = [x for x in sv["legs"] if x["booking_id"] == r["id"]]
        if fly and all(x["other_days"] for x in fly):
            continue   # flights for other days aren't this trip's
        bks.append({k: r[k] for k in ("kind", "title", "provider", "place", "start", "end", "cancel_by")} | ({"end": fly[0]["arrive"]} if len(fly) == 1 and fly[0]["arrive"] else {}))   # (the day it really lands)
    p = {"name": t["name"][:160], "places": seen, "fly_out": sv["away"]["fly_out"], "fly_back": sv["away"]["fly_back"],
         "nights": sv["away"]["nights"], "domestic": sv["domestic"], "stays": stays, "notes": t["notes"] or "", "bookings": bks, "mode": mode,
         "flights": (t["itinerary_label"] or "")[:300]}
    p |= {"legs": short_legs(sv), "passport": passport_fit(c, sv)}
    off = {k.split("|", 2)[2] for k in load()[0]["unlearned"] if k.startswith("place|") and k.count("|") > 1}   # what they took out of "From your trips"
    for k, value in (("loved", "loved"), ("not_again", "no")):   # on any trip so far, the newest first
        p[k] = [dict(r) for r in c.execute("SELECT item AS name, kind, city FROM marks WHERE list='place' AND value=? ORDER BY at DESC, item LIMIT 80", (value,)) if r["name"] not in off][:40]
    p["found"] = finds.for_prompt(finds.facts(c), t["country_iso"])
    if mode == "recheck":
        p["offset"] = int(b.get("offset") or 7)
        idea = c.execute("SELECT * FROM ideas WHERE id=?", (t["idea_id"],)).fetchone()
        p["known"] = tp.known_dates((sv.get("brief") or {}).get("places") or [], dict(idea) if idea else None)
    return p


def short_legs(sv: dict) -> list[dict]:
    """The flights of this trip for a prompt: when and where, not what they're booked under."""
    return [{k: x[k] for k in ("dir", "from", "to", "date", "depart", "arrive", "flights", "stops")} for x in sv["legs"] if not x["other_days"]]


def passport_fit(c, sv: dict) -> str:
    """Is the passport valid for six more months after the trip? "ok", "short", or "" when they didn't say. The day itself stays here."""
    r = c.execute("SELECT value FROM settings WHERE key='passport_expires'").fetchone()
    day = json.loads(r[0]) if r else ""
    return "" if not valid_date(day) else "ok" if day >= tp.six_months(sv["away"]["fly_back"]) else "short"


def countries(c) -> dict[str, str]:
    """{"PRT": "Portugal"}: as the saved list of TravelRisk has them, the others by their usual name."""
    row = c.execute("SELECT body FROM risk_cache WHERE key LIKE 'countries:%' ORDER BY fetched DESC LIMIT 1").fetchone()
    data = json.loads(row[0]) if row else []
    rows = data.get("data") or [] if isinstance(data, dict) else data
    return {x["iso"]: x["name"] for x in COUNTRIES} | {r["iso_code"]: r["name"] for r in rows if isinstance(r, dict) and r.get("iso_code") and r.get("name")}


def country_name(c, iso: str) -> str:
    return countries(c).get(iso, iso) if iso else iso


def trip_places(c, t) -> list[str]:
    """The places a guide is about: the ones they set, else the city, without a neighborhood or side trips ("Cuenca (La Floresta), ...")."""
    own = clean_places(t["prep_places"])
    if own:
        return own
    city = re.split(r"\s*[(/;:,+]|\s[\u2013\u2014-]\s|\s(?:with|via|plus|or)\s", (t["city"] or "").strip())[0].strip()
    place = ", ".join(x for x in (city, country_name(c, t["country_iso"])) if x)
    if not PLACE_RE.match(place):
        raise ValueError("Type the city first: Places, like \u201cTurku, Finland\u201d.")
    return [place]


NO_HOME = "Which airport do you fly from? Type it in first: More, Home and units."
NO_AIRPORT = "Which airport? Press \u201cCheck other flights\u201d on the trip's Overview and type it there first."


def cash_price(t: dict) -> float | None:
    """What flights cost that they can take, the price the trip shows: the ones they picked, else the cheapest that leaves at a good time."""
    it, fares = {} if t["flights_for"] else t.get("itinerary") or {}, t["fares"] or {}
    return it.get("direct_usd") or it.get("lowest_usd") or (fares["from_usd"] if fares.get("fits") else None)


def points_params(c, t, sv: dict, b: dict) -> dict:
    s = load()[0]
    if not s["points"]["program"]:
        raise ValueError("Say first which points you collect: More, Booking and points.")
    if not s["home_airports"]:
        raise ValueError(NO_HOME)
    to = str(b.get("to") or sv["fly_into"]).upper().replace(" ", "")
    if not AIRPORTS_RE.match(to):
        raise ValueError(NO_AIRPORT)
    cash, src = None, ""
    it = {} if sv["flights_for"] else sv.get("itinerary") or {}
    if it.get("direct_usd") or it.get("lowest_usd"):
        cash, src = it.get("direct_usd") or it.get("lowest_usd"), "tracked flights"
    elif sv["fares"]:
        cash, src = min(o["price_usd"] for o in sv["fares"]["options"]), "cheapest from the last flight search"
    cf = {} if sv["portal_flight"]["old"] else sv["portal_flight"]
    return {"from": ",".join(s["home_airports"]), "to": to, "program": s["points"]["program"], "card": s["points"]["card"], "depart": sv["away"]["fly_out"], "return": sv["away"]["fly_back"],
            "cash_usd": cash, "cash_source": src, "fits_usd": cash_price(sv), "portal_cash": cf.get("cash"), "portal_points": cf.get("points"),
            "name": t["name"][:120]}


BOOKING_RE = re.compile(r"^https://www\.google\.com/travel/flights/booking\?tfs=[A-Za-z0-9_-]{20,1500}"
                        r"(&tfu=[A-Za-z0-9_-]{1,1500})?(&hl=en)?(&gl=[a-z]{2})?(&curr=[A-Z]{3})?$")
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{1,1500}$")


def clean_booking(url: str, s: dict) -> str:
    """Accept any Google Flights booking-page link (signed-in, other locale, Share short link) and rebuild it
    canonically from just its tfs/tfu tokens, so nothing else from the pasted text reaches the agent prompt."""
    import urllib.parse, urllib.request
    url = url.strip()
    if not url:
        return ""
    u = urllib.parse.urlsplit(url)
    if u.scheme == "https" and u.netloc in ("www.google.com", "google.com") and u.path.startswith("/travel/flights/s/"):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        try:
            urllib.request.build_opener(NoRedirect).open(urllib.request.Request(
                "https://www.google.com" + u.path, method="GET", headers={"User-Agent": "Mozilla/5.0"}), timeout=15)
            raise ValueError("that share link didn't redirect; open it and copy the address bar instead")
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location") or ""
            if e.code not in (301, 302, 303, 307, 308) or not loc:
                raise ValueError("couldn't open that share link; open it and copy the address bar instead")
            u = urllib.parse.urlsplit(urllib.parse.urljoin("https://www.google.com/", loc))
    if u.scheme != "https" or u.netloc not in ("www.google.com", "google.com") or not u.path.startswith("/travel/flights"):
        raise ValueError("that isn't a Google Flights link")
    q = urllib.parse.parse_qs(u.query)
    tfs, tfu = (q.get("tfs") or [""])[0], (q.get("tfu") or [""])[0]
    if u.path.rstrip("/") != "/travel/flights/booking":
        raise ValueError("that's a search page link: pick your outbound AND return flight until you reach the page "
                         "listing booking options (Book with ...), then copy that link")
    if not TOKEN_RE.match(tfs) or len(tfs) < 20 or (tfu and not TOKEN_RE.match(tfu)):
        raise ValueError("that booking link is missing its flight details (tfs=...)")
    out = f"https://www.google.com/travel/flights/booking?tfs={tfs}" + (f"&tfu={tfu}" if tfu else "") + "&hl=en" + "".join(f"&{k}={v}" for k, v in seller(s).items())
    assert BOOKING_RE.match(out)
    return out


def seller(s: dict) -> dict:
    """Where they buy, for Google: the country of their home and their currency."""
    land = next((x["iso2"].lower() for x in COUNTRIES if x["iso"] == (s["home"] or {}).get("country_iso")), "us")
    return {"gl": "uk" if land == "gb" else land, "curr": s["currency"]}   # (Google's own code for that one)


WAYS, TYPE_ID = ("plane", "train", "car"), re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
PLACE_RE = re.compile(r"^[^\W\d_][\w .,'\u2019()\-]{1,60}$")


PACK_BAG = {"auto", "personal", "carryon", "checked"}
PACK_LAUNDRY = {"auto", "yes", "no"}


def clean_pack(b: dict) -> dict:
    bag = b.get("bag") if b.get("bag") in PACK_BAG else "auto"
    lau = b.get("laundry") if b.get("laundry") in PACK_LAUNDRY else "auto"
    return {"bag": bag, "extra_ok": bool(b.get("extra_ok")), "laundry": lau, "notes": text(b.get("notes"), 2000, "My notes")}


HOTEL_STATUS = {"new", "liked", "skip", "booked"}


def clean_stays(v, taken=(), have=()) -> list[dict]:
    """[{id, place, check_in, check_out}]: a stay keeps its id (its hotels hang on it), a new one gets one that was never used.
    One that comes without its id is the stay we `have` at that place."""
    if not isinstance(v, list) or len(v) > 8:
        raise ValueError("Up to 8 stays.")
    known, out = set(taken), []
    named = {x.get("id") for x in v if isinstance(x, dict)}
    for x in v:
        pl = clean_places([x.get("place")])
        ci, co = x.get("check_in"), x.get("check_out")
        if not pl or not valid_date(ci) or not valid_date(co) or co <= ci:
            raise ValueError("Each stay needs a place, a check-in and a later check-out.")
        sid = x.get("id")
        if sid is None:
            sid = next((h["id"] for h in have if h["place"].lower() == pl[0].lower() and h["id"] not in named | {o["id"] for o in out}), None)
        if not isinstance(sid, int) or sid not in known or sid in {o["id"] for o in out}:
            sid = max(known | {o["id"] for o in out} | {-1}) + 1
        out.append({"id": sid, "place": pl[0], "check_in": ci, "check_out": co} | ({"own": True} if x.get("own") is True else {}))   # own: at a friend's, their own place, a tent
    return out


def clean_hotel_prefs(b: dict) -> dict:
    style = b.get("style") if b.get("style") in ("any", "budget", "midrange", "boutique", "upscale", "luxury") else "any"
    return {"budget": min(5000, int(money(b.get("budget"), "At most a night") or 0)), "style": style, "notes": text(b.get("notes"), 2000, "Hotel notes")}


def money(v, label: str):
    """"$1,234.50" -> 1234.5; nothing typed -> None; anything else says so."""
    t = re.sub(r"[$\u20ac\u00a3\u00a5,\s]", "", str(v if v is not None else ""))
    if not t:
        return None
    n = num_or_none(t, -0.001)
    if n is None:
        raise ValueError(f"{label}: type a number, like 420.")
    return n


def num_or_none(v, lo=0, hi=10_000_000):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if lo < f <= hi else None


def store_hotels(c, job_id: int, trip_id: int, stay: int, res: dict) -> None:
    """The fresh results of a search. A hotel that's found again keeps its row (they may be typing in its price right now), with the new facts.
    What wasn't found again goes, except what they touched: liked, booked, skipped, or with a price from the site of their points."""
    have = {r["name"].lower(): r["id"] for r in c.execute("SELECT id, name FROM hotels WHERE trip_id=? AND stay=?", (trip_id, stay))}
    job = c.execute("SELECT params FROM jobs WHERE id=?", (job_id,)).fetchone()
    asked = ((json.loads(job["params"] or "{}") if job else {}).get("prefs") or {}).get("must") or []   # (this search may have asked for more than the settings do)
    for h in (res.get("hotels") or [])[:10]:
        name = str(h.get("name") or "").strip()[:120]
        if not name:
            continue
        url = str(h.get("official_url") or "")[:500]
        url = url if re.match(r"^https://", url) else ""
        perks = next((v for k, v in h.items() if k == "card_credit" or str(k).endswith("credit_brand")), "")
        special = next((v for k, v in h.items() if k in ("in_the_edit", "in_collection")), "")
        vals = dict(area=str(h.get("area") or "")[:400], url=url, direct_total=num_or_none(h.get("direct_total_usd")) or num_or_none(h.get("total_usd")),
                    direct_nightly=num_or_none(h.get("direct_nightly_usd")) or num_or_none(h.get("nightly_usd")), cancel=str(h.get("cancellation") or "")[:300],
                    rating=(str(h.get("rating") or "") or (f"{h['rating10']:g}/10" if tp.number(h.get("rating10")) else ""))[:60], edit=special if special in ("yes", "no", "unknown") else "unknown",
                    portal_brand=str(perks or "")[:80], why=str(h.get("why") or "")[:800],
                    notes=str(h.get("price_note") or "")[:400], deals=str(h.get("direct_deals") or "")[:800],
                    kind=h.get("kind") if h.get("kind") in likes.KINDS else "", musts=json.dumps(likes.musts(h, list(likes.MUSTS)) | {"asked": [x for x in likes.MUSTS if x in asked]}), cancel_by=h["cancel_by"][:10] if valid_date(str(h.get("cancel_by") or "")[:10]) else "",
                    sources=json.dumps([{"title": str(x.get("title") or "")[:200], "url": str(x.get("url") or "")[:500]}
                                        for x in (h.get("sources") or []) if isinstance(x, dict) and re.match(r"^https?://", str(x.get("url") or ""))][:5]))
        if name.lower() in have:
            c.execute(f"UPDATE hotels SET {', '.join(k + '=?' for k in vals)}, job_id=?, created=datetime('now') WHERE id=?", [*vals.values(), job_id, have[name.lower()]])
        else:
            have[name.lower()] = c.execute(f"INSERT INTO hotels (trip_id, stay, name, job_id, {', '.join(vals)}) VALUES (?, ?, ?, ?, {', '.join('?' * len(vals))})",
                                           [trip_id, stay, name, job_id, *vals.values()]).lastrowid
    c.execute("DELETE FROM hotels WHERE trip_id=? AND stay=? AND job_id IS NOT ? AND status='new' AND portal_cash IS NULL AND portal_points IS NULL AND portal_note=''",
              (trip_id, stay, job_id))


def clean_places(v) -> list[str]:
    items = v if isinstance(v, list) else [x for x in str(v or "").split(";")]
    out = [str(x).strip() for x in items if str(x).strip()]
    if len(out) > 4 or not all(PLACE_RE.match(x) for x in out):
        raise ValueError("Places: up to 4, like \u201cTurku, Finland\u201d.")
    return out


def gf_link(to: str, out: str, back: str, s: dict, p: dict | None = None) -> str:
    to, frm = (to or "").upper().replace(" ", ""), [x for x in s["home_airports"] if x not in (to or "").upper()]
    if not frm or not AIRPORTS_RE.match(to) or not valid_date(out) or (back and not valid_date(back)):
        return ""
    p = p or s["flights"]
    return gflights.url(frm, to.split(","), out, back or "" if p["way"] != "one_way" else "", adults=p["adults"], max_stops=p["max_stops"], **seller(s))


def jobs_list(limit: int = 40, also=()) -> list[dict]:
    """The newest checks, and the older ones a shown price comes from. What a trip's page shows anyway isn't sent twice."""
    with db() as c:
        out = []
        for r in c.execute(f"SELECT * FROM jobs WHERE id IN (SELECT id FROM jobs ORDER BY id DESC LIMIT ?) OR id IN ({','.join('?' * len(also))}) ORDER BY id DESC",
                           (limit, *also)):
            d = dict(r)
            d["params"] = {k: v for k, v in json.loads(d["params"]).items() if k not in ("last_list", "taste", "visited", "existing")}   # (long, and only for the worker)
            d |= {k: at_home(d[k]) if d[k] else None for k in ("created", "started", "finished")}
            res = json.loads(d["result"]) if d["result"] else None
            if res and d["kind"] in ("prep", "brief", "hotels", "points", "ideas"):
                res = {k: res[k] for k in ("status", "note", "_meta") if k in res} | {"found": len(res.get("hotels") or res.get("ideas") or []), "changed": len(res.get("changes") or [])}
            d["result"] = res
            out.append(d)
        return out


def clean_idea(b: dict) -> dict:
    out = {k: str(b.get(k) or "")[:2000 if k in ("event_summary", "why", "food", "drinks", "getting_there", "neighborhood", "event_dates") else 300] for k in IDEA_TEXT}
    if not out["title"].strip():
        raise ValueError("an idea needs a title")
    out["kind"] = b.get("kind") if b.get("kind") in ("short", "long") else ""
    out["type"] = b.get("type") if TYPE_ID.fullmatch(str(b.get("type") or "")) else ""
    out["way"] = b.get("by") if b.get("by") in WAYS else b.get("way") if b.get("way") in WAYS else ""
    out["way_hours"] = num_or_none(b.get("way_hours"), 0, 100)
    out["but"] = " ".join(str(b.get("but") or "").split())[:1000]
    out["styles"] = json.dumps([x for x in b.get("styles") or [] if x in style.STYLES] if isinstance(b.get("styles"), list) else [])
    out["cost_note"] = " ".join(str(b.get("cost_note") or "").split())[:400]
    for k in ("window_start", "window_end", "fly_out", "fly_back"):
        out[k] = b.get(k) if valid_date(b.get(k)) else ""
    for a, z in ((out["window_start"], out["window_end"]), (out["fly_out"], out["fly_back"])):
        if (a or z) and not trip_days(a or z, z or a):
            raise ValueError("Check the idea's days: the last one can't be before the first, and a trip is at most 200 days.")
    iso = str(b.get("country_iso") or "").upper()
    out["country_iso"] = iso if risk.ISO_RE.match(iso or "x") else ""
    if out["event_url"] and not re.match(r"^https?://", out["event_url"]):
        out["event_url"] = ""
    src = b.get("sources") or []
    out["sources"] = json.dumps([{"title": str(x.get("title") or "")[:200], "url": str(x.get("url") or "")[:500],
                                  "lang": str(x.get("lang") or "")[:10]}
                                 for x in src if isinstance(x, dict) and re.match(r"^https?://", str(x.get("url") or ""))][:12])
    st = b.get("status") or "new"
    out["status"] = st if st in IDEA_STATUS else "new"
    return out | clean_dates(b)


DATE_STATUS = {"official", "fixed", "rule", "open", "cancelled"}


def clean_dates(b: dict) -> dict:
    """When an idea's event is, and how sure that is. "official" needs the page it was read on, and a day; without a day nothing is known yet. What's cancelled has none."""
    url, st = str(b.get("official_url") or "").strip()[:400], b.get("date_status")
    a, z = (b.get(k) if valid_date(b.get(k)) and st != "cancelled" else "" for k in ("event_from", "event_to"))
    z = "" if not a else z if a <= z <= tp.later(a, 90) else a
    url = url if re.match(r"^https://[^\s\"'<>]+$", url) else ""
    st = "" if st not in DATE_STATUS else st if st == "cancelled" else "open" if not a else "rule" if st == "official" and not url else st
    return {"event_from": a, "event_to": z, "date_status": st, "official_url": url, "look_again": b.get("look_again") if valid_date(b.get("look_again")) else "",
            "date_note": " ".join(str(b.get("date_note") or b.get("note") or "").split())[:400]}


def store_dates(c, iid: int, res: dict) -> None:
    """What a look at the organiser's page brought. Only their own page or the city's makes a date official, or cancels it; what was official or cancelled
    stays that, unless such a page says the other. Its address stays too, until there's a newer one of theirs: a blog's is no place to look again."""
    i = c.execute("SELECT * FROM ideas WHERE id=?", (iid,)).fetchone()
    if not i:
        return
    today, st = dt.date.today().isoformat(), res.get("date_status")
    what = " ".join(str(res.get("what") or "").split())
    buy = res.get("tickets") if isinstance(res.get("tickets"), dict) else {}
    sale = f"Tickets go on sale {tp.md(buy['on_sale'])}." if valid_date(buy.get("on_sale")) and buy["on_sale"] > today else ""
    note = " ".join(x for x in (what or str(res.get("note") or ""), sale) if x)
    own = res.get("source_kind") in ("organiser", "city")
    if not own:   # somebody else says so: that's worth a note, no more
        st = {"official": "rule", "cancelled": "open"}.get(st, st)
    v = clean_dates(res | {"date_status": st, "date_note": note, "official_url": res.get("official_url") if own else ""})
    v["official_url"] = v["official_url"] or i["official_url"]
    if i["date_status"] in ("official", "cancelled") and v["date_status"] not in ("official", "cancelled"):
        v = {k: v[k] for k in ("look_again",)}
    elif not v["event_from"] and i["event_from"] and st != "cancelled":   # nothing new: the days worked out before are still the best guess
        v |= {"event_from": i["event_from"], "event_to": i["event_to"], "date_status": i["date_status"] or "open"}
    if v["look_again"] <= today:
        v["look_again"] = ""
    v["dates_checked"] = today
    c.execute(f"UPDATE ideas SET {', '.join(k + '=?' for k in v)} WHERE id=?", [*v.values(), iid])


AIRPORTS_RE = re.compile(r"^[A-Z]{3}(,[A-Z]{3}){0,4}$")


def clean_flight_job(b: dict, s: dict, *nearer) -> dict:
    """The params of a flight check. nearer: what the trip type and the trip want differently; what stands in the form of this search wins."""
    home = ",".join(s["home_airports"][:5])
    if not (b.get("from") or home):
        raise ValueError(NO_HOME)
    own = likes.clean("flights", (b.get("prefs") or {}) | {k: b[k] for k in ("adults", "max_stops") if b.get(k) not in (None, "")})
    prefs = likes.resolve("flights", s["flights"], *nearer, own)
    p = {"from": str(b.get("from") or home).upper().replace(" ", ""),
         "to": str(b.get("to") or "").upper().replace(" ", ""),
         "depart": b.get("depart"), "return": b.get("return") or "",
         "adults": prefs["adults"], "max_stops": 2 if prefs["max_stops"] is None else prefs["max_stops"]}
    if not AIRPORTS_RE.match(p["from"]) or not AIRPORTS_RE.match(p["to"]):
        raise ValueError("Airports are 3-letter codes, like ORD or LHR,LGW.")
    if set(p["from"].split(",")) & set(p["to"].split(",")):
        raise ValueError("From and To have the same airport.")
    if prefs["way"] == "one_way":
        p["return"] = ""
    if not valid_date(p["depart"]) or (p["return"] and not valid_date(p["return"])):
        raise ValueError("Pick the day you leave (and the day you come back).")
    if p["depart"] < dt.date.today().isoformat():
        raise ValueError("The departure day has passed.")
    if p["return"] and p["return"] < p["depart"]:
        raise ValueError("The return is before the departure.")
    if prefs["way"] == "open_jaw":
        from_ = str(b.get("back_from") or "").upper().replace(" ", "")
        if from_ and not AIRPORTS_RE.match(from_):
            raise ValueError("Home from: airports are 3-letter codes, like OPO.")
        if from_ and p["return"]:
            p["back_from"] = from_
        elif (b.get("prefs") or {}).get("way") == "open_jaw":   # they asked for it right now
            raise ValueError("Home from somewhere else: type that airport, and the day you come back.")
        else:
            prefs["way"] = "round"      # nobody said from where: there and back then
    if not p["return"] and prefs["way"] == "round":
        prefs["way"] = "one_way"
    return p | {"prefs": prefs}


JOB_KINDS = {"flights", "hotels", "itinerary", "prep", "brief", "points", "hotelwatch", "eventdate", "ideas"}
NOT_CONNECTED = {"browser": "This looks things up in a browser, and none is connected.",
                 "claude": "This needs Claude, and it isn't connected."}


def flight_levels(c, idea, trip, s: dict) -> list[dict]:
    """What the trip type, and the trip, want differently about flights."""
    if trip:
        t = c.execute("SELECT * FROM trips WHERE id=?", (int(trip),)).fetchone()
        return [type_likes(state_trip(int(trip))["type"], s, "flights"), trip_prefs(t)["flights"]] if t else []
    i = c.execute("SELECT * FROM ideas WHERE id=?", (int(idea),)).fetchone() if idea else None
    return [type_likes(idea_type(dict(i), s["trip_types"]), s, "flights")] if i else []


def type_likes(id_: str, s: dict, kind: str) -> dict:
    return next((x.get(kind) or {} for x in s["trip_types"] if x["id"] == id_), {})


def ideas_params(c, b: dict, s: dict) -> dict:
    """What Claude needs to look for new ideas: the type of trip, the days that suit it (worked out here), where, and what they liked and know already."""
    _, h, trips = load()
    onsite = {planner.parse(r[0]) for r in c.execute("SELECT date FROM onsite_days")} if s["onsite"] else set()
    hol, today, types = off_days(s, h), dt.date.today(), s["trip_types"]
    asked = b.get("windows") if isinstance(b.get("windows"), list) else None
    type_ = next((t for t in types if t["id"] == b.get("type")), None)
    days = []
    if asked is not None:   # these days, as they stand on the page
        for w in asked[:12]:
            if not isinstance(w, dict) or not trip_days(w.get("start"), w.get("end")):
                raise ValueError("Check the days.")
            a, z = planner.parse(w["start"]), planner.parse(w["end"])
            td = planner.travel_days(s, hol, onsite, a, z)
            fly = [w.get(k) if valid_date(w.get(k)) and tp.apart(w[k], td[k]) <= 14 else td[k] for k in ("fly_out", "fly_back")]
            days.append({"start": w["start"], "end": w["end"], "fly_out": fly[0], "fly_back": fly[1], "leave_days": len(planner.trip_workdays(w, hol))})
        if days and not type_:
            fit = planner.fit_type(types, tp.apart(days[0]["fly_out"], days[0]["fly_back"]), days[0]["leave_days"])
            type_ = next((t for t in types if t["id"] == fit), None) or {"id": "other", "name": "Trip", "reach": {"max_hours": None, "where": "any"}, "by": list(WAYS)}
    if not type_:
        raise ValueError("Which kind of trip? Pick one.")
    if asked is None:
        a, z = b.get("from") or "", b.get("to") or ""
        if a and not valid_date(a) or z and not valid_date(z):
            raise ValueError("Pick the days from the calendar.")
        a = max(a or tp.later(today.isoformat(), 1), tp.later(today.isoformat(), 1))
        z = z or tp.later(a, 180)
        if z < a:
            raise ValueError("The last day is before the first.")
        z = min(z, tp.later(a, 400))
        found = [w for w in planner.windows(s, hol, planner.parse(a), planner.parse(z), onsite, [type_ | {"on": True}]) if w["fly_back"] <= z]
        found = [w | {"overlaps": [t["name"] for t in trips if planner.overlap(w, t)]} for w in found]
        best = sorted((w for w in found if not w["overlaps"] and not w["onsite_conflicts"]), key=planner.by_worth)[:12]
        days = [{"start": w["start"], "end": w["end"], "fly_out": w["fly_out"], "fly_back": w["fly_back"], "leave_days": w["workdays"]} for w in sorted(best, key=lambda w: w["start"])]
    if not days:
        raise ValueError(f"No days for \u201c{type_['name']}\u201d in that time. Choose a longer time, or change the trip type.")
    n = b.get("how_many", 3)
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 4:
        raise ValueError("One to four ideas at a time.")
    by = [w for w in WAYS if w in (b.get("by") or type_.get("by") or WAYS)] or list(WAYS)
    if by == ["plane"] and not s["home_airports"]:
        raise ValueError(NO_HOME)
    where = next((x for x in (b.get("land"), type_["reach"]["where"], s["where"]) if x in LANDS and (x != "any" or x == b.get("land"))), "any")   # the search, else the type, else the settings
    if where != "any" and not (s["home"] or {}).get("country_iso"):
        raise ValueError("Domestic or international: say first where you live. More, Home and units.")
    type_ = type_ | {"reach": type_["reach"] | {"where": where}}
    prefs = {k: likes.resolve(k, s[k], type_.get(k), likes.clean(k, (b.get("prefs") or {}).get(k))) for k in ("flights", "stays")}
    rows = [dict(r) for r in c.execute("SELECT title, status, country_iso FROM ideas ORDER BY id DESC LIMIT 200")]
    been = [dict(r) for r in c.execute("SELECT place, country_iso FROM visited ORDER BY place")]
    return {"type": type_, "prefs": prefs, "windows": days, "how_many": n, "where": " ".join(text(b.get("where"), 120, "Where").split()), "by": by,
            "visited": [v["place"] for v in been][:150], "countries": sorted({v["country_iso"] for v in been if v["country_iso"]}), "existing": [r["title"] for r in rows][:120], "taste": person.Person(profile()).learned_text(), "this_time": style.this_time(b.get("this_time"))}


def store_ideas(c, p: dict, res: dict) -> int:
    """New ideas from a look for them. The days are the ones that were asked for, whatever stands in the answer; what's there already isn't added again."""
    s, n = load()[0], 0
    key = lambda t: " ".join(re.findall(r"\w+", str(t).lower()))
    have = {(key(r[0]), r[1]) for r in c.execute("SELECT title, window_start FROM ideas")}
    for i in (res.get("ideas") or [])[:p.get("how_many", 4)]:
        days = p.get("windows") or []
        w = days[i["window"]] if isinstance(i.get("window"), int) and not isinstance(i["window"], bool) and 0 <= i["window"] < len(days) else next((w for w in days if w["start"] == i.get("window_start")), None)
        if not w:
            continue
        way = i.get("by") if i.get("by") in WAYS else p["by"][0]
        against = [str(x) for x in i.get("why_not") or [] if x] if isinstance(i.get("why_not"), list) else []
        i = i | {"but": " ".join(x for x in (str(i.get("but") or "").strip(), f"Flights: {', '.join(against)}." if against else "") if x)}
        row = {k: v for k, v in i.items() if k not in ("status", "kind", "holiday")} | {"type": p["type"]["id"], "by": way, "way_hours": i.get("hours"), "window_start": w["start"], "window_end": w["end"], "fly_out": w["fly_out"], "fly_back": w["fly_back"]}
        try:
            v = clean_idea(row)
        except ValueError:
            continue
        v["fly_into"] = v["fly_into"].upper().replace(" ", "") if way == "plane" else ""
        if not AIRPORTS_RE.match(v["fly_into"]):
            v["fly_into"] = ""
        v["holiday"] = next((h[0] for h in c.execute("SELECT name FROM holidays WHERE date BETWEEN ? AND ? ORDER BY date", (w["start"], w["end"]))), "")
        if (key(v["title"]), v["window_start"]) in have:
            continue
        have.add((key(v["title"]), v["window_start"]))
        iid = c.execute(f"INSERT INTO ideas ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", list(v.values())).lastrowid
        n += 1
        if way == "plane" and v["fly_into"] and worker().get("browser") and s["home_airports"]:
            try:
                make_job(c, {"kind": "flights", "idea_id": iid, "to": v["fly_into"], "depart": w["fly_out"], "return": w["fly_back"], "auto": True})
            except ValueError:   # (from the airport they live at, or forty are waiting: the idea stays without a price)
                pass
    return n


def typed_price(c, b: dict) -> None:
    """A flight price they found themselves, for the days a trip or an idea has now. It's kept like the answer of a check."""
    price = money(b.get("price_usd"), "Price")
    if not price or price <= 0:
        raise ValueError("Type the price you found.")
    stops = b.get("stops") if b.get("stops") in (0, 1, 2) else None
    tid, iid = b.get("trip_id"), b.get("idea_id")
    if tid:
        t = state_trip(int(tid))
        go, back, to = t["away"]["fly_out"], t["away"]["fly_back"], t["fly_into"]
    else:
        i = c.execute("SELECT * FROM ideas WHERE id=?", (int(iid or 0),)).fetchone()
        if not i:
            raise Gone("That idea isn't there any more.")
        go, back, to = i["fly_out"] or i["window_start"], i["fly_back"] or i["window_end"], i["fly_into"]
    if not valid_date(go):
        raise ValueError("It has no days yet. Give it days first.")
    p = {"from": ",".join(load()[0]["home_airports"][:5]), "to": to, "depart": go, "return": back, "adults": 1, "max_stops": 2, "typed": True}
    res = {"status": "ok", "note": "You typed this in.", "typed": True, "options": [{"price_usd": price, "airlines": text(b.get("airlines"), 80, "Airline").strip() or "The price you found", "stops": stops, "summary": ""}]}
    c.execute("INSERT INTO jobs (kind, idea_id, trip_id, params, status, result, started, finished) VALUES ('flights', ?, ?, ?, 'done', ?, datetime('now'), datetime('now'))",
              (None if tid else int(iid), int(tid) if tid else None, json.dumps(p), json.dumps(res)))


def make_job(c, b: dict) -> None:
    """Puts a check in line for the runner, once. Theirs go before the ones the daily re-check asked for (auto)."""
    kind, auto = b.get("kind"), 1 if b.get("auto") else 0
    dead_jobs(c)
    waiting = [dict(r) | {"params": json.loads(r["params"])} for r in c.execute("SELECT id, kind, trip_id, idea_id, params FROM jobs WHERE status IN ('queued','running')")]
    if len(waiting) >= 40:
        raise ValueError("40 checks are waiting already. Try again later.")
    idea = trip = None
    same, s, can = lambda x: True, load()[0], worker()
    needs = "claude" if kind in ("ideas", "prep") or not can.get("claude") else "browser"
    if can and not can.get(needs) and kind in JOB_KINDS:   # (when no worker ever said what it can, the check just waits)
        raise ValueError(NOT_CONNECTED[needs])
    if kind == "flights":
        if b.get("trip_id") and not b.get("to"):   # for a trip: its own days, to where its idea flies
            sv = state_trip(int(b["trip_id"]))
            if not sv["fly_into"]:
                raise ValueError(NO_AIRPORT)
            b = b | {"to": sv["fly_into"], "depart": sv["away"]["fly_out"], "return": sv["away"]["fly_back"]}
        idea, trip = b.get("idea_id"), b.get("trip_id")
        params = clean_flight_job(b, s, *flight_levels(c, idea, trip, s))
        same = lambda x: x["params"] == params
    elif kind in ("hotels", "itinerary", "prep", "brief", "points"):
        t = c.execute("SELECT * FROM trips WHERE id=?", (int(b.get("trip_id") or 0),)).fetchone()
        if not t:
            raise Gone("That trip isn't there any more.")
        trip = t["id"]
        if kind == "hotels":
            st = next((x for x in json.loads(t["stays"] or "[]") if x["id"] == b.get("stay")), None)
            if not st:
                raise ValueError("Add the stay (place and dates) first.")
            if st.get("own"):
                raise ValueError("You sleep at a place of your own there: nothing to search.")
            sv = state_trip(trip)
            prefs = likes.resolve("stays", sv["likes"]["stays"], likes.clean("stays", b.get("prefs")))
            if prefs["kinds"] == ["camping"]:
                raise ValueError("Only camping is chosen, so there's no hotel to search.")
            same = lambda x: x["params"].get("stay") == st["id"]
            hint = c.execute("SELECT neighborhood FROM ideas WHERE id=?", (t["idea_id"],)).fetchone()
            params = {"stay": st["id"], "place": st["place"], "check_in": st["check_in"], "check_out": st["check_out"],
                      "prefs": prefs, "adults": sv["likes"]["flights"]["adults"], "children": sv["likes"]["flights"]["children"],
                      "notes": clean_hotel_prefs(json.loads(t["hotel_prefs"] or "{}"))["notes"], "domestic": sv["domestic"], "area_hint": (hint[0] if hint else "")[:500]}
        elif kind == "itinerary":
            if not BOOKING_RE.match(t["itinerary_url"] or ""):
                raise ValueError("This trip has no link to its exact flights yet.")
            params = {"url": t["itinerary_url"], "label": t["itinerary_label"]}
            same = lambda x: x["params"].get("url") == params["url"]
        elif kind == "prep":
            sv = state_trip(trip)
            params = {"places": trip_places(c, t), "name": t["name"][:120], "fly_out": sv["away"]["fly_out"],
                      "fly_back": sv["away"]["fly_back"], "nights": sv["away"]["nights"],
                      "itinerary": t["itinerary_label"][:300], "domestic": sv["domestic"], "legs": short_legs(sv),
                      "pack": clean_pack(json.loads(t["pack_prefs"] or "{}"))}
            params["counts"] = tp.counts(sv["away"]["nights"], params["pack"]["laundry"], (sv.get("prep") or {}).get("laundry_every"))
            params["last_list"] = tp.told(sv["pack"])
            it = sv.get("itinerary") or {}
            if it.get("lowest_usd"):  # what the tracked fare actually allows (from the weekly check)
                params["fare"] = {k: str(it.get(k) or "")[:700] for k in ("fare_class", "bags", "outbound", "return")} | {
                    "lowest_usd": it.get("lowest_usd"), "direct_usd": it.get("direct_usd")}
        else:
            sv = state_trip(trip)
            params = brief_params(c, t, sv, b) if kind == "brief" else points_params(c, t, sv, b)
        if kind == "brief":
            same = lambda x: (x["params"].get("mode"), x["params"].get("offset")) == (params["mode"], params.get("offset"))
    elif kind == "hotelwatch":
        bk = c.execute("SELECT * FROM bookings WHERE id=? AND kind='hotel'", (int(b.get("booking_id") or 0),)).fetchone()
        if not bk:
            raise Gone("That hotel booking isn't there any more.")
        if not (bk["total_usd"] and valid_date(bk["start"][:10]) and valid_date(bk["end"][:10])):
            raise ValueError("The booking needs the total paid and the check-in and check-out dates.")
        trip = bk["trip_id"]
        same = lambda x: x["params"].get("booking_id") == bk["id"]
        params = {"booking_id": bk["id"], "name": bk["title"], "place": bk["place"], "url": bk["url"],
                  "check_in": bk["start"][:10], "check_out": bk["end"][:10], "booked_total": bk["total_usd"],
                  "notes": bk["notes"][:300]}
    elif kind == "eventdate":   # is the date of an idea's festival official by now?
        i = c.execute("SELECT * FROM ideas WHERE id=?", (int(b.get("idea_id") or 0),)).fetchone()
        if not i:
            raise Gone("That idea isn't there any more.")
        if not i["event_name"]:
            raise ValueError("This idea has no event to look up.")
        idea, same = i["id"], lambda x: x["idea_id"] == i["id"]
        t = c.execute("SELECT id FROM trips WHERE idea_id=? ORDER BY start LIMIT 1", (i["id"],)).fetchone()
        away = state_trip(t["id"])["away"] if t else {"fly_out": i["fly_out"] or i["window_start"], "fly_back": i["fly_back"] or i["window_end"]}
        near = i["event_from"] and away["fly_out"] and abs((dt.date.fromisoformat(i["event_from"]) - dt.date.fromisoformat(away["fly_out"])).days) <= 183   # (the trip may have moved to the next year)
        params = {"event": i["event_name"][:300], "place": i["place"][:300], "year": ((i["event_from"] if near else "") or away["fly_out"] or i["event_from"] or i["window_start"] or dt.date.today().isoformat())[:4],
                  "known_from": i["event_from"], "known_to": i["event_to"], "known_status": i["date_status"], "url": i["official_url"] or i["event_url"], "text": i["event_dates"][:600],
                  "fly_out": away["fly_out"], "fly_back": away["fly_back"]}
    elif kind == "ideas":
        params = ideas_params(c, b, s)
        same = lambda x: (x["params"].get("type", {}).get("id"), x["params"].get("where"), x["params"].get("windows")) == (params["type"]["id"], params["where"], params["windows"])
    else:
        raise ValueError("unknown job kind")
    if any(x["kind"] == kind and x["trip_id"] == trip and same(x) for x in waiting):
        raise ValueError("That check is already waiting.")
    c.execute("INSERT INTO jobs (kind, idea_id, trip_id, params, auto) VALUES (?, ?, ?, ?, ?)", (kind, idea, trip, json.dumps(params), auto))


A_NUMBER = re.compile(r"(_usd|_pct|_f|_c|_mph|_hours|_chance|_min|_every|^odd|^stops|^cents_per_point|^points_roundtrip|^seconds|^lat|^lon|^turns)$")
ROWS = {"options", "hotels", "sellers", "entry", "checklist", "deadlines", "phrases", "places", "changes", "packing", "items", "laundry", "upgrade_options", "sources", "forecast", "local_notes",
        "tastes", "outfits", "dated", "ideas"}
VALUES = {"ids", "on", "closed", "out_flights", "back_flights"}   # lists of plain values; a single one is a list of one


IN_WORDS = {"laundry[]", "upgrade_options[]"}   # rows whose prices are sentences: "about $7 wash + $4.70 dry"
A_PRICE = re.compile(r"^(price|lowest|direct|direct_total|direct_nightly|google_lowest|regular|usual_low|usual_high)_usd$")   # 0 means "not found" here


def tidy(x, name=""):
    """A check's result with the types the page counts on: Claude and web pages had a hand in it."""
    if name in ROWS and not isinstance(x, list):
        return []
    if name in VALUES:
        plain = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) or isinstance(v, str) and v.strip()
        return [v[:80] if isinstance(v, str) else v for v in (x if isinstance(x, list) else [x]) if plain(v)][:60]
    if A_NUMBER.search(name) and isinstance(x, (dict, list, bool)):
        return None
    if isinstance(x, dict):
        return {str(k)[:60]: tidy(v, "" if name in IN_WORDS else str(k)) for k, v in list(x.items())[:200]}
    if isinstance(x, list):
        return [tidy(v, name + "[]") for v in x[:300] if name not in ROWS or isinstance(v, dict) or name in ("checklist", "local_notes")]
    if A_NUMBER.search(name) and x is not None:
        try:
            n = float(re.sub(r"[$,\s]", "", x) if isinstance(x, str) else x)
            return None if n != n or abs(n) > 1e9 or n <= 0 and A_PRICE.match(name) else int(n) if n == int(n) else n
        except (TypeError, ValueError):
            return None
    return x[:20_000] if isinstance(x, str) else x if isinstance(x, (int, float, bool)) or x is None else str(x)


def dead_jobs(c) -> None:
    """Checks nobody is working on any more (the server or the runner restarted in the middle)."""
    old = "status='running' AND started < datetime('now', ?)", (f"-{JOB_MINUTES} minutes",)
    if c.execute("SELECT 1 FROM jobs WHERE " + old[0], old[1]).fetchone():
        c.execute("UPDATE jobs SET status='error', error='It was interrupted (the server restarted). Try again.', finished=datetime('now') WHERE " + old[0], old[1])


def drop_trip(c, tid: int) -> None:
    """A removed trip takes its bookings, hotels and waiting checks with it; its idea can be planned again."""
    t = c.execute("SELECT idea_id FROM trips WHERE id=?", (tid,)).fetchone()
    if not t:
        raise Gone("That trip isn't there any more.")
    c.execute("UPDATE booking_files SET gone=? WHERE gone='' AND booking_id IN (SELECT id FROM bookings WHERE trip_id=?)", (dt.date.today().isoformat(), tid))
    for q in ("DELETE FROM bookings WHERE trip_id=?", "DELETE FROM hotels WHERE trip_id=?",
              "DELETE FROM jobs WHERE trip_id=? AND status='queued'", "DELETE FROM trips WHERE id=?"):
        c.execute(q, (tid,))
    c.execute("UPDATE ideas SET status='liked' WHERE id=? AND status='planned' AND NOT EXISTS (SELECT 1 FROM trips WHERE idea_id=ideas.id)", (t["idea_id"],))


def all_countries(c) -> list[dict]:
    """Every country with its codes; with TravelRisk also how safe it is, and its name for it. Without it, or when it can't be reached: just the countries."""
    try:
        known = {r["iso"]: r for r in risk.countries(c)} if risk.KEY or c.execute("SELECT 1 FROM risk_cache WHERE key LIKE 'countries:%'").fetchone() else {}
    except risk.RiskError:
        known = {}
    rows = [x | {k: v for k, v in known.pop(x["iso"], {}).items() if v is not None} for x in COUNTRIES] + list(known.values())
    return sorted(rows, key=lambda r: r["name"] or "")


def risk_status() -> dict:
    with db() as c:
        return risk.quota(c)


DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def valid_date(s) -> bool:
    if not isinstance(s, str) or not DATE_RE.match(s):
        return False
    try:
        planner.parse(s)
        return True
    except ValueError:
        return False


def trip_days(start, end) -> bool:
    """Can a trip be on these days? In this century, the end not before the start, at most 200 days."""
    return valid_date(start) and valid_date(end) and "2020" <= start and end < "2101" and 0 <= (planner.parse(end) - planner.parse(start)).days < 200


LANDS = ("any", "home_country", "abroad")
BOOL_KEYS = {"land_and_work", "sick", "onsite", "setup_done"}
RANGES = {  # what can be right, so that one typo can't break the app
    "pto_balance": (-500, 5000), "sick_balance": (0, 5000), "pto_per_year": (0, 5000), "sick_per_year": (0, 5000), "pto_cap": (0, 9000), "carry_over": (0, 9000),
    "hours_per_day": (1, 24), "paydays_per_year": (1, 366), "payday_every_days": (1, 366), "reserve_hours": (0, 5000), "plan_year": (2020, 2100)}
WHOLE = {"plan_year", "payday_every_days", "paydays_per_year"}
MAY_BE_EMPTY = {"plan_year", "pto_cap", "carry_over"}   # this year; no limit; all of it goes along to the next year
DATE_KEYS = {"balance_as_of", "sick_reset_date", "payday_anchor"}
DAY_KEYS = {"sick_after": "The day sick time counts from", "leave_reset": "The day your time off starts again"}
CLOCK_KEYS = {"after_work": "After work, from", "earliest_departure": "Not before", "latest_arrival": "Not after"}
CHOICES = {"temp": ("C", "F"), "clock": ("12", "24"), "week_start": ("mon", "sun"), "time_off": ("accrual", "yearly", "unlimited", "none"), "leave_unit": ("days", "hours"), "payday_every": ("", *PAYDAYS), "where": LANDS}
WORDS = {**style.WORDS, "luggage": (1500, "Your bags"), "languages": (200, "Languages"), "booking": (1000, "Where you book"), "leave_name": (30, "What you call it"), "onsite_label": (40, "What you call them")}
LABELS = {"pto_balance": "Time off left", "sick_balance": "Sick time left", "pto_per_year": "Time off a year", "sick_per_year": "Sick time a year",
          "pto_cap": "The most it can be", "carry_over": "What goes along to the next year", "hours_per_day": "Hours per workday", "paydays_per_year": "Paydays a year", "plan_year": "Plan year",
          "reserve_hours": "What you want to keep", "balance_as_of": "As of", "sick_reset_date": "The day sick time starts again", "payday_anchor": "A payday"}
TIME = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


def clean_settings(body: dict) -> dict:
    out = {}
    for k, v in body.items():
        name = LABELS.get(k, k)
        if k in BOOL_KEYS:
            out[k] = v in (True, "true", "1", 1, "on")
        elif k == "wfh_travel":   # the switch from before there was a time for it
            if "after_work" not in body:
                out["after_work"] = DEFAULT_SETTINGS["after_work"] if v in (True, "true", "1", 1, "on") else ""
        elif k in RANGES:
            lo, hi = RANGES[k]
            if v in (None, ""):
                if k not in MAY_BE_EMPTY:
                    raise ValueError(f"{name}: type a number.")
                out[k] = None
                continue
            try:
                n = float(str(v).replace(",", ""))
            except ValueError:
                raise ValueError(f"{name}: type a number.") from None
            if not lo <= n <= hi:
                raise ValueError(f"{name}: a number from {lo:,.0f} to {hi:,.0f}.")
            out[k] = int(n) if k in WHOLE else n
        elif k in DATE_KEYS:
            if k == "sick_reset_date" and not v:
                out[k] = ""
                continue
            if not valid_date(v) or not 2020 <= int(v[:4]) <= 2100:
                raise ValueError(f"{name}: pick a date.")
            out[k] = v
        elif k in DAY_KEYS:
            if (v or k == "leave_reset") and not valid_date(f"2028-{v}"):
                raise ValueError(f"{DAY_KEYS[k]}: a month and a day, like 04-01.")
            out[k] = v or ""
        elif k in CLOCK_KEYS:
            if v and not TIME.fullmatch(str(v)):
                raise ValueError(f"{CLOCK_KEYS[k]}: a time like 17:30, or leave it empty.")
            out[k] = v or ""
        elif k in CHOICES:
            if v not in CHOICES[k]:
                raise ValueError(f"{name}: pick one of the list.")
            out[k] = v
            if k == "payday_every" and v:
                out["payday_every_days"], out["paydays_per_year"] = PAYDAYS[v]
        elif k in WORDS:
            out[k] = text(v, *WORDS[k]).strip() or (DEFAULT_SETTINGS[k] if k in ("leave_name", "onsite_label") else "")
        elif k == "passport_expires":
            if v and not valid_date(v):
                raise ValueError("Passport expires: pick a date, or leave it empty.")
            out[k] = v or ""
        elif k == "passport_country":
            out[k] = land(v)
        elif k == "currency":
            if not re.fullmatch(r"[A-Z]{3}", str(v)):
                raise ValueError("Currency: three letters, like EUR.")
            out[k] = v
        elif k == "payday_overrides":
            if not all(valid_date(a) and valid_date(b) for a, b in v.items()):
                raise ValueError("payday_overrides must map dates to dates")
            out[k] = v
        elif k == "home_airports":
            v = [x for x in (v if isinstance(v, list) else re.split(r"[\s,;]+", str(v or ""))) if x]
            codes = list(dict.fromkeys(str(x).strip().upper() for x in v))
            if len(codes) > 5 or not all(re.fullmatch(r"[A-Z]{3}", x) for x in codes):
                raise ValueError("Airports: up to 5 codes of 3 letters, like ORD, MDW.")
            out[k] = codes
        elif k == "airport_minutes":
            if not isinstance(v, dict) or not all(re.fullmatch(r"[A-Z]{3}", str(a)) and tp.number(m) and 5 <= m <= 300 for a, m in v.items()):
                raise ValueError("Minutes to the airport: a number from 5 to 300.")
            out[k] = {a: int(m) for a, m in list(v.items())[:10]}
        elif k == "home":
            out[k] = clean_home(v)
        elif k == "style":
            out[k] = style.clean(v)
        elif k == "unlearned":
            out[k] = [str(x)[:300] for x in v if isinstance(x, str)][-500:] if isinstance(v, list) else []
        elif k in ("flights", "stays"):
            out[k] = likes.clean(k, v, whole=True)
        elif k == "workdays":
            if not isinstance(v, list) or not all(isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 6 for d in v):
                raise ValueError("Pick the days you work.")
            out[k] = sorted(set(v))
        elif k == "avoid":
            out[k] = clean_avoid(v)
        elif k == "holiday_country":
            out[k] = v if re.fullmatch(r"[A-Z]{2}", str(v or "")) else ""
        elif k == "holiday_region":
            out[k] = v if re.fullmatch(r"[A-Z]{2}-[A-Z0-9]{1,3}", str(v or "")) else ""
        elif k == "points":
            v = v if isinstance(v, dict) else {}
            n = money(v.get("balance"), "Points balance")
            out[k] = {"program": text(v.get("program"), 80, "Program").strip(), "card": text(v.get("card"), 120, "Card").strip(), "balance": int(n) if n is not None else None,
                      "credits": text(v.get("credits"), 500, "Credits").strip()}
    return out


def land(v) -> str:
    """A country as the three letters the app uses; "" stays that."""
    if not v:
        return ""
    if str(v).upper() not in ISO3:
        raise ValueError("Pick the country from the list.")
    return ISO3[str(v).upper()]


def clean_home(v) -> dict | None:
    """Where they live: found by the city search, or typed in."""
    if not v:
        return None
    name, tz = " ".join(text(v.get("name"), 100, "City").split()), str(v.get("tz") or "")
    if not name:
        raise ValueError("Which city do you live in?")
    if not tp.zone(tz):
        raise ValueError("Time zone: pick one from the list, like Europe/London.")
    at = {k: v.get(k) if v.get(k) not in ("", None) else None for k in ("lat", "lon")}
    for k, most in (("lat", 90), ("lon", 180)):
        try:
            at[k] = None if at[k] is None else round(float(at[k]), 4)
        except (TypeError, ValueError):
            raise ValueError("Latitude and longitude are numbers, like 51.5 and -0.1.") from None
        if at[k] is not None and not abs(at[k]) <= most:
            raise ValueError("Latitude and longitude are numbers, like 51.5 and -0.1.")
    return {"name": name, "lat": at["lat"], "lon": at["lon"], "tz": tz, "country_iso": land(v.get("country_iso"))}


def clean_avoid(v) -> list[dict]:
    """[{from, to, why}]: days nobody should suggest a trip on. "05-01" is every year, "2027-05-01" only that one."""
    if not isinstance(v, list) or len(v) > 30:
        raise ValueError("Up to 30 times to avoid.")
    out = []
    for x in v:
        a, z = str(x.get("from") or ""), str(x.get("to") or x.get("from") or "")
        yearly = len(a) == 5
        if len(a) != len(z) or not all(valid_date("2028-" + d if yearly else d) for d in (a, z)) or not yearly and z < a:
            raise ValueError("Days to avoid: pick the first and the last one.")
        out.append({"from": a, "to": z, "why": text(x.get("why"), 120, "Why").strip()})
    return out


def clean_types(v) -> list[dict]:
    """The trip types, in their order. A new one gets an id from its name; an id stays, because trips and ideas know their type by it."""
    if not isinstance(v, list) or not 1 <= len(v) <= 20:
        raise ValueError("Keep at least one trip type, and at most 20.")
    out, ids = [], {str(x.get("id")) for x in v if isinstance(x, dict) and x.get("id")}
    for x in v:
        name = " ".join(text(x.get("name"), 40, "Name").split())
        if not name:
            raise ValueError("Give the trip type a name.")

        def whole(k, lo, hi, label, empty=False):
            n = x.get(k)
            if n in (None, "") and empty:
                return None
            try:
                n = float(str(n).replace(",", "."))
            except ValueError:
                n = -1
            if n != int(n) or not lo <= n <= hi:
                raise ValueError(f"{name}, {label}: a whole number from {lo} to {hi}.")
            return int(n)

        a, z = whole("nights_min", 0, 199, "nights"), whole("nights_max", 0, 199, "nights")
        if z < a:
            raise ValueError(f"{name}: the longest can't be shorter than the shortest.")
        reach = x.get("reach") if isinstance(x.get("reach"), dict) else {}
        hours = num_or_none(reach.get("max_hours"), 0, 60)
        if reach.get("max_hours") not in (None, "") and hours is None:
            raise ValueError(f"{name}, hours on the way: a number from 1 to 60, or empty.")
        by = [w for w in WAYS if w in (x.get("by") or [])]
        if not by:
            raise ValueError(f"{name}: how do you get there? Pick at least one.")
        id_ = str(x.get("id") or "")
        if not TYPE_ID.fullmatch(id_) or id_ in {o["id"] for o in out} or id_ == "other":
            base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "trip"
            base = "trip" if base == "other" else base
            id_ = next(y for y in (base, *(f"{base}-{n}" for n in range(2, 60))) if y not in ids and y not in {o["id"] for o in out})
        out.append({"id": id_, "name": name, "on": x.get("on") is not False, "nights_min": a, "nights_max": z, "max_leave": whole("max_leave", 0, 99, "days off taken"),
                    "only_holidays": x.get("only_holidays") is True, "start_days": sorted({d for d in x.get("start_days") or [] if isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 6}),
                    "reach": {"max_hours": hours, "where": reach.get("where") if reach.get("where") in LANDS else "any"}, "by": by,
                    "flights": likes.clean("flights", x.get("flights")), "stays": likes.clean("stays", x.get("stays")),
                    "per_year": whole("per_year", 1, 60, "trips a year", True) if x.get("per_year") not in (0, "0") else None})
    return out


TRIP_FIELDS = ("name", "start", "end", "use_sick", "notes", "country_iso", "city", "fly_out", "fly_back", "type", "way")


def clean_trip(b: dict) -> tuple:
    if not (valid_date(b.get("start")) and valid_date(b.get("end"))):
        raise ValueError("Pick the first and the last day off.")
    if b["end"] < b["start"]:
        raise ValueError("The last day off is before the first.")
    a, z = planner.parse(b["start"]), planner.parse(b["end"])
    if not (2020 <= a.year and z.year <= 2100 and (z - a).days < 200):
        raise ValueError("Check the dates: a trip is at most 200 days.")
    iso = str(b.get("country_iso") or "").upper()
    if iso and not risk.ISO_RE.match(iso):
        raise ValueError("Pick the country from the list.")
    fly = []
    for k, near, name in (("fly_out", a, "fly out"), ("fly_back", z, "fly back")):
        v = str(b.get(k) or "")
        if v and (not valid_date(v) or abs((planner.parse(v) - near).days) > 14):
            raise ValueError(f"Check the day you {name}: it should be close to your days off.")
        fly.append(v)
    if all(fly) and fly[1] < fly[0]:
        raise ValueError("You'd fly back before you fly out.")
    return (text(b.get("name"), 300, "Name").strip() or "Trip", b["start"], b["end"],
            1 if b.get("use_sick", True) else 0, text(b.get("notes"), 60_000, "Notes"),
            iso, " ".join(text(b.get("city"), 120, "City").split()), *fly, b["type"] if TYPE_ID.fullmatch(str(b.get("type") or "")) else "", b["way"] if b.get("way") in WAYS else "")


ONE_ROW = {  # lists that are changed one row at a time: an old page can't wipe what another device added
    "holidays": ("date", lambda b: (b["date"], text(b.get("name"), 120, "Name") or "Holiday"), "INSERT OR REPLACE INTO holidays (date, name) VALUES (?, ?)"),
    "onsite": ("date", lambda b: (b["date"], text(b.get("note"), 500, "Why")), "INSERT OR REPLACE INTO onsite_days (date, note) VALUES (?, ?)"),
    "visited": ("id", lambda b: clean_visited(b), "INSERT INTO visited (place, country_iso, visits, last_visit, notes) VALUES (?, ?, ?, ?, ?)"),
}
TABLES = {"holidays": "holidays", "onsite": "onsite_days", "visited": "visited"}


def clean_visited(b: dict) -> tuple:
    place, iso = text(b.get("place"), 120, "Place").strip(), str(b.get("country_iso") or "").upper()
    if not place:
        raise ValueError("Which place?")
    if iso and not risk.ISO_RE.match(iso):
        raise ValueError("Pick the country from the list.")
    return (place, iso, max(1, min(999, int(b.get("visits") or 1))), text(b.get("last_visit"), 30, "Last visit"), text(b.get("notes"), 2000, "Notes"))


def this_machine() -> set:
    """Where a request from this machine comes from: from here, or (through the port of the container) from the gateway of the container's network."""
    here = {"127.0.0.1", "::1"}
    try:
        routes = [x.split() for x in Path("/proc/net/route").read_text().splitlines()[1:]]
        return here | {".".join(str(n) for n in reversed(bytes.fromhex(r[2]))) for r in routes if r[1] == "00000000"}
    except (OSError, ValueError, IndexError):
        return here


def a_number(s: str) -> float:
    """NaN and 1e400 aren't numbers for a browser: with one of them stored it couldn't read any of the data."""
    n = float(s)
    if n - n != 0:
        raise ValueError
    return n


MARKS = {"place": {"been", "loved", "no"}, "taste": {"had"}}   # what they say about a place, and the dishes they had


def pack_lines(c, tid: int) -> list[dict]:
    """The lines of the newest packing list: [{"item", "ids"}]."""
    r = c.execute("SELECT result FROM jobs WHERE trip_id=? AND kind='prep' AND status='done' AND result!='' ORDER BY id DESC LIMIT 1", (tid,)).fetchone()
    return [{"item": str(i.get("item") or "").strip(), "ids": tp.closet_ids(i)} for cat in (json.loads(r[0]) if r else {}).get("packing") or [] for i in cat.get("items") or []]


def land_of(c, city: str, t) -> str:
    """The country (EST) a place of a trip is in: the one of the stay in that city, else where the map found the city, else the trip's."""
    land = tp.plain(tasks.land_name(city, city_names(t, c), tasks.on_the_map(c)))
    return next((iso for iso, name in countries(c).items() if tp.plain(name) == land), t["country_iso"])


def known_places() -> list[dict]:
    """What the timeline may call a spot: the hotels, bookings and guide places of their trips that have a point on the map."""
    out = []
    for t in json.loads(state_json()[0])["trips"]:
        for x in [*((t.get("brief") or {}).get("places") or []), *(t.get("bookings") or []), *(t.get("stays") or [])]:
            n, la, lo = x.get("name") or x.get("title") or x.get("place"), x.get("lat"), x.get("lon")
            if n and timeline.number(la, -90, 90) and timeline.number(lo, -180, 180):
                out.append({"name": str(n), "lat": la, "lon": lo})
    return out


PHOTOS = {"out": 0.0, "looked": 0.0}    # when a look at the photos was handed to the worker; when it was last asked whether one is due


def photos_due() -> dict | None:
    """The next look at their Immich, with what the trip's guide has, so that a dish of it gets its name. At most one at a time (an hour without an answer: again)."""
    d = immich.load()
    if not d.get("key") or time.time() - PHOTOS["out"] < 3600 or not d.get("asked") and time.time() - PHOTOS["looked"] < 300:
        return None
    PHOTOS["looked"] = time.time()
    s = json.loads(state_json()[0])
    task = immich.due(d, s["trips"], dt.datetime.now(dt.timezone.utc), lambda t: tp.zone(t.get("tz")))
    if not task:
        return None
    PHOTOS["out"] = time.time()
    t = next((x for x in s["trips"] if x["id"] == task["trip"]), None)
    b = (t or {}).get("brief") or {}
    with db() as c:
        lands = countries(c)
    guide = {"iso": t["country_iso"], "city": tasks.first_city(t["city"]), "where": ", ".join(x for x in (tasks.first_city(t["city"]), lands.get(t["country_iso"], "")) if x), "tastes": [str(x.get("name")) for x in b.get("tastes") or []],
             "places": [{k: x.get(k) for k in ("name", "kind", "city", "lat", "lon")} for x in b.get("places") or []]} if t else {}
    return task | {"url": d["url"], "key": d["key"], "ai": d.get("ai") or "local", "guide": guide, "isos": {tp.plain(n): i for i, n in lands.items()} | {tp.plain(x["name"]): x["iso"] for x in COUNTRIES}}


def answer_finds(c, b: dict) -> None:
    """Yes or no to what their photos show. A yes to something of a trip's guide, from the days of that trip, ticks it there too."""
    rows = b.get("answers")
    finds.answer(c, rows, dt.datetime.now(tp.zone(HOME_TZ)).strftime("%Y-%m-%d %H:%M"), countries(c))
    ids = [a["id"] for a in rows if isinstance(a, dict) and a.get("yes") is True and isinstance(a.get("id"), int)]
    said = [dict(r) for i in ids for r in c.execute("SELECT * FROM finds WHERE id=?", (i,))]
    for t in c.execute("SELECT * FROM trips").fetchall() if said else []:
        here = [f for f in said if (t["fly_out"] or t["start"]) <= f["last"] <= (t["fly_back"] or t["end"])]
        r = here and c.execute("SELECT result FROM jobs WHERE trip_id=? AND kind='brief' AND status='done' AND json_extract(params, '$.mode')='initial' AND result!='' ORDER BY id DESC LIMIT 1", (t["id"],)).fetchone()
        if not r:
            continue
        brief = json.loads(r[0])
        for f in here:
            which = "taste" if f["kind"] in ("dish", "drink") else "place"
            x = next((x for x in brief.get("tastes" if which == "taste" else "places") or [] if isinstance(x, dict) and same_thing({"item": str(x.get("name"))}, {"item": f["name"]})), None)
            if x and not c.execute("SELECT 1 FROM marks WHERE trip_id=? AND list=? AND item=?", (t["id"], which, str(x["name"]))).fetchone():     # (what they said about it themselves stays)
                mark_places(c, t, {"list": which, "items": [{"item": str(x["name"]), "qty": "been", "done": True}]})


def mark_places(c, t, b: dict) -> None:
    """Been, loved, not for me; had it. Kept with what the guide says about it now, because it outlives the guide and the trip."""
    which = b["list"]
    if not isinstance(b.get("items"), list):
        raise ValueError("unknown list")
    r = c.execute("SELECT result FROM jobs WHERE trip_id=? AND kind='brief' AND status='done' AND json_extract(params, '$.mode')='initial' AND result!='' "
                  "ORDER BY id DESC LIMIT 1", (t["id"],)).fetchone()
    brief = json.loads(r[0]) if r else {}
    rows = lambda k: [x for x in brief.get(k) or [] if isinstance(x, dict)]
    guide, names = {str(x.get("name")): x for x in rows("places" if which == "place" else "tastes")}, city_names(t, c)
    for i in b["items"][:300]:
        item, value = str(i.get("item") or "").strip()[:200], str(i.get("qty") or "") if which == "place" else "had"
        if not item:
            continue
        for (old,) in c.execute("SELECT item FROM marks WHERE trip_id=? AND list=?", (t["id"], which)).fetchall():
            if old == item or old not in guide and same_thing({"item": old}, {"item": item}):   # (an older guide wrote it a little differently)
                c.execute("DELETE FROM marks WHERE trip_id=? AND list=? AND item=?", (t["id"], which, old))
        if not i.get("done", True):
            continue
        if value not in MARKS[which]:
            raise ValueError("Been, loved or not for me: pick one.")
        x = guide.get(item) or {}
        city = str(x.get("city") or t["city"] or "")[:80] if which == "place" else tasks.dish_city(x, rows("places"), names)[:80]   # (a dish: where the guide says to have it)
        c.execute("INSERT INTO marks (trip_id, list, item, value, at, kind, local, city, country_iso) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                  (t["id"], which, item, value, dt.datetime.now(tp.zone(HOME_TZ)).strftime("%Y-%m-%d %H:%M"), str(x.get("kind") or "")[:20],
                   str(x.get("local") or "")[:120], city, land_of(c, city, t)))


def move_trip(c, t, b: dict, save) -> None:
    """A trip to other days, with what they ticked to go along: stays, reminders, bookings. All at once; the same with -days takes it back, and the same
    once more changes nothing."""
    n = b.get("days")
    if not isinstance(n, int) or isinstance(n, bool) or not 0 < abs(n) <= 400:
        raise ValueError("How many days does it move?")
    shift = lambda d: tp.later(d, n) + d[10:] if tp.is_day(d) else d
    to = b.get("trip") if isinstance(b.get("trip"), dict) else {}
    new = dict(zip(TRIP_FIELDS, clean_trip({k: t[k] for k in TRIP_FIELDS} | {k: to[k] for k in ("start", "end", "fly_out", "fly_back") if k in to})))
    if to and all(new[k] == t[k] for k in ("start", "end", "fly_out", "fly_back")):   # it's there already: a second tap, another phone, or the answer got lost
        return
    save(**new)
    ids, stays = set(b.get("stays") or []), json.loads(t["stays"] or "[]")
    ticks, mine, keys = json.loads(t["ticks"] or "{}"), json.loads(t["my_deadlines"] or "[]"), set(b.get("reminders") or [])
    done = ticks.get("deadline") or []
    for x in mine:
        key = f"mine|{x.get('date')}|{str(x.get('item') or '').strip()[:80]}"
        if key in keys:
            x["date"] = shift(x["date"])
            for d in done:   # what's ticked stays ticked
                if d["item"] == key:
                    d["item"] = f"mine|{x['date']}|{key.split('|', 2)[2]}"
    for r in c.execute("SELECT * FROM bookings WHERE trip_id=?", (t["id"],)).fetchall():
        if r["id"] in set(b.get("bookings") or []):
            c.execute("UPDATE bookings SET start=?, end=?, cancel_by=? WHERE id=?", (shift(r["start"]), shift(r["end"]), shift(r["cancel_by"]), r["id"]))
            for d in done:
                if d["item"].startswith(f"cancel|{r['cancel_by'][:10]}|") and (r["title"] or r["kind"])[:30] in d["item"]:
                    d["item"] = "|".join(["cancel", shift(r["cancel_by"][:10]), d["item"].split("|", 2)[2]])
    hidden = [k if k.startswith("passport") else re.sub(r"\d{4}-\d\d-\d\d", lambda m: shift(m[0]), k) for k in json.loads(t["gaps_hidden"] or "[]")]
    save(stays=json.dumps([x | {"check_in": shift(x["check_in"]), "check_out": shift(x["check_out"])} if x["id"] in ids else x for x in stays]),
         my_deadlines=json.dumps(mine), ticks=json.dumps(ticks), gaps_hidden=json.dumps(hidden))


def on_trip(trips: list[dict], now: dt.datetime) -> dict:
    """Where they are right now, for the morning at the wardrobe: from the landing of the flight out until the flight home leaves. When those times
    aren't known, from the day after flying out through the day of flying back."""
    for t in trips:
        there, home = tp.way_there(t["legs"]), tp.way_home(t["legs"])
        a, z = t["away"]["fly_out"], t["away"]["fly_back"]
        if not t["fly_out"]:   # only suggested: then the flight knows it better
            a = next((x["date"] for x in tp.on_the_way(t["legs"], "out")), a)
        if not t["fly_back"]:
            z = next((x["lands"] or x["date"] for x in reversed(tp.on_the_way(t["legs"], "back"))), z)
        here = now.astimezone(tp.zone(t["tz"]) or now.tzinfo).date().isoformat()
        came = now >= dt.datetime.fromisoformat(there["arrive_at"]) if there.get("arrive_at") else here > a
        left = now >= dt.datetime.fromisoformat(home["depart_at"]) if home.get("depart_at") else here > z
        if not came or left:
            continue
        names = city_names(t)
        with db() as c:
            where = tp.bases(t, names, tasks.facts(c)["cities"])
        at = tp.base_on(where, here)
        here = now.astimezone(tp.zone(at.get("tz")) or now.tzinfo).date().isoformat()
        lines = [i for g in (t["pack"] or {}).get("groups") or [] for i in g["items"] if i["ids"]]
        ticked = [i for i in lines if i["done"]]
        return {"trip": t["id"], "name": at.get("city") or tasks.first_city(t["city"]), "lat": at.get("lat"), "lon": at.get("lon"), "tz": at.get("tz"),
                "from": there.get("lands") or tp.later(a, 1), "to": home.get("date") or z, "day": tp.apart(a, here) + 1, "days": tp.apart(a, z) + 1,
                "items": list(dict.fromkeys(n for i in ticked or lines for n in i["ids"])), "ticked": bool(ticked)}
    return {"trip": None}


def came_home(c, tid: int, today: str) -> dict:
    """The day after a trip its cities are places they've been to: one more visit, or a new place. Once for each trip."""
    t = c.execute("SELECT * FROM trips WHERE id=?", (tid,)).fetchone()
    if not t:
        raise Gone("That trip isn't there any more.")
    if t["home_done"]:
        return {"added": [], "again": True}
    end = t["fly_back"] or t["end"]
    if end >= today:
        raise ValueError("They aren't back yet.")
    cities = [s["place"] for s in json.loads(t["stays"] or "[]")] or [x for x in [tasks.first_city(t["city"])] if x]
    added = []
    for name, full in {tp.city(x): x for x in cities}.items():
        iso = land_of(c, full, t)
        names = lambda v: {tp.plain(tp.city(x)) for x in re.split(r"[(),/]", v["place"])}   # "Bombay (Mumbai)" is both
        was = next((v for v in c.execute("SELECT * FROM visited").fetchall() if v["country_iso"] in (iso, "") and tp.plain(name) in names(v)), None)
        if was:
            c.execute("UPDATE visited SET visits=visits+1, last_visit=? WHERE id=?", (end[:7], was["id"]))
        else:
            c.execute("INSERT INTO visited (place, country_iso, visits, last_visit, notes) VALUES (?, ?, 1, ?, '')", (name[:80], iso, end[:7]))
        added.append(name)
    c.execute("UPDATE trips SET home_done=1 WHERE id=?", (tid,))
    return {"added": added, "again": False}


def fill_dates(c, b: dict) -> int:
    """The dates of the ideas there were before the app kept them, read once from their texts. An idea that was looked up since stays as it is."""
    n = 0
    for i in b.get("ideas") or []:
        if isinstance(i, dict) and isinstance(i.get("id"), int):
            v = clean_dates(i)
            n += c.execute(f"UPDATE ideas SET {', '.join(k + '=?' for k in v)} WHERE id=? AND dates_checked=''", [*v.values(), i["id"]]).rowcount
    return n


class H(BaseHTTPRequestHandler):
    server_version = "roam/1"
    timeout = 30   # a phone that went away in the middle doesn't keep its connection

    def log_message(self, fmt, *args):
        path = getattr(self, "path", "").split("?")[0]   # (nothing, or something else than HTTP, came in: there is no path) What's behind the ? may be the name of a ticket, or something they shared into the app: that's nobody's business
        if not path.startswith(("/healthz", "/api/runner/next", "/api/runner/todo")):
            sys.stderr.write("%s %s\n" % (getattr(self, "command", "") or fmt % args, path))

    def send(self, code: int, body, ctype="application/json", zipped: bytes | None = None, head: dict | None = None, tag: str = ""):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        tag = tag or (tag_of(data) if code == 200 and self.command == "GET" else "")   # what it says, as a number: who has that already isn't sent it once more
        head = {"Cache-Control": "no-store", "Vary": "Accept-Encoding"} | ({"ETag": f'W/"{tag}"'} if tag else {}) | (head or {})
        if tag and self.command == "GET" and tag in (self.headers.get("If-None-Match") or ""):
            self.send_response(304)
            for k, v in head.items():
                self.send_header(k, v)
            return self.end_headers()
        small = "gzip" in (self.headers.get("Accept-Encoding") or "") and len(data) > 1500 and ctype.startswith(("text/", "application/json", "image/svg"))
        if small:
            data = zipped or gzip.compress(data, 5)
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in head.items():
            self.send_header(k, v)
        if small:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        self.wfile.write(data)

    def sent(self, most: int, sorry: str) -> bytes:
        """What was sent, read once and before anything is locked. Too much is read and thrown away: who is still sending doesn't hear the answer."""
        if self.raw is None:
            if self.headers.get("Transfer-Encoding"):   # (without a length it would look like nothing was sent)
                raise ValueError("That didn't arrive in one piece. Try again.")
            n = self.headers.get("Content-Length") or "0"
            n = int(n) if n.isdigit() else 0
            if n > most:
                left = min(n, 40_000_000)
                while left > 0 and (got := self.rfile.read(min(65_536, left))):
                    left -= len(got)
                raise ValueError(sorry)
            self.raw = self.rfile.read(n) if n > 0 else b""
            if len(self.raw) < n:
                raise ValueError("That didn't arrive in one piece. Try again.")
        return self.raw

    def body(self):
        """The same as JSON."""
        raw = self.sent(1_000_000, "That's too much text.")   # (60,000 characters of notes can be 240,000 bytes, and more when a script writes them as \u0101)
        try:
            return json.loads(raw or b"{}", parse_float=a_number, parse_constant=a_number)
        except ValueError:
            raise ValueError("That didn't arrive in one piece. Try again.") from None

    def answer(self, fn):
        """Every request gets an answer, also when something goes wrong."""
        self.raw = None
        try:
            if not gate.lets_in(self):
                return None
            try:
                return fn(self.path.split("?")[0]) if self.has_key() else self.no_key()
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                raise
            except Gone as e:
                return self.send(404, {"error": str(e)})
            except Changed as e:
                return self.send(409, {"error": str(e)})
            except KeyError as e:
                return self.send(400, {"error": f"{e.args[0]} is missing."})
            except ValueError as e:
                return self.send(400, {"error": str(e) or "That can't be saved like this."})
            except RecursionError:
                return self.send(400, {"error": "That can't be saved like this."})
            except (TypeError, AttributeError):
                traceback.print_exc()
                return self.send(400, {"error": "That can't be saved like this."})
            except Exception:
                traceback.print_exc()
                return self.send(500, {"error": "Something went wrong on the server. Try again."})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True   # nobody is listening any more

    def has_key(self) -> bool:
        """Once there's a key next to the database, a change that comes straight to the port of this machine has to bring it. The real jobs have it; a test, or an
        old copy of a job that only knows the address, can't change anything here. What comes through the proxy is behind the login."""
        f = Path(DB_PATH).parent / "runner.key"
        if not gate.by_proxy():   # a browser that's signed in is them (the gate let nobody else in)
            return self.command == "GET" or gate.signed_in(self) or self.brings_key()
        return not f.exists() or self.command == "GET" or bool(self.headers.get("X-Forwarded-For")) or hmac.compare_digest((self.headers.get("X-Runner-Key") or "").encode(), f.read_text().strip().encode())

    def brings_key(self) -> bool:
        """The worker comes from a container of its own, so its address says nothing: the key does. Without a key next to the database nobody has it."""
        try:
            key = (Path(DB_PATH).parent / "runner.key").read_text().strip()
        except OSError:
            return False
        return bool(key) and hmac.compare_digest((self.headers.get("X-Runner-Key") or "").encode(), key.encode())

    def no_key(self):
        n = self.headers.get("Content-Length") or "0"
        left = min(int(n) if n.isdigit() else 0, 40_000_000)
        while left > 0 and (got := self.rfile.read(min(65_536, left))):   # (who is still sending doesn't hear the answer)
            left -= len(got)
        self.close_connection = True
        return self.send(403, {"error": "Changes that come this way need the key of the jobs."})

    def do_GET(self): self.answer(self.get)
    def do_PUT(self): self.answer(self.put)
    def do_POST(self): self.answer(self.post)
    def do_DELETE(self): self.answer(self.delete)

    def write(self, fn):
        """Runs fn(connection, body): all of it or nothing. Answers with the new data, as the page needs it."""
        if (self.headers.get("Origin") or self.headers.get("Sec-Fetch-Site")) and not self.headers.get("X-Page"):   # a browser with a page from before
            raise ValueError("The app was updated. Load this page again, then do that once more.")
        global CHANGES
        b = self.body()
        with LOCK, db() as c:
            fn(c, b)
        CHANGES += 1
        return self.send_state()

    def send_state(self):
        """The page's data; only what changed for a page that says which one it has (X-Have: its ETag). On the way every tick would cost 140 KB."""
        plain, zipped, tag = state_json()
        have = re.search(r"[0-9a-f]{16}", self.headers.get("X-Have") or "")
        old = BEFORE.get(have[0]) if have else None
        if old:
            changed = {"set": {}, "del": []} if have[0] == tag else patch(json.loads(old), json.loads(plain))
            less = json.dumps({"since": self.headers["X-Have"], "patch": changed}).encode()
            if len(less) < len(plain) // 4:
                plain, zipped = less, None
        return self.send(200, plain, zipped=zipped, head={"X-Version": page_version()}, tag=tag)

    def get(self, p):
        if p == "/healthz":
            with db() as c:
                c.execute("SELECT 1 FROM trips LIMIT 1").fetchone()
            return self.send(200, {"ok": True})
        if p == "/.well-known/assetlinks.json":   # which Android apps belong to the address of the sign-in, for passkeys (android/README.md); only when they put the file there
            f = Path(DB_PATH).parent / "assetlinks.json"
            return self.send(200, json.loads(f.read_text("utf-8"))) if f.is_file() else self.send(404, {"error": "not found"})
        if p == "/api/state":
            return self.send_state()
        if p.startswith("/api/runner/"):
            return self.runner_get(p) if self.runner_ok() else None
        m = re.fullmatch(r"/(pic|file)/([0-9a-f.a-z]{1,40})", p)
        if m:   # the names never change what they stand for
            folder = PICS if m.group(1) == "pic" else FILES
            if not tasks.there_is(folder, m.group(2)):
                return self.send(404, {"error": "not found"})
            head = {"Cache-Control": "private, max-age=31536000, immutable"} | ({"Content-Disposition": "inline", "X-Content-Type-Options": "nosniff"} if folder is FILES else {})
            return self.send(200, (folder / m.group(2)).read_bytes(), tasks.TYPES[m.group(2).rsplit(".", 1)[1]], head=head)
        if m := re.fullmatch(r"/api/finds/(\d+)", p):
            with db() as c:
                x = finds.more(c, int(m.group(1)))
            return self.send(200, x) if x else self.send(404, {"error": "That isn't there any more."})
        if p == "/api/timeline":   # one day, and which days there are
            q = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("day") or [""])[0]
            known = known_places()
            with db() as c:
                l = timeline.days(c)
                d = q if tp.is_day(q) else l[0] if l else dt.date.today().isoformat()
                return self.send(200, {"days": l, **timeline.day(c, d, known, time.time())})
        if p == "/api/finds":
            with db() as c:
                return self.send(200, {"finds": finds.waiting(c)})
        if p == "/api/photos":   # the five to choose from
            of = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("of") or [""])[0]
            with db() as c:
                rows = c.execute("SELECT * FROM pics WHERE key=? AND n>=0 ORDER BY n", (of,)).fetchall()
            return self.send(200, {"photos": [tasks.photo_out(r) for r in rows], "shown": next((r["id"] for r in rows if r["shown"]), None)})
        if p == "/api/closet":
            with db() as c:
                rows = c.execute("SELECT * FROM closet WHERE gone='' ORDER BY category, short, id").fetchall()
            return self.send(200, {"pieces": [{k: r[k] for k in ("id", "short", "category", "w", "h")} | {"pic": f"/pic/{r['pic']}" if r["pic"] else None} for r in rows]})
        if p == "/api/about-them":   # word for word what Claude gets about them
            return self.send(200, {"text": ai_text()})
        if p == "/api/places/search":
            return self.send(200, {"places": outside.cities((urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("q") or [""])[0], ISO3)})
        if p == "/api/holidays/suggest":
            q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).items()}
            land, year = (q.get("country") or "").upper(), int(q["year"]) if (q.get("year") or "").isdigit() else 0
            with db() as c:
                rows = outside.holidays(c, land, year)
                have = {r[0] for r in c.execute("SELECT date FROM holidays")}
            names = json.loads((Path(__file__).parent / "regions.json").read_text("utf-8"))
            regions = sorted({x for r in rows for x in r["regions"]} | {k for k in names if k.startswith(land + "-") and any(r["regions"] for r in rows)}, key=lambda k: names.get(k, k))
            return self.send(200, {"country": land, "year": year, "regions": [{"code": k, "name": names.get(k, k)} for k in regions], "holidays": [r | {"have": r["date"] in have} for r in rows]})
        if p.startswith("/api/risk/"):
            try:
                with db() as c:
                    if p == "/api/risk/countries":
                        return self.send(200, {"data": all_countries(c), "quota": risk.quota(c)}, head={"Cache-Control": "private, no-cache"})
                    m = re.fullmatch(r"/api/risk/country/([A-Za-z]{2,3})", p)
                    if m:
                        force = "refresh=1" in (self.path.split("?") + [""])[1]
                        return self.send(200, risk.country(c, m.group(1), force) | {"quota": risk.quota(c)}, head={"Cache-Control": "private, no-cache"})
            except risk.RiskError as e:
                return self.send(400, {"error": str(e)})
            return self.send(404, {"error": "not found"})
        mc = re.fullmatch(r"/api/trips/(\d+)/places\.csv", p)
        if mc:
            t = state_trip(int(mc.group(1)))
            self.send_response(200)
            body = places_csv(t).encode()
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="trip-{t["id"]}-places.csv"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        f = WWW / ("index.html" if p in ("/", "") else p.lstrip("/"))
        try:
            f = f.resolve()
            if WWW.resolve() not in f.parents or not f.is_file():
                raise FileNotFoundError
        except (FileNotFoundError, OSError, ValueError):
            return self.send(404, {"error": "not found"})
        ctype = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
                 ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json", ".png": "image/png", ".json": "application/json"}.get(f.suffix, "application/octet-stream")
        body = f.read_bytes()
        if f.name == "index.html":
            body = body.replace(b'<meta name="version" content="">', f'<meta name="version" content="{page_version()}">'.encode()).replace(b"%APP%", html.escape(APP_NAME).encode())
        if f.name == "manifest.webmanifest":
            body = json.dumps(json.loads(body) | {"name": APP_NAME, "short_name": APP_NAME}, ensure_ascii=False).encode()
        return self.send(200, body, ctype, head={"Cache-Control": "private, max-age=604800" if f.suffix in (".png", ".svg") else "private, no-cache"})   # pictures: a week. The rest: asks each time whether it's still the same

    def runner_get(self, p):
        """What the helper and the hourly program ask for."""
        now = dt.datetime.now(tp.zone(HOME_TZ))
        if p == "/api/runner/todo":
            s = json.loads(state_json()[0])
            with db() as c:
                lands = countries(c)
                return self.send(200, {"todo": tasks.todo(c, s["trips"], s["ideas"], city_names, lambda iso: lands.get(iso, iso or ""), now)})
        if p == "/api/runner/profile":
            return self.send(200, profile())
        if p == "/api/runner/closet":
            with db() as c:
                return self.send(200, {"have": {str(r["id"]): r["src"] for r in c.execute("SELECT id, src FROM closet WHERE src!='' AND gone=''")}})
        if p == "/api/runner/on-trip":
            s = json.loads(state_json()[0])
            out = on_trip(s["trips"], now)
            if not out.get("trip"):
                with db() as c:
                    out["here"] = timeline.rough(c, s["settings"].get("home"), time.time())
            return self.send(200, out)
        if p == "/api/runner/stops":   # names only, for the wardrobe app: the last days of the timeline, and the places they said yes to
            known, seen = known_places(), {}
            with db() as c:
                for r in c.execute("SELECT name, first, last, times FROM finds WHERE state='yes' AND kind IN ('eat', 'see') AND name!=''"):
                    for d in {r["last"], r["first"]} - {""}:
                        seen.setdefault(d, []).append(r["name"])
                return self.send(200, {"timeline": timeline.stops(c, known, time.time()), "places": seen})
        return self.send(404, {"error": "not found"})

    def put(self, p):
        def change(c, q, args, what):
            if not c.execute(q, args).rowcount:
                raise Gone(f"That {what} isn't there any more.")

        mb = re.fullmatch(r"/api/bookings/(\d+)", p)
        if mb:
            def f(c, b):   # only the fields that changed: an edit that waited on a phone doesn't undo what the laptop changed since
                row = c.execute("SELECT * FROM bookings WHERE id=?", (int(mb.group(1)),)).fetchone()
                if not row:
                    raise Gone("That booking isn't there any more.")
                v = clean_booking_row(dict(row) | b)
                change(c, f"UPDATE bookings SET {', '.join(k + '=?' for k in v)} WHERE id=?", [*v.values(), int(mb.group(1))], "booking")
            return self.write(f)
        if p == "/api/settings":
            def f(c, b):
                vals = clean_settings(b)
                if "trip_types" in b:
                    vals["trip_types"] = clean_types(b["trip_types"])
                was = {r["key"]: json.loads(r["value"]) for r in c.execute("SELECT * FROM settings")}
                if any(k in vals and vals[k] != was.get(k) for k in ("pto_balance", "sick_balance")) and "balance_as_of" not in b:
                    vals["balance_as_of"] = dt.date.today().isoformat()   # a new balance is today's, unless they say so
                if vals.get("balance_as_of", was.get("balance_as_of")) != was.get("balance_as_of") and ("pto_balance" in vals) != ("sick_balance" in vals):
                    s, h, trips = load()   # only one was typed in: the other one is what it is by now on that day, not its old number
                    now = planner.balances_as_of(s, {planner.parse(x["date"]) for x in h}, trips, planner.parse(vals["balance_as_of"]))
                    vals = {"pto_balance": now["pto"], "sick_balance": now["sick"]} | vals
                for k, v in vals.items():
                    c.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (k, json.dumps(v)))
                if "home" in vals:
                    set_clock(vals)
            return self.write(f)
        m = re.fullmatch(r"/api/(holidays|onsite|visited)", p)
        if m:   # the whole list at once
            def f(c, rows):
                key, clean, q = ONE_ROW[m.group(1)]
                if not isinstance(rows, list) or key == "date" and not all(valid_date(r.get("date")) for r in rows):
                    raise ValueError("This needs a list of rows with a date.")
                rows = [clean(r) for r in rows]
                c.execute(f"DELETE FROM {TABLES[m.group(1)]}")
                c.executemany(q, rows)
            return self.write(f)
        mi = re.fullmatch(r"/api/ideas/(\d+)", p)
        if mi:
            def f(c, b):
                if set(b) == {"tracked"}:
                    v = {"tracked": 1 if b["tracked"] else 0}
                elif set(b) == {"status"}:
                    if b["status"] not in IDEA_STATUS:
                        raise ValueError("bad status")
                    v = {"status": b["status"]}
                else:
                    v = clean_idea(b)
                    if "event_from" not in b:
                        v = {k: x for k, x in v.items() if k not in clean_dates({})}
                    v = {k: x for k, x in v.items() if k not in ("type", "way", "way_hours", "cost_note", "but", "styles") or {"way": "by"}.get(k, k) in b}
                change(c, f"UPDATE ideas SET {', '.join(k + '=?' for k in v)} WHERE id=?", [*v.values(), int(mi.group(1))], "idea")
            return self.write(f)
        mh = re.fullmatch(r"/api/hotels/(\d+)", p)
        if mh:
            def f(c, b):
                hid, v = int(mh.group(1)), {}
                b = {re.sub(r"^[a-z]+_(cash|points|note)$", r"portal_\1", k): x for k, x in b.items()}   # (what waited on a phone may still have the old names)
                if "status" in b:
                    if b["status"] not in HOTEL_STATUS:
                        raise ValueError("bad status")
                    v["status"] = b["status"]
                if "portal_cash" in b or "portal_points" in b or "portal_note" in b:
                    pts = money(b.get("portal_points"), "Points")
                    r = c.execute("SELECT stay, stays FROM hotels JOIN trips ON trips.id=trip_id WHERE hotels.id=?", (hid,)).fetchone()
                    days = [f"{x['check_in']} {x['check_out']}" for x in json.loads(r["stays"] or "[]") if x["id"] == r["stay"]] if r else []
                    v |= {"portal_cash": money(b.get("portal_cash"), "Price") or None, "portal_points": int(pts) if pts else None,
                          "portal_note": text(b.get("portal_note"), 2000, "What you saw"), "portal_checked": dt.date.today().isoformat(), "portal_for": "".join(days)}
                if not v:
                    raise ValueError("Nothing to save.")
                change(c, f"UPDATE hotels SET {', '.join(k + '=?' for k in v)} WHERE id=?", [*v.values(), hid], "hotel")
            return self.write(f)
        m = re.fullmatch(r"/api/photos/(\d+)", p)
        if m:   # another one of the five
            def f(c, b):
                r = c.execute("SELECT key FROM pics WHERE id=? AND n>=0", (int(m.group(1)),)).fetchone()
                if not r:
                    raise Gone("That photo isn't there any more.")
                c.execute("UPDATE pics SET shown=(id=?) WHERE key=?", (int(m.group(1)), r["key"]))
            return self.write(f)
        m = re.fullmatch(r"/api/files/(\d+)", p)
        if m:   # a ticket comes back, with the booking that came back
            def f(c, b):
                if not c.execute("SELECT 1 FROM bookings WHERE id=?", (int(b["booking_id"] or 0),)).fetchone():
                    raise Gone("That booking isn't there any more.")
                change(c, "UPDATE booking_files SET booking_id=?, gone='' WHERE id=?", (int(b["booking_id"]), int(m.group(1))), "ticket")
            return self.write(f)
        m = re.fullmatch(r"/api/trips/(\d+)(?:/([a-z-]+))?", p)
        if not m:
            return self.send(404, {"error": "not found"})
        tid, what = int(m.group(1)), m.group(2)
        if what == "itinerary":   # a share link is looked up at Google: not while everybody waits
            self.raw = json.dumps({"label": self.body().get("label"), "url": clean_booking(str(self.body().get("url") or ""), load()[0])}).encode()

        def f(c, b):
            t = c.execute("SELECT * FROM trips WHERE id=?", (tid,)).fetchone()
            if not t:
                raise Gone("That trip isn't there any more.")
            save = lambda **v: c.execute(f"UPDATE trips SET {', '.join(k + '=?' for k in v)} WHERE id=?", [*v.values(), tid])
            if what is None:
                if "notes_were" in b and b["notes_were"] != mark(t["notes"]):   # the mark of the notes that page knows
                    raise Changed("The notes were changed on another device meanwhile.")
                v = dict(zip(TRIP_FIELDS, clean_trip({k: t[k] for k in TRIP_FIELDS} | {k: b[k] for k in TRIP_FIELDS if k in b})))
                save(**v)
            elif what == "itinerary":
                save(itinerary_url=b["url"], itinerary_label=text(b.get("label"), 500, "Short description"))
                c.execute("DELETE FROM jobs WHERE trip_id=? AND kind='itinerary' AND status='queued' AND json_extract(params, '$.url') IS NOT ?", (tid, b["url"]))   # nobody needs to look up the flights they had before
            elif what == "pack":
                save(pack_prefs=json.dumps(clean_pack(b)))
            elif what == "places":
                save(prep_places="; ".join(clean_places(b.get("places"))))
            elif what == "calendar":
                save(cal_event=text(b.get("cal_event"), 4000, "cal_event"))
            elif what == "prefs":   # what this trip wants differently; {} is back to the usual
                own = json.loads(t["prefs"] or "{}")
                own |= {k: likes.clean(k, b[k]) for k in ("flights", "stays") if k in b}
                save(prefs=json.dumps(own))
                if "stays" in b:   # that takes the place of the budget and the style there were before; the notes stay
                    old = clean_hotel_prefs(json.loads(t["hotel_prefs"] or "{}"))
                    save(hotel_prefs=json.dumps({"budget": 0, "style": "any", "notes": text(b.get("notes", old["notes"]), 2000, "Hotel notes")}))
            elif what == "hotel-prefs":
                save(hotel_prefs=json.dumps(clean_hotel_prefs(b)))
            elif what.endswith("-flight"):   # (portal-flight; it had another name before)
                save(portal_flight=json.dumps({"cash": money(b.get("cash"), "Price") or None, "points": money(b.get("points"), "Points") or None,
                                              "checked": dt.date.today().isoformat(), "url": t["itinerary_url"]}))
            elif what == "stays":
                was = json.loads(t["stays"] or "[]")
                used = {x["id"] for x in was} | {r[0] for r in c.execute("SELECT DISTINCT stay FROM hotels WHERE trip_id=?", (tid,))}
                stays = clean_stays(b.get("stays"), used, was)
                save(stays=json.dumps(stays))
                # a removed stay takes its hotels with it (the page asks first); not when the sender doesn't know which stay is which
                gone = used - {x["id"] for x in stays} if not b["stays"] or any(isinstance(x.get("id"), int) for x in b["stays"]) else set()
                for sid in gone:
                    c.execute("DELETE FROM hotels WHERE trip_id=? AND stay=?", (tid, sid))
                for r in c.execute("SELECT id, params FROM jobs WHERE trip_id=? AND kind='hotels' AND status='queued'", (tid,)).fetchall():
                    if json.loads(r["params"]).get("stay") in gone:
                        c.execute("DELETE FROM jobs WHERE id=?", (r["id"],))
            elif what == "ticks" and b.get("list") in MARKS:
                mark_places(c, t, b)
            elif what == "pack-list":
                closet = {r["id"]: r["short"] for r in c.execute("SELECT id, short FROM closet")}
                save(pack_own=json.dumps(tp.change_pack(json.loads(t["pack_own"] or "{}"), b, pack_lines(c, tid), closet)))
            elif what == "gaps":
                key, keys = str(b["key"])[:200], [k for k in json.loads(t["gaps_hidden"] or "[]") if k != b["key"]]
                save(gaps_hidden=json.dumps((keys + [key] if b.get("hide", True) else keys)[-60:]))
            elif what == "rides":
                own = json.loads(t["rides"] or "{}")
                for k in ("out", "back"):
                    if k in b:
                        n = money(b[k], "Minutes to the airport")
                        if n is not None and not 5 <= n <= 300:
                            raise ValueError("Minutes to the airport: a number from 5 to 300.")
                        own[k] = n and int(n)
                save(rides=json.dumps({k: v for k, v in own.items() if v}))
            elif what == "move":
                move_trip(c, t, b, save)
            elif what == "ticks":
                ticks, which = json.loads(t["ticks"] or "{}"), b.get("list")
                if which not in ("pack", "todo", "deadline") or not isinstance(b.get("items"), list):
                    raise ValueError("unknown list")
                have = ticks.get(which) or []
                numbers = {x["item"]: x["ids"] for x in pack_lines(c, tid)} if which == "pack" else {}   # the closet number finds the line in the next list
                for i in b["items"][:300]:
                    i = {"item": str(i.get("item") or "")[:600], "qty": str(i.get("qty") or "")[:60], "done": bool(i.get("done"))}
                    i |= {"ids": numbers[i["item"]]} if numbers.get(i["item"]) else {}
                    exact, same = any(x["item"] == i["item"] for x in have), tp.same_line if which == "pack" else same_thing
                    have = [x for x in have if x["item"] != i["item"] and (exact or i["done"] or which == "deadline" or not same(x, i))]
                    if i.pop("done") and i["item"]:
                        have.append(i)
                ticks[which] = have[-500:]
                save(ticks=json.dumps(ticks))
            elif what == "reminders":
                mine, key = json.loads(t["my_deadlines"] or "[]"), str(b.get("key") or "")
                left = [x for x in mine if f"mine|{x.get('date')}|{str(x.get('item') or '').strip()[:80]}" != key]
                if not b.get("remove") or len(left) == len(mine):
                    raise Gone("That reminder isn't there any more.")
                save(my_deadlines=json.dumps(left))
            else:
                raise Gone("not found")
        return self.write(f)

    def post(self, p):
        global CHANGES
        if p.startswith("/api/runner/") and not self.runner_ok():
            return
        m = re.fullmatch(r"/api/bookings/(\d+)/files", p)
        if m:
            return self.new_ticket(int(m.group(1)))
        if p == "/api/runner/file":   # a picture from the helper: only put away, it's shown when the task is `did`
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            data, to = self.sent(4_000_000, "That's too big, at most 4 MB."), (q.get("to") or ["pics"])[0]
            if tasks.kind_of(data) not in ("webp", "png", "jpg") or to not in ("pics", "files"):
                raise ValueError("Only a WebP, PNG or JPEG picture, to pics or files.")
            return self.send(200, {"name": tasks.keep(PICS if to == "pics" else FILES, data)})
        m = re.fullmatch(r"/api/runner/(did|closet|ideas/dates|trips/(\d+)/home)", p)
        if m:
            b, now, answer = self.body(), dt.datetime.now(tp.zone(HOME_TZ)), {"ok": True}
            with LOCK, db() as c:
                if m.group(1) == "did":
                    tasks.did(c, b, PICS, FILES, now)
                elif m.group(1) == "closet":
                    answer["stored"] = tasks.closet_in(c, b, PICS, now.date().isoformat())
                elif m.group(1) == "ideas/dates":
                    answer["stored"] = fill_dates(c, b)
                else:
                    answer |= came_home(c, int(m.group(2)), now.date().isoformat())
            CHANGES += 1
            return self.send(200, answer)
        if p == "/api/ideas":
            def f(c, b):
                v = clean_idea(b)
                c.execute(f"INSERT INTO ideas ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", list(v.values()))
            return self.write(f)
        if p == "/api/jobs":
            return self.write(make_job)
        if p == "/api/prices":
            return self.write(typed_price)
        if p == "/api/holidays/many":   # what they ticked in the list of a country, and what they unticked
            def f(c, b):
                add, off = b.get("add") or [], b.get("remove") or []
                if not all(isinstance(x, dict) and valid_date(x.get("date")) for x in add) or not all(valid_date(x) for x in off):
                    raise ValueError("Pick a date.")
                c.executemany("DELETE FROM holidays WHERE date=?", [(x,) for x in off[:200]])
                c.executemany("INSERT OR REPLACE INTO holidays (date, name) VALUES (?, ?)", [(x["date"], text(x.get("name"), 120, "Name") or "Holiday") for x in add[:200]])
            return self.write(f)
        m = re.fullmatch(r"/api/jobs/(\d+)/retry", p)
        if m:
            def f(c, b):
                j = c.execute("SELECT * FROM jobs WHERE id=?", (int(m.group(1)),)).fetchone()
                if not j:
                    raise Gone("That check isn't there any more.")
                make_job(c, json.loads(j["params"]) | {"kind": j["kind"], "idea_id": j["idea_id"], "trip_id": j["trip_id"]})
            return self.write(f)
        if p.startswith("/api/runner/") and not self.runner_ok():
            return
        if p == "/api/runner/hello":
            if hello(self.body()):
                CHANGES += 1
            return self.send(200, {"ok": True})
        if p == "/api/runner/next":
            RUNNER.update(seen=time.time(), asked=True)
            with LOCK, db() as c:
                before = c.total_changes
                dead_jobs(c)
                r = c.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY auto, id LIMIT 1").fetchone()
                if r:
                    c.execute("UPDATE jobs SET status='running', started=datetime('now') WHERE id=?", (r["id"],))
                changed = c.total_changes != before
            CHANGES += changed
            return self.send(200, {"job": dict(r) | {"params": json.loads(r["params"])} if r else None})
        if p == "/api/runner/photos/next":
            return self.send(200, {"photos": photos_due()})
        if p == "/api/runner/photos":   # how the look at the photos went
            b, now, new = self.body(), dt.datetime.now(dt.timezone.utc), 0
            with LOCK, db() as c:
                if not b.get("error"):
                    new = finds.add(c, b.get("finds") or [], "immich")
            immich.looked(b.get("task") or {}, now, new, int(b.get("seen") or 0), str(b.get("error") or ""))
            PHOTOS["out"] = 0.0
            CHANGES += 1
            return self.send(200, {"ok": True, "new": new})
        if p == "/api/runner/reset":   # the runner just started (there is only one): nothing is running
            with LOCK, db() as c:
                n = c.execute("UPDATE jobs SET status='queued', tries=tries+1 WHERE status='running' AND tries=0").rowcount
                n += c.execute("UPDATE jobs SET status='error', error='It was interrupted twice. Try again.', finished=datetime('now') WHERE status='running'").rowcount
            RUNNER["seen"] = time.time()
            CHANGES += 1
            return self.send(200, {"ok": True, "reset": n})
        m = re.fullmatch(r"/api/runner/back/(\d+)", p)
        if m:   # Claude or the network is out: the check waits for its turn again
            with LOCK, db() as c:
                c.execute("UPDATE jobs SET status='queued', started=NULL WHERE id=? AND status='running'", (int(m.group(1)),))
            CHANGES += 1
            return self.send(200, {"ok": True})
        m = re.fullmatch(r"/api/runner/done/(\d+)", p)
        if m:
            b, RUNNER["seen"] = self.body(), time.time()
            with LOCK, db() as c:
                self.job_done(c, int(m.group(1)), b)
            CHANGES += 1
            return self.send(200, {"ok": True})
        mb = re.fullmatch(r"/api/trips/(\d+)/(bookings|reminders)", p)
        if mb:
            def f(c, b):
                t = c.execute("SELECT * FROM trips WHERE id=?", (int(mb.group(1)),)).fetchone()
                if not t:
                    raise Gone("That trip isn't there any more.")
                if mb.group(2) == "reminders":
                    item = text(b.get("item"), 1000, "What").strip()
                    if not item or not valid_date(b.get("date")):
                        raise ValueError("A reminder needs a day and a few words.")
                    url, have = text(b.get("url"), 2000, "Link").strip(), json.loads(t["my_deadlines"] or "[]")
                    if any((x.get("date"), x.get("item")) == (b["date"], item) for x in have):
                        raise ValueError("That reminder is already in the list.")
                    mine = have + [{"date": b["date"], "item": item, "url": url if re.match(r"^https://", url) else ""}]
                    c.execute("UPDATE trips SET my_deadlines=? WHERE id=?", (json.dumps(mine), t["id"]))
                    return
                v = clean_booking_row(b)
                if c.execute(f"SELECT 1 FROM bookings WHERE trip_id=? AND {' AND '.join(k + ' IS ?' for k in v)}", [t["id"], *v.values()]).fetchone():
                    raise ValueError("That booking is already in the list.")
                c.execute(f"INSERT INTO bookings (trip_id, {', '.join(v)}) VALUES (?, {', '.join('?' * len(v))})", [t["id"], *v.values()])
            return self.write(f)
        if p == "/api/finds":
            return self.write(answer_finds)
        if p == "/api/timeline":   # from the app on the phone: every few minutes on the way, so nothing else is woken up for it
            b = self.body()
            with LOCK, db() as c:
                first, n = not c.execute("SELECT 1 FROM track LIMIT 1").fetchone(), timeline.add(c, b.get("points"), time.time())
            CHANGES += first
            return self.send(200, {"ok": True, "kept": n})
        if p == "/api/timeline/name":
            return self.write(timeline.name)
        if p == "/api/immich":   # tried before it's kept, and not while everybody waits
            b = self.body()
            immich.link(b.get("url"), b.get("key"), dt.datetime.now(dt.timezone.utc))
            self.raw = b"{}"
            return self.write(lambda c, b: None)
        if p == "/api/immich/check":
            def f(c, b):
                n = b.get("days")
                if not immich.load().get("key"):
                    raise Gone("Immich isn't linked any more.")
                if not isinstance(n, int) or not 1 <= n <= immich.MOST_DAYS:
                    raise ValueError(f"From 1 to {immich.MOST_DAYS} days.")
                immich.change(asked=(dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=n)).isoformat(timespec="seconds"), tried="", note="")
            return self.write(f)
        if p == "/api/immich/ai":
            def f(c, b):
                if b.get("ai") not in ("local", "claude"):
                    raise ValueError("Pick one of the list.")
                immich.change(ai=b["ai"])
            return self.write(f)
        if p == "/api/trips":
            def f(c, b):
                vals = clean_trip(b)
                if c.execute("SELECT 1 FROM trips WHERE name=? AND start=?", vals[:2]).fetchone():
                    raise ValueError("That trip is already in your plan.")
                idea = b.get("idea_id") or (c.execute("SELECT id FROM ideas WHERE title=? ORDER BY id LIMIT 1", vals[:1]).fetchone() or [None])[0]
                idea = idea if isinstance(idea, int) and c.execute("SELECT 1 FROM ideas WHERE id=?", (idea,)).fetchone() else None
                c.execute("INSERT INTO trips (name, start, end, use_sick, notes, country_iso, city, fly_out, fly_back, type, way, idea_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                          (*vals, idea))
                if idea:
                    c.execute("UPDATE ideas SET status='planned' WHERE id=?", (idea,))
            return self.write(f)
        m = re.fullmatch(r"/api/(holidays|onsite|visited)", p)
        if m:
            def f(c, b):
                key, clean, q = ONE_ROW[m.group(1)]
                if key == "date" and not valid_date(b.get("date")):
                    raise ValueError("Pick a date.")
                row = clean(b)
                if key == "id" and c.execute("SELECT 1 FROM visited WHERE lower(place)=lower(?) AND country_iso=?", row[:2]).fetchone():
                    raise ValueError("That place is already in the list.")
                c.execute(q, row)
            return self.write(f)
        self.send(404, {"error": "not found"})

    def job_done(self, c, jid: int, b: dict) -> None:
        """The runner's answer. A trip, stay or booking that was removed in the meantime gets nothing."""
        res = tidy(b["result"]) if isinstance(b.get("result"), dict) else None
        c.execute("UPDATE jobs SET status=?, result=?, error=?, finished=datetime('now') WHERE id=?",
                  ("done" if b.get("ok") else "error", json.dumps(res) if res else "", str(b.get("error") or "")[:2000], jid))
        j = c.execute("SELECT kind, trip_id, idea_id, params FROM jobs WHERE id=?", (jid,)).fetchone()
        if not j or not res:
            return
        p = json.loads(j["params"])
        if j["kind"] == "eventdate" and b.get("ok"):
            store_dates(c, j["idea_id"], res)
        elif j["kind"] == "hotelwatch":
            row = c.execute("SELECT watch FROM bookings WHERE id=?", (p.get("booking_id"),)).fetchone()
            now = num_or_none(res.get("direct_total_usd"))
            if row and now is None:   # no price found this time: the last one stays, with its day
                w = json.loads(row[0] or "{}") | {"tried": dt.date.today().isoformat(), "note": str(res.get("note") or "")[:500]}
                c.execute("UPDATE bookings SET watch=? WHERE id=?", (json.dumps(w), p.get("booking_id")))
            elif row:
                today = dt.date.today().isoformat()
                hist = (json.loads(row[0] or "{}").get("history") or [])[-11:] + [{"date": today, "usd": now}]
                w = {"checked": today, "tried": today, "direct_total_usd": now,
                     "room": str(res.get("room") or "")[:200], "cancellation": str(res.get("cancellation") or "")[:300],
                     "note": str(res.get("note") or "")[:500], "history": hist}
                c.execute("UPDATE bookings SET watch=? WHERE id=?", (json.dumps(w), p.get("booking_id")))
        elif j["kind"] == "ideas" and b.get("ok"):
            store_ideas(c, p, res)
        elif j["kind"] == "hotels" and b.get("ok"):
            t = c.execute("SELECT stays FROM trips WHERE id=?", (j["trip_id"],)).fetchone()
            if t and any(x["id"] == p.get("stay", 0) for x in json.loads(t["stays"] or "[]")):
                store_hotels(c, jid, j["trip_id"], p.get("stay", 0), res)

    def new_ticket(self, bid: int):
        """A PDF or a photo of a ticket for a booking. Its bytes say what it is; its name only stands next to it."""
        data = self.sent(10_000_000, "That file is too big, at most 10 MB.")
        kind = tasks.kind_of(data)
        if not kind:
            raise ValueError("This kind of photo doesn't work here. Take a screenshot of it, or choose a JPEG, PNG or PDF." if tasks.other_picture(data) else "Only a PDF or a picture works here.")
        name = " ".join((urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("name") or [""])[0].split())[:120]
        self.raw = b"{}"

        def f(c, b):
            if not c.execute("SELECT 1 FROM bookings WHERE id=?", (bid,)).fetchone():
                raise Gone("That booking isn't there any more.")
            have = c.execute("SELECT file, size FROM booking_files WHERE booking_id=? AND gone=''", (bid,)).fetchall()
            if any(r["size"] == len(data) and tasks.there_is(FILES, r["file"]) and (FILES / r["file"]).read_bytes() == data for r in have):
                return   # the same one again: the first answer got lost on the way
            if len(have) >= 10:
                raise ValueError("10 files are the most for one booking.")
            c.execute("INSERT INTO booking_files (booking_id, name, kind, file, size, added) VALUES (?, ?, ?, ?, ?, ?)",
                      (bid, name or f"Ticket.{kind}", "pdf" if kind == "pdf" else "picture", tasks.keep(FILES, data), len(data), dt.date.today().isoformat()))
        return self.write(f)

    def runner_ok(self) -> bool:
        """Runner endpoints only from the host's loopback port: not through Traefik, and not from another container on the same network."""
        if self.headers.get("X-Forwarded-For") or self.headers.get("X-Forwarded-Host") or self.client_address[0] not in this_machine() and not self.brings_key():
            self.send(403, {"error": "runner endpoints are host-only"})
            return False
        return True

    def delete(self, p):
        if m := re.fullmatch(r"/api/timeline(?:/(\d{4}-\d{2}-\d{2}))?", p):
            return self.write(lambda c, b: timeline.forget(c, m.group(1)))
        if p == "/api/immich":
            def f(c, b):
                immich.file().unlink(missing_ok=True)
            return self.write(f)
        m = re.fullmatch(r"/api/(ideas|bookings|trips|jobs|visited|files)/(\d+)", p) or re.fullmatch(r"/api/(holidays|onsite)/(\d{4}-\d{2}-\d{2})", p)
        if not m:
            return self.send(404, {"error": "not found"})
        what, key = m.groups()

        def f(c, b):
            if what == "trips":
                return drop_trip(c, int(key))
            if what in ("bookings", "files"):   # tickets can come back for 30 days (Undo)
                n = c.execute(f"UPDATE booking_files SET gone=? WHERE gone='' AND {'booking_id' if what == 'bookings' else 'id'}=?", (dt.date.today().isoformat(), int(key))).rowcount
                if what == "files":
                    if not n:
                        raise Gone("That ticket isn't there any more.")
                    return
            if what == "jobs" and c.execute("SELECT 1 FROM jobs WHERE id=? AND status='running'", (int(key),)).fetchone():
                raise ValueError("That check is running right now. It's done in a few minutes.")
            q, name = {"ideas": ("ideas WHERE id=?", "idea"), "bookings": ("bookings WHERE id=?", "booking"), "visited": ("visited WHERE id=?", "place"),
                       "jobs": ("jobs WHERE id=? AND status IN ('queued', 'error')", "check"), "holidays": ("holidays WHERE date=?", "holiday"),
                       "onsite": ("onsite_days WHERE date=?", "day")}[what]
            if not c.execute("DELETE FROM " + q, (key,)).rowcount:
                raise Gone(f"That {name} isn't there any more.")
        return self.write(f)


class Server(ThreadingHTTPServer):
    request_queue_size = 128   # a burst waits its turn instead of being refused


def backup() -> str:
    """One copy of the database a day next to it, the last 14. Written aside first: half a copy never counts as one."""
    folder = Path(DB_PATH).parent / "backups"
    folder.mkdir(exist_ok=True)
    to = folder / f"roam-{dt.date.today().isoformat()}.db"
    if to.exists() and to.stat().st_size:
        return ""
    aside = folder / ".being-written.db"
    aside.unlink(missing_ok=True)
    a, b = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True), sqlite3.connect(aside)
    try:
        a.backup(b)
        size = lambda c: sum(c.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("trips", "ideas", "bookings", "jobs"))
        now = size(b)
    finally:
        a.close()
        b.close()
    aside.replace(to)
    old = sorted(folder.glob("roam-*.db"))[:-1]
    if old:   # far less in it than yesterday: something was lost, so the old copies stay
        c = sqlite3.connect(f"file:{old[-1]}?mode=ro", uri=True)
        try:
            before = size(c)
        finally:
            c.close()
        if now < before * 0.5:
            print(f"backup: only {now} rows, there were {before}: keeping all old copies", flush=True)
            return to.name
    for f in old[:-13]:
        f.unlink()
    return to.name


def backup_loop() -> None:
    while True:
        try:
            backup()
        except Exception as e:
            print("backup failed:", e, flush=True)
        try:
            with LOCK, db() as c:
                tasks.tidy_up(c, PICS, FILES, Path(DB_PATH).parent / "backups" / "files", dt.date.today().isoformat())
        except Exception as e:
            print("tidying up failed:", e, flush=True)
        time.sleep(3600)


def make_key() -> None:
    """The key of the worker: made once, next to the database, for the owner of the files only."""
    f = Path(DB_PATH).parent / "runner.key"
    if not f.exists():
        with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as h:
            h.write(secrets.token_hex(32) + "\n")


if __name__ == "__main__":
    init()
    make_key()
    gate.start(APP_NAME)
    threading.stack_size(8 * 1024 * 1024)   # Alpine gives threads very little: deep JSON would crash the program instead of raising an error
    threading.Thread(target=backup_loop, daemon=True).start()
    print(f"{APP_NAME} on :{PORT}, db {DB_PATH}", flush=True)
    Server(("0.0.0.0", PORT), H).serve_forever()
