"""The link to Immich: what may be linked, when it's looked at, what comes of it. A made-up Immich and a made-up model."""
import datetime as dt, http.server, io, json, os, pathlib, sys, tempfile, threading, unittest
from unittest import mock

import test_roam_kit as kit  # noqa: F401
ROOT = pathlib.Path(__file__).resolve().parent.parent
os.environ["DB_PATH"] = tempfile.mkdtemp() + "/roam.db"
sys.path[:0] = [str(ROOT / "roam/app"), str(ROOT / "runner")]
import immich as I, photofinds as P, server as T  # noqa: E402

UTC, KEY = dt.timezone.utc, "k" * 43
TRIP = {"id": 5, "away": {"fly_out": "2026-03-02", "fly_back": "2026-03-06"}}
now = lambda d, h=0: dt.datetime(2026, 3, d, h, tzinfo=UTC)


def photo(n, t, city="Porto", country="Portugal", **k):
    e = {"city": city, "country": country, "state": "", "latitude": 41.1, "longitude": -8.6} if city else {}
    return {"id": f"{n:08d}-0000-4000-8000-000000000000", "ownerId": "me", "localDateTime": t, "exifInfo": e, "people": []} | k


class Fake(http.server.BaseHTTPRequestHandler):
    may, photos = ["asset.read", "asset.view"], []

    def answer(self, code, b):
        self.send_response(code); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/wall"): return self.answer(403, b"<html>error 1010")
        if self.headers.get("x-api-key") != KEY: return self.answer(401, b'{"message": "Invalid API key"}')
        if self.path == "/api/api-keys/me": return self.answer(200, json.dumps({"permissions": self.may}).encode())
        from PIL import Image
        b = io.BytesIO(); Image.new("RGB", (800, 600), "red").save(b, "JPEG"); self.answer(200, b.getvalue())

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.answer(200 if self.headers.get("x-api-key") == KEY else 401, json.dumps({"assets": {"items": self.photos, "nextPage": None}}).encode())

    def log_message(self, *a): pass


SRV = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=SRV.serve_forever, daemon=True).start(); URL = f"http://127.0.0.1:{SRV.server_port}"


class Link(unittest.TestCase):
    def setUp(self): I.file().unlink(missing_ok=True); Fake.may = ["asset.read", "asset.view"]

    def test_the_key_never_goes_to_the_page(self):
        I.link(URL + "/api/", KEY, now(1)); self.assertEqual(oct(I.file().stat().st_mode & 0o777), "0o600"); self.assertNotIn(KEY, json.dumps(I.out())); self.assertFalse(I.out()["more"])
        T.init(); self.assertNotIn(KEY, json.dumps(T.state())); self.assertEqual(T.state()["immich"]["url"], URL)

    def test_the_address_the_short_way(self):
        self.assertEqual([I.clean_url(x) for x in ("photos.example.com", "server:2283", "192.168.1.20:2283/", "https://a.example/api/")], ["https://photos.example.com", "http://server:2283", "http://192.168.1.20:2283", "https://a.example"])

    def test_what_is_refused(self):
        for url, key, says in ((URL, "x" * 43, "know this key"), ("ftp://x", KEY, "looks like"), (URL, "short", "isn't an Immich key"), ("http://127.0.0.1:9", KEY, "Nobody answers"), (URL + "/wall", KEY, "in front of Immich")):
            with self.assertRaisesRegex(ValueError, says): I.link(url, key, now(1))
        Fake.may = ["asset.read"]
        with self.assertRaisesRegex(ValueError, "asset.view"): I.link(URL, KEY, now(1))
        self.assertIsNone(I.out()); Fake.may = ["all"]; self.assertTrue(I.link(URL, KEY, now(1))["more"])


class When(unittest.TestCase):
    D = {"url": URL, "key": KEY, "until": "2026-01-01T00:00:00+00:00", "asked": "", "done": []}

    def test_only_in_the_evening_of_a_trip(self):
        due = lambda d, h, **k: I.due(self.D | k, [TRIP], now(d, h))
        self.assertIsNone(due(1, 23)); self.assertIsNone(due(2, 20)); x = due(2, 22); self.assertEqual((x["from"][:10], x["trip"]), ("2026-03-02", 5))
        self.assertIsNone(due(2, 23, until=x["to"])); self.assertIsNone(due(3, 20, until=x["to"])); self.assertEqual(due(3, 22, until=x["to"])["from"], x["to"])
        self.assertIsNone(due(3, 22, tried=now(3, 21).replace(minute=30).isoformat())); self.assertIsNone(I.due({}, [TRIP], now(3, 22)))

    def test_once_more_after_it_and_then_never(self):
        due = lambda d, **k: I.due(self.D | k, [TRIP], now(d, 12))
        self.assertIsNone(due(8)); x = due(9); self.assertTrue(x["whole"]); self.assertEqual((x["from"][:10], x["to"][:10]), ("2026-03-02", "2026-03-06")); self.assertIsNone(due(9, done=[5]))

    def test_asked_for(self): self.assertEqual(I.due(self.D | {"asked": "2026-01-10T00:00:00+00:00"}, [], now(1))["from"][:10], "2026-01-10")

    def test_what_is_remembered(self):
        I.save(dict(self.D)); I.looked({"to": "2026-03-03T22:00:00+00:00", "trip": 5}, now(3, 22), 2, 9); self.assertEqual(I.load()["until"][:10], "2026-03-03"); self.assertEqual(I.out()["note"], "9 photos looked at, 2 new")
        I.looked({"to": "x", "trip": 5}, now(4), 0, 0, "Immich didn't answer."); self.assertEqual(I.load()["until"][:10], "2026-03-03"); I.looked({"to": "x", "trip": 5, "whole": True}, now(9), 0, 0); self.assertEqual(I.load()["done"], [5])


class Look(unittest.TestCase):
    def test_a_photo_without_a_place(self):
        a, b, c = photo(1, "2026-03-02T10:00:00"), photo(2, "2026-03-02T10:10:00", None), photo(3, "2026-03-02T19:00:00", None)
        z = photo(4, "2026-03-03T01:00:00", "Madrid", "Spain"); at = P.places([a, b, c, z])
        self.assertEqual((at[a["id"]], at[b["id"]], at[c["id"]]), (("Porto", "Portugal"),) * 2 + (("", ""),))     # between two countries, hours from both: nobody knows
        self.assertEqual(P.places([photo(1, "2026-03-02T10:00:00", "Mitte", "Germany") | {"exifInfo": {"city": "Mitte", "state": "Berlin", "country": "Germany", "latitude": 1, "longitude": 1}}]).popitem()[1], ("Berlin", "Germany"))

    def test_the_clock_in_the_name(self):
        v = photo(1, "2026-03-02T10:12:56", None, originalFileName="20260302_171256.mp4"); self.assertEqual(P.clock(v), "2026-03-02T17:12:56")
        self.assertEqual(P.clock(photo(1, "2026-03-02T10:12:56", originalFileName="20260302_171256.jpg")), "2026-03-02T10:12:56")      # with a place the library knows better
        for n in ("20240302_171256.jpg", "IMG_1234.jpg", "20269999_999999.jpg", None): self.assertEqual(P.clock(v | {"originalFileName": n}), "2026-03-02T10:12:56")

    def test_from_photo_to_find(self):
        Fake.photos = [photo(1, "2026-03-02T10:00:00"), photo(2, "2026-03-02T10:00:03"), photo(3, "2026-03-03T10:00:00"), photo(9, "2026-03-03T11:00:00", ownerId="someone")]
        seen = {"items": [{"name": "francesinha (sandwich)", "english": "sandwich", "kind": "dish", "sure": 90, "specific": True}, {"name": "rice", "english": "rice", "kind": "dish", "sure": 95, "specific": False}], "signs": ["CASA UM"], "setting": "restaurant"}
        task = {"url": URL, "key": KEY, "from": "a", "to": "b", "ai": "local", "isos": {"portugal": "PRT"}, "guide": {"iso": "PRT", "tastes": ["Francesinha"], "places": [{"name": "Casa Um", "kind": "food", "city": "Porto", "lat": None, "lon": None}]}}
        with mock.patch.object(P, "OLLAMA", "http://x"), mock.patch.object(P, "by_model", lambda b, q: seen) , mock.patch.object(P.R, "give", lambda *a: {"name": "0" * 24 + ".jpg"}):
            r = P.look(task)
        self.assertEqual(r["seen"], 2); self.assertEqual([(f["kind"], f["name"], f["city"], f["country_iso"], f["times"]) for f in r["finds"]], [("dish", "Francesinha", "Porto", "PRT", 2), ("eat", "Casa Um", "Porto", "PRT", 2)])
        self.assertTrue(all(T.finds.clean(f)["pic"] for f in r["finds"]))

    def test_what_else_a_dish_could_be(self):
        x = {"id": "a", "localDateTime": "2026-01-02T19:00:00", "exifInfo": {}}; i = {"name": "udon", "english": "thick noodles", "kind": "dish", "sure": 80, "specific": True, "others": [{"name": "Soba", "what": "buckwheat noodles"}, {"name": "Udon", "what": "the same"}]}
        f = P.tidy([(x, {"items": [i], "signs": [], "setting": "home"})], {}, {"japan": "JPN"}, {"a": ("Matsue", "Japan")})[0]
        self.assertEqual(f["maybe"], [{"name": "Udon", "what": "thick noodles"}, {"name": "Soba", "what": "buckwheat noodles"}])

    def test_a_name_they_can_read(self):
        for z, want in {"Izakaya Kumonosu (居酒屋くもの巣)": ("Izakaya Kumonosu", "居酒屋くもの巣"), "居酒屋くもの巣（Izakaya Kumonosu）": ("Izakaya Kumonosu", "居酒屋くもの巣"), "Nico’s (Harbor)": ("Nico’s (Harbor)", ""), "Nico’s": ("Nico’s", "")}.items(): self.assertEqual(P.two_names(z), want, z)
        x = {"id": "a", "localDateTime": "2026-01-02T19:00:00", "exifInfo": {}}; s = {"items": [], "signs": ["Izakaya Kumonosu (居酒屋くもの巣)"], "setting": "restaurant"}
        self.assertEqual([(f["name"], f["note"], f["key"]) for f in P.tidy([(x, s)], {}, {"japan": "JPN"}, {"a": ("Matsue", "Japan")})], [("Izakaya Kumonosu", "居酒屋くもの巣", "eat|JPN|izakaya kumonosu|matsue")])

    def test_claude_never_gets_photos_with_people(self):
        Fake.photos = [photo(1, "2026-03-02T10:00:00", people=[{"id": "x"}]), photo(2, "2026-03-02T11:00:00")]; got = []
        with mock.patch.object(P.R, "claude_ready", lambda: True), mock.patch.object(P, "by_claude", lambda j, q: got.append(len(j)) or [{"items": [], "signs": [], "setting": "other"}] * len(j)):
            P.look({"url": URL, "key": KEY, "from": "a", "to": "b", "ai": "claude"})
        self.assertEqual(got, [1])


if __name__ == "__main__":
    unittest.main()
