"""The worker container: when the jobs start, what is made up for, the turn in the browser, and which app's work is done where."""
import datetime as dt, json, os, subprocess, sys, threading, unittest
from unittest import mock
import runner_kit as K
R = K.R
os.environ["CODE_DIR"] = str(K.ROOT / "runner")
sys.path.insert(0, str(K.ROOT / "worker"))
import worker as W

D = dt.datetime


class Times(unittest.TestCase):
    def test_same_times_as_the_timers(self):
        now = D(2026, 12, 23, 9, 29)   # a Wednesday
        want = {"hourly": D(2026, 12, 23, 10, 5), "recheck": D(2026, 12, 23, 9, 30), "deals": D(2026, 12, 23, 12, 20), "daily": D(2026, 12, 23, 10, 0), "ideas": D(2026, 12, 27, 10, 0)}
        self.assertEqual({n: W.after(j, now) for n, j in W.JOBS.items()}, want)
        self.assertEqual(W.slot(W.JOBS["recheck"], now), D(2026, 12, 22, 9, 30))
        self.assertEqual(W.slot(W.JOBS["ideas"], now), D(2026, 12, 20, 10, 0))

    def run_at(self, w, t):
        with mock.patch.object(W, "start", lambda what: self.started.append(what) or mock.Mock(poll=lambda: 0, returncode=0)), \
             mock.patch.object(W, "ALWAYS", {}), mock.patch.object(W.random, "uniform", lambda a, b: 0):
            w.round(t)

    def test_missed_once_and_never_twice(self):
        self.started = []
        f = K.TMP / "w1.json"
        with mock.patch.object(W, "LAST", f), mock.patch.object(W, "BEAT", K.TMP / "beat"), mock.patch.object(W, "apps", lambda: ["travel"]), mock.patch.dict(os.environ, DEALS="1"):
            w = W.Worker(); self.run_at(w, D(2026, 12, 23, 8, 0)); self.assertEqual(self.started, [])   # the first time: nothing to make up for
            self.run_at(w, D(2026, 12, 23, 8, 5)); self.run_at(w, D(2026, 12, 23, 8, 6))
            self.assertEqual(self.started, [["recheck.py", "hourly"]])
            w = W.Worker(); self.run_at(w, D(2026, 12, 23, 13, 0))   # off for five hours: each job once
            self.assertEqual(sorted(x[0] + str(len(x)) for x in self.started[1:]), ["deals.py1", "recheck.py1", "recheck.py2"])
            w = W.Worker(); self.run_at(w, D(2026, 12, 23, 13, 1)); self.assertEqual(len(self.started), 4)

    def test_switched_off_and_only_its_own(self):
        with mock.patch.object(W, "apps", lambda: ["wardrobe"]):
            self.assertEqual(set(W.mine()), {"daily", "ideas"})
        with mock.patch.object(W, "apps", lambda: ["travel"]):
            self.assertEqual(set(W.mine()), {"hourly", "recheck"})                   # the mail is only read when they want that
            with mock.patch.dict(os.environ, DEALS="1"): self.assertEqual(set(W.mine()), {"hourly", "recheck", "deals"})
            with mock.patch.dict(os.environ, DEALS="1", WORKER_OFF="deals, recheck"): self.assertEqual(set(W.mine()), {"hourly"})
        with mock.patch.object(W, "apps", list): self.assertEqual(W.mine(), {})


class Turns(unittest.TestCase):
    def test_two_programs_take_turns(self):
        shared = K.TMP / "shared"; shared.mkdir(exist_ok=True)
        code = f"import sys,time; sys.path.insert(0,{str(K.ROOT / 'runner')!r}); import runner as R\nwith R.browser_turn():\n a=time.time(); time.sleep(.6); print(a,time.time())"
        ps = [subprocess.Popen([sys.executable, "-c", code], env=os.environ | {"SHARED_DIR": str(shared)}, stdout=subprocess.PIPE, text=True) for _ in range(3)]
        spans = sorted(tuple(map(float, p.communicate()[0].split())) for p in ps)
        self.assertTrue(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), spans)

    def test_no_check_is_lost_in_the_count(self):
        with mock.patch.object(R, "COUNT_FILE", K.TMP / "n.json"):
            ts = [threading.Thread(target=R.count_one) for _ in range(25)]
            [t.start() for t in ts]; [t.join() for t in ts]
            self.assertEqual(R.checks_today(), 25)


class Own(unittest.TestCase):
    def test_only_its_own_line(self):
        asked = []
        with mock.patch.object(R, "MINE", ["wardrobe"]), mock.patch.object(R, "take", lambda a: asked.append(a)), mock.patch.object(R, "send_outbox", set), mock.patch.object(R, "under_cap", lambda: True), mock.patch.object(R, "claude_ready", lambda: True), mock.patch.object(R, "MEMORY", K.TMP / "m.json"):
            R.once()
        self.assertEqual(asked, ["wardrobe"])

    def test_an_app_is_there_once_it_made_its_key(self):
        key = K.TMP / "travel.key"; key.unlink(missing_ok=True)
        with mock.patch.dict(os.environ, RUNNER_KEY_FILE_ROAM=str(key), RUNNER_KEY_FILE=str(K.TMP / "both.key")):
            self.assertEqual((R.installed("travel"), R.installed("wardrobe"), R.mine()), (False, True, ["wardrobe"]))
            with self.assertRaises(R.NotHere): R.call("travel", "/api/state")
            key.write_text("abc\n"); (K.TMP / "both.key").write_text("def")
            self.assertEqual((R.mine(), R.with_key("travel")["X-Runner-Key"], R.with_key("wardrobe")["X-Runner-Key"]), (["travel", "wardrobe"], "abc", "def"))

    def test_nothing_is_set_up(self):
        """Without any setting: no pushes, no browser, no error, and no address of anybody."""
        out = subprocess.run([sys.executable, "-I", str(K.ROOT / "runner/hello.py"), "--once"], env={"PATH": os.environ["PATH"], "STATE_DIR": str(K.TMP), "CLAUDE_BIN": "/nowhere/claude"}, capture_output=True, text=True)
        got = json.loads(out.stdout); self.assertTrue(got.pop("version")); got.pop("cutout"); self.assertEqual(got, dict.fromkeys(("claude", "browser", "push", "vision", "comfy", "deals"), False))
        self.assertEqual((R.push_topic(), R.ROAM_URL), ("", "https://travel.example/"))
        code = f"import sys; sys.path.insert(0, {str(K.ROOT / 'runner')!r}); import runner as R; print(R.pushes_on(), R.notify('a', 'b'), repr(R.ROAM_URL), R.APPS)"
        out = subprocess.run([sys.executable, "-c", code], env={"PATH": os.environ["PATH"], "NTFY_URL": "", "ROAM_URL": ""}, capture_output=True, text=True).stdout
        self.assertEqual(out.strip(), "False True '' {'travel': 'http://roam:8080', 'wardrobe': 'http://robe:8080'}")

    def test_the_hello(self):
        import hello as E
        App, srv = K.stand_in(answers={"/api/runner/hello": [(404, {}), {"ok": True}]}); self.addCleanup(srv.down); said, can = {}, {"claude": True, "version": "1"}
        with mock.patch.object(R, "APPS", {"travel": f"http://127.0.0.1:{srv.port}", "wardrobe": ""}), mock.patch.object(R, "log"), mock.patch.object(E, "can", lambda: dict(can)):
            for now in (1000, 1060, 1599, 1600): E.tell(said, now)
            self.assertEqual(len(App.got), 2)                                             # at the start and after ten minutes
            can["claude"] = False; E.tell(said, 1660); self.assertEqual((len(App.got), App.got[-1]), (3, ("/api/runner/hello", {"claude": False, "version": "1"})))   # at once when it changes
            srv.down(); can["claude"] = True; E.tell(said, 1720); self.assertEqual(said["travel"][1]["claude"], False); srv.up(); E.tell(said, 1780); self.assertEqual(len(App.got), 4)


class Pushes(unittest.TestCase):
    def test_what_a_push_carries(self):
        f = K.TMP / "topic"; f.write_text("a-topic\n")
        with mock.patch.dict(os.environ, NTFY_TOPIC_FILE=str(f), NTFY_TOKEN="tok"), mock.patch.object(R, "PUSH_URL", "https://push.example"):
            self.assertTrue(R.pushes_on()); h = R.push_headers("T", "shirt", "https://x/#a"); self.assertEqual((h["Click"], h["Authorization"]), ("https://x/#a", "Bearer tok"))
            self.assertNotIn("Click", R.push_headers("T", "shirt", "#a"))                 # (the app's own address isn't known: a push without a link)
        with mock.patch.dict(os.environ, NTFY_TOPIC_FILE=str(K.TMP / "none")), mock.patch.object(R, "PUSH_URL", "https://push.example"): self.assertFalse(R.pushes_on())


if __name__ == "__main__":
    unittest.main()
