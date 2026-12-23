"""The running 3D print. Bambu Lab printers over their local connection, or Klipper printers through Moonraker."""
import hashlib, json, math, os, socket, ssl, struct, threading, time, urllib.parse
from datetime import timedelta
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from base import ASSETS, N, TAU, WHITE, Styled, arc, clean, disc, ease, fit, font, get, mix, now

BG, CORAL, DIM, SOFT = (11, 15, 20), (255, 134, 92), (134, 150, 162), (188, 202, 209)
LAYERS = 150


class Bambu:
    """Just enough MQTT to read a Bambu printer's status."""
    def __init__(self, host, serial, code, pin):
        ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE  # the printer signs its own certificate
        raw = socket.create_connection((host, 8883), 8); self.s = ctx.wrap_socket(raw, server_hostname=serial); self.s.settimeout(40)
        # so remember it, and refuse to send the code if a different device answers later
        self.print = hashlib.sha256(self.s.getpeercert(True)).hexdigest()
        if pin and pin != self.print:
            self.s.close(); raise PermissionError("a different device answered at this address")
        t = lambda v: struct.pack(">H", len(v)) + v
        self.packet(0x10, t(b"MQTT") + bytes([4, 0xC2]) + struct.pack(">H", 60) + t(b"deskdial") + t(b"bblp") + t(code.encode()))
        kind, body = self.read()
        if kind >> 4 != 2 or body[1]:
            self.s.close(); raise ConnectionRefusedError("the printer did not accept the access code")
        self.packet(0x82, b"\0\1" + t(("device/%s/report" % serial).encode()) + b"\0")
        self.packet(0x30, t(("device/%s/request" % serial).encode()) + b'{"pushing":{"sequence_id":"0","command":"pushall"}}')

    def packet(self, kind, body):
        n, size = len(body), b""
        while True:
            n, b = n >> 7, n & 127; size += bytes([b | (128 if n else 0)])
            if not n:
                break
        self.s.sendall(bytes([kind]) + size + body)

    def exact(self, n):
        out = b""
        while len(out) < n:
            b = self.s.recv(n - len(out))
            if not b:
                raise ConnectionError("connection closed")
            out += b
        return out

    def read(self):
        kind, n, shift = self.exact(1)[0], 0, 0
        while True:
            b = self.exact(1)[0]; n |= (b & 127) << shift; shift += 7
            if b < 128:
                break
        if n > 2000000:
            raise ConnectionError("unexpected data")
        return kind, self.exact(n)

    def report(self):
        """Next status message as a dict, or None for anything else."""
        kind, body = self.read()
        if kind >> 4 != 3:
            return None
        o = 2 + struct.unpack(">H", body[:2])[0] + (2 if kind & 6 else 0)
        return json.loads(body[o:]).get("print")


class Printer(Styled):
    STYLES = (('vase', 'Growing vase'), ('ring', 'Big numbers'), ('blueprint', 'Blueprint'))
    def __init__(self, cfg):
        self.seconds = max(5, float(cfg.get("seconds", 15)))
        self.setup, self.again = {}, threading.Event()
        self.state, self.note, self.stamp = None, "not set up yet", 0
        self.on_finish = lambda name: None
        self.pin = lambda value=None: None  # remembers the printer's certificate, set by the player
        self.maps = np.load(os.path.join(ASSETS, "vase.npz"))["m"]
        self.tinted = None
        yy, xx = np.mgrid[0:N, 0:N].astype("float32") - 179.5
        g = np.clip(1 - np.hypot(xx, yy + 0) / 170, 0, 1)[..., None]
        self.bg = Image.fromarray((np.array(BG) + np.array([14, 19, 25]) * g).astype("uint8"))
        threading.Thread(target=self.loop, daemon=True).start()

    def configure(self, setup):
        if setup != self.setup:
            self.setup = dict(setup); self.state = None; self.note = "connecting"; self.again.set()

    def prepare(self, seconds):
        pass

    def ready(self):
        return bool(self.state and self.state["busy"] and time.monotonic() - self.stamp < 120)

    # ---- data
    def update(self, **new):
        old = self.state; self.state, self.stamp, self.note = new, time.monotonic(), "connected"
        if old and old["busy"] and new["done"] and not old["done"]:
            self.on_finish(new["name"])

    def loop(self):
        while True:
            c = self.setup; self.again.clear()
            try:
                if c.get("kind") == "bambu" and c.get("host") and c.get("serial") and c.get("code"):
                    self.bambu(c)
                elif c.get("kind") == "klipper" and c.get("host"):
                    self.klipper(c)
                else:
                    self.note = "not set up yet"
            except Exception as e:
                self.note = {"timeout": "not reachable, is it switched on?", "OSError": "not reachable, is it switched on?"}.get(type(e).__name__, str(e)[:90])
            self.again.wait(20)

    def bambu(self, c):
        m = Bambu(c["host"], c["serial"], c["code"], self.pin()); self.pin(m.print); known = {}; ping = time.monotonic()
        self.note = "connected"
        try:
            while not self.again.is_set():
                p = m.report()
                if time.monotonic() - ping > 25:
                    m.packet(0xC0, b""); ping = time.monotonic()
                if not isinstance(p, dict):
                    continue
                known.update({k: v for k, v in p.items() if not isinstance(v, dict)})  # later messages only hold what changed
                if isinstance(p.get("ams"), dict):
                    known.setdefault("ams", {}).update(p["ams"])
                if isinstance(p.get("vt_tray"), dict):
                    known["vt_tray"] = p["vt_tray"]
                num = lambda k: float(known.get(k) or 0)
                st = str(known.get("gcode_state") or "")
                if st:
                    self.update(name=clean(known.get("subtask_name") or known.get("gcode_file") or "Print", 60), part=min(1, num("mc_percent") / 100), left=num("mc_remaining_time"),
                                layer=int(num("layer_num")), layers=int(num("total_layer_num")), nozzle=num("nozzle_temper"), bed=num("bed_temper"),
                                busy=st in ("RUNNING", "PAUSE", "PREPARE", "SLICING"), paused=st == "PAUSE", done=st == "FINISH", color=self.filament(known))
        finally:
            m.s.close()

    def filament(self, k):
        try:
            now_ = int((k.get("ams") or {}).get("tray_now", 255))
            tray = k["vt_tray"] if now_ >= 254 else next(t for a in k["ams"]["ams"] if int(a["id"]) == now_ // 4 for t in a["tray"] if int(t["id"]) == now_ % 4)
            c = tray["tray_color"]; return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
        except Exception:
            return CORAL

    def klipper(self, c):
        host = c["host"] if ":" in c["host"] else c["host"] + ":7125"
        while not self.again.is_set():
            s = json.loads(get("http://%s/printer/objects/query?print_stats&display_status&virtual_sdcard&extruder&heater_bed" % host))["result"]["status"]
            p, st = s.get("print_stats", {}), s.get("print_stats", {}).get("state", "")
            part = float(s.get("virtual_sdcard", {}).get("progress") or s.get("display_status", {}).get("progress") or 0); spent = float(p.get("print_duration") or 0)
            info = p.get("info") or {}
            self.update(name=clean(p.get("filename") or "Print", 60), part=1 if st == "complete" else part, left=spent * (1 - part) / part / 60 if part > .02 else 0, layer=int(info.get("current_layer") or 0),
                        layers=int(info.get("total_layer") or 0), nozzle=float(s.get("extruder", {}).get("temperature") or 0), bed=float(s.get("heater_bed", {}).get("temperature") or 0),
                        busy=st in ("printing", "paused"), paused=st == "paused", done=st == "complete", color=CORAL)
            self.again.wait(5)

    # ---- drawing
    def vase(self, t, part, col):
        """The model up to the current layer, turning slowly, in the colour of the filament."""
        fo, fs, bo, bs = self.maps[int(t * 5) % 20]; k = part * LAYERS
        a = np.where(fo <= k, fs, np.where(bo <= k, bs, 0)).astype("float32"); on = ((fo <= k) | (bo <= k)) & ((fo < 255) | (bo < 255))
        f = (a / 190)[..., None]; c = np.array(col, "float32")
        if c.max() < 60:
            c = c + 45  # black filament still needs some light
        rgb = np.where(f < 1, c * f, c + (255 - c) * (f - 1) * 1.6)
        return Image.fromarray(np.clip(rgb, 0, 255).astype("uint8")), Image.fromarray((on * 255).astype("uint8"))

    def draw_vase(self, t):
        im = self.bg.copy(); d = ImageDraw.Draw(im); s = self.state
        if not s:
            im2, a = self.vase(t, 1, (70, 84, 96)); im.paste(im2, (95, 50), a)
            fit(d, "3D printer", 180, 250, 600, 24, 18, 260); fit(d, self.note, 180, 278, 400, 16, 12, 250, SOFT)
            fit(d, "set it up on the control page", 180, 302, 400, 14, 12, 220, DIM); return im
        part = s["part"]; q = ease(t / 1.4); show = max(.012, part * q)
        # build plate
        S = 3; o = Image.new("L", (240 * S, 60 * S)); e = ImageDraw.Draw(o); e.ellipse([6 * S, 6 * S, 234 * S, 54 * S], fill=255); im.paste((33, 41, 49), (60, 208), o.resize((240, 60), Image.LANCZOS))
        rgb, a = self.vase(t, show, s["color"]); at = (95, 98); im.paste((6, 9, 12), (at[0] + 6, at[1] + 5), a.filter(ImageFilter.GaussianBlur(4)).point(lambda v: int(v * .5))); im.paste(rgb, at, a)
        if not s["done"]:  # the nozzle follows the current layer
            z = show; r = (.60 + .26 * math.sin(z * 3.6 + .35) - .10 * z) * 62; w = t * (1.1 if s["paused"] else 3.1)
            if s["paused"]:
                w = 1.2
            x, y = at[0] + 85 + r * math.cos(w), at[1] + 144 - z * 2.15 * .9135 * 62 * .86 + r * math.sin(w) * .407
            o = Image.new("RGBA", (60 * S, 70 * S), (0, 0, 0, 0)); e = ImageDraw.Draw(o); cx, b = 30 * S, 58 * S
            e.rounded_rectangle([cx - 13 * S, b - 42 * S, cx + 13 * S, b - 18 * S], 4 * S, fill=(188, 198, 206, 255)); e.rounded_rectangle([cx - 13 * S, b - 42 * S, cx - 4 * S, b - 18 * S], 4 * S, fill=(226, 232, 236, 255)); e.rectangle([cx - 9 * S, b - 18 * S, cx + 9 * S, b - 11 * S], fill=(120, 132, 142, 255))
            e.polygon([(cx - 7 * S, b - 11 * S), (cx + 7 * S, b - 11 * S), (cx + 2 * S, b), (cx - 2 * S, b)], fill=(222, 168, 92, 255)); e.ellipse([cx - 3 * S, b - 2 * S, cx + 3 * S, b + 4 * S], fill=(255, 226, 170, 255))
            o = o.resize((60, 70), Image.LANCZOS); im.paste(o.convert("RGB"), (int(x) - 30, int(y) - 58), o.getchannel("A"))
        ring = Image.new("L", (N * 2, N * 2)); e = ImageDraw.Draw(ring); box = [10, 10, N * 2 - 10, N * 2 - 10]
        e.arc(box, 0, 360, fill=36, width=14); e.arc(box, -90, -90 + 360 * part * q, fill=255, width=14); im.paste((255, 198, 92) if s["paused"] else CORAL, (0, 0), ring.reduce(2))
        s1 = "%d" % round(part * 100 * q); f, u = font(500, 52), font(400, 22); w = d.textlength(s1, font=f); x = 180 - (w + 21) / 2
        d.text((x, 80), s1, font=f, fill=WHITE, anchor="ls"); d.text((x + w + 4, 80), "%", font=u, fill=DIM, anchor="ls")
        h, m = divmod(int(round(s["left"])), 60); left = ("%d h %d min left" % (h, m) if h else "%d min left" % m) if s["left"] else ""
        fit(d, "Paused" if s["paused"] else "Finished" if s["done"] else left or "Preparing", 180, 286, 600, 22, 16, 250)
        fit(d, s["name"], 180, 309, 400, 15, 13, 214, SOFT)
        fit(d, "layer %d of %d" % (s["layer"], s["layers"]) if s["layers"] else "nozzle %d\u00b0, bed %d\u00b0" % (s["nozzle"], s["bed"]), 180, 329, 400, 13, 12, 160, DIM)
        return im

    def words(self, s):
        h, m = divmod(int(round(s["left"])), 60)
        return "Paused" if s["paused"] else "Finished" if s["done"] else ("%d h %d min left" % (h, m) if h else "%d min left" % m) if s["left"] else "Preparing"

    def draw_ring(self, t):
        """Only the numbers, as large as they fit."""
        s = self.state
        if not s:
            return self.draw_vase(t)
        part = s["part"] * ease(t / 1.4); col = s["color"] if max(s["color"]) > 70 else (150, 160, 170); im = disc(mix((11, 15, 20), col, .2)); arc(im, 162, 20, 0, 360, (32, 40, 48)); arc(im, 162, 20, 0, 360 * part, col); d = ImageDraw.Draw(im)
        a = "%d" % round(part * 100); f, u = font(600, 112), font(500, 38); w = d.textlength(a, font=f); x = 180 - (w + 34) / 2; d.text((x, 192), a, font=f, fill=WHITE, anchor="ls"); d.text((x + w + 5, 192), "%", font=u, fill=SOFT, anchor="ls")
        fit(d, self.words(s), 180, 224, 600, 24, 16, 240); fit(d, s["name"], 180, 253, 400, 16, 13, 214, SOFT); fit(d, "layer %d of %d" % (s["layer"], s["layers"]) if s["layers"] else "nozzle %d\u00b0" % s["nozzle"], 180, 96, 500, 16, 13, 180, SOFT)
        return im

    def draw_blueprint(self, t):
        """A technical drawing that is inked in as the print grows."""
        s = self.state
        if not s:
            return self.draw_vase(t)
        if not hasattr(self, "paper"):
            S = 2; im = disc((28, 92, 158), (15, 58, 112), size=230).resize((N * S, N * S)); d = ImageDraw.Draw(im)
            for k in range(0, 361, 12):
                c = (52, 112, 174) if k % 60 == 0 else (30, 88, 150); d.line([(k * S, 0), (k * S, N * S)], fill=c); d.line([(0, k * S), (N * S, k * S)], fill=c)
            self.paper = im.resize((N, N), Image.LANCZOS)
        im = self.paper.copy(); d = ImageDraw.Draw(im); part = s["part"]; k = part * LAYERS * ease(t / 1.6); fo, fs, bo, _ = self.maps[int(t * 4) % 20]; solid = fo < 255; line = solid & (fo % 10 == 0); edge = solid ^ (np.roll(solid, 1, 0) & np.roll(solid, -1, 0) & np.roll(solid, 1, 1) & np.roll(solid, -1, 1) & solid)
        a = np.where(solid & (fo <= k), 46, 0) + np.where(line, np.where(fo <= k, 200, 46), 0) + np.where(edge, np.where(fo <= k, 209, 90), 0); m = Image.fromarray(np.minimum(255, a).astype("uint8")).resize((408, 408), Image.BICUBIC).filter(ImageFilter.GaussianBlur(1)).reduce(2); im.paste((235, 246, 255), (78, 70), m)
        top, bot = 104, 262; y = bot - (bot - top) * part * ease(t / 1.6); ink, warm = (214, 232, 248), (255, 208, 120); d.line([(276, top), (276, bot)], fill=ink); d.line([(270, top), (282, top)], fill=ink); d.line([(270, bot), (282, bot)], fill=ink); d.line([(112, y), (288, y)], fill=warm, width=2); d.polygon([(288, y), (296, y - 5), (296, y + 5)], fill=warm)
        d.text((300, y), "%d%%" % round(part * 100), font=font(600, 20), fill=warm, anchor="lm"); fit(d, s["name"], 180, 46, 600, 18, 13, 220, WHITE); fit(d, "layer %d / %d" % (s["layer"], s["layers"]) if s["layers"] else "in progress", 180, 70, 400, 14, 12, 200, ink); fit(d, self.words(s), 180, 292, 600, 23, 16, 240, WHITE); fit(d, "nozzle %d\u00b0, bed %d\u00b0" % (s["nozzle"], s["bed"]), 180, 318, 400, 14, 12, 180, ink)
        return im
