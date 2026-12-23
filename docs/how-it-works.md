# How it works

```mermaid
flowchart LR
    web[Web services] --> screens
    printer[3D printer] -- MQTT / Moonraker --> screens
    screens[board/screens] --> player
    anims[Recorded .anim files] --> player
    control[Control page :8080] <--> player
    watcher[Watcher] -- moments --> player
    player[player.py] -- SPI 50 MHz --> display((Display))
```

## The player

[`player.py`](../board/player.py) plays one screen after another at up to 25 frames per second. There are two kinds:

- **Live screens** (`.live`) are drawn on the board with numpy and Pillow. The file holds the settings, the code is in `board/screens/`.
- **Recorded screens** (`.anim`) were drawn in the browser and saved as compressed frames. They cost almost no computing time. Each style is its own file, for example `02-pixel-desk@snow.anim`.

**Only what changed is sent.** The picture is split into 30 bands of 12 rows. For each band the player finds the first and last changed column and sends just that part. A clock needs about 27 KB per frame this way instead of 253 KB.

**Two things at once.** While one frame is still travelling to the display, the next one is already being drawn.

**65,000 colours look like more.** The display takes 16 bits per pixel. A fixed dither pattern hides the steps in soft gradients.

**No data, no screen.** Every live screen can say that it is not ready. The player then skips it, so a printer that is off or a missing internet connection never shows an error in the loop.

**Styles.** A live screen lists its looks in `STYLES` and has one `draw_<id>` function for each. The control page offers whatever it finds there.

**Transitions.** When a screen opens, the player takes the picture that is on now and the first picture of the new screen, and lets a function in [`transitions.py`](../board/transitions.py) mix them for less than a second. The recordings were made with an iris at both ends, so the player skips their first and last third of a second.

**Fewer pictures, less heat.** The control page can lower the limit from 25 to 15 or 10 pictures per second. The animations keep their speed. On my board, 10 instead of 25 pictures saved about 2 °C, because most of the heat is there even when nothing is drawn.

## Moments, night and special days

[`moments.py`](../board/moments.py) checks in the background for new GitHub stars, finished prints and rare planes, and puts a short animation in front of the loop. At night the player stops everything and shows one dim picture per second. [`today.py`](../board/screens/today.py) only reports ready on special days.

## The control page

[`control.py`](../board/control.py) is a small web server from Python's standard library. Settings go into `board/settings.json`, which only the board's user can read and which git ignores.

It has **no login**, because it is meant for your home network. Do not forward port 8080 to the internet. Other web sites cannot use it through your browser: changes need a special request header, and the server only answers to local addresses. The printer's access code is never sent back to the page.

## The printer

Bambu Lab printers report their status over MQTT with TLS on port 8883. The few lines of MQTT that this needs are in [`printer.py`](../board/screens/printer.py). The printer signs its own certificate, so the board remembers it on the first connection and refuses to send the code to a different device later. Klipper printers are asked through Moonraker.

The vase is not a video. It is stored as a map of layer numbers and shades, so the board can cut it at any layer and tint it with the colour of your filament.

> The Bambu connection was tested against a simulated printer, not yet with a real one. Reports are welcome.
