from pathlib import Path

import pytest
from shapely.geometry import LineString, Point
from shapely.wkt import loads as load_wkt

from etl.common.errors import ExtractError, ValidationError
from etl.extract import extract_csv, extract_geojson
from etl.transform import standardize_accidents, standardize_roads

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "synthetic"


def test_extract_missing_file():
    with pytest.raises(ExtractError, match="not found"):
        extract_geojson(FIXTURES / "does-not-exist.geojson")


def test_extract_empty_csv(tmp_path):
    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(ExtractError, match="empty"):
        extract_csv(empty)


def test_roads_require_linestring():
    with pytest.raises(ValidationError, match="LineString"):
        standardize_roads(
            [{"road_id": "x", "geometry": Point(78.03, 15.83), "road_type": "primary"}]
        )


def test_duplicate_road_id():
    line = LineString([(78.03, 15.83), (78.04, 15.83)])
    with pytest.raises(ValidationError, match="duplicate"):
        standardize_roads(
            [
                {"road_id": "r", "geometry": line, "road_type": "primary", "speed_limit": 30},
                {"road_id": "r", "geometry": line, "road_type": "primary", "speed_limit": 30},
            ]
        )


def test_empty_geometry_rejected():
    empty = load_wkt("LINESTRING EMPTY")
    with pytest.raises(ValidationError, match="empty geometry"):
        standardize_roads(
            [{"road_id": "bad", "geometry": empty, "road_type": "service", "speed_limit": 10}]
        )


def test_accident_missing_coordinates():
    with pytest.raises(ValidationError, match="missing required field"):
        standardize_accidents([{"accident_id": "a1", "severity": 1}])


def test_accident_latitude_out_of_range():
    with pytest.raises(ValidationError, match="latitude"):
        standardize_accidents(
            [{"accident_id": "a1", "severity": 1, "latitude": 120, "longitude": 78}]
        )


def test_synthetic_roads_load():
    rows = extract_geojson(FIXTURES / "roads.geojson")
    roads = standardize_roads(rows)
    assert len(roads) == 4
    assert all(r["length_m"] > 0 for r in roads)
    assert all(r.get("source") == "synthetic_test" for r in roads)
