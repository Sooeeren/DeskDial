#!/usr/bin/env python3
"""Records the screens that are drawn in JavaScript (preview/index.html) into board/frames/*.anim.

    pip install playwright numpy && playwright install chromium
    python tools/render_anims.py                 all of them
    python tools/render_anims.py fishbowl@black  only one

File format: b"RND1", fps (u16), number of frames (u32), offsets (u32 for each frame, plus the end), then for each frame
the changed x range of 30 bands of 12 rows (two u16 each) and the zlib-compressed changed pixels as big-endian RGB565.
"""
import base64, functools, http.server, os, struct, sys, threading, zlib
import numpy as np
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N, BAND = 360, 12
# id: name in the preview, position in the loop, pictures per second (fewer keep the big ones small)
WANT = {"pixel-desk": ("Pixel desk", "02", 25), "fishbowl": ("Cat and fishbowl", "08", 15), "now-playing": ("Now playing", "09", 20), "claude-usage": ("Claude usage", "10", 25)}
GRAB = """([i, t, look]) => { frame(i, t, look); const d = document.getElementById('c').getContext('2d').getImageData(0, 0, 360, 360).data;
let s = ''; for (let k = 0; k < d.length; k += 32768) s += String.fromCharCode(...d.subarray(k, k + 32768)); return btoa(s) }"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    only = sys.argv[1:]; y, x = np.mgrid[0:N, 0:N] - 179.5; rad = np.hypot(x, y)
    ease = lambda v: min(1, max(0, v)) ** 2 * (3 - 2 * min(1, max(0, v)))
    site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=os.path.join(ROOT, "preview")))
    threading.Thread(target=site.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        page = p.chromium.launch().new_page(); page.goto("http://127.0.0.1:%d/" % site.server_port); page.wait_for_timeout(3000)
        titles = page.eval_on_selector_all("#thumbs span", "e => e.map(x => x.textContent)"); page.click("#play")
        jobs = [(name, k, style) for name, w in WANT.items() for k, style in enumerate(page.evaluate("i => screens()[i][2]", titles.index(w[0]))) if not only or name in only or name + "@" + style in only]
        for name, look, style in jobs:
            title, number, FPS = WANT[name]; index = titles.index(title); seconds = page.evaluate("i => screens()[i][1]", index); frames, last, out = int(seconds * FPS), None, []
            for k in range(frames):
                a = np.frombuffer(base64.b64decode(page.evaluate(GRAB, [index, k / FPS, look])), "u1").reshape(N, N, 4).astype("float32"); c = a[..., :3] * a[..., 3:] / 255
                q = max(1 - ease(k / FPS / .35), ease((k / FPS - seconds + .35) / .35))  # the iris between two screens
                f = np.clip(rad - 256 * (1 - q) + .5, 0, 1)[..., None] * (q > 0); c = c * (1 - f) + np.array([21, 18, 31]) * f; c[rad > 180.5] = 0; c = np.rint(c * np.array([31, 63, 31]) / 255).astype("uint16")
                a = (c[..., 0] << 11 | c[..., 1] << 5 | c[..., 2]).astype(">u2"); bands, data = [], []
                for top in range(0, N, BAND):
                    now = a[top:top + BAND]; hit = np.arange(N) if last is None else np.flatnonzero((now != last[top:top + BAND]).any(0)); x0, x1 = (int(hit[0]), int(hit[-1]) + 1) if len(hit) else (0, 0)
                    bands += [x0, x1]; data.append(now[:, x0:x1].tobytes())
                out.append(struct.pack("<60H", *bands) + zlib.compress(b"".join(data), 9)); last = a
            at = [10 + 4 * (frames + 1)]
            for o in out:
                at.append(at[-1] + len(o))
            path = os.path.join(ROOT, "board", "frames", "%s-%s@%s.anim" % (number, name, style))
            with open(path, "wb") as f:
                f.write(b"RND1" + struct.pack("<HI", FPS, frames) + struct.pack("<%dI" % len(at), *at) + b"".join(out))
            print("%s: %d frames, %.1f MB" % (path, frames, at[-1] / 1e6))


if __name__ == "__main__":
    main()
