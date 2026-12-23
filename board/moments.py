"""Short full-screen moments that interrupt the loop, and the watcher that notices when one is due."""
import json, math, re, threading, time
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from base import N, TAU, WHITE, clean, ease, fit, font, get, mix, now
from flights import JET, TYPES
from today import PARTY, Today

CORAL, GOLD, SOFT = (255, 134, 92), (255, 208, 120), (188, 202, 209)
RARE = {"A388": "Airbus A380", "A3ST": "Airbus Beluga", "A337": "Airbus Beluga XL", "A124": "Antonov An-124", "B744": "Boeing 747", "B748": "Boeing 747-8", "BLCF": "Boeing Dreamlifter",
        "C17": "C-17 Globemaster", "C5M": "C-5 Galaxy", "K35R": "KC-135 tanker", "A400": "Airbus A400M", "EUFI": "Eurofighter", "B52": "B-52 bomber", "CONC": "Concorde", "DC10": "DC-10", "MD11": "MD-11", "A342": "Airbus A340", "A343": "Airbus A340", "A345": "Airbus A340", "A346": "Airbus A340"}


class Moment:
    """One event: kind, big title, smaller line, optional small line."""
    def __init__(self, kind, title="", line="", small="", color=CORAL):
        self.kind, self.title, self.line, self.small, self.color = kind, title, line, small, color
        self.seconds = {"newyear": 100, "plane": 9}.get(kind, 8)


class Stage:
    """Draws moments; wrapped by the player like any live screen."""
    def __init__(self, today, printer):
        self.today, self.printer, self.m, self.seconds = today, printer, None, 8
        yy, xx = np.mgrid[0:N, 0:N].astype("float32") - 179.5; self.rad = np.hypot(xx, yy); self.ang = np.arctan2(yy, xx)
        rng = np.random.default_rng(2); self.bits = [(rng.random() * TAU, .45 + rng.random() * .75, rng.integers(5), 2.5 + rng.random() * 3, rng.random() * TAU) for _ in range(80)]

    def prepare(self, seconds):
        pass

    def start(self, m):
        self.m, self.seconds = m, m.seconds
        g = np.clip(1 - self.rad / 185, 0, 1)[..., None] ** 1.3
        self.bg = Image.fromarray((np.array([11, 15, 20]) + (np.array(m.color) * .3) * g).astype("uint8"))

    def burst(self, d, t, t0, cy, s=2):
        q = t - t0
        if q <= 0:
            return
        for a, v, c, r, ph in self.bits:
            f = 1 - math.exp(-q * 2.6 * v); x, y = 180 + math.cos(a) * 210 * v * f, cy + math.sin(a) * 210 * v * f + q * q * 20; w = r * math.cos(q * 6 + ph); al = int(255 * max(0, min(1, 3 - q * .75)))
            if al:
                ca, sa = math.cos(ph + q * 2), math.sin(ph + q * 2); d.polygon([((x + p * ca - k * sa) * s, (y + p * sa + k * ca) * s) for p, k in ((-w, -r * .6), (w, -r * .6), (w, r * .6), (-w, r * .6))], fill=PARTY[c] + (al,))

    def frame(self, t):
        m = self.m
        if m.kind == "newyear":
            n = now(); return self.today.frame(t, "newyear" if n.month == 1 or not m.title else "eve")
        im = self.bg.copy(); S = 2; lay = Image.new("RGBA", (N * S, N * S), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        pop = lambda v: 0 if v <= 0 else 1 + 2.7 * (min(1, v) - 1) ** 3 + 1.7 * (min(1, v) - 1) ** 2
        cy = 142
        for k in range(3):  # rings running outwards
            q = (t - .35 - k * .22) / 1.3
            if 0 < q < 1:
                r = 40 + 170 * ease(q); d.ellipse([(180 - r) * S, (cy - r) * S, (180 + r) * S, (cy + r) * S], outline=m.color + (int(170 * (1 - q)),), width=5)
        if m.kind == "star":
            self.burst(d, t, .5, cy); z = 62 * pop(t / .7) * (1 + .03 * math.sin(t * 3)); w = (1 - ease(t / .9)) * -3.4 + math.sin(t * 1.3) * .06
            P = lambda r, i: ((180 + r * math.sin(i * TAU / 10 + w)) * S, (cy - r * math.cos(i * TAU / 10 + w)) * S); R = lambda i: z if i % 2 == 0 else z * .44
            for i in range(10):  # facets, each catching the light differently
                a = (i + .5) * TAU / 10 + w; f = .5 + .5 * math.cos(a + .8); d.polygon([(180 * S, cy * S), P(R(i), i), P(R(i + 1), i + 1)], fill=mix((214, 136, 40), (255, 232, 150), f if i % 2 else f * .7) + (255,))
        elif m.kind == "print":
            self.burst(d, t, 1.1, cy)
        elif m.kind == "plane":
            q = t / self.seconds; x, y = -110 + 580 * q, 196 - 128 * q + 18 * math.sin(q * 3); w = math.radians(74) - .1 * math.cos(q * 3); z = 6.2 * (1 + .12 * q); ca, sa = math.cos(w), math.sin(w)
            T = lambda p, k: ((x + (p * ca - k * sa) * z) * S, (y + (p * sa + k * ca) * z) * S)
            for e in (-9.4, -5.4, 5.4, 9.4):
                for j in range(12):
                    a, b = 5 + j * 6, 11.5 + j * 6; f = 1 - j / 12; d.line([T(e, a), T(e, b)], fill=(236, 242, 246, int(120 * f)), width=int(5 + j * 1.2))
            body = JET + [(-p, k) for p, k in JET[::-1]]; d.polygon([(X + 9 * S, Y + 15 * S) for X, Y in (T(p, k) for p, k in body)], fill=(0, 0, 0, 80))
            for e, k in ((-9.6, 1.6), (-5.4, -1.2), (5.4, -1.2), (9.6, 1.6)):
                d.polygon([T(e - .95, k - 1.9), T(e + .95, k - 1.9), T(e + .85, k + 2), T(e - .85, k + 2)], fill=(176, 190, 200, 255))
            d.polygon([T(p, k) for p, k in body], fill=(246, 249, 250, 255)); d.polygon([T(p, k) for p, k in JET] , fill=(214, 223, 229, 255)); d.polygon([T(-1, -14.2), T(1, -14.2), T(1.2, -13.2), T(-1.2, -13.2)], fill=(34, 44, 52, 255))
        lay = lay.reduce(S); im.paste(lay.convert("RGB"), (0, 0), lay.getchannel("A"))
        if m.kind == "print":
            rgb, a = self.printer.vase(t * 1.6, ease(t / 1.1), m.color); im.paste(rgb, (95, 62), a)
        q = ease((t - .7) / .5); lab = Image.new("L", (N, 130)); e = ImageDraw.Draw(lab); fit(e, m.title, 180, 22, 600, 30, 18, 280, 255); fit(e, m.line, 180, 56, 500, 19, 13, 250, 225); fit(e, m.small, 180, 82, 400, 15, 12, 200, 150)
        sh = lab.filter(ImageFilter.GaussianBlur(5)); dy = int(16 * (1 - q)); im.paste((6, 9, 13), (0, 226 + dy), sh.point(lambda v: int(v * .8 * q))); im.paste(WHITE, (0, 224 + dy), lab.point(lambda v: int(v * q)))
        return im


class Watcher:
    """Looks for new GitHub stars, finished prints, and big or unusual planes."""
    def __init__(self, control, github, flights, printer):
        self.c, self.github, self.flights, self.seen = control, github, flights, {}
        if printer:
            printer.on_finish = lambda name: self.fire("print", Moment("print", "Print finished", name, now().strftime("done at %H:%M"), (printer.state or {}).get("color", CORAL)))
        threading.Thread(target=self.loop, daemon=True).start()

    def fire(self, kind, m):
        if self.c.settings["events"].get(kind) and not self.c.night():
            self.c.push(m)

    def loop(self):
        stars = planes = 0
        while True:
            t = time.monotonic()
            on = self.c.settings["events"]
            try:
                if self.github and on.get("star") and (not stars or t - stars > 900):
                    stars = t; self.stars()
                if self.flights and on.get("plane") and not self.c.night() and t - planes > 60:
                    planes = t; self.planes()
            except Exception as e:
                print("watcher:", type(e).__name__, e, flush=True)
            time.sleep(10)

    def stars(self):
        user = re.sub(r"[^A-Za-z0-9-]", "", self.github.cfg["user"]); rows = json.loads(get("https://api.github.com/users/%s/repos?per_page=100" % user))
        new = {r["name"]: int(r["stargazers_count"]) for r in rows}; old = self.c.state.get("stars")
        if old is not None:
            for name, k in new.items():
                if k > old.get(name, 0):
                    self.fire("star", Moment("star", "New star!" if k - old.get(name, 0) == 1 else "%d new stars!" % (k - old.get(name, 0)), clean(name, 40), "%d star%s in total" % (k, "" if k == 1 else "s"), GOLD))
        self.c.remember(stars=new)

    def planes(self):
        f = self.flights
        if f.stamp is None or time.monotonic() - f.stamp > 40:
            f.fetch()
        t = time.monotonic()
        for p in f.near(t):
            if p["type"] in RARE and t - self.seen.get(p["id"], -1e9) > 6 * 3600:
                self.seen[p["id"]] = t; r, _ = f.route(p); self.fire("plane", self.plane(p, r)); break

    def plane(self, p, r):
        return Moment("plane", RARE.get(p["type"], TYPES.get(p["type"], p["type"])), "%s to %s" % (r["a"], r["b"]) if r else p["call"] or "overhead now", "{:,} m above you".format(int(round(p["alt"], -1))), (92, 150, 206))
