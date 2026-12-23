# Wiring

![Wiring diagram](images/wiring.svg)

| Display | Header pin | GPIO | Job |
| --- | --- | --- | --- |
| VCC | 17 (or 1) | 3.3 V | power |
| GND | 20 (or any GND) | GND | ground |
| SCL / CLK | **36** | PI3 | SPI1 clock |
| SDA / DIN | **40** | PI4 | SPI1 data to the display |
| CS | **12** | PI2 | SPI1 chip select |
| DC | **23** | PB12, line 44 | command or data |
| RST / RES | **24** | PB11, line 43 | reset |
| BL / BLK | 1 (3.3 V), if your module has this pin | | backlight |

## Before you switch it on

- Unplug the board while you connect the wires.
- The GPIO pins are 3.3 V only. Never connect a 5 V signal to them.
- Check the label or data sheet of **your** display for its supply voltage. Modules differ, and the names on them do too.
- Keep the wires short. The data line runs at 50 MHz, and long jumper wires show up as noise or a garbled picture.
- Leave pin 38 free. It is the input of the same SPI port, and the overlay claims it.

## Why these pins

Pins 36, 40 and 12 are the board's hardware port SPI1. It sends a full picture in about 40 ms. Toggling the same pins by software works too, but takes about 6 seconds per picture.

`install.sh` turns the port on with Radxa's own overlay (`sun55iw3p1-spi1-spidev`). After a reboot `/dev/spidev1.0` exists.

DC and RST can be any free GPIO. If you use others, change the two line numbers in `Panel.__init__` in [`board/player.py`](../board/player.py). The pin tables are in the [Radxa documentation](https://docs.radxa.com/en/cubie/a5e/hardware-use/pin-gpio).

## If the picture is wrong

| What you see | Try |
| --- | --- |
| Nothing at all, backlight off | VCC, GND and the backlight pin |
| Backlight on, but black | DC and RST swapped, or `ls /dev/spidev*` shows nothing: run `install.sh` again and reboot |
| Noise, stripes or wrong colours | shorter wires, or a lower speed: set `SPI_HZ=25000000` in the service, see below |
| Works for a while, then freezes | a loose wire, or too little power |

Change the speed with `sudo systemctl edit --full round-display`, then `sudo systemctl restart round-display`.

The board gets warm when it draws all day: mine reads about 83 °C. A heatsink helps, a case needs air holes, and night mode lets it cool down.
