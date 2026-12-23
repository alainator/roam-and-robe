"""Builds Google Flights search links (the tfs= parameter) from structured fields.

Format decoded from a link made by Google Flights' own form (Dec 2026):
  1:28  2:2  3:leg  3:leg  8:<one per person: 1 adult, 2 child>  9:<cabin: 1 economy, 2 premium economy, 3 business, 4 first>  14:1  16:{1:-1}  19:<1 round trip, 2 one way, 3 several cities>
  leg = 2:date  13:{1:1 airport | 3 city, 2:code} (repeated, from)  14:{...} (repeated, to)  5:max stops (optional)
"""
import base64
import urllib.parse


def _varint(n: int) -> bytes:
    n &= (1 << 64) - 1
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _field(num: int, val) -> bytes:
    if isinstance(val, int):
        return _varint(num << 3) + _varint(val)
    data = val.encode() if isinstance(val, str) else val
    return _varint(num << 3 | 2) + _varint(len(data)) + data


def _place(code: str) -> bytes:
    kind = 3 if code.startswith("/m/") else 1
    return _field(1, kind) + _field(2, code)


def _leg(date: str, frm: list, to: list, max_stops=None) -> bytes:
    b = _field(2, date)
    if max_stops is not None:
        b += _field(5, int(max_stops))
    for f in frm:
        b += _field(13, _place(f))
    for t in to:
        b += _field(14, _place(t))
    return b


CABIN = {"economy": 1, "premium": 2, "business": 3, "first": 4}


def tfs(frm: list, to: list, depart: str, ret: str = "", adults: int = 1, max_stops=None, children: int = 0, cabin: str = "economy", back_from: list = ()) -> str:
    """back_from: home from somewhere else than where they flew to."""
    b = _field(1, 28) + _field(2, 2) + _field(3, _leg(depart, frm, to, max_stops))
    if ret:
        b += _field(3, _leg(ret, list(back_from) or to, frm, max_stops))
    for who in [1] * adults + [2] * children:
        b += _field(8, who)
    b += _field(9, CABIN[cabin]) + _field(14, 1) + _field(16, _field(1, -1)) + _field(19, 2 if not ret else 3 if back_from else 1)
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def url(frm, to, depart, ret="", adults=1, max_stops=None, currency="USD", country="", **more) -> str:
    """country: two letters, where they buy; without it Google decides."""
    return "https://www.google.com/travel/flights/search?" + urllib.parse.urlencode(
        {"tfs": tfs(frm, to, depart, ret, adults, max_stops, **more), "hl": "en"} | ({"gl": country} if country else {}) | {"curr": currency})
