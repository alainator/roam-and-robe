"""What the app knows about clothes: types, colors, how warm they are, short names, sizes. And the Looks: outfits put together by stylists, when there is a
file with some (data/looks.json, pictures in data/looks/; tools/looks/build.py makes it), how close this closet gets to each of them, and what they teach the
daily picks. Plain functions without a database: server.py hands in the items."""
from __future__ import annotations

import math
import re

from uniqlo import _size

# ---------------- colors: a rough shade for every color word, so "how near" is one number ----------------
RGB = {"white": (248, 248, 246), "off-white": (240, 236, 224), "cream": (234, 222, 196), "beige": (208, 190, 158), "tan": (176, 145, 104), "light gray": (196, 198, 200),
       "gray": (138, 141, 145), "charcoal": (72, 75, 80), "black": (28, 28, 31), "navy": (34, 44, 74), "blue": (52, 92, 158), "light blue": (164, 192, 222),
       "indigo": (42, 54, 92), "light-wash denim": (150, 180, 208), "mid-wash denim": (92, 124, 162), "dark-wash denim": (48, 66, 98), "black denim": (46, 47, 51),
       "gray denim": (94, 96, 100), "white denim": (238, 236, 228), "olive": (92, 90, 60), "green": (52, 112, 76), "dark green": (38, 68, 54), "light green": (176, 196, 164),
       "teal": (30, 88, 96), "brown": (112, 78, 54), "dark brown": (68, 50, 40), "rust": (156, 82, 46), "burgundy": (98, 32, 46), "red": (186, 42, 46), "pink": (226, 150, 158),
       "orange": (214, 112, 46), "yellow": (222, 184, 72), "purple": (104, 80, 128)}
FAMILY = {"white": "light", "off-white": "light", "cream": "light", "white denim": "light", "light gray": "gray", "gray": "gray", "charcoal": "dark", "black": "dark", "black denim": "dark",
          "gray denim": "dark", "navy": "navy", "indigo": "denim", "light-wash denim": "denim", "mid-wash denim": "denim", "dark-wash denim": "denim", "blue": "blue", "light blue": "blue",
          "olive": "earth", "brown": "earth", "dark brown": "earth", "tan": "earth", "beige": "earth", "rust": "warm", "green": "green", "dark green": "green", "light green": "green",
          "teal": "green", "burgundy": "warm", "red": "warm", "pink": "warm", "orange": "warm", "yellow": "warm", "purple": "warm"}
NEAR = {("light-wash denim", "mid-wash denim"): .75, ("dark-wash denim", "mid-wash denim"): .85, ("dark-wash denim", "light-wash denim"): .5, ("dark-wash denim", "navy"): .85, ("blue", "mid-wash denim"): .8,
        ("light blue", "light-wash denim"): .85, ("black", "black denim"): .95, ("charcoal", "gray denim"): .92, ("off-white", "white denim"): .95, ("black denim", "charcoal"): .85, ("dark-wash denim", "indigo"): .95,
        ("black denim", "gray denim"): .86, ("cream", "off-white"): .9, ("cream", "white"): .74, ("off-white", "white"): .93, ("light gray", "white"): .6, ("brown", "dark brown"): .84, ("beige", "tan"): .8, ("beige", "cream"): .74}


def _lab(rgb):
    r, g, b = ((c / 255) / 12.92 if c / 255 <= .04045 else ((c / 255 + .055) / 1.055) ** 2.4 for c in rgb)
    f = lambda t: t ** (1 / 3) if t > .008856 else 7.787 * t + 16 / 116
    x, y, z = f((.4124 * r + .3576 * g + .1805 * b) / .9505), f(.2126 * r + .7152 * g + .0722 * b), f((.0193 * r + .1192 * g + .9505 * b) / 1.089)
    return 116 * y - 16, 500 * (x - y), 200 * (y - z)


LAB = {k: _lab(v) for k, v in RGB.items()}


def color_sim(a: str, b: str) -> float:
    """1 the same color, about .7 a near shade, 0 nothing alike."""
    if a not in LAB or b not in LAB:
        return .4   # ("multi", or a color nobody noted)
    if a == b:
        return 1.0
    k = tuple(sorted((a, b)))
    return NEAR.get(k) or round(math.exp(-(math.dist(LAB[a], LAB[b]) / 30) ** 2), 3)


WORDS = [(r"washed black|black denim", "black"), (r"off[- ]?white|chalk", "off-white"), (r"natural|cream|ivory", "cream"), (r"dark gr[ae]y|charcoal|dark smoke", "charcoal"), (r"light gr[ae]y|warm ash|smoke", "light gray"),
         (r"deep green|dark green", "dark green"), (r"light green", "light green"), (r"teal", "teal"), (r"dark brown", "dark brown"), (r"rust", "rust"), (r"major|olive[- ]brown", "brown"), (r"olive", "olive"),
         (r"navy|midnight", "navy"), (r"bijou|dover|ocean|royal", "blue"), (r"periwinkle|light blue", "light blue"), (r"coral|pink|rose|blush|fuchsia|magenta", "pink"), (r"berry|wine|burgundy|maroon", "burgundy"), (r"crimson|\bred\b|scarlet", "red"),
         (r"beige", "beige"), (r"\btan\b|khaki|camel", "tan"), (r"brown", "brown"), (r"gr[ae]y", "gray"), (r"white", "white"), (r"black", "black"), (r"orange", "orange"), (r"yellow|mustard|\bgold", "yellow"), (r"purple|lilac|lavender|violet|plum", "purple"), (r"silver", "light gray"), (r"turquoise|petrol", "teal"), (r"mint|sage", "light green"), (r"indigo", "indigo"), (r"nude|sand|champagne", "beige"),
         (r"green", "green"), (r"blue", "blue")]


def color_of(name: str, kind: str = "") -> str:
    """A shop's or the closet's color name as one of the words above. Jeans and denim jackets get a denim shade."""
    n = (name or "").lower()
    if n.startswith("black"):
        c = "black"
    else:
        c = next((v for rx, v in WORDS if re.search(rx, n)), "multi")
    if kind in ("jeans", "denim jacket"):
        c = {"blue": "light-wash denim" if "light" in n else "mid-wash denim", "light blue": "light-wash denim", "navy": "dark-wash denim", "charcoal": "gray denim", "gray": "gray denim", "black": "black denim",
             "white": "white denim", "off-white": "white denim"}.get(c, c)
    elif kind == "shirt" and c == "blue" and "dark" not in n:
        c = "light blue"
    return c


# what the page paints a color as, for names a plain color word doesn't cover (the longest word that comes first in the name counts)
HEX = {"white": "#f4f4f0", "off white": "#ece6d6", "navy": "#1f2a44", "gray": "#8a8d91", "dark gray": "#4a4d52", "black": "#1a1a1a", "blue": "#5b7fae", "dark brown": "#4a3426", "brown": "#7a5a3d", "olive": "#6b6b3a", "gray check": "#8f9094", "beige": "#cdb991",
       "charcoal": "#3a3c40", "indigo": "#2c3566", "major (olive-brown)": "#6e6452", "red": "#b3202c", "royal blue": "#1f4fa8", "light periwinkle": "#b4c0e4", "periwinkle": "#8f9fd6", "grey": "#8a8d91", "coral": "#ee7f6d", "crimson": "#a3222f", "berry": "#8a2f55",
       "night teal": "#1d4650", "forest teal": "#1f5a52", "teal": "#2a7276", "ocean": "#3f7f9f", "warm ash": "#cfc8bc", "smoke": "#6f7276", "rust": "#8f4a2c", "tan": "#b98a5a"}
TONES = {a: k for k, v in {"black": "black, black denim", "gray": "gray, light gray, charcoal, gray denim", "white": "white, off-white, white denim", "navy": "navy, indigo, dark-wash denim", "blue": "blue, light blue, light-wash denim, mid-wash denim, teal",
                           "olive": "olive", "green": "green, dark green, light green", "brown": "brown, dark brown, tan, rust", "beige": "beige, cream", "red": "red, burgundy", "pink": "pink", "yellow": "yellow, orange", "purple": "purple"}.items() for a in v.split(", ")}


def hex_of(name: str) -> str:
    """"#1d4650" for a color's name, or "" when it says nothing ("see the photo")."""
    n = (name or "").strip().lower()
    hit = min((k for k in HEX if k in n), key=lambda k: (n.index(k), -len(k)), default=None)
    c = color_of(n)
    return HEX.get(n) or HEX.get(hit) or ("#%02x%02x%02x" % RGB[c] if c in RGB else "")


def color_said(i: dict) -> str:
    """The color as people say it (some brands have names of their own for it)."""
    c = re.split(r"[(,]", i.get("color_name") or "")[0].strip().lower()
    return {"off white": "off-white", "grey": "gray", "major": "olive-brown", "all black": "black", "natural": "cream", "dark smoke": "dark gray"}.get(c, c)


# ---------------- the closet's piece types ----------------
# {type: (category, layer, warmth 1-5, formality 1-5)}: the types the picks know, with sensible values for one they own nothing of yet
TYPES = {"tee": ("top", "base", 1, 1), "long-sleeve tee": ("top", "base", 2, 1), "tank top": ("top", "base", 1, 1), "polo": ("top", "base", 1, 2), "shirt": ("top", "base or mid", 2, 3), "turtleneck": ("top", "base", 2, 3),
         "blouse": ("top", "base", 1, 3), "bodysuit": ("top", "base", 1, 2), "overshirt": ("top", "mid", 3, 2), "sweater": ("top", "mid", 3, 3), "cardigan": ("top", "mid", 3, 3), "sweatshirt": ("top", "mid", 3, 1), "hoodie": ("top", "mid", 3, 1),
         "jacket": ("outer", "outer", 3, 2), "blazer": ("outer", "outer", 2, 4), "shell": ("outer", "outer", 2, 2), "vest": ("outer", "outer", 3, 2), "coat": ("outer", "outer", 4, 3), "down jacket": ("outer", "outer", 4, 2), "parka": ("outer", "outer", 4, 2),
         "jeans": ("bottom", "", 2, 1), "trousers": ("bottom", "", 2, 3), "chinos": ("bottom", "", 2, 2), "cargo pants": ("bottom", "", 2, 1), "sweatpants": ("bottom", "", 2, 1), "shorts": ("bottom", "", 1, 2), "skirt": ("bottom", "", 1, 2), "leggings": ("bottom", "", 2, 1),
         "dress": ("dress", "", 1, 3), "jumpsuit": ("dress", "", 2, 2),   # (one piece for the place of a top and a bottom)
         "sneakers": ("shoes", "", 2, 1), "boots": ("shoes", "", 3, 2), "loafers": ("shoes", "", 2, 3), "oxford": ("shoes", "", 2, 4), "dress shoe": ("shoes", "", 2, 4), "heels": ("shoes", "", 1, 4), "flats": ("shoes", "", 1, 3), "riding shoes": ("shoes", "", 2, 1), "sandals": ("shoes", "", 1, 1),
         "socks": ("accessory", "", 1, 2), "tights": ("accessory", "", 2, 2), "belt": ("accessory", "", 1, 4), "scarf": ("accessory", "", 2, 2), "hat": ("accessory", "", 1, 1), "gloves": ("accessory", "", 3, 2), "bag": ("accessory", "", 1, 2),
         "jewelry": ("accessory", "", 1, 3), "tie": ("accessory", "", 1, 4), "glasses": ("accessory", "", 1, 2), "watch": ("accessory", "", 1, 3)}
USUAL = {"top": "tee", "bottom": "trousers", "dress": "dress", "outer": "jacket", "shoes": "sneakers"}   # what a piece is taken for when they said only what it is roughly, and its name says nothing
SAME = {a: k for k, v in {   # other words for them, the looks' own (below) too
    "tee": "t-shirt, t shirt, tshirt, graphic tee, tee shirt", "long-sleeve tee": "long sleeve tee, long-sleeve t-shirt, long sleeve t-shirt", "tank top": "tank, camisole, cami, crop top, vest top", "blouse": "tunic, blouses", "polo": "polo shirt",
    "shirt": "oxford shirt, dress shirt, button-down, button-down shirt, linen shirt, denim shirt", "overshirt": "flannel, flannel shirt, shirt jacket, shacket", "sweater": "cable sweater, jumper, pullover, knit, knit vest",
    "sweatshirt": "crewneck, crewneck sweatshirt", "hoodie": "zip hoodie, hooded sweatshirt", "jacket": "light jacket, denim jacket, chore coat, fleece jacket, fleece, blouson, bomber, bomber jacket",
    "shell": "rain jacket, raincoat, windbreaker", "vest": "padded vest, gilet", "coat": "overcoat, wool coat", "down jacket": "puffer, puffer jacket, down", "trousers": "pants, slacks, dress pants, culottes, wide-leg pants", "skirt": "mini skirt, midi skirt, maxi skirt, pencil skirt, denim skirt, kilt", "leggings": "legging, tights pants, jeggings",
    "dress": "dresses, gown, maxi dress, midi dress, mini dress, shirt dress, summer dress, evening dress, sundress, wrap dress, kaftan, abaya, sari", "jumpsuit": "romper, jumpsuits, playsuit, overalls, dungarees, boilersuit, catsuit",
    "heels": "high heels, pumps, stilettos, court shoes, wedges", "flats": "ballet flats, ballerinas, ballet pumps, mules",
    "hat": "cap, beanie, baseball cap, sun hat", "bag": "handbag, tote, tote bag, backpack, clutch, purse, shoulder bag", "jewelry": "jewellery, necklace, earrings, bracelet, ring", "glasses": "sunglasses", "gloves": "mittens", "tights": "stockings, pantyhose", "scarf": "shawl, stole, scarves", "chinos": "chino, chino pants",
    "cargo pants": "cargos", "sweatpants": "sweat pants, joggers", "sneakers": "trainers, low sneakers, canvas sneakers, running shoes, high-tops", "boots": "chukka, chukkas, suede shoes, ankle boots",
    "oxford": "oxford shoes", "dress shoe": "leather shoes, derby, derbies, brogues", "sandals": "slides"}.items() for a in v.split(", ")}
SAYS = [("blouse", r"blouse|\btunic"), ("bodysuit", r"body ?suit"), ("long-sleeve tee", r"long[- ]sleeved? (t-?shirt|tee)"), ("tee", r"\bt-?shirts?\b|\btees?\b"), ("tank top", r"\btank\b|camisole|\bcami\b|crop top"), ("polo", r"\bpolo\b"), ("sweatshirt", r"sweat-?shirt"), ("hoodie", r"hood(ie|y|ed)"), ("cardigan", r"cardigan"),
        ("turtleneck", r"(turtle|mock|roll)[- ]?neck"), ("overshirt", r"over-?shirt|shacket|shirt jacket|flannel"), ("sweater", r"sweater|jumper|pullover|\bknit|lambswool|merino|cashmere|\baran\b"), ("shirt", r"shirt|button-?down|\boxford\b|poplin"),
        ("shell", r"^(?!.*((?<!un)(lined|insulat)|warm|fleece|\bdown\b|puff|padded|\bvest\b)).*(blocktech|uv protection|pocketable|packable|\bshell parka\b)"),   # (thin, whatever the shop calls it: "Pocketable UV Protection Parka")
        ("parka", r"parka"), ("vest", r"\bvest\b|gilet"), ("down jacket", r"\bdown\b|puffer"), ("shell", r"\bshell\b|rain ?(jacket|coat)|windbreaker|anorak"), ("blazer", r"blazer|sport ?coat"), ("coat", r"coat"), ("jacket", ""),   # (any outer layer is some jacket)
        ("jumpsuit", r"jumpsuit|romper|playsuit|overalls|dungarees|boiler ?suit"), ("dress", ""),   # (any other one-piece is some dress)
        ("skirt", r"skirt|\bkilt\b"), ("leggings", r"legging"), ("jeans", r"jeans|denim|selvedge"), ("shorts", r"\bshorts\b"), ("sweatpants", r"sweat ?pants|joggers"), ("chinos", r"chino"), ("cargo pants", r"cargo"), ("trousers", r"trousers|slacks|\bpants\b"),
        ("riding shoes", r"riding|motorcycle"), ("loafers", r"loafer|moccasin"), ("oxford", r"oxford"), ("dress shoe", r"derby|derbies|brogue|monk ?strap|cap toe|dress shoe"), ("boots", r"\bboots?\b|chukka"), ("heels", r"\bheels?\b|stiletto|\bpumps?\b|\bwedges?\b"), ("flats", r"\bflats?\b|ballerina|\bmules?\b"), ("sandals", r"sandal|slides\b"),
        ("sneakers", r"sneaker|trainer|chuck taylor|converse|\bdunk|running|\bcloud\b|skate"), ("socks", r"\bsocks?\b"), ("tights", r"\btights\b|stockings"), ("belt", r"\bbelt\b"), ("scarf", r"scarf|\bstole\b|shawl"), ("hat", r"\b(hat|cap|beanie)\b"), ("gloves", r"gloves?\b|mittens"),
        ("bag", r"\bbag\b|handbag|\btote\b|backpack|clutch|purse"), ("jewelry", r"necklace|earring|bracelet|\bring\b|jewel"), ("tie", r"\b(bow ?)?tie\b"), ("glasses", r"glasses"), ("watch", r"\bwatch\b")]


def kind(word: str) -> str:
    """A type as somebody typed it, as the one word the picks look for ("T-Shirts" are tees). A word they don't know stays as it is."""
    w = " ".join((word or "").lower().split())
    return next((k for x in (w, w.removesuffix("s"), w + "s") for k in (x if x in TYPES else SAME.get(x),) if k), w)


def guess(name: str, category: str) -> str:
    """The type a piece's name gives away ("Utility Overshirt"), or ""."""
    return next((k for k, rx in SAYS if TYPES[k][0] == category and re.search(rx, (name or "").lower())), "")


def type_of(i: dict) -> str:
    """A piece's type: as noted, else as far as its name says it. Outerwear with a word that isn't on the list is some coat or jacket too ("trench coat", "leather jacket"), and a one-piece some dress."""
    k = kind(i.get("subcategory"))
    return k if k in TYPES or k and i.get("category") not in ("outer", "dress") else guess(f"{k} {i.get('name') or ''}", i.get("category"))


def only_work(i: dict) -> bool:
    """A piece for work days and nothing else (a company polo, scrubs): `work` is 2. 1: for work too, 0: nobody said."""
    return i.get("work") == 2


def tone(i: dict) -> str:
    """The dot a piece is found under: black, white, gray, navy, blue, olive, green, brown, beige, red, pink, yellow, purple or ""."""
    denim = type_of(i) == "jacket" and "denim" in (i.get("name") or "").lower()
    return TONES.get(color_of(i.get("color_name") or "", "denim jacket" if denim else type_of(i)), "")


# ---------------- a few words for every piece: "Olive blouson", "Cream cable knit", "Tiger tee" ----------------
# (what the name says, the word for it, True: it needs no color). The first that fits; a type that isn't here is called what it is.
CALLED = [(r"\bcable\b", "cable knit", 0), (r"lambswool", "lambswool", 0), (r"cashmere", "cashmere", 0), (r"blouson", "blouson", 0), (r"flannel", "flannel", 0), (r"oxford shirt", "oxford", 0), (r"denim jacket", "denim jacket", 1), (r"down parka", "down parka", 1), (r"rain parka", "rain parka", 1), (r"trench", "trench coat", 0), (r"puffer", "puffer", 0),
          (r"cap toe", "cap-toes", 0), (r"chukka", "chukkas", 0), (r"ankle boots?", "ankle boots", 0), (r"\bdunk", "Dunks", 0), (r"chuck taylor|all star|converse", "Converse", 0), (r"derby|derbies", "derbies", 0),
          (r"(shirt|wrap|slip|maxi|midi|mini|knit|linen|summer|evening) dress", "{} dress", 0), (r"(pencil|midi|mini|maxi|pleated|denim|leather|wrap) skirt", "{} skirt", 0), (r"selvedge", "selvedge jeans", 0), (r"baggy jeans", "baggy jeans", 0), (r"(?<!t-)skinny jeans", "skinny jeans", 0), (r"\bwide\b.*\bchino", "wide chinos", 0), (r"\bcargo", "cargo pants", 0), (r"corduroy", "corduroys", 0), (r"\bwide\b.*(pants|trousers)", "wide pants", 0),
          (r"oversized.*(t-?shirt|tee)\b", "oversized tee", 0), (r"boxy cropped", "cropped tee", 0), (r"crew neck t", "crew tee", 0), (r"dry-ex|\bsport", "sport tee", 0), (r"camp[- ]collar", "camp shirt", 0), (r"linen shirt", "linen shirt", 0)]
SHOES = {"oxford": "oxfords", "dress shoe": "dress shoes"}   # (an oxford is a shirt as well)
NOT_CALLED = {"blouse", "blazer", "jumpsuit", "bag", "scarf", "hat", "gloves", "jewelry", "tie", "glasses", "watch", "tights", "socks", "belt"}   # (a cashmere scarf is a scarf)


def pack(i: dict) -> int:
    """How many pieces one entry stands for ("White Tee \u00d73" is three tees)."""
    m = re.search(r"\u00d7\s*(\d{1,2})\b", i.get("name") or "")
    return max(1, int(m[1])) if m else 1


def called(i: dict) -> tuple:
    """(color, the word for it, whether the word does without the color)."""
    name, kind_, color = i.get("name") or "", type_of(i), color_said(i).split("/")[0].strip()
    if i.get("category") == "keepsake" or kind_ not in TYPES:
        return color, re.sub(r"\s*\(.*?\)|\s*\u00d7.*$", "", name).strip() or kind_, True
    if re.search(r",.*,", i.get("color_name") or ""):
        color = "mixed"
    title = re.split(r"\s*\(|\s+(?:graphic|pocket|big-|t-shirt)", name.removeprefix("UT "), flags=re.I)[0] if kind_ == "tee" and re.search(r"^UT |graphic", name, re.I) else ""
    if title:   # (a print tee is known by what's on it)
        return color, " ".join(title.split()[:2]) + " tee", True
    word, alone = next(((w.format(*m.groups()), bool(a)) for rx, w, a in CALLED for m in [re.search(rx, name.lower())] if m and kind_ not in NOT_CALLED and ("tee" in w) <= (kind_ == "tee") and ("dress" in w) <= (kind_ == "dress") and ("skirt" in w) <= (kind_ == "skirt")), (SHOES.get(kind_, kind_), False))
    return color, word, alone


def plain(i: dict) -> str:
    """A piece inside a sentence, without what they can see: "the parka", "the flannel", "the jeans"."""
    word = called(i)[1]
    return next((w for w in ("tee", "parka", "jeans", "polo", "dress", "skirt") if word.endswith(" " + w)), word)


def said(i: dict) -> str:
    """"cream lambswool", "down parka": inside a sentence, with the color where it needs one. Their own name for it wins."""
    color, word, alone = called(i)
    return i.get("nick") or (word if alone or color == "mixed" else f"{color} {word}".strip())


def shorter(i: dict) -> list:
    """Its name in three words, the best way first: "Dark gray jeans", else "Brown oversized tee"; a print tee keeps what's on it ("Navy Tiger"), a shoe its name ("Dunks")."""
    color, word, _ = called(i)
    say = lambda *v: " ".join(" ".join(v).split())
    if word[:1].isupper():
        return [say(color, word.removesuffix(" tee")), word]
    return [say(color, *word.split()[-1:]), say(*color.split()[-1:], word)]


def tiles(items: list) -> dict:
    """{id: the few words under its picture}, three at most as long as that tells it from the others. Two of theirs with the same words get the color in front; a wish keeps its name."""
    up = lambda x: x[:1].upper() + x[1:]

    def words(i):
        color, word, _ = called(i)
        return said(i) if pack(i) < 2 else f"{color} {('tee' if word.endswith('tee') else word).removesuffix('s')}s \u00d7{pack(i)}".strip()
    out = {i["id"]: i.get("nick") or (i["name"] if i["status"] == "wishlist" else up(words(i))) for i in items}
    many: dict = {}
    for i in items:
        if i["status"] == "owned" and not i.get("nick"):
            many.setdefault(out[i["id"]], []).append(i)
    for same in many.values():
        if len(same) > 1:
            out |= {i["id"]: up(f"{called(i)[0]} {called(i)[1]}".strip()) for i in same if pack(i) < 2}
    for way in (0, 1):
        long_ = {i["id"]: up(shorter(i)[way]) for i in items if i["status"] != "wishlist" and not i.get("nick") and pack(i) < 2 and len(out[i["id"]].split()) > 3}
        taken = {(v, "") for k, v in out.items() if k not in long_} | {(v, out[k]) for k, v in long_.items()}   # (short name, the long one it's for)
        out |= {k: v for k, v in long_.items() if len(v.split()) < 4 and sum(v == x for x, _ in taken) == 1}   # (two that would be called the same stay as they are)
    return out


# ---------------- an outfit as one picture ----------------
# Where each piece lies, by the number of tops: on a stage 1 : 1.08; x, r, w in percent of its width, y, b, h, max of its height. t1 is the innermost top.(runner/pictures.py draws by the same table.)
FLAT = {"ratio": 1.08,
        "1": {"t1": {"x": 6, "y": 6, "w": 57, "max": 64}, "bottom": {"r": 5, "b": 4, "h": 64}, "shorts": {"r": 5, "b": 17, "h": 38}, "shoes": {"x": 6, "b": 5, "w": 42}},
        "2": {"t1": {"x": 43, "y": 3, "w": 47, "max": 52}, "t2": {"x": 4, "y": 12, "w": 55, "max": 58}, "bottom": {"r": 3, "b": 3, "h": 62}, "shorts": {"r": 3, "b": 17, "h": 36}, "shoes": {"x": 5, "b": 4, "w": 40}},
        "3": {"t1": {"x": 55, "y": 3, "w": 41, "max": 50}, "t2": {"x": 29, "y": 8, "w": 49, "max": 54}, "t3": {"x": 2, "y": 15, "w": 44, "max": 61}, "bottom": {"r": 2, "b": 3, "h": 60}, "shorts": {"r": 3, "b": 17, "h": 36}, "shoes": {"x": 26, "b": 4, "w": 36}}}
SHAPES = {"tee": "tee", "long-sleeve tee": "long-sleeve tee", "tank top": "tee", "polo": "polo", "shirt": "shirt", "overshirt": "shirt", "turtleneck": "sweater", "sweater": "sweater", "cardigan": "sweater", "sweatshirt": "sweatshirt", "hoodie": "sweatshirt", "jacket": "jacket",
          "blazer": "jacket", "shell": "jacket", "vest": "jacket", "coat": "parka", "down jacket": "parka", "parka": "parka", "jeans": "pants", "trousers": "pants", "chinos": "pants", "cargo pants": "pants", "sweatpants": "pants", "shorts": "shorts", "sneakers": "shoes",
          "boots": "boots", "loafers": "shoes", "oxford": "shoes", "dress shoe": "shoes", "riding shoes": "boots", "sandals": "shoes", "socks": "sock", "belt": "belt", "blouse": "shirt", "bodysuit": "long-sleeve tee", "leggings": "pants"}   # the drawing that stands in for a piece without a photo
PAGE_SHAPES = {"dress": "dress", "jumpsuit": "jumpsuit", "skirt": "skirt"}   # these only the page has: the helper isn't asked to draw them


def rank(i: dict) -> int:
    """How far out a piece is worn: 0 base, 1 base or mid, 2 mid, 3 jacket, 4 bottom (or a dress: it has the place of one), 5 shoes, 9 not in the picture."""
    layer = i.get("layer_role") or TYPES.get(type_of(i), ("", ""))[1]
    return {"top": 1 if "base" in layer and "mid" in layer else 2 if "mid" in layer else 0, "outer": 3, "bottom": 4, "dress": 4, "shoes": 5}.get(i.get("category"), 9)


# ---------------- laundry ----------------
# days of wear until a piece is due for the wash; what isn't here never is (jackets, shoes, belts, keepsakes)
WEARS = {"tee": 1, "long-sleeve tee": 1, "tank top": 1, "polo": 1, "shirt": 1, "socks": 1, "turtleneck": 2, "shorts": 3, "sweatpants": 3, "trousers": 4, "chinos": 4, "cargo pants": 4, "sweatshirt": 4, "hoodie": 4, "overshirt": 4, "sweater": 5, "cardigan": 5, "jeans": 6, "blouse": 1, "bodysuit": 1, "leggings": 1, "tights": 1, "dress": 2, "jumpsuit": 3, "skirt": 3}


def wears(i: dict) -> int:
    """What they said, else the usual for its type (0: never). A pack of three is due when all three were worn."""
    if i.get("wears") is not None:
        return int(i["wears"])
    return WEARS.get(type_of(i), 0) * pack(i)


# ---------------- kinds of clothes: what can stand in for what (both ways) ----------------
SWAP = {"tee": {"graphic tee": .82, "long-sleeve tee": .74, "tank": .6, "polo": .45}, "graphic tee": {"long-sleeve tee": .55, "tank": .5}, "polo": {"shirt": .55, "long-sleeve tee": .45},
        "shirt": {"denim shirt": .74, "flannel": .7, "overshirt": .72, "blouse": .85}, "blouse": {"polo": .4, "denim shirt": .55}, "bodysuit": {"tee": .8, "long-sleeve tee": .8, "tank": .7}, "dress": {"jumpsuit": .7}, "denim shirt": {"flannel": .66, "overshirt": .75, "denim jacket": .7}, "flannel": {"overshirt": .84}, "overshirt": {"light jacket": .62, "chore coat": .68, "denim jacket": .66},
        "turtleneck": {"sweater": .5, "tee": .3, "long-sleeve tee": .5}, "sweater": {"cable sweater": .86, "cardigan": .62, "sweatshirt": .76, "knit vest": .55, "hoodie": .5}, "cable sweater": {"cardigan": .55, "sweatshirt": .62, "knit vest": .5},
        "sweatshirt": {"hoodie": .74, "zip hoodie": .5, "cardigan": .45, "fleece jacket": .4}, "hoodie": {"zip hoodie": .8}, "zip hoodie": {"light jacket": .5, "fleece jacket": .55, "cardigan": .5}, "cardigan": {"overshirt": .5, "light jacket": .45},
        "light jacket": {"denim jacket": .68, "chore coat": .74, "shell": .72, "fleece jacket": .55, "blazer": .35}, "denim jacket": {"chore coat": .78}, "chore coat": {"blazer": .5, "shell": .5}, "fleece jacket": {"down jacket": .5},
        "down jacket": {"parka": .8, "padded vest": .5, "coat": .4}, "parka": {"coat": .55, "shell": .6}, "coat": {"blazer": .35},
        "jeans": {"trousers": .76, "chinos": .72, "cargo pants": .66, "sweatpants": .42}, "trousers": {"chinos": .92, "cargo pants": .66, "sweatpants": .5}, "chinos": {"cargo pants": .72, "sweatpants": .45}, "cargo pants": {"sweatpants": .5}, "leggings": {"sweatpants": .6},
        "low sneakers": {"canvas sneakers": .8, "running shoes": .66, "high-tops": .68}, "canvas sneakers": {"high-tops": .7, "running shoes": .5, "sandals": .3}, "high-tops": {"boots": .4}, "suede shoes": {"boots": .84, "leather shoes": .62, "loafers": .64, "low sneakers": .4},
        "leather shoes": {"loafers": .86, "boots": .64, "canvas sneakers": .52, "low sneakers": .56, "running shoes": .5}, "loafers": {"boots": .5, "canvas sneakers": .5, "low sneakers": .54, "running shoes": .46}}
FIT = {("wide", "straight"): .84, ("wide", "tapered"): .56, ("wide", "slim"): .5, ("straight", "tapered"): .84, ("straight", "slim"): .72, ("tapered", "slim"): .92}
TOPS = {"blouse", "bodysuit", "tee", "graphic tee", "long-sleeve tee", "tank", "polo", "shirt", "denim shirt", "flannel", "overshirt", "turtleneck", "sweater", "cable sweater", "cardigan", "sweatshirt", "hoodie", "zip hoodie", "knit vest",
        "light jacket", "denim jacket", "chore coat", "fleece jacket", "blazer", "down jacket", "padded vest", "parka", "coat", "shell"}
ONE_PIECE = ("dress", "jumpsuit")   # (in a look they have the place of the pants, and need no top)
# what a look can be made of, for whoever adds one: {what it's called on the page: its types}
OF_LOOKS = {"Tops": ("tee", "graphic tee", "long-sleeve tee", "tank", "polo", "shirt", "denim shirt", "blouse", "bodysuit", "turtleneck", "flannel", "overshirt", "sweater", "cable sweater", "knit vest", "cardigan", "sweatshirt", "hoodie", "zip hoodie"),
            "Jackets": ("light jacket", "denim jacket", "chore coat", "fleece jacket", "blazer", "padded vest", "shell", "down jacket", "parka", "coat"),
            "Bottoms": ("jeans", "trousers", "chinos", "cargo pants", "sweatpants", "shorts", "skirt", "leggings"), "One piece": ONE_PIECE,
            "Shoes": ("low sneakers", "canvas sneakers", "high-tops", "running shoes", "boots", "suede shoes", "leather shoes", "loafers", "heels", "flats", "sandals"),
            "Extras": ("belt", "socks", "tights", "scarf", "cap", "beanie", "hat", "bag", "backpack", "tie", "gloves", "glasses", "jewelry", "watch")}


def slots(types: list) -> list:
    """Where each piece of a look belongs, by its type and the order from the skin out: the first top is the inner one, the next the middle one; a second jacket or a third top is an extra."""
    out, tops, had = [], 0, set()
    for t in types:
        part = next((k for k, v in OF_LOOKS.items() if t in v), "Extras")
        if part == "Tops":
            slot, tops = ("inner", "mid", "outer")[tops] if tops < 3 else "extra", tops + 1
        else:
            slot = {"Jackets": "outer", "Bottoms": "bottom", "One piece": "bottom", "Shoes": "shoes"}.get(part, "extra")
        slot = "extra" if slot in had else slot
        had.add(slot)
        out.append(slot)
    return out


WEIGHT = {"bottom": 3.0, "outer": 3.0, "mid": 2.5, "inner": 1.6, "shoes": 1.6}


def swap(a: str, b: str) -> float:
    return 1.0 if a == b else SWAP.get(a, {}).get(b) or SWAP.get(b, {}).get(a) or 0.0


def piece_of(i: dict) -> dict | None:
    """A closet item in the looks' words; None for what isn't part of an outfit picture (what's only for work, keepsakes, socks, belts)."""
    name, fit = f"{i.get('brand') or ''} {i.get('name') or ''}".lower(), (i.get("fit") or "").lower()
    text = f"{name} {i.get('notes') or ''} {i.get('fabric') or ''}".lower()
    if i.get("category") not in ("top", "outer", "bottom", "dress", "shoes") or only_work(i):
        return None
    has = lambda rx: bool(re.search(rx, name))
    t = {"tee": "graphic tee" if has(r"\but\b|graphic") else "long-sleeve tee" if has("long sleeve") else "tee", "tank top": "tank", "shirt": "denim shirt" if has("denim") else "shirt", "overshirt": "flannel" if has("flannel") else "overshirt",
         "sweater": "cable sweater" if has(r"cable") else "sweater", "sweatshirt": "hoodie" if has("hood") else "sweatshirt", "hoodie": "zip hoodie" if has("zip") else "hoodie",
         "jacket": "denim jacket" if has("denim") else "chore coat" if has(r"chore|coverall") else "fleece jacket" if has("fleece") else "light jacket", "vest": "padded vest", "parka": "down jacket" if has("down") else "parka",
         "trousers": "cargo pants" if has("cargo") else "trousers",
         "sneakers": "canvas sneakers" if has(r"chuck|converse|all star|cons") and "leather" not in text else "high-tops" if has("high") else "running shoes" if has(r"cloud|run") else "low sneakers",
         "boots": "suede shoes" if "suede" in text else "boots", "riding shoes": "high-tops", "oxford": "leather shoes", "dress shoe": "leather shoes"}
    sub = type_of(i)
    if sub not in TYPES:   # (gym clothes, slippers, or a type nobody noted)
        return None
    t = t.get(sub, sub)
    cloth = "jeans" if t == "jeans" else "denim jacket" if t == "denim jacket" else "shirt" if t == "shirt" else ""
    return {"id": i["id"], "type": t, "color": color_of(i.get("color_name") or "", cloth), "check": "check" in f"{name} {i.get('color_name') or ''}".lower(), "pid": (i.get("product_id") or "").lstrip("E").split("-")[0], "code": i.get("color_code") or "",
            "fit": "wide" if re.search(r"loose|wide|baggy", fit + name) else "slim" if "slim" in fit else "tapered" if "tapered" in fit else "straight", "fitted": "fitted" in fit, "dressy": i.get("formality") or (2 if i["category"] == "shoes" else TYPES[sub][3]), "cat": i["category"], "warm": i.get("warmth") or TYPES[sub][2],
            "hood": "hood" in text, "sleek": "cap toe" in name, "sport": bool(re.search(r"dry-ex|\bsport\b", name)), "stack": bool(re.search(r"\b(no|don.?t|never) cuff", f"{text} {i.get('care_notes') or ''}".lower())), "cuff": cuff_said(i)}


def cuff_said(i: dict) -> str:
    """How they turn up a pair of pants with boots or high-tops, when they noted it: "single 1.5\u20132 in cuff with hi-tops or boots" is "One cuff, 1.5 to 2 inches"."""
    m = re.search(r"(?:([\d.]+)(?:\s*(?:-|\u2013|to)\s*([\d.]+))?\s*in(?:ch(?:es)?|\.)?\s+)?\bcuffs? with (?:[\w-]+ (?:or|and) )?(?:boots|hi(?:gh)?-?tops)", f"{i.get('notes') or ''} {i.get('care_notes') or ''}".lower())
    return "" if not m else "One cuff" + (f", {' to '.join(x for x in m.groups() if x)} inches" if m[1] else "")


def closet(items: list) -> list:
    return [p for p in (piece_of(i) for i in items if i.get("status") == "owned") if p]


def _sim(p: dict, o: dict, bottom_fit: str, open_layer: bool, dressy: int = 3) -> float:
    exact = p.get("pid") and p["pid"] == o["pid"]
    t = 1.0 if exact else swap(p["type"], o["type"])
    if not t:
        return 0.0
    if exact and p.get("code") and p["code"] == o["code"]:
        return 1.0
    c = color_sim(p["color"], o["color"])
    s = t * (.25 + .75 * c)
    if p["slot"] == "bottom" and p.get("fit") in ("wide", "straight", "tapered", "slim") and o["type"] != "shorts":
        s *= FIT.get((p["fit"], o["fit"])) or FIT.get((o["fit"], p["fit"])) or 1.0
    if (p.get("pattern") == "check") != o["check"] and p["slot"] != "shoes":
        s *= .86
    if p.get("pattern") == "stripe":
        s *= .84         # (nobody notes stripes)
    if o["cat"] == "shoes":      # polished shoes don't go with a print tee or shorts, trainers not with a blazer
        s *= (1, 1, .55, .35, .3)[min(4, max(0, o["dressy"] - dressy))] * (1 if dressy < 4 or o["dressy"] > 2 else .6)
    if o["sleek"] and bottom_fit == "wide":     # (their leather shoes under wide pants have round toes and thicker soles)
        s *= .85
    if o["sport"] and dressy > 1:
        s *= .6
    if o["fitted"] and p["slot"] == "inner" and not open_layer:
        s *= .72 if bottom_fit == "wide" else .93    # a fitted tee alone over wide jeans is another outfit than the one in the picture
    return s


def tied(p: dict) -> bool:
    """A sweater over the shoulders, a shirt round the waist: often the whole idea of the look."""
    return p["slot"] == "extra" and p["type"] in TOPS


def _under_tee(ps: list, k: int) -> bool:
    """Long sleeves showing under a tee: nothing with short sleeves, and nothing thick, can stand in for them."""
    return ps[k]["slot"] == "inner" and ps[k]["type"] not in ("tee", "graphic tee", "tank") and any(p["slot"] in ("mid", "outer") and p["type"] in ("tee", "graphic tee") for p in ps)


def _near(look: dict, k: int, pool: list, bfit: str, is_open: bool) -> dict:
    """{owned piece: how near it comes to piece k of a look}, only what could stand in for it (from 0.5)."""
    p, top, under = look["pieces"][k], look["pieces"][k]["slot"] in ("inner", "mid", "outer", "extra"), _under_tee(look["pieces"], k)
    return {o["id"]: s for o in pool if (o["type"] in TOPS) == top and (not under or o["type"] in ("long-sleeve tee", "turtleneck")) for s in [_sim(p, o, bfit, is_open, look["dressy"])] if s >= .5}


def match(look: dict, pool: list, rnd=None, tab: dict | None = None) -> dict:
    """The nearest version of a look from owned pieces: {"score": 0-1, "can": it's all there, "yours": [{"p": index of the look's piece, "id": item, "sim", "exact"}], "missing": [index]}.
    rnd: a random.Random, to get another of several pieces that fit about as well. tab: table(), which knows how near every piece is."""
    ps = look["pieces"]
    main = [k for k, p in enumerate(ps) if p["slot"] in WEIGHT or tied(p)]
    tops = [k for k in main if ps[k]["slot"] in ("inner", "mid", "outer")]
    bfit = next((ps[k].get("fit", "") for k in main if ps[k]["slot"] == "bottom"), "")
    is_open = any("open" in ps[k].get("worn", "") for k in tops if ps[k]["slot"] != "inner")
    w = {k: WEIGHT.get(ps[k]["slot"], 1.6) for k in main}
    if len(tops) == 1:
        w[tops[0]] = 3.0      # the only thing on top is what everybody sees
    used, yours, missing, got = set(), [], [], 0.0
    for k in sorted(main, key=lambda k: -w[k]):
        near = tab["rows"][look["id"]][k] if tab else _near(look, k, pool, bfit, is_open)
        cand = [(near[o["id"]], rnd.random() if rnd else -((o["id"] * 7 + int(look["id"][-3:])) % 11), o) for o in pool if o["id"] in near and o["id"] not in used]
        best = max(cand, key=(lambda x: x[0] + .1 * x[1]) if rnd else (lambda x: x[:2]), default=(0, 0, None))
        if best[0] < .5:
            missing.append(k)
            continue
        s, _, o = best
        used.add(o["id"])
        got += w[k] * s
        yours.append({"p": k, "id": o["id"], "sim": round(s, 2), "exact": bool(ps[k].get("pid") and ps[k]["pid"] == o["pid"])})
    score = got / sum(w.values()) if w else 0.0
    ok = {y["p"]: y["sim"] for y in yours}
    whole = any(ps[k]["slot"] == "bottom" for k in main) and tops or any(ps[k]["type"] in ONE_PIECE for k in main)
    all_there = bool(whole and not [k for k in missing if ps[k]["slot"] != "shoes"])
    return {"score": round(score, 3), "can": all_there and score >= .7, "whole": all_there, "yours": sorted(yours, key=lambda y: y["p"]), "missing": sorted(missing)}


def habits(tops: list, bottom: dict, shoes: dict) -> float:
    """What the stylists hardly ever do costs a drawn outfit a little (0 to about -0.8; never a ban). tops: closet pieces from the
    skin out. The counts: style/packs/uniqlo-stylists.md (342 different outfits)."""
    v, first, over = 0.0, tops[0], tops[1:]
    tee, printed = first["type"] in ("tee", "graphic tee"), first["type"] == "graphic tee"
    narrow = bottom["fit"] in ("slim", "tapered") and bottom["type"] != "shorts"
    colors = {p["color"] for p in [*tops, bottom]}
    v -= .3 * (first["type"] == "tee" and not over)                              # a plain tee and nothing else: 1 of 63 warm-day outfits
    v -= .2 * (printed and bool(over))                                           # something over a print tee: 4 of 57
    v -= .3 * (printed and any(p["check"] for p in over))                        # a print and a check: 3 of 342 have two patterns
    v -= .35 * (printed and narrow)                                              # a print tee with slim or tapered pants: 0 of 54
    v -= .25 * (narrow and tee and not over)                                     # with those, a collar or a sweater: 25 of 26
    v -= .2 * (tee and any(p["type"] == "shirt" for p in over))                  # a smooth shirt open over a tee: 1 of 55
    v -= .25 * (bottom["fit"] == "wide" and shoes["type"] == "canvas sneakers")  # flat canvas under wide jeans: 1 of 40
    v -= .3 * (bottom["color"].endswith("wash denim") and any(p["color"] == "light gray" for p in tops))   # light gray over blue jeans: 0 of 57
    v -= .25 * ("black" in colors and "navy" in colors)                          # black clothes with navy ones: 7 of 342
    return v


def temps(pieces: list) -> tuple:
    """(lowest, highest) °C for closet pieces of one outfit: rough, and for somebody who runs warm. (server.py moves the day for the others, see RUNS there.)"""
    outer = max((p["warm"] for p in pieces if p["cat"] == "outer"), default=0)
    mids = [p for p in pieces if p["cat"] == "top" and p["type"] not in ("tee", "graphic tee", "long-sleeve tee", "polo", "tank", "blouse", "bodysuit")]
    one = next((p for p in pieces if p["cat"] == "dress"), None)
    knit = any(p["type"] in ("sweater", "cable sweater", "cardigan", "sweatshirt", "hoodie", "zip hoodie", "turtleneck") for p in mids)
    if any(p["type"] == "shorts" for p in pieces):
        return (18, 28) if outer or mids else (21, 36)
    if outer >= 5:
        return -8, 7 if mids else 9
    if outer >= 4:
        return (1, 11) if mids else (6, 14)
    if outer:
        return (5, 14) if mids else (10, 19)
    if knit:
        return (8, 16) if len(mids) > 1 else (10, 18)
    if one:   # (a dress, by how warm it is itself)
        return (12, 22) if mids else {1: (19, 36), 2: (16, 29)}.get(one["warm"], (9, 22))
    if any(p["type"] == "skirt" and p["warm"] < 2 for p in pieces):
        return (16, 24) if mids else (19, 32)
    return (14, 22) if mids else (18, 29)


def table(looks: list, pool: list) -> dict:
    """How near every owned piece comes to every piece of every look, worked out once for many outfits: {"rows": {look id: {index of its piece: {item: 0.5-1}}},
    "names", "all": what each look's pieces weigh together, "most": {item: [the most it can add to each look]}}."""
    out = {"rows": {}, "names": [], "w": [], "all": [], "most": {o["id"]: [] for o in pool}}
    for l in looks:
        if l["scene"] != "outfit":
            continue
        ps = l["pieces"]
        bfit = next((p.get("fit", "") for p in ps if p["slot"] == "bottom"), "")
        is_open = any("open" in p.get("worn", "") for p in ps if p["slot"] in ("mid", "outer"))
        rows = {k: _near(l, k, pool, bfit, is_open) for k, p in enumerate(ps) if p["slot"] in WEIGHT or tied(p)}
        w = {k: WEIGHT.get(ps[k]["slot"], 1.6) for k in rows}
        out["rows"][l["id"]] = rows
        out["names"].append(l["id"])
        out["w"].append(w)
        out["all"].append(sum(w.values()))
        for i, m in out["most"].items():
            m.append(max((w[k] * r[i] for k, r in rows.items() if i in r), default=0.0))
    return out


def nearest(ids: list, tab: dict, tops: set, floor: float = .72) -> tuple | None:
    """The stylists' look an outfit resembles most: (its id, 0-1), or None. Both ways: pieces the look has and the outfit lacks count, and
    the other way round. tab: table(); tops: the ids of what's worn on top (one layer more makes another outfit)."""
    best, name = floor, None
    ids = [i for i in ids if i in tab["most"]]
    top = [sum(v) / a for *v, a in zip(*(tab["most"][i] for i in ids), tab["all"])]   # (no look can come nearer than this: most needn't be worked out)
    for n in sorted(range(len(top)), key=top.__getitem__, reverse=True):
        if top[n] < best:
            break
        got, hit = 0.0, set()
        for k, row in tab["rows"][tab["names"][n]].items():
            s, i = max(((row[i], i) for i in ids if i in row and i not in hit), default=(0.0, None))
            if i is not None:
                got += tab["w"][n][k] * s
                hit.add(i)
        v = got / (tab["all"][n] + sum(4 if i in tops else 1.6 for i in ids if i not in hit))
        if v >= best:
            best, name = v, tab["names"][n]
    return (name, round(best, 2)) if name else None


# ---------------- how a piece is worn ----------------
COLLAR = {"polo", "shirt", "denim shirt", "flannel", "overshirt"}
OPENS = {"shirt", "denim shirt", "flannel", "overshirt", "cardigan", "zip hoodie", "light jacket", "denim jacket", "chore coat", "fleece jacket", "blazer", "down jacket", "padded vest", "parka", "coat", "shell"}
BARE_ARMS = {"tee", "graphic tee", "tank", "polo", "padded vest", "knit vest"}


def worn_here(said: str, p: dict, covered: bool) -> str:
    """What a stylist did with a piece in a picture, as far as it can be done with this one, or "". The other words tell what the clothes in the picture
    look like ("pleated", "small print on the chest"), and theirs don't. p: a closet piece; covered: something is worn over it."""
    has, out = lambda rx: re.search(rx, said), []
    if p["cat"] == "top" and has(r"tucked"):
        out.append("untucked" if has("untucked") else "half tucked in" if has("half tucked") else "loosely tucked in" if has("loosely") else "tucked in")
    if p["type"] in OPENS and has(r"(^|, )(half )?open( in front)?(,|$)|hanging open|zip open"):
        out.append("half open" if has("half open") else "open")
    elif p["type"] in OPENS and has(r"\bclosed|zipped|(^|, )(buttoned|buttoned up|buttoned to the top)(,|$)"):
        out.append("buttoned" if p["type"] in COLLAR else "closed")
    if p["type"] in COLLAR and has(r"collar open|open at the (neck|collar)|neck open|top (buttons? )?open"):
        out.append("top button open")
    if p["type"] not in BARE_ARMS and p["cat"] in ("top", "outer") and has(r"sleeve|cuff") and has(r"pushed up|rolled|turned back|folded back"):
        out.append("sleeves pushed up" if has("pushed up") or p["type"] not in COLLAR else "sleeves rolled")
    if covered and has(r"show|only a line") and not has(r"nothing show"):
        parts = [w for w, yes in ((("collar" if p["type"] in COLLAR else "neck"), has(r"collar|neck|edge|line|zip")), ("hem", has(r"\bhem|tail|below")), ("cuffs", has(r"cuff|sleeve") and p["type"] not in BARE_ARMS and "sleeve" not in " ".join(out))) if yes]
        if parts:
            out.append(" and ".join([", ".join(parts[:-1]), parts[-1]] if parts[1:] else parts) + " showing")
    if p["hood"] and has(r"hood (down|out)"):
        out.append("hood " + has(r"hood (down|out)").group(1))
    if p["cat"] == "bottom" and p["type"] != "shorts" and not p["stack"] and not p["cuff"] and has(r"turned up|rolled up|cuffed"):   # (what they noted wins: "no cuff", or with which shoes)
        out.append("hems turned up once")
    return ", ".join(out)


def gap(look: dict, m: dict) -> int | None:
    """The one piece that's all that's in the way of a look (its index), or None: nothing, or more than one thing."""
    ok = {y["p"]: y["sim"] for y in m["yours"]}
    g = [k for k, p in enumerate(look["pieces"]) if (p["slot"] in ("inner", "mid", "outer", "bottom") or tied(p)) and ok.get(k, 0) < .56]
    return g[0] if len(g) == 1 and len(ok) >= 2 - (len(ok) == 1 and len(look["pieces"]) <= 3) else None


WORN_COLORS = {"light", "gray", "dark", "navy", "denim", "blue", "earth"}   # the quiet families nearly every closet is made of


def unlock(looks: list, pool: list, n: int = 6) -> list:
    """The pieces not owned that would complete the most looks:
    [{"type", "color" and "fit" (the most common), "colors": all of them, "looks": [ids], "products": [[name, product id, color code]]}].
    Not in a color they never wear, unless they have such a piece in it (a yellow sweater opens looks, but not theirs)."""
    got: dict = {}
    theirs = {(p["type"], FAMILY.get(p["color"])) for p in pool}
    for l in looks:
        if l["scene"] != "outfit":
            continue
        m = match(l, pool)
        k = None if m["can"] else gap(l, m)    # (what can be worn already doesn't count)
        p = l["pieces"][k] if k is not None else {}
        if p and (FAMILY.get(p["color"], "light") in WORN_COLORS or (p["type"], FAMILY.get(p["color"])) in theirs):
            got.setdefault((p["type"], FAMILY.get(p["color"], "multi")), []).append((l["id"], p))
    top = lambda v: max(sorted(set(v)), key=v.count) if v else ""
    out = []
    for v in sorted(got.values(), key=lambda v: -len(v))[:n]:
        ps = [p for _, p in v]
        prod = [(p["product"], p["pid"], p["code"]) for p in ps if p.get("pid")]
        cs = [p["color"] for p in ps]
        out.append({"type": ps[0]["type"], "color": top(cs), "colors": sorted(set(cs), key=lambda c: -cs.count(c)), "fit": top([p["fit"] for p in ps if p.get("fit") in ("wide", "straight", "slim", "oversized")]),
                    "looks": [i for i, _ in v], "products": sorted(set(prod), key=lambda q: -prod.count(q))[:3]})
    return out


# ---------------- what the looks teach: which color families and shoes go together more often than chance ----------------
def _roles(pieces: list) -> dict:
    """{"tee", "layer", "bottom", "shoes"}: the piece each role shows (the layer: what's worn over the first top)."""
    by = {}
    for p in pieces:
        r = {"inner": "tee", "mid": "layer", "outer": "outer", "bottom": "bottom", "shoes": "shoes"}.get(p["slot"])
        if r and r not in by:
            by[r] = p
    if "tee" not in by and "layer" in by:
        by["tee"] = by.pop("layer")
    return by


PAIRS = (("tee", "bottom"), ("layer", "bottom"), ("outer", "bottom"), ("layer", "tee"), ("outer", "tee"), ("outer", "layer"), ("shoes", "bottom"))


def learn(looks: list) -> dict:
    """{"colors": {"tee|bottom": {"light|denim": lift}}, "shoes": {"wide|suede shoes": lift}}: log2 of how much more often than chance, -1 to 1."""
    col, shoe, n, m = {}, {}, 0, 0
    for l in looks:
        if l["scene"] not in ("outfit", "partly visible") or l["dressy"] > 3:
            continue
        by = _roles(l["pieces"])
        for a, b in PAIRS:
            if a in by and b in by:
                x, y = FAMILY.get(by[a]["color"]), FAMILY.get(by[b]["color"])
                if x and y:
                    t = col.setdefault(f"{a}|{b}", {})
                    t[(x, y)] = t.get((x, y), 0) + 1
        if "shoes" in by and by.get("bottom", {}).get("fit") in ("wide", "straight", "tapered", "slim"):
            k = (by["bottom"]["fit"], by["shoes"]["type"])
            shoe[k] = shoe.get(k, 0) + 1

    def lift(t):
        tot = sum(t.values())
        a, b = {}, {}
        for (x, y), v in t.items():
            a[x], b[y] = a.get(x, 0) + v, b.get(y, 0) + v
        return {f"{x}|{y}": round(max(-1.0, min(1.0, math.log2((t.get((x, y), 0) + 2) / (a[x] * b[y] / tot + 2)))), 2) for x in a for y in b if a[x] * b[y] / tot >= 1.5 or t.get((x, y), 0) >= 3}
    return {"colors": {k: lift(t) for k, t in col.items()}, "shoes": lift(shoe)}


def style_score(pieces: list, stats: dict) -> float:
    """How a set of closet pieces ({"slot", "type", "color", "fit"}) sits with what the stylists do: -1 to 1, 0 when they don't say."""
    by, v = _roles(pieces), []
    for a, b in PAIRS:
        if a in by and b in by:
            x = (stats.get("colors") or {}).get(f"{a}|{b}", {}).get(f"{FAMILY.get(by[a]['color'])}|{FAMILY.get(by[b]['color'])}")
            if x is not None:
                v.append(x)
    if "shoes" in by and "bottom" in by:
        x = (stats.get("shoes") or {}).get(f"{by['bottom'].get('fit')}|{by['shoes']['type']}")
        if x is not None:
            v.append(x * 1.5)
    return round(max(-1.0, min(1.0, sum(v) / len(v))), 3) if v else 0.0


# ---------------- one piece more: what it would add ----------------
OUTER = r"jacket|parka|coat\b|blazer|blouson|\bvest\b|\bshell\b|anorak|windbreaker|puffer"
NOT_WORN_HERE = r"beanie|\bcap\b(?! toe)|\bhat\b|scarf|gloves?\b|\bbag\b|\btie\b|glasses|umbrella|underwear|boxer|briefs|pajama|slippers"   # (a knit beanie is no sweater)


def what_is(name: str) -> tuple:
    """(category, type) of a piece in a shop, as far as its name says it; ("", "") when it doesn't. (Every outer layer is "some jacket" to guess(), so that comes last.)"""
    if re.search(NOT_WORN_HERE, name or "", re.I):
        return "accessory", guess(name, "accessory")
    if re.search(r"\bdress(es)?\b(?! (shirt|pants|shoes?|trousers|socks|boots?))|\bgown\b|" + dict(SAYS)["jumpsuit"], name or "", re.I):
        return "dress", guess(name, "dress")
    outer = re.search(OUTER, name or "", re.I) and guess(name, "top") != "overshirt"
    shoes = re.search(r"\bshoes?\b|sneaker|\bboots?\b(?!.?cut)|loafer|sandal|derby|cap toe|\bheels\b|stiletto|ballerina|ballet flats", name or "", re.I)   # (an oxford can be both)
    for cat in ("shoes",) if shoes else ("outer",) if outer else ("top", "bottom", "accessory"):
        if guess(name, cat):
            return cat, guess(name, cat)
    return ("shoes", "") if shoes else ("", "")


def alike(a: dict, b: dict) -> float:
    """How near two closet pieces come to being the same thing (0 to 1)."""
    if a["pid"] and a["pid"] == b["pid"] and a["code"] and a["code"] == b["code"]:
        return 1.0
    v = swap(a["type"], b["type"]) * (.25 + .75 * color_sim(a["color"], b["color"]))
    if a["cat"] == "bottom" and a["type"] != "shorts":
        v *= FIT.get((a["fit"], b["fit"])) or FIT.get((b["fit"], a["fit"])) or 1.0
    return v * (.86 if a["check"] != b["check"] else 1) * (.85 if a["fitted"] != b["fitted"] else 1)


def can_wear(looks: list, pool: list, tab: dict) -> set:
    """The ids of the looks these pieces are enough for. tab: table() of these pieces (more in it don't matter)."""
    return {l["id"] for l in looks if l["id"] in tab["rows"] and match(l, pool, None, tab)["can"]}


def opens(looks: list, pool: list, tab: dict, now: set, piece: dict) -> list:
    """[(look, its match)], the nearest first: what could be worn with one piece more and can't without it. now: can_wear() of the pool."""
    mine, out = table(looks, [piece])["rows"], []
    for l in looks:
        rows = mine.get(l["id"])
        if rows and l["id"] not in now and any(rows.values()):
            m = match(l, [*pool, piece], None, {"rows": {l["id"]: {k: tab["rows"][l["id"]][k] | r for k, r in rows.items()}}})
            if m["can"]:
                out.append((l, m))
    return sorted(out, key=lambda x: -x[1]["score"])


# ---------------- sizes ----------------
def size_said(i: dict) -> str:
    """A size as one word: "S" out of "S, regular length", "8.5" out of "M 8.5" or "41 EU / 8.5 US" (shoes), "26.5 cm", "39 EU", "6 UK"; "" when there's none."""
    if i.get("category") != "shoes":
        return _size(i.get("size"))
    s = re.sub(r"\(.*?\)", " ", (i.get("size") or "").lower())
    m = re.search(r"\bus\s*(?:m\s*)?(\d{1,2}(?:\.5)?)\b|\b(\d{1,2}(?:\.5)?)\s*us\b|^\s*(?:[mw](?:(?:om)?en'?s)?\s*)?(\d{1,2}(?:\.5)?)\s*$", s)
    us = next((x for x in m.groups() if x), "") if m else ""
    cm = re.search(r"\b(\d{2}(?:\.\d)?)\s*cm\b", s)
    here = re.search(r"\b(eu|uk)\s*(\d{1,2}(?:\.5)?)\b|\b(\d{1,2}(?:\.5)?)\s*(eu|uk)\b|^\s*((?:3[4-9]|4\d|50)(?:\.5)?)\s*$", s)
    return us if us and 4 <= float(us) <= 16 else f"{cm[1]} cm" if cm else f"{here[2] or here[3] or here[5]} {(here[1] or here[4] or 'eu').upper()}" if here else ""


def cut(i: dict) -> tuple:
    """(tops, jackets, pants or shoes; its cut), the way sizes differ: ("tops", "boxy"). ("", "") for what has no size of its own kind."""
    text, t = f"{i.get('fit') or ''} {i.get('name') or ''}".lower(), type_of(i)
    has = lambda rx: bool(re.search(rx, text))
    cat = i.get("category")
    if cat == "top":
        return "tops", "fitted" if has(r"fitted|\bslim\b") else "boxy" if has(r"\bboxy\b|cropped") else "oversized" if has(r"oversized|big.silhouette") else "regular"
    if cat == "bottom":
        return "pants", "shorts" if t == "shorts" else "wide" if has(r"\bwide\b|loose|baggy") else "slim" if has(r"slim|tapered|skinny") else "straight"
    return {"outer": ("jackets", "regular"), "shoes": ("shoes", ""), "dress": ("dresses", "")}.get(cat, ("", ""))


def sizes(items: list, today: str) -> list:
    """What their own pieces say about their size, by brand and cut, most pieces first: [{"brand", "type", "cut", "size", "sure": its share, "n": pieces, "ids"}].
    Every piece of a pack counts; half when it was bought more than two years ago, more when it fits right, not at all when it's too small or too big."""
    got: dict = {}
    for i in items:
        size, (kind_, how) = size_said(i), cut(i)
        if i["status"] == "owned" and kind_ and size and i["brand"]:
            old = bool(i["purchase_date"]) and i["purchase_date"] < f"{int(today[:4]) - 2}{today[4:]}"[:len(i["purchase_date"])]
            w = pack(i) * (.5 if old else 1) * {"right": 1.5, "small": 0, "big": 0}.get(i.get("fits"), 1)
            scale = "cm" if "cm" in size else "number" if size[0].isdigit() else "letter"   # (30 and S can be the same pants)
            got.setdefault((i["brand"], kind_, how, scale), []).append((size, w, i))
    out = []
    for (brand, kind_, how, _), v in got.items():
        by: dict = {}
        for size, w, _i in v:
            by[size] = by.get(size, 0) + w
        best = max(by, key=lambda s: by[s])
        if by[best]:
            out.append({"brand": brand, "type": kind_, "cut": how, "size": best, "sure": round(by[best] / sum(by.values()), 2), "n": sum(pack(i) for *_, i in v), "ids": [i["id"] for *_, i in v]})
    return sorted(out, key=lambda x: (-x["n"], x["brand"], x["cut"], x["size"]))


RULES = {("tops", "fitted"): ("top_fitted",), ("tops", "boxy"): ("top_boxy_cropped",), ("tops", "oversized"): ("top_oversized",), ("tops", "regular"): ("top_regular",), ("jackets", "regular"): ("outerwear",),
         ("pants", "wide"): ("pants_wide_alpha", "pants_waist"), ("pants", "straight"): ("pants_waist", "pants_wide_alpha"), ("pants", "slim"): ("pants_waist", "pants_wide_alpha"), ("pants", "shorts"): ("pants_waist", "pants_wide_alpha"),
         ("dresses", ""): ("dress", "top_regular"), ("shoes", ""): ("shoe_us", "shoe_eu", "shoe_uk", "shoe_cm")}


def size_for(i: dict, profile: dict, learned: list, offered: tuple = ()) -> str:
    """The size to buy a piece in: what they wrote down for its cut, else what their own pieces of that brand say, else "". offered: the sizes a shop has of it
    (some pants come as 30, others as S)."""
    kind_, how = cut(i)
    unit = lambda k: {"shoe_cm": " cm", "shoe_eu": " EU", "shoe_uk": " UK"}.get(k, "")
    as_said = lambda k: size_said({"category": "shoes", "size": profile[k] + (unit(k) if unit(k).strip().lower() not in profile[k].lower() else "")} if kind_ == "shoes" else {"size": profile[k]})
    can = [as_said(k) for k in RULES.get((kind_, how), ()) if profile.get(k)]
    can += [x["size"] for x in learned if (x["brand"].lower(), x["type"], x["cut"]) == ((i.get("brand") or "").lower(), kind_, how)]
    have = {size_said(i | {"size": s}) for s in offered}
    return next((s for s in can if s and (not have or s in have)), "")
