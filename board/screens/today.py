"""Special days: the run-up to Christmas, Christmas, New Year and your birthday. On any other day the screen is skipped."""
import math
from datetime import date, datetime, timedelta
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from base import N, TAU, WHITE, Styled, disc, ease, fit, font, mix, now
from weather import Weather, WATER, skyline

SOFT, GOLD = (204, 214, 226), (255, 208, 120)
PARTY = [(255, 134, 92), (255, 208, 120), (120, 214, 170), (110, 176, 238), (238, 130, 170)]


def occasion(n, birthday=""):
    """What to celebrate on this date, or None."""
    if birthday and n.strftime("%m-%d") == birthday:
        return "birthday"
    if n.month == 12 and n.day <= 23:
        return "advent"
    if n.month == 12 and n.day <= 26:
        return "christmas"
    if n.month == 12 and n.day == 31:
        return "eve"
    if n.month == 1 and n.day == 1:
        return "newyear"
    return None


class Fireworks:
    def __init__(self, seed=3):
        rng = np.random.default_rng(seed); self.b = [(i * .42 + rng.random() * .3, 60 + rng.random() * 240, 60 + rng.random() * 105, 48 + rng.random() * 34, PARTY[rng.integers(5)] if rng.random() < .75 else (240, 244, 255), rng.random()) for i in range(200)]

    def draw(self, d, t, every=1.0, ground=286):
        t *= every
        for t0, x, y, r, c, ph in self.b:
            s = t - t0
            if not 0 < s < 2.5:
                continue
            if s < .7:
                f = 1 - (1 - s / .7) ** 2; y1 = ground + (y - ground) * f; d.line([(x, y1 + 11 * (1 - f) + 3), (x, y1)], fill=(255, 224, 170, 220), width=2); continue
            s -= .7; fade = max(0, 1 - s / 1.7) ** 1.4; reach = r * (1 - math.exp(-s * 3.4))
            if s < .12:
                d.ellipse([x - 16, y - 16, x + 16, y + 16], fill=(255, 255, 255, 190))
            for ring, n in ((1, 22), (.62, 14)):
                for k in range(n):
                    a = (k + ph + ring) * TAU / n; q = reach * ring; tail = q * (.72 + .2 * min(1, s)); g = s * s * 13
                    d.line([(x + tail * math.cos(a), y + tail * math.sin(a) + g * .75), (x + q * math.cos(a), y + q * math.sin(a) + g)], fill=mix((255, 255, 255), c, min(1, s * 3)) + (int(255 * fade),), width=2)


class Today(Styled):
    STYLES = (("scene", "Scenes"), ("poster", "Poster"), ("lights", "String lights"))
    birthday, person = "", ""

    def __init__(self, cfg):
        self.seconds = max(6, float(cfg.get("seconds", 14)))
        self.city = str(cfg.get("skyline", ""))
        self.what = None
        rng = np.random.default_rng(8)
        self.flakes = [Weather.dots(None, rng, n, r) for n, r in ((80, 1.0), (46, 1.7), (20, 2.6))]
        self.fire = Fireworks(); self.cache = {}
        self.confetti = [(rng.random() * N, rng.random() * 420, 34 + rng.random() * 46, rng.random() * TAU, PARTY[rng.integers(5)], 3 + rng.random() * 3) for _ in range(70)]

    def prepare(self, seconds):
        pass

    def ready(self):
        return occasion(now(), self.birthday) is not None

    def say(self, im, s, y, w, size, width, col=WHITE, alpha=1.0):
        """Centred text with a soft shadow, cached."""
        k = (s, y, w, size, col)
        if k not in self.cache:
            if len(self.cache) > 60:
                self.cache.clear()
            m = Image.new("L", (N, size * 2)); fit(ImageDraw.Draw(m), s, 180, size, w, size, 14, width, 255)
            self.cache[k] = m, m.filter(ImageFilter.GaussianBlur(5)).point(lambda v: min(255, int(v * .9)))
        m, sh = self.cache[k]
        if alpha < 1:
            m, sh = (q.point(lambda v: int(v * alpha)) for q in (m, sh))
        im.paste((5, 9, 18), (0, y - size + 2), sh); im.paste(col, (0, y - size), m)

    def town(self, party=False):
        k = "town"
        if not hasattr(self, "_town"):
            y = np.linspace(0, 1, N)[:, None]; cols = [(6, 11, 30), (16, 28, 62), (44, 62, 108)]
            g = np.concatenate([np.interp(y, [0, .5, .85], [c[i] for c in cols]) for i in range(3)], 1)
            base = Image.fromarray(np.repeat(g[:, None], N, 1).astype("uint8")); sky = skyline(self.city, (52, 66, 106), (13, 18, 34), 1)
            self._base, self._town = base, sky
        return self._base.copy(), self._town

    def tree(self):
        """Snowy hill with a fir tree; returns the picture and the places of the lights."""
        if hasattr(self, "_tree"):
            return self._tree
        S = 4; base, _ = self.town(); im = base.resize((N * S, N * S), Image.BICUBIC); d = ImageDraw.Draw(im); rng = np.random.default_rng(5)
        for _ in range(110):
            x, y, b = rng.random() * N, rng.random() * 230, rng.random(); q = .5 + b * .7; d.ellipse([(x - q) * S, (y - q) * S, (x + q) * S, (y + q) * S], fill=mix((60, 78, 120), (235, 240, 255), b))
        hill = lambda x, y0, a, f, p: y0 - a * math.sin(x / f + p)
        for y0, a, f, p, c in ((258, 13, 52, .4, (52, 72, 118)), (276, 10, 40, 2, (96, 118, 164))):
            d.polygon([(0, N * S)] + [(x * S, hill(x, y0, a, f, p) * S) for x in range(0, N + 4, 4)] + [(N * S, N * S)], fill=c)
        for x, y, h in ((44, 268, 46), (74, 274, 34), (302, 268, 52), (330, 274, 36), (274, 276, 28)):
            for k in range(3):
                w = h * (.2 + .1 * k); t = y - h + h * .24 * k; d.polygon([(x * S, t * S), ((x + w) * S, (t + h * .5) * S), ((x - w) * S, (t + h * .5) * S)], fill=(26, 44, 70)); d.polygon([(x * S, t * S), ((x + w * .42) * S, (t + h * .2) * S), ((x - w * .42) * S, (t + h * .2) * S)], fill=(176, 194, 224))
        d.polygon([(0, N * S)] + [(x * S, hill(x, 306, 7, 70, 1) * S) for x in range(0, N + 4, 4)] + [(N * S, N * S)], fill=(206, 218, 240))
        d.ellipse([112 * S, 300 * S, 248 * S, 326 * S], fill=(166, 184, 218)); d.rectangle([172 * S, 292 * S, 188 * S, 312 * S], fill=(74, 50, 42))
        lights = []
        for k in range(5):  # five layers of branches, each with a snowy edge
            top, w, h = 128 + k * 29, 27 + k * 13.5, 54 + k * 2
            pts = [(180, top)]; n = 7 + k * 2
            edge = [(180 + w * (1 - 2 * i / n), top + h - (0 if i % 2 else 7) - 9 * abs(1 - 2 * i / n) ** 2 * -1) for i in range(n + 1)]
            d.polygon([(x * S, (y + 7) * S) for x, y in pts + edge], fill=(12, 48, 46)); d.polygon([(x * S, y * S) for x, y in pts + edge], fill=mix((18, 78, 62), (34, 112, 82), 1 - k / 5))
            half = [(180, top)] + [q for q in edge if q[0] <= 181] + [(180, top + h - 4)]; d.polygon([(x * S, y * S) for x, y in half], fill=mix((26, 98, 74), (52, 142, 100), 1 - k / 5))
            for a, b in zip(edge, edge[1:]):
                d.line([(a[0] * S, a[1] * S), (b[0] * S, b[1] * S)], fill=(226, 236, 248), width=int(3.4 * S)); d.ellipse([(a[0] - 1.7) * S, (a[1] - 1.7) * S, (a[0] + 1.7) * S, (a[1] + 1.7) * S], fill=(226, 236, 248))
            for i in range(3 + k):
                f = (i + .5) / (3 + k); lights.append((180 + w * .8 * (1 - 2 * f), top + h * .66 + 9 * math.sin(f * math.pi), PARTY[(i + k * 2) % 5]))
        for x, w, h, c, rb in ((132, 26, 20, (206, 62, 72), GOLD), (208, 30, 17, (72, 132, 206), (240, 244, 250)), (230, 18, 24, (120, 190, 140), (206, 62, 72))):
            y = 318; d.rectangle([x * S, (y - h) * S, (x + w) * S, y * S], fill=c); d.rectangle([(x + w * .42) * S, (y - h) * S, (x + w * .58) * S, y * S], fill=rb)
            for q in (-1, 1):
                d.ellipse([(x + w / 2 + q * 4 - 4) * S, (y - h - 5) * S, (x + w / 2 + q * 4 + 4) * S, (y - h + 1) * S], outline=rb, width=2 * S)
        glow = Image.new("RGB", (57, 57)); g = np.mgrid[0:57, 0:57] - 28; q = np.hypot(*g)
        self.halo = Image.fromarray((np.clip(np.exp(-(q / 9) ** 2) * 190, 0, 255) * np.clip((28 - q) / 8, 0, 1)).astype("uint8")); self.dot = Image.fromarray((np.clip(3.6 - q, 0, 1) * 255).astype("uint8"))
        S2 = 6; st = Image.new("L", (44 * S2, 44 * S2)); ImageDraw.Draw(st).polygon([((22 + r * math.sin(a)) * S2, (22 - r * math.cos(a)) * S2) for r, a in ((15 if i % 2 == 0 else 6.2, i * TAU / 10) for i in range(10))], fill=255)
        self.star = st.resize((44, 44), Image.LANCZOS)
        self._tree = im.resize((N, N), Image.LANCZOS), lights
        return self._tree

    def snow(self, im, t):
        for i, m in enumerate(self.flakes):
            im.paste(WHITE, (0, 0), ImageChops.offset(m, int(math.sin(t * .5 + i * 2) * 16 + t * 5), int(t * (22 + i * 16))))

    def frame(self, t, what=None):
        self.what = what
        return super().frame(t)

    def draw_scene(self, t):
        n, what = now(), self.what; what = what or occasion(n, self.birthday) or "advent"
        if what in ("advent", "christmas"):
            base, lights = self.tree(); im = base.copy()
            for i, (x, y, c) in enumerate(lights):
                b = .35 + .65 * (.5 + .5 * math.sin(t * 2.2 + i * 2.4)) * ease((t - .4 - i * .03) / .4)
                at = (int(x) - 28, int(y) - 28); im.paste(c, at, self.halo.point(lambda v: int(v * b))); im.paste(mix(c, (255, 255, 255), .45 + .4 * b), at, self.dot)
            b = .75 + .25 * math.sin(t * 3); im.paste(GOLD, (152, 96), self.halo.point(lambda v: int(v * b))); im.paste((255, 236, 176), (158, 102), self.star)
            self.snow(im, t)
            if what == "christmas":
                self.say(im, "Merry Christmas", 58, 600, 29, 270); self.say(im, self.person, 88, 500, 18, 200, SOFT) if self.person else None
            else:
                k = 24 - n.day; self.say(im, "%d day%s" % (k, "" if k == 1 else "s"), 50, 600, 34, 220); self.say(im, "until Christmas", 82, 500, 18, 220, SOFT)
            return im
        if what in ("eve", "newyear"):
            base, town = self.town(); im = base; lay = Image.new("RGBA", (N, N), (0, 0, 0, 0))
            self.fire.draw(ImageDraw.Draw(lay), t, 1.7 if what == "newyear" else .45)
            a = lay.getchannel("A"); im.paste(lay.convert("RGB"), (0, 0), a)
            im.paste(town, (0, 0), town); mir = im.crop((0, 2 * WATER - N, N, WATER)).transpose(Image.FLIP_TOP_BOTTOM).filter(ImageFilter.GaussianBlur(1.6)); im.paste(Image.blend(mir, Image.new("RGB", mir.size, (12, 20, 42)), .35), (0, WATER))
            if what == "newyear":
                self.say(im, "Happy New Year", 104, 600, 27, 280); self.say(im, str(n.year if n.month == 1 else n.year + 1), 156, 600, 66, 260, GOLD)
            else:
                left = int((datetime(n.year + 1, 1, 1) - n).total_seconds()) + 1; h, m, s = left // 3600, left // 60 % 60, left % 60
                if left <= 60:
                    self.say(im, str(left), 150, 600, 96, 260, GOLD)
                else:
                    self.say(im, "%d:%02d:%02d" % (h, m, s), 140, 500, 58, 290); self.say(im, "until %d" % (n.year + 1), 186, 500, 20, 220, SOFT)
            return im
        # birthday
        S = 3
        if not hasattr(self, "_cake"):
            yy, xx = np.mgrid[0:N, 0:N].astype("float32") - 179.5; g = np.clip(1 - np.hypot(xx, yy - 40) / 210, 0, 1)[..., None]
            o = Image.fromarray((np.array([22, 20, 44]) + np.array([74, 44, 78]) * g).astype("uint8")).resize((N * S, N * S)); d = ImageDraw.Draw(o)
            d.ellipse([86 * S, 292 * S, 274 * S, 322 * S], fill=(226, 232, 242))
            for x0, x1, y0, y1, c in ((104, 256, 246, 306, (238, 130, 150)), (130, 230, 198, 250, (250, 214, 200))):
                d.ellipse([x0 * S, (y1 - 10) * S, x1 * S, (y1 + 10) * S], fill=mix(c, (60, 20, 40), .22)); d.rectangle([x0 * S, y0 * S, x1 * S, y1 * S], fill=mix(c, (60, 20, 40), .12)); d.rectangle([x0 * S, y0 * S, (x0 + (x1 - x0) * .3) * S, y1 * S], fill=c); d.ellipse([x0 * S, (y0 - 10) * S, x1 * S, (y0 + 10) * S], fill=(255, 248, 242))
                for i in range(9):
                    x = x0 + (x1 - x0) * (i + .5) / 9; w = (x1 - x0) / 18; h = 9 + (i * 7) % 11; d.rounded_rectangle([(x - w) * S, y0 * S, (x + w) * S, (y0 + h) * S], int(w * S), fill=(255, 248, 242))
            self.wicks = []
            for i in range(5):
                x = 146 + i * 17; y = 198 + (abs(i - 2) == 2) * -3; d.rounded_rectangle([(x - 2.6) * S, (y - 30) * S, (x + 2.6) * S, y * S], 6, fill=PARTY[i]); self.wicks.append((x, y - 33))
            self._cake = o.resize((N, N), Image.LANCZOS)
        im = self._cake.copy(); lay = Image.new("RGBA", (N * 2, N * 2), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        for i, (x, y) in enumerate(self.wicks):
            w = math.sin(t * 9 + i * 2) * 1.6; h = 13 + 2 * math.sin(t * 13 + i)
            for q, c in ((1, (255, 150, 60, 255)), (.55, (255, 240, 180, 255))):
                d.polygon([((x + p * q) * 2 + w * (1 if v > .5 else 0), (y + 3 - h * v * q) * 2) for p, v in ((-3, .22), (0, 0), (3, .22), (2.6, .5), (0, 1), (-2.6, .5))], fill=c)
        for x, y, v, ph, c, r in self.confetti:
            yy = (y + t * v) % 420 - 30; xx = x + math.sin(t * 1.6 + ph) * 12; w = r * math.cos(t * 4 + ph); a = ph + t * 1.4; ca, sa = math.cos(a), math.sin(a)
            d.polygon([((xx + p * ca - q * sa) * 2, (yy + p * sa + q * ca) * 2) for p, q in ((-w, -r * .6), (w, -r * .6), (w, r * .6), (-w, r * .6))], fill=c + (255,))
        lay = lay.reduce(2); im.paste(lay.convert("RGB"), (0, 0), lay.getchannel("A"))
        self.say(im, "Happy birthday", 72, 600, 32, 270); self.say(im, self.person, 110, 600, 27, 230, GOLD) if self.person else None
        return im

    def lines(self, what, n):
        """(big, small) text for the plain styles."""
        if what == "advent":
            k = 24 - n.day; return str(k), "day until Christmas" if k == 1 else "days until Christmas"
        if what == "eve":
            left = max(0, int((datetime(n.year + 1, 1, 1) - n).total_seconds()) + 1); return (str(left) if left <= 60 else "%d:%02d" % (left // 3600, left // 60 % 60)), "until %d" % (n.year + 1)
        return {"christmas": ("Merry", "Christmas"), "newyear": (str(n.year if n.month == 1 else n.year + 1), "Happy New Year"), "birthday": ("Hooray", "Happy birthday" + (", " + self.person if self.person else ""))}[what]

    def draw_poster(self, t):
        """Flat colour, huge type, a few falling shapes."""
        n = now(); what = self.what or occasion(n, self.birthday) or "advent"; back, ink, bits = {"advent": ((176, 42, 48), (255, 240, 220), [(255, 240, 220)]), "christmas": ((24, 92, 66), (255, 240, 220), [(255, 240, 220), (228, 78, 74)]), "eve": ((26, 28, 74), (255, 214, 120), [(255, 214, 120), (238, 130, 170)]), "newyear": ((26, 28, 74), (255, 214, 120), PARTY), "birthday": ((255, 120, 88), (255, 246, 226), PARTY[1:])}[what]
        im = Image.new("RGB", (N, N), back); lay = Image.new("RGBA", (N * 2, N * 2), back + (0,)); d = ImageDraw.Draw(lay); big, small = self.lines(what, n)
        for i, (x, y, v, ph, c, r) in enumerate(self.confetti[:46]):
            yy = (y + t * v * .8) % 420 - 30; xx = x + math.sin(t * 1.2 + ph) * 14; c = bits[i % len(bits)]
            if what in ("advent", "christmas"):
                d.ellipse([(xx - r) * 2, (yy - r) * 2, (xx + r) * 2, (yy + r) * 2], fill=c + (150,))
            else:
                a = ph + t * 1.5; w = r * 1.5 * abs(math.cos(t * 3 + ph)) + .6; d.polygon([((xx + p * math.cos(a) - q * math.sin(a)) * 2, (yy + p * math.sin(a) + q * math.cos(a)) * 2) for p, q in ((-w, -r), (w, -r), (w, r), (-w, r))], fill=c + (230,))
        lay = lay.reduce(2); im.paste(lay.convert("RGB"), (0, 0), lay.getchannel("A")); q = ease(t / .6); d = ImageDraw.Draw(im); size = 200 if len(big) <= 2 else 118 if len(big) <= 4 else 92
        fit(d, big, 180, 164 + round(26 * (1 - q)), 600, size, 50, 310, mix(back, ink, q)); fit(d, small, 180, 262 if len(big) <= 2 else 240, 600, 26, 16, 270, mix(back, ink, ease((t - .3) / .5)))
        return im

    def draw_lights(self, t):
        """A string of coloured lights around the edge."""
        n = now(); what = self.what or occasion(n, self.birthday) or "advent"; big, small = self.lines(what, n)
        if not hasattr(self, "bulbs"):
            S = 3; im = disc((28, 32, 52), (10, 12, 22)).resize((N * S, N * S), Image.BICUBIC); d = ImageDraw.Draw(im); self.bulbs = []; k = 20
            wire = [(180 + (163 - 5 * math.cos(a * k)) * math.sin(a), 180 - (163 - 5 * math.cos(a * k)) * math.cos(a)) for a in (i * TAU / 400 for i in range(401))]; d.line([(x * S, y * S) for x, y in wire], fill=(48, 78, 62), width=2 * S, joint="curve")
            for i in range(k):
                a = (i + .5) * TAU / k; self.bulbs.append((180 + 155 * math.sin(a), 180 - 155 * math.cos(a), PARTY[i % 5])); x, y = 180 + 166 * math.sin(a), 180 - 166 * math.cos(a); d.ellipse([(x - 4) * S, (y - 4) * S, (x + 4) * S, (y + 4) * S], fill=(60, 66, 76))
            self.string = im.resize((N, N), Image.LANCZOS); g = np.mgrid[0:61, 0:61] - 30; r = np.hypot(*g); self.shine = Image.fromarray((np.exp(-(r / 13) ** 2) * 170 * np.clip((30 - r) / 8, 0, 1)).astype("uint8")); self.bulb = Image.fromarray((np.clip(8 - r, 0, 1) * 255).astype("uint8"))
        im = self.string.copy(); mode = int(t / 4.6) % 3
        for i, (x, y, c) in enumerate(self.bulbs):
            f = (.5 + .5 * math.sin(t * 2 + i * 2.4)) if mode == 0 else max(0, 1 - ((i / 20 - t * .45) % 1) * 2.2) if mode == 1 else float((i + int(t * 2.4)) % 2); f = .16 + .84 * f; at = (int(x) - 30, int(y) - 30); im.paste(c, at, self.shine.point(lambda v: int(v * f))); im.paste(mix(mix(c, (10, 12, 22), .62), mix(c, (255, 255, 255), .5), f), at, self.bulb)
        d = ImageDraw.Draw(im); q = ease(t / .7); fit(d, big, 180, 162 + round(14 * (1 - q)), 600, 116 if len(big) <= 2 else 74, 34, 236, mix((28, 32, 52), WHITE, q)); fit(d, small, 180, 226, 500, 21, 14, 230, mix((28, 32, 52), GOLD, q))
        return im
