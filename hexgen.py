#!/usr/bin/env python3
"""Generate H3 hexagon polygons that cover countries, cities, any GeoJSON area,
or the neighbourhood of a point.

Examples:
    python hexgen.py countries MV EG --resolution 5
    python hexgen.py cities MADRID PARIS --resolution 7 --format latlong
    python hexgen.py geojson my_areas.geojson --key name "Zone A"
    python hexgen.py point 52.3676 4.9041 --resolution 8 --rings 2 --merge
    python hexgen.py countries --list
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import h3

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"

# Built-in datasets: file and the feature properties a name can match against.
PRESETS = {
    "countries": {
        "source": DATA_DIR / "countries.geojson",
        "keys": ["ISO_A2", "ISO_A3", "ADMIN"],
        "label": "ADMIN",
    },
    "cities": {
        "source": DATA_DIR / "cities.geojson",
        "keys": ["NAME"],
        "label": "NAME",
    },
}

FORMATS = ("geojson", "lnglat", "latlong", "csv")
CONTAIN_MODES = ("overlap", "center", "full", "bbox_overlap")


# --------------------------------------------------------------------------- #
# Cell generation
# --------------------------------------------------------------------------- #

def load_features(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("type") != "FeatureCollection" or "features" not in data:
        sys.exit(f"error: {path} is not a GeoJSON FeatureCollection")
    return data["features"]


def match_features(features, keys, names, select_all=False):
    """Return {label_value: [features]} for features whose properties match."""
    wanted = {n.strip().upper() for n in names}
    matched: dict[str, list[dict]] = {}
    for feature in features:
        props = feature.get("properties") or {}
        values = [str(props[k]).strip().upper() for k in keys if props.get(k) is not None]
        hit = next((v for v in values if v in wanted), None)
        if select_all or hit:
            label = hit or (values[0] if values else "UNKNOWN")
            matched.setdefault(label, []).append(feature)
    return matched


def cells_for_geometry(geometry: dict, resolution: int, contain: str) -> set[str]:
    if not geometry or geometry.get("type") not in ("Polygon", "MultiPolygon"):
        return set()
    shape = h3.geo_to_h3shape(geometry)
    if contain == "center":
        return set(h3.h3shape_to_cells(shape, resolution))
    return set(h3.h3shape_to_cells_experimental(shape, resolution, contain=contain))


def cells_for_area(features, keys, names, resolution, contain, select_all=False):
    """Return a list of (label, set_of_cells)."""
    matched = match_features(features, keys, names, select_all)
    missing = {n.strip().upper() for n in names} - set(matched)
    for name in sorted(missing):
        print(f"warning: no feature matches '{name}'", file=sys.stderr)

    results = []
    for label, feats in matched.items():
        cells: set[str] = set()
        for feat in feats:
            cells |= cells_for_geometry(feat.get("geometry"), resolution, contain)
        note = f" ({len(feats)} features)" if len(feats) > 1 else ""
        print(f"{label}{note}: {len(cells)} cells", file=sys.stderr)
        results.append((label, cells))
    return results


def cells_for_point(lat, lng, resolution, rings):
    return set(h3.grid_disk(h3.latlng_to_cell(lat, lng, resolution), rings))


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #

def cell_ring(cell: str) -> list[list[float]]:
    """Closed [lng, lat] ring for one cell (GeoJSON order)."""
    ring = [[lng, lat] for lat, lng in h3.cell_to_boundary(cell)]
    return ring + [ring[0]]


def build_polygons(results, merge):
    """Return a list of (label, h3_index_or_None, [lng, lat] ring)."""
    polygons = []
    for label, cells in results:
        if merge:
            shape = h3.cells_to_h3shape(sorted(cells))
            geo = shape.__geo_interface__
            parts = [geo["coordinates"]] if geo["type"] == "Polygon" else geo["coordinates"]
            for part in parts:
                # Outer ring only: merged outlines of contiguous areas rarely have holes.
                polygons.append((label, None, [list(p) for p in part[0]]))
        else:
            for cell in sorted(cells):
                polygons.append((label, cell, cell_ring(cell)))
    return polygons


def write_output(polygons, fmt, out: Path, resolution):
    out.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "geojson":
        data = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": label, "h3_index": cell, "resolution": resolution},
                    "geometry": {"type": "Polygon", "coordinates": [ring]},
                }
                for label, cell, ring in polygons
            ],
        }
        out.write_text(json.dumps(data), encoding="utf-8")
    elif fmt == "lnglat":
        out.write_text(json.dumps([ring for _, _, ring in polygons]), encoding="utf-8")
    elif fmt == "latlong":
        data = [[{"lat": lat, "long": lng} for lng, lat in ring] for _, _, ring in polygons]
        out.write_text(json.dumps(data), encoding="utf-8")
    elif fmt == "csv":
        with open(out, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["name", "h3_index", "boundary_lnglat"])
            for label, cell, ring in polygons:
                writer.writerow([label, cell or "", json.dumps(ring)])
    print(f"wrote {len(polygons)} polygons to {out}", file=sys.stderr)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def list_names(features, label_key):
    for name in sorted({str((f.get("properties") or {}).get(label_key, "")) for f in features}):
        print(name)


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-r", "--resolution", type=int, default=5,
                        help="H3 resolution 0 (huge) to 15 (tiny). Default: 5")
    common.add_argument("-f", "--format", choices=FORMATS, default="geojson",
                        help="output format. Default: geojson")
    common.add_argument("-o", "--output", type=Path,
                        help="output file. Default: output/hexagons.<ext>")
    common.add_argument("--merge", action="store_true",
                        help="dissolve the cells into one outline per area")

    area = argparse.ArgumentParser(add_help=False)
    area.add_argument("names", nargs="*", help="names or codes to match (case-insensitive)")
    area.add_argument("--all", action="store_true", help="use every feature in the source")
    area.add_argument("--list", action="store_true", help="list available names and exit")
    area.add_argument("--contain", choices=CONTAIN_MODES, default="overlap",
                      help="which cells to keep: overlap (touching the area, default), "
                           "center (cell centre inside), full (cell fully inside), bbox_overlap")

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("countries", parents=[common, area],
                   help="countries by ISO A2/A3 code or English name")
    sub.add_parser("cities", parents=[common, area], help="city boundaries by name")

    # A parent parser, so that the file comes before the names on the command line.
    source = argparse.ArgumentParser(add_help=False)
    source.add_argument("source", type=Path, help="path to a GeoJSON file")

    geo = sub.add_parser("geojson", parents=[common, source, area],
                         help="any GeoJSON FeatureCollection")
    geo.add_argument("--key", action="append", default=None,
                     help="feature property to match names against (repeatable). Default: name")

    point = sub.add_parser("point", parents=[common], help="hexagons around a lat/lng point")
    point.add_argument("lat", type=float)
    point.add_argument("lng", type=float)
    point.add_argument("--rings", type=int, default=1, help="rings of neighbours. Default: 1")
    point.add_argument("--name", default="POINT", help="label for the output. Default: POINT")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    if not 0 <= args.resolution <= 15:
        sys.exit("error: --resolution must be between 0 and 15")

    if args.command == "point":
        results = [(args.name, cells_for_point(args.lat, args.lng, args.resolution, args.rings))]
    else:
        if args.command == "geojson":
            source, keys = args.source, args.key or ["name"]
            label_key = keys[0]
        else:
            preset = PRESETS[args.command]
            source, keys, label_key = preset["source"], preset["keys"], preset["label"]
        if not source.is_file():
            sys.exit(f"error: {source} not found")

        features = load_features(source)
        if args.list:
            list_names(features, label_key)
            return
        if not args.names and not args.all:
            sys.exit("error: give at least one name, or --all, or --list")
        results = cells_for_area(features, keys, args.names, args.resolution, args.contain, args.all)

    if not any(cells for _, cells in results):
        sys.exit("error: no cells generated")

    ext = {"geojson": "geojson", "lnglat": "json", "latlong": "json", "csv": "csv"}[args.format]
    out = args.output or ROOT / "output" / f"hexagons.{ext}"
    write_output(build_polygons(results, args.merge), args.format, out, args.resolution)


if __name__ == "__main__":
    main()
