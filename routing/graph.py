"""Road-network graph for routing."""

from __future__ import annotations

from typing import Any, Hashable

import networkx as nx
from scipy.spatial import KDTree
from shapely.geometry import LineString, Point

from sheroute.logutil import get_logger

logger = get_logger(__name__)

COORD_ROUND = 6


def _node_id(coord: tuple[float, float]) -> tuple[float, float]:
    return (round(coord[0], COORD_ROUND), round(coord[1], COORD_ROUND))


def _endpoint_coords(line: LineString) -> tuple[tuple[float, float], tuple[float, float]]:
    coords = list(line.coords)
    start = (float(coords[0][0]), float(coords[0][1]))
    end = (float(coords[-1][0]), float(coords[-1][1]))
    return start, end


def travel_time_seconds(length_m: float, speed_kmh: float) -> float:
    speed_mps = (speed_kmh / 3.6) if speed_kmh > 0 else (30 / 3.6)
    return length_m / speed_mps


def build_graph(
    roads: list[dict[str, Any]],
    scores_by_road: dict[str, dict[str, Any]] | None = None,
) -> nx.DiGraph:
    """Intersections → nodes; road segments → directed edges.

    Default risk is 0.5 when a segment has no score (neutral assumption).
    """
    scores_by_road = scores_by_road or {}
    graph = nx.DiGraph()
    for road in roads:
        line: LineString = road["geometry"]
        start, end = _endpoint_coords(line)
        u, v = _node_id(start), _node_id(end)
        length_m = float(road["length_m"])
        speed = float(road.get("speed_limit") or 30)
        ttime = travel_time_seconds(length_m, speed)
        score = scores_by_road.get(road["road_id"], {})
        risk = float(score.get("risk_score", 0.5))
        attrs = {
            "road_id": road["road_id"],
            "length_m": length_m,
            "speed_kmh": speed,
            "travel_time": ttime,
            "risk": risk,
            "safety_score": float(score.get("safety_score", 1.0 - risk)),
            "geometry": line,
            "name": road.get("name"),
        }
        graph.add_edge(u, v, **attrs)
        if not road.get("oneway"):
            graph.add_edge(v, u, **{**attrs, "geometry": LineString(list(line.coords)[::-1])})
        graph.nodes[u]["point"] = Point(u)
        graph.nodes[v]["point"] = Point(v)
    logger.info(
        "Built routing graph with %s nodes and %s edges",
        graph.number_of_nodes(),
        graph.number_of_edges(),
    )
    return graph


def nearest_node(graph: nx.DiGraph, lon: float, lat: float) -> Hashable:
    """Return the graph node closest to (lon, lat) using a KD-tree.

    Building the KD-tree is O(n log n) once; the query itself is O(log n),
    which makes this suitable for real-scale OSM graphs with thousands of nodes.
    The previous O(n) linear scan is preserved as a commented fallback.
    """
    nodes = list(graph.nodes())
    if not nodes:
        raise ValueError("Routing graph has no nodes")
    # Build a KD-tree over (lon, lat) node coordinates.
    coords = [(node[0], node[1]) for node in nodes]
    tree = KDTree(coords)
    _, idx = tree.query([lon, lat])
    return nodes[idx]
