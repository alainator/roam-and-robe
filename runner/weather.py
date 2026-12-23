"""Weather for trip prep from Open-Meteo (free, no key): climate for the trip's dates over the past 5 years,
plus the real forecast once the trip is within 14 days."""
from __future__ import annotations
import datetime as dt, json, re, statistics as st, unicodedata, urllib.parse, urllib.request

ALSO = {  # countries Open-Meteo calls something else (or gives only the code of) -> their 2-letter code
    "turkey": "TR", "turkiye": "TR", "burma": "MM", "macau": "MO", "hong kong": "HK", "cote d ivoire": "CI", "the kyrgyz republic": "KG", "cabo verde": "CV",
    "democratic republic of the congo": "CD", "republic of congo": "CG", "gaza": "PS", "usa": "US", "united states of america": "US", "uk": "GB",
    "great britain": "GB", "korea": "KR", "uae": "AE", "holland": "NL", "czech republic": "CZ"}
CITIES = {"saigon": "Ho Chi Minh City", "sai gon": "Ho Chi Minh City", "panaji": "Panjim", "cdmx": "Mexico City"}   # ... and cities it only knows by another name
EXTRA_WORDS = r"\b(former|greater|old town|city|town|downtown|prefecture|province|district|region)\b"


class NotFound(Exception):
    """None of the places is on the map. The text is for them."""


def get(url: str, **q) -> dict:
    with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(q), timeout=30) as r:
        return json.loads(r.read())


def plain(s: str) -> str:
    """"Đà Nẵng" -> "da nang", "Côte d'Ivoire" -> "cote d ivoire"."""
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d").replace("ł", "l").replace("ø", "o"))
    return " ".join(re.findall(r"\w+", "".join(c for c in s if not unicodedata.combining(c))))


def geocode(place: str, ask=None) -> dict | None:
    """"Lisbon, Portugal" or "Portland, Oregon, USA" -> where it is; None when there's no such place in that country (never one somewhere else).
    ask: who asks the weather service, instead of get()."""
    name, *where = [x.strip() for x in re.sub(r"\(.*?\)", " ", place).split(",") if x.strip()] or [place]
    first = re.split(r"\s+(?:and|&)\s+", name)[0]
    town = " ".join(re.sub(EXTRA_WORDS, " ", first, flags=re.I).split())
    for n in dict.fromkeys((CITIES.get(plain(name), name), first, town, re.split(r"\s+de\s+", town)[0])):   # "Gifu City" -> Gifu, "Oaxaca de Juárez" -> Oaxaca
        if len(n) < 2:
            continue
        hits = (ask or get)("https://geocoding-api.open-meteo.com/v1/search", name=n, count=20, language="en").get("results") or []
        if where:
            hits = [r for r in hits if in_country(r, where[-1])] or [r for r in hits if in_region(r, where[-1])]
        for w in where[:-1]:
            hits = [r for r in hits if in_region(r, w)] or hits
        for r in hits:   # the best known one first; a small place or an airport with a longer name isn't it ("Goa Muwara" for Goa)
            if r.get("population") or plain(r["name"]) == plain(n) or str(r.get("feature_code")).startswith(("ISL", "ADM")):
                return r
    return None


def same_words(a: str, b: str) -> bool:
    """One is part of the other: "Bahamas" and "The Bahamas", not "Oman" and "Romania"."""
    a, b = f" {plain(a)} ", f" {plain(b)} "
    return bool(a.strip() and b.strip()) and (a in b or b in a)


def in_country(r: dict, land: str) -> bool:
    return ALSO.get(plain(land), land.upper()) == r.get("country_code") or same_words(r.get("country"), land)


def in_region(r: dict, region: str) -> bool:
    return same_words(r.get("admin1"), region) or same_words(r.get("admin2"), region)


f = lambda c: round(c * 9 / 5 + 32)


def that_year(d: dt.date, y: int) -> dt.date:
    return d.replace(year=y, day=28) if (d.month, d.day) == (2, 29) else d.replace(year=y)


def climate(lat, lon, start: dt.date, end: dt.date, years=5) -> dict:
    hi, lo, rain, day, used, y, lost = [], [], [], [], [], start.year, None
    while len(used) < years:   # the last 5 times these dates are over (the archive needs about a week)
        y -= 1
        s, e = that_year(start, y), that_year(end, y + end.year - start.year)
        if e > dt.date.today() - dt.timedelta(days=7):
            continue
        used.append(y)
        try:
            d = get("https://archive-api.open-meteo.com/v1/archive", latitude=lat, longitude=lon, start_date=s, end_date=e,
                    daily="temperature_2m_max,temperature_2m_min,precipitation_sum,daylight_duration", timezone="auto")["daily"]
        except OSError as x:   # one year less
            lost = x
            continue
        num = lambda k: [x for x in d.get(k) or [] if x is not None]
        hi += num("temperature_2m_max")
        lo += num("temperature_2m_min")
        rain += num("precipitation_sum")
        day += [x / 3600 for x in num("daylight_duration")]
    if not hi or not lo:
        if lost:
            raise lost
        return {}
    return {"avg_high_f": f(st.mean(hi)), "avg_low_f": f(st.mean(lo)), "avg_high_c": round(st.mean(hi)),
            "avg_low_c": round(st.mean(lo)), "hottest_f": f(max(hi)), "coldest_f": f(min(lo)),
            "rainy_day_pct": round(100 * sum(x >= 1 for x in rain) / len(rain)) if rain else None, "daylight_hours": round(st.mean(day), 1) if day else None,
            "years": f"{used[-1]}-{used[0]}"}


def forecast(lat, lon, start: dt.date, end: dt.date, ask=None) -> list[dict]:
    """The days of the trip the forecast knows: the 16th day is often still empty."""
    d = (ask or get)("https://api.open-meteo.com/v1/forecast", latitude=lat, longitude=lon, forecast_days=16, timezone="auto",
            daily="temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum")["daily"]
    out = []
    for day, hi, lo, chance, mm in zip(d["time"], d["temperature_2m_max"], d["temperature_2m_min"], d["precipitation_probability_max"], d["precipitation_sum"]):
        if start.isoformat() <= day <= end.isoformat() and hi is not None and lo is not None:
            out.append({"date": day, "high_f": f(hi), "low_f": f(lo), "rain_chance": chance, "rain_mm": mm})
    return out


def for_trip(places: list[str], fly_out: str, fly_back: str) -> dict:
    """The weather for each place; what there's no data for says why, and doesn't stop the rest. NotFound when no place is on the map, the
    network's error when nothing came at all."""
    s, e = dt.date.fromisoformat(fly_out), dt.date.fromisoformat(fly_back)
    out, lost = {"mode": "climate", "places": []}, None
    near = (s - dt.date.today()).days <= 14
    for p in places:
        row = {"place": p}
        out["places"].append(row)
        try:
            g = geocode(p)
        except (OSError, KeyError, ValueError) as x:
            row["error"], lost = "the weather service didn't answer", x
            continue
        if not g:
            row["error"] = "not found"
            continue
        row |= {"lat": g["latitude"], "lon": g["longitude"]}
        for k, ask in (("climate", climate), ("forecast", forecast)):
            if k == "climate" or near:
                try:
                    row[k] = ask(row["lat"], row["lon"], s, e)
                except (OSError, KeyError, ValueError) as x:
                    row["error"], lost = f"no {k}: the weather service didn't answer", x
        if row.get("forecast"):
            out["mode"] = "forecast"
    if not any(r.get("climate") or r.get("forecast") for r in out["places"]):
        if lost:
            raise lost if isinstance(lost, OSError) else OSError(str(lost))
        raise NotFound("The weather service doesn't know " + " or ".join(f"\u201c{p}\u201d" for p in places)
                       + ". Set the places to the nearest city and its country, like \u201cNagano, Japan\u201d.")
    return out


if __name__ == "__main__":
    import sys
    print(json.dumps(for_trip(sys.argv[1].split(";"), sys.argv[2], sys.argv[3]), indent=1, ensure_ascii=False))
