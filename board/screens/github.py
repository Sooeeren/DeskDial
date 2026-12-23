"""A year of GitHub contributions as rings, one per weekday. Uses the public profile only."""
import html, json, re, time
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
import numpy as np
from PIL import Image, ImageChops, ImageDraw
from base import N, TAU, WHITE, Screen, clean, disc, ease, fit, font, get, mix, now, ZONE
import math

BG = (11, 15, 20)
LEVELS = [(27, 34, 42), (15, 78, 50), (22, 132, 72), (46, 194, 100), (148, 248, 166)]


class GitHub(Screen):
    STYLES = (('rings', 'Year rings'), ('towers', '3D towers'), ('months', 'Months'))
    every, keep = 600, 86400

    def setup(self):
        yy, xx = np.mgrid[0:N, 0:N].astype("float32") - 179.5
        self.turn = np.arctan2(xx, -yy) / TAU % 1  # 0 at the top, clockwise
        self.rad = np.hypot(xx, yy)
        self.key = None

    def fetch(self):
        user = re.sub(r"[^A-Za-z0-9-]", "", self.cfg["user"])
        page = get("https://github.com/users/%s/contributions" % user, {"X-Requested-With": "XMLHttpRequest"})
        days = {}
        for tag in re.findall(r"<td[^>]*ContributionCalendar-day[^>]*>", page):
            a, b, c = (re.search(k + r'="([^"]+)"', tag) for k in ("data-date", "data-level", " id"))
            if a and b:
                days[a[1]] = [int(b[1]), 0, c and c[1]]
        tips = dict(re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>\s*(No|[\d,]+) contribution', page))
        for v in days.values():
            n = tips.get(v[2], "0"); v[1] = 0 if n == "No" else int(n.replace(",", ""))
        if len(days) < 300:
            raise ValueError("contribution calendar not found")
        total = re.search(r"([\d,]+)\s+contributions?\s+in the last year", re.sub(r"\s+", " ", page))
        last = None
        try:
            ev = json.loads(get("https://api.github.com/users/%s/events/public?per_page=50" % user))
            ev = sorted((e for e in ev if e.get("type") in ("PushEvent", "ReleaseEvent")), key=lambda e: e["created_at"])
            if ev:
                when = datetime.fromisoformat(ev[-1]["created_at"].replace("Z", "+00:00")).astimezone(ZONE)
                last = (clean(ev[-1]["repo"]["name"].split("/")[-1], 24), when.replace(tzinfo=None), ev[-1]["type"] == "ReleaseEvent")
        except Exception as e:
            print("GitHub: no recent events,", e, flush=True)
        order = sorted(days)
        counts = [days[k][1] for k in order]
        run = 0
        for i, c in enumerate(reversed(counts)):
            if c:
                run += 1
            elif i:  # today may still be empty
                break
        best = max(range(len(counts)), key=lambda i: counts[i])
        return dict(days=[(date.fromisoformat(k), days[k][0], days[k][1]) for k in order], total=int(total[1].replace(",", "")) if total else sum(counts),
                    run=run, best=(date.fromisoformat(order[best]), counts[best]), last=last)

    def art(self):
        S = 4; W = N * S; im = Image.new("RGB", (W, W), BG); d = ImageDraw.Draw(im)
        days = self.data["days"]
        first = days[0][0] - timedelta(days=(days[0][0].weekday() + 1) % 7)
        weeks = (days[-1][0] - first).days // 7 + 1
        gap = .012
        self.span = lambda k: gap + (1 - 2 * gap) * k / weeks
        month = None
        for day, level, _ in days:
            k, row = divmod((day - first).days, 7)
            a0, a1 = self.span(k) * 360 - 90, self.span(k + 1) * 360 - 90
            r1 = 174 - row * 11.4; r0 = r1 - 9.8
            m, pad = (a0 + a1) / 2, (a1 - a0) / 2 - .62 * 174 / r1 * .75
            pts = [((180 + r * math.cos(math.radians(m + s * pad))) * S, (180 + r * math.sin(math.radians(m + s * pad))) * S) for r, s in ((r0, -1), (r1, -1), (r1, 1), (r0, 1))]
            d.polygon(pts, fill=LEVELS[min(4, level)])
            if day == days[-1][0]:
                self.today = [(x / S, y / S) for x, y in pts]
            if day.day == 1:
                a = math.radians(m); d.text(((180 + 84 * math.cos(a)) * S, (180 + 84 * math.sin(a)) * S), day.strftime("%b"), font=font(500, 11 * S), fill=(112, 126, 138), anchor="mm")
        self.full = np.asarray(im.resize((N, N), Image.LANCZOS)).astype("float32")
        off = np.where((self.rad > 93)[..., None], np.minimum(self.full, np.array(LEVELS[0], "float32")), self.full)
        self.empty = off.astype("float32")
        self.gain = (self.full - off).astype("float32")
        self.key = self.stamp

    def page(self, i):
        x = self.data; im = Image.new("L", (N, N)); d = ImageDraw.Draw(im)
        if i == 0:
            a, b = "{:,}".format(x["total"]), "contributions in a year"
        elif i == 1 and x["run"] > 1:
            a, b = "%d days" % x["run"], "current streak"
        elif i == 1:
            a, b = "%d" % x["best"][1], "best day, " + x["best"][0].strftime("%d %b").lstrip("0")
        else:
            name, when, rel = x["last"] or ("Quiet", now(), False)
            gone = (now() - when).total_seconds() / 3600
            ago = "just now" if gone < 1 else "%d h ago" % gone if gone < 24 else "yesterday" if gone < 48 else "%d days ago" % (gone / 24)
            a, b = name, (("released " if rel else "last push ") + ago) if x["last"] else "no recent pushes"
        fit(d, a, 180, 172, 600, 46, 20, 122, 255); fit(d, b, 180, 206, 400, 14, 11, 116, 175)
        return im

    def draw_rings(self, t):
        if self.key != self.stamp:
            self.art(); self.pages = [self.page(i) for i in range(3)]
        head = ease(t / 2.6) * 1.12
        f = np.clip((head - self.turn) / .1, 0, 1)
        shine = np.maximum(0, 1 - np.abs((self.turn - t * .14 + .5) % 1 - .5) / .055) * .55 * min(1, max(0, t - 2.4))
        front = np.maximum(0, 1 - np.abs(self.turn - head + .05) / .05) * (head < 1.1) * .8
        a = self.empty + self.gain * (f * (1 + shine + front))[..., None]
        im = Image.fromarray(np.clip(a, 0, 255).astype("uint8")); d = ImageDraw.Draw(im)
        if t > 2.5:
            p = .5 + .5 * math.sin(t * 4); d.polygon(self.today, outline=tuple(int(90 + 165 * p) for _ in range(3)))
        part = self.seconds / 3; i, q = min(2, int(t / part)), t % part
        for j, v, dy in ((i, ease((q - .15) / .35) if i else ease((t - .3) / .6), int(12 * (1 - ease((q - .1) / .4))) if i else 0), (i - 1, 1 - ease(q / .3), int(-12 * ease(q / .35)))):
            if j >= 0 and v > 0:
                im.paste(WHITE, (0, dy), self.pages[j].point(lambda x: int(x * v)))
        return im

    def sums(self):
        """Contributions per month, the last twelve, oldest first."""
        out = OrderedDict()
        for day, level, count in self.data["days"]:
            out[(day.year, day.month)] = out.get((day.year, day.month), 0) + count
        return list(out.items())[-12:]

    def draw_towers(self, t):
        """The last 18 weeks as a small city."""
        if getattr(self, "tkey", None) != self.stamp:
            self.tkey, self.tdone = self.stamp, None; days = self.data["days"][-(17 * 7 + (self.data["days"][-1][0].weekday() + 1) % 7 + 1):]; top = max(1, max(c for _, _, c in days)); self.cells = [(i // 7, i % 7, 5 + 74 * (c / top) ** .6 if c else 3, LEVELS[min(4, l)]) for i, (_, l, c) in enumerate(days)]; self.tbg = disc((22, 32, 34), cy=220)
        grow = ease(t / 1.9)
        if self.tdone is None or t < 2:
            S = 2; im = self.tbg.resize((N * S, N * S), Image.BICUBIC); d = ImageDraw.Draw(im); ux, uy, vx, vy = 11.6, 5.2, -12.6, 6.8; ox, oy = 118, 170; P = lambda a, b, h: ((ox + a * ux + b * vx) * S, (oy + a * uy + b * vy - h) * S)
            for a, b, h, c in sorted(self.cells, key=lambda q: q[0] + q[1]):
                h = 3 + (h - 3) * ease((t - .25 - a * .045) / .8) if t < 2 else h; g = .1; a0, a1, b0, b1 = a + g, a + 1 - g, b + g, b + 1 - g
                d.polygon([P(a0, b1, 0), P(a1, b1, 0), P(a1, b1, h), P(a0, b1, h)], fill=mix(c, (0, 0, 0), .42)); d.polygon([P(a1, b0, 0), P(a1, b1, 0), P(a1, b1, h), P(a1, b0, h)], fill=mix(c, (0, 0, 0), .24)); d.polygon([P(a0, b0, h), P(a1, b0, h), P(a1, b1, h), P(a0, b1, h)], fill=mix(c, (255, 255, 255), .12))
            im = im.reduce(S); d = ImageDraw.Draw(im); fit(d, "{:,}".format(self.data["total"]), 180, 56, 600, 44, 24, 200); fit(d, "contributions in a year", 180, 87, 400, 15, 12, 230, (150, 172, 162))
            run, best = self.data["run"], self.data["best"]; fit(d, "%d day streak" % run if run > 1 else "best day: %d" % best[1], 180, 330, 500, 16, 13, 170, (148, 248, 166))
            if t < 2:
                return im
            self.tdone = im
        return self.tdone.copy()

    def draw_months(self, t):
        """Twelve petals, one for each month."""
        if getattr(self, "mkey", None) != self.stamp:
            self.mkey = self.stamp; S = 3; full = disc((20, 30, 30)).resize((N * S, N * S), Image.BICUBIC); d = ImageDraw.Draw(full); rows = self.sums(); top = max(1, max(c for _, c in rows)); P = lambda r, a: ((180 + r * math.sin(a)) * S, (180 - r * math.cos(a)) * S)
            for i, ((y, m), c) in enumerate(rows):
                a = (i + .5) * TAU / 12; w = TAU / 24 - .035; r0, r1 = 66, 70 + 74 * (c / top) ** .62; col = mix((22, 96, 60), (148, 248, 166), (c / top) ** .6) if c else (30, 40, 44)
                arcs = lambda r: [P(r, a - w + 2 * w * k / 10) for k in range(11)]; d.polygon(arcs(r0) + arcs(r1)[::-1], fill=col); d.text(P(162, a), date(y, m, 1).strftime("%b"), font=font(500, 14 * S), fill=(150, 172, 162), anchor="mm")
                if c and r1 > 96:
                    d.text(P((r0 + r1) / 2, a), str(c), font=font(600, 13 * S), fill=(8, 30, 18) if (c / top) ** .6 > .45 else (214, 240, 222), anchor="mm")
            self.mfull = np.asarray(full.resize((N, N), Image.LANCZOS)); im = disc((20, 30, 30)); self.mempty = np.asarray(im); self.mtext = Image.new("L", (N, N)); d = ImageDraw.Draw(self.mtext); fit(d, "{:,}".format(self.data["total"]), 180, 174, 600, 38, 22, 108, 255); fit(d, "in a year", 180, 203, 400, 14, 12, 100, 175)
        if t < 2.2:
            reach = 60 + 125 * np.clip((t - .1 - (self.turn * 12 // 1) * .07) / .9, 0, 1) ** .7; im = Image.fromarray(np.where((self.rad < reach)[..., None], self.mfull, self.mempty))
        else:
            im = Image.fromarray(self.mfull)
        im.paste(WHITE, (0, 0), self.mtext)
        return im
