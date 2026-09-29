from __future__ import annotations

from fastapi import APIRouter

from backend.api.schemas import ReportCreate
from backend.services.store import store

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("")
def list_reports() -> dict:
    items = [
        {
            "report_id": r["report_id"],
            "report_type": r["report_type"],
            "description": r.get("description"),
            "latitude": r["latitude"],
            "longitude": r["longitude"],
            "status": r.get("status"),
            "source": r.get("source"),
        }
        for r in store.reports
    ]
    return {"count": len(items), "reports": items, "data_mode": store.data_mode}


@router.post("")
def create_report(body: ReportCreate) -> dict:
    rec = store.add_report(
        body.report_type, body.description, body.latitude, body.longitude
    )
    return {
        "report_id": rec["report_id"],
        "report_type": rec["report_type"],
        "status": rec["status"],
        "source": rec["source"],
    }
