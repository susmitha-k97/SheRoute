"""Road-level features: accidents, severity, facilities, reports, lighting."""

from __future__ import annotations

from typing import Any

from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry
from shapely.ops import nearest_points

from sheroute.config import get_settings
from sheroute.crs import to_metric
from sheroute.logutil import get_logger

logger = get_logger(__name__)


def _nearest_distance_m(point: Point, line: BaseGeometry) -> float:
    projected_point, projected_line = nearest_points(to_metric(point), to_metric(line))
    return float(projected_point.distance(projected_line))


def match_points_to_roads(
    points: list[dict[str, Any]],
    roads: list[dict[str, Any]],
    *,
    geometry_key: str,
    snap_radius_m: float | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Return road_id -> list of matched point records. Unmatched points are logged."""
    radius = snap_radius_m if snap_radius_m is not None else get_settings().snap_radius_m
    matched: dict[str, list[dict[str, Any]]] = {road["road_id"]: [] for road in roads}
    for rec in points:
        geom = rec[geometry_key]
        best_id = None
        best_dist = float("inf")
        for road in roads:
            dist = _nearest_distance_m(geom, road["geometry"])
            if dist < best_dist:
                best_dist = dist
                best_id = road["road_id"]
        if best_id is None or best_dist > radius:
            logger.warning(
                "Point %s not matched to a road (nearest %.1f m, radius %.1f m)",
                rec.get("accident_id") or rec.get("report_id") or rec.get("facility_id"),
                best_dist if best_dist != float("inf") else -1.0,
                radius,
            )
            continue
        matched[best_id].append(rec)
    return matched


def min_facility_distance_m(
    road: dict[str, Any],
    facilities: list[dict[str, Any]],
) -> float | None:
    if not facilities:
        return None
    line = to_metric(road["geometry"])
    distances = []
    for fac in facilities:
        distances.append(float(line.distance(to_metric(fac["location"]))))
    return min(distances) if distances else None


def build_safety_features(
    roads: list[dict[str, Any]],
    accidents: list[dict[str, Any]],
    facilities: list[dict[str, Any]],
    reports: list[dict[str, Any]] | None = None,
    *,
    lighting_by_road: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    """Derive per-road features. lighting_indicator stays None when no data exists."""
    reports = reports or []
    lighting_by_road = lighting_by_road or {}
    accidents_by_road = match_points_to_roads(
        accidents, roads, geometry_key="location"
    )
    reports_by_road = match_points_to_roads(reports, roads, geometry_key="location")

    features: list[dict[str, Any]] = []
    for road in roads:
        road_id = road["road_id"]
        acc_list = accidents_by_road.get(road_id, [])
        severity_values = [float(a["severity"]) for a in acc_list]
        severity_score = (
            sum(severity_values) / len(severity_values) if severity_values else 0.0
        )
        facility_proximity = min_facility_distance_m(road, facilities)
        lighting = lighting_by_road.get(road_id)
        features.append(
            {
                "feature_id": f"feat-{road_id}",
                "road_id": road_id,
                "accident_count": len(acc_list),
                "severity_score": severity_score,
                "facility_proximity": facility_proximity,
                "lighting_indicator": lighting,
                "community_report_count": len(reports_by_road.get(road_id, [])),
            }
        )
    logger.info("Built safety features for %s roads", len(features))
    return features
