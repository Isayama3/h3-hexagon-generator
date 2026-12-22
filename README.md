# H3 Hexagon Generator

Generate [H3](https://h3geo.org/) hexagon polygons that cover a country, a city, any GeoJSON area, or the area around a point, and preview them on a map.

![Egypt covered with H3 hexagons at resolution 4, in the map viewer](docs/map.png)

![H3 v4](https://img.shields.io/badge/H3-v4-blue) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue) ![MIT license](https://img.shields.io/badge/license-MIT-green)

Use it for delivery or service zones, coverage maps, spatial aggregation, or anywhere you need a hexagon grid over a real place.

## Features

- **Countries** by ISO code (`EG`, `EGY`) or English name (`Egypt`)
- **Cities** by name, from about 34,000 city outlines
- **Any GeoJSON file**: match features on any property
- **Point mode**: a hexagon disk around a lat/lng
- **Exact coverage**: every cell that touches the area is included, small islands too
- **Merge** the cells into a single outline per area
- Output as **GeoJSON**, `[lng, lat]` rings, `{lat, long}` objects, or **CSV**
- A **map viewer** in one HTML file, with no build step

## Quick start

```bash
git clone https://github.com/Isayama3/h3-hexagon-generator.git
cd h3-hexagon-generator
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python hexgen.py countries MV --resolution 5
```

This writes `output/hexagons.geojson`. To see it on a map, serve the folder and open the viewer:

```bash
python -m http.server 8000
# open http://localhost:8000
```

The viewer loads `output/hexagons.geojson` by default. You can also open another file with the picker, or pass one in the URL: `http://localhost:8000/?file=output/other.geojson`.

## Usage

```
python hexgen.py <command> [options]
```

| Command | What it covers |
|---|---|
| `countries NAME...` | Countries by ISO A2, ISO A3 or English name |
| `cities NAME...` | City boundaries by name |
| `geojson FILE NAME...` | Features of your own GeoJSON file |
| `point LAT LNG` | The cell containing the point, plus `--rings` rings of neighbours |

### Options

| Option | Default | Description |
|---|---|---|
| `-r`, `--resolution` | `5` | H3 resolution, from `0` (huge) to `15` (tiny). See the [table below](#choosing-a-resolution) |
| `-f`, `--format` | `geojson` | `geojson`, `lnglat`, `latlong` or `csv` |
| `-o`, `--output` | `output/hexagons.<ext>` | Output file |
| `--merge` | off | Dissolve the cells into one outline per area |
| `--contain` | `overlap` | Which cells to keep: `overlap` (touching the area), `center` (centre inside), `full` (fully inside), `bbox_overlap` |
| `--all` | | Use every feature in the source |
| `--list` | | Print the available names and exit |
| `--key PROP` | `name` | `geojson` only: the property to match names on (repeatable) |
| `--rings N` | `1` | `point` only: how many rings of neighbours to add |

Names are case-insensitive. Progress and warnings go to stderr.

### Examples

```bash
# Several countries in one file
python hexgen.py countries EG SA AE -r 4

# A city at a finer resolution, as {lat, long} objects
python hexgen.py cities "SAN FRANCISCO" -r 8 -f latlong -o output/sf.json

# One merged outline of Egypt's hexagon coverage
python hexgen.py countries Egypt -r 5 --merge

# Your own file: match on the "zone_name" property
python hexgen.py geojson my_zones.geojson "Zone A" "Zone B" --key zone_name

# A synthetic area around a point (useful when a city has no outline)
python hexgen.py point 52.3676 4.9041 -r 8 --rings 2 --merge

# Find the exact name or code to use
python hexgen.py countries --list
python hexgen.py cities --list | grep -i cairo
```

> **Duplicate city names:** `cities` merges every feature with that name. For example, `MADRID` matches both Madrid in Spain and Madrid in Iowa. To get just one, extract that feature into its own GeoJSON file and use the `geojson` command.

### Output formats

**`geojson`** (default): a `FeatureCollection` with one `Polygon` per cell and these properties:
```json
{ "name": "MV", "h3_index": "8561...fff", "resolution": 5 }
```

**`lnglat`**: a list of rings in `[lng, lat]` order:
```json
[[[73.25, 6.27], [73.22, 6.36], ...], ...]
```

**`latlong`**: a list of rings of `{lat, long}` objects, a common shape for mobile map SDKs:
```json
[[{"lat": 6.27, "long": 73.25}, ...], ...]
```

**`csv`**: the columns `name`, `h3_index` and `boundary_lnglat`, with the ring stored as a JSON string.

Each ring is closed: the last point repeats the first. With `--merge`, `h3_index` is empty and each polygon is an outline.

## Choosing a resolution

| Resolution | Avg. cell area | Avg. edge length | Good for |
|---|---|---|---|
| 3 | 12,393 km² | 69 km | Continents, large countries |
| 4 | 1,770 km² | 26 km | Countries |
| 5 | 253 km² | 9.9 km | Countries, regions |
| 6 | 36 km² | 3.7 km | Regions, large cities |
| 7 | 5.2 km² | 1.4 km | Cities |
| 8 | 0.74 km² | 530 m | Neighbourhoods |
| 9 | 0.11 km² | 200 m | Streets, blocks |

The cell count grows about 7× with each step. A large country at resolution 8 or higher can produce millions of cells, so start low.

## Docker

```bash
docker build -t hexgen .
docker run --rm -v "$PWD/output:/app/output" hexgen countries MV -r 5
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

GitHub Actions runs the tests on Python 3.10 and 3.13 on every push.

## Project layout

```
hexgen.py           # the CLI
index.html          # map viewer (Leaflet + OpenStreetMap)
tests/              # pytest tests for the commands and output formats
data/
  countries.geojson # 255 country outlines (ADMIN, ISO_A3, ISO_A2)
  cities.geojson    # ~34k city outlines (NAME)
  LICENSE-cities    # Apache-2.0 license for cities.geojson
output/             # generated files (git-ignored)
```

## Data sources

- `data/countries.geojson`: country outlines from [datasets/geo-countries](https://github.com/datasets/geo-countries), derived from [Natural Earth](https://www.naturalearthdata.com/). Public domain ([ODC-PDDL](https://opendatacommons.org/licenses/pddl/)).
- `data/cities.geojson`: city outlines from [drei01/geojson-world-cities](https://github.com/drei01/geojson-world-cities) ([Apache-2.0](data/LICENSE-cities)), originally sourced from VDS Technologies. Each feature has only a `NAME`, and many names repeat.

The boundaries are simplified and are not authoritative. Check them before using them for anything legal or political.

## Contributing

Issues and pull requests are welcome. Keep `hexgen.py` dependency-light: it only needs `h3`.

## License

The code is released under the [MIT License](LICENSE). The datasets keep their own licenses, listed above.
