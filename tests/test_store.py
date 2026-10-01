"""Tests for DataStore — synthetic loading, real loading, fallback, add_report."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from backend.services.store import DataStore

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "synthetic"
RAW_ROADS = Path(__file__).resolve().parents[1] / "data" / "raw" / "roads" / "kurnool_roads_raw.json"
RAW_FACILITIES = Path(__file__).resolve().parents[1] / "data" / "raw" / "facilities" / "kurnool_facilities_raw.json"


class TestLoadSynthetic:
    def test_data_mode_is_synthetic_test(self):
        s = DataStore()
        s.load_synthetic()
        assert s.data_mode == "synthetic_test"

    def test_loads_four_roads(self):
        s = DataStore()
        s.load_synthetic()
        assert len(s.roads) == 4

    def test_graph_is_built(self):
        s = DataStore()
        s.load_synthetic()
        assert s.graph is not None
        assert s.graph.number_of_nodes() > 0

    def test_scores_count_matches_roads(self):
        s = DataStore()
        s.load_synthetic()
        assert len(s.scores) == len(s.roads)

    def test_features_count_matches_roads(self):
        s = DataStore()
        s.load_synthetic()
        assert len(s.features) == len(s.roads)


class TestLoadReal:
    def test_loads_real_data_when_cache_exists(self):
        """Only runs if real cache files are present on this machine."""
        if not RAW_ROADS.exists() or not RAW_FACILITIES.exists():
            pytest.skip("Real OSM cache files not present")
        s = DataStore()
        s.load_real()
        assert s.data_mode == "osm_real"
        assert len(s.roads) > 100          # real data has thousands
        assert len(s.facilities) > 10
        assert s.graph is not None

    def test_falls_back_to_synthetic_when_roads_missing(self, tmp_path):
        """When RAW_ROADS doesn't exist, load_real must fall back to synthetic."""
        import backend.services.store as store_module
        with patch.object(store_module, "RAW_ROADS", tmp_path / "missing_roads.json"):
            s = DataStore()
            s.load_real()
        assert s.data_mode == "synthetic_test"
        assert len(s.roads) == 4

    def test_falls_back_to_synthetic_when_facilities_missing(self, tmp_path):
        """When RAW_FACILITIES doesn't exist, load_real must fall back."""
        import backend.services.store as store_module
        with patch.object(store_module, "RAW_FACILITIES", tmp_path / "missing_fac.json"):
            s = DataStore()
            s.load_real()
        assert s.data_mode == "synthetic_test"


class TestAddReport:
    def test_report_is_stored(self):
        s = DataStore()
        s.load_synthetic()
        initial_count = len(s.reports)
        rec = s.add_report("poor_lighting", "test description", 15.83, 78.03)
        assert len(s.reports) == initial_count + 1
        assert rec["source"] == "user_submitted"
        assert rec["status"] == "open"

    def test_graph_rebuilt_after_report(self):
        s = DataStore()
        s.load_synthetic()
        old_node_count = s.graph.number_of_nodes()
        s.add_report("road_hazard", None, 15.83, 78.035)
        # Graph should still be valid after rebuild
        assert s.graph is not None
        assert s.graph.number_of_nodes() == old_node_count

    def test_report_id_is_unique(self):
        s = DataStore()
        s.load_synthetic()
        r1 = s.add_report("other", None, 15.83, 78.03)
        r2 = s.add_report("other", None, 15.83, 78.03)
        assert r1["report_id"] != r2["report_id"]
