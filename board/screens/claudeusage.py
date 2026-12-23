"""How much of your Claude plan is used: the current session and the week.

Asks Claude Code (https://code.claude.com), which has to be installed and signed in on this board, with its own /usage
command. That is a lookup and not a prompt, so it uses nothing of your plan. The sign-in stays with Claude Code, this file never
touches it. See docs/screens.md.
"""
import math, os, re, shutil, subprocess, tempfile, time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from base import ASSETS, N, TAU, ZONE, Screen, arc, ease, font, mix, now

CLAY, INK, PAPER, SOFT = (204, 107, 73), (43, 38, 33), (246, 241, 231), (122, 112, 101)
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_serif = {}


def serif(w, size):
    if (w, size) not in _serif:
        _serif[w, size] = ImageFont.truetype(os.path.join(ASSETS, "SourceSerif4-%d.ttf" % w), size)
    return _serif[w, size]


def moment(text, at):
    """'3:59pm (Europe/Vienna)' or 'Dec 26 at 10am' as local time, the next one after at. None if it reads differently."""
    m = re.search(r"(?:([A-Za-z]{3})[a-z]*\.? (\d{1,2})(?:, \d{4})?(?:,| at)? )?(\d{1,2})(?::(\d\d))? ?([ap]m)?", text, re.I)
    if not m or m[1] and m[1].lower() not in MONTHS or not (m[4] or m[5]):
        return None
    zone = re.search(r"\(([A-Za-z_]+(?:/[A-Za-z_/+-]+)?)\)", text)
    try:
        zone = ZoneInfo(zone[1]) if zone else ZONE
        here = at.replace(tzinfo=ZONE).astimezone(zone)
        hour = int(m[3]) % 12 + (12 if m[5].lower() == "pm" else 0) if m[5] else int(m[3])
        t = here.replace(hour=hour, minute=int(m[4] or 0), second=0, microsecond=0)
        if m[1]:
            t = t.replace(month=MONTHS.index(m[1].lower()) + 1, day=int(m[2]))
            if t < here - timedelta(days=60):
                t = t.replace(year=t.year + 1)
        elif t < here - timedelta(minutes=5):
            t += timedelta(days=1)
        return t.astimezone(ZONE).replace(tzinfo=None)
    except (ValueError, KeyError, OSError):
        return None


def read(text, at):
    """The limits in the answer of /usage: {"session": (percent, reset), "week": (percent, reset)}."""
    text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
    parts = re.split(r"(?im)^\W*(current (?:session|week)[^:\n%]*)", text)
    out = {}
    for name, body in zip(parts[1::2], parts[2::2]):
        key = "session" if "session" in name.lower() else "week" if "all models" in name.lower() or "(" not in name else None
        used = re.search(r"(\d+(?:\.\d+)?) ?% used", body)
        if key and used and key not in out:
            back = re.search(r"resets?:? +([^\n]+)", body, re.I)
            out[key] = (min(100, float(used[1])), moment(back[1], at) if back else None)
    return out


def until(when, at):
    """'in 1 h 48 min', or the day when it is further away."""
    if when is None:
        return ""
    m = max(0, math.ceil((when - at).total_seconds() / 60))
    if m >= 24 * 60:
        return when.strftime("%A %H:%M")
    return "in %d h %d min" % (m // 60, m % 60) if m >= 60 else "in %d min" % m


class ClaudeUsage(Screen):
    STYLES = (("paper", "Paper"), ("dark", "Dark"), ("fill", "Fill level"))
    every, keep = 600, 3 * 3600

    def setup(self):
        self.cache, self.note = {}, "asking Claude Code"

    def program(self):
        return self.cfg.get("claude") or shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")

    def signs(self):
        """Changes when Claude Code is installed or signed in. Only looks at the date of the files."""
        date = lambda p: os.stat(p).st_mtime if os.path.exists(p) else 0
        return date(self.program()), date(os.path.expanduser("~/.claude/.credentials.json"))

    def fetch(self):
        wait = 120
        while True:
            before = self.signs()
            try:
                data = self.ask(); self.note = ""
                return data
            except Exception as e:
                self.note = str(e) if isinstance(e, (ValueError, FileNotFoundError)) else "Claude Code did not answer"
                print("ClaudeUsage: %s %s" % (type(e).__name__, e), flush=True)
            end = time.monotonic() + wait; wait = 900  # each try starts a big program, so do not hurry
            while time.monotonic() < end and self.signs() == before:
                time.sleep(3)

    def ask(self):
        program = self.program()
        if not os.path.exists(program):
            raise FileNotFoundError("Claude Code is not installed on the board")
        r = subprocess.run(["nice", "-n", "15", program, "-p", "/usage", "--no-session-persistence"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=90, cwd=tempfile.gettempdir(), env={**os.environ, "TZ": str(ZONE), "DISABLE_AUTOUPDATER": "1", "NO_COLOR": "1"})
        data = read(r.stdout.decode("utf-8", "replace"), now())
        if "session" not in data and "week" not in data:
            raise ValueError("sign in to Claude Code on the board")
        return data

    def value(self, key, at):
        """Percent and reset time. After the reset the old number is wrong, so it starts at 0 again."""
        used, back = self.data.get(key, (None, None))
        if back and back <= at:
            self.stamp = min(self.stamp, time.monotonic() - self.every)  # look again soon
            return 0, None
        return used, back

    def values(self, t):
        at = now(); s, back = self.value("session", at); w, wback = self.value("week", at)
        go = ease(t / 1.8); week = None if w is None else w * ease((t - .4) / 1.6)
        if s is None:  # only a weekly limit
            return week or 0, None, "week", "this week, resets " + until(wback, at) if wback else "this week"
        return s * go, week, "session", "resets " + until(back, at) if back else "a fresh session"

    def keep_picture(self, key, make):
        if key not in self.cache:
            if len(self.cache) > 12:
                self.cache.clear()
            self.cache[key] = make()
        return self.cache[key]

    def draw_paper(self, t):
        s, w, name, line = self.values(t)

        def back():
            im = Image.new("RGB", (N, N), PAPER); d = ImageDraw.Draw(im); arc(im, 158, 14, 0, 360, (230, 221, 204))
            d.text((180, 100), "Claude usage", font=serif(500, 25), fill=INK, anchor="mm"); return im
        im = self.keep_picture("paper", back).copy(); d = ImageDraw.Draw(im); end = max(.5, s * 3.6)
        arc(im, 158, 14, 0, end, CLAY)
        a = math.radians(end); x, y = 180 + 158 * math.sin(a), 180 - 158 * math.cos(a); r = 4 + .8 * math.sin(t * 2.2)
        d.ellipse([x - r, y - r, x + r, y + r], fill=PAPER)
        d.text((180, 163), "%d%%" % round(s), font=serif(400, 88), fill=INK, anchor="mm")
        d.text((180, 216), (name + " " if name == "session" and "fresh" not in line else "") + line, font=font(400, 17), fill=SOFT, anchor="mm")
        if w is not None:
            d.rounded_rectangle([108, 246, 252, 254], 4, fill=(230, 221, 204))
            if w > 1:
                d.rounded_rectangle([108, 246, 108 + max(8, 1.44 * w), 254], 4, fill=INK)
            d.text((108, 278), "This week", font=font(400, 17), fill=SOFT, anchor="lm"); d.text((252, 278), "%d%%" % round(w), font=font(500, 17), fill=INK, anchor="rm")
        return im

    def ticks(self, lit):
        """60 marks around the edge, lit ones in Claude's colour."""
        S = 3; im = Image.new("RGB", (N * S, N * S), (29, 27, 25)); d = ImageDraw.Draw(im)
        for i in range(60):
            a = i / 60 * TAU; c, k = math.sin(a), -math.cos(a); col = (217, 123, 88) if i < lit else (52, 48, 44)
            p = [((180 + c * q) * S, (180 + k * q) * S) for q in (152, 168)]; d.line(p, fill=col, width=6 * S)
            for x, y in p:
                d.ellipse([x - 3 * S, y - 3 * S, x + 3 * S, y + 3 * S], fill=col)
        ImageDraw.Draw(im).text((180 * S, 100 * S), "Claude usage", font=serif(500, 23 * S), fill=(239, 230, 216), anchor="mm")
        return im.reduce(S)

    def draw_dark(self, t):
        s, w, name, line = self.values(t); lit = math.ceil(s * .6)
        im = self.keep_picture(("dark", lit), lambda: self.ticks(lit)).copy(); d = ImageDraw.Draw(im); grey = (168, 159, 147)
        d.text((180, 163), "%d%%" % round(s), font=serif(400, 86), fill=(251, 246, 236), anchor="mm")
        d.text((180, 216), line, font=font(400, 17), fill=grey, anchor="mm")
        if w is not None:
            for i in range(7):
                f = min(1, max(0, w * .07 - i)); d.rounded_rectangle([123 + i * 17, 248, 135 + i * 17, 260], 3, fill=mix((52, 48, 44), (239, 230, 216), f))
            d.text((180, 290), "%d%% of this week" % round(w), font=font(400, 16), fill=grey, anchor="mm")
        return im

    def words(self, back, ink, s, w, name, line):
        im = Image.new("RGB", (N, N), back); d = ImageDraw.Draw(im)
        d.text((180, 90), "Claude usage", font=serif(500, 24), fill=ink, anchor="mm"); d.text((180, 170), "%d%%" % s, font=serif(400, 108), fill=ink, anchor="mm")
        d.text((180, 240), "session, " + line if line.startswith("resets") and name == "session" else line, font=font(400, 17), fill=ink, anchor="mm")
        if w is not None:
            d.text((180, 268), "%d%% of this week" % w, font=font(400, 17), fill=ink, anchor="mm")
        return np.asarray(im)

    def draw_fill(self, t):
        s, w, name, line = self.values(t); key = (round(s), None if w is None else round(w), name, line)
        dry, wet = self.keep_picture(key, lambda: (self.words((246, 233, 220), (90, 44, 28), *key), self.words(CLAY, (255, 248, 238), *key)))
        x = np.arange(N, dtype="float32"); top = 360 - 3.6 * s + np.sin(x * .026 + t * 1.5) * 7 + np.sin(x * .05 - t * 1.1) * 3
        f = np.clip(np.arange(N, dtype="float32")[:, None] - top[None] + .5, 0, 1); edge = (f > 0) & (f < 1)
        a = np.where((f > 0)[..., None], wet, dry); k = f[edge][:, None]; a[edge] = dry[edge] * (1 - k) + wet[edge] * k
        return Image.fromarray(a)
