#!/usr/bin/env python3
"""The pictures and films of the README, from the demo:  python3 demo/record.py  (needs Playwright with its Chromium, and ffmpeg)"""
import os, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
HERE = Path(__file__).resolve().parent; OUT = HERE.parent / "docs/images"; EXE = os.environ.get("CHROME") or None; FPS = 12
ENV = os.environ | {"ROAM_PORT": "8331", "ROBE_PORT": "8332"}; ROAM, ROBE = "http://127.0.0.1:8331/", "http://127.0.0.1:8332/"
DOT = "(p)=>{let d=document.getElementById('dot__');if(!d){d=document.createElement('div');d.id='dot__';d.style.cssText='position:fixed;z-index:99999;width:34px;height:34px;margin:-17px;border-radius:50%;background:rgba(193,95,60,.45);border:2px solid rgba(193,95,60,.9);pointer-events:none';document.body.append(d)}if(p){d.style.left=p[0]+'px';d.style.top=p[1]+'px';d.style.display='block'}else d.style.display='none'}"

class Film:
    def __init__(self, b, url, at):
        self.dir = Path(tempfile.mkdtemp()); self.n = 0
        self.c = b.new_context(viewport={"width": 360, "height": 740}, device_scale_factor=1.25, has_touch=True, is_mobile=True, locale="en-US", timezone_id="America/Chicago", service_workers="block"); self.p = self.c.new_page(); self.p.goto(url + at); self.p.wait_for_timeout(2500)
    def shot(self): self.p.screenshot(path=self.dir / f"{self.n:04d}.png"); self.n += 1
    def hold(self, seconds):
        self.shot(); last = self.dir / f"{self.n - 1:04d}.png"
        for _ in range(int(seconds * FPS) - 1): shutil.copy(last, self.dir / f"{self.n:04d}.png"); self.n += 1
    def tap(self, what, after=.9):
        x = self.p.locator(what).first; x.scroll_into_view_if_needed(); r = x.bounding_box(); self.p.evaluate(DOT, [r["x"] + r["width"] / 2, r["y"] + r["height"] / 2]); self.hold(.35); x.click(); self.p.evaluate(DOT, None)
        for _ in range(4): self.p.wait_for_timeout(40); self.shot()
        self.p.wait_for_timeout(350); self.hold(after)
    def glide(self, what, by, seconds=1.0, axis="y"):
        n = int(seconds * FPS); start = self.p.evaluate("([w,a])=>{const e=w?document.querySelector(w):document.scrollingElement;return a==='y'?e.scrollTop:e.scrollLeft}", [what, axis]); ease = lambda t: t * t * (3 - 2 * t)
        for k in range(1, n + 1): self.p.evaluate("([w,a,v])=>{const e=w?document.querySelector(w):document.scrollingElement;e.style.scrollSnapType='none';e.style.scrollBehavior='auto';a==='y'?e.scrollTop=v:e.scrollLeft=v}", [what, axis, start + by * ease(k / n)]); self.shot()
    def save(self, name):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", str(self.dir / "%04d.png"), "-vf", "split[a][b];[a]palettegen=max_colors=160:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4", "-gifflags", "-transdiff", str(OUT / name)], check=True)
        print(name, self.n, "frames", (OUT / name).stat().st_size // 1024, "KB"); self.c.close(); shutil.rmtree(self.dir)

if __name__ == "__main__":
    demo = subprocess.Popen([sys.executable, "-B", str(HERE / "demo.py")], env=ENV, stdout=subprocess.DEVNULL)
    try:
        for u in (ROAM, ROBE):
            for _ in range(60):
                try: urllib.request.urlopen(u + "healthz", timeout=2); break
                except OSError: time.sleep(.5)
        time.sleep(4)
        with sync_playwright() as pw:
            b = pw.chromium.launch(executable_path=EXE)
            phone = {"viewport": {"width": 360, "height": 740}, "device_scale_factor": 2, "is_mobile": True, "has_touch": True}; desk = {"viewport": {"width": 1440, "height": 900}}
            for name, url, at, how in (("roam-trip", ROAM, "#trip/1/overview", phone), ("roam-packing", ROAM, "#trip/1/packing", phone), ("roam-ideas", ROAM, "#ideas", phone), ("robe-outfits", ROBE, "#outfits", phone), ("robe-wishlist", ROBE, "#wish", phone), ("robe-sizes", ROBE, "#sizes", phone),
                                       ("roam-desk", ROAM, "#trip/1/overview", desk), ("robe-desk", ROBE, "#closet", desk)):
                c = b.new_context(locale="en-US", timezone_id="America/Chicago", service_workers="block", **how); p = c.new_page(); p.goto(url + at); p.wait_for_timeout(6000)
                if at == "#sizes": p.evaluate("[...document.querySelectorAll('#tab-sizes h2, #tab-sizes h3')].find(h => /measurements/.test(h.textContent)).scrollIntoView()"); p.evaluate("scrollBy(0, -20)"); p.wait_for_timeout(600)
                p.screenshot(path=OUT / f"{name}.png"); c.close()
            f = Film(b, ROAM, "#ideas"); f.hold(1); f.glide(None, 420, 1.4); f.hold(.4); f.glide(None, -420, .8); f.tap('[data-tab=trips]', .9); f.tap('a[href*="trip/1"], [data-go*="trip/1"]', 1.4); f.glide(None, 260, .9); f.hold(.6); f.glide(None, -260, .5); f.tap('.chips >> text=Packing', 1.4)
            f.glide(".looks", 130, .9, "x"); f.hold(.5); f.glide(None, 230, .9); f.tap("[data-tick=pack] >> nth=0", .5); f.tap("[data-tick=pack] >> nth=1", .5); f.hold(.8); f.save("roam.gif")
            f = Film(b, ROBE, "#today"); f.hold(1.3); f.glide(".cards", 310, .9, "x"); f.hold(1); f.glide(".cards", -310, .7, "x"); f.tap('[data-pickwear=t0]', 1.6); f.p.wait_for_timeout(9000); f.tap('[data-tab=closet]', .9); f.glide(None, 520, 1.5); f.hold(.4); f.glide(None, -520, .7); f.tap('.chips >> text=Jackets', 1.1); f.tap('[data-tab=outfits]', 1.3); f.tap('.leaf:has(img.shot) >> nth=0', 1.4); f.glide(None, 330, 1.1); f.hold(.8); f.save("robe.gif")
            b.close()
    finally: demo.send_signal(2); demo.wait()
