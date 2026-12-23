"""The key of the jobs: once it's there, a change that comes straight to the port of this machine needs it. (Once a test with an old copy of the
morning job wrote its made-up outfits into the live wardrobe app: it only knew the address, and that was enough.)"""
import http.client, importlib.util, json, os, pathlib, sys, tempfile, threading, unittest, urllib.error
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent; TMP = pathlib.Path(tempfile.mkdtemp(prefix="key-test-"))
os.environ["ROAM_API"] = os.environ["ROBE_API"] = "http://127.0.0.1:9"; os.environ["LOGIN"] = "proxy"   # (with the password login, the login says who may; see test_gate.py)
sys.path[:0] = [str(ROOT / "runner"), str(ROOT / "robe/app")]
import runner as R  # noqa: E402


def server(name: str):
    os.environ["DB_PATH"] = str(TMP / name / f"{name}.db"); (TMP / name).mkdir(exist_ok=True)
    spec = importlib.util.spec_from_file_location(f"{name}_with_key", ROOT / name / "app/server.py"); M = importlib.util.module_from_spec(spec); sys.path.insert(0, str(ROOT / name / "app")); spec.loader.exec_module(M)
    M.H.log_message = lambda *a: None; M.init(); s = M.Server(("127.0.0.1", 0), M.H) if hasattr(M, "Server") else http.server.ThreadingHTTPServer(("127.0.0.1", 0), M.H)
    threading.Thread(target=s.serve_forever, daemon=True).start(); return M, s.server_address[1]


class Key(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.apps = {n: server(n) for n in ("robe", "roam")}

    def setUp(self):
        for n in self.apps: (TMP / n / "runner.key").write_text("k" * 64 + "\n")
        self.addCleanup(lambda: [(TMP / n / "runner.key").unlink(missing_ok=True) for n in self.apps])

    def ask(self, app, method, path, body=None, **head):
        k = http.client.HTTPConnection("127.0.0.1", self.apps[app][1], timeout=15); k.request(method, path, None if body is None else json.dumps(body), {a.replace("_", "-"): b for a, b in head.items()})
        r = k.getresponse(); d = r.read(); k.close(); return r.status, d

    def test_only_the_real_jobs_change_something(self):
        for app, path, body in (("robe", "/api/picks/today", {"sets": []}), ("robe", "/api/runner/next", {}), ("robe", "/api/items", {"name": "A tee"}), ("roam", "/api/runner/next", {}), ("roam", "/api/jobs", {"kind": "flights"})):
            for head in ({}, {"X_Runner_Key": "wrong"}, {"X_Runner_Key": ""}, {"X_Page": "2"}):
                code, d = self.ask(app, "POST", path, body, **head); self.assertEqual((code, json.loads(d)["error"]), (403, "Changes that come this way need the key of the jobs."), (app, path, head))
            self.assertNotEqual(self.ask(app, "POST", path, body, X_Runner_Key="k" * 64)[0], 403)
        for m, p in (("PUT", "/api/ideas/1"), ("DELETE", "/api/jobs/1")): self.assertEqual(self.ask("roam", m, p, {} if m == "PUT" else None)[0], 403)

    def test_another_container_needs_the_key_too(self):
        """The worker has an address of its own: the jobs' addresses open for it with the key, and for nobody else on that network."""
        for app, path in (("robe", "/api/runner/todo"), ("roam", "/api/runner/todo")):
            M = self.apps[app][0]; name = "gateway" if hasattr(M, "gateway") else "this_machine"
            with mock.patch.object(M, name, lambda: "172.30.0.1" if name == "gateway" else {"172.30.0.1"}), mock.patch.object(M.H, "address_string", lambda s: ""):
                real = M.H.setup
                def far(h): real(h); h.client_address = ("172.30.0.9", 5)
                with mock.patch.object(M.H, "setup", far):
                    self.assertEqual(self.ask(app, "GET", path)[0], 403)
                    self.assertEqual(self.ask(app, "GET", path, X_Runner_Key="wrong")[0], 403)
                    self.assertEqual(self.ask(app, "GET", path, X_Runner_Key="k" * 64)[0], 200)
                    self.assertEqual(self.ask(app, "GET", path, X_Runner_Key="k" * 64, X_Forwarded_For="10.0.0.5")[0], 403)
                    (TMP / app / "runner.key").unlink(); self.assertEqual(self.ask(app, "GET", path, X_Runner_Key="")[0], 403); (TMP / app / "runner.key").write_text("k" * 64)

    def test_reading_and_the_page_go_on_as_before(self):
        for app in self.apps:
            for p in ("/healthz", "/api/state"): self.assertEqual(self.ask(app, "GET", p)[0], 200)
        through = {"X_Forwarded_For": "10.0.0.5", "Origin": "https://wardrobe.example", "X_Page": "2"}
        self.assertEqual(self.ask("robe", "POST", "/api/items", {"name": "Tee", "status": "owned", "category": "top"}, **through)[0], 200)
        self.assertEqual(self.ask("robe", "POST", "/api/runner/next", {}, X_Forwarded_For="10.0.0.5", X_Runner_Key="k" * 64)[0], 403)      # the jobs' addresses stay closed through the proxy, with or without the key

    def test_a_big_change_without_the_key_gets_its_answer(self):
        self.assertEqual(self.ask("robe", "POST", "/api/items/1/image", "x" * 3_000_000)[0], 403)

    def test_without_a_key_file_nothing_changes(self):   # (tests and private copies)
        (TMP / "robe" / "runner.key").unlink(); self.assertEqual(self.ask("robe", "POST", "/api/runner/next", {})[0], 200)

    def test_the_runner_brings_it_only_from_its_own_folder(self):
        url = {{"roam": "travel", "robe": "wardrobe"}[a]: f"http://127.0.0.1:{p}" for a, (_, p) in self.apps.items()}
        with mock.patch.object(R, "APPS", url):
            with mock.patch.dict(os.environ, RUNNER_KEY_FILE=str(TMP / "a copy somewhere" / "runner.key")):
                with self.assertRaises(urllib.error.HTTPError) as e: R.call("wardrobe", "/api/runner/next", {})
                self.assertEqual(e.exception.code, 403); self.assertEqual(R.call("wardrobe", "/healthz"), {"ok": True})
            home = TMP / "travel-runner"; home.mkdir(exist_ok=True); (home / "runner.key").write_text("k" * 64)
            with mock.patch.dict(os.environ, RUNNER_KEY_FILE=str(home / "runner.key")): self.assertEqual(R.call("wardrobe", "/api/runner/next", {}), {"job": None})


if __name__ == "__main__":
    unittest.main()
