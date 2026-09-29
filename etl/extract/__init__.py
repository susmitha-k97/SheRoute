"""GeoJSON and tabular extractors.

Assumptions:
- GeoJSON coordinates are lon, lat in EPSG:4326 unless a CRS name is present.
- CSV accident/facility files use columns latitude and longitude in EPSG:4326.
- Shapefile/GeoPackage extract requires geopandas (optional extra).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from shapely.geometry import mapping, shape
from shapely.geometry.base import BaseGeometry

from etl.common.errors import ExtractError
from sheroute.logutil import get_logger

logger = get_logger(__name__)


def _as_path(path: str | Path) -> Path:
    return Path(path)


def extract_geojson(path: str | Path) -> list[dict[str, Any]]:
    """Read a GeoJSON FeatureCollection into row dicts with a Shapely geometry."""
    file_path = _as_path(path)
    if not file_path.exists():
        raise ExtractError(f"GeoJSON not found: {file_path}")
    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ExtractError(f"Invalid JSON in {file_path}: {exc}") from exc
    features = payload.get("features")
    if not isinstance(features, list):
        raise ExtractError(f"{file_path} is not a FeatureCollection with features[]")
    rows: list[dict[str, Any]] = []
    for index, feature in enumerate(features):
        if not feature or feature.get("type") != "Feature":
            raise ExtractError(f"{file_path} feature[{index}] is not a GeoJSON Feature")
        geom_obj = feature.get("geometry")
        if not geom_obj:
            raise ExtractError(f"{file_path} feature[{index}] has no geometry")
        properties = dict(feature.get("properties") or {})
        properties["geometry"] = shape(geom_obj)
        rows.append(properties)
    logger.info("Extracted %s features from %s", len(rows), file_path)
    return rows


def extract_csv(path: str | Path) -> list[dict[str, Any]]:
    file_path = _as_path(path)
    if not file_path.exists():
        raise ExtractError(f"CSV not found: {file_path}")
    if file_path.stat().st_size == 0:
        raise ExtractError(f"CSV is empty: {file_path}")
    frame = pd.read_csv(file_path)
    if frame.empty:
        logger.warning("CSV has headers but no rows: %s", file_path)
        return []
    records = frame.to_dict(orient="records")
    logger.info("Extracted %s rows from %s", len(records), file_path)
    return records


def extract_vector(path: str | Path) -> list[dict[str, Any]]:
    """Dispatch by suffix: .geojson/.json, .csv, .shp/.gpkg via geopandas."""
    file_path = _as_path(path)
    suffix = file_path.suffix.lower()
    if suffix in {".geojson", ".json"}:
        return extract_geojson(file_path)
    if suffix == ".csv":
        return extract_csv(file_path)
    if suffix in {".shp", ".gpkg"}:
        return _extract_geopandas(file_path)
    raise ExtractError(f"Unsupported extract format: {suffix} ({file_path})")


def _extract_geopandas(path: Path) -> list[dict[str, Any]]:
    try:
        import geopandas as gpd
    except ImportError as exc:
        raise ExtractError(
            "geopandas is required to read shapefile/GeoPackage data"
        ) from exc
    try:
        frame = gpd.read_file(path)
    except Exception as exc:  # noqa: BLE001 — surface driver errors
        raise ExtractError(f"Failed to read {path}: {exc}") from exc
    if frame.crs is not None:
        frame = frame.to_crs(epsg=4326)
    rows: list[dict[str, Any]] = []
    for _, rec in frame.iterrows():
        item = rec.to_dict()
        rows.append(item)
    logger.info("Extracted %s rows via geopandas from %s", len(rows), path)
    return rows


def geometry_to_geojson(geom: BaseGeometry) -> dict[str, Any]:
    return mapping(geom)
