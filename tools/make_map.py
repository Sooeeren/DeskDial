#!/usr/bin/env python3
"""Draws the relief map behind the planes screen for any place.

    python tools/make_map.py 48.306 14.286 --river Donau=4.4 --river Enns=2.3

Downloads rivers, motorways and towns from OpenStreetMap (Overpass) and terrain tiles, keeps them in
tools/data/, and writes board/assets/map.png and map.json. Then put the same lat, lon and radius_km into
board/frames/06-planes.live. Needs numpy and Pillow. The Overpass server is often busy: just try again.
"""
import argparse, collections, json, math, os, time, urllib.parse, urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "board", "assets")
AGENT = {"User-Agent": "round-display map tool (hobby desk display)"}
N, S, CX, CY, R, ZOOM = 360, 4, 180, 128, 116, 10   # must match board/screens/flights.py
HEIGHTS = [(0, (25, 40, 50)), (320, (29, 47, 55)), (500, (38, 58, 62)), (800, (52, 73, 74)), (1200, (84, 101, 102)), (1800, (150, 163, 168)), (3000, (214, 222, 226))]


def fetch(url, data=None, timeout=90):
    return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=AGENT), timeout=timeout).read()


def overpass(query):
    for wait in (5, 15, 30, 0):
        try:
            return json.loads(fetch("https://overpass-api.de/api/interpreter", urllib.parse.urlencode({"data": query}).encode()))["elements"]
        except (OSError, ValueError) as e:
            print("  Overpass:", e)
            if wait:
                time.sleep(wait)
    raise SystemExit("The map server did not answer, please try again later.")


def features(lat, lon, km, folder):
    path = os.path.join(folder, "features.json")
    if not os.path.exists(path):
        print("Downloading rivers, roads and towns")
        area = "(around:%d,%f,%f)" % (km * 1600, lat, lon); kx = 111.32 * math.cos(math.radians(lat))
        P = lambda g: [(round((p["lon"] - lon) * kx, 3), round((lat - p["lat"]) * 110.57, 3)) for p in g]
        out = {"river": [], "road": [], "town": [], "water": []}
        for e in overpass('[out:json][timeout:60];(way[waterway=river]%s;way[highway=motorway]%s;node[place~"^(city|town)$"]%s;way[natural=water]%s(if:length()>1500););out geom;' % ((area,) * 4)):
            t = e.get("tags", {})
            if e["type"] == "node":
                out["town"].append([t.get("name", ""), int("0" + "".join(c for c in t.get("population", "") if c.isdigit())) or 2000, *P([e])[0]])
            else:
                kind = "river" if "waterway" in t else "road" if "highway" in t else "water"; out[kind].append([t.get("name", ""), P(e["geometry"])])
        with open(path, "w", encoding="utf8") as f:
            json.dump(out, f, ensure_ascii=False)
    with open(path, encoding="utf8") as f:
        return json.load(f)


def terrain(lat, lon, X, Y, folder):
    """Height above the sea for every point, from terrain tiles."""
    n = 2 ** ZOOM; lons = lon + X / (111.32 * math.cos(math.radians(lat))); la = np.radians(lat - Y / 110.57)
    tx, ty = (lons + 180) / 360 * n, (1 - np.log(np.tan(la) + 1 / np.cos(la)) / math.pi) / 2 * n
    x0, y0 = int(tx.min()), int(ty.min()); w, h = int(tx.max()) - x0 + 1, int(ty.max()) - y0 + 1
    print("Terrain: %d tiles" % (w * h)); grid = np.zeros((h * 256, w * 256), "float32")
    for i in range(w):
        for j in range(h):
            p = os.path.join(folder, "t_%d_%d.png" % (x0 + i, y0 + j))
            if not os.path.exists(p):
                data = fetch("https://s3.amazonaws.com/elevation-tiles-prod/terrarium/%d/%d/%d.png" % (ZOOM, x0 + i, y0 + j))
                with open(p, "wb") as f:
                    f.write(data)
            a = np.asarray(Image.open(p).convert("RGB")).astype("float32"); grid[j * 256:j * 256 + 256, i * 256:i * 256 + 256] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
    u, v = np.clip((tx - x0) * 256 - .5, 0, w * 256 - 1.01), np.clip((ty - y0) * 256 - .5, 0, h * 256 - 1.01); i, j = u.astype(int), v.astype(int); f, g = u - i, v - j
    z = (grid[j, i] * (1 - f) + grid[j, i + 1] * f) * (1 - g) + (grid[j + 1, i] * (1 - f) + grid[j + 1, i + 1] * f) * g
    k = np.exp(-(np.arange(-9, 10) / 3.0) ** 2 / 2); k /= k.sum()
    for axis in (0, 1):
        z = np.apply_along_axis(lambda r: np.convolve(np.pad(r, 9, "edge"), k, "valid"), axis, z)
    return z


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("lat", type=float); a.add_argument("lon", type=float); a.add_argument("--radius", type=float, default=30, help="km, the outer ring (default 30)")
    a.add_argument("--river", action="append", default=[], metavar="NAME=WIDTH", help="draw this river this wide in pixels"); a.add_argument("--labels", type=int, default=6); a.add_argument("--out", default=ASSETS)
    a = a.parse_args(); km, k, W = a.radius, R / a.radius, N * S
    folder = os.path.join(ROOT, "tools", "data", "%.3f_%.3f_%g" % (a.lat, a.lon, km)); os.makedirs(folder, exist_ok=True)
    m = features(a.lat, a.lon, km, folder); yy, xx = np.mgrid[0:W, 0:W].astype("float32"); Z = terrain(a.lat, a.lon, (xx / S - CX) / k, (yy / S - CY) / k, folder)
    # relief, lit from the north-west with a little fill light
    gy, gx = np.gradient(Z, 1000 / k / S); ex = 2.6; nz = 1 / np.sqrt(1 + (gx * ex) ** 2 + (gy * ex) ** 2); shade, flat = 0, 0
    for az, al, part in ((315, 42, .7), (20, 50, .3)):
        az, al = math.radians(az), math.radians(al); shade = shade + part * np.clip((-gx * ex * math.sin(az) + gy * ex * math.cos(az)) * nz * math.cos(al) + nz * math.sin(al), 0, 1); flat += part * math.sin(al)
    c = np.stack([np.interp(Z, [h for h, _ in HEIGHTS], [q[i] for _, q in HEIGHTS]) for i in range(3)], -1) * (np.clip(shade / flat, .25, 1.9)[..., None] ** 1.5 * 1.12)
    F = lambda p: [((CX + x * k) * S, (CY + y * k) * S) for x, y in p]
    glow = Image.new("L", (W, W)); d = ImageDraw.Draw(glow)
    for name, people, x, y in m["town"]:
        r = (1 + (people / 9000) ** .5 * .95) * k * S * .55; X, Y = F([(x, y)])[0]; d.ellipse([X - r, Y - r, X + r, Y + r], fill=int(255 * min(1, .35 + people / 90000)))
    c = c + np.asarray(glow.filter(ImageFilter.GaussianBlur(13))).astype("float32")[..., None] / 255 * np.array([96, 68, 38]); im = Image.fromarray(np.clip(c, 0, 255).astype("uint8"))
    wide = {n: float(w) for n, w in (r.rsplit("=", 1) for r in a.river)}
    if not wide:  # otherwise the three longest rivers in view
        length = collections.Counter()
        for name, p in m["river"]:
            length[name] += sum(math.dist(q, r) for q, r in zip(p, p[1:])) if name else 0
        wide = {n: w for (n, _), w in zip(length.most_common(3), (3.4, 2.3, 1.7))}
    lay = Image.new("L", (W, W)); d = ImageDraw.Draw(lay)
    for name, p in sorted(m["river"], key=lambda r: r[0] in wide):
        q, w, v = F(p), wide.get(name, .6) * S, 255 if name in wide else 110; d.line(q, fill=v, width=round(w), joint="curve")
        for x, y in q if name in wide else ():
            d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=v)
    for _, p in m["water"]:
        if len(p) > 2:
            d.polygon(F(p), fill=255)
    im.paste((70, 138, 172), (0, 0), lay); lay = Image.new("L", (W, W)); d = ImageDraw.Draw(lay)
    for _, p in m["road"]:
        d.line(F(p), fill=150, width=4, joint="curve")
    im.paste((214, 170, 120), (0, 0), lay)
    # rings, then darker towards the bottom where the flight details sit
    d = ImageDraw.Draw(im, "RGBA")
    for r in (R * 2 / 3, R):
        d.ellipse([(CX - r) * S, (CY - r) * S, (CX + r) * S, (CY + r) * S], outline=(255, 255, 255, 38), width=4)
    v = np.clip((yy / S - 206) / 50, 0, 1); v = (v * v * (3 - 2 * v))[..., None]; im = Image.fromarray((np.asarray(im) * (1 - v) + np.array([13, 22, 29]) * v).astype("uint8")); taken = []
    for name, people, x, y in sorted(m["town"], key=lambda t: -t[1]):
        x, y = CX + x * k, CY + y * k; size = 15 if people > 100000 else 13 if people > 30000 else 12; font = ImageFont.truetype(os.path.join(ASSETS, "Outfit-500.ttf"), size * S); y += 13 if people > 100000 else 0; w = font.getlength(name) / S / 2 + 5
        if len(taken) >= a.labels or math.hypot(x - 180, y - 180) + w > 172 or y > 205 or any(abs(x - q[0]) < w + q[2] and abs(y - q[1]) < 17 for q in taken):
            continue
        taken.append((x, y, w)); sh = Image.new("L", (W, W)); ImageDraw.Draw(sh).text((x * S, y * S), name, font=font, fill=190, anchor="mm", stroke_width=6); im.paste((10, 18, 24), (0, 0), sh.filter(ImageFilter.GaussianBlur(7))); ImageDraw.Draw(im).text((x * S, y * S), name, font=font, fill=(222, 230, 234), anchor="mm")
    im.resize((N, N), Image.LANCZOS).save(os.path.join(a.out, "map.png"))
    with open(os.path.join(a.out, "map.json"), "w") as f:
        json.dump({"lat": a.lat, "lon": a.lon, "radius_km": km}, f)
    print("Saved map.png and map.json in", a.out)


if __name__ == "__main__":
    main()
