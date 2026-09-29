"""Application configuration.

Weights, CRS, and routing parameters are project assumptions for the
baseline prototype. They are not scientifically validated.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# Kurnool urban approximate bounding box (EPSG:4326). Documented for loaders.
KURNOOL_BBOX_WGS84 = {
    "min_lon": 77.95,
    "min_lat": 15.75,
    "max_lon": 78.15,
    "max_lat": 15.90,
}

# Default speed (km/h) when OSM maxspeed / dataset speed is missing.
DEFAULT_SPEED_KMH_BY_TYPE = {
    "motorway": 80,
    "trunk": 60,
    "primary": 50,
    "secondary": 40,
    "tertiary": 35,
    "residential": 25,
    "service": 15,
    "unclassified": 30,
    "living_street": 15,
    "default": 30,
}

CRS_STORAGE = "EPSG:4326"
CRS_METRIC = "EPSG:32644"  # UTM zone 44N — Kurnool, Andhra Pradesh
MODEL_VERSION_BASELINE = "baseline_v1"
SYNTHETIC_SOURCE = "synthetic_test"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str | None = None
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173"

    weight_accident: float = Field(default=0.40)
    weight_severity: float = Field(default=0.25)
    weight_infrastructure: float = Field(default=0.20)
    weight_community: float = Field(default=0.15)

    route_alpha: float = Field(default=0.50)
    route_beta: float = Field(default=0.50)
    snap_radius_m: float = Field(default=50.0)

    @model_validator(mode="after")
    def check_weights(self) -> "Settings":
        total = (
            self.weight_accident
            + self.weight_severity
            + self.weight_infrastructure
            + self.weight_community
        )
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"Scoring weights must sum to 1.0, got {total}")
        if abs(self.route_alpha + self.route_beta - 1.0) > 1e-6:
            raise ValueError("route_alpha + route_beta must equal 1.0")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [part.strip() for part in self.cors_origins.split(",") if part.strip()]

    def scoring_weights(self) -> dict[str, float]:
        return {
            "accident": self.weight_accident,
            "severity": self.weight_severity,
            "infrastructure": self.weight_infrastructure,
            "community": self.weight_community,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
