#!/usr/bin/env python3
"""The worker of the travel and the wardrobe app: everything they do by themselves, in one container. It keeps three programs running (the checks, the helper, and
the one that tells the apps what works here) and starts the others at their times, by the clock of the container (TZ).

  WORKER_APPS   "roam", "robe" or both (the standard): whose work is done here. An app that isn't installed is left out by itself.
  DEALS         1: look for flight deals in the mail (needs Gmail connected to the Claude account)
  WORKER_OFF    names from JOBS that are switched off, e.g. "deals ideas"
  worker.py plan          prints when everything runs next
  worker.py health        for Docker: 0 while the worker goes round and its programs run
A time that was missed (the server was off) is made up for once, when the job says so."""
import datetime as dt, json, os, pathlib, random, signal, subprocess, sys, time

CODE = pathlib.Path(os.environ.get("CODE_DIR") or pathlib.Path(__file__).resolve().parent.parent / "runner")
sys.path.insert(0, str(CODE))
from runner import ENV, STATE, load, log, save  # noqa: E402
from runner import mine as apps  # noqa: E402

LAST, BEAT = STATE / "worker.json", STATE / "worker.beat"
ALWAYS = {"runner": ["runner.py"], "helper": ["helper.py"], "hello": ["hello.py"]}
# name: (app, what to run, weekday or None (0 = Monday), [hours] or None for every hour, minute, up to so many seconds later, stopped after so many seconds)
JOBS = {
    "hourly": ("travel", ["recheck.py", "hourly"], None, None, 5, 0, 3000),
    "recheck": ("travel", ["recheck.py"], None, [9], 30, 1200, 7200),
    "deals": ("travel", ["deals.py"], None, [8, 12, 17], 20, 300, 5400),
    "daily": ("wardrobe", ["robe_daily.py", "hourly"], None, None, 0, 0, 3000),
    "ideas": ("wardrobe", ["robe_daily.py", "ideas"], 6, [10], 0, 1800, 1200),
}


def mine() -> dict:
    off, here = ENV("WORKER_OFF").replace(",", " ").split() + ["deals"] * (ENV("DEALS") != "1"), apps()
    return {n: j for n, j in JOBS.items() if j[0] in here and n not in off}


def slot(job: tuple, now: dt.datetime) -> dt.datetime:
    """The last time this job should have started, up to now."""
    _, _, weekday, hours, minute, _, _ = job
    t = now.replace(minute=minute, second=0, microsecond=0)
    while t > now or hours is not None and t.hour not in hours or weekday is not None and t.weekday() != weekday:
        t -= dt.timedelta(hours=1)
    return t


def after(job: tuple, now: dt.datetime) -> dt.datetime:
    t = slot(job, now) + dt.timedelta(hours=1)
    while job[3] is not None and t.hour not in job[3] or job[2] is not None and t.weekday() != job[2]:
        t += dt.timedelta(hours=1)
    return t


def start(what: list) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-I", str(CODE / what[0]), *what[1:]], start_new_session=True)


def stop(p: subprocess.Popen, wait: float = 8) -> None:
    """The program and what it started (Claude too)."""
    for sig, left in ((signal.SIGTERM, wait), (signal.SIGKILL, 5)):
        try:
            os.killpg(p.pid, sig)
        except ProcessLookupError:
            pass
        try:
            p.wait(left)
            if sig == signal.SIGTERM:
                continue
        except subprocess.TimeoutExpired:
            pass


class Worker:
    def __init__(self):
        self.on = {}          # always running: name -> Popen
        self.again = {}       # ... name -> not started again before
        self.busy = {}        # a job at work: name -> (Popen, when it's stopped)
        self.due = {}         # a job whose time has come: name -> (when it starts, its slot)
        self.last = load(LAST)

    def round(self, now: dt.datetime) -> None:
        clock = time.monotonic()
        for name, what in ALWAYS.items():
            p = self.on.get(name)
            if p and p.poll() is not None:
                log("worker:", name, "ended with", p.returncode, "- again in 30 seconds")
                self.again[name], self.on[name] = clock + 30, None
            if not self.on.get(name) and self.again.get(name, 0) <= clock:
                self.on[name] = start(what)
        for name, (p, until) in list(self.busy.items()):
            if p.poll() is not None:
                if p.returncode:
                    log("worker:", name, "ended with", p.returncode)
                del self.busy[name]
            elif clock > until:
                log("worker:", name, "took too long, stopped")
                stop(p)
                del self.busy[name]
        for name, job in mine().items():
            s = slot(job, now).isoformat()
            if name not in self.last:      # the first time ever: nothing to make up for
                self.keep(name, s)
            elif self.last[name] < s and name not in self.due:
                self.due[name] = (clock + random.uniform(0, job[5]), s)
            if name in self.due and self.due[name][0] <= clock and name not in self.busy:
                self.keep(name, self.due.pop(name)[1])   # (before it starts: a job that brings the container down isn't started over and over)
                log("worker: starts", name)
                self.busy[name] = (start(job[1]), clock + job[6])
        BEAT.touch()

    def keep(self, name: str, s: str) -> None:
        self.last[name] = s
        save(LAST, self.last)

    def end(self) -> None:
        for p in [p for p in self.on.values() if p] + [p for p, _ in self.busy.values()]:
            stop(p, 4)


def healthy() -> bool:
    try:
        return time.time() - BEAT.stat().st_mtime < 120
    except OSError:
        return False


def main() -> None:
    if "health" in sys.argv:
        sys.exit(0 if healthy() else 1)
    now = dt.datetime.now()
    if "plan" in sys.argv:
        for n, j in mine().items():
            print(f"{n:8} {after(j, now):%a %b %-d %H:%M}" + (f" (up to {j[5] // 60} min later)" if j[5] else ""))
        return
    log("worker for", " and ".join(apps()) or "no app yet: it waits for the first one to start", "| jobs:", ", ".join(mine()) or "none")
    w, going = Worker(), [True]
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: going.clear())
    while going:
        w.round(dt.datetime.now())
        time.sleep(1)
    w.end()


if __name__ == "__main__":
    main()
