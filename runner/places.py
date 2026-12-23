"""Where things are: cities (Open-Meteo's search), bars, sights and hotels (OpenStreetMap's Nominatim). Only names go out: of a place, its city and its country,
never a date, a note or a booking. helper.py asks, one question at a time."""
from __future__ import annotations

import math
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import weather  # noqa: E402
from weather import plain  # noqa: E402

SEARCH = "https://nominatim.openstreetmap.org/search"
NEAR, FAR = 30, 60   # km from the middle of the city; for "Pärnu area" and the like
SMALL = {"the", "and", "of", "at", "by", "in", "on", "de", "del", "la", "las", "los", "el", "le", "les", "du", "des", "di", "da", "do", "y", "e", "a", "an", "al"}
KINDS = {  # words that say what it is, not which one: a hit has to share another one, when the name has any
    "bar", "pub", "cafe", "restaurant", "restaurante", "hotel", "hostel", "hostal", "inn", "suites", "market", "mercado", "museum", "museo", "park", "parque", "plaza", "square", "club", "church",
    "castle", "station", "terminal", "stadium", "estadio", "arena", "theatre", "theater", "teatro", "old", "town", "centre", "center", "central", "centro", "city", "boutique", "collection", "resort", "spa"}


def city(name: str, ask=None) -> dict | None:
    """"Lisbon, Portugal" -> {"lat", "lon", "tz", "cc"}; None when it isn't on the map."""
    g = weather.geocode(name, ask)
    return g and {"lat": g["latitude"], "lon": g["longitude"], "tz": g.get("timezone") or "", "cc": g.get("country_code") or ""}


def km(a, b) -> float:
    """From one (lat, lon) to another, as the crow flies."""
    p, q = math.radians(a[0]), math.radians(b[0])
    h = math.sin((q - p) / 2) ** 2 + math.cos(p) * math.cos(q) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 12742 * math.asin(min(1, math.sqrt(h)))


def tries(name: str, city: str = "", hotel: bool = False) -> list[str]:
    """How a place may be written on the map, the likeliest first: "Ribeira Market (Mercado da Ribeira)" -> "Ribeira Market", "Mercado da Ribeira"."""
    here = plain(re.sub(r"\(.*?\)|,.*", " ", city))
    bare = re.sub(r"\s+,", ",", " ".join(re.sub(r"\([^()]*\)?", " ", name).split())).strip(" ,;")
    short = re.split(r"\s+by\s+(?=[A-Z])|\s+[-\u2013\u2014|]\s+", bare)[0]                                                     # "The Tram by Example hotels", "Station Hotel - Centro"
    tail = [n for n in range(1, len(short.split())) if plain(" ".join(short.split()[n:])) in (here, "cdmx")]
    alone = " ".join(short.split()[:tail[0]]).rstrip(",") if tail else short                                                              # "Azulejo Hotel Lisbon"
    out = [alone, short, bare] if hotel else [bare, short, alone]
    out += [x.strip() for x in bare.split(",")] if "," in bare else []
    out += [x.strip() for x in re.findall(r"\(([^()]+)", name) if re.search(r"[^\W\d_][a-z\u00df-\u024f\u1e00-\u1eff]{3}", x) and x.strip()[:1].isupper()]   # (another name of it, not "CMLL" or "herb market")
    out += [re.sub(r"(\s+[a-z][\w-]*)+$", "", bare)] if "," not in bare else []                                               # "Alfama saints festival"
    out += [re.split(r"\s+(?:&|and)\s+", alone)[0]]                                                                         # "Azulejo Hotel & Restaurant"
    seen, good = set(), []
    for x in out:
        w = set(plain(x).split()) - SMALL
        if len(plain(x)) > 2 and plain(x) not in seen and (w - KINDS - set(here.split()) or w & KINDS and w & set(here.split())):   # ("Hotel" alone finds any hotel)
            seen.add(plain(x))
            good.append(x)
    return (good or [bare])[:5]


BEDS = {"hotel", "hostel", "motel", "guest_house", "apartment", "chalet", "resort", "camp_site", "alpine_hut"}
HOMES = {"apartments", "residential", "house", "detached", "terrace", "dormitory", "garage", "garages"}
STREET = (r"\d|\b(calle|avenida|av|paseo|calzada|iela|bulvaris|gatve|prospektas|street|road|avenue|rue|boulevard|via|rua|strasse|dori|plaza|square|piazza|praca|laukums|aikste|promenade)\b"
          r"|\w+(strasse|gasse|weg|platz)\b")   # what they named is a street or a square itself


def is_it(name: str, tried: str, hit: dict, hotel: bool) -> int:
    """How well a hit suits the name they have, tried with this spelling: 0 not at all, 1 only its station, 2 good. A wrong place is worse than none."""
    kind, sort = str(hit.get("category") or ""), str(hit.get("type") or "")
    theirs = [str(hit.get("name") or ""), *(str(v) for k, v in (hit.get("namedetails") or {}).items() if "name" in k)]
    if hotel and sort not in BEDS and (hit.get("extratags") or {}).get("tourism") not in BEDS:
        return 0
    if kind == "building" and sort in HOMES or kind == "highway" and sort != "bus_stop" and not re.search(STREET, plain(tried)):
        return 0   # (a house called Umbral isn't the hotel, a street called Reforma not the Sunday ride)
    if re.search(r"\d", tried):
        return 2   # (an address: the street is found, not a name)
    want, has = set(plain(tried).split()) - SMALL, set(plain(" ".join(theirs)).split())
    if not (want - KINDS or want) & has and plain(tried).replace(" ", "") not in plain(" ".join(theirs)).replace(" ", ""):
        return 0
    if plain(tried) != plain(re.sub(r"\(.*?\)", " ", name)) and set(plain(theirs[0]).split()) - SMALL - KINDS - set(plain(name).split()):
        return 0   # found by a part of the name, and it's called something more: another one
    return 1 if kind in ("railway", "public_transport") or sort in ("bus_stop", "platform", "stop_position") else 2


NUMBER_FIRST = {"us", "ca", "gb", "ie", "au", "nz", "fr", "za", "ph", "th", "vn", "in", "my", "sg", "il", "ma", "mt", "lu"}   # "12 Main Street", elsewhere "Rua Augusta 12"


def address(hit: dict) -> str:
    """Street and number, neighborhood, postcode and city, as they're written there."""
    a = hit.get("address") or {}
    of = lambda *keys: next((a[k] for k in keys if a.get(k)), "")
    street, number = of("road", "pedestrian", "footway", "square", "place"), of("house_number")
    line = " ".join(x for x in ((number, street) if a.get("country_code") in NUMBER_FIRST else (street, number)) if x) if street else of("house_name")
    town = of("city", "town", "village", "municipality", "county", "state")
    area = of("neighbourhood", "quarter", "suburb", "city_district", "borough")
    out = []
    for x in (line, area, " ".join(x for x in (of("postcode"), town) if x)):
        if x and x not in out:
            out.append(x)
    return ", ".join(out)[:200]


def place(name: str, city_name: str, near, ask, hotel: bool = False, wide: bool = False) -> dict | None:
    """A bar, sight or hotel near the middle of its city (near: [lat, lon]): {"lat", "lon", "address", "local_name", "phone", "hours", "osm"}; None when it isn't on
    the map there. ask(url, **q) -> the answer. Up to 5 questions, the first spelling with a hit counts. wide: `near` is another town, its own isn't on the map."""
    lat, lon = float(near[0]), float(near[1])
    far = FAR if wide or re.search(r"\b(area|region|province|county|state|near|around)\b", city_name, re.I) else NEAR
    dy, dx = far / 111, far / (111 * max(.2, math.cos(math.radians(lat))))
    for q in tries(name, city_name, hotel):
        hits = ask(SEARCH, q=q, format="jsonv2", limit=5, extratags=1, namedetails=1, addressdetails=1, bounded=1,   # in this box, whatever the city and the country are called there
                   viewbox=f"{lon - dx:.3f},{lat + dy:.3f},{lon + dx:.3f},{lat - dy:.3f}")
        good = [(is_it(name, q, h, hotel), h) for h in (hits if isinstance(hits, list) else []) if km(near, (float(h["lat"]), float(h["lon"]))) <= far]
        good = sorted((x for x in good if x[0]), key=lambda x: -x[0])   # (the best known first, as they came)
        if good:
            return found(good[0][1], good[0][0] == 2)
    return None


def found(h: dict, itself: bool) -> dict:
    """itself: not only the station of that name, which has hours of its own."""
    tags = h.get("extratags") or {} if itself else {}
    return {"lat": round(float(h["lat"]), 6), "lon": round(float(h["lon"]), 6), "address": address(h),
            "local_name": str((h.get("namedetails") or {}).get("name") or h.get("name") or "")[:120],
            "phone": str(tags.get("phone") or tags.get("contact:phone") or tags.get("contact:mobile") or "").split(";")[0].strip()[:40],
            "hours": str(tags.get("opening_hours") or "")[:200], "osm": f"{h.get('osm_type')}/{h.get('osm_id')}"}
