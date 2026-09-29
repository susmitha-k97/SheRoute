"""Overpass API extractor for OSM road network data.

Downloads road segments for a given bounding box from the Overpass API
and converts them to the internal GeoJSON-compatible row format expected
by etl.transform.standardize_roads.

No new dependencies are required — only stdlib urllib and Shapely.

Usage
-----
    from etl.extract.osm import extract_osm_roads
    rows = extract_osm_roads(bbox=sheroute.config.KURNOOL_BBOX_WGS84)

The function writes the raw Overpass response to
data/raw/roads/kurnool_roads_raw.json so the download can be inspected
and re-used without re-fetching.

Important
---------
- This downloads real OSM data. Only call it when real data acquisition
  is intended.
- The output must be reviewed and validated before loading into PostGIS.
- OSM data is © OpenStreetMap contributors, licensed under ODbL.
  Acknowledge the source in your dataset inventory (docs/dataset_inventory.md).
"""

from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path
from typing import Any

from shapely.geometry import LineString

from etl.common.errors import ExtractError
from sheroute.config import KURNOOL_BBOX_WGS84
from sheroute.logutil import get_logger

logger = get_logger(__name__)

OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# OSM highway values relevant for an urban routing graph.
# 'footway', 'path', 'steps' are excluded — they are pedestrian-only and
# cannot be meaningfully scored with the current road-level features.
ROAD_HIGHWAY_FILTER = (
    "motorway|trunk|primary|secondary|tertiary|"
    "residential|service|unclassified|living_street|"
    "motorway_link|trunk_link|primary_link|secondary_link|tertiary_link"
)

# Mapping from OSM highway tag to an approximate speed (km/h).
# Used when maxspeed is absent. Documented assumption — not validated data.
OSM_SPEED_MAP = {
    "motorway": 80,
    "trunk": 60,
    "primary": 50,
    "secondary": 40,
    "tertiary": 35,
    "residential": 25,
    "service": 15,
    "unclassified": 30,
    "living_street": 15,
    "motorway_link": 60,
    "trunk_link": 50,
    "primary_link": 40,
    "secondary_link": 35,
    "tertiary_link": 30,
}


def _overpass_query(bbox: dict[str, float]) -> str:
    """Build an Overpass QL query for ways within the bounding box."""
    s = bbox["min_lat"]
    w = bbox["min_lon"]
    n = bbox["max_lat"]
    e = bbox["max_lon"]
    return (
        f"[out:json][timeout:60];"
        f'way["highway"~"^({ROAD_HIGHWAY_FILTER})$"]'
        f"({s},{w},{n},{e});"
        f"(._;>;);"
        f"out body;"
    )


def _parse_speed(maxspeed: str | None, highway: str) -> float:
    """Convert an OSM maxspeed string to km/h float, falling back to defaults."""
    if maxspeed:
        # OSM maxspeed can be "50", "50 mph", "RU:urban", etc.
        try:
            value = float(maxspeed.split()[0])
            if "mph" in maxspeed.lower():
                value *= 1.60934
            if value > 0:
                return value
        except (ValueError, IndexError):
            pass
    return float(OSM_SPEED_MAP.get(highway, 30))


def _ways_to_rows(
    elements: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Convert a flat Overpass elements list to internal road row dicts.

    Overpass returns nodes and ways interleaved. We first build a node-id →
    (lon, lat) lookup, then construct LineString geometries for each way.
    """
    node_coords: dict[int, tuple[float, float]] = {}
    for el in elements:
        if el["type"] == "node":
            node_coords[el["id"]] = (el["lon"], el["lat"])

    rows: list[dict[str, Any]] = []
    for el in elements:
        if el["type"] != "way":
            continue
        tags = el.get("tags", {})
        highway = tags.get("highway", "unclassified")
        node_ids: list[int] = el.get("nodes", [])

        # Skip ways where any node is missing (incomplete Overpass response).
        coords = []
        missing = False
        for nid in node_ids:
            if nid not in node_coords:
                logger.warning("OSM way %s references unknown node %s — skipping", el["id"], nid)
                missing = True
                break
            coords.append(node_coords[nid])
        if missing or len(coords) < 2:
            continue

        road_id = f"osm-{el['id']}"
        name = tags.get("name") or tags.get("ref")
        oneway = tags.get("oneway") in ("yes", "1", "true")
        speed_limit = _parse_speed(tags.get("maxspeed"), highway)

        rows.append(
            {
                "road_id": road_id,
                "name": name,
                "road_type": highway,
                "speed_limit": speed_limit,
                "geometry": LineString(coords),
                "source": "openstreetmap",
                "oneway": oneway,
            }
        )

    logger.info("Parsed %s road ways from Overpass response", len(rows))
    return rows


def extract_osm_roads(
    bbox: dict[str, float] | None = None,
    *,
    output_path: str | Path | None = None,
    timeout: int = 60,
) -> list[dict[str, Any]]:
    """Download and parse the OSM road network for the given bounding box.

    Parameters
    ----------
    bbox:
        Bounding box dict with keys min_lon, min_lat, max_lon, max_lat.
        Defaults to KURNOOL_BBOX_WGS84 from sheroute.config.
    output_path:
        If provided, the raw Overpass JSON response is written here for
        inspection and re-use.  Defaults to
        data/raw/roads/kurnool_roads_raw.json.
    timeout:
        HTTP request timeout in seconds.

    Returns
    -------
    list[dict]
        Road rows in the internal format expected by standardize_roads().
        Each row has: road_id, name, road_type, speed_limit, geometry,
        source='openstreetmap', oneway.

    Raises
    ------
    ExtractError
        If the Overpass request fails or the response cannot be parsed.
    """
    bbox = bbox or KURNOOL_BBOX_WGS84

    # Default output path
    if output_path is None:
        root = Path(__file__).resolve().parents[2]
        output_path = root / "data" / "raw" / "roads" / "kurnool_roads_raw.json"
    output_path = Path(output_path)

    query = _overpass_query(bbox)
    encoded = query.encode("utf-8")

    logger.info(
        "Fetching OSM roads from Overpass API for bbox %s …", bbox
    )
    req = urllib.request.Request(
        OVERPASS_URL,
        data=encoded,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw_bytes = response.read()
    except Exception as exc:  # noqa: BLE001
        raise ExtractError(f"Overpass API request failed: {exc}") from exc

    try:
        payload = json.loads(raw_bytes)
    except json.JSONDecodeError as exc:
        raise ExtractError(f"Overpass response is not valid JSON: {exc}") from exc

    elements = payload.get("elements")
    if not isinstance(elements, list):
        raise ExtractError("Overpass response missing 'elements' list")

    # Persist the raw response for auditability.
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(raw_bytes)
    logger.info(
        "Raw Overpass response (%d bytes) saved to %s", len(raw_bytes), output_path
    )

    rows = _ways_to_rows(elements)
    if not rows:
        logger.warning(
            "Overpass returned no road ways for bbox %s — check the query or bbox", bbox
        )
    return rows


def load_osm_roads_from_cache(
    path: str | Path,
) -> list[dict[str, Any]]:
    """Parse a previously saved Overpass JSON file without re-downloading.

    Useful for re-running the transform step after editing the raw file.
    """
    file_path = Path(path)
    if not file_path.exists():
        raise ExtractError(f"Cached Overpass file not found: {file_path}")
    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ExtractError(f"Cached file is not valid JSON: {exc}") from exc
    elements = payload.get("elements")
    if not isinstance(elements, list):
        raise ExtractError("Cached file missing 'elements' list")
    logger.info("Loaded Overpass cache from %s", file_path)
    return _ways_to_rows(elements)
