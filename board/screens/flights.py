"""Planes around one place on a relief map, drawn live.

Positions: adsb.lol, or adsb.fi if that fails. Routes: adsbdb.com. All free, no key.
Settings are in frames/06-planes.live. The lat and lon there are sent to the position service.
map.png shows the area in map.json; both can be replaced in board/my/. Rivers, roads and towns (c) OpenStreetMap contributors (ODbL),
terrain from Mapzen terrain tiles (EU-DEM, produced using Copernicus data, and SRTM).
With another place or radius the planes still work, on a plain background.
"""
import json, math, os, threading, time, unicodedata, urllib.error, urllib.parse, urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from base import ASSETS, Styled, arc, disc, fit, mine, mix, now as local_now

N, CX, CY, R, TOP = 360, 180, 128, 116, 252
WHITE, DEEP, CORAL = (244, 248, 249), (13, 22, 29), (255, 134, 92)
TYPES = {"A19N": "Airbus A319neo", "A20N": "Airbus A320neo", "A21N": "Airbus A321neo", "BCS1": "Airbus A220", "BCS3": "Airbus A220",
         "B77W": "Boeing 777", "B77L": "Boeing 777", "B772": "Boeing 777", "B788": "Boeing 787", "B789": "Boeing 787", "B78X": "Boeing 787",
         "B744": "Boeing 747", "B748": "Boeing 747", "B38M": "Boeing 737 MAX", "B39M": "Boeing 737 MAX",
         "A332": "Airbus A330", "A333": "Airbus A330", "A339": "Airbus A330neo", "A359": "Airbus A350", "A35K": "Airbus A350", "A388": "Airbus A380",
         "E190": "Embraer 190", "E195": "Embraer 195", "E290": "Embraer E190", "E295": "Embraer E195", "E170": "Embraer 170", "E75L": "Embraer 175",
         "DH8D": "Dash 8", "AT76": "ATR 72", "AT75": "ATR 72", "EC35": "EC135 helicopter", "C172": "Cessna 172"}
TYPES.update({"A3%d" % n: "Airbus A3%d" % n for n in (18, 19, 20, 21)})
TYPES.update({"B73%d" % n: "Boeing 737-%d00" % n for n in range(3, 10)})
JET = [(0, -16), (1, -15.2), (1.6, -13), (1.75, -10), (1.75, -4.6), (15.6, 5.2), (15.6, 7), (1.75, 2.6), (1.3, 10.4), (6, 14), (6, 15.4), (0, 13.8)]
PROP = [(0, -10), (1.6, -8.6), (1.8, -4.6), (13, -4), (13, -1.4), (1.8, -.4), (.9, 7.4), (4.6, 8.2), (4.6, 9.9), (0, 9.4)]
HELI = [(0, -8), (2.4, -6.4), (3, -2.5), (2.2, 1.6), (.8, 4), (.6, 11), (2.8, 11.4), (2.8, 12.6), (0, 12.6)]


def apart(a, b):
    """Kilometres between two (lat, lon) points."""
    la, lb = math.radians(a[0]), math.radians(b[0])
    h = math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 12742 * math.asin(min(1, math.sqrt(h)))


def city(s):
    """'Pendik, Istanbul' is better known as 'Istanbul'."""
    s = clean(s)
    end = s.split(",")[-1].strip()
    s = end if len(end) > 3 else s
    return s.split(" am ")[0].split(" an der ")[0]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "deskdial/1.0 (hobby desk display)"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read(4000000))


def clean(s, n=40):
    # the font only has western European letters
    s = "".join(c if c < "\u0100" else unicodedata.normalize("NFKD", c)[0] for c in str(s or "").replace("ł", "l").replace("Ł", "L"))
    return "".join(c for c in s if c.isprintable() and c < "\u0100")[:n].strip()


class Flights(Styled):
    STYLES = (('relief', 'Relief map'), ('sky', 'Looking up'), ('list', 'Flight list'))
    def __init__(self, cfg):
        self.lat, self.lon = float(cfg["lat"]), float(cfg["lon"])
        self.km = min(400, max(5, float(cfg.get("radius_km", 50))))
        self.seconds = max(5, float(cfg.get("seconds", 20)))
        self.planes, self.stamp, self.routes = [], None, {}
        self.pick, self.old, self.now_card, self.turned = None, None, None, -9
        self.until, self.wake = 0, threading.Event()
        self.cache = {}
        self.art()
        threading.Thread(target=self.loop, daemon=True).start()

    # ---- data, only fetched shortly before and while the screen is on
    def prepare(self, seconds):
        self.until = time.monotonic() + seconds
        self.wake.set()

    def loop(self):
        while True:
            if time.monotonic() > self.until:
                self.wake.clear()
                self.wake.wait()
            try:
                self.fetch()
            except Exception as e:
                print("flights:", type(e).__name__, e, flush=True)
            time.sleep(8)

    def fetch(self):
        nm = math.ceil(self.km * 1.4 / 1.852)
        try:
            raw = get("https://api.adsb.lol/v2/point/%.2f/%.2f/%d" % (self.lat, self.lon, nm))["ac"]
        except Exception:
            raw = get("https://opendata.adsb.fi/api/v2/lat/%.2f/lon/%.2f/dist/%d" % (self.lat, self.lon, nm))["aircraft"]
        now, out = time.monotonic(), []
        for a in raw or []:
            try:
                alt = a.get("alt_baro", a.get("alt_geom"))
                if alt == "ground" or alt is None or a.get("seen_pos", 0) > 30:
                    continue
                out.append(dict(id=a["hex"], call=clean(a.get("flight"), 10), reg=clean(a.get("r"), 10), type=clean(a.get("t"), 6), cat=clean(a.get("category"), 2),
                                alt=float(alt) * .3048, kmh=float(a.get("gs") or 0) * 1.852, track=float(a.get("track") or 0), at_ll=(float(a["lat"]), float(a["lon"])),
                                x=(float(a["lon"]) - self.lon) * 111.32 * math.cos(math.radians(self.lat)),
                                y=(self.lat - float(a["lat"])) * 110.57, at=now - float(a.get("seen_pos") or 0)))
            except (KeyError, TypeError, ValueError):
                pass
        self.planes, self.stamp = out, now
        for p in self.near(now)[:5]:
            c = p["call"]
            if len(c) > 3 and c not in self.routes:
                if len(self.routes) > 500:
                    self.routes.clear()
                try:
                    r = get("https://api.adsbdb.com/v0/callsign/" + urllib.parse.quote(c, safe=""))["response"]["flightroute"]
                    line = r.get("airline") or {}
                    air, num = clean(line.get("iata"), 3), clean(r.get("callsign_iata"), 10)
                    self.routes[c] = dict(a=city(r["origin"]["municipality"]), b=city(r["destination"]["municipality"]),
                                          ca=clean(r["origin"]["iata_code"], 4), cb=clean(r["destination"]["iata_code"], 4),
                                          num=num if air and num.startswith(air) else "", air=clean(line.get("name"), 24),
                                          ends=[(float(e["latitude"]), float(e["longitude"])) for e in (r["origin"], r["destination"])])
                except urllib.error.HTTPError as e:
                    if e.code == 404:
                        self.routes[c] = None  # private or unknown flight
                except Exception:
                    pass

    def pos(self, p, now):
        d = p["kmh"] / 3600 * min(60, now - p["at"])
        a = math.radians(p["track"])
        return p["x"] + math.sin(a) * d, p["y"] - math.cos(a) * d

    def near(self, now):
        return sorted((p for p in self.planes if math.hypot(*self.pos(p, now)) <= self.km), key=lambda p: math.hypot(*self.pos(p, now)))

    def route(self, p):
        """The listed route and how far along it the plane is, or None if the plane is nowhere near that route."""
        r = p and self.routes.get(p["call"])
        if not r:
            return None, 0
        done, left = apart(r["ends"][0], p["at_ll"]), apart(p["at_ll"], r["ends"][1])
        if done + left > apart(*r["ends"]) * 1.3 + 150:
            return None, 0
        return r, done / max(1, done + left)

    # ---- drawing
    def font(self, w, size):
        k = ("f", w, size)
        if k not in self.cache:
            self.cache[k] = ImageFont.truetype(os.path.join(ASSETS, "Outfit-%d.ttf" % w), size)
        return self.cache[k]

    def art(self):
        self.bg = Image.new("RGB", (N, N), "#1c2c36")
        try:
            with open(mine("map.json")) as f:
                m = json.load(f)
            if abs(m["lat"] - self.lat) < .02 and abs(m["lon"] - self.lon) < .02 and m["radius_km"] == self.km:
                self.bg = Image.open(mine("map.png")).convert("RGB")
            else:
                d = ImageDraw.Draw(self.bg)
                for q in (R, R * 2 / 3):
                    d.ellipse([CX - q, CY - q, CX + q, CY + q], outline="#40525d", width=1)
                d.rectangle([0, TOP, N, N], fill=DEEP)
        except (OSError, KeyError, ValueError) as e:
            print("flights: no map,", e, flush=True)
        self.card_bg = self.bg.crop((0, TOP, N, N))

    def masters(self, kind, scale, deg):
        """Body and soft shadow for one shape and heading, 4 times too big for smooth sub-pixel moves."""
        k = ("m", kind, scale, deg)
        if k not in self.cache:
            z, c = 4 * scale, 37 * 4
            half = {"jet": JET, "prop": PROP, "heli": HELI}[kind]
            m = Image.new("L", (296, 296)); d = ImageDraw.Draw(m)
            d.polygon([(c + x * z, c + y * z) for x, y in half + [(-x, y) for x, y in half[::-1]]], fill=255)
            if kind == "jet":
                for sx in (-1, 1):
                    d.rounded_rectangle([c + (sx * 5.6 - 1) * z, c - 2.8 * z, c + (sx * 5.6 + 1) * z, c + 1.6 * z], z * .9, fill=255)
            if kind == "heli":
                d.line([(c - 11 * z, c - 2 * z), (c + 11 * z, c - 2 * z)], fill=200, width=int(z)); d.line([(c, c - 13 * z), (c, c + 9 * z)], fill=200, width=int(z))
            m = m.rotate(-deg, Image.BICUBIC)
            self.cache[k] = m, m.filter(ImageFilter.GaussianBlur(9))
        return self.cache[k]

    def trail(self, deg, length):
        k = ("t", deg, length)
        if k not in self.cache:
            m = Image.new("L", (324, 324)); d = ImageDraw.Draw(m)
            for i in range(length * 2):
                f = i / (length * 2)
                w = 2.6 * (1 - f * .5)
                d.rectangle([162 - w, 178 + i, 162 + w, 179 + i], fill=int(190 * (1 - f) ** 1.5))
            self.cache[k] = m.rotate(-deg, Image.BICUBIC)
        return self.cache[k]

    def stamp_at(self, im, m, x, y, col, scale=4, alpha=None):
        size = m.width // scale - 2
        x, y = x - size / 2, y - size / 2
        ix, iy = math.floor(x), math.floor(y)
        o = (scale * (1 - (x - ix)), scale * (1 - (y - iy)))
        s = m.resize((size, size), Image.BOX, box=(o[0], o[1], o[0] + size * scale, o[1] + size * scale))
        if alpha is not None and alpha < 1:
            s = s.point(lambda v: int(v * alpha))
        im.paste(col, (ix, iy), s)

    def card(self, p):
        r, part = self.route(p)
        old = self.stamp is None or time.monotonic() - self.stamp > 90
        key = ("i", p and (p["id"], round(p["alt"], -1), round(p["kmh"], -1)), r and r["ca"] + r["cb"], round(part, 2), old)
        if key in self.cache:
            return self.cache[key]
        for k in [k for k in self.cache if k[0] == "i"][:-20]:
            del self.cache[k]
        im = self.card_bg.copy(); d = ImageDraw.Draw(im)
        soft, dim = (188, 202, 209), (138, 156, 166)

        def fit(s, x, y, w, size, low, width, col=WHITE):
            for z in range(size, low - 1, -1):
                f = self.font(w, z)
                if d.textlength(s, font=f) <= width:
                    break
            full = s
            while d.textlength(s, font=f) > width and len(full) > 3:
                full = full[:-1].rstrip(" .,")
                s = full + "\u2026"
            d.text((x, y - TOP), s, font=f, fill=col, anchor="mm")
        if old:
            fit("No flight data", 180, 284, 500, 28, 20, 260); fit("waiting for the internet", 180, 312, 400, 16, 13, 220, soft)
        elif not p:
            fit("Clear skies", 180, 284, 500, 30, 20, 260); fit("no planes within %d km" % self.km, 180, 312, 400, 16, 13, 220, soft)
        else:
            kind = TYPES.get(p["type"], p["type"])
            if r and r["ca"] and r["cb"]:
                fit(r["ca"], 88, 276, 600, 35, 24, 82); fit(r["cb"], 272, 276, 600, 35, 24, 82)
                fit(r["a"], 92, 301, 400, 14, 13, 98, soft); fit(r["b"], 268, 301, 400, 14, 13, 98, soft)
                x0, x1, y = 138, 222, 277 - TOP
                x = x0 + (x1 - x0) * min(.95, max(.05, part))
                big = Image.new("RGB", (400, 48), DEEP); b = ImageDraw.Draw(big)
                o = lambda v: (v - 130) * 4
                b.line([(o(x0), 24), (o(x1), 24)], fill=(66, 82, 92), width=8); b.line([(o(x0), 24), (o(x), 24)], fill=CORAL, width=8)
                for v, c in ((x0, CORAL), (x1, (66, 82, 92))):
                    b.ellipse([o(v) - 11, 13, o(v) + 11, 35], fill=c)
                im.paste(big.resize((100, 12), Image.LANCZOS), (130, y - 6))
                m = self.masters("jet", .66, 90)[0]
                self.stamp_at(im, m.filter(ImageFilter.MaxFilter(13)), x, y, DEEP); self.stamp_at(im, m, x, y, WHITE)
                fit(" ".join(v for v in (r["air"] or r["num"], kind) if v), 180, 323, 500, 15, 13, 208)
            else:
                fit(p["call"] or p["reg"] or "Unknown", 180, 280, 600, 32, 22, 260)
                fit(kind or "Private flight", 180, 311, 500, 17, 13, 230)
            fit("{:,} m, {} km/h".format(int(round(p["alt"], -1)), int(round(p["kmh"], -1))), 180, 341, 400, 13, 12, 150, dim)
        self.cache[key] = im
        return im

    def draw_relief(self, t):
        """RGB image at t seconds into the screen."""
        now = time.monotonic()
        if t < .1:
            self.pick, self.old, self.turned = None, None, -9
        im = self.bg.copy()
        near = [p for p in self.near(now) if CY + self.pos(p, now)[1] / self.km * R < TOP - 20]
        top, ids = near[:4], [p["id"] for p in near]
        slot = int(t / 5)
        # stay on one plane for 5 s, even when the order by distance changes
        if self.pick is None or self.pick[0] != slot or self.pick[1] not in ids:
            new = top[slot % len(top)]["id"] if top else None
            if self.pick and self.pick[1] != new:
                self.old, self.turned = self.now_card, t
            self.pick = (slot, new)
        sel = next((p for p in near if p["id"] == self.pick[1]), None)
        marks = []
        for p in self.planes:
            x, y = self.pos(p, now)
            x, y = CX + x / self.km * R, CY + y / self.km * R
            if math.hypot(x - 180, y - 180) < 195 and y < TOP:
                marks.append((p is sel, p["alt"], x, y, p))
        for on, alt, x, y, p in sorted(marks, key=lambda m: m[:4])[-30:]:
            c = p["cat"]
            kind = "heli" if c == "A7" else "prop" if c in ("A1", "B1", "B4") else "jet"
            scale = {"A2": .68, "A4": .95, "A5": 1.05}.get(c, .82)
            deg = int(round(p["track"] / 3)) * 3 % 360
            body, shade = self.masters(kind, scale, deg)
            lift, fade = 2 + min(7, alt / 1500), min(1, max(0, (TOP - 6 - y) / 26))
            length = int(min(70, p["kmh"] / 12) / 5) * 5
            col = CORAL if on else WHITE
            self.stamp_at(im, shade, x + lift * .5, y + lift, (4, 10, 14), alpha=.65 * fade)
            if length > 5:
                self.stamp_at(im, self.trail(deg, length), x, y, col, 2, fade)
            if on:
                q = min(1, max(0, t - self.turned) / .5)
                rr = (18 + 14 * (1 - q) ** 2) * 4
                halo = Image.new("L", (280, 280))
                ImageDraw.Draw(halo).ellipse([140 - rr, 140 - rr, 140 + rr, 140 + rr], outline=int(210 * q), width=6)
                self.stamp_at(im, halo, x, y, CORAL)
            self.stamp_at(im, body, x, y, col, alpha=fade)
        self.now_card = card = self.card(sel)
        q = (t - self.turned) / .45
        if q < 1 and self.old is not None and self.old is not card:
            q = max(0, q)
            card = Image.blend(self.old, card, q * q * (3 - 2 * q))
        im.paste(card, (0, TOP))
        return im

    # ---- looking up from home
    def draw_sky(self, t):
        """The dome of the sky: straight up is the middle, the horizon is the edge. North is at the top."""
        now_, real = time.monotonic(), local_now(); key = real.minute // 4
        if getattr(self, "dome_key", None) != key:
            self.dome_key = key; from clock import elevation, tint
            e = elevation(real, self.lat, self.lon); low = mix(tint(e), (16, 24, 52), .1 if e > 6 else .42); high = mix(low, (8, 14, 34), .82 if e < 6 else .45); yy, xx = np.mgrid[0:N, 0:N].astype("float32") - 179.5; r = np.clip(np.hypot(xx, yy) / 176, 0, 1)[..., None] ** 1.7
            a = np.array(high) + (np.array(mix(low, (20, 28, 48), .25 if e > 6 else .1)) - np.array(high)) * r; im = Image.fromarray(np.clip(a, 0, 255).astype("uint8")).resize((N * 3, N * 3), Image.BICUBIC); d = ImageDraw.Draw(im, "RGBA")
            if e < -5:
                rng = np.random.default_rng(3)
                for x, y, b in rng.random((130, 3)):
                    q = .6 + b * 1.6; d.ellipse([x * N * 3 - q, y * N * 3 - q, x * N * 3 + q, y * N * 3 + q], fill=(255, 255, 255, int(60 + 170 * b)))
            for el in (30, 60):
                q = (90 - el) / 90 * 168 * 3; d.ellipse([540 - q, 540 - q, 540 + q, 540 + q], outline=(255, 255, 255, 46), width=3)
            for s, x, y in (("N", 180, 17), ("E", 343, 180), ("W", 17, 180)):
                d.text((x * 3, y * 3), s, font=self.font(600, 45), fill=(255, 255, 255, 210), anchor="mm")
            y = np.linspace(0, 1, N)[:, None, None]; f = np.clip((y - .68) / .16, 0, 1); f = f * f * (3 - 2 * f) * .86; self.dome = Image.fromarray((np.asarray(im.resize((N, N), Image.LANCZOS)) * (1 - f) + np.array(DEEP) * f).astype("uint8"))
        im = self.dome.copy(); seen = []
        for p in self.near(now_):
            x, y = self.pos(p, now_); flat = max(.05, math.hypot(x, y)); el = math.degrees(math.atan2(p["alt"] / 1000, flat)); r = (90 - el) / 90 * 168; far = math.hypot(flat, p["alt"] / 1000); seen.append((far, p, 180 + x / flat * r, 180 + y / flat * r, el, math.degrees(math.atan2(x, -y)) % 360))
        seen.sort(key=lambda s: s[0]); shown = [s for s in seen if s[3] < 250][:4]; pick = shown[int(t / 5) % len(shown)] if shown else None
        for s in reversed(seen[:25]):
            far, p, x, y, el, az = s; on = s is pick; c = p["cat"]; kind = "heli" if c == "A7" else "prop" if c in ("A1", "B1", "B4") else "jet"; size = max(.5, min(1.5, 17 / far)); size = round(size * 8) / 8; deg = int(round(p["track"] / 3)) * 3 % 360; fade = min(1, max(0, (264 - y) / 16))
            body, _ = self.masters(kind, size, deg); col = CORAL if on else WHITE
            if p["alt"] > 6500 and kind == "jet":
                self.stamp_at(im, self.trail(deg, int(min(70, 40 * size + 25) / 5) * 5), x, y, WHITE, 2, .9 * fade)
            if on:
                arc(im, 24, 2, 0, 360, CORAL, int(x), int(y))
            self.stamp_at(im, body, x, y, col, alpha=fade)
        d = ImageDraw.Draw(im)
        if pick:
            far, p, x, y, el, az = pick; r, _ = self.route(p); where = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")[int((az + 22.5) // 45) % 8]
            fit(d, "%s to %s" % (r["a"], r["b"]) if r else p["call"] or p["reg"] or "Unknown", 180, 283, 600, 23, 15, 262); fit(d, "look %s, %d\u00b0 up" % (where, el) if el < 75 else "almost straight above you", 180, 308, 500, 16, 13, 230, CORAL); fit(d, "%s, %d km away" % (TYPES.get(p["type"], p["type"]) or "Aircraft", round(far)), 180, 329, 400, 13, 12, 180, (188, 202, 209))
        else:
            old = self.stamp is None or time.monotonic() - self.stamp > 90; fit(d, "No flight data" if old else "Empty sky", 180, 290, 600, 26, 18, 250); fit(d, "waiting for the internet" if old else "nothing within %d km" % self.km, 180, 317, 400, 15, 13, 210, (188, 202, 209))
        return im

    # ---- a list of what is up there
    def draw_list(self, t):
        if not hasattr(self, "lbg"):
            self.lbg = disc((22, 34, 44))
        im = self.lbg.copy(); d = ImageDraw.Draw(im); now_ = time.monotonic(); near = self.near(now_); rows = near[:5]; fit(d, "Overhead now", 180, 46, 600, 21, 16, 220); fit(d, "%d plane%s within %d km" % (len(near), "" if len(near) == 1 else "s", self.km), 180, 70, 400, 14, 12, 220, (138, 156, 166))
        if not rows:
            old = self.stamp is None or time.monotonic() - self.stamp > 90; fit(d, "No flight data" if old else "Clear skies", 180, 178, 600, 28, 18, 280); return im
        top = 186 - len(rows) * 21 + 22
        for i, p in enumerate(rows):
            q = min(1, max(0, (t - .15 - i * .1) / .45)); q = q * q * (3 - 2 * q)
            if q <= 0:
                continue
            r, part = self.route(p); y = int(top + i * 42); x = int(30 * (1 - q)); half = math.sqrt(max(0, 170 ** 2 - (max(abs(y - 16 - 180), abs(y + 18 - 180))) ** 2)); x0, x1 = max(34, 180 - half + 10) + x, min(326, 180 + half - 10) + x; ink, soft = mix((22, 34, 44), WHITE, q), mix((22, 34, 44), (150, 168, 178), q)
            if i:
                d.line([(x0, y - 21), (x1, y - 21)], fill=(38, 52, 63))
            deg = int(round(p["track"] / 3)) * 3 % 360; self.stamp_at(im, self.masters("jet", .62, deg)[0], x0 + 12, y, CORAL if i == 0 else WHITE, alpha=q); a = "%.1f km" % (p["alt"] / 1000); d.text((x1, y - 8), a, font=self.font(500, 16), fill=ink, anchor="rm"); d.text((x1, y + 10), "%d km/h" % round(p["kmh"], -1), font=self.font(400, 12), fill=soft, anchor="rm")
            wide = x1 - x0 - 32 - 74
            if r and r["ca"] and r["cb"]:
                w = d.textlength(r["ca"], font=self.font(600, 19)); d.text((x0 + 32, y - 8), r["ca"], font=self.font(600, 19), fill=ink, anchor="lm"); a, b = x0 + 40 + w, x0 + 88 + w; d.line([(a, y - 7), (b, y - 7)], fill=(58, 74, 86), width=3); d.line([(a, y - 7), (a + (b - a) * part * q, y - 7)], fill=CORAL, width=3); d.text((b + 8, y - 8), r["cb"], font=self.font(600, 19), fill=ink, anchor="lm")
            else:
                fit(d, p["call"] or p["reg"] or "Unknown", x0 + 32, y - 8, 600, 19, 14, wide, ink, "lm")
            fit(d, " ".join(v for v in ((r or {}).get("air", ""), TYPES.get(p["type"], p["type"])) if v) or "Private flight", x0 + 32, y + 10, 400, 13, 12, wide, soft, "lm")
        return im
