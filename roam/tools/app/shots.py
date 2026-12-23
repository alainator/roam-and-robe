#!/usr/bin/env python3
"""The pictures of the app in its manifest (icons/shot-*.png: what the phone shows before installing). Again after a change of the look:  python3 roam/tools/app/shots.py
Everything in them is MADE UP: trips nobody plans, in a database of its own in a temporary folder, on a free port of 127.0.0.1. The real data is never opened, and nothing is asked on the web."""
import atexit, datetime as dt, json, os, shutil, sys, tempfile, threading, urllib.request
from pathlib import Path
sys.dont_write_bytecode = True
TMP = tempfile.mkdtemp(prefix="travel-shots-"); atexit.register(shutil.rmtree, TMP, True); os.environ["DB_PATH"] = TMP + "/roam.db"; os.environ["LOGIN"] = "proxy"
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "app")]
import server as T  # noqa: E402
from icons import EXE, WWW  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
T.H.log_message = lambda *a: None; T.init()
with T.db() as c:
    for t in ("visited", "holidays"): c.execute(f"DELETE FROM {t}")
srv = T.Server(("127.0.0.1", 0), T.H); threading.Thread(target=srv.serve_forever, daemon=True).start(); BASE = f"http://127.0.0.1:{srv.server_address[1]}"
def call(m, p, b=None):
    with urllib.request.urlopen(urllib.request.Request(BASE + p, json.dumps(b).encode() if b is not None else None, {"Content-Type": "application/json"}, method=m)) as r: return json.loads(r.read())
Y = dt.date.today().year + 1; d = lambda m, n, t="": f"{Y}-{m:02d}-{n:02d}{t}"; today = dt.date.today(); near = lambda n: (today + dt.timedelta(days=n)).isoformat()
call("PUT", "/api/settings", {"setup_done": True, "home": {"name": "Leeds", "tz": "Europe/London", "country_iso": "GBR", "lat": 53.8, "lon": -1.55}, "home_airports": ["LBA"], "currency": "GBP", "time_off": "yearly", "pto_per_year": 200, "pto_balance": 112, "carry_over": 40})
call("POST", "/api/runner/hello", {"claude": True, "browser": True, "push": True})
call("PUT", "/api/holidays", [{"date": d(5, 31), "name": "Spring Bank Holiday"}, {"date": d(9, 6), "name": "Summer Bank Holiday"}, {"date": d(11, 25), "name": "Autumn"}])
NAMES = [("PRT", "Portugal", 1), ("GBR", "United Kingdom", 2), ("ITA", "Italy", 2), ("SVN", "Slovenia", 1), ("CHL", "Chile", 2), ("MAR", "Morocco", 2), ("NOR", "Norway", 1), ("GRC", "Greece", 1), ("ARG", "Argentina", 1), ("EST", "Estonia", 1)]
with T.db() as c: c.execute("INSERT INTO risk_cache VALUES ('countries:/countries?limit=1000&skip=0', ?, ?)", (T.time.time() + 9e8, json.dumps({"data": [{"iso_code": i, "name": n, "advisory_level": l} for i, n, l in NAMES]})))
IDEAS = [("Lisbon: grilled sardines and street parties", "Lisbon", "PRT", "Spring Bank Holiday", "short", d(6, 10), d(6, 15), 684, "LIS", "Santo António"), ("Palermo: a saint's cart rolls through the old town", "Palermo", "ITA", "Summer", "long", d(7, 9), d(7, 18), 912, "PMO", "Festino di Santa Rosalia"),
         ("Ljubljana: open-air kitchens by the river", "Ljubljana", "SVN", "Summer", "short", d(6, 24), d(6, 29), 846, "LJU", "Open Kitchen"), ("Edinburgh: three weeks of stages", "Edinburgh", "GBR", "Summer Bank Holiday", "short", d(8, 26), d(8, 31), 733, "EDI", "The Fringe"),
         ("Bergen: fjord light and fish soup", "Bergen", "NOR", "Summer Bank Holiday", "long", d(9, 3), d(9, 12), 798, "BGO", ""), ("Athens: late dinners and rooftop films", "Athens", "GRC", "Summer Bank Holiday", "long", d(9, 4), d(9, 13), 869, "ATH", ""),
         ("Valparaíso: hills, murals and pisco", "Valparaíso", "CHL", "Autumn", "long", d(11, 19), d(11, 28), 1048, "SCL", ""), ("Buenos Aires: tango in the milongas", "Buenos Aires", "ARG", "Autumn", "long", d(11, 20), d(11, 29), 1112, "EZE", ""), ("Marrakesh: night market and mint tea", "Marrakesh", "MAR", "Autumn", "short", d(11, 24), d(11, 29), 934, "RAK", "")]
for title, place, iso, hol, kind, a, z, usd, to, ev in IDEAS:
    ws, we = (dt.date.fromisoformat(a) + dt.timedelta(1)).isoformat(), (dt.date.fromisoformat(z) - dt.timedelta(1)).isoformat()
    call("POST", "/api/ideas", {"title": title, "place": place, "country_iso": iso, "holiday": hol, "kind": kind, "fly_out": a, "fly_back": z, "window_start": ws, "window_end": we, "fly_into": to, "event_name": ev, "event_summary": "", "why": "Lively streets, good food and short walks."})
ideas = {i["title"]: i for i in call("GET", "/api/state")["ideas"]}
def job(kind, result, params, **k):
    with T.db() as c: c.execute("INSERT INTO jobs (kind, idea_id, trip_id, params, status, result, created, finished) VALUES (?,?,?,?,'done',?,datetime('now','-1 day'),datetime('now','-1 day'))", (kind, k.get("idea"), k.get("trip"), json.dumps(params), json.dumps(result)))
    T.CHANGES += 1
for title, place, iso, hol, kind, a, z, usd, to, ev in IDEAS: job("flights", {"status": "ok", "price_label": ("low", "typical", "typical")[usd % 3], "options": [{"price_usd": usd, "airlines": "Airline", "stops": 1, "depart": "5:40 PM"}]}, {"from": "LBA", "to": to, "depart": a, "return": z, "adults": 1}, idea=ideas[title]["id"])
call("PUT", f"/api/ideas/{ideas[IDEAS[3][0]]['id']}", {"status": "liked"}); call("PUT", f"/api/ideas/{ideas[IDEAS[1][0]]['id']}", {"status": "liked"})
i = ideas[IDEAS[0][0]]; call("POST", "/api/trips", {"name": i["title"], "start": i["window_start"], "end": i["window_end"], "city": "Lisbon", "country_iso": "PRT", "fly_out": i["fly_out"], "fly_back": i["fly_back"], "idea_id": i["id"], "use_sick": True})
call("POST", "/api/trips/1/bookings", {"kind": "flight", "title": "Evening flight to Lisbon", "provider": "airline", "start": d(6, 10, "T17:40"), "end": d(6, 15, "T19:05"), "confirmation": "K3T9QX", "total_usd": 684}); call("POST", "/api/trips/1/bookings", {"kind": "hotel", "title": "Casa da Graça", "provider": "hotel site", "place": "Lisbon", "start": d(6, 11, "T15:00"), "end": d(6, 15), "confirmation": "7741-A", "total_usd": 520, "cancel_by": d(6, 4)})
call("PUT", "/api/trips/1/stays", {"stays": [{"place": "Lisbon, Portugal", "check_in": d(6, 11), "check_out": d(6, 15)}]})
job("brief", {"status": "ok", "deadlines": [{"date": near(12), "item": "Reserve a table for the night of the 12th"}, {"date": near(33), "item": "Buy the train tickets to Sintra"}], "checklist": [{"item": "Tell the bank you're traveling"}, {"item": "Download the map for offline use"}, {"item": "eSIM for Portugal"}], "entry": [{"item": "Visa", "applies": "no", "detail": "Not needed for a short visit.", "official_url": "https://travel.state.gov"}],
    "on_the_ground": [{"topic": "Money", "detail": "Euro; cards almost everywhere."}], "phrases": [{"english": "Thank you", "local": "Obrigado", "say": "oh-bree-GAH-doo"}], "places": [{"name": "Miradouro da Graça", "kind": "sight", "city": "Lisbon"}]}, {"mode": "initial", "fly_out": d(6, 10), "fly_back": d(6, 15)}, trip=1)
PACK = [("Clothes", [("Linen shirts", "3", "warm evenings"), ("Light trousers", "2", ""), ("T-shirts", "4", ""), ("Light jacket", "1", "breezy by the river"), ("Socks and underwear", "5 sets", ""), ("Walking shoes", "1 pair", "worn on the plane")]), ("Toiletries", [("Sunscreen SPF 50", "1", "long, bright days"), ("Toothbrush and paste", "1 set", ""), ("Lip balm", "1", "")]),
        ("Tech", [("Phone charger", "1", ""), ("Plug adapter, type F", "1", ""), ("Power bank", "1", "for long street parties")]), ("Documents", [("Passport", "1", ""), ("Card without foreign fees", "2", "keep them apart"), ("A little cash in euros", "€60", "for the food stalls")])]
job("prep", {"status": "ok", "bag_choice": "One carry-on and a small day bag", "weather_summary": "Sunny and warm, with a fresh wind from the river in the evening.", "packing": [{"category": c, "items": [{"item": a, "qty": q, "why": w} for a, q, w in l]} for c, l in PACK], "clothing": "Light layers.", "weather": {"mode": "climate", "places": [{"place": "Lisbon, Portugal", "climate": {"avg_high_f": 78, "avg_low_f": 61, "avg_high_c": 26, "avg_low_c": 16, "hottest_f": 88, "coldest_f": 57, "rainy_day_pct": 6, "daylight_hours": 14.9}}]}}, {"fly_out": d(6, 10), "fly_back": d(6, 15)}, trip=1)
call("PUT", "/api/trips/1/ticks", {"list": "pack", "items": [{"item": x, "qty": "9", "done": True} for x in ("Linen shirts", "T-shirts", "Passport", "Power bank", "Plug adapter, type F")]}); call("POST", "/api/trips/1/reminders", {"date": near(5), "item": "Ask the neighbor to water the plants"})
j = ideas[IDEAS[3][0]]; call("POST", "/api/trips", {"name": j["title"], "start": j["window_start"], "end": j["window_end"], "city": "Edinburgh", "country_iso": "GBR", "fly_out": j["fly_out"], "fly_back": j["fly_back"], "idea_id": j["id"], "use_sick": True}); j = ideas[IDEAS[6][0]]; call("POST", "/api/trips", {"name": j["title"], "start": j["window_start"], "end": j["window_end"], "city": "Valparaíso", "country_iso": "CHL", "fly_out": j["fly_out"], "fly_back": j["fly_back"], "idea_id": j["id"], "use_sick": True})
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=EXE)
    for name, page, w, h, s, y in (("narrow-1", "#trip/1/overview", 360, 780, 3, 0), ("narrow-2", "#trip/1/packing", 360, 780, 3, 0), ("wide-1", "#trip/1/overview", 1480, 924, 1, 0), ("wide-2", "#ideas", 1480, 924, 1, 0)):
        c = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=s, is_mobile=True, has_touch=True, service_workers="block", locale="en-US", timezone_id="Europe/London"); pg = c.new_page(); e = []; pg.on("pageerror", lambda x: e.append(str(x)))
        pg.goto(BASE + "/" + page); pg.wait_for_function("S"); pg.wait_for_timeout(700); pg.evaluate("y => scrollTo(0, y)", y); pg.wait_for_timeout(150); pg.screenshot(path=WWW / f"icons/shot-{name}.png"); print(name, (WWW / f"icons/shot-{name}.png").stat().st_size, e); c.close()
    b.close()
srv.shutdown()
