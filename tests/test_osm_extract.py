"""Unit tests for etl/extract/osm.py.

All tests run without a network connection — Overpass responses are
provided as in-memory fixtures.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from etl.common.errors import ExtractError
from etl.extract.osm import _ways_to_rows, extract_osm_roads, load_osm_roads_from_cache


# ---------------------------------------------------------------------------
# Minimal Overpass element fixtures
# ---------------------------------------------------------------------------

def _overpass_payload(ways: list[dict], nodes: list[dict]) -> dict:
    return {"version": 0.6, "elements": nodes + ways}


def _node(node_id: int, lon: float, lat: float) -> dict:
    return {"type": "node", "id": node_id, "lon": lon, "lat": lat}


def _way(way_id: int, node_ids: list[int], tags: dict | None = None) -> dict:
    return {"type": "way", "id": way_id, "nodes": node_ids, "tags": tags or {}}


# A simple two-segment Overpass response inside Kurnool bbox
SIMPLE_PAYLOAD = _overpass_payload(
    ways=[
        _way(1001, [1, 2], {"highway": "primary", "name": "NH 40", "maxspeed": "50"}),
        _way(1002, [2, 3], {"highway": "residential", "oneway": "yes"}),
    ],
    nodes=[
        _node(1, 78.03, 15.83),
        _node(2, 78.035, 15.83),
        _node(3, 78.04, 15.83),
    ],
)


# ---------------------------------------------------------------------------
# _ways_to_rows (pure parsing, no network)
# ---------------------------------------------------------------------------

class TestWaysToRows:
    def test_returns_one_row_per_way(self):
        rows = _ways_to_rows(SIMPLE_PAYLOAD["elements"])
        assert len(rows) == 2

    def test_road_id_prefixed_osm(self):
        rows = _ways_to_rows(SIMPLE_PAYLOAD["elements"])
        assert all(r["road_id"].startswith("osm-") for r in rows)

    def test_source_is_openstreetmap(self):
        rows = _ways_to_rows(SIMPLE_PAYLOAD["elements"])
        assert all(r["source"] == "openstreetmap" for r in rows)

    def test_name_extracted(self):
        rows = _ways_to_rows(SIMPLE_PAYLOAD["elements"])
        primary = next(r for r in rows if r["road_type"] == "primary")
        assert primary["name"] == "NH 40"

    def test_oneway_flag(self):
        rows = _ways_to_rows(SIMPLE_PAYLOAD["elements"])
        residential = next(r for r in rows if r["road_type"] == "residential")
        assert residential["oneway"] is True

    def test_speed_from_maxspeed_tag(self):
        rows = _ways_to_rows(SIMPLE_PAYLOAD["elements"])
        primary = next(r for r in rows if r["road_type"] == "primary")
        assert primary["speed_limit"] == 50.0

    def test_speed_fallback_when_no_maxspeed(self):
        rows = _ways_to_rows(SIMPLE_PAYLOAD["elements"])
        residential = next(r for r in rows if r["road_type"] == "residential")
        assert residential["speed_limit"] == 25.0  # OSM_SPEED_MAP default for residential

    def test_geometry_is_linestring(self):
        from shapely.geometry import LineString
        rows = _ways_to_rows(SIMPLE_PAYLOAD["elements"])
        for row in rows:
            assert isinstance(row["geometry"], LineString)

    def test_geometry_has_correct_endpoints(self):
        rows = _ways_to_rows(SIMPLE_PAYLOAD["elements"])
        primary = next(r for r in rows if r["road_type"] == "primary")
        coords = list(primary["geometry"].coords)
        assert coords[0] == pytest.approx((78.03, 15.83))
        assert coords[-1] == pytest.approx((78.035, 15.83))

    def test_way_with_missing_node_is_skipped(self):
        """A way that references a node not in the elements list must be skipped."""
        payload = _overpass_payload(
            ways=[_way(2001, [99, 100], {"highway": "primary"})],  # nodes 99, 100 absent
            nodes=[_node(1, 78.03, 15.83)],
        )
        rows = _ways_to_rows(payload["elements"])
        assert rows == []

    def test_empty_elements_returns_empty_list(self):
        assert _ways_to_rows([]) == []

    def test_only_nodes_no_ways_returns_empty(self):
        elements = [_node(1, 78.03, 15.83), _node(2, 78.04, 15.83)]
        assert _ways_to_rows(elements) == []

    def test_mph_speed_converted_to_kmh(self):
        payload = _overpass_payload(
            ways=[_way(3001, [1, 2], {"highway": "primary", "maxspeed": "30 mph"})],
            nodes=[_node(1, 78.03, 15.83), _node(2, 78.04, 15.83)],
        )
        rows = _ways_to_rows(payload["elements"])
        assert rows[0]["speed_limit"] == pytest.approx(30 * 1.60934, rel=1e-3)

    def test_non_numeric_maxspeed_falls_back(self):
        """Non-numeric maxspeed tags (e.g. 'IN:urban') must not raise."""
        payload = _overpass_payload(
            ways=[_way(4001, [1, 2], {"highway": "primary", "maxspeed": "IN:urban"})],
            nodes=[_node(1, 78.03, 15.83), _node(2, 78.04, 15.83)],
        )
        rows = _ways_to_rows(payload["elements"])
        # Falls back to OSM_SPEED_MAP["primary"] = 50
        assert rows[0]["speed_limit"] == 50.0


# ---------------------------------------------------------------------------
# extract_osm_roads (mocked network)
# ---------------------------------------------------------------------------

class TestExtractOsmRoads:
    def _mock_urlopen(self, payload: dict):
        """Return a context-manager mock that yields the given payload as bytes."""
        raw = json.dumps(payload).encode("utf-8")
        mock_resp = MagicMock()
        mock_resp.__enter__ = MagicMock(return_value=mock_resp)
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_resp.read.return_value = raw
        return mock_resp

    def test_returns_rows_from_response(self, tmp_path):
        mock_resp = self._mock_urlopen(SIMPLE_PAYLOAD)
        with patch("urllib.request.urlopen", return_value=mock_resp):
            rows = extract_osm_roads(output_path=tmp_path / "raw.json")
        assert len(rows) == 2

    def test_saves_raw_response(self, tmp_path):
        out = tmp_path / "raw.json"
        mock_resp = self._mock_urlopen(SIMPLE_PAYLOAD)
        with patch("urllib.request.urlopen", return_value=mock_resp):
            extract_osm_roads(output_path=out)
        assert out.exists()
        saved = json.loads(out.read_text())
        assert "elements" in saved

    def test_network_error_raises_extract_error(self, tmp_path):
        with patch("urllib.request.urlopen", side_effect=OSError("timeout")):
            with pytest.raises(ExtractError, match="Overpass API request failed"):
                extract_osm_roads(output_path=tmp_path / "raw.json")

    def test_invalid_json_raises_extract_error(self, tmp_path):
        mock_resp = MagicMock()
        mock_resp.__enter__ = MagicMock(return_value=mock_resp)
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_resp.read.return_value = b"NOT JSON {"
        with patch("urllib.request.urlopen", return_value=mock_resp):
            with pytest.raises(ExtractError, match="not valid JSON"):
                extract_osm_roads(output_path=tmp_path / "raw.json")

    def test_missing_elements_key_raises_extract_error(self, tmp_path):
        mock_resp = self._mock_urlopen({"version": 0.6})  # no 'elements'
        with patch("urllib.request.urlopen", return_value=mock_resp):
            with pytest.raises(ExtractError, match="missing 'elements'"):
                extract_osm_roads(output_path=tmp_path / "raw.json")


# ---------------------------------------------------------------------------
# load_osm_roads_from_cache
# ---------------------------------------------------------------------------

class TestLoadOsmRoadsFromCache:
    def test_loads_from_file(self, tmp_path):
        cache = tmp_path / "cached.json"
        cache.write_text(json.dumps(SIMPLE_PAYLOAD), encoding="utf-8")
        rows = load_osm_roads_from_cache(cache)
        assert len(rows) == 2

    def test_missing_file_raises_extract_error(self, tmp_path):
        with pytest.raises(ExtractError, match="not found"):
            load_osm_roads_from_cache(tmp_path / "does_not_exist.json")

    def test_invalid_json_raises_extract_error(self, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text("{broken", encoding="utf-8")
        with pytest.raises(ExtractError, match="not valid JSON"):
            load_osm_roads_from_cache(bad)

    def test_missing_elements_raises_extract_error(self, tmp_path):
        cache = tmp_path / "no_elements.json"
        cache.write_text(json.dumps({"version": 0.6}), encoding="utf-8")
        with pytest.raises(ExtractError, match="missing 'elements'"):
            load_osm_roads_from_cache(cache)
