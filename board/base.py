"""Shared parts of the screens that are drawn live."""
import json, math, os, threading, time, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
N, TAU, WHITE = 360, math.tau, (246, 249, 250)
ZONE = ZoneInfo(os.environ.get("DISPLAY_ZONE", "Europe/Vienna"))  # set in the service file
_fonts = {}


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
    req = urllib.request.Request(url, headers={"User-Agent": "round-display/1.0 (hobby desk display)", **headers})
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


class Screen:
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
