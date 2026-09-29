from __future__ import annotations

from pydantic import BaseModel, Field


class RouteRequest(BaseModel):
    origin_lon: float = Field(..., ge=-180, le=180)
    origin_lat: float = Field(..., ge=-90, le=90)
    dest_lon: float = Field(..., ge=-180, le=180)
    dest_lat: float = Field(..., ge=-90, le=90)


class ReportCreate(BaseModel):
    report_type: str = Field(..., min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
