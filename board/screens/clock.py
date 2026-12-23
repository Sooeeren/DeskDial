"""Digital clock. The outer ring is the whole day: night, dawn, daylight and dusk, with the sun where it is now."""
import math
from datetime import datetime, timedelta, timezone
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from base import N, TAU, WHITE, ZONE, Styled, arc, disc, ease, font, mix, now

BG, CORAL = (11, 16, 22), (255, 134, 92)
SKY = [(-90, (24, 33, 58)), (-14, (28, 39, 70)), (-7, (72, 68, 128)), (-1.5, (232, 116, 98)), (3, (255, 190, 116)), (11, (134, 196, 238)), (90, (104, 180, 238))]


def elevation(when, lat, lon):
    """Height of the sun in degrees at a local time."""
    u = when.replace(tzinfo=ZONE).astimezone(timezone.utc)
    d = (u - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400
    g, q = math.radians(357.529 + .98560028 * d), 280.459 + .98564736 * d
    L, e = math.radians(q + 1.915 * math.sin(g) + .02 * math.sin(2 * g)), math.radians(23.439)
    ra, dec = math.atan2(math.cos(e) * math.sin(L), math.cos(L)), math.asin(math.sin(e) * math.sin(L))
    h = math.radians(((18.697374558 + 24.06570982441908 * d) * 15 + lon) % 360) - ra
    la = math.radians(lat)
    return math.degrees(math.asin(math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(h)))


def tint(e):
    for (a, ca), (b, cb) in zip(SKY, SKY[1:]):
        if e <= b:
            return mix(ca, cb, (e - a) / (b - a))
    return SKY[-1][1]


class Clock(Styled):
    STYLES = (('day', 'Day ring'), ('stack', 'Big digits'), ('watch', 'Mechanical watch'), ('nixie', 'Nixie tubes'))
    def __init__(self, cfg):
        self.seconds = max(5, float(cfg.get("seconds", 20)))
        self.lat, self.lon = float(cfg.get("lat", 48.208)), float(cfg.get("lon", 16.372))
        yy, xx = np.mgrid[0:N, 0:N].astype("float32") - 179.5
        self.rad, self.turn = np.hypot(xx, yy), np.arctan2(xx, -yy) / TAU % 1
        S = 4; y, x = (np.mgrid[0:N * S, 0:N * S].astype("float32") + .5) / S - 180
        r, t = np.hypot(x, y), np.arctan2(x, -y) / TAU % 1
        k = (t * 60 + .5) % 60; off = (k - np.floor(k) - .5) / 60 * TAU * r
        big = np.floor(k).astype(int) % 5 == 0
        m = np.clip((np.where(big, 1.9, 1.25) - np.abs(off)) * S + .5, 0, 1) * np.clip((r - 137) * S, 0, 1) * np.clip((149 - r) * S, 0, 1)
        self.ticks = m.reshape(N, S, N, S).mean((1, 3))[..., None].astype("float32")
        self.tick = (np.floor((self.turn * 60 + .5) % 60)).astype("int32")
        self.date = None; self.text = [None] * 4; self.prev = [None] * 4; self.at = [-9.0] * 4
        self.glyph = {}
        self.dim = {}

    def prepare(self, seconds):
        pass

    def digit(self, c, size=88, w=500):
        k = (c, size, w)
        if k not in self.glyph:
            im = Image.new("L", (64 * 4, 110 * 4)); ImageDraw.Draw(im).text((32 * 4, 86 * 4), c, font=font(w, size * 4), fill=255, anchor="ms")
            self.glyph[k] = im.resize((64, 110), Image.LANCZOS)
        return self.glyph[k]

    def day(self, n):
        S = 3; W = N * S
        t0 = datetime(n.year, n.month, n.day); e = [elevation(t0 + timedelta(minutes=4 * i), self.lat, self.lon) for i in range(361)]
        cols = np.array([tint(v) for v in e], "float32")
        a = np.zeros((N, N, 3), "float32") + np.array(BG)
        a += np.array([9, 13, 18]) * np.clip(1 - self.rad / 150, 0, 1)[..., None]
        pos = (self.turn + .5) % 1 * 360; i = np.floor(pos).astype(int); f = (pos - i)[..., None]
        ring = cols[i] * (1 - f) + cols[np.minimum(i + 1, 360)] * f
        cover = np.clip(np.minimum(self.rad - 159, 173 - self.rad) + .5, 0, 1)[..., None]
        a = a * (1 - cover) + ring * cover
        cross = lambda k: t0 + timedelta(minutes=4 * (k + (-.83 - e[k]) / (e[k + 1] - e[k])))
        up = [cross(k) for k in range(360) if e[k] < -.83 <= e[k + 1]]; down = [cross(k) for k in range(360) if e[k] >= -.83 > e[k + 1]]
        im = Image.fromarray(np.clip(a, 0, 255).astype("uint8"))
        lay = Image.new("L", (N * 4, N * 4)); d = ImageDraw.Draw(lay)
        d.text((720, 94 * 4), n.strftime("%A"), font=font(500, 21 * 4), fill=255, anchor="mm"); d.text((720, 250 * 4), n.strftime("%d %B").lstrip("0"), font=font(400, 19 * 4), fill=205, anchor="mm")
        if up and down:
            nxt = ("sunrise", up[0]) if n < up[0] else ("sunset", down[0]) if n < down[0] else None
            if nxt:
                d.text((720, 276 * 4), "%s %s" % (nxt[0], nxt[1].strftime("%H:%M")), font=font(400, 15 * 4), fill=125, anchor="mm")
        lay = lay.resize((N, N), Image.LANCZOS); im.paste(WHITE, (0, 0), lay)
        self.base = np.asarray(im).astype("float32") + self.ticks * 34
        self.next_key = nxt[0] if up and down and nxt else ""

    def draw_day(self, t):
        n = now(); s = n.second + n.microsecond / 1e6
        key = (n.date(), n.hour * 60 + n.minute)
        if self.date != key:
            self.date = key; self.day(n)
        age = (s - np.arange(60)) % 60
        glow = np.where(age < 22, np.maximum(0, 1 - age / 22) ** 1.7, 0) * ease(t / .8)
        head = np.maximum(0, 1 - age / 1.6)
        lit = (glow[:, None] * np.array([210, 216, 220]) + head[:, None] * (np.array(CORAL) - np.array([210, 216, 220]))).astype("float32")
        a = self.base + self.ticks * lit[self.tick]
        im = Image.fromarray(np.minimum(a, 255).astype("uint8"))
        text = "%02d%02d" % (n.hour, n.minute)
        for i, (x, c) in enumerate(zip((92, 146, 214, 268), text)):
            if t < .1:
                self.text[i], self.prev[i], self.at[i] = c, None, -9
            if self.text[i] != c:
                self.prev[i], self.text[i], self.at[i] = self.text[i], c, t
            q = (t - self.at[i]) / .6; enter = ease((t - .1 - i * .07) / .45)
            def put(ch, dy, f):
                if f > 0:
                    g = self.digit(ch); im.paste(WHITE, (x - 32, int(round(114 + dy))), g if f >= 1 else g.point(lambda v: int(v * f)))
            if q < 1:
                e = ease(q); put(self.prev[i], -26 * e, 1 - e * 2.4); put(c, 26 * (1 - e), (e - .3) / .7)
            else:
                put(c, 24 * (1 - enter), enter)
        S = 4; col = Image.new("L", (16 * S, 64 * S)); d = ImageDraw.Draw(col); f = int(255 * (.35 + .65 * (.5 + .5 * math.cos(s * TAU))))
        for y in (17, 45):
            d.ellipse([(8 - 4.6) * S, (y - 4.6) * S, (8 + 4.6) * S, (y + 4.6) * S], fill=f)
        im.paste(CORAL, (172, 138), col.resize((16, 64), Image.LANCZOS))
        p = (n.hour * 60 + n.minute + s / 60) / 1440 * TAU + math.pi; x, y = 180 + 166 * math.sin(p), 180 - 166 * math.cos(p)
        m = Image.new("L", (44 * S, 44 * S)); d = ImageDraw.Draw(m); cx, cy = (x - int(x) + 22) * S, (y - int(y) + 22) * S
        halo = m.copy(); ImageDraw.Draw(halo).ellipse([cx - 13 * S, cy - 13 * S, cx + 13 * S, cy + 13 * S], fill=170)
        im.paste(BG, (int(x) - 22, int(y) - 22), halo.resize((44, 44), Image.BOX).filter(ImageFilter.GaussianBlur(1.2)))
        d.ellipse([cx - 9 * S, cy - 9 * S, cx + 9 * S, cy + 9 * S], fill=255); im.paste((255, 244, 214), (int(x) - 22, int(y) - 22), m.resize((44, 44), Image.LANCZOS))
        return im

    def night(self, level):
        """Only the time, dim and warm, for a dark room."""
        n = now(); f = max(.08, min(1, level / 100)); im = Image.new("RGB", (N, N))
        # drifts a little so nothing stays on the same pixels all night
        dx, dy = round(5 * math.sin(n.minute / 60 * TAU)), round(5 * math.cos(n.minute / 60 * TAU))
        col = tuple(int(v * f) for v in (255, 150, 92))
        for x, c in zip((92, 146, 214, 268), "%02d%02d" % (n.hour, n.minute)):
            im.paste(col, (x - 32 + dx, 122 + dy), self.digit(c, 88, 300))
        d = ImageDraw.Draw(im)
        for y in (163, 191):
            d.ellipse([177 + dx, y - 3 + dy, 183 + dx, y + 3 + dy], fill=tuple(v // 2 for v in col))
        return im

    def draw_stack(self, t):
        """Hours over minutes, as large as the display allows. The minutes take the colour of the sky."""
        n = now(); s = n.second + n.microsecond / 1e6
        if not hasattr(self, "sbg"):
            self.sbg, self.sdate, self.stext, self.sprev, self.sat = disc((20, 28, 36)), None, [None] * 4, [None] * 4, [-9.0] * 4
        minute = (n.date(), n.hour, n.minute)
        if self.sdate != minute:
            self.sdate = minute; self.sky = mix(tint(max(-4, elevation(n, self.lat, self.lon))), (255, 255, 255), .12)
            m = Image.new("L", (N * 4, 24 * 4)); ImageDraw.Draw(m).text((720, 48), n.strftime("%A, ") + n.strftime("%d %B").lstrip("0"), font=font(500, 15 * 4), fill=255, anchor="mm"); self.sday = m.resize((N, 24), Image.LANCZOS)
        im = self.sbg.copy()
        arc(im, 172, 5, 0, 360, (30, 39, 48)); arc(im, 172, 5, 0, max(1, s * 6), self.sky)
        for i, c in enumerate("%02d%02d" % (n.hour, n.minute)):
            if t < .1:
                self.stext[i], self.sprev[i], self.sat[i] = c, None, -9
            if self.stext[i] != c:
                self.sprev[i], self.stext[i], self.sat[i] = self.stext[i], c, t
            x, y, col = (131, 229)[i % 2], (99, 261)[i // 2], WHITE if i < 2 else self.sky; q = (t - self.sat[i]) / .5; enter = ease((t - .1 - i * .07) / .45)
            for ch, dy, f in (((self.sprev[i], -24 * ease(q), 1 - ease(q) * 2.2), (c, 24 * (1 - ease(q)), (ease(q) - .3) / .7)) if q < 1 else ((c, 26 * (1 - enter), enter),)):
                if f > 0:
                    k = ("s", ch)
                    if k not in self.glyph:
                        g = Image.new("L", (110 * 4, 140 * 4)); ImageDraw.Draw(g).text((220, 280), ch, font=font(600, 172 * 4), fill=255, anchor="mm"); self.glyph[k] = g.resize((110, 140), Image.LANCZOS)
                    g = self.glyph[k]; im.paste(col, (x - 55, int(y - 70 + dy)), g if f >= 1 else g.point(lambda v: int(v * f)))
        im.paste((170, 186, 196), (0, 168), self.sday)
        return im

    def draw_watch(self, t):
        if not hasattr(self, "_watch"):
            from watch import Watch
            self._watch = Watch({})
        return self._watch.frame(t)

    def draw_nixie(self, t):
        if not hasattr(self, "_nixie"):
            from nixie import Nixie
            self._nixie = Nixie({})
        return self._nixie.frame(t)
