"""Build Google Flights search links (the tfs= parameter) from structured fields.

Format decoded from a link made by Google Flights' own form (Dec 2026):
  1:28  2:2  3:leg  3:leg  8:<one per adult = 1>  9:<cabin 1=economy>  14:1  16:{1:-1}  19:<1 round trip, 2 one way>
  leg = 2:date  13:{1:1 airport | 3 city, 2:code} (repeated, from)  14:{...} (repeated, to)  5:max stops (optional)
"""
import base64
import datetime as dt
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


def tfs(frm: list, to: list, depart: str, ret: str = "", adults: int = 1, max_stops=None) -> str:
    b = _field(1, 28) + _field(2, 2) + _field(3, _leg(depart, frm, to, max_stops))
    if ret:
        b += _field(3, _leg(ret, to, frm, max_stops))
    for _ in range(adults):
        b += _field(8, 1)
    b += _field(9, 1) + _field(14, 1) + _field(16, _field(1, -1)) + _field(19, 1 if ret else 2)
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def url(frm, to, depart, ret="", adults=1, max_stops=None, gl="us", curr="USD") -> str:
    return "https://www.google.com/travel/flights/search?" + urllib.parse.urlencode(
        {"tfs": tfs(frm, to, depart, ret, adults, max_stops), "hl": "en", "gl": gl, "curr": curr})


def _fields(b: bytes):
    """(number, value) of what _field() wrote: numbers and texts, nothing else is in these links."""
    i = 0

    def varint() -> int:
        nonlocal i
        n = shift = 0
        while True:
            n, shift, i = n | (b[i] & 0x7F) << shift, shift + 7, i + 1
            if b[i - 1] < 0x80:
                return n

    while i < len(b):
        key = varint()
        n = varint()
        if key & 7 == 2:
            n, i = b[i:i + n], i + n
        if key & 7 not in (0, 2) or i > len(b):
            raise ValueError("not a whole link of Google Flights")
        yield key >> 3, n


def days(link: str) -> list[str]:
    """The day each leg of a Google Flights link leaves: ["2027-03-05", "2027-03-09"]. [] when it can't be read."""
    try:
        t = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)["tfs"][0]
        legs = [leg for n, leg in _fields(base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))) if n == 3]
        return [dt.date.fromisoformat(next(v for n, v in _fields(leg) if n == 2).decode()).isoformat() for leg in legs]
    except (KeyError, IndexError, ValueError, TypeError, AttributeError, StopIteration):
        return []

