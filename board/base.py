"""Shared parts of the screens that are drawn live."""
import json, math, os, threading, time, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
MY = os.path.join(HERE, "my")  # your own settings and map, ignored by git
N, TAU, WHITE = 360, math.tau, (246, 249, 250)
ZONE = ZoneInfo(os.environ.get("DISPLAY_ZONE", "Europe/Vienna"))  # set in the service file
_fonts = {}


def mine(name):
    """Path of a file in my/ if you made one, or else the one that comes with the project."""
    own = os.path.join(MY, name)
    return own if os.path.exists(own) else os.path.join(ASSETS, name)


def now():
    """Local wall time; the board itself runs on UTC."""
    return datetime.now(ZONE).replace(tzinfo=None)


def font(w, size):
    if (w, size) not in _fonts:
        _fonts[w, size] = ImageFont.truetype(os.path.join(ASSETS, "Outfit-%d.ttf" % w), size)
    return _fonts[w, size]


def ease(v):
    v = min(1, max(0, v))
    return v * v * (3 - 2 * v)


def mix(a, b, f):
    return tuple(int(x + (y - x) * f) for x, y in zip(a, b))


def get(url, headers={}, limit=3000000):
    req = urllib.request.Request(url, headers={"User-Agent": "deskdial/1.0 (hobby desk display)", **headers})
    with urllib.request.urlopen(req, timeout=12) as r:
        return r.read(limit).decode("utf-8", "replace")


def clean(s, n=40):
    """Printable text the font can show."""
    import unicodedata
    s = "".join(c if c < "\u0100" else unicodedata.normalize("NFKD", c)[0] for c in str(s or "").replace("\u0142", "l"))
    return "".join(c for c in s if c.isprintable() and c < "\u0100")[:n].strip()


def fit(d, s, x, y, w, size, low, width, fill=WHITE, anchor="mm"):
    """Text at (x, y), smaller or shortened when it would be wider than width."""
    for z in range(size, low - 1, -1):
        f = font(w, z)
        if d.textlength(s, font=f) <= width:
            break
    full = s
    while d.textlength(s, font=f) > width and len(full) > 3:
        full = full[:-1].rstrip(" .,-/")
        s = full + "\u2026"
    d.text((x, y), s, font=f, fill=fill, anchor=anchor)


_masks = {}


def arc(im, r, width, start, end, col, cx=180, cy=180):
    """Smooth ring segment; degrees clockwise from the top. Finished shapes are kept, so slow movement costs little."""
    if end - start < .3:
        return
    key = (r, width, round(start * 2), round(end * 2)); z = int(r + width) + 2
    if key not in _masks:
        if len(_masks) > 60:
            _masks.clear()
        m = Image.new("L", (z * 6, z * 6)); d = ImageDraw.Draw(m); a, b, c = key[2] / 2 - 90, key[3] / 2 - 90, z * 3; o = (r + width / 2) * 3
        d.arc([c - o, c - o, c + o, c + o], a, b, fill=255, width=round(width * 3))
        if end - start < 359:
            for q in (a, b):  # round ends
                x, y, e = c + r * 3 * math.cos(math.radians(q)), c + r * 3 * math.sin(math.radians(q)), width * 1.5; d.ellipse([x - e, y - e, x + e, y + e], fill=255)
        _masks[key] = m.reduce(3)
    im.paste(col, (cx - z, cy - z), _masks[key])


def disc(inner=(24, 33, 42), outer=(11, 15, 20), cy=180, size=185):
    """Dark background, a little lighter in the middle."""
    yy, xx = np.mgrid[0:N, 0:N].astype("float32"); g = np.clip(1 - np.hypot(xx - 179.5, yy - cy) / size, 0, 1)[..., None]
    return Image.fromarray((np.array(outer) + (np.array(inner) - np.array(outer)) * g).astype("uint8"))


class Styled:
    """A screen with several looks. STYLES lists (id, title), and draw_<id>(t) returns the picture."""
    STYLES, style = (), None

    def frame(self, t):
        return getattr(self, "draw_" + (self.style if self.style in dict(self.STYLES) else self.STYLES[0][0]))(t)


class Flaps:
    """Letters on a split-flap board."""
    SET = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"

    def __init__(self, w, h, size, ink=(244, 240, 226), card=(34, 38, 43)):
        self.w, self.h, self.size, self.ink, self.card, self.tiles = w, h, size, ink, card, {}

    def tile(self, ch, ink=None):
        key = (ch, ink)
        if key not in self.tiles:
            S = 4; im = Image.new("RGB", (self.w * S, self.h * S), (12, 14, 17)); d = ImageDraw.Draw(im)
            d.rounded_rectangle([S // 2, 0, (self.w - 1) * S, (self.h - 1) * S], 2 * S, fill=self.card); d.rectangle([S // 2, self.h * S // 2, (self.w - 1) * S, (self.h - 3) * S], fill=mix(self.card, (0, 0, 0), .16))
            d.text(((self.w - .5) * S / 2, (self.h - 1) * S / 2), ch, font=font(500, self.size * S), fill=ink or self.ink, anchor="mm"); d.line([(0, self.h * S // 2), (self.w * S, self.h * S // 2)], fill=mix(self.card, (0, 0, 0), .55), width=2)
            self.tiles[key] = im.resize((self.w, self.h), Image.LANCZOS)
        return self.tiles[key]

    def put(self, im, x, y, text, t, ink=None):
        """t: seconds since this text started to turn."""
        for i, ch in enumerate(text):
            left = .25 + i * .05 - t
            if left > 0:
                ch = self.SET[(int(left * 22) + i * 7 + ord(ch)) % len(self.SET)]
            im.paste(self.tile(ch, ink if left <= 0 else None), (x + i * self.w, y))


class Screen(Styled):
    """Fetches shortly before and while it is shown, at most once per `every` seconds."""
    every, keep = 600, 6 * 3600

    def __init__(self, cfg):
        self.cfg, self.seconds = cfg, max(5, float(cfg.get("seconds", 15)))
        self.data, self.stamp, self.until, self.wake = None, 0, 0, threading.Event()
        self.setup()
        threading.Thread(target=self.loop, daemon=True).start()

    def setup(self):
        pass

    def prepare(self, seconds):
        self.until = time.monotonic() + seconds
        self.wake.set()

    def ready(self):
        """False skips the screen: nothing to show yet, or the data is too old."""
        return self.data is not None and time.monotonic() - self.stamp < self.keep

    def loop(self):
        while True:
            if time.monotonic() > self.until:
                self.wake.clear()
                self.wake.wait()
            if self.data is None or time.monotonic() - self.stamp > self.every:
                try:
                    self.data = self.fetch()
                    self.stamp = time.monotonic()
                except Exception as e:
                    print("%s: %s %s" % (type(self).__name__, type(e).__name__, e), flush=True)
            time.sleep(8)
