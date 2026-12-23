"""The two services this server asks by itself, both free and without a key: Open-Meteo for the place of a city, date.nager.at for public holidays.
Only what was typed into the city search, or a country and a year, leaves the house. What comes back is data: only the fields named here are kept."""
from __future__ import annotations

import datetime as dt
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

CITIES = "https://geocoding-api.open-meteo.com/v1/search"
HOLIDAYS = "https://date.nager.at/api/v3/PublicHolidays"
KEEP = 60 * 86400      # seconds a country's holidays are good for (they do change: a new king, a moved day)
SEEN: dict = {}        # the last searches for a city


class Away(ValueError):
    """The service can't be reached; the text says what they can do instead."""


def ask(url: str):
    """The JSON behind an address, None when there's nothing there."""
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "roam/1"}), timeout=10) as r:
        body = r.read(2_000_001)
    if len(body) > 2_000_000:
        raise ValueError("too much")
    return json.loads(body) if body.strip() else None


def words(v, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def cities(q: str, iso3: dict) -> list[dict]:
    """[{name, region, country, country_iso, lat, lon, tz}], the biggest first."""
    q = words(q, 80)
    if len(q) < 2:
        return []
    name, _, land = (x.strip() for x in q.partition(","))      # "Leeds, UK": the service only knows the city's name
    if q.lower() in SEEN:
        return SEEN[q.lower()]
    try:
        got = ask(CITIES + "?" + urllib.parse.urlencode({"name": name, "count": 20 if land else 8, "language": "en", "format": "json"})) or {}
        rows = got.get("results") or []
    except (OSError, ValueError, AttributeError):
        raise Away("The city search can't be reached right now. Try again later, or type the values in by hand.") from None
    out = []
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and all(isinstance(r.get(k), (int, float)) for k in ("latitude", "longitude")) and r.get("name"):
            cc = words(r.get("country_code"), 2).upper()
            out.append({"name": words(r["name"], 80), "region": ", ".join(dict.fromkeys(words(r[k], 60) for k in ("admin2", "admin1") if r.get(k) and r[k] != r["name"])), "country": words(r.get("country"), 80), "country_iso": iso3.get(cc, ""),
                        "lat": round(r["latitude"], 4), "lon": round(r["longitude"], 4), "tz": words(r.get("timezone"), 60), "_cc": cc})
    if land:
        like = land.lower()
        cc = {"uk": "gb", "usa": "us", "uae": "ae"}.get(like, like)
        fits = [x for x in out if cc == x["_cc"].lower() or like == x["country_iso"].lower() or any(part.lower().startswith(like) for part in (x["country"], *x["region"].split(", ")) if part)]
        out = fits or out
    out = [{k: v for k, v in x.items() if k != "_cc"} for x in out[:8]]
    if len(SEEN) > 200:
        SEEN.clear()
    SEEN[q.lower()] = out
    return out


def holidays(c, country: str, year: int) -> list[dict]:
    """The public holidays of a country (ISO 3166, two letters) in a year: [{date, name, local, regions}]; regions: ["GB-SCT"] when it's not for the whole country.
    Asked once for each country and year, then kept in the database `c`; an old answer is better than none."""
    country = str(country or "").upper()
    if not re.fullmatch(r"[A-Z]{2}", country):
        raise ValueError("Pick the country from the list.")
    if not 2020 <= year <= 2100:
        raise ValueError("Pick a year.")
    key, row = f"holidays:{country}:{year}", None
    row = c.execute("SELECT at, body FROM fetched WHERE key=?", (key,)).fetchone()
    if row and time.time() - row[0] < KEEP:
        return json.loads(row[1])
    try:
        got = ask(f"{HOLIDAYS}/{year}/{country}")
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            raise ValueError("There's no list of holidays for that country. Add yours by hand.") from None
        got = False
    except (OSError, ValueError):
        got = False
    if got is False or not isinstance(got, list):
        if row:
            return json.loads(row[1])
        if got is None:
            raise ValueError("There's no list of holidays for that country. Add yours by hand.")
        raise Away("The list of holidays can't be reached right now. Try again later, or add yours by hand.")
    out = []
    for r in got:
        if not isinstance(r, dict) or not re.fullmatch(r"\d{4}-\d\d-\d\d", str(r.get("date"))) or not r.get("name"):
            continue
        try:
            dt.date.fromisoformat(r["date"])
        except ValueError:
            continue
        kinds = r.get("types") if isinstance(r.get("types"), list) else []
        regions = [words(x, 10) for x in r.get("counties") or [] if isinstance(x, str)][:60] if isinstance(r.get("counties"), list) else []
        out.append({"date": r["date"], "name": words(r["name"], 120), "local": words(r.get("localName"), 120), "regions": regions, "public": not kinds or "Public" in kinds})
    c.execute("INSERT OR REPLACE INTO fetched VALUES (?, ?, ?)", (key, time.time(), json.dumps(out)))
    return out
