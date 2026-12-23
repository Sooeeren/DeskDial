"""Live load of the desktop PC. pc_stats_sender.py on the PC sends it over the local network."""
import json, math, socket, threading, time
import numpy as np
from PIL import Image, ImageDraw
from base import N, TAU, WHITE, ease, fit, font, mix

PORT, CELLS = 45360, 9
BG, OFF = (10, 13, 17), (25, 31, 38)
STOPS = [(0, (58, 206, 214)), (.45, (92, 224, 148)), (.7, (255, 206, 92)), (1, (255, 82, 70))]


def heat(f):
    for (a, ca), (b, cb) in zip(STOPS, STOPS[1:]):
        if f <= b:
            return mix(ca, cb, max(0, f - a) / (b - a))
    return STOPS[-1][1]


class PcStats:
    def __init__(self, cfg):
        self.seconds = max(5, float(cfg.get("seconds", 15)))
        self.data, self.stamp, self.level, self.n = None, 0, None, 0
        self.val = dict.fromkeys(("cpu", "gpu", "temp", "ram", "watt"), 0.0)
        self.last = 0
        threading.Thread(target=self.listen, daemon=True).start()

    def prepare(self, seconds):
        pass

    def ready(self):
        return self.data is not None and time.monotonic() - self.stamp < 6  # skipped while the PC is off

    def listen(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("0.0.0.0", PORT))
        num = lambda v, top: min(top, max(0.0, float(v or 0)))
        while True:
            try:
                d = json.loads(s.recv(4096))
                cores = [num(v, 100) for v in d["cores"]][:64]
                if cores:
                    self.data = dict(cores=cores, **{k: num(d.get(k), 2000 if k == "watt" else 150) for k in self.val}, gpu_ok=bool(d.get("gpu_ok")))
                    self.stamp = time.monotonic()
            except Exception:
                pass

    def art(self, n):
        self.n, self.level = n, np.zeros(n + 1)
        S = 4; W = N * S; yy, xx = (np.mgrid[0:W, 0:W].astype("float32") + .5) / S - 180
        rad, turn = np.hypot(xx, yy), np.arctan2(xx, -yy) / TAU % 1
        k = turn * n; col = np.floor(k); off = (k - col - .5) / n * TAU * rad  # px from the middle of the column
        half = math.pi * rad / n - 1.7
        r0, step = 116, 7.0
        c = (rad - r0) / step; cell = np.floor(c)
        inside = np.clip((half - np.abs(off)) * S + .5, 0, 1) * np.clip((np.minimum(c - cell, 1 - c + cell) * step - .85) * S + .5, 0, 1) * (cell >= 0) * (cell < CELLS)
        down = lambda a: a.reshape(N, S, N, S).mean((1, 3))
        self.mask = down(inside)
        self.col = np.clip(col.reshape(N, S, N, S)[:, S // 2, :, S // 2], 0, n - 1).astype("int32"); cl = np.clip(cell.reshape(N, S, N, S)[:, S // 2, :, S // 2], 0, CELLS - 1)
        self.cell = cl.astype("float32")
        lut = np.array([heat(i / (CELLS - 1)) for i in range(CELLS)], "float32")
        self.on = (lut[cl.astype("int32")] - np.array(OFF)) * self.mask[..., None]
        base = np.array(BG, "float32") + (np.array(OFF) - np.array(BG)) * self.mask[..., None]
        base += np.array([10, 14, 18]) * np.clip(1 - rad.reshape(N, S, N, S)[:, 0, :, 0] / 112, 0, 1)[..., None]
        self.base = base.astype("float32"); self.on = self.on.astype("float32"); self.mask = None

    def frame(self, t):
        d = self.data or dict(cores=[0] * 16, gpu_ok=False, **self.val)
        if len(d["cores"]) != self.n:
            self.art(len(d["cores"]))
        dt = min(.2, max(0, t - self.last)) if t > self.last else 0; self.last = t
        want = np.array(d["cores"]) / 100 * CELLS * ease(t / .9)
        lv = self.level[:self.n]; up = want > lv
        lv += (want - lv) * np.where(up, 1 - math.exp(-dt * 9), 1 - math.exp(-dt * 4))
        for k in self.val:
            self.val[k] += (d[k] - self.val[k]) * (1 - math.exp(-dt * 6))
        a = self.base + self.on * np.clip(lv.astype("float32")[self.col] - self.cell, 0, 1)[..., None]
        im = Image.fromarray(a.astype("uint8"))
        S = 2; ring = Image.new("L", (220 * S, 220 * S)); q = ImageDraw.Draw(ring); box = [4 * S, 4 * S, 216 * S, 216 * S]
        g = self.val["gpu"] / 100 * ease(t / 1.2)
        q.arc(box, 135, 405, fill=255, width=6 * S); im.paste((30, 38, 46), (70, 70), ring.reduce(S))
        if g > .01:
            q.rectangle([0, 0, 440, 440], fill=0); q.arc(box, 135, 135 + 270 * g, fill=255, width=6 * S)
            im.paste(heat(g), (70, 70), ring.reduce(S))
        p = ImageDraw.Draw(im); dim = (134, 150, 162)
        p.text((180, 110), "CPU", font=font(500, 15), fill=dim, anchor="mm")
        s = str(round(self.val["cpu"])); f, u = font(500, 68), font(400, 26); w = p.textlength(s, font=f); x = 180 - (w + 24) / 2
        p.text((x, 174), s, font=f, fill=WHITE, anchor="ls"); p.text((x + w + 4, 174), "%", font=u, fill=dim, anchor="ls")
        cols = [("RAM", "%d%%" % round(self.val["ram"]))]
        if d["gpu_ok"]:
            cols = [("GPU", "%d%%" % round(self.val["gpu"])), ("temp", "%d°" % round(self.val["temp"]))] + cols
        for (name, v), x in zip(cols, (126, 180, 234) if len(cols) == 3 else (180,)):
            p.text((x, 206), v, font=font(600, 21), fill=heat((self.val["temp"] - 30) / 55) if name == "temp" else WHITE, anchor="mm"); p.text((x, 226), name, font=font(400, 13), fill=dim, anchor="mm")
        if d["gpu_ok"]:
            p.text((180, 256), "%d W" % round(self.val["watt"]), font=font(500, 16), fill=dim, anchor="mm")
        return im
