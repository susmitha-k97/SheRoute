from __future__ import annotations

from fastapi import APIRouter

from backend.api.facilities import PUBLIC_EMERGENCY_NUMBERS, list_facilities

router = APIRouter(prefix="/api/emergency", tags=["emergency"])


@router.get("")
def emergency_info() -> dict:
    facilities = list_facilities()
    return {
        "numbers": PUBLIC_EMERGENCY_NUMBERS,
        "facilities": facilities["facilities"],
        "disclaimer": (
            "This screen lists publicly known emergency numbers and loaded "
            "facility locations. SheRoute does not dispatch police, fire, or "
            "ambulance services."
        ),
        "data_mode": facilities["data_mode"],
    }
