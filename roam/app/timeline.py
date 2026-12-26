"""Where they were, from the Roam app on their phone: points come in, a day is told as stays and ways between them. It stays in this database: nothing here asks a map
service or Claude, no log and no push has a place in it. A spot gets its name from what they called it, or from a place of their own trips close by."""
from __future__ import annotations

import datetime as dt
import math
import zoneinfo

SPOT, STAY, GAP = 120, 7 * 60, 45 * 60      # meters and seconds that make one stay; a hole in the points longer than this is no way


def tables(c) -> None:
    c.execute("CREATE TABLE IF NOT EXISTS track (t INTEGER PRIMARY KEY, la REAL NOT NULL, lo REAL NOT NULL, acc INTEGER NOT NULL DEFAULT 0, still INTEGER NOT NULL DEFAULT 0, tz TEXT NOT NULL DEFAULT '')")
    c.execute("CREATE TABLE IF NOT EXISTS spots (id INTEGER PRIMARY KEY AUTOINCREMENT, la REAL NOT NULL, lo REAL NOT NULL, name TEXT NOT NULL)")


def metres(a, b, c, d) -> float:
    return 111320 * math.hypot(a - c, (b - d) * math.cos(math.radians((a + c) / 2)))


def zone(name):
    try:
        return zoneinfo.ZoneInfo(name)
    except (ValueError, zoneinfo.ZoneInfoNotFoundError, OSError):
        return dt.timezone.utc


def number(v, a, b) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and a <= v <= b


def add(c, rows, now: float) -> int:
    """[[seconds, lat, lon, accuracy, still, time zone]]. The same second twice is one."""
    if not isinstance(rows, list) or len(rows) > 2000:
        raise ValueError("Too many points at once.")
    good = [(int(r[0]), float(r[1]), float(r[2]), int(r[3]), int(bool(r[4])), str(r[5])[:60] if len(r) > 5 else "") for r in rows
            if isinstance(r, list) and len(r) >= 5 and number(r[0], 1.6e9, now + 86400) and number(r[1], -90, 90) and number(r[2], -180, 180) and number(r[3], 0, 10000)]
    c.executemany("INSERT OR REPLACE INTO track (t, la, lo, acc, still, tz) VALUES (?, ?, ?, ?, ?, ?)", good)
    return len(good)


def edges(c, day: str) -> tuple[float, float]:
    """From midnight to midnight, by the clock where they were that day."""
    d = dt.date.fromisoformat(day)
    mid = dt.datetime(d.year, d.month, d.day, 12, tzinfo=dt.timezone.utc).timestamp()
    r = c.execute("SELECT tz FROM track WHERE t BETWEEN ? AND ? ORDER BY abs(t-?) LIMIT 1", (mid - 129600, mid + 129600, mid)).fetchone()
    z = zone(r[0]) if r else dt.timezone.utc
    a = dt.datetime(d.year, d.month, d.day, tzinfo=z)
    return a.timestamp(), (a + dt.timedelta(days=1)).timestamp()


def stays(P: list) -> list[dict]:
    """Points in order of time -> stays. One place in between that jumped away doesn't end a stay."""
    out, k, n = [], 0, len(P)
    while k < n:
        la, lo, m, e, off = P[k][1], P[k][2], 1, k, 0
        for j in range(k + 1, n):
            if metres(la, lo, P[j][1], P[j][2]) <= SPOT + min(P[j][3], 80) / 2:
                la, lo, m, e, off = (la * m + P[j][1]) / (m + 1), (lo * m + P[j][2]) / (m + 1), m + 1, j, 0
            else:
                off += 1
                if off > 1:
                    break
        if P[e][0] - P[k][0] >= STAY or P[e][4]:
            until = P[e + 1][0] if e + 1 < n and P[e][4] else P[e][0]         # (it slept until they set off)
            if out and metres(out[-1]["la"], out[-1]["lo"], la, lo) <= SPOT:
                out[-1]["to"] = until
            else:
                out.append({"la": round(la, 5), "lo": round(lo, 5), "from": P[k][0], "to": until, "open": bool(P[e][4]) and e + 1 == n})
            k = e + 1
        else:
            k += 1
    return out


def called(c, la: float, lo: float, known: list) -> dict:
    own = min(((metres(la, lo, r[1], r[2]), r[0], r[3]) for r in c.execute("SELECT id, la, lo, name FROM spots WHERE la BETWEEN ? AND ? AND lo BETWEEN ? AND ?", (la - .003, la + .003, lo - .006, lo + .006))), default=None)
    if own and own[0] <= 150:
        return {"name": own[2], "spot": own[1]}
    near = min(((metres(la, lo, k["lat"], k["lon"]), k["name"]) for k in known), default=None)
    return {"name": near[1], "maybe": True} if near and near[0] <= 100 else {"name": ""}


def day(c, d: str, known: list, now: float) -> dict:
    a, z = edges(c, d)
    P = [tuple(r) for r in c.execute("SELECT t, la, lo, acc, still, tz FROM track WHERE t>=? AND t<? ORDER BY t", (a, z))]
    before = c.execute("SELECT t, la, lo, acc, still, tz FROM track WHERE t<? AND t>? ORDER BY t DESC LIMIT 1", (a, a - 172800)).fetchone()
    if before and before[4]:      # they woke up where they went to sleep
        P.insert(0, (int(a), *tuple(before)[1:4], 1, before[5]))
    tz = zone(P[-1][5]) if P else dt.timezone.utc
    clock = lambda t: dt.datetime.fromtimestamp(t, tz).strftime("%H:%M")
    S, km, line = stays(P), 0.0, []
    for x, y in zip(P, P[1:]):
        if y[0] - x[0] <= GAP and y[3] <= 100 and not (S and any(s["from"] <= x[0] and y[0] <= s["to"] for s in S)):
            km += metres(x[1], x[2], y[1], y[2]) / 1000
    for p in P:
        if p[3] <= 100 and (not line or metres(*line[-1], p[1], p[2]) > 25):
            line.append((round(p[1], 5), round(p[2], 5)))
    out = []
    for s in S:
        end = min(now, z) if s["open"] else min(s["to"], z)
        out.append(called(c, s["la"], s["lo"], known) | {"lat": s["la"], "lon": s["lo"], "from": clock(s["from"]), "to": clock(end) if end < z - 60 else "", "minutes": max(0, round((end - s["from"]) / 60)), "now": s["open"] and now < z})
    return {"day": d, "stays": out, "km": round(km, 1), "line": line[::max(1, len(line) // 600)]}


def days(c) -> list[str]:
    """The days there's something of, the last first (by the clock where they were)."""
    seen: dict = {}
    for t, tz in c.execute("SELECT t, tz FROM track ORDER BY t DESC"):
        seen.setdefault(dt.datetime.fromtimestamp(t, zone(tz)).date().isoformat(), 1)
    return list(seen)


def rough(c, home: dict | None, now: float) -> dict | None:
    """For the weather of the wardrobe app: about where they are now, to some 10 km, and only when that's another place than home. None: at home, or nobody knows."""
    r = c.execute("SELECT t, la, lo, still, tz FROM track ORDER BY t DESC LIMIT 1").fetchone()
    if not r or not home or home.get("lat") is None or now - r[0] > (12 if r[3] else 2) * 3600 or metres(r[1], r[2], home["lat"], home["lon"]) < 25_000:
        return None
    return {"lat": round(r[1], 1), "lon": round(r[2], 1), "tz": r[4] or home.get("tz") or "", "at": r[0]}


def stops(c, known: list, now: float, back: int = 3) -> dict:
    """{day: [names]} of the last days, for "what did I wear there": only spots with a name, and where they stayed a while."""
    out = {}
    for d in days(c)[:back]:
        out[d] = list(dict.fromkeys(s["name"] for s in day(c, d, known, now)["stays"] if s["name"] and s["minutes"] >= 15))
    return out


def forget(c, d: str | None) -> None:
    if d:
        c.execute("DELETE FROM track WHERE t>=? AND t<?", edges(c, d))
    else:
        c.execute("DELETE FROM track")


def name(c, b: dict) -> None:
    la, lo, n = b.get("lat"), b.get("lon"), " ".join(str(b.get("name") or "").split())[:80]
    if not number(la, -90, 90) or not number(lo, -180, 180):
        raise ValueError("Which place?")
    c.execute("DELETE FROM spots WHERE id IN (SELECT id FROM spots WHERE abs(la-?)<0.0012 AND abs(lo-?)<0.0016)", (la, lo))
    if n:
        c.execute("INSERT INTO spots (la, lo, name) VALUES (?, ?, ?)", (la, lo, n))
