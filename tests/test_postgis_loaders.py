"""Tests for the three new PostGIS loaders: load_reports, load_features, load_scores.

Unit tests (no DB): mock psycopg.connect to verify call count and return value.
Integration tests: marked @pytest.mark.integration, skipped without DATABASE_URL.
"""

from __future__ import annotations

import os
from unittest.mock import MagicMock, call, patch

import pytest
from shapely.geometry import LineString, Point

from etl.load.postgis import load_features, load_reports, load_scores
from etl.transform import standardize_roads

# ---------------------------------------------------------------------------
# Minimal in-memory record builders (same shape the real pipeline produces)
# ---------------------------------------------------------------------------

def _report(report_id: str, lat: float = 15.83, lon: float = 78.03) -> dict:
    return {
        "report_id": report_id,
        "report_type": "poor_lighting",
        "description": "unit test record",
        "latitude": lat,
        "longitude": lon,
        "location": Point(lon, lat),
        "status": "open",
        "source": "synthetic_test",
    }


def _feature(road_id: str, acc_count: int = 0) -> dict:
    return {
        "feature_id": f"feat-{road_id}",
        "road_id": road_id,
        "accident_count": acc_count,
        "severity_score": 0.0,
        "facility_proximity": None,   # NULL is intentional when no facilities
        "lighting_indicator": None,   # NULL is intentional when no data
        "community_report_count": 0,
    }


def _score(road_id: str, risk: float = 0.3) -> dict:
    return {
        "score_id": f"score-{road_id}",
        "road_id": road_id,
        "risk_score": risk,
        "safety_score": 1.0 - risk,
        "model_version": "baseline_v1",
    }


# ---------------------------------------------------------------------------
# Helper: build a psycopg mock that works as a context manager
# ---------------------------------------------------------------------------

def _make_mock_conn():
    """Return a MagicMock that satisfies:
        with psycopg.connect(url) as conn:
            with conn.cursor() as cur:
                cur.execute(...)
            conn.commit()
    """
    mock_cur = MagicMock()
    mock_cur.__enter__ = MagicMock(return_value=mock_cur)
    mock_cur.__exit__ = MagicMock(return_value=False)

    mock_conn = MagicMock()
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)
    mock_conn.cursor.return_value = mock_cur

    return mock_conn, mock_cur


# ===========================================================================
# Unit tests — no real database
# ===========================================================================

class TestLoadReportsUnit:
    def test_returns_record_count(self):
        conn, cur = _make_mock_conn()
        with patch("etl.load.postgis._connect", return_value=conn):
            result = load_reports("postgresql://fake", [_report("r1"), _report("r2")])
        assert result == 2

    def test_empty_list_returns_zero(self):
        conn, _ = _make_mock_conn()
        with patch("etl.load.postgis._connect", return_value=conn):
            result = load_reports("postgresql://fake", [])
        assert result == 0

    def test_execute_called_once_per_record(self):
        conn, cur = _make_mock_conn()
        records = [_report("r1"), _report("r2"), _report("r3")]
        with patch("etl.load.postgis._connect", return_value=conn):
            load_reports("postgresql://fake", records)
        assert cur.execute.call_count == 3

    def test_commit_called(self):
        conn, _ = _make_mock_conn()
        with patch("etl.load.postgis._connect", return_value=conn):
            load_reports("postgresql://fake", [_report("r1")])
        conn.commit.assert_called_once()


class TestLoadFeaturesUnit:
    def test_returns_record_count(self):
        conn, _ = _make_mock_conn()
        with patch("etl.load.postgis._connect", return_value=conn):
            result = load_features("postgresql://fake", [_feature("road-a"), _feature("road-b")])
        assert result == 2

    def test_empty_list_returns_zero(self):
        conn, _ = _make_mock_conn()
        with patch("etl.load.postgis._connect", return_value=conn):
            result = load_features("postgresql://fake", [])
        assert result == 0

    def test_execute_called_once_per_record(self):
        conn, cur = _make_mock_conn()
        feats = [_feature(f"road-{i}") for i in range(5)]
        with patch("etl.load.postgis._connect", return_value=conn):
            load_features("postgresql://fake", feats)
        assert cur.execute.call_count == 5

    def test_null_lighting_accepted(self):
        """lighting_indicator=None must not raise; it maps to SQL NULL."""
        conn, cur = _make_mock_conn()
        feat = _feature("road-x")
        assert feat["lighting_indicator"] is None
        with patch("etl.load.postgis._connect", return_value=conn):
            load_features("postgresql://fake", [feat])
        # Verify None was passed through in the execute args
        args = cur.execute.call_args[0][1]  # positional tuple passed to execute
        assert args[5] is None  # index 5 = lighting_indicator

    def test_null_facility_proximity_accepted(self):
        """facility_proximity=None must not raise; it maps to SQL NULL."""
        conn, cur = _make_mock_conn()
        feat = _feature("road-y")
        assert feat["facility_proximity"] is None
        with patch("etl.load.postgis._connect", return_value=conn):
            load_features("postgresql://fake", [feat])
        args = cur.execute.call_args[0][1]
        assert args[4] is None  # index 4 = facility_proximity


class TestLoadScoresUnit:
    def test_returns_record_count(self):
        conn, _ = _make_mock_conn()
        with patch("etl.load.postgis._connect", return_value=conn):
            result = load_scores("postgresql://fake", [_score("road-a"), _score("road-b")])
        assert result == 2

    def test_empty_list_returns_zero(self):
        conn, _ = _make_mock_conn()
        with patch("etl.load.postgis._connect", return_value=conn):
            result = load_scores("postgresql://fake", [])
        assert result == 0

    def test_risk_and_safety_are_floats(self):
        """risk_score and safety_score must be passed as float, not raw dict values."""
        conn, cur = _make_mock_conn()
        with patch("etl.load.postgis._connect", return_value=conn):
            load_scores("postgresql://fake", [_score("road-a", risk=0.75)])
        args = cur.execute.call_args[0][1]
        # args: (score_id, road_id, risk_score, safety_score, model_version)
        assert isinstance(args[2], float)
        assert isinstance(args[3], float)
        assert abs(args[2] + args[3] - 1.0) < 1e-9

    def test_model_version_preserved(self):
        conn, cur = _make_mock_conn()
        with patch("etl.load.postgis._connect", return_value=conn):
            load_scores("postgresql://fake", [_score("road-a")])
        args = cur.execute.call_args[0][1]
        assert args[4] == "baseline_v1"


# ===========================================================================
# Integration tests — require a live PostGIS instance
# ===========================================================================

@pytest.mark.integration
class TestLoadersIntegration:
    """These tests require DATABASE_URL to point at a PostGIS instance
    with the SheRoute schema already applied (database/schema.sql).
    They are skipped automatically when DATABASE_URL is unset.
    """

    @pytest.fixture(autouse=True)
    def require_db(self):
        url = os.environ.get("DATABASE_URL")
        if not url:
            pytest.skip("DATABASE_URL not configured")
        self.db_url = url
        # Seed a road row that foreign-key constraints depend on
        self._seed_road()
        yield
        self._cleanup()

    def _seed_road(self):
        import psycopg
        from shapely import wkb
        line = LineString([(78.03, 15.83), (78.04, 15.83)])
        with psycopg.connect(self.db_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO roads (road_id, road_type, length_m, geometry, oneway)
                    VALUES (%s, %s, %s, ST_SetSRID(ST_GeomFromWKB(%s), 4326), %s)
                    ON CONFLICT (road_id) DO NOTHING
                    """,
                    ("integ-road-1", "primary", 1000.0, wkb.dumps(line), False),
                )
            conn.commit()

    def _cleanup(self):
        import psycopg
        with psycopg.connect(self.db_url) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM road_scores   WHERE road_id = 'integ-road-1'")
                cur.execute("DELETE FROM safety_features WHERE road_id = 'integ-road-1'")
                cur.execute("DELETE FROM community_reports WHERE report_id LIKE 'integ-%'")
                cur.execute("DELETE FROM roads WHERE road_id = 'integ-road-1'")
            conn.commit()

    def test_load_reports_roundtrip(self):
        import psycopg
        records = [_report("integ-rep-1"), _report("integ-rep-2")]
        count = load_reports(self.db_url, records)
        assert count == 2
        with psycopg.connect(self.db_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM community_reports WHERE report_id LIKE 'integ-%'"
                )
                assert cur.fetchone()[0] == 2

    def test_load_features_roundtrip(self):
        import psycopg
        feats = [_feature("integ-road-1", acc_count=3)]
        count = load_features(self.db_url, feats)
        assert count == 1
        with psycopg.connect(self.db_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT accident_count FROM safety_features WHERE road_id = 'integ-road-1'"
                )
                assert cur.fetchone()[0] == 3

    def test_load_scores_roundtrip(self):
        import psycopg
        scores = [_score("integ-road-1", risk=0.6)]
        count = load_scores(self.db_url, scores)
        assert count == 1
        with psycopg.connect(self.db_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT risk_score, safety_score FROM road_scores WHERE road_id = 'integ-road-1'"
                )
                row = cur.fetchone()
                assert abs(row[0] - 0.6) < 1e-9
                assert abs(row[1] - 0.4) < 1e-9

    def test_upsert_does_not_duplicate(self):
        """Loading the same score_id twice must not create a second row."""
        import psycopg
        scores = [_score("integ-road-1", risk=0.5)]
        load_scores(self.db_url, scores)
        load_scores(self.db_url, scores)
        with psycopg.connect(self.db_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM road_scores WHERE road_id = 'integ-road-1'"
                )
                assert cur.fetchone()[0] == 1
