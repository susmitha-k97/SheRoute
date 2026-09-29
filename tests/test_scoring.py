from shapely.geometry import LineString

from etl.transform import standardize_roads
from safety_engine.scoring import minmax, score_roads
from sheroute.config import MODEL_VERSION_BASELINE, Settings


def test_minmax_constant_series_is_zero():
    assert minmax([3, 3, 3]) == [0.0, 0.0, 0.0]


def test_safety_is_one_minus_risk():
    roads = standardize_roads(
        [
            {
                "road_id": "a",
                "road_type": "primary",
                "speed_limit": 40,
                "geometry": LineString([(78.03, 15.83), (78.04, 15.83)]),
                "source": "synthetic_test",
            },
            {
                "road_id": "b",
                "road_type": "residential",
                "speed_limit": 25,
                "geometry": LineString([(78.03, 15.82), (78.04, 15.82)]),
                "source": "synthetic_test",
            },
        ]
    )
    features = [
        {
            "feature_id": "feat-a",
            "road_id": "a",
            "accident_count": 5,
            "severity_score": 3,
            "facility_proximity": 800,
            "lighting_indicator": None,
            "community_report_count": 2,
        },
        {
            "feature_id": "feat-b",
            "road_id": "b",
            "accident_count": 0,
            "severity_score": 0,
            "facility_proximity": 50,
            "lighting_indicator": None,
            "community_report_count": 0,
        },
    ]
    scores = score_roads(features, Settings())
    assert len(scores) == 2
    for item in scores:
        assert abs(item["safety_score"] - (1.0 - item["risk_score"])) < 1e-9
        assert 0 <= item["risk_score"] <= 1
        assert item["model_version"] == MODEL_VERSION_BASELINE
        assert set(item["factors"]) == {"accident", "severity", "infrastructure", "community"}
        # Explanation must not claim the route IS guaranteed safe.
        # "not a guarantee" is acceptable; "is guaranteed safe" is not.
        explanation_lower = item["explanation"].lower()
        assert "guaranteed safe" not in explanation_lower
        assert "is guaranteed" not in explanation_lower


def test_higher_accidents_higher_risk():
    features = [
        {
            "feature_id": "feat-a",
            "road_id": "a",
            "accident_count": 10,
            "severity_score": 3,
            "facility_proximity": 100,
            "lighting_indicator": None,
            "community_report_count": 0,
        },
        {
            "feature_id": "feat-b",
            "road_id": "b",
            "accident_count": 0,
            "severity_score": 0,
            "facility_proximity": 100,
            "lighting_indicator": None,
            "community_report_count": 0,
        },
    ]
    scores = {s["road_id"]: s for s in score_roads(features, Settings())}
    assert scores["a"]["risk_score"] > scores["b"]["risk_score"]
