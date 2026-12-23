"""Planes around one place on a relief map, drawn live.

Positions: adsb.lol, or adsb.fi if that fails. Routes: adsbdb.com. All free, no key.
Settings are in frames/06-planes.live. The lat and lon there are sent to the position service.
map.png shows the area in map.json. Rivers, roads and towns (c) OpenStreetMap contributors (ODbL),
terrain from Mapzen terrain tiles (EU-DEM, produced using Copernicus data, and SRTM).
With another place or radius the planes still work, on a plain background.
"""
import json, math, os, threading, time, unicodedata, urllib.error, urllib.parse, urllib.request
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from base import ASSETS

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
    req = urllib.request.Request(url, headers={"User-Agent": "round-display/1.0 (hobby desk display)"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read(4000000))


def clean(s, n=40):
    # the font only has western European letters
    s = "".join(c if c < "\u0100" else unicodedata.normalize("NFKD", c)[0] for c in str(s or "").replace("ł", "l").replace("Ł", "L"))
    return "".join(c for c in s if c.isprintable() and c < "\u0100")[:n].strip()


class Flights:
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
            with open(os.path.join(ASSETS, "map.json")) as f:
                m = json.load(f)
            if abs(m["lat"] - self.lat) < .02 and abs(m["lon"] - self.lon) < .02 and m["radius_km"] == self.km:
                self.bg = Image.open(os.path.join(ASSETS, "map.png")).convert("RGB")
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

    def frame(self, t):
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
