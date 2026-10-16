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
        """Only runs if real cache files are present on this machine.

        Verifies the post-intersection-splitting counts and graph connectivity.
        The Kurnool dataset produces 15,374 road segments from 5,962 OSM ways
        after ways are split at intersection nodes.
        """
        if not RAW_ROADS.exists() or not RAW_FACILITIES.exists():
            pytest.skip("Real OSM cache files not present")
        import networkx as nx
        s = DataStore()
        s.load_real()
        assert s.data_mode == "osm_real"
        # After intersection splitting, 5962 OSM ways → ~15374 routable segments.
        # Accept range to tolerate minor OSM data updates without breaking tests.
        assert 10000 < len(s.roads) < 25000, (
            f"Expected ~15374 road segments after splitting, got {len(s.roads)}"
        )
        assert len(s.facilities) > 10
        assert s.graph is not None
        # road_ids must follow the new osm-{way_id}-{seg_index} format
        sample_ids = [r["road_id"] for r in s.roads[:5]]
        import re
        pattern = re.compile(r"^osm-\d+-\d+$")
        for rid in sample_ids:
            assert pattern.match(rid), (
                f"road_id '{rid}' does not match expected osm-{{way_id}}-{{seg_idx}} format"
            )
        # Graph must be well-connected: largest SCC should cover >80% of nodes
        sccs = list(nx.strongly_connected_components(s.graph))
        largest_scc_pct = max(len(c) for c in sccs) / s.graph.number_of_nodes() * 100
        assert largest_scc_pct > 80, (
            f"Largest SCC covers only {largest_scc_pct:.1f}% of graph nodes — "
            f"graph may be poorly connected. Intersection splitting may have regressed."
        )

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

    def test_graph_remains_valid_after_report(self):
        """Graph must still be valid after a report is added.

        add_report no longer calls _rebuild() to avoid the ~75s
        spatial-matching pipeline running on every submission.
        The graph should be unchanged (same object, same node count).
        """
        s = DataStore()
        s.load_synthetic()
        graph_before = s.graph
        old_node_count = s.graph.number_of_nodes()
        s.add_report("road_hazard", None, 15.83, 78.035)
        assert s.graph is not None
        assert s.graph is graph_before, (
            "add_report must not replace the graph — _rebuild() must not be called"
        )
        assert s.graph.number_of_nodes() == old_node_count

    def test_add_report_does_not_trigger_rebuild(self):
        """add_report must store the report without calling _rebuild().

        Regression test for the demonstration blocker where every report
        submission triggered a ~75s full spatial-matching pipeline.
        """
        s = DataStore()
        s.load_synthetic()
        original_features = s.features  # same list object if no rebuild
        original_scores = s.scores
        s.add_report("other", "regression guard", 15.83, 78.03)
        assert s.features is original_features, (
            "_rebuild() was called — features list was replaced. "
            "add_report must not trigger a rebuild."
        )
        assert s.scores is original_scores, (
            "_rebuild() was called — scores list was replaced."
        )

    def test_report_id_is_unique(self):
        s = DataStore()
        s.load_synthetic()
        r1 = s.add_report("other", None, 15.83, 78.03)
        r2 = s.add_report("other", None, 15.83, 78.03)
        assert r1["report_id"] != r2["report_id"]
