"""TravelRisk API client (https://travelriskapi.com/docs) with a SQLite cache and a call budget.

Free plan (from 2026-12-21): 1,000 risk requests a month; countries, advisories, conflicts,
risk scores and alerts only. Every answer is cached, and the app refuses to call the API past
its own daily budget, so the monthly quota can't be burnt by page reloads.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sqlite3
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.travelriskapi.com/api/v1"
KEY = os.environ.get("TRAVELRISK_API_KEY", "").strip()
DAILY_BUDGET = int(os.environ.get("TRAVELRISK_DAILY_BUDGET", "30"))
ISO_RE = re.compile(r"^[A-Za-z]{2,3}$")

TTL = {  # seconds
    "countries": 7 * 86400,
    "score": 12 * 3600,
    "advisories": 12 * 3600,
    "alerts": 6 * 3600,
    "conflicts": 12 * 3600,
}


class RiskError(Exception):
    pass


def init(c: sqlite3.Connection) -> None:
    for q in """
        CREATE TABLE IF NOT EXISTS risk_cache (key TEXT PRIMARY KEY, fetched REAL NOT NULL, body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS risk_calls (day TEXT PRIMARY KEY, n INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS risk_quota (id INTEGER PRIMARY KEY CHECK (id = 1), at TEXT, headers TEXT)
        """.split(";"):   # (executescript() would end the transaction this is part of)
        c.execute(q)


def _now() -> float:
    return dt.datetime.now(dt.timezone.utc).timestamp()


def _today() -> str:
    return dt.datetime.now(dt.timezone.utc).date().isoformat()  # the API's daily counters reset at 00:00 UTC


def calls_today(c: sqlite3.Connection) -> int:
    r = c.execute("SELECT n FROM risk_calls WHERE day = ?", (_today(),)).fetchone()
    return r[0] if r else 0


def quota(c: sqlite3.Connection) -> dict:
    r = c.execute("SELECT at, headers FROM risk_quota WHERE id = 1").fetchone()
    return {"configured": bool(KEY), "calls_today": calls_today(c), "daily_budget": DAILY_BUDGET,
            "last_seen": r[0] if r else None, "headers": json.loads(r[1]) if r else {}}


def _get(c: sqlite3.Connection, kind: str, path: str, params: dict | None = None, force: bool = False):
    """(data, when it was fetched, why it's an old answer although a new one was due: "" if it isn't)"""
    key = kind + ":" + path + ("?" + urllib.parse.urlencode(sorted(params.items())) if params else "")
    row = c.execute("SELECT fetched, body FROM risk_cache WHERE key = ?", (key,)).fetchone()
    fresh = row and _now() - row[0] < TTL[kind]
    if row and fresh and not force:
        return json.loads(row[1]), row[0], ""
    if not KEY:
        if row:
            return json.loads(row[1]), row[0], "there is no API key"
        raise RiskError("The safety pages need a TravelRisk key (TRAVELRISK_API_KEY). It isn't set up.")
    if calls_today(c) >= DAILY_BUDGET:
        if row:
            return json.loads(row[1]), row[0], "today's calls are used up"
        raise RiskError(f"Daily budget of {DAILY_BUDGET} TravelRisk calls used: try again tomorrow.")
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"X-API-Key": KEY, "Accept": "application/json",
                                               "User-Agent": "roam/1"})
    c.execute("INSERT INTO risk_calls VALUES (?, 1) ON CONFLICT(day) DO UPDATE SET n = n + 1", (_today(),))
    c.commit()
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read()
            hdr = {k: v for k, v in r.headers.items() if k.lower().startswith(("x-quota", "x-ratelimit", "x-credits"))}
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = json.loads(e.read() or b"{}").get("error") or ""
        except Exception:
            pass
        if row:
            return json.loads(row[1]), row[0], f"TravelRisk answered with an error ({e.code})"
        if e.code == 403:
            raise RiskError("This needs a paid TravelRisk plan (" + (detail or "plan_required") + ").")
        if e.code == 404:
            raise RiskError("TravelRisk has no data for that.")
        if e.code == 429:
            raise RiskError("TravelRisk quota or rate limit reached; try later.")
        if e.code == 401:
            raise RiskError("TravelRisk rejected the API key.")
        raise RiskError(f"TravelRisk answered HTTP {e.code}.")
    except (OSError, TimeoutError) as e:
        if row:
            return json.loads(row[1]), row[0], "TravelRisk couldn't be reached"
        raise RiskError(f"TravelRisk unreachable ({e}).")
    try:
        data = json.loads(body)
    except ValueError:
        if row:
            return json.loads(row[1]), row[0], "TravelRisk sent something unreadable"
        raise RiskError("TravelRisk sent something unreadable; try later.") from None
    c.execute("INSERT OR REPLACE INTO risk_cache VALUES (?, ?, ?)", (key, _now(), json.dumps(data)))
    if hdr:
        c.execute("INSERT OR REPLACE INTO risk_quota VALUES (1, ?, ?)",
                  (dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), json.dumps(hdr)))
    c.commit()
    return data, _now(), ""


def countries(c: sqlite3.Connection) -> list[dict]:
    data, _, _ = _get(c, "countries", "/countries", {"skip": 0, "limit": 1000})
    rows = data.get("data", data) if isinstance(data, dict) else data
    out = [{"iso": r.get("iso_code"), "name": r.get("name"),
            "advisory_level": r.get("advisory_level"), "risk_score": r.get("risk_score")}
           for r in rows if isinstance(r, dict) and r.get("iso_code")]
    return sorted(out, key=lambda r: r["name"] or "")


def _when(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat(timespec="minutes")


def country(c: sqlite3.Connection, iso: str, force: bool = False) -> dict:
    """Everything the free plan gives for one country: score, advisories, recent alerts, conflicts."""
    if not ISO_RE.match(iso or ""):
        raise RiskError("Country must be an ISO code like JPN or JP.")
    iso = iso.upper()
    out: dict = {"iso": iso, "errors": [], "old": {}}   # old: parts that couldn't be refreshed, and why
    parts = [
        ("score", "score", f"/risk-score/{iso}", None),
        ("advisories", "advisories", "/advisories", {"country_iso": iso}),
        ("alerts", "alerts", "/alerts", {"country_iso": iso, "days": 30, "limit": 100}),
        ("conflicts", "conflicts", "/conflicts", {"country_iso": iso, "days": 7, "limit": 50}),
    ]
    oldest = None
    for name, kind, path, params in parts:
        try:
            data, fetched, why_old = _get(c, kind, path, params, force)
            out[name] = data
            if why_old:
                out["old"][name] = why_old
            oldest = fetched if oldest is None else min(oldest, fetched)
        except RiskError as e:
            out[name] = None
            out["errors"].append(f"{name}: {e}")
    out["as_of"] = _when(oldest) if oldest else None
    return out
