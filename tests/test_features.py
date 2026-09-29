from shapely.geometry import LineString

from etl.transform import standardize_accidents, standardize_roads
from safety_engine.features import build_safety_features


def _tiny_roads():
    return standardize_roads(
        [
            {
                "road_id": "r-main",
                "name": "Main",
                "road_type": "primary",
                "speed_limit": 40,
                "geometry": LineString([(78.03, 15.83), (78.04, 15.83)]),
                "source": "synthetic_test",
            }
        ]
    )


def test_unmatched_accident_is_dropped_from_counts():
    roads = _tiny_roads()
    accidents = standardize_accidents(
        [
            {
                "accident_id": "far",
                "severity": 3,
                "latitude": 16.5,
                "longitude": 79.5,
                "source": "synthetic_test",
            }
        ]
    )
    features = build_safety_features(roads, accidents, [])
    assert features[0]["accident_count"] == 0


def test_lighting_stays_none_without_data():
    roads = _tiny_roads()
    features = build_safety_features(roads, [], [])
    assert features[0]["lighting_indicator"] is None
    assert features[0]["facility_proximity"] is None


def test_nearby_accident_matches(synthetic_roads, synthetic_accidents, synthetic_facilities):
    features = build_safety_features(synthetic_roads, synthetic_accidents, synthetic_facilities)
    north = next(f for f in features if f["road_id"] == "syn-r1")
    assert north["accident_count"] == 2
    west = next(f for f in features if f["road_id"] == "syn-r3")
    assert west["facility_proximity"] is not None
    assert west["facility_proximity"] < 500
