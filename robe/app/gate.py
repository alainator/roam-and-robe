"""The app's own login: one password for the one person (or household) who uses it. The same file is in both apps.

LOGIN=password  (the standard) the app asks for a password. The first time it lets them choose one; that takes the setup code from the log, so that nobody else on
                the network can be faster.
LOGIN=proxy     a reverse proxy in front does the login (Authentik, Authelia, ...). Only what came through it (X-Forwarded-For) or from this machine is let in; so
                the port may only be reachable for the proxy.
A forgotten password: delete login.json in the data folder and start the app again. The worker shows its key instead (X-Runner-Key)."""
from __future__ import annotations

import re
import base64, hashlib, hmac, html, json, os, secrets, threading, time, urllib.parse
from pathlib import Path

DAYS, SHORTEST, WAIT_AFTER, LONGEST_WAIT, MOST = 90, 8, 5, 900, 50
OPEN = ("/healthz", "/manifest.webmanifest", "/icon.svg", "/favicon.ico")
LOCK = threading.Lock()
BAD: dict = {}       # address -> [how many wrong ones, when the next try is allowed]


def folder() -> Path:
    return Path(os.environ.get("DB_PATH", "/data/app.db")).parent


def by_proxy() -> bool:
    return os.environ.get("LOGIN", "password").strip().lower() == "proxy"


def load() -> dict:
    try:
        d = json.loads((folder() / "login.json").read_text())
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return {"broken": True}      # never "no password yet": then anybody could choose one


def save(d: dict) -> None:
    f, t = folder() / "login.json", folder() / "login.json.new"
    with open(os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as h:
        json.dump(d, h); h.flush(); os.fsync(h.fileno())
    t.replace(f)


def scramble(password: str, salt: bytes) -> str:
    return base64.b64encode(hashlib.scrypt(password.encode("utf-8", "replace"), salt=salt, n=2 ** 14, r=8, p=1, maxmem=2 ** 26)).decode()

def partner() -> dict | None:
    """The other app of the two (PARTNER_NAME, PARTNER_URL), for a way over; None when it isn't there."""
    name, url = " ".join(os.environ.get("PARTNER_NAME", "").split())[:40], os.environ.get("PARTNER_URL", "").strip()
    return {"name": name, "url": url} if name and re.fullmatch(r"https?://[^\s\"'<>]+", url) else None


def start(name: str) -> None:
    """At the app's start: says in the log what to do the first time."""
    if by_proxy() or load():
        return
    f = folder() / "setup-code"
    if not f.exists():
        with open(os.open(f, os.O_WRONLY | os.O_CREAT, 0o600), "w") as h:
            h.write("-".join("".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(4)) for _ in range(3)))
    print(f"\n  {name}: open it in a browser and choose your password. Setup code: {f.read_text().strip()}\n", flush=True)


def token_of(h) -> str:
    for part in (h.headers.get("Cookie") or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == cookie_name():
            return v
    return ""


def cookie_name() -> str:
    return "login_" + "".join(c for c in os.environ.get("APP", "app").lower() if c.isalnum())    # (both apps can be on one address with two ports)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def signed_in(h) -> bool:
    t = token_of(h)
    return bool(t) and load().get("sessions", {}).get(digest(t), 0) > time.time()


def brings_key(h) -> bool:
    try:
        key = (folder() / "runner.key").read_text().strip()
    except OSError:
        return False
    return bool(key) and hmac.compare_digest((h.headers.get("X-Runner-Key") or "").encode(), key.encode())


def lets_in(h) -> bool:
    """May this request go on? If not, it has its answer already: the login page, or 401 for the app's own requests."""
    path = urllib.parse.urlsplit(h.path).path
    if by_proxy():
        return True      # (the proxy asked already; what changes something without it needs the key, see has_key() in server.py)
    if path in ("/login", "/logout"):
        page(h, path)
        return False
    if path in OPEN or path.startswith("/icons/") or brings_key(h) or signed_in(h):
        return True
    drain(h)
    if h.command == "GET" and "text/html" in (h.headers.get("Accept") or ""):
        answer(h, 303, b"", {"Location": "/login"})
    else:
        answer(h, 401, json.dumps({"error": "Please sign in again.", "login": "/login"}).encode(), {"Content-Type": "application/json"})
    return False


def drain(h) -> bytes:
    n = h.headers.get("Content-Length") or "0"
    n = int(n) if n.isdigit() else 0
    if n > 10_000:
        h.close_connection = True
        return b""
    return h.rfile.read(n) if n else b""


def answer(h, code: int, body: bytes, head: dict) -> None:
    h.send_response(code)
    for k, v in ({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin", "X-Frame-Options": "DENY", "Content-Length": str(len(body))} | head).items():
        h.send_header(k, v)
    if h.close_connection:
        h.send_header("Connection", "close")
    h.end_headers()
    if h.command != "HEAD":
        h.wfile.write(body)


def cookie(h, token: str, seconds: int) -> str:
    safe = "; Secure" if (h.headers.get("X-Forwarded-Proto") or "").startswith("https") else ""
    return f"{cookie_name()}={token}; Path=/; Max-Age={seconds}; HttpOnly; SameSite=Lax{safe}"


def same_site(h) -> bool:
    """A form of another website can't sign anybody in or out here."""
    o = h.headers.get("Origin")
    return h.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none") and (not o or urllib.parse.urlsplit(o).netloc == h.headers.get("Host"))


def page(h, path: str) -> None:
    raw = drain(h)
    if path == "/logout":
        if h.command == "POST" and same_site(h):
            with LOCK:
                d = load(); d.get("sessions", {}).pop(digest(token_of(h)), None)
                if d and not d.get("broken"): save(d)
        return answer(h, 303, b"", {"Location": "/login", "Set-Cookie": cookie(h, "", 0)})
    if h.command != "POST":
        return answer(h, 303, b"", {"Location": "/"}) if signed_in(h) else show(h, "")
    if not same_site(h):
        return show(h, "That came from another page. Try it here.", 403)
    form = {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True, max_num_fields=8).items()}
    who, now = h.client_address[0], time.time()
    with LOCK:      # (one after the other: a guess costs 16 MB and some time)
        BAD.update({k: v for k, v in BAD.items() if v[1] > now - 86400}) if len(BAD) < 1000 else BAD.clear()
        n, until = BAD.get(who, [0, 0])
        if until > now:
            return show(h, f"Too many tries. Again in {int(until - now) + 1} seconds.", 429)
        d = load()
        if d.get("broken"):
            return show(h, "The login file can't be read. Look at login.json in the data folder.", 500)
        pw = form.get("password", "")
        if len(pw) > 1000:
            return show(h, "That's too long.", 400)
        if not d:
            code = folder() / "setup-code"
            right = code.exists() and hmac.compare_digest(form.get("code", "").strip().lower().encode(), code.read_text().strip().encode())
            if not right:
                wrong(who, n, now)
                return show(h, "That's not the setup code. It's in the app's log.", 403)
            if len(pw) < SHORTEST:
                return show(h, f"Take at least {SHORTEST} characters.", 400)
            if pw != form.get("again"):
                return show(h, "The two passwords aren't the same.", 400)
            salt = secrets.token_bytes(16)
            d = {"salt": base64.b64encode(salt).decode(), "password": scramble(pw, salt), "sessions": {}}
            code.unlink(missing_ok=True)
        elif not hmac.compare_digest(scramble(pw, base64.b64decode(d["salt"])), d["password"]):
            wrong(who, n, now)
            return show(h, "That's not the password.", 403)
        BAD.pop(who, None)
        t = secrets.token_urlsafe(32)
        live = {k: v for k, v in d.get("sessions", {}).items() if v > now}
        d["sessions"] = dict(sorted(live.items(), key=lambda x: x[1])[-MOST + 1:]) | {digest(t): int(now + DAYS * 86400)}
        save(d)
    answer(h, 303, b"", {"Location": "/", "Set-Cookie": cookie(h, t, DAYS * 86400)})


def wrong(who: str, n: int, now: float) -> None:
    BAD[who] = [n + 1, now + min(LONGEST_WAIT, 2 ** (n + 1 - WAIT_AFTER) * 5) if n + 1 >= WAIT_AFTER else 0]


def show(h, say: str, code: int = 200) -> None:
    first, name = not load(), html.escape(os.environ.get("APP_NAME") or os.environ.get("APP") or "This app")
    field = lambda n, label, more: f'<label>{label}<input name="{n}" {more} required></label>'
    fields = (field("code", "Setup code <small>(in the app\'s log)</small>", 'autocomplete="off" autocapitalize="none" autofocus') + field("password", "New password", f'type="password" autocomplete="new-password" minlength="{SHORTEST}"')
              + field("again", "The same again", 'type="password" autocomplete="new-password"')) if first else field("password", "Password", 'type="password" autocomplete="current-password" autofocus')
    body = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{name}</title>
<link rel="icon" href="/icon.svg"><style>
:root{{--bg:#f6f3ec;--ink:#22201c;--dim:#645e54;--line:#8d8678;--card:#fffdf8;--no:#a32b1c}}@media(prefers-color-scheme:dark){{:root{{--bg:#131210;--ink:#f1ece2;--dim:#b3ab9d;--line:#7a7366;--card:#1e1c19;--no:#ff9b8a}}}}
*{{box-sizing:border-box}}body{{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:var(--bg);color:var(--ink);font:17px/1.45 system-ui,sans-serif}}
main{{width:100%;max-width:360px}}img{{width:56px;height:56px}}h1{{font-size:26px;margin:14px 0 4px}}p{{margin:0 0 18px;color:var(--dim)}}p.no{{color:var(--no);font-weight:600}}
label{{display:block;margin:0 0 16px}}input{{display:block;width:100%;min-height:48px;margin-top:6px;padding:10px 12px;font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:10px}}
button{{width:100%;min-height:50px;border:0;border-radius:10px;font:inherit;font-weight:650;background:var(--ink);color:var(--bg)}}:focus-visible{{outline:3px solid #3d7dd8;outline-offset:2px}}</style>
<main><img src="/icon.svg" alt=""><h1>{name}</h1><p>{"Welcome. Choose the password for this app." if first else "Sign in"}</p>{f'<p class="no" role="alert">{html.escape(say)}</p>' if say else ''}
<form method="post" action="/login">{fields}<button>{"Save and start" if first else "Sign in"}</button></form></main></html>""".encode()
    answer(h, code, body, {"Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"})
