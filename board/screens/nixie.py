"""Digital clock: four nixie tubes inside a ring of 60 neon pins that count the seconds."""
import math, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from base import N, TAU, ease, font, mix, now

S = 4                                    # drawing scale for smooth edges
TOP, BOT, HALF = 84, 252, 31             # glass tubes: top, bottom, half width
TUBES = (72, 138, 222, 288)
DW, DH, DY = 35, 92, 118                 # numeral size and top edge
PAD = 26                                 # room for the glow around a tube
ORANGE = np.array([255, 92, 18], "float32")


def arc(cx, cy, rx, ry, a, b, n=60):
    return [(cx + rx * math.cos(math.radians(a + (b - a) * i / n)), cy + ry * math.sin(math.radians(a + (b - a) * i / n))) for i in range(n + 1)]


def bend(p, q, r, n=30):
    return [tuple((1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * c for a, b, c in zip(p, q, r)) for t in (i / n for i in range(n + 1))]


SIX = [bend((.74, 0), (.1, .7), (.02, 1.38)), arc(.5, 1.38, .48, .62, 180, 540)]
WIRES = [  # each numeral is one bent wire in a box 1 wide and 2 high
    [arc(.5, 1, .5, 1, 0, 360)], [[(.5, 0), (.5, 2)]],
    [arc(.5, .52, .47, .52, 180, 398) + [(.02, 2), (.98, 2)]],
    [[(.06, 0), (.92, 0), (.44, .8)] + arc(.44, 1.39, .54, .61, -90, 158)],
    [[(.76, 2), (.76, 0), (0, 1.38), (1, 1.38)]],
    [[(.9, 0), (.17, 0), (.08, .92)] + arc(.45, 1.37, .53, .63, -134, 152)],
    SIX, [[(.02, 0), (.98, 0), (.36, 2)]], [arc(.5, .49, .41, .49, 0, 360), arc(.5, 1.49, .5, .51, 0, 360)],
    [[(1 - x, 2 - y) for x, y in part] for part in SIX]]


class Nixie:
    def __init__(self, cfg):
        self.seconds = max(5, float(cfg.get("seconds", 25)))
        self.day = self.sec = None
        self.shown, self.changed = [None] * 4, [-9.0] * 4
        self.art()

    def prepare(self, seconds):
        pass

    def wire(self, digit, w, size, ox, oy, blur=0):
        m = Image.new("L", (size[0] * S, size[1] * S)); d = ImageDraw.Draw(m)
        for part in WIRES[digit]:
            pts = [((ox + x * DW) * S, (oy + y * DH / 2) * S) for x, y in part]
            d.line(pts, fill=255, width=round(w * S), joint="curve")
            for x, y in (pts[0], pts[-1]):
                d.ellipse([x - w * S / 2, y - w * S / 2, x + w * S / 2, y + w * S / 2], fill=255)
        m = m.resize(size, Image.LANCZOS)
        return np.asarray(m.filter(ImageFilter.GaussianBlur(blur)) if blur else m).astype("float32") / 255

    def art(self):
        W = N * S; yy, xx = (np.mgrid[0:W, 0:W].astype("float32") + .5) / S - 180
        rad, ang = np.hypot(xx, yy), np.arctan2(yy, xx)
        # case: dark metal turned on a lathe, with a brass ring
        turn = .75 + .5 * (np.cos(2 * (ang + .9)) * .5 + .5) ** 2 + .05 * np.sin(rad * 4.2)
        a = np.array([19, 19, 23]) * turn[..., None]
        a = a * (1 - .5 * np.exp(-((rad - 150) / 5) ** 2))[..., None]
        edge = np.exp(-((rad - 153.4) / 1.3) ** 2) * (.25 + .75 * (np.cos(2 * (ang + 1.1)) * .5 + .5) ** 1.5)
        a = a + edge[..., None] * np.array([206, 150, 84])
        im = Image.fromarray(np.clip(a, 0, 255).astype("uint8")); d = ImageDraw.Draw(im)
        self.pins = [(180 + 166 * math.sin(k * TAU / 60), 180 - 166 * math.cos(k * TAU / 60)) for k in range(60)]
        for k, (x, y) in enumerate(self.pins):
            r = 3.7 if k % 5 == 0 else 2.6
            for q, c in ((r + 1.3, (5, 5, 7)), (r, (78, 62, 52)), (r * .55, (122, 98, 80))):
                d.ellipse([(x - q) * S, (y - q) * S, (x + q) * S, (y + q) * S], fill=c)
        for x in TUBES:  # brass sockets
            for i in range(22 * S):
                f = i / (22 * S); d.line([((x - HALF - 1 + f * 3) * S, (BOT - 9) * S + i), ((x + HALF + 1 - f * 3) * S, (BOT - 9) * S + i)], fill=mix((92, 64, 36), (34, 24, 16), f))
            sh = [math.exp(-((q + .35) / .16) ** 2) for q in np.linspace(-1, 1, HALF * 2 * S)]
            for i, v in enumerate(sh):
                X = (x - HALF) * S + i; d.line([(X, (BOT - 8) * S), (X, (BOT + 11) * S)], fill=mix((78, 55, 32), (232, 184, 118), v))
            d.rectangle([(x - HALF - 2) * S, (BOT - 10) * S, (x + HALF + 2) * S, (BOT - 7) * S], fill=(150, 108, 62))
        im = im.resize((N, N), Image.LANCZOS)
        base = np.asarray(im).astype("float32")
        # glass
        shape = Image.new("L", (W, W)); d = ImageDraw.Draw(shape)
        for x in TUBES:
            d.rounded_rectangle([(x - HALF) * S, TOP * S, (x + HALF) * S, (BOT + 14) * S], 27 * S, fill=255); d.rectangle([(x - HALF) * S, (BOT - 8) * S, (x + HALF + 1) * S, (BOT + 20) * S], fill=0)
        glass = np.asarray(shape.resize((N, N), Image.LANCZOS)).astype("float32")[..., None] / 255
        yy, xx = np.mgrid[0:N, 0:N].astype("float32")
        inner = base * .32 + np.array([5, 6, 9])
        u = np.min([np.abs(xx - x) for x in TUBES], 0) / HALF
        side = np.stack([(xx - x) / HALF for x in TUBES]); near = np.argmin(np.abs(side), 0); v = np.take_along_axis(side, near[None], 0)[0]
        fall = np.clip((yy - TOP) / 34, 0, 1) * np.clip((BOT - 4 - yy) / 24, 0, 1)
        rim = np.exp(-((u - .95) / .06) ** 2) * 62 + np.exp(-((v + .7) / .07) ** 2) * 74 * fall + np.exp(-((v - .8) / .05) ** 2) * 30 * fall
        dome = np.exp(-(((yy - TOP - 9) / 4) ** 2 + ((v + .22) / .3) ** 2)) * 95
        inner = inner + ((rim + dome)[..., None] * np.array([.86, .94, 1.0]))
        base = base * (1 - glass) + inner * glass
        # unlit wires behind, the fine honeycomb grid in front
        dark = np.zeros((N, N), "float32")
        for x in TUBES:
            for g, o in ((8, 1.2), (3, -.8), (4, .4)):
                dark = np.maximum(dark, self.wire(g, 1.1, (N, N), x - DW / 2 + o, DY + o) * .55)
            for q in (-1, 1):
                X = int(x + q * 23); dark[DY - 10:BOT - 9, X:X + 1] = .8
            dark[DY - 11:DY - 9, x - 23:x + 24] = .8
        base = base * (1 - dark[..., None] * .45) + np.array([74, 66, 62]) * dark[..., None] * .45
        hx, hy = xx / 5.2, yy / 3.0
        grid = np.maximum(np.exp(-((((hx + (np.floor(hy / 2) % 2) * .5) % 1) - .5) / .085) ** 2) * ((hy % 2) > .6), np.exp(-(((hy % 2) - .3) / .22) ** 2))
        grid *= (np.abs(v) < .76) * (yy > DY - 9) * (yy < BOT - 9)
        base = base + grid[..., None] * np.array([13, 13, 15])
        self.plate = np.clip(base, 0, 255)
        # light of each numeral, with its glow and its reflection in the socket
        w, h = HALF * 2 + PAD * 2, BOT - TOP + 44
        self.y0 = TOP - 12; self.light = []
        gy = slice(self.y0, self.y0 + h); gx = slice(TUBES[0] - HALF - PAD, TUBES[0] - HALF - PAD + w)
        mesh = 1 - .34 * grid[gy, gx]
        for k in range(10):
            ox, oy = PAD + HALF - DW / 2, DY - self.y0
            core, line = self.wire(k, 1.5, (w, h), ox, oy, .4), self.wire(k, 3.4, (w, h), ox, oy, .5)
            g1, g2, g3 = (self.wire(k, 4, (w, h), ox, oy, b) for b in (3, 8, 17))
            warm = (line * 1.0)[..., None] * np.array([255, 116, 30]) + core[..., None] * np.array([60, 128, 96])
            glow = (g1 * 1.15 + g2 * 1.1)[..., None] * ORANGE * .8 + g3[..., None] * ORANGE * 1.15
            spill = np.zeros((h, w), "float32"); yb = BOT - 2 - self.y0
            spill[yb:yb + 14, PAD + 6:w - PAD - 6] = .34 if k else .4
            spill = np.asarray(Image.fromarray((spill * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(5))).astype("float32") / 255
            self.light.append(((warm * mesh[..., None] + glow + spill[..., None] * ORANGE)).astype("float32"))
        # one neon pin, and the two bulbs of the colon
        def bulb(size, r, col, core):
            y, x = np.mgrid[0:size, 0:size] - (size - 1) / 2; q = np.hypot(x, y)
            edge = np.clip((size / 2 - q) / (size * .22), 0, 1)[..., None]  # fades out before the border
            return edge * (np.clip(r + .5 - q, 0, 1)[..., None] * core + (np.exp(-(q / (r * 1.6)) ** 2) * .8 + np.exp(-(q / (r * 3.2)) ** 2) * .35)[..., None] * col).astype("float32")
        self.pin = bulb(27, 2.6, ORANGE, np.array([60, 110, 70])); self.big = bulb(37, 3.7, ORANGE, np.array([60, 120, 80]))
        self.run = bulb(33, 3.2, np.array([120, 84, 255]), np.array([130, 120, 60]))
        self.colon = bulb(41, 4, ORANGE, np.array([60, 130, 90]))
        im = Image.fromarray(self.plate.astype("uint8")); d = ImageDraw.Draw(im)
        for y in (150, 196):
            d.ellipse([174, y - 6, 186, y + 6], fill=(34, 26, 24), outline=(118, 86, 54))
        self.plate = np.asarray(im).astype("float32")

    def add(self, a, m, x, y, f):
        h, w = m.shape[:2]; x, y = int(round(x - w / 2)), int(round(y - h / 2))
        x0, y0, x1, y1 = max(0, x), max(0, y), min(N, x + w), min(N, y + h)
        a[y0:y1, x0:x1] += m[y0 - y:y1 - y, x0 - x:x1 - x] * f

    def frame(self, t):
        n = now(); s = n.second + n.microsecond / 1e6
        if self.day != n.date():
            self.day = n.date(); self.sec = None
            glow = Image.new("L", (N * S, 40 * S)); d = ImageDraw.Draw(glow)
            d.text((180 * S, 10 * S), n.strftime("%A"), font=font(600, 17 * S), fill=255, anchor="mm"); d.text((180 * S, 30 * S), n.strftime("%d %B").lstrip("0"), font=font(400, 14 * S), fill=200, anchor="mm")
            small, glow = glow.resize((N, 40), Image.LANCZOS), Image.new("L", (N, N)); glow.paste(small, (0, 283))
            g = np.asarray(glow).astype("float32") / 255; b = np.asarray(glow.filter(ImageFilter.GaussianBlur(4))).astype("float32") / 255
            self.words = self.plate + (g[..., None] * np.array([240, 150, 82]) + b[..., None] * ORANGE * .5)
        if self.sec != n.second or t < 1.6:
            self.sec = n.second
            a = self.words.copy()
            for k in range(60):  # one pin per second that has passed
                if k <= n.second and ease((t - k * .018) / .15) > 0:
                    x, y = self.pins[k]; self.add(a, self.big if k % 5 == 0 else self.pin, x, y, (.95 if k == n.second else .62) * ease((t - k * .018) / .15))
            self.back = a.astype("float32")
        a = self.back.copy()
        q = ease((t - .5) / .6)
        for k in range(6):  # a violet spark laps the ring once a second
            r = (s - k * .017) * TAU; self.add(a, self.run, 180 + 166 * math.sin(r), 180 - 166 * math.cos(r), q * (1 - k / 6) ** 1.6 * .85)
        blink = .28 + .72 * math.exp(-(s % 1) * 2.2)
        for y in (150, 196):
            self.add(a, self.colon, 180.5, y + .5, blink * ease((t - .6) / .4))
        text = "%02d%02d" % (n.hour, n.minute)
        for i, (x, c) in enumerate(zip(TUBES, text)):
            c = int(c)
            if t < .1:
                self.shown[i], self.changed[i] = c, -9
            if self.shown[i] != c:
                self.shown[i], self.changed[i] = c, t
            settle = .55 + i * .28; mix_ = [(c, 1.0)]
            roll = t < settle or t - self.changed[i] < .55
            if roll:  # run through the numerals before settling
                p = (t if t < settle else t - self.changed[i]) * 17 + i * 3; j, f = int(p), p % 1
                mix_ = [((j * 7 + i) % 10, 1 - f * .8), (((j + 1) * 7 + i) % 10, f * .9)]
            else:
                e = min(t - settle, t - self.changed[i] - .55 if self.changed[i] > 0 else 9)
                flick = 1 + .5 * math.exp(-e * 7) + .022 * math.sin(t * 31 + i * 2) + .018 * math.sin(t * 13.7 + i)
                mix_ = [(c, flick)]
            x0 = x - HALF - PAD
            for k, f in mix_:
                m = self.light[k]; a[self.y0:self.y0 + m.shape[0], x0:x0 + m.shape[1]] += m * f
        return Image.fromarray(np.minimum(a, 255).astype("uint8"))
