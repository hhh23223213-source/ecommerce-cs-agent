"""Audit trail & operations metrics endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...core.db import get_db
from ...models import User
from ...services import analytics as analytics_service
from ...services import audit as audit_service
from ..deps import require_roles

router = APIRouter(prefix="/admin", tags=["admin"])

STAFF = require_roles("agent", "admin")


@router.get("/audit")
def list_audit(
    kind: str | None = Query(None, pattern="^(tool|security|handoff)$"),
    q: str | None = None,
    limit: int = Query(200, ge=1, le=500),
    user: User = Depends(STAFF),
    db: Session = Depends(get_db),
) -> dict:
    return {"events": audit_service.list_audit(db, kind=kind, q=q, limit=limit)}


@router.get("/metrics/overview")
def metrics_overview(
    days: int = Query(14),
    user: User = Depends(STAFF),
    db: Session = Depends(get_db),
) -> dict:
    if days not in (7, 14):
        days = 14
    return analytics_service.metric_overview(db, days)
