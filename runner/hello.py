#!/usr/bin/env python3
"""Tells the apps what this worker can do just now (POST /api/runner/hello), so that their pages only show what works: at the start, when something changes, and
every 10 minutes. An app that hears nothing for 15 minutes knows that the worker is away. Looking costs nothing: Claude itself is never asked."""
import json, pathlib, sys, time, urllib.error, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import runner as R  # noqa: E402

EVERY, LOOK = 600, 60      # seconds between two hellos; between two looks


def cuts() -> bool:
    try:
        import pictures  # noqa: F401
        return True
    except ImportError:
        return False


def comfy() -> bool:
    url = R.ENV("COMFYUI_URL").rstrip("/")
    try:
        return bool(url) and urllib.request.urlopen(url + "/system_stats", timeout=5).status == 200
    except (OSError, ValueError):
        return False


def can() -> dict:
    claude = R.claude_ready()
    return {"claude": claude, "browser": bool(R.BROWSER) and R.browser_up(), "push": R.pushes_on(), "vision": bool(R.ENV("OLLAMA_URL")), "cutout": cuts(), "comfy": comfy(), "deals": claude and R.ENV("DEALS") == "1", "version": R.VERSION}


def tell(said: dict, now: float) -> None:
    """said: app -> (when, what it heard last). An app that doesn't answer hears it with the next look."""
    what = can()
    for app in R.mine():
        at, was = said.get(app, (0, None))
        if was == what and now - at < EVERY:
            continue
        try:
            R.call(app, "/api/runner/hello", what)
        except urllib.error.HTTPError as e:
            if e.code != 404:   # (an app that doesn't know this yet)
                R.log("hello:", app, "says", R.why(e))
                continue
        except (OSError, ValueError):
            continue
        if was != what:
            R.log("hello:", app, "|", ", ".join(k for k, v in what.items() if v is True) or "nothing is set up yet")
        said[app] = (now, what)


def main() -> None:
    if "--once" in sys.argv:
        return print(json.dumps(can()))
    said: dict = {}
    while True:
        tell(said, time.monotonic())
        time.sleep(LOOK if said else 10)      # (at the start the apps may need a moment)


if __name__ == "__main__":
    main()
