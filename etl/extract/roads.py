"""Named extract helpers for roads, accidents, and facilities."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from etl.extract import extract_vector


def extract_roads(path: str | Path) -> list[dict[str, Any]]:
    return extract_vector(path)


def extract_accidents(path: str | Path) -> list[dict[str, Any]]:
    return extract_vector(path)


def extract_facilities(path: str | Path) -> list[dict[str, Any]]:
    return extract_vector(path)
