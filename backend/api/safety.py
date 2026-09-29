from __future__ import annotations

from fastapi import APIRouter, Query

from backend.services.store import store

router = APIRouter(prefix="/api/safety", tags=["safety"])


@router.get("/roads")
def list_road_scores(road_id: str | None = Query(default=None)) -> dict:
    scores = store.scores
    if road_id:
        scores = [s for s in scores if s["road_id"] == road_id]
    return {
        "model_version": scores[0]["model_version"] if scores else None,
        "count": len(scores),
        "scores": scores,
        "data_mode": store.data_mode,
        "disclaimer": (
            "Safety scores are relative estimates from available features. "
            "They do not mean a road is free of risk."
        ),
    }
