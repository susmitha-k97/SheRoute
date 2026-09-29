"""In-memory runtime store: synthetic fixtures by default, PostGIS optional later."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

from etl.extract import extract_csv, extract_geojson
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
            "Loaded %s fixtures. Records are labeled %s and are not official data.",
            self.data_mode,
            SYNTHETIC_SOURCE,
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
        self._rebuild()
        return rec


store = DataStore()
