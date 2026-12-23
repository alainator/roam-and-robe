#!/usr/bin/env python3
"""Is there anything of a real person or a home server left in here?  python3 tools/scrub.py [paths]
The words to look for are private, so they aren't in this repo: SCRUB_WORDS, or ../private/scrub-words.txt, one regular expression a line (# starts a comment).
General patterns (mail addresses, private network addresses, home folders, tokens) are checked in any case. Exit 1 when something is found."""
import os, pathlib, re, subprocess, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
GENERAL = [r"[\w.+-]+@(?!example\.)[\w-]+\.(com|net|org|best|io|me)\b(?<!noreply@anthropic\.com)", r"\b(10\.\d+|192\.168|172\.(1[6-9]|2\d|3[01]))\.\d+\.\d+\b", r"/home/(?!worker\b|user\b)\w+", r"\b(sk-ant-|ghp_|tk_)[\w-]{12,}"]
f = pathlib.Path(os.environ.get("SCRUB_WORDS") or ROOT.parent / "private/scrub-words.txt")
words = [w for x in (f.read_text().splitlines() if f.exists() else []) if (w := x.split(" #")[0].strip()) and not w.startswith("#")]
if not words: print("(no private word list: only the general patterns)")
rx = re.compile("|".join(f"(?:{w})" for w in GENERAL + words), re.I)
names = sys.argv[1:] or subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
n = 0
for name in names:
    p = ROOT / name
    if p.is_dir() or not p.exists() or p.suffix in (".gif", ".png", ".webp", ".jpg", ".onnx"): continue
    if rx.search(name): print(f"{name}: the file's name"); n += 1
    for k, line in enumerate(p.read_text("utf-8", "replace").splitlines(), 1):
        for m in rx.finditer(line): print(f"{name}:{k}: {m[0]!r}  {line[max(0, m.start() - 40):m.end() + 40].strip()}"); n += 1
print(n, "found"); sys.exit(1 if n else 0)
