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


# ---------------------------------------------------------------------------
# Report persistence tests
# ---------------------------------------------------------------------------

import json
from backend.services.store import _load_persisted_reports, _save_reports


class TestReportPersistence:
    """Verify that community reports survive a DataStore recreation (restart)."""

    def test_add_report_creates_json_file(self, tmp_path):
        """Submitting a report must create the JSON persistence file."""
        import backend.services.store as store_module
        rp = tmp_path / "reports.json"
        with patch.object(store_module, "REPORTS_JSON", rp):
            s = DataStore()
            s.load_synthetic()
            s.add_report("poor_lighting", "test", 15.83, 78.03)
        assert rp.exists(), "reports.json was not created after add_report"

    def test_report_survives_datastore_recreation(self, tmp_path):
        """A submitted report must be present after creating a new DataStore
        (simulating a backend restart)."""
        import backend.services.store as store_module
        with patch.object(store_module, "REPORTS_JSON", tmp_path / "reports.json"):
            s1 = DataStore()
            s1.load_synthetic()
            rec = s1.add_report("road_hazard", "restart test", 15.83, 78.04)
            report_id = rec["report_id"]

            # Simulate restart: create a fresh DataStore and reload inside same patch.
            s2 = DataStore()
            s2.load_synthetic()

        ids = [r["report_id"] for r in s2.reports]
        assert report_id in ids, (
            f"Report {report_id} was not restored after DataStore recreation. "
            f"Found: {ids}"
        )

    def test_multiple_reports_all_persisted(self, tmp_path):
        """All submitted reports must survive a DataStore recreation."""
        import backend.services.store as store_module
        ids = set()
        with patch.object(store_module, "REPORTS_JSON", tmp_path / "reports.json"):
            s1 = DataStore()
            s1.load_synthetic()
            for i in range(3):
                rec = s1.add_report("other", f"report {i}", 15.83 + i * 0.001, 78.03)
                ids.add(rec["report_id"])

            s2 = DataStore()
            s2.load_synthetic()

        restored_ids = {r["report_id"] for r in s2.reports if r.get("source") == "user_submitted"}
        assert ids == restored_ids, (
            f"Not all reports were restored. Missing: {ids - restored_ids}"
        )

    def test_no_duplicate_reports_on_reload(self, tmp_path):
        """Loading persisted reports must not create duplicates."""
        import backend.services.store as store_module
        with patch.object(store_module, "REPORTS_JSON", tmp_path / "reports.json"):
            s1 = DataStore()
            s1.load_synthetic()
            s1.add_report("poor_lighting", "dup test", 15.83, 78.03)

            s2 = DataStore()
            s2.load_synthetic()
            # Reload a second time — still no duplicates.
            s2.load_synthetic()

        user_reports = [r for r in s2.reports if r.get("source") == "user_submitted"]
        ids = [r["report_id"] for r in user_reports]
        assert len(ids) == len(set(ids)), f"Duplicate report_ids found: {ids}"

    def test_corrupted_json_does_not_crash_startup(self, tmp_path):
        """A corrupted JSON file must be silently ignored at startup."""
        rp = tmp_path / "reports.json"
        rp.write_text("{not valid json[[[", encoding="utf-8")

        import backend.services.store as store_module
        with patch.object(store_module, "REPORTS_JSON", rp):
            s = DataStore()
            s.load_synthetic()   # Must not raise

        # Store must still function normally.
        assert s.data_mode == "synthetic_test"
        assert len(s.roads) == 4

    def test_empty_json_file_does_not_crash_startup(self, tmp_path):
        """An empty JSON file must be treated as no persisted reports."""
        rp = tmp_path / "reports.json"
        rp.write_text("", encoding="utf-8")

        import backend.services.store as store_module
        with patch.object(store_module, "REPORTS_JSON", rp):
            s = DataStore()
            s.load_synthetic()

        assert s.data_mode == "synthetic_test"

    def test_missing_json_file_does_not_crash_startup(self, tmp_path):
        """When no JSON file exists, startup must succeed normally."""
        rp = tmp_path / "nonexistent_reports.json"

        import backend.services.store as store_module
        with patch.object(store_module, "REPORTS_JSON", rp):
            s = DataStore()
            s.load_synthetic()

        assert s.data_mode == "synthetic_test"

    def test_persisted_report_has_correct_fields(self, tmp_path):
        """Restored report must have all required fields including Shapely geometry."""
        from shapely.geometry import Point
        import backend.services.store as store_module
        with patch.object(store_module, "REPORTS_JSON", tmp_path / "reports.json"):
            s1 = DataStore()
            s1.load_synthetic()
            s1.add_report("harassment_concern", "field check", 15.825, 78.037)

            s2 = DataStore()
            s2.load_synthetic()

        user = [r for r in s2.reports if r.get("source") == "user_submitted"]
        assert len(user) == 1
        r = user[0]
        assert r["report_type"] == "harassment_concern"
        assert r["description"] == "field check"
        assert abs(r["latitude"] - 15.825) < 1e-6
        assert abs(r["longitude"] - 78.037) < 1e-6
        assert r["status"] == "open"
        assert r["source"] == "user_submitted"
        assert isinstance(r["location"], Point), "Shapely geometry was not reconstructed"

    def test_synthetic_fixture_reports_not_duplicated_in_json(self, tmp_path):
        """Synthetic fixture reports (source=synthetic_test) must not be
        written to or read from the JSON persistence file."""
        import backend.services.store as store_module
        rp = tmp_path / "reports.json"
        with patch.object(store_module, "REPORTS_JSON", rp):
            s = DataStore()
            s.load_synthetic()
            # Submit one user report to trigger a save.
            s.add_report("road_hazard", "user report", 15.83, 78.03)

        saved = json.loads(rp.read_text(encoding="utf-8"))
        sources = [row.get("source") for row in saved]
        assert "synthetic_test" not in sources, (
            "Synthetic fixture reports were written to the JSON file — "
            "they should only appear for source='user_submitted'."
        )

    def test_save_reports_atomic(self, tmp_path):
        """_save_reports must write atomically (no .tmp file left behind)."""
        rp = tmp_path / "reports.json"
        rows = [
            {"report_id": "usr-abc", "report_type": "other",
             "description": None, "latitude": 15.83, "longitude": 78.03,
             "status": "open", "source": "user_submitted"},
        ]
        _save_reports(rows, path=rp)
        assert rp.exists()
        tmp_files = list(tmp_path.glob("*.tmp"))
        assert tmp_files == [], f"Leftover temp file(s) found: {tmp_files}"

    def test_load_persisted_reports_returns_empty_when_no_file(self, tmp_path):
        result = _load_persisted_reports(path=tmp_path / "none.json")
        assert result == []

    def test_load_persisted_reports_skips_bad_coordinates(self, tmp_path):
        rp = tmp_path / "reports.json"
        rp.write_text(
            json.dumps([
                {"report_id": "good-1", "report_type": "other",
                 "latitude": 15.83, "longitude": 78.03,
                 "status": "open", "source": "user_submitted"},
                {"report_id": "bad-2", "report_type": "other",
                 "latitude": "not-a-number", "longitude": 78.03,
                 "status": "open", "source": "user_submitted"},
            ]),
            encoding="utf-8",
        )
        result = _load_persisted_reports(path=rp)
        assert len(result) == 1
        assert result[0]["report_id"] == "good-1"
