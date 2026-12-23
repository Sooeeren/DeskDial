#!/usr/bin/env python3
"""Plays the screens in frames/ on a 360x360 GC9B72 panel, in name order, forever.

.live files are settings for screens drawn live, .anim files are recorded animations. A recorded screen can come in
several styles: 02-pixel-desk@snow.anim, 02-pixel-desk@day.anim. A .live file in my/ overrides single values.
Order, styles, night mode and the rest are set on the control page (control.py), port 8080.

Radxa Cubie A5E pins: SCL=36 SDA=40 CS=12 (hardware SPI1), DC=23 RST=24.
Needs the spi1-spidev overlay and the gpio and spidev groups, no root.
With --simulate it runs on any computer without a display; watch it on the control page.
"""
import argparse, concurrent.futures, ctypes, glob, json, mmap, os, signal, struct, sys, time, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
N, BAND, BANDS = 360, 12, 30
sys.path[1:1] = [os.path.join(HERE, "screens"), os.path.join(HERE, "lib")]

try:
    from fcntl import ioctl
except ImportError:  # Windows can only run the simulator
    ioctl = None
HZ = int(os.environ.get("SPI_HZ", 50000000))


class Anim:
    def __init__(self, path):
        with open(path, "rb") as f:
            self.m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        if self.m[:4] != b"RND1":
            raise ValueError(path + ": not an animation file")
        self.fps, self.n = struct.unpack_from("<HI", self.m, 4)
        self.off = struct.unpack_from("<%dI" % (self.n + 1), self.m, 10)

        self.edge = int(self.fps * .36) + 1                     # the recordings open and close with an iris, leave that out
        if self.n < 4 * self.edge:
            self.edge = 0

    def first(self):
        """What the screen looks like when it opens."""
        import numpy as np
        fb = bytearray(N * N * 2)
        for k in range(self.edge + 1):
            self.apply(k, fb, [None] * BANDS)
        return np.frombuffer(fb, ">u2").reshape(N, N).astype("uint16")

    def apply(self, k, fb, dirty):
        """Patch frame k into fb and widen the dirty x range of each band."""
        o = self.off[k]
        b = struct.unpack_from("<60H", self.m, o)
        px = memoryview(zlib.decompress(self.m[o + 120:self.off[k + 1]]))
        p = 0
        for i in range(BANDS):
            x0, x1 = b[2 * i], b[2 * i + 1]
            if x1 <= x0:
                continue
            w = (x1 - x0) * 2
            if w == N * 2:
                s = i * BAND * N * 2
                fb[s:s + w * BAND] = px[p:p + w * BAND]
                p += w * BAND
            else:
                for y in range(i * BAND, (i + 1) * BAND):
                    s = (y * N + x0) * 2
                    fb[s:s + w] = px[p:p + w]
                    p += w
            d = dirty[i]
            dirty[i] = (min(d[0], x0), max(d[1], x1)) if d else (x0, x1)


class Recorded:
    """One recorded screen in all its styles."""
    def __init__(self, name):
        self.title, self.names, self.films, self.style = name[0], name[1], {}, None

    @property
    def styles(self):
        return [(i, self.names.get(i, i.replace("-", " ").capitalize())) for i in self.names if i in self.films] + [(i, i.replace("-", " ").capitalize()) for i in self.films if i not in self.names]

    @property
    def film(self):
        return self.films.get(self.style) or self.films[self.styles[0][0]]


def rects(dirty):
    """Join neighbouring bands when that costs little extra data."""
    out = []
    for i, d in enumerate(dirty):
        if not d:
            continue
        if out and out[-1][3] == i:
            a = out[-1]
            x0, x1 = min(a[0], d[0]), max(a[1], d[1])
            h = i - a[2]
            if (x1 - x0) * (h + 1) - (a[1] - a[0]) * h - (d[1] - d[0]) < 40:
                out[-1] = (x0, x1, a[2], i + 1)
                continue
        out.append((d[0], d[1], i, i + 1))
    return out


class Panel:
    DC, RST = 1, 2

    def __init__(self):
        from gc9b72_init import INIT
        dev = sorted(glob.glob("/dev/spidev1.*"))
        if not dev:
            sys.exit("no /dev/spidev1.*: the SPI1 overlay is not active, run install.sh and reboot, or use --simulate")
        self.spi = os.open(dev[0], os.O_RDWR | os.O_CLOEXEC)
        ioctl(self.spi, 0x40016B01, b"\x00")                  # mode 0
        ioctl(self.spi, 0x40046B04, struct.pack("I", HZ))
        try:
            with open("/sys/module/spidev/parameters/bufsiz") as f:
                self.chunk = int(f.read())
        except (OSError, ValueError):
            self.chunk = 4096
        chip = os.open("/dev/gpiochip1", os.O_RDWR | os.O_CLOEXEC)
        req = bytearray(592)                                    # struct gpio_v2_line_request
        struct.pack_into("2I", req, 0, 44, 43)
        req[256:264] = b"deskdial"
        struct.pack_into("=QI", req, 288, 1 << 3, 1)            # outputs
        struct.pack_into("=IIQQ", req, 320, 2, 0, 3, 3)         # both start high
        struct.pack_into("I", req, 560, 2)
        ioctl(chip, 0xC250B407, req, True)
        os.close(chip)
        self.gpio = struct.unpack_from("i", req, 588)[0]
        self.pins(0, self.RST); time.sleep(.02)
        self.pins(self.RST, self.RST); time.sleep(.15)
        self.cmd(0x36, b"\x00")
        self.cmd(0x3A, b"\x55")
        for c, data, delay in INIT:
            self.cmd(c, data)
            time.sleep(delay / 1000)
        self.on = False

    def pins(self, bits, mask):
        ioctl(self.gpio, 0xC010B40F, struct.pack("=QQ", bits, mask))

    def send(self, data):
        n = len(data)
        if not n:
            return
        buf = (ctypes.c_char * n).from_buffer(data)
        at = ctypes.addressof(buf)
        for o in range(0, n, self.chunk):
            ioctl(self.spi, 0x40206B00, struct.pack("=QQIIHBBBBBB", at + o, 0, min(self.chunk, n - o), HZ, 0, 8, 0, 0, 0, 0, 0))

    def cmd(self, c, data=b""):
        self.pins(0, self.DC)
        self.send(bytearray([c]))
        self.pins(self.DC, self.DC)
        self.send(data if isinstance(data, bytearray) else bytearray(data))

    def show(self, fb, dirty):
        v, sent = memoryview(fb), 0
        for x0, x1, b0, b1 in rects(dirty):
            y0, y1 = b0 * BAND, b1 * BAND
            self.cmd(0x2A, struct.pack(">HH", x0, x1 - 1))
            self.cmd(0x2B, struct.pack(">HH", y0, y1 - 1))
            if x0 == 0 and x1 == N:
                data = bytearray(v[y0 * N * 2:y1 * N * 2])
            else:
                data = bytearray(b"".join([v[(y * N + x0) * 2:(y * N + x1) * 2] for y in range(y0, y1)]))
            self.cmd(0x2C, data)
            sent += len(data)
        if not self.on:
            self.cmd(0x29)
            self.on = True
        return sent


class Live:
    """A screen drawn on the spot."""
    fps = 25

    def __init__(self, path=None, screen=None):
        import numpy as np
        self.np = np
        cfg, self.title = {}, None
        if path:
            with open(path) as f:
                cfg = json.load(f)
            own = os.path.join(HERE, "my", os.path.basename(path))
            if os.path.exists(own):
                with open(own) as f:
                    cfg.update(json.load(f))
            self.title = cfg.get("title")
        if screen is None:
            kinds = {"flights": "Flights", "weather": "Weather", "github": "GitHub", "trains": "Trains", "boardstats": "BoardStats", "clock": "Clock", "printer": "Printer", "today": "Today"}
            name = cfg.get("screen")
            if name not in kinds:
                raise ValueError(path + ": unknown screen")
            Screen = getattr(__import__(name), kinds[name])
            screen = Screen(cfg)
        self.s = screen
        self.seconds = self.s.seconds
        y, x = np.mgrid[0:N, 0:N]
        self.round = np.hypot(x - 179.5, y - 179.5) > 180
        # a fine fixed pattern hides the steps between the panel's 65,000 colours
        b = np.array([[0]])
        for _ in range(3):
            b = np.block([[4 * b, 4 * b + 2], [4 * b + 3, 4 * b + 1]])
        b = np.tile(b, (N // 8, N // 8)).astype("uint16")
        self.d8, self.d4 = b >> 3, b >> 4

    def draw(self, t, fb, dirty):
        self.plain(self.s.frame(t), fb, dirty)

    def pixels(self, picture):
        """A picture in the panel's colours, cut to the round glass."""
        np = self.np
        a = np.asarray(picture).astype("uint16")
        top, d8, d4 = np.minimum, self.d8, self.d4
        a = (top(a[..., 0] + d8, 255) >> 3) << 11 | (top(a[..., 1] + d4, 255) >> 2) << 5 | top(a[..., 2] + d8, 255) >> 3
        a[self.round] = 0
        return a

    def plain(self, picture, fb, dirty):
        put(self.pixels(picture), fb, dirty)

    def first(self):
        """What the screen looks like when it opens."""
        self.s.prepare(self.seconds)
        return self.pixels(self.s.frame(0))


def put(a, fb, dirty):
    """Write a whole picture into fb and note what changed."""
    import numpy as np
    a = a.astype(">u2")
    diff = (a != np.frombuffer(fb, ">u2").reshape(N, N)).reshape(BANDS, BAND, N).any(1)
    for i in range(BANDS):
        c = np.flatnonzero(diff[i])
        if len(c):
            dirty[i] = (int(c[0]), int(c[-1]) + 1)
    fb[:] = a.tobytes()


def change(name, b, fb, panel):
    """Play the transition from the picture in fb to the picture b."""
    import numpy as np
    from transitions import OUT, STYLES
    a = np.frombuffer(bytes(fb), ">u2").reshape(N, N).astype("uint16")
    t0, job, shown, p = time.monotonic(), None, 0, 0
    _, step, seconds = STYLES.get(name, ("", None, 0))
    while p < 1:
        p = (time.monotonic() - t0 + .03) / seconds if step else 1
        c = step(a, b, p) if p < 1 else b
        if p < 1:
            c[OUT] = 0
        dirty = [None] * BANDS
        put(c, fb, dirty)
        if job:
            job.result()
        job = sender.submit(panel.show, bytearray(fb), dirty)
        shown += 1
        time.sleep(max(0, t0 + shown / 40 - time.monotonic()))
    job.result()
    return shown / (time.monotonic() - t0)


def play_anim(a, fb, panel, stop=lambda: False, fps=lambda: 25):
    """Play a recording. fb already holds its first picture."""
    k, end = a.edge + 1, a.n - a.edge
    t0 = time.monotonic() - k / a.fps
    shown = sent = 0
    while k < end and not stop():
        # when late, patch the missed frames too and send them as one
        last = time.monotonic()
        want = min(end - 1, max(k, int((last - t0) * a.fps)))
        dirty = [None] * BANDS
        while k <= want:
            a.apply(k, fb, dirty)
            k += 1
        sent += panel.show(fb, dirty)
        shown += 1
        wait = max(t0 + k / a.fps, last + 1 / fps()) - time.monotonic()
        if wait > 0:
            time.sleep(wait)
    return shown, sent


class NoPanel:
    """Stands in for the display, about as fast as the real one."""
    def show(self, fb, dirty):
        n = sum((d[1] - d[0]) * BAND * 2 for d in dirty if d)
        time.sleep(n / 6e6)
        return n


sender = concurrent.futures.ThreadPoolExecutor(1)


def play_live(a, fb, panel, stop=lambda: False, fps=lambda: 25):
    """Draw the next frame while the last one is still on its way to the panel."""
    a.s.prepare(a.seconds)
    t0 = time.monotonic()
    shown = sent = 0
    job = None
    while True:
        t = time.monotonic() - t0
        dirty = [None] * BANDS
        a.draw(min(t, a.seconds), fb, dirty)
        if job:
            sent += job.result()
        job = sender.submit(panel.show, bytearray(fb), dirty)
        shown += 1
        if t >= a.seconds or stop():
            return shown, sent + job.result()
        wait = t + 1 / min(a.fps, fps()) - (time.monotonic() - t0)
        if wait > 0:
            time.sleep(wait)


def play_night(clock, live, fb, panel, control):
    """The dim clock: one picture a second, almost nothing to do for the board."""
    fresh = True
    while control.night() and not control.goto and not control.skip:
        control.queue.clear()
        dirty = [None] * BANDS
        clock.night_level = control.settings["night"]["level"]
        if fresh:
            change("fade", live.pixels(clock.night(clock.night_level)), fb, panel)
            fresh = False
        live.plain(clock.night(clock.night_level), fb, dirty)
        panel.show(fb, dirty)
        for _ in range(4):
            if control.goto or control.skip:
                break
            time.sleep(.25)


def main():
    args = argparse.ArgumentParser(description="DeskDial: plays the screens on a round display.")
    args.add_argument("--simulate", action="store_true", help="run without a display and show it on the control page only")
    args = args.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    from control import Control
    from moments import GOLD, CORAL, Moment, Stage, Watcher
    from today import Today
    from transitions import STYLES
    from datetime import datetime
    from base import now
    recorded = {"pixel-desk": ("Pixel desk", {"snow": "Snowy night", "day": "Sunny morning", "rain": "Rainy autumn"}), "fishbowl": ("Cat and fishbowl", {"grey": "Grey cat", "ginger": "Ginger cat", "black": "Black cat"}),
                "now-playing": ("Now playing", {"vinyl": "Record", "cassette": "Cassette", "equalizer": "Equalizer"}), "claude-usage": ("Claude usage", {"paper": "Paper", "dark": "Dark", "fill": "Fill level"})}
    screens, names = {}, {}
    for f in sorted(glob.glob(os.path.join(HERE, "frames", "*"))):
        base = os.path.basename(f)
        ident, _, style = base.rsplit(".", 1)[0].split("-", 1)[-1].partition("@")
        try:
            if f.endswith(".anim"):
                film = Anim(f)
                a = screens.get(ident) or Recorded(recorded.get(ident, (ident.replace("-", " ").capitalize(), {})))
                a.films[style or "standard"] = film
                names[ident] = (a.title, max(5, round(film.n / film.fps)), False, a.styles if len(a.films) > 1 else [])
            elif f.endswith(".live"):
                a = Live(f)
                names[ident] = (a.title or ident.replace("-", " ").capitalize(), max(5, round(a.seconds)), True, list(getattr(a.s, "STYLES", ())))
            else:
                continue
            screens[ident] = a
        except Exception as e:  # one broken screen must not stop the others
            print("skipping %s: %s: %s" % (base, type(e).__name__, e), flush=True)
    if not screens:
        sys.exit("no screens in frames/")
    of = lambda i: screens[i].s if isinstance(screens.get(i), Live) else None
    control = Control(names)
    control.info = {i: a.s for i, a in screens.items() if isinstance(a, Live)}
    printer, today = of("printer"), of("today")

    def dress(ident, step=0):
        """Put on the style from the settings; "mix" moves on to the next one each time."""
        want = next((r.get("style") for r in control.settings["screens"] if r["id"] == ident), None)
        ids = [i for i, _ in names[ident][3]]
        if want == "mix" and ids:
            turn[ident] = turn.get(ident, -1) + step
            want = ids[turn[ident] % len(ids)]
        a = screens[ident]
        (a.s if isinstance(a, Live) else a).style = want
    turn = {}

    def changed():
        s = control.settings
        for r in s["screens"]:
            a = screens[r["id"]]
            if r["id"] != control.current:
                dress(r["id"])
            if isinstance(a, Live):
                a.seconds = a.s.seconds = float(r["seconds"])
        Today.birthday, Today.person = s["birthday"], s["name"]
        if printer:
            printer.configure(s["printer"])
    if printer:
        printer.pin = lambda value=None: control.state.get("cert") if value is None else control.remember(cert=value) if value != control.state.get("cert") else None
    control.on_change = changed
    changed()
    stage = Stage(today or Today({}), printer)
    if printer is None:
        from printer import Printer
        stage.printer = Printer({})
    moment = Live(screen=stage)

    def example(kind):
        """The moments behind the page's Try it buttons."""
        if kind == "star":
            return Moment("star", "New star!", "CaretView", "just a test", GOLD)
        if kind == "print":
            return Moment("print", "Print finished", "Test print", "just a test", (58, 168, 214))
        if kind == "plane":
            return Moment("plane", "Airbus A380", "Munich to Bangkok", "just a test", (92, 150, 206))
        if kind in ("christmas", "newyear", "birthday"):
            m = Moment("today"); m.what = kind; m.seconds = 12
            return m
    control.make = example
    draw = stage.frame
    stage.frame = lambda t: stage.today.frame(t, stage.m.what) if stage.m.kind == "today" else draw(t)
    Watcher(control, of("github"), of("planes"), printer)
    fb, panel = bytearray(N * N * 2), NoPanel() if args.simulate else Panel()
    control.fb = fb
    control.serve()
    print("%d screens, control page: http://localhost:8080" % len(screens), flush=True)
    clock = of("clock")
    if clock is None:
        from clock import Clock
        clock = Clock({})
    plain = Live(screen=clock)
    seen, last, party, before = set(), None, None, None

    def enter(key, a):
        """Change from the last screen to this one with the transition from the settings."""
        nonlocal before
        name = control.settings["change"]
        if name == "mix":
            turn["change"] = (turn.get("change", -1) + 1) % len(STYLES)
            name = list(STYLES)[turn["change"]]
        if key == before and name != "none":  # the same screen once more
            name = "fade"
        rate = change(name, a.first(), fb, panel)
        if name not in seen and name != "none":
            seen.add(name)
            print("%s: %.1f fps" % (name, rate), flush=True)
        before = key

    def play(ident, a, stop):
        dress(ident, 1)
        control.current = ident
        a = a if isinstance(a, Live) else a.film
        enter((ident, (a.s if isinstance(a, Live) else screens[ident]).style), a)
        t0 = time.monotonic()
        shown, sent = (play_live if isinstance(a, Live) else play_anim)(a, fb, panel, stop, lambda: control.settings["fps"])
        if ident not in seen:
            seen.add(ident)
            print("%s: %.1f fps, %.1f MB" % (ident, shown / (time.monotonic() - t0), sent / 1e6), flush=True)

    def midnight():
        """True in the last ten seconds of the year, once."""
        n = now()
        return control.settings["special"] and n.month == 12 and n.day == 31 and n.hour == 23 and n.minute == 59 and n.second >= 50 and party != n.year

    ready = lambda i: not isinstance(screens[i], Live) or getattr(screens[i].s, "ready", lambda: True)()
    stop = lambda: control.busy() or control.night() or midnight()
    while True:
        control.skip = False
        if midnight():
            party = now().year
            control.queue.clear()
            control.push(Moment("newyear", "eve"))
        if control.goto:
            ident, control.goto = control.goto, None
            a = screens[ident]
            if isinstance(a, Live):
                a.s.prepare(a.seconds + 10)
                if ident not in ("printer", "today"):
                    t0 = time.monotonic()  # give a screen without data a moment to fetch it
                    while not ready(ident) and time.monotonic() - t0 < 6 and not control.goto:
                        time.sleep(.2)
            if ready(ident) or ident in ("printer", "today"):
                play(ident, a, control.busy)
            last = ident
            continue
        if control.queue:
            m = control.queue.popleft()
            stage.start(m) if m.kind != "today" else setattr(stage, "m", m)
            moment.seconds = stage.seconds = m.seconds
            control.current = "moment"
            enter("moment", moment)
            play_live(moment, fb, panel, lambda: bool(control.goto or control.skip), lambda: control.settings["fps"])
            continue
        if control.night():
            control.current = "night"
            play_night(clock, plain, fb, panel, control)
            continue
        if control.hold in screens and ready(control.hold):
            play(control.hold, screens[control.hold], lambda: stop() or control.hold is None)
            continue
        order = [r["id"] for r in control.settings["screens"] if r["on"] and (r["id"] != "today" or control.settings["special"])] or ["clock" if "clock" in screens else next(iter(screens))]
        at = order.index(last) + 1 if last in order else 0
        row = order[at:] + order[:at]
        for i in row[:3]:  # fetch early, so the data is there when a screen opens
            if isinstance(screens[i], Live):
                screens[i].s.prepare(60)
        ident = next((i for i in row if ready(i)), None)
        if ident is None:
            time.sleep(.5)
            continue
        last = ident
        play(ident, screens[ident], stop)


if __name__ == "__main__":
    main()
