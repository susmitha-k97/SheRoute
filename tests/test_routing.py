import pytest
from shapely.geometry import LineString

from etl.transform import standardize_roads
from routing.balanced import balanced_route
from routing.engine import RouteNotFoundError
from routing.fastest import fastest_route
from routing.graph import build_graph
from routing.safest import safest_route
from sheroute.config import Settings


def _box_roads():
    return standardize_roads(
        [
            {
                "road_id": "north",
                "name": "North",
                "road_type": "primary",
                "speed_limit": 80,
                "geometry": LineString([(78.03, 15.83), (78.04, 15.83)]),
                "source": "synthetic_test",
            },
            {
                "road_id": "east",
                "name": "East",
                "road_type": "primary",
                "speed_limit": 80,
                "geometry": LineString([(78.04, 15.83), (78.04, 15.82)]),
                "source": "synthetic_test",
            },
            {
                "road_id": "west",
                "name": "West",
                "road_type": "residential",
                "speed_limit": 20,
                "geometry": LineString([(78.03, 15.83), (78.03, 15.82)]),
                "source": "synthetic_test",
            },
            {
                "road_id": "south",
                "name": "South",
                "road_type": "residential",
                "speed_limit": 20,
                "geometry": LineString([(78.03, 15.82), (78.04, 15.82)]),
                "source": "synthetic_test",
            },
        ]
    )


def test_fastest_prefers_higher_speed_corridor():
    roads = _box_roads()
    graph = build_graph(roads)
    result = fastest_route(graph, 78.03, 15.83, 78.04, 15.82)
    assert result["mode"] == "fastest"
    assert "north" in result["road_ids"]
    assert result["travel_time_s"] > 0
    assert "guarantee" not in result["disclaimer"].lower() or "not" in result["disclaimer"].lower()


def test_safest_avoids_high_risk_edges():
    roads = _box_roads()
    fake_scores = {
        "north": {"risk_score": 0.95, "safety_score": 0.05},
        "east": {"risk_score": 0.95, "safety_score": 0.05},
        "west": {"risk_score": 0.05, "safety_score": 0.95},
        "south": {"risk_score": 0.05, "safety_score": 0.95},
    }
    graph = build_graph(roads, fake_scores)
    result = safest_route(graph, 78.03, 15.83, 78.04, 15.82)
    assert "west" in result["road_ids"]
    assert "north" not in result["road_ids"]


def test_balanced_respects_alpha_beta_sum():
    settings = Settings()
    assert abs(settings.route_alpha + settings.route_beta - 1) < 1e-9
    roads = _box_roads()
    graph = build_graph(roads)
    result = balanced_route(graph, 78.03, 15.83, 78.04, 15.82)
    assert result["mode"] == "balanced"


def test_disconnected_graph():
    roads = standardize_roads(
        [
            {
                "road_id": "left",
                "road_type": "residential",
                "speed_limit": 20,
                "geometry": LineString([(78.00, 15.80), (78.01, 15.80)]),
                "source": "synthetic_test",
            },
            {
                "road_id": "right",
                "road_type": "residential",
                "speed_limit": 20,
                "geometry": LineString([(78.10, 15.80), (78.11, 15.80)]),
                "source": "synthetic_test",
            },
        ]
    )
    graph = build_graph(roads)
    with pytest.raises(RouteNotFoundError, match="No connected route"):
        fastest_route(graph, 78.00, 15.80, 78.11, 15.80)


def test_same_node_rejected():
    roads = _box_roads()
    graph = build_graph(roads)
    with pytest.raises(RouteNotFoundError, match="same graph node"):
        fastest_route(graph, 78.03, 15.83, 78.0300001, 15.8300001)
