from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.api.schemas import RouteRequest
from backend.services.store import store
from routing.balanced import balanced_route
from routing.engine import RouteNotFoundError
from routing.fastest import fastest_route
from routing.safest import safest_route

router = APIRouter(prefix="/api/routes", tags=["routes"])


def _compute(mode: str, body: RouteRequest) -> dict:
    if store.graph is None:
        raise HTTPException(status_code=503, detail="Routing graph is not loaded")
    fn = {"fastest": fastest_route, "safest": safest_route, "balanced": balanced_route}[mode]
    try:
        return fn(
            store.graph,
            body.origin_lon,
            body.origin_lat,
            body.dest_lon,
            body.dest_lat,
        )
    except RouteNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/fastest")
def post_fastest(body: RouteRequest) -> dict:
    return _compute("fastest", body)


@router.post("/safest")
def post_safest(body: RouteRequest) -> dict:
    return _compute("safest", body)


@router.post("/balanced")
def post_balanced(body: RouteRequest) -> dict:
    return _compute("balanced", body)


@router.post("/all")
def post_all(body: RouteRequest) -> dict:
    """Convenience: all three objectives for the same origin/destination."""
    results = {}
    errors = {}
    for mode in ("fastest", "safest", "balanced"):
        try:
            results[mode] = _compute(mode, body)
        except HTTPException as exc:
            errors[mode] = exc.detail
    if not results:
        raise HTTPException(status_code=404, detail=errors)
    return {
        "routes": results,
        "errors": errors,
        "data_mode": store.data_mode,
        "disclaimer": (
            "Estimated relative indicators from available data. "
            "Not a guarantee of safety."
        ),
    }
