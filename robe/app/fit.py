"""What measurements say about a size: lengths as people type them, the size charts of shops as text copied from a website, which size of a chart to take, and why.
Plain functions without a database, a clock or a connection: server.py hands in the numbers and the day. Inside, every length is in cm; what's said is in their unit.
The numbers of a body go nowhere from here but into the sentences that are handed back."""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from typing import NamedTuple

import looks as K

IN = 2.54
FACTOR = {"in": IN, "cm": 1.0, "mm": .1}   # cm for one of it

# ---------------- their measurements ----------------
# in the order they're asked for: key, name, hint, and whether it stays (a length) or changes over the years (a girth)
MEASURES = [dict(zip(("key", "name", "hint", "kind"), m)) for m in (
    ("height", "Height", "Without shoes", "length"),
    ("chest", "Chest", "Around the fullest part, tape level, arms down", "girth"),
    ("shoulders", "Shoulders", "Across the back, from the edge of one shoulder to the other", "length"),
    ("neck", "Neck", "Around the base, one finger under the tape", "girth"),
    ("arm", "Arm", "From the edge of the shoulder to the wrist bone, arm hanging", "length"),
    ("sleeve", "Sleeve", "From the middle of the back of the neck, over the shoulder, to the wrist", "length"),
    ("waist", "Waist", "Around the narrowest part, a little above the navel", "girth"),
    ("low_waist", "Pants waist", "Around where your pants sit", "girth"),
    ("hips", "Hips", "Around the fullest part of the seat", "girth"),
    ("thigh", "Thigh", "Around the fullest part of one thigh", "girth"),
    ("inseam", "Inseam", "From the crotch down the inside of the leg to the floor, without shoes", "length"),
    ("foot", "Foot", "From the heel to the longest toe, standing, the longer foot", "length"))]
KIND = {m["key"]: m["kind"] for m in MEASURES}
CAN = {"height": (100, 240), "chest": (50, 200), "shoulders": (25, 80), "neck": (22, 75), "arm": (35, 100), "sleeve": (45, 130), "waist": (40, 200), "low_waist": (40, 200),
       "hips": (50, 210), "thigh": (25, 120), "inseam": (40, 120), "foot": (16, 38)}   # what a grown-up's can be, in cm: wide, it's there for the wrong unit and a slip of the finger


def measures(sizing: str = "") -> list:
    """MEASURES in the words of somebody who shops in women's sizes: the chest is the bust there."""
    return [m | ({"name": "Bust"} if m["key"] == "chest" and sizing == "women" else {}) for m in MEASURES]


# ---------------- numbers as people and shops write them ----------------
MARKS = str.maketrans({**dict.fromkeys("\u201c\u201d\u201e\u201f", '"'), **dict.fromkeys("\u2018\u2019\u201a\u2032\u00b4`", "'"), **dict.fromkeys("\u2010\u2012\u2013\u2014\u2015\u2212~\u301c", "-"),
                       "\u2044": "/", "\u00d7": "x", "\u2264": "<", "\u2265": ">", **dict.fromkeys("\u200b\u200c\u200d\ufeff\u00ad\u00b9\u00b2\u00b3")})   # (the last ones go: nothing to see, or a footnote)
PART = r"(?:1/2|[123]/4|[1-7]/8|[12]/3)(?!\d)"
NUM = rf"(?:{PART}|\d{{1,3}}(?:\.\d*)?(?: (?:{PART}|\d{{1,2}}/16))?|\.\d+)(?!\d)"   # 36, 36.5, 36 1/2, 8 11/16, 3/4; not a piece of 282930, which is three sizes glued together
UNIT_WORD = r"(?:inch(?:es)?|ins?|cms?|centimet(?:er|re)s?|mm|millimet(?:er|re)s?|zoll|pouces?|pulgadas?|pollici)"
UNIT = rf"(?:\"|{UNIT_WORD}\b\.?)"


def tidy(s) -> str:
    """One kind of quote, dash, fraction, decimal point and space, whatever the website used: 36 1/2" - 38.5"."""
    s = re.sub(r"^\s*[~\uff5e]", "", str(s))                                              # (~85: about 85)
    s = re.sub(r"(\d)\s*([\u00bc-\u00be\u2150-\u215e])", r"\1 \2", s)                      # (a half as a sign of its own)
    s = unicodedata.normalize("NFKC", s.translate(MARKS)).translate(MARKS).replace("''", '"')
    s = re.sub(r"(?<![\d.-])(\d{1,2})-([1-9]\d?/(?:2|4|8|16))(?![\d/])", r"\1 \2", s)       # 28-3/4 is 28 3/4
    return re.sub(r"(?<![\d,.])(\d{1,3}),(\d{1,2})(?![\d,])", r"\1.\2", s)                  # 77,3 is 77.3, and 30,32,34 a list


def _number(s: str) -> float:
    """36 1/2 -> 36.5"""
    whole, _, part = s.strip().rpartition(" ") if "/" in s else (s, "", "")
    a, b = part.split("/") if part else (0, 1)
    return float(whole or 0) + int(a) / int(b)


def _unit(mark: str) -> str:
    m = (mark or "").strip(" .").lower()
    return "" if not m else "cm" if m[0] == "c" else "mm" if m[0] == "m" else "in"


def length(text, unit: str = "in", key: str = "") -> float:
    """A measurement as somebody types it, in cm: "28 3/4", "28.8", "28,8", 5'9", "5 ft 9", "175 cm", "1,75 m". A number alone is in their unit (a foot in cm, however they count).
    ValueError, with a sentence that says what's expected, when it's no length or can't be one."""
    text = "" if text is None else str(text).strip()
    s, name = " ".join(tidy(text).lower().split()), next((m["name"] for m in MEASURES if m["key"] == key), "The length")
    ft = re.fullmatch(rf"(\d{{1,2}}) ?(?:'|ft\.?|feet|foot)(?: ?({NUM}) ?(?:\"|in(?:ch(?:es)?)?\.?)?)?", s) or key == "height" and unit == "in" and re.fullmatch(rf"([3-8]) ({NUM})", s)
    if ft:
        return _checked((int(ft[1]) * 12 + (_number(ft[2]) if ft[2] else 0)) * IN, "in", key, name)
    m = re.fullmatch(rf"({NUM}) ?({UNIT}|m|met(?:er|re)s?)?", s)
    if not m:
        like = "5'9\" or 175 cm" if key == "height" else "27 or 26.5" if key == "foot" else "28.5 or 28 3/4" if unit == "in" else "72.5"
        raise ValueError(f"{name}: \u201c{text[:40]}\u201d isn't a length. Type it like {like}." if text else f"{name}: type it like {like}.")
    n, mark = _number(m[1]), m[2] or ""
    if re.fullmatch(r"m|met.*", mark) or not mark and key == "height" and unit == "cm" and n < 3:
        return _checked(n * 100, "cm", key, name)
    u = _unit(mark) or ("cm" if key == "foot" and (unit == "cm" or n >= 16) else unit)
    return _checked(n * FACTOR[u], u, key, name, 0 if mark else n)


def _checked(cm: float, unit: str, key: str, name: str, bare: float = 0) -> float:
    """cm, when that can be a grown-up's. bare: the number they typed without a unit: maybe it's in the other one."""
    lo, hi = CAN.get(key, (.5, 300))
    if lo <= cm <= hi:
        return round(cm, 2)
    other = "cm" if unit == "in" else "in"
    round_ = lambda x: say(x, unit, key) if key == "height" and unit == "in" else f"{round(x / FACTOR[unit])}"
    ask = f" Is that in {'inches' if other == 'in' else 'centimeters'}?" if bare and lo <= bare * FACTOR[other] <= hi else ""
    said = say(cm, unit, key) if key != "foot" else f"{_tenth(cm / FACTOR[unit])} {unit}"
    raise ValueError(f"{name}: {said} can't be right. It takes {round_(lo)} to {round_(hi)}{'' if key == 'height' and unit == 'in' else ' ' + unit}.{ask}")


def _tenth(x: float) -> str:
    return f"{math.floor(x * 10 + .5) / 10:g}"


def say(cm: float, unit: str = "in", key: str = "") -> str:
    """38.5 in, 97.8 cm; a height in feet and inches, a foot in cm for everybody."""
    if key == "height" and unit == "in":
        n = math.floor(cm / IN * 2 + .5) / 2
        return f"{int(n // 12)}\u2032 {n % 12:g}\u2033"
    return f"{_tenth(cm / IN)} in" if unit == "in" and key != "foot" else f"{_tenth(cm)} cm"


def span(x, unit: str = "in", key: str = "") -> str:
    """[96.5, 101.6] -> "38 to 40 in"; "up to 36 in", "46 in or more" for an open end."""
    lo, hi = x if isinstance(x, (list, tuple)) else (x, x)
    if lo is None or hi is None:
        return "" if lo is hi else f"up to {say(hi, unit, key)}" if lo is None else f"{say(lo, unit, key)} or more"
    a, b = say(lo, unit, key), say(hi, unit, key)
    return a if a == b else f"{a} to {b}" if key == "height" and unit == "in" else f"{a.rsplit(' ', 1)[0]} to {b}"


def old(key: str, at: str, today: str) -> bool:
    """A girth from more than a year ago: measure again. (The lengths of a grown-up stay.)"""
    return KIND.get(key) == "girth" and bool(at) and bool(today) and at[:10] < f"{int(today[:4]) - 1}{today[4:10]}"


# ---------------- one cell of a chart ----------------
EMPTY = {"", "-", "--", "---", "/", ".", "n/a", "na", "n.a", "tbc", "tbd", "none"}
UNDER, OVER = r"<|^-|(?:up ?)?to|under|below|less than|max(?:imum)?\.?|until|bis(?: zu)?|jusqu'?a", r">|over|above|from|more than|min(?:imum)?\.?|ab"
SPAN = re.compile(rf"(?:(?P<under>{UNDER})|(?P<over>{OVER}))?\s*(?P<a>{NUM})\s*(?P<unit>{UNIT})?(?:\s*(?:-+|to|bis|a)\s*(?P<b>{NUM})\s*(?P<unit_b>{UNIT})?)?"
                  rf"\s*(?:(?P<more>\+|-(?=\s*$)|plus\b|(?:(?:and|or|&) )?(?:up(?:wards)?|over|above|more|larger|taller|longer)\b)|(?P<less>max\b\.?|(?:and|or|&) (?:under|below|less|smaller|shorter)\b))?\s*(?P<unit_c>{UNIT})?")
FEET = re.compile(rf"(?<![\d.])([3-7]) ?(?:'|(?:ft|feet|foot)(?![a-z])\.?) ?(?:(\d{{1,2}}(?:\.\d+)?(?: {PART})?)(?!\d) ?(?:\"|in\b\.?|inch(?:es)?\b)?)?")
BETWEEN = re.compile(r"(?:[\s/(),;|=]|\b(?:or|and)\b)+")


@lru_cache(8192)
def values(cell: str) -> tuple | None:
    """What the numbers in a cell say, once for each unit they're given in: ((from, to, unit), ...). "36-38 in / 91-97 cm", "38 (97)", "< 84" is (None, 84), "46+" (46, None), "34" and "36" below each other (34, 36).
    () when it's empty, None when it can't be read."""
    s = re.sub(r"\([^\d()]*\)|\b(?:approx(?:imately)?|circa|ca|about)\b\.?|[*\u2020]", " ", tidy(cell).lower())
    s = re.sub(r"(?<![\d./])(\d{1,2})([1357])/([248])(?![\d/])", lambda m: f"{m[1]} {m[2]}/{m[3]}" if m[2] < m[3] else m[0], s).strip()   # (131/2: a small half sticks to its number)
    if s in EMPTY:
        return ()
    s = FEET.sub(lambda m: f"{int(m[1]) * 12 + (_number(m[2]) if m[2] else 0):g}\" ", s)
    out, at = [], 0
    while at < len(s):
        gap = BETWEEN.match(s, at)
        if gap:
            at = gap.end()
            continue
        m = SPAN.match(s, at)
        if not m or m.end() < len(s) and (s[m.end() - 1] + s[m.end()]).isalnum():
            return None
        at, a, b = m.end(), _number(m["a"]), _number(m["b"]) if m["b"] else None
        lo, hi = (a, None) if m["more"] else (a, b) if b is not None else (None, a) if m["under"] or m["less"] else (a, None) if m["over"] else (a, a)
        unit, was = _unit(m["unit"]) or _unit(m["unit_b"]) or _unit(m["unit_c"]), out[-1] if out else None
        if not was:
            out.append((lo, hi, unit))
            continue
        more = (lo if hi is None else hi) / ((was[0] if was[1] is None else was[1]) or 1)
        if 1 <= more <= 1.45 and None not in (was[0], hi) and (not unit or unit == was[2] or not was[2]):
            out[-1] = (was[0], hi, was[2] or unit)                              # "34 36", "30 / 32", "28, 29, 30": from the first to the last
        elif unit and was[2] and unit != was[2]:
            out.append((lo, hi, unit))
        elif abs(more / IN - 1) < .08 or abs(more * IN - 1) < .08:              # the same in the other unit
            first, second = ("in", "cm") if more > 1 else ("cm", "in")
            out[-1] = (was[0], was[1], was[2] or first)
            out.append((lo, hi, unit or second))
        else:
            return None
    return tuple(out)


def rng(text, unit: str = "", key: str = "") -> list | None:
    """[from, to] in cm out of one cell of a chart, None for an open end ("up to 36" is [None, 91.44]); None when it says nothing. unit: the one to take when the cell has both, and what a number without one is in."""
    v = values(str("" if text is None else text))
    if not v:
        return None
    lo, hi, u = next((x for x in v if x[2] == unit), v[0])
    f = FACTOR[u or unit or ("cm" if (lo if hi is None else hi) * IN > ABLE.get(key, (0, 130))[1] else "in")]
    return [None if x is None else round(x * f, 2) for x in (lo, hi)]


# the names of sizes: letters, numbers, both, two of them, with a country in front or a length behind: "2X-Large", "8 S", "16W", "W30 / L32", "15.5 - 32/33", "36 2/3", "EUR 34", "XS/S", "One Size"
COUNTRY = r"us|usa|uk|gb|eu|eur|euro|europe(?:an)?|intl?|international|it|italy|italian|fr|france|french|de|germany|german|jp|jpn|japan(?:ese)?|cn|chn|china|kr|korean?|aus?|australian?|nz|ca|can|canada"
LETTERS = r"(?:p/?)?(?:(?:extra[ -]?){1,3}|(?:\d{1,2}|x{1,5})?x?[ -]?)(?:small|medium|large|sm|med|md|lg|s|m|l)t?|\d{1,2}x|x{1,3}|ss|ll"
COUNT = r"\d{1,3}(?:\.\d{1,2})?(?: [12]/[23])?(?:\+|\")? ?(?:[a-z]|xl|reg(?:ular)?|short|long|tall|petite|plus)?"
ONE = r"(?:standard ?/ ?)?one[ -]?size(?: (?:plus|fits (?:all|most)))?|o/?s|osfa|free(?: ?size)?|f|uni(?:size)?|tu|plus|standard|one|two|three|four|five|six|seven|eight|nine|ten"
A_NAME = rf"(?:(?:(?:{COUNTRY}|w|l)\.? ?|(?:(?:wo)?men'?s|size) )?(?:{LETTERS}|{COUNT})(?: (?:us|uk|eu))?|{ONE})(?: 1/2)?"
NAME = re.compile(rf"{A_NAME}(?: ?(?:/|-|x|,| ) ?(?:{A_NAME}|r|reg(?:ular)?|short|long|tall|petite|big)){{0,4}}", re.I)


@lru_cache(8192)
def size_name(cell: str) -> tuple | None:
    """(a size as the shop prints it, what stands in brackets behind it): ("XS", "0/2"); None when it's no size."""
    raw = " ".join(str(cell).split()).strip(" *:")
    name = re.sub(r"(?i)^size (?=\S)", "", " ".join(re.sub(r"\([^()]*\)", " ", raw).split()))
    if re.fullmatch(r"(?=.*(?:\"|\d/[248]))(?:2[4-9]|[3-9]\d|1\d\d)[ \d./\"]*- ?\d.*|(?:2[4-9]|[3-9]\d) [1-7]/[48]", tidy(name)):            # (34" - 35.5", 30 1/2-32 or 37 1/4 is a measure)
        return None
    v = re.fullmatch(r"(\d+(?:\.\d+)?) ?- ?(\d+(?:\.\d+)?)", tidy(name))
    if v and "." in name and float(v[1]) >= 24 and float(v[2]) - float(v[1]) >= 1:            # (so is 29.5-30.5; 41.5-42 is a shoe)
        return None
    inside = [x.strip() for x in re.findall(r"\(([^()]*)\)", raw)]
    return (name, ", ".join(x for x in inside if x and not re.fullmatch(UNIT, x, re.I))) if 0 < len(name) < 40 and NAME.fullmatch(" ".join(tidy(name).split())) else None


# ---------------- the headings ----------------
# what's measured, by the word that comes first in a heading (the longest, when two begin there). "": measured as well, but of no use here
ENGLISH = {
    "": r"under ?bust|under ?arm|arm ?holes?|muscle|biceps?|upper arm|elbow|wrist|\bcuffs?\b|sleeve (?:inseam|opening|hem|width)|neck (?:drop|width|depth|opening)|(?:front|back) neck|collar (?:height|depth|width|stand)|neck ?line|"
        r"(?:back|rear) rise|drop waist|(?:high|upper) hip|knee|calf|ankle|crotch|gusset|step depth|(?:last|foot|front|back) width|foot (?:width|circumference)|insole|(?:heel|shaft|boot|leg|front|back) height|shaft|\bvents?\b|slit|hood|"
        r"\bhead\b|\bhat\b|\bcups?\b|\bband\b|weight|\bage\b|\bmodel|available|verf\u00fcgbar|torso|string|\bhand\b|finger|diameter|"
        r"^(?:jeans?|chino|pants?|trousers?)\b[ /\w]*\b(?:width|length)|waist to (?:floor|knee|ankle|crotch)|across back(?! shoulder)|cross back|pockets?\b",
    "length": r"(?:shoulders?|neck|collar|hps|cb) to (?:hem|bottom)|(?:body|front|back|full|total|garment|shirt|jacket|coat|dress|gown|skirt|tee|cent(?:er|re) back|cb|outer leg) ?length|\bout(?:er )?(?:seam|leg|side leg)\b|side seam|\blength|^\W*\d?\s*total\W*$",
    "reach": r"\barms?\b|\bsleeves?\b", "arm": r"shoulders? to (?:cuffs?|wrists?)", "sleeve": r"(?:neck|cent(?:er|re) back|cb) to (?:cuffs?|wrists?)|(?:cb|cent(?:er|re) back) sleeve",
    "chest": r"chest|\bbust|breast|pit[ -]to[ -]pit|armpit to armpit|\bp2p\b|\bptp\b", "waist": r"\bwaist(?!coat)|\bwasit", "hips": r"\bhips?\b|\bseat\b", "thigh": r"thigh|upper leg", "neck": r"\bneck\b|collar",
    "shoulders": r"across (?:the )?(?:back )?shoulders?|shoulder", "inseam": r"\bin(?:ner |side |[ -])?seam|\bin(?:ner |side )leg|leg length|^\W*legs?\W*$", "rise": r"front rise|\brise\b", "hem": r"\bhem\b|leg opening|(?:bottom|hem) opening|\bsweep\b",
    "height": r"body ?height|\bheight\b|\bstature\b|\bbodylength\b", "foot": r"foot ?length|length of (?:the |your )?f(?:oo|ee)t|heel[ -]to[ -]toe|^\W*(?:your )?f(?:oo|ee)t\W*(?:$|\(|cm\b|mm\b|in\b|inch)"}
ABROAD = {   # the same in German, French, Spanish, Italian, Dutch, Japanese and Korean
    "chest": r"brust|poitrine|\bpecho\b|\bpetto\b|torace|\bborst|胸|身幅|가슴", "waist": r"taille|bund(?:umfang|weite)|cintura|\bvita\b|ウエスト|허리", "hips": r"hüft|hanches|\bbassin\b|cadera|fianchi|\bheup|ヒップ|엉덩이", "thigh": r"oberschenkel|cuisse|\bmuslo|coscia|わたり|もも|허벅지",
    "neck": r"\bhals|kragen|encolure|\bcuello|\bcollo\b|首|衿|목", "shoulders": r"schulter|épaules?|hombros?|spalle|schouder|肩|어깨", "reach": r"ärmel|manches?\b|\bmangas?\b|maniche?\b|\bmouw|袖丈|소매", "sleeve": r"裄",
    "inseam": r"schrittlänge|innenbein|(?:longueur )?(?:de l'|d')?entrejambe|entrepierna|cavallo|股下|안기장", "rise": r"股上|밑위", "hem": r"\bsaum|裾|밑단", "height": r"körper(?:höhe|größe)|estatura|altezza|身長", "foot": r"fußlänge|longueur (?:du |de )?pied|largo del pie|足長",
    "length": r"(?:\b|gesamt|rücken)länge|longueur|\blargo\b|lunghezza|着丈|総丈|총장|총길이|총기장"}
MEANS = [(k, re.compile("|".join(x for x in (rx, ABROAD.get(k)) if x), re.I)) for k, rx in ENGLISH.items()]
CHOOSE = r"\b(?:choose|buy|order|pick|select|wählen|choisi\w*|elig\w+|scegli\w*)\b"          # ("Choose waist size": the names of the sizes, no waist)
SIZES = r"\bsizes?\b|gr(?:ö|oe)(?:ß|ss)en?\b|\btallas?\b|\btagli[ae]\b|\bmaat\b|\bpointure|サイズ|사이즈"
WAYS = re.compile(rf"^\W*(?:{COUNTRY}|russian?|south korea|mexic(?:o|an)|poland|sweden|denmark|austria|switzerland|spain|brazil|united \w+|alpha|numeric|number|letters?|label|equivalent|s/m/l|(?:wo)?men'?s?|unisex|kids?)\b", re.I)            # other ways to name a size
WIDTH = re.compile(rf"^\W*\d?\W*(?:(?:body|garment|flat|half) )?width\W*(?:\(.*\)|(?:laid )?flat|{UNIT_WORD})?\W*$", re.I)                      # nothing but "width": of the chest, or of the waistband when it's pants
FLAT, WIDE = re.compile(r"\b1/2\b|\bhalf\b|\bflat\b|pit[ -]to[ -]pit|armpit|\bp2p\b|\bptp\b|단면", re.I), re.compile(r"\bwidth\b|\bacross\b|breite|幅|너비", re.I)
YOURS = re.compile(r"\byours?\b|\bto fit\b|\bfits\b|recommend|\bbody measure|\bnude\b|\bihre?r?\b", re.I)
THEIRS = re.compile(r"garment|\bproduct\b|\bitem\b|finished|kleidungsstück", re.I)
SLACK, PULLED = re.compile(r"\brelaxed\b|\bunstretched\b|\bat rest\b", re.I), re.compile(r"\bstretch(?:ed)?\b|\bextended\b", re.I)          # an elastic waistband, twice: only clothes have that
LEGS = re.compile(r"\b(?:(ex(?:tra)?)[ .-]*)?(short|petite|long|tall)\b", re.I)                                                          # pants in several lengths, a column for each
FEMALE, MALE = re.compile(r"\b(?:wom[ae]n'?s?'?|ladies'?|female|damen|femmes?|w)\b", re.I), re.compile(r"\b(?:m[ae]n'?s?'?|gents'?|male|herren|hommes?|m)\b", re.I)
PIECE = re.compile(r"\b(?:shirt|jacket|pants?|trousers?|jeans|dress|coat|tee|top|hose)\s+(?:chest|bust|waist|hips?|thigh|shoulders?|taille|hüfte|oberschenkel)\b", re.I)


class Head(NamedTuple):
    key: str      # chest, waist, ...; "reach" is a sleeve that doesn't say where it starts, "width" one of the chest or of a waistband; "" what's of no use here
    whose: str    # "body", "garment", "piece" ("Shirt chest": the shirt's when "your chest" stands beside it), or "" when it doesn't say
    unit: str
    flat: int     # 2: it says that it's half of the way around, 1: a width, 0
    upto: bool    # "(up to)": the column has no lower ends
    words: str    # the heading without its unit


def whose(text: str) -> str:
    """"men" or "women" when a heading or a title says one of them: "US Men", "Women's US", "US W"; "" when it says neither, or both."""
    s = tidy(text or "")
    a, b = bool(MALE.search(s)), bool(FEMALE.search(s))
    return "" if a == b else "men" if a else "women"


def unit_said(s: str) -> str:
    """The unit a heading names, the first of two in "(inches/cm)": "in", "cm", "mm" or "". Not the inch in "1 inch below the armhole"."""
    m = re.search(rf"(?<![\d\"] )(?<![\d\"/])(?:\b(inch(?:es)?|ins)\b|\((in)\b|\b(in)\.?\)?\W*$|\b(cms?|centimet(?:er|re)s?)\b|\b(mm|millimet(?:er|re)s?)\b)(?! (?:below|from|above|down))", s, re.I)
    return "" if not m else "in" if m[1] or m[2] or m[3] else "cm" if m[4] else "mm"


@lru_cache(4096)
def head(text: str) -> Head | None:
    """What a heading says about its numbers; None when it's nothing that is measured on a body or on clothes."""
    s = re.sub(r"^(\d)(?=[^\W\d])", r"\1 ", " ".join(tidy(text).split()))      # ("1Chest": the number of a drawing sticks to it)
    if re.match(rf"\W*(?:{SIZES})", s, re.I) or re.search(CHOOSE, s, re.I):
        return None
    first = min(((m.start(), -len(m[0]), k) for k, rx in MEANS for m in [rx.search(s)] if m), default=None)
    key = first[2] if first else "width" if WIDTH.match(s) else None
    if key is None:
        return None
    if key == "reach":
        key = "sleeve" if re.search(r"cent(?:er|re) back|\bcb\b|from (?:the )?(?:neck|collar)", s, re.I) else "arm" if re.search(r"shoulder|\bcap\b", s, re.I) else key
    words = " ".join(re.sub(rf"\( *(?:{UNIT_WORD}\.?[ /]*)+\)|\b{UNIT_WORD}\.?$", " ", s, flags=re.I).split())
    return Head(key, "body" if YOURS.search(s) else "garment" if THEIRS.search(s) else "piece" if PIECE.search(s) else "", unit_said(s), 2 if FLAT.search(s) else 1 if WIDE.search(s) else 0, bool(re.search(r"\bup ?to\b|maxim", s, re.I)), words or s)


@lru_cache(4096)
def naming(text: str) -> int:
    """How much a heading looks like the one of the sizes themselves: 3 it says size, 2 a country or "Alpha", 1 there's none, 0 it's something else."""
    s = tidy(text or "").strip()
    return 0 if head(s) else 3 if re.search(f"{SIZES}|{CHOOSE}", s, re.I) else 2 if WAYS.search(s) else 1 if not s else 0


def country(text: str) -> str:
    """"us", "uk", "eu", "jp" ... for the heading of a column with the sizes of a country, else ""."""
    m = re.search(rf"\b({COUNTRY})\b", tidy(text or ""), re.I)
    w = m[1].lower()[:2] if m else ""
    return {"gb": "uk", "ch": "cn", "ja": "jp", "ge": "de", "in": ""}.get(w, w)


@lru_cache(8192)
def wordy(cell: str) -> bool:
    """Words like a heading has them: neither a number nor a size, and no "90-120 lbs" or "Short: 30"."""
    s = tidy(cell).strip()
    if not re.search(r"[^\W\d_]{2}", s) or s.lower() in EMPTY or size_name(cell) or values(cell):
        return False
    h = head(cell)
    return bool(h and (h.key or not s[0].isdigit())) or not re.search(r"\d", s)


# ---------------- what a table says ----------------
# in cm: what can be (anything else is a slip of the shop, or our own), and what most are (to tell inches from cm)
ABLE = {"chest": (60, 200), "waist": (48, 190), "hips": (62, 205), "thigh": (36, 120), "neck": (28, 66), "shoulders": (28, 80), "arm": (3, 92), "sleeve": (25, 125), "inseam": (2, 112), "rise": (10, 62), "hem": (8, 200), "height": (120, 220), "length": (20, 165), "foot": (8, 42)}
MOSTLY = {"chest": (74, 150), "waist": (56, 150), "hips": (80, 165), "thigh": (44, 90), "neck": (32, 52), "shoulders": (34, 62), "arm": (15, 100), "sleeve": (30, 100), "inseam": (60, 95), "rise": (18, 45), "hem": (14, 150), "height": (150, 205), "length": (45, 160), "foot": (20, 33)}
HALF = {"chest": 70, "hips": 70, "waist": 52, "thigh": 44}   # around the body. A single number below this goes around no grown-up and none of their clothes: the piece was measured lying flat
# how two measures compare in the charts of shops, with some room on both sides: anything else, and two columns were mixed up
COMPARE = (("chest", "waist", .84, 1.7), ("hips", "waist", .88, 2.6), ("chest", "hips", .45, 1.35), ("thigh", "hips", .45, .75), ("thigh", "waist", .5, .95), ("neck", "chest", .3, .52), ("shoulders", "chest", .3, .6), ("height", "chest", 1.15, 2.4), ("sleeve", "arm", 1.1, 2.4))
OF_BODY = re.compile(r"\bbody measure|your (?:own )?(?:body )?measure|measure your|measure yourself|to fit\b", re.I)
OF_CLOTHES = re.compile(r"garment measure|product measure|item measure|item size|(?:laid|lying|measured|lay)\b.{0,30}\bflat|flat measure|measured? (?:on|of) the garment|garments? (?:itself|themselves)|actual measure", re.I)
CHILDREN = "This is a chart for children: there's nothing in it for you."
BY_HAND = "Type the chart by hand, a line for each size."
MIXED = f"The headings and the numbers don't belong together. {BY_HAND}"
BREAKS = f"The sizes and the numbers don't line up: there's a cell too many or too few somewhere. {BY_HAND}"
APART = f"The numbers don't go up with the sizes, so nobody can tell which belong together. {BY_HAND}"
TAKES = "It takes the chest, the waist, the hips or another measure of the body or the clothes."
ONLY_HEIGHTS = f"This table only has heights. {TAKES}"


def _mid(x) -> float:
    return x[1] if x[0] is None else x[0] if x[1] is None else (x[0] + x[1]) / 2


def _median(v: list) -> float:
    return sorted(v)[len(v) // 2] if v else 0


class Col:
    """A column with numbers: what it measures, and the numbers in cm once its unit is known."""

    def __init__(self, heading: str, cells: list, unit: str, h: Head | None = None):
        self.head, self.cells, self.key, self.cm, self.flat = h or head(heading), cells, "", [], False
        self.v = [next((x for x in v if x[2] == unit), v[0]) if v else v for v in map(values, cells)]   # in the unit they asked for, else in the one that stands first; (): empty, None: can't be read
        self.mark = next((x[2] for x in self.v if x and x[2]), "")                                    # the unit in the cells
        self.unit = self.mark or (self.head.unit if self.head else "")

    def measure(self, unit: str) -> None:
        self.unit = self.unit or unit
        self.cm = [x and [None if v is None else v * FACTOR[x[2] or self.unit] for v in x[:2]] or None for x in self.v]
        if self.head.upto:
            self.cm = [c and [None, c[0] if c[1] is None else c[1]] for c in self.cm]

    @property
    def mids(self) -> list:
        return [_mid(c) for c in self.cm if c]

    @property
    def low(self) -> float:
        """Its smallest number. One that's far below the others ("3" among them) is a slip."""
        v = self.mids
        least = .6 * _median(v)
        return min((x for x in v if x >= least), default=0)

    @property
    def spans(self) -> bool:
        """Mostly "38 to 40", not one number: for a body, that's how shops write it. Clothes are what they are."""
        return sum(c[0] != c[1] for c in self.cm if c) * 2 > len(self.mids)

    def likely(self, f: float, pants: bool) -> float:
        """How well its numbers fit what it measures in a unit (f: cm for one of it)."""
        key, n = {"reach": "arm", "width": "waist" if pants else "chest"}.get(self.head.key, self.head.key), 0.0
        inside = lambda r, lo, hi: r[0] <= lo and hi <= r[1]
        for x in filter(None, self.v):
            lo, hi, half = (x[1] if x[0] is None else x[0]) * f, (x[0] if x[1] is None else x[1]) * f, x[0] == x[1] and key in HALF
            n += 1 if inside(MOSTLY[key], lo, hi) else .6 if half and lo < HALF[key] and inside(MOSTLY[key], 2 * lo, 2 * hi) else .5 if inside(ABLE[key], lo, hi) else -1
        return n


class Table(NamedTuple):
    """A table as it was found, before anybody knows what its numbers mean."""
    start: int           # its first line, the one with the headings
    end: int             # the line behind it
    names: list          # the text of each size
    cols: list           # [(heading, [a cell for each size])]
    corner: str = ""     # the heading of the sizes
    odd: tuple = ()      # lines that don't fit: (heading, how many cells)
    lost: tuple = ()     # sentences about lines that belong to it and can't be used
    minus: float = 0     # what this way to see it leaves to be desired


def _one_unit(t: Table, unit: str) -> Table:
    """A table that has every size twice, in inches and below it in cm: only the lines in the one that counts."""
    if len(t.names) < 4 or t.names[::2] != t.names[1::2]:
        return t
    q = _median([_mid(b[0]) / _mid(a[0]) for h, cells in t.cols if head(h) and head(h).key for a, b in zip(map(values, cells[::2]), map(values, cells[1::2])) if a and b and _mid(a[0])])
    if abs(q / IN - 1) > .06 and abs(q * IN - 1) > .06:
        return t
    both = ("in", "cm") if q > 1 else ("cm", "in")
    n = int(unit == both[1])
    return t._replace(names=t.names[n::2], cols=[(f"{h} ({both[n]})" if head(h) and not unit_said(h) else h, cells[n::2]) for h, cells in t.cols])


def _first_cut(t: Table) -> tuple:
    """The table up to where its sizes start again (another cut), and whether they do. Two lines of one size in a row are one size."""
    seen: list = []
    for n, x in enumerate(t.names):
        s = size_name(x)[0].lower()
        if s in seen[:-1]:
            return t._replace(names=t.names[:n], cols=[(h, cells[:n]) for h, cells in t.cols]), True
        seen += [s] * (s not in seen[-1:])
    return t, False


def _read(t: Table, said: list, unit: str, type: str) -> tuple:
    """What a table says: (how good that looks, the chart or None, what they should know about it, whether it's in the unit they asked for). said: the lines around it, the nearest first."""
    t, more = _first_cut(_one_unit(t, unit))
    cols = [Col(h, cells, unit) for h, cells in t.cols]
    use = [c for c in cols if c.head and c.head.key and any(c.v)]
    shoes = type == "shoes" or type in ("", "all") and any(c.head.key == "foot" for c in use)
    if shoes:
        use = _foot(t, unit)
    if any(re.match(r"\W*age\b", h, re.I) for h, _ in t.cols):
        return 0, None, [CHILDREN], False
    count = [float(m[0]) for x in t.names for m in [re.match(r"\d+(\.\d+)?", tidy(size_name(x)[0]))] if m]
    if len(count) == len(t.names) and sum(b < a for a, b in zip(count, count[1:])) * 4 > len(count):       # (sizes go up: these are two columns in one)
        return 0, None, [], False
    if not use:
        return 0, None, [], False
    # the unit: from the cells, the headings, what's said around it; else the one in which the numbers make sense
    stated = bool(unit) and unit in {c.unit for c in use}
    if unit and not stated:
        for c in use:
            c.unit = c.mark or unit
    pants = type == "pants"
    sure = lambda u: sum(c.likely(FACTOR[u], pants) for c in use if not c.unit)
    whole = unit if stated else use[0].unit or next((u for u in (unit_said(t.corner), *map(_unit_of_line, said)) if u and sure(u) >= 0), "") or max(("in", "cm", "mm") if shoes else ("in", "cm"), key=sure)
    for c in use:
        c.measure(whole)
    _keys(use, type, shoes)
    if any(c.key == "height" and c.low < 140 for c in use):
        return 0, None, [CHILDREN], False
    _lying_flat(use, t.names)
    kind = _kind(use, shoes, " ".join(said))
    n, picked, tell = _pick(use, unit, t.names)
    if n < 0:
        return n, None, tell, False
    rows = _rows_of(t, cols, use, picked, shoes)
    if more:
        tell.append("There's more than one cut in this table. Only the first one was read.")
    if not set(picked) - {"height"} or not any(set(r) - {"size", "also", *SIZES_OF} for r in rows):
        return 0, None, [ONLY_HEIGHTS] if picked else tell, False
    lost = 0 if shoes else sum(bool(re.fullmatch(rf"\W*{UNIT_WORD}\W*", h, re.I)) for h, _ in t.cols)      # (a column that's only called "cm": a heading went missing)
    tell += [*t.lost[:2], f"{len(t.lost) - 2} more lines are left out as well."] if len(t.lost) > 3 else t.lost
    tell += [f"The cells under \u201c{c.head.words}\u201d can't be read, so they're left out." for c in cols if c.head and c.head.key and not any(c.v) and None in c.v]
    chart = {"unit": "cm" if whole == "mm" else whole, "kind": kind, "type": "shoes" if shoes else type or _type(picked), "rows": rows, "measures": list(picked)}
    return n - 3 * len(t.odd) - 2 * lost - t.minus, chart, tell, stated


def _unit_of_line(s: str) -> str:
    """The unit a line of text names for a whole chart, or "" when it names both or none: "All measurements in cm", not "the model is 185 cm tall"."""
    s = tidy(s)
    cm, inch = re.search(r"(?<!\d)(?<!\d )\b(?:cms?|centimet(?:er|re)s?)\b", s, re.I), re.search(r"(?<!\d)(?<!\d )\binch(?:es)?\b|\(in\)", s, re.I)
    return "cm" if cm and not inch else "in" if inch and not cm else ""


def _foot(t: Table, unit: str) -> list:
    """Shoes: the one column with the length of the foot. One that says so, else one that's only called "CM", "Inches" or "Length", else the Japanese size, which is that length too."""
    best = []
    for i, (h, cells) in enumerate(t.cols):
        s = tidy(h).strip().lower()
        n = 3 if head(h) and head(h).key == "foot" else 2 if re.fullmatch(rf"\(?(?:{UNIT_WORD}|length)\.?\)?(?: ?/ ?\w+)?(?: ?\({UNIT_WORD}\.?\))?", s) else 1 if country(h) in ("jp", "cn") or re.search(r"\bmondo|\bmp\b", s) else 0
        c = Col(h, cells, unit, Head("foot", "body", unit_said(h), 0, False, " ".join(h.split())))
        if n and any(c.v):
            best.append((n, bool(unit) and c.unit == unit, -i, c))
    return [max(best, key=lambda x: x[:3])[3]] if best else []


def _keys(use: list, type: str, shoes: bool) -> None:
    """What each column measures, now that its numbers are known."""
    plain = {c.head.key for c in use}
    pants = type == "pants" or type in ("", "all") and bool(plain & {"inseam", "rise", "thigh"}) and not plain & {"chest", "shoulders", "reach", "arm", "sleeve"}
    for c in use:
        k, mid = c.head.key, _median(c.mids)
        if k == "reach" or k == "arm" and mid > 78:         # (where it starts isn't said: no arm is that long from the shoulder)
            k = "sleeve" if mid >= 72 else "arm"
        elif k == "width":
            k = "waist" if pants else "chest"
        elif k == "length" and c.spans and mid > 140:       # ("Length 170-176 cm" is how tall you are)
            k = "height"
        elif k == "height" and mid < 100:
            k = "length" if mid > 40 else ""
        elif k == "length" and pants and "inseam" not in plain and 60 < mid < 92:
            k = "inseam"
        c.key = k


def _flat_plus(use: list, names: list) -> None:
    """Large sizes that were measured flat, without a word about it: 28 in is no chest of a 1X. Told by the names, or by a length beside it: a shirt is much wider all the way around than it's long."""
    c, long = (next((c for c in use if c.key == k and c.mids and not c.spans), None) for k in ("chest", "length"))
    if not c or c.flat or c.head.upto or c.head.whose == "body" or re.search(r"\baround\b", c.head.words, re.I):
        return
    plus = re.match(r"(?i)[1-9]\d?x|xx+l|extra extra", (size_name(names[0]) or ("",))[0])
    if plus and c.low < (min(95, 1.3 * long.low) if long else 78) or long and 55 <= long.low <= 85 and c.low < 1.06 * long.low and not any(x.key in ("hips", "inseam") for x in use):
        c.flat = True
        for x in use:              # (what else goes around the same piece)
            x.flat = x.flat or x.key in ("waist", "hips") and not x.spans and 0 < x.low < 1.24 * c.low


def _lying_flat(use: list, names: list) -> None:
    """A piece that was measured lying flat: its widths count double. A column is judged by its smallest number, and one with ranges (they're of a body) only when it's far too small for one."""
    for c in use:
        if c.key in HALF and c.mids and not c.head.upto and not re.search(r"\baround\b", c.head.words, re.I):
            c.flat = c.low < 56 and c.head.flat > 0 if c.spans else c.low < max(HALF[c.key], (0, 80, 95)[c.head.flat])
    waist = next((c.low for c in use if c.key == "waist" and c.mids and not c.flat), 0)
    for c in use:
        if c.flat and c.key == "chest" and not c.head.flat and waist and 60 < c.low and c.low * 2 > waist * 1.9:      # (a tight dress of 69 cm beside a waist of 62: that's all the way around)
            c.flat = False
    _flat_plus(use, names)
    rest = next((c for c in use if c.key == "waist" and SLACK.search(c.head.words)), None)
    for c in use:
        c.flat = rest.flat if rest and c.key == "waist" and PULLED.search(c.head.words) else c.flat          # (pulled wide it's still as flat as at rest)
        if c.flat:
            c.cm = [x and [None if v is None else v * 2 for v in x] for x in c.cm]


def _kind(use: list, shoes: bool, near: str) -> str:
    """"body" or "garment"; and each column gets the name it has in such a chart."""
    yours, theirs = bool(OF_BODY.search(near)), bool(OF_CLOTHES.search(near))
    elastic = any(SLACK.search(c.head.words) or PULLED.search(c.head.words) for c in use)
    whose = {id(c): "garment" if elastic and c.head.whose != "body" else c.head.whose if c.head.whose != "piece" else "garment" if any(x.key == c.key and x.head.whose != "piece" for x in use) else "" for c in use}
    own = [c for c in use if whose[id(c)] != "garment"]
    around = [c for c in own if c.key in HALF]
    if shoes or any(whose[id(c)] == "body" for c in own):
        body = True
    elif any(c.flat for c in own) or not own:
        body = False
    elif yours != theirs:
        body = yours
    elif around and len(own) < len(use) or any(c.spans for c in own if c.key in (*HALF, "neck", "height", "inseam", "sleeve")) or any(c.key == "height" for c in own):
        body = True         # ("Chest" beside "Garment chest", or "38 to 40")
    else:
        body = not any(c.key in ("length", "rise", "hem", "shoulders") for c in own)
    for c in use:
        k, w = c.key, whose[id(c)]
        mine = k in ("height", "foot", "neck") or w == "body" or w != "garment" and (body or k in HALF and c.spans) and not c.flat
        if k in ("length", "rise", "hem") or k in ("inseam", "arm") and _median(c.mids) < 45:       # (shorts, short sleeves)
            mine = False
        c.key = k and ("" if mine else "g_") + k
    return "body" if body else "garment"


def _slips(cm: list) -> set:
    """The places of numbers that don't go with those around them: "3" between 31 and 32."""
    v, out = [(n, _mid(x)) for n, x in enumerate(cm) if x], set()
    up = _climb([x for _, x in v], [1] * len(v))
    ladder = [i for i in range(len(v)) if i in up]          # (behind "S/M" and "One Size" a 2X goes on where XL stopped)
    for i, (n, x) in enumerate(v):
        way = ladder if i in up else [*range(len(v))]
        k = way.index(i)
        near = [v[j][1] for j in way[max(0, k - 2):k] + way[k + 1:k + 3]]
        if len(near) > 1 and max(near) < 1.4 * min(near) and not .72 * min(near) < x < 1.38 * max(near):
            out.add(n)
    return out


def _base(k: str) -> str:
    """What's measured, of the key of a column: "inseam" for "g_inseam_long"."""
    return k.removeprefix("g_").split("_")[0]


def _pick(use: list, unit: str, names: list) -> tuple:
    """(how good it looks, {measure: its column}, what to tell them). The first column of a measure counts ("regular" before "tall", inches before centimeters), or the one in the unit they asked for; numbers that can't be are left out."""
    good, bad, pick, tell = 0.0, 0.0, {}, []
    legs = [(c, LEGS.search(c.head.words)) for c in use if c.key in ("inseam", "g_inseam")]
    if len({m and m[0].lower() for _, m in legs}) > 1:          # ("Short inseam", "Regular inseam", "Long inseam": each stays, the regular one under the plain name)
        for c, m in legs:
            c.key = c.key if not m else "" if m[1] else f"{c.key}_{m[2].lower()}"
    for c in use:
        k, was = c.key, pick.get(c.key)
        if not k:
            continue
        if was and c.unit != was.unit:                  # the same in the other unit has to say the same
            q = [_mid(b) / _mid(a) for a, b in zip(was.cm, c.cm) if a and b and _mid(a)]
            good += 0 if not q else 2 if abs(_median(q) - 1) < .13 else -9           # (some shops write the size of jeans there: 32 beside 91 cm)
        if was and c.unit == was.unit and k == "g_waist" and SLACK.search(was.head.words) and PULLED.search(c.head.words):
            was.cm = [[a[0], b[1]] if a and b and None not in (a[0], b[1]) and a[0] <= b[1] else a for a, b in zip(was.cm, c.cm)]        # (a waistband that gives, from relaxed to stretched)
        elif not was or unit and c.unit == unit != was.unit or c.unit == was.unit and re.search(r"\bregular\b", c.head.words, re.I) and re.search(r"\b(?:short|petite|tall|long)\b", was.head.words, re.I):
            pick[k] = c
        elif c.unit == was.unit and c.head.words.lower() == was.head.words.lower() and all(not a or not b or None not in (a[0], b[1]) and a[0] <= b[1] < 1.35 * a[0] for a, b in zip(was.cm, c.cm)):
            was.cm = [[a[0], b[1]] if a and b else a or b for a, b in zip(was.cm, c.cm)]       # (one heading over two columns: from, to)
    for k, c in list(pick.items()):
        lo, hi = ABLE[_base(k)]
        slips = _slips(c.cm)
        off = [n for n, x in enumerate(c.cm) if c.v[n] is None or n in slips or x and (None not in x and x[0] > x[1] or any(v is not None and not lo <= v <= hi for v in x))]
        have = sum(v != () for v in c.v)
        bad += len(off) - .75 * sum(c.v[n] is None for n in off)          # (numbers that can't be are a sign that the columns are mixed up; words in a cell aren't)
        if len(off) * 2 >= have:
            tell.append(f"The numbers under \u201c{c.head.words}\u201d can't be right, so they're left out." if any(c.v[n] for n in off) else f"The cells under \u201c{c.head.words}\u201d can't be read, so they're left out.")
            del pick[k]
            continue
        good += sum(min(n, 3) for n in Counter(names[n].lower() for n, v in enumerate(c.v) if v != () and n not in off).values())           # (a size over six lines is none)
        for n in off:
            c.cm[n] = None
        if len(off) > 3:
            tell.append(f"{len(off)} of the {have} numbers under \u201c{c.head.words}\u201d can't be right, so they're left out.")
        else:
            tell += [f"{size_name(names[n])[0]}: \u201c{' '.join(c.cells[n].split())}\u201d under \u201c{c.head.words}\u201d can't be right, so it's left out." for n in off]
    # what goes around the body grows with the size: if it doesn't, the numbers and the sizes are out of step
    ways = []
    for k, c in pick.items():
        v = [(re.sub(r"(?<=\d)\D.*", "", size_name(n)[0]), _mid(x)) for n, x in zip(names, c.cm) if x]       # (30 x 30 and 30 x 32 have one waist)
        if k.removeprefix("g_") in HALF and len({n for n, _ in v}) > 3:
            ways.append(sum((b[1] > a[1]) - (b[1] < a[1]) for a, b in zip(v, v[1:])))
    if 0 in ways or len({w > 0 for w in ways}) > 1:
        return -1, {}, [APART]
    if bad * 3 > good + 3:
        return -1, {}, tell
    ratio = lambda a, b: _median([_mid(x) / _mid(y) for x, y in zip(pick[a].cm, pick[b].cm) if x and y and _mid(y)]) if a in pick and b in pick else 0
    odd = [q for a, b, lo, hi in COMPARE for g in ("", "g_") for q in [ratio(g + a, g + b)] if q and not lo <= q <= hi] + [q for k in HALF for q in [ratio(f"g_{k}", k)] if q and not .88 <= q <= 1.5]
    odd += [1 for a in pick for b in pick if a < b and pick[a].unit != pick[b].unit and all(abs(_mid(x) / _mid(y) - 1) < .025 for x, y in zip(pick[a].cm, pick[b].cm) if x and y)]        # (one measure in inches and in cm, under two headings)
    if odd:
        return -1, {}, [MIXED]
    return good - 2 * bad + .2 * len(pick), pick, tell


def _rows_of(t: Table, cols: list, use: list, picked: dict, shoes: bool) -> list:
    """The rows of a chart: {"size", "also", measure: [from, to]}. A size over several lines goes from the smallest to the largest number."""
    rows: list = []
    also: list = []
    others = [(h, [size_name(x) for x in cells], *_land(h)) for c, (h, cells) in zip(cols, t.cols) if not c.head and any(map(size_name, cells)) and not any(x.cells is cells for x in picked.values())]
    lands = [(t.corner, list(map(size_name, t.names)), *_land(t.corner)), *others] if shoes else []
    if shoes and not any(x[2] == "us" for x in lands):         # ("Men" and "Women" side by side, a size and a half apart: that's how the US counts)
        two = [next((x for x in lands if x[2:] == ("", w)), None) for w in ("men", "women")]
        by = [b[0] - a[0] for m, w in zip(two[0][1], two[1][1]) if m and w for a, b in [(_shoe(m[0]), _shoe(w[0]))] if a and b] if all(two) else []
        if by and .9 < _median(by) < 2.1:
            lands, others = ([(h, names, "us" if x in two else land, w) for x in l for h, names, land, w in [x]] for l in (lands, others))
    for n, x in enumerate(t.names):
        name, inside = size_name(x)
        if not rows or rows[-1]["size"].lower() != name.lower():
            rows.append({"size": name, "also": ""})
            also.append({"": [inside]} if inside else {})
        row, here = rows[-1], also[-1]
        for k, c in picked.items():
            if c.cm[n]:
                a, b = row.get(k, c.cm[n]), [None if v is None else round(v, 2) for v in c.cm[n]]
                row[k] = [None if None in (a[0], b[0]) else min(a[0], b[0]), None if None in (a[1], b[1]) else max(a[1], b[1])] if k in row else b
        for _h, names, land, w in lands:         # shoes: their number in the US, the UK and Europe; "us_men" and "us_women" when the heading says whose
            k = f"{land}_{w}" if w else land
            v = land in LANDS and k not in row and names[n] and _shoe(names[n][0])
            if v:
                row[k] = v
        for h, names, land, w in others:
            k = f"{land}_{w}" if w else land
            if names[n] and not (shoes and k in row and row[k] == _shoe(names[n][0])):
                word = land.upper() or " ".join(re.sub(rf"(?i)\W*(?:{SIZES}|clothing|numeric|alpha|numbers?|letters?|label|equivalent)\W*", " ", h).split()).lower()
                here.setdefault(word, []).append(names[n][0])
    for land in LANDS:              # ("US" beside "US Women's" is the men's)
        said = [w for w in ("men", "women") if any(f"{land}_{w}" in r for r in rows)]
        if len(said) == 1 and any(land in r for r in rows):
            for r in rows:
                if land in r:
                    r[f"{land}_{'women' if said == ['men'] else 'men'}"] = r.pop(land)
    for row, here in zip(rows, also):
        row["also"] = ", ".join(dict.fromkeys(f"{w} {'/'.join(dict.fromkeys(v))}".strip() for w, v in list(here.items())[:4]))       # "0/2", "EU 36/38, UK 8/10"
    return rows


LANDS = ("us", "uk", "eu")          # where shoe sizes are told apart. A chart can have "us_men" and "us_women" for one of them
SIZES_OF = (*LANDS, *(f"{k}_{w}" for k in LANDS for w in ("men", "women")))


def _land(h: str) -> tuple:
    """(the country, whose sizes) of a heading: ("us", "women") for "US W"."""
    return country(h), whose(h)


def for_who(chart: dict, sizing: str = "") -> dict:
    """A chart of shoes with columns for men and for women, as one of them reads it: "us" is their own number, and so is the name of a size that was the other one's. Whose it is says the chart, else `sizing`;
    when nobody said, a size has both names, "M 7.5 / W 9". Any other chart stays as it is."""
    rows = json.loads(chart["rows"]) if isinstance(chart.get("rows"), str) else chart.get("rows") or []
    has = {k for r in rows for k in r if k in SIZES_OF and "_" in k}
    if not has:
        return chart
    side, rows = next((w for w in (chart.get("who"), sizing) if w in ("men", "women")), ""), [dict(r) for r in rows]
    for land in LANDS:
        men, women = f"{land}_men", f"{land}_women"
        named = [k for k in (men, women) if all(r[k] == _shoe(r["size"]) for r in rows if k in r) and sum(k in r for r in rows) * 2 > len(rows)]         # the column that the sizes are called by
        mine = side and f"{land}_{side}" or len({men, women} & has) == 1 and (men if men in has else women) or ""
        for r in rows:
            if mine in has:
                x = r.get(mine)
                r["size"] = _count(x) if x and named and named != [mine] else r["size"]
                kept = [(land if k == mine else k, v) for k, v in r.items() if k not in (men, women) or k == mine]          # (the column stays where the shop has it)
                r.clear()
                r.update(kept)
            elif not side and named and men in r and women in r:
                r["size"] = f"M {_count(r[men])} / W {_count(r[women])}"
    return chart | {"rows": rows}


US_LINE = {"men": 22, "women": 20.5}   # the length of a foot in inches is (US size + this) / 3, as shoe shops measure it


def odd_shoes(chart: dict) -> str:
    """Why a chart of shoes can't be right, or "". Brands differ by half a size or a whole one: many give a US 8 for men 26 to 26.5 cm, by the measuring board it's 25.4. A men's chart with 24.1 cm there is
    the women's table under the wrong name, or an invented one, and whoever goes by it buys shoes three sizes too large."""
    side = chart.get("who")
    if side not in US_LINE or chart.get("type") != "shoes":
        return ""
    v = [(_mid(us), _mid(r["foot"])) for r in for_who(chart).get("rows") or [] for us in [r.get("us")] if us and r.get("foot") and 4 <= _mid(us) <= 16]
    away = lambda w: _median([cm - (us + US_LINE[w]) / 3 * IN for us, cm in v])
    if len(v) < 3 or -.8 <= away(side) <= 2:
        return ""
    other = "women" if side == "men" else "men"
    us, cm = min(v, key=lambda x: abs(x[0] - 8.5))
    usual = (us + US_LINE[side]) / 3 * IN + .5
    looks = f" It looks like a {other}'s table." if -.8 <= away(other) <= 1.2 else ""
    return f"This can't be a {side}'s chart: it gives US {_count([us, us])} to a foot of {_tenth(cm)} cm, and for {side} that size is usually around {_tenth(usual)} cm.{looks}"


def _shoe(name: str) -> list | None:
    """The number in the name of a shoe size: "4.5 M" is [4.5, 4.5], "36 2/3" [36.67, 36.67], "8 - 8.5" [8, 8.5]."""
    v = values(re.sub(r"[a-z]+", " ", tidy(name), flags=re.I))
    return [round(x, 2) for x in v[0][:2]] if v and None not in v[0][:2] and v[0][0] <= v[0][1] < 70 else None


def _type(measures) -> str:
    """What a chart is for, by what it measures."""
    m = set(map(_base, measures))
    return "tops" if m & {"chest", "shoulders", "arm", "sleeve", "neck"} and not m & {"hips", "inseam"} else "pants" if m & {"waist", "hips", "inseam", "thigh", "rise"} and "chest" not in m else "all"


# ---------------- finding the tables in a text ----------------
def _row(L: list, i: int, w: int, broken: bool = False) -> tuple:
    """The row that starts in line i of a table with w columns, and the line behind it. A line break inside a cell goes on with that cell. broken: its first cell is a heading, that may run over two lines."""
    row, j = list(L[i]), i + 1
    while j < len(L) and any(L[j]):
        n, m, first = len(row), len(L[j]), L[j][0]
        lone = m == 1 and not wordy(first) and values(first) is not None                     # one number more: it belongs to the last cell
        start = n == 1 and (len(row[0]) < 40 if broken else not wordy(row[0]) and not wordy(first))
        if not (lone and w - 1 <= n <= w or n + m - 1 <= w and (start or lone or 1 < n < w and 1 < m < w - 1)):
            break
        row, j = [*row[:-1], f"{row[-1]}\n{first}", *L[j][1:]], j + 1
    if len(row) == w - 1 and "\n" in row[-1]:       # (the tab in front of a cell that holds several lines gets lost)
        row = [*row[:-1], *row[-1].split("\n", 1)]
    return row, j


def _next(L: list, i: int, w: int) -> tuple:
    """The next w cells from line i on where every cell is a line of its own, and the line behind them."""
    row, j = [], i
    while len(row) < w and j < len(L):
        row, j = [*row, *(L[j] if len(L[j]) == 1 else filter(None, L[j]))], j + 1
    return row, j


def _is_unit(cell: str) -> bool:
    return bool(re.fullmatch(rf"\(?{UNIT_WORD}\.?\)?", tidy(cell).strip(), re.I))


def _glue(rows: list) -> list:
    """Lines whose cells are broken over them, as one line: the last cell of one goes on in the first of the next."""
    cells = list(rows[0])
    for r in rows[1:]:
        cells = [*cells[:-1], f"{cells[-1]} {r[0]}".strip(), *r[1:]]
    return cells


def _fold(cells: list) -> list:
    """Pieces of headings, one a line, as whole headings: what says nothing by itself goes to the one before it. BUST, CM, INCHES, one below the other, are two columns."""
    out: list = []
    for c in cells:
        was = out[-1] if out else ""
        if was and _is_unit(c) and unit_said(was) and head(was):
            out.append(f"{was.rsplit(' ', 1)[0]} {c}")
        elif was and (_is_unit(c) or c[0] == "(" or not head(was) and not naming(was)):
            out[-1] += f" {c}"
        else:
            out.append(c)
    return out


def _headings(T: list, fits) -> list:
    """The lines above a table as one line of headings, in every way that could be meant: [(their first line, headings)]. T: [(line, cells)]; fits(how many headings there are): whether that would do."""
    out, seen = [], set()
    for a in range(len(T) - 1, -1, -1):
        rows = [r for _, r in T[a:]]
        flat = lambda x: [c for r in x for c in r if c]
        ways = [_glue(rows), flat(rows), _fold(flat(rows))]
        for m in range(1, len(rows)):           # two lines of headings: "Chest", "Waist" and below them "Inches", "CM", "Inches", "CM"
            for top, low in ((_glue(rows[:m]), _glue(rows[m:])), (flat(rows[:m]), flat(rows[m:]))):
                n, k = len(top), len(low)
                if k > 2 and n and naming(low[0]) and not (k - 1) % n and fits(k):       # (the empty corner above "Size" left no trace)
                    ways.append([low[0], *(f"{top[x // ((k - 1) // n)]} {c}" for x, c in enumerate(low[1:]))])
                for j in range(1, n):           # j of the upper ones have k below them, side by side
                    if k > 1 and not k % j and fits(n - j + k):
                        ways += [[*top[:i], *(f"{top[i + x * j // k]} {c}" for x, c in enumerate(low)), *top[i + j:]] for i in range(n - j, 0, -1)]
        title = next((r[0] for _, r in reversed(T[:a]) if len(r) == 1 and head(r[0])), "")
        for w in ways:
            if title and any(map(unit_said, w)) and not any(map(head, w)):       # "To fit chest size" over the whole table, and only "Inches" and "CM" in it
                w = [f"{title} {c}" if unit_said(c) else c for c in w]
            if fits(len(w)) and (T[a][0], *w) not in seen:
                seen.add((T[a][0], *w))
                out.append((T[a][0], w))
    return out


def _clumsy(H: list, unused: list) -> float:
    """What a reading of the headings leaves to be desired: some say nothing, two in one, a line of the table's head that isn't used."""
    again = lambda s: any(len(re.findall(rf"\b{w}s?\b", s, re.I)) > 1 for w in ("length", "width", "size", "chest", "waist", "hip", "thigh", "bust"))
    twice = lambda s: again(s) or len({k for k, rx in MEANS if k in (*HALF, "inseam", "foot", "reach") and rx.search(s)}) > 1 or bool(re.search(r"(?i)\blength\b.*\b(?:chest|waist|hips?|width)\b", s))
    each = lambda h: .3 * (not head(h) and naming(h) < 2) + .5 * bool(re.search(r"\w.*\)\s*[^\W\d]{3}", h)) + 4 * twice(re.sub(r"\(.*?\)", " ", h))
    return sum(map(each, H)) + 3 * sum(len(r) > 1 for r in unused)


def _down(L: list, s: int, left: list) -> list:
    """The tables with the sizes down the side whose first row is line s. left: [how many more ways to see one may be tried]."""
    if any(map(wordy, L[s])) or not any(L[s]):
        return []
    T, i = [], s - 1
    title = lambda r: any(map(wordy, r)) and not any(map(values, r)) or T and all(not re.search(r"\w", c) or unit_said(c) for c in r)
    while i >= 0 and len(T) < 14 and (not any(L[i]) or title(L[i])):
        T = [(i, L[i]), *T] if any(L[i]) else T
        i -= 1
    if not T:
        return []
    ends = next((k for k in range(s + 1, min(s + 30, len(L))) if len(L[k]) > 1 and naming(L[k][0]) == 3 and not size_name(L[k][0])), s + 30)          # (the headings of the next table: how wide that one is says nothing about this one)
    wide = [len(r) for r in L[s:ends] if any(r) and not any(map(wordy, r))]
    out, ways = [], {}
    for w in (max(wide), max(set(wide), key=lambda x: (wide.count(x), x))):                # (the widest and the most frequent: one line may have a cell too many)
        even = w > 2 and sum(x >= w - 1 for x in wide) * 2 >= len(wide)                    # every row is a line; else they're broken over several, and only the headings tell how wide it is
        ways.setdefault(w if even else 0, (w, even))
    for w, even in ways.values():
        for a, H in _headings(T, (lambda n: n in (w, w - 1)) if even else (lambda n: 0 < n < 30)):
            if any(h and h.key for h in map(head, H)) or any(map(naming, H)):
                wider = [H[0], "", *H[1:]] if naming(H[0]) else ["", *H]                   # one heading less than columns: "Size" stands over two, or the corner is empty and left no trace
                for G in (H if len(H) == w else wider,) if even else (H, wider):
                    for blocks in (False,) if even else (True,) if w == 1 else (False, True):
                        left[0] -= 1
                        if left[0] < 0:
                            return out
                        t = _side(L, s, a, G, blocks)
                        if t and (G is H or not t.cols or (_more_names(t.cols[0][1]) if naming(H[0]) else "" not in [h for h, _ in t.cols])):
                            out.append(t._replace(minus=_clumsy(G, [r for k, r in T if k < a])))
    return out


def _letters(cell: str) -> bool:
    return any(c.isalpha() for c in cell)


def _sized(cell: str) -> bool:
    """A size with a letter in its name: "M" or "16W", no number that could be a measure as well."""
    name = size_name(cell)
    return bool(name) and _letters(name[0])


def _numbers(name: str) -> tuple:
    """The numbers in the name of a size, to see that they go up: (30, 32) for "30x32"."""
    return tuple(map(float, re.findall(r"\d+(?:\.\d+)?", tidy(name))))


def _even(names: list) -> bool:
    """Whether numbers can be sizes, one below the other: they go up, in steps of about the same size, and none is a 88.25."""
    v = [_numbers(x) for x in names]
    steps = [b[0] - a[0] for a, b in zip(v, v[1:]) if a and b]
    return all(v) and all(a < b for a, b in zip(v, v[1:])) and max(steps, default=0) <= 4 * max(1, _median(steps)) and not any(x[0] % .5 or x[0] > 60 and x[0] % 1 for x in v)


def _more_names(cells: list) -> bool:
    """Whether the column beside the sizes has sizes too, under one heading with them ("XS" and "0-2"). Else a heading is missing, and all numbers would move by a column."""
    return all(size_name(c) for c in cells if c) and (any(map(_sized, cells)) or any(v[0][0] is not None and v[0][0] < 20 for v in map(values, cells) if v) and not any("." in c for c in cells))


def _in_lines(L: list, s: int, H: list, what: list, spans: bool) -> tuple:
    """(the rows from line s on, with a cell for each of the headings H; how many cells the lines have that don't fit; what's said about them; the line behind the table). what: the columns with numbers.
    spans: a line with one cell less belongs to the size above it, whose cell spans several rows: a copy keeps no trace of that. It gets "" for its size."""
    w, rows, odd, lost, k, end, miss = len(H), [], [], [], s, s, 0
    while k < len(L) and w > 1 and miss < 8 and len(rows) < MOST_ROWS:
        if not any(L[k]):
            k += 1
            continue
        if rows and (sum(map(wordy, L[k])) > 1 or len(L[k]) > 1 and naming(L[k][0]) == 3 and not size_name(L[k][0])):       # the headings of the next table
            break
        r, k = _row(L, k, w)
        if spans and len(r) == w - 1 and not wordy(r[0]):
            r = ["", *r]
        short = "" if any(map(any, L[k:k + 2])) else _short(rows, r, H, what)
        if short:
            lost.append(short)
            r += [""] * (w - len(r))
        if len(r) == w and (not any(wordy(r[i]) for i in what) or size_name(r[0]) and any(values(r[i]) for i in what)):
            rows.append(r)
            end, miss = k, 0
        else:
            lost += [_left("doesn't match the headings", r)] * (_belongs(r) or len(r) == w and _sized(r[0]))
            odd += [("", len(r))] * (len(r) > 1 and not any(map(wordy, r)))
            miss += 8 if len(r[0]) > 60 else 1       # (a sentence: the table is over)
    return rows, odd, lost, end


def _in_blocks(L: list, s: int, H: list, what: list) -> tuple:
    """The same where every cell is a line of its own. Only their order tells what belongs together there: sizes with letters show where a cell is missing, and numbers alone have to add up."""
    w, rows, odd, lost, k, end = len(H), [], [], [], s, s
    while k < len(L) and w > 1 and len(rows) < MOST_ROWS:
        if not L[k]:
            k += 1
            continue
        named, gap = bool(rows) and _sized(rows[0][0]), not any(map(any, L[k - 2:k]))
        r, e = _next(L, k, w)
        if rows and gap and _letters(rows[0][0]) and not _letters(r[0]):              # nothing in front of it for two lines: the size above goes on
            r, e = _next(L, k, w - 1)
            r = ["", *r]
        elif named and rows[-1][0] and values(r[0]):         # a number where the next size should be: the row above has one too many
            while k < len(L) and not any(_sized(c) or wordy(c) for c in L[k]):
                rows[-1], k = [*rows[-1], *L[k]], k + 1
            lost.append(_left("doesn't match the headings", rows.pop()))
            odd.append(("", w + 1))
            continue
        m = next((m for m in what if 0 < m < len(r) and _sized(r[m]) and _sized(r[0]) and not (rows and _sized(rows[0][m]))), 0)
        if m:                    # the next size already: a cell is missing in this one
            r, k = _next(L, k, m)
            lost.append(_left("doesn't match the headings", r))
            odd.append(("", m))
            continue
        short = named and _short(rows, r, H, what)
        if short:
            lost.append(short)
            r += [""] * (w - len(r))
        if len(r) != w or any(map(wordy, r)) or rows and r[0] and _letters(r[0]) != _letters(rows[0][0]):          # the end
            if rows and values(r[0]) and not named:          # (numbers are left over, and nobody can tell where one went missing)
                return [], [], [BREAKS], end
            lost += [_left("doesn't match the headings", r)] * _belongs(r)
            break
        rows.append(r)
        k = end = e
    return rows, odd, lost, end


def _left(why: str, cells: list) -> str:
    """"This line has no size, so it's left out: ..."."""
    s = " ".join(" ".join(cells).split())
    return f"This line {why}, so it's left out: \u201c{s if len(s) < 64 else s[:60].rstrip() + ' ...'}\u201d."


def _belongs(r: list) -> bool:
    """Whether a line that doesn't fit looks like one of the table: a size with numbers, a size alone, or only numbers. (Then they should know.)"""
    name = size_name(r[0])
    return len(" ".join(r)) < 200 and bool(name and any(re.search(r"\d", c) for c in r[1:]) or len(r) > 1 and all(map(values, r)) or len(r) < 2 and _sized(r[0]) and not re.fullmatch(ONE, name[0], re.I))


def _short(rows: list, r: list, H: list, what: list) -> str:
    """For the last line of a copy that ends with its last number: what to say about the cells it lacks. "" when it isn't one: when its numbers aren't a little larger than those above them, a cell is missing further left."""
    if not rows or not 2 < len(r) < len(H) or any(map(wordy, r)):
        return ""
    two = [(values(rows[-1][i]), values(r[i])) for i in what if i < len(r)]
    ok = all(not a or not b or _mid(a[0]) <= _mid(b[0]) <= 1.17 * _mid(a[0]) for a, b in two)
    return f"The last line is shorter than the others: there's nothing for {r[0]} under \u201c{' '.join(H[len(r)].split())}\u201d." if ok else ""


def _side(L: list, s: int, a: int, H: list, blocks: bool) -> Table | None:
    """The rows from line s on under these headings (which start in line a), as a table."""
    french = lambda i: not blocks and i < len(L[s]) and _sized(L[s][i]) and values(L[s][i]) is None          # (S under "Taille": in French that's the size as well)
    what = [i for i, h in enumerate(H) if head(h) and not french(i)]
    nothing = Table(a, s, [], [], lost=(BREAKS,)) if any(h and h.key for h in map(head, H)) else None
    rows, odd, lost, end = _in_blocks(L, s, H, what) if blocks else _in_lines(L, s, H, what, True)
    if lost == [BREAKS]:
        return nothing
    if any(sum(_sized(r[i]) for r in rows) * 2 > len(rows) for i in what):           # (sizes where the numbers should be: the cells have moved)
        return None
    # lines that go on with the size above them: not when only a few sizes have them, or when they start with a size themselves. Then a cell is missing there
    on, several = [r for r in rows if not r[0]], sum(bool(a[0]) and not b[0] for a, b in zip(rows, rows[1:]))
    apart = bool(on) and (several * 3 < max(len(rows) - len(on), 4) or any(_sized(r[0]) for r in rows) and any(_sized(r[1]) for r in on) and not any(r[0] and _sized(r[1]) for r in rows))
    if apart and not blocks:
        rows, odd, lost, end = _in_lines(L, s, H, what, False)
    if len(rows) < 1 + blocks:
        return None
    # cells with several lines come in every row: a single one is a line of its own, without a size
    broken = [(r, i) for r in rows for i in what if "\n" in r[i] and head(H[i]).key and all(map(values, r[i].split("\n")))]
    for r, i in broken if len(broken) * 3 < max(len(rows), 4) else []:
        r[i], *more = r[i].split("\n")
        lost.append(_left("has no size", more))
    at = _names_at(rows, H, what, blocks)
    if at is None:              # they stand in a list of their own above it, as many as there are rows
        there, i = [], a - 1
        while i >= 0 and len(there) <= len(rows) and (not any(L[i]) or len(L[i]) == 1 and size_name(L[i][0])):
            there = [L[i][0], *there] if any(L[i]) else there
            i -= 1
        there, a = (there, i + 1) if len(there) == len(rows) else ([""] * len(rows), a)
    else:
        there = []
        for r in rows:
            *before, c = r[at].split("\n")
            there.append(c if size_name(c) else there[-1] if there and not c and not apart else "")
            lost += [_left("has no size", [x]) if values(x) else f"{size_name(x)[0]} has no numbers, so it's left out." for x in before if size_name(c) and (values(x) or _sized(x))]
    if blocks and not any(map(_sized, there)) and not _even(there):          # (a cell too many or too few, and all behind it has moved)
        return nothing
    kept = [n for n, x in enumerate(there) if x]
    lost += [_left("has no size", r) for r, x in zip(rows, there) if kept and not x and any(re.search(r"\d", r[i]) for i in what)]
    return Table(a, end, [there[n] for n in kept], [(h, [rows[n][i] for n in kept or range(len(rows))]) for i, h in enumerate(H) if i != at], H[at] if at is not None else "", tuple(odd), tuple(lost))


def _names_at(rows: list, H: list, what: list, blocks: bool) -> int | None:
    """Which column has the sizes: the one whose heading says so, the first of several. None when there isn't any."""
    names = lambda i: [size_name(r[i].split("\n")[-1]) for r in rows]
    full = lambda i: all(n or not r[i] for n, r in zip(names(i), rows))
    most = lambda i: sum(map(bool, names(i))) >= max(1, .6 * sum(bool(r[i]) for r in rows))
    can = [i for i in range(len(H)) if i not in what and most(i) and (_letters("".join(r[i] for r in rows if size_name(r[i]))) or naming(H[i]) > blocks)]          # (numbers alone need a heading that says size, or none)
    return max(can, key=lambda i: (naming(H[i]), full(i), -i), default=None)


def _across(L: list, i: int) -> list:
    """The tables with the sizes across the top, in line i (or starting there, when every cell is a line of its own)."""
    row, out, ways = L[i], [], []
    above = next((L[k] for k in range(i - 1, max(-1, i - 4), -1) if any(L[k])), [])
    if len(row) > 1 and len(above) in (len(row), len(row) + 1) and naming(above[0]) == 3 and naming(row[0]) < 2 and all(size_name(x) for x in above[1:] if x):
        return []            # (the sizes stand above it: this is a line without a heading)
    if len(row) > 1:         # with a corner, or without: an empty one leaves no trace
        ways = [(c, n, i, i + 1) for c, n in ((row[0], row[1:]), ("", row)) if (naming(c) == 3 or len(n) > 1) and any(n) and all(size_name(x) for x in n if x) and not (head(c) and any(map(values, n)))]
    elif row and size_name(row[0]):
        corner = above[0] if len(above) == 1 else ""
        j, n = i, []
        while j < len(L) and len(n) < 60 and (not any(L[j]) or len(L[j]) == 1 and size_name(L[j][0])):
            n += L[j] if any(L[j]) else []
            j += 1
        ways = [(corner, n, i, j)] if 2 < len(n) < 60 and (naming(corner) or wordy(corner)) and not size_name(corner) and not head(corner) else []
    top = i > 0 and L[i - 1] and (i < 2 or len(L[i - 2]) != len(row))
    first = above if top and len(above) == len(row) > 2 and naming(row[0]) > 1 and (head(above[0]) or _is_unit(above[0])) and all(map(values, above[1:])) else []          # (the table starts with a measure, and the sizes come second)
    for corner, names, a, j in ways:
        w = len(names) + 1
        for blocks in (False, True) if any(len(r) == 1 for r in L[j:j + 6]) else (False,):
            cols, odd, lost, k, end, miss = [(first[0], first[1:])] if first and w == len(first) else [], [], [], j, j, 0
            while k < len(L) and miss < 4:
                if not L[k] or not blocks and not any(L[k]):
                    k += 1
                    continue
                r, e = _run(L, k, w) if blocks else _row(L, k, w, True)
                bare = r[1:] if len(r) == w and not r[0] else r if len(r) == w - 1 and not wordy(r[0]) and not blocks else []
                if bare and cols and _twins(cols[-1][1], bare):
                    r = [cols[-1][0], *bare]           # its heading spans two lines: the same measure in the other unit
                elif any(map(values, bare)) and [x.lower() for x in bare] != [x.lower() for x in names]:
                    lost.append(_left("has no heading", bare))
                if len(r) == w and [x.lower() for x in r[1:]] == [x.lower() for x in names]:
                    break                           # the sizes again: the next table
                if len(r) == w and wordy(r[0].split("\n")[-1]) and (not any(map(wordy, r[1:])) or head(r[0]) and any(map(values, r[1:]))):
                    cols.append((" ".join(r[0].split()), r[1:]))
                    end, miss = e, 0
                elif len(r) > 1 and head(r[0]) and any(map(values, r[1:])):
                    odd.append((" ".join(r[0].split()), len(r) - 1))
                    lost += [f"\u201c{odd[-1][0]}\u201d has {len(r) - 1} number{'s' * (len(r) > 2)} for {w - 1} sizes, so it's left out."] * bool(head(r[0]).key)
                    miss = 0
                else:
                    miss += 4 if blocks else 1
                    odd += [("", len(r))] * (len(r) > 1 and not any(map(wordy, r)))
                k = e
            if cols or odd:
                kept = [n for n, x in enumerate(names) if x]
                lost += ["A column without a size is left out."] * any(values(c[n]) for _, c in cols for n, x in enumerate(names) if not x)
                out.append(Table(a, end if cols else k, [names[n] for n in kept], [(h, [c[n] for n in kept]) for h, c in cols], corner, tuple(odd), tuple(lost)))
    return out


def _run(L: list, k: int, w: int) -> tuple:
    """Every cell a line: a heading with all the numbers behind it, and the line behind them. Twice as many as there are sizes can be the same in the other unit: then it's the first half."""
    row, j = _next(L, k, w)
    if len(row) == w and head(row[0]) and any(map(wordy, row[1:])) and not any(map(head, row[1:])) and any(map(values, row[1:])):          # ("see below" instead of one of the numbers)
        return row, j
    row, j = [c for c in L[k] if c], k + 1
    while j < len(L) and len(row) < 3 * w and not any(map(wordy, L[j])):
        row, j = [*row, *(c for c in L[j] if c)], j + 1
    return (row[:w], j) if _twins(row[1:w], row[w:]) else (row, j)


def _twins(a: list, b: list) -> bool:
    """Whether two lines of cells say the same, one in inches and one in centimeters."""
    two = [(x[0], y[0]) for x, y in zip(map(values, a), map(values, b)) if x and y and _mid(x[0])]
    q = [_mid(y) / _mid(x) for x, y in two if not x[2] or x[2] != y[2]]
    return len(a) == len(b) and len(q) == len(two) and bool(q) and all(abs(x / IN - 1) < .035 or abs(x * IN - 1) < .035 for x in q)


def _typed(line: str) -> list:
    """A line typed with nothing but single spaces, as cells: "S 35-37 29-31", "Size Chest Pants waist", "M: chest 38-40, waist 32-34" (the words come along, _pairs() puts them on top)."""
    s = re.sub(rf"(?<=\d) +(?={UNIT_WORD}\b)", "", re.sub(r"\s*([-/])\s*(?=[\d(])", r"\1", tidy(line)), flags=re.I)
    words = re.findall(r"\([^()]*\)|[^\s,;:=]+", s)
    whole = lambda w: bool(head(w) or naming(w) > 1 or size_name(w))
    series = lambda a, b="": bool(values(a) and values(b)) and .8 < _mid(values(b)[0]) / (_mid(values(a)[0]) or 1) < 1.25
    out, n = [], 0
    while n < len(words):
        w, was = words[n], out[-1] if out else ""
        if re.search(r"\d(?:\"| ?in| ?cm)?$", was) and re.fullmatch(r"(?i)and|or|&|max\.?|plus|up|upwards", w) and words[n + 1:n + 2] != ["to"] or re.search(r"(?i)\d.* (?:and|or|&)$", was):
            out[-1] = f"{was} {w}"          # "46 and up", "34 or less", "34 max"
        elif re.search(r"\d", w) and not size_name(w) or re.fullmatch(rf"\d.*|(?i:{UNDER}|{OVER}|to)", w):           # a number, with what belongs to it: "up to 36", "36 1/2 in (92 cm)", "38 to 40"
            joins = was and (w[0] == "(" or re.fullmatch(rf"{PART}\"?(?:-.*)?", w) and re.fullmatch(r"(?:.*[-\s])?\d{1,3}", was) or re.search(rf"(?i)(?:^|[\s\d\"])to$|^(?:{UNDER}|{OVER}|up)$", was) or re.fullmatch("(?i)to", w))
            out = [*out[:-1], f"{was} {w}"] if joins else [*out, w]
        elif was and re.search(r"\d$", was) and _is_unit(w) or was and w[0] == "(" or was and re.fullmatch(r"(?i)up", was):
            out[-1] = f"{was} {w}"
        elif re.fullmatch(COUNTRY, w, re.I) and any(size_name(x) and x[0].isdigit() for x in words[n + 1:n + 2]) and not series(*words[n + 1:n + 3]):           # "EU 36", but not "EU 36 38 40"
            out.append(f"{w} {words[n + 1]}")
            n += 1
        else:                    # words: the shortest that are a heading together, and what can only stand behind one
            m = next((m for m in range(n + 1, min(n + 5, len(words) + 1)) if whole(" ".join(words[n:m]))), n + 1)
            while m < len(words) and re.fullmatch(r"(?i)widths?|lengths?|sizes?|girth|circumference|opening|around|\(.*\)", words[m]):
                m += 1
            out.append(" ".join(words[n:m]))
            n = m - 1
        n += 1
    return out


def _pairs(L: list) -> list:
    """Lines like "M: chest 38-40, waist 32-34" (or "Chest: S 35-37, M 38-40") as a table: the words in front of the numbers are its headings."""
    got = []
    for r in L:
        if len(r) > 2 and len(r) % 2 and (size_name(r[0]) or head(r[0])) and all(values(c) for c in r[2::2]) and all(head(c) if size_name(r[0]) else _sized(c) for c in r[1::2]):
            got.append((r[0], dict(zip(r[1::2], r[2::2]))))
    top = list(dict.fromkeys(k for _, d in got for k in d))
    return [["" if head(got[0][0]) else "Size", *top], *([n, *(d.get(k, "") for k in top)] for n, d in got)] if len(got) > 1 or len(got) == 1 and len(top) > 1 else []


def _grids(text: str) -> list:
    """The text as lines of cells: by its tabs; without any, in every way somebody could have meant it (pipes, several spaces, semicolons, commas, a cell a line, words with single spaces). [] is an empty line, [""] one with an empty cell."""
    lines = [x.rstrip("\r") for x in str(text).split("\n")]
    whole = lambda r: r[:1] if len(r) > 1 and len(set(r)) == 1 and wordy(r[0]) else r             # (a title over the whole table, once for each column)
    cut = lambda by: [whole([c.strip() for c in by(x)]) if x.strip() else [""] * bool(x) for x in lines]
    if any("\t" in x.strip() for x in lines):
        return [cut(lambda x: x.split("\t"))]
    out = []
    for by in (r"\|", r"\s{2,}", r";", r",\s+", r",", r"\s/\s"):
        if sum(bool(re.search(r",(?!\d)|(?<!\d)," if by == "," else by, x.strip())) for x in lines) > 1:        # (77,3 is one number)
            out.append(cut(lambda x, by=by: re.split(by, x.strip().strip("|") if by == r"\|" else x.strip())))
    out = [[r for r in g if not (len(r) > 1 and all(re.fullmatch(r":?-{2,}:?", c) for c in r))] for g in out]       # (the line under the headings of a table in Markdown)
    full = [n for n, x in enumerate(lines) if x.strip()]
    typed = cut(lambda x: _typed(x) if len(x) < 200 else [x])
    if len(full) > 5 and sum(n + 1 in full for n in full) * 4 < len(full):        # (every cell a paragraph: lines without an empty one between them are one cell)
        lines = re.sub(r"(?<=\S)\n(?=\S)", " ", "\n".join(lines)).split("\n")
    return [*out, cut(lambda x: [x]), typed, _pairs(typed)]


LONGEST = 60000      # letters: a whole page of a shop, but no book
MOST_ROWS = 150      # lines of one table: 80 sizes, and some of them over several lines
WAYS_TO_READ = 8000  # ways to see a table that are tried: a whole page with a cell a line takes some 3,000. A long text of nothing but headings would keep the server busy for all of them
TOO_LONG = "That's a long text, and only its beginning was read. Copy just the table."
NO_TABLE = "There's no size chart in this text. Copy the whole table, with its first line (Size, Chest, Waist ...), or type a line for each size."
NO_HEADINGS = "There are sizes and numbers here, but nothing says what they measure. Copy the table with its first line (Chest, Waist, Hips ...), or type that line above the others."
NO_SIZES = "The names of the sizes are missing (S, M, L, or 30, 32, 34). Copy them along, or type them in front of each line."
ONLY_NAMES = "These are only the names of the sizes in other countries. It takes the chart with the measurements."
NO_FOOT = "There's no length of the foot in this table, only the names of the sizes. Look for a chart with centimeters or inches."
NO_NUMBERS = "The sizes are there, but not the numbers. Maybe they're a picture on that page, or it wasn't loaded yet."


def read_chart(text: str, unit: str = "", type: str = "", who: str = "") -> dict:
    """The size chart in a text that was copied from a website, or typed: {"unit", "kind", "type", "rows", "measures", "problems"}. unit: what they said its numbers are in, "" when nobody did;
    type: tops, jackets, pants, dresses, shoes, all or ""; who: men, women, unisex or "". With several tables in it, these two say which one is meant. Where it can't be read there are no rows, and `problems` says what to do."""
    text = str(text or "")
    best, lost, grids, left = None, [], _grids(text[:LONGEST]), [WAYS_TO_READ]
    for g in grids:
        found, bare = [], []
        for i in range(len(g)):
            for t in (*_across(g, i), *_down(g, i, left)):
                x = _judged(g, t, unit, type)
                (found if x[0] > 0 and x[2] else bare).append(x)
        lost += bare
        mine = _first(found, unit)
        if mine and (not best or mine[0] > best[0][0]):
            best = mine, found, g
    if not best:
        return {"unit": "", "kind": "", "type": type, "rows": [], "measures": [], "problems": [_why_not(lost, grids, type), *[TOO_LONG] * (len(text) > LONGEST or left[0] < 0)]}
    # every table of the text, the ones that belong together as one; then the one they asked for
    x, found, g = best
    tables, behind = [], 0
    while x:
        now = [x, *_title(g, behind, x[1])]
        behind = x[1].end
        if tables and not _together(g, tables[-1], now, unit, type):
            tables.append(now)
        elif not tables:
            tables = [now]
        found = [y for y in found if y[1].start >= behind]
        x = _first(found, unit)
    fits = [(_meant(who, x[1]), _meant(type, x[2], x[0][2]["measures"])) for x in tables]
    at = fits.index(max(fits))
    (_, t, chart, tell, _), _, title = tables[at]
    # what wasn't read has to be said; the same once more in the other unit isn't worth a word
    rest = [n for n, (x, w, _) in enumerate(tables) if n != at and (x[1].names != t.names or x[2]["unit"] == chart["unit"] or w != tables[at][1])]
    if len(text) > LONGEST or left[0] < 0:
        tell.append(TOO_LONG)
    if rest:
        name = f"for {who}" if fits[at][0] == 2 else f"for {type}" if type not in ("", "all") else ""
        which_ = "Only the first one was read" if not at else f"Only the one {name} was read" if name else "Only one of them was read"
        tell.append(f"There's another table {'above' if rest[0] < at else 'below'}. {which_}: add the other one as a chart of its own, if you need it.")
        if who in ("men", "women") and fits[at][0] < 2 and any(fits[n][0] == fits[at][0] for n in rest) and not (type not in ("", "all") and fits[at][1] > max(fits[n][1] for n in rest)):
            tell.append(f"Nothing here says which of the tables is for {who}. Check that the right one was read.")
    wrong = odd_shoes(chart | {"who": who, "type": "shoes"}) if chart.get("type") == "shoes" or type == "shoes" else ""
    return chart | {"problems": list(dict.fromkeys([wrong] * bool(wrong) + tell))}


OF_TYPE = {"dresses": r"\bdress(?:es)?\b|\bjumpsuits?\b|\bgowns?\b|kleider", "shoes": r"\bshoes?\b|\bsneakers?\b|\bboots?\b|footwear|\bsandals?\b|schuhe",
           "pants": r"\bpants?\b|\bbottoms?\b|\btrousers?\b|\bjeans?\b|\bdenim\b|\bchinos?\b|\bshorts\b|\bskirts?\b|\bleggings?\b|hosen", "jackets": r"\bjackets?\b|\bcoats?\b|\bouterwear\b|\bblazers?\b|\bsuits?\b|jacken",
           "tops": r"\btops?\b|\bt-?shirts?\b|\bshirts?\b|\btees?\b|\bsweat(?:er|shirt)s?\b|\bhoodies?\b|\bknitwear\b|\bblouses?\b|oberteile"}


def _title(g: list, behind: int, t: Table) -> tuple:
    """(whose sizes a table has, what clothes they are), by the lines above it, the nearest first, "" when they don't say. behind: where the table before it ends."""
    a = t.start
    while a < t.end and any(g[a]) and not any(values(c) or size_name(c) for c in g[a]):
        a += 1
    who = type = ""
    for r in [r for r in g[max(behind, t.start - 14):max(a, t.start)] if any(r)][::-1][:6]:
        s = " ".join(r)
        if len(s) < 60 or len(r) > 1:
            who = who or whose(re.sub(r"\b[mw]\b", " ", s, flags=re.I))
            type = type or (next((k for k, rx in OF_TYPE.items() if re.search(rx, s, re.I)), "") if not any(map(head, r)) else "")
    # (a bust is a woman's)
    return who or ("women" if any(re.search(r"\bbust\b", h, re.I) for h, _ in t.cols) else ""), type


def _together(g: list, was: list, now: list, unit: str, type: str) -> bool:
    """Whether a table goes on with the one before it, `was`: the same sizes with other measures. Then that one has them all."""
    (_, t, chart, _, _), who, title = was
    (_, more, theirs, _, _), who_, title_ = now
    if more.names != t.names or who and who_ and who != who_ or type not in ("", "all") and title and title_ and title != title_ or {k.removeprefix("g_") for k in theirs["measures"]} & {k.removeprefix("g_") for k in chart["measures"]}:
        return False
    both = _judged(g, t._replace(cols=[*t.cols, *more.cols], end=more.end, lost=(*t.lost, *more.lost)), unit, type)
    if both[2]:
        was[0] = both
    return True


def _meant(asked: str, title: str, measures=()) -> int:
    """How well a table suits who or what was asked for: 2 its title says so, 1 it could be, 0 it's another one. measures: they tell pants from tops where the title doesn't."""
    if asked in ("", "all", "unisex"):
        return 1
    if title:
        return 2 if title == asked else 1 if {title, asked} == {"tops", "jackets"} else 0
    m = set(map(_base, measures))
    return 1 if not m else {"pants": bool(m & {"waist", "hips", "inseam"}) and "chest" not in m, "tops": "chest" in m, "jackets": "chest" in m, "dresses": "chest" in m}.get(asked, True) + 0


def _judged(g: list, t: Table, unit: str, type: str) -> tuple:
    """(how good it looks, the table, its chart or None, what to tell them, whether it's in the unit they asked for)"""
    if not any(t.names):
        return 0, t, None, list(t.lost), False
    said = [" ".join(c for c in r if c) for r in (*reversed(g[max(0, t.start - 6):t.start]), *g[t.end:t.end + 4]) if any(r)]
    n, chart, tell, stated = _read(t, said, unit, type)
    return n, t, chart, tell, stated


def _first(found: list, unit: str) -> tuple | None:
    """The first table of a text, read in the best way: of all that begin before it ends. One in the unit they asked for goes before the others."""
    if unit and any(x[4] for x in found):
        found = [x for x in found if x[4]]
    first = min(found, key=lambda x: (x[1].start, -x[0]), default=None)
    return first and max((x for x in found if x[1].start < first[1].end), key=lambda x: x[0])


def _why_not(lost: list, grids: list, type: str) -> str:
    """The sentence for a text without a chart, by what was nearly one."""
    measured = lambda t: [(h, cells) for h, cells in t.cols if len(h) < 60 and head(h) and head(h).key]
    named = [x for x in lost if any(x[1].names)]
    if any(x[3] == [CHILDREN] for x in lost):
        return CHILDREN
    for _, t, *_ in named:
        for h, n in t.odd:
            if h and head(h).key and n != len(t.names):
                return f"The sizes and the numbers don't line up: {len(t.names)} sizes, but {n} numbers next to \u201c{h}\u201d. {BY_HAND}"
    if any(x[2] for x in lost):          # (read, but most of its lines don't fit)
        return BREAKS
    if type == "shoes" and named:
        return NO_FOOT
    known = [x for x in named if measured(x[1])]
    for x in known:
        cell = next(((h, c) for h, cells in measured(x[1]) for c in cells if values(c) is None and re.search(r"\d", c)), None)
        if cell and not x[3][-1:] in ([APART], [MIXED]):
            return f"These numbers can't be read: \u201c{' '.join(cell[1].split())[:40]}\u201d under \u201c{cell[0]}\u201d. {BY_HAND}"
    if known:
        return next((x[3][-1] for x in known if x[3] and not x[2]), APART if any(values(c) for x in known for _, cells in measured(x[1]) for c in cells) else NO_NUMBERS)
    if any(measured(x[1]) for x in lost):
        return NO_SIZES
    if any(x[3] == [BREAKS] for x in lost):
        return BREAKS
    numbers = lambda t: [" ".join(h.split()) for h, cells in t.cols if any(map(values, cells))]
    others = max(((len(t.names), -t.minus, n) for _, t, *_ in named for n in [numbers(t)] if n), key=lambda x: x[:2], default=(0, 0, []))[2]          # of the one that looks most like a table
    if others and all(naming(h) > 1 for h in others):
        return ONLY_NAMES
    odd = [f"\u201c{h}\u201d" for h in dict.fromkeys(others) if wordy(h) and len(h) < 60 and naming(h) < 2][:3]
    if odd:
        return f"This table only has {', '.join(odd)}. {TAKES}"
    bare = lambda r: len(r) > 1 and size_name(r[0]) and any(map(values, r[1:])) and all(values(c) is not None for c in r[1:])         # a size, and nothing but numbers behind it
    if not any(sum(map(bool, map(bare, g))) > 1 for g in grids):
        return NO_TABLE
    return BREAKS if any(h and h.key for g in grids for r in g for h in map(head, r)) else NO_HEADINGS


# ---------------- which size of a chart ----------------
MONTHS = "January February March April May June July August September October November December".split()
CALLED = {"low_waist": "pants waist", "thigh": "thighs", "arm": "arms", "sleeve": "sleeve length"}          # a measurement in a sentence, when it isn't its key
SEVERAL = ("hips", "thigh", "shoulders", "arm")                                                              # "your hips are"
# what counts for each kind of clothes, the first of them most
ORDER = {"tops": ("chest", "shoulders", "waist", "neck"), "jackets": ("chest", "shoulders", "waist", "neck"), "pants": ("waist", "hips", "thigh"), "dresses": ("chest", "waist", "hips"), "all": ("chest", "waist", "hips"), "shoes": ("foot",)}
# clothes that were measured themselves, in inches. What the room between them and the body is called: under 2 is tight, up to 3.5 fitted ... (with what a tape can't tell: 1.96 is 2)
ROOM = {"tops": ((1.95, "tight"), (3.55, "fitted"), (6.05, "regular"), (9.05, "loose"), (99, "oversized")), "waist": ((-.3, "too small"), (1.55, "right"), (99, "you'd need a belt")),
        "hips": ((.95, "tight"), (3.05, "slim"), (5.05, "regular"), (99, "wide")), "thigh": ((1.45, "tight"), (3.05, "slim"), (5.05, "regular"), (99, "wide"))}
# how much suits a cut,
SUITS = {"fitted": {"chest": 2.75, "waist": 2.75, "shoulders": 0}, "regular": {"chest": 4.75, "waist": 4.75, "shoulders": .25}, "boxy": {"chest": 7, "waist": 7, "shoulders": 1}, "oversized": {"chest": 10.5, "waist": 10.5, "shoulders": 2.5},
         "pants": {"waist": .75, "hips": 3, "thigh": 3}, "dresses": {"chest": 2.75, "waist": 1.5, "hips": 2.5}}
# the least that has to be there to get into them, and the most at the first measure before even the smallest size is too large
LEAST = {"tops": {"chest": 1.75, "waist": 0, "shoulders": -2}, "pants": {"waist": -.25, "hips": .9, "thigh": 1.4}, "dresses": {"chest": 1.75, "waist": .75, "hips": .9}}
MOST = {"fitted": 4, "regular": 6.5, "boxy": 9.5, "pants": 3, "dresses": 6.5}


class Them:
    """Their measurements, as the sentences about a size need them."""

    def __init__(self, body: dict, today: str, unit: str, women: bool = False):
        got = {k: v if isinstance(v, dict) else {"cm": v} for k, v in (body or {}).items() if v}
        self.cm, self.unit, self.women = {k: float(v["cm"]) for k, v in got.items() if v.get("cm")}, "cm" if unit == "cm" else "in", women
        self.since = {k: f"{MONTHS[int(v['at'][5:7]) - 1]} {v['at'][:4]}" for k, v in got.items() if old(k, v.get("at") or "", today)}

    def called(self, key: str) -> str:
        return "bust" if key == "chest" and self.women else CALLED.get(key, key)

    def yours(self, key: str, verb: str = "is") -> str:
        """"Your chest, 38.5 in, is", with its day when it's old: "Your chest from March 2024, 38.5 in, is"."""
        return f"Your {self.called(key)}{' from ' + self.since[key] if key in self.since else ''}, {say(self.cm[key], self.unit, key)}, {'are' if verb == 'is' and key in SEVERAL else verb}"

    def at_your(self, key: str) -> str:
        """"at your chest, 38.5 in": the same inside a sentence."""
        return f"at your {self.called(key)}{' from ' + self.since[key] if key in self.since else ''}, {say(self.cm[key], self.unit, key)}"

    def both(self, keys: list, verb: str, verbs: str) -> str:
        """"Your waist and hips say", with the day of what's old."""
        names = [f"{self.called(k)}{' from ' + self.since[k] if k in self.since else ''}" for k in keys]
        return f"Your {', '.join(names[:-1]) + ' and ' * bool(names[1:]) + names[-1]} {verbs if names[1:] or keys[0] in SEVERAL else verb}"

    def end(self, key: str, after: str = ":") -> str:
        """The end of a sentence that uses a measurement."""
        return "." if key not in self.since else ". Measure again to be sure." if after == "," else f"{after} measure again to be sure."

    def some(self, cm: float) -> str:
        """A difference, no finer than a tape can tell: half an inch, or a centimeter."""
        return f"{math.floor(abs(cm) / IN * 2 + .5) / 2:g} in" if self.unit == "in" else f"{math.floor(abs(cm) + .5)} cm"


def _two(name: str) -> tuple:
    """The two parts of a size with a length: "W30 / L32" and "30x32" are ("30", "32"), "15.5 - 32/33" ("15.5", "32/33"), "40L" ("40", "l"); ("m", "") for the others."""
    s = tidy(name).lower().strip()
    m = re.fullmatch(r"w?\s*(\d{2}(?:\.5)?)\"?\s*(?:x|/|-|\s)\s*l?\s*(\d{2}(?:/\d{2})?)\"?", s) or re.fullmatch(r"(\d{2})\s*(xl|long|tall|short|reg(?:ular)?|[rlst])", s)
    return (m[1], m[2] if m[2][0].isdigit() else {"x": "l", "t": "l"}.get(m[2][0], m[2][0])) if m else (s, "")


def _steps(rows: list) -> list:
    """The rows of a chart from small to large, those together that are one width in several lengths (30 x 30, 30 x 32)."""
    two = [_two(r["size"]) for r in rows]
    lengths, out = len({w for w, _ in two}) < len(rows), {}
    for n, r in enumerate(rows):
        out.setdefault(two[n][0] if lengths and two[n][1] else f"{n}.", []).append(r)
    steps = list(out.values())
    if lengths and all(l for _, l in two):          # (some charts go by the length first)
        return sorted(steps, key=lambda s: float(_two(s[0]["size"])[0]))
    ups = sum((b > a) - (b < a) for k in (*HALF, "neck", "foot") for g in ("", "g_") for v in [[_mid(s[0][g + k]) for s in steps if s[0].get(g + k)]] for a, b in zip(v, v[1:]))
    return steps[::-1] if ups < 0 else steps


def _climb(mids: list, weights: list) -> set:
    """The places of the numbers that go up, as many of them as there can be (by weight; the first ones when it's a tie)."""
    if all(b > a + .05 for a, b in zip(mids, mids[1:])):
        return set(range(len(mids)))
    best: list = []                  # for each number: (the weight of the longest way up that ends there, the one before it)
    for n, x in enumerate(mids):
        w, was = max(((best[k][0], -k) for k in range(n) if x > mids[k] + .05), default=(0, 1))
        best.append((w + weights[n], -was if w else None))
    at, out = max(range(len(best)), key=lambda n: (best[n][0], -n)), set()
    while at is not None:
        out.add(at)
        at = best[at][1]
    return out


def _rungs(steps: list, col: str) -> list:
    """[(step, from, to)] of one column, from small to large. What goes back isn't on this ladder: "S/M" and "One Size" behind "XL"."""
    out: list = []
    for n, rows in enumerate(steps):
        v = [r[col] for r in rows if r.get(col) and tuple(r[col]) != (None, None)]
        if v:
            x = (None if any(a is None for a, _ in v) else min(a for a, _ in v), None if any(b is None for _, b in v) else max(b for _, b in v))
            out.append((n, *x))
    keep = _climb([_mid(x[1:]) for x in out], [len(steps[x[0]]) for x in out])
    return [x for n, x in enumerate(out) if n in keep]


def _filled(rungs: list, empty: set) -> list:
    """The same with the steps in between that have no number (`empty`: it couldn't be read, or the shop forgot it): a size between S and L is one between their numbers. One that has a number, and only isn't on the ladder, stays out."""
    out = rungs[:1]
    for b in rungs[1:]:
        a = out[-1]
        if None not in (*a, *b):
            out += [(n, *(x + (y - x) * (n - a[0]) / (b[0] - a[0]) for x, y in zip(a[1:], b[1:]))) for n in range(a[0] + 1, b[0]) if n in empty]
        out.append(b)
    return out


def _fall(rungs: list, v: float) -> tuple:
    """(the step a number falls in, the one next to it when it could be either, whether it's under the smallest (-1) or over the largest (1)). Between two rows the nearer one counts;
    within a centimeter of the border (a quarter of the way from one size to the next, where they're close together) it's between them."""
    mids, edges = [_mid(r[1:]) for r in rungs], []
    for a, b in zip(rungs, rungs[1:]):
        e = (_mid(a[1:]) + _mid(b[1:])) / 2 if a[2] is None and b[1] is None else b[1] if a[2] is None else a[2] if b[1] is None else (a[2] + b[1]) / 2
        edges.append(max(e, edges[-1]) if edges else e)
    near = [min(1.0, (b - a) / 4) for a, b in zip(mids, mids[1:])]
    n = sum(v > e for e in edges)
    other = n + 1 if n < len(edges) and edges[n] - v <= near[n] else n - 1 if n and v - edges[n - 1] <= near[n - 1] else n
    reach = lambda r, step: 1.0 if r[1] != r[2] else step / 2 or r[1] * .05          # (one number stands for half the way to the next size, on both sides)
    under = rungs[0][1] is not None and v < rungs[0][1] - reach(rungs[0], mids[1] - mids[0] if edges else 0)
    over = rungs[-1][2] is not None and v > rungs[-1][2] + reach(rungs[-1], mids[-1] - mids[-2] if edges else 0)
    return rungs[n][0], rungs[other][0], over - under


class Vote(NamedTuple):
    """What one measurement says about the size, in steps of the chart (0 is the smallest)."""
    key: str       # their measurement
    col: str       # what it's compared with: "chest" is the body a size is made for, "g_chest" the clothes themselves
    at: int        # the step it takes
    other: int     # the one next to it, when it's right between them; else the same
    least: int     # the smallest it gets into
    out: int       # 1: the largest is too small for it, -1: the smallest is too large, else 0

    low = property(lambda v: min(v.at, v.other))
    high = property(lambda v: max(v.at, v.other))
    clothes = property(lambda v: v.col.startswith("g_"))


class Fitting:
    """A chart and a body side by side."""

    def __init__(self, chart: dict, body: dict, cut, today: str, unit: str):
        kind_, self.how = cut if isinstance(cut, (tuple, list)) else ("", cut or "")
        rows = for_who(chart).get("rows") or []
        rows = json.loads(rows) if isinstance(rows, str) else rows
        self.me, self.steps = Them(body, today, unit, chart.get("who") == "women"), _steps(rows)
        self.has = {k for r in rows for k, v in r.items() if isinstance(v, (list, tuple)) and any(x is not None for x in v)}
        self.type = chart.get("type") or "all"
        if self.type == "all":
            self.type = kind_ or ("pants" if not self.has & {"chest", "g_chest"} and self.has & {"waist", "g_waist", "hips", "g_hips"} else "all")
        self.family, self.order = {"jackets": "tops", "all": "dresses"}.get(self.type, self.type), ORDER.get(self.type, ORDER["all"])
        # dress shirts whose size is the width of the collar: there the neck comes first
        self.collars = self.family == "tops" and sum(any(abs(_mid(r["neck"]) - x) < .3 for x in _collar(r["size"])) for r in rows if r.get("neck")) * 2 > len(rows)
        self.order = ("neck", "chest", "waist") if self.collars else self.order
        # sizes out of order ("S/M" and "One Size" behind "XL") are no steps between the others: they're left out, by the measure that counts most
        lead = next((c for c in map(self.col, self.order) if c), "")
        there = [n for n, rows in enumerate(self.steps) if any(r.get(lead) for r in rows)]
        out = {*there} - {n for n, *_ in _rungs(self.steps, lead)} if lead else set()
        self.steps = [x for n, x in enumerate(self.steps) if n not in out]
        self.made, self.gives = self.made_for() if lead == "g_chest" and self.family == "tops" else {}, self.family == "pants" and sum(bool(r.get("g_waist")) and None not in r["g_waist"] and r["g_waist"][1] - r["g_waist"][0] > 7.5 for r in rows) * 2 > len(rows)
        self.wrong = odd_shoes(chart | {"rows": rows}) if self.family == "shoes" else ""
        self.votes: dict = {}
        for m in self.order:
            v = self.vote(m)
            if v:
                self.votes[m] = v

    def made_for(self) -> dict:
        """{step: the chest in cm} when the sizes of a jacket or a shirt are that number: a 40R is made for a chest of 40 in, however the piece itself was measured. (An EU 40 isn't: there the numbers grow slower than the clothes.)"""
        two = [_two(rows[0]["size"]) for rows in self.steps]
        if not two or not all(re.fullmatch(r"(?:3|4|5|6)\d", a) for a, _ in two) or not any(b.isalpha() for _, b in two) and len(two) < 2:
            return {}
        v = [(int(a), _mid(rows[0]["g_chest"]) / IN) for (a, _), rows in zip(two, self.steps) if rows[0].get("g_chest")]
        grows = (v[-1][1] - v[0][1]) / (v[-1][0] - v[0][0]) if v and v[-1][0] > v[0][0] else 1
        return {n: int(a) * IN for n, (a, _) in enumerate(two)} if v and all(.7 <= c - n <= 9 for n, c in v) and .85 <= grows <= 1.15 else {}

    def col(self, m: str) -> str:
        return m if m in self.has else f"g_{m}" if f"g_{m}" in self.has else ""

    def key(self, m: str) -> str:
        """Which of their measurements belongs to it: the waist of pants is where they sit."""
        return "low_waist" if m == "waist" and self.type == "pants" and ("low_waist" in self.me.cm or "waist" not in self.me.cm) else m

    def vote(self, m: str) -> Vote | None:
        key, col = self.key(m), self.col(m)
        rungs = _rungs(self.steps, col) if col and key in self.me.cm else []
        if not rungs:
            return None
        cm = self.me.cm[key]
        if not col.startswith("g_"):
            at, other, out = _fall(_filled(rungs, {n for n, rows in enumerate(self.steps) if not any(r.get(col) for r in rows)}), cm)
            return Vote(key, col, at, other, min(at, other), out)
        if m == "chest" and self.made:          # (the number in the name says it better than the room)
            at, other, out = _fall([(n, x, x) for n, x in self.made.items()], cm)
            return Vote(key, col, at, other, min(at, other), out)
        if m == "waist" and self.gives:         # an elastic waistband, from relaxed to stretched: right is neither end of it
            at, other, _ = _fall([(n, lo + .2 * (hi - lo), lo + .6 * (hi - lo)) for n, lo, hi in rungs if None not in (lo, hi)] or rungs, cm)
            least = next((n for n, lo, hi in rungs if hi is None or cm <= hi - 1), rungs[-1][0])
            return Vote(key, col, max(at, least), max(other, least), least, 1 if rungs[-1][2] and cm > rungs[-1][2] else -1 if rungs[0][1] and cm < rungs[0][1] - 2.5 else 0)
        # the clothes themselves: the first measure takes the size with the room that suits the cut, the others the smallest they get into
        fits = [n for n, *x in rungs if _mid(x) - cm >= LEAST[self.family].get(m, 0) * IN]
        least, out = (fits[0], 0) if fits else (rungs[-1][0], 1)
        if self.votes:
            return Vote(key, col, least, least, least, out)
        suits = SUITS.get(self.family) or SUITS.get(self.how) or SUITS["regular"]
        at, other, _ = _fall(rungs, cm + suits.get(m, 0) * IN)
        most = MOST.get(self.how if self.family == "tops" else self.family, 99 if self.how == "oversized" else 6.5)
        return Vote(key, col, at, other, least, -1 if at == least == rungs[0][0] and _mid(rungs[0][1:]) - cm > most * IN else out)

    def name(self, step: int) -> str:
        return self.row(step)[0]["size"]

    def row(self, step: int) -> tuple:
        """Of one width in several lengths the one for them: (its row, the name of another that could be it, what's missing to know)."""
        rows = self.steps[step]
        ends = [_two(r["size"])[1] for r in rows]
        if len(rows) < 2:
            return rows[0], "", ""
        if any(e.isalpha() for e in ends):              # 40S, 40R, 40L: by how tall they are
            tall = self.me.cm.get("height", 0)
            want = "s" if 0 < tall < 171 else "l" if tall > 185 else "r"
            return next((r for r, e in zip(rows, ends) if e == want), rows[0]), "", ""
        m = "inseam" if self.family == "pants" else "sleeve"
        cm = lambda r, e: _mid(r.get(m) or r.get(f"g_{m}") or [x and x * IN for x in (values(e) or [(1, 1)])[0][:2]])
        there = sorted((cm(r, e), n) for n, (r, e) in enumerate(zip(rows, ends)))
        if m in self.me.cm:
            return rows[min(there, key=lambda x: (round(abs(x[0] - self.me.cm[m]), 1), -x[0]))[1]], "", ""
        n = (len(there) - 1) // 2
        return rows[there[n][1]], rows[there[n + 1][1]]["size"], f"It comes in {len(rows)} lengths: add your {self.me.called(m)} to know which."

    def leg(self, row: dict) -> float | None:
        """How much longer than theirs the legs of a row are, in cm, by its column or by the length in its name ("32x34")."""
        size = _two(row["size"])[1]
        x = row.get("g_inseam") or row.get("inseam") or ([int(size) * IN] * 2 if self.type == "pants" and size.isdigit() and 24 <= int(size) <= 40 else None)
        mine = self.me.cm.get("inseam")
        if not x or mine is None:
            return None
        return x[0] - mine if x[0] is not None and mine < x[0] else x[1] - mine if x[1] is not None and mine > x[1] else 0

    def longer(self, at: int, least: int) -> int:
        """Where a width doesn't come in their length: the one next to it that does, when it's less than two inches wider (or narrower, and still goes around them). Else the same."""
        if self.type != "pants" or self.how == "shorts" or not any(len(x) > 1 for x in self.steps) or not self.col("waist"):
            return at
        off, k = self.leg(self.row(at)[0]), self.key("waist")
        if off is None or abs(off) <= IN or k not in self.me.cm:
            return at
        wide = lambda n: next((_mid(r[self.col("waist")]) for r in self.steps[n] if r.get(self.col("waist"))), None)
        for n in (at + 1, at - 1):
            d = self.leg(self.row(n)[0]) if 0 <= n < len(self.steps) else None
            if d is not None and abs(d) <= .5 * IN + .01 and None not in (wide(n), wide(at)) and (n > at and wide(n) - wide(at) < 2 * IN or least <= n < at and self.col("waist") == "g_waist" and wide(n) >= self.me.cm[k]):
                return n
        return at

    def on(self, v: Vote, step: int) -> str:
        """"M (38 to 40 in)": a size with its numbers in the column of a vote."""
        x = next((x for n, *x in _rungs(self.steps, v.col) if n == step), None)
        return f"{self.name(step)} ({span(x, self.me.unit, v.key)})" if x else self.name(step)

    def inside(self, v: Vote, step: int) -> bool:
        lo, hi = next((x for n, *x in _rungs(self.steps, v.col) if n == step), (None, None))
        return (lo is None or self.me.cm[v.key] > lo - .3) and (hi is None or self.me.cm[v.key] < hi + .3)

    def room(self, m: str, step: int) -> float | None:
        """What's between their body and the clothes in a size, in cm."""
        v = [_mid(r[f"g_{m}"]) for r in (self.row(step)[0], *self.steps[step]) if r.get(f"g_{m}")][:1] if not (m == "waist" and self.gives) else []
        return v[0] - self.me.cm[self.key(m)] if v and self.key(m) in self.me.cm else None

    def word(self, m: str, cm: float) -> str:
        """What so much room is called: "regular", "slim", "right". It goes by the number that's said, so the same number always has the same word."""
        cm = math.copysign(float(self.me.some(cm).split()[0]) * FACTOR[self.me.unit], cm)
        table = ROOM["tops" if m not in ("hips", "thigh") and self.family != "pants" else m]
        return next(w for most, w in table if cm / IN < most)


def _collar(name: str) -> list:
    """The number in a size, in inches and in cm: for a collar of 15.5, or of 39."""
    v = values(_two(name)[0])
    return [v[0][0] * IN, v[0][0]] if v and v[0][0] else []


def by_chart(chart: dict, body: dict, cut="", today: str = "", unit: str = "in") -> dict:
    """What a chart says for a body: {"size", "also": [the other one it could be, or its neighbors], "sure": "yes" | "between" | "off", "lines": [why, in short sentences], "why": {measurement: the size it takes}}.
    body: {key: {"cm", "at"}}; cut: "boxy", or both words of looks.cut(), ("tops", "boxy"). While something is missing there's no size ("" for it and for `sure`), and the line says what."""
    return _says(Fitting(chart, body, cut, today, unit))[0]


def _says(f: Fitting) -> tuple:
    """(what by_chart() answers, their measurement that decides it, the step of the chart)."""
    if f.wrong:
        return {"size": "", "also": [], "sure": "", "lines": [f.wrong, "So it isn't used. Look for the brand's own chart, or go by the size you wear of theirs."], "why": {}}, "", 0
    if not f.votes:
        return {"size": "", "also": [], "sure": "", "lines": [_missing(f)], "why": {}}, "", 0
    votes = list(f.votes.values())
    musts = votes if f.family == "dresses" else votes[:1]           # (a dress has to fit everywhere, so the largest counts)
    push = [v for m, v in f.votes.items() if v.clothes or v not in musts and (f.family == "pants" or f.collars and m == "chest")]        # what they have to get into as well: that can only make it larger
    low, high = max([v.low for v in musts] + [v.least for v in push]), max([v.high for v in musts] + [v.least for v in push])
    at = high if f.family == "shoes" else max(low, min(high, max(v.at for v in musts)))
    wide = f.how in ("boxy", "oversized") and f.family == "tops" and not votes[0].clothes
    if f.family == "tops" and low != high:          # between two: the smaller one when it's cut wide, else the next measurement that says one of them tells which to try first
        at = low if wide else next((low if v.high <= low else high for v in votes[1:] if not v.clothes and v not in push and (v.high <= low or v.low >= high)), at)
    other, (row, twin, ask) = low + high - at, f.row(at)
    to = f.longer(at, max((v.least for v in push), default=0))
    small, large = next((v for v in (*musts, *push) if v.out > 0), None), all(v.out < 0 for v in musts) and at == min(v.at for v in musts)
    decides = small or next((v for v in musts if at in (v.at, v.other)), None) or next((v for v in push if v.least == at), musts[0])
    if small or large:
        sure, lines = "off", [_off(f, decides, bool(small))]
    else:
        sure, lines = "between" if low != high or twin else "yes", _because(f, at, other, decides, decides in musts)
    also = [f.name(other)] if low != high else [twin] if twin else [f.name(n) for n in (at - 1, at + 1) if 0 <= n < len(f.steps)]
    if to != at and sure != "off":          # (the same width isn't there in their length)
        exact, row, wider = row["size"], f.row(to)[0], to > at
        x, y = (next(_mid(r[f.col("waist")]) for r in f.steps[n] if r.get(f.col("waist"))) for n in (to, at))
        lines.append(f"But the legs of {exact} are {f.me.some(f.leg(f.row(at)[0]))} {'longer' if f.leg(f.row(at)[0]) > 0 else 'shorter'} than yours. {row['size']} has your length and is {f.me.some(x - y)} {'wider' if wider else 'narrower'} at the waist, so try that first.")
        sure, also = "between", [exact]
    else:
        lines += [ask, *_arms(f, at), _legs(f, row)]
    if wide and sure != "off":
        lines.append(f"It's cut {f.how} on purpose, so {f.name(at)} is the size to start from.")
    if f.family == "shoes":
        lines.append(_lands(row))
    why = {v.key: f.name(at if v.clothes and v is not votes[0] or at == v.other else v.at) for v in votes}        # (of clothes that were measured, the others only have to go in; and one on the border says the size it's marked with)
    return {"size": row["size"], "also": also, "sure": sure, "lines": [x for x in lines if x], "why": why}, decides.key, at


def _missing(f: Fitting) -> str:
    """Why a chart says nothing yet."""
    m = next((m for m in f.order if f.col(m)), "")
    if m:
        return f"Add your {f.me.called(f.key(m))}{' length' * (m == 'foot')}: this chart goes by it."
    return "This chart has no length of the foot, only the names of the sizes." if f.family == "shoes" else f"This chart has no {f.me.called(f.order[0])}, so it can't tell your size."


def _off(f: Fitting, v: Vote, small: bool) -> str:
    """For a body that even the largest size is too small for, or the smallest too large."""
    me, (n, lo, hi) = f.me, _rungs(f.steps, v.col)[-1 if small else 0]
    if v.key == "chest" and f.made:
        lo = hi = f.made[n]
    known = " with a number" * (n != (len(f.steps) - 1 if small else 0))          # (there are larger ones, but nothing about them)
    if m_gives := v.col == "g_waist" and f.gives:
        lo, hi = (hi, hi) if small else (lo, lo)
    if not v.clothes or m_gives or v.key == "chest" and f.made:
        verb = ("stretches to" if small else "starts at") if m_gives else "is for" if lo == hi else "ends at" if small else "starts at"
        return f"{me.yours(v.key)} {'over the largest' if small else 'under the smallest'} size{known}: {f.name(n)} {verb} {say(hi if small else lo, me.unit, v.key)}{me.end(v.key, ',')}"
    room = f.room(v.col[2:], n)
    if small and me.some(room).startswith("0 "):
        return f"Even {f.name(n)}, the largest{known}, is no wider than {me.at_your(v.key)[3:]}{me.end(v.key)}"
    if small:
        return f"Even {f.name(n)}, the largest{known}, {'is ' + me.some(room) + ' too small' if room < 0 else 'leaves only ' + me.some(room) + ' of room'} {me.at_your(v.key)}{me.end(v.key)}"
    wide = "it's made very wide" if f.family == "tops" else "too much"
    return f"Even {f.name(n)}, the smallest{known}, leaves {me.some(room)} of room {me.at_your(v.key)}: {wide}{me.end(v.key, ',')}"


def _lands(row: dict) -> str:
    """A shoe size in the other countries: "That's US 10, EU 43."."""
    there = [k for land in LANDS for k in (land, f"{land}_men", f"{land}_women") if row.get(k)]
    said = [f"{k[:2].upper()}{' ' + k[3:] + chr(39) + 's' if k[2:] else ''} {_count(row[k])}" for k in there]
    return f"That's {', '.join(said)}." if len(said) > 1 or said and _count(row[there[0]]) != row["size"] else ""


def _count(x: list) -> str:
    return f"{x[0]:g}" if x[0] == x[1] else f"{x[0]:g}-{x[1]:g}"


def _because(f: Fitting, at: int, other: int, v: Vote, must: bool) -> list:
    """The reason for a size, and where their other measurements see it differently. v: the one that decides; must: it's one that has to fit, not one that only pushes the size up."""
    me, votes = f.me, list(f.votes.values())
    rest = [x for x in votes if x is not v and not (x.clothes and v.clothes)]
    if v.clothes:
        out = _roomy(f, v, at)
    elif v.at != v.other and other != at:
        out = [f"{me.yours(v.key)} between {f.on(v, v.low)} and {f.on(v, v.high)}{me.end(v.key)}", f"Take {f.name(at)}: a shoe that's too short hurts." if f.family == "shoes" else f"{f.name(v.low)} if you like it snug, {f.name(v.high)} for more room."]
    elif v.at != v.other:           # right between two, and another measurement leaves only one of them
        tip = next((x for x in votes if x is not v and v.low + v.high - at not in (x.at, x.other)), None)
        tips, rest = f", and your {me.called(tip.key)} settle{'s' * (tip.key not in SEVERAL)} it" if tip else "", [x for x in rest if x is not tip or at not in (x.at, x.other)]          # (said once is enough)
        out = [f"{me.yours(v.key)} between {f.on(v, v.low)} and {f.on(v, v.high)}{tips}: {f.name(at)}{me.end(v.key, ',')}"]
    elif must and at not in [n for n, *_ in _rungs(f.steps, v.col)]:
        near = [max(n for n, *_ in _rungs(f.steps, v.col) if n < at), min(n for n, *_ in _rungs(f.steps, v.col) if n > at)]
        out = [f"{me.yours(v.key)} between {' and '.join(f.on(v, n) for n in near)}: that has to be {f.name(at)}, which has no number there{me.end(v.key, ',')}"]
    elif must:
        out = [f"{me.yours(v.key)} {f.on(v, at)} on the chart{me.end(v.key)}" if f.inside(v, at) else f"{me.yours(v.key)} nearest to {f.on(v, at)}{me.end(v.key)}"]
    else:
        out = [f"{me.yours(v.key, 'would take')} {f.on(v, at)}, so that's the size{me.end(v.key)}"]
    out += _others(f, at, other, rest, v)
    if f.type == "pants" and "low_waist" not in me.cm and any(x.key == "waist" for x in votes):
        out.append("That's your waist. Pants sit lower, so add your pants waist to be sure.")
    elif f.family == "tops" and not f.collars and "chest" not in f.votes:
        out.append(f"Add your {me.called('chest')}: for a top it says the most." if f.col("chest") else f"There's no {me.called('chest')} on this chart, and for a top the {me.called(v.key)} alone says little.")
    return out


def _others(f: Fitting, at: int, other: int, rest: list, lead: Vote) -> list:
    """What their other measurements say about a size, or about two of them: the same, one of the two, or something else."""
    me, out, done = f.me, [], []
    if at == other:
        done = [x.key for x in rest if at in (x.at, x.other)]
        out += [f"{me.both(done, 'says', 'say')} the same."] if done else []
    else:
        done = [x.key for x in rest if {x.at, x.other} == {at, other}]
        if lead.at != lead.other:
            out += [f"{me.both(done, 'is', 'are')} between them too."] if done else []
        elif done:                # (nobody has named the two yet)
            x, two = next(x for x in rest if x.key == done[0]), sorted((at, other))
            out.append(f"{me.yours(x.key)} between {f.on(x, two[0])} and {f.on(x, two[1])}{me.end(x.key)}" if len(done) < 2 else f"{me.both(done, 'is', 'are')} between {f.name(two[0])} and {f.name(two[1])}.")
        for n in (at, other):
            keys = [x.key for x in rest if x.at == n and x.key not in done]
            out += [f"{me.both(keys, 'says', 'say')} {f.name(n)}{', so try that first' * (n == at)}."] if keys else []
            done += keys
    for n in dict.fromkeys(x.at for x in rest if x.key not in done):
        keys = [x.key for x in rest if x.at == n and x.key not in done and not (x.clothes and n < at)]          # (the smallest piece they get into isn't the one that would suit them: how much room there is comes later)
        if not keys:
            continue
        belt = f.type == "pants" and any(k in ("low_waist", "waist") for k in keys)
        if len(keys) < 2 and next(x for x in rest if x.key == keys[0]).out > 0:
            says = f"{me.yours(keys[0])} over even the largest size, so it may be tight there"
        else:
            says = f"{me.yours(keys[0], 'would take') if len(keys) < 2 else me.both(keys, 'would take', 'would take')} {f.name(n)}, so it {'may be tight' if n > at else 'will be loose'} there{' and need a belt' * (belt and n < at)}"
        out.append(says + me.end(keys[0]))
    return out


def _roomy(f: Fitting, v: Vote, at: int) -> list:
    """For clothes that were measured themselves: the room in this size, and what's next to it."""
    me, m, lead = f.me, v.col[2:], next(iter(f.votes.values()))
    room = f.room(m, at)
    made = f.made if v is lead and m == "chest" else {}
    if m == "waist" and f.gives:
        x = next((x for n, *x in _rungs(f.steps, v.col) if n == at), None)
        return ([f"The waist of {f.name(at)} stretches from {say(x[0], me.unit).rsplit(' ', 1)[0]} to {say(x[1], me.unit)}, and yours is {say(me.cm[v.key], me.unit)}{' from ' + me.since[v.key] if v.key in me.since else ''}{me.end(v.key)}"] if x else []) + [f"{f.name(v.low + v.high - at)} would go around you as well."] * (v.at != v.other and at in (v.at, v.other)) + _more(f, v, lead, at)
    if room is None:
        return []
    if made and room > 0:
        near = [n for n in sorted({v.at, v.other}) if n in made]
        out = [f"{me.yours(v.key)} between {f.name(near[0])} and {f.name(near[1])}: they're made for {span([made[n] for n in near], me.unit).replace(' to ', ' and ')}{me.end(v.key, ',')}" if near[1:] else
               f"{me.yours(v.key)} {'what ' + f.name(at) + ' is made for' if abs(made[at] - me.cm[v.key]) < .3 * IN else 'nearest to ' + f.name(at) + ', which is made for ' + say(made[at], me.unit)}{me.end(v.key, ',')}",
               f"{f.name(at)} leaves {me.some(room)} of room there: {f.word(m, room)}."]
    elif v is not lead and lead.at < at:         # they have to get into it there too
        out = [f"{me.yours(v.key, 'need' if v.key in SEVERAL else 'needs')} {f.name(at)}: {f.name(at - 1)} would be too tight there{me.end(v.key, ',')}"]
    elif me.some(room).startswith("0 "):
        out = [f"{f.name(at)} is just as wide as {me.at_your(v.key)[3:]}{me.end(v.key)}"]
    else:
        out = [f"{f.name(at)} leaves {me.some(room)} of room {me.at_your(v.key)}: {f.word(m, room)}{me.end(v.key, ',')}"]
    if f.family == "tops" and v is not lead:
        return out + [f"{f.name(at)} leaves {me.some(r)} of room {me.at_your(lead.key)}: {f.word(lead.col[2:], r)}{me.end(lead.key, ',')}" for r in [f.room(lead.col[2:], at)] if r is not None and r > 0]
    if f.family == "tops":
        near = [(f.name(n), f"{me.some(r)} ({f.word(m, r)})") for n in (at - 1, at + 1) if 0 <= n < len(f.steps) for r in [f.room(m, n)] if r is not None and r > 0]
        return out + [f"{near[0][0]} would leave {', '.join([near[0][1], *(f'{size} {room}' for size, room in near[1:])])}."] if near else out
    return out + _more(f, v, lead, at)


def _more(f: Fitting, v: Vote, lead: Vote, at: int) -> list:
    """The room at the other places of pants or a dress."""
    me, m = f.me, v.col[2:]
    more = [f"{me.some(r)} at the {me.called(f.key(x))}{' (' + f.word(x, r) + ')' if x in ('hips', 'thigh') or f.type == 'pants' and r > 1.8 * IN else ''}" for x in f.order if x != m or v is not lead for r in [f.room(x, at)] if r is not None and r > 0]
    return [f"{f.name(at)} leaves {' and '.join([', '.join(more[:-1]), more[-1]] if more[1:] else more)}." if v is not lead else f"There's {' and '.join(more)}."] * bool(more)


def _arms(f: Fitting, at: int) -> list:
    """Where the clothes themselves are an inch or more off at the chest, the shoulders or the sleeves."""
    me, out = f.me, []
    lead = next(iter(f.votes.values()))
    if f.family == "tops" and not lead.clothes and f.room("chest", at) is not None:
        room = f.room("chest", at)
        out.append(f"The piece itself leaves {me.some(room)} of room {me.at_your('chest').split(',')[0]}: {f.word('chest', room)}{me.end('chest', ',')}" if room > 0 else "")
    d = f.room("shoulders", at)
    if d is not None and abs(d) > IN and lead.col != "g_shoulders":
        out.append(f"The shoulders are {me.some(d)} {'wider' if d > 0 else 'narrower'} than yours{', as this cut wants them' if d > 0 and f.how in ('boxy', 'oversized') else ''}.")
    m = next((m for m in ("arm", "sleeve") if f.room(m, at) is not None), "")
    if m and abs(f.room(m, at)) > IN and f.room(m, at) > -.25 * me.cm[m]:          # (short sleeves are meant to be short)
        out.append(f"The sleeves are {me.some(f.room(m, at))} {'longer' if f.room(m, at) > 0 else 'shorter'} than your arms.")
    return out


def _legs(f: Fitting, row: dict) -> str:
    """How long pants are on them, when both are known."""
    me = f.me
    if f.type != "pants" or f.how == "shorts":
        return ""
    several = {w: x for w in ("petite", "short", "", "long", "tall") for x in [row.get(f"g_inseam_{w}".rstrip("_")) or row.get(f"inseam_{w}".rstrip("_"))] if x}
    if len(several) > 1:                 # one size, in several lengths
        names = [w or "regular" for w in several]
        if "inseam" not in me.cm:
            return f"It comes in {', '.join(names[:-1])} and {names[-1]}: add your inseam to know which."
        off = {w: f.leg({"size": "", "inseam": x}) for w, x in several.items()}
        w = min(off, key=lambda w: (round(abs(off[w]), 1), -off[w]))
        d, name, legs = off[w], (w or "regular").capitalize(), span(several[w], me.unit)
        near = abs(d) <= .5 * IN + .01
        return f"Take the {name}: its legs are {legs}, the right length." if near else f"Take the {name}, it comes nearest: its legs are {legs}, {me.some(d)} {'longer than yours, so expect to hem' if d > 0 else 'shorter than yours'}."
    d = f.leg(row)
    if d is None or me.cm["inseam"] + d < .6 * me.cm["inseam"]:         # (shorts)
        return ""
    return "The length is right." if abs(d) <= .5 * IN + .01 else f"The legs are about {me.some(d)} {'longer than yours: expect to hem' if d > 0 else 'shorter than yours'}."


# ---------------- the size to buy: what they wrote down, then their own clothes, then the chart ----------------
FOR = {("jackets", "regular"): "jackets", ("pants", "shorts"): "shorts", ("dresses", ""): "dresses", ("shoes", ""): "shoes"}          # (else "boxy tops", "wide pants")
FIRMS = {"the", "inc", "ltd", "llc", "co", "corp", "gmbh"}


def _words(s) -> list:
    """The words of a name, without case, accents and signs."""
    return re.findall(r"\w+", "".join(c for c in unicodedata.normalize("NFKD", str(s or "").lower().replace("&", " and ")) if not unicodedata.combining(c) and c not in "\u00ae\u2122\u00a9'\u2019"))


def brand_key(s) -> str:
    """The name of a brand to compare: "The Northfold Co." and "NORTHFOLD\u00ae" are one."""
    w = _words(s)
    return "".join(x for x in w if x not in FIRMS) or "".join(w)


@lru_cache(4096)
def _plain(size: str) -> frozenset:
    """What a size is called, the way their own are noted: "Small" is S, "3X" 3XL, "W30 / L32" 30, "XS/S" both of them."""
    s = re.sub(rf"\b(?:{COUNTRY}|size)\b\.?", " ", tidy(size).lower())
    out = set()
    for p in re.split(r"[/,]|\s-\s", _two(s)[0] if _two(s)[1] else s):
        p = re.sub(r"^(\d{1,2})x$", r"\1xl", {"sm": "s", "md": "m", "med": "m", "lg": "l"}.get(p.strip(), p.strip()))
        out.add(p.upper() if re.fullmatch(r"\d+\s?[a-z]{1,2}", p) else K.size_said({"size": p}) or p.upper())
    return frozenset(out - {""})


def _is_size(row: dict, size: str, shoes: bool) -> bool:
    """Whether a row of a chart is this size of theirs, by its name or one of its other names. A shoe size is one of the US unless it says something else ("8.5", "42 EU", "26.5 cm")."""
    if not shoes:
        mine = _plain(size)
        return bool(mine & _plain(row["size"]) or mine & _plain(row.get("also") or ""))
    m = re.match(r"([\d.]+)\s*(EU|UK|cm)?", size)
    if not m:
        return False
    k, n = {"EU": "eu", "UK": "uk", "cm": "foot"}.get(m[2], "us"), float(m[1])
    both = [row.get(f"{k}_{w}") for w in ("men", "women")]
    x = [v for v in ([row.get(k)] if row.get(k) else both if all(both) else []) if None not in v]          # (nobody said whose sizes theirs are: it can be either)
    return any(v[0] - .05 <= n <= v[1] + .05 for v in x) if x else not any(row.get(k) for k in SIZES_OF) and not m[2] and _shoe(row["size"]) == [n, n]


def _their_shoe(row: dict, profile: dict) -> str:
    """The name of a row in the system they know, noted the way looks.size_said() does it: "8.5" for the US, "42 EU"."""
    system = str(profile.get("size_system") or "").lower()
    for k in (system, *(k for k in ("us", "eu", "uk") if profile.get(f"shoe_{k}")), "us", "eu", "uk"):
        both = [row.get(f"{k}_{w}") for w in ("men", "women")]
        if k in LANDS and (row.get(k) or all(both)):
            return (_count(row[k]) if row.get(k) else f"M {_count(both[0])} / W {_count(both[1])}") + ("" if k == "us" else f" {k.upper()}")
    return row["size"]


def _charts_for(piece: dict, kind_: str, profile: dict, charts: list) -> tuple:
    """(the charts of its brand that fit a piece, the best one first; for whom it is, "" when nobody said): the chart of this very product, then one for this kind of clothes, then the brand's for everything."""
    name, brand = set(_words(piece["name"])), brand_key(piece["brand"])
    sizing = str(profile.get("sizing") or "").lower()
    who = "women" if name & {"women", "womens", "woman"} else "men" if name & {"men", "mens", "man"} else sizing if sizing in ("men", "women") else ""
    out = []
    for c in charts if brand else []:
        line, type_, whose = set(_words(c.get("name"))), c.get("type") or "all", c.get("who") or "unisex"
        this = bool(line and name and (line <= name or name <= line))
        near = 3 if type_ == kind_ else 2 if type_ == "all" and kind_ != "shoes" else 1 if {type_, kind_} == {"tops", "jackets"} and c.get("kind") != "garment" else 0
        if not c.get("removed") and brand_key(c.get("brand")) == brand and near and (this or not line) and (whose == "unisex" or not who or whose == who):
            out.append((this, near, whose == who, c.get("at") or "", c.get("id") or 0, c))
    return [c for *_, c in sorted(out, key=lambda x: x[:5], reverse=True)], who


def _beside(size: str, f: Fitting, says: dict, key: str, at: int, profile: dict) -> str:
    """What the chart says (`says`, by the measurement `key`: step `at` of it), beside a size they wear already: "The chart says M for a 41 in chest."."""
    them = f"{'' if key in SEVERAL else 'a '}{say(f.me.cm[key], f.me.unit, key)} {f.me.called(key)}{' from ' + f.me.since[key] if key in f.me.since else ''}{f.me.end(key)}"
    if says["sure"] == "off":
        return f"The chart has nothing for {them}"
    rows, shoes = [f.row(n)[0] for n in range(len(f.steps)) if n == at or says["sure"] == "between" and f.family != "shoes" and f.name(n) in says["also"]], f.family == "shoes"
    names = [_their_shoe(r, profile) if shoes else r["size"] for r in rows]
    return f"The chart says {'between ' + ' and '.join(names) if names[1:] else 'the same' if _is_size(rows[0], size, shoes) else names[0]} for {them}"


def which(piece: dict, profile: dict, learned: list, charts: list, body: dict, today: str = "", unit: str = "in") -> dict:
    """The size to buy a piece in, and why: {"size", "also", "from": "rule" | "pieces" | "chart" | "", "lines", "chart": the id of the chart it's about, "sure"}. Clothes that fit beat numbers:
    first what they wrote down for its cut, then their own pieces of that brand and cut, then the brand's chart with their measurements; when these disagree, the lines say so.
    piece: an item, or {"brand", "name", "category", "fit"?, "sizes"?: what the shop has}; profile: size_profile; learned: looks.sizes(); charts: rows of size_charts; body: {key: {"cm", "at"}}."""
    i = {"name": "", "brand": "", "category": "", "fit": "", "subcategory": "", "size": ""} | {k: v for k, v in piece.items() if v is not None}
    kind_, how = K.cut(i)
    out = {"size": "", "also": [], "from": "", "lines": [], "chart": None, "sure": ""}
    if not kind_:
        return out
    shoes, offered = kind_ == "shoes", [str(s) for s in i.get("sizes") or []]
    there = {K.size_said(i | {"size": s}) for s in offered}
    wrote = K.size_for(i, profile, [], tuple(offered)) or K.size_for(i, profile, [])
    own = sorted((x for x in learned if (brand_key(x["brand"]), x["type"], x["cut"]) == (brand_key(i["brand"]), kind_, how)), key=lambda x: (not there or x["size"] in there, x["n"]), reverse=True) if i["brand"] else []
    # the chart: the first of the brand's that can say something for them
    says, f, key, at = None, None, "", 0
    fitting, who = _charts_for(i, kind_, profile, charts)
    for c in fitting:
        g = Fitting(for_who(c, who), body, (kind_, how), today, unit)
        answer, k, n = _says(g)
        if not says or answer["size"]:
            says, f, key, at, out["chart"], chart = answer, g, k, n, c.get("id"), c
        if answer["size"]:
            break
    seen = says and says["size"]
    if wrote or own:
        size = wrote or own[0]["size"]
        out |= {"size": size, "from": "rule" if wrote else "pieces", "sure": "yes"}
        if wrote:
            out["lines"].append(f"You wrote it down for {FOR.get((kind_, how), f'{how} {kind_}')}.")
            if own:
                n = own[0]["n"]
                out["lines"].append((f"The {n} pieces of theirs you have say the same." if n > 1 else "The one you have of theirs says the same.") if own[0]["size"] == size else f"But what you have of theirs is {own[0]['size']} ({n} piece{'s' * (n > 1)}).")
        else:
            n = own[0]["n"]
            out["lines"].append(f"From {n} piece{'s' * (n > 1)} of yours." if own[0].get("sure", 1) >= .75 else f"From {n} pieces of yours, which aren't all one size.")
            out["sure"] = "yes" if own[0].get("sure", 1) >= .6 else "between"
        if seen:
            out["lines"].append(_beside(size, f, says, key, at, profile))
    elif says:
        out |= {"size": says["size"], "also": says["also"], "from": "chart" if seen else "", "sure": says["sure"], "lines": list(says["lines"])}
        if seen and shoes:
            by = {r["size"]: _their_shoe(r, profile) for s in f.steps for r in s}
            out |= {"size": by[says["size"]], "also": [by[x] for x in says["also"]]}
        if seen and chart.get("type") not in (kind_, "all"):
            out["lines"].append(f"That's their chart for {chart['type']}.")
        if seen and not who and chart.get("who") in ("men", "women"):
            out["lines"].append(f"That's their {chart['who']}'s chart.")
    if out["size"] and offered and not (out["size"] in there or any(_plain(s) & _plain(out["size"]) for s in offered)):
        out["lines"].append(f"They don't have it in that size now, only in {', '.join(offered[:8])}.")
    return out


def habit(learned: list, charts: list, body: dict, today: str = "") -> str:
    """Whether they wear smaller or larger than the charts say, from the brands where both their own pieces and a chart say something: "At 3 of 3 brands you wear one size smaller than the chart says.".
    "" while that's fewer than two brands, or when it's sometimes one and sometimes the other. A hint beside an answer from a chart, never a reason to change it."""
    steps: dict = {}
    for x in learned:
        if brand_key(x["brand"]) in steps:
            continue
        if len({c.get("who") for c in charts if not c.get("removed") and brand_key(c.get("brand")) == brand_key(x["brand"])} & {"men", "women"}) > 1:
            continue                # (whose sizes they buy isn't known here, and the wrong chart would make a habit up)
        for c in _charts_for({"name": "", "brand": x["brand"]}, x["type"], {}, [c for c in charts if not c.get("name")])[0]:
            f = Fitting(c, body, (x["type"], x["cut"]), today, "in")
            says, _, at = _says(f)
            mine = next((n for n, rows in enumerate(f.steps) for r in rows if _is_size(r, x["size"], x["type"] == "shoes")), None)
            if says["sure"] in ("yes", "between") and mine is not None:
                near = [at, *(n for n in (at - 1, at + 1) if says["sure"] == "between" and 0 <= n < len(f.steps) and f.name(n) in says["also"])]
                steps[brand_key(x["brand"])] = 0 if mine in near else mine - at
                break
    small, large, n = [d for d in steps.values() if d < 0], [d for d in steps.values() if d > 0], len(steps)
    way = small if len(small) * 2 > n else large if len(large) * 2 > n else []
    if n < 2 or not way and len(small) + len(large):
        return ""
    if not way:
        return f"At {n} of {n} brands you wear what the chart says."
    much = "one size" if all(abs(d) == 1 for d in way) else "one or two sizes"
    return f"At {len(way)} of {n} brands you wear {much} {'smaller' if way is small else 'larger'} than the chart says."


# ---------------- a chart as text again ----------------
HEADINGS = {"neck": "Neck", "chest": "Chest", "waist": "Waist", "hips": "Hips", "thigh": "Thigh", "shoulders": "Shoulders", "sleeve": "Sleeve from the neck", "arm": "Arm", "inseam": "Inseam", "height": "Height", "foot": "Foot length", "length": "length", "rise": "rise", "hem": "hem"}


def as_text(chart: dict) -> str:
    """A chart as text with tabs, in the shop's unit: what they can change by hand. read_chart() reads it back as it was."""
    rows = json.loads(chart["rows"]) if isinstance(chart.get("rows"), str) else chart.get("rows") or []
    unit, keys = chart.get("unit") or "cm", list(dict.fromkeys(k for r in rows for k, v in r.items() if isinstance(v, (list, tuple))))

    def number(cm, key):
        x = cm / FACTOR[unit]
        if key.endswith("height") and unit == "in":
            return f"{int(round(x, 1) // 12)}'{round(round(x, 1) % 12, 1):g}\""
        d = next((d for d in range(3) if abs(round(round(x, d) * FACTOR[unit], 2) - cm) < .006), None)
        if d is None and abs(round(x * 16) / 16 * FACTOR[unit] - cm) < .006:         # (28 7/8)
            n, m = divmod(round(x * 16), 16)
            g = math.gcd(m, 16)
            return f"{n} {m // g}/{16 // g}"
        return f"{round(x, 3 if d is None else d):g}"

    def cell(v, key):
        lo, hi = v or (None, None)
        if key in SIZES_OF:
            return "" if lo is None else _count(v)
        a, b = (x if x is None else number(x, key) for x in (lo, hi))
        return "" if a is b is None else f"up to {b}" if a is None else f"{a}+" if b is None else a if a == b else f"{a} - {b}"

    def heading(k):
        if k in SIZES_OF:
            return k[:2].upper() + (f" {k[3:]}'s" if k[2:] else "")
        base, _, leg = k.removeprefix("g_").partition("_")
        name = f"{leg.capitalize()} {base}" if leg else HEADINGS[base]
        return f"{'Garment ' + name.lower() if k.startswith('g_') else name}{', around' if k.removeprefix('g_') in HALF else ''} ({unit})"
    lines = [["Size", *map(heading, keys)], *([f"{r['size']}{' (' + r['also'] + ')' if r.get('also') else ''}", *(cell(r.get(k), k) for k in keys)] for r in rows)]
    return "\n".join([] if chart.get("type") == "shoes" else [f"{'Garment' if chart.get('kind') == 'garment' else 'Body'} measurements"]) + "\n" * (chart.get("type") != "shoes") + "\n".join("\t".join(x) for x in lines)
