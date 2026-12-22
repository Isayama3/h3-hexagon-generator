import csv
import json
import sys
from pathlib import Path

import h3
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import hexgen  # noqa: E402

SQUARE = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {"zone": "Zone A"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[31.0, 30.0], [31.2, 30.0], [31.2, 30.2], [31.0, 30.2], [31.0, 30.0]]],
            },
        }
    ],
}


@pytest.fixture
def run(tmp_path):
    """Run a command and return the path of the file it wrote."""
    def _run(*args, name="out.json"):
        out = tmp_path / name
        hexgen.main([*map(str, args), "-o", str(out)])
        return out
    return _run


@pytest.fixture
def zones(tmp_path):
    path = tmp_path / "zones.geojson"
    path.write_text(json.dumps(SQUARE), encoding="utf-8")
    return path


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["MV", "mdv", "Maldives"])
def test_countries_match_by_code_or_name(run, name):
    features = load(run("countries", name, "-r", 4))["features"]
    assert features
    assert all(h3.get_resolution(f["properties"]["h3_index"]) == 4 for f in features)


def test_cities(run):
    features = load(run("cities", "madrid", "-r", 5))["features"]
    assert features
    assert {f["properties"]["name"] for f in features} == {"MADRID"}


def test_geojson_with_custom_key_covers_the_area(run, zones):
    features = load(run("geojson", zones, "Zone A", "--key", "zone", "-r", 6))["features"]
    cells = {f["properties"]["h3_index"] for f in features}
    for lng, lat in SQUARE["features"][0]["geometry"]["coordinates"][0]:
        assert h3.latlng_to_cell(lat, lng, 6) in cells


def test_contain_full_keeps_fewer_cells_than_overlap(run, zones):
    args = ("geojson", zones, "--all", "-r", 7)
    full = load(run(*args, "--contain", "full", name="full.json"))["features"]
    overlap = load(run(*args, name="overlap.json"))["features"]
    assert 0 < len(full) < len(overlap)


@pytest.mark.parametrize("rings, expected", [(0, 1), (1, 7), (2, 19)])
def test_point_rings(run, rings, expected):
    features = load(run("point", 30.0444, 31.2357, "-r", 8, "--rings", rings))["features"]
    assert len(features) == expected


def test_merge_gives_one_outline(run):
    features = load(run("point", 30.0444, 31.2357, "-r", 8, "--rings", 2, "--merge"))["features"]
    assert len(features) == 1
    assert features[0]["properties"]["h3_index"] is None


def test_geojson_format(run):
    data = load(run("point", 30.0444, 31.2357, "-r", 8, "--rings", 0))
    ring = data["features"][0]["geometry"]["coordinates"][0]
    assert data["type"] == "FeatureCollection"
    assert ring[0] == ring[-1]
    assert ring[0] == pytest.approx([31.2357, 30.0444], abs=0.05)  # lng first


def test_lnglat_format(run):
    [ring] = load(run("point", 30.0444, 31.2357, "-r", 8, "--rings", 0, "-f", "lnglat"))
    assert ring[0] == pytest.approx([31.2357, 30.0444], abs=0.05)


def test_latlong_format(run):
    [ring] = load(run("point", 30.0444, 31.2357, "-r", 8, "--rings", 0, "-f", "latlong"))
    assert ring[0]["lat"] == pytest.approx(30.0444, abs=0.05)
    assert ring[0]["long"] == pytest.approx(31.2357, abs=0.05)


def test_csv_format(run):
    path = run("point", 30.0444, 31.2357, "-r", 8, "--rings", 0, "-f", "csv", name="out.csv")
    with open(path, newline="", encoding="utf-8") as f:
        [row] = csv.DictReader(f)
    assert row["name"] == "POINT"
    assert row["h3_index"] == h3.latlng_to_cell(30.0444, 31.2357, 8)
    assert len(json.loads(row["boundary_lnglat"])) >= 6


def test_list(capsys):
    hexgen.main(["countries", "--list"])
    assert "Egypt" in capsys.readouterr().out.splitlines()


@pytest.mark.parametrize("args", [
    ["countries"],
    ["countries", "NOT A COUNTRY"],
    ["point", "0", "0", "-r", "16"],
    ["geojson", "missing.geojson", "--all"],
])
def test_bad_input_exits_with_an_error(args):
    with pytest.raises(SystemExit) as e:
        hexgen.main(args)
    assert str(e.value).startswith("error:")
