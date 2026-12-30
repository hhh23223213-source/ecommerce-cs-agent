"""Operations metrics computed from the database (daily table + breakdown snapshots)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.clock import money
from ..models import DailyMetric, IntentMetricSnapshot, ToolMetricSnapshot


def _serialize_daily(row: DailyMetric) -> dict:
    return {
        "date": row.date,
        "label": row.label,
        "consultations": row.consultations,
        "automatedResolved": row.automated_resolved,
        "handoffs": row.handoffs,
        "ticketsCreated": row.tickets_created,
        "avgFirstResponseSec": float(row.avg_first_response_sec),
        "toolCalls": row.tool_calls,
        "toolFailures": row.tool_failures,
    }


def _weighted_response(rows: list[dict]) -> float:
    total = sum(row["consultations"] for row in rows)
    if total == 0:
        return 0.0
    return sum(row["consultations"] * row["avgFirstResponseSec"] for row in rows) / total


def _summarize(rows: list[dict], previous: list[dict] | None) -> dict:
    if not rows:
        raise ValueError("No metric rows")
    first, last = rows[0], rows[-1]
    consultations = sum(row["consultations"] for row in rows)
    handoffs = sum(row["handoffs"] for row in rows)
    tickets = sum(row["ticketsCreated"] for row in rows)
    tool_calls = sum(row["toolCalls"] for row in rows)
    tool_failures = sum(row["toolFailures"] for row in rows)
    automated = consultations - handoffs
    avg_response = _weighted_response(rows)

    delta = None
    if previous:
        prev_consultations = sum(row["consultations"] for row in previous)
        prev_handoffs = sum(row["handoffs"] for row in previous)
        prev_tickets = sum(row["ticketsCreated"] for row in previous)
        prev_calls = sum(row["toolCalls"] for row in previous)
        prev_failures = sum(row["toolFailures"] for row in previous)
        prev_auto_rate = (prev_consultations - prev_handoffs) / prev_consultations
        prev_handoff_rate = prev_handoffs / prev_consultations
        prev_tool_rate = (prev_calls - prev_failures) / prev_calls
        delta = {
            "consultations": consultations - prev_consultations,
            "consultationsRatio": (consultations - prev_consultations) / prev_consultations,
            "handoffPoints": handoffs / consultations - prev_handoff_rate,
            "autoResolvePoints": automated / consultations - prev_auto_rate,
            "tickets": tickets - prev_tickets,
            "ticketsRatio": (tickets - prev_tickets) / prev_tickets,
            "responseSec": avg_response - _weighted_response(previous),
            "toolSuccessPoints": (tool_calls - tool_failures) / tool_calls - prev_tool_rate,
        }

    return {
        "days": len(rows),
        "startDate": first["date"],
        "endDate": last["date"],
        "periodLabel": f"{first['label']}–{last['label']}",
        "consultations": consultations,
        "automatedResolved": automated,
        "handoffs": handoffs,
        "ticketsCreated": tickets,
        "avgFirstResponseSec": avg_response,
        "toolCalls": tool_calls,
        "toolFailures": tool_failures,
        "autoResolveRate": automated / consultations,
        "handoffRate": handoffs / consultations,
        "toolSuccessRate": (tool_calls - tool_failures) / tool_calls,
        "delta": delta,
    }


def _daily_rows(db: Session) -> list[dict]:
    rows = db.scalars(select(DailyMetric).order_by(DailyMetric.date)).all()
    return [_serialize_daily(row) for row in rows]


def metric_overview(db: Session, days: int) -> dict:
    if days not in (7, 14):
        days = 14
    rows = _daily_rows(db)
    current = rows[-days:]
    previous = rows[-days * 2 : -days]
    intents = db.scalars(
        select(IntentMetricSnapshot).where(IntentMetricSnapshot.range_days == days).order_by(IntentMetricSnapshot.sort)
    ).all()
    tools = db.scalars(
        select(ToolMetricSnapshot).where(ToolMetricSnapshot.range_days == days).order_by(ToolMetricSnapshot.sort)
    ).all()
    return {
        "days": days,
        "summary": _summarize(current, previous),
        "trend": current,
        "intents": [
            {
                "intent": row.intent,
                "consultations": row.consultations,
                "handoffs": row.handoffs,
                "avgResponseSec": float(row.avg_response_sec),
            }
            for row in intents
        ],
        "tools": [
            {
                "tool": row.tool,
                "calls": row.calls,
                "failures": row.failures,
                "avgDurationMs": row.avg_duration_ms,
            }
            for row in tools
        ],
        "today": rows[-1] if rows else None,
        "snapshotAt": rows[-1]["date"] if rows else None,
    }


def reconcile(db: Session) -> list[str]:
    """Sanity check that the seeded dataset stays internally consistent."""
    issues: list[str] = []
    rows = _daily_rows(db)
    for row in rows:
        if row["automatedResolved"] + row["handoffs"] != row["consultations"]:
            issues.append(f"outcome split mismatch on {row['date']}")
    for days in (7, 14):
        current = rows[-days:]
        overview = metric_overview(db, days)
        intents = overview["intents"]
        tools = overview["tools"]
        checks = [
            ("intent consultations", sum(i["consultations"] for i in intents), sum(r["consultations"] for r in current)),
            ("intent handoffs", sum(i["handoffs"] for i in intents), sum(r["handoffs"] for r in current)),
            ("tool calls", sum(t["calls"] for t in tools), sum(r["toolCalls"] for r in current)),
            ("tool failures", sum(t["failures"] for t in tools), sum(r["toolFailures"] for r in current)),
        ]
        for name, actual, expected in checks:
            if actual != expected:
                issues.append(f"{name} ({days}d): {actual} != {expected}")
    return issues


__all__ = ["metric_overview", "reconcile", "money"]
