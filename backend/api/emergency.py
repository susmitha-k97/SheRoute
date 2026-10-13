from __future__ import annotations

from fastapi import APIRouter

from backend.api.facilities import PUBLIC_EMERGENCY_NUMBERS
from backend.services.store import store

router = APIRouter(prefix="/api/emergency", tags=["emergency"])


@router.get("")
def emergency_info() -> dict:
    # Access store.facilities directly rather than calling list_facilities().
    # Calling list_facilities() passes the FastAPI Query object as the default
    # value for facility_type, which evaluates as truthy and filters out all
    # facilities. Accessing the store directly avoids this issue.
    serializable = [
        {
            "facility_id": f["facility_id"],
            "name": f["name"],
            "facility_type": f["facility_type"],
            "latitude": f["latitude"],
            "longitude": f["longitude"],
            "source": f.get("source"),
        }
        for f in store.facilities
    ]
    return {
        "numbers": PUBLIC_EMERGENCY_NUMBERS,
        "facilities": serializable,
        "disclaimer": (
            "This screen lists publicly known emergency numbers and loaded "
            "facility locations. SheRoute does not dispatch police, fire, or "
            "ambulance services."
        ),
        "data_mode": store.data_mode,
    }
