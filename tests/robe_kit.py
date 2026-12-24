"""An invented closet, a forecast and a few looks for the tests of the picks. No network."""
import datetime as dt, json, os, sys, tempfile, time, unittest
from pathlib import Path

TMP = tempfile.mkdtemp(); os.environ["DB_PATH"] = TMP + "/robe.db"; os.environ["LOGIN"] = "proxy"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robe", "app"))
import looks as K, server as W  # noqa: E402

day = lambda n: (dt.date.today() + dt.timedelta(days=n)).isoformat()
CLOSET = [  # name, color, category, type, layer, warmth, formality, for work (2: only), not for rain
    ("Cotton Tee", "White", "top", "tee", "base", 1, 1, 0, 0), ("Cotton Tee", "Black", "top", "tee", "base", 1, 1, 0, 0), ("Pocket Tee", "Green", "top", "tee", "base", 1, 1, 0, 0), ("Linen Shirt", "Light blue", "top", "shirt", "base or mid", 2, 3, 0, 0),
    ("Wool Sweater", "Navy", "top", "sweater", "mid", 3, 3, 0, 0), ("Ribbed Cardigan", "Gray", "top", "cardigan", "mid", 3, 3, 0, 0), ("Canvas Jacket", "Olive", "outer", "jacket", "outer", 3, 2, 0, 0), ("Waterproof Parka", "Yellow", "outer", "parka", "outer", 4, 2, 0, 0),
    ("Straight Jeans", "Blue", "bottom", "jeans", "", 2, 2, 0, 0), ("Pleated Trousers", "Gray", "bottom", "trousers", "", 2, 3, 1, 0), ("Pleated Trousers", "Black", "bottom", "trousers", "", 2, 3, 1, 0), ("Chinos", "Beige", "bottom", "chinos", "", 2, 3, 1, 0),
    ("Rain Boots", "Brown", "shoes", "boots", "", 3, 3, 1, 0), ("Penny Loafers", "Black", "shoes", "loafers", "", 2, 3, 1, 1), ("Court Sneakers", "White", "shoes", "sneakers", "", 2, 1, 0, 0),
    ("Clinic Polo", "White", "top", "polo", "base", 1, 3, 2, 0), ("Clinic Polo", "Teal", "top", "polo", "base", 1, 3, 2, 0), ("Clinic Polo", "Burgundy", "top", "polo", "base", 1, 3, 2, 0), ("Clinic Polo", "Navy", "top", "polo", "base", 1, 3, 2, 0)]
THEIRS = {"home": {"name": "Leeds, UK", "lat": 53.8, "lon": -1.55, "tz": "Europe/London", "country_iso": "GB"}, "temp": "F", "clock": "12", "runs": "warm", "setup_done": True, "work": {"on": True, "label": "Clinic", "rule": ""}}
piece = lambda slot, type, color, **k: {"slot": slot, "type": type, "color": color} | k
LOOKS = [{"id": "10000001", "scene": "outfit", "warmth": 3, "dressy": 2, "trick": "Olive over black.", "colors": "", "pieces": [piece("inner", "tee", "black"), piece("outer", "light jacket", "olive", worn="open"), piece("bottom", "jeans", "mid-wash denim"), piece("shoes", "low sneakers", "white")]}]


class Base(unittest.TestCase):
    def setUp(self):
        Path(TMP, "looks.json").write_text(json.dumps({"looks": LOOKS, "stats": {"colors": {}, "shoes": {}}, "source": ""})); W.init(); self.id = {}
        with W.db() as c:
            for t in ("items", "outfits", "outfit_items", "wear_log", "work_days", "work_at", "sites", "own_looks", "day_plans", "drafts", "jobs", "daily_picks", "forecast", "prefs"): c.execute(f"DELETE FROM {t}")
            for n, col, cat, sub, layer, warm, formal, work, dry in CLOSET:
                self.id[f"{col} {n}"] = i = W.insert_item(c, W.clean_item({"name": n, "color_name": col, "category": cat, "subcategory": sub, "layer_role": layer, "warmth": warm, "formality": formal})); c.execute("UPDATE items SET work=?, no_rain=? WHERE id=?", (work, dry, i))
        with W.change() as c: W.set_pref(c, "settings", THEIRS)
        with W.db() as c: W.use(c)
        self.forecast(66, 48)

    def forecast(self, hi, lo, rain=0, gust=8):
        W._WX.update(at=time.time(), tried=0, v={"now": [lo, lo], "hours": {}, "where": [53.8, -1.55], "days": [{"date": day(n), "high_f": hi, "low_f": lo, "rain_pct": rain, "gust_mph": gust} for n in range(-1, 3)]})

    def sql(self, q, *a):
        with W.db() as c: return c.execute(q, a).fetchall()

    def do(self, f, *a):
        with W.change() as c: return f(c, *a)
