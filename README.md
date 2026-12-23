# DeskDial

Twelve animated screens for a 2.1" round display on a Radxa Cubie A5E, each in three or four styles: a clock, live weather, the planes above your house, the next train, your GitHub year, a running 3D print, and a cat that has found a goldfish.

![All twelve screens, animated](docs/images/screens.gif)

- **Live data** without any API key: weather, planes, trains, GitHub, your 3D printer and the board itself.
- **37 styles.** Pick one per screen, or let a screen go through all of its styles.
- **Nine transitions.** A clock hand sweeps in the next screen, both sit on a big wheel, a water drop spreads, and more.
- **A control page** in the browser to pick styles and transitions, reorder screens, switch them on and off, or jump to one.
- **Moments** that interrupt the loop: a new GitHub star, a finished print, an A380 overhead.
- **Night mode** with a dim clock, and special screens for Christmas, New Year and your birthday.
- **Up to 25 frames per second**, in plain Python with numpy and Pillow.

![Every screen in every style](docs/images/styles.png)

## Try it without the hardware

You need Python 3.9 to 3.13. Tested on Linux; macOS and Windows should work too.

```
git clone https://github.com/Sooeeren/DeskDial.git
cd DeskDial
pip install -r board/requirements.txt
python board/player.py --simulate
```

Open <http://localhost:8080> and watch it there.

## What you need

- [Radxa Cubie A5E](https://docs.radxa.com/en/cubie/a5e) with Radxa's Debian image and Wi-Fi
- 2.1" round TFT, 360×360, **GC9B72** driver, SPI
- 7 or 8 short jumper wires

## Wiring

![Wiring diagram](docs/images/wiring.svg)

| Display | VCC | GND | SCL | SDA | CS | DC | RST |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Header pin** | 17 (3.3 V) | 20 | 36 | 40 | 12 | 23 | 24 |

If your module has a backlight pin, it needs 3.3 V as well. Check your module's data sheet first. More in the [wiring guide](docs/wiring.md), with help if the picture stays black.

## Install on the board

```
sudo apt install git python3-pip
git clone https://github.com/Sooeeren/DeskDial.git
cd DeskDial/board
sudo ./install.sh
```

The script installs numpy and Pillow into the project folder, turns on the SPI port, adds a service that starts at every boot, and reboots. Then open `http://<address of the board>:8080`.

`sudo ./install.sh uninstall` puts everything back.

## Make it yours

The screens are set up for Vienna, Austria, and my GitHub account. Put your own GitHub name, place and station into small files in `board/my/`, which updates never touch. [Screens and settings](docs/screens.md) explains each one, how to draw a map of your own area, and how to add a screen.

![Control page](docs/images/control-page.png)

The control page has no password. Keep it inside your home network.

## What is in here

```
board/            everything that runs on the Radxa
  player.py       plays the screens and talks to the display
  control.py      settings and control page
  moments.py      animations that interrupt the loop
  transitions.py  how one screen gives way to the next
  screens/        one file per live screen
  frames/         the playlist: settings (.live) and recordings (.anim)
  assets/         fonts, map, control page
  my/             your own settings and map, ignored by git
  install.sh      setup and removal
preview/          all screens as a web page, and the source of the recorded ones
tools/            map, vase and recording tools
tests/            python -m unittest discover tests
docs/             wiring, how it works, screens and settings
```

Curious about the details? [How it works](docs/how-it-works.md).

## Good to know

- "Now playing" is a recording with a made-up song. It is not connected to anything yet.
- "Claude usage" reads the text that Claude Code prints. If a new version words it differently, the screen is skipped until the code is adapted.
- The Bambu Lab connection has only been tested with a simulated printer so far.
- Train times come from the ÖBB departure board, which is not an official API.
- The board runs warm. With a passive heatsink mine settles at about 66 °C doing nothing and 71 °C while drawing 25 pictures per second. Drawing only 10 saves 2 °C, so leave air holes in a case and move some air if you want it cooler.

## Credits

Made by [Sooeeren](https://github.com/Sooeeren) together with [Claude](https://claude.ai), as an experiment in how far vibe coding goes.

Map data © OpenStreetMap contributors, weather by Open-Meteo. All sources and licenses are listed in [THIRD_PARTY.md](THIRD_PARTY.md). The code is under the [MIT license](LICENSE).
