# CTFd Geo Challenges

One CTFd challenge type for location puzzles. The admin chooses static or dynamic scoring on each challenge, and whether players may type coordinates. Map click and the search box are always available.

This build combines the fixed-value `geo` type and the `geo_dynamic` type from [RST-Group/geo_challenges](https://github.com/RST-Group/geo_challenges) (`feat/dynamic-geo`) into a single `geo` type. The original plugin was developed for [Oscar Zulu](https://oscarzulu.org).

## Features

- One challenge type: `geo`
- Scoring, chosen per challenge:
  - **Static** — fixed point value
  - **Dynamic** — value decays with solves, using the same linear and logarithmic formulas as CTFd's built-in dynamic challenges (initial value, decay, minimum value)
- Answer zone:
  - **Point + tolerance radius**
  - **Polygon zone**
- Player input:
  - Map click and the search box are always on
  - **Allow typed coordinates** can be turned off, which hides the latitude and longitude boxes
- The target coordinates and polygon are never sent to the player
- The blue circle drawn around a guess shows the tolerance radius. It is not the answer location

## Installation

Requires CTFd 3.7 or newer. Clone this repository into CTFd's `plugins/` directory. The folder name must stay `ctfd_geo`.

```bash
cd /path/to/CTFd/plugins
git clone https://github.com/fade0806/ctfd_geo.git
```

Restart CTFd. Do not install this next to the older `geo_challenges` plugin. Both register a challenge type named `geo`.

## Creating a challenge

1. Challenges → Create Challenge → type **geo**
2. Choose **Static** or **Dynamic** scoring
3. Choose whether players can type coordinates. Search stays either way
4. Set the answer as a point plus radius, or draw a polygon
5. Save

## Solving a challenge

Players place a marker by clicking the map or using the search box. If typed coordinates are enabled, they can also fill in latitude and longitude. The answer is correct when the point is inside the tolerance radius, or inside the polygon.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

GPLv3. See the LICENSE file. Leaflet, Leaflet.draw, OpenStreetMap, and Leaflet Control Geocoder are used as in the original plugin.
