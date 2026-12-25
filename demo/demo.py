#!/usr/bin/env python3
"""Claude's trips and closet, to look around in before you install anything:  python3 demo/demo.py
Then open http://127.0.0.1:8080 (Roam) and http://127.0.0.1:8081 (Robe). Needs only Python 3.11 or newer. Everything lives in a temporary folder and is gone
when you stop it (Ctrl+C). Claude doesn't exist as a traveler: the trips, prices and bookings are made up, the clothes and places are generated pictures.
Nothing is asked on the web, and there's no login, so it only answers on this machine."""
import datetime as dt, json, os, shutil, signal, subprocess, sys, tempfile, threading, time, urllib.request
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
PORTS = {"roam": int(os.environ.get("ROAM_PORT") or 8080), "robe": int(os.environ.get("ROBE_PORT") or 8081)}
today = dt.date.today(); near = lambda n: (today + dt.timedelta(days=n)).isoformat()

# ---- the closet: file -> (brand, name, color, category, type, layer, warmth, formality, size, price). The number of a piece is its place in this list
T, B, O, S, A = "top", "bottom", "outer", "shoes", "accessory"
CLOSET = {
    "tee-cream": ("Plainsong", "Heavy Tee", "Cream", T, "tee", "base", 1, 1, "M", 28), "tee-ink": ("Plainsong", "Heavy Tee", "Black", T, "tee", "base", 1, 1, "M", 28),
    "tee-clay": ("Plainsong", "Pocket Tee", "Terracotta", T, "tee", "base", 1, 1, "M", 32), "tee-stripe": ("Quayside", "Sailor Tee", "Navy stripe", T, "tee", "base", 2, 2, "M", 48),
    "oxford-blue": ("Marginalia", "Oxford Shirt", "Light blue", T, "shirt", "base or mid", 2, 3, "M", 72), "linen-white": ("Marginalia", "Linen Shirt", "Off white", T, "shirt", "base or mid", 1, 3, "M", 78),
    "flannel-check": ("Marginalia", "Brushed Flannel", "Rust check", T, "flannel", "base or mid", 2, 2, "M", 70), "overshirt-olive": ("Fieldnote", "Twill Overshirt", "Olive", T, "overshirt", "mid", 3, 2, "M", 98),
    "sweater-oat": ("Quayside", "Fisherman Sweater", "Oatmeal", T, "sweater", "mid", 3, 3, "M", 130), "sweater-clay": ("Quayside", "Lambswool Crew", "Terracotta", T, "sweater", "mid", 3, 3, "M", 89),
    "cardigan-ink": ("Quayside", "Shawl Cardigan", "Navy", T, "cardigan", "mid", 3, 3, "M", 140), "coat-camel": ("Fieldnote", "Long Wool Coat", "Camel", O, "coat", "outer", 4, 4, "M", 290),
    "jacket-chore": ("Fieldnote", "Chore Jacket", "Indigo", O, "jacket", "outer", 3, 2, "M", 120), "rain-shell": ("Fieldnote", "Rain Shell", "Slate blue", O, "shell", "outer", 2, 2, "M", 160),
    "jeans-indigo": ("Longhand", "Straight Jeans", "Indigo", B, "jeans", "", 2, 1, "32", 98), "trousers-gray": ("Longhand", "Pleated Wool Trousers", "Charcoal", B, "trousers", "", 3, 4, "32", 120),
    "chinos-sand": ("Longhand", "Easy Chinos", "Sand", B, "chinos", "", 2, 2, "32", 74), "cords-brown": ("Longhand", "Corduroys", "Tobacco brown", B, "corduroys", "", 3, 2, "32", 86),
    "sneakers-white": ("Footnote", "Court Sneakers", "White", S, "sneakers", "", 1, 1, "9", 90), "boots-brown": ("Footnote", "Lace-up Boots", "Brown", S, "boots", "", 3, 2, "9", 210), "loafers-black": ("Footnote", "Penny Loafers", "Black", S, "loafers", "", 2, 4, "9", 150),
    "scarf-clay": ("Quayside", "Wool Scarf", "Terracotta", A, "scarf", "", 3, 2, "", 45)}
N = {k: n for n, k in enumerate(CLOSET, 1)}; ids = lambda text: [N[k] for k in text.split()]
PICKS = [("Camel coat, oat sweater, brown cords", "coat-camel sweater-oat cords-brown boots-brown", "Tone on tone", "Cold until ten, then clear. The coat does the work outside, the sweater is enough at the desk.", ["Leave the coat open once the sun is out", "Let the sweater hem show"], ["Layer: oat sweater", "Outside: camel coat"], "Oat, camel and tobacco are one family; nothing shouts.", "Three neighbors of one color always look considered."),
         ("Clay sweater over a blue oxford, gray trousers", "sweater-clay oxford-blue trousers-gray loafers-black", "Smart, not stiff", "The collar and a finger of the hem show, so it looks put together without a jacket.", ["Collar inside the sweater, hem out", "Push the sleeves up indoors"], ["Base: blue oxford", "Layer: clay sweater"], "One warm color, everything else calm.", "Give the loudest piece quiet company."),
         ("Olive overshirt, cream tee, indigo jeans", "overshirt-olive tee-cream jeans-indigo sneakers-white", "Easy layers", "For errands and a long lunch. The overshirt comes off when it warms up.", ["Leave the overshirt open", "Roll the jeans once"], ["Base: cream tee", "Layer: olive overshirt"], "Olive and indigo are both quiet; cream keeps them fresh.", "One layer you can take off is all a day like this needs.")]
OUTFITS = [("Library day", "Reading and writing", 6, 15, "The cardigan with the good pockets.", "cardigan-ink tee-stripe chinos-sand loafers-black"), ("Snow walk", "Cold and dry", -12, 4, "Scarf twice around.", "coat-camel sweater-oat cords-brown boots-brown scarf-clay"),
           ("Rain and errands", "Wet and windy", 6, 15, "The shell goes over everything.", "rain-shell flannel-check jeans-indigo boots-brown"), ("Dinner with friends", "Evening out", 8, 20, "", "sweater-clay oxford-blue trousers-gray loafers-black"),
           ("Warm afternoon", "Casual, warm", 20, 32, "Sleeves rolled twice.", "linen-white chinos-sand sneakers-white"), ("Saturday market", "Errands, dry", 9, 19, "Tote bag.", "overshirt-olive tee-cream jeans-indigo sneakers-white"), ("Workshop", "Making things", 10, 20, "", "jacket-chore tee-ink jeans-indigo boots-brown")]
WORN = ((-1, 5), (-2, 0), (-3, 3), (-4, 1), (-5, 6), (-6, 2), (-8, 0), (-9, 5), (-12, 3), (-15, 6))
WISHES = [("Marginalia", "Corduroy Shirt", "Dark green", T, "shirt", "base or mid", 2, 2, "M", 84), ("Longhand", "Wide Linen Trousers", "Off white", B, "trousers", "", 1, 3, "32", 92), ("Quayside", "Merino Turtleneck", "Charcoal", T, "sweater", "mid", 3, 3, "M", 95), ("Footnote", "Suede Chukkas", "Sand", S, "boots", "", 2, 3, "9", 165)]
BODY = {"height": "6'1", "chest": "39", "waist": "33", "low_waist": "34", "hips": "39 1/2", "sleeve": "35", "inseam": "33", "foot": "27.5 cm"}
CHARTS = [("Marginalia", "tops", "Size\tChest (in)\tSleeve (in)\nS\t35-37\t33\nM\t38-40\t34 1/2\nL\t41-43\t35 1/2\nXL\t44-46\t36 1/2"), ("Longhand", "pants", "Size\tWaist (in)\tHips (in)\tInseam (in)\n30\t30-31\t36-37\t32\n32\t32-33\t38-39\t32\n34\t34-35\t40-41\t34\n36\t36-37\t42-43\t34")]

# ---- the trips. The first one is five weeks away, whenever this runs
fri = today + dt.timedelta(days=(4 - today.weekday()) % 7 + 35); go = lambda n, t="": (fri + dt.timedelta(days=n)).isoformat() + t
Y = fri.year if fri.month < 9 else fri.year + 1; d = lambda m, n: f"{Y}-{m:02d}-{n:02d}"
IDEAS = [("montreal", "Montréal: snow, bagels and bookshops", "Montréal", "CAN", "short", go(0), go(3), 268, "YUL", "", "A long weekend of warm rooms and cold streets: small presses, wood-fired bagels, jazz in a cellar."),
         ("kyoto", "Kyoto: maple leaves and paper shops", "Kyoto", "JPN", "long", d(11, 12), d(11, 22), 940, "KIX", "Autumn illuminations", "The gardens are open in the evening, and the old paper makers sell by the sheet."),
         ("edinburgh", "Edinburgh: a city full of books", "Edinburgh", "GBR", "long", d(8, 20), d(8, 29), 710, "EDI", "The book festival", "Readings all day, stories in the pubs at night, a hill in the middle for thinking."),
         ("lisbon", "Lisbon: tiles, trams and late dinners", "Lisbon", "PRT", "short", d(6, 3), d(6, 8), 612, "LIS", "", "Every wall has a pattern. Sardines on the street from June on."),
         ("bergen", "Bergen: rain, wharf and fish soup", "Bergen", "NOR", "short", d(9, 3), d(9, 8), 690, "BGO", "", "It rains, and that's the point: a good shell, a warm bakery, the train over the mountains."),
         ("valparaiso", "Valparaíso: murals up every staircase", "Valparaíso", "CHL", "long", d(10, 2), d(10, 11), 880, "SCL", "", "A poet's house, a hundred staircases, the ocean at the end of each street."),
         ("ljubljana", "Ljubljana: a slow week by the river", "Ljubljana", "SVN", "long", d(7, 9), d(7, 18), 790, "LJU", "", "A capital you can cross in twenty minutes, with a market kitchen on Fridays."),
         ("naoshima", "Naoshima: an island of quiet museums", "Naoshima", "JPN", "long", d(4, 9), d(4, 18), 965, "TAK", "", "Concrete, daylight and the sea. Museums with three paintings and a lot of room.")]
PACK = [("Clothes", [("Camel coat", "1", "worn on the plane", "coat-camel"), ("Oat fisherman sweater", "1", "warm enough for the evening walk", "sweater-oat"), ("Clay lambswool sweater", "1", "for dinner", "sweater-clay"), ("Blue oxford shirt", "1", "under the clay sweater", "oxford-blue"), ("Cream tee", "2", "", "tee-cream"),
                     ("Brown cords", "1", "worn on the plane", "cords-brown"), ("Charcoal trousers", "1", "", "trousers-gray"), ("Brown boots", "1 pair", "worn on the plane", "boots-brown"), ("Clay scarf", "1", "minus nine on Saturday", "scarf-clay"), ("Wool socks", "4 pairs", "", ""), ("Underwear", "4", "", "")]),
        ("Toiletries", [("Hand cream", "1", "dry, cold air", ""), ("Toothbrush and paste", "1 set", "", ""), ("Lip balm", "1", "", "")]), ("Tech", [("Phone charger", "1", "", ""), ("Power bank", "1", "the cold drains the phone", ""), ("Headphones", "1", "", "")]), ("Documents", [("Passport", "1", "", ""), ("Card without foreign fees", "1", "", "")]), ("Small things", [("A novel for the plane", "1", "and room for two more on the way back", ""), ("Tote bag", "1", "for the bookshops", "")])]
WEAR = [("Friday: the flight and a first walk", "coat-camel sweater-oat cords-brown boots-brown"), ("Saturday: bookshops, then jazz", "sweater-clay oxford-blue trousers-gray boots-brown"), ("Sunday: bagels and the hill", "coat-camel tee-cream cords-brown boots-brown")]


def silent(M): M.H.log_message = lambda *a: None


def robe():
    os.environ.update(DB_PATH=os.environ["DEMO"] + "/robe.db", APP="robe", APP_NAME="Robe", LOGIN="proxy"); sys.path.insert(0, str(ROOT / "robe/app"))
    import server as W
    silent(W); W.init()
    with W.change() as c: W.set_settings(c, {"home": {"name": "Chicago", "lat": 41.88, "lon": -87.63, "tz": "", "country_iso": "US"}, "setup_done": True, "about": "Reads on trains. Likes warm, earthy colors and one good coat."})
    days = [(48, 33, 5), (45, 31, 10), (41, 30, 70), (44, 32, 20), (47, 35, 5), (50, 37, 10), (46, 34, 40)]
    W.ask_weather = lambda *a: {"now": [38, 34], "hours": {}, "where": [41.88, -87.63], "days": [{"date": near(n), "high_f": h, "low_f": l, "rain_pct": r, "gust_mph": 12} for n, (h, l, r) in enumerate(days)]}
    with W.change() as c:
        for n, (file, v) in enumerate(list(CLOSET.items()) + [("", w) for w in WISHES], 1):
            brand, name, color, cat, kind, layer, warmth, formality, size, price = v
            i = W.insert_item(c, W.clean_item({"brand": brand, "name": name, "color_name": color, "category": cat, "subcategory": kind, "layer_role": layer, "warmth": warmth, "formality": formality, "size": size, "price": price} | ({"purchase_date": f"{today.year - 1}-{n % 12 + 1:02d}"} if file else {"status": "wishlist"})))
            assert i == n
            if file:   # the photo is the cut-out itself: there's no other one
                data = (HERE / f"clothes/{file}.webp").read_bytes(); W.new_photo(c, i, data, "")
                src = c.execute("SELECT path FROM item_images WHERE item_id=? AND kind='main'", (i,)).fetchone()[0]; w, h = SIZES[file]
                name = W.new_name(i, data); (W.IMG_DIR / name).write_bytes(data)
                W.did(c, {"task": {"kind": "cut", "item": i, "photo": src}, "ok": True, "result": {"pic": name, "w": w, "h": h, "sure": True}})
        for name, occ, lo, hi, notes, p in OUTFITS: W.save_outfit(c, {"name": name, "occasion": occ, "min_temp_c": lo, "max_temp_c": hi, "notes": notes, "items": [{"item_id": i} for i in ids(p)]})
        for n, k in WORN: W.log_wear(c, {"date": near(n), "item_ids": ids(OUTFITS[k][5])})
    with W.change() as c:   # the lookbook: days they liked, two of them with a (made-up) photo
        for n in (-2, -3, -4, -6): W.verdict(c, {"date": near(n), "said": "good"})
        for n, file, name, place, note in ((-3, "dinner", "Dinner with friends", "The corner table", "Two compliments for the sweater. The loafers are fine for the walk home."), (-4, "snow-walk", "First snow", "Along the lake", "Warm enough until the wind turned. Next time the scarf.")):
            W.book_photo(c, (HERE / f"book/{file}.jpg").read_bytes(), near(n), ""); W.change_page(c, "d" + near(n), {"name": name, "place": place, "note": note})
    with W.change() as c:   # the wishlist in lists of its own, Claude's measurements and two size charts (all invented)
        first = len(CLOSET) + 1; W.sort_wishes(c, {"lists": [{"id": 1, "name": "For Montréal"}, {"id": 2, "name": "Someday"}], "knew": [1, 2], "shelf": {str(first): 1, str(first + 1): 2, str(first + 2): 1, str(first + 3): 2}})
        W.set_fit(c, {"unit": "in", "body": {k: {"value": v} for k, v in BODY.items()}})
        for brand, kind, table in CHARTS: W.add_chart(c, W.a_chart({"brand": brand, "who": "men", "type": kind, "text": table}))
    W.store_picks([[{"name": n, "item_ids": ids(p), "influence": style, "why": why, "wear": wear, "layers": layers, "colors": colors, "tip": tip} for n, p, style, why, wear, layers, colors, tip in PICKS]])
    return W


def roam():
    os.environ.update(DB_PATH=os.environ["DEMO"] + "/roam.db", APP="roam", APP_NAME="Roam", LOGIN="proxy"); sys.path.insert(0, str(ROOT / "roam/app"))
    import server as M
    silent(M); M.init()
    with M.db() as c:
        for t in ("visited", "holidays"): c.execute(f"DELETE FROM {t}")
    srv = M.Server(("127.0.0.1", PORTS["roam"]), M.H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    def call(m, p, b=None):
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORTS['roam']}{p}", json.dumps(b).encode() if b is not None else None, {"Content-Type": "application/json"}, method=m)) as r: return json.loads(r.read())
    call("PUT", "/api/settings", {"setup_done": True, "home": {"name": "Chicago", "tz": "America/Chicago", "country_iso": "USA", "lat": 41.88, "lon": -87.63}, "home_airports": ["ORD"], "currency": "USD", "time_off": "yearly", "leave_unit": "days", "hours_per_day": 8, "pto_per_year": 200, "pto_balance": 144, "balance_as_of": near(-3), "carry_over": 200, "sick": False, "onsite": False,
                                  "about": "Claude. Travels for bookshops, long walks and places where people explain things to each other."})
    call("POST", "/api/runner/hello", {"claude": True, "browser": True, "push": True})
    call("PUT", "/api/holidays", [{"date": d(5, 31), "name": "Memorial Day"}, {"date": d(7, 5), "name": "Independence Day"}, {"date": d(9, 6), "name": "Labor Day"}, {"date": d(11, 25), "name": "Thanksgiving"}])
    for _, title, place, iso, kind, a, z, usd, to, ev, why in IDEAS:
        ws, we = (dt.date.fromisoformat(a) + dt.timedelta(1)).isoformat(), z
        call("POST", "/api/ideas", {"title": title, "place": place, "country_iso": iso, "kind": kind, "fly_out": a, "fly_back": z, "window_start": ws, "window_end": we, "fly_into": to, "event_name": ev, "event_summary": "", "why": why})
    ideas = {i["title"]: i for i in call("GET", "/api/state")["ideas"]}
    def job(kind, result, params, **k):
        with M.db() as c: c.execute("INSERT INTO jobs (kind, idea_id, trip_id, params, status, result, created, finished) VALUES (?,?,?,?,'done',?,datetime('now','-1 day'),datetime('now','-1 day'))", (kind, k.get("idea"), k.get("trip"), json.dumps(params), json.dumps(result)))
        M.CHANGES += 1
    def photo(key, file):
        big = (HERE / f"places/{file}.webp").read_bytes(); name = M.tasks.keep(M.PICS, big)
        with M.LOCK, M.db() as c: M.tasks.did(c, {"task": {"kind": "photo", "key": key}, "ok": True, "result": {"pics": [{"big": name, "small": name, "w": 1200, "h": 686, "title": "", "author": "generated for this demo", "license": ""}]}}, M.PICS, M.FILES, dt.datetime.now())
        M.CHANGES += 1
    for file, title, place, iso, kind, a, z, usd, to, ev, why in IDEAS:
        job("flights", {"status": "ok", "price_label": ("low", "typical")[usd % 4 > 0], "options": [{"price_usd": usd, "airlines": "Airline", "stops": 0 if usd < 700 else 1, "depart": "5:40 PM"}]}, {"from": "ORD", "to": to, "depart": a, "return": z, "adults": 1}, idea=ideas[title]["id"]); photo(f"idea:{ideas[title]['id']}", file)
    for n, k in enumerate((0, 2, 1), 1):
        i = ideas[IDEAS[k][1]]; call("POST", "/api/trips", {"name": i["title"], "start": i["window_start"], "end": i["window_end"], "city": IDEAS[k][2], "country_iso": IDEAS[k][3], "fly_out": i["fly_out"], "fly_back": i["fly_back"], "idea_id": i["id"], "use_sick": False}); photo(f"trip:{n}", IDEAS[k][0])
    call("PUT", f"/api/ideas/{ideas[IDEAS[3][1]]['id']}", {"status": "liked"})
    call("POST", "/api/trips/1/bookings", {"kind": "flight", "title": "Evening flight to Montréal", "provider": "airline", "start": go(0, "T18:20"), "end": go(0, "T21:30"), "confirmation": "CLAUDE", "total_usd": 268}); call("POST", "/api/trips/1/bookings", {"kind": "flight", "title": "Flight home to Chicago", "provider": "airline", "start": go(3, "T19:10"), "end": go(3, "T20:55"), "confirmation": "CLAUDE"}); call("POST", "/api/trips/1/bookings", {"kind": "hotel", "title": "The Reading Room Inn", "provider": "hotel site", "place": "Montréal", "start": go(0, "T22:30"), "end": go(3), "confirmation": "0451-B", "total_usd": 390, "cancel_by": go(-7)})
    call("PUT", "/api/trips/1/stays", {"stays": [{"place": "Montréal, Canada", "check_in": go(0), "check_out": go(3)}]})
    job("brief", {"status": "ok", "deadlines": [{"date": near(9), "item": "Reserve the jazz cellar for Saturday"}], "checklist": [{"item": "Download the map for offline use"}, {"item": "eSIM for Canada"}], "entry": [], "on_the_ground": [{"topic": "Money", "detail": "Canadian dollars; cards almost everywhere."}], "phrases": [{"english": "Thank you", "local": "Merci", "say": "mehr-SEE"}], "places": []}, {"mode": "initial", "fly_out": go(0), "fly_back": go(3)}, trip=1)
    pieces = [{"id": N[k], "short": f"{v[2]} {v[4]}", "name": v[1], "color": v[2], "category": v[3], "kind": v[4], "pic": M.tasks.keep(M.PICS, (HERE / f"clothes/{k}.webp").read_bytes()), "w": SIZES[k][0], "h": SIZES[k][1], "src": k} for k, v in CLOSET.items()]
    with M.LOCK, M.db() as c: M.tasks.closet_in(c, {"pieces": pieces, "all": list(N.values())}, M.PICS, today.isoformat())
    job("prep", {"status": "ok", "bags": "One small backpack", "bag_choice": "One small backpack", "weather_summary": "Clear and very cold, snow on Saturday night.", "packing": [{"category": c, "items": [{"item": a, "qty": q, "why": w} | ({"ids": [N[k]]} if k else {}) for a, q, w, k in l]} for c, l in PACK], "outfits": [{"for": f, "ids": ids(p)} for f, p in WEAR], "clothing": "Warm layers; one good coat.",
                 "weather": {"mode": "climate", "places": [{"place": "Montréal, Canada", "climate": {"avg_high_f": 24, "avg_low_f": 9, "avg_high_c": -4, "avg_low_c": -13, "hottest_f": 38, "coldest_f": -8, "rainy_day_pct": 12, "daylight_hours": 9.6}}]}}, {"fly_out": go(0), "fly_back": go(3)}, trip=1)
    for k, (f, p) in enumerate(WEAR, 1):
        if (HERE / f"wear/{k}.webp").exists():
            name = M.tasks.keep(M.PICS, (HERE / f"wear/{k}.webp").read_bytes())
            with M.LOCK, M.db() as c: M.tasks.did(c, {"task": {"kind": "wear", "trip": 1, "ids": ids(p)}, "ok": True, "result": {"pic": name}}, M.PICS, M.FILES, dt.datetime.now())
    M.CHANGES += 1; call("PUT", "/api/trips/1/ticks", {"list": "pack", "items": [{"item": x, "qty": "9", "done": True} for x in ("Passport", "A novel for the plane", "Headphones", "Wool socks")]}); call("POST", "/api/trips/1/reminders", {"date": near(4), "item": "Finish the book before packing two more"})
    return None


SIZES = json.loads((HERE / "clothes/sizes.json").read_text())
if __name__ == "__main__":
    if len(sys.argv) > 1:   # one of the two: both call their program server.py, so each has its own process
        other = {"roam": "robe", "robe": "roam"}[sys.argv[1]]; os.environ.update(PARTNER_NAME=other.title(), PARTNER_URL=f"http://127.0.0.1:{PORTS[other]}/")
        M = {"roam": roam, "robe": robe}[sys.argv[1]]()
        if M: M.Server(("127.0.0.1", PORTS["robe"]), M.H).serve_forever()
        else: threading.Event().wait()
    else:
        tmp = tempfile.mkdtemp(prefix="roam-robe-demo-"); run = []; signal.signal(signal.SIGTERM, signal.default_int_handler)
        try:
            for a in PORTS: (Path(tmp) / a).mkdir(); run.append(subprocess.Popen([sys.executable, "-B", __file__, a], env=os.environ | {"DEMO": f"{tmp}/{a}"}))
            print(f"Claude's trips: http://127.0.0.1:{PORTS['roam']}\nClaude's closet: http://127.0.0.1:{PORTS['robe']}\nCtrl+C stops both and throws everything away.", flush=True)
            while all(p.poll() is None for p in run): time.sleep(.5)
        except KeyboardInterrupt: pass
        finally:
            for p in run: p.terminate()
            for p in run: p.wait()
            shutil.rmtree(tmp, ignore_errors=True)
