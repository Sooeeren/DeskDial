"""How one screen gives way to the next.

Each transition gets the old picture a, the new picture b (360x360 arrays of 16 bit RGB565) and the progress p from 0 to 1,
and returns the picture in between. Work on whole arrays and stay under about 25 ms on the board. To add one, write
a function and list it in STYLES.
"""
import numpy as np

N = 360
Y, X = (np.mgrid[0:N, 0:N] - 179.5).astype("float32")
RAD = np.hypot(X, Y)
OUT = RAD > 180
DARK, HAND = 0x1083, 0xFC4B
ANGLE = (np.arctan2(X, -Y) / (2 * np.pi)) % 1        # 0 at the top, clockwise
WIDE = 0x07E0F81F                                    # room between the colours, to multiply all three at once


def ease(p):
    p = min(1, max(0, p))
    return p * p * (3 - 2 * p)


def blend(a, b, k):
    """Mix two pictures, k from 0 (only a) to 1 (only b)."""
    k = int(round(k * 32)); a, b = a.astype("uint32"), np.asarray(b, "uint32")
    c = ((a | a << 16) & WIDE) * (32 - k) + ((b | b << 16) & WIDE) * k >> 5 & WIDE
    return (c | c >> 16).astype("uint16")


def pick(im, x, y):
    """The pixels of im at the places x, y, black outside of the round picture."""
    c = im[np.clip(y + 180, 0, N - 1).astype("int32"), np.clip(x + 180, 0, N - 1).astype("int32")]
    c[x * x + y * y > 180 * 180] = 0
    return c


def iris(a, b, p):
    c = (a if p < .5 else b).copy()
    c[RAD > 182 * abs(1 - 2 * ease(p))] = DARK
    return c


def fade(a, b, p):
    return blend(a, b, ease(p))


def slide(a, b, p):
    s = int(N * ease(p)); return np.hstack([a[:, s:], b[:, :s]])


def sweep(a, b, p):
    """A clock hand wipes the new screen in."""
    p = ease(p); w = 2 * np.pi * p; c = np.where(ANGLE < p, b, a)
    s, k = np.float32(np.sin(w)), np.float32(np.cos(w))
    c[(np.abs(X * k + Y * s) < 2.2) & (X * s - Y * k > 0)] = HAND
    return c


def wheel(a, b, p):
    """Both screens sit on a big wheel that turns to the next one."""
    far, step = 440, 2 * np.arcsin(372 / 880); c = None
    for im, w in ((a, ease(p) * step), (b, (ease(p) - 1) * step)):
        s, k = np.float32(np.sin(w)), np.float32(np.cos(w)); y = Y - far
        d = pick(im, X * k - y * s, X * s + y * k + far); c = d if c is None else c | d
    return c


def drop(a, b, p):
    """A drop falls into the middle, and the new screen spreads with the wave."""
    d = RAD - 235 * (1 - (1 - p) ** 1.6); f = 1 + 13 * (1 - p) * np.sin(d * np.float32(.16)) * np.exp(-d * d / 1100) / np.maximum(RAD, 12)
    x, y = X * f, Y * f
    return np.where(d < 0, pick(b, x, y), pick(a, x, y))


def flip(a, b, p):
    """The upper half falls down like the flap of a station board."""
    p = ease(p); c = np.vstack([b[:180], a[180:]]); h = int(round(180 * abs(np.cos(np.pi * p))))
    if h:
        rows = (np.arange(h) + .5) * 180 / h
        if p < .5:
            c[180 - h:180] = blend(a[rows.astype(int)], np.uint32(0), p)
        else:
            c[180:180 + h] = blend(b[180 + rows.astype(int)], np.uint32(0), 1 - p)
    c[179:181] = 0
    return c


def dots(a, b, p):
    """Dots grow from left to right until they are the new screen."""
    return np.where(DOTS < p, b, a)


def _dots():
    x, y = X + 180, Y + 180; row = (y // 18).astype(int)
    d = np.hypot((x + 9 * (row % 2)) % 18 - 9, y % 18 - 9) / 12.8
    return d * .45 + x / N * .54


DOTS = _dots()


def pixels(a, b, p):
    """The old screen turns into big pixels, the new one comes out of them."""
    s = (1, 4, 8, 12, 20, 30, 45, 60)[int(7.99 * (1 - abs(1 - 2 * p)))]; i = np.arange(N) // s * s + s // 2
    return (a if p < .5 else b)[i][:, i]


# id: name on the control page, function, seconds
STYLES = {"iris": ("Iris", iris, .75), "fade": ("Fade", fade, .5), "slide": ("Slide", slide, .55), "sweep": ("Clock hand", sweep, .9), "wheel": ("Big wheel", wheel, .85),
          "drop": ("Water drop", drop, 1), "flip": ("Flip board", flip, .7), "dots": ("Dots", dots, .8), "pixels": ("Pixels", pixels, .7)}
NAMES = [("mix", "All, in turn")] + [(i, s[0]) for i, s in STYLES.items()] + [("none", "None")]
