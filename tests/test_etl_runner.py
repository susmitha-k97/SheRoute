"""Tests for the ETL runner CLI (etl/run_etl.py).

All tests use --dry-run so no database is required.
Integration tests (actual DB load) are marked @pytest.mark.integration.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from etl.run_etl import _build_parser, run

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "synthetic"
ROADS_GJ = str(FIXTURES / "roads.geojson")
ACCIDENTS_GJ = str(FIXTURES / "accidents.geojson")
FACILITIES_GJ = str(FIXTURES / "facilities.geojson")
REPORTS_CSV = str(FIXTURES / "community_reports.csv")


def _args(**kwargs) -> argparse.Namespace:
    """Build a Namespace as if parsed from the command line."""
    defaults = {
        "roads": None,
        "osm_roads": False,
        "accidents": None,
        "facilities": None,
        "osm_facilities": False,
        "reports": None,
        "database_url": None,
        "dry_run": True,
        "log_level": "WARNING",  # keep test output quiet
    }
    defaults.update(kwargs)
    return argparse.Namespace(**defaults)


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

class TestArgParser:
    def test_parser_builds(self):
        parser = _build_parser()
        assert parser is not None

    def test_dry_run_flag(self):
        parser = _build_parser()
        ns = parser.parse_args(["--roads", "x.geojson", "--dry-run"])
        assert ns.dry_run is True

    def test_osm_roads_flag(self):
        parser = _build_parser()
        ns = parser.parse_args(["--osm-roads", "--dry-run"])
        assert ns.osm_roads is True

    def test_log_level_default(self):
        parser = _build_parser()
        ns = parser.parse_args(["--roads", "x.geojson", "--dry-run"])
        assert ns.log_level == "INFO"


# ---------------------------------------------------------------------------
# run() — full pipeline, dry-run only
# ---------------------------------------------------------------------------

class TestRunDryRun:
    def test_roads_only_dry_run_succeeds(self):
        code = run(_args(roads=ROADS_GJ))
        assert code == 0

    def test_full_pipeline_dry_run_succeeds(self):
        code = run(_args(
            roads=ROADS_GJ,
            accidents=ACCIDENTS_GJ,
            facilities=FACILITIES_GJ,
            reports=REPORTS_CSV,
        ))
        assert code == 0

    def test_accidents_optional_does_not_fail(self):
        """Omitting --accidents is valid; pipeline uses zero-accident features."""
        code = run(_args(roads=ROADS_GJ, facilities=FACILITIES_GJ))
        assert code == 0

    def test_no_source_returns_error(self):
        code = run(_args())   # no roads, no osm_roads, no accidents, etc.
        assert code == 1

    def test_no_database_url_without_dry_run_returns_error(self):
        """When dry_run=False and no DB URL is resolvable, run must return 1.

        Patches get_settings so DATABASE_URL is None regardless of any
        local .env file — the test must be environment-independent.
        """
        from unittest.mock import patch
        from sheroute.config import Settings
        mock_settings = Settings(
            weight_accident=0.40, weight_severity=0.25,
            weight_infrastructure=0.20, weight_community=0.15,
            route_alpha=0.50, route_beta=0.50,
            database_url=None,
        )
        with patch("etl.run_etl.get_settings", return_value=mock_settings):
            code = run(_args(roads=ROADS_GJ, dry_run=False, database_url=None))
        assert code == 1
        assert code == 1

    def test_missing_roads_file_returns_error(self):
        code = run(_args(roads="/no/such/file.geojson"))
        assert code == 1

    def test_missing_accidents_file_returns_error(self):
        code = run(_args(roads=ROADS_GJ, accidents="/no/such/file.geojson"))
        assert code == 1

    def test_missing_facilities_file_returns_error(self):
        code = run(_args(roads=ROADS_GJ, facilities="/no/such.geojson"))
        assert code == 1

    def test_missing_reports_file_returns_error(self):
        code = run(_args(roads=ROADS_GJ, reports="/no/such.csv"))
        assert code == 1

    def test_synthetic_guard_warns_but_does_not_fail(self, capsys):
        """Synthetic source records should warn, not abort.

        configure_logging routes through basicConfig(stream=sys.stdout),
        so we check captured stdout rather than caplog.
        """
        code = run(_args(roads=ROADS_GJ))
        assert code == 0
        # The synthetic guard warning must appear in stdout
        out = capsys.readouterr().out
        assert "synthetic_test" in out

    def test_roads_only_produces_scores(self, capsys):
        run(_args(roads=ROADS_GJ))
        out = capsys.readouterr().out
        assert "Road scores computed : 4" in out

    def test_dry_run_marker_in_output(self, capsys):
        run(_args(roads=ROADS_GJ))
        out = capsys.readouterr().out
        assert "DRY-RUN" in out
