from __future__ import annotations

from fastapi import APIRouter

from backend.services.store import store

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/summary")
def analytics_summary() -> dict:
    scores = store.scores
    accidents = store.accidents
    if not scores:
        return {
            "road_count": 0,
            "accident_count": 0,
            "report_count": len(store.reports),
            "hotspots": [],
            "risk_histogram": [],
            "data_mode": store.data_mode,
            "note": "No processed scores available.",
        }

    by_risk = sorted(scores, key=lambda s: s["risk_score"], reverse=True)
    hotspots = [
        {
            "road_id": s["road_id"],
            "risk_score": s["risk_score"],
            "safety_score": s["safety_score"],
            "factors": s["factors"],
        }
        for s in by_risk[:10]
    ]
    buckets = {"0-0.25": 0, "0.25-0.50": 0, "0.50-0.75": 0, "0.75-1.00": 0}
    for s in scores:
        r = s["risk_score"]
        if r < 0.25:
            buckets["0-0.25"] += 1
        elif r < 0.50:
            buckets["0.25-0.50"] += 1
        elif r < 0.75:
            buckets["0.50-0.75"] += 1
        else:
            buckets["0.75-1.00"] += 1

    return {
        "road_count": len(store.roads),
        "accident_count": len(accidents),
        "report_count": len(store.reports),
        "facility_count": len(store.facilities),
        "hotspots": hotspots,
        "risk_histogram": [{"bucket": k, "count": v} for k, v in buckets.items()],
        "data_mode": store.data_mode,
        "disclaimer": (
            "Analytics are computed from loaded processed records only. "
            "Road network and facility data are from OpenStreetMap (ODbL). "
            "No accident dataset has been acquired for Kurnool (DS-03); "
            "accident and severity risk factors are therefore 0 for all segments — "
            "risk scores reflect facility proximity only. "
            "Scores are relative estimates and not official city safety statistics."
        ),
    }
