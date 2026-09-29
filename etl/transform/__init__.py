"""Validation, cleaning, and standardization to internal record dicts."""

from __future__ import annotations

from typing import Any

from shapely.geometry import LineString, Point
from shapely.geometry.base import BaseGeometry

from etl.common.errors import ValidationError
from sheroute.config import DEFAULT_SPEED_KMH_BY_TYPE
from sheroute.crs import to_metric
from sheroute.logutil import get_logger

logger = get_logger(__name__)

LAT_MIN, LAT_MAX = -90.0, 90.0
LON_MIN, LON_MAX = -180.0, 180.0


def _require(row: dict[str, Any], key: str, context: str) -> Any:
    if key not in row or row[key] is None or row[key] == "":
        raise ValidationError(f"{context}: missing required field '{key}'")
    return row[key]


def _finite_float(value: Any, field: str, context: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{context}: '{field}' is not numeric ({value!r})") from exc
    if number != number:  # NaN
        raise ValidationError(f"{context}: '{field}' is NaN")
    return number


def _point_from_row(row: dict[str, Any], context: str) -> Point:
    geom = row.get("geometry")
    if isinstance(geom, Point):
        lon, lat = geom.x, geom.y
    elif isinstance(geom, BaseGeometry):
        raise ValidationError(f"{context}: expected Point geometry, got {geom.geom_type}")
    else:
        lat = _finite_float(_require(row, "latitude", context), "latitude", context)
        lon = _finite_float(_require(row, "longitude", context), "longitude", context)
    if not (LAT_MIN <= lat <= LAT_MAX):
        raise ValidationError(f"{context}: latitude {lat} out of range")
    if not (LON_MIN <= lon <= LON_MAX):
        raise ValidationError(f"{context}: longitude {lon} out of range")
    return Point(lon, lat)


def validate_geometry(geom: BaseGeometry, context: str) -> None:
    if geom is None or geom.is_empty:
        raise ValidationError(f"{context}: empty geometry")
    if not geom.is_valid:
        raise ValidationError(f"{context}: invalid geometry ({geom.geom_type})")


def clean_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def standardize_roads(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not rows:
        logger.warning("Road dataset is empty after extract")
        return []
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        context = f"road[{index}]"
        road_id = clean_string(_require(row, "road_id", context))
        if road_id is None:
            raise ValidationError(f"{context}: road_id is blank")
        if road_id in seen:
            raise ValidationError(f"{context}: duplicate road_id '{road_id}'")
        seen.add(road_id)
        geom = row.get("geometry")
        if not isinstance(geom, LineString):
            raise ValidationError(f"{context}: geometry must be a LineString")
        validate_geometry(geom, context)
        length_m = float(to_metric(geom).length)
        speed = row.get("speed_limit")
        road_type = clean_string(row.get("road_type")) or "unclassified"
        if speed is None or speed == "":
            speed_limit = DEFAULT_SPEED_KMH_BY_TYPE.get(
                road_type, DEFAULT_SPEED_KMH_BY_TYPE["default"]
            )
        else:
            speed_limit = _finite_float(speed, "speed_limit", context)
            if speed_limit <= 0:
                raise ValidationError(f"{context}: speed_limit must be positive")
        output.append(
            {
                "road_id": road_id,
                "name": clean_string(row.get("name")),
                "road_type": road_type,
                "speed_limit": speed_limit,
                "length_m": length_m,
                "geometry": geom,
                "source": clean_string(row.get("source")),
                "oneway": bool(row.get("oneway", False)),
            }
        )
    logger.info("Standardized %s road segments", len(output))
    return output


def standardize_accidents(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not rows:
        logger.warning("Accident dataset is empty after extract")
        return []
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        context = f"accident[{index}]"
        accident_id = clean_string(_require(row, "accident_id", context))
        if accident_id is None:
            raise ValidationError(f"{context}: accident_id is blank")
        if accident_id in seen:
            raise ValidationError(f"{context}: duplicate accident_id '{accident_id}'")
        seen.add(accident_id)
        point = _point_from_row(row, context)
        severity_raw = row.get("severity", 1)
        severity = _finite_float(severity_raw, "severity", context)
        if severity < 0:
            raise ValidationError(f"{context}: severity cannot be negative")
        output.append(
            {
                "accident_id": accident_id,
                "date": clean_string(row.get("date")),
                "severity": severity,
                "latitude": point.y,
                "longitude": point.x,
                "location": point,
                "source": clean_string(row.get("source")),
            }
        )
    logger.info("Standardized %s accidents", len(output))
    return output


def standardize_facilities(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not rows:
        logger.warning("Facility dataset is empty after extract")
        return []
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        context = f"facility[{index}]"
        facility_id = clean_string(_require(row, "facility_id", context))
        if facility_id is None:
            raise ValidationError(f"{context}: facility_id is blank")
        if facility_id in seen:
            raise ValidationError(f"{context}: duplicate facility_id '{facility_id}'")
        seen.add(facility_id)
        point = _point_from_row(row, context)
        output.append(
            {
                "facility_id": facility_id,
                "name": clean_string(_require(row, "name", context)),
                "facility_type": clean_string(_require(row, "facility_type", context)),
                "latitude": point.y,
                "longitude": point.x,
                "location": point,
                "source": clean_string(row.get("source")),
            }
        )
    logger.info("Standardized %s facilities", len(output))
    return output


def standardize_reports(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not rows:
        return []
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        context = f"report[{index}]"
        report_id = clean_string(_require(row, "report_id", context))
        if report_id is None:
            raise ValidationError(f"{context}: report_id is blank")
        if report_id in seen:
            raise ValidationError(f"{context}: duplicate report_id '{report_id}'")
        seen.add(report_id)
        point = _point_from_row(row, context)
        output.append(
            {
                "report_id": report_id,
                "report_type": clean_string(_require(row, "report_type", context)),
                "description": clean_string(row.get("description")),
                "latitude": point.y,
                "longitude": point.x,
                "location": point,
                "status": clean_string(row.get("status")) or "open",
                "source": clean_string(row.get("source")),
            }
        )
    return output
