"""The login: the first time, right and wrong passwords, waiting after too many, other websites, the worker's key, the proxy."""
import http.client, http.server, importlib.util, json, os, pathlib, shutil, sys, tempfile, threading, unittest, urllib.parse
from unittest import mock
ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("gate", ROOT / "roam/app/gate.py"); G = importlib.util.module_from_spec(spec); spec.loader.exec_module(G)


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_GET(self):
        if G.lets_in(self): G.drain(self); G.answer(self, 200, b"in", {})
    do_POST = do_PUT = do_DELETE = do_GET


class Gate(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="gate-")); self.addCleanup(shutil.rmtree, self.d, True); G.BAD.clear()
        p = mock.patch.dict(os.environ, DB_PATH=str(self.d / "x.db"), LOGIN="password", APP="roam", APP_NAME="Trips <b>"); p.start(); self.addCleanup(p.stop)
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start(); self.addCleanup(s.server_close); self.addCleanup(s.shutdown); self.port = s.server_address[1]
        with mock.patch("builtins.print") as say: G.start("Trips"); self.said = str(say.call_args)
        self.code = (self.d / "setup-code").read_text()

    def ask(self, method, path, form=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10); c.request(method, path, urllib.parse.urlencode(form) if form is not None else None, {k.replace("_", "-"): v for k, v in head.items()})
        r = c.getresponse(); b = r.read().decode(); c.close(); return r.status, b, r.headers

    def first(self, **more): return self.ask("POST", "/login", {"code": self.code, "password": "correct horse", "again": "correct horse"} | more)

    def test_the_first_time(self):
        self.assertIn(self.code, self.said); self.assertEqual(oct((self.d / "setup-code").stat().st_mode & 0o777), "0o600")
        s, b, _ = self.ask("GET", "/login"); self.assertIn("Setup code", b); self.assertIn("Trips &lt;b&gt;", b); self.assertNotIn(self.code, b)
        self.assertEqual(self.first(code="nope")[0], 403); self.assertEqual(self.first(password="short", again="short")[0], 400); self.assertEqual(self.first(again="other one")[0], 400)
        s, _, h = self.first(); self.assertEqual((s, h["Location"]), (303, "/")); self.assertIn("HttpOnly; SameSite=Lax", h["Set-Cookie"]); self.assertNotIn("Secure", h["Set-Cookie"])
        f = self.d / "login.json"; self.assertEqual(oct(f.stat().st_mode & 0o777), "0o600"); self.assertNotIn("correct horse", f.read_text()); self.assertNotIn(h["Set-Cookie"].split("=")[1].split(";")[0], f.read_text())
        self.assertFalse((self.d / "setup-code").exists()); self.assertEqual(self.first()[0], 303)     # (from now on: the password alone counts)
        self.assertEqual(self.first(password="another one", again="another one")[0], 403)              # nobody can choose a second one
        self.assertEqual(self.ask("GET", "/", Cookie=h["Set-Cookie"].split(";")[0])[:2], (200, "in"))

    def test_who_stays_out(self):
        self.first()
        s, _, h = self.ask("GET", "/", Accept="text/html"); self.assertEqual((s, h["Location"]), (303, "/login"))
        for m, p in (("GET", "/api/state"), ("POST", "/api/trips"), ("PUT", "/x"), ("DELETE", "/x"), ("GET", "/pic/a.webp"), ("GET", "/healthz/../api/state"), ("GET", "//api/state")):
            s, b, _ = self.ask(m, p, {} if m != "GET" else None); self.assertEqual(s, 401, p); self.assertEqual(json.loads(b)["login"], "/login")
        for p in ("/healthz", "/icons/icon-192.png", "/manifest.webmanifest"): self.assertEqual(self.ask("GET", p)[0], 200)
        self.assertEqual(self.ask("GET", "/api/state", Cookie="login_travel=made-up")[0], 401); self.assertEqual(self.ask("GET", "/api/state", X_Forwarded_For="10.0.0.5")[0], 401)

    def test_guessing_gets_slow(self):
        self.first(); codes = [self.ask("POST", "/login", {"password": "no"})[0] for _ in range(7)]
        self.assertEqual(codes, [403] * 5 + [429] * 2); self.assertEqual(self.ask("POST", "/login", {"password": "correct horse"})[0], 429)
        G.BAD["127.0.0.1"][1] = 0; self.assertEqual(self.ask("POST", "/login", {"password": "correct horse"})[0], 303); self.assertEqual(G.BAD, {})

    def test_other_websites_and_out(self):
        self.first(); ok = {"password": "correct horse"}
        self.assertEqual(self.ask("POST", "/login", ok, Origin="https://evil.example")[0], 403); self.assertEqual(self.ask("POST", "/login", ok, Sec_Fetch_Site="cross-site")[0], 403)
        c = self.ask("POST", "/login", ok, X_Forwarded_Proto="https")[2]["Set-Cookie"]; self.assertIn("; Secure", c); c = c.split(";")[0]
        self.ask("GET", "/logout", Cookie=c); self.assertEqual(self.ask("GET", "/", Cookie=c)[0], 200)     # (a link can't sign them out)
        self.ask("POST", "/logout", {}, Cookie=c); self.assertEqual(self.ask("GET", "/", Cookie=c)[0], 401)

    def test_a_broken_file_opens_nothing(self):
        self.first(); (self.d / "login.json").write_text("{oh")
        self.assertEqual(self.ask("GET", "/")[0], 401); self.assertEqual(self.first()[0], 500); self.assertEqual((self.d / "login.json").read_text(), "{oh")

    def test_worker_and_proxy(self):
        self.assertEqual(self.ask("GET", "/api/runner/todo", X_Runner_Key="")[0], 401); (self.d / "runner.key").write_text("k" * 64 + "\n")
        self.assertEqual(self.ask("GET", "/api/runner/todo", X_Runner_Key="k" * 64)[0], 200); self.assertEqual(self.ask("GET", "/api/runner/todo", X_Runner_Key="k" * 63)[0], 401)
        with mock.patch.dict(os.environ, LOGIN="proxy"): self.assertEqual(self.ask("GET", "/api/state")[0], 200)

    def test_old_sign_ins_end(self):
        c = self.first()[2]["Set-Cookie"].split(";")[0]; d = G.load(); d["sessions"] = {k: 1 for k in d["sessions"]}; G.save(d); self.assertEqual(self.ask("GET", "/", Cookie=c)[0], 401)

    def test_both_apps_have_the_same(self):
        self.assertEqual((ROOT / "roam/app/gate.py").read_bytes(), (ROOT / "robe/app/gate.py").read_bytes())


if __name__ == "__main__": unittest.main()
