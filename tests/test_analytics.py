"""Analytics and emergency endpoint tests.
Uses the session-scoped api_client fixture from conftest.py."""


def test_analytics_from_loaded_data_only(api_client):
    response = api_client.get("/api/analytics/summary")
    assert response.status_code == 200
    body = response.json()
    assert body["road_count"] == 4
    assert body["accident_count"] == 2
    assert sum(item["count"] for item in body["risk_histogram"]) == 4
    assert "synthetic_test" in body["disclaimer"] or body["data_mode"] == "synthetic_test"


def test_emergency_does_not_claim_dispatch(api_client):
    response = api_client.get("/api/emergency")
    assert response.status_code == 200
    body = response.json()
    assert any(n["number"] == "112" for n in body["numbers"])
    assert "does not dispatch" in body["disclaimer"].lower()
    # Facilities must be returned (not empty) — guards against the Query-object
    # bug where calling list_facilities() directly filtered out all results.
    assert isinstance(body["facilities"], list)
    assert len(body["facilities"]) > 0, (
        "Emergency endpoint returned 0 facilities — possible Query-object filter bug"
    )
