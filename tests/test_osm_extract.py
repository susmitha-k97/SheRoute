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


# ---------------------------------------------------------------------------
# Facility extractor tests
# ---------------------------------------------------------------------------

from etl.extract.osm import (
    _nodes_to_facility_rows,
    extract_osm_facilities,
    load_osm_facilities_from_cache,
)


def _fac_node(node_id: int, amenity: str, lat: float = 15.83, lon: float = 78.03,
              name: str | None = None) -> dict:
    tags: dict = {"amenity": amenity}
    if name:
        tags["name"] = name
    return {"type": "node", "id": node_id, "lat": lat, "lon": lon, "tags": tags}


FACILITY_PAYLOAD = {
    "version": 0.6,
    "elements": [
        _fac_node(2001, "hospital", name="Kurnool General Hospital"),
        _fac_node(2002, "police", name="Kurnool Police Station"),
        _fac_node(2003, "pharmacy"),
        _fac_node(2004, "fire_station", name="Fire Station"),
        _fac_node(2005, "clinic", name="City Clinic"),
        # Should be ignored — not in FACILITY_TYPE_MAP
        _fac_node(2006, "restaurant", name="Biryani Palace"),
    ],
}


class TestNodesToFacilityRows:
    def test_returns_only_mapped_amenities(self):
        rows = _nodes_to_facility_rows(FACILITY_PAYLOAD["elements"])
        assert len(rows) == 5  # restaurant excluded

    def test_facility_id_prefixed_osm(self):
        rows = _nodes_to_facility_rows(FACILITY_PAYLOAD["elements"])
        assert all(r["facility_id"].startswith("osm-") for r in rows)

    def test_source_is_openstreetmap(self):
        rows = _nodes_to_facility_rows(FACILITY_PAYLOAD["elements"])
        assert all(r["source"] == "openstreetmap" for r in rows)

    def test_hospital_type_mapped(self):
        rows = _nodes_to_facility_rows(FACILITY_PAYLOAD["elements"])
        hospitals = [r for r in rows if r["facility_type"] == "hospital"]
        # hospital + clinic both map to "hospital"
        assert len(hospitals) == 2

    def test_police_type_mapped(self):
        rows = _nodes_to_facility_rows(FACILITY_PAYLOAD["elements"])
        police = [r for r in rows if r["facility_type"] == "police"]
        assert len(police) == 1
        assert police[0]["name"] == "Kurnool Police Station"

    def test_coordinates_preserved(self):
        rows = _nodes_to_facility_rows(FACILITY_PAYLOAD["elements"])
        hospital = next(r for r in rows if r["name"] == "Kurnool General Hospital")
        assert hospital["latitude"] == pytest.approx(15.83)
        assert hospital["longitude"] == pytest.approx(78.03)

    def test_geometry_is_point(self):
        from shapely.geometry import Point
        rows = _nodes_to_facility_rows(FACILITY_PAYLOAD["elements"])
        for row in rows:
            assert isinstance(row["geometry"], Point)

    def test_fallback_name_when_missing(self):
        """If no name tag exists, a fallback name must still be set."""
        rows = _nodes_to_facility_rows(FACILITY_PAYLOAD["elements"])
        pharmacy = next(r for r in rows if r["facility_type"] == "pharmacy")
        assert pharmacy["name"]  # not empty/None

    def test_node_without_lat_lon_skipped(self):
        elements = [{"type": "node", "id": 9999, "tags": {"amenity": "police"}}]
        rows = _nodes_to_facility_rows(elements)
        assert rows == []

    def test_empty_elements_returns_empty(self):
        assert _nodes_to_facility_rows([]) == []


class TestExtractOsmFacilities:
    def _mock_urlopen(self, payload: dict):
        raw = json.dumps(payload).encode("utf-8")
        mock_resp = MagicMock()
        mock_resp.__enter__ = MagicMock(return_value=mock_resp)
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_resp.read.return_value = raw
        return mock_resp

    def test_returns_facility_rows(self, tmp_path):
        mock_resp = self._mock_urlopen(FACILITY_PAYLOAD)
        with patch("urllib.request.urlopen", return_value=mock_resp):
            rows = extract_osm_facilities(output_path=tmp_path / "fac.json")
        assert len(rows) == 5

    def test_saves_raw_response(self, tmp_path):
        out = tmp_path / "fac.json"
        mock_resp = self._mock_urlopen(FACILITY_PAYLOAD)
        with patch("urllib.request.urlopen", return_value=mock_resp):
            extract_osm_facilities(output_path=out)
        assert out.exists()

    def test_network_error_raises(self, tmp_path):
        with patch("urllib.request.urlopen", side_effect=OSError("timeout")):
            with pytest.raises(ExtractError, match="Overpass API request failed"):
                extract_osm_facilities(output_path=tmp_path / "fac.json")


class TestLoadOsmFacilitiesFromCache:
    def test_loads_from_file(self, tmp_path):
        cache = tmp_path / "cached.json"
        cache.write_text(json.dumps(FACILITY_PAYLOAD), encoding="utf-8")
        rows = load_osm_facilities_from_cache(cache)
        assert len(rows) == 5

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(ExtractError, match="not found"):
            load_osm_facilities_from_cache(tmp_path / "nope.json")


# ---------------------------------------------------------------------------
# Intersection splitting tests (validates the graph connectivity fix)
# ---------------------------------------------------------------------------

class TestWaySplittingAtIntersections:
    """Validate that _ways_to_rows splits OSM ways at shared intersection nodes.

    Before the fix, ways were not split at mid-way intersection nodes, causing
    a nearly-disconnected routing graph (4184 SCCs, largest 38 nodes).
    After the fix: shared nodes become graph node endpoints, producing a
    properly connected graph (85 SCCs, largest 10667 nodes = 97.6%).
    """

    def test_way_not_split_when_no_shared_nodes(self):
        """A standalone way with no shared nodes stays as one segment."""
        payload = _overpass_payload(
            ways=[_way(1, [10, 11, 12], {"highway": "primary"})],
            nodes=[
                _node(10, 78.00, 15.80),
                _node(11, 78.01, 15.80),
                _node(12, 78.02, 15.80),
            ],
        )
        rows = _ways_to_rows(payload["elements"])
        assert len(rows) == 1
        assert rows[0]["road_id"] == "osm-1-0"

    def test_way_split_at_shared_midpoint_node(self):
        """Two ways sharing a mid-way node of the first way creates 2 segments."""
        # Way 1: nodes 10-11-12 (node 11 is also used by way 2)
        # Way 2: nodes 11-13
        payload = _overpass_payload(
            ways=[
                _way(1, [10, 11, 12], {"highway": "primary"}),
                _way(2, [11, 13],     {"highway": "secondary"}),
            ],
            nodes=[
                _node(10, 78.00, 15.80),
                _node(11, 78.01, 15.80),  # shared — must be a split point
                _node(12, 78.02, 15.80),
                _node(13, 78.01, 15.81),
            ],
        )
        rows = _ways_to_rows(payload["elements"])
        # Way 1 should be split into 2 segments: [10,11] and [11,12]
        # Way 2 stays as 1 segment: [11,13]
        way1_segs = [r for r in rows if r["road_id"].startswith("osm-1-")]
        way2_segs = [r for r in rows if r["road_id"].startswith("osm-2-")]
        assert len(way1_segs) == 2, f"Expected 2 segments for way 1, got {len(way1_segs)}"
        assert len(way2_segs) == 1, f"Expected 1 segment for way 2, got {len(way2_segs)}"

    def test_split_segments_share_endpoint_coordinates(self):
        """The split point node must be the endpoint of both resulting segments."""
        from shapely.geometry import LineString as LS
        payload = _overpass_payload(
            ways=[
                _way(1, [10, 11, 12], {"highway": "primary"}),
                _way(2, [11, 13],     {"highway": "secondary"}),
            ],
            nodes=[
                _node(10, 78.00, 15.80),
                _node(11, 78.01, 15.80),
                _node(12, 78.02, 15.80),
                _node(13, 78.01, 15.81),
            ],
        )
        rows = _ways_to_rows(payload["elements"])
        way1_segs = sorted([r for r in rows if r["road_id"].startswith("osm-1-")],
                           key=lambda r: r["road_id"])
        seg0_end   = list(way1_segs[0]["geometry"].coords)[-1]
        seg1_start = list(way1_segs[1]["geometry"].coords)[0]
        assert seg0_end == pytest.approx(seg1_start), \
            f"Segment end {seg0_end} must equal segment start {seg1_start}"

    def test_segment_ids_are_unique(self):
        """All road_ids produced by splitting must be unique."""
        payload = _overpass_payload(
            ways=[
                _way(1, [10, 11, 12, 13], {"highway": "primary"}),
                _way(2, [11, 14],         {"highway": "secondary"}),
                _way(3, [12, 15],         {"highway": "tertiary"}),
            ],
            nodes=[
                _node(10, 78.00, 15.80),
                _node(11, 78.01, 15.80),
                _node(12, 78.02, 15.80),
                _node(13, 78.03, 15.80),
                _node(14, 78.01, 15.81),
                _node(15, 78.02, 15.81),
            ],
        )
        rows = _ways_to_rows(payload["elements"])
        ids = [r["road_id"] for r in rows]
        assert len(ids) == len(set(ids)), f"Duplicate road_ids found: {ids}"

    def test_road_attributes_preserved_after_split(self):
        """Each sub-segment must inherit name, road_type, speed_limit from parent way."""
        payload = _overpass_payload(
            ways=[
                _way(1, [10, 11, 12], {"highway": "primary", "name": "MG Road", "maxspeed": "50"}),
                _way(2, [11, 13],     {"highway": "secondary"}),
            ],
            nodes=[
                _node(10, 78.00, 15.80),
                _node(11, 78.01, 15.80),
                _node(12, 78.02, 15.80),
                _node(13, 78.01, 15.81),
            ],
        )
        rows = _ways_to_rows(payload["elements"])
        way1_segs = [r for r in rows if r["road_id"].startswith("osm-1-")]
        for seg in way1_segs:
            assert seg["name"] == "MG Road"
            assert seg["road_type"] == "primary"
            assert seg["speed_limit"] == 50.0

    def test_graph_connected_after_split(self):
        """After splitting, two ways that cross at a mid-point produce a connected graph."""
        import networkx as nx
        from etl.transform import standardize_roads
        from routing.graph import build_graph

        payload = _overpass_payload(
            ways=[
                _way(1, [10, 11, 12], {"highway": "primary"}),
                _way(2, [11, 13],     {"highway": "secondary"}),
            ],
            nodes=[
                _node(10, 78.00, 15.80),
                _node(11, 78.01, 15.80),
                _node(12, 78.02, 15.80),
                _node(13, 78.01, 15.81),
            ],
        )
        rows = _ways_to_rows(payload["elements"])
        roads = standardize_roads(rows)
        graph = build_graph(roads)
        # All 4 unique coordinate nodes should be reachable within the same WCC
        wccs = list(nx.weakly_connected_components(graph))
        largest_wcc = max(wccs, key=len)
        assert len(largest_wcc) == graph.number_of_nodes(), \
            f"Graph should be fully connected, but largest WCC has {len(largest_wcc)}/{graph.number_of_nodes()} nodes"
