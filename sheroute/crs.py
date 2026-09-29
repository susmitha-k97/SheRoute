"""Lightweight CRS helpers using pyproj + shapely."""

from __future__ import annotations

from pyproj import Transformer
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform

from sheroute.config import CRS_METRIC, CRS_STORAGE

_to_metric = Transformer.from_crs(CRS_STORAGE, CRS_METRIC, always_xy=True)
_to_storage = Transformer.from_crs(CRS_METRIC, CRS_STORAGE, always_xy=True)


def to_metric(geom: BaseGeometry) -> BaseGeometry:
    """Project a WGS84 geometry to UTM 44N for metre-based distances."""
    return transform(_to_metric.transform, geom)


def to_wgs84(geom: BaseGeometry) -> BaseGeometry:
    return transform(_to_storage.transform, geom)
