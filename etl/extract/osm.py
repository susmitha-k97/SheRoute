"""Overpass API extractors for OSM road network and facility data.

Provides two public functions:

    extract_osm_roads(bbox, output_path, timeout)
        Downloads road ways for a bounding box → internal road row dicts
        expected by etl.transform.standardize_roads.

    extract_osm_facilities(bbox, output_path, timeout)
        Downloads amenity/emergency nodes (hospitals, police, fire stations,
        pharmacies, clinics) → internal facility row dicts expected by
        etl.transform.standardize_facilities.

Both functions:
- Require no additional Python packages (stdlib urllib + Shapely only).
- Save the raw Overpass JSON response for audit and re-use.
- Are © OpenStreetMap contributors, licensed under ODbL.
  Acknowledge the source in docs/dataset_inventory.md.

Usage
-----
    from etl.extract.osm import extract_osm_roads, extract_osm_facilities
    roads     = extract_osm_roads()
    facilities = extract_osm_facilities()
"""

from __future__ import annotations

import json
import urllib.parse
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

    Ways are split at intersection nodes so the routing graph is properly
    connected. Without this, roads that intersect at a mid-way OSM node
    would appear disconnected in the graph (the most common OSM topology).
    """
    node_coords: dict[int, tuple[float, float]] = {}
    for el in elements:
        if el["type"] == "node":
            node_coords[el["id"]] = (el["lon"], el["lat"])

    # Count how many ways reference each node — nodes used by >1 way are
    # intersection points and must become graph nodes (split points).
    node_usage: dict[int, int] = {}
    for el in elements:
        if el["type"] != "way":
            continue
        for nid in el.get("nodes", []):
            node_usage[nid] = node_usage.get(nid, 0) + 1

    rows: list[dict[str, Any]] = []
    for el in elements:
        if el["type"] != "way":
            continue
        tags = el.get("tags", {})
        highway = tags.get("highway", "unclassified")
        node_ids: list[int] = el.get("nodes", [])

        # Resolve node coordinates — skip way if any node is missing.
        all_coords: list[tuple[float, float]] = []
        missing = False
        for nid in node_ids:
            if nid not in node_coords:
                logger.warning("OSM way %s references unknown node %s — skipping", el["id"], nid)
                missing = True
                break
            all_coords.append(node_coords[nid])
        if missing or len(all_coords) < 2:
            continue

        name = tags.get("name") or tags.get("ref")
        oneway = tags.get("oneway") in ("yes", "1", "true")
        speed_limit = _parse_speed(tags.get("maxspeed"), highway)

        # Split the way at intersection nodes (nodes shared by >1 way) and
        # at the way endpoints (always split points).
        # Build sub-segments: accumulate coords until a split point is hit.
        split_indices: set[int] = {0, len(node_ids) - 1}
        for i, nid in enumerate(node_ids):
            if node_usage.get(nid, 0) > 1:
                split_indices.add(i)

        sorted_splits = sorted(split_indices)
        segment_count = 0
        for seg_idx in range(len(sorted_splits) - 1):
            start_i = sorted_splits[seg_idx]
            end_i   = sorted_splits[seg_idx + 1]
            seg_coords = all_coords[start_i : end_i + 1]
            if len(seg_coords) < 2:
                continue
            road_id = f"osm-{el['id']}-{segment_count}"
            segment_count += 1
            rows.append(
                {
                    "road_id": road_id,
                    "name": name,
                    "road_type": highway,
                    "speed_limit": speed_limit,
                    "geometry": LineString(seg_coords),
                    "source": "openstreetmap",
                    "oneway": oneway,
                }
            )

    logger.info("Parsed %s road segments from %s Overpass ways", len(rows),
                sum(1 for e in elements if e.get("type") == "way"))
    return rows


def _overpass_fetch(query: str, timeout: int) -> bytes:
    """POST a query to the Overpass API and return raw response bytes.

    Raises ExtractError on any network or HTTP failure.
    """
    form_body = urllib.parse.urlencode({"data": query}).encode("utf-8")
    req = urllib.request.Request(
        OVERPASS_URL,
        data=form_body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "SheRoute/0.1 academic-project",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.read()
    except Exception as exc:  # noqa: BLE001
        raise ExtractError(f"Overpass API request failed: {exc}") from exc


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

    logger.info("Fetching OSM roads from Overpass API for bbox %s …", bbox)
    raw_bytes = _overpass_fetch(query, timeout)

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


# ---------------------------------------------------------------------------
# Facility extractor
# ---------------------------------------------------------------------------

# OSM amenity / emergency values that map to SheRoute facility types.
FACILITY_TYPE_MAP: dict[str, str] = {
    "hospital": "hospital",
    "clinic": "hospital",
    "doctors": "hospital",
    "pharmacy": "pharmacy",
    "police": "police",
    "fire_station": "fire_station",
}


def _facility_query(bbox: dict[str, float]) -> str:
    """Overpass QL query for amenity/emergency nodes in the bounding box."""
    s = bbox["min_lat"]
    w = bbox["min_lon"]
    n = bbox["max_lat"]
    e = bbox["max_lon"]
    amenity_filter = "|".join(FACILITY_TYPE_MAP.keys())
    return (
        f"[out:json][timeout:60];"
        f'node["amenity"~"^({amenity_filter})$"]({s},{w},{n},{e});'
        f"out body;"
    )


def _nodes_to_facility_rows(elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert Overpass node elements to internal facility row dicts."""
    from shapely.geometry import Point

    rows: list[dict[str, Any]] = []
    for el in elements:
        if el["type"] != "node":
            continue
        lat = el.get("lat")
        lon = el.get("lon")
        if lat is None or lon is None:
            continue
        tags = el.get("tags", {})
        amenity = tags.get("amenity", "")
        facility_type = FACILITY_TYPE_MAP.get(amenity)
        if not facility_type:
            continue

        name = (
            tags.get("name")
            or tags.get("name:en")
            or tags.get("operator")
            or f"{facility_type}-{el['id']}"
        )

        rows.append(
            {
                "facility_id": f"osm-{el['id']}",
                "name": name,
                "facility_type": facility_type,
                "latitude": float(lat),
                "longitude": float(lon),
                "geometry": Point(float(lon), float(lat)),
                "source": "openstreetmap",
            }
        )

    logger.info("Parsed %s facility nodes from Overpass response", len(rows))
    return rows


def extract_osm_facilities(
    bbox: dict[str, float] | None = None,
    *,
    output_path: str | Path | None = None,
    timeout: int = 60,
) -> list[dict[str, Any]]:
    """Download safety-relevant facilities for the given bounding box.

    Queries OSM for hospitals, clinics, pharmacies, police stations, and
    fire stations. Returns rows in the format expected by
    etl.transform.standardize_facilities.

    Parameters
    ----------
    bbox:
        Bounding box dict with keys min_lon, min_lat, max_lon, max_lat.
        Defaults to KURNOOL_BBOX_WGS84.
    output_path:
        Where to save the raw Overpass JSON. Defaults to
        data/raw/facilities/kurnool_facilities_raw.json.
    timeout:
        HTTP request timeout in seconds.

    Returns
    -------
    list[dict]
        Facility rows with: facility_id, name, facility_type, latitude,
        longitude, geometry (Point), source='openstreetmap'.
    """
    bbox = bbox or KURNOOL_BBOX_WGS84

    if output_path is None:
        root = Path(__file__).resolve().parents[2]
        output_path = root / "data" / "raw" / "facilities" / "kurnool_facilities_raw.json"
    output_path = Path(output_path)

    query = _facility_query(bbox)

    logger.info("Fetching OSM facilities from Overpass API for bbox %s …", bbox)
    raw_bytes = _overpass_fetch(query, timeout)

    try:
        payload = json.loads(raw_bytes)
    except json.JSONDecodeError as exc:
        raise ExtractError(f"Overpass response is not valid JSON: {exc}") from exc

    elements = payload.get("elements")
    if not isinstance(elements, list):
        raise ExtractError("Overpass response missing 'elements' list")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(raw_bytes)
    logger.info(
        "Raw Overpass response (%d bytes) saved to %s", len(raw_bytes), output_path
    )

    rows = _nodes_to_facility_rows(elements)
    if not rows:
        logger.warning(
            "Overpass returned no facility nodes for bbox %s — check the query", bbox
        )
    return rows


def load_osm_facilities_from_cache(
    path: str | Path,
) -> list[dict[str, Any]]:
    """Parse a previously saved Overpass facilities JSON without re-downloading."""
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
    logger.info("Loaded Overpass facilities cache from %s", file_path)
    return _nodes_to_facility_rows(elements)
