"""Explainable min-max normalization and baseline weighted risk."""

from __future__ import annotations

from typing import Any

from sheroute.config import MODEL_VERSION_BASELINE, Settings, get_settings
from sheroute.logutil import get_logger

logger = get_logger(__name__)


def minmax(values: list[float]) -> list[float]:
    if not values:
        return []
    lo = min(values)
    hi = max(values)
    if hi - lo == 0:
        return [0.0 for _ in values]
    return [(v - lo) / (hi - lo) for v in values]


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def score_roads(
    features: list[dict[str, Any]],
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Compute relative risk and safety scores.

    Infrastructure risk uses distance to the nearest emergency facility.
    Farther facilities → higher infrastructure risk. Missing proximity is
    treated as the maximum observed distance among roads that have a value,
    or 0.5 if none have facilities (neutral, documented assumption).
    Lighting is omitted from the weighted sum when all values are None.
    """
    cfg = settings or get_settings()
    weights = cfg.scoring_weights()

    accident_counts = [float(f["accident_count"]) for f in features]
    severities = [float(f["severity_score"] or 0.0) for f in features]
    reports = [float(f["community_report_count"]) for f in features]
    proximities = [
        float(f["facility_proximity"])
        for f in features
        if f.get("facility_proximity") is not None
    ]
    fallback_prox = max(proximities) if proximities else None
    prox_filled = [
        float(f["facility_proximity"])
        if f.get("facility_proximity") is not None
        else (fallback_prox if fallback_prox is not None else 0.0)
        for f in features
    ]

    acc_n = minmax(accident_counts)
    sev_n = minmax(severities)
    com_n = minmax(reports)
    # Larger distance → more infrastructure risk
    inf_n = minmax(prox_filled)

    lighting_used = any(f.get("lighting_indicator") is not None for f in features)

    scores: list[dict[str, Any]] = []
    for i, feat in enumerate(features):
        factors = {
            "accident": acc_n[i],
            "severity": sev_n[i],
            "infrastructure": inf_n[i],
            "community": com_n[i],
        }
        risk = (
            weights["accident"] * factors["accident"]
            + weights["severity"] * factors["severity"]
            + weights["infrastructure"] * factors["infrastructure"]
            + weights["community"] * factors["community"]
        )
        risk = _clamp01(risk)
        safety = _clamp01(1.0 - risk)
        dominant = max(factors, key=factors.get)
        explanation = (
            f"Estimated relative risk is driven mainly by {dominant.replace('_', ' ')} "
            f"among available indicators. This is a decision-support score, not a "
            f"guarantee of safety."
        )
        scores.append(
            {
                "score_id": f"score-{feat['road_id']}",
                "road_id": feat["road_id"],
                "risk_score": risk,
                "safety_score": safety,
                "model_version": MODEL_VERSION_BASELINE,
                "factors": factors,
                "weights": weights,
                "lighting_used": lighting_used,
                "explanation": explanation,
            }
        )
    logger.info("Scored %s roads with %s", len(scores), MODEL_VERSION_BASELINE)
    return scores
