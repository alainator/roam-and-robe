"""What the runner tests share: a folder of their own for the runner's files, a fake Claude, pushes that only land in a list, the real travel
server on a temporary database and a stand-in for the wardrobe app. Nothing here reaches the live apps, Chrome, ntfy or the real jobs."""
import atexit, contextlib, datetime as dt, http.server, importlib.util, io, json, os, pathlib, re, shutil, socket, sys, tempfile, threading, time, unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="runner-test-")); atexit.register(shutil.rmtree, TMP, True)
os.environ["DB_PATH"], os.environ["CLAUDE_BIN"] = str(TMP / "roam.db"), str(TMP / "claude")
for k in ("RUNNER_KEY_FILE", "RUNNER_KEY_FILE_ROAM", "RUNNER_KEY_FILE_ROBE", "NTFY_URL", "NTFY_TOPIC", "NTFY_TOPIC_FILE", "NTFY_TOKEN", "BROWSER_URL", "ANTHROPIC_API_KEY", "DEALS", "COMFYUI_URL", "STATE_DIR"): os.environ.pop(k, None)
os.environ["LOGIN"] = "proxy"         # (the travel server of these tests asks for no password)
os.environ["ROAM_URL"], os.environ["ROBE_URL"] = "https://travel.example/", "https://wardrobe.example/"
os.environ["ROAM_API"] = os.environ["ROBE_API"] = "http://127.0.0.1:9"   # nobody there: what a test forgets to redirect can't reach the live apps
sys.path.insert(0, str(ROOT / "runner"))
import runner as R  # noqa: E402
import recheck as C  # noqa: E402

FAKE = f"""#!{sys.executable}
import json, os, sys, time
if sys.argv[1:3] == ["auth", "status"]: print(json.dumps({{"loggedIn": not os.path.exists(os.path.dirname(os.path.abspath(__file__)) + "/signed-out")}})); sys.exit(0)
d, a = os.path.dirname(os.path.abspath(__file__)), sys.argv
modes = json.load(open(d + "/modes.json")); m = modes.pop(0)
json.dump(modes or [m], open(d + "/modes.json", "w"))   # one after the other, the last one stays
open(d + "/calls.jsonl", "a").write(json.dumps({{"prompt": a[a.index("-p") + 1], "args": a[1:], "cwd": os.getcwd()}}) + "\\n")
if "raw" in m: print(m["raw"])
else: print(json.dumps({{"type": "result", "subtype": "success", "is_error": bool(m.get("exit")), "result": m.get("said", ""), "num_turns": 3, "total_cost_usd": .1}}
    | ({{"structured_output": m["answer"]}} if "answer" in m else {{}})))
print(m.get("err", ""), file=sys.stderr); sys.exit(m.get("exit", 0))
"""
# Two made-up people: who the travel app says they are, and who the wardrobe app does. The tests change what they need: self.they_are(home=None).
TRAVELER = {"home": {"name": "Portland", "lat": 45.5, "lon": -122.7, "tz": "America/Los_Angeles", "country_iso": "US"}, "airports": ["PDX", "SEA"], "currency": "USD", "temp": "F", "clock": "12", "about": "", "languages": "",
            "after_work": "15:00", "earliest_departure": "07:00", "trip_types": [], "avoid": [], "points": None, "booking": ""}
DRESSER = {k: TRAVELER[k] for k in ("home", "currency", "temp", "about")} | {"rules": "", "runs": "normal", "work": {"on": True, "label": "Office day", "rule": ""}, "sizes": {}, "shops": ["uniqlo"], "packs_on": []}
day = lambda n: (dt.date.today() + dt.timedelta(days=n)).isoformat()


def next_weekday(wd: int, after: int = 60) -> int:
    """How many days from now the first such weekday (0 = Monday) is, at least `after` days ahead."""
    return next(n for n in range(after, after + 7) if (dt.date.today() + dt.timedelta(days=n)).weekday() == wd)


def travel_server():
    spec = importlib.util.spec_from_file_location("travel_server", ROOT / "roam/app/server.py")
    T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
    T.H.log_message = lambda *a: None
    return T


class Server:
    """An app on a port of its own that can go away and come back."""
    def __init__(self, handler):
        self.handler, self.port, self.srv = handler, 0, None
        self.up()

    def up(self):
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), self.handler); self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": .01}, daemon=True).start()

    def down(self):
        self.srv.shutdown(); self.srv.server_close()


def told(answers: dict, path: str, b) -> tuple:
    """(code, answer) of a stand-in: {path: answer | (code, answer) | a function of what was sent | [one after the other, the last one stays]}"""
    a = answers.get(path, (404, {"error": "not found"}))
    a = a(b) if callable(a) else a.pop(0) if isinstance(a, list) and len(a) > 1 else a[0] if isinstance(a, list) else a
    return a if isinstance(a, tuple) else (200, a)


def stand_in(**k):
    """An app of its own for one test (class, server): it answers what it's told to, also with files (bytes), and keeps what it gets: got [(path, body)],
    files [(path with what's behind the ?, bytes)]. Nothing of it is saved anywhere."""
    class App(http.server.BaseHTTPRequestHandler):
        answers, got, files = dict(k.get("answers") or {}), [], []

        def log_message(self, *a): pass

        def do_GET(self): self.do_POST()

        def do_POST(self):
            p, raw, me = self.path.split("?")[0], self.rfile.read(int(self.headers.get("Content-Length") or 0)), type(self)
            sent = raw if self.headers.get("Content-Type") == "application/octet-stream" else json.loads(raw or b"{}")
            code, out = told(me.answers, p, sent)
            if self.command == "POST": (me.files if isinstance(sent, bytes) else me.got).append((self.path, sent))
            data = out if isinstance(out, bytes) else json.dumps(out).encode()
            self.send_response(code); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    return App, Server(App)


class Wardrobe(http.server.BaseHTTPRequestHandler):
    """The wardrobe app as docs/api-robe.md describes it for the runner."""
    jobs, answers, got, alerts = [], {}, [], []

    def log_message(self, *a): pass

    def do_GET(self): self.do_POST()

    def do_POST(self):
        W, p = Wardrobe, self.path
        b = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        m, out, code = re.fullmatch(r"/api/runner/(next|reset|done|back)(?:/(\d+))?", p), {}, 200
        j = next((j for j in W.jobs if m and m[2] and j["id"] == int(m[2])), {})
        if m and m[1] == "next":
            out = {"job": next((j for j in W.jobs if j["status"] == "queued"), None)}
            if out["job"]: out["job"]["status"] = "running"
        elif m and m[1] == "reset":
            run = [j for j in W.jobs if j["status"] == "running"]; [j.update(status="queued") for j in run]; out = {"reset": len(run)}
        elif m:
            j.update({"status": "queued"} if m[1] == "back" else {"status": "done" if b["ok"] else "error", "result": b.get("result"), "error": b.get("error")})
            out = {"ok": True, "alerts": W.alerts if m[1] == "done" and b["ok"] else []}
        elif p == "/api/state" and p not in W.answers:
            out = {"jobs": W.jobs}
        else:
            code, out = told(W.answers, p, b)
            if self.command == "POST" and b: W.got.append((p, b))
        data = json.dumps(out).encode()
        self.send_response(code); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)


class Connector(http.server.BaseHTTPRequestHandler):
    """The browser's connector, as far as the worker asks it itself: may I have the list of tabs? up: whether a Chrome answers behind it."""
    up, asked = True, 0

    def log_message(self, *a): pass

    def do_DELETE(self): self.send_response(200); self.send_header("Content-Length", "0"); self.end_headers()

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}"); K = Connector
        if b.get("method") == "tools/call": K.asked += 1
        data = json.dumps({"result": {"isError": not K.up}}).encode()
        self.send_response(200); self.send_header("Mcp-Session-Id", "s"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.T = travel_server()
        with contextlib.redirect_stdout(io.StringIO()): cls.T.init()
        import test_roam_kit; test_roam_kit.fill(cls.T)   # (the made-up person: home, airports, time off)
        cls.travel, cls.wardrobe, cls.browser = Server(cls.T.H), Server(Wardrobe), Server(Connector)
        (TMP / "claude").write_text(FAKE); (TMP / "claude").chmod(0o755)

    @classmethod
    def tearDownClass(cls):
        cls.travel.down(); cls.wardrobe.down(); cls.browser.down(); shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        T = self.T
        for f in ("memory.json", "sent.json", "count.json", "calls.jsonl", "noted.json", "signed-out"):
            (TMP / f).unlink(missing_ok=True)
        shutil.rmtree(TMP / "outbox", ignore_errors=True)
        with T.db() as c:
            for t in ("trips", "ideas", "jobs", "bookings", "hotels", "holidays", "onsite_days"):
                c.execute(f"DELETE FROM {t}")
            c.execute("INSERT INTO holidays VALUES ('2000-01-01', 'None')")
        T.CHANGES += 1; T.RUNNER["seen"] = time.time()
        Wardrobe.jobs, Wardrobe.answers, Wardrobe.got, Wardrobe.alerts = [], {}, [], []
        Connector.up, Connector.asked = True, 0
        self.pushes, self.slept, self.clock = [], [], None
        self.shown_with = []   # the picture of each push, None without one
        push = lambda title, msg, tags="airplane", click=R.ROAM_URL, picture=None: self.pushes.append((title, msg, click)) or self.shown_with.append(picture) or self.push_works
        self.push_works = True
        for p in (mock.patch.multiple(R, APPS={"travel": f"http://127.0.0.1:{self.travel.port}", "wardrobe": f"http://127.0.0.1:{self.wardrobe.port}"}, MEMORY=TMP / "memory.json",
                                      COUNT_FILE=TMP / "count.json", OUTBOX=TMP / "outbox", WORK=TMP / "work", BROWSER=f"http://127.0.0.1:{self.browser.port}/mcp", READY={}, PROFILES={}, pushes_on=lambda: True, DAILY_CAP=40, CLAUDE=str(TMP / "claude"), notify=push,
                                      PAUSE={"until": 0.0, "cap": 0.0}, KNOWS=set(), SILENT=set(), log=lambda *a: None),
                  mock.patch.multiple(C, SENT=TMP / "sent.json", notify=push, pushes_on=lambda: True, log=lambda *a: None), mock.patch.object(R.time, "sleep", self.slept.append)):
            p.start(); self.addCleanup(p.stop)
        self.they_are()

    def they_are(self, wardrobe=None, **k):
        """What the apps say about the person. (Asked once and then known for a long time: the travel server here may be from before the profiles.)"""
        self.traveler, self.dresser = TRAVELER | k, DRESSER | {x: v for x, v in k.items() if x in R.Person.__init__.__globals__["SHARED"]} | (wardrobe or {})
        R.PROFILES.update(travel=(time.time() + 1e6, self.traveler), wardrobe=(time.time() + 1e6, self.dresser))

    # ---- the fake Claude
    def claude(self, *modes):
        """What Claude does the next times: an answer, or {"exit": 1, "said": ...}; the last one from then on."""
        (TMP / "modes.json").write_text(json.dumps([m if set(m) & {"exit", "raw", "said"} else {"answer": m} for m in modes]))

    def prompts(self) -> list:
        f = TMP / "calls.jsonl"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

    # ---- the travel app
    def app(self, path, body=None, method=None):
        req = R.urllib.request.Request(R.APPS["travel"] + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"}, method=method)
        with R.urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read())

    def state(self): return self.app("/api/state")

    def trip(self, **k):
        t = {"name": "Lisbon: midsummer", "start": day(40), "end": day(50), "city": "Lisbon", "country_iso": "PRT", "fly_out": day(39), "fly_back": day(51)} | k
        return max(x["id"] for x in self.app("/api/trips", t)["trips"])

    def the_trip(self, tid): return next(t for t in self.state()["trips"] if t["id"] == tid)

    def edit(self, q, *args):
        with self.T.db() as c:
            n = c.execute(q, args).lastrowid
        self.T.CHANGES += 1
        return n

    def job(self, kind, status="done", result=None, params=None, days=0, **k):
        """A check from the past, straight into the database."""
        return self.edit("INSERT INTO jobs (kind, idea_id, trip_id, params, status, result, error, created, finished) VALUES (?,?,?,?,?,?,?,?,?)", kind, k.get("idea"), k.get("trip"),
                         json.dumps(params or {}), status, json.dumps(result) if result else "", k.get("error", ""), day(-days) + " 18:00:00", day(-days) + " 18:05:00")

    def jobs(self, kind=None): return [j for j in self.state()["jobs"] if kind in (None, j["kind"])]

    def flights(self, **k):
        return self.app("/api/jobs", {"kind": "flights", "to": "LIS", "depart": day(39), "return": day(51)} | k)["jobs"][0]["id"]


LINK = "https://www.google.com/travel/flights/booking?tfs=" + "A" * 40 + "&hl=en&gl=us&curr=USD"
FLIGHT = {"price_usd": 700, "airlines": "TAP", "depart": "4:35 PM", "stops": 1, "summary": "PDX 4:35 PM"}
FOUND = {"status": "ok", "note": "", "options": [FLIGHT]}
