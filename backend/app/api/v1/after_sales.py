"""Deterministic after-sales eligibility check endpoint (no LLM involved)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...agent.policy import evaluate_eligibility
from ...core.clock import now_iso
from ...core.db import get_db
from ...models import User
from ...schemas import EligibilityCheckRequest
from ...services import audit as audit_service
from ...services import orders as orders_service
from ...services import rules as rules_service
from ..deps import customer_for, get_current_user

router = APIRouter(prefix="/after-sales", tags=["after-sales"])


@router.post("/eligibility-check")
def eligibility_check(
    payload: EligibilityCheckRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    scope = customer_for(db, user).id if user.role == "customer" else None
    order = orders_service.get_order_or_404(db, payload.orderId, customer_id=scope)
    order_data = next(
        (item for item in orders_service.load_order_data(db, customer_id=scope) if item.id == order.id), None
    )
    if order_data is None:
        raise RuntimeError("order data unavailable")
    conditions = {
        "activation": payload.activation,
        "sealedBroken": payload.sealedBroken,
        "reason": payload.reason,
    }
    rules = rules_service.load_rule_data(db)
    now = now_iso()
    result = evaluate_eligibility(order_data, payload.afterSalesType, conditions, rules, now)
    audit_service.record_audit(
        db,
        actor=f"接口 {user.username}",
        tool="check_after_sales_eligibility",
        target=f"{order.id} · {payload.afterSalesType} · {payload.reason or 'unspecified'}",
        summary=f"规则引擎返回 {result['decision']}（{', '.join(result['reasonCodes'])}）· {', '.join(result['ruleCodes']) or '无命中规则'}",
        duration_ms=1,
        risk="中",
        kind="tool",
        at=now,
    )
    db.commit()
    return {"result": result, "orderId": order.id, "afterSalesType": payload.afterSalesType}
