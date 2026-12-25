"""In-memory runtime store with JSON-file report persistence.

Load priority:
  1. Real OSM data from data/raw/ (if both roads and facilities cache files exist)
  2. Synthetic test fixtures from data/fixtures/synthetic/ (fallback / demo mode)

data_mode values:
  "osm_real"       — loaded from real Overpass cache files
  "synthetic_test" — loaded from labeled test fixtures
  "empty"          — nothing loaded yet

Community report persistence
-----------------------------
User-submitted reports are written to REPORTS_JSON
(data/raw/community_reports/reports.json) after every add_report() call.
On startup load_real() / load_synthetic() reloads them so reports survive
a backend restart.

The JSON file stores only plain scalar fields (no Shapely geometry).  The
Shapely Point is reconstructed from (longitude, latitude) on load.

PostGIS persistence is not wired up here yet — the loaders exist in
etl/load/postgis.py and can be integrated when DATABASE_URL is configured
and Docker/PostGIS is available.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any
from uuid import uuid4

from etl.extract import extract_csv, extract_geojson
from etl.extract.osm import load_osm_facilities_from_cache, load_osm_roads_from_cache
from etl.transform import (
    standardize_accidents,
    standardize_facilities,
    standardize_reports,
    standardize_roads,
)
from routing.graph import build_graph
from safety_engine.features import build_safety_features
from safety_engine.scoring import score_roads
from sheroute.config import SYNTHETIC_SOURCE
from sheroute.logutil import get_logger

logger = get_logger(__name__)

ROOT = Path(__file__).resolve().parents[2]
SYNTHETIC = ROOT / "data" / "fixtures" / "synthetic"
RAW_ROADS = ROOT / "data" / "raw" / "roads" / "kurnool_roads_raw.json"
RAW_FACILITIES = ROOT / "data" / "raw" / "facilities" / "kurnool_facilities_raw.json"
REPORTS_JSON = ROOT / "data" / "raw" / "community_reports" / "reports.json"

# Fields persisted to JSON.  The Shapely 'location' geometry is excluded
# because it is not JSON-serialisable; it is reconstructed on load.
_PERSIST_FIELDS = (
    "report_id", "report_type", "description",
    "latitude", "longitude", "status", "source",
)


def _save_reports(reports: list[dict[str, Any]], path: Path | None = None) -> None:
    """Write reports to a JSON file atomically.

    Uses a sibling temp file + os.replace() so a crash mid-write cannot
    leave the file truncated or corrupt.
    Only the scalar fields in _PERSIST_FIELDS are written; Shapely geometry
    is excluded and reconstructed on load.
    """
    if path is None:
        path = REPORTS_JSON
    rows = [{k: r.get(k) for k in _PERSIST_FIELDS} for r in reports]
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write to a temp file in the same directory, then atomically replace.
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception:
        # Clean up the temp file if anything goes wrong.
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _load_persisted_reports(
    path: Path | None = None,
    existing_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Read previously persisted user reports from the JSON file.

    Returns an empty list if the file is absent, empty, or corrupt —
    startup must never crash because of a bad reports file.

    Parameters
    ----------
    path:
        Location of the JSON persistence file.  Defaults to the module-level
        REPORTS_JSON so that monkey-patching REPORTS_JSON in tests works.
    existing_ids:
        Set of report_id values already in the store (from synthetic
        fixtures).  Reports whose IDs are in this set are skipped to
        prevent duplicates.
    """
    from shapely.geometry import Point

    if path is None:
        path = REPORTS_JSON

    existing_ids = existing_ids or set()

    if not path.exists():
        return []

    try:
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            return []
        rows = json.loads(text)
        if not isinstance(rows, list):
            raise ValueError("Top-level JSON value is not a list")
    except Exception as exc:
        logger.warning(
            "Could not load persisted reports from %s (%s). "
            "Starting with an empty report list.",
            path, exc,
        )
        return []

    restored: list[dict[str, Any]] = []
    seen: set[str] = set(existing_ids)
    for row in rows:
        report_id = row.get("report_id")
        if not report_id or not isinstance(report_id, str):
            logger.warning("Skipping persisted report with missing/invalid report_id: %s", row)
            continue
        if report_id in seen:
            logger.debug("Skipping duplicate report_id %s during reload", report_id)
            continue
        seen.add(report_id)
        try:
            lat = float(row["latitude"])
            lon = float(row["longitude"])
        except (KeyError, TypeError, ValueError) as exc:
            logger.warning(
                "Skipping persisted report %s — bad coordinates: %s", report_id, exc
            )
            continue
        restored.append(
            {
                "report_id": report_id,
                "report_type": row.get("report_type", "other"),
                "description": row.get("description"),
                "latitude": lat,
                "longitude": lon,
                "location": Point(lon, lat),   # reconstruct Shapely geometry
                "status": row.get("status", "open"),
                "source": row.get("source", "user_submitted"),
            }
        )

    if restored:
        logger.info("Restored %d persisted community reports from %s", len(restored), path)
    return restored


class DataStore:
    def __init__(self) -> None:
        self.roads: list[dict[str, Any]] = []
        self.accidents: list[dict[str, Any]] = []
        self.facilities: list[dict[str, Any]] = []
        self.reports: list[dict[str, Any]] = []
        self.features: list[dict[str, Any]] = []
        self.scores: list[dict[str, Any]] = []
        self.graph = None
        self.data_mode = "empty"

    def load_synthetic(self) -> None:
        """Load labeled synthetic fixtures and restore persisted user reports."""
        self.roads = standardize_roads(extract_geojson(SYNTHETIC / "roads.geojson"))
        self.accidents = standardize_accidents(
            extract_geojson(SYNTHETIC / "accidents.geojson")
        )
        self.facilities = standardize_facilities(
            extract_geojson(SYNTHETIC / "facilities.geojson")
        )
        # Load synthetic fixture reports first, then append any persisted
        # user-submitted reports (deduplicating by report_id).
        fixture_reports = standardize_reports(
            extract_csv(SYNTHETIC / "community_reports.csv")
        )
        fixture_ids = {r["report_id"] for r in fixture_reports}
        persisted = _load_persisted_reports(existing_ids=fixture_ids)
        self.reports = fixture_reports + persisted

        self._rebuild()
        self.data_mode = "synthetic_test"
        logger.warning(
            "Loaded %s fixtures. Records are labeled '%s' and are not official data.",
            self.data_mode,
            SYNTHETIC_SOURCE,
        )

    def load_real(self) -> None:
        """Load real OSM data and restore persisted user reports.

        Falls back to synthetic if either cache file is missing.
        """
        if not RAW_ROADS.exists() or not RAW_FACILITIES.exists():
            logger.warning(
                "Real data cache files not found (%s, %s). "
                "Falling back to synthetic fixtures.",
                RAW_ROADS,
                RAW_FACILITIES,
            )
            self.load_synthetic()
            return

        logger.info("Loading real OSM road data from %s …", RAW_ROADS)
        self.roads = standardize_roads(load_osm_roads_from_cache(RAW_ROADS))

        logger.info("Loading real OSM facility data from %s …", RAW_FACILITIES)
        self.facilities = standardize_facilities(
            load_osm_facilities_from_cache(RAW_FACILITIES)
        )

        # No real accident data yet — documented limitation DS-03
        self.accidents = []

        # Restore persisted user-submitted reports (empty set — no fixture IDs
        # to deduplicate against in real mode).
        self.reports = _load_persisted_reports()

        self._rebuild()
        self.data_mode = "osm_real"
        logger.info(
            "Loaded real OSM data: %d roads, %d facilities, %d persisted reports.",
            len(self.roads),
            len(self.facilities),
            len(self.reports),
        )

    def _rebuild(self) -> None:
        self.features = build_safety_features(
            self.roads, self.accidents, self.facilities, self.reports
        )
        self.scores = score_roads(self.features)
        by_road = {s["road_id"]: s for s in self.scores}
        self.graph = build_graph(self.roads, by_road)

    def add_report(
        self,
        report_type: str,
        description: str | None,
        latitude: float,
        longitude: float,
        reports_path: Path | None = None,
    ) -> dict[str, Any]:
        """Append a user report, persist all reports to disk, and return the new record.

        The reports file is written atomically so a crash mid-write cannot
        corrupt existing data.  The routing graph is NOT rebuilt here to
        avoid the ~43s spatial-matching pipeline on every submission.

        Parameters
        ----------
        reports_path:
            Override the persistence file path (used in tests).  Defaults to
            the module-level REPORTS_JSON so that monkey-patching works.
        """
        if reports_path is None:
            reports_path = REPORTS_JSON
        from shapely.geometry import Point

        rec = {
            "report_id": f"usr-{uuid4().hex[:12]}",
            "report_type": report_type,
            "description": description,
            "latitude": latitude,
            "longitude": longitude,
            "location": Point(longitude, latitude),
            "status": "open",
            "source": "user_submitted",
        }
        self.reports.append(rec)

        # Persist all current user-submitted reports to disk.
        # Only 'user_submitted' reports are persisted; synthetic fixture
        # reports (source='synthetic_test') are always reloaded from their
        # fixture files and must not be duplicated in the JSON store.
        user_reports = [r for r in self.reports if r.get("source") == "user_submitted"]
        try:
            _save_reports(user_reports, path=reports_path)
        except Exception as exc:
            # Persistence failure must not break the API response.
            logger.error("Failed to persist community reports to %s: %s", reports_path, exc)

        return rec


store = DataStore()
