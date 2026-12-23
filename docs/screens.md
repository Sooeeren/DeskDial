# Screens and settings

Order, on and off, seconds per screen, night mode, moments, birthday and the printer are set on the control page. Places and names are in the small files in `board/frames/`. Restart the player after changing them: `sudo systemctl restart round-display`.

| File | Screen | Settings |
| --- | --- | --- |
| `00-today.live` | Special days | |
| `01-clock.live` | Clock with the day's sky as a ring | `lat`, `lon` for sunrise and sunset. `"screen": "watch"` is a mechanical watch, `"nixie"` glowing tubes. |
| `02-pixel-desk.anim` | A penguin writing code | |
| `03-github.live` | A year of contributions | `user`: **change this to your GitHub name** |
| `04-trains.live` | Next departures | `name`, `station`: the ÖBB station number |
| `05-weather.live` | Weather over the Linz skyline | `place`, `lat`, `lon` |
| `06-planes.live` | Planes overhead | `place`, `lat`, `lon`, `radius_km` |
| `07-pc-stats.live` | Load of your PC | needs [`pc/pc_stats_sender.py`](../pc/pc_stats_sender.py) |
| `08-fishbowl.anim` | A cat and a goldfish | |
| `08-printer.live` | Running 3D print | printer details go on the control page |
| `09-now-playing.anim` | Spinning record | a recording with a made-up song |
| `10-claude-usage.anim` | Claude usage | a recording with made-up numbers |

The last two are pure decoration for now and not connected to anything.

## Your own place

1. Change `lat`, `lon` and `place` in the clock, weather and planes files. The town centre is enough. The position is sent to the weather and plane services, so there is no need to use your exact address.
2. Draw a map for the planes screen on your computer, then copy `board/assets/map.png` and `map.json` to the board:

   ```
   pip install numpy pillow
   python tools/make_map.py 48.306 14.286 --river Donau=4.4 --river Enns=2.3
   ```

   Without a matching map the planes still show, on a plain background.
3. Outside Austria and Germany, change the time zone: `DISPLAY_ZONE` in the service file. The skyline on the weather screen is Linz, drawn in `Weather.skyline`.

## PC stats

On the PC (GPU numbers need an NVIDIA card):

```
pip install psutil
python pc/pc_stats_sender.py 192.168.1.50
```

Use the address of your display. To start it with Windows, press Win+R, open `shell:startup` and put a shortcut there with the target `pythonw "C:\path\to\pc_stats_sender.py" 192.168.1.50`.

## Add a screen

A live screen is a class that returns pictures. Save this as `board/screens/hello.py`:

```python
import math
from PIL import Image, ImageDraw
from base import WHITE, font


class Hello:
    def __init__(self, cfg):
        self.seconds = cfg.get("seconds", 10)

    def prepare(self, seconds):
        """Called shortly before the screen opens, for example to fetch data."""

    def ready(self):
        """Return False to be skipped."""
        return True

    def frame(self, t):
        """A 360x360 picture, t seconds after the screen opened."""
        im = Image.new("RGB", (360, 360), (11, 16, 22))
        ImageDraw.Draw(im).text((180, 180 + 20 * math.sin(t * 2)), "Hello", font=font(600, 60), fill=WHITE, anchor="mm")
        return im
```

Then add `"hello": "Hello"` to `kinds` in `player.py`, and create `board/frames/11-hello.live`:

```json
{ "screen": "hello", "title": "Hello", "seconds": 10 }
```

Screens that need the internet can build on `Screen` in [`base.py`](../board/base.py), which fetches in the background. Keep `frame` under about 40 ms on the board. The corners are cut off by the round glass, so keep text near the middle.

Try it without the display with `python board/player.py --simulate`.

To change a recorded screen, edit it in `preview/index.html` and run `python tools/render_anims.py`.
