"""Append-only audit trail."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.clock import now_iso, parse_iso
from ..models import AuditEvent
from .serializers import serialize_audit

MAX_AUDIT_ROWS = 500


def record_audit(
    db: Session,
    *,
    actor: str,
    tool: str,
    target: str,
    summary: str,
    status: str = "成功",
    duration_ms: int = 0,
    risk: str = "低",
    kind: str = "tool",
    at: str | None = None,
) -> AuditEvent:
    event = AuditEvent(
        id=f"aud-{uuid.uuid4().hex[:10]}",
        at=at or now_iso(),
        actor=actor,
        tool=tool,
        target=target[:160],
        summary=summary,
        status=status,
        duration_ms=max(0, int(duration_ms)),
        risk=risk,
        kind=kind,
    )
    db.add(event)
    db.flush()
    _trim(db)
    return event


def _trim(db: Session) -> None:
    rows = db.scalars(select(AuditEvent).order_by(AuditEvent.at.desc(), AuditEvent.id.desc())).all()
    if len(rows) > MAX_AUDIT_ROWS:
        for stale in rows[MAX_AUDIT_ROWS:]:
            db.delete(stale)


def list_audit(db: Session, *, kind: str | None = None, q: str | None = None, limit: int = 200) -> list[dict]:
    rows = db.scalars(
        select(AuditEvent).order_by(AuditEvent.at.desc(), AuditEvent.id.desc()).limit(limit)
    ).all()
    events = [serialize_audit(row) for row in rows]
    if kind:
        events = [event for event in events if event["kind"] == kind]
    if q:
        needle = q.strip().lower()
        events = [
            event
            for event in events
            if any(
                needle in str(event[key]).lower()
                for key in ("tool", "target", "actor", "summary", "status")
            )
        ]
    return events


def latest_audit_at(db: Session) -> str | None:
    row = db.scalar(select(AuditEvent).order_by(AuditEvent.at.desc()).limit(1))
    return row.at if row else None


def parse_audit_time(at: str) -> datetime:
    return parse_iso(at)
