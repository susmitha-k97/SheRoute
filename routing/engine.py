"""Shared shortest-path search and route assembly."""

from __future__ import annotations

from typing import Any, Callable, Hashable

import networkx as nx
from shapely.geometry import LineString, mapping
from shapely.ops import linemerge, unary_union

from routing.graph import nearest_node
from sheroute.config import get_settings


class RouteNotFoundError(LookupError):
    """No path exists between the snapped source and destination."""


DISCLAIMER = (
    "These results are estimated relative indicators from available data. "
    "They do not guarantee personal safety and must not be treated as "
    "an official emergency service."
)


def _path_edges(graph: nx.DiGraph, path: list[Hashable]) -> list[dict[str, Any]]:
    edges = []
    for u, v in zip(path, path[1:]):
        edges.append(dict(graph.edges[u, v]))
    return edges


def _aggregate(edges: list[dict[str, Any]]) -> dict[str, float]:
    length = sum(e["length_m"] for e in edges)
    time = sum(e["travel_time"] for e in edges)
    if length <= 0:
        risk = 0.0
    else:
        risk = sum(e["risk"] * e["length_m"] for e in edges) / length
    safety = 1.0 - risk
    return {
        "length_m": length,
        "travel_time_s": time,
        "risk_score": risk,
        "safety_score": safety,
    }


def _geometry(edges: list[dict[str, Any]]) -> dict[str, Any]:
    lines = [e["geometry"] for e in edges]
    merged = linemerge(unary_union(lines))
    if merged.geom_type == "MultiLineString":
        # Keep a combined display line from first-last coords if merge fails
        coords = []
        for line in lines:
            coords.extend(list(line.coords))
        merged = LineString(coords)
    return mapping(merged)


def _explain(edges: list[dict[str, Any]], mode: str) -> str:
    if not edges:
        return "No road segments on this path."
    highest = max(edges, key=lambda e: e["risk"])
    lowest = min(edges, key=lambda e: e["risk"])
    return (
        f"{mode.capitalize()} route uses {len(edges)} segments. "
        f"Highest estimated segment risk is on {highest.get('name') or highest['road_id']} "
        f"({highest['risk']:.2f}); lowest is {lowest.get('name') or lowest['road_id']} "
        f"({lowest['risk']:.2f}). {DISCLAIMER}"
    )


def shortest_path_route(
    graph: nx.DiGraph,
    origin_lon: float,
    origin_lat: float,
    dest_lon: float,
    dest_lat: float,
    weight: str | Callable[..., float],
    mode: str,
) -> dict[str, Any]:
    if graph.number_of_nodes() == 0:
        raise RouteNotFoundError("Routing graph is empty")
    source = nearest_node(graph, origin_lon, origin_lat)
    target = nearest_node(graph, dest_lon, dest_lat)
    if source == target:
        raise RouteNotFoundError("Source and destination snap to the same graph node")
    try:
        path = nx.shortest_path(graph, source, target, weight=weight)
    except nx.NetworkXNoPath as exc:
        raise RouteNotFoundError(
            "No connected route between the selected locations in the road graph"
        ) from exc
    edges = _path_edges(graph, path)
    summary = _aggregate(edges)
    return {
        "mode": mode,
        "path_nodes": path,
        "road_ids": [e["road_id"] for e in edges],
        "geometry": _geometry(edges),
        "disclaimer": DISCLAIMER,
        "explanation": _explain(edges, mode),
        **summary,
    }


def fastest_weight(_u: Hashable, _v: Hashable, data: dict[str, Any]) -> float:
    return float(data["travel_time"])


def safest_weight(_u: Hashable, _v: Hashable, data: dict[str, Any]) -> float:
    # Exposure-style cost: estimated risk scaled by length (metres).
    return float(data["risk"]) * float(data["length_m"])


def balanced_weight_factory(graph: nx.DiGraph, alpha: float | None = None, beta: float | None = None):
    cfg = get_settings()
    a = cfg.route_alpha if alpha is None else alpha
    b = cfg.route_beta if beta is None else beta
    times = [d["travel_time"] for _, _, d in graph.edges(data=True)]
    max_t = max(times) if times else 1.0
    if max_t <= 0:
        max_t = 1.0

    def _weight(_u: Hashable, _v: Hashable, data: dict[str, Any]) -> float:
        t_norm = float(data["travel_time"]) / max_t
        r_norm = float(data["risk"])
        return a * t_norm + b * r_norm

    return _weight
