"""Live weather over the skyline: now, the next hours and the next days.

Weather data by Open-Meteo.com (CC BY 4.0), free, no key. Settings are in frames/05-weather.live.
"""
import json, math, os, threading, time, urllib.request
from datetime import datetime, timedelta
import numpy as np
from base import ASSETS, Styled, arc, disc, ease, fit, now
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

N, WATER = 360, 312
URL = ("https://api.open-meteo.com/v1/forecast?latitude=%.2f&longitude=%.2f&timezone=auto&forecast_days=5&forecast_hours=24"
       "&current=temperature_2m,apparent_temperature,is_day,weather_code,cloud_cover,wind_speed_10m"
       "&hourly=temperature_2m,weather_code,precipitation_probability,is_day"
       "&daily=weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset")
WHITE = (255, 255, 255)
SKY = {"day": [(46, 116, 192), (112, 172, 222), (206, 228, 240)], "day cloud": [(82, 106, 126), (124, 146, 161), (178, 192, 200)],
       "dusk": [(38, 48, 98), (176, 98, 124), (255, 178, 118)], "dusk cloud": [(50, 60, 82), (110, 104, 122), (196, 156, 142)],
       "night": [(7, 14, 38), (19, 36, 76), (46, 72, 118)], "night cloud": [(18, 25, 37), (36, 48, 64), (66, 80, 98)]}


def kind(code):
    """WMO weather code -> (icon, words)"""
    for codes, icon, words in (((0,), "clear", "Clear"), ((1,), "clear", "Mostly clear"), ((2,), "partly", "Partly cloudy"), ((3,), "cloud", "Overcast"),
                               ((45, 48), "fog", "Foggy"), ((51, 53, 55), "rain", "Drizzle"), ((56, 57, 66, 67), "rain", "Freezing rain"),
                               ((61,), "rain", "Light rain"), ((63,), "rain", "Rain"), ((65,), "rain", "Heavy rain"), ((71, 77, 85), "snow", "Light snow"),
                               ((73,), "snow", "Snow"), ((75, 86), "snow", "Heavy snow"), ((80, 81), "rain", "Showers"), ((82,), "rain", "Heavy showers"),
                               ((95, 96, 99), "storm", "Thunderstorm")):
        if code in codes:
            return icon, words
    return "cloud", "Cloudy"


def warmth(v):
    """Colour for a temperature."""
    steps = [(-15, (112, 92, 206)), (-4, (70, 122, 222)), (5, (58, 172, 206)), (13, (92, 192, 140)), (20, (246, 196, 88)), (27, (242, 134, 74)), (35, (214, 62, 66))]
    if v <= steps[0][0]:
        return steps[0][1]
    for (a, ca), (b, cb) in zip(steps, steps[1:]):
        if v <= b:
            return mix(ca, cb, (v - a) / (b - a))
    return steps[-1][1]


def deg(v):
    return ("%d°" % round(v)).replace("-0°", "0°").replace("-", "\u2212")


def mix(a, b, f):
    return tuple(int(x + (y - x) * f) for x, y in zip(a, b))


def back(city, d, P, wave, c, S):
    """What stands behind the houses."""
    if city == "linz":  # the Poestlingberg with its basilica
        hill = lambda x: 301 - 36 * math.exp(-((x - 92) / 62) ** 2) - 6 * math.sin(x / 33)
        d.polygon(P(wave(hill) + [(N, WATER), (0, WATER)]), fill=c); y = hill(92) + 3
        d.rectangle([81 * S, (y - 13) * S, 103 * S, y * S], fill=c); d.polygon(P([(79, y - 12), (92, y - 19), (105, y - 12)]), fill=c)
        for x in (83, 101):
            d.rectangle([(x - 3) * S, (y - 27) * S, (x + 3) * S, y * S], fill=c); d.ellipse([(x - 3.8) * S, (y - 34) * S, (x + 3.8) * S, (y - 25) * S], fill=c); d.polygon(P([(x - 1.4, y - 32), (x, y - 40), (x + 1.4, y - 32)]), fill=c)
        return
    d.polygon(P(wave(lambda x: 292 - 7 * math.sin(x / 38 + 2) - 4 * math.sin(x / 17)) + [(N, WATER), (0, WATER)]), fill=c)
    if city != "vienna":
        return
    x, y, r = 82, 271, 27  # the giant wheel in the Prater
    d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], outline=c, width=int(1.6 * S))
    for k in range(12):
        a = k * math.pi / 6 + .13; q, w = x + r * math.cos(a), y + r * math.sin(a); d.line([(x * S, y * S), (q * S, w * S)], fill=c, width=2); d.rounded_rectangle([(q - 3.3) * S, (w - 1) * S, (q + 3.3) * S, (w + 3.6) * S], S, fill=c)
    for q in (-13, 13):
        d.line([(x * S, y * S), ((x + q) * S, 306 * S)], fill=c, width=int(1.8 * S))
    x = 300  # the Danube Tower
    d.polygon(P([(x - 2.4, 312), (x - 1.2, 236), (x + 1.2, 236), (x + 2.4, 312)]), fill=c); d.rounded_rectangle([(x - 7) * S, 240 * S, (x + 7) * S, 244 * S], 2 * S, fill=c); d.rounded_rectangle([(x - 5) * S, 236 * S, (x + 5) * S, 240 * S], 2 * S, fill=c); d.line([(x * S, 236 * S), (x * S, 219 * S)], fill=c, width=3)
    d.rectangle([326 * S, 252 * S, 335 * S, 312 * S], fill=c); d.rectangle([338 * S, 264 * S, 345 * S, 312 * S], fill=c)


def front(city, d, P, c, S):
    """The church that rises above the roofs."""
    b = WATER
    if city == "vienna":  # St. Stephen's: tall south tower, steep roof, small north tower; and the dome of the Karlskirche
        x = 206; d.polygon(P([(x - 7, b), (x - 6, b - 34), (x - 4.4, b - 36), (x - 3.6, b - 54), (x - 2.2, b - 56), (x, b - 88), (x + 2.2, b - 56), (x + 3.6, b - 54), (x + 4.4, b - 36), (x + 6, b - 34), (x + 7, b)]), fill=c)
        for q, h in ((-5.4, 40), (5.4, 40), (-3.4, 60), (3.4, 60)):
            d.polygon(P([(x + q - 1, b - h + 6), (x + q, b - h), (x + q + 1, b - h + 6)]), fill=c)
        d.polygon(P([(x + 6, b), (x + 6, b - 22), (x + 11, b - 45), (x + 44, b - 45), (x + 49, b - 22), (x + 49, b)]), fill=c)
        for q in (43, 51):
            d.rectangle([(x + q - 2.4) * S, (b - 42) * S, (x + q + 2.4) * S, b * S], fill=c); d.polygon(P([(x + q - 3, b - 41), (x + q, b - 55), (x + q + 3, b - 41)]), fill=c)
        x = 138; d.rectangle([(x - 12) * S, (b - 31) * S, (x + 12) * S, b * S], fill=c); d.ellipse([(x - 12) * S, (b - 48) * S, (x + 12) * S, (b - 18) * S], fill=c); d.rectangle([(x - 2) * S, (b - 54) * S, (x + 2) * S, (b - 46) * S], fill=c); d.polygon(P([(x - 2, b - 53), (x, b - 60), (x + 2, b - 53)]), fill=c)
        for q in (-19, 19):
            d.rectangle([(x + q - 2) * S, (b - 38) * S, (x + q + 2) * S, b * S], fill=c); d.ellipse([(x + q - 2.4) * S, (b - 42) * S, (x + q + 2.4) * S, (b - 36) * S], fill=c)
    elif city == "linz":
        x = 246  # the cathedral
        d.rectangle([(x - 5) * S, (b - 44) * S, (x + 5) * S, b * S], fill=c); d.polygon(P([(x - 6, b - 43), (x, b - 74), (x + 6, b - 43)]), fill=c)
        d.rectangle([(x + 5) * S, (b - 27) * S, (x + 34) * S, b * S], fill=c); d.polygon(P([(x + 4, b - 26), (x + 9, b - 36), (x + 31, b - 36), (x + 36, b - 26)]), fill=c)


def skyline(city, far, near, lit):
    """Silhouette of the town at the river: "vienna", "linz", or only hills and houses."""
    S = 3; im = Image.new("RGBA", (N * S, N * S), far + (0,)); d = ImageDraw.Draw(im)
    P = lambda pts: [(x * S, y * S) for x, y in pts]
    wave = lambda f: [(x, f(x)) for x in range(0, N + 4, 4)]
    d.polygon(P(wave(lambda x: 272 - 9 * math.sin(x / 47 + 1) - 6 * math.sin(x / 21)) + [(N, WATER), (0, WATER)]), fill=mix(far, near, .15) + (255,))
    c = mix(far, near, .5) + (255,)
    back(city, d, P, wave, c, S)
    c = near + (255,)
    rng, x, windows = np.random.default_rng(11), -4, []
    while x < N:
        w, h = int(rng.integers(12, 23)), int(rng.integers(13, 29))
        if 226 < x < 262 or city == "vienna" and 196 < x < 226:
            h = 14
        top = WATER - h
        d.rectangle([x * S, top * S, (x + w) * S - 1, WATER * S], fill=c)
        if rng.random() < .72:
            d.polygon(P([(x - 1, top), (x + w / 2, top - w * .36), (x + w + 1, top)]), fill=c)
        for wx in range(x + 3, x + w - 3, 5):
            for wy in range(top + 4, WATER - 5, 6):
                if rng.random() < .42:
                    windows.append((wx, wy))
        x += w
    front(city, d, P, c, S)
    if lit > 0:
        for wx, wy in windows:
            d.rectangle([wx * S, wy * S, (wx + 2) * S, (wy + 2.6) * S], fill=mix(near, (255, 204, 122), lit) + (255,))
    return im.resize((N, N), Image.LANCZOS)


class Weather(Styled):
    STYLES = (('skyline', 'City skyline'), ('ring', '24 hour ring'), ('icon', 'Big icon'))
    def __init__(self, cfg):
        self.url = URL % (float(cfg["lat"]), float(cfg["lon"]))
        self.place = str(cfg.get("place", ""))[:20]
        self.city = str(cfg.get("skyline", ""))
        self.seconds = max(9, float(cfg.get("seconds", 21)))
        self.data, self.stamp, self.until, self.wake = None, 0, 0, threading.Event()
        self.cache, self.scene_key = {}, None
        self.clock = now  # local time, the board itself runs on UTC
        rng = np.random.default_rng(4)
        self.noise = self.make_noise(rng)
        self.stars = [(rng.integers(0, N), rng.integers(0, 230), rng.random()) for _ in range(90)]
        self.flakes = [self.dots(rng, n, r) for n, r in ((70, 1.0), (45, 1.6), (22, 2.4))]
        self.streaks = [self.lines(rng, n, l, w) for n, l, w in ((70, 13, 1.1), (38, 22, 1.7))]
        threading.Thread(target=self.loop, daemon=True).start()

    # ---- data
    def prepare(self, seconds):
        self.until = time.monotonic() + seconds
        self.wake.set()

    def loop(self):
        while True:
            if time.monotonic() > self.until:
                self.wake.clear()
                self.wake.wait()
            if self.data is None or time.monotonic() - self.stamp > 900:
                try:
                    req = urllib.request.Request(self.url, headers={"User-Agent": "deskdial/1.0 (hobby desk display)"})
                    with urllib.request.urlopen(req, timeout=10) as r:
                        d = json.loads(r.read(500000))
                    d["current"]["temperature_2m"], d["hourly"]["temperature_2m"][21], d["daily"]["sunset"][3]
                    self.data, self.stamp = d, time.monotonic()
                except Exception as e:
                    print("weather:", type(e).__name__, e, flush=True)
            time.sleep(10)

    # ---- textures, made once
    def make_noise(self, rng):
        """Cloud density that repeats sideways."""
        h, w = 180, 720
        out = np.zeros((h, w), "float32")
        for o, amp in ((3, 1), (6, .55), (12, .3), (24, .16), (48, .08)):
            g = rng.random((o + 1, o * 2)).astype("float32")
            g = np.concatenate([g[:, -2:], g, g[:, :2]], 1)
            im = Image.fromarray(g).resize((int(w * (o * 2 + 4) / (o * 2)), h), Image.BICUBIC)
            x = int(w * 2 / (o * 2))
            out += np.asarray(im)[:, x:x + w] * amp
        out -= out.min()
        return out / out.max()

    def dots(self, rng, n, r):
        m = Image.new("L", (N * 4, N * 4)); d = ImageDraw.Draw(m)
        for x, y in rng.random((n, 2)) * N * 4:
            for dx in (-N * 4, 0, N * 4):
                for dy in (-N * 4, 0, N * 4):
                    d.ellipse([x + dx - r * 4, y + dy - r * 4, x + dx + r * 4, y + dy + r * 4], fill=int(150 + 35 * r))
        return m.resize((N, N), Image.LANCZOS)

    def lines(self, rng, n, l, w):
        m = Image.new("L", (N * 4, N * 4)); d = ImageDraw.Draw(m)
        for x, y in rng.random((n, 2)) * N * 4:
            for dx in (-N * 4, 0, N * 4):
                for dy in (-N * 4, 0, N * 4):
                    d.line([(x + dx, y + dy), (x + dx - l * .22 * 4, y + dy + l * 4)], fill=130, width=round(w * 4))
        return m.resize((N, N), Image.LANCZOS)

    def font(self, w, size):
        k = ("f", w, size)
        if k not in self.cache:
            self.cache[k] = ImageFont.truetype(os.path.join(ASSETS, "Outfit-%d.ttf" % w), size)
        return self.cache[k]

    def icon(self, name, night, size):
        k = ("icon", name, night, size)
        if k in self.cache:
            return self.cache[k]
        S = 8; im = Image.new("RGBA", (32 * S, 32 * S), (255, 255, 255, 0)); d = ImageDraw.Draw(im)
        sun, blue, puff = (255, 205, 92), (126, 200, 255), (244, 248, 251)
        def o(x, y, r, c):
            d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], fill=c)
        def star(x, y, r):
            if night:
                o(x, y, r, (232, 238, 255)); o(x + r * .5, y - r * .35, r * .86, (255, 255, 255, 0))
            else:
                o(x, y, r * .74, sun)
                for a in range(8):
                    c, s = math.cos(a * math.pi / 4), math.sin(a * math.pi / 4)
                    d.line([((x + c * r * 1.05) * S, (y + s * r * 1.05) * S), ((x + c * r * 1.38) * S, (y + s * r * 1.38) * S)], fill=sun, width=int(1.7 * S))
        def cloud(x, y, z=1, c=puff):
            o(x - 6 * z, y + 1.5 * z, 5 * z, c); o(x + .5 * z, y - 2.5 * z, 7 * z, c); o(x + 7 * z, y + 2 * z, 4.6 * z, c)
            d.rounded_rectangle([(x - 11 * z) * S, (y + .5 * z) * S, (x + 11.6 * z) * S, (y + 6.6 * z) * S], 3 * z * S, fill=c)
        if name == "clear":
            star(16, 16, 9)
        elif name == "partly":
            star(20.5, 11, 7); cloud(14.5, 19, .95)
        elif name == "cloud":
            cloud(20, 13, .8, (176, 192, 204)); cloud(15, 18)
        elif name == "fog":
            cloud(16, 12, .9)
            for i, (a, b) in enumerate(((6, 26), (9, 23))):
                d.line([(a * S, (22.5 + i * 4) * S), (b * S, (22.5 + i * 4) * S)], fill=(190, 204, 214), width=2 * S)
        else:
            cloud(16, 12)
            if name == "rain":
                for x in (10, 16, 22):
                    d.line([((x + 1) * S, 21.5 * S), ((x - 1) * S, 27 * S)], fill=blue, width=int(2.1 * S))
            if name == "snow":
                for x, y in ((10, 23), (16, 26.5), (22, 23)):
                    o(x, y, 1.9, WHITE)
            if name == "storm":
                d.polygon([(v * S, w * S) for v, w in ((17, 18), (11.5, 25), (15.5, 25), (14, 30.5), (20.5, 22.8), (16.6, 22.8))], fill=sun)
        self.cache[k] = im.resize((size, size), Image.LANCZOS)
        return self.cache[k]

    # ---- the scene behind the numbers
    def scene(self):
        """Everything that changes slowly, redrawn every few minutes."""
        c, dd, now = self.data["current"], self.data["daily"], self.clock()
        key = (now.hour, now.minute // 5, c["weather_code"], c["cloud_cover"] // 10)
        if key == self.scene_key:
            return
        self.scene_key = key
        rise, sets = (datetime.fromisoformat(dd[k][0]) for k in ("sunrise", "sunset"))
        edge = min(abs((now - rise).total_seconds()), abs((now - sets).total_seconds())) / 60
        dusk, day = max(0, 1 - edge / 55), rise < now < sets
        grey = min(1, max(0, (c["cloud_cover"] - 45) / 40)) if kind(c["weather_code"])[0] in ("clear", "partly") else 1
        def sky(part):
            return [mix(a, b, grey) for a, b in zip(SKY[part], SKY[part + " cloud"])]
        cols = [mix(a, b, dusk) for a, b in zip(sky("day" if day else "night"), sky("dusk"))]
        self.night = not day
        dark = (1 - dusk * .5) if not day else dusk * .45
        y = np.linspace(0, 1, N)[:, None]
        g = np.concatenate([np.interp(y, [0, .5, .82, 1], [cols[0][i], cols[1][i], cols[2][i], cols[2][i]]) for i in range(3)], 1)
        a = np.repeat(g[:, None], N, 1)
        yy, xx = np.mgrid[0:N, 0:N].astype("float32")
        f = (now - rise) / (sets - rise) if day else .5
        bx, by = 60 + 240 * f, 205 - 191 * math.sin(math.pi * min(1, max(0, f)))
        if not day:
            bx, by = 296, 66
        dist = np.hypot(xx - bx, yy - by)
        glow, power = (255, 236, 190) if day else (170, 190, 235), (1 - grey * .72)
        a += (np.array(glow) - a) * (np.exp(-dist / (70 if day else 34)) * .75 * power)[..., None]
        if grey < .9:
            disc = np.clip(15.5 - dist, 0, 1)
            if not day:
                disc *= 1 - np.clip(14.5 - np.hypot(xx - bx - 7, yy - by + 5), 0, 1)
            a += (np.array((255, 249, 226)) - a) * (disc * (1 - grey))[..., None]
        if not day:
            for x, s, b in self.stars:
                a[s, x] += (255 - a[s, x]) * b * .8 * (1 - grey)
        base = Image.fromarray(np.clip(a, 0, 255).astype("uint8"))
        shade = mix(cols[1], (12, 20, 32), .3 + dark * .35)
        self.town = skyline(self.city, mix(shade, cols[2], .45), mix(shade, (10, 16, 26), .55), min(1, dark * 1.3))
        # clouds: bright on top, darker below
        cover = max(.22, c["cloud_cover"] / 100) if c["cloud_cover"] > 12 else 0
        n = self.noise
        dens = np.clip((n - (1 - cover * .82)) / .26, 0, 1) if cover else n * 0
        dens = dens * np.clip(np.linspace(3.2, 0, 180), 0, 1)[:, None]
        ramp = np.clip(np.linspace(0, 3, 180), 0, 1)[:, None]  # the far layer starts lower in the sky
        under = np.clip((n - np.roll(n, 9, 0)) * 3.2 + .5, 0, 1)[..., None]
        light = np.array(mix(cols[2], WHITE, .55 if day else .08)); low = np.array(mix(cols[1], (30, 40, 54), .38))
        if dusk > .3:
            light = np.array(mix(tuple(int(v) for v in light), (255, 176, 130), .5))
        body = Image.fromarray(np.clip(low + (light - low) * (1 - under), 0, 255).astype("uint8"))
        alpha = Image.fromarray((dens * 225).astype("uint8")); thin = Image.fromarray((dens * ramp * 135).astype("uint8"))
        self.clouds = [self.wide(body), self.wide(alpha)]
        small = lambda m: m.resize((720, 110), Image.BICUBIC)
        self.far = [self.wide(small(body)), self.wide(small(thin))]
        # the Danube mirrors the town
        both = base.copy(); both.paste(self.town, (0, 0), self.town)
        mir = both.crop((0, 2 * WATER - N, N, WATER)).transpose(Image.FLIP_TOP_BOTTOM).filter(ImageFilter.GaussianBlur(1.2))
        self.mirror = Image.blend(mir, Image.new("RGB", mir.size, mix(cols[1], (14, 34, 52), .7)), .5)
        self.base = base
        self.dimmed = Image.new("RGB", (N, N), mix(cols[0], (8, 14, 24), .72))

    def wide(self, im):
        out = Image.new(im.mode, (im.width + N, im.height)); out.paste(im, (0, 0)); out.paste(im, (im.width, 0))
        return out

    # ---- numbers
    def page(self, i):
        key = ("page", i, self.stamp, self.clock().hour)
        if key in self.cache:
            return self.cache[key]
        for k in [k for k in self.cache if k[0] == "page" and k[2:] != key[2:]]:
            del self.cache[k]
        S = 3; im = Image.new("RGBA", (N, N), (255, 255, 255, 0)); d = ImageDraw.Draw(im)
        def say(s, x, y, w, size, a=255, anchor="mm"):
            d.text((x, y), s, font=self.font(w, size), fill=(255, 255, 255, a), anchor=anchor)
        def put(name, night, x, y, size):
            ic = self.icon(name, night, size); im.alpha_composite(ic, (int(x - size / 2), int(y - size / 2)))
        c, h, dd = self.data["current"], self.data["hourly"], self.data["daily"]
        if i == 0:
            say(self.place, 180, 44, 500, 22)
            s = deg(c["temperature_2m"]); f = self.font(300, 112)
            d.text((180 + d.textlength("°", font=f) / 2 - 4, 120), s, font=f, fill=WHITE + (255,), anchor="mm")
            say(kind(c["weather_code"])[1], 180, 190, 500, 24)
            say("feels like %s, wind %d km/h" % (deg(c["apparent_temperature"]), round(c["wind_speed_10m"])), 180, 216, 400, 16, 225)
        elif i == 1:
            say("Next hours", 180, 44, 500, 20)
            now = self.clock().replace(minute=0, second=0, microsecond=0)
            times = [datetime.fromisoformat(v) for v in h["time"]]
            k0 = next((k for k, v in enumerate(times) if v >= now), 0)
            ks = [min(k0 + 3 * j, len(times) - 1) for j in range(6)]
            xs = [54 + 50.4 * j for j in range(6)]
            t = [h["temperature_2m"][k] for k in range(ks[0], ks[-1] + 1)]
            t[0] = c["temperature_2m"]
            lo, hi = min(t), max(t); span = max(3, hi - lo)
            Y = lambda v: 146 - (v - (lo + hi) / 2) / span * 44
            fx = np.linspace(xs[0], xs[-1], 127); fy = np.interp(fx, np.linspace(xs[0], xs[-1], len(t)), [Y(v) for v in t])
            fy = np.convolve(np.pad(fy, 6, "edge"), np.ones(13) / 13, "valid")
            big = Image.new("RGBA", (N * S, N * S), (255, 255, 255, 0)); b = ImageDraw.Draw(big)
            for x0, y0, y1 in zip(fx, fy, fy[1:]):  # soft fill under the line
                for q in range(12):
                    ya = y0 + (186 - y0) * q / 12
                    b.rectangle([x0 * S, ya * S, (x0 + 2) * S, (y0 + (186 - y0) * (q + 1) / 12) * S], fill=(255, 255, 255, int(62 * (1 - q / 12))))
            b.line([(x * S, y * S) for x, y in zip(fx, fy)], fill=WHITE + (255,), width=9, joint="curve")
            for x in xs:
                y = np.interp(x, fx, fy); b.ellipse([x * S - 13, y * S - 13, x * S + 13, y * S + 13], fill=WHITE + (255,))
            im.alpha_composite(big.resize((N, N), Image.LANCZOS)); d = ImageDraw.Draw(im)
            for j, (x, k) in enumerate(zip(xs, ks)):
                say(deg(t[k - ks[0]]), x + 3, np.interp(x, fx, fy) - 19, 500, 19)
                put(kind(h["weather_code"][k])[0], not h["is_day"][k], x, 205, 32)
                say("now" if j == 0 else "%02d" % times[k].hour, x, 235, 500, 16, 235)
        else:
            say("Next days", 180, 44, 500, 20)
            lows, highs = dd["temperature_2m_min"][:4], dd["temperature_2m_max"][:4]
            lo, hi = min(lows), max(highs); span = max(1, hi - lo)
            for j in range(4):
                y = 86 + j * 43
                day = datetime.fromisoformat(dd["time"][j])
                name = "Today" if day.date() == self.clock().date() else day.strftime("%a")
                say(name, 46, y, 500, 20, 255, "lm")
                put(kind(dd["weather_code"][j])[0], False, 131, y, 34)
                say(deg(lows[j]), 188, y, 400, 19, 215, "rm"); say(deg(highs[j]), 318, y, 600, 19, 255, "rm")
                x0, x1 = 202, 276
                a, b = (x0 + (x1 - x0) * (v - lo) / span for v in (lows[j], highs[j]))
                bar = Image.new("RGBA", ((x1 - x0 + 8) * 4, 32), (255, 255, 255, 0)); q = ImageDraw.Draw(bar)
                q.rounded_rectangle([12, 10, bar.width - 12, 26], 8, fill=(255, 255, 255, 60)); q.rounded_rectangle([(a - x0 + 4) * 4 - 6, 10, max((b - x0 + 4) * 4, (a - x0 + 4) * 4 + 12) + 6, 26], 8, fill=(255, 214, 120, 255))
                im.alpha_composite(bar.resize((x1 - x0 + 8, 8), Image.LANCZOS), (x0 - 4, y - 4))
        glow = im.getchannel("A").filter(ImageFilter.GaussianBlur(5)).point(lambda v: int(v * .5))
        out = Image.new("RGBA", (N, N), (6, 14, 24, 0)); out.putalpha(glow); out.alpha_composite(im)
        self.cache[key] = out, out.convert("RGB"), out.getchannel("A")
        return self.cache[key]

    def draw_skyline(self, t):
        """RGB image at t seconds into the screen."""
        if self.data is None or time.monotonic() - self.stamp > 3 * 3600:
            im = Image.new("RGB", (N, N), (22, 34, 48)); d = ImageDraw.Draw(im)
            d.text((180, 170), "No weather data", font=self.font(500, 28), fill=WHITE, anchor="mm")
            d.text((180, 202), "waiting for the internet", font=self.font(400, 17), fill=(170, 190, 205), anchor="mm")
            return im
        self.scene()
        icon = kind(self.data["current"]["weather_code"])[0]
        wind = 4 + min(14, self.data["current"]["wind_speed_10m"] * .35)
        im = self.base.copy()
        for (body, alpha), v, y in ((self.far, .5, 112), (self.clouds, 1, -12)):
            x = int(t * wind * v + 200 * v) % 720; box = (720 - x, 0, 720 - x + N, body.height)
            im.paste(body.crop(box), (0, y), alpha.crop(box))
        im.paste(self.town, (0, 0), self.town)
        im.paste(self.mirror, (0, WATER))
        d = ImageDraw.Draw(im, "RGBA")
        for i in range(9):  # light moving on the water
            y, w = WATER + 4 + i * 5, 14 + (i * 37) % 30
            x = 180 + math.sin(i * 2.1 + t * .5) * (110 - i * 7)
            d.line([(x - w / 2, y), (x + w / 2, y)], fill=(255, 255, 255, int(26 + 22 * math.sin(t * 1.3 + i))))
        if icon == "snow":
            for i, m in enumerate(self.flakes):
                im.paste(WHITE, (0, 0), ImageChops.offset(m, int(math.sin(t * .6 + i * 2) * 14 + t * wind * .5), int(t * (24 + i * 17))))
        elif icon in ("rain", "storm"):
            for i, m in enumerate(self.streaks):
                s = t * (330 + i * 150)
                im.paste((214, 232, 245), (0, 0), ImageChops.offset(m, int(-s * .22), int(s)))
        elif icon == "fog":
            im = Image.blend(im, Image.new("RGB", (N, N), (170, 182, 190)), .38)
        if icon == "storm" and (t % 6.5 < .1 or .2 < t % 6.5 < .28):
            im = Image.blend(im, Image.new("RGB", (N, N), WHITE), .5)
        part = self.seconds / 3
        i, q = min(2, int(t / part)), t % part
        ease = lambda v: min(1, max(0, v)) ** 2 * (3 - 2 * min(1, max(0, v)))
        dim = 0 if i == 0 else ease(q / .5) if i == 1 else 1
        if dim:
            im = Image.blend(im, self.dimmed, .5 * dim)
        def show(j, f, dx):
            _, rgb, a = self.page(j)
            if f < 1:
                a = a.point(lambda v: int(v * f))
            im.paste(rgb, (int(dx), 0), a)
        if i and q < .5:
            show(i - 1, 1 - ease(q / .3), -26 * ease(q / .4))
        show(i, ease((q - .15) / .35) if i else 1, 26 * (1 - ease((q - .1) / .4)) if i else 0)
        return im

    def waiting(self):
        im = disc(); d = ImageDraw.Draw(im); fit(d, "No weather data", 180, 170, 500, 28, 20, 280); fit(d, "waiting for the internet", 180, 202, 400, 17, 13, 240, (170, 190, 205))
        return im

    def fresh(self):
        return self.data is not None and time.monotonic() - self.stamp < 3 * 3600

    def draw_ring(self, t):
        """The next 24 hours around the edge, now at the top: colour is temperature, blue bars are the chance of rain."""
        if not self.fresh():
            return self.waiting()
        n = self.clock(); key = (self.stamp, n.hour)
        if getattr(self, "rkey", None) != key:
            self.rkey = key; h, c, dd = self.data["hourly"], self.data["current"], self.data["daily"]; times = [datetime.fromisoformat(v) for v in h["time"]]; k0 = next((k for k, v in enumerate(times) if v >= n.replace(minute=0, second=0, microsecond=0)), 0)
            S = 3; full = disc((24, 33, 42)).resize((N * S, N * S), Image.BICUBIC); d = ImageDraw.Draw(full); box = lambda r: [(180 - r) * S, (180 - r) * S, (180 + r) * S, (180 + r) * S]
            for i in range(24):
                k = min(k0 + i, len(times) - 1); a = i * 15 - 90; d.arc(box(175), a - 6.6, a + 6.6, fill=warmth(h["temperature_2m"][k]), width=17 * S); p = (h["precipitation_probability"][k] or 0) / 100
                if p > .08:
                    d.arc(box(154), a - 4, a + 4, fill=(96, 168, 236), width=int(3 * S + 13 * S * p))
                if i % 6 == 0 and i:
                    x, y = 180 + 124 * math.cos(math.radians(a)), 180 + 124 * math.sin(math.radians(a)); d.text((x * S, y * S), "%02d" % times[k].hour, font=self.font(500, 15 * S), fill=(150, 166, 178), anchor="mm")
            self.rfull = full.resize((N, N), Image.LANCZOS); empty = disc((24, 33, 42)); yy, xx = np.mgrid[0:N, 0:N] - 179.5; self.rturn = (np.arctan2(xx, -yy) / math.tau + 8 / 360) % 1
            for im in (self.rfull, empty):
                d = ImageDraw.Draw(im); icon, words = kind(c["weather_code"]); q = self.icon(icon, not c["is_day"], 66); im.paste(q.convert("RGB"), (147, 74), q.getchannel("A")); s = deg(c["temperature_2m"]); f = self.font(500, 74)
                d.text((180 + d.textlength("\u00b0", font=f) / 2 - 3, 178), s, font=f, fill=WHITE, anchor="mm"); fit(d, words, 180, 228, 500, 20, 14, 190); fit(d, "%s to %s today" % (deg(dd["temperature_2m_min"][0]), deg(dd["temperature_2m_max"][0])), 180, 253, 400, 15, 12, 170, (158, 174, 186))
            self.rempty = np.asarray(empty)
        if t < 1.7:
            return Image.fromarray(np.where((self.rturn < ease(t / 1.5) * 1.01)[..., None], np.asarray(self.rfull), self.rempty).astype("uint8"))
        im = self.rfull.copy(); r = 5 + 1.2 * math.sin(t * 3); ImageDraw.Draw(im).ellipse([180 - r, 13.5 - r, 180 + r, 13.5 + r], fill=WHITE)
        return im

    def draw_icon(self, t):
        """One flat colour for the temperature, one big symbol, one number."""
        if not self.fresh():
            return self.waiting()
        c = self.data["current"]; key = (self.stamp, c["temperature_2m"])
        if getattr(self, "ikey", None) != key:
            self.ikey = key; base = warmth(c["temperature_2m"]); base = mix(base, (16, 26, 48), .28 if c["is_day"] else .62); self.ibase = disc(mix(base, WHITE, .1), mix(base, (0, 0, 0), .16), 130, 230); d = ImageDraw.Draw(self.ibase); icon, words = kind(c["weather_code"])
            s, f = deg(c["temperature_2m"]), self.font(600, 86); d.text((180 + d.textlength("\u00b0", font=f) / 2 - 3, 236), s, font=f, fill=WHITE, anchor="mm"); fit(d, words, 180, 292, 600, 23, 15, 230); fit(d, "%s, feels like %s" % (self.place, deg(c["apparent_temperature"])) if self.place else "feels like " + deg(c["apparent_temperature"]), 180, 318, 500, 14, 12, 190, mix(base, WHITE, .72))
            q = self.icon(icon, not c["is_day"], 190); self.isym = q.convert("RGB"), q.getchannel("A"), q.getchannel("A").filter(ImageFilter.GaussianBlur(9)).point(lambda v: v // 4)
        im = self.ibase.copy(); q = ease(t / .7); x, y = 85 + round(4 * math.sin(t * .8)), 10 + round(5 * math.sin(t * 1.3) + 34 * (1 - q)); rgb, a, sh = self.isym; im.paste((6, 12, 24), (x + 5, y + 12), sh); im.paste(rgb, (x, y), a if q >= 1 else a.point(lambda v: int(v * q)))
        return im
