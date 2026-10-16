"""In-memory runtime store.

Load priority:
  1. Real OSM data from data/raw/ (if both roads and facilities cache files exist)
  2. Synthetic test fixtures from data/fixtures/synthetic/ (fallback / demo mode)

data_mode values:
  "osm_real"       — loaded from real Overpass cache files
  "synthetic_test" — loaded from labeled test fixtures
  "empty"          — nothing loaded yet
"""

from __future__ import annotations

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
        """Load labeled synthetic fixtures. Used when real data is unavailable."""
        self.roads = standardize_roads(extract_geojson(SYNTHETIC / "roads.geojson"))
        self.accidents = standardize_accidents(
            extract_geojson(SYNTHETIC / "accidents.geojson")
        )
        self.facilities = standardize_facilities(
            extract_geojson(SYNTHETIC / "facilities.geojson")
        )
        self.reports = standardize_reports(
            extract_csv(SYNTHETIC / "community_reports.csv")
        )
        self._rebuild()
        self.data_mode = "synthetic_test"
        logger.warning(
            "Loaded %s fixtures. Records are labeled '%s' and are not official data.",
            self.data_mode,
            SYNTHETIC_SOURCE,
        )

    def load_real(self) -> None:
        """Load real OSM data from the Overpass cache files in data/raw/.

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

        # Community reports start empty; accumulate from user submissions
        self.reports = []

        self._rebuild()
        self.data_mode = "osm_real"
        logger.info(
            "Loaded real OSM data: %d roads, %d facilities.",
            len(self.roads),
            len(self.facilities),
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
    ) -> dict[str, Any]:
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
        # _rebuild() is intentionally NOT called here.
        # Calling it would re-run the full spatial-matching pipeline (~75s on
        # 15 374 roads) on every submitted report, making the endpoint
        # unusable during a live demonstration.
        # Community-report scores are recalculated on the next full reload
        # (e.g. server restart). The community weight is 0.15; the effect
        # of a single new report on any individual road score is negligible
        # for decision-support purposes.
        return rec


store = DataStore()
