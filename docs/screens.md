# Screens and settings

Styles, order, on and off, seconds per screen, night mode, moments, birthday and the printer are set on the control page. Places and names are in small files.

| File in `board/frames/` | Screen | Styles | Settings |
| --- | --- | --- | --- |
| `00-today.live` | Special days | scenes, poster, string lights | `skyline` for New Year |
| `01-clock.live` | Clock | day ring, big digits, mechanical watch, nixie tubes | `lat`, `lon` for sunrise and sunset |
| `02-pixel-desk@….anim` | A penguin writing code | snowy night, sunny morning, rainy autumn | |
| `03-github.live` | A year of contributions | year rings, 3D towers, months | `user`: **your GitHub name** |
| `04-trains.live` | Next departures | evening train, split-flap board, big countdown | `name`, `station`: the ÖBB station number |
| `05-weather.live` | Weather | city skyline, 24 hour ring, big icon | `place`, `lat`, `lon`, `skyline` |
| `06-planes.live` | Planes overhead | relief map, looking up, flight list | `place`, `lat`, `lon`, `radius_km` |
| `07-board.live` | How the board is doing | core ring, gauge, last minutes | |
| `08-fishbowl@….anim` | A cat and a goldfish | grey, ginger, black | |
| `08-printer.live` | Running 3D print | growing vase, big numbers, blueprint | on the control page |
| `09-now-playing@….anim` | A song | record, cassette, equalizer | a recording with a made-up song |
| `10-claude-usage.live` | How much of your Claude plan is used | paper, dark, fill level | see below |

"Now playing" is pure decoration for now and not connected to anything. "All, in turn" on the control page shows the next style each time a screen comes up.

## Claude usage

Shows your current session and week, for claude.ai plans with usage limits. The board asks [Claude Code](https://code.claude.com) with its `/usage` command, at most every ten minutes and only around the time the screen is shown. That uses nothing of your plan. Install Claude Code on the board and sign in once:

```
curl -fsSL https://claude.ai/install.sh | bash
~/.local/bin/claude auth login
```

Your sign-in is then stored on the board by Claude Code, so only do this on a board you trust. To undo it: `~/.local/bin/claude auth logout`. Without a sign-in the screen is skipped.

## Transitions

Iris, fade, slide, clock hand, big wheel, water drop, flip board, dots and pixels. Pick one on the control page under Movement, let them take turns, or turn them off. The night clock always fades in.

To add one, write a function in [`transitions.py`](../board/transitions.py) that mixes the old and the new picture, and list it in `STYLES`.

## Your own place

Put your values into files with the same name in `board/my/`. Git ignores that folder, so updates never overwrite it. Only write what is different:

```
mkdir -p board/my
echo '{"user": "your-github-name"}' > board/my/03-github.live
echo '{"place": "Graz", "lat": 47.07, "lon": 15.44, "skyline": ""}' > board/my/05-weather.live
```

Restart the player afterwards: `sudo systemctl restart deskdial`.

1. Set `lat` and `lon` for the clock, the weather and the planes. The town centre is enough. The position is sent to the weather and plane services, so there is no need to use your exact address.
2. Draw a map for the planes screen, on your computer or on the board:

   ```
   pip install numpy pillow
   python tools/make_map.py 48.208 16.372 --river Donau=4.4 --out board/my
   ```

   Without a matching map the planes still show, on a plain background.
3. `skyline` can be `"vienna"`, `"linz"`, or empty for hills and houses. Draw your own town in `skyline()` in [`weather.py`](../board/screens/weather.py).
4. Outside Austria and Germany, change the time zone: `DISPLAY_ZONE` in the service file.

## Add a screen

A live screen is a class that returns pictures. Save this as `board/screens/hello.py`:

```python
import math
from PIL import Image, ImageDraw
from base import WHITE, Styled, font


class Hello(Styled):
    STYLES = (("plain", "Plain"), ("party", "Party"))   # id, name on the control page

    def __init__(self, cfg):
        self.seconds = cfg.get("seconds", 10)

    def prepare(self, seconds):
        """Called shortly before the screen opens, for example to fetch data."""

    def ready(self):
        """Return False to be skipped."""
        return True

    def draw_plain(self, t, back=(11, 16, 22)):
        """A 360x360 picture, t seconds after the screen opened."""
        im = Image.new("RGB", (360, 360), back)
        ImageDraw.Draw(im).text((180, 180 + 20 * math.sin(t * 2)), "Hello", font=font(600, 60), fill=WHITE, anchor="mm")
        return im

    def draw_party(self, t):
        return self.draw_plain(t, (190, 60, 90))
```

Then add `"hello": "Hello"` to `kinds` in `player.py`, and create `board/frames/11-hello.live`:

```json
{ "screen": "hello", "title": "Hello", "seconds": 10 }
```

Screens that need the internet can build on `Screen` in [`base.py`](../board/base.py), which fetches in the background. Keep a picture under about 40 ms on the board. The corners are cut off by the round glass, so keep text near the middle.

Try it without the display with `python board/player.py --simulate`.

To change a recorded screen, edit it in `preview/index.html` and run `python tools/render_anims.py`.
