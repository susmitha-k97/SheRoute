"""API tests — uses the session-scoped api_client fixture from conftest.py
so the FastAPI lifespan fires and synthetic data is loaded."""


def test_health(api_client):
    response = api_client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["road_count"] == 4
    assert body["data_mode"] == "synthetic_test"


def test_invalid_coordinates(api_client):
    response = api_client.post(
        "/api/routes/fastest",
        json={"origin_lon": 200, "origin_lat": 15.83, "dest_lon": 78.04, "dest_lat": 15.82},
    )
    assert response.status_code == 422


def test_route_not_found_when_same_point(api_client):
    response = api_client.post(
        "/api/routes/fastest",
        json={
            "origin_lon": 78.03,
            "origin_lat": 15.83,
            "dest_lon": 78.03,
            "dest_lat": 15.83,
        },
    )
    assert response.status_code == 404


def test_three_route_modes(api_client):
    payload = {
        "origin_lon": 78.03,
        "origin_lat": 15.83,
        "dest_lon": 78.04,
        "dest_lat": 15.82,
    }
    for mode in ("fastest", "safest", "balanced"):
        response = api_client.post(f"/api/routes/{mode}", json=payload)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["mode"] == mode
        assert "disclaimer" in body
        assert "guarantee" not in body["disclaimer"].lower() or "not" in body["disclaimer"].lower()
        assert body["geometry"]["type"] in {"LineString", "MultiLineString"}


def test_safety_endpoint_disclaimer(api_client):
    response = api_client.get("/api/safety/roads")
    assert response.status_code == 200
    body = response.json()
    assert "relative" in body["disclaimer"].lower()


def test_create_report(api_client):
    response = api_client.post(
        "/api/reports",
        json={
            "report_type": "poor_lighting",
            "description": "synthetic api test",
            "latitude": 15.83,
            "longitude": 78.036,
        },
    )
    assert response.status_code == 200
    assert response.json()["source"] == "user_submitted"
