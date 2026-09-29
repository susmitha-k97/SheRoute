from __future__ import annotations

from fastapi import APIRouter, Query

from backend.services.store import store

router = APIRouter(prefix="/api/facilities", tags=["facilities"])

PUBLIC_EMERGENCY_NUMBERS = [
    {"label": "National emergency (India)", "number": "112"},
    {"label": "Police", "number": "100"},
    {"label": "Fire", "number": "101"},
    {"label": "Ambulance", "number": "108"},
]


@router.get("")
def list_facilities(facility_type: str | None = Query(default=None)) -> dict:
    items = store.facilities
    if facility_type:
        items = [f for f in items if f.get("facility_type") == facility_type]
    serializable = [
        {
            "facility_id": f["facility_id"],
            "name": f["name"],
            "facility_type": f["facility_type"],
            "latitude": f["latitude"],
            "longitude": f["longitude"],
            "source": f.get("source"),
        }
        for f in items
    ]
    return {
        "count": len(serializable),
        "facilities": serializable,
        "data_mode": store.data_mode,
        "note": (
            "When data_mode is synthetic_test, these facilities are labeled "
            "test records, not official Kurnool locations."
        ),
    }
