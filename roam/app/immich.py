"""The link to their Immich (a photo server at home): the address and a key that may only look. While they're on a trip, once in the evening, the worker looks
through the new photos for what they had and saw, and Roam asks (finds.py). A last look comes three days after they're back, because phones send photos late. Between
trips nobody looks. The key stays in a file next to the data, never in what the pages get."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

EVENING, LATE_DAYS, MOST_DAYS = "21:00", 3, 60
NEEDS = {"asset.read", "asset.view"}      # album.read is welcome: an album of a trip says where its photos were taken
FINE = NEEDS | {"album.read", "user.read", "asset.statistics", "server.about"}      # more than looking isn't asked for, and said


class Refused(ValueError):
    pass


def file() -> Path:
    return Path(os.environ.get("DB_PATH", "/data/app.db")).parent / "immich.json"


def load() -> dict:
    try:
        return json.loads(file().read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def save(d: dict) -> None:
    f = file()
    aside = f.with_name(".immich.json")
    aside.touch(0o600)
    aside.write_text(json.dumps(d), "utf-8")
    os.chmod(aside, 0o600)
    aside.replace(f)


def clean_url(v) -> str:
    v = str(v or "").strip().rstrip("/")
    if v and "://" not in v:                                   # typed the short way: a name of the web is https, one at home http
        v = ("https://" if re.fullmatch(r"[^/:]+\.[a-z]{2,}", v, re.I) and not re.search(r"\.(local|lan|internal)$", v, re.I) else "http://") + v
    u = urllib.parse.urlsplit(v)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.query:
        raise Refused("The address looks like http://192.168.1.20:2283 or https://photos.example.com.")
    return f"{u.scheme}://{u.netloc}{re.sub(r'/api$', '', u.path)}"


def ask(url: str, key: str, path: str, body: dict | None = None, timeout: float = 15):
    r = urllib.request.Request(url + "/api" + path, data=None if body is None else json.dumps(body).encode(), headers={"x-api-key": key, "User-Agent": "Roam/1.0", "Accept": "application/json", "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=timeout) as a:
        return json.loads(a.read(5_000_000))


def link(url, key, now: dt.datetime) -> dict:
    """Tries the address and the key, then keeps them. Says when the key may do more than look."""
    url, key = clean_url(url), str(key or "").strip()
    if not re.fullmatch(r"[\w-]{20,200}", key):
        raise Refused("That isn't an Immich key. Copy it once more, all of it.")
    try:
        may = set(ask(url, key, "/api-keys/me").get("permissions") or [])
        ask(url, key, "/search/metadata", {"size": 1, "page": 1})
    except urllib.error.HTTPError as e:
        try:
            said = str(json.loads(e.read(2000)).get("message") or "")          # (Immich answers in JSON; a login page or a firewall in front of it doesn't)
        except (OSError, ValueError, AttributeError):
            said = ""
        if not said:
            raise Refused(f"Something in front of Immich turned Roam away ({e.code}). Use its address at home, like http://192.168.1.20:2283.") from None
        raise Refused("Immich doesn't know this key. Copy it once more, all of it." if e.code == 401 else f"Immich says: {said[:150]}. The key needs asset.read and asset.view.") from None
    except (OSError, ValueError):
        raise Refused("Nobody answers there. Is it the address this server can reach?") from None
    if "all" not in may and not NEEDS <= may:
        raise Refused("This key needs asset.read and asset.view.")
    was = load()
    d = {"url": url, "key": key, "more": bool(may - FINE), "ai": was.get("ai") or "local", "until": was.get("until") or now.isoformat(timespec="seconds"), "asked": "", "last": was.get("last") or "", "note": "", "done": was.get("done") or []}
    save(d)
    return d


def change(**kw) -> None:
    d = load()
    if d:
        save(d | kw)


def out(d: dict | None = None) -> dict | None:
    """What the pages may know: never the key."""
    d = load() if d is None else d
    return {"url": d["url"], "more": d.get("more", False), "ai": d.get("ai", "local"), "last": d.get("last", ""), "note": d.get("note", ""), "asked": bool(d.get("asked"))} if d.get("key") else None


def due(d: dict, trips: list[dict], now: dt.datetime, zone=None) -> dict | None:
    """What to look through now: {"from", "to", "trip"}, or None. zone(trip) -> the clock where they are."""
    if not d.get("key"):
        return None
    to = now.isoformat(timespec="seconds")
    if d.get("asked"):
        a = max(str(d["asked"]), (now - dt.timedelta(days=MOST_DAYS)).isoformat(timespec="seconds"))
        day = now.date().isoformat()
        return {"from": a, "to": to, "trip": next((t["id"] for t in trips if t["away"]["fly_out"] <= day <= t["away"]["fly_back"]), None)}
    tried = d.get("tried") or ""       # (a look that failed is repeated after an hour, not all the time)
    if tried and dt.datetime.fromisoformat(tried) > now - dt.timedelta(hours=1):
        return None
    for t in trips:
        there = now.astimezone((zone and zone(t)) or now.tzinfo)
        a, z, day = t["away"]["fly_out"], t["away"]["fly_back"], there.date().isoformat()
        if a <= day <= z:
            evening = there.replace(hour=int(EVENING[:2]), minute=int(EVENING[3:]), second=0, microsecond=0)
            if there < evening:
                evening -= dt.timedelta(days=1)
            begun = dt.datetime.fromisoformat(a).replace(tzinfo=there.tzinfo)
            until = max(dt.datetime.fromisoformat(d["until"]), begun) if d.get("until") else begun
            if evening > until:
                return {"from": until.isoformat(timespec="seconds"), "to": to, "trip": t["id"]}
        late = (dt.date.fromisoformat(z) + dt.timedelta(days=LATE_DAYS)).isoformat()
        if late <= day <= (dt.date.fromisoformat(z) + dt.timedelta(days=30)).isoformat() and t["id"] not in d.get("done", []):   # the whole trip once more
            return {"from": f"{a}T00:00:00+00:00", "to": f"{z}T23:59:59+00:00", "trip": t["id"], "whole": True}
    return None


def looked(task: dict, now: dt.datetime, found: int, seen: int, error: str = "") -> None:
    d, stamp = load(), now.isoformat(timespec="seconds")
    if not d:
        return
    if error:
        return save(d | {"tried": stamp, "asked": "", "note": error[:200]})
    done = [*d.get("done", []), task["trip"]][-50:] if task.get("whole") else d.get("done", [])
    save(d | {"tried": "", "asked": "", "last": stamp, "until": d.get("until") if task.get("whole") else task["to"], "done": done, "note": f"{seen} photo{'s' if seen != 1 else ''} looked at, {found or 'nothing'} new"})
