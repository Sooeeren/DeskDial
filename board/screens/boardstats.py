"""How the board itself is doing: every core, temperature, memory and clock speed."""
import collections, glob, math, os, threading, time
import numpy as np
from PIL import Image, ImageDraw
from base import N, TAU, WHITE, Styled, arc, disc, ease, fit, font, mix

DIM, OFF, BG = (134, 150, 162), (25, 31, 38), (10, 13, 17)
STOPS = [(0, (58, 206, 214)), (.45, (92, 224, 148)), (.7, (255, 206, 92)), (1, (255, 82, 70))]
CELLS = 9


def heat(f):
    """Blue-green for calm, red for the limit; f from 0 to 1."""
    f = min(1, max(0, f))
    for (a, ca), (b, cb) in zip(STOPS, STOPS[1:]):
        if f <= b:
            return mix(ca, cb, (f - a) / (b - a))


def read(path, default=""):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def temperature():
    """Hottest CPU sensor in degrees, or None."""
    found = [int(read(z + "/temp", "0") or 0) / 1000 for z in glob.glob("/sys/class/thermal/thermal_zone*") if read(z + "/type").startswith("cpu")]
    if not found:
        found = [int(v) / 1000 for v in (read(z) for z in glob.glob("/sys/class/thermal/thermal_zone*/temp")) if v.lstrip("-").isdigit()]
    return max(found) if found else None


class BoardStats(Styled):
    STYLES = (("cores", "Core ring"), ("gauge", "Gauge"), ("history", "Last minutes"))

    def __init__(self, cfg):
        self.seconds = max(5, float(cfg.get("seconds", 15))); self.data, self.stamp, self.last, self.n = None, 0, 0, 0
        self.val = dict.fromkeys(("cpu", "temp", "ram", "ghz"), 0.0); self.past = collections.deque(maxlen=150)
        if os.path.exists("/proc/stat"):
            threading.Thread(target=self.watch, daemon=True).start()

    def prepare(self, seconds):
        pass

    def ready(self):
        return self.data is not None and time.monotonic() - self.stamp < 15

    def watch(self):
        old = {}
        while True:
            try:
                cores = []
                for line in read("/proc/stat").splitlines():
                    if line.startswith("cpu") and line[3].isdigit():
                        name, *v = line.split(); v = [int(x) for x in v]; idle, total = v[3] + v[4], sum(v[:8]); i0, t0 = old.get(name, (idle, total)); old[name] = idle, total
                        cores.append(100 * (1 - (idle - i0) / (total - t0)) if total > t0 else 0)
                mem = {k: int(v.split()[0]) for k, v in (l.split(":") for l in read("/proc/meminfo").splitlines())}
                speeds = [int(v) for v in (read(p) for p in glob.glob("/sys/devices/system/cpu/cpufreq/policy*/scaling_cur_freq")) if v.isdigit()]
                self.data = dict(cores=[min(100, max(0, c)) for c in cores], cpu=sum(cores) / max(1, len(cores)), temp=temperature() or 0, ram=100 * (1 - mem["MemAvailable"] / mem["MemTotal"]), ghz=max(speeds, default=0) / 1e6, up=float(read("/proc/uptime", "0").split()[0]))
                self.stamp = time.monotonic(); self.past.append((self.data["cpu"], self.data["temp"], self.data["ram"]))
            except (OSError, ValueError, KeyError, IndexError) as e:
                print("board stats:", e, flush=True)
            time.sleep(2)

    def follow(self, t):
        """Lets the numbers glide to their new values."""
        d = self.data or dict(cores=[0] * 8, cpu=0, temp=0, ram=0, ghz=0, up=0); dt = min(.3, max(0, t - self.last)) if t > self.last else 0; self.last = t
        if t < .1:
            self.val = {k: d[k] for k in self.val}
        for k in self.val:
            self.val[k] += (d[k] - self.val[k]) * (1 - math.exp(-dt * 4))
        return d, dt

    def art(self, n):
        self.n, self.level = n, np.zeros(n); S = 3; W = N * S; yy, xx = (np.mgrid[0:W, 0:W].astype("float32") + .5) / S - 180; rad, turn = np.hypot(xx, yy), np.arctan2(xx, -yy) / TAU % 1
        k = turn * n; col = np.floor(k); off = (k - col - .5) / n * TAU * rad; half = math.pi * rad / n - 2.4; c = (rad - 116) / 7; cell = np.floor(c)
        inside = np.clip((half - np.abs(off)) * S + .5, 0, 1) * np.clip((np.minimum(c - cell, 1 - c + cell) * 7 - .85) * S + .5, 0, 1) * (cell >= 0) * (cell < CELLS); mask = inside.reshape(N, S, N, S).mean((1, 3))[..., None]
        pick = lambda a, top: np.clip(a.reshape(N, S, N, S)[:, 1, :, 1], 0, top); self.col = pick(col, n - 1).astype("int32"); self.cell = pick(cell, CELLS - 1).astype("float32"); lut = np.array([heat(i / (CELLS - 1)) for i in range(CELLS)], "float32")
        self.on = ((lut[self.cell.astype("int32")] - np.array(OFF)) * mask).astype("float32"); self.base = (np.asarray(disc((20, 27, 35), BG, size=112)) + (np.array(OFF) - np.array(BG)) * mask).astype("float32")

    def draw_cores(self, t):
        d, dt = self.follow(t)
        if len(d["cores"]) != self.n:
            self.art(max(1, len(d["cores"])))
        want = np.array(d["cores"] or [0]) / 100 * CELLS * ease(t / .9); self.level += (want - self.level) * (1 - math.exp(-dt * 5))
        im = Image.fromarray((self.base + self.on * np.clip(self.level.astype("float32")[self.col] - self.cell, 0, 1)[..., None]).astype("uint8")); f = min(1, max(0, (self.val["temp"] - 30) / 60)) * ease(t / 1.2)
        arc(im, 104, 6, -135, 135, (30, 38, 46)); arc(im, 104, 6, -135, -135 + 270 * f, heat(f)); p = ImageDraw.Draw(im); p.text((180, 110), "CPU", font=font(500, 15), fill=DIM, anchor="mm")
        s = str(round(self.val["cpu"])); g, u = font(500, 68), font(400, 26); w = p.textlength(s, font=g); x = 180 - (w + 24) / 2; p.text((x, 174), s, font=g, fill=WHITE, anchor="ls"); p.text((x + w + 4, 174), "%", font=u, fill=DIM, anchor="ls")
        for x, v, name, c in ((124, "%d\u00b0" % round(self.val["temp"]), "temp", heat(f)), (180, "%.1f" % self.val["ghz"], "GHz", WHITE), (236, "%d%%" % round(self.val["ram"]), "memory", WHITE)):
            p.text((x, 206), v, font=font(600, 21), fill=c, anchor="mm"); p.text((x, 226), name, font=font(400, 13), fill=DIM, anchor="mm")
        h = int(d["up"] // 3600); p.text((180, 256), "up %d day%s" % (h // 24, "" if h // 24 == 1 else "s") if h >= 24 else "up %d h %d min" % (h, d["up"] // 60 % 60), font=font(400, 13), fill=DIM, anchor="mm")
        return im

    def draw_gauge(self, t):
        """One big needle for the temperature, from 20 to 110 degrees."""
        d, _ = self.follow(t); S = 3; at = lambda v: math.radians(-130 + 260 * (min(110, max(20, v)) - 20) / 90); P = lambda r, a, s=S: ((180 + r * math.sin(a)) * s, (186 - r * math.cos(a)) * s)
        if not hasattr(self, "dial"):
            im = disc((26, 34, 42), (10, 13, 17), 186).resize((N * S, N * S), Image.BICUBIC); q = ImageDraw.Draw(im)
            for i in range(130):
                v = 20 + 90 * i / 130; q.arc([(180 - 164) * S, (186 - 164) * S, (180 + 164) * S, (186 + 164) * S], math.degrees(at(v)) - 90, math.degrees(at(v + 90 / 130)) - 89.4, fill=heat((v - 30) / 60), width=8 * S)
            for v in range(20, 111, 2):
                big = v % 10 == 0; q.line([P(148, at(v)), P(132 if big else 140, at(v))], fill=(230, 236, 240) if big else (96, 110, 122), width=8 if big else 4)
                if v % 20 == 0:
                    x, y = P(114, at(v)); q.text((x, y), str(v), font=font(500, 17 * S), fill=(214, 224, 230), anchor="mm")
            self.dial = im.resize((N, N), Image.LANCZOS)
        im = self.dial.copy(); a = at(20 + (self.val["temp"] - 20) * ease(t / 1.3)); s, c = math.sin(a), math.cos(a); m = Image.new("L", (300 * 2, 300 * 2)); q = ImageDraw.Draw(m); Q = lambda r, w: ((150 + r * s + w * c) * 2, (150 - r * c + w * s) * 2)
        q.polygon([Q(-22, -4.5), Q(-22, 4.5), Q(136, 1.2), Q(136, -1.2)], fill=255); q.ellipse([300 - 24, 300 - 24, 300 + 24, 300 + 24], fill=255); m = m.reduce(2); im.paste((4, 6, 8), (33, 42), m.point(lambda v: v // 2)); im.paste((255, 134, 92), (30, 36), m)
        p = ImageDraw.Draw(im); p.ellipse([174, 180, 186, 192], fill=(24, 30, 37)); p.text((183, 262), "%d\u00b0" % round(self.val["temp"]), font=font(600, 52), fill=WHITE, anchor="mm")
        p.text((180, 300), "CPU %d%%   memory %d%%" % (round(self.val["cpu"]), round(self.val["ram"])), font=font(500, 15), fill=(176, 190, 200), anchor="mm"); p.text((180, 322), "%.1f GHz" % self.val["ghz"], font=font(400, 13), fill=DIM, anchor="mm")
        return im

    def draw_history(self, t):
        """The last five minutes as three curves."""
        self.follow(t); key = (self.stamp, min(12, int(t * 10)))
        if getattr(self, "hkey", None) != key:
            self.hkey = key; S = 2; im = disc((20, 27, 35)); past = np.array(self.past or [(0, 0, 0)], "float32"); grow = ease(t / 1.2)
            for i, (name, unit, y0, lo, hi, x0, x1, col) in enumerate((("CPU", "%", 118, 0, 100, 52, 308, (58, 206, 214)), ("Temperature", "\u00b0", 208, 30, 95, 26, 334, (255, 134, 92)), ("Memory", "%", 298, 0, 100, 62, 298, (150, 160, 250)))):
                v = past[:, i]; n = len(v); xs = np.linspace(x1 - (x1 - x0) * min(1, max(.02, (n - 1) / 149)), x1, max(2, n)); v = np.repeat(v, 2) if n < 2 else v
                if n > 6:
                    v = np.convolve(np.pad(v, 2, "edge"), np.ones(5) / 5, "valid")
                y = y0 - np.clip((v - lo) / (hi - lo), 0, 1) * 44 * grow; m = Image.new("L", (N * S, 64 * S)); q = ImageDraw.Draw(m); pts = [(x * S, (b - y0 + 56) * S) for x, b in zip(xs, y)]
                q.polygon(pts + [(x1 * S, 56 * S), (pts[0][0], 56 * S)], fill=60); q.line(pts, fill=255, width=5, joint="curve"); q.ellipse([pts[-1][0] - 8, pts[-1][1] - 8, pts[-1][0] + 8, pts[-1][1] + 8], fill=255); im.paste(col, (0, y0 - 56), m.reduce(S))
                p = ImageDraw.Draw(im); p.line([(x0, y0), (x1, y0)], fill=(44, 55, 65)); p.text((x0 + (22 if i == 0 else 8), y0 - 62), name, font=font(500, 15), fill=(176, 190, 200), anchor="lm"); p.text((x1 - (22 if i == 0 else 8), y0 - 62), "%d%s" % (round(past[-1, i]), unit), font=font(600, 21), fill=WHITE, anchor="rm")
            self.him = im
        return self.him.copy()
