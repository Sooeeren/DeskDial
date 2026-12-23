"""Next departures from one station, with delays, from the public OeBB departure board."""
import html, json, math, re, urllib.parse
from datetime import datetime, timedelta
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from base import N, TAU, WHITE, Flaps, Screen, arc, clean, disc, ease, fit, font, get, mix, now

AMBER, RED, SOFT = (255, 196, 84), (255, 108, 92), (168, 186, 204)
GROUND = 332


def short(s):
    s = clean(html.unescape(s), 60).replace("Hauptbahnhof", "Hbf").replace(" Bahnhof", "").replace("(Oberbayern)", "")
    return re.sub(r"\s+", " ", s.replace("Wien Westbahnhof", "Wien West").replace("Budapest-Keleti", "Budapest")).strip()


def flat(s):
    """Capitals as they were on the old boards, without accents."""
    import unicodedata
    s = s.upper().replace("\u00c4", "AE").replace("\u00d6", "OE").replace("\u00dc", "UE").replace("\u00df", "SS").replace("/", " ").replace("-", " ").replace(".", "")
    return "".join(c for c in unicodedata.normalize("NFKD", s) if c.isalnum() or c == " ")


class Trains(Screen):
    STYLES = (('journey', 'Evening train'), ('flaps', 'Split-flap board'), ('count', 'Big countdown'))
    every, keep = 25, 900

    def setup(self):
        self.art()
        self.cache = {}

    def fetch(self):
        q = urllib.parse.urlencode(dict(L="vs_scotty.vs_liveticker", evaId=int(self.cfg["station"]), boardType="dep", productsFilter="1011110000011", dirInput="",
                                        tickerID="dep", start="yes", eqstops="false", showJourneys="14", additionalTime="0", outputMode="tickerDataOnly"))
        text = get("https://fahrplan.oebb.at/bin/stboard.exe/dn?" + q)
        rows = []
        for j in json.loads(text[text.index("{"):text.rindex("}") + 1])["journey"]:
            plan = datetime.strptime(j["da"] + " " + j["ti"], "%d.%m.%Y %H:%M"); real, gone = plan, False
            rt = j.get("rt") or {}
            if rt.get("status"):
                gone = "ausfall" in str(rt["status"]).lower() or "cancel" in str(rt["status"]).lower()
            if rt.get("dlt"):
                real = datetime.strptime((rt.get("dld") or j["da"]) + " " + rt["dlt"], "%d.%m.%Y %H:%M")
            track = re.match(r"\d+", str(j.get("tr") or ""))
            rows.append(dict(line=clean(j["pr"], 9), to=short(j.get("st") or j.get("lastStop")), plan=plan, real=real, gone=gone, track=track[0] if track else ""))
        return sorted(rows, key=lambda r: r["real"])

    def art(self):
        S = 4
        y = np.linspace(0, 1, N)[:, None]
        cols = [(13, 20, 42), (24, 38, 74), (66, 72, 116), (182, 112, 112)]
        g = np.concatenate([np.interp(y, [0, .55, .8, .93], [c[i] for c in cols]) for i in range(3)], 1)
        im = Image.fromarray(np.repeat(g[:, None], N, 1).astype("uint8")).resize((N * S, N * S)); d = ImageDraw.Draw(im)
        for base, amp, f, c in ((292, 13, 41, (54, 58, 96)), (304, 9, 23, (36, 42, 74))):
            d.polygon([(0, N * S)] + [(x * S, (base - amp * math.sin(x / f + base) - amp * .5 * math.sin(x / f * 2.3)) * S) for x in range(0, N + 4, 3)] + [(N * S, N * S)], fill=c)
        d.rectangle([0, GROUND * S, N * S, N * S], fill=(17, 21, 36))
        for x in range(-6, N, 13):
            d.rectangle([x * S, (GROUND + 3.5) * S, (x + 7) * S, (GROUND + 6) * S], fill=(48, 46, 58))
        d.rectangle([0, GROUND * S, N * S, (GROUND + 2) * S], fill=(150, 160, 178))
        for x in (64, 180, 296):  # overhead line
            d.rectangle([(x - 1) * S, 262 * S, (x + 1) * S, GROUND * S], fill=(28, 34, 58)); d.line([(x * S, 266 * S), ((x + 14) * S, 270 * S)], fill=(28, 34, 58), width=6)
        d.line([(0, 270 * S), (N * S, 270 * S)], fill=(28, 34, 58), width=3)
        self.bg = im.resize((N, N), Image.LANCZOS)
        # the train: a pointed nose at each end, two cars between
        L, H = 470, 46; tr = Image.new("RGBA", (L * S, H * S), (0, 0, 0, 0)); d = ImageDraw.Draw(tr)
        top, bot = 6, 38
        nose = [(0, 33), (3, 27), (14, 19), (30, 10), (46, top)]
        body = nose + [(L - x, yy) for x, yy in nose[::-1]] + [(L - 2, bot), (2, bot)]
        d.polygon([(x * S, yy * S) for x, yy in body], fill=(196, 30, 44))
        d.polygon([(x * S, yy * S) for x, yy in [(3, 27), (14, 19), (22, 14.6), (L - 22, 14.6), (L - 14, 19), (L - 3, 27)]], fill=(142, 18, 34))
        d.polygon([(x * S, yy * S) for x, yy in [(1, 31), (L - 1, 31), (L, 33), (L - 2, bot), (2, bot), (0, 33)]], fill=(58, 62, 78))
        for a, b in ((0, 1), (1, -1)):
            X = lambda x: (L * a + b * x) * S
            d.polygon([(X(15), 20 * S), (X(28), 12.6 * S), (X(38), 12.6 * S), (X(33), 20 * S)], fill=(20, 24, 40))
            d.ellipse([min(X(4), X(9)), 25.5 * S, max(X(4), X(9)), 29 * S], fill=(255, 246, 214))
        for k in range(28):
            x = 47 + k * 13.6
            if k % 7 == 3:
                d.rounded_rectangle([x * S, 13 * S, (x + 9) * S, 35 * S], 5, fill=(160, 22, 38), outline=(96, 10, 24), width=3); d.rectangle([(x + 2) * S, 16 * S, (x + 7) * S, 25 * S], fill=(255, 226, 160))
            else:
                d.rounded_rectangle([x * S, 16.4 * S, (x + 10.4) * S, 25 * S], 6, fill=(255, 218, 142) if k % 5 else (118, 98, 96))
        for x in (156, 313):
            d.rectangle([x * S, top * S, (x + 2.4) * S, bot * S], fill=(34, 36, 50))
        for x in (30, 48, 128, 172, 298, 342, 422, 440):
            d.ellipse([(x - 4.4) * S, 35 * S, (x + 4.4) * S, 44 * S], fill=(24, 26, 38)); d.ellipse([(x - 1.8) * S, 37.6 * S, (x + 1.8) * S, 41.4 * S], fill=(104, 110, 126))
        d.line([(228 * S, top * S), (236 * S, 1 * S), (244 * S, top * S)], fill=(40, 44, 62), width=5)
        tr = tr.resize((L, H), Image.LANCZOS)
        self.train, self.train_a = tr.convert("RGB"), tr.getchannel("A")

    def rows(self):
        n = now()
        return [r for r in self.data if not r["gone"] and r["real"] > n - timedelta(seconds=20)][:4], n

    def ready(self):
        return super().ready() and bool(self.rows()[0])

    def card(self, rows, n):
        mins = [max(0, math.ceil((r["real"] - n).total_seconds() / 60)) for r in rows]
        key = tuple((r["line"], r["to"], r["real"], m) for r, m in zip(rows, mins))
        if self.cache.get("key") == key:
            return self.cache["im"]
        im = Image.new("RGBA", (N, N), (255, 255, 255, 0)); d = ImageDraw.Draw(im)
        r, m = rows[0], mins[0]
        d.text((180, 34), clean(self.cfg.get("name", ""), 20), font=font(500, 16), fill=SOFT + (255,), anchor="mm")
        fit(d, r["to"], 180, 64, 600, 29, 19, 250, WHITE + (255,))
        if m == 0:
            fit(d, "now", 180, 118, 500, 66, 40, 200, AMBER + (255,))
        else:
            s = str(m); big, unit = font(500, 74), font(400, 25); a, b = d.textlength(s, font=big), d.textlength("min", font=unit); x = 180 - (a + b + 7) / 2
            d.text((x, 144), s, font=big, fill=AMBER + (255,), anchor="ls"); d.text((x + a + 7, 144), "min", font=unit, fill=AMBER + (255,), anchor="ls")
        late = round((r["real"] - r["plan"]).total_seconds() / 60)
        bits = [(r["line"], WHITE)] + ([("platform " + r["track"], WHITE)] if r["track"] else []) + ([("%d min late" % late, RED)] if late > 0 else [])
        f = font(500, 16); w = sum(d.textlength(s, font=f) for s, _ in bits) + 16 * (len(bits) - 1); x = 180 - w / 2
        for i, (s, c) in enumerate(bits):
            d.text((x, 171), s, font=f, fill=c + (255,), anchor="lm"); x += d.textlength(s, font=f) + 16
            if i < len(bits) - 1:
                d.ellipse([x - 9.5, 169.5, x - 6.5, 172.5], fill=SOFT + (255,))
        for i, (q, k) in enumerate(list(zip(rows, mins))[1:4]):
            y = 203 + i * 24; c = WHITE if i < 2 else (220, 226, 234)
            d.text((44 + i * 4, y), q["line"], font=font(500, 15), fill=SOFT + (255,), anchor="lm")
            fit(d, q["to"], 116, y, 500, 16, 13, 150, c + (255,), "lm")
            d.text((316 - i * 4, y), "%d min" % k if k else "now", font=font(500, 16), fill=(RED if q["real"] > q["plan"] else AMBER) + (255,), anchor="rm")
        self.cache = dict(key=key, im=(im.convert("RGB"), im.getchannel("A")))
        return self.cache["im"]

    def draw_journey(self, t):
        im = self.bg.copy()
        # rolls in, waits, leaves
        L = self.train.width; stop = 180 - L // 2; end = self.seconds
        x = stop + (1 - min(1, t / 4.2)) ** 2.4 * 700 if t < 4.2 else stop - max(0, t - end + 5) ** 2.3 * 17
        y = GROUND - 43
        light = Image.new("L", (N, 14), 0); ImageDraw.Draw(light).ellipse([x + 20, 2, x + L - 20, 11], fill=90)
        im.paste((255, 206, 130), (0, GROUND + 2), light.filter(ImageFilter.GaussianBlur(3)))
        im.paste(self.train, (int(round(x)), y), self.train_a)
        rows, n = self.rows()
        if rows:
            rgb, a = self.card(rows, n); im.paste(rgb, (0, 0), a)
            left = (rows[0]["real"] - n).total_seconds() / 60
            S = 2; ring = Image.new("L", (N * S, N * S)); d = ImageDraw.Draw(ring); f = min(1, max(0, left / 15)) * ease(t / 1.2)
            box = [5 * S, 5 * S, (N - 5) * S, (N - 5) * S]
            d.arc(box, -90, 270, fill=34, width=5 * S); d.arc(box, -90, -90 + 360 * f, fill=255, width=5 * S)
            im.paste(RED if left < 3 else AMBER, (0, 0), ring.reduce(S))
        return im

    def draw_flaps(self, t):
        """The rattling board that used to hang in every big station."""
        if not hasattr(self, "small"):
            self.small, self.turned, self.was = Flaps(14, 25, 17), {}, {}; self.fbg = disc((26, 30, 35), (13, 15, 18))
        if t < .1:
            self.was = {}
        im = self.fbg.copy(); d = ImageDraw.Draw(im); n = now(); rows = [r for r in self.data if not r["gone"] and r["real"] > n - timedelta(seconds=20)][:6]
        d.text((180, 42), clean(self.cfg.get("name", ""), 20), font=font(600, 22), fill=WHITE, anchor="mm"); d.text((180, 66), n.strftime("%H:%M"), font=font(500, 16), fill=AMBER, anchor="mm")
        for i in range(6):
            r = rows[i] if i < len(rows) else None; y = 88 + i * 32; late = bool(r) and r["real"] > r["plan"]
            parts = ((36, "%-4s" % (r["plan"].strftime("%H%M") if r else ""), None), (99, "%-13s" % flat(r["to"] if r else "")[:13], None), (288, "%2d" % min(99, max(0, math.ceil((r["real"] - n).total_seconds() / 60))) if r else "  ", RED if late else AMBER))
            for j, (x, s, ink) in enumerate(parts):
                k = (i, j)
                if i == 5:  # the last row is shorter, the glass is round
                    s = s if j == 1 else " " * len(s)
                if self.was.get(k) != s:
                    self.turned[k] = t + i * .07 + (.12 if t < .1 else 0); self.was[k] = s
                if i == 5 and j != 1:
                    continue
                self.small.put(im, x, y, s, t - self.turned[k], ink)
        d.text((180, 298), "minutes in red are late" if any(r["real"] > r["plan"] for r in rows) else "all on time", font=font(400, 13), fill=SOFT, anchor="mm")
        return im

    def draw_count(self, t):
        """One train, one number, readable from across the room."""
        rows, n = self.rows()
        if not rows:
            return disc()
        r = rows[0]; left = max(0, (r["real"] - n).total_seconds()); m = math.ceil(left / 60); late = round((r["real"] - r["plan"]).total_seconds() / 60)
        base = {"R": (150, 28, 40), "W": (24, 92, 112), "S": (28, 84, 150), "I": (120, 34, 58), "N": (38, 44, 96)}.get(r["line"][:1], (150, 28, 40)); key = (r["line"], r["to"], m, late, base)
        if getattr(self, "count_key", None) != key:
            self.count_key = key; im = disc(mix(base, (255, 255, 255), .1), mix(base, (0, 0, 0), .34)); d = ImageDraw.Draw(im); pale = mix(base, (255, 255, 255), .72)
            fit(d, r["line"], 180, 60, 600, 24, 16, 200, pale)
            if m:
                d.text((180, 208), str(m), font=font(600, 150), fill=WHITE, anchor="ms"); d.text((180, 226), "minute" if m == 1 else "minutes", font=font(500, 18), fill=pale, anchor="mm")
            else:
                d.text((180, 160), "now", font=font(600, 104), fill=WHITE, anchor="mm")
            fit(d, r["to"], 180, 262, 600, 27, 17, 262); fit(d, ", ".join(v for v in ("platform " + r["track"] if r["track"] else "", "%d min late" % late if late > 0 else "on time") if v), 180, 291, 500, 17, 13, 220, pale); self.count_im = im
        im = self.count_im.copy(); pale = mix(base, (255, 255, 255), .72); arc(im, 170, 8, 0, 360, mix(base, (0, 0, 0), .5)); arc(im, 170, 8, 0, 360 * min(1, left / 900) * ease(t / 1.1), pale)
        return im
