"""A mechanical watch: meshing gears, a swinging balance and polished hands."""
import math, time
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from base import N, TAU, font, mix, now

C = 180
HALF = [int(v * .5) for v in range(256)]
BOX = (C - 141, C - 141, C + 141, C + 141)  # the open part in the middle
GOLD, STEEL, ROSE = (226, 178, 96), (176, 188, 198), (214, 142, 108)


def polar(r, a, cx=C, cy=C):
    return cx + r * math.sin(a), cy - r * math.cos(a)  # a clockwise from 12


def metal(size, col, bands=2, contrast=.42, phase=.6):
    """Brushed metal that catches the light in fixed directions."""
    y, x = np.mgrid[0:size, 0:size] - (size - 1) / 2
    a, r = np.arctan2(y, x), np.hypot(x, y)
    v = 1 - contrast + contrast * (np.cos(bands * (a - phase)) * .5 + .5) ** 1.6 * 1.6 + .035 * np.sin(r * 2.6)
    return Image.fromarray(np.clip(np.array(col) * v[..., None], 0, 255).astype("uint8"))


def gear_mask(r, n, spokes, size):
    S = 6; m = Image.new("L", (size * S, size * S)); d = ImageDraw.Draw(m); c = size * S / 2
    P = lambda rr, a: (c + rr * S * math.cos(a), c + rr * S * math.sin(a))
    pts, p = [], TAU / n
    for k in range(n):
        for q, rr in ((-.30, r - 2.3), (-.15, r + 2.1), (.15, r + 2.1), (.30, r - 2.3)):
            pts.append(P(rr, (k + q) * p))
    d.polygon(pts, fill=255)
    if spokes:
        ri, ro, w = max(5, r * .24), r - max(5.5, r * .17), max(1.6, r * .055)
        d.ellipse([c - ro * S, c - ro * S, c + ro * S, c + ro * S], fill=0)
        for k in range(spokes):
            a = k * TAU / spokes
            d.line([P(0, a), P(ro + 1, a)], fill=255, width=int(w * 2 * S))
        d.ellipse([c - ri * S, c - ri * S, c + ri * S, c + ri * S], fill=255)
    return m.resize((size, size), Image.LANCZOS)


class Gear:
    def __init__(self, x, y, r, n, col, spokes=5, dim=.8):
        self.x, self.y, self.r, self.n = x, y, r, n
        self.size = int(r * 2 + 12) // 2 * 2
        self.mask = gear_mask(r, n, spokes, self.size)
        self.face = metal(self.size, tuple(int(v * dim) for v in col))
        self.a = 0

    def draw(self, im):
        at = (int(self.x - self.size / 2), int(self.y - self.size / 2))
        deg = -math.degrees(self.a)
        m = self.mask.rotate(deg, Image.BILINEAR)
        im.paste((5, 8, 12), (at[0] + 2, at[1] + 4), m.point(HALF))
        im.paste(self.face, at, m)


class Watch:
    def __init__(self, cfg):
        self.seconds = max(5, float(cfg.get("seconds", 20)))
        # each wheel sits exactly where it meshes with the one before it
        chain = [(None, None, 40, 40, STEEL, 5), (0, -132, 58, 58, GOLD, 6), (0, -14, 30, 30, GOLD, 5), (2, 62, 24, 24, STEEL, 4), (3, 118, 18, 18, ROSE, 4)]
        self.gears, self.links = [], []
        for parent, ang, r, n, col, sp in chain:
            if parent is None:
                g = Gear(C, C, r, n, col, sp)
            else:
                p, a = self.gears[parent], math.radians(ang)
                g = Gear(p.x + (p.r + r) * math.cos(a), p.y + (p.r + r) * math.sin(a), r, n, col, sp)
                self.links.append((len(self.gears), parent, a))
            self.gears.append(g)
        self.bal = (152, 262, 37)
        self.art()
        self.hands_key = self.date_key = None
        yy, xx = np.mgrid[0:N, 0:N].astype("float32")
        self.xx, self.yy = xx - C + .5, yy - C + .5

    def prepare(self, seconds):
        pass

    def art(self):
        S = 4; W = N * S
        yy, xx = np.mgrid[0:W, 0:W] / S - C
        rad, ang = np.hypot(xx, yy), np.arctan2(yy, xx)
        # main plate with fine diagonal stripes
        u = (xx * .82 + yy * .57) / 15
        f = u - np.floor(u)
        v = .62 + .5 * f ** 1.5 + .03 * np.sin((xx * .57 - yy * .82) * 3)
        plate = np.array([30, 38, 49]) * v[..., None] * (1.12 - rad / 420)[..., None]
        # hour ring: dark, brushed in circles, light from two sides
        sun = .55 + .75 * (np.cos(2 * (ang + .95)) * .5 + .5) ** 2.2 + .04 * np.sin(rad * 5)
        ring = np.array([25, 31, 40]) * sun[..., None] * 1.25
        a = np.where((rad > 141)[..., None], ring, plate)
        edge = np.exp(-((rad - 141) / 1.1) ** 2) * (.5 + .5 * np.cos(ang + 2.3))
        a = a + edge[..., None] * np.array([190, 200, 210])
        a = a * (1 - .55 * np.exp(-((rad - 137) / 4) ** 2) * (rad < 141))[..., None]
        bez = np.exp(-((rad - 178.3) / 1.6) ** 2) * (.25 + .75 * (np.cos(2 * (ang + .95)) * .5 + .5))
        a = a + bez[..., None] * np.array([170, 178, 186])
        im = Image.fromarray(np.clip(a, 0, 255).astype("uint8")); d = ImageDraw.Draw(im)
        P = lambda r, t: tuple(q * S for q in polar(r, t))
        for k in range(240):
            if k % 4 == 0 and k % 20:
                d.line([P(167, k * TAU / 240), P(174, k * TAU / 240)], fill=(206, 214, 220), width=5)
            elif k % 4:
                d.line([P(171, k * TAU / 240), P(174, k * TAU / 240)], fill=(110, 122, 134), width=3)
        def bar(t, off, r0, r1, w, light, dark, lume):
            s, c = math.sin(t), math.cos(t)
            Q = lambda r, q: ((C + r * s + q * c) * S, (C - r * c + q * s) * S)
            d.polygon([Q(r0 - 1, off - w - 1), Q(r1 + 1, off - w - 1), Q(r1 + 1, off + w + 2), Q(r0 - 1, off + w + 2)], fill=(8, 11, 15))
            d.polygon([Q(r0, off - w), Q(r1, off - w), Q(r1, off), Q(r0, off)], fill=light); d.polygon([Q(r0, off), Q(r1, off), Q(r1, off + w), Q(r0, off + w)], fill=dark)
            d.polygon([Q(r0 + 2, off - w * .42), Q(r1 - 2, off - w * .42), Q(r1 - 2, off + w * .42), Q(r0 + 2, off + w * .42)], fill=lume)
        for h in range(12):
            t = h * TAU / 12
            lit = .55 + .45 * math.cos(t - 5.5)
            light, dark = mix((150, 160, 170), (255, 255, 255), lit), mix((92, 102, 114), (176, 186, 196), lit)
            if h == 3:
                continue
            for off in ((-5.2, 5.2) if h == 0 else (0,)):
                bar(t, off, 145, 165, 3.6 if h % 3 else 4.2, light, dark, (214, 244, 232))
        self.plate = im.resize((N, N), Image.LANCZOS)
        # parts above the gears: the balance bridge, ruby bearings, screws
        o = Image.new("RGBA", (W, W), (0, 0, 0, 0)); d = ImageDraw.Draw(o)
        bx, by, br = self.bal
        def jewel(x, y, r):
            for rr, c in ((r + 3.2, (70, 50, 24)), (r + 2.6, (236, 194, 112)), (r + .8, (96, 66, 30)), (r, (150, 12, 44)), (r * .62, (232, 52, 92))):
                d.ellipse([(x - rr) * S, (y - rr) * S, (x + rr) * S, (y + rr) * S], fill=c + (255,))
            d.ellipse([(x - r * .55) * S, (y - r * .6) * S, (x - r * .05) * S, (y - r * .1) * S], fill=(255, 190, 206, 255))
        def screw(x, y, r, t):
            for rr, c in ((r + .9, (14, 18, 24)), (r, (62, 104, 190)), (r * .72, (92, 142, 228))):
                d.ellipse([(x - rr) * S, (y - rr) * S, (x + rr) * S, (y + rr) * S], fill=c + (255,))
            d.line([((x - r * .8 * math.cos(t)) * S, (y - r * .8 * math.sin(t)) * S), ((x + r * .8 * math.cos(t)) * S, (y + r * .8 * math.sin(t)) * S)], fill=(16, 28, 58, 255), width=int(1.3 * S))
        ex, ey = 84, 238
        for w, c in ((17, (20, 25, 32)), (15, (150, 162, 174)), (12.6, (104, 116, 130))):
            d.line([(ex * S, ey * S), (bx * S, by * S)], fill=c + (255,), width=int(w * S))
            for x, y in ((ex, ey), (bx, by)):
                d.ellipse([(x - w / 2) * S, (y - w / 2) * S, (x + w / 2) * S, (y + w / 2) * S], fill=c + (255,))
        jewel(bx, by, 4); screw(ex + 1, ey, 4.2, .7)
        for g in self.gears[1:]:
            jewel(g.x, g.y, max(2.6, min(4.6, g.r * .13)))
        screw(222, 254, 4, 2.1); screw(206, 82, 4, .3); screw(276, 122, 3.6, 1.2)
        o = o.resize((N, N), Image.LANCZOS)
        keep = Image.new("L", (W, W)); ImageDraw.Draw(keep).ellipse([(C - 140) * S, (C - 140) * S, (C + 140) * S, (C + 140) * S], fill=255)
        self.inner = keep.resize((N, N), Image.LANCZOS).crop(BOX)
        a = o.getchannel("A"); sh = ImageChops.offset(a.filter(ImageFilter.GaussianBlur(2.5)).point(HALF), 2, 4)
        both = Image.new("RGBA", (N, N), (4, 6, 9, 0)); both.putalpha(sh); both.alpha_composite(o)
        self.parts = []  # small pieces, so little has to be copied for each picture
        for x0, y0, x1, y1 in [(int(g.x) - 13, int(g.y) - 13, int(g.x) + 16, int(g.y) + 18) for g in self.gears[1:]] + [(62, 216, 178, 290), (210, 242, 236, 270), (194, 70, 220, 98), (264, 110, 290, 138)]:
            q = both.crop((x0, y0, x1, y1)); self.parts.append((q.convert("RGB"), (x0, y0), q.getchannel("A")))
        # balance wheel and its hairspring
        z = br * 2 + 14; m = Image.new("L", (z * 6, z * 6)); d = ImageDraw.Draw(m); c = z * 3
        d.ellipse([c - br * 6, c - br * 6, c + br * 6, c + br * 6], fill=255); d.ellipse([c - (br - 5) * 6, c - (br - 5) * 6, c + (br - 5) * 6, c + (br - 5) * 6], fill=0)
        for k in range(3):
            t = k * TAU / 3; d.line([(c, c), (c + (br - 3) * 6 * math.cos(t), c + (br - 3) * 6 * math.sin(t))], fill=255, width=20)
            for q in (.35, .7):
                t2 = t + q * TAU / 3 ; x, y = c + (br + 1) * 6 * math.cos(t2), c + (br + 1) * 6 * math.sin(t2); d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=255)
        self.bmask = m.resize((z, z), Image.LANCZOS); self.bface = metal(z, (240, 190, 104), contrast=.5)

    def spring(self, d, x, y, breathe):
        pts = []
        for i in range(120):
            f = i / 119; r = (4 + 19 * f) * (1 + breathe * .07 * math.sin(f * 3.1)); a = f * TAU * 5 + breathe * (1 - f) * 1.1
            pts.append((x + r * math.cos(a), y + r * math.sin(a)))
        d.line(pts, fill=(120, 158, 214), width=1)

    def hands(self, n):
        key = (n.hour, n.minute, n.second // 4)
        if key == self.hands_key:
            return
        self.hands_key = key
        S = 3; o = Image.new("RGBA", (N * S, N * S), (0, 0, 0, 0)); d = ImageDraw.Draw(o)
        def hand(t, length, w, back):
            s, c = math.sin(t), math.cos(t)
            Q = lambda r, q: ((C + r * s + q * c) * S, (C - r * c + q * s) * S)
            lit = math.cos(t + .9)
            a, b = mix((188, 198, 208), (255, 255, 255), lit * .5 + .5), mix((255, 255, 255), (120, 132, 146), lit * .5 + .5)
            L = [Q(-back, 0), Q(-back, -w * .5), Q(8, -w * .55), Q(length * .22, -w), Q(length - 5, -w * .52), Q(length, 0)]
            R = [Q(-back, 0), Q(-back, w * .5), Q(8, w * .55), Q(length * .22, w), Q(length - 5, w * .52), Q(length, 0)]
            d.polygon(L, fill=a + (255,)); d.polygon(R, fill=b + (255,))
            d.polygon([Q(length * .26, -w * .42), Q(length - 13, -w * .2), Q(length - 13, w * .2), Q(length * .26, w * .42)], fill=(24, 30, 38, 255))
            d.polygon([Q(length * .3, -w * .28), Q(length - 15, -w * .13), Q(length - 15, w * .13), Q(length * .3, w * .28)], fill=(206, 250, 232, 255))
        m = n.minute + n.second / 60
        hand((n.hour % 12 + m / 60) * TAU / 12, 90, 7.6, 16); hand(m * TAU / 60, 139, 6.2, 18)
        o = o.reduce(S)
        a = o.getchannel("A")
        both = Image.new("RGBA", (N, N), (3, 5, 8, 0)); both.putalpha(ImageChops.offset(a.filter(ImageFilter.GaussianBlur(3)).point(lambda v: int(v * .62)), 4, 7)); both.alpha_composite(o)
        box = both.getbbox(); q = both.crop(box)
        self.hand = q.convert("RGB"), box[:2], q.getchannel("A")

    def date(self, n):
        if self.date_key != n.date():
            self.date_key = n.date()
            S = 4; o = Image.new("RGB", (34 * S, 24 * S), (150, 160, 170)); d = ImageDraw.Draw(o)
            d.rounded_rectangle([5, 5, 34 * S - 6, 24 * S - 6], 9, fill=(240, 243, 244)); d.text((17 * S, 12 * S), str(n.day), font=font(600, 17 * S), fill=(18, 22, 28), anchor="mm")
            self.dimg = o.resize((34, 24), Image.LANCZOS)
            self.plate.paste(self.dimg, (C + 131, C - 12))

    def sweep(self, im, t):
        """The thin second hand, drawn straight from its distance to each pixel."""
        s, c = math.sin(t), math.cos(t)
        def cover(dx, dy):
            xs, ys = sorted((C + dx - 38 * s, C + dx + 163 * s)), sorted((C + dy + 38 * c, C + dy - 163 * c))
            x0, x1, y0, y1 = max(0, int(xs[0]) - 8), min(N, int(xs[1]) + 9), max(0, int(ys[0]) - 8), min(N, int(ys[1]) + 9)
            x, y = self.xx[y0:y1, x0:x1] - dx, self.yy[y0:y1, x0:x1] - dy
            along, off = x * s - y * c, np.abs(x * c + y * s)
            w = np.where(along < -13, 3.4, np.where(along < 0, 1.65, 1.65 - along * .0034))
            m = np.minimum(np.minimum(w - off, 162.5 - along), along + 38)
            m = np.maximum(m, 6.6 - np.sqrt(x * x + y * y))
            return (np.minimum(1, np.maximum(0, m)) * 255).astype("uint8"), (x0, y0)
        m, at = cover(4, 8); im.paste((3, 5, 8), at, Image.fromarray((m * .41).astype("uint8")))
        m, at = cover(0, 0); im.paste((255, 104, 52), at, Image.fromarray(m))

    def frame(self, t):
        n = now(); s = n.second + n.microsecond / 1e6
        self.date(n); self.hands(n)
        im = self.plate.copy()
        lay = im.copy()
        g = self.gears
        g[0].a = (n.minute * 60 + s) * math.radians(9)
        for i, p, th in self.links:  # keep every tooth in its gap
            f = (th - g[p].a) / (TAU / g[p].n)
            g[i].a = th + math.pi - (.5 - f) * TAU / g[i].n
        for k in (1, 2, 3, 4, 0):
            g[k].draw(lay)
        bx, by, br = self.bal; z = self.bmask.width; w = math.sin(s * TAU * 1.5)
        at = (bx - z // 2, by - z // 2); a = math.degrees(w * 2.3)
        m = self.bmask.rotate(a, Image.BILINEAR)
        lay.paste((4, 6, 9), (at[0] + 3, at[1] + 5), m.point(HALF)); self.spring(ImageDraw.Draw(lay), bx, by, w)
        lay.paste(self.bface, at, m)
        for q in self.parts:
            lay.paste(*q)
        im.paste(lay.crop(BOX), BOX[:2], self.inner)
        im.paste(*self.hand)
        self.sweep(im, s * TAU / 60)
        d = ImageDraw.Draw(im); d.ellipse([C - 2, C - 2, C + 2, C + 2], fill=(60, 20, 8))
        return im
