#!/usr/bin/env python3
"""The helper: small things both apps need done, one after the other, without Claude and without Chrome (so none of the checks of the day).

It cuts clothes out of their photos, draws and lays them out, looks up where places are (OpenStreetMap), asks for the daily forecast of a trip (Open-Meteo),
finds photos of trips and dishes (Wikipedia, Wikimedia Commons) and makes a picture of page 1 of a ticket. The apps say what's missing (GET /api/runner/todo);
files and results are handed in with POST /api/runner/file and /did.

  python3 helper.py           forever (the worker starts it)
  python3 helper.py --once    one round: at most 30 things for each app
  python3 helper.py --all     rounds until nothing is left that can be done now (the first time: an hour or so)
  ... --dry                   looks things up and draws them, but hands nothing in: prints what it found
  ROAM_API, ROBE_API    another address of the apps, for a rehearsal on private copies

Only names of cities, countries, events, dishes, bars, sights and hotels leave the house, only to the sites in SITES, at most one question every 1.1 seconds (Wikipedia and
Commons 2.5) and 1,000 a day (helper.json counts them).
"""
from __future__ import annotations

import datetime as dt
import fcntl
import json
import pathlib
import re
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from runner import ENV, SHARED, STATE, alone, call, cut, fetch, give, installed, load, log, mine, outfit_pieces, save, why  # noqa: E402

SITES = re.compile(r"nominatim\.openstreetmap\.org|([\w-]+\.)*(wikipedia|wikimedia|wikidata)\.org|([\w-]+\.)*open-meteo\.com")
AGENT = ENV("HELPER_AGENT", "roam-robe-worker/1.0")   # how it calls itself there (these sites want a name)
COMFY = bool(ENV("COMFYUI_URL"))
PACE, WIKI_PACE, A_DAY, HOUR, BIGGEST = 1.1, 2.5, 1000, 3600, 30_000_000
MOMENT, WAITS = 120, 3          # a site that says "again in 20 seconds" gets them, when it's no more than so many, so often for one question
BOOK = SHARED / "helper.json"     # how many questions were asked today


class Later(Exception):
    """Not now, and nothing is wrong with the task. seconds: when it can be tried again."""

    def __init__(self, text: str, seconds: float):
        super().__init__(text)
        self.seconds = max(60, int(seconds))


class Never(Exception):
    """It was tried, and it won't get better."""


def till_midnight() -> float:
    now = dt.datetime.now()
    return (dt.datetime.combine(now.date() + dt.timedelta(days=1), dt.time(0, 5)) - now).total_seconds()


# ---- the way out of the house

class SameSites(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        allowed(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def allowed(url: str) -> str:
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or not SITES.fullmatch(u.hostname or ""):
        raise ValueError(f"this program doesn't ask {u.hostname}")
    return u.hostname


class Door:
    """Every question to the outside goes through here: slowly, a limited number a day. A site that asks for a moment gets it; one that has had enough gets an hour of rest."""

    def __init__(self):
        self.last, self.rest = 0.0, {}   # when the last question was asked; site -> until when it isn't asked
        self.opener = urllib.request.build_opener(SameSites)

    def get(self, url: str, waits: int = WAITS) -> bytes:
        """The answer. Later when it can't be asked now; HTTPError for a 4xx (404: there's no such page), that's for the one who asked.
        waits: how often it may still be asked again when the site wants a moment. (Without that a photo, up to 13 questions, would begin anew an hour later, and again.)"""
        site, now, today = allowed(url), time.time(), dt.date.today().isoformat()
        if self.rest.get(site, 0) > now:
            raise Later(f"{site} is resting", self.rest[site] - now)
        asked, pace = load(BOOK).get(today, 0), WIKI_PACE if "wiki" in site else PACE
        if asked >= A_DAY:
            raise Later(f"{A_DAY} questions were asked today", till_midnight())
        if now - self.last < pace:
            time.sleep(pace - (now - self.last))
        self.last = time.time()
        with alone(BOOK.with_suffix(".lock")):
            save(BOOK, {today: load(BOOK).get(today, 0) + 1})
        try:
            with self.opener.open(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=30) as r:
                data = r.read(BIGGEST + 1)
        except urllib.error.HTTPError as e:
            if e.code not in (403, 429) and e.code < 500:
                raise
            said = e.headers.get("Retry-After") or ""
            wait = int(said) if said.isdecimal() else HOUR
            if wait <= MOMENT and waits:
                time.sleep(wait + 5)
                return self.get(url, waits - 1)
            self.rest[site] = time.time() + max(HOUR, min(wait, 86400))
            raise Later(f"{site} says {e.code}", self.rest[site] - time.time()) from None
        except OSError as e:   # no connection, or no answer in time
            self.rest[site] = time.time() + HOUR / 4
            raise Later(f"{site} doesn't answer ({type(e).__name__})", HOUR / 4) from None
        if len(data) > BIGGEST:
            raise ValueError("an answer that's far too big")
        return data

    def ask(self, url: str, **q):
        return json.loads(self.get(url + "?" + urllib.parse.urlencode(q)))


# ---- the tasks

def pictures():
    """(only when it's needed: places and forecasts are looked up without it)"""
    import pictures as p
    return p


def busy(e: Exception) -> bool:
    """ComfyUI doesn't answer, or there isn't enough memory for the model just now."""
    return isinstance(e, getattr(sys.modules.get("pictures"), "Busy", ()))


def ending(data: bytes) -> str:
    return "png" if data[:4] == b"\x89PNG" else "jpg" if data[:2] == b"\xff\xd8" else "webp"


class Helper:
    def __init__(self, dry: bool = False):
        self.door, self.dry = Door(), dry
        self.rest: dict[str, float] = {}     # task -> until when it's left alone
        self.failed: dict[str, list] = {}    # task -> [day, how often it went wrong]
        self.silent: set = set()             # apps that don't answer (said once)
        self.turn = 0

    def hand_over(self, app: str, data: bytes, **where) -> str:
        """Gives a file to an app and gets the name it has there. Nothing shows it before the task is handed in."""
        if self.dry:
            return f"({len(data) // 1000} KB)"
        return give(app, f"/api/runner/file?{urllib.parse.urlencode(where | {'ext': ending(data)})}", data)["name"]

    def piece(self, item: int, r: dict, made: str, sure: bool) -> dict:
        return {"pic": self.hand_over("wardrobe", r["webp"], item=item), "w": r["w"], "h": r["h"], "sure": sure, "made": made}

    def cut(self, t: dict) -> dict:
        r = pictures().cut(fetch("wardrobe", f"/img/{t['photo']}"), t["photo"])
        return self.piece(t["item"], r, "", bool(r["sure"])) if r.get("webp") else {"pic": ""}

    def draw(self, t: dict) -> dict:
        r = pictures().draw(t["as"], t["hex"])
        if not r.get("webp"):
            raise Never(f"there's no drawing of {t['as']}")
        return self.piece(t["item"], r, "drawn", True)

    def make(self, t: dict) -> dict:
        if not COMFY:
            raise Later("no ComfyUI is set up for made pictures", 24 * HOUR)
        r = pictures().make(fetch("wardrobe", f"/img/{t['photo']}"), t["what"], t["photo"])   # (one that lies ready next to pictures.py comes at once)
        if not r.get("webp"):
            raise Never(f"it didn't come out well: {r.get('why') or ''}")
        return self.piece(t["item"], r, "made", False)

    def pdf(self, t: dict) -> dict:
        try:
            return {"pic": self.hand_over("travel", pictures().pdf_page(fetch("travel", f"/file/{t['file']}")), to="files")}
        except ValueError:   # a PDF that can't be read: the file itself stays
            return {"pic": ""}

    def weather(self, t: dict) -> dict:
        import weather
        a, b = dt.date.fromisoformat(t["from"]), dt.date.fromisoformat(t["to"])
        return {"places": [{"place": p["place"], "forecast": weather.forecast(p["lat"], p["lon"], a, b, self.door.ask)} for p in t["places"]]}

    def city(self, t: dict) -> dict:
        import places
        return places.city(t["name"], self.door.ask) or {"found": False}

    def place(self, t: dict) -> dict:
        import places
        return places.place(t["name"], t.get("city") or "", t["near"], self.door.ask, t.get("of") == "hotel", bool(t.get("wide"))) or {"found": False}

    def wear(self, t: dict) -> dict:
        s = call("wardrobe", "/api/state")
        pieces = outfit_pieces(t["ids"], s)
        if not pieces:
            raise Later("a piece has no cut-out yet", 24 * HOUR)
        return {"pic": self.hand_over("travel", pictures().outfit(pieces, s["flat"], 480, None), to="pics")}

    def with_files(self, p: dict) -> dict:
        """A photo from outside with its author and license; its files are handed over first."""
        return {k: self.hand_over("travel", v, to="pics") if isinstance(v, (bytes, bytearray)) else v for k, v in p.items()}

    def photo(self, t: dict) -> dict:
        return {"pics": [self.with_files(p) for p in pictures().photos(t.get("event") or "", t.get("lang") or "", t.get("place") or "", t.get("country") or "", self.door.get)]}

    def dish(self, t: dict) -> dict:
        p = pictures().dish(t["name"], t.get("wiki") or "", t.get("country") or "", self.door.get)
        return {"pic": self.with_files(p) if p else None}

    KINDS = {"cut": cut, "draw": draw, "make": make, "pdf": pdf, "weather": weather, "city": city, "place": place, "wear": wear, "photo": photo, "dish": dish}

    # ---- one after the other

    def todo(self, app: str) -> list[dict]:
        try:
            tasks = call(app, "/api/runner/todo").get("todo") or []
            self.silent.discard(app)
            return tasks
        except Exception as e:
            if app not in self.silent:
                log(app, "has no list for the helper:", why(e))
            self.silent.add(app)
            return []

    def one(self, app: str, t: dict) -> bool:
        """Does a task and hands it in. What fails rests an hour, and after three times until the next day."""
        key, kind, today = json.dumps([app, t], sort_keys=True), str(t.get("kind")), dt.date.today().isoformat()
        name, res = cut(" ".join(str(t.get(k) or "") for k in ("name", "city", "event", "key", "item", "photo", "trip", "id")), 90), None
        try:
            if kind not in self.KINDS:
                raise Later("this helper doesn't know that task", 24 * HOUR)
            res = self.KINDS[kind](self, t)
            body, rest = {"ok": True, "result": res}, HOUR / 12   # (done: if it's asked for again at once, something is wrong there)
        except Later as e:
            body, rest = {"ok": False, "error": str(e), "again": e.seconds}, e.seconds
        except Never as e:
            body, rest = {"ok": False, "error": str(e)[:300]}, HOUR / 12
        except Exception as e:
            if busy(e):
                rest = HOUR / 2
            else:
                day, n = self.failed.get(key, [today, 0])
                self.failed[key] = [today, n + 1 if day == today else 1]
                rest = HOUR if self.failed[key][1] < 3 else max(HOUR, till_midnight())
                if not isinstance(e, OSError):   # (an app or a file that isn't there is no mistake in here)
                    log(traceback.format_exc(limit=4))
            body = {"ok": False, "error": why(e), "again": int(rest)}
        self.rest[key] = time.time() + rest
        log(kind, "|", name, "|", outcome(res) if body["ok"] else body["error"])
        if not self.dry:
            try:
                call(app, "/api/runner/did", {"task": t} | body)
            except Exception as e:
                log("not handed in:", why(e))
                return False
        return body["ok"]

    def round(self, seconds: float = 0) -> int:
        """What the apps miss, the one that was second last time first. After so many seconds it's time to look again what's most urgent. How many were done."""
        self.turn, start, n = self.turn + 1, time.time(), 0
        self.rest = {k: v for k, v in self.rest.items() if v > start}
        for app in ("wardrobe", "travel")[:: 1 if self.turn % 2 else -1]:
            if app not in mine():
                continue
            for t in self.todo(app):
                if json.dumps([app, t], sort_keys=True) in self.rest:
                    continue
                n += self.one(app, t)
                if seconds and time.time() - start > seconds:
                    return n
        return n

    def closet(self) -> int:
        """The travel app has a small copy of the owned pieces, for the packing lists: brings what's new there. How many pieces."""
        if "travel" not in mine() or not installed("wardrobe"):
            return 0   # (the travel app's worker brings them)
        s, new = call("wardrobe", "/api/state"), []
        if "flat" not in s:
            return 0   # (an app that doesn't know about cut-outs yet)
        have, own = call("travel", "/api/runner/closet").get("have") or {}, [i for i in s["items"] if i["status"] == "owned"]
        for i in own:
            pic = i.get("cut") or {}
            text = {"id": i["id"], "short": i.get("short") or i["name"], "name": f"{i.get('brand') or ''} {i['name']}".strip(), "color": i.get("color_name") or "",
                    "category": i.get("category") or "", "kind": i.get("subcategory") or ""}
            src = f"{pathlib.PurePath(pic.get('src') or '').name}|{zlib.crc32(json.dumps(text).encode()):x}"
            if have.get(str(i["id"])) == src:
                continue
            try:
                p = pictures().small(fetch("wardrobe", pic["src"]), 320) if pic else {"w": 0, "h": 0}
                new.append(text | {"pic": self.hand_over("travel", p["webp"], to="pics") if pic else "", "w": p["w"], "h": p["h"], "src": src})
            except Exception as e:
                log("closet | piece", i["id"], "|", why(e))
        if self.dry or not new and set(have) <= {str(i["id"]) for i in own}:
            return 0
        for k in range(0, max(1, len(new)), 40):
            call("travel", "/api/runner/closet", {"pieces": new[k:k + 40], "all": [i["id"] for i in own]})
        log("closet |", len(new), "pieces brought to the travel app")
        return len(new)


def outcome(res: dict) -> str:
    """What came out, in a few words for the log."""
    if res.get("found") is False or res.get("pics") == [] or "pic" in res and not res["pic"]:
        return "nothing found"
    if "lat" in res:
        return " ".join(f"{res['lat']:.4f},{res['lon']:.4f} {res.get('address') or res.get('tz') or ''} {res.get('hours') or ''}".split())
    if "places" in res:
        return ", ".join(f"{p['place']}: {len(p['forecast'])} days" for p in res["places"])
    shown = res.get("pics") or [res["pic"]] if isinstance(res.get("pic"), dict) or res.get("pics") else []
    return "; ".join(f"{cut(p.get('title'), 50)} ({cut(p.get('author'), 30)}, {p.get('license')})" for p in shown) or f"{res.get('pic')} {res.get('w') or ''}x{res.get('h') or ''}" + ("" if res.get("sure", True) else " only an offer")


def main():
    lock = open(STATE / ".helper.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("another helper is already running")
    h = Helper("--dry" in sys.argv)
    if "--once" in sys.argv or "--all" in sys.argv:
        for _ in range(1 + ("--all" in sys.argv)):   # (what comes from the closet can bring new tasks)
            while h.round() and "--all" in sys.argv:
                pass
            try:
                h.closet()
            except Exception as e:
                log("closet |", why(e))
        return
    log("helper started, at most", A_DAY, "questions to the outside a day")
    copied = 0.0
    while True:
        start, n = time.time(), 0
        try:
            n = h.round(60)
            if start - copied > HOUR / 2:
                copied = start
                h.closet()
        except Exception as e:
            log("helper:", why(e))
        if not n:
            time.sleep(max(5, 60 - (time.time() - start)))


if __name__ == "__main__":
    main()
