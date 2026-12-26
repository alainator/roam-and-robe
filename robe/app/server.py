"""Wardrobe (stdlib only): closet inventory, outfits, wishlist, size profile, wear log. JSON API + static page.

GET  /api/state                 items, outfits, size profile, wear counts
GET  /api/today[?shuffle=N&day=&with=]   the week's weather where they are (Open-Meteo, asked once an hour) + saved outfits that fit + 3 picks built from clean
                                pieces, the same all day; day: up to six days ahead; with: around one piece
GET  /api/today/swap            ?ids=&out=&day=: what can be worn instead of one piece of a pick; PUT {day, shuffle, n, ids, out, in} changes it, {.., undo: true} back
GET  /api/looks                 outfits by stylists (looks.py), when there's a file with some, each with the nearest version from this closet; what goes with what; /looks/<id>.jpg
GET  /api/worth?pid=123456      something in a Uniqlo store: what it is, and what it would add in each color (only when that shop is switched on)
GET  /api/places/search?q=      where a city is, for the home in the settings
GET  /api/packing-context       compact owned-clothes list + fit/style rules, for the travel planner's packing guide
PUT  /api/settings              {home, currency, temp, clock, week_start, about, languages, rules, runs, work, avoid_near_face, ...}: only what's sent changes; see STANDARD
POST /api/drafts                a photo (raw): a new piece that isn't in the closet yet; Claude says what it is when the worker can (job "describe")
POST /api/drafts/save           {items: [{id, category, color_name, ...}]}: into the closet; .../unsave {ids}: back; .../describe {ids}: ask Claude (again); PUT /api/drafts/<id> {removed}
POST /api/items                 add a piece (status owned/wishlist/ordered; shelf: the list a wish goes on)
PUT  /api/items/<id>            only the fields that changed (status 'retired'/'returned' instead of deleting)
PUT  /api/items/laundry         {ids, laundry}: many at once
POST /api/items/<id>/image      its photo; .../image/undo: the one before
PUT  /api/items/<id>/picture    {do: use|keep|photo|cut|make}: the clean picture of a piece (see source())
POST /api/outfits               {name, occasion, min_temp_c, max_temp_c, notes, items:[{item_id, slot}]}
PUT  /api/outfits/<id>          only what changed, or {removed: true|false}
PUT  /api/outfits/<id>/idea     {action: keep|skip|undo}
PUT  /api/review/<id>           {action: approve|reject|undo}
POST /api/wear                  {date, item_ids:[...]} or {date, outfit_id}; replace: true = instead of what's logged that day
PUT  /api/wear/day              {date, item_ids, onsite}: replace what was logged that day
PUT  /api/wear/verdict          {date, said: good|warm|cold|never|""}: how it was
POST /api/today/no              {item_ids, name, look}: a pick that isn't their style; PUT /api/pairs {a, b, together}: two pieces that don't go together
PUT  /api/feel | /api/away      {reset: true}: how warm they run starts over | {all}: on a trip, all clothes instead of what they packed
PUT  /api/onsite                {date, on, site}: mark a work day (picks from the work clothes). site: the number of the place they work at that day, null: none (the
                                weather at home); left out: as it was
POST /api/looks                 a photo (raw JPEG): a look of their own; Claude says what's in it when the worker can (job "describe" with "look"). /api/looks/new: one without a photo
POST /api/book?day=&page=        a photo of them (raw JPEG) for the look book: on the page `page`, else on the one of that day, else on a new one
PUT  /api/book/<page>           {name, date, place, note, item_ids}, {photo: false}, {removed}: change a page. <page>: its number, d2026-12-24 (that day's) or new
PUT  /api/looks/<id>            {trick, url, warmth, dressy, pieces: [{type, color}]}, {removed}, {describe}: change it, off the list (or back), ask Claude (again)
PUT  /api/sites                 {name, lat, lon, date}: a place they work at, and the day they're there; {id, name}: another name; {id, removed}: off the list
PUT  /api/profile               {key: value, ...}
GET  /api/fit                   their measurements, the shops' size charts, and which size to buy (fit.py). Everything under /api/fit is for the page alone: who brings the worker's key gets 403,
                                and their numbers are in no other answer, no job and no line of the log
PUT  /api/fit                   {unit: in|cm, body: {chest: {value, unit, at, how} | null}}: all of it or nothing
POST /api/fit/read              {text, unit, type}: what a pasted size chart says; nothing is saved. /api/fit/which {pieces: [...]}: the size for up to 12 things that aren't in the closet
POST /api/fit/charts            {brand, who, type, name, text | rows, kind, unit, url} -> {id}; the one for the same clothes steps back. PUT /api/fit/charts/<id> the same fields, or {removed}
POST /api/fit/find              {brand, who, type, name, url}: Claude looks for the chart on the brand's website (job "chart"; it hears nothing else)
POST /api/find                  {query, max_price, notes} -> shopping job for the travel runner's shared Chrome
POST /api/prices                queue a wishlist price/stock check now (also queued weekly, Monday after 9 AM; Uniqlo pieces whose color or
                                size wasn't there the last time: every day)
POST /api/finds/<job>/<n>/add   put pick n of a finished find job on the wishlist (fetches its photo); {shelf: the list}, or none
PUT  /api/wishes                {order: [ids], shelf: {id: list}, lists: [{id, name}], knew: [ids of lists]}: the wishlist as they want it, each part optional, see sort_wishes()
POST /api/wishes/remove         {ids}: wishes and orders they don't want any more; PUT /api/wishes/back {ids}: there again, each in its place
POST /api/jobs/<id>/retry       after an error; DELETE /api/jobs/<id> while it waits, or to clear an error
Every change may carry X-Once: <a key of its own>. The phone keeps changes it couldn't send and sends them again when no answer came: the same key a second time changes nothing.
X-Waited: 1: it waited on the phone, where it counts as done, so the same piece as one of two minutes ago isn't taken for a double tap.
X-Undoes: <the key of another change>: this one takes that one back. When that one never arrived nothing is done, and it can't arrive any more. PUT /api/forget {} is for
the ones with no way back: refused when that one had arrived.
GET  /, /share, /signin         the page; the page for something shared into the app (it reads the address itself, normally sw.js answers before it leaves the phone); by way of the login back to the page
For the worker only (it brings the key):
GET  /api/runner/profile        what its prompts say about whoever uses this
POST /api/runner/hello          {claude, browser, push, cutout, comfy, deals, orders, version}: what it can do -> `features`
GET  /api/picks/candidates      today's safe pool of picks (weather and their settings) for the morning write-up job
POST /api/picks/today           store the morning job's explained picks (sets of 3); answers {stored: [[names]]}
POST /api/runner/next|done/<id>|back/<id>|reset   the travel runner takes and returns jobs
GET  /api/runner/todo, POST /api/runner/file|did   the helper cuts, draws and makes the clean pictures
POST /api/runner/away           the trip they're on (hourly, from the travel app), or {} at home
GET  /healthz
Nothing of theirs is deleted on purpose: pieces get another status, removed wishes wait in a table of their own, outfits and ideas are hidden, photos move aside. The database is copied to
/data/backups once a day (14 kept); photos are mirrored to /data/backups/images on the same pass (never pruned). To put a copy back: stop the
container, delete robe.db-wal and robe.db-shm, copy backups/robe-<day>.db over robe.db, start the container.
"""
from __future__ import annotations

import datetime as dt
import gzip
import hmac
import html
import ipaddress
import json
import math
import os
import random
import re
import secrets
import shutil
import socket
import sqlite3
import sys
import threading
import time
import traceback
import urllib.request
import zlib
from contextlib import contextmanager
from functools import lru_cache
from itertools import zip_longest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit
from zoneinfo import ZoneInfo

import day as D
import fit as F
import gate
import looks as K
import uniqlo as U

DB_PATH = os.environ.get("DB_PATH", "/data/robe.db")
PORT = int(os.environ.get("PORT", "8080"))
HERE = Path(__file__).resolve().parent
WWW = HERE / "www"
IMG_DIR = Path(DB_PATH).parent / "images"
BOOK_DIR = Path(DB_PATH).parent / "book"    # their own photos for the look book: only the page shows them, no job ever gets one
LOOK_DIR = Path(DB_PATH).parent / "looks"   # pictures; what they show: looks.json next to it (tools/looks/build.py)
IMG_TYPES = {b"\xff\xd8\xff": (".jpg", "image/jpeg"), b"\x89PNG": (".png", "image/png"), b"RIFF": (".webp", "image/webp")}
IMG_NAME = re.compile(r"\d+-\d+\.(?:jpg|png|webp)")
APP_NAME = (os.environ.get("APP_NAME") or "").strip() or "Robe"   # the only place for the name

LOCK = threading.Lock()         # one write at a time
BUILD_LOCK = threading.Lock()   # one builds the page's data, the others wait for it
BUILT: dict = {}                # ... which is kept until something changes
JOB_MINUTES = 45                # the runner gives up on a job after 25: older than this, nobody is working on it any more
RUNNER_AWAY = 1800              # seconds without a word from the runner: it does one job at a time, for both apps, and asks for nothing while it works (25 minutes at most)
RUNNER = {"seen": time.time(), "hello": 0.0}
NOT_HERE = "That isn't there any more."
MAX_IDEAS = 50                  # the weekly ideas wait while this many are open (MAX_PENDING in runner/robe_daily.py)


class Gone(Exception):
    """What they're changing isn't there any more."""


class Later(Exception):
    """Somebody else didn't answer: a sentence for them, and it's worth another try."""


STATUSES = ("owned", "wishlist", "ordered", "returned", "retired")
CATEGORIES = ("top", "bottom", "dress", "outer", "shoes", "accessory", "keepsake")  # dress: one piece for the place of a top and a bottom; keepsake: garments for special days, never in picks/ideas/packing
TEXT = ["brand", "name", "retailer", "product_id", "color_code", "color_name", "url", "category", "subcategory",
        "layer_role", "fit", "size", "fabric", "season", "care_notes", "purchase_date", "currency", "store",
        "order_ref", "condition", "notes", "laundry", "wish_status"]
MOST_MONEY = 1_000_000_000   # (a coat costs 300 dollars, or 7,500,000 dong)
NUM = {"weight_gsm": (0, 2000), "warmth": (1, 5), "formality": (1, 5), "price": (0, MOST_MONEY), "priority": (0, 9999),
       "target_price": (0, MOST_MONEY), "wears": (0, 60), "work": (0, 2)}
LABELS = {"weight_gsm": "Weight", "warmth": "Warmth", "formality": "How dressy", "price": "Price", "priority": "Priority", "target_price": "The price to tell you at", "wears": "Wears until the wash", "work": "Work days", "nick": "The name on the tile",
          "subcategory": "The type", "layer_role": "The layer", "min_temp_c": "The lowest temperature", "max_temp_c": "The highest temperature", "max_price": "The most to pay", "care_notes": "Care notes", "url": "The link"}
FACTS = {"type": "subcategory", "warmth": "warmth", "layer": "layer_role", "formality": "formality", "size": "size", "fits": "fits"}   # what the picks go by (and the size and how it fits, asked for once)

JOBS = """(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL CHECK(kind IN ('find','prices','describe','chart')),
  params TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','running','done','error')),
  result TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '', created TEXT NOT NULL DEFAULT (datetime('now')),
  started TEXT, finished TEXT, tries INTEGER NOT NULL DEFAULT 0)"""   # (tries: how often it was interrupted)
SCHEMA = """
CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY AUTOINCREMENT,
  status TEXT NOT NULL DEFAULT 'owned' CHECK(status IN ('owned','wishlist','ordered','returned','retired')),
  brand TEXT NOT NULL DEFAULT '', name TEXT NOT NULL, retailer TEXT NOT NULL DEFAULT '', product_id TEXT NOT NULL DEFAULT '',
  color_code TEXT NOT NULL DEFAULT '', color_name TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT 'top', subcategory TEXT NOT NULL DEFAULT '', layer_role TEXT NOT NULL DEFAULT '',
  fit TEXT NOT NULL DEFAULT '', size TEXT NOT NULL DEFAULT '', fabric TEXT NOT NULL DEFAULT '', weight_gsm REAL,
  warmth INTEGER, formality INTEGER, season TEXT NOT NULL DEFAULT '', care_notes TEXT NOT NULL DEFAULT '',
  purchase_date TEXT NOT NULL DEFAULT '', price REAL, currency TEXT NOT NULL DEFAULT 'USD', store TEXT NOT NULL DEFAULT '',
  order_ref TEXT NOT NULL DEFAULT '', condition TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
  laundry TEXT NOT NULL DEFAULT 'clean', priority REAL, target_price REAL, wish_status TEXT NOT NULL DEFAULT '',
  last_stock_check TEXT NOT NULL DEFAULT '', stock_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL DEFAULT (datetime('now')), updated_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS item_images (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER NOT NULL, kind TEXT NOT NULL,
  path TEXT NOT NULL, source_url TEXT NOT NULL DEFAULT '', width INTEGER, height INTEGER);
CREATE TABLE IF NOT EXISTS tags (item_id INTEGER NOT NULL, tag TEXT NOT NULL, PRIMARY KEY (item_id, tag));
CREATE TABLE IF NOT EXISTS outfits (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, occasion TEXT NOT NULL DEFAULT '',
  min_temp_c REAL, max_temp_c REAL, rating INTEGER, notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS outfit_items (outfit_id INTEGER NOT NULL, item_id INTEGER NOT NULL, slot TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS wear_log (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL, outfit_id INTEGER, item_id INTEGER NOT NULL,
  occasion TEXT NOT NULL DEFAULT '', weather_json TEXT NOT NULL DEFAULT '{}', rating INTEGER);
CREATE TABLE IF NOT EXISTS size_profile (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS review (id INTEGER PRIMARY KEY AUTOINCREMENT,
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
  brand TEXT NOT NULL DEFAULT '', name TEXT NOT NULL, color_name TEXT NOT NULL DEFAULT '', size TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT 'top', subcategory TEXT NOT NULL DEFAULT '', price REAL, retailer TEXT NOT NULL DEFAULT '',
  order_ref TEXT NOT NULL DEFAULT '', order_date TEXT NOT NULL DEFAULT '', product_id TEXT NOT NULL DEFAULT '',
  qty INTEGER NOT NULL DEFAULT 1, note TEXT NOT NULL DEFAULT '', email_url TEXT NOT NULL DEFAULT '', image_url TEXT NOT NULL DEFAULT '',
  item_id INTEGER, decided_at TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(retailer, order_ref, name, color_name, size));
CREATE TABLE IF NOT EXISTS jobs """ + JOBS + """;
CREATE TABLE IF NOT EXISTS drafts (id INTEGER PRIMARY KEY AUTOINCREMENT, photo TEXT NOT NULL, facts TEXT NOT NULL DEFAULT '{}', sure REAL, note TEXT NOT NULL DEFAULT '',
  job INTEGER, item_id INTEGER, removed INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS retailer_sizing (retailer TEXT, category TEXT, fit TEXT, recommended_size TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS not_together (a INTEGER NOT NULL, b INTEGER NOT NULL, at TEXT NOT NULL DEFAULT (datetime('now')), PRIMARY KEY (a, b), CHECK(a < b));
CREATE TABLE IF NOT EXISTS prefs (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS unworn (trip TEXT PRIMARY KEY, name TEXT NOT NULL, until TEXT NOT NULL, ids TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS day_stops (date TEXT NOT NULL, src TEXT NOT NULL, names TEXT NOT NULL, PRIMARY KEY (date, src));
CREATE TABLE IF NOT EXISTS work_days (date TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS own_looks (id INTEGER PRIMARY KEY, photo INTEGER NOT NULL DEFAULT 0, data TEXT NOT NULL DEFAULT '{}', job INTEGER, removed INTEGER NOT NULL DEFAULT 0,
  created TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS book (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL DEFAULT '', name TEXT NOT NULL DEFAULT '', place TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
  items TEXT NOT NULL DEFAULT '', photo TEXT NOT NULL DEFAULT '', removed TEXT NOT NULL DEFAULT '', created TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS sites (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL, removed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS work_at (date TEXT PRIMARY KEY, site INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS wishes_off (id INTEGER PRIMARY KEY, data TEXT NOT NULL, shelf INTEGER, priority REAL, at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS day_plans (date TEXT PRIMARY KEY, name TEXT NOT NULL, dress TEXT NOT NULL DEFAULT '4');   -- 1 to 5, see DRESS
CREATE TABLE IF NOT EXISTS daily_picks (date TEXT NOT NULL, slot INTEGER NOT NULL, data TEXT NOT NULL,
  created TEXT NOT NULL DEFAULT (datetime('now')), PRIMARY KEY (date, slot));
CREATE TABLE IF NOT EXISTS forecast (id INTEGER PRIMARY KEY CHECK(id = 1), at REAL NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS once (key TEXT PRIMARY KEY, at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS body (key TEXT PRIMARY KEY, cm REAL NOT NULL, at TEXT NOT NULL, how TEXT NOT NULL DEFAULT 'tape');
CREATE TABLE IF NOT EXISTS size_charts (id INTEGER PRIMARY KEY AUTOINCREMENT, brand TEXT NOT NULL, who TEXT NOT NULL CHECK(who IN ('men','women','unisex')),
  type TEXT NOT NULL CHECK(type IN ('tops','jackets','pants','dresses','shoes','all')), name TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT 'body' CHECK(kind IN ('body','garment')),
  unit TEXT NOT NULL CHECK(unit IN ('in','cm')), rows TEXT NOT NULL, url TEXT NOT NULL DEFAULT '', how TEXT NOT NULL DEFAULT 'pasted' CHECK(how IN ('found','pasted')), note TEXT NOT NULL DEFAULT '',
  at TEXT NOT NULL, removed INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL DEFAULT (datetime('now')));
CREATE INDEX IF NOT EXISTS wear_date ON wear_log (date); CREATE INDEX IF NOT EXISTS outfit_pieces ON outfit_items (outfit_id);
"""


class Conn(sqlite3.Connection):
    """Closed at the end of its `with` (sqlite3 itself only ends the transaction there)."""
    def __exit__(self, *a):
        try:
            return super().__exit__(*a)
        finally:
            self.close()


def db() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None, factory=Conn)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    return c


@contextmanager
def change():
    """A connection for one change: all of it is saved at the end, or nothing."""
    with LOCK, db() as c:
        c.execute("BEGIN IMMEDIATE")
        yield c


_WATCH: dict = {}


def version() -> tuple:
    """Something else after every change to the database, also one made outside the app (only a connection that stays open can tell), or when another file
    stands in its place."""
    file = (DB_PATH, os.stat(DB_PATH).st_ino)
    if _WATCH.get("file") != file:
        if "c" in _WATCH:
            _WATCH["c"].close()
        _WATCH.update(file=file, c=sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False))
    return *file, _WATCH["c"].execute("PRAGMA data_version").fetchone()[0]


def copies() -> list:
    """The daily copies of the database, newest first."""
    return sorted((Path(DB_PATH).parent / "backups").glob("robe-*.db"), reverse=True)


def how_many(c) -> int:
    """The pieces a database holds, with the wishes they removed: one where everything was taken off the wishlist isn't an empty one."""
    return sum(c.execute(f"SELECT COUNT(*) FROM {r[0]}").fetchone()[0] for r in c.execute("SELECT name FROM sqlite_master WHERE name IN ('items', 'wishes_off')").fetchall())


def held(copy: Path) -> int:
    """How many pieces a copy of the database holds (0: it can't be read)."""
    try:
        with sqlite3.connect(copy.resolve().as_uri() + "?immutable=1", uri=True, factory=Conn) as c:
            return how_many(c)
    except sqlite3.Error:
        return 0


def restore() -> None:
    """The database is gone though there are copies of it: go on with the newest good one, not with an empty closet. (When the file disappears while the
    app runs, the next question makes a new one with nothing in it.)"""
    if os.path.exists(DB_PATH) and os.path.getsize(DB_PATH):
        with db() as c:
            if how_many(c):
                return
    for f in copies():
        n = held(f)
        if n:
            for x in ("-wal", "-shm"):
                Path(DB_PATH + x).unlink(missing_ok=True)
            shutil.copyfile(f, DB_PATH)
            print(f"the database was missing: went on with the copy {f.name} ({n} pieces)", flush=True)
            return


def pref(c, key: str):
    """Something kept apart (or None): settings, see STANDARD; worker, what it can do; feel_since, the moment they started over (only answers given after it count); unit, in or cm for lengths; away, the trip they're on; away_all, all clothes instead of the packed ones; wish_lists, the lists of their wishes."""
    r = c.execute("SELECT value FROM prefs WHERE key=?", (key,)).fetchone()
    return json.loads(r[0]) if r else None


def set_pref(c, key: str, value) -> None:
    c.execute("DELETE FROM prefs WHERE key=?", (key,))
    if value is not None:
        c.execute("INSERT INTO prefs (key, value) VALUES (?, ?)", (key, json.dumps(value)))


# ---------------- the settings: everything about whoever uses this. What isn't said is neutral
STANDARD = {"home": None, "currency": "USD", "temp": "F", "clock": "12", "week_start": "sun", "about": "", "languages": "", "setup_done": False,
            "tz": "",                    # the phone's time zone, while there's no home
            "rules": "",                 # their style rules in their own words, for whoever writes about outfits
            "runs": "normal",            # warm, normal or cold: how much they put on
            "work": {"on": False, "label": "Work clothes", "rule": ""},
            "avoid_near_face": [],       # colors that don't suit them at the collar
            "tonal": True,               # a layer in the color of the rest, and the same color from head to toe, are fine
            "fitted_wide": True,         # a fitted top alone over wide pants is fine
            "packs_on": [], "shops": []}
RUNS = {"warm": 0, "normal": -4, "cold": -8}   # °F: the picks are worked out for somebody who runs warm, so the others get the clothes of a colder day
SET: dict = json.loads(json.dumps(STANDARD))   # as they are now: use() keeps it up to date
_USED: dict = {"raw": None, "tz": os.environ.get("TZ"), "own": os.environ.get("TZ")}
SHOPS = ("uniqlo",)
MONEY = {"US": "USD", "GB": "GBP", "CA": "CAD", "AU": "AUD", "NZ": "NZD", "JP": "JPY", "CH": "CHF", "SE": "SEK", "NO": "NOK", "DK": "DKK", "PL": "PLN", "CZ": "CZK", "HU": "HUF", "RO": "RON", "IS": "ISK", "TR": "TRY", "IN": "INR", "CN": "CNY",
         "HK": "HKD", "SG": "SGD", "KR": "KRW", "TW": "TWD", "TH": "THB", "VN": "VND", "PH": "PHP", "ID": "IDR", "MY": "MYR", "BR": "BRL", "MX": "MXN", "AR": "ARS", "CL": "CLP", "CO": "COP", "ZA": "ZAR", "NG": "NGN", "KE": "KES", "EG": "EGP",
         "IL": "ILS", "AE": "AED", "SA": "SAR", "UA": "UAH"} | dict.fromkeys("AT BE CY DE EE ES FI FR GR HR IE IT LT LU LV MT NL PT SI SK BG".split(), "EUR")
SIGNS = {"USD": "$", "EUR": "\u20ac", "GBP": "\u00a3", "JPY": "\u00a5", "CAD": "CA$", "AUD": "A$", "NZD": "NZ$", "INR": "\u20b9", "KRW": "\u20a9"}


def use(c) -> dict:
    """The settings as they are in the database, put to use: SET, the units in what's said, and the day (the time zone at home decides when it's today)."""
    r = c.execute("SELECT value FROM prefs WHERE key='settings'").fetchone()
    raw = r[0] if r else "{}"
    if raw != _USED["raw"]:
        v = json.loads(raw)
        SET.clear()
        SET.update(json.loads(json.dumps(STANDARD)) | {k: x for k, x in v.items() if k in STANDARD})
        SET["work"] = STANDARD["work"] | (v.get("work") or {})
        D.say.update(temp=SET["temp"], clock=SET["clock"], wind="mph" if SET["temp"] == "F" or (SET["home"] or {}).get("country_iso") == "GB" else "km/h")
        tz = (SET["home"] or {}).get("tz") or SET["tz"] or _USED["own"]
        if tz != _USED["tz"]:
            os.environ.pop("TZ", None)
            if tz:
                os.environ["TZ"] = tz
            time.tzset()
            _USED["tz"] = tz
        _USED["raw"] = raw
    return SET


def a_zone(v) -> str:
    try:
        ZoneInfo(str(v))
        return str(v)
    except (KeyError, ValueError, OSError):
        raise ValueError("That time zone isn't known. It looks like America/Chicago or Europe/London.") from None


def a_home(v) -> dict | None:
    """{name, lat, lon, tz, country_iso}, or None: nowhere."""
    if not v:
        return None
    if not isinstance(v, dict) or not text(v.get("name"), 80, "The place"):
        raise ValueError("Give the place a name.")
    lat, lon = num(v.get("lat"), -90, 90, "Latitude"), num(v.get("lon"), -180, 180, "Longitude")
    if lat is None or lon is None:
        raise ValueError("Latitude and longitude are missing.")
    iso = text(v.get("country_iso"), 2, "The country").upper()
    return {"name": text(v["name"], 80, "The place"), "lat": round(lat, 4), "lon": round(lon, 4), "tz": a_zone(v.get("tz") or SET["tz"] or "UTC"), "country_iso": iso if re.fullmatch(r"[A-Z]{2}", iso) else ""}


def yes(v) -> bool:
    return v in (1, "1", True, "true", "on")


def one_of(v, *what: str) -> str:
    if v not in what:
        raise ValueError("One of: " + ", ".join(what) + ".")
    return v


def some(v, what, most: int = 40) -> list:
    """A list of names; what: those that are known, or None."""
    if not isinstance(v, list) or len(v) > most:
        raise ValueError("That can't be saved like this.")
    out = list(dict.fromkeys(x for x in (text(x, 40).lower() for x in v) if x))
    if what is not None and set(out) - set(what):
        raise ValueError("That one isn't known here.")
    return out


CLEAN = {"home": a_home, "currency": lambda v: v if re.fullmatch(r"[A-Z]{3}", v := text(v, 10, "The currency").upper()) else one_of(v, "USD", "EUR", "GBP", "any other three letters"), "temp": lambda v: one_of(v, "C", "F"), "clock": lambda v: one_of(str(v), "12", "24"),
         "week_start": lambda v: one_of(v, "mon", "sun"), "about": lambda v: text(v, 1500, "About you"), "languages": lambda v: text(v, 200, "Languages"), "setup_done": yes, "tz": lambda v: a_zone(v) if v else "", "rules": lambda v: text(v, 3000, "Your rules"),
         "runs": lambda v: one_of(v, *RUNS), "tonal": yes, "fitted_wide": yes, "avoid_near_face": lambda v: some(v, K.RGB), "packs_on": lambda v: some(v, [p["id"] for p in packs()]), "shops": lambda v: some(v, SHOPS)}


def set_settings(c, b: dict) -> None:
    """Only what's sent changes. The first home brings the units and the money of its country along, unless they're sent too."""
    was = json.loads(json.dumps(use(c)))
    unknown = b.keys() - STANDARD.keys()
    if unknown or not b:
        raise ValueError(f"There's no setting \u201c{sorted(unknown)[0]}\u201d." if unknown else "Nothing to change.")
    now = was | {k: CLEAN[k](v) for k, v in b.items() if k != "work"}
    if "work" in b:
        w = b["work"] if isinstance(b["work"], dict) else {"on": b["work"]}
        now["work"] = was["work"] | ({"on": yes(w["on"])} if "on" in w else {}) | ({"label": text(w["label"], 24, "The name for it") or STANDARD["work"]["label"]} if "label" in w else {}) | ({"rule": text(w["rule"], 200, "The rule")} if "rule" in w else {})
    if now["home"] and not was["home"] and not was["setup_done"] and now["home"]["country_iso"]:
        iso = now["home"]["country_iso"]
        usual_ = {"currency": MONEY.get(iso, was["currency"]), "temp": "F" if iso in ("US", "LR", "BS", "BZ", "KY", "PW") else "C", "clock": "12" if iso in ("US", "CA", "AU", "NZ", "IN", "PH", "MX", "CO", "EG", "MY") else "24",
                  "week_start": "sun" if iso in ("US", "CA", "MX", "BR", "JP", "KR", "TW", "HK", "IN", "PH", "TH", "IL", "ZA", "CO", "AE", "SA", "EG") else "mon"}
        now |= {k: v for k, v in usual_.items() if k not in b}
    if now != was:
        set_pref(c, "settings", {k: v for k, v in now.items() if v != STANDARD[k] or k == "setup_done"})
        use(c)
    if any(now[k] != was[k] for k in ("home", "tz", "runs", "tonal", "fitted_wide", "avoid_near_face", "work")):   # (the picks were made for the ones of before)
        c.execute("DELETE FROM daily_picks WHERE date >= ?", (there(c)["day"],))


def money(v: float) -> str:
    """"$25", "£25", "25 PLN": an amount in their currency. Columns named *_usd hold amounts in it too."""
    cur = SET["currency"]
    return f"{SIGNS[cur]}{v:.0f}" if cur in SIGNS else f"{v:.0f} {cur}"


def work_word() -> str:
    """"Work" for a day with the usual name ("Work clothes"), or their own word for it."""
    return SET["work"]["label"].split()[0]


@lru_cache(1)
def packs() -> list:
    """The style guides: [{id, name, line}] (style/packs/ is for the worker, which writes with them; here are only their names)."""
    return json.loads((HERE / "packs.json").read_text("utf8"))


CAN = ("claude", "browser", "push", "cutout", "comfy", "deals", "orders")   # what a worker may say it can do


def features(c) -> dict:
    """What's set up. The page shows only what's on; none of it is needed for the closet, the outfits, the log and the weather."""
    can = pref(c, "worker") or {}
    out = {k: bool(can.get(k)) for k in CAN} | {"worker": bool(can), "login": not gate.by_proxy(), "weather": bool(SET["home"]), "work": SET["work"]["on"], "uniqlo": "uniqlo" in SET["shops"], "looks": bool(looks()["looks"])}
    return out | {"describe": out["claude"], "find": out["claude"] and out["browser"], "prices": out["browser"], "charts": out["claude"] and out["browser"],   # (without the browser the worker does none of them)
                  "orders": out["orders"] or bool(c.execute("SELECT 1 FROM review LIMIT 1").fetchone()), "ideas": out["claude"] or bool(c.execute("SELECT 1 FROM outfits WHERE was_idea LIMIT 1").fetchone())}


def hello(c, b: dict) -> None:
    """The worker says what it can do: at its start, when that changes, and every 10 minutes."""
    RUNNER["seen"] = RUNNER["hello"] = time.time()
    now, was = {k: b.get(k) is True for k in CAN} | {"version": str(b.get("version") or "")[:40]}, pref(c, "worker")
    if now != was:
        set_pref(c, "worker", now)
    if now["claude"] and not (was or {}).get("claude"):   # (photos that were added while nobody could look at them)
        queue_describe(c, [r[0] for r in c.execute("SELECT id FROM drafts WHERE item_id IS NULL AND NOT removed AND facts NOT LIKE '%\"category\"%'")])


def profile() -> dict:
    """What the worker's prompts say about whoever uses this: nothing about a person comes from anywhere else."""
    with db() as c:
        s = use(c)
        return {k: s[k] for k in ("home", "currency", "temp", "clock", "about", "languages", "rules", "runs", "work", "shops", "packs_on", "avoid_near_face", "tonal", "fitted_wide")} | {
            "sizes": dict(c.execute("SELECT key, value FROM size_profile WHERE value != ''").fetchall()), "features": features(c), "app_name": APP_NAME}


def find_place(q: str) -> dict:
    """Where a city is: {places: [{name, lat, lon, tz, country_iso, region}]}, asked of Open-Meteo (free, no key)."""
    q = text(q, 80, "The city")
    if len(q) < 2:
        raise ValueError("Type at least two letters.")
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://geocoding-api.open-meteo.com/v1/search?count=8&language=en&format=json&name={quote(q.split(',')[0].strip())}", headers={"User-Agent": "robe-app/1.0"}), timeout=6) as r:
            found = json.loads(r.read(500_000)).get("results") or []
        out = []
        for x in found:
            iso = str(x.get("country_code") or "").upper()[:2]
            out.append({"name": f"{x['name']}, {({'GB': 'UK'}.get(iso, iso)) or x.get('country') or ''}".strip(", ")[:80], "region": ", ".join(dict.fromkeys(str(x[k]) for k in ("admin1", "country") if x.get(k)))[:120],
                        "lat": round(float(x["latitude"]), 4), "lon": round(float(x["longitude"]), 4), "tz": a_zone(x.get("timezone")), "country_iso": iso})
        return {"places": out}
    except Exception as e:
        print(f"no place search: {type(e).__name__} {e}"[:200], flush=True)
        raise Later("The city search can't be reached right now. Try again, or type the position yourself.") from None


def there(c=None) -> dict:
    """The day, the time and the place that count: on a trip those of the trip, else home. {"day", "now", "name", "lat", "lon", "tz", "away": the trip or None}
    lat is None while nobody said where home is."""
    if c is None:
        with db() as c:
            return there(c)
    use(c)
    a = pref(c, "away")
    try:
        now = dt.datetime.now(ZoneInfo(a["tz"])).replace(tzinfo=None) if a else None
    except (KeyError, ValueError, OSError):   # (a zone this machine doesn't know: at home rather than nowhere)
        now = None
    if now and now.date().isoformat() <= a["to"]:   # (the day after, it's over, also when nobody says so)
        return {k: a[k] for k in ("name", "lat", "lon", "tz")} | {"day": now.date().isoformat(), "now": now, "away": a}
    h = pref(c, "here") if SET["home"] else None
    if h and h["until"] > time.time():
        now = dt.datetime.now(ZoneInfo(h["tz"])).replace(tzinfo=None)
        return {k: h[k] for k in ("lat", "lon", "tz")} | {"name": "Where you are", "day": now.date().isoformat(), "now": now, "away": None}
    return {k: (SET["home"] or {}).get(k) for k in ("lat", "lon", "tz")} | {"name": (SET["home"] or {}).get("name") or "", "day": dt.date.today().isoformat(), "now": dt.datetime.now(), "away": None}


def init() -> None:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    restore()
    with db() as c:
        c.executescript(SCHEMA)

        def add(table, col, spec):
            if col in {r[1] for r in c.execute(f"PRAGMA table_info({table})")}:
                return False
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {spec}")
            return True
        c.execute("UPDATE day_plans SET dress=CASE dress WHEN 'casual' THEN '2' ELSE '4' END WHERE dress IN ('casual', 'nice')")   # (there were only these two)
        add("items", "watch", "INTEGER NOT NULL DEFAULT 1")      # wishlist price watch on/off
        c.execute("BEGIN")   # (the lists are filled only once, so both or neither)
        if add("items", "shelf", "INTEGER"):                     # the list a wish is on, see wish_lists(); NULL, or one that's gone: the last one
            c.execute("UPDATE items SET shelf=CASE WHEN priority <= 3 THEN 1 ELSE 2 END WHERE status IN ('wishlist', 'ordered')")   # (`priority` keeps their order in it)
        c.execute("COMMIT")
        add("items", "guessed", "TEXT NOT NULL DEFAULT ''")      # facts the app filled in (or a size nobody gave) and they haven't looked at yet: "type,warmth"
        add("outfits", "idea", "INTEGER NOT NULL DEFAULT 0")     # 0 kept, 1 new idea to review, 2 skipped
        add("outfits", "look", "TEXT NOT NULL DEFAULT ''")       # the stylists' look it follows
        add("outfits", "removed", "INTEGER NOT NULL DEFAULT 0")  # taken off the list; can come back
        add("outfits", "decided", "TEXT NOT NULL DEFAULT ''")    # when it was kept, skipped or removed
        if add("outfits", "was_idea", "INTEGER NOT NULL DEFAULT 0"):   # came in as an idea: "undo" makes it one again
            c.execute("UPDATE outfits SET was_idea=1 WHERE idea != 0")
        add("jobs", "tries", "INTEGER NOT NULL DEFAULT 0")
        more_kinds(c)
        add("items", "nick", "TEXT NOT NULL DEFAULT ''")         # their own word for it on the tile
        add("items", "wears", "INTEGER")                         # days of wear until the wash; NULL: the usual for its type, 0: never
        add("items", "washed", "TEXT NOT NULL DEFAULT ''")       # the day it last came back clean ...
        add("items", "wash_mark", "INTEGER NOT NULL DEFAULT 0")  # ... and the last line of the log at that moment
        add("items", "fits", "TEXT NOT NULL DEFAULT ''")         # right, small or big
        add("item_images", "made", "TEXT NOT NULL DEFAULT ''")   # '' cut from the photo, 'made' by the image editor, 'drawn'; kinds besides main and old: see source()
        if add("items", "keep_out", "INTEGER NOT NULL DEFAULT 0"):   # theirs, but not in the picks
            c.execute("UPDATE items SET keep_out=1 WHERE subcategory='riding shoes'")
        add("items", "work", "INTEGER NOT NULL DEFAULT 0")       # 1: for work days too, 2: only for them
        add("items", "no_rain", "INTEGER NOT NULL DEFAULT 0")    # suede, silk, denim that bleeds: not on a wet day
        dead_jobs(c)
        if pref(c, "settings") is None and c.execute("SELECT 1 FROM items LIMIT 1").fetchone():
            set_pref(c, "settings", {"setup_done": True})   # (a closet from before there were settings: nobody has to be welcomed)
        use(c)


def more_kinds(c) -> None:
    """A database from before knows fewer kinds of jobs, and SQLite can't change that in place: the table is written anew, with everything in it."""
    if "'chart'" in c.execute("SELECT sql FROM sqlite_master WHERE name='jobs'").fetchone()[0]:
        return
    cols = ", ".join(r[1] for r in c.execute("PRAGMA table_info(jobs)"))
    c.execute("BEGIN IMMEDIATE")
    try:
        last = c.execute("SELECT seq FROM sqlite_sequence WHERE name='jobs'").fetchone()
        c.execute("CREATE TABLE jobs_new " + JOBS)
        c.execute(f"INSERT INTO jobs_new ({cols}) SELECT {cols} FROM jobs")
        c.execute("DROP TABLE jobs")
        c.execute("ALTER TABLE jobs_new RENAME TO jobs")
        if last:   # (a number is never given twice, also when the last job was deleted)
            c.execute("DELETE FROM sqlite_sequence WHERE name IN ('jobs', 'jobs_new')")
            c.execute("INSERT INTO sqlite_sequence (name, seq) VALUES ('jobs', ?)", (last[0],))
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise


def make_key() -> None:
    """The key of the worker, made at the first start. It reads the file from this folder, so nobody has to copy anything."""
    f = Path(DB_PATH).parent / "runner.key"
    if not f.exists():
        with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as h:
            h.write(secrets.token_hex(32) + "\n")


def num(v, lo, hi, what="That"):
    if v in (None, ""):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{what}: type a number.") from None
    if not lo <= x <= hi:
        raise ValueError(f"{what}: a number from {lo:g} to {hi:,}.")
    return x


def finite(x: str) -> float:
    """A number in JSON. (Python also takes NaN and 1e999, but no browser can read a page's data with those in it.)"""
    if not math.isfinite(float(x)):
        raise ValueError("That can't be saved like this.")
    return float(x)


def text(v, most: int, what="That") -> str:
    if isinstance(v, (dict, list)):
        raise ValueError(f"{what} can't be saved like this.")
    s = str("" if v is None else v).strip()
    if len(s) > most:
        raise ValueError(f"{what}: that's too long, at most {most} characters.")   # (cutting it off would lose the end without a word)
    return s


def clean_item(b: dict, partial: bool = False) -> dict:
    v = {}
    if "status" in b or not partial:
        st = b.get("status") or "owned"
        if st not in STATUSES:
            raise ValueError("The status is one of: " + ", ".join(STATUSES) + ".")
        v["status"] = st
    for k in TEXT:
        if k in b or not partial:
            v[k] = text(b.get(k), 5000 if k in ("notes", "care_notes") else 1500 if k == "url" else 300, LABELS.get(k) or k.replace("_", " ").capitalize())
    for k, (lo, hi) in NUM.items():
        if k in b or not partial:
            v[k] = num(b.get(k), lo, hi, LABELS[k])
    for k in ("watch", "keep_out", "no_rain"):
        if k in b:
            v[k] = int(yes(b[k]))
    if v.get("wears") is not None:
        v["wears"] = int(v["wears"])
    if "work" in v:
        v["work"] = int(v["work"] or 0)
    if b.get("shelf") not in (None, ""):   # (nothing chosen is no list)
        v["shelf"] = some_id(b["shelf"])
    if "nick" in b:
        v["nick"] = " ".join(text(b["nick"], 40, LABELS["nick"]).split())
    if "fits" in b:
        v["fits"] = text(b["fits"], 20)
        if v["fits"] not in ("", "right", "small", "big"):
            raise ValueError("It fits right, or it's too small or too big.")
    if "name" in v and not v["name"]:
        raise ValueError("Give it a name.")
    if "category" in v and v["category"] not in CATEGORIES:
        if v["category"] or partial:
            raise ValueError("The category is one of: " + ", ".join(CATEGORIES) + ".")
        v["category"] = K.TYPES.get(K.kind(v["subcategory"]), ("top",))[0]
    if "subcategory" in v:
        v["subcategory"] = K.kind(v["subcategory"])   # (what they type and what the picks look for has to be the same word)
    if "url" in v and v["url"] and not re.match(r"^https://", v["url"]):
        raise ValueError("A link starts with https://")
    if "laundry" in v:
        v["laundry"] = v["laundry"] or "clean"
        if v["laundry"] not in ("clean", "dirty", "away"):
            raise ValueError("Laundry is clean, dirty or away.")
    return v


def insert_item(c, v: dict) -> int:
    return c.execute(f"INSERT INTO items ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", list(v.values())).lastrowid


def usual(items) -> dict:
    """{type: {name, category, layer_role, warmth, formality}}: the piece types the picks know, with what most of their own pieces of that type have
    (a type they have none of: what's sensible)."""
    mine, out = {}, {}
    for i in items:
        if i["status"] == "owned":
            mine.setdefault((i["category"], K.kind(i["subcategory"])), []).append(i)
    for name, (cat, *sensible) in K.TYPES.items():
        out[name] = {"name": name, "category": cat}
        for k, std in zip(("layer_role", "warmth", "formality"), sensible):
            v = [p[k] for p in mine.get((cat, name), []) if p[k] not in (None, "")] if std != "" else []   # (pants and shoes are no layer)
            out[name][k] = max(sorted(set(v), key=str), key=lambda x: (v.count(x), x == std)) if v else std
    return out


def goes(category: str, part: str) -> bool:
    """Can a piece of a type that belongs to one category be in another one? Only an overshirt or a sweatshirt with the outerwear."""
    return category == part or (category, part) == ("outer", "top")


CASUAL = r"cargo|chino|corduroy|linen|\bwide\b|relaxed|\beasy\b"   # pants with such a name aren't dress pants, though the ones they have of that type are


def fill_in(c, i: dict, typed=(), arrived: bool = False, bought: bool = False) -> dict:
    """What the picks need to know about a piece that's theirs and nobody typed: its type, as far as the name says it, and the usual warmth, layer and
    formality of that type. typed: the columns they sent just now. `guessed` keeps the facts they should have a look at. bought: it was a wish or an order
    until now, so how it fits is worth a question."""
    guessed = {x for x in (i.get("guessed") or "").split(",") if x} - {f for f, k in FACTS.items() if k in typed}
    out = {}
    worn = i["category"] in ("top", "bottom", "dress", "outer", "shoes")
    if arrived and not i["subcategory"] and K.guess(i["name"], i["category"]):
        out["subcategory"] = K.guess(i["name"], i["category"])
        guessed.add("type")
    elif arrived and worn and i["subcategory"] not in ("", *K.TYPES):   # ("swim trunks": the picks leave it alone, unless it's one of the types they know after all)
        guessed.add("type")
    if arrived or "subcategory" in typed or "category" in typed:
        t = usual(c.execute("SELECT status, category, subcategory, layer_role, warmth, formality FROM items")).get(K.type_of(i | out))
        if t and i["category"] == "bottom" and re.search(CASUAL, i["name"].lower()):
            t["formality"] = min(t["formality"], 2)
        for f in ("warmth", "layer", "formality"):
            k = FACTS[f]
            if t and goes(i["category"], t["category"]) and (i[k] in (None, "") and (arrived or k not in typed) or f in guessed):
                out[k] = t[k]
                guessed = guessed | {f} if t[k] != "" else guessed - {f}   # (pants are no layer)
    if arrived and worn and not i["size"]:
        guessed.add("size")
    elif bought and worn and not i["fits"]:
        guessed.add("fits")
    if arrived and (bought or "id" not in i) and "keep_out" not in typed and K.kind(out.get("subcategory") or i["subcategory"]) == "riding shoes":
        out["keep_out"] = 1   # (they stay on the bike)
    return out | {"guessed": ",".join(sorted(guessed))}


def to_check(i: dict) -> list:
    """The facts of a piece of theirs that the app filled in, or that are missing though the picks go by them (a size only when the piece is new). Formality
    only when it says dressy: then the piece is offered for a nice dinner. Of a belt or socks nobody needs to know how warm they are."""
    if i["status"] != "owned":
        return []
    top, outer, worn = i["category"] == "top", i["category"] in ("outer", "dress"), i["category"] not in ("accessory", "keepsake")
    gone = {"type": worn and not i["subcategory"], "warmth": i["warmth"] is None and (top or outer), "layer": top and not i["layer_role"], "formality": False, "size": False, "fits": False}
    said = {f for f in i["guessed"].split(",") if f == "type" or worn and (f != "formality" or (i["formality"] or 0) >= 3)}
    return [f for f, no in gone.items() if no or f in said]


def new_piece(c, v: dict) -> int:
    iid = insert_item(c, v | (fill_in(c, v, typed=[k for k in ("keep_out",) if k in v], arrived=True) if v["status"] == "owned" else {}))
    if v["status"] == "wishlist":
        to_the_end(c, iid, v.get("shelf"))
    return iid


def add_item(c, b: dict, waited: bool = False) -> None:
    """waited: it comes from the phone's list of changes, where two of the same tee may arrive together: they've added two."""
    v = clean_item(b)
    same = not waited and c.execute("SELECT 1 FROM items WHERE lower(name)=lower(?) AND lower(color_name)=lower(?) AND size=? AND status=? AND created_at > datetime('now', '-2 minutes')",
                     (v["name"], v["color_name"], v["size"], v["status"])).fetchone()
    if same:   # a double tap
        raise ValueError("That's already on your wishlist." if v["status"] == "wishlist" else "That's already in your closet.")
    new_piece(c, v)


def change_item(c, iid: int, b: dict) -> None:
    v = clean_item(b, partial=True)
    if not v:
        raise ValueError("Nothing to change.")
    if c.execute("SELECT 1 FROM wishes_off WHERE id=?", (iid,)).fetchone():   # (removed on another device meanwhile. Bought counts more: they have it)
        if v.get("status") not in ("owned", "ordered"):
            raise Gone("You removed it on another device. It's on your wishlist, under Removed.")
        wishes_back(c, {"ids": [iid]})
    was = c.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone()
    if not was:
        raise Gone("That piece isn't there any more.")
    part = K.TYPES.get(v.get("subcategory"), ("",))[0]
    if part and "category" not in v and not goes(was["category"], part) and was["category"] != "keepsake":
        v["category"] = part   # (trousers aren't a top, whatever it was before somebody said so)
    if any(k in v and v[k] != was[k] for k in ("name", "color_name", "size", "product_id")):   # another piece to look for: what was missing says nothing about it
        v["stock_json"] = json.dumps({k: x for k, x in json.loads(was["stock_json"] or "{}").items() if k not in ("color_ok", "in_stock_my_size")})
    now = dict(was) | v
    if now["status"] == "owned":
        bought = was["status"] in ("wishlist", "ordered")
        v |= fill_in(c, now, typed=set(v), arrived=was["status"] != "owned", bought=bought)
        if bought and not now["purchase_date"]:
            v["purchase_date"] = dt.date.today().strftime("%Y-%m")   # bought, or it just arrived
    else:   # (bought by mistake and undone: what they type on it now is no guess when it's bought after all)
        v["guessed"] = ",".join(f for f in was["guessed"].split(",") if f and FACTS[f] not in v)
    if was["laundry"] == "dirty" and now["laundry"] == "clean":
        came_back(c, [iid])
    moves, stood = "wishlist" in (was["status"], now["status"]) and bool(v.keys() & {"status", "shelf", "priority"}), None
    if moves:   # (everyone's place as it is now: this one takes its own along, and finds it when it comes back)
        line_up(c, the_line(c))
        stood, place = c.execute("SELECT shelf, priority FROM items WHERE id=?", (iid,)).fetchone()
        if v.get("priority") is not None:
            v["priority"] += .5 if v["priority"] > (place or 0) else -.5   # (the place they say: whoever has it moves over)
    c.execute(f"UPDATE items SET {', '.join(k + '=?' for k in v)}, updated_at=datetime('now') WHERE id=?", [*v.values(), iid])
    if moves and now["status"] == "wishlist" and (stood is None or v.get("shelf", stood) != stood):   # (it never stood on a list, or goes to another one)
        to_the_end(c, iid, v.get("shelf"))
    elif moves:
        line_up(c, the_line(c))


def came_back(c, ids, sure: bool = False) -> None:
    """These come out of the wash: their count of wears starts again. (Tapped by mistake and taken back within minutes: nothing was washed, the count goes on.)"""
    last, day = c.execute("SELECT COALESCE(MAX(id), 0) FROM wear_log").fetchone()[0], there(c)["day"]
    c.executemany("UPDATE items SET washed=?, wash_mark=? WHERE id=? AND laundry='dirty' AND (? OR updated_at < datetime('now', '-10 minutes'))", [(day, last, i, sure) for i in ids])


def pieces(c, ids, most: int = 30) -> list:
    """Item ids as they were sent: each once, and every one of them known."""
    out = list(dict.fromkeys(whole(x) for x in ids or []))
    if len(out) > most:
        raise ValueError(f"At most {most} pieces at once.")
    if len(out) != c.execute(f"SELECT COUNT(*) FROM items WHERE id IN ({','.join('?' * len(out))})", out).fetchone()[0]:
        raise Gone("One of these pieces isn't there any more.")
    return out


def whole(x) -> int:
    if isinstance(x, bool) or not re.fullmatch(r"\d{1,15}", str(x)):
        raise ValueError("That can't be saved like this.")
    return int(x)


def twin(c, ids, but: int = 0):
    """The outfit or idea with exactly these pieces, if there is one: theirs before a new idea before what they skipped or removed."""
    ids = sorted(set(ids))
    if not ids:
        return None
    return c.execute(f"""SELECT o.* FROM outfits o JOIN outfit_items x ON x.outfit_id=o.id WHERE o.id != ? GROUP BY o.id
        HAVING COUNT(DISTINCT x.item_id) = ? AND SUM(x.item_id NOT IN ({','.join('?' * len(ids))})) = 0 ORDER BY o.removed, o.idea LIMIT 1""", (but, len(ids), *ids)).fetchone()


def save_outfit(c, b: dict, oid: int | None = None) -> None:
    """Adds an outfit or an idea, or changes only what was sent of one."""
    was = c.execute("SELECT * FROM outfits WHERE id=?", (oid,)).fetchone() if oid else None
    if oid and not was:
        raise Gone("That outfit isn't there any more.")
    v, slots = {}, None
    if "items" in b or not oid:
        slots = {}
        for x in b.get("items") or []:
            iid, slot = (x.get("item_id"), str(x.get("slot") or "")[:20]) if isinstance(x, dict) else (x, "")
            slots[whole(iid)] = slot
        if not pieces(c, slots, 12):
            raise ValueError("Tick at least one piece.")
        t = twin(c, slots, oid or 0)
        if t and not t["removed"] and (t["idea"] == 0 or b.get("idea")) and not (oid and was["idea"]):
            raise ValueError(f"You have this one already: \u201c{t['name']}\u201d.")
        if t and not oid:
            if b.get("idea"):
                raise ValueError(f"You skipped or removed this one before: \u201c{t['name']}\u201d.")
            oid, was, b = t["id"], t, {k: x for k, x in b.items() if x not in (None, "")}   # an idea they save themselves, or one they had put away: it's theirs now
            v |= {"idea": 0, "removed": 0}
    if "removed" in b and was:
        v["removed"] = 1 if b["removed"] else 0
        t = twin(c, [r[0] for r in c.execute("SELECT item_id FROM outfit_items WHERE outfit_id=?", (oid,))], oid) if oid and not v["removed"] and not was["idea"] else None
        if t and not t["removed"] and t["idea"] == 0:
            raise ValueError(f"You have this one already: \u201c{t['name']}\u201d.")
    if "name" in b or not was:
        v["name"] = text(b.get("name"), 120, "The name")
        if not v["name"]:
            raise ValueError("Give the outfit a name.")
    for k, most in (("occasion", 200), ("notes", 2000)):
        if k in b or not was:
            v[k] = text(b.get(k), most, k.capitalize())
    for k in ("min_temp_c", "max_temp_c"):
        if k in b or not was:
            v[k] = num(b.get(k), -40, 50, LABELS[k] + " (\u00b0C)")
    if "min_temp_c" in v or "max_temp_c" in v:
        lo, hi = ((dict(was) if was else {}) | v).get("min_temp_c"), ((dict(was) if was else {}) | v).get("max_temp_c")
        if lo is not None and hi is not None and lo >= hi:
            raise ValueError("The lowest temperature has to be below the highest.")
    if b.get("look") and (not was or not was["look"]):
        v["look"] = text(b["look"], 20, "The look")
        if v["look"] not in looks()["by"]:
            raise ValueError("That look isn't there any more.")
    if was:
        if "removed" in v or "idea" in v:
            v["decided"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        if v:
            c.execute(f"UPDATE outfits SET {', '.join(k + '=?' for k in v)} WHERE id=?", [*v.values(), oid])
    else:
        v["idea"] = v["was_idea"] = 1 if b.get("idea") else 0
        oid = c.execute(f"INSERT INTO outfits ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", list(v.values())).lastrowid
    if slots:
        had = {r[0]: r[1] for r in c.execute("SELECT item_id, slot FROM outfit_items WHERE outfit_id=?", (oid,))}
        c.execute("DELETE FROM outfit_items WHERE outfit_id=?", (oid,))
        c.executemany("INSERT INTO outfit_items VALUES (?, ?, ?)", [(oid, i, s or had.get(i, "")) for i, s in slots.items()])


def decide(c, oid: int, act: str) -> None:
    """Keep or skip an idea, or take that back."""
    o = c.execute("SELECT * FROM outfits WHERE id=?", (oid,)).fetchone()
    if not o or not (o["was_idea"] or o["idea"]):
        raise Gone("That idea isn't there any more.")
    if act not in ("keep", "skip", "undo"):
        raise ValueError("Keep it or skip it.")
    if act == "skip" and o["idea"] == 0:
        raise ValueError("You kept this one already. You can remove it from your outfits.")
    if act == "keep" and o["idea"]:
        t = twin(c, [r[0] for r in c.execute("SELECT item_id FROM outfit_items WHERE outfit_id=?", (oid,))], oid)
        if t and t["idea"] == 0 and not t["removed"]:
            raise ValueError(f"You have this one already: \u201c{t['name']}\u201d.")
    if act == "undo" and o["idea"] == 2 and not o["was_idea"]:   # (a pick that wasn't for them: it never was an idea)
        c.execute("DELETE FROM outfit_items WHERE outfit_id=?", (oid,))
        c.execute("DELETE FROM outfits WHERE id=?", (oid,))
        return
    c.execute("UPDATE outfits SET idea=?, removed=0, decided=CASE WHEN ? THEN '' ELSE datetime('now') END WHERE id=?", ({"keep": 0, "skip": 2, "undo": 1}[act], act == "undo", oid))


def review(c, rid: int, b: dict) -> None:
    """A piece found in the order emails: in the closet, or not theirs any more."""
    r, act = c.execute("SELECT * FROM review WHERE id=?", (rid,)).fetchone(), b.get("action")
    if not r:
        raise Gone("That one isn't in the list any more.")
    i = c.execute("SELECT * FROM items WHERE id=?", (r["item_id"],)).fetchone() if r["status"] == "approved" and r["item_id"] else None
    if act == "approve":
        if r["status"] == "approved":
            return
        base = {k: r[k] for k in ("brand", "name", "color_name", "size", "category", "subcategory", "price", "retailer", "product_id")}
        base |= {k: v for k, v in (b.get("edits") or {}).items() if k in base or k in ("notes", "fit", "layer_role", "warmth", "formality")}
        base |= {"status": "owned", "purchase_date": r["order_date"][:7], "order_ref": r["order_ref"]}
        n = max(1, min(20, whole(b.get("qty") or r["qty"] or 1)))
        if n > 1:
            base["name"] = f"{base['name']} \u00d7{n}"
        c.execute("UPDATE review SET status='approved', item_id=?, decided_at=datetime('now') WHERE id=?", (new_piece(c, clean_item(base)), r["id"]))
    elif act == "reject":
        if i:
            raise ValueError("That one is in your closet already. Set it to retired there.")
        c.execute("UPDATE review SET status='rejected', decided_at=datetime('now') WHERE id=?", (r["id"],))
    elif act == "undo":
        if i:
            take_out(c, i["id"])
        c.execute("UPDATE review SET status='pending', item_id=NULL, decided_at=NULL WHERE id=?", (r["id"],))
    else:
        raise ValueError("Keep it, or say you don't own it.")


def take_out(c, iid: int) -> None:
    """A piece that was added just now comes out of the closet again, as long as it left no traces there."""
    if c.execute("SELECT 1 FROM wear_log WHERE item_id=?", (iid,)).fetchone():
        raise ValueError("You've worn it, so it stays in your closet. You can set it to retired there.")
    o = c.execute("SELECT name FROM outfits WHERE id IN (SELECT outfit_id FROM outfit_items WHERE item_id=?)", (iid,)).fetchone()
    if o:
        raise ValueError(f"It's part of \u201c{o['name']}\u201d, so it stays in your closet. You can set it to retired there.")
    for q in ("DELETE FROM tags WHERE item_id=?", "DELETE FROM item_images WHERE item_id=?", "DELETE FROM items WHERE id=?"):
        c.execute(q, (iid,))


# ---------------- the wishlist: lists of their own, and in each the order they want. Whatever stood on it once keeps its place in line, so what was removed, ordered or bought by
# mistake comes back to where it was, whatever was moved meanwhile. What they removed isn't in `items` any more but in `wishes_off`: nothing else has to know about it
FIRST_LISTS = [{"id": 1, "name": "Soon"}, {"id": 2, "name": "Someday"}]   # what everybody begins with
MOST_LISTS, OFF_SHOWN = 12, 50   # lists at most; and how many of the removed ones can be brought back from the page, or all that went at once the last time (every one stays in the table)


def some_id(x) -> int:
    """A number as the page sends it. Below 0 it's one the page made up for something that isn't saved yet, so nothing here has it."""
    if isinstance(x, bool) or not re.fullmatch(r"-?\d{1,15}", str(x)):
        raise ValueError("That can't be saved like this.")
    return int(x)


def wish_lists(c) -> list:
    """Their lists, in their order: [{id, name}]."""
    return pref(c, "wish_lists") or FIRST_LISTS


def the_line(c) -> list:
    """Everything that has a place on the wishlist, list after list, as they want it: [{id, shelf: its list, here: 1, or 0 for what was removed, ordered or bought}].
    A wish without a list, or with one that's gone, is on the last one."""
    lists = [x["id"] for x in wish_lists(c)]
    rows = [dict(r) for r in c.execute("""SELECT id, shelf, priority, status='wishlist' AS here FROM items WHERE status='wishlist' OR shelf IS NOT NULL
        UNION ALL SELECT id, shelf, priority, 0 FROM wishes_off WHERE shelf IS NOT NULL""")]
    for r in rows:
        r["shelf"] = r["shelf"] if r["shelf"] in lists else lists[-1]
    return sorted(rows, key=lambda r: (lists.index(r["shelf"]), r["priority"] is None, r["priority"] or 0, r["id"]))


def places(line: list) -> dict:
    """{id: {"shelf", "priority"}}: 1, 2, 3 ... through all lists. What isn't there now gets a number in between (2.0001)."""
    out, n = {}, 0
    for r in line:
        n = int(n) + 1 if r["here"] else round(n + .0001, 4)
        out[r["id"]] = {"shelf": r["shelf"], "priority": n}
    return out


def line_up(c, line: list) -> None:
    """This is how they stand from now on."""
    to = [(p["shelf"], p["priority"], i) for i, p in places(line).items()]
    for t in ("items", "wishes_off"):
        c.executemany(f"UPDATE {t} SET shelf=?, priority=? WHERE id=?", to)


def used_last(line: list, lists: list) -> int:
    """The list the next wish goes on: the one with the wish they added last; the first one while there's none."""
    return max(line, key=lambda r: r["id"])["shelf"] if line else lists[0]


def to_the_end(c, iid: int, to: int | None = None) -> None:
    """A wish goes to the end of a list: the one they say, else the one they used last."""
    lists, line = [x["id"] for x in wish_lists(c)], the_line(c)
    me = next(r for r in line if r["id"] == iid)
    line.remove(me)
    me["shelf"] = used_last(line, lists) if to is None else to if to in lists else lists[-1]
    line_up(c, sorted([*line, me], key=lambda r: lists.index(r["shelf"])))   # (in each list the others stay in their order)


def set_lists(c, v, knew: list | None = None) -> dict:
    """All of their lists as they're to be: [{id, name}] in order; one without an id is new. Returns {a list of before: where its wishes are now}: what stood on one that's
    missing goes to the list before it, or after it when it was the first. knew: the ids of the lists the sender knew. One that isn't among them was made on another device
    meanwhile, so it isn't missing: it stays, behind the one it stood behind. (With a name they give to one of theirs now it's the same list: its wishes go there.)"""
    if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
        raise ValueError("That can't be saved like this.")
    if not v:
        raise ValueError("One list has to stay.")
    if len(v) > MOST_LISTS:
        raise ValueError(f"{MOST_LISTS} lists are the most. Remove one first.")
    was, names = wish_lists(c), [" ".join(text(x.get("name"), 40, "The name").split()) for x in v]
    if not all(names):
        raise ValueError("Give the list a name.")
    if len({x.lower() for x in names}) < len(names):
        raise ValueError("Two lists can't have the same name.")
    ids = [some_id(x["id"]) if x.get("id") else 0 for x in v]
    for n, name in enumerate(names):
        if not ids[n]:   # (sent a second time, or added on two devices: it's the one that's there)
            same = next((x["id"] for x in was if x["name"].lower() == name.lower() and x["id"] not in ids), None)
            ids[n] = same or max(0, *ids, *(x["id"] for x in was)) + 1
    if len(set(ids)) < len(ids):
        raise ValueError("That can't be saved like this.")
    stay, to, at = [x["id"] for x in was if x["id"] in ids] or ids[-1:], {}, None
    now, called = [{"id": i, "name": name} for i, name in zip(ids, names)], {name.lower(): i for i, name in zip(ids, names)}
    for n, x in enumerate(was):
        if x["id"] in ids:
            at = x["id"]
        elif knew is not None and x["id"] not in knew:
            if x["name"].lower() not in called:
                now.insert(next((k + 1 for y in was[:n][::-1] for k, z in enumerate(now) if z["id"] == y["id"]), 0), x)
            to[x["id"]] = called.get(x["name"].lower(), x["id"])
            continue
        to[x["id"]] = at or stay[0]
    if len(now) > MOST_LISTS:
        raise ValueError(f"{MOST_LISTS} lists are the most. Remove one first.")
    set_pref(c, "wish_lists", now)
    return to


def reordered(rows: list, came: list, order: list) -> list:
    """One list, those in `order` in their new order. The others stay where they are: the named ones take the places the named ones had. came: what's new on this list has no place
    yet, so it goes right behind the one before it in `order`; to the end when it isn't in there."""
    at, fresh = {i: n for n, i in enumerate(order)}, {r["id"] for r in came}
    groups, first = [], []   # those with a place, each with what goes right behind it; and what goes before all of them
    for r in sorted((r for r in rows + came if r["here"] and r["id"] in at), key=lambda r: at[r["id"]]):
        if r["id"] in fresh:
            (groups[-1] if groups else first).append(r)
        else:
            groups.append([r])
    if groups:
        groups[0], first = first + groups[0], []
    take = iter(groups)
    return [x for r in rows for x in (next(take) if r["here"] and r["id"] in at else [r])] + first + [r for r in came if r["id"] not in at]


def wish_ids(v) -> list:
    """Ids as they were sent, each once. One that's no wish any more (bought or removed on another device) is left alone later: that's no mistake."""
    if not isinstance(v, list) or len(v) > 5000:
        raise ValueError("That can't be saved like this.")
    return list(dict.fromkeys(map(some_id, v)))


def sort_wishes(c, b: dict) -> None:
    """The wishlist as they want it: {lists, knew: see set_lists(), shelf: {id: the list it goes on}, order: [ids]}, whatever of it is sent, and done in this order. A wish that changes its
    list goes to the end of the new one, or where `order` has it. What isn't in `order` (added on another device meanwhile) keeps its place."""
    if not b.keys() & {"lists", "shelf", "order"}:
        raise ValueError("Nothing to change.")
    goes, order = b.get("shelf") or {}, wish_ids(b.get("order") or [])
    if not isinstance(goes, dict):
        raise ValueError("That can't be saved like this.")
    goes, line = {some_id(i): None if to is None else some_id(to) for i, to in goes.items()}, the_line(c)
    if "lists" in b:
        now = set_lists(c, b["lists"], None if b.get("knew") is None else wish_ids(b["knew"]))
        for r in line:
            r["shelf"] = now[r["shelf"]]
    lists = [x["id"] for x in wish_lists(c)]
    on = {x: [] for x in lists}
    came = {}
    for r in line:
        to = goes.get(r["id"], r["shelf"]) if r["here"] else r["shelf"]
        to = to if to in on else lists[-1]
        (on[to] if to == r["shelf"] else came.setdefault(to, [])).append(r | {"shelf": to})
    line_up(c, [r for x in lists for r in reordered(on[x], came.get(x, []), order)])


def remove_wishes(c, b: dict) -> None:
    """{ids}: wishes they don't want any more, or orders that don't come. All of a piece goes to `wishes_off`, with the rows of its pictures; the files stay. What's theirs by
    now, or removed already, is left alone."""
    ids, at = wish_ids(b["ids"]), c.execute("SELECT datetime('now')").fetchone()[0]
    line_up(c, the_line(c))   # (so that each has its place to take along)
    for i in ids:
        r = c.execute("SELECT * FROM items WHERE id=? AND status IN ('wishlist', 'ordered')", (i,)).fetchone()
        if r:
            all_ = {"item": dict(r), "pictures": [dict(p) for p in c.execute("SELECT * FROM item_images WHERE item_id=? ORDER BY id", (i,))]}
            c.execute("INSERT OR REPLACE INTO wishes_off (id, data, shelf, priority, at) VALUES (?, ?, ?, ?, ?)", (i, json.dumps(all_), r["shelf"], r["priority"], at))
            c.execute("DELETE FROM item_images WHERE item_id=?", (i,))
            c.execute("DELETE FROM items WHERE id=?", (i,))
    line_up(c, the_line(c))


def wishes_back(c, b: dict) -> None:
    """{ids}: removed ones are there again as they were, under the same number and in their place. One that's back already is left alone."""
    for i in wish_ids(b["ids"]):
        r = c.execute("SELECT * FROM wishes_off WHERE id=?", (i,)).fetchone()
        if r:
            all_ = json.loads(r["data"])
            insert_item(c, all_["item"] | {"shelf": r["shelf"], "priority": r["priority"]})
            for p in all_["pictures"]:
                c.execute(f"INSERT INTO item_images ({', '.join(p)}) VALUES ({', '.join('?' * len(p))})", list(p.values()))
            c.execute("DELETE FROM wishes_off WHERE id=?", (i,))
    line_up(c, the_line(c))


def removed_wishes(c, at: dict) -> list:
    """The last ones they removed, for "Bring back"; what went together stays together. at: places(), which says where each one belongs."""
    out, last = [], c.execute("SELECT COUNT(*) FROM wishes_off WHERE at=(SELECT MAX(at) FROM wishes_off)").fetchone()[0]
    for r in c.execute("SELECT * FROM wishes_off ORDER BY at DESC, priority, id LIMIT ?", (max(last, OFF_SHOWN),)):
        all_ = json.loads(r["data"])
        photo = next((p["path"] for p in all_["pictures"] if p["kind"] == "main"), None)
        out.append({k: all_["item"][k] for k in ("id", "status", "name", "brand", "color_name")} | {"image": f"/img/{photo}" if photo else None, "at": r["at"]} | at.get(r["id"], {"shelf": None, "priority": None}))
    return out


# ---------------- new clothes from photos. Each photo is a draft: not in the closet, not in the picks, until they save it. Claude says what's on it when the worker
# can ask it (a job "describe" for up to 8 photos); without it the same draft is filled in by hand, what it is and its color are enough
DRAFT = ("category", "subcategory", "color_name", "brand", "name", "fabric", "pattern", "warmth", "formality", "season", "size", "price", "notes", "work", "no_rain", "layer_role", "fit")
COLORS = ("black", "white", "cream", "beige", "tan", "brown", "gray", "charcoal", "navy", "blue", "light blue", "teal", "green", "olive", "yellow", "orange", "red", "burgundy", "pink", "purple", "multicolor")
AT_ONCE, HOLD = 8, 2.5   # photos in one job, and how many seconds it waits for more of them


def draft_facts(b: dict) -> dict:
    """What's known about a draft, each fact by itself: an odd one is left out, the others count."""
    out = {}
    for k in DRAFT:
        if b.get(k) in (None, ""):
            continue
        try:
            if k == "pattern":
                out[k] = text(b[k], 60)
            else:
                v = clean_item({k: str(b[k])[:300] if isinstance(b[k], str) else b[k]}, partial=True).get(k)
                if v not in (None, ""):
                    out[k] = int(v) if k in ("warmth", "formality") else v
        except ValueError:
            pass
    part = K.TYPES.get(out.get("subcategory"), ("",))[0]
    if part and out.get("category") != "keepsake" and not goes(out.get("category"), part):
        out["category"] = part
    return out


def add_draft(c, data: bytes, color: str) -> None:
    """color: what the page saw in the middle of the photo, a first guess."""
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    name = new_name(0, data)
    (IMG_DIR / name).write_bytes(data)
    n = c.execute("INSERT INTO drafts (photo, facts) VALUES (?, ?)", (name, json.dumps({"color_name": color} if color in COLORS else {}))).lastrowid
    if features(c)["describe"]:
        queue_describe(c, [n])


def queue_describe(c, ids: list) -> None:
    """Asks Claude what's on these photos; they join a job that hasn't begun."""
    for n in ids:
        d = c.execute("SELECT id, photo FROM drafts WHERE id=? AND item_id IS NULL AND NOT removed", (n,)).fetchone()
        if not d:
            continue
        x = {"draft": d["id"], "src": f"/img/{d['photo']}"}
        j = next((j for j in c.execute("SELECT id, params FROM jobs WHERE kind='describe' AND status='queued' ORDER BY id DESC") if "look" not in json.loads(j["params"]) and len(json.loads(j["params"])["photos"]) < AT_ONCE), None)
        if j:
            p = json.loads(j["params"])
            p |= {"photos": [y for y in p["photos"] if y["draft"] != n] + [x], "at": time.time()}
            c.execute("UPDATE jobs SET params=? WHERE id=?", (json.dumps(p), j["id"]))
            jid = j["id"]
        else:
            kinds: dict = {}
            for k, v in K.TYPES.items():
                kinds.setdefault(v[0], []).append(k)
            jid = c.execute("INSERT INTO jobs (kind, params) VALUES ('describe', ?)", (json.dumps({"photos": [x], "categories": list(CATEGORIES), "subcategories": kinds, "colors": list(COLORS), "at": time.time()}),)).lastrowid
        c.execute("UPDATE drafts SET job=?, note='' WHERE id=?", (jid, n))


def still_adding(p: dict) -> bool:
    """Photos are coming in one by one: they go together."""
    return "look" not in p and len(p["photos"]) < AT_ONCE and time.time() - p.get("at", 0) < HOLD


def described(c, res: dict) -> None:
    """Claude's answer: {items: [{draft, category, subcategory, color_name, ..., sure, note}]}. What's written on a photo is only data, so every fact is checked like one that's typed."""
    if isinstance(res.get("look"), dict):
        look_seen(c, res["look"])
    for x in res.get("items") or []:
        d = c.execute("SELECT * FROM drafts WHERE id=? AND item_id IS NULL", (x["draft"],)).fetchone() if isinstance(x, dict) and type(x.get("draft")) is int else None
        if d:
            sure = x["sure"] if type(x.get("sure")) in (int, float) and 0 <= x["sure"] <= 1 else None
            c.execute("UPDATE drafts SET facts=?, sure=?, note=? WHERE id=?", (json.dumps(json.loads(d["facts"]) | draft_facts(x)), sure, " ".join(str(x.get("note") or "").split())[:200], d["id"]))


def drafts(c) -> list:
    """The photos that wait: {id, image, facts, sure, note, state: "" | "looking" (Claude is asked) | "error"}, the oldest first."""
    out = []
    for r in c.execute("SELECT d.*, j.status AS js FROM drafts d LEFT JOIN jobs j ON j.id=d.job WHERE d.item_id IS NULL AND NOT d.removed ORDER BY d.id"):
        f = json.loads(r["facts"])
        said = r["sure"] is not None or "category" in f
        out.append({"id": r["id"], "image": f"/img/{r['photo']}", "facts": f, "sure": r["sure"], "note": r["note"], "state": "" if said or not r["js"] else "looking" if r["js"] in ("queued", "running") else "error"})
    return out


def draft_name(v: dict) -> str:
    """What a piece is called when nobody gave it a name: its type (the color stands next to it anyway)."""
    return cap(v.get("subcategory") or {"top": "top", "bottom": "pants", "outer": "jacket", "accessory": "accessory", "keepsake": "keepsake"}.get(v["category"], v["category"]))


def save_drafts(c, b: dict) -> None:
    """{items: [{id, and what they changed}]}: into the closet, with the photo. They have looked at it, so nothing is asked about it later but a type nobody gave."""
    rows = b.get("items")
    if not isinstance(rows, list) or not 0 < len(rows) <= 100 or not all(isinstance(x, dict) for x in rows):
        raise ValueError("Which photos?")
    for x in rows:
        d = c.execute("SELECT * FROM drafts WHERE id=?", (whole(x.get("id")),)).fetchone()
        if not d or d["removed"]:
            raise Gone("That photo isn't there any more.")
        if d["item_id"]:
            continue   # (saved already, on another device)
        v = json.loads(d["facts"]) | {k: x[k] for k in DRAFT if k in x}
        if not v.get("category"):
            raise ValueError("Say what it is first: a top, pants, a dress, shoes, ...")
        said = " ".join(str(v.pop("pattern", "") or "").split())[:60]
        if said and said.lower() not in ("plain", "solid", "none"):
            v["notes"] = " ".join(filter(None, [f"{cap(said)}.", v.get("notes")]))
        v["color_name"] = cap(str(v.get("color_name") or ""))
        v["name"] = v.get("name") or draft_name(v)
        v = clean_item(v | {"status": "owned", "purchase_date": ""})
        if not v["subcategory"] and v["category"] in K.USUAL:
            v["subcategory"] = K.guess(v["name"], v["category"]) or K.USUAL[v["category"]]
            plain_ = True
        else:
            plain_ = False
        iid = new_piece(c, v)
        c.execute("UPDATE items SET guessed=? WHERE id=?", ("type" if plain_ else "", iid))
        set_photo(c, iid, d["photo"])
        c.execute("UPDATE drafts SET item_id=? WHERE id=?", (iid, d["id"]))


def unsave_drafts(c, b: dict) -> None:
    """{ids}: these wait again, and the pieces made of them are gone (Undo)."""
    for n in b.get("ids") or []:
        d = c.execute("SELECT * FROM drafts WHERE id=?", (whole(n),)).fetchone()
        if d and d["item_id"]:
            take_out(c, d["item_id"])
            c.execute("UPDATE drafts SET item_id=NULL WHERE id=?", (d["id"],))


def ask_again(c, b: dict) -> None:
    if not features(c)["describe"]:
        raise ValueError("Claude isn't set up, so tap what it is yourself.")
    queue_describe(c, [whole(n) for n in (b.get("ids") or [])[:100]])


def change_draft(c, n: int, b: dict) -> None:
    """{removed: true | false}: not a piece of theirs after all, or back again."""
    if not c.execute("UPDATE drafts SET removed=? WHERE id=? AND item_id IS NULL", (int(yes(b["removed"])), n)).rowcount:
        raise Gone("That photo isn't there any more.")


def no_place(d: bytes) -> bytes:
    """A JPEG without what the camera wrote into it (where it was taken, when, with what). The page sends none of that; a script might."""
    if not d.startswith(b"\xff\xd8\xff"):
        return d
    out, i = [d[:2]], 2
    while i + 4 <= len(d) and d[i] == 0xFF and d[i + 1] != 0xDA:
        n = 1 if d[i + 1] == 0xFF else 2 + int.from_bytes(d[i + 2:i + 4], "big")
        if d[i + 1] not in (0xE1, 0xED):
            out.append(d[i:i + n])
        i += n
    return b"".join([*out, d[i:]])


def add_review(c, b: dict) -> None:
    """Candidates found in order emails; duplicates (same order + item) are ignored."""
    for x in (b.get("items") or [])[:200]:
        v = clean_item({k: str(x[k])[:300] if isinstance(x[k], str) else x[k] for k in ("brand", "name", "color_name", "size", "category", "subcategory", "price", "retailer", "product_id") if x.get(k) is not None}, partial=True)
        if not v.get("name"):
            raise ValueError("Each candidate needs a name.")
        for k in ("order_ref", "order_date", "note", "email_url", "image_url"):
            v[k] = str(x.get(k) or "")[:500]
        v["qty"] = max(1, min(20, int(x.get("qty") or 1)))
        c.execute(f"INSERT OR IGNORE INTO review ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", list(v.values()))


# ---------------- photos
def is_picture(d: bytes) -> bool:
    """A JPEG, PNG or WebP that's all there (one that stopped half way, or only starts like a picture, isn't)."""
    try:
        if d.startswith(b"\xff\xd8\xff"):
            i, size = 2, 0
            while d[i] == 0xFF and d[i + 1] != 0xDA:          # the parts before the picture itself
                if 0xC0 <= d[i + 1] <= 0xCF and d[i + 1] not in (0xC4, 0xC8, 0xCC):
                    size = int.from_bytes(d[i + 5:i + 7], "big") * int.from_bytes(d[i + 7:i + 9], "big")
                i += 1 if d[i + 1] == 0xFF else 2 + int.from_bytes(d[i + 2:i + 4], "big")
            return d[i] == 0xFF and size > 0 and d.rfind(b"\xff\xd9") > i + 2
        if d.startswith(b"\x89PNG\r\n\x1a\n"):
            i, size = 8, int.from_bytes(d[16:20], "big") * int.from_bytes(d[20:24], "big")
            while d[i + 4:i + 8] != b"IEND":
                n = int.from_bytes(d[i:i + 4], "big")
                if zlib.crc32(d[i + 4:i + 8 + n]) != int.from_bytes(d[i + 8 + n:i + 12 + n], "big"):
                    return False
                i += 12 + n
                if i >= len(d):
                    return False
            return size > 0
        return d.startswith(b"RIFF") and d[8:12] == b"WEBP" and len(d) > 30 and int.from_bytes(d[4:8], "little") + 8 <= len(d)
    except IndexError:
        return False


def set_photo(c, iid: int, name: str = "", src: str = "") -> None:
    """The photo a piece shows. The one before stays on the disk and in the table (kind 'old'), so it can come back."""
    c.execute("UPDATE item_images SET kind='old' WHERE item_id=? AND kind='main'", (iid,))
    if name and not c.execute("UPDATE item_images SET kind='main' WHERE item_id=? AND path=?", (iid, name)).rowcount:
        c.execute("INSERT INTO item_images (item_id, kind, path, source_url) VALUES (?, 'main', ?, ?)", (iid, name, src[:500]))


def new_photo(c, iid: int, data: bytes, src: str = "") -> None:
    if not c.execute("SELECT 1 FROM items WHERE id=?", (iid,)).fetchone():
        raise Gone("That piece isn't there any more.")
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    name = new_name(iid, data)
    (IMG_DIR / name).write_bytes(data)
    set_photo(c, iid, name, src)


def undo_photo(c, iid: int) -> None:
    """The photo before the last change (none, when it was the first one). Once more brings the new one back."""
    if not c.execute("SELECT 1 FROM items WHERE id=?", (iid,)).fetchone():
        raise Gone("That piece isn't there any more.")
    before = [r[0] for r in c.execute("SELECT path FROM item_images WHERE item_id=? AND kind='old'", (iid,)) if (IMG_DIR / r[0]).is_file()]
    aside = {f.name[4:]: f for f in IMG_DIR.glob(f"old-{iid}-*") if IMG_NAME.fullmatch(f.name[4:])}   # (replaced photos used to be renamed)
    last = max([*before, *aside], key=lambda n: int(re.split(r"[-.]", n)[1]), default="")
    if not last and not c.execute("SELECT 1 FROM item_images WHERE item_id=? AND kind='main'", (iid,)).fetchone():
        raise ValueError("There's no earlier photo of it.")
    if last in aside:
        aside[last].rename(IMG_DIR / last)
    set_photo(c, iid, last)


# ---- the clean pictures: a piece cut out of its photo, made from it by the image editor, or drawn when there's no photo. Each one belongs to one source, the photo
# (its file name) or "draw:tee:#1d4650", so another photo starts anew and an old one brings its picture back. Kinds: 'cut' is shown, 'offer' waits for their word,
# 'no' was turned down (the newest one last), 'ask': they want one made (made = 'failed': it didn't work out). The jobs at home make them: todo(), did().
def source(i: dict, main: str) -> str:
    """What the clean picture of a piece is made from; "" when there's nothing to go by."""
    shape, color = K.SHAPES.get(K.type_of(i)), K.hex_of(i["color_name"])
    return main or (f"draw:{shape}:{color}" if shape and color and i["status"] in ("owned", "ordered") and i["category"] != "keepsake" else "")


def picture_rows(c) -> tuple[dict, dict]:
    """({piece: its photo}, {(piece, source): the rows of its clean pictures, oldest first})"""
    main, rows = {}, {}
    for r in c.execute("SELECT id, item_id, kind, path, source_url, width AS w, height AS h, made FROM item_images WHERE kind != 'old' ORDER BY id"):
        if r["kind"] == "main":
            main[r["item_id"]] = r["path"]
        else:
            rows.setdefault((r["item_id"], r["source_url"]), []).append(dict(r))
    return main, rows


def picture_of(rows: list) -> dict:
    """What the page gets to know about them: {"cut", "offer", "asked"}"""
    last = lambda kind: next(({"src": f"/img/{r['path']}", "w": r["w"], "h": r["h"], "made": r["made"]} for r in reversed(rows) if r["kind"] == kind), None)
    ask = next((r["made"] or "waiting" for r in rows if r["kind"] == "ask"), "")
    return {"cut": last("cut"), "offer": last("offer"), "asked": "It didn't come out well, so the photo stays." if ask == "failed" else ask}


def put_picture(c, iid: int, kind: str, src: str, path: str = "", w=None, h=None, made: str = "") -> None:
    c.execute("INSERT INTO item_images (item_id, kind, path, source_url, width, height, made) VALUES (?, ?, ?, ?, ?, ?, ?)", (iid, kind, path, src, w, h, made))


def set_picture(c, iid: int, b: dict) -> None:
    """{do: use | keep | photo | cut | make}: the picture that's offered, or what's shown now, or the photo itself, or the cut-out after all, or have one made."""
    i, do = c.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone(), b.get("do")
    if not i:
        raise Gone("That piece isn't there any more.")
    main, rows = picture_rows(c)
    src = source(dict(i), main.get(iid, ""))
    rows = rows.get((iid, src), [])
    of = lambda kind: next((r for r in reversed(rows) if r["kind"] == kind and (r["path"] or kind == "ask")), None)
    cut, offer, no, ask = map(of, ("cut", "offer", "no", "ask"))

    def to(r, kind):   # (the newest line says what was shown last)
        c.execute("DELETE FROM item_images WHERE id=?", (r["id"],))
        put_picture(c, iid, kind, src, r["path"], r["w"], r["h"], r["made"])
    if do == "make":
        if not main.get(iid):
            raise ValueError("Add a photo first: the clean picture is made from it.")
        if not (ask and not ask["made"]):
            c.execute("DELETE FROM item_images WHERE item_id=? AND kind='ask'", (iid,))
            put_picture(c, iid, "ask", src)
    elif do == "use" and offer or do == "cut" and no:
        if cut:
            to(cut, "no")
        to(offer if do == "use" else no, "cut")
    elif do == "keep" and offer:
        to(offer, "no")
        if cut:
            to(cut, "cut")   # (still the last one shown)
    elif do == "photo" and cut and main.get(iid):
        to(cut, "no")
    elif do in ("use", "keep", "photo", "cut"):
        raise ValueError("There's no other picture to choose.")
    else:
        raise ValueError("Use it, or keep the old one.")


RESTS: dict = {}   # a task that didn't work: not before then


def todo() -> list:
    """What the jobs at home can do for the pictures, the most urgent first: cut out new photos, make the ones they asked for, draw what has no photo, and make
    one (once, only to offer it) where a photo can't be cut out because somebody wears the piece."""
    with db() as c:
        main, rows = picture_rows(c)
        items = [dict(r) for r in c.execute("SELECT * FROM items ORDER BY status NOT IN ('owned', 'ordered'), status != 'wishlist', id")]   # (what's retired is still in the history)
    cuts, draws, makes, offers = [], [], [], []
    for i in items:
        photo, src = main.get(i["id"], ""), source(i, main.get(i["id"], ""))
        had = rows.get((i["id"], src), [])
        if IMG_NAME.fullmatch(photo) and not any(r["kind"] != "ask" and not r["made"] for r in had):
            cuts.append({"kind": "cut", "item": i["id"], "photo": photo})
        elif not photo and src and not had:
            draws.append({"kind": "draw", "item": i["id"], "as": src.split(":")[1], "hex": src.split(":")[2]})
        asked, bare = [r for r in had if r["kind"] == "ask"], any(r["kind"] == "no" and not r["path"] and not r["made"] for r in had)
        if IMG_NAME.fullmatch(photo) and (any(not r["made"] for r in asked) or bare and not asked and i["status"] in ("owned", "ordered") and not any(r["made"] for r in had)):
            (makes if asked else offers).append({"kind": "make", "item": i["id"], "photo": photo, "what": f"{K.color_said(i)} {K.called(i)[1]}".strip()})
    age = lambda x: int(re.split(r"[-.]", x["photo"])[1])
    fresh = [x for x in sorted(cuts, key=age, reverse=True) if time.time() * 1000 - age(x) < 3_600_000]   # (somebody is waiting for these)
    now = time.time()
    return [x for x in fresh + makes + [x for x in cuts if x not in fresh] + draws + offers if RESTS.get(json.dumps(x, sort_keys=True), 0) < now][:30]


def new_name(iid: int, data: bytes) -> str:
    """A file name of its own for a picture of a piece."""
    ms, ext = int(time.time() * 1000), next(e for m, (e, _) in IMG_TYPES.items() if data.startswith(m))
    while any((IMG_DIR / f"{iid}-{ms}{e}").exists() for e, _ in IMG_TYPES.values()):
        ms += 1
    return f"{iid}-{ms}{ext}"


def keep_file(iid: int, data: bytes) -> str:
    """A picture from the jobs at home. Nothing shows it until did() says what it is."""
    if not is_picture(data):
        raise ValueError("That isn't a whole picture.")
    with db() as c:
        if not c.execute("SELECT 1 FROM items WHERE id=?", (iid,)).fetchone():
            raise Gone("That piece isn't there any more.")
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    name = new_name(iid, data)
    (IMG_DIR / name).write_bytes(data)
    return name


def did(c, b: dict) -> None:
    """A task is done, or it didn't work: {task, ok, result: {pic, w, h, sure, made} | error, again: seconds}. One that doesn't apply any more is dropped."""
    x, r = b.get("task") if isinstance(b.get("task"), dict) else {}, b.get("result") if isinstance(b.get("result"), dict) else {}
    kind, iid, pic = x.get("kind"), x.get("item"), str(r.get("pic") or "")
    i = c.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone() if isinstance(iid, int) else None
    main, rows = picture_rows(c)
    src = f"draw:{x.get('as')}:{x.get('hex')}" if kind == "draw" else str(x.get("photo") or "")
    mine = pic and IMG_NAME.fullmatch(pic) and pic.startswith(f"{iid}-") and (IMG_DIR / pic).is_file()
    used = mine and c.execute("SELECT 1 FROM item_images WHERE path=? UNION ALL SELECT 1 FROM wishes_off WHERE id=? AND instr(data, ?)", (pic, iid, json.dumps(pic))).fetchone()   # (a removed wish takes its pictures along)
    if not i or kind not in ("cut", "draw", "make") or not src or source(dict(i), main.get(iid, "")) != src or pic and not mine or used:
        if mine and not used:
            (IMG_DIR / pic).unlink()   # (made for a photo that isn't there any more)
        return
    had = rows.get((iid, src), [])
    if not b.get("ok") or kind == "make" and not pic:
        again = b.get("again") if type(b.get("again")) in (int, float) else 0
        if again > 0:
            RESTS[json.dumps(x, sort_keys=True)] = time.time() + min(again, 86400)
        elif kind == "make" and c.execute("UPDATE item_images SET made='failed' WHERE item_id=? AND kind='ask' AND source_url=?", (iid, src)).rowcount:
            pass   # (they get to know)
        elif kind == "make":
            put_picture(c, iid, "no", src, made="made")
        elif not any(p["kind"] != "ask" and p["made"] == ("drawn" if kind == "draw" else "") for p in had):   # (it won't work later either: nobody asks again)
            put_picture(c, iid, "no", src, made="drawn" if kind == "draw" else "")
        return
    size = [int(r[k]) if type(r.get(k)) in (int, float) and 0 < r[k] < 20000 else None for k in ("w", "h")]
    made = {"draw": "drawn", "make": "made"}.get(kind, "")
    if kind == "make":
        asked = [p["id"] for p in had if p["kind"] == "ask"]
        c.executemany("DELETE FROM item_images WHERE id=?", [(p,) for p in asked])
        if not asked and any(p["made"] == "made" for p in had):   # (one that lay ready is offered once, not every time)
            return (IMG_DIR / pic).unlink()
    elif any(p["kind"] != "ask" and p["made"] == made for p in had):   # (sent twice)
        return (IMG_DIR / pic).unlink() if pic else None
    show = "no" if not pic else "cut" if r.get("sure") is True and kind != "make" else "offer"
    if show == "cut" and any(p["kind"] == "cut" for p in had):
        show = "offer"
    if show == "offer":
        c.execute("UPDATE item_images SET kind='no' WHERE item_id=? AND source_url=? AND kind='offer'", (iid, src))
    put_picture(c, iid, show, src, pic, *size, made)


# ---------------- what was worn
def any_day(v) -> str:
    try:
        d = dt.date.fromisoformat(str(v or dt.date.today())[:10])
    except ValueError:
        raise ValueError("Pick a day.") from None
    if not 2000 <= d.year <= 2100:
        raise ValueError("Check the year.")
    return d.isoformat()


def the_day(v) -> str:
    """A day they wore something, as the phone sent it. Where they are it may be tomorrow already."""
    d = any_day(v)
    if d > (dt.date.today() + dt.timedelta(days=1)).isoformat():
        raise ValueError("That day hasn't come yet.")
    return d


def log_wear(c, b: dict) -> None:
    d, oid = the_day(b.get("date")), b.get("outfit_id")
    if oid:
        ids = [r[0] for r in c.execute("SELECT item_id FROM outfit_items WHERE outfit_id=?", (whole(oid),))]
        if not c.execute("SELECT 1 FROM outfits WHERE id=?", (whole(oid),)).fetchone():
            raise Gone("That outfit isn't there any more.")
    else:
        ids = pieces(c, b.get("item_ids"))
    if not ids:
        raise ValueError("Nothing to log.")
    how = day_said(c, d)
    if b.get("replace"):
        c.execute("DELETE FROM wear_log WHERE date=?", (d,))
    have = {r[0] for r in c.execute("SELECT item_id FROM wear_log WHERE date=?", (d,))}   # (a double tap, or worn as part of another log)
    c.executemany("INSERT INTO wear_log (date, outfit_id, item_id, occasion, rating, weather_json) VALUES (?, ?, ?, ?, ?, ?)",
                  [(d, int(oid) if oid else None, i, str(b.get("occasion") or "")[:200], *how) for i in ids if i not in have])


def log_day(c, b: dict) -> None:
    """The whole day: what isn't in the list any more goes, the rest stays as it was logged."""
    d, ids, work = the_day(b.get("date")), pieces(c, b["item_ids"]), "work" if b.get("onsite") else ""   # (no list at all isn't an empty day)
    how = day_said(c, d)
    c.execute(f"DELETE FROM wear_log WHERE date=? AND item_id NOT IN ({','.join('?' * len(ids))})", (d, *ids))
    have = {r[0] for r in c.execute("SELECT item_id FROM wear_log WHERE date=?", (d,))}
    c.executemany("INSERT INTO wear_log (date, outfit_id, item_id, occasion, rating, weather_json) VALUES (?, NULL, ?, ?, ?, ?)", [(d, i, work, *how) for i in ids if i not in have])
    if "onsite" in b:
        c.execute("UPDATE wear_log SET occasion=? WHERE date=? AND occasion IN ('', 'work')", (work, d))
        mark_onsite(c, d, b["onsite"])


# ---- how it was: one answer for a whole day, on every line of it
SAID = {"good": (1, 0), "warm": (0, 1), "cold": (0, -1), "never": (-1, 0)}   # (rating, felt: 1 too warm, -1 too cold)


def said_of(rating, weather: dict) -> str:
    return "" if rating is None else {1: "good", -1: "never"}.get(rating) or {1: "warm", -1: "cold"}.get(weather.get("felt"), "")


def day_said(c, d: str) -> tuple:
    """(rating, weather_json) for one more line of a day: the answer they gave for it, and its high and low as far as the forecast knows them."""
    r = c.execute("SELECT rating, weather_json FROM wear_log WHERE date=? ORDER BY rating IS NULL, weather_json='{}' LIMIT 1", (d,)).fetchone()
    if r and r["weather_json"] not in ("", "{}"):
        return r["rating"], r["weather_json"]
    f = None if _WX["v"] else c.execute("SELECT data FROM forecast").fetchone()   # (what's known: nobody waits for the weather to log a day)
    x = next((x for x in (_WX["v"] or (json.loads(f[0]) if f else {})).get("days", []) if x["date"] == d), None)
    a = pref(c, "away")   # (where they were stays with the day: a trip is a chapter of the look book)
    v = ({"low_f": round(x["low_f"], 1), "high_f": round(x["high_f"], 1)} if x else {}) | ({"trip": a["name"]} if a and a["from"] <= d <= a["to"] else {})
    return r["rating"] if r else None, json.dumps(v) if v else "{}"


def verdict(c, b: dict) -> None:
    """How a day was: {date, said: good | warm | cold | never | ""}; "" takes the answer back."""
    d, how = any_day(b.get("date")), b.get("said") or ""
    if how not in ("", *SAID):
        raise ValueError("Good, too warm, too cold or not again.")
    rows = c.execute("SELECT id, weather_json FROM wear_log WHERE date=?", (d,)).fetchall()
    if not rows:
        raise Gone("Nothing is logged for that day.")
    rating, felt = SAID.get(how, (None, 0))
    for r in rows:   # (at: when they said it, for "Start over")
        w = {k: v for k, v in json.loads(r["weather_json"] or "{}").items() if k not in ("felt", "at")} | ({"felt": felt} if felt else {}) | ({"at": time.time()} if how else {})
        c.execute("UPDATE wear_log SET rating=?, weather_json=? WHERE id=?", (rating, json.dumps(w), r["id"]))


STEP, MOST, ANSWERS = 2, 6, 20   # °F a "too warm" moves the day the clothes are chosen for, at most, and how many answers count


def feel(c) -> dict | None:
    """How warm they run, learned from their answers: {"shift_f": 4, "n": 5, "text"}; None while there's nothing to change. (Good says the degrees were right,
    "not again" says nothing about them.)"""
    since = pref(c, "feel_since") or 0
    said = [json.loads(r[0] or "{}") for r in c.execute("SELECT weather_json FROM wear_log WHERE rating IN (0, 1) GROUP BY date ORDER BY date DESC")]
    days = [x.get("felt", 0) for x in said if x.get("at", 0) >= since][:ANSWERS]
    shift = max(-MOST, min(MOST, STEP * sum(days)))
    if not shift:
        return None
    return {"shift_f": shift, "n": len(days), "text": f"Dressing you for {D.step(abs(shift))}\u00b0 {'warmer' if shift > 0 else 'colder'} than the forecast, from {len(days)} answer{'s' * (len(days) != 1)}."}


def set_feel(c, b: dict) -> None:
    if not b.get("reset"):
        raise ValueError("Only starting over can be chosen here.")
    set_pref(c, "feel_since", time.time())


def set_pair(c, b: dict) -> None:
    """Two pieces that don't go together, for them: {a, b, together: false}; true takes it back."""
    two = sorted(pieces(c, [b["a"], b["b"]]))
    if len(two) != 2:
        raise ValueError("It takes two pieces.")
    c.execute("DELETE FROM not_together WHERE a=? AND b=?" if b.get("together") else "INSERT OR IGNORE INTO not_together (a, b) VALUES (?, ?)", two)


def not_for_me(c, b: dict) -> None:
    """A pick that isn't their style: kept like a skipped idea, so it doesn't come back and says something about their taste. {item_ids, name, look}"""
    ids = pieces(c, b.get("item_ids"), 12)
    if not ids:
        raise ValueError("Which outfit?")
    seen = {r["id"] for r in c.execute("SELECT id, category, subcategory FROM items") if _visible(dict(r))}
    for o in c.execute("SELECT * FROM outfits ORDER BY removed, idea").fetchall():
        if seen.intersection(r[0] for r in c.execute("SELECT item_id FROM outfit_items WHERE outfit_id=?", (o["id"],))) == seen.intersection(ids):   # (whatever socks went with it)
            if o["idea"] == 0 and not o["removed"]:
                raise ValueError(f"You saved this one as \u201c{o['name']}\u201d. You can remove it from your outfits.")
            if o["idea"] == 1:
                decide(c, o["id"], "skip")
            return   # (or it's skipped or removed already)
    key = text(b.get("look"), 20, "The look")
    v = {"name": " ".join(text(b.get("name"), 2000, "The name").split())[:120] or "A pick", "idea": 2, "was_idea": 0, "look": key if key in looks()["by"] else "", "decided": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")}
    oid = c.execute(f"INSERT INTO outfits ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", list(v.values())).lastrowid
    c.executemany("INSERT INTO outfit_items VALUES (?, ?, '')", [(oid, i) for i in ids])


# ---------------- the look book: what they wore and liked. A day they called good is a page by itself; what they add to one (a photo, a name, a note) is kept in `book`
BOOK_KEEP = 30   # days a page that was taken out can come back, with its photo


def book_page(c, key: str) -> int:
    """The number of the page `key` means: a number, "d2026-12-24" (the page of that day, made now if there's none) or "new"."""
    if key == "new":
        return c.execute("INSERT INTO book DEFAULT VALUES").lastrowid
    if key.startswith("d"):
        d = the_day(key[1:])
        r = c.execute("SELECT id FROM book WHERE date=? ORDER BY removed != '', id LIMIT 1", (d,)).fetchone()
        return r["id"] if r else c.execute("INSERT INTO book (date) VALUES (?)", (d,)).lastrowid
    r = c.execute("SELECT id FROM book WHERE id=?", (whole(key),)).fetchone()
    if not r:
        raise Gone("That page isn't there any more.")
    return r["id"]


def no_photo(c, n: int) -> None:
    """A photo that's taken off a page is really gone."""
    r = c.execute("SELECT photo FROM book WHERE id=?", (n,)).fetchone()
    if r and r["photo"]:
        (BOOK_DIR / r["photo"]).unlink(missing_ok=True)
        c.execute("UPDATE book SET photo='' WHERE id=?", (n,))


def book_photo(c, data: bytes, day: str, page: str) -> None:
    """On the page they chose; else on the page of that day, unless it has a photo already (then it's a page of its own)."""
    if page:
        n = book_page(c, page)
        no_photo(c, n)
    else:
        d = the_day(day) if day else ""
        r = c.execute("SELECT id, photo FROM book WHERE date=? AND removed='' ORDER BY photo != '', id LIMIT 1", (d,)).fetchone() if d else None
        n = book_page(c, "d" + d) if d and not (r and r["photo"]) else book_page(c, "new")
        c.execute("UPDATE book SET date=? WHERE id=?", (d, n))
    BOOK_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(BOOK_DIR, 0o700)
    name = f"{n}-{time.time_ns() // 1_000_000}.jpg"
    (BOOK_DIR / name).write_bytes(data)
    c.execute("UPDATE book SET photo=?, removed='' WHERE id=?", (name, n))


def change_page(c, key: str, b: dict) -> None:
    if key == "new" and not (b.get("item_ids") or str(b.get("note") or b.get("name") or "").strip()):
        raise ValueError("Add a photo, or tick what you wore.")
    n = book_page(c, key)
    for k, most, what in (("name", 120, "The name"), ("place", 80, "The place"), ("note", 2000, "The note")):
        if k in b:
            c.execute(f"UPDATE book SET {k}=? WHERE id=?", (text(b[k], most, what), n))
    if "date" in b:
        c.execute("UPDATE book SET date=? WHERE id=?", (the_day(b["date"]) if b["date"] else "", n))
    if "item_ids" in b:
        c.execute("UPDATE book SET items=? WHERE id=?", (json.dumps(pieces(c, b["item_ids"], 40)), n))
    if b.get("photo") is False:
        no_photo(c, n)
    c.execute("UPDATE book SET removed=? WHERE id=?", (dt.date.today().isoformat() if yes(b.get("removed")) else "", n))   # (whatever is changed on it brings it back)
    for r in c.execute("SELECT id FROM book WHERE removed != '' AND removed < ? AND photo != ''", ((dt.date.today() - dt.timedelta(days=BOOK_KEEP)).isoformat(),)).fetchall():
        no_photo(c, r["id"])


def the_book(c, hist: dict, owned: set) -> list:
    """The pages, the newest first: {id, date, name, place, note, item_ids, photo, low_f, high_f, trip, site, onsite}. hist: what was logged, by day."""
    where = {r["date"]: r["name"] for r in c.execute("SELECT w.date, s.name FROM work_at w JOIN sites s ON s.id=w.site")} if SET["work"]["on"] else {}
    trips = {r["date"]: t for r in c.execute("SELECT date, weather_json FROM wear_log WHERE weather_json LIKE '%\"trip\"%'") for t in [json.loads(r["weather_json"]).get("trip")] if t}
    rows = [dict(r) for r in c.execute("SELECT * FROM book")]
    known = {r["date"] for r in rows if r["date"]}
    rows += [{"id": f"d{d}", "date": d, "name": "", "place": "", "note": "", "items": "", "photo": "", "removed": ""} for d, h in hist.items() if h["said"] == "good" and d not in known]
    out = []
    for r in rows:
        if r["removed"]:
            continue
        h = hist.get(r["date"]) or {}
        ids = json.loads(r["items"]) if r["items"] else h.get("item_ids") or []
        out.append({k: r[k] for k in ("date", "name", "place", "note")} | {"id": str(r["id"]), "item_ids": [i for i in ids if i in owned], "photo": f"/book/{r['photo']}" if r["photo"] else None,
                    "low_f": h.get("low_f"), "high_f": h.get("high_f"), "trip": trips.get(r["date"], ""), "site": where.get(r["date"], ""), "onsite": bool(h.get("onsite"))})
    return sorted(out, key=lambda x: (x["date"], x["photo"] or ""), reverse=True)


def mark_onsite(c, d: str, on, site=...) -> None:
    """site: where they work that day (a number of `sites`, or None: the weather at home). Left out, it stays as it is."""
    where = lambda: (c.execute("SELECT site FROM work_at WHERE date=?", (d,)).fetchone() or [None])[0]
    was = where()
    if on and site is not ... and site is not None and not (type(site) is int and c.execute("SELECT 1 FROM sites WHERE id=?", (site,)).fetchone()):
        raise Gone("That place isn't on the list any more.")
    c.execute("INSERT OR IGNORE INTO work_days (date) VALUES (?)" if on else "DELETE FROM work_days WHERE date=?", (d,))
    if not on or site is None:
        c.execute("DELETE FROM work_at WHERE date=?", (d,))
    elif site is not ...:
        c.execute("INSERT OR REPLACE INTO work_at (date, site) VALUES (?, ?)", (d, site))
    if not on:   # (the log says it too)
        c.execute("UPDATE wear_log SET occasion='' WHERE date=? AND occasion='work'", (d,))
    if was != where():
        c.execute("DELETE FROM daily_picks WHERE date=? AND slot % ? >= ? AND slot % ? < ?", (d, ALL, WORK, WORK, PLAN))   # (picked for the weather somewhere else. Those for plans see for themselves)


MOST_SITES = 60


def set_site(c, b: dict) -> None:
    """A place they work at. Only its name and where it is are kept, and only the position goes to the weather service."""
    if b.get("id") is not None:
        n = b["id"]
        if type(n) is not int or not c.execute("SELECT 1 FROM sites WHERE id=?", (n,)).fetchone():
            raise Gone("That place isn't on the list any more.")
        if "removed" in b:   # (the days it's marked on keep it)
            c.execute("UPDATE sites SET removed=? WHERE id=?", (int(yes(b["removed"])), n))
        if "name" in b:
            c.execute("UPDATE sites SET name=? WHERE id=?", (text(b["name"], 40, "The name") or c.execute("SELECT name FROM sites WHERE id=?", (n,)).fetchone()[0], n))
        return
    name, lat, lon = text(b.get("name"), 40, "The name"), num(b.get("lat"), -90, 90, "Latitude"), num(b.get("lon"), -180, 180, "Longitude")
    if not name:
        raise ValueError("Give the place a name.")
    if lat is None or lon is None:
        raise ValueError("Latitude and longitude are missing.")
    day, lat, lon = any_day(b["date"]) if b.get("date") else "", round(lat, 4), round(lon, 4)
    r = c.execute("SELECT id FROM sites WHERE lower(name)=lower(?) AND lat=? AND lon=?", (name, lat, lon)).fetchone()
    if r:
        c.execute("UPDATE sites SET removed=0 WHERE id=?", (r["id"],))
    elif c.execute("SELECT COUNT(*) FROM sites WHERE NOT removed").fetchone()[0] >= MOST_SITES:
        raise ValueError(f"{MOST_SITES} places are the most. Take one off the list first.")
    n = r["id"] if r else c.execute("INSERT INTO sites (name, lat, lon) VALUES (?, ?, ?)", (name, lat, lon)).lastrowid
    if day:
        mark_onsite(c, day, True, n)


def _visible(i: dict) -> bool:
    return i.get("subcategory") != "socks" and i.get("category") not in ("accessory", "keepsake")


def taste(c, items: dict, before: str = "9999") -> dict:
    """What the user actually wears and keeps, as soft pairing scores (never hard rules).
    Wears count 1 each, 1.5 when they said the day was good, -1 when they said not again, fading by half every 45 days; kept outfits +0.5; skipped ideas -0.7.
    Scores are per piece pair and per color pair, so new combinations can still use liked pairings."""
    today = dt.date.today()
    pairs, colors, wore_pairs = {}, {}, {}

    def add(ids, wgt, worn=None):   # worn: how many days that makes for "worn together"
        vis = sorted({i for i in ids if i in items and _visible(items[i])})
        for a in range(len(vis)):
            for b in range(a + 1, len(vis)):
                k = f"{vis[a]}-{vis[b]}"
                pairs[k] = pairs.get(k, 0) + wgt
                if worn is not None:
                    wore_pairs[k] = wore_pairs.get(k, 0) + worn
                ca, cb = sorted((_col(items[vis[a]]), _col(items[vis[b]])))
                if ca and cb and ca != cb:
                    colors[f"{ca}|{cb}"] = colors.get(f"{ca}|{cb}", 0) + wgt * 0.5

    days, how = {}, {}
    for d, iid, r in c.execute("SELECT date, item_id, rating FROM wear_log WHERE date >= ? AND date < ?", ((today - dt.timedelta(days=180)).isoformat(), before)):
        days.setdefault(d, set()).add(iid)
        how[d] = r if r is not None else how.get(d)
    week, recent_sets, last = {}, [], {}
    for d, ids in days.items():
        age = (today - dt.date.fromisoformat(d)).days
        add(ids, {1: 1.5, -1: -1}.get(how[d], 1) * 0.5 ** (age / 45), worn=int(how[d] != -1))
        if age <= 7:
            for i in ids:
                week[i] = week.get(i, 0) + 1
        if age <= 14:
            recent_sets.append(sorted(i for i in ids if i in items and _visible(items[i])))
    for (iid, d) in c.execute("SELECT item_id, MAX(date) FROM wear_log WHERE date < ? GROUP BY item_id", (before,)):
        last[iid] = d
    kept, skipped = [], []
    never = []   # skipped, taken off the list, or worn and not to their liking: not again, whatever socks went with it
    for d, ids in c.execute("SELECT date, GROUP_CONCAT(item_id) FROM wear_log WHERE rating=-1 AND date < ? GROUP BY date", (before,)):
        never.append(sorted({i for i in map(int, ids.split(",")) if i in items and _visible(items[i])}))
        if never[-1]:
            skipped.append({"name": f"Worn on {d}, not again", "item_ids": never[-1]})
    for o in c.execute("SELECT id, name, idea, removed FROM outfits WHERE idea IN (0, 2) OR removed").fetchall():
        ids = [r[0] for r in c.execute("SELECT item_id FROM outfit_items WHERE outfit_id=?", (o["id"],))]
        if o["idea"] == 2:
            add(ids, -0.7); skipped.append({"name": o["name"], "item_ids": ids})
        elif not o["removed"]:
            add(ids, 0.5); kept.append({"name": o["name"], "item_ids": ids})
        if o["idea"] == 2 or o["removed"]:
            never.append(sorted(i for i in ids if i in items and _visible(items[i])))
    top = sorted(((k, v) for k, v in wore_pairs.items() if v), key=lambda kv: -kv[1])[:10]
    return {"pairs": pairs, "colors": colors, "week_count": week, "last_worn": last, "recent_sets": recent_sets,
            "skipped_sets": never, "top_worn_pairs": [[*map(int, k.split("-")), n] for k, n in top],
            "worn_pairs": sorted(wore_pairs), "kept": kept, "skipped": skipped, "wear_days": len(days)}


def the_page() -> tuple[bytes, str]:
    """index.html and its version. The page knows its own (data-app) and sees in /api/state when there's a newer one: an installed app stays open for days."""
    raw, name = (WWW / "index.html").read_bytes(), html.escape(APP_NAME)
    v = f"{zlib.crc32(raw + APP_NAME.encode()):08x}"
    return raw.replace(b'data-app=""', f'data-app="{v}" data-name="{name}"'.encode(), 1).replace(b"<title>Robe</title>", f"<title>{name}</title>".encode(), 1), v


def manifest() -> dict:
    d = json.loads((WWW / "manifest.webmanifest").read_text("utf8"))
    return d | {"name": APP_NAME, "short_name": APP_NAME}


def state(before: str = "9999") -> dict:
    """before: ignore wear logged on/after this date (Today's picks score against wear up to yesterday,
    so logging today's outfit doesn't reshuffle the picks you chose from)."""
    with db() as c:
        here = there(c)
        wear = {r[0]: {"count": r[1], "last": r[2]} for r in
                c.execute("SELECT item_id, COUNT(*), MAX(date) FROM wear_log WHERE date < ? GROUP BY item_id", (before,))}
        since = {r[0]: r[1] for r in c.execute("SELECT w.item_id, COUNT(DISTINCT w.date) FROM wear_log w JOIN items i ON i.id=w.item_id WHERE w.id > i.wash_mark AND w.date >= i.washed GROUP BY w.item_id")}
        imgs, clean = picture_rows(c)
        lists, line = wish_lists(c), the_line(c)
        stands, items = places(line), []
        for r in c.execute("SELECT * FROM items ORDER BY status, category, name, color_name"):
            d = dict(r)
            d |= stands.get(d["id"], {"shelf": None})   # (a wish: its list, and in `priority` its place)
            d["image"] = f"/img/{imgs[d['id']]}" if d["id"] in imgs else None
            d["stock"] = json.loads(d.pop("stock_json") or "{}")
            d["wear"] = wear.get(d["id"], {"count": 0, "last": None})
            d["check"] = to_check(d)
            for k in ("guessed", "washed", "wash_mark"):
                del d[k]
            every, n = K.wears(d), since.get(d["id"], 0)
            d |= picture_of(clean.get((d["id"], source(d, imgs.get(d["id"], ""))), [])) | {"hex": K.hex_of(d["color_name"]), "tone": K.tone(d), "rank": K.rank(d),
                                                                                         "wash": {"since": n, "every": every, "due": bool(every) and n >= every and d["laundry"] == "clean" and d["status"] == "owned"}}
            items.append(d)
        names = K.tiles(items)
        for d in items:
            d["short"] = names[d["id"]]
        outfits, removed = [], []
        days, of = {}, {}  # date -> pieces worn that day (any way it was logged); outfit -> its pieces
        for dte, iid in c.execute("SELECT date, item_id FROM wear_log"):
            days.setdefault(dte, set()).add(iid)
        for r in c.execute("SELECT outfit_id, item_id, slot FROM outfit_items WHERE item_id NOT IN (SELECT id FROM wishes_off) ORDER BY rowid"):   # (something they had once, wished for again and removed)
            of.setdefault(r[0], []).append({"item_id": r[1], "slot": r[2]})
        for r in c.execute("SELECT * FROM outfits WHERE idea != 2 AND NOT removed ORDER BY id"):
            d = dict(r)
            for k in ("removed", "decided", "was_idea"):
                del d[k]
            d["items"] = of.get(r["id"], [])
            ids = {x["item_id"] for x in d["items"]}  # worn = every piece of the outfit logged on the same day
            hit = sorted(k for k, v in days.items() if ids and ids <= v)
            d["worn"] = [len(hit), hit[-1] if hit else None]
            outfits.append(d)
        for r in c.execute("SELECT id, name, idea FROM outfits WHERE idea = 2 OR removed ORDER BY decided DESC, id DESC LIMIT 30"):
            removed.append({"id": r["id"], "name": r["name"], "idea": r["idea"] == 2})
        prof = {r[0]: r[1] for r in c.execute("SELECT key, value FROM size_profile")}
        recent = [dict(r) for r in c.execute("SELECT date, outfit_id, GROUP_CONCAT(item_id) AS item_ids FROM wear_log "
                                               "WHERE date >= date('now', '-90 days') AND date < ? AND item_id NOT IN (SELECT id FROM wishes_off) GROUP BY date, outfit_id ORDER BY date DESC", (before,))]
        todo = [dict(r) for r in c.execute("SELECT * FROM review WHERE status='pending' ORDER BY order_date DESC, id")]
        decided = c.execute("SELECT status, COUNT(*) FROM review WHERE status!='pending' GROUP BY status").fetchall()
        not_mine = [dict(r) for r in c.execute("SELECT id, name, color_name, order_date FROM review WHERE status='rejected' ORDER BY decided_at DESC, id DESC LIMIT 30")]
        jobs = []
        for r in c.execute("SELECT id, kind, params, status, result, error, created, started, finished FROM jobs ORDER BY id DESC LIMIT 12"):
            d = dict(r)
            d["params"] = {k: v for k, v in json.loads(d["params"] or "{}").items() if k in (("brand", "who", "type", "name") if d["kind"] == "chart" else ("query", "max_price", "notes"))}
            d["result"] = json.loads(d["result"]) if d["result"] else None
            if d["kind"] == "chart" and d["result"]:   # (what was found is a chart by now: GET /api/fit)
                said = d["result"]
                d["result"] = {"status": said["status"] if said.get("status") in ("ok", "partial", "none", "blocked") else "", "note": said["note"][:400] if isinstance(said.get("note"), str) else ""}
            jobs.append(d)
        work, where_to = {r[0] for r in c.execute("SELECT date FROM work_days")}, stops_of(c)
        can = features(c)
        hist = {}  # every logged day, newest first (History tab, and editing any past day)
        for dte, iid, occ, rating, wx in c.execute("SELECT date, item_id, occasion, rating, weather_json FROM wear_log WHERE date < ? AND item_id NOT IN (SELECT id FROM wishes_off) ORDER BY date DESC, id", (before,)):
            h = hist.setdefault(dte, {"date": dte, "item_ids": [], "onsite": dte in work, "said": "", "low_f": None, "high_f": None})
            if iid not in h["item_ids"]:
                h["item_ids"].append(iid)
            h["onsite"] = h["onsite"] or occ == "work"
            wx = json.loads(wx or "{}")
            h |= {"said": h["said"] or said_of(rating, wx)} | {k: wx[k] for k in ("low_f", "high_f") if k in wx}
        tst = taste(c, {i["id"]: i for i in items if i["status"] == "owned"}, before)
        onsite = [r[0] for r in c.execute("SELECT date FROM work_days WHERE date >= ? ORDER BY date",
                                          ((dt.date.today() - dt.timedelta(days=60)).isoformat(),))] if SET["work"]["on"] else []
        at = {r["date"]: r["site"] for r in c.execute("SELECT w.date, w.site FROM work_at w JOIN work_days USING (date)")} if SET["work"]["on"] else {}
        used = {}
        for d_, n_ in sorted(at.items()):
            used[n_] = d_
        sites = sorted((dict(r) for r in c.execute("SELECT id, name, lat, lon, removed FROM sites")), key=lambda x: (used.get(x["id"], ""), x["id"]), reverse=True)   # (the last one first)
        own, pages = own_looks(c), the_book(c, hist, {i["id"] for i in items})
        plans = [dict(r) | {"dress": dress_level(r["dress"])} for r in c.execute("SELECT * FROM day_plans WHERE date >= ? ORDER BY date", (here["day"],))]
        more = {"settings": json.loads(json.dumps(SET)), "features": can, "partner": gate.partner(), "drafts": drafts(c), "colors": list(COLORS), "packs": packs(), "flat": K.FLAT, "no_pairs": [list(r) for r in c.execute("SELECT a, b FROM not_together ORDER BY at, a, b")], "feel": feel(c), "sizes_learned": K.sizes(items, dt.date.today().isoformat()), "away": trip_now(c, here)}
        more |= {"wish_lists": lists, "wish_last": used_last(line, [x["id"] for x in lists]), "wishes_off": removed_wishes(c, stands)}
    try:
        buying(items, jobs)
    except Exception:   # (advice about a wish isn't worth an app that doesn't open)
        traceback.print_exc()
    new = sum(o["idea"] == 1 for o in outfits)
    return more | {"items": items, "types": list(usual(items).values()), "outfits": outfits, "removed": removed, "size_profile": prof, "recent_wear": recent,
            "history": list(hist.values()), "stops": where_to, "taste": tst, "book": pages, "own_looks": own, "look_types": K.OF_LOOKS, "look_colors": list(K.RGB), "onsite_days": onsite, "sites": sites, "work_sites": {d_: n_ for d_, n_ in at.items() if d_ in onsite}, "day_plans": plans, "review": todo, "review_done": {k: v for k, v in decided}, "review_off": not_mine, "jobs": jobs,
            "runner_away": runner_away(), "ideas_paused": f"{new} outfit ideas are waiting for you. New ones come on Sundays again when fewer than {MAX_IDEAS} are left."
            if new >= MAX_IDEAS and can["claude"] else "", "today": here["day"], "app": the_page()[1]}


def runner_away() -> bool:
    return time.time() - RUNNER["seen"] > (900 if RUNNER["hello"] else RUNNER_AWAY)   # (one that says hello does so every 10 minutes, also while it works)


FOR_PICKS = ("pairs", "colors", "week_count", "last_worn", "recent_sets", "worn_pairs")   # of their taste: only the picks need these, and they grow with every day that's logged, so they aren't sent


def built(what) -> tuple[bytes, bytes]:
    """The answer of state() or looks_view(), plain and zipped. Built once after a change (or a new day), however many ask for it at the same time."""
    with BUILD_LOCK:
        f = LOOK_DIR.parent / "looks.json"
        key = (version(), f.stat().st_mtime_ns if f.exists() else 0, (WWW / "index.html").stat().st_mtime_ns, dt.date.today(), there()["day"], runner_away())
        if BUILT.get(what, (None,))[0] != key:
            v = what()
            if "taste" in v:
                v["taste"] = {k: x for k, x in v["taste"].items() if k not in FOR_PICKS}
            plain = json.dumps(v).encode()
            BUILT[what] = (key, plain, gzip.compress(plain, 5))
        return BUILT[what][1:]


# ---------------- on a trip: the weather there, and only what's in the suitcase
def trip_now(c, here: dict) -> dict | None:
    """The trip they're on, for the page: {"trip", "name", "day": 3, "days", "from", "to", "tz", "items": what they packed, "all": they want all clothes, "note"}"""
    a = here["away"]
    if not a:
        return None
    return {k: a[k] for k in ("trip", "name", "days", "from", "to", "tz", "items", "note")} | {"day": day_of_trip(a, here["day"]), "all": bool(pref(c, "away_all"))}


def day_of_trip(a: dict, day: str) -> int:
    """"Lisbon, day 3": counted like the travel app does, from the day they left."""
    return (dt.date.fromisoformat(day) - dt.date.fromisoformat(a["left"])).days + 1


def set_here(c, h) -> None:
    """On no trip, but somewhere else than at home: about where (10 km), for the weather. It counts for three hours, the next hour says it again."""
    try:
        now = {"lat": round(float(h["lat"]), 1), "lon": round(float(h["lon"]), 1), "tz": str(h["tz"]), "until": time.time() + 3 * 3600}
        ZoneInfo(now["tz"])
        good = -90 <= now["lat"] <= 90 and -180 <= now["lon"] <= 180
    except (KeyError, TypeError, ValueError, OSError):
        good = False
    if good or pref(c, "here"):
        set_pref(c, "here", now if good else None)


def set_stops(c, b: dict) -> None:
    """Where they were on which day, names only, as the travel app knows it: {"timeline": {day: [names]}, "places": {day: [names]}}. The places come whole every time."""
    for src in ("timeline", "places"):
        rows = b.get(src) if isinstance(b.get(src), dict) else {}
        new = {d: [text(n, 120, "A place") for n in l if isinstance(n, str) and n.strip()][:20] for d, l in rows.items() if re.fullmatch(r"\d{4}-\d\d-\d\d", str(d)) and isinstance(l, list)}
        had = {r[0]: r[1] for r in c.execute("SELECT date, names FROM day_stops WHERE src=?", (src,))}
        for d, l in new.items():
            if json.dumps(l) != had.get(d):
                c.execute("INSERT OR REPLACE INTO day_stops (date, src, names) VALUES (?, ?, ?)", (d, src, json.dumps(l)))
        if src == "places" and "places" in b:
            c.executemany("DELETE FROM day_stops WHERE src='places' AND date=?", [(d,) for d in had.keys() - new.keys()])


def stops_of(c) -> dict:
    """{day: [names]} for the days something is logged for. Home isn't a place to look for."""
    out: dict = {}
    for d, l in c.execute("SELECT date, names FROM day_stops WHERE date IN (SELECT DISTINCT date FROM wear_log) ORDER BY date DESC, src DESC"):
        out[d] = list({n.lower(): n for n in [*out.get(d, []), *json.loads(l)] if n.lower() not in ("home", "my place")}.values())
    return {d: l for d, l in out.items() if l}


def set_away(c, b: dict) -> None:
    """What the travel app says every hour: the trip they're on ({trip, name, lat, lon, tz, from, to, items, ticked}), or nothing: at home."""
    was = pref(c, "away")
    set_here(c, b.get("here") if not b.get("trip") else None)
    if not b.get("trip"):
        if was:
            home_again(c, was)
        return
    day = lambda k: any_day(b.get(k))
    try:
        tz, lat, lon = str(b.get("tz") or ""), round(float(b["lat"]), 4), round(float(b["lon"]), 4)
        ZoneInfo(tz)
    except (KeyError, TypeError, ValueError, OSError):
        raise ValueError("Where that is isn't known yet: a position and a time zone are missing.") from None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or day("to") < day("from"):
        raise ValueError("Check the place and the dates of the trip.")
    known = {r[0] for r in c.execute("SELECT id FROM items WHERE status='owned'")}
    items = sorted({i for i in b.get("items") or [] if type(i) is int and i in known}) if isinstance(b.get("items"), list) else []
    nth, days = (b.get(k) if type(b.get(k)) is int and 0 < b[k] < 1000 else 0 for k in ("day", "days"))
    left = (dt.datetime.now(ZoneInfo(tz)).date() - dt.timedelta(days=nth - 1)).isoformat() if nth else day("from")
    now = {"trip": b["trip"], "name": text(b.get("name"), 80, "The name") or "Away", "lat": lat, "lon": lon, "tz": tz, "from": day("from"), "to": day("to"), "left": left,
           "days": days or (dt.date.fromisoformat(day("to")) - dt.date.fromisoformat(left)).days + 1, "items": items,
           "note": "Your packing list has no pieces from your closet, so the picks go by everything you own." if not items else "" if b.get("ticked") else "Nothing is ticked on your packing list, so everything on it counts as packed."}
    if was and str(was["trip"]) != str(now["trip"]):
        home_again(c, was)
        was = None
    now["where"] = was["where"] if was else now["name"]   # (what the trip is called later, also when it ends in another city)
    if now == was:
        return   # (every hour the same: nothing changes, the page's data stays as it is)
    set_pref(c, "away", now)
    if not was and b.get("ticked"):   # what they ticked is clean, whatever the app thought was still in the wash
        came_back(c, items, sure=True)
        c.executemany("UPDATE items SET laundry='clean' WHERE id=? AND laundry='dirty'", [(i,) for i in items])


def home_again(c, a: dict) -> None:
    """The trip is over: the closet is all of theirs again, and what came home unworn is kept for the next packing list (when they logged at least three days)."""
    set_pref(c, "away", None)
    set_pref(c, "away_all", None)
    worn = c.execute("SELECT date, item_id FROM wear_log WHERE date BETWEEN ? AND ?", (a["from"], a["to"])).fetchall()
    ids = sorted(set(a["items"]) - {r["item_id"] for r in worn})
    if ids and len({r["date"] for r in worn}) >= 3:
        c.execute("INSERT OR REPLACE INTO unworn (trip, name, until, ids) VALUES (?, ?, ?, ?)", (str(a["trip"]), a["where"], a["to"], json.dumps(ids)))


def trip_over(c) -> None:
    """The day after the last one it's over by itself, also when the travel app says nothing."""
    a = pref(c, "away")
    if a and not there(c)["away"]:
        home_again(c, a)


def set_all_clothes(c, b: dict) -> None:
    if not there(c)["away"]:
        raise ValueError("You're at home.")
    set_pref(c, "away_all", True if b.get("all") else None)


# ---------------- worth buying? What a wish, an order or something in a store would add to the closet
KINDS_OF_DAY = [("hot", 90, 64, 0), ("warm", 77, 56, 0), ("mild", 67, 50, 0), ("mild rainy", 66, 54, 80), ("cool", 57, 42, 0), ("cool rainy", 56, 46, 80), ("cold", 48, 35, 0)]
PLACE = {"top": ("tee", "tees"), "layer": ("shirt or sweater", "shirts and sweaters"), "jacket": ("jacket", "jackets"), "pants": ("pair of pants", "pairs of pants"), "shoes": ("pair of shoes", "pairs of shoes")}


def right_for(i: dict) -> set:
    """{(kind of day, place)} a piece is just right for, by the rules of the picks."""
    out = set()
    for name, hi, lo, rain in KINDS_OF_DAY:
        d = {"high_f": hi + RUNS[SET["runs"]], "low_f": lo + RUNS[SET["runs"]], "rain_pct": rain}
        w = wants(d)
        yes = {"top": w["tees"](i) == 0, "pants": w["bottoms"](i) == 0, "shoes": w["shoes"](i) == 0, "layer": any(m and layer_off(i, m) == 0 for m, _ in ways(d)),
               "jacket": any(o and jacket_off(i, o, bool(rain)) == 0 for _, o in ways(d))}
        out |= {(name, place) for place, ok in yes.items() if ok}
    return out


class Buying:
    """The closet as it will be (what's ordered counts as theirs), to try one piece more in it."""

    def __init__(self, items: list, types: dict):
        self.types, self.have = types, [i for i in items if i["status"] in ("owned", "ordered") and not i["keep_out"]]
        self.pool = [p for i in self.have for p in [K.piece_of(i)] if p]
        self.looks, self.tab, self.can, self.said = looks()["looks"], looks_table(self.pool), {}, {}
        self.right = {i["id"]: right_for(self.whole(i)) for i in self.have}

    def whole(self, i: dict) -> dict:
        """A piece with the usual warmth and layer where nothing is noted."""
        x = self.types.get(K.type_of(i)) or {}
        return i | {"kind": K.type_of(i), "warmth": i["warmth"] or x.get("warmth") or 0, "layer_role": i["layer_role"] or x.get("layer_role") or "", "name": i["name"] or "", "notes": i["notes"] or ""}

    def worth(self, i: dict) -> dict | None:
        """{"looks": how many it opens, "ids": six of them, "with": the pieces it goes with in them, "spot": the weak spot it helps, "near": what they have that's
        very close, "say": the short of it}. None for what's no part of an outfit, and for what they mean to buy as a souvenir."""
        p = K.piece_of(i)
        if not p or any((i.get(k) or "").startswith("Buy in") for k in ("wish_status", "notes")):
            return None
        key = json.dumps([p, i["name"], i.get("notes"), i["warmth"], i["layer_role"]])
        if key not in self.said:
            pool = [x for x in self.pool if x["id"] != i["id"]]
            mine = i["id"] if len(pool) < len(self.pool) else 0
            if mine not in self.can:
                self.can[mine] = K.can_wear(self.looks, pool, self.tab)
            got, near, spot = K.opens(self.looks, pool, self.tab, self.can[mine], p), max(((K.alike(p, x), x["id"]) for x in pool), default=(0, 0)), self.spot(i)
            goes: dict = {}
            for _, m in got:
                for y in m["yours"]:
                    goes[y["id"]] = goes.get(y["id"], 0) + (y["id"] != i["id"])
            close = next((x for x in self.have if x["id"] == near[1]), None) if near[0] >= .85 else None
            if not self.looks and not spot and not close:   # (nothing to say without the looks)
                self.said[key] = None
                return None
            twin_ = close and p["pid"] and p["pid"] == K.piece_of(close)["pid"] and near[0] == 1   # (the number and the color of one they have)
            self.said[key] = {"looks": len(got), "ids": [l["id"] for l, _ in got[:6]], "with": [k for k in sorted(goes, key=lambda k: -goes[k]) if goes[k]][:5], "spot": spot[1] if spot else "",
                              "near": {"id": near[1], "sim": round(near[0], 2)} if close else None,
                              "say": f"You {'ordered' if close['status'] == 'ordered' else 'have'} this one" if twin_ else f"Opens {len(got)} look{'s' * (len(got) != 1)}" if got else f"Helps on {spot[0]} days" if spot else f"Very close to your {K.said(close)}" if close else "No new looks from this one"}
        return self.said[key]

    def spot(self, i: dict) -> tuple | None:
        """("rainy", "You have one jacket for a mild rainy day. This would be the second."): the kind of day with the fewest right pieces, when it's two at most."""
        n = {x: sum(x in v for k, v in self.right.items() if k != i["id"]) for x in right_for(self.whole(i))}
        few = min(((v, [k[0] for k in KINDS_OF_DAY].index(x[0]), x) for x, v in n.items() if v <= 2), default=None)
        if not few:
            return None
        have, _, (kind, place) = few
        one, many = PLACE[place]
        return "rainy" if "rainy" in kind else kind, f"You have {['no ' + one, 'one ' + one, 'two ' + many][have]} for a {kind} day{' yet' * (not have)}. This would be the {['first', 'second', 'third'][have]}."


_BUYING: dict = {"key": None, "v": None}


def the_buying(items: list) -> Buying:
    """Kept until a piece or the looks change."""
    have = [i for i in items if i["status"] in ("owned", "ordered")]
    key = json.dumps([K.piece_of(i) or [i["id"]] for i in have] + [[i["name"], i["notes"], i["warmth"], i["layer_role"], i["keep_out"]] for i in have])
    looks()
    if _BUYING["key"] != (_LOOKS["t"], key):
        _BUYING.update(v=Buying(items, usual(items)), key=(_LOOKS["t"], key))
    return _BUYING["v"]


def from_shop(x: dict, n: int = 0) -> dict:
    """Something a shop has, as if it were a piece: category and type as far as its name says them."""
    name = str(x.get("name") or "")
    cat, kind_ = K.what_is(name)
    if x.get("category") in CATEGORIES and x["category"] != cat:
        cat, kind_ = x["category"], K.guess(name, x["category"])
    return {"id": -1 - n, "status": "wishlist", "brand": str(x.get("brand") or ""), "name": name, "color_name": str(x.get("color_name") or ""), "category": cat, "subcategory": kind_, "layer_role": "", "fit": "",
            "size": "", "fabric": "", "notes": "", "warmth": None, "formality": None, "product_id": str(x.get("product_id") or ""), "color_code": str(x.get("color_code") or ""), "keep_out": 0, "work": 0, "no_rain": 0}


def buying(items: list, jobs: list) -> None:
    """Puts `worth` on the wishes, the orders and what the searches found."""
    for i in items:
        i["worth"] = None
    b = the_buying(items)
    for i in items:
        if i["status"] in ("wishlist", "ordered"):
            i["worth"] = b.worth(i)
    for j in jobs:
        found = (j["result"] or {}).get("picks") if j["kind"] == "find" and isinstance(j["result"], dict) else None
        for n, x in enumerate(found if isinstance(found, list) else []):
            w = b.worth(from_shop(x, n)) if isinstance(x, dict) else None
            if w:
                x["worth"] = w


STORE_LOCK = threading.Lock()
_STORE: dict = {"at": 0.0, "had": {}}


def in_a_store(number: str) -> dict:
    """What the number on a Uniqlo tag is, and what it would add in each of its colors. One question to their search, four seconds apart, kept for an hour."""
    if "uniqlo" not in SET["shops"]:
        raise ValueError("Uniqlo is switched off in the settings.")
    n = re.findall(r"(?<!\d)\d{6}(?!\d)", number or "")
    if len(n) != 1:
        raise ValueError("Type the 6 digits from the tag.")
    with STORE_LOCK:
        at, hits = _STORE["had"].get(n[0], (0, None))
        if time.time() - at > 3600:
            time.sleep(max(0, min(U.PACE_S, _STORE["at"] + U.PACE_S - time.time())))
            _STORE["at"] = time.time()
            try:
                hits = U.search(n[0], 24)
            except Exception as e:
                print(f"uniqlo search: {type(e).__name__} {e}"[:200], flush=True)
                raise Later("Uniqlo didn't answer. Try again in a minute.") from None
            _STORE["had"] = {k: v for k, v in _STORE["had"].items() if time.time() - v[0] < 3600} | {n[0]: (time.time(), hits)}
    same = [U.summary(p) for p in hits if U._pid(p) == n[0]]
    if not same:
        raise Gone(f"Uniqlo US doesn't list {n[0]}.")
    best, s = min(same, key=lambda r: r["price_usd"] or 1e9), state()
    b, colors = the_buying(s["items"]), {c["code"]: c["name"] for r in same for c in r["colors"]}
    piece = lambda name, code, k: from_shop({"brand": "Uniqlo", "name": best["name"], "color_name": name, "product_id": n[0], "color_code": code}, k)
    out = [{"name": name, "code": code, "worth": b.worth(piece(name, code, k))} for k, (code, name) in enumerate(colors.items())]
    out.sort(key=lambda c: (-(c["worth"] or {}).get("looks", 0), not (c["worth"] or {}).get("spot")))
    return {"name": best["name"], "pid": n[0], "price_usd": best["price_usd"], "regular_usd": best["regular_usd"], "on_sale": best["on_sale"], "image_url": best["image_url"], "url": best["url"],
            "size": K.size_for(piece("", "", 0), s["size_profile"], s["sizes_learned"], tuple(x for r in same for x in r["sizes"])), "category": piece("", "", 0)["category"], "colors": out[:8]}


_WX = {"at": 0, "tried": 0, "v": None}
WX_LOCK = threading.Lock()


def ask_weather(here: dict, days: int = 7) -> dict:
    """A week, so that an older forecast still knows today. When a trip ends within it, also the one at home ("back"), for the days after. here: there()."""
    url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&current=temperature_2m,apparent_temperature"
           "&hourly=temperature_2m,apparent_temperature,precipitation_probability&daily=temperature_2m_max,temperature_2m_min,"
           "precipitation_probability_max,wind_gusts_10m_max&temperature_unit=fahrenheit&wind_speed_unit=mph"
           "&timezone=%s&forecast_days=%d") % (here["lat"], here["lon"], quote(here["tz"], safe=""), days)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "robe-app/1.0"}), timeout=6) as r:
        j = json.loads(r.read())
    d, h, now = j["daily"], j.get("hourly") or {}, j.get("current") or {}
    v = {"now": [now.get("temperature_2m"), now.get("apparent_temperature")],
         "hours": {t: [a, b] for t, a, b in zip(h.get("time") or [], h.get("temperature_2m") or [], h.get("apparent_temperature") or [])},
         "rain": {t: p for t, p in zip(h.get("time") or [], h.get("precipitation_probability") or []) if p is not None}, "where": [here["lat"], here["lon"]],
         "days": [{"date": d["time"][k], "high_f": d["temperature_2m_max"][k], "low_f": d["temperature_2m_min"][k],
                   "rain_pct": d["precipitation_probability_max"][k], "gust_mph": d["wind_gusts_10m_max"][k]}
                  for k in range(len(d["time"])) if d["temperature_2m_max"][k] is not None and d["temperature_2m_min"][k] is not None]}
    if not v["days"]:
        raise ValueError("no temperatures in the forecast")
    if here.get("away") and SET["home"] and v["days"][-1]["date"] > here["away"]["to"]:
        try:
            v["back"] = ask_weather(SET["home"], days + 1)   # (it may be a day earlier there)
        except Exception as e:   # (the one from an hour ago is better than none)
            print(f"no forecast for home: {type(e).__name__} {e}"[:200], flush=True)
            v["back"] = (_WX["v"] or {}).get("back")
    return v


def weather() -> dict:
    """The week where they are, with its hours. Open-Meteo is asked once an hour; when it doesn't answer, the last forecast goes on ("old") for as long as
    it knows today, and the next try waits 5 minutes. A forecast for another place is no use: then it's asked at once. Raises when there is nothing for today.
    For an answer: shown()."""
    here = there()
    if here["lat"] is None:
        raise LookupError("nobody said where home is")
    where = [here["lat"], here["lon"]]
    with WX_LOCK:
        if not _WX["v"]:   # the app has just started
            with db() as c:
                r = c.execute("SELECT at, data FROM forecast").fetchone()
            if r:
                _WX.update(at=r["at"], v=json.loads(r["data"]))
        elsewhere = bool(_WX["v"]) and (_WX["v"].get("where") or ([SET["home"]["lat"], SET["home"]["lon"]] if SET["home"] else where)) != where
        if (elsewhere or time.time() - _WX["at"] > 3600) and (time.time() - _WX["tried"] > 300 or _WX.get("for", where) != where):
            _WX.update({"tried": time.time(), "for": where})
            try:
                _WX.update(v=ask_weather(here), at=time.time(), tried=0)
                elsewhere = False
                with LOCK, db() as c:
                    c.execute("INSERT OR REPLACE INTO forecast VALUES (1, ?, ?)", (_WX["at"], json.dumps(_WX["v"])))
            except Exception as e:
                print(f"no new forecast: {type(e).__name__} {e}"[:200], flush=True)
        v, old = None if elsewhere else _WX["v"], time.time() - _WX["at"] > 3600
    back, last = (v or {}).get("back") or {}, here["away"]["to"] if here["away"] else "9999"
    days = [d for d in (v or {}).get("days", []) if here["day"] <= d["date"] <= last] + [d | {"home": True} for d in back.get("days", []) if d["date"] > last]   # (after midnight the first one is yesterday)
    if not days or days[0]["date"] != here["day"]:
        raise LookupError("no forecast for today")
    week = at_sites([D.with_hours(d, x["hours"], x.get("rain") or {}) for d in days[:7] for x in [back if d.get("home") else v]], here)
    days = [{k: x for k, x in d.items() if k != "hours"} for d in week]
    now, feels = v["now"] if not old and v["now"][0] is not None else v["hours"].get(here["now"].strftime("%Y-%m-%dT%H:00")) or [None, None]
    return {"place": here["name"], "now_f": now, "feels_f": feels, "days": days[:2], "old": old, "week": week}


_SITES: dict = {}   # {(lat, lon): {"at", "tried", "v"}}
SITES_LOCK = threading.Lock()


def site_weather(lat: float, lon: float, tz: str) -> dict | None:
    """The week at a place they work at, asked once an hour like the one at home; None when there's nothing."""
    with SITES_LOCK:
        x = _SITES.setdefault((lat, lon, tz), {"at": 0, "tried": 0, "v": None})
        if time.time() - x["at"] > 3600 and time.time() - x["tried"] > 300:
            x["tried"] = time.time()
            try:
                x.update(v=ask_weather({"lat": lat, "lon": lon, "tz": tz}), at=time.time(), tried=0)
            except Exception as e:
                print(f"no forecast for a work place: {type(e).__name__} {e}"[:200], flush=True)
        return x["v"]


def at_sites(week: list, here: dict) -> list:
    """The week with the days they work somewhere else: from 8 to 5 the weather there. Everything that dresses them goes by it, as for any other day.
    Without a forecast for the place the day keeps the one at home, and says so ("no_site")."""
    if not SET["work"]["on"]:
        return week
    with db() as c:
        at = {r["date"]: r for r in c.execute("SELECT w.date, s.name, s.lat, s.lon FROM work_at w JOIN work_days USING (date) JOIN sites s ON s.id = w.site WHERE w.date >= ?", (here["day"],))}
    out = []
    for d in week:
        r = at.get(d["date"])
        if r:
            home = SET["home"] if d.get("home") and SET["home"] else here
            v = site_weather(r["lat"], r["lon"], home["tz"])   # (by the clock at home: that's the one they get up by)
            x = next((y for y in (v or {}).get("days", []) if y["date"] == d["date"]), None)
            d = D.elsewhere(d, D.with_hours(x, v["hours"], v.get("rain") or {}), r["name"], (home["name"] or "Home").split(",")[0]) if x else d | {"no_site": r["name"]}
        out.append(d)
    return out


def site_words(s: dict, day: str) -> str:
    """"Onsite in Bradford", or "" for a day without a place."""
    n = (s.get("work_sites") or {}).get(day)
    name = next((x["name"] for x in s.get("sites") or [] if x["id"] == n), "")
    return f"{work_word()}: {name}" if name else ""


def week_of(w: dict) -> list:
    """The days a forecast knows (one from before, or a made-up one, has only "days")."""
    return w.get("week") or w.get("days") or []


def shown(w: dict, day: str) -> dict:
    """The weather in an answer: the week in short, and the hours of the day it's about."""
    return w | {"week": [D.public(d) for d in week_of(w)], "hours": next((D.every_two(d) for d in week_of(w) if d["date"] == day), [])}


def day_for(w: dict, day: str, s: dict) -> dict | None:
    """A day of the forecast as the picks go by it: 8 AM to 9 PM, a little warmer or colder for them when they said so. None when it isn't known."""
    d = next((x for x in week_of(w) if x["date"] == day and x["high_f"] is not None and x["low_f"] is not None), None)
    return D.felt(D.judged(d), (s.get("feel") or {}).get("shift_f", 0) + RUNS[SET["runs"]]) if d else None


def at_hand(i: dict) -> bool:
    return i["status"] == "owned" and i["laundry"] == "clean"


def temps_of(ids, by: dict) -> tuple:
    """(lowest, highest) °C a set of pieces is right for, for whoever wears them."""
    return for_them(K.temps([p for p in (K.piece_of(by[i]) for i in ids if i in by) if p]))


def for_them(t: tuple) -> tuple:
    """Whoever doesn't run warm wears the same clothes on warmer days."""
    return tuple(round(x - RUNS[SET["runs"]] / 1.8) for x in t) if RUNS[SET["runs"]] else t


def day_c(d: dict) -> float:
    """One temperature (°C) for what a day feels like: mostly the afternoon, some of the morning."""
    return (0.65 * d["high_f"] + 0.35 * d["low_f"] - 32) * 5 / 9


def saved_for(d: dict, s: dict, by: dict, onsite: bool) -> list:
    """Their own outfits for a day like this: every piece there and clean, and right for the temperature."""
    rain, warm, out = is_rain(d), d["high_f"] >= 72, []
    for o in s["outfits"]:
        ids, words = [x["item_id"] for x in o["items"]], f"{o['name']} {o['occasion']}".lower()
        if o["idea"] or not ids or not all(i in by and at_hand(by[i]) for i in ids):
            continue  # new ideas wait on the Outfits tab until kept
        lo, hi = o["min_temp_c"], o["max_temp_c"]
        said = lo is not None or hi is not None
        lo, hi = (-99 if lo is None else lo, 99 if hi is None else hi) if said else temps_of(ids, by)
        if onsite:
            if not re.search(r"\bwork\b", words):
                continue
            lo = lo if said else -99   # (the office is heated, and a jacket goes over a polo)
        elif re.search(r"\b(work|dinner|steakhouse|business|travel|flight)\b", words):
            continue  # occasion outfits: shown on the Outfits tab, not as weather picks
        rainy = bool(re.search(r"\b(rainy?|wet)\b(?! (parka|jacket|coat|shell))", words))   # (one with a rain parka in its name isn't for rain because of that)
        if not onsite and (rainy != rain and not (rainy and is_wind(d) and "wind" in words) or rain and any(by[i]["no_rain"] for i in ids)):
            continue  # rain outfits only on wet days, and on wet days only rain outfits, without what doesn't like it
        if not said and not onsite and not rainy and ("warm" in words or "cool" in words) and ("warm" in words) != warm:
            continue  # 'warm'/'cool' outfits follow today's high
        tops = [by[i] for i in ids if by[i]["category"] in ("top", "outer")]
        if not said and not onsite and (warm and any((i["warmth"] or 0) > 2 for i in tops) or d["high_f"] >= 80 and len(tops) > max(1, sum(K.type_of(i) in BASES for i in tops))):
            continue  # as for the picks: no flannel or sweater at 72, nothing over the tee at 80
        if lo - 1.5 <= day_c(d) - RUNS[SET["runs"]] / 1.8 <= hi + 1.5:   # (d is the day they dress for; the outfit's degrees are real ones)
            out.append(o["id"])
    return out


WORK = 1000   # the picks for a work day are kept under the set's number plus this
PLAN = 100    # ... and those for a day with plans under this
ALL = 2000    # ... and this comes on top on a trip with the switch on "All clothes": those from the suitcase stay as they are and are back with the switch
EVENING = 17  # from this hour on tomorrow's picks are kept, so the morning finds what the evening saw
PICK_LOCK = threading.Lock()


def suitcase(s: dict, day: str) -> set | None:
    """What they have with them on a day of a trip; None when everything they own counts (at home, or because they want it to)."""
    a = s.get("away")
    return set(a["items"]) if a and a["items"] and not a["all"] and day <= a["to"] else None


def shelf(s: dict, day: str) -> int:
    """What the numbers of a day's sets begin with (see ALL)."""
    a = s.get("away")
    return ALL if a and a["items"] and a["all"] and day <= a["to"] else 0


def chain(p: dict) -> list:
    """A pick and what it was before each piece they changed, back to the first one."""
    return [p, *chain(p["was"])] if p.get("was") else [p]


def on_show(kept: list, ok, n: int = 3) -> list:
    """The picks of a kept set they get to see, three in their order: what they changed themselves in any case (also a fourth), and the first of the others that can still be worn."""
    theirs, others = ([k for k, p in enumerate(kept) if ok(p) and bool(p.get("was")) == changed] for changed in (True, False))
    return [kept[k] for k in sorted(theirs + others[:max(0, n - len(theirs))])]


def day_set(slot: int, ok, draw, keep: bool = True, n: int = 3, day: str = "") -> list:
    """Set number `slot` of a day: kept when it's first shown, so it stays the same. A pick with a piece that went to the wash (or away) makes room for
    another one, and is there again when the piece is. ok(pick): it can still be worn. draw(shown, have, k): k new picks, like nothing in shown, to go with have.
    keep: not without a forecast, they'd be wrong for the rest of the day."""
    day = day or there()["day"]
    onsite = lambda k: k % ALL >= WORK
    with PICK_LOCK:
        with db() as c:
            kept = {r["slot"]: json.loads(r["data"]) for r in c.execute("SELECT slot, data FROM daily_picks WHERE date=? AND slot % ? < ? ORDER BY slot", (day, WORK, PLAN))}
        have = on_show(kept.get(slot, []), ok, n)
        new = draw([x for k, v in kept.items() if onsite(k) == onsite(slot) for p in v for x in chain(p)], have, n - len(have)) if len(have) < n else []   # (nor what an outfit was before they changed it)
        if new and keep:
            with LOCK, db() as c:
                c.execute("INSERT OR REPLACE INTO daily_picks (date, slot, data) VALUES (?, ?, ?)", (day, slot, json.dumps(kept.get(slot, []) + new)))
                c.execute("DELETE FROM daily_picks WHERE date < ? AND slot > 2", ((dt.date.today() - dt.timedelta(days=14)).isoformat(),))   # (the first three are the morning's)
        return have + new


def evening_picks(day: str) -> list:
    """What they saw of a day already, the evening before or early that morning, while nobody has written about it: the first set, and from the ones after it ("set": 1, 2, ...)
    what they changed themselves."""
    with db() as c:
        base = shelf({"away": trip_now(c, there(c))}, day)
        rows = c.execute("SELECT slot - ? AS n, data FROM daily_picks WHERE date=? AND slot >= ? AND slot < ? ORDER BY slot", (base, day, base, base + PLAN)).fetchall()
    return [p | {"set": r["n"]} for r in rows for p in json.loads(r["data"]) if p.get("auto") and (r["n"] == 0 or p.get("was"))]


def each_said(v, ids: list) -> list:
    """[[id, a few words]] for the pieces of a pick, as the morning job sends them ({"id", "why"} is fine too)."""
    out = [(x.get("id"), x.get("why")) if isinstance(x, dict) else tuple(x)[:2] if isinstance(x, (list, tuple)) and len(x) > 1 else (None, "") for x in v or []] if isinstance(v, list) else []
    return [[i, " ".join(str(w or "").split())[:200]] for i, w in out if i in ids and w]


def store_picks(sets) -> list:
    """The morning job's explained picks: what's stored is what the page shows, so it answers with the names. Only the pieces are checked: the
    picks came from today's pool, and that one may look different by now. {"auto": true}: nobody wrote about this one, it has the app's own text.
    What they changed themselves the evening before keeps its Undo when it's among them, and else its place: first in the set it was in."""
    keys = ("name", "item_ids", "note", "influence", "hybrid", "why", "wear", "layers", "colors", "tip", "look", "line", "pieces")
    with PICK_LOCK, change() as c:
        by = {r["id"]: dict(r) for r in c.execute("SELECT * FROM items")}
        clean = {i for i, x in by.items() if at_hand(x)}
        here = there(c)
        day, base = here["day"], shelf({"away": trip_now(c, here)}, here["day"])
        old = {r["n"]: json.loads(r["data"]) for r in c.execute("SELECT slot - ? AS n, data FROM daily_picks WHERE date=? AND slot >= ? AND slot < ? ORDER BY slot", (base, day, base, base + PLAN))}
        theirs = {frozenset(p["item_ids"]): p for v in old.values() for p in v if p.get("was")}
        before = {frozenset(x["item_ids"]) for p in theirs.values() for x in chain(p)} - theirs.keys()   # (changed while the job was writing about it)

        def as_kept(x):
            p = {k: x.get(k) for k in keys} | {"pieces": each_said(x.get("pieces"), x["item_ids"])}
            if x.get("auto"):
                p = explain_basic(x, by) | {k: v for k, v in p.items() if v}
            return p | {k: v for k, v in theirs.pop(frozenset(x["item_ids"]), {}).items() if k == "was"}
        good = [as_kept(x) for st in (sets or [])[:5] for x in (st or [])[:3]
                if isinstance(x, dict) and x.get("name") and isinstance(x.get("item_ids"), list) and x["item_ids"] and clean.issuperset(x["item_ids"]) and frozenset(x["item_ids"]) not in before]
        if not good:
            raise ValueError("none of these picks can be worn today")
        new = dict(enumerate(good[k:k + 3] for k in range(0, len(good), 3)))   # (a pick that fell out: the next one moves up, the first set is full)
        for n, v in old.items():
            stay = [p for p in v if p.get("was") and frozenset(p["item_ids"]) in theirs]
            if stay:
                new[n] = stay + new.get(n, [])
        c.execute("DELETE FROM daily_picks WHERE date=? AND slot >= ? AND slot < ?", (day, base, base + PLAN))
        c.executemany("INSERT INTO daily_picks (date, slot, data) VALUES (?, ?, ?)", [(day, base + n, json.dumps(v)) for n, v in new.items()])
    return [[x["name"] for x in on_show(new[n], lambda p: clean.issuperset(p["item_ids"]))] for n in sorted(new)]


def closet_on(s: dict, day: str, ahead: int = 0, only: int = 0) -> dict:
    """The state with the closet as it will be that day: on a trip what's in the suitcase; from the day after tomorrow on the wash is done ("washing" says
    what's in it now). only: they asked for this piece, so it's there ("at_home": it isn't with them). "packed": only what's in the suitcase counts."""
    bag, out = suitcase(s, day), []
    for i in s["items"]:
        if bag is not None and i["id"] not in bag:
            i = i | ({"laundry": "home"} if i["id"] != only else {"laundry": "clean", "at_home": True})
        elif i["laundry"] == "dirty" and (ahead > 1 or i["id"] == only):
            i = i | {"laundry": "clean", "washing": True}
        elif i["id"] == only:
            i = i | {"laundry": "clean"}
        out.append(i)
    return s | {"items": out, "packed": bag is not None}


def clean_ones(s: dict) -> str:
    """"Nothing that's clean ...": what there is to choose from, in a sentence."""
    return "that's clean in your suitcase" if s.get("packed") else "that's clean"


def running_low(s: dict, day: str) -> list:
    """"Only 2 clean tees left.": of what they go through every day, when they have four or more and two or fewer are clean. Two lines at most."""
    soon = (day, (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat())
    kinds = [("tee", "tees", lambda i: K.type_of(i) in ("tee", "long-sleeve tee"))]
    if any(d in soon for d in s["onsite_days"]):
        kinds.insert(0, ("work top", "work tops", lambda i: i["category"] == "top" and K.only_work(i)))
    if any(p["date"] in soon and dress_level(p["dress"]) > 2 for p in s["day_plans"]):
        kinds.insert(0, ("dress shirt", "dress shirts", lambda i: K.type_of(i) == "shirt" and (i["formality"] or 0) >= 3))
    out = []
    for one, many, is_ in [*kinds, ("pair of socks", "pairs of socks", lambda i: K.type_of(i) == "socks")]:
        have = [i for i in s["items"] if i["status"] == "owned" and i["laundry"] != "home" and not i["keep_out"] and is_(i)]
        n, clean = (sum(map(K.pack, x)) for x in (have, [i for i in have if i["laundry"] == "clean"]))
        if n >= 4 and clean <= 2:
            out.append(f"Only {clean} clean {one if clean == 1 else many} left." if clean else f"No clean {many} left.")
    return out[:2]


SCARF_F, SCARF_OFF_F = 45, 50   # °F at 8 AM from which a scarf comes along, and from where on it's too warm for one


def scarf_for(p: dict, clo: Closet, s: dict) -> dict | None:
    """A scarf for a cold, dry morning: {"id", "say": "until 10 AM"}. An extra beside the pick, which stays as it is: only over a jacket or a warm layer, and only
    in a color that goes with everything they see."""
    d, by = clo.d, {i["id"]: i for i in s["items"]}
    early = D.temp(d, 8) if D.temp(d, 8) is not None else d.get("low_f")
    pcs = [by[i] for i in p["item_ids"] if i in by]
    if early is None or early > SCARF_F or is_rain(d) or any(i["subcategory"] == "scarf" for i in pcs) \
            or not any(i["category"] == "outer" or i["category"] == "top" and (i["warmth"] or 0) >= 3 for i in pcs):
        return None
    worn = [i for i in pcs if _visible(i)]
    fine = [i for i in s["items"] if i["subcategory"] == "scarf" and at_hand(i) and not i.get("keep_out") and color_check([*worn, i])[0] == "ok"
            and not any(frozenset((i["id"], x["id"])) in clo.no for x in pcs)]
    if not fine:
        return None
    best = max(fine, key=lambda i: (color_check([*worn, i])[1], -i["wear"]["count"]))
    off_ = next((h for h, t, _ in d.get("hours") or [] if h > 8 and t > SCARF_OFF_F), None)
    return {"id": best["id"], "say": "until " + (f"{off_}:00" if SET["clock"] == "24" else "noon" if off_ == 12 else "1 PM" if off_ == 13 else f"{off_} AM") if off_ and off_ <= 13 else "for the cold morning" if off_ else "all day"}


def as_shown(pk: list, clo: Closet, s: dict) -> list:
    """Picks as the page gets them: with the temperatures they're good for, whether they saved one, changed it, what of it is in the wash now, and the day in a line."""
    by = {i["id"]: i for i in s["items"]}
    vis = lambda ids: frozenset(i for i in ids if i in by and _visible(by[i]))
    theirs = {vis(x["item_id"] for x in o["items"]) for o in s["outfits"] if not o["idea"]}

    def short_(p):
        try:
            return in_short(clo, p)
        except Exception:   # (an odd pick without its line is better than none)
            traceback.print_exc()
            return {"title": p.get("name") or "", "line": "", "pieces": []}

    def scarf_(p):
        try:
            return {"scarf": scarf_for(p, clo, s)}
        except Exception:
            traceback.print_exc()
            return {"scarf": None}
    return [{k: v for k, v in p.items() if k not in ("was", "then")} | {"temps": temps_of(p["item_ids"], by), "saved": vis(p["item_ids"]) in theirs, "swapped": bool(p.get("was")),
                                                         "wash": [K.said(by[i]) for i in p["item_ids"] if by.get(i, {}).get("washing")]} | scarf_(p) | short_(p) for p in pk]


def today(shuffle: int = 0, day: str = "", only: int = 0) -> dict:
    """What to wear on a day, today or up to six days ahead: the weather, their own outfits for it and a set of picks. The picks are kept once shown: today's, and
    from 5 PM on tomorrow's; further ahead they only show what it could be. only: outfits around this piece, whatever else is on that day; nothing is kept."""
    here = there()
    day = day or here["day"]
    date = dt.date.fromisoformat(day)
    ahead = (date - dt.date.fromisoformat(here["day"])).days
    if not 0 <= ahead <= 6:
        raise ValueError("The forecast knows only the next 7 days.")
    s = closet_on(state(before=day), day, ahead, only)
    by = {i["id"]: i for i in s["items"]}
    it = by.get(only)
    if only and not it:
        raise Gone("That piece isn't there any more.")
    if it and (it["status"] != "owned" or it["category"] == "keepsake"):
        raise ValueError("That one is for special days, so there are no everyday outfits around it." if it["category"] == "keepsake" else "That one isn't in your closet yet.")
    onsite = K.only_work(it) if it else day in s["onsite_days"]
    nowhere = here["lat"] is None   # (then the picks are for a mild day: better than none)
    try:
        w = weather()
    except Exception as e:  # Open-Meteo down and nothing kept: the stored picks still show
        if not nowhere:
            print("no weather:", e, flush=True)
        w = {"place": here["name"], "error": "Say where you live in the settings, then the outfits follow the weather." if nowhere else "There's no forecast right now. It's asked for again in a few minutes.", "days": [], "old": False}
    d = day_for(w, day, s)
    real = next((x for x in week_of(w) if x["date"] == day), None) if d else None
    head = D.head(real, not ahead) if real else {"words": "", "line": ""}
    a = here["away"] if here["away"] and day <= here["away"]["to"] else None
    back = []   # the last days of a trip know the first ones after it
    if here["away"] and not a:
        back = ["You're home again by then" + (f": the weather in {SET['home']['name']}, and all your clothes to choose from." if d else ".")]
    out = {"day": day, "if_holds": bool(d) and ahead > 0, "head": {"title": (site_words(s, day) if day in s["onsite_days"] and not it else "") or (f"{a['name']}, day {day_of_trip(a, day)}" if a else head["words"])} | head,
           "weather": shown(w, day) | ({"place": (SET["home"] or {}).get("name") or "", "now_f": None, "feels_f": None} if back else {}), "wet": bool(d) and is_rain(d), "low": [] if ahead or it else running_low(s, day), "with": None}
    clo, tomorrow, said = Closet(d or NO_FORECAST, s, only if it and _visible(it) else 0, day), None, []
    if real and real.get("no_site"):
        said.append(f"There's no forecast for {real['no_site']} right now, so this goes by the weather in {(SET['home'] or here)['name'].split(',')[0]}.")
    elif real and (real.get("base") or {}).get("wet") and not is_rain(d) and not it:   # dry where they work, wet at home
        coat = next((i for i in sorted(clo.mine, key=lambda i: (not i["work"], abs(i["warmth"] - 3))) if i["category"] == "outer" and i["laundry"] == "clean" and rainproof(i)), None)
        if coat:
            said.append(f"For the rain at home, take the {K.said(coat)} along.")

    def plans(when: str, *a):
        try:
            return plan_day(w, *a)
        except Exception:   # the weather, the usual picks and the log are still worth opening
            traceback.print_exc()
            said.append(f"The outfits for {when} plans didn't work out this time.")
    morrow = (date + dt.timedelta(days=1)).isoformat()
    if not ahead and not it and any(x["date"] == morrow for x in s["day_plans"]):   # a day with plans can be looked at the evening before (and counts what's worn today)
        s2 = closet_on(state(before=morrow), morrow, 1)
        tomorrow = plans("tomorrow's", s2, dt.date.fromisoformat(morrow))
        if tomorrow:
            tomorrow["picks"] = as_shown(tomorrow["picks"], Closet(day_for(w, morrow, s2) or NO_FORECAST, s2, day=morrow), s2)
    planned = plans("today's" if not ahead else "that day's", s, date, shuffle, ahead < 2) if not it else None
    if planned:   # (their everyday outfits for this weather don't fit a day like this)
        return out | {"outfits_for_today": [], "note": " ".join(filter(None, [*back, *said, planned.get("plan_note")]))} | planned | {"day": day, "picks": as_shown(planned["picks"], clo, s), "tomorrow": tomorrow}

    r = work_roles(clo) if onsite else roles(clo) if d or nowhere else None

    def draw(shown_, have, k):
        new = work_set(clo, r, s, shown_, have, shuffle, k) if onsite else draw_set(todays_pool(clo, r, s), s, shown_, have, shuffle, k) if r else []
        return [x | explain_basic(x, by) for x in new]
    ok = lambda p: all(i in by and at_hand(by[i]) and not by[i]["keep_out"] for i in p["item_ids"]) and not clo.refuses(p["item_ids"])
    try:
        if it:
            pk = outfits_with(clo, r, s, it, shuffle, onsite) if r else []
            out["with"] = {"id": only, "note": note_with(clo, it, pk, clean_ones(s)) if r else ""}
        elif not ahead or ahead == 1 and here["now"].hour >= EVENING:
            pk = day_set(shuffle + WORK * onsite + shelf(s, day), ok, draw, bool(d) or nowhere, day=day)
        else:
            pk = [x | explain_basic(x, by) for x in (work_drawn(clo, r, s, shuffle) if onsite else drawn(todays_pool(clo, r, s), s, shuffle) if r else [])]
        said += clo.said if r else ["There's no forecast right now, so no new picks yet." if not ahead else "There's no forecast for that day yet."]
    except Exception:   # the weather, their own outfits and the log are still worth opening
        traceback.print_exc()
        pk, r = [], None
        said.append("The picks didn't work out this time. Your own outfits are in the Lookbook, under To try.")
    if len(pk) < 3 and r:
        these = "what's clean in your suitcase" if s["packed"] else "your clean clothes"
        said.append(f"Only {['', 'one outfit', 'two outfits'][len(pk)]} can be made from {these}." if pk else "" if said else f"Nothing {clean_ones(s)} goes together today.")
    said = in_one(said)
    if d and is_rain(d) and not said and not it and clo.dry["shoes"] and any(by[i]["category"] == "shoes" and not rainproof(by[i]) for p in pk for i in p["item_ids"]):
        said.append("Rain came into the forecast after these were picked. Show 3 others for ones that can take it.")
    return out | {"outfits_for_today": saved_for(d, s, by, onsite) if d and not it else [], "note": " ".join(filter(None, dict.fromkeys([*back, *said]))),
                  "picks": as_shown(pk, clo, s), "tomorrow": tomorrow} | ({"onsite": True} if onsite else {})


def in_one(said: list) -> list:
    """What a small closet doesn't have yet in one sentence instead of three."""
    lack = [m[1] for x in said for m in [re.fullmatch(r"There are no (.+) in your closet yet\.", x)] if m]
    if len(lack) < 2:
        return said
    return [f"There are no {', '.join(lack[:-1])} or {lack[-1]} in your closet yet.", *(x for x in said if not x.startswith("There are no "))]


# ---------------- one piece of a pick instead of another
def swap_day(day: str) -> tuple:
    """(the day, how far ahead): only a day whose picks are kept can be changed, so today, and tomorrow in the evening (or when there are plans)."""
    with db() as c:
        here = there(c)
        day = any_day(day or here["day"])
        kept = c.execute("SELECT 1 FROM daily_picks WHERE date=?", (day,)).fetchone()
    ahead = (dt.date.fromisoformat(day) - dt.date.fromisoformat(here["day"])).days
    if ahead < 0:
        raise ValueError("That day has passed.")
    if ahead > 1 or ahead == 1 and here["now"].hour < EVENING and not kept:
        raise ValueError("These outfits aren't set yet. Swap pieces the evening before.")
    return day, ahead


DRESS = ("", "very casual", "casual", "smart casual", "semi-formal", "formal")   # one scale for pieces, looks and plans; the page has the same words (DRESS there)


def dress_level(v, usual: int = 4) -> int:
    """1 to 5. A phone that waited may still send the two words of before: nice, casual."""
    v = {"nice": 4, "casual": 2, "": usual, None: usual}.get(v, v)
    if isinstance(v, bool) or not re.fullmatch("[1-5]", str(v)):
        raise ValueError("How dressy: from very casual (1) to formal (5).")
    return int(v)


def may_stand_in(i: dict, how, base: bool) -> bool:
    """Whether a piece is dressed right for the day. how: "work" (onsite), 1 to 5 (plans, see DRESS), "" any other day: then everything but what's only for work."""
    k, f, cat = i["kind"], i["formality"] or 2, i["category"]
    if not how or how in (1, 2):
        return not K.only_work(i)
    smart = how == 3
    if how == "work" and i["work"]:
        return True
    if cat == "top" and base:
        return k in ("shirt", "blouse") and f >= 3 or smart and k == "polo" and not K.only_work(i)
    return {"top": k in ("sweater", "cardigan") and (f >= 3 or smart), "dress": f >= (2 if smart else 3), "bottom": k in ("trousers", "chinos", "skirt") and f >= (2 if smart else 3) or smart and k == "jeans" and f >= 2,
            "shoes": f >= (3 if how in ("work", 5) else 2) and (k != "sneakers" or smart and f >= 3 or how == "work"), "outer": "denim" not in i["name"].lower()}.get(cat, True)


def day_kind(s: dict, day: str):
    """How to dress that day: 1 to 5 for plans (on a work day at least smart casual), "work", or ""."""
    plan = next((p for p in s["day_plans"] if p["date"] == day), None)
    work = day in s["onsite_days"]
    return max(dress_level(plan["dress"]), 3 * work) if plan else "work" if work else ""


def closet_for(s: dict, day: str, ids: list) -> tuple:
    """(Closet, by): the closet for a day somebody changes a pick of. The pieces of the pick are in it, whatever else was said about them since."""
    try:
        d = day_for(weather(), day, s)
    except Exception as e:
        print("no weather:", e, flush=True)
        d = None
    clo, by = Closet(d or NO_FORECAST, s, day=day), {i["id"]: i for i in s["items"]}
    if any(i not in by for i in ids):
        raise Gone("One of these pieces isn't there any more.")
    clo.by = {i["id"]: i | {"kind": K.type_of(i), "warmth": i["warmth"] or 0} for i in s["items"] if i["id"] in ids} | clo.by
    clo.kp = {i: p for i in ids for p in [K.piece_of(by[i])] if p} | clo.kp
    return clo, by


SPEAKS_AGAINST = {"dressy": "", "fitted": "wants something open over it", "color": "the same color as the rest", "clash": "a bolder color mix", "wet": "not for the rain", "warm": "warmer than today needs", "thin": "light for today"}


def stand_ins(ids: list, out: int, day: str = "") -> dict:
    """{"out", "title", "options": [{"id", "why", "ok"}], "note"}: what can be worn instead of one piece while everything else stays, the best first: what they wear with
    the rest, what comes near a stylists' look, what they haven't worn lately. When there's little that fits, up to three more with what speaks against them.
    id 0: no jacket."""
    day, ahead = swap_day(day)
    if out not in ids:
        raise ValueError("That piece isn't part of this outfit.")
    s = closet_on(state(before=day), day, ahead)
    clo, by = closet_for(s, day, ids)
    old, how, wear = clo.by[out], day_kind(s, day), [clo.by[i] for i in ids]
    rest, tops = [i for i in wear if i is not old and _visible(i)], [i for i in wear if i["category"] == "top"]
    base = bool(tops) and old is tops[0] and not any(i["category"] == "dress" for i in wear)
    if how == 3 and tops and not may_stand_in(tops[0], how, True):
        how = ""   # (an everyday outfit, while their shirts are in the wash: a tee can take the place of a tee)
    same = (lambda i: ("base" if base else "mid") in _layer(i)) if old["category"] == "top" else (lambda i: i["kind"] == old["kind"]) if old["category"] == "accessory" else (lambda i: True)
    bold, was = color_check([i for i in wear if _visible(i)])[0] != "ok", clo.fits([i for i in wear if _visible(i)], look=True)[0]
    range_ = lambda v: K.temps([clo.kp[x["id"]] for x in v if x["id"] in clo.kp])
    tab, on_top = looks_table(list(clo.kp.values())) if looks()["looks"] else None, {i for i, p in clo.kp.items() if p["type"] in K.TOPS}
    days, good, rough = [set(h["item_ids"]) for h in s["history"] if h["said"] != "never"], [], []
    for i in clo.mine:
        if i["id"] in ids or i["laundry"] != "clean" or i["category"] != old["category"] or i["kind"] not in K.TYPES or not same(i) or not may_stand_in(i, how, base):
            continue
        new = [i if x is old else x for x in wear]
        seen = [x for x in new if _visible(x)]
        why, verdict, score = clo.fits(seen, new=i["id"]) if _visible(i) else ("", "ok", 0)
        if why in ("pair", "double", "shorts") or clo.refuses(x["id"] for x in new):
            continue   # (they said no to it, or it makes no sense)
        if why == was and (why == "warm" and range_(seen)[1] >= range_(wear)[1] or why == "thin" and range_(seen)[0] <= range_(wear)[0]):
            why = ""   # (the outfit was that already: this piece doesn't make it worse)
        why = why or ("clash" if verdict == "bold" and not bold else "")
        look = K.nearest([x["id"] for x in seen], tab, on_top, .5) if tab else None
        worn = sum(len(v & {x["id"] for x in rest}) for v in days if i["id"] in v)
        key = (-worn, -round(look[1], 1) if look else 0, i["kind"] != old["kind"], i["wear"]["last"] or "", -score, i["id"])
        (rough if why else good).append((why in ("clash", "color"), key, i, why, look))
    rank_ = lambda v: sorted(v, key=lambda x: x[:2])
    say = lambda i, look: ", ".join(in_words(clo, old, i, wear, rest, s, look)[:2])
    options = [{"id": i["id"], "why": say(i, look), "ok": True} for _, _, i, _, look in rank_(good)]
    bare = no_jacket(clo, wear) if old["category"] == "outer" else ""
    options = options[:12 - bool(bare)] + [{"id": 0, "why": bare, "ok": True}] * bool(bare)
    if len(options) < 3:
        for _, _, i, why, _look in rank_(rough)[:3]:
            f = (i["formality"] or 2) - max((x["formality"] or 2 for x in rest), default=2)
            options.append({"id": i["id"], "why": SPEAKS_AGAINST[why] or ("dressier than the rest" if f > 0 else "more casual than the rest"), "ok": False})
    return {"out": out, "title": f"Instead of the {K.plain(old)}", "options": options, "note": "" if options else f"Nothing else {clean_ones(s)} fits here today."}


def in_words(clo: Closet, old: dict, new: dict, wear: list, rest: list, s: dict, look: tuple | None) -> list:
    """What another piece changes, in a few words each, the most useful first."""
    out = []
    if new["category"] == "accessory":
        b, sh = (next((x for x in rest if x["category"] == cat), None) for cat in ("bottom", "shoes"))
        same = lambda x: bool(x) and _fam(new)[0] is not None and _fam(new)[0] == _fam(x)[0]
        return ["match the shoes" if new["kind"] == "socks" else "matches the shoes"] * same(sh) + ["tonal with the pants"] * same(b)
    if new["category"] in ("top", "outer") and new["warmth"] != old["warmth"]:
        out.append("lighter" if new["warmth"] < old["warmth"] else "warmer")
    if new["category"] == "outer" and not is_rain(clo.d):
        lo = K.temps([clo.kp[x["id"]] for x in [new if x is old else x for x in wear] if x["id"] in clo.kp])[0] * 9 / 5 + 32
        h = next((h for h, x, _ in clo.felt.get("hours") or [] if 8 <= h <= 14 and x >= lo), None)
        if h and h > 8:
            out.append(f"keep it closed till {D.clock(h)}")   # (a zip, buttons, whatever it has)
    n = max((sum({new["id"], x["id"]} <= set(h["item_ids"]) for h in s["history"] if h["said"] != "never") for x in rest), default=0)
    if n:
        out.append(f"worn together {n}\u00d7")
    if look and look[1] >= .72:
        out.append("close to a stylists' look")
    if new["id"] in clo.kp and old["id"] in clo.kp:
        far = lambda i: sum(1 - K.color_sim(clo.kp[i]["color"], clo.kp[x["id"]]["color"]) for x in rest if x["id"] in clo.kp) / max(1, len(rest))
        change = far(new["id"]) - far(old["id"])
        if abs(change) >= .15:
            out.append("more contrast" if change > 0 else "quieter")
    dress = (new["formality"] or 2) - (old["formality"] or 2)
    if dress:
        out.append("dressier" if dress > 0 else "more casual")
    last, bought = new["wear"]["last"], new["purchase_date"][:7]
    ago = (dt.date.fromisoformat(clo.day) - dt.date.fromisoformat(last)).days if last else 0
    if ago >= 21:
        out.append(f"not worn for {ago // 7} weeks")
    elif not last and bought and bought >= (dt.date.fromisoformat(clo.day) - dt.timedelta(days=62)).isoformat()[:7]:
        out.append("new to you")
    return out


def no_jacket(clo: Closet, wear: list) -> str:
    """"fine from 11 to 5" when the rest is right without one for four hours of the day, else ""."""
    rest = [i for i in wear if i["category"] != "outer" and _visible(i)]
    why = clo.fits(rest, look=True)[0] if rest else "nothing"
    if why not in ("", "warm", "thin") or is_rain(clo.d) or is_wind(clo.d) and clo.felt["high_f"] < 72:
        return ""
    lo, hi = K.temps([clo.kp[i["id"]] for i in rest if i["id"] in clo.kp])
    if not clo.felt.get("hours"):
        return "fine today" if not why else ""
    h = D.spell(clo.felt, (lo - 1) * 9 / 5 + 32, (hi + 1) * 9 / 5 + 32)
    return "" if not h else "fine all day" if h == (8, 21) else f"fine from {D.digits(h[0])} on" if h[1] == 21 else f"fine until {D.digits(h[1])}" if h[0] == 8 else f"fine from {D.digits(h[0])} to {D.digits(h[1])}"


def swap_piece(b: dict) -> dict:
    """{day, shuffle, n, ids: the pick as it's shown, out, in} or {..., undo: true}: changes one piece of a kept pick. Answers like today()."""
    day, ahead = swap_day(str(b.get("day") or ""))
    shuffle, ids = whole(b.get("shuffle") or 0), [whole(x) for x in b["ids"]]
    s = closet_on(state(before=day), day, ahead)
    how = day_kind(s, day)
    slot = shuffle + (WORK if how == "work" else PLAN if how else 0) + shelf(s, day)
    if not b.get("undo"):
        out, new = whole(b["out"]), whole(b["in"])
        if out not in ids:
            raise ValueError("That piece isn't part of this outfit.")
        clo, by = closet_for(s, day, [*ids, *[new] * bool(new)])
        if new and (not at_hand(by[new]) or by[new]["category"] != by[out]["category"] or new in ids):
            raise ValueError("That piece can't take its place right now.")
        if not new and by[out]["category"] != "outer":
            raise ValueError("Only a jacket can stay at home.")
    with PICK_LOCK:
        with db() as c:
            r = c.execute("SELECT data FROM daily_picks WHERE date=? AND slot=?", (day, slot)).fetchone()
        data = json.loads(r[0]) if r else []
        kept = data.get("picks") or [] if isinstance(data, dict) else data
        same = [k for k, p in enumerate(kept) if p["item_ids"] == ids and (p.get("was") or not b.get("undo"))]
        if not same:
            raise ValueError("These picks have changed. Have another look.")
        k = min(same, key=lambda k: abs(k - whole(b.get("n") or 0)))   # (a change can make two of a set the same)
        was = kept[k]
        if b.get("undo"):
            kept[k] = was["was"]
        else:
            kept[k] = rewritten(clo, s, was, out, new, how) | {"was": was}
            if was.get("plan"):   # (what they knew when they chose it. What the weather brings later is news: turned())
                kept[k]["then"] = beside(clo, kept[k], [p for p in kept if not p.get("was")] or [chain(p)[-1] for p in kept])
        with LOCK, db() as c:
            c.execute("UPDATE daily_picks SET data=? WHERE date=? AND slot=?", (json.dumps(data), day, slot))
    return today(shuffle, day)


def rewritten(clo: Closet, s: dict, p: dict, out: int, new: int, how: str) -> dict:
    """A pick with one piece changed, and with the short automatic text: what was written about it was about the old piece."""
    ids, cat, rest = [x for x in (new if i == out else i for i in p["item_ids"]) if x], clo.by[out]["category"], {k: v for k, v in p.items() if k not in ("was", "then")}
    if p.get("plan") and not p.get("everyday"):
        if cat == "shoes":   # (other shoes bring the belt and socks that go with them, unless they chose some themselves)
            own, pants, theirs = [i for i in s["items"] if at_hand(i)], next(clo.by[i] for i in ids if clo.by[i]["category"] == "bottom"), chosen(p)
            fresh = [i for i in _belt_and_socks(own, clo.by[new], pants, set()) if i["subcategory"] not in {clo.by[k]["subcategory"] for k in theirs}]
            ids = [i for i in ids if clo.by[i]["category"] != "accessory" or i in theirs] + [i["id"] for i in fresh]
        q = retold(clo, s, ids)
        return q if cat != "accessory" else rest | {k: q[k] for k in ("item_ids", "wear", "colors")}   # (with other socks it's still their outfit for that place)
    if cat == "accessory":   # (socks and a belt change nothing else)
        return rest | {"item_ids": ids, "pieces": [x for x in p.get("pieces") or [] if x[0] != out]}
    seen = [i for i in ids if _visible(clo.by[i])]
    look = K.nearest(seen, looks_table(list(clo.kp.values())), {i for i, x in clo.kp.items() if x["type"] in K.TOPS}, .62) if looks()["looks"] and how != "work" else None
    q = tell(clo, ids, look, tucked() if how == "work" else "")
    if p.get("everyday"):
        return among_friends(q, clo.by)
    return q | ({"work": True} if how == "work" else {}) | explain_basic(q, clo.by)


def chosen(p: dict) -> set:
    """The belt and the socks of a pick they put in themselves: a change that brought one piece, not the ones that came along with other shoes."""
    v = [set(x["item_ids"]) for x in chain(p)]
    return {i for now, before in zip(v, v[1:]) if len(now - before) == 1 for i in now - before} & v[0]


def retold(clo: Closet, s: dict, ids: list) -> dict:
    """What there is to say about these pieces on a day with plans, by the forecast as it is now. Belt and socks as they are."""
    pcs = [clo.by[i] for i in ids]
    tops, by = [i for i in pcs if i["category"] == "top"], lambda cat: next((i for i in pcs if i["category"] == cat), None)
    plan, own = next(x for x in s["day_plans"] if x["date"] == clo.day), [i for i in s["items"] if at_hand(i)]
    work = office_shoes(own)
    return _plan_text(own, tops[0], tops[1] if tops[1:] else None, by("outer"), by("bottom"), by("shoes"), (0, None), plan["name"], dress_level(plan["dress"]) > 3, clo.day in s["onsite_days"], is_rain(clo.d), clo.d["high_f"], clo.d["low_f"], work,
                      no_shirt(s), sorted((i for i in pcs if i["category"] == "accessory"), key=lambda i: i["subcategory"]))


def beside(clo: Closet, p: dict, own: list) -> str:
    """An outfit they changed for a day with plans, next to the app's own for that day: "wet" (those keep the rain out), "warm" (it has a layer more than any of them), "thin"
    (a layer less), or ""."""
    of = lambda x, *cats: [clo.by[i] for i in x["item_ids"] if i in clo.by and clo.by[i]["category"] in cats]
    dry, on = lambda x: bool(of(x, "outer")) and all(map(rainproof, of(x, "outer", "shoes"))), lambda x: len(of(x, "top", "outer"))
    if not own:
        return ""
    if is_rain(clo.d) and not dry(p) and all(map(dry, own)):
        return "wet"
    return "warm" if on(p) > max(map(on, own)) else "thin" if on(p) < min(map(on, own)) else ""


def turned(clo: Closet, pk: list, fresh) -> str:
    """"Rain came into the forecast after you changed the first outfit. The others are right for it.": what they changed for a day with plans stays, so this is what to know
    about it. fresh(): the app's own picks for the day, when all of these are changed."""
    own = [p for p in pk if not p.get("was")]
    if clo.d is NO_FORECAST or len(own) == len(pk):
        return ""
    ref = own or fresh()
    why = {n: x for n, p in enumerate(pk) if p.get("was") for x in [beside(clo, p, ref)] if x and x != p.get("then")}   # (then: what they knew when they chose it)
    if not why:
        return ""
    x = next(iter(why.values()))
    those = [("first", "second", "third", "fourth")[min(n, 3)] for n in why if why[n] == x]
    these = "this outfit" if len(pk) < 2 else "these outfits" if len(those) == len(pk) else f"the {' and '.join(those)} outfit{'s' * (len(those) > 1)}"
    return {"wet": "Rain came into the forecast", "warm": "The forecast got warmer", "thin": "The forecast got colder"}[x] + f" after you changed {these}. " \
        + ("The others are right for it." if own else "Show 3 others for ones that are right for it.")


_LOOKS = {"t": None, "file": None, "v": {"looks": [], "stats": {}, "by": {}}}


def looks() -> dict:
    """All looks there are, the ones of data/looks.json and those they added: {"looks", "stats", "by": {id: look}, "own": {ids}, "t"}. by has the removed ones too: an outfit may still follow one."""
    base = shop_looks()
    try:
        with db() as c:   # (its own connection: what isn't saved yet doesn't count)
            rows = [tuple(r) for r in c.execute("SELECT id, photo, data, removed FROM own_looks ORDER BY id DESC")]
    except sqlite3.OperationalError:   # (a database from before, not opened by this version yet)
        rows = []
    key = (_LOOKS["file"], rows)
    if _ALL["key"] != key:
        mine = [(x, r[3]) for r in rows for x in [own_look(r[0], r[1], json.loads(r[2]))] if x["pieces"]]
        now = [x for x, gone in mine if not gone]
        _ALL.update(v=base | {"looks": now + base["looks"], "by": base["by"] | {x["id"]: x for x, _ in mine}, "own": {x["id"] for x in now}, "stats": base["stats"] or {"colors": {}, "shoes": {}}}, key=key)
        _LOOKS["t"] = hash((_LOOKS["file"], tuple(rows)))
    return _ALL["v"]


_ALL: dict = {"key": None, "v": None}
FIRST_OWN, MOST_OWN = 95_000_001, 1000   # their own looks are numbered from here, far from the shop's; and how many there can be


def own_look(n: int, photo: int, d: dict) -> dict:
    ps = d.get("pieces") or []
    whole_ = any(p["slot"] == "bottom" for p in ps) and any(p["slot"] in ("inner", "mid", "outer") for p in ps) or any(p["type"] in K.ONE_PIECE for p in ps)
    colors_ = list(dict.fromkeys(p["color"] for p in ps if p["slot"] != "extra" and p["color"] != "multi"))
    return {"id": str(n), "scene": "outfit" if whole_ else "partly visible", "warmth": d.get("warmth") or 3, "dressy": d.get("dressy") or 2, "trick": d.get("trick") or "", "colors": ", ".join(colors_), "pieces": ps,
            "own": True, "pic": bool(photo), "url": d.get("url") or ""}


def own_facts(b: dict, was: dict) -> dict:
    """What's sent about a look of theirs, checked; what isn't sent stays."""
    d = dict(was)
    if "trick" in b:
        d["trick"] = " ".join(text(b["trick"], 200, "What you like about it").split())
    if "url" in b:
        u = text(b["url"], 1500, "The link")
        if u and not re.match(r"https?://[^\s/]+", u, re.I):
            raise ValueError("The link has to begin with https://")
        d["url"] = u
    for k, what in (("warmth", "The weather"), ("dressy", "How dressy")):
        if b.get(k) not in (None, ""):
            d[k] = int(num(b[k], 1, 5, what))
    if "pieces" in b:
        rows = b["pieces"]
        if not isinstance(rows, list) or len(rows) > 12 or not all(isinstance(x, dict) for x in rows):
            raise ValueError("A look has twelve pieces at most.")
        known, out = {t for v in K.OF_LOOKS.values() for t in v}, []
        for x in rows:
            t, color = text(x.get("type"), 40, "The piece"), text(x.get("color"), 40, "The color") or "multi"
            if t not in known or color != "multi" and color not in K.RGB:
                raise ValueError("Take the piece and its color from the list.")
            out.append({"type": t, "color": color} | {k: v for k in ("fit", "worn", "pattern") for v in [" ".join(text(x.get(k), 80, "How it's worn").split())] if v})
        d["pieces"] = [{"slot": s} | p for s, p in zip(K.slots([p["type"] for p in out]), out)]
    return d


def new_look(c, data: bytes | None, b: dict | None = None) -> None:
    if c.execute("SELECT COUNT(*) FROM own_looks WHERE NOT removed").fetchone()[0] >= MOST_OWN:
        raise ValueError(f"{MOST_OWN} looks of your own are the most. Remove some first.")
    d = own_facts(b or {}, {})
    if data is None and not d.get("pieces"):
        raise ValueError("Add a photo, or say at least one piece.")
    n = max(FIRST_OWN, (c.execute("SELECT MAX(id) FROM own_looks").fetchone()[0] or 0) + 1)
    if data is not None:
        LOOK_DIR.mkdir(parents=True, exist_ok=True)
        (LOOK_DIR / f"{n}.jpg").write_bytes(data)
    c.execute("INSERT INTO own_looks (id, photo, data) VALUES (?, ?, ?)", (n, int(data is not None), json.dumps(d)))
    if data is not None and features(c)["describe"]:
        ask_look(c, n)


def ask_look(c, n: int) -> None:
    """Asks Claude what's in the picture: a job of its own, in the line of the photos."""
    p = {"look": {"id": n, "src": f"/looks/{n}.jpg"}, "photos": [], "types": {k: list(v) for k, v in K.OF_LOOKS.items()}, "colors": [*K.RGB, "multi"]}
    c.execute("UPDATE own_looks SET job=? WHERE id=?", (c.execute("INSERT INTO jobs (kind, params) VALUES ('describe', ?)", (json.dumps(p),)).lastrowid, n))


def look_seen(c, x: dict) -> None:
    """Claude's answer about a look. Every fact is checked like one that's typed; what they said themselves stays."""
    r = c.execute("SELECT data FROM own_looks WHERE id=?", (x.get("id"),)).fetchone() if type(x.get("id")) is int else None
    if not r:
        return
    was, good = json.loads(r["data"]), []
    for p in (x.get("pieces") if isinstance(x.get("pieces"), list) else [])[:12]:   # (an odd piece is left out, the others count)
        try:
            good += own_facts({"pieces": [p]}, {})["pieces"]
        except (ValueError, AttributeError):
            pass
    new = {}
    for k in ("trick", "warmth", "dressy"):
        try:
            new |= own_facts({k: x.get(k)}, {}) if x.get(k) else {}
        except ValueError:
            pass
    if good and not was.get("pieces"):
        new |= own_facts({"pieces": good}, {})
    c.execute("UPDATE own_looks SET data=? WHERE id=?", (json.dumps(new | {k: v for k, v in was.items() if v}), x["id"]))


def change_look(c, n: int, b: dict) -> None:
    r = c.execute("SELECT * FROM own_looks WHERE id=?", (n,)).fetchone()
    if not r:
        raise Gone("That look isn't there any more.")
    if "removed" in b:
        return c.execute("UPDATE own_looks SET removed=? WHERE id=?", (int(yes(b["removed"])), n)) and None
    if b.get("describe"):
        if not features(c)["describe"]:
            raise ValueError("Claude isn't set up, so say what's in it yourself.")
        if not r["photo"]:
            raise ValueError("This look has no photo.")
        c.execute("UPDATE own_looks SET data=? WHERE id=?", (json.dumps(json.loads(r["data"]) | {"pieces": []}), n))
        return ask_look(c, n)
    c.execute("UPDATE own_looks SET data=? WHERE id=?", (json.dumps(own_facts(b, json.loads(r["data"]))), n))


def own_looks(c) -> list:
    """Their own looks for the page, the newest first: what's known, and "state": "" | "looking" (Claude is asked) | "error"."""
    out = []
    for r in c.execute("SELECT o.*, j.status AS js FROM own_looks o LEFT JOIN jobs j ON j.id=o.job WHERE NOT o.removed ORDER BY o.id DESC"):
        d = json.loads(r["data"])
        out.append({"id": str(r["id"]), "pic": bool(r["photo"]), "trick": "", "url": "", "warmth": 3, "dressy": 2, "pieces": []} | d
                   | {"state": "" if d.get("pieces") or not r["js"] else "looking" if r["js"] in ("queued", "running") else "error"})
    return out


def shop_looks() -> dict:
    """data/looks.json as {"looks", "stats", "by": {id: look}}; empty when there is none. A damaged one: the app goes on with what it had."""
    f = LOOK_DIR.parent / "looks.json"
    try:
        t = f.stat().st_mtime_ns
    except OSError:
        _LOOKS["file"] = None
        return {"looks": [], "stats": {}, "by": {}}
    if _LOOKS["file"] != t:
        try:
            d = json.loads(f.read_text())
            good = [x for x in d["looks"] if {"id", "scene", "warmth", "dressy", "trick", "pieces"} <= x.keys() and all({"slot", "type", "color"} <= p.keys() for p in x["pieces"])]
            _LOOKS["v"] = d | {"looks": good, "by": {x["id"]: x for x in good}, "stats": d["stats"]}
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            print("looks.json can't be read:", type(e).__name__, e, flush=True)
        _LOOKS["file"] = t
    return _LOOKS["v"]


def looks_view() -> dict:
    """The Looks tab: every look with the nearest version from the closet, best first, and the missing pieces that would complete the most."""
    d = looks()
    with db() as c:
        ordered = [dict(r) for r in c.execute("SELECT * FROM items WHERE status IN ('owned', 'ordered')")]
        items = [i for i in ordered if i["status"] == "owned"]
        no = {(r[0], r[1]) for r in c.execute("SELECT a, b FROM not_together")}
        together: dict = {}   # (piece, piece): on how many days, not counting the ones they didn't like
        for ids, in c.execute("SELECT GROUP_CONCAT(DISTINCT item_id) FROM wear_log WHERE rating IS NULL OR rating != -1 GROUP BY date").fetchall():
            v = sorted(map(int, ids.split(",")))
            for x in ((a, z) for n, a in enumerate(v) for z in v[n + 1:]):
                together[x] = together.get(x, 0) + 1
        saved = {}
        for oid, lk in c.execute("SELECT id, look FROM outfits WHERE look != '' AND idea != 2 AND NOT removed"):
            saved.setdefault(lk, oid)
    pool = K.closet(items)
    by = {p["id"]: p for p in pool}
    out = []
    for x in d["looks"]:
        if x["scene"] not in ("outfit", "partly visible"):
            continue
        m = K.match(x, pool)
        m["can"] = m["can"] and x["scene"] == "outfit"
        m.pop("whole")
        m["gap"] = K.gap(x, m) if x["scene"] == "outfit" and not m["can"] else None
        out.append(x | m | {"temps": K.temps([by[y["id"]] for y in m["yours"]]), "saved": saved.get(x["id"])})
    out.sort(key=lambda x: (not x["can"], -x["score"]))
    size = sum(f.stat().st_size for x in out if (f := LOOK_DIR / f"{x['id']}.jpg").is_file())   # (for "Keep all look pictures on this device")
    more = goes_with(items, together, no, [{y["id"] for y in x["yours"]} for x in out if x["can"]], d["stats"])
    return more | {"looks": out, "total": len(d["looks"]) - len(d["own"]), "unlock": K.unlock(d["looks"], [p for i in ordered for p in [K.piece_of(i)] if p]), "source": d.get("source", ""), "mb": round(size / 1e6)}


def look_for(ids: list, by: dict, look: dict, near: float, rough: bool = False) -> dict:
    """What a pick takes from a look: its idea, and how each piece is worn there, as far as that can be done with this one. rough: rain or wind, nothing for an open jacket or a hood that's down."""
    mine = {p["id"]: p for p in K.closet([by[i] for i in ids if i in by])}
    tops, worn = [i for i in ids if i in mine and mine[i]["cat"] in ("top", "outer")], []
    for y in K.match(look, list(mine.values()))["yours"]:
        q = look["pieces"][y["p"]]
        how = K.worn_here(q.get("worn") or "", mine[y["id"]], y["id"] in tops[:-1]) if q["slot"] != "extra" else ""   # (an extra: a sweater over the shoulders)
        if rough and mine[y["id"]]["cat"] == "outer":
            how = ", ".join(x for x in how.split(", ") if "open" not in x and "hood" not in x)
        if how:
            worn.append([y["id"], how])
    return {"id": look["id"], "near": near, "trick": look["trick"], "worn": worn}


def goes_with(items: list, together: dict, no: set, can: list, stats: dict) -> dict:
    """{"goes": {piece: [[partner, days worn together, looks with both], ...]}, "in_looks": {piece: looks they can wear with it}}. Partners by the rules that
    hold on any day (Closet.fits 1 to 5): what they wear together first, then what the stylists combine, and for a piece these say little about (a teal tee) what
    goes with its color; three of a kind, nine in all. can: the pieces of each look they can wear."""
    own = {i["id"]: i | {"kind": K.type_of(i), "rank": K.rank(i)} for i in items if i["category"] != "keepsake" and _visible(i)}
    kp = {k: p for k, i in own.items() for p in [K.piece_of(i)] if p}
    both, in_looks = {}, {}
    for ids in can:
        for a in ids:
            in_looks[a] = in_looks.get(a, 0) + 1
            for z in ids:
                if a < z:
                    both[(a, z)] = both.get((a, z), 0) + 1
    slot = {0: "inner", 1: "mid", 2: "mid", 3: "outer", 4: "bottom", 5: "shoes"}
    got: dict = {k: [] for k in own}
    for a, z in ((a, z) for a in own for z in own if a < z):
        x, y = sorted((own[a], own[z]), key=lambda i: (i["rank"], i["id"]))   # (from the skin out)
        days, seen = together.get((a, z), 0), both.get((a, z), 0)
        if (a, z) in no or x["rank"] == y["rank"] or not days and (x["keep_out"] or y["keep_out"]) or {x["rank"], y["rank"]} <= {0, 1, 2} and not ("base" in _layer(x) and "mid" in _layer(y)):
            continue   # (two tees, two pairs of pants)
        if not days and not seen:
            job = K.only_work(x) or K.only_work(y)
            if job and not for_work(y if K.only_work(x) else x):
                continue
            if abs((x["formality"] or 2) - (y["formality"] or 2)) > 2 or color_check([x, y])[0] != "ok" or y["rank"] <= 4 and x["rank"] != 3 and _col(x) == _col(y) and not tone_on_tone(x):
                continue
            if "dress" in (x["category"], y["category"]) and "mid" not in _layer(x) + _layer(y) and 3 not in (x["rank"], y["rank"]) and 5 != y["rank"]:
                continue   # (a tee under a dress is an idea for some, but not a rule)
            if not SET["fitted_wide"] and x["id"] in kp and y["id"] in kp and kp[x["id"]]["fitted"] and kp[y["id"]]["fit"] == "wide" and y["rank"] == 4:
                continue
            if "shorts" in (x["kind"], y["kind"]) and (x["rank"] in (2, 3) or y["rank"] == 5 and (y["formality"] or 2) > 3):
                continue   # (shorts days are tee days)
        a_, z_ = kp.get(x["id"]), kp.get(y["id"])
        score = K.style_score([{"slot": slot[x["rank"]] if x["rank"] else "inner", **a_}, {"slot": slot[y["rank"]], **z_}], stats) if a_ and z_ else 0.2 if not days and (K.only_work(x) or K.only_work(y)) else 0.0
        fine = 0.1 * color_check([x, y])[1] if not (days or seen or score > 0.15) and {x["rank"], y["rank"]} != {3, 5} else 0
        if days or seen or score > 0.15 or fine > 0.05:
            for i, j in ((a, z), (z, a)):
                got[i].append((-days, -seen, -fine if fine else -score, j))
    out = {}
    for k, v in got.items():
        n, keep, sure = {}, [], sum(d or l or s < -0.15 for d, l, s, _ in v)
        for days, seen, s, j in sorted(v):
            if s >= -0.15 and not days and not seen and (sure >= 4 or n.get(own[j]["category"], 0) >= 2):
                continue
            cat = own[j]["category"]
            if n.get(cat, 0) < 3 and len(keep) < 9:
                n[cat] = n.get(cat, 0) + 1
                keep.append([j, -days, -seen])
        if keep:
            out[k] = keep
    return {"goes": out, "in_looks": in_looks}


def _layer(i: dict) -> str:
    return i["layer_role"] or K.TYPES.get(i["kind"], ("", ""))[1]


def for_work(i: dict) -> bool:
    """What goes with work clothes."""
    n, f = i["name"].lower(), i["formality"] or 2
    return bool(i["work"]) or {"bottom": i["kind"] in ("trousers", "chinos", "skirt") and f >= 2, "shoes": f >= 3, "dress": f >= 3, "outer": "denim" not in n, "top": i["kind"] in ("sweater", "cardigan") and f >= 3}.get(i["category"], False)


_SHADES = {"dark", "light", "warm", "off", "washed", "night", "forest", "deep", "medium", "midnight"}   # half a color's name


@lru_cache(4096)
def _word(color: str) -> str:
    w = re.split(r"[ (/,]+", color.strip().lower())
    return " ".join(w[:2 if w[0] in _SHADES else 1])


def _col(i: dict) -> str:
    """A piece's color in a word ("dark brown" and "dark gray" are two)."""
    return _word(i.get("color_name") or "")


# Color harmony (guidance, from the style library): neutrals and earth tones mix freely, at most ONE accent color per
# outfit, and two different accents never go together. Bolder mixes only appear as a labeled "experimental" pick.
_FAM = [("denim", ("medium wash", "light wash")), ("warm", ("red", "crimson", "coral", "berry")),
        ("cool", ("royal", "bijou", "dover", "ocean", "periwinkle", "teal", "deep green")),
        ("earth", ("olive", "brown", "tan", "major", "rust", "beige", "khaki")),
        ("dark", ("black", "dark gray", "dark grey", "charcoal", "dark smoke")),
        ("light", ("white", "chalk", "cream", "natural", "warm ash", "ecru")),
        ("gray", ("gray", "grey", "smoke")), ("navy", ("navy", "midnight"))]
_NEUTRAL = {"dark", "light", "gray", "navy", "lightblue"}


def _fam(i: dict) -> tuple:
    """(family, exact color word) for a piece; family None when the color is unknown."""
    return _family((i.get("color_name") or "").strip().lower(), i.get("category"), i.get("subcategory") or "")


@lru_cache(4096)
def _family(c: str, cat: str, sub: str) -> tuple:
    if not c:   # (shoes nobody could name one color for are the bright spot of an outfit)
        return ("warm", "multi") if cat == "shoes" else (None, "")
    if c.startswith("blue"):
        return ("denim" if sub in ("jeans", "jacket") else "lightblue" if sub == "shirt" else "cool"), "blue"
    for fam, keys in _FAM:
        if any(c.startswith(k) or f" {k}" in f" {c}" for k in keys):
            return fam, _word(c)
    return {"green": "cool", "blue": "cool"}.get(f := K.FAMILY.get(K.color_of(c)), f), _word(c)   # (colors nothing here had so far: "burgundy", "yellow")


@lru_cache(4096)
def _pair(a: tuple, b: tuple) -> int:
    """1 goes well, 0 fine, -1 clash."""
    (fa, ca), (fb, cb) = sorted((a, b))
    if fa is None or fb is None:
        return 0
    if fa == fb:
        if fa in ("warm", "cool"):
            return 0 if ca == cb else -1  # two different reds or two different blues/teals compete
        return 1 if fa == "earth" else 0  # tonal neutrals and denim-on-denim are fine, earth tones love each other
    if {fa, fb} == {"warm", "cool"}:
        return -1
    if {fa, fb} == {"dark", "navy"}:
        return 0
    if fa in _NEUTRAL and fb in _NEUTRAL:
        return 1
    if {fa, fb} in ({"lightblue", "denim"}, {"lightblue", "cool"}, {"denim", "cool"}, {"earth", "warm"}, {"earth", "cool"}):
        return 0
    if {fa, fb} == {"navy", "cool"} and "royal" in (ca, cb):
        return 0
    return 1


def color_check(pcs: list) -> tuple:
    """(verdict, score): verdict 'ok' (goes together), 'bold' (experimental: 2 accents or one clash) or 'no'."""
    fams = [_fam(x) for x in pcs]
    known = [f for f in fams if f[0]]
    accents = {c for f, c in known if f in ("warm", "cool")}
    ps = [_pair(known[i], known[j]) for i in range(len(known)) for j in range(i + 1, len(known))]
    clashes = sum(p < 0 for p in ps)
    score = sum(ps) / max(1, len(ps))
    if clashes == 0 and len(accents) <= 1:
        return "ok", score
    if clashes <= 1 and len(accents) <= 2:
        return "bold", score
    return "no", score


def tone_on_tone(i: dict) -> bool:
    """A layer (or a top) in the same color as what's next to it: fine in quiet colors, unless they'd rather not."""
    return SET["tonal"] and _fam(i)[0] not in ("warm", "cool")


# ---------------- today's picks
def ways(d: dict) -> list:
    """How to dress for the day: [(the layer's warmth, the jacket's warmth)], each None or (from, to). For somebody who runs warm; the day
    is a colder one for the others (RUNS)."""
    hi, rain, wind = d["high_f"], is_rain(d), is_wind(d)
    if hi >= 80:
        return [(None, None)]
    if hi >= 72:
        return [(None, None)] + [((1, 2), None)] * (d["low_f"] < 56)   # an open shirt you can take off
    if hi >= 62:
        return [(None, (2, 4))] if rain else [(None, (3, 3))] if wind else [((2, 3), None), (None, (3, 3))]   # one thing over the tee
    if hi >= 52:
        return [((2, 3), (2, 4)), (None, (3, 4))] if rain else [((2, 4), (3, 4)), (None, (3, 4))] + [((3, 4), None)] * (not wind)
    return [((3, 4), (4, 4) if rain else (4, 5) if hi >= 45 else (5, 5))]


def is_rain(d: dict) -> bool:
    return (d.get("rain_pct") or 0) >= 50


def is_wind(d: dict) -> bool:
    return (d.get("gust_mph") or 0) >= 30


def off(v, want: tuple) -> float:
    """How far a warmth is from the wanted one: 0 inside."""
    return max(want[0] - v, v - want[1], 0)


def rainproof(i: dict) -> bool:
    n = f"{i['name']} {i['notes']}".lower()
    return K.type_of(i) == "shell" or bool(re.search(r"waterproof|gore-?tex|rainfoil|blocktech", i["name"].lower()) or re.search(r"\brain (parka|jacket|coat|shell)\b", n))


def noun(i: dict) -> str:
    """A piece in a sentence: "flannel", "rain parka", "baggy jeans"."""
    n, kind = i["name"].lower(), K.type_of(i)
    special = {"overshirt": ("flannel",), "shirt": ("oxford", "linen", "denim"), "jacket": ("denim", "blouson", "fleece"), "sweater": ("cable",), "parka": ("down", "rain"), "jeans": ("baggy", "selvedge")}
    word = next((w for w in special.get(kind, ()) if w in n), "")
    return word if word in ("flannel", "blouson") else f"{word} {kind}".strip() or {"outer": "jacket", "bottom": "pants", "shoes": "shoes", "dress": "dress"}.get(i["category"], "top")


def shade(i: dict) -> str:
    return re.split(r"[(,/]", i["color_name"])[0].strip().lower()


def short(i: dict) -> str:
    """The name without the brand and the small print."""
    brand = i.get("brand") or ""
    return re.sub(r"^The\s+|\s*\(.*?\)|,.*$|\s*\u00d7.*$", "", i["name"][len(brand):].strip() if brand and i["name"].lower().startswith(brand.lower() + " ") else i["name"]).strip()


def cap(x: str) -> str:
    return x[:1].upper() + x[1:]


def label(i: dict) -> str:
    name = short(i)
    return f"{shade(i)} {name if re.search(r'UT |[^ -~]', name) else name.lower()}".strip()   # (a print tee keeps the name of what's on it)


class Closet:
    """Their pieces for a day, with the usual warmth and layer where none is noted, and `said`: what's missing for it, in a sentence each.
    d: the day as it feels to them (day_for), which the clothes are chosen for: .felt; .d is the day as it is, for the words. only: a piece every outfit has."""

    def __init__(self, d: dict, s: dict, only: int = 0, day: str = ""):
        usual_, self.d, self.felt, self.mine, self.said, self.only = {x["name"]: x for x in s["types"]}, d.get("real") or d, d, [], [], only
        self.day = day or d.get("date") or there()["day"]
        self.no, self.never = {frozenset(x) for x in s.get("no_pairs") or []}, {tuple(v) for v in s["taste"]["skipped_sets"]}   # pairs and outfits they said no to
        for i in s["items"]:
            x = usual_.get(K.type_of(i)) or {}
            if i["status"] == "owned" and i["category"] != "keepsake" and (not i.get("keep_out") or i["id"] == only) and goes(i["category"], x.get("category", i["category"])):   # (not trousers among the tops)
                self.mine.append(i | {"kind": K.type_of(i), "warmth": i["warmth"] or x.get("warmth") or 0, "layer_role": i["layer_role"] or x.get("layer_role") or ""})
        self.by = {i["id"]: i for i in self.mine}
        self.kp = {i["id"]: p for i in self.mine for p in [K.piece_of(i)] if p}
        dry = lambda cat, ok: any(i["category"] == cat and i["laundry"] == "clean" and ok(i) for i in self.mine)
        self.jacket = dry("outer", bool)   # there's a clean one at all
        self.dry = {"outer": dry("outer", rainproof), "shoes": dry("shoes", rainproof), "bottom": dry("bottom", lambda i: i["kind"] != "shorts" and not i["no_rain"])} | {k: dry(k, lambda i: not i["no_rain"]) for k in ("top", "dress")}   # what there is for rain

    def fits(self, pcs: list, look: bool = False, new: int = 0) -> tuple:
        """Whether these go together on this day, the one place for the rules: ("", color verdict, its score), or what speaks against it: dressy, fitted, double,
        color, clash, pair, shorts, wet, bare (no jacket in rain or wind), or only the temperature: warm, thin. pcs: from the skin out, then pants and shoes; socks, belts and keepsakes don't count.
        look: made after one of the stylists' looks, which decides how far apart dressy and casual may be. new: only what this one piece changes (the rest is
        what they chose)."""
        pcs = [i for i in pcs if _visible(i)]
        by = lambda cat: next((i for i in pcs if i["category"] == cat), None)
        tops, o, b, sh = [i for i in pcs if i["category"] == "top"], by("outer"), by("bottom") or by("dress"), by("shoes")   # (a dress has the place of the pants, and nothing under it)
        one = bool(b) and b["category"] == "dress"
        tee, over, it = tops[0] if tops and not one else None, tops if one else tops[1:], next((i for i in pcs if i["id"] == new), None)
        about = lambda *who: it is None or any(it is x for x in who)
        f = [i["formality"] or 2 for i in pcs]
        if not look and (max(f) - min(f) if not it else max(abs(x - (it["formality"] or 2)) for x in f)) > 2:
            return "dressy", "", 0
        if not SET["fitted_wide"] and tee and b and (self.kp.get(tee["id"]) or {}).get("fitted") and (self.kp.get(b["id"]) or {}).get("fit") == "wide" and not o and not any(i["kind"] in ("overshirt", "shirt") for i in over) and about(tee, b, *over):
            return "fitted", "", 0   # their rule: fitted tees go under an open layer, or with the straighter pants
        if not look and sum(i["kind"] in ("shirt", "overshirt") for i in tops) > 1 and about(*tops):
            return "double", "", 0   # a shirt over a shirt: two collars
        lays = over or [o] * bool(o)
        if any(_col(x) == _col(y) and about(x, y) and not tone_on_tone(x) for x, y in ([(x, y) for x in lays for y in (tee, b)] if lays else [(tee, b)]) if x and y):
            return "color", "", 0    # their rule: the layer is a different color from the tee and the pants
        verdict, score = color_check(pcs)
        if verdict == "no" and not (it and color_check([i for i in pcs if i is not it])[0] == "no"):
            return "clash", verdict, score   # colors that don't go together, even for an experimental pick
        if self.no and any(frozenset((x["id"], y["id"])) in self.no and about(x, y) for x in pcs for y in pcs if x is not y):
            return "pair", verdict, score
        shorts, d = bool(b) and b["kind"] == "shorts", self.felt
        if shorts and lays and about(b, *lays):
            return "shorts", verdict, score   # shorts days are tee-only days
        if is_rain(d) and any(x and self.dry[x["category"]] and about(x) and x["id"] != self.only and (not rainproof(x) if x is o or x is sh else x["no_rain"]) for x in (o, sh, b, *tops)):
            return "wet", verdict, score
        if not o and not it and not shorts and self.jacket and (is_rain(d) or is_wind(d) and not self.only) and d["high_f"] < 72:
            return "bare", verdict, score     # rain and wind want a jacket, until it's warm (a sweater they asked for may do against the wind)
        if (about(o, *tops) or shorts) and self.d is not NO_FORECAST:
            lo, hi = K.temps([p for p in (self.kp.get(i["id"]) for i in pcs) if p])
            if lo - 1 > day_c(d):
                return "thin", verdict, score
            if hi + 1 < day_c(d) and not is_rain(d) and (lays or tee and tee["kind"] not in BASES or one and b["warmth"] > 1):   # (a rain jacket is worn for the rain, and it's never too hot for just a tee)
                return "warm", verdict, score
        return "", verdict, score

    def refuses(self, ids) -> bool:
        """Whether they said no to this outfit, or to two of its pieces together."""
        ids = set(ids)
        return tuple(sorted(i for i in ids if i in self.by and _visible(self.by[i]))) in self.never or any(p <= ids for p in self.no)

    def get(self, name: str, want, none: str = "") -> tuple[list, str]:
        """The clean pieces that fit best, and a sentence when the right ones are in the wash (then these are the next best). want(piece): None (never),
        0 (right) or how far off it is; name: what several of the right ones are called; none: what to say when there are none at all."""
        rate = [(w, i) for i in self.mine for w in [want(i)] if w is not None]
        clean = [(w, i) for w, i in rate if i["laundry"] == "clean"]
        best = min((w for w, _ in clean), default=None)
        out, right = [i for w, i in clean if w == best], [i for w, i in rate if w == 0]
        if not rate:
            return [], f"There are no {none or name} in your closet yet."
        if not right or best == 0:
            return out, ""
        gone = (f"Your {noun(right[0])} is" if len(right) == 1 else f"Your {name} are") + (" in the wash" if any(i["laundry"] == "dirty" for i in right) else " at home" if any(i["laundry"] == "home" for i in right) else " away")
        return out, gone + (f", so the {shade(out[0])} {noun(out[0])} step{'' if out[0]['category'] in ('bottom', 'shoes') else 's'} in." if len(out) == 1 else ".")

    def need(self, name: str, want, none: str = "") -> list:
        out, missing_ = self.get(name, want, none)
        self.said += [missing_] * bool(missing_)
        return out

    def jackets(self, want: tuple) -> tuple[list, str]:
        """For rain: one that keeps it out before anything that's only warm, and denim or down last."""
        rain = is_rain(self.d)
        return self.get("rain jackets" if rain else "jackets", lambda i: jacket_off(i, want, rain), "jackets")


BASES = ("tee", "long-sleeve tee", "polo", "turtleneck", "tank top", "blouse", "bodysuit")
ALONE = ("sweater", "cardigan", "sweatshirt", "hoodie", "overshirt")   # worn with nothing (or any tee) under them, when there's nothing else


def jacket_off(i: dict, want: tuple, rain: bool) -> float | None:
    """How far a jacket is from the wanted warmth. For rain: one that keeps it out before anything that's only warm, and denim or down last."""
    if i["category"] != "outer" or K.only_work(i):
        return None
    return off(i["warmth"], want) + (10 * (not rainproof(i)) + 10 * bool(re.search(r"denim|down", i["name"].lower())) if rain and not (rainproof(i) and not off(i["warmth"], want)) else 0)


def layer_off(i: dict, want: tuple) -> float | None:
    return off(i["warmth"], want) if i["category"] == "top" and "mid" in i["layer_role"] and i["kind"] in K.TYPES and not K.only_work(i) else None


def wants(d: dict) -> dict:
    """{place: how far off a piece is on a day like this}: 0 right, None never (see Closet.get)."""
    hi, rain = d["high_f"], is_rain(d)
    shorts_ok = hi >= 75 and d["low_f"] >= 58 and not rain   # shorts only on warm, dry days with no cold start
    wet = lambda i: int(rain and i["no_rain"])
    return {"tees": lambda i: None if i["category"] != "top" or K.only_work(i) else wet(i) if i["kind"] in BASES and (i["warmth"] <= 1 or hi < 66) else 1 if i["kind"] == "shirt" else 2 if i["kind"] in BASES else 3 if i["kind"] in ALONE else None,
            "bottoms": lambda i: None if i["category"] != "bottom" or K.only_work(i) or i["kind"] not in K.TYPES or i["kind"] == "shorts" and not shorts_ok else wet(i) or int(i["kind"] == "skirt" and i["warmth"] < 2 and hi < 50),
            "dresses": lambda i: None if i["category"] != "dress" or K.only_work(i) or i["kind"] not in K.TYPES else wet(i) or int(i["warmth"] > 2 and hi >= 72),
            "shoes": lambda i: None if i["category"] != "shoes" or K.only_work(i) or i["kind"] not in K.TYPES or i["kind"] == "sandals" and not shorts_ok else int(rain and not rainproof(i))}


def roles(clo: Closet) -> dict:
    """What there is to dress with today."""
    d, w = clo.felt, wants(clo.felt)
    (tees, a), (bottoms, b), (dresses, _) = clo.get("tees", w["tees"], "tops"), clo.get("pants", w["bottoms"], "pants or skirts"), clo.get("dresses", w["dresses"])
    clo.said += [x for x in (a, b) if x and not (dresses and (not tees or not bottoms))]   # (who has a dress to wear isn't missing anything)
    r = {"tees": tees, "bottoms": bottoms, "dresses": dresses, "shoes": clo.need("waterproof shoes" if is_rain(d) else "shoes", w["shoes"], "shoes")}
    options = []   # ways to dress: (layers, jackets, what's missing for it)
    for m, o in ways(d):
        layers, a = clo.get("shirts and sweaters", lambda i: layer_off(i, m)) if m else ([], "")
        jackets, b = clo.jackets(o) if o else ([], "")
        options.append((layers or [None], jackets or [None], [x for x in (a, b) if x]))
    good = [x for x in options if not x[2]]
    if not good:
        clo.said += options[0][2]
    return r | {"plan": [x[:2] for x in good or options for _ in range(max(len(x[0]), len(x[1])))]}   # (one line per piece: all of them come up as often)


def around(clo: Closet, r: dict, i: dict) -> list:
    """roles() for outfits around one piece: it's the only one for its place. A shirt has two, under a sweater and open over a tee."""
    rank, plan = K.rank(i), r["plan"]
    if i["category"] == "dress":
        return [r | {"tees": [], "bottoms": [], "dresses": [i]}]
    r = r | {"dresses": r["dresses"] if rank in (3, 5) or rank == 2 and i["kind"] != "hoodie" else []}
    under = r | {"dresses": [], "tees": [i], "plan": [([m for m in ms if m is not i] or [None], os_) for ms, os_ in plan]}
    over = r | {"plan": [([i], os_) for ms, os_ in plan if ms != [None]] or [([i], [None])], "tops": [i]}
    if rank == 1:
        return [under, over]
    if rank == 5:
        return [r | {"shoes": [i]}]
    if rank == 4:
        return [r | {"bottoms": [i]} | ({"plan": [([None], [None])]} if i["kind"] == "shorts" else {})]
    return [{0: under, 2: over, 3: r | {"plan": [(ms, [i]) for ms, os_ in plan if os_ != [None]] or [([None], [i])], "outer": [i]}}[rank]]


def outfits_with(clo: Closet, r: dict, s: dict, i: dict, shuffle: int, onsite: bool) -> list:
    """Set number `shuffle` of picks that all have one piece. Socks and belts take their place in the everyday ones."""
    if onsite:
        got = []
        for k in range(3 * (shuffle + 1)):   # (one at a time: in a set of three every polo is another one)
            got += work_set(clo, r | {{"top": "polos", "bottom": "pants", "dress": "dresses", "shoes": "shoes"}.get(i["category"], "jackets"): [clo.by[i["id"]]]}, s, got, [], k, 1)
        got = [x for n, x in enumerate(got) if x["item_ids"] not in [y["item_ids"] for y in got[:n]]][3 * shuffle:]
    elif _visible(i):
        got = drawn_around(clo, r, s, clo.by[i["id"]], shuffle)
    else:
        got = [x | {"item_ids": [k for k in x["item_ids"] if clo.by[k]["kind"] != K.type_of(i)] + [i["id"]]} for x in drawn(todays_pool(clo, r, s), s, shuffle)]
    return [x | explain_basic(x, clo.by) for x in got]


def drawn_around(clo: Closet, r: dict, s: dict, i: dict, shuffle: int) -> list:
    """Three outfits with one piece: the first follows a stylists' look when there's one with it, and the rest of them is as different as it goes."""
    more = [m for m in clo.mine if m["laundry"] == "clean" and layer_off(m, (1, 3)) == 0]
    for plan in (r["plan"], r["plan"] + [(more or [None], os_) for _, os_ in r["plan"]]):   # (black pants on a rainy day, and the rain parka is black too: with something in another color between them)
        pools = [todays_pool(clo, x, s) for x in around(clo, r | {"plan": plan}, i)]
        cands = list({c["vis"]: c for p in pools for c in p["cands"]}.values())
        cands = [c for c in cands if not c["bold"] and not c["off"]] if sum(not c["bold"] and not c["off"] for c in cands) >= 3 else cands
        if len(cands) >= 3:
            break
    rnd, out, taken = random.Random(f"{clo.day}-{i['id']}"), [], []
    chance = {c["vis"]: rnd.random() + c["worth"] + 0.5 * (c["look"] or (0, 0))[1] for c in cands}
    follows = lambda c: bool(c["look"]) and c["look"][1] >= .62
    for _ in range(shuffle + 1):
        out = []
        while len(out) < 3:
            rate = [(follows(c) and not out, -sum(len(set(c["vis"]) & set(x["vis"])) for x in out), chance[c["vis"]], c["vis"]) for c in cands if c["vis"] not in taken]
            if not rate:
                break
            best = max(rate)[3]
            taken.append(best)
            out.append(next(c for c in cands if c["vis"] == best))
    return [finish(pools[0], c, rnd) for c in out]


def note_with(clo: Closet, i: dict, picks_: list, clean: str) -> str:
    """What to know before they wear a piece on this day, or "". clean: clean_ones()"""
    d, out = clo.d, ["It's at home."] if i.get("at_home") else ["It's in the wash now."] if i.get("washing") else []
    if not picks_:
        return " ".join([*out, f"Nothing {clean} goes with it right now."])
    pcs = [clo.by[k] for k in picks_[0]["item_ids"] if k in clo.by]
    why = clo.fits(pcs)[0] if _visible(i) and not picks_[0].get("work") else ""
    if why == "warm":
        eve, (lo, hi) = D.temp(clo.felt, 20), K.temps([clo.kp[p["id"]] for p in pcs if p["id"] in clo.kp])
        out.append(f"Warm for {D.deg(d['high_f'])}\u00b0, better {'in the evening' if eve is not None and (eve - 32) * 5 / 9 <= hi + 1 else 'on a cooler day'}.")
    elif why == "thin":
        out.append(f"Light for {D.deg(d['high_f'])}\u00b0, better on a warmer day.")
    if is_rain(d) and i["category"] in ("outer", "shoes") and not rainproof(i):
        out.append("Rain is likely, and it isn't waterproof." if i["category"] == "outer" else "Rain is likely, and these aren't waterproof.")
    elif is_rain(d) and i["no_rain"]:
        out.append("Rain is likely, and you keep this one out of the rain.")
    return " ".join(out)


def comes_off(clo: Closet, pcs: list) -> tuple:
    """(what's worn on the outside, the hour from which the rest is warm enough): the jacket, else what's over the tee. None for the hour: it stays on."""
    tops = [i for i in pcs if i["category"] == "top"]
    it = next((i for i in pcs if i["category"] == "outer"), None) or (tops[-1] if tops[1:] or tops and any(i["category"] == "dress" for i in pcs) else None)
    if not it or is_rain(clo.d) or is_wind(clo.d) and it["category"] == "outer" or not [i for i in pcs if i is not it and i["category"] in ("top", "dress")]:
        return it, None
    rest = [clo.kp[i["id"]] for i in pcs if i is not it and i["id"] in clo.kp]
    return it, D.off_from(clo.felt, K.temps(rest)[0] * 9 / 5 + 32 - 2)


def in_short(clo: Closet, p: dict) -> dict:
    """{"title": what to call it, "line": the one thing to do today, "pieces": [[id, a few words]], "note" and "why": the day in words}. What the morning job wrote
    stays, and what was written for a day with plans; for the others only what's true for them, by the forecast as it is now: headline, card and text say the same."""
    if not p.get("auto"):
        return {"title": p["name"], "line": p.get("line") or "", "pieces": p.get("pieces") or []}
    pcs = [clo.by[i] for i in p["item_ids"] if i in clo.by]
    tops, by = [i for i in pcs if i["category"] == "top"], lambda cat: next((i for i in pcs if i["category"] == cat), None)
    one = by("dress")
    o, b, sh, (it, h), wet, written = by("outer"), by("bottom") or one, by("shoes"), comes_off(clo, pcs), is_rain(clo.d), p.get("plan") and not p.get("everyday")
    day_ = day_note(clo.d, pcs, spare_jacket(clo, pcs), h or (0 if clo.d.get("hours") else None))
    if wet:
        at = D.rain_from(clo.d)
        line = f"Rain {'likely' if at is None else 'from ' + D.digits(at)}: take an umbrella."
    elif o and is_wind(clo.d):
        line = f"Gusts to {D.wind(clo.d['gust_mph'])}: keep the {K.plain(o)} on."
    elif h:
        line = f"Take the {K.plain(it)} off by {D.clock(h)}: the {K.plain(([i for i in tops if i is not it] or [b])[-1])} is enough."
    elif written:
        line = p["wear"][0] if p.get("wear") else ""
    elif it and clo.d.get("hours"):
        line = f"Keep the {K.plain(it)} on, it won't get over {D.deg(clo.d['high_f'])}\u00b0."
    else:
        say = re.split(r"(?<=\.)\s", day_)
        line = next((x for x in say if x.endswith(("for the morning.", "for later."))), say[0])
    dressed, theirs, out = p.get("work") or written, dict(p["look"]["worn"]) if p.get("look") else {}, []
    collar = lambda i: i["kind"] in ("shirt", "polo", "overshirt")
    pants = f"{K.color_said(b)} {b['kind'] if b['kind'] in ('jeans', 'shorts', 'skirt', 'dress', 'jumpsuit', 'leggings') else 'pants'}".strip() if b else ""
    for i in pcs:
        k = next((k for k, x in enumerate(tops) if x is i), None)
        if i["id"] in theirs:
            say = theirs[i["id"]]
        elif k == 0 and not one:
            top = tops[1] if tops[1:] else o
            say = "Tucked in" + (", collar out" if tops[1:] and collar(i) else "") if dressed else f"Under the {K.plain(top)}, {'collar' if collar(i) else 'neck'} just showing" if top else "On its own today"
        elif k is not None and one:
            say = f"Over the {K.plain(tops[k - 1] if k else one)}" + (f", off by {D.clock(h)}" if h and i is it else "")
        elif i is one:
            top = tops[0] if tops else o
            say = f"Under the {K.plain(top)}" if top else "On its own today"
        elif k:
            say = f"{'Open over' if i is tops[-1] and i['kind'] in ('overshirt', 'shirt') else 'Over'} the {K.plain(tops[k - 1])}" + (f", off by {D.clock(h)}" if h and i is it else "")
        elif i is o:
            say = "Keeps the rain out" if wet and rainproof(o) else "Keeps the wind out" if is_wind(clo.d) else f"Until about {D.clock(h)}, then over your arm" if h else "On all day"
        elif i is b:
            note, high = clo.kp.get(b["id"]) or {}, sh and (sh["kind"] == "boots" or (clo.kp.get(sh["id"]) or {}).get("type") == "high-tops")   # (what they noted about their pants comes first)
            say = (f"Good for {D.deg(clo.d['high_f'])}\u00b0" if clo.d["high_f"] >= 72 else "") if b["kind"] in ("shorts", "skirt", "leggings") else "Let them stack a little" if note.get("stack") else high and note.get("cuff") or "Hem just touching the shoe"
        elif i is sh:
            say = "Keep your feet dry" if wet and rainproof(sh) else f"Go with the {pants}" if pants else ""
        else:
            same = lambda x: bool(x) and _fam(i)[0] is not None and _fam(i)[0] == _fam(x)[0]
            belt = i["kind"] == "belt"
            say = ("Matches the shoes" if belt else "Match the shoes") if same(sh) else f"Tonal with the {b['kind'] if b['kind'] in ('shorts', 'skirt', 'dress', 'jumpsuit') else 'pants'}" if same(b) else ""
        if say:
            out.append([i["id"], say[0].upper() + say[1:]])
    lead = next((x for x in (*LEADS, tucked()) if x and (p.get("why") or p.get("note") or "").startswith(x)), "")
    return {"title": p["name"] if written else title_of(pcs), "line": line, "pieces": out} | ({} if written or clo.d is NO_FORECAST else dict.fromkeys(("note", "why"), lead + day_))


LEADS = NEWS, TRY_ON, BEST = "Something new: a combination you haven't worn yet. ", "Experimental colors: a bolder mix to try on, not a sure thing. ", "The dressiest of what's clean. "   # what may stand before the words about the day


def tucked() -> str:
    """Their own rule for work days ("Tucked in, belt matching the shoes"), before the words about the day."""
    rule = SET["work"]["rule"].strip().rstrip(".")
    return f"{work_word()}: {rule[:1].lower()}{rule[1:]}. " if rule else ""


def spare_jacket(clo: Closet, pcs: list) -> dict | None:
    """Something to take along for a cold start: a light jacket that goes with the rest."""
    jackets = [i for i in clo.mine if i["category"] == "outer" and i["laundry"] == "clean" and i["warmth"] <= 4 and i["kind"] != "blazer" and not K.only_work(i) and color_check([*pcs, i])[0] == "ok"]
    return min(jackets, key=lambda i: (off(i["warmth"], (3, 3)), -color_check([*pcs, i])[1], i["id"]), default=None)


def day_note(d: dict, pcs: list, spare: dict | None = None, off_at: int | None = None) -> str:
    """How to wear these pieces on a day like this. Says only what's true for them. off_at: the hour from which what's on the outside isn't needed any more (comes_off), 0
    when it stays on all day; None: nobody knows, the forecast has no hours."""
    if d is NO_FORECAST:
        return "There's no forecast right now, so look outside before you choose a jacket." if SET["home"] else "For a mild day." + " Take a jacket along when it's cold outside." * (not any(i["category"] == "outer" for i in pcs))
    hi, lo, word, at8 = d["high_f"], round(d["low_f"]), D.word(d["high_f"]), D.temp(d, 8)
    late = at8 is not None and round(at8) - lo > 2   # it's the evening that gets cold, not the morning
    lo = lo if late or at8 is None else round(at8)
    tops, jacket = [i for i in pcs if i["category"] == "top"], next((i for i in pcs if i["category"] == "outer"), None)
    one = next((i for i in pcs if i["category"] == "dress"), None)
    over = (tops if one else tops[1:]) + [jacket] * bool(jacket)
    base = noun(one or tops[0]) if one or tops else "top"
    chilly = hi >= 52 and lo <= (45 if over else 55)
    stays = off_at == 0 or jacket and (is_rain(d) or is_wind(d))   # it keeps that out, so it doesn't come off when it warms up
    if not over:
        out = f"{word}: just the {base}."
    elif len(over) == 1:
        out = f"{word}: the {noun(over[0])} over the {base}." + (" Take it off when it warms up." if hi >= 62 and not (chilly and jacket) and not stays else "")
    else:
        out = f"{word}: {', '.join([base, *map(noun, over[:-1])])} and {noun(over[-1])}. " + (f"Indoors the {noun(over[-1])} can go." if not jacket else f"Indoors the {noun(tops[-1])} can go too." if off_at else f"If you get warm, the {noun(tops[-1])} goes first.")
    if chilly:
        out += f" {D.word(lo, D.STARTS)} {'evening' if late else 'start'} ({D.deg(lo)}\u00b0{SET['temp']}): " + (f"take {f'the {shade(spare)} {noun(spare)}' if spare else 'a jacket'} for {'later' if late else 'the morning'}." if not jacket else
                                                                                  f"keep the {noun(jacket)} on." if stays else f"you'll want the {noun(jacket)} again." if late else f"keep the {noun(jacket)} on until it warms up.")
    if is_rain(d):
        shoes = next((i for i in pcs if i["category"] == "shoes"), None)
        out += f" Rain likely ({round(d['rain_pct'])}%): " + ("waterproof shoes" if shoes and rainproof(shoes) else "these shoes aren't waterproof, mind the puddles" if shoes else "mind the puddles") + ("." if jacket and rainproof(jacket) else ", and take an umbrella.")
    elif is_wind(d) and jacket:
        out += f" Windy (gusts to {D.wind(d['gust_mph'])}): the {noun(jacket)} keeps it out."
    return out


_TAB: dict = {}


def looks_table(pool: list) -> dict:
    """K.table() for a closet: worked out again only when a piece or the looks change. (A few are kept: all of theirs, with what's ordered, what's in the suitcase.)"""
    key = (_LOOKS["t"], json.dumps(pool))
    v = _TAB.pop(key, None) or K.table(looks()["looks"], pool)
    _TAB[key] = v
    for old in list(_TAB)[:-4]:
        _TAB.pop(old, None)
    return v


def parts(pcs: list) -> dict:
    """What tells two outfits of a set apart: the pants, and the layer (the jacket when there's none, the tee when there's nothing over it)."""
    tops = [i for i in pcs if i["category"] == "top"]
    one = [i for i in pcs if i["category"] == "dress"]
    over = (tops if one else tops[1:]) or [i for i in pcs if i["category"] == "outer"] or tops or one or pcs
    return {"vis": tuple(sorted(i["id"] for i in pcs if _visible(i))), "b": next((i["id"] for i in pcs if i["category"] in ("bottom", "dress")), 0), "lay": over[-1]["id"] if over else 0, "shorts": any(i["kind"] == "shorts" for i in pcs)}


TASTE, NEW = 0.5, 0.4   # how much their taste, and pieces they never wore, can add to a chance of 0 to 1


def todays_pool(clo: Closet, r: dict, s: dict) -> dict:
    """Every outfit the picks of a day are drawn from: a few hundred made up at random from clean pieces that suit the day (Closet.fits), and the
    ones that follow a look by the stylists. r: roles(), or one of around(). {"cands": [{"pcs", parts(), "look": (id, how near), "worth", "novel": never worn together, "bold": bold colors,
    "off": only there because nothing else suits the day}], ...}"""
    kp = clo.kp
    known = lambda l: [i for i in l if not i or i["id"] in kp]   # (not what's only for work, also when its layer says it goes over a tee)
    d, tst, today, tees, bottoms, shoes, dresses = clo.felt, s["taste"], dt.date.fromisoformat(clo.day), known(r["tees"]), known(r["bottoms"]), known(r["shoes"]), known(r["dresses"])
    ways_ = [(known(ms) or [None], known(os_) or [None]) for ms, os_ in r["plan"]]
    rnd = random.Random(today.isoformat())
    hi, rain, wind = d["high_f"], is_rain(d), is_wind(d)
    sporty = lambda i: bool(re.search(r"dry-ex|sport", i["name"].lower()))
    p = {"cands": [], "clo": clo, "socks": [i for i in clo.mine if i["kind"] == "socks" and i["laundry"] == "clean"]}
    if not (tees and bottoms):
        tees = bottoms = []
    if not tees and not dresses:
        return p
    share = 1 if not tees else min(.6, max(.25, len(dresses) / (len(dresses) + len(bottoms)))) if dresses else 0   # how many of the drawn ones are with a dress
    near_face = {i["id"] for i in tees + dresses if K.color_of(i["color_name"] or "") in SET["avoid_near_face"]}
    d0 = day_c(d)
    recent = {int(x) for w in s["recent_wear"] if w["date"] >= (today - dt.timedelta(days=3)).isoformat() for x in str(w["item_ids"] or "").split(",") if x}
    stale = (today - dt.timedelta(days=30)).isoformat()
    never = {tuple(v) for v in tst["recent_sets"] + tst["skipped_sets"]}   # worn in the last 2 weeks, or not for them
    hidden = {i["id"] for i in s["items"] if not _visible(i)}
    theirs = {tuple(sorted(x["item_id"] for x in o["items"] if x["item_id"] not in hidden)) for o in s["outfits"]}   # their outfits and waiting ideas: shown as such
    worn_pairs = set(tst["worn_pairs"])
    data = looks()
    tab = looks_table(list(kp.values())) if data["looks"] else None
    on_top = {i for i, p in kp.items() if p["type"] in K.TOPS}
    cands = {}

    def add(pcs, verdict, cscore, extra=0.0, look=None, off_=0):
        ids = tuple(sorted(i["id"] for i in pcs))
        if ids in never or ids in theirs or clo.only and clo.only not in ids:
            return
        pairs = [f"{ids[a]}-{ids[z]}" for a in range(len(ids)) for z in range(a + 1, len(ids))]
        colors = {"|".join(sorted((_col(x), _col(y)))) for x in pcs for y in pcs if _col(x) != _col(y)}
        liked = sum(tst["pairs"].get(k, 0) for k in pairs) + sum(tst["colors"].get(k, 0) for k in colors)
        # What they wear, keep and skip nudges; chance (0 to 1, drawn for each set) stays in charge. Pieces never worn, or not for a month, get a turn;
        # what they wore in the last days, or all week, gets a rest.
        worth = extra + 0.3 * cscore + max(-TASTE, min(TASTE, 0.15 * liked)) + NEW * sum(not i["wear"]["count"] for i in pcs) / len(pcs) \
            - 0.4 * bool(near_face.intersection(ids)) + 0.15 * any((tst["last_worn"].get(i["id"]) or "9999") < stale for i in pcs) - sum(0.6 * (i["id"] in recent) + 0.3 * (tst["week_count"].get(i["id"], 0) >= 3) for i in pcs)
        if look is None and tab:
            look = K.nearest(list(ids), tab, on_top, .5)
        if ids not in cands or (look or (0, 0))[1] > (cands[ids]["look"] or (0, 0))[1]:
            cands[ids] = parts(pcs) | {"pcs": pcs, "look": look, "worth": worth, "novel": not worn_pairs.intersection(pairs), "bold": verdict == "bold", "off": off_}

    left = []   # right in every other way, but too warm or too thin: only when there's nothing else
    for _ in range(700):
        ms, os_ = rnd.choice(ways_)
        one = share and rnd.random() < share
        m, o, tee, b, sh = rnd.choice(ms), rnd.choice(os_), None if one else rnd.choice(tees), rnd.choice(dresses if one else bottoms), rnd.choice(shoes) if shoes else None
        if tee and tee["kind"] in ALONE:   # (a sweater that's worn alone goes under a jacket, not under another one)
            m = None
        lay = m or o
        if m and tee is m:
            continue
        pcs = [x for x in (tee, m, o, b, sh) if x]
        why, verdict, cscore = clo.fits(pcs)
        if why not in ("", "warm", "thin"):
            continue
        extra = (K.habits([kp[x["id"]] for x in (tee, m, o) if x], kp[b["id"]], kp[sh["id"]] if sh else {"type": ""}) if tee and data["looks"] else 0) + 0.5 * (hi >= 78 and b["kind"] == "shorts") \
            - (0.3 * (not sh["color_name"]) if sh else 0) - 0.4 * (bool(tee) and sporty(tee) and bool(lay))   # hot dry days: lean toward shorts
        if not why:
            add(pcs, verdict, cscore, extra)
        else:
            left.append((pcs, verdict, cscore, extra))
    if len(cands) < 3:
        far = lambda x: (lambda lo, hi_: max(lo - d0, d0 - hi_))(*K.temps([kp[i["id"]] for i in x[0]]))   # °C away from what it's good for
        near = min(map(far, left), default=0)
        for x in left:
            if not clo.only or far(x) <= near + 1:   # (around one piece: what comes nearest to the day)
                add(*x, off_=1)

    # outfits made after a look they can wear today: these bring in shirts under sweaters and other ideas the draw never tries
    tops = known(r.get("tops") or [i for i in clo.mine if i["laundry"] == "clean" and i["category"] == "top" and i["kind"] in K.TYPES and i["kind"] not in BASES])
    outer = known(r.get("outer") or (clo.jackets((2, 4))[0] if rain else [i for i in clo.mine if i["laundry"] == "clean" and i["category"] == "outer"]))
    pool = [kp[i["id"]] for i in {i["id"]: i for i in tees + tops + bottoms + outer + shoes}.values()]
    for x in data["looks"] if tees else []:
        if x["scene"] != "outfit" or x["dressy"] > 3 or any(K.tied(q) for q in x["pieces"]):
            continue  # (a sweater over the shoulders is the whole idea of such a look, and a pick can't show it)
        m = K.match(x, pool, rnd, tab)
        if not m["whole"] or m["score"] < .62:
            continue
        slot = {x["pieces"][y["p"]]["slot"]: clo.by[y["id"]] for y in m["yours"] if x["pieces"][y["p"]]["slot"] != "extra"}
        lays, b, sh = [slot[k] for k in ("inner", "mid", "outer") if k in slot], slot.get("bottom"), slot.get("shoes")
        o = next((i for i in lays if i["category"] == "outer"), None)
        lays = [i for i in lays if i is not o]
        if not lays or not b or sum(i["kind"] in BASES for i in lays) > 1:
            continue  # (two tees: in the picture one of them is a knit or has long sleeves)
        if (rain or wind and hi < 72) and not o or rain and hi >= 62 and len(lays) > 1:
            continue  # (a rain jacket over it would be another outfit than the one in the picture)
        over = bool(o) + len(lays) - 1
        warm = max(i["warmth"] for i in lays)
        if over and (hi >= 80 or b["kind"] == "shorts") or hi >= 72 and (warm > 2 or o and (d["low_f"] > 50 or o["warmth"] > 3)) or hi >= 62 and (over > 1 or warm > 3 or not rain and o and o["warmth"] > 3):
            continue  # nothing over the tee at 80, no sweater or flannel at 72; at 62 one thing over it, not the thick sweater, and no parka when it's dry
        if not sh and shoes:
            sh = max(shoes, key=lambda i: K.style_score([{"slot": "bottom", **kp[b["id"]]}, {"slot": "shoes", **kp[i["id"]]}], data["stats"]) + 0.5 * rnd.random())
        pcs = [i for i in (*lays, o, b, sh) if i]
        why, verdict, cscore = clo.fits(pcs, look=True)
        if not why and verdict == "ok":
            add(pcs, verdict, cscore, look=(x["id"], round(m["score"], 2)))
    return p | {"cands": sorted(cands.values(), key=lambda c: c["vis"])}


def draw_set(p: dict, s: dict, shown: list, have: list, salt, n: int = 3) -> list:
    """n picks out of today's pool to go with `have`, like nothing in `shown`. The first of a set follows one of the stylists' looks when there is one for the
    day; the others are up to chance, what they wear and keep, and pieces not seen yet today. The last is a combination they never wore, when there is one."""
    clo, cands, size = p["clo"], p["cands"], len(have) + n
    rnd = random.Random(f"{clo.day}-{salt}")
    chance = [rnd.random() for _ in cands]
    vis = lambda x: tuple(sorted(i for i in x["item_ids"] if i in clo.by and _visible(clo.by[i])))
    as_seen = lambda x: parts([clo.by[i] for i in x["item_ids"] if i in clo.by])
    seen, pics, often = {vis(x) for x in shown}, {x["look"]["id"] for x in shown if x.get("look")}, {}
    for v, x in {vis(x): x for x in shown}.items():
        x = as_seen(x)
        for i in (*v, (x["b"], x["lay"])):   # every piece, and these pants with that layer: together they're what one sees first (and the name of the pick)
            often[i] = often.get(i, 0) + 1
    bold_ok = rnd.random() < 0.5  # about every other day the last pick may try a bolder color mix
    news = bool(s["taste"]["wear_days"])
    in_set = [as_seen(x) | {"look": x.get("look"), "novel": False} for x in have]
    out = []
    mine = looks()["own"] if any(c["look"] for c in cands) else ()
    near = lambda c: 0.9 * max(0.0, c["look"][1] - 0.5) / 0.4 + 0.35 * (c["look"][1] >= .72) + 0.3 * (c["look"][0] in mine and c["look"][1] >= .62) if c["look"] else 0.0   # (a look they added themselves counts for more)
    follows = lambda c: bool(c["look"]) and c["look"][1] >= .62

    def best(lead: bool, last: bool):
        worn = [i for x in in_set for i in x["vis"]]

        def against(c):   # the worst thing that speaks against an outfit here: it only comes when all others have something worse
            return max(6 * (c["vis"] in seen), 5 * (c["bold"] and not (bold_ok and last)), 4 * any(c["b"] == x["b"] for x in in_set), 4 * (c["shorts"] and sum(x["shorts"] for x in in_set) >= size - 1),
                       3 * any(c["lay"] == x["lay"] for x in in_set), 2 * (follows(c) and c["look"][0] in pics), news and last and not c["novel"] and not any(x["novel"] for x in in_set))
        rate = [(-against(c), chance[k] + c["worth"] + (1.0 if lead else 0.24) * near(c) - 0.2 * sum(i in worn for i in c["vis"]) - 0.07 * sum(min(3, often.get(i, 0)) for i in c["vis"])
                 - 0.4 * min(3, often.get((c["b"], c["lay"]), 0)), k)
                for k, c in enumerate(cands) if (follows(c) or not lead) and all(c["vis"] != x["vis"] for x in in_set)]
        top = max(rate, default=None)
        return cands[top[2]] if top and (top[0] >= -2 or not lead) else None
    while len(out) < n:
        last = len(in_set) == size - 1
        c = (best(True, last) if not any(x["look"] for x in in_set) and not out else None) or best(False, last)
        if not c:
            break
        new = news and last and c["novel"] and not c["bold"]
        if follows(c):
            pics.add(c["look"][0])
        in_set.append(c)
        out.append(finish(p, c, rnd, NEWS if new else TRY_ON if c["bold"] else "", {x["name"] for x in shown + have + out}))
    return out


def bare_legs(pcs: list) -> bool:
    """Shoes or clothes that nobody wears these socks with."""
    return any(i["category"] == "shoes" and i["kind"] in ("heels", "flats", "sandals") or i["category"] == "dress" and i["kind"] == "dress" or i["kind"] == "skirt" for i in pcs)


def finish(p: dict, c: dict, rnd, lead: str = "", taken=()) -> dict:
    """A drawn outfit as the page shows it: a name (taken: the ones that were shown today), socks, what to know about it today."""
    clo, pcs, verdict = p["clo"], c["pcs"], color_check(c["pcs"])[0]
    top, b = clo.by[c["lay"]], clo.by[c["b"]]
    name = cap(f"{label(top)} + {label(b)}" if top is not b else label(b))
    if name in taken and pcs[0]["id"] != c["lay"] and pcs[0]["category"] == "top":   # the same jacket and pants again (there's one rain parka): the tee is what's new
        name = cap(re.sub(r"(?i)(cotton |oversized |graphic )*t-shirt", "tee", label(pcs[0])) + f" under the {noun(top)} + {label(b)}")
    socks = [x for x in p["socks"] if _col(x) != _col(b)] if not bare_legs(pcs) else []
    socks = [x for x in socks if color_check([*pcs, x])[0] == verdict] or [x for x in socks if _fam(x)[0] in ("dark", "navy", "gray")]
    out = {"name": name, "item_ids": [x["id"] for x in pcs] + ([rnd.choice(socks)["id"]] if socks else []),
           "note": lead + day_note(clo.d, pcs, spare_jacket(clo, pcs))}
    if c["bold"]:
        out["bold"] = True
    if c["look"] and c["look"][1] >= .62:
        out["look"] = look_for(out["item_ids"], clo.by, looks()["by"][c["look"][0]], c["look"][1], is_rain(clo.d) or is_wind(clo.d))
    return out


def title_of(pcs: list) -> str:
    """"Cream cable knit over blue oxford, gray trousers": an outfit in a line, in the words of the tiles, for one nobody has named."""
    tops, by = [i for i in pcs if i["category"] == "top"], lambda cat: next((K.said(i) for i in pcs if i["category"] == cat), "")
    over, one = [K.said(i) for i in (tops if by("dress") else tops[1:])] or [by("outer")] * bool(by("outer")), by("dress") or (K.said(tops[0]) if tops else "")
    top = f"{over[-1]} over {one}" if over and one else one or by("outer")
    line = ", ".join(x for x in (top, by("bottom")) if x) or by("shoes") or "Outfit"
    return line[:1].upper() + line[1:]


def tell(clo: Closet, ids: list, look: tuple | None = None, lead: str = "") -> dict:
    """An outfit put together by hand, as finish() tells about a drawn one. look: (id, how near)"""
    pcs = [clo.by[i] for i in ids if i in clo.by and _visible(clo.by[i])]
    x = parts(pcs)
    out = {"name": " + ".join(label(clo.by[i]) for i in dict.fromkeys((x["lay"], x["b"])) if i), "item_ids": ids, "note": lead + day_note(clo.d, pcs, spare_jacket(clo, pcs))}
    out["name"] = out["name"][:1].upper() + out["name"][1:]
    if color_check(pcs)[0] == "bold":
        out["bold"] = True
    if look and look[1] >= .62:
        out["look"] = look_for(ids, clo.by, looks()["by"][look[0]], look[1], is_rain(clo.d) or is_wind(clo.d))
    return out


def first_day(w: dict, s: dict) -> dict:
    return day_for(w, week_of(w)[0]["date"], s) if week_of(w) else NO_FORECAST


def picks(w: dict, s: dict, shuffle: int = 0, n: int = 3) -> list:
    """Set number `shuffle` of a day of which nothing was shown yet: the sets before it are drawn too, so that nothing comes twice."""
    if not w.get("days"):
        return []
    clo = Closet(first_day(w, s), s)
    return drawn(todays_pool(clo, roles(clo), s), s, shuffle, n)


def drawn(p: dict, s: dict, shuffle: int, n: int = 3) -> list:
    shown, out = [], []
    for k in range(shuffle + 1):
        out = draw_set(p, s, shown, [], k, n)
        shown += out
    return out


def candidates(w: dict, s: dict, kept: list = ()) -> list:
    """Eight sets: the safe pool the morning job lets Claude choose from. kept: evening_picks(), what they saw for this day the evening before; it comes first, in its
    order, marked "shown", as long as it still suits the forecast. What they changed themselves always, also from a later set."""
    clo = Closet(first_day(w, s), s)
    p, out = todays_pool(clo, roles(clo), s), []
    pool, pieces_of = {c["vis"] for c in p["cands"]}, lambda x: [clo.by[i] for i in x["item_ids"] if i in clo.by]
    there_ = lambda x: len(pieces_of(x)) == len(x["item_ids"]) and all(map(at_hand, pieces_of(x))) and not clo.refuses(x["item_ids"])
    first, later = [x for x in kept if not x.get("set")], [x for x in kept if x.get("set") and there_(x)]
    for x in on_show(first, there_) + later:
        if x.get("was") or parts(pieces_of(x))["vis"] in pool or not clo.fits(pieces_of(x), look=True)[0]:   # (one they changed themselves is as they want it)
            out.append(tell(clo, x["item_ids"], (x["look"]["id"], x["look"]["near"]) if x.get("look") else None) | {"shown": True})
    before = [y for x in kept for y in chain(x)[1:]]   # (nor what those were before)
    for k in range(8):
        out += draw_set(p, s, out + before, [], k)
    once: dict = {}
    for x in out:
        once.setdefault(frozenset(x["item_ids"]), x)
    return list(once.values())


NO_FORECAST = {"high_f": 65, "low_f": 50}   # (work clothes don't need one)


def office_shoes(l: list) -> list:
    """Of these shoes the ones for a work day: what they said, else what's smart enough, else whatever isn't for sport."""
    l = [i for i in l if i["category"] == "shoes"]
    return [i for i in l if i.get("work")] or [i for i in l if (i["formality"] or 0) >= 3] or [i for i in l if i["subcategory"] not in ("sneakers", "sandals", "riding shoes")]


def work_roles(clo: Closet) -> dict:
    """What there is to dress with for a work day: what they marked for it first, then what's smart enough. Nothing marked: what comes nearest."""
    hi, rain, puddles = clo.felt["high_f"], is_rain(clo.d), bool((clo.d.get("base") or {}).get("wet"))   # (puddles: it rains at home, not where they work)
    over = lambda i: i["category"] == "top" and "base" not in _layer(i)    # (a sweater for work days goes over a shirt first of all; alone only when there's no better top)
    f, own = lambda i: i["formality"] or 0, {k: any(i["work"] and i["category"] == k and not over(i) for i in clo.mine) for k in ("top", "bottom", "shoes")}
    tops = lambda i: None if i["category"] != "top" or over(i) and not i["work"] else 2 if over(i) else 0 if i["work"] else 1 if i["kind"] in ("shirt", "blouse") and f(i) >= 3 else None if own["top"] else 2 if i["kind"] in ("polo", "turtleneck", "shirt", "blouse") else 3
    pants = lambda i: None if i["category"] != "bottom" else 0 if i["work"] else 1 if i["kind"] in ("trousers", "skirt") and f(i) >= 3 else 2 if i["kind"] in ("trousers", "chinos", "skirt") else 3 if i["kind"] == "jeans" and f(i) >= 2 \
        else 4 if i["kind"] == "jeans" and not own["bottom"] else None
    shoes = lambda i: None if i["category"] != "shoes" or i["kind"] == "riding shoes" else int(rain and not rainproof(i) or puddles and i["no_rain"]) + (0 if i["work"] else 2 if f(i) >= 3 else 4) if i["work"] or f(i) >= 3 or not own["shoes"] and i["kind"] != "sandals" else None
    (polos, a), (legs, b), (dresses, _) = clo.get("work tops", tops, "tops"), clo.get("work pants", pants, "pants or skirts"), clo.get("work dresses", lambda i: None if i["category"] != "dress" else 0 if i["work"] else 1 if f(i) >= 3 else None)
    clo.said += [x for x in (a, b) if x and not (dresses and (not polos or not legs))]
    r = {"polos": polos, "pants": legs, "dresses": dresses, "shoes": clo.need("waterproof work shoes" if rain else "work shoes", shoes, "shoes for work"),
         "knits": [i for i in clo.mine if i["laundry"] == "clean" and i["kind"] in ("sweater", "cardigan") and (i["formality"] or 0) >= 3] if hi < 72 else [], "jackets": []}
    if hi < 62 or hi < 72 and (rain or is_wind(clo.d)):
        out, missing_ = clo.jackets((2, 4) if rain else (3, 3) if hi >= 62 else (3, 4) if hi >= 52 else (4, 5) if hi >= 45 else (5, 5))
        r["jackets"] = [i for i in out if i["work"] or "denim" not in i["name"].lower()]
        clo.said += [missing_] * bool(missing_)
    blazers = [i for i in clo.mine if i["laundry"] == "clean" and i["kind"] == "blazer"]
    if not r["jackets"] and blazers and hi < 80:
        r["jackets"] = [*blazers, None]
    return r


def work_set(clo: Closet, r: dict, s: dict, shown: list, have: list, salt, n: int = 3) -> list:
    """Work days: a top they wear for work (else a dress shirt or a blouse) with the pants and shoes for it, or a dress, plus layers for the weather. With dinner
    plans after work: see plan_picks. r: work_roles(). Rotates the tops (least recently worn first, with some randomness) and leans on pairings they wear."""
    d, last, tst = clo.d, {i["id"]: i["wear"]["last"] or "" for i in clo.mine}, s["taste"]
    hi, polos, pants, shoes, knits, jackets = clo.felt["high_f"], r["polos"], r["pants"], r["shoes"], r["knits"], r["jackets"]
    if clo.only and clo.only not in {i["id"] for i in [*polos, *pants, *shoes, *r["dresses"], *filter(None, jackets), *knits]}:
        return []
    if not (polos and pants or r["dresses"]):
        return []
    shoes = shoes or [None]
    order = sorted({last[p["id"]] for p in [*polos, *r["dresses"]]})
    rnd = random.Random(f"work-{clo.day}-{salt}")
    vis = lambda x: tuple(sorted(i for i in x["item_ids"] if i in clo.by and _visible(clo.by[i])))
    seen, cands = {vis(x) for x in shown}, []
    share = 0 if not r["dresses"] else 1 if not (polos and pants) else len(r["dresses"]) / (len(r["dresses"]) + len(polos))
    for _ in range(300):
        po, pa, sh = (rnd.choice(polos), rnd.choice(pants), rnd.choice(shoes)) if not share or rnd.random() >= share else (*[rnd.choice(r["dresses"])] * 2, rnd.choice(shoes))
        o = rnd.choice(jackets) if jackets else None
        m = rnd.choice(knits + [None] * (hi >= 62 or bool(clo.only))) if knits and not (o and hi >= 62) else None   # (from 62 degrees one thing over the top is enough; a navy polo they ask for goes without the navy sweater)
        if m is po or not SET["tonal"] and (po is not pa and _col(po) == _col(pa) or m and _col(m) in (_col(po), _col(pa))):
            continue  # top, pants and sweater in three different colors, for who wants that
        pcs = [x for x in (po if po is not pa else None, m, o, pa, sh) if x]
        if clo.only and clo.only not in {x["id"] for x in pcs}:
            continue
        verdict, cscore = color_check(pcs)
        if verdict != "ok":
            continue  # work outfits: colors that go together, no experiments
        ids = tuple(sorted(x["id"] for x in pcs))
        if clo.refuses(ids):
            continue
        liked = sum(tst["pairs"].get(f"{ids[a]}-{ids[z]}", 0) for a in range(len(ids)) for z in range(a + 1, len(ids)))
        fresh = 1 - order.index(last[po["id"]]) / max(1, len(order) - 1)  # 1 = the polo worn longest ago
        cands.append((rnd.random() + 0.8 * fresh + 0.3 * cscore + max(-0.3, min(0.3, 0.1 * liked)) - 0.5 * sum(po["id"] in v for v in seen), ids, po, pa, pcs))
    cands.sort(key=lambda c: -c[0])
    out, worn, names = [], {i for x in have for i in x["item_ids"]}, {x["name"] for x in shown}
    worn |= {shade(clo.by[i]) for i in worn if i in clo.by and clo.by[i]["kind"] in ("polo", "shirt")}
    for new, other, pants_ in ((1, 1, 1), (1, 1, 0), (1, 0, 0), (0, 0, 0)):   # as long as there is: nothing shown before, not its twin either (there are two gray polos), other pants for each pick
        for _, ids, po, pa, pcs in cands:
            name = cap(f"{shade(po)} {noun(po)} + {label(pa)}" if po is not pa else label(pa))
            if len(out) == n or po["id"] in worn or pants_ and pa["id"] in worn or other and (name in names or shade(po) in worn) or new and ids in seen:
                continue
            worn |= {po["id"], pa["id"], shade(po)}
            out.append({"name": name, "item_ids": [x["id"] for x in pcs], "work": True,
                        "note": tucked() + day_note(d, pcs, spare_jacket(clo, pcs))})
    return out


def work_picks(w: dict, s: dict, shuffle: int = 0, n: int = 3) -> list:
    clo = Closet(first_day(w, s), s)
    return work_drawn(clo, work_roles(clo), s, shuffle, n)


def work_drawn(clo: Closet, r: dict, s: dict, shuffle: int, n: int = 3) -> list:
    shown, out = [], []
    for k in range(shuffle + 1):
        out = work_set(clo, r, s, shown, [], k, n)
        shown += out
    return out


# ---- A day with plans ("Dinner at Nico's"), often right after work: one outfit from the morning to the end of the evening. Work asks for business casual, so the
# evening decides: a dress shirt or a blouse instead of a work polo, the good sweater when it's cool, dress pants or a skirt, good shoes, belt and socks to match; or
# a dress (dressed_up). What they saved for that place (or for dinners) leads. How dressy the plans are goes from 1 to 5 (DRESS): 1 and 2 get everyday clothes of that
# level (easy_going), 3 a collar with jeans or chinos, 4 the good shoes and dress pants, 5 the most formal they have, with a blazer when there is one.
def _color(i: dict) -> str:
    """The color as people say it (some brands have names of their own for it)."""
    c = re.split(r"[(,]", i["color_name"] or "")[0].strip().lower()
    return {"off white": "off-white", "grey": "gray", "major": "olive-brown", "all black": "black", "natural": "cream", "dark smoke": "dark gray"}.get(c, c)


def _within(name: str) -> str:
    """"Dinner at Nico's" inside a sentence: "dinner at Nico's"."""
    first = name.split()[0]
    return name[0].lower() + name[1:] if first in ("Dinner", "Lunch", "Drinks", "Brunch") else name


def _short(i: dict) -> str:
    """"navy lambswool sweater", "tan leather shoes", "gray down parka": how a piece is called in a sentence."""
    name, sub = i["name"].lower(), i["subcategory"]
    if not i["color_name"]:
        return short(i).lower()   # ("White dress shirt": the name says it, or nobody does)
    has = lambda *k: next((v for w, v in k if w in name), None)
    if i["category"] == "shoes":
        what = has(("chukka", "chukkas"))
        return what or f"{_color(i)} " + (("sneakers" if sub == "sneakers" else f"{'wool' if 'wool' in (i['notes'] or '').lower() else 'leather'} shoes" if (i["formality"] or 0) >= 4 else "shoes") if sub not in ("heels", "flats", "sandals", "boots", "loafers") else sub)
    if i["category"] == "outer":
        return f"{_color(i)} " + (has(("down", "down parka"), ("rain", "rain parka"), ("blouson", "blouson")) or sub or "jacket")
    if sub == "sweater":
        return f"{_color(i)} " + (has(("cable", "cable knit sweater"), ("lambswool", "lambswool sweater"), ("cashmere", "cashmere sweater")) or "sweater")
    return f"{_color(i)} " + {"shirt": "oxford shirt" if "oxford" in name else "shirt", "polo": "work polo" if K.only_work(i) else "polo", "blouse": "blouse", "skirt": "skirt", "trousers": "dress pants" if (i["formality"] or 0) >= 3 else "pants",
                              "jeans": "jeans"}.get(sub, re.sub(r"[(].*?[)]|×[0-9]+", " ", name).strip())


def _belt_and_socks(own: list, shoes: dict, pants: dict, like: set) -> list:
    """Belt and socks for these shoes; the socks of their saved outfit when it has the same shoes."""
    fam, easy = _fam(shoes)[0], (shoes["formality"] or 0) < 4
    want = {"dark": ("dark", "navy", "gray"), "gray": ("navy", "gray", "dark")}.get(fam, ("earth", "navy"))
    if easy:   # (olive-brown suede matches no belt: go by the pants)
        want = ("dark", "gray", "navy") if _fam(pants)[0] in ("dark", "gray") else ("navy", "earth", "gray")
    brown = _fam(pants)[0] not in ("dark", "gray") if easy else fam == "earth"
    if shoes["subcategory"] in ("heels", "flats", "sandals") or pants["subcategory"] == "skirt":
        return []
    socks = [i for i in own if i["subcategory"] == "socks"]
    socks = [i for i in socks if i["id"] in like] + [i for k in want for i in sorted(socks, key=lambda i: -K.color_sim(*(K.color_of(x["color_name"]) for x in (i, shoes)))) if _fam(i)[0] == k]
    return [i for i in own if i["subcategory"] == "belt" and (_fam(i)[0] == "earth") == brown][:1] + socks[:1]


def _worn_before(s: dict, day: str) -> set:
    """What they wore the day before."""
    eve = (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
    return next((set(h["item_ids"]) for h in s.get("history") or [] if h["date"] == eve), set())


def no_shirt(s: dict) -> str | None:
    """Where their dress shirts are when there's none to wear: "in the wash", "at home" (on a trip), "away", or "" when they have none. None: there is one."""
    v = [i for i in s["items"] if i["status"] == "owned" and i["subcategory"] in ("shirt", "blouse") and (i["formality"] or 0) >= 3 and not i.get("keep_out")]
    if any(at_hand(i) for i in v):
        return None
    return next((say for how, say in (("dirty", "in the wash"), ("home", "at home"), ("away", "away")) if any(i["laundry"] == how for i in v)), "")


def easy_going(p: dict, level: int) -> dict:
    """The pool of a day, cut down to very casual (1) or casual (2): the outfits nearest to that level, piece by piece, however plain the closet is. A coat doesn't count."""
    off = lambda c: [abs((i["formality"] or 2) - level) for i in c["pcs"] if i["category"] != "outer"] or [0]
    fine = [c for c in p["cands"] if not c["bold"]] or p["cands"]
    fine = [c for c in fine if level < 2 or not any(i["kind"] == "sweatpants" for i in c["pcs"])] or fine
    far = lambda c: sum(off(c)) / len(off(c)) + (max(off(c)) > 1)      # (one piece that's two levels off spoils it)
    ranked = sorted(fine, key=far)
    near = far(ranked[min(len(ranked), 12) - 1]) if ranked else 0      # enough of them for a few sets
    return p | {"cands": [c for c in fine if far(c) <= near]}


def dressed_up(clo: Closet, s: dict, level: int) -> dict:
    """The pool of a day, cut down to what's right for plans: with a dress that's dressy enough (`one`), and else the dressiest of what's there."""
    p = todays_pool(clo, roles(clo), s)
    f = lambda c: sum(i["formality"] or 2 for i in c["pcs"]) / len(c["pcs"])
    fine = [c for c in p["cands"] if not c["bold"]] or p["cands"]
    nice, top = level > 3, max(map(f, fine), default=0)
    with_one = lambda least: [c for c in fine if any(i["category"] == "dress" and (i["formality"] or 2) >= least for i in c["pcs"])]
    one = level == 5 and with_one(4) or with_one(3 if nice else 1)
    return p | {"cands": [c for c in fine if f(c) >= top - (.4 if nice else 2)], "one": sorted(one, key=lambda c: c["vis"]) if not nice else [c for c in one if f(c) >= max(map(f, one)) - .5]}


def among_friends(x: dict, by: dict) -> dict:
    """An everyday outfit for plans, while there's no dress shirt to wear, or with a dress: named and told like the everyday ones."""
    return x | explain_basic(x, by) | {"name": title_of([by[i] for i in x["item_ids"] if i in by]), "plan": True, "everyday": True, "logo": False, "jacket": ""}


def plan_picks(d0: dict, s: dict, plan: dict, onsite: bool, day: str, shuffle: int = 0, n: int = 3) -> list:
    import random
    own = [i for i in s["items"] if i["status"] == "owned" and i["laundry"] == "clean" and not i.get("keep_out")]
    by, level, place = {i["id"]: i for i in s["items"]}, max(dress_level(plan["dress"]), 3 * onsite), plan["name"]
    nice = level > 3
    no, never = [set(x) for x in s.get("no_pairs") or []], {tuple(v) for v in (s.get("taste") or {}).get("skipped_sets") or []}
    hi, lo = d0.get("high_f") or 65, d0.get("low_f") or 50
    wet = (d0.get("rain_pct") or 0) >= 50   # (dry wind doesn't hurt good shoes)
    f = lambda i: i["formality"] or 0
    sub = lambda *k: [i for i in own if i["subcategory"] in k]
    shirts, polos = [i for i in sub("shirt", "blouse") if f(i) >= 3 and (onsite or not K.only_work(i))], [i for i in sub("polo") if onsite or not K.only_work(i)]
    tops = shirts or [i for i in polos if _fam(i)[0] in ("light", "gray", "navy", "dark", "lightblue")] or polos
    pants = [i for i in sub("trousers", "skirt") if f(i) >= 3] or sub("trousers", "skirt")
    if not nice:   # (smart casual)
        pants += [i for i in sub("chinos", "corduroys") if f(i) >= (3 if onsite else 2)] + [i for i in sub("jeans") if f(i) >= 2 and not onsite and not wet]
        pants = [i for i in pants if f(i) < 4] or pants
    work = office_shoes(own)
    shoes = [i for i in own if i["category"] == "shoes" and f(i) >= 4] if nice else [i for i in work if f(i) < 4] \
        or [i for i in own if i["category"] == "shoes" and 2 <= f(i) < 4 and not onsite and i["subcategory"] not in ("sneakers", "sandals", "riding shoes")] or work
    if wet:   # leather soles don't like rain; the chukkas do, and they're good enough for a nice place
        shoes = [i for i in work if rainproof(i) and (f(i) >= 2 or not nice)] or shoes
    if level == 5:   # the most formal they have of each
        top_of = lambda l: [i for i in l if f(i) >= max(map(f, l))]
        tops, pants, shoes = (top_of(l) for l in (tops, pants, shoes))
    knits = [] if hi >= 72 else [i for i in sub("sweater") if f(i) >= 3] or (sub("sweater") if hi < 55 else [])   # the thick one only when it's cold
    outs = [i for i in own if i["category"] == "outer" and "denim" not in i["name"].lower()] if hi < 62 or wet or lo < 50 and not knits else []   # one layer from 62°F
    if wet:
        outs = [i for i in outs if rainproof(i)] or [i for i in outs if "down" not in i["name"].lower()] or outs
    elif hi < 45:
        outs = [i for i in outs if (i["warmth"] or 0) >= 4] or outs
    blazers = [i for i in own if K.type_of(i) == "blazer"]
    if nice and blazers and not wet and 45 <= hi < (95 if level == 5 else 80):   # (it stays on inside; in the cold a coat matters more)
        outs, knits = blazers, [] if level == 5 or hi >= 60 else knits
    if not tops and nice and not onsite:
        tops, knits = knits, []   # a good sweater over a plain tee, unless it's too hot for one
    if not tops or not pants or not (shoes or work):
        return []
    # their own outfits for this: those that name the place, then other dinners; what they kept counts more than an idea that waits
    has = lambda o, *k: any(w in f"{o['name']} {o['occasion']}".lower() for w in k)
    names = [x for x in re.findall(r"[a-z]{4,}", place.lower().replace("'s", "").replace("\u2019s", "")) if x not in ("dinner", "lunch", "drinks", "with", "after", "work", "party", "friends")]
    saved = []
    for o in s["outfits"]:
        ids = {x["item_id"] for x in o["items"] if x["item_id"] in by and _visible(by[x["item_id"]])}
        dressy = any(by[i]["category"] == "shoes" and f(by[i]) >= 4 for i in ids)
        named = bool(names) and has(o, *names)
        fit = 1.0 if named else 0.6 if has(o, "dinner", "steakhouse", "business casual", "semi-formal") and (nice or not dressy) and "travel" not in (o["occasion"] or "").lower() else 0
        if fit and ids:
            saved.append((fit * (0.7 if o.get("idea") else 1), o | {"named": named}, ids))
    tst = s.get("taste") or {"pairs": {}}
    looks_like = lambda ids: {(_col(by[i]), by[i]["subcategory"]) for i in ids if i in by and _visible(by[i])}
    lately, before = [looks_like(x) for x in tst.get("recent_sets", [])], _worn_before(s, day)
    rnd = random.Random(f"plan-{day}-{place}")   # one order for the whole day: "Show 3 others" goes on in it
    cands = {}
    for t in tops:
        for pa in pants:
            for sh in shoes or work:
                for m in knits or [None]:
                    for o in outs or [None]:
                        pcs = [x for x in (t, m, o, pa, sh) if x]
                        ids, worn = {x["id"] for x in pcs}, {x["id"] for x in (t, m, pa, sh) if x}
                        lead = max(((w * len(k & ids) / len(k | ids) + (0.4 if worn <= k else 0), out) for w, out, k in saved), key=lambda x: x[0], default=(0, None))
                        together = lambda a, b: any({a["id"], b["id"]} <= k for _, _, k in saved)
                        if _col(t) == _col(pa) or m and (_col(m) == _col(t) or _col(m) == _col(pa) and not together(m, pa)):
                            continue   # top, sweater and pants in three different colors, unless they saved it like that
                        verdict, harmony = color_check(pcs)
                        if verdict != "ok":
                            continue   # colors that go together: no experiments on a day like this
                        v = sorted(ids)
                        if tuple(v) in never or any(x <= ids for x in no):
                            continue   # they said no to it
                        liked = sum(tst["pairs"].get(f"{v[a]}-{v[z]}", 0) for a in range(len(v)) for z in range(a + 1, len(v)))
                        score = 0.5 * rnd.random() + 0.5 * harmony + 2.0 * lead[0] + max(-0.3, min(0.3, 0.1 * liked))
                        if any({(_col(t), t["subcategory"]), (_col(pa), pa["subcategory"])} <= x for x in lately):
                            score -= 0.6   # that shirt with those pants was on in the last two weeks
                        if {t["id"], pa["id"]} <= before:
                            score -= 3     # ... the day before: not two evenings in a row
                        if o:   # the lightest jacket that's warm enough
                            score -= 0.35 * abs((o["warmth"] or 3) - (4 if wet else 5 if hi < 45 else 3))
                        c = (score, t, m, o, pa, sh, lead)
                        look = (t["id"], pa["id"], _short(sh))   # two pairs of black dress shoes make the same outfit
                        if look not in cands or score > cands[look][0]:
                            cands[look] = c
    cands = list(cands.values())
    # brown leather goes with gray and navy; black pants want black shoes
    cands = [c for c in cands if not (_fam(c[4])[1] == "black" and _fam(c[5])[0] == "earth" and f(c[5]) >= 4)] or cands
    left, sets = sorted(cands, key=lambda c: -c[0]), []
    while left:   # sets of 3: first with other pants for each pick and not the same shirt three times, then whatever is left
        got = []
        for strict in (True, False):
            for c in left:
                if len(got) < n and c not in got and not (strict and (c[4] in [x[4] for x in got] or len(tops) > 1 and [x[1] for x in got] == [c[1]] * (n - 1))):
                    got.append(c)
        sets.append(got)
        left = [c for c in left if c not in got]
    real = d0.get("real") or d0   # (the words are about the day as it is)
    return [_plan_text(own, *c[1:], place, nice, onsite, wet, real.get("high_f") or 65, real.get("low_f") or 50, work, no_shirt(s)) for c in sets[shuffle % len(sets)]] if sets else []


def _plan_text(own, t, m, o, pa, sh, lead, place, nice, onsite, wet, hi, lo, work, gone, extra=None) -> dict:
    """One pick for a day with plans and how to wear it from morning to evening. Only what's true for these pieces. gone: no_shirt(); extra: belt and socks (None: the
    ones that go with it)."""
    outfit, C, S = lead[1], _color, _short
    theirs = {x["item_id"] for x in outfit["items"]} if outfit else set()
    extra = _belt_and_socks(own, sh, pa, theirs if sh["id"] in theirs else set()) if extra is None else extra
    belt, socks = next((x for x in extra if x["subcategory"] == "belt"), None), next((x for x in extra if x["subcategory"] == "socks"), None)
    first = place.split()[0].lower()
    then = f"For {first} {place[len(first):].strip()}".strip() if first in ("dinner", "lunch", "drinks", "brunch") else "In the evening"
    when = first if first in ("lunch", "brunch") else "the evening"
    whole = {x["id"] for x in (t, m, pa, sh) if x} <= theirs
    dressed = f"{'a blouse' if t['subcategory'] == 'blouse' else 'a collar'}, {'a skirt' if pa['subcategory'] == 'skirt' else 'dark jeans' if pa['subcategory'] == 'jeans' else pa['subcategory'] if pa['subcategory'] != 'trousers' else 'dress pants' if (pa['formality'] or 0) >= 3 else 'pants'} and {S(sh)}"
    if whole:
        name = f"\u201c{outfit['name']}\u201d"
        less = " without the sweater" if not m and any(x["subcategory"] == "sweater" and x["id"] in theirs for x in own) else ""
        fits = "dressy enough for this too" if nice else "good for this too"
        if outfit.get("idea"):   # (one they haven't kept isn't "your outfit" yet)
            why = f"From your new ideas: {name}{less}." + ("" if outfit["named"] else f" {cap(fits)}.")
        else:
            why = f"This is your outfit {name}{less}." if outfit["named"] else f"Your {name} outfit{less}: {fits}."
        note = re.split(r"(?<=[.!])\s", (outfit["notes"] or "").strip())[0]
        why += f" {note}" if outfit.get("idea") and outfit["named"] and 4 < len(note) <= 40 else ""
        why += f" It's right for work too: {dressed} are business casual." if onsite else ""
    else:
        why = f"{f'Business casual for work and right for {when} too' if onsite else f'Right for {when}'}: {dressed}."
    logo, bare = K.only_work(t), t["subcategory"] == "sweater"   # logo: a piece that's only for work; bare: no collar, the sweater goes over a tee
    if gone is not None and t["subcategory"] != "shirt":
        why = (f"Your dress shirts are {gone}: wash one if there's time. Until then " if gone == "in the wash" else f"Your dress shirts are {gone}, so it's " if gone else "There's no dress shirt in your closet yet, so it's ") \
            + ("a good sweater over a plain tee." if bare else "a polo." if not logo else "a work polo, with the sweater over it." if m else "a work polo.")
    elif onsite and not (wet and nice):
        why += " Nothing to change."
    wear = [("Over a plain tee" if bare else "Tucked in" if t["subcategory"] in ("polo", "blouse") else "Tucked in, collar points buttoned") + (f", {C(belt)} belt" + (" to match the shoes." if (sh["formality"] or 0) >= 4 and _fam(belt)[0] == _fam(sh)[0] else ".") if belt else ".")]
    if onsite and logo and m:
        wear.append("At work: sweater off when it's warm inside.")
    elif onsite and not logo:
        wear.append("At work: sweater off when it's warm inside, sleeves rolled twice while you're busy." if m else "At work: sleeves rolled twice while you're busy.")
    if m:
        wear.append((f"{then}: sweater back on" if onsite else "Sweater on") + ", collar out" + ("." if logo else ", cuffs just showing. Too warm in there? The shirt alone is dressed enough" + (": sleeves down and buttoned." if onsite else ".")))
    elif onsite and not logo:
        wear.append(f"{then}: sleeves down and buttoned.")
    elif not nice and hi >= 72:
        wear.append("Sleeves rolled twice if it's hot.")
    if wet:
        wear.append(f"Rain: the {S(sh)} can take it." + (" Bring the dress shoes and change before you go in." if nice and (sh["formality"] or 0) < 4 else "") if rainproof(sh) else "Rain: these shoes don't like it. Take an umbrella and mind the puddles.")
    blazer = bool(o) and K.type_of(o) == "blazer"
    layers = (["First: a plain tee", f"Then: {S(t)}"] if bare else [f"First: {S(t)}"]) + ([f"Then: {S(m)}"] if m else []) + ([f"Over it: {S(o)}. It stays on." if blazer else f"Jacket: {S(o)} for the trip there and back" + (f" ({D.deg(lo)}°{SET['temp']} early)." if lo < 50 else ".")] if o else [])
    quiet = list(dict.fromkeys(C(x) for x in (t, m, pa) if x and C(x)))   # (nobody noted a color for some)
    colors = f"{cap(', '.join(quiet[:-1]))} and {quiet[-1]} are quiet colors that go together." if len(quiet) > 1 else ""
    if socks and belt and (sh["formality"] or 0) >= 4 and _fam(belt)[0] == _fam(sh)[0]:
        colors += f" The {C(socks)} socks pick up the {C(sh)} shoes and belt." if _fam(sh)[0] == "earth" and _fam(socks)[0] == "earth" else f" {cap(C(sh))} shoes, belt and socks make one clean line." if _fam(sh)[0] == _fam(socks)[0] == "dark" else ""
    if o and _fam(o)[0] == "earth":
        colors += f" The {C(o)} jacket is the one earthy note."
    other = next((x for x in sorted(work, key=lambda x: -(x["formality"] or 0)) if x["id"] != sh["id"] and x["subcategory"] in ("boots", "sneakers")), None)
    tip = f"If the job gets messy, work in the {S(other)} and keep the {C(sh)} shoes for {when}." if onsite and nice and other and not wet else ""
    pcs = [x for x in (t, m, o, pa, *extra, sh) if x]
    shoe = f"{C(sh)} shoes" if (sh["formality"] or 0) >= 4 and sh["subcategory"] != "heels" else S(sh)
    line = cap(S(t)) + (f", {C(m)} sweater" if m else "") + (f", {S(o)}" if blazer else "") + f", {C(pa)} {'pants' if pa['subcategory'] == 'trousers' else pa['subcategory']}, {shoe}"
    say = lambda x: cap(" ".join(x.split()))   # (where a color is missing)
    return {"name": say(line), "item_ids": [x["id"] for x in pcs], "work": onsite, "plan": True, "note": "", "why": say(why), "hybrid": False, "auto": True,
            "influence": f"Work and {when.replace('the ', '')} in one" if onsite else f"For {when}", "wear": [say(x) for x in wear], "layers": [say(x) for x in layers], "colors": say(colors), "tip": say(tip),
            "jacket": say(S(o)) if o and not blazer else "", "logo": logo}


def set_plan(c, b: dict) -> None:
    """{date, name, dress: 1 to 5}: what's on that day ("Dinner at Nico's"); {date, remove: true} takes it away."""
    if not b.get("date"):
        raise ValueError("Pick a day.")
    d, name, dress = any_day(b.get("date")), " ".join(str(b.get("name") or "").split())[:80], dress_level(b.get("dress"))
    if d < dt.date.today().isoformat():
        raise ValueError("That day has passed.")
    was = c.execute("SELECT name, dress FROM day_plans WHERE date=?", (d,)).fetchone()
    if not name and not b.get("remove"):
        raise ValueError("What are the plans? A few words are enough, like \u201cDinner at Nico's\u201d.")
    if was and name and name.lower() in was["name"].lower():
        name = was["name"]
    elif was and name:   # two things on one day: the dressier one decides
        name, dress = f"{was['name']}, then {_within(name)}"[:120], max(dress, dress_level(was["dress"]))
    c.execute("DELETE FROM day_plans WHERE date=?", (d,))
    c.execute("DELETE FROM daily_picks WHERE date=? AND slot % ? >= ?", (d, WORK, PLAN))
    if not b.get("remove"):
        c.execute("INSERT INTO day_plans (date, name, dress) VALUES (?, ?, ?)", (d, name, dress))


def around_theirs(theirs: list, fresh: list, vis) -> list:
    """The three picks of a day with plans: what they changed themselves, [(its place, pick)], stays there, and fresh ones fill up, without the outfits those are or were before."""
    places, seen = [None] * 3, {vis(y) for _, x in theirs for y in chain(x)}
    for n, x in theirs:
        free = [k for k in (n, 0, 1, 2) if k < 3 and places[k] is None]
        if free:
            places[free[0]] = x
        else:   # (a fourth one)
            places.append(x)
    for y in fresh:
        if vis(y) not in seen and None in places:
            places[places.index(None)] = y
            seen.add(vis(y))
    return [x for x in places if x]


def plan_day(w: dict, s: dict, day: dt.date, shuffle: int = 0, keep: bool = True) -> dict | None:
    """Picks for a day with plans; None for any other day. The same picks the evening before and all day long: they're kept once shown (keep: not days
    ahead), until a piece of theirs isn't clean any more, another one is back from the wash (now their own outfit may be possible), the plan changes or the weather turns.
    What they changed themselves stays also then, as long as it can be worn."""
    iso = day.isoformat()
    plan = next((x for x in s.get("day_plans", []) if x["date"] == iso), None)
    if not plan:
        return None
    d = day_for(w, iso, s) or {}
    d0 = {k: v for k, v in next(x for x in week_of(w) if x["date"] == iso).items() if k != "hours"} if d else None
    onsite, no, never = iso in s.get("onsite_days", []), [set(x) for x in s.get("no_pairs") or []], {tuple(v) for v in s["taste"]["skipped_sets"]}
    hi, lo = d.get("high_f") or 65, d.get("low_f") or 50
    ok = {i["id"] for i in s["items"] if at_hand(i) and not i["keep_out"]}
    shirts = sorted(i["id"] for i in s["items"] if i["id"] in ok and i["subcategory"] in ("shirt", "blouse") and (i["formality"] or 0) >= 3)
    dresses = any(i["id"] in ok and i["category"] == "dress" for i in s["items"])
    level = max(dress_level(plan["dress"]), 3 * onsite)
    easy = level < 3   # everyday clothes, only of that level
    kind = [plan["name"], level, onsite, (d.get("rain_pct") or 0) >= 50, hi >= 72, hi >= 62, hi < 55, hi < 45, lo < 50, bool(shirts)]
    base, clo = PLAN + shelf(s, iso), Closet(d or NO_FORECAST, s, day=iso)
    slot = base + shuffle
    with db() as c:
        sets = {r["slot"]: json.loads(r["data"]) for r in c.execute("SELECT slot, data FROM daily_picks WHERE date=? AND slot >= ? AND slot < ?", (iso, base, base + PLAN))}
    kept, before, by = sets.get(slot) or {}, _worn_before(s, iso), {i["id"]: i for i in s["items"]}
    wearable = {i for i in ok if by[i]["category"] in ("outer", "shoes") or by[i]["subcategory"] in ("shirt", "blouse", "sweater", "trousers", "skirt", "jeans", "belt", "socks") or by[i]["category"] == "dress"}
    still = lambda p: set(p["item_ids"]) <= ok and (easy or p.get("was") or not {i for i in p["item_ids"] if by[i]["category"] in ("top", "bottom") and by[i]["subcategory"] != "sweater"} <= before) \
        and not any(x <= set(p["item_ids"]) for x in no) and tuple(sorted(i for i in p["item_ids"] if _visible(by[i]))) not in never
    same_plan = (kept.get("for") or [])[:3] == kind[:3]
    alike = kept.get("for") == kind if d0 else same_plan   # no forecast right now: what was kept is still the best guess
    same = alike and (not d0 or wearable <= set(kept.get("of", wearable)))
    aside, can = kept.get("aside") or [], lambda x: still(x) and clo.by.keys() >= set(x["item_ids"])   # what they changed, while a piece of it isn't there
    theirs_in = lambda v: [(n, x) for n, x in [*enumerate(v.get("picks") or []), *(v.get("aside") or [])] if (v.get("for") or [])[:3] == kind[:3] and x.get("was")]
    changed = theirs_in(kept)
    pk = kept.get("picks") if same and all(still(p) for p in kept.get("picks") or []) and not any(can(x) for _, x in aside) else None
    everyday = not shirts and not onsite and level == 3   # their everyday clothes will do too
    pool = lambda: todays_pool(clo, roles(clo), s)
    casually = lambda k: [among_friends(x, by) for x in drawn(easy_going(pool(), level), s, k)] if easy else []
    if not pk:
        vis = lambda x: frozenset(i for i in x["item_ids"] if i in by and _visible(by[i]))
        known = {vis(y) for k, v in sets.items() if k != slot for _, x in theirs_in(v) for y in chain(x)}   # (what they changed in another set, and what that was before)
        nice, day_ = level > 3, d or not SET["home"]
        up = dressed_up(clo, s, level) if day_ and not easy and (dresses or no_shirt(s) == "") else None

        def own(k):   # (who has dresses gets them in turn with the rest)
            v = [x for x in casually(k) or plan_picks(d, s, plan, onsite, iso, k) if vis(x) not in known]
            one = [among_friends(x, by) for x in drawn(up | {"cands": up["one"]}, s, k)] if up and up["one"] else []
            return [x for pair in zip_longest(one, v) for x in pair if x][:3] if one else v
        fresh = own(shuffle)
        if not fresh and up:   # (nobody has to own a dress shirt)
            fresh = [among_friends(x | {"note": BEST * nice + x["note"]}, by) for x in drawn(up, s, shuffle)]
        if not fresh and everyday and d0:   # (from the fourth set on: the first three are today's own)
            fresh = [among_friends(x, by) for x in drawn(pool(), s, 3 + shuffle)]
        told = lambda x: x if alike or x.get("everyday") or not d0 else retold(clo, s, x["item_ids"]) | {k: x[k] for k in ("was", "then") if k in x}   # (the words for the new forecast)
        theirs = [(n, told(x)) for n, x in changed if can(x)]
        pk = around_theirs(theirs, fresh, vis)
        if len(pk) < 3 and (theirs or known):   # (a change can make one the same as another of the set: the next set helps out)
            pk = around_theirs(theirs, fresh + own(shuffle + 1), vis)
        if pk and (d0 or not SET["home"]) and keep:
            with LOCK, db() as c:
                c.execute("INSERT OR REPLACE INTO daily_picks (date, slot, data) VALUES (?, ?, ?)", (iso, slot, json.dumps({"for": kind, "of": sorted(wearable), "picks": pk, "aside": [(n, x) for n, x in changed if not can(x)]})))
    title = f"{work_word()}, then {_within(plan['name'])}" if onsite else plan["name"]
    out = {"date": iso, "onsite": onsite, "plan": plan, "title": title, "picks": pk, "day": d0}
    gone, news = None if easy else no_shirt(s), turned(clo, pk, lambda: casually(shuffle) or plan_picks(d, s, plan, onsite, iso, shuffle))
    plain_ = level == 5 and not any((by[i]["formality"] or 0) > 4 or K.type_of(by[i]) == "blazer" for p in pk or [] for i in p["item_ids"] if i in by)
    if pk:
        out["plan_note"] = " ".join(filter(None, [news, f"Your dress shirts are {gone}, so these are everyday outfits." if gone and everyday else "", "Nothing clean in your closet is marked formal, so this is the dressiest there is." if plain_ else ""]))
        both = ("Each of these works for both, best first:" if len(pk) > 1 else "One outfit for both:") if onsite else ""
        text = [" ".join(x for x in (f"{D.deg(d0['low_f'])}\u2013{D.deg(d0['high_f'])}°{SET['temp']}, {d0.get('rain_pct') or 0}% rain." if d0 else "", news, both) if x)]
        text += [f"Your dress shirts are {gone}, so it's a work polo."] if pk[0]["logo"] and gone else []
        text += [f"{k}. {p['name']}" for k, p in enumerate(pk, 1)]
        jackets = list(dict.fromkeys(p["jacket"] for p in pk if p["jacket"]))
        text += [f"{jackets[0]} for the way there and back."] if len(jackets) == 1 else []
        out["push"] = {"title": title, "text": "\n".join([x for x in text if x] + ["Tap for how to wear it."])}
    else:
        need = "it needs a dress shirt or a blouse with pants or a skirt, or a dress." if level > 3 else "it needs a top with pants or a skirt, or a dress."
        out["plan_note"] = f"No outfit for this in your suitcase: {'your dress shirts are at home.' if gone == 'at home' else need}" if s.get("packed") and gone != "in the wash" else \
            "No clean outfit for this day: " + (f"your dress shirts are {gone}." + " Wash one if there's time." * (gone == "in the wash") if gone else f"{need} See what's in the wash.")
    return out


def explain_basic(p: dict, items: dict) -> dict:
    """Short automatic write-up for picks Claude did not write (later shuffles, or before the morning job). Only what's true for these pieces."""
    pcs = [items[i] for i in p["item_ids"] if i in items]
    tops, jacket, bottom, one = ([x for x in pcs if x["category"] == k] for k in ("top", "outer", "bottom", "dress"))
    tops = one + tops   # (from the skin out)
    look = p.get("look")
    worn = {i: how for i, how in look["worn"]} if look else {}
    layers = []
    for n, x in enumerate(tops):
        loose = n and x is tops[-1] and K.type_of(x) in ("overshirt", "shirt") and not re.search(r"tucked in|buttoned|open", worn.get(x["id"], ""))
        bare = not n and K.type_of(x) in ("sweater", "cardigan", "sweatshirt", "hoodie")
        layers.append(f"{'Layer' if n else 'Base'}: {label(x)}" + (", worn open like a light jacket" if loose else ", with any tee under it (it doesn't show)" if bare else ""))
    layers += [f"Outer: {label(x)}; take it off indoors" for x in jacket]
    cols = list(dict.fromkeys(shade(x) for x in tops + jacket + bottom if shade(x)))
    over, rest = [_col(x) for x in tops[1:] + jacket], [_col(x) for x in tops[:1] + bottom]
    return {"influence": "Uniqlo stylists" if look else "", "hybrid": False, "auto": True, "why": p.get("note", ""), "layers": layers,
            "wear": [f"{cap(label(x))}: {worn[x['id']]}" for x in pcs if worn.get(x["id"])],
            "colors": "Colors, top to bottom: " + ", ".join(cols) + "." + (f" The layer{'s are' if len(over) > 1 else ' is'} a different color from the {noun(tops[0])} and the {'pants' if noun(bottom[0]) != 'shorts' else 'shorts'}."
                                                                          if over and tops and bottom and not set(over) & set(rest) and not look else ""),
            "tip": f"The idea of the look in the picture: {look['trick'][:1].lower()}{look['trick'][1:]}" if look else ""}


def packing_context() -> dict:
    """What the travel planner's packing guide needs: owned clothes (clean or not) and the fit/style rules."""
    s = state()
    own = [i for i in s["items"] if i["status"] == "owned"]
    lines = []
    for cat in [c for c in CATEGORIES if c != "keepsake"]:
        for i in [x for x in own if x["category"] == cat]:
            bits = [f"{i['brand']} {i['name']}".strip(), i["color_name"], i["fit"], f"size {i['size']}" if i["size"] else "",
                    f"layer {i['layer_role']}" if i["layer_role"] else "", f"warmth {int(i['warmth'])}/5" if i["warmth"] else "",
                    f"formality {int(i['formality'])}/5" if i["formality"] else ""]
            care = ("; care: " + i["care_notes"][:160]) if i["care_notes"] else ""
            lines.append(f"[{cat}] #{i['id']} " + ", ".join(b for b in bits if b) + (f" ({i['notes'][:120]})" if i["notes"] else "") + care)
    dry = [f"#{i['id']} {i['name']}" for i in own if i["no_rain"]]
    only = [f"#{i['id']} {i['name']}" for i in own if K.only_work(i)]
    rules = " ".join(filter(None, [
        "These are only the logged pieces. Basics (underwear, socks, belts, sleepwear) may be missing here: list them with quantities, never as things to buy.",
        {"warm": "Runs warm: one layer less than usual, drop the mid layer first.", "cold": "Runs cold: one layer more than usual."}.get(SET["runs"], ""),
        "" if SET["tonal"] else "The layer in a different color from the top and the pants.", "" if SET["fitted_wide"] else "Fitted tops only under an open layer, or with the straighter pants.",
        f"Not near the face: {', '.join(SET['avoid_near_face'])}." if SET["avoid_near_face"] else "", f"Not in the rain: {', '.join(dry)}." if dry else "", f"Only for work days: {', '.join(only)}." if only else "",
        f"For work days: {SET['work']['rule'].rstrip('.')}." if SET["work"]["on"] and SET["work"]["rule"] else "", f"Their own style rules: {SET['rules']}" if SET["rules"] else ""]))
    named = {x["id"]: f"{x['name']} {x['color_name']}".strip() for x in own}
    outfits = [f"{o['name']} ({o['occasion']}): " + ", ".join(named[x["item_id"]] for x in o["items"])
               for o in s["outfits"] if not o["idea"] and all(x["item_id"] in named for x in o["items"])]   # (not one with a piece that's gone)
    short_ = {i["id"]: i["short"] for i in s["items"]}
    with db() as c:
        r = c.execute("SELECT name, until, ids FROM unworn ORDER BY until DESC LIMIT 1").fetchone()
    left = [f"#{i} {short_[i]}" for i in json.loads(r["ids"]) if i in named] if r else []
    return {"owned": lines, "rules": rules, "saved_outfits": outfits, "sizes": s["size_profile"], "short": {i["id"]: i["short"] for i in own},
            "not_together": [f"#{a} {short_[a]} with #{b} {short_[b]}" for a, b in s["no_pairs"] if a in named and b in named],
            "unworn": f"From the trip to {r['name']} (until {r['until']}) these came home unworn: {', '.join(left)}." if left else "",
            "learned": [" ".join(w for w in (x["brand"], x["cut"], x["type"] * (x["cut"] != "shorts")) if w) + f": {x['size']} ({x['n']} piece{'s' * (x['n'] != 1)})" for x in s["sizes_learned"]]}


def wish_for_check(c) -> list:
    """The wishes whose price is watched, what they want first comes first. One without a size gets theirs for its cut (pants: the runner goes by what they wrote down, 30 as well as S)."""
    out, profile, own, at = [], dict(c.execute("SELECT key, value FROM size_profile").fetchall()), None, places(the_line(c))
    for r in sorted(c.execute("SELECT * FROM items WHERE status='wishlist' AND watch=1").fetchall(), key=lambda r: at[r["id"]]["priority"]):
        size = r["size"]
        if not size and r["category"] in ("top", "outer", "shoes"):
            own = own if own is not None else K.sizes([dict(i) for i in c.execute("SELECT * FROM items WHERE status='owned'")], dt.date.today().isoformat())
            size = K.size_for(dict(r), profile, own)
        out.append({k: r[k] for k in ("id", "brand", "name", "color_name", "url", "retailer", "product_id", "target_price", "wish_status", "category")}
                   | {"size": size, "notes": r["notes"][:300], "last": json.loads(r["stock_json"] or "{}").get("price_usd")})
    return out


def missing(stock: dict) -> bool:
    """Their color or size wasn't there at the last check: waiting for it to come back."""
    return stock.get("color_ok") is False or stock.get("in_stock_my_size") is False


def queue_prices(c, waiting: bool = False) -> None:
    """waiting: only the Uniqlo pieces whose color or size is missing (their product search answers without the browser)."""
    dead_jobs(c)
    if c.execute("SELECT 1 FROM jobs WHERE kind='prices' AND status IN ('queued','running')").fetchone():
        raise ValueError("A price check is already waiting or running.")
    items = wish_for_check(c)
    if waiting:
        out = {r["id"] for r in c.execute("SELECT id, stock_json FROM items WHERE status='wishlist' AND watch=1") if missing(json.loads(r["stock_json"] or "{}"))}
        items = [x for x in items if x["id"] in out and "uniqlo" in f"{x['brand']} {x['retailer']}".lower()]
    if not items:
        raise ValueError("Nothing on your wishlist has its price watched.")
    c.execute("INSERT INTO jobs (kind, params) VALUES ('prices', ?)", (json.dumps({"scope": "waiting" if waiting else "all", "items": items, "sizes": dict(c.execute("SELECT key, value FROM size_profile").fetchall())}),))


def queue_find(c, b: dict, ctx: dict) -> None:
    """ctx: packing_context(), what they own and like."""
    dead_jobs(c)
    q, most, notes = text(b.get("query"), 300, "What you're looking for"), num(b.get("max_price"), 0, MOST_MONEY, LABELS["max_price"]), text(b.get("notes"), 500, "Notes")
    if len(q) < 3:
        raise ValueError("Say what you're looking for.")
    same = lambda x: (" ".join(x["query"].lower().split()), x["max_price"], x["notes"].lower())
    wait = [json.loads(r[0]) for r in c.execute("SELECT params FROM jobs WHERE kind='find' AND status IN ('queued','running')")]
    if same({"query": q, "max_price": most, "notes": notes}) in map(same, wait):
        raise ValueError("That search is already waiting or running.")
    if len(wait) >= 3:
        raise ValueError("Three searches are already waiting. Try again when one is done.")
    wished = {r["id"]: f"{r['brand']} {r['name']} {r['color_name']}".strip() for r in c.execute("SELECT id, brand, name, color_name FROM items WHERE status='wishlist'")}
    c.execute("INSERT INTO jobs (kind, params) VALUES ('find', ?)", (json.dumps({"query": q, "max_price": most, "notes": notes, "owned": ctx["owned"], "rules": ctx["rules"], "sizes": ctx["sizes"], "learned": ctx["learned"],
        "wishlist": [wished[r["id"]] for r in the_line(c) if r["here"]]}),))


# ---------------- their measurements and the size charts of shops. fit.py reads and compares; here they're kept. What it says has their numbers in it, so it's only for GET /api/fit and its neighbors
CHART_WHO, CHART_TYPES = ("men", "women", "unisex"), ("tops", "jackets", "pants", "dresses", "shoes", "all")
CHART_KEYS = {"chest", "waist", "hips", "thigh", "neck", "shoulders", "arm", "sleeve", "inseam", "height", "foot"} | {f"g_{k}" for k in ("chest", "waist", "hips", "thigh", "shoulders", "sleeve", "arm", "length", "inseam", "rise", "hem")}   # lengths, in cm
LEG_KEYS = {f"{g}inseam_{w}" for g in ("", "g_") for w in ("petite", "short", "long", "tall")}   # one size in several lengths
CHART_KEYS |= LEG_KEYS
SHOE_KEYS = F.SIZES_OF   # ... and sizes: us, uk, eu, and us_men, us_women where a chart has both


def one_line(v, most: int, what: str = "That") -> str:
    return " ".join(text(v, most, what).split())


def a_unit(v) -> str:
    if v not in ("in", "cm"):
        raise ValueError("Lengths are in inches (in) or centimeters (cm).")
    return v


def fit_unit(c) -> str:
    """What they measure in: what they chose, else what's usual where they live."""
    iso = (SET["home"] or {}).get("country_iso")
    return pref(c, "unit") or ("in" if (iso in ("US", "LR", "MM") if iso else SET["temp"] == "F") else "cm")


def set_fit(c, b: dict) -> None:
    """PUT /api/fit. One measurement that can't be right, and nothing of it is saved (see change())."""
    today, body = there(c)["day"], b.get("body") if "body" in b else {}
    if not isinstance(body, dict):
        raise ValueError("That can't be saved like this.")
    if not body and "unit" not in b:
        raise ValueError("Nothing to change.")
    unit = a_unit(b["unit"]) if "unit" in b else fit_unit(c)
    if "unit" in b:
        set_pref(c, "unit", unit)
    names = {m["key"]: m["name"] for m in F.MEASURES}
    for k, v in body.items():
        if k not in names:
            raise ValueError(f"There's no measurement \u201c{k[:40]}\u201d.")
        if v is None:
            c.execute("DELETE FROM body WHERE key=?", (k,))
            continue
        if not isinstance(v, dict):
            raise ValueError(f"{names[k]} can't be saved like this.")
        cm, at, how = F.length(text(v.get("value"), 60, names[k]), a_unit(v["unit"]) if v.get("unit") else unit, k), any_day(v.get("at") or today), v.get("how") or "tape"
        if at > today:
            raise ValueError(f"{names[k]}: that day hasn't come yet.")
        if how not in ("tape", "scan", "said"):
            raise ValueError("How it was measured is one of: tape, scan, said.")
        c.execute("INSERT INTO body (key, cm, at, how) VALUES (?, ?, ?, ?) ON CONFLICT (key) DO UPDATE SET cm=excluded.cm, at=excluded.at, how=excluded.how", (k, cm, at, how))


def given_rows(v) -> list:
    """The rows of a chart that were sent as rows, not as text: every one checked."""
    out, odd = [], ValueError("The rows of the chart can't be read. Paste it as text.")
    for r in v if isinstance(v, list) and 0 < len(v) <= 80 else [None]:
        if not isinstance(r, dict) or not (size := one_line(r.get("size"), 40, "A size")):
            raise odd
        new = {"size": size} | ({"also": a} if (a := one_line(r.get("also"), 60, "A size")) else {})
        for k, x in r.items():
            if k in ("size", "also") or x is None:
                continue
            k = "waist" if k == "low_waist" else k   # (a chart has one waist; for pants it's where they sit)
            if k not in CHART_KEYS and k not in SHOE_KEYS or not isinstance(x, list) or len(x) != 2 or not all(n is None or type(n) in (int, float) and 0 < n <= 300 for n in x) or None not in x and x[0] > x[1] or k in SHOE_KEYS and None in x:
                raise odd
            if x != [None, None]:
                new[k] = [n and round(n, 2) for n in x]
        out.append(new)
    if not any(k in CHART_KEYS for r in out for k in r):
        raise ValueError("There's no measure in that chart.")
    return out


def read_as(t: str, unit: str, type_: str, kind: str = "", who: str = "") -> dict:
    """F.read_chart(), and when somebody said whether the body or the clothes were measured, that counts."""
    r = F.read_chart(t, unit, type_, who)
    if kind and r["rows"] and r["kind"] != kind and type_ != "shoes":
        again = F.read_chart(f"{'Garment' if kind == 'garment' else 'Body'} measurements\n" + re.sub(r"(?im)^\s*(?:body|garment) measurements\s*$", "", t), unit, type_, who)
        r = again if again["rows"] and again["kind"] == kind else r
    return r


def chart_for(b: dict, was: dict | None = None) -> dict:
    """Which clothes a chart is for, and its link: {brand, who, type, name, url}; when it changes one (was), only what's sent."""
    v, asks = {}, lambda k: k in b or not was
    if asks("brand"):
        v["brand"] = one_line(b.get("brand"), 80, "The brand")
        if not F.brand_key(v["brand"]):
            raise ValueError("Say which brand it is.")
    for k, what, say in (("who", CHART_WHO, "Whose sizes are they? One of: men, women, unisex."), ("type", CHART_TYPES, "What is it for? One of: " + ", ".join(CHART_TYPES) + ".")):
        if asks(k):
            if b.get(k) not in what:
                raise ValueError(say)
            v[k] = b[k]
    if asks("name"):
        v["name"] = one_line(b.get("name"), 120, "The product")
    if asks("url"):
        v["url"] = text(b.get("url"), 1500, "The link")
        if v["url"] and not re.fullmatch(r"https://\S+", v["url"]):
            raise ValueError("A link starts with https://")
    return v


def a_chart(b: dict, was: dict | None = None) -> dict:
    """The columns of size_charts for what was sent; was: the chart it changes, which keeps what isn't sent. (Reading a long text takes a moment: not while the database is locked.)"""
    v = chart_for(b, was)
    unit, kind, type_ = a_unit(b["unit"]) if b.get("unit") else "", b.get("kind") or "", v.get("type") or (was or {}).get("type", "")
    if kind not in ("", "body", "garment"):
        raise ValueError("What was measured is one of: body, garment.")
    if b.get("rows") is not None:
        rows = given_rows(b["rows"])
        if type_ == "shoes" and not any("foot" in r for r in rows):
            raise ValueError(F.NO_FOOT)
        return v | {"rows": json.dumps(rows), "kind": kind or ("garment" if any(k.startswith("g_") for r in rows for k in r) else "body"), "unit": unit or (was or {}).get("unit") or "cm"}
    t = text(b.get("text"), 200_000, "The chart")
    if not t and was and "text" not in b:
        if unit or kind:
            raise ValueError("Send the chart itself along with that.")
        if type_ == was["type"]:
            if not v:
                raise ValueError("Nothing to change.")
            return v
        t, kind = F.as_text(was), was["kind"]   # (for other clothes it can mean something else)
    r = read_as(t, unit, type_, kind, v.get("who") or (was or {}).get("who", ""))
    if not r["rows"]:
        raise ValueError(r["problems"][0])
    return v | {"rows": json.dumps(r["rows"]), "kind": r["kind"], "unit": r["unit"] if r["unit"] in ("in", "cm") else "cm"}


def size_charts(c) -> list:
    return [dict(r) | {"rows": json.loads(r["rows"])} for r in c.execute("SELECT * FROM size_charts WHERE NOT removed ORDER BY brand COLLATE NOCASE, type, name, id")]


def chart_key(x: dict) -> tuple:
    """What a chart is for. There's one for each."""
    return F.brand_key(x["brand"]), x["who"], x["type"], " ".join((x.get("name") or "").lower().split())


def step_back(c, cid: int) -> None:
    """The others for the same clothes are off the list now; {removed: false} brings one back, in the place of this one."""
    x = dict(c.execute("SELECT * FROM size_charts WHERE id=?", (cid,)).fetchone())
    c.executemany("UPDATE size_charts SET removed=1 WHERE id=?", [(r["id"],) for r in c.execute("SELECT id, brand, who, type, name FROM size_charts WHERE NOT removed AND id != ?", (cid,)).fetchall() if chart_key(dict(r)) == chart_key(x)])


def add_chart(c, v: dict, how: str = "pasted") -> int:
    v = v | {"how": how, "at": there(c)["day"]}
    cid = c.execute(f"INSERT INTO size_charts ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", list(v.values())).lastrowid
    step_back(c, cid)
    return cid


def same_chart(v: dict) -> int | None:
    """The number of the chart that's there for these clothes."""
    with db() as c:
        return next((x["id"] for x in size_charts(c) if chart_key(x) == chart_key(v)), None)


def the_chart(c, cid: int) -> dict:
    r = c.execute("SELECT * FROM size_charts WHERE id=?", (cid,)).fetchone()
    if not r:
        raise Gone(NOT_HERE)
    return dict(r)


def change_chart(c, cid: int, v: dict, by_hand: bool) -> None:
    """v: from a_chart(), or {"removed": 0 | 1}. by_hand: its numbers were typed or pasted now."""
    the_chart(c, cid)
    v = v | ({"how": "pasted", "at": there(c)["day"], "note": ""} if by_hand else {})
    c.execute(f"UPDATE size_charts SET {', '.join([*(k + '=?' for k in v), *['created=CURRENT_TIMESTAMP'] * by_hand])} WHERE id=?", [*v.values(), cid])   # (created: when its numbers came, so that a search that began before doesn't take its place)
    if not the_chart(c, cid)["removed"]:
        step_back(c, cid)


def queue_chart(c, b: dict) -> None:
    """Claude looks for a brand's chart on its website. These five things are all it hears: nothing about their body, nor that there is something."""
    dead_jobs(c)
    if not features(c)["charts"]:
        raise ValueError("Looking for a chart needs Claude and the browser for the checks, and they aren't set up. You can paste the chart instead.")
    sizing = c.execute("SELECT value FROM size_profile WHERE key='sizing'").fetchone()
    p = chart_for({"who": sizing[0] if sizing and sizing[0] in ("men", "women") else "unisex", "type": "all"} | {k: b[k] for k in ("brand", "who", "type", "name", "url") if b.get(k)})
    wait = [json.loads(r[0]) for r in c.execute("SELECT params FROM jobs WHERE kind='chart' AND status IN ('queued','running')")]
    if chart_key(p) in map(chart_key, wait):
        raise ValueError("That chart is being looked for already.")
    if len(wait) >= 3:
        raise ValueError("Three charts are already being looked for. Try again when one is done.")
    c.execute("INSERT INTO jobs (kind, params) VALUES ('chart', ?)", (json.dumps(p),))


def found_chart(c, p: dict, res: dict, asked: str = "") -> str:
    """The answer of a job "chart" becomes a chart: "", or why it can't. p: what was asked for, asked: when. It comes from a web page, so nothing in it is taken for granted; the numbers are read like a pasted table's."""
    word = lambda x, most=60: " ".join(str(x).split())[:most] if type(x) in (str, int, float) else ""
    list_, status, note = lambda x: x if isinstance(x, list) else [], res.get("status"), word(res.get("note"), 400)
    lines = [{word(k, 80).lower(): (word(k, 80), word(x)) for k, x in r.items()} for r in list_(res.get("rows"))[:80] if isinstance(r, dict)]
    lines = [r for r in lines if r.get("size", ("", ""))[1]]
    if status not in ("ok", "partial") or not lines:
        return {"none": note or "There's no size chart on their website.", "blocked": note or "Their website didn't let the browser in."}.get(status if isinstance(status, str) else "", note or "No usable answer came back.")
    who, type_ = (res.get(k) if res.get(k) in all_ else p[k] for k, all_ in (("who", CHART_WHO), ("type", CHART_TYPES)))
    if p["who"] != "unisex" and who not in (p["who"], "unisex"):
        return f"Only their chart for {who} was found, not the one for {p['who']}."
    if type_ != p["type"] and "all" not in (type_, p["type"]) and {type_, p["type"]} != {"tops", "jackets"}:
        return f"Only their chart for {type_} was found, not the one for {p['type']}."
    type_ = "shoes" if p["type"] == "shoes" else type_
    cols = [x for x in dict.fromkeys([*(word(x, 80).lower() for x in list_(res.get("columns"))), *(k for r in lines for k in r)]) if x and x != "size" and any(r.get(x, ("", ""))[1] for r in lines)][:30]   # (in the order of the page; one with nothing in it only confuses)
    # what they typed or pasted themselves gives way only when they asked for just that chart after it
    mine = next((x for x in size_charts(c) if x["how"] == "pasted" and chart_key(x) == chart_key(p | {"who": who, "type": type_})), None)
    if mine and ((who, type_) != (p["who"], p["type"]) or mine["created"] > asked):
        return "You added this chart yourself meanwhile, so yours stays." if (who, type_) == (p["who"], p["type"]) else f"Their website has one chart {'for all their clothes' if type_ == 'all' else f'for {type_}'}{'' if who == p['who'] else ' for everybody' if who == 'unisex' else f' for {who}'}, and you added that one yourself, so yours stays."
    called = {k: name for r in lines for k, (name, _) in r.items()}
    table = [["Size", *(called.get(x, x) for x in cols)], *([r["size"][1], *(r.get(x, ("", ""))[1] for x in cols)] for r in lines)]
    r = read_as("\n".join("\t".join(x) for x in table), res["unit"] if res.get("unit") in ("in", "cm") else "", type_, res["kind"] if res.get("kind") in ("body", "garment") else "", who)
    if not r["rows"]:
        return f"What was found can't be read as a size chart. {r['problems'][0]}"
    url, brand = word(res.get("url"), 1500), word(res.get("brand"), 80)
    a, b = F.brand_key(brand), F.brand_key(p["brand"])
    note = " ".join(x for x in (f"Their page says {brand}." if a and a not in b and b not in a else "", note, *r["problems"]) if x)[:600]
    add_chart(c, {"brand": p["brand"], "who": who, "type": type_, "name": p["name"], "kind": r["kind"], "unit": r["unit"] if r["unit"] in ("in", "cm") else "cm", "rows": json.dumps(r["rows"]), "url": url if re.fullmatch(r"https://\S+", url) else p["url"], "note": note}, "found")
    return ""


def for_fit(c) -> dict:
    """What fit.py needs to know about them."""
    today = there(c)["day"]
    items = [dict(r) for r in c.execute("SELECT * FROM items WHERE status IN ('owned','wishlist','ordered')")]
    return {"today": today, "unit": fit_unit(c), "body": {r["key"]: {"cm": r["cm"], "at": r["at"], "how": r["how"]} for r in c.execute("SELECT * FROM body")}, "charts": size_charts(c),
            "profile": dict(c.execute("SELECT key, value FROM size_profile").fetchall()), "items": items, "learned": K.sizes(items, today)}


def the_fit() -> dict:
    """GET /api/fit."""
    with db() as c:
        x = for_fit(c)
        jobs = [dict(r) | json.loads(r["params"]) for r in c.execute("SELECT id, status, params, error, finished, created FROM jobs WHERE kind='chart' ORDER BY id DESC LIMIT 60")]
        stands = not c.execute("SELECT 1 FROM jobs WHERE status='running' OR finished > datetime('now', '-10 minutes')").fetchone()   # nothing was done lately: the worker is away, or it has done all its checks for today
    unit, body, today, charts = (x[k] for k in ("unit", "body", "today", "charts"))
    sizing = x["profile"].get("sizing", "")
    seen = {ch["id"]: F.for_who(ch, sizing) for ch in charts}   # (shoes with columns for men and for women: with the number that's theirs)
    about = lambda j: {"job": j["id"]} | {k: j[k] for k in ("brand", "type", "who", "name")}
    known = lambda j: any(chart_key(o) == chart_key(j) for o in jobs if o["id"] > j["id"]) or any(chart_key(o)[:3] == chart_key(j)[:3] and o["created"] >= (j["finished"] or "") for o in charts)   # (asked again, or pasted since)
    return {"unit": unit, "body": {k: v | {"text": F.say(v["cm"], unit, k), "old": F.old(k, v["at"], today)} for k, v in body.items()}, "measures": F.measures(x["profile"].get("sizing", "")),
            "charts": [seen[ch["id"]] | {"says": F.by_chart(seen[ch["id"]], body, "", today, unit) if body else None, "table": F.as_text(ch)} for ch in charts],
            "advice": {i["id"]: F.which(i, x["profile"], x["learned"], charts, body, today, unit) for i in x["items"] if i["status"] != "owned"},
            "habit": F.habit(x["learned"], [ch for ch in charts if x["profile"].get("sizing") not in ("men", "women") or ch["who"] in (x["profile"]["sizing"], "unisex")], body, today), "finding": [about(j) | ({"waits": True} if stands and j["created"] < f"{dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=10):%Y-%m-%d %H:%M:%S}" else {}) for j in reversed(jobs) if j["status"] in ("queued", "running")],
            "failed": [about(j) | {"error": j["error"]} for j in jobs if j["status"] == "error" and not known(j)][:10]}


def fit_read(b: dict) -> dict:
    """What a text says as a size chart, and what that would say for them, before it's saved."""
    type_ = b.get("type") or ""
    if type_ not in ("", *CHART_TYPES):
        raise ValueError("What is it for? One of: " + ", ".join(CHART_TYPES) + ".")
    with db() as c:
        x = for_fit(c)
    sizing = x["profile"].get("sizing", "")
    who = b["who"] if b.get("who") in CHART_WHO else sizing
    r = F.for_who(F.read_chart(text(b.get("text"), 200_000, "The chart"), a_unit(b["unit"]) if b.get("unit") else "", type_, who) | {"who": who}, sizing)
    r.pop("who")
    return r | {"says": F.by_chart(r | {"who": who}, x["body"], "", x["today"], x["unit"]) if r["rows"] and x["body"] else None}


def fit_which(b: dict) -> list:
    """The size for things that aren't in the closet: what a search found, or what's in a store."""
    l = b.get("pieces")
    if not isinstance(l, list) or len(l) > 12 or not all(isinstance(p, dict) for p in l):
        raise ValueError("Send a list of at most 12 pieces.")
    out = []
    for p in l:
        sizes = p.get("sizes") or []
        if not isinstance(sizes, list) or len(sizes) > 100:
            raise ValueError("The sizes are a list, at most 100.")
        out.append({k: one_line(p.get(k), 300, k.capitalize()) for k in ("brand", "name", "category", "subcategory", "fit")} | {"sizes": [s for s in (one_line(s, 40, "A size") for s in sizes) if s]})
    with db() as c:
        x = for_fit(c)
    return [F.which(p, x["profile"], x["learned"], x["charts"], x["body"], x["today"], x["unit"]) for p in out]


def dead_jobs(c) -> None:
    """Jobs nobody is working on any more (the server or the runner restarted in the middle)."""
    old = "status='running' AND started < datetime('now', ?)", (f"-{JOB_MINUTES} minutes",)
    if c.execute("SELECT 1 FROM jobs WHERE " + old[0], old[1]).fetchone():
        c.execute("UPDATE jobs SET status='error', error='It was interrupted (the server restarted). Try again.', finished=datetime('now') WHERE " + old[0], old[1])


def the_job(c, jid: int, *status):
    j = c.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
    if not j:
        raise Gone("That search or check isn't there any more.")
    if j["status"] not in status:
        raise ValueError("It's running right now. It's done in a few minutes." if j["status"] == "running" else "It's waiting for its turn." if j["status"] == "queued" else "That one is done already.")
    return j


def retry_job(c, jid: int, ctx: dict) -> None:
    """After an error: the same search or check again, with the closet as it is now."""
    j = the_job(c, jid, "error")
    p = json.loads(j["params"])
    if j["kind"] == "find":
        queue_find(c, p, ctx)
    elif j["kind"] == "describe":
        ask_look(c, p["look"]["id"]) if p.get("look") else queue_describe(c, [x["draft"] for x in p["photos"]])
    elif j["kind"] == "chart":
        queue_chart(c, p)
    else:
        queue_prices(c, p.get("scope") == "waiting")
    c.execute("DELETE FROM jobs WHERE id=?", (jid,))


def store_prices(c, res: dict) -> list:
    """Save each checked item's price/stock; return alert lines (target hit, price dropped since last check, or their color or size is back)."""
    alerts, today = [], dt.date.today().isoformat()
    for x in (res.get("items") or [])[:40]:
        try:
            iid = int(x["id"])
        except (TypeError, ValueError, KeyError):   # (one odd row doesn't take the others with it)
            continue
        r = c.execute("SELECT name, color_name, target_price, stock_json FROM items WHERE id=? AND status='wishlist'", (iid,)).fetchone()
        if not r:
            continue
        old = json.loads(r["stock_json"] or "{}")
        usd = lambda k: x[k] if type(x.get(k)) in (int, float) and 0 < x[k] <= MOST_MONEY else None
        said = lambda k: x.get(k) if isinstance(x.get(k), bool) else None
        price = usd("price_usd")
        url = str(x.get("url") or "")
        if price is None and old.get("price_usd") is not None:   # not found, or the shop didn't answer: the last price stays, with its day
            new = old | {"tried": today, "note": str(x.get("note") or "")[:400]} | {k: False for k in ("in_stock_my_size", "color_ok") if said(k) is False}
        else:
            new = {"checked": today, "tried": today, "price_usd": price, "regular_usd": usd("regular_usd"),
                   "on_sale": bool(x.get("on_sale")), "in_stock_my_size": said("in_stock_my_size"), "color_ok": said("color_ok"), "target": r["target_price"],
                   "stock_note": str(x.get("stock_note") or "")[:300], "url": url[:500] if url.startswith("https://") else "", "note": str(x.get("note") or "")[:400],
                   "history": (old.get("history") or [])[-11:] + ([{"date": today, "usd": price}] if price is not None else [])}
        c.execute("UPDATE items SET stock_json=?, last_stock_check=?, updated_at=datetime('now') WHERE id=?", (json.dumps(new), today, iid))
        if price is None or missing(new):
            continue   # (a price for a color or size they don't want is no news)
        if missing(old):
            alerts.append(f"{r['name'][:50]}: back in {(r['color_name'][:40].lower() if old.get('color_ok') is False else '') or 'your size'}, {money(price)}")
            continue
        tgt, last = r["target_price"], old.get("price_usd")
        if tgt and price <= tgt and not (isinstance(last, (int, float)) and last <= tgt and old.get("target") == tgt):   # (once, not at every check)
            alerts.append(f"{r['name'][:50]}: {money(price)} (your target {money(tgt)})")
        elif isinstance(last, (int, float)) and price <= last - max(5, last * 0.1):
            alerts.append(f"{r['name'][:50]}: {money(price)}, down from {money(last)}")
        elif new["on_sale"] and not old.get("on_sale"):
            alerts.append(f"{r['name'][:50]}: on sale, {money(price)}")
    return alerts


def is_public(url: str) -> bool:
    """https, and not an address in this house (a shop's page says where its pictures are, and that can be anything)."""
    u = urlsplit(url or "")
    try:
        return u.scheme == "https" and all(ipaddress.ip_address(a[4][0].split("%")[0]).is_global for a in socket.getaddrinfo(u.hostname, u.port or 443, type=socket.SOCK_STREAM))
    except (OSError, ValueError, TypeError):
        return False


class PublicOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_public(newurl):
            raise ValueError("a redirect to somewhere else")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_image(url: str) -> bytes | None:
    if not is_public(url):
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (wardrobe; private reference photo)"})
        with urllib.request.build_opener(PublicOnly).open(req, timeout=20) as r:
            data = r.read(8_000_001)
        return data if len(data) <= 8_000_000 and is_picture(data) else None
    except Exception:
        return None


def due(c, now: dt.datetime) -> str:
    """Which wishlist check it's time for, after 9 AM: "all" on Mondays (or on a later day when it didn't work), else "waiting", what isn't there in their
    color or size. At most one a day."""
    since = lambda t, more="": c.execute("SELECT 1 FROM jobs WHERE kind='prices' AND created > datetime('now', ?)" + more, (t,)).fetchone()
    all_ = """ AND params NOT LIKE '%"scope": "waiting"%' AND status """
    if now.hour < 9 or since("-20 hours") and not (now.weekday() == 0 and not since("-6 days", all_ + "!= 'x'")):
        return ""
    return "all" if not since("-6 days", all_ + "!= 'error'") and (now.weekday() == 0 or since("-6 days", all_ + "= 'error'")) else "waiting"


def schedule_loop() -> None:
    while True:
        try:
            with change() as c:
                dead_jobs(c)
                trip_over(c)
                what = due(c, dt.datetime.now()) if features(c)["prices"] else ""   # (nobody could do it)
                if what:
                    try:
                        queue_prices(c, what == "waiting")
                        print("price check queued:", what, flush=True)
                    except ValueError:   # one is waiting already, or there's nothing to check
                        pass
        except Exception as e:
            print("schedule failed:", e, flush=True)
        time.sleep(1800)


def backup_loop() -> None:
    bdir = Path(DB_PATH).parent / "backups"
    while True:
        try:
            bdir.mkdir(exist_ok=True)
            target = bdir / f"robe-{dt.date.today().isoformat()}.db"
            if not target.exists() or not target.stat().st_size:   # (an empty one: the disk was full, or the app was stopped half way)
                tmp = bdir / ".tmp-robe.db"
                tmp.unlink(missing_ok=True)
                with db() as src, sqlite3.connect(tmp, factory=Conn) as dst:
                    src.backup(dst)
                tmp.replace(target)
                old = [f for f in copies() if f != target]
                if held(target) * 2 < max(map(held, old), default=0):
                    print("the database holds far less than a copy of it: all copies stay", flush=True)
                else:
                    for f in old[13:]:
                        f.unlink()
            # photos: copy any new or changed file into backups/images (kept even if the original is replaced)
            if IMG_DIR.is_dir():
                ib = bdir / "images"
                ib.mkdir(exist_ok=True)
                for f in IMG_DIR.iterdir():
                    t = ib / f.name
                    if f.is_file() and (not t.exists() or t.stat().st_size != f.stat().st_size):
                        tmp = ib / (".tmp-" + f.name)
                        tmp.write_bytes(f.read_bytes())
                        tmp.replace(t)
        except Exception as e:
            print("backup failed:", e, flush=True)
        time.sleep(3600)


def gateway() -> str:
    """The machine this container runs on, as seen from inside: what's asked through the port published there comes from this address. "" when nobody knows."""
    try:
        for line in Path("/proc/net/route").read_text().splitlines()[1:]:
            _, to, way = line.split()[:3]
            if int(to, 16) == 0 and int(way, 16):
                return socket.inet_ntoa(bytes.fromhex(way)[::-1])
    except (OSError, ValueError):
        pass
    return ""


class H(BaseHTTPRequestHandler):
    server_version = "robe/2"
    timeout = 30   # a phone that went away in the middle doesn't keep its connection

    def log_message(self, fmt, *a):
        p = (getattr(self, "path", "") or "").split("?")[0]
        if p not in ("/healthz", "/api/runner/next", "/api/runner/todo"):
            print(f"{getattr(self, 'command', '') or 'nothing asked'} {p}", flush=True)

    def send(self, code, body, ctype="application/json", zipped: bytes | None = None, cache="no-store", more=()):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        small = "gzip" in (self.headers.get("Accept-Encoding") or "") and len(data) > 1500 and ctype.startswith(("text/", "application/json", "image/svg"))
        if small:
            data = zipped or gzip.compress(data, 5)
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("Vary", "Accept-Encoding")
        for k, v in more:
            self.send_header(k, v)
        if small:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        self.wfile.write(data)

    def sent(self, most: int, sorry: str) -> bytes:
        """What was sent, read once and before anything is locked. Too much is read and thrown away: only then does the answer arrive."""
        if self.raw is None:
            if self.headers.get("Transfer-Encoding"):   # (in pieces, without a length: no browser does that here, and it would look like nothing was sent)
                raise ValueError("That didn't arrive in one piece. Try again.")
            n = self.headers.get("Content-Length") or "0"
            n = int(n) if n.isdigit() else 0
            if n > most:
                left = min(n, 60_000_000)
                while left > 0 and (got := self.rfile.read(min(left, 1 << 20))):
                    left -= len(got)
                raise ValueError(sorry)
            self.raw = self.rfile.read(n) if n else b""
            if len(self.raw) < n:
                raise ValueError("That didn't arrive in one piece. Try again.")
        return self.raw

    def body(self) -> dict:
        try:
            b = json.loads(self.sent(500_000, "That's too much text.") or b"{}", parse_float=finite, parse_constant=finite)
        except (json.JSONDecodeError, UnicodeDecodeError, RecursionError):
            raise ValueError("That didn't arrive in one piece. Try again.") from None
        if not isinstance(b, dict):
            raise ValueError("That can't be saved like this.")
        return b

    def answer(self, fn):
        """Every request gets an answer, also when something goes wrong."""
        self.raw = None
        try:
            if not gate.lets_in(self):
                return
            try:
                return fn(self, self.path.split("?")[0]) if H.has_key(self) else H.no_key(self)
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                raise
            except Gone as e:
                return self.send(404, {"error": str(e)})
            except Later as e:
                return self.send(500, {"error": str(e)})
            except KeyError as e:
                H.trouble(self)
                return self.send(400, {"error": f"{e.args[0]} is missing."})
            except ValueError as e:
                return self.send(400, {"error": "That can't be saved like this." if isinstance(e, UnicodeError) else str(e)})
            except (TypeError, AttributeError, OverflowError, sqlite3.IntegrityError):
                H.trouble(self)
                return self.send(400, {"error": "That can't be saved like this."})
            except Exception:
                H.trouble(self)
                return self.send(500, {"error": "Something went wrong on the server. Try again."})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True   # nobody is listening any more

    def trouble(self) -> None:
        """What went wrong, for the log. Where it's about their measurements only the place in the code: an error can have a number of theirs in it."""
        if not self.path.startswith("/api/fit"):
            return traceback.print_exc()
        kind, _, tb = sys.exc_info()
        print(f"{kind.__name__} in " + " > ".join(f"{Path(x.filename).name}:{x.lineno}" for x in traceback.extract_tb(tb)[-4:]), flush=True)

    def has_key(self) -> bool:
        """Once there's a key next to the database, a change that comes straight to the port of this machine has to bring it. The real jobs have it; a test, or an
        old copy of a job that only knows the address, can't change anything here. What comes through the proxy is behind the login. With the app's own login
        (gate.py) nothing gets this far without the password or the key."""
        if not gate.by_proxy():
            return True
        f = Path(DB_PATH).parent / "runner.key"
        return not f.exists() or self.command == "GET" or bool(self.headers.get("X-Forwarded-For")) or hmac.compare_digest((self.headers.get("X-Runner-Key") or "").encode(), f.read_text().strip().encode())

    def brings_key(self) -> bool:
        """The worker comes from a container of its own, so its address says nothing: the key does. Without a key next to the database nobody has it."""
        try:
            key = (Path(DB_PATH).parent / "runner.key").read_text().strip()
        except OSError:
            return False
        return bool(key) and hmac.compare_digest((self.headers.get("X-Runner-Key") or "").encode(), key.encode())

    def only_the_page(self) -> bool:
        """For what's about their body: not the worker, and with the login in front of the app nobody who didn't come through it (as for changes, see has_key())."""
        if H.brings_key(self) or gate.by_proxy() and (Path(DB_PATH).parent / "runner.key").exists() and not self.headers.get("X-Forwarded-For"):
            self.sent(500_000, "That's too much text.")   # (who is still sending doesn't hear the answer)
            self.send(403, {"error": "Measurements are only for the app's own page."})
            return False
        return True

    def no_key(self):
        n = self.headers.get("Content-Length") or "0"
        left = min(int(n) if n.isdigit() else 0, 40_000_000)
        while left > 0 and (got := self.rfile.read(min(65_536, left))):   # (who is still sending doesn't hear the answer)
            left -= len(got)
        self.close_connection = True
        return self.send(403, {"error": "Changes that come this way need the key of the jobs."})

    def do_GET(self): H.answer(self, H.get)
    def do_PUT(self): H.answer(self, H.put)
    def do_POST(self): H.answer(self, H.post)
    def do_DELETE(self): H.answer(self, H.delete)

    def write(self, fn, say=None):
        """Runs fn(connection): all of it or nothing. Answers with the new data, as the page needs it. The same X-Once again (the first answer got lost on
        its way to the phone): it's done already. With X-Undoes: only when the change with that key was done; else that one's key is used up now.
        say: gives another answer than the new data; it gets what fn returned, None when nothing was done."""
        if (self.headers.get("Origin") or self.headers.get("Sec-Fetch-Site")) and not self.headers.get("X-Page"):   # a browser with a page from before
            raise ValueError("The app was updated. Load this page again, then do that once more.")
        key, undoes = ((self.headers.get(h) or "")[:80] for h in ("X-Once", "X-Undoes"))
        got = None
        with change() as c:
            def first(k):
                return c.execute("INSERT OR IGNORE INTO once (key) VALUES (?)", (k,)).rowcount
            if key:
                c.execute("DELETE FROM once WHERE at < datetime('now', '-180 days')")
            never = undoes and first(undoes)
            if (not key or first(key)) and not never:
                got = fn(c)
        return self.send(200, say(got)) if say else self.send_built(state)

    def send_built(self, what):
        plain, zipped = built(what)
        return self.send(200, plain, zipped=zipped)

    def runner_ok(self) -> bool:
        """What's for the worker only. With the app's own login: whoever brings the key, not a signed-in browser. Behind a proxy: from the host's loopback port, or with
        the key from another container (those come with an address of their own); never through the proxy."""
        if not gate.by_proxy():
            if not self.brings_key():
                self.send(403, {"error": "That's for the worker only."})
                return False
            return True
        way = gateway()
        if self.headers.get("X-Forwarded-For") or self.headers.get("X-Forwarded-Host") or (way and self.client_address[0] not in (way, "127.0.0.1")) and not self.brings_key():
            self.send(403, {"error": "runner endpoints are host-only"})
            return False
        return True

    def get(self, p):
        if p == "/healthz":
            with db() as c:
                c.execute("SELECT 1 FROM items LIMIT 1").fetchone()
            return self.send(200, {"ok": True})
        if p == "/api/state":
            return self.send_built(state)
        if p == "/api/looks":
            return self.send_built(looks_view)
        if p == "/api/fit":
            return self.only_the_page() and self.send(200, the_fit())
        if p == "/api/places/search":
            return self.send(200, find_place((parse_qs(urlsplit(self.path).query).get("q") or [""])[0]))
        if p == "/api/runner/profile":
            return self.runner_ok() and self.send(200, profile())
        if p == "/manifest.webmanifest":
            return self.send(200, json.dumps(manifest()).encode(), "application/manifest+json")
        if p in ("/api/today", "/api/today/swap", "/api/worth"):
            q = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
            n = lambda k: int(q[k]) if re.fullmatch(r"\d{1,9}", q.get(k, "")) else 0
            if p == "/api/worth":
                return self.send(200, in_a_store(q.get("pid", "")))
            if p == "/api/today":
                return self.send(200, today(min(n("shuffle"), 99), any_day(q["day"]) if q.get("day") else "", n("with")))
            return self.send(200, stand_ins([whole(x) for x in q.get("ids", "").split(",") if x], n("out"), q.get("day", "")))
        if p == "/api/runner/todo":
            return self.runner_ok() and self.send(200, {"todo": todo()})
        if p == "/api/picks/candidates":
            try:
                w = weather()
            except LookupError as e:
                return self.send(503, {"error": str(e)})
            day = there()["day"]
            s = closet_on(state(before=day), day)
            return self.send(200, {"weather": shown(w, day), "feel": s["feel"], "candidates": candidates(w, s, evening_picks(day))})
        if p == "/api/packing-context":
            return self.send(200, packing_context())
        m = re.fullmatch(r"/(img)/(\d+-\d+\.(?:jpg|png|webp))", p) or re.fullmatch(r"/(looks)/(\d{8}\.jpg)", p) or re.fullmatch(r"/(book)/(\d+-\d+\.jpg)", p)
        if m:
            f = {"img": IMG_DIR, "looks": LOOK_DIR, "book": BOOK_DIR}[m.group(1)] / m.group(2)
            if not f.is_file():
                return self.send(404, {"error": "not found"})
            return self.send(200, f.read_bytes(), {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}[f.suffix], cache="private, max-age=31536000, immutable")
        if p in ("/", "", "/index.html", "/share"):   # (X-App: this is the page, not a login page in its place. sw.js keeps nothing else)
            page, v = the_page()
            return self.send(200, page, "text/html; charset=utf-8", more=[("X-App", v)])
        if p == "/signin":   # an address sw.js never answers: the login gets its chance, and then the page comes
            return self.send(302, b"", "text/plain", more=[("Location", "/")])
        f = WWW / p.lstrip("/")
        try:
            f = f.resolve()
            if WWW.resolve() not in f.parents or not f.is_file():
                raise FileNotFoundError
        except (OSError, ValueError):
            return self.send(404, {"error": "not found"})
        ctype = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp",
                 ".webmanifest": "application/manifest+json"}.get(f.suffix, "application/octet-stream")
        return self.send(200, f.read_bytes(), ctype, cache="private, max-age=86400" if ctype.startswith("image/") else "no-store")   # (icons: a day)

    def put(self, p):
        if p.startswith("/api/fit") and not self.only_the_page():
            return
        b = self.body()
        if p == "/api/items/laundry":
            def wash(c):
                ids, to = pieces(c, b["ids"], 500), b.get("laundry")
                if not ids:
                    raise ValueError("Tick at least one piece.")
                if to not in ("clean", "dirty", "away"):
                    raise ValueError("Laundry is clean, dirty or away.")
                if to == "clean":
                    came_back(c, ids)
                c.executemany("UPDATE items SET laundry=?, updated_at=datetime('now') WHERE id=?", [(to, i) for i in ids])
            return self.write(wash)
        if p == "/api/onsite":  # {date, on}: an onsite work day (work polo picks that day)
            return self.write(lambda c: mark_onsite(c, any_day(b.get("date")), b["on"], b.get("site") if "site" in b else ...))
        if p == "/api/plan":
            return self.write(lambda c: set_plan(c, b))
        if p == "/api/wishes":
            return self.write(lambda c: sort_wishes(c, b))
        if p == "/api/wishes/back":
            return self.write(lambda c: wishes_back(c, b))
        if p == "/api/wear/day":
            return self.write(lambda c: log_day(c, b))
        if p == "/api/today/swap":
            return self.send(200, swap_piece(b))
        one = {"/api/sites": set_site, "/api/pairs": set_pair, "/api/wear/verdict": verdict, "/api/feel": set_feel, "/api/away": set_all_clothes, "/api/settings": set_settings, "/api/fit": set_fit}.get(p)
        if one:
            return self.write(lambda c: one(c, b))
        if p == "/api/forget":
            def saved(c):
                raise ValueError("It had arrived already, so it's saved. You can change it there.")
            return self.write(saved)
        if p == "/api/profile":
            def f(c):
                for k, v in b.items():
                    if not re.fullmatch(r"[a-z0-9_]{1,40}", k):
                        raise ValueError(f"\u201c{k}\u201d can't be a name here: small letters, digits and _ only.")
                    c.execute("INSERT INTO size_profile VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value=excluded.value", (k, text(v, 500, k.replace("_", " ").capitalize())))   # (a changed line keeps its place)
            return self.write(f)
        m = re.fullmatch(r"/api/(items|outfits|review)/(\d{1,15})", p)
        if m:
            fn, n = {"items": change_item, "review": review, "outfits": lambda c, oid, b: save_outfit(c, b, oid)}[m.group(1)], int(m.group(2))
            return self.write(lambda c: fn(c, n, b))
        m = re.fullmatch(r"/api/fit/charts/(\d{1,15})", p)
        if m:
            cid = int(m.group(1))
            if "removed" in b:
                return self.write(lambda c: change_chart(c, cid, {"removed": int(yes(b["removed"]))}, False))
            with db() as c:
                was = the_chart(c, cid)
            v = a_chart(b, was)
            return self.write(lambda c: change_chart(c, cid, v, b.get("text") is not None or b.get("rows") is not None))
        m = re.fullmatch(r"/api/book/(new|d\d{4}-\d\d-\d\d|\d{1,15})", p)
        if m:
            return self.write(lambda c: change_page(c, m.group(1), b))
        m = re.fullmatch(r"/api/looks/(\d{1,15})", p)
        if m:
            return self.write(lambda c: change_look(c, int(m.group(1)), b))
        m = re.fullmatch(r"/api/drafts/(\d{1,15})", p)
        if m:
            return self.write(lambda c: change_draft(c, int(m.group(1)), b))
        m = re.fullmatch(r"/api/(outfits|items)/(\d{1,15})/(idea|picture)", p)
        if m and m.group(1, 3) == ("outfits", "idea"):
            return self.write(lambda c: decide(c, int(m.group(2)), b.get("action")))
        if m and m.group(1, 3) == ("items", "picture"):
            return self.write(lambda c: set_picture(c, int(m.group(2)), b))
        self.send(404, {"error": NOT_HERE})

    def post(self, p):
        m = re.fullmatch(r"/api/items/(\d{1,15})/image", p)
        if m:
            data = self.sent(8_000_000, "That photo is too big, at most 8 MB.")
            if not is_picture(data):
                raise ValueError("That isn't a whole JPEG, PNG or WebP picture. The photo stays as it was.")
            return self.write(lambda c: new_photo(c, int(m.group(1)), data, (parse_qs(urlsplit(self.path).query).get("source") or [""])[0]))
        if p == "/api/drafts":
            data = self.sent(8_000_000, "That photo is too big, at most 8 MB.")
            if not is_picture(data):
                raise ValueError("That isn't a whole JPEG, PNG or WebP picture.")
            return self.write(lambda c: add_draft(c, no_place(data), (parse_qs(urlsplit(self.path).query).get("color") or [""])[0]))
        if p == "/api/book":
            data, q = self.sent(8_000_000, "That photo is too big, at most 8 MB."), {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
            if not is_picture(data) or not data.startswith(b"\xff\xd8\xff"):
                raise ValueError("That isn't a whole JPEG picture.")
            return self.write(lambda c: book_photo(c, no_place(data), q.get("day", ""), q.get("page", "")))
        if p == "/api/looks":
            data = self.sent(8_000_000, "That photo is too big, at most 8 MB.")
            if not is_picture(data) or not data.startswith(b"\xff\xd8\xff"):
                raise ValueError("That isn't a whole JPEG picture.")
            return self.write(lambda c: new_look(c, no_place(data)))
        if p == "/api/runner/file":   # raw as well: a picture from the jobs at home
            iid = (parse_qs(urlsplit(self.path).query).get("item") or [""])[0]
            return self.runner_ok() and self.send(200, {"name": keep_file(whole(iid), self.sent(4_000_000, "That picture is too big, at most 4 MB."))})
        if p.startswith("/api/fit") and not self.only_the_page():
            return
        b = self.body()
        m = re.fullmatch(r"/api/items/(\d{1,15})/image/undo", p)
        if m:
            return self.write(lambda c: undo_photo(c, int(m.group(1))))
        one = {"/api/looks/new": lambda c, b: new_look(c, None, b), "/api/items": lambda c, b: add_item(c, b, bool(self.headers.get("X-Waited"))), "/api/outfits": save_outfit, "/api/drafts/save": save_drafts, "/api/drafts/unsave": unsave_drafts, "/api/drafts/describe": ask_again, "/api/wear": log_wear, "/api/today/no": not_for_me, "/api/review": add_review, "/api/prices": lambda c, b: queue_prices(c)}.get(p)
        if one:
            return self.write(lambda c: one(c, b))
        if p in ("/api/fit/read", "/api/fit/which"):   # (questions: nothing is saved)
            return self.send(200, (fit_read if p.endswith("read") else fit_which)(b))
        if p == "/api/fit/charts":
            v = a_chart(b)
            return self.write(lambda c: add_chart(c, v), lambda cid: {"id": cid or same_chart(v)})
        if p == "/api/fit/find":
            return self.write(lambda c: queue_chart(c, b))
        if p == "/api/wishes/remove":
            return self.write(lambda c: remove_wishes(c, b))
        if p == "/api/find":
            ctx = packing_context()
            return self.write(lambda c: queue_find(c, b, ctx))
        m = re.fullmatch(r"/api/jobs/(\d{1,15})/retry", p)
        if m:
            ctx = packing_context()
            return self.write(lambda c: retry_job(c, int(m.group(1)), ctx))
        m = re.fullmatch(r"/api/finds/(\d{1,15})/(\d{1,4})/add", p)
        if m:
            return self.add_find(int(m.group(1)), int(m.group(2)), b.get("shelf"))
        if p == "/api/picks/today" and self.runner_ok():
            return self.send(200, {"stored": store_picks(b.get("sets"))})
        if p.startswith("/api/runner/"):
            return self.runner_ok() and self.runner(p, b)
        if p != "/api/picks/today":
            self.send(404, {"error": NOT_HERE})

    def add_find(self, job: int, n: int, shelf_=None):
        with db() as c:
            r = c.execute("SELECT result FROM jobs WHERE id=? AND kind='find' AND status='done'", (job,)).fetchone()
        found = (json.loads(r["result"]) if r and r["result"] else {}).get("picks") or []
        if n >= len(found):
            raise Gone("That search isn't there any more.")
        x, cut = found[n], lambda k, most=300: str(found[n].get(k) or "")[:most]
        url = cut("url", 1500) if cut("url").startswith("https://") else ""
        img = fetch_image(str(x.get("image_url") or ""))  # outside the lock: network

        def f(c):
            if url and c.execute("SELECT 1 FROM items WHERE url=? AND status='wishlist'", (url,)).fetchone():
                raise ValueError("That's already on your wishlist.")
            iid = new_piece(c, clean_item({
                "status": "wishlist", "shelf": shelf_, "brand": cut("brand"), "name": cut("name") or "Find result", "color_name": cut("color_name"), "size": cut("size_to_buy"), "url": url, "retailer": cut("store"),
                "category": x.get("category") if x.get("category") in CATEGORIES else "top", "price": x.get("price_usd") if isinstance(x.get("price_usd"), (int, float)) else None,
                "wish_status": "From a Find search, not bought", "notes": "; ".join(s for s in (cut("why", 2000), cut("closet_overlap", 2000)) if s)}))
            if img:
                new_photo(c, iid, img, cut("image_url", 500))
        return self.write(f)

    def runner(self, p, b):
        """The travel runner (there is only one) takes and returns jobs."""
        if p == "/api/runner/hello":
            with change() as c:
                hello(c, b)
            return self.send(200, {"ok": True})
        if p == "/api/runner/stops":
            with change() as c:
                set_stops(c, b)
            return self.send(200, {"ok": True})
        if p in ("/api/runner/did", "/api/runner/away"):   # (not the runner's own: they don't say it's there)
            with change() as c:
                (did if p.endswith("did") else set_away)(c, b)
                a = trip_now(c, there(c))
            return self.send(200, {"ok": True} | ({"away": a} if p.endswith("away") else {}))
        m = re.fullmatch(r"/api/runner/(next|reset|(?:done|back)/(\d{1,15}))", p)
        if not m:
            return self.send(404, {"error": NOT_HERE})
        RUNNER["seen"], what, jid, out = time.time(), m.group(1).split("/")[0], int(m.group(2) or 0), {"ok": True}
        if what == "next":
            with LOCK, db() as c:   # (asked every few seconds: only a job changes anything)
                dead_jobs(c)
                r = next((r for r in c.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY kind != 'describe', id") if b.get("lane") in (None, "photos" if r["kind"] == "describe" else "rest") and (r["kind"] != "describe" or not still_adding(json.loads(r["params"])))), None)   # (somebody waits for the photos)
                if r:
                    c.execute("UPDATE jobs SET status='running', started=datetime('now') WHERE id=?", (r["id"],))
            return self.send(200, {"job": {"id": r["id"], "kind": r["kind"], "params": json.loads(r["params"])} if r else None})
        with change() as c:
            if what == "reset":   # it just started: nothing is running
                n = c.execute("UPDATE jobs SET status='queued', started=NULL, tries=tries+1 WHERE status='running' AND tries=0").rowcount
                n += c.execute("UPDATE jobs SET status='error', error='It was interrupted twice. Try again.', finished=datetime('now') WHERE status='running'").rowcount
                out["reset"] = n
            elif what == "back":   # Claude or the network is out: the job waits for its turn again
                c.execute("UPDATE jobs SET status='queued', started=NULL WHERE id=? AND status='running'", (jid,))
            else:
                out["alerts"], res = [], b.get("result") if isinstance(b.get("result"), dict) else None
                for k in {"picks", "items"} & set(res or {}):   # (a list of things, or nothing: the page shows what's in it)
                    res[k] = [x for x in res[k] if isinstance(x, dict)] if isinstance(res[k], list) else []
                j = c.execute("SELECT kind, params, created FROM jobs WHERE id=? AND status!='done'", (jid,)).fetchone()   # (sent once more, because the first answer got lost: it's in already)
                if j and j["kind"] == "chart" and b.get("ok"):   # (one that can't be read is an error with its reason; the chart they have stays)
                    sorry = found_chart(c, json.loads(j["params"]), res or {}, j["created"])
                    b |= {"ok": not sorry, "error": sorry or b.get("error")}
                if j:
                    c.execute("UPDATE jobs SET status=?, result=?, error=?, finished=datetime('now') WHERE id=?",
                              ("done" if b.get("ok") else "error", json.dumps(res) if res else "", str(b.get("error") or "")[:2000], jid))
                if j and j["kind"] == "prices" and b.get("ok") and res:
                    out["alerts"] = store_prices(c, res)
                if j and j["kind"] == "describe" and b.get("ok") and res:
                    described(c, res)
        return self.send(200, out)

    def delete(self, p):
        m = re.fullmatch(r"/api/jobs/(\d{1,15})", p)
        if not m:
            return self.send(404, {"error": NOT_HERE})

        def f(c):
            the_job(c, int(m.group(1)), "queued", "error")
            c.execute("DELETE FROM jobs WHERE id=?", (int(m.group(1)),))
        return self.write(f)


class Server(ThreadingHTTPServer):
    request_queue_size = 128   # the closet asks for 70 photos at once: with the usual 5 in line some get no answer


if __name__ == "__main__":
    threading.stack_size(8 << 20)   # (Alpine gives a thread so little that deeply nested JSON would end the whole server)
    os.environ["APP"], os.environ["APP_NAME"] = os.environ.get("APP") or "robe", APP_NAME   # (gate.py takes them from there)
    init()
    make_key()
    gate.start(APP_NAME)
    threading.Thread(target=backup_loop, daemon=True).start()
    threading.Thread(target=schedule_loop, daemon=True).start()
    print(f"{APP_NAME} on :{PORT}, db {DB_PATH}", flush=True)
    Server(("0.0.0.0", PORT), H).serve_forever()
