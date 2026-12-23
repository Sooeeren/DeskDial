# Third-party material

The code in this repository is under the [MIT license](LICENSE). These parts come from others and keep their own terms.

| What | Where | From | Terms |
| --- | --- | --- | --- |
| Display init values | `board/gc9b72_init.py` | [esp_lcd_gc9b72](https://github.com/VIEWESMART/Viewe-esp32-components/tree/main/display/esp_lcd_gc9b72) 1.0.0, © Espressif Systems, © VIEWE. Rewritten here as a compact Python table. | [Apache 2.0](LICENSES/Apache-2.0.txt) |
| Outfit font | `board/assets/Outfit-*.ttf` | The Outfit Project Authors. Static weights made from the variable font. | [SIL OFL 1.1](LICENSES/OFL-1.1-Outfit.txt) |
| Source Serif 4 font | `board/assets/SourceSerif4-*.ttf` | The Source Serif 4 Project Authors. Latin characters only. | [SIL OFL 1.1](LICENSES/OFL-1.1-SourceSerif4.txt) |
| Rivers, roads and towns | `board/assets/map.png`, `preview/media/planes.webm` | © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) | ODbL |
| Terrain | the same files | [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/), which include EU-DEM (produced using Copernicus data and information funded by the European Union) and SRTM | see the link |

## Live data

The board asks these services directly. They are free, and each has its own rules, so please keep the request rates low.

| Screen | Service |
| --- | --- |
| Weather | [Open-Meteo](https://open-meteo.com) (CC BY 4.0, free for non-commercial use) |
| Planes | [adsb.lol](https://adsb.lol), [adsb.fi](https://adsb.fi) as a backup, routes from [adsbdb](https://www.adsbdb.com) |
| Next train | the departure board of [ÖBB](https://fahrplan.oebb.at). This is not an official API and may change at any time. |
| Claude usage | your own Claude Code, signed in on the board |
| GitHub | the public profile page and the public GitHub API |

This is a hobby project. It is not affiliated with Radxa, ÖBB, GitHub, Bambu Lab, Anthropic or anyone else named here.
